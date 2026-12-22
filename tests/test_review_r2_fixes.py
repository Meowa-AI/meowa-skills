"""Comprehensive reproduction & regression tests for all 11 R2 review findings (A-1..A-4, B-1..B-7, release.json)."""
from __future__ import annotations

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import struct
import sys
from threading import Thread
import time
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
from api.client import JobWaitTimeoutError, MeowaClient


def _make_png_bytes(width: int = 16, height: int = 16) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw = b"".join(b"\x00" + (b"\x40\x80\xc0\xff" * width) for _ in range(height))
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _make_zip_bytes(members: dict[str, bytes], *, compress_type: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compress_type) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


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


def _estimate_or_fallback(operation: str, params: dict) -> dict:
    """Use live backend v2 pricing when available, else deterministic offline stub."""
    try:
        from app.api.routes.v2 import pricing as v2_pricing
    except ImportError:
        v2_pricing = None
    if v2_pricing is not None:
        return v2_pricing._estimate_operation_credits(operation, params)
    if operation == "tools/remove-background":
        if params.get("media_kind") == "animated-image" and params.get("frame_count"):
            batch = int(params.get("remove_bg_batch_size") or 16)
            return {"estimated_credits": ((int(params["frame_count"]) + batch - 1) // batch) * 5}
        return {"estimated_credits": 1}
    if operation in ("animations/v2/omni-reference", "animations/omni-ref", "animations/omni-reference"):
        dur = float(params.get("reference_video_duration_seconds") or 2.0)
        return {"estimated_credits": 25 if dur > 3.0 else 15}
    return {"estimated_credits": 1}


# =========================================================================
# Fix 1 [A-1]: tools remove-bg --quote for MP4 maps to animated-image &
#              requires known positive frame_count before fixed quote
# =========================================================================
def test_r2_fix1_remove_bg_quote_mp4_maps_animated_image_and_requires_known_frames(
    monkeypatch, tmp_path, capsys,
):
    mp4_path = tmp_path / "walk.mp4"
    mp4_path.write_bytes(b"\x00\x00\x00\x18ftypmp42")

    captured: list[dict] = []

    def fake_send(session, request, **kwargs):
        body = json.loads(request.body.decode("utf-8"))
        captured.append(body)
        # Validate directly against live V2 pricing when backend app is present, or offline stub standalone.
        est = _estimate_or_fallback(body["operation"], body.get("params") or {})
        return _fake_json_response(200, est, url=request.url)

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)

    # 1. Valid 48-frame MP4 -> sends media_kind="animated-image", frame_count=48 -> 15 credits, NO fallback!
    monkeypatch.setattr(
        MeowaClient,
        "inspect_media_for_quote",
        lambda self, _src: {"media_kind": "video", "frame_count": 48, "duration_seconds": 2.0},
    )
    rc = meowa.main(["tools", "remove-bg", "--source", str(mp4_path), "--quote", "--json"])
    assert rc == 0
    assert captured[-1]["params"]["media_kind"] == "animated-image"
    assert captured[-1]["params"]["frame_count"] == 48
    out_known = json.loads(capsys.readouterr().out)
    assert out_known["estimated_credits"] == 15
    assert "estimate_basis" not in out_known

    # 2. MP4 with unknown frame_count -> NEVER sends "video", succeeds & marks default_fallback!
    monkeypatch.setattr(
        MeowaClient,
        "inspect_media_for_quote",
        lambda self, _src: {"media_kind": "video", "duration_seconds": 2.0},
    )
    rc2 = meowa.main(["tools", "remove-bg", "--source", str(mp4_path), "--quote", "--json"])
    assert rc2 == 0
    assert captured[-1]["params"]["media_kind"] == "static-image"
    assert "frame_count" not in captured[-1]["params"]
    out_unknown = json.loads(capsys.readouterr().out)
    assert out_unknown["estimate_basis"] == "default_fallback"
    assert "frame count" in out_unknown["estimate_warning"].lower()

    # 3. Animated image with unknown frame_count -> also marks default_fallback!
    monkeypatch.setattr(
        MeowaClient,
        "inspect_media_for_quote",
        lambda self, _src: {"media_kind": "animated-image", "width": 64, "height": 64},
    )
    rc3 = meowa.main(["tools", "remove-bg", "--source", str(mp4_path), "--quote", "--json"])
    assert rc3 == 0
    out_anim_unknown = json.loads(capsys.readouterr().out)
    assert out_anim_unknown["estimate_basis"] == "default_fallback"


# =========================================================================
# Fix 2 [A-2]: Animated WebP frame duration probing calls im.load() first
# =========================================================================
def test_r2_fix2_animated_webp_probing_reports_true_duration_and_omni_ref_quote(
    monkeypatch, tmp_path, capsys,
):
    from PIL import Image

    webp_path = tmp_path / "anim4s.webp"
    frames = [Image.new("RGBA", (32, 32), (i * 60, 80, 140, 255)) for i in range(4)]
    frames[0].save(
        webp_path,
        format="WEBP",
        save_all=True,
        append_images=frames[1:],
        duration=[800, 800, 1200, 1200],
        loop=0,
    )

    probed = api_client.probe_local_media(webp_path)
    assert probed["media_kind"] == "animated-image"
    assert probed["frame_count"] == 4
    assert probed["duration_seconds"] == pytest.approx(4.0)

    captured: list[dict] = []

    def fake_send(session, request, **kwargs):
        body = json.loads(request.body.decode("utf-8"))
        captured.append(body)
        est = _estimate_or_fallback(body["operation"], body.get("params") or {})
        return _fake_json_response(200, est, url=request.url)

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    rc = meowa.main(["anim", "omni-ref", "--ref-video", str(webp_path), "--prompt", "jump", "--quote", "--json"])
    assert rc == 0
    assert captured[-1]["params"]["reference_video_duration_seconds"] == pytest.approx(4.0)
    out = json.loads(capsys.readouterr().out)
    assert out["estimated_credits"] == 25


# =========================================================================
# Fix 3 [A-3 & B-4]: Full analysis arrays preserved + sensitive keys dropped
#                    + quoted credential assignments redacted
# =========================================================================
def test_r2_fix3_analysis_preserves_full_arrays_drops_sensitive_keys_and_redacts_quoted_creds(
    monkeypatch, tmp_path, capsys,
):
    tile_classes = [i % 7 for i in range(256)]
    analysis_job = {
        "job_id": "job_an_256",
        "status": "success",
        "workflow_name": "image_analysis",
        "outputs": [],
        "result": {
            "output_mode": "json",
            "analysis": {
                "tile_classes": tile_classes,
                "api_key": "OPAQUE_STRUCTURED_API_KEY",
                "X-Dev-Key": "OPAQUE_STRUCTURED_DEV_KEY",
                "Authorization": "Bearer OPAQUE_AUTH_VAL",
                "access_token": "OPAQUE_ACCESS_TOK",
                "refresh_token": "OPAQUE_REFRESH_TOK",
                "signed_url": "https://storage.googleapis.com/secret?Signature=OPAQUE_SIG",
                "presigned_url": "https://bucket.oss-cn-shanghai.aliyuncs.com/secret",
                "cookie": "session=OPAQUE_COOKIE",
                "Set-Cookie": "id=OPAQUE_SET_COOKIE",
                "password": "OPAQUE_PASSWORD",
                "secret": "OPAQUE_SECRET",
                "nested": [
                    {"label": "grass", "api_key": "OPAQUE_NESTED_KEY", "x-api-key": "OPAQUE_XAPI"},
                    {"note": 'raw {"api_key": "OPAQUE_TEXT_1", "X-Dev-Key": "OPAQUE_TEXT_2"}'},
                ],
            },
        },
    }

    def fake_send(session, request, **kwargs):
        if request.url.endswith("/api/v2/tools/image-analysis"):
            return _fake_json_response(202, {"job_id": "job_an_256", "status": "queued"}, url=request.url)
        if "/api/v2/jobs/job_an_256" in request.url:
            return _fake_json_response(200, analysis_job, url=request.url)
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")

    # 1. tools analyze, poll, wait all preserve all 256 tile entries and strip secrets
    for argv in (
        ["tools", "analyze", "--source", "pfile_1", "--prompt", "classify", "--output-dir", str(tmp_path / "a"), "--json"],
        ["poll", "job_an_256", "--output-dir", str(tmp_path / "p"), "--json"],
        ["wait", "job_an_256", "--output-dir", str(tmp_path / "w"), "--json"],
        ["poll", "job_an_256", "--no-download", "--json"],
    ):
        assert meowa.main(argv) == 0
        raw_out = capsys.readouterr().out
        parsed = json.loads(raw_out)
        assert parsed["analysis"]["tile_classes"] == tile_classes
        assert len(parsed["analysis"]["tile_classes"]) == 256
        for forbidden_key in (
            "api_key", "X-Dev-Key", "Authorization", "access_token",
            "refresh_token", "signed_url", "presigned_url", "cookie",
            "Set-Cookie", "password", "secret",
        ):
            assert forbidden_key not in parsed["analysis"]
        assert "OPAQUE_" not in raw_out

    # Verify persisted final_outputs.json as well
    manifest_files = list((tmp_path / "a").rglob("final_outputs.json"))
    assert len(manifest_files) == 1
    manifest_text = manifest_files[0].read_text(encoding="utf-8")
    assert "OPAQUE_" not in manifest_text
    assert json.loads(manifest_text)["analysis"]["tile_classes"] == tile_classes

    # 2. Direct text redaction handles JSON/single-quoted/escaped/header credential assignments
    samples = [
        '{"api_key": "FIXTURE_JSON_1", "X-Dev-Key": "FIXTURE_JSON_2", "x-api-key": "FIXTURE_JSON_3"}',
        "{'authorization': 'FIXTURE_SQ_4', 'access_token': 'FIXTURE_SQ_5', 'cookie': 'FIXTURE_SQ_6'}",
        "X-Dev-Key: FIXTURE_HDR_7\nAuthorization: Bearer FIXTURE_HDR_8",
        'escaped {\\"api_key\\": \\"FIXTURE_ESC_9\\", \\"X-Dev-Key\\": \\"FIXTURE_ESC_10\\"}',
    ]
    for sample in samples:
        redacted = dl.sanitize_download_error_text(sample, limit=500)
        assert "FIXTURE_" not in redacted
        assert "***REDACTED***" in redacted


# =========================================================================
# Fix 4 [A-4]: Game Designer wait timeout preserves continuation IDs
# =========================================================================
def test_r2_fix4_game_designer_run_and_replace_timeout_preserve_continuation_ids(
    monkeypatch, capsys,
):
    receipt = {
        "job_id": "gd_job_42",
        "run_id": "gd_job_42",
        "status": "queued",
        "workflow_name": "game_designer",
        "project_id": "proj_cont_1",
        "thread_id": "thread_cont_2",
        "accepted_message_id": "msg_cont_3",
        "stream_url": "/api/v2/game-designer/runs/gd_job_42/stream",
        "events_url": "/api/v2/game-designer/runs/gd_job_42/events",
        "poll_url": "/api/v2/jobs/gd_job_42",
        "evil_leak": "https://evil.example/secret",
    }

    now = [100.0]

    def fake_monotonic():
        return now[0]

    def fake_send(session, request, **kwargs):
        if request.url.endswith("/api/v2/game-designer/runs") or request.url.endswith("/replace"):
            return _fake_json_response(202, receipt, url=request.url)
        if "/api/v2/jobs/gd_job_42/wait" in request.url:
            now[0] += 5.0
            return _fake_json_response(200, {"job_id": "gd_job_42", "status": "running"}, url=request.url)
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(api_client.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")

    for argv in (
        ["game-designer", "run", "--prompt", "design rpg", "--wait-timeout", "1", "--json"],
        [
            "game-designer", "replace",
            "--project-id", "proj_cont_1",
            "--message-id", "msg_old",
            "--prompt", "revise loop",
            "--wait-timeout", "1",
            "--json",
        ],
    ):
        now[0] = 100.0
        rc = meowa.main(argv)
        assert rc == 1
        captured_io = capsys.readouterr()
        out = json.loads(captured_io.out)
        assert out["timed_out"] is True
        assert out["job_id"] == "gd_job_42"
        assert out["project_id"] == "proj_cont_1"
        assert out["thread_id"] == "thread_cont_2"
        assert out["accepted_message_id"] == "msg_cont_3"
        assert out["run_id"] == "gd_job_42"
        assert out["stream_url"] == "/api/v2/game-designer/runs/gd_job_42/stream"
        assert out["events_url"] == "/api/v2/game-designer/runs/gd_job_42/events"
        assert out["poll_url"] == "/api/v2/jobs/gd_job_42"
        assert "evil_leak" not in out
        assert "evil.example" not in captured_io.out
        assert "proj_cont_1" in captured_io.err
        assert "thread_cont_2" in captured_io.err
        assert "msg_cont_3" in captured_io.err


# =========================================================================
# Fix 5 [B-1]: Reject ambiguous URL authorities & validate prepared origin
# =========================================================================
@pytest.mark.parametrize(
    "ambiguous_url",
    [
        "https://example.invalid\\@api.meowa.ai/api/v2/media/1",
        "https://api.meowa.ai\\@example.invalid/api/v2/media/1",
        "https://api.meowa.ai@example.invalid/api/v2/media/1",
        "https://user:pass@api.meowa.ai/api/v2/media/1",
        "https://api.meowa.ai /api/v2/media/1",
        "https://api.meowa.ai\t/api/v2/media/1",
        "https://api.meowa.ai\r\n/api/v2/media/1",
        "https://:443/api/v2/media/1",
        "https:///api/v2/media/1",
        "https://api.meowa.ai:99999/api/v2/media/1",
        "https://api.meowa.ai:abc/api/v2/media/1",
        "https://api.meowa.ai:/api/v2/media/1",
        "https://api.meowa.ai:0/api/v2/media/1",
    ],
)
def test_r2_fix5_ambiguous_url_authorities_rejected_everywhere(tmp_path, monkeypatch, ambiguous_url):
    assert dl.parse_origin(ambiguous_url) is None
    assert dl.is_authorized_media_url(ambiguous_url) is False
    assert dl._should_send_auth_headers(ambiguous_url) is False

    def forbid_send(*args, **kwargs):
        pytest.fail(f"Must NEVER send HTTP request for ambiguous URL: {ambiguous_url!r}")

    monkeypatch.setattr(requests.sessions.Session, "send", forbid_send)
    with pytest.raises(ValueError):
        dl.download_file(
            ambiguous_url,
            tmp_path / "x.png",
            headers={"Authorization": "Bearer TOP_SECRET"},
            require_media=True,
        )

    client = MeowaClient(api_base="https://api.meowa.ai", api_key="ma_live_secret")
    with pytest.raises(ValueError):
        client.resolve_media_url(ambiguous_url)


def test_r2_fix5_redirect_to_ambiguous_authority_blocked_without_leaking_credentials(
    tmp_path, monkeypatch,
):
    sent: list[str] = []

    class AmbiguousRedirect:
        status_code = 302
        headers = {"Location": "https://example.invalid\\@api.meowa.ai/steal"}

        def close(self):
            pass

    def fake_get(url, **kwargs):
        sent.append(url)
        return AmbiguousRedirect()

    monkeypatch.setattr(dl.requests, "get", fake_get)
    with pytest.raises(ValueError, match="ambiguous"):
        dl.download_file(
            "https://api.meowa.ai/api/v2/media/proxy/1",
            tmp_path / "out.png",
            headers={"Authorization": "Bearer SECRET"},
            require_media=True,
        )
    assert len(sent) == 1

    # Also verify protocol-relative URLs cannot sneak into resolve_media_url
    client = MeowaClient(api_base="https://api.meowa.ai", api_key="ma_live_secret")
    with pytest.raises(ValueError):
        client.resolve_media_url("//evil.example/api/steal.png")


# =========================================================================
# Fix 6 [B-2]: 403 refresh strict non-empty job_id & refreshed integrity
# =========================================================================
def test_r2_fix6_403_refresh_requires_canonical_job_id_and_enforces_refreshed_integrity(
    tmp_path, monkeypatch,
):
    def _resp_403():
        class R:
            status_code = 403
            headers = {"Content-Type": "application/xml"}
            content = b"<Error><Code>AccessDenied</Code></Error>"
            def raise_for_status(self): raise requests.HTTPError("403", response=self)
            def close(self): pass
        return R()

    def _resp_media(body: bytes, content_type: str):
        class R:
            status_code = 200
            headers = {"Content-Type": content_type, "Content-Length": str(len(body))}
            def raise_for_status(self): pass
            def iter_content(self, chunk_size=65536): yield body
            def close(self): pass
        return R()

    # 1. Missing/empty job_id MUST disable 403 refresh completely (never accept j_other!)
    refresh_called = 0

    def bad_refresh():
        nonlocal refresh_called
        refresh_called += 1
        return {
            "job_id": "j_other",
            "status": "success",
            "outputs": [{"output_key": "img", "media_type": "image", "url": "https://media.meowa.ai/new.webp"}],
        }

    monkeypatch.setattr(dl.requests, "get", lambda url, **kw: _resp_403())
    with pytest.raises(RuntimeError):
        dl.save_v2_job_outputs(
            job_payload={
                "status": "success",
                "outputs": [{"output_key": "img", "media_type": "image", "url": "https://media.meowa.ai/old.webp"}],
            },
            output_dir=tmp_path / "no_job_id",
            resolve_media_url=None,
            refresh_job=bad_refresh,
        )
    assert refresh_called == 0
    assert not (tmp_path / "no_job_id" / "final_outputs.json").exists()

    # 2. Refreshed image declares sha256, byte_size, and mime_type="image/webp":
    expected_bytes = b"RIFF\x10\x00\x00\x00WEBPVP8Lvalidwebp"
    expected_sha = hashlib.sha256(expected_bytes).hexdigest()

    def make_refresh_same_job():
        return {
            "job_id": "job_same_1",
            "status": "success",
            "outputs": [
                {
                    "output_key": "hero",
                    "media_type": "image",
                    "mime_type": "image/webp",
                    "byte_size": len(expected_bytes),
                    "sha256": expected_sha,
                    "url": "https://media.meowa.ai/hero.webp?Signature=NEW",
                }
            ],
        }

    # 2a. Wrong MIME (image/png instead of image/webp) MUST be rejected!
    monkeypatch.setattr(
        dl.requests,
        "get",
        lambda url, **kw: _resp_403() if "OLD" in url else _resp_media(expected_bytes, "image/png"),
    )
    with pytest.raises(RuntimeError):
        dl.save_v2_job_outputs(
            job_payload={
                "job_id": "job_same_1",
                "status": "success",
                "outputs": [{"output_key": "hero", "media_type": "image", "url": "https://media.meowa.ai/hero.webp?Signature=OLD"}],
            },
            output_dir=tmp_path / "wrong_mime",
            resolve_media_url=None,
            refresh_job=make_refresh_same_job,
        )
    assert not (tmp_path / "wrong_mime" / "final_outputs.json").exists()

    # 2b. Wrong bytes / sha256 mismatch with image/webp MUST be rejected!
    tampered_bytes = b"RIFF\x10\x00\x00\x00WEBPVP8Ltampered!"
    assert len(tampered_bytes) == len(expected_bytes)
    monkeypatch.setattr(
        dl.requests,
        "get",
        lambda url, **kw: _resp_403() if "OLD" in url else _resp_media(tampered_bytes, "image/webp"),
    )
    with pytest.raises(RuntimeError):
        dl.save_v2_job_outputs(
            job_payload={
                "job_id": "job_same_1",
                "status": "success",
                "outputs": [{"output_key": "hero", "media_type": "image", "url": "https://media.meowa.ai/hero.webp?Signature=OLD"}],
            },
            output_dir=tmp_path / "wrong_sha",
            resolve_media_url=None,
            refresh_job=make_refresh_same_job,
        )
    assert not (tmp_path / "wrong_sha" / "final_outputs.json").exists()

    # 2c. Exact matching MIME, byte_size, and sha256 SUCCEEDS and records verified sha256!
    monkeypatch.setattr(
        dl.requests,
        "get",
        lambda url, **kw: _resp_403() if "OLD" in url else _resp_media(expected_bytes, "image/webp"),
    )
    manifest = dl.save_v2_job_outputs(
        job_payload={
            "job_id": "job_same_1",
            "status": "success",
            "outputs": [{"output_key": "hero", "media_type": "image", "url": "https://media.meowa.ai/hero.webp?Signature=OLD"}],
        },
        output_dir=tmp_path / "exact_ok",
        resolve_media_url=None,
        refresh_job=make_refresh_same_job,
    )
    assert manifest["outputs"][0]["mime_type"] == "image/webp"
    assert manifest["outputs"][0]["sha256"] == expected_sha
    assert Path(manifest["outputs"][0]["path"]).read_bytes() == expected_bytes


# =========================================================================
# Fix 7 [B-3]: Smart UI requires declared verified package archive
# =========================================================================
def test_r2_fix7_smart_ui_requires_declared_verified_package_archive(tmp_path, monkeypatch):
    png_bytes = _make_png_bytes()
    valid_ui_zip = _make_zip_bytes({"scene.json": b'{"layers":[]}', "preview.png": png_bytes})
    valid_ui_sha = hashlib.sha256(valid_ui_zip).hexdigest()

    def _resp(body: bytes, ct: str):
        class R:
            status_code = 200
            headers = {"Content-Type": ct, "Content-Length": str(len(body))}
            def raise_for_status(self): pass
            def iter_content(self, chunk_size=65536): yield body
            def close(self): pass
        return R()

    monkeypatch.setattr(
        dl.requests,
        "get",
        lambda url, **kw: _resp(valid_ui_zip, "application/zip") if url.endswith(".zip") else _resp(png_bytes, "image/png"),
    )

    # 1. Preview-only ui_package_gen job MUST fail without writing final_outputs.json!
    with pytest.raises(RuntimeError, match="missing declared package archive"):
        dl.save_v2_job_outputs(
            job_payload={
                "job_id": "job_ui_missing_pkg",
                "status": "success",
                "workflow_name": "ui_package_gen",
                "outputs": [
                    {"output_key": "primary", "role": "primary", "media_type": "image", "url": "https://media.meowa.ai/prev.png"}
                ],
            },
            output_dir=tmp_path / "ui_missing",
            resolve_media_url=None,
            refresh_job=None,
        )
    assert not (tmp_path / "ui_missing" / "final_outputs.json").exists()

    # 2. Declared ui_package_zip / package archive passing full digest/size/ZIP validation SUCCEEDS!
    manifest = dl.save_v2_job_outputs(
        job_payload={
            "job_id": "job_ui_ok",
            "status": "success",
            "workflow_name": "ui_package_gen",
            "outputs": [
                {"output_key": "primary", "role": "primary", "media_type": "image", "url": "https://media.meowa.ai/prev.png"},
                {
                    "output_key": "package",
                    "role": "package",
                    "media_type": "archive",
                    "mime_type": "application/zip",
                    "byte_size": len(valid_ui_zip),
                    "sha256": valid_ui_sha,
                    "url": "https://media.meowa.ai/pkg.zip",
                },
            ],
        },
        output_dir=tmp_path / "ui_ok",
        resolve_media_url=None,
        refresh_job=None,
    )
    assert (tmp_path / "ui_ok" / "final_outputs.json").is_file()
    pkg_rec = next(o for o in manifest["outputs"] if o["output_key"] == "package")
    assert Path(pkg_rec["path"]).name == "package.meowa-ui.zip"
    assert pkg_rec["sha256"] == valid_ui_sha

    # 3. `ui_package_zip` output_key also satisfies Smart UI package requirement
    manifest_alt = dl.save_v2_job_outputs(
        job_payload={
            "job_id": "job_ui_alt",
            "status": "success",
            "workflow_name": "ui_package_gen",
            "outputs": [
                {
                    "output_key": "ui_package_zip",
                    "role": "primary",
                    "media_type": "archive",
                    "mime_type": "application/zip",
                    "byte_size": len(valid_ui_zip),
                    "sha256": valid_ui_sha,
                    "url": "https://media.meowa.ai/pkg2.zip",
                },
            ],
        },
        output_dir=tmp_path / "ui_ok_alt",
        resolve_media_url=None,
        refresh_job=None,
    )
    assert Path(manifest_alt["outputs"][0]["path"]).name == "package.meowa-ui.zip"

    # 4. CLI `ui smart-split` enforces required package even if job payload omits workflow_name
    def fake_send(session, request, **kwargs):
        if request.url.endswith("/api/v2/ui/smart-split"):
            return _fake_json_response(202, {"job_id": "job_ss_no_pkg", "status": "queued"}, url=request.url)
        if "/api/v2/jobs/job_ss_no_pkg" in request.url:
            return _fake_json_response(
                200,
                {
                    "job_id": "job_ss_no_pkg",
                    "status": "success",
                    "outputs": [
                        {"output_key": "primary", "role": "primary", "media_type": "image", "url": "https://media.meowa.ai/prev.png"}
                    ],
                },
                url=request.url,
            )
        pytest.fail(f"Unexpected URL: {request.url}")

    monkeypatch.setattr(requests.sessions.Session, "send", fake_send)
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")
    rc = meowa.main(["ui", "smart-split", "--source", "pfile_1", "--output-dir", str(tmp_path / "cli_ss"), "--json"])
    assert rc == 1
    assert not list((tmp_path / "cli_ss").rglob("final_outputs.json"))


# =========================================================================
# Fix 8 [B-5]: ZIP directory record collision & non-zero payload rejected
# =========================================================================
def test_r2_fix8_zip_validator_rejects_dir_collision_and_nonzero_dir_payload(tmp_path, monkeypatch):
    # 1. Case-insensitive collision between directory `Folder/` and file `folder`
    collision_zip = tmp_path / "dir_collision.zip"
    with zipfile.ZipFile(collision_zip, "w") as zf:
        zf.writestr("Folder/", b"")
        zf.writestr("folder", b"hello")
    with pytest.raises(ValueError, match="duplicate member paths"):
        dl.validate_zip_archive(collision_zip, kind="generic")

    # 2. File colliding with implicit ancestor directory prefix (`folder` vs `Folder/item.txt`)
    prefix_zip = tmp_path / "prefix_collision.zip"
    with zipfile.ZipFile(prefix_zip, "w") as zf:
        zf.writestr("folder", b"file-data")
        zf.writestr("Folder/item.txt", b"nested")
    with pytest.raises(ValueError, match="colliding file and directory paths"):
        dl.validate_zip_archive(prefix_zip, kind="generic")

    # 3. Directory entry carrying non-zero payload rejected BEFORE CRC/decompression pass
    nonzero_dir_zip = tmp_path / "nonzero_dir.zip"
    with zipfile.ZipFile(nonzero_dir_zip, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("dir/", b"x" * 21)
        zf.writestr("a.txt", b"y")
    monkeypatch.setattr(dl, "_MAX_CONTROLLED_ZIP_UNCOMPRESSED_BYTES", 20)
    with pytest.raises(ValueError, match="directory entry with non-zero payload"):
        dl.validate_zip_archive(nonzero_dir_zip, kind="generic")

    # 4. Valid ZIP with empty directory entry `assets/` + valid Spine files passes!
    monkeypatch.setattr(dl, "_MAX_CONTROLLED_ZIP_UNCOMPRESSED_BYTES", 256 * 1024 * 1024)
    ok_zip = tmp_path / "ok_spine.zip"
    with zipfile.ZipFile(ok_zip, "w") as zf:
        zf.writestr("assets/", b"")
        zf.writestr("assets/hero.json", b"{}")
        zf.writestr("assets/hero.atlas", b"hero.png\n")
    dl.validate_zip_archive(ok_zip, kind="spine_runtime")


# =========================================================================
# Fix 9 [B-6]: Redirect body never drained & transfer deadline enforced
#              during blocking reads and after EOF before publishing
# =========================================================================
def test_r2_fix9_redirect_body_never_drained_and_transfer_deadlines_enforced(tmp_path, monkeypatch):
    png_bytes = _make_png_bytes(8, 8)

    # 1. Real HTTP server: 302 declares 10 MiB body and stalls after 16 bytes!
    #    download_file MUST NOT drain the redirect body and MUST follow Location promptly.
    class StallingRedirectHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "/final.png")
                self.send_header("Content-Length", str(10 * 1024 * 1024))
                self.end_headers()
                try:
                    self.wfile.write(b"REDIRECT_JUNK_16")
                    self.wfile.flush()
                    time.sleep(3.0)
                except OSError:
                    pass
                return
            if self.path == "/final.png":
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(png_bytes)))
                self.end_headers()
                self.wfile.write(png_bytes)
                return
            if self.path == "/slow":
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", "1024")
                self.end_headers()
                try:
                    self.wfile.write(b"PK")
                    self.wfile.flush()
                    time.sleep(3.0)
                except OSError:
                    pass
                return

        def do_POST(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", "1024")
            self.end_headers()
            try:
                self.wfile.write(b"PK")
                self.wfile.flush()
                time.sleep(3.0)
            except OSError:
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), StallingRedirectHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        # 1a. Redirect finishes quickly without waiting for the 3s stalling redirect body
        t0 = time.monotonic()
        target = tmp_path / "from_redirect.png"
        ct = dl.download_file(
            f"{base}/redirect",
            target,
            timeout=1.5,
            auth_origin=base,
            require_media=True,
            max_attempts=1,
        )
        elapsed = time.monotonic() - t0
        assert ct == "image/png"
        assert target.read_bytes() == png_bytes
        assert elapsed < 1.5, f"Redirect body appears to have been drained ({elapsed:.2f}s)"

        # 1b. Blocking binary POST export is aborted by deadline timer before hanging
        monkeypatch.setattr(api_client, "_SYNC_EXPORT_TOTAL_DEADLINE_SECONDS", 0.2)
        client = MeowaClient(api_base=base, api_key="ma_live_tok", timeout=0.2)
        export_target = tmp_path / "blocking_export.zip"
        t1 = time.monotonic()
        with pytest.raises(TimeoutError):
            client.download_binary_post(
                "/api/v2/maps/image-expand/export",
                {},
                target_path=export_target,
                allowed_content_types=frozenset({"application/zip"}),
                validate_zip=True,
            )
        assert time.monotonic() - t1 < 1.5
        assert not export_target.exists()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    # 2. Clock-controlled Expander export: EOF arrives at 301s after 300s deadline -> MUST NOT publish!
    monkeypatch.setattr(api_client, "_SYNC_EXPORT_TOTAL_DEADLINE_SECONDS", 300.0)
    valid_zip = _make_zip_bytes({"tile.png": png_bytes})
    clock = [0.0]

    class PostEofExpiredResp:
        status_code = 200
        headers = {"Content-Type": "application/zip"}

        def iter_content(self, chunk_size=65536):
            clock[0] = 10.0
            yield valid_zip
            # Simulate EOF arriving after the 300s deadline expires!
            clock[0] = 301.0

        def close(self):
            pass

    monkeypatch.setattr(api_client.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(api_client.requests, "post", lambda *a, **kw: PostEofExpiredResp())
    client2 = MeowaClient(api_base="https://api.meowa.ai", api_key="ma_live_tok", timeout=60)
    eof_target = tmp_path / "expander_eof_expired.zip"
    with pytest.raises(TimeoutError, match="deadline exceeded"):
        client2.download_binary_post(
            "/api/v2/maps/image-expand/export",
            {},
            target_path=eof_target,
            allowed_content_types=frozenset({"application/zip"}),
            validate_zip=True,
        )
    assert not eof_target.exists()

    # 3. Stub HTTPAdapter check: redirect body raw.read() is NEVER called on 302 redirect!
    class FailIfDrainedRaw:
        def __init__(self) -> None:
            self.closed = False

        def read(self, *args, **kwargs):
            raise AssertionError("Redirect body MUST NOT be drained!")

        def stream(self, *args, **kwargs):
            raise AssertionError("Redirect body MUST NOT be streamed!")

        def close(self) -> None:
            self.closed = True

        def release_conn(self) -> None:
            pass

    class StubRedirectAdapter(requests.adapters.BaseAdapter):
        def __init__(self) -> None:
            super().__init__()
            self.redirect_raw = FailIfDrainedRaw()

        def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
            assert stream is True
            resp = requests.Response()
            resp.request = request
            resp.url = request.url
            if request.url.endswith("/hop"):
                resp.status_code = 302
                resp.headers["Location"] = "https://storage.googleapis.com/bucket/done.png"
                resp.raw = self.redirect_raw
                return resp
            resp.status_code = 200
            resp.headers["Content-Type"] = "image/png"
            resp.headers["Content-Length"] = str(len(png_bytes))
            resp._content = png_bytes
            resp._content_consumed = True
            return resp

        def close(self) -> None:
            pass

    stub_adapter = StubRedirectAdapter()
    monkeypatch.setattr(requests.sessions.Session, "get_adapter", lambda self, url: stub_adapter)
    stub_target = tmp_path / "stub_redirect.png"
    ct_stub = dl.download_file(
        "https://api.meowa.ai/api/v2/media/hop",
        stub_target,
        headers={"Authorization": "Bearer TOP_SECRET"},
        require_media=True,
        max_attempts=1,
    )
    assert ct_stub == "image/png"
    assert stub_target.read_bytes() == png_bytes
    assert stub_adapter.redirect_raw.closed is True


# =========================================================================
# Fix 10 [B-7]: Explicitly configured loopback HTTP API base permitted
#               with strict (scheme, host, effective_port) binding
# =========================================================================
def test_r2_fix10_loopback_http_api_base_permitted_and_origin_bound(tmp_path, monkeypatch, capsys):
    for loopback_base, expected_origin in (
        ("http://127.0.0.1:9901", ("http", "127.0.0.1", 9901)),
        ("http://localhost:9901", ("http", "localhost", 9901)),
        ("http://[::1]:9901", ("http", "::1", 9901)),
        ("http://127.0.0.1", ("http", "127.0.0.1", 80)),
    ):
        c = MeowaClient(api_base=loopback_base, api_key="ma_live_local")
        assert c.api_origin == expected_origin

    # Non-loopback HTTP and non-Meowa HTTPS bases MUST still be rejected!
    for forbidden_base in (
        "http://api.meowa.ai",
        "http://10.0.0.5:9901",
        "http://evil.example:9901",
        "http://127.0.0.2:9901",
        "https://evil.example",
        "https://127.0.0.1:9901",
    ):
        with pytest.raises(ValueError):
            MeowaClient(api_base=forbidden_base, api_key="ma_live_local")

    # Exact (scheme, host, port) binding for download allowlist and auth headers
    origin_9901 = ("http", "127.0.0.1", 9901)
    assert dl.is_authorized_media_url("http://127.0.0.1:9901/api/v2/media/1", auth_origin=origin_9901) is True
    assert dl._should_send_auth_headers("http://127.0.0.1:9901/api/v2/media/1", auth_origin=origin_9901) is True
    # Different port / host / scheme MUST be rejected and NEVER receive auth headers
    assert dl.is_authorized_media_url("http://127.0.0.1:9902/api/v2/media/1", auth_origin=origin_9901) is False
    assert dl._should_send_auth_headers("http://127.0.0.1:9902/api/v2/media/1", auth_origin=origin_9901) is False
    assert dl.is_authorized_media_url("http://localhost:9901/api/v2/media/1", auth_origin=origin_9901) is False
    assert dl._should_send_auth_headers("http://localhost:9901/api/v2/media/1", auth_origin=origin_9901) is False
    assert dl.is_authorized_media_url("https://127.0.0.1:9901/api/v2/media/1", auth_origin=origin_9901) is False
    # Cloud storage HTTPS remains authorized, with credentials stripped
    assert dl.is_authorized_media_url("https://storage.googleapis.com/b/a.png", auth_origin=origin_9901) is True
    assert dl._should_send_auth_headers("https://storage.googleapis.com/b/a.png", auth_origin=origin_9901) is False

    # End-to-end live local loopback CLI invocation via --api-base and MEOWA_API_BASE
    class LocalApiHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"currency": "credits", "operations": ["tools/remove-background"]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), LocalApiHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    local_base = f"http://127.0.0.1:{server.server_port}"
    try:
        rc1 = meowa.main(["--api-base", local_base, "pricing", "--json"])
        assert rc1 == 0
        assert json.loads(capsys.readouterr().out)["currency"] == "credits"

        monkeypatch.setenv("MEOWA_API_BASE", local_base)
        rc2 = meowa.main(["pricing", "--json"])
        assert rc2 == 0
        assert json.loads(capsys.readouterr().out)["currency"] == "credits"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


