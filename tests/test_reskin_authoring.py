"""Offline checks for custom pixel reskin template authoring."""

import json
import sys
from pathlib import Path
from unittest.mock import Mock, call

import pytest
from PIL import Image

SKILL = Path(__file__).resolve().parents[1] / "skills" / "game-assets"
if str(SKILL) not in sys.path:
    sys.path.insert(0, str(SKILL))

import meowa

BASE = "/api/v2/pixel/character-reskin/custom-templates"
ID = "usr4175_" + "a" * 32
URL = BASE + "/" + ID
ASSET = "strip_" + "b" * 32
PROFILE = {"camera": "side", "mode": "two"}


def test_tutorial_checks_the_account_catalog_before_creation_and_after_publication():
    tutorial = (SKILL / "tutorials/frame-animation/custom-reskin-templates.md").read_text("utf8")
    authoring = tutorial.split("## Generate or append actions")[0]
    assert authoring.index("account whoami --expect-email") < authoring.index("pixel reskin-create")
    commands = [line.split('meowa.py" pixel ')[1].split() for line in authoring.splitlines()
                if 'meowa.py" pixel ' in line]
    start = next(i for i, cmd in enumerate(commands) if cmd[0] == "reskin-create")
    publish = next(i for i, cmd in enumerate(commands) if cmd[0] == "reskin-publish")
    assert start < publish
    assert all("--expect-email" in cmd for cmd in commands if cmd[0] in ("reskin-create", "reskin-save", "reskin-publish"))
    for phase in (commands[:start], commands[publish + 1:]):
        assert any(cmd[0] == "reskin-templates" and "--custom" in cmd for cmd in phase)


def test_template_delivery_is_separate_from_generation_outputs():
    overview = (SKILL / "SKILL.md").read_text("utf8")
    assert "deliver the verified account entry" in overview
    assert "authored `manifest.json` and its PNG strips only" in overview
    assert "templates, masks, internal grids, and manifests are never deliverables" not in overview
    assert "sanitized `final_outputs.json` only on request" in overview


@pytest.fixture(scope="module")
def cli():
    parser = meowa.build_parser()

    def run(client, action, *args):
        flags = [] if action in ("drafts", "create") else ["--template", ID]
        ns = parser.parse_args(["pixel", "reskin-" + action, *flags, *args])
        assert not ns._supports_quote
        return ns.handler(client, ns)

    return run


def test_authoring_routes_and_required_arguments(cli):
    client = Mock()
    client.request_json.return_value = (200, {"template_id": ID})
    for action, path in [("drafts", BASE + "/drafts"), ("template", URL), ("draft", URL + "/draft")]:
        assert cli(client, action) == {"template_id": ID}
        client.request_json.assert_called_with("GET", path, auth_required=True)
    cli(client, "create", "--title", "Hero", "--camera", "side", "--mode", "two")
    client.request_json.assert_called_with("POST", BASE + "/drafts", auth_required=True, json_body={
        "title": "Hero", "view_profile": PROFILE,
    })
    client.request_json.return_value = (200, {"title": "Hero", "revision": 3, "viewProfile": PROFILE})
    cli(client, "publish", "--revision", "3")
    client.request_json.assert_called_with("POST", URL + "/publish", auth_required=True, json_body={"revision": 3})
    cli(client, "delete", "--confirm")
    client.request_json.assert_called_with("DELETE", URL, auth_required=True)
    client.reset_mock()
    for case in [("delete",), ("create", "--title", "Hero"), ("publish",), ("access", "--grant", "a", "--revoke", "b")]:
        with pytest.raises(SystemExit):
            cli(client, *case)
    with pytest.raises(ValueError):
        cli(client, "publish", "--revision", "0")
    for flags in [("--camera", "custom", "--mode", "single"), ("--camera", "side", "--mode", "custom"),
                  ("--camera", "side", "--mode", "single", "--camera-note", "Tilt")]:
        with pytest.raises(SystemExit):
            cli(client, "create", "--title", "Hero", *flags)
    client.request_json.assert_not_called()


