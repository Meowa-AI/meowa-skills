"""Comprehensive self-contained verification suite for `skills/game-assets/tutorials/live2d/`."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import zipfile

import numpy as np
from PIL import Image
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "skills/game-assets"
LIVE2D_DIR = SKILL_DIR / "tutorials/live2d"
TESTS_DIR = Path(__file__).resolve().parent

if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

import live2d_showcase_fixture as showcase_fixture
import meowa


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gate = _load_module("live2d_check_rig", LIVE2D_DIR / "scripts/check_rig.py")
build_preview = _load_module("live2d_build_preview", LIVE2D_DIR / "scripts/build_preview.py")
rig_grid = _load_module("live2d_rig_grid", LIVE2D_DIR / "scripts/rig_grid.py")


def _build_valid_char(tmp_path: Path) -> tuple[Path, Path, Path, dict]:
    char_dir = tmp_path / "char"
    master_path = tmp_path / "master.png"
    spec_path = tmp_path / "spec.json"
    showcase_fixture.build_hybrid_showcase(char_dir, master_path, spec_path)
    build_preview.build_preview_html(char_dir, title="Test Showcase")
    return char_dir, master_path, spec_path, gate.load_spec(spec_path)


def test_live2d_tutorial_self_contained_layout_and_showcase():
    expected = [
        "README.md",
        "references/layering-contract.md",
        "references/rig-and-physics.md",
        "scripts/eye_grid.py",
        "scripts/rig_grid.py",
        "scripts/build_preview.py",
        "scripts/check_rig.py",
        "scripts/player/materials.js",
        "scripts/player/physics.js",
        "scripts/player/mesh.js",
        "scripts/player/exporters.js",
        "scripts/player/player.js",
        "scripts/player/player.css",
        "scripts/player/test_physics.mjs",
        "scripts/qa/render_frames.mjs",
        "scripts/qa/package.json",
        "scripts/qa/package-lock.json",
        "examples/index.html",
        "examples/hybrid_showcase/preview.html",
        "examples/hybrid_showcase/rig.json",
        "examples/hybrid_showcase/spec.json",
        "examples/hybrid_showcase/report.json",
    ]
    for rel in expected:
        assert (LIVE2D_DIR / rel).is_file(), f"Missing tutorials/live2d/{rel}"

    index_html = (LIVE2D_DIR / "examples/index.html").read_text(encoding="utf-8")
    assert 'src="hybrid_showcase/preview.html"' in index_html

    preview_html = (LIVE2D_DIR / "examples/hybrid_showcase/preview.html").read_text(encoding="utf-8")
    assert gate.forbidden_html_refs(preview_html) == []
    assert "createLive2DPlayer" in preview_html
    assert "exportLive2DPsdBytes" in preview_html
    assert "buildLive2DBundleZip" in preview_html

    report = json.loads((LIVE2D_DIR / "examples/hybrid_showcase/report.json").read_text(encoding="utf-8"))
    assert report["ok"] is True
    assert all(g["ok"] for g in report["gates"])
    gate_ids = {g["id"] for g in report["gates"]}
    for required_phys in (
        "physics_stability",
        "physics_root_pin",
        "physics_response",
        "physics_mass_order",
        "physics_hairdryer_locality",
    ):
        assert required_phys in gate_ids


def test_live2d_rig_grid_and_eye_grid_modes(tmp_path):
    char_dir, master, _spec_path, _spec = _build_valid_char(tmp_path)

    # 1) eye_grid.py zoomed crop
    eye_out = tmp_path / "eye_R.png"
    res_eye = subprocess.run(
        [sys.executable, str(LIVE2D_DIR / "scripts/eye_grid.py"), "--image", str(master), "--box", "100", "140", "156", "196", "--out", str(eye_out)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_eye.returncode == 0, res_eye.stderr
    assert eye_out.is_file()

    # 2) Plain grid mode via CLI
    plain_out = tmp_path / "plain_grid.png"
    proc = subprocess.run(
        [sys.executable, str(LIVE2D_DIR / "scripts/rig_grid.py"), "--image", str(master), "--out", str(plain_out), "--step", "50"],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(proc.stdout.strip())
    assert info["width"] == showcase_fixture.W and info["height"] == showcase_fixture.H
    x0, y0, x1, y1 = info["alpha_bbox"]
    assert 0 <= x0 < x1 < showcase_fixture.W and 0 <= y0 < y1 < showcase_fixture.H
    plain_arr = np.asarray(Image.open(plain_out), dtype=np.int16)

    # 3) --rig all overlay + --part cape_back filtered overlay
    all_out = tmp_path / "rig_all.png"
    rig_grid.render_rig_grid(master, all_out, step=50, rig_path=char_dir / "rig.json")
    assert int(np.abs(np.asarray(Image.open(all_out), dtype=np.int16) - plain_arr).sum()) > 10000

    part_out = tmp_path / "rig_cape.png"
    cape_plain = tmp_path / "cape_plain.png"
    rig_grid.render_rig_grid(char_dir / "layers/cape_back.png", part_out, step=50, rig_path=char_dir / "rig.json", part_filter="cape_back")
    rig_grid.render_rig_grid(char_dir / "layers/cape_back.png", cape_plain, step=50)
    assert int(np.abs(np.asarray(Image.open(part_out), dtype=np.int16) - np.asarray(Image.open(cape_plain), dtype=np.int16)).sum()) > 5000


def test_live2d_static_gates_positive_and_negative(tmp_path):
    # 1) Valid hybrid showcase passes all static gates
    char_dir, _, _, spec = _build_valid_char(tmp_path / "ok")
    rep = gate.Report()
    rig, order = gate.check_static(char_dir, spec, rep)
    assert rep.ok, rep.gates
    assert rig is not None and order[0] == "back_hair"
    assert order.index("hair_bangs") > order.index("brow_L")

    # 2) Bad material preset fails rig_schema only
    char_dir, _, _, spec = _build_valid_char(tmp_path / "bad_mat")
    rig_file = char_dir / "rig.json"
    rig_obj = json.loads(rig_file.read_text(encoding="utf-8"))
    rig_obj["chains"][0]["material"] = "rubber_band_invalid"
    rig_file.write_text(json.dumps(rig_obj), encoding="utf-8")
    rep = gate.Report()
    gate.check_static(char_dir, spec, rep)
    assert {g["id"] for g in rep.gates if not g["ok"]} == {"rig_schema"}

    # 3) External <script src>, SVG <image>, SVG on*, and entity-encoded fill url() fail offline_safety
    for label, target_rel, old, new in [
        ("ext_script", "preview.html", "</head>", '<script src="https://cdn.example.com/app.js"></script></head>'),
        ("svg_image", "layers/brow_R.svg", "</svg>", '<image href="fake.png"/></svg>'),
        ("svg_onload", "layers/brow_R.svg", "<svg ", '<svg onload="alert(1)" '),
        ("entity_fill", "layers/brow_R.svg", "</svg>", '<rect width="10" height="10" fill="&#x75;rl(https://evil.example/p.svg#x)"/></svg>'),
    ]:
        cdir, _, _, sp = _build_valid_char(tmp_path / label)
        tf = cdir / target_rel
        tf.write_text(tf.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
        r = gate.Report()
        gate.check_static(cdir, sp, r)
        assert {g["id"] for g in r.gates if not g["ok"]} == {"offline_safety"}, (label, r.gates)

    # 4) Symlinked deliverable fails files gate
    secret = tmp_path / "outside_secret.txt"
    secret.write_text("top-secret", encoding="utf-8")
    cdir, _, _, sp = _build_valid_char(tmp_path / "symlink")
    notes = cdir / "notes.md"
    notes.unlink()
    notes.symlink_to(secret)
    r = gate.Report()
    gate.check_static(cdir, sp, r)
    assert {g["id"] for g in r.gates if not g["ok"]} == {"files"}

    # 5) Missing aperture_L + zIndex inversion fail exact gates
    cdir, _, _, sp = _build_valid_char(tmp_path / "missing_ap")
    sclera_l = cdir / "layers/sclera_L.svg"
    sclera_l.write_text(sclera_l.read_text(encoding="utf-8").replace('id="aperture_L"', 'id="ap_wrong_L"'), encoding="utf-8")
    rf = cdir / "rig.json"
    robj = json.loads(rf.read_text(encoding="utf-8"))
    robj["parts"][0]["zIndex"], robj["parts"][1]["zIndex"] = 1, 0
    rf.write_text(json.dumps(robj), encoding="utf-8")
    r = gate.Report()
    gate.check_static(cdir, sp, r)
    assert {g["id"] for g in r.gates if not g["ok"]} == {"rig_schema", "eye_structure"}

    # 6) Cross-SVG conflicting <defs> id fails rig_schema
    cdir, _, _, sp = _build_valid_char(tmp_path / "dup_defs")
    iris_r = cdir / "layers/iris_R.svg"
    iris_l = cdir / "layers/iris_L.svg"
    iris_r.write_text(
        iris_r.read_text(encoding="utf-8").replace(
            "<g ", '<defs><linearGradient id="dupGrad"><stop offset="0%" stop-color="#112233"/></linearGradient></defs><g ', 1
        ),
        encoding="utf-8",
    )
    iris_l.write_text(
        iris_l.read_text(encoding="utf-8").replace(
            "<g ", '<defs><linearGradient id="dupGrad"><stop offset="0%" stop-color="#ff0000"/></linearGradient></defs><g ', 1
        ),
        encoding="utf-8",
    )
    r = gate.Report()
    gate.check_static(cdir, sp, r)
    assert {g["id"] for g in r.gates if not g["ok"]} == {"rig_schema"}


def test_live2d_build_preview_escaping_and_node_syntax(tmp_path):
    char_dir = tmp_path / "char"
    showcase_fixture.build_hybrid_showcase(char_dir, tmp_path / "master.png", tmp_path / "spec.json")

    rig_file = char_dir / "rig.json"
    rig = json.loads(rig_file.read_text(encoding="utf-8"))
    rig["desc"] = "safety check </script><script>alert(1)</script> <!-- ok -->"
    rig_file.write_text(json.dumps(rig, ensure_ascii=False), encoding="utf-8")

    out_html = build_preview.build_preview_html(char_dir, title="Safe <Preview>")
    text = out_html.read_text(encoding="utf-8")
    assert gate.forbidden_html_refs(text) == []
    assert "data:image/png;base64," in text
    assert len(re.findall(r"</script>", text, flags=re.IGNORECASE)) == 1
    assert "<\\/script>" in text

    if shutil.which("node"):
        m = re.search(r"<script>([\s\S]*?)</script>", text)
        assert m is not None
        js_path = tmp_path / "bundle.js"
        js_path.write_text(m.group(1), encoding="utf-8")
        res = subprocess.run(["node", "--check", str(js_path)], capture_output=True, text=True, check=False)
        assert res.returncode == 0, res.stderr


def test_meowa_integrity_extra_docs_skips_node_modules(tmp_path):
    skill_copy = tmp_path / "game-assets"
    shutil.copytree(SKILL_DIR, skill_copy, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"))
    # Simulate playwright-core markdown + SKILL.md inside node_modules
    nm_skill = skill_copy / "tutorials/live2d/scripts/qa/node_modules/playwright-core/lib/tools/skills/playwright-cli"
    nm_skill.mkdir(parents=True)
    (nm_skill / "SKILL.md").write_text("---\nname: playwright-cli\n---\n", encoding="utf-8")
    res = meowa._check_release_integrity(skill_copy)
    assert res["ok"] is True
    assert "extra_docs" not in res


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js 18+ not installed")
def test_live2d_node_physics_and_exporters_suite():
    proc = subprocess.run(
        ["node", "--test", str(LIVE2D_DIR / "scripts/player/test_physics.mjs")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr


@pytest.mark.skipif(
    not (shutil.which("node") and gate.resolve_playwright_entry() is not None),
    reason="Requires Node.js 20+ and playwright-core installed outside skill dir (~/.cache/meowa-live2d-qa)",
)
def test_live2d_browser_end_to_end_gates_and_psd_zip_exports(tmp_path):
    char_dir, master_path, spec_path, spec = _build_valid_char(tmp_path)
    qa_dir = tmp_path / "qa"
    pkg_zip = tmp_path / "out/hybrid-showcase.zip"

    proc = subprocess.run(
        [
            sys.executable,
            str(LIVE2D_DIR / "scripts/check_rig.py"),
            "--dir", str(char_dir),
            "--master", str(master_path),
            "--spec", str(spec_path),
            "--qa", str(qa_dir),
            "--package", str(pkg_zip),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    report = json.loads((qa_dir / "report.json").read_text(encoding="utf-8"))
    assert report["ok"] is True, [g for g in report["gates"] if not g["ok"]]
    assert pkg_zip.is_file()
    with zipfile.ZipFile(pkg_zip) as zf:
        assert {"rig.json", "preview.html", "notes.md", "layers/cape_back.png", "layers/iris_R.svg"} <= set(zf.namelist())

    # Negative check: shrinking spec.json iris_box by 4px per edge must fail eye_size_R & eye_size_L
    shrunk_spec = dict(
        spec,
        eyes={
            s: {"iris_box": [b[0] + 4, b[1] + 4, b[2] - 4, b[3] - 4]}
            for s, b in ((s, spec["eyes"][s]["iris_box"]) for s in "RL")
        },
    )
    rig = json.loads((char_dir / "rig.json").read_text(encoding="utf-8"))
    runtime = json.loads((qa_dir / "render/runtime.json").read_text(encoding="utf-8"))
    plan = json.loads((qa_dir / "render/states.json").read_text(encoding="utf-8"))
    rep2 = gate.Report()
    gate.check_render(qa_dir, gate.rgba(master_path), shrunk_spec, rig, runtime, plan["layers"], plan, rep2)
    assert {g["id"] for g in rep2.gates if not g["ok"]} == {"eye_size_R", "eye_size_L"}

    # Browser-side PSD + ZIP export verification while frozen mid-blink + open-mouth
    pw_entry = gate.resolve_playwright_entry()
    assert pw_entry is not None
    psd_out = tmp_path / "exported.psd"
    zip_out = tmp_path / "exported.zip"
    driver_js = tmp_path / "export_driver.mjs"
    driver_js.write_text(
        f"""
