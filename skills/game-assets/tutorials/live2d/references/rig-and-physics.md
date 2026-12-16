# `rig.json` v2 Schema 与柔体物理指南

本技能中，模型**亲手编写** `rig.json`（禁止自动扫图绑骨脚本），再由 `scripts/build_preview.py` 绑定内置物理引擎与通用播放器。可用只读辅助工具 `scripts/rig_grid.py --image <图层.png> --rig <out>/rig.json --part <id> --out <检查图.png>` 叠加肉眼核查骨链位置与胶囊影响半径。

## 1. 完整 `rig.json` v2 Schema 与示例

```json
{
  "version": 2,
  "canvas": [320, 420],
  "groups": {
    "body": {
      "pivot": [160, 390],
      "breathY": -2.2,
      "breathScaleY": 0.008
    },
    "head": {
      "parent": "body",
      "pivot": [160, 228],
      "swayDeg": 1.6,
      "nodY": 1.0
    }
  },
  "parts": [
    { "id": "back_hair", "file": "layers/back_hair.png", "kind": "png", "zIndex": 0, "group": "head", "pivot": [160, 120], "blendMode": "sheet" },
    { "id": "cape_back", "file": "layers/cape_back.png", "kind": "png", "zIndex": 1, "group": "body", "pivot": [160, 240], "blendMode": "sheet", "meshCols": 12, "meshRows": 10 },
    { "id": "body", "file": "layers/body.png", "kind": "png", "zIndex": 2, "group": "body", "pivot": [160, 320] },
    { "id": "face", "file": "layers/face.png", "kind": "png", "zIndex": 3, "group": "head", "pivot": [160, 165] },
    { "id": "sclera_R", "file": "layers/sclera_R.svg", "kind": "svg", "zIndex": 4, "group": "head", "clipBy": "aperture_R" },
    { "id": "iris_R", "file": "layers/iris_R.svg", "kind": "svg", "zIndex": 5, "group": "head", "clipBy": "aperture_R" },
    { "id": "hair_bangs", "file": "layers/hair_bangs.png", "kind": "png", "zIndex": 18, "group": "head", "pivot": [160, 95] },
    { "id": "gold_chain_R", "file": "layers/gold_chain_R.png", "kind": "png", "zIndex": 19, "group": "head", "pivot": [96, 178] },
    { "id": "silk_ribbon_L", "file": "layers/silk_ribbon_L.png", "kind": "png", "zIndex": 20, "group": "head", "pivot": [224, 150] }
  ],
  "eyes": {
    "range": { "lookX": [-5, 5], "lookY": [-3, 3] },
    "R": {
      "apertureId": "aperture_R",
      "apertureShapeId": "ap_R",
      "gazeClass": "gazeR",
      "lidUpperId": "lashes_upper_R",
      "lidLowerId": "lashes_lower_R",
      "browId": "brow_R",
      "apertureOpenPath": "M 106 164 Q 126 144 146 164 Q 126 184 106 164 Z",
      "apertureClosedPath": "M 106 168 Q 126 168 146 168 Q 126 168 106 168 Z",
      "lidUpperOpenPath": "M 104 164 Q 126 142 148 164",
      "lidUpperClosedPath": "M 104 168 Q 126 170 148 168"
    },
    "L": {
      "apertureId": "aperture_L",
      "apertureShapeId": "ap_L",
      "gazeClass": "gazeL",
      "lidUpperId": "lashes_upper_L",
      "lidLowerId": "lashes_lower_L",
      "browId": "brow_L",
      "apertureOpenPath": "M 174 164 Q 194 144 214 164 Q 194 184 174 164 Z",
      "apertureClosedPath": "M 174 168 Q 194 168 214 168 Q 194 168 174 168 Z",
      "lidUpperOpenPath": "M 172 164 Q 194 142 216 164",
      "lidUpperClosedPath": "M 172 168 Q 194 170 216 168"
    }
  },
  "mouth": {
    "closedId": "mouth_closed",
    "openId": "mouth_open"
  },
  "chains": [
    {
      "id": "cape_L",
      "partId": "cape_back",
      "group": "body",
      "material": "cape",
      "sheetGroup": "cape",
      "pinRoot": true,
      "radius": 46,
      "points": [[92, 236], [82, 286], [74, 342], [68, 398]]
    },
    {
      "id": "cape_C",
      "partId": "cape_back",
      "group": "body",
      "material": "cape",
      "sheetGroup": "cape",
      "pinRoot": true,
      "radius": 46,
      "points": [[160, 238], [160, 290], [160, 346], [160, 400]]
    },
    {
      "id": "cape_R",
      "partId": "cape_back",
      "group": "body",
      "material": "cape",
      "sheetGroup": "cape",
      "pinRoot": true,
      "radius": 46,
      "points": [[228, 236], [238, 286], [246, 342], [252, 398]]
    },
    {
      "id": "earring_chain_R",
      "partId": "gold_chain_R",
      "group": "head",
      "material": "metal_chain",
      "pinRoot": true,
      "radius": 24,
      "points": [[96, 178], [96, 208], [96, 238], [96, 268]]
    },
    {
      "id": "ribbon_L",
      "partId": "silk_ribbon_L",
      "group": "head",
      "material": "silk_ribbon",
      "pinRoot": true,
      "radius": 32,
      "points": [[224, 152], [236, 198], [248, 246], [258, 294]]
    }
  ],
  "idle": {
    "loopSeconds": 6.0,
    "blinkIntervalSec": 3.8,
    "gazeWander": true,
    "ambientWind": { "speed": 65, "angleDeg": 12, "gustAmp": 0.45, "gustFreqHz": 0.33 }
  }
}
```

