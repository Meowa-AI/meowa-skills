"""Offline CLI contract for reviewed single-action strip preparation."""

import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / "skills/game-assets/scripts/reskin-strips.py"


def run(root, spec, *, inspect=False, error=None):
    plan = root / "spec.json"
    plan.write_text(json.dumps(spec), encoding="utf-8")
    out = root / ("review" if inspect else "prepared")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(plan), "--output-dir", str(out)] + (["--inspect"] if inspect else []),
        check=False, capture_output=True, text=True, encoding="utf-8",
    )
    if error:
        assert result.returncode and error in result.stderr and "Traceback" not in result.stderr, result.stderr
        return
    assert result.returncode == 0, result.stderr
    return json.loads((out / ("index.json" if inspect else "manifest.json")).read_text("utf-8"))


def example(root):
    sheet = Image.new("RGBA", (12, 8))
    for i in range(5):
        sheet.putpixel((4 * (i % 3), 4 * (i // 3)), (i, 80, 120, 128))
    sheet.save(root / "sheet.png")
    return {
        "title": "Hero", "view_profile": {"camera": "side", "mode": "two"},
        "sources": [{"file": "sheet.png", "cols": 3, "rows": 2}], "exclude": [6],
        "actions": [
            {"name": "Wait", "facing": "left", "frames": [1]},
            {"name": "Step", "facing": "right", "frames": [4, 5, 1, 3, 2], "fps": 10, "loop": False},
        ],
    }


@pytest.mark.parametrize("name", ["Ranger black sheet", "Ranger black sheet_2", "Action_001", "动作 3", "02", "Wait"])
def test_reject_unreviewed_labels_before_writing_strips(tmp_path, name):
    spec = example(tmp_path)
    (tmp_path / "sheet.png").rename(tmp_path / "Ranger black sheet.png")
    spec["sources"][0]["file"] = "Ranger black sheet.png"
    spec["actions"][1].update(name=name, facing="left")
    run(tmp_path, spec, error="action name")
    assert not list((tmp_path / "prepared").iterdir())


def test_animation_to_template_example_packs_only_the_selected_version(tmp_path):
    skill = SCRIPT.parents[1]
    guide = skill / "tutorials/frame-animation/animation-to-template.md"
    for entry in ("SKILL.md", "references/capability-routing.md", "tutorials/README.md",
                  "tutorials/frame-animation/README.md"):
        assert guide.name in (skill / entry).read_text("utf-8")
    examples = guide.read_text("utf-8").split("```json\n")[1:]
    review, spec = [json.loads(part.split("```", 1)[0]) for part in examples]
    selected, = [row for row in review if row["status"] == "approved"]
    assert selected["version"] != max(row["version"] for row in review)
    assert selected["cell"] == [0, 1] and selected["facing"] == "right"
    for i, source in enumerate(spec["sources"]):
        assert Path(source["file"]).parts[0] == Path(selected["file"]).stem
        path = tmp_path / source["file"]
        path.parent.mkdir(exist_ok=True)
        Image.new("RGBA", (4, 4), (i, 80, 120, 128)).save(path)
    action, = run(tmp_path, spec)["actions"]
    assert action["frame_count"] == len(selected["durations"])
    for key in ("name", "facing", "durations", "loop"):
        assert action[key] == selected[key]
    with Image.open(tmp_path / "prepared" / action["file"]) as strip:
        order = [strip.getpixel((x, 0))[0] for x in range(0, strip.width, 4)]
        assert order == list(range(action["frame_count"]))


def test_allow_directional_variants_and_meaningful_numbered_names(tmp_path):
    spec = example(tmp_path)
    for action in spec["actions"]:
        action["name"] = "Attack_2"
    assert len(run(tmp_path, spec)["actions"]) == 2


@pytest.mark.parametrize(("camera", "mode"), [
    ("side", "two"), ("oblique", "four"), ("top", "eight"), ("iso", "four"), ("front", "single"),
])
def test_editor_view_choices_are_accepted(tmp_path, camera, mode):
    spec = example(tmp_path)
    spec["view_profile"] = {"camera": camera, "mode": mode}
    assert run(tmp_path, spec)["view_profile"] == spec["view_profile"]


def test_check_then_group_with_frame_reuse_and_explicit_exclusion(tmp_path):
    spec = example(tmp_path)
    index = run(tmp_path, {"sources": spec["sources"]}, inspect=True)
    assert len(index["frames"]) == 6 and index["frames"][5]["blank"]
    assert (tmp_path / "review/preview_001.png").is_file()
    assert not (tmp_path / "review/manifest.json").exists()
    result = run(tmp_path, spec)
    assert result["title"] == "Hero" and result["view_profile"] == spec["view_profile"]
    wait, step = result["actions"]
    assert wait == {"name": "Wait", "file": "action_001.png", "frame_count": 1, "facing": "left",
                    "fps": 7, "loop": False}
    assert step["fps"] == 10 and "durations" not in step and not step["loop"]
    assert "description" not in step
    with Image.open(tmp_path / "prepared" / step["file"]) as image:
        assert image.size == (20, 4)
        for i, value in enumerate([3, 4, 0, 2, 1]):
            assert image.getpixel((i * 4, 0)) == (value, 80, 120, 128)
    run(tmp_path, spec, error="empty")


@pytest.mark.parametrize(("first_inspects", "second_inspects"), [
    (False, False), (True, True), (False, True), (True, False),
])
def test_only_one_writer_can_claim_the_same_output(tmp_path, monkeypatch, first_inspects, second_inspects):
    plan = tmp_path / "spec.json"
    plan.write_text(json.dumps(example(tmp_path)), encoding="utf8")
    out = tmp_path / "prepared"
    if first_inspects:
        out.mkdir()  # Both a new and an existing empty directory are supported.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "spec.json", "--output-dir", "./prepared"]
                        + (["--inspect"] if first_inspects else []))
    contenders = []
    original = Image.open

    def contend(*args, **kwargs):
        # Race at the first decode, after the first process has checked the directory.
        if not contenders:
            contenders.append(subprocess.run(
                [sys.executable, str(SCRIPT), str(plan), "--output-dir", str(out)]
                + (["--inspect"] if second_inspects else []), capture_output=True, text=True, timeout=20,
            ))
        return original(*args, **kwargs)

    monkeypatch.setattr(Image, "open", contend)
    runpy.run_path(str(SCRIPT))["main"]()
    other, = contenders
    assert other.returncode != 0 and "empty" in other.stderr and "Traceback" not in other.stderr
    expected = {"index.json", "preview_001.png"} if first_inspects else {"manifest.json", "action_001.png", "action_002.png"}
    assert {p.name for p in out.iterdir()} == expected


def test_failed_write_leaves_empty_output_for_retry(tmp_path, monkeypatch):
    spec = example(tmp_path)
    plan = tmp_path / "spec.json"
    plan.write_text(json.dumps(spec), encoding="utf8")
    out = tmp_path / "prepared"
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), str(plan), "--output-dir", str(out)])
    original = Image.Image.save

    def fail_after_write(*args, **kwargs):
        original(*args, **kwargs)
        raise OSError("interrupted")

    monkeypatch.setattr(Image.Image, "save", fail_after_write)
    with pytest.raises(SystemExit):
        runpy.run_path(str(SCRIPT))["main"]()
    assert not list(out.iterdir())
    assert len(run(tmp_path, spec)["actions"]) == 2


