// Authentic 16-Bit Retro Synth Engine (YM2612 3-Op/4-Op FM + SNES SPC700 Harmonic Wavetable + Layered Noise + Stereo Echo)
// + Shared Deterministic Post-FX Processor for Web Audio recipes.
// Zero dependencies, deterministic seeded rendering, pure JS Float32Array DSP.

(function (global) {
  'use strict';

  const SR = 44100;
  const PI2 = Math.PI * 2;

  function mulberry32(seed) {
    let s = (seed | 0) || 1;
    return function () {
      s = (s + 0x6d2b79f5) | 0;
      let t = Math.imul(s ^ (s >>> 15), 1 | s);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // Precomputed 16-bit SNES-style harmonic wavetables (2048 samples each)
  const TABLE_LEN = 2048;
  const WAVE_HARMONICS = {
    sine:     [1],
    brass:    [1.0, 0.85, 0.72, 0.58, 0.45, 0.34, 0.25, 0.16, 0.10, 0.06],
    crystal:  [1.0, 0.12, 0.48, 0.08, 0.36, 0.04, 0.28, 0.22, 0.05, 0.18, 0.14],
    strings:  [1.0, 0.62, 0.48, 0.38, 0.30, 0.24, 0.18, 0.14, 0.10, 0.08, 0.06, 0.04],
    organ:    [1.0, 0.9, 0.0, 0.7, 0.0, 0.45, 0.0, 0.35, 0.0, 0.18],
    pluck:    [1.0, 0.75, 0.55, 0.42, 0.31, 0.22, 0.15, 0.10, 0.07, 0.05],
    square16: [1.0, 0.0, 0.333, 0.0, 0.2, 0.0, 0.143, 0.0, 0.111, 0.0, 0.09, 0.0, 0.077],
    bell:     [1.0, 0.0, 0.55, 0.35, 0.0, 0.28, 0.22, 0.0, 0.18, 0.14, 0.0, 0.12],
  };

  const WAVETABLES = {};
  for (const [name, harms] of Object.entries(WAVE_HARMONICS)) {
    const tbl = new Float32Array(TABLE_LEN);
    let peak = 1e-6;
    for (let i = 0; i < TABLE_LEN; i++) {
      const ph = (i / TABLE_LEN) * PI2;
      let v = 0;
      for (let h = 0; h < harms.length; h++) {
        if (harms[h]) v += harms[h] * Math.sin(ph * (h + 1));
      }
      tbl[i] = v;
      peak = Math.max(peak, Math.abs(v));
    }
    for (let i = 0; i < TABLE_LEN; i++) tbl[i] /= peak;
    WAVETABLES[name] = tbl;
  }

  function sampleTable(tbl, phaseRad) {
    const norm = ((phaseRad / PI2) % 1 + 1) % 1;
    const idx = norm * TABLE_LEN;
    const i0 = idx | 0;
    const i1 = (i0 + 1) & (TABLE_LEN - 1);
    const frac = idx - i0;
    return tbl[i0] + (tbl[i1] - tbl[i0]) * frac;
  }

  // Parse sequence notation: e.g. "0,4,7,12" or "0,4,7,12+16+19" or "" -> [[0]]
  function parseArpSequence(str) {
    const raw = String(str || '').trim();
    if (!raw) return [[0]];
    const steps = raw.split(',').map(s => s.trim()).filter(Boolean);
    if (!steps.length) return [[0]];
    const out = [];
    for (const st of steps) {
      const chord = st.split('+').map(x => parseFloat(x.trim())).filter(Number.isFinite);
      if (chord.length) out.push(chord);
    }
    return out.length ? out : [[0]];
  }

  const DEFAULT_16BIT = {
    mode: 'fm_stack',        // 'fm_stack' | 'fm_dual' | 'fm_parallel' | 'snes_wave'
    wavePreset: 'brass',     // for snes_wave / carrier color
    baseFreq: 440,
    pitchEnd: 0,             // semitones (-36..+36)
    pitchCurve: 1.0,         // 0.25..3
    vibRate: 0,              // Hz (0..40)
    vibDepth: 0,             // cents (0..200)
    arpNotes: '',            // e.g. "0,4,7,12+16+19"
    arpStepMs: 75,           // ms per step (25..280)
    op2Ratio: 2.0,           // 0.25..12
    op2Index: 2.6,           // 0..12 rad
    op2Decay: 0.22,          // sec
    op2Feedback: 0.25,       // 0..1.5
    op3Ratio: 3.0,           // 0.25..12
    op3Index: 1.0,           // 0..10 rad
    op3Decay: 0.14,          // sec
    subMix: 0.2,             // 0..1
    attack: 0.004,           // sec
    decay: 0.18,             // sec
    sustain: 0.35,           // 0..1
    hold: 0.08,              // sec
    release: 0.22,           // sec
    filterType: 'lp',        // 'lp' | 'bp' | 'hp'
    filterFreq: 8500,        // Hz
    filterEnd: 3200,         // Hz
    filterRes: 0.2,          // 0..0.9
    noiseMix: 0.0,           // 0..1
    noiseType: 'white',      // 'white' | 'pink' | 'metal'
    noiseFreq: 4000,         // Hz
    noiseEnd: 1200,          // Hz
    noiseDecay: 0.15,        // sec
    chorus: 0.25,            // 0..1 stereo detune/width
    echoMix: 0.14,           // 0..0.65 SNES echo wet
    echoMs: 80,              // 25..220 ms
    echoFb: 0.36,            // 0..0.7
    sampleRateCrush: 32000,  // 8000..44100 (SNES = 32000)
    bitDepth: 16,            // 4..16
    drive: 0.35,             // 0..4
  };

  const PRESETS_16BIT = [
    // 界面 UI
    {
      id: 'md_confirm', group: '界面 UI', name: '16-Bit 确认双音 (SNES)', desc: '温暖水晶波表 C5→G5 + 轻回声',
      p: { ...DEFAULT_16BIT, mode: 'snes_wave', wavePreset: 'crystal', baseFreq: 523.25, arpNotes: '0,7', arpStepMs: 65, attack: 0.002, decay: 0.09, sustain: 0.25, hold: 0.04, release: 0.16, filterFreq: 9000, filterEnd: 5000, chorus: 0.3, echoMix: 0.16, echoMs: 75, echoFb: 0.32, drive: 0.2 }
    },
    {
      id: 'md_cyber_click', group: '界面 UI', name: 'MD 赛博按钮 (FM)', desc: 'YM2612 干脆金属短敲，35ms 收尾',
      p: { ...DEFAULT_16BIT, mode: 'fm_dual', baseFreq: 980, pitchEnd: -5, pitchCurve: 0.5, op2Ratio: 2.76, op2Index: 3.4, op2Decay: 0.025, op2Feedback: 0.35, op3Ratio: 4.1, op3Index: 1.8, op3Decay: 0.015, subMix: 0, attack: 0.001, decay: 0.035, sustain: 0.0, hold: 0.0, release: 0.03, filterFreq: 11000, filterEnd: 4000, chorus: 0.1, echoMix: 0.0, drive: 0.3 }
    },
    {
      id: 'snes_menu_open', group: '界面 UI', name: 'JRPG 菜单开启 (SNES)', desc: '上行五声音阶轻拨弦 + 立体声回声',
      p: { ...DEFAULT_16BIT, mode: 'snes_wave', wavePreset: 'pluck', baseFreq: 440, arpNotes: '0,5,12', arpStepMs: 42, attack: 0.002, decay: 0.08, sustain: 0.15, hold: 0.02, release: 0.14, filterFreq: 7500, filterEnd: 3500, chorus: 0.35, echoMix: 0.2, echoMs: 68, echoFb: 0.3, drive: 0.1 }
    },
    {
      id: 'snes_menu_back', group: '界面 UI', name: 'JRPG 返回取消 (SNES)', desc: '柔和下行双音，不刺耳',
      p: { ...DEFAULT_16BIT, mode: 'snes_wave', wavePreset: 'pluck', baseFreq: 587.33, arpNotes: '0,-5', arpStepMs: 55, attack: 0.002, decay: 0.07, sustain: 0.12, hold: 0.02, release: 0.12, filterFreq: 5200, filterEnd: 2200, chorus: 0.2, echoMix: 0.1, echoMs: 65, echoFb: 0.22, drive: 0.1 }
    },
    {
      id: 'fm_error', group: '界面 UI', name: 'FM 错误警示双嗡', desc: 'YM2612 不协和反馈低音双响',
      p: { ...DEFAULT_16BIT, mode: 'fm_stack', baseFreq: 185, arpNotes: '0,-2', arpStepMs: 110, op2Ratio: 1.41, op2Index: 4.2, op2Decay: 0.12, op2Feedback: 0.65, op3Ratio: 3.0, op3Index: 1.5, op3Decay: 0.08, subMix: 0.3, attack: 0.002, decay: 0.08, sustain: 0.3, hold: 0.05, release: 0.08, filterFreq: 2800, filterEnd: 1100, chorus: 0.15, echoMix: 0.05, drive: 0.8 }
    },
    {
      id: 'snes_notify', group: '界面 UI', name: '水晶钟提示 (SNES)', desc: '清脆 E6→A6 钟声泛音',
      p: { ...DEFAULT_16BIT, mode: 'fm_dual', baseFreq: 1318.5, arpNotes: '0,5', arpStepMs: 95, op2Ratio: 2.0, op2Index: 1.6, op2Decay: 0.14, op2Feedback: 0.1, op3Ratio: 3.5, op3Index: 1.2, op3Decay: 0.09, subMix: 0.1, attack: 0.002, decay: 0.18, sustain: 0.15, hold: 0.04, release: 0.24, filterFreq: 12000, filterEnd: 7000, chorus: 0.3, echoMix: 0.24, echoMs: 90, echoFb: 0.38, drive: 0.1 }
    },
    // 奖励与进度
    {
      id: 'md_coin', group: '奖励与进度', name: '16-Bit 金币拾取 (FM)', desc: '经典 B5→E6 FM 金属铃亮感',
      p: { ...DEFAULT_16BIT, mode: 'fm_dual', baseFreq: 987.77, arpNotes: '0,5', arpStepMs: 62, op2Ratio: 2.0, op2Index: 2.8, op2Decay: 0.15, op2Feedback: 0.2, op3Ratio: 5.4, op3Index: 1.5, op3Decay: 0.07, subMix: 0.0, attack: 0.001, decay: 0.16, sustain: 0.12, hold: 0.04, release: 0.22, filterFreq: 13000, filterEnd: 6500, chorus: 0.25, echoMix: 0.15, echoMs: 70, echoFb: 0.3, drive: 0.2 }
    },
    {
      id: 'snes_gem', group: '奖励与进度', name: '水晶宝石琶音 (SNES)', desc: '四音高速闪耀水晶和弦',
      p: { ...DEFAULT_16BIT, mode: 'snes_wave', wavePreset: 'crystal', baseFreq: 1046.5, arpNotes: '0,4,7,12', arpStepMs: 42, attack: 0.002, decay: 0.14, sustain: 0.2, hold: 0.04, release: 0.26, filterFreq: 14000, filterEnd: 7500, chorus: 0.45, echoMix: 0.28, echoMs: 85, echoFb: 0.44, drive: 0.1 }
    },
    {
      id: 'snes_levelup', group: '奖励与进度', name: 'JRPG 升级号角 (SNES)', desc: '经典 16-Bit 铜管琶音落大和弦',
      p: { ...DEFAULT_16BIT, mode: 'snes_wave', wavePreset: 'brass', baseFreq: 523.25, arpNotes: '0,4,7,12+16+19', arpStepMs: 78, vibRate: 5.5, vibDepth: 14, attack: 0.008, decay: 0.16, sustain: 0.65, hold: 0.26, release: 0.34, filterFreq: 7200, filterEnd: 4600, filterRes: 0.2, chorus: 0.55, echoMix: 0.26, echoMs: 105, echoFb: 0.4, drive: 0.4 }
    },
    {
      id: 'md_quest_done', group: '奖励与进度', name: '任务完成铜管 (YM2612)', desc: '世嘉 MD 风格 FM 铜管 IV-V-I 凯旋',
      p: { ...DEFAULT_16BIT, mode: 'fm_parallel', baseFreq: 349.23, arpNotes: '0+4+7,2+6+9,7+11+14', arpStepMs: 145, op2Ratio: 1.0, op2Index: 3.6, op2Decay: 0.28, op2Feedback: 0.72, op3Ratio: 2.0, op3Index: 1.8, op3Decay: 0.22, subMix: 0.45, vibRate: 5, vibDepth: 12, attack: 0.012, decay: 0.15, sustain: 0.65, hold: 0.22, release: 0.32, filterFreq: 6800, filterEnd: 3800, chorus: 0.45, echoMix: 0.22, echoMs: 110, echoFb: 0.36, drive: 0.55 }
    },
    {
      id: 'snes_chest', group: '奖励与进度', name: '宝箱开启闪光 (SNES)', desc: '金属锁扣 + 神秘递增琶音和弦',
      p: { ...DEFAULT_16BIT, mode: 'snes_wave', wavePreset: 'bell', baseFreq: 440, arpNotes: '0,2,4,7,9,12+16+19', arpStepMs: 68, attack: 0.005, decay: 0.18, sustain: 0.4, hold: 0.22, release: 0.42, filterFreq: 11000, filterEnd: 6000, noiseMix: 0.16, noiseType: 'metal', noiseFreq: 3200, noiseEnd: 1200, noiseDecay: 0.05, chorus: 0.5, echoMix: 0.32, echoMs: 115, echoFb: 0.46, drive: 0.2 }
    },
    // 动作与战斗
    {
      id: 'snes_jump', group: '动作与战斗', name: '16-Bit 弹跳起跳', desc: '双层三角/FM 弹性上滑',
      p: { ...DEFAULT_16BIT, mode: 'fm_parallel', baseFreq: 210, pitchEnd: 19, pitchCurve: 0.65, op2Ratio: 2.0, op2Index: 1.6, op2Decay: 0.12, op2Feedback: 0.15, op3Ratio: 1.0, op3Index: 0.6, op3Decay: 0.08, subMix: 0.35, attack: 0.002, decay: 0.11, sustain: 0.15, hold: 0.04, release: 0.08, filterFreq: 7000, filterEnd: 11000, chorus: 0.2, echoMix: 0.08, echoMs: 55, echoFb: 0.2, drive: 0.25 }
    },
    {
      id: 'md_sword_clash', group: '动作与战斗', name: 'MD 金属斩击/拼刀 (FM)', desc: '高反馈非谐 FM 金属刃鸣 + 噪声风刃',
      p: { ...DEFAULT_16BIT, mode: 'fm_stack', baseFreq: 680, pitchEnd: -7, pitchCurve: 0.4, op2Ratio: 2.76, op2Index: 6.5, op2Decay: 0.16, op2Feedback: 0.95, op3Ratio: 4.18, op3Index: 4.8, op3Decay: 0.09, subMix: 0.15, attack: 0.001, decay: 0.18, sustain: 0.08, hold: 0.02, release: 0.16, filterFreq: 12000, filterEnd: 2800, filterRes: 0.35, noiseMix: 0.48, noiseType: 'white', noiseFreq: 4800, noiseEnd: 1400, noiseDecay: 0.12, chorus: 0.3, echoMix: 0.14, echoMs: 65, echoFb: 0.28, drive: 0.9 }
    },
    {
      id: 'md_hammer', group: '动作与战斗', name: '重锤震撼砸击 (16-Bit)', desc: 'FM 低频骤降重拳 + 12-bit 粗砺碎裂噪',
      p: { ...DEFAULT_16BIT, mode: 'fm_parallel', baseFreq: 175, pitchEnd: -22, pitchCurve: 0.35, op2Ratio: 1.5, op2Index: 5.5, op2Decay: 0.08, op2Feedback: 0.85, op3Ratio: 0.5, op3Index: 2.5, op3Decay: 0.14, subMix: 0.85, attack: 0.001, decay: 0.18, sustain: 0.1, hold: 0.02, release: 0.18, filterFreq: 4200, filterEnd: 420, filterRes: 0.25, noiseMix: 0.65, noiseType: 'pink', noiseFreq: 2400, noiseEnd: 320, noiseDecay: 0.22, chorus: 0.2, echoMix: 0.12, echoMs: 75, echoFb: 0.25, sampleRateCrush: 22050, bitDepth: 12, drive: 2.2 }
    },
    {
      id: 'md_shield_parry', group: '动作与战斗', name: '铁盾弹反格挡 (FM 模态)', desc: '厚重黄铜/钢板非谐泛音冲击',
      p: { ...DEFAULT_16BIT, mode: 'fm_dual', baseFreq: 420, pitchEnd: -2, pitchCurve: 0.4, op2Ratio: 2.08, op2Index: 5.2, op2Decay: 0.16, op2Feedback: 0.68, op3Ratio: 3.41, op3Index: 4.1, op3Decay: 0.12, subMix: 0.35, attack: 0.001, decay: 0.2, sustain: 0.12, hold: 0.03, release: 0.22, filterFreq: 9500, filterEnd: 2400, noiseMix: 0.35, noiseType: 'metal', noiseFreq: 3500, noiseEnd: 900, noiseDecay: 0.06, chorus: 0.25, echoMix: 0.16, echoMs: 72, echoFb: 0.3, drive: 1.1 }
    },
    {
      id: 'md_laser', group: '动作与战斗', name: '街机电浆激光 (FM 扫频)', desc: '快速下扫 FM 颤音能量束',
      p: { ...DEFAULT_16BIT, mode: 'fm_stack', baseFreq: 1650, pitchEnd: -28, pitchCurve: 0.45, vibRate: 34, vibDepth: 85, op2Ratio: 1.5, op2Index: 4.8, op2Decay: 0.16, op2Feedback: 0.45, op3Ratio: 3.0, op3Index: 2.4, op3Decay: 0.1, subMix: 0.15, attack: 0.001, decay: 0.14, sustain: 0.15, hold: 0.03, release: 0.12, filterFreq: 11000, filterEnd: 1600, filterRes: 0.4, noiseMix: 0.15, noiseType: 'white', noiseFreq: 6000, noiseEnd: 1500, noiseDecay: 0.08, chorus: 0.3, echoMix: 0.14, echoMs: 55, echoFb: 0.28, drive: 0.9 }
    },
    {
      id: 'md_shotgun', group: '动作与战斗', name: '16-Bit 霰弹爆裂 (街机)', desc: '低频冲击 + 金属噪散射 + 22kHz 颗粒感',
      p: { ...DEFAULT_16BIT, mode: 'fm_parallel', baseFreq: 140, pitchEnd: -20, pitchCurve: 0.3, op2Ratio: 2.3, op2Index: 7.5, op2Decay: 0.07, op2Feedback: 1.1, op3Ratio: 0.5, op3Index: 3.0, op3Decay: 0.1, subMix: 0.65, attack: 0.001, decay: 0.16, sustain: 0.08, hold: 0.02, release: 0.24, filterFreq: 6200, filterEnd: 520, noiseMix: 0.95, noiseType: 'metal', noiseFreq: 5200, noiseEnd: 480, noiseDecay: 0.34, chorus: 0.25, echoMix: 0.18, echoMs: 85, echoFb: 0.32, sampleRateCrush: 22050, bitDepth: 12, drive: 2.4 }
    },
    // 魔法与破坏
    {
      id: 'snes_heal', group: '魔法与破坏', name: 'SNES 治愈圣光', desc: '梦幻五声大七和弦 + 浓郁 SPC700 回声',
      p: { ...DEFAULT_16BIT, mode: 'snes_wave', wavePreset: 'strings', baseFreq: 523.25, arpNotes: '0,4,7,11,12+16+19', arpStepMs: 88, vibRate: 5.5, vibDepth: 18, attack: 0.04, decay: 0.22, sustain: 0.55, hold: 0.24, release: 0.48, filterFreq: 6500, filterEnd: 3200, chorus: 0.7, echoMix: 0.38, echoMs: 135, echoFb: 0.52, drive: 0.1 }
    },
    {
      id: 'snes_ice', group: '魔法与破坏', name: '冰晶霜冻碎裂 (FM+波表)', desc: '高倍非谐 FM 晶铃 + 高频碎冰噪',
      p: { ...DEFAULT_16BIT, mode: 'fm_dual', baseFreq: 1760, pitchEnd: -4, pitchCurve: 0.6, arpNotes: '0,7,14,19', arpStepMs: 36, op2Ratio: 3.73, op2Index: 4.5, op2Decay: 0.2, op2Feedback: 0.2, op3Ratio: 6.21, op3Index: 3.2, op3Decay: 0.14, subMix: 0.0, attack: 0.002, decay: 0.22, sustain: 0.15, hold: 0.04, release: 0.28, filterFreq: 14500, filterEnd: 4500, noiseMix: 0.38, noiseType: 'white', noiseFreq: 9500, noiseEnd: 3800, noiseDecay: 0.24, chorus: 0.5, echoMix: 0.3, echoMs: 92, echoFb: 0.45, drive: 0.2 }
    },
    {
      id: 'md_lightning', group: '魔法与破坏', name: '电浆雷电冲击 (YM2612)', desc: '剧烈 FM 锯齿电流 + 炸裂雷鸣',
      p: { ...DEFAULT_16BIT, mode: 'fm_stack', baseFreq: 240, pitchEnd: -16, pitchCurve: 0.5, vibRate: 38, vibDepth: 140, op2Ratio: 2.31, op2Index: 9.0, op2Decay: 0.34, op2Feedback: 1.25, op3Ratio: 5.1, op3Index: 6.5, op3Decay: 0.25, subMix: 0.4, attack: 0.001, decay: 0.28, sustain: 0.2, hold: 0.06, release: 0.32, filterFreq: 11000, filterEnd: 950, filterRes: 0.45, noiseMix: 0.72, noiseType: 'metal', noiseFreq: 8000, noiseEnd: 700, noiseDecay: 0.42, chorus: 0.45, echoMix: 0.24, echoMs: 95, echoFb: 0.4, sampleRateCrush: 22050, bitDepth: 12, drive: 2.0 }
    },
    {
      id: 'snes_teleport', group: '魔法与破坏', name: '魔法空间传送', desc: '高速颤音上冲 + 回声拖尾',
      p: { ...DEFAULT_16BIT, mode: 'fm_dual', baseFreq: 260, pitchEnd: 29, pitchCurve: 0.85, vibRate: 26, vibDepth: 110, op2Ratio: 2.0, op2Index: 3.5, op2Decay: 0.45, op2Feedback: 0.25, op3Ratio: 3.0, op3Index: 2.0, op3Decay: 0.35, subMix: 0.2, attack: 0.015, decay: 0.26, sustain: 0.35, hold: 0.14, release: 0.28, filterFreq: 3200, filterEnd: 12000, filterRes: 0.5, noiseMix: 0.15, noiseType: 'pink', noiseFreq: 1200, noiseEnd: 6500, noiseDecay: 0.4, chorus: 0.65, echoMix: 0.36, echoMs: 85, echoFb: 0.5, drive: 0.3 }
    },
    {
      id: 'md_explosion', group: '魔法与破坏', name: '街机大爆炸 (16-Bit)', desc: 'YM2612 超重低音冲击 + 11kHz 滤波爆裂噪',
      p: { ...DEFAULT_16BIT, mode: 'fm_stack', baseFreq: 95, pitchEnd: -24, pitchCurve: 0.4, op2Ratio: 1.37, op2Index: 9.5, op2Decay: 0.45, op2Feedback: 1.35, op3Ratio: 2.83, op3Index: 7.0, op3Decay: 0.35, subMix: 0.85, attack: 0.002, decay: 0.42, sustain: 0.15, hold: 0.06, release: 0.58, filterFreq: 4800, filterEnd: 180, filterRes: 0.3, noiseMix: 1.0, noiseType: 'metal', noiseFreq: 3600, noiseEnd: 160, noiseDecay: 0.82, chorus: 0.35, echoMix: 0.2, echoMs: 110, echoFb: 0.35, sampleRateCrush: 16000, bitDepth: 10, drive: 2.8 }
    },
    // 流程与生物
    {
      id: 'snes_victory', group: '流程与生物', name: '胜利凯旋号角 (SNES)', desc: 'G4-C5-E5-G5-E5-G5-C6 16-Bit 交响铜管',
      p: { ...DEFAULT_16BIT, mode: 'snes_wave', wavePreset: 'brass', baseFreq: 392.0, arpNotes: '0,5,9,12,9,12,17+21+24', arpStepMs: 112, vibRate: 5.5, vibDepth: 16, attack: 0.01, decay: 0.14, sustain: 0.72, hold: 0.3, release: 0.42, filterFreq: 6800, filterEnd: 4200, chorus: 0.6, echoMix: 0.3, echoMs: 120, echoFb: 0.42, drive: 0.45 }
    },
    {
      id: 'md_lose', group: '流程与生物', name: '战败下行号角 (MD)', desc: '半音阶下行失落 FM 铜管',
      p: { ...DEFAULT_16BIT, mode: 'fm_parallel', baseFreq: 392.0, arpNotes: '0,-1,-2,-3', arpStepMs: 240, pitchEnd: -2, pitchCurve: 1.8, vibRate: 5.2, vibDepth: 32, op2Ratio: 1.0, op2Index: 2.9, op2Decay: 0.35, op2Feedback: 0.55, op3Ratio: 2.0, op3Index: 1.1, op3Decay: 0.25, subMix: 0.4, attack: 0.015, decay: 0.2, sustain: 0.65, hold: 0.22, release: 0.38, filterFreq: 3400, filterEnd: 1400, chorus: 0.4, echoMix: 0.24, echoMs: 130, echoFb: 0.38, drive: 0.5 }
    },
    {
      id: 'snes_slime', group: '流程与生物', name: '史莱姆 Q 弹 (16-Bit)', desc: '共鸣滤波正弦上扬弹跳',
      p: { ...DEFAULT_16BIT, mode: 'fm_dual', baseFreq: 165, pitchEnd: 14, pitchCurve: 0.55, vibRate: 22, vibDepth: 75, op2Ratio: 2.0, op2Index: 1.8, op2Decay: 0.12, op2Feedback: 0.1, op3Ratio: 3.0, op3Index: 0.5, op3Decay: 0.08, subMix: 0.2, attack: 0.005, decay: 0.12, sustain: 0.2, hold: 0.03, release: 0.1, filterType: 'bp', filterFreq: 420, filterEnd: 1900, filterRes: 0.72, chorus: 0.25, echoMix: 0.1, echoMs: 60, echoFb: 0.2, drive: 0.2 }
    },
    {
      id: 'md_boss_roar', group: '流程与生物', name: 'Boss 机械低吼 (YM2612)', desc: '极低基频 + 强反馈 FM 撕裂咆哮',
      p: { ...DEFAULT_16BIT, mode: 'fm_stack', baseFreq: 82, pitchEnd: -7, pitchCurve: 1.3, vibRate: 16, vibDepth: 65, op2Ratio: 1.5, op2Index: 7.2, op2Decay: 0.75, op2Feedback: 1.25, op3Ratio: 0.5, op3Index: 4.5, op3Decay: 0.65, subMix: 0.7, attack: 0.045, decay: 0.35, sustain: 0.6, hold: 0.35, release: 0.38, filterFreq: 2600, filterEnd: 650, filterRes: 0.52, noiseMix: 0.32, noiseType: 'pink', noiseFreq: 1400, noiseEnd: 420, noiseDecay: 0.9, chorus: 0.4, echoMix: 0.24, echoMs: 115, echoFb: 0.42, sampleRateCrush: 22050, bitDepth: 12, drive: 2.1 }
    },
  ];

  // Render a single voice note into L/R buffers at offset `startSample`
  function renderVoiceInto(outL, outR, startSample, noteFreq, p, rng, stepHoldOverride, isLastStep) {
    const att = Math.max(0.001, p.attack);
    const dec = Math.max(0.005, p.decay);
    const hold = isLastStep ? Math.max(0, p.hold) : Math.min(Math.max(0, p.hold), stepHoldOverride);
    const rel = isLastStep ? Math.max(0.01, p.release) : Math.min(Math.max(0.015, p.release), stepHoldOverride * 1.35 + 0.05);
    const dur = att + dec + hold + rel;
    const nSmp = Math.max(1, Math.floor(dur * SR));

    const pitchMulEnd = Math.pow(2, (p.pitchEnd || 0) / 12);
    const pitchCurve = Math.max(0.15, p.pitchCurve || 1);
    const vibRate = p.vibRate || 0;
    const vibRatio = Math.pow(2, (p.vibDepth || 0) / 1200) - 1;
    const tbl = WAVETABLES[p.wavePreset] || WAVETABLES.brass;

    // Two channels for stereo chorus width (tiny detune on R channel when chorus > 0)
    const detuneSpread = (p.chorus || 0) * 0.0055; // up to ~9.5 cents
    const chMul = [1 - detuneSpread * 0.5, 1 + detuneSpread * 0.5];
    const haasDelay = Math.floor((p.chorus || 0) * 0.004 * SR);

    for (let ch = 0; ch < 2; ch++) {
      const dst = ch === 0 ? outL : outR;
      const offset = startSample + (ch === 1 ? haasDelay : 0);
      let ph1 = 0, ph2 = 0, ph3 = 0, phSub = 0, phVib = ch * 1.1;
      let fbPrev = 0;

      // SVF filter state
      let lp = 0, bp = 0;
      const q = Math.max(0.08, 1 - (p.filterRes || 0) * 0.92);

      // Noise generator state (independent per channel for stereo width)
      let lfsr = (0x7fff ^ (ch * 0x1357) ^ Math.floor(rng() * 0x7fff)) || 1;
      let pink0 = 0, pink1 = 0, pink2 = 0;
      let nLp = 0, nBp = 0;
      const noiseDec = Math.max(0.01, p.noiseDecay || 0.15);

      const attN = Math.max(1, att * SR);
      const decN = Math.max(1, dec * SR);
      const holdN = hold * SR;
      const relStart = attN + decN + holdN;
      const relN = Math.max(1, rel * SR);

      for (let i = 0; i < nSmp; i++) {
        const idx = offset + i;
        if (idx >= dst.length) break;
        const t = i / SR;
        const u = i / nSmp;

        // Amplitude envelope
        let env = 0;
        if (i < attN) {
          env = i / attN;
        } else if (i < attN + decN) {
          const d = (i - attN) / decN;
          env = 1 - (1 - p.sustain) * d;
        } else if (i < relStart) {
          env = p.sustain;
        } else {
          const r = (i - relStart) / relN;
          env = p.sustain * (1 - r) * (1 - r);
          // Also handle sustain=0 percussive decay tail cleanly
          if (p.sustain <= 0.001) env = 0;
        }

        // Instantaneous frequency with pitch curve & vibrato
        const pProg = Math.pow(u, pitchCurve);
        let freq = noteFreq * chMul[ch] * Math.pow(pitchMulEnd, pProg);
        if (vibRate > 0 && vibRatio > 0) {
          phVib += PI2 * vibRate / SR;
          freq *= 1 + Math.sin(phVib) * vibRatio;
        }
        freq = Math.max(18, Math.min(18000, freq));

        const dPh1 = PI2 * freq / SR;
        const dPh2 = PI2 * freq * p.op2Ratio / SR;
        const dPh3 = PI2 * freq * p.op3Ratio / SR;

        const env2 = Math.exp(-t / Math.max(0.01, p.op2Decay));
        const env3 = Math.exp(-t / Math.max(0.01, p.op3Decay));

        let sig = 0;
        if (p.mode === 'fm_stack') {
          const op3 = Math.sin(ph3) * p.op3Index * env3;
          const op2 = Math.sin(ph2 + op3 + fbPrev * p.op2Feedback);
          fbPrev = op2;
          sig = Math.sin(ph1 + op2 * p.op2Index * env2);
          if (p.subMix > 0) sig = sig * (1 - p.subMix * 0.45) + Math.sin(phSub) * p.subMix * 0.65;
        } else if (p.mode === 'fm_dual') {
          const op2 = Math.sin(ph2 + fbPrev * p.op2Feedback);
          fbPrev = op2;
          const op3 = Math.sin(ph3);
          sig = Math.sin(ph1 + op2 * p.op2Index * env2 + op3 * p.op3Index * env3);
          if (p.subMix > 0) sig = sig * (1 - p.subMix * 0.4) + Math.sin(phSub) * p.subMix * 0.55;
        } else if (p.mode === 'fm_parallel') {
          const op2 = Math.sin(ph2 + fbPrev * p.op2Feedback);
          fbPrev = op2;
          const c1 = Math.sin(ph1 + op2 * p.op2Index * env2);
          const op3 = Math.sin(ph3);
          const c2 = Math.sin(phSub + op3 * p.op3Index * env3);
          sig = c1 * (1 - p.subMix * 0.45) + c2 * (0.3 + p.subMix * 0.7);
        } else {
          // snes_wave: Harmonic wavetable + subtle FM shimmer if op2Index > 0
          const fmMod = p.op2Index > 0 ? Math.sin(ph2) * (p.op2Index * 0.15) * env2 : 0;
          sig = sampleTable(tbl, ph1 + fmMod);
          if (p.subMix > 0) sig = sig * (1 - p.subMix * 0.35) + sampleTable(WAVETABLES.sine, phSub) * p.subMix * 0.5;
        }

        ph1 += dPh1;
        ph2 += dPh2;
        ph3 += dPh3;
        phSub += dPh1 * 0.5;

        // Apply resonant SVF filter with cutoff sweep
        const cut = Math.max(60, Math.min(18000, p.filterFreq * Math.pow(Math.max(60, p.filterEnd) / Math.max(60, p.filterFreq), u)));
        const f = Math.min(0.85, 2 * Math.sin(Math.PI * cut / SR));
        const hp = sig - lp - q * bp;
        bp += f * hp;
        lp += f * bp;
        const filtered = p.filterType === 'bp' ? bp : (p.filterType === 'hp' ? hp : lp);

        let mixed = filtered * env;

        // Layered 16-bit noise channel
        if (p.noiseMix > 0.001) {
          let ns = 0;
          if (p.noiseType === 'metal') {
            // 15-bit LFSR stepped at frequency proportional to noiseFreq
            if (rng() < Math.min(1, (p.noiseFreq * 2) / SR + 0.06)) {
              const bit = ((lfsr >> 0) ^ (lfsr >> 1)) & 1;
              lfsr = (lfsr >> 1) | (bit << 14);
            }
            ns = (lfsr & 1) ? 1 : -1;
          } else if (p.noiseType === 'pink') {
            const w = rng() * 2 - 1;
            pink0 = 0.997 * pink0 + w * 0.029;
            pink1 = 0.985 * pink1 + w * 0.032;
            pink2 = 0.950 * pink2 + w * 0.048;
            ns = (pink0 + pink1 + pink2 + w * 0.18) * 1.4;
          } else {
            ns = rng() * 2 - 1;
          }
          const nCut = Math.max(80, Math.min(18000, p.noiseFreq * Math.pow(Math.max(80, p.noiseEnd) / Math.max(80, p.noiseFreq), Math.min(1, t / noiseDec))));
          const nf = Math.min(0.85, 2 * Math.sin(Math.PI * nCut / SR));
          const nHp = ns - nLp - 0.7 * nBp;
          nBp += nf * nHp;
          nLp += nf * nBp;
          const nEnv = Math.exp(-t * 4.5 / noiseDec) * (i < 60 ? i / 60 : 1);
          mixed += nLp * nEnv * p.noiseMix;
        }

        dst[idx] += mixed;
      }
    }
  }

  // Apply SNES stereo damped echo + bit-depth & sample-rate crush + drive + -1dBFS normalize
  function finalizeHardwareBus(outL, outR, opts) {
    const len = outL.length;

    // 1. SNES-style damped stereo feedback echo (L/R slightly cross-offset)
    if (opts.echoMix > 0.005) {
      const dL = Math.max(64, Math.floor((opts.echoMs / 1000) * SR));
      const dR = Math.max(64, Math.floor(((opts.echoMs * 1.07) / 1000) * SR));
      const fb = Math.min(0.75, Math.max(0, opts.echoFb));
      const wet = Math.min(0.75, Math.max(0, opts.echoMix));
      const bufL = new Float32Array(dL);
      const bufR = new Float32Array(dR);
      let pL = 0, pR = 0, dampL = 0, dampR = 0;
      const dampA = 0.42; // SNES SPC700 warm echo rolloff
      for (let i = 0; i < len; i++) {
        const tapL = bufL[pL];
        const tapR = bufR[pR];
        dampL = dampL + dampA * (tapL - dampL);
        dampR = dampR + dampA * (tapR - dampR);
        bufL[pL] = outL[i] + dampR * fb;
        bufR[pR] = outR[i] + dampL * fb;
        outL[i] = outL[i] * (1 - wet * 0.35) + dampL * wet;
        outR[i] = outR[i] * (1 - wet * 0.35) + dampR * wet;
        if (++pL >= dL) pL = 0;
        if (++pR >= dR) pR = 0;
      }
    }

    // 2. Sample-rate decimation & bit-depth quantization
    const targetSr = Math.max(4000, Math.min(SR, opts.sampleRateCrush || SR));
    const bits = Math.max(4, Math.min(16, Math.round(opts.bitDepth || 16)));
    const holdStep = SR / targetSr;
    const levels = bits < 16 ? Math.pow(2, bits - 1) : 0;

    if (holdStep > 1.05 || levels > 0) {
      for (const ch of [outL, outR]) {
        let acc = 0, held = 0;
        for (let i = 0; i < len; i++) {
          if (holdStep > 1.05) {
            if (acc <= 0) {
              held = ch[i];
              acc += holdStep;
            }
            acc -= 1;
            ch[i] = held;
          }
          if (levels > 0) {
            ch[i] = Math.round(ch[i] * levels) / levels;
          }
        }
      }
    }

    // 3. DC block + Peak normalize + Soft drive + -1dBFS + Silence tail trim + 12ms fade-out
    let peak = 1e-9;
    for (const ch of [outL, outR]) {
      let x1 = 0, y1 = 0;
      for (let i = 0; i < len; i++) {
        const y = ch[i] - x1 + 0.9995 * y1;
        x1 = ch[i];
        y1 = y;
        ch[i] = y;
        peak = Math.max(peak, Math.abs(y));
      }
    }
    const drive = 1 + Math.max(0, opts.drive || 0);
    const normK = Math.tanh(drive);
    const targetPeak = Math.pow(10, -1 / 20); // -1 dBFS = 0.89125
    let lastActive = 0;
    for (const ch of [outL, outR]) {
      for (let i = 0; i < len; i++) {
        const v = Math.tanh(drive * (ch[i] / peak)) / normK * targetPeak;
        ch[i] = v;
        if (Math.abs(v) > 0.0025) lastActive = Math.max(lastActive, i);
      }
    }
    const trimmedLen = opts.preserveLoop
      ? len
      : Math.max(Math.min(len, 882), Math.min(len, lastActive + Math.floor(0.03 * SR)));
    const fade = opts.preserveLoop ? 0 : Math.min(trimmedLen >> 2, Math.floor(0.015 * SR));
    const buf = new AudioBuffer({ numberOfChannels: 2, length: trimmedLen, sampleRate: SR });
    for (let c = 0; c < 2; c++) {
      const src = c === 0 ? outL : outR;
      const dst = new Float32Array(trimmedLen);
      for (let i = 0; i < trimmedLen; i++) {
        const f = fade > 0 && i >= trimmedLen - fade ? (trimmedLen - i) / fade : 1;
        dst[i] = src[i] * f;
      }
      buf.copyToChannel(dst, c);
    }
    return buf;
  }

  function render16Bit(params, seed = 7) {
    const p = { ...DEFAULT_16BIT, ...params };
    const rng = mulberry32(seed);
    const steps = parseArpSequence(p.arpNotes);
    const stepSec = Math.max(0.02, (p.arpStepMs || 75) / 1000);
    const voiceDur = p.attack + p.decay + p.hold + p.release;
    const echoTail = p.echoMix > 0.005 ? Math.min(1.2, (p.echoMs / 1000) * (2 + p.echoFb * 7)) : 0.04;
    const totalSec = Math.min(6.0, (steps.length - 1) * stepSec + voiceDur + echoTail + 0.06);
    const totalSamples = Math.max(441, Math.ceil(totalSec * SR));

    const outL = new Float32Array(totalSamples);
    const outR = new Float32Array(totalSamples);

    steps.forEach((chord, stepIdx) => {
      const startSample = Math.floor(stepIdx * stepSec * SR);
      const isLast = stepIdx === steps.length - 1;
      const chordScale = 1 / Math.sqrt(chord.length);
      for (const semi of chord) {
        const freq = p.baseFreq * Math.pow(2, semi / 12);
        const tmpL = new Float32Array(totalSamples);
        const tmpR = new Float32Array(totalSamples);
        renderVoiceInto(tmpL, tmpR, startSample, freq, p, rng, stepSec * 0.9, isLast);
        for (let i = startSample; i < totalSamples; i++) {
          outL[i] += tmpL[i] * chordScale;
          outR[i] += tmpR[i] * chordScale;
        }
      }
    });

    return finalizeHardwareBus(outL, outR, p);
  }

  // Post-FX processor for Web Audio OK recipes (pitch/speed resample, LP/HP tone, echo, crush, drive)
  const DEFAULT_POST_FX = {
    pitchSemi: 0,
    speed: 1.0,
    toneLp: 18000,
    toneHp: 20,
    crushBits: 16,
    crushRate: 44100,
    echoMix: 0,
    echoMs: 85,
    echoFb: 0.35,
    drive: 0,
  };

  function isNeutralFX(fx) {
    return (
      Math.abs((fx.pitchSemi || 0)) < 0.01 &&
      Math.abs((fx.speed || 1) - 1) < 0.005 &&
      (fx.toneLp || 18000) >= 17500 &&
      (fx.toneHp || 20) <= 25 &&
      (fx.crushBits || 16) >= 16 &&
      (fx.crushRate || 44100) >= 43500 &&
      (fx.echoMix || 0) <= 0.005 &&
      (fx.drive || 0) <= 0.01
    );
  }

  function applyPostFX(buffer, rawFx) {
    const fx = { ...DEFAULT_POST_FX, ...rawFx };
    if (isNeutralFX(fx)) return buffer;

    const rateMul = Math.pow(2, fx.pitchSemi / 12) * Math.max(0.4, Math.min(2.5, fx.speed));
    const inSr = buffer.sampleRate || SR;
    const step = rateMul * (inSr / SR);
    const inLen = buffer.length;
    const inL = buffer.getChannelData(0);
    const inR = buffer.numberOfChannels > 1 ? buffer.getChannelData(1) : inL;

    const resampledLen = Math.max(220, Math.min(SR * 30, Math.floor(inLen / step)));
    const echoTail = (!fx.preserveLoop && fx.echoMix > 0.005)
      ? Math.floor(Math.min(1.0, (fx.echoMs / 1000) * (2 + fx.echoFb * 5)) * SR)
      : 0;
    const outLen = resampledLen + echoTail;
    const outL = new Float32Array(outLen);
    const outR = new Float32Array(outLen);

    // Linear interpolation resample (handles any source sample rate cleanly)
    for (let i = 0; i < resampledLen; i++) {
      const pos = i * step;
      const i0 = Math.min(inLen - 1, pos | 0);
      const i1 = Math.min(inLen - 1, i0 + 1);
      const f = pos - i0;
      outL[i] = inL[i0] + (inL[i1] - inL[i0]) * f;
      outR[i] = inR[i0] + (inR[i1] - inR[i0]) * f;
    }

    // Tone LP & HP one-pole / SVF filters
    if (fx.toneLp < 17500 || fx.toneHp > 25) {
      const lpA = Math.exp(-PI2 * Math.max(150, fx.toneLp) / SR);
      const hpA = Math.exp(-PI2 * Math.min(6000, fx.toneHp) / SR);
      for (const ch of [outL, outR]) {
        let lpY = 0, hpX = 0, hpY = 0;
        for (let i = 0; i < outLen; i++) {
          let x = ch[i];
          if (fx.toneLp < 17500) {
            lpY = (1 - lpA) * x + lpA * lpY;
            x = lpY;
          }
          if (fx.toneHp > 25) {
            const y = hpA * (hpY + x - hpX);
            hpX = x;
            hpY = y;
            x = y;
          }
          ch[i] = x;
        }
      }
    }

    return finalizeHardwareBus(outL, outR, {
      echoMix: fx.echoMix,
      echoMs: fx.echoMs,
      echoFb: fx.echoFb,
      sampleRateCrush: fx.crushRate,
      bitDepth: fx.crushBits,
      drive: fx.drive,
      preserveLoop: !!fx.preserveLoop,
    });
  }

  function mutate16Bit(params, locks = {}) {
    const out = { ...params };
    const jitter = (k, span, min, max, round = false) => {
      if (locks[k]) return;
      let v = out[k] + (Math.random() * 2 - 1) * span;
      v = Math.max(min, Math.min(max, v));
      out[k] = round ? Math.round(v) : Number(v.toFixed(3));
    };
    jitter('baseFreq', out.baseFreq * 0.16, 45, 2800, true);
    jitter('pitchEnd', 5, -36, 36, true);
    jitter('op2Ratio', 0.45, 0.25, 10);
    jitter('op2Index', 1.2, 0, 12);
    jitter('op2Decay', 0.08, 0.02, 1.2);
    jitter('op2Feedback', 0.22, 0, 1.4);
    jitter('op3Ratio', 0.6, 0.25, 10);
    jitter('op3Index', 1.0, 0, 10);
    jitter('attack', 0.015, 0.001, 0.3);
    jitter('decay', 0.08, 0.02, 1.2);
    jitter('release', 0.08, 0.02, 1.2);
    jitter('filterFreq', out.filterFreq * 0.2, 200, 16000, true);
    jitter('filterEnd', out.filterEnd * 0.2, 150, 16000, true);
    jitter('chorus', 0.12, 0, 1);
    jitter('echoMix', 0.08, 0, 0.6);
    return out;
  }

  function randomize16Bit(locks = {}, current = DEFAULT_16BIT) {
    const modes = ['fm_stack', 'fm_dual', 'fm_parallel', 'snes_wave'];
    const waves = Object.keys(WAVE_HARMONICS);
    const nTypes = ['white', 'pink', 'metal'];
    const ratios = [0.5, 1, 1.41, 1.5, 2, 2.76, 3, 3.5, 4, 5.4];
    const arps = ['', '', '', '0,7', '0,4,7', '0,4,7,12', '0,-5', '0,5,12'];
    const pick = arr => arr[Math.floor(Math.random() * arr.length)];
    const r = (a, b) => a + Math.random() * (b - a);
    const next = {
      mode: pick(modes),
      wavePreset: pick(waves),
      baseFreq: Math.round(80 * Math.pow(22, Math.random())),
      pitchEnd: Math.round(r(-24, 24)),
      pitchCurve: Number(r(0.3, 2.0).toFixed(2)),
      vibRate: Math.random() < 0.4 ? Math.round(r(4, 30)) : 0,
      vibDepth: Math.random() < 0.4 ? Math.round(r(10, 95)) : 0,
      arpNotes: pick(arps),
      arpStepMs: Math.round(r(45, 130)),
      op2Ratio: pick(ratios),
      op2Index: Number(r(0.8, 7.5).toFixed(2)),
      op2Decay: Number(r(0.04, 0.4).toFixed(2)),
      op2Feedback: Number(r(0, 1.1).toFixed(2)),
      op3Ratio: pick(ratios),
      op3Index: Number(r(0, 5.0).toFixed(2)),
      op3Decay: Number(r(0.03, 0.3).toFixed(2)),
      subMix: Number(r(0, 0.6).toFixed(2)),
      attack: Number(r(0.001, 0.04).toFixed(3)),
      decay: Number(r(0.05, 0.32).toFixed(2)),
      sustain: Number(r(0.05, 0.65).toFixed(2)),
      hold: Number(r(0.02, 0.2).toFixed(2)),
      release: Number(r(0.06, 0.4).toFixed(2)),
      filterType: Math.random() < 0.8 ? 'lp' : 'bp',
      filterFreq: Math.round(r(1800, 13000)),
      filterEnd: Math.round(r(400, 7500)),
      filterRes: Number(r(0.05, 0.55).toFixed(2)),
      noiseMix: Math.random() < 0.45 ? Number(r(0.15, 0.75).toFixed(2)) : 0,
      noiseType: pick(nTypes),
      noiseFreq: Math.round(r(1200, 8000)),
      noiseEnd: Math.round(r(300, 3500)),
      noiseDecay: Number(r(0.05, 0.4).toFixed(2)),
      chorus: Number(r(0.1, 0.65).toFixed(2)),
      echoMix: Number(r(0.05, 0.35).toFixed(2)),
      echoMs: Math.round(r(55, 130)),
      echoFb: Number(r(0.2, 0.48).toFixed(2)),
      sampleRateCrush: pick([44100, 32000, 32000, 22050, 16000]),
      bitDepth: pick([16, 16, 12, 10]),
      drive: Number(r(0.1, 1.6).toFixed(2)),
    };
    for (const k of Object.keys(locks)) {
      if (locks[k] && k in current) next[k] = current[k];
    }
    return next;
  }

  global.Retro16 = {
    DEFAULT_16BIT,
    PRESETS_16BIT,
    DEFAULT_POST_FX,
    WAVETABLES,
    render16Bit,
    applyPostFX,
    mutate16Bit,
    randomize16Bit,
  };
})(window);
