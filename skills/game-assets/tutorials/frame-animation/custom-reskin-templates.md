# Custom Pixel Character Templates

Use this workflow to build a reusable action library from sprite sheets, loose frames or clips. By default, a template is complete when it appears in the user's Meowa pixel reskin picker. Prepare strips locally, save a private draft, publish and verify it in the account. Only [generate a character](#generate-or-append-actions) when requested. For a one-off clip edit use [`anim frame-edit`](../../references/frame-animation.md).

Set `SKILL_DIR` to the folder containing `meowa.py`. Work in a separate project folder. The [strip tool](../../references/local-tools.md#reskin-action-strips) needs Pillow and runs offline. [Template commands](../../references/pixel-and-hd-assets.md#authoring-through-the-authenticated-v2-api) use the authenticated account.

## Inspect and group the frames

For generated Meowa moves, [collect approved versions](animation-to-template.md#keep-the-users-selections) first. For any animated grid, [separate simultaneous directions](animation-to-template.md#separate-simultaneous-directions) before running the strip tool.

**Do the grouping and naming for the user.** Start with their original files. Read any supplied frame tags and timing, then inspect the actual poses in order. Keep meaningful names and existing action boundaries where they fit. For unnamed clips or a combined sheet, infer actions from the motion and fill in every name and facing. Ask only about ambiguous boundaries, camera or intent that affect the result.

Check the original sheet dimensions, spacing and repeated poses before choosing a grid. For gutters or uneven layouts, use [frame boxes or atlas metadata](../../references/local-tools.md#reskin-action-strips). For moves spanning sheets, list sources in reading order and select numbered frames in playback order. The tool adds transparent padding to smaller frames, centered horizontally and aligned at the bottom. Check that the pivot stays consistent.

For example, place this `spec.json` next to a four-column, two-row `hero.png`. For an animated clip, omit the grid fields. For loose frames, list each file in playback order.

```json
{"sources":[{"file":"hero.png","cols":4,"rows":2}]}
```

```bash
python3 "$SKILL_DIR/scripts/reskin-strips.py" spec.json --inspect --output-dir ./inspect
```

Open every numbered preview page in `inspect/`. Check frame 1 against the original, then trace each sequence. A row may contain several actions. One action may span rows or files. Include every frame in an action or list unused cells in the top-level `exclude` array. Preserve intentional blanks and repeated poses.

- **Camera** describes the viewpoint of the whole set. Use `side` for a side scroller, `oblique` for an angled overhead view, `top` for straight overhead, `iso` for isometric or `front` for frontal.
- **Mode** describes the directions covered by the set. Use `single`, `two` (left/right), `four` or `eight`. Count actual directions, independently of the number of clips.
- **Action** means one move in one facing. Split at action changes and between directional variants. Keep a continuous turn together with `mixed`. Use the character's on-screen facing even when moving backward. Name each strip in the user's language, such as “Walk right” or “Idle left”. Every frame inherits its strip's name and facing. Avoid placeholder names, `auto` facing and added action descriptions.
- **Playback** follows the approved timing and loop choice. Set `"loop": false` for a one-shot move or `"loop": true` for repeated playback. An animated WebP with a repeat count of zero needs this choice on every action that uses its frames.

Suppose the preview shows a standing pose followed by a three-frame walk in each direction. Replace `spec.json` with the following grouping **only for this observed layout**.

```json
{
  "title": "Forest scout",
  "view_profile": {"camera": "side", "mode": "two"},
  "sources": [{"file": "hero.png", "cols": 4, "rows": 2}],
  "actions": [
    {"name": "Idle right", "facing": "right", "frames": [1]},
    {"name": "Walk right", "facing": "right", "frames": [2, 3, 4], "fps": 8, "loop": true},
    {"name": "Idle left",  "facing": "left",  "frames": [5]},
    {"name": "Walk left",  "facing": "left",  "frames": [6, 7, 8], "fps": 8, "loop": true}
  ]
}
```

```bash
python3 "$SKILL_DIR/scripts/reskin-strips.py" spec.json --output-dir ./prepared
```

Review `prepared/manifest.json` alongside every horizontal PNG at integer zoom. Match each name to the visible motion, including the start, main pose and recovery. Replace file stems, row numbers and generic labels such as “Action_2” with the observed move. Check directions, timing, transparency, contact points, complete silhouettes and loop boundaries. Preserve deliberate holds and offsets. Fix the spec and rebuild in a fresh folder if any check fails.

For a local-only request, deliver the prepared manifest and its referenced PNG strips. Exclude sources, inspection pages and private account data.

## Save and publish

Use the [workspace service and credentials](../../references/running-and-outputs.md#pricing-account-and-custom-palettes) throughout. If the user specifies a service, set `MEOWA_API_BASE` before preflight. If they specify an owner email, set `OWNER_EMAIL` to that address and use `--expect-email` on every write, including retries, edits and access changes. For the current account with no named owner, omit that flag and verify the service and identity with `account whoami`. Stop before uploading if the target is unclear or verification fails. Never share a template as a substitute for signing in as its owner.

```bash
python3 "$SKILL_DIR/meowa.py" check
python3 "$SKILL_DIR/meowa.py" account whoami --expect-email "$OWNER_EMAIL"
python3 "$SKILL_DIR/meowa.py" pixel reskin-drafts
python3 "$SKILL_DIR/meowa.py" pixel reskin-templates --custom
```

For a new template, use the title, camera and mode from the prepared manifest. A similar name alone does not identify an existing template. Resume your own partial work by ID. Only [edit an existing template](#edit-an-existing-template) when requested.

```bash
python3 "$SKILL_DIR/meowa.py" pixel reskin-create --expect-email "$OWNER_EMAIL" --title "Forest scout" --camera side --mode two
```

Set `TEMPLATE_ID` and `REVISION` from the returned `template_id` and numeric `revision`. The save command uploads the local strips and writes the complete ordered action list.

```bash
python3 "$SKILL_DIR/meowa.py" pixel reskin-save --expect-email "$OWNER_EMAIL" --template "$TEMPLATE_ID" \
  --revision "$REVISION" --manifest @prepared/manifest.json
python3 "$SKILL_DIR/meowa.py" pixel reskin-draft --template "$TEMPLATE_ID"
```

Compare the saved view, action order, names, facings and counts with the reviewed strips. Stop and correct any mismatch, placeholder or unintended `auto` direction before publishing. Set `SAVED_REVISION` from the save response. Unless the user requested a draft only, publish that exact revision. This makes the template selectable by its owner and any existing authorized accounts. It grants no new access.

```bash
python3 "$SKILL_DIR/meowa.py" pixel reskin-publish --expect-email "$OWNER_EMAIL" --template "$TEMPLATE_ID" --revision "$SAVED_REVISION"
python3 "$SKILL_DIR/meowa.py" pixel reskin-template --template "$TEMPLATE_ID"
python3 "$SKILL_DIR/meowa.py" pixel reskin-templates --custom
```

For every template, find the same `template_id` and published `template_revision` in the account list. Check the title, view, cover, action labels, directions, frame counts and preview links against the saved draft. The published revision is a string, separate from the numeric draft revision. If a card is missing, recheck the account and draft state before retrying. Keep the existing ID to avoid duplicate drafts. Report the verified titles and action counts and tell the user where to find them in the Pixel Art template reskin picker. Distinguish any local-only or unpublished results.

## Generate or append actions

Use `pixel reskin-templates --custom` to find an authorized published template. Read `TEMPLATE_ID`, `TEMPLATE_REVISION` and the requested `ACTION_ID` from that entry. Select by name and direction. For a new character use one clear full-body image. [Omit `--prompt`](../../references/pixel-and-hd-assets.md#pixel-character-template-reskin-pixel-reskin) unless the user explicitly requests an appearance change. The example requests transparency.

```bash
python3 "$SKILL_DIR/meowa.py" pixel reskin --template "$TEMPLATE_ID" \
  --template-revision "$TEMPLATE_REVISION" --source ./character.png \
  --action-id "$ACTION_ID" --remove-bg standard --quote
```

Show the selected actions, sheet count and `credit_cost`. After approval use the returned `plan_fingerprint` as `PLAN_FINGERPRINT` and the approved credit cap as `APPROVED_LIMIT`.

```bash
python3 "$SKILL_DIR/meowa.py" pixel reskin --template "$TEMPLATE_ID" \
  --template-revision "$TEMPLATE_REVISION" --source ./character.png \
  --action-id "$ACTION_ID" --remove-bg standard \
  --plan-fingerprint "$PLAN_FINGERPRINT" --max-credits "$APPROVED_LIMIT" \
  --output-dir ./outputs/scout
```

For more actions on the same character, use the completed job's `JOB_ID` and select the additional action IDs. Keep the same project and task scope. Run a fresh quote.

```bash
python3 "$SKILL_DIR/meowa.py" pixel reskin --template "$TEMPLATE_ID" \
  --template-revision "$TEMPLATE_REVISION" --source-job-id "$JOB_ID" --reskin-mode actions \
  --action-id "$NEXT_ACTION_ID" --remove-bg standard --quote
```

After approval, replace `--quote` on the append command with the **new** plan fingerprint and credit cap as above. If a submission times out, [recover the job](../../references/running-and-outputs.md) before trying again. Verify each final pose or animation against the requested appearance, action, facing and timing. Deliver only declared final outputs.

## Edit an existing template

Load the owner's editable draft. The published catalog contains a preview of the actions and cannot serve as a save manifest.

```bash
python3 "$SKILL_DIR/meowa.py" pixel reskin-draft --template "$TEMPLATE_ID" --json
```

1. Copy the draft's title, view and **all** ordered actions into an edit manifest. If the draft uses a legacy custom view, choose a supported camera and mode before saving. Omit camera notes and private preview URLs. Keep each existing `id`, `asset_id`, timing and other metadata, including any user-written descriptions. Rename, reorder or remove only as requested.
2. For new moves, prepare additional strips and merge their manifest actions into that list. Put the edit manifest beside the new strips. Leave new IDs unset. To replace the artwork of an existing move, retain its `id`, swap `asset_id` for `file` and check frame counts, timing and alignment against the replacement.
3. Save against the revision you read, check the result, then publish the saved revision if an update is requested. On conflict, fetch the current draft and reapply only the intended edits. If publication times out, inspect draft state and the published item before retrying.

## Manage access or delete

Only the owner can manage access. Read the list with `pixel reskin-access --template "$TEMPLATE_ID"`. For an explicit sharing request add `--grant "$EMAIL"`. For removal add `--revoke "$EMAIL"`. Check the resulting list privately. Grants are immediate, send no invitation and let recipients generate with their own credits.

Delete only on an explicit request for that exact template. Check its ID and affected shares first. `pixel reskin-delete --template "$TEMPLATE_ID" --confirm` removes the draft and published entry and revokes direct shares. Previously generated characters remain.
