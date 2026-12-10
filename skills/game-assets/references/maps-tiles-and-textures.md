# Maps, tiles, textures, and map expansion

Use this module for seamless materials, terrain Dual-Grid / Pro / blueprint / platform tilesets, pixel and HD isometric/hex tiles, 3-layer side-scrolling maps, coordinate-grid map expansion, and interactive previews.

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| Search/download official iso & hex tile library | `meowa.py maps tile-library`, `tile-download` | Public dual-origin catalog; required structural start for iso/hex tiles |
| Search/download official 16/32/64px texture library | `meowa.py maps texture-library`, `texture-download` | `16px` is `catalog_only`; `32/64px` feed texture & tileset generation |
| Generate 32/64px seamless texture | `meowa.py maps flat-texture`, `iso-texture` | Square repeatable materials (no 16px generation) |
| Generate flat Dual-Grid / Pro / blueprint / platform tileset | `meowa.py maps flat-tileset` | Supports `dual_grid_15`, `dual_grid_pro`, procedural blueprint, `relief=platform`, full-tile cliff `relief=cliff_tall` |
| Generate isometric Dual-Grid tileset | `meowa.py maps iso-tileset` | 2:1 isometric Dual-Grid 15 atlas |
| Pixel / HD isometric tiles | `meowa.py maps pixel-iso`, `hd-iso` | `standard` (1×1), `tetraploid` (2×2), etc. |
| Pixel / HD hex tiles | `meowa.py maps pixel-hex`, `hd-hex` | `hd-hex` supports `standard` (1×1) and `tetraploid` (2×2) |
| 3-layer side-scrolling parallax maps | `meowa.py maps pixel-side-scrolling`, `hd-side-scrolling` (+ `*-prefabs`) | Aligned foreground, midground, background 16:9 layers |
| Coordinate-grid map expansion | `meowa.py maps expand`, `expand-prompt`, `expand-export` | Cardinal/neighbor tile expansion + PNG / split / Godot 4 export |
| Local interactive & offline HTML preview | `scripts/map-preview.py` | Supports all 8 modes (HTTP loopback default, or `--export-html`) |

## Geometry & Anchor Contracts (Never Crop or Resize Generated Tiles)

- **Pixel Isometric:** Base diamond `128×64`; axis center offsets `(64, 32)` and `(-64, 32)`. `tetraploid` covers `2×2` (`256×128`). Use nearest-neighbor integer zoom.
- **Pixel Hex Isometric:** 64px hex side; same-row center stride `127` (`2×64−1`); downward diagonal offsets `(64, 64)` and `(-63, 64)`.
- **HD Isometric:** Unscaled top face `744×372` (`372` side, `119` height), normalized by the map editor to `128×64` display cells with smooth draw scale `128 / min(image_width, 744)` (`128 / min(image_width / 2, 744)` for `2×2` `tetraploid`).
- **HD Hex Isometric:** Unscaled 300px side (`599` same-row stride, `(300, 354)` / `(-299, 354)` downward offsets), displayed smoothly at `0.25×` (`149.75` row stride, `(75, 88.5)` / `(-74.75, 88.5)` downward). Footprint is strictly from generation mode (`standard = 1×1`, `tetraploid = 2×2`), never inferred from outer PNG size.
- **Coordinate helper:** [scripts/map-tile-layout.js](../scripts/map-tile-layout.js) exposes the exact pixel and HD center and scale functions.

## Interactive & Offline Map Preview (`scripts/map-preview.py`)

Supports all 8 modes (`isometric`, `hex`, `hd-isometric`, `hd-hex-isometric`, `dual-grid`, `dual-grid-pro`, `iso-dual-grid`, `side-scrolling`) in both local loopback HTTP mode (default) and self-contained offline HTML export (`--export-html`):

```bash
# Loopback server for tiles
python3 skills/game-assets/scripts/map-preview.py \
  --mode isometric --image tile1.png --image tile2.png --columns 8 --rows 6 --lifetime 900

# Loopback server for Dual-grid Pro pair (standard first, diagonal second)
python3 skills/game-assets/scripts/map-preview.py \
  --mode dual-grid-pro --image standard_256.png --image diagonal_256.png --columns 12 --rows 8

# Loopback server for 3-layer side-scrolling
python3 skills/game-assets/scripts/map-preview.py \
  --mode side-scrolling --side-scrolling-dir ./outputs/side-layers --zoom 1

# Portable offline single-file HTML (works for ALL 8 modes, including HD & side-scrolling)
python3 skills/game-assets/scripts/map-preview.py \
  --mode hd-isometric --config preview.json --export-html ./outputs/preview.html
```

Use JSON `--config` with `"libraries"` (and optional `"footprint": "2x2"` for tetraploid tiles) or `"side_scrolling"` to review multiple map systems in one page. Only load user-owned files, downloaded public catalog references, or declared final outputs.

## Official Tile & Texture Libraries

