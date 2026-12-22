#!/usr/bin/env python3
"""Review numbered pixel frames and pack one horizontal PNG per named action, offline with Pillow."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from PIL import Image, ImageDraw


class Frame(NamedTuple):
    image: Image.Image
    source: str
    duration: int | None
    loop: bool | None
    needs_loop: bool = False


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def inputs(root, sources):
    """Expand local action packs without letting their metadata select unrelated files."""
    for source in sources:
        path = root / source["file"]
        if path.name.lower() != "template_manifest.json":
            yield path, source, {}
            continue
        require(set(source) == {"file"}, "an action pack defines its own frame grid")
        pack = read_json(path)["actions"]
        require(pack, "empty action pack")
        for entry in pack:
            strip = (path.parent / entry["source_image"]).resolve()
            require(path.parent.resolve() in strip.parents, "source_image must be inside the action pack")
            yield strip, {}, entry


def action_tiles(action, boxes):
    """Restore the source canvas of aligned Meowa action packs and animation atlases."""
    timing = action.get("durations_ms", action.get("durations"))
    if timing is not None:
        require(len(timing) == len(boxes), "invalid action durations")
    elif action.get("fps"):
        timing = [round(1000 / action["fps"])] * len(boxes)
    motion = action.get("motion")
    if motion:
        require(len(motion["offsets"]) == len(boxes), "invalid motion offsets")
    for i, box in enumerate(boxes):
        # A single still's default loop=False must not override a merged animation.
        item = {"duration": timing[i] if timing else None, "loop": action.get("loop") if len(boxes) > 1 else None}
        if motion:
            width, height = motion["sourceSize"]
            dx, dy = motion["offsets"][i]
            x, y = motion["origin"]
            item.update(sourceSize={"w": width, "h": height}, spriteSourceSize={"x": x + dx, "y": y + dy})
        yield box, item


def tiles(root, source, size, packed):
    """Yield atlas entries in JSON order or regular grid cells in row-major order."""
    w, h = size
    if packed:
        count, fw = packed["frame_count"], packed["frameWidth"]
        require(type(count) is int and 1 <= count <= 512 and size == (fw * count, packed["frameHeight"]),
                "action pack strip and metadata disagree")
        yield from action_tiles(packed, [(i * fw, 0, fw, h) for i in range(count)])
    elif "atlas" in source:
        require(set(source) == {"file", "atlas"}, "atlas cannot be combined with other cuts")
        atlas = read_json(root / source["atlas"])
        if isinstance(atlas.get("animations"), list):
            require(atlas["animations"], "empty animation atlas")
            for action in atlas["animations"]:
                require(1 <= len(action["frames"]) <= 8192, "invalid animation frame count")
                yield from action_tiles(action, [(r["x"], r["y"], r["w"], r["h"]) for r in action["frames"]])
            return
        items = atlas["frames"]
        require(items, "empty atlas")
        for item in items.values() if isinstance(items, dict) else items:
            rect = item["frame"]
            yield (rect["x"], rect["y"], rect["w"], rect["h"]), item
    elif "boxes" in source:
        require(set(source) == {"file", "boxes"} and source["boxes"], "supply only file and nonempty boxes")
        for box in source["boxes"]:
            yield box, {}
    else:
        cols, rows = source.get("cols", 1), source.get("rows", 1)
        require(not set(source) - {"file", "cols", "rows"} and ("cols" in source) == ("rows" in source)
                and type(cols) is type(rows) is int and cols > 0 and rows > 0 and w % cols == h % rows == 0
                and cols * rows <= 8192, "grid needs integer cols and rows dividing the image exactly")
        for y in range(0, h, h // rows):
            for x in range(0, w, w // cols):
                yield (x, y, w // cols, h // rows), {}


def load_frames(root, sources):
    frames = []
    pixels = 0

    def reserve(w, h):
        nonlocal pixels
        require(type(w) is type(h) is int and min(w, h) > 0 and max(w, h) <= 32767
                and w * h <= 4_194_304, "invalid frame size, split the source into smaller cells")
        pixels += w * h
        require(len(frames) < 8192 and pixels <= 48_000_000, "split sources into smaller templates")

    for path, source, packed in inputs(root, sources):
        with Image.open(path, formats=["PNG", "GIF", "WEBP"]) as image:
            require(image.width * image.height <= 48_000_000, "source exceeds 48 million pixels")
            if image.n_frames > 1:
                require(not packed and set(source) == {"file"}, "use an animated source without grid cuts")
                repeats = image.info.get("loop")
                loop = repeats is not None and (image.format == "GIF" or repeats != 1)
                # Meowa can encode both one-shot and looping clips with a WebP repeat count of zero.
                needs_loop = image.format == "WEBP" and repeats == 0
                # APNG can carry a separate poster that is not part of the animation.
                for i in range(int(image.info.get("default_image", False)), image.n_frames):
                    reserve(*image.size)
                    image.seek(i)
                    rgba = image.convert("RGBA")  # Loads the current WebP frame's duration.
                    duration = max(1, round(image.info.get("duration") or 100))
                    frames.append(Frame(rgba, path.name, duration, loop, needs_loop))
                continue
            for box, item in tiles(root, source, image.size, packed):
                x, y, w, h = box
                require(all(type(v) is int for v in box) and min(x, y) >= 0 and min(w, h) > 0
                        and x + w <= image.width and y + h <= image.height and w * h <= 4_194_304,
                        "frame box outside source bounds or too large, split into smaller cells")
                # Restore trimmed atlas entries on the original canvas to preserve foot placement.
                size, offset = item.get("sourceSize", {}), item.get("spriteSourceSize", {})
                tw, th = (h, w) if item.get("rotated") else (w, h)
                width, height = size.get("w", tw), size.get("h", th)
                left, top = offset.get("x", 0), offset.get("y", 0)
                reserve(width, height)
                require(type(left) is type(top) is int and -tw < left < width and -th < top < height,
                        "frame outside atlas canvas bounds")
                tile = image.crop((x, y, x + w, y + h)).convert("RGBA")
                if item.get("rotated"):
                    tile = tile.transpose(Image.Transpose.ROTATE_90)
                if left or top or tile.size != (width, height):
                    # Alignment may discard transparent padding, but never visible pixels.
                    a, b, c, d = tile.getbbox() or (0, 0, 0, 0)
                    require(not c or (a + left >= 0 and b + top >= 0 and c + left <= width and d + top <= height),
                            "visible pixels outside atlas canvas bounds")
                    canvas = Image.new("RGBA", (width, height))
                    canvas.paste(tile, (left, top))
                    tile = canvas
                frames.append(Frame(tile, path.name, item.get("duration"), item.get("loop")))
    require(frames, "provide at least one source frame")
    return frames


def inspect(frames, out):
    index = {"previews": [], "frames": []}
    for start in range(0, len(frames), 64):
        batch = frames[start:start + 64]
        page = Image.new("RGB", (min(8, len(batch)) * 128, ((len(batch) + 7) // 8) * 144), "#343434")
        draw = ImageDraw.Draw(page)
        for pos, frame in enumerate(batch):
            image = frame.image
            number = start + pos + 1
            blank = not image.getbbox()
            index["frames"].append({"frame": number, "source": frame.source, "size": image.size,
                                    "duration": frame.duration, "blank": blank})
            x, y = pos % 8 * 128, pos // 8 * 144
            scale = 120 / max(image.size)
            if scale > 1:
                scale = int(scale)
            tile = image.resize(tuple(max(1, round(n * scale)) for n in image.size), Image.Resampling.NEAREST)
            page.paste(tile, (x + 64 - tile.width // 2, y + 62 - tile.height // 2), tile)
            draw.text((x + 4, y + 126), f"{number}  {'blank' if blank else ''}", fill="white")
        name = f"preview_{len(index['previews']) + 1:03}.png"
        page.save(out / name)
        index["previews"].append(name)
    return index


def playback(action, group):
    timed = "durations" in action
    durations = action.get("durations")
    if not timed and "fps" not in action and any(f.duration is not None for f in group):
        durations = [f.duration if f.duration is not None else round(1000 / 7) for f in group]
    result = {}
    if timed or durations is not None:
        require(isinstance(durations, list) and len(durations) == len(group)
                and all(type(ms) is int and 1 <= ms <= 16_777_215 for ms in durations)
                and sum(durations) <= 2_147_483_647, "provide one valid duration in ms per frame")
        result["durations"] = durations
    fps = action.get("fps", 1000 * len(group) / sum(durations) if durations else 7)
    require(type(fps) in (int, float) and (1000 / 16_777_215 if durations else 0.01) <= fps <= 1000,
            "invalid fps")
    require("loop" in action or not any(f.needs_loop for f in group),
            f'{action["name"]}: set "loop": false for one play or "loop": true to repeat this WebP')
    loop = action.get("loop", next((f.loop for f in group if f.loop is not None), len(group) > 1))
    require(type(loop) is bool, "loop must be true or false")
    return {**result, "fps": fps, "loop": loop}


def pack(spec, frames, out):
    title, view = spec["title"].strip(), spec["view_profile"]
    require(0 < len(title) <= 120, "provide a template title up to 120 characters")
    require(view.get("camera") in ("side", "oblique", "top", "iso", "front"), "choose a camera")
    require(view.get("mode") in ("single", "two", "four", "eight"), "choose a direction mode")
    require(set(view) == {"camera", "mode"}, "expected only camera and mode in view_profile")
    require(1 <= len(spec["actions"]) <= 256, "provide 1 to 256 actions")
    actions, sizes, used, labels = [], [], set(), set()
    count = pixels = 0

    def check_ids(ids):
        require(isinstance(ids, list) and all(type(i) is int and 1 <= i <= len(frames) for i in ids),
                "use 1-based frame numbers from the preview")

    excluded = spec.get("exclude", [])
    check_ids(excluded)
    for pos, action in enumerate(spec["actions"], 1):
        name, facing, ids = action["name"].strip(), action["facing"], action["frames"]
        require(0 < len(name) <= 120, f"provide an action name up to 120 characters for action {pos}")
        require(facing in ("left", "right", "up", "down", "up_left", "up_right", "down_left", "down_right", "mixed"),
                f"set an explicit facing for {name}")
        check_ids(ids)
        require(1 <= len(ids) <= 512, f"{name} requires 1 to 512 frames")
        used.update(ids)
        group = [frames[i - 1] for i in ids]
        label = name.casefold()
        require((label, facing) not in labels, f"duplicate action name and facing at action {pos}")
        labels.add((label, facing))
        # A meaningful single-clip filename or an attack variant such as Attack_2 is valid.
        stem = re.sub(r"(?:[\s_.-]+\d+)+$", "", label)
        sources = {Path(f.source).stem.casefold() for f in group}
        placeholder = re.fullmatch(r"\d+|(?:action|anim(?:ation)?|clip|frame|row|strip|sheet|动作|動作|帧|幀)[\s_.-]*\d*", label)
        filename = stem in sources and (label != stem or re.search(r"(?:^|[\s_.-])(?:sprite)?sheet$", stem))
        require(not placeholder and not filename,
                f"review the motion and replace the placeholder action name at action {pos}")
        w = max(f.image.width for f in group)
        h = max(f.image.height for f in group)
        require(any(f.image.getbbox() for f in group), f"{name} contains only blank frames")
        area = w * h * len(group)
        count += len(group)
        pixels += area
        require(w * h <= 4_194_304 and w * len(group) <= 32767 and (len(group) == 1 or max(w, h) <= 16383)
                and area <= 16_777_216 and count <= 8192 and pixels <= 48_000_000,
                f"size limit at {name}. Split the action or template.")
        sizes.append((w, h))
        actions.append({"file": f"action_{pos:03}.png", "frame_count": len(group), "name": name,
                        "facing": facing, **playback(action, group)})
    require(used.isdisjoint(excluded), "exclude cannot contain assigned frames")
    missing = set(range(1, len(frames) + 1)) - used - set(excluded)
    require(not missing, f"unassigned frames {sorted(missing)}. Assign or explicitly exclude them.")
    for action, entry, (w, h) in zip(spec["actions"], actions, sizes):
        ids = action["frames"]
        strip = Image.new("RGBA", (w * len(ids), h))
        for i, number in enumerate(ids):
            frame = frames[number - 1].image
            strip.paste(frame, (i * w + (w - frame.width) // 2, h - frame.height))
        strip.save(out / entry["file"])
    return {"title": title, "view_profile": view, "actions": actions}


def write_output(spec, root, out, review):
    out.mkdir(parents=True, exist_ok=True)
    message = "use a new or empty output directory"
    claim = out / ".reskin-strips"
    # A successful mkdir owns the claim. Never remove another run's reservation.
    try:
        claim.mkdir()
    except FileExistsError:
        raise ValueError(f"output directory already in use or interrupted, {message}") from None
    try:
        require(all(p == claim for p in out.iterdir()), message)
        with TemporaryDirectory(dir=claim) as folder:
            stage = Path(folder)
            frames = load_frames(root, spec["sources"])
            result = inspect(frames, stage) if review else pack(spec, frames, stage)
            path = out / ("index.json" if review else "manifest.json")
            (stage / path.name).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            # Keep the claim through publication. A reader may use the JSON as soon as it appears.
            require(all(p == claim for p in out.iterdir()), message)
            images = result["previews"] if review else [a["file"] for a in result["actions"]]
            for name in images:
                (stage / name).rename(out / name)
            (stage / path.name).rename(path)
            return {"frames": len(frames), "output": str(path)}
    finally:
        claim.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="JSON with sources, title, view_profile, actions and optional exclude")
    parser.add_argument("--output-dir", type=Path, required=True, help="New or empty directory")
    parser.add_argument("--inspect", action="store_true", help="Only number the source frames for visual review")
    args = parser.parse_args()
    try:
        spec = read_json(args.spec)
        print(json.dumps(write_output(spec, args.spec.parent, args.output_dir.resolve(), args.inspect)))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError, Image.DecompressionBombError) as exc:
        parser.error(f"Invalid source or specification: {exc}")


if __name__ == "__main__":
    main()
