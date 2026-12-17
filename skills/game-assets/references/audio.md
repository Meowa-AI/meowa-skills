# Audio

Use `python3 <skill-dir>/meowa.py audio <action>` for ready-made sound effects (offline synth + cloud model), AI sound effects, game music, music remix, text-to-speech, and voice cloning. Use `--quote` before submitting to check live credit pricing.

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| Search ready-made SFX | `audio sfx-search` | 405 offline bundled synth SFX (free) + cloud model SFX library |
| Download/render SFX | `audio sfx-download` | Renders `synth` locally via Node 18+; downloads `model` via V2 quota (`--quote` supported) |
| Generate AI SFX / pack / variants | `audio sfx-generate` | Single clip, coherent pack, or variants with partial-success refund settlement |
| Draft or render game music | `audio music` | `--mode full\|demo\|prompt_only` (optional visual `--ref` images only) |
| Remix existing music track | `audio music-remix` | 3–180s audio (`≤50 MB`); supports 9 remix modes including `adaptive_pair` |
| Text-to-speech (described voice) | `audio tts` (optional `audio tts-prompt`) | Up to 200 trimmed chars/line; optional `--optimize-prompt` |
| Voice cloning (1–5 audio clips) | `audio voice-clone` | 1–5 reference clips (1–300s joined); optional `--emotion` |

## Ready-Made Sound Library

Search the library before generating common UI/combat/pickup effects:

```bash
# Search offline bundled synth library only (zero network, no API key)
python3 <skill-dir>/meowa.py audio sfx-search --q "button click" --kind synth --limit 20

# Search both offline synth and cloud model libraries (default --kind all queries Meowa API)
python3 <skill-dir>/meowa.py audio sfx-search --q "button click" --limit 20
python3 <skill-dir>/meowa.py audio sfx-download --id pf_click --id ui_click/ui_click_01 --quote
python3 <skill-dir>/meowa.py audio sfx-download \
  --id pf_click --id ui_click/ui_click_01 --output-dir ./outputs/sfx
```

- `synth` items render locally to 44.1 kHz 16-bit WAV via the bundled [SFX Workshop](../sfx/README.md) — free, offline, no API key needed (requires Node.js 18+). Pass `--kind synth` for strictly offline search; default `--kind all` also queries the cloud model library when reachable.
- `model` items use the account's daily free library quota (shared with the website, resets at Asia/Shanghai midnight; check with `meowa.py account benefit sfx_library_download` or `audio sfx-download --quote`). Previously obtained items (`owned: true`) re-download free.
- `sfx-download` never spends credits unless `--allow-charge` is explicitly passed, and tracks remaining `--max-credits` across multi-item batches. When free quota is exhausted, it reports overage cost and prints `--idempotency-key` so retrying after user approval never double-counts. Ready-made `sfx-download` writes files directly and returns `items[].path` (no `final_outputs.json`).

## AI Sound Effects (`audio sfx-generate`)

```bash
# Single SFX (0.5s or integer 1..10s)
python3 <skill-dir>/meowa.py audio sfx-generate \
  --prompt "A short bright crystal pickup chime with a soft magical tail" \
  --duration 2 --output-dir ./outputs/chime

# Coherent pack (--sound-pack and --variants are mutually exclusive)
python3 <skill-dir>/meowa.py audio sfx-generate \
  --prompt "Wooden UI clicks for hover, confirm, cancel, locked, and error states" \
  --sound-pack --count 5 --duration 0.5 --output-dir ./outputs/ui-clicks
```

- Keep gameplay SFX around 1–2 seconds; add `--loop` only when continuous looping is required.
- Options: `--count 1..10` (default `4`), `--language` (default `en`), `--temperature 0.0..1.0` (default `0.3`), `--normalize` (default true) targeting `--target-peak-db -3.0` (`--max-gain-db 36.0`).

## Game Music & Music Remix (`audio music`, `audio music-remix`)

- **Generate music (`--mode full` default, `demo` 30s preview, or `prompt_only` direction draft):**

```bash
python3 <skill-dir>/meowa.py audio music \
  --prompt "Tense clockwork boss theme with driving strings, metallic percussion, and a clear loop point" \
  --mode full --output-dir ./outputs/boss-bgm
```

