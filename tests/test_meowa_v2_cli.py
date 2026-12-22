"""Comprehensive V2 CLI, zero-V1-endpoint audit, live FastAPI V2 Pydantic schema validation,
hooks, asset upload caching, and merged map-preview.py tests."""
from __future__ import annotations

import argparse
import ast
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from unittest.mock import patch
import zlib

import pytest
import requests

SKILL_DIR = Path(__file__).resolve().parents[1] / "skills/game-assets"
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))

import meowa
from api import client as api_client
from api.client import MeowaClient


def _make_png(path: Path, width: int = 8, height: int = 8) -> Path:
    sig = b"\x89PNG\r\n\x1a\n"

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw = b"".join(b"\x00" + (b"\x40\x80\xc0\xff" * width) for _ in range(height))
    path.write_bytes(sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return path


def test_zero_v1_api_urls_in_cli_codebase():
    """Every /api/... string literal across meowa.py and api/*.py must target /api/v2/."""
    py_files = [SKILL_DIR / "meowa.py", *sorted((SKILL_DIR / "api").glob("*.py"))]
    assert len(py_files) >= 12
    offenders: list[tuple[str, int, str]] = []
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                val = node.value
                # Allow the single generic prefix check `"/api/"` in resolve_media_url
                if val == "/api/":
                    continue
                if "/api/" in val and "/api/v2" not in val:
                    offenders.append((path.name, getattr(node, "lineno", 0), val))
    assert not offenders, f"Found forbidden V1 API endpoint references: {offenders}"


def test_help_exposes_all_top_level_and_ten_domain_groups():
    parser = meowa.build_parser()
    help_text = parser.format_help()
    expected_top = [
        "poll", "wait", "cancel", "jobs", "quote", "pricing", "upload", "asset-from-output",
        "pixel", "hd", "image", "tools", "ui", "maps", "anim", "spine", "audio",
        "account", "custom-workflow", "game-designer", "game-dev",
    ]
    top_subs = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    for cmd in expected_top:
        assert cmd in top_subs.choices, f"Missing command in parser: {cmd}"
        assert cmd in help_text, f"Command missing from --help: {cmd}"


def test_web_parameter_contract_matches_live_cli_parser():
    contract = json.loads((SKILL_DIR / "web_parameter_contract.json").read_text(encoding="utf-8"))
    assert contract["schema_version"] == 2
    assert contract["runner"] == "meowa.py"
    assert contract["api_version"] == "v2"

    parser = meowa.build_parser()
    cmd_parsers: dict[str, argparse.ArgumentParser] = {}

    def collect(cp: argparse.ArgumentParser, prefix: str = "") -> None:
        for act in cp._actions:
            if isinstance(act, argparse._SubParsersAction):
                for name, sub in act.choices.items():
                    full = f"{prefix} {name}".strip()
                    if any(isinstance(a, argparse._SubParsersAction) for a in sub._actions):
                        collect(sub, full)
                    else:
                        cmd_parsers[full] = sub

    collect(parser)
    for feat_name, feat in contract["features"].items():
        cmd = feat["command"]
        assert cmd in cmd_parsers, f"Feature {feat_name} points to missing CLI command {cmd!r}"
        assert feat["endpoint"].startswith("/api/v2/"), f"Feature {feat_name} endpoint is not V2: {feat['endpoint']}"
        opts = {opt for act in cmd_parsers[cmd]._actions for opt in act.option_strings}
        for param_name, spec in feat.get("parameters", {}).items():
            flag = spec.get("flag")
            if flag:
                assert flag in opts, f"Feature {feat_name}.{param_name} flag {flag} missing on `{cmd}`"


def test_headers_idempotency_max_credits_and_upgrade_hint(monkeypatch, capsys):
    captured: list[requests.PreparedRequest] = []

    def fake_send(session, request, **kwargs):
        captured.append(request)
        resp = requests.Response()
        resp.status_code = 202
        resp.headers["Content-Type"] = "application/json"
        resp.headers["X-Meowa-Skill-Latest-Version"] = "2099.01.01.1"
        resp._content = b'{"job_id":"job_hdr_1","status":"queued","workflow_name":"general_image"}'
        return resp

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_test_key")

    rc = meowa.main([
        "image", "generate",
        "--prompt", "test knight",
        "--idempotency-key", "op-key-123",
        "--max-credits", "25",
        "--no-wait",
        "--json",
    ])
    assert rc == 0
    assert len(captured) == 1
    req = captured[0]
    assert req.url == "https://api.meowa.ai/api/v2/general-image/generate"
    assert req.headers.get("Idempotency-Key") == "op-key-123"
    assert req.headers.get("X-Max-Credits") == "25"
    assert req.headers.get("X-Meowa-Skill-Version") == meowa.MEOWA_CLI_VERSION
    body = json.loads(req.body.decode("utf-8"))
    assert body["client_operation_id"] == "op-key-123"
    assert body["max_credits"] == 25
    err = capsys.readouterr().err
    assert "2099.01.01.1" in err


def test_paid_submission_hook_fires_only_on_paid_routes_and_never_on_assets(monkeypatch, tmp_path):
    source = _make_png(tmp_path / "hero.png")
    hook_calls: list[tuple[str, str]] = []
    sent_requests: list[requests.PreparedRequest] = []

    def hook(do_request, *, method, url, headers, json_body, params, timeout, verify):
        hook_calls.append((method, url))
        headers["X-Meowa-Operation-Id"] = "injected-op-999"
        return do_request(
            method=method,
            url=url,
            headers=headers,
            json_body=json_body,
            params=params,
            timeout=timeout,
            verify=verify,
        )

    def fake_send(session, request, **kwargs):
        sent_requests.append(request)
        resp = requests.Response()
        resp.headers["Content-Type"] = "application/json"
        if request.url.endswith("/api/v2/assets"):
            resp.status_code = 200
            resp._content = b'{"asset_id":"pfile_up_1","status":"ready"}'
        elif request.url.endswith("/api/v2/pixel/templates"):
            resp.status_code = 200
            resp._content = b'{"templates":[]}'
        elif request.url.endswith("/api/v2/tools/image-edit"):
            resp.status_code = 202
            resp._content = b'{"job_id":"job_hook_1","status":"queued"}'
        else:
            pytest.fail(f"Unexpected URL: {request.url}")
        return resp

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_test_key")
    api_client.register_paid_submission_hook(hook)
    try:
        # Read-only catalog GET must NOT trigger paid hook
        assert meowa.main(["pixel", "templates", "--json"]) == 0
        assert hook_calls == []

        # Paid command with local file upload: upload /api/v2/assets must NOT trigger paid hook,
        # while /api/v2/tools/image-edit MUST trigger paid hook & receive injected header!
        assert meowa.main([
            "tools", "edit",
            "--source", str(source),
            "--ref", str(source),  # duplicate local file should also hit upload dedupe cache!
            "--prompt", "add shield",
            "--no-wait",
            "--json",
        ]) == 0
    finally:
        api_client.clear_paid_submission_hook()

    assert hook_calls == [("POST", "https://api.meowa.ai/api/v2/tools/image-edit")]
    upload_reqs = [r for r in sent_requests if r.url.endswith("/api/v2/assets")]
    assert len(upload_reqs) == 1, "Duplicate local file should be uploaded only once per CLI invocation"
    assert "X-Meowa-Operation-Id" not in upload_reqs[0].headers

    edit_req = next(r for r in sent_requests if r.url.endswith("/api/v2/tools/image-edit"))
    assert edit_req.headers.get("X-Meowa-Operation-Id") == "injected-op-999"


def test_spine_upload_202_polls_until_ready(monkeypatch, tmp_path):
    zip_path = tmp_path / "hero.zip"
    zip_path.write_bytes(b"PK\x05\x06" + b"\x00" * 18)
    client = MeowaClient(api_base="https://api.meowa.ai", api_key="ma_live_key")
    calls: list[tuple[str, str]] = []

    def fake_request_json(method, path, **kwargs):
        calls.append((method, path))
        if path == "/api/v2/assets":
            return 202, {
                "asset_id": "spimp_42",
                "status": "processing",
                "poll_url": "/api/v2/assets/spimp_42",
                "poll_interval_seconds": 0.01,
            }
        if len(calls) == 2:
            return 200, {"asset_id": "spimp_42", "status": "processing"}
        return 200, {"asset_id": "spimp_42", "status": "ready"}

    monkeypatch.setattr(client, "request_json", fake_request_json)
    monkeypatch.setattr(api_client.time, "sleep", lambda _s: None)
    asset_id = client.ensure_asset_id(str(zip_path), kind="spine")
    assert asset_id == "spimp_42"
    assert calls == [
        ("POST", "/api/v2/assets"),
        ("GET", "/api/v2/assets/spimp_42"),
        ("GET", "/api/v2/assets/spimp_42"),
    ]


def test_output_dir_hook_customizes_resolution(tmp_path):
    custom_dir = tmp_path / "short-win-dir"
    api_client.register_output_dir_hook(lambda requested, seed: custom_dir)
    try:
        resolved = api_client.resolve_saved_dir(tmp_path / "very-long-path", "anim-v2")
        assert resolved == custom_dir
    finally:
        api_client.clear_output_dir_hook()


@pytest.mark.parametrize(
    "mode",
    [
        "isometric",
        "hex",
        "hd-isometric",
        "hd-hex-isometric",
        "dual-grid",
        "dual-grid-pro",
        "iso-dual-grid",
        "side-scrolling",
    ],
)
def test_merged_map_preview_export_html_all_8_modes(tmp_path, mode):
    script = SKILL_DIR / "scripts/map-preview.py"
    run_dir = tmp_path / f"run_{mode}"
    run_dir.mkdir()
    sample = _make_png(run_dir / "tile.png", 32, 32)
    out_html = tmp_path / f"preview_{mode}.html"

    cmd = [sys.executable, str(script), "--mode", mode, "--export-html", str(out_html)]
    if mode == "side-scrolling":
        cmd += ["--background", str(sample), "--midground", str(sample), "--foreground", str(sample)]
    elif mode == "dual-grid-pro":
        diag = _make_png(run_dir / "diag.png", 32, 32)
        cmd += ["--image", str(sample), "--image", str(diag)]
    else:
        cmd += ["--image", str(sample)]

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"map-preview.py failed for {mode}: {proc.stderr}\n{proc.stdout}"
    assert out_html.is_file()
    html = out_html.read_text(encoding="utf-8")
    assert "<!doctype html>" in html.lower() or "<html" in html.lower()
    assert len(html) > 500


def test_pixel_reskin_prompt_guidance_and_submission(capsys):
    parser = meowa.build_parser()
    with pytest.raises(SystemExit) as help_exit:
        parser.parse_args(["pixel", "reskin", "--help"])
    assert help_exit.value.code == 0
    assert "omit by default" in " ".join(capsys.readouterr().out.lower().split())
    for filename in ("SKILL.md", "references/pixel-and-hd-assets.md"):
        assert "omit `--prompt` by default" in (SKILL_DIR / filename).read_text("utf-8").lower()

    for flags, expected in [([], ""), (["--prompt", "Make the scarf blue"], "Make the scarf blue")]:
        args = parser.parse_args(["pixel", "reskin", "--template", "modern_01", "--source", "pfile_1", *flags])
        with patch.object(MeowaClient, "submit_and_run") as submit:
            args.handler(MeowaClient(api_base="https://api.meowa.ai", api_key="offline"), args)
        assert args.prompt == submit.call_args.args[1]["prompt"] == expected


def test_pixel_reskin_action_quote_does_not_upload_or_send_source_id():
    argv = ["pixel", "reskin", "--template", "modern_01", "--reskin-mode", "actions",
            "--source-job-id", "job_1", "--action-id", "water_front", "--action-id", "water_side"]
    with patch.object(MeowaClient, "request_json", return_value=(200, {"estimated_credits": 10})) as request:
        assert meowa.main(["--json", *argv, "--quote"]) == 0
    request.assert_called_once()
    assert request.call_args.args == ("POST", "/api/v2/pricing/estimate")
    assert request.call_args.kwargs["json_body"]["params"] == {
        "template_id": "modern_01", "reskin_mode": "actions", "action_ids": ["water_front", "water_side"],
        "resolution": "1K", "background_color": "green", "remove_bg_method": "none",
    }


def test_live_fastapi_v2_pydantic_extra_forbid_schema_validation(tmp_path):
    """Validate EVERY CLI domain command against the live FastAPI /api/v2 routes & Pydantic models."""
    os.environ.setdefault("MEOWART_CONTAINER_ROLE", "api")
    try:
        from pydantic import BaseModel
        from starlette.routing import Match
        from app.api.routes.v2 import V2_ROUTERS
        from app.api.routes.v2 import pricing as v2_pricing
    except Exception as exc:
        pytest.skip(f"Backend FastAPI V2 routes unavailable in standalone environment: {exc}")

    all_routes = [r for router in V2_ROUTERS for r in router.routes]

    def match_route(method: str, path: str):
        clean_path = path.split("?", 1)[0]
        scope = {"type": "http", "method": method.upper(), "path": clean_path}
        for route in all_routes:
            m, _ = route.matches(scope)
            if m == Match.FULL:
                return route
        return None

    doc_file = tmp_path / "design.md"
    doc_file.write_text("# Design Doc\n", encoding="utf-8")
    hex64 = "a" * 64
    hex64_b = "b" * 64
    part_json = json.dumps([{"page": "hero.png", "name": "sword", "index": 0}])

    commands = [
        # Top-level
        ["pricing"],
        ["quote", "pixel/exact-size-generate", "--param", "width=64", "--param", "height=64"],
        ["jobs", "--limit", "5"],
        ["poll", "job_123"],
        ["cancel", "job_123"],
        ["asset-from-output", "job_123", "--output-index", "0"],
        # Pixel
        ["pixel", "templates"],
        ["pixel", "template-generate", "--template", "char_64", "--prompt", "knight", "--ref", "pfile_1", "--no-wait"],
        ["pixel", "exact-size", "--width", "64", "--height", "64", "--prompt", "knight", "--ref", "pfile_1", "--strong-mode", "--no-wait"],
        ["pixel", "general", "--prompt", "castle", "--aspect-ratio", "4:3", "--view", "standard", "--no-wait"],
        ["pixel", "asset-pack", "--prompt", "potions", "--no-wait"],
        ["pixel", "pixelate", "--source", "pfile_1", "--no-wait"],
        ["pixel", "reskin", "--source", "pfile_1", "--template", "modern_01", "--action-id", "water_front", "--no-wait"],
        ["pixel", "reskin", "--source-job-id", "job_1", "--template", "modern_01", "--reskin-mode", "actions", "--action-id", "water_front", "--no-wait"],
        ["pixel", "reskin-templates"],
        ["pixel", "reskin", "--source", "pfile_1", "--template", "tpl_1", "--prompt", "knight", "--no-wait"],
        ["pixel", "pindou", "--source", "pfile_1", "--no-wait"],
        # HD
        ["hd", "templates"],
        ["hd", "template-generate", "--template", "hd_icon", "--prompt", "sword", "--ref", "pfile_1", "--no-wait"],
        # Image
        ["image", "generate", "--prompt", "dragon", "--model", "image-2.5", "--quality", "standard", "--resolution", "1K", "--aspect-ratio", "1:1", "--remove-bg", "standard", "--ref", "pfile_1", "--no-wait"],
        ["image", "generate", "--prompt", "coin spin", "--model", "image-2.6", "--output-format", "gif", "--frames", "16", "--gif-size", "256x256", "--no-wait"],
        ["image", "generate", "--prompt", "dragon", "--model", "nano-banana", "--resolution", "2K", "--aspect-ratio", "16:9", "--no-wait"],
        # Tools
        ["tools", "edit", "--source", "pfile_1", "--prompt", "add cape", "--style-mode", "pixel", "--model", "nano-banana", "--aspect-ratio", "1:1", "--no-wait"],
        ["tools", "clone-prompt", "--prompt", "4 swords", "--count", "4"],
        ["tools", "clone", "--ref", "pfile_1", "--prompt", "4 swords", "--count", "4", "--style-mode", "pixel", "--no-wait"],
        ["tools", "upgrade-prompts", "--source", "pfile_1", "--language", "en"],
        ["tools", "upgrade", "--source", "pfile_1", "--prompt", "sharper armor", "--style-mode", "hd", "--no-wait"],
        ["tools", "multi-view", "--source", "pfile_1", "--style-mode", "pixel", "--direction", "horizontal", "--direction-mode", "mirror", "--no-wait"],
        ["tools", "remove-bg", "--source", "pfile_1", "--style-mode", "hd", "--remove-bg", "advanced", "--no-wait"],
        ["tools", "seamless-loop", "--source", "pfile_1", "--mode", "texture", "--direction", "horizontal", "--crop-only", "--no-wait"],
        ["tools", "normal-map", "--source", "pfile_1", "--no-wait"],
        ["tools", "layer-split", "--source", "pfile_1", "--layers", '[{},{"prompt":"hat"}]', "--style-mode", "pixel", "--no-wait"],
        ["tools", "analyze", "--source", "pfile_1", "--prompt", "describe"],
        # UI
        ["ui", "generate", "--prompt", "RPG inventory", "--mode", "generate", "--aspect-ratio", "16:9", "--no-wait"],
        ["ui", "smart-split", "--source", "pfile_1", "--no-wait"],
        # Maps
        ["maps", "tile-library"],
        ["maps", "texture-library"],
        ["maps", "flat-texture", "--prompt", "grass", "--no-wait"],
        ["maps", "iso-texture", "--prompt", "stone", "--no-wait"],
        ["maps", "flat-tileset", "--prompt", "dungeon", "--template", "dual_grid_15", "--no-wait"],
        ["maps", "iso-tileset", "--prompt", "grass cliff", "--no-wait"],
        ["maps", "pixel-iso", "--prompt", "island", "--ref", "pfile_1", "--no-wait"],
        ["maps", "hd-iso", "--prompt", "island", "--no-wait"],
        ["maps", "pixel-hex", "--prompt", "hex forest", "--ref", "pfile_1", "--no-wait"],
        ["maps", "hd-hex", "--prompt", "hex forest", "--no-wait"],
        ["maps", "pixel-side-scrolling-prefabs"],
        ["maps", "pixel-side-scrolling", "--midground", "cave", "--no-wait"],
        ["maps", "hd-side-scrolling-prefabs"],
        ["maps", "hd-side-scrolling", "--midground", "forest", "--no-wait"],
        ["maps", "expand-prompt", "--source", "pfile_1", "--prompt", "expand right"],
        ["maps", "expand", "--prompt", "expand right", "--target-coord", "0,1", "--neighbor-left", "pfile_1", "--no-wait"],
        ["maps", "expand-export", "--tiles-json", '[{"coord":[0,0],"asset_id":"pfile_1"}]', "--aspect-ratio", "1:1"],
        # Anim
        ["anim", "v2-prompt", "--first-frame", "pfile_1", "--prompt", "slash"],
        ["anim", "v2", "--first-frame", "pfile_1", "--prompt", "slash", "--no-optimize-prompt", "--no-wait"],
        ["anim", "v2", "--first-frame", "pfile_1", "--prompt", "slash", "--optimize-prompt", "--no-wait"],
        ["anim", "omni-ref-prompt", "--ref-image", "pfile_1", "--prompt", "jump"],
        ["anim", "omni-ref", "--ref-image", "pfile_1", "--prompt", "jump", "--no-wait"],
        ["anim", "v1-prompt", "--source", "pfile_1", "--prompt", "idle"],
        ["anim", "v1", "--source", "pfile_1", "--prompt", "idle", "--no-wait"],
        ["anim", "keyframes", "--keyframe", "0=pfile_1", "--keyframe", "7=pfile_2", "--prompt", "attack", "--no-wait"],
        ["anim", "v1-remove-bg", "job_123", "--remove-bg", "advanced", "--no-wait"],
        ["anim", "frame-edit", "--source", "pfile_1", "--prompt", "make armor gold", "--no-wait"],
        # Spine
        ["spine", "templates"],
        ["spine", "generate", "--prompt", "paladin", "--no-wait"],
        ["spine", "inspect", "--source", "pfile_1"],
        ["spine", "part-edit", "--source", "pfile_1", "--selected-parts", part_json, "--prompt", "flaming sword", "--no-wait"],
        ["spine", "part-replace", "--source", "pfile_1", "--selected-parts", part_json, "--replacement", "pfile_2", "--no-wait"],
        ["spine", "atlas-cleanup", "--source", "pfile_1", "--no-wait"],
        ["spine", "full-reskin-estimate", "--source", "pfile_1"],
        ["spine", "full-reskin", "--source", "pfile_1", "--prompt", "cyberpunk", "--no-wait"],
        ["spine", "editor-rebind", "--source", "pfile_1", "--source-revision", hex64, "--editor-revision", hex64, "--origin-revision", hex64_b, "--target-node-id", "node_1", "--joint-targets", '{"root":[0.0,0.0]}', "--no-wait"],
        ["spine", "editor-export-runtime", "--source", "pfile_1"],
        ["spine", "editor-export-project", "--source", "pfile_1"],
        # Audio
        ["audio", "sfx-search", "--q", "coin"],
        ["audio", "sfx-generate", "--prompt", "sword clash", "--no-wait"],
        ["audio", "music", "--prompt", "epic boss battle", "--no-wait"],
        ["audio", "music-remix", "--source", "pfile_1", "--prompt", "8-bit remix", "--no-wait"],
        ["audio", "tts-prompt", "--text", "For the king!"],
        ["audio", "tts", "--text", "For the king!", "--no-wait"],
        ["audio", "voice-clone", "--ref", "pfile_1", "--text", "For the king!", "--no-wait"],
        # Workspace: Account / Custom Workflow / Game Designer / Game Dev
        ["account", "credits"],
        ["account", "credits-summary"],
        ["account", "free-credits"],
        ["account", "benefit", "free_daily"],
        ["account", "media-storage-get"],
        ["account", "media-storage-set", "--media-storage-site", "auto"],
        ["account", "palettes"],
        ["account", "palette-create", "--name", "Retro", "--color", "#112233", "--color", "#aabbcc"],
        ["account", "palette-pin", "--palette-key", "pal_1", "--pinned"],
        ["account", "palette-delete", "pal_1"],
        ["custom-workflow", "templates"],
        ["custom-workflow", "generate", "--workflow-id", "cw_1", "--template", "tpl_1", "--params-json", '{"prompt":"hero"}', "--no-wait"],
        ["game-designer", "allowance"],
        ["game-designer", "active-run"],
        ["game-designer", "run", "--project-id", "proj_1", "--prompt", "design loop", "--no-wait"],
        ["game-designer", "replace", "--project-id", "proj_1", "--message-id", "msg_1", "--prompt", "updated", "--no-wait"],
        ["game-designer", "events", "job_123"],
        ["game-designer", "docs-tree", "--project-id", "proj_1"],
        ["game-designer", "docs-get", "--project-id", "proj_1", "--path", "README.md"],
        ["game-designer", "docs-put", "--project-id", "proj_1", "--path", "README.md", "--base-revision", "1", "--content-file", str(doc_file)],
        ["game-designer", "docs-versions", "--project-id", "proj_1", "--path", "README.md"],
        ["game-designer", "report-refs", "--project-id", "proj_1"],
        ["game-designer", "project-delete", "--project-id", "proj_1"],
        ["game-designer", "cancel", "job_123"],
        ["game-dev", "capabilities"],
        ["game-dev", "list"],
        ["game-dev", "create", "--prompt", "tower defense"],
        ["game-dev", "open", "--project-id", "proj_1"],
        ["game-dev", "read", "--project-id", "proj_1"],
        ["game-dev", "run", "--project-id", "proj_1", "--prompt", "add tower"],
        ["game-dev", "cancel", "--project-id", "proj_1", "--turn-id", "turn_1"],
        ["game-dev", "preview", "--project-id", "proj_1"],
        ["game-dev", "publication", "--project-id", "proj_1"],
        ["game-dev", "publish", "--project-id", "proj_1", "--revision", "1", "--generation", "1", "--build-id", hex64],
        ["game-dev", "unpublish", "--project-id", "proj_1", "--revision", "1", "--generation", "1"],
        ["game-dev", "assets", "--project-id", "proj_1"],
        ["game-dev", "import-asset", "--project-id", "proj_1", "--source", "pfile_1"],
    ]

    for argv in commands:
        captured: list[tuple[str, str, dict | None]] = []

        def fake_request_json(self, method, path, *, json_body=None, **kw):
            captured.append((method, path, json_body))
            if "/jobs/" in path and method == "GET":
                if argv[0] == "asset-from-output":
                    return 200, {
                        "job_id": "job_123",
                        "status": "success",
                        "outputs": [{"output_key": "primary", "media_type": "image", "url": "https://media.meowa.ai/out.png"}],
                    }
                return 200, {"job_id": "job_123", "status": "success", "outputs": []}
            if "/polish-prompt" in path:
                return 200, {"prompt": "polished", "audio_description": "swoosh"}
            return 202, {"job_id": "job_123", "status": "queued", "workflow_name": "test", "outputs": []}

        def fake_binary_post(self, path, json_body, *, target_path, **kw):
            captured.append(("POST", path, json_body))
            return {"saved_path": str(target_path), "bytes": 16}

        with patch.object(MeowaClient, "request_json", fake_request_json), patch.object(
            MeowaClient, "download_binary_post", fake_binary_post
        ):
            rc = meowa.main(["--json", *argv])
        assert rc == 0, f"Command failed: {argv}"
        assert captured, f"No HTTP request emitted by {argv}"
        for method, path, body in captured:
            route = match_route(method, path)
            assert route is not None, f"Unmatched V2 route {method} {path} from {argv}"
            dep = getattr(route, "dependant", None)
            if dep and dep.body_params:
                model_cls = dep.body_params[0].field_info.annotation
                if isinstance(model_cls, type) and issubclass(model_cls, BaseModel):
                    model_cls.model_validate(body if body is not None else {})

    # Live --quote pricing validation across key operations
    quote_cases = [
        ["tools", "edit", "--source", "pfile_1", "--prompt", "cape", "--style-mode", "pixel"],
        ["tools", "edit", "--source", "pfile_1", "--ref", "pfile_2", "--prompt", "cape", "--style-mode", "hd", "--model", "image-2.5"],
        ["anim", "v2", "--first-frame", "pfile_1", "--prompt", "slash"],
        ["anim", "omni-ref", "--ref-image", "pfile_1", "--prompt", "jump"],
        ["image", "generate", "--prompt", "dragon", "--model", "image-2.5", "--ref", "pfile_1"],
        ["pixel", "exact-size", "--width", "64", "--height", "64", "--prompt", "knight"],
        ["ui", "generate", "--prompt", "inventory", "--mode", "generate"],
        ["maps", "flat-tileset", "--prompt", "dungeon", "--template", "dual_grid_15"],
        ["audio", "music-remix", "--source", "pfile_1", "--source-duration", "30", "--prompt", "8-bit"],
    ]
    for argv in quote_cases:
        q_captured: list[dict] = []

        def fake_quote_req(self, method, path, *, json_body=None, **kw):
            if method == "GET" and path.startswith("/api/v2/assets/"):
                return 200, {"asset_id": path.rsplit("/", 1)[-1], "media_type": "image", "width": 512, "height": 512}
            assert method == "POST" and path == "/api/v2/pricing/estimate"
            q_captured.append(json_body)
            return 200, {"estimated_credits": 1}

        with patch.object(MeowaClient, "request_json", fake_quote_req):
            assert meowa.main(["--json", *argv, "--quote"]) == 0
        assert len(q_captured) == 1
        est = v2_pricing._estimate_operation_credits(q_captured[0]["operation"], q_captured[0].get("params") or {})
        assert isinstance(est.get("estimated_credits"), int)


def test_markdown_relative_links_resolve():
    """Every relative markdown link across SKILL.md, references/, and tutorials/ resolves cleanly."""
    import re
    link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    md_files = [
        SKILL_DIR / "SKILL.md",
        SKILL_DIR / "sfx" / "README.md",
        *sorted((SKILL_DIR / "references").glob("*.md")),
        *sorted((SKILL_DIR / "tutorials").rglob("*.md")),
    ]
    broken: list[tuple[str, str]] = []
    for md in md_files:
        text = md.read_text(encoding="utf-8")
        for target in link_re.findall(text):
            clean = target.strip()
            if not clean or clean.startswith(("http://", "https://", "#", "mailto:")):
                continue
            path_part = clean.split("#", 1)[0]
            if not path_part:
                continue
            resolved = (md.parent / path_part).resolve()
            if not resolved.exists():
                broken.append((str(md.relative_to(SKILL_DIR)), clean))
    assert not broken, f"Broken markdown links in skill docs: {broken}"


def test_review_fixes_headers_and_dev_api_key_isolation(monkeypatch, tmp_path):
    """Requests always send X-Meowa-Skill-Name + Version, and DEV_API_KEY never leaks to production."""
    from api import client as api_client

    hdrs = api_client.base_headers("ma_live_abc")
    assert hdrs["X-Meowa-Skill-Name"] == "game-assets"
    assert hdrs["X-Meowa-Skill-Version"] == api_client.MEOWA_CLI_VERSION

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MEOWA_API_KEY", raising=False)
    monkeypatch.delenv("MEOWART_API_KEY", raising=False)
    monkeypatch.setenv("DEV_API_KEY", "unrelated_local_secret")

    prod_client = MeowaClient(api_base="https://api.meowa.ai")
    with pytest.raises(ValueError, match="Meowa authentication is not configured"):
        prod_client.ensure_auth()
    assert prod_client.try_ensure_auth() == ""

    local_client = MeowaClient(api_base="http://127.0.0.1:9901")
    assert local_client.ensure_auth() == "x-dev-key:unrelated_local_secret"


def test_review_fixes_flat_tileset_32px_template_default():
    """maps flat-tileset --tile-size 32 defaults template_id to dual_grid_15_32px unless explicit."""
    captured: list[dict] = []

    def fake_submit(self, path, body, **kwargs):
        captured.append(body)
        return {"job_id": "job_1", "status": "queued"}

    with patch.object(MeowaClient, "submit_and_run", fake_submit):
        assert meowa.main(["maps", "flat-tileset", "--tile-size", "32", "--prompt", "stone", "--no-wait"]) == 0
        assert captured[-1]["template_id"] == "dual_grid_15_32px"

        assert meowa.main(["maps", "flat-tileset", "--tile-size", "64", "--prompt", "stone", "--no-wait"]) == 0
        assert captured[-1]["template_id"] == "dual_grid_15"

        assert meowa.main(["maps", "flat-tileset", "--tile-size", "32", "--template", "dual_grid_pro", "--prompt", "stone", "--no-wait"]) == 0
        assert captured[-1]["template_id"] == "dual_grid_pro"


def test_review_fixes_catalog_download_paginates_past_500(tmp_path):
    """maps tile-download paginates past page 1 when preset_id is beyond offset 500."""
    pages_seen: list[int] = []

    def fake_req(self, method, path, *, params=None, **kwargs):
        assert method == "GET" and path == "/api/v2/maps/tile-library"
        offset = int((params or {}).get("offset") or 0)
        pages_seen.append(offset)
        if offset == 0:
            items = [{"id": f"p_{i}", "url": f"https://media.meowa.ai/p_{i}.png"} for i in range(500)]
            return 200, {"items": items, "total": 600}
        return 200, {
            "items": [{"id": "p_555", "url": "https://media.meowa.ai/p_555.png"}],
            "total": 600,
        }

    def fake_download(self, urls, dest, **kwargs):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"\x89PNG\r\n\x1a\n")
        return "image/png"

    with patch.object(MeowaClient, "request_json", fake_req), patch.object(MeowaClient, "download_public_media", fake_download):
        rc = meowa.main(["maps", "tile-download", "--preset-id", "p_555", "--output-dir", str(tmp_path)])
    assert rc == 0
    assert pages_seen == [0, 500]
    assert (tmp_path / "01_p_555.png").is_file()

    # texture-download also paginates past offset 500
    tex_pages: list[int] = []
    tex_dir = tmp_path / "tex"

    def fake_tex_req(self, method, path, *, params=None, **kwargs):
        assert method == "GET" and path == "/api/v2/maps/texture-library"
        offset = int((params or {}).get("offset") or 0)
        tex_pages.append(offset)
        if offset == 0:
            items = [{"id": f"tex_{i}", "url": f"https://media.meowa.ai/tex_{i}.png"} for i in range(500)]
            return 200, {"items": items, "total": 600}
        return 200, {
            "items": [{"id": "tex_555", "url": "https://media.meowa.ai/tex_555.png"}],
            "total": 600,
        }

    with patch.object(MeowaClient, "request_json", fake_tex_req), patch.object(MeowaClient, "download_public_media", fake_download):
        rc_tex = meowa.main(["maps", "texture-download", "--id", "tex_555", "--output-dir", str(tex_dir)])
    assert rc_tex == 0
    assert tex_pages == [0, 500]
    assert (tex_dir / "01_tex_555.png").is_file()


