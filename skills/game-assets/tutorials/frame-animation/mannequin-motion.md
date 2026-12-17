# Mannequin Playtest & Omni-Reference Motion Transfer

A white mannequin is an untextured rigged 3D character for testing skeletal motions. When you need a character to run at an exact cadence, tuck knees at jump apex, or blend smoothly from landing into run, drop a mannequin into your game first. **Pick motions by live feel, capture the motion arc as a mannequin video, and supply character appearance via your approved sprite.** Omni-Reference enforces timing and pose transitions far more accurately, though outputs still require frame-by-frame review.

For sprite-only or first+last animation, use [Frame Animation V2](animation-production.md). When a built-in 3D motion preset and camera already fit, use `anim skeleton-search` / `anim skeleton-catalog` → `anim skeleton`. Use the `anim omni-ref` workflow below when picking custom motions, tuning mid-clip poses, or locking playtested gameplay cadence.

## 1. Source a Usable Mannequin and Motions

- [Adobe Mixamo](https://www.mixamo.com/): fast for browsing humanoid clips (`Jog`, `Sprint`, `Jump`), tweaking speed/arm spacing, and downloading ([Adobe Guide](https://helpx.adobe.com/creative-cloud/help/animate-characters-mixamo.html)). Note: [Mixamo Additional Terms](https://wwwimages2.adobe.com/content/dam/cc/en/legal/servicetou/Mixamo-Addl-Terms-en_US-20210623.pdf) restrict AI/ML uses — download access does not automatically authorize uploading reference videos to external generative services.
- [Quaternius Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html): humanoid motion previews labeled CC0 (free pack covers core actions). Prefer matching-skeleton GLB/FBX pairs, or use your own mannequin and animations.

Audit licenses for model, animation, and character art separately and log source URL, license, and clip name. When external generative rights are unclear, test locally only and swap to clearly licensed inputs before cloud submission.

Import into Blender or your engine and play the rig (retarget first if skeleton differs). Compare head-to-body ratio, torso height, and leg length against your character art, check knee-bend alignment, and verify animation scale tracks do not override your proportion edits. For quadrupeds or flyers lacking matching rigs, go straight to V2 with approved art.

## 2. Playtest in Your Level Before Generating

For side-scrollers, render key poses from a fixed orthographic side camera into transparent frames or a mini sheet matching your character's height, foot anchor, and facing. **Swap only the visuals while keeping real input, physics, speed, and camera.** Without a level yet, build a minimal test stage with one ground line and one ledge at real scale and speed.

Playtest at native speed, then pause on identical physics timestamps to compare candidates without VFX at true game scale. If both boots overlap into one silhouette blob, offset the ankles on the rig before filling in-betweens — poses only legible when zoomed in fail in-game.

| Action | How to Playtest | What to Check & Tune |
|---|---|---|
| Run | Accelerate from idle, run several strides, release input, then reverse at full speed | Planted foot must not slide on ground; drive cycle phase by traveled distance and tune stride length. If turning slides forward, check velocity/camera follow. |
| Standing vs. running jump | Freeze at apex to compare silhouettes; jump from idle and from sprint | If forward jump looks like a step, try knees tucked and heels back. Both jumps can share apex; running jump keeps forward lean and skips upright crouch. |
| Landing & step-off | Hold direction through landing; release at apex; walk straight off a ledge | Run-through lands into a knee bend matching the planted run leg; neutral release plays full settle. Step-off enters fall directly without push-off. |

**Apply displacement once per axis.** Strip horizontal root motion when game code drives forward travel, keeping vertical body bob. If physics calculates jump height, cancel overall vertical lift via hip/pelvis tracking while preserving leg tuck and extension. Never anchor airborne frames on the lowest visible pixel, or knee tucks will drag the torso downward.

## 3. Render the Reference Video

1. Lock camera, character scale, and ground line. Render an exact integer number of run cycles (dropping the duplicate loop-closing frame). For jumps, include push-off, apex, leg extension, touchdown, and recovery, logging each event timestamp.
2. Pad margins per [Canvas Size and Padding](animation-production.md#2-choose-canvas-size-and-padding-by-motion-direction) — add extra space for ponytails, capes, or weapons absent on the mannequin. Keep one canvas across the clip and turn off bones, floor, shadows, text, and VFX.
3. Render a clean `#00b140` green-screen MP4. Composite your transparency-verified character master onto the exact same green backdrop at matching facing, standing height, and ground line (swap colors everywhere together if the sprite contains green). Always start every action from the same pristine master to prevent drift.

Example: `Sprint_Loop` at 24 fps with a 16-frame cycle repeated 3 times = frames `0–47` (exactly 2s):

```bash
ffmpeg -framerate 24 -start_number 0 -i '%04d.png' -frames:v 48 -c:v libx264 -pix_fmt yuv420p -crf 16 run.mp4
```

## 4. Test One Clip with Omni-Reference

Prepare `run.mp4` (2s, 3 in-place rightward run cycles) and `hero.png` (green-screen master). Show both inputs to the user and confirm plan and budget per [Animation Production](animation-production.md). Quote first:

```bash
python3 <skill-dir>/meowa.py anim omni-ref \
  --ref-video ./run.mp4 --ref-image ./hero.png \
  --prompt "Make the character from @Image 1 perform three in-place rightward run cycles following @Video 1. Match the video's forward lean, arm swing, push-off, airborne phase, and footfall timing seamlessly. Preserve the image's proportions, outfit, and art style. Fixed side view, full body in frame, solid green background, no floor or shadows." \
  --style-mode hd --resolution 720p --high-frame-rate \
  --output-size-reference video:1 --remove-bg none --bg-color '#00b140' \
  --output-dir ./outputs/run-study --quote
```

Omitting `--duration` follows the video length; `video:1` locks output framing to the video; `--high-frame-rate` preserves more frames for picking. Check actual dimensions, frame count, and footfalls after download. Full flags and limits: [Omni-Reference Animation](../../references/frame-animation.md#omni-reference-animation-anim-omni-ref).

**Locking a custom jump apex:** Swap in your jump video and pass `--ref-image ./hero.png --ref-image ./apex.png` (Image 2 controls apex pose only), matching mannequin timestamps and re-quoting:

> Animate the character and style from @Image 1 performing one in-place jump matching @Video 1's fixed side camera and timing. Push off at 0.40s, hit the knee-tuck pose from @Image 2 with staggered boots at 0.73s, touch down at 1.07s, bend knees, and settle upright. Full body in frame, solid green background, no shadows.

Check the probed duration in `--quote` (fix with `ffprobe` if probing fails). Once approved, replace `--quote` with `--max-credits <approved> --idempotency-key <unique-key>` and run one clip. Recover interruptions via [Running and Outputs](../../references/running-and-outputs.md).

## 5. Pick Frames by Motion Events and Re-Playtest

Watch side-by-side at native speed, then pause by timestamp (fixed-fps video frame `N` starts at `N / fps`; WebP sums durations of frames `0..N-1`; examples zero-indexed):

| Test | Mannequin Input | Omni-Ref Output | Local Selection |
|---|---|---|---|
| Run | 2s, 24 fps, 48f, 3 cycles | 2s, 56f; frames 0, 18, 36, 54 match poses, 54–55 duplicate causing a loop hitch | Extract middle cycle frames 18–35 (18f across the original 2/3s cycle → 27 fps for this clip) |
| Jump | 2s, 30 fps, 60f; apex f22, touchdown f32 (~1067 ms) | 2s, 56f; apex f20, touchdown f29 (~1036 ms, ~31 ms early) | Standing jump starts f11, running jump f15, sharing apex; neutral landing f29–36, run-through hands off at f31 |

Verify left/right stride symmetry, stance duration, and loop seam on runs. On jumps, select ascent frames by vertical velocity and descent frames by fall progress to the predicted ground; trigger landing SFX on the real engine touchdown event, and re-measure separate accessory attachment points after any trim.

Inspect green-screen cutout on light and dark checkerboards (hair tips, hems, limb gaps, clipping), then replay the exact Step 2 test inputs comparing mannequin vs. final sprite. Fix broken feel in mannequin/physics first, missing key poses via references/pose images, and timing issues via [Speed and Trim](speed-and-trim.md), followed by [Cross-Action Anchor Alignment](animation-alignment.md) and [Game-Engine Integration](game-integration.md).

Preserve originals alongside trimmed selections, logging source clip, input version, event timestamps, frame ranges, anchors, and displacement ownership before scaling to additional actions.