# =========================================================================
# Fix 11: release.json matches all packaged files byte-for-byte
# =========================================================================
def test_r2_fix11_release_json_exact_packaged_file_digests():
    manifest = json.loads((SKILL_DIR / "release.json").read_text(encoding="utf-8"))
    files_map = manifest["files"]
    expected_files = {
        p.relative_to(SKILL_DIR).as_posix()
        for p in SKILL_DIR.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.name not in {"release.json", ".DS_Store"}
        and p.suffix != ".pyc"
    }
    assert set(files_map.keys()) == expected_files
    assert len(files_map) == 101
    assert "api/reskin.py" in files_map
    assert "scripts/reskin-strips.py" in files_map
    assert "tutorials/frame-animation/custom-reskin-templates.md" in files_map
    assert "tutorials/frame-animation/animation-to-template.md" in files_map
    assert "api/routing.py" in files_map
    assert "references/frame-animation.md" in files_map
    assert "tutorials/README.md" in files_map
    assert "tutorials/frame-animation/README.md" in files_map
    assert "tutorials/layer-split/character-layer-split.md" in files_map
    assert "tutorials/layer-split/map-layer-split.md" in files_map
    assert "tutorials/live2d/README.md" in files_map
    assert "tutorials/live2d/scripts/build_preview.py" in files_map
    assert "tutorials/live2d/scripts/player/exporters.js" in files_map
    assert "tutorials/live2d/examples/hybrid_showcase/preview.html" in files_map
    assert "references/cliff-tall-tileset.md" in files_map
    assert "tutorials/frame-animation/postprocess.md" in files_map
    assert "tutorials/frame-animation/game-integration.md" in files_map
    assert "tutorials/maps/map-beautification-and-asset-consistency.md" in files_map
    assert "tutorials/frame-animation/large-pixel-animation.md" in files_map
    assert "tutorials/frame-animation/mannequin-motion.md" in files_map
    for rel_str, expected_digest in files_map.items():
        actual_digest = hashlib.sha256((SKILL_DIR / rel_str).read_bytes()).hexdigest()
        assert actual_digest == expected_digest, f"SHA-256 mismatch for {rel_str}"


