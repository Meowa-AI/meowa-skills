# Image tools

Use `meowa.py tools <action>` for image post-processing, editing, cloning, consistent upgrades, 8-direction turnarounds, background removal, seamless looping, normal maps, and image analysis.

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| Edit still image (pixel or HD) | `meowa.py tools edit` | Supports `--region-markup`, `--reference-markups`, free native removal on Image 2.5/2.6 |
| Clone 1/4/9/16/25/36 grid sheet | `meowa.py tools clone` (optional `tools clone-prompt`) | Keeps full grid sheet intact |
| Consistent upgrades / variants | `meowa.py tools upgrade-prompts` → `tools upgrade` | 1–8 coherent variants from one source |
| Eight-direction turnaround | `meowa.py tools multi-view` | Still 8-direction sheet (mirrored left/right) |
| Remove background | `meowa.py tools remove-bg` | Static image, GIF/WebP animation, or MP4 video |
| Seamless loop (1-axis or 4-way) | `meowa.py tools seamless-loop` | `basic`, `full`, or `texture` (optional `--crop-only`) |
| Universal Split | `meowa.py tools layer-split` | 2–6 aligned layers, optional background |
| AI normal map (static ≤ 512×512) | `meowa.py tools normal-map` | OpenGL normal PNG; start with free `scripts/normal-map.py` first |
| Image analysis | `meowa.py tools analyze` | Free-form text or custom JSON schema (`standard\|medium\|advanced`) |

## Still-Image Editing (`tools edit`)

```bash
python3 skills/game-assets/meowa.py tools edit \
  --source ./hero.png \
  --prompt "Replace the wooden shield with a round bronze shield while preserving the pose" \
  --style-mode pixel --model nano-banana --resolution 1K --aspect-ratio auto \
  --remove-bg standard --output-dir ./outputs/hero-edit
```

- **Mode defaults:** `--style-mode pixel` → `nano-banana` / `1K`; `--style-mode hd` → `image-2.5` / `2K`.
- **Background removal:** defaults to `standard` (pass `none` to keep background; Image 2.5/2.6 and `nano-banana-3` support `none|standard` free; `advanced` is `nano-banana` only).
- **Pixel flags:** `--strict` (exact structure preservation), `--regional-pixelation` (per-region pixel sizing, mutually exclusive with `--strict`), `--multi-pixelation` / `--no-multi-pixelation` (3 candidates at no extra cost).
- **Region markup:** `--region-markup @markup.json` and `--reference-markups @refs.json` (max 7).
- **Mask-guided edit:** For a user-supplied binary mask, call `meowa.py image generate --model nano-banana --ref ./original.png --ref ./mask.png --prompt "..."`.

## Clone Assets (`tools clone`)

```bash
python3 skills/game-assets/meowa.py tools clone \
  --ref ./potion.png --count 4 \
  --prompt "Match reference 1 style and layout; generate 4 distinct potion bottles." \
  --style-mode pixel --model image-2.5 --quality detailed --resolution 1K \
  --output-dir ./outputs/potions-4
```

- `--count`: `1, 4, 9, 16, 25, 36` grid cells (use `--count 1` for a single composite sheet containing N objects).
- `--skip-prompt-optimization` defaults to **true** (pass `--no-skip-prompt-optimization` or call `tools clone-prompt` explicitly).
- Defaults: `image-2.5`, `1K`, `detailed`, `--remove-bg standard` (`nano-banana` defaults `--remove-bg` to `none`; `nano-banana` and `nano-banana-3` accept only `--quality standard`). For mismatched input dimensions, set `--cell-width`, `--cell-height`, and `--fit-mode pad|crop`.

## Consistent Upgrades & Variants (`tools upgrade`)

```bash
# Step 1: Draft editable variant prompts (free)
python3 skills/game-assets/meowa.py tools upgrade-prompts \
  --source ./sword.png --prompt "Three increasingly ornate weapon tiers" --count 3 --language en

# Step 2: Generate reviewed variants (1–8 repeatable --prompt flags)
python3 skills/game-assets/meowa.py tools upgrade \
  --source ./sword.png \
  --prompt "Reinforced bronze crossguard while preserving style" \
  --prompt "Engraved silver blade and blue jewel pommel" \
  --prompt "Ornate golden relic blade with crystal core" \
  --style-mode pixel --remove-bg none --output-dir ./outputs/sword-tiers
```

- Mode defaults: `pixel` → `nano-banana` / `1K`; `hd` → `image-2.5` / `2K`; `--remove-bg none`.

## Eight-Direction Turnaround (`tools multi-view`)

```bash
python3 skills/game-assets/meowa.py tools multi-view \
  --source ./character.png --style-mode pixel --resolution 1K --direction vertical \
  --prompt "Walking pose with legs striding apart" --output-dir ./outputs/multiview
```

- Defaults: `--style-mode hd`, `--resolution 1K`, `--direction vertical` (`horizontal|vertical`), `--direction-mode mirror`, `--remove-bg standard`.
- Left/right views are mirrored. For an asymmetric 360° turnaround, use `meowa.py anim v2 --first-frame ./character.png --prompt "Keep appearance fixed and rotate smoothly 360 degrees in place" --frames 32 --animation-mode loop`.

