# Image Tools

Use `python3 <skill-dir>/meowa.py tools <action>` for still-image editing, grid cloning, consistent upgrades, 8-direction turnarounds, background removal, Universal Split (2–6 layers), seamless looping, AI normal maps, and structured image analysis. Use `--quote` before submitting to check live credit pricing.

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| Edit still image (pixel or HD) | `tools edit` | Supports `--region-markup`, `--reference-markups`, free native removal on Image 2.5/2.6 & `nano-banana-3` |
| Clone 1/4/9/16/25/36 grid sheet | `tools clone` (optional `tools clone-prompt`) | Keeps full grid sheet intact |
| Consistent upgrades / variants | `tools upgrade-prompts` → `tools upgrade` | 1–8 coherent variants from one source (`nano-banana\|image-2.5` only) |
| Eight-direction turnaround | `tools multi-view` | Still 8-direction sheet (mirrored left/right by default) |
| Remove background | `tools remove-bg` | Static image, GIF/WebP animation, or MP4 video |
| Universal Split (2–6 layers) | `tools layer-split` | Aligned PNG layers with optional background & `rect`/`brush`/`erase` marks |
| Seamless loop (1-axis or 4-way) | `tools seamless-loop` | `basic`, `full`, or `texture`; supports `--model nano-banana\|nano-banana-3` & `--crop-only` |
| AI normal map (static `≤512×512`) | `tools normal-map` | OpenGL normal PNG; start with free offline `scripts/normal-map.py` first |
| Image analysis | `tools analyze` | Free-form text or custom JSON schema (`standard\|medium\|advanced`) |

## Still-Image Editing (`tools edit`)

```bash
python3 <skill-dir>/meowa.py tools edit \
  --source ./hero.png \
  --prompt "Replace the wooden shield with a round bronze shield while preserving the pose" \
  --style-mode pixel --model nano-banana --resolution 1K --aspect-ratio auto \
  --remove-bg standard --output-dir ./outputs/hero-edit
```

- **Style-mode defaults:** `--style-mode pixel` → `nano-banana` / `1K`; `--style-mode hd` → `image-2.5` / `2K`. Supported models: `image-2.5`, `image-2.6`, `nano-banana`, `nano-banana-3`.
- **Aspect ratio:** `--aspect-ratio auto|1:1|3:4|4:3|9:16|16:9` (default `auto`).
- **Background removal:** defaults to `standard` (pass `--remove-bg none` to keep background). `image-2.5`, `image-2.6`, and `nano-banana-3` support free native `none|standard` (`advanced` is `nano-banana` only).
- **Pixel flags:** `--strict` (exact structure preservation; avoid on large pose changes), `--regional-pixelation` (per-region pixel sizing, mutually exclusive with `--strict`), `--multi-pixelation` / `--no-multi-pixelation` (3 candidates at no extra cost).
- **Region markup:** `--region-markup @markup.json` and `--reference-markups @refs.json` (max 7).
- **Mask-guided edit:** for a user-supplied binary mask, call `meowa.py image generate --model nano-banana --ref ./original.png --ref ./mask.png --prompt "..."`.

## Clone Assets (`tools clone`)

```bash
python3 <skill-dir>/meowa.py tools clone \
  --ref ./potion.png --count 4 \
  --prompt "Match reference 1 style and layout; generate 4 distinct potion bottles." \
  --style-mode pixel --model image-2.5 --quality detailed --resolution 1K \
  --output-dir ./outputs/potions-4
```

- `--count`: `1, 4, 9, 16, 25, 36` grid cells (use `--count 1` for a single composite sheet).
- `--skip-prompt-optimization` defaults to **true** (pass `--no-skip-prompt-optimization` or call `tools clone-prompt` explicitly).
- **Model-dependent defaults:** `image-2.5` / `image-2.6` default to `--quality detailed` and `--remove-bg standard`; `nano-banana` defaults to `--quality standard` and `--remove-bg none`; `nano-banana-3` defaults to `--quality standard` and `--remove-bg standard`. Both `nano-banana` and `nano-banana-3` accept only `--quality standard` (passing `detailed`/`ultimate` fails locally).
- For mismatched input dimensions, set `--cell-width`, `--cell-height`, and `--fit-mode pad|crop` (default `pad`).

