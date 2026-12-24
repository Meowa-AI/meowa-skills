# Pixel-Art Game Development Guide

Pixel art and HD art follow completely different production rules. Pixel sprites have tiny native resolutions (typically 16–128 px) and rely on **nearest-neighbor integer scaling** in-engine, making them highly sensitive to grid alignment, texel density, palette discipline, and perspective lock. Applying generic HD workflows to pixel sprites quickly causes blurred edges, uneven pixel sizes, and broken grids.

Meowa provides a dedicated **end-to-end Pixel Pipeline**. Read this guide before building any pixel-art game.

---

## 1. Stay in Pixel Mode End-to-End

Unless a component is intentionally HD (such as character portraits, UI, or 3D environments in HD-2D games), keep characters, props, monsters, and scenes strictly in pixel mode throughout editing, layer splitting, cutout, and animation.

| Stage | Recommended Pixel Entry | Notes |
|---|---|---|
| Static asset generation | `pixel template-generate`, `pixel exact-size`, `pixel general`, `pixel asset-pack` | Outputs are already pixel-aligned; never re-run `pixel pixelate` |
| Static editing / perspective shift | `tools edit --style-mode pixel` | Preserves pixel grid and texture; prefer `--model nano-banana-3` for perspective changes |
| Style-matched cloning / upgrades | `tools clone --style-mode pixel`, `tools upgrade --style-mode pixel` | Batch-expands from approved pixel references at matching texel density |
| Layer splitting (occluded parts) | `tools layer-split --style-mode pixel` | Upscales via nearest-neighbor for generation, then restores the source pixel grid |
| Background removal / cutout | `tools remove-bg --style-mode pixel` (or native `--remove-bg standard`) | Preserves crisp hard edges; add `--preserve-translucency` for translucent glow/effects |
| Character frame animation | `anim v2 --style-mode pixel`, `anim omni-ref --style-mode pixel`, `anim skeleton --style-mode pixel`, `anim frame-edit --style-mode pixel`, `pixel reskin` | Stabilizes silhouettes and crisp edges across every frame |
| Maps, tiles, and textures | `maps flat-texture`, `maps iso-texture`, `maps flat-tileset`, `maps pixel-iso`, `maps pixel-hex`, `maps pixel-side-scrolling`, `maps expand` | Supports parallax layers, tiling, and Godot export |
| Map beautification / consistent scene props | `tools edit --style-mode pixel --remove-bg none --strict` + `tools layer-split --style-mode pixel` + `scripts/split-components.py` | Anchors style and scale on a native 1× pixel scene screenshot; see [Map Beautification & Asset Consistency](maps/map-beautification-and-asset-consistency.md) |
| Palettes / splitting / normals / VFX | `scripts/palette-remap.py`, `scripts/split-components.py`, `scripts/normal-map.py`, `vfx/` | Free offline tools built for pixel assets |

---

## 2. Pixel Sizing Hierarchy (Most Important)

Lock your game's **texel density** before generating assets so coarse and fine sprites never clash on the same screen.

1. **Anchor on the player character:** Pick the protagonist's true native height first — typically `32px`, `48px`, `64px`, or `96px` (up to `128px` for high-detail games).
2. **Derive every category from that anchor:** Keep uniform texel density across the scene:
   - Example for a `48px` hero: base tiles `16×16` or `32×32`, icons/small props `16–32px`, common enemies `32–48px`, elites/bosses `64–128px`, bushes/foliage `32–64px`, trees `64–128px`, buildings `96–256px`.
