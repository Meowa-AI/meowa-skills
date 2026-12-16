# 地图美化与资产风格一致性指南

> **适用 / 原语 / 交付**：适合已有游戏内半空场景截图，需要做地图美化或批量产出同画风、同比例、同视角透明场景资产（建筑/树木/植被/道具）的任务；核心串联 `tools edit`、`tools layer-split`、`scripts/split-components.py`（像素模式可选 `pixel pixelate` + `scripts/palette-remap.py`）；交付独立透明 PNG 资产目录、坐标清单与前后对比预览。无初始场景底图时，请先按 [地图、瓦片与纹理手册](../../references/maps-tiles-and-textures.md) 生成基础场景。

单独生成游戏建筑、树木或道具再拼进地图，极易出现画风漂移、比例失调、描边粗细不均与视角错乱。解决这一问题的核心方法，是**把真实游戏内的半空场景截图当作“画风与比例锚点画布”**——直接在空地区域批量补全目标物件，再将新增物件拆分为独立透明资产。这样可天然锁定全场景的画风、光影、透视与像素密度，既适合**“同底图按品类专场批量抽卡”**（如专抽一批树、一批低矮植物或一批建筑），也适合**“混合型一次成景并收割整套配套资产”**。

> 详细拆层规则见 [../layer-split/map-layer-split.md](../layer-split/map-layer-split.md)；像素全局尺寸、引擎设置与规范沉淀见 [../pixel-game-guide.md](../pixel-game-guide.md)；命令完整参数见 [../../references/image-tools.md](../../references/image-tools.md) 与 [../../references/pixel-and-hd-assets.md](../../references/pixel-and-hd-assets.md)。

---

## 一、像素地图美化与资产风格一致性（核心流程）

以下命令使用 `<skill-dir>` 指代本 Skill 根目录。

### Step 1：图片准备（场景截图规范）

源图质量直接决定整套新资产的像素网格与风格上限，动工前须满足以下要求：

1. **关闭屏幕光影与后处理滤镜**：截图前关闭 Bloom、动态阴影、色彩分级/后处理、全局雾效与抗锯齿等屏幕滤镜，避免把半透明泛光、柔边阴影或滤镜噪点带入源图。
2. **取消缩放，只截取原生 1× 完美像素场景**：必须获取未放大、无双线性模糊的原生 1:1 像素画面，优先由 Agent 直接从游戏引擎、渲染脚本或离线帧缓冲导出原生分辨率 PNG，避免用户手工截屏引入缩放失真。
   - **伪像素源图处理铁律**：如果拿到的图是已被放大或模糊的“伪像素”图，**必须先执行 `meowa.py pixel pixelate` 还原成完美像素图，并且让用户 review 确认合格后再继续**——因为完美像素化本身并非 100% 可靠，原图质量太差时无法得到良好的参考底图。
3. **画面密度适中，且按目标品类放足同品类参考**：
   - **不能太空**：画面内至少要保留足够有代表性的已有场景特征，为模型提供清晰的画风、配色、比例与 1px 描边锚点；**想生成更多哪类资产，就在参考图中多放一些同品类参考**（例如想多生成植物就在参考图里多摆一些已有植物；生成树木、建筑、家具或道具同理）；
   - **不能太满**：同时要留出充足、连片的空草地或空地作为绘制空间，避免新物件被迫挤在已有景物边缘导致重叠粘连。
4. **尺寸、比例与分辨率档位**：
   - **边长建议取 32 的倍数**（如 `128`、`256`、`512`），更方便后续像素网格对齐与处理；
   - **总像素量（`W × H`）尽量不超过 `512²`**：推荐统一使用 `--resolution 2K` 生成，效果最为稳定；仅当场景**总像素量小于 `256²`** 时可使用 `--resolution 1K`；
   - **最推荐 `1:1` 尺寸（`256×256`、`512×512`）**，模型发挥最好；其他宽高比同样兼容，按实际游戏场景需要灵活选择即可。
5. **必须使用 Meowa 像素模式图像编辑**：统一使用 `meowa.py tools edit --style-mode pixel --remove-bg none --strict`（推荐 `--model nano-banana-3`）。**严禁使用通用生图（`image generate`）或高清模式（`--style-mode hd`）**处理像素场景，否则会破坏原有 1px 网格与精准像素对齐。

### Step 2：资产生成（画布上批量绘制）

将准备好的原生 1× 场景截图传入 `tools edit`，在空地上直接批量补全目标物件：

- **两种区域指定方式**：既可以用 `--region-markup @markup.json` 精准标出允许绘制的空地区域，也可以直接在自然语言 `--prompt` 中写明“保持原有建筑、树木与地貌等锚点区域像素不变，仅在指定空地区域新增哪些资产”。
- **按项目视角写死朝向约束**：在提示词中明确锁定投影关系与立面朝向，杜绝模型擅自旋转透视：
  - **正俯视 2D RPG（如 Stardew Valley / 经典 JRPG）**：明确要求严格正面水平正交俯视，所有建筑屋脊、门面、围栏、井顶、桌架、石碑均正面水平朝向画面，**禁止 45° 斜视或等距旋转**；
  - **等距斜视角（Isometric）**：明确要求严格遵循 2:1 等距轴测投影与统一斜向立面朝向，新增建筑与道具沿同一菱形网格轴对齐；
  - **横版卷轴（Side-scrolling）**：明确要求纯正面侧视与水平地平线对齐，所有物件底部贴合现有地面水平基准。
