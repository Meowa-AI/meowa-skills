# Capability routing

Select one primary `meowa.py` command. Prefer a specialized capability when its style and output contract fit; otherwise use `image generate`.

| User intent | Primary command | Read next |
|---|---|---|
| Game concept, systems, economy, balance, market research, or design documents | `meowa.py game-designer run` | `game-design.md` |
| Playable TypeScript/Three.js game (developer beta) | `meowa.py game-dev create` / `run` | `game-development.md` |
| Pixel sprite, icon, item, character, or large scene from a template | `meowa.py pixel templates`, `pixel template-generate` | `pixel-and-hd-assets.md` |
| One pixel object at exact width × height (or redraw one source at target size) | `meowa.py pixel exact-size` | `pixel-and-hd-assets.md` |
| Freeform 4:3 pixel canvas, sprite prototype batch, HD-to-pixel reinterpretation | `meowa.py pixel general` | `pixel-and-hd-assets.md` |
| Themed top-down or isometric pixel asset pack | `meowa.py pixel asset-pack` | `pixel-and-hd-assets.md` |
| Reskin a pixel character template, choose actions or append them to an existing character | `meowa.py pixel reskin-templates`, `pixel reskin` | `pixel-and-hd-assets.md` |
| Convert existing art into crisp pixel grid | `meowa.py pixel pixelate` | `pixel-and-hd-assets.md` |
| Convert or generate Pindou bead art | `meowa.py pixel pindou` | `pixel-and-hd-assets.md` |
| HD character (2×2) or asset pack (4×4) from a template | `meowa.py hd templates`, `hd template-generate` | `pixel-and-hd-assets.md` |
| Freeform HD/pixel image, batch sheet, background, or Image 2.6 animated GIF | `meowa.py image generate` | `pixel-and-hd-assets.md` |
| Eight-direction character turnaround sheet | `meowa.py tools multi-view` | `image-tools.md` |
| Remove background (static image, GIF/WebP animation, or MP4 video) | `meowa.py tools remove-bg` | `image-tools.md` |
| Normal map for a sprite or frame sequence | `scripts/normal-map.py` (free local); `meowa.py tools normal-map` (AI static) | `image-tools.md` |
| Generate UI sheet, precise layout, or extract UI components | `meowa.py ui generate` | `ui.md` |
| Decompose an approved UI image into editable `.meowa-ui.zip` layers | `meowa.py ui smart-split --quote` → approval → `ui smart-split` | `ui.md` |
| Split an image into aligned PNG layers | `meowa.py tools layer-split --layers @layers.json` | `image-tools.md`, [worked examples](../tutorials/layer-split/README.md) |
| Split separated irregular shapes in a PNG locally (free) | `scripts/split-components.py` | `local-tools.md` |
| Remap pixel art to a game palette locally (free) | `scripts/palette-remap.py` | `local-tools.md` |
| Edit one still image (pixel/HD, optional `--region-markup`) | `meowa.py tools edit` | `image-tools.md` |
| Edit a user-supplied mask region with Nano Banana | `meowa.py image generate --model nano-banana --ref orig --ref mask` | `image-tools.md` |
| Analyze an image or extract structured JSON | `meowa.py tools analyze` | `image-tools.md` |
| Clone 1, 4, 9, 16, 25, or 36 same-style assets onto a grid | `meowa.py tools clone` (optional `clone-prompt`) | `image-tools.md` |
| Consistent upgrade progression or style-matched variants | `meowa.py tools upgrade-prompts` → `tools upgrade` | `image-tools.md` |
| Reskin an existing GIF/WebP animation preserving frame timing | `meowa.py anim frame-edit` | `animation-and-video.md` |
| Add VFX, blade trails, afterimages, or flying swords locally | `node <skill-dir>/vfx/cli.cjs` | `../vfx/README.md` |
| Generate a Spine 2D character from built-in template | `meowa.py spine templates`, `spine generate` | `spine.md` |
| Inspect, edit 1–40 parts, replace 1 part, cleanup, or reskin uploaded Spine ZIP | `meowa.py spine inspect`, `part-edit`, `part-replace`, `atlas-cleanup`, `full-reskin` | `spine.md` |
| Search/download official 16/32/64px seamless textures or iso/hex tile library | `meowa.py maps texture-library`/`texture-download`, `maps tile-library`/`tile-download` | `maps-tiles-and-textures.md` |
| Generate 32/64px flat or isometric seamless texture | `meowa.py maps flat-texture`, `maps iso-texture` | `maps-tiles-and-textures.md` |
| Generate flat Dual-Grid / Pro / blueprint / platform or isometric tileset | `meowa.py maps flat-tileset`, `maps iso-tileset` | `maps-tiles-and-textures.md` |
| Generate pixel or HD isometric / hex map tiles | `meowa.py maps pixel-iso`, `hd-iso`, `pixel-hex`, `hd-hex` | `maps-tiles-and-textures.md` |
| Generate 3-layer parallax side-scrolling map | `meowa.py maps pixel-side-scrolling`, `hd-side-scrolling` | `maps-tiles-and-textures.md` |
| Coordinate-grid map expansion and export | `meowa.py maps expand`, `expand-prompt`, `expand-export` | `maps-tiles-and-textures.md` |
| Make an image loop horizontally, vertically, or four-way | `meowa.py tools seamless-loop` | `image-tools.md` |
| Animate a large, detailed pixel still by moving its parts, **only when the active agent model is confirmed as Astra 3** | Local cutout animation and pixel cleanup | [Astra 3 tutorial](../tutorials/frame-animation/astra-3-large-pixel-animation.md). Skip this tutorial for other or unknown models and for small sprites. |
| Frame animation V2 (default: first frame, first+last, or `--local-region`) | `meowa.py anim v2` (optional `anim v2-prompt`) | `animation-and-video.md` |
| Omni-Reference animation (0–1 video + 0–3 images) | `meowa.py anim omni-ref-prompt`, `anim omni-ref` | `animation-and-video.md`, [mannequin playtest and motion transfer](../tutorials/frame-animation/mannequin-motion.md) |
| 3D Skeleton single/4/8-direction animation from one character image | `meowa.py anim skeleton-catalog`, `anim skeleton` | `animation-and-video.md` |
| Frame animation V1 (subtle pixel idle/walk/run or keyframe control) | `meowa.py anim v1`, `anim keyframes` | `animation-and-video.md` |
| Search/download offline synth SFX (free) or cloud model SFX | `meowa.py audio sfx-search`, `audio sfx-download` | `audio.md` |
| Generate AI sound effects, coherent packs, or variants | `meowa.py audio sfx-generate` | `audio.md` |
| Draft or render game music / remix existing track | `meowa.py audio music`, `audio music-remix` | `audio.md` |
| Text-to-speech or voice cloning from 1–5 reference audio clips | `meowa.py audio tts`, `audio tts-prompt`, `audio voice-clone` | `audio.md` |
| Account-authorized custom workflow templates | `meowa.py custom-workflow templates`, `custom-workflow generate` | `running-and-outputs.md` |

