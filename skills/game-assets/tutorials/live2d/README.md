# Live2D 混合分层与柔体物理制作指南（PNG + SVG + 自主切分）

本教程自包含完整脚本、内置通用播放器（含吹风机交互物理、**一键导出标准分层 PSD**、**导出便携 ZIP 资源包**）与验收门禁，用于将一张正面角色立绘（透明底 PNG 最佳，尺寸 `W×H`）制作为可预览、可导入 **Live2D Cubism Editor / Photoshop** 或外部引擎渲染的混合分层资产。

> **立即体验内置样例**：直接用浏览器打开 [examples/index.html](examples/index.html)（或 [examples/hybrid_showcase/preview.html](examples/hybrid_showcase/preview.html)），打开底部「吹风机」体验不同克重材质的物理差异（内置样例展示 `metal_chain` / `cape` / `long_hair` / `silk_ribbon` 4 档对比，引擎共支持 8 档材质），也可直接测试「导出 PSD」与「导出压缩包」。
>
> **大文件按需读取提示（节省上下文）**：如果不做 Live2D 任务，**不要读取本目录任何文件**。即使在执行 Live2D 任务时，也只需按需阅读本文件及 `references/`，以下体积较大的内置运行件**直接通过命令行运行或浏览器打开即可，不要读入上下文**（除非需要排查脚本自身故障）：
> - `examples/hybrid_showcase/preview.html`（~202 KiB，含内嵌图层的单文件离线演示）
> - `scripts/player/*.js`（`player.js` / `physics.js` / `exporters.js` / `mesh.js`，合计 ~155 KiB，由 `build_preview.py` 自动打包）
> - `scripts/check_rig.py`（~45 KiB，直接作为门禁命令行运行）

---

## 一、三轨混合分层原则

不要只靠单一工具硬拆，按部件特性组合三种手段：

1. **云端智能拆层 PNG（`meowa.py tools layer-split`）**：负责**存在遮挡补底（inpainting）的大面积质感部件**（后发、披风、围巾、身体、脸底、前发发簇、服饰、金属链条、手持道具），提取像素对齐的原生质感，再用内置 LBS 网格与柔体物理驱动。
2. **纯矢量 SVG**：负责**高精密面部微件**（双眼七件套 `sclera/iris/highlight/lashes_upper/lashes_lower/brow` 与口型 `mouth_closed/mouth_open`，可选极细高光/呆毛），用路径插值眨眼与眼裂裁剪视线，避免贴图拉伸模糊；按真实 `zIndex` 与 PNG 交错叠放（例如 PNG 刘海压在 SVG 眉眼之前）。
3. **模型视情况自主本地切分（`scripts/split-components.py` 或 Python 连通域/掩码）**：同一拆层输出里若包含互不接触的成对部件（如左右鬓发、双马尾、左右耳坠链、双丝带、双肩饰），或边界干净的无遮挡局部，直接本地按连通域/掩码切为独立 `W×H` 透明 PNG 并清理重叠残影——**零积分、像素无损**。

> **铁律**：绝不手写替代播放器动画 JS，也不做自动扫图绑骨；模型亲手编写 `rig.json`，再由 `tutorials/live2d/scripts/build_preview.py` 打包内置通用播放器。

---

## 二、五步流水线

下文记 `<skill-dir>` 为 `game-assets` 技能目录，`<live2d-dir>` 为 `<skill-dir>/tutorials/live2d`，`<work>` 为中间工作目录，`<out>` 为角色交付目录（建议 `<work>/character`）。

```text
1 量母图写 spec.json → 2 三轨混合分层（PNG + SVG + 本地切分）→ 3 手写 rig.json 柔体物理
  → 4 build_preview.py 生成离线 preview.html（含 PSD/ZIP 导出）→ 5 check_rig.py 门禁验收与打包
```

### Step 1 · 分析母图与量测眼睛（`spec.json`）

1. 审视母图并规划部件清单与交错 `zIndex`（详见 [references/layering-contract.md](references/layering-contract.md)）。
2. 用网格放大图精量双眼**可见**虹膜框 `iris_box` 与眼裂上下沿 `opening`（`R` = 角色右眼 = 画面左侧）：
   ```bash
   python3 <live2d-dir>/scripts/eye_grid.py --image <母图.png> --box x0 y0 x1 y1 --out <work>/eye_R.png
   ```