def test_review_fixes_omni_ref_bg_color_and_v2_duration_choices():
    """omni-ref switches default bg-color to #c6c6c6 under --remove-bg standard; anim v2 constrains duration 1..4."""
    captured: list[dict] = []

    def fake_submit(self, path, body, **kwargs):
        captured.append(body)
        return {"job_id": "job_omni", "status": "queued"}

    with patch.object(MeowaClient, "submit_and_run", fake_submit), patch.object(MeowaClient, "ensure_asset_id", lambda self, s, **kw: s):
        assert meowa.main([
            "anim", "omni-ref", "--ref-image", "pfile_1", "--prompt", "jump",
            "--remove-bg", "standard", "--no-wait",
        ]) == 0
        assert captured[-1]["background_color"] == "#c6c6c6"

        assert meowa.main([
            "anim", "omni-ref", "--ref-image", "pfile_1", "--prompt", "jump",
            "--remove-bg", "standard", "--bg-color", "#00b140", "--no-wait",
        ]) == 0
        assert captured[-1]["background_color"] == "#00b140"

    parser = meowa.build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["anim", "v2", "--first-frame", "pfile_1", "--prompt", "slash", "--duration", "9"])


def test_review_fixes_dynamic_spine_template_pixel_remove_bg_and_post_subcommand_flags():
    """spine generate accepts dynamic templates; pixel template-generate omits remove_bg_method by default; --timeout/--api-base work after subcommand."""
    parser = meowa.build_parser()
    ns_spine = parser.parse_args(["spine", "generate", "--template", "brand_new_template", "--prompt", "hero"])
    assert ns_spine.template == "brand_new_template"

    ns_post = parser.parse_args(["account", "credits", "--api-base", "http://127.0.0.1:9901", "--timeout", "12"])
    assert ns_post.api_base == "http://127.0.0.1:9901"
    assert ns_post.timeout == 12.0

    captured: list[dict] = []

    def fake_submit(self, path, body, **kwargs):
        captured.append(body)
        return {"job_id": "job_px", "status": "queued"}

    with patch.object(MeowaClient, "submit_and_run", fake_submit):
        assert meowa.main(["pixel", "template-generate", "--template", "large_scene_1", "--prompt", "forest", "--no-wait"]) == 0
        assert "remove_bg_method" not in captured[-1]

        assert meowa.main(["pixel", "template-generate", "--template", "large_scene_1", "--prompt", "forest", "--remove-bg", "none", "--no-wait"]) == 0
        assert captured[-1]["remove_bg_method"] == "none"


