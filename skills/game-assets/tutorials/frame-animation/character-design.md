# Character Design: Shared Pixel and HD Guide

Use this guide to establish character, monster, and boss visuals from concepts or references for static assets, HD animation, and pixel animation. Lock the design first, then choose the generation route matching your target size and rendering style. If an approved master already exists, skip ideation and move directly to reference setup and review.

## 1. Derive Visible Appearance from Lore and Gameplay

When designing from scratch, connect **setting, abilities, and core motifs** into visible anatomy, silhouette, materials, and gear instead of pasting motifs on as surface decor. For example, "an alchemical furnace possessed by an abyssal entity that consumes prey with fire" naturally yields a maw-like furnace mouth, tentacle legs for grabbing, and furnace vents glowing from within. Skip unnecessary worldbuilding when a design is already settled.

Write prompts in **concrete visual terms** rather than expecting the model to unpack proper nouns or literary metaphors. Keep brief lore context if helpful, but state shapes, materials, placement, and spatial relations explicitly — e.g., expand "Bone-Revealing Mirror" into *"a mirror frame forged from pale bone with a pitch-black glass surface, completely empty with no reflection, face, or skull inside."* Translate gameplay abilities into visible anatomy and telegraph cues.

For culturally grounded creatures, research historical or mythic references first (for example, building a fantasy creature from a beaked head, serpentine tail, and stream habitat, then giving it ground-pecking tells and headbutt lunges) and carry the strike-limb anatomy directly into the visual description.

## 2. Clarify Reference Roles and Creative Latitude

- **Multi-reference synthesis:** Assign each reference explicitly (e.g., *"face and outfit from image 1; cauldron and tail from image 2"*) and state what to exclude so photo backgrounds, frames, or turnaround layouts do not leak in. Do not pre-stitch multiple references; uploading more images does not guarantee higher fidelity.
- **Faithful reproduction or editing:** Use the approved master as an identity reference and describe only the delta. Minor tweaks work with *"preserve appearance; change pose to..."*; major pose shifts, complex occlusions, or gear repositioning belong in `tools edit`, followed by structure and identity review.
- **Style conversion:** Separate character anatomy from target rendering style instead of inviting a redesign. For HD-to-pixel sizing, simplification, and outline rules, see [Pixel Pipeline](pixel.md#2-convert-hd-to-pixel-or-generate-directly).

Generative models excel at exploration rather than 100% verbatim replication. Distinguish your goal upfront: lock tightly to references when an approved design exists, or prompt openly (or pass a concept strictly as a style guide) when designing monsters or props with creative latitude.

Exploratory concept prompts can be richer (~100–200 words covering subject, silhouette, proportions, materials, palette, usage, and allowed freedom) without padding buzzwords. Reserve long prompts for open ideation — keep conversion and animation prompts tight. Lock one approved candidate before producing downstream assets, and never drift into freeform redesign when strict fidelity was requested.

## 3. Choose Rendering Style and Aspect Ratio

Evaluate character form, rendering language, and generation route separately. Define style through color, linework, shading, and texture (e.g., ink brushwork and dry-brush strokes, engraving crosshatching, or dark-base cyberpunk accents — never treat desaturation, metallic tinting, or neon outlines as a finished style). Full-color references can anchor the original rendering style too tightly; compare text-only or style-reference redraws if adaptation stalls, and inspect outputs for leaked text or unwanted borders.

**Match pixel model to size and style:** For modern, richly shaded pixel sprites, start `pixel exact-size` with `image-2.5` at `128×128`; `nano-banana` produces crisper outlines and flat color blocks; above `96×96` area, try `nano-banana-3` first (free native `--remove-bg standard`). If the user has not chosen a style, explain the difference and compare single test samples under identical prompt/size before batching. `image-2.5` is less stable at `≤64px` — use `nano-banana` or fixed/Pixel V2 templates (`--model nano-banana-3`). See [Pixel and HD Assets](../../references/pixel-and-hd-assets.md).

**Match canvas ratio to silhouette:** Tall statues, vertical back-racks, or horned figures suit `3:4` (or `9:16` if very slender); crawlers, long horizontal tails, or wide stances suit landscape ratios. Set exact width/height on freeform routes instead of cramming into a square or stretching afterward. Fixed templates still obey their own contracts. Inspect actual subject bounds, margin, and intact limbs — disabling `--fill-canvas` or prompting "do not crop" never replaces inspection.

For HD characters, design with `meowa.py image generate`, refine with `meowa.py tools edit --style-mode hd`, or pick an HD preset (`hd templates`). Check `--help` and [Pixel and HD Assets](../../references/pixel-and-hd-assets.md) / [Image Tools](../../references/image-tools.md). Approved HD masters go straight into [Animation Production](animation-production.md) without pixelation.

When preparing a character for **green-screen animation**, **remove the background and verify clean transparent edges BEFORE filling green screen** — pasting an opaque-background image onto green leaves halos and non-green edge noise that carry into animation frames. Prefer native transparency at generation time (`--remove-bg standard` is free on `image-2.5`, `image-2.6`, and `nano-banana-3`), then verify actual alpha and outlines. Skip re-matting if already clean; otherwise follow [Prepare a Clean Transparent Sprite](animation-production.md#prepare-a-clean-transparent-sprite-before-adding-green-screen).

## 4. Approve and Lock the Design

Review silhouette, proportions, face, and signature gear first, then palette, materials, rendering style, and fine detail. Confirm key story elements read clearly at **actual game size** (e.g., a book-shaped forelimb must read as cover, spine, and thick pages — not a notched slab). Check full-body framing, cropping, margins, and alpha edges.

Score identity retention, gear placement, pose change, framing completeness, and subjective taste separately. Reject leaked reference text, backgrounds, or extra subjects. Fix design flaws before scaling to a full asset set or animating.

Keep numbered originals and log reference, prompt, model, template, and flags for comparisons. Change one variable at a time when troubleshooting; multiple outputs from one run do not prove general superiority. Once approved, freeze the master and workflow, making only targeted edits downstream.

**Phase-2 forms build directly on the approved Phase-1 master:** Decide where the transformation erupts and how much canvas space it needs, then pass Phase 1 into `tools edit` (e.g., growing wings directly out of an existing scar on a tiger's back). Explicitly lock facing direction, scale, core stance, and markings. Inspect changes, framing, size, and alpha side-by-side, and align root/foot anchors if the forms swap live in-engine.

Next: pixel assets proceed to [Convert HD to Pixel or Generate Directly](pixel.md#2-convert-hd-to-pixel-or-generate-directly); HD assets proceed straight to [Animation Production](animation-production.md). Auth, quoting, downloads, and recovery follow [Running and Outputs](../../references/running-and-outputs.md).
