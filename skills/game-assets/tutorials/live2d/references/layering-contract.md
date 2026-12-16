# Live2D 混合分层契约

本契约定义混合分层（PNG 质感部件 + 纯矢量 SVG 五官 + 模型自主本地切分 + `rig.json` v2 柔体物理）的交付结构、拆层实践与 `scripts/check_rig.py` 全部门禁阈值。

## 1. 坐标系与交付目录

- **统一像素坐标系**：母图宽高 `W × H` 即画布坐标 `[0, W] × [0, H]`。
  - 所有 PNG 部件必须为 `W × H` 的 RGBA 透明背景图（部件位于自身真实画布像素位置，便于像素零误差叠回）。
  - 所有 SVG 部件必须声明 `viewBox="0 0 W H"`。
  - 角色左右按**角色自身视角**：`R` = 角色右眼/右侧（画面左边），`L` = 角色左眼/左侧（画面右边）。
- **交付目录 `<out>` 必备文件**：
  - `layers/<id>.png` / `layers/<id>.svg`：与 `rig.json` 中 `parts[].file` 一一对应，禁止路径越界（`..` 或绝对路径）。
  - `rig.json`：层级、分组、眼嘴控制、物理骨链与待机配置（完整 Schema 见 [rig-and-physics.md](rig-and-physics.md)）。
  - `preview.html`：由 `scripts/build_preview.py --dir <out>` 生成的 100% 离线单文件播放器（含离线 PSD 导出与便携 ZIP 导出）。
  - `notes.md`：部件清单（id、类型、中文说明、所属分组/材质）以及 `qa/report.json` 中的还原度、眼部尺寸与物理指标核对记录。

## 2. 必备面部部件与 SVG 眼嘴挂钩

以下部件 id 为硬性必备（其余部件使用 `snake_case`，按可独立运动的粒度拆分）：

| 部件 id | 推荐介质 | 说明 |
|---|---|---|
| `face` | PNG 或 SVG | 完整脸底与颈部（被刘海/眼部遮挡处补齐，不挖眼洞） |
| `sclera_R` / `sclera_L` | SVG | 眼白，受 `clipPath#aperture_R/L` 裁剪 |
| `iris_R` / `iris_L` | SVG | 完整虹膜（被睫毛遮挡部分亦画全），置于 `.gazeR` / `.gazeL` 内并受 `aperture_R/L` 裁剪 |
| `highlight_R` / `highlight_L` | SVG | 眼部高光，置于 `.gazeR` / `.gazeL` 内并受 `aperture_R/L` 裁剪 |
| `lashes_upper_R` / `lashes_upper_L` | SVG | 上睫毛与上眼睑线；支持路径插值眨眼（推荐）或垂直下落 |
| `lashes_lower_R` / `lashes_lower_L` | SVG | 下眼睑与下睫毛 |
| `brow_R` / `brow_L` | SVG | 眉毛，随眨眼与视线上下微动 |
| `mouth_closed` / `mouth_open` | SVG | 闭嘴与张嘴形态；**不要**在 `mouth_open.svg` 内写 `display:none`，由播放器按 `mouth` 自动显隐 |

