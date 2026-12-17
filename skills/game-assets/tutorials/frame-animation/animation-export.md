# Animation Export: Game Assets vs. Promo Assets

Export only from approved finals; always keep originals and write exports separately. For pre-generation background planning, see [Confirm Background Purpose](animation-production.md#confirm-background-purpose-before-generating).

## 1. Confirm Export Purpose First

When asked to export to a directory without stated purpose, ask whether it is for **game integration** or **promo/social showcase**; proceed directly if already specified. Confirm format, scale, backdrop, and whether to mux audio.

## 2. Game Assets

Follow project specs for native dimensions, transparency, format, frame sequence / sprite sheet, loop flag, anchor metadata, and separate WAV audio — never auto-upscale or force a white background. For multi-action character sets, run [Cross-Action Anchor Alignment](animation-alignment.md). Duration tiers are approximate; only resample timelines when the project explicitly requires exact durations.

## 3. Promo and Social Media Assets

- **Background:** Prefer solid white when transparency is unneeded. Composite approved transparent clips onto white frame-by-frame (do not merely fill transparent pixels on an already opaque backdrop).
- **Pixel upscaling:** Apply uniform **nearest-neighbor integer scaling** (e.g., `2×` or `4×`) across all static sprites and animation frames at export time, preserving per-frame durations, order, and loop flags — never upscale generation inputs for promo size.
- **Combo showcases:** Runtime-assembled sequences (3-hit combos, teleport out/in, knockdown/get-up) read best when composited into one showcase clip aligned by shared anchor, keeping native frame durations, optional pose holds, and a short ending pause before looping, then trimming excess dead margin ([Combo Assembly](combo-assembly.md)). Always keep single-segment files for game use.
- **Image formats:** Deliver PNG and lossless WebP — verify actual lossless encoding and decoded pixels rather than trusting the `.webp` extension.
- **Video with audio:** Mux final animations with paired WAV audio into MP4 (typically H.264 + AAC) while retaining lossless image masters (never treat H.264 MP4 as a lossless master).

When muxing MP4, accumulate exact per-frame display timestamps from the final animation, align audio start, and preserve the final frame's hold duration (using trimmed audio if the animation was trimmed/sped up). Never force a flat FPS that drops frames or shifts timing; play back the full MP4 to verify size, duration, audio track, and sync.

## 4. Folder Organization and Final Check

Group outputs cleanly only into folders needed for the handoff (e.g. `stills/`, `animations/`, `videos/`, `audio/`), named by character/monster and action. Include any requested design notes with actual dimensions, background type, and durations.

Keep raw backups outside the handoff folder and include only approved finals (no temp frames, debug masks, or rejected drafts). Re-open every exported file to confirm background, edges, frame timing, loop seam, and audio sync.
