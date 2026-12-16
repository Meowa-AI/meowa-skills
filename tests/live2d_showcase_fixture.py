"""Deterministic hybrid PNG + SVG Live2D showcase generator for examples/ and tests/.

Generates a clean, 2x-supersampled stylized bust portrait (320x420) with:
- 7 transparent PNG layers (back_hair, cape_back, body, face, hair_bangs, gold_chain_R, silk_ribbon_L)
- 14 pure-vector SVG facial layers (7-piece eyes R/L + mouth_closed + mouth_open)
- Hand-authored rig.json v2 with interleaved PNG-over-SVG zIndex, 3-chain sheet cape,
  2-chain sheet back hair, 3-chain sheet bangs & side locks, heavy metal_chain earring, and light silk_ribbon!
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 320, 420
SS = 2  # 2x supersampling for silky anti-aliased raster PNG layers

# Eye geometry (R = character's right = screen-left, L = character's left = screen-right)
# Generous anime eye aperture (height ~24px) with crisp round iris (diameter ~18px) for vivid X & Y gaze motion
EYE_R = {"cx": 128, "cy": 168, "ap_rx": 20, "ap_ry": 16, "iris_rx": 9.5, "iris_ry": 9.0}
EYE_L = {"cx": 192, "cy": 168, "ap_rx": 20, "ap_ry": 16, "iris_rx": 9.5, "iris_ry": 9.0}


def _pts(coords: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return [(x * SS, y * SS) for x, y in coords]


def _new_ss() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def _finish(im: Image.Image, palette_colors: int = 48) -> Image.Image:
    """Downsample 2x->1x with LANCZOS and compact RGBA palette for tiny, crisp PNG files."""
    out = im.resize((W, H), Image.Resampling.LANCZOS)
    if palette_colors > 0:
        out = out.quantize(colors=palette_colors, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    return out


def _vertical_grad_fill(mask_im: Image.Image, top_rgb: tuple[int, int, int], bot_rgb: tuple[int, int, int]) -> Image.Image:
    """Fill a monochrome mask with a smooth vertical RGB gradient."""
    w, h = mask_im.size
    m = np.asarray(mask_im, dtype=np.uint8)
    ys = np.nonzero(m > 0)[0]
    if ys.size == 0:
        return Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y0, y1 = int(ys.min()), max(int(ys.min()) + 1, int(ys.max()))
    t = np.clip((np.arange(h, dtype=np.float32) - y0) / (y1 - y0), 0.0, 1.0)[:, None, None]
    c0 = np.array(top_rgb, dtype=np.float32).reshape(1, 1, 3)
    c1 = np.array(bot_rgb, dtype=np.float32).reshape(1, 1, 3)
    rgb = np.broadcast_to(c0 * (1.0 - t) + c1 * t, (h, w, 3)).astype(np.uint8)
    rgba = np.dstack([rgb, m])
    return Image.fromarray(rgba, mode="RGBA")


def _draw_back_hair() -> Image.Image:
    mask = Image.new("L", (W * SS, H * SS), 0)
    md = ImageDraw.Draw(mask)
    poly = _pts([
        (82, 118), (94, 72), (128, 52), (160, 48), (192, 52), (226, 72), (238, 118),
        (246, 185), (252, 260), (244, 336), (222, 366), (206, 338), (192, 372),
        (160, 362), (128, 372), (114, 338), (98, 366), (76, 336), (68, 260), (74, 185),
    ])
    md.polygon(poly, fill=255)
    im = _vertical_grad_fill(mask, (58, 54, 102), (34, 32, 68))
    d = ImageDraw.Draw(im)
    for x_off in (-62, -40, -18, 18, 40, 62):
        pts = _pts([(160 + x_off, 108), (160 + x_off * 1.06, 220), (160 + x_off * 1.10, 342)])
        d.line(pts, fill=(84, 78, 142, 110), width=4)
    d.line(poly + [poly[0]], fill=(24, 22, 46, 235), width=4)
    return _finish(im)


def _draw_cape_back() -> Image.Image:
    mask = Image.new("L", (W * SS, H * SS), 0)
    md = ImageDraw.Draw(mask)
    poly = _pts([
        (90, 236), (160, 232), (230, 236),
        (252, 294), (272, 366), (264, 404),
        (214, 408), (160, 412), (106, 408),
        (56, 404), (48, 366), (68, 294),
    ])
    md.polygon(poly, fill=255)
    im = _vertical_grad_fill(mask, (49, 58, 116), (28, 34, 76))
    d = ImageDraw.Draw(im)
    for x0, x1 in ((108, 92), (160, 160), (212, 228)):
        d.line(_pts([(x0, 244), (x1, 398)]), fill=(20, 24, 56, 130), width=6)
    hem_outer = _pts([(56, 394), (106, 398), (160, 402), (214, 398), (264, 394)])
    d.line(hem_outer, fill=(216, 174, 78, 230), width=6)
    d.line(poly + [poly[0]], fill=(20, 22, 48, 235), width=4)
    return _finish(im)


def _draw_body() -> Image.Image:
    im, d = _new_ss()
    d.rounded_rectangle(_pts([(145, 206), (175, 250)]), radius=12, fill=(250, 218, 200, 255), outline=(146, 102, 92, 220), width=3)
    d.pieslice(_pts([(143, 198), (177, 234)]), start=0, end=180, fill=(224, 178, 158, 200))

    torso_mask = Image.new("L", (W * SS, H * SS), 0)
    td = ImageDraw.Draw(torso_mask)
    torso_poly = _pts([
        (110, 244), (144, 236), (176, 236), (210, 244),
        (224, 286), (218, 396), (102, 396), (96, 286),
    ])
    td.polygon(torso_poly, fill=255)
    torso = _vertical_grad_fill(torso_mask, (242, 244, 250), (208, 214, 232))
    im = Image.alpha_composite(im, torso)
    d = ImageDraw.Draw(im)

    bodice = _pts([(116, 252), (146, 266), (174, 266), (204, 252), (210, 396), (110, 396)])
    d.polygon(bodice, fill=(44, 50, 88, 255), outline=(22, 25, 48, 235), width=4)
    collar_l = _pts([(144, 236), (112, 244), (132, 280), (160, 266)])
    collar_r = _pts([(176, 236), (208, 244), (188, 280), (160, 266)])
    d.polygon(collar_l, fill=(246, 248, 252, 255), outline=(56, 62, 98, 220), width=3)
    d.polygon(collar_r, fill=(246, 248, 252, 255), outline=(56, 62, 98, 220), width=3)
    d.polygon(_pts([(160, 266), (142, 282), (148, 294), (160, 276)]), fill=(182, 62, 96, 255))
    d.polygon(_pts([(160, 266), (178, 282), (172, 294), (160, 276)]), fill=(182, 62, 96, 255))
    d.ellipse(_pts([(152, 260), (168, 276)]), fill=(238, 192, 82, 255), outline=(138, 96, 28, 255), width=3)
    d.line(torso_poly + [torso_poly[0]], fill=(24, 26, 48, 235), width=4)
    return _finish(im)


def _draw_face() -> Image.Image:
    im, d = _new_ss()
    d.ellipse(_pts([(88, 158), (108, 190)]), fill=(252, 222, 206, 255), outline=(148, 102, 94, 225), width=3)
    d.ellipse(_pts([(212, 158), (232, 190)]), fill=(252, 222, 206, 255), outline=(148, 102, 94, 225), width=3)

    face_mask = Image.new("L", (W * SS, H * SS), 0)
    fd = ImageDraw.Draw(face_mask)
    head_poly = _pts([
        (160, 82), (196, 86), (218, 108), (223, 146), (218, 184),
        (198, 212), (172, 226), (160, 229), (148, 226), (122, 212),
        (102, 184), (97, 146), (102, 108), (124, 86),
    ])
    fd.polygon(head_poly, fill=255)
    face_mask = face_mask.filter(ImageFilter.GaussianBlur(radius=3))
    face_mask = face_mask.point(lambda p: 255 if p >= 128 else 0)
    face_fill = _vertical_grad_fill(face_mask, (255, 234, 222), (248, 214, 196))
    im = Image.alpha_composite(im, face_fill)

    blush = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    bd = ImageDraw.Draw(blush)
    bd.ellipse(_pts([(108, 182), (134, 195)]), fill=(244, 146, 154, 95))
    bd.ellipse(_pts([(186, 182), (212, 195)]), fill=(244, 146, 154, 95))
    blush = blush.filter(ImageFilter.GaussianBlur(radius=7))
    im = Image.alpha_composite(im, blush)

    d = ImageDraw.Draw(im)
    d.line(_pts([(159, 183), (161, 188), (158, 190)]), fill=(176, 126, 114, 210), width=3)
    d.line(head_poly + [head_poly[0]], fill=(140, 96, 88, 220), width=4)
    return _finish(im)


def _draw_hair_bangs() -> Image.Image:
    """Front bangs & crown hair — visibly overlaps SVG brows while keeping eye apertures clear."""
    mask = Image.new("L", (W * SS, H * SS), 0)
    md = ImageDraw.Draw(mask)
    bangs_poly = _pts([
        (90, 142), (96, 94), (122, 66), (160, 58), (198, 66), (224, 94), (230, 142),
        # Screen-right framing side lock (outside L eye)
        (232, 198), (220, 226), (212, 180), (208, 138),
        # Bangs overlapping SVG brows cleanly above eye openings
        (194, 144), (186, 122), (174, 145), (166, 126),
        (160, 160), (154, 126),
        (146, 145), (134, 122), (126, 144),
        # Screen-left framing side lock (outside R eye)
        (112, 138), (108, 180), (100, 226), (88, 198),
    ])
    md.polygon(bangs_poly, fill=255)
    im = _vertical_grad_fill(mask, (98, 92, 168), (58, 54, 112))
    d = ImageDraw.Draw(im)
    d.arc(_pts([(110, 84), (210, 132)]), start=205, end=335, fill=(166, 162, 228, 165), width=8)
    for pts in (
        [(134, 86), (126, 140)],
        [(154, 80), (154, 126)],
        [(166, 80), (166, 126)],
        [(186, 86), (194, 140)],
    ):
        d.line(_pts(pts), fill=(36, 32, 74, 190), width=3)
    d.line(bangs_poly + [bangs_poly[0]], fill=(26, 24, 54, 235), width=4)
    return _finish(im)


def _draw_gold_chain_r() -> Image.Image:
    """Heavy gold chain earring pendant on character-right (screen-left, x=94, y=180..294)."""
    im, d = _new_ss()
    cx = 94
    d.ellipse(_pts([(cx - 5, 176), (cx + 5, 186)]), fill=(252, 214, 98, 255), outline=(140, 92, 20, 255), width=3)
    for y in range(188, 272, 12):
        d.ellipse(
            _pts([(cx - 4.5, y), (cx + 4.5, y + 11)]),
            fill=(242, 190, 68, 255),
            outline=(132, 84, 18, 255),
            width=3,
        )
        d.ellipse(_pts([(cx - 1.8, y + 3), (cx + 1.8, y + 8)]), fill=(0, 0, 0, 0))
    diamond = _pts([(cx, 268), (cx + 10, 282), (cx, 298), (cx - 10, 282)])
    d.polygon(diamond, fill=(248, 202, 78, 255), outline=(126, 78, 16, 255), width=3)
    inner = _pts([(cx, 274), (cx + 5, 282), (cx, 290), (cx - 5, 282)])
    d.polygon(inner, fill=(224, 88, 112, 255))
    return _finish(im)


def _draw_silk_ribbon_l() -> Image.Image:
    """Light flowing sky-cyan silk ribbon hanging from hair clip on character-left (screen-right)."""
    mask = Image.new("L", (W * SS, H * SS), 0)
    md = ImageDraw.Draw(mask)
    ribbon_poly = _pts([
        (220, 148), (234, 148),
        (240, 190), (248, 238), (254, 286), (244, 304), (238, 288), (228, 302),
        (226, 250), (222, 198),
    ])
    md.polygon(ribbon_poly, fill=255)
    im = _vertical_grad_fill(mask, (112, 212, 248), (56, 152, 224))
    d = ImageDraw.Draw(im)
    d.line(_pts([(227, 154), (235, 218), (242, 284)]), fill=(214, 244, 255, 165), width=5)
    d.ellipse(_pts([(216, 142), (238, 158)]), fill=(138, 222, 252, 255), outline=(34, 96, 152, 235), width=3)
    d.line(ribbon_poly + [ribbon_poly[0]], fill=(32, 92, 148, 225), width=3)
    return _finish(im)


def _svg_wrap(inner: str, defs: str = "") -> str:
    defs_block = f"<defs>{defs}</defs>" if defs else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">{defs_block}{inner}</svg>\n'


def _eye_paths(eye: dict) -> dict[str, str]:
    cx, cy, rx, ry = eye["cx"], eye["cy"], eye["ap_rx"], eye["ap_ry"]
    x0, x1 = cx - rx, cx + rx
    top_ctrl = cy - int(ry * 1.50)
    bot_ctrl = cy + int(ry * 1.45)
    closed_y = cy + 3
    return {
        "ap_open": f"M {x0} {cy} Q {cx} {top_ctrl} {x1} {cy} Q {cx} {bot_ctrl} {x0} {cy} Z",
        "ap_closed": f"M {x0} {closed_y} Q {cx} {closed_y} {x1} {closed_y} Q {cx} {closed_y} {x0} {closed_y} Z",
        "lid_open": f"M {x0 - 2} {cy} Q {cx} {top_ctrl - 2} {x1 + 2} {cy}",
        "lid_closed": f"M {x0 - 2} {closed_y} Q {cx} {closed_y + 2} {x1 + 2} {closed_y}",
        "lower_lid": f"M {x0 + 3} {cy + 2} Q {cx} {bot_ctrl - 1} {x1 - 3} {cy + 2}",
        "brow": f"M {x0 + 1} {cy - 27} Q {cx} {cy - 32} {x1 - 1} {cy - 26}",
    }


def _build_svg_layers() -> tuple[dict[str, str], dict]:
    svgs: dict[str, str] = {}
    eyes_rig: dict = {"range": {"lookX": [-5, 5], "lookY": [-4, 4]}}

    for side, eye in (("R", EYE_R), ("L", EYE_L)):
        cx, cy = eye["cx"], eye["cy"]
        irx, iry = eye["iris_rx"], eye["iris_ry"]
        p = _eye_paths(eye)

        ap_def = f'<clipPath id="aperture_{side}"><path id="ap_{side}" d="{p["ap_open"]}"/></clipPath>'
        svgs[f"sclera_{side}"] = _svg_wrap(
            f'<g clip-path="url(#aperture_{side})">'
            f'<ellipse cx="{cx}" cy="{cy}" rx="{eye["ap_rx"] + 2}" ry="{eye["ap_ry"] + 2}" fill="#fcfdff"/>'
            f'<path d="M {cx - eye["ap_rx"] - 2} {cy - 5} Q {cx} {cy - eye["ap_ry"] + 4} {cx + eye["ap_rx"] + 2} {cy - 5} '
            f'L {cx + eye["ap_rx"] + 2} {cy - eye["ap_ry"] - 6} L {cx - eye["ap_rx"] - 2} {cy - eye["ap_ry"] - 6} Z" fill="#d8e0f0" opacity="0.65"/>'
            f"</g>",
            defs=ap_def,
        )

        iris_grad = (
            f'<radialGradient id="irisGrad_{side}" cx="50%" cy="62%" r="60%">'
            f'<stop offset="0%" stop-color="#60a5fa"/>'
            f'<stop offset="55%" stop-color="#2563eb"/>'
            f'<stop offset="100%" stop-color="#172554"/>'
            f"</radialGradient>"
        )
        svgs[f"iris_{side}"] = _svg_wrap(
            f'<g clip-path="url(#aperture_{side})">'
            f'<g class="gaze{side}">'
            f'<ellipse cx="{cx}" cy="{cy}" rx="{irx}" ry="{iry}" fill="url(#irisGrad_{side})" stroke="#131b3a" stroke-width="1.2"/>'
            f'<ellipse cx="{cx}" cy="{cy + 0.6}" rx="{irx * 0.42:.1f}" ry="{iry * 0.46:.1f}" fill="#0f172a"/>'
            f'<ellipse cx="{cx}" cy="{cy + 4.4}" rx="{irx * 0.56:.1f}" ry="{iry * 0.24:.1f}" fill="#93c5fd" opacity="0.65"/>'
            f"</g></g>",
            defs=iris_grad,
        )

        svgs[f"highlight_{side}"] = _svg_wrap(
            f'<g clip-path="url(#aperture_{side})">'
            f'<g class="gaze{side}">'
            f'<circle cx="{cx - 3.6}" cy="{cy - 3.6}" r="2.4" fill="#ffffff"/>'
            f'<circle cx="{cx + 3.4}" cy="{cy + 2.8}" r="1.1" fill="#e0f2fe" opacity="0.9"/>'
            f"</g></g>"
        )

        svgs[f"lashes_lower_{side}"] = _svg_wrap(
            f'<path id="lashes_lower_{side}" d="{p["lower_lid"]}" stroke="#334155" stroke-width="1.6" stroke-linecap="round" fill="none"/>'
        )
        svgs[f"lashes_upper_{side}"] = _svg_wrap(
            f'<path id="lashes_upper_{side}" d="{p["lid_open"]}" stroke="#18182e" stroke-width="3.6" stroke-linecap="round" fill="none"/>'
        )
        svgs[f"brow_{side}"] = _svg_wrap(
            f'<path id="brow_{side}" d="{p["brow"]}" stroke="#3e396e" stroke-width="2.6" stroke-linecap="round" fill="none"/>'
        )

        eyes_rig[side] = {
            "apertureId": f"aperture_{side}",
            "apertureShapeId": f"ap_{side}",
            "gazeClass": f"gaze{side}",
            "lidUpperId": f"lashes_upper_{side}",
            "lidLowerId": f"lashes_lower_{side}",
            "browId": f"brow_{side}",
            "openCenterY": cy,
            "openRy": eye["ap_ry"],
            "closedY": cy + 3,
            "apertureOpenPath": p["ap_open"],
            "apertureClosedPath": p["ap_closed"],
            "lidUpperOpenPath": p["lid_open"],
            "lidUpperClosedPath": p["lid_closed"],
        }

    svgs["mouth_closed"] = _svg_wrap(
        '<path id="mouth_closed" d="M 150 203 Q 160 209 170 203" stroke="#9e4d58" stroke-width="2.2" stroke-linecap="round" fill="none"/>'
    )
    svgs["mouth_open"] = _svg_wrap(
        '<g id="mouth_open">'
        '<path d="M 149 202 Q 160 204 171 202 Q 169 215 160 216 Q 151 215 149 202 Z" fill="#8f2d42" stroke="#702032" stroke-width="1.6"/>'
        '<ellipse cx="160" cy="212" rx="6.5" ry="3.2" fill="#e57388"/>'
        '<path d="M 152 203.5 Q 160 205.5 168 203.5" stroke="#ffffff" stroke-width="2" stroke-linecap="round" fill="none"/>'
        "</g>"
    )
    return svgs, eyes_rig


def _draw_master_eyes_and_mouth(base: Image.Image) -> Image.Image:
    """Paint raster eyes & closed mouth at matching coordinates onto base for an independent PIL master."""
    im = base.convert("RGBA").resize((W * SS, H * SS), Image.Resampling.LANCZOS)
    d = ImageDraw.Draw(im)

    for eye in (EYE_R, EYE_L):
        cx, cy = eye["cx"], eye["cy"]
        rx, ry = eye["ap_rx"], eye["ap_ry"]
        irx, iry = eye["iris_rx"], eye["iris_ry"]
        d.ellipse(_pts([(cx - rx, cy - ry + 4), (cx + rx, cy + ry - 4)]), fill=(252, 253, 255, 255))
        d.ellipse(_pts([(cx - irx, cy - iry), (cx + irx, cy + iry)]), fill=(37, 99, 235, 255), outline=(19, 27, 58, 255), width=2)
        d.ellipse(_pts([(cx - irx * 0.42, cy - iry * 0.46 + 0.6), (cx + irx * 0.42, cy + iry * 0.46 + 0.6)]), fill=(15, 23, 42, 255))
        d.ellipse(_pts([(cx - 6.0, cy - 6.0), (cx - 1.2, cy - 1.2)]), fill=(255, 255, 255, 255))
        d.arc(_pts([(cx - rx - 2, cy - ry + 2), (cx + rx + 2, cy + ry + 2)]), start=185, end=355, fill=(24, 24, 46, 255), width=7)
        d.arc(_pts([(cx - rx + 1, cy - 32), (cx + rx - 1, cy - 18)]), start=195, end=345, fill=(62, 57, 110, 255), width=5)

    d.arc(_pts([(150, 197), (170, 209)]), start=10, end=170, fill=(158, 77, 88, 255), width=4)
    return im.resize((W, H), Image.Resampling.LANCZOS)


def build_hybrid_showcase(char_dir: Path, master_path: Path, spec_path: Path) -> dict:
    """Write complete hybrid character directory (layers/, rig.json, notes.md), master.png, and spec.json."""
    layers_dir = char_dir / "layers"
    layers_dir.mkdir(parents=True, exist_ok=True)
    master_path.parent.mkdir(parents=True, exist_ok=True)
    spec_path.parent.mkdir(parents=True, exist_ok=True)

    png_layers = {
        "back_hair": _draw_back_hair(),
        "cape_back": _draw_cape_back(),
        "body": _draw_body(),
        "face": _draw_face(),
        "hair_bangs": _draw_hair_bangs(),
        "gold_chain_R": _draw_gold_chain_r(),
        "silk_ribbon_L": _draw_silk_ribbon_l(),
    }
    for pid, im in png_layers.items():
        im.save(layers_dir / f"{pid}.png", optimize=True)

    svg_layers, eyes_rig = _build_svg_layers()
    for pid, svg_text in svg_layers.items():
        (layers_dir / f"{pid}.svg").write_text(svg_text, encoding="utf-8")

    master = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for pid in ("back_hair", "cape_back", "body", "face"):
        master = Image.alpha_composite(master, png_layers[pid].convert("RGBA"))
    master = _draw_master_eyes_and_mouth(master)
    for pid in ("hair_bangs", "gold_chain_R", "silk_ribbon_L"):
        master = Image.alpha_composite(master, png_layers[pid].convert("RGBA"))
    master.save(master_path, optimize=True)

    parts_spec = [
        {"id": "back_hair", "file": "layers/back_hair.png", "kind": "png", "zIndex": 0, "group": "head", "pivot": [160, 118], "blendMode": "sheet", "meshCols": 10, "meshRows": 10},
        {"id": "cape_back", "file": "layers/cape_back.png", "kind": "png", "zIndex": 1, "group": "body", "pivot": [160, 236], "blendMode": "sheet", "meshCols": 12, "meshRows": 10},
        {"id": "body", "file": "layers/body.png", "kind": "png", "zIndex": 2, "group": "body", "pivot": [160, 320]},
        {"id": "face", "file": "layers/face.png", "kind": "png", "zIndex": 3, "group": "head", "pivot": [160, 165]},
        {"id": "sclera_R", "file": "layers/sclera_R.svg", "kind": "svg", "zIndex": 4, "group": "head", "clipBy": "aperture_R"},
        {"id": "sclera_L", "file": "layers/sclera_L.svg", "kind": "svg", "zIndex": 5, "group": "head", "clipBy": "aperture_L"},
        {"id": "iris_R", "file": "layers/iris_R.svg", "kind": "svg", "zIndex": 6, "group": "head", "clipBy": "aperture_R"},
        {"id": "iris_L", "file": "layers/iris_L.svg", "kind": "svg", "zIndex": 7, "group": "head", "clipBy": "aperture_L"},
        {"id": "highlight_R", "file": "layers/highlight_R.svg", "kind": "svg", "zIndex": 8, "group": "head", "clipBy": "aperture_R"},
        {"id": "highlight_L", "file": "layers/highlight_L.svg", "kind": "svg", "zIndex": 9, "group": "head", "clipBy": "aperture_L"},
        {"id": "lashes_lower_R", "file": "layers/lashes_lower_R.svg", "kind": "svg", "zIndex": 10, "group": "head"},
        {"id": "lashes_lower_L", "file": "layers/lashes_lower_L.svg", "kind": "svg", "zIndex": 11, "group": "head"},
        {"id": "lashes_upper_R", "file": "layers/lashes_upper_R.svg", "kind": "svg", "zIndex": 12, "group": "head"},
        {"id": "lashes_upper_L", "file": "layers/lashes_upper_L.svg", "kind": "svg", "zIndex": 13, "group": "head"},
        {"id": "brow_R", "file": "layers/brow_R.svg", "kind": "svg", "zIndex": 14, "group": "head"},
        {"id": "brow_L", "file": "layers/brow_L.svg", "kind": "svg", "zIndex": 15, "group": "head"},
        {"id": "mouth_closed", "file": "layers/mouth_closed.svg", "kind": "svg", "zIndex": 16, "group": "head"},
        {"id": "mouth_open", "file": "layers/mouth_open.svg", "kind": "svg", "zIndex": 17, "group": "head"},
        # PNG bangs AFTER SVG brows/eyes -> true interleaved Z-order!
        {"id": "hair_bangs", "file": "layers/hair_bangs.png", "kind": "png", "zIndex": 18, "group": "head", "pivot": [160, 114], "blendMode": "isolated"},
        {"id": "gold_chain_R", "file": "layers/gold_chain_R.png", "kind": "png", "zIndex": 19, "group": "head", "pivot": [94, 180]},
        {"id": "silk_ribbon_L", "file": "layers/silk_ribbon_L.png", "kind": "png", "zIndex": 20, "group": "head", "pivot": [227, 150]},
    ]

    rig = {
        "version": 2,
        "canvas": [W, H],
        "groups": {
            "body": {"pivot": [160, 395], "breathY": -2.0, "breathScaleY": 0.008},
            "head": {"parent": "body", "pivot": [160, 224], "swayDeg": 1.6, "nodY": 1.0},
        },
        "parts": parts_spec,
        "eyes": eyes_rig,
        "mouth": {"closedId": "mouth_closed", "openId": "mouth_open"},
        "chains": [
            {
                "id": "back_hair_R",
                "partId": "back_hair",
                "group": "head",
                "material": "long_hair",
                "sheetGroup": "back_hair",
                "pinRoot": True,
                "radius": 52,
                "points": [[108, 124], [98, 184], [92, 248], [88, 312], [86, 360]],
            },
            {
                "id": "back_hair_L",
                "partId": "back_hair",
                "group": "head",
                "material": "long_hair",
                "sheetGroup": "back_hair",
                "pinRoot": True,
                "radius": 52,
                "points": [[212, 124], [222, 184], [228, 248], [232, 312], [234, 360]],
            },
            {
                "id": "cape_R",
                "partId": "cape_back",
                "group": "body",
                "material": "cape",
                "sheetGroup": "cape",
                "pinRoot": True,
                "radius": 50,
                "points": [[98, 240], [88, 282], [78, 326], [70, 370], [64, 402]],
            },
            {
                "id": "cape_C",
                "partId": "cape_back",
                "group": "body",
                "material": "cape",
                "sheetGroup": "cape",
                "pinRoot": True,
                "radius": 50,
                "points": [[160, 238], [160, 282], [160, 326], [160, 370], [160, 406]],
            },
            {
                "id": "cape_L",
                "partId": "cape_back",
                "group": "body",
                "material": "cape",
                "sheetGroup": "cape",
                "pinRoot": True,
                "radius": 50,
                "points": [[222, 240], [232, 282], [242, 326], [250, 370], [256, 402]],
            },
            {
                "id": "bangs_side_R",
                "partId": "hair_bangs",
                "group": "head",
                "material": "long_hair",
                "pinRoot": True,
                "radius": 24,
                "points": [[100, 118], [99, 152], [98, 188], [97, 222]],
            },
            {
                "id": "bangs_side_L",
                "partId": "hair_bangs",
                "group": "head",
                "material": "long_hair",
                "pinRoot": True,
                "radius": 24,
                "points": [[220, 118], [221, 152], [222, 188], [223, 222]],
            },
            {
                "id": "gold_chain_R",
                "partId": "gold_chain_R",
                "group": "head",
                "material": "metal_chain",
                "pinRoot": True,
                "radius": 24,
                "points": [[94, 180], [94, 210], [94, 240], [94, 270], [94, 294]],
            },
            {
                "id": "silk_ribbon_L",
                "partId": "silk_ribbon_L",
                "group": "head",
                "material": "silk_ribbon",
                "pinRoot": True,
                "radius": 32,
                "points": [[227, 150], [232, 188], [238, 226], [242, 264], [244, 298]],
            },
        ],
        "idle": {
            "loopSeconds": 6.0,
            "blinkIntervalSec": 3.8,
            "gazeWander": True,
            "ambientWind": {"speed": 65, "angleDeg": 12, "gustAmp": 0.45, "gustFreqHz": 0.33},
        },
    }
    rig_text = json.dumps(rig, ensure_ascii=False, indent=2) + "\n"
    rig_text = re.sub(r"\[\s*(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)\s*\]", r"[\1, \2]", rig_text)
    (char_dir / "rig.json").write_text(rig_text, encoding="utf-8")

    spec = {
        "canvas": [W, H],
        "desc": "内置混合分层样例：PNG 后发/3 链整片披风/身体/脸/压眉刘海/黄金耳坠链/真丝飘带 + SVG 七件套双眼与嘴部",
        "eyes": {
            "R": {
                "desc": "蓝宝石渐变虹膜带高光",
                "iris_box": [int(EYE_R["cx"] - EYE_R["iris_rx"]), int(EYE_R["cy"] - EYE_R["iris_ry"]),
                             int(EYE_R["cx"] + EYE_R["iris_rx"]), int(EYE_R["cy"] + EYE_R["iris_ry"])],
                "opening": [EYE_R["cy"] - 11, EYE_R["cy"] + 11],
            },
            "L": {
                "desc": "蓝宝石渐变虹膜带高光",
                "iris_box": [int(EYE_L["cx"] - EYE_L["iris_rx"]), int(EYE_L["cy"] - EYE_L["iris_ry"]),
                             int(EYE_L["cx"] + EYE_L["iris_rx"]), int(EYE_L["cy"] + EYE_L["iris_ry"])],
                "opening": [EYE_L["cy"] - 11, EYE_L["cy"] + 11],
            },
        },
    }
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    (char_dir / "notes.md").write_text(
        "# Hybrid Showcase Live2D Notes\n\n"
        "- Canvas: 320x420\n"
        "- Layers: 7 transparent PNG parts + 14 pure-vector SVG facial parts (interleaved zIndex 0..20)\n"
        "- Physics chains: 2-chain sheet `back_hair` (long_hair), 3-chain sheet `cape_back` (cape), "
        "side bangs locks (`bangs_side_R/L`, long_hair), `gold_chain_R` (metal_chain), `silk_ribbon_L` (silk_ribbon)\n",
        encoding="utf-8",
    )
    return {"rig": rig, "spec": spec}
