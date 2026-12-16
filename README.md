# Meowa Game Assets Skill

A **full-stack game development asset toolkit** producing standard assets usable in any game engine, with dedicated support for **Godot** (maps/tilesets, VFX export, and integration workflows). Covers **game design & planning**, **pixel & HD art**, **character design**, **character frame animation & Spine 2D**, **UI**, **maps/tilesets/textures**, **VFX (visual effects)**, **SFX (sound effects) & music**, and **companion asset toolkits** — with **pixel art, character design, and character frame animation** being its most widely praised strengths.

- **Free built-in tools & production guides (no account / no API key needed):** Bundled procedural VFX Workshop (`vfx/`, including Godot 4 export), 405 code-synthesized game SFX (`sfx/`), irregular component splitting, 90-palette pixel recoloring, local normal maps, interactive/offline map previews (`scripts/`), and a self-contained **Live2D hybrid layering & soft-body physics toolkit** (`tutorials/live2d/`, including offline interactive preview, layered PSD export, and portable ZIP export), plus rich built-in **game production techniques & workflow tutorials** (`tutorials/`: character design, frame animation, post-processing, HD-to-pixel, tileset assembly, and engine integration).
- **Cloud AIGC & planning (`/api/v2` CLI `meowa.py`):** Sign up at [meowa.ai](https://meowa.ai) — **new accounts include free trial credits** — and create an API key at [Meowa API Keys](https://meowa.ai/#/api-keys). If you only want the free built-in tools and production guides, no registration is required.

## Layout

```text
skills/game-assets/
├── SKILL.md                       # Entrypoint: capability overview, directory map, preflight & routing flow
├── meowa.py                       # Unified /api/v2 CLI (including zero-credit `check` preflight)
├── api/                           # Modular /api/v2 domain handlers & hardened download/client layer
├── references/                    # Feature manuals (for cloud AIGC, start at capability-routing.md & model-guide.md)
├── tutorials/                     # End-to-end production workflows & worked examples (start at tutorials/README.md)
├── scripts/                       # Free offline Python tools (no account): split-components, palette-remap, normal-map, map-preview
├── vfx/                           # Free offline VFX Workshop (Node.js 18+, zero npm install, Godot 4 export)
├── sfx/                           # Free offline SFX Workshop (405 synthesized SFX, Node.js 18+, zero npm install)
├── assets/                        # Bundled static data (90 game palettes, map layout demo)
├── agents/openai.yaml             # Agent interface metadata
├── web_parameter_contract.json    # Web <-> V2 <-> CLI parameter parity contract
└── release.json                   # Full-tree SHA-256 integrity manifest (artifact_policy_version: 2)
```

### Large Bundled Files (Do Not Read Unless Needed)

Several bundled runtimes, catalogs, and standalone demo files are large and meant to be **executed via CLI or opened in a browser**, not read into an agent's context window. **Skip them completely unless you are working on that specific feature:**

- **`vfx/cli.cjs` (~1.6 MiB) & `vfx/godot-sources.zip` (~1.1 MiB)**: Pre-bundled VFX Workshop runtime and Godot project archive — run `node skills/game-assets/vfx/cli.cjs` via [vfx/README.md](skills/game-assets/vfx/README.md); never read the bundle source.
- **`sfx/catalog.json` (~208 KiB) & `sfx/engines/`**: 405-sound synth catalog and engines — query via `meowa.py audio sfx-search --kind synth` or `node skills/game-assets/sfx/cli.mjs`; never read the full catalog.
- **`tutorials/live2d/` (`examples/hybrid_showcase/preview.html` ~202 KiB, `scripts/player/*.js` ~155 KiB, `scripts/check_rig.py` ~45 KiB)**: Self-contained Live2D toolkit — **do not read anything under `tutorials/live2d/` unless doing a Live2D task**; even during Live2D tasks, invoke the scripts via CLI (`build_preview.py`, `check_rig.py`) and open `preview.html` in a browser instead of reading their source or HTML.
- **`web_parameter_contract.json` (~94 KiB), `assets/game_palettes.json` (~75 KiB), `assets/map-tile-layout-demo.html` (~66 KiB)**: Internal metadata/data/demo files — query palettes via `scripts/palette-remap.py --list-palettes` and open HTML demos in a browser.

## Install & Update

```bash
git clone https://github.com/Meowa-AI/meowa-skills.git
cd meowa-skills

mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
cp -R skills/game-assets/. "${CODEX_HOME:-$HOME/.codex}/skills/game-assets/"
```

**Dependencies (install only what you use):**

- **Cloud AIGC CLI (`meowa.py`):** Python 3 + `python3 -m pip install requests Pillow`
- **Free Python utilities (`scripts/`):** `split-components.py`, `palette-remap.py`, and `map-preview.py` use **Python 3 stdlib only** (nothing to install); `normal-map.py` requires `numpy`, `scipy`, and `Pillow`
- **Free offline VFX & SFX workshops (`vfx/`, `sfx/`):** Optional **Node.js 18+** only (pre-bundled JS engines, **zero `npm install`**)

To update an existing installation, replace the complete `skills/game-assets/` directory cleanly (never copy only one file or overlay onto an older folder, which leaves stale renamed docs behind; store any `.env` outside the skill folder):

```bash
git pull --ff-only
DEST="${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
rm -rf "$DEST" && cp -R skills/game-assets "$DEST"
python3 "$DEST/meowa.py" check
```

## Authentication & Preflight

For cloud AIGC workflows, register at [meowa.ai](https://meowa.ai) (**free trial credits included**) and create an API key at [Meowa API Keys](https://meowa.ai/#/api-keys):

```bash
export MEOWA_API_KEY="ma_live_xxxxxxxxxxxxxxxxxxxx"
# (MEOWART_API_KEY is also accepted)
```

Or place `MEOWA_API_KEY="ma_live_..."` in a Git-ignored `.env` file. Never paste keys into chat or pass them on the command line. (Skip this step if you only use the free local tools in `scripts/`, `vfx/`, and `sfx/`.)

Run the zero-credit preflight check to verify dependencies, package integrity, API reachability, skill version freshness, and API key validity:

```bash
# Cloud AIGC setup check
python3 skills/game-assets/meowa.py check

# Free local-only setup check (no account / no network)
python3 skills/game-assets/meowa.py check --offline
```

## Quickstart

```bash
# Free offline tools (no API key needed)
node skills/game-assets/sfx/cli.mjs render pf_coin --out ./outputs/coin.wav
node skills/game-assets/vfx/cli.cjs render ice/frost-nova --out ./outputs/frost --godot

# Cloud AIGC via /api/v2
python3 skills/game-assets/meowa.py check
python3 skills/game-assets/meowa.py pricing
python3 skills/game-assets/meowa.py pixel templates

python3 skills/game-assets/meowa.py pixel template-generate \
  --template <preset_id> \
  --prompt "A readable pixel-art forest potion icon" \
  --aspect-ratio 1:1 \
  --output-dir ./outputs/forest-potion
```

Each completed job saves only validated declared final outputs and a sanitized `final_outputs.json` manifest beneath `--output-dir`. The runner rejects non-HTTPS downloads, strips credentials on cross-origin redirects, validates `Content-Type` before writing bytes, and never persists raw job/provider responses or signed URLs.

## Offline Verification Tests

```bash
python3 -m pytest -q tests/
```

See [SKILL.md](skills/game-assets/SKILL.md) for preflight, directory roles, routing, and operating rules.
