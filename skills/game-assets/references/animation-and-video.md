# Animation and video

## Choose the animation route

Use this order rather than routing directly to video:

1. Choose V1 or V2 using the [routing comparison](capability-routing.md#choose-v1-or-v2-animation). Default to V2 (`meowa-animation-run`), matching the web main panel (16 frames, Pixel, 480P), except where V1 Pixel better suits the motion. See [Frame animation (new)](#frame-animation-new). Choose HD explicitly for HD art.
2. Recommend V1 Pixel (`animate-run`) only for simple idle, walk, or run, following the comparison above; use `keyframes-run` for two or more controlled poses. These are separate web capabilities, with different frame limits and output formats.
3. Use `video-run` only when ordinary animation and keyframe control remain insufficient, or when the deliverable genuinely needs higher-resolution video.

## How to create a high-quality animation

Apply this preparation to frame animation. The directional padding and intelligence flags below belong to the established `animate-run` / `keyframes-run` paths; the web-default `meowa-animation-run` has its own controls below.

1. **Start from the action's first pose.** The source image becomes the first animation frame, so do not default to a neutral standing pose for every action. For an attack, start with the character holding the weapon in a ready-to-strike pose. For walking or running, start with the legs already separated, one forward and one back. Jump and idle animations are less sensitive to the starting pose. A correct action-ready first frame lets the model spend its frame budget on the action and return naturally to the starting pose; beginning from an unrelated idle pose creates wind-up or transition frames that often look like waste frames and make a clean loop harder.
2. **Prepare the pose with the appropriate still-image tool.** Use `image-edit-run` when one precise action pose is required; it is the highest-precision route. Use `character-multi-view-run` with an explicit action requirement in `--extra-constraint` when the same pose is needed across several directions. Eight-direction generation is faster for batching, but pose accuracy and directional consistency are usually lower than a focused still edit. Review the pose before animation.
3. **Describe the motion simply.** Use a short, direct action description rather than a complicated story. Good inputs include `The character slashes to the right, with flames on the sword`, `The character makes a small jump in place`, and `The character runs forward`. State the principal action, direction, and one important effect; give the animation model room to resolve the motion.
4. **Use the default prompt enhancement.** `animate-run` and `keyframes-run` enable prompt enhancement by default. The backend reads the source image and the user's motion description, translates non-English input into English, and rewrites it into language that the animation model can understand more reliably. Keep the user's input focused on intent; do not manually add a long technical prompt unless the enhanced result has been reviewed and needs a specific correction.
5. **Choose the intended Pixel or HD type.** For `animate-run`, an omitted type follows the web size preset (≤256×256 Pixel, otherwise HD). `--animation-model pixel-engine-v1.1` explicitly selects Pixel and `--animation-model frame-engine-v1.1` selects HD; an explicit choice is preserved. Pixel applies pixel-specific motion and edge handling and accepts PNG or static WebP. HD supports larger pixel artwork, chibi characters, and small HD or 2D characters, does not apply pixel-specific optimization, and accepts PNG, JPEG, or static WebP. Static WebP is converted to same-size PNG before prompt enhancement or animation. The source must satisfy the selected mode's size limits.
6. **Reserve action-specific motion space.** Inspect the prepared pose, content bounds, anchor, facing direction, and the full motion path before choosing four independent margins and the canvas aspect ratio. In-place walking/running needs modest margins; horizontal attacks and combos need forward width, while jumps need height. Do not give every action the same maximum square canvas or add headroom merely because the action is complex. Read the [action-specific canvas and padding guidance](../tutorials/frame-animation/animation-production.md#2-按动作方向选择画布与留白) for direction choices, worked examples, and the visual check before a paid submission. This guidance applies to both Pixel and HD; their input limits remain separate.
7. **Keep pixel characters compact, then pad.** Keep the pixel character content at 128×128 or smaller whenever practical, then expand the transparent canvas without resampling the character. Set top, down, left, and right padding independently for the actual motion path. For a 64px pixel character, prefer a final padded canvas no larger than 128×128. A Standard pixel-animation canvas cannot exceed 256px on either axis; Advanced allows up to 320px. Calculate the final width as `source width + left + right` and final height as `source height + top + down` before submitting. Preserve the subject's anchor, and verify that the subject, weapon, and effects will not touch a required edge during the motion.
8. **Review the prepared source before generation.** Check the visible content bounds, transparent margins, action direction, first pose, scale, and anchor. For keyframe animation, ensure every keyframe uses the same canvas dimensions, anchor, and padding. Insufficient motion space and unsuitable poses are among the most common causes of failed or low-quality animation.

## Capability-specific guidance

### Seamless images

Use seamless-image processing mainly for horizontally scrolling backgrounds, vertically scrolling backgrounds, or large repeating maps such as those used by survivor-style games.

### Sprite animation

- To add deterministic VFX, blade trails, afterimages or glow to existing GIF/WebP frames, use the local [VFX Workshop](../vfx/README.md).
- Apply the complete high-quality animation workflow above before generation.
- Use `meowa-animation-run` for the web-default frame animation. The established `animate-run` and `keyframes-run` modes remain separate options; their general frame mode outputs at no more than 480p even with a larger source.
- Re-edit a generated GIF or WebP with `animation-edit-run` to change character appearance or effects at lower cost. Frame editing can reskin the animation, but it generally cannot change the underlying motion.

### Short video

Use `video-run` only after ordinary animation and keyframe control are unsuitable, or for highly detailed material that needs more resolution than frame animation can provide.

## Purpose

Use this module only after the source still asset is visually stable. Choose seamless processing for a repeating background, sprite animation for frame-oriented game motion, or short video for a rendered clip.

| Capability | Command | Final role | Main limitation |
|---|---|---|---|
| Make an image seamless | `self-loop-run` | Produce a horizontally, vertically, or four-way repeating image | Inspect the repeated seam |
| Create frame animation with the web default | `meowa-animation-run` | Produce lossless WebP and optional standalone WAV | Pixel inputs at most 320px per side; select Pixel/HD explicitly |
| Use the established sprite-animation engine | `animate-run` | Produce WebP, GIF, or a sprite sheet | Frame choices depend on intelligence; source size selects the initial Pixel/HD type |
| Control frame animation with key poses | `keyframes-run` | Produce frame animation constrained by two or more poses | Every keyframe must share dimensions, anchor, and padding |
| Inspect recommended video prompts | `video-prompt-list` | Review built-in action and direction prompts before generation | Select the same motion mode intended for generation |
| Create a short video clip | `video-run` | Animate a first frame or references into a higher-resolution clip | Returns raw video, not ready-to-use game frames |

Use `animation-edit-run` from the UI and image-editing module when the source is already an animated GIF or WebP and the user wants to preserve its timing rather than design a new motion.

## Seamless image motion

```bash
python3 skills/game-assets/meowart_api.py self-loop-run \
  --image-file <background.png> \
  --variant four-way \
  --resolution 1K \
  --output-dir <output-dir>
```

- Use `horizontal` for side-scrolling backgrounds, `vertical` for vertical motion, and `four-way` for continuity on both axes.
- Generation speed mirrors the web control: `normal` or `fast`.
- Inspect the seam by repeating the output at least twice in the loop direction.

## Sprite animation

Do not run this command until the input has passed the preparation sequence above. An omitted image type follows the web source preset: up to 256×256 selects Pixel, larger inputs select HD. Pass `--animation-model` explicitly to override it; source validation does not change an explicit choice. Static WebP is converted to same-size PNG before prompt enhancement or animation.

```bash
python3 skills/game-assets/meowart_api.py animate-run \
  --image-file <character.png> \
  --prompt "A compact eight-frame idle animation with subtle breathing and cloth movement" \
  --output-frames 8 \
  --output-format webp \
  --animation-type idle \
  --animation-model pixel-engine-v1.1 \
  --intelligence standard \
  --optimize-prompt \
  --color-count 32 \
  --padding-top 16 \
  --padding-down 8 \
  --padding-left 12 \
  --padding-right 20 \
  --remove-bg-method advanced \
  --background-color '#c6c6c6' \
  --output-dir <output-dir>
```

Output formats are WebP, GIF, or spritesheet. Stable animation types are `idle`, `walk`, `run`, `jump`, `attack`, `hit`, `defeated`, and `other`.

The public image-type choices are `pixel-engine-v1.1` (Pixel) and `frame-engine-v1.1` (HD); omitted follows the source size as described above. `--intelligence` defaults to `standard`; `advanced` uses the newer animation path, costs 40 credits before background removal, and supports every integer frame count from 3 through 16. Standard costs 30 credits before background removal and supports 4, 6, 8, 10, 12, or 16 frames. Background removal adds the shared 0/5/10-credit tier charge. Prompt optimization is enabled by default and uses the same image type and intelligence selection as generation; use `--no-optimize-prompt` only when the supplied prompt is already final.

For pixel animation, `--color-count` accepts 2–64. The four padding options accept independent non-negative pixel counts and add transparent canvas without resizing the source. The runner validates the resulting pixel canvas before submission, preventing a paid request when either axis would exceed 256px for Standard or 320px for Advanced. A 64px character can technically use a canvas above 128px, but 128×128 or smaller is recommended for more consistent animation.

Choose directional padding from the actual action rather than applying the same value everywhere. For example, a compact jump usually needs top padding but little extra horizontal space, while a right-facing sword attack usually needs right padding and only modest padding elsewhere. Visually inspect the prepared source again before submission: the required motion path should have clear transparent space, while the character should still occupy a useful portion of the canvas.

Use 8 frames for most common actions. Use 12 or 16 frames when an action genuinely needs more phases or a slower transition. A 16-frame run has twice the temporal budget of an 8-frame run, so the model may invent an extra motion beat instead of simply improving the same action. When using 16 frames, slow the intended action explicitly with wording such as `jumps gently`, `attacks slowly`, or `moves gradually` to reduce unwanted extra motion. Prefer keyframes when exact intermediate poses matter more than free motion. Frame choices follow the selected capability: `animate-run` Standard uses 4/6/8/10/12/16, Advanced uses every integer 3–16; `keyframes-run --total-frames` uses 6/8/10/12/16/20; `meowa-animation-run` uses 8/16/24/32. Odd counts are valid for Advanced; do not infer a shared limit from Pixel/HD.

Keep prompts motion-focused. Specify the action, intensity, camera behavior, loop requirement, and what must stay fixed. For pixel art, preserve the source silhouette, palette, and hard edges.

## Frame animation (new)

```bash
python3 skills/game-assets/meowart_api.py meowa-animation-run \
  --image-file <character.png> \
  --prompt "Character performs one attack and returns to the starting pose" \
  --style-mode pixel \
  --resolution 480p \
  --alpha-mode sharp \
  --output-frames 16 \
  --quality-mode standard \
  --remove-bg-method standard \
  --background-color '#c6c6c6' \
  --animation-mode loop \
  --optimize-prompt \
  --padding 16 \
  --padding-alignment center \
  --output-dir <output-dir>
```

The defaults mirror the web UI: 16 frames (2 seconds), Pixel Style, 480P, Detailed quality for Pixel and Standard quality for HD, standard background removal, a `#c6c6c6` solid background, loop motion, and prompt optimization enabled. Frame choices are 8, 16, 24, and 32. For a physically consistent character turnaround without mirrored left/right views, use the Multi-view prompt and 32-frame loop documented under Eight-direction characters in `pixel-and-hd-assets.md`. Pixel inputs must not exceed 320 pixels on the longest side; both Pixel and HD support 480P, 720P, 1080P Fast (`--resolution 1080p`), and 1080P Full (`--resolution 1080p_full`). 720P adds 10 credits. Fast 1080P costs 30/35 generation credits for Standard/Detailed at 1–2 seconds (35/40 at 3–4 seconds); Full 1080P uses the original 480P/720P model and prompt format with 20/30 steps and costs 40/45 at 1–2 seconds (45/50 at 3–4 seconds). Removal charges are unchanged. At either 1080P choice an omitted `--remove-bg-method` defaults to `none` with a green `#00b140` background (clean it up later for free in the Meowa Background Removal Workshop); 480P/720P keep `standard` + `#c6c6c6`. Pass `--remove-bg-method standard` explicitly to pay for removal at 1080P. `--high-frame-rate` is off by default. When it is set and `--remove-bg-method` is omitted, removal becomes `none` and an omitted `--background-color` becomes green `#00b140`. An explicit removal choice still wins. The flag keeps every generated frame instead of sampling down to 8/16/24/32; pixel mode still pixelates every frame and removal still applies per frame. Pixel defaults to `--alpha-mode sharp`; HD keeps its existing `--alpha-mode soft` default. Both styles accept `soft` to preserve translucent regions and `sharp` to binarize alpha. Background removal choices are `none` and `standard`; `advanced` remains visible but is temporarily unavailable. Standard and Detailed output quality are available; Ultimate remains visible in the product but is still in development.

Meowa animation with background removal returns `video_path` (background-removed WebP) and `background_video_path` (background-retained WebP), with matching frame count and timing. Pixel outputs are both pixelated. With `none`, only `video_path` is returned unless HD auto scaling is enabled.

HD-only `--auto-scale-to-input` is off by default and adds no credits. After generation and optional background removal, it reverses input scaling and padding using Lanczos, restoring the uploaded image dimensions without stretching. It always returns two final outputs: the generated-size WebP `background_video_path` and the input-size WebP `video_path` (background removed if requested). It also applies to first/last-frame generation and HD video-reference editing; the latter restores the reference video dimensions. Frame timing and alpha are preserved.

With standard background removal, `--remove-bg-batch-size` accepts `2`, `4`, `8`, or `16` (default): highest, high, medium, or low quality. Removal costs `ceil(output_frames / batch_size) × 5` credits. At 16 frames (2 seconds), batches of 4 cost 20 removal credits, added to generation credits. `none` costs zero removal credits and makes no removal calls. With `none`, the background defaults to green (`#00b140`) for later cleanup in the Meowa Background Removal Workshop; an explicit `--background-color` overrides this.


Add `--last-image-file <last-frame.png>` for first-to-last-frame control. The two images must have identical dimensions. When a last frame is supplied, the runner ignores `--animation-mode loop` and submits `non_loop`, because the exact last frame is the endpoint, and an omitted `--output-frames` defaults to 24 (3 seconds) instead of 16, matching the web UI: 2-second first/last clips tend to freeze between the two frames. Pass `--output-frames` explicitly to keep another duration.

Use `--style-mode hd` for smooth high-definition output. HD supports `none` and `standard` background removal; `advanced` is temporarily unavailable. Source padding stays independent from style and is applied before generation. The final downloaded WebP always loops; `--animation-mode` controls the motion design rather than the playback metadata.

### V2 review and frame cleanup

Review V2 output frame by frame and in playback before handoff. Looping playback metadata alone does not guarantee a seamless motion cycle.

- **Extra run frames:** V2 running animations often contain a few extra frames that disrupt the loop. The agent should extract frames from the declared final animation, inspect the full cycle and last-to-first transition, and trim redundant frames when needed. Replay the shortened cycle to verify the gait, rhythm, and loop boundary; do not delete frames solely to reach a preset count.
- **Bright opening frames:** occasionally the first one or two frames are brighter than the rest. Check for an opening flash and remove those frames if they are defective and the remaining motion still works. Do not remove them automatically when they contain a required starting pose or meaningful action.
- **Save and verify:** keep the downloaded original and save the cleaned animation separately. Preserve canvas size, alpha, and retained-frame durations; apply the same frame selection to removed-background and retained-background variants. Update the local `final_outputs.json` with reviewed final deliverables, then verify the exported files in playback. Keep extracted frames and other review artifacts out of the deliverables.

## Keyframe-controlled animation

Use keyframes for ordinary complex actions before falling back to video. Include frame `0`, add one or more important intermediate or final poses, and keep every image on the same canvas with the same character scale, anchor, and transparent padding.

```bash
python3 skills/game-assets/meowart_api.py keyframes-run \
  --keyframe 0=<attack-start.png> \
  --keyframe 4=<attack-impact.png> \
  --keyframe 7=<attack-recovery.png> \
  --keyframe-strength 4=0.85 \
  --prompt "The character performs one clear rightward sword attack and returns to the starting stance" \
  --total-frames 8 \
  --output-format webp \
  --animation-type attack \
  --color-count 32 \
  --padding-top 8 \
  --padding-down 8 \
  --padding-left 4 \
  --padding-right 24 \
  --remove-bg-method advanced \
  --output-dir <output-dir>
```

Frame indices begin at `0` and must be smaller than `--total-frames`. Supply at least two unique keyframes, including frame `0`. Use an even total frame count. Keep the prompt simple and describe the transition shared by the supplied poses.

Repeat `--keyframe-strength INDEX=STRENGTH` for any keyframe that needs a non-default strength from 0 to 1. Keyframe runs expose the same animation model and prompt-optimization controls as ordinary animation.

## Short video

Review the built-in action prompts before writing a custom prompt:

```bash
python3 skills/game-assets/meowart_api.py video-prompt-list \
  --motion-mode controlled
```

Use `controlled` when the final keyframe must be followed closely. Use `complex` when the motion is more complex and general video quality matters more than strict first-to-last-keyframe control.

Keep video prompts short, clear, and literal. Video models follow long or complicated instructions less reliably than language or image-generation models. Describe the subject, one principal action, its direction, and at most one important effect. Use a built-in `--action` and `--direction` prompt when it already matches the request.

Create from a first frame:

```bash
python3 skills/game-assets/meowart_api.py video-run \
  --start-keyframe <start.png> \
  --prompt "The knight raises the shield, braces, and returns to the starting stance; locked camera" \
  --resolution 480p \
  --frame-count 32 \
  --motion-mode complex \
  --animation-type idle \
  --output-dir <output-dir>
```

Create a transition controlled by explicit start and end keyframes:

```bash
python3 skills/game-assets/meowart_api.py video-run \
  --start-keyframe <start.png> \
  --end-keyframe <end.png> \
  --prompt "A clean attack transition from the first pose to the final pose; locked camera" \
  --resolution 720p \
  --frame-count 48 \
  --motion-mode controlled \
  --animation-type attack \
  --output-dir <output-dir>
```

`--first-frame` and `--last-frame` remain aliases for `--start-keyframe` and `--end-keyframe`. Supplying only a start keyframe uses it as the visual reference. Supplying both selects first-to-last keyframe control. The service chooses the output canvas automatically from the prepared references; do not pass or invent an aspect ratio. Supported frame counts are 32, 40, and 48. Use `--pixel` for pixel-art motion. Public `video-run` generations do not generate audio.

Instead of a free-form prompt, action templates may be selected with both `--action` and `--direction`. Never pass only one of the pair.

`video-run` returns the raw generated video. It does not automatically extract frames or remove their backgrounds. Those steps require manual timing, frame selection, and cleanup that AI does not yet handle reliably. Import or drag the video into [Meowa](https://meowa.ai/) for manual editing when game-ready animation frames are required.

## Validate

- Play the final animation or video from start to finish.
- Check frame count, duration, dimensions, alpha, and output format.
- Check the loop boundary for idle, walk, run, or looping background motion.
- Confirm the camera does not drift unless the prompt explicitly requests it.
- Confirm pixel animation remains crisp at integer zoom.
- Deliver only files listed in `final_outputs.json`.

## Animation Edit

Use `meowa-animation-edit-prompts` and `meowa-animation-edit-run` for omni-reference animation editing with 0–1 reference video (MP4 or animated GIF/WebP, at most 4.5 seconds and 32 MiB) and 0–3 reference images (at least one media input required). Cite slots as `@视频 1` / `@图片 1..3` (or `@Video 1` / `@Image 1..3`). `--output-language zh|en` defaults to `zh`.
Polishing (`meowa-animation-edit-prompts`) returns two reviewable fields (`edit_intent`, `video_description`) and is manual and optional; generation requires a nonblank `--edit-intent`.
The preset matches the Animation Edit web tab: Detailed quality, Pixel / 480p / no background removal (`none`) + green screen (`#00b140`). When `--duration-seconds` is omitted with a reference video, the tier is selected automatically (source ≤2s → 16 final frames, 2–3s → 24, 3–4.5s → 32) and final lossless WebP timing is retimed to match Video 1's duration without dropping frames; pass `--duration-seconds 2|3|4` to override explicitly (image-only defaults to 2s). Sources between 4s and 4.5s stay on the 4-second tier so Meowa 32-frame outputs can be reused.
Pricing: base 480p generation costs 15 credits for 2s or 20 for 3–4s; 720p adds 15 credits (1080p is not supported in omni-reference mode); uploading a reference video adds 5 credits, and each reference image adds 2 credits; standard background removal adds 5 credits per batch (2/4/8/16).
Reference and generated video use 56/73/90 frames at 24fps for the 2/3/4-second output tiers. Resampling retimes one complete action without repeating cycles. The shared 8/16/24/32 mapping remains 56/56/73/90; automatic selection has a two-second output minimum.
Only final media is downloaded, using the existing animation job polling and artifact allowlist.

Video-reference editing: both `meowa-animation-edit-prompts` and `meowa-animation-edit-run` accept `--background-color '#RRGGBB'` (default `#00b140` green screen). The same color fills transparent pixels in every reference-animation frame and reference image; opaque pixels are unchanged. Use the same color for polishing and generation. Background filling adds no credits.

Video-reference modes: `--style-mode pixel|hd` (default pixel), `--resolution 480p|720p` (default 480p; affects generation clarity without changing final pixel output dimensions), `--duration-seconds 2|3|4` (when omitted with reference video, matches Video 1's duration by adjusting output frame rate without dropping frames; pass 2/3/4 to override explicitly; defaults to 2s for image-only runs), `--remove-bg-method none|standard` (default none), `--remove-bg-batch-size 2|4|8|16` (default 16), `--high-frame-rate` (default off; keeps every generated frame without sampling), `--alpha-mode sharp|soft` (default sharp; choose soft for HD translucent edges), `--output-size-reference auto|custom|video:1|image:1|image:2|image:3`. Pixel outputs must be at most 320 pixels per side. Stage1 keeps original resolution; generation uses nearest-neighbor integer scaling for Pixel or Lanczos scaling for HD, with the shared image-animation padding geometry. Generated Pixel frames use the same perfect-pixel and background-removal ordering as image animation. HD uses the same frame extraction and removal path.

Image and video-reference animation share the same discount display: the struck-through original price is 15 credits above the actual calculated charge. The CSV `display_original_credits` column is display-only; API charges and refunds continue to use `total_credits`.


### Frame Animation V2 audio and timing

Prefer leaving `--audio-description` empty and keeping prompt optimization enabled (the default). Audio polishing selects the defining sound from the action; a magical transformation should emphasize its transformation sound rather than routine jumps, wind or footsteps.

If supplying a description, write one short sentence about the main sound itself, with only useful acoustic qualities, for example `--audio-description "A rising crystalline transformation chime with a resonant decay"`. Avoid action narration, timestamps, loop instructions and a sound for every movement. For 1–2 seconds, use one main effect with at most one optional transition; for 3–4 seconds, use one or two main effects with at most two optional transitions. Omit transitions when unnecessary.

Prompt optimization generates the audio description when blank and refines it when supplied. With `--no-optimize-prompt`, an empty description disables audio; a supplied description goes directly to audio Stage2 without Stage1 rewriting. First-frame and first/last-frame generation share these audio runners; reference-video editing does not expose audio generation yet. The visual runners produce the action prompt, while the audio runners produce one coherent `overall_soundscape` sentence, assembled without inserting sound into the action text. Background music is fixed to `N/A`; this path generates sound effects without music or speech.

Both Pixel and HD frame animations return lossless WebP. Background removal or input-size restoration can add a second final WebP. When audio is enabled, `audio_path` is a separate PCM WAV aligned to the animation origin and actual duration, without changing audio speed. Outputs retain source duration and the selected frame count rather than forcing 8fps. Only declared final outputs are downloadable; provider/raw intermediate videos remain private.
