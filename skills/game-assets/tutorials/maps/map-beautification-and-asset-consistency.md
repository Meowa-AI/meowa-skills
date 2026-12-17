# Map Beautification & Scene Asset Consistency Guide

> **Scope / Primitives / Deliverables:** Use when you have a semi-open in-game scene screenshot and need map beautification or style-, scale-, and perspective-consistent transparent scene assets (buildings, trees, foliage, props). Chains `tools edit`, `tools layer-split`, and `scripts/split-components.py` (plus optional `pixel pixelate` and `scripts/palette-remap.py` in pixel mode). Delivers an organized directory of transparent PNG assets, a coordinate manifest, and before/after previews. If you have no base scene yet, generate one first via [Maps, Tiles & Textures](../../references/maps-tiles-and-textures.md).

Generating buildings, trees, or props in isolation and dropping them onto a map easily causes style drift, scale mismatch, uneven outlines, and broken perspective. Instead, **use an actual semi-open in-game screenshot as a style-and-scale anchor canvas**: paint new objects directly onto open ground, then split and extract them as transparent assets. This locks art style, lighting, perspective, and texel density across both **single-category batch pulls** (e.g., a batch of trees, bushes, or buildings on the same anchor) and **mixed scene beautification + full asset harvesting**.

> See [../layer-split/map-layer-split.md](../layer-split/map-layer-split.md) for layer grouping rules, [../pixel-game-guide.md](../pixel-game-guide.md) for pixel sizing and engine setup, and [../../references/image-tools.md](../../references/image-tools.md) / [../../references/pixel-and-hd-assets.md](../../references/pixel-and-hd-assets.md) for full CLI flags.

---

## 1. Pixel Map Beautification & Asset Consistency (Core Workflow)

### Step 1: Prepare the Scene Screenshot

Source quality caps every downstream asset's pixel grid and style fidelity:

1. **Disable post-processing and screen lighting:** Turn off bloom, dynamic shadows, color grading, global fog, and anti-aliasing before capture so translucent halos and soft shadows do not pollute the source.
2. **Capture native 1× perfect pixels (no scaling):** Export an unscaled 1:1 PNG directly from the game engine, render script, or offline framebuffer — avoid manual screen grabs that introduce bilinear blur.
   - **Pseudo-pixel rule:** If the input is already upscaled or blurred, **run `meowa.py pixel pixelate` first and get user review approval before continuing** — pixelation is not 100% lossless on badly degraded sources.
3. **Balance density and include same-category anchors:**
   - **Not too empty:** Keep enough representative scene landmarks to anchor palette, lighting, proportions, and 1px outlines; **include extra samples of whichever category you want more of** (more existing plants when generating plants; same for trees, buildings, furniture, or props).
   - **Not too crowded:** Leave contiguous open ground/grass so new objects do not crowd existing landmarks or overlap.
4. **Canvas dimensions and resolution tier:**
   - Prefer edge lengths that are **multiples of 32** (`128`, `256`, `512`) for clean grid alignment.
   - Keep total pixel area (`W × H`) **`≤512²`** and default to **`--resolution 2K`** for stability; use `--resolution 1K` only when total area is **`<256²`**.
   - **`1:1` canvases (`256×256`, `512×512`)** perform best; other aspect ratios also work when the scene requires them.
5. **Always use pixel-mode editing:** Use `meowa.py tools edit --style-mode pixel --remove-bg none --strict` (prefer `--model nano-banana-3`). **Never use `image generate` or `--style-mode hd`** on pixel scenes, or 1px grids and alignment will break.

### Step 2: Paint New Assets Directly on the Anchor Canvas

Pass the native 1× screenshot to `tools edit` to populate open ground:

- **Target open areas explicitly:** Either pass `--region-markup @markup.json` to mark allowed empty zones, or state in `--prompt` to preserve all existing anchor buildings, trees, and terrain pixel-for-pixel while adding new assets only on empty ground.
- **Lock camera perspective in the prompt:**
  - **Orthographic top-down 2D RPG (e.g., Stardew Valley / classic JRPG):** Require strict front-facing horizontal orthographic top-down alignment (all roofs, facades, fences, wells, tables, and steles aligned horizontally; **no 45° skew or isometric rotation**).
  - **Isometric (2:1):** Lock 2:1 isometric projection and align all walls/props along the existing diamond grid axes.
  - **Side-scrolling:** Lock flat side-view elevation with every base seated on the existing horizontal ground plane.