A 30s `demo` preview cannot be extended into the same full track later; render `--mode full` directly when a full track is needed. Repeat `--ref` for visual mood **images** only (audio files are rejected on `audio music` — use `audio music-remix`).

- **Remix existing music (`audio music-remix`):**

```bash
python3 <skill-dir>/meowa.py audio music-remix \
  --source ./theme.wav \
  --prompt "Transform into an upbeat chiptune battle variation" \
  --mode style_remix --denoise-opening \
  --output-dir ./outputs/theme-remix
```

- Input: 3–180s audio (`≤50 MB`). Pricing tiers split at 90s (`adaptive_pair` delivers 2 tracks at 2× single-track rate; check live cost with `--quote`, passing `--source-duration <seconds>` if quoting a remote asset without probed duration).
- Supported `--mode`: `auto`, `style_remix` (default), `adaptive_pair`, `mode_shift`, `reharmonize`, `meter_change`, `add_vocals`, `remove_vocals`, `continuation`. Optional `--lyrics` (`≤2000` chars), `--denoise-opening` (default true).

## Character Voiceover (TTS) & Voice Cloning (`audio tts`, `audio voice-clone`)

Use TTS and voice cloning for NPC dialogue, story narration, tutorials, combat barks, and UI voice prompts across multilingual game builds:

- **Described voice (`audio tts` — create a new character voice from a persona description):**

```bash
# Optional: polish text & voice direction first (recommended before retrying with --idempotency-key)
python3 <skill-dir>/meowa.py audio tts-prompt \
  --text "Traveler, the ancient ruins ahead are far too dangerous!" \
  --voice-hint "Calm, warm elderly scholar speaking at a measured pace" \
  --language en

# Generate speech clip
python3 <skill-dir>/meowa.py audio tts \
  --text "What a bright morning — let's head out and explore!" \
  --voice "Cheerful young adventurer, bright and energetic" \
  --language en --optimize-prompt \
  --output-dir ./outputs/line-01
```

  - `--text`: up to 200 trimmed characters per job (keep combat barks short and punchy; split long dialogues by sentence so game dialogue boxes advance cleanly).
  - `--language`: ISO code (`auto|zh|en|ja|ko|fr|de|es|pt|ru|it`, default `zh`; full names like `Chinese`/`English` normalize automatically). Billing scales by character count (`en` bills by whitespace-separated word); verify with `--quote`.
  - **Idempotency trap (exit code 2):** `--optimize-prompt` (default false) cannot be combined with `--idempotency-key` because polishing is non-deterministic. To retry safely with polished text, run `meowa.py audio tts-prompt --text "..." --voice-hint "..." --language en` first, then submit the polished text with `--idempotency-key` and without `--optimize-prompt`.

- **Voice cloning (`audio voice-clone` — lock one consistent voice across all of a character's lines):**

```bash
python3 <skill-dir>/meowa.py audio voice-clone \
  --text "Hero, a legendary relic lies hidden inside the cavern ahead." \
  --ref ./voice/line-01.wav --ref ./voice/line-02.mp3 \
  --language en --emotion "determined" --emotion-intensity 0.8 \
  --output-dir ./outputs/clone-01
```

  - **Recommended multi-line character workflow:** generate 1–2 hero anchor lines via `audio tts` (or supply 1–5 clean recorded clips, `mp3|wav|m4a|aac|flac|ogg|opus|webm|mp4`, `≤25 MB` each, 1–300s joined), then use `audio voice-clone` for every subsequent line of that character so timbre stays consistent across scenes while varying `--emotion` and `--emotion-intensity` (`0.0..1.0`, default `0.5`). Supported `--language`: `zh|en|ja|es|ar` (default `zh`).

## Post-Processing & Validation

- Check every exported clip for leading silence, clipping, abrupt tails, and duration.
- For looping tracks/SFX, trim leading silence and cut at zero-crossings to eliminate loop clicks; test playback through at least two cycles.
- For async generation commands (`sfx-generate`, `music`, `music-remix`, `tts`, `voice-clone`), deliver only files listed in `final_outputs.json`; for synchronous `audio sfx-download`, deliver the files returned under `items[].path`.
