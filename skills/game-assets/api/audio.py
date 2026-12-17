"""Audio domain commands: meowa.py audio {sfx-search, sfx-download, sfx-generate, music, music-remix, tts, tts-prompt, voice-clone}."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any
from urllib.parse import quote
import uuid

import requests

from api.client import (
    CliUsageError,
    MeowaApiError,
    MeowaClient,
    SkillUpgradeRequiredError,
    add_common_execution_args,
    build_common_job_fields,
    normalize_language,
)
from api.download import safe_slug

SFX_SYNTH_DIR = Path(__file__).resolve().parent.parent / "sfx"
_SFX_MODEL_FORMATS = frozenset({"ogg", "mp3", "wav"})
_AUDIO_EXTENSIONS = frozenset({".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac", ".opus", ".wma", ".aiff"})
_REMIX_MODES = (
    "auto", "style_remix", "adaptive_pair", "mode_shift", "reharmonize",
    "meter_change", "add_vocals", "remove_vocals", "continuation",
)


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("audio", help="Sound effects (offline synth + cloud model + AI generation), game music, music remix, TTS & voice clone.")
    sp = p.add_subparsers(dest="action", required=True, metavar="<action>")

    # 1. sfx-search (offline local synth + cloud model catalog)
    ss = sp.add_parser("sfx-search", help="Search 405 offline bundled synthesized SFX and official cloud model SFX.")
    ss.add_argument("--q", default="", help="Search keywords.")
    ss.add_argument("--category", default="", help="Filter by category.")
    ss.add_argument("--kind", choices=("all", "synth", "model"), default="all", help="Catalog source (default: all).")
    ss.add_argument("--limit", type=int, default=20, help="Max results (default: 20).")
    ss.add_argument("--offset", type=int, default=0, help="Pagination offset (default: 0).")
    add_common_execution_args(ss, with_job_controls=False)
    ss.set_defaults(handler=_handle_sfx_search)

    # 2. sfx-download (local node render for synth, V2 API for model)
    sd = sp.add_parser("sfx-download", help="Render bundled synth SFX offline (free) or download official model SFX.")
    sd.add_argument("--id", dest="sfx_ids", action="append", required=True, help="SFX ID (repeatable).")
    sd.add_argument("--allow-charge", action=argparse.BooleanOptionalAction, default=False, help="Allow overage credit charge when daily free quota is exhausted (default: false).")
    add_common_execution_args(sd)
    sd.set_defaults(handler=_handle_sfx_download)

    # 3. sfx-generate
    sg = sp.add_parser("sfx-generate", help="Generate AI sound effects, coherent sound packs, or variants.")
    sg.add_argument("--prompt", required=True, help="Sound effect description.")
    sg.add_argument("--duration", type=float, default=2.0, help="Duration seconds: 0.5 or integer 1..10 (default: 2.0).")
    sg.add_argument("--loop", action=argparse.BooleanOptionalAction, default=False, help="Seamless audio loop (default: false).")
    sg.add_argument("--sound-pack", action=argparse.BooleanOptionalAction, default=False, help="Generate a coherent pack (default: false).")
    sg.add_argument("--variants", action=argparse.BooleanOptionalAction, default=False, help="Generate variations (default: false).")
    sg.add_argument("--count", type=int, default=4, help="Count for packs/variants 1..10 (default: 4).")
    sg.add_argument("--language", default="en", help="Prompt language ISO code (default: en).")
    sg.add_argument("--temperature", type=float, default=0.3, help="Variation temperature 0.0..1.0 (default: 0.3).")
    sg.add_argument("--normalize", action=argparse.BooleanOptionalAction, default=True, help="Peak-normalize output audio (default: true).")
    sg.add_argument("--target-peak-db", type=float, default=-3.0, help="Target peak dB (default: -3.0).")
    sg.add_argument("--max-gain-db", type=float, default=36.0, help="Max gain dB (default: 36.0).")
    sg.add_argument("--job-name", default="", help="Optional display label.")
    add_common_execution_args(sg)
    sg.set_defaults(handler=_handle_sfx_generate)

    # 4. music
    mu = sp.add_parser("music", help="Draft game music direction or render full/demo background tracks.")
    mu.add_argument("--prompt", default="", help="Music mood, instruments, gameplay context.")
    mu.add_argument("--ref", action="append", default=[], help="Optional visual/mood reference image paths or V2 asset_ids (repeatable; images only — use `audio music-remix` for audio tracks).")
    mu.add_argument("--mode", choices=("full", "demo", "prompt_only"), default="full", help="Output mode (default: full).")
    add_common_execution_args(mu)
    mu.set_defaults(handler=_handle_music)

    # 5. music-remix
    mr = sp.add_parser("music-remix", help="Remix or adapt an existing music track (3..180s, <=50MB).")
    mr.add_argument("--source", required=True, help="Source audio path or V2 asset_id.")
    mr.add_argument("--prompt", required=True, help="Remix direction (<=1000 chars).")
    mr.add_argument("--mode", choices=_REMIX_MODES, default="style_remix", help="Remix mode (default: style_remix).")
    mr.add_argument("--lyrics", default="", help="Optional lyrics (<=2000 chars).")
    mr.add_argument("--denoise-opening", action=argparse.BooleanOptionalAction, default=True, help="Clean opening noise (default: true).")
    mr.add_argument("--source-duration", type=float, default=None, help="Optional source duration seconds for --quote.")
    add_common_execution_args(mr)
    mr.set_defaults(handler=_handle_music_remix)

    # 6. tts
    tt = sp.add_parser("tts", help="Text-to-speech with natural-language voice description.")
    tt.add_argument("--text", required=True, help="Spoken line text.")
    tt.add_argument("--voice", default="可爱的小女孩，明亮欢快", help="Voice style description.")
    tt.add_argument("--language", default="zh", help="Language ISO code (auto|zh|en|ja|ko|fr|de|es|pt|ru|it; default: zh).")
    tt.add_argument("--optimize-prompt", action=argparse.BooleanOptionalAction, default=False, help="Run free AI punctuation & voice polish first (default: false).")
    add_common_execution_args(tt)
    tt.set_defaults(handler=_handle_tts)

    # 7. tts-prompt
    ttp = sp.add_parser("tts-prompt", help="Free AI polish for TTS punctuation and voice description.")
    ttp.add_argument("--text", required=True, help="Spoken line text.")
    ttp.add_argument("--voice-hint", default="", help="Optional brief voice hint.")
    ttp.add_argument("--language", default="zh", help="Language ISO code (default: zh).")
    ttp.add_argument("--locale", default=None, help="Optional UI locale for voice_description (en|zh-CN|zh-TW|vi|ja).")
    add_common_execution_args(ttp, with_job_controls=False)
    ttp.set_defaults(handler=_handle_tts_prompt)

    # 8. voice-clone
    vc = sp.add_parser("voice-clone", help="Synthesize speech cloning 1..5 reference audio clips.")
    vc.add_argument("--text", required=True, help="Spoken line text.")
    vc.add_argument("--ref", action="append", required=True, help="Reference audio clip path or V2 asset_id (1..5, repeatable).")
    vc.add_argument("--language", default="zh", help="Language ISO code (zh|en|ja|es|ar; default: zh).")
    vc.add_argument("--emotion", default="", help="Optional emotion label.")
    vc.add_argument("--emotion-intensity", type=float, default=0.5, help="Emotion intensity 0.0..1.0 (default: 0.5).")
    add_common_execution_args(vc)
    vc.set_defaults(handler=_handle_voice_clone)


def _load_sfx_synth_catalog() -> list[dict[str, Any]]:
    payload = json.loads((SFX_SYNTH_DIR / "catalog.json").read_text(encoding="utf-8"))
    return [item for item in payload.get("items") or [] if isinstance(item, dict)]


def _public_sfx_item(item: dict[str, Any], kind: str) -> dict[str, Any]:
    return {
        "id": str(item.get("id") or ""),
        "name": str(item.get("name") or ""),
        "tags": [str(tag) for tag in (item.get("tags") or [])],
        "category": str(item.get("category") or ""),
        "format": str(item.get("format") or ""),
        "kind": kind,
    }


def _render_sfx_synth(item: dict[str, Any], target_dir: Path) -> dict[str, Any]:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js 18 or later is required to render synthesized sound effects")
    sfx_id = str(item["id"])
    target_path = target_dir / f"{safe_slug(sfx_id)}.wav"
    completed = subprocess.run(
        [node, str(SFX_SYNTH_DIR / "cli.mjs"), "render", sfx_id, "--out", str(target_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )
    if completed.returncode != 0 or not target_path.is_file():
        raise RuntimeError(f"failed to render sound effect {sfx_id}: {completed.stderr.strip()[:500]}")
    return {**_public_sfx_item(item, "synth"), "path": str(target_path), "charged": 0}


def _handle_sfx_search(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    limit = max(int(args.limit), 1)
    offset = max(int(args.offset), 0)
    query = str(args.q or "").strip()
    category = str(args.category or "").strip()
    terms = query.lower().split()

    synth: list[dict[str, Any]] = []
    if args.kind in {"all", "synth"}:
        for item in _load_sfx_synth_catalog():
            text = " ".join([str(item.get("id")), str(item.get("name")), *map(str, item.get("tags") or [])]).lower()
            if (not category or item.get("category") == category) and all(term in text for term in terms):
                synth.append(item)

    items = [_public_sfx_item(item, "synth") for item in synth[offset : offset + limit]]
    result: dict[str, Any] = {"total": len(synth), "synth_total": len(synth), "model_total": None, "items": items}

    if args.kind in {"all", "model"}:
        remaining = limit - len(items)
        model_offset = max(offset - len(synth), 0)
        model_items: list[dict[str, Any]] = []
        try:
            while True:
                page_limit = min(max(remaining, 1), 200)
                _, model = client.request_json(
                    "GET",
                    "/api/v2/sfx/library",
                    params={"q": query, "category": category, "limit": page_limit, "offset": model_offset},
                    auth_required=False,
                )
                model_total = int(model.get("total") or 0)
                page = (model.get("items") or [])[:remaining]
                model_items.extend(_public_sfx_item(it, "model") for it in page if isinstance(it, dict))
                remaining -= len(page)
                model_offset += len(page)
                if remaining == 0 or len(page) < page_limit or model_offset >= model_total:
                    break
        except SkillUpgradeRequiredError:
            raise
        except (MeowaApiError, requests.RequestException, ValueError):
            result["model_error"] = "model-generated library is unreachable; showing bundled synthesized sounds only"
        else:
            result["model_total"] = model_total
            result["total"] += model_total
            items.extend(model_items)
    return result


def _quote_sfx_download(
    client: MeowaClient,
    wanted: list[str],
    synth: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Read-only quote for `audio sfx-download --quote` — NEVER calls mutating /download POST."""
    synth_ids: list[str] = []
    model_ids: list[str] = []
    for sfx_id in wanted:
        if sfx_id in synth:
            synth_ids.append(sfx_id)
        elif re.fullmatch(r"[a-z0-9_]+/[a-z0-9_]+", sfx_id):
            model_ids.append(sfx_id)
        else:
            raise ValueError(f"unknown sound effect id: {sfx_id}")

    if not model_ids:
        return {
            "operation": "sfx/library/download",
            "currency": "credits",
            "estimated_credits": 0,
            "min_credits": 0,
            "max_credits": 0,
            "settlement": "offline_synth_free",
            "synth_count": len(synth_ids),
            "model_count": 0,
        }

    benefit: dict[str, Any] | None = None
    pricing_params: dict[str, Any] = {"channel": "api"}
    if client.try_ensure_auth() and not client.is_task_token:
        try:
            _, benefit_payload = client.request_json(
                "GET",
                "/api/v2/account/benefits/sfx_library_download",
                auth_required=True,
                is_paid_submission=False,
            )
            if isinstance(benefit_payload, dict):
                benefit = benefit_payload
                if benefit.get("channel") in {"api", "web"}:
                    pricing_params["channel"] = benefit["channel"]
                if isinstance(benefit.get("is_member"), bool):
                    pricing_params["is_member"] = benefit["is_member"]
        except (MeowaApiError, requests.RequestException):
            benefit = None

    pricing = client.quote("sfx/library/download", pricing_params)
    per_item_overage = int(
        pricing.get("max_credits")
        if pricing.get("max_credits") is not None
        else ((benefit or {}).get("overage_credits") or 0)
    )
    if benefit is not None and benefit.get("free_remaining") is not None:
        free_remaining = max(0, int(benefit.get("free_remaining") or 0))
        billable_max = max(0, len(model_ids) - free_remaining)
    else:
        billable_max = len(model_ids)

    batch_max = billable_max * per_item_overage
    out: dict[str, Any] = {
        **pricing,
        "estimated_credits": batch_max,
        "min_credits": 0,
        "max_credits": batch_max,
        "per_item_overage_credits": per_item_overage,
        "synth_count": len(synth_ids),
        "model_count": len(model_ids),
    }
    if benefit is not None:
        out["benefit"] = {
            "channel": benefit.get("channel"),
            "is_member": benefit.get("is_member"),
            "daily_free": benefit.get("daily_free"),
            "used_today": benefit.get("used_today"),
            "free_remaining": benefit.get("free_remaining"),
            "overage_credits": benefit.get("overage_credits"),
            "resets_at": benefit.get("resets_at"),
        }
    return out


