# `rig.json` v2 Schema & Soft-Body Physics Guide

Author `rig.json` **by hand** (never run auto-rigging image scanners), then bind the built-in physics engine and player via `scripts/build_preview.py`. Verify bone-chain placement and capsule radii visually with read-only `scripts/rig_grid.py --image <layer.png> --rig <out>/rig.json --part <id> --out <rig_check.png>`.

## 1. Full `rig.json` v2 Schema & Example

```json
{
  "version": 2,
  "canvas": [320, 420],
  "groups": {
    "body": {
      "pivot": [160, 390],
      "breathY": -2.2,
      "breathScaleY": 0.008
    },
    "head": {
      "parent": "body",
      "pivot": [160, 228],
      "swayDeg": 1.6,
      "nodY": 1.0
    }
  },
  "parts": [
    { "id": "back_hair", "file": "layers/back_hair.png", "kind": "png", "zIndex": 0, "group": "head", "pivot": [160, 120], "blendMode": "sheet" },
    { "id": "cape_back", "file": "layers/cape_back.png", "kind": "png", "zIndex": 1, "group": "body", "pivot": [160, 240], "blendMode": "sheet", "meshCols": 12, "meshRows": 10 },
    { "id": "body", "file": "layers/body.png", "kind": "png", "zIndex": 2, "group": "body", "pivot": [160, 320] },
    { "id": "face", "file": "layers/face.png", "kind": "png", "zIndex": 3, "group": "head", "pivot": [160, 165] },
    { "id": "sclera_R", "file": "layers/sclera_R.svg", "kind": "svg", "zIndex": 4, "group": "head", "clipBy": "aperture_R" },
    { "id": "iris_R", "file": "layers/iris_R.svg", "kind": "svg", "zIndex": 5, "group": "head", "clipBy": "aperture_R" },
    { "id": "hair_bangs", "file": "layers/hair_bangs.png", "kind": "png", "zIndex": 18, "group": "head", "pivot": [160, 95] },
    { "id": "gold_chain_R", "file": "layers/gold_chain_R.png", "kind": "png", "zIndex": 19, "group": "head", "pivot": [96, 178] },
    { "id": "silk_ribbon_L", "file": "layers/silk_ribbon_L.png", "kind": "png", "zIndex": 20, "group": "head", "pivot": [224, 150] }
  ],
  "eyes": {
    "range": { "lookX": [-5, 5], "lookY": [-3, 3] },
    "R": {
      "apertureId": "aperture_R",
      "apertureShapeId": "ap_R",
      "gazeClass": "gazeR",
      "lidUpperId": "lashes_upper_R",
      "lidLowerId": "lashes_lower_R",
      "browId": "brow_R",
      "apertureOpenPath": "M 106 164 Q 126 144 146 164 Q 126 184 106 164 Z",
      "apertureClosedPath": "M 106 168 Q 126 168 146 168 Q 126 168 106 168 Z",
      "lidUpperOpenPath": "M 104 164 Q 126 142 148 164",
      "lidUpperClosedPath": "M 104 168 Q 126 170 148 168"
    },
    "L": {
      "apertureId": "aperture_L",
      "apertureShapeId": "ap_L",
      "gazeClass": "gazeL",
      "lidUpperId": "lashes_upper_L",
      "lidLowerId": "lashes_lower_L",
      "browId": "brow_L",
      "apertureOpenPath": "M 174 164 Q 194 144 214 164 Q 194 184 174 164 Z",
      "apertureClosedPath": "M 174 168 Q 194 168 214 168 Q 194 168 174 168 Z",
      "lidUpperOpenPath": "M 172 164 Q 194 142 216 164",
      "lidUpperClosedPath": "M 172 168 Q 194 170 216 168"
    }
  },
  "mouth": {
    "closedId": "mouth_closed",
    "openId": "mouth_open"
  },
  "chains": [
    {
      "id": "cape_L",
      "partId": "cape_back",
      "group": "body",
      "material": "cape",
      "sheetGroup": "cape",
      "pinRoot": true,
      "radius": 46,
      "points": [[92, 236], [82, 286], [74, 342], [68, 398]]
    },
    {
      "id": "cape_C",
      "partId": "cape_back",
      "group": "body",
      "material": "cape",
      "sheetGroup": "cape",
      "pinRoot": true,
      "radius": 46,
      "points": [[160, 238], [160, 290], [160, 346], [160, 400]]
    },
    {
      "id": "cape_R",
      "partId": "cape_back",
      "group": "body",
      "material": "cape",
      "sheetGroup": "cape",
      "pinRoot": true,
      "radius": 46,
      "points": [[228, 236], [238, 286], [246, 342], [252, 398]]
    },
    {
      "id": "earring_chain_R",
      "partId": "gold_chain_R",
      "group": "head",
      "material": "metal_chain",
      "pinRoot": true,
      "radius": 24,
      "points": [[96, 178], [96, 208], [96, 238], [96, 268]]
    },
    {
      "id": "ribbon_L",
      "partId": "silk_ribbon_L",
      "group": "head",
      "material": "silk_ribbon",
      "pinRoot": true,
      "radius": 32,
      "points": [[224, 152], [236, 198], [248, 246], [258, 294]]
    }
  ],
  "idle": {
    "loopSeconds": 6.0,
    "blinkIntervalSec": 3.8,
    "gazeWander": true,
    "ambientWind": { "speed": 65, "angleDeg": 12, "gustAmp": 0.45, "gustFreqHz": 0.33 }
  }
}
```

### Field Reference

