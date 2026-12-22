# Meowa Game Assets Skill

[English](README.md) · [简体中文](README.zh-CN.md) · **繁體中文** · [日本語](README.ja.md) · [Tiếng Việt](README.vi.md)

一套適用任何遊戲引擎的**全端遊戲開發素材工具組**，產出標準通用遊戲素材，並提供 **Godot** 專屬支援（地圖／圖塊集、特效匯出與引擎整合工作流程）。涵蓋**遊戲企劃與設計**、**像素與高畫質美術**、**角色設計**、**角色逐格動畫、Spine 2D 與 Live2D**、**UI**、**地圖／圖塊集／紋理**、**特效（VFX）**、**音效（SFX）、音樂與配音**以及**配套素材工具**——其中**像素美術、角色設計與角色逐格動畫**最受開發者好評。

- **免費內建工具與製作指南（免註冊、免 API Key）：** 內建程式化特效工坊（`vfx/`，支援 Godot 4 匯出）、405 款程式合成遊戲音效（`sfx/`）、不規則元件拆分、90 套調色盤像素換色、本機法線貼圖與離線地圖預覽（`scripts/`）、獨立完整的 **Live2D 混合圖層與柔體物理工具組**（`tutorials/live2d/`，支援離線互動預覽、分層 PSD 匯出與可攜式 ZIP 匯出），以及英文版**遊戲製作技法與端對端工作流程指南**（`tutorials/`：像素遊戲指南、角色設計、逐格動畫與後製、高畫質轉像素、圖層拆分、地圖美化與引擎整合）。
- **雲端 AIGC 與企劃（`/api/v2` CLI `meowa.py`）：** 前往 [meowa.ai](https://meowa.ai) 註冊——**新帳號即贈免費試用積分**——並在 [Meowa API Keys](https://meowa.ai/#/api-keys) 建立金鑰。若只使用免費內建工具與指南，無需註冊帳號。

## 目錄結構

```text
skills/game-assets/
├── SKILL.md                       # 入口：能力總覽、目錄索引、執行前自檢與路由流程
├── meowa.py                       # 統一 /api/v2 CLI（含零積分 `check` 執行前自檢）
├── api/                           # 模組化 /api/v2 領域處理器與安全下載／用戶端層
├── references/                    # 原子 API 與工具手冊（雲端 AIGC 優先查閱 capability-routing.md 與 model-guide.md）
├── tutorials/                     # 英文端對端工作流程與完整工具套件（入口見 tutorials/README.md）
├── scripts/                       # 免費離線 Python 工具（免帳號）：split-components、palette-remap、normal-map、map-preview、reskin-strips
├── vfx/                           # 免費離線特效工坊（Node.js 18+，免 npm install，支援 Godot 4 匯出）
├── sfx/                           # 免費離線音效工坊（405 款合成音效，Node.js 18+，免 npm install）
├── assets/                        # 內建靜態資料（90 套遊戲調色盤、地圖配置示範）
├── agents/openai.yaml             # Agent 介面中繼資料
├── web_parameter_contract.json    # Web <-> V2 <-> CLI 參數一致契約
└── release.json                   # 全樹 SHA-256 完整性清單（artifact_policy_version: 2）
```

### 上下文預算與維護

Agent 遵循 [SKILL.md](skills/game-assets/SKILL.md) 中的非 `.md` 檔案上下文預算規則（透過 CLI 執行內建腳本／執行階段，以瀏覽器開啟 HTML 示範頁；僅在必要時閱讀指南明確連結的小型 Schema 檔案或除錯腳本原始碼）。`skills/game-assets/` 內部統一以英文維護；新增工作流程、翻譯指南或發布版本請參閱 [CONTRIBUTING.md](CONTRIBUTING.md) 與 [GLOSSARY.md](GLOSSARY.md)。

## 安裝與更新

```bash
git clone https://github.com/Meowa-AI/meowa-skills.git
cd meowa-skills

mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
cp -R skills/game-assets/. "${CODEX_HOME:-$HOME/.codex}/skills/game-assets/"
```

**相依套件（依需求安裝）：**

- **雲端 AIGC CLI（`meowa.py`）：** Python 3 + `python3 -m pip install requests Pillow`
- **免費 Python 工具（`scripts/`）：** `split-components.py`、`palette-remap.py`、`map-preview.py` 僅使用 **Python 3 標準函式庫**（免安裝任何套件）；`normal-map.py` 需要 `numpy`、`scipy`、`Pillow`
- **免費離線特效與音效工坊（`vfx/`、`sfx/`）：** 僅需選用的 **Node.js 18+**（內建打包 JS 引擎，**免 `npm install`**）

更新既有安裝時，請完整替換整個 `skills/game-assets/` 目錄（切勿只複製單一檔案或直接覆蓋舊資料夾，以免殘留更名後的舊檔案；請將 `.env` 儲存在技能目錄之外）：

```bash
git pull --ff-only
DEST="${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
rm -rf "$DEST" && cp -R skills/game-assets "$DEST"
python3 "$DEST/meowa.py" check
```

## 驗證與執行前自檢

使用雲端 AIGC 工作流程前，請至 [meowa.ai](https://meowa.ai) 註冊（**含免費試用積分**），並於 [Meowa API Keys](https://meowa.ai/#/api-keys) 建立 API Key：

```bash
export MEOWA_API_KEY="ma_live_xxxxxxxxxxxxxxxxxxxx"
# （亦支援 MEOWART_API_KEY）
```

或將 `MEOWA_API_KEY="ma_live_..."` 寫入已由 Git 忽略的 `.env` 檔案。切勿將金鑰貼到對話中或透過命令列參數傳入。（若僅使用 `scripts/`、`vfx/`、`sfx/` 免費本機工具，可略過此步驟。）

執行零積分執行前自檢，檢查相依套件、封裝完整性、API 連線、Skill 版本是否最新以及 API Key 有效性：

```bash
# 雲端 AIGC 環境自檢
python3 skills/game-assets/meowa.py check

# 純本機免費工具自檢（免帳號、免網路）
python3 skills/game-assets/meowa.py check --offline
```

## 快速上手

```bash
# 免費離線工具（免 API Key）
node skills/game-assets/sfx/cli.mjs render pf_coin --out ./outputs/coin.wav
node skills/game-assets/vfx/cli.cjs render ice/frost-nova --out ./outputs/frost --godot

# 透過 /api/v2 呼叫雲端 AIGC
python3 skills/game-assets/meowa.py check
python3 skills/game-assets/meowa.py pricing
python3 skills/game-assets/meowa.py pixel templates

python3 skills/game-assets/meowa.py pixel template-generate \
  --template <preset_id> \
  --prompt "A readable pixel-art forest potion icon" \
  --aspect-ratio 1:1 \
  --output-dir ./outputs/forest-potion
```

每次任務完成後，僅會在 `--output-dir` 下儲存通過驗證的最終產出檔案與已清除敏感資訊的 `final_outputs.json` 清單。執行器會拒絕非 HTTPS 下載、在跨來源重新導向時移除憑證、寫入前驗證 `Content-Type`，且絕不儲存原始任務／供應商回應或簽章 URL。

[製作自訂像素角色換皮範本](skills/game-assets/tutorials/frame-animation/custom-reskin-templates.md)。可將尚未分組或命名的素材交給 Agent。它會依動作和朝向將影格排成橫列，逐一命名，並設定範本視角和方向數。使用 `reskin-strips.py` 和 Pillow 即可在本機整理素材。執行 `python3 skills/game-assets/meowa.py pixel reskin-templates --custom` 可查看已發布且有權使用的範本。

[把審核通過的 Meowa 逐格動畫製成範本](skills/game-assets/tutorials/frame-animation/animation-to-template.md)。你可以為每個動作和朝向挑選版本。Agent 會拆分多方向動圖，只用你選定的版本製作範本，供其他角色換皮使用。

## 離線驗證測試

```bash
python3 -m pytest -q tests/
```

執行前自檢、目錄職責、能力路由與操作規範詳見 [SKILL.md](skills/game-assets/SKILL.md)。本專案採用 [MIT 授權條款](LICENSE)。
