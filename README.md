# Meowa Game Assets Skill

A production-oriented skill for planning games and creating, editing, animating, and preparing game art and audio with Meowa via the unified `/api/v2` CLI (`meowa.py`) and bundled offline tools.

It covers Game Designer planning, pixel and HD assets, freeform general image & Image 2.6 GIF generation, multi-view and Spine 2D characters, UI sheets and Smart UI Split, image analysis, image and animated-frame editing, normal maps, local VFX/SFX workshops, Pindou bead art, seamless textures, terrain tilesets, isometric/hex/side-scrolling maps, coordinate map expansion, sound effects, game music, music remix, and TTS / voice cloning.

## Design

- `skills/game-assets/SKILL.md` — concise entrypoint, routing table, and non-negotiable safety rules.
- `skills/game-assets/meowa.py` + `skills/game-assets/api/` — modular `/api/v2` CLI with unified parameters, transparent asset upload (`/api/v2/assets`), pre-flight `--quote`, `--max-credits`, `--idempotency-key`, `--no-wait`, unified `poll`/`wait`/`cancel`/`jobs`, and hardened final-output-only downloads.
- `skills/game-assets/references/` — one focused reference per capability family.
- `skills/game-assets/scripts/`, `sfx/`, `vfx/` — offline local tools (no API key required).
- `skills/game-assets/release.json` — full-tree SHA-256 integrity manifest (`artifact_policy_version: 2`).

## Install & Update

The local [VFX Workshop](skills/game-assets/vfx/README.md) and [SFX Workshop](skills/game-assets/sfx/README.md) require Node.js 18+.

```bash
git clone https://github.com/Meowa-AI/meowa-skills.git
cd meowa-skills

mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
cp -R skills/game-assets/. "${CODEX_HOME:-$HOME/.codex}/skills/game-assets/"
python3 -m pip install requests Pillow
```

To update an existing installation, replace the complete `skills/game-assets/` directory (never copy only one file):

```bash
git pull --ff-only
cp -R skills/game-assets/. "${CODEX_HOME:-$HOME/.codex}/skills/game-assets/"
python3 "${CODEX_HOME:-$HOME/.codex}/skills/game-assets/meowa.py" --version
```

## Authentication

Create an account key at [Meowa API Keys](https://meowa.ai/#/api-keys) and store it locally:

```bash
export MEOWA_API_KEY="ma_live_xxxxxxxxxxxxxxxxxxxx"
# (MEOWART_API_KEY is also accepted)
```

Or place `MEOWA_API_KEY="ma_live_..."` in a Git-ignored `.env` file. Never paste keys into chat or pass them on the command line.

## Quickstart

```bash
python3 skills/game-assets/meowa.py --help
python3 skills/game-assets/meowa.py --version
python3 skills/game-assets/meowa.py account credits
python3 skills/game-assets/meowa.py pixel templates

python3 skills/game-assets/meowa.py pixel template-generate \
  --template <preset_id> \
  --prompt "A readable pixel-art forest potion icon" \
  --aspect-ratio 1:1 \
  --output-dir ./outputs/forest-potion
```

Each completed job saves only validated declared final outputs and a sanitized `final_outputs.json` manifest beneath `--output-dir`. The runner rejects non-HTTPS downloads, strips credentials on cross-origin redirects, checks `Content-Type` before writing bytes, and never persists raw job/provider responses or signed URLs.

## Offline Verification Tests

```bash
python3 -m pytest -q tests/
```

## Repository Layout

```text
skills/game-assets/
├── SKILL.md
├── meowa.py
├── release.json
├── web_parameter_contract.json
├── agents/openai.yaml
├── api/
│   ├── client.py
│   ├── download.py
│   ├── images.py
│   ├── tools.py
│   ├── ui.py
│   ├── maps.py
│   ├── animations.py
│   ├── spine.py
│   ├── audio.py
│   └── workspace.py
├── assets/
├── references/
├── scripts/
├── sfx/
├── tutorials/
└── vfx/
```

See [SKILL.md](skills/game-assets/SKILL.md) for routing and operating rules.