@pytest.mark.parametrize(("legacy_raw", "expected"), [("1", 2), ("all", 16)])
@pytest.mark.parametrize(
    "cmd",
    [
        ["anim", "v2", "--first-frame", "pfile_1", "--prompt", "walk"],
        ["anim", "v2-prompt", "--first-frame", "pfile_1", "--prompt", "walk"],
        ["anim", "omni-ref", "--ref-image", "pfile_1", "--prompt", "walk"],
        ["anim", "omni-ref-prompt", "--ref-image", "pfile_1", "--prompt", "walk"],
    ],
)
def test_anim_cli_normalizes_legacy_remove_bg_batch_size_and_accepts_advanced(cmd, legacy_raw, expected):
    parser = meowa.build_parser()
    ns = parser.parse_args([*cmd, "--remove-bg-batch-size", legacy_raw])
    assert ns.remove_bg_batch_size == expected
    ns_adv = parser.parse_args([*cmd, "--remove-bg", "advanced"])
    assert ns_adv.remove_bg == "advanced"


def test_anim_cli_remove_bg_batch_size_help_shows_2_4_8_16_and_rejects_invalid():
    parser = meowa.build_parser()
    v2_parser = next(
        a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
    ).choices["anim"]
    v2_sub = next(
        a for a in v2_parser._actions if isinstance(a, argparse._SubParsersAction)
    ).choices["v2"]
    help_text = v2_sub.format_help()
    assert "{2,4,8,16}" in help_text
    assert "{none,standard,advanced}" in help_text
    for bad in ("3", "32", "ALL"):
        with pytest.raises(SystemExit):
            parser.parse_args([
                "anim", "v2", "--first-frame", "pfile_1", "--prompt", "walk",
                "--remove-bg-batch-size", bad,
            ])


