"""Shared V2 HTTP client, auth, asset upload, pricing, job polling, and container hooks."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable
from urllib.parse import quote, urlparse, urlsplit

import requests

from api.download import (
    NoDrainRedirectSession,
    download_file,
    extract_response_abort_handles,
    extract_safe_receipt_fields,
    is_authorized_media_url,
    parse_origin,
    prepare_validated_url,
    redact_url_for_diagnostics,
    safe_close_response,
    safe_slug,
    sanitize_diagnostic_text,
    sanitize_download_error_text,
    save_v2_job_outputs,
    validate_zip_archive,
)

_ORIG_CLIENT_REQUESTS_REQUEST = requests.request
_ORIG_CLIENT_REQUESTS_POST = requests.post

MEOWA_CLI_VERSION = "2026.12.18.2"
GAME_ASSETS_SKILL_NAME = "game-assets"
ARTIFACT_POLICY_VERSION = 2
SKILL_UPDATE_URL = "https://github.com/Meowa-AI/meowa-skills"
DEFAULT_API_BASE = "https://api.meowa.ai"
AUTH_HEADER_HOST = "api.meowa.ai"
_LOOPBACK_API_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
DEFAULT_TIMEOUT = 60
DEFAULT_WAIT_TIMEOUT = 900
_SYNC_EXPORT_TOTAL_DEADLINE_SECONDS = 300.0

_DEV_AUTH_PREFIX = "x-dev-key:"
_TERMINAL_STATUSES = frozenset({"success", "succeeded", "completed", "failure", "failed", "cancelled", "error"})
_SUCCESS_STATUSES = frozenset({"success", "succeeded", "completed"})
_ASSET_ID_PATTERN = re.compile(r"^(?:pfile|asset|media|uifile|input|spimp)_[A-Za-z0-9_-]{1,120}$")
_VERSION_HEADER_PATTERN = re.compile(r"^\d{4}\.\d{2}\.\d{2}\.\d+$")

_MAX_UPLOAD_BYTES_DEFAULT = 80 * 1024 * 1024
_MAX_UPLOAD_BYTES_BY_KIND: dict[str, int] = {
    "image": 80 * 1024 * 1024,
    "video": 80 * 1024 * 1024,
    "audio": 50 * 1024 * 1024,
    "spine": 50 * 1024 * 1024,
}
_AUDIO_FILE_SUFFIXES = frozenset({".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac", ".opus", ".wma", ".aiff"})
_VIDEO_FILE_SUFFIXES = frozenset({".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi", ".ogv"})

_MODEL_ALIASES: dict[str, str] = {
    "image-2.5": "image-2.5",
    "image2.5": "image-2.5",
    "image2_5": "image-2.5",
    "image-2": "image-2.5",
    "image2": "image-2.5",
    "image-2.6": "image-2.6",
    "image2.6": "image-2.6",
    "image2_6": "image-2.6",
    "nano-banana": "nano-banana",
    "nanobanana": "nano-banana",
    "nano_banana": "nano-banana",
    # Nano Banana 3 (the legacy web label "nano-banana-3.1-flash" is 2.1 and is not accepted here)
    "nano-banana-3": "nano-banana-3",
    "nanobanana3": "nano-banana-3",
    "nano_banana_3": "nano-banana-3",
}

_LANGUAGE_ALIASES: dict[str, str] = {
    "zh": "zh", "zh-cn": "zh", "zh_cn": "zh", "cn": "zh", "chinese": "zh", "中文": "zh",
    "en": "en", "en-us": "en", "en_us": "en", "en-gb": "en", "english": "en", "英文": "en",
    "ja": "ja", "ja-jp": "ja", "jp": "ja", "japanese": "ja", "日语": "ja",
    "es": "es", "es-es": "es", "spanish": "es",
    "ar": "ar", "arabic": "ar",
    "ko": "ko", "ko-kr": "ko", "korean": "ko",
    "fr": "fr", "french": "fr",
    "de": "de", "german": "de",
    "pt": "pt", "pt-br": "pt", "portuguese": "pt",
    "ru": "ru", "ru-ru": "ru", "russian": "ru",
    "it": "it", "it-it": "it", "italian": "it",
    "auto": "auto",
}

QUOTE_PARAM_KEYS: dict[str, frozenset[str]] = {
    "general-image/generate": frozenset({"model", "quality", "resolution", "generation_speed", "remove_bg_method", "output_format", "gif_size", "frame_count", "reference_asset_ids", "reference_image_count"}),
    "ui/generate": frozenset({"model", "quality", "resolution", "generation_speed", "remove_bg_method", "generation_mode", "source_asset_id", "reference_asset_ids", "style_reference_asset_id", "reference_image_count", "has_canvas_reference"}),
    "ui/smart-split": frozenset({"model", "quality", "resolution", "max_calls", "call_count"}),
    "pixel/template-generate": frozenset({"template_id", "template_config", "direction", "resolution", "remove_bg_method", "generation_speed", "model", "target_count"}),
    "pixel/general-generate": frozenset({"template_id", "aspect_ratio", "view", "model", "remove_bg_method", "generation_speed"}),
    "pixel/asset-pack": frozenset({"view", "resolution", "remove_bg_method"}),
    "pixel/exact-size-generate": frozenset({"width", "height", "resolution", "content_mode", "strong_mode", "remove_bg_method", "model", "generation_speed"}),
    "pixel/pixelate": frozenset(),
    "pixel/character-reskin/template-generate": frozenset({
        "template_id", "resolution", "background_color", "remove_bg_method", "reskin_mode", "action_ids",
    }),
    "pixel/pindou": frozenset({"style_mode", "resolution", "generation_speed", "model"}),
    "hd/template-generate": frozenset({"template_id", "template_config", "direction", "hd_mode", "model", "quality", "resolution", "remove_bg_method", "generation_speed", "reference_asset_ids", "reference_image_count"}),
    "tools/image-edit": frozenset({"style_mode", "strict", "pixelation_method", "multi_pixelation", "remove_bg_method", "model", "quality", "generation_speed", "resolution", "source_asset_id", "reference_asset_ids", "reference_image_count", "region_markup", "reference_markups", "markup_layer_count", "width", "height"}),
    "tools/asset-clone": frozenset({"style_mode", "model", "quality", "resolution", "remove_bg_method", "count", "cell_width", "cell_height", "width", "height"}),
    "tools/asset-upgrade": frozenset({"style_mode", "count", "model", "quality", "resolution", "remove_bg_method", "generation_speed", "width", "height"}),
    "tools/character-multi-view": frozenset({"style_mode", "resolution", "generation_speed", "remove_bg_method", "direction_mode"}),
    "tools/remove-background": frozenset({"style_mode", "remove_bg_method", "media_kind", "frame_count", "frame_width", "frame_height", "remove_bg_batch_size"}),
    "tools/image-seamless-loop": frozenset({"mode", "resolution", "model"}),
    "tools/normal-map": frozenset({"style_mode"}),
    "tools/image-layer-split": frozenset({"style_mode", "resolution", "layer_count"}),
    "tools/image-analysis": frozenset({"quality"}),
    "side-scrolling-map-workbenches/material-board/analyze": frozenset(),
    "maps/flat-texture": frozenset({"self_loop", "tile_size"}),
    "maps/isometric-texture": frozenset({"self_loop", "tile_size"}),
    "maps/flat-tileset": frozenset({"template_id", "tile_size", "terrain_mode", "relief", "remove_bg_method", "generation_speed"}),
    "maps/isometric-tileset": frozenset({"template_id", "terrain_mode", "remove_bg_method", "generation_speed"}),
    "maps/pixel-isometric": frozenset({"mode", "remove_bg_method", "generation_speed"}),
    "maps/pixel-hex": frozenset({"mode", "remove_bg_method", "generation_speed"}),
    "maps/hd-isometric": frozenset({"template_id", "mode", "generation_speed"}),
    "maps/hd-hex": frozenset({"template_id", "mode", "generation_speed"}),
    "maps/pixel-side-scrolling": frozenset({"mode", "target_layers", "only_mid_depth", "layers", "layer_sources", "input_assets", "postprocess", "remove_bg_method", "generation_speed", "loop_midground", "loop_background", "loop_foreground", "loop_only", "layer"}),
    "maps/hd-side-scrolling": frozenset({"mode", "target_layers", "only_mid_depth", "layers", "layer_sources", "input_assets", "generation_speed", "loop_midground", "loop_background", "loop_foreground", "loop_only", "layer"}),
    "maps/image-expand": frozenset({"style_mode", "model", "quality", "resolution", "generation_speed"}),
    "animations/v2/generate": frozenset({"duration_seconds", "quality", "style_mode", "resolution", "remove_bg_method", "remove_bg_batch_size", "high_frame_rate", "local_region", "frame_count", "width", "height"}),
    "animations/v2/omni-reference": frozenset({"duration_seconds", "reference_video_duration_seconds", "style_mode", "resolution", "remove_bg_method", "remove_bg_batch_size", "alpha_mode", "high_frame_rate", "reference_video_count", "reference_image_count", "reference_video_asset_ids", "reference_image_asset_ids", "skeleton_ref_config", "frame_count"}),
    "animations/frame-edit": frozenset({"style_mode", "remove_bg_method", "generation_speed", "resolution", "frame_count", "width", "height"}),
    "animations/v1/generate": frozenset({"engine", "style_mode", "intelligence", "remove_bg_method", "frame_count", "width", "height"}),
    "animations/v1/keyframes": frozenset({"engine", "style_mode", "remove_bg_method", "frame_count", "width", "height"}),
    "animations/v1/remove-background": frozenset({"animation_mode", "intelligence", "style_mode", "remove_bg_method", "frame_count", "width", "height"}),
    "spine/template-generate": frozenset({"template_id", "model", "quality", "resolution", "has_reference", "reference_asset_ids"}),
    "spine/part-edit": frozenset({"model", "quality", "resolution"}),
    "spine/part-replace": frozenset({"remove_bg_method"}),
    "spine/full-reskin": frozenset({"model", "quality", "resolution"}),
    "sfx/generate": frozenset({"duration_seconds", "sound_pack", "variants", "count"}),
    "sfx/library/download": frozenset({"channel", "is_member"}),
    "music/generate": frozenset({"mode", "audio_generate", "demo"}),
    "music/remix": frozenset({"duration_seconds", "source_duration_seconds", "remix_mode"}),
    "tts/generate": frozenset({"text", "text_length", "word_count", "language"}),
    "tts/voice-clone": frozenset({"text", "text_length", "word_count", "language"}),
    "custom-workflows/template-generate": frozenset({"workflow_id", "template_id", "values"}),
    "custom-workflows/spine-reskin": frozenset(),
    "game-designer/runs": frozenset(),
}


def filter_quote_params(operation: str, params: dict[str, Any]) -> dict[str, Any]:
    allowed = QUOTE_PARAM_KEYS.get(operation)
    if operation == "pixel/character-reskin/template-generate" and params.get("template_revision"):
        allowed = allowed | {"template_revision", "source_job_id"}
    if allowed is None:
        filtered = {k: v for k, v in params.items() if v is not None}
    else:
        filtered = {k: v for k, v in params.items() if k in allowed and v is not None}
    # When quote mode supplies explicit reference counts without uploading files,
    # omit empty *_asset_ids lists so server-side pricing respects the counts.
    if "reference_image_count" in filtered and filtered.get("reference_asset_ids") == []:
        filtered.pop("reference_asset_ids", None)
    if "reference_image_count" in filtered and filtered.get("reference_image_asset_ids") == []:
        filtered.pop("reference_image_asset_ids", None)
    if "reference_video_count" in filtered and filtered.get("reference_video_asset_ids") == []:
        filtered.pop("reference_video_asset_ids", None)
    if "has_reference" in filtered and filtered.get("reference_asset_ids") == []:
        filtered.pop("reference_asset_ids", None)
    # Strip synthetic placeholders from quote params when real asset IDs were not supplied.
    for key in ("source_asset_id", "style_reference_asset_id"):
        if filtered.get(key) == "quote-placeholder":
            filtered.pop(key, None)
    return filtered


PaidSubmissionHook = Callable[..., tuple[Any, dict[str, Any]]]
OutputDirHook = Callable[[str | Path, str], Path]

_paid_submission_hook: PaidSubmissionHook | None = None
_output_dir_hook: OutputDirHook | None = None
_version_warning_emitted = False


class CliUsageError(ValueError):
    """Raised on unsupported CLI flag combinations (causes exit code 2 before any I/O)."""


class SkillUpgradeRequiredError(RuntimeError):
    """Raised when the server returns HTTP 426 Upgrade Required."""


class JobWaitTimeoutError(TimeoutError):
    """Raised when waiting for an accepted V2 job times out, preserving sanitized continuation IDs."""

    def __init__(self, message: str, *, payload: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.payload = dict(payload or {})


def _build_wait_timeout_payload(
    *,
    job_id: str,
    submit_receipt: dict[str, Any] | None,
    error_message: str,
) -> dict[str, Any]:
    clean_job_id = str(job_id or "").strip()
    payload: dict[str, Any] = {
        "timed_out": True,
        "error": "wait_timeout",
        "message": sanitize_download_error_text(error_message, limit=300),
        "job_id": clean_job_id,
    }
    receipt_fields = extract_safe_receipt_fields(submit_receipt, include_poll_url=True)
    for key in (
        "project_id",
        "thread_id",
        "accepted_message_id",
        "run_id",
        "stream_url",
        "events_url",
        "poll_url",
    ):
        if key in receipt_fields:
            payload[key] = receipt_fields[key]
    if "poll_url" not in payload and clean_job_id:
        payload["poll_url"] = f"/api/v2/jobs/{quote(clean_job_id, safe='')}"
    if isinstance(submit_receipt, dict):
        wf = str(submit_receipt.get("workflow_name") or "").strip()
        if wf and len(wf) <= 128 and "://" not in wf and not any(ord(c) < 32 or ord(c) == 127 for c in wf):
            payload["workflow_name"] = wf
        st = str(submit_receipt.get("status") or "").strip()
        if st and len(st) <= 64 and "://" not in st and not any(ord(c) < 32 or ord(c) == 127 for c in st):
            payload["status"] = st
    return payload


def _format_wait_timeout_message(base_message: str, payload: dict[str, Any]) -> str:
    base = str(base_message or "").strip() or f"Timed out waiting for job {payload.get('job_id', '')}"
    extras = [
        f"{k}={payload[k]}"
        for k in (
            "project_id",
            "thread_id",
            "accepted_message_id",
            "run_id",
            "stream_url",
            "events_url",
            "poll_url",
        )
        if payload.get(k)
    ]
    if extras:
        return f"{base} ({', '.join(extras)})"
    return base


class MeowaApiError(RuntimeError):
    """Structured error returned by a /api/v2 endpoint."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 0,
        error_code: str = "",
        payload: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = int(status_code)
        self.error_code = str(error_code or "")
        self.payload = dict(payload or {})


