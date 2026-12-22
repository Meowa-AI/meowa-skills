# Compound Workflows & Tutorials Index

> **Usage boundary:** Multi-step compound workflows, domain guides, and self-contained kits built on top of Meowa's atomic APIs (`references/`) and local utilities (`scripts/`). **Never preload the entire directory** — open only the single tutorial matching your task. For single-command CLI parameters and output contracts, use [../references/capability-routing.md](../references/capability-routing.md) and `references/*.md` (non-`.md` context rules follow [../SKILL.md](../SKILL.md)).

## Pixel Game Guide & Conversion

| Workflow / Guide | Language | When to Read |
|---|---|---|
| [pixel-game-guide.md](pixel-game-guide.md) | EN | **Required first read for pixel-art games:** end-to-end pixel mode, sizing hierarchy, palette unification, engine nearest-neighbor setup, demo-first pacing, `<project-root>/pixel-spec/`, Pixel V2 templates, and pseudo-pixel cleanup |
| [hd-to-pixel.md](hd-to-pixel.md) | EN | Converting HD art to pixel art (3D intermediate redraw + `pixel exact-size` / `pixel template-generate`) and comparing the 4 pixel generation paths |

## Character Layering & Live2D

| Workflow / Kit | Language | When to Read |
|---|---|---|
| [layer-split/character-layer-split.md](layer-split/character-layer-split.md) | EN | **Character & outfit layer splitting:** foreground-only layers (`role: "foreground"`), pixel outline preservation, `marks` / `--region` localized focus, and multi-pass boundaries |
| [live2d/README.md](live2d/README.md) | EN | **Live2D hybrid layering & soft-body rigging (self-contained):** `tools layer-split` PNGs + pure-vector SVG eyes/mouth + local slicing + `rig.json` v2 physics + bundled offline preview player with hairdryer toy, **layered PSD export** (Live2D Cubism / Photoshop), and **portable ZIP export** |

## Character Frame Animation Pipeline

Open only the stage you need (see the full stage map in [frame-animation/README.md](frame-animation/README.md)):

| Stage | Tutorial | Language |
|---|---|---|
| Character design prep (Pixel & HD) | [frame-animation/character-design.md](frame-animation/character-design.md) | EN |
| Pixel end-to-end pipeline | [frame-animation/pixel.md](frame-animation/pixel.md) | EN |
| Turn approved Meowa animations into a reusable pixel action template | [frame-animation/animation-to-template.md](frame-animation/animation-to-template.md) | EN |
| Build, edit, share and reuse a custom pixel action template | [frame-animation/custom-reskin-templates.md](frame-animation/custom-reskin-templates.md) | EN |
| Standard V2 pose, canvas, generation & review | [frame-animation/animation-production.md](frame-animation/animation-production.md) | EN |
| 3D mannequin playtest → Omni-Reference transfer | [frame-animation/mannequin-motion.md](frame-animation/mannequin-motion.md) | EN |
| Large pixel still cutout animation (vision-capable frontier agents) | [frame-animation/large-pixel-animation.md](frame-animation/large-pixel-animation.md) | EN |
| Post-processing overview, speed/trim & combo handoff | [frame-animation/postprocess.md](frame-animation/postprocess.md) | EN |
| Cross-action anchor alignment | [frame-animation/animation-alignment.md](frame-animation/animation-alignment.md) | EN |
| Game vs showcase export | [frame-animation/animation-export.md](frame-animation/animation-export.md) | EN |
| Game-engine integration (anchors, hitboxes, feel) | [frame-animation/game-integration.md](frame-animation/game-integration.md) | EN |

## Maps & Scene Assets

| Workflow | Language | When to Read |
|---|---|---|
| [maps/map-beautification-and-asset-consistency.md](maps/map-beautification-and-asset-consistency.md) | EN | **Map beautification & style/scale-consistent scene assets (Pixel & HD):** anchor style, proportion, and perspective on an in-game scene screenshot (`tools edit` → `tools layer-split` + `scripts/split-components.py` + `scripts/palette-remap.py`) |
| [layer-split/map-layer-split.md](layer-split/map-layer-split.md) | EN | Splitting a complete HD or pixel map into terrain + batched non-overlapping asset layers (`tools layer-split` + `scripts/split-components.py`) without serial quality loss |
