# Pixel and HD Assets

Use this manual to create base still assets and Image 2.6 GIFs (`meowa.py pixel`, `hd`, `image`): pixel/HD presets, exact-size pixel sprites, freeform pixel/HD images, pixelation, pixel character action reskin, and Pindou bead art. For model tradeoffs (`nano-banana-3` vs `nano-banana` vs `image-2.5`/`2.6`), see [model-guide.md](model-guide.md). For pixel-art game production rules (sizing, palettes, engine setup, perspectives, external pseudo-pixel conversion), read [../tutorials/pixel-game-guide.md](../tutorials/pixel-game-guide.md) first. For editing, background removal, cloning, upgrades, turnarounds, layer splitting, seamless loops, normal maps, and analysis, see [image-tools.md](image-tools.md).

Run commands as `python3 <skill-dir>/meowa.py ...` and use `--quote` before submitting to check live credit pricing.

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| Discover pixel templates | `pixel templates [--category standard\|large]` | Lists template IDs, output size, count, `auto_grid_presets`, and preview URLs |
| Pixel template generation | `pixel template-generate` | Fixed preset contract; `--model nano-banana-3` enables adaptive V2 native-transparent grids (`1K`/`2K`) on `supports_auto_grid: true` templates (32px+ built-ins; >32px custom) |
| Exact-size pixel object | `pixel exact-size --width W --height H` | One object or single-source redraw (`8..512`, not for packs) |
| Freeform pixel canvas | `pixel general` | Freer pixel canvas (`standard\|top-down\|isometric`, optional `--model`) |
| Themed pixel asset pack | `pixel asset-pack` | Top-down or isometric pack (`1K\|2K`) |
| Pixel character template reskin | `pixel reskin-templates`, `pixel reskin` | Walk/run sheets or selectable workspace actions (append via `--source-job-id`) |
| Standalone pixelation | `pixel pixelate` | Converts existing artwork to a clean pixel grid |
| Pindou bead art | `pixel pindou` | Defaults to `--style-mode hd`; `--style-mode pixel` is free (non-billable) |
| Discover HD templates | `hd templates` | Lists HD character (2×2) and asset-pack (4×4) presets |
| HD template generation | `hd template-generate` | Defaults: `image-2.5`, `standard`, `1K`, `--hd-mode v2`, `--remove-bg standard` |
| Freeform general image & GIF | `image generate` | `image-2.5` (default), `image-2.6` (supports `--output-format gif`), `nano-banana`, `nano-banana-3` |

## Preset-Driven Pixel & HD Generation

Always discover templates first and let the user choose unless a template ID is already specified:

```bash
python3 <skill-dir>/meowa.py pixel templates
python3 <skill-dir>/meowa.py pixel templates --category large
python3 <skill-dir>/meowa.py hd templates
```

Generate from a pixel preset (use `--remove-bg none` for large scenes/illustrations):

```bash
python3 <skill-dir>/meowa.py pixel template-generate \
  --template <template_id> \
  --prompt "A readable pixel-art forest potion icon" \
  --aspect-ratio 1:1 \
  --output-dir ./outputs/potion
```

Generate from an HD preset:

```bash
python3 <skill-dir>/meowa.py hd template-generate \
  --template <template_id> \
  --prompt "A stylized fantasy ranger character" \
  --model image-2.5 --quality detailed --resolution 2K \
  --remove-bg standard --output-dir ./outputs/hd-ranger
```

