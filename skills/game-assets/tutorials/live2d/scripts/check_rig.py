#!/usr/bin/env python3
"""Live2D 混合分层（PNG + 矢量 SVG + 柔体物理）验收门禁。

  python3 scripts/check_rig.py --dir <交付目录> --master <母图.png> --spec <spec.json> [--qa <qa 目录>] [--package <out.zip>]

交付目录包含：rig.json、layers/*.{png,svg}、preview.html（由 build_preview.py 生成）、notes.md。
spec.json 见 references/layering-contract.md：canvas 与两只眼的 iris_box 必填。

输出到 qa 目录（默认 <交付目录>/../qa）：
  report.json            {"ok", "gates": [{"id", "ok", "message"}], "metrics"}
  board_compare.png      母图 | 静止渲染（open） | 4× 差异热图
  board_eye_R/L.png      母图 | 睁眼 | 闭眼 | 左看 | 右看（6 倍网格，坐标即画布像素）
  board_physics.png      静止 | 微风（140 px/s） | 强风（750 px/s）（当存在 chains 时输出）
  render/                浏览器逐帧截图原片（可删）
全部门禁通过退出码 0，否则 1。--package 仅在全部通过时打 ZIP（不含 qa）。
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eye_grid

SKILL = Path(__file__).resolve().parents[1]
RENDER = SKILL / "scripts" / "qa" / "render_frames.mjs"

SIDES = ("R", "L")
REQUIRED_FACIAL = ["face", "mouth_closed", "mouth_open"] + [
    f"{p}_{s}"
    for s in SIDES
    for p in ("sclera", "iris", "highlight", "lashes_upper", "lashes_lower", "brow")
]
DELIVERABLES = ("rig.json", "preview.html", "notes.md")

VALID_MATERIALS = (
    "metal_chain",
    "heavy_tassel",
    "cape",
    "long_hair",
    "soft_cloth",
    "silk_ribbon",
    "feather",
    "antenna",
)
HEAVY_MATERIALS = frozenset({"metal_chain", "heavy_tassel"})
ULTRA_LIGHT_MATERIALS = frozenset({"silk_ribbon", "feather", "soft_cloth"})
LIGHT_MATERIALS = frozenset({"silk_ribbon", "feather", "long_hair", "soft_cloth"})

POSITIVE_OVERRIDES = frozenset({
    "mass",
    "massTipRatio",
    "massTaperPower",
    "eiTipRatio",
    "eiTaperPower",
    "maxAngleDeg",
})
NONNEG_OVERRIDES = frozenset({
    "rootEI",
    "gravityScale",
    "normalDrag",
    "linearDrag",
    "tangentDragRatio",
    "addedMass",
    "airDamping",
    "bendDamping",
    "worldInertia",
    "windCatch",
})
ALL_OVERRIDES = POSITIVE_OVERRIDES | NONNEG_OVERRIDES

# 验收阈值
IOU_MIN = 0.94
COLOR_MAX = 28.0
EYE_TOL = 3
BLINK_MAX = 0.02
GAZE_MIN = 1.0
MOUTH_MIN_PX = 20
ALPHA = 128
MAX_SEG_ERR = 0.03
MAX_ROOT_DRIFT = 1.0

# 仅允许标准 XML 命名空间 URI，禁止任何其它 http(s)://
_ALLOWED_XMLNS_URIS = ("http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink")
_HTTP_URL_RE = re.compile(r"https?://[^\s'\"<>\\)]+", re.IGNORECASE)

# SVG 单层严格纯矢量 + 离线安全 + 禁脚本/事件注入
SVG_FORBIDDEN = [
    (re.compile(r"<\s*(?:svg:)?image\b", re.IGNORECASE), "<image>"),
    (re.compile(r"<\s*feImage\b", re.IGNORECASE), "<feImage>"),
    (re.compile(r"<\s*(?:svg:)?foreignObject\b", re.IGNORECASE), "<foreignObject>"),
    (re.compile(r"<\s*(?:iframe|object|embed)\b", re.IGNORECASE), "内嵌外部对象"),
    (re.compile(r"\bon[a-z]+\s*=", re.IGNORECASE), "SVG 事件属性 on*"),
    (re.compile(r"javascript:", re.IGNORECASE), "javascript: URI"),
    (re.compile(r"data:", re.IGNORECASE), "data: URI"),
    (re.compile(r"""(?:xlink:)?\b(?:href|src)\s*=\s*["'](?!#)""", re.IGNORECASE), "外部或跨文件 href/src"),
    (re.compile(r"""(?<![a-z0-9_$-])url\(\s*(?!["']?\s*#)""", re.IGNORECASE), "外部 url()"),
    (re.compile(r"@import|@font-face|<\s*link\b|<\s*script\b", re.IGNORECASE), "外部样式/字体/脚本"),
]

# preview.html 允许内联 data:image/png;base64,...，但严禁外部网络加载或跨文件引用
HTML_FORBIDDEN = [
    (re.compile(r"<\s*script\b[^>]*\bsrc\s*=", re.IGNORECASE), "外部 <script src>"),
    (re.compile(r"<\s*link\b", re.IGNORECASE), "外部 <link>"),
    (re.compile(r"@import|@font-face", re.IGNORECASE), "外部 @import/@font-face"),
    (
        re.compile(
            r"""(?:xlink:)?\b(?:href|src)\s*=\s*\\?["'](?!(?:#|data:image/png;base64,))""",
            re.IGNORECASE,
        ),
        "外部 href/src",
    ),
    (re.compile(r"""(?<![a-z0-9_$-])url\(\s*(?!\\?["']?\s*#)""", re.IGNORECASE), "外部 url()"),
    (re.compile(r"""(?:href|src)\s*=\s*\\?["']\s*//""", re.IGNORECASE), "协议相对 // URL"),
]


class Report:
    def __init__(self):
        self.gates: list[dict] = []
        self.metrics: dict = {}

    def gate(self, gid: str, ok: bool, message: str) -> bool:
        self.gates.append({"id": gid, "ok": bool(ok), "message": message})
        print(f"[{'ok' if ok else 'FAIL'}] {gid}: {message}")
        return ok

    @property
    def ok(self) -> bool:
        return bool(self.gates) and all(g["ok"] for g in self.gates)


