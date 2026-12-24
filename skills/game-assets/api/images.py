"""Base image generation domain commands: meowa.py {pixel, hd, image}."""
from __future__ import annotations

import argparse
import re
from typing import Any
from urllib.parse import quote

from api.client import (
    MeowaClient,
    add_common_execution_args,
    build_common_job_fields,
    make_model_type,
    parse_json_arg,
)
from api.reskin import register_authoring

_MODEL_ALL = make_model_type(("image-2.5", "image-2.6", "nano-banana"))
_MODEL_NATIVE = make_model_type(("image-2.5", "image-2.6", "nano-banana", "nano-banana-3"))
_MODEL_EXACT_SIZE = make_model_type(("nano-banana", "nano-banana-3", "image-2.5"))
_MODEL_NB_25 = make_model_type(("nano-banana", "image-2.5"))
_MODEL_NB_ONLY = make_model_type(("nano-banana",))
_IMAGE2_ASPECT_RATIOS = ("1:1", "3:4", "4:3", "9:16", "16:9")
_NANO_ASPECT_RATIOS = (
    "1:1", "3:4", "4:3", "2:3", "3:2", "4:5", "5:4",
    "9:16", "16:9", "1:4", "4:1", "1:8", "8:1",
)


def register(subparsers: argparse._SubParsersAction) -> None:
    _register_pixel(subparsers)
    _register_hd(subparsers)
    _register_general_image(subparsers)


