# 像素游戏开发注意事项

像素画（Pixel Art）与高清美术（HD）是两套完全不同的制作逻辑：像素素材的原始分辨率极小（通常 16px～128px），在游戏里依靠**最近邻整数倍放大**显示，对网格对齐、像素密度、调色盘和视角一致性极其敏感。通用高清流程直接套在像素图上，很容易产生糊边、像素大小不均或网格错位。

因此，Meowa 为像素游戏单独打造了完整的**像素专属管线**。只要你的项目是像素游戏，开工前请先通读本指南。

---

## 1. 全程保持像素模式（Meowa 像素专属管线）

除非某些地方用户明确希望用高清搭建（比如角色立绘、UI、HD-2D 类型游戏的 3D 场景），大部分的角色、道具、怪物等都建议**全程锁死像素模式**，不要中途混用高清模式编辑、拆层或生成动画。

| 生产环节 | 推荐像素入口 | 说明 |
|---|---|---|
| 静态素材生成 | `pixel template-generate`、`pixel exact-size`、`pixel general`、`pixel asset-pack` | 输出已自动像素对齐，无需再跑 `pixel pixelate` |
| 静态编辑 / 换视角 | `tools edit --style-mode pixel` | 保持网格与像素质感；改视角推荐加 `--model nano-banana-3` |
| 同风格克隆 / 升级 | `tools clone --style-mode pixel`、`tools upgrade --style-mode pixel` | 沿用已验收像素参考的画风与颗粒度批量扩展 |
| 图层拆分（遮挡件/部件） | `tools layer-split --style-mode pixel` | 内部先邻近放大生成再完美像素化还原到原网格 |
| 去背景 / 抠图 | `tools remove-bg --style-mode pixel`（或原生透明 `--remove-bg standard`） | 保留清晰硬边；有半透明光效时加 `--preserve-translucency` |
| 角色帧动画 | `anim v2 --style-mode pixel`、`anim omni-ref --style-mode pixel`、`anim skeleton --style-mode pixel`、`anim frame-edit --style-mode pixel`、`pixel reskin` | 全链路按像素规则稳定轮廓与边缘 |
| 地图、瓦片与纹理 | `maps flat-texture`、`maps iso-texture`、`maps flat-tileset`、`maps pixel-iso`、`maps pixel-hex`、`maps pixel-side-scrolling`、`maps expand` | 支持视差分层、瓦片拼接与 Godot 导出 |
| 地图美化 / 同风格场景资产扩展 | `tools edit --style-mode pixel --remove-bg none --strict` + `tools layer-split --style-mode pixel` + `scripts/split-components.py` | 用原生 1× 完美像素场景截图做画风与比例锚点，批量补绘并提取配套资产；详见 [地图美化与资产风格一致性指南](maps/map-beautification-and-asset-consistency.md) |
| 调色盘 / 拆分 / 法线 / 特效 | `scripts/palette-remap.py`、`scripts/split-components.py`、`scripts/normal-map.py`、`vfx/` | 免费离线工具，天然契合像素资产 |

---

## 2. 像素尺寸体系（最重要）

动工前必须先定死整款游戏的**像素尺寸基准**，避免同一屏幕里同时出现粗颗粒和细颗粒的“拼贴违和感”。

1. **以主角为基准锚点：** 先确认主角的真实像素高度——常见规格为 `32px`、`48px`、`64px` 或 `96px`（高细节游戏可用到 `128px`）。
2. **围绕主角定全品类比例：** 主角定下后，所有其他资产都按同一像素密度（texel density）推算：
   - 例如主角高度 `48px` 时：基础地砖 `16×16` 或 `32×32`、图标/小道具 `16–32px`、普通小怪 `32–48px`、精英/Boss `64–128px`、灌木/植物 `32–64px`、树木 `64–128px`、建筑 `96–256px`。
3. **游戏逻辑分辨率远小于显示器分辨率：** 因为像素图播放时会做**最近邻整数倍放大**，即使面向 1080p 或 2K 显示器，游戏逻辑画布通常也只需要 `320×180`、`480×270`、`640×360`（约 0.5K～1K 级别）即可呈现锐利耐看的画面，**千万不要按 2K 真实像素去画像素场景**。
4. **帧动画尺寸提醒：** `anim v2 --style-mode pixel` 要求最终输入最长边（含留白）`≤320px`，可动画主角本体尽量控制在 `≤128×128` 内；留白必须用整数补边，禁止平滑缩小。若需为超精细大像素静帧做动画，另见 [大像素拆件动画](frame-animation/large-pixel-animation.md)。
5. **地图美化与配套场景资产比例锁定：** 像素游戏要做地图美化，或批量产出与现有场景画风、比例、描边和视角完全一致的建筑、树木与道具时，不要只靠孤立单图盲抽——请按 [地图美化与资产风格一致性指南](maps/map-beautification-and-asset-consistency.md) 执行（截取原生 1× 完美像素场景图作为锚点 → `tools edit --style-mode pixel --remove-bg none --strict` 补绘 → `tools layer-split --style-mode pixel` 万能拆分 + `scripts/split-components.py` 提取）。