def test_interrupted_writer_reservation_is_not_reclaimed(tmp_path):
    spec = example(tmp_path)
    out = tmp_path / "prepared"
    reservation = out / ".reskin-strips"
    reservation.mkdir(parents=True)
    pending = reservation / "action_001.png"
    pending.write_bytes(b"unfinished")
    run(tmp_path, spec, error="empty")
    assert pending.read_bytes() == b"unfinished"
    assert list(out.iterdir()) == [reservation]


def test_foreign_file_created_during_render_is_preserved(tmp_path, monkeypatch):
    plan = tmp_path / "spec.json"
    plan.write_text(json.dumps(example(tmp_path)), encoding="utf8")
    out = tmp_path / "prepared"
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), str(plan), "--output-dir", str(out)])
    original = Image.open

    def insert_file(*args, **kwargs):
        (out / "action_001.png").write_bytes(b"unrelated")
        return original(*args, **kwargs)

    monkeypatch.setattr(Image, "open", insert_file)
    with pytest.raises(SystemExit):
        runpy.run_path(str(SCRIPT))["main"]()
    assert {p.name: p.read_bytes() for p in out.iterdir()} == {"action_001.png": b"unrelated"}


@pytest.mark.parametrize("fmt", ["GIF", "WEBP", "PNG"])
def test_decodes_animated_sources_and_keeps_timing(tmp_path, fmt):
    first, second = (Image.new("RGBA", (4, 4), color) for color in ["red", "blue"])
    frames = [first, second]
    if fmt == "PNG":
        frames.insert(0, Image.new("RGBA", (4, 4), "green"))
    path = tmp_path / ("anim." + fmt.lower())
    frames[0].save(path, format=fmt, save_all=True, append_images=frames[1:], loop=0, lossless=True,
                   duration=[90, 170], default_image=fmt == "PNG")
    spec = example(tmp_path)
    spec["sources"] = [{"file": path.name}]
    spec["actions"] = [{"name": "Cast", "facing": "down_left", "frames": [2, 1]}]
    spec.pop("exclude")
    if fmt == "WEBP":
        assert [f["duration"] for f in run(tmp_path, spec, inspect=True)["frames"]] == [90, 170]
        run(tmp_path, spec, error="loop")
        assert not list((tmp_path / "prepared").iterdir())
        spec["actions"][0]["loop"] = True
    action, = run(tmp_path, spec)["actions"]
    assert action["durations"] == [170, 90] and action["loop"]
    with Image.open(tmp_path / "prepared" / action["file"]) as image:
        assert image.getpixel((0, 0)) == (0, 0, 255, 255)
        assert image.getpixel((4, 0)) == (255, 0, 0, 255)


