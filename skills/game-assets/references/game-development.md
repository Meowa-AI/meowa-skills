# Game Development Workbench

Develop TypeScript + Three.js games in an isolated remote workspace (developer-only beta, matching `/develop/game-development`). Authenticate with your Meowa account API key. Ordinary accounts receive `enabled: false` and project actions return 404.

## Commands

Run with `python3 <skill-dir>/meowa.py game-dev <action>` (note: `--quote` is not supported on `game-dev` commands):

| Website Action | CLI Command | Product Inputs |
|---|---|---|
| Entry availability | `game-dev capabilities` | None |
| Create game | `game-dev create --prompt "Make an island fishing game"` | Prompt `1–8000` chars (`initial_prompt`); title derives from first 40 chars |
| List my games | `game-dev list [--q ...] [--limit 24] [--offset 0]` | `--limit` `1–24`, `--offset` `≥0`, `--q` `≤512` chars |
| Open workbench | `game-dev open --project-id ID` | None |
| Read activity and state | `game-dev read --project-id ID [--after 0]` | Replay cursor `--after` (default `0`) |
| Start development | `game-dev run --project-id ID --prompt "..." [--request-id ID]` | Prompt `1–8000` chars (also accepts `--idempotency-key`, `16..64` alnum/hyphen chars) |
| Stop task | `game-dev cancel --project-id ID --turn-id TURN` | Turn ID |
| Private live preview | `game-dev preview --project-id ID` | Short-lived private URL |
| Export saved source ZIP | `game-dev export --project-id ID [--output-dir DIR]` | Downloads validated `game-source-*.zip` |
| Read build & publication | `game-dev publication --project-id ID` | None |
| Publish saved build | `game-dev publish --project-id ID --build-id BUILD --revision REV --generation GEN` | Explicit public release only on user request |
| Withdraw public game | `game-dev unpublish --project-id ID --revision REV --generation GEN` | Explicit withdrawal |
| List imported images | `game-dev assets --project-id ID` | None |
| Import image asset | `game-dev import-asset --project-id ID (--source FILE_OR_ASSET_ID \| --source-url URL)` | Accepts V2 `asset_id`, local PNG/JPEG/GIF/WebP upload, or owned `source_url` |

## Operating Rules

- **Import limits:** Final PNG/JPEG/GIF/WebP only; max 8 MiB per file, 64 files and 16 MiB per project. Deduplicated by content and available on the next development turn.
- **Create → Open → Run:** Creating saves the idea without starting a turn. `execution_ready` indicates the service accepts turns even while `environment_state` is `idle`. Reuse `--project-id` on uncertain `create` retries and `--request-id` (or `--idempotency-key`, never two different values) on uncertain `run` retries.
- **Activity replay:** `read --after N` resumes from `next_cursor` (default `0`). If `generation` changes, discard old events and read from `0`.
- **Source export safety:** `game-dev export` streams from `POST /api/v2/game-dev/projects/{id}/source`, verifies `application/zip`, `ZIP_STORED`, size limits (`≤32 MiB` total / `8 MiB` per file / `2000` files), strict file allowlist (`package.json`, `src/`, `public/`, etc., rejecting hidden/private files and ZIP-slip), and publishes atomically without overwriting existing files.
- **Static build assets:** List public runtime assets in `game-assets.json` (e.g. `{"files":["coin.png"]}` for `public/coin.png`). Verification order: **typecheck (`tsc --noEmit`) → build → gameplay**.
- **Explicit publishing only:** Never publish automatically after development. Read `publication`, review the candidate, and pass its `build_id`, `revision`, and `generation` unchanged to `publish` only when the user explicitly requests public access. On HTTP 409, re-read `publication` instead of auto-retrying.
