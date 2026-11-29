#!/usr/bin/env node
// Meowa SFX Workshop CLI: renders the bundled code-synthesized sound effects to WAV, fully offline.
// Usage: node cli.mjs list [search]
//        node cli.mjs render <id> --out <file.wav>
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SR = 44100;

// The engines are browser sources kept verbatim. They only need a global `window`, an AudioBuffer
// container and (ZzFX, at import time) an AudioContext constructor; none of them touches a live audio graph.
class AudioBuffer {
  constructor({ numberOfChannels, length, sampleRate }) {
    this.numberOfChannels = numberOfChannels;
    this.length = length;
    this.sampleRate = sampleRate;
    this.channels = Array.from({ length: numberOfChannels }, () => new Float32Array(length));
  }
  getChannelData(channel) { return this.channels[channel]; }
  copyToChannel(source, channel) { this.channels[channel].set(source.subarray(0, this.length)); }
}
globalThis.window = globalThis;
globalThis.AudioBuffer = AudioBuffer;
globalThis.AudioContext = class {};

export const catalog = JSON.parse(readFileSync(resolve(HERE, 'catalog.json'), 'utf8'));

async function engines() {
  await import('./engines/vendor/riffwave.js');
  await import('./engines/vendor/sfxr.js');
  await import('./engines/engine_16bit.js');
  await import('./engines/engine_plinkfx.js');
  const { ZZFX } = await import('./engines/vendor/ZzFX.js');
  const pixel = await import('./engines/pixel_p.js');
  return { jsfxr: globalThis.jsfxr, Retro16: globalThis.Retro16, PlinkFX: globalThis.PlinkFX, ZZFX, pixel };
}

// Remove DC, normalize to -1 dBFS, trim silence and fade the tail (same finishing as the web workshop).
function finishMono(samples) {
  const s = Float32Array.from(samples, value => (Number.isFinite(value) ? value : 0));
  if (!s.length) return [new Float32Array(441)];
  let mean = 0;
  for (const value of s) mean += value;
  mean /= s.length;
  let peak = 1e-9;
  for (let i = 0; i < s.length; i++) { s[i] -= mean; peak = Math.max(peak, Math.abs(s[i])); }
  const gain = 0.891 / peak, threshold = 0.0025 * peak;
  let first = 0, last = s.length - 1;
  while (first < last && Math.abs(s[first]) < threshold) first++;
  while (last > first && Math.abs(s[last]) < threshold) last--;
  const length = Math.max(220, Math.min(s.length - first, last - first + 1 + 441));
  const fade = Math.min(length >> 2, 882);
  const out = new Float32Array(length);
  for (let i = 0; i < length; i++) {
    out[i] = (s[first + i] || 0) * gain * (i >= length - fade ? (length - i) / fade : 1);
  }
  return [out];
}

function zzfxArray(params) {
  const array = new Array(21).fill(0);
  array[0] = 1; array[5] = 0.1; array[7] = 1; array[17] = 1;
  params.forEach((value, index) => { array[index] = value; });
  return array;
}