- **Control density and require clear gaps:** Do not overcrowd a single pass; instruct the model to **leave clear empty space between every new object and between new and existing landmarks (no touching or overlapping)** to minimize cleanup.
- **Pick batch mode:**
  - **Category-focused batch pulls:** Reuse the same anchor screenshot across passes to farm dedicated batches of trees, foliage, props, or buildings.
  - **Mixed scene beautification:** Populate a cohesive mix of elements in one pass to beautify the map and harvest the entire set together.

Example command:

```bash
python3 <skill-dir>/meowa.py tools edit \
  --source ./scene_1x.png \
  --style-mode pixel --model nano-banana-3 --resolution 2K \
  --remove-bg none --strict \
  --prompt "Keep all existing buildings, trees, and terrain untouched. Strictly match the source art style, lighting, texel density, 1px dark outlines, and front-facing horizontal orthographic top-down perspective (all roofs, facades, fences, wells, tables, and steles face straight forward horizontally; no 45-degree skew or isometric rotation). Add matching buildings, trees, and small props only on the open grass, leaving clear empty gaps between all new and existing objects with zero overlap." \
  --output-dir ./outputs/scene-beautified
```

### Step 3: Extract Assets (`tools layer-split` + Local Component Slicing)

After visually approving Step 2, extract new foreground categories via `meowa.py tools layer-split --style-mode pixel` (matching resolution), then slice each layer into standalone transparent PNGs + coordinates (`components[].bbox` in `final_outputs.json`) via free offline `scripts/split-components.py --min-component-area 1`:

```bash
# 1. Cloud layer split (--source uses Step 2 outputs[0].path, typically 01_primary.png)
python3 <skill-dir>/meowa.py tools layer-split \
  --source ./outputs/scene-beautified/<job_dir>/01_primary.png \
  --layers @new_assets_layers.json \
  --style-mode pixel --resolution 2K \
  --output-dir ./outputs/scene-layers

# 2. Free local connected-component slicing (per layer in final_outputs.json)
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/01_output_0.png" \
  --min-component-area 1 --output-dir ./outputs/assets/category_a
```

**Practical tips** (full layer-splitting rules in [Map Layer Split](../layer-split/map-layer-split.md)):

- **Skip the background & group non-overlapping items:** When extracting only new objects without redrawing terrain, set `z_index: 0` to `"role": "foreground"`. Combine non-touching objects of the same category into one foreground layer.
- **Derive `marks` from the `--strict` pixel diff:** Because `--strict` preserves untouched areas pixel-for-pixel, diffing the beautified scene against the original 1× screenshot gives exact normalized `[0, 1]` `rect` boxes for new objects — feed them into `marks` so existing anchor landmarks are not re-extracted.
- **Separate touching neighbors across layers:** If two new items slightly touch (e.g., canopy grazing a roof, bamboo touching a fence), place them in separate foreground layers in `layers.json`.

### Step 4: Post-Processing, Palette Unification & Delivery

1. **Inspect at integer nearest-neighbor zoom & clean up:**
   - Review every asset at **`≥1×` integer nearest-neighbor zoom** (`2×`/`3×`/`4×`, `NEAREST` / `image-rendering: pixelated`) for cross-layer bleed, stray edge pixels, broken 1px outlines, duplicated old anchors, or alpha residue, and verify `bbox` overlay alignment back onto the scene.
   - Fix minor artifacts (specks, jaggies, 1px outline gaps, minor edge contact) locally via script or pixel touch-ups, then re-inspect at zoom.
   - When local touch-ups are applied, **deliver both `raw` (original cloud split) and `refined`** by default for comparison (or only the best verified version if the user asked for a single turnkey delivery).