### 字段说明

- **`groups`**：层级刚体变换。支持 `parent` 级联、`pivot: [x, y]`、`breathY`、`breathScaleY`、`swayDeg`、`nodY`。`head` 组还会响应交互鼠标视线轻微转头。
- **`parts`**：必须按 `zIndex` 严格递增排列。
  - `id`：唯一部件标识；`file`：相对交付目录路径（`layers/...`）；`kind`：`"png"` 或 `"svg"`；`zIndex`：递增整数。
  - `group`：所属刚体组；`pivot`：参考枢轴 `[x, y]`；`clipBy`（SVG 部件）：引用 `<clipPath id>`（如 `"aperture_R"`）。
  - `blendMode`（PNG 柔体部件）：默认 `"isolated"`（单链或互不相连的多束发/饰品）；宽幅连续整片布料或整片后发设为 `"sheet"`。
  - `meshCols` / `meshRows`：可选手动指定 LBS 网格分辨率（默认按长宽比自适应 8–14）。
- **`eyes`**：支持路径插值眨眼（`apertureOpenPath`/`apertureClosedPath`、`lidUpperOpenPath`/`lidUpperClosedPath`）与椭圆压缩眨眼（`openCenterY`、`openRy`、`closedY`）两种模式；`range` 指定 `lookX`/`lookY` 可用平移范围。
- **`chains`**：每条柔体骨链含 `id`、`partId`、`group`（通常与部件一致）、`material`（8 档之一）、`points`（从根到梢 `>= 2` 个 `[x, y]` 画布像素点，建议 4–6 点）、`radius`（胶囊影响半径，默认 38）、`pinRoot`（默认 `true`，将 `points[0]` 严格钉死在父组）、可选 `sheetGroup` 与 `overrides`。

## 2. 八档物理材质预设对照表

物理引擎按真实质量与迎风面积分离计算空气动力（风力与面积/段长成正比，重力与惯性与干质量 `mass` 成正比，法向附加流体质量 `addedMass` 塑造飘带空气阻力感但不歪曲静力平衡角）。

