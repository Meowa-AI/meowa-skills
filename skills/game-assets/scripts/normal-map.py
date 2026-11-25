#!/usr/bin/env python3
"""Make OpenGL normal maps for sprites locally (free, offline); needs numpy, scipy and Pillow.

Same result as the Meowa normal-map normal (non-AI) mode. Normals are OpenGL tangent space
(x right, y up, z toward the viewer). Output is an RGBA PNG of the same size: source alpha is
kept and transparent pixels are the flat normal (128, 128, 255).
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys

try:
    import numpy as np
    from PIL import Image
    from scipy import ndimage as ndi
    from scipy.sparse import coo_matrix, csr_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.sparse.linalg import spsolve
except ImportError as exc:  # pragma: no cover - environment dependent
    sys.exit(f"normal-map.py needs numpy, scipy and Pillow ({exc}); install them, e.g. pip install numpy scipy pillow")

MAX_SIDE = 512

# Algorithm below is copied verbatim from the backend normal-map module; keep it in sync.
ALPHA_THRESHOLD = 0.03
FLAT = np.array([0.0, 0.0, 1.0], np.float32)


# ---------------------------------------------------------------- basics ---
def to_rgba_array(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("RGBA")).astype(np.float32) / 255.0


def normalize(n: np.ndarray) -> np.ndarray:
    return (n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6)).astype(np.float32)


def oklab(rgb: np.ndarray) -> np.ndarray:
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    l = np.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m = np.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s = np.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return np.stack([
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
    ], -1).astype(np.float32)


def encode_normals(n: np.ndarray, alpha: np.ndarray) -> Image.Image:
    """alpha: float 0..1. Transparent pixels get the flat normal."""
    rgb = np.clip((n * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    visible = alpha > ALPHA_THRESHOLD
    rgb[~visible] = (128, 128, 255)
    a = np.where(visible, np.clip(alpha * 255.0 + 0.5, 0, 255), 0).astype(np.uint8)
    return Image.fromarray(np.dstack([rgb, a]), "RGBA")


def slopes_to_normal(gx: np.ndarray, gy_down: np.ndarray, max_angle: float = 72.0) -> np.ndarray:
    """Height gradient (x right, y down) -> unit normal with a slope clamp."""
    x, y = -gx, gy_down
    mag = np.hypot(x, y)
    lim = np.tan(np.radians(max_angle))
    k = np.where(mag > lim, lim / np.maximum(mag, 1e-6), 1.0)
    return normalize(np.dstack([x * k, y * k, np.ones_like(x)]))


def _central_gradient(h: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    pad = np.pad(h, 1)
    return (pad[1:-1, 2:] - pad[1:-1, :-2]) * 0.5, (pad[2:, 1:-1] - pad[:-2, 1:-1]) * 0.5


def _masked_blur(f: np.ndarray, w: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0:
        return f
    return ndi.gaussian_filter(f * w, sigma) / np.maximum(ndi.gaussian_filter(w, sigma), 1e-6)


# ------------------------------------------------------------- inflation ---
def poisson_inflate(mask: np.ndarray) -> np.ndarray:
    """Solve lap(P) = -1 inside mask, P = 0 outside; return sqrt(2P).

    A strip of half-width a gets the circular profile sqrt(a^2 - x^2), so
    every limb is rounded across its full width.
    """
    h, w = mask.shape
    m = np.pad(mask, 1)
    n = int(m.sum())
    if n == 0:
        return np.zeros((h, w), np.float32)
    idx = -np.ones(m.shape, np.int64)
    idx[m] = np.arange(n)
    ys, xs = np.nonzero(m)
    rows, cols, vals = [np.arange(n)], [np.arange(n)], [np.full(n, 4.0)]
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        j = idx[ys + dy, xs + dx]
        ok = j >= 0
        rows.append(np.nonzero(ok)[0])
        cols.append(j[ok])
        vals.append(np.full(int(ok.sum()), -1.0))
    a = csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), (n, n))
    p = spsolve(a, np.ones(n))
    out = np.zeros(m.shape, np.float32)
    out[m] = np.sqrt(np.maximum(2.0 * p, 0.0))
    return out[1:-1, 1:-1]


def _inflate_components(mask: np.ndarray, min_size: int = 1) -> np.ndarray:
    labels, _ = ndi.label(mask)
    out = np.zeros(mask.shape, np.float32)
    for i, sl in enumerate(ndi.find_objects(labels), start=1):
        if sl is None:
            continue
        part = labels[sl] == i
        if part.sum() < min_size:
            continue
        sub = poisson_inflate(part)
        out[sl] += np.where(part, sub, 0)
    return out


# ------------------------------------------------------------ segmentation --
def segment(lab: np.ndarray, mask: np.ndarray, chroma_tol: float = 0.045,
            outline_drop: float = 0.10) -> tuple[np.ndarray, np.ndarray]:
    """Albedo regions + ink outline mask.

    Outline: clearly darker than the neighbourhood and in the darker third.
    Regions: 4-connected pixels whose Oklab chroma stays close; lightness may
    vary inside a region because that is the painted shading.
    """
    L = lab[..., 0]
    w = mask.astype(np.float32)
    local = ndi.uniform_filter(L * w, 5) / np.maximum(ndi.uniform_filter(w, 5), 1e-6)
    outline = mask & (L < local - outline_drop) & (L < np.percentile(L[mask], 35))
    body = mask & ~outline
    h, wd = mask.shape
    ab = lab[..., 1:]
    src, dst = [], []
    flat = np.arange(h * wd).reshape(h, wd)
    for dy, dx in ((0, 1), (1, 0)):
        a = body[: h - dy, : wd - dx] & body[dy:, dx:]
        d = np.linalg.norm(ab[: h - dy, : wd - dx] - ab[dy:, dx:], axis=-1)
        keep = a & (d < chroma_tol)
        src.append(flat[: h - dy, : wd - dx][keep])
        dst.append(flat[dy:, dx:][keep])
    s, t = np.concatenate(src), np.concatenate(dst)
    graph = coo_matrix((np.ones(len(s), np.int8), (s, t)), shape=(h * wd, h * wd))
    _, comp = connected_components(graph, directed=False)
    labels = np.zeros((h, wd), np.int32)
    _, inv = np.unique(comp.reshape(h, wd)[body], return_inverse=True)
    labels[body] = inv + 1
    return labels, outline


def region_shading(L: np.ndarray, labels: np.ndarray, min_size: int = 6) -> np.ndarray:
    """Per-region shading in [-1, 1]: lightness minus the region median,
    scaled by the region's own range. Removes albedo steps."""
    n = int(labels.max())
    if n == 0:
        return np.zeros_like(L)
    idx = np.arange(1, n + 1)
    size = ndi.sum(np.ones_like(L), labels, idx)
    med = np.asarray(ndi.median(L, labels, idx))
    lut_med = np.concatenate([[0.0], med])
    d = np.where(labels > 0, L - lut_med[labels], 0.0)
    rng = np.asarray(ndi.maximum(np.abs(d), labels, idx))
    lut_rng = np.concatenate([[1.0], np.maximum(rng, 0.08)])
    lut_ok = np.concatenate([[False], size >= min_size])
    return np.where(lut_ok[labels], d / lut_rng[labels], 0.0).astype(np.float32)


