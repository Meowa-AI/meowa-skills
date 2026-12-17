# Cross-Action Anchor Alignment and Padding Correction

Even when each action clip plays smoothly on its own, switching between actions can teleport the character if directional padding shifted the character relative to canvas center. **After generating, trimming, and keying a character's full action set, test live transitions at one fixed world position and unify anchors via added padding when offsets occur.** If transitions are already aligned, log pass and skip re-processing.

Applies to Pixel and HD. Validate motion and clipping per [Review Order](animation-production.md#6-review-order-motion-and-canvas-before-details) first — alignment never fixes broken motions or clipped limbs.

## 1. Review First: Define What Stays Fixed

- Pick an approved idle/standing pose as reference to lock the **body root anchor** and **ground line** (midway between planted feet for side-view; engine ground/root contact point for top-down). Center the root anchor horizontally and align the standing ground line vertically — do not vertically center the sprite's bounding box.
- The anchor is **not** the image center, pixel centroid, or bounding-box center (tails, hair, weapons, punches, and VFX skew those metrics, and airborne frames never anchor on their lowest pixel).
- Separate **whole-clip padding offset** from **intentional motion displacement** (jumps, sprint lean, hit recoil, knockdowns, knockback). Unify the placement origin, never freeze face/centroid/foot coordinates per frame.
- Play real transitions (`Idle → Walk/Run → Idle`, `Idle → Attack/Hit → Idle`, `Knockdown → Get-up`) at identical native scale and fixed position with overlaid reference silhouette, centerline, and ground line. Matching canvas sizes do not guarantee alignment.

## 2. Choose Alignment Evidence by Source Reliability

| Evidence Available | Method | What to Verify |
|---|---|---|
| Logged master anchor, directional padding, and crop offsets | Compute exact anchor coordinates first, then verify generated output kept them | Confirm post-processing, drift, or trims did not invalidate logged offsets |
| Identical or near-identical starting poses | Integer-shift matching using transparent silhouette mask + color/outline similarity | Inspect silhouette overlap, diff, and overlay visually — never auto-pass on score alone |
| Different first frames sharing a guard, recovery, or raw input frame | Match comparable poses and inherit anchor from source provenance across multiple nearby frames | Trimmed run loops lose frame 0 — never assume exported frame 0 equals input frame 0 |
| Clips sliced from one raw generation (knockdown/get-up, combo slices) | Inherit the exact same anchor and shift across all slices; inspect shared endpoints | Never re-center prone and standing poses independently by centroid |
| No comparable poses or provenance | Run a script for rough candidate via body mass/ground contact, then manually refine by overlay and transition playback | Extended limbs, jumps, prone poses, asymmetric gear, and VFX easily mislead — flag low confidence for review instead of auto-applying |

Always match on clean transparent cutouts so stray noise/backdrops/VFX do not skew offsets (keep masking strictly non-destructive). Pure translation cannot fix scale drift or body morphing — flag those separately. Calibrate similarity thresholds per character.

## 3. Apply One Fixed Integer Shift Per Clip and Unify Canvas via Padding

**Apply one constant integer translation to every frame of a clip — never re-center frame-by-frame by centroid or bounding box** (which erases jumps and causes foot sliding and jitter).

Given original canvases `Wi × Hi` and verified anchors `(ai, bi)` measured in pixels from top-left, compute a non-destructive unified padded canvas:

1. Horizontal half-width `C = ceil(max_i(ai, Wi - ai))`, unified width `2C`, shared anchor X `C`.
2. Ground height `G = ceil(max_i(bi))`, unified height `G + ceil(max_i(Hi - bi))` (add optional uniform safety margin if desired).
3. Paste clip `i` at non-negative integer offset `(C - ai, G - bi)` so every canvas fits losslessly under one shared canvas size and anchor.

Derive unified canvases **after** generation — keep action-fitted canvases during generation for maximum detail. Never scale, blur, or alter pixel colors/alpha (Pixel or HD). Apply identical shifts to backdrop-retained copies; pure padding leaves standalone WAV sync untouched.

If your engine natively supports per-clip pivot metadata, you may deliver separate canvases plus verified pivot data after testing in-engine; for direct drop-in file switching, deliver padded unified canvases. Skip already-aligned sets and ensure repeated runs with reliable metadata remain idempotent.

## 4. Delivery Verification

- **Transitions:** Compare before/after at native scale and fixed placement across ready stances, ground lines, and action handoffs — zero padding pops while preserving intentional motion.
- **Completeness:** Check every frame to confirm no limb, weapon, or VFX clips after shifting, and shared endpoints (knockdown → get-up) stay locked.
- **Lossless integrity:** Re-open exports to verify unchanged visible pixels, alpha, frame count, per-frame durations, order, and loop flags. Preserve originals alongside aligned outputs.
- **Auditability:** Record baseline action, anchor definition, source dimensions, candidate vs. final offsets, evidence/manual adjustments, unified canvas size, and pass/pending status. Never mark unreviewed candidates as final.

Structure helper scripts as **Analyze candidates → Visual review → Export confirmed shifts**, outputting reports, overlays, and transition previews before modifying deliverables.