- **控制单次生成数量并留足间距**：一次不宜塞入过多物件，务必在提示词中强调**每个新物件之间以及新物件与原有景物之间均留出清晰空隙、互不接触、互不重叠**；堆得太密会引发遮挡粘连，增加提取后的修补成本。
- **按需选择抽卡或成景模式**：
  - **品类专场批量抽卡**：反复基于同一张锚点底图，按批次分别专抽一批树、一批植物、一批道具或一批建筑（并按上文原则在底图里保留足量同品类参考），高效沉淀同画风变体库；
  - **混合型一次成景**：按地图规划一次补全多种配套场景元素，一步同时完成局部地图美化与成套资产收割。

命令示例：

```bash
python3 <skill-dir>/meowa.py tools edit \
  --source ./scene_1x.png \
  --style-mode pixel --model nano-banana-3 --resolution 2K \
  --remove-bg none --strict \
  --prompt "保持原图已有建筑、树木与地形完全不变，严格沿用原图画风、光影、像素密度、1px 描边与正面水平正交俯视视角（所有屋脊、门面、围栏、井顶、桌架、石碑均正面水平朝向画面，禁止 45° 斜视或等距旋转）。仅在画面空草地上新增若干配套建筑、树木与小道具，各新物件之间以及与原图景物之间均留出清晰空隙，互不重叠。" \
  --output-dir ./outputs/scene-beautified
```

### Step 3：资产提取（万能拆分 + 本地切分）

肉眼验收 Step 2 美化场景通过后，用 `meowa.py tools layer-split --style-mode pixel`（沿用同分辨率）按类别提取新增前景层，再用免费离线脚本 `scripts/split-components.py --min-component-area 1` 将每个前景层切为独立透明 PNG 与原图坐标清单（`final_outputs.json` 中的 `components[].bbox`）：

```bash
# 1. 云端万能拆层（--source 填 Step 2 final_outputs.json 中的 outputs[0].path，通常为 01_primary.png）
python3 <skill-dir>/meowa.py tools layer-split \
  --source ./outputs/scene-beautified/<job_dir>/01_primary.png \
  --layers @new_assets_layers.json \
  --style-mode pixel --resolution 2K \
  --output-dir ./outputs/scene-layers

# 2. 本地免费连通域切分（按 final_outputs.json 中的 outputs[].path 逐层切出独立 PNG 与坐标）
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/01_output_0.png" \
  --min-component-area 1 --output-dir ./outputs/assets/category_a
```

**实用小技巧**（完整拆层原则、防串行劣化与分组示范见 [地图场景分层拆分实战指南](../layer-split/map-layer-split.md)）：

- **跳过背景层 + 不重叠同类合层**：仅提取新增物件、不需要重绘底层地形时，将 `z_index: 0` 设为 `"role": "foreground"` 跳过背景层；画布上互不接触的同类新增物件合并到同一前景层一次拆出。
- **用 `--strict` 前后像素差值（diff）快速定位 `marks`**：开启 `--strict` 后编辑前后未改动区域保持像素级对齐，对“美化图 vs 原截图”做本地像素差值即可快速算出新增物件的归一化 `[0, 1]` 矩形框 `rect`，直接填进各层 `marks` 精准圈选，避免把原有锚点物件重复拆出来。
- **边缘轻触直接分不同前景层**：若偶发轻微接触（如树冠挨到屋檐、竹丛挨到围栏），在 `layers.json` 中把接触双方分到两个不同前景层即可干净分离。

### Step 4：后处理、调色盘统一与验收交付

1. **最近邻放大 Review 与代码轻修**：
   - AI 必须在 **`≥1×` 整数倍最近邻放大**（如 `2×` / `3×` / `4×`，`NEAREST` / `image-rendering: pixelated`）下逐件审图，检查是否存在串层、脏边、轮廓断裂、误拆旧锚点或透明底残留，并核验按 `bbox` 叠回场景时对齐无偏移。
   - 发现轻微瑕疵（少量杂点、毛刺、局部 1px 轮廓断口或边缘微粘）时，允许 AI 直接用本地脚本清理边缘或逐像素精修，修后再次放大复查。
   - 执行了本地精修时，**默认同时保留 `raw`（云端原始拆分版）与 `refined`（精修版）供对照选用**；若用户要求全托管只收一份成品，则直接交付经视觉验收的最佳版本。
2. **批量统一调色盘（可选，强烈推荐用于长程项目）**：
   若项目已锁定统一色盘（例如内置经典调色盘或 `<project-root>/pixel-spec/palette.txt`），使用免费离线脚本 `scripts/palette-remap.py` 批量重映射全部新提取资产，确保跨批次色彩完全融合：
   ```bash
   # 套用内置调色盘
   python3 <skill-dir>/scripts/palette-remap.py ./outputs/assets/item.png \
     --palette <palette-id> --output ./outputs/assets_unified/item.png

   # 套用项目自定义色盘
   python3 <skill-dir>/scripts/palette-remap.py ./outputs/assets/item.png \
     --colors "$(tr -d '\n ' < pixel-spec/palette.txt)" \
     --output ./outputs/assets_unified/item.png
   ```
