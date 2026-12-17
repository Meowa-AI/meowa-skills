# Large Pixel Still Cutout Animation

Detailed oversized pixel characters, bosses, and vehicles animate cleanest by splitting into transparent layers: keep static structures verbatim from the source art, animate moving parts from original art pieces with frame-by-frame pixel line repair, and composite back in depth order.

## Four Iron Rules

1. **Split via `tools layer-split` first; hand-cut or repaint only what cannot be split.** Whenever overlapping limbs, gears, or hanging parts exist, run `meowa.py tools layer-split --style-mode pixel` first to preserve outlines and auto-inpaint occluded base art. Only hand-cut fine joints on already-transparent layers — never mirror/stretch one leg to fake multiple legs, and never redraw pixel machinery with crude geometric primitives.
2. **Strict nearest-neighbor everywhere; zero forward-mapping holes.** Every scale, rotation, affine transform, and export must use `NEAREST` (never `BILINEAR`/`BICUBIC`/`LANCZOS`). For flexible parts (banners, cloth, hoses), never use forward per-pixel `putpixel` mapping, which creates 1px cracks and flickering noise.
3. **Inspect every hand-cut seam and repaint at zoom and verify at 0° reassembly.** Cut joints along natural structural contours with overlap tucked inside circular joint caps — never slice straight rectangular cuts. Immediately inspect every seam at nearest-neighbor zoom on light/dark backgrounds and reassemble at 0° over the original to confirm **zero lost pixels, zero flat cut lines, and zero edge debris** before animating.
4. **Pixel-level line repair is mandatory — never deliver raw rotated drafts.** Nearest-neighbor rotation produces drafts only. Every frame **must** undergo pixel line repair: reconnect broken 1px outlines in the original outline color, trim L-shaped double-pixel jaggies and stray spurs, and smooth interior shading. **Build a tight 8–16 frame loop first for user preview** so every frame gets real 4× line repair and closed-outline verification instead of dumping 32 raw rotated frames.

## Before Starting: Part Inventory & Spec

- **Inventory moving parts:** Inspect the source at zoom and separate **primary movers** (limbs, torso, gears), **secondary follow-through** (flags, lanterns, cloth, hoses), **VFX particles** (flames, smoke), and **static base**, locking pivot points, depth order, and center of mass.
- **Lock spec & source:** Follow project specs or confirm motion amplitude, loop, duration, frame rate (prefer 8–16 frames for heavy large sprites), delivery formats, and max-reach canvas margins. To generate a new oversized pixel master, use Pixel V2 large templates (e.g., `xlarge_2_1`) in [Pixel and HD Assets](../../references/pixel-and-hd-assets.md).

## 1. Cloud Layer Split, Motion Reference & Seam QA

1. **Cloud Universal Split (batch non-overlapping props):** Run `meowa.py tools layer-split --style-mode pixel` ([Character Layer Split](../layer-split/character-layer-split.md) / [Map Layer Split](../layer-split/map-layer-split.md)) to isolate overlapping parts and the clean base. **On transparent sources, set Layer 0 to `"role": "foreground"` describing the clean static base — never leave `{}` as a background** (wastes a layer on solid white). Up to 6 layers per run; group disconnected small props (banners, lanterns, cloth) onto one layer and slice them with `scripts/split-components.py`.
2. **Optional cloud motion reference:** For complex gaits, run `meowa.py anim v2` (e.g. `720p`, default `#00b140` green screen with `--remove-bg none`) to extract stride phases, body bob, and foot lift. Minor deformation on large pixel stills is expected; step up to `1080p` or AI repair if higher cloud fidelity is needed.
3. **Wait for cloud outputs and verify in place before starting:** Always wait for split/reference jobs, inspect at nearest-neighbor zoom, and overlay onto the source before beginning animation — never pre-cut the raw source early.
4. **Fine joint cuts, gap fills & 0° check:** Hand-slice remaining joints along contours on transparent layers (round joint caps follow the arc with no flat neighbor edges), fill gaps exposed at extreme poses, and verify every cut/patch at zoom and 0° reassembly.

## 2. Animate & Enforce Per-Frame Line Repair

Play back key poses first to lock weight and timing, then fill in-betweens, secondary motion, and particles (layers may run on independent rhythms).

- **Body bob & rigid rotation:** Lock vertical body weight first; planted feet must not slide. Keep rigid mechanical limbs at true original length by rotating each frame directly from the pristine part layer (optional integer upscale → nearest-neighbor rotate → nearest-neighbor downscale) — never stretch or mirror-clone legs.
- **Secondary follow-through & genuine particle motion:** Anchor soft part roots to attachment points with trailing tips using inverse nearest-neighbor mapping, whole-row/column pixel shifts, or hand-drawn frames, cleaning any base cut remnants. Draw real flickering silhouettes for flames (not brightness pulsing) and continuous drifting/dissipating smoke matching source brushwork with staggered phases.
- **Mandatory per-frame line repair & joint review:** Repair every rotated, bent, or repainted piece on every frame — close broken 1px outlines in original outline colors, strip double-pixel jaggies and stray dots, and restore crisp highlights. Inspect hips, knees, ankles, and hoses at 4× zoom on peak-bend and peak-extension frames for closed outlines and zero flat seams or clipping.

## 3. Fidelity QA & Dual Export

Composite layers back-to-front on one shared canvas and anchor across all frames (no per-frame cropping).

- **Fidelity QA:** Watch at real speed, then compare **source vs. keyframes, rotated joints/outlines, and every repainted region side-by-side at 4× zoom**: verify intact part edges, continuous source-color outlines, zero flat cut lines on joints/feet, live secondary motion, and seamless loop wrap (no duplicate frame 0).
- **Dual export & decode verification:** Export both lossless transparent WebP (or GIF when compatibility requires) and a uniform-grid transparent PNG sprite sheet (noting cell size, rows/cols, frame count, FPS, and anchor) from the same frame set. Re-open both files and step through sprite-sheet cells to confirm pixels, alpha, order, and durations. See [Animation Export](animation-export.md).