def register_paid_submission_hook(hook: PaidSubmissionHook | None) -> None:
    """Register an explicit wrapper invoked ONLY on billable/generation V2 submissions."""
    global _paid_submission_hook
    _paid_submission_hook = hook


def clear_paid_submission_hook() -> None:
    global _paid_submission_hook
    _paid_submission_hook = None


def get_paid_submission_hook() -> PaidSubmissionHook | None:
    return _paid_submission_hook


def register_output_dir_hook(hook: OutputDirHook | None) -> None:
    """Register an explicit output directory resolver hook (e.g. Windows long-path adapter)."""
    global _output_dir_hook
    _output_dir_hook = hook


def clear_output_dir_hook() -> None:
    global _output_dir_hook
    _output_dir_hook = None


def resolve_saved_dir(output_root: str | Path, slug_seed: str) -> Path:
    """Resolve the slug-named output subdirectory under ``output_root``."""
    if _output_dir_hook is not None:
        return Path(_output_dir_hook(output_root, slug_seed))
    return Path(output_root).expanduser() / safe_slug(slug_seed)


# Compatibility alias for container adapters.
_predict_saved_dir = resolve_saved_dir


def is_task_token(token: str) -> bool:
    return str(token or "").strip().startswith("mjob_")


def is_asset_id(value: str | Path | None) -> bool:
    """Return True strictly when ``value`` matches the canonical V2 remote asset ID grammar."""
    raw = str(value or "").strip()
    if not raw:
        return False
    return bool(_ASSET_ID_PATTERN.fullmatch(raw))


def _parse_version_tuple(version: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(version or ""))
    return tuple(int(n) for n in nums) if nums else (0,)


def _extract_latest_version_header(
    response: Any,
    *,
    source_url: str = "",
    api_origin: tuple[str, str, int] | None = None,
) -> str:
    if response is None:
        return ""
    if api_origin is not None:
        effective_url = str(source_url or getattr(response, "url", "") or "").strip()
        if effective_url and parse_origin(effective_url) != api_origin:
            return ""
    headers = getattr(response, "headers", None) or {}
    latest = ""
    if hasattr(headers, "get"):
        latest = str(
            headers.get("X-Meowa-Skill-Latest-Version")
            or headers.get("x-meowa-skill-latest-version")
            or ""
        ).strip()
    if not latest or not _VERSION_HEADER_PATTERN.fullmatch(latest):
        return ""
    return latest


