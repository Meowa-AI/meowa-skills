#!/usr/bin/env python3
"""Serve or export interactive map previews for all 8 Meowa map modes."""
from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import tempfile
import threading
from typing import Any
from urllib.parse import urlsplit

TILE_MODES = (
    "isometric",
    "hex",
    "hd-isometric",
    "hd-hex-isometric",
    "dual-grid",
    "dual-grid-pro",
    "iso-dual-grid",
)
SUPPORTED_MODES = (*TILE_MODES, "side-scrolling")
SIDE_SCROLLING_LAYERS = ("background", "midground", "foreground")
MIME_TYPES = {".png": "image/png", ".webp": "image/webp"}
MAX_TOTAL_IMAGE_BYTES = 64 * 1024 * 1024
MAX_JSON_CONFIG_BYTES = 4 * 1024 * 1024


@dataclass(frozen=True)
class MediaAsset:
    media_id: str
    name: str
    mime_type: str
    content: bytes


@dataclass
class _ByteBudget:
    """Single shared byte budget enforced BEFORE allocating file contents in memory."""

    remaining: int = MAX_TOTAL_IMAGE_BYTES

    def read_bounded(self, path: Path) -> bytes:
        st = path.stat()
        if st.st_size > self.remaining:
            raise ValueError(f"Image bytes exceed the {MAX_TOTAL_IMAGE_BYTES}-byte preview limit")
        with path.open("rb") as fh:
            data = fh.read(self.remaining + 1)
        if len(data) > self.remaining:
            raise ValueError(f"Image bytes exceed the {MAX_TOTAL_IMAGE_BYTES}-byte preview limit")
        self.remaining -= len(data)
        return data


def _read_json_bounded(path: Path, label: str) -> Any:
    st = path.stat()
    if st.st_size > MAX_JSON_CONFIG_BYTES:
        raise ValueError(f"{label} exceeds the {MAX_JSON_CONFIG_BYTES}-byte JSON limit")
    with path.open("rb") as fh:
        raw = fh.read(MAX_JSON_CONFIG_BYTES + 1)
    if len(raw) > MAX_JSON_CONFIG_BYTES:
        raise ValueError(f"{label} exceeds the {MAX_JSON_CONFIG_BYTES}-byte JSON limit")
    return json.loads(raw.decode("utf-8"))


def integer_in_range(minimum: int, maximum: int):
    def parse(value: str) -> int:
        parsed = int(value)
        if parsed < minimum or parsed > maximum:
            raise argparse.ArgumentTypeError(f"must be between {minimum} and {maximum}")
        return parsed
    return parse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Serve a local interactive map preview (default) or export a self-contained "
            "offline HTML preview (--export-html) across all 8 map modes."
        )
    )
    parser.add_argument("--config", type=Path, help="Optional JSON preview configuration.")
    parser.add_argument(
        "--image",
        action="append",
        type=Path,
        help="Local PNG/WebP tile path. Repeat for projected modes; one atlas for dual-grid modes.",
    )
    parser.add_argument(
        "--side-scrolling-dir",
        type=Path,
        help="Directory containing background, midground, and foreground PNG/WebP files (and optional manifest.json).",
    )
    parser.add_argument("--manifest", type=Path, help="Side-scrolling prefab manifest.json path.")
    for layer_name in SIDE_SCROLLING_LAYERS:
        parser.add_argument(f"--{layer_name}", type=Path, help=f"Explicit side-scrolling {layer_name} PNG/WebP path.")
    parser.add_argument("--player-sprite", type=Path, help="Optional horizontal 4-frame player sprite sheet.")
    parser.add_argument("--mode", choices=SUPPORTED_MODES, help="Map preview mode.")
    parser.add_argument("--columns", type=integer_in_range(2, 32), help="Grid columns (2..32).")
    parser.add_argument("--rows", type=integer_in_range(2, 32), help="Grid rows (2..32).")
    parser.add_argument("--zoom", type=integer_in_range(1, 4), help="Integer zoom factor (1..4).")
    parser.add_argument("--grid", action=argparse.BooleanOptionalAction, default=None, help="Show grid overlay.")
    parser.add_argument("--port", type=integer_in_range(0, 65535), default=0, help="Local loopback HTTP port (default: ephemeral).")
    parser.add_argument("--lifetime", type=integer_in_range(15, 3600), default=900, help="Auto-shutdown lifetime seconds (default: 900).")
    parser.add_argument(
        "--export-html",
        type=Path,
        default=None,
        help="Export a single self-contained offline .html file instead of starting a local server.",
    )
    return parser


