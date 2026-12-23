"""UI generation and Smart UI Split commands: meowa.py ui {generate, smart-split}."""
from __future__ import annotations

import argparse
from typing import Any

from api.client import (
    MeowaClient,
    add_common_execution_args,
    build_common_job_fields,
    make_model_type,
    parse_json_arg,
)

_MODEL_ALL = make_model_type(("image-2.5", "image-2.6", "nano-banana"))
# Smart UI Split stays on _MODEL_ALL; only `ui generate` accepts Nano Banana 3.
_MODEL_NATIVE = make_model_type(("image-2.5", "image-2.6", "nano-banana", "nano-banana-3"))


def _smart_split_model(value: str) -> str:
    raw = str(value or "").strip().lower()
    if raw == "default":
        return "default"
    return _MODEL_ALL(raw)


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("ui", help="UI sheet generation, component extraction, and Smart UI Split.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    # 1. generate
    gen = sp.add_parser("generate", help="Generate a UI sheet, precise layout, or extract UI components.")
    gen.add_argument("--prompt", default="", help="UI description or extraction instructions.")
    gen.add_argument("--mode", choices=("generate", "extract", "precise"), default="generate", help="UI mode (default: generate).")
    gen.add_argument("--template", default="", help="Optional UI template ID.")
    gen.add_argument("--model", type=_MODEL_NATIVE, default="image-2.5", help="Model (image-2.5|image-2.6|nano-banana|nano-banana-3; default: image-2.5).")
    gen.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="standard", help="Quality tier (default: standard).")
    gen.add_argument("--resolution", choices=("1K", "2K"), default="2K", help="Resolution tier (default: 2K).")
    gen.add_argument("--aspect-ratio", choices=("1:1", "4:3", "3:4", "16:9", "9:16"), default="1:1", help="Aspect ratio (default: 1:1).")
    gen.add_argument("--bg-color", default="#cccccc", help="Background hex color (default: #cccccc).")
    gen.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="standard", help="Background removal (default: standard).")
    gen.add_argument("--split-components", action=argparse.BooleanOptionalAction, default=True, help="Compute component bounding boxes (default: true).")
    gen.add_argument("--split-alpha-threshold", type=int, default=16, help="Component alpha threshold (default: 16).")
    gen.add_argument("--split-connectivity", type=int, choices=(4, 8), default=4, help="Pixel connectivity 4|8 (default: 4).")
    gen.add_argument("--split-min-component-size", type=int, default=16, help="Min component size px (default: 16).")
    gen.add_argument("--split-bbox-padding", type=int, default=8, help="Bounding box padding px (default: 8).")
    gen.add_argument("--auto-layer-split", action="store_true", default=False, help="Auto-plan 1 flat sheet or 2-6 editable layers for --mode extract with --model nano-banana-3 (default: false; reserves max credits and refunds unused layers).")
    gen.add_argument("--source", default=None, help="Primary extraction source image / asset_id (for --mode extract).")
    gen.add_argument("--ref", action="append", default=[], help="Additional reference images / asset_ids (repeatable).")
    gen.add_argument("--style-ref", default=None, help="Optional style reference image / asset_id (for --mode precise).")
    gen.add_argument("--layout", default="", help="Precise layout JSON object or @file (for --mode precise).")
    gen.add_argument("--precise-prompt-override", default=None, help="Optional override prompt for precise mode.")
    add_common_execution_args(gen)
    gen.set_defaults(handler=_handle_generate)

    # 2. smart-split
    ss = sp.add_parser("smart-split", help="AI-decompose an approved UI image into an editable .meowa-ui.zip package.")
    ss.add_argument("--source", required=True, help="Approved UI image path or V2 asset_id.")
    ss.add_argument("--generate-background", action=argparse.BooleanOptionalAction, default=True, help="Generate clean background layer (default: true).")
    ss.add_argument("--model", type=_smart_split_model, default="default", help="Model (default|image-2.5|image-2.6|nano-banana; default: default).")
    ss.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="detailed", help="Quality tier (default: detailed).")
    ss.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Resolution tier (default: 1K).")
    ss.add_argument("--max-calls", type=int, choices=(4, 6, 8), default=6, help="Max AI decomposition calls (default: 6).")
    add_common_execution_args(ss)
    ss.set_defaults(handler=_handle_smart_split)


def _handle_generate(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    gen_mode = "package" if args.mode == "generate" else args.mode

    raw_source = args.source
    raw_refs = list(args.ref)
    if gen_mode == "extract" and not raw_source:
        if len(raw_refs) == 1:
            raw_source = raw_refs.pop(0)
        else:
            raise ValueError("--mode extract requires --source (or a single --ref image)")
    if args.auto_layer_split:
        if gen_mode != "extract":
            raise ValueError("--auto-layer-split is only supported with --mode extract")
        if args.model != "nano-banana-3":
            raise ValueError("--auto-layer-split requires --model nano-banana-3")

    source_id = None if (quote_only or not raw_source) else client.ensure_asset_id(raw_source, kind="image", project_id=project_id)
    style_ref_id = None if (quote_only or not args.style_ref) else client.ensure_asset_id(args.style_ref, kind="image", project_id=project_id)
    ref_ids = [] if quote_only else client.ensure_asset_ids(raw_refs, kind="image", project_id=project_id)
    layout_obj = parse_json_arg(args.layout, label="layout")

    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "template_id": args.template,
        "model": args.model,
        "quality": args.quality,
        "resolution": args.resolution,
        "aspect_ratio": args.aspect_ratio,
        "background_color": args.bg_color,
        "remove_bg_method": args.remove_bg,
        "split_components": args.split_components,
        "split_alpha_threshold": args.split_alpha_threshold,
        "split_connectivity": args.split_connectivity,
        "split_min_component_size": args.split_min_component_size,
        "split_bbox_padding": args.split_bbox_padding,
        "generation_mode": gen_mode,
        **({"auto_layer_split": True} if args.auto_layer_split else {}),
        "reference_asset_ids": ref_ids,
    }
    if source_id:
        body["source_asset_id"] = source_id
    if style_ref_id:
        body["style_reference_asset_id"] = style_ref_id
    if layout_obj is not None:
        body["layout"] = layout_obj
    if args.precise_prompt_override is not None:
        body["precise_prompt_override"] = args.precise_prompt_override

    ref_count = len(raw_refs) + (1 if raw_source else 0) + (1 if args.style_ref else 0)
    has_canvas_reference = bool(raw_source or raw_refs)
    quote_params = (
        {
            **body,
            "reference_image_count": ref_count,
            "has_canvas_reference": has_canvas_reference,
        }
        if quote_only
        else None
    )
    return client.submit_and_run(
        "/api/v2/ui/generate",
        body,
        args=args,
        operation="ui/generate",
        quote_params=quote_params,
        slug_seed="ui",
    )


def _handle_smart_split(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "generate_background": args.generate_background,
        "quality": args.quality,
        "resolution": args.resolution,
        "max_calls": args.max_calls,
    }
    if args.model and args.model != "default":
        body["model"] = args.model
    return client.submit_and_run(
        "/api/v2/ui/smart-split",
        body,
        args=args,
        operation="ui/smart-split",
        slug_seed="smart-ui-split",
        require_ui_package=True,
    )
