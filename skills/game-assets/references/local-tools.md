# Local tools

Executable tools live in `scripts/`. Run `python3 <skill-dir>/scripts/<tool>.py --help`; underscore-prefixed files are shared helpers, not commands. Install or update the complete Skill directory so helpers remain available. Local tools do not need an API key or network access.

## Complex-pattern splitting

```bash
python3 <skill-dir>/scripts/split-components.py sheet.png --output-dir components
```

Use for separated irregular assets on a transparent or solid-color background. This reproduces the web complex-pattern splitter: alpha takes precedence when any pixel is translucent; otherwise the median border color identifies exterior background. Enclosed background-colored details remain intact. Connected/touching shapes remain one component; this is not semantic segmentation or fixed-grid SpriteSheet splitting.

Only Python standard-library modules are used. Input must be a static, non-interlaced PNG: 8-bit RGB/RGBA/grayscale/grayscale-alpha, or 1/2/4/8-bit indexed/grayscale. Convert JPEG/WebP, animated or 16-bit/interlaced PNGs to a supported static PNG first using an available image editor. Do not install dependencies automatically or send the image to an API for this tool.

Defaults match the web splitter:

| Option | Default | Meaning |
|---|---|---|
| `--alpha-threshold` | 8 | Keep pixels with alpha greater than this value (0–255) |
| `--background-tolerance` | 8 | Per-channel tolerance around the border color (0–255) |
| `--connectivity` | 8 | Diagonal pixels connect; use 4 for edge adjacency only |
| `--min-component-area` | 16 | Ignore smaller regions (1–100000 pixels) |
| `--padding-px` | 0 | Crop margin, clipped to the source (0–512 pixels) |
| `--no-merge-contained-fragments` | Merging enabled | Disable attaching small islands contained within a larger region's bounding box |
| `--fragment-max-area` | 256 | Largest mergeable island (1–100000 pixels) |
| `--fragment-max-area-ratio` | 0.02 | Island-to-parent area limit (0–1) |

The source is unchanged; output must be a new or empty directory. Limits match the backend: 16,777,216 source pixels, 256 components, 16,777,216 total crop pixels, and 24 MiB of output PNGs. Excess components are omitted with `component_limit_reached` in `warnings`; do not claim a complete split when that warning appears. A size/encoding failure exits nonzero and may leave partial PNGs without a completed manifest; retry in a new directory.

Outputs are `component_001.png`, etc., sorted by descending foreground area, then top and left. `final_outputs.json` lists each final file, its `bbox` (`[x0,y0,x1,y1]`, exclusive right/bottom), dimensions and foreground `pixel_count`, plus canonical parameters and warnings. Place a crop back at `(x0,y0)` to preserve the source layout. The manifest contains no source path, raw responses, masks or intermediate media. Inspect outputs at native size or an integer nearest-neighbor zoom before handing them off.

## Palette recolor

```bash
python3 <skill-dir>/scripts/palette-remap.py sprite.png --palette pico-8 --output sprite_pico8.png
python3 <skill-dir>/scripts/palette-remap.py --list-palettes
```

Maps pixel art onto a fixed game palette, like the web 调色盘 tool (canvas image menu, right-click menu, and the MEOWA Editor panel) and with identical output for the same input, palette, and settings. Use it to unify assets from different sources, or to try a game's look before committing to it. It is free, runs offline, and uses only the Python standard library.

Plain nearest-color mapping turns faint source noise into speckle: two almost identical colors on either side of a palette boundary land on very different palette colors. This tool keeps the quantization error smooth wherever the source is smooth, prefers keeping hue over lightness (CIEDE2000 plus a chroma-loss penalty), and amplifies faint shading so folds survive sparse palettes. Pixels with alpha below 128 become fully transparent; all others become opaque palette colors.

Choose a palette with `--palette <id>` (90 built-in palettes in `assets/game_palettes.json`) or pass `--colors "#000000,#1d2b53,..."` for a custom one. Choose behavior with `--preset`:

| Preset | Use when |
|---|---|
| `balanced` (default) | Most assets: hue first, balanced detail and cleanliness |
| `keep_detail` | Cloth folds, shading lines, and small highlights must survive; accepts a few more scattered pixels |
| `clean` | The tidiest flat color blocks; fine texture is smoothed away |
| `dither` | Imitate gradients with interleaved two-color patterns (retro console look) |

Optional overrides, all starting from the preset: `--smoothness` (0–4, default 1), `--denoise` (0–1, default 0.5), `--detail` (0–1.5, default 0.5), `--color-metric ciede2000|oklab` (hue first or lightness first), and `--dither-strength` (0–1, default 0.28, dither preset only). Change one at a time and compare.

Input must be a static PNG of at most 512×512 pixels with the same format limits as complex-pattern splitting. The output path must not exist. The tool prints JSON with the palette, preset, resolved options, and the number of palette colors used. A 128×128 sprite takes about a second; inspect the result at native size or an integer nearest-neighbor zoom.

## Normal maps

```bash
python3 <skill-dir>/scripts/normal-map.py sprite.png --output sprite_normal.png
```

Makes an OpenGL normal map for one PNG or every PNG in a frame directory, free and offline. Unlike the tools above it needs `numpy`, `scipy`, and `Pillow`. See [normal maps](normal-map.md) for modes, limits, and the AI alternative.
