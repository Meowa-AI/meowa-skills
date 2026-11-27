#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import copy
import base64
from datetime import date, datetime
import hashlib
import io
import json
import math
import mimetypes
import os
import re
import shutil
import stat
import subprocess
import random
import socket
import threading
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Callable
from urllib.parse import quote, urljoin, urlparse

import requests

try:
    from PIL import Image, ImageOps
except ImportError:  # Pillow is required for local image validation and animation routing.
    Image = None
    ImageOps = None

MEOWART_API_CLI_VERSION = "2026.11.29.2"
ARTIFACT_POLICY_VERSION = 1
DEFAULT_API_BASE = "https://api.meowa.ai"
GAME_ASSETS_SKILL_NAME = "game-assets"
GAME_ASSETS_SKILL_NAME_HEADER = "X-Meowa-Skill-Name"
GAME_ASSETS_SKILL_VERSION_HEADER = "X-Meowa-Skill-Version"
GAME_ASSETS_SKILL_LATEST_VERSION_HEADER = "X-Meowa-Skill-Latest-Version"
GAME_ASSETS_UPGRADE_ERROR_CODE = "skill_upgrade_required"
GAME_ASSETS_UPDATE_URL = "https://github.com/Meowa-AI/meowa-skills"
_GAME_ASSETS_RELEASE_VERSION_PATTERN = re.compile(
    r"^([1-9]\d{3})\.(\d{2})\.(\d{2})\.(0|[1-9]\d*)$"
)


class _StoreExplicitArgument(argparse.Action):
    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: Any,
        option_string: str | None = None,
    ) -> None:
        del parser, option_string
        setattr(namespace, self.dest, values)
        setattr(namespace, f"{self.dest}_explicit", True)


_SERVER_SKILL_VERSION_OVERRIDES: dict[str, str] = {}
_OUTDATED_SKILL_VERSIONS: dict[str, str] = {}
_WARNED_OUTDATED_SKILL_ORIGINS: set[str] = set()
DEFAULT_API_KEY_ENV = "MEOWART_API_KEY"
DEFAULT_DEV_KEY_ENV = "DEV_API_KEY"
_DEV_AUTH_PREFIX = "x-dev-key:"
DEFAULT_WORK_DIR = "./meowa-output"
DEFAULT_TIMEOUT = 240
DEFAULT_MAX_WAIT = 900
DEFAULT_POLL_INTERVAL = 3.0
ACTIVE_JOB_STATUSES = {"queued", "pending", "running"}
TERMINAL_JOB_STATUSES = {"success", "failure", "cancelled"}
TERMINAL_ANIMATE_STATUSES = {"success", "completed", "failure", "failed", "cancelled", "canceled"}
SUCCESS_ANIMATE_STATUSES = {"success", "completed"}
LONG_INLINE_DATA_DISPLAY_LIMIT = 240
AUTH_HEADER_HOST = "api.meowa.ai"
MEOWART_ENDPOINT_HINT = (
    "Meowa does not expose /generate or /api/generate. "
    "Use POST /api/pixel-gen for pixel sprites, POST /api/hd-gen for HD assets, "
    "or a documented workflow command for specialized assets."
)
GENERAL_IMAGE_ENDPOINT = "/api/gemini/jobs"
NANO_BANANA_MODEL = "gemini-nano-banana-2.1"
IMAGE_2_MODEL = "gpt-image-2"
GENERATION_MODEL_CHOICES = ("nano-banana", "image-2")
NATIVE_IMAGE2_MODELS = {"image-2.5": "gpt-image-2.5-sunburst", "image-2.6": "gpt-image-2.6-sunburst"}
UI_GENERATION_MODEL_CHOICES = (*GENERATION_MODEL_CHOICES, *NATIVE_IMAGE2_MODELS)
IMAGE2_QUALITY_CHOICES = ("standard", "detailed", "ultimate")
SPINE_AGENT_DEFAULT_TEMPLATE_NAME = (
    "character_template_2head_celestial_librarian"
)
VIDEO_MOTION_MODE_TO_MODEL = {
    "controlled": "doubao-seedance-1-5-pro-251215",
    "complex": "doubao-seedance-2-0-mini-260615",
}
MAP_PRESET_CATALOG_MAX_BYTES = 10 * 1024 * 1024
TEXTURE_REFERENCE_CATALOG_MAX_BYTES = 2 * 1024 * 1024
STANDARD_TEXTURE_SIZE = 64
SPINE_PACKAGE_MAX_BYTES = 50 * 1024 * 1024
SPINE_PACKAGE_MAX_ENTRIES = 512
SPINE_PACKAGE_MAX_UNCOMPRESSED_BYTES = 128 * 1024 * 1024
SPINE_SKELETON_MAX_BYTES = 16 * 1024 * 1024
SPINE_ATLAS_MAX_BYTES = 2 * 1024 * 1024
PIXEL_GENERAL_WORKFLOW_ID = "pixel_gen_general"
PIXEL_UNIVERSAL_TEMPLATE_NAME = "xlarge_4_3"
PIXEL_UNIVERSAL_ASPECT_CONFIG = {
    "4:3": ("xlarge_4_3", "1:1"),
    "3:4": ("xlarge_3_4", "1:1"),
    "1:2": ("xlarge_1_2", "1:1"),
    "2:1": ("xlarge_2_1", "1:1"),
    "2:3": ("xlarge_2_3", "4:3"),
    "3:2": ("xlarge_3_2", "3:4"),
}
MAP_REFERENCE_TYPE_TO_WORKFLOW = {
    "pixel-isometric": "pixel_isometric_gen",
    "pixel-hex-isometric": "pixel_hex_isometric_gen",
    "hd-isometric": "hd_isometric_gen",
    "hd-hex-isometric": "hd_hex_isometric_gen",
    "tileset": "tileset_gen",
}
MAP_REFERENCE_TYPE_LABELS = {
    "pixel-isometric": "Pixel Isometric",
    "pixel-hex-isometric": "Pixel Hex Isometric",
    "hd-isometric": "HD Isometric",
    "hd-hex-isometric": "HD Hex Isometric",
    "tileset": "Tileset",
}
MAP_REFERENCE_LAYOUT_GROUPS = {
    "pixel-isometric": {
        "single": "pixel_64",
        "2x2": "pixel_128_32",
    },
    "pixel-hex-isometric": {
        "single": "pixel_single",
        "2x2": "pixel_tetraploid",
        "7-cell": "pixel_heptaploid",
        "template": "workflow_template",
    },
    "hd-isometric": {
        "single": "hd_single",
        "2x2": "hd_tetraploid",
    },
    "hd-hex-isometric": {
        "single": "hd_single",
        "2x2": "hd_tetraploid",
    },
    "tileset": {
        "template": "tileset_template",
    },
}
MAP_WORKFLOW_ENDPOINTS = {
    "pixel_isometric_gen": "/api/workflows/pixel_isometric_gen/run",
    "pixel_hex_isometric_gen": "/api/workflows/pixel_hex_isometric_gen/run",
    "hd_isometric_gen": "/api/workflows/hd_isometric_gen/run",
    "hd_hex_isometric_gen": "/api/workflows/hd_hex_isometric_gen/run",
}
MAP_WORKFLOW_COMMANDS = {
    "isometric-gen-submit": "pixel_isometric_gen",
    "pixel-isometric-gen-submit": "pixel_isometric_gen",
    "isometric-gen-run": "pixel_isometric_gen",
    "pixel-isometric-gen-run": "pixel_isometric_gen",
    "isometric-gen-poll": "pixel_isometric_gen",
    "pixel-isometric-gen-poll": "pixel_isometric_gen",
    "hex-isometric-gen-submit": "pixel_hex_isometric_gen",
    "pixel-hex-isometric-gen-submit": "pixel_hex_isometric_gen",
    "hex-isometric-gen-run": "pixel_hex_isometric_gen",
    "pixel-hex-isometric-gen-run": "pixel_hex_isometric_gen",
    "hex-isometric-gen-poll": "pixel_hex_isometric_gen",
    "pixel-hex-isometric-gen-poll": "pixel_hex_isometric_gen",
    "hd-isometric-gen-submit": "hd_isometric_gen",
    "hd-isometric-gen-run": "hd_isometric_gen",
    "hd-isometric-gen-poll": "hd_isometric_gen",
    "hd-hex-isometric-gen-submit": "hd_hex_isometric_gen",
    "hd-hex-isometric-gen-run": "hd_hex_isometric_gen",
    "hd-hex-isometric-gen-poll": "hd_hex_isometric_gen",
}
MAP_WORKFLOW_POLL_COMMANDS = {
    command for command in MAP_WORKFLOW_COMMANDS if command.endswith("-poll")
}
CHARACTER_MULTI_VIEW_ENDPOINT = "/api/workflows/character_multi_view_generator/run"
CHARACTER_MULTI_VIEW_SUBMIT_COMMANDS = {
    "character-multi-view-submit",
    "character-8-direction-submit",
    "character-eight-direction-submit",
}
CHARACTER_MULTI_VIEW_RUN_COMMANDS = {
    "character-multi-view-run",
    "character-8-direction-run",
    "character-eight-direction-run",
}
CHARACTER_MULTI_VIEW_POLL_COMMANDS = {
    "character-multi-view-poll",
    "character-8-direction-poll",
    "character-eight-direction-poll",
}
MEOWA_TTS_ENDPOINT = "/api/workflows/meowa_tts/jobs"
# Web "AI polish" button: free, punctuation-only text polish plus an expanded voice description.
MEOWA_TTS_PROMPT_ENDPOINT = "/api/workflows/meowa_tts/prompts"
# Mirrors the web TTS tab: services/soundEffectWorkflowConfig.ts and
# app/workflows/meowa_tts/{backend,pricing}.py. 1 credit per 10 characters, 2 credit minimum;
# English/EN billed per word, up to 200 characters.
MEOWA_TTS_MAX_TEXT_CHARACTERS = 200
MEOWA_TTS_DEFAULT_VOICE_DESCRIPTION = "可爱的小女孩，明亮欢快"
MEOWA_TTS_DEFAULT_LANGUAGE = "Chinese"
MEOWA_TTS_LANGUAGE_CHOICES = [
    "Auto", "Chinese", "English", "Japanese", "Korean", "French",
    "German", "Spanish", "Portuguese", "Russian", "Italian",
]
MEOWA_VOICE_CLONE_ENDPOINT = "/api/workflows/meowa_tts/clone/jobs"
# Mirrors the web Voice Clone tab (soundEffectWorkflowConfig.ts voiceClone) and
# app/workflows/meowa_tts/{backend,reference_audio}.py. Same character pricing as TTS.
MEOWA_VOICE_CLONE_DEFAULT_LANGUAGE = "ZH"
MEOWA_VOICE_CLONE_LANGUAGE_CHOICES = ["ZH", "EN", "JA", "ES", "AR"]
MEOWA_VOICE_CLONE_DEFAULT_EMOTION = ""
MEOWA_VOICE_CLONE_DEFAULT_EMOTION_INTENSITY = 0.5
MEOWA_VOICE_CLONE_EMOTION_INTENSITY_MIN = 0.0
MEOWA_VOICE_CLONE_EMOTION_INTENSITY_MAX = 1.0
MEOWA_VOICE_CLONE_MAX_EMOTION_CHARACTERS = 200
MEOWA_VOICE_CLONE_MAX_REFERENCE_FILES = 5
MEOWA_VOICE_CLONE_MAX_REFERENCE_BYTES = 25 * 1024 * 1024
MEOWA_VOICE_CLONE_REFERENCE_SUFFIXES = frozenset(
    {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".webm", ".mp4"}
)
# `tts-run --language` accepts both product enums; each is translated to the
# canonical value of the mode actually used (description names vs clone codes).
MEOWA_TTS_LANGUAGE_TO_CLONE_CODE = {"Chinese": "ZH", "English": "EN", "Japanese": "JA", "Spanish": "ES"}
MEOWA_TTS_ALL_LANGUAGE_CHOICES = [
    *MEOWA_TTS_LANGUAGE_CHOICES,
    *(code for code in MEOWA_VOICE_CLONE_LANGUAGE_CHOICES if code not in MEOWA_TTS_LANGUAGE_CHOICES),
]


def resolve_meowa_tts_language(language: str, *, clone: bool) -> str:
    """Map a `tts-run --language` value onto the canonical enum of the chosen voice mode."""
    value = str(language or "").strip()
    if clone:
        code = MEOWA_TTS_LANGUAGE_TO_CLONE_CODE.get(value, value)
        if code not in MEOWA_VOICE_CLONE_LANGUAGE_CHOICES:
            raise ValueError(
                "--language with --reference-audio must be one of: "
                + ", ".join(MEOWA_VOICE_CLONE_LANGUAGE_CHOICES)
            )
        return code
    name = next((k for k, v in MEOWA_TTS_LANGUAGE_TO_CLONE_CODE.items() if v == value), value)
    if name not in MEOWA_TTS_LANGUAGE_CHOICES:
        raise ValueError(
            "--language without --reference-audio must be one of: " + ", ".join(MEOWA_TTS_LANGUAGE_CHOICES)
        )
    return name


def normalize_meowa_voice_clone_emotion(value: object) -> str:
    emotion = str(value or "").strip()
    if len(emotion) > MEOWA_VOICE_CLONE_MAX_EMOTION_CHARACTERS:
        raise ValueError(
            f"--emotion must not exceed {MEOWA_VOICE_CLONE_MAX_EMOTION_CHARACTERS} characters "
            f"(got {len(emotion)})"
        )
    return emotion


def normalize_meowa_voice_clone_emotion_intensity(value: object) -> float:
    if value is None or str(value).strip() == "":
        return MEOWA_VOICE_CLONE_DEFAULT_EMOTION_INTENSITY
    try:
        intensity = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("--emotion-intensity must be a number") from exc
    if not math.isfinite(intensity):
        raise ValueError("--emotion-intensity must be a number")
    if intensity < MEOWA_VOICE_CLONE_EMOTION_INTENSITY_MIN or intensity > MEOWA_VOICE_CLONE_EMOTION_INTENSITY_MAX:
        raise ValueError(
            "--emotion-intensity must be between "
            f"{MEOWA_VOICE_CLONE_EMOTION_INTENSITY_MIN:g} and {MEOWA_VOICE_CLONE_EMOTION_INTENSITY_MAX:g}"
        )
    return round(intensity, 2)


def format_meowa_voice_clone_emotion_intensity(value: float) -> str:
    return format(value, "g")


SMART_UI_SPLIT_ENDPOINT = "/api/workflows/ui_package_gen/jobs"
SMART_UI_SPLIT_MODELS = {
    "default": None,
    "image-2": "image2",
    "image-2.5": "image2_5",
    "image-2.6": "image2_6",
    "nano-banana": "nanobanana",
}
UI_GEN_ENDPOINT = "/api/workflows/general_ui_gen/run"
UI_GEN_SUBMIT_COMMANDS = {
    "ui-gen-submit",
    "general-ui-gen-submit",
}
UI_GEN_RUN_COMMANDS = {
    "ui-gen-run",
    "general-ui-gen-run",
}
UI_GEN_POLL_COMMANDS = {
    "ui-gen-poll",
    "general-ui-gen-poll",
}
ONE_CLICK_UPGRADE_ENDPOINT = "/api/workflows/one_click_upgrade/run"
ONE_CLICK_UPGRADE_PROMPTS_ENDPOINT = "/api/workflows/one_click_upgrade/prompts"
CUSTOM_SIZE_PIXEL_GEN_ENDPOINT = "/api/workflows/one_click_pixelate/run"
PROMPT_ONLY_MAX_ATTEMPTS = 3
PROMPT_ONLY_RETRY_DELAY_SECONDS = 5
GAME_DESIGN_MAX_DOCUMENT_BYTES = 300_000


class SkillUpgradeRequiredError(RuntimeError):
    """The service requires a newer game-assets runner."""


class SkillCompatibilityError(RuntimeError):
    """The service response no longer matches this runner's public contract."""


class GameDesignerCreditsExhaustedError(RuntimeError):
    """The next Game Designer planning round cannot be funded."""


def _configure_stdio() -> None:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(line_buffering=True)


def _mime_for_path(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


def _endpoint_hint_for_response(response: requests.Response) -> str:
    path = urlparse(str(response.url)).path.rstrip("/").lower()
    if response.status_code == 404 and path in {"/generate", "/api/generate"}:
        return f" {MEOWART_ENDPOINT_HINT}"
    return ""


def _parse_json_response(response: requests.Response) -> dict[str, Any]:
    content_type = response.headers.get("content-type", "")
    if "application/json" not in content_type.lower():
        body = response.text[:500].strip()
        raise ValueError(
            f"expected JSON response, got {content_type or 'unknown'}: {body}"
            f"{_endpoint_hint_for_response(response)}"
        )
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object, got {type(payload).__name__}")
    return payload


def _parse_release_version(value: str) -> tuple[int, int, int, int] | None:
    match = _GAME_ASSETS_RELEASE_VERSION_PATTERN.fullmatch(str(value or "").strip())
    if match is None:
        return None
    year, month, day, revision = (int(part) for part in match.groups())
    try:
        date(year, month, day)
    except ValueError:
        return None
    return year, month, day, revision


def _skill_version_origin(url: str) -> str:
    parsed = urlparse(str(url or ""))
    if parsed.scheme.lower() != "https" or (parsed.hostname or "").lower() != AUTH_HEADER_HOST:
        return ""
    return f"https://{AUTH_HEADER_HOST}:{parsed.port or 443}"


def _skill_version_headers(compatible_version: str = "") -> dict[str, str]:
    advertised_version = str(compatible_version or "").strip() or MEOWART_API_CLI_VERSION
    return {
        "User-Agent": f"MeowaGameAssets/{MEOWART_API_CLI_VERSION}",
        GAME_ASSETS_SKILL_NAME_HEADER: GAME_ASSETS_SKILL_NAME,
        GAME_ASSETS_SKILL_VERSION_HEADER: advertised_version,
    }


def _request_headers_for_url(
    url: str,
    headers: dict[str, str] | None = None,
    *,
    skill_version_override: str = "",
) -> dict[str, str]:
    merged = dict(headers or {})
    origin = _skill_version_origin(url)
    if origin:
        compatible_version = (
            str(skill_version_override or "").strip()
            or _SERVER_SKILL_VERSION_OVERRIDES.get(origin, "")
        )
        merged.update(_skill_version_headers(compatible_version))
    return merged


def _upgrade_detail(payload: Any) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return None
    detail = payload.get("detail")
    if isinstance(detail, dict) and str(detail.get("code") or "").strip() == GAME_ASSETS_UPGRADE_ERROR_CODE:
        return detail
    if str(payload.get("error_code") or payload.get("code") or "").strip() == GAME_ASSETS_UPGRADE_ERROR_CODE:
        return payload
    return None


def _backward_compatible_server_version(response: Any, *, url: str) -> str:
    if int(getattr(response, "status_code", 0) or 0) != 426 or not _skill_version_origin(url):
        return ""
    try:
        payload = response.json()
    except (requests.RequestException, ValueError, AttributeError):
        return ""
    detail = _upgrade_detail(payload)
    if detail is None:
        return ""
    skill_name = str(detail.get("skill") or "").strip()
    if skill_name and skill_name != GAME_ASSETS_SKILL_NAME:
        return ""
    response_headers = getattr(response, "headers", {}) or {}
    required_version = str(
        detail.get("required_version")
        or response_headers.get(GAME_ASSETS_SKILL_LATEST_VERSION_HEADER)
        or ""
    ).strip()
    installed_release = _parse_release_version(MEOWART_API_CLI_VERSION)
    required_release = _parse_release_version(required_version)
    if (
        installed_release is None
        or required_release is None
        or required_release > installed_release
    ):
        return ""
    return required_version


def _record_latest_skill_version(response: Any, *, url: str) -> None:
    origin = _skill_version_origin(url)
    if not origin:
        return
    response_headers = getattr(response, "headers", {}) or {}
    latest_version = str(
        response_headers.get(GAME_ASSETS_SKILL_LATEST_VERSION_HEADER) or ""
    ).strip()
    installed_release = _parse_release_version(MEOWART_API_CLI_VERSION)
    latest_release = _parse_release_version(latest_version)
    if (
        installed_release is None
        or latest_release is None
        or installed_release >= latest_release
    ):
        return

    observed_version = _OUTDATED_SKILL_VERSIONS.get(origin, "")
    observed_release = _parse_release_version(observed_version)
    if observed_release is None or latest_release > observed_release:
        _OUTDATED_SKILL_VERSIONS[origin] = latest_version
    if origin in _WARNED_OUTDATED_SKILL_ORIGINS:
        return
    _WARNED_OUTDATED_SKILL_ORIGINS.add(origin)
    print(
        "[WARN] Your Meowa game-assets Skill is not the latest version. "
        f"Installed: {MEOWART_API_CLI_VERSION}; latest: {latest_version}. "
        "Updating is recommended, but this command will continue.",
        file=sys.stderr,
    )


def _warn_if_outdated_after_failure() -> None:
    if not _OUTDATED_SKILL_VERSIONS:
        return
    latest_version = max(
        _OUTDATED_SKILL_VERSIONS.values(),
        key=lambda value: _parse_release_version(value) or (0, 0, 0, 0),
    )
    print(
        "[WARN] This error may be caused by the outdated Skill version "
        f"({MEOWART_API_CLI_VERSION}; latest: {latest_version}); "
        f"update the Skill and retry: {GAME_ASSETS_UPDATE_URL}",
        file=sys.stderr,
    )


def _command_exit_code(code: int) -> int:
    if code:
        _warn_if_outdated_after_failure()
    return code


def _request_with_skill_version_compatibility(
    *,
    url: str,
    headers: dict[str, str] | None,
    send: Any,
) -> Any:
    origin = _skill_version_origin(url)
    sent_version = (
        _SERVER_SKILL_VERSION_OVERRIDES.get(origin, MEOWART_API_CLI_VERSION)
        if origin
        else ""
    )
    response = send(
        _request_headers_for_url(
            url,
            headers,
            skill_version_override=sent_version,
        )
    )
    _record_latest_skill_version(response, url=url)
    compatible_version = _backward_compatible_server_version(response, url=url)
    if not compatible_version or compatible_version == sent_version:
        return response

    response = send(
        _request_headers_for_url(
            url,
            headers,
            skill_version_override=compatible_version,
        )
    )
    _record_latest_skill_version(response, url=url)
    if int(getattr(response, "status_code", 0) or 0) != 426:
        _SERVER_SKILL_VERSION_OVERRIDES[origin] = compatible_version
    return response


def _upgrade_required_message(
    *,
    required_version: str,
    update_url: str,
) -> str:
    required = str(required_version or "latest").strip() or "latest"
    source = str(update_url or GAME_ASSETS_UPDATE_URL).strip() or GAME_ASSETS_UPDATE_URL
    return (
        "Your Meowa game-assets Skill must be updated before this request can continue. "
        f"Installed version: {MEOWART_API_CLI_VERSION}; required version: {required}. "
        f"Update the Skill from {source}, copy the complete skills/game-assets directory "
        "into your Codex skills directory, then verify it with "
        "python3 skills/game-assets/meowart_api.py --version. "
        "If a paid job was already submitted, keep the original job ID, list the available "
        "recovery commands with --help, and do not submit the generation again."
    )


def _raise_for_skill_upgrade(response: Any, payload: Any) -> None:
    detail = _upgrade_detail(payload)
    if int(getattr(response, "status_code", 0) or 0) != 426 and detail is None:
        return
    detail = detail or {}
    response_headers = getattr(response, "headers", {}) or {}
    required_version = str(
        detail.get("required_version")
        or response_headers.get(GAME_ASSETS_SKILL_LATEST_VERSION_HEADER)
        or "latest"
    ).strip()
    update_url = str(detail.get("update_url") or GAME_ASSETS_UPDATE_URL).strip()
    raise SkillUpgradeRequiredError(
        _upgrade_required_message(
            required_version=required_version,
            update_url=update_url,
        )
    )


def _compatibility_error(reason: str, *, job_id: str = "") -> SkillCompatibilityError:
    recovery = (
        f" After updating, keep job ID {job_id}, list the available recovery commands "
        "with --help, and do not submit the generation again."
        if str(job_id or "").strip()
        else ""
    )
    return SkillCompatibilityError(
        "The Meowa API response is incompatible with this Skill; check for a Skill update at "
        f"{GAME_ASSETS_UPDATE_URL}. Details: {reason}.{recovery}"
    )


def _validate_job_payload(payload: dict[str, Any], *, expected_job_id: str = "") -> None:
    status = str(payload.get("status") or "").strip().lower()
    if not status:
        raise _compatibility_error("job response is missing status", job_id=expected_job_id)
    known_statuses = ACTIVE_JOB_STATUSES | TERMINAL_JOB_STATUSES | TERMINAL_ANIMATE_STATUSES
    if status not in known_statuses:
        raise _compatibility_error(
            f"job response returned unknown status {status!r}",
            job_id=expected_job_id,
        )

    returned_job_id = str(
        payload.get("job_id") or payload.get("api_job_id") or payload.get("id") or ""
    ).strip()
    if expected_job_id and returned_job_id and returned_job_id != expected_job_id:
        raise _compatibility_error(
            f"job response identity {returned_job_id!r} did not match {expected_job_id!r}",
            job_id=expected_job_id,
        )


def _request_json(
    *,
    method: str,
    url: str,
    headers: dict[str, str],
    timeout: int,
    verify: bool,
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | list[tuple[str, Any]] | None = None,
    files: dict[str, tuple[str, bytes, str]] | list[tuple[str, tuple[str, bytes, str]]] | None = None,
    json_body: dict[str, Any] | None = None,
) -> tuple[requests.Response, dict[str, Any]]:
    response = _request_with_skill_version_compatibility(
        url=url,
        headers=headers,
        send=lambda request_headers: requests.request(
            method=method,
            url=url,
            headers=request_headers,
            params=params,
            data=data,
            files=files,
            json=json_body,
            timeout=timeout,
            verify=verify,
        ),
    )
    try:
        payload = _parse_json_response(response)
        _raise_for_skill_upgrade(response, payload)
        return response, payload
    except ValueError as exc:
        if int(getattr(response, "status_code", 0) or 0) == 426:
            _raise_for_skill_upgrade(response, {})
        hint = _endpoint_hint_for_response(response)
        if hint and hint not in str(exc):
            raise ValueError(f"{exc}{hint}") from exc
        response_status = int(getattr(response, "status_code", 0) or 0)
        response_path = urlparse(str(url)).path.rstrip("/")
        is_job_poll = (
            response_path == "/api/jobs"
            or response_path.startswith("/api/jobs/")
            or response_path in {"/api/pixel-gen/jobs", "/api/hd-gen/jobs"}
        )
        if 200 <= response_status < 300 and is_job_poll:
            raise _compatibility_error(str(exc)) from exc
        raise


def _save_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _format_json_for_display(payload: Any, *, workflow_id: str = "") -> str:
    if workflow_id and isinstance(payload, dict):
        payload = {**payload, "workflow_id": workflow_id}
    display_payload = _sanitize_response_for_local_storage(payload)
    return json.dumps(display_payload, ensure_ascii=False, indent=2)


def _format_public_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _video_model_name(motion_mode: str) -> str:
    normalized = str(motion_mode or "controlled").strip().lower() or "controlled"
    try:
        return VIDEO_MOTION_MODE_TO_MODEL[normalized]
    except KeyError as exc:
        supported = ", ".join(VIDEO_MOTION_MODE_TO_MODEL)
        raise ValueError(f"motion_mode must be one of: {supported}") from exc


def _map_preset_catalog_endpoint(api_base: str) -> str:
    return _normalize_base_url(api_base, "/api/agent-skills/game-assets/map-presets")


def fetch_map_preset_catalog(
    *,
    api_base: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _map_preset_catalog_endpoint(api_base)
    response, payload = _request_json(
        method="GET",
        url=url,
        headers={"Accept": "application/json"},
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    if len(response.content) > MAP_PRESET_CATALOG_MAX_BYTES:
        raise RuntimeError(f"map preset catalog too large: {len(response.content)} bytes")
    presets = payload.get("presets")
    if not isinstance(presets, list):
        raise ValueError("map preset catalog response missing presets list")
    return payload


def _texture_reference_catalog_endpoint(api_base: str) -> str:
    return _normalize_base_url(api_base, "/api/workflows/texture_gen")


def _texture_reference_id(item: dict[str, Any]) -> str:
    item_path = str(item.get("path") or "").strip()
    return f"texture-{hashlib.sha256(item_path.encode('utf-8')).hexdigest()[:16]}"


def fetch_texture_reference_catalog(
    *,
    api_base: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    response, payload = _request_json(
        method="GET",
        url=_texture_reference_catalog_endpoint(api_base),
        headers={"Accept": "application/json"},
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    if len(response.content) > TEXTURE_REFERENCE_CATALOG_MAX_BYTES:
        raise RuntimeError(f"texture reference catalog too large: {len(response.content)} bytes")

    templates = payload.get("templates")
    if not isinstance(templates, list):
        raise ValueError("texture reference catalog response missing templates list")
    default_template = next(
        (
            template
            for template in templates
            if isinstance(template, dict) and str(template.get("template_id") or "") == "default"
        ),
        None,
    )
    if not isinstance(default_template, dict):
        raise ValueError("texture reference catalog response missing the public 64px template")
    catalog = (default_template.get("params") or {}).get("texture_catalog")
    if not isinstance(catalog, dict) or not isinstance(catalog.get("items"), list):
        raise ValueError("texture reference catalog response missing items list")
    return catalog


def _texture_reference_text_blob(item: dict[str, Any]) -> str:
    values: list[Any] = [
        item.get("name"),
        item.get("name_en"),
        item.get("name_zh"),
        item.get("category"),
        item.get("category_zh"),
        *(item.get("color_tags") or []),
        *(item.get("color_tags_zh") or []),
    ]
    return " ".join(str(value) for value in values if value).lower()


def _public_texture_reference(item: dict[str, Any]) -> dict[str, Any]:
    result = {
        "reference_id": _texture_reference_id(item),
        "name": str(item.get("name") or ""),
        "category": str(item.get("category") or ""),
        "dimensions": f"{STANDARD_TEXTURE_SIZE}x{STANDARD_TEXTURE_SIZE}",
    }
    for source_key, public_key in (
        ("name_en", "name_en"),
        ("name_zh", "name_zh"),
        ("category_zh", "category_zh"),
        ("color_tags", "color_tags"),
        ("color_tags_zh", "color_tags_zh"),
    ):
        value = item.get(source_key)
        if value:
            result[public_key] = value
    return result


def _search_texture_reference_catalog(
    catalog: dict[str, Any],
    *,
    query: str = "",
    category: str = "",
    limit: int = 20,
) -> dict[str, Any]:
    normalized_category = str(category or "").strip()
    tokens = _query_tokens(query)
    candidates = [
        item
        for item in catalog.get("items") or []
        if isinstance(item, dict)
        and (not normalized_category or str(item.get("category") or "") == normalized_category)
    ]
    matches = [
        item
        for item in candidates
        if not tokens or all(token in _texture_reference_text_blob(item) for token in tokens)
    ]
    match_mode = "all"
    if tokens and not matches:
        matches = [
            item
            for item in candidates
            if any(token in _texture_reference_text_blob(item) for token in tokens)
        ]
        match_mode = "any-fallback"
    capped_limit = max(int(limit or 20), 1)
    return {
        "texture_size": STANDARD_TEXTURE_SIZE,
        "dimensions": f"{STANDARD_TEXTURE_SIZE}x{STANDARD_TEXTURE_SIZE}",
        "query": query,
        "category": normalized_category,
        "match_mode": match_mode,
        "count": len(matches),
        "matches": [_public_texture_reference(item) for item in matches[:capped_limit]],
    }


def search_texture_references(
    *,
    api_base: str,
    query: str = "",
    category: str = "",
    limit: int = 20,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    catalog = fetch_texture_reference_catalog(api_base=api_base, timeout=timeout, verify=verify)
    return _search_texture_reference_catalog(
        catalog,
        query=query,
        category=category,
        limit=limit,
    )


def public_texture_reference_categories(catalog: dict[str, Any]) -> dict[str, Any]:
    counts: dict[str, dict[str, Any]] = {}
    for item in catalog.get("items") or []:
        if not isinstance(item, dict):
            continue
        category = str(item.get("category") or "").strip()
        if not category:
            continue
        bucket = counts.setdefault(
            category,
            {
                "category": category,
                "category_zh": str(item.get("category_zh") or ""),
                "count": 0,
            },
        )
        bucket["count"] += 1
    return {
        "texture_size": STANDARD_TEXTURE_SIZE,
        "dimensions": f"{STANDARD_TEXTURE_SIZE}x{STANDARD_TEXTURE_SIZE}",
        "count": sum(item["count"] for item in counts.values()),
        "categories": [counts[key] for key in sorted(counts)],
    }


def _require_standard_texture(path: Path, *, label: str) -> None:
    if Image is None:
        raise RuntimeError("Pillow is required for texture validation; run: python3 -m pip install Pillow")
    try:
        with Image.open(path) as image:
            width, height = image.size
            image.verify()
    except Exception as exc:
        raise ValueError(f"{label} must be a valid image: {path}") from exc
    if (width, height) != (STANDARD_TEXTURE_SIZE, STANDARD_TEXTURE_SIZE):
        raise ValueError(
            f"{label} must be exactly {STANDARD_TEXTURE_SIZE}x{STANDARD_TEXTURE_SIZE} pixels; "
            f"got {width}x{height}: {path}"
        )


def download_texture_references(
    *,
    api_base: str,
    reference_ids: list[str] | None = None,
    query: str = "",
    category: str = "",
    limit: int = 20,
    output_dir: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    catalog = fetch_texture_reference_catalog(api_base=api_base, timeout=timeout, verify=verify)
    items = [item for item in catalog.get("items") or [] if isinstance(item, dict)]
    wanted = {str(item).strip() for item in reference_ids or [] if str(item).strip()}
    if wanted:
        selected = [item for item in items if _texture_reference_id(item) in wanted]
        unknown = wanted - {_texture_reference_id(item) for item in selected}
        if unknown:
            raise ValueError(f"unknown texture reference id: {', '.join(sorted(unknown))}")
        public_search = {
            "texture_size": STANDARD_TEXTURE_SIZE,
            "dimensions": f"{STANDARD_TEXTURE_SIZE}x{STANDARD_TEXTURE_SIZE}",
            "count": len(selected),
            "matches": [_public_texture_reference(item) for item in selected],
        }
    else:
        search_payload = _search_texture_reference_catalog(
            catalog,
            query=query,
            category=category,
            limit=limit,
        )
        selected_ids = {item["reference_id"] for item in search_payload["matches"]}
        selected = [item for item in items if _texture_reference_id(item) in selected_ids]
        public_search = search_payload
    if not selected:
        raise RuntimeError("no 64x64 texture reference matched the requested filters")

    target_dir = Path(output_dir).expanduser()
    target_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = target_dir / "texture_reference_search.json"
    _save_json(manifest_path, public_search)
    downloads: list[dict[str, Any]] = [{"type": "json", "path": str(manifest_path)}]
    for index, item in enumerate(selected[: max(int(limit or len(selected)), 1)], start=1):
        source_url = str(item.get("preview_url") or "").strip()
        if not source_url.startswith("https://"):
            raise ValueError(f"texture reference has no secure download URL: {_texture_reference_id(item)}")
        filename = Path(str(item.get("path") or "texture.png")).name
        target_path = target_dir / f"{index:02d}_{_safe_slug(str(item.get('name') or Path(filename).stem))}.png"
        mime_type = _download_file(
            source_url,
            target_path,
            timeout=timeout,
            verify=verify,
            require_media=True,
        )
        try:
            _require_standard_texture(target_path, label="downloaded texture reference")
        except Exception:
            target_path.unlink(missing_ok=True)
            raise
        downloads.append(
            {
                "type": "texture_reference",
                "reference_id": _texture_reference_id(item),
                "mime_type": mime_type,
                "path": str(target_path),
            }
        )
        print(f"[INFO] downloaded={target_path}")
    return public_search, downloads


def _preset_text_blob(preset: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in (
        "id",
        "catalogId",
        "workflowId",
        "workflowName",
        "templateId",
        "templateName",
        "templateDescription",
        "group",
        "filename",
        "label",
        "tileSize",
        "assetKind",
    ):
        value = preset.get(key)
        if value:
            parts.append(str(value))
    for value in preset.get("tags") or []:
        parts.append(str(value))
    metadata = preset.get("metadata")
    if isinstance(metadata, dict):
        for value in metadata.values():
            if value:
                parts.append(str(value))
    return " ".join(parts).lower()


def _query_tokens(query: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", str(query or "").strip().lower())
    return [token for token in normalized.split(" ") if token]


def _map_reference_type_for_workflow(workflow_id: str) -> str:
    normalized = str(workflow_id or "").strip()
    for map_type, candidate_workflow_id in MAP_REFERENCE_TYPE_TO_WORKFLOW.items():
        if normalized == candidate_workflow_id:
            return map_type
    return ""


def _resolve_map_reference_filters(
    *,
    map_type: str = "",
    theme: str = "",
    layout: str = "",
    group: str = "",
) -> tuple[str, str, str]:
    normalized_type = str(map_type or "").strip()
    normalized_theme = str(theme or "").strip()
    normalized_layout = str(layout or "").strip()
    normalized_group = str(group or "").strip()
    workflow_id = MAP_REFERENCE_TYPE_TO_WORKFLOW.get(normalized_type, "")
    if normalized_type and not workflow_id:
        available = ", ".join(MAP_REFERENCE_TYPE_TO_WORKFLOW)
        raise ValueError(f"unsupported map reference type: {normalized_type}; available: {available}")
    if normalized_layout:
        if not normalized_type:
            raise ValueError("--layout requires --type so its meaning is unambiguous")
        resolved_group = MAP_REFERENCE_LAYOUT_GROUPS.get(normalized_type, {}).get(normalized_layout, "")
        if not resolved_group:
            available = ", ".join(MAP_REFERENCE_LAYOUT_GROUPS.get(normalized_type, {}))
            raise ValueError(
                f"unsupported layout {normalized_layout!r} for {normalized_type}; available: {available}"
            )
        if normalized_group and normalized_group != resolved_group:
            raise ValueError(f"--layout {normalized_layout} conflicts with --group {normalized_group}")
        normalized_group = resolved_group
    return workflow_id, normalized_theme, normalized_group


def _preset_matches_filters(
    preset: dict[str, Any],
    *,
    workflow_id: str = "",
    template_id: str = "",
    tile_size: str = "",
    asset_kind: str = "",
    group: str = "",
) -> bool:
    filters = {
        "workflowId": workflow_id,
        "templateId": template_id,
        "tileSize": tile_size,
        "assetKind": asset_kind,
        "group": group,
    }
    for key, raw_expected in filters.items():
        expected = str(raw_expected or "").strip()
        if expected and str(preset.get(key) or "").strip() != expected:
            return False
    return True


def _preset_search_score(preset: dict[str, Any], tokens: list[str]) -> int:
    if not tokens:
        return 0
    score = 0
    weighted_fields = (
        ("templateId", 8),
        ("templateName", 6),
        ("group", 4),
        ("filename", 4),
        ("templateDescription", 3),
        ("label", 3),
    )
    for token in tokens:
        for key, weight in weighted_fields:
            if token in str(preset.get(key) or "").lower():
                score += weight
    return score


def search_map_presets(
    *,
    api_base: str,
    query: str = "",
    workflow_id: str = "",
    template_id: str = "",
    tile_size: str = "",
    asset_kind: str = "",
    group: str = "",
    limit: int = 20,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    catalog = fetch_map_preset_catalog(api_base=api_base, timeout=timeout, verify=verify)
    tokens = _query_tokens(query)
    candidates: list[tuple[dict[str, Any], str]] = []
    for preset in catalog.get("presets") or []:
        if not isinstance(preset, dict):
            continue
        if not _preset_matches_filters(
            preset,
            workflow_id=workflow_id,
            template_id=template_id,
            tile_size=tile_size,
            asset_kind=asset_kind,
            group=group,
        ):
            continue
        text_blob = _preset_text_blob(preset)
        candidates.append((preset, text_blob))

    match_mode = "all"
    selected = [item for item in candidates if not tokens or all(token in item[1] for token in tokens)]
    if tokens and not selected:
        selected = [item for item in candidates if any(token in item[1] for token in tokens)]
        match_mode = "any-fallback"

    matches: list[dict[str, Any]] = []
    for preset, _text_blob in selected:
        enriched = dict(preset)
        enriched["_score"] = _preset_search_score(enriched, tokens)
        matches.append(enriched)

    matches.sort(
        key=lambda item: (
            -int(item.get("_score") or 0),
            str(item.get("workflowId") or ""),
            str(item.get("templateId") or ""),
            str(item.get("group") or ""),
            str(item.get("filename") or ""),
        )
    )
    capped_limit = max(int(limit or 20), 1)
    return {
        "catalogId": catalog.get("catalogId"),
        "version": catalog.get("version"),
        "query": query,
        "filters": {
            "workflowId": workflow_id,
            "templateId": template_id,
            "tileSize": tile_size,
            "assetKind": asset_kind,
            "group": group,
        },
        "matchMode": match_mode,
        "count": len(matches),
        "matches": matches[:capped_limit],
    }


def public_map_reference_categories(catalog: dict[str, Any], *, map_type: str = "") -> dict[str, Any]:
    requested_type = str(map_type or "").strip()
    if requested_type and requested_type not in MAP_REFERENCE_TYPE_TO_WORKFLOW:
        available = ", ".join(MAP_REFERENCE_TYPE_TO_WORKFLOW)
        raise ValueError(f"unsupported map reference type: {requested_type}; available: {available}")

    type_buckets: dict[str, dict[str, Any]] = {}
    for raw_preset in catalog.get("presets") or []:
        if not isinstance(raw_preset, dict):
            continue
        current_type = str(raw_preset.get("catalogId") or "").strip()
        if current_type not in MAP_REFERENCE_TYPE_TO_WORKFLOW:
            current_type = _map_reference_type_for_workflow(str(raw_preset.get("workflowId") or ""))
        if not current_type or (requested_type and current_type != requested_type):
            continue
        bucket = type_buckets.setdefault(
            current_type,
            {
                "type": current_type,
                "name": MAP_REFERENCE_TYPE_LABELS[current_type],
                "count": 0,
                "layouts": {},
                "themes": {},
            },
        )
        bucket["count"] += 1

        raw_group = str(raw_preset.get("group") or "").strip()
        layout = next(
            (
                public_layout
                for public_layout, group_name in MAP_REFERENCE_LAYOUT_GROUPS.get(current_type, {}).items()
                if group_name == raw_group
            ),
            "",
        )
        if layout:
            layout_bucket = bucket["layouts"].setdefault(
                layout,
                {
                    "layout": layout,
                    "tile_size": str(raw_preset.get("tileSize") or ""),
                    "asset_kind": str(raw_preset.get("assetKind") or "reference"),
                    "count": 0,
                },
            )
            layout_bucket["count"] += 1

        theme = str(raw_preset.get("templateId") or "").strip()
        if theme:
            theme_bucket = bucket["themes"].setdefault(
                theme,
                {
                    "theme": theme,
                    "name": str(raw_preset.get("templateName") or theme),
                    "description": str(raw_preset.get("templateDescription") or ""),
                    "count": 0,
                },
            )
            theme_bucket["count"] += 1

    public_types: list[dict[str, Any]] = []
    for current_type in MAP_REFERENCE_TYPE_TO_WORKFLOW:
        bucket = type_buckets.get(current_type)
        if not bucket:
            continue
        public_types.append(
            {
                "type": bucket["type"],
                "name": bucket["name"],
                "count": bucket["count"],
                "layouts": [bucket["layouts"][key] for key in sorted(bucket["layouts"])],
                "themes": [bucket["themes"][key] for key in sorted(bucket["themes"])],
            }
        )
    return {
        "count": sum(item["count"] for item in public_types),
        "types": public_types,
    }


def _public_map_search_payload(payload: dict[str, Any]) -> dict[str, Any]:
    matches: list[dict[str, Any]] = []
    for raw_preset in payload.get("matches") or []:
        if not isinstance(raw_preset, dict):
            continue
        preset_id = str(raw_preset.get("id") or "").strip()
        if not preset_id:
            continue
        public_preset: dict[str, Any] = {
            "preset_id": preset_id,
            "name": str(
                raw_preset.get("label")
                or raw_preset.get("templateName")
                or Path(str(raw_preset.get("filename") or preset_id)).stem
            ),
        }
        map_type = str(raw_preset.get("catalogId") or "").strip()
        if map_type not in MAP_REFERENCE_TYPE_TO_WORKFLOW:
            map_type = _map_reference_type_for_workflow(str(raw_preset.get("workflowId") or ""))
        if map_type:
            public_preset["type"] = map_type
            theme = str(raw_preset.get("templateId") or "").strip()
            if theme:
                public_preset["theme"] = theme
        description = str(raw_preset.get("templateDescription") or "").strip()
        if description:
            public_preset["description"] = description
        for source_key, public_key in (
            ("group", "group"),
            ("tileSize", "tile_size"),
            ("assetKind", "asset_kind"),
        ):
            value = str(raw_preset.get(source_key) or "").strip()
            if value:
                public_preset[public_key] = value
        tags = [str(tag) for tag in raw_preset.get("tags") or [] if str(tag).strip()]
        if tags:
            public_preset["tags"] = tags
        matches.append(public_preset)

    public_filters: dict[str, Any] = {}
    filters = payload.get("filters")
    if isinstance(filters, dict):
        ids = [str(item) for item in filters.get("ids") or [] if str(item).strip()]
        if ids:
            public_filters["preset_ids"] = ids
        filter_type = _map_reference_type_for_workflow(str(filters.get("workflowId") or ""))
        if filter_type:
            public_filters["type"] = filter_type
            filter_theme = str(filters.get("templateId") or "").strip()
            if filter_theme:
                public_filters["theme"] = filter_theme
        for raw_key, public_key in (
            ("tileSize", "tile_size"),
            ("assetKind", "asset_kind"),
            ("group", "group"),
        ):
            value = str(filters.get(raw_key) or "").strip()
            if value:
                public_filters[public_key] = value

    public_payload = {
        "query": str(payload.get("query") or ""),
        "filters": public_filters,
        "count": int(payload.get("count") or len(matches)),
        "matches": matches,
    }
    match_mode = str(payload.get("matchMode") or "").strip()
    if match_mode:
        public_payload["match_mode"] = match_mode
    return public_payload


def _absolute_url(api_base: str, value: str) -> str:
    raw = str(value or "").strip()
    if raw.startswith(("http://", "https://")):
        return raw
    if raw.startswith("/"):
        return _normalize_base_url(api_base, raw)
    return raw


def _preset_download_filename(preset: dict[str, Any], index: int) -> str:
    filename = str(preset.get("filename") or "preset.png").strip() or "preset.png"
    suffix = Path(filename).suffix or ".png"
    stem = _safe_slug(
        "_".join(
            part
            for part in (
                str(preset.get("id") or ""),
                str(preset.get("label") or Path(filename).stem),
            )
            if part
        )
    )
    return f"{index:02d}_{stem}{suffix}"


def download_map_presets(
    *,
    api_base: str,
    query: str = "",
    preset_ids: list[str] | None = None,
    workflow_id: str = "",
    template_id: str = "",
    tile_size: str = "",
    asset_kind: str = "",
    group: str = "",
    limit: int = 20,
    output_dir: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if preset_ids:
        catalog = fetch_map_preset_catalog(api_base=api_base, timeout=timeout, verify=verify)
        wanted = {str(preset_id).strip() for preset_id in preset_ids if str(preset_id).strip()}
        matches = [
            preset for preset in catalog.get("presets") or []
            if isinstance(preset, dict) and str(preset.get("id") or "") in wanted
        ]
        search_payload = {
            "catalogId": catalog.get("catalogId"),
            "version": catalog.get("version"),
            "query": "",
            "filters": {"ids": sorted(wanted)},
            "count": len(matches),
            "matches": matches[: max(int(limit or len(matches) or 1), 1)],
        }
    else:
        search_payload = search_map_presets(
            api_base=api_base,
            query=query,
            workflow_id=workflow_id,
            template_id=template_id,
            tile_size=tile_size,
            asset_kind=asset_kind,
            group=group,
            limit=limit,
            timeout=timeout,
            verify=verify,
        )
        matches = list(search_payload.get("matches") or [])

    if not matches:
        raise RuntimeError("no map preset matched the requested filters")

    target_dir = Path(output_dir).expanduser()
    target_dir.mkdir(parents=True, exist_ok=True)
    public_search_payload = _public_map_search_payload(search_payload)
    _save_json(target_dir / "map_preset_search.json", public_search_payload)

    downloads: list[dict[str, Any]] = [{"type": "json", "path": str(target_dir / "map_preset_search.json")}]
    for index, preset in enumerate(matches[: max(int(limit or len(matches)), 1)], start=1):
        if not isinstance(preset, dict):
            continue
        source_url = _absolute_url(
            api_base,
            str(preset.get("downloadPath") or preset.get("downloadUrl") or preset.get("url") or ""),
        )
        if not source_url:
            print(f"[WARN] preset has no downloadable URL: {preset.get('id')}", file=sys.stderr)
            continue
        target_path = target_dir / _preset_download_filename(preset, index)
        mime_type = _download_file(
            source_url,
            target_path,
            timeout=timeout,
            verify=verify,
            require_media=True,
        )
        downloads.append(
            {
                "type": "map_preset",
                "preset_id": preset.get("id"),
                "source_url": source_url,
                "mime_type": mime_type,
                "path": str(target_path),
            }
        )
        print(f"[INFO] downloaded={target_path}")
    return public_search_payload, downloads


SFX_SYNTH_DIR = Path(__file__).resolve().parent / "sfx"
_SFX_MODEL_FORMATS = frozenset({"ogg", "mp3", "wav"})


def _sfx_library_endpoint(api_base: str) -> str:
    return _normalize_base_url(api_base, "/api/agent-skills/game-assets/sfx-library")


def load_sfx_synth_catalog() -> list[dict[str, Any]]:
    """Bundled code-synthesized sounds: searched and rendered locally, free, no account."""
    payload = json.loads((SFX_SYNTH_DIR / "catalog.json").read_text(encoding="utf-8"))
    return [item for item in payload["items"] if isinstance(item, dict)]


def _public_sfx_item(item: dict[str, Any], kind: str) -> dict[str, Any]:
    return {
        "id": str(item.get("id") or ""),
        "name": str(item.get("name") or ""),
        "tags": [str(tag) for tag in item.get("tags") or []],
        "category": str(item.get("category") or ""),
        "format": str(item.get("format") or ""),
        "kind": kind,
    }


def search_sfx_library(
    *,
    api_base: str,
    query: str = "",
    category: str = "",
    kind: str = "all",
    limit: int = 20,
    offset: int = 0,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    limit = max(int(limit), 1)
    offset = max(int(offset), 0)
    query = str(query or "").strip()
    category = str(category or "").strip()
    terms = query.lower().split()
    synth: list[dict[str, Any]] = []
    if kind in {"all", "synth"}:
        for item in load_sfx_synth_catalog():
            text = " ".join([str(item.get("id")), str(item.get("name")), *map(str, item.get("tags") or [])]).lower()
            if (not category or item.get("category") == category) and all(term in text for term in terms):
                synth.append(item)
    items = [_public_sfx_item(item, "synth") for item in synth[offset:offset + limit]]
    payload: dict[str, Any] = {"total": len(synth), "synth_total": len(synth), "model_total": None, "items": items}
    if kind in {"all", "model"}:
        remaining = limit - len(items)
        model_offset = max(offset - len(synth), 0)
        model_items = []
        try:
            while True:
                # The first request also supplies the total when synth fills the page.
                page_limit = min(max(remaining, 1), 200)
                response, model = _request_json(
                    method="GET",
                    url=_sfx_library_endpoint(api_base),
                    headers={"Accept": "application/json"},
                    params={"q": query, "category": category, "limit": page_limit, "offset": model_offset},
                    timeout=timeout,
                    verify=verify,
                )
                if response.status_code >= 400 or not isinstance(model.get("items"), list):
                    raise RuntimeError(f"sound library request failed: HTTP {response.status_code}")
                model_total = int(model.get("total") or 0)
                page = model["items"][:remaining]
                model_items.extend(_public_sfx_item(item, "model") for item in page if isinstance(item, dict))
                remaining -= len(page)
                model_offset += len(page)
                if remaining == 0 or len(page) < page_limit or model_offset >= model_total:
                    break
        except SkillUpgradeRequiredError:
            raise
        except (RuntimeError, ValueError, requests.RequestException):
            # Bundled synthesized sounds stay searchable offline.
            payload["model_error"] = "model-generated library is unreachable; showing bundled synthesized sounds only"
        else:
            payload["model_total"] = model_total
            payload["total"] += model_total
            items.extend(model_items)
    return payload


def _render_sfx_synth(item: dict[str, Any], target_dir: Path) -> dict[str, Any]:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js 18 or later is required to render synthesized sound effects")
    sfx_id = str(item["id"])
    target_path = target_dir / f"{_safe_slug(sfx_id)}.wav"
    completed = subprocess.run(
        [node, str(SFX_SYNTH_DIR / "cli.mjs"), "render", sfx_id, "--out", str(target_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    if completed.returncode != 0 or not target_path.is_file():
        raise RuntimeError(f"failed to render sound effect {sfx_id}: {completed.stderr.strip()[:500]}")
    return {**_public_sfx_item(item, "synth"), "path": str(target_path), "charged": 0}


def download_sfx_library(
    *,
    api_base: str,
    sfx_ids: list[str],
    allow_charge: bool = False,
    operation_id: str = "",
    output_dir: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    wanted = list(dict.fromkeys(str(sfx_id).strip() for sfx_id in sfx_ids if str(sfx_id).strip()))
    if not wanted:
        raise ValueError("at least one --id is required")
    synth = {str(item.get("id")): item for item in load_sfx_synth_catalog()}
    target_dir = Path(output_dir).expanduser()
    target_dir.mkdir(parents=True, exist_ok=True)
    # Retrying with the same operation id never counts or charges a sound twice.
    operation = str(operation_id or "").strip() or uuid.uuid4().hex
    headers: dict[str, str] = {}
    results: list[dict[str, Any]] = []
    for sfx_id in wanted:
        if sfx_id in synth:
            results.append(_render_sfx_synth(synth[sfx_id], target_dir))
            print(f"[INFO] rendered={results[-1]['path']}")
            continue
        if not re.fullmatch(r"[a-z0-9_]+/[a-z0-9_]+", sfx_id):
            raise ValueError(f"unknown sound effect id: {sfx_id}")
        if not headers:
            headers = {**_base_headers(_resolve_auth_token()), "Accept": "application/json"}
            # Printed before any request so a failed run can be retried without a second count or charge.
            print(f"[INFO] operation_id={operation}")
        response, payload = _request_json(
            method="POST",
            url=f"{_sfx_library_endpoint(api_base)}/{quote(sfx_id, safe='/')}/download",
            headers=headers,
            json_body={
                "operation_id": hashlib.sha256(f"{operation}\n{sfx_id}".encode("utf-8")).hexdigest()[:40],
                "allow_charge": bool(allow_charge),
            },
            timeout=timeout,
            verify=verify,
        )
        if response.status_code == 409 and payload.get("code") == "benefit_quota_exhausted":
            raise RuntimeError(
                f"Today's free library downloads are used up; {sfx_id} costs "
                f"{int(payload.get('overage_credits') or 0)} credit(s). Ask the user, then rerun with "
                f"--allow-charge --operation-id {operation}"
            )
        if response.status_code == 402:
            raise RuntimeError("Credits are insufficient. Recharge to continue?")
        if response.status_code >= 400:
            raise RuntimeError(_format_json_for_display(payload))
        audio_format = str(payload.get("format") or "").strip().lower()
        if audio_format not in _SFX_MODEL_FORMATS:
            raise ValueError(f"unsupported sound effect format: {audio_format or 'missing'}")
        target_path = target_dir / f"{_safe_slug(sfx_id)}.{audio_format}"
        last_error: Exception | None = None
        downloaded = False
        for source_url in (payload.get("url"), payload.get("url_cn")):
            if downloaded or not str(source_url or "").startswith("https://"):
                continue
            try:
                _download_file(
                    str(source_url),
                    target_path,
                    timeout=timeout,
                    verify=verify,
                    require_media=True,
                )
                downloaded = True
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
        if not downloaded:
            raise last_error or ValueError(f"sound effect has no secure download URL: {sfx_id}")
        results.append({
            "id": sfx_id,
            "name": str(payload.get("name") or ""),
            "format": audio_format,
            "kind": "model",
            "path": str(target_path),
            "charged": int(payload.get("charged") or 0),
            "used_today": payload.get("used_today"),
            "free_remaining": payload.get("free_remaining"),
            "owned": bool(payload.get("owned")),
        })
        print(f"[INFO] downloaded={target_path}")
    return {"operation_id": operation, "count": len(results), "items": results}


def _timestamp_slug() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _mask_secret(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return raw
    return "***REDACTED***"


def _sanitize_for_meta(value: Any, *, key: str = "") -> Any:
    lowered_key = key.lower()
    if isinstance(value, dict):
        return {inner_key: _sanitize_for_meta(inner_value, key=str(inner_key)) for inner_key, inner_value in value.items()}
    if isinstance(value, list):
        return [_sanitize_for_meta(item, key=key) for item in value]
    if isinstance(value, tuple):
        return [_sanitize_for_meta(item, key=key) for item in value]
    if isinstance(value, Path):
        return str(value)
    if any(token in lowered_key for token in {"api_key", "dev_key", "token", "authorization", "secret"}):
        return _mask_secret(str(value))
    if lowered_key == "data" and isinstance(value, str) and len(value) > LONG_INLINE_DATA_DISPLAY_LIMIT:
        return f"***TRUNCATED_INLINE_DATA:{len(value)} chars***"
    return value


def _create_run_dir(work_dir: str, command: str) -> Path:
    root = Path(work_dir).expanduser()
    return root / f"{_timestamp_slug()}_{_safe_slug(command)}"


def _resolve_output_dir(raw_path: str, run_dir: Path) -> Path:
    if str(raw_path or "").strip():
        return Path(raw_path).expanduser()
    return run_dir


def _predict_saved_dir(output_root: str | Path, slug_seed: str) -> Path:
    return Path(output_root).expanduser() / _safe_slug(slug_seed)


def _write_meta(
    *,
    run_dir: Path,
    started_at: str,
    finished_at: str,
    args: argparse.Namespace,
    request_payload: Any | None,
    response_payload: Any | None,
    downloads: list[dict[str, Any]] | None,
    effective_output_dir: str,
    error: str = "",
) -> None:
    # Intentionally do not persist requests, responses, credentials, or debug metadata.
    return None


def _suffix_from_mime(mime_type: str) -> str:
    normalized = str(mime_type or "").split(";", 1)[0].strip().lower()
    if not normalized:
        return ".bin"
    guessed = mimetypes.guess_extension(normalized)
    if guessed == ".jpe":
        return ".jpg"
    return guessed or ".bin"


_DOWNLOAD_ERROR_BODY_LIMIT = 4096
_DOWNLOAD_DIAG_SUMMARY_LIMIT = 240
_MAX_SIGNED_URL_REFRESH_ATTEMPTS = 2
_MAX_DOWNLOAD_REDIRECTS = 3
_DOWNLOAD_REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})
_DOWNLOAD_REQUEST_ID_HEADERS = (
    "x-oss-request-id",
    "x-guploader-uploadid",
    "x-request-id",
)
_XML_ERROR_CODE_PATTERN = re.compile(r"<Code>\s*([^<]{1,120})\s*</Code>", re.IGNORECASE)
_XML_ERROR_MESSAGE_PATTERN = re.compile(r"<Message>\s*([^<]{1,500})\s*</Message>", re.IGNORECASE)
_XML_REQUEST_ID_PATTERN = re.compile(r"<RequestId>\s*([^<]{1,128})\s*</RequestId>", re.IGNORECASE)
_SENSITIVE_DIAG_PARAM_PATTERN = re.compile(
    r"(?i)\b("
    r"x-goog-signature|x-amz-signature|x-goog-credential|x-amz-credential|"
    r"x-oss-security-token|x-amz-security-token|ossaccesskeyid|accesskeyid|"
    r"security-token|signature|expires|api[_-]?key|dev[_-]?key|authorization|"
    r"credential|secret|token"
    r")(\s*[=:]\s*)([^\s&;,'\"<>]+)"
)
_SENSITIVE_DIAG_AUTH_PATTERN = re.compile(
    r"(?i)\b(bearer\s+|x-dev-key\s*[:=]\s*)[A-Za-z0-9._\-+/=]+"
)
_SENSITIVE_DIAG_MEOWA_KEY_PATTERN = re.compile(r"\bma_live_[A-Za-z0-9_\-]+\b")


def _redact_url_for_diagnostics(url: str) -> str:
    raw = str(url or "").strip()
    if not raw:
        return "<redacted-url>"
    try:
        parsed = urlparse(raw)
    except ValueError:
        return "<redacted-url>"
    scheme = (parsed.scheme or "").lower()
    hostname = parsed.hostname or ""
    if not scheme or not hostname:
        return "<redacted-url>"
    host = f"[{hostname}]" if ":" in hostname else hostname
    try:
        port = parsed.port
    except ValueError:
        port = None
    if port is not None and not ((scheme == "https" and port == 443) or (scheme == "http" and port == 80)):
        host = f"{host}:{port}"
    return f"{scheme}://{host}{parsed.path}"


def _sanitize_download_error_text(value: Any, *, limit: int = _DOWNLOAD_DIAG_SUMMARY_LIMIT) -> str:
    raw = re.sub(r"\s+", " ", str(value or "")).strip()
    if not raw:
        return ""
    cleaned = _sanitize_diagnostic_text(raw, limit=max(1, int(limit)) * 2)
    cleaned = _SENSITIVE_DIAG_PARAM_PATTERN.sub(r"\1\2***REDACTED***", cleaned)
    cleaned = _SENSITIVE_DIAG_AUTH_PATTERN.sub(r"\1***REDACTED***", cleaned)
    cleaned = _SENSITIVE_DIAG_MEOWA_KEY_PATTERN.sub("***REDACTED***", cleaned)
    return cleaned[: max(1, int(limit))]


def _read_bounded_error_body(response: Any, *, limit: int = _DOWNLOAD_ERROR_BODY_LIMIT) -> str:
    if response is None:
        return ""
    try:
        if isinstance(response, requests.Response):
            if getattr(response, "_content_consumed", False):
                raw_bytes = bytes(getattr(response, "_content", b"") or b"")[:limit]
            else:
                chunks = bytearray()
                for chunk in response.iter_content(chunk_size=min(limit, 4096)):
                    if not chunk:
                        continue
                    remaining = limit - len(chunks)
                    if remaining <= 0:
                        break
                    chunks.extend(chunk[:remaining])
                    if len(chunks) >= limit:
                        break
                raw_bytes = bytes(chunks)
            return raw_bytes.decode("utf-8", errors="replace")

        raw_content = getattr(response, "content", None)
        if isinstance(raw_content, (bytes, bytearray)):
            return bytes(raw_content[:limit]).decode("utf-8", errors="replace")
        raw_text = getattr(response, "text", None)
        if isinstance(raw_text, str):
            return raw_text[:limit]
        iter_content = getattr(response, "iter_content", None)
        if callable(iter_content):
            chunks = bytearray()
            for chunk in iter_content(chunk_size=min(limit, 4096)):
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
            return bytes(chunks).decode("utf-8", errors="replace")
    except Exception:
        return ""
    return ""


def _extract_http_error_details(response: Any) -> tuple[str, str, dict[str, str]]:
    if response is None:
        return "", "", {}
    raw_headers = getattr(response, "headers", None) or {}
    lower_headers: dict[str, str] = {}
    if hasattr(raw_headers, "items"):
        for key, value in raw_headers.items():
            lower_headers[str(key).strip().lower()] = str(value or "").strip()

    request_ids: dict[str, str] = {}
    for header_name in _DOWNLOAD_REQUEST_ID_HEADERS:
        header_value = _sanitize_download_error_text(lower_headers.get(header_name), limit=128)
        if header_value:
            request_ids[header_name] = header_value

    status = int(getattr(response, "status_code", 0) or 0)
    if status < 400:
        return "", "", request_ids

    body_text = _read_bounded_error_body(response)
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
                sanitized_req_id = _sanitize_download_error_text(req_id_match.group(1), limit=128)
                if sanitized_req_id:
                    request_ids["x-request-id"] = sanitized_req_id
    elif body_text.lstrip().startswith("{"):
        try:
            parsed = json.loads(body_text)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):
            nested_error = parsed.get("error")
            if isinstance(nested_error, dict):
                error_code = str(nested_error.get("status") or nested_error.get("code") or "")
                error_summary = str(nested_error.get("message") or "")
            else:
                error_code = str(parsed.get("error_code") or parsed.get("code") or "")
                error_summary = str(parsed.get("message") or parsed.get("detail") or (nested_error if isinstance(nested_error, str) else "") or "")
    else:
        lowered_body = body_text.lstrip().lower()
        if not lowered_body.startswith(("<!doctype", "<html")):
            error_summary = body_text

    return (
        _sanitize_download_error_text(error_code, limit=80),
        _sanitize_download_error_text(error_summary, limit=200),
        request_ids,
    )


def _attach_download_diagnostics(
    exc: BaseException,
    *,
    url: str,
    response: Any,
    attempts: int,
    started_monotonic: float,
) -> dict[str, Any]:
    elapsed_ms = max(0, int((time.monotonic() - started_monotonic) * 1000))
    resp = response if response is not None else getattr(exc, "response", None)
    status = int(getattr(resp, "status_code", 0) or 0)
    error_code, error_summary, request_ids = _extract_http_error_details(resp)
    diag: dict[str, Any] = {
        "error_type": type(exc).__name__,
        "status": status or None,
        "error_code": error_code,
        "error_summary": error_summary,
        "request_ids": request_ids,
        "attempts": max(1, int(attempts)),
        "elapsed_ms": elapsed_ms,
        "url": _redact_url_for_diagnostics(url),
    }
    try:
        setattr(exc, "_meowa_download_diag", diag)
    except Exception:
        pass
    return diag


def _format_download_failure_diagnostics(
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
        error_code, error_summary, request_ids = _extract_http_error_details(resp)
        diag = {
            "error_type": type(exc).__name__,
            "status": status or None,
            "error_code": error_code,
            "error_summary": error_summary,
            "request_ids": request_ids,
            "attempts": max(1, int(attempts or 1)),
            "elapsed_ms": max(0, int(elapsed_ms or 0)),
            "url": _redact_url_for_diagnostics(url),
        }

    if attempts is not None:
        diag["attempts"] = max(1, int(attempts))
    if elapsed_ms is not None:
        diag["elapsed_ms"] = max(0, int(elapsed_ms))
    if url and diag.get("url") in {"", "<redacted-url>"}:
        diag["url"] = _redact_url_for_diagnostics(url)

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
        safe_detail = _sanitize_download_error_text(str(exc), limit=160)
        if safe_detail:
            parts.append(f"detail={json.dumps(safe_detail, ensure_ascii=False)}")
    parts.append(f"attempts={diag.get('attempts', 1)}")
    parts.append(f"elapsed_ms={diag.get('elapsed_ms', 0)}")
    if refresh_attempts > 0:
        parts.append(f"refreshes={int(refresh_attempts)}")
    if diag.get("url"):
        parts.append(f"url={diag['url']}")
    return " ".join(parts)


def _download_file(
    url: str,
    target_path: Path,
    *,
    timeout: int,
    verify: bool,
    headers: dict[str, str] | None = None,
    require_media: bool = False,
) -> str:
    if urlparse(url).scheme.lower() != "https":
        raise ValueError("refusing non-HTTPS download")
    # Small final images (explicit positive Content-Length <= 1 MiB) share one
    # bounded deadline across attempts; large or chunked/unknown-length media
    # relies on bounded per-read socket timeouts instead of a 45s whole-file kill.
    started = time.monotonic()
    small_image_deadline = started + min(float(timeout), 45.0)
    use_small_image_budget = True
    last_error = None
    attempts_made = 0
    for attempt in range(3):
        attempts_made = attempt + 1
        response = None
        timer = None
        partial = None
        current_url = url
        try:
            redirects = 0
            active_headers = headers if headers and _should_send_auth_headers(current_url) else None
            while True:
                if use_small_image_budget:
                    remaining = small_image_deadline - time.monotonic()
                    if remaining <= 0:
                        raise requests.Timeout("media download deadline exceeded")
                    request_timeout = (min(5.0, remaining), min(10.0, remaining))
                else:
                    bounded_timeout = max(0.001, float(timeout))
                    request_timeout = (min(5.0, bounded_timeout), min(10.0, bounded_timeout))
                if active_headers and not _should_send_auth_headers(current_url):
                    active_headers = None
                response = _request_with_skill_version_compatibility(
                    url=current_url,
                    headers=active_headers,
                    send=lambda request_headers, target_url=current_url, req_timeout=request_timeout: requests.get(
                        target_url,
                        timeout=req_timeout,
                        verify=verify,
                        headers=request_headers or None,
                        stream=True,
                        allow_redirects=False,
                    ),
                )
                status_code = int(getattr(response, "status_code", 200) or 200)
                if status_code not in _DOWNLOAD_REDIRECT_STATUS_CODES:
                    break
                raw_headers = getattr(response, "headers", None) or {}
                location = ""
                if hasattr(raw_headers, "items"):
                    for header_name, header_value in raw_headers.items():
                        if str(header_name).strip().lower() == "location":
                            location = str(header_value or "").strip()
                            break
                if not location:
                    raise ValueError("redirect response missing Location header")
                if redirects >= _MAX_DOWNLOAD_REDIRECTS:
                    raise requests.TooManyRedirects(
                        f"exceeded {_MAX_DOWNLOAD_REDIRECTS} redirects",
                        response=response,
                    )
                next_url = urljoin(current_url, location)
                parsed_next = urlparse(next_url)
                if parsed_next.scheme.lower() != "https" or not parsed_next.hostname:
                    raise ValueError("refusing non-HTTPS redirect")
                if hasattr(response, "close"):
                    response.close()
                response = None
                current_url = next_url
                redirects += 1
            if int(getattr(response, "status_code", 200) or 200) == 426:
                try:
                    payload = response.json()
                except (requests.RequestException, ValueError, AttributeError):
                    payload = {}
                _raise_for_skill_upgrade(response, payload)
            response.raise_for_status()
            content_type = str(response.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
            if require_media and not content_type.startswith(("image/", "audio/", "video/")):
                raise ValueError(f"refusing non-media download: content-type={content_type or 'missing'}")
            raw_length = str(response.headers.get("content-length") or "").strip()
            try:
                length = int(raw_length) if raw_length else 0
            except ValueError:
                length = 0
            if length < 0:
                length = 0
            small_image = content_type.startswith("image/") and 0 < length <= 1024 * 1024
            if not small_image:
                use_small_image_budget = False
            raw_socket = getattr(getattr(getattr(getattr(response, "raw", None), "_fp", None), "fp", None), "raw", None)
            raw_socket = getattr(raw_socket, "_sock", None)
            if raw_socket is not None:
                raw_socket.settimeout(15.0)
            if small_image:
                # Shutdown the owned socket at the absolute deadline, including
                # slow trickles that never trigger requests' inactivity timeout.
                def abort_owned_socket(sock=raw_socket):
                    if sock is not None:
                        try:
                            sock.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                timer = threading.Timer(max(0.001, small_image_deadline - time.monotonic()), abort_owned_socket)
                timer.daemon = True
                timer.start()
            target_path.parent.mkdir(parents=True, exist_ok=True)
            partial = target_path.with_name(target_path.name + "." + uuid.uuid4().hex + ".part")
            written = 0
            with partial.open("xb") as output:
                chunks = response.iter_content(chunk_size=64 * 1024) if hasattr(response, "iter_content") else (response.content,)
                for chunk in chunks:
                    if small_image and time.monotonic() >= small_image_deadline:
                        raise requests.Timeout("media download deadline exceeded")
                    output.write(chunk)
                    written += len(chunk)
            if small_image and time.monotonic() >= small_image_deadline:
                raise requests.Timeout("media download deadline exceeded")
            if length and written != length:
                raise requests.ConnectionError("incomplete media response")
            partial.replace(target_path)
            return content_type
        except (ValueError, requests.TooManyRedirects) as exc:
            _attach_download_diagnostics(
                exc,
                url=current_url,
                response=response,
                attempts=attempts_made,
                started_monotonic=started,
            )
            raise
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError,
                requests.exceptions.ChunkedEncodingError) as exc:
            last_error = exc
            diag = _attach_download_diagnostics(
                exc,
                url=current_url,
                response=response,
                attempts=attempts_made,
                started_monotonic=started,
            )
            status = int(diag.get("status") or 0)
            if isinstance(exc, requests.HTTPError) and status not in {429, 500, 502, 503, 504}:
                raise
            if attempt == 2 or (use_small_image_budget and time.monotonic() >= small_image_deadline):
                raise
            backoff = (0.25 * 2 ** attempt) + random.uniform(0, 0.1)
            if use_small_image_budget:
                backoff = min(backoff, max(0.0, small_image_deadline - time.monotonic()))
            time.sleep(backoff)
        finally:
            if timer is not None:
                timer.cancel()
            if response is not None and hasattr(response, "close"):
                response.close()
            if partial is not None and partial.exists():
                partial.unlink()  # Only this attempt's owned, unpublished bytes.
    raise last_error or requests.Timeout("media download failed")



def _safe_slug(value: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in value.strip())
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


def _base_headers(api_key: str) -> dict[str, str]:
    token = str(api_key or "").strip()
    headers = _skill_version_headers()
    if token.startswith(_DEV_AUTH_PREFIX):
        headers["X-Dev-Key"] = token.removeprefix(_DEV_AUTH_PREFIX)
        return headers
    headers["Authorization"] = f"Bearer {token}"
    return headers


def _should_send_auth_headers(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme.lower() == "https" and (parsed.hostname or "").lower() == AUTH_HEADER_HOST


def _normalize_api_base(api_base: str) -> str:
    raw = str(api_base or DEFAULT_API_BASE).strip() or DEFAULT_API_BASE
    parsed = urlparse(raw)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError("invalid Meowa service URL")
    if parsed.scheme != "https" or parsed.netloc.lower() != "api.meowa.ai":
        raise ValueError("the distributed Skill only connects to https://api.meowa.ai")

    path = parsed.path.rstrip("/")
    lowered_path = path.lower()
    if lowered_path in {"/generate", "/api/generate"}:
        print(
            f"[WARN] service URL included deprecated endpoint path {path!r}; using host root instead. "
            f"{MEOWART_ENDPOINT_HINT}",
            file=sys.stderr,
        )
        path = ""

    return parsed._replace(path=path, params="", query="", fragment="").geturl().rstrip("/")


def _normalize_base_url(api_base: str, endpoint: str) -> str:
    return f"{_normalize_api_base(api_base)}/{endpoint.lstrip('/')}"


def _print_status(prefix: str, payload: dict[str, Any]) -> None:
    status = str(payload.get("status") or "").strip()
    stage = str(payload.get("stage") or "").strip()
    error = _sanitize_diagnostic_text(payload.get("error"), limit=500)
    progress = payload.get("progress")
    progress_label = ""
    progress_percent = ""
    if isinstance(progress, dict):
        progress_label = str(progress.get("label") or "").strip()
        progress_percent = str(progress.get("percent") or "").strip()
    line = f"{prefix} status={status or '?'}"
    if stage:
        line += f" stage={stage}"
    if progress_label or progress_percent:
        line += f" progress={progress_label or '?'}:{progress_percent or '?'}%"
    if error:
        line += f" error={error}"
    print(line)


def _collect_http_urls(
    value: Any,
    *,
    prefix: str = "",
    api_base: str = DEFAULT_API_BASE,
) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(value, dict):
        for key, inner in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            found.extend(_collect_http_urls(inner, prefix=child_prefix, api_base=api_base))
        return found
    if isinstance(value, list):
        for index, inner in enumerate(value):
            child_prefix = f"{prefix}[{index}]"
            found.extend(_collect_http_urls(inner, prefix=child_prefix, api_base=api_base))
        return found
    if isinstance(value, str):
        raw = value.strip()
        if raw.startswith(("http://", "https://", "/api/")):
            found.append((prefix or "url", _absolute_url(api_base, raw)))
    return found


def _suffix_from_url(url: str) -> str:
    path = Path(url.split("?", 1)[0])
    suffix = path.suffix.lower()
    return suffix if suffix else ".bin"


def _filename_from_url_or_key(url: str, key: str) -> str:
    parsed = urlparse(url)
    raw_name = Path(parsed.path).name.strip()
    if raw_name and "." in raw_name and raw_name not in {".", ".."}:
        return raw_name
    fallback = _safe_slug(key.replace(".", "_").replace("[", "_").replace("]", ""))
    return f"{fallback}{_suffix_from_url(url)}"


def _unique_target_path(output_dir: Path, filename: str) -> Path:
    candidate = output_dir / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    counter = 2
    while True:
        alternative = output_dir / f"{stem}_{counter}{suffix}"
        if not alternative.exists():
            return alternative
        counter += 1


def _download_named_urls(
    *,
    urls: list[tuple[str, str]],
    output_dir: Path,
    timeout: int,
    verify: bool,
    headers: dict[str, str] | None = None,
    refresh_urls: Callable[[], list[tuple[str, str]]] | None = None,
    max_refresh_attempts: int = _MAX_SIGNED_URL_REFRESH_ATTEMPTS,
) -> list[dict[str, Any]]:
    seen: set[str] = set()
    downloads: list[dict[str, Any]] = []
    key_counts: dict[str, int] = {}
    refreshed_by_slot: dict[tuple[str, int], str] = {}
    bounded_max_refreshes = max(0, int(max_refresh_attempts))
    for key, initial_url in urls:
        key_str = str(key)
        occurrence_index = key_counts.get(key_str, 0)
        key_counts[key_str] = occurrence_index + 1
        if initial_url in seen:
            continue
        seen.add(initial_url)
        slot = (key_str, occurrence_index)
        current_url = refreshed_by_slot.get(slot, initial_url)
        item_started = time.monotonic()
        total_attempts = 0
        refresh_count = 0
        while True:
            target = _unique_target_path(output_dir, _filename_from_url_or_key(current_url, key))
            try:
                request_headers = headers if headers and _should_send_auth_headers(current_url) else None
                mime_type = _download_file(
                    current_url,
                    target,
                    timeout=timeout,
                    verify=verify,
                    headers=request_headers,
                    require_media=True,
                )
                if target.suffix == ".bin":
                    resolved_suffix = _suffix_from_mime(mime_type)
                    if resolved_suffix != ".bin":
                        renamed_target = _unique_target_path(output_dir, f"{target.stem}{resolved_suffix}")
                        target.rename(renamed_target)
                        target = renamed_target
                downloads.append({"type": "media", "key": key, "path": str(target), "mime_type": mime_type})
                print(f"[INFO] downloaded={target}")
                break
            except (requests.RequestException, ValueError) as exc:
                attached_diag = getattr(exc, "_meowa_download_diag", None)
                attempt_delta = (
                    int(attached_diag.get("attempts") or 1)
                    if isinstance(attached_diag, dict)
                    else 1
                )
                total_attempts += max(1, attempt_delta)
                total_elapsed_ms = max(0, int((time.monotonic() - item_started) * 1000))
                status = (
                    int(attached_diag.get("status") or 0)
                    if isinstance(attached_diag, dict)
                    else int(getattr(getattr(exc, "response", None), "status_code", 0) or 0)
                )
                can_refresh_signed_url = (
                    isinstance(exc, requests.HTTPError)
                    and status == 403
                    and not _should_send_auth_headers(current_url)
                    and refresh_urls is not None
                    and refresh_count < bounded_max_refreshes
                )
                if can_refresh_signed_url:
                    refresh_count += 1
                    print(
                        "[WARN] signed media URL returned HTTP 403; refreshing same job URLs "
                        f"({refresh_count}/{bounded_max_refreshes}): "
                        f"{_format_download_failure_diagnostics(exc, url=current_url, attempts=total_attempts, elapsed_ms=total_elapsed_ms, refresh_attempts=refresh_count - 1)}",
                        file=sys.stderr,
                    )
                    try:
                        refreshed_pairs = refresh_urls()
                    except Exception as refresh_exc:
                        print(
                            "[WARN] final media download failed: "
                            f"{_format_download_failure_diagnostics(exc, url=current_url, attempts=total_attempts, elapsed_ms=max(0, int((time.monotonic() - item_started) * 1000)), refresh_attempts=refresh_count)} "
                            f"refresh_error={type(refresh_exc).__name__}",
                            file=sys.stderr,
                        )
                        break
                    validated_map: dict[tuple[str, int], str] = {}
                    refreshed_key_counts: dict[str, int] = {}
                    for refreshed_key, refreshed_url in refreshed_pairs or []:
                        normalized_key = str(refreshed_key or "")
                        if not normalized_key:
                            continue
                        refreshed_index = refreshed_key_counts.get(normalized_key, 0)
                        refreshed_key_counts[normalized_key] = refreshed_index + 1
                        normalized_url = str(refreshed_url or "").strip()
                        if urlparse(normalized_url).scheme.lower() == "https":
                            validated_map[(normalized_key, refreshed_index)] = normalized_url
                    refreshed_by_slot.update(validated_map)
                    next_url = validated_map.get(slot)
                    if not next_url:
                        print(
                            "[WARN] final media download failed: "
                            f"{_format_download_failure_diagnostics(exc, url=current_url, attempts=total_attempts, elapsed_ms=max(0, int((time.monotonic() - item_started) * 1000)), refresh_attempts=refresh_count)} "
                            "refresh_result=no_allowed_url",
                            file=sys.stderr,
                        )
                        break
                    current_url = next_url
                    continue
                print(
                    "[WARN] final media download failed: "
                    f"{_format_download_failure_diagnostics(exc, url=current_url, attempts=total_attempts, elapsed_ms=total_elapsed_ms, refresh_attempts=refresh_count)}",
                    file=sys.stderr,
                )
                break
    return downloads


_DOWNLOADABLE_MEDIA_EXTENSIONS = {
    ".gif",
    ".jpeg",
    ".jpg",
    ".mov",
    ".mp3",
    ".mp4",
    ".ogg",
    ".png",
    ".wav",
    ".webm",
    ".webp",
}
_WORKFLOW_FINAL_OUTPUT_FIELDS: dict[str, frozenset[str]] = {
    "animate": frozenset({"animated_gif_path", "animated_webp_path", "spritesheet_path", "output_url", "url"}),
    "character_multi_view_generator": frozenset({"sprite_pack_preview_path", "sprite_paths", "final_sprite_paths", "url"}),
    "elevenlabs_generator": frozenset({"audio_path", "audio_paths", "url"}),
    "frames_edit": frozenset({"animation_path", "sprite_sheet_path", "url"}),
    "general_ui_gen": frozenset({"output_path", "url"}),
    "gemini_image": frozenset({"url"}),
    "hd_gen": frozenset({"final_sprite", "final_sprite_paths", "sprite_pack_preview_path", "output_url", "url"}),
    "hd_gen_grid_2x2": frozenset({"final_sprite_paths", "sprite_pack_preview_path", "url"}),
    "hd_gen_grid_4x4": frozenset({"final_sprite_paths", "sprite_pack_preview_path", "url"}),
    "hd_hex_isometric_gen": frozenset({"final_tile_paths", "tile_pack_preview_path", "url"}),
    "hd_isometric_gen": frozenset({"final_tile_paths", "tile_pack_preview_path", "url"}),
    "hd_side_scrolling_map_gen": frozenset({"background_path", "foreground_path", "midground_path", "url"}),
    "image_edit": frozenset({"output_paths", "edited_path", "remove_bg_path", "url"}),
    "asset_clone": frozenset({"output_paths"}),
    "image_expander": frozenset({"target_tile_paths"}),
    "isometric_texture_gen": frozenset({"final_isometric_texture_path", "final_texture_path", "texture_path", "url"}),
    "isometric_tileset_gen": frozenset({"final_isometric_tileset_path", "final_tileset_path", "tileset_path", "url"}),
    "music_generator": frozenset({"audio_path", "audio_paths", "url"}),
    "meowa_tts": frozenset({"audio_path", "audio_paths", "url"}),
    "meowa_animation": frozenset({"video_path", "background_video_path", "baked_patch_path", "audio_path", "url"}),
    "normal_map": frozenset({"output_path"}),
    "one_click_pixelate": frozenset({"output_path"}),
    "one_click_upgrade": frozenset({"output_paths"}),
    "pixel_character_reskin": frozenset({"output_paths"}),
    "pixel_gen": frozenset({"final_sprite", "final_sprite_paths", "sprite_pack_preview_path", "output_url", "url"}),
    "pixel_gen_general": frozenset({"final_sprite_paths", "sprite_pack_preview_path", "url"}),
    "pixel_gen_grid_24px": frozenset({"final_sprite_paths", "sprite_pack_preview_path", "url"}),
    "pixel_gen_grid_2x2": frozenset({"final_sprite_paths", "sprite_pack_preview_path", "url"}),
    "pixel_gen_grid_48px": frozenset({"final_sprite_paths", "sprite_pack_preview_path", "url"}),
    "pixel_gen_grid_4x4": frozenset({"final_sprite_paths", "sprite_pack_preview_path", "url"}),
    "pixel_gen_grid_5x5": frozenset({"final_sprite_paths", "sprite_pack_preview_path", "url"}),
    "pixel_gen_grid_8x8": frozenset({"final_sprite_paths", "sprite_pack_preview_path", "url"}),
    "pixel_gen_mask_single": frozenset({"final_sprite", "url"}),
    "pixel_gen_freesize": frozenset({"pixel_image_path", "bead_pattern_path"}),
    "pixel_gen_self_loop": frozenset({"output_path", "url"}),
    "pixel_hex_isometric_gen": frozenset({"final_tile_paths", "tile_pack_preview_path", "url"}),
    "pixel_isometric_16_gen": frozenset({"final_tile_paths", "tile_pack_preview_path", "url"}),
    "pixel_isometric_32_gen": frozenset({"final_tile_paths", "tile_pack_preview_path", "url"}),
    "pixel_isometric_gen": frozenset({"final_tile_paths", "tile_pack_preview_path", "url"}),
    "pixelate": frozenset({"pixel_image_path", "output_url", "result_url", "url"}),
    "remove_background": frozenset({"remove_bg_path", "transparent_path", "output_url", "result_url", "url"}),
    "seedance_generator": frozenset({"raw_video_path", "video_paths", "url"}),
    "side_scrolling_map_gen": frozenset({"background_path", "foreground_path", "midground_path", "url"}),
    "texture_gen": frozenset({"final_texture_path", "texture_path", "url"}),
    "tileset_gen": frozenset({"final_tileset_path", "tileset_path", "output_paths", "url"}),
}
_WORKFLOW_FINAL_OUTPUT_CONTAINERS: dict[str, frozenset[str]] = {
    "animate": frozenset({"animation_assets"}),
    "gemini_image": frozenset({"images"}),
}
_ANIMATE_DOWNLOAD_FORMATS = frozenset({"webp", "gif", "png"})
_ANIMATE_DOWNLOAD_PATH_PATTERN = re.compile(
    r"^/api/animate/jobs/[^/]+/outputs/"
    r"(?P<output_format>webp|gif|png)/download$"
)
_FINAL_OUTPUT_FIELDS = frozenset().union(*_WORKFLOW_FINAL_OUTPUT_FIELDS.values())
_BLOCKED_OUTPUT_KEY_PARTS = {
    "base_texture_path",
    "debug",
    "filled_reference_grid_path",
    "generated_grid_path",
    "generated_tileset_path",
    "generation_input_path",
    "generation_output_path",
    "gcs_run_prefix",
    "input_reference_paths",
    "manifest",
    "generation_config",
    "metadata",
    "params",
    "prepared_full_canvas_path",
    "prepared_reference_path",
    "prepared_reference_paths",
    "raw_generated_path",
    "reference_spritesheet_path",
    "run_dir",
    "seamless_input_texture_path",
    "source_run_dir",
    "source_texture_path",
    "source_tileset_path",
    "stage2_grid_clean_path",
    "stage2_grid_nobg_defringe_mask_path",
    "stage2_grid_nobg_defringe_path",
    "stage2_grid_nobg_path",
    "stage2_grid_path",
    "steps_metadata_path",
    "template_grid_path",
    "template_path",
    "template_reference_path",
}
_BLOCKED_OUTPUT_KEY_TOKENS = {
    "debug",
    "input",
    "manifest",
    "mask",
    "metadata",
    "prepared",
    "provider",
    "reference",
    "model",
    "source",
    "stage",
    "template",
    "temperature",
    "workflow",
}


def _output_key_parts(key: str) -> list[str]:
    return [
        part
        for part in re.split(r"[.\[\]]+", str(key or "").strip().lower())
        if part and not part.isdigit()
    ]


def _payload_workflow_id(payload: dict[str, Any]) -> str:
    candidates: list[Any] = [payload.get("workflow_id")]
    for container_name in ("result", "output"):
        container = payload.get(container_name)
        if not isinstance(container, dict):
            continue
        candidates.append(container.get("workflow_id"))
    for candidate in candidates:
        workflow_id = str(candidate or "").strip()
        if workflow_id:
            return workflow_id
    return ""


def _is_declared_animate_download_url(
    key_parts: list[str],
    parsed_url: Any,
) -> bool:
    if (parsed_url.hostname or "").lower() != AUTH_HEADER_HOST:
        return False
    match = _ANIMATE_DOWNLOAD_PATH_PATTERN.fullmatch(parsed_url.path or "")
    if match is None:
        return False

    output_format = str(match.group("output_format") or "").strip()
    if output_format not in _ANIMATE_DOWNLOAD_FORMATS:
        return False

    if key_parts in (["output", "url"], ["result", "output", "url"]):
        return True
    if len(key_parts) not in {3, 4}:
        return False
    if key_parts[-3] != "output":
        return False
    if key_parts[-2] not in {"transparent_output_urls", "download_urls"}:
        return False
    return key_parts[-1] == output_format


def _looks_like_downloadable_output_url(key: str, url: str, *, workflow_id: str = "") -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return False

    key_parts = _output_key_parts(key)
    if not key_parts or any(
        part in _BLOCKED_OUTPUT_KEY_PARTS
        or any(token in part for token in _BLOCKED_OUTPUT_KEY_TOKENS)
        for part in key_parts
    ):
        return False

    normalized_workflow_id = str(workflow_id or "").strip()
    allowed_fields = _WORKFLOW_FINAL_OUTPUT_FIELDS.get(normalized_workflow_id)
    if not allowed_fields:
        return False
    if normalized_workflow_id == "pixel_character_reskin":
        return key_parts == ["result", "output_paths"]
    if normalized_workflow_id == "animate" and _is_declared_animate_download_url(key_parts, parsed):
        return True

    allowed_containers = _WORKFLOW_FINAL_OUTPUT_CONTAINERS.get(normalized_workflow_id, frozenset())

    leaf = key_parts[-1]
    if leaf not in allowed_fields:
        return False

    if leaf == "url":
        return len(key_parts) >= 2 and key_parts[-2] in {
            "output",
            "result",
            *allowed_containers,
        }
    return True


_LOCAL_RESPONSE_OMIT = object()
_LOCAL_RESPONSE_INLINE_DATA_KEYS = {
    "b64_json",
    "base64",
    "bytes",
    "file_data",
    "filedata",
    "inline_data",
    "inlinedata",
}
_LOCAL_RESPONSE_FILE_EXTENSIONS = _DOWNLOADABLE_MEDIA_EXTENSIONS | {".json"}
_EMBEDDED_HTTP_URL_PATTERN = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_EMBEDDED_INTERNAL_PATH_PATTERN = re.compile(r"/(?:app|tmp|home|var|task|Users|opt|srv)/[^\s\"'<>]+")


def _sanitize_diagnostic_text(value: Any, *, limit: int = 2000) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    text = _EMBEDDED_HTTP_URL_PATTERN.sub("<omitted-non-final-url>", text)
    text = _EMBEDDED_INTERNAL_PATH_PATTERN.sub("<omitted-internal-path>", text)
    return text[: max(1, int(limit))]


def _is_internal_response_key(key: str) -> bool:
    normalized = str(key or "").strip().lower()
    if not normalized:
        return False
    if normalized in _LOCAL_RESPONSE_INLINE_DATA_KEYS:
        return True
    if normalized in _BLOCKED_OUTPUT_KEY_PARTS:
        return True
    return any(token in normalized for token in _BLOCKED_OUTPUT_KEY_TOKENS)


def _is_final_output_key_path(key_path: str, *, workflow_id: str) -> bool:
    return _looks_like_downloadable_output_url(
        key_path,
        "https://artifact-policy.invalid/final.png",
        workflow_id=workflow_id,
    )


def _sanitize_response_value_for_local_storage(
    value: Any,
    *,
    key_path: str,
    workflow_id: str,
) -> Any:
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for raw_key, raw_value in value.items():
            key = str(raw_key)
            lowered_key = key.lower()
            if any(token in lowered_key for token in {"api_key", "dev_key", "token", "authorization", "secret"}):
                sanitized[key] = "***REDACTED***"
                continue
            if lowered_key == "data" and isinstance(raw_value, str):
                continue
            if _is_internal_response_key(key):
                continue
            child_path = f"{key_path}.{key}" if key_path else key
            child = _sanitize_response_value_for_local_storage(
                raw_value,
                key_path=child_path,
                workflow_id=workflow_id,
            )
            if child is not _LOCAL_RESPONSE_OMIT:
                sanitized[key] = child
        return sanitized

    if isinstance(value, (list, tuple)):
        sanitized_items: list[Any] = []
        for index, item in enumerate(value):
            child = _sanitize_response_value_for_local_storage(
                item,
                key_path=f"{key_path}[{index}]",
                workflow_id=workflow_id,
            )
            if child is not _LOCAL_RESPONSE_OMIT:
                sanitized_items.append(child)
        return sanitized_items

    if isinstance(value, Path):
        value = str(value)
    if not isinstance(value, str):
        return value

    normalized = value.strip()
    if not normalized:
        return value
    lowered_key = _output_key_parts(key_path)[-1] if _output_key_parts(key_path) else ""
    if lowered_key == "data" and len(normalized) > LONG_INLINE_DATA_DISPLAY_LIMIT:
        return _LOCAL_RESPONSE_OMIT
    if normalized.startswith("data:"):
        return _LOCAL_RESPONSE_OMIT
    if normalized.startswith(("http://", "https://")):
        if _looks_like_downloadable_output_url(key_path, normalized, workflow_id=workflow_id):
            return normalized
        return _LOCAL_RESPONSE_OMIT
    if Path(normalized).is_absolute():
        return _LOCAL_RESPONSE_OMIT

    suffix = Path(normalized.split("?", 1)[0]).suffix.lower()
    if suffix in _LOCAL_RESPONSE_FILE_EXTENSIONS:
        if suffix != ".json" and _is_final_output_key_path(key_path, workflow_id=workflow_id):
            return normalized
        return _LOCAL_RESPONSE_OMIT
    sanitized_text = _EMBEDDED_HTTP_URL_PATTERN.sub("<omitted-non-final-url>", value)
    return _EMBEDDED_INTERNAL_PATH_PATTERN.sub("<omitted-internal-path>", sanitized_text)


def _sanitize_response_for_local_storage(value: Any) -> Any:
    """Remove internal artifacts from response snapshots before they reach local disk."""
    if value is None:
        return None
    workflow_id = _payload_workflow_id(value) if isinstance(value, dict) else ""
    sanitized = _sanitize_response_value_for_local_storage(
        value,
        key_path="",
        workflow_id=workflow_id,
    )
    return {} if sanitized is _LOCAL_RESPONSE_OMIT else sanitized


def image_file_to_data_url(image_path: str) -> str:
    path = Path(image_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"image not found: {path}")
    mime = _mime_for_path(path)
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def resolve_animate_is_pixel(
    image_path: str,
    *,
    requested_is_pixel: bool | None = None,
) -> bool:
    if requested_is_pixel is not None:
        return requested_is_pixel
    if Image is None:
        raise RuntimeError("Pillow is required for animation routing; run: python3 -m pip install Pillow")

    path = Path(image_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"image not found: {path}")
    try:
        with Image.open(path) as image:
            width, height = image.size
            image_format = str(image.format or "").upper()
    except Exception as exc:
        raise ValueError(f"animation source must be a valid image: {path}") from exc

    return image_format in {"PNG", "WEBP"} and width <= 256 and height <= 256


def build_animate_source_controls(
    image_path: str,
    *,
    color_count: int | None,
    padding_top: int,
    padding_down: int,
    padding_left: int,
    padding_right: int,
    requested_is_pixel: bool | None = None,
    pixel_max_size: int = 256,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if Image is None:
        raise RuntimeError("Pillow is required for animation controls; run: python3 -m pip install Pillow")

    path = Path(image_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"image not found: {path}")
    try:
        with Image.open(path) as image:
            width, height = image.size
            image_format = str(image.format or "").upper()
    except Exception as exc:
        raise ValueError(f"animation source must be a valid image: {path}") from exc

    padding_values = (padding_top, padding_down, padding_left, padding_right)
    if any(value < 0 for value in padding_values):
        raise ValueError("animation padding values must be non-negative")
    if color_count is not None and not 2 <= color_count <= 64:
        raise ValueError("color_count must be between 2 and 64")

    is_pixel = (
        requested_is_pixel
        if requested_is_pixel is not None
        else image_format in {"PNG", "WEBP"} and width <= 256 and height <= 256
    )
    if color_count is not None and not is_pixel:
        raise ValueError("color_count is available only for pixel animation mode")

    padded_width = width + padding_left + padding_right
    padded_height = height + padding_top + padding_down
    if is_pixel and (padded_width > pixel_max_size or padded_height > pixel_max_size):
        raise ValueError(
            f"padded pixel animation canvas would be {padded_width}x{padded_height}; "
            f"pixel animation cannot exceed {pixel_max_size}x{pixel_max_size}"
        )
    if is_pixel and max(width, height) <= 64 and max(padded_width, padded_height) > 128:
        print(
            f"[WARN] a 64px pixel character is usually best kept within a 128x128 padded canvas; "
            f"requested canvas is {padded_width}x{padded_height}",
            file=sys.stderr,
        )

    pixel_config = {"colors": color_count} if color_count is not None else None
    source_padding = None
    if any(padding_values):
        source_padding = {
            "enabled": True,
            "top": padding_top,
            "down": padding_down,
            "left": padding_left,
            "right": padding_right,
        }
    return pixel_config, source_padding


def keyframe_zero_path(specs: list[str]) -> str:
    for raw_spec in specs:
        index_text, separator, path_text = str(raw_spec or "").partition("=")
        try:
            index = int(index_text.strip()) if separator else -1
        except ValueError:
            continue
        if index == 0 and path_text.strip():
            return path_text.strip()
    raise ValueError("keyframe 0 is required")


def get_credits_balance(
    *,
    api_base: str,
    api_key: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, "/api/credits/balance")
    response, payload = _request_json(
        method="GET",
        url=url,
        headers=_base_headers(api_key),
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def _credits_balance_for_display(payload: dict[str, Any]) -> dict[str, Any]:
    """Present wallet buckets without implying that `credits` is the total."""
    non_trial_credits = max(0, int(payload.get("credits") or 0))
    trial_credits = max(0, int(payload.get("trial_credits") or 0))
    subscription_credits = max(0, int(payload.get("subscription_credits") or 0))
    permanent_value = payload.get("permanent_credits")
    paid_credits = (
        max(0, int(permanent_value))
        if isinstance(permanent_value, int)
        else max(0, non_trial_credits - subscription_credits)
    )
    return {
        "total_credits": non_trial_credits + trial_credits,
        "paid_credits": paid_credits,
        "subscription_credits": subscription_credits,
        "trial_credits": trial_credits,
        "next_trial_credit_expires_at": payload.get("next_trial_credit_expires_at"),
        "next_subscription_credit_expires_at": payload.get("next_subscription_credit_expires_at"),
    }


def get_free_credit_status(*, api_base: str, api_key: str, timeout: int = DEFAULT_TIMEOUT, verify: bool = True) -> dict[str, Any]:
    response, payload = _request_json(method="GET", url=_normalize_base_url(api_base, "/api/credits/free-rewards/status"),
        headers=_base_headers(api_key), timeout=timeout, verify=verify)
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    allowed = {"enabled", "tier", "installment_amount", "installment_count", "installment_total", "claims_completed",
               "remaining_credits", "claimed_today", "available_rewards", "amounts", "next_claim_at",
               "claim_mode", "verification_required"}
    return {**{key: value for key, value in payload.items() if key in allowed},
            "claim_url": "https://meowa.ai/canvas?free_credits=1",
            "claim_instructions": "Ordinary accounts receive daily credits automatically when reading their balance. For manual claims, sign in on the website and complete security verification. This status query does not grant credits."}


def list_custom_workflows(
    *,
    api_base: str,
    api_key: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    response, payload = _request_json(
        method="GET",
        url=_normalize_base_url(api_base, "/api/custom-workflows"),
        headers=_base_headers(api_key),
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    items = payload.get("items")
    if not isinstance(items, list):
        raise ValueError("custom workflow catalog response missing items list")
    return {"items": [item for item in items if isinstance(item, dict)]}


def _custom_workflow_catalog_item(
    catalog: dict[str, Any],
    workflow_id: str,
    template_id: str,
) -> dict[str, Any]:
    normalized = str(workflow_id or "").strip()
    normalized_template = str(template_id or "").strip()
    for item in catalog.get("items") or []:
        if (
            isinstance(item, dict)
            and str(item.get("workflow_id") or "").strip() == normalized
            and str(item.get("template_id") or "").strip() == normalized_template
        ):
            return item
    raise ValueError(
        "custom workflow template is not available for this API key: "
        f"{normalized}:{normalized_template}"
    )


def submit_custom_workflow(
    *,
    api_base: str,
    api_key: str,
    workflow_id: str,
    template_id: str,
    params_path: str,
    project_id: str,
    thread_id: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    catalog_item = _custom_workflow_catalog_item(
        list_custom_workflows(api_base=api_base, api_key=api_key, timeout=timeout, verify=verify),
        workflow_id,
        template_id,
    )
    schema = catalog_item.get("ui_schema")
    if not isinstance(schema, dict) or not isinstance(schema.get("fields"), list):
        raise ValueError("custom workflow catalog contains an invalid UI schema")
    schema_version = str(catalog_item.get("schema_version") or "").strip()
    if not schema_version or schema_version != str(schema.get("schema_version") or "").strip():
        raise ValueError("custom workflow schema version is invalid")

    source_path = Path(params_path).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"params JSON not found: {source_path}")
    try:
        values = json.loads(source_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"params JSON is invalid: {exc}") from exc
    if not isinstance(values, dict):
        raise ValueError("params JSON must contain one JSON object")

    for field in schema.get("fields") or []:
        if not isinstance(field, dict) or str(field.get("type") or "") == "image_upload":
            continue
        name = str(field.get("name") or "").strip()
        if name and name not in values and "default" in field:
            values[name] = field["default"]

    files: list[tuple[str, tuple[str, bytes, str]]] = []
    for field in schema.get("fields") or []:
        if not isinstance(field, dict) or str(field.get("type") or "") != "image_upload":
            continue
        name = str(field.get("name") or "").strip()
        raw_path = values.pop(name, None)
        if raw_path in (None, ""):
            if field.get("required") is True:
                raise ValueError(f"missing required image path in params JSON: {name}")
            continue
        if not isinstance(raw_path, str):
            raise ValueError(f"image upload value must be a local path: {name}")
        image_path = Path(raw_path).expanduser().resolve()
        if not image_path.is_file():
            raise FileNotFoundError(f"image upload not found: {image_path}")
        mime_type = _mime_for_path(image_path)
        if not mime_type.startswith("image/"):
            raise ValueError(f"upload is not an image: {image_path}")
        files.append((name, (image_path.name, image_path.read_bytes(), mime_type)))

    project_id, thread_id = prepare_workflow_project_context(
        api_base=api_base, api_key=api_key, title="Custom Workflow",
        project_id=project_id, thread_id=thread_id, timeout=timeout, verify=verify,
    )
    operation_seed = json.dumps(
        {
            "workflow_id": workflow_id,
            "template_id": template_id,
            "project_id": project_id,
            "thread_id": thread_id,
            "time_ns": time.time_ns(),
        },
        sort_keys=True,
    )
    request_payload = {
        "schema_version": schema_version,
        "values": values,
        "project_id": project_id,
        "thread_id": thread_id,
        "client_operation_id": f"custom-workflow:{hashlib.sha256(operation_seed.encode('utf-8')).hexdigest()[:32]}",
    }
    response, payload = _request_json(
        method="POST",
        url=_normalize_base_url(
            api_base,
            f"/api/custom-workflows/{quote(workflow_id, safe='')}"
            f"/templates/{quote(template_id, safe='')}/jobs",
        ),
        headers=_base_headers(api_key),
        data={"payload": json.dumps(request_payload, ensure_ascii=False)} if files else None,
        files=files or None,
        json_body=None if files else request_payload,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def submit_pixel_character_reskin(*, args: argparse.Namespace, verify: bool) -> dict[str, Any]:
    reference = Path(args.reference_image).expanduser().resolve()
    if not reference.is_file():
        raise FileNotFoundError(f"image upload not found: {reference}")
    mime_type = _mime_for_path(reference)
    if mime_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError("character reference must be a PNG, JPEG, or WebP image")
    endpoint = "/api/workflows/pixel_character_reskin/templates"
    response, catalog = _request_json(
        method="GET", url=_normalize_base_url(args.api_base, endpoint),
        headers=_base_headers(args.api_key), timeout=args.timeout, verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(catalog))
    template = _custom_workflow_catalog_item(catalog, "pixel_character_reskin", args.template_id)
    schema_version = str(template.get("schema_version") or "").strip()
    if not schema_version:
        raise ValueError("pixel character reskin catalog is missing the form version")

    project_id, thread_id = prepare_workflow_project_context(
        api_base=args.api_base, api_key=args.api_key, title="Pixel Character Reskin",
        project_id=args.project_id, thread_id=args.thread_id, timeout=args.timeout, verify=verify,
    )
    operation_id = f"pixel-character-reskin:{uuid.uuid4().hex}"
    request_message_id = _create_workflow_source_message(
        api_base=args.api_base, api_key=args.api_key, project_id=project_id, thread_id=thread_id,
        prompt=args.prompt.strip() or f"Reskin with {template['template_title']}",
        timeout=args.timeout, verify=verify, client_id=operation_id,
    )
    payload = {
        "schema_version": schema_version,
        "project_id": project_id,
        "thread_id": thread_id,
        "client_operation_id": operation_id,
        "values": {
            "prompt": args.prompt.strip(),
            "background_color": args.background_color,
            "resolution": args.resolution,
            "remove_bg_method": args.remove_bg_method,
        },
    }
    response, submitted = _request_json(
        method="POST",
        url=_normalize_base_url(args.api_base, f"{endpoint}/{quote(args.template_id, safe='')}/jobs"),
        headers={**_base_headers(args.api_key), "X-Meowa-Request-Message-Id": request_message_id},
        data={"payload": json.dumps(payload, ensure_ascii=False)},
        files=[("reference_image", (reference.name, reference.read_bytes(), mime_type))],
        timeout=args.timeout, verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(submitted))
    return submitted


def _extract_custom_workflow_output_urls(payload: dict[str, Any]) -> list[tuple[str, str]]:
    result = payload.get("result")
    raw_outputs = result.get("final_outputs") if isinstance(result, dict) else None
    exact_urls: list[tuple[str, str]] = []
    seen_urls: set[str] = set()
    for item in raw_outputs if isinstance(raw_outputs, list) else []:
        if not isinstance(item, dict):
            continue
        output_key = str(item.get("output_key") or "").strip()
        url = str(item.get("url") or "").strip()
        if not output_key or not url.startswith("https://") or url in seen_urls:
            continue
        seen_urls.add(url)
        exact_urls.append((output_key, url))
    return exact_urls


def _save_custom_workflow_outputs(
    *,
    output_root: str,
    workflow_id: str,
    final_payload: dict[str, Any],
    api_key: str,
    timeout: int,
    verify: bool,
    no_download: bool,
    api_base: str = DEFAULT_API_BASE,
    refresh_payload: Callable[[], dict[str, Any]] | None = None,
) -> tuple[Path, list[dict[str, Any]]]:
    output_dir = _predict_saved_dir(output_root, workflow_id)
    exact_urls = _extract_custom_workflow_output_urls(final_payload)

    downloads: list[dict[str, Any]] = []
    job_id = str(final_payload.get("job_id") or final_payload.get("api_job_id") or "").strip()
    succeeded = str(final_payload.get("status") or "").strip().lower() in {
        "success",
        "completed",
    }
    if succeeded and not no_download and not exact_urls:
        raise _compatibility_error(
            "successful custom workflow response contained no declared final outputs",
            job_id=job_id,
        )
    if not no_download:
        poll_for_refresh = refresh_payload
        if poll_for_refresh is None and str(api_key or "").strip() and job_id:
            poll_for_refresh = lambda: poll_job(
                api_base=api_base,
                api_key=api_key,
                api_job_id=job_id,
                timeout=timeout,
                verify=verify,
            )
        refresh_urls = None
        if poll_for_refresh is not None:
            def _refresh_custom_urls() -> list[tuple[str, str]]:
                refreshed = poll_for_refresh()
                if not isinstance(refreshed, dict):
                    return []
                return _extract_custom_workflow_output_urls(refreshed)
            refresh_urls = _refresh_custom_urls
        downloads = _download_named_urls(
            urls=exact_urls,
            output_dir=output_dir,
            timeout=timeout,
            verify=verify,
            headers=_base_headers(api_key),
            refresh_urls=refresh_urls,
        )
    manifest_path = output_dir / "final_outputs.json"
    manifest = {
        "status": str(final_payload.get("status") or "").strip(),
        "job_id": job_id,
        "outputs": [
            {"type": item.get("type"), "path": item.get("path"), "mime_type": item.get("mime_type")}
            for item in downloads
        ],
    }
    _save_json(manifest_path, manifest)
    downloads.insert(0, {"type": "manifest", "path": str(manifest_path)})
    return output_dir, downloads


ROOT_FILES = frozenset({'package.json', 'package-lock.json', 'game-assets.json', 'index.html', 'tsconfig.json',
                        'tsconfig.app.json', 'tsconfig.node.json', 'vite.config.ts',
                        'vite.config.js', 'README.md', '.gitignore'})
SOURCE_SUFFIXES = frozenset({'.ts', '.tsx', '.js', '.jsx', '.json', '.css', '.html', '.glsl',
                            '.vert', '.frag', '.wgsl', '.svg', '.png', '.jpg', '.jpeg', '.webp',
                            '.gif', '.avif', '.ico', '.mp3', '.ogg', '.wav', '.mp4', '.webm',
                            '.woff', '.woff2', '.ttf', '.gltf', '.glb', '.bin'})
PRIVATE_NAMES = frozenset({'auth.json', 'credentials.json', 'tokens.json', 'logs', 'tmp', 'cache',
                           'checkpoints', 'node_modules', 'dist'})


def game_source_file(name):
    path = PurePosixPath(name)
    if any(':' in part or part.rstrip(' .') != part for part in path.parts):
        return False
    return name in ROOT_FILES or (path.parts[0] in ('src', 'public')
        and path.suffix.lower() in SOURCE_SUFFIXES
        and not any(part.lower() in PRIVATE_NAMES or part.startswith('.') for part in path.parts))


def download_game_source(args: argparse.Namespace, project: str) -> dict[str, Any]:
    """Download only this owned project's declared source ZIP, never a job/media URL."""
    url = _normalize_base_url(args.api_base, f"/api/game-development/projects/{quote(project, safe='')}/source")
    maximum = 32 * 1024 ** 2 + 2000 * 1200
    with requests.post(url, json={}, headers=_request_headers_for_url(url, _base_headers(args.api_key)),
                       timeout=args.timeout, verify=not args.insecure, stream=True, allow_redirects=False) as response:
        if response.status_code != 200 or response.headers.get('content-type') != 'application/zip':
            raise RuntimeError('source_export_unavailable')
        content = bytearray()
        for chunk in response.iter_content(chunk_size=65536):
            content.extend(chunk)
            if len(content) > maximum:
                raise ValueError('source_export_limit')
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        names = set();total = 0
        for item in archive.infolist():
            name = item.filename
            parts = name.split('/')
            if (name in names or not name or name.startswith('/') or '\\' in name
                    or any(part in ('', '.', '..') or ':' in part or part.rstrip(' .') != part for part in parts)
                    or any(ord(c) < 32 or ord(c) == 127 for c in name)
                    or not game_source_file(name) or item.compress_type != zipfile.ZIP_STORED
                    or (item.external_attr >> 16) & 0o170000 not in (0, 0o100000)
                    or item.file_size > 8 * 1024 ** 2):
                raise ValueError('invalid_source_export')
            names.add(name);total += item.file_size
        if not names or len(names) > 2000 or total > 32 * 1024 ** 2 or archive.testzip() is not None:
            raise ValueError('invalid_source_export')
    destination = Path(args.output_dir or '.').expanduser()
    destination.mkdir(parents=True, exist_ok=True)
    filename = destination / f'game-source-{uuid.uuid4().hex}.zip'
    with tempfile.NamedTemporaryFile(dir=destination) as staging:
        staging.write(content);staging.flush();os.fsync(staging.fileno())
        os.link(staging.name, filename)  # Publish only a complete archive; never overwrite.
    return {'project_id': project, 'source_file': str(filename)}


def game_development(args: argparse.Namespace) -> dict[str, Any]:
    """Mirror the authenticated workbench without persisting responses or downloading files."""
    action = args.command.removeprefix("game-development-")

    def request(method: str, endpoint: str, body=None, params=None, allow_missing=False):
        response, payload = _request_json(
            method=method, url=_normalize_base_url(args.api_base, endpoint),
            headers={**_base_headers(args.api_key), "Accept": "application/json"},
            timeout=args.timeout, verify=not args.insecure, json_body=body, params=params,
        )
        if allow_missing and response.status_code == 404:
            return None
        if response.status_code >= 400:
            code = payload.get("detail") if isinstance(payload, dict) else None
            if response.status_code == 409 and code in ("environment_limit", "service_paused", "publication_changed", "build_changed", "asset_quota_exceeded"):
                raise RuntimeError(code)
            raise RuntimeError(f"game_development_request_failed ({response.status_code})")
        if not isinstance(payload, dict):
            raise RuntimeError("game_development_response_invalid")
        return payload

    if action == "capabilities":
        return {"enabled": request("GET", "/api/game-development/capabilities").get("enabled") is True}
    if action == "list":
        if not 1 <= args.limit <= 24 or args.offset < 0 or len(args.q) > 512:
            raise ValueError("invalid game pagination")
        payload = request("GET", "/api/game-development/projects", params={"q": args.q.strip(), "limit": args.limit, "offset": args.offset})
        items = payload.get("items")
        if (not isinstance(items, list) or len(items) > args.limit or type(payload.get("total")) is not int
                or payload["total"] < 0 or payload.get("limit") != args.limit or payload.get("offset") != args.offset):
            raise RuntimeError("game_development_response_invalid")
        safe = []
        for item in items:
            if (not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]
                    or "play_url" not in item or not isinstance(item.get("title"), str) or type(item.get("created_at")) is not int
                    or type(item.get("updated_at")) is not int or item.get("publication_status") not in ("draft", "published", "unavailable")):
                raise RuntimeError("game_development_response_invalid")
            play_url = item.get("play_url")
            if item["publication_status"] == "published":
                url = urlparse(play_url or "")
                if (url.scheme != "https" or url.username or url.password or not url.hostname
                        or not re.fullmatch(r"[0-9a-f]{32}\.[a-z0-9.-]+", url.hostname)
                        or url.path != "/" or url.query or url.fragment):
                    raise RuntimeError("game_development_response_invalid")
            elif play_url is not None:
                raise RuntimeError("game_development_response_invalid")
            safe.append({key: item[key] for key in ("id", "title", "created_at", "updated_at", "publication_status", "play_url")})
        return {"items": safe, "total": payload["total"], "limit": args.limit, "offset": args.offset}
    project = str(args.project_id or "").strip()
    if action == "create":
        prompt = args.prompt.strip()
        if not 1 <= len(prompt) <= 8000:
            raise ValueError("prompt must contain 1 to 8000 characters")
        title = prompt.split("\n", 1)[0].rstrip("\r")[:40].strip()
        project = project or str(uuid.uuid4())
    if not 1 <= len(project) <= 255:
        raise ValueError("project ID must contain 1 to 255 characters")
    if action == 'export':
        return download_game_source(args, project)
    if action == "create":
        # Emit the durable identity before I/O so uncertain creates can be retried.
        print(_format_json_for_display({"project_id": project}), flush=True)
        payload = request("POST", "/api/game-development/projects", {"id": project, "title": title, "initial_prompt": prompt})
        if payload.get("id") != project:
            raise RuntimeError("game_development_response_invalid")
        return {"project_id": project}

    path = f"/api/game-development/projects/{quote(project, safe='')}"
    if action == "open":
        payload = request("POST", path + "/session", {})
    elif action == "read":
        if not 0 <= args.after <= 9007199254740991:
            raise ValueError("invalid replay cursor")
        payload = request("GET", path + "/session", params={"after": args.after})
    elif action == "run":
        prompt = args.prompt.strip()
        request_id = args.request_id or str(uuid.uuid4())
        if not 1 <= len(prompt) <= 8000 or not re.fullmatch(r"[a-zA-Z0-9-]{16,64}", request_id):
            raise ValueError("invalid prompt or request ID")
        print(_format_json_for_display({"project_id": project, "request_id": request_id}), flush=True)
        payload = request("POST", path + "/turns", {"prompt": prompt, "request_id": request_id})
    elif action == "cancel":
        if not 1 <= len(args.turn_id) <= 64:
            raise ValueError("invalid turn ID")
        payload = request("POST", path + f"/turns/{quote(args.turn_id, safe='')}/cancel", {})
    elif action == "preview":
        payload = request("POST", path + "/preview", {})
    elif action == "assets":
        payload = request("GET", path + "/assets")
    elif action == "import":
        source_url = args.source_url.strip()
        if not 1 <= len(source_url) <= 2048:
            raise ValueError("source URL must contain 1 to 2048 characters")
        payload = request("POST", path + "/assets", {"source_url": source_url})
    elif action == "publication":
        payload = request("GET", path + "/publication")
    elif action in ("publish", "unpublish"):
        if not 0 <= args.revision <= 9007199254740991 or not 0 <= args.generation <= 9007199254740991:
            raise ValueError("invalid publication identity")
        body = {"revision": args.revision, "generation": args.generation}
        if action == "publish":
            if not re.fullmatch(r"[0-9a-f]{64}", args.build_id):
                raise ValueError("invalid build ID")
            body["build_id"] = args.build_id
        payload = request("POST", path + ("/publication" if action == "publish" else "/publication/unpublish"), body)
    else:
        raise ValueError("unknown game development action")
    if payload.get("project_id") != project:
        raise RuntimeError("game_development_response_invalid")

    def fields(value, names):
        return {name: value[name] for name in names if name in value and isinstance(value[name], (str, bool, int, type(None)))}

    if action in ("assets", "import"):
        files = payload.get("files") if action == "assets" else [payload.get("asset")]
        if not isinstance(files, list) or len(files) > 64:
            raise RuntimeError("game_development_response_invalid")
        safe = []
        types = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
        for value in files:
            if (not isinstance(value, dict) or not isinstance(value.get("path"), str)
                    or not re.fullmatch(r"imported/[0-9a-f]{64}\.(png|jpg|gif|webp)", value["path"])
                    or value.get("mime_type") != types[value["path"].rsplit(".", 1)[1]]
                    or type(value.get("bytes")) is not int or not 1 <= value["bytes"] <= 8 * 1024 ** 2):
                raise RuntimeError("game_development_response_invalid")
            safe.append(fields(value, ("path", "mime_type", "bytes")))
        if len({item["path"] for item in safe}) != len(safe) or sum(item["bytes"] for item in safe) > 16 * 1024 ** 2:
            raise RuntimeError("game_development_response_invalid")
        return {"project_id": project, **({"files": safe} if action == "assets" else {"asset": safe[0]})}
    if action == "preview":
        return fields(payload, ("project_id", "state", "url", "expires_at"))
    if action in ("publication", "publish", "unpublish"):
        result = fields(payload, ("project_id", "revision", "generation"))
        for name, names in (("candidate", ("id", "created_at", "files", "bytes")),
                            ("release", ("id", "build_id", "published_at", "url"))):
            value = payload.get(name)
            result[name] = fields(value, names) if isinstance(value, dict) else None
        return result
    result = fields(payload, ("id", "project_id", "execution_ready", "environment_state", "revision", "generation", "next_cursor", "has_more"))
    for name, names in (
        ("service", ("code", "revision")),
        ("checkpoint", ("created_at", "files", "bytes", "validated")),
    ):
        value = payload.get(name)
        result[name] = fields(value, names) if isinstance(value, dict) else None
    for name, names in (
        ("turns", ("id", "prompt", "state", "created_at")),
        ("events", ("seq", "kind", "item_id", "text", "status", "code")),
    ):
        result[name] = [fields(value, names) for value in payload.get(name, []) if isinstance(value, dict)]
    return result


def _game_design_api_request(
    *,
    method: str,
    api_base: str,
    api_key: str,
    endpoint: str,
    timeout: int,
    verify: bool,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    response, payload = _request_json(
        method=method,
        url=_normalize_base_url(api_base, endpoint),
        headers={**_base_headers(api_key), "Accept": "application/json"},
        timeout=timeout,
        verify=verify,
        params=params,
        json_body=json_body,
    )
    if response.status_code >= 400:
        detail = payload.get("detail") if isinstance(payload, dict) else None
        if (
            response.status_code == 402
            and isinstance(detail, dict)
            and detail.get("error") == "game_designer_credits_exhausted"
        ):
            raise GameDesignerCreditsExhaustedError(
                f"{str(detail.get('message') or 'Credits are insufficient. Recharge to continue?').strip()} "
                f"required_credits={max(0, int(detail.get('requiredCredits') or 0))} "
                f"available_credits={max(0, int(detail.get('availableCredits') or 0))} "
                f"recharge_url={str(detail.get('rechargeUrl') or '').strip()}"
            )
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def _create_game_design_project(
    *,
    api_base: str,
    api_key: str,
    title: str,
    timeout: int,
    verify: bool,
) -> str:
    payload = _game_design_api_request(
        method="POST",
        api_base=api_base,
        api_key=api_key,
        endpoint="/api/projects",
        timeout=timeout,
        verify=verify,
        json_body={"title": title, "projectTitleSource": "manual"},
    )
    project_id = str(payload.get("id") or "").strip()
    if not project_id:
        raise SkillCompatibilityError("project create response is missing id")
    return project_id


def _create_game_design_thread(
    *,
    api_base: str,
    api_key: str,
    project_id: str,
    timeout: int,
    verify: bool,
) -> str:
    payload = _game_design_api_request(
        method="POST",
        api_base=api_base,
        api_key=api_key,
        endpoint=f"/api/projects/{quote(project_id, safe='')}/threads",
        timeout=timeout,
        verify=verify,
        json_body={"title": "Game Designer", "kind": "agent"},
    )
    thread_id = str(payload.get("id") or "").strip()
    if not thread_id:
        raise SkillCompatibilityError("agent thread create response is missing id")
    return thread_id


def _create_spine_project_context(
    *,
    api_base: str,
    api_key: str,
    timeout: int,
    verify: bool,
) -> tuple[str, str]:
    payload = _game_design_api_request(
        method="POST",
        api_base=api_base,
        api_key=api_key,
        endpoint="/api/projects",
        timeout=timeout,
        verify=verify,
        json_body={"title": "Spine Agent", "projectTitleSource": "manual"},
    )
    project_id = str(payload.get("id") or "").strip()
    thread_id = str(payload.get("activeThreadId") or "").strip()
    if not thread_id:
        threads = payload.get("threads")
        if isinstance(threads, list):
            thread_id = next(
                (
                    str(item.get("id") or "").strip()
                    for item in threads
                    if isinstance(item, dict) and str(item.get("id") or "").strip()
                ),
                "",
            )
    if not project_id or not thread_id:
        raise SkillCompatibilityError("project create response is missing Spine project context")
    return project_id, thread_id


def _create_spine_thread(
    *,
    api_base: str,
    api_key: str,
    project_id: str,
    timeout: int,
    verify: bool,
) -> str:
    payload = _game_design_api_request(
        method="POST",
        api_base=api_base,
        api_key=api_key,
        endpoint=f"/api/projects/{quote(project_id, safe='')}/threads",
        timeout=timeout,
        verify=verify,
        json_body={"title": "Spine Agent", "kind": "global"},
    )
    thread_id = str(payload.get("id") or "").strip()
    if not thread_id:
        raise SkillCompatibilityError("thread create response is missing id")
    return thread_id


def prepare_workflow_project_context(
    *, api_base: str, api_key: str, title: str, project_id: str = "",
    thread_id: str = "", timeout: int = DEFAULT_TIMEOUT, verify: bool = True,
) -> tuple[str, str]:
    if thread_id and not project_id:
        raise ValueError("--thread-id requires --project-id")
    if project_id and thread_id:
        return project_id, thread_id
    payload = _game_design_api_request(
        method="GET" if project_id else "POST", api_base=api_base, api_key=api_key,
        endpoint=f"/api/projects/{quote(project_id, safe='')}" if project_id else "/api/projects",
        timeout=timeout, verify=verify,
        **({} if project_id else {"json_body": {"title": title, "projectTitleSource": "manual"}}),
    )
    project_id = str(payload.get("id") or project_id).strip()
    if not project_id:
        raise SkillCompatibilityError("project response is missing id")
    thread_id = str(payload.get("activeThreadId") or "").strip()
    if not thread_id:
        thread_id = next((str(item.get("id") or "").strip() for item in payload.get("threads") or []
                          if isinstance(item, dict) and item.get("kind") == "global" and item.get("id")), "")
    if not thread_id:
        thread = _game_design_api_request(
            method="POST", api_base=api_base, api_key=api_key,
            endpoint=f"/api/projects/{quote(project_id, safe='')}/threads",
            timeout=timeout, verify=verify, json_body={"title": title, "kind": "global"},
        )
        thread_id = str(thread.get("id") or "").strip()
    if not thread_id:
        raise SkillCompatibilityError("project response is missing thread context")
    print(f"[INFO] project_id={project_id} thread_id={thread_id}", flush=True)
    return project_id, thread_id


def _create_workflow_source_message(
    *,
    api_base: str,
    api_key: str,
    project_id: str,
    thread_id: str,
    prompt: str,
    timeout: int,
    verify: bool,
    client_id: str = "",
) -> str:
    cleaned_prompt = str(prompt or "").strip()
    client_id = client_id or f"skill_spine_{uuid.uuid4().hex}"
    payload = _game_design_api_request(
        method="POST",
        api_base=api_base,
        api_key=api_key,
        endpoint=(
            f"/api/projects/{quote(project_id, safe='')}/threads/"
            f"{quote(thread_id, safe='')}/messages"
        ),
        timeout=timeout,
        verify=verify,
        json_body={
            "clientId": client_id,
            "idempotencyKey": client_id,
            "role": "user",
            "parts": [{"type": "text", "content": cleaned_prompt}],
            "status": "completed",
        },
    )
    message_id = str(payload.get("id") or "").strip()
    if not message_id:
        raise SkillCompatibilityError("message create response is missing id")
    return message_id


def prepare_spine_submission_context(
    *,
    api_base: str,
    api_key: str,
    prompt: str,
    project_id: str = "",
    thread_id: str = "",
    source_message_id: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> tuple[str, str, str]:
    resolved_project_id = str(project_id or "").strip()
    resolved_thread_id = str(thread_id or "").strip()
    resolved_message_id = str(source_message_id or "").strip()
    if resolved_thread_id and not resolved_project_id:
        raise ValueError("--thread-id requires --project-id")
    if resolved_message_id and (not resolved_project_id or not resolved_thread_id):
        raise ValueError("--source-message-id requires --project-id and --thread-id")
    if not resolved_project_id:
        resolved_project_id, resolved_thread_id = _create_spine_project_context(
            api_base=api_base,
            api_key=api_key,
            timeout=timeout,
            verify=verify,
        )
    elif not resolved_thread_id:
        resolved_thread_id = _create_spine_thread(
            api_base=api_base,
            api_key=api_key,
            project_id=resolved_project_id,
            timeout=timeout,
            verify=verify,
        )
    if not resolved_message_id:
        resolved_message_id = _create_workflow_source_message(
            api_base=api_base,
            api_key=api_key,
            project_id=resolved_project_id,
            thread_id=resolved_thread_id,
            prompt=prompt,
            timeout=timeout,
            verify=verify,
        )
    return resolved_project_id, resolved_thread_id, resolved_message_id


def submit_game_design_message(
    *,
    api_base: str,
    api_key: str,
    prompt: str,
    project_id: str,
    thread_id: str,
    locale: str,
    timeout: int,
    verify: bool,
) -> dict[str, Any]:
    cleaned_prompt = str(prompt or "").strip()
    if not cleaned_prompt:
        raise ValueError("prompt is required")
    if len(cleaned_prompt) > 20_000:
        raise ValueError("prompt exceeds the 20,000 character Skill limit")
    client_id = f"skill_game_design_{int(time.time() * 1000)}_{hashlib.sha256(cleaned_prompt.encode('utf-8')).hexdigest()[:10]}"
    payload = _game_design_api_request(
        method="POST",
        api_base=api_base,
        api_key=api_key,
        endpoint=(
            f"/api/projects/{quote(project_id, safe='')}/threads/"
            f"{quote(thread_id, safe='')}/agent/messages"
        ),
        timeout=timeout,
        verify=verify,
        json_body={
            "clientId": client_id,
            "kind": "user_message",
            "text": cleaned_prompt,
            "settings": {
                "agentProfile": "game_designer",
                "qualityMode": "standard",
                "budgetCapCredits": 200,
                "autoExecuteTools": True,
                "confirmPaidTools": False,
                "responseLocale": locale,
            },
        },
    )
    job = payload.get("job")
    if not isinstance(job, dict) or not str(job.get("jobId") or "").strip():
        raise SkillCompatibilityError("Game Designer submit response is missing job.jobId")
    return payload


def _public_game_design_event(event: Any) -> dict[str, Any] | None:
    if not isinstance(event, dict):
        return None
    kind = str(event.get("kind") or "").strip()
    payload = event.get("payload")
    if not isinstance(payload, dict):
        return None
    if kind == "assistant_message":
        text = str(payload.get("text") or "").strip()
        return {"kind": kind, "text": text} if text else None
    if kind == "finish":
        summary = str(payload.get("summary") or "").strip()
        result = {
            "kind": kind,
            "summary": summary,
            "finish_status": str(payload.get("finishStatus") or "").strip(),
        }
        if payload.get("rechargeRequired") is True:
            result["recharge_required"] = True
            recharge_url = str(payload.get("rechargeUrl") or "").strip()
            if recharge_url:
                result["recharge_url"] = recharge_url
        return result
    if kind == "model_call":
        result = {"kind": kind}
        for public_key, api_key in (
            ("estimated_credits", "estimatedCredits"),
            ("calculated_credits", "calculatedCredits"),
            ("charged_credits", "chargedCredits"),
            ("monthly_free_credits_applied", "monthlyFreeCreditsApplied"),
            ("monthly_free_credits_remaining", "monthlyFreeCreditsRemaining"),
            ("gross_charged_credits", "grossChargedCredits"),
            ("refunded_credits", "refundedCredits"),
            ("net_charged_credits", "netChargedCredits"),
            ("remaining_credits", "remainingCredits"),
            ("input_tokens", "inputTokens"),
            ("cached_input_tokens", "cachedInputTokens"),
            ("output_tokens", "outputTokens"),
        ):
            value = payload.get(api_key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                result[public_key] = value
        result["credits_exhausted"] = payload.get("creditsExhausted") is True
        return result
    if kind == "ask_user":
        options = []
        for option in payload.get("options") or []:
            if not isinstance(option, dict):
                continue
            options.append(
                {
                    "id": str(option.get("id") or "").strip(),
                    "label": str(option.get("label") or "").strip(),
                    "description": str(option.get("description") or "").strip(),
                }
            )
        return {
            "kind": kind,
            "prompt": str(payload.get("prompt") or "").strip(),
            "options": options,
        }
    return None


def poll_game_design_until_done(
    *,
    api_base: str,
    api_key: str,
    project_id: str,
    thread_id: str,
    api_job_id: str,
    timeout: int,
    max_wait: int,
    poll_interval: float,
    verify: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    deadline = time.monotonic() + max(1, int(max_wait))
    after_seq = 0
    public_events: list[dict[str, Any]] = []
    latest_job: dict[str, Any] = {}
    while True:
        try:
            payload = _game_design_api_request(
                method="GET",
                api_base=api_base,
                api_key=api_key,
                endpoint=(
                    f"/api/projects/{quote(project_id, safe='')}/threads/"
                    f"{quote(thread_id, safe='')}/agent/events"
                ),
                timeout=timeout,
                verify=verify,
                params={"jobId": api_job_id, "after_seq": after_seq, "limit": 500},
            )
        except (requests.RequestException, ValueError) as exc:
            print(f"[WARN] game-design poll request failed: {exc}", file=sys.stderr)
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"Game Designer job did not finish within {max_wait}s; recover with "
                    f"game-design-poll --project-id {project_id} --thread-id {thread_id} "
                    f"--api-job-id {api_job_id}"
                ) from exc
            time.sleep(max(0.2, float(poll_interval)))
            continue
        job = payload.get("job")
        if not isinstance(job, dict):
            raise SkillCompatibilityError("Game Designer poll response is missing job")
        latest_job = job
        for event in payload.get("events") or []:
            public_event = _public_game_design_event(event)
            if public_event is not None:
                public_events.append(public_event)
                if public_event.get("kind") == "model_call":
                    print(
                        "[INFO] game-design billing "
                        f"calculated={public_event.get('calculated_credits', 0)} "
                        f"free={public_event.get('monthly_free_credits_applied', 0)} "
                        f"charged={public_event.get('charged_credits', 0)} "
                        f"free_remaining={public_event.get('monthly_free_credits_remaining', 0)} "
                        f"remaining={public_event.get('remaining_credits', 0)}"
                    )
                elif (
                    public_event.get("kind") == "finish"
                    and public_event.get("recharge_required") is True
                ):
                    print(
                        "[INFO] game-design "
                        f"{public_event.get('summary', 'Credits are insufficient. Recharge to continue?')} "
                        f"recharge_url={public_event.get('recharge_url', '')}"
                    )
        try:
            after_seq = max(after_seq, int(payload.get("nextAfterSeq") or after_seq))
        except (TypeError, ValueError):
            pass
        status = str(job.get("status") or "").strip().lower()
        _print_status("[INFO] game-design", job)
        if status in TERMINAL_JOB_STATUSES:
            return latest_job, public_events
        if status not in ACTIVE_JOB_STATUSES:
            raise SkillCompatibilityError(f"Game Designer returned unknown job status {status!r}")
        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"Game Designer job did not finish within {max_wait}s; recover with "
                f"game-design-poll --project-id {project_id} --thread-id {thread_id} "
                f"--api-job-id {api_job_id}"
            )
        time.sleep(max(0.2, float(poll_interval)))


def _safe_game_design_document_path(value: Any) -> PurePosixPath:
    raw = str(value or "").strip().replace("\\", "/")
    path = PurePosixPath(raw)
    if not raw or path.is_absolute() or ".." in path.parts or path.suffix.lower() != ".md":
        raise SkillCompatibilityError("Game Designer returned an unsafe document path")
    return path


def save_game_design_outputs(
    *,
    api_base: str,
    api_key: str,
    project_id: str,
    thread_id: str,
    api_job_id: str,
    job: dict[str, Any],
    public_events: list[dict[str, Any]],
    output_root: str,
    timeout: int,
    verify: bool,
) -> tuple[Path, dict[str, Any]]:
    output_dir = _predict_saved_dir(output_root, api_job_id)
    documents_dir = output_dir / "design_docs"
    tree = _game_design_api_request(
        method="GET",
        api_base=api_base,
        api_key=api_key,
        endpoint=f"/api/projects/{quote(project_id, safe='')}/design-docs/tree",
        timeout=timeout,
        verify=verify,
    )
    saved_documents: list[dict[str, Any]] = []
    for item in tree.get("files") or []:
        if not isinstance(item, dict):
            continue
        document_path = _safe_game_design_document_path(item.get("path"))
        document = _game_design_api_request(
            method="GET",
            api_base=api_base,
            api_key=api_key,
            endpoint=f"/api/projects/{quote(project_id, safe='')}/design-docs/file",
            timeout=timeout,
            verify=verify,
            params={"path": str(document_path)},
        )
        content = str(document.get("content") or "")
        if len(content.encode("utf-8")) > GAME_DESIGN_MAX_DOCUMENT_BYTES:
            raise SkillCompatibilityError(f"Game Designer document is too large: {document_path}")
        local_path = documents_dir.joinpath(*document_path.parts)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text(content, encoding="utf-8")
        saved_documents.append(
            {
                "path": str(document_path),
                "revision": max(0, int(document.get("revision") or 0)),
                "local_path": str(local_path),
            }
        )

    last_message = next(
        (
            event.get("summary") or event.get("text") or event.get("prompt")
            for event in reversed(public_events)
            if event.get("summary") or event.get("text") or event.get("prompt")
        ),
        "",
    )
    ask_user = next(
        (event for event in reversed(public_events) if event.get("kind") == "ask_user"),
        None,
    )
    billing = job.get("modelTokenBilling")
    safe_billing = None
    if isinstance(billing, dict):
        safe_billing = {}
        pricing_version = str(billing.get("pricingVersion") or "").strip()
        if pricing_version:
            safe_billing["pricing_version"] = pricing_version
        for public_key, api_key in (
            ("estimated_credits", "estimatedCredits"),
            ("calculated_credits", "calculatedCredits"),
            ("charged_credits", "chargedCredits"),
            ("monthly_free_marketing_tokens", "monthlyFreeMarketingTokens"),
            ("monthly_free_credits", "monthlyFreeCredits"),
            ("monthly_free_credits_applied", "monthlyFreeCreditsApplied"),
            ("monthly_free_credits_refunded", "monthlyFreeCreditsRefunded"),
            ("monthly_free_credits_remaining", "monthlyFreeCreditsRemaining"),
            ("gross_charged_credits", "grossChargedCredits"),
            ("refunded_credits", "refundedCredits"),
            ("net_charged_credits", "netChargedCredits"),
            ("remaining_credits", "remainingCredits"),
            ("input_tokens", "inputTokens"),
            ("cached_input_tokens", "cachedInputTokens"),
            ("uncached_input_tokens", "uncachedInputTokens"),
            ("output_tokens", "outputTokens"),
            ("reasoning_output_tokens", "reasoningOutputTokens"),
            ("total_tokens", "totalTokens"),
        ):
            value = billing.get(api_key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                safe_billing[public_key] = value
        if billing.get("serverFailureRefunded") is True:
            safe_billing["server_failure_refunded"] = True
        for public_key, api_key in (
            ("monthly_free_plan_id", "monthlyFreePlanId"),
            ("monthly_free_period_start", "monthlyFreePeriodStart"),
            ("monthly_free_reset_at", "monthlyFreeResetAt"),
            ("monthly_reset_timezone", "monthlyResetTimezone"),
        ):
            value = str(billing.get(api_key) or "").strip()
            if value:
                safe_billing[public_key] = value
        safe_billing["credits_exhausted"] = billing.get("creditsExhausted") is True
    manifest: dict[str, Any] = {
        "format_version": 1,
        "project_id": project_id,
        "thread_id": thread_id,
        "api_job_id": api_job_id,
        "status": str(job.get("status") or "").strip(),
        "stage": str(job.get("stage") or "").strip(),
        "assistant_message": str(last_message or "").strip(),
        "model_token_billing": safe_billing,
        "documents": saved_documents,
    }
    if ask_user is not None:
        manifest["ask_user"] = {
            "prompt": str(ask_user.get("prompt") or "").strip(),
            "options": list(ask_user.get("options") or []),
        }
    output_dir.mkdir(parents=True, exist_ok=True)
    _save_json(output_dir / "game_design_outputs.json", manifest)
    return output_dir, manifest


def poll_job_until_done(
    *,
    jobs_url: str,
    api_key: str,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> dict[str, Any]:
    deadline = time.time() + max(max_wait, 1)
    headers = _base_headers(api_key)
    final_payload: dict[str, Any] | None = None
    while time.time() <= deadline:
        try:
            _, payload = _request_json(
                method="GET",
                url=jobs_url,
                headers=headers,
                timeout=timeout,
                verify=verify,
            )
        except (requests.RequestException, ValueError) as exc:
            print(f"[WARN] poll request failed: {exc}", file=sys.stderr)
            time.sleep(max(poll_interval, 0.1))
            continue

        _print_status("[INFO]", payload)
        _validate_job_payload(payload)
        status = str(payload.get("status") or "").strip().lower()
        if status in TERMINAL_JOB_STATUSES:
            final_payload = payload
            break
        if status not in ACTIVE_JOB_STATUSES:
            print(f"[WARN] unexpected intermediate status: {status}", file=sys.stderr)
        time.sleep(max(poll_interval, 0.1))

    if final_payload is None:
        raise TimeoutError(f"polling timed out after {max_wait}s")
    return final_payload


def _public_template_catalog(
    payload: dict[str, Any],
    *,
    workflow_id: str = "",
) -> dict[str, Any]:
    templates: list[dict[str, Any]] = []
    normalized_workflow_id = str(workflow_id or "").strip()
    for raw_template in payload.get("templates") or []:
        if not isinstance(raw_template, dict):
            continue
        if normalized_workflow_id and str(raw_template.get("workflow_id") or "").strip() != normalized_workflow_id:
            continue
        template_name = str(raw_template.get("template_name") or "").strip()
        if not template_name:
            continue
        public_template: dict[str, Any] = {
            "template_name": template_name,
            "display_name": str(raw_template.get("display_name") or template_name),
            "description": str(raw_template.get("description") or ""),
            "labels": [str(label) for label in raw_template.get("labels") or [] if str(label).strip()],
            "output_size": str(raw_template.get("output_size") or ""),
        }
        output_size_px = raw_template.get("output_size_px")
        if isinstance(output_size_px, int) and output_size_px > 0:
            public_template["output_size_px"] = output_size_px

        defaults = raw_template.get("default_params")
        if isinstance(defaults, dict):
            target_count = defaults.get("target_count")
            if isinstance(target_count, int) and target_count > 0:
                public_template["default_count"] = target_count
            resolution = str(defaults.get("resolution") or "").strip()
            if resolution:
                public_template["default_resolution"] = resolution
            aspect_ratio = str(defaults.get("aspect_ratio") or "").strip()
            if aspect_ratio:
                public_template["default_aspect_ratio"] = aspect_ratio
            remove_bg_method = str(defaults.get("remove_bg_method") or "").strip().lower()
            if normalized_workflow_id == PIXEL_GENERAL_WORKFLOW_ID:
                remove_bg_method = "none"
            if remove_bg_method in {"none", "standard", "advanced"}:
                public_template["default_background_removal"] = remove_bg_method

            if normalized_workflow_id == PIXEL_GENERAL_WORKFLOW_ID:
                output_aspect_ratio = str(
                    defaults.get("output_aspect_ratio") or defaults.get("aspect_ratio") or ""
                ).strip()
                output_size = str(raw_template.get("output_size") or "large").strip()
                ratio_label = output_aspect_ratio or "flexible"
                public_template["display_name"] = f"Large Pixel Canvas — {ratio_label} / {output_size}"
                public_template["description"] = (
                    f"A {ratio_label} large-pixel canvas for scenes, illustrations, characters, "
                    "buildings, and other game assets."
                )
                public_template["labels"] = ["pixel", "large", ratio_label, output_size]
                if output_aspect_ratio:
                    public_template["default_aspect_ratio"] = output_aspect_ratio

        directions = [str(direction) for direction in raw_template.get("directions") or [] if str(direction).strip()]
        if raw_template.get("supports_direction") and directions:
            public_template["directions"] = directions
            default_direction = str(raw_template.get("default_direction") or "").strip()
            if default_direction:
                public_template["default_direction"] = default_direction
        if raw_template.get("is_beta"):
            public_template["is_beta"] = True
        templates.append(public_template)
    return {"templates": templates}


def pixel_gen_template_info(
    *,
    api_base: str,
    api_key: str,
    workflow_id: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, "/api/pixel-gen/template-info")
    response, payload = _request_json(
        method="GET",
        url=url,
        headers=_base_headers(api_key),
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return _public_template_catalog(payload, workflow_id=workflow_id)


def validate_pixel_general_template(
    *,
    api_base: str,
    api_key: str,
    template_name: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> None:
    catalog = pixel_gen_template_info(
        api_base=api_base,
        api_key=api_key,
        workflow_id=PIXEL_GENERAL_WORKFLOW_ID,
        timeout=timeout,
        verify=verify,
    )
    supported_names = {
        str(template.get("template_name") or "").strip()
        for template in catalog.get("templates") or []
        if isinstance(template, dict)
    }
    if template_name not in supported_names:
        raise ValueError(
            f"unsupported large-pixel preset: {template_name}. "
            "Run large-pixel-template-info to list the available presets."
        )


def submit_pixel_gen(
    *,
    api_base: str,
    api_key: str,
    template_name: str,
    requirement: str,
    template_config: dict[str, Any] | None = None,
    job_name: str = "",
    aspect_ratio: str = "1:1",
    reference_file: str = "",
    reference_files: list[str] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    submit_url = _normalize_base_url(api_base, "/api/pixel-gen")
    data: dict[str, str] = {
        "template_name": template_name,
        "template_config": json.dumps(template_config or {}, ensure_ascii=False),
        "requirement": requirement,
        "aspect_ratio": aspect_ratio,
    }
    if job_name:
        data["job_name"] = job_name
    files: list[tuple[str, tuple[str, bytes, str]]] | None = None
    if str(reference_file or "").strip():
        path = Path(reference_file).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"reference file not found: {path}")
        files = [("reference_file", (path.name, path.read_bytes(), _mime_for_path(path)))]
    for raw_path in reference_files or []:
        if not str(raw_path or "").strip():
            continue
        path = Path(raw_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"reference file not found: {path}")
        if files is None:
            files = []
        files.append(("reference_files", (path.name, path.read_bytes(), _mime_for_path(path))))

    response, payload = _request_json(
        method="POST",
        url=submit_url,
        headers=_base_headers(api_key),
        data=data,
        files=files,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def poll_pixel_gen_job(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, "/api/pixel-gen/jobs")
    response, payload = _request_json(
        method="GET",
        url=url,
        headers=_base_headers(api_key),
        params={"id": api_job_id},
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    _validate_job_payload(payload, expected_job_id=api_job_id)
    return payload


def _wait_for_terminal_payload(
    *,
    poll_once: Callable[[], dict[str, Any]],
    label: str,
    terminal_statuses: set[str],
    max_wait: int,
    poll_interval: float,
) -> dict[str, Any]:
    deadline = time.monotonic() + max(max_wait, 1)
    while time.monotonic() <= deadline:
        try:
            payload = poll_once()
        except (requests.RequestException, ValueError) as exc:
            print(f"[WARN] {label} poll request failed: {exc}", file=sys.stderr)
            time.sleep(max(poll_interval, 0.1))
            continue

        _print_status("[INFO]", payload)
        status = str(payload.get("status") or "").strip().lower()
        if status in terminal_statuses:
            return payload
        if status not in ACTIVE_JOB_STATUSES:
            print(f"[WARN] unexpected intermediate status: {status}", file=sys.stderr)
        time.sleep(max(poll_interval, 0.1))

    raise TimeoutError(f"{label} polling timed out after {max_wait}s")


def wait_pixel_gen_job(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> dict[str, Any]:
    return _wait_for_terminal_payload(
        poll_once=lambda: poll_pixel_gen_job(
            api_base=api_base,
            api_key=api_key,
            api_job_id=api_job_id,
            timeout=timeout,
            verify=verify,
        ),
        label="pixel-gen",
        terminal_statuses=TERMINAL_JOB_STATUSES,
        max_wait=max_wait,
        poll_interval=poll_interval,
    )


def run_pixel_gen(
    *,
    api_base: str,
    api_key: str,
    template_name: str,
    requirement: str,
    template_config: dict[str, Any] | None = None,
    job_name: str = "",
    aspect_ratio: str = "1:1",
    reference_file: str = "",
    reference_files: list[str] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_pixel_gen(
        api_base=api_base,
        api_key=api_key,
        template_name=template_name,
        requirement=requirement,
        template_config=template_config,
        job_name=job_name,
        aspect_ratio=aspect_ratio,
        reference_file=reference_file,
        reference_files=reference_files,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("api_job_id") or "").strip()
    if not api_job_id:
        raise RuntimeError("pixel-gen submit response missing api_job_id")
    print(f"[INFO] submitted api_job_id={api_job_id}")
    final_payload = wait_pixel_gen_job(
        api_base=api_base,
        api_key=api_key,
        api_job_id=api_job_id,
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def pixel_gen_history(
    *,
    api_base: str,
    api_key: str,
    limit: int = 20,
    offset: int = 0,
    status: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, "/api/pixel-gen/history")
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if status:
        params["status"] = status
    response, payload = _request_json(
        method="GET",
        url=url,
        headers=_base_headers(api_key),
        params=params,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def pixel_gen_cancel(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, f"/api/pixel-gen/jobs/{api_job_id}/cancel")
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def pixel_gen_download(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    output_dir: str,
    output_index: int | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> Path:
    if output_index is None:
        url = _normalize_base_url(api_base, f"/api/pixel-gen/jobs/{api_job_id}/download")
    else:
        url = _normalize_base_url(api_base, f"/api/pixel-gen/jobs/{api_job_id}/outputs/{output_index}/download")
    target_dir = Path(output_dir).expanduser()
    suffix = ".png"
    if output_index is None:
        filename = f"{api_job_id}{suffix}"
    else:
        filename = f"{api_job_id}_output_{output_index}{suffix}"
    path = target_dir / filename
    _download_file(
        url,
        path,
        timeout=timeout,
        verify=verify,
        headers=_base_headers(api_key),
        require_media=True,
    )
    return path


def hd_gen_template_info(
    *,
    api_base: str,
    api_key: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, "/api/hd-gen/template-info")
    response, payload = _request_json(
        method="GET",
        url=url,
        headers=_base_headers(api_key),
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return _public_template_catalog(payload)


def submit_hd_gen(
    *,
    api_base: str,
    api_key: str,
    template_name: str,
    requirement: str,
    template_config: dict[str, Any] | None = None,
    job_name: str = "",
    resolution: str = "1K",
    aspect_ratio: str = "1:1",
    quality_mode: str = "standard",
    remove_bg_method: str = "standard",
    generation_model: str = "image-2.5",
    generation_speed: str = "normal",
    hd_mode: str = "v2",
    reference_file: str = "",
    reference_files: list[str] | None = None,
    project_id: str | None = None,
    thread_id: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    data: dict[str, str] = {
        "template_name": template_name,
        "template_config": json.dumps(template_config or {}, ensure_ascii=False),
        "requirement": requirement,
        "job_name": job_name,
        "resolution": resolution,
        "aspect_ratio": aspect_ratio,
        "quality_mode": quality_mode,
        "remove_bg_method": remove_bg_method,
        "generation_provider": "nanobanana" if generation_model == "nano-banana" else generation_model.replace("image-2.", "image2_") if generation_model in NATIVE_IMAGE2_MODELS else "image2",
        "generation_speed": "normal",
        "hd_mode": hd_mode,
    }
    if project_id is not None:
        data["project_id"] = project_id
    if thread_id is not None:
        data["thread_id"] = thread_id

    files: list[tuple[str, tuple[str, bytes, str]]] = []
    if str(reference_file or "").strip():
        path = Path(reference_file).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"reference file not found: {path}")
        files.append(("reference_file", (path.name, path.read_bytes(), _mime_for_path(path))))
    for raw_path in reference_files or []:
        path = Path(raw_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"reference file not found: {path}")
        files.append(("reference_files", (path.name, path.read_bytes(), _mime_for_path(path))))

    url = _normalize_base_url(api_base, "/api/hd-gen")
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        files=files or None,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def poll_hd_gen_job(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, "/api/hd-gen/jobs")
    response, payload = _request_json(
        method="GET",
        url=url,
        headers=_base_headers(api_key),
        params={"id": api_job_id},
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    _validate_job_payload(payload, expected_job_id=api_job_id)
    return payload


def wait_hd_gen_job(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> dict[str, Any]:
    return _wait_for_terminal_payload(
        poll_once=lambda: poll_hd_gen_job(
            api_base=api_base,
            api_key=api_key,
            api_job_id=api_job_id,
            timeout=timeout,
            verify=verify,
        ),
        label="hd-gen",
        terminal_statuses=TERMINAL_JOB_STATUSES,
        max_wait=max_wait,
        poll_interval=poll_interval,
    )


def run_hd_gen(
    *,
    api_base: str,
    api_key: str,
    template_name: str,
    requirement: str,
    template_config: dict[str, Any] | None = None,
    job_name: str = "",
    resolution: str = "1K",
    aspect_ratio: str = "1:1",
    quality_mode: str = "standard",
    remove_bg_method: str = "standard",
    generation_model: str = "image-2.5",
    generation_speed: str = "normal",
    hd_mode: str = "v2",
    reference_file: str = "",
    reference_files: list[str] | None = None,
    project_id: str | None = None,
    thread_id: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_hd_gen(
        api_base=api_base,
        api_key=api_key,
        template_name=template_name,
        requirement=requirement,
        template_config=template_config,
        job_name=job_name,
        resolution=resolution,
        aspect_ratio=aspect_ratio,
        quality_mode=quality_mode,
        remove_bg_method=remove_bg_method,
        generation_model=generation_model,
        generation_speed=generation_speed,
        hd_mode=hd_mode,
        reference_file=reference_file,
        reference_files=reference_files,
        project_id=project_id,
        thread_id=thread_id,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("api_job_id") or submit_payload.get("job_id") or "").strip()
    if not api_job_id:
        raise RuntimeError("hd-gen submit response missing api_job_id")
    print(f"[INFO] submitted api_job_id={api_job_id}")
    final_payload = wait_hd_gen_job(
        api_base=api_base,
        api_key=api_key,
        api_job_id=api_job_id,
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def hd_gen_history(
    *,
    api_base: str,
    api_key: str,
    limit: int = 20,
    offset: int = 0,
    status: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, "/api/hd-gen/history")
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if status:
        params["status"] = status
    response, payload = _request_json(
        method="GET",
        url=url,
        headers=_base_headers(api_key),
        params=params,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def hd_gen_cancel(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, f"/api/hd-gen/jobs/{api_job_id}/cancel")
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def hd_gen_download(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    output_dir: str,
    output_index: int | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> Path:
    if output_index is None:
        url = _normalize_base_url(api_base, f"/api/hd-gen/jobs/{api_job_id}/download")
        filename = f"{api_job_id}.png"
    else:
        url = _normalize_base_url(api_base, f"/api/hd-gen/jobs/{api_job_id}/outputs/{output_index}/download")
        filename = f"{api_job_id}_output_{output_index}.png"
    target_dir = Path(output_dir).expanduser()
    path = target_dir / filename
    mime_type = _download_file(
        url,
        path,
        timeout=timeout,
        verify=verify,
        headers=_base_headers(api_key),
        require_media=True,
    )
    resolved_suffix = _suffix_from_mime(mime_type)
    if resolved_suffix != ".bin" and path.suffix.lower() != resolved_suffix:
        renamed_path = _unique_target_path(target_dir, f"{path.stem}{resolved_suffix}")
        path.rename(renamed_path)
        path = renamed_path
    return path


def submit_animate(
    *,
    api_base: str,
    api_key: str,
    image_data_url: str,
    prompt: str = "",
    is_pixel: bool = False,
    output_frames: int = 8,
    output_format: str = "spritesheet",
    animation_type: str = "other",
    animation_model: str = "pixel-engine-v1.1",
    intelligence: str = "standard",
    optimize_prompt: bool = True,
    remove_bg_method: str = "advanced",
    pixel_config: dict[str, Any] | None = None,
    source_padding: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, "/api/animate")
    render_mode = "pixel" if animation_model == "pixel-engine-v1.1" else "detailed"
    request_model = "pixel-engine-v1.5" if intelligence == "advanced" else animation_model
    payload: dict[str, Any] = {
        "image": image_data_url,
        "prompt": prompt,
        "is_pixel": is_pixel,
        "model": request_model,
        "render_mode": render_mode,
        "intelligence": intelligence,
        "optimize_prompt": optimize_prompt,
        "output_frames": output_frames,
        "output_format": output_format,
        "animation_type": animation_type,
        "remove_bg_method": remove_bg_method,
        "matte_color": "#808080",
    }
    if pixel_config is not None:
        payload["pixel_config"] = pixel_config
    if source_padding is not None:
        payload["source_padding"] = source_padding

    response, body = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        json_body=payload,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(json.dumps(body, ensure_ascii=False, indent=2))
    return body


def prepare_meowa_animation_prompt(
    *,
    api_base: str,
    api_key: str,
    image_file: str,
    last_image_file: str = "",
    prompt: str,
    style_mode: str,
    resolution: str,
    alpha_mode: str,
    duration_seconds: int,
    quality_mode: str,
    animation_mode: str,
    remove_bg_method: str,
    remove_bg_batch_size: str = "16",
    background_color: str,
    source_padding: dict[str, Any],
    audio_description: str = "",
    local_region: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    image_path = Path(image_file).expanduser().resolve()
    last_image_path = Path(last_image_file).expanduser().resolve() if last_image_file else None
    form_data: dict[str, Any] = {
        "prompt": str(prompt or "").strip(),
        "audio_enabled": "false" if local_region is not None else "true",
        "audio_description": "" if local_region is not None else audio_description.strip(),
        "style_mode": style_mode,
        "resolution": resolution,
        "alpha_mode": alpha_mode,
        "duration_seconds": str(duration_seconds),
        "quality_mode": quality_mode,
        "animation_mode": animation_mode,
        "remove_bg_method": remove_bg_method,
        "remove_bg_batch_size": remove_bg_batch_size,
        "background_color": background_color,
        "output_language": "en",
        "source_padding": json.dumps(source_padding),
    }
    if local_region is not None:
        form_data["local_region"] = json.dumps(local_region)
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, "/api/workflows/meowa_animation/prompts"),
        headers=_base_headers(api_key),
        data=form_data,
        files={
            "source_image": _upload_part(image_path, label="animation source"),
            **({"last_frame": _upload_part(last_image_path, label="animation last frame")} if last_image_path else {}),
        },
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(json.dumps(body, ensure_ascii=False, indent=2))
    return body


def submit_meowa_animation(
    *,
    api_base: str,
    api_key: str,
    image_file: str,
    last_image_file: str = "",
    action_timeline: str,
    style_mode: str,
    resolution: str,
    alpha_mode: str,
    duration_seconds: int,
    quality_mode: str,
    animation_mode: str,
    remove_bg_method: str,
    remove_bg_batch_size: str = "16",
    background_color: str,
    high_frame_rate: bool = False,
    auto_scale_to_input: bool = False,
    source_padding: dict[str, Any],
    audio_description: str = "",
    local_region: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    image_path = Path(image_file).expanduser().resolve()
    last_image_path = Path(last_image_file).expanduser().resolve() if last_image_file else None
    form_data: dict[str, Any] = {
        "action_timeline": str(action_timeline or "").strip(),
        "audio_enabled": "false" if local_region is not None else ("true" if audio_description.strip() else "false"),
        "audio_description": "" if local_region is not None else audio_description.strip(),
        "style_mode": style_mode,
        "resolution": resolution,
        "alpha_mode": alpha_mode,
        "duration_seconds": str(duration_seconds),
        "quality_mode": quality_mode,
        "animation_mode": animation_mode,
        "remove_bg_method": remove_bg_method,
        "remove_bg_batch_size": remove_bg_batch_size,
        "background_color": background_color,
        "high_frame_rate": "true" if high_frame_rate else "false",
        "auto_scale_to_input": "false" if local_region is not None else ("true" if auto_scale_to_input else "false"),
        "source_padding": json.dumps(source_padding),
    }
    if local_region is not None:
        form_data["local_region"] = json.dumps(local_region)
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, "/api/workflows/meowa_animation/run"),
        headers=_base_headers(api_key),
        data=form_data,
        files={
            "source_image": _upload_part(image_path, label="animation source"),
            **({"last_frame": _upload_part(last_image_path, label="animation last frame")} if last_image_path else {}),
        },
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(json.dumps(body, ensure_ascii=False, indent=2))
    return body


def _parse_keyframe_file_specs(
    specs: list[str],
    *,
    total_frames: int,
    strength_specs: list[str] | None = None,
) -> list[dict[str, Any]]:
    if len(specs) < 2:
        raise ValueError("keyframe animation requires at least two --keyframe values")
    if total_frames < 2 or total_frames % 2 != 0:
        raise ValueError("total_frames must be an even integer of at least 2")

    strengths: dict[int, float] = {}
    for raw_strength in strength_specs or []:
        index_text, separator, strength_text = str(raw_strength or "").partition("=")
        if not separator:
            raise ValueError("each --keyframe-strength must use INDEX=STRENGTH")
        try:
            strength_index = int(index_text.strip())
            strength = float(strength_text.strip())
        except ValueError as exc:
            raise ValueError("keyframe strength index and value must be numeric") from exc
        if not 0 <= strength <= 1:
            raise ValueError("keyframe strength must be between 0 and 1")
        strengths[strength_index] = strength

    frames: list[dict[str, Any]] = []
    seen_indexes: set[int] = set()
    for raw_spec in specs:
        index_text, separator, path_text = str(raw_spec or "").partition("=")
        if not separator or not index_text.strip() or not path_text.strip():
            raise ValueError("each --keyframe must use INDEX=PATH")
        try:
            index = int(index_text.strip())
        except ValueError as exc:
            raise ValueError("keyframe index must be an integer") from exc
        if index < 0 or index >= total_frames:
            raise ValueError(f"keyframe index must be between 0 and {total_frames - 1}")
        if index in seen_indexes:
            raise ValueError("keyframe indexes must be unique")
        path = Path(path_text.strip()).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"keyframe image not found: {path}")
        seen_indexes.add(index)
        frames.append(
            {
                "index": index,
                "image": image_file_to_data_url(str(path)),
                "strength": strengths.get(index, 1.0),
            }
        )
    if 0 not in seen_indexes:
        raise ValueError("keyframe 0 is required")
    return sorted(frames, key=lambda frame: int(frame["index"]))


def submit_keyframes(
    *,
    api_base: str,
    api_key: str,
    keyframe_specs: list[str],
    keyframe_strength_specs: list[str] | None = None,
    prompt: str,
    is_pixel: bool = True,
    total_frames: int = 8,
    output_format: str = "spritesheet",
    animation_type: str = "other",
    animation_model: str = "pixel-engine-v1.1",
    optimize_prompt: bool = True,
    remove_bg_method: str = "advanced",
    pixel_config: dict[str, Any] | None = None,
    source_padding: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "prompt": str(prompt or "").strip(),
        "model": animation_model,
        "is_pixel": is_pixel,
        "optimize_prompt": optimize_prompt,
        "frames": _parse_keyframe_file_specs(
            keyframe_specs,
            total_frames=total_frames,
            strength_specs=keyframe_strength_specs,
        ),
        "total_frames": total_frames,
        "output_format": output_format,
        "animation_type": animation_type,
        "remove_bg_method": remove_bg_method,
    }
    if pixel_config is not None:
        payload["pixel_config"] = pixel_config
    if source_padding is not None:
        payload["source_padding"] = source_padding
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, "/api/animate/keyframes"),
        headers=_base_headers(api_key),
        json_body=payload,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(json.dumps(body, ensure_ascii=False, indent=2))
    return body


def submit_remove_background(
    *,
    api_base: str,
    api_key: str,
    image_file: str,
    mode: str = "hd",
    quality: str = "advanced",
    source_background_color: str = "#ffffff",
    remove_bg_batch_size: str = "16",
    preserve_translucency: bool = False,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    path = Path(image_file).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"image file not found: {path}")
    normalized_mode = str(mode or "hd").strip().lower()
    if normalized_mode not in {"pixel", "hd"}:
        raise ValueError("mode must be one of: pixel, hd")
    normalized_quality = str(quality or "advanced").strip().lower()
    if normalized_quality not in {"standard", "advanced"}:
        raise ValueError("quality must be one of: standard, advanced")
    normalized_source_color = str(source_background_color or "#ffffff").strip().lower()
    if not re.fullmatch(r"#[0-9a-f]{6}", normalized_source_color):
        raise ValueError("source_background_color must be a six-digit HEX color")
    if remove_bg_batch_size not in {"2", "4", "8", "16"}:
        raise ValueError("remove_bg_batch_size must be one of: 2, 4, 8, 16")
    data = {
        "method": normalized_mode,
        "remove_bg_method": normalized_quality,
        "source_background_color": normalized_source_color,
        "remove_bg_batch_size": remove_bg_batch_size,
        "preserve_translucency": "true" if preserve_translucency else "false",
    }
    files = {"file": (path.name, path.read_bytes(), _mime_for_path(path))}
    url = _normalize_base_url(api_base, "/api/image/remove-background")
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        files=files,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def run_remove_background(
    *,
    api_base: str,
    api_key: str,
    image_file: str,
    mode: str = "hd",
    quality: str = "advanced",
    source_background_color: str = "#ffffff",
    remove_bg_batch_size: str = "16",
    preserve_translucency: bool = False,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_remove_background(
        api_base=api_base,
        api_key=api_key,
        image_file=image_file,
        mode=mode,
        quality=quality,
        source_background_color=source_background_color,
        remove_bg_batch_size=remove_bg_batch_size,
        preserve_translucency=preserve_translucency,
        timeout=timeout,
        verify=verify,
    )
    jobs_url = str(submit_payload.get("jobs_url") or "").strip()
    if not jobs_url:
        raise RuntimeError("remove-background submit response missing jobs_url")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base, submit_payload=submit_payload, label="remove-background",
        api_key=api_key,
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def submit_pixelate(
    *,
    api_base: str,
    api_key: str,
    image_file: str,
    pixel_size: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    path = Path(image_file).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"image file not found: {path}")
    data = {"pixel_size": pixel_size}
    files = {"file": (path.name, path.read_bytes(), _mime_for_path(path))}
    url = _normalize_base_url(api_base, "/api/image/pixelate")
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        files=files,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def run_pixelate(
    *,
    api_base: str,
    api_key: str,
    image_file: str,
    pixel_size: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_pixelate(
        api_base=api_base,
        api_key=api_key,
        image_file=image_file,
        pixel_size=pixel_size,
        timeout=timeout,
        verify=verify,
    )
    jobs_url = str(submit_payload.get("jobs_url") or "").strip()
    if not jobs_url:
        raise RuntimeError("pixelate submit response missing jobs_url")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base, submit_payload=submit_payload, label="pixelate",
        api_key=api_key,
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def submit_normal_map(
    *,
    api_base: str,
    api_key: str,
    image_file: str,
    style_mode: str = "pixel",
    project_id: str = "",
    client_operation_id: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    path = Path(image_file).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"image file not found: {path}")
    if Image is not None:
        with Image.open(path) as image:
            if getattr(image, "n_frames", 1) > 1:
                raise ValueError(
                    "normal-map-run accepts static images only; use the local "
                    "scripts/normal-map.py for frame animation"
                )
    if style_mode not in {"pixel", "hd"}:
        raise ValueError("style_mode must be one of: pixel, hd")
    data = {"style_mode": style_mode}
    if project_id:
        data["project_id"] = project_id
    if client_operation_id:
        data["client_operation_id"] = client_operation_id
    files = {"file": (path.name, path.read_bytes(), _mime_for_path(path))}
    response, payload = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, "/api/workflows/normal_map/run"),
        headers=_base_headers(api_key),
        data=data,
        files=files,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def submit_pixel_gen_self_loop(
    *,
    api_base: str,
    api_key: str,
    image_file: str,
    job_name: str = "",
    resolution: str = "1K",
    mode: str = "basic",
    direction: str = "horizontal",
    generation_speed: str = "normal",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    path = Path(image_file).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"image file not found: {path}")
    data = {
        "job_name": job_name,
        "resolution": resolution,
        "mode": mode,
        "direction": direction,
        "generation_speed": "normal",
    }
    files = {"file": (path.name, path.read_bytes(), _mime_for_path(path))}
    url = _normalize_base_url(api_base, "/api/workflows/pixel_gen_self_loop/run")
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        files=files,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def run_pixel_gen_self_loop(
    *,
    api_base: str,
    api_key: str,
    image_file: str,
    job_name: str = "",
    resolution: str = "1K",
    mode: str = "basic",
    direction: str = "horizontal",
    generation_speed: str = "normal",
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_pixel_gen_self_loop(
        api_base=api_base,
        api_key=api_key,
        image_file=image_file,
        job_name=job_name,
        resolution=resolution,
        mode=mode,
        direction=direction,
        generation_speed=generation_speed,
        timeout=timeout,
        verify=verify,
    )
    jobs_url = str(submit_payload.get("jobs_url") or "").strip()
    if not jobs_url:
        raise RuntimeError("self-loop submit response missing jobs_url")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base, submit_payload=submit_payload, label="self-loop",
        api_key=api_key,
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def wait_submitted_workflow_job(
    *,
    api_base: str,
    api_key: str,
    submit_payload: dict[str, Any],
    label: str,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> dict[str, Any]:
    jobs_url = str(submit_payload.get("jobs_url") or "").strip()
    job_id = str(submit_payload.get("job_id") or submit_payload.get("api_job_id") or "").strip()
    if not job_id and jobs_url:
        job_id = urlparse(jobs_url).path.rstrip("/").rsplit("/", 1)[-1]
    if job_id:
        print(f"[INFO] job_id={job_id}", flush=True)
    if jobs_url:
        return poll_job_until_done(
            jobs_url=jobs_url,
            api_key=api_key,
            timeout=timeout,
            max_wait=max_wait,
            poll_interval=poll_interval,
            verify=verify,
        )

    if not job_id:
        raise RuntimeError(f"{label} submit response missing job_id")
    return _wait_for_terminal_payload(
        poll_once=lambda: poll_job(
            api_base=api_base,
            api_key=api_key,
            api_job_id=job_id,
            timeout=timeout,
            verify=verify,
        ),
        label=label,
        terminal_statuses=TERMINAL_JOB_STATUSES,
        max_wait=max_wait,
        poll_interval=poll_interval,
    )


def _upload_part(path_value: str, *, label: str) -> tuple[str, bytes, str]:
    path = Path(path_value).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"{label} not found: {path}")
    return path.name, path.read_bytes(), _mime_for_path(path)


def _build_general_image_request_body(
    *,
    prompt: str,
    reference_images: list[str] | None = None,
) -> dict[str, Any]:
    normalized_prompt = str(prompt or "").strip()
    if not normalized_prompt:
        raise ValueError("general image generation requires --prompt")
    references = [str(value or "").strip() for value in reference_images or [] if str(value or "").strip()]
    if len(references) > 8:
        raise ValueError("general image generation accepts at most 8 reference images")

    parts: list[dict[str, Any]] = [{"text": normalized_prompt}]
    for raw_path in references:
        path = Path(raw_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"reference image not found: {path}")
        mime_type = _mime_for_path(path)
        if not mime_type.startswith("image/"):
            raise ValueError(f"reference file is not an image: {path}")
        parts.append(
            {
                "inlineData": {
                    "mimeType": mime_type,
                    "data": base64.b64encode(path.read_bytes()).decode("ascii"),
                }
            }
        )
    return {"contents": [{"role": "user", "parts": parts}]}


def submit_general_image(
    *,
    api_base: str,
    api_key: str,
    capability: str,
    prompt: str,
    reference_images: list[str] | None = None,
    resolution: str = "1K",
    aspect_ratio: str = "1:1",
    quality: str = "standard",
    generation_speed: str = "normal",
    remove_bg_method: str = "none",
    output_format: str = "png",
    gif_size: str = "256x256",
    frame_count: int = 16,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    normalized_capability = str(capability or "").strip().lower()
    if normalized_capability not in {"nano-banana", "image-2", "image-2.5", "image-2.6"}:
        raise ValueError("capability must be nano-banana, image-2 or image-2.5")

    if remove_bg_method not in ("none", "standard"):
        raise ValueError("remove_bg_method must be none or standard")
    if normalized_capability not in NATIVE_IMAGE2_MODELS and remove_bg_method != "none":
        raise ValueError("General background removal requires Image2.5")
    if output_format == "gif":
        if normalized_capability != "image-2.6" or remove_bg_method != "none":
            raise ValueError("GIF output requires Image2.6 without background removal")
        if not re.fullmatch(r"[1-9][0-9]{2}x[1-9][0-9]{2}", gif_size):
            raise ValueError("GIF size must be WIDTHxHEIGHT")
        width, height = map(int, gif_size.split("x"))
        if width % 16 or height % 16 or not (256 <= width <= 512 and 256 <= height <= 512):
            raise ValueError("GIF dimensions must be multiples of 16 between 256 and 512")
        pixels = width * height
        minimum_frames = (655_360 + pixels - 1) // pixels
        if type(frame_count) is not int or not minimum_frames <= frame_count <= 16:
            raise ValueError(f"GIF output {gif_size} requires {minimum_frames}–16 frames")
    quality_map = {"standard": "low", "detailed": "medium", "ultimate": "high"}
    normalized_quality = str(quality or "standard").strip().lower()
    if normalized_quality not in quality_map:
        raise ValueError("quality must be one of: standard, detailed, ultimate")

    request_body = _build_general_image_request_body(
        prompt=prompt,
        reference_images=reference_images,
    )
    is_nano_banana = normalized_capability == "nano-banana"
    normalized_model = NANO_BANANA_MODEL
    if not is_nano_banana:
        normalized_model = NATIVE_IMAGE2_MODELS.get(normalized_capability, IMAGE_2_MODEL)
    payload = {
        "generationProvider": "nanobanana" if is_nano_banana else normalized_capability.replace("image-2.", "image2_") if normalized_capability in NATIVE_IMAGE2_MODELS else "image2",
        "model": normalized_model,
        "image2Quality": "medium" if is_nano_banana else quality_map[normalized_quality],
        "generationSpeed": "normal",
        "resolution": resolution,
        "aspectRatio": aspect_ratio,
        "requestBody": request_body,
        **({"outputFormat": "gif", "gifSize": gif_size, "frameCount": frame_count}
           if output_format == "gif" else {}),
        **({"removeBgMethod": remove_bg_method} if normalized_capability in NATIVE_IMAGE2_MODELS else {}),
    }
    url = _normalize_base_url(api_base, GENERAL_IMAGE_ENDPOINT)
    response, response_payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        json_body=payload,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(response_payload))
    return response_payload


def run_general_image(
    *,
    api_base: str,
    api_key: str,
    capability: str,
    prompt: str,
    reference_images: list[str] | None = None,
    resolution: str = "1K",
    aspect_ratio: str = "1:1",
    quality: str = "standard",
    generation_speed: str = "normal",
    remove_bg_method: str = "none",
    output_format: str = "png",
    gif_size: str = "256x256",
    frame_count: int = 16,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_general_image(
        api_base=api_base,
        api_key=api_key,
        capability=capability,
        prompt=prompt,
        reference_images=reference_images,
        resolution=resolution,
        aspect_ratio=aspect_ratio,
        quality=quality,
        generation_speed=generation_speed,
        remove_bg_method=remove_bg_method,
        output_format=output_format,
        gif_size=gif_size,
        frame_count=frame_count,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("api_job_id") or submit_payload.get("job_id") or "").strip()
    if api_job_id:
        print(f"[INFO] submitted api_job_id={api_job_id}")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload=submit_payload,
        label=capability,
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def submit_curated_workflow(
    *,
    api_base: str,
    api_key: str,
    endpoint: str,
    data: dict[str, str],
    files: list[tuple[str, tuple[str, bytes, str]]] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, endpoint)
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        files=files or None,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def design_one_click_upgrade_prompts(
    *,
    api_base: str,
    api_key: str,
    reference_image: str,
    prompt: str = "",
    count: int = 1,
    language: str = "zh",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> list[str]:
    if count < 1 or count > 8:
        raise ValueError("count must be between 1 and 8")
    normalized_language = str(language or "zh").strip().lower()
    if normalized_language not in {"zh", "en"}:
        raise ValueError("language must be one of: zh, en")

    request_data = {
        "prompt": str(prompt or "").strip(),
        "count": str(count),
        "language": normalized_language,
    }
    request_files = {
        "reference_image": _upload_part(reference_image, label="reference image")
    }
    last_error: Exception | None = None

    for attempt in range(1, PROMPT_ONLY_MAX_ATTEMPTS + 1):
        try:
            prompt_url = _normalize_base_url(api_base, ONE_CLICK_UPGRADE_PROMPTS_ENDPOINT)
            response = _request_with_skill_version_compatibility(
                url=prompt_url,
                headers=_base_headers(api_key),
                send=lambda request_headers: requests.request(
                    method="POST",
                    url=prompt_url,
                    headers=request_headers,
                    data=request_data,
                    files=request_files,
                    timeout=timeout,
                    verify=verify,
                ),
            )
        except requests.RequestException as exc:
            last_error = exc
        else:
            content_type = response.headers.get("content-type", "")
            if response.status_code == 426:
                try:
                    upgrade_payload = response.json()
                except (requests.RequestException, ValueError):
                    upgrade_payload = {}
                _raise_for_skill_upgrade(response, upgrade_payload)
            if (
                response.status_code >= 400
                and response.status_code != 429
                and response.status_code < 500
            ):
                if "application/json" in content_type.lower():
                    try:
                        error_payload = response.json()
                    except (requests.RequestException, ValueError):
                        error_payload = {"detail": response.text[:500].strip()}
                else:
                    error_payload = {"detail": response.text[:500].strip()}
                raise RuntimeError(
                    json.dumps(error_payload, ensure_ascii=False, indent=2)
                )
            if "application/json" not in content_type.lower():
                body = response.text[:500].strip()
                last_error = ValueError(
                    f"expected JSON response, got {content_type or 'unknown'}: {body}"
                )
            else:
                try:
                    payload = response.json()
                except (requests.RequestException, ValueError) as exc:
                    last_error = exc
                else:
                    if response.status_code >= 400:
                        error = RuntimeError(
                            json.dumps(payload, ensure_ascii=False, indent=2)
                        )
                        last_error = error
                    elif not isinstance(payload, list):
                        last_error = ValueError(
                            f"expected JSON array, got {type(payload).__name__}"
                        )
                    else:
                        prompts = [str(item or "").strip() for item in payload]
                        if len(prompts) == count and all(prompts):
                            return prompts
                        last_error = ValueError(
                            f"expected exactly {count} non-empty upgrade prompts"
                        )

        if attempt < PROMPT_ONLY_MAX_ATTEMPTS:
            print(
                f"[WARN] prompt-only attempt {attempt}/{PROMPT_ONLY_MAX_ATTEMPTS} "
                f"failed; retrying in {PROMPT_ONLY_RETRY_DELAY_SECONDS}s",
                file=sys.stderr,
            )
            time.sleep(PROMPT_ONLY_RETRY_DELAY_SECONDS)

    if last_error is None:
        raise RuntimeError("prompt-only request failed")
    raise last_error


def run_curated_workflow(
    *,
    api_base: str,
    api_key: str,
    endpoint: str,
    label: str,
    data: dict[str, str],
    files: list[tuple[str, tuple[str, bytes, str]]] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_curated_workflow(
        api_base=api_base,
        api_key=api_key,
        endpoint=endpoint,
        data=data,
        files=files,
        timeout=timeout,
        verify=verify,
    )
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload=submit_payload,
        label=label,
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


IMAGE_EXPANDER_BASIC_PROMPTS = {
    "top-down-60": "俯视角场景，建筑必须水平或者垂直，拒绝 45° 倾斜。同时排除任何人物、文字、远景与天空相关的描述。",
    "top-down-90": "90° 的绝对俯视角场景，所有物体都是从顶上往下看，只能看到建筑的顶部。同时排除任何人物、文字、远景与天空相关的描述。",
    "side-view": "侧面视角（side-view）的场景，类似泰拉瑞亚或者饥荒，只能看到一个横截面。同时排除任何人物、文字、远景与天空相关的描述。",
    "isometric": "等距视角（Isometric）场景，所有建筑都是 45° isometric 视角，同时排除任何人物、文字、烟雾、远景与天空，相关的描述，只描述场景，建筑等地图内容。",
}
IMAGE_EXPANDER_MAX_COORD = 16
IMAGE_EXPANDER_DIRECTIONS = ["center", "top", "left", "right", "bottom", "top-left", "top-right", "bottom-left", "bottom-right"]


def submit_image_analysis(*, args: argparse.Namespace, verify: bool) -> dict[str, Any]:
    headers = _base_headers(args.api_key)
    if args.idempotency_key:
        headers["Idempotency-Key"] = args.idempotency_key
    _, payload = _request_json(
        method="POST",
        url=f"{args.api_base.rstrip('/')}/api/workflows/image_analysis",
        headers=headers,
        timeout=args.timeout,
        verify=verify,
        data={"prompt": args.prompt, "quality": args.quality, "output_format": args.output_format},
        files={"reference_image": _upload_part(args.reference_image, label="reference image")},
    )
    return payload


def image_analysis_result(final: dict[str, Any]) -> dict[str, Any]:
    result = final.get("result")
    if not isinstance(result, dict):
        raise ValueError("Image analysis result is missing")
    mode = result.get("output_mode")
    analysis = result.get("analysis")
    if not ((mode == "json" and isinstance(analysis, dict)) or (mode == "text" and isinstance(analysis, str))):
        raise ValueError("Invalid image analysis result")
    return {"output_mode": mode, "analysis": analysis}


def submit_image_expander(*, args: argparse.Namespace, verify: bool) -> dict[str, Any]:
    """Mirror the asset-backed web tile submission and prompt rewrite."""
    headers = {**_base_headers(args.api_key), "Content-Type": "application/json"}
    if args.command == "image-expander-prompt":
        sources = [("primary_reference", args.source_image)]
    else:
        row, col = args.target_coord
        if max(abs(row), abs(col)) > IMAGE_EXPANDER_MAX_COORD:
            raise ValueError(f"target coordinates must be within +/-{IMAGE_EXPANDER_MAX_COORD}")
        sides = [(side, getattr(args, f"neighbor_{side}")) for side in ("top", "left", "right", "bottom")]
        sources = [(f"neighbor_{side}", path) for side, path in sides if path]
        if args.source_image:
            if sources or abs(row) + abs(col) != 1:
                raise ValueError("--source-image requires one target adjacent to the center and no neighbor options")
            sources = [("primary_reference", args.source_image)]
        offsets = {"neighbor_top": (-1, 0), "neighbor_left": (0, -1), "neighbor_right": (0, 1), "neighbor_bottom": (1, 0)}
        if not sources or (row, col) == (0, 0):
            raise ValueError("a non-center target and at least one neighbor image are required")
        if any(abs(row + offsets[role][0]) > IMAGE_EXPANDER_MAX_COORD or abs(col + offsets[role][1]) > IMAGE_EXPANDER_MAX_COORD
               for role, _ in sources if role in offsets):
            raise ValueError(f"neighbor coordinates must be within +/-{IMAGE_EXPANDER_MAX_COORD}")
        if args.feather_percent >= args.overlap_percent:
            raise ValueError("feather_percent must be less than overlap_percent")
        if len(sources) == 1 and sources[0][0] in offsets:
            offset = offsets[sources[0][0]]
            if (row, col) == (-offset[0], -offset[1]):
                sources = [("primary_reference", sources[0][1])]
    for _, source_path in sources:
        path = Path(source_path).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"reference image not found: {path}")
        if not _mime_for_path(path).startswith("image/"):
            raise ValueError(f"reference file is not an image: {path}")
    args.project_id, args.thread_id = prepare_workflow_project_context(
        api_base=args.api_base, api_key=args.api_key, title="Image Expansion",
        project_id=args.project_id, thread_id=args.thread_id, timeout=args.timeout, verify=verify,
    )
    common = dict(api_base=args.api_base, api_key=args.api_key, project_id=args.project_id,
                  timeout=args.timeout, verify=verify)
    if args.command == "image-expander-prompt":
        asset_id = upload_project_input_asset(**common, image_path=args.source_image)
        body = dict(project_id=args.project_id, source_asset_id=asset_id, prompt=args.prompt,
                    direction=args.direction, mode=args.mode, view_preset=args.view_preset)
        endpoint = "/api/workflows/image_expander/prompts"
    else:
        inputs = [{"role": role, "ordinal": 0,
                   "asset_id": upload_project_input_asset(**common, image_path=path)} for role, path in sources]
        body = {name: getattr(args, name) for name in (
            "mode", "resolution", "aspect_ratio", "view_preset", "generation_provider", "generation_speed",
            "image2_quality", "overlap_percent", "feather_percent", "basic_prompt", "custom_prompt",
        )}
        body.update(project_id=args.project_id, thread_id=args.thread_id or None,
                    client_operation_id=args.client_operation_id or f"image-expander:{uuid.uuid4().hex}",
                    input_assets=inputs, target_coord=args.target_coord)
        endpoint = "/api/workflows/image_expander/jobs"
    response, payload = _request_json(method="POST", url=_normalize_base_url(args.api_base, endpoint),
                                     headers=headers, json_body=body, timeout=args.timeout, verify=verify)
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def export_image_expander(*, args: argparse.Namespace, verify: bool, output_root: str) -> Path:
    """Export explicitly selected final map tiles; no job payload traversal."""
    tiles = json.loads(Path(args.tiles_json).read_text(encoding="utf-8"))
    if not isinstance(tiles, list) or not 1 <= len(tiles) <= 81:
        raise ValueError("--tiles-json must contain 1 to 81 selected tiles")
    legacy = {(0, 0): "center", (-1, 0): "top", (0, -1): "left", (0, 1): "right", (1, 0): "bottom"}
    coords = [tuple(tile["coord"]) for tile in tiles]
    use_legacy = (0, 0) in coords and all(coord in legacy for coord in coords)
    inputs = []
    for index, (tile, coord) in enumerate(zip(tiles, coords)):
        item = dict(asset_id=tile["asset_id"], ordinal=index,
                    display_feather={"range_percent": 3, "top": 0, "right": 0, "bottom": 0, "left": 0,
                                     **tile.get("display_feather", {})})
        item.update({"role": legacy[coord]} if use_legacy else {"role": "tile", "coord": list(coord)})
        inputs.append(item)
    body = {name: getattr(args, name) for name in (
        "project_id", "mode", "resolution", "aspect_ratio", "generation_provider", "overlap_percent", "export_kind",
    )}
    body["input_assets"] = inputs
    endpoint = _normalize_base_url(args.api_base, "/api/workflows/image_expander/export")
    response = _request_with_skill_version_compatibility(
        url=endpoint, headers={**_base_headers(args.api_key), "Content-Type": "application/json"},
        send=lambda headers: requests.post(endpoint, headers=headers, json=body, timeout=args.timeout, verify=verify),
    )
    response.raise_for_status()
    expected_type = "image/png" if args.export_kind == "assembled" else "application/zip"
    if response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != expected_type:
        raise RuntimeError("export response has an unexpected Content-Type")
    output_dir = Path(output_root).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    # Split is an explicitly requested final archive, not a media downloader or job snapshot.
    filenames = {"assembled": "image-expansion.png", "split": "image-expansion-tiles.zip", "godot": "image-expansion-godot.zip"}
    output_path = output_dir / filenames[args.export_kind]
    output_path.write_bytes(response.content)
    return output_path


def upload_project_input_asset(
    *,
    api_base: str,
    api_key: str,
    project_id: str,
    image_path: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> str:
    response, payload = _request_json(
        method="POST",
        url=_normalize_base_url(
            api_base,
            f"/api/projects/{quote(project_id, safe='')}/input-assets",
        ),
        headers=_base_headers(api_key),
        data={"asset_kind": "image_reference", "source_kind": "chat_upload"},
        files=[("file", _upload_part(image_path, label="character reference"))],
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    asset_id = str(payload.get("assetId") or payload.get("asset_id") or "").strip()
    if not asset_id:
        raise SkillCompatibilityError("project input upload response missing assetId")
    return asset_id


def submit_spine_agent(
    *,
    api_base: str,
    api_key: str,
    prompt: str,
    project_id: str,
    thread_id: str,
    source_message_id: str,
    client_operation_id: str = "",
    character_reference: str = "",
    template_name: str = SPINE_AGENT_DEFAULT_TEMPLATE_NAME,
    generation_model: str = "image-2.5",
    export_resolution: str = "2K",
    quality: str = "detailed",
    weapon: str = "auto",
    hair: str = "auto",
    outfit: str = "auto",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    if template_name != "character_template_slim" and generation_model not in {"image-2", "image-2.5", "image-2.6"}:
        raise ValueError("Two-head Spine supports image-2 or image-2.5")
    if template_name == "character_template_slim" and generation_model in NATIVE_IMAGE2_MODELS:
        raise ValueError("Image 2.5 is available for two-head Spine templates")
    input_assets: list[dict[str, Any]] = []
    if character_reference:
        asset_id = upload_project_input_asset(
            api_base=api_base,
            api_key=api_key,
            project_id=project_id,
            image_path=character_reference,
            timeout=timeout,
            verify=verify,
        )
        input_assets.append(
            {"role": "character_reference", "asset_id": asset_id, "ordinal": 0}
        )
    operation_id = str(client_operation_id or "").strip()
    if not operation_id:
        operation_seed = f"{project_id}:{thread_id}:{source_message_id}:{prompt}:{character_reference}"
        operation_id = f"spine:{hashlib.sha256(operation_seed.encode('utf-8')).hexdigest()[:32]}"
    payload = {
        "requirement": prompt,
        "template_name": template_name,
        "generation_provider": {"nano-banana": "nanobanana", "image-2": "image2", "image-2.5": "image2_5", "image-2.6": "image2_6"}[generation_model],
        "resolution": "2K",
        "export_resolution": export_resolution,
        "image2_quality": {
            "standard": "low",
            "detailed": "medium",
            "ultimate": "high",
        }[quality],
        "weapon_mode": weapon,
        "hair_type": hair,
        "outfit_type": outfit,
        "project_id": project_id,
        "thread_id": thread_id,
        "source_message_id": source_message_id,
        "client_operation_id": operation_id,
        "input_assets": input_assets,
    }
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, "/api/spine-agent/jobs"),
        headers={**_base_headers(api_key), "Content-Type": "application/json"},
        json_body=payload,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(body))
    return body


def upload_project_spine_package(
    *,
    api_base: str,
    api_key: str,
    project_id: str,
    package_path: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    response, payload = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, "/api/project-assets/spine"),
        headers=_base_headers(api_key),
        data={"project_id": project_id, "source_kind": "user_upload"},
        files=[("file", _upload_part(package_path, label="Spine package"))],
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    asset_id = str(payload.get("assetId") or "").strip()
    download_url = str(payload.get("downloadUrl") or "").strip()
    source_spine_version = str(payload.get("sourceSpineVersion") or "").strip()
    spine_version = str(payload.get("spineVersion") or "").strip()
    source_format = str(payload.get("sourceFormat") or "").strip()
    conversion_mode = str(payload.get("conversionMode") or "").strip()
    warning_code = str(payload.get("warningCode") or "").strip() or None
    if (
        not asset_id
        or not download_url
        or not source_spine_version
        or re.fullmatch(r"4\.2\.\d+", spine_version) is None
        or source_format not in {"source_project", "runtime"}
        or conversion_mode not in {"normalized", "experimental_downgrade"}
        or warning_code not in {None, "spine_43_experimental_downgrade"}
    ):
        raise SkillCompatibilityError("Spine upload response is missing its private asset identity")
    return {
        "asset_id": asset_id,
        "download_url": download_url,
        "source_spine_version": source_spine_version,
        "spine_version": spine_version,
        "source_format": source_format,
        "conversion_mode": conversion_mode,
        "warning_code": warning_code,
    }


def _parse_spine_atlas_manifest(atlas_text: str) -> list[dict[str, Any]]:
    regions: list[dict[str, Any]] = []
    region_index = 0
    for page_block in re.split(r"\n[ \t]*\n", atlas_text.replace("\r", "").strip()):
        lines = [line.strip() for line in page_block.splitlines() if line.strip()]
        if not lines:
            continue
        page = lines[0]
        cursor = 1
        while cursor < len(lines) and ":" in lines[cursor]:
            cursor += 1
        while cursor < len(lines):
            name = lines[cursor]
            cursor += 1
            fields: dict[str, str] = {}
            while cursor < len(lines) and ":" in lines[cursor]:
                key, value = lines[cursor].split(":", 1)
                fields[key.strip().lower()] = value.strip()
                cursor += 1
            bounds = [int(value) for value in re.findall(r"-?\d+", fields.get("bounds", ""))]
            if len(bounds) < 4:
                xy = [int(value) for value in re.findall(r"-?\d+", fields.get("xy", ""))]
                size = [int(value) for value in re.findall(r"-?\d+", fields.get("size", ""))]
                if len(xy) < 2 or len(size) < 2:
                    raise ValueError(f"Spine atlas region has no bounds: {name}")
                bounds = [*xy[:2], *size[:2]]
            regions.append({
                "page": page,
                "name": name,
                "index": region_index,
                "bounds": bounds[:4],
            })
            region_index += 1
    if not regions:
        raise ValueError("Spine package atlas contains no regions")
    return regions


def _validate_spine_runtime_zip(
    data: bytes,
    *,
    expected_version_minor: str = "4.2",
) -> list[dict[str, Any]]:
    if not data or len(data) > SPINE_PACKAGE_MAX_BYTES:
        raise ValueError("Spine package must be 50MB or smaller")
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as archive:
            infos = [info for info in archive.infolist() if not info.is_dir()]
            if len(infos) > SPINE_PACKAGE_MAX_ENTRIES:
                raise ValueError("Spine package contains too many files")
            names: list[str] = []
            infos_by_name: dict[str, zipfile.ZipInfo] = {}
            seen: set[str] = set()
            total_uncompressed = 0
            for info in infos:
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or ".." in PurePosixPath(name).parts or "\x00" in name:
                    raise ValueError("Spine package contains an unsafe path")
                if info.flag_bits & 0x1 or stat.S_IFMT(info.external_attr >> 16) == stat.S_IFLNK:
                    raise ValueError("Spine package contains an unsupported file")
                key = name.casefold()
                if key in seen:
                    raise ValueError("Spine package contains duplicate file paths")
                seen.add(key)
                names.append(name)
                infos_by_name[name] = info
                total_uncompressed += int(info.file_size)
                if total_uncompressed > SPINE_PACKAGE_MAX_UNCOMPRESSED_BYTES:
                    raise ValueError("Spine package expands beyond the 128MB limit")
            atlas_names = [name for name in names if name.lower().endswith((".atlas", ".atlas.txt"))]
            skeleton_names = [name for name in names if name.lower().endswith((".json", ".skel"))]
            image_names = [name for name in names if Path(name).suffix.lower() in {".png", ".webp", ".jpg", ".jpeg"}]
            if len(atlas_names) != 1 or len(skeleton_names) != 1 or not image_names:
                raise ValueError("Spine package must contain one skeleton, one atlas, and texture images")
            atlas_info = infos_by_name[atlas_names[0]]
            skeleton_info = infos_by_name[skeleton_names[0]]
            if atlas_info.file_size > SPINE_ATLAS_MAX_BYTES:
                raise ValueError("Spine package Atlas is too large")
            if skeleton_info.file_size > SPINE_SKELETON_MAX_BYTES:
                raise ValueError("Spine package skeleton is too large")
            atlas_text = archive.read(atlas_info).decode("utf-8-sig")
            skeleton_data = archive.read(skeleton_info)
            if skeleton_names[0].lower().endswith(".json"):
                try:
                    skeleton_payload = json.loads(skeleton_data.decode("utf-8-sig"))
                    spine_version = str(skeleton_payload["skeleton"]["spine"]).strip()
                except (KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise ValueError("Spine package skeleton version is invalid") from exc
            else:
                version_pattern = (
                    rb"(?<!\d)"
                    + re.escape(expected_version_minor).encode("ascii")
                    + rb"\.\d+(?!\d)"
                )
                version_match = re.search(version_pattern, skeleton_data[:4096])
                spine_version = version_match.group(0).decode("ascii") if version_match else ""
            expected_matches = (
                spine_version == expected_version_minor
                if expected_version_minor.count(".") == 2
                else re.fullmatch(
                    rf"{re.escape(expected_version_minor)}\.\d+",
                    spine_version,
                ) is not None
            )
            if not expected_matches:
                raise ValueError(
                    f"Spine package must use Spine {expected_version_minor} runtime data"
                )
            corrupt_entry = archive.testzip()
            if corrupt_entry:
                raise ValueError("Spine package contains a corrupt file")
    except zipfile.BadZipFile as exc:
        raise ValueError("Spine package download is not a valid ZIP") from exc
    return _parse_spine_atlas_manifest(atlas_text)


def inspect_uploaded_spine_package(
    *,
    api_base: str,
    api_key: str,
    project_id: str,
    package_path: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    uploaded = upload_project_spine_package(
        api_base=api_base,
        api_key=api_key,
        project_id=project_id,
        package_path=package_path,
        timeout=timeout,
        verify=verify,
    )
    response = _request_with_skill_version_compatibility(
        url=_normalize_base_url(api_base, uploaded["download_url"]),
        headers=_base_headers(api_key),
        send=lambda headers: requests.get(
            _normalize_base_url(api_base, uploaded["download_url"]),
            headers=headers,
            timeout=timeout,
            verify=verify,
        ),
    )
    response.raise_for_status()
    content_type = str(response.headers.get("content-type") or "").split(";", 1)[0].lower()
    if content_type != "application/zip":
        raise ValueError("Spine package download did not return application/zip")
    regions = _validate_spine_runtime_zip(response.content)
    warning = None
    if uploaded["warning_code"] == "spine_43_experimental_downgrade":
        warning = (
            f"Spine {uploaded['source_spine_version']} was experimentally converted to "
            f"{uploaded['spine_version']}; review meshes, constraints, and animations."
        )
    return {
        "asset_id": uploaded["asset_id"],
        "source_spine_version": uploaded["source_spine_version"],
        "spine_version": uploaded["spine_version"],
        "source_format": uploaded["source_format"],
        "conversion_mode": uploaded["conversion_mode"],
        "warning_code": uploaded["warning_code"],
        "warning": warning,
        "selected_parts": [
            {"page": item["page"], "name": item["name"], "index": item["index"]}
            for item in regions
        ],
    }


def _read_selected_spine_parts(
    path_value: str,
    *,
    maximum: int = 40,
) -> list[dict[str, Any]]:
    path = Path(path_value).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"selected parts JSON not found: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    raw_parts = payload.get("selected_parts") if isinstance(payload, dict) else payload
    if not isinstance(raw_parts, list) or not 1 <= len(raw_parts) <= maximum:
        raise ValueError(f"selected parts JSON must contain 1 to {maximum} parts")
    parts: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()
    for item in raw_parts:
        if not isinstance(item, dict):
            raise ValueError("each selected Spine part must be an object")
        part = {
            "page": str(item.get("page") or "").strip(),
            "name": str(item.get("name") or "").strip(),
            "index": int(item.get("index", -1)),
        }
        key = (part["page"], part["name"], part["index"])
        if not part["page"] or not part["name"] or part["index"] < 0 or key in seen:
            raise ValueError("selected Spine parts must have unique page, name, and index values")
        seen.add(key)
        parts.append(part)
    return parts


def submit_spine_part_edit(
    *,
    api_base: str,
    api_key: str,
    prompt: str,
    project_id: str,
    thread_id: str,
    package_path: str,
    selected_parts_path: str,
    client_operation_id: str = "",
    display_name: str = "Spine",
    reference_image: str = "",
    generation_model: str = "image-2",
    resolution: str = "1K",
    quality: str = "standard",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    uploaded = upload_project_spine_package(
        api_base=api_base,
        api_key=api_key,
        project_id=project_id,
        package_path=package_path,
        timeout=timeout,
        verify=verify,
    )
    selected_parts = _read_selected_spine_parts(selected_parts_path)
    input_assets: list[dict[str, Any]] = []
    if reference_image:
        reference_asset_id = upload_project_input_asset(
            api_base=api_base,
            api_key=api_key,
            project_id=project_id,
            image_path=reference_image,
            timeout=timeout,
            verify=verify,
        )
        input_assets.append({
            "role": "edit_reference",
            "asset_id": reference_asset_id,
            "ordinal": 0,
        })
    operation_id = str(client_operation_id or "").strip()
    if not operation_id:
        seed = (
            f"{project_id}:{thread_id}:{uploaded['asset_id']}:{prompt}:"
            f"{selected_parts}:{input_assets}"
        )
        operation_id = f"spine-edit:{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:32]}"
    payload = {
        "project_id": project_id,
        "thread_id": thread_id,
        "client_operation_id": operation_id,
        "spine_asset_id": uploaded["asset_id"],
        "display_name": display_name,
        "prompt": prompt,
        "selected_parts": selected_parts,
        "input_assets": input_assets,
        "generation_provider": "nanobanana" if generation_model == "nano-banana" else "image2",
        "resolution": resolution,
        "image2_quality": {
            "standard": "low",
            "detailed": "medium",
            "ultimate": "high",
        }[quality],
    }
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, "/api/spine-agent/part-edit/jobs"),
        headers={**_base_headers(api_key), "Content-Type": "application/json"},
        json_body=payload,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(body))
    return body


def submit_spine_part_replace(
    *,
    api_base: str,
    api_key: str,
    project_id: str,
    thread_id: str,
    package_path: str,
    selected_parts_path: str,
    replacement_image: str,
    client_operation_id: str = "",
    display_name: str = "Spine",
    skin_name: str = "",
    scale_percent: float = 100,
    offset_x_percent: float = 0,
    offset_y_percent: float = 0,
    rotation_degrees: float = 0,
    remove_bg_method: str = "none",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    uploaded = upload_project_spine_package(
        api_base=api_base,
        api_key=api_key,
        project_id=project_id,
        package_path=package_path,
        timeout=timeout,
        verify=verify,
    )
    selected_parts = _read_selected_spine_parts(selected_parts_path, maximum=1)
    replacement_asset_id = upload_project_input_asset(
        api_base=api_base,
        api_key=api_key,
        project_id=project_id,
        image_path=replacement_image,
        timeout=timeout,
        verify=verify,
    )
    input_assets = [{
        "role": "replacement_source",
        "asset_id": replacement_asset_id,
        "ordinal": 0,
    }]
    operation_id = str(client_operation_id or "").strip()
    if not operation_id:
        seed = (
            f"{project_id}:{thread_id}:{uploaded['asset_id']}:{selected_parts}:"
            f"{replacement_asset_id}:{scale_percent}:{offset_x_percent}:"
            f"{offset_y_percent}:{rotation_degrees}:{remove_bg_method}"
        )
        operation_id = f"spine-replace:{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:32]}"
    payload = {
        "project_id": project_id,
        "thread_id": thread_id,
        "client_operation_id": operation_id,
        "spine_asset_id": uploaded["asset_id"],
        "display_name": display_name,
        "skin_name": str(skin_name or "").strip() or None,
        "selected_parts": selected_parts,
        "input_assets": input_assets,
        "scale_percent": scale_percent,
        "offset_x_percent": offset_x_percent,
        "offset_y_percent": offset_y_percent,
        "rotation_degrees": rotation_degrees,
        "remove_bg_method": remove_bg_method,
    }
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, "/api/spine-agent/part-replace/jobs"),
        headers={**_base_headers(api_key), "Content-Type": "application/json"},
        json_body=payload,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(body))
    return body


def build_spine_editor_handoff(*, project_id: str, node_id: str) -> dict[str, Any]:
    """Use the same browser workbench, including its canonical defaults and requests."""
    from urllib.parse import urlencode
    if not project_id.strip() or not node_id.strip():
        raise ValueError("Project and Spine node identity are required")
    return {"browser_required": True, "url": "https://meowa.ai/canvas?" + urlencode({"projectId": project_id, "spineEditorNode": node_id})}


def submit_spine_frame_cleanup(
    *,
    api_base: str,
    api_key: str,
    project_id: str,
    thread_id: str,
    package_path: str,
    client_operation_id: str = "",
    display_name: str = "Spine",
    skin_name: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    uploaded = upload_project_spine_package(
        api_base=api_base,
        api_key=api_key,
        project_id=project_id,
        package_path=package_path,
        timeout=timeout,
        verify=verify,
    )
    operation_id = str(client_operation_id or "").strip()
    if not operation_id:
        seed = f"{project_id}:{thread_id}:{uploaded['asset_id']}:frame-cleanup"
        operation_id = f"spine-cleanup:{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:32]}"
    payload = {
        "project_id": project_id,
        "thread_id": thread_id,
        "client_operation_id": operation_id,
        "spine_asset_id": uploaded["asset_id"],
        "display_name": display_name,
        "skin_name": str(skin_name or "").strip() or None,
    }
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, "/api/spine-agent/frame-cleanup/jobs"),
        headers={**_base_headers(api_key), "Content-Type": "application/json"},
        json_body=payload,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(body))
    return body


def submit_spine_full_reskin(
    *,
    api_base: str,
    api_key: str,
    prompt: str,
    project_id: str,
    thread_id: str,
    package_path: str,
    client_operation_id: str = "",
    display_name: str = "Spine",
    skin_name: str = "",
    reference_image: str = "",
    generation_model: str = "nano-banana",
    resolution: str = "2K",
    quality: str = "standard",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    uploaded = upload_project_spine_package(
        api_base=api_base,
        api_key=api_key,
        project_id=project_id,
        package_path=package_path,
        timeout=timeout,
        verify=verify,
    )
    input_assets: list[dict[str, Any]] = []
    if reference_image:
        reference_asset_id = upload_project_input_asset(
            api_base=api_base,
            api_key=api_key,
            project_id=project_id,
            image_path=reference_image,
            timeout=timeout,
            verify=verify,
        )
        input_assets.append({
            "role": "edit_reference",
            "asset_id": reference_asset_id,
            "ordinal": 0,
        })
    operation_id = str(client_operation_id or "").strip()
    if not operation_id:
        seed = (
            f"{project_id}:{thread_id}:{uploaded['asset_id']}:{prompt}:"
            f"{skin_name}:{input_assets}:{generation_model}:{resolution}:{quality}"
        )
        operation_id = f"spine-reskin:{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:32]}"
    payload = {
        "project_id": project_id,
        "thread_id": thread_id,
        "client_operation_id": operation_id,
        "spine_asset_id": uploaded["asset_id"],
        "display_name": display_name,
        "skin_name": str(skin_name or "").strip() or None,
        "prompt": prompt,
        "input_assets": input_assets,
        "generation_provider": "nanobanana" if generation_model == "nano-banana" else "image2",
        "resolution": resolution,
        "image2_quality": {
            "standard": "low",
            "detailed": "medium",
            "ultimate": "high",
        }[quality],
    }
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, "/api/spine-agent/full-reskin/jobs"),
        headers={**_base_headers(api_key), "Content-Type": "application/json"},
        json_body=payload,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(body))
    return body


def save_spine_final_package(
    *,
    api_base: str,
    api_key: str,
    job_id: str,
    output_root: str,
    slug_seed: str,
    timeout: int,
    verify: bool,
    no_download: bool,
    export_version: str = "4.2",
) -> tuple[Path, list[dict[str, Any]]]:
    normalized_export_version = str(export_version or "").strip()
    if normalized_export_version not in {"4.2", "3.8.99", "3.8.75"}:
        raise ValueError("Spine export version must be 4.2, 3.8.99, or 3.8.75")
    output_dir = _predict_saved_dir(output_root, slug_seed)
    downloads: list[dict[str, Any]] = []
    if not no_download:
        url = _normalize_base_url(
            api_base,
            f"/api/spine-agent/jobs/{quote(job_id, safe='')}/download",
        )
        response = _request_with_skill_version_compatibility(
            url=url,
            headers=_base_headers(api_key),
            send=lambda headers: requests.get(url, headers=headers, timeout=timeout, verify=verify),
        )
        response.raise_for_status()
        content_type = str(response.headers.get("content-type") or "").split(";", 1)[0].lower()
        if content_type != "application/zip":
            raise ValueError("Spine final package did not return application/zip")
        package_data = response.content
        if normalized_export_version != "4.2":
            export_url = _normalize_base_url(
                api_base,
                "/api/spine-agent/runtime-file",
            )
            response = _request_with_skill_version_compatibility(
                url=export_url,
                headers=_base_headers(api_key),
                send=lambda headers: requests.post(
                    export_url,
                    headers=headers,
                    data={
                        "display_name": _safe_slug(slug_seed),
                        "export_version": normalized_export_version,
                        "skeleton_format": "source",
                    },
                    files={
                        "file": (
                            "spine.zip",
                            package_data,
                            "application/zip",
                        )
                    },
                    timeout=timeout,
                    verify=verify,
                ),
            )
            response.raise_for_status()
            content_type = str(
                response.headers.get("content-type") or ""
            ).split(";", 1)[0].lower()
            if content_type != "application/zip":
                raise ValueError("Spine version export did not return application/zip")
            package_data = response.content
        _validate_spine_runtime_zip(
            package_data,
            expected_version_minor=normalized_export_version,
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        version_suffix = (
            "" if normalized_export_version == "4.2"
            else f"-spine-{normalized_export_version}"
        )
        target = output_dir / f"{_safe_slug(slug_seed)}{version_suffix}.zip"
        target.write_bytes(package_data)
        downloads.append({"type": "package", "path": str(target), "mime_type": content_type})
    _save_json(output_dir / "final_outputs.json", {
        "status": "success",
        "job_id": job_id,
        "outputs": downloads,
    })
    return output_dir, [{"type": "manifest", "path": str(output_dir / "final_outputs.json")}, *downloads]


def submit_sound_effect_generator(
    *,
    api_base: str,
    api_key: str,
    prompt: str,
    duration: float = 2,
    loop: bool = False,
    sound_pack: bool = False,
    variants: bool = False,
    count: int = 4,
    language: str = "en",
    temperature: float = 0.3,
    normalize: bool = True,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    normalized_duration = float(duration)
    if normalized_duration != 0.5 and not (normalized_duration.is_integer() and 1 <= normalized_duration <= 10):
        raise ValueError("duration must be 0.5 or an integer from 1 to 10 seconds")
    normalized_count = int(count)
    if not 1 <= normalized_count <= 10:
        raise ValueError("count must be between 1 and 10")
    if sound_pack and variants:
        raise ValueError("choose either sound-pack or variants, not both")
    data: dict[str, str] = {
        "prompt": prompt,
        "duration": str(normalized_duration),
        "loop": "true" if loop else "false",
        "sound_pack": "true" if sound_pack else "false",
        "variants": "true" if variants else "false",
        "count": str(normalized_count),
        "language": language,
        "temperature": str(float(temperature)),
        "normalize": "true" if normalize else "false",
    }

    url = _normalize_base_url(api_base, "/api/workflows/elevenlabs_generator/run")
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def run_sound_effect_generator(
    *,
    api_base: str,
    api_key: str,
    prompt: str,
    duration: float = 2,
    loop: bool = False,
    sound_pack: bool = False,
    variants: bool = False,
    count: int = 4,
    language: str = "en",
    temperature: float = 0.3,
    normalize: bool = True,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_sound_effect_generator(
        api_base=api_base,
        api_key=api_key,
        prompt=prompt,
        duration=duration,
        loop=loop,
        sound_pack=sound_pack,
        variants=variants,
        count=count,
        language=language,
        temperature=temperature,
        normalize=normalize,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("job_id") or submit_payload.get("api_job_id") or "").strip()
    if api_job_id:
        print(f"[INFO] submitted api_job_id={api_job_id}")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload=submit_payload,
        label="sound",
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def submit_texture_generator(
    *,
    api_base: str,
    api_key: str,
    prompt: str = "",
    texture_names: list[str] | None = None,
    self_loop: bool = True,
    project_id: str | None = None,
    thread_id: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    data: list[tuple[str, Any]] = [
        ("prompt", prompt),
        ("self_loop", "true" if self_loop else "false"),
    ]
    for name in texture_names or []:
        data.append(("texture_names", name))
    if project_id is not None:
        data.append(("project_id", project_id))
    if thread_id is not None:
        data.append(("thread_id", thread_id))

    url = _normalize_base_url(api_base, "/api/workflows/texture_gen/run")
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def run_texture_generator(
    *,
    api_base: str,
    api_key: str,
    prompt: str = "",
    texture_names: list[str] | None = None,
    self_loop: bool = True,
    project_id: str | None = None,
    thread_id: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_texture_generator(
        api_base=api_base,
        api_key=api_key,
        prompt=prompt,
        texture_names=texture_names,
        self_loop=self_loop,
        project_id=project_id,
        thread_id=thread_id,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("job_id") or submit_payload.get("api_job_id") or "").strip()
    if api_job_id:
        print(f"[INFO] submitted api_job_id={api_job_id}")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload=submit_payload,
        label="texture-gen",
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def submit_tileset_generator(
    *,
    api_base: str,
    api_key: str,
    prompt: str = "",
    terrain_mode: str = "dual",
    tileset_template: str = "dual_grid_15",
    foreground_texture: str = "",
    background_texture: str = "",
    remove_bg_method: str = "standard",
    project_id: str | None = None,
    thread_id: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    if tileset_template not in {"dual_grid_15", "tile-15", "dual_grid_pro"}:
        raise ValueError("unsupported tileset_template")
    normalized_terrain_mode = str(terrain_mode or "").strip().lower()
    if normalized_terrain_mode not in {"foreground", "background", "dual"}:
        raise ValueError("terrain_mode must be one of: foreground, background, dual")
    normalized_remove_bg_method = str(remove_bg_method or "").strip().lower()
    if normalized_remove_bg_method not in {"none", "standard", "advanced"}:
        raise ValueError("remove_bg_method must be one of: none, standard, advanced")
    has_foreground_texture = bool(str(foreground_texture or "").strip())
    has_background_texture = bool(str(background_texture or "").strip())
    expected_inputs = {
        "foreground": (True, False),
        "background": (False, True),
        "dual": (True, True),
    }[normalized_terrain_mode]
    if (has_foreground_texture, has_background_texture) != expected_inputs:
        requirements = {
            "foreground": "only --foreground-texture",
            "background": "only --background-texture",
            "dual": "both --foreground-texture and --background-texture",
        }
        raise ValueError(
            f"terrain_mode={normalized_terrain_mode} requires {requirements[normalized_terrain_mode]}"
        )
    files: list[tuple[str, tuple[str, bytes, str]]] = []
    if has_foreground_texture:
        path = Path(foreground_texture).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"foreground texture not found: {path}")
        _require_standard_texture(path, label="foreground texture")
        files.append(("foreground_texture", (path.name, path.read_bytes(), _mime_for_path(path))))
    if has_background_texture:
        path = Path(background_texture).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"background texture not found: {path}")
        _require_standard_texture(path, label="background texture")
        files.append(("background_texture", (path.name, path.read_bytes(), _mime_for_path(path))))
    single_terrain = normalized_terrain_mode != "dual"
    data: dict[str, str] = {
        "prompt": prompt,
        "tileset_template": tileset_template,
        "tileset_mode": "dual-grid-15",
        "terrain_mode": "single" if single_terrain else "dual",
        "remove_bg_method": normalized_remove_bg_method if single_terrain else "none",
    }
    if normalized_terrain_mode == "foreground":
        data["single_terrain_region"] = "foreground"
    elif normalized_terrain_mode == "background":
        data["single_terrain_region"] = "background"
    if project_id is not None:
        data["project_id"] = project_id
    if thread_id is not None:
        data["thread_id"] = thread_id

    url = _normalize_base_url(api_base, "/api/workflows/tileset_gen/run")
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        files=files or None,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def run_tileset_generator(
    *,
    api_base: str,
    api_key: str,
    prompt: str = "",
    terrain_mode: str = "dual",
    tileset_template: str = "dual_grid_15",
    foreground_texture: str = "",
    background_texture: str = "",
    remove_bg_method: str = "standard",
    project_id: str | None = None,
    thread_id: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_tileset_generator(
        api_base=api_base,
        api_key=api_key,
        prompt=prompt,
        terrain_mode=terrain_mode,
        tileset_template=tileset_template,
        foreground_texture=foreground_texture,
        background_texture=background_texture,
        remove_bg_method=remove_bg_method,
        project_id=project_id,
        thread_id=thread_id,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("job_id") or submit_payload.get("api_job_id") or "").strip()
    if api_job_id:
        print(f"[INFO] submitted api_job_id={api_job_id}")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload=submit_payload,
        label="tileset-gen",
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def _normalize_character_multi_view_mode(mode: str) -> str:
    normalized = str(mode or "pixel").strip().lower() or "pixel"
    if normalized not in {"pixel", "hd"}:
        raise ValueError("mode must be one of: pixel, hd")
    return normalized


def _normalize_character_multi_view_canvas_resolution(canvas_resolution: str) -> str:
    normalized = str(canvas_resolution or "1K").strip().upper() or "1K"
    if normalized not in {"1K", "2K"}:
        raise ValueError("canvas_resolution must be 1K or 2K")
    return normalized


def _normalize_character_multi_view_output_size(output_size: int | None) -> int | None:
    if output_size is None:
        return None
    parsed = int(output_size)
    if parsed <= 0:
        raise ValueError("output_size must be greater than 0")
    return parsed


def submit_character_multi_view_generator(
    *,
    api_base: str,
    api_key: str,
    reference_image: str,
    mode: str = "pixel",
    canvas_resolution: str = "1K",
    generation_speed: str = "normal",
    orientation: str = "纵版",
    direction_mode: str = "mirror",
    aspect_ratio: str = "",
    remove_bg_method: str = "standard",
    extra_constraint: str = "",
    output_size: int | None = None,
    project_id: str | None = None,
    thread_id: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    path = Path(reference_image).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"reference image not found: {path}")

    normalized_mode = _normalize_character_multi_view_mode(mode)
    normalized_output_size = _normalize_character_multi_view_output_size(output_size)
    normalized_canvas_resolution = (
        "2K"
        if normalized_mode == "hd"
        else _normalize_character_multi_view_canvas_resolution(canvas_resolution)
    )
    data: dict[str, str] = {
        "pixel": "true" if normalized_mode == "pixel" else "false",
        "canvas_resolution": normalized_canvas_resolution,
        "generation_speed": "normal",
        "orientation": orientation,
        "direction_mode": direction_mode,
        "aspect_ratio": aspect_ratio,
        "remove_bg_method": remove_bg_method,
        "extra_constraint": extra_constraint,
    }
    if normalized_output_size is not None:
        data["output_size"] = str(normalized_output_size)
    if project_id is not None:
        data["project_id"] = project_id
    if thread_id is not None:
        data["thread_id"] = thread_id

    files = {"reference_image": (path.name, path.read_bytes(), _mime_for_path(path))}
    url = _normalize_base_url(api_base, CHARACTER_MULTI_VIEW_ENDPOINT)
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        files=files,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def run_character_multi_view_generator(
    *,
    api_base: str,
    api_key: str,
    reference_image: str,
    mode: str = "pixel",
    canvas_resolution: str = "1K",
    generation_speed: str = "normal",
    orientation: str = "纵版",
    direction_mode: str = "mirror",
    aspect_ratio: str = "",
    remove_bg_method: str = "standard",
    extra_constraint: str = "",
    output_size: int | None = None,
    project_id: str | None = None,
    thread_id: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_character_multi_view_generator(
        api_base=api_base,
        api_key=api_key,
        reference_image=reference_image,
        mode=mode,
        canvas_resolution=canvas_resolution,
        generation_speed=generation_speed,
        orientation=orientation,
        direction_mode=direction_mode,
        aspect_ratio=aspect_ratio,
        remove_bg_method=remove_bg_method,
        extra_constraint=extra_constraint,
        output_size=output_size,
        project_id=project_id,
        thread_id=thread_id,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("job_id") or submit_payload.get("api_job_id") or "").strip()
    if api_job_id:
        print(f"[INFO] submitted api_job_id={api_job_id}")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload=submit_payload,
        label="character-multi-view",
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def _append_reference_image_files(files: list[tuple[str, tuple[str, bytes, str]]], reference_images: list[str] | None) -> None:
    for raw_path in reference_images or []:
        path = Path(raw_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"reference image not found: {path}")
        files.append(("reference_images", (path.name, path.read_bytes(), _mime_for_path(path))))


def _append_ui_reference_files(files: list[tuple[str, tuple[str, bytes, str]]], reference_images: list[str] | None) -> None:
    paths = [str(raw_path or "").strip() for raw_path in reference_images or [] if str(raw_path or "").strip()]
    if len(paths) > 8:
        raise ValueError("UI generation accepts at most 8 reference images")
    for path_text in paths:
        path = Path(path_text).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"reference image not found: {path}")
        files.append(("reference_files", (path.name, path.read_bytes(), _mime_for_path(path))))


def _normalize_ui_generation_mode(generation_mode: str) -> str:
    normalized = str(generation_mode or "generate").strip().lower() or "generate"
    aliases = {"generate": "generate", "extract": "ui_extract", "ui_extract": "ui_extract"}
    if normalized not in aliases:
        raise ValueError("mode must be one of: generate, extract")
    return aliases[normalized]


def smart_ui_split_settings(args: argparse.Namespace) -> dict[str, Any]:
    provider = SMART_UI_SPLIT_MODELS[args.generation_model]
    quality = dict(zip(IMAGE2_QUALITY_CHOICES, ("low", "medium", "high")))[args.quality]
    return {
        **({"generation_provider": provider} if provider else {}),
        "image2_quality": "medium" if provider == "nanobanana" else quality,
        "resolution": args.resolution,
        "call_count": args.call_count,
    }


def quote_smart_ui_split(settings: dict[str, Any]) -> dict[str, int]:
    # Read the versioned mirror of the canonical product pricing CSV.
    path = Path(__file__).resolve().parent / "references" / "ui_package_gen_pricing.csv"
    with path.open(encoding="utf-8", newline="") as pricing:
        rows = list(csv.DictReader(pricing))
    provider = settings.get("generation_provider") or next(
        row["generation_provider"] for row in rows if row["is_default"] == "true"
    )
    for row in rows:
        if row["generation_provider"] == provider and all(
            row[key] == str(settings[key]) for key in ("image2_quality", "resolution", "call_count")
        ):
            return {key: int(row[key]) for key in ("max_credits", "service_credits", "per_call_credits")}
    raise ValueError("Smart UI Split price unavailable for these options")


def submit_smart_ui_split(args: argparse.Namespace, *, verify: bool) -> dict[str, Any]:
    settings = smart_ui_split_settings(args)
    quote_details = quote_smart_ui_split(settings)
    if args.confirm_credits != quote_details["max_credits"]:
        raise ValueError(
            f"Confirm the estimated {quote_details['max_credits']}-credit reservation with the user "
            "before running Smart UI Split. Pass that amount with --confirm-credits."
        )
    reference_path = Path(args.reference_image).expanduser()
    if not reference_path.is_file():
        raise FileNotFoundError(f"UI reference not found: {reference_path}")
    request_options = dict(api_base=args.api_base, api_key=args.api_key, timeout=args.timeout, verify=verify)
    project_id, thread_id = prepare_workflow_project_context(
        **request_options, title="Smart UI Split", project_id=args.project_id, thread_id=args.thread_id,
    )
    asset_id = upload_project_input_asset(
        **request_options, project_id=project_id, image_path=args.reference_image,
    )
    operation_id = f"skill_smart_ui_split_{uuid.uuid4().hex}"
    source_message_id = _create_workflow_source_message(
        **request_options, project_id=project_id, thread_id=thread_id,
        prompt="Smart UI Split", client_id=operation_id,
    )
    return _game_design_api_request(
        **request_options, method="POST", endpoint=SMART_UI_SPLIT_ENDPOINT,
        json_body={
            "project_id": project_id, "thread_id": thread_id,
            "source_message_id": source_message_id, "client_operation_id": operation_id,
            "input_assets": [{"role": "primary_reference", "asset_id": asset_id, "ordinal": 0}],
            "prompt": "", **settings,
        },
    )


def save_smart_ui_split_package(
    args: argparse.Namespace, *, job_id: str, final_payload: dict[str, Any],
    output_root: Path, verify: bool,
) -> Path:
    result = final_payload.get("result")
    package = result.get("ui_package") if isinstance(result, dict) else None
    if not isinstance(package, dict):
        raise _compatibility_error("Smart UI Split result is missing its final UI package", job_id=job_id)
    package_url = package.get("packageUrl")
    checksum = package.get("packageSha256")
    size = package.get("packageByteSize")
    if not (
        isinstance(package_url, str)
        and re.fullmatch(r"/api/project-assets/ui/uifile_[0-9a-f]{32}/download", package_url)
        and isinstance(checksum, str) and re.fullmatch(r"[0-9a-f]{64}", checksum)
        and type(size) is int and 0 < size <= 80 * 1024**2
    ):
        raise _compatibility_error("Smart UI Split result is missing its final ZIP contract", job_id=job_id)

    def open_package() -> tuple[requests.Response, bool]:
        access = _game_design_api_request(
            api_base=args.api_base, api_key=args.api_key, timeout=args.timeout, verify=verify,
            method="POST", endpoint="/api/media/access", json_body={"url": package_url, "version": 2},
        )
        delivery = access.get("delivery")
        if delivery == "proxy":
            url = _normalize_base_url(args.api_base, package_url)
            headers = _base_headers(args.api_key)
        elif delivery in {"gcs", "oss", "cdn"}:
            url = str(access.get("url") or "")
            headers = None
        else:
            raise RuntimeError("Smart UI Split package delivery is unavailable")
        if urlparse(url).scheme != "https" or not urlparse(url).hostname:
            raise RuntimeError("Invalid Smart UI Split package delivery URL")
        response = requests.get(
            url, headers=headers, timeout=args.timeout, verify=verify, stream=True, allow_redirects=False,
        )
        return response, headers is None

    output_dir = _predict_saved_dir(output_root, f"smart-ui-split-{job_id}")
    target = output_dir / "package.meowa-ui.zip"
    try:
        response, signed = open_package()
        if signed and response.status_code in {401, 403}:
            response.close()
            response, _ = open_package()
        with response:
            if response.status_code != 200:
                raise RuntimeError(f"Smart UI Split package download returned HTTP {response.status_code}")
            content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/zip":
                raise ValueError("Smart UI Split package download did not return application/zip")
            output_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=output_dir) as temp_dir:
                partial = Path(temp_dir) / target.name
                digest = hashlib.sha256()
                written = 0
                with partial.open("wb") as output:
                    for chunk in response.iter_content(chunk_size=256 * 1024):
                        written += len(chunk)
                        if written > size:
                            raise ValueError("Smart UI Split package exceeds its declared size")
                        digest.update(chunk)
                        output.write(chunk)
                if written != size or digest.hexdigest() != checksum or not zipfile.is_zipfile(partial):
                    raise ValueError("Smart UI Split package failed integrity validation")
                partial.replace(target)
    except requests.RequestException as exc:
        print(
            "[WARN] Smart UI Split package download failed: "
            f"{_format_download_failure_diagnostics(exc)}",
            file=sys.stderr,
        )
        # The transport exception can contain a short-lived signed URL.
        raise RuntimeError("Smart UI Split package transfer failed. Retry with the same job ID.") from None
    return target


def submit_ui_generator(
    *,
    api_base: str,
    api_key: str,
    prompt: str,
    reference_images: list[str] | None = None,
    resolution: str = "2K",
    aspect_ratio: str = "1:1",
    quality: str = "standard",
    remove_bg_method: str = "standard",
    generation_mode: str = "generate",
    generation_model: str = "image-2.5",
    generation_speed: str = "normal",
    background_color: str = "#cccccc",
    remove_background: bool = True,
    split_components: bool = True,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    normalized_generation_mode = _normalize_ui_generation_mode(generation_mode)
    quality_map = {"standard": "low", "detailed": "medium", "ultimate": "high"}
    normalized_quality = str(quality or "standard").strip().lower()
    if normalized_quality not in quality_map:
        raise ValueError("quality must be one of: standard, detailed, ultimate")
    normalized_remove_bg_method = str(remove_bg_method or "standard").strip().lower()
    if normalized_remove_bg_method not in {"none", "standard", "advanced"}:
        raise ValueError("remove_bg_method must be one of: none, standard, advanced")
    if generation_model not in UI_GENERATION_MODEL_CHOICES:
        raise ValueError("generation_model must be one of: nano-banana, image-2, image-2.5")
    if generation_model in NATIVE_IMAGE2_MODELS and normalized_remove_bg_method == "advanced":
        raise ValueError("Image 2.5 background removal supports only none or standard")
    effective_remove_bg_method = normalized_remove_bg_method if remove_background else "none"
    data: dict[str, str] = {
        "prompt": prompt,
        "resolution": resolution,
        "aspect_ratio": aspect_ratio,
        "image2_quality": quality_map[normalized_quality],
        "generation_provider": (
            "nanobanana"
            if generation_model == "nano-banana"
            else generation_model.replace("image-2.", "image2_")
            if generation_model in NATIVE_IMAGE2_MODELS
            else "image2"
        ),
        "generation_speed": "normal",
        "background_color": background_color,
        "remove_background": "true" if remove_background else "false",
        "remove_bg_method": effective_remove_bg_method,
        "split_components": "true" if split_components else "false",
        "generation_mode": normalized_generation_mode,
    }

    files: list[tuple[str, tuple[str, bytes, str]]] = []
    _append_ui_reference_files(files, reference_images)
    if normalized_generation_mode == "ui_extract" and not files:
        raise ValueError("ui_extract mode requires at least one --reference-image")

    url = _normalize_base_url(api_base, UI_GEN_ENDPOINT)
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        files=files or None,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def run_ui_generator(
    *,
    api_base: str,
    api_key: str,
    prompt: str,
    reference_images: list[str] | None = None,
    resolution: str = "2K",
    aspect_ratio: str = "1:1",
    quality: str = "standard",
    remove_bg_method: str = "standard",
    generation_mode: str = "generate",
    generation_model: str = "image-2.5",
    generation_speed: str = "normal",
    background_color: str = "#cccccc",
    remove_background: bool = True,
    split_components: bool = True,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_ui_generator(
        api_base=api_base,
        api_key=api_key,
        prompt=prompt,
        reference_images=reference_images,
        resolution=resolution,
        aspect_ratio=aspect_ratio,
        quality=quality,
        remove_bg_method=remove_bg_method,
        generation_mode=generation_mode,
        generation_model=generation_model,
        generation_speed=generation_speed,
        background_color=background_color,
        remove_background=remove_background,
        split_components=split_components,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("job_id") or submit_payload.get("api_job_id") or "").strip()
    if api_job_id:
        print(f"[INFO] submitted api_job_id={api_job_id}")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload=submit_payload,
        label="ui-gen",
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def submit_map_workflow(
    *,
    api_base: str,
    api_key: str,
    workflow_id: str,
    prompt: str,
    reference_images: list[str] | None = None,
    mode: str = "standard",
    remove_bg_method: str = "",
    template: str = "",
    style_name: str = "",
    style_description: str = "",
    generation_speed: str = "normal",
    similar_tiles: bool = True,
    tile_only: bool = False,
    generation_model: str = "nano-banana",
    quality: str = "standard",
    project_id: str | None = None,
    thread_id: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    if workflow_id not in MAP_WORKFLOW_ENDPOINTS:
        raise ValueError(f"unsupported map workflow: {workflow_id}")
    if workflow_id == "hd_hex_isometric_gen" and mode == "heptaploid":
        raise ValueError("hd_hex_isometric_gen heptaploid mode is temporarily unavailable")
    if workflow_id == "hd_hex_isometric_gen" and generation_model != "nano-banana":
        raise ValueError("hd_hex_isometric_gen generation_model must be nano-banana")

    data: dict[str, str] = {
        "prompt": prompt,
        "mode": mode,
        "generation_speed": "normal",
        "similar_tiles": "true" if similar_tiles else "false",
        "tile_only": "true" if tile_only and mode == "standard" else "false",
    }
    if workflow_id == "hd_hex_isometric_gen":
        data["generation_provider"] = "nanobanana"
    if template:
        data["template"] = template
    if remove_bg_method:
        data["remove_bg_method"] = remove_bg_method
    for key, value in {
        "style_name": style_name,
        "style_description": style_description,
    }.items():
        if value not in (None, ""):
            data[key] = str(value)
    if project_id is not None:
        data["project_id"] = project_id
    if thread_id is not None:
        data["thread_id"] = thread_id

    files: list[tuple[str, tuple[str, bytes, str]]] = []
    _append_reference_image_files(files, reference_images)

    url = _normalize_base_url(api_base, MAP_WORKFLOW_ENDPOINTS[workflow_id])
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        files=files or None,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def run_map_workflow(
    *,
    api_base: str,
    api_key: str,
    workflow_id: str,
    label: str = "map",
    prompt: str,
    reference_images: list[str] | None = None,
    mode: str = "standard",
    remove_bg_method: str = "",
    template: str = "",
    style_name: str = "",
    style_description: str = "",
    generation_speed: str = "normal",
    similar_tiles: bool = True,
    tile_only: bool = False,
    generation_model: str = "nano-banana",
    quality: str = "standard",
    project_id: str | None = None,
    thread_id: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_map_workflow(
        api_base=api_base,
        api_key=api_key,
        workflow_id=workflow_id,
        prompt=prompt,
        reference_images=reference_images,
        mode=mode,
        remove_bg_method=remove_bg_method,
        template=template,
        style_name=style_name,
        style_description=style_description,
        generation_speed=generation_speed,
        similar_tiles=similar_tiles,
        tile_only=tile_only,
        generation_model=generation_model,
        quality=quality,
        project_id=project_id,
        thread_id=thread_id,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("job_id") or submit_payload.get("api_job_id") or "").strip()
    if api_job_id:
        print(f"[INFO] submitted api_job_id={api_job_id}")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload=submit_payload,
        label=label,
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def submit_music_generator(
    *,
    api_base: str,
    api_key: str,
    prompt: str = "",
    audio_generate: bool = False,
    demo: bool = False,
    reference_images: list[str] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    data: dict[str, str] = {
        "prompt": prompt,
        "audio_generate": "true" if audio_generate else "false",
        "demo": "true" if demo else "false",
    }
    files: list[tuple[str, tuple[str, bytes, str]]] = []
    for raw_path in reference_images or []:
        path = Path(raw_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"reference image not found: {path}")
        files.append(("reference_images", (path.name, path.read_bytes(), _mime_for_path(path))))

    url = _normalize_base_url(api_base, "/api/workflows/music_generator/run")
    response, payload = _request_json(
        method="POST",
        url=url,
        headers=_base_headers(api_key),
        data=data,
        files=files or None,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    return payload


def poll_job(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    url = _normalize_base_url(api_base, f"/api/jobs/{api_job_id}")
    response, payload = _request_json(
        method="GET",
        url=url,
        headers=_base_headers(api_key),
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(payload))
    _validate_job_payload(payload, expected_job_id=api_job_id)
    return payload


def run_music_generator(
    *,
    api_base: str,
    api_key: str,
    prompt: str = "",
    audio_generate: bool = False,
    demo: bool = False,
    reference_images: list[str] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_music_generator(
        api_base=api_base,
        api_key=api_key,
        prompt=prompt,
        audio_generate=audio_generate,
        demo=demo,
        reference_images=reference_images,
        timeout=timeout,
        verify=verify,
    )
    jobs_url = str(submit_payload.get("jobs_url") or "").strip()
    if jobs_url:
        final_payload = poll_job_until_done(
            jobs_url=jobs_url,
            api_key=api_key,
            timeout=timeout,
            max_wait=max_wait,
            poll_interval=poll_interval,
            verify=verify,
        )
        return submit_payload, final_payload

    api_job_id = str(submit_payload.get("job_id") or submit_payload.get("api_job_id") or "").strip()
    if not api_job_id:
        raise RuntimeError("music submit response missing job_id")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload={"job_id": api_job_id},
        label="music",
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def prepare_meowa_tts_prompt(
    *,
    api_base: str,
    api_key: str,
    text: str,
    voice_hint: str = "",
    language: str = MEOWA_TTS_DEFAULT_LANGUAGE,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    """Mirror the web AI polish button: returns {text, voice_description, language}."""
    normalized_text = str(text or "").strip()
    if not normalized_text:
        raise ValueError("--text is required")
    if language not in MEOWA_TTS_LANGUAGE_CHOICES:
        raise ValueError(f"--language must be one of: {', '.join(MEOWA_TTS_LANGUAGE_CHOICES)}")
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, MEOWA_TTS_PROMPT_ENDPOINT),
        headers={**_base_headers(api_key), "Content-Type": "application/json"},
        json_body={
            "text": normalized_text,
            "voice_hint": str(voice_hint or "").strip(),
            "language": language,
        },
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(body))
    polished_text = str(body.get("text") or "").strip()
    voice_description = str(body.get("voice_description") or "").strip()
    if not polished_text or not voice_description:
        raise RuntimeError("tts prompt polish response missing text or voice_description")
    return {"text": polished_text, "voice_description": voice_description, "language": language}


def submit_meowa_tts(
    *,
    api_base: str,
    api_key: str,
    text: str,
    project_id: str,
    thread_id: str = "",
    voice_description: str = MEOWA_TTS_DEFAULT_VOICE_DESCRIPTION,
    language: str = MEOWA_TTS_DEFAULT_LANGUAGE,
    client_operation_id: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    normalized_text = str(text or "").strip()
    if not normalized_text:
        raise ValueError("--text is required")
    if len(normalized_text) > MEOWA_TTS_MAX_TEXT_CHARACTERS:
        raise ValueError(
            f"--text must not exceed {MEOWA_TTS_MAX_TEXT_CHARACTERS} characters "
            f"(got {len(normalized_text)})"
        )
    normalized_voice = str(voice_description or "").strip()
    if not normalized_voice:
        raise ValueError("--voice must not be empty")
    if language not in MEOWA_TTS_LANGUAGE_CHOICES:
        raise ValueError(f"--language must be one of: {', '.join(MEOWA_TTS_LANGUAGE_CHOICES)}")
    normalized_project_id = str(project_id or "").strip()
    if not normalized_project_id:
        raise ValueError("project_id is required")
    operation_id = str(client_operation_id or "").strip()
    if not operation_id:
        operation_seed = f"{normalized_project_id}:{thread_id}:{normalized_text}:{normalized_voice}:{language}:{uuid.uuid4().hex}"
        operation_id = f"tts:{hashlib.sha256(operation_seed.encode('utf-8')).hexdigest()[:32]}"
    payload = {
        "project_id": normalized_project_id,
        "thread_id": str(thread_id or "").strip() or None,
        "client_operation_id": operation_id,
        "text": normalized_text,
        "voice_description": normalized_voice,
        "language": language,
    }
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, MEOWA_TTS_ENDPOINT),
        headers={**_base_headers(api_key), "Content-Type": "application/json"},
        json_body=payload,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(body))
    return body


def run_meowa_tts(
    *,
    api_base: str,
    api_key: str,
    text: str,
    project_id: str,
    thread_id: str = "",
    voice_description: str = MEOWA_TTS_DEFAULT_VOICE_DESCRIPTION,
    language: str = MEOWA_TTS_DEFAULT_LANGUAGE,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_meowa_tts(
        api_base=api_base,
        api_key=api_key,
        text=text,
        project_id=project_id,
        thread_id=thread_id,
        voice_description=voice_description,
        language=language,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("job_id") or submit_payload.get("api_job_id") or "").strip()
    if not api_job_id:
        raise RuntimeError("tts submit response missing job_id")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload={"job_id": api_job_id},
        label="tts",
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def submit_meowa_voice_clone(
    *,
    api_base: str,
    api_key: str,
    text: str,
    reference_audios: list[str],
    project_id: str,
    thread_id: str = "",
    language: str = MEOWA_VOICE_CLONE_DEFAULT_LANGUAGE,
    emotion: str = MEOWA_VOICE_CLONE_DEFAULT_EMOTION,
    emotion_intensity: float = MEOWA_VOICE_CLONE_DEFAULT_EMOTION_INTENSITY,
    client_operation_id: str = "",
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    normalized_text = str(text or "").strip()
    if not normalized_text:
        raise ValueError("--text is required")
    if len(normalized_text) > MEOWA_TTS_MAX_TEXT_CHARACTERS:
        raise ValueError(
            f"--text must not exceed {MEOWA_TTS_MAX_TEXT_CHARACTERS} characters "
            f"(got {len(normalized_text)})"
        )
    if language not in MEOWA_VOICE_CLONE_LANGUAGE_CHOICES:
        raise ValueError(f"--language must be one of: {', '.join(MEOWA_VOICE_CLONE_LANGUAGE_CHOICES)}")
    clips = [str(value or "").strip() for value in reference_audios or [] if str(value or "").strip()]
    if not clips:
        raise ValueError("--reference-audio is required at least once")
    if len(clips) > MEOWA_VOICE_CLONE_MAX_REFERENCE_FILES:
        raise ValueError(
            f"--reference-audio accepts at most {MEOWA_VOICE_CLONE_MAX_REFERENCE_FILES} clips"
        )
    files: list[tuple[str, tuple[str, bytes, str]]] = []
    for clip in clips:
        clip_path = Path(clip).expanduser().resolve()
        if clip_path.suffix.lower() not in MEOWA_VOICE_CLONE_REFERENCE_SUFFIXES:
            raise ValueError(
                "--reference-audio must be one of: "
                + ", ".join(sorted(suffix.lstrip(".") for suffix in MEOWA_VOICE_CLONE_REFERENCE_SUFFIXES))
            )
        part = _upload_part(str(clip_path), label="reference audio")
        if not part[1] or len(part[1]) > MEOWA_VOICE_CLONE_MAX_REFERENCE_BYTES:
            raise ValueError(
                "each --reference-audio clip must be 1 byte to "
                f"{MEOWA_VOICE_CLONE_MAX_REFERENCE_BYTES // (1024 * 1024)} MB"
            )
        files.append(("reference_audios", part))
    normalized_project_id = str(project_id or "").strip()
    if not normalized_project_id:
        raise ValueError("project_id is required")
    operation_id = str(client_operation_id or "").strip()
    clone_emotion = normalize_meowa_voice_clone_emotion(emotion)
    clone_emotion_intensity = normalize_meowa_voice_clone_emotion_intensity(emotion_intensity)
    if not operation_id:
        operation_seed = (
            f"{normalized_project_id}:{thread_id}:{normalized_text}:{language}:"
            f"{clone_emotion}:{clone_emotion_intensity}:{uuid.uuid4().hex}"
        )
        operation_id = f"voice-clone:{hashlib.sha256(operation_seed.encode('utf-8')).hexdigest()[:32]}"
    data: dict[str, Any] = {
        "project_id": normalized_project_id,
        "client_operation_id": operation_id,
        "text": normalized_text,
        "language": language,
        "emotion": clone_emotion,
        "emotion_intensity": format_meowa_voice_clone_emotion_intensity(clone_emotion_intensity),
    }
    normalized_thread_id = str(thread_id or "").strip()
    if normalized_thread_id:
        data["thread_id"] = normalized_thread_id
    response, body = _request_json(
        method="POST",
        url=_normalize_base_url(api_base, MEOWA_VOICE_CLONE_ENDPOINT),
        headers=_base_headers(api_key),
        data=data,
        files=files,
        timeout=timeout,
        verify=verify,
    )
    if response.status_code >= 400:
        raise RuntimeError(_format_json_for_display(body))
    return body


def run_meowa_voice_clone(
    *,
    api_base: str,
    api_key: str,
    text: str,
    reference_audios: list[str],
    project_id: str,
    thread_id: str = "",
    language: str = MEOWA_VOICE_CLONE_DEFAULT_LANGUAGE,
    emotion: str = MEOWA_VOICE_CLONE_DEFAULT_EMOTION,
    emotion_intensity: float = MEOWA_VOICE_CLONE_DEFAULT_EMOTION_INTENSITY,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    submit_payload = submit_meowa_voice_clone(
        api_base=api_base,
        api_key=api_key,
        text=text,
        reference_audios=reference_audios,
        project_id=project_id,
        thread_id=thread_id,
        language=language,
        emotion=emotion,
        emotion_intensity=emotion_intensity,
        timeout=timeout,
        verify=verify,
    )
    api_job_id = str(submit_payload.get("job_id") or submit_payload.get("api_job_id") or "").strip()
    if not api_job_id:
        raise RuntimeError("voice-clone submit response missing job_id")
    final_payload = wait_submitted_workflow_job(
        api_base=api_base,
        api_key=api_key,
        submit_payload={"job_id": api_job_id},
        label="voice-clone",
        timeout=timeout,
        max_wait=max_wait,
        poll_interval=poll_interval,
        verify=verify,
    )
    return submit_payload, final_payload


def poll_animate_job(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    timeout: int = DEFAULT_TIMEOUT,
    verify: bool = True,
) -> dict[str, Any]:
    return poll_job(
        api_base=api_base,
        api_key=api_key,
        api_job_id=api_job_id,
        timeout=timeout,
        verify=verify,
    )


def wait_animate_job(
    *,
    api_base: str,
    api_key: str,
    api_job_id: str,
    timeout: int = DEFAULT_TIMEOUT,
    max_wait: int = DEFAULT_MAX_WAIT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    verify: bool = True,
) -> dict[str, Any]:
    return _wait_for_terminal_payload(
        poll_once=lambda: poll_animate_job(
                api_base=api_base,
                api_key=api_key,
                api_job_id=api_job_id,
                timeout=timeout,
                verify=verify,
        ),
        label="animate",
        terminal_statuses=TERMINAL_ANIMATE_STATUSES,
        max_wait=max_wait,
        poll_interval=poll_interval,
    )


def _extract_downloadable_output_urls(
    payload: dict[str, Any],
    *,
    workflow_id: str,
    api_base: str = DEFAULT_API_BASE,
) -> list[tuple[str, str]]:
    return [
        (key, url)
        for key, url in _collect_http_urls(payload, api_base=api_base)
        if _looks_like_downloadable_output_url(key, url, workflow_id=workflow_id)
    ]


def _build_job_refresh_poller(
    *,
    api_base: str,
    api_key: str,
    submit_payload: dict[str, Any],
    final_payload: dict[str, Any],
    workflow_id: str,
    timeout: int,
    verify: bool,
) -> Callable[[], dict[str, Any]] | None:
    if not str(api_key or "").strip():
        return None
    job_id = str(
        final_payload.get("api_job_id")
        or final_payload.get("job_id")
        or submit_payload.get("api_job_id")
        or submit_payload.get("job_id")
        or ""
    ).strip()
    raw_jobs_url = str(submit_payload.get("jobs_url") or "").strip()
    resolved_jobs_url = ""
    if raw_jobs_url:
        candidate = (
            _normalize_base_url(api_base, raw_jobs_url)
            if raw_jobs_url.startswith("/")
            else raw_jobs_url
        )
        if _should_send_auth_headers(candidate):
            resolved_jobs_url = candidate
            if not job_id:
                job_id = urlparse(candidate).path.rstrip("/").rsplit("/", 1)[-1]

    if workflow_id in {"pixel_gen", PIXEL_GENERAL_WORKFLOW_ID} and job_id:
        return lambda: poll_pixel_gen_job(
            api_base=api_base,
            api_key=api_key,
            api_job_id=job_id,
            timeout=timeout,
            verify=verify,
        )
    if workflow_id == "hd_gen" and job_id:
        return lambda: poll_hd_gen_job(
            api_base=api_base,
            api_key=api_key,
            api_job_id=job_id,
            timeout=timeout,
            verify=verify,
        )
    if resolved_jobs_url:
        def _poll_jobs_url_once() -> dict[str, Any]:
            response, payload = _request_json(
                method="GET",
                url=resolved_jobs_url,
                headers=_base_headers(api_key),
                timeout=timeout,
                verify=verify,
            )
            if response.status_code >= 400:
                raise RuntimeError(_format_json_for_display(payload))
            _validate_job_payload(payload, expected_job_id=job_id)
            return payload
        return _poll_jobs_url_once
    if job_id:
        return lambda: poll_job(
            api_base=api_base,
            api_key=api_key,
            api_job_id=job_id,
            timeout=timeout,
            verify=verify,
        )
    return None


def _save_run_outputs(
    *,
    output_root: str,
    slug_seed: str,
    submit_payload: dict[str, Any],
    final_payload: dict[str, Any],
    timeout: int,
    verify: bool,
    api_key: str = "",
    no_download: bool = False,
    workflow_id: str = "",
    api_base: str = DEFAULT_API_BASE,
    refresh_payload: Callable[[], dict[str, Any]] | None = None,
) -> tuple[Path, list[dict[str, Any]]]:
    output_dir = _predict_saved_dir(output_root, slug_seed)
    downloads: list[dict[str, Any]] = []
    normalized_workflow_id = str(workflow_id or _payload_workflow_id(final_payload)).strip()
    urls = _extract_downloadable_output_urls(
        final_payload,
        workflow_id=normalized_workflow_id,
        api_base=api_base,
    )
    job_id = str(
        final_payload.get("api_job_id")
        or final_payload.get("job_id")
        or submit_payload.get("api_job_id")
        or submit_payload.get("job_id")
        or ""
    ).strip()
    succeeded = str(final_payload.get("status") or "").strip().lower() in {
        "success",
        "completed",
    }
    if succeeded and normalized_workflow_id and not no_download and not urls:
        raise _compatibility_error(
            "successful job response contained no downloadable declared final media",
            job_id=job_id,
        )
    if not no_download and urls:
        print(f"[INFO] downloading_outputs count={len(urls)} to={output_dir}")
        headers = _base_headers(api_key) if api_key else None
        poll_for_refresh = refresh_payload
        if poll_for_refresh is None:
            poll_for_refresh = _build_job_refresh_poller(
                api_base=api_base,
                api_key=api_key,
                submit_payload=submit_payload,
                final_payload=final_payload,
                workflow_id=normalized_workflow_id,
                timeout=timeout,
                verify=verify,
            )
        refresh_urls = None
        if poll_for_refresh is not None:
            def _refresh_final_urls() -> list[tuple[str, str]]:
                refreshed = poll_for_refresh()
                if not isinstance(refreshed, dict):
                    return []
                refreshed_workflow_id = _payload_workflow_id(refreshed)
                if (
                    refreshed_workflow_id
                    and normalized_workflow_id
                    and refreshed_workflow_id != normalized_workflow_id
                ):
                    raise _compatibility_error(
                        "refreshed job workflow does not match expected workflow",
                        job_id=job_id,
                    )
                return _extract_downloadable_output_urls(
                    refreshed,
                    workflow_id=normalized_workflow_id,
                    api_base=api_base,
                )
            refresh_urls = _refresh_final_urls
        downloads.extend(_download_named_urls(
            urls=urls,
            output_dir=output_dir,
            timeout=timeout,
            verify=verify,
            headers=headers,
            refresh_urls=refresh_urls,
        ))
    if succeeded and normalized_workflow_id and not no_download and not downloads:
        raise RuntimeError(
            f"{normalized_workflow_id} job succeeded but no final media could be downloaded"
        )
    final_outputs_path = output_dir / "final_outputs.json"
    manifest = {
        "status": str(final_payload.get("status") or "").strip(),
        "job_id": str(final_payload.get("api_job_id") or final_payload.get("job_id") or "").strip(),
        "outputs": [
            {
                "type": item.get("type"),
                "path": item.get("path"),
                "mime_type": item.get("mime_type"),
            }
            for item in downloads
        ],
    }
    _save_json(final_outputs_path, manifest)
    downloads.insert(0, {"type": "manifest", "path": str(final_outputs_path)})
    return output_dir, downloads


def _local_run_summary(
    *,
    submit_payload: dict[str, Any],
    final_payload: dict[str, Any],
    downloads: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "status": str(final_payload.get("status") or "").strip(),
        "job_id": str(
            final_payload.get("api_job_id")
            or final_payload.get("job_id")
            or submit_payload.get("api_job_id")
            or submit_payload.get("job_id")
            or ""
        ).strip(),
        "outputs": [
            {
                "type": item.get("type"),
                "path": item.get("path"),
                "mime_type": item.get("mime_type"),
            }
            for item in downloads
            if item.get("type") == "media"
        ],
    }


def _bounded_integer(minimum: int, maximum: int) -> Callable[[str], int]:
    def parse(value: str) -> int:
        parsed = int(value)
        if not minimum <= parsed <= maximum:
            raise argparse.ArgumentTypeError(
                f"value must be between {minimum} and {maximum}"
            )
        return parsed

    return parse


class RemoveBackgroundQualityAction(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values)
        namespace._remove_bg_quality_explicit = True


class AnimationEditAlphaAction(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values)
        setattr(namespace, "_edit_alpha_explicit", True)


class ImageEditOptionAction(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values)
        setattr(namespace, f"_image_edit_{self.dest}_explicit", True)


class GameAssetsArgumentParser(argparse.ArgumentParser):
    def parse_args(self, args=None, namespace=None):
        arguments = list(sys.argv[1:] if args is None else args)
        help_actions = []
        if "general-image-run" in arguments and any(flag in arguments for flag in ("--help", "-h")):
            model = "image-2.5"
            for index, argument in enumerate(arguments):
                if argument == "--generation-model" and index + 1 < len(arguments):
                    model = arguments[index + 1]
                elif argument.startswith("--generation-model="):
                    model = argument.split("=", 1)[1]
            commands = next(action.choices for action in self._actions if isinstance(action, argparse._SubParsersAction))
            for action in commands["general-image-run"]._actions:
                help_actions.append((action, action.choices, action.help))
                if model != "image-2.6" and action.dest in {"output_format", "gif_size", "frame_count"}:
                    action.help = argparse.SUPPRESS
                elif model != "nano-banana" and action.dest == "resolution":
                    action.choices = ["1K", "2K"]
                elif model != "nano-banana" and action.dest == "aspect_ratio":
                    action.choices = ["1:1", "3:4", "4:3", "9:16", "16:9"]
                elif (model == "nano-banana" and action.dest == "quality") or (model not in NATIVE_IMAGE2_MODELS and action.dest == "remove_bg_method"):
                    action.help = argparse.SUPPRESS
        try:
            parsed = super().parse_args(arguments, namespace)
        finally:
            for action, choices, help_text in help_actions:
                action.choices, action.help = choices, help_text
        if parsed.command in {"image-expander-run", "image-expander-prompt", "custom-workflow-run", "pixel-character-reskin-run"} and parsed.thread_id and not parsed.project_id:
            self.error("--thread-id requires --project-id")
        if parsed.command in {"animate-run", "animate-submit"}:
            if parsed.intelligence == "standard" and parsed.output_frames not in {4, 6, 8, 10, 12, 16}:
                self.error("Standard animation supports 4, 6, 8, 10, 12, or 16 frames; Advanced supports every integer from 3 to 16")
            if not getattr(parsed, "animation_model_explicit", False) and Image is not None and Path(parsed.image_file).expanduser().is_file():
                try:
                    with Image.open(Path(parsed.image_file).expanduser()) as source:
                        parsed.animation_model = "pixel-engine-v1.1" if max(source.size) <= 256 else "frame-engine-v1.1"
                except OSError:
                    pass  # The existing source validation reports invalid image files before submission.
        if parsed.command in {"hd-gen-run", "hd-gen-submit"} and parsed.generation_model in NATIVE_IMAGE2_MODELS and parsed.remove_bg_method == "advanced":
            self.error("Image2.5 background removal supports only none or standard (free)")
        if parsed.command == "image-expander-run" and not any(arg.split("=", 1)[0] == "--basic-prompt" for arg in arguments):
            parsed.basic_prompt = IMAGE_EXPANDER_BASIC_PROMPTS[parsed.view_preset]
        quality_explicit = vars(parsed).pop("_remove_bg_quality_explicit", False)
        if parsed.command in {"remove-background-submit", "remove-background-run"} and not quality_explicit:
            parsed.quality = "standard" if parsed.mode == "pixel" else "advanced"
        edit_alpha_explicit = vars(parsed).pop("_edit_alpha_explicit", False)
        if parsed.command in {"meowa-animation-edit-run", "meowa-animation-edit-prompts"} and not edit_alpha_explicit:
            parsed.alpha_mode = "sharp" if parsed.style_mode == "pixel" else "soft"
        model_explicit = vars(parsed).pop("_image_edit_generation_model_explicit", False)
        resolution_explicit = vars(parsed).pop("_image_edit_resolution_explicit", False)
        if parsed.command in {"image-edit-run", "one-click-upgrade-run"} and parsed.mode == "hd":
            if not model_explicit:
                parsed.generation_model = "image-2.5" if parsed.command == "image-edit-run" else "image-2"
            if not resolution_explicit:
                parsed.resolution = "2K"
        remove_bg_explicit = vars(parsed).pop("_image_edit_remove_bg_method_explicit", False)
        clone_prompt_explicit = vars(parsed).pop("_image_edit_prompt_explicit", False)
        if parsed.command in {"asset-clone-run", "asset-clone-prompt"} and not clone_prompt_explicit:
            parsed.prompt = f"参考图 1 的布局，生成{parsed.clone_count} 个不同外观的美术资产，保持美术风格一致。"
        if parsed.command == "asset-clone-run" and not remove_bg_explicit:
            parsed.remove_bg_method = "none" if parsed.generation_model == "nano-banana" else "standard"
        ui_quality_explicit = vars(parsed).pop("quality_explicit", False)
        if parsed.command in (UI_GEN_SUBMIT_COMMANDS | UI_GEN_RUN_COMMANDS) and not ui_quality_explicit:
            parsed.quality = "standard" if parsed.generation_model in NATIVE_IMAGE2_MODELS else "detailed"
        if parsed.command == "general-image-run":
            explicit = {argument.split("=", 1)[0] for argument in arguments if argument.startswith("--")}
            if parsed.output_format != "gif" and explicit.intersection({"--gif-size", "--frame-count"}):
                self.error("GIF size and frame count require --output-format gif")
            if parsed.output_format == "gif" and parsed.generation_model != "image-2.6":
                self.error("GIF output requires --generation-model image-2.6")
            if parsed.generation_model != "nano-banana":
                if parsed.resolution not in {"1K", "2K"} or parsed.aspect_ratio not in {"1:1", "3:4", "4:3", "9:16", "16:9"}:
                    self.error("Selected image model supports 1K/2K and the standard five aspect ratios")
                if parsed.generation_model == "image-2" and "--remove-bg-method" in explicit:
                    self.error("Background removal is available only with Image2.5")
            elif explicit.intersection({"--quality", "--remove-bg-method"}):
                self.error("Quality and background removal apply only to the selected Image2 model")
        return parsed


def media_storage_settings(*, api_base: str, api_key: str, timeout: int, verify: bool,
                           media_storage_site: str | None = None) -> dict[str, str]:
    url = _normalize_base_url(api_base, "/api/auth/me/media-storage")
    response, payload = _request_json(
        method="GET" if media_storage_site is None else "PATCH", url=url,
        headers=_base_headers(api_key), timeout=timeout, verify=verify,
        json_body=None if media_storage_site is None else {"media_storage_site": media_storage_site},
    )
    response.raise_for_status()
    site = payload.get("media_storage_site")
    if site not in {"auto", "domestic", "overseas"}:
        raise ValueError("Invalid account storage preference")
    return {"media_storage_site": site}


def build_parser() -> argparse.ArgumentParser:
    parser = GameAssetsArgumentParser(description="Create production-ready game assets with Meowa.")
    parser.add_argument("--version", action="version", version=f"meowart_api.py {MEOWART_API_CLI_VERSION}")
    parser.add_argument(
        "--output-dir",
        "--output_dir",
        dest="output_dir",
        default="",
        help="Output root; the runner creates one task subdirectory",
    )
    parser.set_defaults(
        api_base=DEFAULT_API_BASE,
        api_key="",
        insecure=False,
        work_dir=DEFAULT_WORK_DIR,
        timeout=DEFAULT_TIMEOUT,
        max_wait=DEFAULT_MAX_WAIT,
        poll_interval=DEFAULT_POLL_INTERVAL,
        no_download=False,
    )

    subparsers = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for action in ("capabilities", "list", "create", "open", "read", "run", "cancel", "preview", "export", "publication", "publish", "unpublish", "assets", "import"):
        command = subparsers.add_parser(f"game-development-{action}", help=f"Game workbench: {action}")
        if action not in ("capabilities", "list"):
            command.add_argument("--project-id", required=action != "create", default="")
        if action == "list":
            command.add_argument("--q", default="", help="Search game names")
            command.add_argument("--limit", type=int, default=24)
            command.add_argument("--offset", type=int, default=0)
        if action == "create":
            command.add_argument("--prompt", required=True, help="Game idea saved as initial_prompt; creation does not start development")
        if action == "read":
            command.add_argument("--after", type=int, default=0)
        if action == "run":
            command.add_argument("--prompt", required=True)
            command.add_argument("--request-id", default="")
        if action == "cancel":
            command.add_argument("--turn-id", required=True)
        if action in ("publish", "unpublish"):
            command.add_argument("--revision", type=int, required=True)
            command.add_argument("--generation", type=int, required=True)
        if action == "publish":
            command.add_argument("--build-id", required=True)
        if action == "import":
            command.add_argument("--source-url", required=True, help="Owned final library image URL; imported for the next development task")
    subparsers.add_parser("media-storage-get", help="Read this account's media storage and download route")
    storage = subparsers.add_parser("media-storage-set", help="Set media storage and download route; domestic downloads can fall back to the original")
    storage.add_argument("--media-storage-site", choices=("auto", "domestic", "overseas"), default="auto")

    def option_exists(command_parser: argparse.ArgumentParser, *option_strings: str) -> bool:
        known_options = {
            option
            for action in command_parser._actions
            for option in getattr(action, "option_strings", ())
        }
        return any(option in known_options for option in option_strings)

    def add_if_missing(command_parser: argparse.ArgumentParser, *option_strings: str, **kwargs: Any) -> None:
        if not option_exists(command_parser, *option_strings):
            command_parser.add_argument(*option_strings, **kwargs)

    def add_shared_path_args(command_parser: argparse.ArgumentParser) -> None:
        add_if_missing(
            command_parser,
            "--output-dir",
            "--output_dir",
            dest="output_dir",
            default=argparse.SUPPRESS,
            help="Output root; the runner creates one task subdirectory",
        )

    def add_shared_runtime_args(command_parser: argparse.ArgumentParser) -> None:
        return None

    def add_animation_source_control_args(command_parser: argparse.ArgumentParser) -> None:
        command_parser.add_argument(
            "--color-count",
            type=int,
            default=None,
            help="Pixel palette size, from 2 to 64 colors",
        )
        command_parser.add_argument("--padding-top", type=int, default=0, help="Transparent pixels above the source")
        command_parser.add_argument("--padding-down", type=int, default=0, help="Transparent pixels below the source")
        command_parser.add_argument("--padding-left", type=int, default=0, help="Transparent pixels left of the source")
        command_parser.add_argument("--padding-right", type=int, default=0, help="Transparent pixels right of the source")

    def add_map_preset_filter_args(command_parser: argparse.ArgumentParser) -> None:
        command_parser.add_argument(
            "--type",
            dest="map_type",
            default="",
            choices=tuple(MAP_REFERENCE_TYPE_TO_WORKFLOW),
            help="Reference family; use --categories to see its themes and layouts",
        )
        command_parser.add_argument("--theme", default="", help="Exact theme from --categories, e.g. grassland or modern")
        command_parser.add_argument(
            "--layout",
            default="",
            choices=("single", "2x2", "7-cell", "template"),
            help="Friendly layout filter; requires --type",
        )
        command_parser.add_argument("--query", default="", help="Optional text refinement after type/theme/layout filters")
        command_parser.add_argument("--tile-size", default="", help="Optional tile size filter, e.g. 1x1, 2x2, 7-cell")
        command_parser.add_argument("--asset-kind", default="", help="Optional asset kind filter: reference or template")
        command_parser.add_argument("--group", default="", help="Advanced exact group filter; prefer --layout")
        command_parser.add_argument("--limit", type=int, default=20)
        command_parser.set_defaults(workflow_id="", template_id="")

    def add_map_workflow_args(
        command_parser: argparse.ArgumentParser,
        *,
        modes: tuple[str, ...],
        include_remove_bg: bool = False,
        include_template: bool = False,
        include_hd_provider: bool = False,
        similar_tiles_default: bool = True,
    ) -> None:
        command_parser.add_argument("--prompt", required=True, help="Map tile requirement")
        command_parser.add_argument("--reference-image", action="append", default=[], help=(
            "Reference image; tetraploid accepts 1 large (>200 px visible width) or 3 small (<=200 px); other modes require small references"
            if "wall" in modes else
            "Reference image; tetraploid accepts 1 medium or 2-4 small references; heptaploid accepts 1 large (>360 px visible width) or 2-7 small (<=256 px) references, never medium or mixed sizes; medium 257-360 px"
            if "heptaploid" in modes else "Reference image; can be repeated"
        ))
        command_parser.add_argument("--mode", default="standard", choices=modes)
        command_parser.set_defaults(similar_tiles=similar_tiles_default)
        command_parser.add_argument("--similar-tiles", action="store_true", dest="similar_tiles")
        command_parser.add_argument("--no-similar-tiles", action="store_false", dest="similar_tiles")
        command_parser.add_argument("--tile-only", action="store_true")
        if include_hd_provider:
            command_parser.add_argument(
                "--generation-model",
                default="nano-banana",
                choices=("nano-banana",),
            )
        if include_remove_bg:
            command_parser.add_argument(
                "--remove-bg-method",
                default="standard",
                choices=["none", "standard", "advanced"],
            )
        if include_template:
            command_parser.add_argument("--template", default="", help="Optional map preset")
        command_parser.set_defaults(
            project_id=None,
            thread_id=None,
        )

    game_design_run = subparsers.add_parser(
        "game-design-run",
        help="Run the Game Designer planning agent and save its Markdown documents",
    )
    game_design_run.add_argument("--prompt", required=True, help="Game design question or planning brief")
    game_design_run.add_argument("--project-title", default="Game Design", help="Title used when creating a new project")
    game_design_run.add_argument("--project-id", default="", help="Existing project id; omit to create one")
    game_design_run.add_argument("--thread-id", default="", help="Existing Game Designer thread id; omit to create one")
    game_design_run.add_argument("--locale", default="zh-CN", choices=["zh-CN", "en"])
    add_shared_path_args(game_design_run)

    game_design_poll = subparsers.add_parser(
        "game-design-poll",
        help="Recover an existing Game Designer job and save its Markdown documents",
    )
    game_design_poll.add_argument("--project-id", required=True)
    game_design_poll.add_argument("--thread-id", required=True)
    game_design_poll.add_argument("--api-job-id", required=True)
    add_shared_path_args(game_design_poll)

    map_preset_search = subparsers.add_parser("map-reference-search", aliases=["map-preset-search"], help="Browse or search reusable pixel and HD map references")
    add_map_preset_filter_args(map_preset_search)
    map_preset_search.add_argument(
        "--categories",
        action="store_true",
        help="List available types, themes, layouts, and counts; optionally narrow with --type",
    )

    map_preset_download = subparsers.add_parser("map-reference-download", aliases=["map-preset-download"], help="Download map references by preset id or structured filters")
    map_preset_download.add_argument(
        "--output-dir",
        "--output_dir",
        dest="output_dir",
        default=argparse.SUPPRESS,
        help="Directory that will receive the selected references",
    )
    add_map_preset_filter_args(map_preset_download)
    map_preset_download.add_argument("--preset-id", action="append", default=[], help="Preset id to download; can be repeated")

    sfx_library_search = subparsers.add_parser(
        "sfx-library-search",
        help="Search ready-made sound effects: bundled synthesized sounds and the model-generated library",
    )
    sfx_library_search.add_argument("--query", default="", help="Search names, ids, and tags; all words must match")
    sfx_library_search.add_argument("--category", default="", help="Exact category from a previous result")
    sfx_library_search.add_argument("--kind", choices=["all", "synth", "model"], default="all")
    sfx_library_search.add_argument("--limit", type=int, default=20)
    sfx_library_search.add_argument("--offset", type=int, default=0)

    sfx_library_download = subparsers.add_parser(
        "sfx-library-download",
        help="Render synthesized sounds locally or download model-generated library sounds",
    )
    sfx_library_download.add_argument(
        "--output-dir",
        "--output_dir",
        dest="output_dir",
        default=argparse.SUPPRESS,
        help="Directory that will receive the sound files",
    )
    sfx_library_download.add_argument("--id", action="append", required=True, help="Sound id from sfx-library-search; can be repeated")
    sfx_library_download.add_argument(
        "--allow-charge",
        action="store_true",
        help="Allow spending credits on model-generated sounds after today's free downloads are used up",
    )
    sfx_library_download.add_argument("--operation-id", default="", help="Reuse the id printed by an earlier attempt so a retry is not counted again")

    texture_reference_search = subparsers.add_parser(
        "texture-reference-search",
        help="Search the public library of standard 64x64 texture references",
    )
    texture_reference_search.add_argument("--query", default="", help="Search texture names, categories, colors, and tags")
    texture_reference_search.add_argument("--category", default="", help="Exact category from --categories")
    texture_reference_search.add_argument("--limit", type=int, default=20)
    texture_reference_search.add_argument("--categories", action="store_true", help="List available 64x64 texture categories")

    texture_reference_download = subparsers.add_parser(
        "texture-reference-download",
        help="Download standard 64x64 texture references",
    )
    texture_reference_download.add_argument(
        "--output-dir",
        "--output_dir",
        dest="output_dir",
        default=argparse.SUPPRESS,
        help="Directory that will receive the selected 64x64 textures",
    )
    texture_reference_download.add_argument("--reference-id", action="append", default=[], help="Reference id to download; can be repeated")
    texture_reference_download.add_argument("--query", default="", help="Search texture names, categories, colors, and tags")
    texture_reference_download.add_argument("--category", default="", help="Exact category from texture-reference-search --categories")
    texture_reference_download.add_argument("--limit", type=int, default=20)

    nano_banana_run = subparsers.add_parser(
        "nano-banana-run",
        help="Compatibility alias for general-image-run --generation-model nano-banana",
    )
    add_shared_path_args(nano_banana_run)
    nano_banana_run.add_argument("--prompt", required=True, help="Describe the requested image or asset sheet")
    nano_banana_run.add_argument(
        "--reference-image",
        action="append",
        default=[],
        help="Optional visual reference; repeat up to 8 times",
    )
    nano_banana_run.add_argument(
        "--resolution",
        default="1K",
        choices=["1K", "2K", "4K"],
        help="Canvas tier; recommended shared default is 1K",
    )
    nano_banana_run.add_argument(
        "--aspect-ratio",
        default="1:1",
        choices=["1:1", "3:4", "4:3", "2:3", "3:2", "4:5", "5:4", "9:16", "16:9", "1:4", "4:1", "1:8", "8:1"],
        help="Canvas ratio; recommended shared default is 1:1",
    )
    nano_banana_poll = subparsers.add_parser(
        "nano-banana-poll",
        help="Recover one general image job and download its final outputs",
    )
    add_shared_path_args(nano_banana_poll)
    nano_banana_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    image_2_run = subparsers.add_parser(
        "image-2-run",
        help="Compatibility alias for general-image-run --generation-model image-2",
    )
    add_shared_path_args(image_2_run)
    image_2_run.add_argument("--prompt", required=True, help="Describe the requested image or asset sheet")
    image_2_run.add_argument(
        "--reference-image",
        action="append",
        default=[],
        help="Optional visual reference; repeat up to 8 times",
    )
    image_2_run.add_argument(
        "--resolution",
        default="1K",
        choices=["1K", "2K"],
        help="Canvas tier; recommended shared default is 1K",
    )
    image_2_run.add_argument(
        "--aspect-ratio",
        default="1:1",
        choices=["1:1", "3:4", "4:3", "9:16", "16:9"],
        help="Canvas ratio; recommended shared default is 1:1",
    )
    image_2_run.add_argument(
        "--quality",
        default="standard",
        choices=IMAGE2_QUALITY_CHOICES,
        help=(
            "Output quality; default to Standard for inexpensive prompt testing, then "
            "rerun with Detailed after the prompt is approved"
        ),
    )
    image_2_5_run = subparsers.add_parser("image-2.5-run", help="Compatibility alias for general-image-run --generation-model image-2.5")
    for action in image_2_run._actions[1:]:
        cloned_action = copy.copy(action)
        if cloned_action.dest == "quality":
            cloned_action.help = "Image quality: standard (default), detailed, ultimate"
        image_2_5_run._add_action(cloned_action)
    image_2_5_run.set_defaults(quality="standard")
    image_2_5_run.add_argument("--remove-bg-method", choices=["none", "standard"], default="none",
                             help="Optional free Image2.5 background removal; failure keeps the original background")

    general_image_run = subparsers.add_parser(
        "general-image-run",
        help="General generation in HD or pixel style with prompt and references",
        description="General generation (通用生成); no asset template is imposed. Help shows options for the selected --generation-model (default image-2.5); select another model before --help to see its options.",
        epilog=("Replaces image-2.5-run, image-2-run, and nano-banana-run; these remain compatible aliases "
                "for --generation-model image-2.5, image-2, and nano-banana respectively. "
                "Recover an interrupted job with general-image-poll --job-id <id>; never resubmit it."),
        allow_abbrev=False,
    )
    general_image_run.add_argument("--generation-model", default="image-2.5",
                                   choices=["nano-banana", "image-2", "image-2.5", "image-2.6"],
                                   help="Image generation model; default Image2.5")
    for action in nano_banana_run._actions[1:]:
        cloned_action = copy.copy(action)
        if action.dest in {"resolution", "aspect_ratio"}:
            supported = next(item.choices for item in image_2_run._actions if item.dest == action.dest)
            cloned_action.help = f"{action.help}; Image2/Image2.5: {', '.join(supported)}"
        general_image_run._add_action(cloned_action)
    for action in image_2_5_run._actions:
        if action.dest in {"quality", "remove_bg_method"}:
            cloned_action = copy.copy(action)
            cloned_action.help = ("Image2/Image2.5 only; Standard/Detailed/Ultimate" if action.dest == "quality"
                                  else "Image2.5 only; free native background removal, default none")
            general_image_run._add_action(cloned_action)

    general_image_run.add_argument("--output-format", choices=["png", "gif"], default="png", help="Image2.6 output format")
    general_image_run.add_argument("--gif-size", default="256x256", help="GIF frame size as WIDTHxHEIGHT, edges 256–512 in multiples of 16")
    general_image_run.add_argument("--frame-count", type=_bounded_integer(2, 16), default=16, help="GIF frame count, up to 16; minimum is ceil(655360 / (width * height))")

    general_image_poll = subparsers.add_parser(
        "general-image-poll",
        aliases=["image-2-poll", "image-2.5-poll"],
        help="Recover general generation; image-2-poll and image-2.5-poll remain compatible",
    )
    add_shared_path_args(general_image_poll)
    general_image_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    analysis_run = subparsers.add_parser("image-analysis-run", help="Analyze one reference image and return text or JSON")
    analysis_run.add_argument("--reference-image", required=True, help="Local JPEG, PNG, or WebP")
    analysis_run.add_argument("--prompt", required=True, help="What to analyze")
    analysis_run.add_argument("--output-format", default="", help="JSON field list or natural-language format")
    analysis_run.add_argument("--quality", choices=["standard", "medium", "advanced"], default="medium")
    analysis_run.add_argument("--idempotency-key", default="", help="Reuse a submission key when retrying")
    analysis_poll = subparsers.add_parser("image-analysis-poll", help="Recover a completed image analysis")
    analysis_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    for command in ("image-expander-run", "image-expander-prompt"):
        expansion = subparsers.add_parser(command, help="Expand a neighboring map tile" if command.endswith("run") else "Rewrite an editable map expansion prompt")
        add_shared_path_args(expansion)
        expansion.add_argument("--project-id", default="", help="Reuse a project; omitted creates a project and default chat")
        expansion.add_argument("--thread-id", default="", help="Reuse a chat in the selected project")
        expansion.add_argument("--mode", default="hd", choices=["pixel", "hd"])
        expansion.add_argument("--view-preset", default="top-down-60", choices=list(IMAGE_EXPANDER_BASIC_PROMPTS))
        expansion.add_argument("--source-image", required=command.endswith("prompt"), default="", help="Original map image; generation uses it only for a target next to the center")
        if command.endswith("prompt"):
            expansion.add_argument("--prompt", required=True)
            expansion.add_argument("--direction", default="center", choices=IMAGE_EXPANDER_DIRECTIONS)
            continue
        expansion.add_argument("--client-operation-id", default="")
        expansion.add_argument("--target-coord", nargs=2, type=_bounded_integer(-16, 16), required=True, metavar=("ROW", "COL"))
        for side in ("top", "left", "right", "bottom"):
            expansion.add_argument(f"--neighbor-{side}", default="", help=f"Existing tile directly {side} of the target")
        expansion.add_argument("--basic-prompt", default=IMAGE_EXPANDER_BASIC_PROMPTS["top-down-60"])
        expansion.add_argument("--custom-prompt", default="")
        expansion.add_argument("--resolution", default="1K", choices=["1K", "2K"])
        expansion.add_argument("--aspect-ratio", default="auto", choices=["auto", "16:9", "9:16", "4:3", "3:4", "1:1"])
        expansion.add_argument("--generation-provider", default="nanobanana", choices=["nanobanana", "image2"])
        expansion.add_argument("--image2-quality", default="medium", choices=["low", "medium", "high"], help="GPT Image2: low=Standard, medium=Detailed, high=Ultimate")
        expansion.add_argument("--overlap-percent", type=_bounded_integer(10, 50), default=20)
        expansion.add_argument("--feather-percent", type=_bounded_integer(0, 49), default=10)

    expansion_export = subparsers.add_parser("image-expander-export", help="Export selected final map tiles as a PNG, split archive, or Godot scene")
    add_shared_path_args(expansion_export)
    expansion_export.add_argument("--project-id", required=True)
    expansion_export.add_argument("--tiles-json", required=True, help="JSON list of coord, asset_id and optional per-tile display_feather facts")
    expansion_export.add_argument("--mode", default="hd", choices=["pixel", "hd"])
    expansion_export.add_argument("--resolution", default="1K", choices=["1K", "2K"])
    expansion_export.add_argument("--aspect-ratio", required=True, choices=["16:9", "9:16", "4:3", "3:4", "1:1"], help="Resolved ratio of the map tiles")
    expansion_export.add_argument("--generation-provider", default="nanobanana", choices=["nanobanana", "image2"])
    expansion_export.add_argument("--overlap-percent", type=_bounded_integer(10, 50), default=20)
    expansion_export.add_argument("--export-kind", default="assembled", choices=["assembled", "split", "godot"])

    image_edit_run = subparsers.add_parser("image-edit-run", help="Edit one or more game-art images")
    add_shared_path_args(image_edit_run)
    image_edit_run.add_argument("--reference-image", action="append", required=True, help="Input image; repeat up to 8 times")
    image_edit_run.add_argument("--prompt", required=True, help="Describe the requested edit")
    image_edit_run.add_argument("--mode", default="pixel", choices=["pixel", "hd"])
    image_edit_pixel_options = image_edit_run.add_mutually_exclusive_group()
    image_edit_pixel_options.add_argument("--strict", action="store_true", help="Preserve exact pixel structure")
    image_edit_pixel_options.add_argument(
        "--regional-pixelation",
        action="store_true",
        help="Pixelate separately detected asset regions in multi-asset images",
    )
    image_edit_run.add_argument("--multi-pixelation", action="store_true", help="Return three pixelation results at no extra charge")
    image_edit_run.add_argument("--no-multi-pixelation", action="store_true", help="Disable the regional pixelation default for multiple results")
    image_edit_run.add_argument(
        "--generation-model",
        default="nano-banana",
        choices=[*GENERATION_MODEL_CHOICES, "image-2.5", "image-2.6"],
        help="Generation model (pixel default: Nano Banana; HD default: Image2.5)",
        action=ImageEditOptionAction,
    )
    image_edit_run.add_argument(
        "--resolution",
        default="1K",
        choices=["1K", "2K"],
        help="Output resolution (pixel default: 1K; HD default: 2K)",
        action=ImageEditOptionAction,
    )
    image_edit_run.add_argument(
        "--quality",
        default="standard",
        choices=IMAGE2_QUALITY_CHOICES,
        help="Image2 quality: Standard, Detailed, or Ultimate",
    )
    image_edit_run.add_argument(
        "--aspect-ratio",
        default="auto",
        choices=["auto", "1:1", "3:4", "4:3", "9:16", "16:9"],
        help="Generation canvas aspect ratio (default: auto, selected from the source)",
    )
    image_edit_run.add_argument("--remove-bg-method", default="standard", choices=["none", "standard", "advanced"])

    asset_clone_run = subparsers.add_parser("asset-clone-run", help="Clone a sheet of consistent game-art assets")
    add_shared_path_args(asset_clone_run)
    asset_clone_run.add_argument("--reference-image", action="append", required=True, help="Input image; repeat up to 36 times")
    asset_clone_run.add_argument("--prompt", default="参考图 1 的布局，生成1 个不同外观的美术资产，保持美术风格一致。", help="Use this text verbatim; when omitted, the built-in prompt uses --clone-count", action=ImageEditOptionAction)
    asset_clone_run.add_argument("--skip-prompt-optimization", action="store_true", default=True, help="Use the prompt without AI optimization (default); use asset-clone-prompt to polish explicitly")
    asset_clone_run.add_argument("--clone-count", type=int, default=1, choices=[1, 4, 9, 16, 25, 36], help="Square reference-grid cell count; match input image count where possible. For one composite image, keep 1 and describe its actual object count in --prompt")
    asset_clone_run.add_argument("--mode", default="pixel", choices=["pixel", "hd"])
    asset_clone_run.add_argument("--generation-model", default="image-2.5", choices=["nano-banana", "image-2.5", "image-2.6"], action=ImageEditOptionAction)
    asset_clone_run.add_argument("--quality", default="detailed", choices=IMAGE2_QUALITY_CHOICES)
    asset_clone_run.add_argument("--resolution", default="1K", choices=["1K", "2K"], action=ImageEditOptionAction)
    asset_clone_run.add_argument("--remove-bg-method", default="standard", choices=["none", "standard"], action=ImageEditOptionAction)
    asset_clone_run.add_argument("--cell-width", type=int, help="Target cell width when reference sizes differ")
    asset_clone_run.add_argument("--cell-height", type=int, help="Target cell height when reference sizes differ")
    asset_clone_run.add_argument("--fit-mode", default="pad", choices=["pad", "crop"], help="Center pad or crop; never scale")
    asset_clone_prompt = subparsers.add_parser("asset-clone-prompt", help="Polish an asset clone prompt without generating images")
    add_shared_path_args(asset_clone_prompt)
    asset_clone_prompt.add_argument("--prompt", default="参考图 1 的布局，生成1 个不同外观的美术资产，保持美术风格一致。", action=ImageEditOptionAction)
    asset_clone_prompt.add_argument("--clone-count", type=int, default=1, choices=[1, 4, 9, 16, 25, 36], help="Clone count to preserve in the polished prompt")

    animation_edit_run = subparsers.add_parser("animation-edit-run", help="Edit an animated GIF or WebP")
    add_shared_path_args(animation_edit_run)
    animation_edit_run.add_argument("--animation-file", required=True, help="Animated GIF or WebP input")
    animation_edit_run.add_argument("--reference-image", action="append", default=[], help="Optional visual reference; repeat up to 8 times")
    animation_edit_run.add_argument("--prompt", required=True, help="Describe the requested animation edit")
    animation_edit_run.add_argument("--mode", default="pixel", choices=["pixel", "hd"])
    animation_edit_run.add_argument("--remove-bg-method", default="advanced", choices=["none", "standard", "advanced"])

    one_click_prompts = subparsers.add_parser(
        "one-click-upgrade-prompts",
        help="Design a concise prompt list for consistent asset upgrades",
    )
    one_click_prompts.add_argument("--reference-image", required=True)
    one_click_prompts.add_argument("--prompt", default="", help="Optional overall upgrade direction")
    one_click_prompts.add_argument("--count", type=int, default=1, choices=range(1, 9))
    one_click_prompts.add_argument("--language", default="zh", choices=["zh", "en"])

    one_click_run = subparsers.add_parser(
        "one-click-upgrade-run",
        help="Create one to eight consistent upgrades or variants of an asset",
    )
    add_shared_path_args(one_click_run)
    one_click_run.add_argument("--reference-image", required=True)
    one_click_run.add_argument(
        "--variant-prompt",
        action="append",
        required=True,
        help="One concise prompt per output; repeat from one to eight times",
    )
    one_click_run.add_argument("--mode", default="pixel", choices=["pixel", "hd"])
    one_click_run.add_argument(
        "--generation-model",
        default="nano-banana",
        choices=GENERATION_MODEL_CHOICES,
        help="Defaults to Nano Banana in pixel mode and Image2 in HD mode",
        action=ImageEditOptionAction,
    )
    one_click_run.add_argument(
        "--quality",
        default="standard",
        choices=IMAGE2_QUALITY_CHOICES,
        help="Image2 quality: Standard, Detailed, or Ultimate",
    )
    one_click_run.add_argument("--resolution", default="1K", choices=["1K", "2K"], action=ImageEditOptionAction)
    one_click_run.add_argument("--remove-bg-method", default="none", choices=["none", "standard", "advanced"])

    isometric_texture_run = subparsers.add_parser("isometric-texture-run", help="Create a seamless isometric texture")
    add_shared_path_args(isometric_texture_run)
    isometric_texture_run.add_argument("--prompt", default="")
    isometric_texture_run.add_argument("--preset", default="")
    isometric_texture_run.add_argument("--texture-name", action="append", default=[])
    isometric_texture_run.add_argument("--reference-image", action="append", default=[])
    isometric_texture_run.add_argument("--self-loop", action="store_true", default=True)
    isometric_texture_run.add_argument("--no-self-loop", action="store_false", dest="self_loop")

    isometric_tileset_run = subparsers.add_parser("isometric-tileset-run", help="Create an isometric terrain tileset")
    add_shared_path_args(isometric_tileset_run)
    isometric_tileset_run.add_argument("--prompt", default="")
    isometric_tileset_run.add_argument("--terrain-mode", default="dual", choices=["dual", "single"])
    isometric_tileset_run.add_argument("--single-terrain-region", default="", choices=["", "foreground", "background"])
    isometric_tileset_run.add_argument("--show-base-color", action="store_true")
    isometric_tileset_run.add_argument("--remove-bg-method", default="standard", choices=["none", "standard", "advanced"])
    isometric_tileset_run.add_argument("--foreground-color", default="")
    isometric_tileset_run.add_argument("--background-color", default="")
    isometric_tileset_run.add_argument("--terrain-color", default="")
    isometric_tileset_run.add_argument("--foreground-texture", default="")
    isometric_tileset_run.add_argument("--background-texture", default="")

    side_map_run = subparsers.add_parser("side-scrolling-map-run", help="Create a layered pixel side-scrolling map")
    add_shared_path_args(side_map_run)
    side_map_run.add_argument("--midground", required=True)
    side_map_run.add_argument("--background", required=True)
    side_map_run.add_argument("--foreground", required=True)
    side_map_run.add_argument("--remove-bg-method", default="standard", choices=["standard", "advanced"])
    side_map_run.add_argument("--loop-midground", action="store_true", help="Make the midground loop horizontally")
    side_map_run.add_argument("--loop-background", action="store_true", help="Make the background loop horizontally")
    side_map_run.add_argument("--loop-foreground", action="store_true", help="Make the foreground loop horizontally")

    hd_side_map_run = subparsers.add_parser("hd-side-scrolling-map-run", help="Create a layered HD side-scrolling map")
    add_shared_path_args(hd_side_map_run)
    hd_side_map_run.add_argument("--midground", required=True)
    hd_side_map_run.add_argument("--background", required=True)
    hd_side_map_run.add_argument("--foreground", required=True)
    hd_side_map_run.add_argument(
        "--art-style",
        default="2d_hd",
        choices=["2d_hd", "2d_cartoon", "2d_ink", "clay", "low_poly_3d", "steampunk", "anime_hd"],
    )
    hd_side_map_run.add_argument("--custom-art-style", default="")
    hd_side_map_run.add_argument("--loop-midground", action="store_true", help="Make the midground loop horizontally")
    hd_side_map_run.add_argument("--loop-background", action="store_true", help="Make the background loop horizontally")
    hd_side_map_run.add_argument("--loop-foreground", action="store_true", help="Make the foreground loop horizontally")

    subparsers.add_parser("pixel-gen-template-info", help="List pixel-art presets")

    pixel_submit = subparsers.add_parser("pixel-gen-submit", help="Submit a pixel-gen job")
    add_shared_path_args(pixel_submit)
    pixel_submit.add_argument("--template-name", required=True)
    pixel_submit.add_argument("--requirement", required=True)
    pixel_submit.set_defaults(template_config="{}")
    pixel_submit.add_argument("--job-name", default="")
    pixel_submit.add_argument("--resolution", default="", help=argparse.SUPPRESS)
    pixel_submit.add_argument("--aspect-ratio", default="1:1")
    pixel_submit.add_argument("--direction", default="", help="Preset direction exposed by the selected web preset")
    pixel_submit.add_argument("--remove-bg-method", default="advanced", choices=["none", "standard", "advanced"])
    pixel_submit.add_argument("--reference-file", default="", help="Optional user reference image sent as reference_file")
    pixel_submit.add_argument("--reference-files", action="append", default=[], help="Optional user reference image; can be repeated")

    pixel_run = subparsers.add_parser("pixel-gen-run", help="Create pixel art from a preset")
    for action in pixel_submit._actions[1:]:
        if action.dest not in {"help", "job_name"}:
            pixel_run._add_action(action)
    pixel_run.set_defaults(job_name="", template_config="{}")
    add_shared_runtime_args(pixel_run)

    pixel_asset_pack_run = subparsers.add_parser(
        "pixel-asset-pack-run", help="Generate a top-down or isometric pixel asset pack",
    )
    add_shared_path_args(pixel_asset_pack_run)
    add_shared_runtime_args(pixel_asset_pack_run)
    pixel_asset_pack_run.add_argument("--requirement", required=True)
    pixel_asset_pack_run.add_argument("--viewpoint", default="top-down", choices=["top-down", "isometric"])
    pixel_asset_pack_run.add_argument("--resolution", default="1K", choices=["1K", "2K"])
    pixel_asset_pack_run.add_argument("--remove-bg-method", default="none", choices=["none", "standard"])
    pixel_asset_pack_run.add_argument("--reference-file", default="")
    pixel_asset_pack_run.add_argument("--reference-files", action="append", default=[])
    pixel_asset_pack_run.set_defaults(
        template_name="pixel_asset_pack", job_name="", template_config="{}", aspect_ratio="1:1", direction="",
    )

    subparsers.add_parser(
        "large-pixel-template-info",
        help="List large-pixel presets for scenes, illustrations, and other large assets",
    )

    large_pixel_run = subparsers.add_parser(
        "large-pixel-gen-run",
        help="Create a large pixel-art asset from a large-pixel preset",
    )
    add_shared_path_args(large_pixel_run)
    large_pixel_run.add_argument("--template-name", required=True, help="Preset from large-pixel-template-info")
    large_pixel_run.add_argument(
        "--prompt",
        "--requirement",
        dest="requirement",
        required=True,
        help="Describe the requested pixel-art asset",
    )
    large_pixel_run.add_argument(
        "--reference-image",
        action="append",
        default=[],
        help="Optional style or content reference; can be repeated",
    )
    large_pixel_run.add_argument(
        "--remove-bg-method",
        default="none",
        choices=["none", "standard"],
        help="Keep the composed background or remove a simple background",
    )

    pixel_universal_run = subparsers.add_parser(
        "pixel-universal-gen-run",
        help="Create a general-purpose 4:3 pixel scene, illustration, character, or design",
    )
    add_shared_path_args(pixel_universal_run)
    pixel_universal_run.add_argument(
        "--prompt",
        "--requirement",
        dest="requirement",
        required=True,
        help="Describe the requested pixel-art result",
    )
    pixel_universal_run.add_argument(
        "--aspect-ratio",
        default="4:3",
        choices=["4:3", "3:4", "2:1", "1:2", "2:3", "3:2"],
    )
    pixel_universal_run.add_argument(
        "--view",
        default="standard",
        choices=["standard", "top-down"],
        help="Use a normal composition or a top-down game view",
    )
    pixel_universal_run.add_argument(
        "--reference-image",
        action="append",
        default=[],
        help="Optional style or content reference; can be repeated",
    )
    pixel_universal_run.add_argument(
        "--remove-bg-method",
        default="none",
        choices=["none", "standard", "advanced"],
        help="Keep the composed background or remove a simple background",
    )

    custom_size_pixel_run = subparsers.add_parser(
        "custom-size-pixel-gen-run",
        help="Generate pixel art at a user-specified width and height",
    )
    add_shared_path_args(custom_size_pixel_run)
    custom_size_pixel_run.add_argument(
        "--prompt",
        required=True,
        help="Describe one pixel-art result and any simplification constraints",
    )
    custom_size_pixel_run.add_argument(
        "--width",
        required=True,
        type=int,
        help="Requested final width in pixels",
    )
    custom_size_pixel_run.add_argument(
        "--height",
        required=True,
        type=int,
        help="Requested final height in pixels",
    )
    custom_size_pixel_run.add_argument(
        "--reference-image",
        action="append",
        default=[],
        help="Optional content reference; repeat up to 8 times",
    )
    custom_size_pixel_run.add_argument(
        "--generation-model",
        default="nano-banana",
        choices=GENERATION_MODEL_CHOICES,
        help="Generation model; Nano Banana is recommended and used by default",
    )
    custom_size_pixel_run.add_argument(
        "--content-mode",
        default="portrait",
        choices=["portrait", "illustration", "asset_pack", "other"],
    )
    custom_size_pixel_run.add_argument(
        "--remove-bg-method",
        default="none",
        choices=["none", "standard", "advanced"],
    )
    custom_size_pixel_run.set_defaults(fill_canvas=True)
    custom_size_pixel_run.add_argument(
        "--fill-canvas",
        action="store_true",
        dest="fill_canvas",
        help="Ask the subject to occupy as much of the requested canvas as its shape allows",
    )
    custom_size_pixel_run.add_argument(
        "--no-fill-canvas",
        action="store_false",
        dest="fill_canvas",
        help="Do not ask the subject to fill the requested canvas",
    )
    custom_size_pixel_run.add_argument(
        "--strong-pixelation",
        action="store_true",
        help="With a reference, use stronger redraw preprocessing before pixel generation",
    )

    pixel_poll = subparsers.add_parser("pixel-gen-poll", help="Recover one pixel-gen job and download its final outputs")
    add_shared_path_args(pixel_poll)
    pixel_poll.add_argument("--api-job-id", required=True)

    pixel_history = subparsers.add_parser("pixel-gen-history", help="Query pixel-gen history")
    add_shared_path_args(pixel_history)
    pixel_history.add_argument("--limit", type=int, default=20)
    pixel_history.add_argument("--offset", type=int, default=0)
    pixel_history.add_argument("--status", default="")

    pixel_download = subparsers.add_parser("pixel-gen-download", help="Download pixel-gen output")
    add_shared_path_args(pixel_download)
    pixel_download.add_argument("--api-job-id", required=True)
    pixel_download.add_argument("--output-index", type=int, default=None)

    pixel_cancel = subparsers.add_parser("pixel-gen-cancel", help="Cancel one pixel-gen job")
    add_shared_path_args(pixel_cancel)
    pixel_cancel.add_argument("--api-job-id", required=True)

    subparsers.add_parser("hd-gen-template-info", help="List HD asset presets")

    hd_submit = subparsers.add_parser("hd-gen-submit", help="Submit an HD-gen job")
    add_shared_path_args(hd_submit)
    hd_submit.add_argument("--template-name", required=True)
    hd_submit.add_argument("--requirement", required=True)
    hd_submit.set_defaults(template_config="{}")
    hd_submit.add_argument("--job-name", default="")
    hd_submit.add_argument("--resolution", default="1K", choices=["1K", "2K"], help="Generation resolution (default: 1K)")
    hd_submit.add_argument("--aspect-ratio", default="1:1")
    hd_submit.add_argument(
        "--quality",
        dest="quality_mode",
        default="standard",
        choices=["standard", "detailed", "ultimate"],
        help="Output quality: Standard, Detailed, or Ultimate",
    )
    hd_submit.add_argument(
        "--generation-model",
        default="image-2.5",
        choices=UI_GENERATION_MODEL_CHOICES,
        help="Generation model (default: image-2.5)",
    )
    hd_submit.add_argument("--direction", default="", help="Preset direction exposed by the selected web preset")
    hd_submit.add_argument(
        "--hd-mode",
        default="v2",
        choices=["v2", "v1"],
        help="Generation mode: v2 (new, default) restyles the whole preset sheet; v1 is the classic grid fill",
    )
    hd_submit.add_argument(
        "--remove-bg-method",
        default="standard",
        choices=["none", "standard", "advanced"],
        help="Image2.5: none or standard (free); other models also support advanced",
    )
    hd_submit.add_argument("--reference-file", default="", help="Optional single user reference image")
    hd_submit.add_argument("--reference-files", action="append", default=[], help="Optional user reference image; can be repeated")
    hd_submit.set_defaults(project_id=None, thread_id=None)

    hd_run = subparsers.add_parser("hd-gen-run", help="Create an HD game asset from a preset")
    for action in hd_submit._actions[1:]:
        if action.dest not in {"help", "job_name"}:
            hd_run._add_action(action)
    hd_run.set_defaults(
        job_name="",
        template_config="{}",
        project_id=None,
        thread_id=None,
    )
    add_shared_runtime_args(hd_run)

    hd_poll = subparsers.add_parser("hd-gen-poll", help="Recover one HD-gen job and download its final outputs")
    add_shared_path_args(hd_poll)
    hd_poll.add_argument("--api-job-id", required=True)

    hd_history = subparsers.add_parser("hd-gen-history", help="Query HD-gen history")
    add_shared_path_args(hd_history)
    hd_history.add_argument("--limit", type=int, default=20)
    hd_history.add_argument("--offset", type=int, default=0)
    hd_history.add_argument("--status", default="")

    hd_download = subparsers.add_parser("hd-gen-download", help="Download HD-gen output")
    add_shared_path_args(hd_download)
    hd_download.add_argument("--api-job-id", required=True)
    hd_download.add_argument("--output-index", type=int, default=None)

    hd_cancel = subparsers.add_parser("hd-gen-cancel", help="Cancel one HD-gen job")
    add_shared_path_args(hd_cancel)
    hd_cancel.add_argument("--api-job-id", required=True)

    character_multi_view_submit = subparsers.add_parser(
        "character-multi-view-submit",
        aliases=["character-8-direction-submit", "character-eight-direction-submit"],
        help="Submit character_multi_view_generator",
    )
    add_shared_path_args(character_multi_view_submit)
    character_multi_view_submit.add_argument(
        "--reference-image",
        "--image-file",
        dest="reference_image",
        required=True,
        help="Existing character reference image",
    )
    character_multi_view_submit.add_argument("--mode", default="hd", choices=["pixel", "hd"])
    character_multi_view_submit.add_argument("--canvas-resolution", default="1K", choices=["1K", "2K"])
    character_multi_view_submit.add_argument(
        "--orientation",
        default="纵版",
        choices=["横版", "纵版"],
    )
    character_multi_view_submit.add_argument(
        "--direction-mode",
        default="mirror",
        choices=["mirror", "ninegrid"],
        help=argparse.SUPPRESS,
    )
    character_multi_view_submit.add_argument(
        "--aspect-ratio",
        default="",
        choices=["", "1:1", "3:4", "9:16"],
        help=argparse.SUPPRESS,
    )
    character_multi_view_submit.add_argument(
        "--remove-bg-method",
        default="standard",
        choices=["none", "standard", "advanced"],
        help=argparse.SUPPRESS,
    )
    character_multi_view_submit.add_argument("--extra-constraint", default="")
    character_multi_view_submit.add_argument(
        "--output-size",
        type=int,
        default=None,
        help=argparse.SUPPRESS,
    )
    character_multi_view_submit.set_defaults(project_id=None, thread_id=None)

    character_multi_view_run = subparsers.add_parser(
        "character-multi-view-run",
        aliases=["character-8-direction-run", "character-eight-direction-run"],
        help="Create an eight-direction character sheet",
    )
    for action in character_multi_view_submit._actions[1:]:
        if action.dest not in {"help"}:
            character_multi_view_run._add_action(action)
    character_multi_view_run.set_defaults(project_id=None, thread_id=None)
    add_shared_runtime_args(character_multi_view_run)

    character_multi_view_poll = subparsers.add_parser(
        "character-multi-view-poll",
        aliases=["character-8-direction-poll", "character-eight-direction-poll"],
        help="Recover one character_multi_view_generator job and download its final outputs",
    )
    add_shared_path_args(character_multi_view_poll)
    character_multi_view_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    remove_bg_submit = subparsers.add_parser("remove-background-submit", help="Submit a remove-background job")
    add_shared_path_args(remove_bg_submit)
    remove_bg_submit.add_argument("--image-file", required=True, help="Image or MP4 input; GIF, WebP and MP4 return lossless WebP (no audio)")
    remove_bg_submit.add_argument("--mode", default="hd", choices=["pixel", "hd"], help="Source artwork type")
    remove_bg_submit.add_argument(
        "--quality",
        default="advanced",
        action=RemoveBackgroundQualityAction,
        choices=["standard", "advanced"],
        help="Pixel: standard general (default), advanced complex (max 32 frames). HD: standard budget (2 credits/batch), advanced general (default, 5 credits/batch). Pixel animation frames must be at most 256x256; static images have no 256x256 restriction.",
    )
    remove_bg_submit.add_argument(
        "--source-background-color",
        default="#ffffff",
        help="Solid source background color used by Pixel advanced; defaults to white",
    )

    remove_bg_submit.add_argument("--remove-bg-batch-size", default="16", choices=["2", "4", "8", "16"], help="Frames per removal call; HD recommends 4; ignored for Pixel advanced")

    remove_bg_submit.add_argument("--preserve-translucency", action=argparse.BooleanOptionalAction, default=False, help="Keep soft alpha in Pixel removal; HD always keeps soft alpha; no extra credits")

    remove_bg_run = subparsers.add_parser("remove-background-run", help="Create a transparent-background asset")
    for action in remove_bg_submit._actions[1:]:
        if action.dest not in {"help"}:
            remove_bg_run._add_action(action)
    add_shared_runtime_args(remove_bg_run)

    pixelate_submit = subparsers.add_parser("pixelate-submit", help="Submit a pixelate job")
    add_shared_path_args(pixelate_submit)
    pixelate_submit.add_argument("--image-file", required=True)
    pixelate_submit.add_argument("--pixel-size", default="")

    pixelate_run = subparsers.add_parser("pixelate-run", help="Convert artwork into crisp pixel art")
    for action in pixelate_submit._actions[1:]:
        if action.dest not in {"help", "pixel_size"}:
            pixelate_run._add_action(action)
    pixelate_run.set_defaults(pixel_size="")
    add_shared_runtime_args(pixelate_run)

    normal_map_run = subparsers.add_parser("normal-map-run", help="Create an AI normal map for one static image (5 credits)")
    add_shared_path_args(normal_map_run)
    normal_map_run.add_argument("--image-file", required=True, help="Static image; use scripts/normal-map.py for frames")
    normal_map_run.add_argument("--style-mode", default="pixel", choices=["pixel", "hd"])
    normal_map_run.add_argument("--project-id", default="")
    normal_map_run.add_argument("--client-operation-id", default="")
    add_shared_runtime_args(normal_map_run)

    self_loop_submit = subparsers.add_parser("self-loop-submit", help="Submit a pixel_gen_self_loop job")
    add_shared_path_args(self_loop_submit)
    self_loop_submit.add_argument("--image-file", required=True)
    self_loop_submit.add_argument("--job-name", default="")
    self_loop_submit.add_argument("--resolution", default="1K")
    self_loop_submit.add_argument(
        "--variant",
        choices=["horizontal", "vertical", "four-way"],
        default="horizontal",
    )
    self_loop_submit.add_argument(
        "--mode",
        choices=["basic", "full", "texture"],
        default="",
        help=argparse.SUPPRESS,
    )
    self_loop_submit.add_argument(
        "--direction",
        choices=["horizontal", "vertical"],
        default="",
        help=argparse.SUPPRESS,
    )

    self_loop_run = subparsers.add_parser("self-loop-run", help="Create a seamless loop from an image")
    for action in self_loop_submit._actions[1:]:
        if action.dest not in {"help", "requirement", "job_name"}:
            self_loop_run._add_action(action)
    self_loop_run.set_defaults(job_name="")
    add_shared_runtime_args(self_loop_run)

    def add_sound_args(command_parser: argparse.ArgumentParser) -> None:
        command_parser.add_argument("--prompt", required=True, help="Sound effect requirement")
        command_parser.add_argument("--duration", type=float, default=2, help="0.5 or integer seconds from 1 to 10")
        command_parser.add_argument("--loop", action="store_true", help="Request a loopable sound")
        sound_kind = command_parser.add_mutually_exclusive_group()
        sound_kind.add_argument("--sound-pack", action="store_true", help="Generate a pack of different sounds")
        sound_kind.add_argument("--variants", action="store_true", help="Generate variants of the same sound")
        command_parser.add_argument("--count", type=int, default=4, help="Number of pack items or variants")
        command_parser.add_argument("--language", default="en", help="Name language; prompt generation stays English")
        command_parser.add_argument("--temperature", type=float, default=0.3)
        command_parser.set_defaults(normalize=True)
        command_parser.add_argument("--normalize", action="store_true", dest="normalize")
        command_parser.add_argument("--no-normalize", action="store_false", dest="normalize")

    sound_submit = subparsers.add_parser("sound-submit", aliases=["sfx-submit", "sound-effect-submit"], help="Submit a sound-effect job")
    add_shared_path_args(sound_submit)
    add_sound_args(sound_submit)

    sound_run = subparsers.add_parser("sound-run", aliases=["sfx-run", "sound-effect-run"], help="Submit and wait for sound effects")
    add_shared_path_args(sound_run)
    add_sound_args(sound_run)
    add_shared_runtime_args(sound_run)

    sound_poll = subparsers.add_parser("sound-poll", aliases=["sfx-poll", "sound-effect-poll"], help="Recover one sound-effect job and download its final outputs")
    add_shared_path_args(sound_poll)
    sound_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    texture_submit = subparsers.add_parser("texture-gen-submit", help="Submit a texture_gen job")
    add_shared_path_args(texture_submit)
    texture_submit.add_argument("--prompt", required=True, help="Describe the required 64x64 seamless texture")
    texture_submit.add_argument("--self-loop", action="store_true", default=True)
    texture_submit.add_argument("--no-self-loop", action="store_false", dest="self_loop")
    texture_submit.set_defaults(project_id=None, thread_id=None)

    texture_run = subparsers.add_parser("texture-gen-run", help="Create a seamless texture")
    for action in texture_submit._actions[1:]:
        if action.dest not in {"help"}:
            texture_run._add_action(action)
    texture_run.set_defaults(project_id=None, thread_id=None)
    add_shared_runtime_args(texture_run)

    texture_poll = subparsers.add_parser("texture-gen-poll", help="Recover one texture job and download its final outputs")
    add_shared_path_args(texture_poll)
    texture_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    tileset_submit = subparsers.add_parser("tileset-gen-submit", help="Submit a tileset_gen job")
    add_shared_path_args(tileset_submit)
    tileset_submit.add_argument("--tileset-template", default="dual_grid_15", choices=["dual_grid_15", "tile-15", "dual_grid_pro"])
    tileset_submit.add_argument("--prompt", default="", help="Optional transition or style instruction")
    tileset_submit.add_argument(
        "--terrain-mode",
        required=True,
        choices=["foreground", "background", "dual"],
        help="Generate only the foreground, only the background, or both terrains",
    )
    tileset_submit.add_argument("--foreground-texture", default="", help="Exact 64x64 foreground texture")
    tileset_submit.add_argument("--background-texture", default="", help="Exact 64x64 background texture")
    tileset_submit.add_argument(
        "--remove-bg-method",
        default="standard",
        choices=["none", "standard", "advanced"],
        help="Used only when exactly one texture is supplied; default: standard",
    )
    tileset_submit.set_defaults(project_id=None, thread_id=None)

    tileset_run = subparsers.add_parser("tileset-gen-run", help="Create a terrain tileset")
    for action in tileset_submit._actions[1:]:
        if action.dest not in {"help"}:
            tileset_run._add_action(action)
    tileset_run.set_defaults(project_id=None, thread_id=None)
    add_shared_runtime_args(tileset_run)

    tileset_poll = subparsers.add_parser("tileset-gen-poll", help="Recover one tileset job and download its final outputs")
    add_shared_path_args(tileset_poll)
    tileset_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    split_quote = subparsers.add_parser("smart-ui-split-quote", help="Estimate the Smart UI Split credit reservation")
    split_run = subparsers.add_parser("smart-ui-split-run", help="Smart UI Split: turn one UI image into editable layers")
    for command in (split_quote, split_run):
        command.add_argument("--generation-model", choices=SMART_UI_SPLIT_MODELS, default="default")
        command.add_argument("--quality", choices=IMAGE2_QUALITY_CHOICES, default="detailed",
                             help="Standard, Detailed, or Ultimate; Nano Banana uses a fixed quality")
        command.add_argument("--resolution", choices=["1K", "2K"], default="1K")
        command.add_argument("--call-count", type=int, choices=[4, 6, 8], default=6, help="Maximum image generation calls")
    add_shared_path_args(split_run)
    split_run.add_argument("--reference-image", required=True, help="One finished game UI image")
    split_run.add_argument("--confirm-credits", required=True, type=int, help="Credit reservation explicitly approved by the user")
    split_run.add_argument("--project-id", default="")
    split_run.add_argument("--thread-id", default="")
    split_poll = subparsers.add_parser("smart-ui-split-poll", help="Recover a Smart UI Split job and download its final ZIP")
    add_shared_path_args(split_poll)
    split_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    ui_submit = subparsers.add_parser("ui-gen-submit", aliases=["general-ui-gen-submit"], help="Submit a general_ui_gen job")
    add_shared_path_args(ui_submit)
    ui_submit.add_argument("--prompt", required=True, help="Game UI sheet, HUD, menu, button, or icon requirement")
    ui_submit.add_argument(
        "--reference-image",
        "--reference-file",
        dest="reference_image",
        action="append",
        default=[],
        help="Required in extract mode; optional style reference in generate mode; repeat up to 8 times",
    )
    ui_submit.add_argument("--resolution", default="2K", choices=["1K", "2K"])
    ui_submit.add_argument("--aspect-ratio", default="1:1", choices=["4:3", "3:4", "16:9", "9:16", "1:1"])
    ui_submit.add_argument(
        "--quality",
        default="standard",
        choices=["standard", "detailed", "ultimate"],
        action=_StoreExplicitArgument,
        help="Output quality: Standard, Detailed, or Ultimate",
    )
    ui_submit.add_argument(
        "--generation-model",
        default="image-2.5",
        choices=UI_GENERATION_MODEL_CHOICES,
    )
    ui_submit.add_argument(
        "--background-color",
        default="#cccccc",
        choices=["#000000", "#ffffff", "#cccccc", "#808080", "#333333"],
    )
    ui_submit.add_argument(
        "--remove-bg-method",
        default="standard",
        choices=["none", "standard", "advanced"],
        help="Background removal: none, standard, or advanced",
    )
    ui_submit.add_argument("--mode", dest="generation_mode", default="generate", choices=["generate", "extract"])
    ui_submit.set_defaults(remove_background=True, split_components=True)
    ui_submit.add_argument("--remove-background", action="store_true", dest="remove_background")
    ui_submit.add_argument("--no-remove-background", action="store_false", dest="remove_background")
    ui_submit.add_argument("--split-components", action="store_true", dest="split_components")
    ui_submit.add_argument("--no-split-components", action="store_false", dest="split_components")
    ui_submit.set_defaults(
        template="hd_retro_rpg",
        generation_provider="image2_5",
        quality_explicit=False,
        project_id=None,
        thread_id=None,
    )

    ui_run = subparsers.add_parser("ui-gen-run", aliases=["general-ui-gen-run"], help="Create or extract game UI assets")
    for action in ui_submit._actions[1:]:
        if action.dest not in {"help"}:
            ui_run._add_action(action)
    add_shared_runtime_args(ui_run)

    ui_poll = subparsers.add_parser("ui-gen-poll", aliases=["general-ui-gen-poll"], help="Recover one UI job and download its final outputs")
    add_shared_path_args(ui_poll)
    ui_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    isometric_submit = subparsers.add_parser(
        "isometric-gen-submit",
        aliases=["pixel-isometric-gen-submit"],
        help="Submit pixel_isometric_gen",
    )
    add_shared_path_args(isometric_submit)
    add_map_workflow_args(
        isometric_submit,
        modes=("standard", "edit", "tetraploid", "road", "wall"),
        include_remove_bg=True,
        similar_tiles_default=False,
    )

    isometric_run = subparsers.add_parser(
        "isometric-gen-run",
        aliases=["pixel-isometric-gen-run"],
        help="Create pixel isometric map tiles",
    )
    for action in isometric_submit._actions[1:]:
        if action.dest not in {"help"}:
            isometric_run._add_action(action)
    add_shared_runtime_args(isometric_run)

    isometric_poll = subparsers.add_parser(
        "isometric-gen-poll",
        aliases=["pixel-isometric-gen-poll"],
        help="Recover one pixel isometric job and download its final outputs",
    )
    add_shared_path_args(isometric_poll)
    isometric_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    hex_isometric_submit = subparsers.add_parser(
        "hex-isometric-gen-submit",
        aliases=["pixel-hex-isometric-gen-submit"],
        help="Submit pixel_hex_isometric_gen",
    )
    add_shared_path_args(hex_isometric_submit)
    add_map_workflow_args(
        hex_isometric_submit,
        modes=("standard", "edit", "tetraploid", "heptaploid"),
        include_remove_bg=True,
        similar_tiles_default=True,
    )

    hex_isometric_run = subparsers.add_parser(
        "hex-isometric-gen-run",
        aliases=["pixel-hex-isometric-gen-run"],
        help="Create pixel hex-isometric map tiles",
    )
    for action in hex_isometric_submit._actions[1:]:
        if action.dest not in {"help"}:
            hex_isometric_run._add_action(action)
    add_shared_runtime_args(hex_isometric_run)

    hex_isometric_poll = subparsers.add_parser(
        "hex-isometric-gen-poll",
        aliases=["pixel-hex-isometric-gen-poll"],
        help="Recover one pixel hex-isometric job and download its final outputs",
    )
    add_shared_path_args(hex_isometric_poll)
    hex_isometric_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    hd_isometric_submit = subparsers.add_parser("hd-isometric-gen-submit", help="Submit hd_isometric_gen")
    add_shared_path_args(hd_isometric_submit)
    add_map_workflow_args(
        hd_isometric_submit,
        modes=("standard", "tetraploid"),
        include_template=True,
        similar_tiles_default=True,
    )

    hd_isometric_run = subparsers.add_parser("hd-isometric-gen-run", help="Create HD isometric map tiles")
    for action in hd_isometric_submit._actions[1:]:
        if action.dest not in {"help"}:
            hd_isometric_run._add_action(action)
    add_shared_runtime_args(hd_isometric_run)

    hd_isometric_poll = subparsers.add_parser("hd-isometric-gen-poll", help="Recover one HD isometric job and download its final outputs")
    add_shared_path_args(hd_isometric_poll)
    hd_isometric_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    hd_hex_isometric_submit = subparsers.add_parser("hd-hex-isometric-gen-submit", help="Submit hd_hex_isometric_gen")
    add_shared_path_args(hd_hex_isometric_submit)
    add_map_workflow_args(
        hd_hex_isometric_submit,
        modes=("standard", "tetraploid"),
        include_template=True,
        include_hd_provider=True,
        similar_tiles_default=True,
    )

    hd_hex_isometric_run = subparsers.add_parser("hd-hex-isometric-gen-run", help="Create HD hex-isometric map tiles")
    for action in hd_hex_isometric_submit._actions[1:]:
        if action.dest not in {"help"}:
            hd_hex_isometric_run._add_action(action)
    add_shared_runtime_args(hd_hex_isometric_run)

    hd_hex_isometric_poll = subparsers.add_parser("hd-hex-isometric-gen-poll", help="Recover one HD hex-isometric job and download its final outputs")
    add_shared_path_args(hd_hex_isometric_poll)
    hd_hex_isometric_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    music_submit = subparsers.add_parser("music-submit", help="Submit a music_generator job")
    add_shared_path_args(music_submit)
    music_submit.add_argument("--prompt", default="", help="Music requirement text; optional when reference images are provided")
    music_submit.add_argument("--output-mode", default="pro", choices=["demo", "pro"])
    music_submit.add_argument("--reference-image", action="append", default=[], help="Optional reference image; can be repeated")

    music_run = subparsers.add_parser("music-run", help="Draft or render game music")
    for action in music_submit._actions[1:]:
        if action.dest not in {"help"}:
            music_run._add_action(action)
    add_shared_runtime_args(music_run)

    music_poll = subparsers.add_parser("music-poll", help="Recover one music job and download its final outputs")
    add_shared_path_args(music_poll)
    music_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    tts_run = subparsers.add_parser(
        "tts-run",
        help=(
            "Synthesize one spoken line from a voice description, or clone a voice from reference audio "
            "(1 credit per 10 characters, 2 credit minimum; English billed per word, up to 200 characters)"
        ),
    )
    add_shared_path_args(tts_run)
    tts_run.add_argument("--text", required=True, help=f"Line to speak; up to {MEOWA_TTS_MAX_TEXT_CHARACTERS} characters")
    tts_run.add_argument(
        "--voice",
        default=MEOWA_TTS_DEFAULT_VOICE_DESCRIPTION,
        help="Natural-language voice description, e.g. a hoarse, dignified elderly woman; ignored with --reference-audio",
    )
    tts_run.add_argument(
        "--reference-audio",
        action="append",
        default=[],
        dest="reference_audios",
        help=(
            "Clone the voice from this clip instead of describing it; repeat up to "
            f"{MEOWA_VOICE_CLONE_MAX_REFERENCE_FILES} times, clips are joined in order (1-300 s total)"
        ),
    )
    tts_run.add_argument(
        "--language",
        default=MEOWA_TTS_DEFAULT_LANGUAGE,
        choices=MEOWA_TTS_ALL_LANGUAGE_CHOICES,
        help=(
            f"Voice description mode accepts {', '.join(MEOWA_TTS_LANGUAGE_CHOICES)}; "
            f"--reference-audio mode accepts {', '.join(MEOWA_VOICE_CLONE_LANGUAGE_CHOICES)} "
            "(Chinese/English/Japanese/Spanish map to ZH/EN/JA/ES)"
        ),
    )
    tts_run.add_argument(
        "--emotion",
        default=MEOWA_VOICE_CLONE_DEFAULT_EMOTION,
        help=(
            "Optional clone-mode emotion prompt, e.g. happy or 开心; ignored without --reference-audio; "
            f"up to {MEOWA_VOICE_CLONE_MAX_EMOTION_CHARACTERS} characters"
        ),
    )
    tts_run.add_argument(
        "--emotion-intensity",
        type=float,
        default=MEOWA_VOICE_CLONE_DEFAULT_EMOTION_INTENSITY,
        help=(
            "Clone-mode emotion strength from "
            f"{MEOWA_VOICE_CLONE_EMOTION_INTENSITY_MIN:g} to {MEOWA_VOICE_CLONE_EMOTION_INTENSITY_MAX:g}; "
            f"default {MEOWA_VOICE_CLONE_DEFAULT_EMOTION_INTENSITY:g}"
        ),
    )
    tts_run.set_defaults(optimize_prompt=False)
    tts_run.add_argument(
        "--optimize-prompt",
        action="store_true",
        dest="optimize_prompt",
        help=(
            "Web 'AI polish' (free, voice description mode only): add natural punctuation to --text "
            "without changing its words, and expand a short --voice hint such as '女孩，可爱' into a full "
            "voice description before synthesis"
        ),
    )
    tts_run.add_argument("--no-optimize-prompt", action="store_false", dest="optimize_prompt", help=argparse.SUPPRESS)
    tts_run.add_argument("--project-id", default="", help="Existing project id; omit to create one")
    tts_run.add_argument("--thread-id", default="", help="Optional thread id inside --project-id")
    tts_run.add_argument("--project-title", default="Speech", help="Title for the auto-created project")
    add_shared_runtime_args(tts_run)

    tts_poll = subparsers.add_parser("tts-poll", help="Recover one speech job and download its final audio")
    add_shared_path_args(tts_poll)
    tts_poll.add_argument("--api-job-id", "--job-id", dest="api_job_id", required=True)

    pindou_run = subparsers.add_parser("pindou-run", help="Convert or generate a Pindou bead-art asset")
    add_shared_path_args(pindou_run)
    pindou_run.add_argument("--source-image", default="")
    pindou_run.add_argument("--reference-image", action="append", default=[])
    pindou_run.add_argument("--mode", default="hd", choices=["pixel", "hd"])
    pindou_run.add_argument("--prompt", default="")
    pindou_run.add_argument("--size-mode", default="52", choices=["source", "52", "78", "104", "custom"])
    pindou_run.add_argument("--custom-size", type=int, default=None)

    spine_run = subparsers.add_parser("spine-run", help="Generate a reskinned Spine character package")
    add_shared_path_args(spine_run)
    spine_run.add_argument("--prompt", required=True)
    spine_run.add_argument("--character-reference", default="")
    spine_run.add_argument(
        "--template-name",
        default=SPINE_AGENT_DEFAULT_TEMPLATE_NAME,
        choices=[
            "character_template_slim",
            "character_template_2head_celestial_librarian",
            "character_template_2head_moon_jellyfish_cartographer",
            "character_template_2head_clockwork_orchard_warden",
            "character_template_2head_desert_glassblower_alchemist",
            "character_template_2head_deep_sea_choir_conductor",
        ],
    )
    spine_run.add_argument("--project-id", default="", help="Existing project id; omit to create one")
    spine_run.add_argument("--thread-id", default="", help="Existing thread id; omit to create one")
    spine_run.add_argument("--source-message-id", default="", help=argparse.SUPPRESS)
    spine_run.add_argument("--client-operation-id", default="")
    spine_run.add_argument(
        "--generation-model",
        default="image-2.5",
        choices=["image-2", "image-2.5", "image-2.6", "nano-banana"],
        help="Two-head: GPT Image 2.5 (default) or 2. Nano Banana is available only for the four-head template",
    )
    spine_run.add_argument("--export-resolution", default="2K", choices=["1K", "2K", "4K"])
    spine_run.add_argument(
        "--export-version",
        default="4.2",
        choices=["4.2", "3.8.99", "3.8.75"],
    )
    spine_run.add_argument("--quality", default="detailed", choices=IMAGE2_QUALITY_CHOICES, help="Two-head package: Standard 25 credits, Detailed 35, Ultimate 55; every image uses Standard quality")
    spine_run.add_argument("--weapon", default="auto", choices=["auto", "yes", "no"])
    spine_run.add_argument(
        "--hair",
        default="auto",
        choices=["auto", "short_hair", "long_hair", "twin_tail", "single_ponytail"],
    )
    spine_run.add_argument(
        "--outfit",
        default="auto",
        choices=["auto", "pants", "short_skirt", "long_skirt"],
    )

    spine_inspect = subparsers.add_parser(
        "spine-inspect",
        help="Inspect parts in Spine 3.6-4.2 or experimental 4.3; output is Spine 4.2",
    )
    add_shared_path_args(spine_inspect)
    spine_inspect.add_argument("--source-spine-package", required=True)
    spine_inspect.add_argument("--project-id", required=True)

    spine_edit_run = subparsers.add_parser(
        "spine-edit-run",
        help="Reskin 1 to 40 selected parts in an uploaded Spine package",
    )
    add_shared_path_args(spine_edit_run)
    spine_edit_run.add_argument("--source-spine-package", required=True)
    spine_edit_run.add_argument("--selected-parts-json", required=True)
    spine_edit_run.add_argument("--prompt", required=True)
    spine_edit_run.add_argument("--project-id", required=True)
    spine_edit_run.add_argument("--thread-id", required=True)
    spine_edit_run.add_argument("--client-operation-id", default="")
    spine_edit_run.add_argument("--display-name", default="Spine")
    spine_edit_run.add_argument("--reference-image", default="")
    spine_edit_run.add_argument(
        "--generation-model",
        default="nano-banana",
        choices=GENERATION_MODEL_CHOICES,
    )
    spine_edit_run.add_argument("--resolution", default="1K", choices=["1K", "2K"])
    spine_edit_run.add_argument("--quality", default="standard", choices=IMAGE2_QUALITY_CHOICES)
    spine_edit_run.add_argument(
        "--export-version",
        default="4.2",
        choices=["4.2", "3.8.99", "3.8.75"],
    )

    spine_replace_run = subparsers.add_parser(
        "spine-replace-run",
        help="Use one image directly to replace one selected Spine atlas part",
    )
    add_shared_path_args(spine_replace_run)
    spine_replace_run.add_argument("--source-spine-package", required=True)
    spine_replace_run.add_argument("--selected-parts-json", required=True)
    spine_replace_run.add_argument("--replacement-image", required=True)
    spine_replace_run.add_argument("--project-id", required=True)
    spine_replace_run.add_argument("--thread-id", required=True)
    spine_replace_run.add_argument("--client-operation-id", default="")
    spine_replace_run.add_argument("--display-name", default="Spine")
    spine_replace_run.add_argument("--skin-name", default="")
    spine_replace_run.add_argument("--scale-percent", type=_bounded_integer(10, 100), default=100)
    spine_replace_run.add_argument("--offset-x-percent", type=_bounded_integer(-100, 100), default=0)
    spine_replace_run.add_argument("--offset-y-percent", type=_bounded_integer(-100, 100), default=0)
    spine_replace_run.add_argument("--rotation-degrees", type=_bounded_integer(-180, 180), default=0)
    spine_replace_run.add_argument("--remove-bg-method", default="none", choices=["none", "standard"])
    spine_replace_run.add_argument(
        "--export-version",
        default="4.2",
        choices=["4.2", "3.8.99", "3.8.75"],
    )

    spine_editor = subparsers.add_parser("spine-editor-open", help="Open the full web Spine workbench: keyframes, animation management, joint rebind, atlas and project drafts")
    spine_editor.add_argument("--project-id", required=True)
    spine_editor.add_argument("--node-id", required=True)

    spine_cleanup_run = subparsers.add_parser(
        "spine-cleanup-run",
        help="Remove editor frames and labels from an uploaded Spine atlas",
    )
    add_shared_path_args(spine_cleanup_run)
    spine_cleanup_run.add_argument("--source-spine-package", required=True)
    spine_cleanup_run.add_argument("--project-id", required=True)
    spine_cleanup_run.add_argument("--thread-id", required=True)
    spine_cleanup_run.add_argument("--client-operation-id", default="")
    spine_cleanup_run.add_argument("--display-name", default="Spine")
    spine_cleanup_run.add_argument("--skin-name", default="")
    spine_cleanup_run.add_argument(
        "--export-version",
        default="4.2",
        choices=["4.2", "3.8.99", "3.8.75"],
    )

    spine_reskin_run = subparsers.add_parser(
        "spine-reskin-run",
        help="Reskin every textured module in an uploaded Spine package",
    )
    add_shared_path_args(spine_reskin_run)
    spine_reskin_run.add_argument("--source-spine-package", required=True)
    spine_reskin_run.add_argument("--prompt", required=True)
    spine_reskin_run.add_argument("--project-id", required=True)
    spine_reskin_run.add_argument("--thread-id", required=True)
    spine_reskin_run.add_argument("--client-operation-id", default="")
    spine_reskin_run.add_argument("--display-name", default="Spine")
    spine_reskin_run.add_argument("--skin-name", default="")
    spine_reskin_run.add_argument("--reference-image", default="")
    spine_reskin_run.add_argument(
        "--generation-model",
        default="nano-banana",
        choices=GENERATION_MODEL_CHOICES,
    )
    spine_reskin_run.add_argument("--resolution", default="2K", choices=["1K", "2K"])
    spine_reskin_run.add_argument("--quality", default="standard", choices=IMAGE2_QUALITY_CHOICES)
    spine_reskin_run.add_argument(
        "--export-version",
        default="4.2",
        choices=["4.2", "3.8.99", "3.8.75"],
    )

    subparsers.add_parser("credits-balance", help="Get current credits balance")
    subparsers.add_parser("free-credits", help="Read free-credit eligibility and open the website link to verify and claim")

    subparsers.add_parser(
        "custom-workflow-list",
        help="List custom workflows enabled for the authenticated account",
    )
    custom_workflow_run = subparsers.add_parser(
        "custom-workflow-run",
        help="Submit and wait for one authorized custom workflow",
    )
    add_shared_path_args(custom_workflow_run)
    custom_workflow_run.add_argument("--workflow-id", required=True)
    custom_workflow_run.add_argument("--template-id", required=True)
    custom_workflow_run.add_argument("--params-json", required=True, help="JSON object using catalog fields and defaults; image-upload values are local file paths")
    custom_workflow_run.add_argument("--project-id", default="", help="Reuse a project; omitted creates a project and default chat")
    custom_workflow_run.add_argument("--thread-id", default="", help="Reuse a chat; omitted uses the project's active chat")

    pixel_reskin_run = subparsers.add_parser(
        "pixel-character-reskin-run", help="Reskin the character in a pixel animation template",
    )
    add_shared_path_args(pixel_reskin_run)
    pixel_reskin_run.add_argument("--template-id", default="wuxia_01", help="Template ID from the workflow catalog")
    pixel_reskin_run.add_argument("--reference-image", required=True, help="One static character appearance image")
    pixel_reskin_run.add_argument("--prompt", default="", help="Optional appearance changes")
    pixel_reskin_run.add_argument("--resolution", default="1K", choices=["1K", "2K"])
    pixel_reskin_run.add_argument("--background-color", default="green", choices=["white", "green", "magenta"])
    pixel_reskin_run.add_argument("--remove-bg-method", default="none", choices=["none", "standard"])
    pixel_reskin_run.add_argument("--project-id", default="", help="Reuse an existing project")
    pixel_reskin_run.add_argument("--thread-id", default="", help="Reuse a chat in the selected project")

    animate_submit_parser = subparsers.add_parser("animate-submit", help="Submit an animate job")
    add_shared_path_args(animate_submit_parser)
    animate_submit_parser.add_argument("--image-file", required=True)
    animate_submit_parser.add_argument("--prompt", default="")
    animate_submit_parser.add_argument("--output-frames", type=int, default=8, choices=list(range(3, 17)), help="Standard: 4/6/8/10/12/16; Advanced: every integer 3-16; default 8")
    animate_submit_parser.add_argument("--output-format", default="spritesheet", choices=["webp", "gif", "spritesheet"])
    animate_submit_parser.add_argument("--animation-type", default="other")
    animate_submit_parser.add_argument(
        "--animation-model",
        default="pixel-engine-v1.1",
        choices=["pixel-engine-v1.1", "frame-engine-v1.1"],
        action=_StoreExplicitArgument,
        help="Animation image type; omitted follows the web source preset: up to 256x256 Pixel, otherwise HD",
    )
    animate_submit_parser.set_defaults(animation_model_explicit=False)
    animate_submit_parser.add_argument(
        "--intelligence",
        default="standard",
        choices=["standard", "advanced"],
        help="Animation intelligence tier; advanced uses the newer generation model",
    )
    animate_submit_parser.set_defaults(optimize_prompt=True)
    animate_submit_parser.add_argument("--optimize-prompt", action="store_true", dest="optimize_prompt")
    animate_submit_parser.add_argument("--no-optimize-prompt", action="store_false", dest="optimize_prompt")
    animate_submit_parser.add_argument(
        "--remove-bg-method",
        default="advanced",
        choices=["none", "standard", "advanced"],
    )
    add_animation_source_control_args(animate_submit_parser)

    animate_run_parser = subparsers.add_parser("animate-run", help="Create a short sprite animation")
    for action in animate_submit_parser._actions[1:]:
        if action.dest not in {"help"}:
            animate_run_parser._add_action(action)
    add_shared_runtime_args(animate_run_parser)

    for edit_command in ("meowa-animation-edit-run", "meowa-animation-edit-prompts"):
        edit_parser = subparsers.add_parser(edit_command, help="Generate an omni-reference animation (0-1 video + 0-3 images) or prepare reviewable prompt text")
        add_shared_path_args(edit_parser)
        add_shared_runtime_args(edit_parser)
        edit_parser.add_argument("--video-file", action="append", default=[], help="Reference video path (at most 1; optional when images are provided)")
        edit_parser.add_argument("--image-file", action="append", default=[], help="Reference image path (repeatable, up to 3)")
        edit_parser.add_argument("--edit-intent", required=True)
        edit_parser.add_argument("--video-description", default="")
        edit_parser.add_argument("--duration-seconds", type=int, choices=[2, 3, 4], default=2, action=_StoreExplicitArgument, help="Output duration in seconds (2, 3, or 4); defaults to first reference video tier when omitted")
        edit_parser.set_defaults(duration_seconds_explicit=False)
        edit_parser.add_argument("--style-mode", choices=["pixel", "hd"], default="pixel")
        edit_parser.add_argument("--resolution", choices=["480p", "720p"], default="480p", help="Generation resolution (480p or 720p; in pixel mode only affects generation canvas clarity, not logical pixel output size)")
        edit_parser.add_argument("--alpha-mode", choices=["sharp", "soft"], default="sharp", action=AnimationEditAlphaAction, help="Default sharp for Pixel, soft for HD")
        edit_parser.add_argument("--remove-bg-method", choices=["none", "standard"], default="none", action=_StoreExplicitArgument)
        edit_parser.set_defaults(remove_bg_method_explicit=False)
        edit_parser.add_argument("--remove-bg-batch-size", choices=["2", "4", "8", "16"], default="16")
        edit_parser.add_argument(
            "--high-frame-rate",
            action="store_true",
            default=False,
            help="Keep every generated frame; preserve the source duration in WebP outputs. Defaults removal off and fill to #00b140.",
        )
        edit_parser.add_argument("--auto-scale-to-input", action="store_true", default=False,
            help="HD only: smoothly restore the input size; keep the original animation as a second output")
        edit_parser.add_argument("--background-color", default="#00b140", action=_StoreExplicitArgument, help="Fill transparent reference pixels with #RRGGBB (default #00b140 green screen); applies to all media inputs")
        edit_parser.set_defaults(background_color_explicit=False)
        edit_parser.add_argument(
            "--output-size-reference",
            choices=["auto", "custom", "video:1", "image:1", "image:2", "image:3"],
            default="auto",
            help="Size reference slot (default auto: video:1 if present, else image:1) or custom",
        )
        edit_parser.add_argument("--output-width", type=int, default=None, help="Manual output width when --output-size-reference custom")
        edit_parser.add_argument("--output-height", type=int, default=None, help="Manual output height when --output-size-reference custom")
        edit_parser.add_argument("--source-padding", default="", help="Optional source padding JSON applied to the selected reference asset")
        if edit_command == "meowa-animation-edit-prompts":
            edit_parser.add_argument("--output-language", choices=["zh", "en"], default="zh")

    meowa_animation_run_parser = subparsers.add_parser(
        "meowa-animation-run",
        help="Create a frame animation with Meowa Animation",
    )
    add_shared_path_args(meowa_animation_run_parser)
    meowa_animation_run_parser.add_argument("--image-file", required=True)
    meowa_animation_run_parser.add_argument(
        "--last-image-file",
        default="",
        help="Optional exact last frame; when set, loop mode is ignored and an omitted --output-frames defaults to 24 (3 s)",
    )
    meowa_animation_run_parser.add_argument("--prompt", required=True)
    meowa_animation_run_parser.add_argument(
        "--style-mode",
        default="pixel",
        choices=["pixel", "hd"],
    )
    meowa_animation_run_parser.add_argument(
        "--resolution",
        default="480p",
        choices=["480p", "720p", "1080p", "1080p_full"],
        help="Pixel and HD: 480p, 720p, 1080p fast (30/35 credits at 1–2s, 35/40 at 3–4s), or 1080p_full original pipeline (40/45 at 1–2s, 45/50 at 3–4s)",
    )
    meowa_animation_run_parser.add_argument(
        "--alpha-mode",
        default="sharp",
        choices=["soft", "sharp"],
        action=_StoreExplicitArgument,
        help="Preserve translucent regions with soft, or binarize alpha with sharp",
    )
    meowa_animation_run_parser.set_defaults(alpha_mode_explicit=False)
    meowa_animation_run_parser.add_argument(
        "--output-frames",
        type=int,
        default=16,
        choices=[8, 16, 24, 32],
        action=_StoreExplicitArgument,
        help="8/16/24/32 frames = 1-4 s; defaults to 24 when --last-image-file is set",
    )
    meowa_animation_run_parser.set_defaults(output_frames_explicit=False)
    meowa_animation_run_parser.add_argument(
        "--quality-mode",
        default="medium",
        choices=["standard", "medium", "advanced"],
        action=_StoreExplicitArgument,
        help="Standard or Detailed; Ultimate is visible but still in development",
    )
    meowa_animation_run_parser.set_defaults(quality_mode_explicit=False)
    meowa_animation_run_parser.add_argument(
        "--animation-mode",
        default="loop",
        choices=["loop", "non_loop"],
    )
    meowa_animation_run_parser.add_argument(
        "--remove-bg-method",
        default="standard",
        choices=["none", "standard", "advanced"],
        action=_StoreExplicitArgument,
        help="Background removal: none or standard (advanced is temporarily unavailable); "
        "defaults to none at 1080p, standard otherwise",
    )
    meowa_animation_run_parser.set_defaults(remove_bg_method_explicit=False)
    meowa_animation_run_parser.add_argument(
        "--remove-bg-batch-size", choices=["2", "4", "8", "16"], default="16",
        help="Frames per removal (highest to lowest quality); each batch costs 5 credits",
    )
    meowa_animation_run_parser.add_argument(
        "--background-color", default="#c6c6c6", action=_StoreExplicitArgument,
        help="Source background color; defaults to #00b140 when removal is none",
    )
    meowa_animation_run_parser.add_argument(
        "--high-frame-rate",
        action="store_true",
        default=False,
        help="Keep every generated frame; preserve the source duration in WebP outputs. Defaults removal off and fill to #00b140.",
    )
    meowa_animation_run_parser.add_argument(
        "--no-high-frame-rate",
        action="store_true",
        default=False,
        help="Disable high frame rate explicitly (useful with --local-region where high frame rate defaults to on).",
    )
    meowa_animation_run_parser.add_argument(
        "--local-region",
        default="",
        help=(
            "Optional local animation region JSON: "
            '{"x":int,"y":int,"width":int,"height":int,"pad_top"?:int,"pad_right"?:int,"pad_bottom"?:int,"pad_left"?:int}. '
            "Box must be >=16x16 with aspect <=4:1; default transition margins are 32px (HD) / 8px (Pixel) clamped to image bounds. "
            "Defaults to 3s (24 frames), loop, high frame rate on, remove_bg_method=none, background_color=#00b140."
        ),
    )
    meowa_animation_run_parser.add_argument("--audio-description", default="",
        help="Optional sound description; optimization generates it when empty; without optimization, empty disables audio")
    meowa_animation_run_parser.add_argument("--auto-scale-to-input", action="store_true", default=False,
        help="HD only: smoothly restore the input size; keep the original animation as a second output")
    meowa_animation_run_parser.set_defaults(background_color_explicit=False)
    meowa_animation_run_parser.set_defaults(optimize_prompt=True)
    meowa_animation_run_parser.add_argument(
        "--optimize-prompt",
        action="store_true",
        dest="optimize_prompt",
    )
    meowa_animation_run_parser.add_argument(
        "--no-optimize-prompt",
        action="store_false",
        dest="optimize_prompt",
    )
    meowa_animation_run_parser.add_argument("--padding", type=int, default=0)
    meowa_animation_run_parser.add_argument(
        "--padding-alignment",
        default="center",
        choices=[
            "top-left", "top", "top-right", "left", "center", "right",
            "bottom-left", "bottom", "bottom-right",
        ],
    )
    add_shared_runtime_args(meowa_animation_run_parser)

    keyframes_run_parser = subparsers.add_parser(
        "keyframes-run",
        help="Create frame animation controlled by two or more keyframes",
    )
    add_shared_path_args(keyframes_run_parser)
    keyframes_run_parser.add_argument(
        "--keyframe",
        action="append",
        required=True,
        help="Keyframe in INDEX=PATH form; repeat at least twice and include index 0",
    )
    keyframes_run_parser.add_argument(
        "--keyframe-strength",
        action="append",
        default=[],
        help="Optional per-keyframe strength in INDEX=STRENGTH form, from 0 to 1",
    )
    keyframes_run_parser.add_argument("--prompt", required=True)
    keyframes_run_parser.add_argument(
        "--animation-model",
        default="",
        choices=["pixel-engine-v1.1", "frame-engine-v1.1"],
        help="Animation model; defaults from keyframe 0 dimensions like the web UI",
    )
    keyframes_run_parser.set_defaults(optimize_prompt=True)
    keyframes_run_parser.add_argument("--optimize-prompt", action="store_true", dest="optimize_prompt")
    keyframes_run_parser.add_argument("--no-optimize-prompt", action="store_false", dest="optimize_prompt")
    keyframes_run_parser.add_argument("--total-frames", type=int, default=8, choices=[6, 8, 10, 12, 16, 20])
    keyframes_run_parser.add_argument("--output-format", default="spritesheet", choices=["webp", "gif", "spritesheet"])
    keyframes_run_parser.add_argument(
        "--animation-type",
        default="other",
        choices=["idle", "walk", "run", "jump", "attack", "hit", "defeated", "other"],
    )
    keyframes_run_parser.add_argument(
        "--remove-bg-method",
        default="advanced",
        choices=["none", "standard", "advanced"],
    )
    add_animation_source_control_args(keyframes_run_parser)
    add_shared_runtime_args(keyframes_run_parser)

    animate_poll_parser = subparsers.add_parser("animate-poll", help="Recover one animate job and download its final outputs")
    add_shared_path_args(animate_poll_parser)
    animate_poll_parser.add_argument("--api-job-id", required=True)

    workflow_poll = subparsers.add_parser("workflow-poll", help="Recover a workflow job without resubmitting it")
    add_shared_path_args(workflow_poll)
    add_shared_runtime_args(workflow_poll)
    workflow_poll.add_argument("--job-id", "--api-job-id", dest="api_job_id", required=True)
    workflow_poll.add_argument("--workflow-id", required=True, choices=sorted(_WORKFLOW_FINAL_OUTPUT_FIELDS))

    custom_poll = subparsers.add_parser("custom-workflow-poll", help="Recover an authorized custom workflow's final outputs")
    add_shared_path_args(custom_poll)
    add_shared_runtime_args(custom_poll)
    custom_poll.add_argument("--job-id", "--api-job-id", dest="api_job_id", required=True)
    custom_poll.add_argument("--workflow-id", required=True)

    spine_poll = subparsers.add_parser("spine-poll", help="Recover the final package from a Spine generation or edit job")
    add_shared_path_args(spine_poll)
    add_shared_runtime_args(spine_poll)
    spine_poll.add_argument("--job-id", "--api-job-id", dest="api_job_id", required=True)
    spine_poll.add_argument("--export-version", choices=["4.2", "3.8.99", "3.8.75"], default="4.2")

    public_commands = {
        "map-reference-search",
        "map-reference-download",
        "texture-reference-search",
        "texture-reference-download",
        "general-image-run",
        "nano-banana-run",
        "image-2-run",
        "image-2.5-run",
        "image-analysis-run",
        "image-expander-run",
        "image-expander-prompt",
        "image-expander-export",
        "image-edit-run",
        "asset-clone-run",
        "asset-clone-prompt",
        "animation-edit-run",
        "one-click-upgrade-prompts",
        "one-click-upgrade-run",
        "isometric-texture-run",
        "isometric-tileset-run",
        "side-scrolling-map-run",
        "hd-side-scrolling-map-run",
        "pixel-gen-template-info",
        "pixel-gen-run",
        "pixel-asset-pack-run",
        "large-pixel-template-info",
        "large-pixel-gen-run",
        "pixel-universal-gen-run",
        "custom-size-pixel-gen-run",
        "hd-gen-template-info",
        "hd-gen-run",
        "character-multi-view-run",
        "remove-background-run",
        "pixelate-run",
        "normal-map-run",
        "self-loop-run",
        "sound-run",
        "texture-gen-run",
        "tileset-gen-run",
        "ui-gen-run",
        "isometric-gen-run",
        "hex-isometric-gen-run",
        "hd-isometric-gen-run",
        "hd-hex-isometric-gen-run",
        "music-run",
        "tts-run",
        "pindou-run",
        "spine-run",
        "spine-inspect",
        "spine-editor-open",
        "spine-edit-run",
        "spine-replace-run",
        "spine-cleanup-run",
        "spine-reskin-run",
        "credits-balance",
        "free-credits",
        "custom-workflow-list",
        "custom-workflow-run",
        "pixel-character-reskin-run",
        "animate-run",
        "meowa-animation-run",
        "meowa-animation-edit-run",
        "meowa-animation-edit-prompts",
        "keyframes-run",
    }
    public_commands.update(
        action.dest.split(" ", 1)[0]
        for action in subparsers._choices_actions
        if action.dest.split(" ", 1)[0].endswith("-poll")
    )
    subparsers._choices_actions[:] = [
        action for action in subparsers._choices_actions if action.dest.split(" ", 1)[0] in public_commands
    ]
    for action in subparsers._choices_actions:
        action.metavar = action.dest
        if action.dest == "nano-banana-poll":
            action.metavar += " (general-image-" + action.dest.rsplit("-", 1)[1] + ")"

    for command_parser in subparsers.choices.values():
        command_parser.set_defaults(generation_speed="normal")
    return parser


def parse_args() -> argparse.Namespace:
    return build_parser().parse_args()


def _parse_json_arg(raw: str, *, name: str) -> dict[str, Any]:
    try:
        payload = json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"{name} must be valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{name} must be a JSON object")
    return payload


def _resolve_meowa_animation_remove_bg_method(
    *,
    style_mode: str,
    remove_bg_method: str,
    explicitly_selected: bool,
    resolution: str = "480p",
    high_frame_rate: bool = False,
) -> str:
    if remove_bg_method == "advanced":
        if explicitly_selected:
            raise ValueError("Advanced background removal is temporarily unavailable")
        return "standard"
    # Web default: 1080p and high frame rate open with a green-screen source and no paid removal.
    if not explicitly_selected and (high_frame_rate or resolution in {"1080p", "1080p_full"}):
        return "none"
    return remove_bg_method


def _resolve_meowa_animation_quality_mode(
    *,
    style_mode: str,
    quality_mode: str,
    explicitly_selected: bool,
) -> str:
    if explicitly_selected:
        return quality_mode
    return "standard" if style_mode == "hd" else "medium"


MEOWA_ANIMATION_LAST_FRAME_OUTPUT_FRAMES = 24


# Mirrors the web UI: a first/last-frame pair defaults to 3 s because 2 s tends to freeze.
def _resolve_meowa_animation_output_frames(
    *,
    output_frames: int,
    explicitly_selected: bool,
    has_last_frame: bool,
) -> int:
    if explicitly_selected or not has_last_frame:
        return output_frames
    return MEOWA_ANIMATION_LAST_FRAME_OUTPUT_FRAMES


def _resolve_meowa_animation_alpha_mode(
    *,
    style_mode: str,
    alpha_mode: str,
    explicitly_selected: bool,
) -> str:
    if explicitly_selected:
        return alpha_mode
    return "sharp" if style_mode == "pixel" else "soft"


def _read_dotenv_value(key: str) -> str:
    candidate_paths = [
        Path.cwd() / ".env",
        Path(__file__).resolve().parent / ".env",
        Path(__file__).resolve().parent.parent / ".env",
    ]
    seen: set[Path] = set()
    for path in candidate_paths:
        resolved = path.resolve()
        if resolved in seen or not resolved.is_file():
            continue
        seen.add(resolved)
        for line in resolved.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            name, value = stripped.split("=", 1)
            if name.strip() != key:
                continue
            return value.strip().strip("'\"")
    return ""


def _resolve_auth_token() -> str:
    env_api_key = os.getenv(DEFAULT_API_KEY_ENV, "").strip()
    if env_api_key:
        return env_api_key

    dotenv_api_key = _read_dotenv_value(DEFAULT_API_KEY_ENV).strip()
    if dotenv_api_key:
        return dotenv_api_key

    env_dev_key = os.getenv(DEFAULT_DEV_KEY_ENV, "").strip()
    if env_dev_key:
        return f"{_DEV_AUTH_PREFIX}{env_dev_key}"

    dotenv_dev_key = _read_dotenv_value(DEFAULT_DEV_KEY_ENV).strip()
    if dotenv_dev_key:
        return f"{_DEV_AUTH_PREFIX}{dotenv_dev_key}"

    raise ValueError(
        "Meowa authentication is not configured. Configure credentials outside the command line and retry."
    )

def main() -> int:
    _configure_stdio()
    args = parse_args()
    verify = not args.insecure

    if args.command.startswith("game-development-"):
        try:
            args.api_key = _resolve_auth_token()
            print(_format_json_for_display(game_development(args)))
            return 0
        except (RuntimeError, ValueError, OSError, requests.RequestException, zipfile.BadZipFile):
            # No raw errors, local metadata, response files, or media downloads.
            print("[ERROR] Game development request failed. Check access and retry with the same identity.", file=sys.stderr)
            return 1

    if args.command == "smart-ui-split-quote":
        print(_format_public_json(quote_smart_ui_split(smart_ui_split_settings(args))))
        return 0

    started_at = datetime.now().isoformat(timespec="seconds")
    run_dir = _create_run_dir(args.work_dir, args.command)
    effective_output_dir = _resolve_output_dir(args.output_dir, run_dir)
    try:
        no_auth_commands = {
            "spine-editor-open",
            "map-reference-search",
            "map-preset-search",
            "map-reference-download",
            "map-preset-download",
            "texture-reference-search",
            "texture-reference-download",
            "sfx-library-search",
            "sfx-library-download",
        }
        needs_api_key = args.command not in no_auth_commands
        args.api_key = _resolve_auth_token() if needs_api_key else ""

        if args.command in {"smart-ui-split-run", "smart-ui-split-poll"}:
            if args.command == "smart-ui-split-run":
                receipt = submit_smart_ui_split(args, verify=verify)
                job_id = str(receipt.get("job_id") or "")
            else:
                job_id = args.api_job_id
            if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id):
                raise ValueError("Invalid Smart UI Split job ID")
            final = wait_submitted_workflow_job(
                api_base=args.api_base, api_key=args.api_key, submit_payload={"job_id": job_id},
                label="smart-ui-split", timeout=args.timeout, verify=verify,
                max_wait=args.max_wait, poll_interval=args.poll_interval,
            )
            status = final["status"]
            if status != "success":
                return 1
            target = save_smart_ui_split_package(
                args, job_id=job_id, final_payload=final, output_root=effective_output_dir, verify=verify,
            )
            print(_format_public_json({"job_id": job_id, "status": status, "package_path": str(target)}))
            return 0

        if args.command in {"media-storage-get", "media-storage-set"}:
            preference = media_storage_settings(
                api_base=args.api_base, api_key=args.api_key, timeout=args.timeout, verify=verify,
                media_storage_site=args.media_storage_site if args.command == "media-storage-set" else None,
            )
            print(_format_json_for_display(preference))
            return 0

        if args.command == "game-design-run":
            project_id = str(args.project_id or "").strip()
            thread_id = str(args.thread_id or "").strip()
            if thread_id and not project_id:
                raise ValueError("--thread-id requires --project-id")
            if not project_id:
                project_id = _create_game_design_project(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    title=str(args.project_title or "Game Design").strip() or "Game Design",
                    timeout=args.timeout,
                    verify=verify,
                )
                print(f"[INFO] created project_id={project_id}")
            if not thread_id:
                thread_id = _create_game_design_thread(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    project_id=project_id,
                    timeout=args.timeout,
                    verify=verify,
                )
                print(f"[INFO] created thread_id={thread_id}")
            submitted = submit_game_design_message(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                project_id=project_id,
                thread_id=thread_id,
                locale=args.locale,
                timeout=args.timeout,
                verify=verify,
            )
            api_job_id = str(submitted["job"]["jobId"]).strip()
            print(f"[INFO] submitted api_job_id={api_job_id}")
            job, public_events = poll_game_design_until_done(
                api_base=args.api_base,
                api_key=args.api_key,
                project_id=project_id,
                thread_id=thread_id,
                api_job_id=api_job_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, manifest = save_game_design_outputs(
                api_base=args.api_base,
                api_key=args.api_key,
                project_id=project_id,
                thread_id=thread_id,
                api_job_id=api_job_id,
                job=job,
                public_events=public_events,
                output_root=str(effective_output_dir),
                timeout=args.timeout,
                verify=verify,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_public_json(manifest))
            return _command_exit_code(
                0 if str(job.get("status") or "").strip().lower() == "success" else 1
            )

        if args.command == "game-design-poll":
            job, public_events = poll_game_design_until_done(
                api_base=args.api_base,
                api_key=args.api_key,
                project_id=args.project_id,
                thread_id=args.thread_id,
                api_job_id=args.api_job_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, manifest = save_game_design_outputs(
                api_base=args.api_base,
                api_key=args.api_key,
                project_id=args.project_id,
                thread_id=args.thread_id,
                api_job_id=args.api_job_id,
                job=job,
                public_events=public_events,
                output_root=str(effective_output_dir),
                timeout=args.timeout,
                verify=verify,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_public_json(manifest))
            return _command_exit_code(
                0 if str(job.get("status") or "").strip().lower() == "success" else 1
            )

        if args.command in {"image-analysis-run", "image-analysis-poll"}:
            if args.command == "image-analysis-run":
                receipt = submit_image_analysis(args=args, verify=verify)
                job_id = receipt.get("job_id")
            else:
                job_id = args.api_job_id
            if not isinstance(job_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", job_id):
                raise ValueError("Invalid image analysis job ID")
            final = wait_submitted_workflow_job(
                api_base=args.api_base, api_key=args.api_key, submit_payload={"job_id": job_id},
                label="image-analysis", timeout=args.timeout, max_wait=args.max_wait,
                poll_interval=args.poll_interval, verify=verify,
            )
            if final.get("status") not in {"success", "completed"}:
                return 1
            print(json.dumps(image_analysis_result(final), ensure_ascii=False, indent=2))
            return 0

        if args.command == "image-expander-export":
            output = export_image_expander(args=args, verify=verify, output_root=str(effective_output_dir))
            print(_format_public_json({"output": str(output)}))
            return 0

        if args.command in {"workflow-poll", "custom-workflow-poll", "spine-poll"}:
            submitted = {"job_id": args.api_job_id}
            final = wait_submitted_workflow_job(
                api_base=args.api_base, api_key=args.api_key, submit_payload=submitted,
                label=args.command, timeout=args.timeout, max_wait=args.max_wait,
                poll_interval=args.poll_interval, verify=verify,
            )
            downloads = []
            if str(final.get("status") or "").lower() in {"success", "completed"}:
                common = dict(output_root=str(effective_output_dir), timeout=args.timeout,
                              verify=verify, api_key=args.api_key, no_download=args.no_download)
                if args.command == "custom-workflow-poll":
                    output_dir, downloads = _save_custom_workflow_outputs(
                        **common, workflow_id=args.workflow_id, final_payload=final,
                        api_base=args.api_base,
                    )
                elif args.command == "spine-poll":
                    output_dir, downloads = save_spine_final_package(
                        **common, api_base=args.api_base, job_id=args.api_job_id,
                        slug_seed=args.api_job_id, export_version=args.export_version,
                    )
                else:
                    actual_workflow = _payload_workflow_id(final)
                    if actual_workflow and actual_workflow != args.workflow_id:
                        raise SkillCompatibilityError("job workflow does not match --workflow-id")
                    output_dir, downloads = _save_run_outputs(
                        **common, slug_seed=args.api_job_id, submit_payload=submitted,
                        final_payload=final, workflow_id=args.workflow_id,
                        api_base=args.api_base,
                    )
                print(f"[INFO] saved_dir={output_dir}")
            print(_format_public_json(_local_run_summary(
                submit_payload=submitted, final_payload=final, downloads=downloads,
            )))
            return _command_exit_code(0 if str(final.get("status") or "").lower() in {"success", "completed"} else 1)

        if args.command in {"image-expander-run", "image-expander-prompt"}:
            submitted = submit_image_expander(args=args, verify=verify)
            if args.command == "image-expander-prompt":
                print(_format_public_json({"prompt": str(submitted.get("prompt") or "")}))
                return 0
            final = wait_submitted_workflow_job(
                api_base=args.api_base, api_key=args.api_key, submit_payload=submitted, label="image-expander",
                timeout=args.timeout, max_wait=args.max_wait, poll_interval=args.poll_interval, verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir), slug_seed="image-expander", submit_payload=submitted,
                final_payload=final, timeout=args.timeout, verify=verify, api_key=args.api_key,
                no_download=args.no_download, workflow_id="image_expander",
                api_base=args.api_base,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_public_json(_local_run_summary(submit_payload=submitted, final_payload=final, downloads=downloads)))
            return _command_exit_code(0 if str(final.get("status") or "").lower() == "success" else 1)

        if args.command == "pixel-character-reskin-run":
            submitted = submit_pixel_character_reskin(args=args, verify=verify)
            final = wait_submitted_workflow_job(
                api_base=args.api_base, api_key=args.api_key, submit_payload=submitted,
                label="pixel-character-reskin", timeout=args.timeout, max_wait=args.max_wait,
                poll_interval=args.poll_interval, verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir), slug_seed="pixel-character-reskin",
                submit_payload=submitted, final_payload=final, timeout=args.timeout, verify=verify,
                api_key=args.api_key, no_download=args.no_download, workflow_id="pixel_character_reskin",
                api_base=args.api_base,
            )
            print(f"[INFO] saved_dir={output_dir}")
            result = final.get("result")
            metadata = result.get("metadata") if isinstance(result, dict) else None
            summary = _local_run_summary(submit_payload=submitted, final_payload=final, downloads=downloads)
            summary["partial_success"] = isinstance(metadata, dict) and metadata.get("partial_success") is True
            print(_format_public_json(summary))
            return _command_exit_code(0 if str(final.get("status") or "").lower() in {"success", "completed"} else 1)

        if args.command == "custom-workflow-list":
            payload = list_custom_workflows(
                api_base=args.api_base,
                api_key=args.api_key,
                timeout=args.timeout,
                verify=verify,
            )
            print(_format_public_json(payload))
            return 0

        if args.command == "custom-workflow-run":
            submit_payload = submit_custom_workflow(
                api_base=args.api_base,
                api_key=args.api_key,
                workflow_id=args.workflow_id,
                template_id=args.template_id,
                params_path=args.params_json,
                project_id=args.project_id,
                thread_id=args.thread_id,
                timeout=args.timeout,
                verify=verify,
            )
            api_job_id = str(submit_payload.get("job_id") or "").strip()
            if not api_job_id:
                raise RuntimeError("custom workflow submit response missing job_id")
            print(f"[INFO] submitted job_id={api_job_id}")
            final_payload = poll_job_until_done(
                jobs_url=_normalize_base_url(args.api_base, f"/api/jobs/{api_job_id}"),
                api_key=args.api_key,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_custom_workflow_outputs(
                output_root=str(effective_output_dir),
                workflow_id=args.workflow_id,
                final_payload=final_payload,
                api_key=args.api_key,
                timeout=args.timeout,
                verify=verify,
                no_download=args.no_download,
                api_base=args.api_base,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display({
                "status": str(final_payload.get("status") or "").strip(),
                "job_id": str(final_payload.get("job_id") or "").strip(),
                "outputs": [
                    {
                        "type": item.get("type"),
                        "path": item.get("path"),
                        "mime_type": item.get("mime_type"),
                    }
                    for item in downloads
                    if item.get("type") != "manifest"
                ],
            }))
            return _command_exit_code(
                0 if str(final_payload.get("status") or "").lower() == "success" else 1
            )

        if args.command == "one-click-upgrade-prompts":
            payload = design_one_click_upgrade_prompts(
                api_base=args.api_base,
                api_key=args.api_key,
                reference_image=args.reference_image,
                prompt=args.prompt,
                count=args.count,
                language=args.language,
                timeout=args.timeout,
                verify=verify,
            )
            print(_format_public_json(payload))
            return 0

        if args.command in {"map-reference-search", "map-preset-search"}:
            workflow_id, template_id, group = _resolve_map_reference_filters(
                map_type=args.map_type,
                theme=args.theme,
                layout=args.layout,
                group=args.group,
            )
            if args.categories:
                if any((args.query, args.theme, args.layout, args.tile_size, args.asset_kind, args.group)):
                    raise ValueError("--categories accepts only the optional --type filter")
                catalog = fetch_map_preset_catalog(
                    api_base=args.api_base,
                    timeout=args.timeout,
                    verify=verify,
                )
                payload = public_map_reference_categories(catalog, map_type=args.map_type)
                _write_meta(
                    run_dir=run_dir,
                    started_at=started_at,
                    finished_at=datetime.now().isoformat(timespec="seconds"),
                    args=args,
                    request_payload={"categories": True, "type": args.map_type},
                    response_payload=payload,
                    downloads=[],
                    effective_output_dir=str(effective_output_dir),
                )
                print(_format_public_json(payload))
                return 0
            payload = search_map_presets(
                api_base=args.api_base,
                query=args.query,
                workflow_id=workflow_id,
                template_id=template_id,
                tile_size=args.tile_size,
                asset_kind=args.asset_kind,
                group=group,
                limit=args.limit,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={
                    "query": args.query,
                    "type": args.map_type,
                    "theme": args.theme,
                    "layout": args.layout,
                    "tile_size": args.tile_size,
                    "asset_kind": args.asset_kind,
                    "group": group,
                    "limit": args.limit,
                },
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_public_json(_public_map_search_payload(payload)))
            return 0

        if args.command in {"map-reference-download", "map-preset-download"}:
            workflow_id, template_id, group = _resolve_map_reference_filters(
                map_type=args.map_type,
                theme=args.theme,
                layout=args.layout,
                group=args.group,
            )
            public_search_payload, downloads = download_map_presets(
                api_base=args.api_base,
                query=args.query,
                preset_ids=list(args.preset_id or []),
                workflow_id=workflow_id,
                template_id=template_id,
                tile_size=args.tile_size,
                asset_kind=args.asset_kind,
                group=group,
                limit=args.limit,
                output_dir=str(effective_output_dir),
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={
                    "preset_ids": list(args.preset_id or []),
                    "query": args.query,
                    "type": args.map_type,
                    "theme": args.theme,
                    "layout": args.layout,
                    "tile_size": args.tile_size,
                    "asset_kind": args.asset_kind,
                    "group": group,
                    "limit": args.limit,
                },
                response_payload=public_search_payload,
                downloads=downloads,
                effective_output_dir=str(effective_output_dir),
            )
            print(f"[INFO] saved_dir={effective_output_dir}")
            print(_format_public_json(public_search_payload))
            return 0

        if args.command == "texture-reference-search":
            if args.categories:
                if args.query or args.category:
                    raise ValueError("--categories cannot be combined with --query or --category")
                catalog = fetch_texture_reference_catalog(
                    api_base=args.api_base,
                    timeout=args.timeout,
                    verify=verify,
                )
                payload = public_texture_reference_categories(catalog)
            else:
                payload = search_texture_references(
                    api_base=args.api_base,
                    query=args.query,
                    category=args.category,
                    limit=args.limit,
                    timeout=args.timeout,
                    verify=verify,
                )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={
                    "query": args.query,
                    "category": args.category,
                    "categories": args.categories,
                    "limit": args.limit,
                },
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_public_json(payload))
            return 0

        if args.command == "texture-reference-download":
            public_search_payload, downloads = download_texture_references(
                api_base=args.api_base,
                reference_ids=list(args.reference_id or []),
                query=args.query,
                category=args.category,
                limit=args.limit,
                output_dir=str(effective_output_dir),
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={
                    "reference_ids": list(args.reference_id or []),
                    "query": args.query,
                    "category": args.category,
                    "limit": args.limit,
                },
                response_payload=public_search_payload,
                downloads=downloads,
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_public_json(public_search_payload))
            return 0

        if args.command == "sfx-library-search":
            print(_format_public_json(search_sfx_library(
                api_base=args.api_base,
                query=args.query,
                category=args.category,
                kind=args.kind,
                limit=args.limit,
                offset=args.offset,
                timeout=args.timeout,
                verify=verify,
            )))
            return 0

        if args.command == "sfx-library-download":
            print(_format_public_json(download_sfx_library(
                api_base=args.api_base,
                sfx_ids=list(args.id or []),
                allow_charge=args.allow_charge,
                operation_id=args.operation_id,
                output_dir=str(effective_output_dir),
                timeout=args.timeout,
                verify=verify,
            )))
            return 0

        if args.command in {"general-image-run", "nano-banana-run", "image-2-run", "image-2.5-run"}:
            capability = args.generation_model if args.command == "general-image-run" else args.command.removesuffix("-run")
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, args.prompt)}")
            submit_payload, final_payload = run_general_image(
                api_base=args.api_base,
                api_key=args.api_key,
                capability=capability,
                prompt=args.prompt,
                reference_images=list(args.reference_image or []),
                resolution=args.resolution,
                aspect_ratio=args.aspect_ratio,
                quality=getattr(args, "quality", "standard"),
                generation_speed=getattr(args, "generation_speed", "normal"),
                remove_bg_method=getattr(args, "remove_bg_method", "none"),
                **({"output_format": args.output_format, "gif_size": args.gif_size, "frame_count": args.frame_count}
                   if getattr(args, "output_format", "png") == "gif" else {}),
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, _downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=args.prompt,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="gemini_image",
                api_base=args.api_base,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command in {"general-image-poll", "nano-banana-poll", "image-2-poll", "image-2.5-poll"}:
            capability = "general-image" if args.command == "general-image-poll" else "nano-banana" if args.command == "nano-banana-poll" else "image-2"
            payload = wait_submitted_workflow_job(
                api_base=args.api_base,
                api_key=args.api_key,
                submit_payload={"job_id": args.api_job_id},
                label=capability,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            downloads: list[dict[str, Any]] = []
            effective_poll_output_dir = Path(str(effective_output_dir)).expanduser()
            if str(payload.get("status") or "").strip().lower() == "success":
                effective_poll_output_dir, downloads = _save_run_outputs(
                    output_root=str(effective_output_dir),
                    slug_seed=args.api_job_id,
                    submit_payload={"api_job_id": args.api_job_id},
                    final_payload=payload,
                    timeout=args.timeout,
                    verify=verify,
                    api_key=args.api_key,
                    no_download=args.no_download,
                    workflow_id="gemini_image",
                    api_base=args.api_base,
                )
            if downloads:
                print(f"[INFO] saved_dir={effective_poll_output_dir}")
            print(_format_json_for_display(payload))
            return _command_exit_code(
                0 if str(payload.get("status") or "").strip().lower() == "success" else 1
            )

        if args.command == "asset-clone-prompt":
            prompt_url = _normalize_base_url(args.api_base, "/api/workflows/asset_clone/run")
            response = _request_with_skill_version_compatibility(
                url=prompt_url,
                headers=_base_headers(args.api_key),
                send=lambda request_headers: requests.post(
                    prompt_url, headers=request_headers,
                    data={"prompt": args.prompt, "prompt_only": "true", "clone_count": str(args.clone_count)},
                    timeout=args.timeout, verify=verify,
                ),
            )
            response.raise_for_status()
            polished = response.json().get("prompt")
            if not isinstance(polished, str) or not polished.strip():
                raise ValueError("asset clone prompt response is empty")
            print(_format_public_json({"prompt": polished}))
            return 0

        curated_commands = {
            "image-edit-run",
            "asset-clone-run",
            "animation-edit-run",
            "custom-size-pixel-gen-run",
            "one-click-upgrade-run",
            "isometric-texture-run",
            "isometric-tileset-run",
            "side-scrolling-map-run",
            "hd-side-scrolling-map-run",
            "pindou-run",
        }
        if args.command in curated_commands:
            endpoint = ""
            workflow_id = ""
            slug_seed = "asset"
            data: dict[str, str] = {}
            files: list[tuple[str, tuple[str, bytes, str]]] = []

            if args.command == "image-edit-run":
                references = list(args.reference_image or [])
                if not 1 <= len(references) <= 8:
                    raise ValueError("image editing requires 1 to 8 reference images")
                if args.strict and args.mode != "pixel":
                    raise ValueError("--strict is available only in pixel mode")
                if args.regional_pixelation and args.mode != "pixel":
                    raise ValueError("--regional-pixelation is available only in pixel mode")
                if args.multi_pixelation and args.mode != "pixel":
                    raise ValueError("--multi-pixelation is available only in pixel mode")
                if args.multi_pixelation and args.no_multi_pixelation:
                    raise ValueError("--multi-pixelation and --no-multi-pixelation are mutually exclusive")
                if args.mode == "hd" and args.remove_bg_method == "advanced":
                    raise ValueError("HD image editing supports only none or standard background removal")
                if args.generation_model in NATIVE_IMAGE2_MODELS and args.remove_bg_method == "advanced":
                    raise ValueError("image-2.5 image editing supports only none or standard background removal")
                endpoint = "/api/workflows/image_edit/run"
                workflow_id = "image_edit"
                slug_seed = args.prompt
                data = {
                    "prompt": args.prompt,
                    "mode": args.mode,
                    "strict": "true" if args.strict else "false",
                    "pixelation_method": "fine" if args.regional_pixelation else "whole",
                    "multi_pixelation": "true" if args.multi_pixelation or (args.regional_pixelation and not args.no_multi_pixelation) else "false",
                    "generation_provider": (
                        "nanobanana" if args.generation_model == "nano-banana" else args.generation_model.replace("image-2.", "image2_") if args.generation_model in NATIVE_IMAGE2_MODELS else "image2"
                    ),
                    "model_name": (
                        NANO_BANANA_MODEL
                        if args.generation_model == "nano-banana"
                        else NATIVE_IMAGE2_MODELS.get(args.generation_model, IMAGE_2_MODEL)
                    ),
                    "remove_bg_method": args.remove_bg_method,
                    "resolution": args.resolution,
                    "aspect_ratio": args.aspect_ratio,
                    "image2_quality": {
                        "standard": "low",
                        "detailed": "medium",
                        "ultimate": "high",
                    }[args.quality],
                    "generation_speed": "normal",
                }
                files.extend(("reference_images", _upload_part(path, label="reference image")) for path in references)

            elif args.command == "asset-clone-run":
                references = list(args.reference_image or [])
                if not 1 <= len(references) <= 36:
                    raise ValueError("asset clone requires 1 to 36 reference images")
                if (args.cell_width is None) != (args.cell_height is None):
                    raise ValueError("--cell-width and --cell-height must be supplied together")
                if args.cell_width is not None and (args.cell_width < 1 or args.cell_height < 1):
                    raise ValueError("cell dimensions must be positive")
                endpoint = "/api/workflows/asset_clone/run"
                workflow_id = "asset_clone"
                slug_seed = args.prompt or "asset-clone"
                data = {
                    "prompt": args.prompt,
                    "skip_prompt_optimization": "true" if args.skip_prompt_optimization else "false",
                    "clone_count": str(args.clone_count),
                    "mode": args.mode,
                    "generation_provider": "nanobanana" if args.generation_model == "nano-banana" else args.generation_model.replace("image-2.", "image2_"),
                    "image2_quality": "low" if args.generation_model == "nano-banana" else {"standard": "low", "detailed": "medium", "ultimate": "high"}[args.quality],
                    "resolution": args.resolution,
                    "remove_bg_method": args.remove_bg_method,
                }
                if args.cell_width is not None:
                    data.update({"cell_width": str(args.cell_width), "cell_height": str(args.cell_height), "fit_mode": args.fit_mode})
                files.extend(("reference_images", _upload_part(path, label="reference image")) for path in references)

            elif args.command == "custom-size-pixel-gen-run":
                references = list(args.reference_image or [])
                if len(references) > 8:
                    raise ValueError("custom-size pixel generation accepts at most 8 reference images")
                if args.width < 1 or args.height < 1:
                    raise ValueError("custom-size pixel generation width and height must be positive")
                strong_pixelation = bool(getattr(args, "strong_pixelation", False))
                generation_model = getattr(args, "generation_model", "nano-banana")
                if strong_pixelation and not references:
                    raise ValueError("--strong-pixelation requires at least one --reference-image")
                generation_speed = (
                    getattr(args, "generation_speed", "normal")
                    if generation_model == "nano-banana"
                    else "normal"
                )
                endpoint = CUSTOM_SIZE_PIXEL_GEN_ENDPOINT
                workflow_id = "one_click_pixelate"
                slug_seed = args.prompt
                data = {
                    "prompt": args.prompt,
                    "width": str(args.width),
                    "height": str(args.height),
                    "content_mode": getattr(args, "content_mode", "portrait"),
                    "fill_canvas": "true" if getattr(args, "fill_canvas", True) else "false",
                    "strong_mode": "true" if strong_pixelation else "false",
                    "remove_bg_method": args.remove_bg_method,
                    "generation_provider": (
                        "nanobanana" if generation_model == "nano-banana" else "image2"
                    ),
                    "generation_speed": "normal",
                }
                files.extend(
                    ("reference_images", _upload_part(path, label="reference image"))
                    for path in references
                )

            elif args.command == "animation-edit-run":
                animation_path = Path(args.animation_file).expanduser()
                if animation_path.suffix.lower() not in {".gif", ".webp"}:
                    raise ValueError("animation editing accepts animated GIF or WebP files")
                references = list(args.reference_image or [])
                if len(references) > 8:
                    raise ValueError("animation editing accepts at most 8 reference images")
                endpoint = "/api/workflows/frames_edit/run"
                workflow_id = "frames_edit"
                slug_seed = args.prompt
                data = {
                    "prompt": args.prompt,
                    "mode": args.mode,
                    "remove_bg_method": args.remove_bg_method,
                    "generation_speed": "normal",
                }
                files.append(("source_animation", _upload_part(args.animation_file, label="animation file")))
                files.extend(("reference_images", _upload_part(path, label="reference image")) for path in references)

            elif args.command == "one-click-upgrade-run":
                prompts = [str(prompt or "").strip() for prompt in args.variant_prompt]
                if not 1 <= len(prompts) <= 8:
                    raise ValueError("one-click upgrade requires 1 to 8 --variant-prompt values")
                if any(not prompt for prompt in prompts):
                    raise ValueError("--variant-prompt values must not be empty")
                if args.mode == "hd" and args.remove_bg_method == "advanced":
                    raise ValueError("HD one-click upgrade supports only none or standard background removal")
                endpoint = ONE_CLICK_UPGRADE_ENDPOINT
                workflow_id = "one_click_upgrade"
                slug_seed = prompts[0]
                generation_model = args.generation_model
                resolution = args.resolution
                data = {
                    "prompt_list": json.dumps(prompts, ensure_ascii=False),
                    "count": str(len(prompts)),
                    "mode": args.mode,
                    "remove_bg_method": args.remove_bg_method,
                    "generation_provider": (
                        "nanobanana" if generation_model == "nano-banana" else "image2"
                    ),
                    "model_name": (
                        NANO_BANANA_MODEL
                        if generation_model == "nano-banana"
                        else IMAGE_2_MODEL
                    ),
                    "image2_quality": {
                        "standard": "low",
                        "detailed": "medium",
                        "ultimate": "high",
                    }[getattr(args, "quality", "standard")],
                    "generation_speed": getattr(args, "generation_speed", "normal"),
                    "resolution": resolution,
                }
                files.append(("reference_image", _upload_part(args.reference_image, label="reference image")))

            elif args.command == "isometric-texture-run":
                references = list(args.reference_image or [])
                if not args.prompt.strip() and not args.preset.strip() and not args.texture_name and not references:
                    raise ValueError("isometric texture generation requires a prompt, preset, texture name, or reference image")
                endpoint = "/api/workflows/isometric_texture_gen/run"
                workflow_id = "isometric_texture_gen"
                slug_seed = args.prompt or args.preset or "isometric-texture"
                data = {
                    "prompt": args.prompt,
                    "template": args.preset,
                    "texture_names": ",".join(list(args.texture_name or [])),
                    "self_loop": "true" if args.self_loop else "false",
                }
                files.extend(("reference_files", _upload_part(path, label="reference image")) for path in references)

            elif args.command == "isometric-tileset-run":
                endpoint = "/api/workflows/isometric_tileset_gen/run"
                workflow_id = "isometric_tileset_gen"
                slug_seed = args.prompt or "isometric-tileset"
                data = {
                    "prompt": args.prompt,
                    "terrain_mode": args.terrain_mode,
                    "single_terrain_region": args.single_terrain_region,
                    "single_terrain_show_base_color": "true" if args.show_base_color else "false",
                    "remove_bg_method": args.remove_bg_method if args.terrain_mode == "single" else "none",
                    "foreground_color": args.foreground_color,
                    "background_color": args.background_color,
                    "terrain_color": args.terrain_color,
                }
                if args.foreground_texture:
                    files.append(("foreground_texture", _upload_part(args.foreground_texture, label="foreground texture")))
                if args.background_texture:
                    files.append(("background_texture", _upload_part(args.background_texture, label="background texture")))

            elif args.command == "side-scrolling-map-run":
                endpoint = "/api/workflows/side_scrolling_map_gen/run"
                workflow_id = "side_scrolling_map_gen"
                slug_seed = args.midground
                data = {
                    "midground_input": args.midground,
                    "background_input": args.background,
                    "foreground_input": args.foreground,
                    "mode": "full",
                    "remove_bg_method": args.remove_bg_method,
                    "resolution": "1K",
                    "aspect_ratio": "16:9",
                    "loop_midground": "true" if args.loop_midground else "false",
                    "loop_background": "true" if args.loop_background else "false",
                    "loop_foreground": "true" if args.loop_foreground else "false",
                    "generation_speed": getattr(args, "generation_speed", "normal"),
                }

            elif args.command == "hd-side-scrolling-map-run":
                endpoint = "/api/workflows/hd_side_scrolling_map_gen/run"
                workflow_id = "hd_side_scrolling_map_gen"
                slug_seed = args.midground
                data = {
                    "midground_input": args.midground,
                    "background_input": args.background,
                    "foreground_input": args.foreground,
                    "mode": "full",
                    "resolution": "1K",
                    "aspect_ratio": "16:9",
                    "art_style": args.art_style,
                    "custom_art_style": args.custom_art_style,
                    "loop_midground": "true" if args.loop_midground else "false",
                    "loop_background": "true" if args.loop_background else "false",
                    "loop_foreground": "true" if args.loop_foreground else "false",
                    "generation_speed": getattr(args, "generation_speed", "normal"),
                }

            elif args.command == "pindou-run":
                references = list(args.reference_image or [])
                if args.mode == "pixel" and not args.source_image:
                    raise ValueError("pixel Pindou mode requires --source-image")
                if args.mode == "hd" and not args.prompt.strip() and not args.source_image and not references:
                    raise ValueError("HD Pindou mode requires --prompt, --source-image, or --reference-image")
                if args.mode == "pixel" and args.size_mode != "source":
                    raise ValueError("pixel Pindou mode uses the source size; pass --size-mode source")
                if args.mode == "hd" and args.size_mode == "source":
                    raise ValueError("HD Pindou mode requires 52, 78, 104, or custom size")
                if args.size_mode == "custom" and not (48 <= int(args.custom_size or 0) <= 128):
                    raise ValueError("custom Pindou size must be between 48 and 128")
                endpoint = "/api/workflows/pixel_gen_freesize/run"
                workflow_id = "pixel_gen_freesize"
                slug_seed = args.prompt or (Path(args.source_image).stem if args.source_image else "pindou")
                data = {
                    "mode": args.mode,
                    "prompt": args.prompt,
                    "size_mode": args.size_mode,
                    "generation_speed": "normal",
                }
                if args.custom_size is not None:
                    data["custom_size"] = str(args.custom_size)
                if args.source_image:
                    files.append(("source_image", _upload_part(args.source_image, label="Pindou source image")))
                files.extend(
                    ("reference_files", _upload_part(path, label="Pindou reference image"))
                    for path in references
                )

            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            submit_payload, final_payload = run_curated_workflow(
                api_base=args.api_base,
                api_key=args.api_key,
                endpoint=endpoint,
                label=args.command.removesuffix("-run"),
                data=data,
                files=files,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id=workflow_id,
                api_base=args.api_base,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload, workflow_id=workflow_id))
            return 0

        if args.command in {"pixel-gen-template-info", "large-pixel-template-info"}:
            payload = pixel_gen_template_info(
                api_base=args.api_base,
                api_key=args.api_key,
                workflow_id=(
                    PIXEL_GENERAL_WORKFLOW_ID
                    if args.command == "large-pixel-template-info"
                    else ""
                ),
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={},
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_public_json(payload))
            return 0

        if args.command in {"large-pixel-gen-run", "pixel-universal-gen-run"}:
            references = list(args.reference_image or [])
            template_config: dict[str, Any] = {}
            if args.remove_bg_method:
                template_config["remove_bg_method"] = args.remove_bg_method

            if args.command == "large-pixel-gen-run":
                template_name = args.template_name
                template_config["generation_speed"] = getattr(
                    args,
                    "generation_speed",
                    "normal",
                )
                validate_pixel_general_template(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    template_name=template_name,
                    timeout=args.timeout,
                    verify=verify,
                )
            else:
                universal_aspect_ratio = getattr(args, "aspect_ratio", "4:3")
                template_name, request_aspect_ratio = PIXEL_UNIVERSAL_ASPECT_CONFIG[universal_aspect_ratio]
                if args.view == "top-down":
                    if universal_aspect_ratio != "4:3":
                        raise ValueError("--view top-down is available only with --aspect-ratio 4:3")
                    template_config["direction"] = "top-down"
                template_config["generation_speed"] = getattr(
                    args,
                    "generation_speed",
                    "normal",
                )

            predicted_output_dir = _predict_saved_dir(effective_output_dir, args.requirement)
            print(f"[INFO] planned_output_dir={predicted_output_dir}")
            submit_payload, final_payload = run_pixel_gen(
                api_base=args.api_base,
                api_key=args.api_key,
                template_name=template_name,
                requirement=args.requirement,
                template_config=template_config,
                aspect_ratio=(request_aspect_ratio if args.command == "pixel-universal-gen-run" else "1:1"),
                reference_file=references[0] if references else "",
                reference_files=references[1:],
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, _downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=args.requirement,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id=PIXEL_GENERAL_WORKFLOW_ID,
                api_base=args.api_base,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "pixel-gen-submit":
            template_config = _parse_json_arg(args.template_config, name="template_config")
            template_config.update(
                {
                    "generation_speed": "normal",
                    "remove_bg_method": args.remove_bg_method,
                }
            )
            if args.direction:
                template_config["direction"] = args.direction
            payload = submit_pixel_gen(
                api_base=args.api_base,
                api_key=args.api_key,
                template_name=args.template_name,
                requirement=args.requirement,
                template_config=template_config,
                job_name=args.job_name,
                aspect_ratio=args.aspect_ratio,
                reference_file=args.reference_file,
                reference_files=list(args.reference_files or []),
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={
                    "template_name": args.template_name,
                    "requirement": args.requirement,
                    "template_config": template_config,
                    "job_name": args.job_name,
                    "aspect_ratio": args.aspect_ratio,
                    "reference_file": args.reference_file,
                    "reference_files": list(args.reference_files or []),
                },
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command in {"pixel-gen-run", "pixel-asset-pack-run"}:
            template_config = _parse_json_arg(args.template_config, name="template_config")
            template_config.update(
                {
                    "generation_speed": "normal",
                    "remove_bg_method": args.remove_bg_method,
                }
            )
            if args.direction:
                template_config["direction"] = args.direction
            if args.command == "pixel-asset-pack-run":
                template_config["viewpoint"] = args.viewpoint
                template_config["resolution"] = args.resolution
            request_payload = {
                "template_name": args.template_name,
                "requirement": args.requirement,
                "template_config": template_config,
                "job_name": args.job_name,
                "aspect_ratio": args.aspect_ratio,
                "reference_file": args.reference_file,
                "reference_files": list(args.reference_files or []),
            }
            predicted_output_dir = _predict_saved_dir(effective_output_dir, args.job_name or args.requirement)
            print(f"[INFO] planned_output_dir={predicted_output_dir}")
            submit_payload = submit_pixel_gen(
                api_base=args.api_base,
                api_key=args.api_key,
                template_name=args.template_name,
                requirement=args.requirement,
                template_config=template_config,
                job_name=args.job_name,
                aspect_ratio=args.aspect_ratio,
                reference_file=args.reference_file,
                reference_files=list(args.reference_files or []),
                timeout=args.timeout,
                verify=verify,
            )
            api_job_id = str(submit_payload.get("api_job_id") or "").strip()
            if not api_job_id:
                raise RuntimeError("pixel-gen submit response missing api_job_id")
            print(f"[INFO] submitted api_job_id={api_job_id}")
            print("[INFO] waiting_for_completion")
            final_payload = wait_pixel_gen_job(
                api_base=args.api_base,
                api_key=args.api_key,
                api_job_id=api_job_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=args.job_name or args.requirement,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="pixel_gen",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "pixel-gen-poll":
            payload = wait_pixel_gen_job(
                api_base=args.api_base,
                api_key=args.api_key,
                api_job_id=args.api_job_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            downloads: list[dict[str, Any]] = []
            effective_poll_output_dir = Path(str(effective_output_dir)).expanduser()
            if str(payload.get("status") or "").strip().lower() == "success":
                effective_poll_output_dir, downloads = _save_run_outputs(
                    output_root=str(effective_output_dir),
                    slug_seed=args.api_job_id,
                    submit_payload={"api_job_id": args.api_job_id},
                    final_payload=payload,
                    timeout=args.timeout,
                    verify=verify,
                    api_key=args.api_key,
                    no_download=args.no_download,
                    workflow_id="pixel_gen",
                    api_base=args.api_base,
                )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"api_job_id": args.api_job_id},
                response_payload=payload,
                downloads=downloads,
                effective_output_dir=str(effective_poll_output_dir),
            )
            if downloads:
                print(f"[INFO] saved_dir={effective_poll_output_dir}")
            print(_format_json_for_display(payload))
            return _command_exit_code(
                0 if str(payload.get("status") or "").strip().lower() == "success" else 1
            )

        if args.command == "pixel-gen-history":
            payload = pixel_gen_history(
                api_base=args.api_base,
                api_key=args.api_key,
                limit=args.limit,
                offset=args.offset,
                status=args.status,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"limit": args.limit, "offset": args.offset, "status": args.status},
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "pixel-gen-download":
            path = pixel_gen_download(
                api_base=args.api_base,
                api_key=args.api_key,
                api_job_id=args.api_job_id,
                output_dir=args.output_dir or str(effective_output_dir),
                output_index=args.output_index,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"api_job_id": args.api_job_id, "output_dir": args.output_dir, "output_index": args.output_index},
                response_payload={"downloaded_path": str(path)},
                downloads=[{"type": "explicit_download", "path": str(path)}],
                effective_output_dir=str(path.parent),
            )
            print(f"[INFO] downloaded={path}")
            return 0

        if args.command == "pixel-gen-cancel":
            payload = pixel_gen_cancel(
                api_base=args.api_base,
                api_key=args.api_key,
                api_job_id=args.api_job_id,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"api_job_id": args.api_job_id},
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "hd-gen-template-info":
            payload = hd_gen_template_info(
                api_base=args.api_base,
                api_key=args.api_key,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={},
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_public_json(payload))
            return 0

        if args.command == "hd-gen-submit":
            template_config = _parse_json_arg(args.template_config, name="template_config")
            if args.direction:
                template_config["direction"] = args.direction
            request_payload = {
                "template_name": args.template_name,
                "requirement": args.requirement,
                "template_config": template_config,
                "job_name": args.job_name,
                "resolution": args.resolution,
                "aspect_ratio": args.aspect_ratio,
                "quality_mode": args.quality_mode,
                "remove_bg_method": args.remove_bg_method,
                "generation_model": args.generation_model,
                "generation_speed": "normal",
                "hd_mode": args.hd_mode,
                "reference_file": args.reference_file,
                "reference_files": list(args.reference_files or []),
                "project_id": args.project_id,
                "thread_id": args.thread_id,
            }
            payload = submit_hd_gen(
                api_base=args.api_base,
                api_key=args.api_key,
                template_name=args.template_name,
                requirement=args.requirement,
                template_config=template_config,
                job_name=args.job_name,
                resolution=args.resolution,
                aspect_ratio=args.aspect_ratio,
                quality_mode=args.quality_mode,
                remove_bg_method=args.remove_bg_method,
                generation_model=args.generation_model,
                generation_speed=args.generation_speed,
                hd_mode=args.hd_mode,
                reference_file=args.reference_file,
                reference_files=list(args.reference_files or []),
                project_id=args.project_id,
                thread_id=args.thread_id,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "hd-gen-run":
            template_config = _parse_json_arg(args.template_config, name="template_config")
            if args.direction:
                template_config["direction"] = args.direction
            slug_seed = args.job_name or args.requirement
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            request_payload = {
                "template_name": args.template_name,
                "requirement": args.requirement,
                "template_config": template_config,
                "job_name": args.job_name,
                "resolution": args.resolution,
                "aspect_ratio": args.aspect_ratio,
                "quality_mode": args.quality_mode,
                "remove_bg_method": args.remove_bg_method,
                "generation_model": args.generation_model,
                "generation_speed": "normal",
                "hd_mode": args.hd_mode,
                "reference_file": args.reference_file,
                "reference_files": list(args.reference_files or []),
                "project_id": args.project_id,
                "thread_id": args.thread_id,
            }
            submit_payload, final_payload = run_hd_gen(
                api_base=args.api_base,
                api_key=args.api_key,
                template_name=args.template_name,
                requirement=args.requirement,
                template_config=template_config,
                job_name=args.job_name,
                resolution=args.resolution,
                aspect_ratio=args.aspect_ratio,
                quality_mode=args.quality_mode,
                remove_bg_method=args.remove_bg_method,
                generation_model=args.generation_model,
                generation_speed=args.generation_speed,
                hd_mode=args.hd_mode,
                reference_file=args.reference_file,
                reference_files=list(args.reference_files or []),
                project_id=args.project_id,
                thread_id=args.thread_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="hd_gen",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "hd-gen-poll":
            payload = wait_hd_gen_job(
                api_base=args.api_base,
                api_key=args.api_key,
                api_job_id=args.api_job_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            downloads: list[dict[str, Any]] = []
            effective_poll_output_dir = Path(str(effective_output_dir)).expanduser()
            if str(payload.get("status") or "").strip().lower() == "success":
                effective_poll_output_dir, downloads = _save_run_outputs(
                    output_root=str(effective_output_dir),
                    slug_seed=args.api_job_id,
                    submit_payload={"api_job_id": args.api_job_id},
                    final_payload=payload,
                    timeout=args.timeout,
                    verify=verify,
                    api_key=args.api_key,
                    no_download=args.no_download,
                    workflow_id="hd_gen",
                    api_base=args.api_base,
                )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"api_job_id": args.api_job_id},
                response_payload=payload,
                downloads=downloads,
                effective_output_dir=str(effective_poll_output_dir),
            )
            if downloads:
                print(f"[INFO] saved_dir={effective_poll_output_dir}")
            print(_format_json_for_display(payload))
            return _command_exit_code(
                0 if str(payload.get("status") or "").strip().lower() == "success" else 1
            )

        if args.command == "hd-gen-history":
            payload = hd_gen_history(
                api_base=args.api_base,
                api_key=args.api_key,
                limit=args.limit,
                offset=args.offset,
                status=args.status,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"limit": args.limit, "offset": args.offset, "status": args.status},
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "hd-gen-download":
            path = hd_gen_download(
                api_base=args.api_base,
                api_key=args.api_key,
                api_job_id=args.api_job_id,
                output_dir=args.output_dir or str(effective_output_dir),
                output_index=args.output_index,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"api_job_id": args.api_job_id, "output_index": args.output_index},
                response_payload={"downloaded_path": str(path)},
                downloads=[{"type": "explicit_download", "path": str(path)}],
                effective_output_dir=str(path.parent),
            )
            print(f"[INFO] downloaded={path}")
            return 0

        if args.command == "hd-gen-cancel":
            payload = hd_gen_cancel(
                api_base=args.api_base,
                api_key=args.api_key,
                api_job_id=args.api_job_id,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"api_job_id": args.api_job_id},
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "remove-background-submit":
            payload = submit_remove_background(
                api_base=args.api_base,
                api_key=args.api_key,
                image_file=args.image_file,
                mode=args.mode,
                quality=args.quality,
                source_background_color=args.source_background_color,
                remove_bg_batch_size=args.remove_bg_batch_size,
                preserve_translucency=args.preserve_translucency,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={
                    "image_file": args.image_file,
                    "mode": args.mode,
                    "quality": args.quality,
                    "source_background_color": args.source_background_color,
                    "remove_bg_batch_size": args.remove_bg_batch_size,
                    "preserve_translucency": args.preserve_translucency,
                },
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "remove-background-run":
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, Path(args.image_file).stem)}")
            submit_payload, final_payload = run_remove_background(
                api_base=args.api_base,
                api_key=args.api_key,
                image_file=args.image_file,
                mode=args.mode,
                quality=args.quality,
                source_background_color=args.source_background_color,
                remove_bg_batch_size=args.remove_bg_batch_size,
                preserve_translucency=args.preserve_translucency,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=Path(args.image_file).stem,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="remove_background",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={
                    "image_file": args.image_file,
                    "mode": args.mode,
                    "quality": args.quality,
                    "source_background_color": args.source_background_color,
                    "remove_bg_batch_size": args.remove_bg_batch_size,
                    "preserve_translucency": args.preserve_translucency,
                },
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "pixelate-submit":
            payload = submit_pixelate(
                api_base=args.api_base,
                api_key=args.api_key,
                image_file=args.image_file,
                pixel_size=args.pixel_size,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"image_file": args.image_file},
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "pixelate-run":
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, Path(args.image_file).stem)}")
            submit_payload, final_payload = run_pixelate(
                api_base=args.api_base,
                api_key=args.api_key,
                image_file=args.image_file,
                pixel_size=args.pixel_size,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=Path(args.image_file).stem,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="pixelate",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"image_file": args.image_file},
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "normal-map-run":
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, Path(args.image_file).stem)}")
            submit_payload = submit_normal_map(
                api_base=args.api_base,
                api_key=args.api_key,
                image_file=args.image_file,
                style_mode=args.style_mode,
                project_id=args.project_id,
                client_operation_id=args.client_operation_id,
                timeout=args.timeout,
                verify=verify,
            )
            final_payload = wait_submitted_workflow_job(
                api_base=args.api_base, submit_payload=submit_payload, label="normal-map",
                api_key=args.api_key,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            request_payload = {"image_file": args.image_file, "style_mode": args.style_mode}
            if str(final_payload.get("status") or "").strip().lower() != "success":
                _write_meta(
                    run_dir=run_dir,
                    started_at=started_at,
                    finished_at=datetime.now().isoformat(timespec="seconds"),
                    args=args,
                    request_payload=request_payload,
                    response_payload={"submit": submit_payload, "final": final_payload},
                    downloads=[],
                    effective_output_dir=str(effective_output_dir),
                )
                print(_format_json_for_display(final_payload))
                print(
                    "[HINT] AI normal map failed (alignment check or generation); credits are refunded "
                    "automatically. Use the free local mode: python3 <skill-dir>/scripts/normal-map.py "
                    "<image.png> --output <normal.png>",
                    file=sys.stderr,
                )
                return _command_exit_code(1)
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=Path(args.image_file).stem,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="normal_map",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "self-loop-submit":
            self_loop_variant = getattr(args, "variant", "horizontal")
            self_loop_mode = getattr(args, "mode", "") or (
                "full" if self_loop_variant == "four-way" else "basic"
            )
            self_loop_direction = getattr(args, "direction", "") or (
                "vertical" if self_loop_variant == "vertical" else "horizontal"
            )
            payload = submit_pixel_gen_self_loop(
                api_base=args.api_base,
                api_key=args.api_key,
                image_file=args.image_file,
                job_name=args.job_name,
                resolution=args.resolution,
                mode=self_loop_mode,
                direction=self_loop_direction,
                generation_speed=getattr(args, "generation_speed", "normal"),
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={
                    "image_file": args.image_file,
                    "variant": self_loop_variant,
                    "mode": self_loop_mode,
                    "direction": self_loop_direction,
                    "generation_speed": getattr(args, "generation_speed", "normal"),
                },
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "self-loop-run":
            self_loop_variant = getattr(args, "variant", "horizontal")
            self_loop_mode = getattr(args, "mode", "") or (
                "full" if self_loop_variant == "four-way" else "basic"
            )
            self_loop_direction = getattr(args, "direction", "") or (
                "vertical" if self_loop_variant == "vertical" else "horizontal"
            )
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, args.job_name or Path(args.image_file).stem)}")
            submit_payload, final_payload = run_pixel_gen_self_loop(
                api_base=args.api_base,
                api_key=args.api_key,
                image_file=args.image_file,
                job_name=args.job_name,
                resolution=args.resolution,
                mode=self_loop_mode,
                direction=self_loop_direction,
                generation_speed=getattr(args, "generation_speed", "normal"),
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=args.job_name or Path(args.image_file).stem,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="pixel_gen_self_loop",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={
                    "image_file": args.image_file,
                    "mode": args.mode,
                    "direction": args.direction,
                },
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command in {"sound-submit", "sfx-submit", "sound-effect-submit"}:
            request_payload = {
                "prompt": args.prompt,
                "duration": args.duration,
                "loop": args.loop,
                "sound_pack": args.sound_pack,
                "variants": args.variants,
                "count": args.count,
                "language": args.language,
                "temperature": args.temperature,
                "normalize": args.normalize,
            }
            payload = submit_sound_effect_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                duration=args.duration,
                loop=args.loop,
                sound_pack=args.sound_pack,
                variants=args.variants,
                count=args.count,
                language=args.language,
                temperature=args.temperature,
                normalize=args.normalize,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command in {"sound-run", "sfx-run", "sound-effect-run"}:
            slug_seed = args.prompt
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            request_payload = {
                "prompt": args.prompt,
                "duration": args.duration,
                "loop": args.loop,
                "sound_pack": args.sound_pack,
                "variants": args.variants,
                "count": args.count,
                "language": args.language,
                "temperature": args.temperature,
                "normalize": args.normalize,
            }
            submit_payload, final_payload = run_sound_effect_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                duration=args.duration,
                loop=args.loop,
                sound_pack=args.sound_pack,
                variants=args.variants,
                count=args.count,
                language=args.language,
                temperature=args.temperature,
                normalize=args.normalize,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="elevenlabs_generator",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command in {
            "sound-poll",
            "sfx-poll",
            "sound-effect-poll",
            "texture-gen-poll",
            "tileset-gen-poll",
        } or args.command in MAP_WORKFLOW_POLL_COMMANDS or args.command in CHARACTER_MULTI_VIEW_POLL_COMMANDS or args.command in UI_GEN_POLL_COMMANDS:
            payload = wait_submitted_workflow_job(
                api_base=args.api_base,
                api_key=args.api_key,
                submit_payload={"job_id": args.api_job_id},
                label=args.command,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            downloads: list[dict[str, Any]] = []
            poll_workflow_id = {
                "sound-poll": "elevenlabs_generator",
                "sfx-poll": "elevenlabs_generator",
                "sound-effect-poll": "elevenlabs_generator",
                "texture-gen-poll": "texture_gen",
                "tileset-gen-poll": "tileset_gen",
            }.get(args.command, "")
            if args.command in MAP_WORKFLOW_POLL_COMMANDS:
                poll_workflow_id = MAP_WORKFLOW_COMMANDS[args.command]
            elif args.command in CHARACTER_MULTI_VIEW_POLL_COMMANDS:
                poll_workflow_id = "character_multi_view_generator"
            elif args.command in UI_GEN_POLL_COMMANDS:
                poll_workflow_id = "general_ui_gen"
            effective_poll_output_dir = Path(str(effective_output_dir)).expanduser()
            if str(payload.get("status") or "").strip().lower() == "success":
                effective_poll_output_dir, downloads = _save_run_outputs(
                    output_root=str(effective_output_dir),
                    slug_seed=args.api_job_id,
                    submit_payload={"api_job_id": args.api_job_id},
                    final_payload=payload,
                    timeout=args.timeout,
                    verify=verify,
                    api_key=args.api_key,
                    no_download=args.no_download,
                    workflow_id=poll_workflow_id,
                    api_base=args.api_base,
                )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"api_job_id": args.api_job_id},
                response_payload=payload,
                downloads=downloads,
                effective_output_dir=str(effective_poll_output_dir),
            )
            if downloads:
                print(f"[INFO] saved_dir={effective_poll_output_dir}")
            print(_format_json_for_display(payload))
            return _command_exit_code(
                0 if str(payload.get("status") or "").strip().lower() == "success" else 1
            )

        if args.command in CHARACTER_MULTI_VIEW_SUBMIT_COMMANDS:
            request_payload = {
                "reference_image": args.reference_image,
                "mode": args.mode,
                "canvas_resolution": args.canvas_resolution,
                "generation_speed": getattr(args, "generation_speed", "normal"),
                "orientation": getattr(args, "orientation", "纵版"),
                "direction_mode": args.direction_mode,
                "aspect_ratio": args.aspect_ratio,
                "remove_bg_method": args.remove_bg_method,
                "extra_constraint": args.extra_constraint,
                "output_size": args.output_size,
                "project_id": args.project_id,
                "thread_id": args.thread_id,
            }
            payload = submit_character_multi_view_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                reference_image=args.reference_image,
                mode=args.mode,
                canvas_resolution=args.canvas_resolution,
                generation_speed=getattr(args, "generation_speed", "normal"),
                orientation=getattr(args, "orientation", "纵版"),
                direction_mode=args.direction_mode,
                aspect_ratio=args.aspect_ratio,
                remove_bg_method=args.remove_bg_method,
                extra_constraint=args.extra_constraint,
                output_size=args.output_size,
                project_id=args.project_id,
                thread_id=args.thread_id,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command in CHARACTER_MULTI_VIEW_RUN_COMMANDS:
            slug_seed = f"{Path(args.reference_image).stem}_{args.mode}_multi_view"
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            request_payload = {
                "reference_image": args.reference_image,
                "mode": args.mode,
                "canvas_resolution": args.canvas_resolution,
                "generation_speed": getattr(args, "generation_speed", "normal"),
                "orientation": getattr(args, "orientation", "纵版"),
                "direction_mode": args.direction_mode,
                "aspect_ratio": args.aspect_ratio,
                "remove_bg_method": args.remove_bg_method,
                "extra_constraint": args.extra_constraint,
                "output_size": args.output_size,
                "project_id": args.project_id,
                "thread_id": args.thread_id,
            }
            submit_payload, final_payload = run_character_multi_view_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                reference_image=args.reference_image,
                mode=args.mode,
                canvas_resolution=args.canvas_resolution,
                generation_speed=getattr(args, "generation_speed", "normal"),
                orientation=getattr(args, "orientation", "纵版"),
                direction_mode=args.direction_mode,
                aspect_ratio=args.aspect_ratio,
                remove_bg_method=args.remove_bg_method,
                extra_constraint=args.extra_constraint,
                output_size=args.output_size,
                project_id=args.project_id,
                thread_id=args.thread_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="character_multi_view_generator",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "texture-gen-submit":
            request_payload = {
                "prompt": args.prompt,
                "self_loop": args.self_loop,
                "project_id": args.project_id,
                "thread_id": args.thread_id,
            }
            payload = submit_texture_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                self_loop=args.self_loop,
                project_id=args.project_id,
                thread_id=args.thread_id,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "texture-gen-run":
            slug_seed = args.prompt or "texture"
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            request_payload = {
                "prompt": args.prompt,
                "self_loop": args.self_loop,
                "project_id": args.project_id,
                "thread_id": args.thread_id,
            }
            submit_payload, final_payload = run_texture_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                self_loop=args.self_loop,
                project_id=args.project_id,
                thread_id=args.thread_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="texture_gen",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "tileset-gen-submit":
            request_payload = {
                "prompt": args.prompt,
                "terrain_mode": args.terrain_mode,
                "tileset_template": args.tileset_template,
                "foreground_texture": args.foreground_texture,
                "background_texture": args.background_texture,
                "remove_bg_method": args.remove_bg_method,
                "project_id": args.project_id,
                "thread_id": args.thread_id,
            }
            payload = submit_tileset_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                terrain_mode=args.terrain_mode,
                tileset_template=args.tileset_template,
                foreground_texture=args.foreground_texture,
                background_texture=args.background_texture,
                remove_bg_method=args.remove_bg_method,
                project_id=args.project_id,
                thread_id=args.thread_id,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "tileset-gen-run":
            slug_seed = args.prompt or "tileset"
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            request_payload = {
                "prompt": args.prompt,
                "terrain_mode": args.terrain_mode,
                "tileset_template": args.tileset_template,
                "foreground_texture": args.foreground_texture,
                "background_texture": args.background_texture,
                "remove_bg_method": args.remove_bg_method,
                "project_id": args.project_id,
                "thread_id": args.thread_id,
            }
            submit_payload, final_payload = run_tileset_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                terrain_mode=args.terrain_mode,
                tileset_template=args.tileset_template,
                foreground_texture=args.foreground_texture,
                background_texture=args.background_texture,
                remove_bg_method=args.remove_bg_method,
                project_id=args.project_id,
                thread_id=args.thread_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="tileset_gen",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command in UI_GEN_SUBMIT_COMMANDS:
            reference_images = list(args.reference_image or [])
            request_payload = {
                "prompt": args.prompt,
                "reference_images": reference_images,
                "resolution": args.resolution,
                "aspect_ratio": args.aspect_ratio,
                "quality": args.quality,
                "remove_bg_method": args.remove_bg_method,
                "generation_mode": args.generation_mode,
                "generation_model": args.generation_model,
                "generation_speed": "normal",
                "background_color": args.background_color,
                "remove_background": args.remove_background,
                "split_components": args.split_components,
            }
            payload = submit_ui_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                reference_images=reference_images,
                resolution=args.resolution,
                aspect_ratio=args.aspect_ratio,
                quality=args.quality,
                remove_bg_method=args.remove_bg_method,
                generation_mode=args.generation_mode,
                generation_model=args.generation_model,
                generation_speed=args.generation_speed,
                background_color=args.background_color,
                remove_background=args.remove_background,
                split_components=args.split_components,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command in UI_GEN_RUN_COMMANDS:
            reference_images = list(args.reference_image or [])
            slug_seed = args.prompt or "ui-gen"
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            request_payload = {
                "prompt": args.prompt,
                "reference_images": reference_images,
                "resolution": args.resolution,
                "aspect_ratio": args.aspect_ratio,
                "quality": args.quality,
                "remove_bg_method": args.remove_bg_method,
                "generation_mode": args.generation_mode,
                "generation_model": args.generation_model,
                "generation_speed": "normal",
                "background_color": args.background_color,
                "remove_background": args.remove_background,
                "split_components": args.split_components,
            }
            submit_payload, final_payload = run_ui_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                reference_images=reference_images,
                resolution=args.resolution,
                aspect_ratio=args.aspect_ratio,
                quality=args.quality,
                remove_bg_method=args.remove_bg_method,
                generation_mode=args.generation_mode,
                generation_model=args.generation_model,
                generation_speed=args.generation_speed,
                background_color=args.background_color,
                remove_background=args.remove_background,
                split_components=args.split_components,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="general_ui_gen",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command in MAP_WORKFLOW_COMMANDS and args.command not in MAP_WORKFLOW_POLL_COMMANDS:
            workflow_id = MAP_WORKFLOW_COMMANDS[args.command]
            reference_images = list(getattr(args, "reference_image", []) or [])
            project_id = getattr(args, "project_id", None)
            thread_id = getattr(args, "thread_id", None)
            generation_speed = getattr(args, "generation_speed", "normal")
            similar_tiles = getattr(args, "similar_tiles", workflow_id != "pixel_isometric_gen")
            tile_only = bool(getattr(args, "tile_only", False))
            request_payload = {
                "workflow_id": workflow_id,
                "prompt": args.prompt,
                "reference_images": reference_images,
                "mode": args.mode,
                "remove_bg_method": getattr(args, "remove_bg_method", ""),
                "template": getattr(args, "template", ""),
                "style_name": getattr(args, "style_name", ""),
                "style_description": getattr(args, "style_description", ""),
                "generation_speed": "normal",
                "similar_tiles": similar_tiles,
                "tile_only": tile_only,
                "generation_model": getattr(args, "generation_model", "nano-banana"),
                "quality": getattr(args, "quality", "standard"),
                "project_id": project_id,
                "thread_id": thread_id,
            }
            if args.command.endswith("-submit"):
                payload = submit_map_workflow(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    workflow_id=workflow_id,
                    prompt=args.prompt,
                    reference_images=reference_images,
                    mode=args.mode,
                    remove_bg_method=getattr(args, "remove_bg_method", ""),
                    template=getattr(args, "template", ""),
                    style_name=getattr(args, "style_name", ""),
                    style_description=getattr(args, "style_description", ""),
                    generation_speed=generation_speed,
                    similar_tiles=similar_tiles,
                    tile_only=tile_only,
                    generation_model=getattr(args, "generation_model", "nano-banana"),
                    quality=getattr(args, "quality", "standard"),
                    project_id=project_id,
                    thread_id=thread_id,
                    timeout=args.timeout,
                    verify=verify,
                )
                _write_meta(
                    run_dir=run_dir,
                    started_at=started_at,
                    finished_at=datetime.now().isoformat(timespec="seconds"),
                    args=args,
                    request_payload=request_payload,
                    response_payload=payload,
                    downloads=[],
                    effective_output_dir=str(effective_output_dir),
                )
                print(_format_json_for_display(payload))
                return 0

            slug_seed = args.prompt or workflow_id
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            submit_payload, final_payload = run_map_workflow(
                api_base=args.api_base,
                api_key=args.api_key,
                workflow_id=workflow_id,
                label=args.command.removesuffix("-run"),
                prompt=args.prompt,
                reference_images=reference_images,
                mode=args.mode,
                remove_bg_method=getattr(args, "remove_bg_method", ""),
                template=getattr(args, "template", ""),
                style_name=getattr(args, "style_name", ""),
                style_description=getattr(args, "style_description", ""),
                generation_speed=generation_speed,
                similar_tiles=similar_tiles,
                tile_only=tile_only,
                generation_model=getattr(args, "generation_model", "nano-banana"),
                quality=getattr(args, "quality", "standard"),
                project_id=project_id,
                thread_id=thread_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id=workflow_id,
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(
                _format_public_json(
                    _local_run_summary(
                        submit_payload=submit_payload,
                        final_payload=final_payload,
                        downloads=downloads,
                    )
                )
            )
            return 0

        if args.command == "music-submit":
            audio_generate = True
            demo = args.output_mode == "demo"
            request_payload = {
                "prompt": args.prompt,
                "audio_generate": audio_generate,
                "demo": demo,
                "reference_images": list(args.reference_image or []),
            }
            payload = submit_music_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                audio_generate=audio_generate,
                demo=demo,
                reference_images=list(args.reference_image or []),
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "music-run":
            audio_generate = True
            demo = args.output_mode == "demo"
            slug_seed = args.prompt or (Path(args.reference_image[0]).stem if args.reference_image else "music")
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            request_payload = {
                "prompt": args.prompt,
                "audio_generate": audio_generate,
                "demo": demo,
                "reference_images": list(args.reference_image or []),
            }
            submit_payload, final_payload = run_music_generator(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                audio_generate=audio_generate,
                demo=demo,
                reference_images=list(args.reference_image or []),
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="music_generator",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "music-poll":
            payload = wait_submitted_workflow_job(
                api_base=args.api_base,
                api_key=args.api_key,
                submit_payload={"job_id": args.api_job_id},
                label="music",
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            downloads: list[dict[str, Any]] = []
            effective_poll_output_dir = Path(str(effective_output_dir)).expanduser()
            if str(payload.get("status") or "").strip().lower() == "success":
                effective_poll_output_dir, downloads = _save_run_outputs(
                    output_root=str(effective_output_dir),
                    slug_seed=args.api_job_id,
                    submit_payload={"api_job_id": args.api_job_id},
                    final_payload=payload,
                    timeout=args.timeout,
                    verify=verify,
                    api_key=args.api_key,
                    no_download=args.no_download,
                    workflow_id="music_generator",
                    api_base=args.api_base,
                )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"api_job_id": args.api_job_id},
                response_payload=payload,
                downloads=downloads,
                effective_output_dir=str(effective_poll_output_dir),
            )
            if downloads:
                print(f"[INFO] saved_dir={effective_poll_output_dir}")
            print(_format_json_for_display(payload))
            return _command_exit_code(
                0 if str(payload.get("status") or "").strip().lower() == "success" else 1
            )

        if args.command == "tts-run":
            project_id = str(args.project_id or "").strip()
            thread_id = str(args.thread_id or "").strip()
            if thread_id and not project_id:
                raise ValueError("--thread-id requires --project-id")
            reference_audios = [str(value or "").strip() for value in args.reference_audios if str(value or "").strip()]
            clone_mode = bool(reference_audios)
            language = resolve_meowa_tts_language(args.language, clone=clone_mode)
            if clone_mode and args.voice != MEOWA_TTS_DEFAULT_VOICE_DESCRIPTION:
                raise ValueError("--voice cannot be combined with --reference-audio; choose one voice source")
            if clone_mode and args.optimize_prompt:
                raise ValueError("--optimize-prompt only applies to voice description mode (without --reference-audio)")
            if not clone_mode and (
                args.emotion != MEOWA_VOICE_CLONE_DEFAULT_EMOTION
                or args.emotion_intensity != MEOWA_VOICE_CLONE_DEFAULT_EMOTION_INTENSITY
            ):
                raise ValueError("--emotion and --emotion-intensity only apply with --reference-audio")
            clone_emotion = normalize_meowa_voice_clone_emotion(args.emotion) if clone_mode else MEOWA_VOICE_CLONE_DEFAULT_EMOTION
            clone_emotion_intensity = (
                normalize_meowa_voice_clone_emotion_intensity(args.emotion_intensity)
                if clone_mode
                else MEOWA_VOICE_CLONE_DEFAULT_EMOTION_INTENSITY
            )
            tts_text = args.text
            tts_voice = args.voice
            if args.optimize_prompt:
                polished = prepare_meowa_tts_prompt(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    text=tts_text,
                    voice_hint=tts_voice,
                    language=language,
                    timeout=args.timeout,
                    verify=verify,
                )
                tts_text, tts_voice = polished["text"], polished["voice_description"]
                print(f"[INFO] polished_text={tts_text}")
                print(f"[INFO] voice_description={tts_voice}")
            if not project_id:
                project_id = _create_game_design_project(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    title=str(args.project_title or "Speech").strip() or "Speech",
                    timeout=args.timeout,
                    verify=verify,
                )
                print(f"[INFO] created project_id={project_id}")
            slug_seed = args.text
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            if clone_mode:
                request_payload = {
                    "text": args.text,
                    "language": language,
                    "emotion": clone_emotion,
                    "emotion_intensity": clone_emotion_intensity,
                    "reference_audios": reference_audios,
                    "project_id": project_id,
                    "thread_id": thread_id or None,
                }
                submit_payload, final_payload = run_meowa_voice_clone(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    text=args.text,
                    reference_audios=reference_audios,
                    project_id=project_id,
                    thread_id=thread_id,
                    language=language,
                    emotion=clone_emotion,
                    emotion_intensity=clone_emotion_intensity,
                    timeout=args.timeout,
                    max_wait=args.max_wait,
                    poll_interval=args.poll_interval,
                    verify=verify,
                )
            else:
                request_payload = {
                    "text": tts_text,
                    "voice_description": tts_voice,
                    "language": language,
                    "project_id": project_id,
                    "thread_id": thread_id or None,
                    "optimize_prompt": args.optimize_prompt,
                }
                submit_payload, final_payload = run_meowa_tts(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    text=tts_text,
                    project_id=project_id,
                    thread_id=thread_id,
                    voice_description=tts_voice,
                    language=language,
                    timeout=args.timeout,
                    max_wait=args.max_wait,
                    poll_interval=args.poll_interval,
                    verify=verify,
                )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="meowa_tts",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "tts-poll":
            payload = wait_submitted_workflow_job(
                api_base=args.api_base,
                api_key=args.api_key,
                submit_payload={"job_id": args.api_job_id},
                label="tts",
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            downloads: list[dict[str, Any]] = []
            effective_poll_output_dir = Path(str(effective_output_dir)).expanduser()
            if str(payload.get("status") or "").strip().lower() == "success":
                effective_poll_output_dir, downloads = _save_run_outputs(
                    output_root=str(effective_output_dir),
                    slug_seed=args.api_job_id,
                    submit_payload={"api_job_id": args.api_job_id},
                    final_payload=payload,
                    timeout=args.timeout,
                    verify=verify,
                    api_key=args.api_key,
                    no_download=args.no_download,
                    workflow_id="meowa_tts",
                    api_base=args.api_base,
                )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"api_job_id": args.api_job_id},
                response_payload=payload,
                downloads=downloads,
                effective_output_dir=str(effective_poll_output_dir),
            )
            if downloads:
                print(f"[INFO] saved_dir={effective_poll_output_dir}")
            print(_format_json_for_display(payload))
            return _command_exit_code(
                0 if str(payload.get("status") or "").strip().lower() == "success" else 1
            )

        if args.command == "credits-balance":
            payload = get_credits_balance(
                api_base=args.api_base,
                api_key=args.api_key,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={},
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_public_json(_credits_balance_for_display(payload)))
            return 0

        if args.command == "free-credits":
            print(_format_public_json(get_free_credit_status(api_base=args.api_base, api_key=args.api_key,
                timeout=args.timeout, verify=verify)))
            return 0

        if args.command == "spine-editor-open":
            print(json.dumps(build_spine_editor_handoff(project_id=args.project_id, node_id=args.node_id), ensure_ascii=False))
            return 0

        if args.command == "spine-inspect":
            payload = inspect_uploaded_spine_package(
                api_base=args.api_base,
                api_key=args.api_key,
                project_id=args.project_id,
                package_path=args.source_spine_package,
                timeout=args.timeout,
                verify=verify,
            )
            print(_format_public_json(payload))
            return 0

        if args.command == "spine-edit-run":
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, args.prompt)}")
            submit_payload = submit_spine_part_edit(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                project_id=args.project_id,
                thread_id=args.thread_id,
                package_path=args.source_spine_package,
                selected_parts_path=args.selected_parts_json,
                client_operation_id=args.client_operation_id,
                display_name=args.display_name,
                reference_image=args.reference_image,
                generation_model=args.generation_model,
                resolution=args.resolution,
                quality=args.quality,
                timeout=args.timeout,
                verify=verify,
            )
            final_payload = wait_submitted_workflow_job(
                api_base=args.api_base,
                api_key=args.api_key,
                submit_payload=submit_payload,
                label="spine part edit",
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            if str(final_payload.get("status") or "").strip().lower() != "success":
                print(_format_json_for_display(final_payload))
                return _command_exit_code(1)
            job_id = str(
                final_payload.get("api_job_id")
                or final_payload.get("job_id")
                or submit_payload.get("job_id")
                or ""
            ).strip()
            if not job_id:
                raise SkillCompatibilityError("Spine edit response is missing its Job ID")
            output_dir, _downloads = save_spine_final_package(
                api_base=args.api_base,
                api_key=args.api_key,
                job_id=job_id,
                output_root=str(effective_output_dir),
                slug_seed=args.prompt,
                timeout=args.timeout,
                verify=verify,
                no_download=args.no_download,
                export_version=args.export_version,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "spine-replace-run":
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, args.display_name)}")
            submit_payload = submit_spine_part_replace(
                api_base=args.api_base,
                api_key=args.api_key,
                project_id=args.project_id,
                thread_id=args.thread_id,
                package_path=args.source_spine_package,
                selected_parts_path=args.selected_parts_json,
                replacement_image=args.replacement_image,
                client_operation_id=args.client_operation_id,
                display_name=args.display_name,
                skin_name=args.skin_name,
                scale_percent=args.scale_percent,
                offset_x_percent=args.offset_x_percent,
                offset_y_percent=args.offset_y_percent,
                rotation_degrees=args.rotation_degrees,
                remove_bg_method=args.remove_bg_method,
                timeout=args.timeout,
                verify=verify,
            )
            final_payload = wait_submitted_workflow_job(
                api_base=args.api_base,
                api_key=args.api_key,
                submit_payload=submit_payload,
                label="Spine part replacement",
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            if str(final_payload.get("status") or "").strip().lower() != "success":
                print(_format_json_for_display(final_payload))
                return _command_exit_code(1)
            job_id = str(
                final_payload.get("api_job_id")
                or final_payload.get("job_id")
                or submit_payload.get("job_id")
                or ""
            ).strip()
            if not job_id:
                raise SkillCompatibilityError("Spine replacement response is missing its Job ID")
            output_dir, _downloads = save_spine_final_package(
                api_base=args.api_base,
                api_key=args.api_key,
                job_id=job_id,
                output_root=str(effective_output_dir),
                slug_seed=args.display_name,
                timeout=args.timeout,
                verify=verify,
                no_download=args.no_download,
                export_version=args.export_version,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "spine-cleanup-run":
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, args.display_name)}")
            submit_payload = submit_spine_frame_cleanup(
                api_base=args.api_base,
                api_key=args.api_key,
                project_id=args.project_id,
                thread_id=args.thread_id,
                package_path=args.source_spine_package,
                client_operation_id=args.client_operation_id,
                display_name=args.display_name,
                skin_name=args.skin_name,
                timeout=args.timeout,
                verify=verify,
            )
            final_payload = wait_submitted_workflow_job(
                api_base=args.api_base,
                api_key=args.api_key,
                submit_payload=submit_payload,
                label="Spine frame cleanup",
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            if str(final_payload.get("status") or "").strip().lower() != "success":
                print(_format_json_for_display(final_payload))
                return _command_exit_code(1)
            job_id = str(
                final_payload.get("api_job_id")
                or final_payload.get("job_id")
                or submit_payload.get("job_id")
                or ""
            ).strip()
            if not job_id:
                raise SkillCompatibilityError("Spine cleanup response is missing its Job ID")
            output_dir, _downloads = save_spine_final_package(
                api_base=args.api_base,
                api_key=args.api_key,
                job_id=job_id,
                output_root=str(effective_output_dir),
                slug_seed=args.display_name,
                timeout=args.timeout,
                verify=verify,
                no_download=args.no_download,
                export_version=args.export_version,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "spine-reskin-run":
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, args.prompt)}")
            submit_payload = submit_spine_full_reskin(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                project_id=args.project_id,
                thread_id=args.thread_id,
                package_path=args.source_spine_package,
                client_operation_id=args.client_operation_id,
                display_name=args.display_name,
                skin_name=args.skin_name,
                reference_image=args.reference_image,
                generation_model=args.generation_model,
                resolution=args.resolution,
                quality=args.quality,
                timeout=args.timeout,
                verify=verify,
            )
            final_payload = wait_submitted_workflow_job(
                api_base=args.api_base,
                api_key=args.api_key,
                submit_payload=submit_payload,
                label="Spine full reskin",
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            if str(final_payload.get("status") or "").strip().lower() != "success":
                print(_format_json_for_display(final_payload))
                return _command_exit_code(1)
            job_id = str(
                final_payload.get("api_job_id")
                or final_payload.get("job_id")
                or submit_payload.get("job_id")
                or ""
            ).strip()
            if not job_id:
                raise SkillCompatibilityError("Spine reskin response is missing its Job ID")
            output_dir, _downloads = save_spine_final_package(
                api_base=args.api_base,
                api_key=args.api_key,
                job_id=job_id,
                output_root=str(effective_output_dir),
                slug_seed=args.prompt,
                timeout=args.timeout,
                verify=verify,
                no_download=args.no_download,
                export_version=args.export_version,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "spine-run":
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, args.prompt)}")
            project_id, thread_id, source_message_id = prepare_spine_submission_context(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                project_id=args.project_id,
                thread_id=args.thread_id,
                source_message_id=args.source_message_id,
                timeout=args.timeout,
                verify=verify,
            )
            request_payload = {
                "prompt": args.prompt,
                "character_reference": args.character_reference,
                "template_name": args.template_name,
                "project_id": project_id,
                "thread_id": thread_id,
                "source_message_id": source_message_id,
                "client_operation_id": args.client_operation_id,
                "generation_model": args.generation_model,
                "export_resolution": args.export_resolution,
                "export_version": args.export_version,
                "quality": args.quality,
                "weapon": args.weapon,
                "hair": args.hair,
                "outfit": args.outfit,
            }
            submit_payload = submit_spine_agent(
                api_base=args.api_base,
                api_key=args.api_key,
                prompt=args.prompt,
                project_id=project_id,
                thread_id=thread_id,
                source_message_id=source_message_id,
                client_operation_id=args.client_operation_id,
                character_reference=args.character_reference,
                template_name=args.template_name,
                generation_model=args.generation_model,
                export_resolution=args.export_resolution,
                quality=args.quality,
                weapon=args.weapon,
                hair=args.hair,
                outfit=args.outfit,
                timeout=args.timeout,
                verify=verify,
            )
            final_payload = wait_submitted_workflow_job(
                api_base=args.api_base,
                api_key=args.api_key,
                submit_payload=submit_payload,
                label="spine",
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            if str(final_payload.get("status") or "").strip().lower() != "success":
                print(_format_json_for_display(final_payload))
                return _command_exit_code(1)
            job_id = str(
                final_payload.get("api_job_id")
                or final_payload.get("job_id")
                or submit_payload.get("job_id")
                or ""
            ).strip()
            if not job_id:
                raise SkillCompatibilityError("Spine response is missing its Job ID")
            output_dir, downloads = save_spine_final_package(
                api_base=args.api_base,
                api_key=args.api_key,
                job_id=job_id,
                output_root=str(effective_output_dir),
                slug_seed=args.prompt,
                timeout=args.timeout,
                verify=verify,
                no_download=args.no_download,
                export_version=args.export_version,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload=request_payload,
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command in {"meowa-animation-edit-run", "meowa-animation-edit-prompts"}:
            video_files = [item for item in (args.video_file or []) if str(item or "").strip()]
            image_files = [item for item in (args.image_file or []) if str(item or "").strip()]
            if not video_files and not image_files:
                raise ValueError("Provide at least one --video-file or --image-file")
            if len(video_files) > 1:
                raise ValueError("At most 1 --video-file input is supported")
            if len(image_files) > 3:
                raise ValueError("At most 3 --image-file inputs are supported")
            if not args.edit_intent.strip():
                raise ValueError("--edit-intent must not be empty")
            remove_bg_method = args.remove_bg_method
            background_color = args.background_color
            if args.high_frame_rate and not args.remove_bg_method_explicit:
                remove_bg_method = "none"
            if args.high_frame_rate and remove_bg_method == "none" and not args.background_color_explicit:
                background_color = "#00b140"
            data = {
                "edit_intent": args.edit_intent,
                "video_description": args.video_description if video_files else "",
                "background_color": background_color,
                "high_frame_rate": "true" if args.high_frame_rate else "false",
                "auto_scale_to_input": "true" if args.auto_scale_to_input else "false",
                "output_size_reference": args.output_size_reference,
            }
            if args.duration_seconds_explicit or not video_files:
                data["duration_seconds"] = str(args.duration_seconds)
            if (args.output_width is None) != (args.output_height is None):
                raise ValueError("--output-width and --output-height must be provided together")
            if args.output_size_reference == "custom":
                if args.output_width is None or args.output_height is None:
                    raise ValueError("--output-width and --output-height are required when --output-size-reference custom")
                data["output_width"] = str(args.output_width)
                data["output_height"] = str(args.output_height)
            elif args.output_width is not None and args.output_height is not None:
                data["output_width"] = str(args.output_width)
                data["output_height"] = str(args.output_height)
            if str(args.source_padding or "").strip():
                data["source_padding"] = str(args.source_padding).strip()
            if args.auto_scale_to_input and args.style_mode != "hd":
                raise ValueError("--auto-scale-to-input requires HD mode")
            data.update(
                style_mode=args.style_mode,
                resolution=args.resolution,
                alpha_mode=args.alpha_mode,
                remove_bg_method=remove_bg_method,
                remove_bg_batch_size=args.remove_bg_batch_size,
            )
            polish = args.command == "meowa-animation-edit-prompts"
            if polish:
                data["output_language"] = args.output_language
            files = [
                ("reference_videos", _upload_part(Path(path).expanduser().resolve(), label="reference video"))
                for path in video_files
            ] + [
                ("reference_images", _upload_part(Path(path).expanduser().resolve(), label="reference image"))
                for path in image_files
            ]
            response, body = _request_json(
                method="POST",
                url=_normalize_base_url(args.api_base, "/api/workflows/meowa_animation/edit/" + ("prompts" if polish else "run")),
                headers=_base_headers(args.api_key),
                data=data,
                files=files,
                timeout=args.timeout,
                verify=verify,
            )
            if response.status_code >= 400:
                raise RuntimeError(json.dumps(body, ensure_ascii=False))
            if polish:
                print(json.dumps({key: str(body.get(key, "")) for key in ("edit_intent", "video_description")}, ensure_ascii=False, indent=2))
                return 0
            job_id = str(body.get("api_job_id") or body.get("job_id") or "")
            if not job_id:
                raise RuntimeError("Animation edit response missing job id; do not resubmit automatically")
            print(f"[INFO] submitted api_job_id={job_id}")
            final = wait_animate_job(api_base=args.api_base, api_key=args.api_key, api_job_id=job_id,
                timeout=args.timeout, max_wait=args.max_wait, poll_interval=args.poll_interval, verify=verify)
            output_dir, _ = _save_run_outputs(output_root=str(effective_output_dir), slug_seed=args.edit_intent,
                submit_payload=body, final_payload=final, timeout=args.timeout, verify=verify,
                api_key=args.api_key, no_download=args.no_download, workflow_id="meowa_animation", api_base=args.api_base)
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final))
            return 0

        if args.command == "meowa-animation-run":
            local_region_payload: dict[str, Any] | None = None
            raw_local_region = str(getattr(args, "local_region", "") or "").strip()
            if raw_local_region:
                try:
                    parsed_region = json.loads(raw_local_region)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"--local-region must be valid JSON: {exc}") from exc
                if not isinstance(parsed_region, dict):
                    raise ValueError("--local-region must be a JSON object")
                local_region_payload = parsed_region
                if args.last_image_file:
                    raise ValueError("--local-region cannot be combined with --last-image-file")
            if args.auto_scale_to_input and args.style_mode != "hd":
                raise ValueError("--auto-scale-to-input requires HD mode")
            image_path = Path(args.image_file).expanduser().resolve()
            if not image_path.is_file():
                raise FileNotFoundError(f"animation source not found: {image_path}")
            quality_mode = _resolve_meowa_animation_quality_mode(
                style_mode=args.style_mode,
                quality_mode=args.quality_mode,
                explicitly_selected=args.quality_mode_explicit,
            )
            if quality_mode == "advanced":
                raise ValueError("Ultimate quality is still in development")
            alpha_mode = _resolve_meowa_animation_alpha_mode(
                style_mode=args.style_mode,
                alpha_mode=args.alpha_mode,
                explicitly_selected=args.alpha_mode_explicit,
            )
            if local_region_payload is not None:
                high_frame_rate = not bool(getattr(args, "no_high_frame_rate", False))
                remove_bg_method = "none"
                args.background_color = "#00b140"
                auto_scale_to_input = False
            else:
                high_frame_rate = bool(args.high_frame_rate) and not bool(getattr(args, "no_high_frame_rate", False))
                remove_bg_method = _resolve_meowa_animation_remove_bg_method(
                    style_mode=args.style_mode,
                    remove_bg_method=args.remove_bg_method,
                    explicitly_selected=args.remove_bg_method_explicit,
                    resolution=args.resolution,
                    high_frame_rate=high_frame_rate,
                )
                if remove_bg_method == "none" and not args.background_color_explicit:
                    args.background_color = "#00b140"
                auto_scale_to_input = bool(args.auto_scale_to_input)
            if args.padding < 0:
                raise ValueError("padding must be non-negative")
            if Image is None:
                raise RuntimeError("Pillow is required for animation validation; run: python3 -m pip install Pillow")
            with Image.open(image_path) as source:
                oriented = ImageOps.exif_transpose(source) if ImageOps is not None else source
                source_width, source_height = oriented.size
                if oriented is not source:
                    oriented.close()
            last_image_path = None
            if args.last_image_file:
                last_image_path = Path(args.last_image_file).expanduser().resolve()
                if not last_image_path.is_file():
                    raise FileNotFoundError(f"animation last frame not found: {last_image_path}")
                with Image.open(last_image_path) as last_source:
                    oriented_last = ImageOps.exif_transpose(last_source) if ImageOps is not None else last_source
                    last_size = oriented_last.size
                    if oriented_last is not last_source:
                        oriented_last.close()
                    if last_size != (source_width, source_height):
                        raise ValueError("animation first and last frames must have identical dimensions")
            if local_region_payload is not None:
                def _strict_local_region_int(key: str, *, required: bool = True, default: int | None = None) -> int:
                    if key not in local_region_payload or local_region_payload[key] is None:
                        if required:
                            raise ValueError(f"--local-region.{key} is required")
                        assert default is not None
                        return default
                    raw_val = local_region_payload[key]
                    if isinstance(raw_val, bool) or not isinstance(raw_val, int):
                        raise ValueError(f"--local-region.{key} must be an integer")
                    return raw_val

                bx = _strict_local_region_int("x")
                by = _strict_local_region_int("y")
                bw = _strict_local_region_int("width")
                bh = _strict_local_region_int("height")
                if bw < 16 or bh < 16:
                    raise ValueError("--local-region box dimensions must be at least 16x16")
                if bx < 0 or by < 0 or bx + bw > source_width or by + bh > source_height:
                    raise ValueError("--local-region box must lie within source image bounds")
                if max(bw, bh) > min(bw, bh) * 4:
                    raise ValueError("--local-region aspect ratio must not exceed 4:1")
                default_margin = 8 if args.style_mode == "pixel" else 32
                raw_pad_left = _strict_local_region_int("pad_left", required=False, default=default_margin)
                raw_pad_top = _strict_local_region_int("pad_top", required=False, default=default_margin)
                raw_pad_right = _strict_local_region_int("pad_right", required=False, default=default_margin)
                raw_pad_bottom = _strict_local_region_int("pad_bottom", required=False, default=default_margin)
                for side_name, side_val in (
                    ("pad_left", raw_pad_left),
                    ("pad_top", raw_pad_top),
                    ("pad_right", raw_pad_right),
                    ("pad_bottom", raw_pad_bottom),
                ):
                    if side_val < 0:
                        raise ValueError(f"--local-region.{side_name} must be non-negative")
                pad_left = min(raw_pad_left, bx)
                pad_top = min(raw_pad_top, by)
                pad_right = min(raw_pad_right, source_width - (bx + bw))
                pad_bottom = min(raw_pad_bottom, source_height - (by + bh))
                pw = bw + pad_left + pad_right
                ph = bh + pad_top + pad_bottom
                if max(pw, ph) > min(pw, ph) * 4:
                    raise ValueError("--local-region patch aspect ratio must not exceed 4:1")
                if args.style_mode == "pixel" and max(pw, ph) > 320:
                    raise ValueError("pixel local animation crop cannot exceed 320 pixels on its longest side")
                local_region_payload = {
                    "x": bx,
                    "y": by,
                    "width": bw,
                    "height": bh,
                    "pad_top": pad_top,
                    "pad_right": pad_right,
                    "pad_bottom": pad_bottom,
                    "pad_left": pad_left,
                }
            elif args.style_mode == "pixel" and max(source_width, source_height) > 320:
                raise ValueError("pixel animation source cannot exceed 320 pixels on its longest side")

            output_frames = _resolve_meowa_animation_output_frames(
                output_frames=args.output_frames,
                explicitly_selected=args.output_frames_explicit,
                has_last_frame=(last_image_path is not None or local_region_payload is not None),
            )
            duration_seconds = output_frames // 8
            animation_mode = "non_loop" if last_image_path else args.animation_mode
            source_padding = {
                "enabled": True,
                "pixels": 0 if local_region_payload is not None else args.padding,
                "alignment": args.padding_alignment,
            }
            action_timeline = str(args.prompt or "").strip()
            audio_description = "" if local_region_payload is not None else args.audio_description
            if len(audio_description) > 2000:
                raise ValueError("audio_description must not exceed 2000 characters")
            if args.optimize_prompt:
                prepared = prepare_meowa_animation_prompt(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    image_file=str(image_path),
                    last_image_file=str(last_image_path) if last_image_path else "",
                    prompt=action_timeline,
                    style_mode=args.style_mode,
                    resolution=args.resolution,
                    alpha_mode=alpha_mode,
                    duration_seconds=duration_seconds,
                    quality_mode=quality_mode,
                    animation_mode=animation_mode,
                    remove_bg_method=remove_bg_method,
                    remove_bg_batch_size=args.remove_bg_batch_size,
                    background_color=args.background_color,
                    source_padding=source_padding,
                    audio_description=audio_description,
                    local_region=local_region_payload,
                    timeout=args.timeout,
                    verify=verify,
                )
                action_timeline = str(prepared.get("action_timeline") or "").strip()
                audio_description = "" if local_region_payload is not None else str(prepared.get("audio_description") or audio_description)
                if not action_timeline:
                    raise RuntimeError("prompt optimization returned no action timeline")

            submit_payload = submit_meowa_animation(
                api_base=args.api_base,
                api_key=args.api_key,
                image_file=str(image_path),
                last_image_file=str(last_image_path) if last_image_path else "",
                action_timeline=action_timeline,
                style_mode=args.style_mode,
                resolution=args.resolution,
                alpha_mode=alpha_mode,
                duration_seconds=duration_seconds,
                quality_mode=quality_mode,
                animation_mode=animation_mode,
                remove_bg_method=remove_bg_method,
                remove_bg_batch_size=args.remove_bg_batch_size,
                background_color=args.background_color,
                high_frame_rate=high_frame_rate,
                auto_scale_to_input=auto_scale_to_input,
                audio_description=audio_description,
                source_padding=source_padding,
                local_region=local_region_payload,
                timeout=args.timeout,
                verify=verify,
            )
            api_job_id = str(
                submit_payload.get("api_job_id") or submit_payload.get("job_id") or ""
            ).strip()
            if not api_job_id:
                raise RuntimeError("Meowa Animation submit response missing api_job_id")
            print(f"[INFO] submitted api_job_id={api_job_id}")
            final_payload = wait_animate_job(
                api_base=args.api_base,
                api_key=args.api_key,
                api_job_id=api_job_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=args.prompt or image_path.stem,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="meowa_animation",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={
                    "image_file": str(image_path),
                    "prompt": args.prompt,
                    "style_mode": args.style_mode,
                    "alpha_mode": alpha_mode,
                    "output_frames": output_frames,
                    "quality_mode": args.quality_mode,
                    "animation_mode": args.animation_mode,
                    "remove_bg_method": args.remove_bg_method,
                    "source_padding": source_padding,
                },
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "animate-submit":
            animation_model = args.animation_model
            intelligence = args.intelligence
            is_pixel = animation_model == "pixel-engine-v1.1"
            pixel_config, source_padding = build_animate_source_controls(
                args.image_file,
                color_count=args.color_count,
                padding_top=args.padding_top,
                padding_down=args.padding_down,
                padding_left=args.padding_left,
                padding_right=args.padding_right,
                requested_is_pixel=is_pixel,
                pixel_max_size=320 if intelligence == "advanced" else 256,
            )
            payload = submit_animate(
                api_base=args.api_base,
                api_key=args.api_key,
                image_data_url=image_file_to_data_url(args.image_file),
                prompt=args.prompt,
                is_pixel=is_pixel,
                output_frames=args.output_frames,
                output_format=args.output_format,
                animation_type=args.animation_type,
                animation_model=animation_model,
                intelligence=intelligence,
                optimize_prompt=args.optimize_prompt,
                remove_bg_method=args.remove_bg_method,
                pixel_config=pixel_config,
                source_padding=source_padding,
                timeout=args.timeout,
                verify=verify,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"image_file": args.image_file, "prompt": args.prompt, "is_pixel": is_pixel},
                response_payload=payload,
                downloads=[],
                effective_output_dir=str(effective_output_dir),
            )
            print(_format_json_for_display(payload))
            return 0

        if args.command == "animate-run":
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, args.prompt or Path(args.image_file).stem)}")
            animation_model = args.animation_model
            intelligence = args.intelligence
            is_pixel = animation_model == "pixel-engine-v1.1"
            pixel_config, source_padding = build_animate_source_controls(
                args.image_file,
                color_count=args.color_count,
                padding_top=args.padding_top,
                padding_down=args.padding_down,
                padding_left=args.padding_left,
                padding_right=args.padding_right,
                requested_is_pixel=is_pixel,
                pixel_max_size=320 if intelligence == "advanced" else 256,
            )
            submit_payload = submit_animate(
                api_base=args.api_base,
                api_key=args.api_key,
                image_data_url=image_file_to_data_url(args.image_file),
                prompt=args.prompt,
                is_pixel=is_pixel,
                output_frames=args.output_frames,
                output_format=args.output_format,
                animation_type=args.animation_type,
                animation_model=animation_model,
                intelligence=intelligence,
                optimize_prompt=args.optimize_prompt,
                remove_bg_method=args.remove_bg_method,
                pixel_config=pixel_config,
                source_padding=source_padding,
                timeout=args.timeout,
                verify=verify,
            )
            api_job_id = str(submit_payload.get("api_job_id") or "").strip()
            if not api_job_id:
                raise RuntimeError("animate submit response missing api_job_id")
            print(f"[INFO] submitted api_job_id={api_job_id}")
            try:
                final_payload = wait_animate_job(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    api_job_id=api_job_id,
                    timeout=args.timeout,
                    max_wait=args.max_wait,
                    poll_interval=args.poll_interval,
                    verify=verify,
                )
            except (RuntimeError, TimeoutError) as exc:
                _write_meta(
                    run_dir=run_dir,
                    started_at=started_at,
                    finished_at=datetime.now().isoformat(timespec="seconds"),
                    args=args,
                    request_payload={"image_file": args.image_file, "prompt": args.prompt, "is_pixel": is_pixel},
                    response_payload={"submit": submit_payload},
                    downloads=[],
                    effective_output_dir=str(effective_output_dir),
                    error=str(exc),
                )
                print(f"[WARN] animate submitted but polling did not complete: {exc}")
                print(_format_json_for_display(submit_payload))
                return _command_exit_code(1)
            output_dir, downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=args.prompt or Path(args.image_file).stem,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="animate",
                api_base=args.api_base,
            )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"image_file": args.image_file, "prompt": args.prompt, "is_pixel": is_pixel},
                response_payload={"submit": submit_payload, "final": final_payload},
                downloads=downloads,
                effective_output_dir=str(output_dir),
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "keyframes-run":
            slug_seed = args.prompt or "keyframes"
            print(f"[INFO] planned_output_dir={_predict_saved_dir(effective_output_dir, slug_seed)}")
            source_path = keyframe_zero_path(list(args.keyframe or []))
            selected_animation_model = getattr(args, "animation_model", "")
            is_pixel = resolve_animate_is_pixel(
                source_path,
                requested_is_pixel=(
                    selected_animation_model == "pixel-engine-v1.1"
                    if selected_animation_model
                    else None
                ),
            )
            animation_model = selected_animation_model or (
                "pixel-engine-v1.1" if is_pixel else "frame-engine-v1.1"
            )
            pixel_config, source_padding = build_animate_source_controls(
                source_path,
                color_count=args.color_count,
                padding_top=args.padding_top,
                padding_down=args.padding_down,
                padding_left=args.padding_left,
                padding_right=args.padding_right,
                requested_is_pixel=is_pixel,
            )
            submit_payload = submit_keyframes(
                api_base=args.api_base,
                api_key=args.api_key,
                keyframe_specs=list(args.keyframe or []),
                keyframe_strength_specs=list(args.keyframe_strength or []),
                prompt=args.prompt,
                is_pixel=is_pixel,
                total_frames=args.total_frames,
                output_format=args.output_format,
                animation_type=args.animation_type,
                animation_model=animation_model,
                optimize_prompt=args.optimize_prompt,
                remove_bg_method=args.remove_bg_method,
                pixel_config=pixel_config,
                source_padding=source_padding,
                timeout=args.timeout,
                verify=verify,
            )
            api_job_id = str(submit_payload.get("api_job_id") or "").strip()
            if not api_job_id:
                raise RuntimeError("keyframes submit response missing api_job_id")
            print(f"[INFO] submitted api_job_id={api_job_id}")
            try:
                final_payload = wait_animate_job(
                    api_base=args.api_base,
                    api_key=args.api_key,
                    api_job_id=api_job_id,
                    timeout=args.timeout,
                    max_wait=args.max_wait,
                    poll_interval=args.poll_interval,
                    verify=verify,
                )
            except (RuntimeError, TimeoutError) as exc:
                print(f"[WARN] keyframes submitted but polling did not complete: {exc}")
                print(_format_json_for_display(submit_payload))
                return _command_exit_code(1)
            output_dir, _downloads = _save_run_outputs(
                output_root=str(effective_output_dir),
                slug_seed=slug_seed,
                submit_payload=submit_payload,
                final_payload=final_payload,
                timeout=args.timeout,
                verify=verify,
                api_key=args.api_key,
                no_download=args.no_download,
                workflow_id="animate",
                api_base=args.api_base,
            )
            print(f"[INFO] saved_dir={output_dir}")
            print(_format_json_for_display(final_payload))
            return 0

        if args.command == "animate-poll":
            payload = wait_animate_job(
                api_base=args.api_base,
                api_key=args.api_key,
                api_job_id=args.api_job_id,
                timeout=args.timeout,
                max_wait=args.max_wait,
                poll_interval=args.poll_interval,
                verify=verify,
            )
            downloads: list[dict[str, Any]] = []
            effective_poll_output_dir = Path(str(effective_output_dir)).expanduser()
            if str(payload.get("status") or "").strip().lower() in SUCCESS_ANIMATE_STATUSES:
                effective_poll_output_dir, downloads = _save_run_outputs(
                    output_root=str(effective_output_dir),
                    slug_seed=args.api_job_id,
                    submit_payload={"api_job_id": args.api_job_id},
                    final_payload=payload,
                    timeout=args.timeout,
                    verify=verify,
                    api_key=args.api_key,
                    no_download=args.no_download,
                    workflow_id="animate",
                    api_base=args.api_base,
                )
            _write_meta(
                run_dir=run_dir,
                started_at=started_at,
                finished_at=datetime.now().isoformat(timespec="seconds"),
                args=args,
                request_payload={"api_job_id": args.api_job_id},
                response_payload=payload,
                downloads=downloads,
                effective_output_dir=str(effective_poll_output_dir),
            )
            if downloads:
                print(f"[INFO] saved_dir={effective_poll_output_dir}")
            print(_format_json_for_display(payload))
            return _command_exit_code(
                0
                if str(payload.get("status") or "").strip().lower()
                in SUCCESS_ANIMATE_STATUSES
                else 1
            )

        print(f"[ERROR] unknown command: {args.command}", file=sys.stderr)
        return 2
    except (
        RuntimeError,
        ValueError,
        FileNotFoundError,
        TimeoutError,
        requests.RequestException,
    ) as exc:
        error_message = (
            _format_download_failure_diagnostics(exc)
            if isinstance(getattr(exc, "_meowa_download_diag", None), dict)
            else str(exc)
        )
        _write_meta(
            run_dir=run_dir,
            started_at=started_at,
            finished_at=datetime.now().isoformat(timespec="seconds"),
            args=args,
            request_payload={},
            response_payload=None,
            downloads=[],
            effective_output_dir=str(effective_output_dir),
            error=error_message,
        )
        print(f"[ERROR] {error_message}", file=sys.stderr)
        return _command_exit_code(1)


if __name__ == "__main__":
    raise SystemExit(main())
