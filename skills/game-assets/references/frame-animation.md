# Frame Animation

Use `python3 <skill-dir>/meowa.py anim <action>` only after the source still asset is visually approved. For end-to-end character design, canvas/padding sizing, playback verification, post-processing, alignment, and game integration tutorials, start at [../tutorials/frame-animation/README.md](../tutorials/frame-animation/README.md).

## Recommended Route Priority

1. **Humanoid core actions (walk, run, idle, jump, attack, cast) → `anim skeleton` first:** searches/uses built-in 3D skeleton motion presets to produce single- or multi-direction animations fast. **Prefer mirror mode** (`mirror: true`, default on `4dir`/`8dir`, markedly sharper per-panel quality). Stability ranking: **`single` > `4dir` > `8dir`**. Server automatically runs AI prompt compilation.
2. **Reference-video motion transfer → `anim omni-ref`:** download or record a clean motion clip online and drive your character with the same timing/arc. Polish prompt first with `anim omni-ref-prompt`.
3. **Prompt-driven / first+last frame / non-humanoid / local-region → `anim v2`:** maximum creative freedom driven by prompt (creatures, VFX, custom moves, pose transitions, `--local-region`, optional synced WAV). Polish prompt first with `anim v2-prompt` or `--optimize-prompt`.

> **Tip:** All three modes benefit strongly from **AI prompt polishing** (`anim skeleton` compiles automatically; `anim omni-ref` uses `anim omni-ref-prompt`; `anim v2` uses `anim v2-prompt` or `--optimize-prompt`).

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| 3D Skeleton (humanoid default) | `anim skeleton-search`, `anim skeleton-catalog`, `anim skeleton` | Built-in 3D motion presets (`single`, `4dir`, `8dir`); mirror mode recommended |
| Omni-Reference motion transfer | `anim omni-ref-prompt`, `anim omni-ref` | 0–1 reference video/GIF/WebP + 0–3 images with `@` slot syntax |
| Frame Animation V2 (highest freedom) | `anim v2-prompt`, `anim v2` | First frame, first+last transition, or `--local-region`; optional synced WAV |
| Animated-frame reskin | `anim frame-edit` | Reskins an existing GIF/WebP while preserving frame timing |
| Legacy Frame Animation V1 & Keyframes | `anim v1`, `anim v1-prompt`, `anim v1-remove-bg`, `anim keyframes` | Legacy V1 route (minimal pixel idles or explicit keyframe interpolation) |

For deterministic blade trails, afterimages, flying swords, or pixel VFX on existing frames, use the offline [VFX Workshop](../vfx/README.md). For seamless background loops, see [image-tools.md](image-tools.md).

## Source Preparation Checklist

1. **Action-ready first pose:** start from the action's ready pose (e.g. weapon raised for attack, legs split for walk/run), not a neutral standing pose. Refine poses with `meowa.py tools edit` first.
2. **Compact pixel sprites + directional padding:** keep pixel characters `≤128×128` whenever practical (V2 Pixel input long edge including padding must stay `≤320px`; uniform `--padding N` expands the image into a square canvas of `max(width, height) + N`, not `N` per side), then add only the margin needed for the motion path.
3. **Padding mutual exclusion (exit code 2 trap):** use **either** uniform `--padding N` **or** directional `--padding-top/--padding-bottom/--padding-left/--padding-right` (with `--padding-alignment`) — **never combine both in the same command**. Avoid double-padding if you already expanded the canvas locally.
4. **Prompt optimization vs `--idempotency-key` (exit code 2 trap):** on `anim v2`, passing `--optimize-prompt` together with `--idempotency-key` exits with code 2 (because server-side prompt polishing is non-deterministic across retries). Either omit `--optimize-prompt` (which auto-disables polishing when `--idempotency-key` is supplied) or polish once with `anim v2-prompt` and submit verbatim with `--no-optimize-prompt --idempotency-key <key>`.

## Frame Animation V2 (`anim v2`)

```bash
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

For gameplay-verified motion transfer, see [../tutorials/frame-animation/mannequin-motion.md](../tutorials/frame-animation/mannequin-motion.md). Accepts 0–1 reference video (MP4 or animated GIF/WebP, `≤4.5s`, `≤32 MiB`) and 0–3 reference images (at least one media input). Reference slots in `--prompt` as `@Video 1` / `@Image 1..3` (canonical in every language; legacy `@视频 1` / `@图片 1..3` are still accepted):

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

Generates synchronized single-direction (`single`), 4-direction (`4dir`, default), or 8-direction (`8dir`) animations from one character image using built-in 3D motion presets:

```bash
# Search the full 3D motion library (2,600+ motions, no auth required)
python3 <skill-dir>/meowa.py anim skeleton-search --q "挥剑" --page-size 12

# Or inspect core presets, camera presets, layouts, and pose-tweak specs (no auth required)
python3 <skill-dir>/meowa.py anim skeleton-catalog

# Quote or generate (mirror defaults to true on 4dir/8dir for sharper quality; stability: single > 4dir > 8dir)
python3 <skill-dir>/meowa.py anim skeleton \
  --image ./hero.png --motion walk --direction 4dir \
  --style-mode pixel --resolution 1080p --duration 2 \
  --output-dir ./outputs/hero-walk-4dir
```

- **Defaults & constraints:** `--direction 4dir` (stability: **`single` > `4dir` > `8dir`**; mirror mode defaults to `true` on `4dir`/`8dir` for noticeably better per-panel image quality — keep mirror enabled unless the character is strongly asymmetric), `--style-mode pixel`, `--resolution 1080p` (`480p|720p|1080p|1080p_full`; `4dir` requires `720p|1080p|1080p_full`, `8dir` requires `1080p|1080p_full`), `--duration 2` (`2|3|4`), `--remove-bg none`, `--bg-color '#00b140'` (auto `#c6c6c6` under removal), `--alpha-mode sharp` (pixel) / `soft` (hd). Server runs AI prompt compilation automatically.
- Pass `--config '{"camera_preset":"side","mirror":false}'` (or `@file`) for camera, elevation, custom direction, motion profile, or pose-tweak overrides. Supports `--high-frame-rate`, `--auto-scale-to-input` (HD), `--quote`, and `--dry-run`.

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

## Validate

Inspect every animation frame-by-frame and in playback (dimensions, alpha edges, loop seam, durations, and cross-action anchor alignment for multi-action character sets). Keep original downloaded files alongside any locally trimmed/cleaned copies.
