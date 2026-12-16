# Model Selection Guide (Required for Cloud Image Gen / Edit)

Read this guide together with [capability-routing.md](capability-routing.md) whenever selecting a `--model` for cloud image generation or editing. Pure free offline tasks (`vfx/`, `sfx/`, `scripts/`) and non-image tasks (audio, planning) do not need this file.

> **No `--model` option on a workflow?** That means Meowa has already locked the best model for that task or runs Meowa's own in-house model (e.g., Frame Animation V2, self-developed matting, Perfect Pixelation, map/tileset pipelines) — no model selection is needed.

---

## 1. Nano Banana Family

| Model | CLI `--model` Value | Characteristics & When to Use |
|---|---|---|
| **Nano Banana 2.1** | `nano-banana` | Previous-generation model. Art rendering can occasionally feel slightly nicer than Nano Banana 3, and it retains the highest grid stability on small `<96px` pixel sprites, but it is outperformed by Nano Banana 3 on everything else (no native transparency, weaker editing/precision). **Generally do not choose it** unless a command does not yet accept `nano-banana-3`, or you specifically need small `<96px` `pixel exact-size` stability. |
| **Nano Banana 3** *(Flagship)* | `nano-banana-3` | **Recommended first choice (or at least worth trying first) for most tasks that support it.** Supports free native transparent backgrounds (`--remove-bg standard`), native 2–6 layer splitting, high-precision spatial editing, custom sizes (`pixel exact-size >96×96`), and Pixel V2 adaptive grids (`pixel template-generate`). Note: CLI defaults mirror the Meowa web UI (`nano-banana` / `image-2.5`), so pass `--model nano-banana-3` explicitly where supported (except `<96px` `pixel exact-size`). |

### Efficiency vs. Cost-Saving Hybrid Workflow (Antigravity, Flow, Gemini, etc.)

- **For maximum efficiency, quality, and first-try consistency, generate directly inside Meowa:** Meowa's workflows include tuned prompt engineering, perspective/size templates, layout grids, and style-reference handling out of the box. Calling raw external image APIs or general-purpose apps typically requires extra manual prompt tuning, retries, and post-cleanup to reach the same game-ready standard.
- **Optional cost-saving via external built-in quotas:** Apps such as **Antigravity**, **Flow**, and **Gemini** often include built-in Nano Banana 3 quotas. If saving Meowa credits matters more than one-shot speed, you can generate base illustrations, concept variations, or style-consistent extra sprites in those apps (for example, passing an approved Meowa asset as a reference image to keep art style consistent), then bring the result back into Meowa for **Perfect Pixelation** (`meowa.py pixel pixelate`), **palette unification** (`scripts/palette-remap.py`), **layer splitting** (`tools layer-split`), or **frame animation** (`anim v2`).
- **If you (the agent) are running inside Antigravity:** Antigravity ships with built-in Nano Banana 3 image generation — when budget-sensitive or doing open-ended visual exploration, you can draft with the built-in Nano Banana 3 first and then hand off into Meowa's specialized pixel/splitting/animation/map pipelines; when optimizing for turnaround speed and template consistency, run directly in Meowa.

---

## 2. GPT Image 2.5 / 2.6

| Model | CLI `--model` Value | Characteristics & When to Use |
|---|---|---|
| **GPT Image 2.5** | `image-2.5` | Essentially the same still-image capability as 2.6, **cheaper overall** — prefer `image-2.5` over `image-2.6` for static images unless you specifically want 2.6 or animated GIF output. |
| **GPT Image 2.6** | `image-2.6` | Same core still capability as 2.5, plus supports native animated GIF generation (`image generate --model image-2.6 --output-format gif`). |

- **Native transparency (`--remove-bg standard`):** Both 2.5 and 2.6 support free native transparent backgrounds on `image generate`, `tools edit`, `tools clone`, `hd template-generate`, and `ui generate` (`none|standard` only; fallback to opaque incurs 0 removal charge). **Exception:** on `pixel exact-size`, `image-2.5 --remove-bg standard` runs post-matting and incurs extra removal credits (only `--model nano-banana-3` waives removal credits on `pixel exact-size` and Pixel V2 templates). Always confirm live cost with `--quote`.
- **Important prompt rule:** Whenever requesting a transparent background on GPT Image 2.5/2.6, **explicitly write "transparent background" (and "no drop shadow") in the prompt** — otherwise semi-transparent hazy/foggy halo patches can appear around the subject.

---

## 3. Head-to-Head Comparison