# =========================================================================
# 1. pixel
# =========================================================================
def _register_pixel(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("pixel", help="Pixel-art generation, pixelation, character reskin, and Pindou.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    t = sp.add_parser("templates", help="List available pixel templates (standard or large).")
    t.add_argument("--category", choices=("standard", "large"), default=None, help="Filter by template category.")
    t.add_argument("--pixel-mode", choices=("all", "v1", "v2"), default="all", help="Filter by supported pixel mode (all, v1 classic, or v2 adaptive).")
    add_common_execution_args(t, with_job_controls=False)
    t.set_defaults(handler=_handle_pixel_templates)

    tg = sp.add_parser("template-generate", help="Generate pixel assets from a template.")
    tg.add_argument("--template", required=True, help="Pixel template ID (from `pixel templates`).")
    tg.add_argument("--prompt", required=True, help="Natural-language description of the pixel asset.")
    tg.add_argument("--ref", action="append", default=[], help="Reference image path or V2 asset_id (repeatable).")
    tg.add_argument("--direction", default="", help="Optional preset direction value.")
    tg.add_argument("--pixel-mode", choices=("v1", "v2"), default=None, help="Explicit pixel mode: v2 adaptive grid/map or v1 classic (omitted uses v2 for V2-only templates, v1 otherwise).")
    tg.add_argument("--resolution", default="", choices=("", "1K", "2K", "4K"), help="Optional resolution tier.")
    tg.add_argument("--aspect-ratio", default="1:1", help="Target aspect ratio (default: 1:1).")
    tg.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default=None, help="Background removal override (omit to use template default; v2 uses free native standard or none).")
    tg.add_argument("--target-count", type=int, default=None, help="Optional sprite count for v2 templates (clamped down to template max; ignored by v1 templates).")
    tg.add_argument("--optimize-prompt", action=argparse.BooleanOptionalAction, default=None, help="Toggle creative prompt expansion in v2 auto-grid mode.")
    tg.add_argument("--model", default=None, help=argparse.SUPPRESS)
    tg.add_argument("--template-config", default="", help="Optional JSON object or @file for template_config.")
    tg.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(tg)
    tg.set_defaults(handler=_handle_pixel_template_generate)

    es = sp.add_parser("exact-size", help="Generate a single pixel object at exact width x height.")
    es.add_argument("--width", type=int, required=True, help="Target pixel width (8..512).")
    es.add_argument("--height", type=int, required=True, help="Target pixel height (8..512).")
    es.add_argument("--prompt", default="", help="Natural-language description (optional when --ref is given).")
    es.add_argument("--ref", action="append", default=[], help="Reference image path or V2 asset_id (repeatable).")
    es.add_argument("--content-mode", choices=("portrait", "illustration", "asset_pack", "other"), default="portrait", help="Content framing mode (default: portrait).")
    es.add_argument("--model", type=_MODEL_EXACT_SIZE, default="nano-banana", help="Generation model: nano-banana, nano-banana-3 (recommended for >96x96; free native --remove-bg standard), or image-2.5 (default: nano-banana).")
    es.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="none", help="Background removal method (default: none; nano-banana-3 supports none or free native standard only).")
    es.add_argument("--fill-canvas", action=argparse.BooleanOptionalAction, default=True, help="Fill the target canvas (default: true).")
    es.add_argument("--strong-mode", action=argparse.BooleanOptionalAction, default=False, help="Enable strong pixelation mode (default: false).")
    es.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(es)
    es.set_defaults(handler=_handle_pixel_exact_size)

    gen = sp.add_parser("general", help="Freeform pixel canvas generation without a fixed sprite preset.")
    gen.add_argument("--prompt", required=True, help="Natural-language description.")
    gen.add_argument("--ref", action="append", default=[], help="Reference image path or V2 asset_id (repeatable).")
    gen.add_argument("--aspect-ratio", choices=("4:3", "3:4", "1:2", "2:1", "2:3", "3:2"), default="4:3", help="Canvas aspect ratio (default: 4:3).")
    gen.add_argument("--view", choices=("standard", "top-down", "isometric"), default="standard", help="Viewpoint (default: standard).")
    gen.add_argument("--template", default=None, help="Optional pixel-general template ID.")
    gen.add_argument("--model", type=_MODEL_ALL, default=None, help="Optional model override (image-2.5|image-2.6|nano-banana).")
    gen.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="none", help="Background removal method (default: none).")
    gen.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(gen)
    gen.set_defaults(handler=_handle_pixel_general)

    ap = sp.add_parser("asset-pack", help="Generate a themed pixel asset pack sheet (top-down, extreme-topdown, isometric, front, or side).")
    ap.add_argument("--prompt", required=True, help="Theme and contents description.")
    ap.add_argument("--ref", action="append", default=[], help="Reference image path or V2 asset_id (repeatable).")
    ap.add_argument("--view", choices=("top-down", "extreme-topdown", "isometric", "front", "side"), default="top-down", help="Pack viewpoint (default: top-down).")
    ap.add_argument("--resolution", choices=("auto", "1K", "2K"), default="auto", help="Resolution tier (default: auto).")
    ap.add_argument("--pack-mode", choices=("batch", "grid", "evolution"), default="batch", help="Pack planning mode (default: batch).")
    ap.add_argument("--sprite-size", default=None, help="Optional fixed cell size for grid or evolution mode (24x24, 32x32, 48x48, 64x64, 96x96, 128x128).")
    ap.add_argument("--target-count", type=int, default=None, help="Optional cell count for uniform grid mode.")
    ap.add_argument("--remove-bg", choices=("standard",), default="standard", help="Mandatory free Meowa background removal (standard, 0 credits).")
    ap.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(ap)
    ap.set_defaults(handler=_handle_pixel_asset_pack)

    px = sp.add_parser("pixelate", help="Convert an existing image into a clean pixel grid.")
    px.add_argument("--source", required=True, help="Source image path or V2 asset_id.")
    px.add_argument("--pixel-size", default=None, help="Optional pixel grid size (e.g. 64 or 64x64).")
    px.add_argument("--alpha-threshold", type=int, default=128, help="Alpha threshold 0..255 (default: 128).")
    px.add_argument("--sample-method", default="majority", help="Pixel sampling method (default: majority).")
    px.add_argument("--fix-square", action=argparse.BooleanOptionalAction, default=False, help="Force square grid cells.")
    px.add_argument("--pad-pow2-square", action=argparse.BooleanOptionalAction, default=False, help="Pad output to power-of-2 square.")
    px.add_argument("--crop-border", action=argparse.BooleanOptionalAction, default=False, help="Crop uniform border.")
    px.add_argument("--multi-algorithm-detection", action=argparse.BooleanOptionalAction, default=False, help="Enable multi-algorithm grid detection.")
    add_common_execution_args(px)
    px.set_defaults(handler=_handle_pixel_pixelate)

    rt = sp.add_parser("reskin-templates", help="List available pixel character reskin templates.")
    rt.add_argument("--custom", action="store_true", help="Show authorized custom templates and published revisions.")
    add_common_execution_args(rt, with_job_controls=False)
    rt.set_defaults(handler=_handle_pixel_reskin_templates)

    register_authoring(sp)

    rs = sp.add_parser("reskin", help="Reskin a pixel character template or append actions.")
    source = rs.add_mutually_exclusive_group(required=True)
    source.add_argument("--source", help="Character reference image path or V2 asset_id.")
    source.add_argument("--source-job-id", help="Previous reskin job in the same project, template and task scope.")
    rs.add_argument("--reskin-mode", choices=("stage1", "actions"), help="Generate the base set or append actions.")
    rs.add_argument("--action-id", action="append", dest="action_ids", help="Action from reskin-templates. Repeat for more.")
    rs.add_argument("--template", default="wuxia_01", help="Reskin template ID (default: wuxia_01).")
    rs.add_argument("--template-revision", help="Published template_revision from reskin-templates --custom.")
    rs.add_argument("--plan-fingerprint", help="Custom template plan_fingerprint from the approved --quote.")
    rs.add_argument("--prompt", default="", help="Omit by default. Only include an appearance change explicitly requested by the user.")
    rs.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Resolution tier (default: 1K).")
    rs.add_argument("--bg-color", choices=("white", "green", "magenta"), default="green", help="Background color (default: green).")
    rs.add_argument("--remove-bg", choices=("none", "standard"), default="none",
                    help="Keep the selected background (none, default) or remove it (standard, billed per sheet).")
    add_common_execution_args(rs)
    rs.set_defaults(handler=_handle_pixel_reskin)

    pd = sp.add_parser("pindou", help="Generate or convert Pindou bead art patterns.")
    pd.add_argument("--source", default=None, help="Optional source image path or V2 asset_id.")
    pd.add_argument("--ref", action="append", default=[], help="Optional extra reference images (repeatable).")
    pd.add_argument("--prompt", default="", help="Description or style instruction.")
    pd.add_argument("--style-mode", choices=("pixel", "hd"), default="hd", help="Output style mode (default: hd).")
    pd.add_argument("--size-mode", choices=("source", "52", "78", "104", "custom"), default="52", help="Bead board size mode (default: 52).")
    pd.add_argument("--size", type=int, default=None, help="Custom bead count when --size-mode=custom.")
    pd.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Resolution tier (default: 1K).")
    pd.add_argument("--model", type=_MODEL_NB_ONLY, default=None, help="Optional model override (nano-banana only).")
    pd.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(pd)
    pd.set_defaults(handler=_handle_pixel_pindou)