def load_config(path: Path | None) -> tuple[dict[str, Any], Path]:
    if path is None:
        return {}, Path.cwd().resolve()
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise ValueError(f"Config does not exist or is not a file: {path}")
    data = _read_json_bounded(resolved, "Config")
    if not isinstance(data, dict):
        raise ValueError("Config root must be a JSON object")
    return data, resolved.parent


def resolve_local_path(
    raw_path: object,
    base_dir: Path,
    label: str,
    *,
    enforce_containment: bool = False,
) -> Path:
    if not isinstance(raw_path, (str, Path)) or not str(raw_path).strip():
        raise ValueError(f"{label} must be a non-empty local path")
    root = base_dir.resolve()
    path = Path(raw_path).expanduser()
    resolved = (root / path).resolve() if not path.is_absolute() else path.resolve()
    if enforce_containment:
        if not resolved.is_relative_to(root):
            raise ValueError(f"{label} escapes authorized directory: {raw_path}")
    return resolved


def resolve_image_paths(command_images: list[Path] | None, config: dict[str, Any], config_dir: Path) -> list[Path]:
    if command_images:
        return [path.expanduser().resolve() for path in command_images]
    raw_images = config.get("images")
    if not isinstance(raw_images, list) or not raw_images:
        raise ValueError("images must be a non-empty image path list")
    return [resolve_local_path(v, config_dir, "images", enforce_containment=True) for v in raw_images]


def parse_library_footprint(raw_value: object, label: str) -> tuple[int, int]:
    if raw_value is None:
        return 1, 1
    if isinstance(raw_value, str):
        normalized = raw_value.strip().lower().replace("×", "x")
        if "x" not in normalized:
            raise ValueError(f"{label}.footprint must use WIDTHxHEIGHT")
        raw_w, raw_h = normalized.split("x", 1)
        width, height = int(raw_w), int(raw_h)
    elif isinstance(raw_value, (list, tuple)) and len(raw_value) == 2:
        width, height = int(raw_value[0]), int(raw_value[1])
    else:
        raise ValueError(f"{label}.footprint must be WIDTHxHEIGHT or [width, height]")
    if (width, height) not in {(1, 1), (2, 2)}:
        raise ValueError(f"{label}.footprint must be 1x1 or 2x2")
    return width, height


def resolve_library_items(raw_images: object, config_dir: Path, label: str) -> list[tuple[Path, int, int]]:
    if not isinstance(raw_images, list) or not raw_images:
        raise ValueError(f"{label} must be a non-empty image path list")
    items: list[tuple[Path, int, int]] = []
    for index, raw_item in enumerate(raw_images):
        item_label = f"{label}[{index}]"
        if isinstance(raw_item, str):
            raw_path, footprint = raw_item, (1, 1)
        elif isinstance(raw_item, dict):
            raw_path = raw_item.get("path")
            footprint = parse_library_footprint(raw_item.get("footprint"), item_label)
        else:
            raise ValueError(f"{item_label} must be a path string or object")
        items.append(
            (
                resolve_local_path(raw_path, config_dir, f"{item_label}.path", enforce_containment=True),
                footprint[0],
                footprint[1],
            )
        )
    return items


def find_layer_image(directory: Path, layer_name: str) -> Path:
    dir_root = directory.resolve()
    existing: list[Path] = []
    for ext in MIME_TYPES:
        cand = directory / f"{layer_name}{ext}"
        if cand.is_file():
            resolved = cand.resolve()
            if not resolved.is_relative_to(dir_root):
                raise ValueError(f"{layer_name}{ext} symlink escapes side-scrolling directory")
            existing.append(resolved)
    if len(existing) != 1:
        raise ValueError(f"{directory} must contain exactly one {layer_name}.png or {layer_name}.webp")
    return existing[0]


def side_layer_offset(raw_layer: object) -> int:
    if not isinstance(raw_layer, dict):
        return 0
    raw_offset = raw_layer.get("offset")
    raw_value = raw_offset.get("y", 0) if isinstance(raw_offset, dict) else 0
    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
        return 0
    return max(-8192, min(8192, round(raw_value)))