### SVG 眼部挂钩规范
1. **共享 `<defs>` 眼裂裁剪与全局唯一 ID**：在 `sclera_R.svg`（或任意眼部 SVG）的 `<defs>` 中定义 `<clipPath id="aperture_R"><path id="ap_R" d="..."/></clipPath>`（或 `<ellipse id="ap_R" cx="..." cy="..." rx="..." ry="..."/>`），`L` 侧同理。播放器会自动将各 SVG 中的 `<defs>` 提升到共享 `<defs>` 容器中，确保所有眼部图层都能引用 `url(#aperture_R)`。**不同 SVG 文件中的 `<defs>` 子元素 ID（如渐变 `irisGrad_R` / `irisGrad_L`）必须各自唯一**，跨文件同 ID 但内容不同会被静态门禁直接拦截；同时 `sclera_R/L` 应使用不透明填充铺满眼裂，保证导出 PSD 时眼部剪贴蒙版与预览一致。
2. **路径插值眨眼（推荐）**：在 `rig.json` 的 `eyes.R/L` 中提供节点拓扑完全一致的 `apertureOpenPath` / `apertureClosedPath`（以及 `lidUpperOpenPath` / `lidUpperClosedPath`），播放器在 `blink ∈ [0, 1]` 之间平滑插值路径数值，闭眼时眼裂压成零面积闭合弧线，彻底遮住虹膜与高光（残留 ≤ 2%）。
3. **视线平移组与正坐标**：虹膜与高光元素（或包裹它们的 `<g>`）必须带 `class="gazeR"` / `class="gazeL"`，且外层通过 `rig.json` 的 `"clipBy": "aperture_R"` 或元素自身 `clip-path="url(#aperture_R)"` 裁剪，使视线平移始终限制在眼裂内部。左右眼须各自使用真实画布正坐标，**禁止**对 `aperture_L` 或 `gazeL` 套用 `scale(-1 1)` 负缩放镜像。
4. **交错 Z 序**：将 `hair_bangs.png`、`hair_side_R/L.png` 等前发 PNG 放在比 SVG 眉眼更高的 `zIndex`，通用播放器自动拆分连续切片，让 PNG 刘海自然覆盖在 SVG 眉眼之上。
5. **纯矢量约束**：`layers/*.svg` 中严禁 `<image>`、`<feImage>`、`data:` URI、跨文件 `href`/`src`、外部 `url()`、`@import`、`@font-face`、`<link>`、`<script>` 与非命名空间 `http(s)://`。

## 3. 智能拆层与模型自主本地切分实践

- **分层批次（2–6 层 / 轮）**：`meowa.py tools layer-split` 的 `--layers` 按**由下到上**（背景→后发→披风→身体→脸→前发→饰品）提供 2–6 个对象；无背景透明立绘在首层显式写 `"role": "foreground"` 避免浪费背景层。
- **多轮拆分（>6 个部件）**：
  - 第 1 轮从完整母图拆大块（如 `back_hair`、`cape_back`、`body_clothes`、`head_base`、`front_hair_and_acc`）；
  - 后续轮次优先基于母图配合 `--region` / `marks`，复杂部位最多对大块子层再拆一级，避免 `A → B → C` 多级串行模糊。
- **`--region` 与标记（`marks`）**：
  - `--region x1,y1,x2,y2`（归一化 `[0, 1]`）非破坏性聚焦头部、发饰或局部垂坠件，让完整 1K/2K 分辨率集中在小区域；`final_outputs.json` 中的 `metadata.source_size` 与 `metadata.output_bbox` 用于精确回贴到原画布 `W×H`。
  - 单个图层对象可附归一化 `marks`（`rect` / `brush` / `erase`）指向紧邻部件，提示词中同时写明“保留什么、去除什么、补全被遮挡处”。
- **头发拆分粒度（常规 vs 进阶）**：
  - 常规角色将刚性头饰与头发拆开、外轮廓后发留给 `back_hair`、前发按发簇拆 **3–5 片**（避免一排刘海全糊在同一块上）再结合独立骨链即可满足大多数场景。
  - 若追求更细腻的吹风分缕质感（进阶可选），可对前发子层再跑 1K `--region` 二次拆层成更细发撮，按 `output_bbox` 回贴原画布，并清掉与下层鬓发重复的重叠区，避免动起来出现双影。
- **模型自主本地切分（零积分）**：
  - 同一前景层内互不接触的成对部件（双马尾、左右鬓发、左右耳坠链、双丝带、双肩饰）或边界干净的无遮挡小配件，优先用 `<skill-dir>/scripts/split-components.py`（输出紧裁剪 PNG 与 `final_outputs.json` 中的 `bbox`，再按 `(bbox[0], bbox[1])` 回贴到完整 `W×H` 透明画布）或 Python 连通域/多边形掩码切分为独立 `W×H` 透明图层，既省额度又保持像素无损。
  - 常见角色要点：刚性头饰独立成层不挂发丝柔体；眼镜/面具/眼罩置眼部之上、前刘海之下且不套眼裂裁剪；呆毛与弹性兽耳尖挂 `antenna`（`head` 组）；翅膀与尾巴置 `body` 底层按实物选 `feather`/`long_hair`/`soft_cloth`；像素角色传 `--style-mode pixel` 并写清保留 1px 硬边轮廓。