def fill_from_valid(field: np.ndarray, valid: np.ndarray, mask: np.ndarray, steps: int = 3) -> np.ndarray:
    """Diffuse values from valid pixels into the remaining mask pixels."""
    w = valid.astype(np.float32)
    f = field * w
    for _ in range(steps):
        fw = ndi.uniform_filter(w, 3)
        ff = ndi.uniform_filter(f, 3)
        new = mask & (w == 0) & (fw > 1e-6)
        f = np.where(new, ff / np.maximum(fw, 1e-6), f)
        w = np.where(new, 1.0, w)
    return f


@dataclass(frozen=True)
class _Shape:
    mask: np.ndarray
    lab: np.ndarray
    labels: np.ndarray
    outline: np.ndarray
    inflation: np.ndarray       # global silhouette inflation


def _analyse(rgba: np.ndarray) -> _Shape:
    mask = rgba[..., 3] > ALPHA_THRESHOLD
    lab = oklab(rgba[..., :3])
    labels, outline = segment(lab, mask)
    return _Shape(mask, lab, labels, outline, _inflate_components(mask))


# ------------------------------------------------------------ traditional --
def traditional_normals(rgba: np.ndarray, *, global_w: float = 0.6, part_w: float = 0.55,
                        flatten: float = 0.55, crease: float = 0.6, detail_height: float = 2.2,
                        detail_sigma: float = 0.7, max_angle: float = 72.0) -> np.ndarray:
    s = _analyse(rgba)
    mask = s.mask
    if not mask.any():
        return np.broadcast_to(FLAT, mask.shape + (3,)).copy()
    part = np.zeros(mask.shape, np.float32)
    for i, sl in enumerate(ndi.find_objects(s.labels), start=1):
        if sl is None:
            continue
        m = s.labels[sl] == i
        if m.sum() >= 12:
            part[sl] += np.where(m, poisson_inflate(m), 0)
    part = fill_from_valid(part, s.labels > 0, mask)
    h0 = flatten * (global_w * s.inflation + part_w * part) - crease * s.outline
    gx0, gy0 = _central_gradient(h0)

    shade = fill_from_valid(region_shading(s.lab[..., 0], s.labels), s.labels > 0, mask)
    w = mask.astype(np.float32)
    hd = np.where(mask, h0 + detail_height * _masked_blur(shade, w, detail_sigma), 0.0)
    pad = np.pad(hd, 1, mode="edge")
    gx = (pad[1:-1, 2:] - pad[1:-1, :-2]) * 0.5
    gy = (pad[2:, 1:-1] - pad[:-2, 1:-1]) * 0.5
    inner = ndi.binary_erosion(mask, border_value=0)
    gx = np.where(inner, gx, gx0)
    gy = np.where(inner, gy, gy0)
    n = slopes_to_normal(gx, gy, max_angle=max_angle)
    n[~mask] = FLAT
    return n


