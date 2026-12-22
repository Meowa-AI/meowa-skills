# Meowa Game Assets Skill

[English](README.md) · **简体中文** · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md) · [Tiếng Việt](README.vi.md)

一套面向任意游戏引擎的**全栈游戏开发素材工具箱**，产出标准通用游戏素材，并提供 **Godot** 专项支持（地图/地块集、特效导出与引擎集成工作流）。覆盖**游戏策划与设计**、**像素与高清美术**、**角色设计**、**角色帧动画、Spine 2D 与 Live2D**、**UI**、**地图/地块集/纹理**、**特效（VFX）**、**音效（SFX）、音乐与配音**及**配套素材工具**——其中**像素美术、角色设计与角色帧动画**最受开发者好评。

- **免费内置工具与实战指南（无需账号、无需 API Key）：** 内置程序化特效工坊（`vfx/`，支持 Godot 4 导出）、405 个代码合成游戏音效（`sfx/`）、不规则组件拆分、90 套调色盘像素换色、本地法线贴图与离线地图预览（`scripts/`）、自包含的 **Live2D 混合分件与软体物理工具箱**（`tutorials/live2d/`，支持离线交互预览、分层 PSD 导出与便携 ZIP 导出），以及英文版**游戏制作技法与端到端工作流指南**（`tutorials/`：像素游戏指南、角色设计、帧动画与后处理、高清转像素、图层拆分、地图美化与引擎集成）。
- **云端 AIGC 与策划（`/api/v2` CLI `meowa.py`）：** 前往 [meowa.ai](https://meowa.ai) 注册——**新账号赠送免费试用积分**——并在 [Meowa API Keys](https://meowa.ai/#/api-keys) 创建密钥。如果只使用免费内置工具和指南，无需注册账号。

## 目录结构

```text
skills/game-assets/
├── SKILL.md                       # 入口：能力总览、目录索引、运行前自检与路由流程
├── meowa.py                       # 统一 /api/v2 CLI（含零积分 `check` 运行前自检）
├── api/                           # 模块化 /api/v2 领域处理器与安全下载/客户端层
├── references/                    # 原子 API 与工具手册（云端 AIGC 优先看 capability-routing.md 与 model-guide.md）
├── tutorials/                     # 英文端到端工作流与自包含套件（入口见 tutorials/README.md）
├── scripts/                       # 免费离线 Python 工具（免账号）：split-components、palette-remap、normal-map、map-preview、reskin-strips
├── vfx/                           # 免费离线特效工坊（Node.js 18+，无需 npm install，支持 Godot 4 导出）
├── sfx/                           # 免费离线音效工坊（405 个合成音效，Node.js 18+，无需 npm install）
├── assets/                        # 内置静态数据（90 套游戏调色盘、地图排布演示）
├── agents/openai.yaml             # Agent 接口元数据
├── web_parameter_contract.json    # Web <-> V2 <-> CLI 参数一致契约
└── release.json                   # 全树 SHA-256 完整性清单（artifact_policy_version: 2）
```

### 上下文预算与维护

Agent 遵循 [SKILL.md](skills/game-assets/SKILL.md) 中的非 `.md` 文件上下文预算规则（通过 CLI 执行内置脚本/运行时，用浏览器打开 HTML 演示页；仅在必要时阅读教程显式链接的小型 Schema 文件或排查脚本源码）。`skills/game-assets/` 内部统一以英文维护；新增工作流、翻译文档或发版请参见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [GLOSSARY.md](GLOSSARY.md)。

## 安装与更新

```bash
git clone https://github.com/Meowa-AI/meowa-skills.git
cd meowa-skills

mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
cp -R skills/game-assets/. "${CODEX_HOME:-$HOME/.codex}/skills/game-assets/"
```

**依赖说明（按需安装）：**

- **云端 AIGC CLI（`meowa.py`）：** Python 3 + `python3 -m pip install requests Pillow`
- **免费 Python 工具（`scripts/`）：** `split-components.py`、`palette-remap.py`、`map-preview.py` 仅依赖 **Python 3 标准库**（无需安装任何包）；`normal-map.py` 需要 `numpy`、`scipy`、`Pillow`
- **免费离线特效与音效工坊（`vfx/`、`sfx/`）：** 仅需可选的 **Node.js 18+**（内置打包 JS 引擎，**无需 `npm install`**）

更新已有安装时，请整体替换完整的 `skills/game-assets/` 目录（不要只复制单个文件或直接覆盖旧目录，否则会残留已重命名的旧文档；请将 `.env` 保存在技能目录之外）：

```bash
git pull --ff-only
DEST="${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
rm -rf "$DEST" && cp -R skills/game-assets "$DEST"
python3 "$DEST/meowa.py" check
```

## 鉴权与运行前自检

使用云端 AIGC 工作流时，先在 [meowa.ai](https://meowa.ai) 注册（**含免费试用积分**）并在 [Meowa API Keys](https://meowa.ai/#/api-keys) 创建 API Key：

```bash
export MEOWA_API_KEY="ma_live_xxxxxxxxxxxxxxxxxxxx"
# （同样支持 MEOWART_API_KEY）
```

也可将 `MEOWA_API_KEY="ma_live_..."` 写入已被 Git 忽略的 `.env` 文件。切勿在聊天中粘贴密钥或将其作为命令行参数传入。（仅使用 `scripts/`、`vfx/`、`sfx/` 免费本地工具时可跳过本步。）

执行零积分运行前自检，校验依赖、包完整性、API 连通性、Skill 版本是否最新以及 API Key 有效性：

```bash
# 云端 AIGC 环境自检
python3 skills/game-assets/meowa.py check

# 纯本地免费工具自检（免账号、无需联网）
python3 skills/game-assets/meowa.py check --offline
```

## 快速上手

```bash
# 免费离线工具（无需 API Key）
node skills/game-assets/sfx/cli.mjs render pf_coin --out ./outputs/coin.wav
node skills/game-assets/vfx/cli.cjs render ice/frost-nova --out ./outputs/frost --godot

# 通过 /api/v2 调用云端 AIGC
python3 skills/game-assets/meowa.py check
python3 skills/game-assets/meowa.py pricing
python3 skills/game-assets/meowa.py pixel templates

python3 skills/game-assets/meowa.py pixel template-generate \
  --template <preset_id> \
  --prompt "A readable pixel-art forest potion icon" \
  --aspect-ratio 1:1 \
  --output-dir ./outputs/forest-potion
```

每次任务完成后，仅在 `--output-dir` 下保存经过校验的声明最终产物和脱敏后的 `final_outputs.json` 清单。运行器会拒绝非 HTTPS 下载、在跨域重定向时剥离凭据、写入前校验 `Content-Type`，且绝不落盘原始任务/供应商响应或签名 URL。

[制作自定义像素角色换皮模板](skills/game-assets/tutorials/frame-animation/custom-reskin-templates.md)。可以直接把未分组、未命名的素材交给 Agent。它会按动作和朝向拆分并命名帧条，填写模板视角和方向数。用 `reskin-strips.py` 和 Pillow 可在本地整理素材。运行 `python3 skills/game-assets/meowa.py pixel reskin-templates --custom` 可查看已发布且有权使用的模板。

[把审核通过的 Meowa 帧动画做成模板](skills/game-assets/tutorials/frame-animation/animation-to-template.md)。你可以为每个动作和朝向挑选版本。Agent 会拆分多方向动图，只用你选定的版本制作模板，供其他角色换皮使用。

## 离线验证测试

```bash
python3 -m pytest -q tests/
```

运行前自检、目录职责、能力路由与操作规范详见 [SKILL.md](skills/game-assets/SKILL.md)。本仓库采用 [MIT 许可证](LICENSE)。
