"""Hardened V2 final-output downloader, signed media access, and ZIP validation.

Enforces ``standards/development_safety.md`` §2 & §3b:
- Strict final-output allowlist: downloads ONLY from V2 ``outputs[]`` entries.
- HTTPS-only downloads & redirects restricted to the API and authorized storage origins;
  cross-origin (scheme + host + effective port) redirects strip auth headers.
- Content-Type verified BEFORE writing bytes (``image/*``, ``audio/*``, ``video/*``,
  or explicitly validated ``application/zip`` for declared archive deliverables).
- Exclusive ``O_EXCL`` sibling temporary staging with ``os.replace`` and guaranteed cleanup.
- Small-image absolute deadline (<= 1 MiB explicit Content-Length) with socket shutdown,
  plus a bounded overall transfer deadline for chunked/unknown-length streams.
- 403 signed-URL refresh by re-polling the same job (verified job_id + terminal success,
  strict ``(output_key, occurrence_index)`` matching, refreshed metadata re-bound).
- Sanitized diagnostics (origin-only URLs; never leaks keys, signatures, query params, or paths).
- Sanitized ``final_outputs.json`` manifest only (never raw job/provider responses).
"""
from __future__ import annotations

from collections import Counter
import filecmp
import hashlib
import io
import ipaddress
import json
import math
import mimetypes
import os
from pathlib import Path, PurePosixPath
import random
import re
import socket
import stat
import sys
import tempfile
import threading
import time
from typing import Any, Callable
from urllib.parse import urljoin, urlparse, urlsplit
import uuid
import zipfile

import requests
try:
    from urllib3.util import parse_url as _urllib3_parse_url
except Exception:  # pragma: no cover - urllib3 is bundled with requests
    _urllib3_parse_url = None

_ORIG_REQUESTS_GET = requests.get


_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_PRIMARY_PRODUCTION_API_ORIGIN: tuple[str, str, int] = ("https", "api.meowa.ai", 443)
_DOMESTIC_PRODUCTION_API_ORIGIN: tuple[str, str, int] = ("https", "api-cn.meowa.ai", 443)
_TRUSTED_PRODUCTION_API_ORIGINS: frozenset[tuple[str, str, int]] = frozenset(
    {_PRIMARY_PRODUCTION_API_ORIGIN, _DOMESTIC_PRODUCTION_API_ORIGIN}
)


def _trusted_api_origins_for(api_origin: tuple[str, str, int]) -> frozenset[tuple[str, str, int]]:
    if api_origin in _TRUSTED_PRODUCTION_API_ORIGINS:
        return _TRUSTED_PRODUCTION_API_ORIGINS
    return frozenset({api_origin})


class NoDrainRedirectSession(requests.Session):
    """requests.Session subclass that never drains redirect bodies when allow_redirects=False.

    Standard ``requests.Session.send(..., allow_redirects=False)`` still enters
    ``resolve_redirects(..., yield_requests=True)``, which reads ``resp.content``
    before returning to the caller. Returning ``None`` from ``get_redirect_target``
    prevents draining unbounded redirect bodies while preserving full Session/Adapter hooks.
    """

    def __init__(self, *, loopback: bool = False) -> None:
        super().__init__()
        if loopback:
            self.trust_env = False

    def get_redirect_target(self, resp: Any) -> str | None:
        return None

    def send_prepared(
        self,
        prepared_req: requests.PreparedRequest,
        *,
        timeout: Any,
        verify: bool | str = True,
        stream: bool = True,
    ) -> requests.Response:
        settings = self.merge_environment_settings(
            prepared_req.url,
            {},
            stream,
            verify,
            None,
        )
        return self.send(
            prepared_req,
            timeout=timeout,
            allow_redirects=False,
            **settings,
        )

_DOWNLOAD_ERROR_BODY_LIMIT = 4096
_DOWNLOAD_DIAG_SUMMARY_LIMIT = 240
_MAX_SIGNED_URL_REFRESH_ATTEMPTS = 2
_MAX_DOWNLOAD_REDIRECTS = 3
_IMAGE_DOWNLOAD_BODY_DEADLINE_SECONDS = 45.0
_MAX_TOTAL_TRANSFER_DEADLINE_SECONDS = 300.0
_DOWNLOAD_REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})
_DOWNLOAD_REQUEST_ID_HEADERS = (
    "x-oss-request-id",
    "x-guploader-uploadid",
    "x-request-id",
)
_ALLOWED_MEDIA_MIME_PREFIXES = ("image/", "audio/", "video/")
_SUCCESS_STATUSES = frozenset({"success", "succeeded", "completed"})
_ALLOWED_OUTPUT_ROLES = frozenset({"primary", "alternate", "package"})
_BLOCKED_OUTPUT_KEY_TOKENS = frozenset(
    {
        "debug",
        "intermediate",
        "internal",
        "tmp",
        "temp",
        "staging",
        "checkpoint",
        "trace",
        "draft",
        "grid",
        "template",
    }
)
_SHA256_HEX_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
_SAFE_BBOX_DICT_KEYS = frozenset(
    {
        "x",
        "y",
        "w",
        "h",
        "width",
        "height",
        "x1",
        "y1",
        "x2",
        "y2",
        "left",
        "top",
        "right",
        "bottom",
    }
)
_SAFE_RECEIPT_ID_KEYS = ("project_id", "thread_id", "accepted_message_id", "run_id")
_SAFE_RECEIPT_RELATIVE_URL_KEYS = ("stream_url", "events_url")
_MAX_STRUCTURED_ARRAY_ITEMS = 100_000
_MAX_STRUCTURED_DICT_KEYS = 100_000

_XML_ERROR_CODE_PATTERN = re.compile(r"<Code>\s*([^<]{1,120})\s*</Code>", re.IGNORECASE)
_XML_ERROR_MESSAGE_PATTERN = re.compile(r"<Message>\s*([^<]{1,500})\s*</Message>", re.IGNORECASE)
_XML_REQUEST_ID_PATTERN = re.compile(r"<RequestId>\s*([^<]{1,128})\s*</RequestId>", re.IGNORECASE)
_SENSITIVE_KEY_ALT = (
    r"x-goog-signature|x-amz-signature|x-goog-credential|x-amz-credential|"
    r"x-oss-security-token|x-amz-security-token|ossaccesskeyid|accesskeyid|"
    r"security[_-]?token|signature|expires|"
    r"[a-z0-9_-]*(?:api[_-]?key|dev[_-]?key|secret|token|password|passwd|credential)|"
    r"authorization|"
    r"set[_-]?cookie|cookie|signed[_-]?url|presigned[_-]?url"
)
_QUOTED_OR_BARE_KEY = (
    r'(?:"(?:' + _SENSITIVE_KEY_ALT + r')"'
    r"|\'(?:" + _SENSITIVE_KEY_ALT + r")\'"
    r"|(?<![A-Za-z0-9_-])(?:" + _SENSITIVE_KEY_ALT + r"))"
)
_SENSITIVE_DIAG_DQUOTED_PATTERN = re.compile(
    r'(?i)(' + _QUOTED_OR_BARE_KEY + r'\s*[=:]\s*")((?:\\.|[^"\\])*)(")'
)
_SENSITIVE_DIAG_SQUOTED_PATTERN = re.compile(
    r"(?i)(" + _QUOTED_OR_BARE_KEY + r"\s*[=:]\s*')((?:\\.|[^'\\])*)(')"
)
_SENSITIVE_DIAG_ESCAPED_DQUOTED_PATTERN = re.compile(
    r'(?i)(\\"(?:' + _SENSITIVE_KEY_ALT + r')\\"\s*[=:]\s*\\")((?:[^"\\]|\\(?!"))*)(\\")'
)
_SENSITIVE_DIAG_PARAM_PATTERN = re.compile(
    r"(?i)(" + _QUOTED_OR_BARE_KEY + r")(\s*[=:]\s*)([^\s&;,'\"<>}\]]+)"
)
_SENSITIVE_DIAG_AUTH_PATTERN = re.compile(
    r"(?i)\b((?:bearer|basic)\s+|x[_-]?dev[_-]?key\s*[:=]\s*)[A-Za-z0-9._\-+/=]+"
)
_SENSITIVE_DIAG_TOKEN_PATTERN = re.compile(r"\b(?:ma_live|mjob)_[A-Za-z0-9_\-]+\b")
_SENSITIVE_STRUCTURED_KEY_EXACT = frozenset(
    {
        "apikey",
        "devkey",
        "xdevkey",
        "xapikey",
        "authorization",
        "authtoken",
        "accesstoken",
        "refreshtoken",
        "token",
        "secret",
        "password",
        "passwd",
        "cookie",
        "setcookie",
        "signedurl",
        "presignedurl",
        "securitytoken",
        "xosssecuritytoken",
        "xamzsecuritytoken",
        "xgoogsignature",
        "xamzsignature",
        "xgoogcredential",
        "xamzcredential",
        "ossaccesskeyid",
        "accesskeyid",
        "credential",
        "credentials",
        "signature",
        "privatekey",
        "clientsecret",
    }
)
_SENSITIVE_STRUCTURED_KEY_TOKENS = frozenset(
    {
        "apikey",
        "secret",
        "password",
        "passwd",
        "token",
        "authorization",
        "cookie",
        "credential",
        "credentials",
    }
)
_SENSITIVE_STRUCTURED_KEY_PAIRS = frozenset(
    {
        "apikey",
        "devkey",
        "signedurl",
        "presignedurl",
        "privatekey",
        "accesskey",
        "setcookie",
    }
)
_EMBEDDED_HTTP_URL_PATTERN = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_EMBEDDED_INTERNAL_PATH_PATTERN = re.compile(
    r"(?:/(?:app|tmp|home|var|task|Users|opt|srv)/[^\s\"'<>]+|[A-Za-z]:\\[^\s\"'<>]+)"
)

_MAX_CONTROLLED_ZIP_ENTRIES = 2000
_MAX_CONTROLLED_ZIP_UNCOMPRESSED_BYTES = 256 * 1024 * 1024
_SPINE_SKELETON_SUFFIXES = (".json", ".skel")
_SPINE_ATLAS_SUFFIXES = (".atlas", ".atlas.txt")