@pytest.mark.parametrize(("repeats", "expected"), [(0, False), (1, False), (2, True)])
def test_webp_playback_in_merged_actions(tmp_path, repeats, expected):
    spec = example(tmp_path)
    red, blue = (Image.new("RGBA", (4, 4), c) for c in ("red", "blue"))
    red.save(tmp_path / "move.webp", save_all=True, append_images=[blue], duration=[80, 120], loop=repeats)
    spec["sources"].append({"file": "move.webp"})
    action = spec["actions"][1]
    action.pop("loop")
    action.pop("fps")
    action["frames"].extend([8, 7, 8])
    if repeats == 0:
        run(tmp_path, spec, error="Step")
        action["loop"] = False
    entry = run(tmp_path, spec)["actions"][1]
    assert entry["loop"] is expected and entry["durations"][-3:] == [120, 80, 120]


def test_sequence_boxes_trimmed_atlas_and_pack(tmp_path):
    spec = example(tmp_path)
    Image.new("RGBA", (4, 4), "black").save(tmp_path / "still.png")
    atlas = {"frames": {"tile": {"frame": {"x": 4, "y": 0, "w": 1, "h": 1}, "duration": 120,
                                 "spriteSourceSize": {"x": 2, "y": 3}, "sourceSize": {"w": 4, "h": 4}}}}
    (tmp_path / "atlas.json").write_text(json.dumps(atlas))
    pack = {"actions": [{"source_image": "still.png", "frame_count": 1, "frameWidth": 4, "frameHeight": 4}]}
    (tmp_path / "template_manifest.json").write_text(json.dumps(pack))
    spec["sources"] = [{"file": "sheet.png", "boxes": [[8, 0, 4, 4]]}, {"file": "still.png"},
                       {"file": "sheet.png", "atlas": "atlas.json"}, {"file": "template_manifest.json"}]
    spec["actions"] = [{"name": "Turn", "facing": "mixed", "frames": [1, 2, 3, 4]}]
    spec.pop("exclude")
    action, = run(tmp_path, spec)["actions"]
    assert action["durations"] == [143, 143, 120, 143]
    with Image.open(tmp_path / "prepared" / action["file"]) as image:
        assert image.size == (16, 4)
        assert image.getpixel((0, 0)) == (2, 80, 120, 128)
        assert image.getpixel((10, 3)) == (1, 80, 120, 128)
        assert image.getpixel((12, 3)) == (0, 0, 0, 255)