## Choose V1 or V2 animation

For a specific gait, jump pose or contact timing, try the motion in-game with a mannequin and use the approved clip with `anim omni-ref`. For still-image inputs, V2 is `meowa.py anim v2` (default). V1 Pixel is `meowa.py anim v1 --engine pixel-engine-v1.1 --intelligence standard`.

| Motion | Recommended route | Practical tradeoff |
|---|---|---|
| Very simple pixel idle with subtle motion | V1 Pixel (`anim v1`) | Usually more stable with a slightly higher success rate |
| Idle with larger motion | V2 (`anim v2`) | Greater motion amplitude |
| Complex or other action | V2 (`anim v2`) | V1 has a high failure rate outside simple idle, walk, and run |
| Walk or run | Prefer V2 (`anim v2`) with local frame cleanup when needed | V1 loops cleanly for simple 2D gaits; V2 handles complex angles and animal gaits better (may need trimming a few extra frames) |

## Selection Rules

- **Templates:** Discover with `pixel templates` / `hd templates` / `spine templates` before generating and let the user pick unless they already specified one. Treat template size and output count as fixed contracts.
- **Exact size vs template vs freeform:** Prefer a matching fixed pixel template when one exists; use `pixel exact-size` for a single object at custom dimensions (never for packs); use `pixel general` or `pixel asset-pack` for freer multi-asset pixel sheets; use `image generate` when no template fits.
- **Map references:** Start `pixel-iso`, `pixel-hex`, `hd-iso`, and `hd-hex` from official `maps tile-library` references (never arbitrary images). `pixel-side-scrolling` and `hd-side-scrolling` do not accept tile presets.
- **Textures before tilesets:** Check `maps texture-library` first (note `16px` is `catalog_only`; `32px` and `64px` support generation and tilesets).
- **Recovery & budgeting:** Always recover interrupted jobs with `meowa.py poll <job_id>` or `meowa.py wait <job_id>`, never by resubmitting. Use `--quote` and `--max-credits` when cost transparency matters.
