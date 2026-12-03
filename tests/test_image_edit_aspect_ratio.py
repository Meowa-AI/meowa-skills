"""Offline CLI -> V2 JSON request regressions; never submit a real generation job."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import sys

import pytest
import requests

SKILL_DIR = Path(__file__).resolve().parents[1] / "skills/game-assets"
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))

RATIOS = ["auto", "1:1", "3:4", "4:3", "9:16", "16:9"]
MODELS = {
    "nano-banana": "nano-banana",
    "image-2": "image-2.5",
    "image-2.5": "image-2.5",
    "image-2.6": "image-2.6",
}


@pytest.fixture
def runner(monkeypatch, tmp_path):
    def forbid_network(*args, **kwargs):
        pytest.fail("Real network and paid requests are forbidden in this regression")

    monkeypatch.setattr(socket.socket, "connect", forbid_network)
    monkeypatch.setattr(socket.socket, "connect_ex", forbid_network)
    monkeypatch.setattr(socket, "create_connection", forbid_network)
    monkeypatch.setattr(requests.sessions.Session, "send", forbid_network)
    monkeypatch.chdir(tmp_path)
    import meowa
    from api import client as api_client

    api_client.clear_paid_submission_hook()
    api_client.clear_output_dir_hook()
    return meowa


def cli(tmp_path: Path, model: str, mode: str, ratio: str | None) -> list[str]:
    source = tmp_path / "source.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\noffline reference")
    args = [
        "tools",
        "edit",
        "--source",
        str(source),
        "--prompt",
        "Replace the shield",
        "--model",
        model,
        "--style-mode",
        mode,
        "--no-wait",
        "--output-dir",
        str(tmp_path / "output"),
    ]
    if ratio is not None:
        args += ["--aspect-ratio", ratio]
    return args


@pytest.mark.parametrize("mode", ["pixel", "hd"])
@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("ratio", [None, *RATIOS])
def test_cli_to_actual_v2_json_request(runner, monkeypatch, tmp_path, mode, model, ratio):
    argv = cli(tmp_path, model, mode, ratio)
    expected = ratio or "auto"
    assert runner.build_parser().parse_args(argv).aspect_ratio == expected
    captured: list[requests.PreparedRequest] = []

    def capture_send(session, request, **kwargs):
        captured.append(request)
        response = requests.Response()
        response.headers["Content-Type"] = "application/json"
        if request.url.endswith("/api/v2/assets"):
            response.status_code = 200
            response._content = b'{"asset_id":"pfile_offline_1","status":"ready"}'
        elif request.url.endswith("/api/v2/tools/image-edit"):
            response.status_code = 202
            response._content = b'{"job_id":"offline-job","status":"queued","workflow_name":"image_edit"}'
        else:
            pytest.fail(f"Unexpected request URL: {request.url}")
        return response

    monkeypatch.setattr(requests.sessions.Session, "send", capture_send)
    monkeypatch.setenv("MEOWA_API_KEY", "offline-placeholder")
    assert runner.main(argv) == 0
    assert len(captured) == 2

    upload_req, submit_req = captured
    assert upload_req.method == "POST"
    assert upload_req.url == "https://api.meowa.ai/api/v2/assets"
    assert upload_req.headers.get("X-Meowa-Skill-Version") == runner.MEOWA_CLI_VERSION

    assert submit_req.method == "POST"
    assert submit_req.url == "https://api.meowa.ai/api/v2/tools/image-edit"
    body = json.loads(submit_req.body.decode("utf-8"))
    assert body["source_asset_id"] == "pfile_offline_1"
    assert body["aspect_ratio"] == expected
    assert body["model"] == MODELS[model]
    assert body["style_mode"] == mode


@pytest.mark.parametrize("ratio", ["3:5", "square", "", "AUTO"])
def test_invalid_ratio_rejected_before_auth_or_submission(runner, monkeypatch, tmp_path, ratio):
    from api.client import MeowaClient

    def forbid_auth(self):
        pytest.fail("Invalid input must fail before authentication")

    monkeypatch.setattr(MeowaClient, "ensure_auth", forbid_auth)
    with pytest.raises(SystemExit) as error:
        runner.main(cli(tmp_path, "image-2.5", "hd", ratio))
    assert error.value.code == 2


def test_contract_and_help_expose_ratio(runner):
    parser = runner.build_parser()
    top_subs = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    tools_parser = top_subs.choices["tools"]
    tools_subs = next(a for a in tools_parser._actions if isinstance(a, argparse._SubParsersAction))
    edit_parser = tools_subs.choices["edit"]
    action = next(a for a in edit_parser._actions if "--aspect-ratio" in a.option_strings)

    contract = json.loads((SKILL_DIR / "web_parameter_contract.json").read_text(encoding="utf-8"))
    ratio_contract = contract["features"]["image_edit"]["parameters"]["aspect_ratio"]
    assert contract["features"]["image_edit"]["command"] == "tools edit"
    assert contract["features"]["image_edit"]["endpoint"] == "/api/v2/tools/image-edit"
    assert action.default == ratio_contract["default"] == "auto"
    assert set(action.choices) == set(ratio_contract["choices"]) == set(RATIOS)
    assert ratio_contract["request_field"] == "aspect_ratio"
    assert "--aspect-ratio" in edit_parser.format_help()


def test_packaged_release_integrity(runner):
    manifest = json.loads((SKILL_DIR / "release.json").read_text(encoding="utf-8"))
    assert manifest["version"] == runner.MEOWA_CLI_VERSION
    assert manifest["artifact_policy_version"] == runner.ARTIFACT_POLICY_VERSION == 2
    assert manifest["runner"] == "meowa.py"
    files_map = manifest["files"]
    assert isinstance(files_map, dict) and len(files_map) > 10
    assert "meowa.py" in files_map

    excluded_dirs = {".claude", "__pycache__", ".pytest_cache"}
    excluded_names = {"release.json", ".DS_Store"}
    expected_files: dict[str, str] = {}
    for path in sorted(SKILL_DIR.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(SKILL_DIR)
        if rel.name in excluded_names or any(part in excluded_dirs for part in rel.parts):
            continue
        expected_files[rel.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()

    assert files_map == expected_files


def test_general_image_legacy_model_option_uses_image2_5(runner, monkeypatch):
    from api.client import MeowaClient

    captured: list[tuple[str, str, dict]] = []

    def fake_request_json(self, method, path, *, json_body=None, **kwargs):
        captured.append((method, path, json_body))
        return 202, {"job_id": "offline-job", "status": "queued"}

    monkeypatch.setattr(MeowaClient, "request_json", fake_request_json)
    rc = runner.main([
        "image",
        "generate",
        "--prompt",
        "Draw a shield",
        "--model=image-2",
        "--remove-bg",
        "standard",
        "--no-wait",
        "--json",
    ])
    assert rc == 0
    assert len(captured) == 1
    method, path, body = captured[0]
    assert method == "POST"
    assert path == "/api/v2/general-image/generate"
    assert body["model"] == "image-2.5"
    assert body["remove_bg_method"] == "standard"