## Consistent Upgrades & Variants (`tools upgrade`)

```bash
# Step 1: Draft editable variant prompts (free)
python3 <skill-dir>/meowa.py tools upgrade-prompts \
  --source ./sword.png --prompt "Three increasingly ornate weapon tiers" --count 3 --language en

# Step 2: Generate reviewed variants (1–8 repeatable --prompt flags)
python3 <skill-dir>/meowa.py tools upgrade \
  --source ./sword.png \
  --prompt "Reinforced bronze crossguard while preserving style" \
  --prompt "Engraved silver blade and blue jewel pommel" \
  --prompt "Ornate golden relic blade with crystal core" \
  --style-mode pixel --remove-bg none --output-dir ./outputs/sword-tiers
```

- **Mode defaults & model limit:** `pixel` → `nano-banana` / `1K`; `hd` → `image-2.5` / `2K`; `--remove-bg none`. Only `nano-banana` and `image-2.5` are supported on `tools upgrade`.

## Eight-Direction Turnaround (`tools multi-view`)

```bash
python3 <skill-dir>/meowa.py tools multi-view \
  --source ./character.png --style-mode pixel --resolution 1K --direction vertical \
  --prompt "Walking pose with legs striding apart" --output-dir ./outputs/multiview
```

- **Defaults:** `--style-mode hd`, `--resolution 1K` (`1K|2K`), `--direction vertical` (`horizontal|vertical`), `--direction-mode mirror` (`mirror|full`), `--remove-bg standard` (`none|standard|advanced`). Optional `--aspect-ratio` and `--size`.
- Left/right views are mirrored under `mirror`. For an asymmetric 360° turnaround, use `meowa.py anim v2 --first-frame ./character.png --prompt "Keep appearance fixed and rotate smoothly 360 degrees in place" --frames 32 --animation-mode loop`.

## Background Removal (`tools remove-bg`)

```bash
python3 <skill-dir>/meowa.py tools remove-bg \
  --source ./asset.png --style-mode pixel --remove-bg advanced --bg-color '#646464' \
  --output-dir ./outputs/cutout
```

- **Static images:** both `hd` and `pixel` default to `--remove-bg standard` (self-developed matting model). In `hd`, `advanced` uses the general model; in `pixel`, `advanced` (complex cutout) requires a solid `--bg-color #RRGGBB`. Quote with `--quote` before submitting.
- **Animated GIF/WebP & MP4 videos (up to 120 frames; pixel `≤256×256`/frame):** both `pixel` and `hd` default to `--remove-bg advanced` (self-developed per-frame matting; flat per-16-frame tier regardless of resolution, no `--remove-bg-batch-size` or `--bg-color` tuning needed). Use `--remove-bg standard` for batched general removal (`--remove-bg-batch-size 2|4|8|16`, default `16`).
- `--preserve-translucency` (default false) preserves soft alpha in pixel mode at no extra cost (HD always preserves soft alpha).
- Animated GIF, WebP, and MP4 upload directly and return lossless WebP (MP4 audio omitted).

## Universal Split (`tools layer-split`)

See [../tutorials/layer-split/character-layer-split.md](../tutorials/layer-split/character-layer-split.md) for character/outfit layer splitting (foreground-only layers, pixel outline preservation, `marks`/`--region` focus) and [../tutorials/layer-split/map-layer-split.md](../tutorials/layer-split/map-layer-split.md) for end-to-end map/scene batch splitting (HD vs. pixel rules, non-overlapping category batching, mask guidance, and avoiding serial-split degradation).

```bash
python3 <skill-dir>/meowa.py tools layer-split --source scene.png \
  --layers '[{},{"prompt":"cat"},{"prompt":"hat"}]' --style-mode pixel --resolution 1K --quote
```

