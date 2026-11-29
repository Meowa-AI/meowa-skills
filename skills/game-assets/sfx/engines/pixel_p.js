// P 路线 · 像素 / 8-bit：jsfxr（Unlicense）预设 + 覆盖参数，ZzFX（MIT）手写参数；随机数种子化，可复现。
// 条目格式：[说明, 'j', 预设, 种子, 覆盖参数] | [说明, 'z', zzfx参数] | [说明, 'zs', [[起始秒, zzfx参数], ...]]
// ZzFX 参数顺序：volume, randomness, frequency, attack, sustain, release, shape(0正弦1三角2锯齿3tan4噪声), shapeCurve,
//   slide, deltaSlide, pitchJump, pitchJumpTime, repeatTime, noise, modulation, bitCrush, delay, sustainVolume, decay, tremolo, filter

export const T = { // 目标时长（清单）
  ui_click: .1, ui_hover: .1, ui_toggle: .15, ui_open: .3, ui_close: .3, ui_confirm: .4, ui_back: .3, ui_error: .4, ui_notify: .6, ui_swipe: .3, ui_type: .1, ui_tick: .15,
  rw_coin_pickup: .4, rw_coin_drop: .8, rw_gem: .5, rw_item: .4, rw_levelup: 1.2, rw_achievement: 1.5, rw_quest_done: 1.2, rw_chest: 1.2, rw_star: .5, rw_combo: .4,
  act_jump: .3, act_double_jump: .3, act_land: .3, act_dash: .4, act_roll: .5, act_hurt: .4,
  mel_sword_swing: .35, mel_sword_hit: .4, mel_dagger: .3, mel_axe: .5, mel_hammer: .5, mel_punch: .3, mel_block: .5,
  rng_bow: .4, rng_arrow_hit: .3, rng_pistol: .5, rng_rifle: .6, rng_shotgun: .8, rng_laser: .4, rng_empty: .2,
  mag_fireball: .8, mag_ice: .8, mag_lightning: .8, mag_heal: 1, mag_shield: .8, mag_teleport: .8, mag_poison: 1, mag_buff: .8,
  dst_explosion_s: .6, dst_explosion_l: 1.5, dst_wood: .6, dst_rock: .6, dst_metal: .5,
  crt_monster: 1, crt_slime: .3, crt_zombie: 1.5, veh_motorcycle: 2, veh_car: 4, veh_heli: 4,
  flow_start: 1, flow_win: 2, flow_lose: 2, flow_pause: .4, flow_countdown: 3, flow_record: 1.5,
  // v2
  life_alarm_clock: 2, cook_oven_ding: .8, biz_register: 1, biz_counter_bell: .6, biz_build_done: 1.2, cbt_crit: .6, plant_bloom: 1, plant_mushroom: .4,
};

// 音符 → Hz
const n = k => 440 * Math.pow(2, (k - 69) / 12);
// ZzFX 单音（方波感：shape 2/3），用于旋律序列
const note = (k, d = .08, shape = 2, vol = .6) => [vol, 0, n(k), 0, d, .05, shape, 1];

