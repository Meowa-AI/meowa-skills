#!/usr/bin/env python3
"""Meowa Game Assets V2 CLI — unified, modular entrypoint for /api/v2."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

# Ensure sibling `api/` package is importable whether invoked from repo root or skill dir.
_SKILL_DIR = Path(__file__).resolve().parent
if str(_SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(_SKILL_DIR))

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
    add_common_execution_args,
    emit_result,
    parse_json_arg,
    resolve_api_base,
)
from api.download import (  # noqa: E402
    sanitize_download_error_text,
    sanitize_structured_value,
    sanitize_text_preserving_newlines,
)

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
    p_from_out.add_argument("--output-key", default=None, help="Declared output_key (default: primary).")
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
    if args.output_index is not None:
        if args.output_index < 0:
            raise CliUsageError("--output-index must be >= 0")
        job = client.get_job(args.job_id)
        outputs = job.get("outputs")
        if not isinstance(outputs, list) or args.output_index >= len(outputs):
            count = len(outputs) if isinstance(outputs, list) else 0
            raise ValueError(
                f"--output-index {args.output_index} out of range for job {args.job_id} ({count} output(s))"
            )
        selected = outputs[args.output_index]
        output_key = str((selected or {}).get("output_key") or "").strip() if isinstance(selected, dict) else ""
        if not output_key:
            raise ValueError(f"job {args.job_id} outputs[{args.output_index}] has no declared output_key")
    else:
        output_key = args.output_key or "primary"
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
        client = MeowaClient(
            api_base=api_base,
            timeout=args.timeout,
            wait_timeout=args.wait_timeout,
            verify=not args.insecure,
            as_json=bool(args.json),
        )
        result = args.handler(client, args)
        emit_result(result, as_json=bool(args.json))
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
    except (MeowaApiError, ValueError, TimeoutError, RuntimeError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
