# SFX Workshop

405 ready-made game sound effects are synthesized by code on this machine: 8-bit chip sounds (jsfxr, ZzFX), 16-bit FM/wavetable presets, and PlinkFX layered recipes. They are free, need no account, and work offline. Rendering uses Node.js 18 or later with no extra packages.

## Find and render

For zero-dependency offline use (Node.js 18+ only — no Python `requests` needed):

```sh
node "<skill-dir>/sfx/cli.mjs" list coin
node "<skill-dir>/sfx/cli.mjs" render pf_coin --out ./sfx/coin.wav
```

If Python `requests` is installed, you can also search and download through `meowa.py` (which searches both the offline synth catalog and the cloud model library):

```sh
python3 <skill-dir>/meowa.py audio sfx-search --q "coin" --kind synth
python3 <skill-dir>/meowa.py audio sfx-download --id pf_coin --id "ok_rw_coin_pickup/P/1" --output-dir ./sfx
```

Searches match IDs, names, and tags; every word must match. Synth catalog names and tags include both English and Chinese entries, and PlinkFX entries carry English IDs and descriptions. Each sound renders to a 44.1 kHz 16-bit stereo WAV, and the same ID always renders identical audio. `loop: true` marks sounds designed to loop.

`audio sfx-search` also lists model-generated library sounds (`kind: model`) when the Meowa service is reachable; those are downloaded with an account, see [Audio](../references/audio.md#ready-made-sound-library).

## Files

`catalog.json` holds the ids, names, tags and recipes. `engines/` holds the unmodified synthesis sources. Keep the whole `sfx/` folder together.

## Licenses

Rendered sounds may be used in personal and commercial projects. Redistribution of the engine code must keep the notices in [THIRD-PARTY.md](THIRD-PARTY.md) and `licenses/`.
