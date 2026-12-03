# Audio

Use this module for ready-made sound effects (offline synth + cloud model), AI sound effects, game music, music remix, text-to-speech, and voice cloning.

## Capability Summary

| Capability | Command | Notes |
|---|---|---|
| Search ready-made SFX | `meowa.py audio sfx-search` | 405 offline bundled synth SFX (free) + cloud model SFX library |
| Download/render SFX | `meowa.py audio sfx-download` | Renders `synth` locally via Node 18+; downloads `model` via V2 quota |
| Generate AI SFX / pack / variants | `meowa.py audio sfx-generate` | 2 credits/sec; supports partial-success refund settlement |
| Draft or render game music | `meowa.py audio music` | `--mode full\|demo\|prompt_only` |
| Remix existing music track | `meowa.py audio music-remix` | 3–180s audio (≤ 50 MB); ≤90s 10 cr, >90–180s 15 cr (`adaptive_pair` 2×) |
| Text-to-speech (described voice) | `meowa.py audio tts` (optional `audio tts-prompt`) | Up to 200 chars/line; `--optimize-prompt` for free AI polish |
| Voice cloning (1–5 audio clips) | `meowa.py audio voice-clone` | 1–5 reference clips (1–300s joined); optional `--emotion` |

## Ready-Made Sound Library

Search the library before generating common UI/combat/pickup effects:

```bash
python3 skills/game-assets/meowa.py audio sfx-search --q "按钮 点击" --limit 20
python3 skills/game-assets/meowa.py audio sfx-download \
  --id pf_click \
  --id ui_click/ui_click_01 \
  --output-dir ./outputs/sfx
```

- `synth` items render locally to WAV using the bundled [SFX Workshop](../sfx/README.md) — free, offline, no API key needed (requires Node.js 18+).
- `model` items use the account's daily free library quota (shared with the website, resets at Asia/Shanghai midnight; check status with `meowa.py account benefit sfx_library_download`). Previously obtained items (`owned: true`) re-download free.
- `sfx-download` never spends credits unless `--allow-charge` is explicitly passed. If free quota is exhausted, it reports the overage cost and prints `--idempotency-key` so retrying after user approval never double-counts.

## AI Sound Effects (`meowa.py audio sfx-generate`)

```bash
# Single SFX (0.5s or integer 1..10s)
python3 skills/game-assets/meowa.py audio sfx-generate \
  --prompt "A short bright crystal pickup chime with a soft magical tail" \
  --duration 2 --output-dir ./outputs/chime

# Coherent pack (--sound-pack and --variants are mutually exclusive)
python3 skills/game-assets/meowa.py audio sfx-generate \
  --prompt "Wooden UI clicks for hover, confirm, cancel, locked, and error states" \
  --sound-pack --count 5 --duration 0.5 --output-dir ./outputs/ui-clicks
```

- Keep gameplay SFX around 1–2 seconds; add `--loop` only when continuous looping is required.
- `--normalize` (default true) normalizes output to `--target-peak-db -3.0` (`--max-gain-db 36.0`).

## Game Music & Music Remix

- **Generate music (`--mode full` default, `demo` 30s preview, or `prompt_only` direction draft):**

```bash
python3 skills/game-assets/meowa.py audio music \
  --prompt "Tense clockwork boss theme with driving strings, metallic percussion, and a clear loop point" \
  --mode full --output-dir ./outputs/boss-bgm
```

A 30s `demo` preview cannot be extended into the same 3-minute track later; render `--mode full` directly when a full track is needed. Repeat `--ref` for visual mood references.

- **Remix existing music (`meowa.py audio music-remix`):**

```bash
python3 skills/game-assets/meowa.py audio music-remix \
  --source ./theme.wav \
  --prompt "Transform into an upbeat chiptune battle variation" \
  --mode style_remix \
  --denoise-opening \
  --output-dir ./outputs/theme-remix
```

Supported `--mode` values: `auto`, `style_remix` (default), `adaptive_pair` (2× credits, dual-track output), `mode_shift`, `reharmonize`, `meter_change`, `add_vocals`, `remove_vocals`, `continuation`. Optional `--lyrics` (≤ 2000 chars).

## Speech (TTS) & Voice Cloning

- **Described voice (`meowa.py audio tts`):**

```bash
python3 skills/game-assets/meowa.py audio tts \
  --text "今天天气真不错，我们一起出去玩吧！" \
  --voice "可爱的小女孩，明亮欢快" \
  --language zh \
  --optimize-prompt \
  --output-dir ./outputs/line-01
```

- `--text`: up to 200 trimmed characters per job.
- `--language`: ISO code (`auto|zh|en|ja|ko|fr|de|es|pt|ru|it`, default `zh`; full names like `Chinese`/`English` are normalized automatically).
- `--optimize-prompt` (default false) runs `POST /api/v2/tts/polish-prompt` (free) to polish punctuation and expand brief voice hints before synthesis. Or run `meowa.py audio tts-prompt` directly to review before speaking.
- Billing: 1 credit per 10 characters (2-credit minimum); English (`en`) bills per whitespace-separated word.

- **Voice cloning (`meowa.py audio voice-clone`):**

```bash
python3 skills/game-assets/meowa.py audio voice-clone \
  --text "勇者啊，前方的洞穴里藏着传说中的宝藏。" \
  --ref ./voice/line-01.wav --ref ./voice/line-02.mp3 \
  --language zh \
  --emotion "坚定" --emotion-intensity 0.8 \
  --output-dir ./outputs/clone-01
```

Accepts 1–5 clean reference clips (`mp3|wav|m4a|aac|flac|ogg|opus|webm|mp4`, ≤ 25 MB each, 1–300s joined). `--language` supports `zh|en|ja|es|ar`.

## Post-Processing & Validation

- Check every exported clip for leading silence, clipping, abrupt tails, and duration.
- For looping tracks/SFX, trim leading silence and cut at zero-crossings to eliminate loop clicks; test playback through at least two cycles.
- Deliver only files listed in `final_outputs.json`.
