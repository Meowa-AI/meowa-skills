# Meowa Game Assets Glossary & Translation Guide

Shared terminology and concise writing rules for `meowa-skills`. This file lives outside `skills/game-assets/` so it does not consume agent skill context.

## Writing & Translation Rules

- **Concise, zero bloat:** Use crisp, active-voice instructions. Cut filler, redundant caveats, and repeated CLI flag tables (link to `references/` instead).
- **Preserve exact tokens:** Never translate or localize CLI flags (`--max-credits`), commands, file paths, JSON keys, or prompt reference tokens (`@Image 1`, `@Video 1`). Keep them in exact ASCII.
- **English-only skill bundle:** Everything under `skills/game-assets/` (`SKILL.md`, `references/`, `tutorials/`, `vfx/`, `sfx/`) is maintained in English. Contributors may draft notes in Chinese and have an agent translate them into concise English using this glossary.
- **Locale rules (root `README*.md`):**
  - `zh-CN`: Mainland dev usage (`项目`, `帧`, `去背景`, `精灵图`, `积分`, `分辨率`); add a half-width space between CJK and Latin (`Meowa 账号`, `Python 3`).
  - `zh-TW`: Taiwan software/game-dev usage (`專案`, `影格`, `去背`, `精靈圖`, `圖層`, `畫布`, `積分`, `解析度`, `影片`, `檔案`, `預設`, `匯出`); **zero Simplified Chinese characters**.
  - `ja`: Natural Japanese game-dev/CLI style (`ドット絵`, `効果音`/`SE`, `クレジット`, `動画`); avoid unnecessary spaces between Japanese and Latin.
  - `vi`: Full diacritics; keep standard engine English terms (`Sprite`, `Sprite sheet`, `Atlas`, `Tileset`, `Mesh`, `Pixel art`, `Normal map`, `Keyframe`, `IK`, `Bake`, `VFX`, `SFX`, `Godot`); use `credit` (never `điểm` / `tín dụng`) and `Hoạt ảnh` (never `Hoạt hình`).

## Core Terminology

### Pixel & HD Art

| EN | zh-CN | zh-TW | ja | vi | Notes / Avoid |
|---|---|---|---|---|---|
| Pixel art | 像素 / 像素美术 | 像素 / 像素藝術 | ドット絵 | Pixel art | Avoid ja `ピクセル芸術`; reserve `點陣` for bitmap/retro context |
| HD art | 高清美术 | 高畫質美術 | 高解像度イラスト | Hình HD | Short: `HD` / `高清` / `高畫質` / `高解像度` / `HD` |
| Nearest-neighbor | 最近邻 | 最近鄰 | ニアレストネイバー | Láng giềng gần nhất | Required integer scaling for pixel art |
| Sprite sheet | 精灵图 | 精靈圖 | スプライトシート | Sprite sheet | Avoid `Spritesheet` in EN prose (`--output-format spritesheet` CLI enum excepted); avoid `雪碧图` / `雪碧圖` |
| Sprite | 精灵 | 精靈 | スプライト | Sprite | Keep English in `vi` |
| Atlas | 图集 | 圖集 | アトラス | Atlas | Avoid `地图集`, `图谱`, `Tập bản đồ` |
| Tileset | 地块集 | 圖塊集 | タイルセット | Tileset | `Tile`: `地块` / `圖塊` / `タイル` / `Tile` |
| Isometric | 等距 | 等距 | アイソメトリック | isometric | **Approved:** avoid `等角` |
| Orthographic | 正交 | 正交 | 平行投影（正射影） | Trực giao | Camera projection; avoid `正视` |
| Parallax | 视差 | 視差 | パララックス | Parallax | Layered scrolling depth (`横版卷轴` / `橫向捲軸`) |
| Remove background / Cutout | 去背景 / 抠图 | 去背 | 背景を削除 / 切り抜き | Xóa nền / Tách nền | `zh-TW`: always `去背`, avoid `去背景` / `摳圖` |
| Palette remap | 调色盘重映射 | 調色盤重映射 | パレット変換 | Ánh xạ lại bảng màu | `Palette`: `调色盘` / `調色盤` (avoid `色板`) |
| Normal map | 法线贴图 | 法線貼圖 | 法線マップ | Normal map | Keep English in `vi` |
| Pindou (`Perler beads`) | 拼豆 | 拼豆 | ピン豆（アイロンビーズ） | Hạt Pindou | Meowa `pixel pindou` bead-art mode |
| Texel density | 纹素密度 / 像素密度 | 紋素密度 / 像素密度 | テクセル密度 | Mật độ texel | Keep pixel/texel density consistent across scene assets |

### Animation, Skeleton & Spine