- **References & optional overrides:** Repeat `--ref <path-or-asset-id>` for visual references. Both `pixel template-generate` and `hd template-generate` accept optional `--direction` and `--template-config @cfg.json`.
- **Pixel V2 adaptive grids (`--model nano-banana-3`):** Inspect `supports_auto_grid`, `camera_perspective` (`side-view`, `topdown` incl. `*_extreme_topdown`, `isometric`), `auto_grid_presets`, and preview URLs (`auto_grid_preview_image_url`, `auto_grid_stage_preview_image_url`) from `pixel templates` — show previews (or test them in a demo scene) before batch generation. Supports optional `--resolution 1K|2K` (`4K` applies only to classic non-V2 templates that support it), `--target-count N` (within template grid limits), and `--optimize-prompt` / `--no-optimize-prompt`. Templates at `128px`/`256px` (including `monster_128_*`), `building_96_topdown`, `large_1_1` (1 sprite per 2K call), and the 10 rectangular `large_*` / `xlarge_*` templates (2 sprites per 2K call) require `--resolution 2K`. Dedicated `monster_64_*` / `monster_128_*` templates are separate from `beast_*` and cover bipedal, serpent, winged, and boss silhouettes.
- **HD pipeline mode:** `--hd-mode v2` (default) regenerates each cell of the 2×2 or 4×4 sheet and returns individual assets plus a pack preview; `--hd-mode v1` uses the classic grid-fill path.
- **Native transparency:** `image-2.5`, `image-2.6`, and `nano-banana-3` offer free native `--remove-bg standard` on `hd template-generate` and `image generate`; on `pixel template-generate` and `pixel exact-size`, only `--model nano-banana-3` waives removal credits (`pixel exact-size --model image-2.5 --remove-bg standard` adds standard matting credits — verify with `--quote`). `advanced` is rejected on native-transparency models.

## Freeform General Generation & Image 2.6 GIFs (`image generate`)

`meowa.py image generate` imposes no preset contract and supports `image-2.5` (default), `image-2.6`, `nano-banana`, and `nano-banana-3` (legacy `image-2` maps to `image-2.5`):

```bash
python3 <skill-dir>/meowa.py image generate \
  --model image-2.5 \
  --prompt "Nine distinct pixel-art fantasy props evenly spaced in a 3x3 grid" \
  --quality standard --resolution 1K --aspect-ratio 1:1 --remove-bg none \
  --output-dir ./outputs/props
```

- **Defaults:** `--model image-2.5`, `--quality standard` (`standard|detailed|ultimate`), `--resolution 1K` (`1K|2K|4K`), `--aspect-ratio 1:1`, `--remove-bg none` (`none|standard`), `--output-format png`.
- **Aspect ratios by model:**
  - `image-2.5` / `image-2.6`: `1:1`, `3:4`, `4:3`, `9:16`, `16:9`.
  - `nano-banana` / `nano-banana-3`: all 13 ratios (`1:1`, `3:4`, `4:3`, `2:3`, `3:2`, `4:5`, `5:4`, `9:16`, `16:9`, `1:4`, `4:1`, `1:8`, `8:1`; `21:9` / `9:21` unsupported).
- **References & multi-turn context:** Repeat `--ref` for visual references (on `nano-banana` / `nano-banana-3`, the first 3 references are free and extra references add per-image cost; verify with `--quote`). For multi-turn conversational editing, pass `--history-turns @turns.json` and repeatable `--history-ref <path-or-asset-id>`.
- **Image 2.6 animated GIFs:**

```bash
python3 <skill-dir>/meowa.py image generate \
  --model image-2.6 --output-format gif \
  --gif-size 512x288 --frames 9 \
  --prompt "A glowing crystal floating and pulsing gently" \
  --output-dir ./outputs/crystal-gif
```

Default GIF frame size is `256x256` (edges multiples of 16 from 256 to 512), default `--frames 16`, minimum `ceil(655360 / (width * height))`, maximum `16`.

### Native Transparency Tips (`image-2.5`, `image-2.6`, `nano-banana-3`)

Request free native transparency with `--remove-bg standard` on `image generate`, `tools edit`, `tools clone`, `hd template-generate`, and `ui generate` (using `image-2.5`, `image-2.6`, or `nano-banana-3`), or on `pixel template-generate` and `pixel exact-size` using **`nano-banana-3` only** (state "transparent background, no drop shadow" in the prompt). Note that `pixel exact-size --model image-2.5 --remove-bg standard` incurs standard background-removal credits, and classic pixel templates / `pixel general` follow template/model pricing — always confirm with `--quote`. Native transparency is best effort: if the model falls back to opaque, no removal fee is charged — always inspect the actual alpha channel before promising transparency.

## Exact-Size, Freeform & Pack Pixel Generation

- **Exact size (`pixel exact-size` — single object, not for packs):**