export const SOUNDS_P = {
  // ---------- 1 UI ----------
  ui_click: [
    ['jsfxr blipSelect（低通柔化尾音）', 'j', 'blipSelect', 11, { p_env_decay: .1, p_env_sustain: .04, p_lpf_freq: .45, p_hpf_freq: .05 }],
    ['jsfxr click', 'j', 'click', 3, {}],
    ['ZzFX 短 tick', 'z', [1, 0, 1200, 0, .005, .03, 1, 2]],
  ],
  ui_hover: [
    ['jsfxr 高音 blip', 'j', 'blipSelect', 21, { p_base_freq: .7, p_env_sustain: .03, p_env_decay: .06 }],
    ['ZzFX 正弦轻点', 'z', [.5, 0, 2000, 0, .005, .02, 0]],
    ['ZzFX 三角上滑', 'z', [.6, 0, 1500, 0, .01, .03, 1, 1, 30]],
  ],
  ui_toggle: [
    ['jsfxr 双 blip（琶音）', 'j', 'blipSelect', 5, { p_arp_mod: .4, p_arp_speed: .55, p_env_sustain: .12, p_env_decay: .1 }],
    ['ZzFX 跳音', 'z', [1, 0, 600, 0, .03, .04, 2, 1, 0, 0, 300, .04]],
    ['ZzFX 噪声 click', 'z', [1, 0, 900, 0, .005, .05, 4, 1, 0, 0, 0, 0, 0, .3]],
  ],
  ui_open: [
    ['jsfxr powerUp 短', 'j', 'powerUp', 8, { p_env_sustain: .15, p_env_decay: .2, p_repeat_speed: 0 }],
    ['ZzFX 上滑', 'z', [1, 0, 300, .01, .08, .1, 1, 1, 40]],
    ['ZzFX 两音上行', 'z', [1, 0, 500, 0, .06, .08, 2, 1, 0, 0, 250, .06]],
  ],
  ui_close: [
    ['jsfxr 下滑 blip', 'j', 'blipSelect', 9, { p_freq_ramp: -.3, p_env_sustain: .15, p_env_decay: .15 }],
    ['ZzFX 下滑', 'z', [1, 0, 900, .01, .08, .1, 1, 1, -40]],
    ['ZzFX 两音下行', 'z', [1, 0, 750, 0, .06, .08, 2, 1, 0, 0, -250, .06]],
  ],
  ui_confirm: [
    ['jsfxr pickupCoin（琶音）', 'j', 'pickupCoin', 2, { p_arp_mod: .3, p_arp_speed: .6 }],
    ['ZzFX 双音确认', 'z', [1, 0, n(72), 0, .1, .15, 2, 1, 0, 0, n(79) - n(72), .08]],
    ['ZzFX 序列 C-E-G', 'zs', [[0, note(72, .04)], [.06, note(76, .04)], [.12, note(79, .12)]]],
  ],
  ui_back: [
    ['jsfxr 下行 blip', 'j', 'blipSelect', 14, { p_freq_ramp: -.2, p_arp_mod: -.3, p_arp_speed: .6, p_env_sustain: .12, p_env_decay: .12 }],
    ['ZzFX 下行双音', 'z', [1, 0, n(79), 0, .06, .1, 2, 1, 0, 0, n(72) - n(79), .06]],
    ['ZzFX 闷 blip', 'z', [1, 0, 300, 0, .04, .1, 1, 1, -5]],
  ],
  ui_error: [
    ['jsfxr 低方波蜂鸣', 'j', 'blipSelect', 7, { wave_type: 0, p_duty: .5, p_base_freq: .2, p_env_sustain: .25, p_env_decay: .15, p_repeat_speed: .55 }],
    ['ZzFX 双响低嗡', 'z', [1, 0, 150, 0, .05, .05, 2, 1, 0, 0, 0, 0, .12]],
    ['ZzFX 锯齿下滑', 'z', [1, 0, 220, 0, .15, .15, 2, 2, -3]],
  ],
  ui_notify: [
    ['jsfxr 提示音', 'j', 'pickupCoin', 31, { wave_type: 2, p_env_sustain: .2, p_env_decay: .35 }],
    ['ZzFX 叮咚', 'z', [1, 0, n(88), 0, .08, .3, 0, 1, 0, 0, n(93) - n(88), .12]],
    ['ZzFX 序列三音', 'zs', [[0, [.8, 0, n(84), 0, .05, .2, 1, 1]], [.1, [.8, 0, n(88), 0, .05, .2, 1, 1]], [.2, [.8, 0, n(91), 0, .05, .3, 1, 1]]]],
  ],
  ui_swipe: [
    ['jsfxr 噪声扫', 'j', 'explosion', 12, { p_base_freq: .5, p_freq_ramp: .2, p_env_sustain: .1, p_env_decay: .2, p_env_punch: 0, p_repeat_speed: 0, p_hpf_freq: .3 }],
    ['ZzFX 噪声 swish', 'z', [.7, 0, 1000, .05, .05, .15, 4, 1, 20, 0, 0, 0, 0, 0, 0, 0, 0, .5, 0, 0, 2000]],
    ['ZzFX 正弦快扫', 'z', [.7, 0, 400, .02, .05, .1, 0, 1, 50]],
  ],
  ui_type: [
    ['jsfxr 极短 blip', 'j', 'blipSelect', 41, { p_env_sustain: .04, p_env_decay: .05 }],
    ['ZzFX 打字 tick', 'z', [.8, 0, 700, 0, .01, .02, 2, 1]],
    ['ZzFX 噪声键', 'z', [1, 0, 2000, 0, .005, .02, 4]],
  ],
  ui_tick: [
    ['jsfxr click 计时', 'j', 'click', 17, {}],
    ['ZzFX 正弦 tick', 'z', [1, 0, 1000, 0, .02, .04, 0]],
    ['ZzFX 方波 beep', 'z', [.7, 0, 880, 0, .05, .02, 2, 1]],
  ],

  // ---------- 2 奖励 ----------
  rw_coin_pickup: [
    ['jsfxr pickupCoin', 'j', 'pickupCoin', 7, {}],
    ['jsfxr pickupCoin（变体）', 'j', 'pickupCoin', 104, {}],
    ['ZzFX 金币', 'z', [1, 0, 1675, 0, .06, .24, 1, 1.82, 0, 0, 837, .06]],
  ],
  rw_coin_drop: [
    ['jsfxr 金币弹跳（重复）', 'j', 'pickupCoin', 23, { p_repeat_speed: .55, p_env_sustain: .2, p_env_decay: .45, p_arp_mod: 0 }],
    ['ZzFX 叮当回落', 'z', [1, 0, 1800, 0, .02, .15, 1, 1.5, 0, 0, 0, 0, .1, 0, 0, 0, 0, .3]],
    ['ZzFX 序列三枚', 'zs', [[0, [1, 0, 1700, 0, .01, .12, 1, 2]], [.14, [.7, 0, 1900, 0, .01, .1, 1, 2]], [.24, [.45, 0, 1600, 0, .01, .08, 1, 2]], [.31, [.25, 0, 1800, 0, .01, .06, 1, 2]]]],
  ],
  rw_gem: [
    ['jsfxr 高音 coin', 'j', 'pickupCoin', 52, { p_base_freq: .75, p_arp_mod: .4, p_arp_speed: .6 }],
    ['ZzFX 闪亮宝石', 'z', [1, 0, 1500, 0, .05, .3, 0, 1, 0, 0, 1000, .05, 0, 0, 0, 0, .08, .3]],
    ['ZzFX 序列四音上行', 'zs', [[0, note(84, .03, 1)], [.05, note(88, .03, 1)], [.1, note(91, .03, 1)], [.15, note(96, .15, 1)]]],
  ],
  rw_item: [
    ['jsfxr powerUp 短', 'j', 'powerUp', 19, { p_env_sustain: .15, p_env_decay: .2 }],
    ['ZzFX 拾取', 'z', [1, 0, 400, 0, .05, .15, 1, 1, 20, 0, 300, .05]],
    ['jsfxr jump 拾取', 'j', 'jump', 33, { p_freq_ramp: .3 }],
  ],
  rw_levelup: [
    ['jsfxr powerUp（重复）', 'j', 'powerUp', 4, { p_repeat_speed: .5, p_freq_ramp: .25, p_env_sustain: .45, p_env_decay: .4 }],
    ['ZzFX powerUp', 'z', [1, 0, 300, .01, .25, .25, 1, 1, 0, 0, 200, .06, .06]],
    ['ZzFX 序列琶音', 'zs', [[0, note(72, .05)], [.07, note(76, .05)], [.14, note(79, .05)], [.21, note(84, .05)], [.28, note(88, .05)], [.35, note(91, .35)]]],
  ],
  rw_achievement: [
    ['jsfxr 合成和弦 sting', 'j', 'powerUp', 66, { p_repeat_speed: 0, p_vib_strength: .2, p_vib_speed: .5, p_env_sustain: .5, p_env_decay: .5, p_arp_mod: .5, p_arp_speed: .6 }],
    ['ZzFX 序列号角', 'zs', [[0, note(67, .06)], [.1, note(72, .06)], [.2, note(76, .06)], [.3, note(79, .5)], [.3, note(76, .5, 1, .4)]]],
    ['ZzFX 颤音上扬', 'z', [1, 0, 500, .02, .4, .4, 1, 1, 3, 0, 250, .1, 0, 0, 0, 0, 0, .7, 0, .1]],
  ],
  rw_quest_done: [
    ['jsfxr powerUp 慢', 'j', 'powerUp', 45, { p_repeat_speed: .6, p_env_sustain: .4, p_env_decay: .45, p_freq_ramp: .12 }],
    ['ZzFX 序列 IV-V-I', 'zs', [[0, note(65, .1, 1)], [.15, note(67, .1, 1)], [.3, note(72, .45, 1)], [.3, note(76, .45, 1, .4)]]],
    ['ZzFX 叮-叮-叮', 'z', [1, 0, n(76), 0, .05, .3, 1, 1, 0, 0, n(79) - n(76), .12, .24]],
  ],
  rw_chest: [
    ['jsfxr 噪声开锁 + 上扬', 'j', 'powerUp', 77, { p_repeat_speed: .45, p_env_sustain: .45, p_env_decay: .45 }],
    ['ZzFX 序列：咔 + 琶音', 'zs', [[0, [1, 0, 200, 0, .02, .06, 4, 1]], [.15, note(72, .04, 1)], [.2, note(76, .04, 1)], [.25, note(79, .04, 1)], [.3, note(84, .3, 1)]]],
    ['ZzFX 宝藏闪光', 'z', [1, 0, 600, .05, .3, .4, 0, 1, 10, 0, 400, .08, 0, 0, 0, 0, .1, .6]],
  ],
  rw_star: [
    ['jsfxr 高音 coin', 'j', 'pickupCoin', 88, { p_base_freq: .65 }],
    ['ZzFX 星星', 'z', [1, 0, n(93), 0, .05, .25, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, .06, .4]],
    ['jsfxr blip 上行', 'j', 'blipSelect', 61, { p_arp_mod: .5, p_arp_speed: .55, p_env_sustain: .15, p_env_decay: .2 }],
  ],
  rw_combo: [
    ['jsfxr powerUp 快', 'j', 'powerUp', 95, { p_env_sustain: .12, p_env_decay: .15, p_freq_ramp: .35, p_repeat_speed: 0 }],
    ['ZzFX 连击上滑', 'z', [1, 0, 600, 0, .06, .1, 2, 1, 30]],
    ['ZzFX 双跳音', 'z', [1, 0, n(86), 0, .04, .1, 2, 1, 0, 0, n(93) - n(86), .04]],
  ],

  // ---------- 3 动作 ----------
  act_jump: [
    ['jsfxr jump（低通降噪）', 'j', 'jump', 7, { p_lpf_freq: .4, p_hpf_freq: 0 }],
    ['jsfxr jump（变体）', 'j', 'jump', 58, {}],
    ['ZzFX 跳跃', 'z', [1, 0, 250, .01, .05, .15, 1, 1, 12]],
  ],
  act_double_jump: [
    ['jsfxr 高音 jump', 'j', 'jump', 26, { p_base_freq: .5, p_freq_ramp: .3 }],
    ['ZzFX 二段跳', 'z', [1, 0, 400, .01, .04, .1, 1, 1, 18, 0, 0, 0, .05]],
    ['ZzFX 空气跳', 'z', [.8, 0, 500, 0, .05, .12, 0, 1, 25, 0, 0, 0, 0, .3]],
  ],
  act_land: [
    ['jsfxr 噪声落地', 'j', 'hitHurt', 13, { wave_type: 3, p_base_freq: .15, p_env_decay: .15 }],
    ['ZzFX 闷落地', 'z', [1.5, 0, 90, 0, .02, .12, 4, 1, -2]],
    ['ZzFX 正弦 thud', 'z', [1.5, 0, 120, 0, .02, .1, 0, 1, -8]],
  ],
  act_dash: [
    ['jsfxr 噪声冲刺', 'j', 'explosion', 44, { p_base_freq: .45, p_freq_ramp: .15, p_env_sustain: .12, p_env_decay: .25, p_repeat_speed: 0 }],
    ['ZzFX 冲刺', 'z', [1, 0, 200, .02, .08, .15, 4, 1, 20]],
    ['jsfxr laser 冲', 'j', 'laserShoot', 22, { p_freq_ramp: .3 }],
  ],
  act_roll: [
    ['jsfxr 噪声翻滚', 'j', 'explosion', 63, { p_base_freq: .25, p_freq_ramp: 0, p_env_sustain: .2, p_env_decay: .3, p_vib_strength: .5, p_vib_speed: .5 }],
    ['ZzFX 翻滚', 'z', [1, 0, 150, .05, .15, .15, 4, 1, 0, 0, 0, 0, .08]],
    ['ZzFX 下滑颤', 'z', [1, 0, 300, .02, .15, .15, 1, 1, -5, 0, 0, 0, 0, 0, 30]],
  ],
  act_hurt: [
    ['jsfxr hitHurt', 'j', 'hitHurt', 7, {}],
    ['jsfxr hitHurt（变体）', 'j', 'hitHurt', 90, {}],
    ['ZzFX 受伤', 'z', [1.5, 0, 220, 0, .02, .15, 4, 2, -3, 0, 0, 0, 0, 1, 0, 0, 0, .6]],
  ],

  // ---------- 4 近战 ----------
  mel_sword_swing: [
    ['jsfxr 噪声挥', 'j', 'explosion', 81, { p_base_freq: .6, p_freq_ramp: -.2, p_env_sustain: .08, p_env_decay: .2, p_env_punch: 0, p_repeat_speed: 0 }],
    ['ZzFX 挥砍', 'z', [1, 0, 400, .01, .05, .12, 4, 1, 20, 0, 0, 0, 0, .5]],
    ['ZzFX 高噪声 swish', 'z', [.8, 0, 1200, .03, .04, .1, 4, 1, -10]],
  ],
  mel_sword_hit: [
    ['jsfxr hitHurt 锯齿', 'j', 'hitHurt', 12, { wave_type: 1, p_duty: 1 }],
    ['ZzFX 斩击', 'z', [1.5, 0, 500, 0, .03, .15, 3, 1, -10, 0, 0, 0, 0, .5]],
    ['jsfxr 噪声命中', 'j', 'hitHurt', 39, { wave_type: 3 }],
  ],
  mel_dagger: [
    ['jsfxr 短 hit', 'j', 'hitHurt', 56, { p_env_decay: .12 }],
    ['ZzFX 刺', 'z', [1, 0, 1500, 0, .02, .06, 4, 1, -20]],
    ['jsfxr laser 刺', 'j', 'laserShoot', 70, { p_env_sustain: .05, p_env_decay: .15 }],
  ],
  mel_axe: [
    ['jsfxr 低噪声劈', 'j', 'explosion', 15, { p_base_freq: .2, p_env_sustain: .1, p_env_decay: .3, p_repeat_speed: 0 }],
    ['ZzFX 劈砍', 'z', [2, 0, 150, 0, .05, .2, 4, 1, -5, 0, 0, 0, 0, .5, 0, .1]],
    ['jsfxr hitHurt 低', 'j', 'hitHurt', 27, { p_base_freq: .2 }],
  ],
  mel_hammer: [
    ['jsfxr 重锤', 'j', 'explosion', 92, { p_base_freq: .1, p_env_sustain: .12, p_env_decay: .32, p_repeat_speed: 0, p_env_punch: .7 }],
    ['ZzFX 重击', 'z', [2, 0, 70, 0, .05, .25, 4, 1, -2, 0, 0, 0, 0, 1, 0, .2]],
    ['ZzFX 正弦重落', 'z', [2, 0, 150, 0, .03, .25, 0, 1, -10, 0, 0, 0, 0, .4]],
  ],
  mel_punch: [
    ['jsfxr 拳', 'j', 'hitHurt', 48, { wave_type: 3, p_base_freq: .25, p_env_decay: .12 }],
    ['ZzFX 拳击', 'z', [1.5, 0, 180, 0, .02, .1, 4, 1, -5, 0, 0, 0, 0, .8]],
    ['ZzFX tan 拳', 'z', [1.5, 0, 200, 0, .02, .08, 3, 1, -10]],
  ],
  mel_block: [
    ['jsfxr click 格挡', 'j', 'click', 30, {}],
    ['ZzFX 格挡', 'z', [1.5, 0, 600, 0, .01, .2, 3, 1, 0, 0, 0, 0, 0, .3, 30, 0, 0, .5, .05]],
    ['ZzFX 金属叮', 'z', [1, 0, 900, 0, .01, .2, 1, 1, 0, 0, 0, 0, 0, 0, 55]],
  ],

  // ---------- 5 远程 ----------
  rng_bow: [
    ['jsfxr 弓（laser 改）', 'j', 'laserShoot', 37, { p_base_freq: .35, p_env_sustain: .05, p_env_decay: .2 }],
    ['ZzFX 弓弦', 'z', [1, 0, 200, 0, .02, .15, 1, 1, 5, 0, 0, 0, 0, .2]],
    ['ZzFX 箭 swish', 'z', [.8, 0, 800, 0, .05, .12, 4, 1, -15]],
  ],
  rng_arrow_hit: [
    ['jsfxr 中靶', 'j', 'hitHurt', 61, { wave_type: 0, p_duty: .5, p_env_decay: .12 }],
    ['ZzFX 中靶', 'z', [1.5, 0, 300, 0, .01, .08, 3, 1, -20]],
    ['ZzFX 颤动', 'z', [1, 0, 180, 0, .02, .15, 1, 1, 0, 0, 0, 0, 0, 0, 40]],
  ],
  rng_pistol: [
    ['jsfxr 手枪', 'j', 'explosion', 50, { p_base_freq: .35, p_env_sustain: .08, p_env_decay: .25, p_repeat_speed: 0 }],
    ['ZzFX 手枪', 'z', [1.5, 0, 500, 0, .02, .2, 4, 1, -8, 0, 0, 0, 0, .5]],
    ['jsfxr laser 枪', 'j', 'laserShoot', 5, {}],
  ],
  rng_rifle: [
    ['jsfxr 步枪', 'j', 'explosion', 71, { p_base_freq: .3, p_env_sustain: .1, p_env_decay: .3, p_repeat_speed: 0, p_env_punch: .6 }],
    ['ZzFX 步枪', 'z', [2, 0, 300, 0, .03, .3, 4, 1, -5, 0, 0, 0, 0, .8, 0, .1]],
    ['ZzFX 连发 3 响', 'z', [1.5, 0, 400, 0, .02, .06, 4, 1, -5, 0, 0, 0, .1, .5]],
  ],
  rng_shotgun: [
    ['jsfxr 霰弹', 'j', 'explosion', 18, { p_base_freq: .2, p_env_sustain: .15, p_env_decay: .4, p_repeat_speed: 0, p_env_punch: .8 }],
    ['ZzFX 霰弹', 'z', [2, 0, 120, 0, .05, .45, 4, 1, -3, 0, 0, 0, 0, 1, 0, .2]],
    ['ZzFX 序列 爆+上膛', 'zs', [[0, [2, 0, 150, 0, .05, .3, 4, 1, -3, 0, 0, 0, 0, 1]], [.5, [1, 0, 800, 0, .01, .04, 4, 1]], [.6, [1, 0, 600, 0, .01, .05, 4, 1]]]],
  ],
  rng_laser: [
    ['jsfxr laserShoot', 'j', 'laserShoot', 7, {}],
    ['jsfxr laserShoot（变体）', 'j', 'laserShoot', 99, {}],
    ['ZzFX 激光', 'z', [1, 0, 900, 0, .02, .18, 2, 1, -15]],
  ],
  rng_empty: [
    ['jsfxr click 空膛', 'j', 'click', 55, { p_env_decay: .08 }],
    ['ZzFX 空膛', 'z', [1, 0, 1500, 0, .005, .02, 4, 1]],
    ['ZzFX 双 click', 'z', [1, 0, 1200, 0, .005, .015, 3, 1, 0, 0, 0, 0, .04]],
  ],

  // ---------- 6 魔法 ----------
  mag_fireball: [
    ['jsfxr 火球（噪声上扬）', 'j', 'explosion', 6, { p_base_freq: .3, p_freq_ramp: .1, p_env_attack: .2, p_env_sustain: .2, p_env_decay: .35, p_repeat_speed: 0 }],
    ['ZzFX 火球', 'z', [1.5, 0, 200, .1, .1, .35, 4, 1, 5, 0, 0, 0, 0, .8, 0, .1]],
    ['ZzFX 喷火', 'z', [1.5, 0, 100, .05, .3, .3, 4, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, .7, 0, .2]],
  ],
  mag_ice: [
    ['jsfxr 冰晶', 'j', 'pickupCoin', 74, { p_base_freq: .8, p_repeat_speed: .6, p_env_sustain: .3, p_env_decay: .35, p_vib_strength: .3, p_vib_speed: .7 }],
    ['ZzFX 冰冻', 'z', [1, 0, 2000, .02, .2, .3, 0, 1, -5, 0, 0, 0, 0, 0, 80, 0, .05]],
    ['ZzFX 冰碎', 'z', [1, 0, 3000, 0, .05, .3, 4, 1, -10, 0, 0, 0, .07, 0, 0, .3]],
  ],
  mag_lightning: [
    ['jsfxr 闪电', 'j', 'explosion', 28, { p_base_freq: .55, p_env_sustain: .2, p_env_decay: .4, p_vib_strength: .7, p_vib_speed: .8, p_repeat_speed: 0 }],
    ['ZzFX 雷击', 'z', [2, 0, 300, 0, .1, .4, 4, 1, -2, 0, 0, 0, 0, 2, 0, .3, 0, .5, 0, .3]],
    ['ZzFX 电流', 'z', [1, 0, 80, 0, .3, .2, 2, 1, 0, 0, 0, 0, 0, .5, 50, .1]],
  ],
  mag_heal: [
    ['jsfxr 治疗（上行重复）', 'j', 'powerUp', 37, { p_repeat_speed: .55, p_freq_ramp: .15, p_env_sustain: .45, p_env_decay: .5, wave_type: 2 }],
    ['ZzFX 治疗', 'z', [1, 0, 400, .1, .3, .4, 0, 1, 2, 0, 200, .1, 0, 0, 0, 0, .1, .6]],
    ['ZzFX 序列上行正弦', 'zs', [[0, [.8, 0, n(72), .02, .05, .2, 0]], [.12, [.8, 0, n(76), .02, .05, .2, 0]], [.24, [.8, 0, n(79), .02, .05, .2, 0]], [.36, [.8, 0, n(84), .02, .1, .4, 0]]]],
  ],
  mag_shield: [
    ['jsfxr 护盾', 'j', 'powerUp', 12, { p_env_attack: .2, p_env_sustain: .35, p_env_decay: .35, p_vib_strength: .4, p_vib_speed: .6, p_repeat_speed: 0 }],
    ['ZzFX 护盾嗡', 'z', [1, 0, 200, .1, .3, .3, 2, 1, 2, 0, 0, 0, 0, 0, 10, 0, 0, .7, 0, .2]],
    ['ZzFX 泡泡上扬', 'z', [1, 0, 300, .05, .2, .3, 0, 1, 20, 0, 0, 0, 0, 0, 0, 0, .05, .6]],
  ],
  mag_teleport: [
    ['jsfxr 传送', 'j', 'powerUp', 53, { p_vib_strength: .6, p_vib_speed: .7, p_freq_ramp: .3, p_env_sustain: .3, p_env_decay: .4, p_repeat_speed: 0 }],
    ['ZzFX 传送', 'z', [1, 0, 200, .05, .3, .3, 1, 1, 30, 0, 0, 0, 0, 0, 20]],
    ['ZzFX 消失下坠', 'z', [1, 0, 1500, 0, .2, .3, 2, 1, -30, 0, 0, 0, .05]],
  ],
  mag_poison: [
    ['jsfxr 毒（低颤噪声）', 'j', 'explosion', 40, { p_base_freq: .3, p_freq_ramp: 0, p_env_sustain: .35, p_env_decay: .4, p_vib_strength: .6, p_vib_speed: .4, p_repeat_speed: 0 }],
    ['ZzFX 冒泡', 'z', [1, 0, 200, 0, .05, .08, 0, 1, 15, 0, 0, 0, .1]],
    ['ZzFX 毒气', 'z', [1, 0, 300, .1, .5, .3, 4, 1, 0, 0, 0, 0, 0, .3, 5]],
  ],
  mag_buff: [
    ['jsfxr powerUp', 'j', 'powerUp', 7, {}],
    ['ZzFX buff', 'z', [1, 0, 200, .05, .3, .3, 2, 1, 15, 0, 0, 0, 0, 0, 0, 0, 0, .7, 0, .1]],
    ['jsfxr powerUp（变体）', 'j', 'powerUp', 81, {}],
  ],

  // ---------- 7 破坏 ----------
  dst_explosion_s: [
    ['jsfxr explosion 短', 'j', 'explosion', 7, { p_env_sustain: .15, p_env_decay: .3, p_repeat_speed: 0 }],
    ['jsfxr explosion（变体）', 'j', 'explosion', 64, { p_env_decay: .3, p_repeat_speed: 0 }],
    ['ZzFX 小爆', 'z', [2, 0, 100, 0, .05, .3, 4, 1, -.5, 0, 0, 0, 0, 1.5, 0, .2]],
  ],
  dst_explosion_l: [
    ['jsfxr 大爆', 'j', 'explosion', 3, { p_base_freq: .08, p_env_sustain: .35, p_env_decay: .65, p_env_punch: .8 }],
    ['ZzFX 大爆', 'z', [2, 0, 80, .01, .2, .6, 4, 1, -.5, 0, 0, 0, 0, 1.5, 0, .3, 0, .5]],
    ['ZzFX 长爆 + 回声', 'z', [2, 0, 60, .01, .3, .8, 4, 1, -.3, 0, 0, 0, 0, 2, 0, .4, .15, .4]],
  ],
  dst_wood: [
    ['jsfxr 木箱碎', 'j', 'explosion', 25, { p_base_freq: .35, p_env_sustain: .1, p_env_decay: .3, p_repeat_speed: .5 }],
    ['ZzFX 木碎', 'z', [1.5, 0, 300, 0, .03, .2, 4, 1, 0, 0, 0, 0, .05, .5]],
    ['ZzFX 劈裂', 'z', [1.5, 0, 500, 0, .05, .25, 3, 1, -10, 0, 0, 0, .06, .3]],
  ],
  dst_rock: [
    ['jsfxr 碎石', 'j', 'explosion', 86, { p_base_freq: .15, p_env_sustain: .12, p_env_decay: .35, p_repeat_speed: .45 }],
    ['ZzFX 石碎', 'z', [2, 0, 80, 0, .05, .3, 4, 1, 0, 0, 0, 0, .04, 1, 0, .3]],
    ['jsfxr 低 hit', 'j', 'hitHurt', 77, { wave_type: 3, p_base_freq: .15, p_env_decay: .25 }],
  ],
  dst_metal: [
    ['jsfxr 金属 click', 'j', 'click', 66, { p_env_attack: 0, p_env_decay: .25 }],
    ['ZzFX 金属撞', 'z', [1.5, 0, 500, 0, .02, .3, 3, 1, 0, 0, 0, 0, 0, .2, 45]],
    ['ZzFX 叮当', 'z', [1, 0, 1100, 0, .01, .3, 1, 1, 0, 0, 0, 0, 0, 0, 70, 0, 0, 0, 0, .2]],
  ],

  // ---------- 8 生物 ----------
  crt_monster: [
    ['jsfxr 低吼（颤音锯齿）', 'j', 'synth', 9, { wave_type: 1, p_base_freq: .12, p_freq_ramp: -.05, p_vib_strength: .5, p_vib_speed: .4, p_env_attack: .1, p_env_sustain: .45, p_env_decay: .35, p_lpf_freq: .3, p_lpf_ramp: 0, p_arp_mod: 0, p_hpf_freq: 0, p_hpf_ramp: 0 }],
    ['ZzFX 低吼', 'z', [2, 0, 60, .05, .5, .3, 2, 1, -1, 0, 0, 0, 0, .5, 15, .1]],
    ['ZzFX 咆哮噪声', 'z', [2, 0, 90, .1, .4, .4, 4, 1, -2, 0, 0, 0, 0, 1, 8, 0, 0, .7]],
  ],
  crt_slime: [
    ['jsfxr 弹跳', 'j', 'jump', 72, { p_base_freq: .25, p_freq_ramp: .2, p_lpf_freq: .5 }],
    ['ZzFX 史莱姆', 'z', [1, 0, 150, 0, .05, .15, 0, 1, 20, -1, 0, 0, 0, 0, 20]],
    ['ZzFX 噗叽', 'z', [1, 0, 300, 0, .03, .1, 1, 1, -20, 0, 0, 0, 0, 0, 30]],
  ],
  crt_zombie: [
    ['jsfxr 呻吟', 'j', 'synth', 17, { wave_type: 1, p_base_freq: .1, p_freq_ramp: -.02, p_vib_strength: .4, p_vib_speed: .25, p_env_attack: .3, p_env_sustain: .55, p_env_decay: .5, p_lpf_freq: .25, p_lpf_ramp: 0, p_arp_mod: 0, p_hpf_freq: 0, p_hpf_ramp: 0, p_duty_ramp: 0 }],
    ['ZzFX 僵尸', 'z', [2, 0, 80, .2, .6, .5, 2, 1, -.5, 0, 0, 0, 0, .3, 5, 0, 0, .8, 0, .3]],
    ['ZzFX 嘶哑', 'z', [1.5, 0, 110, .2, .5, .5, 4, 1, -1, 0, 0, 0, 0, .5, 3, .1, 0, .7]],
  ],

  // ---------- 9 载具 ----------
  veh_motorcycle: [
    ['jsfxr 引擎上扬（颤）', 'j', 'synth', 23, { wave_type: 1, p_base_freq: .12, p_freq_ramp: .12, p_vib_strength: .3, p_vib_speed: .9, p_env_attack: .05, p_env_sustain: .7, p_env_decay: .4, p_lpf_freq: .5, p_lpf_ramp: 0, p_arp_mod: 0, p_hpf_freq: 0, p_hpf_ramp: 0 }],
    ['ZzFX 轰油门', 'z', [1.5, 0, 60, .1, 1.2, .5, 2, 1, 1, 0, 0, 0, 0, .3, 0, .3, 0, 1, 0, .6]],
    ['ZzFX 序列 怠速→上扬', 'zs', [[0, [1, 0, 50, 0, .4, .1, 2, 1, 0, 0, 0, 0, 0, .3, 0, .3, 0, 1, 0, .5]], [.45, [1.4, 0, 60, .05, .8, .5, 2, 1, 2, 0, 0, 0, 0, .3, 0, .3, 0, 1, 0, .6]]]],
  ],
  veh_car: [
    ['jsfxr 引擎（重复）', 'j', 'synth', 49, { wave_type: 1, p_base_freq: .08, p_freq_ramp: 0, p_env_attack: 0, p_env_sustain: 1, p_env_decay: .3, p_vib_strength: .2, p_vib_speed: .3, p_lpf_freq: .35, p_lpf_ramp: 0, p_arp_mod: 0, p_hpf_freq: 0, p_hpf_ramp: 0 }],
    ['ZzFX 怠速 4s', 'z', [1, 0, 70, .05, 3.8, .2, 2, 1, 0, 0, 0, 0, 0, .3, 0, .3, 0, 1, 0, .6]],
    ['ZzFX 低沉轰鸣', 'z', [1, 0, 45, .05, 3.8, .2, 4, 1, 0, 0, 0, 0, 0, .2, 0, 0, 0, 1, 0, .4]],
  ],
  veh_heli: [
    ['jsfxr 旋翼（重复噪声）', 'j', 'explosion', 33, { p_base_freq: .2, p_freq_ramp: 0, p_env_attack: 0, p_env_sustain: 1, p_env_decay: .2, p_repeat_speed: 0, p_vib_strength: 1, p_vib_speed: .5, p_arp_mod: 0, p_pha_offset: 0, p_pha_ramp: 0 }],
    ['ZzFX 旋翼 whop', 'z', [1.5, 0, 80, 0, 3.8, .2, 4, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, .9]],
    ['ZzFX 序列 whop', 'zs', Array.from({ length: 28 }, (_, i) => [i * .14, [1.2, 0, 70, 0, .02, .1, 4, 1, -2, 0, 0, 0, 0, 1]])],
  ],

  // ---------- 11 流程 ----------
  flow_start: [
    ['jsfxr powerUp 开始', 'j', 'powerUp', 101, { p_repeat_speed: .5, p_env_sustain: .35, p_env_decay: .4 }],
    ['ZzFX 序列 开始', 'zs', [[0, note(72, .05)], [.08, note(79, .05)], [.16, note(84, .3)]]],
    ['ZzFX 上冲', 'z', [1, 0, 200, .02, .3, .3, 2, 1, 20, 0, 0, 0, 0, 0, 0, 0, 0, .7]],
  ],
  flow_win: [
    ['ZzFX 序列 胜利号角', 'zs', [[0, note(67, .08)], [.12, note(72, .08)], [.24, note(76, .08)], [.36, note(79, .25)], [.7, note(76, .08)], [.82, note(79, .08)], [.94, note(84, .6)]]],
    ['jsfxr 胜利（重复上扬）', 'j', 'powerUp', 120, { p_repeat_speed: .6, p_freq_ramp: .1, p_env_sustain: .6, p_env_decay: .6, wave_type: 0, p_duty: .5 }],
    ['ZzFX 序列 三角琶音', 'zs', [[0, note(72, .06, 1)], [.1, note(76, .06, 1)], [.2, note(79, .06, 1)], [.3, note(84, .06, 1)], [.4, note(88, .06, 1)], [.5, note(91, .6, 1)], [.5, note(84, .6, 1, .4)]]],
  ],
  flow_lose: [
    ['ZzFX 序列 wah 下行', 'zs', [[0, note(67, .2)], [.3, note(66, .2)], [.6, note(65, .2)], [.9, [.6, 0, n(64), 0, .5, .2, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, .3]]]],
    ['jsfxr 下滑失败', 'j', 'powerUp', 9, { p_freq_ramp: -.12, p_repeat_speed: 0, p_env_sustain: .6, p_env_decay: .6, p_vib_strength: .3, p_vib_speed: .3 }],
    ['ZzFX 长下滑', 'z', [1, 0, 400, .02, 1, .5, 2, 1, -2, 0, 0, 0, 0, 0, 0, 0, 0, .8]],
  ],
  flow_pause: [
    ['jsfxr blip 暂停', 'j', 'blipSelect', 3, { p_arp_mod: -.3, p_arp_speed: .6, p_env_sustain: .12, p_env_decay: .15 }],
    ['ZzFX 双音', 'z', [1, 0, n(79), 0, .05, .1, 1, 1, 0, 0, n(74) - n(79), .07]],
    ['ZzFX 闷 blip', 'z', [1, 0, 500, 0, .08, .1, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 900]],
  ],
  flow_countdown: [
    ['ZzFX 序列 3-2-1-Go', 'zs', [[0, note(69, .12)], [.8, note(69, .12)], [1.6, note(69, .12)], [2.4, note(81, .4)]]],
    ['jsfxr beep ×3 + Go（重复）', 'jz', [[0, ['blipSelect', 70, { wave_type: 0, p_duty: .5, p_base_freq: .35, p_env_sustain: .2, p_env_decay: .1 }]], [.8, ['blipSelect', 70, { wave_type: 0, p_duty: .5, p_base_freq: .35, p_env_sustain: .2, p_env_decay: .1 }]], [1.6, ['blipSelect', 70, { wave_type: 0, p_duty: .5, p_base_freq: .35, p_env_sustain: .2, p_env_decay: .1 }]], [2.4, ['blipSelect', 70, { wave_type: 0, p_duty: .5, p_base_freq: .5, p_env_sustain: .4, p_env_decay: .3 }]]]],
    ['ZzFX 序列 正弦', 'zs', [[0, [1, 0, 880, 0, .1, .05, 0]], [.8, [1, 0, 880, 0, .1, .05, 0]], [1.6, [1, 0, 880, 0, .1, .05, 0]], [2.4, [1, 0, 1760, 0, .3, .2, 0]]]],
  ],
  flow_record: [
    ['ZzFX 序列 快琶音', 'zs', [[0, note(72, .03)], [.05, note(76, .03)], [.1, note(79, .03)], [.15, note(84, .03)], [.2, note(88, .03)], [.25, note(91, .03)], [.3, note(96, .4)]]],
    ['jsfxr 新纪录', 'j', 'powerUp', 140, { p_repeat_speed: .45, p_freq_ramp: .2, p_env_sustain: .5, p_env_decay: .5 }],
    ['ZzFX 颤音高音', 'z', [1, 0, 800, .02, .5, .4, 1, 1, 0, 0, 400, .1, .2, 0, 0, 0, 0, .7, 0, .2]],
  ],

  // ========== v2（CATALOG_v2.md）==========
  life_alarm_clock: [
    ['ZzFX 闹铃（快速颤音方波）', 'z', [1, 0, 1900, 0, 1.6, .2, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, .8, 0, .6]],
    ['jsfxr 哔哔 ×4', 'jz', [0, .5, 1, 1.5].map(t => [t, ['blipSelect', 31, { wave_type: 0, p_base_freq: .55, p_env_sustain: .12, p_env_decay: .05, p_repeat_speed: .7 }]])],
    ['ZzFX 序列 双音铃', 'zs', Array.from({ length: 12 }, (_, i) => [i * .15, note(i % 2 ? 93 : 96, .05, 1, .5)])],
  ],
  cook_oven_ding: [
    ['jsfxr 叮（pickupCoin 单音）', 'j', 'pickupCoin', 41, { p_arp_mod: 0, p_env_sustain: .1, p_env_decay: .45 }],
    ['ZzFX 正弦叮', 'z', [1, 0, n(88), 0, .02, .6, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, .5]],
    ['ZzFX 三角波叮', 'z', [1, 0, n(84), 0, .03, .5, 1]],
  ],
  biz_register: [
    ['ZzFX 序列 按键 + 铃 + 落锁', 'zs', [[0, [1, 0, 900, 0, .01, .03, 4]], [.08, [1, 0, 1000, 0, .01, .03, 4]], [.17, note(96, .05, 1)], [.24, note(100, .3, 1)], [.55, [1, 0, 200, 0, .02, .08, 4, 1, -5]]]],
    ['jsfxr pickupCoin 收银', 'j', 'pickupCoin', 77, { p_env_sustain: .2, p_env_decay: .4 }],
    ['ZzFX cha-ching 双音', 'zs', [[0, [1, 0, 300, 0, .02, .05, 4]], [.12, note(91, .06, 2)], [.2, note(98, .35, 2)]]],
  ],
  biz_counter_bell: [
    ['ZzFX 单铃', 'z', [1, 0, 2650, 0, .02, .5, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, .4]],
    ['jsfxr 高音 blip 铃', 'j', 'pickupCoin', 52, { p_arp_mod: 0, p_base_freq: .62, p_env_sustain: .05, p_env_decay: .35 }],
    ['ZzFX 三角波铃', 'z', [1, 0, n(93), 0, .01, .45, 1]],
  ],
  biz_build_done: [
    ['ZzFX 序列 两下锤 + 琶音', 'zs', [[0, [1, 0, 150, 0, .02, .06, 4, 1, -3]], [.15, [1, 0, 150, 0, .02, .06, 4, 1, -3]], [.35, note(72, .05)], [.42, note(76, .05)], [.49, note(79, .05)], [.56, note(84, .3)]]],
    ['jsfxr powerUp 建成', 'j', 'powerUp', 63, { p_repeat_speed: 0, p_env_sustain: .3, p_env_decay: .45 }],
    ['ZzFX 上行大跳', 'z', [1, 0, n(72), 0, .2, .4, 2, 1, 0, 0, n(84) - n(72), .12, .12]],
  ],
  cbt_crit: [
    ['jsfxr hitHurt 重击', 'j', 'hitHurt', 19, { p_env_decay: .3 }],
    ['ZzFX 噪声爆击', 'z', [1.5, 0, 200, 0, .05, .25, 4, 2, -2, 0, 0, 0, 0, 1, 0, .1]],
    ['jsfxr explosion 短', 'j', 'explosion', 88, { p_env_sustain: .12, p_env_decay: .3 }],
  ],
  plant_bloom: [
    ['ZzFX 序列 上行三音', 'zs', [[0, note(79, .04, 1)], [.07, note(84, .04, 1)], [.14, note(91, .3, 1)]]],
    ['jsfxr powerUp 柔和', 'j', 'powerUp', 12, { wave_type: 2, p_repeat_speed: 0, p_env_sustain: .25, p_env_decay: .4 }],
    ['ZzFX 正弦颤音上滑', 'z', [1, 0, 600, .05, .3, .4, 0, 1, 15, 0, 0, 0, 0, 0, 0, 0, 0, .7, 0, .3]],
  ],
  plant_mushroom: [
    ['jsfxr jump pop', 'j', 'jump', 27, { p_env_sustain: .08, p_env_decay: .15 }],
    ['ZzFX 上滑 pop', 'z', [1, 0, 250, 0, .05, .08, 1, 1, 60]],
    ['ZzFX boing', 'z', [1, 0, 200, 0, .15, .1, 1, 1, 10, 0, 0, 0, 0, 0, 20]],
  ],
};

