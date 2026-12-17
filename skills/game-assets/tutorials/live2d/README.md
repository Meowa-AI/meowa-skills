# Live2D Hybrid Layering & Soft-Body Physics Guide (PNG + SVG + Local Slicing)

> **Scope / Primitives / Deliverables:** Take one front-facing character illustration (transparent `W×H` PNG preferred) and chain `tools layer-split`, `scripts/split-components.py`, pure-vector SVG facial parts, and the bundled player/QA gates to deliver an offline interactive Live2D hybrid rig (`preview.html` with one-click layered PSD & portable ZIP export). Not for frame animation ([../frame-animation/README.md](../frame-animation/README.md)) or Spine 2D ([../../references/spine.md](../../references/spine.md)). Non-`.md` reading rules follow [../../SKILL.md](../../SKILL.md).
>
> **Try the bundled demo immediately:** Open [examples/index.html](examples/index.html) (or [examples/hybrid_showcase/preview.html](examples/hybrid_showcase/preview.html)) in a browser, switch on the bottom hairdryer toy to compare material weights (`metal_chain` / `cape` / `long_hair` / `silk_ribbon` out of 8 engine presets), and test **Export PSD** and **Export ZIP**.

---

## 1. Three-Track Hybrid Layering Strategy

Combine three methods by part characteristics rather than forcing everything through one tool:

1. **Cloud Universal Split PNG (`meowa.py tools layer-split`):** Extracts large textured parts requiring occlusion inpainting (back hair, cape, scarf, body, face base, bangs, outfit, metal chains, props) at pixel-aligned native fidelity for LBS mesh deformation and soft-body physics.
2. **Pure-Vector SVG:** Renders precision facial parts (the 7-part eye rig `sclera/iris/highlight/lashes_upper/lashes_lower/brow` and `mouth_closed/mouth_open`, plus optional fine highlights/ahoge) with path-interpolated blinking and aperture-clipped gaze so textures never blur. Interleave with PNG layers by true `zIndex` (e.g., PNG bangs in front of SVG brows/eyes).
3. **Local Slicing (`scripts/split-components.py` or Python connected components/masks):** When one split output contains disconnected paired parts (left/right sidelocks, twin tails, earrings, ribbons, shoulder trim) or clean non-occluded pieces, slice locally into full `W×H` transparent PNGs and clean overlap ghosts — **zero credits, pixel-lossless**.

> **Hard rule:** Never write custom replacement player JS or auto-rigging image scanners. Author `rig.json` by hand and bundle the built-in universal player via `tutorials/live2d/scripts/build_preview.py`.

---

## 2. Five-Step Pipeline

Below, `<skill-dir>` is the `game-assets` directory, `<live2d-dir>` is `<skill-dir>/tutorials/live2d`, `<work>` is your scratch workspace, and `<out>` is the character output folder (e.g. `<work>/character`).

```text
1. Measure master & write spec.json → 2. Three-track layering (PNG + SVG + local slice) → 3. Author rig.json soft-body physics
  → 4. build_preview.py → offline preview.html (with PSD/ZIP export) → 5. check_rig.py QA gates & package
```

### Step 1 · Analyze Master & Measure Eyes (`spec.json`)

1. Inspect the master illustration and plan parts with interleaved `zIndex` ([references/layering-contract.md](references/layering-contract.md)).
2. Measure each eye's **visible** `iris_box` and eyelid `opening` on a zoomed coordinate grid (`R` = character's right eye = viewer's left):
   ```bash
   python3 <live2d-dir>/scripts/eye_grid.py --image <master.png> --box x0 y0 x1 y1 --out <work>/eye_R.png
   ```
3. *(Optional)* Render a full-canvas coordinate grid and inspect `alpha_bbox` for placing bone chain points:
   ```bash
   python3 <live2d-dir>/scripts/rig_grid.py --image <master.png> --out <work>/rig_grid.png --step 50
   ```
4. Write `<work>/spec.json` (format in [references/layering-contract.md](references/layering-contract.md) and [examples/hybrid_showcase/spec.json](examples/hybrid_showcase/spec.json)).

### Step 2 · Three-Track Hybrid Layering

#### A. Cloud Layer Split (`tools layer-split`)
- **Check credits and quote first:** Check balance and `--quote` before submitting paid jobs; recover timeouts with `poll`/`wait` on the original `job_id`, **never resubmit** ([../layer-split/character-layer-split.md](../layer-split/character-layer-split.md)).
  ```bash
  # 1) Check balance (0 credits)
  python3 <skill-dir>/meowa.py account credits

  # 2) Universal split (2–6 layers bottom-to-top; set "role":"foreground" on layer 0 for transparent sources)
  python3 <skill-dir>/meowa.py tools layer-split --source <master.png> \
    --layers @<work>/layers_pass1.json --style-mode hd --resolution 1K --quote

  # 3) Localized high-res split (--region normalized bbox focuses 1K budget on head/accessories)
  python3 <skill-dir>/meowa.py tools layer-split --source <master.png> \
    --region 0.22,0.04,0.78,0.48 --layers @<work>/layers_head.json \
    --style-mode hd --resolution 1K --output-dir <work>/split_head
  ```