_GAME_SOURCE_ROOT_FILES = frozenset(
    {
        "package.json",
        "package-lock.json",
        "game-assets.json",
        "index.html",
        "tsconfig.json",
        "tsconfig.app.json",
        "tsconfig.node.json",
        "vite.config.ts",
        "vite.config.js",
        "README.md",
        ".gitignore",
    }
)
_GAME_SOURCE_SUFFIXES = frozenset(
    {
        ".ts", ".tsx", ".js", ".jsx", ".json", ".css", ".html", ".glsl",
        ".vert", ".frag", ".wgsl", ".svg", ".png", ".jpg", ".jpeg", ".webp",
        ".gif", ".avif", ".ico", ".mp3", ".ogg", ".wav", ".mp4", ".webm",
        ".woff", ".woff2", ".ttf", ".gltf", ".glb", ".bin",
    }
)
_GAME_SOURCE_PRIVATE_NAMES = frozenset(
    {
        "auth.json", "credentials.json", "tokens.json", "logs", "tmp",
        "cache", "checkpoints", "node_modules", "dist",
    }
)


def _parse_origin_strict_single(raw: str) -> tuple[str, str, int] | None:
    """Strictly parse a single URL into ``(scheme, hostname, effective_port)`` rejecting ambiguous authorities."""
    if not raw:
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in raw):
        return None
    if "\\" in raw:
        return None
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return None
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        return None
    netloc = parsed.netloc
    if not netloc:
        return None
    if "@" in netloc or "\\" in netloc or "/" in netloc or "?" in netloc or "#" in netloc:
        return None
    if parsed.username is not None or parsed.password is not None:
        return None

    if netloc.startswith("["):
        end_bracket = netloc.find("]")
        if end_bracket <= 1:
            return None
        host_raw = netloc[1:end_bracket]
        rest = netloc[end_bracket + 1 :]
        try:
            ip_obj = ipaddress.IPv6Address(host_raw)
        except ValueError:
            return None
        if rest:
            if not rest.startswith(":"):
                return None
            port_str = rest[1:]
            if not port_str.isdigit():
                return None
            port = int(port_str)
        else:
            port = 443 if scheme == "https" else 80
        hostname = str(ip_obj)
        expected_parsed_host = host_raw.lower()
    else:
        if "[" in netloc or "]" in netloc:
            return None
        if ":" in netloc:
            host_raw, _, port_str = netloc.partition(":")
            if ":" in port_str or not port_str.isdigit():
                return None
            port = int(port_str)
        else:
            host_raw = netloc
            port = 443 if scheme == "https" else 80
        if not host_raw:
            return None
        hostname = host_raw.lower()
        if any(ord(ch) < 33 or ord(ch) >= 127 for ch in hostname):
            return None
        if hostname.startswith(".") or hostname.endswith(".") or ".." in hostname:
            return None
        if not re.fullmatch(r"[a-z0-9.-]+", hostname):
            return None
        expected_parsed_host = hostname

    if not (1 <= port <= 65535):
        return None
    try:
        parsed_host = (parsed.hostname or "").lower()
        parsed_port = parsed.port
    except ValueError:
        return None
    if parsed_host != expected_parsed_host:
        return None
    effective_parsed_port = parsed_port if parsed_port is not None else (443 if scheme == "https" else 80)
    if effective_parsed_port != port:
        return None
    return (scheme, hostname, int(port))


def _urllib3_origin(raw: str) -> tuple[str, str, int] | None:
    if _urllib3_parse_url is None:
        return _parse_origin_strict_single(raw)
    try:
        u3 = _urllib3_parse_url(raw)
    except Exception:
        return None
    if u3.auth is not None:
        return None
    scheme = (u3.scheme or "").lower()
    if scheme not in {"http", "https"}:
        return None
    host = (u3.host or "").strip()
    if not host:
        return None
    if host.startswith("[") and host.endswith("]"):
        try:
            hostname = str(ipaddress.IPv6Address(host[1:-1]))
        except ValueError:
            return None
    else:
        hostname = host.lower()
    port = int(u3.port) if u3.port is not None else (443 if scheme == "https" else 80)
    if not (1 <= port <= 65535):
        return None
    return (scheme, hostname, port)


def parse_origin(url: str) -> tuple[str, str, int] | None:
    """Return canonical ``(scheme, hostname, effective_port)`` or ``None`` if invalid/ambiguous.

    Rejects backslashes, userinfo (``@``), whitespace, control characters, empty hosts,
    invalid ports, and any parser disagreement between ``urlsplit``, ``requests.Request.prepare()``,
    and ``urllib3.util.parse_url``.
    """
    if not isinstance(url, str):
        raw = str(url or "")
    else:
        raw = url
    if not raw:
        return None
    raw_origin = _parse_origin_strict_single(raw)
    if raw_origin is None:
        return None
    try:
        prepared_url = requests.Request("GET", raw).prepare().url
    except Exception:
        return None
    if not isinstance(prepared_url, str) or not prepared_url:
        return None
    prepared_origin = _parse_origin_strict_single(prepared_url)
    if prepared_origin != raw_origin:
        return None
    if _urllib3_origin(prepared_url) != raw_origin:
        return None
    return raw_origin


def prepare_validated_url(
    url: str,
    *,
    method: str = "GET",
    params: dict[str, Any] | None = None,
) -> tuple[str, tuple[str, str, int]]:
    """Prepare a URL with Requests WITHOUT credentials and return ``(prepared_url, origin)``."""
    raw = str(url or "")
    raw_origin = parse_origin(raw)
    if raw_origin is None:
        raise ValueError("refusing invalid or ambiguous URL")
    try:
        prepared = requests.Request(method.upper(), raw, params=params).prepare()
    except Exception as exc:
        raise ValueError("refusing invalid URL") from exc
    prepared_url = str(prepared.url or "")
    prepared_origin = parse_origin(prepared_url)
    if prepared_origin is None or prepared_origin != raw_origin:
        raise ValueError("refusing URL whose transport-prepared origin changed")
    return prepared_url, prepared_origin


def normalize_auth_origin(
    auth_origin: str | tuple[str, str, int] | None = None,
    auth_host: str = "api.meowa.ai",
) -> tuple[str, str, int]:
    """Normalize an API origin specifier (tuple, URL, or legacy hostname) into (scheme, host, port)."""
    if isinstance(auth_origin, tuple) and len(auth_origin) == 3:
        return (str(auth_origin[0]).lower(), str(auth_origin[1]).lower(), int(auth_origin[2]))
    if isinstance(auth_origin, str) and auth_origin.strip():
        raw = auth_origin.strip()
        if "://" in raw:
            parsed = parse_origin(raw)
            if parsed is None:
                raise ValueError("invalid auth_origin")
            return parsed
        return ("https", raw.lower(), 443)
    raw_host = str(auth_host or "api.meowa.ai").strip()
    if "://" in raw_host:
        parsed = parse_origin(raw_host)
        if parsed is None:
            raise ValueError("invalid auth_host")
        return parsed
    return ("https", (raw_host or "api.meowa.ai").lower(), 443)


def _is_ip_literal(hostname: str) -> bool:
    try:
        ipaddress.ip_address(hostname.strip("[]"))
        return True
    except ValueError:
        return False


def is_authorized_media_url(
    url: str,
    *,
    auth_host: str = "api.meowa.ai",
    auth_origin: str | tuple[str, str, int] | None = None,
) -> bool:
    """Allow ONLY the configured API origin or authorized Meowa/cloud storage HTTPS origins."""
    origin = parse_origin(url)
    if origin is None:
        return False
    api_origin = normalize_auth_origin(auth_origin, auth_host)
    if origin in _trusted_api_origins_for(api_origin):
        return True

    scheme, hostname, port = origin
    if scheme != "https" or port != 443:
        return False
    if _is_ip_literal(hostname) or hostname in {"localhost", "localhost.localdomain"}:
        return False
    if hostname.endswith((".local", ".internal", ".localhost")):
        return False

    if hostname == "meowa.ai" or hostname.endswith(".meowa.ai"):
        return True
    if hostname == "meowart.ai" or hostname.endswith(".meowart.ai"):
        return True
    if hostname == "meowjito.com" or hostname.endswith(".meowjito.com"):
        return True
    if hostname == "storage.googleapis.com" or hostname.endswith(".storage.googleapis.com"):
        return True
    if hostname.endswith(".aliyuncs.com") and (hostname.startswith("oss-") or ".oss-" in hostname):
        return True
    return False


def safe_slug(value: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in str(value or "").strip())
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    cleaned = cleaned.strip("_") or "output"
    encoded = cleaned.encode("utf-8")
    if len(encoded) <= 120:
        return cleaned
    digest = hashlib.sha256(encoded).hexdigest()[:8]
    prefix = cleaned
    while prefix and len(prefix.encode("utf-8")) > 110:
        prefix = prefix[:-1]
    return f"{prefix.rstrip('_')}_{digest}"


