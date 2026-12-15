---
name: game-assets
description: Develop TypeScript/Three.js games in isolated workspaces, plan games, and create, edit, upgrade, animate, and prepare production-ready game art and audio with Meowa via the unified /api/v2 CLI (`meowa.py`). Covers Game Designer research and design documents, pixel and HD sprites, general image and GIF generation, consistent variants, multi-view and Spine 2D characters, UI sheets and Smart UI Split, image analysis, image and frame edits, normal maps, local VFX/SFX workshops, Pindou bead art, textures, terrain tilesets, isometric/hex/side-scrolling maps, map expansion, sound effects, music, music remix, and TTS/voice cloning.
---

# Meowa Game Assets

Plan games or produce game-ready art and audio using the bundled V2 CLI (`meowa.py`) and offline local tools (`scripts/`, `sfx/`, `vfx/`). Always establish the final asset contract first, choose the smallest suitable capability, and validate every output before handoff.

## Quickstart & Authentication

1. Install dependencies once: `python3 -m pip install requests Pillow` (Node.js 18+ for local `sfx/` and `vfx/`).
2. Configure a Meowa API key from [Meowa API Keys](https://meowa.ai/#/api-keys) in the environment or a Git-ignored `.env` file (`MEOWA_API_KEY` or `MEOWART_API_KEY`). **Never** paste keys into chat or pass them on the command line.
3. Verify connectivity and balance without spending credits:

```bash
python3 skills/game-assets/meowa.py --version
python3 skills/game-assets/meowa.py account credits
python3 skills/game-assets/meowa.py pricing
```

- Run `meowa.py <group> <action> --quote` (or `meowa.py quote <operation>`) to estimate credits before submitting.
- Use `--max-credits N` to enforce a pre-charge ceiling (`409 quote_exceeded` if exceeded), `--idempotency-key KEY` for safe retries, and `--no-wait` for async submission receipts.
- Recover interrupted jobs with `meowa.py poll <job_id>` or `meowa.py wait <job_id>` — **never** resubmit an uncertain paid job.
- Chain outputs without re-uploading via `meowa.py asset-from-output <job_id> --output-key primary`.

## Capability Routing

Read [Capability routing](references/capability-routing.md) first to choose the right command, then load only the reference module needed for the task:

| Module | `meowa.py` Groups / Local Tools | Reference |
|---|---|---|
| Capability selection | Decision table & V1 vs V2 animation | [capability-routing.md](references/capability-routing.md) |
| Base images, GIFs and pixel character reskin actions | `pixel`, `hd`, `image` | [pixel-and-hd-assets.md](references/pixel-and-hd-assets.md) |
| Image tools & post-processing | `tools` (`edit`, `clone`, `upgrade`, `multi-view`, `remove-bg`, `seamless-loop`, `layer-split`, `normal-map`, `analyze`) | [image-tools.md](references/image-tools.md) |
| UI sheets & Smart UI Split | `ui` | [ui.md](references/ui.md) |
| Spine 2D rigged characters | `spine` | [spine.md](references/spine.md) |
| Frame animation | `anim` (`v2`, `omni-ref`, `skeleton`, `v1`, `keyframes`, `frame-edit`) | [animation-and-video.md](references/animation-and-video.md) |
| Maps, textures, tilesets, expansion | `maps`, `scripts/map-preview.py` | [maps-tiles-and-textures.md](references/maps-tiles-and-textures.md) |
| Sound effects, music, remix, TTS | `audio`, bundled `sfx/` | [audio.md](references/audio.md) |
| Local offline tools | `scripts/{split-components,palette-remap,normal-map,map-preview}.py`, `vfx/`, `sfx/` | [local-tools.md](references/local-tools.md) |
| Game planning & design docs | `game-designer` | [game-design.md](references/game-design.md) |
| Playable TypeScript/Three.js beta | `game-dev` | [game-development.md](references/game-development.md) |
| Account, jobs, custom workflows, safety | `poll`, `wait`, `cancel`, `jobs`, `upload`, `account`, `custom-workflow` | [running-and-outputs.md](references/running-and-outputs.md) |

## Tutorials (Load Only When Needed)

- **Universal Split** uses `tools layer-split --source image.png --layers @layers.json` for 2–6 aligned PNG layers. Use `--style-mode pixel` to restore the source pixel grid. See the [pixel harbor, elf outfit and Live2D examples](tutorials/layer-split/README.md) for real prompts and marks.
- **HD to pixel art:** Read [tutorials/hd-to-pixel.md](tutorials/hd-to-pixel.md) when converting HD artwork to pixel art or choosing among the four pixel paths.
- **Frame animation:** Load only the matching tutorial when creating or processing frame animations. Never preload the directory.
  - [Animate a large pixel still by parts](tutorials/frame-animation/large-pixel-animation.md) — Recommended for agents with strong visual capabilities, such as **Astra 3** or **Fable 5.2**. The workflow requires inspecting individual pixels and repairing seams and outlines frame by frame. For small sprites, prefer Meowa frame animation.
  - [character-design.md](tutorials/frame-animation/character-design.md) — design prep for Pixel and HD
  - [animation-production.md](tutorials/frame-animation/animation-production.md) — poses, canvases, first/last frames, V2 generation, review
  - [mannequin-motion.md](tutorials/frame-animation/mannequin-motion.md) — playtest 3D mannequin poses in-game, transfer motion with Omni-Reference, then match footfalls and landings
  - [animation-alignment.md](tutorials/frame-animation/animation-alignment.md) — cross-action anchor alignment before delivering a character set
  - [pixel.md](tutorials/frame-animation/pixel.md) — end-to-end Pixel frame-animation workflow
  - [animation-export.md](tutorials/frame-animation/animation-export.md) — WebP frame duration reading and export
  - [frame-animation-postprocess/README.md](tutorials/frame-animation-postprocess/README.md) — speed/trimming, combo handoff
  - [game-integration/frame-animation.md](tutorials/game-integration/frame-animation.md) — anchors, hitboxes, state transitions, pixel rendering

## Core Production Rules

### Asset Contract & Prompts
- Establish runtime asset type, art mode (`pixel` vs `hd`), final dimensions/ratio, transparency, and deliverable structure before choosing a command.
- **General generation vs templates:** Use `meowa.py image generate --model image-2.5|image-2.6|nano-banana|nano-banana-3` (default `image-2.5`, `1K`, `1:1`, `--quality standard`, `--remove-bg none`) for flexible generation without a preset contract (including Image 2.6 `--output-format gif`). Use `pixel template-generate` or `hd template-generate` when a fixed preset style, size, and output count fit — always discover templates (`pixel templates` / `hd templates`) and let the user choose unless already specified.
- `image generate --aspect-ratio` accepts 1:1, 3:4, 4:3, 9:16 and 16:9 for Image 2.5 and 2.6. Only Nano Banana and Nano Banana 3 also accept 2:3, 3:2, 4:5, 5:4, 1:4, 4:1, 1:8 and 8:1.
- Write clear, concise natural-language prompts describing subject, action, viewpoint, material, and layout. Avoid legacy diffusion keyword stacks, token weights, or sampler syntax.

### Pixel & HD Fundamentals
- **Pixel art:** Keep animated characters ≤ 128×128 whenever practical before adding minimal directional padding (`--padding-top/--padding-bottom/--padding-left/--padding-right`). Outputs from Meowa pixel workflows are already pixel-aligned — do not re-run `pixel pixelate` on them. Preview only at integer zoom with nearest-neighbor sampling.
- **HD art:** Use smooth sampling. For HD Isometric and HD Hex tiles, preserve transparent canvas padding and center anchors; take footprint strictly from generation mode (`standard = 1×1`, `tetraploid = 2×2`), never from outer PNG dimensions.
- **Native transparency:** Image 2.5, Image 2.6, and Nano Banana 3 (`nano-banana-3`, early-access price) offer free native `--remove-bg standard` (`none|standard` only; `advanced` is unavailable on these models). If native transparency falls back to opaque, no removal fee is charged; inspect alpha before promising transparency.
- **Smart UI Split:** Always quote (`meowa.py ui smart-split --quote ...`), present the maximum credit reservation and settlement terms (unused calls refunded on success, full refund on failure/cancel), and obtain explicit user approval before submitting. Pass `--max-credits <approved>`.
- **Maps & previews:** Start `scripts/map-preview.py` (loopback HTTP server, or `--export-html` for portable single-file HTML across all 8 map modes) to inspect downloaded references or final tiles/layers directly.

## Local Offline Tools (No API Key Required)

- **VFX Workshop:** `node skills/game-assets/vfx/cli.cjs` (Node.js 18+) — blade trails, afterimages, flying swords, pixel VFX, sprite sheets, Godot 4 export ([vfx/README.md](vfx/README.md)).
- **SFX Workshop:** `meowa.py audio sfx-search` & `sfx-download` — 405 bundled offline synthesized SFX rendered free to WAV via Node.js 18+ ([sfx/README.md](sfx/README.md)).
- **Complex-pattern splitting:** `python3 skills/game-assets/scripts/split-components.py <sheet.png> --output-dir <new-dir>` (Python stdlib only).
- **Palette recolor:** `python3 skills/game-assets/scripts/palette-remap.py <sprite.png> --palette pico-8 --output <new.png>` (90 built-in palettes in `assets/game_palettes.json`, stdlib only).
- **Normal maps:** `python3 skills/game-assets/scripts/normal-map.py <sprite.png|frames-dir> --output <new-path>` (OpenGL normal maps, needs `numpy`, `scipy`, `Pillow`).
- **Map previews:** `python3 skills/game-assets/scripts/map-preview.py --mode <mode> ...` (all 8 modes, loopback server or `--export-html`).

## Artifact, Billing & Boundary Safety

- **Final outputs only:** `meowa.py` downloads strictly from declared V2 `outputs[]`, validates `Content-Type` (`image/*`, `audio/*`, `video/*`, or verified `application/zip` for declared archives) over HTTPS before writing bytes, and writes only a sanitized `final_outputs.json`. It never persists raw job/provider responses, signed URLs, or intermediate artifacts.
- **Never return inputs or intermediates:** Source files, downloaded references, templates, masks, internal grids, and manifests are never deliverables unless the user explicitly asks for `final_outputs.json`.
- **Verify before handoff:** Inspect every saved deliverable (dimensions, alpha, seams, playback loop, integer pixel zoom) before reporting success.
- **Account & storage preferences:** Use `meowa.py account free-credits` to check daily free-credit status and obtain the browser claim URL; use `meowa.py account media-storage-get` / `media-storage-set --media-storage-site auto|domestic|overseas` to manage regional storage preference; use `meowa.py custom-workflow templates` to discover account-authorized custom templates.
- **Clean public boundary:** Never expose raw credentials, internal provider routes, or undocumented endpoints. Keep the entire `skills/game-assets/` directory versioned and updated as one unit (`release.json`).