- For >6 PNG parts, run multiple passes of 2–6 layers (prefer starting from the pristine master with `--region`/`marks`; allow at most one sub-layer split hop). Specify keep, exclude, and occluded inpainting in every prompt.
- **Hair & headwear tips:**
  - **Standard (recommended):** Separate rigid headwear (tiara/clips/pearl chains) from hair so it never stretches; keep outer back hair in `back_hair` and split front hair into **3–5 natural locks** (crown base, left/center/right bangs, left/right sidelocks) with independent bone chains.
  - **Advanced (optional):** Only for ultra-dense bangs needing strand-by-strand wind separation, run one `1K` `--region` pass on the front-hair sub-layer, paste back to full canvas via `metadata.output_bbox` in `final_outputs.json`, and erase overlap ghosts against sidelocks.
- **Local slicing (free):** Slice disconnected paired parts (sidelocks, twin tails, earrings, ribbons, shoulder ornaments) into tight crops and paste each back onto a full `W×H` transparent canvas using `components[].bbox` (`check_rig.py` requires all final PNGs to match master `W×H`):
  ```bash
  python3 <skill-dir>/scripts/split-components.py <split_layer.png> --output-dir <work>/components
  # Paste tight crops back onto full WxH transparent canvases using components[].bbox:
  python3 -c 'import json; from pathlib import Path; from PIL import Image
  m = json.loads(Path("<work>/components/final_outputs.json").read_text())
  for c in m["components"]:
      canvas = Image.new("RGBA", tuple(m["image_size"]), (0, 0, 0, 0))
      canvas.paste(Image.open(Path("<work>/components") / c["file"]), (c["bbox"][0], c["bbox"][1]))
      canvas.save(f"<out>/layers/{Path(c[\"file\"]).stem}.png")'
  ```
- Use targeted `tools edit` / `tools remove-bg` **only** if an individual layer has dirty edges or incomplete occlusion fill. Save all final PNGs as full `W×H` transparent RGBA at `<out>/layers/<id>.png`.

#### B. Precision Facial Parts → Pure-Vector SVG
- Required parts: `face` (PNG or SVG), `mouth_closed`, `mouth_open`, plus both 7-part eyes (`sclera_R/L`, `iris_R/L`, `highlight_R/L`, `lashes_upper_R/L`, `lashes_lower_R/L`, `brow_R/L`); optional `nose`, fine highlights, or ahoge.
- Every SVG must declare `viewBox="0 0 W H"` and stay pure vector (zero `<image>`, `feImage`, `data:`, or external URLs) under `<out>/layers/<id>.svg`:
  - Define `<clipPath id="aperture_R">` / `aperture_L` (wrapping `<path id="ap_R">` or `<ellipse id="ap_R">`) to clip sclera, iris, and highlight. Author both eyes in true positive canvas coordinates — **never** mirror `aperture_L`/`gazeL` with negative `scale(-1 1)`.
  - Place iris and highlight inside `class="gazeR"` / `class="gazeL"` groups and draw the full iris (including the portion tucked under upper lashes) so downward gaze never exposes gaps.
  - Never put inline `display:none` inside `mouth_open.svg`; the player toggles visibility via the `mouth` parameter.
- Interleave `zIndex` in `rig.json` so PNG bangs/sidelocks naturally sit in front of SVG brows and eyes.

#### C. Common Character Archetype Reference

| Archetype / Part | Layering & Rigging Practice |
|---|---|
| **Rigid headwear (tiara, clips, hat, headphones, horns)** | Split off from hair, assign `group: "head"`, attach **no** soft-body chain so it stays rigid |
| **Front bangs & sidelocks** | Split into **3–5 locks** (or finer via `--region`); keep default `"blendMode": "isolated"` with individual bone chains — never bind bangs as `sheet` |
| **Twin tails, sidelocks, paired earrings/ribbons** | Extract together in one split pass, then slice locally into `_R`/`_L` layers with independent chains |
| **Wide cape, scarf, long skirt, wide sleeves, wide back hair** | Place **2–4 parallel bone chains** on one PNG with `"blendMode": "sheet"` + shared `"sheetGroup"` to prevent mesh foldover |
| **Metal chains / pendants vs. ribbons / feathers** | Match physical mass: heavy parts use `metal_chain` / `heavy_tassel`; light parts use `silk_ribbon` / `feather` (never assign light presets to metal) |
| **Glasses, masks, eyepatches, half-covered bangs** | Place glasses/lenses above eyes and below bangs without eye-aperture clipping; keep occluded eyes intact underneath higher `zIndex` layers |
| **Ahoge, elastic animal ears, wings, tails** | Use `antenna` (`group: "head"`) for ahoge/ear tips; place wings/tails behind `body` (`zIndex` below body) with `feather`/`long_hair`/`soft_cloth` |
| **Heterochromia, slit pupils, half-lidded eyes, tears, custom mouths** | Draw directly in SVG eye/mouth layers; fit `apertureOpenPath` strictly to visible `iris_box` on half-lidded eyes |
| **Pixel art vs. HD illustration** | Use `--style-mode hd` for HD, `--style-mode pixel` for pixel art (explicitly preserve continuous 1px opaque outlines) |