| Dimension | Nano Banana (`nano-banana-3` / `nano-banana`) | GPT Image (`image-2.5` / `image-2.6`) |
|---|---|---|
| **Art Style & Cleanliness** | Cleaner, crisper linework and silhouettes out of the box. | Often looks more modern and richer aesthetically, **but** excessive fine detail and extra lines can sometimes look busy or slightly "dirty" — raising `--quality` (`detailed` / `ultimate`) improves cleanliness. |
| **Edit Precision & Layer Splitting** | High spatial accuracy; minimal positional drift; natively powers 2–6 layer splitting (`tools layer-split`). | Lower precision on surgical edits; prone to positional shift or shape distortion when splitting/extracting objects. |
| **Native Transparency** | `nano-banana-3` offers free native `--remove-bg standard` across supported image/edit/clone/HD/UI and `pixel exact-size` / Pixel V2 commands (`nano-banana` 2.1 does not). | Both `image-2.5` and `image-2.6` offer free native `--remove-bg standard` on `image generate`, `tools edit`, `tools clone`, `hd template-generate`, and `ui generate` (always specify transparent background in prompt). On `pixel exact-size`, `image-2.5 --remove-bg standard` adds standard matting credits — check `--quote`. |

### Pixel-Art Performance Rankings

- **Grid / Pixel Stability:** `Nano Banana 2.1 (nano-banana)` > `Nano Banana 3 (nano-banana-3)` > `GPT Image 2.5/2.6 (image-2.5/2.6)`
- **Art Style Diversity:** `GPT Image 2.5/2.6` > `Nano Banana 3` > `Nano Banana 2.1`
- **Overall Pixel Recommendation:** **`Nano Banana 3`** > `GPT Image 2.5/2.6` = `Nano Banana 2.1`

> **Size nuance on `pixel exact-size`:** For small sprites `<96px`, avoid `nano-banana-3` and use `nano-banana` or `image-2.5`; for areas `>96×96` (and for `pixel template-generate` Pixel V2 adaptive grids), prefer `nano-banana-3`. See [../tutorials/pixel-game-guide.md](../tutorials/pixel-game-guide.md) and [../tutorials/hd-to-pixel.md](../tutorials/hd-to-pixel.md).

---

## 4. CLI `--model` Support Matrix

Check this matrix before passing `--model` so calls never fail validation:

| Command | Accepted `--model` Values | Default |
|---|---|---|
| `image generate` | `image-2.5`, `image-2.6`, `nano-banana`, `nano-banana-3` | `image-2.5` |
| `pixel template-generate` | `image-2.5`, `image-2.6`, `nano-banana`, `nano-banana-3` *(triggers Pixel V2; check template `supports_auto_grid` / `supported_config_keys`)* | template default |
| `pixel exact-size` | `nano-banana`, `nano-banana-3` *(prefer `>96×96`)*, `image-2.5` | `nano-banana` |
| `pixel general` | `image-2.5`, `image-2.6`, `nano-banana` | server default |
| `pixel pindou` | `nano-banana` only | server default |
| `hd template-generate` | `image-2.5`, `image-2.6`, `nano-banana`, `nano-banana-3` | `image-2.5` |
| `tools edit` | `image-2.5`, `image-2.6`, `nano-banana`, `nano-banana-3` | `pixel`: `nano-banana`; `hd`: `image-2.5` |
| `tools clone` | `image-2.5`, `image-2.6`, `nano-banana`, `nano-banana-3` | `image-2.5` |
| `tools upgrade` | `nano-banana`, `image-2.5` | `pixel`: `nano-banana`; `hd`: `image-2.5` |
| `tools seamless-loop` | `nano-banana`, `nano-banana-3` | server default |
| `ui generate` | `image-2.5`, `image-2.6`, `nano-banana`, `nano-banana-3` | `image-2.5` |
| `ui smart-split` | `default`, `image-2.5`, `image-2.6`, `nano-banana` | `default` |
| `maps expand` / `expand-export` | `nano-banana`, `nano-banana-3`, `image-2.5` | `nano-banana` |
| `spine generate` | 2-head: `image-2.5`, `image-2.6`; 4-head slim: `image-2.5`, `nano-banana` | `image-2.5` |
| `spine part-edit` / `full-reskin` / `full-reskin-estimate` | `nano-banana`, `image-2.5` | `nano-banana` |
| All other commands (`anim`, `tools layer-split`, `tools remove-bg`, `maps` tilesets, `audio`, etc.) | *(No `--model` flag — optimal or Meowa in-house model is locked automatically)* | auto |