def atomic_write_text(dest: Path, text: str) -> None:
    """Write UTF-8 text via an exclusive sibling temp file and atomic ``os.replace``."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=dest.parent,
            prefix=f".{dest.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(text)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, dest)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def suffix_from_mime(mime_type: str, fallback: str = ".bin") -> str:
    normalized = str(mime_type or "").split(";", 1)[0].strip().lower()
    if not normalized:
        return fallback
    explicit = {
        "image/png": ".png",
        "image/webp": ".webp",
        "image/jpeg": ".jpg",
        "image/gif": ".gif",
        "audio/wav": ".wav",
        "audio/x-wav": ".wav",
        "audio/mpeg": ".mp3",
        "audio/mp3": ".mp3",
        "audio/ogg": ".ogg",
        "video/mp4": ".mp4",
        "video/webm": ".webm",
        "application/zip": ".zip",
    }
    if normalized in explicit:
        return explicit[normalized]
    guessed = mimetypes.guess_extension(normalized)
    if guessed == ".jpe":
        return ".jpg"
    return guessed or fallback


def redact_url_for_diagnostics(url: str) -> str:
    """Return origin-only URL (no path, query, or fragment) for diagnostic logging."""
    origin = parse_origin(url)
    if origin is None:
        return "<redacted-url>"
    scheme, hostname, port = origin
    host = f"[{hostname}]" if ":" in hostname else hostname
    if not ((scheme == "https" and port == 443) or (scheme == "http" and port == 80)):
        host = f"{host}:{port}"
    return f"{scheme}://{host}"


def sanitize_text_preserving_newlines(value: Any, *, limit: int = 16000) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    text = _EMBEDDED_HTTP_URL_PATTERN.sub("<omitted-non-final-url>", text)
    text = _EMBEDDED_INTERNAL_PATH_PATTERN.sub("<omitted-internal-path>", text)
    text = _SENSITIVE_DIAG_ESCAPED_DQUOTED_PATTERN.sub(r"\1***REDACTED***\3", text)
    text = _SENSITIVE_DIAG_DQUOTED_PATTERN.sub(r"\1***REDACTED***\3", text)
    text = _SENSITIVE_DIAG_SQUOTED_PATTERN.sub(r"\1***REDACTED***\3", text)
    text = _SENSITIVE_DIAG_AUTH_PATTERN.sub(r"\1***REDACTED***", text)
    text = _SENSITIVE_DIAG_PARAM_PATTERN.sub(r"\1\2***REDACTED***", text)
    text = _SENSITIVE_DIAG_TOKEN_PATTERN.sub("***REDACTED***", text)
    return text[: max(1, int(limit))]


def sanitize_diagnostic_text(value: Any, *, limit: int = 2000) -> str:
    return sanitize_text_preserving_newlines(value, limit=limit)


def sanitize_download_error_text(value: Any, *, limit: int = _DOWNLOAD_DIAG_SUMMARY_LIMIT) -> str:
    raw = re.sub(r"\s+", " ", str(value or "")).strip()
    if not raw:
        return ""
    cleaned = sanitize_text_preserving_newlines(raw, limit=max(1, int(limit)) * 2)
    return cleaned[: max(1, int(limit))]


def _read_bounded_error_body(
    response: Any,
    *,
    limit: int = _DOWNLOAD_ERROR_BODY_LIMIT,
    deadline: float | None = None,
) -> tuple[str, bool]:
    """Read up to ``limit`` bytes of an error body without exceeding ``deadline``.

    Returns ``(decoded_text, deadline_exceeded)``.
    """
    if response is None:
        return "", False
    if deadline is not None and time.monotonic() >= deadline:
        return "", True
    timer: threading.Timer | None = None
    timed_out = False

    def _abort_on_deadline() -> None:
        nonlocal timed_out
        timed_out = True
        for handle in extract_response_abort_handles(response):
            try:
                handle.close()
            except Exception:
                pass

    try:
        if deadline is not None:
            remaining_sec = deadline - time.monotonic()
            if remaining_sec <= 0:
                return "", True
            for handle in extract_response_abort_handles(response):
                settimeout = getattr(handle, "settimeout", None)
                if callable(settimeout):
                    try:
                        settimeout(max(0.005, remaining_sec))
                    except Exception:
                        pass
            timer = threading.Timer(remaining_sec, _abort_on_deadline)
            timer.daemon = True
            timer.start()

        if isinstance(response, requests.Response):
            if getattr(response, "_content_consumed", False):
                raw_bytes = bytes(getattr(response, "_content", b"") or b"")[:limit]
            else:
                chunks = bytearray()
                for chunk in response.iter_content(chunk_size=min(limit, 4096)):
                    if deadline is not None and time.monotonic() >= deadline:
                        timed_out = True
                        break
                    if not chunk:
                        continue
                    remaining = limit - len(chunks)
                    if remaining <= 0:
                        break
                    chunks.extend(chunk[:remaining])
                    if len(chunks) >= limit:
                        break
                raw_bytes = bytes(chunks)
            return raw_bytes.decode("utf-8", errors="replace"), bool(timed_out or (deadline is not None and time.monotonic() >= deadline))

        raw_content = getattr(response, "content", None)
        if isinstance(raw_content, (bytes, bytearray)):
            return bytes(raw_content[:limit]).decode("utf-8", errors="replace"), False
        raw_text = getattr(response, "text", None)
        if isinstance(raw_text, str):
            return raw_text[:limit], False
        iter_content = getattr(response, "iter_content", None)
        if callable(iter_content):
            chunks = bytearray()
            for chunk in iter_content(chunk_size=min(limit, 4096)):
                if deadline is not None and time.monotonic() >= deadline:
                    timed_out = True
                    break
                if not chunk:
                    continue
                if isinstance(chunk, str):
                    chunk = chunk.encode("utf-8", errors="replace")
                remaining = limit - len(chunks)
                if remaining <= 0:
                    break
                chunks.extend(chunk[:remaining])
                if len(chunks) >= limit:
                    break
            return bytes(chunks).decode("utf-8", errors="replace"), bool(timed_out or (deadline is not None and time.monotonic() >= deadline))
    except Exception:
        return "", bool(timed_out or (deadline is not None and time.monotonic() >= deadline))
    finally:
        if timer is not None:
            timer.cancel()
    return "", bool(timed_out or (deadline is not None and time.monotonic() >= deadline))


def extract_http_error_details(
    response: Any,
    *,
    deadline: float | None = None,
) -> tuple[str, str, dict[str, str]]:
    if response is None:
        return "", "", {}
    raw_headers = getattr(response, "headers", None) or {}
    lower_headers: dict[str, str] = {}
    if hasattr(raw_headers, "items"):
        for key, value in raw_headers.items():
            lower_headers[str(key).strip().lower()] = str(value or "").strip()

    request_ids: dict[str, str] = {}
    for header_name in _DOWNLOAD_REQUEST_ID_HEADERS:
        header_value = sanitize_download_error_text(lower_headers.get(header_name), limit=128)
        if header_value:
            request_ids[header_name] = header_value

    status = int(getattr(response, "status_code", 0) or 0)
    if status < 400:
        return "", "", request_ids

    body_text, _ = _read_bounded_error_body(response, deadline=deadline)
    if not body_text.strip():
        return "", "", request_ids

    error_code = ""
    error_summary = ""
    code_match = _XML_ERROR_CODE_PATTERN.search(body_text)
    msg_match = _XML_ERROR_MESSAGE_PATTERN.search(body_text)
    if code_match or msg_match:
        if code_match:
            error_code = code_match.group(1)
        if msg_match:
            error_summary = msg_match.group(1)
        if not request_ids:
            req_id_match = _XML_REQUEST_ID_PATTERN.search(body_text)
            if req_id_match:
                sanitized_req_id = sanitize_download_error_text(req_id_match.group(1), limit=128)
                if sanitized_req_id:
                    request_ids["x-request-id"] = sanitized_req_id
    elif body_text.lstrip().startswith("{"):
        try:
            parsed = json.loads(body_text)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):
            nested = parsed.get("error")
            if isinstance(nested, dict):
                error_code = str(nested.get("status") or nested.get("code") or "")
                error_summary = str(nested.get("message") or "")
            else:
                error_code = str(parsed.get("error_code") or parsed.get("code") or "")
                raw_detail = parsed.get("message") or parsed.get("detail")
                if isinstance(raw_detail, dict):
                    raw_detail = raw_detail.get("message") or raw_detail.get("detail") or ""
                error_summary = str(
                    raw_detail
                    or (nested if isinstance(nested, str) else "")
                    or ""
                )
    else:
        lowered_body = body_text.lstrip().lower()
        if not lowered_body.startswith(("<!doctype", "<html")):
            error_summary = body_text

    return (
        sanitize_download_error_text(error_code, limit=80),
        sanitize_download_error_text(error_summary, limit=200),
        request_ids,
    )


def attach_download_diagnostics(
    exc: BaseException,
    *,
    url: str,
    response: Any,
    attempts: int,
    started_monotonic: float,
    deadline: float | None = None,
) -> dict[str, Any]:
    elapsed_ms = max(0, int((time.monotonic() - started_monotonic) * 1000))
    resp = response if response is not None else getattr(exc, "response", None)
    status = int(getattr(resp, "status_code", 0) or 0)
    error_code, error_summary, request_ids = extract_http_error_details(resp, deadline=deadline)
    diag: dict[str, Any] = {
        "error_type": type(exc).__name__,
        "status": status or None,
        "error_code": error_code,
        "error_summary": error_summary,
        "request_ids": request_ids,
        "attempts": max(1, int(attempts)),
        "elapsed_ms": elapsed_ms,
        "url": redact_url_for_diagnostics(url),
    }
    try:
        setattr(exc, "_meowa_download_diag", diag)
    except Exception:
        pass
    return diag


def format_download_failure_diagnostics(
    exc: BaseException,
    *,
    url: str = "",
    attempts: int | None = None,
    elapsed_ms: int | None = None,
    refresh_attempts: int = 0,
) -> str:
    attached = getattr(exc, "_meowa_download_diag", None)
    if isinstance(attached, dict):
        diag = dict(attached)
    else:
        resp = getattr(exc, "response", None)
        status = int(getattr(resp, "status_code", 0) or 0)
        error_code, error_summary, request_ids = extract_http_error_details(resp)
        diag = {
            "error_type": type(exc).__name__,
            "status": status or None,
            "error_code": error_code,
            "error_summary": error_summary,
            "request_ids": request_ids,
            "attempts": max(1, int(attempts or 1)),
            "elapsed_ms": max(0, int(elapsed_ms or 0)),
            "url": redact_url_for_diagnostics(url),
        }

    if attempts is not None:
        diag["attempts"] = max(1, int(attempts))
    if elapsed_ms is not None:
        diag["elapsed_ms"] = max(0, int(elapsed_ms))
    if url and diag.get("url") in {"", "<redacted-url>"}:
        diag["url"] = redact_url_for_diagnostics(url)

    parts = [f"error_type={diag.get('error_type') or type(exc).__name__}"]
    if diag.get("status"):
        parts.append(f"status={diag['status']}")
    if diag.get("error_code"):
        parts.append(f"code={diag['error_code']}")
    if diag.get("error_summary"):
        parts.append(f"summary={json.dumps(diag['error_summary'], ensure_ascii=False)}")
    request_ids = diag.get("request_ids")
    if isinstance(request_ids, dict):
        for header_name, header_value in request_ids.items():
            if header_value:
                parts.append(f"{header_name}={header_value}")
    if not diag.get("status") and not isinstance(exc, requests.HTTPError):
        safe_detail = sanitize_download_error_text(str(exc), limit=160)
        if safe_detail:
            parts.append(f"detail={json.dumps(safe_detail, ensure_ascii=False)}")
    parts.append(f"attempts={diag.get('attempts', 1)}")
    parts.append(f"elapsed_ms={diag.get('elapsed_ms', 0)}")
    if refresh_attempts > 0:
        parts.append(f"refreshes={int(refresh_attempts)}")
    if diag.get("url"):
        parts.append(f"url={diag['url']}")
    return " ".join(parts)


def _header_get(headers: Any, name: str) -> str:
    if not headers:
        return ""
    target = name.strip().lower()
    if hasattr(headers, "items"):
        for k, v in headers.items():
            if str(k).strip().lower() == target:
                return str(v or "")
    return ""


def _should_send_auth_headers(
    url: str,
    auth_host: str = "api.meowa.ai",
    *,
    auth_origin: str | tuple[str, str, int] | None = None,
) -> bool:
    origin = parse_origin(url)
    if origin is None:
        return False
    return origin in _trusted_api_origins_for(normalize_auth_origin(auth_origin, auth_host))


def validate_zip_archive(path: Path, *, kind: str = "generic") -> None:
    """Validate controlled ZIP archive structure, path safety, CRCs, and required files."""
    try:
        with zipfile.ZipFile(path, "r") as zf:
            infos = zf.infolist()
            if not infos:
                raise ValueError("ZIP archive is empty")
            if len(infos) > _MAX_CONTROLLED_ZIP_ENTRIES:
                raise ValueError("ZIP archive exceeds maximum entry count")

            total_uncompressed = 0
            file_names: list[str] = []
            seen_lower: set[str] = set()
            file_paths_lower: set[str] = set()
            dir_prefixes_lower: set[str] = set()
            for info in infos:
                name = info.filename
                if not name or name.startswith("/") or "\\" in name:
                    raise ValueError("ZIP archive contains unsafe member path")
                if any(ord(c) < 32 or ord(c) == 127 for c in name):
                    raise ValueError("ZIP archive contains control characters in member path")
                mode = (info.external_attr >> 16) & 0o170000
                if mode not in (0, 0o100000, 0o040000):
                    raise ValueError("ZIP archive contains unsupported special/symlink entry")
                is_dir = info.is_dir() or name.endswith("/") or mode == 0o040000
                normalized_name = name[:-1] if name.endswith("/") else name
                raw_parts = normalized_name.split("/")
                if any(part in ("", ".", "..") or ":" in part for part in raw_parts):
                    raise ValueError("ZIP archive contains unsafe relative path segment")
                if int(info.file_size) < 0 or int(info.compress_size) < 0:
                    raise ValueError("ZIP archive contains negative member size")

                lowered = normalized_name.lower()
                if lowered in seen_lower:
                    raise ValueError("ZIP archive contains duplicate member paths")
                seen_lower.add(lowered)

                # Track ancestor directory prefixes so files and directories never collide.
                for prefix_idx in range(1, len(raw_parts)):
                    dir_prefixes_lower.add("/".join(raw_parts[:prefix_idx]).lower())

                if is_dir:
                    if int(info.file_size) != 0:
                        raise ValueError("ZIP archive contains directory entry with non-zero payload")
                    dir_prefixes_lower.add(lowered)
                else:
                    file_paths_lower.add(lowered)
                    file_names.append(normalized_name)
                    total_uncompressed += int(info.file_size)
                    if total_uncompressed > _MAX_CONTROLLED_ZIP_UNCOMPRESSED_BYTES:
                        raise ValueError("ZIP archive exceeds maximum uncompressed size")

            if file_paths_lower & dir_prefixes_lower:
                raise ValueError("ZIP archive contains colliding file and directory paths")

            if not file_names:
                raise ValueError("ZIP archive contains no files")

            # Bounded streaming CRC & actual decompressed byte verification pass.
            actual_total = 0
            for info in infos:
                member_bytes = 0
                try:
                    with zf.open(info, "r") as member_fh:
                        while True:
                            chunk = member_fh.read(64 * 1024)
                            if not chunk:
                                break
                            member_bytes += len(chunk)
                            actual_total += len(chunk)
                            if actual_total > _MAX_CONTROLLED_ZIP_UNCOMPRESSED_BYTES:
                                raise ValueError("ZIP archive exceeds maximum uncompressed size")
                except zipfile.BadZipFile as crc_exc:
                    raise ValueError(f"ZIP archive CRC integrity check failed: {info.filename}") from crc_exc
                if member_bytes != int(info.file_size):
                    raise ValueError(f"ZIP archive member size mismatch: {info.filename}")

            lower_files = [fn.lower() for fn in file_names]
            if kind in {"spine", "spine_runtime"}:
                has_skel = any(fn.endswith(_SPINE_SKELETON_SUFFIXES) for fn in lower_files)
                has_atlas = any(fn.endswith(_SPINE_ATLAS_SUFFIXES) for fn in lower_files)
                if not (has_skel and has_atlas):
                    raise ValueError("Spine runtime ZIP missing required skeleton (.json/.skel) or .atlas file")
            elif kind == "spine_project":
                if not any(fn.endswith(".spine") for fn in lower_files):
                    raise ValueError("Spine project ZIP missing required .spine file")
            elif kind == "ui_package":
                names_set = set(lower_files)
                if "scene.json" not in names_set or "preview.png" not in names_set:
                    raise ValueError("UI package ZIP missing required scene.json or preview.png")
    except ValueError:
        raise
    except (zipfile.BadZipFile, OSError) as exc:
        raise ValueError(f"ZIP integrity validation failed: {exc}") from exc


def safe_close_response(response: Any) -> None:
    """Close an HTTP response cleanly without draining or crashing on synthetic Response(raw=None)."""
    if response is None:
        return
    if isinstance(response, requests.Response) and getattr(response, "raw", None) is None:
        return
    close_fn = getattr(response, "close", None)
    if callable(close_fn):
        try:
            close_fn()
        except Exception:
            pass


def extract_response_abort_handles(response: Any) -> tuple[Any | None, Callable[[], None] | None]:
    """Return ``(raw_socket, abort_fn)`` for enforcing hard transfer deadlines during blocking reads."""
    raw = getattr(response, "raw", None)
    fp_raw = getattr(getattr(getattr(raw, "_fp", None), "fp", None), "raw", None)
    raw_socket = getattr(fp_raw, "_sock", None)
    raw_shutdown = getattr(raw, "shutdown", None)
    if not callable(raw_shutdown):
        raw_shutdown = None
    raw_sock_shutdown = getattr(raw, "_sock_shutdown", None)
    if not callable(raw_sock_shutdown):
        raw_sock_shutdown = None

    if raw_socket is None and raw_shutdown is None and raw_sock_shutdown is None:
        close_fn = getattr(response, "close", None)
        if callable(close_fn):
            def _abort_close() -> None:
                try:
                    close_fn()
                except Exception:
                    pass

            return None, _abort_close
        return None, None

    def _abort_socket() -> None:
        if raw_shutdown is not None:
            try:
                raw_shutdown()
                return
            except Exception:
                pass
        if raw_sock_shutdown is not None:
            try:
                raw_sock_shutdown(socket.SHUT_RDWR)
                return
            except Exception:
                pass
        if raw_socket is not None:
            try:
                raw_socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    return raw_socket, _abort_socket


def download_file(
    url: str,
    target_path: Path,
    *,
    timeout: float = 45.0,
    verify: bool = True,
    headers: dict[str, str] | None = None,
    auth_host: str = "api.meowa.ai",
    auth_origin: str | tuple[str, str, int] | None = None,
    require_media: bool = False,
    allowed_content_types: frozenset[str] | None = None,
    expected_sha256: str | None = None,
    expected_byte_size: int | None = None,
    validate_zip: bool = False,
    zip_kind: str = "generic",
    max_attempts: int = 3,
    total_deadline_seconds: float | None = None,
    on_version_headers: Callable[[Any], None] | None = None,
) -> str:
    """Download one HTTPS final file safely with exclusive atomic staging, strict MIME check, and retries."""
    api_origin = normalize_auth_origin(auth_origin, auth_host)
    trusted_api_origins = _trusted_api_origins_for(api_origin)
    initial_origin = parse_origin(url)
    if initial_origin is None:
        raise ValueError("refusing invalid or ambiguous download URL")
    if initial_origin[0] != "https" and initial_origin not in trusted_api_origins:
        raise ValueError("refusing non-HTTPS download")
    if not is_authorized_media_url(url, auth_origin=api_origin):
        raise ValueError("refusing unauthorized media download origin")

    started = time.monotonic()
    effective_idle = max(0.001, float(timeout))
    socket_timeout = min(15.0, effective_idle)
    small_image_deadline = started + min(effective_idle, _IMAGE_DOWNLOAD_BODY_DEADLINE_SECONDS)
    total_budget = (
        max(effective_idle, _MAX_TOTAL_TRANSFER_DEADLINE_SECONDS)
        if total_deadline_seconds is None
        else max(0.001, float(total_deadline_seconds))
    )
    overall_deadline = started + total_budget
    use_small_image_budget = True
    last_error: BaseException | None = None
    total_max_attempts = max(1, int(max_attempts))
    attempts_made = 0

    for attempt in range(total_max_attempts):
        attempts_made = attempt + 1
        response = None
        active_session: requests.Session | None = None
        timer = None
        partial: Path | None = None
        current_url = url
        try:
            redirects = 0
            while True:
                now = time.monotonic()
                if now >= overall_deadline:
                    raise requests.Timeout("media download total transfer deadline exceeded")
                if use_small_image_budget:
                    remaining = min(small_image_deadline, overall_deadline) - now
                    if remaining <= 0:
                        raise requests.Timeout("media download deadline exceeded")
                    request_timeout = (min(5.0, remaining), min(10.0, remaining))
                else:
                    remaining = overall_deadline - now
                    bounded_timeout = min(effective_idle, remaining)
                    request_timeout = (min(5.0, bounded_timeout), min(10.0, bounded_timeout))

                # Validate transport-prepared origin BEFORE attaching credentials or sending.
                prepared_url, prepared_origin = prepare_validated_url(current_url, method="GET")
                if prepared_origin[0] != "https" and prepared_origin not in trusted_api_origins:
                    raise ValueError("refusing non-HTTPS download")
                if not is_authorized_media_url(prepared_url, auth_origin=api_origin):
                    raise ValueError("refusing unauthorized media download origin")

                is_api_hop = prepared_origin in trusted_api_origins
                hop_headers = dict(headers) if (headers and is_api_hop) else None
                if hop_headers and prepared_origin == _DOMESTIC_PRODUCTION_API_ORIGIN:
                    for hname in list(hop_headers.keys()):
                        low = hname.lower()
                        if low == "x-dev-key":
                            raise ValueError("refusing X-Dev-Key transmission to domestic proxy origin")
                        if low == "authorization" and "mjob_" in str(hop_headers.get(hname) or ""):
                            raise ValueError("refusing task-token transmission to domestic proxy origin")

                if requests.get is _ORIG_REQUESTS_GET:
                    hop_session = NoDrainRedirectSession(loopback=prepared_origin[1] in _LOOPBACK_HOSTS)
                    try:
                        prepared_req = hop_session.prepare_request(
                            requests.Request("GET", prepared_url, headers=hop_headers)
                        )
                        if parse_origin(str(prepared_req.url or "")) != prepared_origin:
                            raise ValueError("refusing URL whose transport-prepared origin changed")
                        if not is_api_hop:
                            for hname in list(prepared_req.headers.keys()):
                                if hname.lower() in {"authorization", "x-dev-key", "x-api-key", "cookie"}:
                                    prepared_req.headers.pop(hname, None)
                        response = hop_session.send_prepared(
                            prepared_req,
                            timeout=request_timeout,
                            verify=verify,
                            stream=True,
                        )
                        active_session = hop_session
                    except Exception:
                        hop_session.close()
                        raise
                else:
                    response = requests.get(
                        prepared_url,
                        timeout=request_timeout,
                        verify=verify,
                        headers=hop_headers,
                        stream=True,
                        allow_redirects=False,
                    )

                if on_version_headers is not None and is_api_hop:
                    on_version_headers(response)
                status_code = int(getattr(response, "status_code", 200) or 200)
                if status_code not in _DOWNLOAD_REDIRECT_STATUS_CODES:
                    break

                # Inspect Location and close redirect immediately WITHOUT reading/draining redirect body.
                raw_headers = getattr(response, "headers", None) or {}
                location = ""
                if hasattr(raw_headers, "items"):
                    for header_name, header_value in raw_headers.items():
                        if str(header_name).strip().lower() == "location":
                            location = str(header_value or "").strip()
                            break
                if not location:
                    raise ValueError("redirect response missing Location header")
                if "\\" in location or any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in location):
                    raise ValueError("refusing ambiguous redirect Location header")
                if redirects >= _MAX_DOWNLOAD_REDIRECTS:
                    raise requests.TooManyRedirects(
                        f"exceeded {_MAX_DOWNLOAD_REDIRECTS} redirects",
                        response=response,
                    )
                next_url = urljoin(prepared_url, location)
                next_origin = parse_origin(next_url)
                if next_origin is None:
                    raise ValueError("refusing invalid or ambiguous redirect URL")
                if next_origin[0] != "https" and next_origin not in trusted_api_origins:
                    raise ValueError("refusing non-HTTPS redirect")
                if not is_authorized_media_url(next_url, auth_origin=api_origin):
                    raise ValueError("refusing unauthorized media redirect origin")
                safe_close_response(response)
                response = None
                if active_session is not None:
                    active_session.close()
                    active_session = None
                current_url = next_url
                redirects += 1

            response.raise_for_status()
            content_type = _header_get(getattr(response, "headers", None), "content-type").split(";", 1)[0].strip().lower()
            if allowed_content_types is not None:
                if content_type not in allowed_content_types:
                    raise ValueError(f"refusing disallowed content-type: {content_type or 'missing'}")
            elif require_media and not content_type.startswith(_ALLOWED_MEDIA_MIME_PREFIXES):
                raise ValueError(f"refusing non-media download: content-type={content_type or 'missing'}")

            raw_length = _header_get(getattr(response, "headers", None), "content-length").strip()
            try:
                length = int(raw_length) if raw_length else 0
            except ValueError:
                length = 0
            if length < 0:
                length = 0

            small_image = content_type.startswith("image/") and 0 < length <= 1024 * 1024
            if not small_image:
                use_small_image_budget = False
            active_body_deadline = min(small_image_deadline, overall_deadline) if small_image else overall_deadline

            remaining_before_body = active_body_deadline - time.monotonic()
            if remaining_before_body <= 0:
                raise requests.Timeout("media download deadline exceeded")

            raw_socket, abort_fn = extract_response_abort_handles(response)
            deadline_triggered = threading.Event()
            if raw_socket is not None:
                try:
                    raw_socket.settimeout(min(socket_timeout, max(0.001, remaining_before_body)))
                except OSError:
                    pass
            if abort_fn is not None:
                def _on_deadline_expired() -> None:
                    deadline_triggered.set()
                    abort_fn()

                timer = threading.Timer(max(0.001, remaining_before_body), _on_deadline_expired)
                timer.daemon = True
                timer.start()

            target_path.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            digest = hashlib.sha256() if expected_sha256 else None
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=target_path.parent,
                prefix=f".{target_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as output:
                partial = Path(output.name)
                try:
                    chunks = response.iter_content(chunk_size=64 * 1024) if hasattr(response, "iter_content") else (response.content,)
                    for chunk in chunks:
                        remaining_now = active_body_deadline - time.monotonic()
                        if deadline_triggered.is_set() or remaining_now <= 0:
                            raise requests.Timeout("media download deadline exceeded")
                        if not chunk:
                            continue
                        if expected_byte_size is not None and written + len(chunk) > expected_byte_size:
                            raise ValueError("downloaded file exceeds declared byte_size")
                        output.write(chunk)
                        if digest is not None:
                            digest.update(chunk)
                        written += len(chunk)
                        if raw_socket is not None:
                            try:
                                raw_socket.settimeout(min(socket_timeout, max(0.001, active_body_deadline - time.monotonic())))
                            except OSError:
                                pass
                except (OSError, requests.RequestException) as stream_exc:
                    if deadline_triggered.is_set() or time.monotonic() >= active_body_deadline:
                        raise requests.Timeout("media download deadline exceeded") from stream_exc
                    raise
                output.flush()
                os.fsync(output.fileno())

            if deadline_triggered.is_set() or time.monotonic() >= active_body_deadline:
                raise requests.Timeout("media download deadline exceeded")
            if length and written != length:
                raise requests.ConnectionError("incomplete media response")
            if expected_byte_size is not None and written != expected_byte_size:
                raise ValueError("downloaded file byte_size mismatch")
            if digest is not None and digest.hexdigest().lower() != str(expected_sha256).strip().lower():
                raise ValueError("downloaded file sha256 mismatch")
            if validate_zip:
                validate_zip_archive(partial, kind=zip_kind)
            if deadline_triggered.is_set() or time.monotonic() >= active_body_deadline:
                raise requests.Timeout("media download deadline exceeded")

            os.replace(partial, target_path)
            partial = None
            return content_type
        except (ValueError, requests.TooManyRedirects) as exc:
            attach_download_diagnostics(
                exc,
                url=current_url,
                response=response,
                attempts=attempts_made,
                started_monotonic=started,
            )
            raise
        except (
            requests.Timeout,
            requests.ConnectionError,
            requests.HTTPError,
            requests.exceptions.ChunkedEncodingError,
        ) as exc:
            last_error = exc
            active_retry_deadline = min(small_image_deadline, overall_deadline) if use_small_image_budget else overall_deadline
            diag = attach_download_diagnostics(
                exc,
                url=current_url,
                response=response,
                attempts=attempts_made,
                started_monotonic=started,
                deadline=active_retry_deadline,
            )
            if isinstance(exc, requests.HTTPError) and time.monotonic() >= active_retry_deadline:
                timeout_exc = requests.ReadTimeout("media download exceeded total transfer deadline")
                try:
                    setattr(timeout_exc, "_meowa_download_diag", dict(diag, error_type="ReadTimeout"))
                except Exception:
                    pass
                raise timeout_exc from exc
            status = int(diag.get("status") or 0)
            if isinstance(exc, requests.HTTPError) and status not in {429, 500, 502, 503, 504}:
                raise
            if attempt >= total_max_attempts - 1 or time.monotonic() >= active_retry_deadline:
                raise
            if (
                parse_origin(url) == _DOMESTIC_PRODUCTION_API_ORIGIN
                and _PRIMARY_PRODUCTION_API_ORIGIN in trusted_api_origins
                and (not isinstance(exc, requests.HTTPError) or status in {502, 503, 504})
            ):
                parsed_u = urlsplit(url)
                suffix = f"?{parsed_u.query}" if parsed_u.query else ""
                url = f"https://api.meowa.ai{parsed_u.path}{suffix}"
                continue
            backoff = (0.25 * (2 ** attempt)) + random.uniform(0, 0.1)
            backoff = min(backoff, max(0.0, active_retry_deadline - time.monotonic()))
            time.sleep(backoff)
        finally:
            if timer is not None:
                timer.cancel()
            safe_close_response(response)
            if active_session is not None:
                active_session.close()
            if partial is not None:
                try:
                    partial.unlink(missing_ok=True)
                except OSError:
                    pass

    raise last_error or requests.Timeout("media download failed")


def _is_valid_output_key(output_key: str) -> bool:
    if not output_key or len(output_key) > 128:
        return False
    if "/" in output_key or "\\" in output_key or ".." in output_key:
        return False
    if any(ord(c) < 32 or ord(c) == 127 for c in output_key):
        return False
    lowered = output_key.lower()
    tokens = [tok for tok in re.split(r"[^a-z0-9]+", lowered) if tok]
    if not tokens:
        return False
    if any(tok in _BLOCKED_OUTPUT_KEY_TOKENS for tok in tokens):
        return False
    if "raw" in tokens and lowered not in {"raw_video", "raw_video_path"}:
        return False
    return True


def _extract_v2_downloadable_outputs(job_payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract ONLY declared V2 ``outputs[]`` entries. Never traverses raw ``result``."""
    raw_outputs = job_payload.get("outputs")
    if not isinstance(raw_outputs, list):
        return []
    result: list[dict[str, Any]] = []
    key_occurrences: dict[str, int] = {}
    for index, item in enumerate(raw_outputs):
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        media_type = str(item.get("media_type") or "").strip().lower()
        output_key = str(item.get("output_key") or f"output_{index}").strip()
        role = str(item.get("role") or "primary").strip().lower()
        if not url or not media_type:
            continue
        if not _is_valid_output_key(output_key):
            continue
        if role not in _ALLOWED_OUTPUT_ROLES:
            continue
        # JSON documents (media_type="ui") are never automatically downloaded as final media.
        if media_type not in {"image", "audio", "video", "spine", "archive"}:
            continue
        occ = key_occurrences.get(output_key, 0)
        key_occurrences[output_key] = occ + 1
        result.append(
            {
                "index": index,
                "output_key": output_key,
                "occurrence_index": occ,
                "identity": (output_key, occ),
                "url": url,
                "media_type": media_type,
                "mime_type": str(item.get("mime_type") or "").strip().lower() or None,
                "role": role,
                "rendering_mode": item.get("rendering_mode"),
                "byte_size": item.get("byte_size"),
                "sha256": item.get("sha256"),
                "label": item.get("label"),
            }
        )
    return result