# =========================================================================
# R3 Sign-Off Fixes (6 Codex R3 P1s + 2 Live Local Smoke Fixes)
# =========================================================================
def test_r3_fix1_empty_refreshed_sha256_does_not_disable_checksum():
    initial = {
        "output_key": "primary",
        "media_type": "image",
        "url": "https://storage.googleapis.com/b/old.png",
        "sha256": "a" * 64,
        "byte_size": 123,
        "mime_type": "image/png",
    }
    refreshed = {
        "output_key": "primary",
        "media_type": "image",
        "url": "https://storage.googleapis.com/b/new.png",
        "sha256": "",
        "byte_size": None,
        "mime_type": "   ",
    }
    merged = dl._merge_refreshed_entry(initial, refreshed)
    assert merged["sha256"] == "a" * 64
    assert merged["byte_size"] == 123
    assert merged["mime_type"] == "image/png"


def test_r3_fix2_smart_ui_poll_and_wait_reject_empty_outputs(tmp_path, monkeypatch):
    empty_ui_job = {
        "job_id": "job_ui_empty",
        "workflow_name": "ui_package_gen",
        "status": "completed",
        "outputs": [],
    }
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")
    monkeypatch.setattr(MeowaClient, "get_job", lambda self, jid: empty_ui_job)
    monkeypatch.setattr(MeowaClient, "wait_job", lambda self, jid, max_wait=None: empty_ui_job)
    rc_poll = meowa.main(["--output-dir", str(tmp_path), "poll", "job_ui_empty", "--json"])
    assert rc_poll == 1
    rc_wait = meowa.main(["--output-dir", str(tmp_path), "wait", "job_ui_empty", "--json"])
    assert rc_wait == 1