def _handle_pixel_templates(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    client.try_ensure_auth()
    params: dict[str, str] = {}
    if args.category:
        params["category"] = args.category
    if getattr(args, "pixel_mode", "all") and args.pixel_mode != "all":
        params["pixel_mode"] = args.pixel_mode
    _, payload = client.request_json("GET", "/api/v2/pixel/templates", params=params or None, auth_required=False)
    return payload


def _handle_pixel_template_generate(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    tpl_cfg = parse_json_arg(args.template_config, label="template_config") or {}
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "template_id": args.template,
        "prompt": args.prompt,
        "template_config": tpl_cfg,
        "aspect_ratio": args.aspect_ratio,
        "reference_asset_ids": ref_ids,
    }
    if args.remove_bg is not None:
        body["remove_bg_method"] = args.remove_bg
    if args.direction:
        body["direction"] = args.direction
    if args.resolution:
        body["resolution"] = args.resolution
    if getattr(args, "pixel_mode", None):
        body["pixel_mode"] = args.pixel_mode
    if args.target_count is not None:
        body["target_count"] = int(args.target_count)
    if args.optimize_prompt is not None:
        body["optimize_prompt"] = bool(args.optimize_prompt)
    if args.job_name:
        body["job_name"] = args.job_name
    return client.submit_and_run(
        "/api/v2/pixel/template-generate",
        body,
        args=args,
        operation="pixel/template-generate",
        slug_seed=args.template,
    )


def _handle_pixel_exact_size(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    if args.model == "nano-banana-3" and args.remove_bg == "advanced":
        raise ValueError("nano-banana-3 does not support --remove-bg advanced (use none or standard)")
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "width": args.width,
        "height": args.height,
        "content_mode": args.content_mode,
        "fill_canvas": args.fill_canvas,
        "strong_mode": args.strong_mode,
        "remove_bg_method": args.remove_bg,
        "model": args.model,
        "reference_asset_ids": ref_ids,
    }
    if args.job_name:
        body["job_name"] = args.job_name
    return client.submit_and_run(
        "/api/v2/pixel/exact-size-generate",
        body,
        args=args,
        operation="pixel/exact-size-generate",
        slug_seed=f"pixel-{args.width}x{args.height}",
    )


def _handle_pixel_general(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "aspect_ratio": args.aspect_ratio,
        "view": args.view,
        "remove_bg_method": args.remove_bg,
        "reference_asset_ids": ref_ids,
    }
    if args.template:
        body["template_id"] = args.template
    if args.model:
        body["model"] = args.model
    if args.job_name:
        body["job_name"] = args.job_name
    return client.submit_and_run(
        "/api/v2/pixel/general-generate",
        body,
        args=args,
        operation="pixel/general-generate",
        slug_seed="pixel-general",
    )


def _handle_pixel_asset_pack(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "view": args.view,
        "resolution": args.resolution,
        "pack_mode": getattr(args, "pack_mode", "batch") or "batch",
        "remove_bg_method": args.remove_bg or "standard",
        "reference_asset_ids": ref_ids,
    }
    if getattr(args, "sprite_size", None):
        body["sprite_size"] = args.sprite_size
    if getattr(args, "target_count", None) is not None:
        body["target_count"] = int(args.target_count)
    if args.job_name:
        body["job_name"] = args.job_name
    return client.submit_and_run(
        "/api/v2/pixel/asset-pack",
        body,
        args=args,
        operation="pixel/asset-pack",
        slug_seed="pixel-pack",
    )


def _handle_pixel_pixelate(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "alpha_threshold": args.alpha_threshold,
        "sample_method": args.sample_method,
        "fix_square": args.fix_square,
        "pad_pow2_square": args.pad_pow2_square,
        "crop_border": args.crop_border,
        "multi_algorithm_detection": args.multi_algorithm_detection,
    }
    if args.pixel_size is not None:
        raw_ps = str(args.pixel_size).strip()
        body["pixel_size"] = int(raw_ps) if raw_ps.isdigit() else raw_ps
    return client.submit_and_run(
        "/api/v2/pixel/pixelate",
        body,
        args=args,
        operation="pixel/pixelate",
        slug_seed="pixelate",
    )


def _handle_pixel_reskin_templates(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    catalog = "custom-templates" if args.custom else "templates"
    _, payload = client.request_json("GET", f"/api/v2/pixel/character-reskin/{catalog}", auth_required=args.custom)
    return payload


def _handle_pixel_reskin(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    if args.source_job_id and not args.reskin_mode:
        raise ValueError("--source-job-id requires --reskin-mode")
    if args.reskin_mode == "actions" and not (args.source_job_id and args.action_ids):
        raise ValueError("actions requires --source-job-id and at least one --action-id")
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "template_id": args.template,
        "prompt": args.prompt,
        "resolution": args.resolution,
        "background_color": args.bg_color,
        "remove_bg_method": args.remove_bg,
    }
    if args.reskin_mode:
        body["reskin_mode"] = args.reskin_mode
    if args.action_ids:
        body["action_ids"] = args.action_ids
    if args.source_job_id:
        body["source_job_id"] = args.source_job_id
    if args.template.startswith("usr4175_"):
        if not args.template_revision or not args.action_ids:
            raise ValueError("Custom templates require --template-revision and at least one --action-id")
        mode = args.reskin_mode or "stage1"
        body.update(template_revision=args.template_revision, reskin_mode=mode)
        if quote_only:
            keys = ("template_revision", "action_ids", "resolution", "background_color", "remove_bg_method", "source_job_id")
            if args.source_job_id and mode == "stage1":
                keys += ("reskin_mode",)
            _, plan = client.request_json(
                "POST", f"/api/v2/pixel/character-reskin/templates/{quote(args.template, safe='')}/plan",
                auth_required=True, json_body={k: body[k] for k in keys if k in body},
            )
            return plan
        if not re.fullmatch("[a-f0-9]{64}", args.plan_fingerprint or ""):
            raise ValueError("Run --quote first and pass the approved --plan-fingerprint")
        body["plan_fingerprint"] = args.plan_fingerprint
    elif args.template_revision or args.plan_fingerprint:
        raise ValueError("Only custom templates accept a revision or plan fingerprint")
    if not args.source_job_id and not quote_only:
        body["source_asset_id"] = client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    return client.submit_and_run(
        "/api/v2/pixel/character-reskin/template-generate",
        body,
        args=args,
        operation="pixel/character-reskin/template-generate",
        slug_seed=f"reskin-{args.template}",
    )


def _handle_pixel_pindou(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = None if (quote_only or not args.source) else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "style_mode": args.style_mode,
        "size_mode": args.size_mode,
        "resolution": args.resolution,
        "reference_asset_ids": ref_ids,
    }
    if source_id:
        body["source_asset_id"] = source_id
    if args.size is not None:
        body["size"] = args.size
    if args.model:
        body["model"] = args.model
    if args.job_name:
        body["job_name"] = args.job_name
    return client.submit_and_run(
        "/api/v2/pixel/pindou",
        body,
        args=args,
        operation="pixel/pindou",
        slug_seed="pindou",
        is_paid_submission=(args.style_mode != "pixel"),
    )


# =========================================================================
# 2. hd
# =========================================================================
def _register_hd(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("hd", help="HD character (2x2) and asset-pack (4x4) template generation.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    t = sp.add_parser("templates", help="List available HD generation templates.")
    add_common_execution_args(t, with_job_controls=False)
    t.set_defaults(handler=_handle_hd_templates)

    tg = sp.add_parser("template-generate", help="Generate HD character or asset pack from a template.")
    tg.add_argument("--template", required=True, help="HD template ID (from `hd templates`).")
    tg.add_argument("--prompt", required=True, help="Natural-language description.")
    tg.add_argument("--ref", action="append", default=[], help="Reference image path or V2 asset_id (repeatable).")
    tg.add_argument("--direction", default="", help="Optional direction value.")
    tg.add_argument("--model", type=_MODEL_NATIVE, default="image-2.5", help="Generation model (image-2.5|image-2.6|nano-banana|nano-banana-3; default: image-2.5).")
    tg.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="standard", help="Quality tier (default: standard).")
    tg.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Resolution tier (default: 1K).")
    tg.add_argument("--aspect-ratio", default="1:1", help="Target aspect ratio (default: 1:1).")
    tg.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="standard", help="Background removal (default: standard; image-2.5/2.6/nano-banana-3 support none|standard).")
    tg.add_argument("--hd-mode", choices=("v2", "v1"), default="v2", help="HD pipeline mode (default: v2).")
    tg.add_argument("--template-config", default="", help="Optional JSON object or @file for template_config.")
    tg.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(tg)
    tg.set_defaults(handler=_handle_hd_template_generate)


def _handle_hd_templates(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/hd/templates", auth_required=False)
    return payload


def _handle_hd_template_generate(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    tpl_cfg = parse_json_arg(args.template_config, label="template_config") or {}
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "template_id": args.template,
        "prompt": args.prompt,
        "template_config": tpl_cfg,
        "model": args.model,
        "quality": args.quality,
        "resolution": args.resolution,
        "aspect_ratio": args.aspect_ratio,
        "remove_bg_method": args.remove_bg,
        "hd_mode": args.hd_mode,
        "reference_asset_ids": ref_ids,
    }
    if args.direction:
        body["direction"] = args.direction
    if args.job_name:
        body["job_name"] = args.job_name
    quote_params = {**body, "reference_image_count": len(args.ref)} if quote_only else None
    return client.submit_and_run(
        "/api/v2/hd/template-generate",
        body,
        args=args,
        operation="hd/template-generate",
        quote_params=quote_params,
        slug_seed=args.template,
    )


# =========================================================================
# 3. image (general freeform image & GIF)
# =========================================================================
def _register_general_image(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("image", help="Freeform general image & GIF generation (image-2.5|image-2.6|nano-banana|nano-banana-3).")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    gen = sp.add_parser("generate", help="Generate images or Image 2.6 animated GIFs without a fixed template.")
    gen.add_argument("--prompt", required=True, help="Natural-language image prompt.")
    gen.add_argument("--model", type=_MODEL_NATIVE, default="image-2.5", help="Model (image-2.5|image-2.6|nano-banana|nano-banana-3; default: image-2.5).")
    gen.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="standard", help="Quality tier (default: standard).")
    gen.add_argument("--resolution", choices=("1K", "2K", "4K"), default="1K", help="Resolution tier (default: 1K).")
    gen.add_argument(
        "--aspect-ratio", metavar="RATIO", choices=_NANO_ASPECT_RATIOS, default="1:1",
        help=f"Default 1:1. image-2.5/image-2.6: {', '.join(_IMAGE2_ASPECT_RATIOS)}. "
             f"nano-banana/nano-banana-3: {', '.join(_NANO_ASPECT_RATIOS)}.",
    )
    gen.add_argument("--remove-bg", choices=("none", "standard"), default="none", help="Native background removal for image-2.5/2.6/nano-banana-3 (default: none).")
    gen.add_argument("--ref", action="append", default=[], help="Reference image path or V2 asset_id (repeatable).")
    gen.add_argument("--output-format", choices=("png", "gif"), default="png", help="Output format (png or image-2.6 gif; default: png).")
    gen.add_argument("--gif-size", default="256x256", help="GIF dimensions WxH when --output-format gif (default: 256x256).")
    gen.add_argument("--frames", type=int, default=16, help="GIF frame count when --output-format gif (default: 16).")
    gen.add_argument("--history-turns", default="", help="Optional JSON array or @file of multi-turn history turns.")
    gen.add_argument("--history-ref", action="append", default=[], help="Optional history image paths or V2 asset_ids.")
    add_common_execution_args(gen)
    gen.set_defaults(handler=_handle_image_generate)


def _handle_image_generate(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    if args.model in ("image-2.5", "image-2.6") and args.aspect_ratio not in _IMAGE2_ASPECT_RATIOS:
        raise ValueError(f"--aspect-ratio for {args.model} must be one of {', '.join(_IMAGE2_ASPECT_RATIOS)}")
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    history_ids = [] if quote_only else client.ensure_asset_ids(args.history_ref, kind="image", project_id=project_id)
    history_turns = parse_json_arg(args.history_turns, label="history_turns") or []

    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "model": args.model,
        "quality": args.quality,
        "resolution": args.resolution,
        "aspect_ratio": args.aspect_ratio,
        "remove_bg_method": args.remove_bg,
        "reference_asset_ids": ref_ids,
        "output_format": args.output_format,
    }
    if args.output_format == "gif":
        body["gif_size"] = args.gif_size
        body["frame_count"] = args.frames
    if history_turns:
        body["history_turns"] = history_turns
    if history_ids:
        body["history_asset_ids"] = history_ids

    quote_params = {**body, "reference_image_count": len(args.ref)} if quote_only else None
    return client.submit_and_run(
        "/api/v2/general-image/generate",
        body,
        args=args,
        operation="general-image/generate",
        quote_params=quote_params,
        slug_seed="image",
    )
