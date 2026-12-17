# Game Designer

Use the persistent Game Designer Agent (`python3 <skill-dir>/meowa.py game-designer <action>`) for game concepts, mechanics, systems, balance, progression, content planning, research, critique, and persisted Markdown design documents. Do not use an image-generation command merely to answer a planning question.

## Recommended Scope and Session Length

Use the Game Designer primarily for early- to mid-stage prototype design: shaping the game concept, defining core gameplay, and developing key systems. Aim to keep each session within 50 user–Agent exchanges; avoid extending a single conversation into hundreds of rounds. This is a usage recommendation, not a service-enforced limit.

Once the overall design has taken shape, export the design documents and continue iterating on them locally. Long-running sessions accumulate conversation history and can cause documents to balloon. Built-in context compression helps, but does not eliminate the resulting increases in latency and cost or the decline in design quality. Guide users toward a local document handoff as the design stabilizes.

## Commands

| Action | Command | Purpose |
|---|---|---|
| Check monthly allowance | `game-designer allowance` | View remaining monthly free token/credit allowance |
| Check active run | `game-designer active-run [--project-id ID]` | Inspect whether a run is currently executing |
| Start / continue / answer `ask_user` | `game-designer run` | Supports `--quote`, `--no-wait`, `--quality quick\|standard\|thorough`, `--budget-cap 50\|100\|200\|500`, `--language`, `--context-doc`, `--auto-execute-tools`, `--confirm-paid-tools`, `--supersede` |
| Replace message & re-run | `game-designer replace --project-id ID --message-id MSG --prompt "..."` | Edit a prior user message and rerun from that point |
| Read event stream | `game-designer events <job_id> [--after-seq 0] [--limit 200]` | Cursor-paginated run events |
| Browse / read / edit docs | `docs-tree`, `docs-get`, `docs-put`, `docs-versions` | Read persisted Markdown docs, view revisions, or update with optimistic locking (`--base-revision` + `--content-file`) |
| Industry report refs | `game-designer report-refs --project-id ID` | List attached industry research references |
| Cancel / delete project | `game-designer cancel <job_id>`, `project-delete --project-id ID` | Gracefully cancel a run or delete an owner-authorized project |

```bash
# Check monthly free allowance
python3 <skill-dir>/meowa.py game-designer allowance

# Start a design run (--no-wait returns project_id, thread_id, run_id, and accepted_message_id immediately)
python3 <skill-dir>/meowa.py game-designer run \
  --prompt "Design a 2-player co-op pixel-art dungeon crawler; define the core loop and differentiators first" \
  --language en --quality standard --no-wait

# Continue the same project/thread (omit --language/--quality/--budget-cap to preserve thread settings)
python3 <skill-dir>/meowa.py game-designer run \
  --project-id <project_id> --thread-id <thread_id> \
  --prompt "Detail the combat resource loop and answer the open questions from the previous round" --no-wait

# Answer an ask_user prompt
python3 <skill-dir>/meowa.py game-designer run \
  --project-id <project_id> --thread-id <thread_id> \
  --kind ask_user_submission --selected-option <option_id> --free-text "..." --no-wait

# Inspect, update, or version-check persisted design docs
python3 <skill-dir>/meowa.py game-designer events <job_id> --after-seq 0
python3 <skill-dir>/meowa.py game-designer active-run --project-id <project_id>
python3 <skill-dir>/meowa.py game-designer docs-tree --project-id <project_id>
python3 <skill-dir>/meowa.py game-designer docs-get --project-id <project_id> --path <doc_path>
python3 <skill-dir>/meowa.py game-designer docs-put --project-id <project_id> --path <doc_path> --base-revision <rev> --content-file ./edited.md
python3 <skill-dir>/meowa.py game-designer docs-versions --project-id <project_id> --path <doc_path>
python3 <skill-dir>/meowa.py game-designer report-refs --project-id <project_id>
python3 <skill-dir>/meowa.py game-designer cancel <job_id>
```

If local waiting is interrupted, recover the paid task without resubmitting it:

```bash
python3 <skill-dir>/meowa.py wait <job_id> --output-dir ./meowa-output
```

## Billing

- The monthly free Game Designer allowance follows the paid, unexpired monthly or annual subscription tier (past-due and unpaid subscriptions have no membership) and is shared across all projects: Free 1,000,000 tokens (60 credits); Newcomer Special and Starter 2,000,000 (120); Creator 5,000,000 (300); Adventurer 10,000,000 (600); Archmage 25,000,000 (1,500). One-time credit packs do not change the tier. The allowance resets each UTC calendar month.
- There is no initial credit reservation and no per-run maximum charge.
- After the monthly allowance, usage is charged incrementally after each planning-model call: uncached input is 20 credits per million tokens, cached input is 2 per million, and output including reasoning is 120 per million. The cumulative per-job amount is rounded up to whole credits.
- Before accepting a message and before each later planning round, the service applies the remaining monthly allowance, then checks the current balance against the uncovered estimate. A call proceeds only when that amount is covered.
- A server-side task failure fully refunds this run's planning-model token charges and restores its monthly allowance use. The final billing summary reports paid and free settlement separately.
- Completed model calls remain charged when the user cancels a task or when the run stops because the balance cannot cover another planning round; calls that never start are not charged.
- Asset, image, audio, video, web-research, or other paid tools are priced separately under their existing capability rules. The Agent token charge does not include them.

The output manifest reports only provider-neutral token counts and credit settlement. It does not store raw Agent events, provider responses, internal URLs, prompts, signed links, or debug metadata.

## Working Rules

- Give the Agent the product goal, audience, platform, constraints, references, and decision to make. Avoid prescribing a document outline unless the structure itself is required.
- Omit `--language`, `--quality`, `--budget-cap`, `--auto-execute-tools`, and `--confirm-paid-tools` on follow-up turns unless you intentionally want to change the thread's saved settings.
- Treat an `ask_user` result as a real design question. Present it to the user, then continue the same project and thread with `--kind ask_user_submission` (and `--selected-option` / `--free-text`).
- Read the persisted Markdown files (`docs-tree` / `docs-get`) before summarizing the result. Distinguish confirmed decisions from proposals and open questions.
- Use a new thread when the design direction is unrelated; reuse the existing thread for iterative refinement.
- Do not resubmit a job merely because local polling timed out. Recover it with `meowa.py wait <job_id>` or `game-designer events <job_id>` (timeout output preserves `project_id`, `thread_id`, `run_id`, and `accepted_message_id`).
