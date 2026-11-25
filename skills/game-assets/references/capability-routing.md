# Capability routing

Use this module to select one primary public command. Prefer a specialized capability when its style and output contract fit the request; otherwise use general generation. Do not build a multi-step chain merely because several commands appear related.

| User intent | Primary command | Read next |
|---|---|---|
| Game concept, gameplay loop, mechanics, systems, economy, balance, progression, content plan, market research, critique, or design document | `game-design-run` | `game-design.md` |
| Pixel character, prop, icon, item, sprite batch, or preset-driven pixel asset | `pixel-gen-run` | `pixel-and-hd-assets.md` |
| Large pixel scene, illustration, portrait, building, or other large preset-driven composition | `large-pixel-gen-run` | `pixel-and-hd-assets.md` |
| Pixel asset pack, low-cost high-volume sprites, prototype asset sheet, general 4:3 pixel composition, HD-to-pixel reinterpretation, building progression, or top-down pixel image | `pixel-universal-gen-run` | `pixel-and-hd-assets.md` |
| One pixel object at a user-specified width and height, or one source image regenerated as pixel art at a specified size | `custom-size-pixel-gen-run` | `pixel-and-hd-assets.md` |
| HD character, prop, icon, or asset pack | `hd-gen-run` | `pixel-and-hd-assets.md` |
| General generation: freely styled HD or pixel image, character, UI, game background, or batch such as nine props in one sheet | `general-image-run` (default Image2.5; select Image2 or Nano Banana with `--generation-model`) | `pixel-and-hd-assets.md` |
| Eight-direction character sheet using mirrored or nine-grid generation | `character-multi-view-run` | `pixel-and-hd-assets.md` |
| Reskin the character in a pixel animation template | `pixel-character-reskin-run` | [Pixel character template reskin](pixel-and-hd-assets.md#pixel-character-template-reskin) |
| Remove a background | `remove-background-run` | `pixel-and-hd-assets.md` |
| Convert existing art into crisp pixel art | `pixelate-run` | `pixel-and-hd-assets.md` |
| Make a normal map for a sprite or animation frames | `scripts/normal-map.py` (local, free); `normal-map-run` (AI, static image only) | `normal-map.md` |
| Generate a UI sheet, HUD, menu, buttons, icons, or extract UI components | `ui-gen-run` | `ui-and-image-editing.md` |
| Turn a generated UI image the user is happy with into editable layers | `smart-ui-split-quote`, then `smart-ui-split-run` after the user approves the estimated reservation | [Smart UI Split](ui-and-image-editing.md#smart-ui-split) |
| Split separated complex patterns in an existing PNG into individual transparent assets locally | `scripts/split-components.py` | `local-tools.md` |
| Edit one or more still images | `image-edit-run` | `ui-and-image-editing.md` |
| Analyze an image or extract facts into custom JSON | `image-analysis-run` | [Image analysis](ui-and-image-editing.md#image-analysis) |
| Edit a region marked by a user-supplied mask | `general-image-run --generation-model nano-banana` with ordered original and mask references | [Mask-guided editing](ui-and-image-editing.md#edit-a-user-marked-region-with-nano-banana) |
| Clone same-style assets into one grid sheet | `asset-clone-run` | `ui-and-image-editing.md` |
| Quickly upgrade one asset or create several similarly sized, style-consistent variants | `one-click-upgrade-prompts`, then `one-click-upgrade-run` | `ui-and-image-editing.md` |
| Edit an animated GIF or WebP while preserving timing and layout | `animation-edit-run` | `ui-and-image-editing.md` |
| Add effects to existing sprites, render standalone VFX or flying swords, or export them to Godot | `node <skill-dir>/vfx/cli.cjs` | [VFX Workshop](../vfx/README.md) |
| Convert an image to Pindou bead art or generate a sized HD bead-art design | `pindou-run` | `ui-and-image-editing.md` |
| Reskin and export a built-in Spine character package | `spine-run` | `ui-and-image-editing.md` |
| Inspect or reskin 1-40 parts in uploaded Spine 3.6-4.2 or experimental 4.3 | `spine-inspect`, then `spine-edit-run` | `ui-and-image-editing.md` |
| Replace one uploaded Spine part directly with a static image, without AI generation | `spine-inspect`, then `spine-replace-run` | `ui-and-image-editing.md` |
| Reskin the meaningful textured modules in uploaded Spine 3.6-4.2 or experimental 4.3 while retaining tiny details | `spine-reskin-run` | `ui-and-image-editing.md` |
| Find or download a standard 64×64 flat material texture | `texture-reference-search`, `texture-reference-download` | `maps-tiles-and-textures.md` |
| Create a seamless flat texture | `texture-gen-run` | `maps-tiles-and-textures.md` |
| Create an isometric texture | `isometric-texture-run` | `maps-tiles-and-textures.md` |
| Create a terrain tileset | `tileset-gen-run` | `maps-tiles-and-textures.md` |
| Create an isometric terrain tileset | `isometric-tileset-run` | `maps-tiles-and-textures.md` |
| Create square isometric or hex-isometric map tiles | `isometric-gen-run`, `hex-isometric-gen-run`, or HD variants | `maps-tiles-and-textures.md` |
| Create parallax-ready foreground, midground, and background layers | `side-scrolling-map-run` or `hd-side-scrolling-map-run` | `maps-tiles-and-textures.md` |
| Make an image loop horizontally, vertically, or as a texture | `self-loop-run` | `animation-and-video.md` |
| Create frame animation; try V2 first for complex actions | `meowa-animation-run` | `animation-and-video.md` |
| Use V1 for subtle pixel idle, or as a fallback for simple walk or run | `animate-run` | `animation-and-video.md` |
| Control a complex frame animation with intermediate poses | `keyframes-run` | `animation-and-video.md` |
| Turn a first frame, or first and last frames, into a short clip | `video-run` | `animation-and-video.md` |
| Create one sound, a sound pack, or variants | `sound-run` | `audio.md` |
| Draft music direction or render a track | `music-run` | `audio.md` |
| Speak one character line from text | `tts-run` | `audio.md` |
| Speak one line in a voice cloned from reference audio | `tts-run --reference-audio` | `audio.md` |

## Choose V1 or V2 animation

V2 is `meowa-animation-run`. V1 Pixel is `animate-run --animation-model pixel-engine-v1.1 --intelligence standard`.

| Motion | Recommended route | Practical tradeoff |
|---|---|---|
| Very simple pixel idle with subtle motion | V1 Pixel | Usually more stable, with a slightly higher success rate |
| Idle with larger motion | V2 | V2 usually produces greater motion amplitude, including for idle; choose it when the user wants a more animated result |
| Other or complex action | V2 | V1 has a high failure rate outside simple idle, walk, and run, so it is not a recommended fallback |
| Walk or run | Prefer V2 with local frame cleanup when needed | V1 often loops better, but animal gaits and character walking at complex angles can be less reliable; V2 runs often contain a few extra frames that need trimming |

If either version gives poor results on simple idle, walk, or run, try the other within the authorized generation scope, or consult the user about the tradeoff. For other actions, stay with V2 or consult the user rather than routinely trying V1. These are practical tendencies, not guarantees. Follow the [V2 review and frame cleanup](animation-and-video.md#v2-review-and-frame-cleanup) guidance before handoff.

## Selection rules

- Before any template-dependent generation, tell the user it requires a template and list suitable choices from the current catalog, with available size, count, style, and preview information. Let the user select unless they already specified a template. For pixel, large-pixel, and HD presets, run `pixel-gen-template-info`, `large-pixel-template-info`, or `hd-gen-template-info`; use the corresponding catalog for other template-dependent capabilities.
- General generation directly calls the image API without an asset template; the prompt and optional references control the content and style. Use it when composition freedom matters or available template styles do not fit, including pixel-style requests.
- Use preset-driven `pixel-gen-run` when exact dimensions or maximum pixel quality matter. Use `pixel-universal-gen-run` when low-cost volume and rapid prototyping matter more; it can produce many sprites on one general pixel canvas, but its per-sprite quality and size control are weaker.
- Prefer a fixed-size preset such as a 32px or 64px template when one matches the deliverable. `custom-size-pixel-gen-run` accepts user-specified dimensions when they fit the generation canvas, but it is less reliable than preset-driven generation.
- Keep custom-size generation to one object or one source image converted into a requested pixel size. Do not use it for asset packs. For a pack, prefer a matching fixed template; when the pack needs freer composition or many differently sized assets, use `pixel-universal-gen-run`, whose built-in 4:3 `xlarge` mode includes asset-pack optimizations. The large canvas is more flexible but remains less reliable than basic template-driven generation.
- Use text-only custom-size generation when there is no existing design to preserve. To redraw an existing design at a target size, follow the [HD image to pixel art tutorial](../tutorials/hd-to-pixel.md) for 3D-style references and canvas selection.
- Default custom-size generation to Nano Banana. Switch to Image-2 only when comparison is useful. Keep background removal off during prompt iteration, then run `remove-background-run` on an approved result to avoid paying for removal on discarded generations.
- Treat fill-canvas as a composition request, not a geometric guarantee. A tall standing character cannot necessarily fill a wide canvas without distortion or cropping. Use strong pixelation only with a reference, especially when a low-quality or already-pixelated source causes the model to copy instead of redraw; it improves enforcement but does not guarantee success.
- Use `pixel-universal-gen-run` for a flexible pixel scene or illustration rather than an exact small-sprite contract. Select `top-down` only when the camera must be overhead.
- Use `general-image-run` (default Image2.5; select Image2 or Nano Banana with `--generation-model`) for general generation and batches, including a complete UI or game background. Use `ui-gen-run` when the requested sheet also needs automatic background removal and component segmentation; it is prompt-driven and can produce ordinary assets or sprite sheets as well as interface graphics.
- Use `pixelate-run` only for explicit visual conversion; it is not a generic exact-size sprite generator.
- Use map reference search when the selected generator accepts a reference or preset. For side-scrolling maps, treat search results as visual planning material only; those commands do not accept a preset input.
- Treat preset output size and default count as part of the deliverable contract. If no preset matches the requested size or count, explain the gap instead of implying that prompt text can enforce it.
- Use pixel workflows when their style and exact sprite contract fit. If template styles do not fit, offer general generation in pixel style and inspect the resulting pixel grid and dimensions; prompt wording alone does not guarantee either.
- Use `image-edit-run` for one precise still-image transformation. Use one-click upgrade when one source should become a coherent upgrade sequence or several style-consistent variants. Use `animation-edit-run` for an existing animated GIF or WebP.
- Default to `meowa-animation-run`, matching the web main panel: 16 frames, Pixel, 480P, and prompt optimization, with the V1 recommendations limited to simple idle, walk, and run as described above. The established `animate-run` engine also exposes intelligence tiers and sprite-sheet output; use `keyframes-run` for multiple controlled poses. Their output resolution and frame rules differ; do not substitute them silently. Use `video-run` for a video deliverable or motion that frame animation cannot represent.
- Use `character-multi-view-run` for a still eight-direction character sheet. Its left and right views are typically mirrored. When the user needs a physically consistent eight-direction turnaround without mirroring, use Frame Animation V2 (`meowa-animation-run`) with the Multi-view prompt and 32-frame loop documented in `pixel-and-hd-assets.md`. That path is a follow-up, not a one-click replacement for the still sheet.
- Use `texture-reference-search` and `texture-reference-download` first when a standard 64×64 flat material already fits. Use `texture-gen-run` to create and download a new 64×64 seamless texture, and `isometric-texture-run` when the final tile must already have a 2:1 isometric projection.
- Use `tileset-gen-run` for a 64px top-down dual-grid atlas. Select `foreground` or `background` with one matching 64×64 texture, or `dual` with both textures. Single-terrain modes can remove the unused background; dual mode cannot. Use `isometric-tileset-run` for an isometric atlas.

If no specialized capability fits, offer general generation and explain any remaining output-contract gap. Keep execution within the public commands.
