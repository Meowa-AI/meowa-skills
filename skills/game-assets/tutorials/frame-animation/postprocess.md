# Frame Animation Post-Processing Overview

After an animation passes [Review Order](animation-production.md#6-review-order-motion-and-canvas-before-details), gameplay polish often requires secondary processing: tightening pacing, dropping bad frames, or preparing handoff points for runtime combos. Pre-generation poses, canvas sizing, and prompts still belong in [Animation Production](animation-production.md).

## When to Enter Post-Processing

- Motion is correct, but feels sluggish, floaty, or hard to chain in-game → read [Speed and Trim](speed-and-trim.md).
- Motion combines with code-driven projectiles, a partner character, or multi-stage runtime assembly → read [Combo Assembly](combo-assembly.md). *(Prepare throw endpoints **before** generating rather than trying to salvage them afterward.)*

Wrong moves, clipped limbs, or character morphing are generation failures, not post-processing tasks — fix and regenerate in [Animation Production](animation-production.md).

## Core Rules

1. **Preserve originals; save edits separately.** Log retained frame indices, speedups, or reversals so every edit stays reproducible and reversible.
2. **Maintain two deliverables.** Keep a faithful archival clip at original frames/timing alongside the gameplay-tuned clip (trimmed, sped up, or reassembled) without overwriting the original.
3. **Re-watch at real game speed.** Inspect pacing, handoff frames, and anchor stability after edits; keep one canvas and anchor per clip and run [Cross-Action Anchor Alignment](animation-alignment.md) across action sets.
4. **Sync audio trims identically.** Whenever frames are trimmed, sped up, or reversed, apply the matching timestamp edit to paired WAV audio.
