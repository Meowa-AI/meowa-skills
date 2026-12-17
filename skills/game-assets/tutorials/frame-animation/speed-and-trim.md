# Speed and Trim: Tightening Animation Pacing for Gameplay

Generated clips often run slow for active gameplay, with long windups and lingering recoveries lasting 2–3 seconds. Compress timing **without breaking motion readability**. Follow the general rules in [Post-Processing Overview](postprocess.md).

## 1. Break Every Move Into Three Phases

Split each action into **anticipation (windup), active impact, and recovery**:

- **Active impact** (strike extension, slam, launch) is the heart of the move — keep native frames intact.
- **Anticipation** (arm raise, crouch) and **recovery** (return to neutral) are the primary compression targets.

Identify the exact impact/contact frame for hitbox logic and record it in metadata.

## 2. Common Pacing Edits

| Issue | Fix |
|---|---|
| Jump anticipation drags | Drop alternating crouch frames or keep only key squat beats |
| Combos feel sluggish because every hit winds up and resets fully | Trim redundant lead-in/reset frames, keeping quick entry frames and a clean ready stance so the next attack chains directly |
| Frozen frames at clip start or end | Trim dead static padding frames while retaining the true start/end pose |
| Whole clip feels slow | Increase playback speed multiplier per action in-engine |
| Long lingering recovery | Thin recovery frames by stepping, keeping the final neutral pose so returning to idle never pops |

Generate one-shot combos with `--animation-mode non_loop` so the model skips unnecessary loop-return frames.

Keep original pixels, canvas, and anchor when thinning frames — never interpolate or rescale. Always replay at real game speed to confirm crisp impact with no sudden hitches.

### Common Review Fixes

| Symptom | Remedy |
|---|---|
| Loop hitch or pop at wrap | Drop duplicated wrap frames and select the cleanest complete cycle from the raw clip; verify pose, direction, and velocity across several cycles. |
| Isolated jitter frame | Step frame-by-frame to locate sudden outline/foot/canvas jumps; delete isolated glitch frames while keeping intentional impact shake and key beats. |
| Pixel shimmer / edge crawl | At high frame rates, tiny sub-pixel shifts bounce across integer pixels and make outlines boil. Extract one clean cycle, drop redundant micro-shift/flicker frames while merging their durations into neighbors, then re-check outlines and loop seam at native zoom. |
| Weak hit weight | Hold anticipation slightly longer, compress startup into impact, optionally thin active in-betweens while preserving a sharp contact pose and follow-through; tune weight via pose/arc as feedback dictates. |
| Low jump or floaty fall | For previews, offset frames vertically to adjust lift/drop and shorten fall frame durations (checking margins and idle anchor). In-engine trajectory belongs to physics code — see [Displacement and Airborne Actions](game-integration.md#6-displacement-and-airborne-actions). |
| Weightless landing | Add a brief touchdown squash/rebound beat or short damped render-layer shake on first contact (heavy characters rebound minimally and settle fast). |

Keep originals, save edited clips separately with changed frame ranges/timings, and update hitbox, landing, and paired WAV timestamps together.

## 3. Reverse and Slice for Reuse

Reuse validated clips to build companion states without extra generation:

- Reverse vanish into appear (e.g., teleport out/in).
- Reverse shield-enter into shield-exit.
- Slice the first half of a knockdown as fall-down and reverse it for get-up.

Inspect reversed motion for unnatural physics (hair/cape/tail trail direction or backward footsteps); reverse only the portion that reads naturally.

## 4. Drop Isolated Bad Frames

Drop non-critical problem frames during post-processing:

- **Stray full-screen VFX flashes:** Skip occasional single-frame speedlines, starbursts, or dust rings.
- **Late background drift:** Expressive taunts/emotes may shift backdrop colors or add radial lines late in the clip — cut before the drift and mirror-reverse back to frame 0 for a clean ping-pong loop.

Re-watch pacing and transitions afterward. If corruption hits the core action, regenerate rather than patching over it.