### Step 3 · Author `rig.json` with Accurate Soft-Body Weights

Write `<out>/rig.json` (v2 schema) per [references/rig-and-physics.md](references/rig-and-physics.md) defining `canvas`, `groups`, `parts` (`kind: "png" | "svg"`), `eyes`, `mouth`, `chains`, and `idle`.

- **Material mass rule:** The 8 presets are `metal_chain`, `heavy_tassel`, `cape`, `long_hair`, `soft_cloth`, `silk_ribbon`, `feather`, and `antenna`. Metal chains, gold ornaments, and heavy pendants must use `metal_chain` or `heavy_tassel`.
- *(Optional visual check)* Overlay chains and capsule influence radii on a layer PNG:
  ```bash
  python3 <live2d-dir>/scripts/rig_grid.py --image <out>/layers/cape_back.png --rig <out>/rig.json --part cape_back --out <work>/rig_check_cape.png
  ```

### Step 4 · Build Offline Preview (Bundled PSD & ZIP Export)

```bash
python3 <live2d-dir>/scripts/build_preview.py --dir <out> [--title "<Character Name>"]
```

- Uses **Python 3 stdlib only** to emit a 100% offline single-file `<out>/preview.html` (opens via `file://` with zero network calls).
- Built-in player features:
  - Draggable/aimable 5-speed **hairdryer toy**, ambient breeze, mouse gaze tracking, blink/mouth toggles, bone & triangle-mesh debug overlays, and EN/ZH UI toggle.
  - **Export PSD:** Pure client-side standard 8-bit RGB layered `.psd` (embedded sRGB ICC profile, PackBits RLE, tight layer bounds, `mouth_open` hidden by default, full unclipped `iris`/`highlight` pixels clipped via Photoshop clipping masks onto opaque `sclera`). Opens directly in Photoshop / Photopea / CLIP STUDIO PAINT; in **Live2D Cubism Editor**, assign each `sclera_R/L` ArtMesh ID as the Clipping ID on `iris_R/L` and `highlight_R/L` for gap-free gaze tracking.
  - **Export ZIP:** Pure client-side archive containing `rig.json` (`parts[].file` matching archive paths), raw `layers/*.{png,svg}`, `manifest.json` (with all 8 `materialPresets` parameters), and `README.md` (documenting shared `<defs>`, `clipBy`, and `mouth_open` rendering rules) for external engines.

### Step 5 · Browser QA Gates & Packaging (`check_rig.py`)

Create an initial `<out>/notes.md` part list first (checked by the `files` gate), then run all QA gates:

```bash
python3 <live2d-dir>/scripts/check_rig.py \
  --dir <out> --master <master.png> --spec <work>/spec.json --qa <work>/qa
```

- Inspect required outputs: `qa/report.json`, `qa/board_compare.png`, `qa/board_eye_R.png`, `qa/board_eye_L.png`, `qa/board_physics.png`.
- On any FAIL or visual layering/eye/physics defect, fix in Step 2/3 → re-run `build_preview.py` → re-run `check_rig.py` until all gates PASS (never loosen thresholds or alter `spec.json` to match flawed art).
- Once passing, add the eye and physics QA summary to `<out>/notes.md` and package the delivery ZIP:
  ```bash
  python3 <live2d-dir>/scripts/check_rig.py \
    --dir <out> --master <master.png> --spec <work>/spec.json --qa <work>/qa \
    --package <delivery_dir>/<character>-live2d.zip
  ```

---

## 3. Local Dependencies

- **`build_preview.py`:** **Python 3 stdlib only** (zero installs).
- **`eye_grid.py` / `rig_grid.py`:** Python 3 + `Pillow` + `numpy`.
- **`scripts/player/test_physics.mjs`:** **Node.js 18+** (`node --test <live2d-dir>/scripts/player/test_physics.mjs`).
- **`check_rig.py` browser gates:** Python 3 (`numpy`, `Pillow`) + **Node.js 20+** (required by pinned `playwright-core 1.65.2`) + local Chrome/Chromium (override via `CATGEN_CHROME`). **Install Playwright outside `<skill-dir>`** (never run `npm ci` inside `<skill-dir>` to avoid creating `node_modules/` in the skill package):
  ```bash
  mkdir -p ~/.cache/meowa-live2d-qa
  cp <live2d-dir>/scripts/qa/package.json <live2d-dir>/scripts/qa/package-lock.json ~/.cache/meowa-live2d-qa/
  npm --prefix ~/.cache/meowa-live2d-qa ci
  ```
  `check_rig.py` searches `$MEOWA_LIVE2D_QA_DIR`, then `~/.cache/meowa-live2d-qa`, or an explicit `--qa-node-dir <dir>`.