def resolve_side_scrolling_inputs(
    args: argparse.Namespace,
    config: dict[str, Any],
    config_dir: Path,
) -> tuple[list[Path], list[int], Path | None]:
    side_config = config.get("side_scrolling", {})
    if not isinstance(side_config, dict):
        raise ValueError("side_scrolling must be a JSON object")

    manifest: dict[str, Any] = {}
    manifest_dir: Path | None = None
    if args.manifest is not None:
        manifest_path = resolve_local_path(args.manifest, config_dir, "manifest", enforce_containment=False)
    elif side_config.get("manifest"):
        manifest_path = resolve_local_path(side_config.get("manifest"), config_dir, "manifest", enforce_containment=True)
    else:
        manifest_path = None

    if manifest_path is not None:
        if not manifest_path.is_file():
            raise ValueError(f"Manifest does not exist or is not a file: {manifest_path}")
        loaded_manifest = _read_json_bounded(manifest_path, "Side-scrolling manifest")
        if not isinstance(loaded_manifest, dict):
            raise ValueError("Side-scrolling manifest root must be a JSON object")
        manifest = loaded_manifest
        manifest_dir = manifest_path.parent

    if args.side_scrolling_dir is not None:
        directory = resolve_local_path(args.side_scrolling_dir, config_dir, "side_scrolling.directory", enforce_containment=False)
    elif side_config.get("directory"):
        directory = resolve_local_path(side_config.get("directory"), config_dir, "side_scrolling.directory", enforce_containment=True)
    else:
        directory = manifest_dir

    if directory is not None and not directory.is_dir():
        raise ValueError(f"Side-scrolling directory does not exist: {directory}")

    layer_paths: list[Path] = []
    offsets: list[int] = []
    for layer_name in SIDE_SCROLLING_LAYERS:
        cli_value = getattr(args, layer_name)
        cfg_value = side_config.get(layer_name)
        raw_manifest_layer = manifest.get(layer_name)
        if cli_value is not None:
            path = resolve_local_path(cli_value, config_dir, layer_name, enforce_containment=False)
        elif cfg_value:
            path = resolve_local_path(cfg_value, config_dir, layer_name, enforce_containment=True)
        elif isinstance(raw_manifest_layer, dict) and raw_manifest_layer.get("image_path"):
            if manifest_dir is None:
                raise ValueError(f"{layer_name}.image_path requires --manifest")
            path = resolve_local_path(
                raw_manifest_layer["image_path"],
                manifest_dir,
                f"{layer_name}.image_path",
                enforce_containment=True,
            )
        elif directory is not None:
            path = find_layer_image(directory, layer_name)
        else:
            raise ValueError("side-scrolling mode requires --side-scrolling-dir, --manifest, or all three layer paths")
        layer_paths.append(path)
        offsets.append(side_layer_offset(raw_manifest_layer))

    if args.player_sprite is not None:
        player_path = resolve_local_path(args.player_sprite, config_dir, "side_scrolling.player_sprite", enforce_containment=False)
    elif side_config.get("player_sprite"):
        player_path = resolve_local_path(side_config.get("player_sprite"), config_dir, "side_scrolling.player_sprite", enforce_containment=True)
    else:
        player_path = None
    return layer_paths, offsets, player_path


def read_media(
    paths: list[Path],
    *,
    id_prefix: str = "",
    budget: _ByteBudget | None = None,
) -> list[MediaAsset]:
    active_budget = budget if budget is not None else _ByteBudget()
    assets: list[MediaAsset] = []
    names: dict[str, int] = {}
    for index, path in enumerate(paths):
        if not path.is_file():
            raise ValueError(f"Image does not exist or is not a file: {path}")
        mime_type = MIME_TYPES.get(path.suffix.lower())
        if not mime_type:
            raise ValueError(f"Only PNG and WebP images are supported: {path}")
        content = active_budget.read_bounded(path)
        if mime_type == "image/png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"Invalid PNG file: {path}")
        if mime_type == "image/webp" and not (content.startswith(b"RIFF") and content[8:12] == b"WEBP"):
            raise ValueError(f"Invalid WebP file: {path}")
        dup = names.get(path.name, 0) + 1
        names[path.name] = dup
        display_name = path.name if dup == 1 else f"{path.stem} ({dup}){path.suffix}"
        assets.append(MediaAsset(f"{id_prefix}{index}", display_name, mime_type, content))
    return assets