def test_legacy_draft_can_be_read_and_corrected_before_publication(cli, tmp_path):
    client = Mock()
    legacy = {"camera": "custom", "mode": "custom", "cameraNote": "Low angle"}
    draft = {"title": "Hero", "revision": 2, "viewProfile": legacy, "actions": []}
    client.request_json.return_value = (200, draft)
    assert cli(client, "draft") == draft
    assert cli(client, "template")["viewProfile"] == legacy
    client.reset_mock()
    with pytest.raises(ValueError, match="view_profile"):
        cli(client, "publish", "--revision", "2")
    client.request_json.assert_called_once_with("GET", URL + "/draft", auth_required=True)
    edit = tmp_path / "edit.json"
    edit.write_text(json.dumps({**draft, "viewProfile": PROFILE}), encoding="utf-8")
    cli(client, "save", "--revision", "2", "--manifest", str(edit))
    client.request_json.assert_called_with("PUT", URL + "/draft", auth_required=True, json_body={
        "revision": 2, "title": "Hero", "view_profile": PROFILE, "actions": [],
    })


def test_publish_checks_revision_and_preserves_conflicts_after_preflight(cli):
    from api.client import MeowaApiError

    client = Mock()
    draft = (200, {"title": "Hero", "revision": 3, "viewProfile": {**PROFILE, "cameraNote": ""}})
    client.request_json.return_value = draft
    with pytest.raises(ValueError, match="revision"):
        cli(client, "publish", "--revision", "2")
    client.request_json.assert_called_once_with("GET", URL + "/draft", auth_required=True)
    client.request_json.side_effect = [draft, MeowaApiError("reskin.draft_changed", status_code=409)]
    with pytest.raises(MeowaApiError) as exc:
        cli(client, "publish", "--revision", "3")
    assert exc.value.status_code == 409
    client.request_json.assert_called_with("POST", URL + "/publish", auth_required=True, json_body={"revision": 3})


def test_target_account_is_checked_privately_before_writing(cli):
    client = Mock(api_base="https://api.meowa.ai")
    client.request_json.return_value = (200, {"user_id": 9, "email": "alice@example.org"})
    parser = meowa.build_parser()
    args = parser.parse_args(["account", "whoami", "--expect-email", "Alice@Example.org"])
    result = args.handler(client, args)
    assert result == {"api_base": client.api_base, "user_id": 9, "email": "a***@example.org"}
    for flags in [("create", "--title", "Hero", "--camera", "side", "--mode", "two"),
                  ("upload", "--file", "unused.png", "--frame-count", "1"),
                  ("save", "--revision", "2", "--manifest", "unused.json"),
                  ("publish", "--revision", "2"), ("delete", "--confirm"),
                  ("access", "--grant", "friend@example.org")]:
        client.reset_mock()
        with pytest.raises(ValueError, match="account") as exc:
            cli(client, *flags, "--expect-email", "alex@example.org")
        assert "alice@" not in str(exc.value) and "alex@" not in str(exc.value)
        client.request_json.assert_called_once_with("GET", "/api/v2/account/me", auth_required=True)
    client.reset_mock()
    client.request_json.side_effect = [client.request_json.return_value,
                                       (200, {"title": "Hero", "revision": 2, "viewProfile": PROFILE}), (200, {})]
    cli(client, "publish", "--revision", "2", "--expect-email", "alice@example.org")
    assert [c.args for c in client.request_json.call_args_list] == [
        ("GET", "/api/v2/account/me"), ("GET", URL + "/draft"), ("POST", URL + "/publish")]
    client.request_json.side_effect = None
    client.request_json.return_value = (200, {"user_id": 9})
    with pytest.raises(ValueError, match="account"):
        cli(client, "publish", "--revision", "2", "--expect-email", "alice@example.org")


def test_loopback_credential_matches_offline_preflight(monkeypatch):
    from api import client

    values = {"MEOWART_API_KEY": "hosted", "DEV_API_KEY": "local"}
    for key in ("MEOWA_API_KEY", *values):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(client, "_read_dotenv_value", lambda key: values.get(key, ""))
    monkeypatch.setattr(meowa, "_read_dotenv_value_stdlib", lambda key: values.get(key, ""))
    for local, source in [(True, ".env:DEV_API_KEY"), (False, ".env:MEOWART_API_KEY")]:
        assert client._resolve_auth_entry(allow_dev_key=local)[1] == source
        assert meowa._describe_auth_source_stdlib(allow_dev_key=local)[0] == source
    monkeypatch.setenv("MEOWA_API_KEY", "explicit")
    assert client._resolve_auth_entry(allow_dev_key=True)[1] == "env:MEOWA_API_KEY"


