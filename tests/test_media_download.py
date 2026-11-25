"""Download recovery against a real HTTP server that truncates response bodies."""
import importlib.util
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def skill_runner():
    runner = Path(__file__).resolve().parents[1] / "skills/game-assets/meowart_api.py"
    spec = importlib.util.spec_from_file_location("meowa_download_test", runner)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("interruptions", [0, 1, 3])
def test_media_body_disconnect_retries_without_publishing_partial_file(
    skill_runner, tmp_path, monkeypatch, interruptions,
):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    calls = []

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
    original_get = skill_runner.requests.get
    monkeypatch.setattr(
        skill_runner.requests, "get",
        lambda url, **kwargs: original_get(
            f"http://127.0.0.1:{server.server_port}/final.png", **kwargs,
        ),
    )
    monkeypatch.setattr(skill_runner.time, "sleep", lambda seconds: None)
    target = tmp_path / "final.png"
    target.write_bytes(b"existing final")
    try:
        def download():
            return skill_runner._download_file(
                "https://media-cn.meowjito.com/public/final.png", target,
                timeout=45, verify=True, require_media=True,
            )

        if interruptions == 3:
            with pytest.raises(skill_runner.requests.exceptions.ChunkedEncodingError):
                download()
            assert target.read_bytes() == b"existing final"
        else:
            assert download() == "image/png"
            assert target.read_bytes() == b"final"
        assert len(calls) == min(interruptions + 1, 3)
        assert not list(tmp_path.glob("*.part"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_b01_download_failure_403_logs_sanitized_oss_diagnostics_without_secrets(
    skill_runner, tmp_path, monkeypatch, capsys,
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
            raise skill_runner.requests.HTTPError(
                f"403 Client Error: Forbidden for url: {signed_url}",
                response=self,
            )

        def close(self):
            pass

    monkeypatch.setattr(skill_runner.requests, "get", lambda *_args, **_kwargs: Fake403Response())

    downloads = skill_runner._download_named_urls(
        urls=[("result.url", signed_url)],
        output_dir=tmp_path,
        timeout=30,
        verify=True,
        headers=skill_runner._base_headers("ma_live_TOP_SECRET_API_KEY"),
    )

    assert downloads == []
    stderr = capsys.readouterr().err
    assert "[WARN] final media download failed:" in stderr
    assert "error_type=HTTPError" in stderr
    assert "status=403" in stderr
    assert "code=AccessDenied" in stderr
    assert "Request has expired." in stderr
    assert "x-oss-request-id=6744AABBCCDD1122" in stderr
    assert "attempts=1" in stderr
    assert "elapsed_ms=" in stderr
    assert "url=https://bucket.oss-cn-shanghai.aliyuncs.com/public/final/hero.png" in stderr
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
    skill_runner, tmp_path, monkeypatch, capsys,
):
    monkeypatch.setattr(skill_runner.time, "sleep", lambda _seconds: None)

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
            raise skill_runner.requests.HTTPError(
                f"503 Server Error for url: {gcs_url}",
                response=self,
            )

        def close(self):
            pass

    get_calls = 0

    def fake_get_503(*_args, **_kwargs):
        nonlocal get_calls
        get_calls += 1
        return Fake503Response()

    monkeypatch.setattr(skill_runner.requests, "get", fake_get_503)
    downloads = skill_runner._download_named_urls(
        urls=[("result.url", gcs_url)],
        output_dir=tmp_path,
        timeout=30,
        verify=True,
    )
    assert downloads == []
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
    assert "url=https://storage.googleapis.com/meowa-bucket/final/sprite.png" in err_503
    for forbidden in ("GCS_SECRET_HEX_999", "X-Goog-Signature", "INNER_SECRET", "?"):
        assert forbidden not in err_503

    timeout_url = (
        "https://media-cn.meowjito.com/public/final/slow.png"
        "?Signature=TIMEOUT_SECRET_SIG"
    )
    timeout_calls = 0

    def fake_get_timeout(*_args, **_kwargs):
        nonlocal timeout_calls
        timeout_calls += 1
        raise skill_runner.requests.ReadTimeout(
            f"Read timed out for {timeout_url} Bearer ma_live_LEAKED_TOKEN"
        )

    monkeypatch.setattr(skill_runner.requests, "get", fake_get_timeout)
    downloads = skill_runner._download_named_urls(
        urls=[("result.url", timeout_url)],
        output_dir=tmp_path,
        timeout=30,
        verify=True,
    )
    assert downloads == []
    assert timeout_calls == 3
    err_timeout = capsys.readouterr().err
    assert "error_type=ReadTimeout" in err_timeout
    assert "attempts=3" in err_timeout
    assert "elapsed_ms=" in err_timeout
    assert "url=https://media-cn.meowjito.com/public/final/slow.png" in err_timeout
    for forbidden in ("TIMEOUT_SECRET_SIG", "ma_live_LEAKED_TOKEN", "Signature=", "?"):
        assert forbidden not in err_timeout


def test_b02_expired_signed_url_403_refreshes_same_job_once_and_succeeds(
    skill_runner, tmp_path, monkeypatch, capsys,
):
    expired_url = (
        "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/hero.png"
        "?Expires=1700000001&Signature=EXPIRED_SIG_VALUE"
    )
    fresh_url = (
        "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/hero.png"
        "?Expires=1700009999&Signature=FRESH_SIG_VALUE"
    )
    poll_calls: list[dict[str, object]] = []
    get_requests: list[tuple[str, object]] = []

    def fail_resubmit(*_args, **_kwargs):
        pytest.fail("must not resubmit generation when refreshing expired signed URL")

    monkeypatch.setattr(skill_runner, "submit_general_image", fail_resubmit)
    monkeypatch.setattr(skill_runner.requests, "post", fail_resubmit)

    def fake_poll_job(**kwargs):
        poll_calls.append(kwargs)
        return {
            "status": "success",
            "job_id": "job-b02-1",
            "workflow_id": "gemini_image",
            "result": {
                "images": [{"url": fresh_url}],
                "generated_grid_path": "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/intermediate.png?Signature=NO",
            },
        }

    class FakeResponse:
        def __init__(self, status_code: int, content: bytes, content_type: str, extra_headers=None):
            self.status_code = status_code
            self.content = content
            self.headers = {
                "content-type": content_type,
                "content-length": str(len(content)),
                **(extra_headers or {}),
            }

        def raise_for_status(self):
            if self.status_code >= 400:
                raise skill_runner.requests.HTTPError(
                    f"{self.status_code} Client Error for url: {expired_url}",
                    response=self,
                )

        def iter_content(self, chunk_size=65536):
            yield self.content

        def close(self):
            pass

    def fake_get(url, **kwargs):
        get_requests.append((url, kwargs.get("headers")))
        assert kwargs.get("headers") is None, "must never send API credentials to external storage"
        if url == expired_url:
            return FakeResponse(
                403,
                b"<Error><Code>AccessDenied</Code><Message>Request has expired.</Message></Error>",
                "application/xml",
                {"x-oss-request-id": "REQ-EXPIRED-1"},
            )
        assert url == fresh_url
        return FakeResponse(200, b"\x89PNG\r\n\x1a\nfresh-image", "image/png")

    monkeypatch.setattr(skill_runner, "poll_job", fake_poll_job)
    monkeypatch.setattr(skill_runner.requests, "get", fake_get)

    output_dir, downloads = skill_runner._save_run_outputs(
        output_root=str(tmp_path),
        slug_seed="hero",
        submit_payload={"job_id": "job-b02-1"},
        final_payload={
            "status": "success",
            "job_id": "job-b02-1",
            "result": {"images": [{"url": expired_url}]},
        },
        timeout=30,
        verify=True,
        api_key="ma_live_SECRET_KEY",
        workflow_id="gemini_image",
    )

    assert len(poll_calls) == 1
    assert poll_calls[0]["api_job_id"] == "job-b02-1"
    assert [url for url, _hdrs in get_requests] == [expired_url, fresh_url]
    media_items = [item for item in downloads if item.get("type") == "media"]
    assert len(media_items) == 1
    saved_path = Path(media_items[0]["path"])
    assert saved_path.read_bytes() == b"\x89PNG\r\n\x1a\nfresh-image"
    manifest_text = (output_dir / "final_outputs.json").read_text(encoding="utf-8")
    assert "Signature=" not in manifest_text
    assert "intermediate.png" not in manifest_text
    stderr = capsys.readouterr().err
    assert "HTTP 403" in stderr
    assert "x-oss-request-id=REQ-EXPIRED-1" in stderr
    for forbidden in ("EXPIRED_SIG_VALUE", "FRESH_SIG_VALUE", "ma_live_SECRET_KEY"):
        assert forbidden not in stderr


def test_b02_repeated_403_stops_at_max_refresh_limit(
    skill_runner, tmp_path, monkeypatch, capsys,
):
    poll_count = 0
    get_urls: list[str] = []

    def fake_poll_job(**kwargs):
        nonlocal poll_count
        poll_count += 1
        return {
            "status": "success",
            "job_id": kwargs["api_job_id"],
            "result": {
                "images": [
                    {
                        "url": (
                            f"https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/hero.png"
                            f"?Signature=STILL_EXPIRED_{poll_count}"
                        )
                    }
                ]
            },
        }

    class Always403Response:
        status_code = 403
        headers = {"Content-Type": "application/xml", "x-oss-request-id": "REQ-LOOP"}
        content = b"<Error><Code>AccessDenied</Code><Message>Expired</Message></Error>"

        def raise_for_status(self):
            raise skill_runner.requests.HTTPError("403 Forbidden", response=self)

        def close(self):
            pass

    def fake_get(url, **_kwargs):
        get_urls.append(url)
        return Always403Response()

    monkeypatch.setattr(skill_runner, "poll_job", fake_poll_job)
    monkeypatch.setattr(skill_runner.requests, "get", fake_get)

    with pytest.raises(RuntimeError, match="no final media could be downloaded"):
        skill_runner._save_run_outputs(
            output_root=str(tmp_path),
            slug_seed="hero-fail",
            submit_payload={"job_id": "job-b02-loop"},
            final_payload={
                "status": "success",
                "job_id": "job-b02-loop",
                "result": {
                    "images": [
                        {
                            "url": (
                                "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/hero.png"
                                "?Signature=STILL_EXPIRED_0"
                            )
                        }
                    ]
                },
            },
            timeout=30,
            verify=True,
            api_key="ma_live_SECRET_KEY",
            workflow_id="gemini_image",
        )

    assert poll_count == skill_runner._MAX_SIGNED_URL_REFRESH_ATTEMPTS
    assert len(get_urls) == 1 + skill_runner._MAX_SIGNED_URL_REFRESH_ATTEMPTS
    stderr = capsys.readouterr().err
    assert f"attempts={1 + skill_runner._MAX_SIGNED_URL_REFRESH_ATTEMPTS}" in stderr
    assert f"refreshes={skill_runner._MAX_SIGNED_URL_REFRESH_ATTEMPTS}" in stderr
    assert "STILL_EXPIRED_" not in stderr


def test_b02_refresh_rejects_non_allowlist_or_non_https_urls(
    skill_runner, tmp_path, monkeypatch, capsys,
):
    expired_url = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/tile.png?Signature=OLD"
    requested_urls: list[str] = []

    class Fake403Response:
        status_code = 403
        headers = {"Content-Type": "application/xml"}
        content = b"<Error><Code>AccessDenied</Code><Message>Expired</Message></Error>"

        def raise_for_status(self):
            raise skill_runner.requests.HTTPError("403 Forbidden", response=self)

        def close(self):
            pass

    def fake_get(url, **_kwargs):
        requested_urls.append(url)
        return Fake403Response()

    def fake_poll_job(**_kwargs):
        return {
            "status": "success",
            "job_id": "job-b02-policy",
            "workflow_id": "pixel_isometric_gen",
            "result": {
                # Non-HTTPS in allowlisted field -> must be rejected
                "final_tile_paths": ["http://bucket.oss-cn-shanghai.aliyuncs.com/jobs/tile.png"],
                # HTTPS in blocked intermediate / metadata fields -> must be rejected
                "generated_grid_path": "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/grid.png?Signature=FRESH",
                "metadata": {
                    "final_tile_paths": ["https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/meta.png?Signature=FRESH"],
                },
            },
        }

    monkeypatch.setattr(skill_runner, "poll_job", fake_poll_job)
    monkeypatch.setattr(skill_runner.requests, "get", fake_get)

    with pytest.raises(RuntimeError, match="no final media could be downloaded"):
        skill_runner._save_run_outputs(
            output_root=str(tmp_path),
            slug_seed="iso-tile",
            submit_payload={"job_id": "job-b02-policy"},
            final_payload={
                "status": "success",
                "job_id": "job-b02-policy",
                "workflow_id": "pixel_isometric_gen",
                "result": {"final_tile_paths": [expired_url]},
            },
            timeout=30,
            verify=True,
            api_key="ma_live_SECRET_KEY",
            workflow_id="pixel_isometric_gen",
        )

    assert requested_urls == [expired_url]
    stderr = capsys.readouterr().err
    assert "refresh_result=no_allowed_url" in stderr
    assert not list((tmp_path / "iso-tile").glob("*.png"))


def test_b02_refresh_reuses_refreshed_urls_for_multi_output_and_custom_workflow(
    skill_runner, tmp_path, monkeypatch,
):
    expired_0 = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/tile_0.png?Signature=OLD0"
    expired_1 = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/tile_1.png?Signature=OLD1"
    fresh_0 = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/tile_0.png?Signature=NEW0"
    fresh_1 = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/tile_1.png?Signature=NEW1"
    poll_count = 0
    requested_urls: list[str] = []

    class FakeResponse:
        def __init__(self, status_code: int, body: bytes, content_type: str):
            self.status_code = status_code
            self.content = body
            self.headers = {"content-type": content_type, "content-length": str(len(body))}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise skill_runner.requests.HTTPError(f"{self.status_code} error", response=self)

        def iter_content(self, chunk_size=65536):
            yield self.content

        def close(self):
            pass

    def fake_poll_job(**kwargs):
        nonlocal poll_count
        poll_count += 1
        return {
            "status": "success",
            "job_id": kwargs["api_job_id"],
            "result": {
                "final_outputs": [
                    {"output_key": "output_paths:0", "url": fresh_0},
                    {"output_key": "output_paths:1", "url": fresh_1},
                ],
                "generated_grid_path": "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/secret_grid.png",
            },
        }

    def fake_get(url, **kwargs):
        requested_urls.append(url)
        assert kwargs.get("headers") is None
        if url in {expired_0, expired_1}:
            return FakeResponse(403, b"<Error><Code>AccessDenied</Code></Error>", "application/xml")
        return FakeResponse(200, f"bytes:{url.split('?')[0]}".encode("utf-8"), "image/png")

    monkeypatch.setattr(skill_runner, "poll_job", fake_poll_job)
    monkeypatch.setattr(skill_runner.requests, "get", fake_get)

    _output_dir, downloads = skill_runner._save_custom_workflow_outputs(
        output_root=str(tmp_path),
        workflow_id="custom_pack",
        final_payload={
            "status": "success",
            "job_id": "job-custom-b02",
            "result": {
                "final_outputs": [
                    {"output_key": "output_paths:0", "url": expired_0},
                    {"output_key": "output_paths:1", "url": expired_1},
                ],
            },
        },
        api_key="ma_live_SECRET_KEY",
        timeout=30,
        verify=True,
        no_download=False,
    )

    assert poll_count == 1
    assert requested_urls == [expired_0, fresh_0, fresh_1]
    media_items = [item for item in downloads if item.get("type") == "media"]
    assert len(media_items) == 2


@pytest.mark.parametrize("mode", ["chunked", "no_length", "invalid_length"])
def test_b03_missing_content_length_image_stream_not_killed_by_small_image_deadline(
    skill_runner, tmp_path, monkeypatch, mode,
):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    import time

    chunks = [b"\x89PNG\r\n\x1a\n" + bytes([i]) * 64 for i in range(4)]
    expected_bytes = b"".join(chunks)

    class StreamHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1" if mode == "chunked" else "HTTP/1.0"

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            if mode == "chunked":
                self.send_header("Transfer-Encoding", "chunked")
            elif mode == "invalid_length":
                self.send_header("Content-Length", "not-a-number")
            self.end_headers()
            for chunk in chunks:
                time.sleep(0.11)
                if mode == "chunked":
                    self.wfile.write(f"{len(chunk):x}\r\n".encode("ascii") + chunk + b"\r\n")
                else:
                    self.wfile.write(chunk)
                self.wfile.flush()
            if mode == "chunked":
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
            self.close_connection = True

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), StreamHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    original_get = skill_runner.requests.get
    monkeypatch.setattr(
        skill_runner.requests,
        "get",
        lambda _url, **kwargs: original_get(
            f"http://127.0.0.1:{server.server_port}/stream.png", **kwargs,
        ),
    )
    target = tmp_path / f"stream_{mode}.png"
    try:
        # Total stream duration (~0.44s) intentionally exceeds small_image_deadline (0.25s),
        # while per-chunk interval (0.11s) is well below the 15s socket read timeout.
        mime_type = skill_runner._download_file(
            "https://media-cn.meowjito.com/public/stream.png",
            target,
            timeout=0.25,
            verify=True,
            require_media=True,
        )
        assert mime_type == "image/png"
        assert target.read_bytes() == expected_bytes
        assert not list(tmp_path.glob("*.part"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_b03_explicit_small_image_retains_absolute_deadline_protection(
    skill_runner, tmp_path, monkeypatch,
):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    import time

    chunks = [b"\x89PNG\r\n\x1a\n" + bytes([i]) * 64 for i in range(5)]
    total_len = sum(len(chunk) for chunk in chunks)

    class SlowSmallImageHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(total_len))
            self.end_headers()
            try:
                for chunk in chunks:
                    time.sleep(0.12)
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except OSError:
                pass
            self.close_connection = True

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), SlowSmallImageHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    original_get = skill_runner.requests.get
    monkeypatch.setattr(
        skill_runner.requests,
        "get",
        lambda _url, **kwargs: original_get(
            f"http://127.0.0.1:{server.server_port}/small.png", **kwargs,
        ),
    )
    target = tmp_path / "small.png"
    try:
        with pytest.raises((
            skill_runner.requests.Timeout,
            skill_runner.requests.ConnectionError,
            skill_runner.requests.exceptions.ChunkedEncodingError,
        )):
            skill_runner._download_file(
                "https://media-cn.meowjito.com/public/small.png",
                target,
                timeout=0.25,
                verify=True,
                require_media=True,
            )
        assert not target.exists()
        assert not list(tmp_path.glob("*.part"))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.mark.parametrize(
    ("api_key", "expected_auth_header"),
    [
        ("x-dev-key:DEV_SECRET_KEY_P1_1", "X-Dev-Key"),
        ("ma_live_BEARER_SECRET_P1_1", "Authorization"),
    ],
)
def test_p1_1_download_redirect_strips_auth_headers_for_external_storage(
    skill_runner, tmp_path, monkeypatch, api_key, expected_auth_header,
):
    api_url = "https://api.meowa.ai/api/pixel-gen/jobs/job-redir/download"
    same_host_relative = "/api/pixel-gen/jobs/job-redir/signed-redirect"
    same_host_url = "https://api.meowa.ai/api/pixel-gen/jobs/job-redir/signed-redirect"
    storage_url = (
        "https://bucket.oss-cn-shanghai.aliyuncs.com/public/final/sprite.png"
        "?OSSAccessKeyId=LTAI5tSECRET&Signature=SIGNED_SIG_123"
    )
    recorded_calls: list[tuple[str, dict[str, object]]] = []
    closed_responses: list[str] = []

    class RedirectResponse:
        def __init__(self, location: str, label: str, status_code: int = 302):
            self.status_code = status_code
            self.headers = {"Location": location}
            self._label = label

        def raise_for_status(self):
            pass

        def close(self):
            closed_responses.append(self._label)

    class MediaResponse:
        status_code = 200
        content = b"\x89PNG\r\n\x1a\nredirected-image"
        headers = {
            "content-type": "image/png",
            "content-length": str(len(content)),
        }

        def raise_for_status(self):
            pass

        def iter_content(self, chunk_size=65536):
            yield self.content

        def close(self):
            closed_responses.append("media")

    def fake_get(url, **kwargs):
        recorded_calls.append((url, dict(kwargs)))
        assert kwargs.get("allow_redirects") is False
        if url == api_url:
            return RedirectResponse(same_host_relative, "same-host-redirect", status_code=307)
        if url == same_host_url:
            return RedirectResponse(storage_url, "external-redirect", status_code=302)
        assert url == storage_url
        return MediaResponse()

    monkeypatch.setattr(skill_runner.requests, "get", fake_get)
    target = tmp_path / "sprite.png"
    mime_type = skill_runner._download_file(
        api_url,
        target,
        timeout=30,
        verify=True,
        headers=skill_runner._base_headers(api_key),
        require_media=True,
    )

    assert mime_type == "image/png"
    assert target.read_bytes() == b"\x89PNG\r\n\x1a\nredirected-image"
    assert [url for url, _kwargs in recorded_calls] == [api_url, same_host_url, storage_url]
    assert closed_responses == ["same-host-redirect", "external-redirect", "media"]

    assert expected_auth_header in (recorded_calls[0][1].get("headers") or {})
    assert expected_auth_header in (recorded_calls[1][1].get("headers") or {})

    storage_headers = recorded_calls[2][1].get("headers")
    assert storage_headers is None
    lowered_keys = {str(k).lower() for k in (storage_headers or {})}
    assert "x-dev-key" not in lowered_keys
    assert "authorization" not in lowered_keys


def test_p1_1_download_redirect_rejects_http_downgrade(
    skill_runner, tmp_path, monkeypatch,
):
    api_url = "https://api.meowa.ai/api/pixel-gen/jobs/job-downgrade/download"
    downgraded_url = "http://bucket.oss-cn-shanghai.aliyuncs.com/public/final/sprite.png?Signature=SECRET"
    calls: list[str] = []
    closed = False

    class DowngradeRedirectResponse:
        status_code = 302
        headers = {"Location": downgraded_url}

        def close(self):
            nonlocal closed
            closed = True

    def fake_get(url, **kwargs):
        calls.append(url)
        assert kwargs.get("allow_redirects") is False
        return DowngradeRedirectResponse()

    monkeypatch.setattr(skill_runner.requests, "get", fake_get)
    target = tmp_path / "downgraded.png"
    with pytest.raises(ValueError, match="refusing non-HTTPS redirect"):
        skill_runner._download_file(
            api_url,
            target,
            timeout=30,
            verify=True,
            headers=skill_runner._base_headers("x-dev-key:DEV_SECRET"),
            require_media=True,
        )

    assert calls == [api_url]
    assert closed is True
    assert not target.exists()


def test_p1_1_download_redirect_rejects_more_than_three_hops_with_sanitized_diagnostics(
    skill_runner, tmp_path, monkeypatch,
):
    calls: list[str] = []

    class LoopRedirectResponse:
        def __init__(self, next_url: str):
            self.status_code = 302
            self.headers = {"Location": next_url}

        def close(self):
            pass

    class FinalMediaResponse:
        status_code = 200
        content = b"\x89PNG\r\n\x1a\nthree-hops-ok"
        headers = {"content-type": "image/png", "content-length": str(len(content))}

        def raise_for_status(self):
            pass

        def iter_content(self, chunk_size=65536):
            yield self.content

        def close(self):
            pass

    # Exactly 3 redirects (4 total requests) must succeed.
    three_hop_calls: list[str] = []

    def fake_get_three_hops(url, **kwargs):
        three_hop_calls.append(url)
        assert kwargs.get("allow_redirects") is False
        hop = len(three_hop_calls)
        if hop <= skill_runner._MAX_DOWNLOAD_REDIRECTS:
            return LoopRedirectResponse(
                f"https://bucket.oss-cn-shanghai.aliyuncs.com/hop/{hop}.png?Signature=SECRET_{hop}"
            )
        return FinalMediaResponse()

    monkeypatch.setattr(skill_runner.requests, "get", fake_get_three_hops)
    ok_target = tmp_path / "three_hops.png"
    assert skill_runner._download_file(
        "https://api.meowa.ai/api/pixel-gen/jobs/job-3hop/download",
        ok_target,
        timeout=30,
        verify=True,
        headers=skill_runner._base_headers("x-dev-key:DEV_SECRET"),
        require_media=True,
    ) == "image/png"
    assert len(three_hop_calls) == 1 + skill_runner._MAX_DOWNLOAD_REDIRECTS
    assert ok_target.read_bytes() == b"\x89PNG\r\n\x1a\nthree-hops-ok"

    # More than 3 redirects (loop) must raise TooManyRedirects with sanitized diagnostics.
    def fake_get_loop(url, **kwargs):
        calls.append(url)
        assert kwargs.get("allow_redirects") is False
        hop = len(calls)
        return LoopRedirectResponse(
            f"https://bucket.oss-cn-shanghai.aliyuncs.com/hop/{hop}.png?Signature=SECRET_HOP_{hop}"
        )

    monkeypatch.setattr(skill_runner.requests, "get", fake_get_loop)
    target = tmp_path / "loop.png"
    with pytest.raises(skill_runner.requests.TooManyRedirects) as exc_info:
        skill_runner._download_file(
            "https://api.meowa.ai/api/pixel-gen/jobs/job-loop/download",
            target,
            timeout=30,
            verify=True,
            headers=skill_runner._base_headers("x-dev-key:DEV_SECRET"),
            require_media=True,
        )

    assert len(calls) == 1 + skill_runner._MAX_DOWNLOAD_REDIRECTS
    assert not target.exists()
    diag_text = skill_runner._format_download_failure_diagnostics(exc_info.value)
    assert "error_type=TooManyRedirects" in diag_text
    assert "attempts=1" in diag_text
    assert "SECRET_HOP_" not in diag_text
    assert "Signature=" not in diag_text
    assert "?" not in diag_text


def test_p1_2_custom_api_base_is_used_for_403_refresh_and_forwarded_by_all_callers(
    skill_runner, tmp_path, monkeypatch,
):
    import ast

    runner_path = Path(__file__).resolve().parents[1] / "skills/game-assets/meowart_api.py"
    tree = ast.parse(runner_path.read_text(encoding="utf-8"))
    missing_api_base = []
    save_calls = 0
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"_save_run_outputs", "_save_custom_workflow_outputs"}
        ):
            save_calls += 1
            kw_names = {kw.arg for kw in node.keywords if kw.arg is not None}
            if "api_base" not in kw_names:
                missing_api_base.append((node.lineno, node.func.id))
    assert save_calls >= 30
    assert missing_api_base == []

    custom_api_base = "https://api.meowa.ai/custom-staging"
    expired_url = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/custom_base.png?Signature=EXPIRED"
    fresh_url = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/custom_base.png?Signature=FRESH"
    poll_bases: list[str] = []

    class FakeResponse:
        def __init__(self, status_code: int, content: bytes, content_type: str):
            self.status_code = status_code
            self.content = content
            self.headers = {"content-type": content_type, "content-length": str(len(content))}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise skill_runner.requests.HTTPError(f"{self.status_code} error", response=self)

        def iter_content(self, chunk_size=65536):
            yield self.content

        def close(self):
            pass

    def fake_get(url, **_kwargs):
        if url == expired_url:
            return FakeResponse(403, b"<Error><Code>AccessDenied</Code></Error>", "application/xml")
        assert url == fresh_url
        return FakeResponse(200, b"\x89PNG\r\n\x1a\ncustom-base-ok", "image/png")

    def fake_poll_job(**kwargs):
        poll_bases.append(kwargs["api_base"])
        return {
            "status": "success",
            "job_id": kwargs["api_job_id"],
            "workflow_id": "gemini_image",
            "result": {"images": [{"url": fresh_url}]},
        }

    monkeypatch.setattr(skill_runner.requests, "get", fake_get)
    monkeypatch.setattr(skill_runner, "poll_job", fake_poll_job)
    monkeypatch.setattr(skill_runner, "_resolve_auth_token", lambda: "ma_live_SECRET_KEY")
    monkeypatch.setattr(
        skill_runner,
        "wait_submitted_workflow_job",
        lambda **_kwargs: {
            "status": "success",
            "job_id": "job-custom-base",
            "workflow_id": "gemini_image",
            "result": {"images": [{"url": expired_url}]},
        },
    )

    out_dir = tmp_path / "run-out"
    args = skill_runner.build_parser().parse_args(
        ["general-image-poll", "--api-job-id", "job-custom-base", "--output-dir", str(out_dir)]
    )
    args.api_base = custom_api_base
    monkeypatch.setattr(skill_runner, "parse_args", lambda: args)

    assert skill_runner.main() == 0
    assert poll_bases == [custom_api_base]

    # Also verify custom-workflow-poll forwards custom api_base on 403 refresh
    custom_poll_bases: list[str] = []

    def fake_custom_poll_job(**kwargs):
        custom_poll_bases.append(kwargs["api_base"])
        return {
            "status": "success",
            "job_id": kwargs["api_job_id"],
            "result": {"final_outputs": [{"output_key": "output_paths:0", "url": fresh_url}]},
        }

    monkeypatch.setattr(skill_runner, "poll_job", fake_custom_poll_job)
    monkeypatch.setattr(
        skill_runner,
        "wait_submitted_workflow_job",
        lambda **_kwargs: {
            "status": "success",
            "job_id": "job-custom-wf",
            "result": {"final_outputs": [{"output_key": "output_paths:0", "url": expired_url}]},
        },
    )
    custom_out_dir = tmp_path / "custom-out"
    custom_args = skill_runner.build_parser().parse_args(
        [
            "custom-workflow-poll",
            "--workflow-id",
            "custom_pack",
            "--api-job-id",
            "job-custom-wf",
            "--output-dir",
            str(custom_out_dir),
        ]
    )
    custom_args.api_base = custom_api_base
    monkeypatch.setattr(skill_runner, "parse_args", lambda: custom_args)

    assert skill_runner.main() == 0
    assert custom_poll_bases == [custom_api_base]


