# Running and outputs

Apply this module to every `meowa.py` capability.

## Invocation & Global Options

```bash
python3 skills/game-assets/meowa.py --help
python3 skills/game-assets/meowa.py --version
```

Key options available across submission commands:

- `--output-dir DIR` / `--out PATH`: explicit local destination for downloaded final outputs.
- `--quote`: call `POST /api/v2/pricing/estimate` (or `/api/v2/spine/full-reskin/estimate`) and print exact credit cost without submitting or charging.
- `--max-credits N`: send `X-Max-Credits: N`; backend rejects with `409 quote_exceeded` before charging if actual cost exceeds `N`.
- `--idempotency-key KEY`: send `Idempotency-Key` / `client_operation_id` so safe retries return the existing receipt instead of creating a duplicate billable job.
- `--no-wait`: return the HTTP `202` submit receipt (`job_id`, `status`, `poll_url`, `poll_interval_seconds`) immediately without waiting.
- `--json`: emit compact single-line JSON on stdout.
- `--project-id ID` / `--thread-id ID`: optional canvas project/thread attachment.

Use the bundled `meowa.py` and `api/` package as shipped. Never fetch or execute a remote replacement runner.

## Authentication & Account Utilities

Configure `MEOWA_API_KEY` (or `MEOWART_API_KEY`) in the environment or a Git-ignored `.env`. Never paste keys into chat or pass them on the command line.

```bash
python3 skills/game-assets/meowa.py account credits
python3 skills/game-assets/meowa.py account credits-summary
python3 skills/game-assets/meowa.py account free-credits
python3 skills/game-assets/meowa.py account benefit sfx_library_download
python3 skills/game-assets/meowa.py account media-storage-get
python3 skills/game-assets/meowa.py account media-storage-set --media-storage-site auto
python3 skills/game-assets/meowa.py account palettes
```

- `account free-credits` returns eligibility and the browser claim link (`https://meowa.ai/canvas?free_credits=1`); status reads do not grant credits.
- `account media-storage-set` updates the shared web/API regional storage preference (`auto`, `domestic`, `overseas`).

## Assets & Zero-Copy Chaining

Every generation command accepts either a **local file path** (uploaded transparently via `POST /api/v2/assets` with deduplication within one invocation and automatic Spine `202` conversion polling) or an **existing V2 `asset_id`** (`pfile_*`, `asset_*`, `media_*`, `uifile_*`).

To reuse a previous job's final output as the input to a downstream command without downloading and re-uploading:

```bash
python3 skills/game-assets/meowa.py asset-from-output <job_id> --output-key primary
# Or upload explicitly once:
python3 skills/game-assets/meowa.py upload ./sprite.png --kind image
```

## Polling, Waiting, Listing, and Cancellation

Every async V2 job across all domains shares ONE unified job lifecycle:

```bash
python3 skills/game-assets/meowa.py poll <job_id> --output-dir ./outputs/recovered
python3 skills/game-assets/meowa.py wait <job_id> --output-dir ./outputs/recovered
python3 skills/game-assets/meowa.py cancel <job_id>
python3 skills/game-assets/meowa.py jobs --workflow-name image_edit --status success --limit 10
```

- `wait` uses long-polling (`GET /api/v2/jobs/{job_id}/wait?timeout=25`) until a terminal state and downloads declared final outputs.
- If a run times out locally after submission, report the printed `job_id` and recover with `meowa.py wait <job_id>` — never resubmit automatically.

## Account-Authorized Custom Workflows

```bash
python3 skills/game-assets/meowa.py custom-workflow templates
python3 skills/game-assets/meowa.py custom-workflow generate \
  --workflow-id <workflow_id> \
  --template <template_id> \
  --params-json @params.json \
  --upload reference_image=./ref.png \
  --output-dir ./outputs/custom
```

Only templates authorized for the authenticated account are listed and callable.

## Safe Download Contract & Local Outputs

Successful runs create one slug-named directory beneath `--output-dir` containing:

- Validated final deliverables (`image/*`, `audio/*`, `video/*`, or verified `application/zip` for declared Spine / Smart UI Split archives).
- `final_outputs.json` — a strictly sanitized manifest (`job_id`, `status`, `workflow_name`, `outputs[]` with local `path`, `output_key`, `role`, `media_type`, `mime_type`, `rendering_mode`, and optional allowlisted metadata like `bbox` or `sprite_names`).

Security invariants enforced by `api/download.py`:

- Downloads ONLY from V2 `outputs[]` (never traverses raw `result` payloads or intermediate fields).
- Rejects non-HTTPS URLs and non-HTTPS redirects; strips `Authorization` / `X-Dev-Key` on cross-origin redirects; caps redirects at 3 hops.
- Resolves protected Meowa media URLs via `POST /api/v2/media/access` (`version=2`) under normal API keys; under container `mjob_` task tokens, never calls `/api/v2/media/access` and uses inline signed URLs directly.
- Validates `Content-Type` before writing bytes to disk; writes atomically via `.part` staging and cleans up `.part` on failure.
- Refreshes expired signed URLs on HTTP 403 by re-polling the same job (capped at 2 refreshes, verifying refreshed URLs stay HTTPS and in `outputs[]`).
- Never persists raw submission/job/provider JSON, signed URLs, credentials, or internal host paths.

## Version Compatibility

`meowa.py` sends `X-Meowa-Skill-Version` on every request and prints one non-blocking warning on `stderr` if `X-Meowa-Skill-Latest-Version` is newer. On HTTP `426` or version-related failure, update the entire `skills/game-assets/` directory from `Meowa-AI/meowa-skills`, verify `meowa.py --version`, and recover existing jobs with `meowa.py wait <job_id>`.

## Validation Checklist Before Handoff

1. Open every saved deliverable and verify dimensions, format, and transparency.
2. Play audio, GIF, WebP, or video outputs through a complete cycle; check loop seams.
3. Preview pixel art only at integer zoom with nearest-neighbor sampling.
4. Confirm `final_outputs.json` lists only the intended deliverables; hand off the final media files (not `final_outputs.json` unless requested).
