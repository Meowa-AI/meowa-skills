"""Unified domestic/overseas route discovery, cross-process cache, circuit breaker, and fallback policy.

Aligned with Meowa Web (`publicMediaUrl.ts` & `accountApiFetch.ts`):
- Reuses account `media_storage_site` (`auto` | `domestic` | `overseas`) and server exit-IP country (`CN` -> `domestic`).
- Never infers route from OS locale, timezone, platform, or registration region.
- Isolates cross-process cache strictly by irreversible SHA-256 digest of the API key; never persists API keys or IPs.
- Restricts credentials exclusively to the two trusted HTTPS API origins (`api.meowa.ai` and `api-cn.meowa.ai`) or explicit loopback.
- Never routes `X-Dev-Key`, `mjob_` task tokens, or explicit `--api-base` / loopback targets through the Hong Kong proxy.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from typing import Any, Callable

import requests

from api.download import atomic_write_text, parse_origin

_ORIG_SESSION_SEND = requests.sessions.Session.send
_ORIG_REQUESTS_REQUEST = requests.request
_ORIG_REQUESTS_GET = requests.get
_ORIG_REQUESTS_POST = requests.post

PRIMARY_API_HOST = "api.meowa.ai"
DOMESTIC_API_HOST = "api-cn.meowa.ai"
PRIMARY_API_BASE = f"https://{PRIMARY_API_HOST}"
DOMESTIC_API_BASE = f"https://{DOMESTIC_API_HOST}"
PRIMARY_API_ORIGIN: tuple[str, str, int] = ("https", PRIMARY_API_HOST, 443)
DOMESTIC_API_ORIGIN: tuple[str, str, int] = ("https", DOMESTIC_API_HOST, 443)
TRUSTED_PRODUCTION_API_ORIGINS: frozenset[tuple[str, str, int]] = frozenset(
    {PRIMARY_API_ORIGIN, DOMESTIC_API_ORIGIN}
)

ROUTING_DISCOVERY_PATH = "/api/v2/account/routing"
MEDIA_STORAGE_PATH = "/api/v2/account/media-storage"

ROUTE_CACHE_TTL_MS = 10 * 60 * 1000
DISCOVERY_FAILURE_RETRY_TTL_MS = 60 * 1000
DOMESTIC_BREAKER_COOLDOWN_MS = 60 * 1000

DOMESTIC_LIGHTWEIGHT_CONNECT_TIMEOUT = 3.5
DOMESTIC_LIGHTWEIGHT_READ_TIMEOUT = 4.0
DOMESTIC_EDGE_CONNECT_TIMEOUT = 4.0
DOMESTIC_MEDIA_ACCESS_READ_TIMEOUT = 5.0
DOMESTIC_DISCOVERY_FALLBACK_TIMEOUT: tuple[float, float] = (5.0, 10.0)

TRANSIENT_GATEWAY_STATUSES: frozenset[int] = frozenset({502, 503, 504})

_VALID_PREFERENCES = frozenset({"auto", "domestic", "overseas"})
_VALID_EFFECTIVE_ROUTES = frozenset({"domestic", "overseas"})

_IDEMPOTENT_STATELESS_POST_PATHS = frozenset(
    {
        "/api/v2/pricing/estimate",
        "/api/v2/spine/full-reskin/estimate",
        "/api/v2/media/access",
        "/api/v2/media/access/batch",
        "/api/v2/assets",
        "/api/v2/assets/from-output",
        "/api/v2/maps/image-expand/export",
        "/api/v2/spine/editor-rebind/export-runtime",
        "/api/v2/spine/editor-rebind/export-project",
    }
)
_IDEMPOTENT_STATELESS_POST_REGEXES = (
    re.compile(r"^/api/v2/pixel/character-reskin/templates/[^/]+/plan$"),
)
_SERVER_IDEMPOTENT_KEYED_POST_PATHS = frozenset(
    {
        "/api/v2/general-image/generate",
        "/api/v2/pixel/template-generate",
        "/api/v2/pixel/general-generate",
        "/api/v2/pixel/asset-pack",
        "/api/v2/pixel/exact-size-generate",
        "/api/v2/pixel/pixelate",
        "/api/v2/pixel/character-reskin/template-generate",
        "/api/v2/pixel/pindou",
        "/api/v2/hd/template-generate",
        "/api/v2/ui/generate",
        "/api/v2/ui/smart-split",
        "/api/v2/tools/image-edit",
        "/api/v2/tools/asset-clone",
        "/api/v2/tools/asset-upgrade",
        "/api/v2/tools/character-multi-view",
        "/api/v2/tools/remove-background",
        "/api/v2/tools/image-seamless-loop",
        "/api/v2/tools/normal-map",
        "/api/v2/tools/image-layer-split",
        "/api/v2/tools/image-analysis",
        "/api/v2/maps/flat-texture",
        "/api/v2/maps/isometric-texture",
        "/api/v2/maps/flat-tileset",
        "/api/v2/maps/isometric-tileset",
        "/api/v2/maps/pixel-isometric",
        "/api/v2/maps/pixel-hex",
        "/api/v2/maps/hd-isometric",
        "/api/v2/maps/hd-hex",
        "/api/v2/maps/pixel-side-scrolling",
        "/api/v2/maps/hd-side-scrolling",
        "/api/v2/maps/image-expand",
        "/api/v2/animations/v2/generate",
        "/api/v2/animations/v2/omni-reference",
        "/api/v2/animations/frame-edit",
        "/api/v2/animations/equipment-split",
        "/api/v2/animations/v1/generate",
        "/api/v2/animations/v1/keyframes",
        "/api/v2/spine/template-generate",
        "/api/v2/spine/part-edit",
        "/api/v2/spine/part-replace",
        "/api/v2/spine/full-reskin",
        "/api/v2/sfx/generate",
        "/api/v2/music/generate",
        "/api/v2/music/remix",
        "/api/v2/tts/generate",
        "/api/v2/tts/voice-clone",
        "/api/v2/custom-workflows/template-generate",
        "/api/v2/custom-workflows/spine-reskin",
        "/api/v2/game-designer/runs",
    }
)
_SERVER_IDEMPOTENT_KEYED_POST_REGEXES = (
    re.compile(r"^/api/v2/animations/v1/jobs/[^/]+/remove-background$"),
    re.compile(r"^/api/v2/sfx/library/.+/download$"),
    re.compile(r"^/api/v2/game-designer/projects/[^/]+/messages/[^/]+/replace$"),
    re.compile(r"^/api/v2/game-dev/projects/[^/]+/turns$"),
)
_CANCEL_JOB_PATH_RE = re.compile(r"^/api/v2/jobs/[^/]+/cancel$")
_WAIT_JOB_PATH_RE = re.compile(r"^/api/v2/jobs/[^/]+/wait$")
_GAME_DEV_SOURCE_EXPORT_RE = re.compile(r"^/api/v2/game-dev/projects/[^/]+/source$")

_IN_MEMORY_CACHE: dict[str, dict[str, Any]] = {}


@dataclass(frozen=True)
class RouteState:
    """Resolved account/network routing snapshot (never holds credentials or raw client IP)."""

    preference: str = "auto"
    country_code: str | None = None
    effective_route: str = "overseas"
    updated_at_ms: int = 0
    expires_at_ms: int = 0
    breaker_until_ms: int = 0
    provisional: bool = False


@dataclass(frozen=True)
class RouteAttemptMeta:
    """Sanitized per-request routing telemetry (safe for diagnostics)."""

    intended_route: str
    actual_route: str
    api_host: str
    fallback: bool
    attempts: int
    latency_ms: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "intended_route": self.intended_route,
            "actual_route": self.actual_route,
            "api_host": self.api_host,
            "fallback": self.fallback,
            "attempts": self.attempts,
            "latency_ms": self.latency_ms,
        }


def normalize_route_preference(value: Any) -> str:
    raw = str(value or "").strip().lower()
    return raw if raw in _VALID_PREFERENCES else "auto"


def normalize_country_code(value: Any) -> str | None:
    raw = str(value or "").strip().upper()
    if len(raw) == 2 and raw.isalpha():
        return raw
    return None


def resolve_effective_route(preference: Any, country_code: Any = None) -> str:
    """Canonical route decision table shared with Meowa Web `isEffectiveDomesticMediaRoute()`."""
    pref = normalize_route_preference(preference)
    if pref == "domestic":
        return "domestic"
    if pref == "overseas":
        return "overseas"
    return "domestic" if normalize_country_code(country_code) == "CN" else "overseas"


def api_base_for_route(effective_route: str) -> str:
    return DOMESTIC_API_BASE if effective_route == "domestic" else PRIMARY_API_BASE


def origin_for_route(effective_route: str) -> tuple[str, str, int]:
    return DOMESTIC_API_ORIGIN if effective_route == "domestic" else PRIMARY_API_ORIGIN


def api_key_cache_digest(api_key: str) -> str:
    token = str(api_key or "").strip()
    if not token:
        return ""
    return hashlib.sha256(f"meowa-routing-v1:{token}".encode("utf-8")).hexdigest()[:32]


def _default_routing_cache_dir() -> Path:
    explicit = os.getenv("MEOWA_ROUTING_CACHE_DIR", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    if os.name == "nt":
        local_app = os.getenv("LOCALAPPDATA", "").strip()
        if local_app:
            return Path(local_app) / "meowa" / "routing"
    elif sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "meowa" / "routing"
    xdg = os.getenv("XDG_CACHE_HOME", "").strip()
    if xdg:
        return Path(xdg).expanduser() / "meowa" / "routing"
    return Path.home() / ".cache" / "meowa" / "routing"


def _ensure_private_cache_dir() -> Path | None:
    candidates = [_default_routing_cache_dir()]
    uid_suffix = str(getattr(os, "getuid", lambda: "user")())
    candidates.append(Path(tempfile.gettempdir()) / f"meowa-routing-{uid_suffix}")
    for directory in candidates:
        try:
            directory.mkdir(parents=True, exist_ok=True)
            if os.name != "nt":
                try:
                    os.chmod(directory, 0o700)
                except OSError:
                    pass
            probe = directory / f".probe-{os.getpid()}.tmp"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return directory
        except OSError:
            continue
    return None


def _cache_file_for_digest(digest: str) -> Path | None:
    if not digest or not re.fullmatch(r"[0-9a-f]{32}", digest):
        return None
    cache_dir = _ensure_private_cache_dir()
    if cache_dir is None:
        return None
    return cache_dir / f"route_{digest}.json"


def load_cached_route_state(api_key: str) -> RouteState | None:
    digest = api_key_cache_digest(api_key)
    if not digest:
        return None
    raw_obj: dict[str, Any] | None = None
    cache_file = _cache_file_for_digest(digest)
    if cache_file is not None and cache_file.is_file():
        try:
            parsed = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                raw_obj = parsed
        except (OSError, ValueError):
            raw_obj = None
    if raw_obj is None:
        mem = _IN_MEMORY_CACHE.get(digest)
        if isinstance(mem, dict):
            raw_obj = dict(mem)
    if not isinstance(raw_obj, dict) or raw_obj.get("schema_version") != 1:
        return None
    pref = str(raw_obj.get("preference") or "")
    eff = str(raw_obj.get("effective_route") or "")
    if pref not in _VALID_PREFERENCES or eff not in _VALID_EFFECTIVE_ROUTES:
        return None
    country = normalize_country_code(raw_obj.get("country_code"))
    try:
        updated_at = int(raw_obj.get("updated_at_ms") or 0)
        expires_at = int(raw_obj.get("expires_at_ms") or 0)
        breaker_until = int(raw_obj.get("breaker_until_ms") or 0)
    except (TypeError, ValueError):
        return None
    return RouteState(
        preference=pref,
        country_code=country,
        effective_route=eff,
        updated_at_ms=updated_at,
        expires_at_ms=expires_at,
        breaker_until_ms=breaker_until,
        provisional=bool(raw_obj.get("provisional", False)),
    )


def save_cached_route_state(api_key: str, state: RouteState) -> None:
    digest = api_key_cache_digest(api_key)
    if not digest:
        return
    record: dict[str, Any] = {
        "schema_version": 1,
        "preference": normalize_route_preference(state.preference),
        "country_code": normalize_country_code(state.country_code),
        "effective_route": "domestic" if state.effective_route == "domestic" else "overseas",
        "updated_at_ms": int(state.updated_at_ms),
        "expires_at_ms": int(state.expires_at_ms),
        "breaker_until_ms": int(state.breaker_until_ms),
    }
    if state.provisional:
        record["provisional"] = True
    _IN_MEMORY_CACHE[digest] = dict(record)
    cache_file = _cache_file_for_digest(digest)
    if cache_file is None:
        return
    try:
        atomic_write_text(cache_file, json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        if os.name != "nt":
            try:
                os.chmod(cache_file, 0o600)
            except OSError:
                pass
    except OSError:
        pass


def clear_in_memory_route_cache() -> None:
    _IN_MEMORY_CACHE.clear()


def should_enable_default_auto_routing(*, explicit_api_base: bool) -> bool:
    """Determine whether CLI default automatic HK routing should activate."""
    if explicit_api_base:
        return False
    env_toggle = os.getenv("MEOWA_AUTO_ROUTE", "").strip().lower()
    if env_toggle in {"0", "false", "off", "no"}:
        return False
    if env_toggle in {"1", "true", "on", "yes"}:
        return True
    if os.getenv("MEOWA_ROUTING_CACHE_DIR", "").strip():
        return True
    return (
        requests.sessions.Session.send is _ORIG_SESSION_SEND
        and requests.request is _ORIG_REQUESTS_REQUEST
        and requests.get is _ORIG_REQUESTS_GET
        and requests.post is _ORIG_REQUESTS_POST
    )


def split_clean_pathname(path: str) -> str:
    raw = str(path or "").strip()
    q = raw.find("?")
    h = raw.find("#")
    cuts = [idx for idx in (q, h) if idx >= 0]
    return raw[: min(cuts)] if cuts else raw


def is_heavy_upload_or_export_path(method: str, pathname: str) -> bool:
    upper = method.upper()
    if upper != "POST":
        return False
    if pathname in {
        "/api/v2/assets",
        "/api/v2/maps/image-expand/export",
        "/api/v2/spine/editor-rebind/export-runtime",
        "/api/v2/spine/editor-rebind/export-project",
    }:
        return True
    return bool(_GAME_DEV_SOURCE_EXPORT_RE.fullmatch(pathname))


def assert_headers_allowed_for_origin(
    headers: dict[str, str] | None,
    target_origin: tuple[str, str, int],
) -> None:
    """Enforce credential boundary: never transmit X-Dev-Key or mjob_ task tokens to api-cn.meowa.ai."""
    if target_origin != DOMESTIC_API_ORIGIN or not headers:
        return
    for hname, hval in headers.items():
        low = str(hname).lower()
        if low == "x-dev-key":
            raise ValueError("refusing X-Dev-Key transmission to domestic proxy origin")
        if low == "authorization" and "mjob_" in str(hval or ""):
            raise ValueError("refusing task-token transmission to domestic proxy origin")


def is_unhandled_edge_proxy_403(response: Any, payload: dict[str, Any]) -> bool:
    """Detect a bare Caddy edge-allowlist 403 (non-JSON body) vs an authoritative backend 403 JSON error."""
    status_code = int(getattr(response, "status_code", 0) or 0)
    if status_code != 403:
        return False
    if payload.get("error_code") or payload.get("code"):
        return False
    headers = getattr(response, "headers", None)
    ct = ""
    if headers is not None and hasattr(headers, "items"):
        for k, v in headers.items():
            if str(k).strip().lower() == "content-type":
                ct = str(v or "").split(";", 1)[0].strip().lower()
                break
    return ct != "application/json"


def is_server_idempotent_keyed_post_path(pathname: str) -> bool:
    if pathname in _SERVER_IDEMPOTENT_KEYED_POST_PATHS:
        return True
    return any(rx.fullmatch(pathname) for rx in _SERVER_IDEMPOTENT_KEYED_POST_REGEXES)


def can_fallback_v2_request(
    method: str,
    path: str,
    *,
    has_idempotency_key: bool = False,
    files_rewindable: bool = True,
) -> bool:
    """Return True strictly when retrying across domestic -> primary origin cannot duplicate mutations or charges."""
    if not files_rewindable:
        return False
    upper = method.upper()
    pathname = split_clean_pathname(path)
    if upper in {"GET", "HEAD", "OPTIONS"}:
        return True
    if upper in {"PUT", "PATCH"}:
        return pathname == MEDIA_STORAGE_PATH
    if upper == "POST":
        if pathname in _IDEMPOTENT_STATELESS_POST_PATHS:
            return True
        if any(rx.fullmatch(pathname) for rx in _IDEMPOTENT_STATELESS_POST_REGEXES):
            return True
        if _CANCEL_JOB_PATH_RE.fullmatch(pathname):
            return True
        if _GAME_DEV_SOURCE_EXPORT_RE.fullmatch(pathname):
            return True
        if has_idempotency_key and is_server_idempotent_keyed_post_path(pathname):
            return True
        return False
    return False


def domestic_attempt_timeout(
    method: str,
    path: str,
    base_timeout: float | tuple[float, float],
) -> tuple[float, float]:
    """Compute (connect_timeout, read_timeout) for an attempt against api-cn.meowa.ai.

    - Lightweight GET/OPTIONS and `/pricing/estimate` / `media-storage` use a 4s read ceiling
      matching Meowa Web `DOMESTIC_ACCOUNT_EDGE_TIMEOUT_MS`.
    - Long-polling `/wait`, job submissions with asset materialization, prompt polishing,
      uploads, and binary exports retain their full read budget while still failing fast (<=4s)
      on dead TCP/TLS handshakes.
    """
    if isinstance(base_timeout, tuple) and len(base_timeout) == 2:
        connect_budget = max(0.05, float(base_timeout[0]))
        read_budget = max(0.05, float(base_timeout[1]))
    else:
        scalar = max(0.05, float(base_timeout))
        connect_budget = scalar
        read_budget = scalar

    upper = method.upper()
    pathname = split_clean_pathname(path)

    if _WAIT_JOB_PATH_RE.fullmatch(pathname):
        return (min(DOMESTIC_EDGE_CONNECT_TIMEOUT, connect_budget), read_budget)

    if is_heavy_upload_or_export_path(upper, pathname):
        return (min(DOMESTIC_EDGE_CONNECT_TIMEOUT, connect_budget), max(read_budget, 180.0))

    if upper in {"GET", "HEAD", "OPTIONS"}:
        return (
            min(DOMESTIC_LIGHTWEIGHT_CONNECT_TIMEOUT, connect_budget),
            min(DOMESTIC_LIGHTWEIGHT_READ_TIMEOUT, read_budget),
        )

    if upper in {"PUT", "PATCH"} and pathname == MEDIA_STORAGE_PATH:
        return (
            min(DOMESTIC_LIGHTWEIGHT_CONNECT_TIMEOUT, connect_budget),
            min(DOMESTIC_LIGHTWEIGHT_READ_TIMEOUT, read_budget),
        )

    if upper == "POST" and (
        pathname in {"/api/v2/pricing/estimate", "/api/v2/spine/full-reskin/estimate"}
        or any(rx.fullmatch(pathname) for rx in _IDEMPOTENT_STATELESS_POST_REGEXES)
    ):
        return (
            min(DOMESTIC_LIGHTWEIGHT_CONNECT_TIMEOUT, connect_budget),
            min(DOMESTIC_LIGHTWEIGHT_READ_TIMEOUT, read_budget),
        )

    if upper == "POST" and pathname in {"/api/v2/media/access", "/api/v2/media/access/batch"}:
        return (
            min(DOMESTIC_LIGHTWEIGHT_CONNECT_TIMEOUT, connect_budget),
            min(DOMESTIC_MEDIA_ACCESS_READ_TIMEOUT, read_budget),
        )

    return (min(DOMESTIC_EDGE_CONNECT_TIMEOUT, connect_budget), read_budget)


def is_lightweight_domestic_probe(method: str, path: str) -> bool:
    """Return True if a read timeout on this request reliably indicates domestic edge degradation."""
    upper = method.upper()
    pathname = split_clean_pathname(path)
    if _WAIT_JOB_PATH_RE.fullmatch(pathname):
        return False
    if upper in {"GET", "HEAD", "OPTIONS"}:
        return True
    if upper in {"PUT", "PATCH"} and pathname == MEDIA_STORAGE_PATH:
        return True
    if upper == "POST" and pathname in {
        "/api/v2/pricing/estimate",
        "/api/v2/media/access",
        "/api/v2/media/access/batch",
    }:
        return True
    return False


def rewind_multipart_files(files: Any) -> bool:
    """Rewind any file handles inside a `requests` `files` mapping before cross-origin retry."""
    if files is None:
        return True
    items: list[Any] = []
    if isinstance(files, dict):
        items = list(files.values())
    elif isinstance(files, (list, tuple)):
        items = [entry[1] if isinstance(entry, (list, tuple)) and len(entry) == 2 else entry for entry in files]
    else:
        return False

    for spec in items:
        file_obj = None
        if hasattr(spec, "read"):
            file_obj = spec
        elif isinstance(spec, (list, tuple)) and len(spec) >= 2 and hasattr(spec[1], "read"):
            file_obj = spec[1]
        if file_obj is not None:
            seek_fn = getattr(file_obj, "seek", None)
            if not callable(seek_fn):
                return False
            try:
                seek_fn(0)
            except OSError:
                return False
    return True


def record_manual_or_header_route_update(
    api_key: str,
    *,
    preference: str,
    effective_route: str | None = None,
    country_code: str | None = None,
    reset_breaker: bool = False,
    now_ms: int | None = None,
) -> RouteState:
    """Persist an updated route preference/effective route and optionally clear the circuit breaker."""
    ts_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    existing = load_cached_route_state(api_key)
    norm_pref = normalize_route_preference(preference)
    merged_country = (
        normalize_country_code(country_code)
        if country_code is not None
        else (existing.country_code if existing is not None else None)
    )
    if effective_route in _VALID_EFFECTIVE_ROUTES:
        resolved_eff = str(effective_route)
        expires_ms = ts_ms + ROUTE_CACHE_TTL_MS
        provisional = False
    elif norm_pref in {"domestic", "overseas"}:
        resolved_eff = norm_pref
        expires_ms = ts_ms + ROUTE_CACHE_TTL_MS
        provisional = False
    elif existing is not None and existing.country_code is not None:
        resolved_eff = resolve_effective_route(norm_pref, existing.country_code)
        expires_ms = ts_ms + ROUTE_CACHE_TTL_MS
        provisional = False
    else:
        # Preference switched to `auto` without known country_code: expire cache so next call probes `/routing`.
        resolved_eff = "overseas"
        expires_ms = 0
        provisional = True

    pref_changed = existing is not None and existing.preference != norm_pref
    breaker_until = (
        0
        if (reset_breaker or pref_changed)
        else (existing.breaker_until_ms if existing is not None else 0)
    )
    new_state = RouteState(
        preference=norm_pref,
        country_code=merged_country,
        effective_route=resolved_eff,
        updated_at_ms=ts_ms,
        expires_at_ms=expires_ms,
        breaker_until_ms=breaker_until,
        provisional=provisional,
    )
    save_cached_route_state(api_key, new_state)
    return new_state


def observe_response_route_headers(
    api_key: str,
    headers: Any,
    *,
    now_ms: int | None = None,
) -> RouteState | None:
    """Passively refresh the 10-minute route cache from trusted Meowa API response headers."""
    if not api_key or not headers or not hasattr(headers, "get"):
        return None
    eff = ""
    pref = ""
    if hasattr(headers, "items"):
        for k, v in headers.items():
            kl = str(k).strip().lower()
            if kl == "x-meowa-effective-route":
                eff = str(v or "").strip().lower()
            elif kl == "x-meowa-route-preference":
                pref = str(v or "").strip().lower()
    if eff not in _VALID_EFFECTIVE_ROUTES or pref not in _VALID_PREFERENCES:
        return None
    return record_manual_or_header_route_update(
        api_key,
        preference=pref,
        effective_route=eff,
        reset_breaker=False,
        now_ms=now_ms,
    )


def mark_domestic_edge_failure(api_key: str, *, now_ms: int | None = None) -> RouteState | None:
    """Open the 60-second domestic edge circuit breaker across CLI invocations."""
    if not api_key:
        return None
    ts_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    existing = load_cached_route_state(api_key)
    breaker_until = ts_ms + DOMESTIC_BREAKER_COOLDOWN_MS
    if existing is not None:
        updated = RouteState(
            preference=existing.preference,
            country_code=existing.country_code,
            effective_route=existing.effective_route,
            updated_at_ms=existing.updated_at_ms,
            expires_at_ms=existing.expires_at_ms,
            breaker_until_ms=max(existing.breaker_until_ms, breaker_until),
            provisional=existing.provisional,
        )
    else:
        updated = RouteState(
            preference="auto",
            country_code=None,
            effective_route="overseas",
            updated_at_ms=ts_ms,
            expires_at_ms=ts_ms + DISCOVERY_FAILURE_RETRY_TTL_MS,
            breaker_until_ms=breaker_until,
            provisional=True,
        )
    save_cached_route_state(api_key, updated)
    return updated


def emit_routing_diagnostics_if_enabled(meta: RouteAttemptMeta) -> None:
    flag = os.getenv("MEOWA_ROUTING_DIAGNOSTICS", "").strip().lower()
    if flag in {"1", "true", "yes", "on"}:
        print(f"[ROUTING] {json.dumps(meta.to_dict(), ensure_ascii=False)}", file=sys.stderr)


def order_public_media_urls(urls: list[str], *, effective_route: str) -> list[str]:
    """Order dual-origin public media URLs so domestic users try domestic CDN/OSS first."""
    cleaned = [str(u or "").strip() for u in urls if str(u or "").strip()]
    if len(cleaned) <= 1:
        return cleaned

    def _is_domestic_url(raw: str) -> bool:
        origin = parse_origin(raw)
        if origin is None:
            return False
        host = origin[1]
        if host == "meowjito.com" or host.endswith(".meowjito.com"):
            return True
        if host.endswith(".aliyuncs.com") and (host.startswith("oss-") or ".oss-" in host):
            return True
        return False

    prefer_domestic = effective_route == "domestic"
    primary_bucket = [u for u in cleaned if _is_domestic_url(u) == prefer_domestic]
    secondary_bucket = [u for u in cleaned if _is_domestic_url(u) != prefer_domestic]
    return [*primary_bucket, *secondary_bucket]


__all__ = [
    "DISCOVERY_FAILURE_RETRY_TTL_MS",
    "DOMESTIC_API_BASE",
    "DOMESTIC_API_HOST",
    "DOMESTIC_API_ORIGIN",
    "DOMESTIC_BREAKER_COOLDOWN_MS",
    "DOMESTIC_DISCOVERY_FALLBACK_TIMEOUT",
    "DOMESTIC_EDGE_CONNECT_TIMEOUT",
    "DOMESTIC_LIGHTWEIGHT_CONNECT_TIMEOUT",
    "DOMESTIC_LIGHTWEIGHT_READ_TIMEOUT",
    "MEDIA_STORAGE_PATH",
    "PRIMARY_API_BASE",
    "PRIMARY_API_HOST",
    "PRIMARY_API_ORIGIN",
    "ROUTE_CACHE_TTL_MS",
    "ROUTING_DISCOVERY_PATH",
    "TRANSIENT_GATEWAY_STATUSES",
    "TRUSTED_PRODUCTION_API_ORIGINS",
    "RouteAttemptMeta",
    "RouteState",
    "api_base_for_route",
    "api_key_cache_digest",
    "assert_headers_allowed_for_origin",
    "can_fallback_v2_request",
    "clear_in_memory_route_cache",
    "domestic_attempt_timeout",
    "emit_routing_diagnostics_if_enabled",
    "is_heavy_upload_or_export_path",
    "is_lightweight_domestic_probe",
    "is_server_idempotent_keyed_post_path",
    "is_unhandled_edge_proxy_403",
    "load_cached_route_state",
    "mark_domestic_edge_failure",
    "normalize_country_code",
    "normalize_route_preference",
    "observe_response_route_headers",
    "order_public_media_urls",
    "origin_for_route",
    "record_manual_or_header_route_update",
    "resolve_effective_route",
    "rewind_multipart_files",
    "save_cached_route_state",
    "should_enable_default_auto_routing",
    "split_clean_pathname",
]
