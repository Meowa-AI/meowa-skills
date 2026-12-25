"""Tests for `meowa.py check`, cross-review regression fixes, and doc/routing integrity."""
from __future__ import annotations

import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest
import requests

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "skills/game-assets"
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))

import meowa
from api import client as api_client


def _fake_json_response(
    status_code: int,
    payload: dict,
    *,
    headers: dict[str, str] | None = None,
    url: str = "",
) -> requests.Response:
    resp = requests.Response()
    resp.status_code = status_code
    resp.url = url
    resp.headers["Content-Type"] = "application/json"
    for k, v in (headers or {}).items():
        resp.headers[k] = v
    resp._content = json.dumps(payload).encode("utf-8")
    return resp


def test_check_online_happy_path_reads_total_and_trial_credits_without_leaking_key(monkeypatch, capsys):
    monkeypatch.setattr(api_client, "_version_warning_emitted", False)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_TOPSECRET_CHECK_KEY")

    seen: list[tuple[str, str, dict]] = []

    def fake_send(session, request, **kwargs):
        seen.append((request.method, request.url, dict(request.headers)))
        if request.url.endswith("/api/v2/pricing"):
            return _fake_json_response(200, {"currency": "credits"}, url=request.url)
        if request.url.endswith("/api/v2/account/credits"):
            # New user with trial credits only (non-trial credits == 0, total_credits == 50)
            return _fake_json_response(
                200,
                {"credits": 0, "trial_credits": 50, "total_credits": 50},
                url=request.url,
            )
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    rc = meowa.main(["check", "--json"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "TOPSECRET_CHECK_KEY" not in captured.out
    assert captured.err == ""
    out = json.loads(captured.out)
    assert out["ok"] is True
    assert out["mode"] == "online"
    assert out["skill"]["integrity"]["ok"] is True
    assert out["api"]["reachable"] is True
    assert out["version"]["up_to_date"] is True
    assert out["version"]["upgrade_required"] is False
    assert out["version"]["latest"] == api_client.MEOWA_CLI_VERSION
    assert out["auth"]["configured"] is True
    assert out["auth"]["source"] == "env:MEOWA_API_KEY"
    assert out["auth"]["valid"] is True
    assert out["auth"]["total_credits"] == 50
    assert out["auth"]["trial_credits"] == 50
    assert [u for _, u, _ in seen] == [
        "https://api.meowa.ai/api/v2/pricing",
        "https://api.meowa.ai/api/v2/account/credits",
    ]


def test_check_rejects_malformed_200_and_keeps_valid_none_on_503(monkeypatch, capsys):
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_valid")

    # 1. HTTP 200 non-JSON / empty body must NOT mark auth.valid=True
    def fake_send_empty_200(session, request, **kwargs):
        if request.url.endswith("/api/v2/pricing"):
            return _fake_json_response(200, {"currency": "credits"}, url=request.url)
        if request.url.endswith("/api/v2/account/credits"):
            return _fake_json_response(200, {"detail": "<html>proxy</html>"}, url=request.url)
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send_empty_200)
    assert meowa.main(["check", "--json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    assert out["auth"]["valid"] is None

    # 2. HTTP 503 transient error must keep auth.valid=None (not False)
    def fake_send_503(session, request, **kwargs):
        if request.url.endswith("/api/v2/pricing"):
            return _fake_json_response(200, {"currency": "credits"}, url=request.url)
        if request.url.endswith("/api/v2/account/credits"):
            return _fake_json_response(503, {"error_code": "service_unavailable", "detail": "busy"}, url=request.url)
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send_503)
    assert meowa.main(["check", "--json"]) == 1
    out_503 = json.loads(capsys.readouterr().out)
    assert out_503["ok"] is False
    assert out_503["auth"]["valid"] is None


def test_check_detects_outdated_version_without_duplicate_stderr_warn(monkeypatch, capsys):
    monkeypatch.setattr(api_client, "_version_warning_emitted", False)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_valid")

    def fake_send(session, request, **kwargs):
        hdrs = {"X-Meowa-Skill-Latest-Version": "2099.01.01.1"}
        if request.url.endswith("/api/v2/pricing"):
            return _fake_json_response(200, {"currency": "credits"}, headers=hdrs, url=request.url)
        if request.url.endswith("/api/v2/account/credits"):
            return _fake_json_response(200, {"total_credits": 50}, headers=hdrs, url=request.url)
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)

    rc = meowa.main(["check", "--json"])
    assert rc == 0
    cap = capsys.readouterr()
    assert cap.err == ""
    out = json.loads(cap.out)
    assert out["ok"] is True
    assert out["version"]["up_to_date"] is False
    assert out["version"]["latest"] == "2099.01.01.1"
    assert any("outdated" in w.lower() for w in out["warnings"])

    monkeypatch.setattr(api_client, "_version_warning_emitted", False)
    rc_strict = meowa.main(["check", "--strict-version", "--json"])
    assert rc_strict == 1
    cap_strict = capsys.readouterr()
    assert cap_strict.err == ""
    out_strict = json.loads(cap_strict.out)
    assert out_strict["ok"] is False
    assert any("outdated" in e.lower() for e in out_strict["errors"])


def test_check_preserves_older_server_latest_when_local_dev_version_is_newer(monkeypatch, capsys):
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_valid")

    def fake_send(session, request, **kwargs):
        hdrs = {"X-Meowa-Skill-Latest-Version": "2020.01.01.1"}
        if request.url.endswith("/api/v2/pricing"):
            return _fake_json_response(200, {"currency": "credits"}, headers=hdrs, url=request.url)
        if request.url.endswith("/api/v2/account/credits"):
            return _fake_json_response(200, {"total_credits": 10}, headers=hdrs, url=request.url)
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    assert meowa.main(["check", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["version"]["up_to_date"] is True
    assert out["version"]["latest"] == "2020.01.01.1"


def test_check_handles_426_upgrade_required_without_false_auth_failure(monkeypatch, capsys):
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_valid")
    calls: list[str] = []

    def fake_send_426_pricing(session, request, **kwargs):
        calls.append(request.url)
        return _fake_json_response(
            426,
            {"error_code": "skill_upgrade_required", "detail": "Upgrade skill"},
            headers={"X-Meowa-Skill-Latest-Version": "2099.01.01.1"},
            url=request.url,
        )

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send_426_pricing)
    rc = meowa.main(["check", "--json"])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    assert out["version"]["up_to_date"] is False
    assert out["version"]["upgrade_required"] is True
    assert out["version"]["latest"] == "2099.01.01.1"
    assert len(calls) == 1
    assert out["auth"]["valid"] is None
    assert not any("outdated" in w.lower() for w in out["warnings"])
    assert len(out["errors"]) == 1


def test_check_detects_invalid_missing_and_task_token_403(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(api_client, "_version_warning_emitted", False)

    # 1. Invalid API key (HTTP 401)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_BAD_SECRET_999")

    def fake_send_401(session, request, **kwargs):
        if request.url.endswith("/api/v2/pricing"):
            return _fake_json_response(200, {"currency": "credits"}, url=request.url)
        if request.url.endswith("/api/v2/account/credits"):
            return _fake_json_response(401, {"error_code": "unauthorized", "detail": "invalid api key"}, url=request.url)
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send_401)
    rc = meowa.main(["check", "--json"])
    assert rc == 1
    raw = capsys.readouterr().out
    assert "BAD_SECRET_999" not in raw
    out = json.loads(raw)
    assert out["ok"] is False
    assert out["auth"]["configured"] is True
    assert out["auth"]["valid"] is False
    assert "401" in (out["auth"]["error"] or "")

    # 2. Container task token (`mjob_` in MEOWA_API_KEY) receiving 403 task_tool_not_allowed
    monkeypatch.setenv("MEOWA_API_KEY", "mjob_TOPSECRET_TASK_TOKEN")

    def fake_send_403_task(session, request, **kwargs):
        if request.url.endswith("/api/v2/pricing"):
            return _fake_json_response(200, {"currency": "credits"}, url=request.url)
        if request.url.endswith("/api/v2/account/credits"):
            return _fake_json_response(
                403,
                {"error_code": "task_tool_not_allowed", "detail": "not allowed"},
                url=request.url,
            )
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send_403_task)
    rc_task = meowa.main(["check", "--json"])
    assert rc_task == 1
    raw_task = capsys.readouterr().out
    assert "TOPSECRET_TASK_TOKEN" not in raw_task
    out_task = json.loads(raw_task)
    assert out_task["auth"]["token_kind"] == "task_token"
    assert "task_tool_not_allowed" in (out_task["auth"]["error"] or "")
    assert "meowa.ai/#/api-keys" not in (out_task["auth"]["error"] or "")

    # 3. Missing key
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MEOWA_API_KEY", raising=False)
    monkeypatch.delenv("MEOWART_API_KEY", raising=False)
    monkeypatch.delenv("DEV_API_KEY", raising=False)
    monkeypatch.setattr(api_client, "_read_dotenv_value", lambda _k: "")
    rc_missing = meowa.main(["check", "--json"])
    assert rc_missing == 1
    out_missing = json.loads(capsys.readouterr().out)
    assert out_missing["ok"] is False
    assert out_missing["auth"]["configured"] is False
    assert out_missing["auth"]["valid"] is False


def test_check_offline_makes_zero_http_warns_on_missing_pillow_and_rejects_quote(monkeypatch, capsys):
    def forbid_http(*args, **kwargs):
        pytest.fail("`check --offline` or `check --quote` must never make HTTP calls")

    monkeypatch.setattr(requests.sessions.Session, "send", forbid_http)
    orig_find_spec = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a, **kw: None if name == "PIL" else orig_find_spec(name, *a, **kw))

    rc = meowa.main(["check", "--offline", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["mode"] == "offline"
    assert out["api"]["reachable"] is None
    assert out["dependencies"]["pillow"] is False
    assert any("Pillow" in w for w in out["warnings"])
    assert out["skill"]["integrity"]["ok"] is True

    assert meowa.main(["--quote", "check"]) == 2


def test_check_offline_stdlib_path_preserves_prefix_flags_sanitizes_origin_and_rejects_quote():
    # `-S` disables site-packages so only Python stdlib is available.
    # Prefix `--json` and `--api-base` (with query string) must survive subparser parsing & strip query!
    proc = subprocess.run(
        [
            sys.executable, "-S", str(SKILL_DIR / "meowa.py"),
            "--json", "--api-base", "https://api.meowa.ai/ignored?token=SECRET_Q",
            "check", "--offline",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "\n" not in proc.stdout.strip()  # compact single-line JSON preserved!
    assert "SECRET_Q" not in proc.stdout
    out = json.loads(proc.stdout)
    assert out["ok"] is True
    assert out["api_base"] == "https://api.meowa.ai"
    assert out["dependencies"]["requests"] is False
    assert out["dependencies"]["pillow"] is False
    assert out["skill"]["integrity"]["ok"] is True

    # Both prefix and suffix `--quote` must exit 2 on the stdlib path
    for argv in (
        ["--quote", "check", "--offline"],
        ["check", "--offline", "--quote"],
    ):
        proc_q = subprocess.run(
            [sys.executable, "-S", str(SKILL_DIR / "meowa.py"), *argv],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_q.returncode == 2, f"Expected exit 2 for {argv}, got {proc_q.returncode}"


def test_probe_node_runtime_rejects_broken_shim(monkeypatch):
    monkeypatch.setattr(meowa.shutil, "which", lambda _name: "/fake/node")

    class FakeProc:
        returncode = 1
        stdout = ""
        stderr = "asdf: no version set; consider installing v20.11.0"

    monkeypatch.setattr(meowa.subprocess, "run", lambda *a, **kw: FakeProc())
    assert meowa._probe_node_runtime() == {"available": False, "version": None, "meets_v18": False}


def test_check_integrity_catches_tampered_empty_bad_runner_symlink_and_extra_docs(tmp_path):
    skill_copy = tmp_path / "skill"
    skill_copy.mkdir()
    (skill_copy / "references").mkdir()
    (skill_copy / "references" / "animation-and-video.md").write_text("stale", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    (skill_copy / "a.txt").write_text("tampered", encoding="utf-8")
    os.symlink(outside, skill_copy / "escape.txt")
    (skill_copy / "release.json").write_text(
        json.dumps(
            {
                "version": api_client.MEOWA_CLI_VERSION,
                "artifact_policy_version": api_client.ARTIFACT_POLICY_VERSION,
                "runner": "evil.py",
                "files": {"a.txt": "0" * 64, "missing.txt": "1" * 64, "escape.txt": "2" * 64},
            }
        ),
        encoding="utf-8",
    )
    res = meowa._check_release_integrity(
        skill_copy,
        cli_version=api_client.MEOWA_CLI_VERSION,
        policy_version=api_client.ARTIFACT_POLICY_VERSION,
    )
    assert res["ok"] is False
    assert "a.txt" in res["mismatched"]
    assert "escape.txt" in res["mismatched"]
    assert "missing.txt" in res["missing"]
    assert "references/animation-and-video.md" in res.get("extra_docs", [])
    assert "runner" in (res.get("error") or "")

    # Empty files map must fail
    (skill_copy / "release.json").write_text(
        json.dumps(
            {
                "version": api_client.MEOWA_CLI_VERSION,
                "artifact_policy_version": api_client.ARTIFACT_POLICY_VERSION,
                "runner": "meowa.py",
                "files": {},
            }
        ),
        encoding="utf-8",
    )
    res_empty = meowa._check_release_integrity(
        skill_copy,
        cli_version=api_client.MEOWA_CLI_VERSION,
        policy_version=api_client.ARTIFACT_POLICY_VERSION,
    )
    assert res_empty["ok"] is False
    assert "empty" in (res_empty.get("error") or "").lower()


def test_batch_sfx_download_tracks_remaining_max_credits_budget(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_valid")
    sent_max_credits: list[int | None] = []

    def fake_request_json(self, method, path, *, json_body=None, **kw):
        sent_max_credits.append((json_body or {}).get("max_credits"))
        if len(sent_max_credits) == 1:
            return 200, {
                "id": "ui_click/ui_click_01",
                "name": "click1",
                "format": "wav",
                "url": "https://media.meowa.ai/public/c1.wav",
                "url_cn": "",
                "charged": 1,
                "used_today": 10,
                "free_remaining": 0,
                "owned": False,
            }
        # Second item sees remaining budget 0 and raises quote_exceeded
        raise api_client.MeowaApiError("quote_exceeded", status_code=409, error_code="quote_exceeded")

    monkeypatch.setattr(api_client.MeowaClient, "request_json", fake_request_json)
    monkeypatch.setattr(
        api_client.MeowaClient,
        "download_public_media",
        lambda self, urls, dest: Path(dest).write_bytes(b"RIFF"),
    )
    rc = meowa.main([
        "audio", "sfx-download",
        "--id", "ui_click/ui_click_01",
        "--id", "ui_click/ui_click_02",
        "--allow-charge", "--max-credits", "1",
        "--output-dir", str(tmp_path),
    ])
    assert rc == 1
    assert sent_max_credits == [1, 0]


def test_pixel_templates_attaches_optional_auth_when_configured(monkeypatch, capsys):
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_user_custom_tpl_key")
    captured_auth: list[str] = []

    def fake_send(session, request, **kwargs):
        captured_auth.append(request.headers.get("Authorization", ""))
        return _fake_json_response(200, {"items": [], "total": 0}, url=request.url)

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    assert meowa.main(["pixel", "templates", "--json"]) == 0
    capsys.readouterr()
    assert captured_auth == ["Bearer ma_live_user_custom_tpl_key"]


def test_omni_ref_quote_with_task_token_and_remote_video_probes_duration(monkeypatch, capsys):
    monkeypatch.setenv("MEOWA_API_KEY", "mjob_task_token_123")
    quoted_bodies: list[dict] = []

    monkeypatch.setattr(
        api_client.MeowaClient,
        "inspect_media_for_quote",
        lambda self, src: {"media_kind": "video", "duration_seconds": 4.0},
    )

    def fake_quote(self, op, params=None, **kw):
        quoted_bodies.append({"op": op, "params": dict(params or {})})
        return {"estimated_credits": 20, "currency": "credits"}

    monkeypatch.setattr(api_client.MeowaClient, "quote", fake_quote)
    rc = meowa.main([
        "anim", "omni-ref",
        "--ref-video", "pfile_remote_vid_1",
        "--prompt", "jump",
        "--quote", "--json",
    ])
    assert rc == 0
    capsys.readouterr()
    assert quoted_bodies[0]["params"]["reference_video_duration_seconds"] == 4.0


def test_remove_bg_quote_forwards_frame_dimensions_and_skeleton_accepts_1080p_full(monkeypatch, capsys):
    quoted_params: list[dict] = []
    monkeypatch.setattr(
        api_client.MeowaClient,
        "inspect_media_for_quote",
        lambda self, src: {"media_kind": "animated-image", "frame_count": 16, "width": 512, "height": 512},
    )
    monkeypatch.setattr(
        api_client.MeowaClient,
        "quote",
        lambda self, op, params=None, **kw: quoted_params.append(api_client.filter_quote_params(op, params or {})) or {"estimated_credits": 10},
    )
    assert meowa.main(["tools", "remove-bg", "--source", "pfile_big_anim", "--style-mode", "pixel", "--quote", "--json"]) == 0
    capsys.readouterr()
    assert quoted_params[-1]["frame_width"] == 512
    assert quoted_params[-1]["frame_height"] == 512

    # Skeleton accepts 1080p_full & public quote registry includes material-board/analyze
    args = meowa.build_parser().parse_args([
        "anim", "skeleton", "--image", "pfile_1", "--motion", "walk", "--resolution", "1080p_full",
    ])
    assert args.resolution == "1080p_full"
    assert "side-scrolling-map-workbenches/material-board/analyze" in api_client.QUOTE_PARAM_KEYS


def test_skeleton_search_queries_public_v2_motions_endpoint(monkeypatch, capsys):
    calls: list[tuple[str, str, dict, bool]] = []

    def fake_request_json(self, method, path, *, params=None, auth_required=True, **kw):
        calls.append((method, path, dict(params or {}), bool(auth_required)))
        return 200, {"items": [{"id": "sword_slash_01"}], "total": 1, "page": 1, "page_size": 12}

    monkeypatch.setattr(api_client.MeowaClient, "request_json", fake_request_json)
    rc = meowa.main([
        "anim", "skeleton-search",
        "--q", "挥剑",
        "--category", "combat",
        "--prop-type", "sword",
        "--page", "2",
        "--page-size", "12",
        "--locale", "zh",
        "--json",
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["items"][0]["id"] == "sword_slash_01"
    assert calls == [(
        "GET",
        "/api/v2/animations/v2/skeleton/motions",
        {
            "page": 2,
            "page_size": 12,
            "category": "combat",
            "prop_type": "sword",
            "locale": "zh",
            "q": "挥剑",
        },
        False,
    )]


def test_skeleton_motion_download_and_preview_commands(monkeypatch, tmp_path, capsys):
    from api import animations as anim_mod

    req_calls: list[tuple[str, str, bool]] = []

    def fake_request_json(self, method, path, *, params=None, auth_required=True, **kw):
        req_calls.append((method, path, bool(auth_required)))
        if path == "/api/v2/animations/v2/skeleton/motions/walk":
            return 200, {"id": "walk", "file": "motions/walk.glb"}
        if path == "/api/v2/animations/v2/skeleton/motions/evil":
            return 200, {"id": "evil", "file": "bodies/chibi_mannequin_colored.glb"}
        raise AssertionError(f"unexpected path: {path}")

    monkeypatch.setattr(api_client.MeowaClient, "request_json", fake_request_json)
    monkeypatch.setattr(api_client.MeowaClient, "try_ensure_auth", lambda self: "")

    # 1. skeleton-motion
    assert meowa.main(["anim", "skeleton-motion", "walk", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["file"] == "motions/walk.glb"
    assert req_calls[-1] == ("GET", "/api/v2/animations/v2/skeleton/motions/walk", False)

    # 2. skeleton-download validates whitelisted GLB & rejects colored asset
    dl_urls: list[tuple[str, frozenset[str] | None]] = []

    def fake_download_file(url, dest, *, allowed_content_types=None, **kw):
        dl_urls.append((url, allowed_content_types))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"glTF\x02\x00\x00\x00")
        return "model/gltf-binary"

    monkeypatch.setattr(anim_mod, "download_file", fake_download_file)
    out_assets = tmp_path / "assets"
    assert meowa.main([
        "anim", "skeleton-download", "--body", "chibi", "--motion", "walk",
        "--output-dir", str(out_assets), "--json",
    ]) == 0
    dl_out = json.loads(capsys.readouterr().out)
    assert len(dl_out["downloaded"]) == 2
    assert dl_urls[0][0].endswith("/api/v2/animations/v2/skeleton/assets/bodies/chibi_mannequin.glb")
    assert dl_urls[1][0].endswith("/api/v2/animations/v2/skeleton/assets/motions/walk.glb")
    assert dl_urls[0][1] == frozenset({"model/gltf-binary"})

    # Reject colored model from untrusted metadata
    assert meowa.main([
        "anim", "skeleton-download", "--motion", "evil", "--output-dir", str(out_assets), "--json",
    ]) == 1
    capsys.readouterr()

    # Malformed GLB bytes must NOT delete a previously downloaded valid file
    existing_body = out_assets / "bodies" / "chibi_mannequin.glb"
    existing_body.write_bytes(b"glTF-GOOD")

    def fake_download_corrupt(url, dest, *, allowed_content_types=None, **kw):
        dest.write_bytes(b"NOTGLB")
        return "model/gltf-binary"

    monkeypatch.setattr(anim_mod, "download_file", fake_download_corrupt)
    assert meowa.main([
        "anim", "skeleton-download", "--body", "chibi", "--output-dir", str(out_assets), "--json",
    ]) == 1
    capsys.readouterr()
    assert existing_body.read_bytes() == b"glTF-GOOD"
    monkeypatch.setattr(anim_mod, "download_file", fake_download_file)

    # Task tokens must NEVER be sent to the domestic proxy origin
    seen_hdrs: list[dict] = []
    monkeypatch.setattr(api_client.MeowaClient, "try_ensure_auth", lambda self: "mjob_secret_task_tok")
    cn_client = api_client.MeowaClient(api_base="https://api-cn.meowa.ai")
    assert "Authorization" not in anim_mod._public_skeleton_headers(cn_client, "https://api-cn.meowa.ai/api/v2/animations/v2/skeleton/preview")
    ov_client = api_client.MeowaClient(api_base="https://api.meowa.ai")
    assert anim_mod._public_skeleton_headers(ov_client, "https://api.meowa.ai/api/v2/animations/v2/skeleton/preview").get("Authorization") == "Bearer mjob_secret_task_tok"
    monkeypatch.setattr(api_client.MeowaClient, "try_ensure_auth", lambda self: "")

    # 3. skeleton-preview sends canonical config, validates Content-Type, and saves reusable config JSON
    posted: list[dict] = []

    class _FakePreviewResp:
        def __init__(self, ct: str, body: bytes):
            self.status_code = 200
            self.headers = {
                "Content-Type": ct,
                "X-Skeleton-Camera-Preset": "side",
                "X-Skeleton-Elevation-Deg": "0",
                "X-Skeleton-Direction-Mode": "single",
                "X-Skeleton-Single-Direction": "E",
                "X-Skeleton-Directions": "E",
                "X-Skeleton-Motion-Id": "walk",
                "X-Skeleton-Body-Type": "chibi",
                "X-Skeleton-Mirror": "false",
                "X-Skeleton-Cache-Hit": "false",
                "X-Skeleton-Preview-Width": "792",
                "X-Skeleton-Preview-Height": "568",
            }
            self._body = body

        def iter_content(self, chunk_size=65536):
            yield self._body

        def close(self):
            pass

    def fake_post(url, json=None, headers=None, timeout=None, stream=None, allow_redirects=None):
        assert url.endswith("/api/v2/animations/v2/skeleton/preview")
        assert allow_redirects is False
        posted.append(json)
        return _FakePreviewResp("image/png", b"\x89PNG\r\n\x1a\nfake")

    monkeypatch.setattr(anim_mod.requests, "post", fake_post)
    cfg_file = tmp_path / "walk_side.json"
    prev_dir = tmp_path / "preview"
    assert meowa.main([
        "anim", "skeleton-preview",
        "--motion", "walk", "--camera-preset", "side", "--single-direction", "E",
        "--save-config", str(cfg_file), "--output-dir", str(prev_dir), "--json",
    ]) == 0
    prev_out = json.loads(capsys.readouterr().out)
    assert Path(prev_out["path"]).is_file()
    assert prev_out["effective"]["camera_preset"] == "side"
    assert prev_out["effective"]["single_direction"] == "E"
    assert prev_out["style_mode"] == "pixel"
    first_path = Path(prev_out["path"])

    # Different body_type in same output dir must NOT overwrite the previous preview file
    assert meowa.main([
        "anim", "skeleton-preview",
        "--motion", "walk", "--camera-preset", "side", "--single-direction", "E",
        "--body-type", "realistic", "--style-mode", "hd",
        "--output-dir", str(prev_dir), "--json",
    ]) == 0
    prev_out_2 = json.loads(capsys.readouterr().out)
    assert prev_out_2["style_mode"] == "hd"
    assert Path(prev_out_2["path"]) != first_path
    assert first_path.is_file() and Path(prev_out_2["path"]).is_file()
    saved_cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert saved_cfg == {
        "motion_id": "walk",
        "direction_mode": "single",
        "camera_preset": "side",
        "single_direction": "E",
        "body_type": "chibi",
    }
    assert posted[0] == {
        "skeleton_ref_config": saved_cfg,
        "format": "png",
        "style_mode": "pixel",
    }

    # Content-Type mismatch fails closed
    monkeypatch.setattr(
        anim_mod.requests,
        "post",
        lambda *a, **kw: _FakePreviewResp("text/html", b"<html>bad</html>"),
    )
    assert meowa.main([
        "anim", "skeleton-preview", "--motion", "walk", "--camera-preset", "side",
        "--output-dir", str(tmp_path / "preview_bad"), "--json",
    ]) == 1
    capsys.readouterr()


def test_skeleton_multiview_custom_cells_weapon_proxy_and_animation_model(monkeypatch, tmp_path, capsys):
    from api import animations as anim_mod

    submitted: list[tuple[str, dict, dict | None, str]] = []
    ensured_batches: list[list[str]] = []

    def fake_ensure_asset_ids(self, values, **kw):
        batch = [str(v) for v in (values or [])]
        ensured_batches.append(batch)
        return [f"pfile_{i}" for i in range(len(batch))]

    def fake_submit_and_run(self, path, body, *, args, operation, quote_params=None, slug_seed="", **kw):
        submitted.append((path, body, quote_params, slug_seed))
        return {"ok": True, "operation": operation, "quote_params": quote_params, "body": body}

    monkeypatch.setattr(api_client.MeowaClient, "ensure_asset_ids", fake_ensure_asset_ids)
    monkeypatch.setattr(api_client.MeowaClient, "submit_and_run", fake_submit_and_run)
    monkeypatch.setattr(api_client.MeowaClient, "try_ensure_auth", lambda self: "")

    # 1. Repeatable --image with three_view, --reference-directions, --weapon-proxy-mode, --animation-model pro
    assert meowa.main([
        "anim", "skeleton",
        "--image", "front.png", "--image", "right.png", "--image", "back.png",
        "--reference-input-mode", "three_view", "--reference-directions", "s,e,n",
        "--motion", "sword_attack", "--direction", "4dir",
        "--weapon-proxy-mode", "hide", "--animation-model", "pro",
        "--no-wait", "--json",
    ]) == 0
    capsys.readouterr()
    assert ensured_batches[-1] == ["front.png", "right.png", "back.png"]
    path, body, qparams, slug = submitted[-1]
    assert path == "/api/v2/animations/v2/omni-reference"
    assert body["reference_image_asset_ids"] == ["pfile_0", "pfile_1", "pfile_2"]
    assert body["animation_model"] == "pro"
    assert body["skeleton_ref_config"]["reference_input_mode"] == "three_view"
    assert body["skeleton_ref_config"]["reference_directions"] == ["S", "E", "N"]
    assert body["skeleton_ref_config"]["weapon_proxy_mode"] == "hide"
    assert qparams is None
    assert slug == "anim-skeleton-sword_attack"

    # 2. Quote mode passes actual image count (3) without uploading, and omits default animation_model when unset
    prev_uploads = len(ensured_batches)
    assert meowa.main([
        "anim", "skeleton",
        "--image", "front.png", "--image", "right.png", "--image", "back.png",
        "--reference-input-mode", "three_view",
        "--motion", "walk", "--direction", "4dir", "--quote", "--json",
    ]) == 0
    capsys.readouterr()
    assert len(ensured_batches) == prev_uploads
    _, q_body, q_params, _ = submitted[-1]
    assert "animation_model" not in q_body
    assert q_params is not None and q_params["reference_image_count"] == 3

    # 3. Custom multi-motion --config works without top-level --motion or --direction (both preview & generate)
    custom_cfg = tmp_path / "custom.json"
    custom_cfg.write_text(json.dumps({
        "camera_preset": "side",
        "custom_cells": [
            {"slot": "W", "direction": "E", "motion_id": "walk"},
            {"slot": "E", "direction": "E", "motion_id": "run"},
        ],
        "pose_tweaks": {"body_proportion": 2.6, "canvas_pad_front": 0.2},
    }), encoding="utf-8")

    assert meowa.main([
        "anim", "skeleton", "--image", "hero.png", "--config", f"@{custom_cfg}",
        "--no-wait", "--json",
    ]) == 0
    capsys.readouterr()
    _, c_body, _, c_slug = submitted[-1]
    assert c_body["skeleton_ref_config"]["direction_mode"] == "custom"
    assert "motion_id" not in c_body["skeleton_ref_config"]
    assert c_body["skeleton_ref_config"]["pose_tweaks"]["body_proportion"] == 2.6
    assert c_slug == "anim-skeleton-walk"

    class _FakePreviewResp:
        status_code = 200
        headers = {
            "Content-Type": "image/png",
            "X-Skeleton-Camera-Preset": "side",
            "X-Skeleton-Direction-Mode": "custom",
            "X-Skeleton-Motion-Id": "walk",
            "X-Skeleton-Body-Type": "chibi",
        }

        def iter_content(self, chunk_size=65536):
            yield b"\x89PNG\r\n\x1a\nfake"

        def close(self):
            pass

    preview_posts: list[dict] = []
    monkeypatch.setattr(
        anim_mod.requests,
        "post",
        lambda url, json=None, **kw: preview_posts.append(json) or _FakePreviewResp(),
    )
    assert meowa.main([
        "anim", "skeleton-preview",
        "--config", f"@{custom_cfg}", "--weapon-proxy-mode", "show",
        "--output-dir", str(tmp_path / "custom_prev"), "--json",
    ]) == 0
    prev_out = json.loads(capsys.readouterr().out)
    assert Path(prev_out["path"]).is_file()
    assert preview_posts[-1]["skeleton_ref_config"]["direction_mode"] == "custom"
    assert preview_posts[-1]["skeleton_ref_config"]["weapon_proxy_mode"] == "show"

    # 4. Local fail-fast (exit code 2, zero uploads) on invalid multi-view / missing motion combinations
    uploads_before_bad = len(ensured_batches)
    for bad_argv in (
        ["anim", "skeleton", "--image", "a.png", "--json"],
        ["anim", "skeleton", "--image", "a.png", "--image", "b.png", "--motion", "walk", "--reference-input-mode", "single", "--json"],
        ["anim", "skeleton", "--image", "a.png", "--image", "b.png", "--motion", "walk", "--reference-input-mode", "three_view", "--json"],
        ["anim", "skeleton", "--image", "a.png", "--motion", "walk", "--reference-input-mode", "aligned_grid", "--json"],
        ["anim", "skeleton", "--image", "a.png", "--image", "b.png", "--image", "c.png", "--motion", "walk", "--reference-input-mode", "three_view", "--reference-directions", "S,W,N", "--json"],
        ["anim", "skeleton", "--image", "a.png", "--image", "b.png", "--motion", "walk", "--reference-directions", "S,E,N", "--json"],
    ):
        assert meowa.main(bad_argv) == 2, bad_argv
        capsys.readouterr()
    assert len(ensured_batches) == uploads_before_bad


def test_all_python_cli_modules_only_reference_v2_routes():
    legacy_route_re = re.compile(r"^/api/(?!v2(?:/|$))[a-z0-9_-]")
    for py_file in [SKILL_DIR / "meowa.py", *sorted((SKILL_DIR / "api").glob("*.py"))]:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                val = node.value.strip()
                assert not legacy_route_re.match(val), f"Legacy route {val!r} in {py_file.name}"


def test_all_markdown_links_anchors_cli_commands_and_routing_coverage():
    import argparse

    def _slugify(text: str) -> str:
        s = text.strip().lower()
        s = re.sub(r'[`*_~\[\](){}<>.,:;!?"\'/\\|+=@#$%^&·：，。？！、（）【】《》“”‘’—–]+', "", s)
        return re.sub(r"\s+", "-", s)

    md_files = sorted([REPO_ROOT / "README.md", *SKILL_DIR.rglob("*.md")])
    headings: dict[Path, set[str]] = {}
    for md in md_files:
        hs = set()
        for line in md.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
            if m:
                hs.add(_slugify(m.group(1)))
        headings[md.resolve()] = hs

    link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
    for md in md_files:
        text = md.read_text(encoding="utf-8")
        assert "animation-and-video" not in text, f"Stale filename reference in {md.relative_to(REPO_ROOT)}"
        for lineno, line in enumerate(text.splitlines(), 1):
            for match in link_re.finditer(line):
                raw = match.group(1).strip()
                if raw.startswith(("http://", "https://", "mailto:")):
                    continue
                target_str, _, anchor = raw.partition("#")
                target = (md.parent / target_str).resolve() if target_str else md.resolve()
                assert target.exists(), f"Missing link target {raw} at {md.relative_to(REPO_ROOT)}:{lineno}"
                if anchor and target.suffix == ".md":
                    assert anchor in headings.get(target, set()), (
                        f"Broken anchor {raw} at {md.relative_to(REPO_ROOT)}:{lineno}"
                    )

    parser = meowa.build_parser()
    leaf_cmds: list[str] = []
    group_actions: dict[str, set[str]] = {}

    def _walk(p: argparse.ArgumentParser, prefix: str = "") -> None:
        for action in p._actions:
            if isinstance(action, argparse._SubParsersAction):
                for name, sp in action.choices.items():
                    cmd = f"{prefix} {name}".strip()
                    if any(isinstance(a, argparse._SubParsersAction) for a in sp._actions):
                        group_actions.setdefault(name, set())
                        _walk(sp, cmd)
                    else:
                        leaf_cmds.append(cmd)
                        if " " in cmd:
                            grp, act = cmd.split(" ", 1)
                            group_actions.setdefault(grp, set()).add(act)

    _walk(parser)
    all_refs = "\n".join(p.read_text(encoding="utf-8") for p in (SKILL_DIR / "references").glob("*.md"))
    cap_routing = (SKILL_DIR / "references/capability-routing.md").read_text(encoding="utf-8")
    for cmd in leaf_cmds:
        parts = cmd.split()
        full_pat = r"\b" + re.escape(cmd) + r"\b"
        short_pat = r"`" + re.escape(parts[-1]) + r"(?:\s|`)"
        assert re.search(full_pat, all_refs) or re.search(short_pat, all_refs), f"Undocumented in references: {cmd}"
    # Verify every reference manual is linked from SKILL.md's unified index and keep `anim v2` in capability-routing.md
    skill_md_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "anim v2" in cap_routing
    for ref_md in sorted((SKILL_DIR / "references").glob("*.md")):
        assert f"references/{ref_md.name}" in skill_md_text, (
            f"Reference manual {ref_md.name} not linked from SKILL.md"
        )

    groups_pat = "|".join(sorted(group_actions.keys(), key=len, reverse=True))
    cmd_span_re = re.compile(rf"`(?:meowa\.py\s+)?({groups_pat})\s+([a-z][a-z0-9-]+)(?:\s|`|\|)")
    for md in md_files:
        text = md.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            for match in cmd_span_re.finditer(line):
                grp, act = match.group(1), match.group(2)
                if act in {"group", "action", "cmd", "command", "subcommand"}:
                    continue
                assert act in group_actions[grp], (
                    f"Invalid CLI subcommand `{grp} {act}` at {md.relative_to(REPO_ROOT)}:{lineno}"
                )

    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "audio sfx-search" in skill_md and "sfx-download" in skill_md and "sfx/README.md" in skill_md
    audio_md = (SKILL_DIR / "references/audio.md").read_text(encoding="utf-8")
    sfx_section = audio_md.split("## Ready-Made Sound Library", 1)[1].split("\n## ", 1)[0]
    assert "audio sfx-search" in sfx_section and "audio sfx-download" in sfx_section and "--allow-charge" in sfx_section
    assert re.search(r"\d+\s*(?:credits?|free|积分)", sfx_section, re.IGNORECASE) is None