def choose(value: object, fallback: object) -> object:
    return fallback if value is None else value


def load_tile_libraries(
    raw_libraries: object,
    config_dir: Path,
    *,
    budget: _ByteBudget | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], list[MediaAsset]]:
    if not isinstance(raw_libraries, dict) or not raw_libraries:
        raise ValueError("libraries must be a non-empty object keyed by map mode")
    active_budget = budget if budget is not None else _ByteBudget()
    frontend_libraries: dict[str, list[dict[str, Any]]] = {}
    assets: list[MediaAsset] = []
    for library_mode, raw_images in raw_libraries.items():
        if library_mode not in TILE_MODES:
            raise ValueError(f"Unknown libraries mode: {library_mode}")
        library_items = resolve_library_items(raw_images, config_dir, f"libraries.{library_mode}")
        image_paths = [item[0] for item in library_items]
        if library_mode in {"dual-grid", "iso-dual-grid"} and len(image_paths) != 1:
            raise ValueError(f"{library_mode} requires exactly one 4x4 atlas image")
        if library_mode == "dual-grid-pro" and len(image_paths) != 2:
            raise ValueError("dual-grid-pro requires standard then diagonal atlas images")
        library_assets = read_media(image_paths, id_prefix=f"{library_mode}-", budget=active_budget)
        assets.extend(library_assets)
        frontend_libraries[library_mode] = [
            {
                "name": asset.name,
                "src": f"media/{asset.media_id}",
                "footprintWidth": fw,
                "footprintHeight": fh,
            }
            for asset, (_path, fw, fh) in zip(library_assets, library_items, strict=True)
        ]
    return frontend_libraries, assets


def side_scrolling_frontend_config(
    layer_offsets: list[int],
    layer_assets: list[MediaAsset],
    player_asset: MediaAsset | None,
) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "layers": [
            {"name": layer_name, "src": f"media/{asset.media_id}", "offsetY": layer_offsets[idx]}
            for idx, (layer_name, asset) in enumerate(zip(SIDE_SCROLLING_LAYERS, layer_assets, strict=True))
        ],
    }
    if player_asset is not None:
        cfg["player"] = {"name": player_asset.name, "src": f"media/{player_asset.media_id}", "frames": 4}
    return cfg