- **被遮挡区补底与边缘清理**：
  - 明确要求补齐“被前发/披肩/身体遮挡的后发与颈部”，防止角色呼吸、摆头或吹风时露空洞。
  - 若某层仍有局部残影或补底不足，仅针对该层补用 `tools edit` / `tools remove-bg`，切勿整套返工。
  - 提交前先跑 `account credits` 与 `--quote` 核对预算；超时只用 `poll` / `wait` 恢复原 `job_id`，严禁重复提交。

## 4. 规格文件 `spec.json`

作画与拆层前先用 `scripts/eye_grid.py` 量测母图并写出 `<work>/spec.json`：

```json
{
  "canvas": [896, 1200],
  "eyes": {
    "R": {
      "desc": "深蓝渐变虹膜带左上圆高光",
      "iris_box": [376, 225, 420, 276],
      "opening": [225, 277]
    },
    "L": {
      "desc": "深蓝渐变虹膜带左上圆高光",
      "iris_box": [481, 227, 521, 274],
      "opening": [227, 275]
    }
  }
}
```

- `canvas`：`[W, H]`，必须与母图实际像素尺寸及 `rig.json` 完全一致。
- `iris_box`：母图中**可见**虹膜的闭区间外框 `[x0, y0, x1, y1]`（不含被上睫毛遮住的部分）。
- `opening`：可选，虹膜中心列上睫毛下沿到下眼睑的 `[yTop, yBottom]`；也可额外提供 `grid_box: [x0, y0, x1, y1]` 固定眼部看板裁框。

## 5. 门禁对照表（`scripts/check_rig.py`）

| 门禁 ID | 阶段 | 检查内容 | 通过标准 |
|---|---|---|---|
| `files` | 静态 | `rig.json`、`preview.html`、`notes.md` 及全部 `parts[].file` | 全部存在且路径安全无越界 |
| `rig_schema` | 静态 | `canvas`、唯一 `id`、严格单调 `zIndex`、PNG 尺寸、SVG `viewBox`、骨链 `partId`/`material`/`points`/`overrides` | 零错误，材质须属于 8 档预设 |
| `offline_safety` | 静态 | 全部 `layers/*.svg` 与 `preview.html` | SVG 纯矢量无位图；`preview.html` 允许内联 PNG base64，严禁外部 URL/`<script src>`/`<link>`/`@import` |
| `eye_structure` | 静态 | 必备面部部件 + `aperture_R/L` + `gazeR/L` | 全部齐全 |
| `runtime` | 浏览器 | 自动播放 3.5s + 逐帧 `pose` + `partIds` 顺序 | 0 报错、`hasApi == true`、`partIds == rig 顺序` |
| `fidelity` | 浏览器 | 静止帧 `open.png` vs 母图 | 透明母图轮廓 IoU ≥ 0.94 且前景平均 RGB 差 ≤ 28.0/255 |
| `eye_size_R/L` | 浏览器 | 可见虹膜外框（虹膜层减睫毛）vs `spec.json` `iris_box` | 四边误差均 ≤ 3 px |
| `blink_R/L` | 浏览器 | `blink=1` 时虹膜+高光可见像素 / 睁眼像素 | 残留比例 ≤ 2% 且睁眼像素 > 0 |
| `gaze_R/L` | 浏览器 | `look_left→right` 与 `look_up→down` 可见虹膜质心位移 | X 与 Y 均同向且 ≥ 1.0 px |
| `mouth` | 浏览器 | `mouth=0` vs `mouth=1` 像素差（`max\|diff\| > 24`） | 变化像素 > 20 |
| `physics_stability` | 物理 | `wind_breeze`（140 px/s）与 `wind_blast`（750 px/s）下全部骨链 | 全部 `finite == true` 且最大节长误差 `< 0.03` |
| `physics_root_pin` | 物理 | 强风下所有 `pinRoot: true` 骨链的 `rootDriftPx` | `< 1.0 px` |
| `physics_response` | 物理 | 强风下最大梢端位移与画面像素变化 | `max tipDispPx > 1.0 px` 且画面变化 > 20 像素 |
| `physics_mass_order` | 物理 | 同时存在重质（`metal_chain`/`heavy_tassel`）与轻质（`silk_ribbon`/`feather`/`long_hair`/`soft_cloth`）时 | 微风下所有重质（尤其 `metal_chain`）净偏角严格小于轻质最小偏角 |
| `physics_hairdryer_locality` | 物理 | 局部吹风机对准目标骨链 vs 远离反向 | `aimed tipDispPx > away + 1.0` 且 `aimed > 2 × away` |
