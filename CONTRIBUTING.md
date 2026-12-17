# Meowa Game Assets Skill Maintenance Guide

This guide defines the language policy, layering boundaries, compound-workflow structure, and change sync checklist for `skills/game-assets/`.

## 1. Language & Terminology Policy

- **English-only skill bundle:** All files inside `skills/game-assets/` (`SKILL.md`, `references/`, `tutorials/`, `vfx/`, `sfx/`) are maintained in concise, accurate **English** as the single source of truth for agents.
- **Drafting from Chinese notes:** Contributors may write drafts or design notes in Chinese and have an agent translate and tighten them into English using [GLOSSARY.md](GLOSSARY.md) — preserving exact ASCII CLI flags, paths, and `@Image 1` / `@Video 1` tokens with zero bloat.
- **Multilingual READMEs stay at repo root:** Human-facing 5-locale entrypoints (`README.md`, `README.zh-CN.md`, `README.zh-TW.md`, `README.ja.md`, `README.vi.md`) and [GLOSSARY.md](GLOSSARY.md) live outside `skills/game-assets/` so they never consume agent skill context.

## 2. Two-Layer Architecture: Atomic Primitives vs. Compound Workflows

| Layer | Paths | Scope & Ownership |
|---|---|---|
| **Atomic Primitives** | `meowa.py`, `api/`, `references/`, `scripts/`, `vfx/`, `sfx/`, `assets/` | Standalone capabilities usable independently of any workflow. `references/` is the single source of truth for CLI flags, defaults, limits, and output contracts (such as `cliff-tall-tileset.md`). |
| **Compound Workflows** | `tutorials/` | End-to-end SOPs and self-contained kits chaining multiple primitives with decision gates and verification loops. **One top-level directory per user goal** (e.g., `frame-animation/`, `live2d/`, `maps/`, `layer-split/`). |

## 3. Progressive Structure for Compound Workflows

Keep workflows as lightweight as possible — avoid heavy boilerplate:

- **Lightweight recipe:** Start as a single `.md` file (e.g., `tutorials/maps/map-beautification-and-asset-consistency.md`).
- **Full kit:** Promote in-place to a directory only when a workflow ships local scripts, players, QA gates, or offline demos:
  ```text
  tutorials/<feature>/
  ├── README.md      # Single entrypoint
  ├── references/    # Feature-specific data contracts / schemas (optional)
  ├── scripts/       # Local deterministic tools, players, QA gates (offline, no API key)
  └── examples/      # Offline samples & demo pages (kept in bundle for verification/preview)
  ```
- **Minimal opening header:** Start each top-level workflow with one short paragraph stating when to use / skip it, the chained primitives, and the final deliverables. Link back to `references/` for flag details instead of copying parameter tables.
- **Non-`.md` context budget:** Follow the shared context-budget rule in [SKILL.md](skills/game-assets/SKILL.md) rather than repeating large-file blacklists in individual tutorials.
- **Optional third-party packages:** Instruct installing optional tools (such as `playwright-core`) outside the skill directory (e.g., `~/.cache/meowa-*`). Never create `node_modules/` inside `skills/game-assets/`.

## 4. Change Sync Checklist

| Change Type | Required Sync Steps |
|---|---|
| **Add / move a `tutorials/` workflow** | 1. Place in the matching domain directory (do not split one user goal across directories)<br>2. Update `skills/game-assets/tutorials/README.md` (list each workflow once)<br>3. Update `SKILL.md` frontmatter `description` (≤1024 chars total) and module index only when adding a new top-level domain<br>4. Add a one-line pointer in `references/capability-routing.md` if it affects API routing disambiguation<br>5. Update file-count and path assertions in `tests/test_review_r2_fixes.py` when adding or removing files<br>6. Recompute `skills/game-assets/release.json` |
| **Add / update `references/*.md` or CLI flags** | 1. Sync `meowa.py` / `api/*.py`, `web_parameter_contract.json`, and the matching `references/*.md`<br>2. Ensure every `references/*.md` is linked from the `SKILL.md` module index<br>3. Update file-count assertions in `tests/test_review_r2_fixes.py` when adding or removing files<br>4. Recompute `skills/game-assets/release.json` |
| **Update root `README.md`** | Sync `README.zh-CN.md`, `README.zh-TW.md`, `README.ja.md`, and `README.vi.md` per [GLOSSARY.md](GLOSSARY.md) (`release.json` is unaffected since root docs live outside `skills/game-assets/`) |
| **Public release & version bump (strict order)** | **1. Bump version in all 4 places:**<br>&nbsp;&nbsp;- `meowa-skills/skills/game-assets/api/client.py` (`MEOWA_CLI_VERSION`)<br>&nbsp;&nbsp;- Main repo `app/core/config.py` (`GAME_ASSETS_LATEST_VERSION`)<br>&nbsp;&nbsp;- Main repo `app/api/routes/agent_skills.py` (`GAME_ASSETS_SKILL_DOC_VERSION`)<br>&nbsp;&nbsp;- `meowa-skills/skills/game-assets/release.json` (`version`, written in step 2)<br>**2. Recompute full-tree SHA-256 in `release.json`** *after* editing `api/client.py` (otherwise the manifest digest mismatches; backend packaging strictly validates `release.json`, so recompute after local edits before submitting remote jobs too)<br>**3. Publish order:** merge and push `meowa-skills` to `origin/main` first, then commit the submodule pointer and backend version bump in the main repo (enforced by `scripts/check_meowa_skills_main.py`) |

### Recompute `release.json` (run from `meowa-skills/` root)

```bash
python3 - <<'PY'
import hashlib, json, re
from pathlib import Path

skill_dir = Path("skills/game-assets")
m = re.search(r'^MEOWA_CLI_VERSION\s*=\s*"([^"]+)"', (skill_dir / "api/client.py").read_text(encoding="utf-8"), re.M)
assert m, "MEOWA_CLI_VERSION not found"
files = {
    p.relative_to(skill_dir).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
    for p in sorted(skill_dir.rglob("*"), key=lambda x: x.relative_to(skill_dir).as_posix())
    if p.is_file()
    and "__pycache__" not in p.parts
    and "node_modules" not in p.parts
    and p.name not in {"release.json", ".DS_Store"}
    and p.suffix != ".pyc"
}
manifest = {"version": m.group(1), "artifact_policy_version": 2, "runner": "meowa.py", "files": files}
(skill_dir / "release.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"Updated release.json ({manifest['version']}, {len(files)} files)")
PY
```

## 5. Verification Commands

```bash
# 1) Public skill repo offline test suite (links, anchors, CLI commands, Live2D, release.json integrity)
python3 -m pytest -q tests/

# 2) Main repo integration & bundle regression suite (run from meowart-server root)
PYTHONPATH=. .venv/bin/pytest -q \
  tests/test_game_assets_skill_version.py \
  tests/test_codex_skill_bundles.py \
  tests/test_game_assets_web_parameter_parity.py \
  tests/test_game_assets_skill_download_security.py
```
