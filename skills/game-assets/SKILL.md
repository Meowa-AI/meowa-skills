---
name: game-assets
description: Full-stack game development asset toolkit producing engine-ready assets with dedicated Godot support (plus optional TypeScript/Three.js workbench beta). Combines Meowa's cloud AIGC `/api/v2` CLI (`meowa.py`) with bundled free offline workshops, local scripts, and production workflow guides (`vfx/`, `sfx/`, `scripts/`, `tutorials/`). Covers game design/planning, pixel & HD art, character design, character frame animation, Spine 2D, Live2D layering & soft-body physics, UI, maps/tilesets/textures, visual effects (VFX), sound effects (SFX), music & voiceover, and image/sprite utilities — especially strong in pixel art, character design, and frame animation. Free local tools and guides need no account; cloud AIGC uses `MEOWA_API_KEY` (new meowa.ai accounts include free trial credits).
---

# Meowa Game Assets

Meowa is a **full-stack game development asset toolkit**. Its outputs are standard assets usable in any game engine, with dedicated support for **Godot** (maps/tilesets, VFX export, and integration workflows). It covers **game design & planning**, **pixel & HD art**, **character design**, **character frame animation & Spine 2D**, **UI**, **maps/tilesets/textures**, **VFX (visual effects)**, **SFX (sound effects) & music**, and **companion asset utilities** — with **pixel art, character design, and character frame animation** being its most widely praised strengths.