/** Render one catalog item to an array of Float32Array channels at 44.1 kHz. */
export async function renderItem(item) {
  const { jsfxr, Retro16, PlinkFX, ZZFX, pixel } = await engines();
  const { seeded, SOUNDS_P, T } = pixel;
  const recipe = item.recipe;
  const zzfx = (params, seed) => Float32Array.from(seeded(seed, () => ZZFX.buildSamples(...params)));
  const jsfxrSamples = (preset, seed, over, target) => seeded(seed, () => {
    const p = jsfxr.sfxr.generate(preset, { sample_size: 16 });
    Object.assign(p, over || {});
    const length = 2.268 * (p.p_env_attack ** 2 + p.p_env_sustain ** 2 + p.p_env_decay ** 2);
    if (target && length > target * 1.15) {
      const k = Math.sqrt(target / length);
      p.p_env_attack *= k; p.p_env_sustain *= k; p.p_env_decay *= k;
    }
    return Float32Array.from(new jsfxr.SoundEffect(p).getRawBuffer().normalized);
  });
  const sequence = parts => {
    const mix = new Float32Array(Math.max(441, ...parts.map(([t, s]) => Math.floor(t * SR) + s.length)));
    for (const [t, s] of parts) {
      const offset = Math.floor(t * SR);
      for (let i = 0; i < s.length; i++) mix[offset + i] += s[i];
    }
    return mix;
  };
  const stereo = buffer => [buffer.getChannelData(0), buffer.getChannelData(buffer.numberOfChannels > 1 ? 1 : 0)];

  if (item.engine === 'retro16') {
    const preset = Retro16.PRESETS_16BIT.find(entry => entry.id === recipe.preset);
    if (!preset) throw new Error(`unknown 16-bit preset: ${recipe.preset}`);
    return stereo(Retro16.render16Bit({ ...preset.p }, 7));
  }
  if (item.engine === 'plinkfx') return stereo(PlinkFX.renderToBuffer(recipe.spec, 0, SR));
  if (recipe.zzfxParams) return finishMono(zzfx(zzfxArray(recipe.zzfxParams), 7));
  if (recipe.preset) return finishMono(jsfxrSamples(recipe.preset, 7));
  const entry = (SOUNDS_P[recipe.event] || [])[recipe.variant - 1];
  if (!entry) throw new Error(`unknown 8-bit recipe: ${recipe.event}/${recipe.variant}`);
  const [, kind, a, b, c] = entry;
  if (kind === 'j') return finishMono(jsfxrSamples(a, b, c, T[recipe.event]));
  if (kind === 'z') return finishMono(zzfx(zzfxArray(a), 7 + (recipe.variant - 1)));
  if (kind === 'zs') return finishMono(sequence(a.map(([t, params], index) => [t, zzfx(params, 7 + index)])));
  if (kind === 'jz') return finishMono(sequence(a.map(([t, [preset, seed, over]]) => [t, jsfxrSamples(preset, seed || 7, over)])));
  throw new Error(`unsupported recipe kind: ${kind}`);
}

/** Encode channels as 44.1 kHz 16-bit stereo PCM WAV. */
export function encodeWav(channels) {
  const left = channels[0], right = channels[1] || channels[0];
  const dataSize = left.length * 4;
  const out = Buffer.alloc(44 + dataSize);
  out.write('RIFF', 0); out.writeUInt32LE(36 + dataSize, 4); out.write('WAVEfmt ', 8);
  out.writeUInt32LE(16, 16); out.writeUInt16LE(1, 20); out.writeUInt16LE(2, 22);
  out.writeUInt32LE(SR, 24); out.writeUInt32LE(SR * 4, 28); out.writeUInt16LE(4, 32); out.writeUInt16LE(16, 34);
  out.write('data', 36); out.writeUInt32LE(dataSize, 40);
  const pcm = value => Math.round(Math.max(-1, Math.min(1, Number.isFinite(value) ? value : 0)) * 32767);
  for (let i = 0; i < left.length; i++) {
    out.writeInt16LE(pcm(left[i]), 44 + i * 4);
    out.writeInt16LE(pcm(right[i]), 46 + i * 4);
  }
  return out;
}

const publicItem = ({ id, name, tags, category, format, engine, loop }) => ({ id, name, tags, category, format, engine, loop });

async function main(argv) {
  const [command, ...rest] = argv;
  if (command === 'list') {
    const terms = rest.join(' ').toLowerCase().split(/\s+/).filter(Boolean);
    const matches = catalog.items.filter(item => {
      const text = [item.id, item.name, item.category, ...item.tags].join(' ').toLowerCase();
      return terms.every(term => text.includes(term));
    });
    console.log(JSON.stringify({ total: matches.length, items: matches.map(publicItem) }, null, 2));
    return;
  }
  if (command === 'render') {
    const outIndex = rest.indexOf('--out');
    const id = rest.find((value, index) => !value.startsWith('--') && index !== outIndex + 1);
    const outPath = outIndex >= 0 ? rest[outIndex + 1] : '';
    if (!id || !outPath) throw new Error('usage: node cli.mjs render <id> --out <file.wav>');
    const item = catalog.items.find(entry => entry.id === id);
    if (!item) throw new Error(`unknown sound effect: ${id} (run "list" to browse)`);
    const channels = await renderItem(item);
    const target = resolve(outPath);
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(target, encodeWav(channels));
    console.log(JSON.stringify({ ...publicItem(item), path: target, durationMs: Math.round(channels[0].length / SR * 1000) }));
    return;
  }
  console.log('Usage:\n  node cli.mjs list [search]\n  node cli.mjs render <id> --out <file.wav>');
  if (command && command !== '--help' && command !== '-h') process.exitCode = 2;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main(process.argv.slice(2)).catch(error => { console.error(`[ERROR] ${error.message}`); process.exitCode = 1; });
}
