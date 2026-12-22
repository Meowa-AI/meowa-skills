# Animation Production: Shared Pixel and HD Guide

This guide centers on Frame Animation V2 (`meowa.py anim v2`) for both Pixel and HD assets. Finish [Character Design](character-design.md) first, then prepare poses, canvas padding, and frame endpoints, prototype, review, clean up, and deliver. Static character tasks stop before this guide.

When you need exact mid-air poses or foot-contact timing, read [Mannequin Playtest & Omni-Reference](mannequin-motion.md) first: playtest a 3D mannequin in-engine, render the chosen motion video, and drive your approved character with `anim omni-ref`. All background, canvas, and QA rules below still apply.

Lock action purpose, facing direction, one-shot vs. loop, endpoint requirements, and delivery format upfront. Stay strictly within approved budget and authorization; recovery, output folders, and deliverable rules follow [Running and Outputs](../../references/running-and-outputs.md). Read downstream inputs from each job's `final_outputs.json`.

## 1. Prepare Action Poses and First and Last Frames

### Confirm Background Purpose Before Generating

Confirm upfront whether the animation uses **green-screen cutout**, **non-green-screen cutout**, or **promo showcase (no cutout)** — reuse the choice if already stated.

- **Free green-screen cutout:** Prepare a clean transparent master first, fill green screen, disable paid cutout during generation (`--remove-bg none`), and key later via local script or Meowa's free web Cutout Workshop.
- **Non-green-screen cutout:** Choose backdrop and cutout tier by asset; see [High Frame Rate Guidance](#4-generate-prototypes-high-frame-rate-and-resolution).
- **Promo showcase (no cutout):** Use solid white across all inputs and endpoints (`--remove-bg none --bg-color '#ffffff'`) and confirm every frame stays white. Fill a transparent master directly with white — skip green screen.

Use green screen only when transparency is needed; promo clips should not risk green spill.

### Prepare a Clean Transparent Sprite Before Adding Green Screen

**Always remove the background and verify clean transparent edges BEFORE filling green screen.** Pasting an opaque-background character onto green traps original background specks and pale halos around the silhouette, which propagate across frames and resist green-screen keying afterward.

Generate masters with native transparency from the start when possible (`--remove-bg standard` is free on `image-2.5`, `image-2.6`, and `nano-banana-3`). Verify actual alpha and outlines — having an alpha channel or passing `--remove-bg` does not guarantee clean edges.

If an existing sprite is opaque, isolate it cleanly first via one of two routes:

- **Dedicated cutout:** Run `meowa.py tools remove-bg --style-mode pixel|hd`. Static images default to `--remove-bg standard` (self-developed matting); escalate to `--remove-bg advanced` if needed ([Background Removal](../../references/image-tools.md#background-removal-tools-remove-bg)). Pixel `advanced` requires a solid source background with exact `--bg-color`; pixelate pseudo-pixel art before cutout.
- **Edit-based transparent redraw:** Run `tools edit` with `image-2.5`/`image-2.6`/`nano-banana-3` and `--remove-bg standard`, prompting to output the identical character on a transparent background. Because editing bills as a generation and can subtly alter pixels, prefer `tools remove-bg` whenever pixel-exact preservation matters ([Native Transparency Tips](../../references/pixel-and-hd-assets.md#native-transparency-tips-image-25-image-26-nano-banana-3)).

Once transparent edges pass QA, composite green (`#00b140`, or another contrasting solid color if the character has green parts) strictly behind the sprite at the same canvas size without scaling. **Inspect both after cutout and after filling green** (hair strands, hems, weapon gaps, translucent areas) — green immediately reveals missed halos. Fix halos before paying for animation. Match backgrounds across first/last frames (blank frames use the same solid fill). Setting `--bg-color` on an `anim` command never removes an opaque background already baked into the input image.

### Prepare and Verify Action Poses

**Confirm the character art works as an idle first frame.** Idle motion should fit the creature's anatomy and stance (e.g., a crouching stag pawing the ground ready to charge). Edit mismatched poses with `tools edit` first; verify planted feet and center of gravity for grounded characters or hover stance for flyers, then reuse that approved idle as the continuity anchor.

Most actions only need a first frame; use first + last frames when both endpoints must be locked. Prepare action-ready poses with `tools edit`:

```bash
python3 <skill-dir>/meowa.py tools edit \
  --source <approved-character.png> \
  --prompt "Preserve character, palette, and art style; change pose to a rightward sword-slash windup while keeping the foot anchor fixed" \
  --style-mode hd --model image-2.5 --remove-bg standard \
  --output-dir ./outputs/knight-attack-pose
```

Use `--style-mode pixel` for pixel sprites. Do not pass `--strict` on large pose changes (`--strict` locks existing pixel layout). Re-verify likeness, dimensions, foot anchor, and alpha edges after editing (edits can reintroduce backgrounds), then apply the confirmed solid fill.

Explicitly restate unusual anatomy that tends to drift during motion (e.g., *"faceless smooth humanoid head with no eyes, nose, or mouth"* or *"single large vertical eye only"*) in both pose-edit and animation prompts, then verify retention in playback.

Choose frame endpoints by goal:

| Animation Goal | First Frame | Last Frame & Prompt |
|---|---|---|
| Single attack | Action windup pose | Usually first frame only; describe one strike + recovery (`non_loop`) |
| Walk / repeating loop | Mid-stride or ready stance | Usually first frame only; describe one full cycle connecting back smoothly |
| Transformation | Base form | Edited transformed form as `--last-frame`; describe a clean transformation |
| VFX appear | Blank solid canvas | Finished VFX still as `--last-frame`; describe appearing from empty air |
| VFX dissipate | Finished VFX still | Blank solid canvas as `--last-frame`; describe fading away |

Blank frames use the exact target solid color; first and last frames must share identical dimensions, background, camera, and anchor. If a transformation grows larger, expand both frames identically without scaling either character. First+last transitions are `non_loop`.

## 2. Choose Canvas Size and Padding by Motion Direction

**Size each action's canvas to its actual motion envelope — never dump every action into one oversized square canvas.** In-place walks do not need half a screen of empty forward space, and horizontal combos do not need tall empty headroom. Wasted margin starves the character of effective resolution (`720p`/`1080p` are generation quality tiers, not required input sizes).

Measure the approved starting pose's tight content box `w × h`, estimate maximum reach for limbs, weapons, projectiles, and VFX, and build `(w + left + right) × (h + top + bottom)`. Trim old unneeded margins first so you never double-pad, and never shrink the character to create room.

| Action | Priority Margin | Common Waste |
|---|---|---|
| In-place idle, walk, run | Small margin all around for arm swing, stride, and bob | Huge empty forward space as if crossing the screen |
| Light/heavy melee, combos | Forward horizontal reach for strikes/weapons; add headroom only for uppercuts/overhead swings | Oversized empty headroom on flat combos |
| Throw | Backswing behind shoulder + release path (projectiles exiting frame need not fit full flight) | Empty headroom or ultra-wide canvas for the whole trajectory |
| Jump | Headroom matching jump arc + landing buffer; keep tight width for in-place jump | Applying jump canvas height to non-jump moves |
| Leap slam / dive attack | Estimate vertical arc, forward lunge, and ground impact radius together | Static-pose framing or blind equal margins |
| Spin / whirlwind | Outstretched-arm spin radius + airflow | Extra headroom with zero upward lift |

For example, a left-facing character with a `96×192px` content box might start with `120×208` for walk (12 left/right, 8 top/bottom), `240×216` for a forward combo (132 left, 12 right, 12 top/bottom), and `144×304` for jump (24 left/right, 96 top, 16 bottom). Adjust these illustrative splits to your actual pose, reach, and endpoint caps (roughly half a body-height of headroom is a good starting estimate for jumps).

**Inspect every action's input image before paying.** Justify every large empty margin with a concrete motion phase; trim dead space, confirm intact silhouette/anchor, and never assume "under API size limit" means well-framed.

**Prototype 1–2 representative actions before batching.** Start with a walk/jab plus one high-reach action to expose canvas clipping or dead space early. Passing a walk never validates a jump, throw, or spin — prototype each distinct motion class before scaling out within approved concurrency/budget. Follow [Review Order](#6-review-order-motion-and-canvas-before-details).

All frames, endpoints, and stitched segments of one clip must share identical canvas, scale, and anchor; different actions can use different generation canvases and unify later via metadata pivots or post-export padding without sacrificing generation detail. If trimming post-generation, preserve originals and apply one uniform crop across the whole clip (never per-frame tight cropping).

`anim v2` accepts uniform `--padding N` **or** directional `--padding-top/--padding-bottom/--padding-left/--padding-right` (with `--padding-alignment`) — **they are mutually exclusive (exit code 2 if combined)**. Skip CLI padding when the input canvas is already padded locally. Check [Frame Animation Reference](../../references/frame-animation.md) and [Pixel-Specific Constraints](pixel.md#3-animation-production-and-pixel-specific-constraints) for limits.

### Get User Sign-Off on Input Frames First

Display the exact first frame (and last frame if used) with action plan, canvas size, and margin rationale for user sign-off before submitting paid generation. Skip re-asking only if these exact final inputs were already approved (character design approval alone does not cover pose/canvas inputs).

## 3. Multi-Direction Strategy: Mirror, 3D Skeleton, or Turnaround

- **Mirror left/right whenever gameplay allows:** For side-scrollers where equipment flipping is acceptable, generate one direction and mirror in-engine.
- **Need synchronized single/4dir/8dir humanoid actions matching built-in presets:** Use **3D Skeleton Animation** (`anim skeleton-search` / `skeleton-catalog` / `skeleton-motion` → zero-credit `anim skeleton-preview` for user sign-off on camera angle, facing, and motion → `anim skeleton --config @... --quote` → generate). Unless already stated or clear from the project, confirm perspective (`--camera-preset side` explicitly for side-scrollers; backend defaults to `topdown` 25° + front `S`), direction count, and resolution cost (`1080p`+ costs substantially more; prototype with `single` or `4dir`, while `8dir` requires `1080p`+); see [3D Skeleton Animation](../../references/frame-animation.md#3d-skeleton-animation-anim-skeleton).
- **Custom multi-angle actions:** Independent V2 runs drift in timing and appearance; first lock consistent poses with [Eight-Direction Turnaround](../../references/image-tools.md#eight-direction-turnaround-tools-multi-view) (`tools multi-view`, using non-mirrored mode for asymmetric characters), then animate and inspect each angle.

## 4. Generate Prototypes: High Frame Rate and Resolution

Choose `--high-frame-rate` by confirmed background and purpose rather than toggling blindly:

| Background & Purpose | High Frame Rate | Cutout Plan |
|---|---|---|
| Green-screen animation | Enable `--high-frame-rate` to keep all generated frames | Disable paid cutout (`--remove-bg none`); key green screen locally or on web |
| Non-green-screen needing cutout | Omit `--high-frame-rate` | Match cutout tier to asset to reduce per-frame matting cost |
| Promo showcase (no cutout) | Enable `--high-frame-rate` | Explicit `--remove-bg none`; keep chosen backdrop |

Use green screen for free cutout via [meowa.ai](https://meowa.ai/) Cutout Workshop (switch solid color if the character is green) and white for promo clips. Standalone glowing VFX can use pure black with chroma/luma keying to keep soft alpha (never delete black if the subject relies on black fills). Always prepare the input background itself — prompting a background color alone is insufficient.

**Express attacks and spells through body motion first:** Favor posture, form shifts, color accents, or close-body glow; add large outward VFX only when requested (and pad canvas accordingly) or generate standalone overlay VFX separately.

`--high-frame-rate` adds zero generation fee, though combining it with paid per-frame matting increases matting cost. Examples below disable cloud matting to keep green screen for local/web keying.

Choose **generation resolution** by stage:

- **Low-cost exploration (`--resolution 480p`):** Test direction, timing, and prompt wording cheaply; keep `480p` directly if quality already meets requirements.
- **Quality focus (`720p` / `1080p` Speed):** Higher resolution sharpens pixel stability and HD detail — especially helpful on larger pixel sprites (`≥200×200px`). Choose between `720p` and `1080p` (Speed) by budget and visual inspection.
- **Speed vs. Full (`1080p_full`):** `1080p_full` is more stable but noticeably slower; use when stability outweighs turnaround time. Speed can occasionally flicker background color — always watch full playback, never trust a single frame.

Generation resolution is independent of sprite size: never pre-upscale input sprites to justify higher resolution, and never expect resolution to fix a bad starting pose.

Example HD one-shot attack (switch to `--style-mode pixel` for pixel sprites after checking [Pixel-Specific Constraints](pixel.md#3-animation-production-and-pixel-specific-constraints); use `loop` for repeating cycles):

```bash
python3 <skill-dir>/meowa.py anim v2 \
  --first-frame <approved-attack-pose.png> \
  --prompt "Character performs one rightward sword slash and returns to windup stance, fixed camera" \
  --style-mode hd --resolution 720p \
  --frames 16 --animation-mode non_loop \
  --high-frame-rate \
  --remove-bg none --bg-color '#00b140' \
  --output-dir ./outputs/knight-attack-animation
```

With `--high-frame-rate`, `--frames 16` selects the ~2s duration tier rather than forcing 16 output frames; check actual frame count and timings on disk. Prompt optimization runs by default (leave `--audio-description` blank so polishing selects the primary sound). **Exit-code-2 trap:** never combine explicit `--optimize-prompt` with `--idempotency-key`; for idempotent retries, polish once with `anim v2-prompt`, then submit verbatim via `--no-optimize-prompt --idempotency-key <key>` (or omit `--optimize-prompt`).

Prompt polishing can occasionally strip pauses, combo order, or required poses. Write sequence order, pauses, and key poses explicitly; if anything drops, refine wording or submit finalized text verbatim with `--no-optimize-prompt`.

Duration tiers are approximate (e.g., 3.75s for a 4s request is normal) — log actual duration instead of auto-stretching unless exact timeline length is required.

Transformation / VFX example using first + last frames (~3s default tier prevents mid-clip freeze):

```bash
python3 <skill-dir>/meowa.py anim v2 \
  --first-frame <original-form.png> \
  --last-frame <transformed-form.png> \
  --prompt "Flames engulf the knight as they transform into the blazing armor form in the final frame, fixed camera" \
  --style-mode hd --resolution 720p \
  --frames 24 --animation-mode non_loop \
  --high-frame-rate \
  --remove-bg none --bg-color '#00b140' \
  --output-dir ./outputs/knight-transformation
```

For VFX appearing from nothing, swap `--first-frame` to a matching blank solid frame. Full V2 options live in [Frame Animation Reference](../../references/frame-animation.md).

## 5. Multi-Move Sequences and Segmented Assembly

Match production method to gameplay controls. **When one button triggers one move, deliver independent single-move clips — never force players to watch an uninterruptible jab-uppercut-hook chain.** You can either generate each move separately or generate a paused sequence and slice it cleanly.

| Method | Best For | Primary Check |
|---|---|---|
| Per-move generation | Different windup, weight, duration, or canvas per move, or solo iteration | Clean anticipation + recovery per clip; consistent scale and ready stance across clips |
| Sequence-then-slice | Shared-stance attacks needing tight visual continuity | Clear recovery pauses between moves; zero bleed; every slice works standalone |
| Uncut combo clip | Uninterruptible canned combos or cutscenes | Correct order, pacing, and endpoints; never mislabel as single moves |

### Slicing a Multi-Move Sequence into Standalone Moves

State facing, stance, move order, and require **one attack at a time, returning to the same ready stance with a brief pause before the next move** (e.g., *"Facing left in place, throw a jab, an uppercut, and a low hook; return both fists to chest guard and pause ~0.2s after each strike, fixed camera"*). Use `--animation-mode non_loop` so the model does not inject redundant loop-return frames. Verify whether the pause gives a true cut point (an extended fist is not a recovery) and check for forward foot drift, height shift, or body morphing across strikes.

Validate the whole clip via [Review Order](#6-review-order-motion-and-canvas-before-details) first, then cut inside stable recovery pauses and test every slice standalone and chained into idle/other moves. Never slice blindly by equal timestamps; redo broken moves instead of forcing unusable cuts. Keep originals and log cut ranges, preserving exact pixels, canvas, frame durations, and matching WAV/backdrop trim ranges.

Neither per-move nor sequence-then-slice wins universally — test a small batch first within budget before scaling.

### Generate Complex Motions in Segments and Stitch

Multi-phase moves (leap → slash → land) can use ~4s (`--frames 32` tier; HFR keeps all frames) or split into three first+last segments sharing approved keyframe images `A`, `B`, `C`, `D` on identical canvas/scale/anchor:

| Segment | First → Last | Example Phase |
|---|---|---|
| 1 | A → B | Crouch windup and launch airborne |
| 2 | B → C | Mid-air slash and drop to ground |
| 3 | C → D | Landing impact and recover to idle |

Reuse each segment's approved end frame as the next segment's start frame (matching duration tier to each segment's complexity). After stitching in original timing order, inspect every seam for position pops, stalls, or velocity snaps (reuse `A` for `D` if looping, and inspect the wrap seam too).

### Throws and Runtime Combos

For throws, summons, and partner combos assembled live by game code, prepare endpoints upfront per [Combo Assembly](combo-assembly.md); for timing compression and trimming, see [Speed and Trim](speed-and-trim.md).

## 6. Review Order: Motion and Canvas Before Details

If the user wants a reusable pixel template, [track their selections by move, facing and version](animation-to-template.md#keep-the-users-selections) throughout review.

Watch full playback right after generation and share the raw clip or lightweight preview with the user (summarizing strengths, issues, and recommended next step: accept, expand canvas & regenerate, or trim locally) **before** investing heavy frame-by-frame cleanup, keying, or packaging. Never mark unapproved previews as final.

During full QA, **evaluate whole action, completeness, and clipping BEFORE micro-artifacts**:

1. **Whole action & intent:** Correct move, direction, hit count, order, anticipation, impact, and recovery; valid walk/run gait or jump launch+landing. Wrong moves, extra hits, or frozen phases fail immediately — do not polish pixels on a failed action.
2. **Reach & clipping:** Check hands, feet, head, weapon, and core VFX at peak extension for edge clipping and check for excessive dead margin. Minor sparks or thrown projectiles exiting the frame may be acceptable; clipped limbs or primary strikes require a canvas/regeneration plan, not edge cleanup.
3. **Character & scene stability:** Check face, proportions, outfit, props, palette, background stability, foot line, and scale drift. Spurious accessories, background color shifts, or shrinking characters must be flagged.
4. **Local polish:** Only after items 1–3 pass, check pixel shimmer, stray bright frames, minor line wobble, VFX ghosts, and audio sync at real game scale.

When insufficient canvas causes unacceptable clipping, expand the **input** canvas along the clipped direction (keeping scale and matching first/last sizes) and regenerate once within limits/budget after user sign-off — never pad a clipped output to hide missing limbs. Re-watch full playback after any trim, slice, or cutout.

### Chain-Playback QA Anchored on Idle

Because players enter moves from idle, preview every single action alongside an anchor-matched chain at real game speed: `Idle → Attack/Hit → Idle`, `Idle → Knockdown`, or `Phase-1 Idle → Transform → Phase-2 Idle` (using airborne idle for aerial moves and preserving intentional displacement).

Reuse matching idle frames at transitions to strip redundant pauses, checking foot position, stance, direction, and pacing. Fix bad loop seams, stray glitch frames, weak impact, or sluggish falls via [Speed and Trim](speed-and-trim.md) and re-check both solo and chained playback.

## 7. Loop Cleanup

Applies to walk, run, idle, and other cyclic actions. Having a WebP loop flag or `--animation-mode loop` never guarantees a seamless loop; never trim essential windup/recovery off one-shot moves just to force a loop.

1. **Diagnose the seam:** Watch full playback across the wrap point and inspect gait phases for startup lead-in frames, dead stalls, duplicated beats, or phase mismatch (runs and walks both frequently have startup transition frames).
2. **Select a complete cycle:** Cut on matching pose, motion direction, velocity, and body placement across one or more full cycles — never cut solely by visual thumbnail similarity or force arbitrary 8/16/24-frame counts over clean gait continuity.
3. **Preserve pixels & timing:** Keep the original download, save the trimmed copy with frame indices, and keep native frame durations, canvas, alpha, and pixel size without auto-interpolating or rescaling. Apply identical frame slices to backdrop copies and matching timestamp trims to standalone WAVs.
4. **Verify multi-cycle playback:** Watch several cycles for pops, stutters, flashes, or uneven footfalls. Only drop 1–2 anomalous bright startup frames if they carry no essential motion; trimming cannot rescue broken gaits or morphing.

## 8. Cutout, Review, and Delivery

Handle backgrounds only after motion and canvas pass QA. White-background promo clips need no cutout. For transparent assets, key green screen locally from the declared final clip while preserving canvas, anchor, frame timings, and edges (check for green spill, bitten silhouettes, and intentional soft alpha on fire/glow — never binarize meaningful translucency), or hand off to Meowa's free web Cutout Workshop. Delivering a green-screen clip is valid when requested, but never label it transparent.

If the generated backdrop shifts color across frames and resists clean keying, regenerate early within approved budget instead of over-keying and damaging the sprite. You may save a best-effort cutout candidate clearly noting spill/loss for user decision, never as an approved final without sign-off. Never assume frame 0's backdrop color holds for every frame.

Keep original downloads and save cleaned/sliced results separately. Re-open finals to verify dimensions, frame count, duration, alpha, edges, and completeness (nearest-neighbor integer zoom for Pixel; smooth edges for HD — never force hard binary edges onto HD soft alpha). Verify standalone WAV sync and duration (never claim WebP embeds audio).

**Run cross-action anchor alignment before delivering a multi-action set:** Different padding shifts the character relative to canvas center, causing teleporting between moves. Follow [Cross-Action Anchor Alignment](animation-alignment.md) to review transitions and apply one fixed integer translation + padding per clip where needed (preserving real jumps/knockbacks; skip if already aligned).

Verify downloads against `final_outputs.json` before handoff. Keep template selections in `action-review.json` separately. Never deliver extracted temp frames, masks, debug files or upstream references. Label unresolved limitations clearly. See [Running and Outputs](../../references/running-and-outputs.md), [Frame Animation Reference](../../references/frame-animation.md) and [Animation Export](animation-export.md).
