"""Owner authoring and shared catalog commands for pixel character reskin templates."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from api.client import _MAX_UPLOAD_BYTES_BY_KIND, MeowaClient, add_common_execution_args, verified_account

_ROOT = "/api/v2/pixel/character-reskin/custom-templates"
_CAMERAS = ("side", "oblique", "top", "iso", "front")
_MODES = ("single", "two", "four", "eight")
_FACINGS = ("auto", "mixed", "left", "right", "up", "down", "up_left", "down_left", "up_right", "down_right")
_ACTION_FIELDS = {
    "id", "file", "asset_id", "name", "name_source", "nameSource", "description", "facing", "url",
    "frame_count", "frameCount", "frame_width", "frameWidth", "frame_height", "frameHeight",
    "durations", "fps", "loop", "anchor", "motion",
}


def register_authoring(sp: argparse._SubParsersAction) -> None:
    def command(name, help_text):
        p = sp.add_parser("reskin-" + name, help=help_text)
        if name not in ("drafts", "create"):
            p.add_argument("--template", required=True, help="Custom template ID.")
        if name in ("save", "publish"):
            p.add_argument("--revision", type=int, required=True, help="Latest numeric draft revision.")
        if name in ("create", "upload", "save", "publish", "access", "delete"):
            p.add_argument("--expect-email", help="Verify the owner account before any upload or change.")
        add_common_execution_args(p, with_job_controls=False)
        p.set_defaults(handler=_handle)
        return p

    command("drafts", "List your custom character template drafts.")
    command("draft", "Read your editable draft, revision and ordered actions.")
    command("template", "Inspect a published custom template and its available actions.")

    create = command("create", "Create a private draft with a camera and direction count.")
    create.add_argument("--title", required=True, help="Template name (1–120 characters).")
    create.add_argument("--camera", choices=_CAMERAS, required=True, help="Camera perspective.")
    create.add_argument("--mode", choices=_MODES, required=True, help="Direction count.")

    upload = command("upload", "Upload one horizontal action strip to a draft.")
    upload.add_argument("--file", required=True, help="Single-action PNG strip.")
    upload.add_argument("--frame-count", required=True, type=int, help="Number of equal-width frames (1–512).")

    save = command("save", "Replace the draft's full action list and upload any local strips.")
    save.add_argument("--manifest", required=True, help="@manifest.json with title, view_profile and named, directed actions.")
    command("publish", "Publish or update a custom template from its saved draft.")

    access = command("access", "Read the sharing list or update access for registered accounts.")
    change = access.add_mutually_exclusive_group()
    change.add_argument("--grant", action="append", metavar="EMAIL", help="Grant access immediately (repeatable).")
    change.add_argument("--revoke", action="append", metavar="EMAIL", help="Revoke access immediately (repeatable).")

    delete = command("delete", "Delete your template and revoke shared access.")
    delete.add_argument("--confirm", required=True, action="store_true", help="Confirm deletion of this template.")


def _header(title: Any, profile: Any) -> dict:
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
        raise ValueError("Template title must have 1–120 characters")
    # Draft responses include an empty legacy cameraNote even for standard views.
    if (not isinstance(profile, dict) or profile.get("camera") not in _CAMERAS or profile.get("mode") not in _MODES
            or set(profile) - {"camera", "mode", "cameraNote"} or profile.get("cameraNote", "") != ""):
        raise ValueError("Save a supported view_profile with only camera and mode. See pixel reskin-create --help.")
    return {"title": title.strip(), "view_profile": {"camera": profile["camera"], "mode": profile["mode"]}}


def _current_draft(client: MeowaClient, url: str, revision: int) -> dict:
    _, draft = client.request_json("GET", url + "/draft", auth_required=True)
    if draft.get("revision") != revision:
        raise ValueError("Draft revision changed. Reload with reskin-draft before continuing.")
    return draft


def _handle(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    action = args.action
    if getattr(args, "expect_email", None) is not None:
        verified_account(client, args.expect_email)
    if action == "reskin-drafts":
        return client.request_json("GET", _ROOT + "/drafts", auth_required=True)[1]
    if action == "reskin-create":
        body = _header(args.title, {"camera": args.camera, "mode": args.mode})
        return client.request_json("POST", _ROOT + "/drafts", json_body=body, auth_required=True)[1]
    if not re.fullmatch(r"usr4175_[a-zA-Z0-9_-]+", args.template):
        raise ValueError("Expected a custom --template ID from reskin-drafts or reskin-templates --custom")
    url = f"{_ROOT}/{args.template}"
    if action in ("reskin-template", "reskin-draft"):
        path = url if action == "reskin-template" else url + "/draft"
        return client.request_json("GET", path, auth_required=True)[1]
    if action == "reskin-delete":
        return client.request_json("DELETE", url, auth_required=True)[1]
    if action == "reskin-access":
        return _access(client, url + "/access", args)
    if action == "reskin-upload":
        path = Path(args.file).expanduser()
        _check_strip(path, args.frame_count)
        return _upload(client, url, path, args.frame_count)
    if not 1 <= args.revision <= 2_147_483_647:
        raise ValueError("Expected a positive draft --revision up to 2147483647")
    if action == "reskin-publish":
        draft = _current_draft(client, url, args.revision)
        _header(draft.get("title"), draft.get("viewProfile"))
        return client.request_json("POST", url + "/publish", json_body={"revision": args.revision}, auth_required=True)[1]
    return _save(client, url, args)


def _access(client: MeowaClient, url: str, args: argparse.Namespace) -> dict[str, Any]:
    _, current = client.request_json("GET", url, auth_required=True)
    if not (args.grant or args.revoke):
        return current
    emails = current.get("emails")
    if not isinstance(emails, list) or not all(isinstance(value, str) for value in emails):
        raise ValueError("Could not read the current access list")
    requested = {value.strip().lower() for value in args.grant or args.revoke}
    updated = set(emails) | requested if args.grant else set(emails) - requested
    if updated == set(emails):
        return current
    body = {"expected_emails": emails, "emails": sorted(updated)}
    return client.request_json("PUT", url, auth_required=True, json_body=body)[1]


def _check_strip(path: Path, count: int) -> int:
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError("Install Pillow to validate action strips") from exc

    if type(count) is not int or not 1 <= count <= 512:
        raise ValueError("Each strip requires a frame count from 1 to 512")
    if not path.is_file() or path.stat().st_size > _MAX_UPLOAD_BYTES_BY_KIND["image"]:
        raise ValueError(f"Missing or oversized action strip: {path.name}")
    try:
        with Image.open(path, formats=["PNG"]) as image:
            w, h = image.size
            if (image.n_frames != 1 or w % count or max(w, h) > 32767 or w * h > 16_777_216
                    or w * h // count > 4_194_304 or (count > 1 and max(w // count, h) > 16383)):
                raise ValueError(f"Expected one horizontal PNG strip with {count} equal frames: {path.name}")
            if not image.convert("RGBA").getbbox():
                raise ValueError(f"Empty action strip: {path.name}")
            return w * h
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(f"Invalid PNG action strip: {path.name}") from exc


def _upload(client: MeowaClient, url: str, path: Path, count: int) -> dict[str, Any]:
    with path.open("rb") as stream:
        return client.request_json(
            "POST", url + "/assets", auth_required=True, data={"frame_count": str(count)},
            files={"file": ("frames.png", stream, "image/png")},
        )[1]


def _prepare_action(action: dict, number: int) -> int:
    if not isinstance(action, dict) or not isinstance(action.get("name"), str) or not 1 <= len(action["name"].strip()) <= 120:
        raise ValueError(f"Action {number} needs a name (1–120 characters)")
    action["name"] = action["name"].strip()
    action.pop("url", None)  # Draft responses also carry a private preview URL.
    aliases = (("frame_count", "frameCount"), ("frame_width", "frameWidth"),
               ("frame_height", "frameHeight"), ("name_source", "nameSource"))
    if set(action) - _ACTION_FIELDS or any(a in action and b in action for a, b in aliases):
        raise ValueError(f"Unexpected or duplicate fields in action {number}")
    if action.get("name_source", action.get("nameSource", "user")) not in ("user", "file", "auto"):
        raise ValueError(f"Invalid name source for action {number}")
    if action.get("id") is not None and not re.fullmatch(r"act_[0-9a-f]{32}", str(action["id"])):
        raise ValueError(f"Invalid action ID for action {number}")
    description = action.get("description", "")
    if not isinstance(description, str) or len(description) > 1000:
        raise ValueError(f"Invalid description for action {number}")
    if action.setdefault("facing", "auto") not in _FACINGS:
        raise ValueError(f"Invalid facing for action {number}")
    if ("file" in action) == ("asset_id" in action):
        raise ValueError(f"Action {number} requires exactly one file or asset_id")
    if "asset_id" in action and not re.fullmatch(r"strip_[0-9a-f]{32}", str(action["asset_id"])):
        raise ValueError(f"Invalid uploaded strip ID for action {number}")
    count = action.get("frame_count", action.get("frameCount"))
    if type(count) is not int or not 1 <= count <= 512:
        raise ValueError(f"Action {number} needs frame_count from 1 to 512")
    durations = action.get("durations")
    if durations is not None and (not isinstance(durations, list) or len(durations) != count
                                  or any(type(ms) is not int or not 1 <= ms <= 16_777_215 for ms in durations)
                                  or sum(durations) > 2_147_483_647):
        raise ValueError(f"Action {number} needs one positive integer duration in milliseconds per frame")
    fps = action.setdefault("fps", 1000 * count / sum(durations) if durations else 7)
    loop = action.setdefault("loop", count > 1)
    minimum = 1000 / 16_777_215 if durations else 0.01
    if type(fps) not in (int, float) or not minimum <= fps <= 1000 or type(loop) is not bool:
        raise ValueError(f"Invalid fps or loop for action {number}")
    return count


def _save(client: MeowaClient, url: str, args: argparse.Namespace) -> dict[str, Any]:
    path = Path(args.manifest.removeprefix("@")).expanduser().resolve()
    manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError("Expected a draft manifest object")
    if manifest.get("template_id", args.template) != args.template or manifest.get("revision", args.revision) != args.revision:
        raise ValueError("Manifest template or revision differs from --template or --revision")
    if "view_profile" in manifest and "viewProfile" in manifest:
        raise ValueError("Provide only one view_profile")
    profile = manifest.get("view_profile", manifest.get("viewProfile"))
    header = _header(manifest.get("title"), profile)
    actions = manifest.get("actions")
    if not isinstance(actions, list) or len(actions) > 256:
        raise ValueError("Expected an ordered list of up to 256 actions")
    body = {"revision": args.revision, **header, "actions": actions}

    # Validate the whole batch before uploading. Only local strips relative to this manifest are allowed.
    uploads = []
    frames = pixels = 0
    for number, action in enumerate(actions, 1):
        count = _prepare_action(action, number)
        frames += count
        if "file" in action:
            name = action.pop("file")
            if not isinstance(name, str) or ":" in name or Path(name).anchor or ".." in Path(name).parts:
                raise ValueError(f"Action {number} requires a relative PNG path")
            strip = (path.parent / name).resolve()
            if not strip.is_relative_to(path.parent) or strip.suffix.lower() != ".png":
                raise ValueError(f"Action {number} must use a PNG within the manifest directory")
            pixels += _check_strip(strip, count)
            uploads.append((action, strip, count))
        if frames > 8192 or pixels > 48_000_000:
            raise ValueError("Template exceeds 8192 frames or 48 million pixels")

    if uploads:
        _current_draft(client, url, args.revision)
        for action, strip, count in uploads:
            asset_id = _upload(client, url, strip, count).get("asset_id")
            if not asset_id:
                raise ValueError(f"Missing strip ID after upload: {strip.name}")
            action["asset_id"] = asset_id
    return client.request_json("PUT", url + "/draft", auth_required=True, json_body=body)[1]