@pytest.fixture
def prepared(tmp_path):
    folder = tmp_path / "prepared"
    folder.mkdir()
    Image.new("RGBA", (24, 8), "blue").save(folder / "walk.png")
    Image.new("RGBA", (8, 8), "cyan").save(folder / "idle.png")
    path = folder / "manifest.json"
    actions = [
        {"name": "Walk", "facing": "right", "file": "walk.png", "frame_count": 3,
         "durations": [100, 110, 120], "loop": False},
        {"name": "Idle", "facing": "left", "file": "idle.png", "frame_count": 1, "fps": 8},
    ]
    path.write_text(json.dumps({"title": "Hero", "view_profile": PROFILE, "actions": actions}), encoding="utf-8")
    return path


def test_upload_and_batch_import_in_order(cli, prepared):
    client = Mock()
    uploaded = []

    def request(method, path, *, auth_required, **kwargs):
        assert auth_required
        if method == "GET":
            assert path == URL + "/draft"
            return 200, {"revision": 1}
        if method == "POST":
            assert path == URL + "/assets"
            filename, fp, mime = kwargs["files"]["file"]
            assert mime == "image/png" and filename.endswith(".png")
            uploaded.append((fp.read(), kwargs["data"]))
            return 200, {"asset_id": "strip_" + str(len(uploaded)) * 32}
        assert (method, path) == ("PUT", URL + "/draft")
        return 200, {**kwargs["json_body"], "revision": 2}

    client.request_json.side_effect = request
    idle, walk = prepared.parent / "idle.png", prepared.parent / "walk.png"
    assert cli(client, "upload", "--file", str(idle), "--frame-count", "1") == {"asset_id": "strip_" + "1" * 32}
    result = cli(client, "save", "--revision", "1", "--manifest", "@" + str(prepared))
    assert uploaded == [(idle.read_bytes(), {"frame_count": "1"}), (walk.read_bytes(), {"frame_count": "3"}),
                        (idle.read_bytes(), {"frame_count": "1"})]
    expected = json.loads(prepared.read_text(encoding="utf-8"))
    for i, action in enumerate(expected["actions"], 2):
        del action["file"]
        action["asset_id"] = "strip_" + str(i) * 32
    expected["actions"][0]["fps"] = 3000 / 330
    expected["actions"][1]["loop"] = False
    assert client.request_json.call_args.kwargs["json_body"] == {**expected, "revision": 1}
    assert result == {**expected, "revision": 2}
    client.submit_and_run.assert_not_called()


def test_edit_draft_preserves_action_metadata_and_skips_uploads(cli, prepared):
    client = Mock()
    client.request_json.return_value = (200, {"revision": 8})
    action = {"id": "act_" + "c" * 32, "asset_id": ASSET, "name": "Idle", "frameCount": 1,
              "nameSource": "file", "facing": "left", "frameWidth": 8, "frameHeight": 8,
              "anchor": [4, 7], "description": "Existing note", "durations": [115], "fps": 9, "loop": False,
              "motion": {"sourceSize": [8, 8], "origin": [0, 0], "offsets": [[0, 0]]}}
    draft = {"title": "Edit", "template_id": ID, "viewProfile": {**PROFILE, "cameraNote": ""}, "revision": 7, "state": "draft",
             "actions": [{**action, "url": "private-preview"}]}
    prepared.write_text(json.dumps(draft), encoding="utf-8")
    cli(client, "save", "--revision", "7", "--manifest", "@" + str(prepared))
    client.request_json.assert_called_once_with("PUT", URL + "/draft", auth_required=True, json_body={
        "title": "Edit", "view_profile": PROFILE, "revision": 7, "actions": [action],
    })
    with pytest.raises(ValueError):
        cli(client, "save", "--revision", "8", "--manifest", "@" + str(prepared))
    assert client.request_json.call_count == 1


def test_save_uploaded_strips_uses_web_import_defaults(cli, prepared):
    client = Mock()
    client.request_json.return_value = (200, {"revision": 2})
    manifest = json.loads(prepared.read_text(encoding="utf-8"))
    for i, action in enumerate(manifest["actions"]):
        del action["file"]
        for field in ("durations", "fps", "loop", "facing"):
            action.pop(field, None)
        action["asset_id"] = "strip_" + str(i) * 32
    manifest["actions"][1]["facing"] = "auto"
    prepared.write_text(json.dumps(manifest), encoding="utf-8")
    cli(client, "save", "--revision", "1", "--manifest", "@" + str(prepared))
    saved = client.request_json.call_args.kwargs["json_body"]["actions"]
    assert [(a["fps"], a["loop"]) for a in saved] == [(7, True), (7, False)]
    assert [a["facing"] for a in saved] == ["auto", "auto"]
    assert all("description" not in a for a in saved)