3. **Logical resolution is far smaller than display resolution:** Because pixel art uses **nearest-neighbor integer scaling**, a sharp 1080p or 2K display only needs a logical canvas around `320×180`, `480×270`, or `640×360` (~0.5K–1K). **Never draw pixel scenes at native 2K pixel dimensions.**
4. **Frame animation size ceiling:** `anim v2 --style-mode pixel` caps input long edge (including padding) at `≤320px`. Keep animatable heroes within `≤128×128`, pad with integer borders, and never smoothly downscale. For animating oversized detailed pixel stills, see [Large Pixel Still Cutout Animation](frame-animation/large-pixel-animation.md).
5. **Locking map and scene prop scale:** For map beautification or batches of buildings, trees, and props that match an existing scene's style, scale, outlines, and perspective, do not generate isolated assets blindly — follow [Map Beautification & Asset Consistency](maps/map-beautification-and-asset-consistency.md) (native 1× scene screenshot → `tools edit --style-mode pixel --remove-bg none --strict` → `tools layer-split --style-mode pixel` + `scripts/split-components.py`).

---

## 3. Palette Unification

At low pixel counts, a cohesive **palette** drives overall polish and visual unity.

- **Use built-in game palettes (free, offline):** Meowa bundles **90 classic palettes** (`assets/game_palettes.json`) for zero-credit remapping:
  ```bash
  python3 <skill-dir>/scripts/palette-remap.py --list-palettes
  python3 <skill-dir>/scripts/palette-remap.py sprite.png --palette pico-8 --output sprite_recolored.png
  ```
- **Build a project palette:**
  1. Generate a small approved style set in Meowa (or gather reference screenshots).
  2. Extract dominant colors, **merge near-duplicates, drop noise colors**, and organize clean value ramps (shadow → midtone → highlight, typically 16–64 colors).
  3. Remap sprites, props, and maps via `scripts/palette-remap.py --colors "#1a1c2c,#5d275d,..."` (or save reusable palettes to your account with `meowa.py account palette-create`).
- **Per-biome / time-of-day palettes:** Day/dusk/night or forest/snow/dungeon zones can use distinct palettes, but **keep all assets within a single scene on one shared palette**.

---

## 4. Game Engine Configuration (Preventing Blur)

Most engines default to bilinear filtering for HD textures. Without pixel settings, sprites turn blurry, jitter at sub-pixels, or show tile seams.

### Godot 4 Recommended Setup

- **Global texture filter:** `Project Settings → Rendering → Textures → Canvas Textures → Default Texture Filter` → **`Nearest`** (instead of `Linear`).
- **Pixel snapping (prevents motion shimmer):** `Project Settings → Rendering → 2D → Snap` → enable **`Snap 2D Transforms to Pixel`** and **`Snap 2D Vertices to Pixel`**.
- **Viewport integer scaling:** `Project Settings → Display → Window → Stretch`:
  - `Mode`: **`viewport`** for uniform pixel texels everywhere (including particles/text), or **`canvas_items`** to pair pixel sprites with crisp HD UI/fonts.
  - `Aspect`: `keep` or `expand`.
  - `Scale Mode`: **`integer`** so pixel cells never distort unevenly.
- **Texture & TileSet imports:** Disable Mipmaps and keep `Nearest` filtering. Godot projects exported by `meowa.py maps expand-export` or `vfx/cli.cjs --godot` configure these basics automatically.

### Other Engines Quick Reference

- **HTML5 Canvas / Web / CSS:** `ctx.imageSmoothingEnabled = false`; CSS `image-rendering: pixelated;`; integer canvas scaling.
- **Unity:** Texture import `Filter Mode = Point (no filter)`, `Compression = None`, disable `Generate Mip Maps`, match `Pixels Per Unit` to base tile size (`16`/`32`), attach `Pixel Perfect Camera`.
- **Phaser / PixiJS:** Phaser `pixelArt: true, roundPixels: true`; PixiJS texture `scaleMode: 'nearest'`.

> **Review rule:** Always inspect pixel outputs at **nearest-neighbor integer zoom** — never judge pixel edges from browser-smoothed thumbnails.

---

## 5. Production Pacing: Minimal Playable Demo First

**Never batch-generate an entire game's assets upfront.** Follow a tight validation loop:

1. Generate a minimal representative slice first (e.g., 1 hero + 1–2 animations, 1 enemy, 1 core ground tile set, 2–3 props/trees/buildings).
2. Drop them into the engine immediately to build the **first runnable scene demo**; verify proportions, perspective alignment, palette unity, and figure-ground contrast in-engine.
3. **Never mix incompatible perspectives:** `topdown`, `extreme_topdown`, `isometric` (2.5D), and `side-view` have incompatible projections and ground contact angles. Lock perspective on the first demo before batch production.

---

## 6. Persist a `<project-root>/pixel-spec/` Directory

Pixel-art games grow across days and sessions; verbal conventions drift easily. Persist core sizing, perspective, palette, and approved anchors in `<project-root>/pixel-spec/`:

```text
<project-root>/pixel-spec/
├── spec.md          # Hero anchor size, category size table, logical resolution & integer zoom factor, perspective, engine config, approved template IDs/models/style keywords
├── palette.txt      # Locked comma-separated hex palette or built-in palette ID (split palette-day.txt / palette-night.txt if needed)
└── samples/         # Approved in-engine baseline assets (hero, enemy, tiles, building/prop, first demo screenshot)
```

- **Reuse `palette.txt` directly** with the free offline remapper:
  ```bash
  python3 <skill-dir>/scripts/palette-remap.py new_sprite.png \
    --colors "$(tr -d '\n ' < pixel-spec/palette.txt)" \
    --output new_sprite_unified.png
  ```
- **Keep `samples/` clean:** Store only visually approved baseline assets (never rejected drafts or catalog previews).
- **Cross-session discipline:** Create this folder right after confirming the first playable demo. Before generating any new character, monster, prop, building, or animation, **read `pixel-spec/spec.md` and `palette.txt`, and pass matching `samples/` images via `--ref`**.

---

## 7. Perspective Workflows & Pixel V2 Batch Templates

### Path A: Pixel V2 Adaptive Templates (Best for Perspective-Locked Batches)

Trigger Pixel V2 (adaptive native-transparent grids) via `pixel template-generate` with **`--pixel-mode v2`**:

1. **Discover V2 perspective templates:**
   ```bash
   python3 <skill-dir>/meowa.py pixel templates --pixel-mode v2
   python3 <skill-dir>/meowa.py pixel templates --pixel-mode v2 --category large
   ```
   Check `supported_pixel_modes`, `camera_perspective`, `auto_grid_featured`, `auto_grid_presets` (default/max counts per resolution), and preview URLs (`auto_grid_preview_image_url`, `auto_grid_stage_preview_image_url`):
   - **Side-view (`side-view`):** e.g. `char_32_side`, `char_40_side`, `48px characters`, `xianxia_64px`, `monster_64_side`, `building_96_side`, `building_128_front`, `weapon`.
   - **Top-down & extreme top-down (`topdown`):** e.g. `char_48_topdown`, `char_64_topdown`, `char_48_extreme_topdown`, `char_64_extreme_topdown`, `monster_64_extreme_topdown`, `building_96_topdown`, `tree_128_topdown`, plus tree/plant/ore/`food` presets. (If a size lacks a dedicated regular top-down monster template, reuse the matching `char_*_topdown` template and trust `camera_perspective` from `pixel templates`.)
   - **Isometric 2.5D (`isometric`):** e.g. `char_48_isometric`, `char_64_isometric`, `beast_64_isometric`, `monster_64_isometric`, `building_128_isometric`, `building_256_isometric`.
   - **Large canvases (`--category large`):** `large_*` / `xlarge_*` (e.g. `large_16_9`, `xlarge_4_3`; require `--resolution 2K`).
2. **Preview before spending credits:** Show `auto_grid_preview_image_url` / `auto_grid_stage_preview_image_url` to the user — or test-place the preview in the demo scene to check perspective and scale — before batch-generating. (Never deliver template previews as final assets.)
3. **Run Pixel V2 batch generation:**
   ```bash
   python3 <skill-dir>/meowa.py pixel template-generate \
     --template char_64_topdown \
     --pixel-mode v2 --resolution 1K --target-count 4 \
     --remove-bg standard \
     --prompt "4 fantasy adventurers: silver knight, forest archer, fire mage, holy cleric; crisp silhouettes and clean color blocks" \
     --output-dir ./outputs/party-topdown
   ```
   > Note: `128px`/`256px`, `building_96_topdown`, and `large_*`/`xlarge_*` templates require `--resolution 2K`. `--pixel-mode v2` provides free native `--remove-bg standard` (`advanced` is unsupported), and `--target-count` is clamped down to the tier max (ignored by `v1` templates).