def test_anim_cli_omits_remove_bg_batch_size_unless_standard(monkeypatch):
    """P2 #2: anim v2 & omni-ref only send remove_bg_batch_size when --remove-bg standard."""
    from api import animations as anim_cli

    captured: list[tuple[str, dict]] = []

    def fake_submit(self, path, body, **kwargs):
        captured.append((path, dict(body)))
        return {"job_id": "job_cli_test", "status": "queued"}

    monkeypatch.setenv("MEOWA_API_KEY", "test_key")
    monkeypatch.setattr(meowa.MeowaClient, "submit_and_run", fake_submit)

    assert meowa.main([
        "anim", "v2", "--first-frame", "pfile_1", "--prompt", "walk",
        "--remove-bg", "advanced", "--no-optimize-prompt", "--no-wait",
    ]) == 0
    assert captured[-1][0] == "/api/v2/animations/v2/generate"
    assert captured[-1][1]["remove_bg_method"] == "advanced"
    assert "remove_bg_batch_size" not in captured[-1][1]

    assert meowa.main([
        "anim", "v2", "--first-frame", "pfile_1", "--prompt", "walk",
        "--remove-bg", "none", "--no-optimize-prompt", "--no-wait",
    ]) == 0
    assert "remove_bg_batch_size" not in captured[-1][1]

    assert meowa.main([
        "anim", "v2", "--first-frame", "pfile_1", "--prompt", "walk",
        "--remove-bg", "standard", "--remove-bg-batch-size", "4",
        "--no-optimize-prompt", "--no-wait",
    ]) == 0
    assert captured[-1][1]["remove_bg_method"] == "standard"
    assert captured[-1][1]["remove_bg_batch_size"] == 4

    assert meowa.main([
        "anim", "omni-ref", "--ref-image", "pfile_1", "--prompt", "walk",
        "--remove-bg", "advanced", "--no-wait",
    ]) == 0
    assert captured[-1][0] == "/api/v2/animations/v2/omni-reference"
    assert captured[-1][1]["remove_bg_method"] == "advanced"
    assert "remove_bg_batch_size" not in captured[-1][1]

    assert meowa.main([
        "anim", "omni-ref", "--ref-image", "pfile_1", "--prompt", "walk",
        "--remove-bg", "standard", "--remove-bg-batch-size", "8", "--no-wait",
    ]) == 0
    assert captured[-1][1]["remove_bg_method"] == "standard"
    assert captured[-1][1]["remove_bg_batch_size"] == 8
    assert anim_cli is not None


