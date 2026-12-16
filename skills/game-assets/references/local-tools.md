# Local Offline Tools (No API Key Required)

All tools in `scripts/`, `vfx/`, and `sfx/` run **100% locally with zero credits, no API key, and no network access**. Verify local dependencies anytime with `python3 <skill-dir>/meowa.py check --offline`. Underscore-prefixed files (`scripts/_png.py`) and `.js` files (`scripts/map-tile-layout.js`) are internal helpers.

## Tool Inventory

| Tool | Entrypoint | Runtime Requirement | Best For |
|---|---|---|---|
| Complex-Pattern Splitting | `python3 <skill-dir>/scripts/split-components.py` | Python 3 stdlib only | Separate non-overlapping shapes on a PNG sheet into cropped PNGs + `final_outputs.json` |
| Palette Recolor | `python3 <skill-dir>/scripts/palette-remap.py` | Python 3 stdlib only | Quantize/recolor a pixel-art PNG (`≤512×512`) onto 90 built-in (`assets/game_palettes.json`) or custom hex palettes |
| Local Normal Maps | `python3 <skill-dir>/scripts/normal-map.py` | Python 3 + `numpy`, `scipy`, `Pillow` | Free OpenGL normal maps for a single PNG or an entire frame folder |
| Interactive & Offline Map Preview | `python3 <skill-dir>/scripts/map-preview.py` | Python 3 stdlib only | Preview all 8 map modes via local loopback HTTP or portable `--export-html` |
| VFX Workshop | `node <skill-dir>/vfx/cli.cjs` | Node.js 18+ (+ Pillow for single-file WebP/GIF; `ffmpeg` for video) | Blade trails, afterimages, flying swords, pixel VFX, sprite sheets, Godot 4 projects ([../vfx/README.md](../vfx/README.md)) |
| SFX Workshop | `node <skill-dir>/sfx/cli.mjs` (or `meowa.py audio sfx-search --kind synth`) | Node.js 18+ | 405 offline synthesized WAV sound effects ([../sfx/README.md](../sfx/README.md)) |

## Complex-Pattern Splitting (`scripts/split-components.py`)

```bash
python3 <skill-dir>/scripts/split-components.py sheet.png --output-dir ./components
```

Separates disconnected shapes on transparency or a solid border color into individual transparent PNG crops (`component_001.png`, ...) plus placement metadata (`bbox`) in `final_outputs.json`. Accepts static, non-interlaced PNGs (8-bit RGB/RGBA/gray/gray-alpha or 1/2/4/8-bit indexed/gray).

| Option | Default | Meaning |
|---|---|---|
| `--alpha-threshold` | `8` | Keep pixels with alpha > value (`0–255`) |
| `--background-tolerance` | `8` | Per-channel tolerance around median border color |
| `--connectivity` | `8` | `8` (diagonal) or `4` (edge adjacency) |
| `--min-component-area` | `16` | Ignore smaller regions (`1–100000` px; use `1` for tiny isolated pixel details) |
| `--padding-px` | `0` | Crop margin clipped to source (`0–512` px) |
| `--no-merge-contained-fragments` | merging on | Disable attaching tiny enclosed islands |
| `--fragment-max-area` | `256` | Largest mergeable enclosed island |
| `--fragment-max-area-ratio` | `0.02` | Island-to-parent area ratio limit |

Limits: `16,777,216` source pixels, `256` components, `24 MiB` total PNGs. For overlapping objects that require AI inpainting, use `meowa.py tools layer-split` ([image-tools.md](image-tools.md)).

## Palette Recolor (`scripts/palette-remap.py`)

```bash
python3 <skill-dir>/scripts/palette-remap.py --list-palettes
python3 <skill-dir>/scripts/palette-remap.py sprite.png --palette pico-8 --output sprite_pico8.png
```

Maps static PNGs (`≤512×512`) onto any of 90 built-in palettes in `assets/game_palettes.json` or custom `--colors "#000000,#1d2b53,..."`, matching the web palette tool. Presets: `balanced` (default), `keep_detail`, `clean`, `dither`. Optional overrides: `--smoothness` (`1.0`), `--denoise` (`0.5`), `--detail` (`0.5`), `--color-metric ciede2000|oklab`, `--dither-strength` (`0.28`).

## Normal Maps (`scripts/normal-map.py`)

```bash
python3 <skill-dir>/scripts/normal-map.py sprite.png --output sprite_normal.png
python3 <skill-dir>/scripts/normal-map.py frames/ --output frames_normal/
```

Generates OpenGL tangent-space RGBA normal maps (x right, y up, z toward viewer; flat `(128, 128, 255)` on transparent pixels; invert green for DirectX). Start here for animations and batches; escalate to AI mode (`meowa.py tools normal-map`) only for static hero sprites (`≤512×512`) needing semantic 3D form.

## Interactive and Offline Map Previews (`scripts/map-preview.py`)

```bash
# Loopback server for tiles
python3 <skill-dir>/scripts/map-preview.py \
  --mode isometric --image tile1.png --image tile2.png --columns 8 --rows 6 --lifetime 900

# Dual-grid Pro pair (standard first, diagonal second)
python3 <skill-dir>/scripts/map-preview.py \
  --mode dual-grid-pro --image standard_256.png --image diagonal_256.png --columns 12 --rows 8

# 3-layer side-scrolling directory (or explicit --background/--midground/--foreground/--player-sprite)
python3 <skill-dir>/scripts/map-preview.py \
  --mode side-scrolling --side-scrolling-dir ./outputs/side-layers --zoom 1

# Portable single-file offline HTML (works for ALL 8 modes)
python3 <skill-dir>/scripts/map-preview.py \
  --mode hd-isometric --config preview.json --export-html ./outputs/preview.html
```

Supported modes: `isometric`, `hex`, `hd-isometric`, `hd-hex-isometric`, `dual-grid`, `dual-grid-pro`, `iso-dual-grid`, `side-scrolling`. Use JSON `--config` with `"libraries"` (and optional `"footprint": "2x2"` for tetraploid tiles) or `"side_scrolling"` to inspect multiple sets on one page. Only load user-owned files, downloaded public catalog references, or declared final outputs. (Note: `cliff_tall` 4×7 maps are not 4×4 atlases; preview those in your own tile renderer.)

## Offline VFX & SFX Workshops

- **VFX Workshop:** full command reference, preset inspection, blade-trail JSON schema, and Godot 4 export live in [../vfx/README.md](../vfx/README.md).
- **SFX Workshop:** search/render syntax and licenses live in [../sfx/README.md](../sfx/README.md).