3. （可选）生成整图画布坐标网格并读取 `alpha_bbox`，方便手写骨骼点位：
   ```bash
   python3 <live2d-dir>/scripts/rig_grid.py --image <母图.png> --out <work>/rig_grid.png --step 50
   ```
4. 写出 `<work>/spec.json`（格式见 [references/layering-contract.md](references/layering-contract.md) 与 [examples/hybrid_showcase/spec.json](examples/hybrid_showcase/spec.json)）。

### Step 2 · 三轨混合分层（智能拆层 + 自主切分 + SVG 五官）

#### A. 云端智能拆层（`tools layer-split`）
- **先查额度再估价**：提交付费任务前先核对余额并用 `--quote` 查价；任务超时只用 `poll` / `wait` 恢复原 `job_id`，**绝不重复提交**（更多拆层细节见 [../layer-split/character-layer-split.md](../layer-split/character-layer-split.md)）。
  ```bash
  # 1) 查剩余额度（0 积分）
  python3 <skill-dir>/meowa.py account credits

  # 2) 万能拆层（由底到顶 2–6 层；透明角色第 0 层设 "role":"foreground"）
  python3 <skill-dir>/meowa.py tools layer-split --source <母图.png> \
    --layers @<work>/layers_pass1.json --style-mode hd --resolution 1K --quote

  # 3) 局部高精拆层（--region 归一化框聚焦头部/发饰，集中分辨率预算）
  python3 <skill-dir>/meowa.py tools layer-split --source <母图.png> \
    --region 0.22,0.04,0.78,0.48 --layers @<work>/layers_head.json \
    --style-mode hd --resolution 1K --output-dir <work>/split_head
  ```
- 超过 6 个 PNG 部件时分多轮拆分（优先基于母图配合 `--region` / `marks`，复杂子层最多再拆一级），每次 2–6 层；每层提示词写明保留项、排除项与被遮挡区补全。
- **头发与头饰拆分经验**：
  - **常规（默认推荐）**：先将刚性头饰（发冠/发夹/珍珠链）从头发中单独拆出避免随发丝拉伸；大块外轮廓后发留给 `back_hair`，前发按自然发簇拆 **3–5 撮**（如顶发底发、左/中/右刘海、左右鬓发）即可，配合独立骨链便能呈现自然层次。
  - **进阶（可选）**：仅当角色前发极密或希望获得“一撮一撮”吹风分缕手感时，再对前发区域跑 1K `--region` 二次拆层（按 `final_outputs.json` 中的 `metadata.output_bbox` 无损回贴原画布，并清掉与鬓发的重叠残影），不必每张图都大规模碎拆。
- **模型自主本地切分**：当某拆层包含互不接触的左右成对部件（如左右鬓发、双马尾、左右耳坠链、双丝带、双肩饰），直接调用免费脚本切分为紧裁剪子图，再按 `final_outputs.json` 中的 `components[].bbox` 回贴回 `W×H` 透明画布（`check_rig.py` 要求全部最终 PNG 与母图同尺寸）：
  ```bash
  python3 <skill-dir>/scripts/split-components.py <拆层图.png> --output-dir <work>/components
  # split-components.py 输出紧裁剪 PNG + bbox，按 (bbox[0], bbox[1]) 贴回 W×H 透明画布：
  python3 -c 'import json; from pathlib import Path; from PIL import Image
  m = json.loads(Path("<work>/components/final_outputs.json").read_text())
  for c in m["components"]:
      canvas = Image.new("RGBA", tuple(m["source_size"]), (0, 0, 0, 0))
      canvas.paste(Image.open(Path("<work>/components") / c["file"]), (c["bbox"][0], c["bbox"][1]))
      canvas.save(f"<out>/layers/{Path(c[\"file\"]).stem}.png")'
  ```
- **仅在**被遮挡区补底不净或边缘需精修时，定向补用 `tools edit` / `tools remove-bg`；所有最终 PNG 须为完整画布尺寸 `W×H`（RGBA 透明背景）并存为 `<out>/layers/<id>.png`。

