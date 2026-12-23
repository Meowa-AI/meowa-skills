# UI Assets and Layer Splitting

Use this manual to generate game UI screens/components and split approved UI into editable layers.

## Recommended UI Strategy

### 1. Generating UI (Skip Legacy Unconstrained Sheet Generation)

Avoid relying on legacy `ui generate --mode generate` for production screens. Instead choose one of two higher-control workflows:

1. **Agent sketch → image model (recommended):** draw a clean UI wireframe/layout sketch first (HTML/Canvas/SVG/Python), then render the styled UI using `meowa.py image generate --ref ./ui-sketch.png --model nano-banana-3` (or `image-2.5` / `tools edit`). Gives full control over proportions, spacing, and visual style.
2. **Meowa Precise Layout (`ui generate --mode precise`):** pass a structured `--layout @layout.json` wireframe (plus optional `--style-ref`) to let Meowa render directly to exact coordinates.

### 2. Splitting UI Into Layers

Choose based on your priority between **visual fidelity** and **one-shot simplicity**:

| Priority | Recommended Route | Tradeoff |
|---|---|---|
| **Highest visual fidelity** *(peel the onion)* | Generate the highest-quality whole UI image → iteratively peel 2–6 layers per pass with **`meowa.py tools layer-split`** ([image-tools.md](image-tools.md)) | Keeps original art quality intact; use `marks` (`rect`/`brush`/`erase`) and `--region` to target exact panels, icons, or buttons cleanly. |
| **Simple & cheap one-shot package** | **`meowa.py ui smart-split`** (`--quote` → user approval → submit) | Automatically outputs editable `.meowa-ui.zip` hierarchy. Currently defaults to `image-2.5` (lower cost, though art style/quality may shift slightly — not necessarily worse, sometimes cleaner; `nano-banana-3` is not yet integrated). |
| Disconnected component crops only | `ui generate --split-components` (default on) or offline `scripts/split-components.py` | Only crops non-overlapping bounding boxes (`bbox`) — does **not** inpaint occluded backgrounds behind panels/icons. |

## Precise Wireframe UI & Legacy Sheet Modes (`ui generate`)

```bash
# Recommended CLI UI generation: precise layout from wireframe JSON
python3 <skill-dir>/meowa.py ui generate \
  --mode precise \
  --layout @./hud-layout.json \
  --style-ref ./art-style.png \
  --prompt "Crisp dark-stone RPG HUD matching the reference palette and bevel style" \
  --model nano-banana-3 --resolution 2K --aspect-ratio 16:9 \
  --remove-bg standard --output-dir ./outputs/hud-precise
```

- **Modes:**
  - `--mode precise` *(recommended within `ui generate`)*: render an exact layout using `--layout @layout.json`, optional `--style-ref <image>`, and optional `--precise-prompt-override`.
  - `--mode extract`: extract UI components from `--source <image>` (or a single `--ref`). Optional `--auto-layer-split` (default off; requires `--model nano-banana-3`) lets AI plan 1 flat sheet or minimal 2–6 editable pixel-aligned layers from a single prompt, reserving max credits upfront and refunding unused layers on completion (run `--quote` first to inspect `min_credits`/`max_credits`).
  - `--mode generate` *(legacy default)*: unconstrained UI sheet from prompt and optional `--template` / `--ref` (prefer sketch + `image generate` or `--mode precise` instead).
- **Defaults:** `--model image-2.5` (`image-2.5|image-2.6|nano-banana|nano-banana-3`), `--quality standard` (`standard|detailed|ultimate`), `--resolution 2K` (`1K|2K`), `--aspect-ratio 1:1` (`1:1|4:3|3:4|16:9|9:16`), `--bg-color '#cccccc'`, `--remove-bg standard` (`none|standard|advanced`), `--split-components` enabled (`--no-split-components` disables; optional `--split-alpha-threshold`, `--split-connectivity 4|8`, `--split-min-component-size`, `--split-bbox-padding`).
- `image-2.5`, `image-2.6`, and `nano-banana-3` offer free native `--remove-bg standard` (`advanced` is unavailable on these models). Smart UI Split does **not** support `nano-banana-3`.

## Smart UI Split (`ui smart-split`)

Offer Smart UI Split when the user has an approved **whole-screen UI image** and prioritizes fast, lower-cost automatic `.meowa-ui.zip` layering (for maximum visual fidelity, prefer iterative `tools layer-split` above). To chain an approved image generated in a prior Meowa job without re-uploading, pass the asset ID from `meowa.py asset-from-output <job_id> --output-key primary` to `--source`.

**Always quote first**, show the maximum credit reservation and settlement terms, and wait for explicit user approval before submitting:

```bash
python3 <skill-dir>/meowa.py ui smart-split \
  --source ./approved-ui-screen.png \
  --model default --quality detailed --resolution 1K --max-calls 6 \
  --quote

# After user approves MAX_CREDITS:
python3 <skill-dir>/meowa.py ui smart-split \
  --source ./approved-ui-screen.png \
  --model default --quality detailed --resolution 1K --max-calls 6 \
  --max-credits "$MAX_CREDITS" \
  --output-dir ./outputs/ui-package
```

- **Options:** `--model default|image-2.5|image-2.6|nano-banana` (default `default` = GPT Image 2.5), `--quality standard|detailed|ultimate` (default `detailed`), `--resolution 1K|2K` (default `1K`), `--max-calls 4|6|8` (default `6`), `--generate-background` / `--no-generate-background` (default true).
- **Reservation & settlement:** always rely on live `--quote` (reservation matrix mirrored in `ui_package_gen_pricing.csv`). The backend reserves the maximum budget upfront; on success it settles actual fixed service fee + actual model API-equivalent cost (capped) + actual image generation calls (never exceeding the approved reservation, refunding unused budget); on failure or cancellation it refunds in full.