def _filename_for_output(entry: dict[str, Any], index: int, content_type: str | None = None) -> str:
    media_type = entry["media_type"]
    output_key = entry["output_key"]
    if media_type == "archive" and (output_key in {"package", "ui_package_zip"} or entry.get("role") == "package"):
        return "package.meowa-ui.zip"
    if media_type in {"spine", "archive"}:
        stem = safe_slug(entry.get("label") or output_key or f"archive_{index + 1}")
        return f"{stem}.zip"
    mime = content_type or entry.get("mime_type") or ""
    ext = suffix_from_mime(mime, fallback=".png" if media_type == "image" else ".bin")
    stem = safe_slug(entry.get("label") or output_key or f"output_{index + 1}")
    return f"{index + 1:02d}_{stem}{ext}"


def _has_text_only_analysis(job_payload: dict[str, Any]) -> bool:
    wf = str(job_payload.get("workflow_name") or job_payload.get("job_type") or "").strip().lower()
    result = job_payload.get("result")
    if wf == "image_analysis":
        return True
    return isinstance(result, dict) and result.get("analysis") is not None


def _is_valid_sha256_hex(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256_HEX_PATTERN.fullmatch(value.strip()))


def _is_positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_canonical_job_id(value: str) -> bool:
    return bool(
        value
        and len(value) <= 128
        and "/" not in value
        and "\\" not in value
        and not any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in value)
    )


