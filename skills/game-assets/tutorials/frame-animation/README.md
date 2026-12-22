# Frame Animation Tutorials

> **Scope:** Post-approval multi-action animation production, post-processing, cross-action alignment, export, and game-engine integration (for single-command CLI parameters, see [../../references/frame-animation.md](../../references/frame-animation.md)). Open **only the single guide** matching your current stage — never preload the directory.

## Production Roadmap

```text
1. Lock Character Master ─→ 2. Choose Animation Route ─→ 3. Timing & Combo Post ─→ 4. Align & Export ─→ 5. Engine Integration
```

| Stage | Guide | When to Read |
|---|---|---|
| **1. Character design** | [character-design.md](character-design.md) | Lock Pixel / HD character appearance, framing, transparent master, and Phase-2 transformations from concepts or references |
| **1b. Pixel end-to-end** | [pixel.md](pixel.md) | The 4 pixel master routes, pixel sizing constraints, and end-to-end pixel animation flow |
| **2a. 3D Skeleton multi-direction (humanoid first)** | [../../references/frame-animation.md](../../references/frame-animation.md#3d-skeleton-animation-anim-skeleton) | First choice for core humanoid actions: confirm perspective/facing/resolution, preview white mannequin via `anim skeleton-preview` (`png`/`webp`), optionally download GLBs via `anim skeleton-download`, then quote & run `anim skeleton` (`single` default; stability: `single` > `4dir` > `8dir`) |
| **2b. Frame Animation V2 (highest freedom)** | [animation-production.md](animation-production.md) | First/last frame prep, directional canvas padding, AI prompt polishing (`anim v2-prompt`), resolution/HFR choices, loop cleanup, QA review, and cutout |
| **2c. Reference video / mannequin playtest + Omni-Ref** | [mannequin-motion.md](mannequin-motion.md) | Drive character motion from an online reference clip or a playtested 3D mannequin clip (`anim omni-ref-prompt` → `anim omni-ref`) |
| **2d. Large pixel still cutout animation** | [large-pixel-animation.md](large-pixel-animation.md) | Split large detailed pixel characters/vehicles into layers for local cutout motion and frame-by-frame pixel line repair (recommended for vision-capable frontier agents; prefer `anim skeleton` / `anim v2` for small sprites) |
| **2e. Custom pixel action templates** | [custom-reskin-templates.md](custom-reskin-templates.md) | Turn mixed sheets or unnamed clips into directional action strips, publish a template and apply it to new characters |
| **2f. Meowa animations to template** | [animation-to-template.md](animation-to-template.md) | Track the user's picks across revisions, split animated grids and reuse approved moves on other characters |
| **3. Timing & combo post-processing** | [postprocess.md](postprocess.md) | Correct motion that feels too slow ([speed-and-trim.md](speed-and-trim.md)) or runtime throws/multi-character combos ([combo-assembly.md](combo-assembly.md)) |
| **4a. Cross-action anchor alignment** | [animation-alignment.md](animation-alignment.md) | Unify root/foot anchors and canvas padding across a character's full action set to eliminate transition teleporting |
| **4b. Delivery export** | [animation-export.md](animation-export.md) | Separate game-ready vs. promo/social exports (WebP, sprite sheets, integer pixel zoom, synced MP4 audio) |
| **5. Game-engine integration** | [game-integration.md](game-integration.md) | Metadata, anchors and root motion, state machines and cancels, hitboxes, game feel, pixel rendering, and live QA |
