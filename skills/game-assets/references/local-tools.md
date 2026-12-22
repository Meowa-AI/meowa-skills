# Local Offline Tools (No API Key Required)

All tools in `scripts/`, `vfx/`, and `sfx/` run **100% locally with zero credits, no API key, and no network access**. Verify local dependencies anytime with `python3 <skill-dir>/meowa.py check --offline`. Underscore-prefixed files (`scripts/_png.py`) and `.js` files (`scripts/map-tile-layout.js`) are internal helpers.

## Tool Inventory

| Tool | Entrypoint | Runtime Requirement | Best For |
|---|---|---|---|
| Complex-Pattern Splitting | `python3 <skill-dir>/scripts/split-components.py` | Python 3 stdlib only | Separate non-overlapping shapes on a PNG sheet into cropped PNGs + `final_outputs.json` |
| Reskin Action Strips | `python3 <skill-dir>/scripts/reskin-strips.py` | Python 3 + `Pillow` | Inspect numbered frames and group them into horizontal PNG strips for a [custom action template](../tutorials/frame-animation/custom-reskin-templates.md) |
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

## Reskin Action Strips

```bash
python3 <skill-dir>/scripts/reskin-strips.py spec.json --inspect --output-dir ./inspect
# After reviewing the numbered frames and adding actions to spec.json
python3 <skill-dir>/scripts/reskin-strips.py spec.json --output-dir ./prepared
```

Use a new or empty directory for each run. Inspection and packing reserve the directory while writing and publish the JSON last. If a run is interrupted or the directory is busy, use a fresh directory. Leave any `.reskin-strips` reservation in place.

`--inspect` reads only `sources` and writes `index.json` and numbered preview pages (`preview_001.png`, etc.). Frame numbers start at **1** and continue across sources in order. Inspect these images to identify motion and facing. See the [worked example](../tutorials/frame-animation/custom-reskin-templates.md) for a complete spec.

| Source in `sources[]` (paths relative to spec) | Frame order |
|---|---|
| `{"file":"walk.gif"}` | GIF, animated WebP or APNG playback order. [Split animated grids locally](../tutorials/frame-animation/animation-to-template.md#separate-simultaneous-directions) first. For loose frames, list each PNG, GIF or WebP as a separate source in playback order. |
| `{"file":"sheet.png","cols":4,"rows":2}` | Regular grid, left to right then top to bottom. A horizontal strip uses one row. |
| `{"file":"sheet.png","boxes":[[0,0,32,32],[36,0,32,32]]}` | Irregular sheet, supplied `[x,y,width,height]` boxes in order from the top-left origin. |
| `{"file":"sheet.png","atlas":"sheet.json"}` | JSON atlas `frames` in array or object order, or Meowa `animations[].frames` in playback order. Source canvas offsets are restored. |
| `{"file":"template_manifest.json"}` | Meowa action pack in `actions` order. Each entry specifies `source_image`, `frame_count`, `frameWidth` and `frameHeight`. |

For preparation add `title`, `view_profile` and `actions` to the spec. Each action supplies a meaningful `name`, explicit `facing` and ordered `frames`. Indices can span several sheets. The packer preserves that order and original pixel scale. It centers each frame horizontally and aligns it to the bottom of a transparent cell using the largest width and height in the action. Reuse indices for intentional holds or shared poses. Account for skipped cells in top-level `exclude`.

Preserve source timing by default. Set `fps` for uniform playback or `durations` for per-frame milliseconds. Untimed stills default to 7 fps.

Copy the approved playback setting to each action. Use `"loop": false` for one play and `"loop": true` for repeats. Animated WebP files can carry a repeat count of zero even for one-shot moves. Packing any frames from such a file requires an explicit `loop` on that action. Inspection still works without it. For other inputs, an omitted setting follows the first animated source with a loop setting. With no setting, multi-frame actions loop and single poses play once.

The packer checks [camera and mode](pixel-and-hd-assets.md#authoring-through-the-authenticated-v2-api), requires an explicit direction or `mixed` and rejects obvious placeholders, numbered sheet filenames and duplicate name/facing pairs before writing strips. Check the actual poses for semantic accuracy.

The output is `manifest.json` and one horizontal PNG per action and facing for [`pixel reskin-save`](pixel-and-hd-assets.md#authoring-through-the-authenticated-v2-api). These files form the template for a requested local export. Keep the spec, frame index and inspection pages private.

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
