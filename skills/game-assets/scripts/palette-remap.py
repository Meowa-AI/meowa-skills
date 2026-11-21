#!/usr/bin/env python3
"""Recolor a pixel-art PNG onto a game palette locally; Python standard library only.

Reproduces the Meowa web palette tool (smooth_error with CIEDE2000 hue priority, or ramp
dithering): near-identical source colors are not split into unrelated palette colors, and
faint shading is kept. Nothing is uploaded and no credits are used.
"""

import argparse
import json
import math
from pathlib import Path

from _png import read_png, write_png

PALETTES_PATH = Path(__file__).resolve().parent.parent / "assets" / "game_palettes.json"
ALPHA_THRESHOLD = 128
PREFILTER_SIGMA = 0.045
DETAIL_BASE_SIGMA = 0.15
DETAIL_BASE_PASSES = 3
EDGE_SIGMA = 0.08
CLUSTER_COUNT = 48
CLUSTER_LAMBDA = 1.0
PIXEL_LAMBDA = 0.5
MAX_SWEEPS = 30
MAX_PIXELS = 512 * 512

DEFAULTS = {
    "mode": "smooth_error", "smoothness": 1.0, "denoise": 0.5, "detail": 0.5,
    "color_metric": "ciede2000", "chroma_keep": 2.0, "dither_strength": 0.28,
    "dither_matrix": "bayer4", "preserve_outline": True,
}
PRESETS = {
    "balanced": {},
    "keep_detail": {"detail": 1.0, "smoothness": 0.7},
    "clean": {"denoise": 1.0, "smoothness": 2.0, "detail": 0.0},
    "dither": {"mode": "ramp_dither"},
}

# ---------------------------------------------------------------- color spaces


_cbrt = getattr(math, "cbrt", None) or (lambda value: math.copysign(abs(value) ** (1 / 3), value))


def _linear(value):
    c = min(1.0, max(0.0, value / 255.0))
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


LINEAR = [_linear(i) for i in range(256)]


def srgb_to_oklab(r, g, b):
    lr, lg, lb = LINEAR[r], LINEAR[g], LINEAR[b]
    l = _cbrt(max(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb, 0.0))
    m = _cbrt(max(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb, 0.0))
    s = _cbrt(max(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb, 0.0))
    return (
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
    )




def _lab_f(t):
    return _cbrt(t) if t > (6 / 29) ** 3 else t / (3 * (6 / 29) ** 2) + 4 / 29


