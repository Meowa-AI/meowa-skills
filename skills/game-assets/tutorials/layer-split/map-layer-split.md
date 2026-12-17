# Map & Scene Layer Split Guide

> **Scope / Primitives / Deliverables:** Use when splitting a complete static game map (top-down, isometric, or side-scrolling) into a clean terrain base + batched transparent foreground layers + standalone transparent asset PNGs with placement coordinates. Chains cloud `meowa.py tools layer-split` and free offline `scripts/split-components.py`.

> For character/outfit parts, see [character-layer-split.md](character-layer-split.md). For beautifying an in-game screenshot and batch-harvesting style-consistent props, see [../maps/map-beautification-and-asset-consistency.md](../maps/map-beautification-and-asset-consistency.md). Full CLI flags: [../../references/image-tools.md](../../references/image-tools.md#universal-split-tools-layer-split).

---

## 1. Four Core Principles

### 1. Separate HD vs. Pixel Rules (Verify True 1px Grid First)

| Map Style | Required Flag | Pre-Check & Resolution Guidance |
| --- | --- | --- |
| **HD hand-painted / realistic** | `--style-mode hd` | Split freely by semantics; use `--resolution 1K` by default, `--resolution 2K` for dense or wide scenes. |
| **Pixel art** | `--style-mode pixel` | **1) Verify source grid:** Inspect at 4× nearest-neighbor zoom to confirm true 1px hard edges (no blur/anti-aliasing). On upscaled external pseudo-pixel maps, **`--quote` and run `meowa.py pixel pixelate` first** to restore a 1px grid, then use that output as the split source.<br>**2) Use `2K` for dense 1px detail:** Maps packed with fine 1px roof tiles, lattice windows, inscriptions, or small props benefit strongly from `--resolution 2K` — compare `1K` vs. `2K` via `--quote` first. |

### 2. Batch Non-Overlapping Categories + Slice Locally (Key Cost Saver)

One `tools layer-split` run outputs **2–6 layers**. Never split dozens of buildings, trees, and props individually:

- **Grouping rule:** Put **non-touching, non-overlapping** assets of the same category in one foreground layer; place **adjacent or occluding** objects in separate foreground layers.
- **Typical 5-layer layout** (`z_index: 0..4`, bottom to top):
  - `Layer 0 (background)`: **Clean terrain base** (grass, roads, plazas, cliffs, water, sky — remove all buildings/foliage/props and cleanly inpaint occluded terrain).
  - `Layer 1 (foreground)`: **Major buildings & masonry** (halls, pavilions, walls).
  - `Layer 2 (foreground)`: **Standalone trees** (non-touching canopies and trunks).
  - `Layer 3 (foreground)`: **Low foliage & crops** (bushes, bamboo, ferns, herbs).
  - `Layer 4 (foreground)`: **Furniture, props & small decor** (lanterns, bridges, fences, steles, water lilies).
- **Decouple touching neighbors:** When props sit in front of walls or trees touch eaves, separate them into different foreground layers so the model can inpaint occluded edges cleanly and every item in a layer stays disconnected.
- **Zero-cost local slicing:** Run free `scripts/split-components.py` on each foreground layer to export every standalone transparent PNG plus original `bbox` coordinates from a single cloud call.

### 3. Plain Text Prompts vs. `marks` / `--region`

- **Scattered map-wide category batches → plain text prompts are fastest and most stable:** Enumerate concrete objects by screen position in each layer's `prompt` (keep / exclude / occluded inpainting). Add `marks` only if an object is missed, bleeds across layers, or needs selective extraction.
- **Selective single-object extraction or low-contrast overlaps → add `marks`:**
  - Use normalized `[0, 1]` `rect`, `brush`, and `erase` marks on the target foreground layer when isolating one specific building/prop or separating objects with similar colors.
  - For a tiny target inside a huge map, pass `--region x1,y1,x2,y2` (or `@region.json`) to focus the full `1K`/`2K` budget locally; metadata returns exact `output_bbox` for placement.

### 4. Never Chain Multi-Hop Serial Splits

**Always launch extra or follow-up passes from the pristine original source** (using `--region` / `marks`). Only character/Live2D workflows allow at most **one** sub-layer hop; **never chain `A → B → C` serial splits**, which compound artifacts:

- **HD maps:** moiré, high-frequency noise, color shift, and soft edges.
- **Pixel maps:** repeated grid resampling, blurry edges, and broken 1px outlines.

