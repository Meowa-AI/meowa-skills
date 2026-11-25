# Normal maps

Create a normal map for a sprite so a game engine can light it (2D lights, rim light, bump shading). Both modes return an RGBA PNG at the source size in the OpenGL convention (x right, y up, z toward the viewer). Source alpha is kept and transparent pixels hold the flat normal `(128, 128, 255)`. For a DirectX-convention engine, invert the green channel.

## Choose a mode

| | Normal mode (local) | AI mode |
|---|---|---|
| Command | `python3 <skill-dir>/scripts/normal-map.py` | `meowart_api.py normal-map-run` |
| Cost | Free, offline, no API key | 5 credits per image |
| Input | One PNG, or a directory of frame PNGs | One static image |
| Shape | Rounds the silhouette and each color region; outlines become shallow grooves; painted shading adds small bumps | Infers semantic form (limbs, folds, armor plates) from the art |
| Use when | Frame animation, quick previews, batches, or when the result only needs soft volume | A key still asset needs more convincing form |

Start with normal mode. Use AI mode for a static asset when the local result looks too uniform. For frame animation, the local tool applies the same calculation to every frame.

Inputs may be at most 512×512 pixels. Generate the normal map at the sprite's native size, then scale both maps together with nearest-neighbor (pixel art) or smooth sampling (HD).

## Normal mode

```bash
python3 <skill-dir>/scripts/normal-map.py sprite.png --output sprite_normal.png
python3 <skill-dir>/scripts/normal-map.py frames/ --output frames_normal/
```

A directory input processes every `*.png` in it and writes same-named files into a new or empty output directory. The tool needs `numpy`, `scipy`, and `Pillow`. It uses the same basic normal-map calculation as the web tool. Feed it artwork at its native resolution.

## AI mode

```bash
python3 <skill-dir>/meowart_api.py normal-map-run --image-file sprite.png --style-mode pixel --output-dir ./normal-maps
```

`--style-mode` selects how the AI result is converted:

- `pixel` (default): the AI estimates depth for the large form, which is combined with the local silhouette rounding so edges stay crisp and pixel-aligned.
- `hd`: the AI normal map is used directly and smoothed along the art's edges; choose it for painted or high-resolution art.

The runner polls the job and downloads only the final normal map. Recover an interrupted run with `workflow-poll --workflow-id normal_map --job-id <id>`. Every AI result is checked for alignment with the source silhouette. When that check fails or generation fails, the job fails, the credits are refunded automatically, and the runner suggests normal mode; run the local tool instead of resubmitting repeatedly.

## Check the result

View the normal map beside the source at native size or an integer zoom. Surfaces facing right should be reddish, facing up greenish, and facing the viewer light blue. Preview under a moving light in the target engine before batch production.
