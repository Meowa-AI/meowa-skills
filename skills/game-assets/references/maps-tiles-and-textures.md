# Maps, Tiles, Textures, and Map Expansion

Use `python3 <skill-dir>/meowa.py maps <action>` for map expansion, 3-layer side-scrolling maps, official tile/texture libraries, seamless materials, and structured tilesets. Use `--quote` before submitting to check live credit pricing.

## Choosing a Map Production Strategy (Start Here)

**Do not start newcomers with manual tileset/texture hand-assembly** unless your game explicitly needs a grid tilemap editor or autotiling. For most games, modern direct-scene and expansion workflows look much better and ship much faster:

| Game Type | Recommended Approach | CLI / Tools |
|---|---|---|
| **Vampire-Survivors / Arena large tiled map** | Generate 1 crisp top-down base map → seamlessly expand outward in all directions | `image generate` / `pixel general` → **`maps expand`** (`--model nano-banana-3` or `nano-banana`) |
| **Side-scrolling platformer / runner** | Generate 1 side-scrolling scene → expand horizontally (`maps expand`); for endless looping, add horizontal **`tools seamless-loop --direction horizontal`** (or use 3-layer `maps pixel-side-scrolling` / `hd-side-scrolling`). *Note: Meowa's **Web Map Workbench** also supports drawing exact custom layouts to generate side-scrolling maps (Web-only; interactive layout drawing is not exposed in CLI yet).* | `maps expand`, `tools seamless-loop`, `maps *-side-scrolling` |
| **Seamless top-down or isometric pixel RPG map** | Generate a crisp 2K pixel RPG scene directly from the 6 dual-perspective map templates (`map_fantasy`, `map_oriental`, `map_modern_cyber`, `map_wasteland_city`, `map_dark_dungeon`, `map_tropical_island`) → optionally expand (`maps expand`) or split buildings/props into movable layers (`tools layer-split`) | **`pixel template-generate --template map_* --direction topdown\|isometric`** → `maps expand` / `tools layer-split` ([pixel-and-hd-assets.md](pixel-and-hd-assets.md), [map-layer-split.md](../tutorials/layer-split/map-layer-split.md)) |
| **Map beautification & consistent scene asset library (Pixel or HD)** | Capture a real semi-open in-game scene as a style/scale anchor → populate open ground with matching buildings, trees, foliage, and props → split & slice into clean transparent PNGs | **`tools edit`** → **`tools layer-split`** + `scripts/split-components.py` ([map-beautification-and-asset-consistency.md](../tutorials/maps/map-beautification-and-asset-consistency.md)) |
| **HD-2D** *(great for newcomers)* | Build or code the 3D terrain directly in **Blender** (or your 3D engine — freely tweakable in code), place Meowa pixel/HD 2D characters & props on top, and enable camera **Depth of Field (DOF)** | Blender / Godot 3D terrain + Meowa 2D characters & animations |
| **2.5D belt-scroller / beat-'em-up diorama** | Generate a large ground playfield + **`maps expand`**, then separately generate distant backdrops and foreground/interactive objects to layer on top | `maps expand` + separate prop/backdrop generation |
| **Grid-based strategy / strict autotiling tilemap** | Use the structured tile/texture/tileset commands below (Dual-Grid, iso, hex) | `maps tile-library`, `texture-library`, `flat-tileset`, `pixel-iso`, etc. |

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| Dual-perspective 2K pixel RPG maps | `pixel template-generate --template map_*` | 6 themes (`map_fantasy`, `map_oriental`, `map_modern_cyber`, `map_wasteland_city`, `map_dark_dungeon`, `map_tropical_island`); `--direction topdown` (`512×456`) or `isometric` (`512×464`), 20 credits |
| Official iso & hex tile library | `maps tile-library`, `tile-download` | Public dual-origin catalog; required structural start for iso/hex tiles |
| Official 16/32/64px texture library | `maps texture-library`, `texture-download` | `16px` is `catalog_only`; `32/64px` feed texture & tileset generation |
| 32/64px seamless texture | `maps flat-texture`, `iso-texture` | Square repeatable materials (no 16px generation) |
| Flat Dual-Grid / blueprint / platform / cliff tileset | `maps flat-tileset` | `dual_grid_15` (`dual_grid_15_32px` at 32px), `dual_grid_pro`, `relief=flat\|raised\|sunken\|cliff\|cliff_tall\|platform` |
| Isometric Dual-Grid tileset | `maps iso-tileset` | 2:1 isometric Dual-Grid 15 atlas |
| Pixel / HD isometric tiles | `maps pixel-iso`, `hd-iso` | `pixel-iso`: `standard\|edit\|tetraploid\|road\|wall`; `hd-iso`: `standard\|tetraploid\|style_quad` |
| Pixel / HD hex tiles | `maps pixel-hex`, `hd-hex` | `pixel-hex`: `standard\|edit\|tetraploid\|heptaploid`; `hd-hex`: `standard\|tetraploid` |
| 3-layer side-scrolling parallax maps | `maps pixel-side-scrolling`, `hd-side-scrolling` (+ `*-prefabs`) | Full, preview, single-layer, or `post_only` 16:9 parallax layers |
| Coordinate-grid map expansion & export | `maps expand-prompt`, `expand`, `expand-export` | Neighbor tile expansion + assembled PNG / split ZIP / Godot 4 ZIP export |
| Local interactive & offline HTML preview | `scripts/map-preview.py` | All 8 map modes (loopback HTTP server or `--export-html`) |

