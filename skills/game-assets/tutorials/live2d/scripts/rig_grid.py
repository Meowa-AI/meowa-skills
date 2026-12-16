#!/usr/bin/env python3
"""只读画布坐标网格与骨骼/胶囊影响范围可视化辅助工具（不做自动绑骨）。

用途：
  1) 读取母图或单层 PNG 的画布坐标与透明裁剪框（alpha_bbox），便于手工编写 rig.json 骨链点位：
     python3 scripts/rig_grid.py --image master.png --out work/rig_grid.png [--step 50]
  2) 将手工编写的 rig.json 骨链与胶囊影响半径叠加到图层上肉眼核查：
     python3 scripts/rig_grid.py --image layers/cape.png --rig out/rig.json [--part cape] --out work/rig_check.png

stdout 只输出一行 JSON：{"width": W, "height": H, "alpha_bbox": [x0, y0, x1, y1] | null}。
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ALPHA_THRESHOLD = 8

MATERIAL_COLORS: dict[str, tuple[int, int, int]] = {
    "metal_chain": (245, 158, 11),
    "heavy_tassel": (217, 119, 6),
    "cape": (99, 102, 241),
    "long_hair": (167, 139, 250),
    "soft_cloth": (96, 165, 250),
    "silk_ribbon": (56, 189, 248),
    "feather": (52, 211, 153),
    "antenna": (244, 114, 182),
}


def compute_alpha_bbox(img: Image.Image, threshold: int = ALPHA_THRESHOLD) -> list[int] | None:
    """返回 RGBA 图像非透明像素的闭区间外框 [x0, y0, x1, y1]；全透明时返回 None。"""
    alpha = np.asarray(img.convert("RGBA"))[..., 3]
    ys, xs = np.nonzero(alpha >= threshold)
    if xs.size == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def make_checkerboard(width: int, height: int, tile: int = 16) -> Image.Image:
    """浅色中性棋盘格底图，便于同时辨认深色与浅色透明图层边缘。"""
    yy, xx = np.indices((height, width))
    parity = ((xx // tile) + (yy // tile)) & 1
    arr = np.empty((height, width, 4), dtype=np.uint8)
    arr[parity == 0] = (250, 251, 253, 255)
    arr[parity == 1] = (232, 236, 243, 255)
    return Image.fromarray(arr, mode="RGBA")


def draw_grid(base: Image.Image, step: int) -> Image.Image:
    """在画布坐标每 step px 画辅线，每 2*step px 画红线并标注坐标。"""
    w, h = base.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    major = step * 2

    for x in range(step, w, step):
        is_major = (x % major == 0)
        color = (225, 38, 38, 195) if is_major else (0, 145, 225, 125)
        d.line([(x, 0), (x, h)], fill=color, width=1)
        if is_major or step >= 45:
            label = str(x)
            tb = d.textbbox((0, 0), label)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            lx = min(x + 2, max(0, w - tw - 4))
            d.rectangle([(lx - 1, 1), (lx + tw + 2, th + 4)], fill=(255, 255, 255, 210))
            d.text((lx, 2), label, fill=(185, 28, 28, 255) if is_major else (14, 116, 178, 255))

    for y in range(step, h, step):
        is_major = (y % major == 0)
        color = (225, 38, 38, 195) if is_major else (0, 145, 225, 125)
        d.line([(0, y), (w, y)], fill=color, width=1)
        if is_major or step >= 45:
            label = str(y)
            tb = d.textbbox((0, 0), label)
            tw, th = tb[2] - tb[0], tb[3] - tb[1]
            ly = min(y + 2, max(0, h - th - 4))
            d.rectangle([(1, ly - 1), (tw + 4, ly + th + 2)], fill=(255, 255, 255, 210))
            d.text((2, ly), label, fill=(185, 28, 28, 255) if is_major else (14, 116, 178, 255))

    return Image.alpha_composite(base, overlay)


def draw_chain_capsule(size: tuple[int, int], pts: list[tuple[float, float]], radius: float, rgb: tuple[int, int, int]) -> Image.Image:
    """绘制单条骨链的半透明胶囊影响区（先画二值掩码再统一着色，避免关节重叠加深）。"""
    w, h = size
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    r = max(2.0, float(radius))
    for x, y in pts:
        md.ellipse([(x - r, y - r), (x + r, y + r)], fill=255)
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length < 1e-4:
            continue
        nx, ny = -dy / length * r, dx / length * r
        poly = [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)]
        md.polygon(poly, fill=255)

    tint = Image.new("RGBA", (w, h), (*rgb, 44))
    empty = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    return Image.composite(tint, empty, mask)


def draw_rig_overlay(base: Image.Image, rig: dict, part_filter: str | None) -> Image.Image:
    """在网格图上叠加 rig.json 骨链胶囊、方向箭头、固定根标记与材质标签。"""
    chains = rig.get("chains") or []
    if part_filter:
        chains = [c for c in chains if c.get("partId") == part_filter]

    out = base
    w, h = out.size

    # 1) 胶囊影响区
    for ch in chains:
        raw_pts = ch.get("points") or []
        if len(raw_pts) < 2:
            continue
        pts = [(float(p[0]), float(p[1])) for p in raw_pts]
        mat = str(ch.get("material") or "long_hair")
        rgb = MATERIAL_COLORS.get(mat, (167, 139, 250))
        radius = float(ch.get("radius", 38))
        out = Image.alpha_composite(out, draw_chain_capsule((w, h), pts, radius, rgb))

    # 2) 骨骼线段、方向箭头、根/关节标记与标签
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)

    for idx, ch in enumerate(chains):
        raw_pts = ch.get("points") or []
        if len(raw_pts) < 2:
            continue
        pts = [(float(p[0]), float(p[1])) for p in raw_pts]
        mat = str(ch.get("material") or "long_hair")
        cid = str(ch.get("id") or f"chain_{idx}")
        pin_root = ch.get("pinRoot", True) is not False
        rgb = MATERIAL_COLORS.get(mat, (167, 139, 250))

        # 骨段：深色描边 + 材质主色
        d.line(pts, fill=(15, 23, 42, 220), width=5)
        d.line(pts, fill=(*rgb, 255), width=3)

        # 每段中点方向箭头（根 → 梢）
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            length = math.hypot(dx, dy)
            if length < 10.0:
                continue
            ux, uy = dx / length, dy / length
            nx, ny = -uy, ux
            mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            tip = (mx + ux * 5.0, my + uy * 5.0)
            left = (mx - ux * 4.0 + nx * 4.0, my - uy * 4.0 + ny * 4.0)
            right = (mx - ux * 4.0 - nx * 4.0, my - uy * 4.0 - ny * 4.0)
            d.polygon([tip, left, right], fill=(*rgb, 255), outline=(15, 23, 42, 230))

        # 根节点方形标记（pinRoot=true 实心白底 + 材质粗框；false 仅空心框）
        rx, ry = pts[0]
        r_box = [(rx - 5, ry - 5), (rx + 5, ry + 5)]
        if pin_root:
            d.rectangle(r_box, fill=(255, 255, 255, 255), outline=(15, 23, 42, 240), width=2)
            d.rectangle([(rx - 4, ry - 4), (rx + 4, ry + 4)], outline=(*rgb, 255), width=2)
        else:
            d.rectangle(r_box, outline=(*rgb, 255), width=2)

        # 中间及末梢圆点
        for jx, jy in pts[1:]:
            d.ellipse([(jx - 3.5, jy - 3.5), (jx + 3.5, jy + 3.5)], fill=(*rgb, 255), outline=(15, 23, 42, 240), width=1)

        # 链标签：<chain_id> (<material>)
        label = f"{cid} ({mat})"
        tb = d.textbbox((0, 0), label)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        lx = max(4, min(int(rx + 8), w - tw - 8))
        ly = max(4, min(int(ry - th - 6), h - th - 6))
        d.rectangle([(lx - 3, ly - 2), (lx + tw + 3, ly + th + 2)], fill=(15, 23, 42, 215), outline=(*rgb, 240), width=1)
        d.text((lx, ly), label, fill=(248, 250, 252, 255))

    return Image.alpha_composite(out, overlay)


def render_rig_grid(
    image_path: Path,
    out_path: Path,
    step: int = 50,
    rig_path: Path | None = None,
    part_filter: str | None = None,
) -> dict:
    """渲染网格及可选骨链叠加图并保存，返回 {width, height, alpha_bbox}。"""
    step = max(10, int(step))
    src = Image.open(image_path).convert("RGBA")
    w, h = src.size
    alpha_bbox = compute_alpha_bbox(src)

    canvas = Image.alpha_composite(make_checkerboard(w, h), src)
    canvas = draw_grid(canvas, step)
    if rig_path is not None:
        rig = json.loads(rig_path.read_text(encoding="utf-8"))
        canvas = draw_rig_overlay(canvas, rig, part_filter)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path)
    return {"width": w, "height": h, "alpha_bbox": alpha_bbox}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", type=Path, required=True, help="母图或单层透明 PNG")
    ap.add_argument("--out", type=Path, required=True, help="输出检查 PNG 路径")
    ap.add_argument("--step", type=int, default=50, help="辅网格间距像素（默认 50，红线为 2*step）")
    ap.add_argument("--rig", type=Path, help="可选：叠加 rig.json 里的骨链与胶囊影响半径")
    ap.add_argument("--part", type=str, default=None, help="可选：配合 --rig 只显示指定 partId 的骨链")
    a = ap.parse_args()

    info = render_rig_grid(a.image, a.out, step=a.step, rig_path=a.rig, part_filter=a.part)
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main()