def _check_version_headers(
    response: Any,
    *,
    source_url: str = "",
    api_origin: tuple[str, str, int] | None = None,
) -> None:
    global _version_warning_emitted
    if response is None or _version_warning_emitted:
        return
    latest = _extract_latest_version_header(response, source_url=source_url, api_origin=api_origin)
    if not latest:
        return
    if _parse_version_tuple(latest) > _parse_version_tuple(MEOWA_CLI_VERSION):
        _version_warning_emitted = True
        print(
            f"[WARN] A newer meowa-skills version ({latest}) is available (current: {MEOWA_CLI_VERSION}). "
            "Update the complete skills/game-assets directory from Meowa-AI/meowa-skills.",
            file=sys.stderr,
        )


def _parse_dotenv_value(raw_value: str) -> str:
    """Parse one .env RHS supporting single/double quotes and unquoted trailing # comments."""
    val = raw_value.strip()
    if not val:
        return ""
    if val[0] in {"'", '"'}:
        quote_char = val[0]
        out: list[str] = []
        escaped = False
        for ch in val[1:]:
            if escaped:
                if quote_char == '"':
                    escapes = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
                    out.append(escapes.get(ch, ch))
                else:
                    out.append("\\" + ch)
                escaped = False
                continue
            if ch == "\\" and quote_char == '"':
                escaped = True
                continue
            if ch == quote_char:
                return "".join(out)
            out.append(ch)
        return "".join(out)
    if val.startswith("#"):
        return ""
    # Strip trailing unquoted `# comment` preceded by whitespace.
    return re.split(r"\s+#", val, maxsplit=1)[0].strip()


def _read_dotenv_value(key: str) -> str:
    here = Path(__file__).resolve().parent
    candidate_paths = [
        Path.cwd() / ".env",
        here.parent / ".env",
        here.parent.parent / ".env",
    ]
    seen: set[Path] = set()
    for path in candidate_paths:
        resolved = path.resolve()
        if resolved in seen or not resolved.is_file():
            continue
        seen.add(resolved)
        for line in resolved.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("export") and len(stripped) > 6 and stripped[6].isspace():
                stripped = stripped[6:].lstrip()
            if "=" not in stripped:
                continue
            name, value = stripped.split("=", 1)
            if name.strip() == key:
                return _parse_dotenv_value(value)
    return ""


def _resolve_auth_entry(*, allow_dev_key: bool = False) -> tuple[str, str, str] | None:
    """Resolve (token, source_label, token_kind) from env first, then local .env.

    Generic ``DEV_API_KEY`` is only permitted for explicit loopback targets so unrelated local
    project keys are never transmitted to production ``api.meowa.ai``.
    """
    for env_name in ("MEOWA_API_KEY", "MEOWART_API_KEY"):
        val = os.getenv(env_name, "").strip()
        if val:
            return val, f"env:{env_name}", ("task_token" if is_task_token(val) else "api_key")
    if allow_dev_key:
        dev_env_val = os.getenv("DEV_API_KEY", "").strip()
        if dev_env_val:
            return f"{_DEV_AUTH_PREFIX}{dev_env_val}", "env:DEV_API_KEY", "dev_key"
    for env_name in ("MEOWA_API_KEY", "MEOWART_API_KEY"):
        val = _read_dotenv_value(env_name).strip()
        if val:
            return val, f".env:{env_name}", ("task_token" if is_task_token(val) else "api_key")
    if allow_dev_key:
        dev_dotenv_val = _read_dotenv_value("DEV_API_KEY").strip()
        if dev_dotenv_val:
            return f"{_DEV_AUTH_PREFIX}{dev_dotenv_val}", ".env:DEV_API_KEY", "dev_key"
    return None


def resolve_auth_token(*, allow_dev_key: bool = False) -> str:
    """Resolve auth credential from env first, then local .env (never CLI args, never printed)."""
    entry = _resolve_auth_entry(allow_dev_key=allow_dev_key)
    if entry is not None:
        return entry[0]
    raise ValueError(
        "Meowa authentication is not configured. Set MEOWA_API_KEY (or MEOWART_API_KEY) "
        "in the environment or a Git-ignored .env file."
    )


def describe_auth_source(*, allow_dev_key: bool = False) -> tuple[str, str]:
    """Identify where Meowa credentials come from without ever returning the secret value."""
    entry = _resolve_auth_entry(allow_dev_key=allow_dev_key)
    if entry is None:
        return "missing", "none"
    return entry[1], entry[2]


def resolve_api_base(explicit: str | None = None) -> str:
    raw = str(
        explicit
        or os.getenv("MEOWA_API_BASE")
        or os.getenv("MEOWART_API_BASE")
        or DEFAULT_API_BASE
    ).strip() or DEFAULT_API_BASE
    return normalize_api_base(raw)


def normalize_api_base(api_base: str) -> str:
    raw = str(api_base or DEFAULT_API_BASE).strip() or DEFAULT_API_BASE
    origin = parse_origin(raw)
    if origin is None:
        raise ValueError("invalid Meowa service URL")
    parsed = urlsplit(raw)
    if parsed.query or parsed.fragment or parsed.path not in ("", "/"):
        raise ValueError("invalid Meowa service URL")
    scheme, hostname, _port = origin
    is_production = origin == ("https", AUTH_HEADER_HOST, 443)
    is_loopback_http = scheme == "http" and hostname in _LOOPBACK_API_HOSTS
    if not (is_production or is_loopback_http):
        raise ValueError(
            "the distributed Skill only connects to https://api.meowa.ai "
            "(or an explicitly configured loopback http://127.0.0.1, http://localhost, or http://[::1] base)"
        )
    return raw.rstrip("/")


def base_headers(api_key: str) -> dict[str, str]:
    headers: dict[str, str] = {
        "X-Meowa-Skill-Name": GAME_ASSETS_SKILL_NAME,
        "X-Meowa-Skill-Version": MEOWA_CLI_VERSION,
    }
    token = str(api_key or "").strip()
    if not token:
        return headers
    if token.startswith(_DEV_AUTH_PREFIX):
        headers["X-Dev-Key"] = token.removeprefix(_DEV_AUTH_PREFIX)
    else:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def normalize_model(value: str | None, *, allowed: tuple[str, ...] = ("image-2.5", "image-2.6", "nano-banana")) -> str:
    raw = str(value or "").strip().lower()
    if not raw:
        raise argparse.ArgumentTypeError(f"model must be one of: {', '.join(allowed)}")
    mapped = _MODEL_ALIASES.get(raw)
    if not mapped or mapped not in allowed:
        raise argparse.ArgumentTypeError(f"model must be one of: {', '.join(allowed)}")
    return mapped


def make_model_type(allowed: tuple[str, ...]) -> Callable[[str], str]:
    def _parse(value: str) -> str:
        return normalize_model(value, allowed=allowed)
    return _parse


def normalize_language(value: str | None, *, default: str = "zh") -> str:
    raw = str(value or "").strip()
    if not raw:
        return default
    return _LANGUAGE_ALIASES.get(raw.lower(), raw.lower())


def parse_json_arg(raw: str | None, *, label: str = "JSON") -> Any:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text.startswith("@"):
        path = Path(text[1:]).expanduser()
        if not path.is_file():
            raise ValueError(f"{label} file not found: {path}")
        return json.loads(path.read_text(encoding="utf-8"))
    if not text.startswith(("{", "[", '"')) and Path(text).expanduser().is_file():
        return json.loads(Path(text).expanduser().read_text(encoding="utf-8"))
    try:
        return json.loads(text)
    except ValueError as exc:
        raise ValueError(f"invalid {label}: {exc}") from exc


def parse_coord(raw: str) -> tuple[int, int]:
    cleaned = str(raw or "").strip().strip("()[]")
    parts = [p.strip() for p in cleaned.split(",")]
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("coordinate must be ROW,COL (e.g. 0,1)")
    try:
        return int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise argparse.ArgumentTypeError("coordinate values must be integers") from exc


