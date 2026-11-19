# VFX Workshop

Run `node <skill-dir>/vfx/cli.cjs` with Node.js 18 or later. VFX render locally. Use `list [search]` to find a preset and `inspect <id>` to see its defaults and parameters. `list flying-sword`, `list blade/`, `list trail/`, `list afterimage/`, and `list layerfx/` show the available modules.

## Standalone effects and flying swords

```sh
node "<skill-dir>/vfx/cli.cjs" render ice/frost-nova --out ./frost --options '{"palette":"ice","seed":12}'
node "<skill-dir>/vfx/cli.cjs" render swords/sword-rain --out ./sword-rain --options '{"swordPreset":"frost","sword":{"blade":"#54d9ce"}}' --godot
```

You can pass the `defaults` object from a standalone effect’s `inspect` output directly to `render --options`. Use the selected effect's `params` object for its specific controls. `frameCount`, `frameMs`, `scale`, `flip`, `angle`, `seed`, `light` and `palette` use the workshop fields. Flying swords take a `swordPreset` and optional `sword` overrides for blade, guard, runes, glow and other blade details. Check the preset list for valid IDs. The local sheet limit is 24 million pixels. For a large standalone effect such as `explosions/nuke`, use `--options '{"frameMs":50}'` to sample the full effect with fewer frames.

## Apply effects to sprite frames

Run `node "<skill-dir>/vfx/cli.cjs" apply attack.json --out ./attack-vfx --godot`. The input contains ordered PNG frames with optional stage offsets, or a `sheet` object with `image` and `json` pointing to a PNG atlas and its unrotated Aseprite-style frame metadata. Paths are relative to the project JSON. You can use the `defaults` object from `inspect afterimage/<preset>` as an entry in `effects`.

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

With `--godot`, also deliver `godot.zip`. The recipient can extract it and open `project.godot` in Godot 4.4+. The demo plays the sprite and code-driven pixel effects, flying swords, trails and afterimages. Layer effects and glow are baked into the character frames. Afterimages follow their original source frames and their own timing. The CLI reads its bundled source archive automatically as part of export.

[Third-party notices](THIRD-PARTY.md) cover PixelFX and the Frame-sequence references for blade trails and afterimages.
