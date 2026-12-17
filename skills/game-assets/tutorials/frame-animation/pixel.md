# End-to-End Pixel Frame Animation

Pipeline: **Character Design → HD-to-Pixel / Direct Pixel Master → Master Approval → Animation Production → Final Pixel QA**. Stop after master approval for static-asset tasks; never auto-start animation.

This guide covers pixel-specific route choices, constraints, and QA. Shared character design lives in [character-design.md](character-design.md); poses, canvas padding, first/last frames, generation, and cleanup live in [animation-production.md](animation-production.md). Auth, budgets, recovery, and output boundaries follow [running-and-outputs.md](../../references/running-and-outputs.md).

## 1. Character Design

Follow [character-design.md](character-design.md) to lock concept, reference roles, silhouette, rendering style, and framing. Separate open ideation from strict reproduction; validate silhouette and signature features before converting or animating.

HD-first is optional, not mandatory — you can generate pixel art directly from a clear concept, or explore in HD and convert once approved. Never re-diverge when an approved design already exists.

## 2. Convert HD to Pixel or Generate Directly

Read [../hd-to-pixel.md](../hd-to-pixel.md) first to match route to reference, proportions, size, and batch volume. For small animatable masters, ensure full-body framing, clear silhouettes, and readable color blocks. Keep conversion prompts focused on preserved appearance and pose; for large pose changes, follow [Prepare Action Poses](animation-production.md#1-prepare-action-poses-and-first-and-last-frames).

When the route is undecided within an approved budget, run 1–2 small samples comparing direct pixel vs. HD-first on one representative concept, compare shape, pixel texture, actual size, and detail side-by-side, and let the user pick. Log prompt, model, reference, and flags.

In examples below, substitute `<...>` values and read next-step inputs from each job's `final_outputs.json`.

### Option 1: Freeform Pixel-Style Image → Perfect Pixelation

Focus on design and style first; do not promise exact final pixel dimensions in the prompt:

```bash
python3 <skill-dir>/meowa.py image generate \
  --model image-2.5 \
  --prompt "Pixel art style, single full-body silver-armored knight with red cape, side view holding sword, crisp silhouette, solid background, no text" \
  --resolution 1K --aspect-ratio 1:1 \
  --output-dir ./outputs/knight-design
```

Compare `nano-banana` or `nano-banana-3` if desired, or add `--ref <reference.png>` to keep an existing character. Once approved, snap to a true pixel grid:

```bash
python3 <skill-dir>/meowa.py pixel pixelate \
  --source <approved-pixel-style-character.png> \
  --output-dir ./outputs/knight-pixelated
```

Process one character at a time and inspect grid, outlines, and real dimensions. If detection fails or outputs an unsuitable animation size, switch routes — never treat ordinary downscaling as pixelation. See [Pixel and HD Assets](../../references/pixel-and-hd-assets.md).

### Option 2: Optional HD Concept → Pixel Template

Draft in HD if needed, then discover presets:

```bash
python3 <skill-dir>/meowa.py image generate \
  --model image-2.5 \
  --prompt "HD game character design, single full-body silver-armored knight with red cape, side view holding sword, clear silhouette, clean color blocks, minimal micro-texture, solid background, no text" \
  --output-dir ./outputs/knight-hd-design

python3 <skill-dir>/meowa.py pixel templates
python3 <skill-dir>/meowa.py pixel templates --category large
```

Pick a matching character/monster template (`char_*`, `monster_64_*`, `monster_128_*`, or `--category large` `large_*`/`xlarge_*`; presets with `supports_auto_grid: true` — including 32px+ built-ins — unlock Pixel V2 adaptive transparent grids with `--model nano-banana-3`). Present style, dimensions, and preview URLs unless already specified; follow [Non-Negotiable Selection Rules](../../references/capability-routing.md#2-non-negotiable-selection-rules) and never guess template IDs.

```bash
python3 <skill-dir>/meowa.py pixel template-generate \
  --template <chosen-character-template> \
  --prompt "Single silver-armored knight with red cape, side view holding sword, preserving reference armor and colors" \
  --ref <approved-hd-character.png> \
  --output-dir ./outputs/knight-template
```

Pass an existing reference directly (no need to create a new HD render), or omit `--ref` for text-only generation. Template outputs are already pixel-aligned — never chain `pixel pixelate`.

### Option 3: Exact-Size Pixel Sprite

```bash
python3 <skill-dir>/meowa.py pixel exact-size \
  --prompt "Single side-view silver-armored knight with red cape, clean color blocks, simplified armor" \
  --width 48 --height 80 \
  --output-dir ./outputs/knight-custom-size
```

Pass a clean 3D HD reference via `--ref <character-3d.png>` for closer likeness; prefer `--model nano-banana-3` above `96×96` area (free native `--remove-bg standard`; avoid `<96px`). Single objects only, never asset packs. Always verify actual sprite bounds and proportions rather than trusting requested `W×H`. See [Pixel and HD Assets](../../references/pixel-and-hd-assets.md).

### Option 4: Freeform Pixel Canvas (`pixel general`) & Large Templates

Use `pixel general` (`--view standard|top-down|isometric`, optional `--model`, default `4:3`, no `--size`) for freeform layouts; for fixed large-ratio batches (e.g. `512×256`), use `--category large` templates in Option 2:

```bash
python3 <skill-dir>/meowa.py pixel general \
  --prompt "Single full-body heavy-armored knight with ornate cape and armor, pixel art style, solid background" \
  --view standard --aspect-ratio 3:4 \
  --output-dir ./outputs/knight-freeform
```

Check `--help` for ratios and add `--ref` if needed. Freeform outputs do not lock exact sprite fill or dimensions; verify eligibility against [Pixel-Specific Constraints](#3-animation-production-and-pixel-specific-constraints) before animating.

### Pixel Master Approval & Locking the Route

- **Actual size & occupancy:** Check file dimensions, content bounding box, head-to-body ratio, margins, and cropping. Pick 64, 96, or 128 px by readability and game role — never inflate empty canvas around a tiny sprite to fake a target size.
- **Pixel craftsmanship:** Inspect grid alignment, color blocks, outlines, noise, and readability at target scale using nearest-neighbor integer zoom (never smooth scaling or downscaling).
- **Fidelity & alpha:** Verify identity, face, palette, weapon/tail silhouettes, pose, framing, and true alpha. Re-inspect after every prompt, model, or input tweak.
- **Document & reuse:** Keep numbered originals and log whether comparisons use equal zoom or normalized display size. Record reference, simplification notes, prompt, model, template, size, and post-processing for downstream reuse. See [Approve and Lock the Design](character-design.md#4-approve-and-lock-the-design).

Never double-pixelate outputs from Meowa pixel workflows; do pixelate freeform `image generate` pixel outputs. Fix master defects at the still-generation stage — never try to rescue a flawed still with animation.

## 3. Animation Production and Pixel-Specific Constraints

Once the pixel master passes QA, follow [animation-production.md](animation-production.md) to confirm background purpose first. When using green screen, **remove the background and inspect transparent edges before filling green** so halos do not bleed into motion frames; re-check after pose edits too ([Prepare a Clean Transparent Sprite](animation-production.md#prepare-a-clean-transparent-sprite-before-adding-green-screen)).

1. [Poses and First/Last Frames](animation-production.md#1-prepare-action-poses-and-first-and-last-frames): run `tools edit --style-mode pixel`; approve the action-ready starting pose, and prepare a last frame whenever transformations or VFX need a fixed endpoint.
2. [Canvas and Padding](animation-production.md#2-choose-canvas-size-and-padding-by-motion-direction): size aspect ratio, directional margins, scale, and anchor to the motion arc; match first/last frame dimensions without forcing every action onto one oversized square canvas.
3. [Prototype Generation](animation-production.md#4-generate-prototypes-high-frame-rate-and-resolution): run `meowa.py anim v2 --style-mode pixel`; pick HFR and cutout by background purpose. Higher generation resolution improves motion clarity and pixel stability without pre-upscaling the sprite.
4. [Review Order](animation-production.md#6-review-order-motion-and-canvas-before-details): verify whole motion, reach, and cropping before checking identity drift and fine pixels; approve 1–2 representative clips before batching.
5. Apply [Multi-Move Sequences](animation-production.md#5-multi-move-sequences-and-segmented-assembly), [Loop Cleanup](animation-production.md#7-loop-cleanup), and [Cutout and Delivery](animation-production.md#8-cutout-review-and-delivery). Before delivering a multi-action character set, run [Cross-Action Anchor Alignment](animation-alignment.md) to eliminate padding-induced teleporting (skip if already aligned).

**Pixel input ceiling & padding:** V2 Pixel caps final input long edge (including padding) at `320px`. Keep animatable character content within `128×128` whenever practical (e.g., test `≤128×128` canvases for a `64px` hero first, then adjust to the move). Legacy V1 Standard/Advanced limits differ — see [Frame Animation Reference](../../references/frame-animation.md). Oversized stills should be recreated via templates/`pixel exact-size` for animation, or explicitly switched to HD animation with pixel-edge inspection (never silently switch modes).

**Pixel processing & final check:** Add padding with zero resampling — never downscale smoothly to make room. Keep original pixels, unified canvas, and unified anchor across frames when trimming (never tight-crop frame-by-frame, which causes jitter). Check cutouts for crisp edges, green spill, and meaningful translucent VFX (never threshold intentional soft alpha to hard binary). Preview at nearest-neighbor integer zoom and judge pixel shimmer, outlines, and readability at real game scale; verify dimensions, frame count, timings, loop seam, and synced WAV, then record final deliverables.

For directory exports, follow [Animation Export](animation-export.md) to separate game assets from promo assets (nearest-neighbor integer upscaling is for promo/social only, never for generation inputs).