def test_tools_remove_bg_omits_remove_bg_method_unless_explicit(monkeypatch):
    """Static HD/pixel default standard & animated default advanced are resolved server-side when omitted."""
    captured: list[tuple[str, dict]] = []

    def fake_submit(self, path, body, **kwargs):
        captured.append((path, dict(body)))
        return {"job_id": "job_cli_rb", "status": "queued"}

    monkeypatch.setenv("MEOWA_API_KEY", "test_key")
    monkeypatch.setattr(meowa.MeowaClient, "submit_and_run", fake_submit)

    assert meowa.main(["tools", "remove-bg", "--source", "pfile_1", "--style-mode", "hd", "--no-wait"]) == 0
    assert captured[-1][0] == "/api/v2/tools/remove-background"
    assert "remove_bg_method" not in captured[-1][1]

    assert meowa.main([
        "tools", "remove-bg", "--source", "pfile_1", "--style-mode", "hd", "--remove-bg", "advanced", "--no-wait",
    ]) == 0
    assert captured[-1][1]["remove_bg_method"] == "advanced"


def test_layer_split_layers_file_modes_and_marks(tmp_path):
    parser = meowa.build_parser()
    tutorials_dir = SKILL_DIR / "tutorials/layer-split"
    assert (tutorials_dir / "character-layer-split.md").is_file()
    assert (tutorials_dir / "map-layer-split.md").is_file()
    assert not list(tutorials_dir.glob("*.png"))
    assert not list(tutorials_dir.glob("*.json"))

    source_png = tmp_path / "source.png"
    source_png.write_bytes(b"\x89PNG\r\n\x1a\n")
    client = type("Quote", (), {"submit_and_run": lambda self, path, body, **kw: (body, kw)})()
    cases = [
        (
            "character",
            "pixel",
            "1K",
            [
                {"role": "foreground", "name": "cape", "z_index": 0, "prompt": "back cape", "marks": []},
                {"role": "foreground", "name": "body", "z_index": 1, "prompt": "character body", "marks": []},
                {"role": "foreground", "name": "mantle", "z_index": 2, "prompt": "front mantle", "marks": []},
                {"role": "foreground", "name": "belt", "z_index": 3, "prompt": "waist belt", "marks": []},
            ],
        ),
        (
            "map-marked",
            "pixel",
            "2K",
            [
                {"role": "background", "name": "terrain", "z_index": 0, "prompt": "clean terrain"},
                {
                    "role": "foreground",
                    "name": "boat",
                    "z_index": 1,
                    "prompt": "fishing boat",
                    "marks": [{"type": "rect", "bbox": [0.25, 0.65, 0.55, 0.95]}],
                },
            ],
        ),
        (
            "character-brush",
            "hd",
            "1K",
            [
                {"role": "foreground", "name": "body", "z_index": 0, "prompt": "body", "marks": []},
                {
                    "role": "foreground",
                    "name": "eyes",
                    "z_index": 1,
                    "prompt": "both eyes",
                    "marks": [
                        {"type": "brush", "points": [[0.35, 0.3], [0.4, 0.32]], "stroke_width": 0.03},
                        {"type": "brush", "points": [[0.6, 0.3], [0.65, 0.32]], "stroke_width": 0.03},
                    ],
                },
            ],
        ),
    ]
    for name, mode, resolution, layers in cases:
        specs = tmp_path / f"{name}.json"
        specs.write_text(json.dumps(layers), encoding="utf-8")
        args = parser.parse_args([
            "tools", "layer-split", "--source", str(source_png), "--layers", "@" + str(specs),
            "--style-mode", mode, "--resolution", resolution, "--quote",
        ])
        body, call = args.handler(client, args)
        assert call["quote_params"] == {"style_mode": mode, "resolution": resolution, "layer_count": len(layers)}
        assert body["layers"] == layers
        if name == "map-marked":
            assert body["layers"][1]["marks"][0]["type"] == "rect"
        if name == "character-brush":
            assert len(body["layers"][1]["marks"]) == 2