**Correct multi-pass pattern:** When >6 categories exist or a region needs follow-up extraction, start a new call pointing at `--source original_map.png`, set `Layer 0` to `"role": "foreground"` to skip duplicating the background, and target the remaining items via prompts, `marks`, or `--region`.

---

## 2. Standard 5-Step Workflow

### Step 1: Inspect Source & Plan Layer Groups

1. Check dimensions and alpha. For pixel maps, verify a true 1px grid at 4× nearest-neighbor zoom; if pseudo-pixel, `--quote` and normalize once with `meowa.py pixel pixelate --source raw_map.png ...` (pre-normalization, not serial splitting).
2. Optionally overlay a `0.0–1.0` normalized grid to inventory elements into 2–6 layers ("merge same-category non-touching items; separate occluding neighbors"). Split >6 categories into parallel passes against the same original map.

### Step 2: Author `layers.json` (`z_index: 0..N-1`)

- **`background` layer:** Explicitly list terrain to keep AND every foreground category to remove and inpaint.
- **`foreground` layers:** List concrete objects with positions (far more reliable than vague phrases like "all trees").
- Place touching/occluding attachments (bridges, signs, stairs against walls) on a separate layer from the main structure.

Example `layers.json` (5-layer courtyard map — adapt names and prompts to your map):

```json
[
  {
    "z_index": 0,
    "role": "background",
    "name": "terrain_bg",
    "prompt": "Clean terrain base map showing only grass ground, dirt garden soil beds, stone cobblestone paths, the central stone plaza, cliff rocks, waterfalls, river water, and clouds. Remove all buildings, stone platforms, bridges, courtyard walls, trees, bamboo, bushes, ferns, crops, mushrooms, lanterns, incense burner, stone tablets, crystals, fences, and water lilies, cleanly inpainting the occluded grass, soil, rock, and water."
  },
  {
    "z_index": 1,
    "role": "foreground",
    "name": "buildings",
    "color": "#ef4444",
    "prompt": "All architectural buildings and masonry walls: the main hall with its stone terrace and steps, the upper-right two-story pavilion, the left octagonal gazebo with front wooden stairs, the lower archway gate with wide stairs, and the grey brick courtyard wall around the right garden.",
    "marks": []
  },
  {
    "z_index": 2,
    "role": "foreground",
    "name": "trees",
    "color": "#3b82f6",
    "prompt": "All trees across the map: the three dark-green pine trees (upper-left, bottom-left, lower-right), the three pink cherry blossom trees (upper-right, far-left, bottom-left), and the leafy tree on the far right edge.",
    "marks": []
  },
  {
    "z_index": 3,
    "role": "foreground",
    "name": "bamboo_bushes",
    "color": "#10b981",
    "prompt": "All bamboo clusters, bushes, ferns, and garden plants: all tall green bamboo clumps, all round green bushes and fern tufts, plus the planted herbs and mushrooms inside the right garden.",
    "marks": []
  },
  {
    "z_index": 4,
    "role": "foreground",
    "name": "furniture_props",
    "color": "#f59e0b",
    "prompt": "All furniture, props, and decorative objects: the three stone lanterns, the bronze incense burner with rising smoke, the two carved stone steles, all four blue crystal clusters along the riverbanks, the two wooden bridges crossing the river, the wooden garden fences, and all floating lotus flowers with lily pads.",
    "marks": []
  }
]
```

> To pin a local target, add `{"type":"rect","bbox":[x1,y1,x2,y2]}` or `{"type":"brush","points":[[x,y],...],"stroke_width":0.04}` (and `"type":"erase"` to carve holes) under `"marks"`.

### Step 3: Quote, Then Run `tools layer-split`

```bash
# 1. Free quote (compare 1K vs 2K)
python3 <skill-dir>/meowa.py tools layer-split \
  --source map.png \
  --layers @layers.json \
  --style-mode pixel \
  --resolution 2K \
  --quote

# 2. Submit with approved --max-credits (add --no-wait + meowa.py wait <job_id> in short-timeout shells)
python3 <skill-dir>/meowa.py tools layer-split \
  --source map.png \
  --layers @layers.json \
  --style-mode pixel \
  --resolution 2K \
  --max-credits 120 \
  --idempotency-key map-split-pass1 \
  --output-dir ./outputs/layers
```

