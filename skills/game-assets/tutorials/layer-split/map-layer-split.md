# 地图场景分层拆分实战指南（Map Layer Split）

本教程面向**将一整张静态游戏地图（俯视、斜视角或横版场景）拆分为可独立摆放的底层地形 + 多类透明前景层 + 独立单个资产 PNG**的完整流程，核心工具为云端 `meowa.py tools layer-split` 与本地免费脚本 `scripts/split-components.py`。

> 角色与换装部件拆分见同目录 [character-layer-split.md](character-layer-split.md)；基于游戏内实景截图做**地图美化与同风格配套资产批量生成 + 提取**见 [../maps/map-beautification-and-asset-consistency.md](../maps/map-beautification-and-asset-consistency.md)；参数定义见 [../../references/image-tools.md](../../references/image-tools.md#universal-split-tools-layer-split)。

---

## 一、四条核心原则（动手前必读）

### 1. 高清与像素区别对待（像素图必须先确认完美像素化）

| 地图风格 | 必选参数 | 前置检查与分辨率建议 |
| --- | --- | --- |
| **高清手绘 / 写实地图** | `--style-mode hd` | 自由按语义拆层即可；常规图用 `--resolution 1K`，元素极密或大画幅选 `--resolution 2K`。 |
| **像素艺术地图** | `--style-mode pixel` | **1）先验源图**：将原图最近邻放大 4× 检查，确认是清晰的原生 1px 硬边网格（无模糊、无抗锯齿缩放）。若是外部放大的“伪像素”图，**必须先运行 `meowa.py pixel pixelate`（云端付费步骤，先 `--quote`）还原成完美 1px 像素图**，再把产物作为新的原始源图来拆分。<br>**2）密集细节优先考虑 `2K`**：元素密集、含大量 1px 细纹理（如屋瓦、窗格、铭文、小道具）的像素地图建议选 `--resolution 2K`；2K 消耗积分更高，先用 `--quote` 对比 1K 与 2K 报价再决定。 |

### 2. 不重叠同类批量合层 + 本地代码切分（省钱核心技巧）

单次 `tools layer-split` 最多支持 **6 层**。不要把地图里的几十个建筑、植被和道具逐个拆——既慢又费积分。

- **合并原则**：将**在画布上互不接触、互不重叠**的同一大类资产合并到同一个前景层；**彼此紧邻或有前后遮挡关系的物体分到不同前景层**。
- **典型 5 层通用分组**（从底到顶 `z_index: 0..4`）：
  - `Layer 0 (background)`：**纯净地形底图**（地面、道路、广场、山崖、水体、天空/云雾等——去除全部建筑/植被/道具并干净补绘遮挡区）
  - `Layer 1 (foreground)`：**主要建筑与大型结构**（主建筑、亭台、城墙、围墙等）
  - `Layer 2 (foreground)`：**独立树木**（互不粘连的独立树冠与树干）
  - `Layer 3 (foreground)`：**低矮植被与作物**（灌木、草丛、竹丛、农作物等）
  - `Layer 4 (foreground)`：**家具、道具与装饰小件**（灯具、桥梁、栅栏、石刻、水面/岸边小物件等）
- **解耦小技巧**：当附属物紧贴建筑、小型道具挡在墙前或树木挨着屋檐时，把**主体结构与紧邻遮挡物分到不同前景层**。模型通常能补全被遮挡边缘（拆完仍需叠图检查）；同时确保同一前景层内只放互不接触的物体，才能保证切分后彼此独立。
- **本地零成本切单件**：云端一次返回对齐透明层后，本地运行免费的 `scripts/split-components.py`（或自定义 Python 连通域脚本）把各前景层切出全部独立透明 PNG 与原图坐标清单，**一次云端调用即可得到整套场景资产库**。

### 3. 何时纯文字，何时加 Mask / Rect 标注

- **全图分散的批量同类拆层 → 纯文字 Prompt 通常更省事稳定**：当同一层包含散布在整张图各处的同类分散物体时，通常只需在各层 `prompt` 中按方位清点具体对象、明确“包含什么 / 排除什么 / 遮挡处如何补绘”，不必逐个画框；仅在漏拆、串层或需要单选特定目标时再加 `marks`。
- **局部复杂拆分 / 同类单选 / 容易串层 → 务必加 `marks` 标注**：
  - 只需要提取同类物体中的特定某一个或某几个（例如只拆某座带复杂附属物的建筑或场景里的某一处设施）；
  - 物体与周围色彩/结构高度相似，纯文字容易漏拆或粘连。
  - 在对应前景层添加 `marks`（支持归一化 `[0, 1]` 坐标的 `rect`、`brush` 和 `erase` 擦除笔触），用于为对应前景层精准定位目标区域。
  - 若目标只占超大地图的一小块，可用 `--region x1,y1,x2,y2`（或 `@region.json`）聚焦局部区域，让 1K/2K 预算集中到局部细节，元数据会返回精确 `output_bbox` 供原位贴回。

### 4. 避免多级串行拆图（防误差累积与画质劣化）

**补拆或增层一律优先从原始源图出发**（可配合 `--region` / `marks`）；只有在角色或 Live2D 需要细分局部部件时，才允许基于单个子层再拆**一级**；**严禁 `A → B → C` 多级链式串行拆图**。反复把上一轮输出图当成下一轮输入会导致误差逐代累积：

- **高清地图**：逐渐出现摩尔纹、高频噪点、色偏和边缘发虚；
- **像素地图**：像素网格被反复重采样，边缘变糊、丢失 1px 锐度与轮廓线。

**正确做法（基于原图并行/独立补拆）**：当一次 6 层装不下全部类别，或局部需要单独精细拆出时，**每次都重新以未修改的原始源图（`--source original_map.png`）发起新任务**，将 `Layer 0` 的 `role` 设为 `"foreground"` 跳过重复背景层，再通过文字描述、`marks` 或 `--region` 精准提取剩余目标。

---

## 二、标准执行流程（5 步落地）

以下命令默认从 `<skill-dir>` 运行，或在外部工作目录给脚本加上 `<skill-dir>/` 前缀。

### Step 1：先检视原图并盘点分组

1. 先检查原图分辨率与通道；如果是像素图，导出局部 4× 最近邻放大图肉眼确认是否为真 1px 网格：
   - 若为“伪像素”图（像素块被模糊放大或抗锯齿），先对 `meowa.py pixel pixelate --source raw_map.png ...` 运行 `--quote` 确认积分并执行还原，将还原后的干净 1px 图作为本次拆分的原始源图（这属于前置归一化，不算串行拆图）。
2. 必要时叠加 `0.0 ~ 1.0` 归一化坐标网格查看原图，盘点全部元素，按“**同类合并、遮挡分层**”原则规划 2–6 个图层（超过 6 类则拆成多轮、全部基于同一张原图并行调用）。

### Step 2：编写 `layers.json`（由底到顶 `z_index: 0..N-1`）

编写要点：
- **底层背景层**（`role: "background"`）要明确列出**保留哪些地形**，同时明确列出**需要移除并补绘哪些前景**。
- **每个前景层**（`role: "foreground"`）按画面方位把归属物体写具体，避免模糊泛称（写明各方位上的具体物体比只写“所有树/所有道具”稳定得多）。
- 有遮挡紧邻的物件分属不同层（例如紧贴建筑的桥梁、招牌或装饰物放道具层，建筑本体放建筑层）。

示例 `layers.json`（以下为某中式庭院地图的 5 层结构示例，请按你的实际输入地图改写各层名称与提示词）：

```json
[
  {
    "z_index": 0,
    "role": "background",
    "name": "地形背景",
    "prompt": "Clean terrain base map showing only grass ground, dirt garden soil beds, stone cobblestone paths, the central stone plaza, cliff rocks, waterfalls, river water, and clouds. Remove all buildings, stone platforms, bridges, courtyard walls, trees, bamboo, bushes, ferns, crops, mushrooms, lanterns, incense burner, stone tablets, crystals, fences, and water lilies, cleanly inpainting the occluded grass, soil, rock, and water."
  },
  {
    "z_index": 1,
    "role": "foreground",
    "name": "建筑",
    "color": "#ef4444",
    "prompt": "All architectural buildings and masonry walls: the main hall with its stone terrace and steps, the upper-right two-story pavilion, the left octagonal gazebo with front wooden stairs, the lower archway gate with wide stairs, and the grey brick courtyard wall around the right garden.",
    "marks": []
  },
  {
    "z_index": 2,
    "role": "foreground",
    "name": "树木",
    "color": "#3b82f6",
    "prompt": "All trees across the map: the three dark-green pine trees (upper-left, bottom-left, lower-right), the three pink cherry blossom trees (upper-right, far-left, bottom-left), and the leafy tree on the far right edge.",
    "marks": []
  },
  {
    "z_index": 3,
    "role": "foreground",
    "name": "竹林与灌木",
    "color": "#10b981",
    "prompt": "All bamboo clusters, bushes, ferns, and garden plants: all tall green bamboo clumps, all round green bushes and fern tufts, plus the planted herbs and mushrooms inside the right garden.",
    "marks": []
  },
  {
    "z_index": 4,
    "role": "foreground",
    "name": "家具与道具",
    "color": "#f59e0b",
    "prompt": "All furniture, props, and decorative objects: the three stone lanterns, the bronze incense burner with rising smoke, the two carved stone steles, all four blue crystal clusters along the riverbanks, the two wooden bridges crossing the river, the wooden garden fences, and all floating lotus flowers with lily pads.",
    "marks": []
  }
]
```

> 若某局部需要精准框选或涂抹，只需在对应前景层的 `"marks"` 中填入 `{"type":"rect","bbox":[x1,y1,x2,y2]}` 或 `{"type":"brush","points":[[x,y],...],"stroke_width":0.04}`（必要时用 `"type":"erase"` 扣洞）。

### Step 3：先 `--quote` 估价，再提交 `tools layer-split`

```bash
# 1. 免费估价，确认层数与积分消耗（可同时对比 1K 与 2K 报价）
python3 <skill-dir>/meowa.py tools layer-split \
  --source map.png \
  --layers @layers.json \
  --style-mode pixel \
  --resolution 2K \
  --quote

# 2. 确认报价后提交（将 --max-credits 设为核准上限，建议带 --idempotency-key；长任务可用 --no-wait 搭配 meowa.py wait <job_id>）
python3 <skill-dir>/meowa.py tools layer-split \
  --source map.png \
  --layers @layers.json \
  --style-mode pixel \
  --resolution 2K \
  --max-credits 120 \
  --idempotency-key map-split-pass1 \
  --output-dir ./outputs/layers
```

> - 高清地图把 `--style-mode pixel` 改为 `--style-mode hd`。
> - **实际输出目录与文件命名**：`meowa.py` 会在 `--output-dir` 下创建一个任务子目录（形如 `./outputs/layers/image_layer_split-<job前8位>/`），内含 `final_outputs.json` 与按索引命名的 PNG（例如 `01_output_0.png`、`02_output_1.png`…）。`layers.json` 中的 `name` **不会**写入文件名或下载元数据，下游脚本应读取该子目录下 `final_outputs.json` 中的 `outputs[].path`，按顺序与 `layers.json` 由底到顶一一对应（有背景层时第 1 个为背景层）。

### Step 4：本地零成本切出独立资产 PNG + 坐标清单

先从 Step 3 生成的任务子目录读取 `final_outputs.json` 中的 `outputs[].path`，取出各前景层路径，再分别执行本地切分（纯 Python 标准库，零积分）：

```bash
# 假设 JOB_DIR=./outputs/layers/image_layer_split-<job前8位>
# 按 final_outputs.json 中 outputs[].path 顺序对应 layers.json（索引 0 为背景，1..4 为各前景层）
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/02_output_1.png" --min-component-area 1 --output-dir ./outputs/assets/buildings
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/03_output_2.png" --min-component-area 1 --output-dir ./outputs/assets/trees
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/04_output_3.png" --min-component-area 1 --output-dir ./outputs/assets/plants
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/05_output_4.png" --min-component-area 1 --output-dir ./outputs/assets/props
```

- 每个子目录会输出独立透明 PNG 与 `final_outputs.json`（含各部件 `components[].bbox: [left, top, right, bottom]`，右/下开区间），引擎按 `(left, top)` 摆回底图即可原位还原。
- **阈值参数说明**：`split-components.py` 默认 `--min-component-area 16`、`--alpha-threshold 8`，会忽略小于 16px 的孤立像素与极淡半透明像素。像素地图或需要保留细小孤立像素时，请显式传 `--min-component-area 1`（按需调整 `--alpha-threshold`）。
- **离散像素碎片合并注意**：`split-components.py` 仅会自动合并“外接框完全落在父块内部”的小碎片，**不提供**按质心距离或语义归组的功能。对于飘散在物体上方的烟雾/粒子、多段分离式构件或成组小植物：
  - 不要用粗暴矩形硬裁（容易把紧邻其他物体的 1–2px 切进来）；
  - 可把这类复合资产单独拆一层，或由 Agent 编写轻量本地脚本，先做严格 8-连通域提取，再按**质心距离或语义区域归组**合并属于同一物件的连通块，并输出合并后的透明 PNG 与自定义总清单（如 `manifest.json`）。

### Step 5：AI 视觉 Review、局部精修与双版本交付

与原图存在轻微像素差异是正常现象（例如原图中的地面投影、环境光影和接触遮挡，在拆成可独立移动的资产后自然会减弱或消失）。**量化差值指标仅用于辅助定位问题区域，最终质量必须以 AI 亲自放大审图、确认每个组件实际可用为准**：

1. **图层回贴一致性（坐标自检）**：将切分出的所有独立单件 PNG 按 `final_outputs.json`（或你合并后的总清单）中的 `components[].bbox` 左上角 `(left, top)` 重新贴回空白画布，验证与对应前景层在**所用 alpha / 面积阈值下逐像素一致**，确认无漏件、错位或截断。
2. **幻觉物件与跨层重复检查**：将每个前景层叠加在原图上，核查是否有**同一物件被重复拆进两层**（如紧贴建筑的附属楼梯同时出现在建筑层与道具层）或**原图不存在的幻觉小物件**（如偶发多出的小灌木/杂物），发现后在本地删除冗余连通块并同步更新清单。
3. **原图视觉还原度与缩放铁律**：按 `Layer 0 → Layer N-1` 顺序叠回全图，结合像素差图（可放大 3× 差值可视化）与深浅棋盘格逐层检视底层补绘与前景边缘。看整体构图时可以缩小总览，但**判断像素清晰度、检查锯齿与执行局部精修时，必须以 ≥1× 整数倍最近邻放大（1× / 2× / 3× / 4×，`NEAREST` / `image-rendering: pixelated`）查看**，避免因缩小重采样误判“发糊”。
4. **允许 AI 自主精修与局部补拆**：
   - **像素地图**：若拆分造成局部轮廓破损、半透明杂边、残留毛刺、少量粘连或内容小缺损，AI **可以直接用代码二次切分、清理边缘并逐像素修补轮廓与局部内容**（保持原图色板与最近邻硬边，修完立即放大复查）。
   - **高清地图**：若出现严重局部缺口、规则结构断裂或明显脏边，可清理边缘，必要时**绘制矢量 SVG 光栅化叠合修补**。
5. **双版本交付策略**：
   - 若执行了本地精修/补画，**默认同时保留并交付两个版本**（云端原始拆分版 `raw` + AI 精修版 `refined`）供用户对比选用；
   - 若用户要求**完全托管**且只需一份最终交付物，则直接交付经视觉验收后的**最佳版本**。

---

## 三、常见问题速查

| 问题现象 | 根因 | 处理方式 |
| --- | --- | --- |
| 像素图拆完边缘发糊或像素大小不均 | 原图本身是放大过的伪像素图，或漏传 `--style-mode pixel` | 先对原图运行 `meowa.py pixel pixelate`（先 `--quote`）还原 1px 网格，再把产物作为源图传 `--style-mode pixel` 拆分 |
| 1px 小纹理（铭文、窗格、精细小道具）略有散乱 | 复杂像素地图用了 `1K`，像素表达空间不足 | 改用 `--resolution 2K`（先用 `--quote` 确认报价，细纹理保真度显著提升） |
| 某两个相邻物体粘在同一张单件 PNG 里 | 两个物体放在了同一前景层且像素相触 | 把两者分到不同前景层，或对其中一个基于**原始源图**加 `marks` 单独补拆 |
| 飘散的烟雾/粒子、成组小植物被切成多张碎片 | 严格连通域按不相连像素分割，脚本仅合并被父框包含的碎片 | 单独放一层，或用本地脚本基于严格连通块按质心/语义归组合并同一物体，不要用硬矩形跨像素裁剪 |
| 拆了好几轮后整张图变糊或出现摩尔纹 | 多级串行把上一轮输出图当下一轮输入连续拆 | 停止串行；补拆/增层全部重新指向**原始源图**（`role: "foreground"`）配合 `marks` / `--region` 拆分 |
