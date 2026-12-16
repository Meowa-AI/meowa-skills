# Meowa Game Assets Skill Maintenance Guide

本指南约束 `skills/game-assets/` 内部的分层边界、复合功能写法与改动同步清单，避免结构发散或漏改。

## 1. 两层边界：基础原语 vs 复合功能

| 层级 | 目录 | 职责与判定标准 |
|---|---|---|
| **基础原语层** | `meowa.py`、`api/`、`references/`（EN）、`scripts/`、`vfx/`、`sfx/`、`assets/` | 离开任何复合场景也能独立使用的原子能力。`references/` 是 CLI 参数、默认值、限制与输出格式契约（如 `cliff-tall-tileset.md`）的唯一真相源。 |
| **复合功能层** | `tutorials/`（多为 ZH） | 串联多个原语、包含判断与验收闭环的端到端工作流与自包含套件（SOP）。**一个顶层目录对应一个完整用户目标**（如 `frame-animation/`、`live2d/`、`maps/`、`layer-split/`）。 |

## 2. 复合功能的轻量渐进规范

保持最轻量，不引入繁重模板：

- **轻量配方**：单 `.md` 起步（例如 `tutorials/maps/map-beautification-and-asset-consistency.md`）。
- **重型套件（Kit）**：当复合功能自带脚本、播放器、门禁或示例页时，原地升级为同名目录：
  ```text
  tutorials/<feature>/
  ├── README.md      # 唯一入口
  ├── references/    # 该功能专属数据契约 / Schema（可选）
  ├── scripts/       # 本地确定性工具、播放器、QA 门禁（不联网、不碰 API Key）
  └── examples/      # 离线样例与演示页（用于交付验收或直观体验，保留在包内）
  ```
- **极简开头边界**：每篇顶层复合教程开头用 1 段简洁提示交代「适用/不适用、串联的核心原语、最终交付物」；参数细节直接链回 `references/`，不反复抄写。
- **非 `.md` 文件读取原则**：遵循 `skills/game-assets/SKILL.md` 的 Context budget 通则，不在各教程里重复贴大文件黑名单。
- **可选外部依赖**：如 `playwright-core` 等第三方包，一律指引安装到技能目录外（例如 `~/.cache/meowa-*`），禁止在 `skills/game-assets/` 内生成 `node_modules/`。

## 3. 改动同步清单

| 改动类型 | 必须同步的位置 |
|---|---|
| **新增 / 移动 `tutorials/` 复合功能** | 1. 放入对应领域目录（避免同一目标分散在多个目录）<br>2. 更新 `skills/game-assets/tutorials/README.md`（每个功能仅列一次）<br>3. 仅当引入全新**大类领域**时，更新 `SKILL.md` frontmatter `description` 总类词表（总长 ≤1024 字符）与模块索引<br>4. 若影响基础 API 选型消歧，在 `references/capability-routing.md` 补 1 行指针<br>5. 若增删文件，同步更新 `tests/test_review_r2_fixes.py` 中的文件总数与路径断言<br>6. 重算 `skills/game-assets/release.json` |
| **新增 / 修改 `references/*.md` 或 CLI 参数** | 1. 同步 `meowa.py` / `api/*.py`、`web_parameter_contract.json` 与对应 `references/*.md`<br>2. 确保每个 `references/*.md` 都在 `SKILL.md` 模块索引中有链接<br>3. 若增删文件，同步更新 `tests/test_review_r2_fixes.py` 中的文件总数断言<br>4. 重算 `skills/game-assets/release.json` |
| **对外发版与版本号同步（严格按顺序）** | **1. 先更新版本号（4 处保持一致）**：<br>&nbsp;&nbsp;- `meowa-skills/skills/game-assets/api/client.py` (`MEOWA_CLI_VERSION`)<br>&nbsp;&nbsp;- 主仓 `app/core/config.py` (`GAME_ASSETS_LATEST_VERSION`)<br>&nbsp;&nbsp;- 主仓 `app/api/routes/agent_skills.py` (`GAME_ASSETS_SKILL_DOC_VERSION`)<br>&nbsp;&nbsp;- `meowa-skills/skills/game-assets/release.json` (`version`，下一步一起写入)<br>**2. 再重算 `release.json` 的全树 SHA-256**（否则改 `api/client.py` 会使清单摘要失效；注意主仓后端打包会严格校验 `release.json`，本地修改 `skills/game-assets/` 后也需重算再提交远端任务）<br>**3. 提交发布顺序**：先合并并推送 `meowa-skills` 到 `origin/main`，再在主仓提交子模块指针与后端版本号（对应主仓门禁 `scripts/check_meowa_skills_main.py`） |

### 重算 `release.json` 命令（在 `meowa-skills/` 根目录执行）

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

## 4. 验证命令

```bash
# 1) 公开 Skill 仓库离线全量测试（链接、锚点、CLI 命令、Live2D、release.json 完整性）
python3 -m pytest -q tests/

# 2) 主仓联调与打包回归（在 meowart-server 仓库根执行）
PYTHONPATH=. .venv/bin/pytest -q \
  tests/test_game_assets_skill_version.py \
  tests/test_codex_skill_bundles.py \
  tests/test_game_assets_web_parameter_parity.py \
  tests/test_game_assets_skill_download_security.py
```