@pytest.mark.parametrize("pack", [False, True])
def test_restore_aligned_action_pack_and_animation_atlas(tmp_path, pack):
    spec = example(tmp_path)
    action = {"durations_ms": [80, 220], "loop": False,
              "motion": {"sourceSize": [6, 5], "origin": [1, 1], "offsets": [[-1, 0], [1, 0]]}}
    if pack:
        with Image.open(tmp_path / "sheet.png") as sheet:
            sheet.crop((0, 0, 8, 4)).save(tmp_path / "strip.png")
        action.update(source_image="strip.png", frameWidth=4, frameHeight=4, frame_count=2)
        (tmp_path / "template_manifest.json").write_text(json.dumps({"actions": [action]}))
        spec["sources"] = [{"file": "template_manifest.json"}]
    else:
        action.update(frames=[{"x": x, "y": 0, "w": 4, "h": 4} for x in (0, 4)])
        (tmp_path / "atlas.json").write_text(json.dumps({"animations": [action]}))
        spec["sources"] = [{"file": "sheet.png", "atlas": "atlas.json"}]
    spec["actions"] = [{"name": "Walk", "facing": "left", "frames": [1, 2]}]
    spec.pop("exclude")
    entry, = run(tmp_path, spec)["actions"]
    assert entry["durations"] == [80, 220] and not entry["loop"]
    with Image.open(tmp_path / "prepared" / entry["file"]) as image:
        assert image.size == (12, 5)
        assert image.getpixel((0, 1)) == (0, 80, 120, 128)
        assert image.getpixel((8, 1)) == (1, 80, 120, 128)


def test_multi_page_inspection_and_explicit_timing(tmp_path):
    spec = example(tmp_path)
    Image.new("RGBA", (65, 1), "red").save(tmp_path / "line.png")
    spec["sources"] = [{"file": "line.png", "cols": 65, "rows": 1}]
    index = run(tmp_path, spec, inspect=True)
    assert index["frames"][-1]["frame"] == 65
    assert index["previews"] == ["preview_001.png", "preview_002.png"]
    spec["actions"] = [{"name": "Leap", "facing": "left", "frames": [64, 65], "durations": [70, 130]}]
    spec["exclude"] = list(range(1, 64))
    entry, = run(tmp_path, spec)["actions"]
    assert entry["durations"] == [70, 130] and entry["fps"] == 10 and entry["loop"]


def test_motion_can_clip_transparent_padding_but_not_visible_pixels(tmp_path):
    spec = example(tmp_path)
    action = {"frames": [{"x": 0, "y": 0, "w": 4, "h": 4}],
              "motion": {"sourceSize": [4, 4], "origin": [-1, 0], "offsets": [[0, 0]]}}
    atlas = tmp_path / "atlas.json"
    spec["sources"] = [{"file": "sheet.png", "atlas": "atlas.json"}]
    spec["actions"] = [{"name": "Jump", "facing": "up", "frames": [1]}]
    spec.pop("exclude")
    atlas.write_text(json.dumps({"animations": [action]}))
    run(tmp_path, spec, error="bounds")
    action["motion"]["origin"] = [1, 1]
    atlas.write_text(json.dumps({"animations": [action]}))
    result = run(tmp_path, spec)
    with Image.open(tmp_path / "prepared" / result["actions"][0]["file"]) as image:
        assert image.getpixel((1, 1)) == (0, 80, 120, 128)