# ---------- 离线与静态安全检查 ----------

_SVG_DISALLOWED_TAGS = frozenset({
    "image",
    "feimage",
    "foreignobject",
    "iframe",
    "object",
    "embed",
    "link",
    "script",
})
_SVG_URL_ATTRS = frozenset({
    "style",
    "fill",
    "stroke",
    "filter",
    "clip-path",
    "mask",
    "marker",
    "marker-start",
    "marker-mid",
    "marker-end",
    "cursor",
})
_CSS_HEX_ESCAPE_RE = re.compile(r"\\([0-9a-fA-F]{1,6})\s?")
_PARSED_EXTERNAL_URL_RE = re.compile(r"""(?<![a-z0-9_$-])url\(\s*(?!["']?\s*#)""", re.IGNORECASE)


def _decode_css_escapes(value: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        cp = int(m.group(1), 16)
        return chr(cp) if 0 < cp <= 0x10FFFF else ""

    return _CSS_HEX_ESCAPE_RE.sub(_repl, value)


def _find_external_http_urls(text: str) -> list[str]:
    hits = []
    for m in _HTTP_URL_RE.finditer(text):
        url = m.group(0).rstrip(";,.")
        if url not in _ALLOWED_XMLNS_URIS:
            hits.append(url)
    return hits


def forbidden_svg_refs(text: str) -> list[str]:
    decoded = html_lib.unescape(text)
    hits: list[str] = []
    for sample in (text, decoded):
        for pat, name in SVG_FORBIDDEN:
            if pat.search(sample) and name not in hits:
                hits.append(name)
        ext = _find_external_http_urls(sample)
        if ext:
            msg = f"外部 URL ({ext[0][:60]})"
            if msg not in hits:
                hits.append(msg)

    # 结合 XML 解析校验已解码标签与全部表现属性（防 XML 字符实体与 CSS 十六进制转义绕过）
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return hits
    for el in root.iter():
        tag = el.tag.split("}")[-1].lower()
        if tag in _SVG_DISALLOWED_TAGS and f"<{tag}>" not in hits:
            hits.append(f"<{tag}>")
        for attr_name, raw_val in el.attrib.items():
            aname = attr_name.split("}")[-1].lower()
            val = _decode_css_escapes(str(raw_val or "")).strip()
            if aname.startswith("on") and "SVG 事件属性 on*" not in hits:
                hits.append("SVG 事件属性 on*")
            if re.search(r"javascript:", val, re.IGNORECASE) and "javascript: URI" not in hits:
                hits.append("javascript: URI")
            if re.search(r"data:", val, re.IGNORECASE) and "data: URI" not in hits:
                hits.append("data: URI")
            if aname in ("href", "src") and val and not val.startswith("#"):
                if "外部或跨文件 href/src" not in hits:
                    hits.append("外部或跨文件 href/src")
            if aname in _SVG_URL_ATTRS and (
                _PARSED_EXTERNAL_URL_RE.search(val)
                or re.search(r"@import|@font-face|expression\(", val, re.IGNORECASE)
            ):
                if "外部 url()" not in hits:
                    hits.append("外部 url()")
    return hits


def forbidden_html_refs(text: str) -> list[str]:
    hits = [name for pat, name in HTML_FORBIDDEN if pat.search(text)]
    ext = _find_external_http_urls(text)
    if ext:
        hits.append(f"外部 URL ({ext[0][:60]})")
    return hits


def _is_finite_num(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _safe_rel_path(root: Path, rel: object) -> Path | None:
    if not isinstance(rel, str) or not rel.strip():
        return None
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts:
        return None
    root_resolved = root.resolve()
    cur = root_resolved
    for part in p.parts:
        cur = cur / part
        if cur.is_symlink():
            return None
    full = cur.resolve()
    try:
        full.relative_to(root_resolved)
    except ValueError:
        return None
    return full


def _viewbox_ok(root: ET.Element, w: int, h: int) -> bool:
    vb = [float(v) for v in re.split(r"[\s,]+", (root.get("viewBox") or "").strip()) if v]
    return vb == [0.0, 0.0, float(w), float(h)]


def check_static(d: Path, spec: dict, rep: Report) -> tuple[dict | None, list[str]]:
    """执行全部静态门禁；返回 (rig, 按 zIndex 排序的 part_ids)。"""
    w, h = int(spec["canvas"][0]), int(spec["canvas"][1])
    root_dir = d.resolve()

    # 1) files
    missing: list[str] = []
    bad_paths: list[str] = []
    safe_deliverables: dict[str, Path] = {}
    for fname in DELIVERABLES:
        full = _safe_rel_path(root_dir, fname)
        if full is None:
            bad_paths.append(f"{fname}: 禁止软链或越界路径")
        elif not full.is_file():
            missing.append(fname)
        else:
            safe_deliverables[fname] = full

    rig = None
    part_paths: dict[str, Path] = {}
    if "rig.json" in safe_deliverables:
        try:
            rig = json.loads(safe_deliverables["rig.json"].read_text(encoding="utf-8"))
        except (ValueError, OSError) as e:
            rep.gate("files", False, f"rig.json 解析失败：{e}")
            return None, []
        for p in (rig.get("parts") or []):
            if not isinstance(p, dict):
                continue
            rel = p.get("file")
            full = _safe_rel_path(root_dir, rel)
            if full is None:
                bad_paths.append(f"{p.get('id', '?')}: 非法路径或软链 {rel!r}")
            elif not full.is_file():
                missing.append(str(rel))
            else:
                if isinstance(p.get("id"), str):
                    part_paths[p["id"]] = full

    file_issues = ([f"缺少 {', '.join(missing[:8])}"] if missing else []) + bad_paths[:4]
    if not rep.gate(
        "files",
        not file_issues and rig is not None,
        "; ".join(file_issues) if file_issues else f"{len(part_paths)} 个图层文件 + 交付文件齐全",
    ):
        return None, []

    # 2) rig_schema
    problems: list[str] = []
    if list(rig.get("canvas") or []) != [w, h]:
        problems.append(f"canvas {rig.get('canvas')} ≠ {[w, h]}")

    parts = rig.get("parts")
    if not isinstance(parts, list) or not parts:
        rep.gate("rig_schema", False, "parts 必须是非空数组")
        return None, []

    ids: list[str] = []
    z_vals: list[int] = []
    svg_roots: dict[str, ET.Element] = {}
    svg_texts: dict[Path, str] = {}

    for idx, p in enumerate(parts):
        if not isinstance(p, dict):
            problems.append(f"parts[{idx}] 不是对象")
            continue
        pid = p.get("id")
        if not isinstance(pid, str) or not pid.strip():
            problems.append(f"parts[{idx}] 缺少有效 id")
            continue
        ids.append(pid)

        z = p.get("zIndex")
        if not isinstance(z, int) or isinstance(z, bool):
            problems.append(f"{pid}.zIndex 不是整数")
        else:
            z_vals.append(z)

        kind = p.get("kind")
        if kind not in ("png", "svg"):
            problems.append(f"{pid}.kind={kind!r}（只允许 'png' 或 'svg'）")
            continue

        pivot = p.get("pivot")
        if pivot is not None and not (isinstance(pivot, list) and len(pivot) == 2 and all(_is_finite_num(v) for v in pivot)):
            problems.append(f"{pid}.pivot 不是 [x, y]")

        fpath = part_paths.get(pid)
        if fpath is not None:
            if kind == "png":
                try:
                    with Image.open(fpath) as im:
                        if im.size != (w, h):
                            problems.append(f"{pid} PNG 尺寸 {im.size[0]}×{im.size[1]} ≠ {w}×{h}")
                except OSError as e:
                    problems.append(f"{pid} PNG 无法打开：{e}")
            else:
                try:
                    txt = fpath.read_text(encoding="utf-8")
                    svg_texts[fpath] = txt
                    svg_root = ET.fromstring(txt)
                    svg_roots[pid] = svg_root
                    if not _viewbox_ok(svg_root, w, h):
                        problems.append(f"{pid} SVG viewBox={svg_root.get('viewBox')!r} ≠ '0 0 {w} {h}'")
                except (ET.ParseError, OSError) as e:
                    problems.append(f"{pid} SVG 解析失败：{e}")

    dup_ids = sorted({i for i in ids if ids.count(i) > 1})
    if dup_ids:
        problems.append("部件 id 重复: " + ", ".join(dup_ids[:5]))

    if len(z_vals) == len(parts) and any(z_vals[i] >= z_vals[i + 1] for i in range(len(z_vals) - 1)):
        problems.append("parts 的 zIndex 必须严格单调递增（与渲染顺序一致）")

    # 收集全部 SVG 内定义 id 与 class，校验跨文件 <defs> 同 id 冲突及 clipBy 引用
    svg_all_ids: set[str] = set()
    svg_all_classes: set[str] = set()
    defs_by_id: dict[str, tuple[str, str]] = {}
    for pid_key, sroot in svg_roots.items():
        for el in sroot.iter():
            tag = el.tag.split("}")[-1].lower()
            eid = el.get("id")
            if eid:
                svg_all_ids.add(eid)
            cls = el.get("class")
            if cls:
                svg_all_classes.update(cls.split())
            if tag == "defs":
                for dchild in el:
                    did = dchild.get("id")
                    if not did:
                        continue
                    canon = re.sub(r"\s+", " ", ET.tostring(dchild, encoding="unicode")).strip()
                    prev = defs_by_id.get(did)
                    if prev is None:
                        defs_by_id[did] = (pid_key, canon)
                    elif prev[1] != canon:
                        problems.append(
                            f"跨 SVG 的 <defs> id 冲突：{did!r} 在 {prev[0]} 与 {pid_key} 中内容不同"
                        )

    id_set = set(ids)
    for p in parts:
        if not isinstance(p, dict):
            continue
        clip_by = p.get("clipBy")
        if clip_by:
            refs = [clip_by] if isinstance(clip_by, str) else list(clip_by)
            for ref in refs:
                if ref not in svg_all_ids and ref not in id_set:
                    problems.append(f"{p.get('id')}.clipBy → 不存在的 {ref!r}")

    # 校验 chains（若存在）
    chains = rig.get("chains")
    if chains is not None:
        if not isinstance(chains, list):
            problems.append("chains 必须是数组")
        else:
            seen_chain_ids: set[str] = set()
            for ci, ch in enumerate(chains):
                if not isinstance(ch, dict):
                    problems.append(f"chains[{ci}] 不是对象")
                    continue
                cid = ch.get("id")
                if not isinstance(cid, str) or not cid.strip():
                    problems.append(f"chains[{ci}] 缺少有效 id")
                    cid = f"chains[{ci}]"
                elif cid in seen_chain_ids:
                    problems.append(f"chain id 重复: {cid}")
                else:
                    seen_chain_ids.add(cid)

                pid = ch.get("partId")
                if pid not in id_set:
                    problems.append(f"chain {cid}.partId={pid!r} 未在 parts 中定义")

                mat = ch.get("material")
                if mat not in VALID_MATERIALS:
                    problems.append(f"chain {cid}.material={mat!r} 不在合法预设 {VALID_MATERIALS}")

                pts = ch.get("points")
                if not isinstance(pts, list) or len(pts) < 2:
                    problems.append(f"chain {cid}.points 至少需要 2 个点")
                else:
                    bad_pt = any(
                        not (isinstance(pt, list) and len(pt) == 2 and _is_finite_num(pt[0]) and _is_finite_num(pt[1]))
                        for pt in pts
                    )
                    if bad_pt:
                        problems.append(f"chain {cid}.points 含非法坐标")

                if "radius" in ch and (not _is_finite_num(ch["radius"]) or float(ch["radius"]) <= 0):
                    problems.append(f"chain {cid}.radius 必须是正数")

                overrides = ch.get("overrides")
                if overrides is not None:
                    if not isinstance(overrides, dict):
                        problems.append(f"chain {cid}.overrides 必须是对象")
                    else:
                        for ok_key, ok_val in overrides.items():
                            if ok_key not in ALL_OVERRIDES:
                                problems.append(f"chain {cid}.overrides 未知键 {ok_key!r}")
                            elif not _is_finite_num(ok_val):
                                problems.append(f"chain {cid}.overrides.{ok_key} 不是有限数字")
                            elif ok_key in POSITIVE_OVERRIDES and float(ok_val) <= 0:
                                problems.append(f"chain {cid}.overrides.{ok_key} 必须 > 0")
                            elif float(ok_val) < 0:
                                problems.append(f"chain {cid}.overrides.{ok_key} 必须 >= 0")

    n_png = sum(1 for p in parts if isinstance(p, dict) and p.get("kind") == "png")
    n_svg = sum(1 for p in parts if isinstance(p, dict) and p.get("kind") == "svg")
    n_chains = len(chains) if isinstance(chains, list) else 0
    rep.gate(
        "rig_schema",
        not problems,
        "; ".join(problems[:8]) if problems else f"{len(parts)} 部件（{n_png} PNG + {n_svg} SVG），{n_chains} 条物理骨链",
    )

    order = [
        p["id"]
        for p in sorted(
            (p for p in parts if isinstance(p, dict) and isinstance(p.get("id"), str)),
            key=lambda p: p.get("zIndex") if isinstance(p.get("zIndex"), int) else 1 << 30,
        )
    ]

    # 3) offline_safety
    offline_hits: list[str] = []
    # 扫描所有 layers/*.svg（包含 rig 引用与目录中任何 svg 文件）
    layers_dir = root_dir / "layers"
    all_svg_paths = set(svg_texts.keys())
    if layers_dir.is_dir():
        all_svg_paths.update(p.resolve() for p in sorted(layers_dir.glob("*.svg")))
    for sp in sorted(all_svg_paths):
        txt = svg_texts.get(sp) or sp.read_text(encoding="utf-8")
        for hit in forbidden_svg_refs(txt):
            offline_hits.append(f"{sp.name}: {hit}")

    preview_text = (root_dir / "preview.html").read_text(encoding="utf-8")
    for hit in forbidden_html_refs(preview_text):
        offline_hits.append(f"preview.html: {hit}")

    rep.gate(
        "offline_safety",
        not offline_hits,
        "; ".join(offline_hits[:6]) if offline_hits else "SVG 纯矢量无位图，preview.html 100% 离线无外部引用",
    )

    # 4) eye_structure
    eye_issues: list[str] = []
    lack_parts = [req for req in REQUIRED_FACIAL if req not in id_set]
    if lack_parts:
        eye_issues.append("缺少必备面部部件: " + ", ".join(lack_parts))

    eyes_cfg = rig.get("eyes") if isinstance(rig.get("eyes"), dict) else {}
    for s in SIDES:
        side_cfg = eyes_cfg.get(s) if isinstance(eyes_cfg.get(s), dict) else {}
        ap_id = side_cfg.get("apertureId") or f"aperture_{s}"
        gaze_cls = side_cfg.get("gazeClass") or f"gaze{s}"
        if ap_id not in svg_all_ids:
            eye_issues.append(f"缺少 clipPath#{ap_id}")
        if gaze_cls not in svg_all_classes:
            eye_issues.append(f"缺少 .{gaze_cls}")

    rep.gate(
        "eye_structure",
        not eye_issues,
        "; ".join(eye_issues[:6]) if eye_issues else "必备面部部件、aperture_R/L 与 gazeR/gazeL 齐全",
    )

    return rig, order


# ---------- 浏览器渲染计划 ----------

def _chain_midpoint(chain: dict) -> tuple[float, float]:
    pts = chain["points"]
    if len(pts) >= 3:
        mid = pts[len(pts) // 2]
        return float(mid[0]), float(mid[1])
    return 0.5 * (float(pts[0][0]) + float(pts[-1][0])), 0.5 * (float(pts[0][1]) + float(pts[-1][1]))


def _chain_rest_angle_rad(chain: dict) -> float:
    pts = chain.get("points") or []
    if len(pts) < 2:
        return math.pi * 0.5
    dx = float(pts[-1][0]) - float(pts[0][0])
    dy = float(pts[-1][1]) - float(pts[0][1])
    if math.hypot(dx, dy) < 1e-4:
        return math.pi * 0.5
    return math.atan2(dy, dx)


def states_plan(spec: dict, rig: dict, order: list[str]) -> dict:
    """构建确定性渲染状态表（睁闭眼、视线、张嘴 + 若存在 chains 则含无风重力基准/微风/强风/局部吹风机）。"""
    eyes_only = {}
    pupil_only = {}
    gaze_only = {}
    for s in SIDES:
        eyes_only[f"iris{s}"] = [f"iris_{s}"]
        eyes_only[f"lash{s}"] = [f"lashes_upper_{s}", f"lashes_lower_{s}"]
        eyes_only[f"pupil{s}"] = [f"iris_{s}", f"highlight_{s}"]
        pupil_only[f"pupil{s}"] = [f"iris_{s}", f"highlight_{s}"]
        gaze_only[f"iris{s}"] = [f"iris_{s}"]
        gaze_only[f"lash{s}"] = [f"lashes_upper_{s}", f"lashes_lower_{s}"]

    base = {"time": 0, "blink": 0, "lookX": 0, "lookY": 0, "mouth": 0}
    states = [
        {"name": "open", "state": {**base}, "only": eyes_only},
        {"name": "closed", "state": {**base, "blink": 1}, "only": pupil_only},
        {"name": "look_left", "state": {**base, "lookX": -4}, "fromRange": ["lookX", 0], "only": gaze_only},
        {"name": "look_right", "state": {**base, "lookX": 4}, "fromRange": ["lookX", 1], "only": gaze_only},
        {"name": "look_up", "state": {**base, "lookY": -3}, "fromRange": ["lookY", 0], "only": gaze_only},
        {"name": "look_down", "state": {**base, "lookY": 3}, "fromRange": ["lookY", 1], "only": gaze_only},
        {"name": "mouth_open", "state": {**base, "mouth": 1}, "only": {}},
    ]

    chains = rig.get("chains") or []
    target_chain_id = None
    if chains:
        states.append({
            "name": "gravity_rest",
            "state": {**base, "wind": {"speed": 0, "angleDeg": 0, "gustAmp": 0}, "physicsSteps": 150},
            "only": {},
        })
        states.append({
            "name": "wind_breeze",
            "state": {**base, "wind": {"speed": 140, "angleDeg": 0, "gustAmp": 0}, "physicsSteps": 150},
            "only": {},
        })
        states.append({
            "name": "wind_blast",
            "state": {**base, "wind": {"speed": 750, "angleDeg": 0, "gustAmp": 0}, "physicsSteps": 120},
            "only": {},
        })
        target = next((c for c in chains if c.get("material") not in HEAVY_MATERIALS), chains[0])
        target_chain_id = target["id"]
        cx, cy = _chain_midpoint(target)
        # 垂直于目标骨链主轴吹风，确保水平或斜向骨链也能准确检验局部射流锥
        axis_ang = _chain_rest_angle_rad(target)
        perp_rad = axis_ang - math.pi * 0.5
        ux, uy = math.cos(perp_rad), math.sin(perp_rad)
        if ux < -0.2:
            ux, uy = -ux, -uy
            perp_rad = math.atan2(uy, ux)
        aim_deg = round(math.degrees(perp_rad), 1)
        away_deg = round(math.degrees(perp_rad + math.pi), 1)
        states.append({
            "name": "hairdryer_aimed",
            "state": {
                **base,
                "hairdryer": {
                    "x": round(cx - ux * 110.0, 2),
                    "y": round(cy - uy * 110.0, 2),
                    "angleDeg": aim_deg,
                    "power": 0.85,
                    "range": 320,
                    "coneHalfAngleDeg": 22,
                },
                "physicsSteps": 110,
            },
            "only": {},
        })
        states.append({
            "name": "hairdryer_away",
            "state": {
                **base,
                "hairdryer": {
                    "x": round(cx - ux * 750.0, 2),
                    "y": round(cy - uy * 750.0, 2),
                    "angleDeg": away_deg,
                    "power": 0.85,
                    "range": 320,
                    "coneHalfAngleDeg": 22,
                },
                "physicsSteps": 110,
            },
            "only": {},
        })

    plan = {
        "canvas": spec["canvas"],
        "layers": order,
        "autoplayMs": 3500,
        "states": states,
    }
    if target_chain_id is not None:
        plan["hairdryerTargetChainId"] = target_chain_id
    return plan


def resolve_playwright_entry(qa_node_dir: Path | None = None) -> Path | None:
    """按优先级在技能目录外查找 playwright-core 入口，避免 node_modules 污染技能目录。"""
    candidates: list[Path] = []
    if qa_node_dir is not None:
        candidates.append(qa_node_dir)
    env_dir = os.environ.get("MEOWA_LIVE2D_QA_DIR", "").strip()
    if env_dir:
        candidates.append(Path(env_dir).expanduser())
    candidates.append(Path.home() / ".cache" / "meowa-live2d-qa")
    candidates.append(RENDER.parent)
    for base in candidates:
        for rel in (
            Path("node_modules/playwright-core/index.mjs"),
            Path("playwright-core/index.mjs"),
        ):
            entry = (base / rel).resolve()
            if entry.is_file():
                return entry
    return None


def run_render(d: Path, out: Path, plan: dict, qa_node_dir: Path | None = None) -> dict:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("找不到 node（需要 Node.js 20+）")
    pw_entry = resolve_playwright_entry(qa_node_dir)
    if pw_entry is None:
        cache_dir = Path.home() / ".cache" / "meowa-live2d-qa"
        raise RuntimeError(
            "缺少 playwright-core（请安装到技能目录外，避免 node_modules 污染技能目录）：\n"
            f"  mkdir -p {cache_dir} && cp {RENDER.parent}/package*.json {cache_dir}/ && npm --prefix {cache_dir} ci\n"
            "  （或设置环境变量 MEOWA_LIVE2D_QA_DIR / 传入 --qa-node-dir 指向已安装目录）"
        )
    out.mkdir(parents=True, exist_ok=True)
    (out / "states.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(
        [
            node,
            str(RENDER),
            "--playwright",
            str(pw_entry),
            "--dir",
            str(d),
            "--out",
            str(out),
            "--states",
            str(out / "states.json"),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
        check=False,
    )
    if r.returncode != 0:
        raise RuntimeError("render_frames.mjs 失败：" + (r.stderr or r.stdout).strip()[-800:])
    return json.loads((out / "runtime.json").read_text(encoding="utf-8"))


# ---------- 像素与物理度量 ----------

def rgba(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGBA"), dtype=np.float32)


def mask(a: np.ndarray) -> np.ndarray:
    return a[..., 3] >= ALPHA


def bbox(m: np.ndarray):
    ys, xs = np.nonzero(m)
    return None if xs.size == 0 else [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def centroid(m: np.ndarray):
    ys, xs = np.nonzero(m)
    return None if xs.size == 0 else (float(xs.mean()), float(ys.mean()))


def fidelity(master: np.ndarray, rendered: np.ndarray) -> dict:
    """轮廓 IoU 与前景平均色差（RGB 绝对差 0–255，在两者都不透明像素上平均）。"""
    if mask(master).all():
        white = np.full_like(master[..., :3], 255.0)
        fm = master[..., :3]
        fc = rendered[..., :3] * (rendered[..., 3:] / 255.0) + white * (1.0 - rendered[..., 3:] / 255.0)
        return {"iou": None, "color_diff": round(float(np.abs(fm - fc).mean()), 2)}
    mm, mc = mask(master), mask(rendered)
    both = mm & mc
    iou = both.sum() / max(1, (mm | mc).sum())
    diff = np.abs(master[..., :3] - rendered[..., :3]).mean(axis=-1)
    return {"iou": round(float(iou), 4), "color_diff": round(float(diff[both].mean()) if both.any() else 255.0, 2)}


def visible_iris(frames: Path, state: str, side: str) -> np.ndarray:
    """某一帧里可见虹膜：虹膜层（已被眼裂裁剪）减去上下睫毛。"""
    return mask(rgba(frames / f"{state}__iris{side}.png")) & ~mask(rgba(frames / f"{state}__lash{side}.png"))


def check_render(
    qa: Path,
    master: np.ndarray,
    spec: dict,
    rig: dict,
    runtime: dict,
    order: list[str],
    plan: dict,
    rep: Report,
) -> None:
    frames = qa / "render" / "frames"
    errs = runtime.get("errors") or []
    got_parts = runtime.get("partIds") or []
    parts_match = got_parts == order
    rt_issues = []
    if not runtime.get("hasApi"):
        rt_issues.append("缺少完整 window.live2d API")
    if not parts_match:
        rt_issues.append(f"partIds 顺序不一致（got {len(got_parts)} vs expected {len(order)}）")
    if errs:
        rt_issues.extend(errs[:4])
    rep.gate("runtime", not rt_issues, "; ".join(rt_issues) if rt_issues else f"自动播放无报错，{len(got_parts)} 个部件按序就绪")
    if not runtime.get("hasApi"):
        return

    # 1) fidelity: open.png vs master
    open_img = rgba(frames / "open.png")
    fid = fidelity(master, open_img)
    rep.metrics["fidelity"] = fid
    fid_ok = (fid["iou"] is None or fid["iou"] >= IOU_MIN) and fid["color_diff"] <= COLOR_MAX
    rep.gate("fidelity", fid_ok, f"IoU {fid['iou']}（≥{IOU_MIN}），前景色差 {fid['color_diff']}/255（≤{COLOR_MAX}）")

    # 2) eyes: size / blink / gaze
    eyes_metrics = {}
    for s in SIDES:
        box = spec["eyes"][s]["iris_box"]
        vis = visible_iris(frames, "open", s)
        got = bbox(vis)
        m = {"master_iris_box": box, "rendered_iris_box": got}
        if got is None:
            rep.gate(f"eye_size_{s}", False, "睁眼帧看不到虹膜")
        else:
            err = [got[i] - box[i] for i in range(4)]
            m["edge_error"] = err
            rep.gate(
                f"eye_size_{s}",
                max(map(abs, err)) <= EYE_TOL,
                f"可见虹膜 {got} vs 母图 {box}，逐边误差 {err}（≤{EYE_TOL}px）",
            )

        open_px = int(mask(rgba(frames / f"open__pupil{s}.png")).sum())
        closed_px = int(mask(rgba(frames / f"closed__pupil{s}.png")).sum())
        ratio = closed_px / max(1, open_px)
        m["blink_visible_ratio"] = round(ratio, 4)
        rep.gate(
            f"blink_{s}",
            open_px > 0 and ratio <= BLINK_MAX,
            f"闭眼残留虹膜/高光 {closed_px}/{open_px} = {ratio:.1%}（≤{BLINK_MAX:.0%}）",
        )

        shift = {}
        for axis, lo, hi, k in (("x", "look_left", "look_right", 0), ("y", "look_up", "look_down", 1)):
            a, b = centroid(visible_iris(frames, lo, s)), centroid(visible_iris(frames, hi, s))
            shift[axis] = None if a is None or b is None else round(b[k] - a[k], 2)
        m["gaze_shift"] = shift
        gaze_ok = all(v is not None and v >= GAZE_MIN for v in shift.values())
        rep.gate(
            f"gaze_{s}",
            gaze_ok,
            f"lookX 两端质心位移 {shift['x']}px、lookY {shift['y']}px（同向且 ≥{GAZE_MIN}px）",
        )
        eyes_metrics[s] = m
    rep.metrics["eyes"] = eyes_metrics
    rep.metrics["look_range"] = runtime.get("range")

    # 3) mouth
    mouth_img = rgba(frames / "mouth_open.png")
    mouth_changed = int((np.abs(open_img - mouth_img).max(axis=-1) > 24).sum())
    rep.metrics["mouth_changed_px"] = mouth_changed
    rep.gate("mouth", mouth_changed > MOUTH_MIN_PX, f"mouth 0→1 有 {mouth_changed} 个像素变化（>{MOUTH_MIN_PX}）")

    # 4) physics gates (when rig.chains is non-empty)
    chains_cfg = rig.get("chains") or []
    if not chains_cfg:
        return

    phys_by_state = runtime.get("physicsByState") or {}
    breeze_state = phys_by_state.get("wind_breeze") or {}
    blast_state = phys_by_state.get("wind_blast") or {}
    breeze_chains = breeze_state.get("chains") or []
    blast_chains = blast_state.get("chains") or []

    # 4a) physics_stability
    stab_issues = []
    max_seg_err = 0.0
    for st_name, c_list in (("wind_breeze", breeze_chains), ("wind_blast", blast_chains)):
        if len(c_list) != len(chains_cfg):
            stab_issues.append(f"{st_name} 返回骨链数 {len(c_list)} ≠ {len(chains_cfg)}")
        for cm in c_list:
            if not cm.get("finite"):
                stab_issues.append(f"{st_name}:{cm.get('id')} 非有限数值")
            err_r = float(cm.get("maxSegmentErrorRatio", 1.0))
            if err_r > max_seg_err:
                max_seg_err = err_r
            if err_r >= MAX_SEG_ERR:
                stab_issues.append(f"{st_name}:{cm.get('id')} 节长误差 {err_r:.4f} ≥ {MAX_SEG_ERR}")
    rep.gate(
        "physics_stability",
        not stab_issues,
        "; ".join(stab_issues[:4]) if stab_issues else f"微风与强风下全部 {len(chains_cfg)} 条骨链有限且最大拉伸误差 {max_seg_err:.4f}（<{MAX_SEG_ERR}）",
    )

    # 4b) physics_root_pin
    pin_by_id = {c["id"]: c.get("pinRoot", True) is not False for c in chains_cfg}
    pinned_drifts = [
        (cm["id"], float(cm.get("rootDriftPx", 999.0)))
        for cm in blast_chains
        if pin_by_id.get(cm.get("id"), True)
    ]
    bad_pins = [(cid, dr) for cid, dr in pinned_drifts if dr >= MAX_ROOT_DRIFT]
    max_drift = max((dr for _, dr in pinned_drifts), default=0.0)
    rep.gate(
        "physics_root_pin",
        not bad_pins,
        f"根节点漂移超标：{bad_pins[:3]}" if bad_pins else f"强风下固定根最大漂移 {max_drift:.4f}px（<{MAX_ROOT_DRIFT}px）",
    )

    # 4c) physics_response
    max_tip_disp = max((float(cm.get("tipDispPx", 0.0)) for cm in blast_chains), default=0.0)
    blast_img = rgba(frames / "wind_blast.png")
    blast_changed = int((np.abs(open_img - blast_img).max(axis=-1) > 24).sum())
    resp_ok = max_tip_disp > 1.0 and blast_changed > 20
    rep.gate(
        "physics_response",
        resp_ok,
        f"强风最大梢端位移 {max_tip_disp:.2f}px（>1.0px），画面变化 {blast_changed} 像素（>20）",
    )

    # 4d) physics_mass_order (isolate wind-induced deflection from rest-pose gravity settling,
    #     and only compare chains whose orientation actually faces the horizontal test breeze)
    chain_len_by_id = {}
    chain_wind_expose_by_id = {}
    for c in chains_cfg:
        pts = c.get("points") or []
        total_len = sum(
            math.hypot(float(pts[i + 1][0]) - float(pts[i][0]), float(pts[i + 1][1]) - float(pts[i][1]))
            for i in range(len(pts) - 1)
        )
        chain_len_by_id[c["id"]] = total_len
        # Horizontal breeze (angleDeg=0) normal exposure = |sin(rest_angle)|
        chain_wind_expose_by_id[c["id"]] = abs(math.sin(_chain_rest_angle_rad(c)))

    grav_by_id = (phys_by_state.get("gravity_rest") or {}).get("byId") or {}

    def _wind_delta_deg(cm: dict) -> float:
        breeze_ang = float(cm["meanAngleDeg"])
        base_cm = grav_by_id.get(cm.get("id"))
        if base_cm is None:
            return breeze_ang
        # 优先用向量哨端位移角（避免弧形发丝跨过竖直线时无符号标量差相互抵消）
        if all(k in cm and k in base_cm for k in ("tipX", "tipY")):
            total_len = float(cm.get("totalLen") or chain_len_by_id.get(cm.get("id"), 0.0))
            if total_len > 1.0:
                disp = math.hypot(float(cm["tipX"]) - float(base_cm["tipX"]), float(cm["tipY"]) - float(base_cm["tipY"]))
                return math.degrees(math.atan2(disp, total_len))
        return abs(breeze_ang - float(base_cm.get("meanAngleDeg", 0.0)))

    exposed_breeze = [
        cm for cm in breeze_chains if chain_wind_expose_by_id.get(cm.get("id"), 1.0) >= 0.45
    ]
    heavy_breeze = [cm for cm in exposed_breeze if cm.get("material") in HEAVY_MATERIALS]
    light_breeze = [cm for cm in exposed_breeze if cm.get("material") in LIGHT_MATERIALS]
    ultra_light_breeze = [cm for cm in exposed_breeze if cm.get("material") in ULTRA_LIGHT_MATERIALS]
    metal_breeze = [cm for cm in exposed_breeze if cm.get("material") == "metal_chain"]
    mass_metrics = None
    if heavy_breeze and light_breeze:
        max_heavy = max(_wind_delta_deg(cm) for cm in heavy_breeze)
        # 极短刘海因发根抗弯刚度高（L^3/EI 效应）在微风下偏角天然偏小；优先与非极短轻质链及轻薄布料/丝带/羽毛逐条对比
        comparable_light = [
            cm for cm in light_breeze
            if cm.get("material") in ULTRA_LIGHT_MATERIALS or chain_len_by_id.get(cm["id"], 0.0) >= 90.0
        ] or light_breeze
        min_light = min(_wind_delta_deg(cm) for cm in comparable_light)
        mean_heavy = float(np.mean([_wind_delta_deg(cm) for cm in heavy_breeze]))
        mean_light = float(np.mean([_wind_delta_deg(cm) for cm in light_breeze]))
        metal_ok = True
        max_metal = None
        if metal_breeze:
            max_metal = max(_wind_delta_deg(cm) for cm in metal_breeze)
            metal_ok = max_metal < min_light
            if ultra_light_breeze:
                metal_ok = metal_ok and (max_metal < min(_wind_delta_deg(cm) for cm in ultra_light_breeze))
        order_ok = metal_ok and (min_light > max_heavy) and (mean_light > 1.5 * mean_heavy)
        mass_metrics = {
            "breeze_heavy_max_deg": round(max_heavy, 2),
            "breeze_light_min_deg": round(min_light, 2),
            "breeze_heavy_mean_deg": round(mean_heavy, 2),
            "breeze_light_mean_deg": round(mean_light, 2),
            "breeze_metal_max_deg": round(max_metal, 2) if max_metal is not None else None,
        }
        rep.gate(
            "physics_mass_order",
            order_ok,
            f"微风净偏角：重质最大 {max_heavy:.2f}° < 轻质最小 {min_light:.2f}°（均值 {mean_heavy:.2f}° vs {mean_light:.2f}°）",
        )

    # 4e) physics_hairdryer_locality
    target_id = plan.get("hairdryerTargetChainId") or chains_cfg[0]["id"]
    aimed_by_id = (phys_by_state.get("hairdryer_aimed") or {}).get("byId") or {}
    away_by_id = (phys_by_state.get("hairdryer_away") or {}).get("byId") or {}
    aimed_disp = float((aimed_by_id.get(target_id) or {}).get("tipDispPx", 0.0))
    away_disp = float((away_by_id.get(target_id) or {}).get("tipDispPx", 0.0))
    loc_ok = aimed_disp > away_disp + 1.0 and aimed_disp > 2.0 * away_disp
    rep.gate(
        "physics_hairdryer_locality",
        loc_ok,
        f"目标骨链 {target_id}：吹风机对准位移 {aimed_disp:.2f}px vs 远离反向 {away_disp:.2f}px（需 > away+1px 且 > 2×away）",
    )

    rep.metrics["physics"] = {
        "max_segment_error_ratio": round(max_seg_err, 5),
        "max_root_drift_px": round(max_drift, 5),
        "wind_blast_max_tip_disp_px": round(max_tip_disp, 2),
        "wind_blast_changed_px": blast_changed,
        "breeze_angles_deg": {cm["id"]: round(float(cm["meanAngleDeg"]), 2) for cm in breeze_chains},
        "blast_angles_deg": {cm["id"]: round(float(cm["meanAngleDeg"]), 2) for cm in blast_chains},
        "hairdryer_target": target_id,
        "hairdryer_aimed_disp_px": round(aimed_disp, 2),
        "hairdryer_away_disp_px": round(away_disp, 2),
        **({"mass_order": mass_metrics} if mass_metrics else {}),
    }


# ---------- 视觉看板 ----------

def flat(a: np.ndarray) -> Image.Image:
    return eye_grid.flatten(Image.fromarray(a.astype(np.uint8), "RGBA"))


def _make_labeled_strip(tiles: list[tuple[str, Image.Image]], w: int, h: int) -> Image.Image:
    scale = 0.5 if w > 600 else 1.0
    tw, th = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    header_h = 22
    gap = 6
    board = Image.new("RGB", (tw * len(tiles) + gap * (len(tiles) - 1), th + header_h), (245, 247, 250))
    d = ImageDraw.Draw(board)
    for i, (label, img) in enumerate(tiles):
        x = i * (tw + gap)
        d.rectangle([(x, 0), (x + tw - 1, header_h - 1)], fill=(24, 26, 32))
        d.text((x + 6, 5), label, fill=(241, 245, 249))
        resized = img if img.size == (tw, th) else img.resize((tw, th), Image.Resampling.LANCZOS)
        board.paste(resized, (x, header_h))
    return board


def boards(qa: Path, master: np.ndarray, spec: dict, rig: dict) -> None:
    frames = qa / "render" / "frames"
    open_path = frames / "open.png"
    if not open_path.is_file():
        return

    w, h = int(spec["canvas"][0]), int(spec["canvas"][1])
    open_arr = rgba(open_path)
    heat = np.abs(np.asarray(flat(master), np.float32) - np.asarray(flat(open_arr), np.float32)).mean(axis=-1)
    heat_img = Image.fromarray(np.clip(heat * 4.0, 0, 255).astype(np.uint8)).convert("RGB")
    _make_labeled_strip(
        [("Master", flat(master)), ("Rest (open)", flat(open_arr)), ("4x Diff Heatmap", heat_img)],
        w,
        h,
    ).save(qa / "board_compare.png")

    for side in SIDES:
        box = eye_grid.eye_box(spec["eyes"][side])
        cols = [Image.fromarray(master.astype(np.uint8), "RGBA")]
        cols += [
            Image.open(frames / f"{n}.png")
            for n in ("open", "closed", "look_left", "look_right")
            if (frames / f"{n}.png").is_file()
        ]
        crops = [eye_grid.grid_crop(im, box) for im in cols]
        out = Image.new("RGB", (sum(cr.width for cr in crops) + 8 * (len(crops) - 1), crops[0].height), "white")
        x = 0
        for cr in crops:
            out.paste(cr, (x, 0))
            x += cr.width + 8
        out.save(qa / f"board_eye_{side}.png")

    if rig.get("chains") and (frames / "wind_breeze.png").is_file() and (frames / "wind_blast.png").is_file():
        breeze_arr = rgba(frames / "wind_breeze.png")
        blast_arr = rgba(frames / "wind_blast.png")
        _make_labeled_strip(
            [
                ("Rest (open)", flat(open_arr)),
                ("Wind Breeze (140 px/s)", flat(breeze_arr)),
                ("Wind Blast (750 px/s)", flat(blast_arr)),
            ],
            w,
            h,
        ).save(qa / "board_physics.png")


# ---------- 打包 ----------

def package(d: Path, rig: dict, out: Path) -> None:
    root = d.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    file_set: dict[str, Path] = {}
    for name in DELIVERABLES:
        full = _safe_rel_path(root, name)
        if full is None or not full.is_file():
            raise ValueError(f"交付文件不合法或为软链：{name}")
        file_set[name] = full
    for part in (rig.get("parts") or []):
        full = _safe_rel_path(root, part.get("file"))
        if full is not None and full.is_file():
            file_set[full.relative_to(root).as_posix()] = full
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in sorted(file_set):
            z.write(file_set[rel], rel)
    print(f"package: {out}（{len(file_set)} 个文件）")


def load_spec(p: Path) -> dict:
    spec = json.loads(p.read_text(encoding="utf-8"))
    canvas = spec.get("canvas")
    if not (isinstance(canvas, list) and len(canvas) == 2):
        sys.exit("spec.json 缺少 canvas: [W, H]")
    for s in SIDES:
        box = ((spec.get("eyes") or {}).get(s) or {}).get("iris_box")
        if not (isinstance(box, list) and len(box) == 4):
            sys.exit(f"spec.json 缺少 eyes.{s}.iris_box：先用 eye_grid.py 量母图可见虹膜框")
    return spec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, required=True, help="交付目录（含 rig.json、layers/、preview.html、notes.md）")
    ap.add_argument("--master", type=Path, required=True, help="角色母图 PNG")
    ap.add_argument("--spec", type=Path, required=True, help="量测规格 spec.json")
    ap.add_argument("--qa", type=Path, help="QA 输出目录（默认 <交付目录>/../qa）")
    ap.add_argument("--qa-node-dir", type=Path, help="playwright-core 所在目录（默认 $MEOWA_LIVE2D_QA_DIR 或 ~/.cache/meowa-live2d-qa）")
    ap.add_argument("--package", type=Path, help="全部通过后把交付物打成这个 ZIP")
    a = ap.parse_args()

    d = a.dir.resolve()
    qa = (a.qa or d.parent / "qa").resolve()
    spec = load_spec(a.spec)
    master = rgba(a.master)
    if [master.shape[1], master.shape[0]] != list(spec["canvas"]):
        sys.exit(f"母图尺寸 {master.shape[1]}×{master.shape[0]} 与 spec canvas {spec['canvas']} 不一致")

    rep = Report()
    rig, order = check_static(d, spec, rep)
    if rig is not None and order and rep.ok:
        try:
            plan = states_plan(spec, rig, order)
            runtime = run_render(d, qa / "render", plan, qa_node_dir=a.qa_node_dir)
            check_render(qa, master, spec, rig, runtime, order, plan, rep)
            boards(qa, master, spec, rig)
        except (RuntimeError, subprocess.TimeoutExpired, OSError) as e:
            rep.gate("render", False, str(e))
    elif rig is not None:
        print("静态门禁未过，跳过浏览器渲染")

    qa.mkdir(parents=True, exist_ok=True)
    (qa / "report.json").write_text(
        json.dumps({"ok": rep.ok, "gates": rep.gates, "metrics": rep.metrics}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"{'PASS' if rep.ok else 'FAIL'}  report: {qa / 'report.json'}")
    if rep.ok and a.package and rig is not None:
        package(d, rig, a.package)
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())
