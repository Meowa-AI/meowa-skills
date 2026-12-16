# 端到端：像素风格帧动画

流程：**角色设计 → 高清设计转像素／直接像素生成 → 像素母版验收 → 动画制作 → 像素成品复核**。静态素材任务完成母版验收即可，不自动进入动画阶段。

本篇集中说明像素路线的功能区别、取舍和验收。角色设计读[角色设计](character-design.md)，姿态、画布、首尾帧、生成及整理读[动画制作](animation-production.md)，两者均供高清和像素复用。认证、预算、执行授权、任务恢复与最终产物边界遵循[运行与产物规则](../../references/running-and-outputs.md)。

## 1. 角色设计

按[角色设计教程](character-design.md)确定概念、参考用途、造型、画法和画幅。区分开放探索与严格复刻，先让角色轮廓和核心特征成立，再转换或制作动画。

设计不必先生成高清图：可直接把已确定的概念交给像素生成；也可先探索高清造型，验收后转换。高清先行是可选准备，不保证优于直接像素生成。已有满意设计时不重新发散。

## 2. 高清设计转像素或直接像素生成

先读[高清图像转像素](../hd-to-pixel.md)，按参考图、角色比例、目标尺寸和批量需求选路线。已有满意的设计时，可直接生成像素图或转绘现有参考。为动画准备小尺寸母版时，先确认全身完整、轮廓清楚、色块易读。转绘提示词只补必须保留的外观和姿势。需要大幅改姿势时，按[通用姿态准备](animation-production.md#1-准备动作姿态与首尾帧)处理。

在已授权预算内，路线尚未确定时，可选一个代表概念，直接像素与高清先行各生成 1～2 张小样。并排比较造型、像素质感、真实尺寸和关键细节，交给用户选择。记录提示词、模型、参考与参数；同时更换多个条件时，差异可能来自多个因素。已有认可路线时直接沿用。

下列示例使用 `<skill-dir>/meowa.py`（`<skill-dir>` 为本 Skill 所在目录），`<...>` 为待替换值。下一步输入从任务子目录的 `final_outputs.json` 获取，`--output-dir` 指向输出根目录。

### 方案 1：通用生成像素风格 → 完美像素化

先以风格和角色设计为目标，不在提示词里承诺最终精确尺寸：

```bash
python3 <skill-dir>/meowa.py image generate \
  --model image-2.5 \
  --prompt "像素风格，单个全身银甲骑士，红色披风，侧面持剑，轮廓清晰，纯色背景，无文字" \
  --resolution 1K --aspect-ratio 1:1 \
  --output-dir ./outputs/knight-design
```

可将模型换成 `nano-banana` 或 `nano-banana-3` 比较设计效果；需要保持已有形象时加 `--ref <reference.png>`。选出满意的角色图，再做完美像素化：

```bash
python3 <skill-dir>/meowa.py pixel pixelate \
  --source <approved-pixel-style-character.png> \
  --output-dir ./outputs/knight-pixelated
```

逐个角色处理，检查网格、轮廓和真实尺寸。检测可能失败或得到不适合动画的尺寸；此时重新选择角色路线，不把普通缩小当成完美像素化。详见 [像素清理](../../references/pixel-and-hd-assets.md)。

### 方案 2：高清设计（可选）→ 像素模板

想先探索造型时，用通用生成把设计做满意：

```bash
python3 <skill-dir>/meowa.py image generate \
  --model image-2.5 \
  --prompt "高清游戏角色设计，单个全身银甲骑士，红色披风，侧面持剑，轮廓清楚、色块简洁、减少碎纹理，纯色背景，无文字" \
  --output-dir ./outputs/knight-hd-design

python3 <skill-dir>/meowa.py pixel templates
python3 <skill-dir>/meowa.py pixel templates --category large
```

从当前目录中选择角色或怪物模板（含常规 `char_*` / `monster_64_*` / `monster_128_*` 及 `--category large` 的 `large_*` / `xlarge_*`；返回 `supports_auto_grid: true` 的模板，含 32px+ 内置模板，均可加 `--model nano-banana-3` 启用 V2 自适应原生透明网格）。展示候选的风格、尺寸和预览；用户已指定模板则直接使用，否则遵循 [模板选择规则](../../references/capability-routing.md#2-non-negotiable-selection-rules)，不要猜模板名。

```bash
python3 <skill-dir>/meowa.py pixel template-generate \
  --template <chosen-character-template> \
  --prompt "单个银甲骑士，红色披风，侧面持剑，保留参考图的盔甲和配色" \
  --ref <approved-hd-character.png> \
  --output-dir ./outputs/knight-template
```

已有参考图可以直接传入，不必先生成高清图。没有参考图时，省略 `--ref`，并把需求改为独立的角色描述，纯提示词也能驱动模板。模板输出已经像素化，不再串联 `pixel pixelate`。

### 方案 3：精确像素生成，自定义宽高

```bash
python3 <skill-dir>/meowa.py pixel exact-size \
  --prompt "单个侧面银甲骑士，红色披风，简洁色块，减少盔甲碎纹理" \
  --width 48 --height 80 \
  --output-dir ./outputs/knight-custom-size
```

要保持已有角色形象，可用 `--ref <character-3d.png>` 传入高清 3D 风格参考；面积 `>96×96` 时优先试 `--model nano-banana-3`（支持免费原生 `--remove-bg standard`）。用于单个对象，不用于资产包。固定模板的风格、尺寸和数量都匹配时可优先方案 2；也可用本方案对照。验收实际尺寸和角色比例，不能仅凭传入宽高就宣布成功。详见 [精确像素生成](../../references/pixel-and-hd-assets.md)。

### 方案 4：自由画布（`pixel general`）与大尺寸像素模板

需要自由构图的大画布时使用 `pixel general`（支持 `--view standard|top-down|isometric` 与可选 `--model`，默认 `4:3`，无 `--size` 参数）；若要按固定大尺寸比例（如 512×256）批量出图，优先在 `pixel templates --category large` 中选择对应的 `large_*` / `xlarge_*` 模板走方案 2：

```bash
python3 <skill-dir>/meowa.py pixel general \
  --prompt "单个全身重甲骑士，复杂披风和盔甲，像素风格，纯色背景" \
  --view standard --aspect-ratio 3:4 \
  --output-dir ./outputs/knight-freeform
```

可选比例以当前 `--help` 为准；需要参考图可加 `--ref`。自由画布不保证角色占满画面或任意指定像素宽高；大图能否进入 Pixel 动画按[像素动画约束](#3-动画制作与像素专属约束)判断。

### 像素母版验收与路线固定

- **实际尺寸与主体占比：** 检查文件宽高、内容边界、头身比、留白与完整入框。64、96、128px 按辨识度和用途比较，不按越大越好排序，也不把小角色放在大空画布中冒充目标尺寸。
- **像素表现：** 看网格、色块、轮廓、碎纹理和关键特征在目标尺寸是否可读。预览用最近邻整数倍放大，不平滑或缩小；普通缩小高清图不能代替像素生成。
- **设计还原与透明：** 检查身份、脸、配色、武器／尾巴等必要轮廓、装备位置、动作变化、裁切和实际 alpha。改提示词、模型或输入后重新验收；不凭参数已传入就宣布成功。
- **比较与复用：** 保留编号、原件和参数，说明按同倍数比较真实像素大小，还是用不同整数倍显示成相近大小。选定后记录参考、简化方法、提示词、模型、模板、目标尺寸和后处理，后续复用；只在需求或效果变化时局部重试。排查与设计比较方法见[设计验收](character-design.md#4-验收并固定设计)。

模板、精确像素等像素工作流的输出不再重复完美像素化；通用生成的像素风格图则需检查并完成必要的像素化。母版不合格时回到对应生成路线，不靠动画补救静态缺陷。

## 3. 动画制作与像素专属约束

母版通过后，按[通用动画制作流程](animation-production.md)先确认背景用途。采用绿幕时，**填充绿幕前必须先去背景并验收透明边缘**，避免原背景和杂边被带入动画，造成大量边缘残留；已有干净透明图无需重复抠图。姿态编辑后也要重新检查，具体按[动画输入背景准备](animation-production.md#先准备透明角色图再填充绿幕)执行。

1. [姿态与首尾帧](animation-production.md#1-准备动作姿态与首尾帧)：万能编辑使用 `--style-mode pixel`；先验收动作起始姿势，变身或特效需要限定终点时准备尾帧。
2. [画布与留白](animation-production.md#2-按动作方向选择画布与留白)：按动作轨迹决定比例、四向空间、角色尺度与锚点；同段首尾帧尺寸一致，不同动作无需套同一最大方形画布。
3. [生成小样](animation-production.md#4-生成小样高帧率与分辨率)：使用 `meowa.py anim v2 --style-mode pixel`，按背景与用途选择高帧率及去背景方案；提高生成分辨率可改善动作清晰度和像素稳定性，不需要先放大角色原始像素。
4. [动作验收](animation-production.md#6-动画校验先整体动作与画布再看细节)：先看整体动作、运动范围和裁切，再看角色稳定与局部像素；代表小样通过后才扩展同类动作。
5. 按用途做[连续动作或分段拼接](animation-production.md#5-连续动作与分段拼接)、[循环整理](animation-production.md#7-循环动作整理)，最后[抠图与交付](animation-production.md#8-抠图复核和交付)。同一角色整套交付前，必须按[跨动作锚点验收](animation-alignment.md)检查连续切换，有 padding 偏移时用固定平移加边矫正，已对齐则不重复处理。

**Pixel 输入尺寸与留白：** V2 最终输入最长边（含留白）不超过 320px。可动画角色内容尽量在 128×128 内；64px 角色可优先尝试 128×128 以内的动作画布，再按实际动作调整，不作为硬性尺寸。旧入口 Standard／Advanced 的限制不同，见[帧动画参数说明](../../references/frame-animation.md)。超限大图应回到模板或精确像素路线准备适合动画的版本；若要保留超大图，可明确选择 HD 动画并另验收像素边缘，不能静默切换。

**Pixel 处理与最终复核：** 加留白不重采样角色，不通过平滑缩小腾空间。裁帧或裁边时保持原像素、整段一致的画布和锚点，不逐帧紧裁造成抖动。抠图检查硬边、绿色残边及半透明特效，不能把有意义的软 alpha 全部二值化。用最近邻整数倍预览并按实际游戏尺度判断像素抖动、轮廓和细节稳定性；再核对尺寸、帧数、时序、循环和独立音频，登记验收后的最终产物。

导出到指定目录时，按[动画导出](animation-export.md)区分游戏与宣传用途；宣传用像素图可另存邻近采样放大版，游戏资源按项目要求导出。
