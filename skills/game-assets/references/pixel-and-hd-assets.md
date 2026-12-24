# Pixel and HD Assets

Use this manual to create base still assets and Image 2.6 GIFs (`meowa.py pixel`, `hd`, `image`): pixel/HD presets, exact-size pixel sprites, freeform pixel/HD images, pixelation, pixel character action reskin, and Pindou bead art. For model tradeoffs (`nano-banana-3` vs `nano-banana` vs `image-2.5`/`2.6`), see [model-guide.md](model-guide.md). For pixel-art game production rules (sizing, palettes, engine setup, perspectives, external pseudo-pixel conversion), read [../tutorials/pixel-game-guide.md](../tutorials/pixel-game-guide.md) first. For editing, background removal, cloning, upgrades, turnarounds, layer splitting, seamless loops, normal maps, and analysis, see [image-tools.md](image-tools.md).

Run commands as `python3 <skill-dir>/meowa.py ...` and use `--quote` before submitting to check live credit pricing.

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| Discover pixel templates | `pixel templates [--category standard\|large] [--pixel-mode all\|v1\|v2]` | Lists template IDs, `supported_pixel_modes`, `v1_output_count`, `v2_supported_resolutions`, `auto_grid_presets`, and preview URLs |
| Pixel template generation | `pixel template-generate` | Fixed preset contract; `--pixel-mode v2` selects adaptive native-transparent grids (`1K`/`2K`) on `v2`-capable templates (`--pixel-mode v1` selects classic) |
| Exact-size pixel object | `pixel exact-size --width W --height H` | One object or single-source redraw (`8..512`, not for packs) |
| Freeform pixel canvas | `pixel general` | Freer pixel canvas (`standard\|top-down\|isometric`, optional `--model`) |
| Themed pixel asset pack | `pixel asset-pack` | 5 viewpoints (`top-down\|extreme-topdown\|isometric\|front\|side`, `auto\|1K\|2K`) |
| Pixel character template reskin | `pixel reskin-templates`, `pixel reskin` | Walk/run sheets or selectable workspace actions (append via `--source-job-id`) |
| [Custom action templates](#authoring-through-the-authenticated-v2-api) | `pixel reskin-create`, `pixel reskin-save`, `pixel reskin-publish` | [Prepare strips](local-tools.md#reskin-action-strips), edit drafts, publish, manage access and delete |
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

**Custom still templates** store style references. Open a project in Meowa Web and choose **Create template** in the Pixel or HD template picker. Name it and select character or asset pack. Pixel characters need two transparent square references at 128 or 256 px and a viewpoint. Pixel packs take 3–8 transparent squares at 32 or 64 px. HD takes 1–2 square references for characters or 3–8 for packs. With the same account, list `pixel templates --category standard` or `hd templates`, then pass the returned `template_id` to the matching `template-generate` command. For motion libraries, follow [custom action templates](../tutorials/frame-animation/custom-reskin-templates.md).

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
- **Pixel V2 adaptive grids (`--pixel-mode v2`):** Filter with `pixel templates --pixel-mode v2` (or `v1` / `all`), then inspect `supported_pixel_modes`, `v1_output_count`, `v2_supported_resolutions`, `camera_perspective` (`side-view`, `topdown` incl. `*_extreme_topdown`, `isometric`), `auto_grid_presets`, and preview URLs (`auto_grid_preview_image_url`, `auto_grid_stage_preview_image_url`) — show previews (or test them in a demo scene) before batch generation. Use `--pixel-mode v1|v2` (if a single-mode template receives the other mode, it auto-routes to the mode the template supports). Supports optional `--resolution 1K|2K` (`4K` applies only to classic `v1` templates; mismatched tiers on `v2` auto-adjust to the template's `v2_supported_resolutions`, e.g., `2K`-only templates upgrade `1K` → `2K`), `--target-count N` (clamped down to the template/tier max in `v2`; ignored by `v1` templates, which always use `v1_output_count`), and `--optimize-prompt` / `--no-optimize-prompt`. Templates at `128px`/`256px` (including `monster_128_*`), `building_96_topdown`, `large_1_1` (1 sprite per 2K call), and the 10 rectangular `large_*` / `xlarge_*` templates (2 sprites per 2K call) list `v2_supported_resolutions: ["2K"]`. Dedicated `monster_64_*` / `monster_128_*` templates are separate from `beast_*` and cover bipedal, serpent, winged, and boss silhouettes.
- **Pixel V2 dual-perspective 2K maps:** Six themed full-scene pixel map templates (`map_fantasy`, `map_oriental`, `map_modern_cyber`, `map_wasteland_city`, `map_dark_dungeon`, `map_tropical_island`) generate crisp 2K RPG pixel maps (20 credits, opaque `--remove-bg none`, V2-only). Pass `--direction topdown` (`512×456`, default) or `--direction isometric` (`512×464`), e.g.: `pixel template-generate --template map_fantasy --pixel-mode v2 --direction isometric --resolution 2K --prompt "Sunlit coastal village with harbor cottages and stone pier" --output-dir ./outputs/map`.
- **HD pipeline mode:** `--hd-mode v2` (default) regenerates each cell of the 2×2 or 4×4 sheet and returns individual assets plus a pack preview; `--hd-mode v1` uses the classic grid-fill path.
- **Native transparency:** `image-2.5`, `image-2.6`, and `nano-banana-3` offer free native `--remove-bg standard` on `hd template-generate` and `image generate`; on `pixel template-generate`, `--pixel-mode v2` waives removal credits; on `pixel exact-size`, only `--model nano-banana-3` waives removal credits (`pixel exact-size --model image-2.5 --remove-bg standard` adds standard matting credits — verify with `--quote`). `advanced` is rejected on native-transparency models.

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

Request free native transparency with `--remove-bg standard` on `image generate`, `tools edit`, `tools clone`, `hd template-generate`, and `ui generate` (using `image-2.5`, `image-2.6`, or `nano-banana-3`), on `pixel template-generate --pixel-mode v2`, or on `pixel exact-size` using **`nano-banana-3` only** (state "transparent background, no drop shadow" in the prompt). Note that `pixel exact-size --model image-2.5 --remove-bg standard` incurs standard background-removal credits, and classic pixel templates / `pixel general` follow template/model pricing — always confirm with `--quote`. Native transparency is best effort: if the model falls back to opaque, no removal fee is charged — always inspect the actual alpha channel before promising transparency.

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
  --view isometric --resolution auto --remove-bg standard --output-dir ./outputs/tavern-pack
```

  - `pixel general`: `--aspect-ratio 4:3|3:4|1:2|2:1|2:3|3:2` (default `4:3`), `--view standard|top-down|isometric` (default `standard`), optional `--template` and `--model image-2.5|image-2.6|nano-banana`, `--remove-bg none|standard|advanced` (default `none`).
  - `pixel asset-pack`: `--view top-down|extreme-topdown|isometric|front|side` (default `top-down`), `--resolution auto|1K|2K` (default `auto`), `--pack-mode batch|grid|evolution` (default `batch`), optional `--sprite-size 24x24|32x32|48x48|64x64|96x96|128x128` and `--target-count`, `--remove-bg standard` (mandatory free Meowa matting, `0` credits). Returns one intact sheet with only outer blank margin stripped (no auto-slicing).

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

Run `python3 <skill-dir>/meowa.py pixel reskin-templates --custom` with authentication. For one published item use `pixel reskin-template --template ID`. Match the requested actions by label and `direction`. Copy `template_id`, `template_revision` and one or more `actions[].id` values from the **same** item. For an unpublished template use [draft commands](#authoring-through-the-authenticated-v2-api).

Use a clear full-body image of one character as `--source`. The template supplies the poses and pixel style. Only selected actions are delivered. Each single-frame action produces a PNG and each animation produces a lossless WebP.

```bash
python3 <skill-dir>/meowa.py pixel reskin \
  --template "$TEMPLATE_ID" --template-revision "$TEMPLATE_REVISION" \
  --source ./character.png --action-id "$ACTION_ID" \
  --resolution 1K --remove-bg standard --quote
```

Repeat `--action-id` for more actions. Choose `--resolution 1K|2K` (default 1K), `--bg-color white|green|magenta` (default green) and `--remove-bg none|standard` (keep the color by default or remove it for transparency).

For a custom template redo, use `--source-job-id "$JOB_ID" --reskin-mode stage1` in both calls with the selected action IDs. The server refreshes the appearance from the original upload only when all selected actions came from the first packed sheet. Later or mixed actions keep the current appearance. For additions, use `--reskin-mode actions`. Use the latest successful job whose resolved `reskin_mode` was `stage1` in the same account, template, project and task scope.

The quote sends the revision, selection, resolution, background color, removal method and optional source job to `POST /api/v2/pixel/character-reskin/templates/{template_id}/plan`. It uploads no reference and submits no job. Show `credit_cost` for approval. For the approved selection replace `--quote` with `--plan-fingerprint "$PLAN_FINGERPRINT" --max-credits "$APPROVED_LIMIT"` using the returned `plan_fingerprint`. If any plan input changes or the plan is stale, refresh the published item, verify the selection and quote again.

### Authoring through the authenticated V2 API

Use the [step-by-step workflow](../tutorials/frame-animation/custom-reskin-templates.md) for raw or unnamed material. The CLI and web editor share private drafts. Prefix commands with `python3 <skill-dir>/meowa.py`. API paths are relative to `/api/v2/pixel/character-reskin/custom-templates`. Only owners can edit, publish, share or delete.

| Command | Request | Result |
|---|---|---|
| `pixel reskin-drafts` | `GET /drafts` | List your drafts, including previously published ones. |
| `pixel reskin-draft --template ID` | `GET /{template_id}/draft` | Get the current editable actions, view and numeric `revision`. |
| `pixel reskin-create --title NAME --camera CAMERA --mode MODE` | `POST /drafts` | Create an empty draft. Keep `template_id` and `revision`. |
| `pixel reskin-upload --template ID --file strip.png --frame-count N` | `POST /{template_id}/assets` | Upload one horizontal PNG strip and get its `asset_id`. Skip this when saving local files in bulk. |
| `pixel reskin-save --template ID --revision N --manifest @DIR/manifest.json` | Upload local strips, then `PUT /{template_id}/draft` | Replace the **entire ordered action list** and view. Keep the returned revision. |
| `pixel reskin-publish --template ID --revision N` | Check `GET /{template_id}/draft`, then `POST /{template_id}/publish` | Publish a nonempty draft after checking the view and revision. Use the returned **string** `template_revision` for generation. |
| `pixel reskin-templates --custom` or `pixel reskin-template --template ID` | `GET` on the collection or `GET /{template_id}` | List authorized published templates or inspect one. Treat `can_edit: false` as read-only. |
| `pixel reskin-access --template ID` | `GET /{template_id}/access` | Read the current registered email list. |
| `pixel reskin-access --template ID --grant EMAIL` or `--revoke EMAIL` | Read, then `PUT /{template_id}/access` | Repeat one flag for multiple recipients. The CLI sends the updated list and `expected_emails` for conflict detection. |
| `pixel reskin-delete --template ID --confirm` | `DELETE /{template_id}` | Delete the draft and catalog entry and revoke direct shares. Existing jobs keep their revision. |

For a specified owner, pass `--expect-email EMAIL` to create, upload, save, publish, access and delete. Each checks [account identity](running-and-outputs.md#pricing-account-and-custom-palettes) before changing anything. This flag never grants access.

**Save format.** The [offline preparation tool](local-tools.md#reskin-action-strips) writes a ready-to-save manifest. To edit an existing template, start from `reskin-draft --json` and keep its IDs and unchanged metadata.

- Set `title`, `view_profile` and `actions`. Use only `camera` = `side|oblique|top|iso|front` and `mode` = `single|two|four|eight` in the view. Only use `two` for left/right. Older views remain readable. Replace any legacy custom setting with a supported view and omit camera notes before saving and publishing. Titles and action names are limited to 120 characters each.
- Each action needs one local PNG `file` inside the manifest directory (relative path) or an existing `asset_id` in this template, plus `name` and `frame_count`. The editor and raw save command accept `facing: auto` by default. For prepared strips, set `left|right|up|down|up_left|up_right|down_left|down_right` explicitly or `mixed` for a continuous turn. Keep `id` when updating an action. Omit it for new ones. Preserve existing `anchor`, `motion` and descriptions on unchanged material. Omit new descriptions.
- Use `durations` (one positive integer in milliseconds per frame), `fps` and `loop` for playback. The CLI derives fps from durations when present, otherwise defaults to 7 fps. Raw PNG manifests default to looping multi-frame actions. Preserve the approved `loop` value explicitly when preparing animations. Remove `durations` to set a new uniform `fps`. Keep the draft spelling of fields such as `viewProfile` and `frameCount` when editing.
- After an interrupted save, reload the draft and check its revision. If unchanged, retry with the same manifest. The same normalized PNG and frame count reuse a strip ID within that template. Separate actions can share a strip.
- Up to 256 actions, 512 frames per strip and 8,192 frames total. Use equal-size cells in each static PNG strip. Maximum strip width is 32,767 px. Stay within 4,194,304 pixels per frame, 16,777,216 per strip and 48,000,000 per template.
- Share only with explicitly requested, registered accounts (up to 256). Grants take effect immediately without email or confirmation from recipients. On a draft or access conflict (409), reload and reconcile changes before retrying.

## Standalone Pixelation & Pindou Bead Art

```bash
python3 <skill-dir>/meowa.py pixel pixelate --source ./art.png --output-dir ./outputs/pixelated
python3 <skill-dir>/meowa.py pixel pindou --source ./art.png --style-mode pixel --size-mode 52 --output-dir ./outputs/pindou
```

- **`pixel pixelate`:** pixelate one object at a time; never re-run `pixel pixelate` on outputs already produced by Meowa pixel workflows (`pixel template-generate`, `pixel exact-size`, `pixel general`, `pixel asset-pack`). Optional controls: `--pixel-size`, `--alpha-threshold` (default `128`), `--sample-method` (default `majority`), `--fix-square`, `--pad-pow2-square`, `--crop-border`, `--multi-algorithm-detection`.
- **`pixel pindou`:** defaults to `--style-mode hd`, `--size-mode 52` (`source|52|78|104|custom`, with `--size N` for `custom`), `--resolution 1K` (`1K|2K`), optional `--model nano-banana` (only `nano-banana` supported). `--style-mode pixel` runs as a non-billable conversion.

## Validate

Inspect dimensions, alpha channel, integer nearest-neighbor pixel zoom (or smooth HD zoom), and `final_outputs.json` before handoff.
