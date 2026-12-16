# Universal Split

Describe 2–6 layers in bottom-to-top order with `--layers @layers.json`. For scenery, start with the background. For characters, set `"role":"foreground"` on the first layer to skip a paid backdrop. For each layer, specify what to keep, what to exclude and how to fill hidden areas. Use [rectangle, brush, or eraser marks](../../references/image-tools.md#universal-split-tools-layer-split) (`rect`, `brush`, `erase`) to guide specific objects; transparent source images are supported. When adapting an example to another image, remove the original marks or redraw them for the new image.

Run the commands below from `<skill-dir>` (or prefix `meowa.py`, `scripts/...`, and `tutorials/...` with `<skill-dir>/`). The examples include the actual prompts in their original language. Use `--quote` to check live cost before submitting.

## Worked example · Live2D

![Character with goggles and cat ears](live2d-cat.png)

The [five character layers](live2d-cat.json) retain the parts from the 435 × 690 pixel character split at 1K, without the white backdrop. Keep the back hair, ears and tail behind the clothed body. Use a wide green brush to trace each arm from sleeve to hand on the same layer. On the iris layer, use a fine orange brush to mark each iris, following the tilt of the face. On the top layer, brush along the bangs and side locks in cyan, keeping the stroke clear of both eyes. These strokes belong to this character only.

```bash
python3 meowa.py tools layer-split --source tutorials/layer-split/live2d-cat.png \
  --layers @tutorials/layer-split/live2d-cat.json --style-mode pixel --resolution 1K --quote
```

## Worked example · Pixel harbor

![Source pixel harbor](harbor.png)

The [two-layer run](harbor.json) used the 512 × 382 source, pixel mode, 1K generation and no marks. Nearest-neighbor enlargement produced 1024 × 764. Perfect Pixelation returned both layers to 512 × 382.

1. **港口底图** 保留天空、云、海面、灯塔、房屋、石堤和木栈桥。去掉所有船只、海鸥及它们的倒影。用相邻像素补齐海面波纹、云朵与码头边缘。保持原有像素网格和配色。
2. **船只与海鸥** 只取水面上的每一艘船和空中的每一只海鸥。保留完整的船身、桅杆、绳索、船帆和鸟翼，以及原有的深色像素描边。保持各自位置和尺寸，物体之间留透明空隙，不带水面、倒影、天空或码头。

![Transparent boats and gulls](harbor-1.png)

```bash
python3 meowa.py tools layer-split --source tutorials/layer-split/harbor.png \
  --layers @tutorials/layer-split/harbor.json --style-mode pixel --resolution 1K --quote
python3 scripts/split-components.py tutorials/layer-split/harbor-1.png --output-dir harbor-objects
```

The second command runs locally on the included object layer. It found 12 groups, including gulls. The blue dinghy touches the larger boat on the right, so they share a box. In the layer editor, drag a rectangle around the dinghy inside that box. For overlapping objects, use a separate layer and describe what needs to be filled in. See [the 12 measured boxes](example-bounds.json) for this harbor layer.

### Selecting one boat with a rectangle

The [marked run](harbor-marked.json) used the same pixel harbor, 1K generation and two layers. The red box selected just the large fishing boat near the lower edge. The other boats remained in the background.

1. **港口与其他船只** 只移除框内靠近画面下边缘的红白色大渔船及其倒影。补齐被船遮挡的蓝色海面、波纹和木栈桥。保留其他所有船只、海鸥、港口和天空，保持像素风格。
2. **红白渔船** 只提取框内靠近画面下边缘的那一艘红白色大渔船。保留整艘船、驾驶舱、桅杆、缆绳和原有深色像素描边，保持原位和大小。不要水面、倒影、木栈桥、其他船只或标记。

![Result of selecting one fishing boat](harbor-marked-1.png)

Draw an input rectangle on the desired foreground layer. This case used `{"type":"rect","bbox":[0.2773,0.6832,0.5098,0.9581]}`, approximately [142, 261, 261, 366] on the 512 × 382 source. Input marks use normalized coordinates. The rectangle guides the model and can include some surrounding water and pier. Use the prompt to exclude them. Draw new marks for each source image.

```bash
python3 meowa.py tools layer-split --source tutorials/layer-split/harbor.png \
  --layers @tutorials/layer-split/harbor-marked.json --style-mode pixel --resolution 1K --quote
```

The output boxes in [example-bounds.json](example-bounds.json) use pixel coordinates measured after local component splitting. Changing those boxes moves extracted pieces. It does not change the generation request.

## Worked example · Elf archer

![64 × 64 source sprite](elf.png)

Both runs used the same [source](elf.png) in pixel mode at 1K without marks. The examples retain only the four character layers. The [first run](elf-first.json) lost much of the front mantle's lower outline. The [second run](elf.json) explicitly assigned the outline to the mantle. The dark edge returned along most of the hem, which also grew longer. Check the composite before accepting the split.

| First pass | With outline |
| --- | --- |
| ![First mantle](elf-first-mantle.png) | ![Second mantle](elf-mantle.png) |

The four retained prompts from the second run are listed bottom to top.

1. **后披风** Only the long olive green cape hanging BEHIND the character from the shoulders down to the calves. Complete the hidden cloth behind the torso and legs. No front collar, body, bow or arrows.
2. **角色与内搭** The complete elf archer in the same brown long-sleeved tunic, brown trousers and boots, hair, hands, bow and arrows. Remove all green cape fabric, front mantle, waist belt and pouches. Fill covered areas with matching plain brown clothing. Preserve the exact pose, face, hair and outlines.
3. **前披肩** Only the visible short green shoulder mantle and neck clasp in FRONT of the shoulders and upper chest. Preserve cutouts for hair and face. No long back cape or body. Include the original opaque black pixel outline in this layer. Keep a crisp, continuous one-pixel black contour along both shoulders, neckline, clasp, front opening and lower hems (16 px at 1024). No faded or feathered edges.
4. **腰带与腰包** Only the brown waist belt, buckle and attached leather pouches across the waist. No hands, tunic, trousers, body or cloak.

The example's outline measurement comes from 1024 ÷ 64 = 16. Adjust the garment details and that measurement for other sources.

```bash
python3 meowa.py tools layer-split --source tutorials/layer-split/elf.png \
  --layers @tutorials/layer-split/elf.json --style-mode pixel --resolution 1K --quote
```

## Moving objects on a map

```bash
python3 meowa.py tools layer-split --source map.png --layers @layers.json --style-mode pixel --quote
```

After reviewing the quote, omit `--quote` to submit. Check that the background fills the area behind the objects and that the object layer has real transparency. Use the final objects PNG for the free local step.

```bash
python3 scripts/split-components.py objects.png --output-dir map-objects
```

Each record in `map-objects/final_outputs.json` has a PNG filename and a `bbox` in source pixels. Coordinates are `[left, top, right, bottom]` with right and bottom excluded. Place each crop at its top-left corner over the base map. To move a 16 × 12 prop five pixels to the right, change `[10,20,26,32]` to `[15,20,31,32]` and keep its PNG unchanged. In the web layer editor, use **Split and move** on the objects layer, inspect the boxes and refine any touching groups by dragging a rectangle inside a box. Create movable layers and drag them on the image, use arrow keys or type X and Y. The layer ZIP records the updated boxes.

Inspect tiny details separately. The local splitter ignores islands smaller than 16 pixels by default. Use `--min-component-area 1` for isolated pixel details. If objects touch, use separate foreground prompts or marks for those objects.

## Multi-pass & Localized Region Splitting (>6 Parts)

Each Universal Split call outputs **2–6 layers**. For complex assets that need more than 6 parts (such as Live2D heads, hair strands, eyes, arms, and accessories), split in multiple passes from either the pristine original image or any previously split sub-layer.

Use `--region` to focus a pass on a local area without modifying the source image. Only the cropped/masked region is sent to generation, focusing the full 1K/2K resolution budget on small details (such as a character's head or eyes):

```bash
# Crop/mask to the head region (normalized x1,y1,x2,y2) and split into 4 transparent layers
python3 <skill-dir>/meowa.py tools layer-split --source character.png \
  --region 0.25,0.05,0.75,0.45 \
  --layers '[{"role":"foreground","name":"face","prompt":"base face"},{"role":"foreground","name":"eyes","prompt":"both eyes"},{"role":"foreground","name":"bangs","prompt":"front bangs"},{"role":"foreground","name":"hair_acc","prompt":"hair clip"}]' \
  --style-mode hd --resolution 1K --quote
```

- `--region` accepts normalized `x1,y1,x2,y2`, a JSON object `{"bbox":[...],"marks":[...]}` (supporting `rect`, `brush`, and `erase` cutouts), or `@region.json`.
- Output metadata returns `source_size: [W, H]` and `output_bbox: [left, top, right, bottom]` (right/bottom exclusive) so downstream tools place cropped layers back at their exact pixel position.
- Layered ZIP packages exported from the web Layer Editor contain `layers/*.png`, `source.png` (pristine original), and `manifest.json` (with `sourceFile` and per-layer `bbox`) ready for direct local consumption.