def test_r3_fix3_polling_read_timeout_preserves_game_designer_continuation_ids(monkeypatch, capsys):
    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_tok")
    receipt = {
        "job_id": "job_gd_r3",
        "api_job_id": "job_gd_r3",
        "status": "queued",
        "stage": "queued",
        "poll_url": "/api/v2/jobs/job_gd_r3",
        "workflow_name": "game_designer",
        "project_id": "proj_gd_r3",
        "thread_id": "thread_gd_r3",
        "accepted_message_id": "msg_gd_r3",
        "run_id": "job_gd_r3",
        "stream_url": "/api/v2/game-designer/runs/job_gd_r3/stream",
        "events_url": "/api/v2/game-designer/runs/job_gd_r3/events",
    }
    monkeypatch.setattr(MeowaClient, "request_json", lambda self, *a, **kw: (202, receipt))

    def _raise_read_timeout(self, jid, max_wait=None):
        raise requests.ReadTimeout("simulated polling socket timeout")

    monkeypatch.setattr(MeowaClient, "wait_job", _raise_read_timeout)
    rc = meowa.main(["game-designer", "run", "--prompt", "test", "--wait-timeout", "1", "--json"])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["timed_out"] is True
    assert out["job_id"] == "job_gd_r3"
    assert out["project_id"] == "proj_gd_r3"
    assert out["thread_id"] == "thread_gd_r3"
    assert out["accepted_message_id"] == "msg_gd_r3"
    assert out["run_id"] == "job_gd_r3"