// ---- 渲染 ----
export function seeded(seed, fn) {
  const orig = Math.random; let t = seed;
  Math.random = () => { t = (t + 0x6d2b79f5) | 0; let x = Math.imul(t ^ (t >>> 15), 1 | t); x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x; return ((x ^ (x >>> 14)) >>> 0) / 4294967296; };
  try { return fn(); } finally { Math.random = orig; }
}

// jsfxr 预设 → 覆盖 → 按目标时长收缩包络（只缩不拉长）→ Float32 样本
function jsfxrSamples(preset, seed, over, target) {
  const sfxr = window.jsfxr.sfxr;
  return seeded(seed, () => {
    const p = sfxr.generate(preset, { sample_size: 16 });
    Object.assign(p, over);
    const len = 2.268 * (p.p_env_attack ** 2 + p.p_env_sustain ** 2 + p.p_env_decay ** 2);
    if (target && len > target * 1.15) { const k = Math.sqrt(target / len); p.p_env_attack *= k; p.p_env_sustain *= k; p.p_env_decay *= k; }
    const w = sfxr.toWave(p); // RIFFWAVE，16bit
    const b64 = w.dataURI.split(',')[1], bin = atob(b64), dv = new DataView(new ArrayBuffer(bin.length));
    for (let i = 0; i < bin.length; i++) dv.setUint8(i, bin.charCodeAt(i));
    const nS = (bin.length - 44) >> 1, out = new Float32Array(nS);
    for (let i = 0; i < nS; i++) out[i] = dv.getInt16(44 + i * 2, true) / 32768;
    return out;
  });
}
const zzfx = (ZZFX, params, seed) => Float32Array.from(seeded(seed, () => ZZFX.buildSamples(...params)));
function mix(parts) { // [[t, Float32Array]]
  const SR = 44100, len = Math.max(...parts.map(([t, s]) => Math.floor(t * SR) + s.length)), out = new Float32Array(len);
  for (const [t, s] of parts) { const o = Math.floor(t * SR); for (let i = 0; i < s.length; i++) out[o + i] += s[i]; }
  return out;
}