- **`groups`:** Hierarchical rigid transforms (`parent`, `pivot: [x, y]`, `breathY`, `breathScaleY`, `swayDeg`, `nodY`). The `head` group also tilts subtly toward mouse gaze.
- **`parts`:** Strictly increasing `zIndex` order.
  - `id`: unique part ID; `file`: path relative to `<out>` (`layers/...`); `kind`: `"png"` or `"svg"`; `zIndex`: strictly ascending integer.
  - `group`: parent rigid group; `pivot`: reference `[x, y]`; `clipBy` (SVG): `<clipPath id>` reference (e.g. `"aperture_R"`).
  - `blendMode` (PNG soft-body): default `"isolated"` (single chain or separate hair/ornament locks); `"sheet"` for wide continuous fabric or back hair.
  - `meshCols` / `meshRows`: optional LBS mesh resolution (defaults adaptively to 8–14 by aspect ratio).
- **`eyes`:** Supports path-interpolated blink (`apertureOpenPath`/`apertureClosedPath`, `lidUpperOpenPath`/`lidUpperClosedPath`) or ellipse-squeeze blink (`openCenterY`, `openRy`, `closedY`); `range` bounds `lookX`/`lookY` translation.
- **`chains`:** Each chain defines `id`, `partId`, `group` (usually matching the part), `material` (one of 8 presets), `points` (`>= 2` root-to-tip `[x, y]` pixels; 4–6 recommended), `radius` (capsule influence radius, default 38), `pinRoot` (default `true`, pins `points[0]` strictly to parent group), plus optional `sheetGroup` and `overrides`.

## 2. Eight Physical Material Presets

The physics solver decouples dry `mass` (gravity/inertia) from aerodynamic surface area (`windCatch`, scaling with segment length), while normal-axis fluid `addedMass` shapes billowing drag without skewing static rest deflection.

| `material` | Type | `mass` | `windCatch` | Breeze (140 px/s) | Blast (750–850 px/s) | Best For |
|---|---|---:|---:|---|---|---|
| `metal_chain` | Metal chain | `6.5` | `0.26` | Nearly vertical (~1–3°) | Heavy pendulum (~14–24°), drops back fast | Gold/silver chains, metal earrings, pocket-watch chains, sword charms |
| `heavy_tassel` | Heavy tassel | `3.2` | `0.62` | Slight sway (~5–8°) | Weighted swing with heavier tip (`massTipRatio=1.3`) | Thick cord tassels, jade pendants, heavy fringe, belt tails |
| `cape` | Heavy cape | `1.9` | `0.92` | Slow roll (~13–18°) | Full billowing lift with air damping & lag | Cloaks, wide capes, heavy coat hems, mantles |
| `long_hair` | Smooth long hair | `1.3` | `0.58` | Soft flow (~10–16°) | Firm roots, lively streaming tips (tapered stiffness) | Long back hair, sidelocks, ponytails, long bangs |
| `soft_cloth` | Soft fabric | `1.0` | `0.88` | Light ripple (~22–30°) | Pronounced billowing and soft folds | Pleated skirts, sheer sleeves, scarves, aprons |
| `silk_ribbon` | Silk ribbon | `0.45` | `0.95` | Strong flutter (~40–52°) | High airy waves with strong lift (`addedMass=1.45`) | Ribbons, hair ties, light sashes, flowing gossamer |
| `feather` | Light feather | `0.28` | `0.92` | Lifts effortlessly (~44–56°) | Elastic shaft, ultra-light tip (`gravityScale=0.24`) | Feather headwear, wing accents, fluffy tail tips |
| `antenna` | Springy ahoge | `0.55` | `0.58` | Bouncy wobble (~20–28°) | High root stiffness (`rootEI=4.5e6`), snaps back fast | Ahoge, antennae, upright animal ear tips, perky hair tufts |

> **Warning:** Match preset to real physical mass — never tag every dangling part as `silk_ribbon`. Assigning `silk_ribbon` or `feather` to metal chains causes floaty motion and immediately fails the `physics_mass_order` QA gate.

### Optional `overrides` Keys

Override sparingly only when a preset needs minor tuning (all finite numbers; mass/ratios `> 0`, drag/damping `>= 0`):
- Mass distribution: `mass`, `massTipRatio`, `massTaperPower`, `gravityScale`
- Bending stiffness & damping: `rootEI`, `eiTipRatio`, `eiTaperPower`, `bendDamping`, `maxAngleDeg`
- Aerodynamics & inertia: `windCatch`, `normalDrag`, `linearDrag`, `tangentDragRatio`, `addedMass`, `airDamping`, `worldInertia`

## 3. Multi-Chain Sheet Mode (`blendMode: "sheet"` + `sheetGroup`)

Wide capes, skirts, scarves, and full back hair distort if driven by a single chain, yet fold and self-intersect if driven by uncoupled chains. **Use `sheet` only for continuous fabrics or full back hair — split front bangs/sidelocks into individual `"isolated"` layers so bangs do not deform as one sheet.** Setup:

1. Set `"blendMode": "sheet"` on the PNG part (optional `"meshCols": 12, "meshRows": 10`).
2. Place **2–4 evenly spaced parallel bone chains** left-to-right across the fabric (roots along collar/shoulder/hairline with `pinRoot: true`).
3. Assign one shared `"sheetGroup"` (e.g. `"cape"` or `"back_hair"`) so the solver adds lateral weft constraints and anti-crossing projection — letting hairdryer wind billow locally without tearing or tangling.
4. Use **4–5 points** (3–4 segments, ~40–70 px per segment) following the actual pixel centerline, with roots anchored snugly on the collar or hairline for seamless seams.
