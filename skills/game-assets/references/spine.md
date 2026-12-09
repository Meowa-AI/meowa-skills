# Spine 2D characters

Use `meowa.py spine <action>` to generate rigged Spine 2D characters from built-in templates or inspect, edit, replace parts, clean atlases, reskin, and export uploaded Spine ZIP packages (3.6–4.2 stable, 4.3 experimental, ≤ 50 MB; 3.6 binary `.skel` unsupported).

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| List built-in Spine templates | `meowa.py spine templates` | 2-head and 4-head rigged character templates |
| Generate rigged character | `meowa.py spine generate` | 2-head defaults to `image-2.5`; 4-head supports `image-2.5\|nano-banana` |
| Inspect editable parts | `meowa.py spine inspect` | Auto-uploads ZIP and waits for 4.2 conversion if needed |
| Edit 1–40 selected parts | `meowa.py spine part-edit` | Re-renders selected slots/attachments via AI |
| Replace 1 part statically | `meowa.py spine part-replace` | 0 credits (`--remove-bg standard` adds 5 credits) |
| Clean editor helper artifacts | `meowa.py spine atlas-cleanup` | Removes helper frames/labels from atlas |
| Estimate & run full reskin | `meowa.py spine full-reskin-estimate`, `full-reskin` | Quotes eligible parts & exact cost before reskinning |
| Export runtime / project ZIP | `meowa.py spine editor-export-runtime`, `editor-export-project` | Exports Spine `4.2`, `3.8.99` (Cocos), or `3.8.75` (legacy); runtime `--skeleton-format source\|json` |
| Rebind joints / open workbench | `meowa.py spine editor-rebind`, `editor-open` | Programmatic rebind or browser Spine editor URL |

## Built-In Template Generation

```bash
python3 skills/game-assets/meowa.py spine templates
python3 skills/game-assets/meowa.py spine generate \
  --template character_template_2head_celestial_librarian \
  --prompt "A celestial star mage with silver hair and lantern staff" \
  --model image-2.5 --quality detailed --resolution 2K \
  --output-dir ./outputs/spine-mage
```

- 2-head templates default to `image-2.5` (`image-2.5|image-2.6`); `--quality standard|detailed|ultimate` selects the 25/35/55-credit package.
- 4-head `character_template_slim` supports `image-2.5|nano-banana`.

## Uploaded Spine ZIP Editing, Reskin & Export

```bash
# Inspect editable parts
python3 skills/game-assets/meowa.py spine inspect --source ./hero.zip

# Edit 1..40 selected parts
python3 skills/game-assets/meowa.py spine part-edit \
  --source ./hero.zip --selected-parts @parts.json \
  --prompt "Golden dragon pauldrons" --model nano-banana --resolution 1K \
  --output-dir ./outputs/spine-edit

# Direct static replacement of 1 part
python3 skills/game-assets/meowa.py spine part-replace \
  --source ./hero.zip --selected-parts @one_part.json --replacement ./new_sword.png \
  --scale-percent 100 --offset-x-percent 0 --offset-y-percent 0 --rotation-degrees 0 \
  --output-dir ./outputs/spine-replace

# Remove editor helper frames/labels
python3 skills/game-assets/meowa.py spine atlas-cleanup \
  --source ./hero.zip --output-dir ./outputs/spine-clean

# Full reskin (estimate eligible parts & exact cost first)
python3 skills/game-assets/meowa.py spine full-reskin-estimate \
  --source ./hero.zip --model nano-banana --resolution 2K
python3 skills/game-assets/meowa.py spine full-reskin \
  --source ./hero.zip --prompt "Cyberpunk neon ninja" \
  --output-dir ./outputs/spine-reskin

# Export runtime (4.2, 3.8.99 for Cocos, or 3.8.75 legacy; --skeleton-format source|json) or editable project ZIP
python3 skills/game-assets/meowa.py spine editor-export-runtime \
  --source ./hero.zip --export-version 3.8.99 --skeleton-format json --out ./outputs/hero-38.zip
python3 skills/game-assets/meowa.py spine editor-export-project \
  --source ./hero.zip --export-version 4.2 --out ./outputs/hero-proj.zip

# Open full browser Spine workbench
python3 skills/game-assets/meowa.py spine editor-open \
  --project-id <project_id> --node-id <node_id>
```
