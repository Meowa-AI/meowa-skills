/*
 * PlinkFX Synthesis Engine (Browser JS port of src/core/synth.ts)
 * Source: https://github.com/maximilianfeix/plinkfx
 *
 * MIT License
 *
 * Copyright (c) 2026 Maximilian Feix
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 *
 * The sounds (sound definitions and rendered audio) are CC0 1.0 Universal (Public Domain).
 */

(function (global) {
  'use strict';

  const TAU = Math.PI * 2;
  // Inharmonic ratios of the six square oscillators in a TR-808 cymbal.
  const METAL = [1, 1.483, 1.8, 2.546, 2.63, 3.897];

  /** Small, fast, deterministic PRNG (mulberry32). Returns floats in [0, 1). */
  const rng = (seed) => () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };

  // PolyBLEP residual: removes most of the aliasing from hard edges.
  const blep = (t, dt) =>
    t < dt ? ((t /= dt), t + t - t * t - 1) : t > 1 - dt ? ((t = (t - 1) / dt), t * t + t + t + 1) : 0;

  // Zero-delay-feedback state variable filter (Simper). mode 0 = low, 1 = band, 2 = high.
  const svf = (sr, q, mode) => {
    let s1 = 0, s2 = 0;
    const k = 1 / q;
    return (x, fc) => {
      const g = Math.tan((Math.PI * Math.min(Math.max(fc, 10), sr * 0.45)) / sr);
      const a1 = 1 / (1 + g * (g + k)),
        a2 = g * a1,
        v3 = x - s2,
        v1 = a1 * s1 + a2 * v3,
        v2 = s2 + a2 * s1 + g * a2 * v3;
      s1 = 2 * v1 - s1;
      s2 = 2 * v2 - s2;
      return mode ? (mode < 2 ? k * v1 : x - k * v1 - v2) : v2;
    };
  };

  const layer = (L, out, sr, pitch, stretch, noise, fv = 1, gv = 1) => {
    const wave = L.wave || 'sine',
      f0 = (L.freq || 440) * pitch,
      a = Math.max(L.a != null ? L.a : 0.002, 0.001),
      h = L.h || 0,
      d = (L.d != null ? L.d : 0.2) * stretch,
      len = a + h + d,
      sweep = L.sweep || len,
      curve = L.curve || 1,
      shape = L.shape || 2,
      duty = L.duty || 0.5,
      arpRate = L.arpRate || 0.06,
      gain = (L.gain != null ? L.gain : 1) * gv,
      drive = L.drive || 0,
      fm = L.fm,
      start = Math.round((L.at || 0) * sr),
      n = Math.min(Math.round(len * sr), out.length - start),
      q = L.q || 0.707,
      filters = [];
    ['lp', 'bp', 'hp'].forEach((k, m) => {
      if (L[k]) filters.push([svf(sr, q, m), L[k] * fv, (L[`${k}To`] || L[k]) * fv]);
    });
    let phase = 0, mod = 0, held = 0, b0 = 0, b1 = 0, b2 = 0, br = 0;
    const ph = [...METAL, 0, 0].map(() => noise()),
      MR = (L.modes || [1, 2.756, 5.404, 8.933]).slice(0, 8),
      ks = wave === 'pluck' ? new Float32Array(Math.max(1, n + 1)) : ph,
      fmt = (L.formant || []).map((F) => [svf(sr, 8, 1), F * fv]);

    for (let i = 0; i < n; i++) {
      const t = i / sr;
      let f = f0;
      if (L.to) {
        let p = Math.min(t / sweep, 1);
        if (curve !== 1) p = 1 - Math.pow(1 - p, curve);
        f *= Math.pow(L.to / (L.freq || 440), p);
      }
      if (L.arp && L.arp.length) {
        const k = Math.floor(t / arpRate);
        f *= Math.pow(2, L.arp[L.loop ? k % L.arp.length : Math.min(k, L.arp.length - 1)] / 12);
      }
      if (L.vib) f *= Math.pow(2, (L.vib[1] * Math.sin(TAU * L.vib[0] * t)) / 12);
      const dt = f / sr;
      let p = phase;
      if (fm) {
        p += (fm[1] * Math.exp(-t / (fm[2] || 9)) * Math.sin(TAU * mod)) / TAU;
        mod = (mod + dt * fm[0]) % 1;
        p -= Math.floor(p);
      }
      let s;
      const w = noise() * 2 - 1;
      switch (wave) {
        case 'triangle':
          s = 1 - 4 * Math.abs(((p + 0.25) % 1) - 0.5);
          break;
        case 'saw':
          s = 2 * p - 1 - blep(p, dt);
          break;
        case 'square':
          s = (p < duty ? 1 : -1) + blep(p, dt) - blep((p + 1 - duty) % 1, dt);
          break;
        case 'pluck': {
          const k = i - sr / Math.max(20, f),
            j = k | 0,
            fr = k - j;
          s = j < 1 ? w : (L.blend != null ? L.blend : 0.5) * ((1 - fr) * (ks[j] + ks[j - 1]) + fr * (ks[j + 1] + ks[j])) * (L.damp != null ? L.damp : 0.998);
          ks[i] = s;
          break;
        }
        case 'noise':
          s = w;
          break;
        case 'pink':
          b0 = 0.99765 * b0 + w * 0.099046;
          b1 = 0.963 * b1 + w * 0.2965164;
          b2 = 0.57 * b2 + w * 1.0526913;
          s = (b0 + b1 + b2 + w * 0.1848) * 0.25;
          break;
        case 'brown':
          br = (br + 0.02 * w) / 1.02;
          s = br * 3.5;
          break;
        case 'crunch':
          if (phase + dt >= 1 || !i) held = w;
          s = held;
          break;
        case 'modal':
          s = 0;
          for (let j = 0; j < MR.length; j++) {
            ph[j] = (ph[j] + dt * MR[j]) % 1;
            s += (Math.sin(TAU * ph[j]) * Math.exp((-t * MR[j] * 4) / Math.max(0.005, d))) / (j + 1);
          }
          break;
        case 'metal':
          s = 0;
          for (let j = 0; j < 6; j++) {
            ph[j] = (ph[j] + dt * METAL[j]) % 1;
            s += (ph[j] < 0.5 ? 1 : -1) + blep(ph[j], dt * METAL[j]) - blep((ph[j] + 0.5) % 1, dt * METAL[j]);
          }
          s /= 6;
          break;
        default:
          s = Math.sin(TAU * p);
      }
      phase = (phase + dt) % 1;
      const u = i / Math.max(1, n);
      const kt = L.kt ? Math.pow(Math.max(1e-4, f / Math.max(1e-4, f0)), L.kt) : 1;
      for (const [fn, from, to] of filters) s = fn(s, from * Math.pow(to / from, u) * kt);
      if (fmt.length) {
        let v = 0;
        for (const [fn, F] of fmt) v += fn(s, F * kt);
        s = v;
      }
      const e = t < a
        ? t / a
        : t < a + h
          ? 1
          : shape < 0
            ? (Math.exp((shape * (t - a - h)) / Math.max(0.001, d)) - Math.exp(shape)) / (1 - Math.exp(shape))
            : Math.pow(Math.max(0, 1 - (t - a - h) / Math.max(0.001, d)), shape);
      s *= e;
      if (drive) s = Math.tanh(s * (1 + drive)) / Math.tanh(1 + drive);
      out[start + i] += s * gain;
    }
  };

  function render(sound, opts = {}) {
    const sr = opts.sampleRate || 44100,
      seed = opts.seed || 0,
      r = rng(seed * 7919 + 17),
      pitch = seed ? Math.pow(2, ((r() * 2 - 1) * (sound.vary != null ? sound.vary : 0.4)) / 12) : 1,
      stretch = (L) => (seed && L.d ? 1 + (r() * 2 - 1) * 0.07 : 1),
      vf = sound.varyF != null ? sound.varyF : 0;
    const layers = (sound.layers || []).map((L) => [
      L,
      stretch(L),
      seed ? pitch * Math.pow(2, ((r() * 2 - 1) * vf) / 12) : 1,
      seed ? Math.pow(10, ((r() * 2 - 1) * (sound.varyG != null ? sound.varyG : 0)) / 20) : 1,
    ]);
    let end = 0;
    for (const [L, s] of layers) {
      end = Math.max(end, (L.at || 0) + Math.max(L.a != null ? L.a : 0.002, 0.001) + (L.h || 0) + (L.d != null ? L.d : 0.2) * s);
    }
    const echo = sound.echo,
      verb = sound.verb;
    const tail =
      (echo ? Math.min(echo[0] * Math.ceil(Math.log(0.001) / Math.log(echo[1] || 0.01)), 1.5) : 0) +
      (verb ? 0.2 + verb[0] * 1.8 : 0);
    let x = new Float32Array(Math.max(220, Math.ceil((end + tail) * sr) + 1));
    layers.forEach(([L, s, fv, gv], i) => layer(L, x, sr, pitch, s, rng(seed * 1009 + i * 31 + 7), fv, gv));

    if (sound.rate || sound.bits) {
      const hold = sound.rate ? sr / sound.rate : 1,
        q = sound.bits ? Math.pow(2, sound.bits - 1) : 0;
      let c = 0, v = 0;
      for (let i = 0; i < x.length; i++) {
        if (++c >= hold || !i) {
          c -= hold > 1 ? hold : c;
          v = x[i];
        }
        x[i] = q ? Math.round(v * q) / q : v;
      }
    }
    if (echo && echo[0] > 0) {
      const D = Math.max(1, Math.round(echo[0] * sr)),
        w = new Float32Array(x.length);
      let lp = 0;
      for (let i = D; i < x.length; i++) {
        lp += 0.5 * (x[i - D] + echo[1] * w[i - D] - lp);
        w[i] = lp;
      }
      for (let i = 0; i < x.length; i++) x[i] += w[i] * echo[2];
    }
    if (verb && verb[1] > 0) {
      const k = sr / 44100,
        fb = 0.7 + verb[0] * 0.28,
        wet = new Float32Array(x.length);
      for (const len of [1116, 1188, 1277, 1356]) {
        const L = Math.max(1, Math.round(len * k)),
          buf = new Float32Array(L);
        let j = 0, damp = 0;
        for (let i = 0; i < x.length; i++) {
          const y = buf[j];
          damp += 0.6 * (y - damp);
          buf[j] = x[i] + damp * fb;
          wet[i] += y / 4;
          j = (j + 1) % L;
        }
      }
      for (const len of [556, 441]) {
        const L = Math.max(1, Math.round(len * k)),
          buf = new Float32Array(L);
        let j = 0;
        for (let i = 0; i < x.length; i++) {
          const y = buf[j], v = wet[i];
          buf[j] = v + y * 0.5;
          wet[i] = y - v;
          j = (j + 1) % L;
        }
      }
      for (let i = 0; i < x.length; i++) x[i] += wet[i] * verb[1];
    }

    const R = 1 - (TAU * 20) / sr,
      g = sound.gain != null ? sound.gain : 1;
    let px = 0, py = 0, last = 0;
    for (let i = 0; i < x.length; i++) {
      py = x[i] - px + R * py;
      px = x[i];
      x[i] = py * g;
      if (Math.abs(x[i]) > 3e-4) last = i;
    }
    if (sound.limit) {
      const gl = new Float32Array(x.length),
        A = sr * 0.0015,
        Rl = sr * 0.05;
      for (let i = x.length; i--; ) {
        gl[i] = Math.min(0.84 / Math.max(Math.abs(x[i]), 1e-9), 1, i + 1 < x.length ? gl[i + 1] + 1 / A : 1);
      }
      for (let i = 0; i < x.length; i++) {
        x[i] *= gl[i] = Math.min(gl[i], i ? gl[i - 1] + 1 / Rl : 1);
      }
    }
    if (sound.loop) {
      const X = Math.round(sr / 4),
        L = Math.max(220, Math.round(end * sr) - 2 * X);
      for (let i = 0; i < X && i + L < x.length; i++) {
        x[i] = x[i] * Math.pow(i / X, 0.75) + x[i + L] * Math.pow(1 - i / X, 0.75);
      }
      return x.slice(0, L);
    }
    x = x.slice(0, Math.max(220, last + 1));
    const fade = Math.min(Math.round(sr * 0.005), x.length);
    for (let i = 0; i < fade; i++) x[x.length - 1 - i] *= i / fade;
    return x;
  }

  function renderToBuffer(sound, seed = 0, sr = 44100) {
    const raw = render(sound, { sampleRate: sr, seed });
    const len = Math.max(220, raw.length);
    const out = new Float32Array(len);
    for (let i = 0; i < len; i++) {
      const v = i < raw.length && Number.isFinite(raw[i]) ? raw[i] : 0;
      out[i] = Math.max(-0.98, Math.min(0.98, v));
    }
    const buf = new AudioBuffer({ numberOfChannels: 2, length: len, sampleRate: sr });
    buf.copyToChannel(out, 0);
    buf.copyToChannel(out, 1);
    return buf;
  }

  function mutateSpec(sound, locks = {}) {
    const out = JSON.parse(JSON.stringify(sound));
    const jit = (v, ratio, mn, mx) => Number(Math.max(mn, Math.min(mx, v * (1 + (Math.random() * 2 - 1) * ratio))).toFixed(4));
    if (!locks.layers && Array.isArray(out.layers)) {
      const pitchFactor = Math.pow(2, ((Math.random() * 2 - 1) * 2.2) / 12);
      for (const L of out.layers) {
        if (L.freq) L.freq = Number(Math.max(25, Math.min(14000, L.freq * pitchFactor)).toFixed(2));
        if (L.to) L.to = Number(Math.max(20, Math.min(14000, L.to * pitchFactor)).toFixed(2));
        if (L.d) L.d = jit(L.d, 0.14, 0.004, 5.0);
        if (L.lp) L.lp = jit(L.lp, 0.15, 120, 18000);
        if (L.bp) L.bp = jit(L.bp, 0.15, 120, 14000);
      }
    }
    return out;
  }

  global.PlinkFX = { rng, render, renderToBuffer, mutateSpec };
})(window);