def build_runtime(args: argparse.Namespace) -> tuple[dict[str, Any], list[MediaAsset], bytes, bytes]:
    config, config_dir = load_config(args.config)
    mode = choose(args.mode, config.get("mode"))
    if mode not in SUPPORTED_MODES:
        raise ValueError(f"mode must be one of: {', '.join(SUPPORTED_MODES)}")
    skill_root = Path(__file__).resolve().parent.parent
    template_bytes = (skill_root / "assets" / "map-tile-layout-demo.html").read_bytes()
    helper_tag = b'<script src="../scripts/map-tile-layout.js"></script>'
    if helper_tag not in template_bytes:
        raise ValueError("Preview frontend is missing the layout helper script tag")
    helper_bytes = (skill_root / "scripts" / "map-tile-layout.js").read_bytes()

    budget = _ByteBudget(MAX_TOTAL_IMAGE_BYTES)

    if mode == "side-scrolling":
        if args.image:
            raise ValueError("side-scrolling mode uses --side-scrolling-dir, --manifest, or explicit layer options")
        layer_paths, layer_offsets, player_path = resolve_side_scrolling_inputs(args, config, config_dir)
        assets = read_media(layer_paths, id_prefix="side-", budget=budget)
        player_asset = read_media([player_path], id_prefix="player-", budget=budget)[0] if player_path is not None else None
        if player_asset is not None:
            assets.append(player_asset)
        zoom = choose(args.zoom, config.get("zoom", 1))
        if isinstance(zoom, bool) or not isinstance(zoom, int) or not 1 <= zoom <= 4:
            raise ValueError("zoom must be an integer between 1 and 4")
        frontend_config: dict[str, Any] = {"mode": mode, "zoom": zoom}
        frontend_config.update(side_scrolling_frontend_config(layer_offsets, assets[:3], player_asset))
        raw_libraries = config.get("libraries")
        if raw_libraries is not None:
            libs, lib_assets = load_tile_libraries(raw_libraries, config_dir, budget=budget)
            frontend_config["libraries"] = libs
            assets.extend(lib_assets)
        return frontend_config, assets, template_bytes, helper_bytes

    raw_libraries = config.get("libraries")
    frontend_libraries: dict[str, list[dict[str, Any]]] = {}
    assets = []
    if raw_libraries is not None:
        if args.image:
            raise ValueError("Do not combine --image with config libraries")
        frontend_libraries, assets = load_tile_libraries(raw_libraries, config_dir, budget=budget)
        if mode not in frontend_libraries:
            raise ValueError(f"Initial mode {mode} is missing from config libraries")
    else:
        image_paths = resolve_image_paths(args.image, config, config_dir)
        if mode in {"dual-grid", "iso-dual-grid"} and len(image_paths) != 1:
            raise ValueError(f"{mode} requires exactly one 4x4 atlas image")
        if mode == "dual-grid-pro" and len(image_paths) != 2:
            raise ValueError("dual-grid-pro requires standard then diagonal atlas images")
        assets = read_media(image_paths, budget=budget)

    columns = choose(args.columns, config.get("columns", 8))
    rows = choose(args.rows, config.get("rows", 6))
    zoom = choose(args.zoom, config.get("zoom", 1))
    grid = choose(args.grid, config.get("grid", True))
    if isinstance(columns, bool) or not isinstance(columns, int) or not 2 <= columns <= 32:
        raise ValueError("columns must be an integer between 2 and 32")
    if isinstance(rows, bool) or not isinstance(rows, int) or not 2 <= rows <= 32:
        raise ValueError("rows must be an integer between 2 and 32")
    if isinstance(zoom, bool) or not isinstance(zoom, int) or not 1 <= zoom <= 4:
        raise ValueError("zoom must be an integer between 1 and 4")
    if not isinstance(grid, bool):
        raise ValueError("grid must be true or false")

    frontend_config = {
        "mode": mode,
        "columns": columns,
        "rows": rows,
        "zoom": zoom,
        "grid": grid,
        "images": [] if frontend_libraries else [{"name": a.name, "src": f"media/{a.media_id}"} for a in assets],
    }
    if frontend_libraries:
        frontend_config["libraries"] = frontend_libraries
    if config.get("side_scrolling") is not None:
        layer_paths, layer_offsets, player_path = resolve_side_scrolling_inputs(args, config, config_dir)
        layer_assets = read_media(layer_paths, id_prefix="side-", budget=budget)
        assets.extend(layer_assets)
        player_asset = read_media([player_path], id_prefix="player-", budget=budget)[0] if player_path is not None else None
        if player_asset is not None:
            assets.append(player_asset)
        frontend_config.update(side_scrolling_frontend_config(layer_offsets, layer_assets, player_asset))
    return frontend_config, assets, template_bytes, helper_bytes


def _safe_json_for_script(value: object) -> str:
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )


def _inline_media_uris(node: Any, data_uris: dict[str, str]) -> Any:
    if isinstance(node, dict):
        return {
            k: (data_uris[v] if k == "src" and isinstance(v, str) and v in data_uris else _inline_media_uris(v, data_uris))
            for k, v in node.items()
        }
    if isinstance(node, list):
        return [_inline_media_uris(item, data_uris) for item in node]
    return node


