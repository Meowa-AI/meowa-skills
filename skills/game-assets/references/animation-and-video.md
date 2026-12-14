# Frame animation

Use `meowa.py anim <action>` only after the source still asset is visually stable.

## Choose the Animation Route

1. Default to **Frame Animation V2** (`meowa.py anim v2`), matching the web main panel (16 frames, Pixel, 480p, green screen `#00b140`, no background removal). Pass `--style-mode hd` for HD art.
2. Use **V1 Pixel** (`meowa.py anim v1 --engine pixel-engine-v1.1`) for very simple pixel idles or as a fallback for basic walk/run cycles; use `meowa.py anim keyframes` for two or more controlled poses.
3. Use **Omni-Reference** (`meowa.py anim omni-ref-prompt` → `meowa.py anim omni-ref`) for reference-video/image motion transfer and editing (0–1 video + 0–3 images), or **3D Skeleton** (`meowa.py anim skeleton-catalog` → `meowa.py anim skeleton`) for preset single-, 4-, or 8-direction animations from one character image.
4. Use **Animated-Frame Editing** (`meowa.py anim frame-edit`) to reskin an existing GIF/WebP while preserving its frame timing.
5. For deterministic VFX, blade trails, afterimages, or glow on existing frames, use the offline [VFX Workshop](../vfx/README.md). For seamless background loops, see [Image tools](image-tools.md).

## Source Preparation Checklist

1. **Action-ready first pose:** Start from the action's ready pose (e.g. weapon raised for attack, legs split for walk/run), not a neutral standing pose. Use `meowa.py tools edit` to refine the starting pose first.
2. **Compact pixel characters + directional padding:** Keep pixel characters ≤ 128×128 whenever practical, then add only the transparent margin needed for the motion path (`--padding` or independent `--padding-top`, `--padding-bottom`, `--padding-left`, `--padding-right`). See [action-specific canvas and padding](../tutorials/frame-animation/animation-production.md).
3. **Simple motion prompts:** Describe one clear principal action, direction, and key effect; leave prompt optimization enabled unless the prompt is already finalized.

## Frame Animation V2 (`meowa.py anim v2`)

```bash
python3 skills/game-assets/meowa.py anim v2 \
  --first-frame ./character.png \
  --prompt "Character performs one rightward sword slash and returns to the starting stance" \
  --style-mode pixel \
  --resolution 480p \
  --frames 16 \
  --animation-mode loop \
  --remove-bg none \
  --bg-color '#00b140' \
  --padding 16 --padding-alignment center \
  --output-dir ./outputs/slash-v2
```

- **Defaults:** 16 frames (2s; with `--last-frame` defaults to 24 frames / 3s), `--style-mode pixel`, `--resolution 480p` (`480p|720p|1080p|1080p_full`), `--quality medium` for pixel / `standard` for hd (`standard|medium`), `--alpha-mode sharp` for pixel / `soft` for hd, `--remove-bg none`, `--bg-color '#00b140'` (switches to `#c6c6c6` when `--remove-bg standard` or `advanced`), `--animation-mode loop`.
- **First + Last frame:** Add `--last-frame ./end.png` (matching dimensions); backend forces `non_loop` because the last frame is the endpoint.
- **Background removal:** Unified 3-tier choice for both Pixel and HD (`--remove-bg none|standard|advanced`): `none` adds 0 credits; `standard` (General) adds `ceil(frames / batch_size) × 5` credits (`--remove-bg-batch-size 2|4|8|16`, default `16`); `advanced` (Self-developed matting model) adds `ceil(frames / 16) × 5` credits with per-frame high-precision matting across all resolutions and no batch-size tuning parameter (`--remove-bg-batch-size` is ignored). Both `standard` and `advanced` return background-removed and background-retained lossless WebP clips.
- **HD input-size restoration:** `--auto-scale-to-input` (HD only, default false, no extra credits) restores final output to input dimensions smoothly while also keeping the generated-size clip.
- **High frame rate:** `--high-frame-rate` (default false) preserves all generated frames instead of sampling down to 8/16/24/32.
- **Prompt polish:** Run `meowa.py anim v2-prompt` to preview polished action text before generating; pass `--dry-run` or `--quote` to check pricing without charging.

### Frame Animation V2 Audio and Timing

Pass `--audio-enabled` to generate a synchronized standalone PCM WAV alongside the lossless WebP. Prefer leaving `--audio-description` empty so prompt polishing chooses the principal sound effect for the action; if writing it manually, provide one short acoustic sentence describing only the primary sound (no music or narration).

### Local Animation (`--local-region`)

Animate only a sub-region of a static still image (`--local-region '{"x":64,"y":48,"width":96,"height":96}'`, mutually exclusive with `--last-frame`):

- Box must be ≥ 16×16 with aspect ratio ≤ 4:1; default transition margins are 32px (HD) or 8px (Pixel); Pixel padded crop long edge must be ≤ 320px.
- Defaults in local mode: 3s (24 frames), `--animation-mode loop`, high frame rate on, `--remove-bg none`, `--bg-color '#00b140'`. Returns both full-frame patch WebP and default feathered `baked_patch_path` WebP.

### V2 Review and Frame Cleanup

