# Local tools

Executable offline tools live in `scripts/` (plus Node.js 18+ `sfx/` and `vfx/`). Run `python3 <skill-dir>/scripts/<tool>.py --help`. Underscore-prefixed files (such as `_png.py`) are internal helpers. Local tools require no API key or network access.

## Complex-Pattern Splitting (`scripts/split-components.py`)

```bash
python3 skills/game-assets/scripts/split-components.py sheet.png --output-dir ./components
```

Separates disconnected shapes on transparency or a solid border color into individual transparent PNG crops (`component_001.png`, ...) plus placement metadata in `final_outputs.json`. Python standard library only; accepts static, non-interlaced PNGs (8-bit RGB/RGBA/gray/gray-alpha or 1/2/4/8-bit indexed/gray).

| Option | Default | Meaning |
|---|---|---|
| `--alpha-threshold` | `8` | Keep pixels with alpha > value (0–255) |
| `--background-tolerance` | `8` | Per-channel tolerance around median border color |
| `--connectivity` | `8` | `8` (diagonal) or `4` (edge adjacency) |
| `--min-component-area` | `16` | Ignore smaller regions (1–100000 px) |
| `--padding-px` | `0` | Crop margin clipped to source (0–512 px) |
| `--no-merge-contained-fragments` | merging on | Disable attaching tiny enclosed islands |
| `--fragment-max-area` | `256` | Largest mergeable enclosed island |
| `--fragment-max-area-ratio` | `0.02` | Island-to-parent area ratio limit |

Limits: 16,777,216 source pixels, 256 components, 24 MiB total PNGs.

## Palette Recolor (`scripts/palette-remap.py`)

```bash
python3 skills/game-assets/scripts/palette-remap.py --list-palettes
python3 skills/game-assets/scripts/palette-remap.py sprite.png --palette pico-8 --output sprite_pico8.png
```

Maps static PNGs (≤ 512×512) onto any of 90 built-in game palettes (`assets/game_palettes.json`) or custom `--colors "#000000,#1d2b53,..."` using Python stdlib only, matching the web 调色盘 tool. Presets: `balanced` (default), `keep_detail`, `clean`, `dither`. Optional overrides: `--smoothness` (default `1.0`), `--denoise` (`0.5`), `--detail` (`0.5`), `--color-metric ciede2000|oklab`, `--dither-strength` (`0.28`).

## Normal Maps (`scripts/normal-map.py`)

```bash
python3 skills/game-assets/scripts/normal-map.py sprite.png --output sprite_normal.png
python3 skills/game-assets/scripts/normal-map.py frames/ --output frames_normal/
```

Generates free offline OpenGL RGBA normal maps (x right, y up, z toward viewer; flat `(128, 128, 255)` on transparent pixels; invert green for DirectX) for a single PNG or frame directory (requires `numpy`, `scipy`, `Pillow`). Start here for animations and batches; for AI-sculpted static hero assets (≤ 512×512), see `meowa.py tools normal-map` in [Image tools](image-tools.md).

## Interactive & Offline Map Previews (`scripts/map-preview.py`)

```bash
python3 skills/game-assets/scripts/map-preview.py --mode isometric --image tile1.png --image tile2.png
python3 skills/game-assets/scripts/map-preview.py --mode side-scrolling --side-scrolling-dir ./layers --export-html preview.html
```

Supports all 8 map modes (`isometric`, `hex`, `hd-isometric`, `hd-hex-isometric`, `dual-grid`, `dual-grid-pro`, `iso-dual-grid`, `side-scrolling`) in either local loopback HTTP mode or self-contained offline HTML export (`--export-html`). See [Maps, tiles, and textures](maps-tiles-and-textures.md).

## Offline VFX & SFX Workshops

- **VFX Workshop (`vfx/cli.cjs`):** Node.js 18+ local renderer for blade trails, afterimages, flying swords, pixel VFX, sprite sheets, and Godot 4 projects ([vfx/README.md](../vfx/README.md)).
- **SFX Workshop (`sfx/cli.mjs`):** 405 offline synthesized sound effects accessible directly via `meowa.py audio sfx-search` / `meowa.py audio sfx-download` ([sfx/README.md](../sfx/README.md)).