---

## 3. 调色盘与色彩统一（Palette / 滤镜）

像素分辨率有限，决定画面高级感与整体统一性的核心往往是**调色盘**。

- **直接使用内置专业调色盘（免费离线）：** Meowa 内置了 **90 套专业经典游戏调色盘**（位于 `assets/game_palettes.json`），零积分离线即可将任意像素图统一映射到目标色盘：
  ```bash
  python3 <skill-dir>/scripts/palette-remap.py --list-palettes
  python3 <skill-dir>/scripts/palette-remap.py sprite.png --palette pico-8 --output sprite_recolored.png
  ```
- **定制项目专属调色盘：**
  1. 先用 Meowa 生成一组风格满意的代表图（或收集几张成熟像素游戏的参考截图）；
  2. 从参考图中提取高频颜色，**合并相近色、删去杂色**，整理出明暗清晰的色阶（暗部 → 中间调 → 高光，常见 16～64 色）；
  3. 用 `scripts/palette-remap.py --colors "#1a1c2c,#5d275d,..."` 将自定义色盘统一套用到角色、物件与地图上（也可以通过 `meowa.py account palette-create` 保存到账号色盘库复用）。
- **分场景/昼夜切分：** 可以给白天/黄昏/夜晚，或森林/雪地/地牢分别设计不同调色盘，但**尽量确保同一个场景内的所有资产共用一套一致的调色盘**，画面统一感会立刻提升一个档次。

---

## 4. 游戏引擎配置（防模糊关键）

多数游戏引擎默认按高清贴图（双线性线性过滤）放大图片，如果不改配置，像素图进引擎后会立刻变糊、出现半像素抖动或瓦片接缝。

### Godot 4 推荐配置

- **全局纹理过滤：** `Project Settings → Rendering → Textures → Canvas Textures → Default Texture Filter` 设为 **`Nearest`**（替代默认的 `Linear`）。
- **像素对齐（防移动抖动）：** `Project Settings → Rendering → 2D → Snap` 中开启 **`Snap 2D Transforms to Pixel`** 和 **`Snap 2D Vertices to Pixel`**。
- **视口缩放（整数倍清晰放大）：** `Project Settings → Display → Window → Stretch`：
  - `Mode`：全画面严格统一像素颗粒（含代码绘制粒子/文字）选 **`viewport`**；希望像素精灵搭配高清 UI/字体选 **`canvas_items`**。
  - `Aspect`：`keep` 或 `expand`。
  - `Scale Mode`：设为 **`integer`**，避免非整数倍缩放导致像素格子忽大忽小。
- **贴图导入与瓦片：** 导入像素 PNG / TileSet 时关闭 Mipmaps，过滤保持 `Nearest`。通过 `meowa.py maps expand-export` 或 `vfx/cli.cjs --godot` 导出的 Godot 工程已自动做好基础像素设置。

### 其他引擎速查

- **HTML5 Canvas / Web / CSS：** `ctx.imageSmoothingEnabled = false`；CSS 设置 `image-rendering: pixelated;`；画布按整数倍缩放。
- **Unity：** 贴图导入将 `Filter Mode` 设为 `Point (no filter)`、`Compression` 设为 `None`、关闭 `Generate Mip Maps`，`Pixels Per Unit` 对齐基准像素（如 `16` / `32`），2D 相机挂载 `Pixel Perfect Camera`。
- **Phaser / PixiJS：** Phaser 启用 `pixelArt: true, roundPixels: true`；PixiJS 设纹理 `scaleMode: 'nearest'`。

> **验收预览原则：** 审查任何像素成品时，务必使用**最近邻整数倍放大**查看，不要凭浏览器的平滑缩略图判断边缘质量。

---

## 5. 落地节奏：先搭最小 Demo，再批量生成

**不要一上来就海量生成整套游戏资产。** 正确节奏是：

1. 每种核心品类只先出少量样本（例如：1 个主角 + 1～2 个动作、1 个怪物、1 套核心地面瓦片、2～3 个植物/建筑/道具）；
2. 立刻把它们放进引擎，搭出**第一个可运行场景 Demo**，实机验收比例关系、视角贴合度、色盘统一性与角色/背景对比度；
3. **牢记视角互不兼容：** 俯视角（`topdown`）、极俯视角（`extreme_topdown`）、等距 2.5D（`isometric`）、横版视角（`side-view`）的透视关系和地面投影完全不同，无法混拼。必须等第一个场景的美术完全符合要求后，再按同一视角批量扩展生产。

