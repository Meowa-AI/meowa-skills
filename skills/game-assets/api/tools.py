"""Tools domain commands: meowa.py tools {edit, clone, clone-prompt, upgrade, upgrade-prompts, multi-view, remove-bg, seamless-loop, normal-map, analyze, layer-split}."""
from __future__ import annotations

import argparse
from typing import Any

from api.client import (
    MeowaClient,
    add_common_execution_args,
    build_common_job_fields,
    make_model_type,
    normalize_language,
    parse_json_arg,
)

_MODEL_NATIVE = make_model_type(("image-2.5", "image-2.6", "nano-banana", "nano-banana-3"))
_NANO_BANANA_MODELS = frozenset({"nano-banana", "nano-banana-3"})
_MODEL_NB_25 = make_model_type(("nano-banana", "image-2.5"))
_MODEL_NB_PAIR = make_model_type(("nano-banana", "nano-banana-3"))
_MODEL_NB_ONLY = make_model_type(("nano-banana",))
_EDIT_RATIOS = ("auto", "1:1", "3:4", "4:3", "9:16", "16:9")


class _TrackExplicit(argparse.Action):
    """Store value while recording that the user explicitly supplied this flag."""

    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace, values: Any, option_string: str | None = None) -> None:
        setattr(namespace, self.dest, values)
        explicit: set[str] = getattr(namespace, "_explicit_args", None) or set()
        explicit.add(self.dest)
        setattr(namespace, "_explicit_args", explicit)


