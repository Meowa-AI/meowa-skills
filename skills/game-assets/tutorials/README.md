# Tutorials Index (Load Only What You Need)

This directory contains end-to-end production workflows, worked examples, and game-integration best practices. **Never preload the entire directory** — open only the single tutorial matching your current task. For CLI commands and parameter specifications, use [../references/capability-routing.md](../references/capability-routing.md) and the matching `references/*.md` manual.

> **Do not enter or scan `tutorials/live2d/` unless doing a Live2D task** — it bundles JS player/physics engines and an offline demo HTML; see [live2d/README.md](live2d/README.md) for which large files to execute rather than read.

## Pixel Game Essentials & Image Conversion

| Tutorial | Language | When to Read |
|---|---|---|
| [pixel-game-guide.md](pixel-game-guide.md) | ZH | **Required first read for pixel-art games:** end-to-end pixel mode, sizing hierarchy, palette unification, Godot/engine nearest-neighbor setup, demo-first pacing, `<project-root>/pixel-spec/` style-bible directory, Pixel V2 perspective templates, and external pseudo-pixel cleanup |
| [hd-to-pixel.md](hd-to-pixel.md) | ZH | Converting HD art to pixel art (including 3D intermediate redraw + `pixel exact-size`) or comparing the 4 pixel generation paths |
| [layer-split/character-layer-split.md](layer-split/character-layer-split.md) | ZH | **Character & outfit layer splitting:** foreground-only layers (`role: "foreground"`), pixel outline preservation, `marks` / `--region` localized focus, and multi-pass boundaries |
| [layer-split/map-layer-split.md](layer-split/map-layer-split.md) | ZH | **Map & scene layer splitting:** HD vs pixel-art rules, batching non-overlapping categories (buildings/trees/foliage/props) + local component slicing to save credits, mask guidance, and avoiding serial-split degradation |
| [maps/map-beautification-and-asset-consistency.md](maps/map-beautification-and-asset-consistency.md) | ZH | **Map beautification & style/scale-consistent scene assets (Pixel & HD):** anchor style, proportion, and perspective on an in-game scene screenshot (1× raw pixel capture + `tools edit --style-mode pixel --remove-bg none --strict` + `tools layer-split` + `scripts/split-components.py` + `scripts/palette-remap.py`), plus relaxed HD workflow |
| [live2d/README.md](live2d/README.md) | ZH | **Live2D hybrid layering & soft-body rigging (self-contained):** `tools layer-split` PNGs + pure-vector SVG eyes/mouth + local component slicing + `rig.json` v2 physics + bundled offline preview player with hairdryer toy, **layered PSD export** (Live2D Cubism / Photoshop), and **portable ZIP bundle export** |

## Character Frame Animation Pipeline

Start from [frame-animation/README.md](frame-animation/README.md) to pick only the stage you need:

| Stage | Tutorial | Language |
|---|---|---|
| Full frame-animation map | [frame-animation/README.md](frame-animation/README.md) | ZH |
| Character design prep (Pixel & HD) | [frame-animation/character-design.md](frame-animation/character-design.md) | ZH |
| Pixel end-to-end pipeline | [frame-animation/pixel.md](frame-animation/pixel.md) | ZH |
| Standard V2 pose, canvas, generation & review | [frame-animation/animation-production.md](frame-animation/animation-production.md) | ZH |
| 3D mannequin playtest → Omni-Reference transfer | [frame-animation/mannequin-motion.md](frame-animation/mannequin-motion.md) | ZH |
| Large pixel still cutout animation (strong-vision agents) | [frame-animation/large-pixel-animation.md](frame-animation/large-pixel-animation.md) | ZH |
| Post-processing overview, speed/trim & combo handoff | [frame-animation-postprocess/README.md](frame-animation-postprocess/README.md) | ZH |
| Cross-action anchor alignment | [frame-animation/animation-alignment.md](frame-animation/animation-alignment.md) | ZH |
| Game vs showcase export | [frame-animation/animation-export.md](frame-animation/animation-export.md) | ZH |
| Game-engine integration (anchors, hitboxes, feel) | [game-integration/frame-animation.md](game-integration/frame-animation.md) | ZH |

## Maps & Tilesets

| Tutorial | Language | When to Read |
|---|---|---|
| [maps/cliff-tall-tileset.md](maps/cliff-tall-tileset.md) | EN | Vertex rules (`U`/`T`/`L`), fixed 4×7 lookup table, and `TULU_round` quadrant assembly for `maps flat-tileset --relief cliff_tall` |
| [maps/map-beautification-and-asset-consistency.md](maps/map-beautification-and-asset-consistency.md) | ZH | **Map beautification & consistent scene asset extraction (Pixel & HD):** use a real in-game scene screenshot as a style/scale anchor, populate open ground via `tools edit`, and extract clean transparent assets via `tools layer-split` + `scripts/split-components.py` |
| [layer-split/map-layer-split.md](layer-split/map-layer-split.md) | ZH | Splitting a complete HD or pixel map into terrain + batched non-overlapping asset layers (`tools layer-split` + `scripts/split-components.py`) without serial quality loss |
