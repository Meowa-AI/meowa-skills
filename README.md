# Meowa Game Assets Skill

**English** · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [Tiếng Việt](README.vi.md)

A **full-stack game development asset toolkit** producing standard assets for any game engine, with dedicated **Godot** support (maps/tilesets, VFX export, and integration workflows). Covers **game design & planning**, **pixel & HD art**, **character design**, **character frame animation, Spine 2D & Live2D**, **UI**, **maps/tilesets/textures**, **VFX**, **SFX, music & voiceover**, and **companion asset utilities** — with **pixel art, character design, and character frame animation** as its flagship strengths.

- **Free built-in tools & production guides (no account, no API key):** Bundled procedural VFX Workshop (`vfx/`, with Godot 4 export), 405 code-synthesized game SFX (`sfx/`), irregular component splitting, 90-palette pixel recoloring, local normal maps, offline map previews (`scripts/`), a self-contained **Live2D hybrid layering & soft-body physics toolkit** (`tutorials/live2d/`, with offline interactive preview, layered PSD export, and portable ZIP export), and **English production workflow guides** (`tutorials/`: pixel-art game guide, character design, frame animation & post-processing, HD-to-pixel, layer splitting, map beautification, and engine integration).
- **Cloud AIGC & planning (`/api/v2` CLI `meowa.py`):** Sign up at [meowa.ai](https://meowa.ai) — **new accounts include free trial credits** — and create an API key at [Meowa API Keys](https://meowa.ai/#/api-keys). No account is required if you only use the free built-in tools and guides.

## Layout

```text
skills/game-assets/
├── SKILL.md                       # Entrypoint: capability overview, directory map, preflight & routing flow
├── meowa.py                       # Unified /api/v2 CLI (including zero-credit `check` preflight)
├── api/                           # Modular /api/v2 domain handlers & hardened download/client layer
├── references/                    # Atomic API & tool manuals (start at capability-routing.md & model-guide.md)
├── tutorials/                     # English end-to-end production workflows & kits (start at tutorials/README.md)
├── scripts/                       # Free offline Python tools (no account): split-components, palette-remap, normal-map, map-preview, reskin-strips
├── vfx/                           # Free offline VFX Workshop (Node.js 18+, zero npm install, Godot 4 export)
├── sfx/                           # Free offline SFX Workshop (405 synthesized SFX, Node.js 18+, zero npm install)
├── assets/                        # Bundled static data (90 game palettes, map layout demo)
├── agents/openai.yaml             # Agent interface metadata
├── web_parameter_contract.json    # Web <-> V2 <-> CLI parameter parity contract
└── release.json                   # Full-tree SHA-256 integrity manifest (artifact_policy_version: 2)
```

### Context Budget & Maintenance

Agents follow the non-`.md` context budget rule in [SKILL.md](skills/game-assets/SKILL.md) (run bundled scripts/runtimes via CLI and open HTML demos in a browser; read small linked schema files or debug script sources only when needed). For maintainers adding workflows, translating docs, or cutting releases, see [CONTRIBUTING.md](CONTRIBUTING.md) and [GLOSSARY.md](GLOSSARY.md).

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

To update an existing installation, replace the full `skills/game-assets/` directory cleanly (never copy a single file or overlay onto an older folder, which leaves stale files behind; keep any `.env` outside the skill folder):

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

Or store `MEOWA_API_KEY="ma_live_..."` in a Git-ignored `.env` file. Never paste keys into chat or pass them on the command line. Skip this step if you only use the free local tools in `scripts/`, `vfx/`, and `sfx/`.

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

Each completed job saves only validated declared final outputs and a sanitized `final_outputs.json` manifest under `--output-dir`. The runner rejects non-HTTPS downloads, strips credentials on cross-origin redirects, validates `Content-Type` before writing bytes, and never persists raw job/provider responses or signed URLs.

[Create a custom pixel character template](skills/game-assets/tutorials/frame-animation/custom-reskin-templates.md). Ask your agent to group unlabeled frames by action and facing, name each strip and set the camera and direction count. Prepare locally with `reskin-strips.py` and Pillow. To reuse a published template, run `python3 skills/game-assets/meowa.py pixel reskin-templates --custom`.

[Turn approved Meowa animations into a template](skills/game-assets/tutorials/frame-animation/animation-to-template.md). Pick a version for each move and facing. Your agent separates multi-direction clips and uses only your selections to build a template for other characters.

## Offline Verification Tests

```bash
python3 -m pytest -q tests/
```

See [SKILL.md](skills/game-assets/SKILL.md) for preflight, directory roles, routing, and operating rules. Licensed under the [MIT License](LICENSE).
