#!/usr/bin/env python3
"""将混合分层目录（rig.json + layers/*.{png,svg}）与内置通用播放器打包为单文件离线 preview.html。

  python3 scripts/build_preview.py --dir <character-dir> [--out <preview.html>] [--title <name>]

特性：
  - 100% 离线单文件，可直接通过 file:// 在浏览器中打开，零外部脚本/样式/字体/图片请求；
  - PNG 部件转为 data:image/png;base64,... 内嵌，SVG 部件原文内嵌，按 rig.json 精确 zIndex 交错渲染；
  - 自动剥离 scripts/player/*.js 的相对 ES Module import/export 并封装进 IIFE，安全转义 </script>；
  - 内置交互式吹风机玩具、微风/视线/眨眼/张嘴/骨骼网格调试与确定性 window.live2d 验收 API。
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import re
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
PLAYER_DIR = SKILL / "scripts" / "player"
PLAYER_JS_ORDER = ("materials.js", "physics.js", "mesh.js", "exporters.js", "player.js")

_REL_IMPORT_FROM_RE = re.compile(
    r"(?m)^[ \t]*import\s+(?:\{[^}]*\}|\*\s+as\s+\w+|[\w$]+(?:\s*,\s*\{[^}]*\})?)\s+from\s+['\"]\./[^'\"]+['\"]\s*;?[ \t]*\r?\n?"
)
_REL_IMPORT_SIDE_RE = re.compile(r"(?m)^[ \t]*import\s+['\"]\./[^'\"]+['\"]\s*;?[ \t]*\r?\n?")
_EXPORT_DECL_RE = re.compile(
    r"(?m)^([ \t]*)export\s+(?:default\s+)?(?=(?:async\s+)?(?:function|class|const|let|var)\b)"
)
_EXPORT_BLOCK_RE = re.compile(r"(?m)^[ \t]*export\s*\{[^}]*\}\s*;?[ \t]*\r?\n?")
_CLOSE_SCRIPT_RE = re.compile(r"</(script)", re.IGNORECASE)


_CSS_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")


def compact_css(source: str) -> str:
    """安全去除 CSS 注释与冗余空白行。"""
    s = _CSS_COMMENT_RE.sub("", source)
    return "\n".join(line.strip() for line in s.splitlines() if line.strip()) + "\n"


def strip_es_module_syntax(source: str) -> str:
    """剥离本地相对 import 与 export 修饰符，保留原样代码内容（不改动多行字面量）。"""
    s = _REL_IMPORT_FROM_RE.sub("", source)
    s = _REL_IMPORT_SIDE_RE.sub("", s)
    s = _EXPORT_DECL_RE.sub(r"\1", s)
    s = _EXPORT_BLOCK_RE.sub("", s)
    return s.strip() + "\n"


def safe_inline_json(obj: object) -> str:
    """序列化为可安全内联到 <script> 标签中的 JSON，防止 </script> 或 <!-- 截断脚本。"""
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    raw = raw.replace("</", "<\\/")
    raw = raw.replace("<!--", "\\u003c!--")
    raw = raw.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return raw


def safe_inline_js(js: str) -> str:
    """确保内联 JS 文本中不出现未转义的 </script 标签关闭序列。"""
    return _CLOSE_SCRIPT_RE.sub(r"<\\/\1", js)


def resolve_part_file(char_dir: Path, rel_path: str) -> Path:
    """校验部件路径为目录内的安全相对路径且文件存在。"""
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise ValueError("部件缺少非空 file 路径")
    p = Path(rel_path)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError(f"不安全的部件路径: {rel_path!r}")
    root = char_dir.resolve()
    full = (root / p).resolve()
    try:
        full.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"部件路径越界: {rel_path!r}") from exc
    if not full.is_file():
        raise FileNotFoundError(f"找不到部件文件: {rel_path}（位于 {root}）")
    return full


def build_preview_html(char_dir: Path, out_path: Path | None = None, title: str | None = None) -> Path:
    """构建单文件离线 preview.html 并返回写入路径。"""
    root = char_dir.resolve()
    rig_file = root / "rig.json"
    if not rig_file.is_file():
        raise FileNotFoundError(f"缺少 rig.json: {rig_file}")

    rig = json.loads(rig_file.read_text(encoding="utf-8"))
    parts = rig.get("parts")
    if not isinstance(parts, list) or not parts:
        raise ValueError("rig.json 的 parts 必须是非空数组")

    png_data_urls: dict[str, str] = {}
    svg_parts: dict[str, str] = {}
    seen_ids: set[str] = set()

    for part in parts:
        pid = part.get("id")
        if not isinstance(pid, str) or not pid.strip():
            raise ValueError("rig.json 存在缺少 id 的部件")
        if pid in seen_ids:
            raise ValueError(f"rig.json 部件 id 重复: {pid}")
        seen_ids.add(pid)

        kind = part.get("kind")
        if kind not in ("png", "svg"):
            raise ValueError(f"部件 {pid} 的 kind 必须是 'png' 或 'svg'，实际为 {kind!r}")
        file_path = resolve_part_file(root, part.get("file", ""))

        if kind == "png":
            b64 = base64.b64encode(file_path.read_bytes()).decode("ascii")
            png_data_urls[pid] = f"data:image/png;base64,{b64}"
        else:
            svg_parts[pid] = file_path.read_text(encoding="utf-8")

    css_text = compact_css((PLAYER_DIR / "player.css").read_text(encoding="utf-8"))
    js_chunks = []
    for name in PLAYER_JS_ORDER:
        src = (PLAYER_DIR / name).read_text(encoding="utf-8")
        js_chunks.append(f"/* === {name} === */\n" + strip_es_module_syntax(src))
    player_bundle_js = safe_inline_js("\n".join(js_chunks))

    char_title = title or root.name
    bundle = {
        "title": char_title,
        "rig": rig,
        "pngDataUrls": png_data_urls,
        "svgParts": svg_parts,
    }
    bundle_json = safe_inline_json(bundle)
    page_title = html.escape(title or f"{root.name} — Live2D Preview", quote=True)

    doc = (
        "<!doctype html>\n"
        "<html lang=\"zh-CN\">\n"
        "<head>\n"
        "<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{page_title}</title>\n"
        "<style>\n"
        "html, body { margin: 0; padding: 0; width: 100%; height: 100%; background: #0f1014; overflow: hidden; }\n"
        "#live2d-root { width: 100%; height: 100%; }\n"
        f"{css_text.rstrip()}\n"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        "<div id=\"live2d-root\"></div>\n"
        "<script>\n"
        "(function () {\n"
        "'use strict';\n"
        f"{player_bundle_js}"
        f"const __LIVE2D_BUNDLE__ = {bundle_json};\n"
        "window.__LIVE2D_PLAYER__ = createLive2DPlayer(document.getElementById('live2d-root'), __LIVE2D_BUNDLE__);\n"
        "})();\n"
        "</script>\n"
        "</body>\n"
        "</html>\n"
    )

    target = (out_path or (root / "preview.html")).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding="utf-8")
    return target


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, required=True, help="角色交付目录（含 rig.json 与 layers/）")
    ap.add_argument("--out", type=Path, default=None, help="输出 preview.html 路径（默认 <dir>/preview.html）")
    ap.add_argument("--title", type=str, default=None, help="页面标题")
    a = ap.parse_args()
    try:
        out = build_preview_html(a.dir, out_path=a.out, title=a.title)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"build_preview failed: {exc}", file=sys.stderr)
        return 1
    size_kb = out.stat().st_size / 1024.0
    print(f"preview built: {out} ({size_kb:.1f} KiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