#### B. 精密五官 → 纯矢量 SVG
- 必备面部部件：`face`（PNG 或 SVG）、`mouth_closed`、`mouth_open`，以及左右眼七件套 `sclera_R/L`、`iris_R/L`、`highlight_R/L`、`lashes_upper_R/L`、`lashes_lower_R/L`、`brow_R/L`；可选 `nose` 与细小高光/呆毛。
- 每个 SVG 须为 `viewBox="0 0 W H"` 的纯矢量（禁止 `<image>`、`feImage`、`data:` 与任何外部 URL），放 `<out>/layers/<id>.svg`：
  - 每侧定义一个 `<clipPath id="aperture_R">` / `aperture_L`（内含 `<path id="ap_R">` 或 `<ellipse id="ap_R">`），裁剪眼白、虹膜、高光；左右眼各自使用真实画布正坐标，**禁止**对 `aperture_L` / `gazeL` 套 `scale(-1 1)` 负缩放镜像；
  - 虹膜与高光置入 `class="gazeR"` / `class="gazeL"` 组内，且虹膜画完整（被上睫毛遮住的部分也画出来），保证视线移动不露空；
  - `mouth_open.svg` 不写内联 `display:none`，由播放器按 `mouth` 参数自动切换。
- 在 `rig.json` 中按真实遮挡顺序安排 `zIndex`，使 PNG 刘海/鬓发自然压在 SVG 眉眼之上。

#### C. 常见角色 Case 速查

| 常见类型 / 部件 | 分层与绑骨处理要点 |
|---|---|
| **刚性头饰（发冠/发夹/礼帽/耳机/犄角）** | 从头发中单独拆出成层，挂 `group: "head"`、不挂柔体骨链，避免随发丝拉伸变形 |
| **前发刘海与鬓发** | 常规拆 **3–5 撮**（进阶可用 `--region` 逐缕拆），保持默认 `"blendMode": "isolated"` 各自独立绑骨，不绑 `sheet` |
| **双马尾 / 双鬓 / 左右耳坠与丝带** | 可先同层智能拆出，再用本地连通域切分为 `_R` / `_L` 独立层并独立绑骨，省积分且支持局部吹动 |
| **宽披风 / 围巾 / 长裙 / 宽袖 / 宽后发** | 单图层布置 **2–4 条平行骨链**，设 `"blendMode": "sheet"` + 共享 `"sheetGroup"`，防止交叉翻面 |
| **金属链条 / 珍珠坠 / 怀表链 vs 丝带 / 羽毛** | 严格按克重选材质：重质用 `metal_chain` / `heavy_tassel`，轻质用 `silk_ribbon` / `feather`，禁止金属选轻材质 |
| **眼镜 / 面具 / 眼罩 / 半遮刘海** | 眼镜框/镜片放在眼部之上、前刘海之下且不套眼裂裁剪；被眼罩或刘海半遮的眼睛仍保持完整结构，由更高 `zIndex` 自然遮挡 |
| **呆毛 / 弹性兽耳 / 翅膀 / 尾巴** | 呆毛与兽耳尖选 `antenna` 属 `head` 组；翅膀/尾巴置 `body` 底层（`zIndex` 低于身体）按材质选 `feather` / `long_hair` / `soft_cloth` |
| **异色瞳 / 竖瞳 / 半眯眼 / 泪珠 / 特殊口型** | 在 SVG 眼嘴层直接精绘；半眯眼用 `apertureOpenPath` 严格贴合母图可见虹膜框 `iris_box` |
| **像素风 vs 高清立绘** | 高清用 `--style-mode hd`；像素风用 `--style-mode pixel`，提示词写清保留连续 1px 不透明硬边轮廓 |

### Step 3 · 手写 `rig.json` 与克重准确的柔体物理

按 [references/rig-and-physics.md](references/rig-and-physics.md) 亲手编写 `<out>/rig.json`（v2 Schema），定义 `canvas`、`groups`、`parts`（`kind: "png" | "svg"`）、`eyes`、`mouth`、`chains` 与 `idle`。

- **材质克重铁律**：8 档预设为 `metal_chain`、`heavy_tassel`、`cape`、`long_hair`、`soft_cloth`、`silk_ribbon`、`feather`、`antenna`。金属链条、金饰、重坠饰必须用 `metal_chain` 或 `heavy_tassel`。
- （可选只读核查）叠加骨链与胶囊影响半径到单层 PNG 上肉眼确认：
  ```bash
  python3 <live2d-dir>/scripts/rig_grid.py --image <out>/layers/cape_back.png --rig <out>/rig.json --part cape_back --out <work>/rig_check_cape.png
  ```