def _was_explicit(args: argparse.Namespace, name: str) -> bool:
    return name in (getattr(args, "_explicit_args", None) or set())


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("tools", help="Image editing, cloning, upgrades, multi-view, background removal, loops, normal maps, analysis.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    # 1. edit
    ed = sp.add_parser("edit", help="Universal still-image editing (pixel or hd, optional region markup).")
    ed.add_argument("--source", required=True, help="Source image path or V2 asset_id.")
    ed.add_argument("--prompt", default="", help="Natural-language edit instruction.")
    ed.add_argument("--ref", action="append", default=[], help="Additional reference images / asset_ids (repeatable).")
    ed.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel", help="Output style mode (default: pixel).")
    ed.add_argument("--model", action=_TrackExplicit, type=_MODEL_NATIVE, default="nano-banana", help="Model (image-2.5|image-2.6|nano-banana|nano-banana-3; pixel default: nano-banana; hd default: image-2.5).")
    ed.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="standard", help="Quality tier (default: standard).")
    ed.add_argument("--resolution", action=_TrackExplicit, choices=("1K", "2K"), default="1K", help="Resolution tier (pixel default: 1K; hd default: 2K).")
    ed.add_argument("--aspect-ratio", choices=_EDIT_RATIOS, default="auto", help="Generation canvas aspect ratio (default: auto).")
    ed.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="standard", help="Background removal (default: standard; image-2.5/2.6/nano-banana-3: none|standard).")
    ed.add_argument("--strict", action=argparse.BooleanOptionalAction, default=False, help="Enable strict preservation mode (default: false).")
    ed.add_argument("--regional-pixelation", action=argparse.BooleanOptionalAction, default=False, help="Pixelate edited region only (default: false).")
    ed.add_argument("--multi-pixelation", action=argparse.BooleanOptionalAction, default=None, help="Return 3 pixelation candidates (default: auto with regional pixelation).")
    ed.add_argument("--region-markup", default="", help="Optional region_markup JSON object or @file.")
    ed.add_argument("--reference-markups", default="", help="Optional reference_markups JSON array or @file (max 7).")
    ed.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(ed)
    ed.set_defaults(handler=_handle_edit)

    # 2. clone
    cl = sp.add_parser("clone", help="Clone 1, 4, 9, 16, 25, or 36 same-style assets onto a grid sheet.")
    cl.add_argument("--ref", action="append", required=True, help="Style/layout reference image path or asset_id (repeatable).")
    cl.add_argument("--prompt", default="", help="Custom prompt (omitting uses built-in layout/style sentence for --count).")
    cl.add_argument("--count", type=int, choices=(1, 4, 9, 16, 25, 36), default=1, help="Number of grid cells (default: 1).")
    cl.add_argument("--skip-prompt-optimization", action=argparse.BooleanOptionalAction, default=True, help="Use prompt verbatim without optimization (default: true).")
    cl.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel", help="Style mode (default: pixel).")
    cl.add_argument("--model", type=_MODEL_NATIVE, default="image-2.5", help="Generation model (image-2.5|image-2.6|nano-banana|nano-banana-3; default: image-2.5).")
    cl.add_argument("--quality", action=_TrackExplicit, choices=("standard", "detailed", "ultimate"), default="detailed", help="Quality tier (image-2.5/2.6 default: detailed; nano-banana/nano-banana-3: standard only).")
    cl.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Resolution tier (default: 1K).")
    cl.add_argument("--remove-bg", action=_TrackExplicit, choices=("none", "standard"), default="standard", help="Background removal (image-2.5/2.6/nano-banana-3 default: standard; nano-banana default: none).")
    cl.add_argument("--cell-width", type=int, default=None, help="Optional target cell width.")
    cl.add_argument("--cell-height", type=int, default=None, help="Optional target cell height.")
    cl.add_argument("--fit-mode", choices=("pad", "crop"), default="pad", help="Cell fit mode (default: pad).")
    cl.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(cl)
    cl.set_defaults(handler=_handle_clone)

    # 3. clone-prompt
    clp = sp.add_parser("clone-prompt", help="Polish a clone prompt before running `tools clone`.")
    clp.add_argument("--prompt", default="", help="Initial prompt text.")
    clp.add_argument("--count", type=int, choices=(1, 4, 9, 16, 25, 36), default=1, help="Target clone grid count (default: 1).")
    add_common_execution_args(clp, with_job_controls=False)
    clp.set_defaults(handler=_handle_clone_prompt)

    # 4. upgrade
    up = sp.add_parser("upgrade", help="Generate consistent asset upgrades or variants from a source image.")
    up.add_argument("--source", required=True, help="Source image path or V2 asset_id.")
    up.add_argument("--prompt", action="append", required=True, help="Upgrade prompt (repeat once per requested variant).")
    up.add_argument("--count", type=int, default=None, help="Variant count (defaults to number of --prompt values).")
    up.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel", help="Style mode (default: pixel).")
    up.add_argument("--model", action=_TrackExplicit, type=_MODEL_NB_25, default="nano-banana", help="Model (pixel default: nano-banana; hd default: image-2.5).")
    up.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="standard", help="Quality tier (default: standard).")
    up.add_argument("--resolution", action=_TrackExplicit, choices=("1K", "2K"), default="1K", help="Resolution tier (pixel default: 1K; hd default: 2K).")
    up.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="none", help="Background removal (default: none).")
    up.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(up)
    up.set_defaults(handler=_handle_upgrade)

    # 5. upgrade-prompts
    upp = sp.add_parser("upgrade-prompts", help="Draft editable upgrade variant prompts from a source image.")
    upp.add_argument("--source", required=True, help="Source image path or V2 asset_id.")
    upp.add_argument("--prompt", default="", help="Optional direction or theme for upgrades.")
    upp.add_argument("--count", type=int, default=3, help="Number of variant prompts to draft (default: 3).")
    upp.add_argument("--language", default="zh", help="Output language (zh|en|zh-TW|vi|ja; zh is Simplified Chinese; default: zh).")
    add_common_execution_args(upp, with_job_controls=False)
    upp.set_defaults(handler=_handle_upgrade_prompts)

    # 6. multi-view
    mv = sp.add_parser("multi-view", help="Generate multi-directional character turnaround views.")
    mv.add_argument("--source", required=True, help="Character image path or V2 asset_id.")
    mv.add_argument("--style-mode", choices=("pixel", "hd"), default="hd", help="Style mode (default: hd).")
    mv.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Canvas resolution (default: 1K).")
    mv.add_argument("--direction", choices=("horizontal", "vertical"), default="vertical", help="Sheet orientation (default: vertical).")
    mv.add_argument("--direction-mode", choices=("mirror", "full"), default="mirror", help="Directional layout mode (default: mirror).")
    mv.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="standard", help="Background removal (default: standard).")
    mv.add_argument("--aspect-ratio", default="", help="Optional aspect ratio.")
    mv.add_argument("--size", type=int, default=None, help="Optional single-side pixel size.")
    mv.add_argument("--prompt", default="", help="Optional action or clothing constraint.")
    add_common_execution_args(mv)
    mv.set_defaults(handler=_handle_multi_view)

    # 7. remove-bg
    rb = sp.add_parser("remove-bg", help="Remove background from a static image, GIF/WebP animation, or MP4 video.")
    rb.add_argument("--source", required=True, help="Input image, GIF/WebP, or MP4 path or V2 asset_id.")
    rb.add_argument("--style-mode", choices=("pixel", "hd"), default="hd", help="Style mode (default: hd).")
    rb.add_argument("--remove-bg", action=_TrackExplicit, choices=("standard", "advanced"), default="standard", help="Removal quality (static hd/pixel default: standard; animated/video default: advanced).")
    rb.add_argument("--remove-bg-batch-size", type=int, choices=(2, 4, 8, 16), default=16, help="Batch size for animated inputs (default: 16).")
    rb.add_argument("--preserve-translucency", action=argparse.BooleanOptionalAction, default=False, help="Preserve soft alpha in pixel mode (default: false).")
    rb.add_argument("--bg-color", default="#ffffff", help="Source background color hex (default: #ffffff).")
    rb.add_argument("--usage-context", default="", help="Optional usage hint.")
    add_common_execution_args(rb)
    rb.set_defaults(handler=_handle_remove_bg)

    # 8. seamless-loop
    sl = sp.add_parser("seamless-loop", help="Make an image horizontally, vertically, or four-way seamlessly tileable.")
    sl.add_argument("--source", required=True, help="Source image path or V2 asset_id.")
    sl.add_argument("--prompt", default="", help="Optional seam guidance prompt.")
    sl.add_argument("--mode", choices=("basic", "full", "texture"), default="basic", help="Loop mode (default: basic; use texture for four-way).")
    sl.add_argument("--direction", choices=("horizontal", "vertical"), default="horizontal", help="Loop axis (default: horizontal).")
    sl.add_argument("--region-percent", type=float, default=30.0, help="Editable seam band percent (default: 30.0).")
    sl.add_argument("--generation-strength", type=float, default=None, help="Optional generation strength.")
    sl.add_argument("--full-edge-crop-percent", type=float, default=15.0, help="Edge crop percent for full mode (default: 15.0).")
    sl.add_argument("--restore-shifted", action=argparse.BooleanOptionalAction, default=True, help="Restore original shift offset (default: true).")
    sl.add_argument("--crop-only", action=argparse.BooleanOptionalAction, default=False, help="Crop/prepare edges without AI generation (default: false).")
    sl.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Resolution tier (default: 1K).")
    sl.add_argument("--model", type=_MODEL_NB_PAIR, default=None, help="Optional model override (nano-banana|nano-banana-3).")
    sl.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(sl)
    sl.set_defaults(handler=_handle_seamless_loop)

    # 9. normal-map
    nm = sp.add_parser("normal-map", help="Generate an AI normal map for a static sprite (use scripts/normal-map.py for free offline).")
    nm.add_argument("--source", required=True, help="Source image path or V2 asset_id.")
    nm.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel", help="Style mode (default: pixel).")
    add_common_execution_args(nm)
    nm.set_defaults(handler=_handle_normal_map)

    # 10. analyze
    an = sp.add_parser("analyze", help="Analyze a game-art image against a prompt (returns structured text/JSON).")
    an.add_argument("--source", required=True, help="Image path or V2 asset_id.")
    an.add_argument("--prompt", required=True, help="Analysis question or inspection checklist.")
    an.add_argument("--output-format", default="", help="Optional output format instruction (e.g. json).")
    an.add_argument("--quality", choices=("standard", "medium", "advanced"), default="medium", help="Analysis quality tier (default: medium).")
    add_common_execution_args(an)
    an.set_defaults(handler=_handle_analyze)

    split = sp.add_parser("layer-split", help="Split a static image into 2-6 aligned layers (repeat passes for >6 parts).")
    split.add_argument("--source", required=True, help="Source image path or V2 asset_id.")
    split.add_argument("--layers", required=True, help="Bottom-to-top JSON layer specs or @file (2-6 layers). Set the first role to foreground to omit the background.")
    split.add_argument(
        "--region",
        default=None,
        help="Optional non-destructive local crop/mask region: normalized 'x1,y1,x2,y2', JSON object/array, or @file.",
    )
    split.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Generation resolution (default: 1K).")
    split.add_argument("--style-mode", choices=("hd", "pixel"), default="hd", help="Use pixel to restore the source grid (default: hd).")
    add_common_execution_args(split)
    split.set_defaults(handler=_handle_layer_split)


