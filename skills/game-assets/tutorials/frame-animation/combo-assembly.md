# Combo Assembly: Preparing Clips for Real-Time Runtime Composition

Combo sequences are not monolithic canned videos — they are **assembled live by game code**: a throw hands off to a code projectile on the release frame; a partner attacks in sync with the hero; combos cancel cleanly from hit to hit. Post-processing prepares each segment so runtime assembly is rock-solid. General rules: [Post-Processing Overview](postprocess.md).

## 1. Define the Runtime Assembly First

Specify before generating or trimming:

- Which animation segments participate and in what order.
- The exact handoff frame (release, impact, touchdown, or recovery).
- Who takes over at handoff (code projectile, next move clip, or partner entity).

These choices dictate first/last frames, cut points, and required metadata.

## 2. Throws: Hand Off at the Last Frame to a Code Projectile

Thrown items and tossed allies are normally driven by game physics for trajectory and collision. Generating from a first frame alone lets the projectile blur, clip off-canvas, or break continuity with the runtime sprite. Lock both endpoints **before generating**:

1. **First frame:** Thrower holding the object (or lifting the ally) in windup.
2. **Last frame:** Thrower's follow-through pose plus the **exact source projectile sprite** composited cleanly in mid-air inside the canvas; record the projectile's center coordinates.
3. **Prompt:** State only *"throw in <direction> so the projectile reaches the final-frame position while the thrower stays fully in frame; no large VFX, no backward windup swing."*
4. **Handoff:** On the handoff frame, game code spawns the exact same projectile sprite at the logged coordinates to continue flight; thrower recovery can stitch onto existing follow-through frames.

Post-processing notes:

- Build first and last frames on the same source canvas and stance. Because generation may shift edges by a few pixels, align the generated final frame against the input final frame to measure offset, then shift stitched frames and handoff coordinates identically.
- Endpoint constraints often make the projectile arrive early and hover — cut at the **first frame** where the projectile reaches the handoff coordinate so flight never stalls.
- When throwing an **active character/ally**, hide the world entity just before release so it appears in the thrower's hands without duplicating on screen, then return it to the world via code on impact.
- Step frame-by-frame across the handoff boundary to confirm seamless projectile shape and position.

## 3. Multi-Character Combos: Generate Separately, Sync Playback

For dual attacks, summons, or stand partners, generate each character's motion **separately** and synchronize in-engine — never crowd two characters into one generation frame.

- **Log keyframes:** Record launch, landing, and impact frame indices for each clip.
- **Sync by keyframe segments:** Drive the partner's frame index from the lead character's progress, interpolating between matched keyframes so impacts land on the exact same tick even when total clip lengths differ.
- **Positioning:** Keep the partner close to the lead (slight overlap is fine); dash smoothly with afterimages into attack range on strike and dash back on recovery — never teleport or overshoot endlessly.
- **Interrupts:** If the lead character is interrupted, immediately return the partner to idle.

## 4. Stitching Complex Moves & Combo Cancels

- **Segmented stitching:** Split multi-phase moves (jump → slash → land) across shared keyframe endpoints ([Generate Complex Motions in Segments](animation-production.md#generate-complex-motions-in-segments-and-stitch)) and inspect seams for pops, stalls, or velocity snaps.
- **Combo cancels:** Ensure every combo stage ends in a clear recovery/guard pose as a cancel cut point; trim redundant windup/reset frames per [Speed and Trim](speed-and-trim.md).
- Unify anchors across all segments via [Cross-Action Anchor Alignment](animation-alignment.md).

## 5. Promo Export: Composite Before Exporting

Runtime combos only read properly when seen together. For showcase/social clips, composite segments in gameplay order on one unified canvas (3-hit combos, teleport out/in, knockdown/get-up) per [Promo and Social Media Assets](animation-export.md#3-promo-and-social-media-assets), while still delivering separate single-segment files for game integration.
