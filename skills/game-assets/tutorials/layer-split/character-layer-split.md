# Character & Outfit Layer Split Guide

> **Scope / Primitives / Deliverables:** Use when splitting a character illustration or pixel sprite into independent transparent part layers (back cape/hair, body/underlayer, front mantle/outerwear, belt/weapon/accessories, limbs, or localized head parts). Chains cloud `meowa.py tools layer-split` and free offline `scripts/split-components.py`. Delivers aligned transparent PNG layers (plus optional sliced part PNGs and `bbox` coordinates).

> For maps and large scenes, see [map-layer-split.md](map-layer-split.md). For full CLI parameters, see [../../references/image-tools.md](../../references/image-tools.md#universal-split-tools-layer-split).

---

## 1. Core Principles

### 1. Set Layer 0 to `"role": "foreground"` to Skip Unused Backgrounds

`tools layer-split` treats Layer 0 as a background (`role: "background"`) by default. For transparent character parts:
- **Transparent sources work directly:** Pass a transparent PNG without adding a white backdrop.
- **Explicitly set `"role": "foreground"` on `z_index: 0`:** Assign it to the bottom-most character part (e.g., back cape or back hair) so you never pay for a blank/solid background layer.

### 2. Separate HD vs. Pixel Rules — Declare Pixel Outline Ownership

- Use `--style-mode hd` for HD art and `--style-mode pixel` for pixel sprites. (For upscaled external pseudo-pixel inputs, `--quote` and run `meowa.py pixel pixelate` first to restore a crisp 1px grid before splitting.)
- **Declare pixel outline ownership:** On small pixel sprites (e.g., 64×64), foreground capes, mantles, or belts easily lose dark bottom outlines unless explicitly requested. State in foreground prompts to **keep the continuous opaque 1px dark outline with no feathered edges**, and in underlying body/underlayer prompts to **remove upper garments and cleanly inpaint occluded clothing/body**.
- **Choose resolution via `--quote`:** Compare `1K` vs. `2K` quotes for standard characters; choose `2K` (or `--region`) when parts are tiny or dense.

### 3. Plain Text vs. `marks` vs. `--region`

- **Clear silhouettes & distinct color blocks → plain text prompts suffice:** In bottom-to-top order, state what each layer keeps, what it excludes, and how occluded regions are inpainted.
- **Thin parts, same-color overlaps, or paired elements → add `marks`:**
  - Attach normalized `[0, 1]` `rect`, `brush`, and `erase` marks to target foreground layers (e.g., brushing along an arm, bangs, or a specific accessory).
  - `marks` bind to the current source framing — clear or redraw them when switching character images.
- **Small high-detail areas (head, face, hands) → use `--region`:**
  - Pass `--region x1,y1,x2,y2` (normalized `[0, 1]`), a JSON object `{"bbox":[...],"marks":[...]}`, or `@region.json` to concentrate the full `1K`/`2K` budget on that sub-region without modifying the source.
  - Metadata returns `source_size: [W, H]` and half-open `output_bbox: [left, top, right, bottom]` in source pixels for exact `(left, top)` placement.

### 4. Multi-Pass Boundary for >6 Parts

Each `tools layer-split` call outputs **2–6 layers**. When a character needs more than 6 parts:
- **Run parallel passes from the pristine original source:** Point every pass at `--source character.png` with different `--region` or `marks`, setting all layers to `"role": "foreground"`.
- **Allow at most one sub-layer split level:** Only subdivide an already-extracted coarse part (e.g., splitting hairpins from an extracted head layer) by **one** additional hop. **Never chain `A → B → C` serial splits**, which compound resampling blur and edge degradation.
- **Batch non-touching paired parts:** Group disconnected left/right parts (arms, earrings, bracers) in one foreground layer, then slice them locally for free with `scripts/split-components.py`.

---

## 2. Standard Workflow

### Step 1: Author `layers.json` Bottom-to-Top (`z_index: 0..N-1`)

- Mark every layer `"role": "foreground"`.
- Specify **keep + exclude + occluded inpainting** per layer; require crisp 1px opaque outlines on small pixel overlays.

Example `layers.json` (4-layer pixel archer outfit split — adapt to your character):

```json
[
  {
    "role": "foreground",
    "name": "back_cape",
    "z_index": 0,
    "prompt": "Only the long olive green cape hanging BEHIND the character from the shoulders down to the calves. Complete the hidden cloth behind the torso and legs. No front collar, body, bow or arrows.",
    "marks": []
  },
  {
    "role": "foreground",
    "name": "character_base",
    "z_index": 1,
    "prompt": "The complete character in the brown long-sleeved tunic, trousers and boots, hair, hands, bow and arrows. Remove all green cape fabric, front mantle, waist belt and pouches. Fill covered areas with matching plain brown clothing. Preserve the exact pose, face, hair and outlines.",
    "marks": []
  },
  {
    "role": "foreground",
    "name": "front_mantle",
    "z_index": 2,
    "prompt": "Only the visible short green shoulder mantle and neck clasp in FRONT of the shoulders and upper chest. Preserve cutouts for hair and face. No long back cape or body. Include the original opaque dark pixel outline in this layer, keeping a crisp continuous one-pixel contour along shoulders, neckline, clasp and lower hems with no feathered edges.",
    "marks": []
  },
  {
    "role": "foreground",
    "name": "belt_pouches",
    "z_index": 3,
    "prompt": "Only the brown waist belt, buckle and attached leather pouches across the waist. No hands, tunic, trousers, body or cloak.",
    "marks": []
  }
]
```

### Step 2: Quote, Then Submit

```bash
# 1. Quote full-body split (switch --style-mode pixel to hd for HD art)
python3 <skill-dir>/meowa.py tools layer-split \
  --source character.png \
  --layers @layers.json \
  --style-mode pixel \
  --resolution 1K \
  --quote

# 2. Submit with approved --max-credits
python3 <skill-dir>/meowa.py tools layer-split \
  --source character.png \
  --layers @layers.json \
  --style-mode pixel \
  --resolution 1K \
  --max-credits 60 \
  --idempotency-key char-split-pass1 \
  --output-dir ./outputs/char-layers
```

For high-precision sub-region splitting (head/face/hands), add `--region`:

```bash
python3 <skill-dir>/meowa.py tools layer-split \
  --source character.png \
  --region 0.25,0.05,0.75,0.45 \
  --layers @head-layers.json \
  --style-mode hd \
  --resolution 1K \
  --quote
```

> **Output naming:** `meowa.py` writes a job subfolder under `--output-dir` (e.g., `./outputs/char-layers/image_layer_split-<job_id_prefix>/`) with `final_outputs.json` and indexed PNGs (`01_output_0.png`, `02_output_1.png`, ...). Layer `name` values are not used as filenames — read `outputs[].path` from `final_outputs.json` in bottom-to-top order matching `layers.json`.

### Step 3 (Optional): Slice Disconnected Paired Parts Locally

```bash
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/03_output_2.png" \
  --min-component-area 1 \
  --output-dir ./outputs/char-parts
```

Outputs standalone transparent PNGs plus `components[].bbox` in `final_outputs.json` at zero credit cost.

### Step 4: Composite Review & Touch-Ups

1. **Stack and compare:** Composite all layers bottom-to-top (`z_index` order) side-by-side against the original. Inspect pixel sprites at **`≥1×` integer nearest-neighbor zoom** (`NEAREST` / `image-rendering: pixelated`) for grid alignment and 1px outline continuity.
2. **Check occlusion inpainting and bleed:** Hide foreground layers to verify clean underlayer reconstruction with no edge remnants; check foreground layers for missing outlines or stray specks.
3. **Repair and version delivery:** Re-split a layer from the original source with stricter outline wording if needed, or clean minor stray pixels/gaps locally. When local touch-ups are applied, deliver both `raw` (cloud split) and `refined` by default (or only the verified best version if the user requested a single turnkey set).
