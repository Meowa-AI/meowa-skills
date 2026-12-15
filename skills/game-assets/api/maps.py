"""Maps, textures, tilesets, side-scrolling, and map expansion commands: meowa.py maps ..."""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from api.client import (
    MeowaClient,
    add_common_execution_args,
    build_common_job_fields,
    is_asset_id,
    make_model_type,
    parse_coord,
    parse_json_arg,
)
from api.download import safe_slug

_MODEL_EXPAND = make_model_type(("nano-banana", "nano-banana-3", "image-2.5"))
_EXPAND_DEFAULT_BASE_PROMPT = (
    "俯视角场景，建筑必须水平或者垂直，拒绝 45° 倾斜。同时排除任何人物、文字、远景与天空相关的描述。"
)
_HD_SIDE_ART_STYLES = ("2d_hd", "2d_cartoon", "2d_ink", "clay", "low_poly_3d", "steampunk", "anime_hd")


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
    p = subparsers.add_parser("maps", help="Map tile/texture libraries, seamless textures, tilesets, iso/hex tiles, side-scrolling, map expand.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    # 1. tile-library
    tl = sp.add_parser("tile-library", help="Search official isometric/hex reference tile presets.")
    tl.add_argument("--q", default="", help="Search keywords.")
    tl.add_argument("--catalog-id", default="", help="Filter by catalog ID.")
    tl.add_argument("--template", default="", help="Filter by template ID.")
    tl.add_argument("--group", default="", help="Filter by group.")
    tl.add_argument("--rendering-mode", default="", choices=("", "pixelated", "smooth"), help="Filter by rendering mode.")
    tl.add_argument("--limit", type=int, default=50, help="Max items (default: 50).")
    tl.add_argument("--offset", type=int, default=0, help="Pagination offset (default: 0).")
    add_common_execution_args(tl, with_job_controls=False)
    tl.set_defaults(handler=_handle_tile_library)

    # 2. tile-download
    td = sp.add_parser("tile-download", help="Download selected official reference tiles to a local directory.")
    td.add_argument("--preset-id", action="append", default=[], help="Tile preset ID to download (repeatable).")
    td.add_argument("--q", default="", help="Search keywords when --preset-id is omitted.")
    td.add_argument("--catalog-id", default="", help="Filter by catalog ID.")
    td.add_argument("--template", default="", help="Filter by template ID.")
    td.add_argument("--group", default="", help="Filter by group.")
    td.add_argument("--limit", type=int, default=10, help="Max items when searching (default: 10).")
    add_common_execution_args(td, with_job_controls=False)
    td.set_defaults(handler=_handle_tile_download)

    # 3. texture-library
    txl = sp.add_parser("texture-library", help="Search official 16/32/64px seamless texture catalog.")
    txl.add_argument("--tile-size", type=int, choices=(16, 32, 64), default=None, help="Filter by tile size (16px is catalog_only).")
    txl.add_argument("--category", default="", help="Filter by category.")
    txl.add_argument("--q", default="", help="Search keywords.")
    txl.add_argument("--color", default="", help="Filter by color tag.")
    txl.add_argument("--limit", type=int, default=50, help="Max items (default: 50).")
    txl.add_argument("--offset", type=int, default=0, help="Pagination offset (default: 0).")
    add_common_execution_args(txl, with_job_controls=False)
    txl.set_defaults(handler=_handle_texture_library)

    # 4. texture-download
    txd = sp.add_parser("texture-download", help="Download selected official seamless textures locally.")
    txd.add_argument("--id", dest="texture_ids", action="append", default=[], help="Texture ID to download (repeatable).")
    txd.add_argument("--tile-size", type=int, choices=(16, 32, 64), default=None, help="Filter by tile size.")
    txd.add_argument("--category", default="", help="Filter by category.")
    txd.add_argument("--q", default="", help="Search keywords when --id is omitted.")
    txd.add_argument("--limit", type=int, default=10, help="Max items (default: 10).")
    add_common_execution_args(txd, with_job_controls=False)
    txd.set_defaults(handler=_handle_texture_download)

    # 5 & 6. flat-texture / iso-texture
    for action_name, help_text, handler in (
        ("flat-texture", "Generate 32/64px flat seamless pixel textures.", _handle_flat_texture),
        ("iso-texture", "Generate 2:1 isometric seamless textures.", _handle_iso_texture),
    ):
        tx = sp.add_parser(action_name, help=help_text)
        tx.add_argument("--prompt", default="", help="Material description.")
        tx.add_argument("--tile-size", type=int, choices=(32, 64), default=64, help="Target pixel size 32|64 (default: 64).")
        tx.add_argument("--template", default="", help="Optional texture template ID.")
        tx.add_argument("--texture-name", action="append", default=[], help="Optional texture item name (repeatable).")
        tx.add_argument("--ref", action="append", default=[], help="Reference texture image path or asset_id (repeatable).")
        tx.add_argument("--padding-mode", choices=("no_padding", "padded"), default="no_padding", help="Padding mode (default: no_padding).")
        tx.add_argument("--edge-fill-pixels", type=int, default=1, help="Edge fill pixels when padded (default: 1).")
        tx.add_argument("--self-loop", action=argparse.BooleanOptionalAction, default=True, help="Ensure four-way seamless loop (default: true).")
        add_common_execution_args(tx)
        tx.set_defaults(handler=handler)

    # 7. flat-tileset
    ft = sp.add_parser("flat-tileset", help="Generate 32/64px flat Dual-Grid, blueprint, or side-view platform tilesets.")
    ft.add_argument("--prompt", default="", help="Terrain/tileset description.")
    ft.add_argument("--tile-size", type=int, choices=(32, 64), default=64, help="Target tile size 32|64 (default: 64).")
    ft.add_argument("--template", action=_TrackExplicit, default="dual_grid_15", help="Tileset template (dual_grid_15|dual_grid_15_32px|tile-15|dual_grid_pro; default: dual_grid_15 for 64px, dual_grid_15_32px for 32px).")
    ft.add_argument("--tileset-mode", default="dual-grid-15", help="Tileset mode (default: dual-grid-15).")
    ft.add_argument("--terrain-mode", choices=("dual", "single"), default="dual", help="Dual or single terrain (default: dual).")
    ft.add_argument("--single-terrain-region", choices=("", "foreground", "background"), default="", help="Region for single terrain mode.")
    ft.add_argument("--single-terrain-show-base-color", action=argparse.BooleanOptionalAction, default=False, help="Show base color in single terrain mode.")
    ft.add_argument("--single-terrain-boundary-gap", type=int, default=None, help="Boundary gap pixels for single terrain.")
    ft.add_argument("--remove-bg", choices=("", "none", "standard", "advanced"), default="", help="Background removal method.")
    ft.add_argument("--foreground-color", default="", help="Foreground terrain color.")
    ft.add_argument("--bg-color", default="", help="Background terrain color.")
    ft.add_argument("--terrain-color", default="", help="Terrain color.")
    ft.add_argument("--foreground-texture", default=None, help="Foreground texture image path or asset_id.")
    ft.add_argument("--background-texture", default=None, help="Background texture image path or asset_id.")
    ft.add_argument("--texture-reference-size", type=int, default=None, help="Square reference texture size.")
    ft.add_argument("--texture-reference-mode", choices=("texture_block_fill", "white_region_fill"), default="white_region_fill", help="Texture fill mode (default: white_region_fill).")
    ft.add_argument("--roundness", type=float, default=None, help="Blueprint roundness.")
    ft.add_argument("--chamfer", type=float, default=None, help="Blueprint chamfer.")
    ft.add_argument("--waviness", type=float, default=None, help="Blueprint waviness.")
    ft.add_argument("--roughness", type=float, default=None, help="Blueprint roughness.")
    ft.add_argument("--shape-seed", type=int, default=None, help="Blueprint shape seed.")
    ft.add_argument("--connect-diagonals", action=argparse.BooleanOptionalAction, default=None, help="Blueprint connect diagonals.")
    ft.add_argument("--relief", choices=("", "flat", "raised", "sunken", "cliff", "cliff_tall", "platform"), default="", help="Blueprint terrain relief (cliff_tall: full-tile cliff, dual terrain only, 27 tiles in a 4x7 map).")
    ft.add_argument("--transition-strength", type=float, default=None, help="Transition edge strength.")
    ft.add_argument("--transition-color", default="", help="Transition color.")
    ft.add_argument("--transition-description", default="", help="Transition description.")
    ft.add_argument("--wall-foot", action=argparse.BooleanOptionalAction, default=True, help="Include wall foot on raised/cliff (default: true).")
    ft.add_argument("--cliff-color", default="", help="Cliff face color.")
    ft.add_argument("--cliff-description", default="", help="Cliff face description.")
    ft.add_argument("--platform-bottom-description", default="", help="Side-view platform underside description.")
    ft.add_argument("--platform-side-description", default="", help="Side-view platform side edge description.")
    add_common_execution_args(ft)
    ft.set_defaults(handler=_handle_flat_tileset)

    # 8. iso-tileset
    it = sp.add_parser("iso-tileset", help="Generate isometric Dual-Grid terrain tileset.")
    it.add_argument("--prompt", default="", help="Terrain/tileset description.")
    it.add_argument("--template", default="", help="Optional tileset template ID.")
    it.add_argument("--tileset-mode", default="dual-grid-15", help="Tileset mode (default: dual-grid-15).")
    it.add_argument("--terrain-mode", choices=("dual", "single"), default="dual", help="Dual or single terrain (default: dual).")
    it.add_argument("--single-terrain-region", choices=("", "foreground", "background"), default="", help="Region for single terrain mode.")
    it.add_argument("--single-terrain-show-base-color", action=argparse.BooleanOptionalAction, default=False, help="Show base color in single terrain mode.")
    it.add_argument("--single-terrain-boundary-gap", type=int, default=None, help="Boundary gap pixels.")
    it.add_argument("--remove-bg", choices=("", "none", "standard", "advanced"), default="", help="Background removal method.")
    it.add_argument("--foreground-color", default="", help="Foreground color.")
    it.add_argument("--bg-color", default="", help="Background color.")
    it.add_argument("--terrain-color", default="", help="Terrain color.")
    it.add_argument("--foreground-texture", default=None, help="Foreground texture image path or asset_id.")
    it.add_argument("--background-texture", default=None, help="Background texture image path or asset_id.")
    it.add_argument("--texture-reference-size", type=int, default=None, help="Texture reference size.")
    it.add_argument("--texture-reference-mode", choices=("texture_block_fill", "white_region_fill"), default="white_region_fill", help="Texture fill mode.")
    add_common_execution_args(it)
    it.set_defaults(handler=_handle_iso_tileset)

    # 9. pixel-iso
    pi = sp.add_parser("pixel-iso", help="Generate pixel isometric map tiles.")
    pi.add_argument("--prompt", required=True, help="Tile description.")
    pi.add_argument("--ref", action="append", required=True, help="Reference tile image paths or asset_ids (repeatable).")
    pi.add_argument("--mode", choices=("standard", "edit", "tetraploid", "road", "wall"), default="standard", help="Tile mode (default: standard).")
    pi.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="standard", help="Background removal (default: standard).")
    pi.add_argument("--similar-tiles", action=argparse.BooleanOptionalAction, default=False, help="Generate similar tile variants (default: false).")
    pi.add_argument("--tile-only", action=argparse.BooleanOptionalAction, default=False, help="Generate tile without extra props (default: false).")
    pi.add_argument("--road-template", default="", help="Road template ID when --mode road.")
    pi.add_argument("--road-width", type=int, default=None, help="Road width when --mode road.")
    add_common_execution_args(pi)
    pi.set_defaults(handler=_handle_pixel_iso)

    # 10. hd-iso
    hi = sp.add_parser("hd-iso", help="Generate HD isometric map tiles (1x1 standard, 2x2 tetraploid, or style_quad).")
    hi.add_argument("--prompt", default="", help="Tile description.")
    hi.add_argument("--template", default="", help="Optional template ID.")
    hi.add_argument("--ref", action="append", default=[], help="Uploaded reference tile paths or asset_ids (repeatable).")
    hi.add_argument("--preset-id", action="append", default=[], help="Official catalog preset IDs (repeatable).")
    hi.add_argument("--mode", choices=("standard", "tetraploid", "style_quad"), default="standard", help="Mode (default: standard).")
    hi.add_argument("--similar-tiles", action=argparse.BooleanOptionalAction, default=True, help="Generate similar tiles (default: true).")
    hi.add_argument("--tile-only", action=argparse.BooleanOptionalAction, default=False, help="Tile only (default: false).")
    hi.add_argument("--style-name", default="", help="Style name (for style_quad).")
    hi.add_argument("--style-description", default="", help="Style description (for style_quad).")
    hi.add_argument("--top-left", default="", help="Top-left cell description (style_quad).")
    hi.add_argument("--top-right", default="", help="Top-right cell description (style_quad).")
    hi.add_argument("--bottom-left", default="", help="Bottom-left cell description (style_quad).")
    hi.add_argument("--bottom-right", default="", help="Bottom-right cell description (style_quad).")
    add_common_execution_args(hi)
    hi.set_defaults(handler=_handle_hd_iso)

    # 11. pixel-hex
    ph = sp.add_parser("pixel-hex", help="Generate pixel hexagonal map tiles.")
    ph.add_argument("--prompt", required=True, help="Tile description.")
    ph.add_argument("--ref", action="append", required=True, help="Reference tile paths or asset_ids (repeatable).")
    ph.add_argument("--mode", choices=("standard", "edit", "tetraploid", "heptaploid"), default="standard", help="Hex tile mode (default: standard).")
    ph.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="standard", help="Background removal (default: standard).")
    ph.add_argument("--similar-tiles", action=argparse.BooleanOptionalAction, default=True, help="Generate similar tiles (default: true).")
    ph.add_argument("--tile-only", action=argparse.BooleanOptionalAction, default=False, help="Tile only (default: false).")
    add_common_execution_args(ph)
    ph.set_defaults(handler=_handle_pixel_hex)

    # 12. hd-hex
    hh = sp.add_parser("hd-hex", help="Generate HD hexagonal map tiles (standard or tetraploid).")
    hh.add_argument("--prompt", required=True, help="Tile description.")
    hh.add_argument("--template", default="", help="Optional template ID.")
    hh.add_argument("--ref", action="append", default=[], help="Uploaded reference tile paths or asset_ids (repeatable).")
    hh.add_argument("--preset-id", action="append", default=[], help="Official catalog preset IDs (repeatable).")
    hh.add_argument("--mode", choices=("standard", "tetraploid"), default="standard", help="Mode (default: standard).")
    hh.add_argument("--similar-tiles", action=argparse.BooleanOptionalAction, default=True, help="Generate similar tiles (default: true).")
    hh.add_argument("--tile-only", action=argparse.BooleanOptionalAction, default=False, help="Tile only (default: false).")
    add_common_execution_args(hh)
    hh.set_defaults(handler=_handle_hd_hex)

    # 13 & 14. pixel-side-scrolling & prefabs
    pss = sp.add_parser("pixel-side-scrolling", help="Generate 3-layer pixel parallax side-scrolling map layers.")
    _add_side_scrolling_common(pss)
    pss.add_argument("--bg-color", choices=("gray_screen", "white", "green_screen"), default="gray_screen", help="Removal screen backdrop (default: gray_screen).")
    pss.add_argument("--remove-bg", choices=("standard", "advanced"), default="standard", help="Layer removal method (default: standard).")
    pss.add_argument("--pixel-size", type=int, default=0, help="Explicit pixel size for post_only (default: 0).")
    add_common_execution_args(pss)
    pss.set_defaults(handler=_handle_pixel_side_scrolling)

    pssp = sp.add_parser("pixel-side-scrolling-prefabs", help="List built-in pixel side-scrolling map prefabs.")
    add_common_execution_args(pssp, with_job_controls=False)
    pssp.set_defaults(handler=_handle_pixel_side_scrolling_prefabs)

    # 15 & 16. hd-side-scrolling & prefabs
    hss = sp.add_parser("hd-side-scrolling", help="Generate 3-layer HD parallax side-scrolling map layers.")
    _add_side_scrolling_common(hss)
    hss.add_argument("--art-style", choices=_HD_SIDE_ART_STYLES, default="2d_hd", help="HD art style (default: 2d_hd).")
    hss.add_argument("--custom-art-style", default="", help="Optional custom art style override.")
    add_common_execution_args(hss)
    hss.set_defaults(handler=_handle_hd_side_scrolling)

    hssp = sp.add_parser("hd-side-scrolling-prefabs", help="List built-in HD side-scrolling map prefabs.")
    add_common_execution_args(hssp, with_job_controls=False)
    hssp.set_defaults(handler=_handle_hd_side_scrolling_prefabs)

    # 17. expand
    ex = sp.add_parser("expand", help="Coordinate-grid map image expansion.")
    ex.add_argument("--target-coord", type=parse_coord, required=True, help="Target grid coordinate ROW,COL (e.g. 0,1).")
    ex.add_argument("--source", default=None, help="Primary reference tile path or asset_id.")
    ex.add_argument("--neighbor-top", default=None, help="Top neighbor image path or asset_id.")
    ex.add_argument("--neighbor-bottom", default=None, help="Bottom neighbor image path or asset_id.")
    ex.add_argument("--neighbor-left", default=None, help="Left neighbor image path or asset_id.")
    ex.add_argument("--neighbor-right", default=None, help="Right neighbor image path or asset_id.")
    ex.add_argument("--prompt", default="", help="Custom tile content prompt.")
    ex.add_argument("--base-prompt", default=_EXPAND_DEFAULT_BASE_PROMPT, help="Shared scene base prompt.")
    ex.add_argument("--style-mode", choices=("pixel", "hd"), default="hd", help="Style mode (default: hd).")
    ex.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Resolution tier (default: 1K).")
    ex.add_argument("--aspect-ratio", choices=("auto", "16:9", "9:16", "4:3", "3:4", "1:1"), default="auto", help="Aspect ratio (default: auto).")
    ex.add_argument("--view", choices=("isometric", "side-view", "top-down-60", "top-down-90"), default="top-down-60", help="View preset (default: top-down-60).")
    ex.add_argument("--model", type=_MODEL_EXPAND, default="nano-banana", help="Model: nano-banana, nano-banana-3, or image-2.5 (default: nano-banana).")
    ex.add_argument("--quality", choices=("standard", "detailed", "ultimate"), default="detailed", help="Quality tier when model=image-2.5 (default: detailed).")
    ex.add_argument("--overlap-percent", type=int, default=20, help="Tile overlap percent (default: 20).")
    ex.add_argument("--feather-percent", type=int, default=None, help="Tile feather blend percent (default: min(10, overlap-1), must be < overlap).")
    add_common_execution_args(ex)
    ex.set_defaults(handler=_handle_expand)

    # 18. expand-prompt
    exp = sp.add_parser("expand-prompt", help="Rewrite/polish an expansion tile prompt for a given direction.")
    exp.add_argument("--source", required=True, help="Source tile image path or asset_id.")
    exp.add_argument("--prompt", required=True, help="Initial prompt.")
    exp.add_argument("--direction", choices=("center", "top", "left", "right", "bottom", "top-left", "top-right", "bottom-left", "bottom-right"), default="center", help="Expansion direction (default: center).")
    exp.add_argument("--style-mode", choices=("pixel", "hd"), default="hd", help="Style mode (default: hd).")
    exp.add_argument("--view", choices=("isometric", "side-view", "top-down-60", "top-down-90"), default="top-down-60", help="View preset (default: top-down-60).")
    add_common_execution_args(exp, with_job_controls=False)
    exp.set_defaults(handler=_handle_expand_prompt)

    # 19. expand-export
    exe = sp.add_parser("expand-export", help="Export expanded map tiles as assembled PNG, split ZIP, or Godot ZIP.")
    exe.add_argument("--tiles-json", required=True, help="JSON array or @file of tiles [{coord:[r,c], asset_id|path, display_feather?}].")
    exe.add_argument("--aspect-ratio", choices=("auto", "16:9", "9:16", "4:3", "3:4", "1:1"), required=True, help="Tile aspect ratio (use auto for nano-banana-3 pixel auto projects).")
    exe.add_argument("--style-mode", choices=("pixel", "hd"), default="hd", help="Style mode (default: hd).")
    exe.add_argument("--resolution", choices=("1K", "2K"), default="1K", help="Resolution tier (default: 1K).")
    exe.add_argument("--model", type=_MODEL_EXPAND, default="nano-banana", help="Model used during generation: nano-banana, nano-banana-3, or image-2.5 (default: nano-banana).")
    exe.add_argument("--overlap-percent", type=int, default=20, help="Tile overlap percent (default: 20).")
    exe.add_argument("--export-kind", choices=("assembled", "split", "godot"), default="assembled", help="Export artifact format (default: assembled).")
    add_common_execution_args(exe, with_job_controls=False)
    exe.set_defaults(handler=_handle_expand_export)


