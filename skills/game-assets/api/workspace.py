"""Account, Custom Workflows, Game Designer, and Game Dev workbench commands."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import threading
import time
from typing import Any
from urllib.parse import quote
import uuid

import requests

from api.client import (
    CliUsageError,
    MeowaApiError,
    MeowaClient,
    add_common_execution_args,
    base_headers,
    build_common_job_fields,
    normalize_language,
    parse_json_arg,
    verified_account,
)
from api.download import (
    NoDrainRedirectSession,
    extract_response_abort_handles,
    parse_origin,
    prepare_validated_url,
    safe_close_response,
    validate_and_save_game_source_zip,
)
from api.routing import (
    DOMESTIC_API_BASE,
    DOMESTIC_API_ORIGIN,
    PRIMARY_API_BASE,
    PRIMARY_API_ORIGIN,
    TRANSIENT_GATEWAY_STATUSES,
    TRUSTED_PRODUCTION_API_ORIGINS,
    RouteAttemptMeta,
    assert_headers_allowed_for_origin,
    domestic_attempt_timeout,
    emit_routing_diagnostics_if_enabled,
    mark_domestic_edge_failure,
    observe_response_route_headers,
)

_ORIG_WORKSPACE_REQUESTS_POST = requests.post


def register(subparsers: argparse._SubParsersAction) -> None:
    _register_account(subparsers)
    _register_custom_workflow(subparsers)
    _register_game_designer(subparsers)
    _register_game_dev(subparsers)


# =========================================================================
# 1. account
# =========================================================================
def _register_account(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("account", help="Account identity, credits, benefits, media storage and palettes.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    identity = sp.add_parser("whoami", help="Show the API base, user ID and masked account email.")
    identity.add_argument("--expect-email", help="Fail if the authenticated account differs from this address.")
    add_common_execution_args(identity, with_job_controls=False)
    identity.set_defaults(handler=_handle_whoami)

    c = sp.add_parser("credits", help="Check credit balance (and optional summary).")
    c.add_argument("--include-summary", action=argparse.BooleanOptionalAction, default=False, help="Include detailed bucket summary.")
    add_common_execution_args(c, with_job_controls=False)
    c.set_defaults(handler=_handle_credits)

    cs = sp.add_parser("credits-summary", help="Get detailed credit bucket summary and active coupons.")
    add_common_execution_args(cs, with_job_controls=False)
    cs.set_defaults(handler=_handle_credits_summary)

    fc = sp.add_parser("free-credits", help="Check daily/risk free credit eligibility and website claim link.")
    add_common_execution_args(fc, with_job_controls=False)
    fc.set_defaults(handler=_handle_free_credits)

    bf = sp.add_parser("benefit", help="Read-only lookup of a daily member benefit quota (e.g. sfx_library_download).")
    bf.add_argument("benefit_key", help="Benefit key (e.g. sfx_library_download).")
    add_common_execution_args(bf, with_job_controls=False)
    bf.set_defaults(handler=_handle_benefit)

    msg = sp.add_parser("media-storage-get", help="Get preferred new-media storage site (auto|domestic|overseas).")
    add_common_execution_args(msg, with_job_controls=False)
    msg.set_defaults(handler=_handle_media_storage_get)

    mss = sp.add_parser("media-storage-set", help="Set preferred new-media storage site.")
    mss.add_argument("--media-storage-site", choices=("auto", "domestic", "overseas"), default="auto", help="Storage preference (default: auto).")
    add_common_execution_args(mss, with_job_controls=False)
    mss.set_defaults(handler=_handle_media_storage_set)

    rt = sp.add_parser("routing", help="Inspect detected exit-IP country, account route preference, and effective API/media route.")
    add_common_execution_args(rt, with_job_controls=False)
    rt.set_defaults(handler=_handle_account_routing)

    pl = sp.add_parser("palettes", help="List custom account palettes, quota, and pinned keys.")
    add_common_execution_args(pl, with_job_controls=False)
    pl.set_defaults(handler=_handle_palettes_list)

    pc = sp.add_parser("palette-create", help="Create a custom account color palette.")
    pc.add_argument("--name", required=True, help="Palette name.")
    pc.add_argument("--color", dest="colors", action="append", required=True, help="Hex color #RRGGBB (repeatable).")
    pc.add_argument("--source-format", default="manual", help="Source format label (default: manual).")
    add_common_execution_args(pc, with_job_controls=False)
    pc.set_defaults(handler=_handle_palette_create)

    pd = sp.add_parser("palette-delete", help="Delete a custom account palette by ID.")
    pd.add_argument("palette_id", help="Palette ID.")
    add_common_execution_args(pd, with_job_controls=False)
    pd.set_defaults(handler=_handle_palette_delete)

    pp = sp.add_parser("palette-pin", help="Pin or unpin a palette key.")
    pp.add_argument("--palette-key", required=True, help="Palette key.")
    pp.add_argument("--pinned", action=argparse.BooleanOptionalAction, default=True, help="Pin state (default: true).")
    add_common_execution_args(pp, with_job_controls=False)
    pp.set_defaults(handler=_handle_palette_pin)


def _handle_whoami(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    return verified_account(client, args.expect_email)


def _handle_credits(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    params = {"include": "summary"} if args.include_summary else None
    _, payload = client.request_json("GET", "/api/v2/account/credits", params=params, auth_required=True)
    return payload


def _handle_credits_summary(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/account/credits/summary", auth_required=True)
    return payload


def _handle_free_credits(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/account/free-credits", auth_required=True)
    return {**payload, "browser_claim_url": "https://meowa.ai/canvas?free_credits=1"}


def _handle_benefit(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json(
        "GET",
        f"/api/v2/account/benefits/{quote(args.benefit_key.strip(), safe='')}",
        auth_required=True,
    )
    return payload


def _handle_media_storage_get(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/account/media-storage", auth_required=True)
    return payload


def _handle_media_storage_set(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json(
        "PUT",
        "/api/v2/account/media-storage",
        json_body={"media_storage_site": args.media_storage_site},
        auth_required=True,
    )
    return payload


def _handle_account_routing(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/account/routing", auth_required=True)
    meta = client.last_route_meta
    if meta is not None:
        return {
            **payload,
            "api_host": meta.api_host,
            "fallback": meta.fallback,
        }
    return payload


def _handle_palettes_list(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/account/palettes", auth_required=True)
    return payload


def _handle_palette_create(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json(
        "POST",
        "/api/v2/account/palettes",
        json_body={"name": args.name, "colors": list(args.colors), "source_format": args.source_format},
        auth_required=True,
    )
    return payload


def _handle_palette_delete(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json(
        "DELETE",
        f"/api/v2/account/palettes/{quote(args.palette_id.strip(), safe='')}",
        auth_required=True,
    )
    return payload


def _handle_palette_pin(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json(
        "POST",
        "/api/v2/account/palettes/pins",
        json_body={"palette_key": args.palette_key, "pinned": args.pinned},
        auth_required=True,
    )
    return payload


# =========================================================================
# 2. custom-workflow
# =========================================================================
def _register_custom_workflow(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("custom-workflow", help="Account-authorized custom workflow templates.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    t = sp.add_parser("templates", help="List custom workflows authorized for the authenticated account.")
    add_common_execution_args(t, with_job_controls=False)
    t.set_defaults(handler=_handle_cw_templates)

    g = sp.add_parser("generate", help="Run an authorized custom workflow template.")
    g.add_argument("--workflow-id", required=True, help="Authorized custom workflow ID.")
    g.add_argument("--template", required=True, help="Template ID within the workflow.")
    g.add_argument("--params-json", default="{}", help="JSON object or @file of template parameter values.")
    g.add_argument("--upload", action="append", default=[], help="File upload slot FIELD=PATH_OR_ASSET_ID (repeatable).")
    g.add_argument("--schema-version", default=None, help="Optional schema version.")
    add_common_execution_args(g)
    g.set_defaults(handler=_handle_cw_generate)


def _handle_cw_templates(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/custom-workflows/templates", auth_required=True)
    return payload


def _handle_cw_generate(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    raw_values = parse_json_arg(args.params_json, label="params_json") or {}
    if not isinstance(raw_values, dict):
        raise ValueError("--params-json must be a JSON object")

    upload_asset_ids: dict[str, str] = {}
    if not quote_only:
        for spec in args.upload:
            if "=" not in spec:
                raise ValueError(f"invalid --upload spec (expected FIELD=PATH_OR_ASSET_ID): {spec}")
            field, path_or_id = spec.split("=", 1)
            upload_asset_ids[field.strip()] = client.ensure_asset_id(path_or_id.strip(), project_id=project_id)

    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "workflow_id": args.workflow_id,
        "template_id": args.template,
        "values": raw_values,
        "upload_asset_ids": upload_asset_ids,
    }
    if args.schema_version:
        body["schema_version"] = args.schema_version
    quote_params: dict[str, Any] | None = None
    if quote_only:
        quote_params = {"workflow_id": args.workflow_id, "template_id": args.template}
        if raw_values:
            quote_params["values"] = raw_values
    return client.submit_and_run(
        "/api/v2/custom-workflows/template-generate",
        body,
        args=args,
        operation="custom-workflows/template-generate",
        quote_params=quote_params,
        quote_auth_required=True,
        slug_seed=f"{args.workflow_id}-{args.template}",
    )


# =========================================================================
# 3. game-designer
# =========================================================================
def _register_game_designer(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("game-designer", help="Persistent Game Designer planning runs and design Markdown documents.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    al = sp.add_parser("allowance", help="Check monthly free Game Designer token/credit allowance.")
    add_common_execution_args(al, with_job_controls=False)
    al.set_defaults(handler=_handle_gd_allowance)

    ar = sp.add_parser("active-run", help="Check active Game Designer run for a project.")
    add_common_execution_args(ar, with_job_controls=False)
    ar.set_defaults(handler=_handle_gd_active_run)

    run = sp.add_parser("run", help="Start a Game Designer planning run or answer an ask_user prompt.")
    run.add_argument("--prompt", default=None, help="Planning brief or follow-up message.")
    run.add_argument("--kind", choices=("user_message", "ask_user_submission"), default="user_message", help="Turn kind (default: user_message).")
    run.add_argument("--selected-option", action="append", default=[], help="Selected ask_user option ID (repeatable).")
    run.add_argument("--free-text", default=None, help="Free-text answer for ask_user_submission.")
    run.add_argument("--context-doc", default=None, help="Optional focused document path.")
    run.add_argument("--supersede", action=argparse.BooleanOptionalAction, default=False, help="Supersede active run.")
    run.add_argument("--language", default=None, help="Response language (zh|en|zh-TW|vi|ja; omit on follow-up turns to keep thread setting).")
    run.add_argument("--quality", choices=("quick", "standard", "thorough"), default=None, help="Planning depth (quick|standard|thorough; omit on follow-up turns to keep thread setting).")
    run.add_argument("--budget-cap", type=int, choices=(50, 100, 200, 500), default=None, help="Tool budget cap credits (50|100|200|500; omit on follow-up turns to keep thread setting).")
    run.add_argument("--auto-execute-tools", action=argparse.BooleanOptionalAction, default=None, help="Auto-execute tools (omit on follow-up turns to keep thread setting).")
    run.add_argument("--confirm-paid-tools", action=argparse.BooleanOptionalAction, default=None, help="Confirm paid tools before execution (omit on follow-up turns to keep thread setting).")
    add_common_execution_args(run)
    run.set_defaults(handler=_handle_gd_run)

    rep = sp.add_parser("replace", help="Replace a previous user message and re-run from that point.")
    rep.add_argument("--message-id", required=True, help="Message ID to replace.")
    rep.add_argument("--prompt", required=True, help="Replacement message prompt.")
    rep.add_argument("--language", default=None, help="Optional response language override (zh|en|zh-TW|vi|ja; omit to keep thread setting).")
    add_common_execution_args(rep, supports_quote=False)
    rep.set_defaults(handler=_handle_gd_replace)

    ev = sp.add_parser("events", help="Fetch cursor-paginated events for a Game Designer run.")
    ev.add_argument("job_id", help="Game Designer job ID.")
    ev.add_argument("--after-seq", type=int, default=0, help="Cursor sequence number (default: 0).")
    ev.add_argument("--limit", type=int, default=200, help="Max events (default: 200).")
    add_common_execution_args(ev, with_job_controls=False)
    ev.set_defaults(handler=_handle_gd_events)

    dt = sp.add_parser("docs-tree", help="List persisted design Markdown documents for a project.")
    add_common_execution_args(dt, with_job_controls=False)
    dt.set_defaults(handler=_handle_gd_docs_tree)

    dg = sp.add_parser("docs-get", help="Read one persisted design Markdown document.")
    dg.add_argument("--path", required=True, help="Document path inside project design docs.")
    dg.add_argument("--revision", type=int, default=None, help="Optional historical revision number.")
    add_common_execution_args(dg, with_job_controls=False)
    dg.set_defaults(handler=_handle_gd_docs_get)

    dp = sp.add_parser("docs-put", help="Update a persisted design Markdown document with optimistic locking.")
    dp.add_argument("--path", required=True, help="Document path.")
    dp.add_argument("--base-revision", type=int, required=True, help="Expected current revision.")
    dp.add_argument("--content-file", required=True, help="Local Markdown file to upload.")
    add_common_execution_args(dp, with_job_controls=False)
    dp.set_defaults(handler=_handle_gd_docs_put)

    dv = sp.add_parser("docs-versions", help="List revision history for one design document.")
    dv.add_argument("--path", required=True, help="Document path.")
    add_common_execution_args(dv, with_job_controls=False)
    dv.set_defaults(handler=_handle_gd_docs_versions)

    rr = sp.add_parser("report-refs", help="List industry report references attached to a design project.")
    add_common_execution_args(rr, with_job_controls=False)
    rr.set_defaults(handler=_handle_gd_report_refs)

    pd = sp.add_parser("project-delete", help="Delete one owner-authorized Game Designer project.")
    add_common_execution_args(pd, with_job_controls=False)
    pd.set_defaults(handler=_handle_gd_project_delete)

    cn = sp.add_parser("cancel", help="Gracefully cancel a Game Designer job.")
    cn.add_argument("job_id", help="Game Designer job ID.")
    add_common_execution_args(cn, with_job_controls=False)
    cn.set_defaults(handler=_handle_gd_cancel)


def _require_project_id(args: argparse.Namespace) -> str:
    pid = str(getattr(args, "project_id", None) or "").strip()
    if not pid:
        raise ValueError("--project-id is required")
    return pid


def _handle_gd_allowance(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/game-designer/allowance", auth_required=True)
    return payload


def _handle_gd_active_run(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = getattr(args, "project_id", None)
    params = {"project_id": pid} if pid else None
    _, payload = client.request_json("GET", "/api/v2/game-designer/active-run", params=params, auth_required=True)
    return payload


def _handle_gd_run(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "kind": args.kind,
        "selected_option_ids": list(args.selected_option),
        "supersede": args.supersede,
    }
    if args.language is not None:
        body["language"] = normalize_language(args.language, default="zh")
    agent_settings: dict[str, Any] = {}
    if args.quality is not None:
        agent_settings["quality"] = args.quality
    if args.budget_cap is not None:
        agent_settings["budget_cap_credits"] = args.budget_cap
    if args.auto_execute_tools is not None:
        agent_settings["auto_execute_tools"] = args.auto_execute_tools
    if args.confirm_paid_tools is not None:
        agent_settings["confirm_paid_tools"] = args.confirm_paid_tools
    if agent_settings:
        body["agent_settings"] = agent_settings
    if args.prompt is not None:
        body["prompt"] = args.prompt
    if args.free_text is not None:
        body["free_text"] = args.free_text
    if args.context_doc is not None:
        body["context_document_path"] = args.context_doc
    return client.submit_and_run(
        "/api/v2/game-designer/runs",
        body,
        args=args,
        operation="game-designer/runs",
        quote_params={},
        slug_seed="game-designer",
        allow_empty_outputs=True,
    )


def _handle_gd_replace(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    body: dict[str, Any] = {
        "prompt": args.prompt,
    }
    if args.language is not None:
        body["language"] = normalize_language(args.language, default="zh")
    if getattr(args, "thread_id", None):
        body["thread_id"] = str(args.thread_id).strip()
    if getattr(args, "idempotency_key", None):
        body["client_operation_id"] = str(args.idempotency_key).strip()
    if getattr(args, "max_credits", None) is not None:
        body["max_credits"] = int(args.max_credits)
    return client.submit_and_run(
        f"/api/v2/game-designer/projects/{quote(pid, safe='')}/messages/{quote(args.message_id.strip(), safe='')}/replace",
        body,
        args=args,
        slug_seed="game-designer-replace",
        allow_empty_outputs=True,
    )


def _handle_gd_events(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json(
        "GET",
        f"/api/v2/game-designer/runs/{quote(args.job_id.strip(), safe='')}/events",
        params={"after_seq": args.after_seq, "limit": args.limit},
        auth_required=True,
    )
    return payload


def _handle_gd_docs_tree(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json("GET", f"/api/v2/game-designer/projects/{quote(pid, safe='')}/docs", auth_required=True)
    return payload


def _handle_gd_docs_get(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    params: dict[str, Any] = {"path": args.path}
    if args.revision is not None:
        params["revision"] = args.revision
    _, payload = client.request_json(
        "GET",
        f"/api/v2/game-designer/projects/{quote(pid, safe='')}/docs/file",
        params=params,
        auth_required=True,
    )
    return payload


def _handle_gd_docs_put(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    content = Path(args.content_file).expanduser().read_text(encoding="utf-8")
    _, payload = client.request_json(
        "PUT",
        f"/api/v2/game-designer/projects/{quote(pid, safe='')}/docs/file",
        params={"path": args.path},
        json_body={"base_revision": args.base_revision, "content": content},
        auth_required=True,
    )
    return payload


def _handle_gd_docs_versions(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json(
        "GET",
        f"/api/v2/game-designer/projects/{quote(pid, safe='')}/docs/versions",
        params={"path": args.path},
        auth_required=True,
    )
    return payload


def _handle_gd_report_refs(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json(
        "GET",
        f"/api/v2/game-designer/projects/{quote(pid, safe='')}/report-references",
        auth_required=True,
    )
    return payload


def _handle_gd_project_delete(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json(
        "DELETE",
        f"/api/v2/game-designer/projects/{quote(pid, safe='')}",
        auth_required=True,
    )
    return payload


def _handle_gd_cancel(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    return client.cancel_job(args.job_id)


# =========================================================================
# 4. game-dev
# =========================================================================
def _register_game_dev(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("game-dev", help="Developer beta TypeScript/Three.js game workbench.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    cap = sp.add_parser("capabilities", help="Check if Game Development workbench is enabled.")
    add_common_execution_args(cap, with_job_controls=False)
    cap.set_defaults(handler=_handle_gdev_capabilities)

    ls = sp.add_parser("list", help="List owned Game Development projects.")
    ls.add_argument("--q", default="", help="Search query (<=512 chars).")
    ls.add_argument("--limit", type=int, default=24, help="Page size 1..24 (default: 24).")
    ls.add_argument("--offset", type=int, default=0, help="Pagination offset (default: 0).")
    add_common_execution_args(ls, with_job_controls=False)
    ls.set_defaults(handler=_handle_gdev_list)

    cr = sp.add_parser("create", help="Create a new Game Development project from an idea prompt.")
    cr.add_argument("--prompt", required=True, help="Initial game idea prompt (1..8000 chars).")
    add_common_execution_args(cr, with_job_controls=False)
    cr.set_defaults(handler=_handle_gdev_create)

    op = sp.add_parser("open", help="Open or ensure the active workspace session for a game project.")
    add_common_execution_args(op, with_job_controls=False)
    op.set_defaults(handler=_handle_gdev_open)

    rd = sp.add_parser("read", help="Read activity stream events after a replay cursor.")
    rd.add_argument("--after", type=int, default=0, help="Replay event cursor (default: 0).")
    add_common_execution_args(rd, with_job_controls=False)
    rd.set_defaults(handler=_handle_gdev_read)

    rn = sp.add_parser("run", help="Submit one development turn to the game project.")
    rn.add_argument("--prompt", required=True, help="Development instruction (1..8000 chars).")
    rn.add_argument("--request-id", default="", help="Optional stable request ID (16..64 chars).")
    rn.add_argument("--idempotency-key", default=argparse.SUPPRESS, help="Idempotency key bridged to request_id (16..64 chars).")
    add_common_execution_args(rn, with_job_controls=False)
    rn.set_defaults(handler=_handle_gdev_run)

    cn = sp.add_parser("cancel", help="Cancel a running game development turn.")
    cn.add_argument("--turn-id", required=True, help="Turn ID to cancel.")
    add_common_execution_args(cn, with_job_controls=False)
    cn.set_defaults(handler=_handle_gdev_cancel)

    pv = sp.add_parser("preview", help="Create or refresh the private playable preview URL.")
    add_common_execution_args(pv, with_job_controls=False)
    pv.set_defaults(handler=_handle_gdev_preview)

    ex = sp.add_parser("export", help="Download and validate the owned project source ZIP.")
    add_common_execution_args(ex, with_job_controls=False)
    ex.set_defaults(handler=_handle_gdev_export)

    pb = sp.add_parser("publication", help="Inspect current publication state for a game project.")
    add_common_execution_args(pb, with_job_controls=False)
    pb.set_defaults(handler=_handle_gdev_publication)

    pub = sp.add_parser("publish", help="Explicitly publish a verified build publicly.")
    pub.add_argument("--revision", type=int, required=True)
    pub.add_argument("--generation", type=int, required=True)
    pub.add_argument("--build-id", required=True)
    add_common_execution_args(pub, with_job_controls=False)
    pub.set_defaults(handler=_handle_gdev_publish)

    unp = sp.add_parser("unpublish", help="Unpublish a publicly accessible build.")
    unp.add_argument("--revision", type=int, required=True)
    unp.add_argument("--generation", type=int, required=True)
    add_common_execution_args(unp, with_job_controls=False)
    unp.set_defaults(handler=_handle_gdev_unpublish)

    ast = sp.add_parser("assets", help="List assets imported into the game project.")
    add_common_execution_args(ast, with_job_controls=False)
    ast.set_defaults(handler=_handle_gdev_assets)

    imp = sp.add_parser("import-asset", help="Import an image asset into the game project via V2 asset_id (or local file) or source_url.")
    imp.add_argument("--source", default=None, help="Local image path or V2 asset_id to import.")
    imp.add_argument("--source-url", default=None, help="Alternative authorized source URL.")
    add_common_execution_args(imp, with_job_controls=False)
    imp.set_defaults(handler=_handle_gdev_import_asset)


def _handle_gdev_capabilities(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/game-dev/capabilities", auth_required=True)
    return {"enabled": payload.get("enabled") is True}


def _handle_gdev_list(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    if not 1 <= args.limit <= 24 or args.offset < 0 or len(args.q) > 512:
        raise ValueError("invalid game pagination")
    _, payload = client.request_json(
        "GET",
        "/api/v2/game-dev/projects",
        params={"q": args.q.strip(), "limit": args.limit, "offset": args.offset},
        auth_required=True,
    )
    return payload


def _handle_gdev_create(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    prompt = args.prompt.strip()
    if not 1 <= len(prompt) <= 8000:
        raise ValueError("prompt must contain 1 to 8000 characters")
    title = prompt.split("\n", 1)[0].rstrip("\r")[:40].strip()
    project_id = str(getattr(args, "project_id", None) or "").strip() or str(uuid.uuid4())
    _, payload = client.request_json(
        "POST",
        "/api/v2/game-dev/projects",
        json_body={"id": project_id, "title": title, "initial_prompt": prompt},
        auth_required=True,
    )
    return {"project_id": payload.get("id", project_id), "title": title}


def _handle_gdev_open(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json("POST", f"/api/v2/game-dev/projects/{quote(pid, safe='')}/session", json_body={}, auth_required=True)
    return payload


def _handle_gdev_read(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    if not 0 <= args.after <= 9007199254740991:
        raise ValueError("invalid replay cursor")
    _, payload = client.request_json(
        "GET",
        f"/api/v2/game-dev/projects/{quote(pid, safe='')}/session",
        params={"after": args.after},
        auth_required=True,
    )
    return payload


def _handle_gdev_run(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    prompt = args.prompt.strip()
    req_arg = str(args.request_id or "").strip()
    idem_arg = str(getattr(args, "idempotency_key", None) or "").strip()
    if req_arg and idem_arg and req_arg != idem_arg:
        raise CliUsageError(
            "--request-id and --idempotency-key conflict; supply only one or pass matching values"
        )
    req_id = req_arg or idem_arg or str(uuid.uuid4())
    if not 1 <= len(prompt) <= 8000 or not re.fullmatch(r"[a-zA-Z0-9-]{16,64}", req_id):
        raise ValueError("invalid prompt or request_id (must be 16..64 alphanumeric/hyphen chars)")
    _, payload = client.request_json(
        "POST",
        f"/api/v2/game-dev/projects/{quote(pid, safe='')}/turns",
        json_body={"prompt": prompt, "request_id": req_id},
        extra_headers={"Idempotency-Key": req_id},
        auth_required=True,
        is_paid_submission=True,
    )
    return payload


def _handle_gdev_cancel(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json(
        "POST",
        f"/api/v2/game-dev/projects/{quote(pid, safe='')}/turns/{quote(args.turn_id.strip(), safe='')}/cancel",
        json_body={},
        auth_required=True,
    )
    return payload


def _handle_gdev_preview(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json("POST", f"/api/v2/game-dev/projects/{quote(pid, safe='')}/preview", json_body={}, auth_required=True)
    return payload


def _handle_gdev_export(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    path = f"/api/v2/game-dev/projects/{quote(pid, safe='')}/source"
    token = client.ensure_auth()
    headers = base_headers(token)
    maximum = 32 * 1024 ** 2 + 2000 * 1200
    started = time.monotonic()
    total_deadline = started + max(float(client.timeout), 300.0)
    socket_timeout = min(15.0, max(0.001, float(client.timeout)))

    remaining_before = total_deadline - time.monotonic()
    if remaining_before <= 0:
        raise TimeoutError("source export transfer deadline exceeded")
    req_timeout = min(float(client.timeout), remaining_before)

    targets: list[tuple[str, tuple[str, str, int], float | tuple[float, float], str]] = []
    intended_route = "domestic" if client.api_origin == DOMESTIC_API_ORIGIN else "overseas"
    if client._can_use_auto_routing(token):
        state = client._ensure_route_state(token)
        intended_route = state.effective_route
        if intended_route == "domestic" and state.breaker_until_ms <= int(time.time() * 1000):
            targets.append(
                (
                    DOMESTIC_API_BASE,
                    DOMESTIC_API_ORIGIN,
                    domestic_attempt_timeout("POST", path, req_timeout),
                    "domestic",
                )
            )
        targets.append((PRIMARY_API_BASE, PRIMARY_API_ORIGIN, req_timeout, "overseas"))
    else:
        targets.append((client.api_base, client.api_origin, req_timeout, intended_route))

    session: requests.Session | None = None
    response: Any = None
    timer: threading.Timer | None = None
    deadline_triggered = threading.Event()
    attempts = 0
    used_fallback = False
    actual_route = intended_route
    actual_host = client.api_origin[1]
    try:
        for idx, (target_base, target_origin, attempt_timeout, route_name) in enumerate(targets):
            remaining_attempt = total_deadline - time.monotonic()
            if remaining_attempt <= 0:
                raise TimeoutError("source export transfer deadline exceeded")
            if isinstance(attempt_timeout, tuple):
                bounded_attempt_timeout: float | tuple[float, float] = (
                    min(float(attempt_timeout[0]), remaining_attempt),
                    min(float(attempt_timeout[1]), remaining_attempt),
                )
            else:
                bounded_attempt_timeout = min(float(attempt_timeout), remaining_attempt)
            attempts += 1
            actual_route = route_name
            actual_host = target_origin[1]
            assert_headers_allowed_for_origin(headers, target_origin)
            url = client._build_url_for_base(target_base, target_origin, path)
            prepared_url, prepared_origin = prepare_validated_url(url, method="POST")
            if prepared_origin != target_origin:
                raise ValueError("refusing export request to mismatched origin")
            try:
                if requests.post is _ORIG_WORKSPACE_REQUESTS_POST:
                    session = NoDrainRedirectSession(loopback=target_origin[1] in {"127.0.0.1", "localhost", "::1"})
                    prepared_req = session.prepare_request(
                        requests.Request("POST", prepared_url, json={}, headers=headers)
                    )
                    if parse_origin(str(prepared_req.url or "")) != target_origin:
                        raise ValueError("refusing export request whose transport-prepared origin changed")
                    response = session.send_prepared(
                        prepared_req,
                        timeout=bounded_attempt_timeout,
                        verify=client.verify,
                        stream=True,
                    )
                else:
                    response = requests.post(
                        prepared_url,
                        json={},
                        headers=headers,
                        timeout=bounded_attempt_timeout,
                        verify=client.verify,
                        stream=True,
                        allow_redirects=False,
                    )
            except requests.RequestException:
                safe_close_response(response)
                response = None
                if session is not None:
                    session.close()
                    session = None
                if target_origin == DOMESTIC_API_ORIGIN and idx + 1 < len(targets):
                    mark_domestic_edge_failure(token)
                    used_fallback = True
                    continue
                raise

            status_code = int(getattr(response, "status_code", 0) or 0)
            if (
                target_origin == DOMESTIC_API_ORIGIN
                and idx + 1 < len(targets)
                and status_code in TRANSIENT_GATEWAY_STATUSES
            ):
                mark_domestic_edge_failure(token)
                used_fallback = True
                safe_close_response(response)
                response = None
                if session is not None:
                    session.close()
                    session = None
                continue
            break

        if client.api_origin in TRUSTED_PRODUCTION_API_ORIGINS:
            observe_response_route_headers(token, getattr(response, "headers", None))
        client.last_route_meta = RouteAttemptMeta(
            intended_route=intended_route,
            actual_route=actual_route,
            api_host=actual_host,
            fallback=bool(used_fallback or (client._can_use_auto_routing(token) and intended_route == "domestic" and actual_route != "domestic")),
            attempts=attempts,
            latency_ms=max(0, int((time.monotonic() - started) * 1000)),
        )
        emit_routing_diagnostics_if_enabled(client.last_route_meta)

        if 300 <= int(getattr(response, "status_code", 0) or 0) < 400:
            raise MeowaApiError("source_export_unavailable", status_code=response.status_code)
        raw_ct = ""
        if hasattr(response.headers, "items"):
            for hk, hv in response.headers.items():
                if str(hk).strip().lower() == "content-type":
                    raw_ct = str(hv or "")
                    break
        ct = raw_ct.split(";", 1)[0].strip().lower()
        if response.status_code != 200 or ct != "application/zip":
            raise MeowaApiError("source_export_unavailable", status_code=response.status_code)

        remaining_body = total_deadline - time.monotonic()
        if remaining_body <= 0:
            raise TimeoutError("source export transfer deadline exceeded")
        raw_socket, abort_fn = extract_response_abort_handles(response)
        if raw_socket is not None:
            try:
                raw_socket.settimeout(min(socket_timeout, max(0.001, remaining_body)))
            except OSError:
                pass
        if abort_fn is not None:
            def _on_deadline() -> None:
                deadline_triggered.set()
                abort_fn()

            timer = threading.Timer(max(0.001, remaining_body), _on_deadline)
            timer.daemon = True
            timer.start()

        content = bytearray()
        try:
            for chunk in response.iter_content(chunk_size=65536):
                if deadline_triggered.is_set() or time.monotonic() >= total_deadline:
                    raise TimeoutError("source export transfer deadline exceeded")
                if chunk:
                    content.extend(chunk)
                    if len(content) > maximum:
                        raise ValueError("source_export_limit")
                if raw_socket is not None:
                    try:
                        raw_socket.settimeout(min(socket_timeout, max(0.001, total_deadline - time.monotonic())))
                    except OSError:
                        pass
        except (OSError, requests.RequestException) as stream_exc:
            if deadline_triggered.is_set() or time.monotonic() >= total_deadline:
                raise TimeoutError("source export transfer deadline exceeded") from stream_exc
            raise
    finally:
        if timer is not None:
            timer.cancel()
        safe_close_response(response)
        if session is not None:
            session.close()

    if deadline_triggered.is_set() or time.monotonic() >= total_deadline:
        raise TimeoutError("source export transfer deadline exceeded")
    dest = Path(getattr(args, "output_dir", None) or getattr(args, "out", None) or ".").expanduser()
    saved = validate_and_save_game_source_zip(bytes(content), dest)
    return {"project_id": pid, "source_file": str(saved)}


def _handle_gdev_publication(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json("GET", f"/api/v2/game-dev/projects/{quote(pid, safe='')}/publication", auth_required=True)
    return payload


def _handle_gdev_publish(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json(
        "POST",
        f"/api/v2/game-dev/projects/{quote(pid, safe='')}/publication",
        json_body={"revision": args.revision, "generation": args.generation, "build_id": args.build_id},
        auth_required=True,
    )
    return payload


def _handle_gdev_unpublish(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json(
        "POST",
        f"/api/v2/game-dev/projects/{quote(pid, safe='')}/publication/unpublish",
        json_body={"revision": args.revision, "generation": args.generation},
        auth_required=True,
    )
    return payload


def _handle_gdev_assets(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    _, payload = client.request_json("GET", f"/api/v2/game-dev/projects/{quote(pid, safe='')}/assets", auth_required=True)
    return payload


def _handle_gdev_import_asset(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = _require_project_id(args)
    body: dict[str, Any] = {}
    if args.source:
        body["asset_id"] = client.ensure_asset_id(args.source, kind="image", project_id=None)
    elif args.source_url:
        body["source_url"] = args.source_url
    else:
        raise ValueError("either --source or --source-url is required")
    _, payload = client.request_json(
        "POST",
        f"/api/v2/game-dev/projects/{quote(pid, safe='')}/assets",
        json_body=body,
        auth_required=True,
    )
    return payload