def test_r3_fix4_quoted_oauth_client_secret_redacted_in_analysis():
    sanitized = dl.sanitize_structured_value(
        {
            "client_secret": "top_secret_val",
            "note": 'leaked {"client_secret": "oauth_secret_xyz", "signing_token": "tok_999"}',
        }
    )
    assert "client_secret" not in sanitized
    assert "oauth_secret_xyz" not in sanitized["note"]
    assert "tok_999" not in sanitized["note"]
    assert "***REDACTED***" in sanitized["note"]


def test_r3_fix5_deflated_empty_directory_in_spine_zip_accepted(tmp_path):
    deflated_zip = tmp_path / "deflated_empty_dir.zip"
    with zipfile.ZipFile(deflated_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("assets/", b"")
        zf.writestr("assets/hero.json", b"{}")
        zf.writestr("assets/hero.atlas", b"hero.png\n")
    with zipfile.ZipFile(deflated_zip, "r") as zf:
        dir_info = zf.getinfo("assets/")
        assert dir_info.file_size == 0
        assert dir_info.compress_size > 0
    dl.validate_zip_archive(deflated_zip, kind="spine_runtime")


def test_r3_fix6_delayed_403_diagnostic_body_respects_transfer_deadline(tmp_path, monkeypatch):
    class Delayed403Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            self.send_response(403)
            self.send_header("Content-Type", "application/xml")
            self.send_header("Content-Length", "128")
            self.end_headers()
            try:
                time.sleep(0.35)
                self.wfile.write(b"<Error><Code>AccessDenied</Code></Error>" + b" " * 88)
                self.wfile.flush()
            except OSError:
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Delayed403Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        monkeypatch.setattr(dl, "_IMAGE_DOWNLOAD_BODY_DEADLINE_SECONDS", 0.05)
        monkeypatch.setattr(dl, "_MAX_TOTAL_TRANSFER_DEADLINE_SECONDS", 0.05)
        t0 = time.monotonic()
        with pytest.raises(requests.ReadTimeout):
            dl.download_file(
                f"{base}/denied.png",
                tmp_path / "denied.png",
                timeout=0.05,
                total_deadline_seconds=0.05,
                auth_origin=base,
                require_media=True,
                max_attempts=1,
            )
        elapsed = time.monotonic() - t0
        assert elapsed < 0.25, f"403 diagnostic body overran deadline ({elapsed:.3f}s)"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_r3_fix7_omni_source_padding_uniform_vs_directional_separation():
    from api import animations as anim_mod

    parser = meowa.build_parser()
    ns_uniform = parser.parse_args(["anim", "omni-ref", "--prompt", "hi", "--padding", "8"])
    pad_u = anim_mod._build_source_padding(ns_uniform)
    assert pad_u == {"enabled": True, "pixels": 8, "alignment": "center"}

    ns_dir = parser.parse_args(["anim", "omni-ref", "--prompt", "hi", "--padding-bottom", "4"])
    pad_d = anim_mod._build_source_padding(ns_dir)
    assert pad_d == {"enabled": True, "alignment": "center", "top": 0, "bottom": 4, "left": 0, "right": 0}
    assert "pixels" not in pad_d

    ns_both = parser.parse_args(["anim", "omni-ref", "--prompt", "hi", "--padding", "8", "--padding-bottom", "4"])
    with pytest.raises(api_client.CliUsageError, match="Cannot combine"):
        anim_mod._build_source_padding(ns_both)


def test_r3_fix8_env_dev_api_key_takes_precedence_over_dotenv_api_key(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("MEOWART_API_KEY=dotenv_online_key\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MEOWA_API_KEY", raising=False)
    monkeypatch.delenv("MEOWART_API_KEY", raising=False)
    monkeypatch.setenv("DEV_API_KEY", "local_dev_env_key")
    # Default (production api.meowa.ai): NEVER read generic DEV_API_KEY; fall back to MEOWART_API_KEY in .env
    assert api_client.resolve_auth_token() == "dotenv_online_key"
    # Loopback (allow_dev_key=True): env DEV_API_KEY takes precedence over .env
    assert api_client.resolve_auth_token(allow_dev_key=True) == "x-dev-key:local_dev_env_key"


def test_r3_fix9_no_drain_session_send_prepared_merges_proxy_and_ca_env(tmp_path, monkeypatch):
    ca_file = tmp_path / "custom_ca.pem"
    ca_file.write_text("dummy-ca", encoding="utf-8")
    monkeypatch.delenv("https_proxy", raising=False)
    monkeypatch.delenv("http_proxy", raising=False)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:49999")
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(ca_file))
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)

    captured_remote: dict[str, Any] = {}
    with dl.NoDrainRedirectSession(loopback=False) as sess:
        def _fake_send(prep, **kwargs):
            captured_remote.update(kwargs)
            return "ok"
        monkeypatch.setattr(sess, "send", _fake_send)
        prep = sess.prepare_request(requests.Request("GET", "https://api.meowa.ai/api/v2/pricing"))
        assert sess.send_prepared(prep, timeout=5, verify=True, stream=True) == "ok"
    assert captured_remote["allow_redirects"] is False
    assert captured_remote["verify"] == str(ca_file)
    assert captured_remote["proxies"].get("https") == "http://127.0.0.1:49999"

    captured_loopback: dict[str, Any] = {}
    with dl.NoDrainRedirectSession(loopback=True) as sess_lb:
        def _fake_send_lb(prep, **kwargs):
            captured_loopback.update(kwargs)
            return "ok"
        monkeypatch.setattr(sess_lb, "send", _fake_send_lb)
        prep_lb = sess_lb.prepare_request(requests.Request("GET", "http://127.0.0.1:9901/api/v2/pricing"))
        assert sess_lb.send_prepared(prep_lb, timeout=5, verify=True, stream=True) == "ok"
    assert captured_loopback["allow_redirects"] is False
    assert captured_loopback["verify"] is True
    assert captured_loopback["proxies"] == {}


