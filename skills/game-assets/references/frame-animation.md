# Frame Animation

Use `python3 <skill-dir>/meowa.py anim <action>` only after the source still asset is visually approved. For end-to-end character design, canvas/padding sizing, playback verification, post-processing, alignment, and game integration tutorials, start at [../tutorials/frame-animation/README.md](../tutorials/frame-animation/README.md).

For reusable pixel actions, [turn approved Meowa animations into a template](../tutorials/frame-animation/animation-to-template.md), [build from supplied frames](../tutorials/frame-animation/custom-reskin-templates.md) or [apply a published template](pixel-and-hd-assets.md#custom-character-actions). Use `anim frame-edit` for a one-off edit of an existing clip.

## Pre-Generation Confirmation Gate (Before Spending Credits)

**Do not jump straight into paid frame animation generation.** Unless the user has already stated these choices or they are unambiguously clear from the current project (e.g. established camera/facing specs or engine setup), confirm them with the user before running `anim skeleton`, `anim v2`, `anim omni-ref`, `anim v1`, or `anim frame-edit`:

1. **Game perspective & camera angle (critical for `anim skeleton`):** side-scroller (`--camera-preset side`, `0°` flat horizontal), classic 3/4 RPG (`topdown`, `25°` — backend default), steep overhead (`overhead`, `55°`), or bird's-eye (`birdseye`, `80°`). **Side-scrolling games MUST pass `--camera-preset side` explicitly.**
2. **Direction count, facing & cost tradeoff:** explicitly ask how many directions the user needs — `single` (default matching Meowa Web; specify `--single-direction E` right / `W` left / `S` front / `N` back, matching the source sprite), `4dir`, `8dir`, or `custom` — and whether left/right mirroring (`--mirror` / `--no-mirror`) is acceptable. **Always explain the resolution/cost gap:** `1080p`/`1080p_full` costs substantially more than `480p`/`720p`. For experiments/prototypes, recommend starting with **`single`** (`480p`/`720p`) or **`4dir`** (`720p+`); **`8dir`** (or 5–9 `custom` cells) **requires `1080p`+** for sufficient per-panel clarity.
3. **Art mode & resolution:** `pixel` vs. `hd`, and resolution tier (`480p` / `720p` / `1080p` / `1080p_full`). For multi-action sets, prototype **1 representative clip** at an agreed resolution before batching.
4. **Action, duration/frames & loop mode:** exact motion intent, duration/frames (`--duration 2|3|4` for `anim skeleton`, where looping follows the motion preset; `--frames`/`--duration` and `loop` vs. `non_loop` for `anim v2`), and mannequin body type (`chibi` vs. `realistic` for `anim skeleton`).
5. **Background / cutout & live quote:** green screen (`--remove-bg none --bg-color '#00b140'`) vs. paid matting (`standard`/`advanced`) vs. promo solid backdrop, plus live `--quote` credits (compare tiers when choosing between `480p`/`720p`/`1080p`).
6. **Visual approval before paying:**
   - For **`anim skeleton`**: run zero-credit **`anim skeleton-preview`** first (PNG contact sheet and/or looping WebP) with the exact chosen camera preset, facing, body type, and motion, show it to the user, and confirm the motion, view angle, and facing are right before submitting `anim skeleton`.
   - For **`anim v2` / `anim omni-ref`**: show the exact padded starting image (and last frame or reference video) and confirm facing, canvas margins, and prompt first.

## Recommended Route Priority

1. **Humanoid core actions (walk, run, idle, jump, attack, cast) → `anim skeleton` first:** searches/uses built-in 3D skeleton motion presets, previews the white mannequin via `anim skeleton-preview`, then generates single- or multi-direction animations. **Prefer mirror mode** (`mirror: true`, default on `4dir`/`8dir`, markedly sharper per-panel quality). Stability ranking: **`single` > `4dir` > `8dir`**. Server automatically runs AI prompt compilation.
2. **Reference-video motion transfer → `anim omni-ref`:** download or record a clean motion clip online and drive your character with the same timing/arc. Polish prompt first with `anim omni-ref-prompt`.
3. **Prompt-driven / first+last frame / non-humanoid / local-region → `anim v2`:** maximum creative freedom driven by prompt (creatures, VFX, custom moves, pose transitions, `--local-region`, optional synced WAV). Polish prompt first with `anim v2-prompt` or `--optimize-prompt`.

> **Tip:** All three modes benefit strongly from **AI prompt polishing** (`anim skeleton` compiles automatically; `anim omni-ref` uses `anim omni-ref-prompt`; `anim v2` uses `anim v2-prompt` or `--optimize-prompt`).

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| 3D Skeleton (humanoid default) | `anim skeleton-search`, `anim skeleton-catalog`, `anim skeleton-motion`, `anim skeleton-preview`, `anim skeleton-download`, `anim skeleton` | Search/inspect presets, preview zero-credit white mannequin (`png`/`webp`), optionally download white-body/motion GLBs, then generate (`single`, `4dir`, `8dir`, `custom`) |
| Omni-Reference motion transfer | `anim omni-ref-prompt`, `anim omni-ref` | 0–1 reference video/GIF/WebP + 0–3 images with `@` slot syntax |
| Frame Animation V2 (highest freedom) | `anim v2-prompt`, `anim v2` | First frame, first+last transition, or `--local-region`; optional synced WAV |
| Animated-frame reskin | `anim frame-edit` | Reskins an existing GIF/WebP while preserving frame timing |
| Paper-doll equipment split | `anim equipment-split` | Lifts worn items out of an animation as aligned transparent strips |
| Legacy Frame Animation V1 & Keyframes | `anim v1`, `anim v1-prompt`, `anim v1-remove-bg`, `anim keyframes` | Legacy V1 route (minimal pixel idles or explicit keyframe interpolation) |

For deterministic blade trails, afterimages, flying swords, or pixel VFX on existing frames, use the offline [VFX Workshop](../vfx/README.md). For seamless background loops, see [image-tools.md](image-tools.md).

## Source Preparation Checklist

1. **Action-ready first pose:** start from the action's ready pose (e.g. weapon raised for attack, legs split for walk/run), not a neutral standing pose. Refine poses with `meowa.py tools edit` first.
2. **Compact pixel sprites + directional padding:** keep pixel characters `≤128×128` whenever practical (V2 Pixel input long edge including padding must stay `≤320px`; uniform `--padding N` expands the image into a square canvas of `max(width, height) + N`, not `N` per side), then add only the margin needed for the motion path.
3. **Padding mutual exclusion (exit code 2 trap):** use **either** uniform `--padding N` **or** directional `--padding-top/--padding-bottom/--padding-left/--padding-right` (with `--padding-alignment`) — **never combine both in the same command**. Avoid double-padding if you already expanded the canvas locally.
4. **Prompt optimization vs `--idempotency-key` (exit code 2 trap):** on `anim v2`, passing `--optimize-prompt` together with `--idempotency-key` exits with code 2 (because server-side prompt polishing is non-deterministic across retries). Either omit `--optimize-prompt` (which auto-disables polishing when `--idempotency-key` is supplied) or polish once with `anim v2-prompt` and submit verbatim with `--no-optimize-prompt --idempotency-key <key>`.

## Frame Animation V2 (`anim v2`)

```bash
# Optional prompt polish (zero generation credits; returns polished prompt text)
python3 <skill-dir>/meowa.py anim v2-prompt \
  --first-frame ./character.png \
  --prompt "Character performs one rightward sword slash and returns to the starting stance" \
  --style-mode pixel --resolution 480p --frames 16 --animation-mode loop \
  --language en

# Generate V2 (or pass polished text verbatim with --no-optimize-prompt --idempotency-key KEY)
python3 <skill-dir>/meowa.py anim v2 \
  --first-frame ./character.png \
  --prompt "Character performs one rightward sword slash and returns to the starting stance" \
  --style-mode pixel --resolution 480p --frames 16 --animation-mode loop \
  --remove-bg none --bg-color '#00b140' \
  --padding 16 --padding-alignment center \
  --output-dir ./outputs/slash-v2
```

- **Defaults:** 16 frames (`--frames 8|16|24|32` or explicit `--duration 1|2|3|4`, which overrides `--frames`; with `--last-frame` or `--local-region` defaults to 3s / 24 frames), `--style-mode pixel`, `--resolution 480p` (`480p|720p|1080p|1080p_full`), `--quality medium` for pixel / `standard` for hd (`standard|medium`), `--alpha-mode sharp` for pixel / `soft` for hd, `--remove-bg none`, `--bg-color '#00b140'` (default chroma-key green screen for easy cutout/keying when `--remove-bg none`; override with any `#RRGGBB` color when another backdrop is needed, and automatically switches to `#c6c6c6` when `--remove-bg standard|advanced` unless explicitly set), `--animation-mode loop` (`loop|non_loop`), `--language zh` (`zh|en|zh-TW|vi|ja`).
- **Large pixel quality note:** for larger pixel sprites (e.g. 256×256), lower resolutions like `480p`/`720p` may show minor pixel deformation; upgrade to `--resolution 1080p` or pair with AI repair / cutout refinement when final-grade fidelity is needed.
- **First + Last frame:** pass `--last-frame ./end.png` (matching dimensions); backend forces `non_loop` because the last frame is the endpoint. Mutually exclusive with `--local-region`.
- **Background removal:** unified 3-tier choice for both Pixel and HD (`--remove-bg none|standard|advanced`):
  - `none`: no removal charge.
  - `standard` (General): batched removal (`--remove-bg-batch-size 2|4|8|16`, default `16`).
  - `advanced` (Self-developed matting model): per-frame high-precision matting across all resolutions (`--remove-bg-batch-size` ignored).
  - Both `standard` and `advanced` return both background-removed and background-retained lossless WebP clips. Quote live cost with `--quote`.
- **HD input-size restoration:** `--auto-scale-to-input` (HD only, default false, no extra charge) restores final output to input dimensions smoothly while also keeping the generated-size clip.
- **High frame rate:** `--high-frame-rate` (default false; auto-true under `--local-region`) preserves all generated frames instead of downsampling to 8/16/24/32.
- **Synchronized audio:** pass `--audio-enabled` to generate a standalone synchronized PCM WAV alongside the lossless WebP. Prefer leaving `--audio-description` empty so prompt polishing picks the main acoustic sound; if manual, write one short sentence describing only the primary sound (no music or narration).
- **Prompt polish & dry run:** run `meowa.py anim v2-prompt` to preview polished action text; pass `--quote` or `--dry-run` without charging.

### Local Region Animation (`--local-region`)

Animate only a sub-region of a static still image (`--local-region '{"x":64,"y":48,"width":96,"height":96}'`, mutually exclusive with `--last-frame`):

- Box must be `≥16×16` with aspect ratio `≤4:1`; default transition margins are 32px (HD) or 8px (Pixel); Pixel padded crop long edge must be `≤320px`.
- Local defaults: 3s (24 frames), `--animation-mode loop`, high frame rate on, `--remove-bg none`, `--bg-color '#00b140'`. Returns both full-frame patch WebP and default feathered `baked_patch_path` WebP.

## Omni-Reference Animation (`anim omni-ref`)

For gameplay-verified motion transfer, see [../tutorials/frame-animation/mannequin-motion.md](../tutorials/frame-animation/mannequin-motion.md). Accepts 0–1 reference video (MP4 or animated GIF/WebP, `≤4.5s`, `≤32 MiB`) and 0–3 reference images (at least one media input). Reference slots in `--prompt` with canonical ASCII tokens `@Video 1` / `@Image 1..3`:

```bash
# Optional prompt polish
python3 <skill-dir>/meowa.py anim omni-ref-prompt \
  --ref-video ./motion.mp4 --ref-image ./hero.png \
  --prompt "@Image 1 performs the exact motion of @Video 1" --language en

# Generate
python3 <skill-dir>/meowa.py anim omni-ref \
  --ref-video ./motion.mp4 --ref-image ./hero.png \
  --prompt "@Image 1 performs the exact motion of @Video 1" \
  --style-mode pixel --resolution 480p --remove-bg none --bg-color '#00b140' \
  --output-dir ./outputs/omni
```

- Omitting `--duration` with a reference video auto-selects the duration tier (`≤2s` → 16 frames, `≤3s` → 24, `≤4.5s` → 32) and matches Video 1 timing without dropping frames; pass `--duration 2|3|4` to override explicitly.
- Supports `--video-description`, `--resolution 480p|720p|1080p|1080p_full`, `--output-size-reference auto|custom|video:1|image:1|image:2|image:3` (with `--width`/`--height` when `custom`), `--high-frame-rate`, `--auto-scale-to-input` (HD only), `--padding` / `--padding-*`, `--quote`, and `--dry-run`.

## 3D Skeleton Animation (`anim skeleton`)

Generates single-direction (`single`, default matching Meowa Web), `4dir`, `8dir`, or `custom` (1–9 cells, supporting mixed motions per cell) animations from 1 character image (`single`), 3 turnaround images (`three_view`: `S`, `E`, `N`), or `K` aligned directional images (`aligned_grid`) using built-in 3D motion presets. **Unless already stated or unambiguously clear from the current project, confirm camera angle, direction count/cost, facing, body type, resolution, and live quote — and preview the white mannequin first.** The backend always re-renders from the submitted `skeleton_ref_config` parameters; previews never get uploaded as generation inputs.

```bash
# 1. Search the full 3D motion library (2,500+ motions, zero credits, no auth required)
python3 <skill-dir>/meowa.py anim skeleton-search --q "sword slash" --page-size 12

# Or inspect catalog defaults (white bodies, camera presets, directions, pose-tweak specs) or one motion
python3 <skill-dir>/meowa.py anim skeleton-catalog
python3 <skill-dir>/meowa.py anim skeleton-motion walk

# 2. Zero-credit white-mannequin preview (show to user before spending credits unless already confirmed!)
# Example: side-scroller hero facing right (E). Pass --camera-preset side explicitly!
python3 <skill-dir>/meowa.py anim skeleton-preview \
  --motion walk --direction single --camera-preset side --single-direction E --body-type chibi \
  --format png --save-config ./outputs/hero-walk-config.json \
  --output-dir ./outputs/hero-walk-preview
# Optional looping WebP preview: change --format png to --format webp

# Optional: download white mannequin, weapon preview, or selected motion GLB on demand (for Blender/Godot)
# (All 2,500+ motions are downloaded on demand; colored backend mannequins are strictly excluded.)
python3 <skill-dir>/meowa.py anim skeleton-download \
  --body chibi --motion walk --output-dir ./outputs/skeleton-assets

# 3. Quote and confirm with user, then generate using the saved config (--motion optional when in --config)
python3 <skill-dir>/meowa.py anim skeleton \
  --image ./hero.png --config @./outputs/hero-walk-config.json \
  --style-mode pixel --resolution 720p --duration 2 --quote

python3 <skill-dir>/meowa.py anim skeleton \
  --image ./hero.png --config @./outputs/hero-walk-config.json \
  --style-mode pixel --resolution 720p --duration 2 \
  --output-dir ./outputs/hero-walk-side-E

# Optional: three-view character references (S front, E right, N back; works on single/4dir/8dir/custom, 0 extra ref charge)
python3 <skill-dir>/meowa.py anim skeleton \
  --image ./hero-front.png --image ./hero-right.png --image ./hero-back.png \
  --reference-input-mode three_view --reference-directions S,E,N \
  --motion walk --direction 4dir --camera-preset topdown \
  --style-mode pixel --resolution 720p --quote

# Optional: custom multi-motion grid (1..9 compass slots via --config; top-level --motion not required)
python3 <skill-dir>/meowa.py anim skeleton-preview \
  --direction custom --camera-preset side \
  --config '{"custom_cells":[{"slot":"W","direction":"E","motion_id":"walk"},{"slot":"E","direction":"E","motion_id":"run"}]}' \
  --save-config ./outputs/custom-pack.json --output-dir ./outputs/custom-preview
```

### Shared `SkeletonRefConfig` Parameters (Matched to Meowa Web)

| Flag | JSON Key | Values & Default | Notes |
|---|---|---|---|
| `--motion` | `motion_id` | motion ID (optional if `--config` supplies `motion_id` or `custom_cells`) | Search via `anim skeleton-search` or inspect via `anim skeleton-motion` |
| `--direction` | `direction_mode` | `single` (default), `4dir`, `8dir`, `custom` | Stability: `single` > `4dir` > `8dir`; auto-resolves to `custom` if `--config` supplies `custom_cells` and `--direction` is omitted |
| `--camera-preset` | `camera_preset` | `side` (0°), `topdown` (25°, **default**), `overhead` (55°), `birdseye` (80°) | **Trap:** omitting this on a side-scroller yields a 25° top-down view! |
| `--elevation-deg` | `elevation_deg` | `0..80` (defaults to preset angle) | Optional fine-grained elevation override |
| `--single-direction` | `single_direction` | `S`/`SE`/`E`/`NE`/`N`/`NW`/`W`/`SW` (`side`→`E`, topdown→`S`) | Always pass explicitly for single view (`E`=right, `W`=left, `S`=front, `N`=back) |
| `--mirror` / `--no-mirror` | `mirror` | `true` default on `4dir`/`8dir`; forced `false` on `single`/`custom` | Keep mirror enabled for sharper per-panel quality unless strongly asymmetric (`4dir` mirror renders `1×3` `S/E/N` + mirrored `W`, while `--no-mirror` renders true `2×2` `S/E/N/W`; `8dir` mirror renders `2×3` `S/SE/E/NE/N` + mirrored `SW/W/NW`, while `--no-mirror` renders true `3×3` center-empty) |
| `--body-type` | `body_type` | `chibi` (default), `realistic` | Match character proportions |
| `--motion-profile` | `motion_profile` | `steady`, `dynamic` (auto if omitted) | Auto picks `dynamic` for HD and new sword motions, `steady` for other pixel motions |
| `--weapon-proxy-mode` | `weapon_proxy_mode` | `auto` (default), `show`, `hide` | Controls 3D weapon proxy visibility for sword motions with built-in weapon models (supported in both `anim skeleton-preview` and `anim skeleton`) |
| `--config` | whole object | JSON or `@file` | Advanced keys: `custom_cells`, `custom_directions`, `pose_tweaks`, `motion_pose_tweaks`, `weapon_proxy_mode`, `reference_input_mode`, `reference_directions`; explicit CLI flags override matching keys |

- **Multi-view character references (`--image`, `--reference-input-mode`, `--reference-directions`):** repeat `--image` (`1..8` paths or V2 asset IDs) with **0 extra reference-image surcharge** (opaque inputs are also auto-matted at 0 extra credits):
  - `single` (default for 1 `--image`): classic single character image.
  - `three_view`: 3 turnaround images (`S` Front, `E` Right Side, `N` Back) usable in any direction mode (`single`/`4dir`/`8dir`/`custom`); pass `--reference-directions S,E,N` (or the matching order of your 3 `--image` flags).
  - `aligned_grid` (default for 2+ `--image` inputs when `--reference-input-mode` is omitted): `K` aligned directional images matching every unique active generated direction (`K ≥ 2`: e.g. 3 for mirrored `4dir` `S,E,N`, 4 for true `4dir` `S,E,N,W`, 5 for mirrored `8dir` `S,SE,E,NE,N`, 8 for true `8dir`, or the unique directions in `custom`).
- **Custom multi-motion grids & pose tweaks (`--config`):**
  - `custom_cells`: 1–9 objects `{"slot":"NW|N|NE|W|C|E|SW|S|SE","direction":"S|SE|E|NE|N|NW|W|SW","motion_id":"<id>"}` sorted top-left to bottom-right on the 3×3 compass (`1–6` cells pack into compact `1×1`..`2×3`, `7–9` cells keep 3×3 compass positions). Use `motion_pose_tweaks` (`{"<motion_id>": {...}}`) for per-motion bone tweaks.
  - `pose_tweaks`: symmetric mannequin tuning (inspect full keys/ranges via `anim skeleton-catalog` under `pose_tweaks`), including `body_proportion` (`2.2..4.5`, default `3.0`, **`chibi` only** — lower is rounder, higher is taller while keeping total height aligned), `auto_mannequin_scale` (bool, default `true`, auto-fits character height in pixel mode at `≤55°`), `mannequin_scale` (`0.3..1.6`, default `1.0`), and `canvas_pad_top` / `canvas_pad_bottom` / `canvas_pad_front` / `canvas_pad_back` (`0.0..1.5`, default `0.0`; `front`/`back` adapt per direction across `4dir`/`8dir`). Preview tweaks via `anim skeleton-preview` before paying.
- **Direction count & cost warning:** always check how many directions are needed (unless already stated or clear from the project). **`1080p`/`1080p_full` costs substantially more than `480p`/`720p`:** recommend **`single`** (`480p`/`720p`) or **`4dir`** (`720p+`) for experiments, and reserve **`8dir`** (or 5–9 `custom` cells, which require `1080p`+ for per-panel clarity) for confirmed final runs after sharing live `--quote` costs.
- **Generation flags, model tier & limits:** `--animation-model standard|pro` (default `standard`; `pro` maps `1080p_full` → `1080p` and aligns pixel grids to 8px multiples — verify live `--quote`), `--style-mode pixel` (`pixel|hd`), `--resolution 1080p` (`480p|720p|1080p|1080p_full`; `1–2` cells allow `480p+`, `3–4` cells require `720p+`, `5–9` cells require `1080p+`), `--duration 2` (`2|3|4`), `--prompt` (optional extra style/action or held-weapon intent; server runs AI prompt compilation automatically), `--remove-bg none` (`none|standard|advanced`), `--remove-bg-batch-size 16` (`2|4|8|16` when `standard`), `--bg-color '#00b140'` (auto `#c6c6c6` under removal), `--alpha-mode sharp` (pixel) / `soft` (hd), `--high-frame-rate`, `--auto-scale-to-input` (HD only), `--quote`, and `--dry-run`. For shared post-generation QA, loop cleanup, green-screen cutout, and cross-action anchor alignment, follow [../tutorials/frame-animation/animation-production.md](../tutorials/frame-animation/animation-production.md) (and [../tutorials/frame-animation/pixel.md](../tutorials/frame-animation/pixel.md) for pixel constraints).

## Frame Animation V1 & Keyframes (`anim v1`, `anim keyframes`)

```bash
# Optional prompt polish for V1
python3 <skill-dir>/meowa.py anim v1-prompt \
  --source ./character.png --prompt "Subtle pixel breathing idle" --engine pixel-engine-v1.1

# Generate V1
python3 <skill-dir>/meowa.py anim v1 \
  --source ./character.png \
  --prompt "A compact 8-frame idle animation with subtle breathing" \
  --engine pixel-engine-v1.1 --intelligence standard --frames 8 \
  --output-format webp --animation-type idle \
  --padding-top 16 --padding-bottom 8 --padding-left 12 --padding-right 20 \
  --remove-bg advanced --output-dir ./outputs/idle-v1
```

- `--engine`: `pixel-engine-v1.1` (Pixel, `≤256px` Standard / `≤320px` Advanced after padding) or `frame-engine-v1.1` (HD).
- `--intelligence`: `standard` (4/6/8/10/12/16 frames) or `advanced` (every integer `3..16`).
- `--output-format`: `spritesheet` (default), `webp`, or `gif`. Optional `--seed`, `--negative-prompt`, `--no-optimize-prompt`.
- Post-hoc background removal on a finished V1 job: `meowa.py anim v1-remove-bg <job_id> --remove-bg advanced`.
- **Multi-keyframe control (`anim keyframes`):**

```bash
python3 <skill-dir>/meowa.py anim keyframes \
  --keyframe 0=./start.png --keyframe 4=./impact.png:0.85 --keyframe 7=./recovery.png \
  --prompt "Rightward sword slash returning to stance" \
  --frames 8 --output-format webp --animation-type attack \
  --padding-top 8 --padding-bottom 8 --padding-left 4 --padding-right 24 \
  --output-dir ./outputs/slash-kf
```

Accepts repeatable `--keyframe FRAME=PATH[:STRENGTH]` or `--keyframes-json @kf.json`, `--frames 6|8|10|12|16|20` (default `8`).

## Animated-Frame Editing (`anim frame-edit`)

```bash
python3 <skill-dir>/meowa.py anim frame-edit \
  --source ./walk.webp --ref ./armor-ref.png \
  --prompt "Apply the armor design consistently to every frame" \
  --style-mode pixel --remove-bg advanced --output-dir ./outputs/walk-armor
```

Reskins an existing animated GIF or WebP while preserving source frame timing and layout. Keep animated inputs compact (e.g. `~96×96`, `~8` frames) and prefer at most one `--ref`; supports `--quote` and `--dry-run`.

## Paper-Doll Equipment Split (`anim equipment-split`)

Lifts hair, clothes, shoes or weapons out of a 1–32 frame animation. Every item comes back as one horizontal strip with the original frame size, position and frame count, plus an animated preview. The job price counts items, not frames.

```bash
python3 <skill-dir>/meowa.py anim equipment-split --source ./walk.webp --body ./walk-body.webp \
  --style-mode pixel --layers @items.json --output-dir ./outputs/walk-gear --quote
```

```json
[
  {"category": "shoes", "name": "Boots", "prompt": "both dark boots",
   "marks": [{"type": "rect", "bbox": [0.42, 0.88, 0.62, 1.0]}]},
  {"category": "top", "name": "Shirt", "prompt": "red shirt and belt"},
  {"category": "weapon", "name": "Sword", "prompt": "sword including the white slash trail"}
]
```

- **`--mode manual` (default): you are the planner.** View every frame first, then list items **bottom to top**. Each needs a `prompt`, `marks`, or both. `marks` use `rect`/`brush`/`erase` as in [Universal Split](image-tools.md#universal-split-tools-layer-split), with `[0, 1]` coordinates **on the first frame**. Marks are optional hints, the item is followed through the other frames. Describe items the first frame does not show.
- `category`: `hair|headwear|facewear|top|bottom|outfit|gloves|shoes|backwear|weapon|accessory|other`. `backwear` (cape, tail, backpack) is stacked behind the body.
- `--body` is the same action on a bare body. It is optional but keeps hidden hands and waistlines correct. It is not charged.
- Sprite sheets need `--grid ROWSxCOLS` and optionally `--fps`. Default is 2K. Pixel art at 1K needs at least 6× enlargement, otherwise use 2K. Below 4× at 2K, reduce frames.
- `--mode auto --body …` hands planning, repair and items that pass both in front of and behind the body to a cloud agent. It adds a fixed fee by frame count.
- **Review:** outputs are ordered bottom to top. Stack them and compare with every source frame. If one item is wrong, resubmit only that item with a tighter mark or description. If a weapon or cape changes sides during the action, split it into two items or use auto mode.
- Cost: 10 credits per item at 1K or 20 at 2K, plus 5 per started group of six items. Undelivered items are refunded.

## Validate

Inspect every animation frame-by-frame and in playback (dimensions, alpha edges, loop seam, durations, and cross-action anchor alignment for multi-action character sets). Keep original downloaded files alongside any locally trimmed/cleaned copies.
