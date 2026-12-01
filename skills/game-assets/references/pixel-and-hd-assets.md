# Pixel and HD assets

## Contents

- Important guidance
- Purpose and capability boundaries
- Preset-driven pixel and HD generation
- General generation (HD or pixel style)
- Custom-size pixel generation
- Large-pixel and Pixel Universal generation
- Directional characters
- Background removal and pixel cleanup
- Validation

## Important guidance

### Eight-direction characters

- Control the source pose for the intended animation. For a walking animation, add this requirement or its exact meaning: `角色行走动作，迈开双腿，一前一后`.
- For a running animation, add this requirement or its exact meaning: `角色奔跑动作，迈开双腿，一前一后`.
- Confirm that the legs, silhouette, equipment, and anchor remain readable in every direction before starting animation.

### Background removal

- When the source is not on a white background and advanced removal is required, always describe exactly what must be preserved. Supplying that subject description makes the runner treat the source as non-white-background input, equivalent to setting the white-background option to false.
- Before advanced pixel-art background removal, ensure the source is already perfectly pixelated and preferably smaller than 512×512.
- Advanced removal disables its built-in perfect-pixel preprocessing. If the source still needs pixel cleanup, run standalone pixelation first, review that result, and only then remove the background. Perfect-pixel detection can fail on extremely simple or extremely complex images; combining both operations can waste the background-removal cost when preprocessing fails.

### Standalone pixelation

- Pixelate one object at a time whenever possible. A batch image, especially an AI-generated sheet, may contain different effective pixel sizes in different regions; one global pass can leave some objects sharp and others blurred.
- Do not repeat pixelation on assets from Meowa pixel-generation workflows. Pixel-style images from general generation need their pixel grid inspected first.
- Review every pixelation result. Very simple images, solid-color blocks, or highly abstract objects may be misread because their clusters are too large; extremely complex scenes and background maps may fail because their clusters are too small.

## Purpose

Use this module to create the base still asset for a character, prop, item, icon, or sprite pack, or to perform a visual-format operation such as multi-view generation, background removal, or pixel conversion.

| Capability | Command | Final role | Main limitation |
|---|---|---|---|
| Discover pixel or HD presets | `pixel-gen-template-info`, `hd-gen-template-info` | Choose a supported size, count, and asset family | Discovery does not generate an asset |
| Generate pixel or HD assets | `pixel-gen-run`, `hd-gen-run` | Produce the base still asset or pack | Preset size and count are fixed contracts |
| General generation in HD or pixel style | `general-image-run --generation-model image-2.6|image-2.5|nano-banana` | Produce freely styled characters, props, UI, backgrounds, or asset sheets | Prompt and references control the result; no preset sprite contract or pixel-grid guarantee |
| Discover large-pixel presets | `large-pixel-template-info` | Choose a supported large canvas shape | Lists only the large-pixel family |
| Generate a large pixel asset | `large-pixel-gen-run` | Produce a scene, illustration, portrait, building, or other large pixel composition | Requires a preset from large-pixel discovery |
| Generate a general-purpose 4:3 pixel image or asset pack | `pixel-universal-gen-run` | Produce a normal-view or top-down pixel composition without choosing a preset | Uses the fixed large 4:3 `xlarge` canvas contract |
| Generate a themed pixel asset sheet | `pixel-asset-pack-run` | Describe the assets with `--requirement`. Choose `--viewpoint top-down\|isometric`, `--resolution 1K\|2K`, and `--remove-bg-method none\|standard` | Defaults to top-down, 1K, and no background removal |
| Generate one pixel object at a custom size | `custom-size-pixel-gen-run` | Produce one object, or regenerate one source image, at a user-specified width and height | Not suitable for asset packs; less reliable than a matching fixed-size preset |
| Generate directional character views | `character-multi-view-run` | Produce an eight-direction character set | Requires a stable character reference |
| Remove a background | `remove-background-run` | Produce a transparent version of an existing asset | Edge quality depends on source complexity |
| Convert existing artwork to pixel art | `pixelate-run` | Produce a new pixel-style asset | Does not guarantee a hand-authored sprite or preset size |

Use a generated still asset as input to image editing, directional-view generation, sprite animation, or video only after its identity, scale, silhouette, and transparency are stable.

For pixel sprites, choose by production goal:

- Use preset-driven `pixel-gen-run` when exact dimensions or the highest available pixel quality matter.
- Use `custom-size-pixel-gen-run` for one object at a requested pixel size or to redraw one source design whose proportions and style may be altered by a template. Check the resulting dimensions and use a template for fixed-size asset packs.
- Use the general pixel canvas through `pixel-universal-gen-run` for asset packs, low-cost high-volume sprite batches, and fast prototypes. Its built-in 4:3 `xlarge` mode includes asset-pack optimizations and allows many assets with different sizes to share one freer canvas. Expect lower fidelity and weaker exact-size control than preset-driven generation.

## Preset-driven generation

Tell the user this path requires a template. List current presets, shortlist those fitting the requested asset, size, count, and style, and let the user choose before generation unless they already specified a template. Include previews when available. If no style fits, offer general generation instead.

```bash
python3 skills/game-assets/meowart_api.py pixel-gen-template-info
python3 skills/game-assets/meowart_api.py hd-gen-template-info
```

Create a pixel asset:

```bash
python3 skills/game-assets/meowart_api.py pixel-gen-run \
  --template-name <preset> \
  --requirement "<asset description>" \
  --aspect-ratio 1:1 \
  --output-dir <output-dir>
```

Create an HD asset:

```bash
python3 skills/game-assets/meowart_api.py hd-gen-run \
  --template-name <preset> \
  --requirement "<asset description>" \
  --resolution 2K \
  --aspect-ratio 1:1 \
  --quality detailed \
  --remove-bg-method standard \
  --output-dir <output-dir>
```

HD GEN (2×2 characters and 4×4 packs) defaults to Image2.5, `--generation-model image-2.5`, `--quality standard`, and `--resolution 1K`. `image-2.6` and `nano-banana` remain available. Image2.5 Standard/Detailed/Ultimate costs 1/5/10 credits at 1K or 2/10/20 at 2K, plus 2 per reference image: one template grid is always included, and each uploaded reference adds 2. Default generation therefore costs 3 credits.

`--hd-mode` defaults to `v2` (New), matching the web panel: the preset's reference images fill the whole 2×2 or 4×4 sheet, every cell is regenerated in their style, and the job returns 4 or 16 assets plus the whole generated sheet as its preview, at the same price. `--hd-mode v1` (Classic) keeps the original grid-fill flow and the preset's default count.

Image2.5 and Image2.6 background removal is free: `--remove-bg-method none|standard` (default `standard`). Standard requests native transparency; if unavailable, retain the background without a removal charge or another provider call. Advanced removal remains available for Nano Banana.

Use `--reference-file` for one reference and repeat `--reference-files` for additional references. Do not pass raw preset configuration JSON; choose a supported preset and product-level options. Preset discovery reports only product fields such as output size and default count. Treat those as fixed: if they do not match the request, choose another preset or report that the exact contract is unavailable.

Quality labels are:

| Command value | User-facing label |
|---|---|
| `standard` | Standard |
| `detailed` | Detailed |
| `ultimate` | Ultimate |

## General generation (HD or pixel style)

This is the most flexible, direct image API path: no asset template is imposed, and the prompt and optional references define the result. Use it for almost any image task, such as nine props in one sheet, a character, a complete UI, or a game background. HD and pixel style are both prompt choices; pixel style alone does not ensure exact sprite dimensions or a clean pixel grid.

Supported models are Image2.5 (default), Image2.6, and Nano Banana. Start with Image2.5:

```bash
python3 skills/game-assets/meowart_api.py general-image-run \
  --prompt "Nine distinct pixel-art fantasy props, evenly spaced in a 3×3 sheet" \
  --resolution 1K \
  --aspect-ratio 1:1 \
  --quality standard \
  --output-dir <output-dir>
```

Repeat `--reference-image` for visual constraints. Use `general-image-poll --job-id <original-job-id> --output-dir <output-dir>` to recover an interrupted task without resubmitting it.