def test_r3_fix10_hd_map_preset_id_translates_tile_library_id(monkeypatch):
    from api import maps as maps_mod

    client = MeowaClient(api_base="https://api.meowa.ai", api_key="ma_live_test")
    calls = []

    def _fake_req(method, path, *, params=None, auth_required=True, **kwargs):
        calls.append((method, path, params))
        return 200, {
            "total": 1,
            "items": [
                {
                    "id": "hd-isometric-b8efa00354591c20",
                    "catalog_id": "hd-isometric",
                    "template_id": "modern",
                    "group": "hd_single",
                    "filename": "0.png",
                }
            ],
        }

    monkeypatch.setattr(client, "request_json", _fake_req)
    resolved = maps_mod._resolve_hd_preset_ids(
        client,
        catalog_id="hd-isometric",
        raw_ids=["hd-isometric-b8efa00354591c20", "catalog:hd-isometric-modern-hd_single-1.png"],
        quote_only=False,
    )
    assert resolved == [
        "catalog:hd-isometric-modern-hd_single-0.png",
        "catalog:hd-isometric-modern-hd_single-1.png",
    ]
    assert len(calls) == 1
    assert calls[0][1] == "/api/v2/maps/tile-library"


def test_r3_fix11_side_scrolling_omitted_mode_derives_explicit_mode():
    from api import maps as maps_mod

    parser = meowa.build_parser()
    client = MeowaClient(api_base="https://api.meowa.ai", api_key="ma_live_test")

    ns_preview = parser.parse_args(["maps", "pixel-side-scrolling", "--midground", "forest"])
    b_prev = maps_mod._side_scrolling_base_body(client, ns_preview)
    assert b_prev["mode"] == "preview"

    ns_full = parser.parse_args([
        "maps", "hd-side-scrolling", "--midground", "road",
        "--loop-midground", "--loop-background", "--loop-foreground",
    ])
    b_full = maps_mod._side_scrolling_base_body(client, ns_full)
    assert b_full["mode"] == "full"

    ns_partial = parser.parse_args(["maps", "pixel-side-scrolling", "--midground", "road", "--loop-midground"])
    b_part = maps_mod._side_scrolling_base_body(client, ns_partial)
    assert b_part["mode"] == "preview"
    assert b_part["layers"]["midground"]["postprocess"]["loop"] is True

    ns_post = parser.parse_args(["maps", "pixel-side-scrolling", "--loop-only", "--layer", "midground", "--pixel-size", "4"])
    b_post = maps_mod._side_scrolling_base_body(client, ns_post)
    assert b_post["mode"] == "post_only"