2. **Batch palette unification (optional, strongly recommended for long-term projects):**
   Remap all extracted assets to the locked built-in palette or `<project-root>/pixel-spec/palette.txt` via free offline `scripts/palette-remap.py`:
   ```bash
   # Built-in palette
   python3 <skill-dir>/scripts/palette-remap.py ./outputs/assets/item.png \
     --palette <palette-id> --output ./outputs/assets_unified/item.png

   # Custom project palette
   python3 <skill-dir>/scripts/palette-remap.py ./outputs/assets/item.png \
     --colors "$(tr -d '\n ' < pixel-spec/palette.txt)" \
     --output ./outputs/assets_unified/item.png
   ```
3. **Deliver clearly:**
   - Organize transparent PNGs into clearly named category folders.
   - Include a coordinate/metadata manifest (`bbox`, width/height, category, refinement status) for one-step engine reassembly.
   - Provide nearest-neighbor integer-zoomed before/after comparisons and a contact sheet or offline HTML preview for quick review.

---

## 2. HD Map Beautification & Asset Consistency

The same anchor-canvas → populate → split workflow works for hand-painted, stylized, or realistic HD maps, with looser capture and generation constraints:

1. **Relaxed screenshot constraints:**
   - No 1× native pixel lock, no multiple-of-32 constraint, and no `512²` area cap — just capture a clean HD scene frame.
   - Still disable heavy bloom, depth-of-field blur, strong vignettes, and aggressive color grading to avoid lighting mismatches.
   - Keep the same **balanced density + same-category anchor** rule with ample empty ground.
2. **Flexible generation entry points:**
   - **In-place edit (recommended):** `meowa.py tools edit --style-mode hd --remove-bg none` (defaults to `--model image-2.5`, `--resolution 2K`; also supports `image-2.6` or `nano-banana-3`) keeps exact frame alignment with original landmarks.
   - **Reference generation:** `meowa.py image generate --ref scene.png --remove-bg none ...` gives freer composition, **but output resolution and aspect ratio may differ from the screenshot — align and scale back to scene proportions before compositing or extraction**.
3. **Consistent extraction and review:**
   - Lock perspective in the prompt (top-down / 2:1 isometric / side-view) and keep clear spacing between objects.
   - Extract via `meowa.py tools layer-split --style-mode hd` (`1K` standard, `2K` for dense/wide scenes) + offline `scripts/split-components.py`.
   - Inspect under smooth scaling, clean edge halos or patch gaps as needed (keeping `raw`/`refined` when edited), and deliver transparent asset folders, coordinate manifest, and before/after previews.

---

## 3. Pixel vs. HD Quick Reference

| Stage | Pixel Map | HD Map |
| --- | --- | --- |
| Scene capture | Disable filters + native 1× perfect pixels (run `pixel pixelate` + user review on pseudo-pixel sources) + prefer 32× edges + area `≤512²` (`1:1` like `256×256` / `512×512` best) + same-category anchors & open ground | Disable heavy bloom/filters + same-category anchors & open ground (no 1× / 32× / `512²` cap) |
| Generation | Must use `tools edit --style-mode pixel --remove-bg none --strict` (prefer `nano-banana-3`, `2K`; `1K` only if `<256²`); **never** `image generate` or HD mode | `tools edit --style-mode hd --remove-bg none` (best alignment) or `image generate --ref scene.png` (scale-align before compositing) |
| Asset extraction | `tools layer-split --style-mode pixel` (matching resolution) + `scripts/split-components.py --min-component-area 1` | `tools layer-split --style-mode hd` + `scripts/split-components.py` |
| Review & post | `≥1×` integer nearest-neighbor review + optional pixel cleanup + `scripts/palette-remap.py` | Smooth-scale review + edge cleanup / local patching |

## Further Reading

- [Map Layer Split](../layer-split/map-layer-split.md) — layer batching, `marks` / `--region` focus, and avoiding serial-split degradation
- [Pixel-Art Game Development Guide](../pixel-game-guide.md) — pixel pipeline, sizing hierarchy, palettes, engine setup, and `<project-root>/pixel-spec/`
- [Image Tools](../../references/image-tools.md) — full CLI reference for `tools edit` and `tools layer-split`
- [Maps, Tiles & Textures](../../references/maps-tiles-and-textures.md) — map expansion, side-scrolling parallax, and tile/texture libraries
- [Local Offline Tools](../../references/local-tools.md) — `scripts/split-components.py` and `scripts/palette-remap.py` options