def oklab_to_cielab(L, a, b):
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    x = 1.2270138511 * l - 0.5577999807 * m + 0.2812561490 * s
    y = -0.0405801784 * l + 1.1122568696 * m - 0.0716766787 * s
    z = -0.0763812845 * l - 0.4214819784 * m + 1.5861632204 * s
    fx, fy, fz = _lab_f(max(x / 0.95047, 0.0)), _lab_f(max(y / 1.0, 0.0)), _lab_f(max(z / 1.08883, 0.0))
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def ciede2000(L1, a1, b1, L2, a2, b2):
    """CIEDE2000 (Sharma, Wu & Dalal 2005)."""
    c_bar = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2
    g = 0.5 * (1 - math.sqrt(c_bar ** 7 / (c_bar ** 7 + 25.0 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360
    h2p = math.degrees(math.atan2(b2, a2p)) % 360
    dlp, dcp = L2 - L1, c2p - c1p
    zero = c1p * c2p == 0
    dh = h2p - h1p
    if dh > 180:
        dh -= 360
    elif dh < -180:
        dh += 360
    if zero:
        dh = 0.0
    dhp = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dh) / 2)
    lbp, cbp = (L1 + L2) / 2, (c1p + c2p) / 2
    hsum = h1p + h2p
    if zero:
        hbp = hsum
    elif abs(h1p - h2p) > 180:
        hbp = (hsum + 360) / 2 if hsum < 360 else (hsum - 360) / 2
    else:
        hbp = hsum / 2
    t = (1 - 0.17 * math.cos(math.radians(hbp - 30)) + 0.24 * math.cos(math.radians(2 * hbp))
         + 0.32 * math.cos(math.radians(3 * hbp + 6)) - 0.20 * math.cos(math.radians(4 * hbp - 63)))
    sl = 1 + 0.015 * (lbp - 50) ** 2 / math.sqrt(20 + (lbp - 50) ** 2)
    sc = 1 + 0.045 * cbp
    sh = 1 + 0.015 * cbp * t
    rt = -2 * math.sqrt(cbp ** 7 / (cbp ** 7 + 25.0 ** 7)) * math.sin(math.radians(60 * math.exp(-(((hbp - 275) / 25) ** 2))))
    tl, tc, th = dlp / sl, dcp / sc, dhp / sh
    return math.sqrt(tl * tl + tc * tc + th * th + rt * tc * th)


# ---------------------------------------------------------------- palette adaptation


def _percentile(values, q):
    ordered = sorted(values)
    position = q / 100 * (len(ordered) - 1)
    lo, hi = math.floor(position), math.ceil(position)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (position - lo)


def analyze_palette(pal):
    n = len(pal)
    Ls = [p[0] for p in pal]
    lo, hi = min(Ls), max(Ls)
    max_c = max(math.hypot(p[1], p[2]) for p in pal)
    ma = sum(p[1] for p in pal) / n
    mb = sum(p[2] for p in pal) / n
    saa = sum((p[1] - ma) ** 2 for p in pal) / max(1, n)
    sab = sum((p[1] - ma) * (p[2] - mb) for p in pal) / max(1, n)
    sbb = sum((p[2] - mb) ** 2 for p in pal) / max(1, n)
    mid, radius = (saa + sbb) / 2, math.sqrt(((saa - sbb) / 2) ** 2 + sab * sab)
    minor, major = math.sqrt(max(mid - radius, 0.0)), math.sqrt(max(mid + radius, 0.0))
    mono = n <= 5 or max_c < 0.06 or (minor < 0.015 and major < 0.06)
    return {"n": n, "lo": lo, "hi": hi, "span": hi - lo, "max_c": max_c, "mono": mono}


def smart_adapt(src, pal, prof):
    out = [list(p) for p in src]
    if not src or prof["n"] < 2:
        return out
    L = [p[0] for p in src]
    C = [math.hypot(p[1], p[2]) for p in src]
    src_lo, src_hi = _percentile(L, 2), _percentile(L, 98)
    lo, hi, span, n, mono = prof["lo"], prof["hi"], prof["span"], prof["n"], prof["mono"]

    def clip(value, a, b):
        return min(b, max(a, value))

    if src_hi - src_lo > 1e-4 and span > 1e-4:
        if mono or n <= 10 or span < 0.62:
            strength = 0.72 if (mono or span < 0.55) else 0.55
            eff_lo = min(src_lo, lo + 0.05) if (src_lo < 0.16 and not mono) else src_lo
            eff_hi = max(src_hi, hi - 0.04) if (src_hi > 0.85 and hi > 0.92 and not mono) else src_hi
            if eff_hi - eff_lo > 1e-4:
                for i, v in enumerate(L):
                    out[i][0] = (1 - strength) * v + strength * clip(lo + (v - eff_lo) * (hi - lo) / (eff_hi - eff_lo), lo, hi)
        elif n <= 16:
            if max(0.0, lo - src_lo) > 0.06 or max(0.0, src_hi - hi) > 0.06:
                for i, v in enumerate(L):
                    out[i][0] = 0.55 * v + 0.45 * clip(lo + (v - src_lo) * (hi - lo) / (src_hi - src_lo), lo, hi)
        else:
            if max(0.0, lo - src_lo) > 0.07:
                pivot = min(0.58, max(lo + 0.25, 0.50))
                if pivot > src_lo + 0.05 and pivot > lo + 0.05:
                    for i, v in enumerate(L):
                        t = clip((pivot - v) / (pivot - src_lo), 0.0, 1.0)
                        out[i][0] = clip(v + (lo - src_lo) * t ** 1.35 * 0.65, lo, 1.0)
            if max(0.0, src_hi - hi) > 0.06:
                pivot = max(0.65, hi - 0.20)
                if src_hi > pivot + 0.05:
                    for i, v in enumerate(L):
                        t = clip((v - pivot) / (src_hi - pivot), 0.0, 1.0)
                        out[i][0] = clip(out[i][0] - (src_hi - hi) * t ** 1.35 * 0.65, 0.0, hi)
    p95, max_c = _percentile(C, 95), prof["max_c"]
    if mono:
        if p95 > 1e-4 and max_c < p95:
            scale = 0.25 + 0.75 * (max_c / p95)
            for p in out:
                p[1] *= scale
                p[2] *= scale
    elif p95 > max_c * 1.05 and max_c > 1e-4:
        knee = max_c * 0.70
        headroom = max(max_c - knee, 1e-4)
        for i, c in enumerate(C):
            if c <= knee:
                continue
            compressed = knee + headroom * math.tanh(max(c - knee, 0.0) / headroom)
            ratio = 0.30 + 0.70 * (compressed / (c if c > 1e-6 else 1.0))
            out[i][1] *= ratio
            out[i][2] *= ratio
    return out


# ---------------------------------------------------------------- neighbor graph and smoothing


def build_graph(index, width, height, count):
    neighbors = [[] for _ in range(count)]
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        for y in range(height - dy):
            for x in range(max(0, -dx), width - max(0, dx)):
                a, b = index[y * width + x], index[(y + dy) * width + x + dx]
                if a >= 0 and b >= 0:
                    neighbors[a].append(b)
                    neighbors[b].append(a)
    for row in neighbors:
        row.sort()
    return neighbors


def edge_weights(graph, lab, sigma):
    sigma_sq = sigma * sigma
    weights = []
    for i, row in enumerate(graph):
        L, a, b = lab[i]
        out = []
        for j in row:
            q = lab[j]
            d0, d1, d2 = L - q[0], a - q[1], b - q[2]
            out.append(math.exp(-(d0 * d0 + d1 * d1 + d2 * d2) / sigma_sq))
        weights.append(out)
    return weights


def edge_aware_mean(graph, lab, sigma, passes):
    for _ in range(passes):
        weights = edge_weights(graph, lab, sigma)
        nxt = []
        for i, row in enumerate(graph):
            s0 = s1 = s2 = ws = 0.0
            for j, w in zip(row, weights[i]):
                q = lab[j]
                s0 += w * q[0]
                s1 += w * q[1]
                s2 += w * q[2]
                ws += w
            p = lab[i]
            nxt.append([(s0 + p[0]) / (ws + 1), (s1 + p[1]) / (ws + 1), (s2 + p[2]) / (ws + 1)])
        lab = nxt
    return lab


def make_cost(pal, metric, chroma_keep):
    """Squared color difference plus a chroma-loss penalty (CIEDE2000 alone makes graying cheap)."""
    pal_lab = [oklab_to_cielab(*p) for p in pal] if metric == "ciede2000" else None

    def cost(color):
        L, a, b = color
        chroma = math.hypot(a, b)
        own = oklab_to_cielab(L, a, b) if pal_lab else None
        out = []
        for index, (pL, pa, pb) in enumerate(pal):
            if pal_lab:
                base = (ciede2000(*own, *pal_lab[index]) / 100) ** 2
            else:
                base = (L - pL) ** 2 + (a - pa) ** 2 + (b - pb) ** 2
            along = (a * pa + b * pb) / max(chroma, 1e-9)
            loss = chroma - min(max(along, 0.0), chroma)
            out.append(base + chroma_keep * loss * loss)
        return out
    return cost


def _argmin(values):
    best = 0
    for c in range(1, len(values)):
        if values[c] < values[best]:
            best = c
    return best


def cluster_colors(lab, count):
    n = len(lab)
    centers = [lab[0]]
    c0 = lab[0]
    dist = [(p[0] - c0[0]) ** 2 + (p[1] - c0[1]) ** 2 + (p[2] - c0[2]) ** 2 for p in lab]
    while len(centers) < count:
        far = _argmax_first(dist)
        if dist[far] <= 1e-10:
            break
        f = lab[far]
        centers.append(f)
        dist = [min(d, (p[0] - f[0]) ** 2 + (p[1] - f[1]) ** 2 + (p[2] - f[2]) ** 2) for d, p in zip(dist, lab)]
    center = [list(c) for c in centers]
    k = len(center)
    member = [0] * n
    for _ in range(12):
        norm = [c[0] ** 2 + c[1] ** 2 + c[2] ** 2 for c in center]
        for i, p in enumerate(lab):
            best, best_value = 0, math.inf
            for c in range(k):
                q = center[c]
                value = norm[c] - 2 * (p[0] * q[0] + p[1] * q[1] + p[2] * q[2])
                if value < best_value:
                    best_value, best = value, c
            member[i] = best
        size = [0] * k
        sums = [[0.0, 0.0, 0.0] for _ in range(k)]
        for i, p in enumerate(lab):
            c = member[i]
            size[c] += 1
            s = sums[c]
            s[0] += p[0]
            s[1] += p[1]
            s[2] += p[2]
        for c in range(k):
            if size[c] > 0:
                center[c] = [sums[c][d] / size[c] for d in range(3)]
    return center, member


def _argmax_first(values):
    best = 0
    for i in range(1, len(values)):
        if values[i] > values[best]:
            best = i
    return best


def minimize(source, cost_of, graph, weights, pal, labels, lam, groups):
    """Coordinate descent on the smooth-error energy; nodes are re-evaluated only after a neighbor changed."""
    k = len(pal)
    degree = [sum(w) for w in weights]
    pal_sq = [p[0] ** 2 + p[1] ** 2 + p[2] ** 2 for p in pal]
    dirty = [True] * len(labels)
    for _ in range(MAX_SWEEPS):
        changed = 0
        for group in groups:
            for i in group:
                if not dirty[i]:
                    continue
                dirty[i] = False
                t0 = t1 = t2 = 0.0
                for j, w in zip(graph[i], weights[i]):
                    pl, s = pal[labels[j]], source[j]
                    t0 += w * (pl[0] - s[0])
                    t1 += w * (pl[1] - s[1])
                    t2 += w * (pl[2] - s[2])
                norm = max(degree[i], 1e-12)
                s = source[i]
                p0, p1, p2 = s[0] + t0 / norm, s[1] + t1 / norm, s[2] + t2 / norm
                cost = cost_of(i)
                scale = lam * degree[i]
                best, best_value = 0, math.inf
                for c in range(k):
                    q = pal[c]
                    value = cost[c] + scale * (pal_sq[c] - 2 * (p0 * q[0] + p1 * q[1] + p2 * q[2]))
                    if value < best_value:
                        best_value, best = value, c
                if best != labels[i]:
                    labels[i] = best
                    changed += 1
                    for j in graph[i]:
                        dirty[j] = True
        if changed == 0:
            break
    return labels


def assign_smooth_error(lab, pal, prof, graph, ys, xs, opts):
    denoise = min(1.0, max(0.0, opts["denoise"]))
    if denoise > 0:
        lab = edge_aware_mean(graph, lab, PREFILTER_SIGMA * denoise + 0.0025, 2 if denoise > 0.75 else 1)
    detail = max(0.0, opts["detail"])
    if detail > 0:
        base = edge_aware_mean(graph, lab, DETAIL_BASE_SIGMA, DETAIL_BASE_PASSES)
        lab = [[p[0] + detail * (p[0] - q[0]), p[1], p[2]] for p, q in zip(lab, base)]
    lab = smart_adapt(lab, pal, prof)
    weights = edge_weights(graph, lab, EDGE_SIGMA)
    cost = make_cost(pal, opts["color_metric"], max(0.0, opts["chroma_keep"]))
    smoothness = max(0.0, opts["smoothness"])

    center, member = cluster_colors(lab, CLUSTER_COUNT)
    k = len(center)
    size = [0.0] * k
    for c in member:
        size[c] += 1
    dense = [[0.0] * k for _ in range(k)]
    for i, row in enumerate(graph):
        a = member[i]
        for j, w in zip(row, weights[i]):
            b = member[j]
            if a != b:
                dense[a][b] += w
    c_graph = [[b for b in range(k) if dense[a][b] != 0] for a in range(k)]
    c_weights = [[dense[a][b] for b in c_graph[a]] for a in range(k)]
    cluster_cost = [cost(c) for c in center]
    order = sorted(range(k), key=lambda c: (-size[c], c))
    table = minimize(
        center, lambda node: [size[node] * v for v in cluster_cost[node]], c_graph, c_weights, pal,
        [_argmin(row) for row in cluster_cost], CLUSTER_LAMBDA * smoothness, [[c] for c in order],
    )
    labels = [table[c] for c in member]
    buckets = [[], [], [], []]
    for i in range(len(lab)):
        buckets[(ys[i] % 2) * 2 + xs[i] % 2].append(i)
    return minimize(
        lab, lambda node: cost(lab[node]), graph, weights, pal, labels,
        PIXEL_LAMBDA * smoothness, [b for b in buckets if b],
    )


# ---------------------------------------------------------------- ramp dither

BAYER = {"bayer2": (2, [0, 2, 3, 1], 4), "bayer4": (4, [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5], 16)}


def _weighted_sq(p, q, wl):
    return (wl * (p[0] - q[0])) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2


def outline_anchor(labels, src, pal, boundary):
    k = len(pal)
    if k <= 2 or not labels:
        return labels
    dark_cut = min(0.28, _percentile([p[0] for p in src], 20.0) + 0.08)
    ordered = sorted(range(k), key=lambda c: (pal[c][0], c))
    anchor_count = max(1, min(3, int(round(k * 0.15))))
    dark_limit = pal[ordered[0]][0] + 0.16
    candidates = [c for c in ordered[:anchor_count] if pal[c][0] <= dark_limit] or [ordered[0]]
    for i, p in enumerate(src):
        if boundary[i] and p[0] <= dark_cut:
            labels[i] = min(candidates, key=lambda c: _weighted_sq(p, pal[c], 2.0))
    return labels


def assign_ramp_dither(src, pal, prof, boundary, ys, xs, opts):
    if opts["dither_strength"] <= 0:
        return [min(range(len(pal)), key=lambda c: _weighted_sq(p, pal[c], 1.45)) for p in src]
    work = smart_adapt(src, pal, prof)
    wl = 2.0 if prof["mono"] else (1.45 if prof["n"] <= 16 else 1.15)
    strength = min(1.0, max(0.0, opts["dither_strength"]))
    side, matrix, scale = BAYER[opts["dither_matrix"]]
    labels = []
    for i, p in enumerate(work):
        first, second, first_d, second_d = 0, -1, math.inf, math.inf
        for c, q in enumerate(pal):
            d = _weighted_sq(p, q, wl)
            if d < first_d:
                second, second_d, first, first_d = first, first_d, c, d
            elif d < second_d:
                second, second_d = c, d
        label = first
        if second >= 0:
            a, b = pal[first], pal[second]
            s0, s1, s2 = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            seg_sq = max(s0 * s0 + s1 * s1 + s2 * s2, 1e-12)
            proj = ((p[0] - a[0]) * s0 + (p[1] - a[1]) * s1 + (p[2] - a[2]) * s2) / seg_sq
            effective = min(0.5, max(0.0, proj)) * (0.35 + 0.65 * strength)
            pale_mist = src[i][0] > 0.88 and math.hypot(src[i][1], src[i][2]) < 0.06
            can = (not boundary[i] and not pale_mist and math.hypot(s1, s2) <= 0.065
                   and math.sqrt(s0 * s0 + s1 * s1 + s2 * s2) <= 0.22 and effective > 0.08)
            if can and effective > matrix[(ys[i] % side) * side + xs[i] % side] / scale * 0.60:
                label = second
        labels.append(label)
    return outline_anchor(labels, src, pal, boundary) if opts["preserve_outline"] else labels


# ---------------------------------------------------------------- entry points


def remap(width, height, rgba, palette_hex, **options):
    """Return ``(rgba_bytes, used_color_count)`` for an RGBA buffer recolored onto ``palette_hex``."""
    opts = {**DEFAULTS, **options}
    pal_rgb = []
    for color in palette_hex:
        value = color.strip().lstrip("#").lower()
        if len(value) == 3:
            value = "".join(ch * 2 for ch in value)
        rgb = tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
        if rgb not in pal_rgb:
            pal_rgb.append(rgb)
    if not pal_rgb:
        raise ValueError("palette must contain at least one color")
    pal = [srgb_to_oklab(*c) for c in pal_rgb]

    index = [-1] * (width * height)
    lab, ys, xs = [], [], []
    for p in range(width * height):
        if rgba[p * 4 + 3] >= ALPHA_THRESHOLD:
            index[p] = len(lab)
            lab.append(srgb_to_oklab(rgba[p * 4], rgba[p * 4 + 1], rgba[p * 4 + 2]))
            ys.append(p // width)
            xs.append(p % width)
    out = bytearray(width * height * 4)
    if not lab:
        return bytes(out), 0

    def visible(x, y):
        return 0 <= x < width and 0 <= y < height and index[y * width + x] >= 0

    boundary = [not (visible(x - 1, y) and visible(x + 1, y) and visible(x, y - 1) and visible(x, y + 1)) for y, x in zip(ys, xs)]
    prof = analyze_palette(pal)
    if len(pal) < 2:
        labels = [0] * len(lab)
    elif opts["mode"] == "ramp_dither":
        labels = assign_ramp_dither(lab, pal, prof, boundary, ys, xs, opts)
    else:
        lab = [list(p) for p in lab]
        labels = assign_smooth_error(lab, pal, prof, build_graph(index, width, height, len(lab)), ys, xs, opts)
    for i, c in enumerate(labels):
        p = (ys[i] * width + xs[i]) * 4
        out[p:p + 4] = bytes((*pal_rgb[c], 255))
    return bytes(out), len(set(labels))


def load_palettes():
    return json.loads(PALETTES_PATH.read_text(encoding="utf-8"))["palettes"]


def _bounded(minimum, maximum):
    def parse(text):
        value = float(text)
        if not minimum <= value <= maximum:
            raise argparse.ArgumentTypeError(f"must be between {minimum} and {maximum}")
        return value
    return parse


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_image", type=Path, nargs="?", help="Static PNG; pixels with alpha < 128 stay transparent")
    parser.add_argument("--output", type=Path, help="Output PNG path (must not exist)")
    parser.add_argument("--palette", help="Built-in palette id, e.g. pico-8 (see --list-palettes)")
    parser.add_argument("--colors", help="Custom palette as comma-separated hex colors instead of --palette")
    parser.add_argument("--preset", choices=tuple(PRESETS), default="balanced")
    parser.add_argument("--smoothness", type=_bounded(0, 4), help="Override: error-coupling strength (preset default 1)")
    parser.add_argument("--denoise", type=_bounded(0, 1), help="Override: source denoise strength (default 0.5)")
    parser.add_argument("--detail", type=_bounded(0, 1.5), help="Override: faint shading boost (default 0.5)")
    parser.add_argument("--color-metric", choices=("ciede2000", "oklab"), help="Override: hue-priority (default) or lightness-priority")
    parser.add_argument("--dither-strength", type=_bounded(0, 1), help="Override for the dither preset (default 0.28)")
    parser.add_argument("--list-palettes", action="store_true", help="Print built-in palette ids and exit")
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    palettes = load_palettes()
    if args.list_palettes:
        for item in palettes:
            print(f"{item['id']}\t{len(item['colors'])}\t{item['name']}")
        return
    if not args.input_image or not args.output or bool(args.palette) == bool(args.colors):
        parser.error("input_image, --output and exactly one of --palette/--colors are required")
    if args.output.exists():
        parser.error(f"{args.output} already exists")
    try:
        if args.palette:
            match = next((p for p in palettes if p["id"] == args.palette), None)
            if match is None:
                raise ValueError(f"unknown palette {args.palette!r}; run --list-palettes")
            colors, palette_name = match["colors"], match["id"]
        else:
            colors, palette_name = [c for c in args.colors.split(",") if c.strip()], "custom"
        width, height, rgba = read_png(args.input_image)
        if width * height > MAX_PIXELS:
            raise ValueError(f"image has {width * height} pixels; the limit is {MAX_PIXELS} (512x512)")
        options = dict(PRESETS[args.preset])
        for key in ("smoothness", "denoise", "detail", "color_metric", "dither_strength"):
            if getattr(args, key) is not None:
                options[key] = getattr(args, key)
        data, used = remap(width, height, rgba, colors, **options)
        write_png(args.output, width, height, data)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(json.dumps({"output": str(args.output), "palette": palette_name, "preset": args.preset,
                      "options": options, "width": width, "height": height, "used_colors": used}, indent=2))


if __name__ == "__main__":
    main()