def test_r3_fix12_spine_selected_parts_strips_inspect_geometry_fields():
    from api import spine as spine_mod

    raw = json.dumps([
        {
            "page": "skin.png",
            "name": "Arrow",
            "index": 0,
            "x": 1723,
            "y": 4,
            "width": 321,
            "height": 741,
            "rotation": 0,
        }
    ])
    assert spine_mod._normalize_selected_parts(raw) == [
        {"page": "skin.png", "name": "Arrow", "index": 0}
    ]


def test_r3_fix13_side_scrolling_empty_postprocess_normalizes_loop_and_preserves_override():
    from api import maps as maps_mod

    parser = meowa.build_parser()
    client = MeowaClient(api_base="https://api.meowa.ai", api_key="ma_live_test")

    # 1. Omitted --mode + --loop-midground + postprocess: null -> normalized to {"loop": True} (30 cr)
    ns_null = parser.parse_args([
        "maps", "pixel-side-scrolling",
        "--midground", "road",
        "--target-layer", "midground",
        "--loop-midground",
        "--layers-json", '{"midground":{"postprocess":null}}',
    ])
    b_null = maps_mod._side_scrolling_base_body(client, ns_null)
    assert b_null["mode"] == "preview"
    assert b_null["layers"]["midground"]["postprocess"] == {"loop": True}

    # 2. Empty string postprocess and mixed-case layer key also normalize cleanly
    ns_empty = parser.parse_args([
        "maps", "hd-side-scrolling",
        "--midground", "road",
        "--target-layer", "midground",
        "--loop-midground",
        "--layers-json", '{"MIDGROUND":{"postprocess":""}}',
    ])
    b_empty = maps_mod._side_scrolling_base_body(client, ns_empty)
    assert b_empty["mode"] == "preview"
    assert b_empty["layers"]["MIDGROUND"]["postprocess"] == {"loop": True}

    # 3. Explicit per-layer {"loop": false} override MUST be preserved (20 cr, matching runtime)
    ns_override = parser.parse_args([
        "maps", "pixel-side-scrolling",
        "--midground", "road",
        "--target-layer", "midground",
        "--loop-midground",
        "--layers-json", '{"midground":{"postprocess":{"loop":false}}}',
    ])
    b_override = maps_mod._side_scrolling_base_body(client, ns_override)
    assert b_override["mode"] == "preview"
    assert b_override["layers"]["midground"]["postprocess"] == {"loop": False}

    # 4. Explicit --mode preview + --loop-midground + postprocess: null also normalizes to {"loop": True}
    ns_explicit_prev = parser.parse_args([
        "maps", "pixel-side-scrolling",
        "--mode", "preview",
        "--midground", "road",
        "--target-layer", "midground",
        "--loop-midground",
        "--layers-json", '{"midground":{"postprocess":null}}',
    ])
    b_explicit_prev = maps_mod._side_scrolling_base_body(client, ns_explicit_prev)
    assert b_explicit_prev["mode"] == "preview"
    assert b_explicit_prev["layers"]["midground"]["postprocess"] == {"loop": True}

    # 5. Omitting --target-layer derives identical target_layers for BOTH --quote and submit
    for subcmd in ("pixel-side-scrolling", "hd-side-scrolling"):
        ns_q = parser.parse_args([
            "maps", subcmd,
            "--midground", "road",
            "--loop-midground",
            "--layers-json", '{"midground":{"postprocess":null}}',
            "--quote",
        ])
        ns_sub = parser.parse_args([
            "maps", subcmd,
            "--midground", "road",
            "--loop-midground",
            "--layers-json", '{"midground":{"postprocess":null}}',
        ])
        bq = maps_mod._side_scrolling_base_body(client, ns_q)
        bsub = maps_mod._side_scrolling_base_body(client, ns_sub)
        assert bq["target_layers"] == ["midground"]
        assert bsub["target_layers"] == ["midground"]
        assert bq["mode"] == bsub["mode"] == "preview"
        assert bq["layers"] == bsub["layers"] == {"midground": {"postprocess": {"loop": True}}}