## Geometry & Anchor Contracts (Never Crop or Resize Generated Tiles)

- **Pixel Isometric:** Base diamond `128×64`; axis center offsets `(64, 32)` and `(-64, 32)`. `tetraploid` covers `2×2` (`256×128`). Use nearest-neighbor integer zoom.
- **Pixel Hex Isometric:** 64px hex side; same-row center stride `127` (`2×64−1`); downward diagonal offsets `(64, 64)` and `(-63, 64)`.
- **HD Isometric:** Unscaled top face `744×372` (`372` side, `119` height), normalized by the map editor to `128×64` display cells with smooth draw scale `128 / min(image_width, 744)` (`128 / min(image_width / 2, 744)` for `2×2` `tetraploid`).
- **HD Hex Isometric:** Unscaled 300px side (`599` same-row stride, `(300, 354)` / `(-299, 354)` downward offsets), displayed smoothly at `0.25×` (`149.75` row stride, `(75, 88.5)` / `(-74.75, 88.5)` downward). Take footprint strictly from generation mode (`standard = 1×1`, `tetraploid = 2×2`), never from outer PNG dimensions.
- **Layout reference:** [../scripts/map-tile-layout.js](../scripts/map-tile-layout.js) exposes exact pixel/HD center and scale functions; [../assets/map-tile-layout-demo.html](../assets/map-tile-layout-demo.html) demonstrates layout geometry.

## Official Tile & Texture Libraries

```bash
python3 <skill-dir>/meowa.py maps tile-library --q "grassland" --limit 12
python3 <skill-dir>/meowa.py maps tile-download --preset-id <id> --output-dir ./refs/tiles

python3 <skill-dir>/meowa.py maps texture-library --tile-size 64 --q "grass" --limit 12
python3 <skill-dir>/meowa.py maps texture-download --id <texture_id> --output-dir ./refs/textures
```

Downloaded catalog items are **inputs**, never generated deliverables.

## Seamless Textures & Terrain Tilesets