| `material` | 中文 | `mass` | `windCatch` | 微风(140 px/s) 表现 | 强风(750–850 px/s) 表现 | 适用部件 |
|---|---|---:|---:|---|---|---|
| `metal_chain` | 金属链条 | `6.5` | `0.26` | 几乎垂坠不动（~1–3°） | 沉重单摆（~14–24°），关风迅速回落 | 金银链条、金属耳坠、怀表链、刀剑挂坠 |
| `heavy_tassel` | 垂坠流苏 | `3.2` | `0.62` | 轻微晃动（~5–8°） | 稳重摆荡，尾端略沉（`massTipRatio=1.3`） | 粗绳流苏、玉佩穗、厚穗饰、皮带扣端 |
| `cape` | 厚重披风 | `1.9` | `0.92` | 舒缓起伏（~13–18°） | 饱满鼓风掀动，带空气阻尼与滞后 | 斗篷、宽大披风、大衣下摆、厚重外套 |
| `long_hair` | 顺滑长发 | `1.3` | `0.58` | 柔和飘逸（~10–16°） | 发根硬挺、发梢灵动飞扬（根梢刚度衰减） | 长后发、鬓发、马尾、长刘海 |
| `soft_cloth` | 轻柔布料 | `1.0` | `0.88` | 轻盈波动（~22–30°） | 明显飘卷，柔软翻折 | 百褶裙摆、轻纱衣袖、围巾、围裙 |
| `silk_ribbon` | 真丝飘带 | `0.45` | `0.95` | 明显飘扬（~40–52°） | 高扬翻飞，带强空气托举波浪感（`addedMass=1.45`） | 丝带、发带、轻薄绶带、仙气飘纱 |
| `feather` | 轻盈羽毛 | `0.28` | `0.92` | 极易浮起（~44–56°） | 羽轴有弹性、羽尖极轻（低重力比 `0.24`） | 羽毛头饰、羽翼装饰、毛绒尾尖 |
| `antenna` | 弹性呆毛 | `0.55` | `0.58` | 弹跳微晃（~20–28°） | 强根部弯曲刚度（`rootEI=4.5e6`），迅速回弹 | 呆毛、触角、竖耳尖、翘起发簇 |

> **关键警示**：选材质看实物克重，不要把所有垂饰都标成 `silk_ribbon`。特别是金属链条与金属挂坠，若误标为 `silk_ribbon` 或 `feather`，不仅视觉发飘失真，还会直接触发门禁 `physics_mass_order` FAIL。

### 可选 `overrides` 微调键

仅在预设略有偏差时少量覆盖（所有值须为合法有限数，质量与比例类须 `> 0`，阻尼/风阻类须 `>= 0`）：
- 质量分布：`mass`、`massTipRatio`、`massTaperPower`、`gravityScale`
- 弯曲刚度与阻尼：`rootEI`、`eiTipRatio`、`eiTaperPower`、`bendDamping`、`maxAngleDeg`
- 气动与惯性：`windCatch`、`normalDrag`、`linearDrag`、`tangentDragRatio`、`addedMass`、`airDamping`、`worldInertia`

## 3. 多链整片模式（`blendMode: "sheet"` + `sheetGroup`）

宽披风、大裙摆、围巾、宽阔后发若只放 1 条骨链，左右边缘会僵硬或变形扭曲；若放多条独立骨链而不耦合，风吹时相邻链容易交叉折叠导致网格翻面。**注意：`sheet` 只适用于连续整片布料或整片后发；前发刘海与鬓发应按发簇拆成独立图层并保持默认 `"isolated"`，不要用 `sheet` 把一排刘海绑成一块布。**正确做法：

1. 在该 PNG 部件上设 `"blendMode": "sheet"`（可选 `"meshCols": 12, "meshRows": 10`）；
2. 沿布料宽度从左到右等距手工布置 **2–4 条平行骨链**（根节点沿肩线/领口/发际线排布，且 `pinRoot: true`）；
3. 为这几条骨链填相同的 `"sheetGroup"`（例如 `"cape"` 或 `"back_hair"`），物理引擎会自动建立横向纬线约束与防交叉投影，使整片布料既能随吹风机局部鼓起，又永不撕裂或打结。
4. 节点数建议 **4–5 个点**（3–4 段），段长约 40–70 px；节点尽量沿实际像素中线分布，根点紧贴衣领或发根，确保根部边缘无缝锚定。