import fs from 'node:fs';
import {{ pathToFileURL }} from 'node:url';
import {{ chromium }} from {json.dumps(pw_entry.as_uri())};

const args = ['--disable-gpu', '--hide-scrollbars'];
const found = [process.env.CATGEN_CHROME, '/usr/local/bin/chromium-task'].filter((p) => p && fs.existsSync(p));
const browser = found.length
  ? await chromium.launch({{ executablePath: found[0], headless: true, args }})
  : await chromium.launch({{ channel: 'chrome', headless: true, args }});
try {{
  const page = await browser.newPage({{ viewport: {{ width: 640, height: 640 }} }});
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => {{ if (m.type() === 'error') errors.push(m.text()); }});
  await page.goto(pathToFileURL({json.dumps(str(char_dir / 'preview.html'))}).href, {{ waitUntil: 'load' }});
  await page.evaluate(async () => {{
    await window.live2d.ready;
    window.live2d.pose({{ blink: 1, mouth: 1, lookX: 4, lookY: -2 }});
  }});
  const res = await page.evaluate(async () => {{
    const psd = await window.live2d.exportPsdBytes();
    const zip = window.live2d.exportZipBytes();
    const toB64 = (u8) => {{
      let s = '';
      for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode(...u8.subarray(i, i + 0x8000));
      return btoa(s);
    }};
    return {{ psdB64: toB64(psd), zipB64: toB64(zip) }};
  }});
  if (errors.length) throw new Error('Page errors: ' + errors.join('; '));
  fs.writeFileSync({json.dumps(str(psd_out))}, Buffer.from(res.psdB64, 'base64'));
  fs.writeFileSync({json.dumps(str(zip_out))}, Buffer.from(res.zipB64, 'base64'));
}} finally {{
  await browser.close();
}}
""",
        encoding="utf-8",
    )
    proc2 = subprocess.run(["node", str(driver_js)], capture_output=True, text=True, check=False)
    assert proc2.returncode == 0, proc2.stdout + "\n" + proc2.stderr

    # Verify ZIP bundle
    with zipfile.ZipFile(zip_out) as zf:
        assert zf.testzip() is None
        names = set(zf.namelist())
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        assert set(manifest["files"]) == names
        assert len(manifest["materialPresets"]) == 8
        assert json.loads(zf.read("rig.json").decode("utf-8")) == rig

    # Verify PSD with Pillow + sRGB ICC + binary layer records (clustering + clipping flags + mouth_open hidden)
    with Image.open(psd_out) as im:
        assert im.size == (showcase_fixture.W, showcase_fixture.H)
        assert len(im.info.get("icc_profile") or b"") == 588
    data = psd_out.read_bytes()
    assert data[:4] == b"8BPS"
    off = 26
    off += 4 + struct.unpack(">I", data[off:off + 4])[0]  # color mode
    off += 4 + struct.unpack(">I", data[off:off + 4])[0]  # image resources
    off += 4  # layer & mask len
    off += 4  # layer info len
    layer_count = struct.unpack(">h", data[off:off + 2])[0]
    off += 2
    assert layer_count == -len(rig["parts"])
    parsed = {}
    layer_names = []
    for _ in range(abs(layer_count)):
        top, left, bottom, right, nch = struct.unpack(">iiiiH", data[off:off + 18])
        off += 18 + nch * 6
        sig, blend, _opacity, clipping, flags, _ = struct.unpack(">4s4sBBBB", data[off:off + 12])
        off += 12
        assert (sig, blend) == (b"8BIM", b"norm")
        extra_len = struct.unpack(">I", data[off:off + 4])[0]
        extra = data[off + 4:off + 4 + extra_len]
        off += 4 + extra_len
        mask_len = struct.unpack(">I", extra[0:4])[0]
        blend_len = struct.unpack(">I", extra[4 + mask_len:8 + mask_len])[0]
        pname_off = 8 + mask_len + blend_len
        pname = extra[pname_off + 1:pname_off + 1 + extra[pname_off]].decode("ascii")
        layer_names.append(pname)
        parsed[pname] = (clipping, flags)
    assert layer_names[layer_names.index("sclera_R"):layer_names.index("sclera_R") + 3] == ["sclera_R", "iris_R", "highlight_R"]
    assert layer_names[layer_names.index("sclera_L"):layer_names.index("sclera_L") + 3] == ["sclera_L", "iris_L", "highlight_L"]
    assert parsed["mouth_open"][1] == 0x02
    assert parsed["iris_R"][0] == 1 and parsed["highlight_R"][0] == 1 and parsed["sclera_R"][0] == 0
    assert parsed["iris_L"][0] == 1 and parsed["highlight_L"][0] == 1 and parsed["sclera_L"][0] == 0