```bash
python3 skills/game-assets/meowa.py maps tile-library --q "grassland" --limit 12
python3 skills/game-assets/meowa.py maps tile-download --preset-id <id> --output-dir ./refs/tiles

python3 skills/game-assets/meowa.py maps texture-library --tile-size 64 --q "grass" --limit 12
python3 skills/game-assets/meowa.py maps texture-download --id <texture_id> --output-dir ./refs/textures
```

Downloaded catalog items are **inputs**, never generated deliverables.

## Seamless Textures & Terrain Tilesets

```bash
# Flat 32/64px seamless texture (16px generation is not supported)
python3 skills/game-assets/meowa.py maps flat-texture \
  --tile-size 64 --prompt "Weathered blue-gray dungeon flagstones with sparse moss" \
  --self-loop --output-dir ./outputs/flagstone

# Isometric 2:1 seamless texture
python3 skills/game-assets/meowa.py maps iso-texture \
  --prompt "Warm sandstone blocks" --ref ./material.png --self-loop --output-dir ./outputs/iso-sand

# Flat Dual-Grid tileset (32/64px; supports dual_grid_15, dual_grid_pro, procedural blueprint & relief=platform)
python3 skills/game-assets/meowa.py maps flat-tileset \
  --tile-size 64 --template dual_grid_15 --terrain-mode dual \
  --foreground-texture ./grass-64.png --background-texture ./water-64.png \
  --prompt "Background is water; foreground is grass." --output-dir ./outputs/grass-water

# Dual-grid Pro matched pair (returns standard then diagonal 256x256 atlases)
python3 skills/game-assets/meowa.py maps flat-tileset \
  --tile-size 64 --template dual_grid_pro --terrain-mode dual \
  --foreground-texture ./grass-64.png --background-texture ./water-64.png \
  --output-dir ./outputs/grass-water-pro

# Side-view platform / blueprint relief tileset
python3 skills/game-assets/meowa.py maps flat-tileset \
  --tile-size 64 --terrain-mode single --single-terrain-region foreground \
  --foreground-texture ./stone-64.png --relief platform \
  --platform-bottom-description "hanging moss and carved stone underside" \
  --platform-side-description "weathered brick side edge" \
  --remove-bg standard --output-dir ./outputs/platform-tiles

# Full-tile cliff (dual terrain only; returns one 4x7 map of 27 tiles, not a 4x4 atlas)
python3 skills/game-assets/meowa.py maps flat-tileset \
  --tile-size 64 --terrain-mode dual --relief cliff_tall \
  --foreground-texture ./grass-64.png --background-texture ./dirt-64.png \
  --cliff-description "layered brown rock" --output-dir ./outputs/grass-cliff

# Isometric Dual-Grid tileset
python3 skills/game-assets/meowa.py maps iso-tileset \
  --prompt "Volcanic basalt terrain with glowing red cracks" \
  --terrain-mode single --single-terrain-region foreground --remove-bg standard \
  --output-dir ./outputs/iso-volcano
```

- Blueprint square reference textures may have any side dividing `--tile-size` (`8/16/32/64px`) without downsampling.
- Keep Dual-Grid prompts minimal (`Background is dirt; foreground is grass.`); textures supply the visual contract.
- Treat `dual_grid_pro` standard + diagonal atlases as one terrain skin sharing the same 4-bit Dual-Grid neighbor key.

### Full-tile cliff (`relief=cliff_tall`)

`--relief cliff` keeps the plateau wall inside the 16-tile Dual-Grid atlas. `cliff_tall` draws a wall exactly one tile tall below every plateau edge, which needs 27 tiles. It requires `--terrain-mode dual` and the 32px or 64px `dual_grid_15` template; other combinations are rejected at submit time. The price matches a standard dual tileset. Shape options (seed, waviness, roughness, diagonal connection, transition strength) have no effect; `--cliff-color` and `--cliff-description` still apply.

The output is the generated 4×7 map itself: `256×448` at 64px or `128×224` at 32px. Cut it into tiles of `--tile-size`; never resize it. Use the same Dual-Grid placement as other atlases: painted cells are vertices, and each display tile sits between four vertices, offset by half a tile. Each vertex takes one of three values:

- `U` (plateau top): the cell is painted. An unpainted cell with painted cells directly above and below also counts as `U`, because the map has no tile for a wall directly above another plateau.
- `T` (wall): the cell directly above is `U`.
- `L` (low ground): everything else.

A tile's key is its corners in `TL TR BL BR` order, for example `LUUT`. Skip `LLLL` when the low ground is drawn as a separate layer. The wall-foot keys `TULU` and `UTUL` have a `_round` variant. Use it when the tile directly above has two plateaus touching diagonally, meaning that tile's top-left equals its bottom-right, its top-right equals its bottom-left, and the two pairs differ.

The cell of each key in the map is fixed (`x,y` = column, row). Where a key appears twice, either cell works.