3. **整理交付给用户观看**：
   - 按品类整理命名清晰的独立透明 PNG 资产目录；
   - 附带坐标与元数据清单（原图 `bbox`、单件宽高、分类及精修状态），便于直接导入引擎复原或复用；
   - 输出整数倍最近邻放大的总览对比图（原截图 vs 美化图）与资产拼版预览图/离线预览页，方便用户直观验收。

---

## 二、高清地图美化与资产一致性

高清手绘、卡通或写实风格地图同样适用“以游戏内实景截图为锚点画布 → 补绘 → 拆分提取”的方法论，但截图约束和生成入口更灵活：

1. **截图要求大幅放宽**：
   - 无需保证原生 1× 完美像素，也不必受 32 倍数边长或 `512²` 总像素量限制，直接截取清晰的高清场景运行画面即可；
   - 仍建议关闭过强的后期泛光（Bloom）、景深虚化、强暗角或重度色彩滤镜，避免新旧物体材质与边缘光照割裂；
   - 同样保持“**密度适中 + 同品类参考充足**”——保留足够代表性的已有景物（尤其是想扩充的同类资产）作为画风与比例锚点，并留出充足可绘制空地。
2. **生成入口更灵活**：
   - **原位编辑（优先推荐）**：使用 `meowa.py tools edit --style-mode hd --remove-bg none`（默认 `--model image-2.5`、`--resolution 2K`，也可选 `image-2.6` 或 `nano-banana-3`），直接在空地区域补全，画幅与原景物对齐最稳定；
   - **参考通用生图**：也可用 `meowa.py image generate --ref scene.png --remove-bg none ...` 参考原场景自由生成。**注意：通用生图输出的分辨率和画幅比例可能与原截图存在偏差，贴回场景或做对齐提取前，须按目标场景实际比例进行对齐缩放。**
3. **视角约束、拆分提取与验收交付相通**：
   - 提示词同样要明确锁定项目视角（正俯视 / 2:1 等距 / 横版侧视），控制单次新增物件数量并要求各物件间留出清晰空隙、互不遮挡；
   - 提取阶段使用 `meowa.py tools layer-split --style-mode hd`（常规选 `1K`，大画幅高密场景选 `2K`）搭配免费离线 `scripts/split-components.py` 切出独立透明 PNG 与坐标清单；
   - 在平滑缩放（smooth）下逐件审图验收，必要时清理脏边或局部修补（精修时同样按需保留 `raw` / `refined` 对照），最终整理透明资产目录、坐标清单与前后对比预览交付用户。

---

## 三、像素 vs 高清流程速查

| 环节 | 像素地图 | 高清地图 |
| --- | --- | --- |
| 场景截图 | 关滤镜 + 原生 1× 完美像素（伪像素须先像素化并经用户 review 确认）+ 边长建议 32 倍数 + 总像素量尽量 `≤512²`（最推荐 `1:1` 如 `256×256` / `512×512`，其他比例兼容）+ 保留充足同品类锚点与空地 | 建议关重滤镜/强泛光 + 保留充足同品类锚点与空地（无 1× / 32 倍数 / `512²` 限制） |
| 生成命令 | 必用 `tools edit --style-mode pixel --remove-bg none --strict`（推荐 `nano-banana-3`，`2K`；总像素量 `<256²` 可用 `1K`）；**禁用** `image generate` 与高清模式 | `tools edit --style-mode hd --remove-bg none`（原位对齐最稳）或 `image generate --ref scene.png`（贴回/提取前需按比例对齐缩放） |
| 资产提取 | `tools layer-split --style-mode pixel`（同分辨率）+ `scripts/split-components.py --min-component-area 1` | `tools layer-split --style-mode hd` + `scripts/split-components.py` |
| 后处理与审图 | `≥1×` 整数倍最近邻放大审图 + 可选代码逐像素轻修 + `scripts/palette-remap.py` 统一调色盘 | 平滑缩放审图 + 边缘清理/局部修补 |

## 延伸阅读

- [地图场景分层拆分实战指南](../layer-split/map-layer-split.md) — 图层分组策略、`marks` / `--region` 局部聚焦与避免串行拆图劣化
- [像素游戏开发注意事项](../pixel-game-guide.md) — 像素专属管线、尺寸基准体系、调色盘、引擎最近邻配置与 `<project-root>/pixel-spec/`
- [图像工具手册](../../references/image-tools.md) — `tools edit` 与 `tools layer-split` 完整命令行参数
- [地图、瓦片与纹理手册](../../references/maps-tiles-and-textures.md) — 地图扩张、视差横版、瓦片与纹理库选型策略
- [本地免费离线工具](../../references/local-tools.md) — `scripts/split-components.py` 与 `scripts/palette-remap.py` 选项详解
