# 角色与换装分层拆分指南（Character Layer Split）

本教程面向**将角色立绘或像素角色拆分为可独立替换、叠加或驱动的透明部件层**（如后披风/后发、主体内搭、前披肩/外衣、腰带/武器/饰品、四肢与头部局部分层），核心工具为云端 `meowa.py tools layer-split` 与本地免费脚本 `scripts/split-components.py`。

> 地图与大场景批量分层见 [map-layer-split.md](map-layer-split.md)；参数定义见 [../../references/image-tools.md](../../references/image-tools.md#universal-split-tools-layer-split)。

---

## 一、核心原则

### 1. 第 0 层设 `"role": "foreground"`，跳过无用背景层

`tools layer-split` 默认将第 0 层视为背景层（`role: "background"`）。拆角色透明部件时：
- **支持透明源图**：直接传入透明底 PNG 即可（无需先垫白底）。
- **必须显式设置 `"role": "foreground"`**：把 `z_index: 0`（最底层部件，如后披风、后发或披肩背面）设为 `"role": "foreground"`，即可跳过背景层，避免浪费额度生成空白/纯色底图。

### 2. 高清与像素区别对待，像素角色务必写清描边归属

- **高清角色**传 `--style-mode hd`；**像素角色**传 `--style-mode pixel`（若源图是外部放大过的“伪像素”图，先对 `meowa.py pixel pixelate` 运行 `--quote` 并还原为 1px 硬边网格，再以还原产物作为原始源图）。
- **明确描边归属**：拆小尺寸像素角色（如 64×64）的外套、披肩或腰带时，如果不写清描边归属，前景部件边缘（尤其是下摆）容易丢失深色轮廓线。应在前景层提示词中明确要求**保留原有连续 1px 不透明外轮廓、不要半透明羽化边**，并在底层躯干/内搭层写明**移除上层衣物并干净补全被遮挡的服装/身体**。
- **分辨率选择**：常规单人角色先用 `--quote` 对比 `--resolution 1K` 与 `2K` 报价；小部件密集或细节复杂时优先 `2K` 或配合 `--region` 聚焦局部。

### 3. 何时用纯文字，何时用 `marks` 与 `--region`

- **层级清晰、色块分离的换装拆分 → 纯文字即可**：按由底到顶顺序，在每层 `prompt` 写清“保留什么 / 排除什么 / 被遮挡区如何补全”。
- **细长部件、同色重叠或成对局部部件 → 加 `marks` 标注**：
  - 在对应前景层使用归一化 `[0, 1]` 坐标的 `rect`、`brush` 和 `erase` 引导（例如用画笔沿手臂、刘海或特定饰品走线）。
  - `marks` 绑定当前源图构图；换新角色图时必须清空或重新标注。
- **头部、五官、手部等小占比精细部位 → 用 `--region` 局部高精拆分**：
  - 传入 `--region x1,y1,x2,y2`（归一化坐标）、JSON 对象 `{"bbox":[...],"marks":[...]}` 或 `@region.json`，将完整 1K/2K 分辨率预算集中到该局部区域，不修改原图。
  - 任务元数据会返回 `source_size: [W, H]` 与 `output_bbox: [left, top, right, bottom]`（右/下开区间，单位为原图像素），下游可直接按 `(left, top)` 精确贴回原画布。

### 4. 超过 6 个部件的多轮拆分边界

单次 `tools layer-split` 输出 **2–6 层**。当角色需要超过 6 个部件时：
- **优先从原始源图分轮并行拆**：每轮都以未修改的原始源图（`--source character.png`）配合 `--region` 或 `marks` 提取不同部位，所有层设为 `"role": "foreground"`。
- **最多允许对子层再拆一级**：仅当复杂角色部位需要基于已拆出的大块子层继续细分（例如从已提取的头部子层再细拆发饰/局部配件）时，允许再拆**一级**；**严禁 `A → B → C` 多级链式串行拆图**，避免重采样模糊与边缘劣化。
- **不重叠成对部件可合层搭车**：左右互不接触的部件（如双臂、左右耳饰、成对护腕）可先合并在同一前景层拆出，再用本地免费的 `scripts/split-components.py` 按连通域切分为左右独立 PNG，节省积分。

---

## 二、标准执行流程

### Step 1：按遮挡顺序编写 `layers.json`（由底到顶 `z_index: 0..N-1`）

编写要点：
- 全部图层均显式写 `"role": "foreground"`。
- 每层写明：**只保留哪些部件 + 排除哪些部件 + 被遮挡区域如何补全**；像素小图前景外衣/饰品层显式声明保留清晰 1px 描边。

示例 `layers.json`（以下为某像素弓箭手 4 层换装拆分示例，请按你的实际角色改写）：

```json
[
  {
    "role": "foreground",
    "name": "后披风",
    "z_index": 0,
    "prompt": "Only the long olive green cape hanging BEHIND the character from the shoulders down to the calves. Complete the hidden cloth behind the torso and legs. No front collar, body, bow or arrows.",
    "marks": []
  },
  {
    "role": "foreground",
    "name": "角色与内搭",
    "z_index": 1,
    "prompt": "The complete character in the brown long-sleeved tunic, trousers and boots, hair, hands, bow and arrows. Remove all green cape fabric, front mantle, waist belt and pouches. Fill covered areas with matching plain brown clothing. Preserve the exact pose, face, hair and outlines.",
    "marks": []
  },
  {
    "role": "foreground",
    "name": "前披肩",
    "z_index": 2,
    "prompt": "Only the visible short green shoulder mantle and neck clasp in FRONT of the shoulders and upper chest. Preserve cutouts for hair and face. No long back cape or body. Include the original opaque dark pixel outline in this layer, keeping a crisp continuous one-pixel contour along shoulders, neckline, clasp and lower hems with no feathered edges.",
    "marks": []
  },
  {
    "role": "foreground",
    "name": "腰带与腰包",
    "z_index": 3,
    "prompt": "Only the brown waist belt, buckle and attached leather pouches across the waist. No hands, tunic, trousers, body or cloak.",
    "marks": []
  }
]
```

### Step 2：先 `--quote` 估价，再提交拆分

```bash
# 1. 全身部件估价（高清角色将 --style-mode pixel 改为 hd）
python3 <skill-dir>/meowa.py tools layer-split \
  --source character.png \
  --layers @layers.json \
  --style-mode pixel \
  --resolution 1K \
  --quote

# 2. 确认报价后提交（将 --max-credits 设为核准上限）
python3 <skill-dir>/meowa.py tools layer-split \
  --source character.png \
  --layers @layers.json \
  --style-mode pixel \
  --resolution 1K \
  --max-credits 60 \
  --idempotency-key char-split-pass1 \
  --output-dir ./outputs/char-layers
```

如需对头部/脸部等小区域做局部高精拆层，附加 `--region`：

```bash
python3 <skill-dir>/meowa.py tools layer-split \
  --source character.png \
  --region 0.25,0.05,0.75,0.45 \
  --layers @head-layers.json \
  --style-mode hd \
  --resolution 1K \
  --quote
```

> **输出目录与命名**：`meowa.py` 会在 `--output-dir` 下创建任务子目录（形如 `./outputs/char-layers/image_layer_split-<job前8位>/`），保存 `final_outputs.json` 与按索引命名的 PNG（`01_output_0.png`、`02_output_1.png`…）。`layers.json` 的 `name` 不会写入文件名，下游应读取 `final_outputs.json` 中的 `outputs[].path` 按底到顶顺序与 `layers.json` 对应。

### Step 3：（可选）本地切分同层互不接触的成对部件

若某一层同时包含互不接触的左右部件（如双臂、双饰品），用免费本地脚本切为独立 PNG 与像素坐标（`final_outputs.json` 中的 `components[].bbox`）：

```bash
python3 <skill-dir>/scripts/split-components.py "$JOB_DIR/03_output_2.png" \
  --min-component-area 1 \
  --output-dir ./outputs/char-parts
```

### Step 4：合图验收与局部精修

1. **逐层叠合检查**：按 `z_index` 从底到顶叠回画布，与原图并排比对；像素角色必须在 `≥1×` 整数倍最近邻放大下（`NEAREST` / `image-rendering: pixelated`）检查像素对齐与 1px 描边连续性。
2. **检查遮挡补全与串层**：单独隐藏前景衣物/饰品层，确认底层躯干/内搭补绘自然且无残留边缘；检查前景层边缘无漏描边或多余杂点。
3. **局部修补与版本留存**：若某层出现轻微轮廓缺口或边缘残留，可补充描边约束后基于原图单轮重拆，或在本地清理杂边/逐像素精修；做了本地精修时，默认同时交付 `raw`（云端原始拆分）与 `refined`（精修版）供对照（全托管只需单版时交付验收最佳版）。