def _is_ui_package_entry(entry: dict[str, Any]) -> bool:
    return (
        entry.get("media_type") == "archive"
        and (
            entry.get("output_key") in {"package", "ui_package_zip"}
            or entry.get("role") == "package"
        )
    )


def _allowed_content_types_for_entry(entry: dict[str, Any]) -> frozenset[str] | None:
    """Resolve strict allowed Content-Type set from an output entry's media_type and declared mime_type."""
    media_type = str(entry.get("media_type") or "").strip().lower()
    declared_mime = str(entry.get("mime_type") or "").split(";", 1)[0].strip().lower()
    if media_type in {"spine", "archive"}:
        if declared_mime and declared_mime != "application/zip":
            raise ValueError(f"archive deliverable declares disallowed mime_type: {declared_mime}")
        return frozenset({"application/zip"})
    if declared_mime:
        if not declared_mime.startswith(f"{media_type}/"):
            raise ValueError(f"output declares mime_type {declared_mime} incompatible with media_type={media_type}")
        if declared_mime in {"audio/wav", "audio/x-wav", "audio/wave"}:
            return frozenset({"audio/wav", "audio/x-wav", "audio/wave"})
        if declared_mime in {"audio/mpeg", "audio/mp3"}:
            return frozenset({"audio/mpeg", "audio/mp3"})
        if declared_mime in {"image/jpeg", "image/jpg"}:
            return frozenset({"image/jpeg", "image/jpg"})
        return frozenset({declared_mime})
    return None