```bash
# Flat 32/64px seamless texture (16px generation unsupported)
python3 <skill-dir>/meowa.py maps flat-texture \
  --tile-size 64 --prompt "Weathered blue-gray dungeon flagstones with sparse moss" \
  --self-loop --output-dir ./outputs/flagstone

# Isometric 2:1 seamless texture
python3 <skill-dir>/meowa.py maps iso-texture \
  --prompt "Warm sandstone blocks" --ref ./material.png --self-loop --output-dir ./outputs/iso-sand

# Flat Dual-Grid tileset (32px auto-selects dual_grid_15_32px when --template is omitted)
python3 <skill-dir>/meowa.py maps flat-tileset \
  --tile-size 64 --template dual_grid_15 --terrain-mode dual \
  --foreground-texture ./grass-64.png --background-texture ./water-64.png \
  --prompt "Background is water; foreground is grass." --output-dir ./outputs/grass-water

# Dual-grid Pro matched pair (returns standard then diagonal 256x256 atlases)
python3 <skill-dir>/meowa.py maps flat-tileset \
  --tile-size 64 --template dual_grid_pro --terrain-mode dual \
  --foreground-texture ./grass-64.png --background-texture ./water-64.png \
  --output-dir ./outputs/grass-water-pro

# Side-view platform relief tileset
python3 <skill-dir>/meowa.py maps flat-tileset \
  --tile-size 64 --terrain-mode single --single-terrain-region foreground \
  --foreground-texture ./stone-64.png --relief platform \
  --platform-bottom-description "hanging moss and carved stone underside" \
  --platform-side-description "weathered brick side edge" \
  --remove-bg standard --output-dir ./outputs/platform-tiles

# Full-tile cliff (dual terrain only; returns one 4x7 map of 27 tiles — see cliff-tall-tileset.md for the tile key table)
python3 <skill-dir>/meowa.py maps flat-tileset \
  --tile-size 64 --terrain-mode dual --relief cliff_tall \
  --foreground-texture ./grass-64.png --background-texture ./dirt-64.png \
  --cliff-description "layered brown rock" --output-dir ./outputs/grass-cliff

# Isometric Dual-Grid tileset
python3 <skill-dir>/meowa.py maps iso-tileset \
  --prompt "Volcanic basalt terrain with glowing red cracks" \
  --terrain-mode single --single-terrain-region foreground --remove-bg standard \
  --output-dir ./outputs/iso-volcano
```

- **Textures & blueprint shapes:** blueprint reference textures may have any square side dividing `--tile-size` (`8/16/32/64px`) without downsampling. `flat-tileset` supports `--relief flat|raised|sunken|cliff|cliff_tall|platform`, procedural shape controls (`--roundness`, `--chamfer`, `--waviness`, `--roughness`, `--shape-seed`, `--connect-diagonals`), and `--transition-strength`/`--transition-color`/`--transition-description`/`--wall-foot`/`--cliff-color`/`--cliff-description`.
- Keep Dual-Grid prompts minimal (`Background is dirt; foreground is grass.`); textures carry the visual contract.
- Treat `dual_grid_pro` standard + diagonal atlases as one terrain skin sharing the same 4-bit Dual-Grid neighbor key.
- For **`--relief cliff_tall`** 4×7 tile-key coordinates (`U/T/L` vertices and `TULU_round` assembly), read [cliff-tall-tileset.md](cliff-tall-tileset.md).

## Isometric & Hex Map Tiles

Always start from downloaded `maps tile-library` references (or `--preset-id` directly on `hd-iso` / `hd-hex`):

```bash
python3 <skill-dir>/meowa.py maps pixel-iso \
  --prompt "Mossy stone dungeon floor tile with matching wall edges" \
  --mode standard --remove-bg standard --ref ./ref1.png --ref ./ref2.png --output-dir ./outputs/pixel-iso

python3 <skill-dir>/meowa.py maps pixel-hex \
  --prompt "Desert oasis hex tile with palms and a blue pool" \
  --mode standard --remove-bg standard --ref ./ref1.png --ref ./ref2.png --output-dir ./outputs/pixel-hex

python3 <skill-dir>/meowa.py maps hd-iso \
  --prompt "Sunlit medieval plaza cobblestone tile" --mode standard --preset-id <id> --output-dir ./outputs/hd-iso

python3 <skill-dir>/meowa.py maps hd-hex \
  --prompt "Alpine pine forest hex tile" --mode standard --preset-id <id> --output-dir ./outputs/hd-hex
```

- **Reference count contracts:**
  - `pixel-iso`: `standard` = 2 refs; `edit` = 1; `tetraploid` = 1 large (`>200px`) or 3 small (`≤200px`); `road` = 2 (optional `--road-template`, `--road-width`); `wall` = 1.
  - `pixel-hex`: `standard` = 2; `edit` = 1; `tetraploid` = 1 medium (`257–360px`) or 2–4 small (`≤256px`); `heptaploid` = 1 large (`>360px`) or 2–7 small (`≤256px`).
  - `hd-iso` / `hd-hex`: `tetraploid` uses 2–4 refs (`hd-iso`) or 1–4 refs (`hd-hex`).
