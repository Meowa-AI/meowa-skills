"""Animation domain commands: meowa.py anim {v2, v2-prompt, omni-ref, omni-ref-prompt, skeleton-catalog, skeleton-search, skeleton-motion, skeleton-download, skeleton-preview, skeleton, v1, v1-prompt, keyframes, v1-remove-bg, frame-edit, equipment-split}."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any
from urllib.parse import quote
import uuid

import requests

from api.client import (
    CliUsageError,
    MeowaClient,
    add_common_execution_args,
    base_headers,
    build_common_job_fields,
    is_asset_id,
    normalize_language,
    parse_json_arg,
)
from api.download import download_file, parse_origin
from api.routing import assert_headers_allowed_for_origin

_SKELETON_CAMERA_PRESETS = ("side", "topdown", "overhead", "birdseye")
_SKELETON_DIRECTION_MODES = ("single", "4dir", "8dir", "custom")
_SKELETON_DIRECTIONS = ("S", "SE", "E", "NE", "N", "NW", "W", "SW")
_SKELETON_BODY_TYPES = ("chibi", "realistic")
_SKELETON_MOTION_PROFILES = ("steady", "dynamic")
_SKELETON_WEAPON_PROXY_MODES = ("auto", "show", "hide")
_SKELETON_REFERENCE_INPUT_MODES = ("single", "three_view", "aligned_grid")
_ANIMATION_MODELS = ("standard", "pro")
_SKELETON_WHITE_BODY_FILES = {
    "chibi": "bodies/chibi_mannequin.glb",
    "realistic": "bodies/realistic_mannequin.glb",
}
_SKELETON_WEAPON_FILES = {
    "greatsword": "weapons/greatsword.glb",
    "katana": "weapons/katana.glb",
    "wuxia_sword": "weapons/wuxia_sword.glb",
}
_SAFE_SKELETON_MOTION_REL_RE = re.compile(r"^(motions|motions_pixel)/([a-z0-9_]+)\.glb$")
_MAX_SKELETON_PREVIEW_BYTES = 10 * 1024 * 1024

_PADDING_ALIGNMENTS = (
    "top-left", "top", "top-right",
    "left", "center", "right",
    "bottom-left", "bottom", "bottom-right",
)


class _TrackExplicit(argparse.Action):
    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace, values: Any, option_string: str | None = None) -> None:
        setattr(namespace, self.dest, values)
        explicit: set[str] = getattr(namespace, "_explicit_args", None) or set()
        explicit.add(self.dest)
        setattr(namespace, "_explicit_args", explicit)


def _was_explicit(args: argparse.Namespace, name: str) -> bool:
    return name in (getattr(args, "_explicit_args", None) or set())


class _TrackExplicitBool(argparse.BooleanOptionalAction):
    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace, values: Any, option_string: str | None = None) -> None:
        super().__call__(parser, namespace, values, option_string)
        explicit: set[str] = getattr(namespace, "_explicit_args", None) or set()
        explicit.add(self.dest)
        setattr(namespace, "_explicit_args", explicit)


def _add_skeleton_config_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--motion",
        action=_TrackExplicit,
        default="",
        help="Motion preset ID from `anim skeleton-search` or `anim skeleton-catalog` (optional when --config supplies motion_id or custom_cells).",
    )
    parser.add_argument(
        "--direction",
        action=_TrackExplicit,
        choices=_SKELETON_DIRECTION_MODES,
        default="single",
        help="Direction layout mode (default: single, matching Meowa Web; choices: single|4dir|8dir|custom).",
    )
    parser.add_argument(
        "--camera-preset",
        action=_TrackExplicit,
        choices=_SKELETON_CAMERA_PRESETS,
        default="topdown",
        help="Camera angle preset: side (0 deg flat side-scroller), topdown (25 deg 3/4 RPG, default), overhead (55 deg), birdseye (80 deg).",
    )
    parser.add_argument(
        "--elevation-deg",
        action=_TrackExplicit,
        type=float,
        default=None,
        help="Optional camera elevation angle override in [0, 80] degrees (defaults to preset angle).",
    )
    parser.add_argument(
        "--single-direction",
        action=_TrackExplicit,
        choices=_SKELETON_DIRECTIONS,
        default=None,
        help="Facing direction for single mode (E=right, W=left, S=front, N=back; defaults to E for side, S for topdown/overhead/birdseye).",
    )
    parser.add_argument(
        "--mirror",
        action=_TrackExplicitBool,
        default=None,
        help="Mirror left/right panels for 4dir/8dir (default: true on 4dir/8dir; forced false on single/custom).",
    )
    parser.add_argument(
        "--body-type",
        action=_TrackExplicit,
        choices=_SKELETON_BODY_TYPES,
        default="chibi",
        help="3D mannequin body proportions: chibi (default) or realistic.",
    )
    parser.add_argument(
        "--motion-profile",
        action=_TrackExplicit,
        choices=_SKELETON_MOTION_PROFILES,
        default=None,
        help="Optional motion profile override: steady or dynamic.",
    )
    parser.add_argument(
        "--weapon-proxy-mode",
        action=_TrackExplicit,
        choices=_SKELETON_WEAPON_PROXY_MODES,
        default=None,
        help="Optional 3D weapon proxy visibility for sword motions: auto (default), show, or hide.",
    )
    parser.add_argument(
        "--config",
        default="",
        help="Optional JSON object or @file merged into skeleton_ref_config (custom_cells, custom_directions, pose_tweaks, motion_pose_tweaks, weapon_proxy_mode, reference_input_mode, reference_directions, or a saved preview config). Explicit CLI flags override matching keys.",
    )


def _skeleton_primary_motion_id(cfg: dict[str, Any]) -> str:
    mid = str(cfg.get("motion_id") or "").strip()
    if mid:
        return mid
    cells = cfg.get("custom_cells")
    if isinstance(cells, list):
        for cell in cells:
            if isinstance(cell, dict):
                cell_mid = str(cell.get("motion_id") or "").strip()
                if cell_mid:
                    return cell_mid
    return "custom"


def _parse_skeleton_reference_directions(raw: str) -> list[str]:
    tokens = [tok.strip().upper() for tok in str(raw or "").split(",")]
    if not tokens or any(not tok for tok in tokens):
        raise CliUsageError(
            "--reference-directions must be a comma-separated list of direction codes "
            f"({', '.join(_SKELETON_DIRECTIONS)})."
        )
    if len(tokens) > 8:
        raise CliUsageError("--reference-directions supports at most 8 entries.")
    seen: set[str] = set()
    cleaned: list[str] = []
    for code in tokens:
        if code not in _SKELETON_DIRECTIONS:
            raise CliUsageError(
                f"Invalid direction {code!r} in --reference-directions "
                f"(allowed: {', '.join(_SKELETON_DIRECTIONS)})."
            )
        if code in seen:
            raise CliUsageError(f"--reference-directions contains duplicate direction {code!r}.")
        seen.add(code)
        cleaned.append(code)
    return cleaned


def _build_skeleton_ref_config(args: argparse.Namespace) -> dict[str, Any]:
    cfg: dict[str, Any] = {}
    if getattr(args, "config", ""):
        extra_cfg = parse_json_arg(args.config, label="config")
        if extra_cfg is not None:
            if not isinstance(extra_cfg, dict):
                raise ValueError("--config must be a JSON object")
            cfg.update(extra_cfg)

    custom_cells = cfg.get("custom_cells")
    custom_dirs = cfg.get("custom_directions")
    has_nonempty_custom_cells = isinstance(custom_cells, list) and len(custom_cells) > 0
    has_nonempty_custom_dirs = isinstance(custom_dirs, list) and len(custom_dirs) > 0
    has_complete_custom_cells = (
        has_nonempty_custom_cells
        and all(isinstance(c, dict) and str(c.get("motion_id") or "").strip() for c in custom_cells)
    )
    if _was_explicit(args, "motion"):
        motion_val = str(args.motion or "").strip()
        if not motion_val:
            raise CliUsageError("--motion must not be empty.")
        cfg["motion_id"] = motion_val
    else:
        existing_motion = str(cfg.get("motion_id") or "").strip()
        if existing_motion:
            cfg["motion_id"] = existing_motion
        elif not has_complete_custom_cells:
            raise CliUsageError(
                "--motion is required unless --config supplies motion_id or custom_cells with per-cell motion_id."
            )

    if _was_explicit(args, "direction"):
        cfg["direction_mode"] = args.direction
    elif "direction_mode" not in cfg:
        cfg["direction_mode"] = "custom" if (has_nonempty_custom_cells or has_nonempty_custom_dirs) else args.direction
    if _was_explicit(args, "camera_preset") or "camera_preset" not in cfg:
        cfg["camera_preset"] = args.camera_preset
    if _was_explicit(args, "body_type") or "body_type" not in cfg:
        cfg["body_type"] = args.body_type
    if _was_explicit(args, "elevation_deg") and args.elevation_deg is not None:
        el = float(args.elevation_deg)
        if not (0.0 <= el <= 80.0):
            raise CliUsageError("--elevation-deg must be between 0 and 80.")
        cfg["elevation_deg"] = el
    if _was_explicit(args, "single_direction") and args.single_direction is not None:
        cfg["single_direction"] = args.single_direction
    if _was_explicit(args, "mirror") and args.mirror is not None:
        cfg["mirror"] = bool(args.mirror)
    if _was_explicit(args, "motion_profile") and args.motion_profile is not None:
        cfg["motion_profile"] = args.motion_profile
    if _was_explicit(args, "weapon_proxy_mode") and args.weapon_proxy_mode is not None:
        cfg["weapon_proxy_mode"] = args.weapon_proxy_mode
    return cfg


def _parse_remove_bg_batch_size(value: str) -> int:
    normalized = str(value).strip()
    if normalized == "1":
        return 2
    if normalized == "all":
        return 16
    try:
        return int(normalized)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"invalid choice: {value!r} (choose from 2, 4, 8, 16)"
        ) from exc


def _add_padding_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--padding", type=int, default=0, help="Uniform source canvas padding pixels (default: 0).")
    parser.add_argument("--padding-alignment", choices=_PADDING_ALIGNMENTS, default="center", help="Padding anchor alignment (default: center).")
    parser.add_argument("--padding-top", type=int, default=0, help="Top padding pixels.")
    parser.add_argument("--padding-bottom", type=int, default=0, help="Bottom padding pixels.")
    parser.add_argument("--padding-left", type=int, default=0, help="Left padding pixels.")
    parser.add_argument("--padding-right", type=int, default=0, help="Right padding pixels.")


def _build_source_padding(args: argparse.Namespace) -> dict[str, Any] | None:
    uniform = int(getattr(args, "padding", 0) or 0)
    sides = {
        "top": int(getattr(args, "padding_top", 0) or 0),
        "bottom": int(getattr(args, "padding_bottom", 0) or 0),
        "left": int(getattr(args, "padding_left", 0) or 0),
        "right": int(getattr(args, "padding_right", 0) or 0),
    }
    has_directional = any(v > 0 for v in sides.values())
    if uniform <= 0 and not has_directional:
        return None
    if uniform > 0 and has_directional:
        raise CliUsageError(
            "Cannot combine uniform --padding with directional --padding-top/bottom/left/right."
        )
    if uniform > 0:
        return {
            "enabled": True,
            "pixels": uniform,
            "alignment": args.padding_alignment,
        }
    return {
        "enabled": True,
        "alignment": args.padding_alignment,
        **sides,
    }


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("anim", help="Frame animation V2 (default), Omni-Reference, V1 classic, keyframes, and frame editing.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    # 1. v2
    v2 = sp.add_parser("v2", help="Generate Frame Animation V2 (first frame, first+last frame, or local region).")
    v2.add_argument("--first-frame", required=True, help="First-frame character/sprite image path or V2 asset_id.")
    v2.add_argument("--last-frame", default=None, help="Optional last-frame image path or asset_id (mutually exclusive with --local-region).")
    v2.add_argument("--prompt", required=True, help="Action motion description.")
    v2.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel", help="Style mode (default: pixel).")
    v2.add_argument("--resolution", choices=("480p", "720p", "1080p", "1080p_full"), default="480p", help="Resolution tier (default: 480p).")
    v2.add_argument("--alpha-mode", action=_TrackExplicit, choices=("sharp", "soft"), default="sharp", help="Alpha edge mode (pixel default: sharp; hd default: soft).")
    v2.add_argument("--frames", action=_TrackExplicit, type=int, choices=(8, 16, 24, 32), default=16, help="Output frames (default: 16; with --last-frame default: 24).")
    v2.add_argument("--duration", action=_TrackExplicit, type=int, choices=(1, 2, 3, 4), default=None, help="Optional explicit duration in seconds (1..4; overrides --frames).")
    v2.add_argument("--quality", action=_TrackExplicit, choices=("standard", "medium"), default="medium", help="Animation quality (pixel default: medium; hd default: standard).")
    v2.add_argument("--animation-mode", choices=("loop", "non_loop"), default="loop", help="Loop mode (default: loop).")
    v2.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="none", help="Background removal: none, standard, or advanced (unified for pixel and hd; default: none).")
    v2.add_argument("--remove-bg-batch-size", type=_parse_remove_bg_batch_size, choices=(2, 4, 8, 16), default=16, help="Removal batch size when --remove-bg standard (2|4|8|16, default: 16; ignored when --remove-bg advanced).")
    v2.add_argument("--bg-color", action=_TrackExplicit, default="#00b140", help="Solid backdrop hex color (default: green screen #00b140 for easy chroma-key cutout; set any #RRGGBB for another background; auto-switches to #c6c6c6 when omitted with --remove-bg standard|advanced).")
    v2.add_argument("--high-frame-rate", action=argparse.BooleanOptionalAction, default=None, help="Enable high frame rate (default: false; local-region default: true).")
    v2.add_argument("--auto-scale-to-input", action=argparse.BooleanOptionalAction, default=False, help="HD only: scale final animation back to input dimensions (default: false).")
    v2.add_argument("--audio-enabled", action=argparse.BooleanOptionalAction, default=False, help="Generate synchronized WAV audio (default: false).")
    v2.add_argument("--audio-description", default="", help="Optional brief description of main sound effect.")
    v2.add_argument("--optimize-prompt", action=argparse.BooleanOptionalAction, default=None, help="Polish prompt via /v2/generate/polish-prompt before submitting (default: true; disabled automatically with --idempotency-key; pass --no-optimize-prompt to submit verbatim).")
    v2.add_argument("--language", default="zh", help="Prompt optimization output language (zh|en|zh-TW|vi|ja; default: zh).")
    v2.add_argument("--local-region", default="", help="Optional local_region JSON {x,y,width,height} or @file.")
    v2.add_argument("--dry-run", action=argparse.BooleanOptionalAction, default=False, help="Dry-run without charging or enqueuing (default: false).")
    v2.add_argument("--job-name", default="", help="Optional display label.")
    _add_padding_args(v2)
    add_common_execution_args(v2)
    v2.set_defaults(handler=_handle_v2)

    # 2. v2-prompt
    v2p = sp.add_parser("v2-prompt", help="Polish a Frame Animation V2 action prompt.")
    v2p.add_argument("--first-frame", required=True, help="First-frame image path or asset_id.")
    v2p.add_argument("--last-frame", default=None, help="Optional last-frame image path or asset_id.")
    v2p.add_argument("--prompt", required=True, help="Initial action prompt.")
    v2p.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel")
    v2p.add_argument("--resolution", choices=("480p", "720p", "1080p", "1080p_full"), default="480p")
    v2p.add_argument("--alpha-mode", action=_TrackExplicit, choices=("sharp", "soft"), default="sharp")
    v2p.add_argument("--frames", action=_TrackExplicit, type=int, choices=(8, 16, 24, 32), default=16)
    v2p.add_argument("--duration", action=_TrackExplicit, type=int, choices=(1, 2, 3, 4), default=None)
    v2p.add_argument("--quality", action=_TrackExplicit, choices=("standard", "medium"), default="medium")
    v2p.add_argument("--animation-mode", choices=("loop", "non_loop"), default="loop")
    v2p.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="none")
    v2p.add_argument("--remove-bg-batch-size", type=_parse_remove_bg_batch_size, choices=(2, 4, 8, 16), default=16)
    v2p.add_argument("--bg-color", action=_TrackExplicit, default="#00b140")
    v2p.add_argument("--high-frame-rate", action=argparse.BooleanOptionalAction, default=None)
    v2p.add_argument("--audio-enabled", action=argparse.BooleanOptionalAction, default=False)
    v2p.add_argument("--audio-description", default="")
    v2p.add_argument("--local-region", default="")
    v2p.add_argument("--language", default="zh", help="Output language ISO code (default: zh).")
    _add_padding_args(v2p)
    add_common_execution_args(v2p, with_job_controls=False)
    v2p.set_defaults(handler=_handle_v2_prompt)

    # 3. omni-ref
    om = sp.add_parser("omni-ref", help="Frame Animation V2 Omni-Reference (0..1 video + 0..3 images with @ references).")
    om.add_argument("--ref-video", action="append", default=[], help="Reference video/GIF/WebP path or asset_id (0..1).")
    om.add_argument("--ref-image", action="append", default=[], help="Reference image path or asset_id (0..3, repeatable).")
    om.add_argument("--prompt", required=True, help="Edit intent / motion instruction.")
    om.add_argument("--video-description", default="", help="Optional reference video description.")
    om.add_argument("--duration", action=_TrackExplicit, type=int, choices=(2, 3, 4), default=2, help="Output duration seconds 2|3|4 (omitted with video matches source duration).")
    om.add_argument("--bg-color", action=_TrackExplicit, default="#00b140", help="Background hex color (default: #00b140; removal default: #c6c6c6).")
    om.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel", help="Style mode (default: pixel).")
    om.add_argument("--resolution", choices=("480p", "720p", "1080p", "1080p_full"), default="480p", help="Resolution tier (default: 480p).")
    om.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="none", help="Background removal: none, standard, or advanced (default: none).")
    om.add_argument("--remove-bg-batch-size", type=_parse_remove_bg_batch_size, choices=(2, 4, 8, 16), default=16, help="Removal batch size when --remove-bg standard (2|4|8|16, default: 16; ignored when --remove-bg advanced).")
    om.add_argument("--alpha-mode", action=_TrackExplicit, choices=("sharp", "soft"), default="sharp", help="Alpha mode (pixel default: sharp; hd default: soft).")
    om.add_argument("--high-frame-rate", action=argparse.BooleanOptionalAction, default=False, help="Enable high frame rate (default: false).")
    om.add_argument("--auto-scale-to-input", action=argparse.BooleanOptionalAction, default=False, help="HD only: scale back to input size (default: false).")
    om.add_argument("--output-size-reference", choices=("auto", "custom", "video:1", "image:1", "image:2", "image:3"), default="auto", help="Output size reference (default: auto).")
    om.add_argument("--width", type=int, default=None, help="Custom output width (when --output-size-reference custom).")
    om.add_argument("--height", type=int, default=None, help="Custom output height (when --output-size-reference custom).")
    om.add_argument("--dry-run", action=argparse.BooleanOptionalAction, default=False, help="Dry-run without charging.")
    _add_padding_args(om)
    add_common_execution_args(om)
    om.set_defaults(handler=_handle_omni_ref)

    # 4. omni-ref-prompt
    omp = sp.add_parser("omni-ref-prompt", help="Prepare/polish editable prompt for Omni-Reference animation.")
    omp.add_argument("--ref-video", action="append", default=[], help="Reference video/GIF/WebP (0..1).")
    omp.add_argument("--ref-image", action="append", default=[], help="Reference image (0..3, repeatable).")
    omp.add_argument("--prompt", required=True, help="Edit intent.")
    omp.add_argument("--video-description", default="")
    omp.add_argument("--duration", action=_TrackExplicit, type=int, choices=(2, 3, 4), default=2)
    omp.add_argument("--bg-color", action=_TrackExplicit, default="#00b140")
    omp.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel")
    omp.add_argument("--resolution", choices=("480p", "720p", "1080p", "1080p_full"), default="480p")
    omp.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="none")
    omp.add_argument("--remove-bg-batch-size", type=_parse_remove_bg_batch_size, choices=(2, 4, 8, 16), default=16)
    omp.add_argument("--alpha-mode", action=_TrackExplicit, choices=("sharp", "soft"), default="sharp")
    omp.add_argument("--output-size-reference", choices=("auto", "custom", "video:1", "image:1", "image:2", "image:3"), default="auto")
    omp.add_argument("--width", type=int, default=None)
    omp.add_argument("--height", type=int, default=None)
    omp.add_argument("--language", default="zh", help="Output language ISO code (zh|en; default: zh).")
    _add_padding_args(omp)
    add_common_execution_args(omp, with_job_controls=False)
    omp.set_defaults(handler=_handle_omni_ref_prompt)

    # 5. skeleton-catalog, skeleton-search, skeleton-motion, skeleton-download, skeleton-preview
    sc = sp.add_parser("skeleton-catalog", help="List 3D skeleton motion presets, camera presets, layouts, white bodies, and pose-tweak specs.")
    add_common_execution_args(sc, with_job_controls=False)
    sc.set_defaults(handler=_handle_skeleton_catalog)

    ss = sp.add_parser("skeleton-search", help="Search the full 3D skeleton motion library by keyword, category, or prop type.")
    ss.add_argument("--q", default="", help="Optional search query (Chinese or English, e.g. '挥剑', 'walk', 'jump').")
    ss.add_argument("--category", default="all", help="Optional category filter: all|idle|locomotion|mobility|combat|damage|dance|fitness|emote (default: all).")
    ss.add_argument("--prop-type", default="all", help="Optional prop/weapon filter: all|unarmed|sword|gun|bow|other (default: all).")
    ss.add_argument("--page", type=int, default=1, help="Page number (default: 1).")
    ss.add_argument("--page-size", type=int, default=24, help="Items per page 1..100 (default: 24).")
    ss.add_argument("--locale", default="zh", help="Result locale (default: zh).")
    add_common_execution_args(ss, with_job_controls=False)
    ss.set_defaults(handler=_handle_skeleton_search)

    sm = sp.add_parser("skeleton-motion", help="Fetch full metadata for one visible 3D skeleton motion by ID.")
    sm.add_argument("motion_id", help="Motion preset ID from `anim skeleton-search` or `anim skeleton-catalog`.")
    add_common_execution_args(sm, with_job_controls=False)
    sm.set_defaults(handler=_handle_skeleton_motion)

    sd = sp.add_parser("skeleton-download", help="Download public white-mannequin, weapon preview, or motion GLB files on demand (colored backend assets excluded).")
    sd.add_argument("--body", action="append", choices=("chibi", "realistic", "all"), default=[], help="White mannequin body GLB to download (repeatable: chibi|realistic|all).")
    sd.add_argument("--motion", action="append", default=[], help="Motion clip ID to download as GLB (repeatable).")
    sd.add_argument("--weapon", action="append", choices=tuple(_SKELETON_WEAPON_FILES.keys()), default=[], help="Weapon preview GLB to download (repeatable).")
    sd.add_argument("--output-dir", default="./outputs/skeleton-assets", help="Destination directory for downloaded GLB files (default: ./outputs/skeleton-assets).")
    add_common_execution_args(sd, with_job_controls=False)
    sd.set_defaults(handler=_handle_skeleton_download)

    skp = sp.add_parser("skeleton-preview", help="Render a zero-credit white-mannequin preview (PNG contact sheet or looping WebP) before paying for generation.")
    _add_skeleton_config_args(skp)
    skp.add_argument("--format", choices=("png", "webp"), default="png", help="Preview format: png contact sheet (default) or looping webp.")
    skp.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel", help="Style mode affecting motion profile default (default: pixel).")
    skp.add_argument("--save-config", default="", help="Optional path to write the confirmed skeleton_ref_config JSON for `anim skeleton --config @PATH`.")
    skp.add_argument("--output-dir", default="./outputs/skeleton-preview", help="Directory to save the preview file (default: ./outputs/skeleton-preview).")
    add_common_execution_args(skp, with_job_controls=False)
    skp.set_defaults(handler=_handle_skeleton_preview)

    # 6. skeleton
    sk = sp.add_parser("skeleton", help="Generate single- or multi-direction Frame Animation V2 driven by a 3D skeleton motion preset.")
    sk.add_argument(
        "--image",
        action="append",
        required=True,
        help="Character reference image path or V2 asset_id (repeatable, 1..8: 1 for single, 3 for three_view S/E/N, or K aligned directional images for aligned_grid).",
    )
    _add_skeleton_config_args(sk)
    sk.add_argument(
        "--reference-input-mode",
        action=_TrackExplicit,
        choices=_SKELETON_REFERENCE_INPUT_MODES,
        default=None,
        help="Reference image input mode: single (1 image), three_view (3 turnaround images: S, E, N), or aligned_grid (K aligned directional images matching active grid directions). Defaults to single for 1 image or aligned_grid for multiple.",
    )
    sk.add_argument(
        "--reference-directions",
        action=_TrackExplicit,
        default="",
        help="Optional comma-separated direction codes matching --image order (e.g. S,E,N for three_view or S,E,N for mirrored 4dir aligned_grid).",
    )
    sk.add_argument("--prompt", default="", help="Optional extra style/action or held-weapon instruction.")
    sk.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel", help="Style mode (default: pixel).")
    sk.add_argument(
        "--animation-model",
        action=_TrackExplicit,
        choices=_ANIMATION_MODELS,
        default="standard",
        help="Animation model tier: standard (default) or pro (pro maps 1080p_full to 1080p; verify live --quote).",
    )
    sk.add_argument(
        "--resolution",
        choices=("480p", "720p", "1080p", "1080p_full"),
        default="1080p",
        help="Resolution tier (default: 1080p; 1-2 cells allow 480p+, 3-4 cells require 720p+, 5-9 cells require 1080p+; pro maps 1080p_full to 1080p).",
    )
    sk.add_argument("--duration", type=int, choices=(2, 3, 4), default=2, help="Output duration seconds 2|3|4 (default: 2).")
    sk.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="none", help="Background removal: none, standard, or advanced (default: none).")
    sk.add_argument("--remove-bg-batch-size", type=_parse_remove_bg_batch_size, choices=(2, 4, 8, 16), default=16, help="Removal batch size when --remove-bg standard (2|4|8|16, default: 16; ignored when --remove-bg advanced).")
    sk.add_argument("--bg-color", action=_TrackExplicit, default="#00b140", help="Background hex color (default: #00b140; removal default: #c6c6c6).")
    sk.add_argument("--alpha-mode", action=_TrackExplicit, choices=("sharp", "soft"), default="sharp", help="Alpha mode (pixel default: sharp; hd default: soft).")
    sk.add_argument("--high-frame-rate", action=argparse.BooleanOptionalAction, default=False, help="Enable high frame rate (default: false).")
    sk.add_argument("--auto-scale-to-input", action=argparse.BooleanOptionalAction, default=False, help="HD only: scale back to input size (default: false).")
    sk.add_argument("--dry-run", action=argparse.BooleanOptionalAction, default=False, help="Dry-run without charging.")
    add_common_execution_args(sk)
    sk.set_defaults(handler=_handle_skeleton)

    # 7. v1
    v1 = sp.add_parser("v1", help="Generate classic Frame Animation V1 from a single still sprite.")
    v1.add_argument("--source", required=True, help="Source sprite path or asset_id.")
    v1.add_argument("--prompt", default="", help="Motion description.")
    v1.add_argument("--engine", choices=("pixel-engine-v1.1", "frame-engine-v1.1"), default="pixel-engine-v1.1", help="Animation V1 engine (default: pixel-engine-v1.1).")
    v1.add_argument("--style-mode", choices=("pixel", "hd"), default=None, help="Optional explicit style mode.")
    v1.add_argument("--intelligence", choices=("standard", "advanced"), default="standard", help="Intelligence tier (default: standard).")
    v1.add_argument("--optimize-prompt", action=argparse.BooleanOptionalAction, default=True, help="Optimize motion prompt (default: true).")
    v1.add_argument("--negative-prompt", default=None, help="Optional negative prompt.")
    v1.add_argument("--frames", type=int, choices=tuple(range(3, 17)), default=8, help="Output frame count (default: 8).")
    v1.add_argument("--seed", type=int, default=None, help="Optional deterministic seed.")
    v1.add_argument("--output-format", choices=("spritesheet", "webp", "gif"), default="spritesheet", help="Primary output format (default: spritesheet).")
    v1.add_argument("--animation-type", default="other", help="Animation category (default: other).")
    v1.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="advanced", help="Background removal (default: advanced).")
    _add_padding_args(v1)
    add_common_execution_args(v1)
    v1.set_defaults(handler=_handle_v1)

    # 8. v1-prompt
    v1p = sp.add_parser("v1-prompt", help="Polish a classic Frame Animation V1 motion prompt.")
    v1p.add_argument("--source", required=True, help="Source sprite path or asset_id.")
    v1p.add_argument("--prompt", default="", help="Initial prompt.")
    v1p.add_argument("--engine", choices=("pixel-engine-v1.1", "frame-engine-v1.1"), default="pixel-engine-v1.1")
    v1p.add_argument("--style-mode", choices=("pixel", "hd"), default=None)
    v1p.add_argument("--intelligence", choices=("standard", "advanced"), default="standard")
    _add_padding_args(v1p)
    add_common_execution_args(v1p, with_job_controls=False)
    v1p.set_defaults(handler=_handle_v1_prompt)

    # 9. keyframes
    kf = sp.add_parser("keyframes", help="Generate V1 controlled animation from multiple explicit keyframes.")
    kf.add_argument("--keyframe", action="append", default=[], help="Keyframe spec FRAME_INDEX=PATH_OR_ID[:STRENGTH] (repeatable).")
    kf.add_argument("--keyframes-json", default="", help="Alternative JSON array or @file of [{frame_index, asset_id|path, strength?}].")
    kf.add_argument("--prompt", default="", help="Transition description.")
    kf.add_argument("--engine", choices=("", "pixel-engine-v1.1", "frame-engine-v1.1"), default="", help="Optional V1 engine override.")
    kf.add_argument("--style-mode", choices=("pixel", "hd"), default=None)
    kf.add_argument("--optimize-prompt", action=argparse.BooleanOptionalAction, default=True)
    kf.add_argument("--frames", type=int, choices=(6, 8, 10, 12, 16, 20), default=8, help="Total frames (default: 8).")
    kf.add_argument("--negative-prompt", default="blurry, distorted")
    kf.add_argument("--seed", type=int, default=None)
    kf.add_argument("--output-format", choices=("spritesheet", "webp", "gif"), default="spritesheet")
    kf.add_argument("--animation-type", default="other")
    kf.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="advanced")
    _add_padding_args(kf)
    add_common_execution_args(kf)
    kf.set_defaults(handler=_handle_keyframes)

    # 10. v1-remove-bg
    v1rb = sp.add_parser("v1-remove-bg", help="Run post-hoc background removal on a finished V1 animation job.")
    v1rb.add_argument("job_id", help="Completed V1 animation job ID.")
    v1rb.add_argument("--remove-bg", choices=("standard", "advanced"), default="advanced", help="Removal method (default: advanced).")
    add_common_execution_args(v1rb)
    v1rb.set_defaults(handler=_handle_v1_remove_bg)

    # 11. frame-edit
    fe = sp.add_parser("frame-edit", help="Reskin an existing GIF/WebP animation frame-by-frame while preserving timing.")
    fe.add_argument("--source", required=True, help="Animated GIF/WebP path or asset_id.")
    fe.add_argument("--ref", action="append", default=[], help="Optional style/appearance reference images (repeatable).")
    fe.add_argument("--prompt", default="", help="Appearance edit instructions.")
    fe.add_argument("--style-mode", choices=("pixel", "hd"), default="pixel", help="Style mode (default: pixel).")
    fe.add_argument("--remove-bg", choices=("none", "standard", "advanced"), default="advanced", help="Background removal (default: advanced).")
    fe.add_argument("--dry-run", action=argparse.BooleanOptionalAction, default=False, help="Dry-run without charging.")
    fe.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(fe)
    fe.set_defaults(handler=_handle_frame_edit)

    # 12. equipment-split
    eq = sp.add_parser("equipment-split", help="Split worn equipment out of a 1-32 frame animation into aligned transparent strips.")
    eq.add_argument("--source", required=True, help="Animated GIF/WebP, sprite sheet (with --grid), or V2 asset_id.")
    eq.add_argument("--mode", choices=("manual", "auto"), default="manual", help="manual: you describe every item. auto: a cloud agent plans, repairs and handles front/back items (needs --body).")
    eq.add_argument("--layers", default=None, help="Manual mode: bottom-to-top JSON item specs or @file (1-31 items).")
    eq.add_argument("--prompt", default="", help="Auto mode: what to split.")
    eq.add_argument("--max-items", type=int, default=7, help="Auto mode: maximum items (default: 7).")
    eq.add_argument("--body", default=None, help="Same action on a bare body, same frames and size. Improves occluded parts.")
    eq.add_argument("--style-mode", choices=("hd", "pixel"), default="hd", help="Use pixel to restore the source grid (default: hd).")
    eq.add_argument("--resolution", choices=("1K", "2K"), default=None, help="Default: 2K.")
    eq.add_argument("--grid", default=None, metavar="ROWSxCOLS", help="Sprite sheet layout of --source, e.g. 1x11.")
    eq.add_argument("--body-grid", default=None, metavar="ROWSxCOLS", help="Sprite sheet layout of --body.")
    eq.add_argument("--fps", type=float, default=None, help="Playback speed of a sprite sheet (default: 10).")
    add_common_execution_args(eq)
    eq.set_defaults(handler=_handle_equipment_split)


def _v2_body(client: MeowaClient, args: argparse.Namespace, *, include_job_fields: bool) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    local_region = parse_json_arg(args.local_region, label="local_region")
    first_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.first_frame, kind="image", project_id=project_id)
    last_id = None if (quote_only or not args.last_frame) else client.ensure_asset_id(args.last_frame, kind="image", project_id=project_id)

    alpha_mode = args.alpha_mode if _was_explicit(args, "alpha_mode") else ("soft" if args.style_mode == "hd" else "sharp")
    quality = args.quality if _was_explicit(args, "quality") else ("standard" if args.style_mode == "hd" else "medium")
    bg_color = args.bg_color if _was_explicit(args, "bg_color") else ("#c6c6c6" if args.remove_bg != "none" else "#00b140")
    high_frame_rate = (
        bool(args.high_frame_rate)
        if args.high_frame_rate is not None
        else (local_region is not None)
    )
    if _was_explicit(args, "duration") and args.duration is not None:
        duration_seconds = int(args.duration)
    elif _was_explicit(args, "frames"):
        duration_seconds = max(1, int(args.frames) // 8)
    elif local_region is not None:
        duration_seconds = 3
    elif args.last_frame:
        duration_seconds = 3
    else:
        duration_seconds = max(1, int(args.frames) // 8)

    body: dict[str, Any] = {
        **(build_common_job_fields(args) if include_job_fields else ({} if not project_id else {"project_id": project_id})),
        "first_frame_asset_id": first_id,
        "prompt": args.prompt,
        "audio_enabled": args.audio_enabled,
        "audio_description": args.audio_description,
        "style_mode": args.style_mode,
        "resolution": args.resolution,
        "alpha_mode": alpha_mode,
        "duration_seconds": duration_seconds,
        "quality": quality,
        "animation_mode": args.animation_mode,
        "remove_bg_method": args.remove_bg,
        "background_color": bg_color,
        "high_frame_rate": high_frame_rate,
    }
    if args.remove_bg == "standard":
        body["remove_bg_batch_size"] = args.remove_bg_batch_size
    if last_id:
        body["last_frame_asset_id"] = last_id
    padding = _build_source_padding(args)
    if padding is not None:
        body["source_padding"] = padding
    if local_region is not None:
        body["local_region"] = local_region
    return body


def _handle_v2(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    idem = str(getattr(args, "idempotency_key", None) or "").strip()
    if idem and args.optimize_prompt is True and not quote_only and not args.dry_run:
        raise CliUsageError(
            "--optimize-prompt cannot be combined with --idempotency-key because prompt polishing "
            "is non-deterministic across retries. Run `meowa.py anim v2-prompt` first, then submit "
            "the polished prompt verbatim with --idempotency-key and --no-optimize-prompt."
        )
    should_optimize = (
        bool(args.optimize_prompt)
        if args.optimize_prompt is not None
        else (not bool(idem))
    )

    body = _v2_body(client, args, include_job_fields=True)
    if should_optimize and not quote_only and not args.dry_run:
        polish_keys = (
            "first_frame_asset_id",
            "last_frame_asset_id",
            "prompt",
            "audio_enabled",
            "audio_description",
            "style_mode",
            "resolution",
            "alpha_mode",
            "duration_seconds",
            "quality",
            "animation_mode",
            "remove_bg_method",
            "remove_bg_batch_size",
            "background_color",
            "source_padding",
            "local_region",
            "high_frame_rate",
            "project_id",
        )
        polish_body = {k: body[k] for k in polish_keys if k in body}
        polish_body["language"] = normalize_language(getattr(args, "language", "zh"), default="zh")
        _, polished = client.request_json(
            "POST",
            "/api/v2/animations/v2/generate/polish-prompt",
            json_body=polish_body,
            auth_required=True,
        )
        polished_prompt = str(polished.get("prompt") or "").strip()
        if polished_prompt:
            body["prompt"] = polished_prompt
        if args.audio_enabled and not str(args.audio_description or "").strip():
            polished_audio = str(polished.get("audio_description") or "").strip()
            if polished_audio:
                body["audio_description"] = polished_audio
    body["auto_scale_to_input"] = args.auto_scale_to_input
    body["dry_run"] = args.dry_run
    if args.job_name:
        body["job_name"] = args.job_name

    quote_params: dict[str, Any] | None = None
    if quote_only:
        quote_params = dict(body)
        media_info = client.inspect_media_for_quote(args.first_frame)
        w, h = media_info.get("width"), media_info.get("height")
        if isinstance(w, int) and isinstance(h, int) and 1 <= w <= 4096 and 1 <= h <= 4096:
            quote_params["width"] = w
            quote_params["height"] = h

    return client.submit_and_run(
        "/api/v2/animations/v2/generate",
        body,
        args=args,
        operation="animations/v2/generate",
        quote_params=quote_params,
        slug_seed="anim-v2",
        is_paid_submission=not args.dry_run,
    )


def _handle_v2_prompt(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    body = _v2_body(client, args, include_job_fields=False)
    body["language"] = normalize_language(args.language, default="zh")
    _, payload = client.request_json(
        "POST",
        "/api/v2/animations/v2/generate/polish-prompt",
        json_body=body,
        auth_required=True,
    )
    return payload


def _omni_body(client: MeowaClient, args: argparse.Namespace, *, include_job_fields: bool) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    vid_ids = [] if quote_only else client.ensure_asset_ids(args.ref_video, project_id=project_id)
    img_ids = [] if quote_only else client.ensure_asset_ids(args.ref_image, kind="image", project_id=project_id)
    alpha_mode = args.alpha_mode if _was_explicit(args, "alpha_mode") else ("soft" if args.style_mode == "hd" else "sharp")
    bg_color = args.bg_color if _was_explicit(args, "bg_color") else ("#c6c6c6" if args.remove_bg != "none" else "#00b140")
    duration = args.duration if (_was_explicit(args, "duration") or not args.ref_video) else None

    body: dict[str, Any] = {
        **(build_common_job_fields(args) if include_job_fields else ({} if not project_id else {"project_id": project_id})),
        "reference_video_asset_ids": vid_ids,
        "reference_image_asset_ids": img_ids,
        "prompt": args.prompt,
        "video_description": args.video_description,
        "background_color": bg_color,
        "style_mode": args.style_mode,
        "resolution": args.resolution,
        "remove_bg_method": args.remove_bg,
        "alpha_mode": alpha_mode,
        "output_size_reference": args.output_size_reference,
    }
    if args.remove_bg == "standard":
        body["remove_bg_batch_size"] = args.remove_bg_batch_size
    if duration is not None:
        body["duration_seconds"] = duration
    if args.width is not None:
        body["width"] = args.width
    if args.height is not None:
        body["height"] = args.height
    padding = _build_source_padding(args)
    if padding is not None:
        body["source_padding"] = padding
    return body


def _handle_omni_ref(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    body = _omni_body(client, args, include_job_fields=True)
    body["high_frame_rate"] = args.high_frame_rate
    body["auto_scale_to_input"] = args.auto_scale_to_input
    body["dry_run"] = args.dry_run

    quote_params: dict[str, Any] | None = None
    fallback_note = ""
    if quote_only:
        quote_params = {
            **body,
            "reference_image_count": len(args.ref_image),
        }
        if args.ref_video:
            first_vid = str(args.ref_video[0]).strip()
            if is_asset_id(first_vid):
                quote_params["reference_video_asset_ids"] = [first_vid]
                quote_params.pop("reference_video_count", None)
                media_info = client.inspect_media_for_quote(first_vid)
                probed_dur = media_info.get("duration_seconds")
                if isinstance(probed_dur, (int, float)) and not isinstance(probed_dur, bool) and probed_dur > 0:
                    quote_params["reference_video_duration_seconds"] = float(probed_dur)
                elif not _was_explicit(args, "duration") and (not client.try_ensure_auth() or client.is_task_token):
                    fallback_note = (
                        "Quote could not inspect remote reference video duration; "
                        "server falls back to 2s default. Pass --duration or configure a user API key for exact cost."
                    )
            else:
                quote_params["reference_video_count"] = len(args.ref_video)
                quote_params.pop("reference_video_asset_ids", None)
                media_info = client.inspect_media_for_quote(first_vid)
                probed_dur = media_info.get("duration_seconds")
                if isinstance(probed_dur, (int, float)) and probed_dur > 0:
                    quote_params["reference_video_duration_seconds"] = float(probed_dur)
                elif not _was_explicit(args, "duration"):
                    fallback_note = (
                        "Local reference video duration could not be probed; quote uses 2s fallback. "
                        "Pass --duration or install ffprobe/Pillow for exact cost."
                    )
        else:
            quote_params["reference_video_count"] = 0

    result = client.submit_and_run(
        "/api/v2/animations/v2/omni-reference",
        body,
        args=args,
        operation="animations/v2/omni-reference",
        quote_params=quote_params,
        slug_seed="anim-omni",
        is_paid_submission=not args.dry_run,
    )
    if quote_only and fallback_note and isinstance(result, dict):
        result = {**result, "estimate_basis": "default_fallback", "estimate_warning": fallback_note}
    return result


def _handle_omni_ref_prompt(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    body = _omni_body(client, args, include_job_fields=False)
    body["language"] = normalize_language(args.language, default="zh")
    _, payload = client.request_json(
        "POST",
        "/api/v2/animations/v2/omni-reference/polish-prompt",
        json_body=body,
        auth_required=True,
    )
    return payload


def _handle_skeleton_catalog(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    _, payload = client.request_json(
        "GET",
        "/api/v2/animations/v2/skeleton/catalog",
        auth_required=False,
    )
    return payload


def _handle_skeleton_search(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    params: dict[str, Any] = {
        "page": max(1, min(500, int(args.page))),
        "page_size": max(1, min(100, int(args.page_size))),
        "category": str(args.category or "all").strip() or "all",
        "prop_type": str(args.prop_type or "all").strip() or "all",
        "locale": str(args.locale or "zh").strip() or "zh",
    }
    if str(args.q or "").strip():
        params["q"] = str(args.q).strip()
    _, payload = client.request_json(
        "GET",
        "/api/v2/animations/v2/skeleton/motions",
        params=params,
        auth_required=False,
    )
    return payload


def _handle_skeleton_motion(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    mid = str(args.motion_id or "").strip()
    if not mid:
        raise CliUsageError("motion_id must not be empty.")
    _, payload = client.request_json(
        "GET",
        f"/api/v2/animations/v2/skeleton/motions/{quote(mid, safe='')}",
        auth_required=False,
    )
    return payload


def _validate_safe_skeleton_asset_rel(rel_path: str) -> str:
    clean = str(rel_path or "").strip().lstrip("/")
    if not clean or "\\" in clean or ".." in clean or "colored" in clean.lower():
        raise ValueError(f"Refusing disallowed skeleton asset path: {rel_path!r}")
    if clean in _SKELETON_WHITE_BODY_FILES.values() or clean in _SKELETON_WEAPON_FILES.values():
        return clean
    if _SAFE_SKELETON_MOTION_REL_RE.fullmatch(clean):
        return clean
    raise ValueError(f"Refusing unwhitelisted skeleton asset path: {rel_path!r}")


def _public_skeleton_headers(client: MeowaClient, target_url: str) -> dict[str, str]:
    """Attach optional API key headers only when allowed for the target origin (never X-Dev-Key/mjob_ to domestic proxy)."""
    token = client.try_ensure_auth()
    headers = base_headers(token)
    origin = parse_origin(target_url)
    if origin is not None:
        try:
            assert_headers_allowed_for_origin(headers, origin)
        except ValueError:
            return base_headers("")
    return headers


def _handle_skeleton_download(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    bodies_raw = list(getattr(args, "body", None) or [])
    motions_raw = [str(m).strip() for m in (getattr(args, "motion", None) or []) if str(m).strip()]
    weapons_raw = list(getattr(args, "weapon", None) or [])
    if not bodies_raw and not motions_raw and not weapons_raw:
        raise CliUsageError("Specify at least one of --body, --motion, or --weapon.")

    targets: list[tuple[str, str, str]] = []
    seen_rels: set[str] = set()
    expanded_bodies: list[str] = []
    for b in bodies_raw:
        if b == "all":
            expanded_bodies.extend(_SKELETON_BODY_TYPES)
        else:
            expanded_bodies.append(b)
    for b in expanded_bodies:
        rel = _validate_safe_skeleton_asset_rel(_SKELETON_WHITE_BODY_FILES[b])
        if rel not in seen_rels:
            seen_rels.add(rel)
            targets.append(("body", b, rel))

    for w in weapons_raw:
        rel = _validate_safe_skeleton_asset_rel(_SKELETON_WEAPON_FILES[w])
        if rel not in seen_rels:
            seen_rels.add(rel)
            targets.append(("weapon", w, rel))

    for mid in motions_raw:
        _, meta = client.request_json(
            "GET",
            f"/api/v2/animations/v2/skeleton/motions/{quote(mid, safe='')}",
            auth_required=False,
        )
        rel = _validate_safe_skeleton_asset_rel(str((meta or {}).get("file") or ""))
        if rel not in seen_rels:
            seen_rels.add(rel)
            targets.append(("motion", mid, rel))

    out_root = Path(args.output_dir).expanduser()
    out_root.mkdir(parents=True, exist_ok=True)
    downloaded: list[dict[str, Any]] = []

    for kind, item_id, rel in targets:
        dest = out_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = f"{client.api_base}/api/v2/animations/v2/skeleton/assets/{rel}"
        headers = _public_skeleton_headers(client, url)
        fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.stem}.", suffix=f".{uuid.uuid4().hex[:6]}.glb.tmp", dir=dest.parent)
        os.close(fd)
        tmp_dest = Path(tmp_name)
        try:
            download_file(
                url,
                tmp_dest,
                timeout=float(client.timeout),
                headers=headers,
                auth_origin=client.api_origin,
                allowed_content_types=frozenset({"model/gltf-binary"}),
                max_attempts=2,
            )
            with tmp_dest.open("rb") as fh:
                head = fh.read(4)
            if head != b"glTF":
                raise RuntimeError(f"Downloaded skeleton asset is not a valid binary GLB: {rel}")
            os.replace(tmp_dest, dest)
        finally:
            if tmp_dest.exists():
                try:
                    tmp_dest.unlink()
                except OSError:
                    pass
        downloaded.append(
            {
                "kind": kind,
                "id": item_id,
                "asset_path": rel,
                "path": str(dest.resolve()),
                "bytes": dest.stat().st_size,
            }
        )

    return {
        "output_dir": str(out_root.resolve()),
        "downloaded": downloaded,
    }


def _safe_slug_part(raw: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", str(raw or "").strip()).strip("_")
    return cleaned[:48] or fallback


def _handle_skeleton_preview(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    skeleton_ref_config = _build_skeleton_ref_config(args)
    fmt = str(args.format or "png").strip().lower()
    expected_ct = "image/webp" if fmt == "webp" else "image/png"
    url = f"{client.api_base}/api/v2/animations/v2/skeleton/preview"
    if parse_origin(url) is None:
        raise ValueError(f"Invalid API base URL for preview: {client.api_base}")

    headers = {**_public_skeleton_headers(client, url), "Content-Type": "application/json"}
    req_body = {
        "skeleton_ref_config": skeleton_ref_config,
        "format": fmt,
        "style_mode": args.style_mode,
    }
    resp = requests.post(
        url,
        json=req_body,
        headers=headers,
        timeout=max(30.0, float(client.timeout)),
        stream=True,
        allow_redirects=False,
    )
    try:
        if resp.status_code >= 400:
            detail = ""
            try:
                err_json = resp.json()
                if isinstance(err_json, dict):
                    detail = str(err_json.get("detail") or err_json.get("message") or err_json.get("error") or "")
            except ValueError:
                detail = resp.text[:300]
            raise RuntimeError(f"Skeleton preview failed (HTTP {resp.status_code}): {detail or 'request rejected'}")
        ct = str(resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ct != expected_ct:
            raise RuntimeError(f"Unexpected preview Content-Type: {ct or 'missing'} (expected {expected_ct})")

        out_dir = Path(args.output_dir).expanduser()
        out_dir.mkdir(parents=True, exist_ok=True)
        h_preset = str(resp.headers.get("X-Skeleton-Camera-Preset") or skeleton_ref_config.get("camera_preset") or "topdown")
        h_dir_mode = str(resp.headers.get("X-Skeleton-Direction-Mode") or skeleton_ref_config.get("direction_mode") or "single")
        h_single_dir = str(resp.headers.get("X-Skeleton-Single-Direction") or "")
        h_body_type = str(resp.headers.get("X-Skeleton-Body-Type") or skeleton_ref_config.get("body_type") or "chibi")
        dir_slug = h_single_dir if h_dir_mode == "single" and h_single_dir else h_dir_mode
        variant_sig = hashlib.sha256(
            json.dumps(
                {"cfg": skeleton_ref_config, "style_mode": args.style_mode},
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()[:6]
        primary_motion = _skeleton_primary_motion_id(skeleton_ref_config)
        fname = (
            f"{_safe_slug_part(primary_motion, 'motion')}_"
            f"{_safe_slug_part(h_preset, 'view')}_"
            f"{_safe_slug_part(dir_slug, 'dir')}_"
            f"{_safe_slug_part(h_body_type, 'chibi')}_"
            f"{variant_sig}.{fmt}"
        )
        dest = out_dir / fname

        fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.stem}.", suffix=f".{uuid.uuid4().hex[:6]}.tmp", dir=out_dir)
        tmp_path = Path(tmp_name)
        total = 0
        try:
            with os.fdopen(fd, "wb") as fh:
                for chunk in resp.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > _MAX_SKELETON_PREVIEW_BYTES:
                        raise RuntimeError("Skeleton preview response exceeded size limit.")
                    fh.write(chunk)
            if total == 0:
                raise RuntimeError("Skeleton preview response was empty.")
            os.replace(tmp_path, dest)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

        effective = {
            "motion_id": str(resp.headers.get("X-Skeleton-Motion-Id") or primary_motion),
            "body_type": str(resp.headers.get("X-Skeleton-Body-Type") or skeleton_ref_config.get("body_type") or "chibi"),
            "camera_preset": h_preset,
            "elevation_deg": float(resp.headers["X-Skeleton-Elevation-Deg"]) if resp.headers.get("X-Skeleton-Elevation-Deg") else None,
            "direction_mode": h_dir_mode,
            "single_direction": h_single_dir or None,
            "directions": [d for d in str(resp.headers.get("X-Skeleton-Directions") or "").split(",") if d],
            "mirror": str(resp.headers.get("X-Skeleton-Mirror") or "").lower() == "true",
            "cache_hit": str(resp.headers.get("X-Skeleton-Cache-Hit") or "").lower() == "true",
            "width": int(resp.headers["X-Skeleton-Preview-Width"]) if resp.headers.get("X-Skeleton-Preview-Width") else None,
            "height": int(resp.headers["X-Skeleton-Preview-Height"]) if resp.headers.get("X-Skeleton-Preview-Height") else None,
        }
    finally:
        resp.close()

    saved_config_path = ""
    if getattr(args, "save_config", ""):
        cfg_path = Path(args.save_config).expanduser()
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(skeleton_ref_config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        saved_config_path = str(cfg_path.resolve())

    result: dict[str, Any] = {
        "path": str(dest.resolve()),
        "format": fmt,
        "media_type": expected_ct,
        "style_mode": args.style_mode,
        "byte_size": total,
        "effective": effective,
        "skeleton_ref_config": skeleton_ref_config,
    }
    if saved_config_path:
        result["saved_config_path"] = saved_config_path
    return result


def _handle_skeleton(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    skeleton_ref_config = _build_skeleton_ref_config(args)
    if _was_explicit(args, "reference_input_mode") and args.reference_input_mode is not None:
        skeleton_ref_config["reference_input_mode"] = args.reference_input_mode
    if _was_explicit(args, "reference_directions"):
        skeleton_ref_config["reference_directions"] = _parse_skeleton_reference_directions(args.reference_directions)

    raw_images = [
        str(item).strip()
        for item in (args.image if isinstance(args.image, list) else [args.image])
        if str(item or "").strip()
    ]
    if not raw_images:
        raise CliUsageError("At least one --image is required.")
    if len(raw_images) > 8:
        raise CliUsageError("anim skeleton supports at most 8 --image inputs.")

    ref_mode = str(skeleton_ref_config.get("reference_input_mode") or "").strip().lower()
    if ref_mode == "single" and len(raw_images) != 1:
        raise CliUsageError(f"reference_input_mode=single requires exactly 1 --image; got {len(raw_images)}.")
    if ref_mode == "three_view" and len(raw_images) != 3:
        raise CliUsageError(f"reference_input_mode=three_view requires exactly 3 --image inputs (S, E, N); got {len(raw_images)}.")
    if ref_mode == "aligned_grid" and len(raw_images) < 2:
        raise CliUsageError(f"reference_input_mode=aligned_grid requires at least 2 --image inputs; got {len(raw_images)}.")
    cfg_ref_dirs = skeleton_ref_config.get("reference_directions")
    if isinstance(cfg_ref_dirs, list) and cfg_ref_dirs:
        if len(cfg_ref_dirs) != len(raw_images):
            raise CliUsageError(
                f"reference_directions has {len(cfg_ref_dirs)} entries but {len(raw_images)} --image input(s) were provided."
            )
        if ref_mode == "three_view" and {str(d).strip().upper() for d in cfg_ref_dirs} != {"S", "E", "N"}:
            raise CliUsageError("reference_directions for three_view mode must contain exactly S, E, N.")

    img_ids = [] if quote_only else client.ensure_asset_ids(raw_images, kind="image", project_id=project_id)
    alpha_mode = args.alpha_mode if _was_explicit(args, "alpha_mode") else ("soft" if args.style_mode == "hd" else "sharp")
    bg_color = args.bg_color if _was_explicit(args, "bg_color") else ("#c6c6c6" if args.remove_bg != "none" else "#00b140")

    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "reference_image_asset_ids": img_ids,
        "prompt": args.prompt,
        "duration_seconds": args.duration,
        "background_color": bg_color,
        "style_mode": args.style_mode,
        "resolution": args.resolution,
        "remove_bg_method": args.remove_bg,
        "alpha_mode": alpha_mode,
        "high_frame_rate": args.high_frame_rate,
        "auto_scale_to_input": args.auto_scale_to_input,
        "skeleton_ref_config": skeleton_ref_config,
        "dry_run": args.dry_run,
    }
    if _was_explicit(args, "animation_model"):
        body["animation_model"] = args.animation_model
    if args.remove_bg == "standard":
        body["remove_bg_batch_size"] = args.remove_bg_batch_size

    quote_params: dict[str, Any] | None = None
    if quote_only:
        quote_params = {
            **body,
            "reference_image_count": len(raw_images),
            "reference_video_count": 0,
        }

    primary_motion = _skeleton_primary_motion_id(skeleton_ref_config)
    return client.submit_and_run(
        "/api/v2/animations/v2/omni-reference",
        body,
        args=args,
        operation="animations/v2/omni-reference",
        quote_params=quote_params,
        slug_seed=f"anim-skeleton-{primary_motion}",
        is_paid_submission=not args.dry_run,
    )


def _handle_v1(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "prompt": args.prompt,
        "engine": args.engine,
        "intelligence": args.intelligence,
        "optimize_prompt": args.optimize_prompt,
        "frame_count": args.frames,
        "output_format": args.output_format,
        "animation_type": args.animation_type,
        "remove_bg_method": args.remove_bg,
    }
    if args.style_mode:
        body["style_mode"] = args.style_mode
    if args.negative_prompt is not None:
        body["negative_prompt"] = args.negative_prompt
    if args.seed is not None:
        body["seed"] = args.seed
    padding = _build_source_padding(args)
    if padding is not None:
        body["source_padding"] = padding
    return client.submit_and_run(
        "/api/v2/animations/v1/generate",
        body,
        args=args,
        operation="animations/v1/generate",
        slug_seed="anim-v1",
    )


def _handle_v1_prompt(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    project_id = getattr(args, "project_id", None)
    source_id = client.ensure_asset_id(args.source, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        "source_asset_id": source_id,
        "prompt": args.prompt,
        "engine": args.engine,
        "intelligence": args.intelligence,
    }
    if args.style_mode:
        body["style_mode"] = args.style_mode
    if project_id:
        body["project_id"] = project_id
    padding = _build_source_padding(args)
    if padding is not None:
        body["source_padding"] = padding
    _, payload = client.request_json("POST", "/api/v2/animations/v1/generate/polish-prompt", json_body=body, auth_required=True)
    return payload


def _handle_keyframes(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    keyframes: list[dict[str, Any]] = []
    if args.keyframes_json:
        raw_list = parse_json_arg(args.keyframes_json, label="keyframes_json")
        if not isinstance(raw_list, list):
            raise ValueError("--keyframes-json must be a JSON array")
        for item in raw_list:
            raw_asset = item.get("asset_id") or item.get("path")
            aid = "quote-placeholder" if quote_only else client.ensure_asset_id(str(raw_asset), kind="image", project_id=project_id)
            kf_obj: dict[str, Any] = {"frame_index": int(item["frame_index"]), "asset_id": aid}
            if item.get("strength") is not None:
                kf_obj["strength"] = float(item["strength"])
            keyframes.append(kf_obj)
    for spec in args.keyframe:
        if "=" not in spec:
            raise ValueError(f"invalid --keyframe spec (expected FRAME=PATH[:STRENGTH]): {spec}")
        idx_str, rest = spec.split("=", 1)
        strength: float | None = None
        path_or_id = rest
        # Only treat trailing :FLOAT as strength when it looks like a numeric suffix (preserves Windows C:\ paths).
        if ":" in rest:
            head, tail = rest.rsplit(":", 1)
            try:
                strength = float(tail)
                path_or_id = head
            except ValueError:
                strength = None
        aid = "quote-placeholder" if quote_only else client.ensure_asset_id(path_or_id, kind="image", project_id=project_id)
        kf_obj = {"frame_index": int(idx_str.strip()), "asset_id": aid}
        if strength is not None:
            kf_obj["strength"] = strength
        keyframes.append(kf_obj)
    if not keyframes:
        raise ValueError("at least one --keyframe or --keyframes-json entry is required")

    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "keyframes": keyframes,
        "prompt": args.prompt,
        "optimize_prompt": args.optimize_prompt,
        "frame_count": args.frames,
        "negative_prompt": args.negative_prompt,
        "output_format": args.output_format,
        "animation_type": args.animation_type,
        "remove_bg_method": args.remove_bg,
    }
    if args.engine:
        body["engine"] = args.engine
    if args.style_mode:
        body["style_mode"] = args.style_mode
    if args.seed is not None:
        body["seed"] = args.seed
    padding = _build_source_padding(args)
    if padding is not None:
        body["source_padding"] = padding
    return client.submit_and_run(
        "/api/v2/animations/v1/keyframes",
        body,
        args=args,
        operation="animations/v1/keyframes",
        slug_seed="anim-keyframes",
    )


def _handle_v1_remove_bg(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    body: dict[str, Any] = {"remove_bg_method": args.remove_bg}
    idem = getattr(args, "idempotency_key", None)
    max_credits = getattr(args, "max_credits", None)
    if idem:
        body["client_operation_id"] = str(idem).strip()
    if max_credits is not None:
        body["max_credits"] = int(max_credits)
    return client.submit_and_run(
        f"/api/v2/animations/v1/jobs/{quote(args.job_id.strip(), safe='')}/remove-background",
        body,
        args=args,
        operation="animations/v1/remove-background",
        slug_seed="anim-v1-rmbg",
    )


def _handle_frame_edit(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    source_id = "quote-placeholder" if quote_only else client.ensure_asset_id(args.source, project_id=project_id)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "reference_asset_ids": ref_ids,
        "prompt": args.prompt,
        "style_mode": args.style_mode,
        "remove_bg_method": args.remove_bg,
        "dry_run": args.dry_run,
    }
    if args.job_name:
        body["job_name"] = args.job_name

    quote_params: dict[str, Any] | None = None
    fallback_note = ""
    if quote_only:
        quote_params = dict(body)
        media_info = client.inspect_media_for_quote(args.source)
        fc = media_info.get("frame_count")
        w, h = media_info.get("width"), media_info.get("height")
        if isinstance(fc, int) and 1 <= fc <= 500:
            quote_params["frame_count"] = fc
        if isinstance(w, int) and isinstance(h, int) and 1 <= w <= 4096 and 1 <= h <= 4096:
            quote_params["width"] = w
            quote_params["height"] = h
        if "frame_count" not in quote_params or "width" not in quote_params:
            # For an authenticated remote asset ID whose metadata lacks frame_count/dimensions,
            # use the non-charging dry_run endpoint to decode the exact layout & credit cost.
            raw_source = str(args.source or "").strip()
            if is_asset_id(raw_source) and client.try_ensure_auth():
                dry_body = {
                    **build_common_job_fields(args),
                    "source_asset_id": raw_source,
                    "reference_asset_ids": [r.strip() for r in args.ref if is_asset_id(r)],
                    "prompt": args.prompt or "dry-run estimate",
                    "style_mode": args.style_mode,
                    "remove_bg_method": args.remove_bg,
                    "dry_run": True,
                }
                _, dry_payload = client.request_json(
                    "POST",
                    "/api/v2/animations/frame-edit",
                    json_body=dry_body,
                    auth_required=True,
                    is_paid_submission=False,
                )
                return dry_payload
            fallback_note = (
                "Source animation frame count/dimensions could not be inspected; "
                "quote uses default 1K layout fallback."
            )

    result = client.submit_and_run(
        "/api/v2/animations/frame-edit",
        body,
        args=args,
        operation="animations/frame-edit",
        quote_params=quote_params,
        slug_seed="frame-edit",
        is_paid_submission=not args.dry_run,
    )
    if quote_only and fallback_note and isinstance(result, dict):
        result = {**result, "estimate_basis": "default_fallback", "estimate_warning": fallback_note}
    return result


def _parse_grid(raw: str | None, flag: str) -> list[int] | None:
    if raw is None:
        return None
    match = re.fullmatch(r"([1-9]\d?)x([1-9]\d?)", raw.strip().lower())
    if match is None or int(match[1]) * int(match[2]) > 32:
        raise CliUsageError(f"{flag} expects ROWSxCOLS with at most 32 cells, e.g. 1x11")
    return [int(match[1]), int(match[2])]


def _handle_equipment_split(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    grid, body_grid = _parse_grid(args.grid, "--grid"), _parse_grid(args.body_grid, "--body-grid")
    resolution = args.resolution or "2K"
    body: dict[str, Any] = {
        **build_common_job_fields(args), "mode": args.mode, "style_mode": args.style_mode, "resolution": resolution,
    }
    quote_params: dict[str, Any] = {"mode": args.mode, "style_mode": args.style_mode, "resolution": resolution}
    if args.mode == "manual":
        layers = parse_json_arg(args.layers, label="layers") if args.layers else None
        if not isinstance(layers, list) or not 1 <= len(layers) <= 31 or not all(isinstance(layer, dict) for layer in layers):
            raise CliUsageError("--mode manual requires --layers with 1-31 item objects")
        body["layers"] = layers
        quote_params["item_count"] = len(layers)
    else:
        if args.layers or not args.body:
            raise CliUsageError("--mode auto requires --body and does not accept --layers")
        body.update(prompt=args.prompt, max_items=args.max_items)
        quote_params["item_count"] = args.max_items
        if args.quote:
            frames = grid[0] * grid[1] if grid else client.inspect_media_for_quote(args.source).get("frame_count")
            if isinstance(frames, int):
                quote_params["frame_count"] = frames
    project_id = getattr(args, "project_id", None)
    for name, path in (("source_asset_id", args.source), ("body_asset_id", args.body)):
        if path:
            body[name] = "quote-placeholder" if args.quote else client.ensure_asset_id(path, kind="image", project_id=project_id)
    body.update({key: value for key, value in (("grid", grid), ("body_grid", body_grid), ("fps", args.fps)) if value is not None})
    return client.submit_and_run(
        "/api/v2/animations/equipment-split", body, args=args, operation="animations/equipment-split",
        quote_params=quote_params, slug_seed="equipment-split",
    )
