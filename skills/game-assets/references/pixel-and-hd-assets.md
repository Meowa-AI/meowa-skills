# Pixel and HD assets

Use this module to create base still assets (`meowa.py pixel`, `hd`, `image`): pixel/HD templates, exact-size sprites, general pixel/HD images, Image 2.6 GIFs, pixelation, character reskin, and Pindou bead art. For editing, background removal, cloning, upgrades, multi-view turnarounds, seamless loops, normal maps, and analysis, see [Image tools](image-tools.md).

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| Discover pixel templates | `meowa.py pixel templates [--category standard\|large]` | Lists template IDs, output size, count, and preview URLs |
| Pixel template generation | `meowa.py pixel template-generate` | Fixed preset contract; `--model nano-banana-3` uses adaptive native-transparent grid (`1K`/`2K`) on `≥48px` templates |
| Exact-size pixel object | `meowa.py pixel exact-size --width W --height H` | One object or single-source redraw (not for packs) |
| General 4:3 pixel canvas | `meowa.py pixel general` | Freer pixel canvas (`standard`, `top-down`, or `isometric` view; optional `--model`) |
| Themed pixel asset pack | `meowa.py pixel asset-pack` | Top-down or isometric pack (`1K\|2K`) |
| Pixel character template reskin | `meowa.py pixel reskin-templates`, `pixel reskin` | Walk/run sheets or selectable character actions |
| Standalone pixelation | `meowa.py pixel pixelate` | Converts existing artwork to a clean pixel grid |
| Pindou bead art | `meowa.py pixel pindou` | Pixel or HD bead pattern (`source\|52\|78\|104\|custom`) |
| Discover HD templates | `meowa.py hd templates` | Lists HD character (2×2) and asset-pack (4×4) presets |
| HD template generation | `meowa.py hd template-generate` | Defaults to `image-2.5`, `standard`, `1K`, `--hd-mode v2` |
| Freeform general image & GIF | `meowa.py image generate` | `image-2.5` (default), `image-2.6` (supports `--output-format gif`), `nano-banana`, `nano-banana-3` |

## Preset-Driven Pixel & HD Generation

Always discover templates first and let the user choose unless already specified:

```bash
python3 skills/game-assets/meowa.py pixel templates
python3 skills/game-assets/meowa.py pixel templates --category large
python3 skills/game-assets/meowa.py hd templates
```

Generate from a pixel preset (use `--remove-bg none` for large scenes/illustrations):

```bash
python3 skills/game-assets/meowa.py pixel template-generate \
  --template <template_id> \
  --prompt "A readable pixel-art forest potion icon" \
  --aspect-ratio 1:1 \
  --output-dir ./outputs/potion
```

Generate from an HD preset (defaults: `--model image-2.5 --quality standard --resolution 1K --hd-mode v2 --remove-bg standard`):

```bash
python3 skills/game-assets/meowa.py hd template-generate \
  --template <template_id> \
  --prompt "A stylized fantasy ranger character" \
  --model image-2.5 \
  --quality detailed \
  --resolution 2K \
  --remove-bg standard \
  --output-dir ./outputs/hd-ranger
```

- Repeat `--ref <path-or-asset-id>` for visual references.
- For `pixel template-generate --model nano-banana-3` (V2 adaptive native-transparent grid, `1K`=10 credits / `2K`=20 credits): check `auto_grid_presets` from `pixel templates`; `128px` / `256px` templates (including `monster_128_*`), `building_96_topdown`, `large_1_1` (`1` sprite per `2K` call), and the 10 rectangular `large_*` / `xlarge_*` templates (`2` sprites per `2K` call) require `--resolution 2K`. Dedicated `monster_64_*` / `monster_128_*` templates are separate from `beast_*` and cover bipedal, serpent, winged, and boss silhouettes.
- `--hd-mode v2` (default) regenerates every cell of the 2×2 or 4×4 sheet and returns individual assets plus the pack preview; `--hd-mode v1` uses the classic grid-fill path.
- Image 2.5, Image 2.6, and `nano-banana-3` native background removal (`--remove-bg standard`) is free (`advanced` is unavailable on these models).

## General Generation (HD or Pixel Style) & Image 2.6 GIFs

`meowa.py image generate` imposes no preset contract and supports `image-2.5` (default), `image-2.6`, `nano-banana`, and `nano-banana-3` (legacy `image-2` maps to `image-2.5`):

```bash
python3 skills/game-assets/meowa.py image generate \
  --model image-2.5 \
  --prompt "Nine distinct pixel-art fantasy props evenly spaced in a 3x3 grid" \
  --quality standard \
  --resolution 1K \
  --aspect-ratio 1:1 \
  --remove-bg none \
  --output-dir ./outputs/props
```