### Path B: Existing HD Art / Concept → Pixel Art

Two primary reference routes exist:

- **Pixel templates (`pixel template-generate --ref`):** Best for **batch conversion** (templates reach up to `512px`, covering 95%+ of use cases); output style aligns tightly to the **template's own style** for cross-asset cohesion.
- **Exact-size pixel (`pixel exact-size --ref`):** Targets **exact custom dimensions** and stays **closer to the source artwork's style**. See [HD-to-Pixel Conversion](hd-to-pixel.md) and [Pixel and HD Assets](../references/pixel-and-hd-assets.md) for model sizing nuances (avoid `nano-banana-3` below `96px`) and the 3D intermediate redraw trick.

### Path C: Repose Perspective on Existing Pixel Art (`tools edit` + Nano Banana 3)

Convert an approved pixel sprite's camera angle while preserving appearance and texel density:

```bash
python3 <skill-dir>/meowa.py tools edit \
  --source ./knight-side.png \
  --style-mode pixel --model nano-banana-3 --remove-bg standard \
  --prompt "Preserve character appearance, armor silhouette, and palette; convert camera angle to a 45-degree top-down view" \
  --output-dir ./outputs/knight-topdown
```

See [Pixel and HD Assets](../references/pixel-and-hd-assets.md) and [Image Tools](../references/image-tools.md) for full CLI flags.

---

## 8. Fixing External "Pseudo-Pixel" Art (`pixel pixelate`)

Pixel-style images created in external tools — such as **Antigravity** (built-in `Nano Banana 3`), **Codex** (built-in `GPT Image 2.5 / 2.6`), or other AI image generators — are typically 1K/2K **pseudo-pixel images**: visually blocky, but each "pixel" spans an uneven cluster of physical pixels with anti-aliasing and compression noise.

**Never import pseudo-pixel images directly or downscale them smoothly.** Run Meowa's **Perfect Pixelation** (`pixel pixelate`) first to restore a true 1:1 pixel grid before downstream editing, cutout, palette remap, splitting, or animation. If the external image has a solid background (e.g. white), run **`pixel pixelate` first, then `tools remove-bg --style-mode pixel`**:

```bash
python3 <skill-dir>/meowa.py pixel pixelate \
  --source ./external-pseudo-pixel.png \
  --output-dir ./outputs/clean-pixel
```

This lets you combine external image tools with Meowa's pixel pipeline while keeping grids uniform. *(For maximum speed and first-try consistency, generate directly inside Meowa — its prompts, perspectives, and templates are pre-tuned for game assets.)*

> **Never double-pixelate:** Outputs from Meowa's native pixel commands (`pixel template-generate`, `pixel exact-size`, `pixel general`, `pixel asset-pack`) are already pixel-aligned — **never** run `pixel pixelate` on them again.

---

## Further Reading

- [HD-to-Pixel Conversion](hd-to-pixel.md) — 3D intermediate redraw technique and comparing all 4 pixel generation routes
- [Map Beautification & Asset Consistency](maps/map-beautification-and-asset-consistency.md) — anchor style, scale, and perspective on a native 1× scene screenshot to batch-generate and extract matching map assets
- [End-to-End Pixel Frame Animation](frame-animation/pixel.md) — pixel master approval, padding rules, and animation workflow
- [Game-Engine Integration](frame-animation/game-integration.md) — anchor alignment, combat feel, and pixel rendering checks
- [Local Offline Tools](../references/local-tools.md) — palette remapping, component splitting, normal maps, map preview, and VFX/SFX