def _parse_layer_split_region(raw: str | None) -> dict[str, Any] | list[dict[str, Any]] | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text.startswith(("@", "{", "[")):
        parsed = parse_json_arg(text, label="region")
        if not isinstance(parsed, (dict, list)):
            raise ValueError("--region JSON must be an object or a list of mark objects")
        return parsed
    parts = [segment.strip() for segment in text.split(",")]
    if len(parts) != 4:
        raise ValueError("--region expects normalized 'x1,y1,x2,y2', JSON object/array, or @file")
    try:
        x1, y1, x2, y2 = (float(part) for part in parts)
    except ValueError as exc:
        raise ValueError("--region coordinates must be numbers in [0, 1]") from exc
    if any(v != v or v < 0.0 or v > 1.0 for v in (x1, y1, x2, y2)):
        raise ValueError("--region coordinates must be normalized between 0 and 1")
    left, right = (x1, x2) if x1 <= x2 else (x2, x1)
    top, bottom = (y1, y2) if y1 <= y2 else (y2, y1)
    if right - left < 0.002 or bottom - top < 0.002:
        raise ValueError("--region area is too small")
    return {"bbox": [round(left, 5), round(top, 5), round(right, 5), round(bottom, 5)]}


def _handle_layer_split(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    layers = parse_json_arg(args.layers, label="layers")
    if not isinstance(layers, list) or not 2 <= len(layers) <= 6 or not all(isinstance(layer, dict) for layer in layers):
        raise ValueError("--layers requires 2-6 layer objects")
    source_region = _parse_layer_split_region(getattr(args, "region", None))
    source_id = "quote-placeholder" if args.quote else client.ensure_asset_id(
        args.source, kind="image", project_id=args.project_id,
    )
    settings = {"resolution": args.resolution, "style_mode": args.style_mode}
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        **settings,
        "source_asset_id": source_id,
        "layers": layers,
    }
    if source_region is not None:
        body["source_region"] = source_region
    return client.submit_and_run(
        "/api/v2/tools/image-layer-split",
        body,
        args=args,
        operation="tools/image-layer-split",
        quote_params={**settings, "layer_count": len(layers)},
        slug_seed="image-layer-split",
    )