Inspect every V2 animation frame-by-frame and in playback:
- Trim redundant loop frames (especially on walk/run cycles) or bright opening flashes only when they hurt the cycle, keeping the original downloaded file alongside the cleaned version.
- Validate alpha, canvas size, and frame durations before handoff.

## Omni-Reference Animation (`meowa.py anim omni-ref`)

For motion transfer, [playtest a mannequin in-game](../tutorials/frame-animation/mannequin-motion.md) before generating. Use the video for camera, poses and timing, and the image for character design. Compare events by timestamp, since matching duration allows different frame counts.

Accepts 0–1 reference video (MP4 or animated GIF/WebP, ≤ 4.5s and ≤ 32 MiB) and 0–3 reference images (at least one media input). Reference slots in `--prompt` as `@视频 1` / `@图片 1..3` (or `@Video 1` / `@Image 1..3`).

```bash
# Optional manual prompt polish
python3 skills/game-assets/meowa.py anim omni-ref-prompt \
  --ref-video ./motion.mp4 --ref-image ./hero.png \
  --prompt "@图片 1 performs the exact motion of @视频 1" --language en

# Generate
python3 skills/game-assets/meowa.py anim omni-ref \
  --ref-video ./motion.mp4 --ref-image ./hero.png \
  --prompt "@图片 1 performs the exact motion of @视频 1" \
  --style-mode pixel --resolution 480p --remove-bg none --bg-color '#00b140' \
  --output-dir ./outputs/omni
```

- When `--duration` is omitted with a reference video, duration tier auto-selects (≤2s → 16 frames, ≤3s → 24, ≤4.5s → 32) and final lossless WebP timing matches Video 1 without dropping frames. Pass `--duration 2|3|4` to override explicitly.
- Supports `--resolution 480p|720p|1080p|1080p_full`, `--output-size-reference auto|custom|video:1|image:1|image:2|image:3` (with `--width`/`--height` when `custom`), `--high-frame-rate`, `--auto-scale-to-input` (HD only), and `--quote` / `--dry-run`.

## 3D Skeleton Animation (`meowa.py anim skeleton`)

Generates single-direction (`single`), 4-direction (`4dir`, default), or 8-direction (`8dir`) loops from one character image using built-in 3D motion presets.

```bash
# Discover motion IDs, camera presets, and pose-tweak specs (no auth required)
python3 skills/game-assets/meowa.py anim skeleton-catalog

# Quote or generate
python3 skills/game-assets/meowa.py anim skeleton \
  --image ./hero.png --motion walk --direction 4dir \
  --style-mode pixel --resolution 1080p --duration 2 \
  --output-dir ./outputs/hero-walk-4dir
```

- Defaults: `--direction 4dir`, `--style-mode pixel`, `--resolution 1080p` (`480p|720p|1080p`; `4dir` requires `720p|1080p`, `8dir` requires `1080p`), `--duration 2` (`2|3|4`), `--remove-bg none`, `--bg-color '#00b140'` (switches to `#c6c6c6` under removal), `--alpha-mode sharp` (pixel) / `soft` (hd).
- Pass `--config '{"camera_preset":"side","mirror":false}'` (or `@file`) for advanced camera, elevation, custom direction, motion profile, or global pose-tweak overrides. Supports `--quote` and `--dry-run`.

## Frame Animation V1 & Keyframes

```bash
python3 skills/game-assets/meowa.py anim v1 \
  --source ./character.png \
  --prompt "A compact 8-frame idle animation with subtle breathing" \
  --engine pixel-engine-v1.1 \
  --intelligence standard \
  --frames 8 \
  --output-format webp \
  --animation-type idle \
  --padding-top 16 --padding-bottom 8 --padding-left 12 --padding-right 20 \
  --remove-bg advanced \
  --output-dir ./outputs/idle-v1
```

- `--engine`: `pixel-engine-v1.1` (Pixel, ≤ 256px Standard / ≤ 320px Advanced after padding) or `frame-engine-v1.1` (HD).
- `--intelligence`: `standard` (4/6/8/10/12/16 frames) or `advanced` (every integer 3–16).
- `--output-format`: `spritesheet` (default), `webp`, or `gif`.
- Post-hoc removal on a completed V1 job: `meowa.py anim v1-remove-bg <job_id> --remove-bg advanced`.
- Multi-keyframe control:

```bash
python3 skills/game-assets/meowa.py anim keyframes \
  --keyframe 0=./start.png \
  --keyframe 4=./impact.png:0.85 \
  --keyframe 7=./recovery.png \
  --prompt "Rightward sword slash returning to stance" \
  --frames 8 --output-format webp --animation-type attack \
  --padding-top 8 --padding-bottom 8 --padding-left 4 --padding-right 24 \
  --output-dir ./outputs/slash-kf
```

## Animated-Frame Editing (`meowa.py anim frame-edit`)

```bash
python3 skills/game-assets/meowa.py anim frame-edit \
  --source ./walk.webp \
  --ref ./armor-ref.png \
  --prompt "Apply the armor design consistently to every frame" \
  --style-mode pixel --remove-bg advanced --output-dir ./outputs/walk-armor
```

Reskins an existing animated GIF or WebP while preserving source frame timing and layout. Keep animated inputs compact (e.g. ~96×96, ~8 frames) and prefer at most one reference image; supports `--quote` and `--dry-run`.