```bash
python3 <skill-dir>/meowa.py pixel exact-size \
  --width 48 --height 80 \
  --prompt "A minimal forest ranger in simple color blocks" \
  --model nano-banana --content-mode portrait \
  --output-dir ./outputs/ranger-48x80
```

  - Options: `--width` / `--height` (`8..512`), `--content-mode portrait|illustration|asset_pack|other` (default `portrait`; keep to one coherent subject rather than multi-sprite packs), `--model nano-banana|nano-banana-3|image-2.5` (default `nano-banana`; avoid `nano-banana-3` below `96px`, prefer `nano-banana-3` for areas `>96×96` where it offers free native `--remove-bg standard` and rejects `advanced`), `--fill-canvas` / `--no-fill-canvas` (default true), `--strong-mode` (redraws reference cleanly before pixelating), `--remove-bg none|standard|advanced` (default `none`).
  - Keep `--remove-bg none` during prompt iteration, then run `tools remove-bg` on the approved result. For HD-to-pixel best practices, see [../tutorials/hd-to-pixel.md](../tutorials/hd-to-pixel.md).

- **Freeform pixel canvas & themed asset packs:**

```bash
python3 <skill-dir>/meowa.py pixel general \
  --prompt "Top-down pixel-art market district with compact stalls" \
  --view top-down --aspect-ratio 4:3 --remove-bg none --output-dir ./outputs/market

python3 <skill-dir>/meowa.py pixel asset-pack \
  --prompt "Medieval tavern props and furniture" \
  --view isometric --resolution 1K --remove-bg none --output-dir ./outputs/tavern-pack
```

  - `pixel general`: `--aspect-ratio 4:3|3:4|1:2|2:1|2:3|3:2` (default `4:3`), `--view standard|top-down|isometric` (default `standard`), optional `--template` and `--model image-2.5|image-2.6|nano-banana`, `--remove-bg none|standard|advanced` (default `none`).
  - `pixel asset-pack`: `--view top-down|isometric` (default `top-down`), `--resolution 1K|2K` (default `1K`), `--remove-bg none|standard` (default `none`).

## Pixel Character Template Reskin (`pixel reskin`)

**Omit `--prompt` by default** for built-in and custom templates, including redos and appended actions. The reference supplies the appearance and the template controls the poses and props. Do not describe the reference, repeat action or consistency rules, or add restrictions such as “no effects”. If the user explicitly asks for an appearance change, pass only that change, e.g. `--prompt "Make the scarf blue"`.

```bash
python3 <skill-dir>/meowa.py pixel reskin-templates
python3 <skill-dir>/meowa.py pixel reskin \
  --source ./character.png --template wuxia_01 \
  --resolution 1K --bg-color green --remove-bg none \
  --output-dir ./outputs/reskin
```

- Default `wuxia_01` exports 42×42 4-direction walk and run sheets + WebP clips. `--bg-color`: `green` (default), `white`, or `magenta`. `--remove-bg`: `none` (default) or `standard`.
- **Built-in workspace action templates (e.g. `modern_01`):** read `actions[].id` from `pixel reskin-templates`. Initial generation includes `stage1_action_ids`; repeat `--action-id` for extras. To append only selected actions to an existing completed job in the same template, project, and task scope (while its reference and appearance anchor remain available), pass `--source-job-id JOB_ID --reskin-mode actions --action-id ...` (or `--reskin-mode stage1` to regenerate the base set):

```bash
python3 <skill-dir>/meowa.py pixel reskin --template modern_01 --source ./character.png --action-id water_front --action-id water_side --quote
python3 <skill-dir>/meowa.py pixel reskin --template modern_01 --source-job-id JOB_ID --reskin-mode actions --action-id water_back --quote
```

Always `--quote` the exact action selection and resolution first (sheet packing determines billable sheets), then pass `--max-credits <approved>`.

### Custom character actions

Run `python3 <skill-dir>/meowa.py pixel reskin-templates --custom` with authentication. Choose an authorized template and copy `template_id`, `template_revision` and one or more `actions[].id` values from the same item. Only selected actions are delivered. Each single-frame action produces a PNG and each animation produces a lossless WebP.

```bash
python3 <skill-dir>/meowa.py pixel reskin \
  --template "$TEMPLATE_ID" --template-revision "$TEMPLATE_REVISION" \
  --source ./character.png --action-id "$ACTION_ID" \
  --resolution 1K --remove-bg standard --quote
```