---

## 6. 在项目根目录沉淀像素规范目录（长程开发一致性）

像素游戏往往跨多天、多轮会话持续扩充资产，仅靠口头约定很容易在后期出现尺寸跑偏、视角漂移或色盘不统一。**建议在用户游戏项目的根目录建立一个专属像素规范目录**（例如 `pixel-spec/`，可按项目约定命名），把最基本的尺寸、视角、调色盘和已验收样例持久化下来：

```text
<project-root>/pixel-spec/
├── spec.md          # 核心规范：基准锚点尺寸、各品类比例、逻辑分辨率、视角、引擎配置与已验证模板/参数
├── palette.txt      # 锁定调色盘（逗号分隔 hex 色值；多场景/昼夜可拆分 palette-day.txt / palette-night.txt）
└── samples/         # 首轮验收通过的基准样例图（主角、怪物、地砖、建筑/道具、首场景 Demo 截图）
```

- **`spec.md` 至少记录：** 主角基准像素高度、瓦片/怪物/道具/建筑尺寸表、游戏逻辑分辨率与放大倍数、唯一锁定的游戏视角（如 `topdown` / `side-view` / `isometric`）、引擎像素渲染配置，以及验收通过的 Meowa 模板 ID、模型与提示词风格关键词。
- **`palette.txt` 直接复用：** 存一行逗号分隔的十六进制色值（或注明使用的内置调色盘 ID），后续可直接喂给免费离线工具：
  ```bash
  python3 <skill-dir>/scripts/palette-remap.py new_sprite.png \
    --colors "$(tr -d '\n ' < pixel-spec/palette.txt)" \
    --output new_sprite_unified.png
  ```
- **`samples/` 锚定风格：** 仅存放**已实机验收通过**的少量代表性基准资产（不要放入未验收的废图或外部模板预览图）。
- **长程执行纪律：** 首个场景 Demo 确认后立即落盘该目录；后续每次新增角色、怪物、道具、建筑或动画前，**先读取 `<project-root>/pixel-spec/spec.md` 与调色盘文件，并按需把 `samples/` 中的对应基准图作为 `--ref` 参考**，从源头确保整个项目的像素风格始终如一。

---

## 7. 视角处理与 Pixel V2 批量模板实战

Meowa 针对不同游戏视角提供了三大高效路径：

### 路径 A：Pixel V2 模板批量生成（最适合统一视角批量出静态资产）

Pixel V2（自适应原生透明网格）通过 `pixel template-generate` 搭配 **`--model nano-banana-3`** 触发：

1. **查询支持 V2 的视角模板：**
   ```bash
   python3 <skill-dir>/meowa.py pixel templates
   python3 <skill-dir>/meowa.py pixel templates --category large
   ```
   重点关注返回字段中的 `supports_auto_grid: true`、`camera_perspective`、`auto_grid_featured`、`auto_grid_presets`（各分辨率默认/最大产出个数）以及预览图链接 `auto_grid_preview_image_url` / `auto_grid_stage_preview_image_url`。常见视角分类包括：
   - **横版 / 侧视（`side-view`）：** 如 `char_32_side`、`char_40_side`、`48px characters`、`xianxia_64px`、`monster_64_side`、`building_96_side`、`building_128_front`、`weapon` 等；
   - **常规俯视 & 极俯视（`topdown`）：** 如 `char_48_topdown`、`char_64_topdown`、`char_48_extreme_topdown`、`char_64_extreme_topdown`、`monster_64_extreme_topdown`、`building_96_topdown`、`tree_128_topdown`、`树木`/`植物`/`矿石`/`food` 等（若某尺寸下暂无单独命名的常规俯视怪物模板，可直接复用同视角的 `char_*_topdown` 模板来生成小怪，并以 `pixel templates` 返回的 `camera_perspective` 字段为准）；
   - **等距 2.5D（`isometric`）：** 如 `char_48_isometric`、`char_64_isometric`、`beast_64_isometric`、`monster_64_isometric`、`building_128_isometric`、`building_256_isometric` 等；
   - **大尺寸画布（`--category large`）：** `large_*` / `xlarge_*`（如 `large_16_9`、`xlarge_4_3` 等，需 `--resolution 2K`）。
2. **生成前先看预览、先试装进游戏：**
   在真正扣积分生成之前，**先将候选模板的 `auto_grid_preview_image_url` / `auto_grid_stage_preview_image_url` 展示给用户确认，或者临时拿模板预览图放进游戏 Demo 里试一下视角和比例**，确认无误后再批量生成。（注：模板预览图仅用于选型与试摆，不得当作最终生成的成品资产交付。）