## Background Removal (`tools remove-bg`)

```bash
python3 skills/game-assets/meowa.py tools remove-bg \
  --source ./asset.png --style-mode pixel --remove-bg advanced --bg-color '#646464' \
  --output-dir ./outputs/cutout
```

- **Static images:** `hd` defaults to `--remove-bg standard` (Self-developed matting model, 2 cr; `advanced` General, 5 cr). `pixel` defaults to `--remove-bg standard` (Self-developed matting model, 2 cr); `advanced` (Complex, 10 cr) requires a solid `--bg-color #RRGGBB`.
- **Animated GIF/WebP & MP4 videos (up to 120 frames, pixel ≤ 256×256/frame):** Both `pixel` and `hd` use the same two tiers as Frame Animation and default to `--remove-bg advanced` (Self-developed matting model, frame-by-frame, no batch size or `--bg-color` needed, flat `5*ceil(N/16)` credits regardless of resolution). Use `--remove-bg standard` (General) for batched removal (5 cr/batch, `--remove-bg-batch-size 2|4|8|16`, default `16`).
- `--preserve-translucency` (default false) preserves soft alpha in pixel mode at no extra cost (HD always preserves soft alpha).
- Animated GIF, WebP, and MP4 upload directly and return lossless WebP (MP4 audio omitted).

## Seamless Loops (`tools seamless-loop`)

```bash
python3 skills/game-assets/meowa.py tools seamless-loop \
  --source ./background.png --mode texture --direction horizontal --resolution 1K \
  --output-dir ./outputs/loop-bg
```

- `--mode`: `basic` (single axis, default), `full` (edge crop + loop), or `texture` (four-way seamless). `--direction`: `horizontal` (default) or `vertical`. `--crop-only` performs server-side seam prep without AI generation.
- Validate by repeating the output at least twice along the loop axis.

## Universal Split (`tools layer-split`)

See [worked examples and placement](../tutorials/layer-split/README.md) for the source image, exact prompts and object coordinates.

```bash
python3 skills/game-assets/meowa.py tools layer-split --source scene.png \
  --layers '[{},{"prompt":"cat"},{"prompt":"hat"}]' --style-mode pixel --resolution 1K
```

- Pass **2–6 layer objects** per run in bottom-to-top order as JSON or `@layers.json`. For >6 parts (e.g. Live2D characters), split iteratively across multiple passes from the original image or from individual sub-layers.
- Layer 0 defaults to a background. For transparent character parts, set `"role":"foreground"` on the first layer and omit the backdrop. Each layer accepts a name and prompt. Foregrounds can include a hex color and normalized marks such as `{"type":"rect","bbox":[0.2,0.1,0.8,0.9]}` or `{"type":"brush","points":[[0.3,0.2],[0.4,0.5]],"stroke_width":0.05}` in a `marks` array.
- **Localized focus/mask split (`--region`):** Pass `--region x1,y1,x2,y2` (normalized `[0,1]`), a JSON region (`{"bbox":[...],"marks":[...]}` or marks list supporting `rect`/`brush`/`erase`), or `@region.json` to crop/mask the input non-destructively before splitting (concentrating 1K/2K resolution on small regions such as a head or eyes). Job metadata returns `source_size` and `output_bbox` (`[left, top, right, bottom]` in source pixels) for exact canvas placement.
- The defaults are `--style-mode hd` and `--resolution 1K`. Pixel mode enlarges small inputs with nearest-neighbor sampling for 1K or 2K generation, then applies Perfect Pixelation to reduce each layer to the source grid. Both modes use the same pricing.

## Normal Maps (`tools normal-map` vs Local `scripts/normal-map.py`)

Both modes output an RGBA PNG at source size in OpenGL convention (x right, y up, z toward viewer), preserving source alpha with flat `(128, 128, 255)` on transparent pixels (invert green for DirectX). **Start with free local mode** (`scripts/normal-map.py`, supports single PNG or frame directory; see [Local tools](local-tools.md)); switch to AI mode for hero static assets (≤ 512×512) needing semantic 3D form:

```bash
python3 skills/game-assets/meowa.py tools normal-map \
  --source ./sprite.png --style-mode pixel --output-dir ./outputs/normal-maps
```

- `--style-mode pixel` (default) pairs AI depth with pixel-aligned silhouette rounding; `hd` produces smooth painted normals. AI mode uses Nano Banana 3 (fixed model, 10 credits per job). If silhouette alignment fails, credits refund automatically — fall back to local mode.

## Image Analysis (`tools analyze`)

```bash
python3 skills/game-assets/meowa.py tools analyze \
  --source ./character.png \
  --prompt "Describe the character's visible appearance and pose" \
  --quality medium \
  --output-format '[{"key":"appearance","description":"Visible appearance"},{"key":"pose","enum":["standing","sitting","unclear"]}]' \
  --output-dir ./outputs/analysis
```

Accepts JPEG/PNG/WebP up to 10 MiB. `--quality`: `standard`, `medium` (default), or `advanced`. Omit `--output-format` for free-form text or supply a JSON schema array.
