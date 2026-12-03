"""Spine 2D skeleton commands: meowa.py spine {templates, generate, inspect, part-edit, part-replace, atlas-cleanup, full-reskin, full-reskin-estimate, editor-rebind, editor-export-runtime, editor-export-project, editor-open}."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from api.client import (
    MeowaClient,
    add_common_execution_args,
    build_common_job_fields,
    make_model_type,
    parse_json_arg,
)
from api.download import safe_slug

_MODEL_ALL = make_model_type(("image-2.5", "image-2.6", "nano-banana"))
_MODEL_NB_25 = make_model_type(("nano-banana", "image-2.5"))


def _safe_spine_display_slug(display_name: str | None) -> str:
    raw = str(display_name or "").strip()
    if not raw:
        return "spine"
    cleaned = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in raw)
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    cleaned = cleaned.strip("_-")
    if not cleaned:
        return "spine"
    return safe_slug(cleaned)
_SPINE_TEMPLATES = (
    "character_template_slim",
    "character_template_2head_celestial_librarian",
    "character_template_2head_moon_jellyfish_cartographer",
    "character_template_2head_clockwork_orchard_warden",
    "character_template_2head_desert_glassblower_alchemist",
    "character_template_2head_deep_sea_choir_conductor",
)


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("spine", help="Spine 2D character generation, inspection, part edit/replace, reskin, and editor export.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    # 1. templates
    t = sp.add_parser("templates", help="List built-in 2-head and 4-head Spine templates.")
    add_common_execution_args(t, with_job_controls=False)
    t.set_defaults(handler=_handle_templates)

    # 2. generate
    gen = sp.add_parser("generate", help="Generate a reskinned Spine character package from a built-in template.")
    gen.add_argument("--prompt", required=True, help="Character appearance description.")
    gen.add_argument("--template", default="character_template_2head_celestial_librarian", choices=_SPINE_TEMPLATES, help="Spine template ID (default: character_template_2head_celestial_librarian).")
    gen.add_argument("--model", type=_MODEL_ALL, default="image-2.5", help="Model (2-head: image-2.5|image-2.6; 4-head slim: image-2.5|nano-banana; default: image-2.5).")
    gen.add_argument("--resolution", choices=("1K", "2K", "4K"), default="2K", help="Export resolution tier (default: 2K).")
    gen.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="detailed", help="Package quality tier (default: detailed).")
    gen.add_argument("--weapon", choices=("auto", "yes", "no"), default="auto", help="Weapon visibility (default: auto).")
    gen.add_argument("--hair", choices=("auto", "short_hair", "long_hair", "twin_tail", "single_ponytail"), default="auto", help="Hair style preset (default: auto).")
    gen.add_argument("--outfit", choices=("auto", "pants", "short_skirt", "long_skirt"), default="auto", help="Outfit preset (default: auto).")
    gen.add_argument("--ref", action="append", default=[], help="Optional reference image path or V2 asset_id (at most 1).")
    add_common_execution_args(gen)
    gen.set_defaults(handler=_handle_generate)

    # 3. inspect
    ins = sp.add_parser("inspect", help="Inspect editable atlas parts inside a Spine ZIP package.")
    ins.add_argument("--source", required=True, help="Spine ZIP file path or V2 asset_id.")
    add_common_execution_args(ins, with_job_controls=False)
    ins.set_defaults(handler=_handle_inspect)

    # 4. part-edit
    pe = sp.add_parser("part-edit", help="AI redraw 1..40 selected Spine atlas parts.")
    pe.add_argument("--source", required=True, help="Spine ZIP path or V2 asset_id.")
    pe.add_argument("--prompt", required=True, help="Part edit instruction.")
    pe.add_argument("--selected-parts", required=True, help="JSON array or @file of [{page, name, index}].")
    pe.add_argument("--ref", action="append", default=[], help="Optional reference image path or V2 asset_id (at most 1).")
    pe.add_argument("--display-name", default="Spine", help="Display name (default: Spine).")
    pe.add_argument("--skin-name", default=None, help="Optional skin name.")
    pe.add_argument("--model", type=_MODEL_NB_25, default="nano-banana", help="Model (default: nano-banana).")
    pe.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Resolution tier (default: 1K).")
    pe.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="standard", help="Quality tier (default: standard).")
    add_common_execution_args(pe)
    pe.set_defaults(handler=_handle_part_edit)

    # 5. part-replace
    pr = sp.add_parser("part-replace", help="Replace one Spine part directly with a static image (no AI generation).")
    pr.add_argument("--source", required=True, help="Spine ZIP path or V2 asset_id.")
    pr.add_argument("--selected-parts", required=True, help="JSON array or @file with the target part [{page, name, index}].")
    pr.add_argument("--replacement", required=True, help="Replacement static image path or V2 asset_id.")
    pr.add_argument("--display-name", default="Spine", help="Display name (default: Spine).")
    pr.add_argument("--skin-name", default=None, help="Optional skin name.")
    pr.add_argument("--scale-percent", type=float, default=100.0, help="Scale percent (default: 100).")
    pr.add_argument("--offset-x-percent", type=float, default=0.0, help="Horizontal offset percent (default: 0).")
    pr.add_argument("--offset-y-percent", type=float, default=0.0, help="Vertical offset percent (default: 0).")
    pr.add_argument("--rotation-degrees", type=float, default=0.0, help="Rotation degrees (default: 0).")
    pr.add_argument("--remove-bg", choices=("none", "standard"), default="none", help="Background removal on replacement image (default: none).")
    add_common_execution_args(pr)
    pr.set_defaults(handler=_handle_part_replace)

    # 6. atlas-cleanup
    ac = sp.add_parser("atlas-cleanup", help="Remove helper frame boxes and labels from a Spine atlas.")
    ac.add_argument("--source", required=True, help="Spine ZIP path or V2 asset_id.")
    ac.add_argument("--display-name", default="Spine", help="Display name (default: Spine).")
    ac.add_argument("--skin-name", default=None, help="Optional skin name.")
    add_common_execution_args(ac, supports_quote=False)
    ac.set_defaults(handler=_handle_atlas_cleanup)

    # 7. full-reskin
    fr = sp.add_parser("full-reskin", help="Reskin all eligible parts of a Spine package.")
    fr.add_argument("--source", required=True, help="Spine ZIP path or V2 asset_id.")
    fr.add_argument("--prompt", required=True, help="Full reskin style/character instruction.")
    fr.add_argument("--ref", action="append", default=[], help="Optional reference image path or V2 asset_id (at most 1).")
    fr.add_argument("--display-name", default="Spine", help="Display name (default: Spine).")
    fr.add_argument("--skin-name", default=None, help="Optional skin name.")
    fr.add_argument("--model", type=_MODEL_NB_25, default="nano-banana", help="Model (default: nano-banana).")
    fr.add_argument("--resolution", choices=("1K", "2K"), default="2K", help="Resolution tier (default: 2K).")
    fr.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="standard", help="Quality tier (default: standard).")
    add_common_execution_args(fr)
    fr.set_defaults(handler=_handle_full_reskin)

    # 8. full-reskin-estimate
    fre = sp.add_parser("full-reskin-estimate", help="Free pre-check of eligible part count and exact credit cost for full-reskin.")
    fre.add_argument("--source", required=True, help="Spine ZIP path or V2 asset_id.")
    fre.add_argument("--skin-name", default=None, help="Optional skin name.")
    fre.add_argument("--model", type=_MODEL_NB_25, default="nano-banana", help="Model (default: nano-banana).")
    fre.add_argument("--resolution", choices=("1K", "2K"), default="2K", help="Resolution tier (default: 2K).")
    fre.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="standard", help="Quality tier (default: standard).")
    add_common_execution_args(fre, with_job_controls=False)
    fre.set_defaults(handler=_handle_full_reskin_estimate)

    # 9. editor-rebind
    er = sp.add_parser("editor-rebind", help="Submit a Spine skeleton joint-rebinding job.")
    er.add_argument("--source", required=True, help="Spine ZIP path or V2 asset_id.")
    er.add_argument("--source-revision", required=True, help="Source revision identifier.")
    er.add_argument("--editor-revision", required=True, help="Editor revision identifier.")
    er.add_argument("--origin-revision", required=True, help="Origin revision identifier.")
    er.add_argument("--target-node-id", required=True, help="Target canvas node ID.")
    er.add_argument("--joint-targets", required=True, help="JSON object or @file mapping joint names to [x, y].")
    er.add_argument("--display-name", default="Spine", help="Display name (default: Spine).")
    er.add_argument("--skin-name", default=None, help="Optional skin name.")
    add_common_execution_args(er, supports_quote=False)
    er.set_defaults(handler=_handle_editor_rebind)

    # 10. editor-export-runtime
    exr = sp.add_parser("editor-export-runtime", help="Export a Spine runtime ZIP bundle at a chosen Spine version.")
    exr.add_argument("--source", required=True, help="Spine ZIP path or V2 asset_id.")
    exr.add_argument("--display-name", default="Spine", help="Bundle display name (default: Spine).")
    exr.add_argument("--export-version", choices=("4.2", "3.8.99", "3.8.75"), default="4.2", help="Spine runtime version (default: 4.2).")
    exr.add_argument("--skeleton-format", choices=("source", "json", "skel"), default="source", help="Skeleton format (default: source).")
    add_common_execution_args(exr, with_job_controls=False)
    exr.set_defaults(handler=_handle_editor_export_runtime)

    # 11. editor-export-project
    exp = sp.add_parser("editor-export-project", help="Export an editable Spine project ZIP (.spine).")
    exp.add_argument("--source", required=True, help="Spine ZIP path or V2 asset_id.")
    exp.add_argument("--display-name", default="Spine", help="Project display name (default: Spine).")
    exp.add_argument("--export-version", choices=("4.2", "3.8.99", "3.8.75"), default="4.2", help="Spine version (default: 4.2).")
    add_common_execution_args(exp, with_job_controls=False)
    exp.set_defaults(handler=_handle_editor_export_project)

    # 12. editor-open
    eo = sp.add_parser("editor-open", help="Construct the browser handoff URL for the full web Spine workbench (offline, no auth).")
    eo.add_argument("--project-id", required=True, help="Meowa project ID.")
    eo.add_argument("--node-id", required=True, help="Canvas Spine node ID.")
    add_common_execution_args(eo, with_job_controls=False)
    eo.set_defaults(handler=_handle_editor_open)


def _handle_templates(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/spine/templates", auth_required=False)
    return payload


def _handle_generate(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    if len(args.ref) > 1:
        raise ValueError("spine generate accepts at most 1 --ref image")
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "template_id": args.template,
        "model": args.model,
        "resolution": args.resolution,
        "quality": args.quality,
        "weapon_mode": args.weapon,
        "hair_type": args.hair,
        "outfit_type": args.outfit,
        "reference_asset_ids": ref_ids,
    }
    quote_params = {**body, "has_reference": bool(args.ref)} if quote_only else None
    return client.submit_and_run(
        "/api/v2/spine/template-generate",
        body,
        args=args,
        operation="spine/template-generate",
        quote_params=quote_params,
        slug_seed="spine",
    )


def _handle_inspect(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    project_id = getattr(args, "project_id", None)
    source_id = client.ensure_asset_id(args.source, kind="spine", project_id=project_id)
    body: dict[str, Any] = {"source_asset_id": source_id}
    if project_id:
        body["project_id"] = project_id
    _, payload = client.request_json("POST", "/api/v2/spine/inspect", json_body=body, auth_required=True)
    return payload


def _normalize_selected_parts(raw: Any) -> list[Any]:
    selected = parse_json_arg(raw, label="selected_parts")
    if not isinstance(selected, list) or not selected:
        raise ValueError("--selected-parts must be a non-empty JSON array")
    normalized: list[Any] = []
    for item in selected:
        if isinstance(item, dict) and "page" in item and "name" in item:
            normalized.append(
                {
                    "page": str(item["page"]),
                    "name": str(item["name"]),
                    "index": int(item.get("index", 0) or 0),
                }
            )
        else:
            normalized.append(item)
    return normalized


def _handle_part_edit(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    if len(args.ref) > 1:
        raise ValueError("spine part-edit accepts at most 1 --ref image")
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    selected_parts = _normalize_selected_parts(args.selected_parts)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="spine", project_id=project_id)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "prompt": args.prompt,
        "selected_parts": selected_parts,
        "reference_asset_ids": ref_ids,
        "display_name": args.display_name,
        "model": args.model,
        "resolution": args.resolution,
        "quality": args.quality,
    }
    if args.skin_name:
        body["skin_name"] = args.skin_name
    return client.submit_and_run(
        "/api/v2/spine/part-edit",
        body,
        args=args,
        operation="spine/part-edit",
        slug_seed="spine-part-edit",
    )


def _handle_part_replace(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    selected_parts = _normalize_selected_parts(args.selected_parts)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="spine", project_id=project_id)
    repl_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.replacement, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "selected_parts": selected_parts,
        "replacement_asset_id": repl_id,
        "display_name": args.display_name,
        "scale_percent": args.scale_percent,
        "offset_x_percent": args.offset_x_percent,
        "offset_y_percent": args.offset_y_percent,
        "rotation_degrees": args.rotation_degrees,
        "remove_bg_method": args.remove_bg,
    }
    if args.skin_name:
        body["skin_name"] = args.skin_name
    return client.submit_and_run(
        "/api/v2/spine/part-replace",
        body,
        args=args,
        operation="spine/part-replace",
        slug_seed="spine-part-replace",
    )


def _handle_atlas_cleanup(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    project_id = getattr(args, "project_id", None)
    source_id = client.ensure_asset_id(args.source, kind="spine", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "display_name": args.display_name,
    }
    if args.skin_name:
        body["skin_name"] = args.skin_name
    return client.submit_and_run(
        "/api/v2/spine/atlas-cleanup",
        body,
        args=args,
        operation="spine/atlas-cleanup",
        slug_seed="spine-cleanup",
        is_paid_submission=False,
    )


def _handle_full_reskin(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    if len(args.ref) > 1:
        raise ValueError("spine full-reskin accepts at most 1 --ref image")
    project_id = getattr(args, "project_id", None)
    if getattr(args, "quote", False):
        return _handle_full_reskin_estimate(client, args)
    source_id = client.ensure_asset_id(args.source, kind="spine", project_id=project_id)
    ref_ids = client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "prompt": args.prompt,
        "model": args.model,
        "resolution": args.resolution,
        "quality": args.quality,
        "display_name": args.display_name,
        "reference_asset_ids": ref_ids,
    }
    if args.skin_name:
        body["skin_name"] = args.skin_name
    return client.submit_and_run(
        "/api/v2/spine/full-reskin",
        body,
        args=args,
        operation="spine/full-reskin",
        slug_seed="spine-reskin",
    )


def _handle_full_reskin_estimate(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    project_id = getattr(args, "project_id", None)
    source_id = client.ensure_asset_id(args.source, kind="spine", project_id=project_id)
    body: dict[str, Any] = {
        "source_asset_id": source_id,
        "model": args.model,
        "resolution": args.resolution,
        "quality": args.quality,
    }
    if args.skin_name:
        body["skin_name"] = args.skin_name
    if project_id:
        body["project_id"] = project_id
    _, payload = client.request_json("POST", "/api/v2/spine/full-reskin/estimate", json_body=body, auth_required=True)
    return payload


def _handle_editor_rebind(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    project_id = getattr(args, "project_id", None)
    source_id = client.ensure_asset_id(args.source, kind="spine", project_id=project_id)
    joint_targets = parse_json_arg(args.joint_targets, label="joint_targets")
    if not isinstance(joint_targets, dict) or not joint_targets:
        raise ValueError("--joint-targets must be a non-empty JSON object")
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "source_revision": args.source_revision,
        "editor_revision": args.editor_revision,
        "origin_revision": args.origin_revision,
        "target_node_id": args.target_node_id,
        "joint_targets": joint_targets,
        "display_name": args.display_name,
    }
    if args.skin_name:
        body["skin_name"] = args.skin_name
    return client.submit_and_run(
        "/api/v2/spine/editor-rebind",
        body,
        args=args,
        operation="spine/editor-rebind",
        slug_seed="spine-rebind",
        is_paid_submission=False,
    )


def _handle_editor_export_runtime(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    project_id = getattr(args, "project_id", None)
    source_id = client.ensure_asset_id(args.source, kind="spine", project_id=project_id)
    body: dict[str, Any] = {
        "source_asset_id": source_id,
        "display_name": args.display_name,
        "export_version": args.export_version,
        "skeleton_format": args.skeleton_format,
    }
    if project_id:
        body["project_id"] = project_id
    out_raw = getattr(args, "out", None) or getattr(args, "output_dir", None) or "./outputs/spine-runtime.zip"
    target = Path(out_raw).expanduser()
    if target.suffix.lower() != ".zip":
        safe_name = _safe_spine_display_slug(args.display_name)
        target = target / f"{safe_name}-runtime-{args.export_version}.zip"
    return client.download_binary_post(
        "/api/v2/spine/editor-rebind/export-runtime",
        body,
        target_path=target,
        allowed_content_types=frozenset({"application/zip"}),
        validate_zip=True,
        zip_kind="spine_runtime",
    )


def _handle_editor_export_project(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    project_id = getattr(args, "project_id", None)
    source_id = client.ensure_asset_id(args.source, kind="spine", project_id=project_id)
    body: dict[str, Any] = {
        "source_asset_id": source_id,
        "display_name": args.display_name,
        "export_version": args.export_version,
    }
    if project_id:
        body["project_id"] = project_id
    out_raw = getattr(args, "out", None) or getattr(args, "output_dir", None) or "./outputs/spine-project.zip"
    target = Path(out_raw).expanduser()
    if target.suffix.lower() != ".zip":
        safe_name = _safe_spine_display_slug(args.display_name)
        target = target / f"{safe_name}-project-{args.export_version}.zip"
    return client.download_binary_post(
        "/api/v2/spine/editor-rebind/export-project",
        body,
        target_path=target,
        allowed_content_types=frozenset({"application/zip"}),
        validate_zip=True,
        zip_kind="spine_project",
    )


def _handle_editor_open(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    pid = str(args.project_id or "").strip()
    nid = str(args.node_id or "").strip()
    if not pid or not nid:
        raise ValueError("Project and Spine node identity are required")
    return {
        "browser_required": True,
        "url": "https://meowa.ai/canvas?" + urlencode({"projectId": pid, "spineEditorNode": nid}),
    }
