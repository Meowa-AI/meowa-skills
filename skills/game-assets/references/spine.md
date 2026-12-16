# Spine 2D Characters

Use `python3 <skill-dir>/meowa.py spine <action>` to generate rigged Spine 2D characters from built-in templates or inspect, edit, replace parts, clean atlases, reskin, rebind, and export uploaded Spine ZIP packages (Spine 3.6–4.2 stable, 4.3 experimental, `≤50 MB`; 3.6 binary `.skel` unsupported). Use `--quote` (or `full-reskin-estimate`) before submitting paid jobs.

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| List built-in Spine templates | `spine templates` | 2-head and 4-head rigged character templates |
| Generate rigged character | `spine generate` | Supports `--weapon`, `--hair`, `--outfit`, and up to 1 `--ref` |
| Inspect editable parts | `spine inspect` | Auto-uploads ZIP and waits for 4.2 conversion if needed |
| Edit 1–40 selected parts | `spine part-edit` | Re-renders selected slots/attachments via AI (up to 1 `--ref`) |
| Replace 1 part statically | `spine part-replace` | Non-AI placement (`--remove-bg none\|standard`) |
| Clean editor helper artifacts | `spine atlas-cleanup` | Removes helper frames/labels from atlas (non-billable; no `--quote`) |
| Estimate & run full reskin | `spine full-reskin-estimate`, `spine full-reskin` | Quotes eligible parts & exact cost before reskinning (up to 1 `--ref`) |
| Export runtime / project ZIP | `spine editor-export-runtime`, `spine editor-export-project` | Exports Spine `4.2`, `3.8.99` (Cocos), or `3.8.75` (legacy); runtime `--skeleton-format source\|json` |
| Rebind joints / open workbench | `spine editor-rebind`, `spine editor-open` | Programmatic joint rebinding or browser Spine workbench URL |

## Built-In Template Generation (`spine generate`)

Always discover templates first unless the user already specified one:

```bash
python3 <skill-dir>/meowa.py spine templates
python3 <skill-dir>/meowa.py spine generate \
  --template character_template_2head_celestial_librarian \
  --prompt "A celestial star mage with silver hair and lantern staff" \
  --model image-2.5 --quality detailed --resolution 2K \
  --weapon auto --hair long_hair --outfit long_skirt \
  --output-dir ./outputs/spine-mage
```

- **Models:** 2-head templates default to `image-2.5` (`image-2.5|image-2.6`); 4-head `character_template_slim` supports `image-2.5|nano-banana`.
- **Defaults & options:** `--quality detailed` (`standard|detailed|ultimate`), `--resolution 2K` (`1K|2K|4K`), `--weapon auto|yes|no`, `--hair auto|short_hair|long_hair|twin_tail|single_ponytail`, `--outfit auto|pants|short_skirt|long_skirt`, optional `--ref` (at most 1 image). Check exact cost with `--quote`.

## Uploaded Spine ZIP Editing, Reskin & Export

```bash
# Inspect editable parts
python3 <skill-dir>/meowa.py spine inspect --source ./hero.zip

# Edit 1..40 selected parts (JSON array of [{page, name, index}]; extra geometry fields from inspect are stripped automatically)
python3 <skill-dir>/meowa.py spine part-edit \
  --source ./hero.zip --selected-parts @parts.json \
  --prompt "Golden dragon pauldrons" --model nano-banana --resolution 1K --quality standard \
  --output-dir ./outputs/spine-edit

# Direct static replacement of 1 part
python3 <skill-dir>/meowa.py spine part-replace \
  --source ./hero.zip --selected-parts @one_part.json --replacement ./new_sword.png \
  --scale-percent 100 --offset-x-percent 0 --offset-y-percent 0 --rotation-degrees 0 \
  --remove-bg none --output-dir ./outputs/spine-replace

# Remove editor helper frames/labels
python3 <skill-dir>/meowa.py spine atlas-cleanup \
  --source ./hero.zip --output-dir ./outputs/spine-clean

# Full reskin (estimate eligible parts & exact cost first; `full-reskin --quote` also routes to this estimator)
python3 <skill-dir>/meowa.py spine full-reskin-estimate \
  --source ./hero.zip --model nano-banana --resolution 2K
python3 <skill-dir>/meowa.py spine full-reskin \
  --source ./hero.zip --prompt "Cyberpunk neon ninja" \
  --output-dir ./outputs/spine-reskin

# Export runtime (4.2, 3.8.99 for Cocos, or 3.8.75 legacy; --skeleton-format source|json) or editable project ZIP
python3 <skill-dir>/meowa.py spine editor-export-runtime \
  --source ./hero.zip --export-version 3.8.99 --skeleton-format json --out ./outputs/hero-38.zip
python3 <skill-dir>/meowa.py spine editor-export-project \
  --source ./hero.zip --export-version 4.2 --out ./outputs/hero-proj.zip

# Rebind skeleton joints programmatically (requires revision IDs & joint target map)
python3 <skill-dir>/meowa.py spine editor-rebind \
  --source ./hero.zip --source-revision <rev> --editor-revision <rev> --origin-revision <rev> \
  --target-node-id <node_id> --joint-targets @joints.json --output-dir ./outputs/spine-rebind

# Construct browser workbench URL (offline, no auth)
python3 <skill-dir>/meowa.py spine editor-open \
  --project-id <project_id> --node-id <node_id>
```

- `spine part-edit` and `spine full-reskin` support `--model nano-banana|image-2.5`, `--resolution 1K|2K`, `--quality standard|detailed|ultimate`, optional `--skin-name`, `--display-name`, and at most 1 `--ref`.