- Pass **2–6 layer objects** per run in bottom-to-top order as inline JSON or `@layers.json`. For >6 parts or follow-up passes, start from the pristine original image (with `--region` or `marks`); only when subdividing complex character/Live2D parts should you split one level further from a sub-layer — avoid multi-hop `A → B → C` serial chains.
- Layer 0 defaults to a background; for transparent character parts without a paid backdrop, set `"role":"foreground"` on the first layer.
- Each layer accepts `name` and `prompt`. Foreground layers can include a hex `color` and up to 64 normalized `marks` in `[0, 1]` coordinates:
  - Rectangle: `{"type":"rect","bbox":[0.2,0.1,0.8,0.9]}`
  - Brush stroke: `{"type":"brush","points":[[0.3,0.2],[0.4,0.5]],"stroke_width":0.05}`
  - Eraser stroke (carves out previous brush marks): `{"type":"erase","points":[[0.35,0.3],[0.38,0.35]],"stroke_width":0.04}`
- **Localized focus/mask split (`--region`):** Pass `--region x1,y1,x2,y2` (normalized `[0, 1]`), a JSON region (`{"bbox":[...],"marks":[...]}` or marks list supporting `rect`/`brush`/`erase`), or `@region.json` to crop/mask the input non-destructively before splitting (concentrating 1K/2K resolution on small regions such as a head or eyes). Job metadata returns `source_size` and `output_bbox` (`[left, top, right, bottom]` in source pixels) for exact canvas placement.
- **Defaults:** `--style-mode hd`, `--resolution 1K` (`1K|2K`). Pixel mode enlarges small inputs with nearest-neighbor sampling for 1K/2K generation, then applies Perfect Pixelation to restore each layer to the source grid. Transparent source images are supported.

## Seamless Loops (`tools seamless-loop`)

```bash
python3 <skill-dir>/meowa.py tools seamless-loop \
  --source ./background.png --mode texture --direction horizontal --resolution 1K \
  --output-dir ./outputs/loop-bg
```

- **Options:** `--mode basic|full|texture` (default `basic`; `texture` = four-way seamless), `--direction horizontal|vertical` (default `horizontal`), `--resolution 1K|2K` (default `1K`), optional `--model nano-banana|nano-banana-3`, `--region-percent` (default `30.0`), `--full-edge-crop-percent` (default `15.0`), `--restore-shifted` (default true), `--crop-only` (server-side seam prep without AI generation).
- Validate by repeating the output at least twice along the loop axis.

## Normal Maps (`tools normal-map` vs Offline `scripts/normal-map.py`)

Both modes output an OpenGL RGBA normal PNG (x right, y up, z toward viewer) at source dimensions, preserving source alpha with flat `(128, 128, 255)` on transparent pixels (invert green for DirectX). **Start with free offline mode** (`scripts/normal-map.py`, supports single PNG or frame folders; see [local-tools.md](local-tools.md)); escalate to AI mode for hero static sprites (`≤512×512`) needing semantic 3D form:

```bash
python3 <skill-dir>/meowa.py tools normal-map \
  --source ./sprite.png --style-mode pixel --output-dir ./outputs/normal-maps
```

- `--style-mode pixel` (default) pairs AI depth with pixel-aligned silhouette rounding; `hd` produces smooth painted normals. If silhouette alignment fails, credits refund automatically — fall back to offline `scripts/normal-map.py`.

## Image Analysis (`tools analyze`)

```bash
python3 <skill-dir>/meowa.py tools analyze \
  --source ./character.png \
  --prompt "Describe the character's visible appearance and pose" \
  --quality medium \
  --output-format '[{"key":"appearance","description":"Visible appearance"},{"key":"pose","enum":["standing","sitting","unclear"]}]' \
  --output-dir ./outputs/analysis
```

Accepts JPEG/PNG/WebP up to 10 MiB. `--quality`: `standard`, `medium` (default), or `advanced`. Omit `--output-format` for free-form text or supply a JSON schema array.