def _handle_sfx_download(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    wanted = list(dict.fromkeys(str(s).strip() for s in args.sfx_ids if str(s).strip()))
    if not wanted:
        raise ValueError("at least one --id is required")
    synth = {str(item.get("id")): item for item in _load_sfx_synth_catalog()}
    if getattr(args, "quote", False):
        return _quote_sfx_download(client, wanted, synth)

    target_dir = Path(getattr(args, "output_dir", None) or getattr(args, "out", None) or "./outputs/sfx").expanduser()
    target_dir.mkdir(parents=True, exist_ok=True)
    operation = str(getattr(args, "idempotency_key", None) or "").strip() or uuid.uuid4().hex
    max_credits = getattr(args, "max_credits", None)
    remaining_budget: int | None = int(max_credits) if max_credits is not None else None
    results: list[dict[str, Any]] = []

    for sfx_id in wanted:
        if sfx_id in synth:
            results.append(_render_sfx_synth(synth[sfx_id], target_dir))
            continue
        if not re.fullmatch(r"[a-z0-9_]+/[a-z0-9_]+", sfx_id):
            raise ValueError(f"unknown sound effect id: {sfx_id}")
        item_op_id = hashlib.sha256(f"{operation}\n{sfx_id}".encode("utf-8")).hexdigest()[:40]
        body: dict[str, Any] = {
            "client_operation_id": item_op_id,
            "allow_charge": bool(args.allow_charge),
        }
        if remaining_budget is not None:
            body["max_credits"] = max(0, remaining_budget)
        try:
            _, payload = client.request_json(
                "POST",
                f"/api/v2/sfx/library/{quote(sfx_id, safe='/')}/download",
                json_body=body,
                extra_headers={"Idempotency-Key": item_op_id},
                auth_required=True,
                is_paid_submission=bool(args.allow_charge),
            )
        except MeowaApiError as exc:
            if exc.status_code == 409 and exc.error_code == "benefit_quota_exhausted":
                overage = int(exc.payload.get("overage_credits") or 0)
                raise RuntimeError(
                    f"Today's free library downloads are used up; {sfx_id} costs {overage} credit(s). "
                    f"Ask the user, then rerun with --allow-charge --idempotency-key {operation}"
                ) from exc
            if exc.status_code == 402:
                raise RuntimeError("Credits are insufficient. Recharge to continue.") from exc
            raise

        charged_credits = int(payload.get("charged") or 0)
        if remaining_budget is not None and charged_credits > 0:
            remaining_budget = max(0, remaining_budget - charged_credits)

        audio_format = str(payload.get("format") or "").strip().lower()
        if audio_format not in _SFX_MODEL_FORMATS:
            raise ValueError(f"unsupported sound effect format: {audio_format or 'missing'}")
        target_path = target_dir / f"{safe_slug(sfx_id)}.{audio_format}"
        client.download_public_media([str(payload.get("url") or ""), str(payload.get("url_cn") or "")], target_path)
        results.append(
            {
                "id": sfx_id,
                "name": str(payload.get("name") or ""),
                "format": audio_format,
                "kind": "model",
                "path": str(target_path),
                "charged": int(payload.get("charged") or 0),
                "used_today": payload.get("used_today"),
                "free_remaining": payload.get("free_remaining"),
                "owned": bool(payload.get("owned")),
            }
        )
        if not client.as_json:
            print(f"[INFO] downloaded={target_path}", file=sys.stderr)
    return {"idempotency_key": operation, "count": len(results), "items": results}


def _handle_sfx_generate(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "duration_seconds": args.duration,
        "loop": args.loop,
        "sound_pack": args.sound_pack,
        "variants": args.variants,
        "count": args.count,
        "language": normalize_language(args.language, default="en"),
        "temperature": args.temperature,
        "normalize_volume": args.normalize,
        "target_peak_db": args.target_peak_db,
        "max_gain_db": args.max_gain_db,
    }
    if args.job_name:
        body["job_name"] = args.job_name
    return client.submit_and_run(
        "/api/v2/sfx/generate",
        body,
        args=args,
        operation="sfx/generate",
        slug_seed="sfx",
    )


def _handle_music(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    for ref in args.ref:
        suffix = Path(str(ref or "").strip()).suffix.lower()
        if suffix in _AUDIO_EXTENSIONS:
            raise ValueError(
                f"audio music --ref accepts visual/mood reference images only (got audio file {ref!r}); "
                "use `meowa.py audio music-remix --source ...` to remix an audio track"
            )
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = [] if quote_only else client.ensure_asset_ids(args.ref, kind="image", project_id=project_id)
    audio_generate = args.mode != "prompt_only"
    demo = args.mode == "demo"
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "prompt": args.prompt,
        "reference_asset_ids": ref_ids,
        "audio_generate": audio_generate,
        "demo": demo,
        "mode": args.mode,
    }
    return client.submit_and_run(
        "/api/v2/music/generate",
        body,
        args=args,
        operation="music/generate",
        slug_seed="music",
        allow_empty_outputs=(args.mode == "prompt_only"),
    )


def _handle_music_remix(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    if quote_only:
        duration = args.source_duration
        if duration is None:
            asset_id = client.ensure_asset_id(args.source, kind="audio", project_id=project_id)
            meta = client.get_asset(asset_id)
            duration = meta.get("duration_seconds")
        if duration is None:
            raise ValueError("pass --source-duration (seconds) or a ready audio asset with duration metadata for --quote")
        return client.quote("music/remix", {"duration_seconds": float(duration), "remix_mode": args.mode})

    source_id = client.ensure_asset_id(args.source, kind="audio", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "source_asset_id": source_id,
        "prompt": args.prompt,
        "remix_mode": args.mode,
        "lyrics": args.lyrics,
        "denoise_opening": args.denoise_opening,
    }
    return client.submit_and_run(
        "/api/v2/music/remix",
        body,
        args=args,
        operation="music/remix",
        slug_seed="music-remix",
    )


def _handle_tts(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    idem = str(getattr(args, "idempotency_key", None) or "").strip()
    if args.optimize_prompt and idem and not quote_only:
        raise CliUsageError(
            "--optimize-prompt cannot be combined with --idempotency-key because prompt polishing "
            "is non-deterministic across retries. Run `meowa.py audio tts-prompt` first, then submit "
            "the polished text and voice verbatim with --idempotency-key."
        )
    lang = normalize_language(args.language, default="zh")
    text = args.text
    voice = args.voice
    if args.optimize_prompt and not quote_only:
        _, polished = client.request_json(
            "POST",
            "/api/v2/tts/polish-prompt",
            json_body={"text": text, "voice_hint": voice, "language": lang},
            auth_required=True,
        )
        text = str(polished.get("text") or polished.get("polished_text") or text)
        voice = str(polished.get("voice_description") or polished.get("prompt") or voice)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "text": text,
        "voice_description": voice,
        "language": lang,
    }
    return client.submit_and_run(
        "/api/v2/tts/generate",
        body,
        args=args,
        operation="tts/generate",
        slug_seed="tts",
    )


def _handle_tts_prompt(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    body: dict[str, Any] = {
        "text": args.text,
        "voice_hint": args.voice_hint,
        "language": normalize_language(args.language, default="zh"),
    }
    if getattr(args, "locale", None):
        body["locale"] = str(args.locale).strip()
    _, payload = client.request_json(
        "POST",
        "/api/v2/tts/polish-prompt",
        json_body=body,
        auth_required=True,
    )
    return payload


def _handle_voice_clone(client: MeowaClient, args: argparse.Namespace) -> dict[str, Any]:
    quote_only = bool(getattr(args, "quote", False))
    project_id = getattr(args, "project_id", None)
    ref_ids = ["quote-placeholder"] if quote_only else client.ensure_asset_ids(args.ref, kind="audio", project_id=project_id)
    body: dict[str, Any] = {
        **build_common_job_fields(args),
        "text": args.text,
        "reference_asset_ids": ref_ids,
        "language": normalize_language(args.language, default="zh"),
        "emotion": args.emotion,
        "emotion_intensity": args.emotion_intensity,
    }
    return client.submit_and_run(
        "/api/v2/tts/voice-clone",
        body,
        args=args,
        operation="tts/voice-clone",
        slug_seed="voice-clone",
    )
