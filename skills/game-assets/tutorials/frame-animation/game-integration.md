# Game-Engine Integration for Frame Animations

This guide covers integrating approved frame animations into a playable game or interactive demo. Each section stands on its own and focuses on method rather than hardcoded numbers — tune exact values to genre and game feel.

For animation generation and review, see [Animation Production](animation-production.md); for pacing trims and runtime combos, see [Post-Processing Overview](postprocess.md).

## 1. Lock Integration Contracts First

- **Perspective & facing:** Side-view, top-down, or isometric; default facing direction and whether opposite facing mirrors.
- **Origin & ground line:** Whether entity world position points to foot anchor or body center, and where the ground line sits.
- **Rendering:** Pixel art vs. HD, integer zoom factor, and stage backdrop color.
- **Action roster:** Purpose, trigger, and playback mode (one-shot, loop, or hold last frame) for every clip.

When motion feel is still undecided, prototype with a [mannequin in your level](mannequin-motion.md) first (keeping input, physics, and camera fixed while swapping visuals across run-through landings and neutral stops), then verify final sprites against the same test inputs.

## 2. Deliver Metadata Alongside Frames

Pair every animation clip with engine metadata:

- **Anchor:** Foot or body-root pixel coordinate on the canvas for placement and alignment.
- **Keyframes:** Impact/hit, jump launch, touchdown, and projectile release frames.
- **Attack reach:** Distance from anchor to peak strike extension for hitbox sizing.
- **Event triggers:** Exact frames for summons, buffs, or skill activation.
- **Playback flags:** Speed multiplier, one-shot/loop, and hold-last-frame behavior.

Auto-extract obvious markers (e.g., max horizontal reach for straight strikes), and manually specify and verify vertical, rear, or special hits.

## 3. Placement and Cross-Action Alignment

- Always position sprites by **anchor**, never canvas center or bounding-box edge.
- Eliminate transition pops before handoff via [Cross-Action Anchor Alignment](animation-alignment.md).
- **Root motion:** Apply displacement once per axis. When an attack steps forward via art, transfer displacement into world position and subtract it from draw offset so returning to idle never snaps backward. When engine physics drives running or jumping, strip macro travel from frames while keeping relative body bob.
- **Mirroring:** Flip left/right strictly around the **anchor X**, never canvas center.

## 4. Playback Pacing

- Judge feel only at live game playback speed, never raw generation speed.
- Tighten sluggish clips via [Speed and Trim](speed-and-trim.md) (raise speed multiplier, trim anticipation/recovery, preserve clear active impact).
- Bind hitboxes, VFX, and SFX strictly to **event keyframes**, never clip start time.

## 5. Action State Machine and Transitions

- **Lock & unlock:** Ignore movement inputs during active moves until recovery completes.
- **Input buffering:** Queue inputs pressed briefly before unlock and fire them immediately on unlock so controls feel crisp.
- **Cancel windows:** Allow follow-up cancels (combos, launchers, supers) during designated post-hit frames.
- **Hold last frame:** Knockdown, guard, and barrier states hold their final pose awaiting the next command.
- **Hold-to-maintain:** Block/charge states persist while input is held and exit on release.

These rules constrain art: hold states need a clean static end frame, and cancellable combos need a crisp recovery pose as the cancel beat.

## 6. Displacement and Airborne Actions

- **Code drives jump height:** Art conveys takeoff, apex, and landing silhouettes while physics owns actual height and air control for responsive tuning.
- **Air attacks:** Start from current altitude and land cleanly on the impact frame along a code-driven arc.
- **Physics-driven knockback/launch:** Avoid instant teleporting on hit — apply a brief hitstop freeze, launch acceleration, gravity arc through apex into fall, and ground/wall bounce with settle pause.
- Enforce body collision and stage boundaries so entities never pass through opponents or leave bounds.

## 7. Hit Detection

- **Attack range** = `attack reach + target half-width + small tolerance`. Debug those three terms before inflating hitboxes.
- **Direction matches active limb:** Punches hit forward; rear hip/tail attacks project hitboxes behind the attacker.
- **Air targets:** Test against the opponent's actual altitude; give anti-air moves dedicated upward boxes.
- **Knockback vector:** Always push from attacker toward defender, regardless of attacker facing.
- **Projectiles:** Collide against defender body bounds; steer homing projectiles smoothly across flight frames.

## 8. Game Feel (Impact & Juice)

Layer feedback scaled to attack weight:

- **Hitstop:** Freeze attacker and defender briefly on contact to convey weight; align hit SFX to freeze onset.
- **Hit feedback:** Flash defender tint briefly in code alongside hitstun, recoil, or knockback.
- **Screen shake:** Reserve for heavy hits, slams, and supers; omit or minimize on light hits.
- **Hit sparks:** Spawn at contact point at restrained size (never obscure silhouettes) with high contrast against the backdrop.
- **Launch physics:** Use real acceleration and gravity curves, never linear constant-speed knockback (see Section 6).
- **SFX:** Differentiate whiff, hit, block, and heavy impact sounds locked to keyframes.
- **Landing weight:** Spawn contact dust/debris + thud SFX on touchdown; optionally add brief damped render-offset shake on heavy landings while keeping the collider pinned to ground.
- **Afterimages:** Highlight fast combos, dashes, and high-speed strikes.

## 9. VFX Ownership Split

- **Tight body-bound accents** (sparks on fists, glowing blades) can stay baked inside character animations.
- **Large spatial VFX** (shockwaves, pillars, ground waves) work best as standalone static/first-last VFX sprites controlled in code for spawn location, scale, travel, and fade.
- Verify clean cutout on every VFX sprite before animating or integrating.
- Draw secondary particles, speedlines, and debris procedurally in code.

## 10. Multi-Character Coordination

For partners, stands, summons, and tag combos:

- Drive partner frame indices from the lead character's keyframe timeline ([Multi-Character Combos](combo-assembly.md#3-multi-character-combos-generate-separately-sync-playback)).
- Keep the partner near the lead, dashing into strike range and back on recovery.
- Reset the partner immediately to idle whenever the lead is interrupted or changes state.
- Clamp summon spawn points inside stage bounds (flipping to the open side when near a wall).

## 11. Pixel-Art Rendering

- Use nearest-neighbor sampling and integer viewport scaling so pixels never blur or distort.
- Match canvas backing store to device pixel ratio for crisp edges.
- Render code-drawn VFX and pixel fonts at the exact same texel density as characters.

## 12. Live Integration QA

- **Transitions:** Cycle every action at a fixed spot checking for pops or flicker.
- **Hitboxes:** Step frame-by-frame at contact to confirm visual strike matches hit detection.
- **Feel:** Playtest live combos, cancels, and input buffering at target speed.
- **Multi-character:** Confirm synced impact beats and synchronized interrupt resets.
- **Boundaries:** Test attacks, summons, and VFX at screen edges for clipping or out-of-bounds spawns.

For reproducible showcase captures, seed RNG, step simulation deterministically frame-by-frame, export image frames, and mix SFX offline by exact trigger timestamps.