@pytest.mark.parametrize("changes", [
    {"name": "  "}, {"facing": None}, {"facing": ""}, {"facing": "unknown"}, {"frame_count": 0},
    {"frame_count": 3}, {"frame_count": True}, {"durations": [80, 90]}, {"file": "../outside.png"},
    {"file": "https://example.com/foo.png"}, {"file": "invalid.png"}, {"file": "blank.png"}, {"asset_id": ASSET},
    {"file": "anim.png"}, {"fps": 0}, {"loop": "true"}, {"id": "invalid"}, {"description": "x" * 1001},
    {"frameCount": 3}, {"frameWidth": 8, "frame_width": 8}, {"frameHeight": 8, "frame_height": 8},
    {"unexpected": "wrong"}, {"nameSource": None}, {"name_source": "unknown"},
    {"nameSource": "file", "name_source": "user"},
])
def test_invalid_last_strip_fails_before_any_network(cli, prepared, changes):
    client = Mock()
    parent = prepared.parent
    (parent / "invalid.png").write_bytes(b"invalid")
    Image.new("RGBA", (8, 8)).save(parent / "blank.png")
    Image.new("RGBA", (8, 8), "red").save(parent / "anim.png", save_all=True,
                                         append_images=[Image.new("RGBA", (8, 8), "blue")])
    (parent.parent / "outside.png").write_bytes((parent / "idle.png").read_bytes())
    manifest = json.loads(prepared.read_text(encoding="utf-8"))
    manifest["actions"][1].update(changes)
    prepared.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError):
        cli(client, "save", "--revision", "1", "--manifest", "@" + str(prepared))
    assert not client.mock_calls


@pytest.mark.parametrize("change", [
    {"revision": 2}, {"template_id": "usr4175_other"}, {"view_profile": {**PROFILE, "camera_note": "x" * 121}},
    {"view_profile": {**PROFILE, "cameraNote": "Tilt"}},
    {"view_profile": {**PROFILE, "camera": "custom"}}, {"view_profile": {**PROFILE, "mode": "custom"}},
    {"viewProfile": {**PROFILE, "mode": "custom"}},
    {"view_profile": {"mode": "single"}}, {"view_profile": {"camera": "side"}}, {"title": " "},
])
def test_validate_manifest_before_upload(cli, prepared, change):
    client = Mock()
    data = json.loads(prepared.read_text(encoding="utf-8"))
    prepared.write_text(json.dumps({**data, **change}), encoding="utf-8")
    with pytest.raises(ValueError):
        cli(client, "save", "--revision", "1", "--manifest", "@" + str(prepared))
    assert not client.mock_calls


def test_interrupted_batch_does_not_save_an_incomplete_list(cli, prepared):
    client = Mock()
    client.request_json.side_effect = [(200, {"revision": 1}), (200, {"asset_id": ASSET}), RuntimeError("interrupted")]
    with pytest.raises(RuntimeError, match="interrupted"):
        cli(client, "save", "--revision", "1", "--manifest", "@" + str(prepared))
    assert [c.args[0] for c in client.request_json.call_args_list] == ["GET", "POST", "POST"]


def test_stale_draft_stops_before_batch_upload(cli, prepared):
    client = Mock()
    client.request_json.return_value = (200, {"revision": 2})
    with pytest.raises(ValueError, match="revision"):
        cli(client, "save", "--revision", "1", "--manifest", "@" + str(prepared))
    client.request_json.assert_called_once_with("GET", URL + "/draft", auth_required=True)


def test_access_changes_preserve_existing_recipients_and_guard_concurrency(cli):
    client = Mock()
    read = call("GET", URL + "/access", auth_required=True)
    old = ["a@example.com", "b@example.com"]
    client.request_json.return_value = (200, {"emails": old})
    assert cli(client, "access") == {"emails": old}
    assert client.request_json.call_args_list == [read]
    for change, requested, new in [
        ("--grant", ["c@example.com", "a@example.com"], old + ["c@example.com"]),
        ("--revoke", ["A@example.com"], ["b@example.com"]),
    ]:
        client.reset_mock()
        cli(client, "access", *(arg for addr in requested for arg in (change, addr)))
        assert client.request_json.call_args_list == [
            read, call("PUT", URL + "/access", auth_required=True, json_body={"emails": new, "expected_emails": old}),
        ]