def _atomic_write_utf8(dest: Path, text: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=dest.parent,
            prefix=f".{dest.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(text)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, dest)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def export_html(args: argparse.Namespace) -> dict[str, Any]:
    out_path = args.export_html.expanduser().resolve()
    if out_path.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("--export-html must use an .html or .htm extension")
    frontend_config, assets, template_bytes, helper_bytes = build_runtime(args)
    data_uris = {
        f"media/{a.media_id}": f"data:{a.mime_type};base64,{base64.b64encode(a.content).decode('ascii')}"
        for a in assets
    }
    embedded_config = _inline_media_uris(frontend_config, data_uris)
    embedded_config["offline"] = True

    html = template_bytes.decode("utf-8")
    helper = helper_bytes.decode("utf-8")
    html = html.replace('<script src="../scripts/map-tile-layout.js"></script>', f"<script>\n{helper}\n</script>", 1)

    # Mark exported HTML as offline so serving it over HTTP never fetches `api/config`
    # for side-scrolling or library exports whose embedded.images is absent or empty.
    server_fetch_guard = "if ((!Array.isArray(embedded.images) || !embedded.images.length)"
    offline_fetch_guard = "if (!embedded.offline && (!Array.isArray(embedded.images) || !embedded.images.length)"
    if server_fetch_guard not in html:
        raise RuntimeError("Preview template is missing the expected preload guard")
    html = html.replace(server_fetch_guard, offline_fetch_guard, 1)

    preload = _safe_json_for_script(embedded_config)
    html, count = re.subn(
        r'(<script id="meowa-map-preload" type="application/json">).*?(</script>)',
        lambda m: f"{m.group(1)}{preload}{m.group(2)}",
        html,
        count=1,
        flags=re.DOTALL,
    )
    if count != 1:
        raise RuntimeError("Preview template is missing the preload data element")
    _atomic_write_utf8(out_path, html)
    return {
        "output": str(out_path),
        "mode": frontend_config["mode"],
        "image_count": len(assets),
        "embedded_bytes": sum(len(a.content) for a in assets),
        "html_bytes": out_path.stat().st_size,
    }


def make_handler(
    root_route: str,
    frontend_config: dict[str, Any],
    assets: list[MediaAsset],
    html: bytes,
    helper: bytes,
) -> type[BaseHTTPRequestHandler]:
    config_bytes = json.dumps(frontend_config, ensure_ascii=False).encode("utf-8")
    media_by_route = {f"{root_route}media/{a.media_id}": a for a in assets}

    class PreviewHandler(BaseHTTPRequestHandler):
        server_version = "MeowaPreview"
        sys_version = ""

        def _is_allowed_loopback_host(self) -> bool:
            raw_host = (self.headers.get("Host") or "").strip().lower()
            port = int(getattr(self.server, "server_port", 0) or 0)
            allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if port == 80:
                allowed.update({"127.0.0.1", "localhost"})
            return raw_host in allowed

        def send_content(self, status: int, content_type: str, content: bytes, include_body: bool) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; img-src 'self' data: blob:; style-src 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            if include_body:
                self.wfile.write(content)

        def route(self, include_body: bool) -> None:
            if not self._is_allowed_loopback_host():
                self.send_content(403, "text/plain; charset=utf-8", b"Forbidden: invalid Host header\n", include_body)
                return
            path = urlsplit(self.path).path
            if path == root_route:
                self.send_content(200, "text/html; charset=utf-8", html, include_body)
            elif path == f"{root_route}map-tile-layout.js":
                self.send_content(200, "text/javascript; charset=utf-8", helper, include_body)
            elif path == f"{root_route}api/config":
                self.send_content(200, "application/json; charset=utf-8", config_bytes, include_body)
            elif path in media_by_route:
                asset = media_by_route[path]
                self.send_content(200, asset.mime_type, asset.content, include_body)
            else:
                self.send_error(404)

        def do_GET(self) -> None:  # noqa: N802
            self.route(include_body=True)

        def do_HEAD(self) -> None:  # noqa: N802
            self.route(include_body=False)

        def log_message(self, _format: str, *_args: object) -> None:
            return

    return PreviewHandler


def serve(args: argparse.Namespace) -> None:
    frontend_config, assets, template_bytes, helper_bytes = build_runtime(args)
    html = template_bytes.replace(
        b'<script src="../scripts/map-tile-layout.js"></script>',
        b'<script src="map-tile-layout.js"></script>',
        1,
    )
    handler = make_handler("/", frontend_config, assets, html, helper_bytes)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    server.daemon_threads = True
    timer = threading.Timer(args.lifetime, server.shutdown)
    timer.daemon = True
    timer.start()
    print(
        json.dumps(
            {
                "url": f"http://127.0.0.1:{server.server_port}/",
                "mode": frontend_config["mode"],
                "image_count": len(assets),
                "lifetime_seconds": args.lifetime,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        timer.cancel()
        server.server_close()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.export_html is not None:
            print(json.dumps(export_html(args), ensure_ascii=False, indent=2))
        else:
            serve(args)
    except (json.JSONDecodeError, OSError, ValueError, RuntimeError) as error:
        raise SystemExit(f"error: {error}") from error
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
