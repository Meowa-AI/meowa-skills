"""Hardened V2 media download, redirect security, 403 refresh, and artifact boundary regressions."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread
import time

import pytest
import requests

SKILL_DIR = Path(__file__).resolve().parents[1] / "skills/game-assets"
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))

from api import client as api_client
from api import download as dl


@pytest.mark.parametrize("interruptions", [0, 1, 3])
def test_media_body_disconnect_retries_without_publishing_partial_file(
    tmp_path, monkeypatch, interruptions,
):
    calls: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", "5")
            self.end_headers()
            self.wfile.write(b"fi" if len(calls) <= interruptions else b"final")
            self.close_connection = True

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    direct = requests.Session()
    direct.trust_env = False
    monkeypatch.setattr(
        dl.requests,
        "get",
        lambda url, **kwargs: direct.get(f"http://127.0.0.1:{server.server_port}/final.png", **kwargs),
    )
    monkeypatch.setattr(dl.time, "sleep", lambda _seconds: None)
    target = tmp_path / "final.png"
    target.write_bytes(b"existing final")
    try:
        def run_download():
            return dl.download_file(
                "https://media-cn.meowjito.com/public/final.png",
                target,
                timeout=45,
                verify=True,
                require_media=True,
            )

        if interruptions == 3:
            with pytest.raises(requests.exceptions.ChunkedEncodingError):
                run_download()
            assert target.read_bytes() == b"existing final"
        else:
            assert run_download() == "image/png"
            assert target.read_bytes() == b"final"
        assert len(calls) == min(interruptions + 1, 3)
        assert not list(tmp_path.glob("*.part"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_b01_download_failure_403_logs_sanitized_oss_diagnostics_without_secrets(
    tmp_path, monkeypatch, capsys,
):
    signed_url = (
        "https://bucket.oss-cn-shanghai.aliyuncs.com/public/final/hero.png"
        "?OSSAccessKeyId=LTAI5tSECRETKEY99&Expires=1700000000&Signature=SUPER_SECRET_SIG_403"
    )
    xml_body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Error>"
        "<Code>AccessDenied</Code>"
        "<Message>Request has expired. Signature=SUPER_SECRET_SIG_403 "
        "url=https://bucket.oss-cn-shanghai.aliyuncs.com/internal?token=LEAK_ME</Message>"
        "<RequestId>XML-REQ-FALLBACK</RequestId>"
        "</Error>"
    ).encode("utf-8")

    class Fake403Response:
        status_code = 403
        headers = {
            "Content-Type": "application/xml",
            "X-OSS-Request-Id": "6744AABBCCDD1122",
        }
        content = xml_body

        def raise_for_status(self):
            raise requests.HTTPError(
                f"403 Client Error: Forbidden for url: {signed_url}",
                response=self,
            )

        def close(self):
            pass

    monkeypatch.setattr(dl.requests, "get", lambda *_args, **_kwargs: Fake403Response())

    job = {
        "job_id": "job_403",
        "status": "success",
        "outputs": [{"output_key": "image", "media_type": "image", "url": signed_url}],
    }
    with pytest.raises(RuntimeError):
        dl.save_v2_job_outputs(
            job_payload=job,
            output_dir=tmp_path,
            resolve_media_url=lambda u: (u, api_client.base_headers("ma_live_TOP_SECRET_API_KEY")),
            refresh_job=None,
            timeout=30,
            verify=True,
        )

    stderr = capsys.readouterr().err
    assert "[WARN] final media download failed:" in stderr
    assert "error_type=HTTPError" in stderr
    assert "status=403" in stderr
    assert "code=AccessDenied" in stderr
    assert "Request has expired." in stderr
    assert "x-oss-request-id=6744AABBCCDD1122" in stderr
    assert "attempts=1" in stderr
    assert "elapsed_ms=" in stderr
    assert "url=https://bucket.oss-cn-shanghai.aliyuncs.com" in stderr
    assert "/public/final/hero.png" not in stderr
    for forbidden in (
        "SUPER_SECRET_SIG_403",
        "LTAI5tSECRETKEY99",
        "Expires=1700000000",
        "LEAK_ME",
        "ma_live_TOP_SECRET_API_KEY",
        "?",
    ):
        assert forbidden not in stderr


def test_b01_download_failure_503_and_timeout_log_attempts_headers_and_redacted_url(
    tmp_path, monkeypatch, capsys,
):
    monkeypatch.setattr(dl.time, "sleep", lambda _seconds: None)

    gcs_url = (
        "https://storage.googleapis.com/meowa-bucket/final/sprite.png"
        "?X-Goog-Algorithm=GOOG4-RSA-SHA256&X-Goog-Signature=GCS_SECRET_HEX_999"
    )
    json_body = (
        '{"error": {"code": 503, "status": "UNAVAILABLE", '
        '"message": "Backend temporarily unavailable token=INNER_SECRET"}}'
    ).encode("utf-8")

    class Fake503Response:
        status_code = 503
        headers = {
            "Content-Type": "application/json",
            "x-guploader-uploadid": "ADPycd-upload-503",
            "x-request-id": "req-gcs-503",
        }
        content = json_body

        def raise_for_status(self):
            raise requests.HTTPError(f"503 Server Error for url: {gcs_url}", response=self)

        def close(self):
            pass

    get_calls = 0

    def fake_get_503(*_args, **_kwargs):
        nonlocal get_calls
        get_calls += 1
        return Fake503Response()

    monkeypatch.setattr(dl.requests, "get", fake_get_503)
    with pytest.raises(RuntimeError):
        dl.save_v2_job_outputs(
            job_payload={"job_id": "j503", "status": "success", "outputs": [{"output_key": "img", "media_type": "image", "url": gcs_url}]},
            output_dir=tmp_path / "run_503",
            resolve_media_url=None,
            refresh_job=None,
            timeout=30,
        )
    assert get_calls == 3
    err_503 = capsys.readouterr().err
    assert "error_type=HTTPError" in err_503
    assert "status=503" in err_503
    assert "code=UNAVAILABLE" in err_503
    assert "Backend temporarily unavailable" in err_503
    assert "x-guploader-uploadid=ADPycd-upload-503" in err_503
    assert "x-request-id=req-gcs-503" in err_503
    assert "attempts=3" in err_503
    assert "elapsed_ms=" in err_503
    assert "url=https://storage.googleapis.com" in err_503
    assert "/meowa-bucket/final/sprite.png" not in err_503
    for forbidden in ("GCS_SECRET_HEX_999", "X-Goog-Signature", "INNER_SECRET", "?"):
        assert forbidden not in err_503

    timeout_url = "https://media-cn.meowjito.com/public/final/slow.png?Signature=TIMEOUT_SECRET_SIG"
    timeout_calls = 0

    def fake_get_timeout(*_args, **_kwargs):
        nonlocal timeout_calls
        timeout_calls += 1
        raise requests.ReadTimeout(f"Read timed out for {timeout_url} Bearer ma_live_LEAKED_TOKEN")

    monkeypatch.setattr(dl.requests, "get", fake_get_timeout)
    with pytest.raises(RuntimeError):
        dl.save_v2_job_outputs(
            job_payload={"job_id": "jto", "status": "success", "outputs": [{"output_key": "img", "media_type": "image", "url": timeout_url}]},
            output_dir=tmp_path / "run_timeout",
            resolve_media_url=None,
            refresh_job=None,
            timeout=30,
        )
    assert timeout_calls == 3
    err_timeout = capsys.readouterr().err
    assert "error_type=ReadTimeout" in err_timeout
    assert "attempts=3" in err_timeout
    assert "elapsed_ms=" in err_timeout
    assert "url=https://media-cn.meowjito.com" in err_timeout
    assert "/public/final/slow.png" not in err_timeout
    for forbidden in ("TIMEOUT_SECRET_SIG", "ma_live_LEAKED_TOKEN", "Signature=", "?"):
        assert forbidden not in err_timeout


def _make_image_response(body: bytes = b"\x89PNG\r\n\x1a\nfinal-bytes"):
    class FakeOK:
        status_code = 200
        headers = {"Content-Type": "image/png", "Content-Length": str(len(body))}

        def raise_for_status(self):
            return None

        def iter_content(self, chunk_size=65536):
            yield body

        def close(self):
            pass

    return FakeOK()


def _make_403_response(url: str):
    class Fake403:
        status_code = 403
        headers = {"Content-Type": "application/xml", "X-OSS-Request-Id": "REQ-403"}
        content = b"<Error><Code>AccessDenied</Code><Message>Request has expired</Message></Error>"

        def raise_for_status(self):
            raise requests.HTTPError(f"403 Forbidden: {url}", response=self)

        def close(self):
            pass

    return Fake403()


def test_b02_expired_signed_url_403_refreshes_same_job_once_and_succeeds(
    tmp_path, monkeypatch, capsys,
):
    expired_url = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/hero.png?Expires=1&Signature=EXPIRED_SIG"
    fresh_url = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/hero.png?Expires=9999&Signature=FRESH_SIG"
    refresh_calls = 0
    seen_urls: list[str] = []

    def fake_get(url, **_kwargs):
        seen_urls.append(url)
        if "EXPIRED_SIG" in url:
            return _make_403_response(url)
        return _make_image_response(b"refreshed-hero-png")

    def fake_refresh():
        nonlocal refresh_calls
        refresh_calls += 1
        return {
            "job_id": "job_refresh_1",
            "status": "success",
            "outputs": [{"output_key": "hero", "media_type": "image", "url": fresh_url}],
        }

    monkeypatch.setattr(dl.requests, "get", fake_get)
    manifest = dl.save_v2_job_outputs(
        job_payload={
            "job_id": "job_refresh_1",
            "status": "success",
            "outputs": [{"output_key": "hero", "media_type": "image", "url": expired_url}],
        },
        output_dir=tmp_path,
        resolve_media_url=None,
        refresh_job=fake_refresh,
    )
    assert refresh_calls == 1
    assert seen_urls == [expired_url, fresh_url]
    assert len(manifest["outputs"]) == 1
    saved_file = Path(manifest["outputs"][0]["path"])
    assert saved_file.read_bytes() == b"refreshed-hero-png"
    stderr = capsys.readouterr().err
    assert "EXPIRED_SIG" not in stderr
    assert "FRESH_SIG" not in stderr


def test_b02_repeated_403_stops_at_max_refresh_limit(tmp_path, monkeypatch):
    refresh_calls = 0

    def fake_get(url, **_kwargs):
        return _make_403_response(url)

    def fake_refresh():
        nonlocal refresh_calls
        refresh_calls += 1
        return {
            "job_id": "job_repeat_403",
            "status": "success",
            "outputs": [
                {
                    "output_key": "hero",
                    "media_type": "image",
                    "url": f"https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/hero.png?Signature=TRY_{refresh_calls}",
                }
            ],
        }

    monkeypatch.setattr(dl.requests, "get", fake_get)
    with pytest.raises(RuntimeError):
        dl.save_v2_job_outputs(
            job_payload={
                "job_id": "job_repeat_403",
                "status": "success",
                "outputs": [
                    {
                        "output_key": "hero",
                        "media_type": "image",
                        "url": "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/hero.png?Signature=INIT",
                    }
                ],
            },
            output_dir=tmp_path,
            resolve_media_url=None,
            refresh_job=fake_refresh,
        )
    assert refresh_calls == dl._MAX_SIGNED_URL_REFRESH_ATTEMPTS


def test_b02_refresh_rejects_non_allowlist_or_non_https_urls(tmp_path, monkeypatch, capsys):
    expired_url = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/hero.png?Signature=EXPIRED"
    seen_urls: list[str] = []

    def fake_get(url, **_kwargs):
        seen_urls.append(url)
        return _make_403_response(url)

    # Refresh returns only an HTTP URL in outputs[] plus a sneaky non-allowlist result.debug_url
    def fake_refresh():
        return {
            "job_id": "job_bad_refresh",
            "status": "success",
            "outputs": [{"output_key": "hero", "media_type": "image", "url": "http://insecure.example/hero.png"}],
            "result": {"debug_url": "https://evil.example/intermediate.png"},
        }

    monkeypatch.setattr(dl.requests, "get", fake_get)
    with pytest.raises(RuntimeError):
        dl.save_v2_job_outputs(
            job_payload={
                "job_id": "job_bad_refresh",
                "status": "success",
                "outputs": [{"output_key": "hero", "media_type": "image", "url": expired_url}],
            },
            output_dir=tmp_path,
            resolve_media_url=None,
            refresh_job=fake_refresh,
        )
    assert seen_urls == [expired_url]
    stderr = capsys.readouterr().err
    assert "refresh_result=no_allowed_url" in stderr
    assert "evil.example" not in stderr


def test_b02_refresh_reuses_refreshed_urls_for_multi_output(tmp_path, monkeypatch):
    refresh_calls = 0
    seen_urls: list[str] = []

    def fake_get(url, **_kwargs):
        seen_urls.append(url)
        if "OLD" in url:
            return _make_403_response(url)
        return _make_image_response(b"ok-" + url.rsplit("/", 1)[-1].split("?", 1)[0].encode())

    def fake_refresh():
        nonlocal refresh_calls
        refresh_calls += 1
        return {
            "job_id": "job_multi",
            "status": "success",
            "outputs": [
                {"output_key": "a", "media_type": "image", "url": "https://media.meowa.ai/a.png?Signature=NEW1"},
                {"output_key": "b", "media_type": "image", "url": "https://media.meowa.ai/b.png?Signature=NEW2"},
            ],
        }

    monkeypatch.setattr(dl.requests, "get", fake_get)
    manifest = dl.save_v2_job_outputs(
        job_payload={
            "job_id": "job_multi",
            "status": "success",
            "outputs": [
                {"output_key": "a", "media_type": "image", "url": "https://media.meowa.ai/a.png?Signature=OLD1"},
                {"output_key": "b", "media_type": "image", "url": "https://media.meowa.ai/b.png?Signature=OLD2"},
            ],
        },
        output_dir=tmp_path,
        resolve_media_url=None,
        refresh_job=fake_refresh,
    )
    assert refresh_calls == 1
    assert len(manifest["outputs"]) == 2
    assert seen_urls == [
        "https://media.meowa.ai/a.png?Signature=OLD1",
        "https://media.meowa.ai/a.png?Signature=NEW1",
        "https://media.meowa.ai/b.png?Signature=NEW2",
    ]


def test_b03_missing_content_length_image_stream_not_killed_by_small_image_deadline(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(dl, "_IMAGE_DOWNLOAD_BODY_DEADLINE_SECONDS", 0.05)

    class ChunkedHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for chunk in (b"part1-", b"part2-", b"part3"):
                time.sleep(0.04)
                self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), ChunkedHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    direct = requests.Session()
    direct.trust_env = False
    monkeypatch.setattr(
        dl.requests,
        "get",
        lambda url, **kwargs: direct.get(f"http://127.0.0.1:{server.server_port}/chunked.png", **kwargs),
    )
    target = tmp_path / "chunked.png"
    try:
        ct = dl.download_file("https://media.meowa.ai/chunked.png", target, timeout=5, require_media=True)
        assert ct == "image/png"
        assert target.read_bytes() == b"part1-part2-part3"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_b03_explicit_small_image_retains_absolute_deadline_protection(tmp_path, monkeypatch):
    monkeypatch.setattr(dl, "_IMAGE_DOWNLOAD_BODY_DEADLINE_SECONDS", 0.12)
    monkeypatch.setattr(dl.time, "sleep", lambda _s: None)

    class SlowSmallHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", "100")
            self.end_headers()
            try:
                self.wfile.write(b"ab")
                self.wfile.flush()
                time.sleep(1.0)
            except OSError:
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), SlowSmallHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    direct = requests.Session()
    direct.trust_env = False
    monkeypatch.setattr(
        dl.requests,
        "get",
        lambda url, **kwargs: direct.get(f"http://127.0.0.1:{server.server_port}/small.png", **kwargs),
    )
    target = tmp_path / "small.png"
    try:
        with pytest.raises((requests.Timeout, requests.RequestException, OSError)):
            dl.download_file("https://media.meowa.ai/small.png", target, timeout=5, require_media=True, max_attempts=1)
        assert not target.exists()
        assert not list(tmp_path.glob("*.part"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_p1_1_download_redirect_strips_auth_headers_for_external_storage(tmp_path, monkeypatch):
    recorded: list[tuple[str, dict]] = []

    class RedirectResp:
        status_code = 302
        headers = {"Location": "https://storage.googleapis.com/bucket/final.png?Signature=SIGNED"}

        def close(self):
            pass

    def fake_get(url, *, headers=None, allow_redirects=True, **_kwargs):
        assert allow_redirects is False
        recorded.append((url, dict(headers or {})))
        if url.startswith("https://api.meowa.ai/"):
            return RedirectResp()
        return _make_image_response(b"redirected-ok")

    monkeypatch.setattr(dl.requests, "get", fake_get)
    target = tmp_path / "final.png"
    dl.download_file(
        "https://api.meowa.ai/api/v2/media/proxy/1",
        target,
        headers={"Authorization": "Bearer secret-tok", "X-Dev-Key": "dev-secret", "User-Agent": "meowa"},
        auth_host="api.meowa.ai",
        require_media=True,
    )
    assert target.read_bytes() == b"redirected-ok"
    assert len(recorded) == 2
    assert recorded[0][1].get("Authorization") == "Bearer secret-tok"
    assert recorded[0][1].get("X-Dev-Key") == "dev-secret"
    assert "Authorization" not in recorded[1][1]
    assert "X-Dev-Key" not in recorded[1][1]


def test_p1_1_download_redirect_rejects_http_downgrade(tmp_path, monkeypatch):
    class DowngradeResp:
        status_code = 302
        headers = {"Location": "http://insecure.example/final.png"}

        def close(self):
            pass

    monkeypatch.setattr(dl.requests, "get", lambda *_args, **_kwargs: DowngradeResp())
    with pytest.raises(ValueError, match="non-HTTPS redirect"):
        dl.download_file("https://api.meowa.ai/api/v2/media/1", tmp_path / "out.png", require_media=True)


def test_p1_1_download_redirect_rejects_more_than_three_hops_with_sanitized_diagnostics(
    tmp_path, monkeypatch, capsys,
):
    hop = 0

    def fake_get(url, **_kwargs):
        nonlocal hop
        hop += 1

        class LoopResp:
            status_code = 302
            headers = {"Location": f"https://media.meowa.ai/hop/{hop}?Signature=SECRET_HOP_{hop}"}

            def close(self):
                pass

        return LoopResp()

    monkeypatch.setattr(dl.requests, "get", fake_get)
    with pytest.raises(RuntimeError):
        dl.save_v2_job_outputs(
            job_payload={
                "job_id": "job_hops",
                "status": "success",
                "outputs": [
                    {
                        "output_key": "img",
                        "media_type": "image",
                        "url": "https://media.meowa.ai/hop/0?Signature=SECRET_HOP_0",
                    }
                ],
            },
            output_dir=tmp_path,
            resolve_media_url=None,
            refresh_job=None,
        )
    assert hop == dl._MAX_DOWNLOAD_REDIRECTS + 1
    stderr = capsys.readouterr().err
    assert "TooManyRedirects" in stderr
    assert "SECRET_HOP_" not in stderr
    assert "?" not in stderr


def test_p1_2_custom_api_base_rejected_for_distributed_skill_and_api_base_used_for_403_refresh(
    tmp_path, monkeypatch,
):
    with pytest.raises(ValueError, match="https://api.meowa.ai"):
        api_client.MeowaClient(api_base="https://evil.example", api_key="ma_live_test")

    monkeypatch.setattr(api_client, "normalize_api_base", lambda raw: str(raw).rstrip("/"))
    client = api_client.MeowaClient(api_base="https://staging.meowa.example", api_key="ma_live_test")
    poll_urls: list[str] = []

    def fake_request_json(method, path, **kwargs):
        poll_urls.append(client.build_url(path))
        return 200, {
            "job_id": "job_stage",
            "status": "success",
            "outputs": [
                {
                    "output_key": "sprite",
                    "media_type": "image",
                    "url": "https://media.meowa.ai/sprite.png?Signature=FRESH",
                }
            ],
        }

    monkeypatch.setattr(client, "request_json", fake_request_json)
    monkeypatch.setattr(
        dl.requests,
        "get",
        lambda url, **_kw: _make_403_response(url) if "EXPIRED" in url else _make_image_response(b"ok-stage"),
    )
    import argparse

    manifest = client.collect_job_outputs(
        job_id="job_stage",
        args=argparse.Namespace(output_dir=str(tmp_path)),
        already_polled={
            "job_id": "job_stage",
            "status": "success",
            "outputs": [
                {
                    "output_key": "sprite",
                    "media_type": "image",
                    "url": "https://media.meowa.ai/sprite.png?Signature=EXPIRED",
                }
            ],
        },
    )
    assert poll_urls == ["https://staging.meowa.example/api/v2/jobs/job_stage"]
    assert len(manifest["outputs"]) == 1


@pytest.mark.parametrize("interrupt", [False, True])
@pytest.mark.parametrize("seed", ["", "anim-skeleton-" + "向前走" * 20], ids=["poll", "long-motion"])
def test_full_job_id_isolates_downloads_with_matching_prefixes(tmp_path, monkeypatch, interrupt, seed):
    import argparse

    client = api_client.MeowaClient(api_key="mjob_test")
    first, second = ("job_45fe" + digit * 28 for digit in "12")

    def fake_get(url, **_kwargs):
        if interrupt and url.endswith(f"/{second}/action.png"):
            raise ValueError("interrupted action")
        return _make_image_response(url.encode())

    monkeypatch.setattr(dl.requests, "get", fake_get)

    def collect(job_id):
        outputs = [
            {"output_key": key, "media_type": "image", "url": f"https://media.meowa.ai/{job_id}/{key}.png"}
            for key in ("cover", "action")
        ]
        return client.collect_job_outputs(
            job_id=job_id, args=argparse.Namespace(output_dir=tmp_path), slug_seed=seed,
            already_polled={
                "job_id": job_id, "status": "success", "workflow_name": "pixel_character_reskin", "outputs": outputs,
            },
        )

    original = collect(first)
    folder = Path(original["outputs"][0]["path"]).parent
    saved = {p: p.read_bytes() for p in folder.iterdir()}
    assert folder / "final_outputs.json" in saved
    if interrupt:
        with pytest.raises(RuntimeError, match="incomplete final media download"):
            collect(second)
    else:
        collect(second)
    assert all(p.read_bytes() == data for p, data in saved.items())
    assert folder.name.startswith(f"{first}-")
    assert any(p.name.startswith(f"{second}-") for p in tmp_path.iterdir())
    assert collect(first) == original


def _recovery_job():
    return {
        "job_id": "job_" + "f" * 32, "status": "success", "workflow_name": "pixel_character_reskin",
        "outputs": [{"output_key": f"output_paths:{i}", "media_type": "image",
                     "url": f"https://media.meowa.ai/{i}.png"} for i in range(3)],
        "result": {"metadata": {"action_ids": ["run"], "outputs": [
            {"output_key": "output_paths:1", "action_id": "idle"},
            {"output_key": "output_paths:2", "action_id": "run"},
        ]}},
    }


@pytest.mark.parametrize("case", ["local-edit", "lost-file", "linked", "interrupted", "disk-full", "partial", "mime"])
def test_retry_isolates_the_whole_delivery(tmp_path, monkeypatch, case):
    import argparse

    payload = _recovery_job()
    client = api_client.MeowaClient(api_key="mjob_test")
    retry = False

    def get(url, **kwargs):
        if retry and case == "interrupted" and url.endswith("2.png"):
            raise KeyboardInterrupt
        response = _make_image_response(b"changed" if retry and case in {"disk-full", "interrupted"} else b"final")
        if retry and case == "mime" and url.endswith("1.png"):
            response.headers["Content-Type"] = "image/webp"
        return response

    monkeypatch.setattr(dl.requests, "get", get)
    monkeypatch.setattr(api_client, "_output_dir_hook", lambda root, seed: Path(root) / (seed + "-hook"))

    def collect():
        return client.collect_job_outputs(job_id=payload["job_id"], args=argparse.Namespace(output_dir=tmp_path),
                                          already_polled=payload)

    first = collect()
    target = Path(first["outputs"][1]["path"])
    folder = target.parent
    assert folder.name.endswith("-hook")
    if case == "local-edit":
        target.write_bytes(b"locally edited")
    elif case == "lost-file":
        target.rename(tmp_path / "moved.png")
    elif case == "linked":
        # A linked file with identical contents must not be opened, even on hosts
        # where creating an actual symlink requires administrator privileges.
        import stat
        from types import SimpleNamespace
        lstat = Path.lstat
        def linked(path):
            return SimpleNamespace(st_mode=stat.S_IFLNK) if path == target else lstat(path)
        monkeypatch.setattr(Path, "lstat", linked)
    elif case == "partial":
        del payload["outputs"][1]
    elif case == "disk-full":
        replace = dl.os.replace
        def fail_manifest(src, dst):
            if Path(dst).name == "final_outputs.json":
                raise OSError("disk full")
            return replace(src, dst)
        monkeypatch.setattr(dl.os, "replace", fail_manifest)
    saved = {p: p.read_bytes() for p in folder.iterdir()}
    retry = True
    if case in {"disk-full", "interrupted"}:
        with pytest.raises(KeyboardInterrupt if case == "interrupted" else OSError):
            collect()
        assert set(tmp_path.rglob("final_outputs.json")) == {folder / "final_outputs.json"}
    else:
        report = collect()
        location = Path(report["outputs"][0]["path"]).parent
        assert location != folder and location.name.startswith(payload["job_id"] + "-")
        assert {Path(row["path"]).parent for row in report["outputs"]} == {location}
        assert set(location.iterdir()) == {location / "final_outputs.json", *(Path(o["path"]) for o in report["outputs"])}
        assert json.loads((location / "final_outputs.json").read_text("utf-8")) == report
        if case == "partial":
            assert report["partial_success"] and report["missing_action_ids"] == ["idle"]
        if case == "mime":
            assert Path(report["outputs"][1]["path"]).suffix == ".webp"
    assert {p: p.read_bytes() for p in folder.iterdir()} == saved
    assert not list(tmp_path.rglob("*.tmp"))


def test_webp_without_declared_mime_never_writes_a_png_in_the_existing_folder(tmp_path, monkeypatch):
    root = tmp_path / "job"
    root.mkdir()
    unrelated = root / "02_output_paths_1.png"
    unrelated.write_bytes(b"not a downloaded file")
    response = _make_image_response()
    response.headers["Content-Type"] = "image/webp"
    monkeypatch.setattr(dl.requests, "get", lambda *a, **kw: response)
    report = dl.save_v2_job_outputs(job_payload=_recovery_job(), output_dir=root,
                                    resolve_media_url=None, refresh_job=None)
    assert list(root.iterdir()) == [unrelated]
    assert unrelated.read_bytes() == b"not a downloaded file"
    assert all(Path(row["path"]).suffix == ".webp" for row in report["outputs"])


def test_concurrent_deliveries_do_not_share_an_incomplete_folder(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    barrier = Barrier(2)
    monkeypatch.setattr(dl.requests, "get", lambda url, **kw: _make_image_response(url[-1:].encode()))

    def collect(marker):
        payload = _recovery_job()
        for item in payload["outputs"]:
            item["url"] += "?batch=" + marker
        def resolve(url):
            barrier.wait(timeout=5)
            return url, None
        return dl.save_v2_job_outputs(job_payload=payload, output_dir=tmp_path / "job",
                                      resolve_media_url=resolve, refresh_job=None)

    with ThreadPoolExecutor(2) as executor:
        reports = list(executor.map(collect, ["a", "b"]))
    for index, report in enumerate(reports):
        assert {Path(o["path"]).read_bytes() for o in report["outputs"]} == {[b"a", b"b"][index]}
    assert len(list(tmp_path.rglob("final_outputs.json"))) == 2


@pytest.mark.parametrize("command", [["poll"], ["wait", "--no-download"], ["asset-from-output", "--output-index", "1"]])
def test_wrong_job_response_is_rejected_before_reuse(tmp_path, monkeypatch, command):
    import meowa

    calls = []
    def wrong(self, method, path, **kwargs):
        calls.append(method)
        return 200, _recovery_job()
    monkeypatch.setattr(api_client.MeowaClient, "request_json", wrong)
    monkeypatch.setattr(api_client.MeowaClient, "resolve_media_url", lambda self, url: (url, None))
    monkeypatch.setattr(dl.requests, "get", lambda *a, **kw: _make_image_response())
    assert meowa.main(["--output-dir", str(tmp_path), command[0], "job_other", *command[1:]]) == 1
    assert calls == ["GET"] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("duplicate", ["media", "mapping"])
def test_ambiguous_reskin_keys_never_count_as_two_actions(duplicate):
    job = _recovery_job()
    if duplicate == "media":
        job["outputs"].append(job["outputs"][1])
    else:
        job["result"]["metadata"]["outputs"].append({"output_key": "output_paths:1", "action_id": "walk"})
    view = dl.reskin_delivery(job)
    assert view["partial_success"] and view["action_ids"] == ["run"]


def test_p1_2_duplicate_output_key_refresh_preserves_all_urls_without_overwrite(tmp_path, monkeypatch):
    seen_urls: list[str] = []

    def fake_get(url, **_kwargs):
        seen_urls.append(url)
        if "OLD" in url:
            return _make_403_response(url)
        return _make_image_response(b"img-" + url.rsplit("/", 1)[-1].split("?", 1)[0].encode())

    def fake_refresh():
        return {
            "job_id": "job_dup",
            "status": "success",
            "outputs": [
                {"output_key": "item", "media_type": "image", "url": "https://media.meowa.ai/first.png?Signature=NEW1"},
                {"output_key": "item", "media_type": "image", "url": "https://media.meowa.ai/second.png?Signature=NEW2"},
            ],
        }

    monkeypatch.setattr(dl.requests, "get", fake_get)
    manifest = dl.save_v2_job_outputs(
        job_payload={
            "job_id": "job_dup",
            "status": "success",
            "outputs": [
                {"output_key": "item", "media_type": "image", "url": "https://media.meowa.ai/first.png?Signature=OLD1"},
                {"output_key": "item", "media_type": "image", "url": "https://media.meowa.ai/second.png?Signature=OLD2"},
            ],
        },
        output_dir=tmp_path,
        resolve_media_url=None,
        refresh_job=fake_refresh,
    )
    assert len(manifest["outputs"]) == 2
    assert Path(manifest["outputs"][0]["path"]).read_bytes() == b"img-first.png"
    assert Path(manifest["outputs"][1]["path"]).read_bytes() == b"img-second.png"


def test_p1_2_error_logs_redact_container_and_host_internal_paths():
    raw = (
        "Failed reading /Users/alice/secret/project/sprite.png and "
        "/home/azureadmin/develop/meowart_server/tmp/foo.png and "
        "/app/tmp/job_1/file.png and C:\\Users\\bob\\work\\asset.png"
    )
    sanitized = dl.sanitize_diagnostic_text(raw)
    for leaked in ("/Users/alice", "/home/azureadmin", "/app/tmp", "C:\\Users\\bob"):
        assert leaked not in sanitized
    assert "<omitted-internal-path>" in sanitized


def test_task_token_never_calls_media_access(monkeypatch):
    client = api_client.MeowaClient(api_base="https://api.meowa.ai", api_key="mjob_task_token_123")

    def forbid_request(*_args, **_kwargs):
        pytest.fail("mjob_ task tokens must NEVER call /api/v2/media/access")

    monkeypatch.setattr(client, "request_json", forbid_request)
    url, headers = client.resolve_media_url("https://storage.googleapis.com/bucket/final.png?Signature=INLINE")
    assert url == "https://storage.googleapis.com/bucket/final.png?Signature=INLINE"
    assert headers is None


@pytest.mark.parametrize("bad_ct", ["application/json", "text/html; charset=utf-8", ""])
def test_content_type_rejected_before_writing_bytes(tmp_path, monkeypatch, bad_ct):
    class BadCTResponse:
        status_code = 200
        headers = {"Content-Type": bad_ct, "Content-Length": "12"}

        def raise_for_status(self):
            return None

        def iter_content(self, chunk_size=65536):
            yield b'{"error": 1}'

        def close(self):
            pass

    monkeypatch.setattr(dl.requests, "get", lambda *_args, **_kwargs: BadCTResponse())
    target = tmp_path / "asset.png"
    with pytest.raises(ValueError):
        dl.download_file("https://media.meowa.ai/asset.png", target, require_media=True)
    assert not target.exists()
    assert not list(tmp_path.glob("*.part"))


def test_sanitized_final_outputs_manifest_excludes_urls_and_debug_files(tmp_path, monkeypatch):
    monkeypatch.setattr(dl.requests, "get", lambda *_args, **_kwargs: _make_image_response(b"clean-png"))
    manifest = dl.save_v2_job_outputs(
        job_payload={
            "job_id": "job_clean",
            "status": "success",
            "workflow_name": "pixel_exact_size",
            "outputs": [
                {
                    "output_key": "sprite",
                    "media_type": "image",
                    "mime_type": "image/png",
                    "rendering_mode": "pixelated",
                    "url": "https://media.meowa.ai/sprite.png?Signature=TOP_SECRET",
                }
            ],
            "result": {"intermediate_url": "https://media.meowa.ai/secret_debug.png"},
        },
        output_dir=tmp_path,
        resolve_media_url=None,
        refresh_job=None,
    )
    created = {p.name for p in tmp_path.iterdir()}
    assert "final_outputs.json" in created
    for forbidden_file in ("submit_response.json", "job_response.json", "response.json", "meta.json"):
        assert forbidden_file not in created
    raw_manifest = (tmp_path / "final_outputs.json").read_text(encoding="utf-8")
    assert "TOP_SECRET" not in raw_manifest
    assert "secret_debug" not in raw_manifest
    assert "https://" not in raw_manifest
    assert manifest["outputs"][0]["rendering_mode"] == "pixelated"


@pytest.mark.parametrize("command", ["poll", "wait"])
@pytest.mark.parametrize("case", ["complete", "partial", "missing", "blank", "stage-only"])
def test_reskin_tracks_delivered_actions_by_key(tmp_path, monkeypatch, capsys, command, case):
    import meowa

    ids = ["run_side", "01-spear-attack-spritesheet"]
    keys = [f"output_paths:{i}" for i in range(4)]
    outputs = [{"output_key": k, "media_type": "image", "url": f"https://media.meowa.ai/{i}.png"}
               for i, k in enumerate(keys)]
    rows = [{"output_key": keys[0]}, {"output_key": keys[2], "action_id": ids[1]},
            {"output_key": keys[1], "action_id": ids[0]}, {"output_key": keys[3], "action_id": "appearance_anchor"}]
    if case == "partial":
        del outputs[2], rows[1]
    elif case == "missing":
        del outputs[2]
    elif case == "blank":
        outputs[2]["url"] = ""
    job = {
        "job_id": "job_partial", "status": "success", "workflow_name": "pixel_character_reskin", "outputs": outputs,
        "result": {"metadata": {"anchor_output_key": keys[3], "partial_success": case in ("partial", "stage-only"),
                                "outputs": rows}},
    }
    if case != "missing":
        job["result"]["metadata"]["action_ids"] = ids
    monkeypatch.setattr(api_client.MeowaClient, "get_job", lambda *a, **kw: job)
    monkeypatch.setattr(api_client.MeowaClient, "wait_job", lambda *a, **kw: job)
    monkeypatch.setattr(api_client.MeowaClient, "resolve_media_url", lambda self, url: (url, None))
    monkeypatch.setattr(dl.requests, "get", lambda *a, **kw: _make_image_response(b"image"))
    args = [command, job["job_id"], "--output-dir", str(tmp_path), "--json"]
    for flags in (["--no-download"], []):
        incomplete = case != "complete"
        assert meowa.main(args + flags) == int(incomplete)
        report = json.loads(capsys.readouterr().out)
        assert report["status"] == "success" and report["partial_success"] is incomplete
        delivered = ids if case in ("complete", "stage-only") else ids[:1]
        assert report.get("missing_action_ids", []) == ids[len(delivered):]
        if flags:
            assert report["action_ids"] == delivered
        else:
            assert report == json.loads(next(tmp_path.rglob("final_outputs.json")).read_text("utf-8"))
            assert [o.get("action_id") for o in report["outputs"]] == [None, *delivered, None]


def test_partial_multi_output_failure_raises_without_writing_manifest(tmp_path, monkeypatch, capsys):
    import meowa

    cover_url = "https://media.meowa.ai/cover.png?Signature=SECRET_COVER"
    action1_url = "https://media.meowa.ai/action1.webp?Signature=SECRET_A1"
    action2_url = "https://media.meowa.ai/action2.webp?Signature=SECRET_A2"

    def fake_get(url, **_kwargs):
        if "cover.png" in url:
            return _make_image_response(b"cover-png")
        resp = _make_403_response(url)
        resp.status_code = 502
        return resp

    job_payload = {
        "job_id": "job_partial_actions",
        "status": "success",
        "workflow_name": "pixel_character_reskin",
        "outputs": [
            {"output_key": "output_paths:0", "role": "primary", "media_type": "image", "url": cover_url},
            {"output_key": "output_paths:1", "role": "alternate", "media_type": "image", "url": action1_url},
            {"output_key": "output_paths:2", "role": "alternate", "media_type": "image", "url": action2_url},
        ],
    }

    monkeypatch.setattr(dl.requests, "get", fake_get)
    with pytest.raises(RuntimeError, match="incomplete final media download") as exc_info:
        dl.save_v2_job_outputs(
            job_payload=job_payload,
            output_dir=tmp_path / "direct",
            resolve_media_url=None,
            refresh_job=None,
        )
    msg = str(exc_info.value)
    assert "saved 1/3" in msg
    assert "output_paths:1" in msg and "output_paths:2" in msg
    assert "SECRET_" not in msg
    assert not (tmp_path / "direct" / "final_outputs.json").exists()

    monkeypatch.setenv("MEOWA_API_KEY", "ma_live_test")
    monkeypatch.setattr(api_client.MeowaClient, "get_job", lambda self, jid: job_payload)
    monkeypatch.setattr(api_client.MeowaClient, "resolve_media_url", lambda self, u: (u, None))
    rc = meowa.main(["poll", "job_partial_actions", "--output-dir", str(tmp_path / "cli")])
    assert rc == 1
    err = capsys.readouterr().err
    assert "incomplete final media download" in err
    assert "SECRET_" not in err
    assert not list((tmp_path / "cli").rglob("final_outputs.json"))