def test_p1_2_duplicate_output_key_refresh_preserves_all_urls_without_overwrite(
    skill_runner, tmp_path, monkeypatch,
):
    expired_a = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/first.png?Signature=OLD_A"
    expired_b = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/second.png?Signature=OLD_B"
    fresh_a = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/first.png?Signature=NEW_A"
    fresh_b = "https://bucket.oss-cn-shanghai.aliyuncs.com/jobs/second.png?Signature=NEW_B"
    poll_count = 0
    requested_urls: list[str] = []

    class FakeResponse:
        def __init__(self, status_code: int, body: bytes, content_type: str):
            self.status_code = status_code
            self.content = body
            self.headers = {"content-type": content_type, "content-length": str(len(body))}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise skill_runner.requests.HTTPError(f"{self.status_code} error", response=self)

        def iter_content(self, chunk_size=65536):
            yield self.content

        def close(self):
            pass

    def fake_poll_job(**kwargs):
        nonlocal poll_count
        poll_count += 1
        return {
            "status": "success",
            "job_id": kwargs["api_job_id"],
            "result": {
                "final_outputs": [
                    {"output_key": "output_paths", "url": fresh_a},
                    {"output_key": "output_paths", "url": fresh_b},
                ],
            },
        }

    def fake_get(url, **_kwargs):
        requested_urls.append(url)
        if url in {expired_a, expired_b}:
            return FakeResponse(403, b"<Error><Code>AccessDenied</Code></Error>", "application/xml")
        if url == fresh_a:
            return FakeResponse(200, b"\x89PNG\r\n\x1a\npayload-first", "image/png")
        assert url == fresh_b
        return FakeResponse(200, b"\x89PNG\r\n\x1a\npayload-second", "image/png")

    monkeypatch.setattr(skill_runner, "poll_job", fake_poll_job)
    monkeypatch.setattr(skill_runner.requests, "get", fake_get)

    _output_dir, downloads = skill_runner._save_custom_workflow_outputs(
        output_root=str(tmp_path),
        workflow_id="dup_key_pack",
        final_payload={
            "status": "success",
            "job_id": "job-dup-key",
            "result": {
                "final_outputs": [
                    {"output_key": "output_paths", "url": expired_a},
                    {"output_key": "output_paths", "url": expired_b},
                ],
            },
        },
        api_key="ma_live_SECRET_KEY",
        timeout=30,
        verify=True,
        no_download=False,
    )

    assert poll_count == 1
    assert requested_urls == [expired_a, fresh_a, fresh_b]
    media_items = [item for item in downloads if item.get("type") == "media"]
    assert len(media_items) == 2
    saved_bytes = [Path(item["path"]).read_bytes() for item in media_items]
    assert saved_bytes == [b"\x89PNG\r\n\x1a\npayload-first", b"\x89PNG\r\n\x1a\npayload-second"]


def test_p1_2_error_logs_redact_container_and_host_internal_paths(
    skill_runner, tmp_path, monkeypatch, capsys,
):
    monkeypatch.setattr(skill_runner.time, "sleep", lambda _seconds: None)
    media_url = "https://bucket.oss-cn-shanghai.aliyuncs.com/public/final/sprite.png?Signature=SECRET"

    def fake_get(*_args, **_kwargs):
        raise skill_runner.requests.ConnectionError(
            "failed reading /task/work/secret.png and /Users/foo/bar.png "
            "plus /opt/meowa/internal.key and /srv/runs/raw.png"
        )

    monkeypatch.setattr(skill_runner.requests, "get", fake_get)
    downloads = skill_runner._download_named_urls(
        urls=[("result.url", media_url)],
        output_dir=tmp_path,
        timeout=30,
        verify=True,
    )

    assert downloads == []
    stderr = capsys.readouterr().err
    assert "<omitted-internal-path>" in stderr
    for leaked_path in (
        "/task/work/secret.png",
        "/Users/foo/bar.png",
        "/opt/meowa/internal.key",
        "/srv/runs/raw.png",
        "Signature=SECRET",
    ):
        assert leaked_path not in stderr

