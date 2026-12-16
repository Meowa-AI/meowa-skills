# Full-Tile Cliff Tileset (`relief=cliff_tall`) Assembly Guide

Use this reference when generating and rendering full-tile cliffs via `meowa.py maps flat-tileset --relief cliff_tall`. For general tileset options, see [../../references/maps-tiles-and-textures.md](../../references/maps-tiles-and-textures.md).

## Generation Contract

- `--relief cliff` keeps the plateau wall inside the standard 16-tile (4×4) Dual-Grid atlas.
- `--relief cliff_tall` draws a cliff wall exactly **one tile tall** below every plateau edge, requiring **27 tiles** arranged in a fixed **4×7 map** (`256×448` at 64px or `128×224` at 32px).
- Requires `--terrain-mode dual` and the 32px or 64px `dual_grid_15` template (other combinations are rejected at submit time).
- Procedural shape options (`--shape-seed`, `--waviness`, `--roughness`, `--connect-diagonals`, `--transition-strength`) have no effect; `--cliff-color` and `--cliff-description` still apply.

```bash
python3 <skill-dir>/meowa.py maps flat-tileset \
  --tile-size 64 --terrain-mode dual --relief cliff_tall \
  --foreground-texture ./grass-64.png --background-texture ./dirt-64.png \
  --cliff-description "layered brown rock" --output-dir ./outputs/grass-cliff
```

## Vertex Classification (`U`, `T`, `L`)

Cut the generated 4×7 image into tiles of `--tile-size`; never resize it. Use standard Dual-Grid placement where painted cells are vertices and each display tile sits between four vertices offset by half a tile. Each vertex takes one of three values:

- `U` (plateau top): the cell is painted. An unpainted cell with painted cells directly above **and** below also counts as `U`, because the map has no tile for a wall directly above another plateau.
- `T` (wall): the cell directly above is `U`.
- `L` (low ground): everything else.

A tile's key is its four corners in `TL TR BL BR` order (for example, `LUUT`). Skip `LLLL` when low ground is drawn on a separate layer. The wall-foot keys `TULU` and `UTUL` have a `_round` variant: use it when the tile directly above has two plateaus touching diagonally (its top-left equals its bottom-right, its top-right equals its bottom-left, and the two pairs differ).

## Fixed 4×7 Cell Lookup Table (`x, y` = column, row)

Where a key appears twice, either cell works.

| Row | x=0 | x=1 | x=2 | x=3 |
|---|---|---|---|---|
| 0 | `LLLU` | `LLUU` | `LLUL` | `LLLU` |
| 1 | `LULU` | `UUUU` | `ULUU` | `LUUT` |
| 2 | `LUUT` | `UUTU` | `UUUT` | `UTTL` |
| 3 | `UTUL_round` | `TULU` | `UTUL` | `TLLU` |
| 4 | `ULTU` | `LUUU` | `ULUL` | `LULT` |
| 5 | `TULT` | `UUTT` | `ULTL` | `LTLL` |
| 6 | `LTUL` | `TTLL` | `TLLL` | `LLLL` |

`TULU_round` is not in the map. Assemble it from half-tile quadrants:
- Top-left quadrant: from `TLLU` `(3, 3)`
- Top-right, bottom-left, and bottom-right quadrants: from `TULU` `(1, 3)`

Note: `scripts/map-preview.py` Dual-Grid modes expect a 4×4 atlas; preview `cliff_tall` output in your own tile renderer.
