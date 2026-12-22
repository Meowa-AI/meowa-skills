"""Comprehensive reproduction & regression tests for all R1 review findings (P0, P1, P2)."""
from __future__ import annotations

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import io
import json
from pathlib import Path
import struct
import sys
from threading import Thread
import time
from unittest.mock import patch
import zipfile
import zlib

import pytest
import requests

SKILL_DIR = Path(__file__).resolve().parents[1] / "skills/game-assets"
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))

import meowa
from api import client as api_client
from api import download as dl
from api.client import MeowaClient


def _make_png_bytes(width: int = 16, height: int = 16) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw = b"".join(b"\x00" + (b"\x40\x80\xc0\xff" * width) for _ in range(height))
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _make_animated_gif(path: Path, frames: int = 4, size: tuple[int, int] = (48, 48), duration_ms: int = 500) -> Path:
    from PIL import Image

    imgs = [Image.new("RGBA", size, (i * 40 % 255, 100, 150, 255)) for i in range(frames)]
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=duration_ms, loop=0)
    return path


def _make_zip_bytes(members: dict[str, bytes], *, compress_type: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compress_type) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _fake_json_response(status_code: int, payload: dict, *, headers: dict[str, str] | None = None, url: str = "") -> requests.Response:
    resp = requests.Response()
    resp.status_code = status_code
    resp.url = url
    resp.headers["Content-Type"] = "application/json"
    for k, v in (headers or {}).items():
        resp.headers[k] = v
    resp._content = json.dumps(payload).encode("utf-8")
    return resp


# =========================================================================
# P0: Fail-closed --quote enforcement, sfx-download --quote, game-designer
# =========================================================================
@pytest.mark.parametrize(
    "argv",
    [
        ["--quote", "game-dev", "publish", "--project-id", "p1", "--revision", "1", "--generation", "1", "--build-id", "a" * 64],
        ["--quote", "game-dev", "unpublish", "--project-id", "p1", "--revision", "1", "--generation", "1"],
        ["--quote", "game-dev", "create", "--prompt", "rpg"],
        ["--quote", "game-dev", "run", "--project-id", "p1", "--prompt", "add sword"],
        ["--quote", "game-designer", "replace", "--project-id", "p1", "--message-id", "m1", "--prompt", "redo"],
        ["--quote", "spine", "atlas-cleanup", "--source", "pfile_1"],
        ["--quote", "spine", "editor-rebind", "--source", "pfile_1", "--source-revision", "a" * 64, "--editor-revision", "a" * 64, "--origin-revision", "b" * 64, "--target-node-id", "n1", "--joint-targets", '{"root":[0,0]}'],
        ["--quote", "cancel", "job_1"],
        ["--quote", "upload", "some_file.png"],
    ],
)
def test_p0_unsupported_quote_fails_closed_before_any_http(monkeypatch, capsys, argv):
    def forbid_http(*args, **kwargs):
        pytest.fail("Unsupported --quote command MUST NOT make any HTTP call")

    monkeypatch.setattr(requests.sessions.Session, "send", forbid_http)
    rc = meowa.main(argv)
    assert rc == 2
    assert "--quote is not supported" in capsys.readouterr().err


def test_p0_sfx_download_quote_never_posts_mutating_download(monkeypatch, capsys):
    calls: list[tuple[str, str, dict | None]] = []

    def fake_send(session, request, **kwargs):
        body = json.loads(request.body.decode("utf-8")) if request.body else None
        calls.append((request.method, request.url, body))
        if request.url.endswith("/api/v2/account/benefits/sfx_library_download"):
            return _fake_json_response(
                200,
                {
                    "benefit_key": "sfx_library_download",
                    "channel": "api",
                    "is_member": True,
                    "daily_free": 20,
                    "used_today": 20,
                    "free_remaining": 0,
                    "overage_credits": 2,
                },
                url=request.url,
            )
        if request.url.endswith("/api/v2/pricing/estimate"):
            return _fake_json_response(
                200,
                {
                    "operation": "sfx/library/download",
                    "currency": "credits",
                    "estimated_credits": 2,
                    "min_credits": 0,
                    "max_credits": 2,
                    "settlement": "daily_free_quota_or_overage",
                },
                url=request.url,
            )
        pytest.fail(f"Unexpected mutating or unknown URL during sfx-download --quote: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_test")

    rc = meowa.main(["audio", "sfx-download", "--id", "ui_click/ui_click_01", "--allow-charge", "--quote", "--json"])
    assert rc == 0
    assert not any("/download" in url for _, url, _ in calls)
    assert any(url.endswith("/api/v2/pricing/estimate") for _, url, _ in calls)
    out = json.loads(capsys.readouterr().out)
    assert out["estimated_credits"] == 2
    assert out["model_count"] == 1
    assert out["benefit"]["free_remaining"] == 0


def test_p0_game_designer_run_quote_sends_empty_params(monkeypatch, capsys):
    captured: list[dict] = []

    def fake_send(session, request, **kwargs):
        captured.append(json.loads(request.body.decode("utf-8")))
        return _fake_json_response(
            200,
            {
                "operation": "game-designer/runs",
                "currency": "credits",
                "estimated_credits": 0,
                "min_credits": 0,
                "max_credits": None,
                "settlement": "token_metered_with_monthly_allowance",
            },
            url=request.url,
        )

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    rc = meowa.main(["game-designer", "run", "--prompt", "rpg loop", "--quote", "--json"])
    assert rc == 0
    assert captured == [{"operation": "game-designer/runs", "params": {}}]
    out = json.loads(capsys.readouterr().out)
    assert out["settlement"] == "token_metered_with_monthly_allowance"
    assert out["max_credits"] is None