| Row | x=0 | x=1 | x=2 | x=3 |
|---|---|---|---|---|
| 0 | `LLLU` | `LLUU` | `LLUL` | `LLLU` |
| 1 | `LULU` | `UUUU` | `ULUU` | `LUUT` |
| 2 | `LUUT` | `UUTU` | `UUUT` | `UTTL` |
| 3 | `UTUL_round` | `TULU` | `UTUL` | `TLLU` |
| 4 | `ULTU` | `LUUU` | `ULUL` | `LULT` |
| 5 | `TULT` | `UUTT` | `ULTL` | `LTLL` |
| 6 | `LTUL` | `TTLL` | `TLLL` | `LLLL` |

`TULU_round` is not in the map. Assemble it from half-tile quadrants: the top-left quadrant comes from `TLLU` (3,3); the top-right, bottom-left and bottom-right quadrants come from `TULU` (1,3). The local `map-preview.py` Dual-Grid modes expect a 4×4 atlas; preview `cliff_tall` output in your own tile renderer.

## Isometric & Hex Map Tiles

Always start from downloaded `maps tile-library` references (or `--preset-id` directly on `hd-iso` / `hd-hex`):

```bash
python3 skills/game-assets/meowa.py maps pixel-iso \
  --prompt "Mossy stone dungeon floor tile with matching wall edges" \
  --mode standard --remove-bg standard --ref ./ref1.png --ref ./ref2.png --output-dir ./outputs/pixel-iso

python3 skills/game-assets/meowa.py maps pixel-hex \
  --prompt "Desert oasis hex tile with palms and a blue pool" \
  --mode standard --remove-bg standard --ref ./ref1.png --ref ./ref2.png --output-dir ./outputs/pixel-hex

python3 skills/game-assets/meowa.py maps hd-iso \
  --prompt "Sunlit medieval plaza cobblestone tile" --mode standard --preset-id <id> --output-dir ./outputs/hd-iso

python3 skills/game-assets/meowa.py maps hd-hex \
  --prompt "Alpine pine forest hex tile" --mode standard --preset-id <id> --output-dir ./outputs/hd-hex
```

Reference count contracts:
- `pixel-iso`: `standard` = 2 refs; `edit` = 1; `tetraploid` = 1 large (>200px) or 3 small (≤200px); `road` = 2; `wall` = 1.
- `pixel-hex`: `standard` = 2; `edit` = 1; `tetraploid` = 1 medium (257–360px) or 2–4 small (≤256px); `heptaploid` = 1 large (>360px) or 2–7 small (≤256px).
- `hd-iso` / `hd-hex`: `tetraploid` uses 2–4 refs (`hd-iso`) or 1–4 refs (`hd-hex`).

## Side-Scrolling Parallax Maps

```bash
python3 skills/game-assets/meowa.py maps pixel-side-scrolling \
  --midground "Enchanted forest paths and playable platforms" \
  --background "Layered blue mountains and dawn sky" \
  --foreground "Dark leafy silhouettes along the bottom edge" \
  --remove-bg standard --loop-midground --loop-background --loop-foreground \
  --output-dir ./outputs/pixel-side

python3 skills/game-assets/meowa.py maps hd-side-scrolling \
  --midground "Coastal village path with shops and stairs" \
  --background "Ocean cliffs, distant islands, and soft clouds" \
  --foreground "Flowers, fence silhouettes, and rocks along the bottom" \
  --art-style 2d_hd --loop-midground --loop-background --loop-foreground \
  --output-dir ./outputs/hd-side
```

Inspect prefabs with `maps pixel-side-scrolling-prefabs` / `maps hd-side-scrolling-prefabs`. Supported HD `--art-style`: `2d_hd`, `2d_cartoon`, `2d_ink`, `clay`, `low_poly_3d`, `steampunk`, `anime_hd`.

## Coordinate-Grid Map Expansion

```bash
# Optional prompt rewrite for target direction
python3 skills/game-assets/meowa.py maps expand-prompt \
  --source ./center.png --prompt "Continue the cobblestone road" \
  --direction right --style-mode hd --view top-down-60

# Expand one coordinate tile (-16..16) from neighbor(s) or center --source
# Supported --model: nano-banana (default), nano-banana-3 (early-access price, same credits as nano-banana), image-2.5
python3 skills/game-assets/meowa.py maps expand \
  --target-coord 0,1 --neighbor-left ./center.png \
  --prompt "Continue the cobblestone road toward a market square" \
  --style-mode hd --resolution 1K --aspect-ratio auto --view top-down-60 \
  --model nano-banana --quality detailed --overlap-percent 20 --feather-percent 10 \
  --output-dir ./outputs/expand-0-1

# Export assembled PNG, split ZIP, or Godot 4 project ZIP
python3 skills/game-assets/meowa.py maps expand-export \
  --tiles-json @tiles.json --aspect-ratio 1:1 --export-kind godot --out ./outputs/map-godot.zip
```

## Validate

Never crop or scale generated iso/hex tiles; verify seams by repeating textures and side-scrolling layers; preview pixel maps at integer zoom and HD maps with smooth sampling; deliver only files listed in `final_outputs.json`.
