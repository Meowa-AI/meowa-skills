# UI assets and Smart UI Split

Use `meowa.py ui <action>` to generate UI sheets, extract components, build precise layouts, or decompose an approved UI image into editable `.meowa-ui.zip` layers.

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| Generate, extract, or lay out UI sheets | `meowa.py ui generate` | Returns aggregate sheet + component bounding boxes (`bbox`) |
| Smart UI Split (editable layers) | `meowa.py ui smart-split --quote` → approval → `ui smart-split` | Downloads verified `package.meowa-ui.zip` |

## UI Generation & Extraction (`ui generate`)

```bash
python3 skills/game-assets/meowa.py ui generate \
  --mode generate \
  --prompt "A cohesive fantasy inventory UI sheet with panels, tabs, item slots, and buttons" \
  --model image-2.5 --quality standard --resolution 2K --aspect-ratio 4:3 \
  --bg-color '#cccccc' --remove-bg standard \
  --output-dir ./outputs/ui-sheet
```

- **Modes:** `--mode generate` (default), `--mode extract` (requires `--source <image>`), `--mode precise` (accepts `--layout @layout.json` and optional `--precise-prompt-override`).
- **Defaults:** `--model image-2.5`, `--quality standard`, `--resolution 2K`, `--aspect-ratio 1:1`, `--bg-color '#cccccc'`, `--remove-bg standard`, `--split-components` enabled (`--no-split-components` disables).
- Image 2.5, Image 2.6, and `nano-banana-3` offer free native `--remove-bg standard` (`advanced` is unavailable on these models). Smart UI Split does not support `nano-banana-3`.

## Smart UI Split (`ui smart-split`)

Offer Smart UI Split when the user approves a UI image and wants editable layers (`package.meowa-ui.zip`). Always quote first, show the maximum reservation and refund rules, and wait for explicit user approval:

```bash
python3 skills/game-assets/meowa.py ui smart-split \
  --source ./approved-ui.png \
  --model default --quality detailed --resolution 1K --max-calls 6 \
  --quote

# After user approves MAX_CREDITS:
python3 skills/game-assets/meowa.py ui smart-split \
  --source ./approved-ui.png \
  --model default --quality detailed --resolution 1K --max-calls 6 \
  --max-credits "$MAX_CREDITS" \
  --output-dir ./outputs/ui-package
```

- **Options:** `--model default|image-2.5|image-2.6|nano-banana` (default `default` = GPT Image 2.5), `--quality standard|detailed|ultimate` (default `detailed`), `--resolution 1K|2K` (default `1K`), `--max-calls 4|6|8` (default `6`), `--generate-background` / `--no-generate-background` (default true).
- **Settlement:** reserves service fee + max call budget (`references/ui_package_gen_pricing.csv`); refunds unused calls on success; full refund on failure or cancellation.
