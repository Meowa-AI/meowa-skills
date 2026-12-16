#!/usr/bin/env python3
"""母图眼部网格放大图：按画布坐标每 5px 画一条网格线（10 的倍数为红色并标注坐标）。

用途：量母图的可见虹膜框与眼裂上下沿，写进 spec.json；作画时把自己的渲染裁同一框对照；门禁看板也用它。

  python3 scripts/eye_grid.py --image master.png --box 355 215 440 285 --out eye_R.png [--scale 6]
  python3 scripts/eye_grid.py --image render.png --spec spec.json --out-dir <目录>   # 按 spec 两只眼各出一张
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


def flatten(img: Image.Image, bg=(255, 255, 255)) -> Image.Image:
    """透明背景铺白，便于肉眼读线稿。"""
    img = img.convert("RGBA")
    base = Image.new("RGBA", img.size, bg + (255,))
    return Image.alpha_composite(base, img).convert("RGB")


def grid_crop(img: Image.Image, box, scale: int = 6) -> Image.Image:
    """裁出 box=(x0, y0, x1, y1)（画布坐标，右下不含）并最近邻放大，叠加带坐标标注的网格。"""
    x0, y0, x1, y1 = (int(v) for v in box)
    crop = flatten(img).crop((x0, y0, x1, y1)).resize(((x1 - x0) * scale, (y1 - y0) * scale), Image.NEAREST)
    d = ImageDraw.Draw(crop)
    for x in range(x0 - x0 % 5 + 5, x1, 5):
        gx = (x - x0) * scale
        d.line([(gx, 0), (gx, crop.height)], fill=(255, 0, 0) if x % 10 == 0 else (0, 160, 255))
        if x % 10 == 0:
            d.text((gx + 2, 2), str(x), fill=(0, 0, 255))
    for y in range(y0 - y0 % 5 + 5, y1, 5):
        gy = (y - y0) * scale
        d.line([(0, gy), (crop.width, gy)], fill=(255, 0, 0) if y % 10 == 0 else (0, 160, 255))
        if y % 10 == 0:
            d.text((2, gy + 2), str(y), fill=(0, 0, 255))
    return crop


def eye_box(eye: dict, pad_x: int = 22, pad_y: int = 12) -> tuple[int, int, int, int]:
    """由规格里的 iris_box / opening 推出网格裁剪框；规格可用 grid_box 直接指定。"""
    if "grid_box" in eye:
        return tuple(int(v) for v in eye["grid_box"])
    ix0, iy0, ix1, iy1 = eye["iris_box"]
    top, bottom = eye.get("opening", [iy0, iy1])
    w = ix1 - ix0
    return (int(ix0 - max(pad_x, w * 0.5)), int(min(iy0, top) - pad_y),
            int(ix1 + max(pad_x, w * 0.5)) + 1, int(max(iy1, bottom) + pad_y) + 1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--box", type=int, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
    ap.add_argument("--out", type=Path, help="配合 --box")
    ap.add_argument("--spec", type=Path, help="按 spec.json 的 eyes 裁两只眼，写 <out-dir>/eye_R.png、eye_L.png")
    ap.add_argument("--out-dir", type=Path)
    ap.add_argument("--scale", type=int, default=6)
    a = ap.parse_args()
    img = Image.open(a.image)
    if a.box and a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        grid_crop(img, a.box, a.scale).save(a.out)
        print(a.out)
    elif a.spec and a.out_dir:
        a.out_dir.mkdir(parents=True, exist_ok=True)
        for side, eye in json.loads(a.spec.read_text(encoding="utf-8"))["eyes"].items():
            p = a.out_dir / f"eye_{side}.png"
            grid_crop(img, eye_box(eye), a.scale).save(p)
            print(p)
    else:
        ap.error("用 --box + --out，或 --spec + --out-dir")


if __name__ == "__main__":
    main()