def _add_side_scrolling_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--midground", default="", help="Playable midground description.")
    parser.add_argument("--background", default="", help="Distant background description.")
    parser.add_argument("--foreground", default="", help="Near-camera foreground description.")
    parser.add_argument("--source", default=None, help="Optional reference image path or asset_id.")
    parser.add_argument("--mode", choices=("", "preview", "full", "post_only"), default="", help="Pipeline mode.")
    parser.add_argument("--only-mid-depth", action=argparse.BooleanOptionalAction, default=False, help="Generate midground only.")
    parser.add_argument("--target-layer", action="append", choices=("midground", "background", "foreground"), default=[], help="Target layer(s) to generate (repeatable).")
    parser.add_argument("--template", default="", help="Optional prefab template ID.")
    parser.add_argument("--loop-midground", action=argparse.BooleanOptionalAction, default=False, help="Loop midground horizontally.")
    parser.add_argument("--loop-background", action=argparse.BooleanOptionalAction, default=False, help="Loop background horizontally.")
    parser.add_argument("--loop-foreground", action=argparse.BooleanOptionalAction, default=False, help="Loop foreground horizontally.")
    parser.add_argument("--loop-only", action=argparse.BooleanOptionalAction, default=False, help="Loop existing layer only.")
    parser.add_argument("--layer", choices=("", "midground", "background", "foreground"), default="", help="Single layer for post_only/loop_only.")
    parser.add_argument("--layers-json", default="", help="Optional layers JSON object or @file.")
    parser.add_argument("--layer-sources-json", default="", help="Optional layer_sources JSON object or @file.")
    parser.add_argument("--postprocess-json", default="", help="Optional postprocess JSON object or @file.")
    parser.add_argument("--background-layer-file", default=None, help="Optional existing background layer image/asset_id.")
    parser.add_argument("--midground-layer-file", default=None, help="Optional existing midground layer image/asset_id.")
    parser.add_argument("--foreground-layer-file", default=None, help="Optional existing foreground layer image/asset_id.")