3. **提交 Pixel V2 批量生成：**
   ```bash
   python3 <skill-dir>/meowa.py pixel template-generate \
     --template char_64_topdown \
     --model nano-banana-3 --resolution 1K --target-count 4 \
     --remove-bg standard \
     --prompt "4 位奇幻冒险者：银甲骑士、森林弓手、火焰法师、圣光牧师，轮廓清晰，简洁色块" \
     --output-dir ./outputs/party-topdown
   ```
   > 提示：`128px`/`256px`、`building_96_topdown`、`large_*`/`xlarge_*` 等大格模板需使用 `--resolution 2K`；`nano-banana-3` 自带免费原生透明 `--remove-bg standard`（不支持 `advanced`）。

### 路径 B：已有高清立绘 / 概念图 → 转像素

高清图转像素不只可以用精确像素，主要有两条路线：

- **像素模板（`pixel template-generate --ref`）：** 适合**批量转化**，输出尺寸与模板规格接近（模板最大可到 `512px`，已足够覆盖 95% 以上的游戏场景）；成图画风会向**模板自身画风**统一，便于整套资产风格一致。
- **精确像素（`pixel exact-size --ref`）：** 可按需**精确指定目标宽高**，成图画风通常**更靠近原图本身**；模型选型（如 `<96px` 不建议开 `nano-banana-3`）与 3D 中间图技巧详见 [高清图像转像素](hd-to-pixel.md) 及 [像素与高清资产手册](../references/pixel-and-hd-assets.md)。

### 路径 C：已有像素图直接改视角（万能编辑 + Nano Banana 3）

已有像素素材但视角不合拍时，可直接用万能编辑开启像素模式转视角，同时锁住角色外貌与像素颗粒：

```bash
python3 <skill-dir>/meowa.py tools edit \
  --source ./knight-side.png \
  --style-mode pixel --model nano-banana-3 --remove-bg standard \
  --prompt "保持角色外观、盔甲造型和配色不变，将视角改为 45 度俯视角（top-down）" \
  --output-dir ./outputs/knight-topdown
```

更多像素静态生成与编辑参数详见 [像素与高清资产手册](../references/pixel-and-hd-assets.md) 与 [图像工具手册](../references/image-tools.md)。

---

## 8. 外部工具“伪像素图”适配（完美像素化）

如果你在其他工具里生成了像素风素材——例如 **Antigravity（内置 Nano Banana 3）**、**Codex（内置 Image / GPT Image，可使用 Image 2.5 / 2.6）**、**豆包**、**Midjourney** 或其他 AI 生图软件——得到的通常是 1K/2K 尺寸的**伪像素图**：表面上像像素画，但实际 1 个视觉像素占了不均匀的多个物理像素，且常夹杂抗锯齿边缘和压缩噪点。

**不要直接把伪像素图放进游戏，也不要靠普通缩放硬压成小图。** 正确做法是先用 Meowa 内置的**完美像素化工具**（`pixel pixelate`）还原为干净的 1:1 真实像素网格，再接入 Meowa 的后续像素管线（编辑、抠图、调色盘、拆层、帧动画）。如果外部原图带纯色背景（如白底），建议**先 `pixel pixelate` 还原干净像素边缘，再执行 `tools remove-bg --style-mode pixel` 去背景**：

```bash
python3 <skill-dir>/meowa.py pixel pixelate \
  --source ./external-pseudo-pixel.png \
  --output-dir ./outputs/clean-pixel
```

这样你就可以放心地把外部生图工具与 Meowa 像素工作流混用，同时保证全游戏像素网格与观感完全一致。（注：如果更追求效率和一次成型，建议直接在 Meowa 内完成生成——Meowa 的提示词、视角和风格参考都已做过游戏资产专项优化；外部原始生图 API/工具通常需要更多手工提示词调教与尝试。）

> **不要重复像素化：** 由 Meowa 自身像素工作流（`pixel template-generate`、`pixel exact-size`、`pixel general`、`pixel asset-pack`）直接产出的成品已经完成像素化，**不要**再串联 `pixel pixelate`。

---

## 延伸阅读

- [高清图像转像素](hd-to-pixel.md) — 3D 中间图技巧与四种像素生成路线对比
- [地图美化与资产风格一致性指南](maps/map-beautification-and-asset-consistency.md) — 用原生 1× 场景截图锁定画风、比例与视角，批量补绘并拆分提取配套地图资产
- [端到端：像素风格帧动画](frame-animation/pixel.md) — 像素母版验收、留白规范与像素动画全流程
- [帧动画接入游戏](frame-animation/game-integration.md) — 锚点对齐、打击感与像素渲染验收
- [本地免费离线工具](../references/local-tools.md) — 调色盘重映射、组件拆分、法线贴图、地图预览与 VFX/SFX
