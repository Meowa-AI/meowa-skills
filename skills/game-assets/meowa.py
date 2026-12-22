#!/usr/bin/env python3
"""Meowa Game Assets V2 CLI — unified, modular entrypoint for /api/v2."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any
from urllib.parse import urlsplit

# Ensure sibling `api/` package is importable whether invoked from repo root or skill dir.
_SKILL_DIR = Path(__file__).resolve().parent
if str(_SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(_SKILL_DIR))

_CORE_RELEASE_FILES = frozenset({
    "meowa.py",
    "api/__init__.py",
    "api/client.py",
    "api/download.py",
    "api/routing.py",
    "SKILL.md",
    "web_parameter_contract.json",
})
_FALLBACK_SKILL_UPDATE_URL = "https://github.com/Meowa-AI/meowa-skills"
_FALLBACK_API_BASE = "https://api.meowa.ai"
_STDLIB_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _is_numeric_credit(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _read_cli_metadata_stdlib(skill_dir: Path) -> tuple[str, int, str]:
    """Read CLI version constants directly from api/client.py without importing requests."""
    client_file = skill_dir / "api" / "client.py"
    version = ""
    policy_version = 2
    update_url = _FALLBACK_SKILL_UPDATE_URL
    try:
        text = client_file.read_text(encoding="utf-8")
    except OSError:
        return version, policy_version, update_url
    m_ver = re.search(r'^MEOWA_CLI_VERSION\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if m_ver:
        version = m_ver.group(1)
    m_pol = re.search(r"^ARTIFACT_POLICY_VERSION\s*=\s*(\d+)", text, re.MULTILINE)
    if m_pol:
        policy_version = int(m_pol.group(1))
    m_url = re.search(r'^SKILL_UPDATE_URL\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if m_url:
        update_url = m_url.group(1)
    return version, policy_version, update_url


def _probe_node_runtime() -> dict[str, Any]:
    node_bin = shutil.which("node")
    if not node_bin:
        return {"available": False, "version": None, "meets_v18": False}
    try:
        proc = subprocess.run(
            [node_bin, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"available": False, "version": None, "meets_v18": False}
    if proc.returncode != 0:
        return {"available": False, "version": None, "meets_v18": False}
    raw = (proc.stdout or "").strip()
    match = re.search(r"v?(\d+)\.(\d+)\.(\d+)", raw)
    if not match:
        return {"available": False, "version": raw[:32] or None, "meets_v18": False}
    major = int(match.group(1))
    return {
        "available": True,
        "version": f"{major}.{match.group(2)}.{match.group(3)}",
        "meets_v18": major >= 18,
    }


def _check_release_integrity(
    skill_dir: Path,
    *,
    cli_version: str | None = None,
    policy_version: int | None = None,
) -> dict[str, Any]:
    expected_version = cli_version
    expected_policy = policy_version
    if expected_version is None or expected_policy is None:
        meta_ver, meta_pol, _ = _read_cli_metadata_stdlib(skill_dir)
        if expected_version is None:
            expected_version = meta_ver
        if expected_policy is None:
            expected_policy = meta_pol

    manifest_path = skill_dir / "release.json"
    if not manifest_path.is_file():
        return {
            "checked": True,
            "ok": False,
            "error": "release.json not found in skill directory",
            "file_count": 0,
            "missing": [],
            "mismatched": [],
        }
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {
            "checked": True,
            "ok": False,
            "error": f"invalid release.json: {str(exc)[:120]}",
            "file_count": 0,
            "missing": [],
            "mismatched": [],
        }
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        return {
            "checked": True,
            "ok": False,
            "error": "release.json is missing a valid files map",
            "file_count": 0,
            "missing": [],
            "mismatched": [],
        }

    issues: list[str] = []
    if expected_version and str(manifest.get("version") or "") != expected_version:
        issues.append(
            f"version mismatch (release.json={manifest.get('version')}, cli={expected_version})"
        )
    if manifest.get("artifact_policy_version") != expected_policy:
        issues.append(
            f"artifact_policy_version mismatch (release.json={manifest.get('artifact_policy_version')}, cli={expected_policy})"
        )
    if str(manifest.get("runner") or "") != "meowa.py":
        issues.append(f"unexpected runner in release.json ({manifest.get('runner')!r}, expected 'meowa.py')")

    files_map: dict[str, Any] = manifest["files"]
    if not files_map:
        issues.append("release.json files map is empty")
    else:
        missing_core = sorted(_CORE_RELEASE_FILES - set(files_map.keys()))
        if missing_core:
            issues.append(f"release.json is missing core entries: {', '.join(missing_core)}")

    base_resolved = skill_dir.resolve()
    missing: list[str] = []
    mismatched: list[str] = []
    for rel_str, expected_digest in files_map.items():
        if not isinstance(rel_str, str) or not isinstance(expected_digest, str):
            mismatched.append(str(rel_str))
            continue
        rel_path = Path(rel_str)
        if rel_path.is_absolute() or ".." in rel_path.parts:
            mismatched.append(rel_str)
            continue
        raw_candidate = skill_dir / rel_path
        try:
            candidate = raw_candidate.resolve()
        except OSError:
            mismatched.append(rel_str)
            continue
        if not candidate.is_relative_to(base_resolved):
            mismatched.append(rel_str)
            continue
        if not candidate.is_file():
            missing.append(rel_str)
            continue
        try:
            actual_digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
        except OSError:
            mismatched.append(rel_str)
            continue
        if actual_digest != expected_digest:
            mismatched.append(rel_str)

    # Detect leftover/stale Markdown docs in references/ or tutorials/ (e.g. after a non-clean upgrade copy).
    extra_docs: list[str] = []
    manifest_keys = set(files_map.keys())
    for doc_root_name in ("references", "tutorials"):
        doc_root = skill_dir / doc_root_name
        if doc_root.is_dir():
            for md_path in sorted(doc_root.rglob("*.md")):
                if md_path.is_file():
                    rel_parts = md_path.relative_to(skill_dir).parts
                    if "node_modules" in rel_parts or "__pycache__" in rel_parts:
                        continue
                    rel_md = md_path.relative_to(skill_dir).as_posix()
                    if rel_md not in manifest_keys:
                        extra_docs.append(rel_md)

    ok = not issues and not missing and not mismatched
    result: dict[str, Any] = {
        "checked": True,
        "ok": ok,
        "file_count": len(files_map),
        "missing": missing[:20],
        "mismatched": mismatched[:20],
    }
    if extra_docs:
        result["extra_docs"] = extra_docs[:20]
    if issues:
        result["error"] = "; ".join(issues)
    return result


def _parse_dotenv_value_stdlib(raw_value: str) -> str:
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
                    out.append({"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}.get(ch, ch))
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
    return re.split(r"\s+#", val, maxsplit=1)[0].strip()


def _read_dotenv_value_stdlib(key: str) -> str:
    candidate_paths = [
        Path.cwd() / ".env",
        _SKILL_DIR / ".env",
        _SKILL_DIR.parent / ".env",
    ]
    seen: set[Path] = set()
    for path in candidate_paths:
        try:
            resolved = path.resolve()
            if resolved in seen or not resolved.is_file():
                continue
            seen.add(resolved)
            lines = resolved.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("export") and len(stripped) > 6 and stripped[6].isspace():
                stripped = stripped[6:].lstrip()
            if "=" not in stripped:
                continue
            name, value = stripped.split("=", 1)
            if name.strip() == key:
                return _parse_dotenv_value_stdlib(value)
    return ""


def _normalize_api_base_stdlib(raw: str | None) -> tuple[str, str]:
    """Return sanitized (origin_url, hostname) stripping paths/queries/fragments; never leaks query secrets."""
    candidate = (
        str(raw or "").strip()
        or os.getenv("MEOWA_API_BASE", "").strip()
        or os.getenv("MEOWART_API_BASE", "").strip()
        or _read_dotenv_value_stdlib("MEOWA_API_BASE").strip()
        or _read_dotenv_value_stdlib("MEOWART_API_BASE").strip()
        or _FALLBACK_API_BASE
    )
    parsed = urlsplit(candidate)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    try:
        port = parsed.port
    except ValueError:
        port = None
    if scheme not in {"http", "https"} or not host:
        return _FALLBACK_API_BASE, "api.meowa.ai"
    if scheme == "http" and host not in _STDLIB_LOOPBACK_HOSTS:
        return _FALLBACK_API_BASE, "api.meowa.ai"
    default_port = 443 if scheme == "https" else 80
    host_fmt = f"[{host}]" if ":" in host else host
    origin = f"{scheme}://{host_fmt}" if (port is None or port == default_port) else f"{scheme}://{host_fmt}:{port}"
    return origin, host


def _describe_auth_source_stdlib(*, allow_dev_key: bool = False) -> tuple[str, str]:
    """Stdlib-only auth source check matching api/client.py precedence (never emits secret values)."""
    for env_name in ("MEOWA_API_KEY", "MEOWART_API_KEY"):
        val = (os.getenv(env_name) or "").strip()
        if val:
            return f"env:{env_name}", ("task_token" if val.startswith("mjob_") else "api_key")
    if allow_dev_key and (os.getenv("DEV_API_KEY") or "").strip():
        return "env:DEV_API_KEY", "dev_key"
    if allow_dev_key and _read_dotenv_value_stdlib("DEV_API_KEY").strip():
        return ".env:DEV_API_KEY", "dev_key"
    for env_name in ("MEOWA_API_KEY", "MEOWART_API_KEY"):
        val = _read_dotenv_value_stdlib(env_name).strip()
        if val:
            return f".env:{env_name}", ("task_token" if val.startswith("mjob_") else "api_key")
    return "missing", "none"


def _run_stdlib_offline_check(argv: list[str]) -> int:
    """Zero-dependency `meowa.py check --offline` path usable without `requests`, `Pillow`, or domain modules."""
    parser = argparse.ArgumentParser(prog="meowa.py", add_help=False)
    parser.add_argument("--api-base", default=None)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--wait-timeout", type=int, default=900)
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--quote", action="store_true", default=False)
    parser.add_argument("--max-credits", type=int, default=None)
    parser.add_argument("--idempotency-key", default=None)
    parser.add_argument("--no-wait", action="store_true", default=False)
    parser.add_argument("--json", action="store_true", default=False)
    parser.add_argument("--project-id", default=None)
    parser.add_argument("--thread-id", default=None)
    parser.add_argument("--insecure", action="store_true", default=False)
    sub = parser.add_subparsers(dest="command", required=True)
    chk = sub.add_parser("check", add_help=True, help="Zero-credit offline preflight check.")
    chk.add_argument("--offline", action="store_true", default=False, help="Skip API connectivity, version freshness, and API key checks.")
    chk.add_argument("--strict-version", action="store_true", default=False, help="Exit with code 1 when a newer skill version is available.")
    chk.add_argument("--skip-integrity", action="store_true", default=False, help="Skip SHA-256 verification against release.json.")
    chk.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Emit compact single-line JSON.")
    chk.add_argument("--quote", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    chk.add_argument("--api-base", default=argparse.SUPPRESS, help="API base URL.")
    chk.add_argument("--timeout", type=int, default=argparse.SUPPRESS, help="HTTP request timeout seconds.")
    chk.add_argument("--wait-timeout", type=int, default=argparse.SUPPRESS, help="Max job wait seconds.")
    chk.add_argument("--output-dir", default=argparse.SUPPRESS, help="Output directory.")
    chk.add_argument("--out", default=argparse.SUPPRESS, help="Output file or directory path.")
    chk.add_argument("--project-id", default=argparse.SUPPRESS, help="Optional Meowa project ID.")
    chk.add_argument("--thread-id", default=argparse.SUPPRESS, help="Optional Meowa thread ID.")
    chk.add_argument("--insecure", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if getattr(args, "quote", False):
        print("[ERROR] --quote is not supported for `check`.", file=sys.stderr)
        return 2

    cli_ver, policy_ver, update_url = _read_cli_metadata_stdlib(_SKILL_DIR)
    errors: list[str] = []
    warnings: list[str] = []
    try:
        import requests as _req_probe  # noqa: F401
        requests_ok = True
    except Exception:
        requests_ok = False
    pillow_ok = importlib.util.find_spec("PIL") is not None
    numpy_ok = importlib.util.find_spec("numpy") is not None
    scipy_ok = importlib.util.find_spec("scipy") is not None
    node_info = _probe_node_runtime()
    ffmpeg_ok = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))

    if not requests_ok:
        warnings.append(
            "Optional Python package `requests` not detected; install `requests Pillow` when you need cloud AIGC commands (`meowa.py`)."
        )
    if not pillow_ok:
        warnings.append(
            "Optional Python package `Pillow` not detected; needed only for cloud AIGC commands, `scripts/normal-map.py`, and single-file WebP/GIF input in `vfx/`."
        )
    if not node_info["meets_v18"]:
        warnings.append(
            "Optional Node.js 18+ not detected; needed only for offline VFX Workshop (`vfx/`) and SFX Workshop (`sfx/`, zero npm install)."
        )
    if not (numpy_ok and scipy_ok):
        warnings.append("Optional `numpy`/`scipy` not detected; offline `scripts/normal-map.py` requires numpy, scipy, and Pillow.")

    if args.skip_integrity:
        integrity: dict[str, Any] = {"checked": False, "ok": True}
    else:
        integrity = _check_release_integrity(_SKILL_DIR, cli_version=cli_ver, policy_version=policy_ver)
        if not integrity.get("ok"):
            errors.append(
                "Skill directory failed release.json integrity check — replace the complete skills/game-assets/ directory from "
                f"{update_url}."
            )
        if integrity.get("extra_docs"):
            warnings.append(
                "Found extra Markdown files not listed in release.json (possible leftover from an older install): "
                + ", ".join(integrity["extra_docs"])
            )

    api_base, api_host = _normalize_api_base_stdlib(getattr(args, "api_base", None))
    auth_source, token_kind = _describe_auth_source_stdlib(allow_dev_key=api_host in _STDLIB_LOOPBACK_HOSTS)
    payload = {
        "ok": not errors,
        "mode": "offline",
        "api_base": api_base,
        "skill": {
            "name": "game-assets",
            "version": cli_ver,
            "artifact_policy_version": policy_ver,
            "integrity": integrity,
        },
        "dependencies": {
            "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "requests": requests_ok,
            "pillow": pillow_ok,
            "node": node_info,
            "numpy": numpy_ok,
            "scipy": scipy_ok,
            "ffmpeg": ffmpeg_ok,
        },
        "api": {"reachable": None, "error": None},
        "version": {
            "installed": cli_ver,
            "latest": None,
            "up_to_date": None,
            "upgrade_required": False,
            "update_url": update_url,
        },
        "auth": {
            "configured": auth_source != "missing",
            "source": auth_source,
            "token_kind": token_kind,
            "valid": None,
            "total_credits": None,
            "trial_credits": None,
            "error": None,
        },
        "errors": errors,
        "warnings": warnings,
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload["ok"] else 1


# Dispatch `check --offline` BEFORE importing `api` modules so missing `requests` or a partial
# install (e.g. missing `api/images.py`) still returns structured integrity diagnostics.
if __name__ == "__main__" and "check" in sys.argv[1:] and "--offline" in sys.argv[1:]:
    raise SystemExit(_run_stdlib_offline_check(sys.argv[1:]))


try:
    from api import (  # noqa: E402
        ARTIFACT_POLICY_VERSION,
        DEFAULT_API_BASE,
        MEOWA_CLI_VERSION,
        CliUsageError,
        JobWaitTimeoutError,
        MeowaApiError,
        MeowaClient,
        SkillUpgradeRequiredError,
        animations,
        audio,
        images,
        maps,
        spine,
        tools,
        ui,
        workspace,
    )
    from api.client import (  # noqa: E402
        DEFAULT_TIMEOUT,
        DEFAULT_WAIT_TIMEOUT,
        SKILL_UPDATE_URL,
        _LOOPBACK_API_HOSTS,
        _parse_version_tuple,
        add_common_execution_args,
        describe_auth_source,
        emit_result,
        parse_json_arg,
        resolve_api_base,
    )
    from api.download import (  # noqa: E402
        reskin_delivery,
        sanitize_download_error_text,
        sanitize_structured_value,
        sanitize_text_preserving_newlines,
    )
    from api.routing import should_enable_default_auto_routing  # noqa: E402
except ModuleNotFoundError as exc:
    missing_mod = exc.name or "requests"
    if missing_mod in {"requests", "urllib3", "idna", "certifi", "charset_normalizer"}:
        print(
            f"[ERROR] Missing required Python dependency `{missing_mod}` (required by `requests`). "
            "Install dependencies once: python3 -m pip install requests Pillow "
            "(or run `python3 meowa.py check --offline` for local-only tools).",
            file=sys.stderr,
        )
        raise SystemExit(1) from exc
    raise

_SUCCESS_STATUSES = frozenset({"success", "succeeded", "completed"})


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meowa.py",
        description="Meowa Game Assets V2 CLI — create, edit, animate, and package game art and audio via /api/v2.",
    )
    parser.add_argument("--version", action="version", version=f"meowa-game-assets {MEOWA_CLI_VERSION} (artifact-policy v{ARTIFACT_POLICY_VERSION})")
    parser.add_argument("--api-base", default=None, help=f"API base URL (env MEOWA_API_BASE / MEOWART_API_BASE, default: {DEFAULT_API_BASE}).")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help=f"HTTP request timeout seconds (default: {DEFAULT_TIMEOUT}).")
    parser.add_argument("--wait-timeout", type=int, default=DEFAULT_WAIT_TIMEOUT, help=f"Max job wait seconds (default: {DEFAULT_WAIT_TIMEOUT}).")
    parser.add_argument("--output-dir", default=None, help="Output directory for downloaded deliverables.")
    parser.add_argument("--out", default=None, help="Output file or directory path.")
    parser.add_argument("--quote", action="store_true", default=False, help="Estimate credits without submitting (only on commands that support quoting).")
    parser.add_argument("--max-credits", type=int, default=None, help="Pre-charge credit ceiling (X-Max-Credits).")
    parser.add_argument("--idempotency-key", default=None, help="Idempotency key (Idempotency-Key).")
    parser.add_argument("--no-wait", action="store_true", default=False, help="Return 202 submit receipt without waiting.")
    parser.add_argument("--json", action="store_true", default=False, help="Emit compact single-line JSON.")
    parser.add_argument("--project-id", default=None, help="Optional Meowa project ID.")
    parser.add_argument("--thread-id", default=None, help="Optional Meowa thread ID.")
    parser.add_argument("--insecure", action="store_true", default=False, help=argparse.SUPPRESS)

    subparsers = parser.add_subparsers(dest="command", required=True, metavar="<command>")

    # Zero-credit preflight health check (dependencies, package integrity, version freshness, API key)
    p_check = subparsers.add_parser(
        "check",
        help="Run zero-credit preflight checks: dependencies, package integrity, skill version, and API key validity.",
    )
    p_check.add_argument(
        "--offline",
        action="store_true",
        default=False,
        help="Skip API connectivity, version freshness, and API key checks (for local offline tools only).",
    )
    p_check.add_argument(
        "--strict-version",
        action="store_true",
        default=False,
        help="Exit with code 1 when a newer skill version is available on the server.",
    )
    p_check.add_argument(
        "--skip-integrity",
        action="store_true",
        default=False,
        help="Skip SHA-256 verification of packaged files against release.json.",
    )
    add_common_execution_args(p_check, with_job_controls=False)
    p_check.set_defaults(handler=_handle_check)

    # Unified top-level job / pricing / asset commands
    p_poll = subparsers.add_parser("poll", help="Fetch job status once and download declared final outputs if succeeded.")
    p_poll.add_argument("job_id", help="V2 job ID.")
    p_poll.add_argument("--download", action=argparse.BooleanOptionalAction, default=True, help="Download final outputs when succeeded (default: true).")
    add_common_execution_args(p_poll, with_job_controls=False)
    p_poll.set_defaults(handler=_handle_poll)

    p_wait = subparsers.add_parser("wait", help="Long-poll a job until terminal status and download declared final outputs.")
    p_wait.add_argument("job_id", help="V2 job ID.")
    p_wait.add_argument("--download", action=argparse.BooleanOptionalAction, default=True, help="Download final outputs when succeeded (default: true).")
    add_common_execution_args(p_wait, with_job_controls=False)
    p_wait.add_argument("--wait-timeout", type=int, default=argparse.SUPPRESS, help="Max wait seconds.")
    p_wait.set_defaults(handler=_handle_wait)

    p_cancel = subparsers.add_parser("cancel", help="Cancel a queued or running job.")
    p_cancel.add_argument("job_id", help="V2 job ID.")
    add_common_execution_args(p_cancel, with_job_controls=False)
    p_cancel.set_defaults(handler=_handle_cancel)

    p_jobs = subparsers.add_parser("jobs", help="List user-visible jobs with optional filters.")
    p_jobs.add_argument("--job-type", default=None, help="Filter by job_type.")
    p_jobs.add_argument("--workflow-name", default=None, help="Filter by workflow_name.")
    p_jobs.add_argument("--status", action="append", default=[], help="Filter by status (repeatable).")
    p_jobs.add_argument("--limit", type=int, default=20, help="Page size 1..100 (default: 20).")
    p_jobs.add_argument("--offset", type=int, default=0, help="Pagination offset (default: 0).")
    add_common_execution_args(p_jobs, with_job_controls=False)
    p_jobs.set_defaults(handler=_handle_jobs)

    p_quote = subparsers.add_parser("quote", help="Estimate credit cost via POST /api/v2/pricing/estimate.")
    p_quote.add_argument("operation", help="Operation path (e.g. general-image/generate, ui/smart-split).")
    p_quote.add_argument("--param", action="append", default=[], help="Key=value parameter (repeatable; JSON values parsed).")
    p_quote.add_argument("--params-json", default="", help="JSON object or @file of parameters.")
    add_common_execution_args(p_quote, with_job_controls=False)
    p_quote.set_defaults(handler=_handle_quote)

    p_pricing = subparsers.add_parser("pricing", help="Fetch the public structured pricing catalog (GET /api/v2/pricing).")
    add_common_execution_args(p_pricing, with_job_controls=False)
    p_pricing.set_defaults(handler=_handle_pricing)

    p_upload = subparsers.add_parser("upload", help="Upload a local media/Spine file via POST /api/v2/assets.")
    p_upload.add_argument("file", help="Local file path.")
    p_upload.add_argument("--kind", "--purpose", dest="kind", choices=("image", "video", "audio", "spine"), default=None, help="Optional explicit asset kind.")
    p_upload.add_argument("--wait-ready", action=argparse.BooleanOptionalAction, default=True, help="Wait for async Spine conversion (default: true).")
    add_common_execution_args(p_upload, with_job_controls=False)
    p_upload.set_defaults(handler=_handle_upload)

    p_from_out = subparsers.add_parser("asset-from-output", help="Register a completed job's final output as a reusable input asset_id.")
    p_from_out.add_argument("job_id", help="Completed V2 job ID.")
    p_from_out.add_argument("--output-key", default=None, help="Exact output_key. Defaults to the primary key or unique primary role.")
    p_from_out.add_argument("--output-index", type=int, default=None, help="Optional zero-based index into the job's outputs[] list (resolves the declared output_key).")
    add_common_execution_args(p_from_out, with_job_controls=False)
    p_from_out.set_defaults(handler=_handle_asset_from_output)

    # Orthogonal domain command groups (100% visible in --help)
    images.register(subparsers)
    tools.register(subparsers)
    ui.register(subparsers)
    maps.register(subparsers)
    animations.register(subparsers)
    spine.register(subparsers)
    audio.register(subparsers)
    workspace.register(subparsers)

    return parser


def _handle_check(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    offline = bool(args.offline)

    pillow_ok = importlib.util.find_spec("PIL") is not None
    numpy_ok = importlib.util.find_spec("numpy") is not None
    scipy_ok = importlib.util.find_spec("scipy") is not None
    node_info = _probe_node_runtime()
    ffmpeg_ok = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))

    if not pillow_ok:
        if offline:
            warnings.append(
                "Optional Python package `Pillow` not detected; needed only for cloud AIGC commands, `scripts/normal-map.py`, and single-file WebP/GIF input in `vfx/`."
            )
        else:
            errors.append("Missing required Python package `Pillow`. Install with: python3 -m pip install requests Pillow")
    if not node_info["meets_v18"]:
        warnings.append(
            "Optional Node.js 18+ not detected; needed only for offline VFX Workshop (`vfx/`) and SFX Workshop (`sfx/`, zero npm install)."
        )
    if not (numpy_ok and scipy_ok):
        warnings.append("Optional `numpy`/`scipy` not detected; offline `scripts/normal-map.py` requires numpy, scipy, and Pillow.")

    if args.skip_integrity:
        integrity: dict[str, Any] = {"checked": False, "ok": True}
    else:
        integrity = _check_release_integrity(
            _SKILL_DIR,
            cli_version=MEOWA_CLI_VERSION,
            policy_version=ARTIFACT_POLICY_VERSION,
        )
        if not integrity.get("ok"):
            errors.append(
                "Skill directory failed release.json integrity check — replace the complete skills/game-assets/ directory from "
                f"{SKILL_UPDATE_URL}."
            )
        if integrity.get("extra_docs"):
            warnings.append(
                "Found extra Markdown files not listed in release.json (possible leftover from an older install): "
                + ", ".join(integrity["extra_docs"])
            )

    api_info: dict[str, Any] = {"reachable": None, "error": None}
    version_info: dict[str, Any] = {
        "installed": MEOWA_CLI_VERSION,
        "latest": None,
        "up_to_date": None,
        "upgrade_required": False,
        "update_url": SKILL_UPDATE_URL,
    }
    allow_dev_key = client.api_origin[1] in _LOOPBACK_API_HOSTS
    auth_source, token_kind = describe_auth_source(allow_dev_key=allow_dev_key)
    auth_info: dict[str, Any] = {
        "configured": auth_source != "missing",
        "source": auth_source,
        "token_kind": token_kind,
        "valid": None,
        "total_credits": None,
        "trial_credits": None,
        "error": None,
    }

    if not offline:
        prev_suppress = client.suppress_version_warnings
        client.suppress_version_warnings = True
        upgrade_required = False
        try:
            try:
                _, pricing_payload = client.request_json("GET", "/api/v2/pricing", auth_required=False)
                if not isinstance(pricing_payload, dict) or not any(
                    k in pricing_payload for k in ("currency", "operations", "categories")
                ):
                    api_info["reachable"] = False
                    api_info["error"] = "Unexpected /api/v2/pricing response payload (not a valid V2 pricing catalog)."
                    errors.append(api_info["error"])
                else:
                    api_info["reachable"] = True
            except SkillUpgradeRequiredError as exc:
                api_info["reachable"] = True
                upgrade_required = True
                version_info["up_to_date"] = False
                version_info["upgrade_required"] = True
                if client.last_latest_version:
                    version_info["latest"] = client.last_latest_version
                errors.append(sanitize_download_error_text(exc, limit=240))
            except Exception as exc:
                api_info["reachable"] = False
                api_info["error"] = sanitize_download_error_text(exc, limit=240)
                errors.append(f"Cannot reach Meowa API ({client.api_base}): {api_info['error']}")

            if api_info["reachable"] and not upgrade_required:
                if not auth_info["configured"]:
                    auth_info["valid"] = False
                    auth_info["error"] = (
                        "MEOWA_API_KEY (or MEOWART_API_KEY) is not configured in environment or .env. "
                        "Register at https://meowa.ai (free trial credits included) and create a key at https://meowa.ai/#/api-keys "
                        "for cloud AIGC commands, or run `meowa.py check --offline` to use bundled free local tools without an account."
                    )
                    errors.append(auth_info["error"])
                else:
                    try:
                        _, credits_payload = client.request_json("GET", "/api/v2/account/credits", auth_required=True)
                        parsed_total: int | float | None = None
                        if isinstance(credits_payload, dict):
                            for field in ("total_credits", "credits", "remaining_budget", "balance"):
                                if field in credits_payload and _is_numeric_credit(credits_payload[field]):
                                    parsed_total = credits_payload[field]
                                    break
                        if parsed_total is None:
                            auth_info["valid"] = None
                            auth_info["error"] = "Unexpected /api/v2/account/credits response payload (missing numeric balance)."
                            errors.append(auth_info["error"])
                        else:
                            auth_info["valid"] = True
                            auth_info["total_credits"] = parsed_total
                            if "trial_credits" in credits_payload and _is_numeric_credit(credits_payload["trial_credits"]):
                                auth_info["trial_credits"] = credits_payload["trial_credits"]
                    except SkillUpgradeRequiredError as exc:
                        upgrade_required = True
                        version_info["up_to_date"] = False
                        version_info["upgrade_required"] = True
                        if client.last_latest_version:
                            version_info["latest"] = client.last_latest_version
                        errors.append(sanitize_download_error_text(exc, limit=240))
                    except MeowaApiError as exc:
                        raw_code = sanitize_download_error_text(getattr(exc, "error_code", "") or "", limit=64)
                        code_suffix = f" ({raw_code})" if raw_code else ""
                        if exc.status_code == 403 and auth_info["token_kind"] == "task_token":
                            auth_info["valid"] = False
                            auth_info["error"] = (
                                f"Task-scoped token cannot read account credits (HTTP 403{code_suffix})."
                            )
                        elif exc.status_code in {401, 403}:
                            auth_info["valid"] = False
                            auth_info["error"] = (
                                f"API key rejected (HTTP {exc.status_code}{code_suffix}). "
                                "Verify or regenerate your key at https://meowa.ai/#/api-keys."
                            )
                        else:
                            # Server/transient HTTP errors (e.g. 503) do not prove the key is invalid.
                            auth_info["valid"] = None
                            auth_info["error"] = sanitize_download_error_text(exc, limit=240)
                        errors.append(auth_info["error"])
                    except Exception as exc:
                        auth_info["valid"] = None
                        auth_info["error"] = sanitize_download_error_text(exc, limit=240)
                        errors.append(f"API key validation could not complete: {auth_info['error']}")

            if api_info["reachable"] and not upgrade_required:
                observed_latest = client.last_latest_version
                if observed_latest and _parse_version_tuple(observed_latest) > _parse_version_tuple(MEOWA_CLI_VERSION):
                    version_info["latest"] = observed_latest
                    version_info["up_to_date"] = False
                    msg = (
                        f"Skill version is outdated (installed {MEOWA_CLI_VERSION}, latest {observed_latest}). "
                        f"Update the complete skills/game-assets/ directory from {SKILL_UPDATE_URL}."
                    )
                    if args.strict_version:
                        errors.append(msg)
                    else:
                        warnings.append(msg)
                elif version_info["up_to_date"] is None:
                    version_info["latest"] = observed_latest or MEOWA_CLI_VERSION
                    version_info["up_to_date"] = True
        finally:
            client.suppress_version_warnings = prev_suppress

    ok = not errors
    return {
        "ok": ok,
        "mode": "offline" if offline else "online",
        "api_base": client.api_base,
        "skill": {
            "name": "game-assets",
            "version": MEOWA_CLI_VERSION,
            "artifact_policy_version": ARTIFACT_POLICY_VERSION,
            "integrity": integrity,
        },
        "dependencies": {
            "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "requests": True,
            "pillow": pillow_ok,
            "node": node_info,
            "numpy": numpy_ok,
            "scipy": scipy_ok,
            "ffmpeg": ffmpeg_ok,
        },
        "api": api_info,
        "version": version_info,
        "auth": auth_info,
        "errors": errors,
        "warnings": warnings,
    }


def _has_analysis_result(job: dict[str, Any]) -> bool:
    result = job.get("result")
    return isinstance(result, dict) and result.get("analysis") is not None


def _is_ui_package_job(job: dict[str, Any]) -> bool:
    return str(job.get("workflow_name") or "").strip().lower() == "ui_package_gen"


def _handle_poll(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    job = client.get_job(args.job_id)
    status_val = str(job.get("status") or "").strip().lower()
    has_analysis = _has_analysis_result(job)
    require_ui_pkg = _is_ui_package_job(job)
    if args.download and status_val in _SUCCESS_STATUSES and (job.get("outputs") or has_analysis or require_ui_pkg):
        return client.collect_job_outputs(
            job_id=args.job_id,
            args=args,
            already_polled=job,
            allow_empty_outputs=has_analysis,
            require_ui_package=require_ui_pkg,
        )
    return _sanitize_job_view(job)


def _handle_wait(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    job = client.wait_job(args.job_id, max_wait=getattr(args, "wait_timeout", None))
    status_val = str(job.get("status") or "").strip().lower()
    has_analysis = _has_analysis_result(job)
    require_ui_pkg = _is_ui_package_job(job)
    if args.download and status_val in _SUCCESS_STATUSES and (job.get("outputs") or has_analysis or require_ui_pkg):
        return client.collect_job_outputs(
            job_id=args.job_id,
            args=args,
            already_polled=job,
            allow_empty_outputs=has_analysis,
            require_ui_package=require_ui_pkg,
        )
    return _sanitize_job_view(job)


def _sanitize_job_view(job: dict[str, Any]) -> dict[str, Any]:
    raw_error = job.get("error")
    safe_error = sanitize_download_error_text(raw_error, limit=300) if raw_error else None
    raw_stage = job.get("stage")
    safe_stage = sanitize_download_error_text(raw_stage, limit=120) if raw_stage else None
    view: dict[str, Any] = {
        "job_id": job.get("job_id") or job.get("api_job_id"),
        "status": job.get("status"),
        "stage": safe_stage,
        "job_type": job.get("job_type"),
        "workflow_name": job.get("workflow_name"),
        "error": safe_error,
        "output_count": len(job.get("outputs") or []) if isinstance(job.get("outputs"), list) else 0,
    }
    status_val = str(job.get("status") or "").strip().lower()
    result = job.get("result")
    if status_val in _SUCCESS_STATUSES and isinstance(result, dict):
        view.update(reskin_delivery(job))
        output_mode = result.get("output_mode")
        if isinstance(output_mode, str) and output_mode.strip().lower() in {"text", "json"}:
            view["output_mode"] = output_mode.strip().lower()
        if "analysis" in result and result["analysis"] is not None:
            raw_analysis = result["analysis"]
            if isinstance(raw_analysis, str):
                cleaned = sanitize_text_preserving_newlines(raw_analysis, limit=32000)
                if cleaned:
                    view["analysis"] = cleaned
            elif isinstance(raw_analysis, (dict, list)):
                view["analysis"] = sanitize_structured_value(raw_analysis)
    return view


def _handle_cancel(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    return _sanitize_job_view(client.cancel_job(args.job_id))


def _handle_jobs(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    payload = client.list_jobs(
        project_id=getattr(args, "project_id", None),
        thread_id=getattr(args, "thread_id", None),
        job_type=args.job_type,
        workflow_name=args.workflow_name,
        statuses=args.status or None,
        limit=args.limit,
        offset=args.offset,
    )
    items = [_sanitize_job_view(it) for it in (payload.get("items") or []) if isinstance(it, dict)]
    return {"items": items, "total": payload.get("total", len(items)), "limit": payload.get("limit", args.limit), "offset": payload.get("offset", args.offset)}


def _parse_kv_value(raw: str) -> Any:
    text = raw.strip()
    if text in {"true", "false", "null"} or (text and text[0] in '{["0123456789-'):
        try:
            return json.loads(text)
        except ValueError:
            pass
    return text


def _handle_quote(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    params: dict[str, Any] = {}
    if args.params_json:
        parsed = parse_json_arg(args.params_json, label="params_json")
        if not isinstance(parsed, dict):
            raise ValueError("--params-json must be a JSON object")
        params.update(parsed)
    for item in args.param:
        if "=" not in item:
            raise ValueError(f"invalid --param (expected KEY=VALUE): {item}")
        k, v = item.split("=", 1)
        params[k.strip()] = _parse_kv_value(v)
    return client.quote(args.operation, params)


def _handle_pricing(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    return client.get_pricing()


def _handle_upload(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    return client.upload_asset(
        args.file,
        kind=args.kind,
        project_id=getattr(args, "project_id", None),
        wait_ready=args.wait_ready,
    )


def _handle_asset_from_output(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    if args.output_index is not None and args.output_key is not None:
        raise CliUsageError("pass either --output-key or --output-index, not both")
    output_key = args.output_key
    if output_key is None:
        index = args.output_index
        if index is not None and index < 0:
            raise CliUsageError("--output-index must be >= 0")
        outputs = client.get_job(args.job_id).get("outputs")
        if not isinstance(outputs, list):
            outputs = []
        if index is None:
            keyed = [i for i, o in enumerate(outputs) if isinstance(o, dict) and o.get("output_key") == "primary"]
            primary = keyed or [i for i, o in enumerate(outputs) if isinstance(o, dict) and o.get("role") == "primary"]
            if len(primary) != 1:
                raise ValueError("No unique primary output. Choose --output-key or --output-index.")
            index = primary[0]
        if index >= len(outputs):
            raise ValueError(f"--output-index {index} out of range for job {args.job_id} ({len(outputs)} output(s))")
        selected = outputs[index]
        output_key = str((selected or {}).get("output_key") or "").strip() if isinstance(selected, dict) else ""
        if not output_key:
            raise ValueError(f"job {args.job_id} outputs[{index}] has no declared output_key")
    return client.asset_from_output(
        args.job_id,
        output_key=output_key,
        project_id=getattr(args, "project_id", None),
    )


def main(argv: list[str] | None = None, *, prepare_args=None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    # Fail-closed --quote enforcement BEFORE constructing client or making any I/O.
    if getattr(args, "quote", False) and not getattr(args, "_supports_quote", False):
        cmd_label = " ".join(
            part for part in (getattr(args, "command", None), getattr(args, "action", None)) if part
        ) or "this command"
        print(f"[ERROR] --quote is not supported for `{cmd_label}`.", file=sys.stderr)
        return 2

    try:
        if prepare_args is not None:
            prepare_args(args)
        api_base = resolve_api_base(args.api_base)
        explicit_api_base = bool(
            args.api_base
            or os.getenv("MEOWA_API_BASE", "").strip()
            or os.getenv("MEOWART_API_BASE", "").strip()
        )
        client = MeowaClient(
            api_base=api_base,
            timeout=args.timeout,
            wait_timeout=args.wait_timeout,
            verify=not args.insecure,
            as_json=bool(args.json),
            auto_route=should_enable_default_auto_routing(explicit_api_base=explicit_api_base),
        )
        result = args.handler(client, args)
        emit_result(result, as_json=bool(args.json))
        if isinstance(result, dict) and result.get("workflow_name") == "pixel_character_reskin" and result.get("partial_success"):
            print("[WARN] Partial reskin. Check delivered action IDs before reuse. Do not resubmit automatically.", file=sys.stderr)
            return 1
        if getattr(args, "command", None) == "check" and isinstance(result, dict) and not result.get("ok"):
            return 1
        return 0
    except CliUsageError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except SkillUpgradeRequiredError as exc:
        print(f"[UPGRADE REQUIRED] {exc}", file=sys.stderr)
        return 2
    except JobWaitTimeoutError as exc:
        if getattr(args, "json", False) and exc.payload:
            emit_result(exc.payload, as_json=True)
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("[WARN] Interrupted. No delivery confirmed for this attempt. Verify earlier files against their "
              "manifest and recover submitted jobs with wait <job_id>.", file=sys.stderr)
        return 130
    except (MeowaApiError, ValueError, TimeoutError, RuntimeError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
