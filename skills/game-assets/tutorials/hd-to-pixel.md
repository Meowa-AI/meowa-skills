# HD-to-Pixel Conversion

Define asset purpose, target dimensions, batch count, and must-keep design features first. Two main reference routes convert HD art to pixel art: **Pixel Templates (`pixel template-generate --ref`)** excel at batch conversion (up to `512px`, covering almost all game needs) and pull outputs toward the **template's house style**; **Exact-Size Pixel (`pixel exact-size --ref`)** hits custom exact dimensions and stays **closer to the original artwork**. Size the canvas to fit character gear for small sprites, or leave extra framing for portraits, scenes, and packs.

## Preparing References for Exact-Size Pixelation

When you have an approved HD design and want to preserve character identity at exact dimensions, use `pixel exact-size`. Redrawing the source into a clean **3D-rendered HD style** first markedly improves results — especially if the source already looks loosely pixel-styled. If you already have a clean 3D-style render, use it directly.

Upload the source to `image generate` (`--model image-2.5 --resolution 1K --quality standard`, matching aspect ratio such as `3:4` or `9:16`; verify cost with `--quote`) with a prompt like: *"Redraw this character in clean 3D HD render style on a plain white background."*

Pseudo-pixel references already contain uneven blocks and grids that models try to copy verbatim; when source proportions do not match the target grid, pixels misalign. A clean 3D render gives clear forms, silhouette, and colors so the model can rebuild pixels cleanly on the target grid.

On the web UI, "Exact-Size Pixel" includes a "Strong Pixelation" toggle that performs this HD 3D redraw automatically — pass `--strong-mode` in CLI. When you want to inspect the 3D intermediate before pixelating, run the two-step flow above instead.

- **Pick `--model` by target size:** Below `96px` (e.g., `32×64`, `48×48`, `64×64`), **avoid `nano-banana-3`** and use default `nano-banana` or `image-2.5`. Above `96×96` area, prefer `--model nano-banana-3` (free native `--remove-bg standard`; `advanced` is unsupported).
- **Match canvas aspect ratio to the subject:** Cramming a tall realistic figure into `64×64` leaves too few horizontal pixels for the face and gear, causing squashing or unreadable noise. Use `32×64` for slim tall characters, or step up to `64×96` when facial/gear readability needs more room.
- **Accept simplification at small sizes:** At `32px` or `48px`, detail reduction is expected. Protect readable silhouette, primary colors, and signature gear; merge stray hair strands, cloth folds, and micro-highlights. If key features remain unreadable, simplify the 3D reference or increase target dimensions.
- **Inspect the actual output:** Check file dimensions, proportions, cropping, and signature features at nearest-neighbor integer zoom, then evaluate readability at true in-game scale.

Example — redrawing an approved 3D reference to an exact `32×64` slim sprite:

```bash
python3 <skill-dir>/meowa.py pixel exact-size \
  --ref ./knight-3d.png \
  --width 32 --height 64 \
  --prompt "Redraw the knight as a pixel-art sprite preserving full-body pose, silver armor silhouette, and red cape in clean color blocks." \
  --output-dir ./outputs/knight-32x64
```

## Choosing Among the Four Pixel Generation Routes

| Route | Best For | Size & Fidelity Tradeoff |
|---|---|---|
| `image generate` + `pixel pixelate` | Generate pixel-styled artwork freely, then snap to a clean grid. Best for single illustrations prioritizing composition and design fidelity. | Closely preserves the generated look, but grid size is auto-detected (not user-specified), usually larger, and hard to standardize across a batch. |
| `pixel exact-size` | Redraw a single HD design to exact `W×H` (`8..512`). Pairs well with a 3D reference; avoid `nano-banana-3` `<96px`, prefer it `>96×96`. | Exact dimensions and **closer to source style**; canvas ratio and pixel budget cap detail, and the subject may occupy less than full canvas — always verify output. |
| `pixel template-generate` | Check `pixel templates --pixel-mode all\|v1\|v2` first, then batch-generate or batch-convert with `--ref`. Includes standard sprites, large `large_*`/`xlarge_*` (up to `512px`), `monster_*`, and `--pixel-mode v2` Pixel V2 adaptive transparent grids (`--target-count` clamped to tier max; ignored on `v1`). | Most consistent batch count and sizing; style aligns closely to the **template** (affects proportions/style more than `pixel exact-size`). Create custom web templates if no preset fits. |
| `pixel general` | Freeform pixel canvas (`--view standard\|top-down\|isometric`, optional `--model`) for large scenes, concepts, and loose layouts. | High compositional freedom and reference fidelity, but individual sprite dimensions are not strictly locked. |

Outputs from templates, exact-size, and freeform pixel generation are already pixel-aligned — **never** chain `pixel pixelate` afterward. Full CLI parameters live in [../references/pixel-and-hd-assets.md](../references/pixel-and-hd-assets.md).

## Production vs. Exploratory Usage

- **Production with a custom house style:** Build approved baseline sprites with `pixel exact-size` first. For locked cell sizes and large batches, save a custom web template and run `pixel template-generate`; for style-matched variants, use [Clone Assets](../references/image-tools.md#clone-assets-tools-clone) (`meowa.py tools clone --style-mode pixel`).
- **Production with flexible style:** Browse `meowa.py pixel templates` (including `--category large`) and pick a preset matching your size and batch count.
- **Quick exploration or stickers:** Use `image generate` in pixel style followed by `pixel pixelate`, or draft freely with `pixel general`.
