# Live2D Hybrid Layering Contract

Defines the deliverable layout, layering practices, and `scripts/check_rig.py` gate thresholds for hybrid Live2D rigs (PNG textured parts + pure-vector SVG facial parts + local slicing + `rig.json` v2 soft-body physics).

## 1. Coordinate System & Deliverable Layout

- **Unified pixel coordinates:** Master dimensions `W × H` define canvas coordinates `[0, W] × [0, H]`.
  - Every PNG part must be a full `W × H` RGBA transparent image placed at its true canvas coordinates for zero-offset reassembly.
  - Every SVG part must declare `viewBox="0 0 W H"`.
  - Left/right follows the **character's own perspective**: `R` = character's right (viewer's left), `L` = character's left (viewer's right).
- **Required files in `<out>`:**
  - `layers/<id>.png` / `layers/<id>.svg`: 1-to-1 match with `parts[].file` in `rig.json` (no `..` traversal or absolute paths).
  - `rig.json`: layers, groups, eye/mouth hooks, bone chains, and idle settings (full schema: [rig-and-physics.md](rig-and-physics.md)).
  - `preview.html`: 100% offline single-file player built by `scripts/build_preview.py --dir <out>` (includes offline PSD and ZIP export).
  - `notes.md`: part inventory (`id`, type, description, group/material) plus fidelity, eye, and physics metrics verified from `qa/report.json`.

## 2. Required Facial Parts & SVG Eye/Mouth Hooks

The part IDs below are mandatory (use `snake_case` for all additional independently movable parts):

| Part ID | Media | Description |
|---|---|---|
| `face` | PNG or SVG | Complete face and neck base (inpaint areas occluded by bangs/eyes; never punch eye holes) |
| `sclera_R` / `sclera_L` | SVG | Eye white, clipped by `clipPath#aperture_R/L` |
| `iris_R` / `iris_L` | SVG | Full iris (including upper-lash overlap), inside `.gazeR` / `.gazeL` and clipped by `aperture_R/L` |
| `highlight_R` / `highlight_L` | SVG | Eye highlights, inside `.gazeR` / `.gazeL` and clipped by `aperture_R/L` |
| `lashes_upper_R` / `lashes_upper_L` | SVG | Upper lash and eyelid line; supports path-interpolated blink (recommended) or vertical drop |
| `lashes_lower_R` / `lashes_lower_L` | SVG | Lower eyelid and lashes |
| `brow_R` / `brow_L` | SVG | Eyebrows, subtly tracking blink and gaze |
| `mouth_closed` / `mouth_open` | SVG | Closed and open mouth shapes; **never** put `display:none` inside `mouth_open.svg` (player toggles via `mouth`) |

### SVG Eye Hook Rules
1. **Shared `<defs>` aperture clipping & globally unique IDs:** Define `<clipPath id="aperture_R"><path id="ap_R" d="..."/></clipPath>` (or `<ellipse id="ap_R" .../>`) in `sclera_R.svg`'s `<defs>` (same for `L`). The player hoists all `<defs>` into a shared container so every eye layer can reference `url(#aperture_R)`. **Every `<defs>` child ID across SVG files (e.g., gradients `irisGrad_R` / `irisGrad_L`) must be globally unique** — duplicate IDs with different definitions fail static QA. Fill `sclera_R/L` opaquely across the aperture so exported PSD clipping masks match the live preview.
2. **Path-interpolated blink (recommended):** Supply topology-matched `apertureOpenPath` / `apertureClosedPath` (and `lidUpperOpenPath` / `lidUpperClosedPath`) in `rig.json` `eyes.R/L`. The player interpolates across `blink ∈ [0, 1]`, flattening the aperture to a zero-area curve at `blink=1` (`≤2%` iris/highlight residue).
3. **Gaze translation groups & positive coordinates:** Wrap iris and highlights in `class="gazeR"` / `class="gazeL"` and clip via `rig.json` `"clipBy": "aperture_R"` or `clip-path="url(#aperture_R)"`. Use true positive canvas coordinates for both eyes — **never** apply `scale(-1 1)` to `aperture_L` or `gazeL`.
4. **Interleaved Z-order:** Assign higher `zIndex` to front hair PNGs (`hair_bangs.png`, `hair_side_R/L.png`) than SVG brows/eyes; the universal player auto-splits contiguous slices so PNG bangs cleanly overlap SVG facial parts.
5. **Pure-vector security:** `layers/*.svg` must never contain `<image>`, `<feImage>`, `data:` URIs, cross-file `href`/`src`, external `url()`, `@import`, `@font-face`, `<link>`, `<script>`, or non-namespace `http(s)://`.

## 3. Cloud Splitting & Local Slicing Practices

- **Batching (2–6 layers/pass):** Pass `--layers` bottom-to-top (background → back hair → cape → body → face → front hair → accessories). For transparent character masters, set `"role": "foreground"` on Layer 0 so no background layer is wasted.
- **Multi-pass (>6 parts):** Pass 1 extracts major groups (`back_hair`, `cape_back`, `body_clothes`, `head_base`, `front_hair_and_acc`). Run follow-up passes from the pristine master with `--region` / `marks`, allowing at most one sub-layer hop — never `A → B → C` serial chains.
- **`--region` & `marks`:** `--region x1,y1,x2,y2` (normalized `[0, 1]`) focuses full `1K`/`2K` resolution on head/accessories without altering the master; paste outputs back to `W×H` using `metadata.source_size` and `metadata.output_bbox` in `final_outputs.json`. Attach normalized `marks` (`rect`/`brush`/`erase`) to disambiguate adjacent parts and state keep/exclude/inpaint rules in prompts.
- **Hair granularity (standard vs. advanced):** Standard rigs separate rigid headwear, keep outer back hair in `back_hair`, and split front hair into **3–5 locks** with independent chains. For extra strand-by-strand wind separation, run one `1K` `--region` pass on front hair, paste via `output_bbox`, and clean overlaps against sidelocks to prevent double-ghosting.
- **Zero-credit local slicing:** Slice disconnected paired parts (twin tails, sidelocks, earrings, ribbons, shoulder trim) or clean unoccluded pieces with `scripts/split-components.py` (then paste tight crops back to `W×H` via `components[].bbox`) or Python connected-component/polygon masks.
- **Archetype reminders:** Keep rigid headwear unchained; place glasses/masks above eyes and below bangs without aperture clipping; assign `antenna` (`head`) to ahoge/ear tips; place wings/tails behind `body` (`feather`/`long_hair`/`soft_cloth`); use `--style-mode pixel` with continuous 1px outline wording for pixel art.
- **Occlusion fill & targeted cleanup:** Explicitly request inpainting back hair and neck behind bangs/mantles so breathing and wind never reveal holes. Patch isolated defects with targeted `tools edit` / `tools remove-bg` rather than redoing the whole set. Check `account credits` and `--quote` upfront; recover timeouts via `poll`/`wait`, never resubmit.

## 4. Spec File (`spec.json`)

Measure the master with `scripts/eye_grid.py` and write `<work>/spec.json` before layering:

```json
{
  "canvas": [896, 1200],
  "eyes": {
    "R": {
      "desc": "Deep blue gradient iris with upper-left round highlight",
      "iris_box": [376, 225, 420, 276],
      "opening": [225, 277]
    },
    "L": {
      "desc": "Deep blue gradient iris with upper-left round highlight",
      "iris_box": [481, 227, 521, 274],
      "opening": [227, 275]
    }
  }
}
```

- `canvas`: `[W, H]`, matching the master image and `rig.json` exactly.
- `iris_box`: closed bounding box `[x0, y0, x1, y1]` of the **visible** iris in the master (excluding upper-lash occlusion).
- `opening`: optional `[yTop, yBottom]` from upper lash underside to lower lid at iris center X; optional `grid_box: [x0, y0, x1, y1]` pins QA crop bounds.

## 5. QA Gate Reference (`scripts/check_rig.py`)

| Gate ID | Stage | Check | Pass Criteria |
|---|---|---|---|
| `files` | Static | `rig.json`, `preview.html`, `notes.md`, and all `parts[].file` | All exist with safe relative paths |
| `rig_schema` | Static | `canvas`, unique `id`, strictly increasing `zIndex`, PNG sizes, SVG `viewBox`, chain `partId`/`material`/`points`/`overrides` | Zero errors; material in 8 presets |
| `offline_safety` | Static | All `layers/*.svg` and `preview.html` | Pure-vector SVGs; `preview.html` allows inline PNG base64 only, zero external URLs/`<script src>`/`<link>`/`@import` |
| `eye_structure` | Static | Mandatory facial parts + `aperture_R/L` + `gazeR/L` | All present |
| `runtime` | Browser | 3.5s autoplay + per-frame `pose` + `partIds` order | 0 errors, `hasApi == true`, `partIds == rig order` |
| `fidelity` | Browser | Static `open.png` vs. master | Silhouette IoU `≥ 0.94` (transparent master) and mean foreground RGB diff `≤ 28.0/255` |
| `eye_size_R/L` | Browser | Visible iris box (iris minus lashes) vs. `spec.json` `iris_box` | All 4 edges within `≤ 3 px` |
| `blink_R/L` | Browser | Visible iris+highlight pixels at `blink=1` / open pixels | Residue `≤ 2%` and open pixels `> 0` |
| `gaze_R/L` | Browser | Visible iris centroid shift (`look_left→right`, `look_up→down`) | Both X and Y in right direction and `≥ 1.0 px` |
| `mouth` | Browser | Pixel diff `mouth=0` vs. `mouth=1` (`max\|diff\| > 24`) | Changed pixels `> 20` |
| `physics_stability` | Physics | All chains under `wind_breeze` (140 px/s) & `wind_blast` (750 px/s) | All `finite == true` and max segment-length error `< 0.03` |
| `physics_root_pin` | Physics | `rootDriftPx` on all `pinRoot: true` chains under blast | `< 1.0 px` |
| `physics_response` | Physics | Max tip displacement and rendered pixel delta under blast | `max tipDispPx > 1.0 px` and changed pixels `> 20` |
| `physics_mass_order` | Physics | When both heavy (`metal_chain`/`heavy_tassel`) and light (`silk_ribbon`/`feather`/`long_hair`/`soft_cloth`) chains exist | Under breeze, heavy net deflection (esp. `metal_chain`) is strictly less than minimum light deflection |
| `physics_hairdryer_locality` | Physics | Local hairdryer aimed at target chain vs. reversed away | `aimed tipDispPx > away + 1.0` and `aimed > 2 × away` |
