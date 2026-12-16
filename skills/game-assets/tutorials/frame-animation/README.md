# 帧动画实战教程导航

按当前所处阶段**只读取对应 1 篇教程**，不要一次性预加载全目录。CLI 参数与命令规格见 [../../references/frame-animation.md](../../references/frame-animation.md)。

## 生产阶段路线图

```text
1. 角色母版定稿 ──→ 2. 选择动画生成路线 ──→ 3. 节奏与组合后处理 ──→ 4. 跨动作对齐与导出 ──→ 5. 接入游戏
```

| 阶段 | 教程 | 适用场景 |
|---|---|---|
| **1. 角色设计** | [character-design.md](character-design.md) | 从概念或参考图确定 Pixel / HD 角色外观、画幅、透明母版与二阶段形态 |
| **1b. 像素端到端** | [pixel.md](pixel.md) | 像素角色的 4 条母版路线、像素尺寸约束与动画全流程衔接 |
| **2a. 3D 骨骼多向动画（人形首选）** | [../../references/frame-animation.md](../../references/frame-animation.md#3d-skeleton-animation-anim-skeleton) | 人形基本动作首选 `anim skeleton-search` + `anim skeleton`（推荐开启镜像模式画质更高；稳定性：`single` > `4dir` > `8dir`；服务端自带 AI 提示词润色） |
| **2b. 常规帧动画 V2（高自由度）** | [animation-production.md](animation-production.md) | 首帧/首尾帧准备、动作画布与四向留白、AI 提示词润色（`anim v2-prompt`）、分辨率/高帧率、循环整理、逐帧验收与抠图 |
| **2c. 参考视频 / 白模试玩 + 全能参考** | [mannequin-motion.md](mannequin-motion.md) | 用网上找的动作视频或 3D 白模试玩视频驱动角色动作（`anim omni-ref-prompt` → `anim omni-ref`） |
| **2d. 大型静态像素图拆层动画** | [large-pixel-animation.md](large-pixel-animation.md) | 大尺寸复杂像素角色/载具拆层局部做动画与逐帧修线（推荐强视觉模型如 Astra 3 / Fable 5.2；小精灵优先 `anim skeleton` / `anim v2`） |
| **3. 节奏与组合后处理** | [../frame-animation-postprocess/README.md](../frame-animation-postprocess/README.md) | 动作正确但手感偏慢（[speed-and-trim.md](../frame-animation-postprocess/speed-and-trim.md)）或投掷/合击实时拼装（[combo-assembly.md](../frame-animation-postprocess/combo-assembly.md)） |
| **4a. 跨动作锚点对齐** | [animation-alignment.md](animation-alignment.md) | 同一角色多套动作交付前统一脚底/身体根锚点与画布 padding，消除切换瞬移 |
| **4b. 交付导出** | [animation-export.md](animation-export.md) | 区分游戏资源与宣传/社媒资源导出（WebP、精灵表、整数倍放大、合入音效 MP4） |
| **5. 接入游戏** | [../game-integration/frame-animation.md](../game-integration/frame-animation.md) | 元数据、锚点与根位移、状态机与取消、命中判定、打击感、像素渲染与实机验收 |