# =========================================================================
# P1: Authenticated quotes & lazy task token resolution
# =========================================================================
def test_p1_custom_workflow_quote_sends_auth_and_requires_credentials(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MEOWA_API_KEY", raising=False)
    monkeypatch.delenv("MEOWART_API_KEY", raising=False)
    monkeypatch.delenv("DEV_API_KEY", raising=False)
    monkeypatch.setattr(api_client, "_read_dotenv_value", lambda _k: "")

    def forbid_http(*args, **kwargs):
        pytest.fail("Unauthenticated custom-workflow --quote must fail locally before HTTP")

    monkeypatch.setattr(requests.sessions.Session, "send", forbid_http)
    assert meowa.main(["custom-workflow", "generate", "--workflow-id", "W", "--template", "T", "--quote"]) == 1

    seen_headers: list[dict] = []

    def fake_send(session, request, **kwargs):
        seen_headers.append(dict(request.headers))
        return _fake_json_response(200, {"estimated_credits": 10}, url=request.url)

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_cw_secret")
    assert meowa.main(["custom-workflow", "generate", "--workflow-id", "W", "--template", "T", "--quote", "--json"]) == 0
    assert seen_headers[0].get("Authorization") == "Bearer ma_live_cw_secret"


def test_p2_fresh_client_resolves_env_task_token_before_media_access(monkeypatch):
    monkeypatch.setenv("MEOWA_API_KEY", "mjob_fresh_task_1")
    client = MeowaClient(api_base="https://api.meowa.ai")

    def forbid_request(*args, **kwargs):
        pytest.fail("Fresh client with env mjob_ token must NEVER call /api/v2/media/access")

    monkeypatch.setattr(client, "request_json", forbid_request)
    url, headers = client.resolve_media_url("/api/project-assets/ui/123/download")
    assert url == "https://api.meowa.ai/api/project-assets/ui/123/download"
    assert headers and headers.get("Authorization") == "Bearer mjob_fresh_task_1"


# =========================================================================
# P1: Asset-dependent & role-dependent quotes
# =========================================================================
def test_p1_asset_and_role_dependent_quotes(monkeypatch, tmp_path):
    gif_path = _make_animated_gif(tmp_path / "walk.gif", frames=4, size=(64, 64), duration_ms=750)
    png_path = tmp_path / "big.png"
    png_path.write_bytes(_make_png_bytes(1536, 1536))

    captured: list[tuple[str, str, dict | None, dict]] = []

    def fake_send(session, request, **kwargs):
        body = json.loads(request.body.decode("utf-8")) if request.body else None
        captured.append((request.method, request.url, body, dict(request.headers)))
        return _fake_json_response(200, {"estimated_credits": 12}, url=request.url)

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_quote_tok")

    # 1. anim omni-ref with remote asset ID preserves reference_video_asset_ids + sends auth
    assert meowa.main(["anim", "omni-ref", "--ref-video", "pfile_video_1", "--prompt", "jump", "--quote", "--json"]) == 0
    assert captured[-1][2]["params"]["reference_video_asset_ids"] == ["pfile_video_1"]
    assert captured[-1][3].get("Authorization") == "Bearer ma_live_quote_tok"

    # 2. anim omni-ref with local GIF probes duration (4 * 0.75s = 3.0s)
    assert meowa.main(["anim", "omni-ref", "--ref-video", str(gif_path), "--prompt", "jump", "--quote", "--json"]) == 0
    assert captured[-1][2]["params"]["reference_video_duration_seconds"] == pytest.approx(3.0)

    # 3. anim frame-edit with local GIF probes frame_count & width/height
    assert meowa.main(["anim", "frame-edit", "--source", str(gif_path), "--prompt", "gold", "--quote", "--json"]) == 0
    fe_params = captured[-1][2]["params"]
    assert fe_params["frame_count"] == 4
    assert fe_params["width"] == 64 and fe_params["height"] == 64

    # 4. tools remove-bg with local GIF probes animated-image + frame_count
    assert meowa.main(["tools", "remove-bg", "--source", str(gif_path), "--quote", "--json"]) == 0
    rb_params = captured[-1][2]["params"]
    assert rb_params["media_kind"] == "animated-image"
    assert rb_params["frame_count"] == 4

    # 5. tools edit / clone / upgrade with local PNG pass width & height
    assert meowa.main(["tools", "edit", "--source", str(png_path), "--style-mode", "hd", "--model", "image-2.5", "--quote", "--json"]) == 0
    assert captured[-1][2]["params"]["width"] == 1536 and captured[-1][2]["params"]["height"] == 1536

    assert meowa.main(["tools", "clone", "--ref", str(png_path), "--quote", "--json"]) == 0
    assert captured[-1][2]["params"]["width"] == 1536 and captured[-1][2]["params"]["height"] == 1536

    assert meowa.main(["tools", "upgrade", "--source", str(png_path), "--prompt", "v2", "--style-mode", "hd", "--quote", "--json"]) == 0
    assert captured[-1][2]["params"]["width"] == 1536 and captured[-1][2]["params"]["height"] == 1536

    # 6. ui generate --mode precise sets has_canvas_reference accurately
    assert meowa.main(["ui", "generate", "--mode", "precise", "--ref", str(png_path), "--quote", "--json"]) == 0
    assert captured[-1][2]["params"]["has_canvas_reference"] is True
    assert captured[-1][2]["params"]["reference_image_count"] == 1

    assert meowa.main(["ui", "generate", "--mode", "precise", "--style-ref", str(png_path), "--quote", "--json"]) == 0
    assert captured[-1][2]["params"]["has_canvas_reference"] is False
    assert captured[-1][2]["params"]["reference_image_count"] == 1

    # 7. maps pixel-side-scrolling passes input_assets roles & derives target_layers from prompts
    assert meowa.main([
        "maps", "pixel-side-scrolling",
        "--background-layer-file", str(png_path),
        "--midground", "cave",
        "--quote", "--json",
    ]) == 0
    ss_params = captured[-1][2]["params"]
    assert ss_params["input_assets"] == [{"role": "background_layer", "asset_id": "quote_background_layer", "ordinal": 0}]
    assert ss_params["target_layers"] == ["midground"]


# =========================================================================
# P1: Synchronous anim v1-remove-bg & tools analyze text-only / poll
# =========================================================================
def test_p1_anim_v1_remove_bg_downloads_synchronous_200_outputs_without_polling(monkeypatch, tmp_path, capsys):
    transparent_bytes = _make_png_bytes(16, 16)
    seen_post_urls: list[str] = []

    def fake_send(session, request, **kwargs):
        seen_post_urls.append(f"{request.method} {request.url}")
        if request.url.endswith("/api/v2/animations/v1/jobs/job_orig/remove-background"):
            return _fake_json_response(
                200,
                {
                    "job_id": "job_orig",
                    "status": "success",
                    "outputs": [
                        {
                            "output_key": "primary",
                            "url": "https://media.meowa.ai/transparent.png",
                            "media_type": "image",
                            "mime_type": "image/png",
                            "role": "primary",
                            "rendering_mode": "pixelated",
                        }
                    ],
                },
                url=request.url,
            )
        pytest.fail(f"Must NOT poll /api/v2/jobs/job_orig for sync 200 v1-remove-bg! Got: {request.url}")

    class FakeImgResp:
        status_code = 200
        headers = {"Content-Type": "image/png", "Content-Length": str(len(transparent_bytes))}
        def raise_for_status(self): pass
        def iter_content(self, chunk_size=65536): yield transparent_bytes
        def close(self): pass

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setattr(dl.requests, "get", lambda url, **kw: FakeImgResp())
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")

    rc = meowa.main(["anim", "v1-remove-bg", "job_orig", "--output-dir", str(tmp_path), "--json"])
    assert rc == 0
    assert len(seen_post_urls) == 1
    out = json.loads(capsys.readouterr().out)
    assert len(out["outputs"]) == 1
    output = Path(out["outputs"][0]["path"])
    assert output.parent.name == "job_orig-anim-v1-rmbg"
    assert output.read_bytes() == transparent_bytes


def test_p1_tools_analyze_and_poll_preserve_structured_json_analysis(monkeypatch, tmp_path, capsys):
    analysis_job = {
        "job_id": "job_an_1",
        "status": "success",
        "workflow_name": "image_analysis",
        "outputs": [],
        "result": {
            "output_mode": "json",
            "analysis": {
                "pose": "standing",
                "note": "clean sprite https://secret.example/x?token=BAD_SECRET",
            },
        },
    }

    def fake_send(session, request, **kwargs):
        if request.url.endswith("/api/v2/tools/image-analysis"):
            return _fake_json_response(202, {"job_id": "job_an_1", "status": "queued"}, url=request.url)
        if "/api/v2/jobs/job_an_1" in request.url:
            return _fake_json_response(200, analysis_job, url=request.url)
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")

    # 1. Direct tools analyze waiting run
    assert meowa.main(["tools", "analyze", "--source", "pfile_1", "--prompt", "inspect", "--output-dir", str(tmp_path), "--json"]) == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["output_mode"] == "json"
    assert out1["analysis"]["pose"] == "standing"
    assert "BAD_SECRET" not in json.dumps(out1)

    # 2. Recovery via `meowa.py poll` (with download)
    assert meowa.main(["poll", "job_an_1", "--output-dir", str(tmp_path / "rec"), "--json"]) == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["output_mode"] == "json"
    assert out2["analysis"]["pose"] == "standing"

    # 3. Recovery via `meowa.py poll --no-download`
    assert meowa.main(["poll", "job_an_1", "--no-download", "--json"]) == 0
    out3 = json.loads(capsys.readouterr().out)
    assert out3["output_mode"] == "json"
    assert out3["analysis"]["pose"] == "standing"


# =========================================================================
# P1: Idempotency, Game Designer receipt IDs, predictable CLI errors
# =========================================================================
def test_p1_idempotency_game_dev_anim_v2_and_tts(monkeypatch):
    seen: list[tuple[str, dict, dict]] = []

    def fake_send(session, request, **kwargs):
        seen.append((request.url, json.loads(request.body.decode("utf-8")), dict(request.headers)))
        return _fake_json_response(202, {"job_id": "j1", "status": "queued"}, url=request.url)

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")

    # game-dev run bridges root --idempotency-key into request_id
    rc = meowa.main(["--idempotency-key", "stable-key-12345678", "game-dev", "run", "--project-id", "p1", "--prompt", "build"])
    assert rc == 0
    assert seen[-1][1]["request_id"] == "stable-key-12345678"
    assert seen[-1][2].get("Idempotency-Key") == "stable-key-12345678"

    # Conflicting --idempotency-key and --request-id rejected with exit code 2
    assert meowa.main([
        "--idempotency-key", "stable-key-11111111",
        "game-dev", "run", "--project-id", "p1", "--prompt", "build", "--request-id", "stable-key-22222222",
    ]) == 2

    # anim v2 with --idempotency-key skips implicit repolish
    seen.clear()
    assert meowa.main(["anim", "v2", "--first-frame", "pfile_1", "--prompt", "slash", "--idempotency-key", "k-anim-1", "--no-wait", "--json"]) == 0
    assert len(seen) == 1 and seen[0][0].endswith("/api/v2/animations/v2/generate")
    assert seen[0][1]["prompt"] == "slash"

    # anim v2 with explicit --optimize-prompt + --idempotency-key exits with code 2
    assert meowa.main(["anim", "v2", "--first-frame", "pfile_1", "--prompt", "slash", "--optimize-prompt", "--idempotency-key", "k-anim-2", "--no-wait"]) == 2

    # audio tts with --optimize-prompt + --idempotency-key exits with code 2
    assert meowa.main(["audio", "tts", "--text", "hi", "--optimize-prompt", "--idempotency-key", "k-tts-1", "--no-wait"]) == 2


def test_p1_game_designer_waiting_run_retains_continuation_ids(monkeypatch, tmp_path, capsys):
    def fake_send(session, request, **kwargs):
        if request.url.endswith("/api/v2/game-designer/runs"):
            return _fake_json_response(
                202,
                {
                    "job_id": "gd_job_1",
                    "run_id": "gd_job_1",
                    "status": "queued",
                    "project_id": "proj_auto_99",
                    "thread_id": "thread_auto_88",
                    "accepted_message_id": "msg_77",
                    "stream_url": "/api/v2/game-designer/runs/gd_job_1/stream",
                    "events_url": "/api/v2/game-designer/runs/gd_job_1/events",
                },
                url=request.url,
            )
        if "/api/v2/jobs/gd_job_1" in request.url:
            return _fake_json_response(
                200,
                {"job_id": "gd_job_1", "status": "success", "workflow_name": "game_designer", "outputs": []},
                url=request.url,
            )
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")

    assert meowa.main(["game-designer", "run", "--prompt", "design rpg", "--output-dir", str(tmp_path), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["project_id"] == "proj_auto_99"
    assert out["thread_id"] == "thread_auto_88"
    assert out["accepted_message_id"] == "msg_77"
    assert out["run_id"] == "gd_job_1"
    assert out["events_url"] == "/api/v2/game-designer/runs/gd_job_1/events"


def test_p1_predictable_cli_combinations(monkeypatch):
    seen: list[tuple[str, dict]] = []

    def fake_send(session, request, **kwargs):
        seen.append((request.url, json.loads(request.body.decode("utf-8"))))
        return _fake_json_response(202, {"job_id": "j1", "status": "queued"}, url=request.url)

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")

    # 1. ui generate --mode extract --ref pfile_x promotes to source_asset_id
    assert meowa.main(["ui", "generate", "--mode", "extract", "--ref", "pfile_x", "--no-wait", "--json"]) == 0
    assert seen[-1][1]["source_asset_id"] == "pfile_x"
    assert seen[-1][1]["reference_asset_ids"] == []

    # 2. tools clone --model nano-banana defaults quality to standard
    assert meowa.main(["tools", "clone", "--model", "nano-banana", "--ref", "pfile_x", "--no-wait", "--json"]) == 0
    assert seen[-1][1]["quality"] == "standard"

    # 3. tools clone --model nano-banana --quality detailed rejected locally
    assert meowa.main(["tools", "clone", "--model", "nano-banana", "--quality", "detailed", "--ref", "pfile_x", "--no-wait"]) == 1

    # 4. audio music --ref theme.wav rejected locally before any HTTP call
    count_before = len(seen)
    assert meowa.main(["audio", "music", "--ref", "theme.wav", "--prompt", "boss", "--no-wait"]) == 1
    assert len(seen) == count_before


# =========================================================================
# P1: Security — Exact Origin, No Redirects on JSON, Origin Allowlist,
#     403 Refresh Identity, Manifest/Error Sanitization, Atomic Staging, ZIPs
# =========================================================================
def test_p1_port_aware_origin_check_and_no_json_redirects(monkeypatch, tmp_path):
    assert dl._should_send_auth_headers("https://api.meowa.ai/api/v2/x", auth_origin="https://api.meowa.ai") is True
    assert dl._should_send_auth_headers("https://api.meowa.ai:443/api/v2/x", auth_origin="https://api.meowa.ai") is True
    assert dl._should_send_auth_headers("https://api.meowa.ai:8443/api/v2/x", auth_origin="https://api.meowa.ai") is False

    # JSON client disables allow_redirects and rejects 302 responses
    captured_kwargs: list[dict] = []

    def fake_request(method, url, **kwargs):
        captured_kwargs.append(kwargs)
        return _fake_json_response(302, {}, headers={"Location": "https://evil.example/steal"}, url=url)

    monkeypatch.setattr(api_client.requests, "request", fake_request)
    client = MeowaClient(api_base="https://api.meowa.ai", api_key="x-dev-key:SECRET")
    with pytest.raises(api_client.MeowaApiError, match="Unexpected HTTP redirect"):
        client.request_json("GET", "/api/v2/account/credits")
    assert captured_kwargs[0]["allow_redirects"] is False


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://evil.example/final.png",
        "https://169.254.169.254/latest/meta-data/",
        "https://127.0.0.1/internal.png",
        "https://10.0.0.5/secret.png",
        "https://api.meowa.ai:8443/api/v2/media/1",
        "https://storage.googleapis.com:8443/bucket/a.png",
    ],
)
def test_p1_unauthorized_media_origins_rejected(tmp_path, bad_url):
    assert dl.is_authorized_media_url(bad_url) is False
    with pytest.raises(ValueError, match="unauthorized media download origin"):
        dl.download_file(bad_url, tmp_path / "x.png", require_media=True)


def test_p1_blocked_intermediate_output_keys_rejected():
    payload = {
        "job_id": "j_blk",
        "status": "success",
        "outputs": [
            {"output_key": "debug_mask", "media_type": "image", "url": "https://media.meowa.ai/d.png"},
            {"output_key": "intermediate_grid", "media_type": "image", "url": "https://media.meowa.ai/g.png"},
            {"output_key": "raw_image", "media_type": "image", "url": "https://media.meowa.ai/r.png"},
            {"output_key": "primary", "media_type": "image", "url": "https://media.meowa.ai/ok.png"},
        ],
    }
    extracted = dl._extract_v2_downloadable_outputs(payload)
    assert [e["output_key"] for e in extracted] == ["primary"]


def test_p1_403_refresh_rejects_mismatched_job_and_matches_reordered_identity(tmp_path, monkeypatch):
    def _resp_403(url):
        class R:
            status_code = 403
            headers = {"Content-Type": "application/xml"}
            content = b"<Error><Code>AccessDenied</Code></Error>"
            def raise_for_status(self): raise requests.HTTPError("403", response=self)
            def close(self): pass
        return R()

    def _resp_ok(body):
        class R:
            status_code = 200
            headers = {"Content-Type": "image/png", "Content-Length": str(len(body))}
            def raise_for_status(self): pass
            def iter_content(self, chunk_size=65536): yield body
            def close(self): pass
        return R()

    # 1. Mismatched job_id in refresh is rejected
    monkeypatch.setattr(dl.requests, "get", lambda url, **kw: _resp_403(url))
    with pytest.raises(RuntimeError):
        dl.save_v2_job_outputs(
            job_payload={"job_id": "job_expected", "status": "success", "outputs": [{"output_key": "a", "media_type": "image", "url": "https://media.meowa.ai/a.png?Signature=OLD"}]},
            output_dir=tmp_path / "mismatch",
            resolve_media_url=None,
            refresh_job=lambda: {"job_id": "job_WRONG", "status": "success", "outputs": [{"output_key": "a", "media_type": "image", "url": "https://media.meowa.ai/a.png?Signature=NEW"}]},
        )

    # 2. Reordered refresh [b, a] matches strictly by (output_key, occurrence_index)
    def fake_get(url, **kw):
        if "OLD" in url:
            return _resp_403(url)
        return _resp_ok(b"bytes-" + url.rsplit("/", 1)[-1].split("?")[0].encode())

    monkeypatch.setattr(dl.requests, "get", fake_get)
    manifest = dl.save_v2_job_outputs(
        job_payload={
            "job_id": "job_reorder",
            "status": "success",
            "outputs": [
                {"output_key": "a", "media_type": "image", "url": "https://media.meowa.ai/a.png?Signature=OLD"},
                {"output_key": "b", "media_type": "image", "url": "https://media.meowa.ai/b.png?Signature=OLD"},
            ],
        },
        output_dir=tmp_path / "reorder",
        resolve_media_url=None,
        refresh_job=lambda: {
            "job_id": "job_reorder",
            "status": "success",
            "outputs": [
                {"output_key": "b", "media_type": "image", "url": "https://media.meowa.ai/b.png?Signature=NEW"},
                {"output_key": "a", "media_type": "image", "url": "https://media.meowa.ai/a.png?Signature=NEW"},
            ],
        },
    )
    by_key = {item["output_key"]: Path(item["path"]).read_bytes() for item in manifest["outputs"]}
    assert by_key == {"a": b"bytes-a.png", "b": b"bytes-b.png"}


def test_p1_manifest_bbox_sprite_names_and_version_header_sanitization(tmp_path, monkeypatch, capsys):
    # bbox & sprite_names sanitization
    manifest = dl._build_sanitized_manifest(
        job_id="j_san",
        status_val="success",
        workflow_name="ui_gen",
        saved_outputs=[],
        job_payload={
            "result": {
                "bbox": [[10, 20, 30, 40], "https://evil.example/leak?token=SECRET", {"x": 1, "y": 2, "w": 3, "h": 4}, {"evil_key": 1}],
                "sprite_names": ["btn_ok", "https://leak.example/x", "ma_live_SECRET123", "../escape"],
            }
        },
    )
    assert manifest["metadata"]["bbox"] == [[10, 20, 30, 40], {"x": 1, "y": 2, "w": 3, "h": 4}]
    assert manifest["metadata"]["sprite_names"] == ["btn_ok"]

    # Strict version header validation (ignores malformed version or external origin)
    monkeypatch.setattr(api_client, "_version_warning_emitted", False)
    bad_ver_resp = _fake_json_response(200, {}, headers={"X-Meowa-Skill-Latest-Version": "2099.01.01.1;evil"}, url="https://api.meowa.ai/api/v2/pricing")
    api_client._check_version_headers(bad_ver_resp, source_url="https://api.meowa.ai/api/v2/pricing", api_origin=("https", "api.meowa.ai", 443))
    assert capsys.readouterr().err == ""

    ext_ver_resp = _fake_json_response(200, {}, headers={"X-Meowa-Skill-Latest-Version": "2099.01.01.1"}, url="https://storage.googleapis.com/x.png")
    api_client._check_version_headers(ext_ver_resp, source_url="https://storage.googleapis.com/x.png", api_origin=("https", "api.meowa.ai", 443))
    assert capsys.readouterr().err == ""

    # poll view sanitizes raw error
    view = meowa._sanitize_job_view({"job_id": "j1", "status": "failed", "error": "Failed Bearer ma_live_SECRET at /app/tmp/x.png"})
    assert "ma_live_SECRET" not in (view["error"] or "")
    assert "/app/tmp/x.png" not in (view["error"] or "")


def test_p1_spine_display_name_traversal_slugged_and_zip_integrity(monkeypatch, tmp_path):
    valid_spine_zip = _make_zip_bytes({"hero.json": b"{}", "hero.atlas": b"hero.png\n", "hero.png": _make_png_bytes()})
    bad_empty_zip = _make_zip_bytes({})

    class FakeZipResp:
        def __init__(self, body: bytes):
            self.status_code = 200
            self.headers = {"Content-Type": "application/zip"}
            self._body = body
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def iter_content(self, chunk_size=65536): yield self._body

    out_dir = tmp_path / "exports"
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")
    monkeypatch.setattr(api_client.requests, "post", lambda *a, **kw: FakeZipResp(valid_spine_zip))
    rc = meowa.main([
        "spine", "editor-export-runtime",
        "--source", "pfile_spine_1",
        "--display-name", "../../evil/hero",
        "--output-dir", str(out_dir),
        "--json",
    ])
    assert rc == 0
    saved_files = list(out_dir.glob("*.zip"))
    assert len(saved_files) == 1
    assert saved_files[0].resolve().is_relative_to(out_dir.resolve())
    assert ".." not in saved_files[0].name

    # Empty ZIP rejected
    monkeypatch.setattr(api_client.requests, "post", lambda *a, **kw: FakeZipResp(bad_empty_zip))
    assert meowa.main([
        "spine", "editor-export-runtime",
        "--source", "pfile_spine_1",
        "--out", str(tmp_path / "bad.zip"),
    ]) == 1
    assert not (tmp_path / "bad.zip").exists()

    # Corrupt CRC ZIP rejected before publishing
    corrupt_zip = bytearray(valid_spine_zip)
    idx = corrupt_zip.find(b"hero.png\n")
    if idx != -1:
        corrupt_zip[idx] ^= 0xFF
    else:
        corrupt_zip[-30] ^= 0xFF
    monkeypatch.setattr(api_client.requests, "post", lambda *a, **kw: FakeZipResp(bytes(corrupt_zip)))
    assert meowa.main([
        "spine", "editor-export-runtime",
        "--source", "pfile_spine_1",
        "--out", str(tmp_path / "corrupt.zip"),
    ]) == 1
    assert not (tmp_path / "corrupt.zip").exists()

    # Missing required .atlas file in Spine runtime ZIP rejected
    missing_atlas_zip = _make_zip_bytes({"hero.json": b"{}"})
    monkeypatch.setattr(api_client.requests, "post", lambda *a, **kw: FakeZipResp(missing_atlas_zip))
    assert meowa.main([
        "spine", "editor-export-runtime",
        "--source", "pfile_spine_1",
        "--out", str(tmp_path / "no_atlas.zip"),
    ]) == 1
    assert not (tmp_path / "no_atlas.zip").exists()

    # Atomic exclusive staging: pre-existing symlink at final_outputs.json is replaced, NOT followed!
    victim = tmp_path / "victim.txt"
    victim.write_text("DO_NOT_TOUCH", encoding="utf-8")
    link_dest = tmp_path / "final_outputs.json"
    link_dest.symlink_to(victim)
    dl.atomic_write_text(link_dest, '{"ok": true}\n')
    assert victim.read_text(encoding="utf-8") == "DO_NOT_TOUCH"
    assert not link_dest.is_symlink()
    assert json.loads(link_dest.read_text(encoding="utf-8")) == {"ok": True}


def test_p1_smart_ui_package_requires_digest_and_propagates_failure(tmp_path, monkeypatch):
    png_bytes = _make_png_bytes()

    class FakeImgResp:
        status_code = 200
        headers = {"Content-Type": "image/png", "Content-Length": str(len(png_bytes))}
        def raise_for_status(self): pass
        def iter_content(self, chunk_size=65536): yield png_bytes
        def close(self): pass

    monkeypatch.setattr(dl.requests, "get", lambda *a, **kw: FakeImgResp())

    # Preview succeeds, but Smart UI package lacks sha256/byte_size -> MUST fail whole job!
    with pytest.raises(RuntimeError, match="required deliverable failed"):
        dl.save_v2_job_outputs(
            job_payload={
                "job_id": "job_ui_1",
                "status": "success",
                "workflow_name": "ui_package_gen",
                "outputs": [
                    {"output_key": "primary", "role": "primary", "media_type": "image", "url": "https://media.meowa.ai/prev.png"},
                    {"output_key": "package", "role": "package", "media_type": "archive", "url": "https://media.meowa.ai/pkg.zip"},
                ],
            },
            output_dir=tmp_path / "ui_fail",
            resolve_media_url=None,
            refresh_job=None,
        )
    assert not (tmp_path / "ui_fail" / "final_outputs.json").exists()


def test_p2_game_dev_source_zip_rejects_case_insensitive_duplicates(tmp_path):
    dup_zip = _make_zip_bytes({"src/App.ts": b"export {};", "src/app.ts": b"export {};"}, compress_type=zipfile.ZIP_STORED)
    with pytest.raises(ValueError, match="invalid_source_export"):
        dl.validate_and_save_game_source_zip(dup_zip, tmp_path)


# =========================================================================
# P1/P2: map-preview.py Host 403, shared 64 MiB budget, containment, offline
# =========================================================================
def _load_map_preview_module():
    spec = importlib.util.spec_from_file_location("map_preview_mod", SKILL_DIR / "scripts/map-preview.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_p1_map_preview_host_header_403_and_offline_export_and_containment(tmp_path):
    mp = _load_map_preview_module()
    png = tmp_path / "tile.png"
    png.write_bytes(_make_png_bytes(16, 16))

    # 1. Host header check on GET and HEAD
    handler_cls = mp.make_handler(
        "/",
        {"mode": "isometric", "images": [{"name": "tile.png", "src": "media/0"}]},
        [mp.MediaAsset("0", "tile.png", "image/png", png.read_bytes())],
        b"<html></html>",
        b"// helper",
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    session = requests.Session()
    session.trust_env = False
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        assert session.get(f"{base}/api/config").status_code == 200
        assert session.head(f"{base}/media/0").status_code == 200
        # DNS rebinding attempt with non-loopback Host header MUST get 403 on GET & HEAD!
        assert session.get(f"{base}/api/config", headers={"Host": f"evil.attacker:{server.server_port}"}).status_code == 403
        assert session.head(f"{base}/media/0", headers={"Host": "evil.attacker"}).status_code == 403
        assert session.get(f"{base}/", headers={"Host": f"127.0.0.1:{server.server_port + 1}"}).status_code == 403
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    # 2. Containment check rejects config JSON escaping its directory
    sub = tmp_path / "cfgdir"
    sub.mkdir()
    outside = tmp_path / "outside.png"
    outside.write_bytes(_make_png_bytes(8, 8))
    cfg_file = sub / "preview.json"
    cfg_file.write_text(json.dumps({"mode": "isometric", "images": ["../outside.png"]}), encoding="utf-8")
    args = mp.build_parser().parse_args(["--config", str(cfg_file)])
    with pytest.raises(ValueError, match="escapes authorized directory"):
        mp.build_runtime(args)

    # 3. Shared byte budget enforced across libraries
    budget = mp._ByteBudget(remaining=10)
    with pytest.raises(ValueError, match="preview limit"):
        budget.read_bounded(png)

    # 4. Offline export sets `"offline":true` and skips api/config fetch when served over HTTP
    out_html = tmp_path / "side.html"
    args_ss = mp.build_parser().parse_args([
        "--mode", "side-scrolling",
        "--background", str(png), "--midground", str(png), "--foreground", str(png),
        "--export-html", str(out_html),
    ])
    mp.export_html(args_ss)
    html_text = out_html.read_text(encoding="utf-8")
    assert '"offline":true' in html_text
    assert "!embedded.offline" in html_text


# =========================================================================
# P2: asset-from-output, conditional defaults, model/ref caps, paid hooks,
#     upload ceiling, strict asset ID grammar, .env parser
# =========================================================================
def test_p2_asset_from_output_fetches_real_key_and_checks_bounds(monkeypatch):
    calls: list[tuple[str, str, dict | None]] = []

    def fake_send(session, request, **kwargs):
        body = json.loads(request.body.decode("utf-8")) if request.body else None
        calls.append((request.method, request.url, body))
        if request.url.endswith("/api/v2/jobs/job_anim_1"):
            return _fake_json_response(
                200,
                {
                    "job_id": "job_anim_1",
                    "status": "success",
                    "outputs": [
                        {"output_key": "primary", "media_type": "image", "url": "https://media.meowa.ai/1.webp"},
                        {"output_key": "gif", "media_type": "image", "url": "https://media.meowa.ai/1.gif"},
                    ],
                },
                url=request.url,
            )
        if request.url.endswith("/api/v2/assets/from-output"):
            return _fake_json_response(200, {"asset_id": "pfile_reg_1"}, url=request.url)
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")

    assert meowa.main(["asset-from-output", "job_anim_1", "--json"]) == 0
    assert calls[-1][2]["output_key"] == "primary"
    assert meowa.main(["asset-from-output", "job_anim_1", "--output-index", "1", "--json"]) == 0
    assert calls[-1][2]["output_key"] == "gif"

    # Out-of-range index fails cleanly
    assert meowa.main(["asset-from-output", "job_anim_1", "--output-index", "5"]) == 1


def test_asset_from_output_distinguishes_animation_roles_from_declared_keys(monkeypatch):
    outputs = [{"output_key": "output:0", "role": "alternate"}, {"output_key": "output:1", "role": "primary"}]
    registered = []
    monkeypatch.setattr(MeowaClient, "get_job", lambda self, jid: {"outputs": outputs})
    monkeypatch.setattr(MeowaClient, "asset_from_output", lambda self, jid, **kw: registered.append(kw["output_key"]))
    args = ["asset-from-output", "job_anim", "--json"]
    assert meowa.main(args) == 0
    assert meowa.main(args + ["--output-key", "output:0"]) == 0
    assert meowa.main(args + ["--output-index", "0"]) == 0
    assert registered == ["output:1", "output:0", "output:0"]
    outputs[0]["role"] = "primary"
    assert meowa.main(args) == 1
    assert len(registered) == 3


def test_p2_conditional_defaults_model_caps_and_spine_ref_limit(monkeypatch):
    seen: list[tuple[str, dict]] = []

    def fake_send(session, request, **kwargs):
        seen.append((request.url, json.loads(request.body.decode("utf-8"))))
        return _fake_json_response(202, {"job_id": "j1", "status": "queued"}, url=request.url)

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")

    # anim v2 --local-region defaults high_frame_rate=True; --no-high-frame-rate overrides
    assert meowa.main(["anim", "v2", "--first-frame", "pfile_1", "--prompt", "wave", "--local-region", '{"x":0,"y":0,"width":32,"height":32}', "--no-optimize-prompt", "--no-wait", "--json"]) == 0
    assert seen[-1][1]["high_frame_rate"] is True

    assert meowa.main(["anim", "v2", "--first-frame", "pfile_1", "--prompt", "wave", "--local-region", '{"x":0,"y":0,"width":32,"height":32}', "--no-high-frame-rate", "--no-optimize-prompt", "--no-wait", "--json"]) == 0
    assert seen[-1][1]["high_frame_rate"] is False

    # maps expand --overlap-percent 10 clamps default feather_percent < 10
    assert meowa.main(["maps", "expand", "--target-coord", "0,1", "--source", "pfile_1", "--overlap-percent", "10", "--no-wait", "--json"]) == 0
    assert seen[-1][1]["feather_percent"] == 9

    # Model restrictions on pindou and seamless-loop
    with pytest.raises(SystemExit) as e1:
        meowa.build_parser().parse_args(["pixel", "pindou", "--prompt", "cat", "--model", "image-2.5"])
    assert e1.value.code == 2
    with pytest.raises(SystemExit) as e2:
        meowa.build_parser().parse_args(["tools", "seamless-loop", "--source", "pfile_1", "--model", "image-2.5"])
    assert e2.value.code == 2

    # Spine max 1 --ref rejected BEFORE any HTTP/upload
    before = len(seen)
    assert meowa.main(["spine", "generate", "--prompt", "mage", "--ref", "pfile_1", "--ref", "pfile_2", "--no-wait"]) == 1
    assert meowa.main(["spine", "part-edit", "--source", "pfile_s", "--selected-parts", '[{"page":"a","name":"b","index":0}]', "--prompt", "x", "--ref", "pfile_1", "--ref", "pfile_2", "--no-wait"]) == 1
    assert meowa.main(["spine", "full-reskin", "--source", "pfile_s", "--prompt", "x", "--ref", "pfile_1", "--ref", "pfile_2", "--no-wait"]) == 1
    assert len(seen) == before


def test_p2_zero_credit_paid_hook_and_upload_precheck_and_dotenv(monkeypatch, tmp_path):
    # 1. Zero-credit jobs must NOT invoke paid hook
    hook_urls: list[str] = []

    def hook(do_req, *, method, url, headers, json_body, params, timeout, verify):
        hook_urls.append(url)
        return do_req(method=method, url=url, headers=headers, json_body=json_body, params=params, timeout=timeout, verify=verify)

    monkeypatch.setattr(requests.sessions.Session, "send", lambda s, r, **kw: _fake_json_response(202, {"job_id": "j1", "status": "queued"}, url=r.url))
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")
    api_client.register_paid_submission_hook(hook)
    try:
        assert meowa.main(["spine", "atlas-cleanup", "--source", "pfile_1", "--no-wait", "--json"]) == 0
        assert meowa.main(["spine", "editor-rebind", "--source", "pfile_1", "--source-revision", "a" * 64, "--editor-revision", "a" * 64, "--origin-revision", "b" * 64, "--target-node-id", "n1", "--joint-targets", '{"r":[0,0]}', "--no-wait", "--json"]) == 0
        assert meowa.main(["pixel", "pindou", "--source", "pfile_1", "--style-mode", "pixel", "--no-wait", "--json"]) == 0
        assert hook_urls == []
        assert meowa.main(["pixel", "pindou", "--source", "pfile_1", "--style-mode", "hd", "--no-wait", "--json"]) == 0
        assert hook_urls == ["https://api.meowa.ai/api/v2/pixel/pindou"]
    finally:
        api_client.clear_paid_submission_hook()

    # 2. Strict asset ID grammar rejects missing local filename `asset_hero.png`
    client = MeowaClient(api_base="https://api.meowa.ai", api_key="ma_live_tok")
    assert api_client.is_asset_id("pfile_abc123") is True
    assert api_client.is_asset_id("asset_hero.png") is False
    with pytest.raises(ValueError, match="asset file not found"):
        client.ensure_asset_id(str(tmp_path / "asset_hero.png"))

    # 3. Upload size ceiling checked before opening/buffering
    big_file = tmp_path / "oversized.zip"
    big_file.write_bytes(b"PK")
    resolved_big = big_file.resolve()
    orig_stat = Path.stat

    class FakeStat:
        st_size = 60 * 1024 * 1024
        st_mode = orig_stat(resolved_big).st_mode

    monkeypatch.setattr(Path, "stat", lambda self, *a, **kw: FakeStat() if self == resolved_big else orig_stat(self, *a, **kw))
    with pytest.raises(ValueError, match="exceeds maximum allowed upload size"):
        client.upload_asset(big_file, kind="spine")

    # 4. .env parser supports export, quotes, and trailing comments
    env_dir = tmp_path / "envtest"
    env_dir.mkdir()
    (env_dir / ".env").write_text(
        '# comment\n'
        'export MEOWA_API_KEY="ma_live_quoted#hash" # inline comment\n'
        "DEV_API_KEY='single_quoted'\n"
        'OTHER_KEY=plain_val   # trailing comment\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(env_dir)
    assert api_client._read_dotenv_value("MEOWA_API_KEY") == "ma_live_quoted#hash"
    assert api_client._read_dotenv_value("DEV_API_KEY") == "single_quoted"
    assert api_client._read_dotenv_value("OTHER_KEY") == "plain_val"
