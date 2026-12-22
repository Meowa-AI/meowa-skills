# Turn approved Meowa animations into a pixel action template

Use this when the user wants to reuse generated moves on other characters. Collect their chosen clips, publish a custom pixel template and apply it to a new character if requested. For unreviewed external sheets or loose frames, start with [template authoring](custom-reskin-templates.md). For a single clip edit, use [`anim frame-edit`](../../references/frame-animation.md#animated-frame-editing-anim-frame-edit).

## Collect and review the moves

1. List requested moves and facings. Honor existing user selections without asking again. For missing moves, [choose `anim skeleton`, `anim v2` or `anim omni-ref`](../../references/capability-routing.md#b-choosing-a-character-animation-route-recommended-priority) and [produce clips](animation-production.md) at the approved camera and pixel scale. [Quote before spending and recover interrupted jobs by ID](../../references/running-and-outputs.md).
2. Use declared final media from each job's `final_outputs.json`. Check alpha to distinguish cutout and background variants. Save edits and retries as separate versions. Check [anchors across moves](animation-alignment.md) before final review.
3. Show playable previews labeled by move, facing and version. Ask the user to pick or request changes for unresolved moves, then wait for their response. Revise only the requested moves within budget. Show any changed artwork, timing or framing for fresh approval.

## Keep the user's selections

Maintain a private `action-review.json` in the project folder. Save before pausing, update after each decision and read on resume. For each candidate and facing, record the exact file shown (project-relative), optional zero-based `cell` in row/column order, actual per-frame `durations` in milliseconds and intended `loop`. Omit job fields for local sources. Keep this record out of uploads and deliverables. Never store credentials, URLs or raw responses.

Copy the full job ID and the selected file's exact `output_key` from `final_outputs.json`. A file with `role=primary` can have the key `output:0`. In this example the user chose version 2 of the right-facing cast, even though version 3 exists.

```json
[
  {"name":"Cast","facing":"right","version":1,"status":"rejected","job_id":"job_a","output_key":"output:0","file":"cast-v1.webp","cell":[0,1],"durations":[80,120,80],"loop":false},
  {"name":"Cast","facing":"right","version":2,"status":"approved","job_id":"job_b","output_key":"output:0","file":"cast-v2.webp","cell":[0,1],"durations":[80,160,100],"loop":false},
  {"name":"Cast","facing":"right","version":3,"status":"pending","job_id":"job_c","output_key":"output:0","file":"cast-v3.webp","cell":[0,1],"durations":[90,140,80],"loop":false}
]
```

**Only the user can approve a version.** Start candidates as `pending`. Mark declined versions `rejected` and replaced selections `superseded`. Before preparing or uploading strips, require exactly one `approved` version per requested move and facing. Verify the files still match. Recover missing originals by job ID and output key. Pause for unresolved selections unless the user explicitly wants a subset. Never substitute the newest file or silently drop an action.

## Separate simultaneous directions

Pass a single-view animated clip directly to [the strip tool](../../references/local-tools.md#reskin-action-strips). For an animated grid, split it locally first. `reskin-strips.py` accepts grid cuts only on still images.

- Inspect playback to distinguish simultaneous cells from one character turning. Standard Meowa skeleton `4dir` uses a 2×2 grid (`S E / N W`). `8dir` uses 3×3 (`NW N NE / W empty E / SW S SE`). Verify the visible poses and boundaries, especially for custom layouts. Use the character's facing even when moving backward.
- Use Pillow to decode each full RGBA frame in playback order. Read its duration after loading. Crop the same integer rectangle for each selected cell at every time step. Save ordered lossless PNGs per move and facing. Preserve scale, padding, pivot, alpha, holds and intentional blank frames. Skip only unused cells. Never resize or trim each pose separately.
- Preview each sequence against its source cell. Check frame order, timing, silhouettes, clipping and drift. A 16-frame four-way walk yields four 16-frame strips. Keep a continuous turn together as `mixed`.

## Build and reuse the template

Build `spec.json` from the approved rows only. For the example above, the top-right cell of `cast-v2.webp` yields three PNGs. Use the actual camera and the number of selected directions. Carry the approved `durations` and `loop` explicitly, even for animated inputs. Use `"loop": false` for a one-shot move and `"loop": true` to repeat. A `non_loop` generation can still produce a WebP with an infinite repeat count. The packer requires the playback choice for any action using frames from such a file.

```json
{
  "title":"Forest mage",
  "view_profile":{"camera":"oblique","mode":"single"},
  "sources":[{"file":"cast-v2/01.png"},{"file":"cast-v2/02.png"},{"file":"cast-v2/03.png"}],
  "actions":[{"name":"Cast","facing":"right","frames":[1,2,3],"durations":[80,160,100],"loop":false}]
}
```

Follow [strip preparation](custom-reskin-templates.md#inspect-and-group-the-frames) with this spec. Check the strips against the approved clips, then [verify the account, save, publish and read back](custom-reskin-templates.md#save-and-publish). Respect local-only or draft-only requests. Keep the verified `template_id` and `template_revision` for reuse.

When requested, [run `pixel reskin`](custom-reskin-templates.md#generate-or-append-actions) with the published revision, chosen action IDs and the new character's `--source` image. Use `--source-job-id` only to continue a previous reskin of the same character. Quote separately and obtain spending approval before submitting.

Before making another template from the reskin, match each selected file's `action_id` to a requested move. Exclude covers and appearance anchors. On [partial delivery](../../references/running-and-outputs.md#reskin-delivery), report missing moves and wait for explicit approval to use a subset.