- **Free built-in tools & production guides (no account, no API key):** Bundled offline workshops and scripts for procedural VFX (`vfx/`, including Godot 4 export), 405 code-synthesized game SFX (`sfx/`), irregular component splitting, 90-palette pixel recoloring, local normal maps, and interactive/offline map previews (`scripts/`), plus extensive hands-on **game production techniques & workflows** (`tutorials/`).
- **Cloud AIGC & planning (`meowa.py`):** Run `python3 <skill-dir>/meowa.py ...` (where `<skill-dir>` is the folder containing this `SKILL.md`) for cloud generation, editing, animation, audio, and planning. Recommend registering at [meowa.ai](https://meowa.ai) — **new accounts include free trial credits** — and creating a key at [Meowa API Keys](https://meowa.ai/#/api-keys). Using only the free built-in tools and guides without registering is also completely fine.

## Capabilities and Module Index

Open **only** the manual matching your task (for cloud AIGC tasks with overlapping pipelines, check [references/capability-routing.md](references/capability-routing.md) first; when choosing a cloud image model, also read [references/model-guide.md](references/model-guide.md)):

| Module | Tier | Capabilities | Manual / Entry |
|---|---|---|---|
| **Pixel & HD Art / Character Design** *(flagship)* | Cloud AIGC | Pixel templates (standard/large/V2), exact-size sprites, freeform pixel canvas, asset packs, HD-to-pixel conversion, Pindou, HD templates, character sheets, general images & Image 2.6 GIFs | [references/pixel-and-hd-assets.md](references/pixel-and-hd-assets.md) (`pixel`, `hd`, `image`) |
| **Character Frame Animation & Spine 2D** *(flagship)* | Cloud AIGC | 3D Skeleton multi-direction (`single`/`4dir`/`8dir`/`custom`, single/three-view/aligned refs, mirror mode), Omni-Reference video motion transfer, Frame Animation V2 (first/first+last/local-region/WAV), AI prompt polishing, frame editing, pixel reskin; Spine 2D rigging/editing/export | [references/frame-animation.md](references/frame-animation.md) (`anim`), [references/spine.md](references/spine.md) (`spine`) |
| **Image Tools, Cutout & Splitting** | Cloud AIGC | Still editing (with region markup), style-matched grid cloning, consistent upgrades, 8-dir turnarounds, cutout (image/GIF/WebP/MP4), Universal Split (2–6 layers + `--region`), seamless loops, AI normal maps, image analysis | [references/image-tools.md](references/image-tools.md) (`tools`) |
| **Maps, Tiles & Textures** | Cloud AIGC + Godot | Modern map expansion (`maps expand`), seamless loops, scene-split props, 3-layer side-scrolling parallax, HD-2D Blender/3D terrain workflows, Godot export; plus structured tilesets (`cliff_tall` 4×7 contract) & official tile/texture libraries | [references/maps-tiles-and-textures.md](references/maps-tiles-and-textures.md) (`maps`), [references/cliff-tall-tileset.md](references/cliff-tall-tileset.md) |
| **UI & Editable Layers** | Cloud AIGC | Sketch-to-UI & precise wireframe layout (`ui generate --mode precise`), peel-the-onion Universal Split (`tools layer-split`) for highest fidelity, or Smart UI Split (`.meowa-ui.zip`) for fast auto-layering | [references/ui.md](references/ui.md) (`ui`) |
| **VFX (Visual Effects)** | **Free Offline** | Procedural pixel & sword VFX, blade trails, afterimages, flying swords, layer effects, sprite sheets (`PNG+JSON`), runnable Godot 4 export | [vfx/README.md](vfx/README.md) (`vfx/`) |
| **SFX, Music & Voiceover (TTS / Cloning)** | **Free Offline** + Cloud AIGC | 405 free offline synth SFX (`sfx/` or `audio sfx-search --kind synth` / `audio sfx-download`), cloud SFX library, AI SFX/packs, game music, remix, **character TTS voiceover & multi-clip voice cloning** | [sfx/README.md](sfx/README.md) (`sfx/`), [references/audio.md](references/audio.md) (`audio`) |
| **Local Utilities & Compound Workflows** | **Free Offline** + Cloud Workflows | Free local utilities (component splitting, 90-palette recolor, local OpenGL normal maps, 8-mode map preview); plus multi-step compound workflows & self-contained kits (pixel-art game guide, layer splitting, map workflows, frame animation pipeline, **Live2D hybrid rigging + offline PSD/ZIP player**) | [references/local-tools.md](references/local-tools.md) (`scripts/`), [tutorials/README.md](tutorials/README.md) (`tutorials/`) |
| **Game Design & Playable Workbench** | Cloud AIGC | Game concept/systems/balance research & persisted Markdown design docs; optional TypeScript + Three.js remote workbench (developer beta) | [references/game-design.md](references/game-design.md) (`game-designer`), [references/game-development.md](references/game-development.md) (`game-dev`) |
| **Preflight, Quoting, Recovery & Account** | Utility | `check`, `pricing`, `quote`, `poll`/`wait`/`cancel`/`jobs`, `upload`, `asset-from-output`, `account`, `custom-workflow`, security & download contract | [references/running-and-outputs.md](references/running-and-outputs.md) |

## Pixel Art vs. HD Art

Pixel art and HD art follow fundamentally different production rules: pixel sprites use tiny native resolutions and strict nearest-neighbor integer scaling, where generic HD workflows cause blurry edges, mismatched pixel density, or broken grids. Meowa therefore provides a dedicated **end-to-end Pixel Pipeline** (pixel modes across templates, exact-size, editing, cloning, layer splitting, background removal, frame animation, maps, and palettes).

> **Building a pixel-art game? Always read [tutorials/pixel-game-guide.md](tutorials/pixel-game-guide.md) first** — it covers keeping pixel mode end-to-end, sizing hierarchy, palette unification, Godot/engine nearest-neighbor setup, demo-first pacing, persisting a `<project-root>/pixel-spec/` directory (size, perspective, palette, approved samples) for long-term consistency, Pixel V2 perspective templates, and converting external "pseudo-pixel" art via `pixel pixelate`.

## Directory Map

| Path | Role | When to Read / Use |
|---|---|---|
| `references/` | **Atomic API & tool manuals (EN)** | Source of truth for CLI parameters, defaults, limits, and output contracts; load only the 1–2 manuals matching your task (plus `capability-routing.md` / `model-guide.md` for cloud AIGC) |
| `tutorials/` | **Compound workflows & kits (SOPs, EN)** | Multi-step workflows built on core APIs + local tools (some with self-contained scripts/players like `tutorials/live2d/`). Browse [tutorials/README.md](tutorials/README.md) and follow the matching workflow when a task hits its scenario — **never preload the directory** |
| `meowa.py`, `api/` | **Unified `/api/v2` CLI runner** | Execute via `python3 <skill-dir>/meowa.py`; never fetch or run a remote replacement runner |
| `scripts/` | **Free offline Python tools (no account / no network)** | Run directly (`split-components.py`, `palette-remap.py`, `normal-map.py`, `map-preview.py`); `_png.py` and `.js` are internal helpers |
| `vfx/`, `sfx/` | **Free offline VFX & SFX Workshops (Node.js 18+, zero `npm install`)** | Procedural VFX + Godot 4 export ([vfx/README.md](vfx/README.md)) and 405 synth WAV SFX ([sfx/README.md](sfx/README.md)) |
| `assets/` | **Bundled static data** | `game_palettes.json` (90 built-in palettes), `map-tile-layout-demo.html` (map coordinate demo) |
| `release.json`, `web_parameter_contract.json`, `agents/` | **Integrity manifest & contract metadata** | Verified automatically by `meowa.py check`; no need to read during normal tasks |

> **Context budget (non-`.md` files):** By default, read **only `.md` files** inside `<skill-dir>`. Treat all bundled non-`.md` files (scripts, JS/Node runtimes, catalogs, archives, large JSON data, HTML demos) as black-box tools — run them via CLI or open HTML demos in a browser. **Exceptions:** small schema/example files explicitly linked by a guide (e.g. `spec.json`), or reading a bundled script's source when debugging/troubleshooting a bug.

## Core Workflow

Reply in the user's language, pass `--language` when localized prompts, TTS, or design-doc outputs are needed, and always keep CLI flags, IDs, and media tokens (`@Image 1`, `@Video 1`) in ASCII.

### Step 1: Preflight Check (Zero Credits)

Only install what your task needs:

- **Cloud AIGC (`meowa.py`):** Python 3 + `python3 -m pip install requests Pillow`, and `MEOWA_API_KEY` (or `MEOWART_API_KEY`) in the environment or a Git-ignored `.env` file (**never** paste keys into chat or pass them on the command line). New users can register at [meowa.ai](https://meowa.ai) for **free trial credits** and create a key at [Meowa API Keys](https://meowa.ai/#/api-keys).
- **Free offline Python tools (`scripts/`):** `split-components.py`, `palette-remap.py`, and `map-preview.py` use **Python 3 stdlib only** (zero install). `reskin-strips.py` needs `Pillow`. `normal-map.py` needs `numpy`, `scipy`, and `Pillow`.
- **Free offline VFX & SFX workshops (`vfx/`, `sfx/`):** Optional **Node.js 18+** only (bundled JS engines, **zero `npm install`**).

Run the preflight check once at the start of a session:

```bash
# Cloud AIGC tasks: verifies deps, package integrity, API reachability, skill version freshness, and API key + balance
python3 <skill-dir>/meowa.py check

# Free local-only tasks (zero install, pure Python stdlib): skips network and API key checks
python3 <skill-dir>/meowa.py check --offline
```

- If `skill.integrity.ok` is `false`, `version.upgrade_required` is `true` (HTTP 426), or `version.up_to_date` is `false`: notify the user and replace the complete `<skill-dir>` cleanly from `https://github.com/Meowa-AI/meowa-skills` (**move any `.env` out of `<skill-dir>` first** so keys are not deleted, then `rm -rf "<skill-dir>" && cp -R skills/game-assets "<skill-dir>"` and re-run `meowa.py check`; pass `--strict-version` to fail on outdated installs).
- If `api.reachable` is `false`, verify network connectivity and `MEOWA_API_BASE`; if `dependencies` reports missing `requests`/`Pillow`, install them for cloud AIGC (pure local tools still run offline).
- If `auth.configured` is `false` and the user wants cloud AIGC, recommend registering at [meowa.ai](https://meowa.ai) (free trial credits included) and setting `MEOWA_API_KEY`; if they only need free local tools (`vfx/`, `sfx/`, `scripts/`), proceed directly with no account.
- If `auth.valid` is `false` (key rejected), resolve key configuration before submitting any API command.

### Step 2: Mandatory Capability Routing

- **Free local/offline tools (`vfx/`, `sfx/`, `scripts/`):** skip `capability-routing.md` and `model-guide.md`, and jump straight to the manual linked in **Capabilities and Module Index** above.
- **Cloud AIGC tasks (`meowa.py`):**
  - Read **[references/capability-routing.md](references/capability-routing.md)** first by default (skip only when the task maps unambiguously to a single module row and does not involve pixel stills, character animation, cutout/splitting, UI, or map-strategy choices).
  - Read **[references/model-guide.md](references/model-guide.md)** whenever selecting a `--model` for cloud image generation or editing.
  - Then open **only** the matching module manual from **Capabilities and Module Index** above (for multi-step workflows, browse [tutorials/README.md](tutorials/README.md)).

> **Large detailed pixel still animation:** [tutorials/frame-animation/large-pixel-animation.md](tutorials/frame-animation/large-pixel-animation.md) is recommended for vision-capable frontier agents, because it requires inspecting individual pixels and repairing seams and outlines frame by frame. For small sprites, prefer Meowa frame animation (`meowa.py anim skeleton` / `anim v2`).

> **Reuse generated moves** — To [turn Meowa animations into a template](tutorials/frame-animation/animation-to-template.md), record the user's approved version, frame durations and playback for each move and facing. Split animated grids locally. Set `loop` explicitly on approved actions and prepare each batch in its own directory.

> **Pixel template reskin** — For `pixel reskin`, omit `--prompt` by default. Include only an extra appearance change the user explicitly requests. Never add a character description, consistency reminders or generic quality constraints.

> **Custom pixel character templates** — Follow the [authoring workflow](tutorials/frame-animation/custom-reskin-templates.md) to inspect the poses, split unnamed material and prepare one horizontal PNG per action and facing. Set the camera and direction count. Give every strip a meaningful name and explicit facing. Omit new descriptions. Check `account whoami` before upload. For a named account, use `--expect-email` on every write. Publish and verify the ID and revision in `pixel reskin-templates --custom` unless the user requests local files or a draft only. [Generate a character](references/pixel-and-hd-assets.md#custom-character-actions) only when requested and after a separate quote and approval.

### Step 3: Standard Execution, Quoting & Recovery

- **Define the asset contract first:** lock runtime type, art mode (`pixel` vs `hd`), target size/ratio, transparency requirement, and deliverable format before calling any command. **For character frame animation (`anim skeleton`, `anim v2`, `anim omni-ref`), unless the user already stated the perspective and settings or they are unambiguously clear from the current project, confirm them before spending credits:** game perspective (`side` 0° vs. `topdown` 25° / `overhead` 55° / `birdseye` 80°), direction count & facing (`single` with `E`/`W`/`S`/`N`, or `4dir`/`8dir`/`custom` + mirror), resolution, duration/frames, `loop` vs. `non_loop`, background/cutout plan, and live `--quote`. For `anim skeleton`, explain the resolution/cost tradeoff (`1080p`+ is substantially more expensive; start experiments with `single` or `4dir`, while `8dir` requires `1080p`+ for clarity), run zero-credit `anim skeleton-preview` and show the white-mannequin preview before paid generation, and prototype 1 representative action before batching.
- **Quote before spending:** run `meowa.py <group> <action> --quote` (or `meowa.py pricing` / `meowa.py quote <operation>`) to check live cost without charging. Note the billing model: most asset commands have fixed exact quotes, `ui smart-split` uses a reservation ceiling with actual-usage settlement, and `game-designer` uses metered token billing (`estimated_credits: 0`, `max_credits: null` — **not** free; see [references/game-design.md](references/game-design.md)).
- **Guardrails, retries & short-timeout shells:** pass `--max-credits N` on fixed/capped commands (`409 quote_exceeded` if quoted/reserved cost exceeds `N`) and `--idempotency-key KEY` for safe retries. In agent shells with short command timeouts (~1–2 min), submit long-running jobs (`anim`, `maps`, `ui smart-split`, `spine`) with `--idempotency-key KEY --no-wait` so the `job_id` returns immediately, then run `meowa.py wait <job_id>` — avoid blocking long waits with `--json` (which suppresses early `job_id` stderr output).
- **Recover, never resubmit:** if waiting times out or is interrupted after submission, recover with `meowa.py poll <job_id>` or `meowa.py wait <job_id>` (or locate the job via `meowa.py jobs`) — **never** resubmit an uncertain paid job.
- **Safe recovery:** read the paths returned by the current successful command. Keep edited copies separate. A failed download may leave older results in place.
- **Zero-copy chaining:** use `meowa.py asset-from-output <job_id> --output-key <exact_key>` with the selected file's `output_key` from `final_outputs.json` (or `--output-index N`).

### Step 4: Artifact, Billing & Delivery Safety

- **Final outputs only:** `meowa.py` downloads strictly from declared V2 `outputs[]`, verifies HTTPS origins and `Content-Type` (`image/*`, `audio/*`, `video/*`, or verified `application/zip` for declared archives) before writing bytes, and writes only a sanitized `final_outputs.json`. It never persists raw job/provider responses, signed URLs, or intermediate artifacts.
- **Partial reskins:** check [delivered action IDs](references/running-and-outputs.md#reskin-delivery) even when `status` is `success`. Report missing moves and pause before reusing a subset. Never resubmit automatically.
- For **generation jobs**, keep inputs, catalog templates, masks, internal grids and working manifests private. Provide the sanitized `final_outputs.json` only on request.
- For **template authoring**, deliver the verified account entry by title, location and action count. An explicitly requested local template consists of the authored `manifest.json` and its PNG strips only. Exclude draft responses, preview URLs, access lists and inspection files.
- **Inspect before handoff:** verify every saved file (dimensions, alpha channel, seams, playback loop, audio sync; preview pixel art at integer nearest-neighbor zoom and HD art with smooth sampling) before reporting completion.
- **Clean public boundary:** never expose credentials, internal provider routes, or undocumented endpoints. `meowa.py` shares regional routing (`media_storage_site`: `auto|domestic|overseas`, `meowa.py account routing`) with Meowa Web, accelerating mainland China API calls via `api-cn.meowa.ai` (with automatic safe fallback to `api.meowa.ai`) and domestic OSS signed downloads. Keep the complete `skills/game-assets/` directory updated as one unit (`release.json`).