# ------------------------------------------------------------------- CLI ---
def make_normal_map(source: Image.Image) -> Image.Image:
    rgba = to_rgba_array(source)
    return encode_normals(traditional_normals(rgba), rgba[..., 3])


def _load(path: Path) -> Image.Image:
    image = Image.open(path)
    if getattr(image, "n_frames", 1) > 1:
        raise ValueError(f"{path.name}: animated image; export frames as separate PNGs first")
    if max(image.size) > MAX_SIDE:
        raise ValueError(f"{path.name}: {image.width}x{image.height} exceeds {MAX_SIDE}x{MAX_SIDE}")
    return image


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="PNG file, or a directory of frame PNGs")
    parser.add_argument("--output", type=Path, required=True,
                        help="New PNG path for a file input; new or empty directory for a directory input")
    args = parser.parse_args()

    if args.input.is_dir():
        sources = sorted(p for p in args.input.iterdir() if p.suffix.lower() == ".png")
        if not sources:
            parser.error(f"no PNG files in {args.input}")
        if args.output.exists() and (not args.output.is_dir() or any(args.output.iterdir())):
            parser.error(f"{args.output} must be a new or empty directory")
        targets = [args.output / p.name for p in sources]
    elif args.input.is_file():
        if args.output.exists():
            parser.error(f"{args.output} already exists")
        sources, targets = [args.input], [args.output]
    else:
        parser.error(f"{args.input} not found")

    try:
        images = [_load(p) for p in sources]
    except ValueError as exc:
        parser.error(str(exc))
    targets[0].parent.mkdir(parents=True, exist_ok=True)
    for image, target in zip(images, targets):
        make_normal_map(image).save(target)
    print(json.dumps({"outputs": [str(t) for t in targets], "convention": "OpenGL"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