> - Switch `--style-mode pixel` to `--style-mode hd` for HD maps.
> - **Output paths:** `meowa.py` creates `./outputs/layers/image_layer_split-<job_id_prefix>/` containing `final_outputs.json` and indexed PNGs (`01_output_0.png`, `02_output_1.png`, ...). Layer `name` is not written into filenames — map `outputs[].path` in bottom-to-top order against `layers.json` (index 0 is background when present).

### Step 4: Slice Standalone PNGs + Coordinates Locally (Free)

Read `outputs[].path` from Step 3's `final_outputs.json` and slice each foreground layer with Python stdlib only:

```bash
# JOB_DIR=./outputs/layers/image_layer_split-<job_id_prefix>
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/02_output_1.png" --min-component-area 1 --output-dir ./outputs/assets/buildings
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/03_output_2.png" --min-component-area 1 --output-dir ./outputs/assets/trees
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/04_output_3.png" --min-component-area 1 --output-dir ./outputs/assets/plants
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/05_output_4.png" --min-component-area 1 --output-dir ./outputs/assets/props
```

- Each directory gets standalone transparent PNGs and `final_outputs.json` with half-open `components[].bbox: [left, top, right, bottom]` — place at `(left, top)` in-engine to restore exact positions.
- **Thresholds:** Defaults are `--min-component-area 16`, `--alpha-threshold 8`. Pass `--min-component-area 1` on pixel maps or whenever tiny isolated pixels matter.
- **Detached fragments (smoke puffs, multi-piece clusters):** `split-components.py` only auto-merges fragments whose bounding box lies completely inside a parent component; it does not cluster by distance. Do not hard-crop with loose rectangles (risks clipping neighbors by 1–2 px); instead isolate the compound prop on its own layer or write a small script using 8-connectivity + centroid/semantic grouping to merge fragments into one PNG and manifest (`manifest.json`).

### Step 5: Visual QA, Local Refinement & Delivery

Minor pixel diffs from the source are expected (baked cast shadows and contact occlusion naturally soften once objects become movable). Use diff maps only to flag areas; **final approval requires zoomed visual inspection of every asset**:

1. **Reassembly check:** Paste all sliced PNGs back onto a blank canvas at `(left, top)` from `components[].bbox` and verify pixel-exact parity with each foreground layer under the chosen alpha/area threshold.
2. **Duplicate & hallucination check:** Overlay each foreground layer on the original map to catch objects duplicated across two layers (e.g., stairs in both buildings and props) or hallucinated specks; remove redundant components and update the manifest.
3. **Composite fidelity & zoom rule:** Stack `Layer 0 → Layer N-1` over light/dark checkerboards and optional 3× amplified diff views. Check pixel sharpness and perform pixel edits **strictly at `≥1×` integer nearest-neighbor zoom** (`1×`/`2×`/`3×`/`4×`, `NEAREST` / `image-rendering: pixelated`) so downscaled previews do not create false blur.
4. **Local cleanup & patching:**
   - **Pixel maps:** Clean stray halos/jaggies, re-split minor contacts, and repair broken 1px outlines/pixels locally while preserving the source palette and hard edges, then re-inspect at zoom.
   - **HD maps:** Clean dirty halos; for crisp geometric gaps, rasterize and composite vector SVG patches if needed.
5. **Dual-version delivery:** When local touch-ups are applied, deliver both `raw` (original cloud split) and `refined` by default for comparison (or only the verified best version if the user requested a single turnkey set).

---

## 3. Troubleshooting

| Symptom | Root Cause | Fix |
| --- | --- | --- |
| Blurry edges or uneven pixel sizes after pixel split | Source is an upscaled pseudo-pixel image or `--style-mode pixel` was omitted | Run `meowa.py pixel pixelate` (`--quote` first) to restore a 1px grid, then split with `--style-mode pixel` |
| Fine 1px textures (inscriptions, lattices, small props) look messy | Dense pixel map split at `1K` lacked resolution budget | Re-run at `--resolution 2K` (check `--quote` first) |
| Two adjacent items fused into one sliced PNG | Both items shared a foreground layer and touched pixels | Move them to separate foreground layers, or re-extract one from the **original source** using `marks` |
| Floating smoke/particles or plant clusters split into tiny pieces | Strict connected components only merge parent-contained fragments | Put on a dedicated layer or merge 8-connected components locally by centroid/semantics (avoid loose rectangular crops) |
| Progressive blur or moiré after multiple rounds | Serial chaining of prior outputs as inputs | Stop chaining; start every follow-up pass from the **original source** (`role: "foreground"`) with `marks` / `--region` |