export async function renderP(id, v) {
  const [, kind, a, b, c] = SOUNDS_P[id][v], target = T[id];
  const { ZZFX } = await import('../vendor/ZzFX.js');
  let s;
  if (kind === 'j') s = jsfxrSamples(a, b, c, target);
  else if (kind === 'z') s = zzfx(ZZFX, a, 7 + v);
  else if (kind === 'zs') s = mix(a.map(([t, p], i) => [t, zzfx(ZZFX, p, 7 + i)]));
  else if (kind === 'jz') s = mix(a.map(([t, [pr, sd, ov]]) => [t, jsfxrSamples(pr, sd, ov, 0)]));
  // 去直流 → 峰值归一 -1dBFS → 裁首尾静音（-50dB）→ 10ms 淡出
  let mean = 0; for (const x of s) mean += x; mean /= s.length;
  let pk = 1e-9; for (let i = 0; i < s.length; i++) { s[i] -= mean; pk = Math.max(pk, Math.abs(s[i])); }
  const g = 0.891 / pk, th = 0.00316 * pk; let first = 0, last = s.length - 1;
  while (first < last && Math.abs(s[first]) < th) first++;
  while (last > first && Math.abs(s[last]) < th) last--;
  const len = Math.min(s.length - first, last - first + 1 + 441), fade = Math.min(len >> 2, 1100); // 最长 25ms 淡出，避免尾音截断发炸
  const buf = new AudioBuffer({ numberOfChannels: 2, length: Math.max(1, len), sampleRate: 44100 }), d = new Float32Array(Math.max(1, len));
  for (let i = 0; i < len; i++) d[i] = s[first + i] * g * (i >= len - fade ? (len - i) / fade : 1);
  buf.copyToChannel(d, 0); buf.copyToChannel(d, 1);
  return buf;
}