def _handle_edit(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    model = args.model if _was_explicit(args, "model") else ("image-2.5" if args.style_mode == "hd" else "nano-banana")
    resolution = args.resolution if _was_explicit(args, "resolution") else ("2K" if args.style_mode == "hd" else "1K")
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    region_markup = parse_json_arg(args.region_markup, label="region_markup")
    ref_markups = parse_json_arg(args.reference_markups, label="reference_markups")

    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "reference_asset_ids": ref_ids,
        "prompt": args.prompt,
        "style_mode": args.style_mode,
        "strict": args.strict,
        "pixelation_method": "regional" if args.regional_pixelation else "whole",
        "remove_bg_method": args.remove_bg,
        "model": model,
        "quality": args.quality,
        "resolution": resolution,
        "aspect_ratio": args.aspect_ratio,
    }
    if args.multi_pixelation is not None:
        body["multi_pixelation"] = args.multi_pixelation
    if region_markup is not None:
        body["region_markup"] = region_markup
    if ref_markups is not None:
        body["reference_markups"] = ref_markups
    if args.job_name:
        body["job_name"] = args.job_name

    quote_params: dict[str, Any] | None = None
    fallback_note = ""
    if quote_only:
        quote_params = {**body, "reference_image_count": 1 + len(args.ref)}
        media_info = client.inspect_media_for_quote(args.source)
        w, h = media_info.get("width"), media_info.get("height")
        if isinstance(w, int) and isinstance(h, int) and 1 <= w <= 8192 and 1 <= h <= 8192:
            quote_params["width"] = w
            quote_params["height"] = h
        elif model in {"image-2.5", "image-2.6"}:
            fallback_note = "Source image dimensions were unavailable; quote uses requested resolution tier."

    result = client.submit_and_run(
        "/api/v2/tools/image-edit",
        body,
        args=args,
        operation="tools/image-edit",
        quote_params=quote_params,
        slug_seed="image-edit",
    )
    if quote_only and fallback_note and isinstance(result, dict):
        result = {**result, "estimate_basis": "default_fallback", "estimate_warning": fallback_note}
    return result