- **`hd-iso --mode style_quad`:** generates a 4-cell style sheet using `--style-name`, `--style-description`, `--top-left`, `--top-right`, `--bottom-left`, and `--bottom-right`.

## Side-Scrolling Parallax Maps

```bash
python3 <skill-dir>/meowa.py maps pixel-side-scrolling \
  --midground "Enchanted forest paths and playable platforms" \
  --background "Layered blue mountains and dawn sky" \
  --foreground "Dark leafy silhouettes along the bottom edge" \
  --remove-bg standard --loop-midground --loop-background --loop-foreground \
  --output-dir ./outputs/pixel-side

python3 <skill-dir>/meowa.py maps hd-side-scrolling \
  --midground "Coastal village path with shops and stairs" \
  --background "Ocean cliffs, distant islands, and soft clouds" \
  --foreground "Flowers, fence silhouettes, and rocks along the bottom" \
  --art-style 2d_hd --loop-midground --loop-background --loop-foreground \
  --output-dir ./outputs/hd-side
```

- **Prefabs & styles:** inspect prefabs with `maps pixel-side-scrolling-prefabs` / `maps hd-side-scrolling-prefabs`. HD `--art-style`: `2d_hd` (default), `2d_cartoon`, `2d_ink`, `clay`, `low_poly_3d`, `steampunk`, `anime_hd` (or `--custom-art-style`). Pixel options: `--bg-color gray_screen|white|green_screen`, `--remove-bg standard|advanced`, `--pixel-size N` (for `post_only`).
- **Modes & per-layer control:** `--mode preview|full|post_only`. When `--mode` is omitted, CLI derives `full` if all 3 `--loop-*` flags are set, `post_only` if `--loop-only` is set, and `preview` otherwise. Regenerate specific layers with repeatable `--target-layer midground|background|foreground` (or `--only-mid-depth`) and supply existing layer PNGs via `--background-layer-file` / `--midground-layer-file` / `--foreground-layer-file` (or `--source`, `--layers-json`, `--layer-sources-json`, `--postprocess-json`).

## Coordinate-Grid Map Expansion

```bash
# Optional prompt rewrite for target direction
python3 <skill-dir>/meowa.py maps expand-prompt \
  --source ./center.png --prompt "Continue the cobblestone road" \
  --direction right --style-mode hd --view top-down-60

# Expand one coordinate tile (-16..16) from neighbor(s) or center --source
python3 <skill-dir>/meowa.py maps expand \
  --target-coord 0,1 --neighbor-left ./center.png \
  --prompt "Continue the cobblestone road toward a market square" \
  --style-mode hd --resolution 1K --aspect-ratio auto --view top-down-60 \
  --model nano-banana --quality detailed --overlap-percent 20 --feather-percent 10 \
  --output-dir ./outputs/expand-0-1

# Export assembled PNG, split ZIP, or Godot 4 project ZIP
python3 <skill-dir>/meowa.py maps expand-export \
  --tiles-json @tiles.json --aspect-ratio 1:1 --export-kind godot --out ./outputs/map-godot.zip
```

- Supported `--model`: `nano-banana` (default), `nano-banana-3`, `image-2.5`. Supported `--view`: `top-down-60` (default), `top-down-90`, `isometric`, `side-view`.
- On `expand-export`, `--aspect-ratio auto` is supported **only** for `--style-mode pixel --model nano-banana-3` projects; all other modes require an explicit ratio (`16:9|9:16|4:3|3:4|1:1`).

## Interactive & Offline Map Preview (`scripts/map-preview.py`)

Preview tiles, Dual-Grid atlases, or 3-layer side-scrolling maps locally across all 8 modes (`isometric`, `hex`, `hd-isometric`, `hd-hex-isometric`, `dual-grid`, `dual-grid-pro`, `iso-dual-grid`, `side-scrolling`) via loopback HTTP or `--export-html <file.html>` — see [local-tools.md](local-tools.md#interactive-and-offline-map-previews-scriptsmap-previewpy).

## Validate

Never crop or scale generated iso/hex tiles; verify seams by repeating textures and side-scrolling layers; preview pixel maps at integer nearest-neighbor zoom and HD maps with smooth sampling; deliver only files listed in `final_outputs.json`.
