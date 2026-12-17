# VFX Workshop

Run `node <skill-dir>/vfx/cli.cjs` with Node.js 18 or later. VFX render locally. Use `list [search]` to find a preset and `inspect <id>` to see its defaults, parameter types, ranges, and units. Searches match preset IDs, categories, and localized tags (e.g., `trail`, `afterimage`, `flying-sword`, `fire`). `list flying-sword`, `list blade/`, `list trail/`, `list afterimage/`, and `list layerfx/` show the available modules.

> **Important (`render` vs `apply`):** `render` only supports standalone `pixelfx` (e.g. `ice/frost-nova`, `melee/sword-slash`, `melee/double-slash`, `melee/spin-slash`) and `flying-sword` (`swords/*`) presets. Searching `trail` returns `trail/*` presets, which — along with `afterimage/*`, `layerfx/*`, and `glow` — require source character frames via `apply <project.json>`. For a standalone frost slash with no character frames, run `render melee/sword-slash --options '{"palette":"ice"}'`.

## Standalone effects and flying swords

```sh
node "<skill-dir>/vfx/cli.cjs" render ice/frost-nova --out ./frost --options '{"palette":"ice","seed":12}'
node "<skill-dir>/vfx/cli.cjs" render swords/sword-rain --out ./sword-rain --options '{"swordPreset":"frost","sword":{"blade":"#54d9ce"}}' --godot
```

You can pass the `defaults` object from a standalone effect’s `inspect` output directly to `render --options`. Use the selected effect's `params` object for its specific controls. `frameCount`, `frameMs`, `scale`, `flip`, `angle`, `seed`, `light` and `palette` use the workshop fields. Flying swords take a `swordPreset` and optional `sword` overrides for blade, guard, runes, glow and other blade details. Check the preset list for valid IDs. The local sheet limit is 24 million pixels. Use `--godot-only` to export a large effect at its default timing as a runnable Godot project. To export the same effect as a sheet with fewer frames, increase `frameMs`.

## Apply effects to sprite frames

Run `node "<skill-dir>/vfx/cli.cjs" apply attack.json --out ./attack-vfx --godot`. Choose one source. Paths are relative to the project JSON.

- `"source": "attack.webp"` reads a local WebP, GIF, APNG, still image or MP4, MOV or WebM video. Animated images keep their frame durations and transparency. Videos follow the workshop’s 12 FPS sampling and keep the duration of the last frame.
- `frames` accepts ordered still images with optional stage offsets and individual durations.
- `sheet` takes `image` and `json` paths for an unrotated Aseprite-style atlas.

Single-file image import uses Python 3 with Pillow. Supported formats include PNG/APNG, GIF, WebP, JPEG and BMP. Video requires `ffmpeg` and `ffprobe` on PATH. PNG frame lists and PNG atlases can run with Node.js alone. Direct media import has a 120-frame limit and the local renderer enforces its decoded pixel budget.

For example, an existing WebP can take a frost afterimage with `{"source":"attack.webp","effects":[{"kind":"afterimage","preset":"frost"}]}`. You can use the `defaults` object from `inspect afterimage/<preset>` or `inspect layerfx/<id>` as an entry in `effects`.

```json
{
  "name": "Sword attack",
  "frames": [
    {"path": "frames/01.png", "durationMs": 90},
    {"path": "frames/02.png", "durationMs": 55},
    {"path": "frames/03.png", "durationMs": 110}
  ],
  "effects": [
    {"kind": "trail", "skin": "radiant", "palette": "gold", "keys": [
      {"index": 0, "stick": {"ax": 30, "ay": 31, "bx": 16, "by": 15}},
      {"index": 1, "stick": {"ax": 32, "ay": 31, "bx": 55, "by": 23}},
      {"index": 2, "stick": {"ax": 34, "ay": 32, "bx": 56, "by": 44}}
    ]},
    {"kind": "afterimage", "preset": "frost", "opacity": 0.5},
    {"kind": "layerfx", "fxId": "outline-glow"},
    {"kind": "glow"}
  ]
}
```

Place at least two blade keys using zero-based frame indices. `ax, ay` mark the grip and `bx, by` the blade tip, in stage pixels with +x right and +y down. Inspect the actual sprites to place these points. Trail `frameDepths` can map zero-based frame indices to `front` or `back`, and a flat trail can set `splitDepth`. Afterimages default behind the source. Set `behind` to move a whole trail, afterimage, or pixel effect behind the sprite. On a trail with `frameDepths`, `behind: true` makes the back the default until the first depth change. For a flat trail without manual depth changes, choose either whole-layer `behind` placement or an automatic `splitDepth`. Use `{ "kind": "pixelfx", "fxId": "...", "x": 32, "y": 64, "startMs": 90 }` to add an independent effect at a stage anchor. Layer effects apply in order with self-glow last. Their `from` and `to` bounds are zero-based and inclusive. Set `loop` on the project to repeat the character during a longer timeline, or `sampling` to `linear` for HD Godot texture filtering. Set the afterimage’s own `pixelMode` to `smooth` to change how its coverage is drawn.

## Review and deliver

Open `sheet.png` to check the silhouette, timing and transparency at game scale. Read `sheet.json` for cell order, durations, stage bounds and anchor. Adjust the effect options or blade keys and render again if the effect misses the motion. Deliver the PNG and JSON together. PNG sheets and Godot exports preserve short frame boundaries. Use a fresh `--out` directory for each export because the CLI replaces output files of the same name.

Use `--godot` for the sheet, JSON, and `godot.zip`. Use `--godot-only` to write just `godot.zip` without baking an atlas. The recipient can extract it and open `project.godot` in Godot 4.4+. The demo plays the sprite and code-driven pixel effects, flying swords, trails and afterimages. Layer effects and glow are baked into the character frames. Afterimages follow their original source frames and their own timing. The CLI reads its bundled source archive automatically as part of export.

[Third-party notices](THIRD-PARTY.md) cover PixelFX and the Frame-sequence references for blade trails and afterimages.