| EN | zh-CN | zh-TW | ja | vi | Notes / Avoid |
|---|---|---|---|---|---|
| Frame animation | 帧动画 | 逐格動畫 | フレームアニメ | Hoạt ảnh khung hình | `Frame`: `帧` / `影格` (avoid `幀` in `zh-TW`); `vi` avoid `Hoạt hình` |
| Mannequin | 白模人偶（短：人偶） | 白模人偶（短：人偶） | マネキン | Mannequin | **Approved:** avoid `模型小人`, `人台` |
| Animation Layers | 帧动画拆层 | 逐格動畫拆層 | アニメレイヤー分割 | Tách lớp hoạt ảnh | **Avoid `纸娃娃` / `紙娃娃`** |
| Keyframe | 关键帧 | 關鍵影格 | キー | Keyframe | Avoid `键帧`, `关键框`; Spine JA uses `キー` |
| Stepped | 定格 | 定格 | ステップ | Giữ khung | **Approved:** avoid `阶梯` / `階梯` |
| Onion skin | 洋葱皮 | 描圖紙 | オニオンスキン | Onion skin | Taiwan standard: `描圖紙` |
| Rig / Rigging | 绑骨 | 綁骨 | リギング | Rigging | Avoid 3D term `装配` |
| Skeleton / Bone | 骨架 / 骨骼 | 骨架 / 骨骼 | スケルトン / ボーン | Skeleton / Xương | Keep whole (`骨架`) distinct from part (`骨骼`); avoid `骨头` |
| Skin | 皮肤 | 皮膚 | スキン | Skin | **Avoid `蒙皮`** (also avoid `蒙皮` for `Weights` → `权重`/`權重`); `Reskin` = `换皮`/`換皮`/`着せ替え`/`Đổi skin` |
| Slot | 插槽 | 插槽 | スロット | Slot | Avoid `槽位`, `插口` |
| Attachment | 附件 | 附件 | アタッチメント | Attachment | Avoid JA `添付`, VI `Tệp đính kèm` (email sense) |
| Mesh | 网格 | 網格 | メッシュ | Mesh | Avoid `网眼`, `网孔` |
| IK | IK（反向动力学） | IK（反向動力學） | IK | IK | Keep `IK` abbreviation in short labels |
| Root motion | 根位移 / 根运动 | 根位移 / 根運動 | ルートモーション | Root motion | Character translation driven by root bone or animation frames |
| Hitstop | 顿帧 / 打击停顿 | 頓格 / 打擊停頓 | ヒットストップ | Hitstop | Brief impact freeze frames for combat feel |
| Seamless loop (`Loop`) | 无缝循环（循环） | 無縫循環（循環） | シームレスループ（ループ） | Vòng lặp liền mạch (Lặp) | Clean start-to-end wrap with no seam or jump |
| Chibi / Realistic | Q 版 / 写实 | Q 版 / 寫實 | ちびキャラ / リアル | Chibi / Tả thực | 3D skeleton mannequin body proportions |

### UI, Audio, Planning & Billing

| EN | zh-CN | zh-TW | ja | vi | Notes / Avoid |
|---|---|---|---|---|---|
| Credits | 积分 | 積分 | クレジット | credit | **Strict:** never `点数`/`點數`, `ポイント`, `điểm`, or `tín dụng` |
| Quote | 报价 / 预估积分 | 報價 / 預估積分 | 見積もり | Báo giá | `--quote` previews live cost without charging |
| Idempotency key | 幂等键 | 冪等鍵 | 冪等キー | Khóa bất biến | `--idempotency-key` prevents duplicate charges on retry |
| Preflight check | 运行前自检 | 執行前自檢 | 事前チェック | Kiểm tra trước khi chạy | Zero-credit `meowa.py check` |
| Universal Split | 万能拆分 | 萬用拆分 | なんでも分解 | Tách đa năng | `tools layer-split` (2–6 layers) |
| Smart UI Split | 智能 UI 拆分 | 智慧 UI 拆分 | スマートUI分解 | Tách UI thông minh | `ui smart-split` (`.meowa-ui.zip`) |
| VFX | 特效 | 特效 | エフェクト | Hiệu ứng (VFX) | Visual effects (`vfx/`) |
| SFX | 音效 | 音效 | 効果音（短：SE） | Hiệu ứng âm thanh (SFX) | JA prefers `効果音` / `SE` over `SFX` |
| Voiceover / TTS | 配音 / 语音合成（TTS） | 配音 / 語音合成（TTS） | ボイス / 音声合成（TTS） | Lồng tiếng / TTS | Character speech generation |
| Voice cloning | 语音克隆 | 語音複製 | 声のクローン | Nhân bản giọng nói | Multi-clip voice cloning |
| Game Designer | 策划 Agent | 企劃 Agent | ゲームプランナー Agent | Agent thiết kế game | Avoid `智能体` / `智能體`; `zh-TW` uses `企劃` |
| Thorough | 深度 | 深度 | じっくり | Chuyên sâu | **Approved:** avoid `充分`, `深入` |

## Provider & Brand Policy

- **Allowed generation model brands:** `Gemini`, `Nano Banana`, `GPT Image2`, `GPT Image 2.5`, `GPT Image 2.6` (`GPT Image 2.x`).
- **External client ecosystem mentions only:** `Codex`, `Claude`, `Cursor`, `Manus`, `Antigravity`, `Flow` — permitted **only** when describing external agent clients, user-owned subscriptions, or installation targets, never as Meowa's backend generation provider.
- **Forbidden:** Internal model codenames, unapproved third-party generation provider names, and undocumented internal endpoints.

## Contributor Translation Workflow

1. Draft notes or new tutorials in Chinese (or English).
2. Ask your agent to translate and tighten them into English for `skills/game-assets/` — or into all 5 locales for root `README*.md` — following this glossary.
3. Verify zero untranslated tokens, zero Simplified Chinese leaks in `README.zh-TW.md`, and no unapproved provider names before committing.