def _merge_refreshed_entry(initial_entry: dict[str, Any], refreshed_entry: dict[str, Any]) -> dict[str, Any]:
    """Use refreshed URL/metadata while preventing silent downgrade of declared integrity fields."""
    merged = dict(refreshed_entry)
    for field in ("sha256", "byte_size", "mime_type"):
        refreshed_val = merged.get(field)
        is_missing = refreshed_val is None or (isinstance(refreshed_val, str) and not refreshed_val.strip())
        if is_missing and initial_entry.get(field) is not None:
            merged[field] = initial_entry[field]
    return merged


def _local_entry(path: Path, kind: int) -> bool:
    """Never compare or publish through an existing link, including Windows junctions."""
    try:
        info = path.lstat()
    except OSError:
        return False
    return (stat.S_IFMT(info.st_mode) == kind
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _publish_batch(stage: Path, destination: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    # Nothing in an earlier delivery is writable, including files omitted on this run.
    staged_manifest = stage / ".manifest"
    files = [(Path(o["path"]), Path(o["path"]).name) for o in manifest["outputs"]]
    files.append((staged_manifest, "final_outputs.json"))

    def prepare(folder: Path) -> None:
        for row in manifest["outputs"]:
            row["path"] = str(folder / Path(row["path"]).name)
        atomic_write_text(staged_manifest, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    prepare(destination)
    # The first writer stages inside the empty destination. If a concurrent writer
    # also got there, publish separately unless an entire identical batch exists.
    local = _local_entry(destination, stat.S_IFDIR)
    first = (local and stage.parent == destination.absolute()
             and all(p.name == stage.name for p in destination.iterdir()))
    if not first:
        if local and all(_local_entry(destination / name, stat.S_IFREG)
                         and filecmp.cmp(src, destination / name, shallow=False)
                         for src, name in reversed(files)):
            return manifest
        sibling = tempfile.mkdtemp(prefix=destination.name + "-", dir=destination.parent)
        destination = destination.parent / Path(sibling).name
        prepare(destination)
    for src, name in files:  # Commit the manifest last.
        os.replace(src, destination / name)
    if not first:
        print(f"[INFO] Saved this batch separately in {destination}", file=sys.stderr)
    return manifest


def save_v2_job_outputs(
    *,
    job_payload: dict[str, Any],
    output_dir: Path,
    resolve_media_url: Callable[[str], tuple[str, dict[str, str] | None]] | None,
    refresh_job: Callable[[], dict[str, Any]] | None,
    auth_host: str = "api.meowa.ai",
    auth_origin: str | tuple[str, str, int] | None = None,
    timeout: float = 45.0,
    verify: bool = True,
    allow_empty_outputs: bool = False,
    require_ui_package: bool = False,
    submit_receipt: dict[str, Any] | None = None,
    on_version_headers: Callable[[Any], None] | None = None,
) -> dict[str, Any]:
    """Stage a complete, validated delivery before exposing its final manifest."""
    try:
        try:
            output_dir.mkdir(parents=True)
        except FileExistsError:
            pass
        empty = _local_entry(output_dir, stat.S_IFDIR) and not any(output_dir.iterdir())
        with tempfile.TemporaryDirectory(prefix=".meowa-", dir=output_dir if empty else output_dir.parent) as tmp:
            stage = Path(tmp).absolute()
            manifest = _download_batch(
                job_payload=job_payload, output_dir=stage, resolve_media_url=resolve_media_url,
                refresh_job=refresh_job, auth_host=auth_host, auth_origin=auth_origin, timeout=timeout,
                verify=verify, allow_empty_outputs=allow_empty_outputs, require_ui_package=require_ui_package,
                submit_receipt=submit_receipt, on_version_headers=on_version_headers,
            )
            return _publish_batch(stage, output_dir, manifest)
    except (OSError, RuntimeError, ValueError):
        print("[WARN] No delivery confirmed for this attempt. Check the exit status and verify any earlier "
              "manifest against its files before reuse.", file=sys.stderr)
        raise


def _download_batch(
    *, job_payload: dict[str, Any], output_dir: Path,
    resolve_media_url: Callable[[str], tuple[str, dict[str, str] | None]] | None,
    refresh_job: Callable[[], dict[str, Any]] | None,
    auth_host: str, auth_origin: str | tuple[str, str, int] | None, timeout: float, verify: bool,
    allow_empty_outputs: bool, require_ui_package: bool, submit_receipt: dict[str, Any] | None,
    on_version_headers: Callable[[Any], None] | None,
) -> dict[str, Any]:
    api_origin = normalize_auth_origin(auth_origin, auth_host)
    job_id = str(job_payload.get("job_id") or job_payload.get("api_job_id") or "").strip()
    status_val = str(job_payload.get("status") or "").strip()
    workflow_name = job_payload.get("workflow_name") or job_payload.get("job_type")
    requires_ui_package = bool(
        require_ui_package or str(workflow_name or "").strip().lower() == "ui_package_gen"
    )
    can_refresh = bool(refresh_job is not None and _is_canonical_job_id(job_id))

    entries = _extract_v2_downloadable_outputs(job_payload)
    if requires_ui_package and not any(_is_ui_package_entry(entry) for entry in entries):
        raise RuntimeError(
            f"required deliverable failed for job {job_id or '<unknown>'}: "
            "Smart UI job missing declared package archive output"
        )
    if not entries:
        if allow_empty_outputs or _has_text_only_analysis(job_payload):
            return _build_sanitized_manifest(
                job_id=job_id,
                status_val=status_val,
                workflow_name=workflow_name,
                saved_outputs=[],
                job_payload=job_payload,
                submit_receipt=submit_receipt,
            )
        raise RuntimeError(
            f"job {job_id or '<unknown>'} succeeded with no declared downloadable final media"
        )

    saved_outputs: list[dict[str, Any]] = []
    failed_outputs: list[str] = []
    required_failures: list[str] = []
    used_names: set[str] = set()
    refreshed_by_identity: dict[tuple[str, int], dict[str, Any]] | None = None
    refresh_count = 0
    verified_ui_package = False

    for pos, entry in enumerate(entries):
        identity = entry["identity"]
        active_entry = (
            _merge_refreshed_entry(entry, refreshed_by_identity[identity])
            if refreshed_by_identity is not None
            and identity in refreshed_by_identity
            and refreshed_by_identity[identity]["media_type"] == entry["media_type"]
            else entry
        )

        item_refreshes = 0
        total_attempts = 0
        item_started = time.monotonic()
        downloaded_mime = ""
        verified_sha: str | None = None
        final_path: Path | None = None
        failure_reason: str | None = None
        item_is_required_archive = (
            active_entry["media_type"] in {"archive", "spine"}
            or active_entry.get("role") == "package"
            or active_entry["output_key"] in {"package", "ui_package_zip"}
        )

        while True:
            total_attempts += 1
            raw_url = active_entry["url"]
            media_type = active_entry["media_type"]
            is_archive = media_type in {"spine", "archive"}
            is_ui_package = _is_ui_package_entry(active_entry) or (
                media_type == "archive" and requires_ui_package
            )
            zip_kind = "ui_package" if is_ui_package else ("spine_runtime" if media_type == "spine" else "generic")

            try:
                allowed_cts = _allowed_content_types_for_entry(active_entry)
            except ValueError as ct_exc:
                safe_ct_err = sanitize_download_error_text(ct_exc)
                print(
                    f"[WARN] final media download failed: error_type=ValueError "
                    f"detail={json.dumps(safe_ct_err, ensure_ascii=False)} "
                    f"output_key={active_entry['output_key']}",
                    file=sys.stderr,
                )
                failure_reason = safe_ct_err
                break

            expected_sha: str | None = None
            expected_size: int | None = None
            raw_sha = active_entry.get("sha256")
            raw_size = active_entry.get("byte_size")
            if media_type == "archive":
                if not _is_valid_sha256_hex(raw_sha) or not _is_positive_int(raw_size):
                    print(
                        f"[WARN] final media download failed: error_type=ValueError "
                        f"detail=\"archive deliverable missing valid sha256 or byte_size\" "
                        f"output_key={active_entry['output_key']}",
                        file=sys.stderr,
                    )
                    failure_reason = "missing valid sha256 or positive byte_size"
                    break
                expected_sha = str(raw_sha).strip().lower()
                expected_size = int(raw_size)
            else:
                if raw_sha is not None and str(raw_sha).strip() != "":
                    if not _is_valid_sha256_hex(raw_sha):
                        print(
                            f"[WARN] final media download failed: error_type=ValueError "
                            f"detail=\"output deliverable has invalid sha256\" "
                            f"output_key={active_entry['output_key']}",
                            file=sys.stderr,
                        )
                        failure_reason = "invalid sha256"
                        break
                    expected_sha = str(raw_sha).strip().lower()
                if raw_size is not None:
                    if not _is_positive_int(raw_size):
                        print(
                            f"[WARN] final media download failed: error_type=ValueError "
                            f"detail=\"output deliverable has invalid byte_size\" "
                            f"output_key={active_entry['output_key']}",
                            file=sys.stderr,
                        )
                        failure_reason = "invalid byte_size"
                        break
                    expected_size = int(raw_size)

            try:
                if resolve_media_url is not None:
                    target_url, req_headers = resolve_media_url(raw_url)
                else:
                    target_url, req_headers = raw_url, None
            except ValueError as resolve_exc:
                safe_resolve_err = sanitize_download_error_text(resolve_exc)
                print(
                    f"[WARN] final media download failed: error_type=ValueError "
                    f"detail={json.dumps(safe_resolve_err, ensure_ascii=False)} "
                    f"attempts={total_attempts}",
                    file=sys.stderr,
                )
                failure_reason = safe_resolve_err
                break

            target_origin = parse_origin(target_url)
            if target_origin is None or (target_origin[0] != "https" and target_origin != api_origin):
                print(
                    f"[WARN] final media download failed: error_type=ValueError "
                    f"detail=\"refusing non-HTTPS URL\" attempts={total_attempts} "
                    f"url={redact_url_for_diagnostics(target_url)}",
                    file=sys.stderr,
                )
                failure_reason = "refusing non-HTTPS URL"
                break
            if not is_authorized_media_url(target_url, auth_origin=api_origin):
                print(
                    f"[WARN] final media download failed: error_type=ValueError "
                    f"detail=\"refusing unauthorized media download origin\" attempts={total_attempts} "
                    f"url={redact_url_for_diagnostics(target_url)}",
                    file=sys.stderr,
                )
                failure_reason = "unauthorized media origin"
                break

            tentative_name = _filename_for_output(active_entry, pos)
            if tentative_name in used_names:
                stem, dot, ext = tentative_name.rpartition(".")
                tentative_name = f"{stem}_{pos + 1}.{ext}" if dot else f"{tentative_name}_{pos + 1}"
            target_path = output_dir / tentative_name

            try:
                downloaded_mime = download_file(
                    target_url,
                    target_path,
                    timeout=timeout,
                    verify=verify,
                    headers=req_headers,
                    auth_origin=api_origin,
                    require_media=not is_archive,
                    allowed_content_types=allowed_cts,
                    expected_sha256=expected_sha,
                    expected_byte_size=expected_size,
                    validate_zip=is_archive,
                    zip_kind=zip_kind,
                    on_version_headers=on_version_headers,
                )
                # Fix extension if MIME revealed a different media extension (e.g. .webp vs .png).
                if not is_archive:
                    final_name = _filename_for_output(active_entry, pos, content_type=downloaded_mime)
                    if final_name != target_path.name and final_name not in used_names:
                        renamed = output_dir / final_name
                        os.replace(target_path, renamed)
                        target_path = renamed
                used_names.add(target_path.name)
                final_path = target_path
                verified_sha = expected_sha
                if is_ui_package:
                    verified_ui_package = True
                break
            except (requests.RequestException, ValueError) as exc:
                status_code = int(getattr(getattr(exc, "response", None), "status_code", 0) or 0)
                if (
                    status_code == 403
                    and can_refresh
                    and refresh_job is not None
                    and refresh_count < _MAX_SIGNED_URL_REFRESH_ATTEMPTS
                ):
                    diag_403 = format_download_failure_diagnostics(exc, url=target_url)
                    print(
                        f"[WARN] HTTP 403 downloading final media ({diag_403}); refreshing job URLs",
                        file=sys.stderr,
                    )
                    refresh_count += 1
                    item_refreshes += 1
                    try:
                        refreshed_payload = refresh_job()
                    except Exception as refresh_exc:
                        print(
                            f"[WARN] final media refresh failed: {sanitize_download_error_text(refresh_exc)}",
                            file=sys.stderr,
                        )
                        failure_reason = "refresh failed"
                        break
                    if not isinstance(refreshed_payload, dict):
                        print(
                            f"[WARN] final media download failed: refresh_result=invalid_payload "
                            f"attempts={total_attempts} refreshes={item_refreshes}",
                            file=sys.stderr,
                        )
                        failure_reason = "invalid refresh payload"
                        break
                    refreshed_job_id = str(
                        refreshed_payload.get("job_id") or refreshed_payload.get("api_job_id") or ""
                    ).strip()
                    refreshed_status = str(refreshed_payload.get("status") or "").strip().lower()
                    if (
                        not refreshed_job_id
                        or refreshed_job_id != job_id
                        or refreshed_status not in _SUCCESS_STATUSES
                    ):
                        print(
                            f"[WARN] final media download failed: refresh_result=job_mismatch "
                            f"attempts={total_attempts} refreshes={item_refreshes}",
                            file=sys.stderr,
                        )
                        failure_reason = "refresh job mismatch"
                        break
                    refreshed_list = _extract_v2_downloadable_outputs(refreshed_payload)
                    new_by_identity = {item["identity"]: item for item in refreshed_list}
                    refreshed_entry = new_by_identity.get(identity)
                    if (
                        refreshed_entry is None
                        or refreshed_entry["media_type"] != active_entry["media_type"]
                    ):
                        print(
                            f"[WARN] final media download failed: refresh_result=no_matching_output "
                            f"attempts={total_attempts} refreshes={item_refreshes}",
                            file=sys.stderr,
                        )
                        failure_reason = "refresh identity mismatch"
                        break
                    candidate_url = str(refreshed_entry["url"])
                    is_allowed_candidate = (
                        (
                            candidate_url.startswith("/api/")
                            and not candidate_url.startswith("//")
                            and "\\" not in candidate_url
                            and not any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in candidate_url)
                        )
                        or is_authorized_media_url(candidate_url, auth_origin=api_origin)
                    )
                    if not candidate_url or not is_allowed_candidate:
                        print(
                            f"[WARN] final media download failed: refresh_result=no_allowed_url "
                            f"attempts={total_attempts} refreshes={item_refreshes}",
                            file=sys.stderr,
                        )
                        failure_reason = "refresh unauthorized URL"
                        break
                    refreshed_by_identity = new_by_identity
                    active_entry = _merge_refreshed_entry(entry, refreshed_entry)
                    continue

                elapsed_ms = max(0, int((time.monotonic() - item_started) * 1000))
                diag = format_download_failure_diagnostics(
                    exc,
                    url=target_url,
                    attempts=total_attempts if item_refreshes > 0 else None,
                    elapsed_ms=elapsed_ms,
                    refresh_attempts=item_refreshes,
                )
                print(f"[WARN] final media download failed: {diag}", file=sys.stderr)
                failure_reason = sanitize_download_error_text(exc)
                break

        if final_path is not None:
            record: dict[str, Any] = {
                "output_key": active_entry["output_key"],
                "role": active_entry["role"],
                "media_type": active_entry["media_type"],
                "mime_type": downloaded_mime or active_entry.get("mime_type"),
                "path": str(final_path),
            }
            if active_entry.get("rendering_mode") in {"pixelated", "smooth"}:
                record["rendering_mode"] = active_entry["rendering_mode"]
            if verified_sha is not None:
                record["sha256"] = verified_sha
            saved_outputs.append(record)
        else:
            entry_failure = f"{active_entry['output_key']}: {failure_reason or 'download failed'}"
            failed_outputs.append(entry_failure)
            if item_is_required_archive:
                required_failures.append(entry_failure)

    if requires_ui_package and not verified_ui_package:
        required_failures.append("package: verified Smart UI package archive missing")

    if required_failures:
        raise RuntimeError(
            f"required deliverable failed for job {job_id or '<unknown>'}: {'; '.join(required_failures)}"
        )

    if not saved_outputs:
        raise RuntimeError(
            f"no final media could be downloaded for job {job_id or '<unknown>'}"
        )

    if failed_outputs:
        raise RuntimeError(
            f"incomplete final media download for job {job_id or '<unknown>'}: "
            f"saved {len(saved_outputs)}/{len(entries)}, failed: {'; '.join(failed_outputs)}"
        )

    return _build_sanitized_manifest(
        job_id=job_id,
        status_val=status_val,
        workflow_name=workflow_name,
        saved_outputs=saved_outputs,
        job_payload=job_payload,
        submit_receipt=submit_receipt,
    )


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _sanitize_single_bbox(item: Any) -> list[int | float] | dict[str, int | float] | None:
    if isinstance(item, (list, tuple)) and len(item) == 4 and all(_is_finite_number(v) for v in item):
        return [v if isinstance(v, int) else float(v) for v in item]
    if isinstance(item, dict) and item:
        cleaned: dict[str, int | float] = {}
        for k, v in item.items():
            if not isinstance(k, str) or k not in _SAFE_BBOX_DICT_KEYS:
                return None
            if not _is_finite_number(v):
                return None
            cleaned[k] = v if isinstance(v, int) else float(v)
        return cleaned
    return None


def _sanitize_bbox(raw: Any) -> Any | None:
    single = _sanitize_single_bbox(raw)
    if single is not None:
        return single
    if isinstance(raw, list):
        items: list[Any] = []
        for elem in raw[:500]:
            cleaned = _sanitize_single_bbox(elem)
            if cleaned is not None:
                items.append(cleaned)
        if items:
            return items
    return None


def _sanitize_sprite_names(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    cleaned: list[str] = []
    for item in raw[:500]:
        if not isinstance(item, str):
            continue
        name = item.strip()
        if not name or len(name) > 120:
            continue
        if any(ord(c) < 32 or ord(c) == 127 for c in name):
            continue
        if "://" in name or "/" in name or "\\" in name or ".." in name:
            continue
        if (
            _SENSITIVE_DIAG_TOKEN_PATTERN.search(name)
            or _SENSITIVE_DIAG_PARAM_PATTERN.search(name)
            or _SENSITIVE_DIAG_AUTH_PATTERN.search(name)
        ):
            continue
        cleaned.append(name)
    return cleaned


def _is_sensitive_structured_key(key: Any) -> bool:
    raw = str(key or "").strip().lower()
    if not raw:
        return False
    compact = re.sub(r"[^a-z0-9]+", "", raw)
    if compact in _SENSITIVE_STRUCTURED_KEY_EXACT:
        return True
    tokens = [tok for tok in re.split(r"[^a-z0-9]+", raw) if tok]
    if any(tok in _SENSITIVE_STRUCTURED_KEY_TOKENS for tok in tokens):
        return True
    for i in range(len(tokens) - 1):
        if (tokens[i] + tokens[i + 1]) in _SENSITIVE_STRUCTURED_KEY_PAIRS:
            return True
    return False


def sanitize_structured_value(value: Any, *, depth: int = 0) -> Any:
    """Recursively sanitize structured JSON data (e.g. ``result.analysis``) without leaking secrets/URLs."""
    if depth > 12:
        return None
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return sanitize_text_preserving_newlines(value, limit=32000)
    if isinstance(value, list):
        return [
            sanitize_structured_value(item, depth=depth + 1)
            for item in value[:_MAX_STRUCTURED_ARRAY_ITEMS]
        ]
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for idx, (k, v) in enumerate(value.items()):
            if idx >= _MAX_STRUCTURED_DICT_KEYS:
                break
            if _is_sensitive_structured_key(k):
                continue
            key_str = sanitize_download_error_text(str(k), limit=120)
            if not key_str or _is_sensitive_structured_key(key_str):
                continue
            out[key_str] = sanitize_structured_value(v, depth=depth + 1)
        return out
    return sanitize_download_error_text(value, limit=500)


def extract_safe_receipt_fields(
    submit_receipt: dict[str, Any] | None,
    *,
    include_poll_url: bool = False,
) -> dict[str, str]:
    if not isinstance(submit_receipt, dict):
        return {}
    out: dict[str, str] = {}
    for key in _SAFE_RECEIPT_ID_KEYS:
        val = submit_receipt.get(key)
        if isinstance(val, str):
            clean = val.strip()
            if (
                clean
                and len(clean) <= 128
                and not any(ord(c) < 32 or ord(c) == 127 for c in clean)
                and "://" not in clean
            ):
                out[key] = clean
    for key in _SAFE_RECEIPT_RELATIVE_URL_KEYS:
        val = submit_receipt.get(key)
        if isinstance(val, str):
            clean = val.strip()
            if (
                clean.startswith("/api/v2/game-designer/")
                and len(clean) <= 256
                and "?" not in clean
                and ".." not in clean
                and "\\" not in clean
                and not any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in clean)
            ):
                out[key] = clean
    if include_poll_url:
        raw_poll = submit_receipt.get("poll_url")
        if isinstance(raw_poll, str):
            clean_poll = raw_poll.strip()
            if (
                clean_poll.startswith("/api/v2/jobs/")
                and len(clean_poll) <= 256
                and "?" not in clean_poll
                and ".." not in clean_poll
                and "\\" not in clean_poll
                and not any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in clean_poll)
            ):
                out["poll_url"] = clean_poll
    return out


_extract_safe_receipt_fields = extract_safe_receipt_fields


def reskin_delivery(job: dict[str, Any], saved_outputs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Match public action IDs to final outputs, never use metadata as a download source."""
    if job.get("workflow_name") != "pixel_character_reskin":
        return {}
    result = job.get("result")
    meta = result.get("metadata") if isinstance(result, dict) else None
    if not isinstance(meta, dict):
        return {}

    def valid_action(value: Any) -> bool:
        return bool(isinstance(value, str) and value != "appearance_anchor"
                    and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}", value)
                    and not _SENSITIVE_DIAG_TOKEN_PATTERN.search(value))

    rows = meta.get("outputs")
    actions = {}
    ambiguous = set()
    requested = meta.get("action_ids")
    expected = dict.fromkeys(aid for aid in requested if valid_action(aid)) if isinstance(requested, list) else {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or not valid_action(row.get("action_id")):
            continue
        key = row.get("output_key")
        if (isinstance(key, str) and re.fullmatch(r"output_paths:[1-9][0-9]*", key)
                and key != meta.get("anchor_output_key") and row.get("role") != "appearance_anchor"):
            expected[row["action_id"]] = None
            if key in actions:
                ambiguous.add(key)
            actions[key] = row["action_id"]

    delivered = set()
    outputs = saved_outputs if saved_outputs is not None else _extract_v2_downloadable_outputs(job)
    counts = Counter(o["output_key"] for o in outputs)
    for output in outputs:
        key = output["output_key"]
        action = actions.get(key)
        if action and (counts[key] > 1 or action in delivered):
            ambiguous.add(key)
        if action and key not in ambiguous and output.get("media_type") == "image":
            output["action_id"] = action
            delivered.add(action)
    missing = [aid for aid in expected if aid not in delivered]
    report: dict[str, Any] = {"partial_success": meta.get("partial_success") is True or bool(missing)
                              or bool(ambiguous)}
    if missing:
        report["missing_action_ids"] = missing
    if saved_outputs is None:
        report["action_ids"] = [o["action_id"] for o in outputs if "action_id" in o]
    return report


def _build_sanitized_manifest(
    *,
    job_id: str,
    status_val: str,
    workflow_name: Any,
    saved_outputs: list[dict[str, Any]],
    job_payload: dict[str, Any],
    submit_receipt: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build strictly sanitized local manifest: NEVER raw URLs, signed URLs, or debug payloads."""
    manifest: dict[str, Any] = {
        "job_id": job_id,
        "status": status_val,
        "outputs": saved_outputs,
    }
    if workflow_name:
        manifest["workflow_name"] = str(workflow_name)
    manifest.update(reskin_delivery(job_payload, saved_outputs))

    for rk, rv in _extract_safe_receipt_fields(submit_receipt).items():
        manifest[rk] = rv

    # Preserve strictly allowlisted non-URL structured metadata (e.g. bbox, sprite_names, analysis).
    result = job_payload.get("result")
    if isinstance(result, dict):
        safe_extra: dict[str, Any] = {}
        sprite_names = _sanitize_sprite_names(result.get("sprite_names"))
        if sprite_names:
            safe_extra["sprite_names"] = sprite_names
        safe_bbox = _sanitize_bbox(result.get("bbox"))
        if safe_bbox is not None:
            safe_extra["bbox"] = safe_bbox
        output_mode = result.get("output_mode")
        if isinstance(output_mode, str) and output_mode.strip().lower() in {"text", "json"}:
            clean_mode = output_mode.strip().lower()
            safe_extra["output_mode"] = clean_mode
            manifest["output_mode"] = clean_mode
        if "analysis" in result and result["analysis"] is not None:
            raw_analysis = result["analysis"]
            if isinstance(raw_analysis, str):
                clean_analysis = sanitize_text_preserving_newlines(raw_analysis, limit=32000)
                if clean_analysis:
                    safe_extra["analysis"] = clean_analysis
                    manifest["analysis"] = clean_analysis
            elif isinstance(raw_analysis, (dict, list)):
                clean_structured = sanitize_structured_value(raw_analysis)
                safe_extra["analysis"] = clean_structured
                manifest["analysis"] = clean_structured
        for text_key in ("summary", "text", "lyrics", "style", "title"):
            val = result.get(text_key)
            if isinstance(val, str) and val.strip():
                safe_extra[text_key] = sanitize_text_preserving_newlines(val, limit=16000)
        if str(workflow_name or "").strip() == "image_layer_split":
            raw_meta = result.get("metadata")
            if isinstance(raw_meta, dict):
                def _clean_pos_pair(val: Any) -> list[int] | None:
                    if (
                        isinstance(val, list)
                        and len(val) == 2
                        and all(isinstance(n, int) and not isinstance(n, bool) and n > 0 for n in val)
                    ):
                        return [int(val[0]), int(val[1])]
                    return None

                src_size = _clean_pos_pair(raw_meta.get("source_size"))
                out_size = _clean_pos_pair(raw_meta.get("output_size"))
                if src_size is not None:
                    safe_extra["source_size"] = src_size
                if out_size is not None:
                    safe_extra["output_size"] = out_size
                raw_out_bbox = raw_meta.get("output_bbox")
                if (
                    isinstance(raw_out_bbox, list)
                    and len(raw_out_bbox) == 4
                    and all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in raw_out_bbox)
                    and raw_out_bbox[0] < raw_out_bbox[2]
                    and raw_out_bbox[1] < raw_out_bbox[3]
                    and (src_size is None or (raw_out_bbox[2] <= src_size[0] and raw_out_bbox[3] <= src_size[1]))
                ):
                    safe_extra["output_bbox"] = [int(n) for n in raw_out_bbox]
        if safe_extra:
            manifest["metadata"] = safe_extra
    return manifest


def is_valid_game_source_file(name: str) -> bool:
    path = PurePosixPath(name)
    if any(":" in part or part.rstrip(" .") != part for part in path.parts):
        return False
    return name in _GAME_SOURCE_ROOT_FILES or (
        len(path.parts) >= 2
        and path.parts[0] in ("src", "public")
        and path.suffix.lower() in _GAME_SOURCE_SUFFIXES
        and not any(part.lower() in _GAME_SOURCE_PRIVATE_NAMES or part.startswith(".") for part in path.parts)
    )


def validate_and_save_game_source_zip(content: bytes, destination: Path) -> Path:
    """Validate Game-Dev source ZIP (ZIP-slip, case-insensitive dups, ZIP_STORED, allowlist, size) and save atomically."""
    maximum = 32 * 1024 ** 2 + 2000 * 1200
    if len(content) > maximum:
        raise ValueError("source_export_limit")
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        names: set[str] = set()
        seen_lower: set[str] = set()
        dir_prefixes_lower: set[str] = set()
        total = 0
        for item in archive.infolist():
            name = item.filename
            parts = name.split("/")
            lower_name = name.lower()
            if (
                name in names
                or lower_name in seen_lower
                or not name
                or name.startswith("/")
                or "\\" in name
                or any(part in ("", ".", "..") or ":" in part or part.rstrip(" .") != part for part in parts)
                or any(ord(c) < 32 or ord(c) == 127 for c in name)
                or not is_valid_game_source_file(name)
                or item.compress_type != zipfile.ZIP_STORED
                or (item.external_attr >> 16) & 0o170000 not in (0, 0o100000)
                or item.file_size > 8 * 1024 ** 2
            ):
                raise ValueError("invalid_source_export")
            names.add(name)
            seen_lower.add(lower_name)
            for prefix_idx in range(1, len(parts)):
                dir_prefixes_lower.add("/".join(parts[:prefix_idx]).lower())
            total += item.file_size
        if (
            not names
            or len(names) > 2000
            or total > 32 * 1024 ** 2
            or bool(seen_lower & dir_prefixes_lower)
            or archive.testzip() is not None
        ):
            raise ValueError("invalid_source_export")

    destination.mkdir(parents=True, exist_ok=True)
    filename = destination / f"game-source-{uuid.uuid4().hex}.zip"
    with tempfile.NamedTemporaryFile(dir=destination) as staging:
        staging.write(content)
        staging.flush()
        os.fsync(staging.fileno())
        os.link(staging.name, filename)
    return filename