- **Models & aspect ratios:** Image 2.5 / 2.6 support `1K|2K|4K`, `--quality standard|detailed|ultimate`, `--remove-bg none|standard` (free native transparency), and `1:1|3:4|4:3|9:16|16:9`. Nano Banana supports `1K|2K|4K`, 13 aspect ratios (excluding `21:9` / `9:21`), and first 3 reference images free (+1 credit per extra reference). Nano Banana 3 (`nano-banana-3`, early-access price, same credits as Nano Banana) uses the same aspect ratios and reference rule, supports `1K|2K|4K` (`512px` is rejected), and offers free native `--remove-bg standard`.
- **Pricing check:** Run with `--quote` before submitting (`meowa.py image generate --quote ...`).
- `image generate --aspect-ratio` accepts 1:1, 3:4, 4:3, 9:16 and 16:9 for Image 2.5 and 2.6. Only Nano Banana and Nano Banana 3 also accept 2:3, 3:2, 4:5, 5:4, 1:4, 4:1, 1:8 and 8:1.
- **Image 2.6 animated GIFs:**

```bash
python3 skills/game-assets/meowa.py image generate \
  --model image-2.6 \
  --output-format gif \
  --gif-size 512x288 \
  --frames 9 \
  --prompt "A glowing crystal floating and pulsing gently" \
  --output-dir ./outputs/crystal-gif
```

Default GIF frame size is `256x256` (edges multiples of 16 from 256 to 512), default `--frames 16`, minimum `ceil(655360 / (width * height))`, maximum `16`.

### Image 2.5 / 2.6 / Nano Banana 3 Native Transparency Tips

Request free native transparency with `--remove-bg standard` on `image generate`, `tools edit`, `tools clone`, `hd template-generate`, `pixel template-generate` (with `--model nano-banana-3`), `ui generate`, and `pixel exact-size` (when using `nano-banana-3`) when producing isolated objects (add e.g. `透明背景，不要投影` to the prompt). Native transparency is best effort; if opaque, no removal charge is added. Inspect alpha before promising transparency.

## Exact-Size, General & Pack Pixel Generation

- **Exact size (one object only, never packs):**

```bash
python3 skills/game-assets/meowa.py pixel exact-size \
  --width 48 --height 80 \
  --prompt "A minimal forest ranger in simple color blocks" \
  --model nano-banana \
  --content-mode portrait \
  --output-dir ./outputs/ranger-48x80
```

Add `--ref <image>` and `--strong-mode` when redrawing an existing pixelated source. Use `--no-fill-canvas` to preserve margins. Supported models: `nano-banana`, `nano-banana-3` (recommended for areas `> 96×96`; `--remove-bg standard` uses free native transparency and `advanced` is not supported), and `image-2.5`. Keep `--remove-bg none` during prompt iteration, then run `tools remove-bg` on the approved result.

- **General 4:3 pixel canvas & asset packs:**

```bash
python3 skills/game-assets/meowa.py pixel general \
  --prompt "Top-down pixel-art market district with compact stalls" \
  --view top-down --aspect-ratio 4:3 --remove-bg none --output-dir ./outputs/market

python3 skills/game-assets/meowa.py pixel asset-pack \
  --prompt "Medieval tavern props and furniture" \
  --view isometric --resolution 1K --remove-bg none --output-dir ./outputs/tavern-pack
```

`pixel general` supports `--view standard|top-down|isometric` and optional `--model nano-banana|image-2.5|image-2.6` (omit for template default; quote with `--quote`).

## Pixel Character Template Reskin

```bash
python3 skills/game-assets/meowa.py pixel reskin-templates
python3 skills/game-assets/meowa.py pixel reskin \
  --source ./character.png \
  --template wuxia_01 \
  --resolution 1K \
  --bg-color green \
  --remove-bg none \
  --output-dir ./outputs/reskin
```

Default `wuxia_01` exports 42×42 4-direction walk and run sheets + WebP clips. Base cost is 20 credits (1K) or 30 credits (2K); `--remove-bg standard` adds 10 credits (1K) or 5 credits (2K).

For templates with `workspace_mode`, read `actions[].id` from `pixel reskin-templates`. Initial generation includes `stage1_action_ids`. Repeat `--action-id` for extras. To append only the selected actions, use the original completed job with the same template, project and task scope while its reference and appearance anchor remain available.

```bash
python3 skills/game-assets/meowa.py pixel reskin --template modern_01 --source ./character.png --action-id water_front --action-id water_side --quote
python3 skills/game-assets/meowa.py pixel reskin --template modern_01 --source-job-id JOB_ID --reskin-mode actions --action-id water_back --quote
```

Quote the exact selection and resolution before submitting. Packing determines the number of sheets charged. After approval, remove `--quote` and set `--max-credits` to the approved limit. To regenerate the base set from the original reference, use `--source-job-id JOB_ID --reskin-mode stage1`.

## Standalone Pixelation & Pindou Bead Art

```bash
python3 skills/game-assets/meowa.py pixel pixelate --source ./art.png --output-dir ./outputs/pixelated
python3 skills/game-assets/meowa.py pixel pindou --source ./art.png --style-mode pixel --size-mode 52 --output-dir ./outputs/pindou
```

Pixelate one object at a time; never re-run `pixel pixelate` on outputs already produced by Meowa pixel workflows.

## Validate

Inspect dimensions, alpha channel, integer nearest-neighbor pixel zoom (or smooth HD zoom), and `final_outputs.json` before handoff.