### Step 4 · 构建离线预览（内置 PSD & 压缩包一键导出）

```bash
python3 <live2d-dir>/scripts/build_preview.py --dir <out> [--title "<角色名>"]
```

- 纯 Python 3 标准库即可运行，生成 100% 离线单文件 `<out>/preview.html`（直接 `file://` 打开，零外部请求）。
- 内置通用播放器包含：
  - 交互式可拖拽/调角/5 档风力**吹风机玩具**、自然微风、鼠标视线跟随、眨眼/张嘴开关、骨骼与三角网格调试视图与中英文切换；
  - **导出 PSD**：纯浏览器离线生成标准 8-bit RGB（内嵌 sRGB ICC 配置）分层 `.psd`（PackBits RLE 压缩、每层紧凑边界、`mouth_open` 默认隐藏、`iris`/`highlight` 保留完整未裁切虹膜像素并以 Photoshop 剪贴蒙版附着于不透明 `sclera`）。在 Photoshop / Photopea / CLIP STUDIO PAINT 中可直接打开编辑；导入 **Live2D Cubism Editor** 后，在检视器中将 `sclera_R/L` 对应 ArtMesh 的 ID（可先重命名或直接复制其 `ArtMeshN` ID）填入 `iris_R/L`、`highlight_R/L` 的 Clipping ID 即可完整驱动视线（不会因静态裁切导致下看露空）；
  - **导出压缩包（ZIP）**：纯浏览器离线打包 `rig.json`（`parts[].file` 与归档路径严格一致）、全部原始 `layers/*.{png,svg}`、`manifest.json`（含完整 8 档 `materialPresets` 物理参数）与 `README.md`（附共享 `<defs>` / `clipBy` / `mouth_open` 外部渲染规范），可直接用于其他游戏引擎或外部渲染器。

### Step 5 · 浏览器门禁验收与打包（`check_rig.py`）

先在 `<out>/notes.md` 写好初版部件清单（`files` 门禁会校验它存在），再运行完整门禁：

```bash
python3 <live2d-dir>/scripts/check_rig.py \
  --dir <out> --master <母图.png> --spec <work>/spec.json --qa <work>/qa
```

- 必看验收产物：`qa/report.json`、`qa/board_compare.png`、`qa/board_eye_R.png`、`qa/board_eye_L.png`、`qa/board_physics.png`。
- 任一项 FAIL 或肉眼发现错层/眼形偏差/物理失真，回到 Step 2/3 修正 → 重跑 `build_preview.py` → 重跑 `check_rig.py` 直至全部 PASS（禁止放宽阈值或改 `spec.json` 迁就画稿）。
- 全部通过后补全 `<out>/notes.md` 的眼部与物理实测摘要，加 `--package` 输出交付 ZIP：
  ```bash
  python3 <live2d-dir>/scripts/check_rig.py \
    --dir <out> --master <母图.png> --spec <work>/spec.json --qa <work>/qa \
    --package <交付目录>/<角色>-live2d.zip
  ```

---

## 三、本地依赖说明

- **`build_preview.py`**：仅需 **Python 3 标准库**（零额外安装）。
- **`eye_grid.py` / `rig_grid.py`**：Python 3 + `Pillow` + `numpy`。
- **`scripts/player/test_physics.mjs`**：仅需 **Node.js 18+**（运行 `node --test <live2d-dir>/scripts/player/test_physics.mjs`）。
- **`check_rig.py` 浏览器门禁**：Python 3（`numpy`、`Pillow`）+ **Node.js 20+**（锁定的 `playwright-core 1.65.2` 要求 `>=20`）+ 本机 Chrome/Chromium（可通过 `CATGEN_CHROME` 指定路径）。**请将无头驱动安装到技能目录外的缓存目录**（切勿在 `<skill-dir>` 内运行 `npm ci`，避免 `node_modules` 混入技能目录）：
  ```bash
  mkdir -p ~/.cache/meowa-live2d-qa
  cp <live2d-dir>/scripts/qa/package.json <live2d-dir>/scripts/qa/package-lock.json ~/.cache/meowa-live2d-qa/
  npm --prefix ~/.cache/meowa-live2d-qa ci
  ```
  `check_rig.py` 默认按 `$MEOWA_LIVE2D_QA_DIR` → `~/.cache/meowa-live2d-qa` 顺序查找，也可通过 `--qa-node-dir <dir>` 显式指定。