def add_common_execution_args(
    parser: argparse.ArgumentParser,
    *,
    with_job_controls: bool = True,
    supports_quote: bool | None = None,
) -> None:
    """Attach standard output / execution options to leaf subcommands cleanly."""
    allow_quote = bool(with_job_controls) if supports_quote is None else bool(supports_quote)
    parser.set_defaults(_supports_quote=allow_quote)
    existing = set(parser._option_string_actions.keys())
    if "--api-base" not in existing:
        parser.add_argument("--api-base", default=argparse.SUPPRESS, help=f"API base URL (env MEOWA_API_BASE / MEOWART_API_BASE, default: {DEFAULT_API_BASE}).")
    if "--timeout" not in existing:
        parser.add_argument("--timeout", type=int, default=argparse.SUPPRESS, help=f"HTTP request timeout seconds (default: {DEFAULT_TIMEOUT}).")
    if "--output-dir" not in existing:
        parser.add_argument("--output-dir", default=argparse.SUPPRESS, help="Output directory for downloaded deliverables.")
    if "--out" not in existing:
        parser.add_argument("--out", default=argparse.SUPPRESS, help="Output file path (single-file commands) or directory.")
    if "--json" not in existing:
        parser.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Emit compact JSON output only.")
    if "--project-id" not in existing:
        parser.add_argument("--project-id", default=argparse.SUPPRESS, help="Optional Meowa project ID.")
    if "--thread-id" not in existing:
        parser.add_argument("--thread-id", default=argparse.SUPPRESS, help="Optional Meowa thread ID (requires --project-id).")
    if allow_quote and "--quote" not in existing:
        parser.add_argument("--quote", action="store_true", default=argparse.SUPPRESS, help="Estimate credit cost via /api/v2/pricing/estimate without submitting.")
    if with_job_controls:
        if "--max-credits" not in existing:
            parser.add_argument("--max-credits", type=int, default=argparse.SUPPRESS, help="Reject submission if estimated credits exceed this limit (X-Max-Credits).")
        if "--idempotency-key" not in existing:
            parser.add_argument("--idempotency-key", default=argparse.SUPPRESS, help="Idempotency key (Idempotency-Key / client_operation_id).")
        if "--no-wait" not in existing:
            parser.add_argument("--no-wait", action="store_true", default=argparse.SUPPRESS, help="Submit asynchronously and return the job receipt immediately.")
        if "--wait-timeout" not in existing:
            parser.add_argument("--wait-timeout", type=int, default=argparse.SUPPRESS, help="Maximum seconds to wait for job completion.")


def build_common_job_fields(args: argparse.Namespace) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    project_id = getattr(args, "project_id", None)
    thread_id = getattr(args, "thread_id", None)
    idem = getattr(args, "idempotency_key", None)
    max_credits = getattr(args, "max_credits", None)
    if project_id:
        fields["project_id"] = str(project_id).strip()
    if thread_id:
        fields["thread_id"] = str(thread_id).strip()
    if idem:
        fields["client_operation_id"] = str(idem).strip()
    if max_credits is not None:
        fields["max_credits"] = int(max_credits)
    return fields


def emit_result(payload: Any, *, as_json: bool = False) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def _probe_mp4_duration_seconds(path: Path) -> float | None:
    """Best-effort zero-dependency MP4/MOV duration parser reading top-level moov/mvhd."""
    try:
        with path.open("rb") as fh:
            file_size = path.stat().st_size
            pos = 0
            while pos + 8 <= file_size:
                fh.seek(pos)
                hdr = fh.read(8)
                if len(hdr) < 8:
                    break
                size, box_type = struct.unpack(">I4s", hdr)
                hdr_len = 8
                if size == 1:
                    ext = fh.read(8)
                    if len(ext) < 8:
                        break
                    size = struct.unpack(">Q", ext)[0]
                    hdr_len = 16
                elif size == 0:
                    size = file_size - pos
                if size < hdr_len:
                    break
                if box_type == b"moov":
                    end_moov = min(file_size, pos + size)
                    sub_pos = pos + hdr_len
                    while sub_pos + 8 <= end_moov:
                        fh.seek(sub_pos)
                        shdr = fh.read(8)
                        if len(shdr) < 8:
                            break
                        ssize, stype = struct.unpack(">I4s", shdr)
                        shdr_len = 8
                        if ssize == 1:
                            sext = fh.read(8)
                            if len(sext) < 8:
                                break
                            ssize = struct.unpack(">Q", sext)[0]
                            shdr_len = 16
                        elif ssize == 0:
                            ssize = end_moov - sub_pos
                        if ssize < shdr_len:
                            break
                        if stype == b"mvhd":
                            mvhd = fh.read(min(36, ssize - shdr_len))
                            if len(mvhd) >= 20 and mvhd[0] == 0:
                                timescale, duration = struct.unpack(">II", mvhd[12:20])
                                if timescale > 0 and duration > 0:
                                    return round(duration / timescale, 3)
                            elif len(mvhd) >= 32 and mvhd[0] == 1:
                                timescale, duration = struct.unpack(">IQ", mvhd[20:32])
                                if timescale > 0 and duration > 0:
                                    return round(duration / timescale, 3)
                            return None
                        sub_pos += ssize
                    return None
                pos += size
    except OSError:
        return None
    return None