def _handle_clone(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    quality = (
        args.quality
        if _was_explicit(args, "quality")
        else ("standard" if args.model in _NANO_BANANA_MODELS else "detailed")
    )
    if args.model in _NANO_BANANA_MODELS and quality != "standard":
        raise ValueError(
            "--quality detailed/ultimate requires --model image-2.5 or image-2.6 "
            f"(omit --quality or pass --quality standard for {args.model})"
        )
    remove_bg = args.remove_bg if _was_explicit(args, "remove_bg") else ("none" if args.model == "nano-banana" else "standard")
    prompt = args.prompt or f"参考图 1 的布局，生成{args.count} 个不同外观的美术资产，保持美术风格一致。"
    ref_ids = ["quote-placeholder"] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)

    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "reference_asset_ids": ref_ids,
        "prompt": prompt,
        "skip_prompt_optimization": args.skip_prompt_optimization,
        "count": args.count,
        "fit_mode": args.fit_mode,
        "style_mode": args.style_mode,
        "model": args.model,
        "quality": quality,
        "resolution": args.resolution,
        "remove_bg_method": remove_bg,
    }
    if args.cell_width is not None:
        body["cell_width"] = args.cell_width
    if args.cell_height is not None:
        body["cell_height"] = args.cell_height
    if args.job_name:
        body["job_name"] = args.job_name

    quote_params: dict[str, Any] | None = None
    fallback_note = ""
    if quote_only:
        quote_params = dict(body)
        if args.cell_width is None and args.cell_height is None and args.ref:
            media_info = client.inspect_media_for_quote(args.ref[0])
            w, h = media_info.get("width"), media_info.get("height")
            if isinstance(w, int) and isinstance(h, int) and 1 <= w <= 4096 and 1 <= h <= 4096:
                quote_params["width"] = w
                quote_params["height"] = h
            else:
                fallback_note = "Reference image dimensions were unavailable; quote uses requested resolution tier."

    result = client.submit_and_run(
        "/api/v2/tools/asset-clone",
        body,
        args=args,
        operation="tools/asset-clone",
        quote_params=quote_params,
        slug_seed=f"clone-{args.count}",
    )
    if quote_only and fallback_note and isinstance(result, dict):
        result = {**result, "estimate_basis": "default_fallback", "estimate_warning": fallback_note}
    return result