The old `image-2.5-run`, `image-2-run` (routes to Image2.5), and `nano-banana-run` commands remain compatible; see the [command mapping](../SKILL.md#choose-general-generation-or-a-template). `--quality` and `--remove-bg-method` are available for Image2.5 and Image2.6. Nano Banana uses automatic internal routing and one credit rate (first 3 reference images free, +1 credit per additional reference); temperature is not configurable. Image2.5 and Image2.6 support 1K/2K/4K and 1:1, 3:4, 4:3, 9:16, 16:9; Nano Banana supports 1K/2K/4K and 13 aspect ratios, excluding 21:9 and 9:21.

Use Nano Banana for flexible composition, broad aspect-ratio support, and reference-guided generation:

```bash
python3 skills/game-assets/meowart_api.py general-image-run \
  --generation-model nano-banana \
  --prompt "A coherent HD fantasy item sheet with twelve clearly separated potions and scrolls" \
  --resolution 1K \
  --aspect-ratio 1:1 \
  --output-dir <output-dir>
```

If that task was submitted but polling or download was interrupted, recover the same paid job:

```bash
python3 skills/game-assets/meowart_api.py general-image-poll \
  --job-id <original-job-id> \
  --output-dir <output-dir>
```

Use Image 2.6 when higher-fidelity rendering or animated GIF output fits the task:

```bash
python3 skills/game-assets/meowart_api.py general-image-run \
  --generation-model image-2.6 \
  --prompt "A clean HD game asset sheet with eight clearly separated sci-fi props" \
  --resolution 1K \
  --aspect-ratio 1:1 \
  --quality standard \
  --output-dir <output-dir>
```

Use `general-image-poll --job-id <original-job-id> --output-dir <output-dir>` to recover an interrupted task without submitting it again.

- All three models default to a shared 1K, 1:1 square working canvas; inspect the saved file for its actual delivered dimensions.
- Start Image2.5/Image2.6 prompt iteration with `standard` (`Standard`), which is inexpensive. After the wording and composition are approved, rerun the same prompt with `detailed` (`Detailed`) for the production candidate. Use `ultimate` only when the final asset genuinely benefits from the additional quality and cost.
- Repeat `--reference-image` for up to eight visual references.
- Nano Banana supports 1K, 2K, and 4K plus its listed aspect ratios. Image2.5 and Image2.6 support 1K, 2K, and 4K with 1:1, 3:4, 4:3, 9:16, or 16:9.
- For batch generation, describe the asset count, shared style, spacing, background, and sheet arrangement. Review that every asset is complete and non-overlapping.
- Inspect for unintended labels or decorative lettering even when the prompt says `no text`; asset sheets can still introduce short item labels and may need regeneration or editing.
- Use `ui-gen-run` instead when the generated sheet also needs automatic background removal and component segmentation. That module is prompt-driven and can generate ordinary art assets or sprite sheets in addition to interface graphics.

## Image2.5 transparent asset tips

For isolated props, characters, icons, or UI sheets, request transparency during Image2.5 generation/editing instead of automatically chaining a paid background-removal job. Add a short instruction such as `单个蓝色药瓶，透明背景，不要投影` when appropriate.

| Capability | How to request free native removal with Image2.5 |
|---|---|
| General generation | `general-image-run --remove-bg-method standard` (default is `none`) |
| Still-image editing | `image-edit-run --generation-model image-2.5 --remove-bg-method standard` |
| Asset cloning | Default Image2.5 and `standard` already request it |
| HD character/asset-pack presets | Default Image2.5 and `standard` already request it |
| UI/asset-sheet generation | Default Image2.5, background removal on, and `standard` already request it |

Only the removal add-on is free; generation and reference-image charges still apply. HD presets include one billable template reference. Editing an existing image is still a generation, can change its artwork, and is not a free exact cutout service. Native transparency is best effort: if unavailable, the workflow keeps the background without silently invoking paid removal. Inspect the final alpha before promising transparency. Use `none` for scenes or backgrounds that should stay opaque; `advanced` removal is unavailable for Image2.5. If exact existing pixels must be preserved or native transparency fails, explain the separate removal option and its quote before adding that step.

## Custom-size pixel generation

Use this mode when one object's final pixel dimensions are explicit and no fixed-size preset fits, or when one source image should be regenerated as pixel art at a specified size:

```bash
python3 skills/game-assets/meowart_api.py custom-size-pixel-gen-run \
  --prompt "A minimal standing forest ranger, simple color blocks, no complex textures" \
  --width 48 \
  --height 80 \
  --generation-model nano-banana \
  --output-dir <output-dir>
```

Add one or more references only when identity, pose, or art direction must be retained:

```bash
python3 skills/game-assets/meowart_api.py custom-size-pixel-gen-run \
  --prompt "Keep the character recognizable, but keep the design minimal and replace complex textures with simple color blocks" \
  --width 48 \
  --height 80 \
  --reference-image <character.png> \
  --strong-pixelation \
  --output-dir <output-dir>
```

- Prefer a matching fixed-size preset when its style and layout suit the asset and fixed dimensions matter most. For a source design that needs its own proportions and style, see the [HD image to pixel art tutorial](../tutorials/hd-to-pixel.md) for 3D-style references and canvas selection.
- Generate one object at a time. This mode is also suitable for converting one specified-size source image into a new pixel-art result, but it is not suitable for an asset pack.
- For an asset pack, use `pixel-universal-gen-run`. Its built-in 4:3 `xlarge` mode contains asset-pack optimizations and offers enough freedom to produce many differently sized assets in one image. Prefer a basic fixed template when one fits, because it remains more reliable than the freer large canvas.
- Text-only generation is relatively stable. Reference-guided generation is less stable, especially for complex references, so expect to test and refine the prompt.
- Reduce reference complexity explicitly when needed. Useful constraints include “keep the design minimal” and “reduce complex textures and express the character with simple color blocks.” Describe one subject and preserve only the visual details that matter.
- Use Nano Banana by default. `--generation-model image-2` is available for comparison when the default result is unsuitable.
- Background removal is intentionally disabled in this command. First approve the generated image, then call `remove-background-run`; this avoids paying for background removal on generations that will be discarded.
- Fill-canvas is enabled by default. It asks the subject to occupy as much of the target frame as its shape allows, which can bring the result closer to the requested size. It cannot make incompatible geometry fit: a standing character may still leave horizontal space on a wide canvas. Pass `--no-fill-canvas` when preserving breathing room or proportions matters more.
- `--strong-pixelation` requires at least one reference and redraws it in HD 3D style before pixel generation. Try it when the reference is already pixelated and its original grid may carry over into the redraw.
- Inspect the final dimensions, silhouette, readable pixel clusters, and reference fidelity. If the first result is too detailed or too close to the source, simplify the prompt before changing models.

## Pixel character template reskin

Use `pixel-character-reskin-run --reference-image character.png --output-dir <dir>` to reskin a preset's movement with one static PNG, JPEG, or WebP character reference. The default template `wuxia_01` uses 42×42 frames for walking and running in four directions. The template catalog is `GET /api/workflows/pixel_character_reskin/templates`. Use `--template-id` to select a preset from that catalog.

Both `--resolution 1K` (default) and `--resolution 2K` generate walking and running in two stages and export 42×42 frames. Base cost is 20 credits for 1K or 30 for 2K. Standard background removal adds 10 credits at 1K. At 2K, the workflow stacks the two generated sheets and removes their background in one pass for 5 additional credits.

The optional `--prompt` describes appearance changes. Choose `--background-color white|green|magenta` (default green) and `--remove-bg-method none|standard` (default none). The workflow returns a final PNG sheet and individual WebP actions. If running fails after walking is complete, the runner reports partial success. Recover an accepted job with `workflow-poll --workflow-id pixel_character_reskin --job-id <id>`.

## Large-pixel and Pixel Universal generation

Use the large-pixel preset family when a small exact-size character or prop preset does not provide enough canvas space:

```bash
python3 skills/game-assets/meowart_api.py large-pixel-template-info

python3 skills/game-assets/meowart_api.py large-pixel-gen-run \
  --template-name <large-pixel-preset> \
  --prompt "<scene, illustration, portrait, or large asset description>" \
  --reference-image <optional-style-reference.png> \
  --output-dir <output-dir>
```

- Select the preset from `large-pixel-template-info`; do not guess its name or expose internal configuration.
- Background removal defaults to `none` so complete scenes and illustrations remain intact. Use `standard` only when the desired final asset is an isolated subject on transparency.
- References may supply style, identity, layout, or source artwork. State what each reference should control in the prompt.

Use Pixel Universal Generation for a flexible 4:3 pixel composition without choosing a preset:

```bash
python3 skills/game-assets/meowart_api.py pixel-universal-gen-run \
  --prompt "A top-down pixel-art market district with readable paths and compact stalls" \
  --view top-down \
  --reference-image <optional-reference.png> \
  --remove-bg-method none \
  --output-dir <output-dir>
```

Available views are:

| View | Use |
|---|---|
| `standard` | Normal composition for scenes, portraits, characters, buildings, and illustrations |
| `top-down` | Overhead game view for maps, rooms, environments, objects, and characters designed from above |

This is the pixel-art counterpart to a general Nano Banana-style image workflow. Suitable tasks include:

- Reinterpreting an HD reference as a new pixel-art composition.
- Generating a pixel scene, environment concept, character illustration, or portrait.
- Designing a building-upgrade progression or another multi-stage visual in one coherent composition.
- Creating top-down game assets while preserving an overhead camera convention.

The command fixes the large 4:3 canvas and defaults to keeping the background because most general compositions are complete scenes. Request standard background removal only for an isolated subject.

## Eight-direction characters

```bash
python3 skills/game-assets/meowart_api.py character-multi-view-run \
  --reference-image <character.png> \
  --mode pixel \
  --canvas-resolution 1K \
  --orientation 纵版 \
  --extra-constraint "角色行走动作，迈开双腿，一前一后" \
  --output-dir <output-dir>
```

- The web-aligned default is HD mode. Pixel mode supports 1K or 2K; HD mode uses 2K.
- Select the same `横版` or `纵版` orientation shown by the web editor. Nano Banana uses unified generation pricing.
- Put pose, clothing, silhouette, or consistency requirements in `--extra-constraint`.
- The generated left and right views are typically mirrored. That is fast for a still eight-direction sheet, but it is not physically consistent: asymmetric clothing, weapons, or handedness will flip.
- This command is not a one-click unmirrored turnaround. When the user needs eight-direction views that obey physical left/right instead of mirroring, use Frame Animation V2 (`meowa-animation-run`) with the same Multi-view shortcut as the web UI:

```bash
python3 skills/game-assets/meowart_api.py meowa-animation-run \
  --image-file <character.png> \
  --prompt "人物保持姿势和外观不变，原地居中，原地缓慢旋转360°。" \
  --output-frames 32 \
  --animation-mode loop \
  --optimize-prompt \
  --output-dir <output-dir>
```

32 frames is 4 seconds. Keep loop on. Leave prompt optimization enabled so the backend can expand this into a timed action timeline. The result is a looping in-place 360° rotation; extract frames when still directional sprites are required. Other V2 defaults stay aligned with the web UI; read them in [Animation and video](animation-and-video.md).

## Background removal

```bash
python3 skills/game-assets/meowart_api.py remove-background-run \
  --image-file <asset.png> \
  --mode pixel \
  --quality advanced \
  --source-background-color '#646464' \
  --output-dir <output-dir>
```

- Choose `pixel` or `hd` to match the source artwork.
- Pixel: `standard` is General removal (default); `advanced` is Complex removal, which may leave edge residue but handles mesh and other complex shapes. Pixel animation frames must be at most 256×256; static images have no 256×256 restriction. HD has no 256×256 restriction: `standard` is Budget removal and `advanced` is General removal (default).
- Pixel advanced requires a solid-color source background. Pass that exact color as a six-digit HEX value; it defaults to white.
- Pixel advanced costs 10 credits for 1–16 frames and 20 credits for 17–32 frames. More than 32 frames is unsupported. Other animated modes pack `--remove-bg-batch-size 2|4|8|16` frames per call (default `16`). Pixel standard costs 5 credits per batch; HD standard costs 2 and HD advanced costs 5. HD recommends batch size 4. Round the batch count up; 32 frames with batch size 4 costs 16 credits for HD Budget removal or 40 credits for HD General removal. Upload the whole animated WebP/GIF or MP4; no separate frame uploads are needed. GIF, WebP and MP4 inputs return only lossless WebP, preserving frame timing to millisecond precision; MP4 audio is omitted.
- Do not name or select a background-removal provider.

## Pixel cleanup

```bash
python3 skills/game-assets/meowart_api.py pixelate-run \
  --image-file <source.png> \
  --output-dir <output-dir>
```

Use the generated file directly. For previews, enlarge only with nearest-neighbor sampling; never shrink a pixel asset merely to make it fit the response.

The public command always uses automatic pixel-size detection. Review the result before using it in production.

## Validate

- Confirm the final dimensions and aspect ratio.
- Confirm alpha transparency when requested.
- Inspect edges at an integer zoom with nearest-neighbor sampling.
- Check that sprite sheets contain complete, non-overlapping cells.
- Check `final_outputs.json` and deliver only the listed final media.

Pixel background removal supports `--preserve-translucency` (default off) for both General and Complex removal. It skips alpha binarization and preserves soft alpha in PNG/WebP; GIF retains its format limitation. HD always preserves soft alpha. This option does not change credits.

Nano Banana exposes one product model. Generation uses Nano Banana 2.1. Generation costs 10/20/40 credits at 1K/2K/4K. The first 3 reference images are free; each additional reference image adds 1 credit.

### Image2.6 GIF output

Use `general-image-run --generation-model image-2.6 --output-format gif --gif-size 512x288 --frame-count 9` with a motion prompt. The default frame size is 256×256, each edge accepts multiples of 16 from 256 to 512, and frame count defaults to 16. The minimum is `ceil(655360 / (width * height))`, and the maximum is 16. The provider can impose additional limits on individual combinations. Use `--reference-image` for image-guided GIFs (+2 credits per image).