def _handle_tile_library(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    params = {
        "q": args.q,
        "catalog_id": args.catalog_id,
        "template_id": args.template,
        "group": args.group,
        "rendering_mode": args.rendering_mode,
        "limit": args.limit,
        "offset": args.offset,
    }
    _, payload = client.request_json("GET", "/api/v2/maps/tile-library", params=params, auth_required=False)
    return payload


def _collect_wanted_catalog_items(
    client: MeowaClient,
    path: str,
    *,
    base_params: dict[str, Any],
    wanted: set[str],
) -> list[dict[str, Any]]:
    """Paginate through a public catalog endpoint until every wanted ID is resolved."""
    selected: list[dict[str, Any]] = []
    found_ids: set[str] = set()
    offset = 0
    page_size = 500
    while True:
        params = {**base_params, "limit": page_size, "offset": offset}
        _, catalog = client.request_json("GET", path, params=params, auth_required=False)
        items = [it for it in (catalog.get("items") if isinstance(catalog, dict) else None) or [] if isinstance(it, dict)]
        if not items:
            break
        for it in items:
            item_id = str(it.get("id") or "")
            if item_id in wanted and item_id not in found_ids:
                selected.append(it)
                found_ids.add(item_id)
        if found_ids >= wanted:
            break
        total = int(catalog.get("total") or 0) if isinstance(catalog, dict) else 0
        offset += len(items)
        if (total > 0 and offset >= total) or len(items) < page_size:
            break
    return selected


def _handle_tile_download(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    wanted = {s.strip() for s in args.preset_id if s.strip()}
    base_params = {
        "q": "" if wanted else args.q,
        "catalog_id": args.catalog_id,
        "template_id": args.template,
        "group": args.group,
    }
    if wanted:
        selected = _collect_wanted_catalog_items(
            client,
            "/api/v2/maps/tile-library",
            base_params=base_params,
            wanted=wanted,
        )
        missing = wanted - {str(it.get("id") or "") for it in selected}
        if missing:
            raise ValueError(f"unknown tile preset id(s): {', '.join(sorted(missing))}")
    else:
        _, catalog = client.request_json(
            "GET",
            "/api/v2/maps/tile-library",
            params={**base_params, "limit": args.limit, "offset": 0},
            auth_required=False,
        )
        items = [it for it in catalog.get("items") or [] if isinstance(it, dict)]
        selected = items[: args.limit]
    out_dir = Path(getattr(args, "output_dir", None) or getattr(args, "out", None) or "./outputs/tiles").expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []
    for idx, item in enumerate(selected):
        fname = str(item.get("filename") or f"{safe_slug(str(item.get('id') or idx))}.png")
        target = out_dir / f"{idx + 1:02d}_{safe_slug(Path(fname).stem)}{Path(fname).suffix or '.png'}"
        mime = client.download_public_media([str(item.get("url") or ""), str(item.get("url_cn") or "")], target)
        downloaded.append({"id": item.get("id"), "path": str(target), "mime_type": mime})
    return {"count": len(downloaded), "items": downloaded}


def _handle_texture_library(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    params: dict[str, Any] = {
        "category": args.category,
        "q": args.q,
        "color": args.color,
        "limit": args.limit,
        "offset": args.offset,
    }
    if args.tile_size is not None:
        params["tile_size"] = args.tile_size
    _, payload = client.request_json("GET", "/api/v2/maps/texture-library", params=params, auth_required=False)
    return payload


def _handle_texture_download(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    wanted = {s.strip() for s in args.texture_ids if s.strip()}
    base_params: dict[str, Any] = {
        "category": args.category,
        "q": "" if wanted else args.q,
    }
    if args.tile_size is not None:
        base_params["tile_size"] = args.tile_size
    if wanted:
        selected = _collect_wanted_catalog_items(
            client,
            "/api/v2/maps/texture-library",
            base_params=base_params,
            wanted=wanted,
        )
        missing = wanted - {str(it.get("id") or "") for it in selected}
        if missing:
            raise ValueError(f"unknown texture id(s): {', '.join(sorted(missing))}")
    else:
        _, catalog = client.request_json(
            "GET",
            "/api/v2/maps/texture-library",
            params={**base_params, "limit": args.limit, "offset": 0},
            auth_required=False,
        )
        items = [it for it in catalog.get("items") or [] if isinstance(it, dict)]
        selected = items[: args.limit]
    out_dir = Path(getattr(args, "output_dir", None) or getattr(args, "out", None) or "./outputs/textures").expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []
    for idx, item in enumerate(selected):
        target = out_dir / f"{idx + 1:02d}_{safe_slug(str(item.get('id') or idx))}.png"
        mime = client.download_public_media([str(item.get("url") or ""), str(item.get("url_cn") or "")], target)
        downloaded.append({"id": item.get("id"), "tile_size": item.get("tile_size"), "path": str(target), "mime_type": mime})
    return {"count": len(downloaded), "items": downloaded}


def _texture_body(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "tile_size": args.tile_size,
        "template_id": args.template,
        "reference_asset_ids": ref_ids,
        "padding_mode": args.padding_mode,
        "edge_fill_pixels": args.edge_fill_pixels,
        "self_loop": args.self_loop,
    }
    if args.texture_name:
        body["texture_names"] = list(args.texture_name)
    return body


def _handle_flat_texture(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    return client.submit_and_run(
        "/api/v2/maps/flat-texture",
        _texture_body(client, args),
        args=args,
        operation="maps/flat-texture",
        slug_seed="flat-texture",
    )


def _handle_iso_texture(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    return client.submit_and_run(
        "/api/v2/maps/isometric-texture",
        _texture_body(client, args),
        args=args,
        operation="maps/isometric-texture",
        slug_seed="iso-texture",
    )


def _handle_flat_tileset(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    fg_id = None if (quote_only or not args.foreground_texture) else client.ensure_asset_id(args.foreground_texture, kind="image", project_id=project_id)
    bg_id = None if (quote_only or not args.background_texture) else client.ensure_asset_id(args.background_texture, kind="image", project_id=project_id)
    template_id = (
        args.template
        if _was_explicit(args, "template")
        else ("dual_grid_15_32px" if args.tile_size == 32 else args.template)
    )
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "tile_size": args.tile_size,
        "template_id": template_id,
        "tileset_mode": args.tileset_mode,
        "terrain_mode": args.terrain_mode,
        "single_terrain_region": args.single_terrain_region,
        "single_terrain_show_base_color": args.single_terrain_show_base_color,
        "remove_bg_method": args.remove_bg,
        "foreground_color": args.foreground_color,
        "background_color": args.bg_color,
        "terrain_color": args.terrain_color,
        "texture_reference_mode": args.texture_reference_mode,
        "relief": args.relief,
        "transition_color": args.transition_color,
        "transition_description": args.transition_description,
        "wall_foot": args.wall_foot,
        "cliff_color": args.cliff_color,
        "cliff_description": args.cliff_description,
        "platform_bottom_description": args.platform_bottom_description,
        "platform_side_description": args.platform_side_description,
    }
    for key, val in (
        ("single_terrain_boundary_gap", args.single_terrain_boundary_gap),
        ("foreground_texture_asset_id", fg_id),
        ("background_texture_asset_id", bg_id),
        ("texture_reference_size", args.texture_reference_size),
        ("roundness", args.roundness),
        ("chamfer", args.chamfer),
        ("waviness", args.waviness),
        ("roughness", args.roughness),
        ("shape_seed", args.shape_seed),
        ("connect_diagonals", args.connect_diagonals),
        ("transition_strength", args.transition_strength),
    ):
        if val is not None:
            body[key] = val
    return client.submit_and_run(
        "/api/v2/maps/flat-tileset",
        body,
        args=args,
        operation="maps/flat-tileset",
        slug_seed="flat-tileset",
    )


def _handle_iso_tileset(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    fg_id = None if (quote_only or not args.foreground_texture) else client.ensure_asset_id(args.foreground_texture, kind="image", project_id=project_id)
    bg_id = None if (quote_only or not args.background_texture) else client.ensure_asset_id(args.background_texture, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "template_id": args.template,
        "tileset_mode": args.tileset_mode,
        "terrain_mode": args.terrain_mode,
        "single_terrain_region": args.single_terrain_region,
        "single_terrain_show_base_color": args.single_terrain_show_base_color,
        "remove_bg_method": args.remove_bg,
        "foreground_color": args.foreground_color,
        "background_color": args.bg_color,
        "terrain_color": args.terrain_color,
        "texture_reference_mode": args.texture_reference_mode,
    }
    for key, val in (
        ("single_terrain_boundary_gap", args.single_terrain_boundary_gap),
        ("foreground_texture_asset_id", fg_id),
        ("background_texture_asset_id", bg_id),
        ("texture_reference_size", args.texture_reference_size),
    ):
        if val is not None:
            body[key] = val
    return client.submit_and_run(
        "/api/v2/maps/isometric-tileset",
        body,
        args=args,
        operation="maps/isometric-tileset",
        slug_seed="iso-tileset",
    )


def _handle_pixel_iso(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = ["quote-placeholder"] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "reference_asset_ids": ref_ids,
        "mode": args.mode,
        "remove_bg_method": args.remove_bg,
        "similar_tiles": args.similar_tiles,
        "tile_only": args.tile_only,
        "road_template_id": args.road_template,
    }
    if args.road_width is not None:
        body["road_width"] = args.road_width
    return client.submit_and_run(
        "/api/v2/maps/pixel-isometric",
        body,
        args=args,
        operation="maps/pixel-isometric",
        slug_seed="pixel-iso",
    )


def _resolve_hd_preset_ids(
    client: MeowaClient,
    *,
    catalog_id: str,
    raw_ids: list[str],
    quote_only: bool,
) -> list[str]:
    cleaned = [str(item or "").strip() for item in raw_ids if str(item or "").strip()]
    if quote_only or not cleaned or all(item.startswith("catalog:") for item in cleaned):
        return cleaned
    by_id: dict[str, str] = {}
    offset = 0
    while True:
        _, payload = client.request_json(
            "GET",
            "/api/v2/maps/tile-library",
            params={"catalog_id": catalog_id, "limit": 500, "offset": offset},
            auth_required=False,
        )
        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list) or not items:
            break
        for it in items:
            if not isinstance(it, dict):
                continue
            item_id = str(it.get("id") or "").strip()
            tpl = str(it.get("template_id") or "").strip()
            grp = str(it.get("group") or "").strip()
            fname = str(it.get("filename") or "").strip()
            cid = str(it.get("catalog_id") or catalog_id).strip()
            if item_id and tpl and grp and fname:
                by_id[item_id] = f"catalog:{cid}-{tpl}-{grp}-{fname}"
        total = int(payload.get("total") or 0) if isinstance(payload, dict) else 0
        offset += len(items)
        if offset >= total or len(items) < 500:
            break
    return [item if item.startswith("catalog:") else by_id.get(item, item) for item in cleaned]


def _handle_hd_iso(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    preset_ids = _resolve_hd_preset_ids(client, catalog_id="hd-isometric", raw_ids=list(args.preset_id), quote_only=quote_only)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "template_id": args.template,
        "reference_asset_ids": ref_ids,
        "preset_ids": preset_ids,
        "mode": args.mode,
        "similar_tiles": args.similar_tiles,
        "tile_only": args.tile_only,
        "style_name": args.style_name,
        "style_description": args.style_description,
        "top_left": args.top_left,
        "top_right": args.top_right,
        "bottom_left": args.bottom_left,
        "bottom_right": args.bottom_right,
    }
    return client.submit_and_run(
        "/api/v2/maps/hd-isometric",
        body,
        args=args,
        operation="maps/hd-isometric",
        slug_seed="hd-iso",
    )


def _handle_pixel_hex(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = ["quote-placeholder"] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "reference_asset_ids": ref_ids,
        "mode": args.mode,
        "remove_bg_method": args.remove_bg,
        "similar_tiles": args.similar_tiles,
        "tile_only": args.tile_only,
    }
    return client.submit_and_run(
        "/api/v2/maps/pixel-hex",
        body,
        args=args,
        operation="maps/pixel-hex",
        slug_seed="pixel-hex",
    )


def _handle_hd_hex(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    preset_ids = _resolve_hd_preset_ids(client, catalog_id="hd-hex-isometric", raw_ids=list(args.preset_id), quote_only=quote_only)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "template_id": args.template,
        "reference_asset_ids": ref_ids,
        "preset_ids": preset_ids,
        "mode": args.mode,
        "similar_tiles": args.similar_tiles,
        "tile_only": args.tile_only,
    }
    return client.submit_and_run(
        "/api/v2/maps/hd-hex",
        body,
        args=args,
        operation="maps/hd-hex",
        slug_seed="hd-hex",
    )


def _side_scrolling_base_body(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = None if (quote_only or not args.source) else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    input_assets: list[dict[str, Any]] = []
    source_layer_names: set[str] = set()
    for role, layer_name, raw_val in (
        ("background_layer", "background", args.background_layer_file),
        ("midground_layer", "midground", args.midground_layer_file),
        ("foreground_layer", "foreground", args.foreground_layer_file),
    ):
        if raw_val:
            source_layer_names.add(layer_name)
            if quote_only:
                raw_str = str(raw_val).strip()
                aid = raw_str if is_asset_id(raw_str) else f"quote_{role}"
            else:
                aid = client.ensure_asset_id(raw_val, kind="image", project_id=project_id)
            input_assets.append({"role": role, "asset_id": aid, "ordinal": 0})
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "midground_input": args.midground,
        "background_input": args.background,
        "foreground_input": args.foreground,
        "mode": args.mode,
        "only_mid_depth": args.only_mid_depth,
        "target_layers": list(args.target_layer),
        "template_id": args.template,
        "loop_midground": args.loop_midground,
        "loop_background": args.loop_background,
        "loop_foreground": args.loop_foreground,
        "loop_only": args.loop_only,
        "layer": args.layer,
    }
    if source_id:
        body["source_asset_id"] = source_id
    if input_assets:
        body["input_assets"] = input_assets
    for field_name, raw_json in (
        ("layers", args.layers_json),
        ("layer_sources", args.layer_sources_json),
        ("postprocess", args.postprocess_json),
    ):
        parsed = parse_json_arg(raw_json, label=field_name)
        if parsed is not None:
            body[field_name] = parsed

    if not str(body.get("mode") or "").strip():
        if args.loop_only:
            body["mode"] = "post_only"
        elif args.loop_midground and args.loop_background and args.loop_foreground:
            body["mode"] = "full"
        else:
            body["mode"] = "preview"

    if str(body.get("mode") or "").strip().lower() == "preview" and (
        args.loop_midground or args.loop_background or args.loop_foreground
    ):
        raw_layers = body.get("layers")
        if raw_layers in (None, ""):
            layers_dict: dict[str, Any] = {}
            body["layers"] = layers_dict
        else:
            layers_dict = raw_layers
        if isinstance(layers_dict, dict):
            for lname, enabled in (
                ("midground", args.loop_midground),
                ("background", args.loop_background),
                ("foreground", args.loop_foreground),
            ):
                if not enabled:
                    continue
                existing_key = next(
                    (k for k in layers_dict if isinstance(k, str) and k.strip().lower() == lname),
                    lname,
                )
                lcfg = layers_dict.get(existing_key)
                if lcfg in (None, ""):
                    lcfg = {}
                    layers_dict[existing_key] = lcfg
                if isinstance(lcfg, dict):
                    pp = lcfg.get("postprocess")
                    if pp in (None, ""):
                        pp = {}
                        lcfg["postprocess"] = pp
                    if isinstance(pp, dict):
                        pp.setdefault("loop", True)

    if not body["target_layers"] and not args.only_mid_depth and body.get("mode") != "post_only" and not args.loop_only:
        # Collect any source layers declared in layer_sources / layers.source as well.
        raw_ls = body.get("layer_sources")
        if isinstance(raw_ls, dict):
            for lname, lcfg in raw_ls.items():
                if isinstance(lcfg, dict) and lcfg:
                    source_layer_names.add(str(lname).strip().lower())
        raw_layers = body.get("layers")
        if isinstance(raw_layers, dict):
            for lname, lcfg in raw_layers.items():
                if isinstance(lcfg, dict) and isinstance(lcfg.get("source"), dict):
                    stype = str(lcfg["source"].get("type") or lcfg["source"].get("source_type") or "").strip().lower()
                    if stype and stype != "generate":
                        source_layer_names.add(str(lname).strip().lower())
        prompt_layers = [
            lname
            for lname, text in (
                ("midground", args.midground),
                ("background", args.background),
                ("foreground", args.foreground),
            )
            if str(text or "").strip()
        ]
        if prompt_layers:
            derived = [lname for lname in prompt_layers if lname not in source_layer_names]
            if derived:
                body["target_layers"] = derived
    return body


def _handle_pixel_side_scrolling(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    body = _side_scrolling_base_body(client, args)
    body["background_color"] = args.bg_color
    body["remove_bg_method"] = args.remove_bg
    body["pixel_size"] = args.pixel_size
    return client.submit_and_run(
        "/api/v2/maps/pixel-side-scrolling",
        body,
        args=args,
        operation="maps/pixel-side-scrolling",
        slug_seed="pixel-side-scrolling",
    )


def _handle_pixel_side_scrolling_prefabs(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/maps/pixel-side-scrolling/prefabs", auth_required=False)
    return payload


def _handle_hd_side_scrolling(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    body = _side_scrolling_base_body(client, args)
    body["art_style"] = args.art_style
    if args.custom_art_style:
        body["custom_art_style"] = args.custom_art_style
    return client.submit_and_run(
        "/api/v2/maps/hd-side-scrolling",
        body,
        args=args,
        operation="maps/hd-side-scrolling",
        slug_seed="hd-side-scrolling",
    )


def _handle_hd_side_scrolling_prefabs(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json("GET", "/api/v2/maps/hd-side-scrolling/prefabs", auth_required=False)
    return payload


def _handle_expand(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    feather_percent = (
        int(args.feather_percent)
        if args.feather_percent is not None
        else min(10, max(0, int(args.overlap_percent) - 1))
    )
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "base_prompt": args.base_prompt,
        "style_mode": args.style_mode,
        "resolution": args.resolution,
        "aspect_ratio": args.aspect_ratio,
        "view": args.view,
        "model": args.model,
        "quality": args.quality,
        "overlap_percent": args.overlap_percent,
        "feather_percent": feather_percent,
        "target_coord": list(args.target_coord),
    }
    if not quote_only:
        for field_name, raw_val in (
            ("source_asset_id", args.source),
            ("neighbor_top_asset_id", args.neighbor_top),
            ("neighbor_bottom_asset_id", args.neighbor_bottom),
            ("neighbor_left_asset_id", args.neighbor_left),
            ("neighbor_right_asset_id", args.neighbor_right),
        ):
            if raw_val:
                body[field_name] = client.ensure_asset_id(raw_val, kind="image", project_id=project_id)
    return client.submit_and_run(
        "/api/v2/maps/image-expand",
        body,
        args=args,
        operation="maps/image-expand",
        slug_seed=f"expand-{args.target_coord[0]}_{args.target_coord[1]}",
    )


def _handle_expand_prompt(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    project_id = getattr(args, "project_id", None)
    source_id = client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        "source_asset_id": source_id,
        "prompt": args.prompt,
        "direction": args.direction,
        "style_mode": args.style_mode,
        "view": args.view,
    }
    if project_id:
        body["project_id"] = project_id
    _, payload = client.request_json("POST", "/api/v2/maps/image-expand/polish-prompt", json_body=body, auth_required=True)
    return payload


def _handle_expand_export(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    project_id = getattr(args, "project_id", None)
    raw_tiles = parse_json_arg(args.tiles_json, label="tiles_json")
    if not isinstance(raw_tiles, list) or not raw_tiles:
        raise ValueError("--tiles-json must be a non-empty JSON array")
    input_assets: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw_tiles):
        if not isinstance(entry, dict):
            raise ValueError(f"tiles[{idx}] must be an object")
        raw_asset = entry.get("asset_id") or entry.get("path") or entry.get("file")
        if not raw_asset:
            raise ValueError(f"tiles[{idx}] requires asset_id or path")
        asset_id = client.ensure_asset_id(str(raw_asset), kind="image", project_id=project_id)
        item: dict[str, Any] = {
            "role": str(entry.get("role") or "tile"),
            "asset_id": asset_id,
            "ordinal": int(entry.get("ordinal", idx)),
        }
        if entry.get("coord") is not None:
            item["coord"] = list(entry["coord"])
        if entry.get("display_feather") is not None:
            item["display_feather"] = entry["display_feather"]
        input_assets.append(item)

    body: dict[str, Any] = {
        "input_assets": input_assets,
        "style_mode": args.style_mode,
        "resolution": args.resolution,
        "aspect_ratio": args.aspect_ratio,
        "model": args.model,
        "overlap_percent": args.overlap_percent,
        "export_kind": args.export_kind,
    }
    if project_id:
        body["project_id"] = project_id

    ext = ".png" if args.export_kind == "assembled" else ".zip"
    allowed_cts = frozenset({"image/png"}) if args.export_kind == "assembled" else frozenset({"application/zip"})
    out_raw = getattr(args, "out", None) or getattr(args, "output_dir", None) or f"./outputs/map-expand-{args.export_kind}{ext}"
    out_path = Path(out_raw).expanduser()
    if out_path.suffix.lower() not in {".png", ".zip"}:
        out_path = out_path / f"map-expand-{args.export_kind}{ext}"
    return client.download_binary_post(
        "/api/v2/maps/image-expand/export",
        body,
        target_path=out_path,
        allowed_content_types=allowed_cts,
        validate_zip=(args.export_kind != "assembled"),
        zip_kind="map_expand",
    )