def test_layer_split_region_flag_shorthand_json_and_validation():
    parser = meowa.build_parser()
    client = type(
        "Quote",
        (),
        {
            "ensure_asset_id": lambda self, *a, **kw: "pfile_1",
            "submit_and_run": lambda self, path, body, **kw: (path, body, kw),
        },
    )()
    layers_json = '[{"role":"foreground","prompt":"face"},{"role":"foreground","prompt":"bangs"}]'

    # Normalized CSV shorthand x1,y1,x2,y2
    args_csv = parser.parse_args([
        "tools", "layer-split", "--source", "pfile_1", "--layers", layers_json,
        "--region", "0.75,0.1,0.25,0.5", "--quote",
    ])
    path, body, kw = args_csv.handler(client, args_csv)
    assert path == "/api/v2/tools/image-layer-split"
    assert body["source_region"] == {"bbox": [0.25, 0.1, 0.75, 0.5]}
    assert kw["quote_params"] == {"resolution": "1K", "style_mode": "hd", "layer_count": 2}

    # JSON mask object with rect + erase cutout
    mask_json = '{"marks":[{"type":"rect","bbox":[0.2,0.1,0.8,0.5]},{"type":"erase","points":[[0.25,0.45]],"stroke_width":0.06}]}'
    args_mask = parser.parse_args([
        "tools", "layer-split", "--source", "pfile_1", "--layers", layers_json,
        "--region", mask_json, "--no-wait",
    ])
    _, body_mask, _ = args_mask.handler(client, args_mask)
    assert body_mask["source_region"] == json.loads(mask_json)

    # Omitted --region omits source_region from body
    args_plain = parser.parse_args([
        "tools", "layer-split", "--source", "pfile_1", "--layers", layers_json, "--quote",
    ])
    _, body_plain, _ = args_plain.handler(client, args_plain)
    assert "source_region" not in body_plain

    # Invalid region raises ValueError
    args_bad = parser.parse_args([
        "tools", "layer-split", "--source", "pfile_1", "--layers", layers_json,
        "--region", "0.1,0.2,1.5,0.5", "--quote",
    ])
    with pytest.raises(ValueError, match="normalized between 0 and 1"):
        args_bad.handler(client, args_bad)