def _probe_video_with_ffprobe(path: Path) -> dict[str, Any]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return {}
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "format=duration:stream=width,height,nb_frames,avg_frame_rate,duration",
                "-of", "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {}
        data = json.loads(proc.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return {}
    out: dict[str, Any] = {}
    fmt = data.get("format") if isinstance(data, dict) else None
    streams = data.get("streams") if isinstance(data, dict) else None
    stream = streams[0] if isinstance(streams, list) and streams and isinstance(streams[0], dict) else {}
    for candidate in (stream.get("duration"), (fmt or {}).get("duration")):
        if candidate is not None:
            try:
                dur = float(candidate)
                if dur > 0:
                    out["duration_seconds"] = round(dur, 3)
                    break
            except (TypeError, ValueError):
                pass
    for key in ("width", "height"):
        val = stream.get(key)
        if isinstance(val, int) and val > 0:
            out[key] = val
    nb_frames = stream.get("nb_frames")
    if nb_frames is not None:
        try:
            nf = int(nb_frames)
            if nf > 0:
                out["frame_count"] = nf
        except (TypeError, ValueError):
            pass
    if "frame_count" not in out and "duration_seconds" in out:
        fps_raw = str(stream.get("avg_frame_rate") or "")
        if "/" in fps_raw:
            num, den = fps_raw.split("/", 1)
            try:
                fps = float(num) / float(den)
                if fps > 0:
                    out["frame_count"] = max(1, round(out["duration_seconds"] * fps))
            except (TypeError, ValueError, ZeroDivisionError):
                pass
    return out


def probe_local_media(file_path: str | Path) -> dict[str, Any]:
    """Inspect a local image/animation/video file without uploading (for accurate --quote)."""
    path = Path(file_path).expanduser()
    if not path.is_file():
        return {}
    suffix = path.suffix.lower()
    if suffix in _VIDEO_FILE_SUFFIXES:
        info: dict[str, Any] = {"media_kind": "video"}
        info.update(_probe_video_with_ffprobe(path))
        if "duration_seconds" not in info and suffix in {".mp4", ".mov", ".m4v"}:
            mp4_dur = _probe_mp4_duration_seconds(path)
            if mp4_dur is not None:
                info["duration_seconds"] = mp4_dur
        return info

    # Try Pillow for static & animated images (PNG, JPEG, WebP, GIF, BMP, etc.).
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as im:
            width, height = im.size
            n_frames = int(getattr(im, "n_frames", 1) or 1)
            is_animated = bool(getattr(im, "is_animated", False)) or n_frames > 1
            result: dict[str, Any] = {
                "width": int(width),
                "height": int(height),
                "frame_count": max(1, n_frames),
                "media_kind": "animated-image" if is_animated else "static-image",
            }
            if is_animated:
                total_ms = 0.0
                frames_to_scan = min(n_frames, 500)
                for idx in range(frames_to_scan):
                    try:
                        im.seek(idx)
                        im.load()
                        raw_dur = im.info.get("duration")
                        try:
                            dur_ms = float(raw_dur) if raw_dur is not None else 0.0
                        except (TypeError, ValueError):
                            dur_ms = 0.0
                        if dur_ms <= 0.0:
                            dur_ms = 100.0
                        total_ms += max(10.0, dur_ms)
                    except EOFError:
                        break
                if total_ms > 0:
                    result["duration_seconds"] = round(total_ms / 1000.0, 3)
            return result
    except Exception:
        pass

    # Pure-Python PNG / GIF header fallback when Pillow is unavailable.
    try:
        head = path.read_bytes()[:64]
    except OSError:
        return {}
    if len(head) >= 24 and head.startswith(b"\x89PNG\r\n\x1a\n") and head[12:16] == b"IHDR":
        width, height = struct.unpack(">II", head[16:24])
        if width > 0 and height > 0:
            return {"width": width, "height": height, "frame_count": 1, "media_kind": "static-image"}
    if len(head) >= 10 and head[:6] in {b"GIF87a", b"GIF89a"}:
        width, height = struct.unpack("<HH", head[6:10])
        if width > 0 and height > 0:
            return {"width": width, "height": height, "media_kind": "animated-image"}
    return {}


@dataclass
class MeowaClient:
    """Thin, strict /api/v2 HTTP client with transparent asset upload and hardened download."""

    api_base: str = DEFAULT_API_BASE
    api_key: str = ""
    timeout: int = DEFAULT_TIMEOUT
    wait_timeout: int = DEFAULT_WAIT_TIMEOUT
    verify: bool = True
    as_json: bool = False

    def __post_init__(self) -> None:
        self.api_base = normalize_api_base(self.api_base)
        parsed_origin = parse_origin(self.api_base)
        if parsed_origin is None:
            raise ValueError("invalid Meowa service URL")
        self.api_origin: tuple[str, str, int] = parsed_origin
        self._asset_cache: dict[tuple[str, int, int, str, str], str] = {}
        self.last_latest_version: str = ""
        self.suppress_version_warnings: bool = False

    @property
    def is_task_token(self) -> bool:
        self.try_ensure_auth()
        return is_task_token(self.api_key)

    @property
    def auth_host(self) -> str:
        return self.api_origin[1]

    def ensure_auth(self) -> str:
        if not self.api_key:
            self.api_key = resolve_auth_token(allow_dev_key=self.api_origin[1] in _LOOPBACK_API_HOSTS)
        return self.api_key

    def try_ensure_auth(self) -> str:
        """Load configured credentials if available, returning '' cleanly when unconfigured."""
        if not self.api_key:
            try:
                self.api_key = resolve_auth_token(allow_dev_key=self.api_origin[1] in _LOOPBACK_API_HOSTS)
            except ValueError:
                return ""
        return self.api_key

    def build_url(self, path: str) -> str:
        clean = str(path or "").strip()
        if (
            not clean.startswith("/api/v2")
            or clean.startswith("//")
            or "\\" in clean
            or any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in clean)
        ):
            raise ValueError(f"V2 client only permits /api/v2/* paths, got: {clean}")
        full = f"{self.api_base}{clean}"
        if parse_origin(full) != self.api_origin:
            raise ValueError("built URL origin mismatch")
        return full

    def _raw_http_json(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str],
        json_body: Any = None,
        params: dict[str, Any] | None = None,
        files: Any = None,
        data: Any = None,
        timeout: float | None = None,
        verify: bool | None = None,
    ) -> tuple[requests.Response, dict[str, Any]]:
        req_timeout = self.timeout if timeout is None else timeout
        req_verify = self.verify if verify is None else verify
        prepared_url, prepared_origin = prepare_validated_url(url, method=method, params=params)
        if prepared_origin != self.api_origin:
            raise ValueError("refusing API request to mismatched origin")

        if requests.request is _ORIG_CLIENT_REQUESTS_REQUEST:
            req_kwargs: dict[str, Any] = {"headers": headers}
            if files is not None:
                req_kwargs["files"] = files
                if data is not None:
                    req_kwargs["data"] = data
            elif json_body is not None:
                req_kwargs["json"] = json_body
            with NoDrainRedirectSession(loopback=self.api_origin[1] in _LOOPBACK_API_HOSTS) as session:
                prepared_req = session.prepare_request(
                    requests.Request(method.upper(), prepared_url, **req_kwargs)
                )
                if parse_origin(str(prepared_req.url or "")) != self.api_origin:
                    raise ValueError("refusing API request whose transport-prepared origin changed")
                response = session.send_prepared(
                    prepared_req,
                    timeout=req_timeout,
                    verify=req_verify,
                    stream=True,
                )
                try:
                    latest = _extract_latest_version_header(response, source_url=prepared_url, api_origin=self.api_origin)
                    if latest:
                        self.last_latest_version = latest
                    if not self.suppress_version_warnings:
                        _check_version_headers(response, source_url=prepared_url, api_origin=self.api_origin)
                    status_code = int(getattr(response, "status_code", 0) or 0)
                    if 300 <= status_code < 400:
                        return response, {}
                    try:
                        payload = response.json()
                        if not isinstance(payload, dict):
                            payload = {"data": payload}
                    except ValueError:
                        payload = {"detail": sanitize_download_error_text(response.text, limit=300)}
                    return response, payload
                finally:
                    safe_close_response(response)

        kwargs: dict[str, Any] = {
            "headers": headers,
            "params": params,
            "timeout": req_timeout,
            "verify": req_verify,
            "allow_redirects": False,
        }
        if files is not None:
            kwargs["files"] = files
            if data is not None:
                kwargs["data"] = data
        elif json_body is not None:
            kwargs["json"] = json_body
        response = requests.request(method.upper(), url, **kwargs)
        latest = _extract_latest_version_header(response, source_url=prepared_url, api_origin=self.api_origin)
        if latest:
            self.last_latest_version = latest
        if not self.suppress_version_warnings:
            _check_version_headers(response, source_url=prepared_url, api_origin=self.api_origin)
        status_code = int(getattr(response, "status_code", 0) or 0)
        if 300 <= status_code < 400:
            safe_close_response(response)
            return response, {}
        try:
            payload = response.json()
            if not isinstance(payload, dict):
                payload = {"data": payload}
        except ValueError:
            payload = {"detail": sanitize_download_error_text(response.text, limit=300)}
        return response, payload

    def request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        params: dict[str, Any] | None = None,
        files: Any = None,
        data: Any = None,
        extra_headers: dict[str, str] | None = None,
        auth_required: bool = True,
        is_paid_submission: bool = False,
        timeout: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Execute one /api/v2 JSON request.

        ``paid_submission_hook`` is invoked ONLY when ``is_paid_submission=True`` so container
        runners never journal ``POST /api/v2/assets`` or read-only lookups as paid mutations.
        """
        url = self.build_url(path)
        token = self.ensure_auth() if auth_required else self.api_key
        headers = base_headers(token)
        headers["Accept"] = "application/json"
        if extra_headers:
            headers.update(extra_headers)

        if is_paid_submission and _paid_submission_hook is not None:
            response, payload = _paid_submission_hook(
                self._raw_http_json,
                method=method.upper(),
                url=url,
                headers=headers,
                json_body=json_body,
                params=params,
                timeout=self.timeout if timeout is None else timeout,
                verify=self.verify,
            )
        else:
            response, payload = self._raw_http_json(
                method=method.upper(),
                url=url,
                headers=headers,
                json_body=json_body,
                params=params,
                files=files,
                data=data,
                timeout=timeout,
                verify=self.verify,
            )

        status_code = int(getattr(response, "status_code", 0) or 0)
        if 300 <= status_code < 400:
            raise MeowaApiError(
                f"Unexpected HTTP redirect ({status_code}) from API endpoint",
                status_code=status_code,
                error_code="unexpected_redirect",
            )
        if status_code == 426:
            raw_detail = payload.get("detail")
            if isinstance(raw_detail, dict):
                raw_detail = raw_detail.get("message") or raw_detail.get("detail") or ""
            safe_detail = sanitize_download_error_text(raw_detail, limit=240) if isinstance(raw_detail, str) else ""
            raise SkillUpgradeRequiredError(
                safe_detail or "Skill upgrade required. Update meowa-skills and retry."
            )
        if status_code >= 400:
            raw_headers = getattr(response, "headers", None) or {}
            req_id = ""
            if hasattr(raw_headers, "get"):
                req_id = sanitize_download_error_text(
                    raw_headers.get("x-request-id") or raw_headers.get("X-Request-Id") or payload.get("request_id") or "",
                    limit=128,
                )
            error_code = str(payload.get("error_code") or payload.get("code") or "")
            detail = payload.get("detail")
            detail_msg = ""
            if isinstance(detail, dict):
                error_code = error_code or str(detail.get("error_code") or detail.get("code") or "")
                cand = detail.get("message") or detail.get("detail")
                if isinstance(cand, str):
                    detail_msg = cand
            elif isinstance(detail, str):
                detail_msg = detail
            elif isinstance(payload.get("message"), str):
                detail_msg = str(payload["message"])
            safe_code = sanitize_download_error_text(error_code, limit=80)
            msg = sanitize_download_error_text(detail_msg or f"HTTP {status_code}", limit=300)
            req_suffix = f" [request_id={req_id}]" if req_id else ""
            raise MeowaApiError(
                f"API request failed ({status_code}{f' {safe_code}' if safe_code else ''}): {msg}{req_suffix}",
                status_code=status_code,
                error_code=safe_code,
                payload=payload,
            )
        return status_code, payload

    # ------------------------------------------------------------------
    # Assets: POST /api/v2/assets, GET /api/v2/assets/{id}, from-output
    # ------------------------------------------------------------------
    def _upload_size_limit(self, path: Path, kind: str | None) -> int:
        if kind and kind in _MAX_UPLOAD_BYTES_BY_KIND:
            return _MAX_UPLOAD_BYTES_BY_KIND[kind]
        suffix = path.suffix.lower()
        if suffix == ".zip":
            return _MAX_UPLOAD_BYTES_BY_KIND["spine"]
        if suffix in _AUDIO_FILE_SUFFIXES:
            return _MAX_UPLOAD_BYTES_BY_KIND["audio"]
        return _MAX_UPLOAD_BYTES_DEFAULT

    def upload_asset(
        self,
        file_path: str | Path,
        *,
        kind: str | None = None,
        project_id: str | None = None,
        wait_ready: bool = True,
    ) -> dict[str, Any]:
        """Upload a local file via POST /api/v2/assets (handling Spine 202 conversion)."""
        resolved = Path(file_path).expanduser().resolve()
        if not resolved.is_file():
            raise ValueError(f"file does not exist: {file_path}")
        size = resolved.stat().st_size
        if size <= 0:
            raise ValueError(f"file is empty: {file_path}")
        limit = self._upload_size_limit(resolved, kind)
        if size > limit:
            raise ValueError(
                f"file exceeds maximum allowed upload size ({limit} bytes): {size} bytes"
            )

        mime_type = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
        form_data: dict[str, str] = {}
        if kind:
            form_data["kind"] = kind
        if project_id:
            form_data["project_id"] = project_id

        with resolved.open("rb") as fh:
            status_code, payload = self.request_json(
                "POST",
                "/api/v2/assets",
                files={"file": (resolved.name, fh, mime_type)},
                data=form_data or None,
                auth_required=True,
                is_paid_submission=False,
            )

        if wait_ready and (status_code == 202 or payload.get("status") == "processing"):
            asset_id = str(payload.get("asset_id") or payload.get("import_id") or "").strip()
            if not asset_id:
                raise MeowaApiError("Asset upload returned processing status without asset_id")
            interval = max(1.0, float(payload.get("poll_interval_seconds") or 3))
            deadline = time.monotonic() + float(self.wait_timeout)
            while True:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out waiting for asset conversion: {asset_id}")
                time.sleep(min(interval, max(0.1, deadline - time.monotonic())))
                _, polled = self.request_json(
                    "GET",
                    f"/api/v2/assets/{quote(asset_id, safe='')}",
                    auth_required=True,
                    is_paid_submission=False,
                )
                state = str(polled.get("status") or "").lower()
                if state == "ready":
                    return polled
                if state == "failed":
                    err_code = sanitize_download_error_text(
                        polled.get("error_code") or "asset_processing_failed",
                        limit=80,
                    )
                    raise MeowaApiError(f"Asset processing failed: {err_code}", error_code=err_code, payload=polled)
        return payload

    def ensure_asset_id(
        self,
        value: str | Path,
        *,
        kind: str | None = None,
        project_id: str | None = None,
    ) -> str:
        """Accept an existing V2 asset ID as-is, or upload a local file once and cache its ID."""
        raw = str(value or "").strip()
        if not raw:
            raise ValueError("asset path or asset_id is required")
        candidate_path = Path(raw).expanduser()
        if is_asset_id(raw) and not candidate_path.is_file():
            return raw
        resolved = candidate_path.resolve()
        if not resolved.is_file():
            raise ValueError(f"asset file not found (and not a recognized V2 asset_id): {raw}")
        stat = resolved.stat()
        cache_key = (str(resolved), stat.st_mtime_ns, stat.st_size, str(kind or ""), str(project_id or ""))
        cached = self._asset_cache.get(cache_key)
        if cached:
            return cached
        uploaded = self.upload_asset(resolved, kind=kind, project_id=project_id, wait_ready=True)
        asset_id = str(uploaded.get("asset_id") or "").strip()
        if not asset_id:
            raise MeowaApiError("POST /api/v2/assets response missing asset_id", payload=uploaded)
        self._asset_cache[cache_key] = asset_id
        return asset_id

    def ensure_asset_ids(
        self,
        values: list[str] | None,
        *,
        kind: str | None = None,
        project_id: str | None = None,
    ) -> list[str]:
        return [
            self.ensure_asset_id(item, kind=kind, project_id=project_id)
            for item in (values or [])
            if str(item or "").strip()
        ]

    def get_asset(self, asset_id: str) -> dict[str, Any]:
        _, payload = self.request_json(
            "GET",
            f"/api/v2/assets/{quote(asset_id.strip(), safe='')}",
            auth_required=True,
            is_paid_submission=False,
        )
        return payload

    def inspect_media_for_quote(self, value: str | Path | None) -> dict[str, Any]:
        """Extract media dimensions/frames/duration locally or via read-only GET /api/v2/assets/{id}."""
        raw = str(value or "").strip()
        if not raw:
            return {}
        candidate_path = Path(raw).expanduser()
        if candidate_path.is_file():
            return probe_local_media(candidate_path)
        if is_asset_id(raw) and self.try_ensure_auth():
            try:
                meta = self.get_asset(raw)
            except (MeowaApiError, requests.RequestException, ValueError):
                return {}
            out: dict[str, Any] = {}
            for key in ("width", "height", "frame_count"):
                val = meta.get(key)
                if isinstance(val, int) and not isinstance(val, bool) and val > 0:
                    out[key] = val
            dur = meta.get("duration_seconds")
            if isinstance(dur, (int, float)) and not isinstance(dur, bool) and dur > 0:
                out["duration_seconds"] = float(dur)
            mtype = str(meta.get("media_type") or "").strip().lower()
            if mtype == "video":
                out["media_kind"] = "video"
            elif mtype == "image":
                out["media_kind"] = "animated-image" if out.get("frame_count", 1) > 1 else "static-image"
            return out
        return {}

    def asset_from_output(
        self,
        job_id: str,
        *,
        output_key: str = "primary",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"job_id": job_id.strip(), "output_key": output_key.strip() or "primary"}
        if project_id:
            body["project_id"] = project_id.strip()
        _, payload = self.request_json(
            "POST",
            "/api/v2/assets/from-output",
            json_body=body,
            auth_required=True,
            is_paid_submission=False,
        )
        return payload

    # ------------------------------------------------------------------
    # Pricing & Quotes
    # ------------------------------------------------------------------
    def get_pricing(self) -> dict[str, Any]:
        _, payload = self.request_json(
            "GET",
            "/api/v2/pricing",
            auth_required=False,
            is_paid_submission=False,
        )
        return payload

    def quote(
        self,
        operation: str,
        params: dict[str, Any] | None = None,
        *,
        auth_required: bool = False,
    ) -> dict[str, Any]:
        if operation not in QUOTE_PARAM_KEYS:
            raise CliUsageError(f"--quote is not supported for operation `{operation}`.")
        filtered = filter_quote_params(operation, params or {})
        effective_auth_required = bool(
            auth_required or operation == "custom-workflows/template-generate"
            or (operation == "pixel/character-reskin/template-generate" and filtered.get("template_revision"))
        )
        if effective_auth_required:
            self.ensure_auth()
        else:
            self.try_ensure_auth()
        _, payload = self.request_json(
            "POST",
            "/api/v2/pricing/estimate",
            json_body={"operation": operation, "params": filtered},
            auth_required=effective_auth_required,
            is_paid_submission=False,
        )
        return payload

    # ------------------------------------------------------------------
    # Jobs: poll / wait / cancel / list
    # ------------------------------------------------------------------
    def get_job(self, job_id: str) -> dict[str, Any]:
        _, payload = self.request_json(
            "GET",
            f"/api/v2/jobs/{quote(job_id.strip(), safe='')}",
            auth_required=True,
            is_paid_submission=False,
        )
        return payload

    def wait_job(self, job_id: str, *, max_wait: int | None = None, poll_timeout: float = 25.0) -> dict[str, Any]:
        """Wait for a job using GET /api/v2/jobs/{id}/wait?timeout=25 with clean fallback."""
        raw_id = job_id.strip()
        clean_id = quote(raw_id, safe="")
        deadline = time.monotonic() + float(self.wait_timeout if max_wait is None else max_wait)
        use_long_poll = True
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                msg = f"Timed out waiting for job {raw_id}. Recover with: meowa.py wait {raw_id}"
                timeout_payload = _build_wait_timeout_payload(
                    job_id=raw_id,
                    submit_receipt=None,
                    error_message=msg,
                )
                raise JobWaitTimeoutError(msg, payload=timeout_payload)
            if use_long_poll:
                step_timeout = max(1.0, min(float(poll_timeout), remaining))
                try:
                    _, payload = self.request_json(
                        "GET",
                        f"/api/v2/jobs/{clean_id}/wait",
                        params={"timeout": round(step_timeout, 1), "poll_interval_ms": 1000},
                        auth_required=True,
                        is_paid_submission=False,
                        timeout=max(self.timeout, step_timeout + 15.0),
                    )
                except MeowaApiError as exc:
                    if exc.status_code in {404, 405, 429}:
                        use_long_poll = False
                        time.sleep(min(2.0, max(0.2, deadline - time.monotonic())))
                        continue
                    raise
            else:
                _, payload = self.request_json(
                    "GET",
                    f"/api/v2/jobs/{clean_id}",
                    auth_required=True,
                    is_paid_submission=False,
                )

            status_val = str(payload.get("status") or "").strip().lower()
            if status_val in _TERMINAL_STATUSES:
                return payload
            if not use_long_poll:
                time.sleep(min(3.0, max(0.2, deadline - time.monotonic())))

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        _, payload = self.request_json(
            "POST",
            f"/api/v2/jobs/{quote(job_id.strip(), safe='')}/cancel",
            auth_required=True,
            is_paid_submission=False,
        )
        return payload

    def list_jobs(
        self,
        *,
        project_id: str | None = None,
        thread_id: str | None = None,
        job_type: str | None = None,
        workflow_name: str | None = None,
        statuses: list[str] | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if project_id:
            params["project_id"] = project_id
        if thread_id:
            params["thread_id"] = thread_id
        if job_type:
            params["job_type"] = job_type
        if workflow_name:
            params["workflow_name"] = workflow_name
        if statuses:
            params["status"] = list(statuses)
        _, payload = self.request_json(
            "GET",
            "/api/v2/jobs",
            params=params,
            auth_required=True,
            is_paid_submission=False,
        )
        return payload

    # ------------------------------------------------------------------
    # Signed Media Access (version=2; NEVER called under mjob_!)
    # ------------------------------------------------------------------
    def resolve_media_url(self, raw_url: str) -> tuple[str, dict[str, str] | None]:
        """Resolve a V2 output URL into (download_url, optional_auth_headers).

        - Resolves configured auth BEFORE checking ``is_task_token``.
        - Under ``mjob_`` task tokens, NEVER calls ``/api/v2/media/access`` — uses the
          inline pre-signed URLs from ``GET /api/v2/jobs/{id}`` directly.
        - Under normal API keys, resolves protected Meowa media paths via
          ``POST /api/v2/media/access`` (``version=2``).
        - Enforces authorized origin allowlist on every returned destination URL.
        """
        url = str(raw_url or "").strip()
        if not url:
            return "", None

        self.try_ensure_auth()
        is_relative = (
            url.startswith("/")
            and not url.startswith("//")
            and "\\" not in url
            and not any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in url)
        )
        parsed = urlparse(url)
        url_origin = None if is_relative else parse_origin(url)
        if not is_relative and url_origin is None:
            raise ValueError("refusing invalid or ambiguous media URL")
        is_api_origin = url_origin == self.api_origin
        is_protected_meowa = is_relative or (is_api_origin and parsed.path.startswith("/api/"))

        if self.is_task_token:
            if is_relative:
                if not url.startswith("/api/"):
                    raise ValueError("refusing unexpected relative media path")
                full = f"{self.api_base}{url}"
                if parse_origin(full) != self.api_origin:
                    raise ValueError("refusing unexpected relative media path")
                return full, base_headers(self.api_key)
            if is_api_origin:
                return url, base_headers(self.api_key)
            if not is_authorized_media_url(url, auth_origin=self.api_origin):
                raise ValueError("refusing unauthorized media download origin")
            return url, None

        if not is_protected_meowa:
            if not is_authorized_media_url(url, auth_origin=self.api_origin):
                raise ValueError("refusing unauthorized media download origin")
            return url, None

        access_target = parsed.path if is_api_origin else url
        if is_api_origin and parsed.query:
            access_target = f"{parsed.path}?{parsed.query}"

        for _ in range(5):
            status_code, payload = self.request_json(
                "POST",
                "/api/v2/media/access",
                json_body={"url": access_target, "version": 2},
                auth_required=True,
                is_paid_submission=False,
            )
            if status_code == 202 or payload.get("status") == "pending":
                time.sleep(2.0)
                continue
            delivery = str(payload.get("delivery") or "").strip().lower()
            if delivery == "proxy":
                full = f"{self.api_base}{url}" if is_relative else url
                if parse_origin(full) != self.api_origin:
                    raise ValueError("refusing unauthorized proxy media origin")
                return full, base_headers(self.ensure_auth())
            for candidate_key in ("url", "url_cn", "fallback_url"):
                signed = str(payload.get(candidate_key) or "").strip()
                if signed and is_authorized_media_url(signed, auth_origin=self.api_origin):
                    return signed, None
            break

        full = f"{self.api_base}{url}" if is_relative else url
        if not is_authorized_media_url(full, auth_origin=self.api_origin):
            raise ValueError("refusing unauthorized media download origin")
        if parse_origin(full) == self.api_origin:
            return full, base_headers(self.ensure_auth())
        return full, None

    # ------------------------------------------------------------------
    # Unified Job Submission + Wait + Download
    # ------------------------------------------------------------------
    def submit_and_run(
        self,
        path: str,
        body: dict[str, Any],
        *,
        args: argparse.Namespace,
        operation: str | None = None,
        quote_params: dict[str, Any] | None = None,
        quote_auth_required: bool = False,
        slug_seed: str = "meowa",
        allow_empty_outputs: bool = False,
        require_ui_package: bool = False,
        is_paid_submission: bool = True,
    ) -> dict[str, Any]:
        """Handle --quote, Idempotency-Key, X-Max-Credits, --no-wait, wait, and safe output save."""
        if getattr(args, "quote", False):
            op = operation or path.removeprefix("/api/v2/").strip("/")
            return self.quote(
                op,
                quote_params if quote_params is not None else body,
                auth_required=quote_auth_required,
            )

        extra_headers: dict[str, str] = {}
        idem = getattr(args, "idempotency_key", None) or body.get("client_operation_id")
        if idem:
            extra_headers["Idempotency-Key"] = str(idem).strip()
        max_credits = getattr(args, "max_credits", None)
        if max_credits is None and body.get("max_credits") is not None:
            max_credits = int(body["max_credits"])
        if max_credits is not None:
            extra_headers["X-Max-Credits"] = str(int(max_credits))

        clean_body = {k: v for k, v in body.items() if v is not None}
        status_code, receipt = self.request_json(
            "POST",
            path,
            json_body=clean_body,
            extra_headers=extra_headers or None,
            auth_required=True,
            is_paid_submission=is_paid_submission,
        )

        # Dry-run returns an immediate pricing/preview JSON response.
        if status_code == 200 and clean_body.get("dry_run"):
            return receipt

        # Immediate synchronous completion with declared final outputs (e.g. anim v1-remove-bg).
        receipt_status = str(receipt.get("status") or "").strip().lower()
        has_sync_outputs = (
            status_code == 200
            and receipt_status in _SUCCESS_STATUSES
            and isinstance(receipt.get("outputs"), list)
            and (len(receipt["outputs"]) > 0 or allow_empty_outputs)
        )
        job_id = str(receipt.get("job_id") or receipt.get("api_job_id") or "").strip()

        if has_sync_outputs:
            if getattr(args, "no_wait", False):
                return receipt
            return self.collect_job_outputs(
                job_id=job_id or "sync",
                args=args,
                slug_seed=slug_seed,
                allow_empty_outputs=allow_empty_outputs,
                require_ui_package=require_ui_package,
                already_polled=receipt,
                submit_receipt=receipt,
                allow_refresh=False,
            )

        if not job_id:
            return receipt

        if not self.as_json:
            print(f"[INFO] job_id={job_id} status={receipt.get('status', 'queued')}", file=sys.stderr)

        if getattr(args, "no_wait", False):
            return receipt

        return self.collect_job_outputs(
            job_id=job_id,
            args=args,
            slug_seed=slug_seed,
            allow_empty_outputs=allow_empty_outputs,
            require_ui_package=require_ui_package,
            submit_receipt=receipt,
        )

    def collect_job_outputs(
        self,
        *,
        job_id: str,
        args: argparse.Namespace,
        slug_seed: str = "",
        allow_empty_outputs: bool = False,
        require_ui_package: bool = False,
        already_polled: dict[str, Any] | None = None,
        submit_receipt: dict[str, Any] | None = None,
        allow_refresh: bool = True,
    ) -> dict[str, Any]:
        """Wait (if needed) and save declared V2 final outputs into output_dir."""
        wait_timeout = getattr(args, "wait_timeout", None)
        try:
            final = already_polled if already_polled is not None else self.wait_job(job_id, max_wait=wait_timeout)
        except (TimeoutError, requests.Timeout) as exc:
            timeout_payload = _build_wait_timeout_payload(
                job_id=job_id,
                submit_receipt=submit_receipt,
                error_message=str(exc),
            )
            raise JobWaitTimeoutError(
                _format_wait_timeout_message(str(exc), timeout_payload),
                payload=timeout_payload,
            ) from exc
        status_val = str(final.get("status") or "").strip().lower()
        if status_val not in _SUCCESS_STATUSES:
            err_msg = sanitize_download_error_text(final.get("error") or final.get("stage") or status_val, limit=300)
            raise MeowaApiError(f"Job {job_id} ended with status={status_val}: {err_msg}", payload=final)

        out_root = getattr(args, "output_dir", None) or getattr(args, "out", None) or "./outputs"
        seed = slug_seed or str(final.get("workflow_name") or final.get("job_type") or "job")
        target_dir = resolve_saved_dir(out_root, f"{seed}-{job_id[:8]}")
        return save_v2_job_outputs(
            job_payload=final,
            output_dir=target_dir,
            resolve_media_url=self.resolve_media_url,
            refresh_job=(lambda: self.get_job(job_id)) if allow_refresh else None,
            auth_origin=self.api_origin,
            timeout=float(self.timeout),
            verify=self.verify,
            allow_empty_outputs=allow_empty_outputs,
            require_ui_package=require_ui_package,
            submit_receipt=submit_receipt,
            on_version_headers=lambda r: _check_version_headers(r, api_origin=self.api_origin),
        )

    def download_binary_post(
        self,
        path: str,
        body: dict[str, Any],
        *,
        target_path: Path,
        allowed_content_types: frozenset[str],
        validate_zip: bool = False,
        zip_kind: str = "generic",
    ) -> dict[str, Any]:
        """Download a synchronous binary POST export with exclusive atomic staging and strict validation."""
        url = self.build_url(path)
        prepared_url, prepared_origin = prepare_validated_url(url, method="POST")
        if prepared_origin != self.api_origin:
            raise ValueError("refusing export request to mismatched origin")
        token = self.ensure_auth()
        headers = base_headers(token)
        clean_body = {k: v for k, v in body.items() if v is not None}
        started = time.monotonic()
        total_deadline = started + max(float(self.timeout), _SYNC_EXPORT_TOTAL_DEADLINE_SECONDS)
        socket_timeout = min(15.0, max(0.001, float(self.timeout)))

        remaining_before = total_deadline - time.monotonic()
        if remaining_before <= 0:
            raise TimeoutError("Export transfer deadline exceeded")
        # Synchronous binary exports (e.g. Spine 4.2/3.8 project & runtime conversion)
        # can legitimately take >60s before the first response byte arrives.
        req_timeout = min(max(float(self.timeout), 180.0), remaining_before)

        session: requests.Session | None = None
        response: Any = None
        timer: threading.Timer | None = None
        partial: Path | None = None
        deadline_triggered = threading.Event()
        try:
            if requests.post is _ORIG_CLIENT_REQUESTS_POST:
                session = NoDrainRedirectSession(loopback=self.api_origin[1] in _LOOPBACK_API_HOSTS)
                prepared_req = session.prepare_request(
                    requests.Request("POST", prepared_url, json=clean_body, headers=headers)
                )
                if parse_origin(str(prepared_req.url or "")) != self.api_origin:
                    raise ValueError("refusing export request whose transport-prepared origin changed")
                response = session.send_prepared(
                    prepared_req,
                    timeout=req_timeout,
                    verify=self.verify,
                    stream=True,
                )
            else:
                response = requests.post(
                    prepared_url,
                    json=clean_body,
                    headers=headers,
                    timeout=req_timeout,
                    verify=self.verify,
                    stream=True,
                    allow_redirects=False,
                )
            _check_version_headers(response, source_url=prepared_url, api_origin=self.api_origin)
            status_code = int(getattr(response, "status_code", 0) or 0)
            if 300 <= status_code < 400:
                raise MeowaApiError(
                    f"Unexpected HTTP redirect ({status_code}) on export request",
                    status_code=status_code,
                    error_code="unexpected_redirect",
                )
            if status_code >= 400:
                raise MeowaApiError(
                    f"Export request failed ({status_code})",
                    status_code=status_code,
                )
            raw_ct = ""
            if hasattr(response.headers, "items"):
                for hk, hv in response.headers.items():
                    if str(hk).strip().lower() == "content-type":
                        raw_ct = str(hv or "")
                        break
            ct = raw_ct.split(";", 1)[0].strip().lower()
            if ct not in allowed_content_types:
                raise ValueError(f"Export returned disallowed content-type: {ct or 'missing'}")

            remaining_body = total_deadline - time.monotonic()
            if remaining_body <= 0:
                raise TimeoutError("Export transfer deadline exceeded")
            raw_socket, abort_fn = extract_response_abort_handles(response)
            if raw_socket is not None:
                try:
                    raw_socket.settimeout(min(socket_timeout, max(0.001, remaining_body)))
                except OSError:
                    pass
            if abort_fn is not None:
                def _on_export_deadline() -> None:
                    deadline_triggered.set()
                    abort_fn()

                timer = threading.Timer(max(0.001, remaining_body), _on_export_deadline)
                timer.daemon = True
                timer.start()

            target_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=target_path.parent,
                prefix=f".{target_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as fh:
                partial = Path(fh.name)
                try:
                    for chunk in response.iter_content(chunk_size=65536):
                        if deadline_triggered.is_set() or time.monotonic() >= total_deadline:
                            raise TimeoutError("Export transfer deadline exceeded")
                        if chunk:
                            fh.write(chunk)
                        if raw_socket is not None:
                            try:
                                raw_socket.settimeout(
                                    min(socket_timeout, max(0.001, total_deadline - time.monotonic()))
                                )
                            except OSError:
                                pass
                except (OSError, requests.RequestException) as stream_exc:
                    if deadline_triggered.is_set() or time.monotonic() >= total_deadline:
                        raise TimeoutError("Export transfer deadline exceeded") from stream_exc
                    raise
                fh.flush()
                os.fsync(fh.fileno())

            if deadline_triggered.is_set() or time.monotonic() >= total_deadline:
                raise TimeoutError("Export transfer deadline exceeded")
            if validate_zip or ct == "application/zip":
                validate_zip_archive(partial, kind=zip_kind)
            if deadline_triggered.is_set() or time.monotonic() >= total_deadline:
                raise TimeoutError("Export transfer deadline exceeded")
            os.replace(partial, target_path)
            partial = None
        finally:
            if timer is not None:
                timer.cancel()
            safe_close_response(response)
            if session is not None:
                session.close()
            if partial is not None:
                try:
                    partial.unlink(missing_ok=True)
                except OSError:
                    pass
        return {"path": str(target_path), "content_type": ct, "byte_size": target_path.stat().st_size}

    def download_public_media(self, urls: list[str], target_path: Path) -> str:
        """Download a public dual-origin HTTPS asset (trying url, url_cn fallback)."""
        last_exc: Exception | None = None
        for url in urls:
            origin = parse_origin(str(url or ""))
            if origin is None or (origin[0] != "https" and origin != self.api_origin):
                continue
            try:
                return download_file(
                    str(url),
                    target_path,
                    timeout=float(self.timeout),
                    verify=self.verify,
                    headers=None,
                    auth_origin=self.api_origin,
                    require_media=True,
                    on_version_headers=lambda r: _check_version_headers(r, api_origin=self.api_origin),
                )
            except (requests.RequestException, ValueError) as exc:
                last_exc = exc
        raise last_exc or ValueError(
            f"no reachable HTTPS media URL ({redact_url_for_diagnostics(urls[0] if urls else '')})"
        )