Repeat `--action-id` for more actions. Choose `--bg-color white|green|magenta` (default green). `--remove-bg none` (default) keeps that color. `--remove-bg standard` produces transparent frames. Each packed sheet costs 10 credits at 1K or 15 at 2K, plus 5 per sheet for standard removal. Changing color is free. To append actions replace `--source ./character.png` with `--source-job-id "$JOB_ID" --reskin-mode actions` in both calls, keeping the same project and task scope.

For a custom template redo, use `--source-job-id "$JOB_ID" --reskin-mode stage1` in both calls with the selected action IDs. The server refreshes the appearance from the original upload only when all selected actions came from the first packed sheet. Later or mixed actions keep the current appearance. For additions, use `--reskin-mode actions`. Use the latest successful job whose resolved `reskin_mode` was `stage1` in the same account, template, project and task scope.

The quote sends the revision, selection, resolution, background color, removal method and optional source job to `POST /api/v2/pixel/character-reskin/templates/{template_id}/plan`. It uploads no reference and submits no job. Show `credit_cost` for approval. For the approved selection replace `--quote` with `--plan-fingerprint "$PLAN_FINGERPRINT" --max-credits "$APPROVED_LIMIT"` using the returned `plan_fingerprint`. If any plan input changes or the plan is stale, refresh the published item, verify the selection and quote again.

### Authoring through the authenticated V2 API

The web template editor and API use the same private drafts. Paths below are relative to `/api/v2/pixel/character-reskin/custom-templates`. The server computes the reference poses, packing and prompts.

| Request | Input and result |
|---|---|
| `POST /drafts` | Send `title` and `view_profile`, for example `{"camera":"iso","mode":"eight"}`. Keep the returned `template_id` and draft `revision`. |
| `GET /drafts` and `GET /{template_id}/draft` | List your drafts or load one for editing. |
| `POST /{template_id}/assets` | Upload one horizontal PNG strip in multipart field `file`, with integer `frame_count`. Keep `asset_id`. |
| `PUT /{template_id}/draft` | Send `revision`, `title`, `view_profile` and ordered `actions`. Each action needs `asset_id`, `name` and `frame_count`. Preserve existing action IDs. Optional fields include `description`, `facing`, `durations` in ms, `fps`, `loop`, `anchor` and `motion`. Keep the returned revision. |
| `POST /{template_id}/publish` | Send the latest numeric draft `revision`. Use the resulting published `template_revision` string for generation. |
| `GET /` and `GET /{template_id}` | List authorized published templates or read a specific template. |
| `GET /{template_id}/access` | Only the owner can read the current `emails` list. |
| `PUT /{template_id}/access` | Only the owner can replace the list. Send the complete approved `emails` array (up to 256 registered email addresses). Access takes effect immediately without sending an email or asking recipients to confirm. Include the previously read addresses as `expected_emails` to prevent overwriting another change. On 409, reload and review the list before retrying. |
| `DELETE /{template_id}` | Only the owner can delete a template. This removes its draft and catalog entry and revokes shared access. Existing jobs retain their published revision. |

## Standalone Pixelation & Pindou Bead Art

```bash
python3 <skill-dir>/meowa.py pixel pixelate --source ./art.png --output-dir ./outputs/pixelated
python3 <skill-dir>/meowa.py pixel pindou --source ./art.png --style-mode pixel --size-mode 52 --output-dir ./outputs/pindou
```

- **`pixel pixelate`:** pixelate one object at a time; never re-run `pixel pixelate` on outputs already produced by Meowa pixel workflows (`pixel template-generate`, `pixel exact-size`, `pixel general`, `pixel asset-pack`). Optional controls: `--pixel-size`, `--alpha-threshold` (default `128`), `--sample-method` (default `majority`), `--fix-square`, `--pad-pow2-square`, `--crop-border`, `--multi-algorithm-detection`.
- **`pixel pindou`:** defaults to `--style-mode hd`, `--size-mode 52` (`source|52|78|104|custom`, with `--size N` for `custom`), `--resolution 1K` (`1K|2K`), optional `--model nano-banana` (only `nano-banana` supported). `--style-mode pixel` runs as a non-billable conversion.

## Validate

Inspect dimensions, alpha channel, integer nearest-neighbor pixel zoom (or smooth HD zoom), and `final_outputs.json` before handoff.