def test_layer_split_safe_manifest_preserves_source_size_and_output_bbox(tmp_path):
    from api.download import _build_sanitized_manifest

    manifest = _build_sanitized_manifest(
        job_id="job_split_region_1",
        status_val="success",
        workflow_name="image_layer_split",
        saved_outputs=[{"output_key": "output:0", "local_path": str(tmp_path / "l0.png")}],
        job_payload={
            "result": {
                "prepared_source_path": "/secret/prepared.png",
                "metadata": {
                    "source_size": [1000, 800],
                    "output_size": [400, 300],
                    "output_bbox": [200, 100, 600, 400],
                    "run_dir": "/secret/run",
                    "prompt": "do not leak",
                },
            }
        },
    )
    assert manifest["metadata"] == {
        "source_size": [1000, 800],
        "output_size": [400, 300],
        "output_bbox": [200, 100, 600, 400],
    }

    # Invalid/out-of-bounds output_bbox is silently dropped rather than persisted.
    bad_manifest = _build_sanitized_manifest(
        job_id="job_split_region_2",
        status_val="success",
        workflow_name="image_layer_split",
        saved_outputs=[],
        job_payload={
            "result": {
                "metadata": {
                    "source_size": [400, 300],
                    "output_bbox": [0, 0, 999, 300],
                },
            }
        },
    )
    assert bad_manifest["metadata"] == {"source_size": [400, 300]}


@pytest.mark.parametrize(
    ("operation", "extra_params"),
    [
        ("animations/v2/generate", ["--param", "quality=medium"]),
        ("animations/v2/omni-reference", ["--param", "reference_image_count=1"]),
    ],
)
def test_quote_command_preserves_animation_model_tier(operation, extra_params):
    argv = [
        "--json", "quote", operation,
        "--param", "duration_seconds=2",
        "--param", "resolution=480p",
        "--param", "remove_bg_method=none",
        "--param", "animation_model=pro",
        *extra_params,
    ]
    with patch.object(MeowaClient, "request_json", return_value=(200, {"estimated_credits": 25})) as request:
        assert meowa.main(argv) == 0
    request.assert_called_once()
    assert request.call_args.args == ("POST", "/api/v2/pricing/estimate")
    sent = request.call_args.kwargs["json_body"]
    assert sent["operation"] == operation
    assert sent["params"]["animation_model"] == "pro"
    assert sent["params"]["duration_seconds"] == 2
    assert sent["params"]["resolution"] == "480p"
    assert sent["params"]["remove_bg_method"] == "none"
