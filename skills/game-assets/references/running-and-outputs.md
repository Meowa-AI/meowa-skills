# Running, Account, Jobs, and Output Safety

[SKILL.md](../SKILL.md) Steps 3–4 cover routine execution; read this manual when you need preflight details, job recovery (`poll`/`wait`/`cancel`), zero-copy chaining, account/palette management, custom workflows, or the download-security contract.

## Preflight & Invocation

Run the zero-credit preflight check at the start of a session before online work:

```bash
python3 <skill-dir>/meowa.py check                  # Online: deps + release.json integrity + API + version freshness + API key + credits
python3 <skill-dir>/meowa.py check --offline        # Local-only: deps + release.json integrity (no network/API key)
python3 <skill-dir>/meowa.py check --strict-version # Fails (exit 1) if server reports a newer skill version
python3 <skill-dir>/meowa.py --version
python3 <skill-dir>/meowa.py --help
```

For cloud AIGC workflows, register at [meowa.ai](https://meowa.ai) (**free trial credits included**) and configure `MEOWA_API_KEY` (or `MEOWART_API_KEY`) from [Meowa API Keys](https://meowa.ai/#/api-keys) in the environment or a Git-ignored `.env` file. Never paste keys into chat or pass them on the command line. Free local tools (`scripts/`, `vfx/`, `sfx/`) work offline without registering or setting an API key. Use the bundled `meowa.py` and `api/` package as shipped — never fetch or execute a remote replacement runner.

### Global Execution Options

Available across billable submission commands:

- `--output-dir DIR` / `--out PATH`: explicit local destination for downloaded final outputs.
- `--quote` prints live pricing without submitting or charging. Most jobs use `POST /api/v2/pricing/estimate`. Spine full reskins use `/api/v2/spine/full-reskin/estimate`. [Custom pixel reskins](pixel-and-hd-assets.md#custom-character-actions) require an authenticated action plan and return a `plan_fingerprint`. Unsupported commands fail closed with exit code `2` before any network call. Note the four quote/billing modes:
  1. **Fixed exact quotes** (most image, animation, map, and audio commands).
  2. **Reservation-capped settlement** (`ui smart-split` reserves a max ceiling and settles to actual calls).
  3. **Metered token billing** (`game-designer` returns `estimated_credits: 0`, `max_credits: null` and bills actual LLM tokens with no single-run cap — never interpret `0` as free; see [game-design.md](game-design.md)).
  4. **Media-probe fallback** (when local/remote video duration or frame count cannot be inspected, the quote flags a fallback assumption).
- `--max-credits N`: send `X-Max-Credits: N`; backend rejects with `409 quote_exceeded` before charging if the submission's quoted/reserved cost exceeds `N` (applies to fixed/capped commands and batch `audio sfx-download`; does not cap metered `game-designer` token settlement).
- `--idempotency-key KEY`: send `Idempotency-Key` / `client_operation_id` so safe retries return the existing receipt instead of creating a duplicate billable job. (Note: incompatible with explicit `--optimize-prompt` on `anim v2` and `audio tts`.)
- `--no-wait`: return the HTTP `202` submit receipt (`job_id`, `status`, `poll_url`, `poll_interval_seconds`) immediately without waiting.
- `--wait-timeout SECONDS`: maximum wait duration before timing out (default `900`).
- `--json`: emit compact single-line JSON on stdout.
- `--project-id ID` / `--thread-id ID`: optional canvas project/thread attachment.

## Pricing, Account and Custom Palettes

```bash
# Public pricing catalog & generic operation quote
python3 <skill-dir>/meowa.py pricing
python3 <skill-dir>/meowa.py quote general-image/generate --param model=image-2.5 --param resolution=1K

# Account identity, credits, free-credit browser handoff, daily benefits, storage region
python3 <skill-dir>/meowa.py account whoami [--expect-email EMAIL]
python3 <skill-dir>/meowa.py account credits [--include-summary]
python3 <skill-dir>/meowa.py account credits-summary
python3 <skill-dir>/meowa.py account free-credits
python3 <skill-dir>/meowa.py account benefit sfx_library_download
python3 <skill-dir>/meowa.py account routing
python3 <skill-dir>/meowa.py account media-storage-get
python3 <skill-dir>/meowa.py account media-storage-set --media-storage-site auto|domestic|overseas

# Custom account color palettes
python3 <skill-dir>/meowa.py account palettes
python3 <skill-dir>/meowa.py account palette-create --name "Forest" --color "#1b4332" --color "#52b788"
python3 <skill-dir>/meowa.py account palette-pin --palette-key <key> --pinned
python3 <skill-dir>/meowa.py account palette-delete <palette_id>
```

- `account whoami` reads `GET /api/v2/account/me` with user credentials and prints the API base, user ID and masked email. `--expect-email EMAIL` checks the full address locally, ignoring case. Stop on mismatch or failed verification. Task tokens cannot identify an owner.
- Use the workspace's API base for every command, including `check`. For a specified local service, set `MEOWA_API_BASE` in the process or pass `--api-base URL`. Explicit environment keys take priority over `.env`. Only loopback services can use a development key, which takes priority over a hosted key in the same `.env`.
- `account free-credits` returns eligibility and the browser claim link (`https://meowa.ai/canvas?free_credits=1`); status reads do not grant credits.
- `account routing` inspects `GET /api/v2/account/routing` (`country_code`, `preference`, `effective_route`, `api_host`). `meowa.py` automatically discovers and caches the effective route for 10 minutes per API key digest (`domestic` via `https://api-cn.meowa.ai` with 60s circuit-breaker fallback to `https://api.meowa.ai`, plus domestic OSS signed downloads via `POST /api/v2/media/access`).
- `account media-storage-set` updates the shared web/Skill regional routing and storage preference (`auto`, `domestic`, `overseas`), immediately refreshes the local route cache, and resets any circuit-breaker state. If an overseas VPN/proxy makes `auto` resolve to `overseas` in mainland China, set `--media-storage-site domestic` (or `NO_PROXY=meowa.ai,meowjito.com,aliyuncs.com`).

## Assets & Zero-Copy Chaining

Every generation command accepts either a **local file path** (uploaded transparently via `POST /api/v2/assets` with deduplication within one invocation and automatic Spine `202` conversion polling) or an **existing V2 `asset_id`** (`pfile_*`, `asset_*`, `media_*`, `uifile_*`, `spimp_*`).

Reuse a completed job's final output as a downstream input without downloading and re-uploading:

```bash
# Exact declared output_key or zero-based index into outputs[]
python3 <skill-dir>/meowa.py asset-from-output <job_id> --output-key output:1
python3 <skill-dir>/meowa.py asset-from-output <job_id> --output-index 1

# Or upload explicitly once:
python3 <skill-dir>/meowa.py upload ./sprite.png --kind image
```

Copy the selected file's exact `output_key` from `final_outputs.json`. Without either option the CLI uses the literal key `primary` if present, then falls back to a unique output with `role=primary`. Ambiguous selections require an explicit key or index.

## Polling, Waiting, Listing, and Cancellation

Every async V2 job across all domains shares one unified lifecycle:

```bash
python3 <skill-dir>/meowa.py poll <job_id> --output-dir ./outputs/recovered
python3 <skill-dir>/meowa.py wait <job_id> --output-dir ./outputs/recovered
python3 <skill-dir>/meowa.py cancel <job_id>
python3 <skill-dir>/meowa.py jobs --workflow-name image_edit --status success --limit 10
```

- `wait` uses long-polling (`GET /api/v2/jobs/{job_id}/wait?timeout=25`) until a terminal state and downloads declared final outputs (pass `--no-download` to inspect status only).
- If a run times out locally after submission, report the printed `job_id` and recover with `meowa.py wait <job_id>` — **never** resubmit automatically.
- Use the complete job ID. To recover a second copy, pass a new `--output-dir`. To reuse the second declared output as an asset, pass `asset-from-output <job_id> --output-index 1` or its exact `--output-key`.

## Account-Authorized Custom Workflows

For a user-made pixel character action library, use [custom reskin templates](pixel-and-hd-assets.md#custom-character-actions) instead.

```bash
python3 <skill-dir>/meowa.py custom-workflow templates
python3 <skill-dir>/meowa.py custom-workflow generate \
  --workflow-id <workflow_id> \
  --template <template_id> \
  --params-json @params.json \
  --upload reference_image=./ref.png \
  --output-dir ./outputs/custom
```

Only templates authorized for the authenticated account are listed and callable. `--quote` requires authentication for custom workflows.

## Safe Download Contract & Local Outputs

Each job directory under `--output-dir` starts with the full `job_id` (`<job_id>-<name>`). It contains:

- Validated final deliverables (`image/*`, `audio/*`, `video/*`, or verified `application/zip` for declared Spine / Smart UI Split archives).
- `final_outputs.json` — a strictly sanitized manifest (`job_id`, `status`, `workflow_name`, `outputs[]` with local `path`, `output_key`, `role`, `media_type`, `mime_type`, `rendering_mode`, and optional allowlisted metadata such as `bbox` or `sprite_names`).

Use the current command's exit status and returned `outputs[].path` values. A retry may reuse a directory when the manifest and all listed files match byte for byte. Otherwise it saves the batch in a separate directory with the same full job ID prefix. Local edits and earlier manifests stay untouched. If a download fails or is interrupted, check any earlier manifest against its files before reuse. A prior manifest cannot confirm the latest attempt.

Security invariants enforced by `api/download.py`:

- Downloads **only** from declared V2 `outputs[]` (never traverses raw `result` payloads or intermediate fields).
- Rejects non-HTTPS URLs, ambiguous URL authorities, unauthorized download origins, and non-HTTPS redirects; strips `Authorization` / `X-Dev-Key` on cross-origin redirects; caps redirects at 3 hops without draining redirect bodies.
- Resolves protected Meowa media URLs via `POST /api/v2/media/access` (`version=2`) under normal API keys; under container `mjob_` task tokens, never calls `/api/v2/media/access` and uses inline signed URLs directly.
- Validates `Content-Type` (and ZIP structure/CRC/size limits for archives) before writing bytes to disk; writes atomically via staged temp files and cleans up on failure.
- Refreshes expired signed URLs on HTTP 403 by re-polling the exact same canonical `job_id` (capped at 2 refreshes, preserving integrity checks).
- Never persists raw submission/job/provider JSON, signed URLs, credentials, or internal host paths.

### Reskin delivery

For `pixel_character_reskin`, count delivered moves by distinct `outputs[].action_id` (`action_ids` with `--no-download`). Exclude covers and appearance anchors. Ambiguous action keys cause a partial delivery. The CLI preserves the server's `status` and exits 1 on `partial_success: true`, even when `status` is `success`. Report `missing_action_ids` when available, including missing base actions, compare with the requested moves and pause for the user's decision before reusing a subset. Never resubmit automatically.

## Version Freshness & Updates

`meowa.py` sends `X-Meowa-Skill-Name` and `X-Meowa-Skill-Version` on every request. When a newer Skill release exists, the server returns `X-Meowa-Skill-Latest-Version` as a non-blocking warning header (surfaced explicitly in `meowa.py check` as `version.up_to_date: false` and printed once on `stderr`). Update the **complete** `skills/game-assets/` directory from `Meowa-AI/meowa-skills`, run `meowa.py check` to verify `release.json` integrity, and recover any in-flight jobs with `meowa.py wait <job_id>`.

## Validation Checklist Before Handoff

1. Open every saved deliverable and verify dimensions, format, and transparency.
2. Play audio, GIF, WebP, or video outputs through a complete cycle; check loop seams.
3. Preview pixel art only at integer zoom with nearest-neighbor sampling; preview HD art with smooth sampling.
4. For jobs, confirm `final_outputs.json` lists only the intended media. Share the sanitized file only on request. For [authored templates](../tutorials/frame-animation/custom-reskin-templates.md), verify the account entry or the requested local package separately.