@pytest.mark.parametrize(("change", "message"), [
    (lambda s: s["view_profile"].pop("camera"), "camera"),
    (lambda s: s["view_profile"].pop("mode"), "mode"),
    (lambda s: s["view_profile"].update(camera="custom"), "camera"),
    (lambda s: s["view_profile"].update(mode="custom"), "mode"),
    (lambda s: s["view_profile"].update(camera_note="Low angle"), "view_profile"),
    (lambda s: s["view_profile"].update(cameraNote="Low angle"), "view_profile"),
    (lambda s: s["actions"][0].update(name=" "), "name"),
    (lambda s: s["actions"][0].update(facing="auto"), "facing"),
    (lambda s: s["actions"][0].pop("facing"), "facing"),
    (lambda s: s["actions"][0].update(frames=[0]), "frame"),
    (lambda s: s["actions"][0].update(frames=[1] * 513), "512"),
    (lambda s: s["actions"][0].update(durations=[1, 2]), "duration"),
    (lambda s: s["actions"][0].update(loop="true"), "loop"),
    (lambda s: s["actions"][0].update(fps=0), "fps"),
    (lambda s: s.update(exclude=[1, 6]), "exclude"),
    (lambda s: s.pop("exclude"), "unassigned"),
    (lambda s: s["sources"][0].update(cols=5), "grid"),
    (lambda s: s["sources"][0].update(cols=100000000), "grid"),
    (lambda s: s.update(sources=[{"file": "sheet.png", "boxes": [[11, 0, 2, 2]]}]), "bounds"),
    (lambda s: s["actions"][0].update(frames=[6]) or s.pop("exclude"), "blank"),
])
def test_reviewed_input_required(tmp_path, change, message):
    spec = example(tmp_path)
    change(spec)
    run(tmp_path, spec, error=message)
    assert not (tmp_path / "prepared/manifest.json").exists()


def test_merge_across_sheets_preserves_order_timing_and_bottom_center_alignment(tmp_path):
    spec = example(tmp_path)
    Image.new("RGBA", (1, 2), (255, 0, 0, 128)).save(tmp_path / "still.png")
    pack = {"actions": [{"source_image": "still.png", "frame_count": 1, "frameWidth": 1,
                         "frameHeight": 2, "loop": False}]}
    (tmp_path / "template_manifest.json").write_text(json.dumps(pack))
    atlas = {"animations": [{"frames": [{"x": x, "y": 0, "w": 4, "h": 4} for x in (0, 4)],
                             "durations_ms": [80, 220], "loop": True}]}
    (tmp_path / "atlas.json").write_text(json.dumps(atlas))
    spec["sources"] = [{"file": "template_manifest.json"}, {"file": "sheet.png", "atlas": "atlas.json"}]
    spec["actions"] = [{"name": "Leap", "facing": "up_left", "frames": [1, 3, 2]}]
    spec.pop("exclude")
    entry, = run(tmp_path, spec)["actions"]
    assert entry["facing"] == "up_left" and entry["loop"]
    assert entry["durations"] == [143, 220, 80] and entry["fps"] == 3000 / 443
    with Image.open(tmp_path / "prepared" / entry["file"]) as image:
        assert image.size == (12, 4)
        assert image.crop((0, 0, 4, 4)).getbbox() == (1, 2, 2, 4)
        assert image.getpixel((1, 3)) == (255, 0, 0, 128)
        assert image.getpixel((4, 0)) == (1, 80, 120, 128)
        assert image.getpixel((8, 0)) == (0, 80, 120, 128)


@pytest.mark.parametrize(("width", "copies", "actions"), [(4097, 1, 1), (4096, 3, 1), (4096, 2, 3)])
def test_padded_frame_strip_and_template_limits_before_writing(tmp_path, width, copies, actions):
    spec = example(tmp_path)
    Image.new("RGBA", (width, 1), "blue").save(tmp_path / "wide.png")
    Image.new("RGBA", (1, 1024), "red").save(tmp_path / "tall.png")
    spec["sources"] = [{"file": "wide.png"}, {"file": "tall.png"}]
    spec["actions"] = [{"name": f"Jump_{i}", "facing": "up", "frames": [1, 2] * copies} for i in range(actions)]
    spec.pop("exclude")
    run(tmp_path, spec, error="size limit")
    assert not list((tmp_path / "prepared").iterdir())


def test_reject_pack_traversal(tmp_path):
    pack = {"actions": [{"source_image": "../outside.png", "frame_count": 1, "frameWidth": 4, "frameHeight": 4}]}
    (tmp_path / "template_manifest.json").write_text(json.dumps(pack))
    run(tmp_path, {"sources": [{"file": "template_manifest.json"}]}, inspect=True, error="pack")
