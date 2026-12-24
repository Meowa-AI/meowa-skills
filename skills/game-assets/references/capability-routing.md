# Capability Routing & Disambiguation (Cloud AIGC)

Read this guide before picking a cloud AIGC command when pipelines overlap (and read [model-guide.md](model-guide.md) when choosing a `--model` for cloud image generation or editing). Pure free offline tasks (`vfx/`, `sfx/`, `scripts/`) skip this file and jump straight to [local-tools.md](local-tools.md), [../vfx/README.md](../vfx/README.md), or [../sfx/README.md](../sfx/README.md).

Resolve overlaps below, then follow the `→ Manual` link at the end of each matrix (or [SKILL.md](../SKILL.md#capabilities-and-module-index) for single-module tasks like audio, Spine, or Game Designer).

---

## 1. Disambiguation Matrices (Resolve Overlaps First)

### A. Choosing a Pixel Still Art Route

> **Pixel-art game projects:** read [../tutorials/pixel-game-guide.md](../tutorials/pixel-game-guide.md) first for end-to-end pixel mode, sizing hierarchy, palette unification, engine nearest-neighbor settings, demo-first pacing, `<project-root>/pixel-spec/`, Pixel V2 perspective previews, and external pseudo-pixel conversion (`pixel pixelate`).

| Need | Recommended Command | Tradeoff / Rule |
|---|---|---|
| Consistent sprite batch with fixed size & style (icons, items, 32–128px chars/monsters, large scenes, 2K pixel RPG maps) | `pixel templates --pixel-mode all\|v1\|v2` → `pixel template-generate` | Most consistent dimensions & batch count; `--pixel-mode v2` enables adaptive V2 grids (`1K`/`2K`) on `v2`-capable presets (32px+ built-ins; >32px custom). Six dual-perspective 2K pixel map templates (`map_fantasy`, `map_oriental`, `map_modern_cyber`, `map_wasteland_city`, `map_dark_dungeon`, `map_tropical_island`) accept `--direction topdown\|isometric` (20 credits). Output is already pixel-aligned. |
| Single pixel object at exact custom `W×H` (or redraw one HD/3D reference into exact pixel size) | `pixel exact-size` | Best for custom non-template dimensions (one object, never packs); style stays closer to source. Avoid `nano-banana-3` below `96px`; prefer `nano-banana-3` for `>96×96` (free native transparency). Output is already pixel-aligned. |
| Freeform pixel canvas or themed top-down / isometric pack | `pixel general` or `pixel asset-pack` | High compositional freedom, less rigid per-sprite dimensions. Output is already pixel-aligned. |
| Freeform concept/illustration first, then clean pixel grid | `image generate` → `pixel pixelate` | Highest fidelity to a single concept, but grid size is auto-detected (not user-specified). Never re-run `pixel pixelate` on outputs from `pixel template-generate`, `pixel exact-size`, `pixel general`, or `pixel asset-pack`. |
| Style- & scale-consistent map beautification and matching scene assets (buildings, trees, foliage, props) | Real 1× scene screenshot → `tools edit --style-mode pixel --remove-bg none --strict` → `tools layer-split --style-mode pixel` + `scripts/split-components.py` | **Read [../tutorials/maps/map-beautification-and-asset-consistency.md](../tutorials/maps/map-beautification-and-asset-consistency.md) first** when you need strict art-style, proportion, perspective, and pixel-density consistency across batched scene assets. |

→ Manuals: [pixel-and-hd-assets.md](pixel-and-hd-assets.md) · [model-guide.md](model-guide.md) · [../tutorials/hd-to-pixel.md](../tutorials/hd-to-pixel.md) · [../tutorials/maps/map-beautification-and-asset-consistency.md](../tutorials/maps/map-beautification-and-asset-consistency.md)

### B. Choosing a Character Animation Route (Recommended Priority)

> **AI prompt polishing is strongly recommended across all three primary routes** (`anim skeleton` runs server-side AI prompt compilation automatically; use `anim omni-ref-prompt` before `anim omni-ref`; use `anim v2-prompt` or `--optimize-prompt` for `anim v2`).

| Priority / Need | Recommended Route | Practical Tradeoff |
|---|---|---|
| **1. Humanoid core actions** (walk, run, idle, jump, slash, cast — single or multi-direction) | `anim skeleton-search` / `skeleton-catalog` / `skeleton-motion` → **`anim skeleton-preview`** (show white mannequin!) → **`anim skeleton`** (optional `skeleton-download` for GLBs) | Fastest & most consistent humanoid actions, including multi-direction in one run. **Unless stated or clear from the project, confirm `--camera-preset` (`side` 0° for side-scrollers; backend defaults to `topdown` 25°!), direction count (`single`/`4dir`/`8dir`/`custom` — `1080p`+ costs much more, so start experiments with `single` or `4dir`; `8dir` requires `1080p`+), facing (`E`/`W`/`S`/`N`), resolution + live `--quote`, and white-mannequin preview before paying.** **Prefer mirror mode** (`mirror: true`, default on `4dir`/`8dir`); stability: **`single` > `4dir` > `8dir`**. |
| **2. Motion transfer from a reference video** (find a real/game motion clip online to drive your character) | `anim omni-ref-prompt` → **`anim omni-ref`** | Accepts 0–1 reference video/GIF/WebP + 0–3 images to copy exact timing and arc. Also works with 3D mannequin playtest clips ([mannequin-motion.md](../tutorials/frame-animation/mannequin-motion.md)). |
| **3. Prompt-driven / first+last frame / non-humanoid / local-region animation** | `anim v2-prompt` → **`anim v2`** | Maximum creative freedom (creatures, VFX, custom moves, pose transitions, `--local-region` sub-area animation, optional synced WAV). |
| Generate or reuse Meowa animations as a pixel template for other characters | [Animation to template](../tutorials/frame-animation/animation-to-template.md) | Record the user's picks per move and facing, split animated grids, then publish only approved versions. |
| Make or edit a reusable pixel character template from sheets, clips or loose frames | [Custom template workflow](../tutorials/frame-animation/custom-reskin-templates.md) | Inspect and label each action and facing → prepare strips → save → publish → verify in the account's template picker. |
| Apply a pixel action template to a new character or append actions | `pixel reskin-templates` (add `--custom` for [authorized templates](pixel-and-hd-assets.md#custom-character-actions)) → `pixel reskin` | Omit `--prompt` unless the user explicitly requests an appearance change. |
| Split worn equipment out of an animation for a paper-doll / dress-up system | `anim equipment-split` | One aligned strip per item across all frames. Use `tools layer-split` only for single still images. |
| Reskin an existing GIF/WebP animation while keeping frame timing | `anim frame-edit` | Preserves original timing and layout on compact animations. |
| Rigged skeletal character (runtime bones/slots/skins, not frame-by-frame) | `spine templates` → `spine generate` (or `spine part-edit`/`full-reskin`) | Produces editable/exportable Spine 2D packages (`4.2`, `3.8.99`, `3.8.75`). |
| Live2D portrait layering, soft-body physics preview & PSD/ZIP export | `tools layer-split` + SVG eyes/mouth + local split + bundled Live2D player | Self-contained tutorial, scripts, offline interactive player (with hairdryer physics, layered `.psd` for Live2D Cubism / Photoshop, and portable `.zip`), and demo in [tutorials/live2d/README.md](../tutorials/live2d/README.md). |
| Animate a large, detailed pixel still by moving parts | Local cutout animation (+ optional `tools layer-split --style-mode pixel`) | Recommended for vision-capable frontier agents; see [large-pixel-animation.md](../tutorials/frame-animation/large-pixel-animation.md). |
| Legacy: very simple minimal pixel idle or multi-keyframe interpolation | `anim v1` / `anim keyframes` | Legacy V1 route; outside trivial idles it has a higher failure rate — prefer `anim skeleton` / `anim omni-ref` / `anim v2`. |

→ Manuals: [frame-animation.md](frame-animation.md) · [spine.md](spine.md) · [../tutorials/frame-animation/README.md](../tutorials/frame-animation/README.md)

### C. Choosing Transparency, Cutout, UI & Layer Splitting

| Need | Recommended Route | Why |
|---|---|---|
| Generating a new isolated sprite/object with free native transparency | `--remove-bg standard` on `image-2.5`/`image-2.6`/`nano-banana-3` (`image generate`, `tools edit`, `tools clone`, `hd template-generate`, `ui generate`), `pixel template-generate --pixel-mode v2`, or `nano-banana-3` only on `pixel exact-size` | Free native alpha during generation (fallback to opaque charges 0 removal credits; note `pixel exact-size --model image-2.5 --remove-bg standard` charges matting credits — verify with `--quote` and always inspect alpha). |
| Removing background from an existing image, GIF/WebP, or MP4 | `tools remove-bg` | Self-developed matting (`standard` on static, `advanced` on animated/video); supports `--preserve-translucency`. |
| **Highest-fidelity UI or scene splitting** (2–6 layers per pass, "peel the onion") | **`tools layer-split`** (supports `--region` & `marks`) | Best visual quality: extract 2–6 layers per pass from the pristine original image using `marks`/`--region` (at most one sub-layer pass for character/Live2D sub-parts; avoid multi-hop serial chains); `--style-mode pixel` restores source pixel grids. |
| **Fast, simple automatic UI splitting** into `.meowa-ui.zip` | `ui smart-split --quote` → user approval → `ui smart-split` | Cheaper & one-shot editable UI hierarchy (currently defaults to `image-2.5`, slight art-fidelity shift possible; `nano-banana-3` not yet integrated). |
| Splitting already-separated non-overlapping PNG shapes | `scripts/split-components.py` (free, offline) | Deterministic local connected-component cropper (Python stdlib only); zero credits. |

→ Manuals: [image-tools.md](image-tools.md) · [ui.md](ui.md) · [local-tools.md](local-tools.md) · [../tutorials/layer-split/character-layer-split.md](../tutorials/layer-split/character-layer-split.md) · [../tutorials/layer-split/map-layer-split.md](../tutorials/layer-split/map-layer-split.md)

### D. Prefer Free Local Offline Tools & Modern Map Shortcuts

| Task | Better / Free First Choice | Escalate Only When... |
|---|---|---|
| Separate non-overlapping PNG sheet shapes | `scripts/split-components.py` (free, offline) | Objects overlap/occlude (`tools layer-split`) or need editable UI hierarchy (`ui smart-split`) |
| Recolor pixel art / local normal maps / map preview | `scripts/palette-remap.py`, `scripts/normal-map.py`, `scripts/map-preview.py` (free) | Needs full visual redraw (`tools edit`) or static AI 3D normal volume (`tools normal-map`) |
| Combat VFX, blade trails, flying swords, Godot 4 VFX | `node <skill-dir>/vfx/cli.cjs` ([../vfx/README.md](../vfx/README.md), free) | Needs bespoke raster frame animation (`anim v2`) |
| Common UI / retro / combat / pickup SFX | `node <skill-dir>/sfx/cli.mjs` (405 free WAVs, zero deps) | Needs bespoke AI SFX (`audio sfx-generate`), cloud model SFX, BGM, or TTS voiceover ([audio.md](audio.md)) |
| Building game maps for newcomers | Single base map + `maps expand` / `tools seamless-loop` / `tools layer-split` ([map-layer-split.md](../tutorials/layer-split/map-layer-split.md)), or **HD-2D Blender 3D terrain + 2D sprites** ([maps-tiles-and-textures.md](maps-tiles-and-textures.md)) | Your engine specifically requires structured autotiling tilesets (`maps flat-tileset`, `pixel-iso`, etc.) |
| Beautifying an existing map or batch-generating style- & scale-consistent scene assets (Pixel or HD) | **Read [../tutorials/maps/map-beautification-and-asset-consistency.md](../tutorials/maps/map-beautification-and-asset-consistency.md) first:** use an in-game scene screenshot as the style/scale anchor (`tools edit` → `tools layer-split` + `scripts/split-components.py`) | No in-game anchor scene exists yet (generate initial base assets or base map first) |

→ Manuals: [local-tools.md](local-tools.md) · [maps-tiles-and-textures.md](maps-tiles-and-textures.md) · [audio.md](audio.md) · [../tutorials/maps/map-beautification-and-asset-consistency.md](../tutorials/maps/map-beautification-and-asset-consistency.md)

---

## 2. Non-Negotiable Selection Rules

- **Pixel-art games stay in pixel mode end-to-end:** read [../tutorials/pixel-game-guide.md](../tutorials/pixel-game-guide.md) first; maintain `<project-root>/pixel-spec/` across sessions, keep `--style-mode pixel` (except parts the user explicitly builds in HD, such as portraits, UI, or 3D scenes in HD-2D games), and run `pixel pixelate` on external 1K/2K pseudo-pixel images before downstream Meowa pixel tools.
- **Discover existing templates first:** use `pixel templates` or `hd templates` for stills, `spine templates` for rigs, and `pixel reskin-templates` for built-in action sets. Use `pixel reskin-templates --custom` for published custom actions and `pixel reskin-drafts` to resume authoring. Let the user choose unless a template is already specified.
- **Official map references:** start `pixel-iso`, `pixel-hex`, `hd-iso`, and `hd-hex` from official `maps tile-library` references (never arbitrary images). `pixel-side-scrolling` and `hd-side-scrolling` do not accept tile presets.
- **Textures before tilesets:** check `maps texture-library` first (`16px` is `catalog_only`; `32px` and `64px` support texture and tileset generation).
- **Explicit user approval for Smart UI Split:** always `--quote` first, present maximum reservation and settlement terms, and pass `--max-credits <approved>` only after approval.
- **Never resubmit uncertain paid jobs:** always recover with `meowa.py poll <job_id>` or `meowa.py wait <job_id>`.