def _handle_clone_prompt(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json(
        "POST",
        "/api/v2/tools/asset-clone/polish-prompt",
        json_body={"prompt": args.prompt, "count": args.count},
        auth_required=True,
    )
    return payload


def _handle_upgrade(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    model = args.model if _was_explicit(args, "model") else ("image-2.5" if args.style_mode == "hd" else "nano-banana")
    resolution = args.resolution if _was_explicit(args, "resolution") else ("2K" if args.style_mode == "hd" else "1K")
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    count = args.count if args.count is not None else len(args.prompt)

    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "prompts": list(args.prompt),
        "count": count,
        "style_mode": args.style_mode,
        "model": model,
        "quality": args.quality,
        "resolution": resolution,
        "remove_bg_method": args.remove_bg,
    }
    if args.job_name:
        body["job_name"] = args.job_name

    quote_params: dict[str, Any] | None = None
    fallback_note = ""
    if quote_only:
        quote_params = dict(body)
        media_info = client.inspect_media_for_quote(args.source)
        w, h = media_info.get("width"), media_info.get("height")
        if isinstance(w, int) and isinstance(h, int) and 1 <= w <= 8192 and 1 <= h <= 8192:
            quote_params["width"] = w
            quote_params["height"] = h
        elif model in {"image-2.5", "image-2.6"}:
            fallback_note = "Source image dimensions were unavailable; quote uses requested resolution tier."

    result = client.submit_and_run(
        "/api/v2/tools/asset-upgrade",
        body,
        args=args,
        operation="tools/asset-upgrade",
        quote_params=quote_params,
        slug_seed="upgrade",
    )
    if quote_only and fallback_note and isinstance(result, dict):
        result = {**result, "estimate_basis": "default_fallback", "estimate_warning": fallback_note}
    return result


def _handle_upgrade_prompts(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    project_id = getattr(args, "project_id", None)
    source_id = client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        "source_asset_id": source_id,
        "prompt": args.prompt,
        "count": args.count,
        "language": normalize_language(args.language, default="zh"),
    }
    if project_id:
        body["project_id"] = project_id
    _, payload = client.request_json(
        "POST",
        "/api/v2/tools/asset-upgrade/draft-prompts",
        json_body=body,
        auth_required=True,
    )
    return payload


def _handle_multi_view(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "style_mode": args.style_mode,
        "resolution": args.resolution,
        "remove_bg_method": args.remove_bg,
        "direction_mode": args.direction_mode,
        "orientation": args.direction,
        "prompt": args.prompt,
    }
    if args.aspect_ratio:
        body["aspect_ratio"] = args.aspect_ratio
    if args.size is not None:
        body["size"] = args.size
    return client.submit_and_run(
        "/api/v2/tools/character-multi-view",
        body,
        args=args,
        operation="tools/character-multi-view",
        slug_seed="multi-view",
    )


def _handle_remove_bg(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "style_mode": args.style_mode,
        "remove_bg_batch_size": args.remove_bg_batch_size,
        "preserve_translucency": args.preserve_translucency,
        "background_color": args.bg_color,
    }
    if _was_explicit(args, "remove_bg"):
        body["remove_bg_method"] = args.remove_bg
    if args.usage_context:
        body["usage_context"] = args.usage_context

    quote_params: dict[str, Any] | None = None
    fallback_note = ""
    if quote_only:
        quote_params = dict(body)
        media_info = client.inspect_media_for_quote(args.source)
        raw_media_kind = media_info.get("media_kind")
        raw_frame_count = media_info.get("frame_count")
        for dim_src, dim_dst in (("width", "frame_width"), ("height", "frame_height")):
            dim_val = media_info.get(dim_src)
            if isinstance(dim_val, int) and not isinstance(dim_val, bool) and 1 <= dim_val <= 16384:
                quote_params[dim_dst] = dim_val
        known_frame_count = (
            raw_frame_count
            if isinstance(raw_frame_count, int)
            and not isinstance(raw_frame_count, bool)
            and 1 <= raw_frame_count <= 10000
            else None
        )
        if raw_media_kind == "static-image":
            quote_params["media_kind"] = "static-image"
            if known_frame_count is not None:
                quote_params["frame_count"] = known_frame_count
        elif raw_media_kind in {"animated-image", "video"}:
            # Match V2 remove-background submit classification (app/api/routes/v2/tools.py:1673):
            # supported MP4/video inputs are decoded as animated-image frames and priced by frame_count.
            if known_frame_count is not None:
                quote_params["media_kind"] = "animated-image"
                quote_params["frame_count"] = known_frame_count
            else:
                quote_params["media_kind"] = "static-image"
                fallback_note = (
                    "Input media frame count could not be inspected; "
                    "quote uses single-frame static-image fallback."
                )
        else:
            fallback_note = (
                "Input media kind or frame count could not be inspected; "
                "quote uses single-frame static-image fallback."
            )

    result = client.submit_and_run(
        "/api/v2/tools/remove-background",
        body,
        args=args,
        operation="tools/remove-background",
        quote_params=quote_params,
        slug_seed="remove-bg",
    )
    if quote_only and fallback_note and isinstance(result, dict):
        result = {**result, "estimate_basis": "default_fallback", "estimate_warning": fallback_note}
    return result


def _handle_seamless_loop(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "prompt": args.prompt,
        "mode": args.mode,
        "direction": args.direction,
        "region_percent": args.region_percent,
        "full_edge_crop_percent": args.full_edge_crop_percent,
        "restore_shifted": args.restore_shifted,
        "crop_only": args.crop_only,
        "resolution": args.resolution,
    }
    if args.generation_strength is not None:
        body["generation_strength"] = args.generation_strength
    if args.model:
        body["model"] = args.model
    if args.job_name:
        body["job_name"] = args.job_name
    return client.submit_and_run(
        "/api/v2/tools/image-seamless-loop",
        body,
        args=args,
        operation="tools/image-seamless-loop",
        slug_seed="seamless-loop",
    )


def _handle_normal_map(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "style_mode": args.style_mode,
    }
    return client.submit_and_run(
        "/api/v2/tools/normal-map",
        body,
        args=args,
        operation="tools/normal-map",
        slug_seed="normal-map",
    )


def _handle_analyze(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "prompt": args.prompt,
        "output_format": args.output_format,
        "quality": args.quality,
    }
    return client.submit_and_run(
        "/api/v2/tools/image-analysis",
        body,
        args=args,
        operation="tools/image-analysis",
        slug_seed="image-analysis",
        allow_empty_outputs=True,
    )
