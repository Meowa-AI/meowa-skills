/**
 * Universal Hybrid Live2D Player (`player.js`).
 *
 * Interleaves PNG `<canvas>` slices (with multi-chain LBS mesh deformation) and
 * inline `<svg>` slices (crisp vector eyes, ellipse + path-morph blink, gaze, mouth)
 * in exact `zIndex` order under unified hierarchical group transforms.
 * Includes an interactive draggable/aimable Hairdryer toy, airflow streamline overlay,
 * bones/mesh debug view, bilingual (ZH/EN) neutral dock, and deterministic `window.live2d` QA API.
 */

import { MATERIAL_PRESETS } from './materials.js';
import { PhysicsWorld } from './physics.js';
import {
  computeAlphaBbox,
  buildLayerMesh,
  deformMeshVertices,
  drawDeformedMeshCanvas2D,
} from './mesh.js';
import {
  sanitizeSlug,
  serializeChildNodesXml,
  buildLive2DBundleZip,
  exportLive2DPsdBytes,
  triggerBinaryDownload,
} from './exporters.js';

const SVG_NS = 'http://www.w3.org/2000/svg';
const PLAYER_IDENTITY_MAT = Object.freeze({ a: 1, b: 0, c: 0, d: 1, tx: 0, ty: 0 });
const PLAYER_TWO_PI = Math.PI * 2.0;

const POWER_LEVELS = [
  { id: 'off', power: 0.0, en: 'Off', zh: '关' },
  { id: 'low', power: 0.28, en: 'Low', zh: '弱' },
  { id: 'med', power: 0.54, en: 'Med', zh: '中' },
  { id: 'high', power: 0.80, en: 'High', zh: '强' },
  { id: 'turbo', power: 1.0, en: 'Turbo', zh: '猛吹' },
];

const PLAYER_I18N = {
  en: {
    play: 'Play',
    pause: 'Pause',
    dryer: 'Dryer',
    breeze: 'Breeze',
    gaze: 'Gaze',
    debug: 'Debug',
    blink: 'Blink',
    mouth: 'Mouth',
    exportPsd: 'Export PSD',
    exportZip: 'Export ZIP',
    exporting: 'Exporting…',
    exportFailed: 'Export failed',
    exportPsdTitle: 'Download layered sRGB Photoshop .psd (for Photoshop / Live2D Cubism)',
    exportZipTitle: 'Download portable asset bundle .zip (rig.json + PNG/SVG layers + materials)',
    langToggle: '中',
    dragTip: 'Drag nozzle to move · Drag ring or scroll to aim',
  },
  zh: {
    play: '播放',
    pause: '暂停',
    dryer: '吹风机',
    breeze: '微风',
    gaze: '视线跟随',
    debug: '骨骼网格',
    blink: '眨眼',
    mouth: '张嘴',
    exportPsd: '导出 PSD',
    exportZip: '导出压缩包',
    exporting: '导出中…',
    exportFailed: '导出失败',
    exportPsdTitle: '导出标准 sRGB 分层 PSD（适用于 Photoshop / Live2D Cubism）',
    exportZipTitle: '导出便携资源包 ZIP（含 rig.json、PNG/SVG 图层与材质参数，可在其他引擎渲染）',
    langToggle: 'EN',
    dragTip: '拖动机身移动 · 拖动准星或滚轮调方向',
  },
};

function clampNum(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

function wrapAngleRad(a) {
  let r = a;
  while (r > Math.PI) r -= PLAYER_TWO_PI;
  while (r < -Math.PI) r += PLAYER_TWO_PI;
  return r;
}

function mulMat2D(m1, m2) {
  return {
    a: m1.a * m2.a + m1.b * m2.c,
    b: m1.a * m2.b + m1.b * m2.d,
    c: m1.c * m2.a + m1.d * m2.c,
    d: m1.c * m2.b + m1.d * m2.d,
    tx: m1.a * m2.tx + m1.b * m2.ty + m1.tx,
    ty: m1.c * m2.tx + m1.d * m2.ty + m1.ty,
  };
}

function makePivotMat(px, py, tx, ty, rotRad, sx, sy) {
  const cos = Math.cos(rotRad);
  const sin = Math.sin(rotRad);
  const a = cos * sx;
  const b = -sin * sy;
  const c = sin * sx;
  const d = cos * sy;
  return {
    a,
    b,
    c,
    d,
    tx: px + tx - (a * px + b * py),
    ty: py + ty - (c * px + d * py),
  };
}

function isNearIdentityMat(m) {
  return (
    Math.abs(m.a - 1) < 1e-6 &&
    Math.abs(m.b) < 1e-6 &&
    Math.abs(m.c) < 1e-6 &&
    Math.abs(m.d - 1) < 1e-6 &&
    Math.abs(m.tx) < 1e-5 &&
    Math.abs(m.ty) < 1e-5
  );
}

function matToSvgTransform(m) {
  if (isNearIdentityMat(m)) return '';
  return `matrix(${m.a.toFixed(5)} ${m.c.toFixed(5)} ${m.b.toFixed(5)} ${m.d.toFixed(5)} ${m.tx.toFixed(3)} ${m.ty.toFixed(3)})`;
}

const SVG_NUM_RE = /-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/g;

/**
 * Compile two topologically identical SVG path `d` strings for fast numeric morphing.
 *
 * @param {string} openPath
 * @param {string} closedPath
 */
export function compilePathMorph(openPath, closedPath) {
  if (typeof openPath !== 'string' || typeof closedPath !== 'string') return null;
  const chunks = [];
  const nums0 = [];
  let lastIdx = 0;
  let match;
  SVG_NUM_RE.lastIndex = 0;
  while ((match = SVG_NUM_RE.exec(openPath)) !== null) {
    chunks.push(openPath.slice(lastIdx, match.index));
    nums0.push(parseFloat(match[0]));
    lastIdx = SVG_NUM_RE.lastIndex;
  }
  chunks.push(openPath.slice(lastIdx));

  const nums1 = [];
  SVG_NUM_RE.lastIndex = 0;
  while ((match = SVG_NUM_RE.exec(closedPath)) !== null) {
    nums1.push(parseFloat(match[0]));
  }

  if (nums0.length === 0 || nums0.length !== nums1.length) {
    return { fallback: true, openPath, closedPath };
  }
  return { fallback: false, chunks, nums0, nums1, openPath, closedPath };
}

/**
 * Interpolate an SVG path between `openPath` (`t=0`) and `closedPath` (`t=1`).
 */
export function morphSvgPath(openPath, closedPath, t) {
  const compiled =
    typeof openPath === 'object' && openPath !== null
      ? openPath
      : compilePathMorph(openPath, closedPath);
  if (!compiled) return '';
  const u = clampNum(Number(t) || 0, 0, 1);
  if (u <= 1e-5) return compiled.openPath;
  if (u >= 1 - 1e-5) return compiled.closedPath;
  if (compiled.fallback) return u >= 0.5 ? compiled.closedPath : compiled.openPath;

  let out = compiled.chunks[0];
  for (let i = 0; i < compiled.nums0.length; i++) {
    const v = Math.round((compiled.nums0[i] + (compiled.nums1[i] - compiled.nums0[i]) * u) * 100) / 100;
    const numStr = (Object.is(v, -0) ? 0 : v).toString();
    if (i > 0 && compiled.chunks[i] === '' && !numStr.startsWith('-')) {
      out += ' ';
    }
    out += numStr + compiled.chunks[i + 1];
  }
  return out;
}

function parseSvgPartContent(raw) {
  if (!raw) return { defs: '', inner: '' };
  if (typeof raw === 'object') {
    return {
      defs: typeof raw.defs === 'string' ? raw.defs : '',
      inner: typeof raw.inner === 'string' ? raw.inner : '',
    };
  }
  const str = String(raw).trim();
  if (!str) return { defs: '', inner: '' };

  if (typeof DOMParser !== 'undefined' && /^<svg[\s>]/i.test(str)) {
    try {
      const doc = new DOMParser().parseFromString(str, 'image/svg+xml');
      const root = doc.documentElement;
      if (root && root.nodeName.toLowerCase() === 'svg') {
        const ser = new XMLSerializer();
        const defsChunks = [];
        const innerChunks = [];
        for (const child of Array.from(root.childNodes)) {
          if (child.nodeType === 1 && child.nodeName.toLowerCase() === 'defs') {
            for (const dChild of Array.from(child.childNodes)) {
              if (dChild.nodeType === 1) defsChunks.push(ser.serializeToString(dChild));
            }
          } else if (child.nodeType === 1) {
            innerChunks.push(ser.serializeToString(child));
          }
        }
        return { defs: defsChunks.join(''), inner: innerChunks.join('') };
      }
    } catch {
      // Fallback to string extraction below
    }
  }

  // Lightweight fallback extraction for raw SVG strings
  const defsFound = [];
  const withoutDefs = str.replace(/<defs\b[^>]*>([\s\S]*?)<\/defs>/gi, (_, body) => {
    defsFound.push(body);
    return '';
  });
  const innerMatch = withoutDefs.match(/^<svg\b[^>]*>([\s\S]*)<\/svg>$/i);
  return {
    defs: defsFound.join(''),
    inner: innerMatch ? innerMatch[1].trim() : withoutDefs.trim(),
  };
}

const DISALLOWED_SVG_TAGS = new Set([
  'script',
  'foreignobject',
  'iframe',
  'object',
  'embed',
  'link',
  'image',
  'feimage',
]);

const UNSAFE_STYLE_RE = new RegExp('(?<![a-z0-9_$-])ur' + 'l\\(\\s*[\'"]?(?!#)|\\x40' + 'import|expression\\(', 'i');
const SVG_URL_ATTRS = new Set([
  'style',
  'fill',
  'stroke',
  'filter',
  'clip-path',
  'mask',
  'marker',
  'marker-start',
  'marker-mid',
  'marker-end',
  'cursor',
]);

function sanitizeSvgNode(node) {
  if (!node || node.nodeType !== 1) return false;
  const tag = (node.localName || node.nodeName || '').toLowerCase();
  if (DISALLOWED_SVG_TAGS.has(tag)) return false;

  if (node.attributes) {
    for (const attr of Array.from(node.attributes)) {
      const name = (attr.name || '').toLowerCase();
      const val = String(attr.value || '').trim();
      if (name.startsWith('on')) {
        node.removeAttribute(attr.name);
        continue;
      }
      if (/javascript:/i.test(val)) {
        node.removeAttribute(attr.name);
        continue;
      }
      if (
        (name === 'href' || name === 'xlink:href' || name === 'src') &&
        val &&
        !val.startsWith('#')
      ) {
        node.removeAttribute(attr.name);
        continue;
      }
      if (SVG_URL_ATTRS.has(name) && UNSAFE_STYLE_RE.test(val)) {
        node.removeAttribute(attr.name);
      }
    }
  }

  for (const child of Array.from(node.childNodes)) {
    if (child.nodeType === 1) {
      if (!sanitizeSvgNode(child)) {
        node.removeChild(child);
      }
    }
  }
  return true;
}

function appendSvgMarkup(targetEl, markup) {
  if (!markup || !markup.trim()) return;
  if (typeof DOMParser !== 'undefined') {
    try {
      const wrapped = `<svg xmlns="${SVG_NS}">${markup}</svg>`;
      const doc = new DOMParser().parseFromString(wrapped, 'image/svg+xml');
      const parserErr = doc.querySelector('parsererror');
      if (!parserErr && doc.documentElement) {
        for (const child of Array.from(doc.documentElement.childNodes)) {
          if (child.nodeType === 1 && sanitizeSvgNode(child)) {
            targetEl.appendChild(document.importNode(child, true));
          }
        }
        return;
      }
    } catch {
      // Fallback below
    }
  }
  const tmp = document.createElementNS(SVG_NS, 'svg');
  tmp.innerHTML = markup;
  while (tmp.firstChild) {
    const child = tmp.firstChild;
    tmp.removeChild(child);
    if (child.nodeType === 1 && sanitizeSvgNode(child)) {
      targetEl.appendChild(child);
    }
  }
}

function orderGroupIds(groupsObj) {
  const keys = Object.keys(groupsObj || {});
  const visited = new Set();
  const visiting = new Set();
  const ordered = [];

  function visit(id) {
    if (visited.has(id) || visiting.has(id)) return;
    visiting.add(id);
    const g = groupsObj[id];
    if (g && g.parent && Object.prototype.hasOwnProperty.call(groupsObj, g.parent)) {
      visit(g.parent);
    }
    visiting.delete(id);
    visited.add(id);
    ordered.push(id);
  }

  for (const id of keys) visit(id);
  return ordered;
}

function loadImage(src) {
  return new Promise((resolve) => {
    if (!src) {
      resolve(null);
      return;
    }
    const img = new Image();
    img.decoding = 'async';
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = src;
  });
}

function computeIdleBlink(time, intervalSec) {
  const period = Math.max(1.2, Number(intervalSec) || 3.8);
  const t = ((time % period) + period) % period;
  // Trigger blink slightly past midpoint so t=0 is always wide open
  const start = period * 0.72;
  const closeDur = 0.065;
  const holdDur = 0.03;
  const openDur = 0.115;
  if (t < start || t > start + closeDur + holdDur + openDur) return 0;
  const dt = t - start;
  if (dt < closeDur) {
    const u = dt / closeDur;
    return u * u * (3 - 2 * u);
  }
  if (dt < closeDur + holdDur) return 1;
  const u = 1 - (dt - closeDur - holdDur) / openDur;
  return u * u * (3 - 2 * u);
}

/**
 * Create a Hybrid Live2D Player inside `mountEl` from an embedded bundle.
 *
 * @param {HTMLElement} mountEl
 * @param {{ rig: object, pngDataUrls?: Record<string, string>, svgParts?: Record<string, any> }} bundle
 * @param {object} [options]
 */
export function createLive2DPlayer(mountEl, bundle, options = {}) {
  const rig = bundle?.rig || {};
  const pngDataUrls = bundle?.pngDataUrls || {};
  const svgPartsMap = bundle?.svgParts || {};
  const bundleTitle =
    (typeof bundle?.title === 'string' && bundle.title.trim()) ||
    (typeof document !== 'undefined' && document.title) ||
    'live2d-character';
  const exportSlug = sanitizeSlug(bundleTitle, 'live2d-character');

  const canvasArr = Array.isArray(rig.canvas) && rig.canvas.length >= 2 ? rig.canvas : [896, 1200];
  const W = Math.max(1, Math.round(Number(canvasArr[0]) || 896));
  const H = Math.max(1, Math.round(Number(canvasArr[1]) || 1200));

  const groupsCfg = rig.groups || {};
  const groupOrder = orderGroupIds(groupsCfg);

  const idleCfg = rig.idle || {};
  const loopSeconds = Math.max(0.5, Number(idleCfg.loopSeconds) || 6.0);
  const blinkIntervalSec = Math.max(1.2, Number(idleCfg.blinkIntervalSec) || 3.8);
  const gazeWanderEnabled = idleCfg.gazeWander !== false;

  const rawRange = rig.eyes?.range || {};
  const eyeRange = {
    lookX:
      Array.isArray(rawRange.lookX) && rawRange.lookX.length === 2
        ? [Number(rawRange.lookX[0]), Number(rawRange.lookX[1])]
        : [-6, 6],
    lookY:
      Array.isArray(rawRange.lookY) && rawRange.lookY.length === 2
        ? [Number(rawRange.lookY[0]), Number(rawRange.lookY[1])]
        : [-4, 4],
  };

  // Sort parts stably by zIndex ascending
  const sortedParts = (Array.isArray(rig.parts) ? rig.parts : [])
    .map((p, idx) => ({ ...p, _origIdx: idx, zIndex: Number(p.zIndex ?? idx) }))
    .sort((a, b) => (a.zIndex !== b.zIndex ? a.zIndex - b.zIndex : a._origIdx - b._origIdx));

  const partIds = sortedParts.map((p) => p.id);

  // Build physics world
  const chainsCfg = Array.isArray(rig.chains) ? rig.chains : [];
  const physics = new PhysicsWorld(chainsCfg);
  const chainsByPartId = new Map();
  for (const ch of physics.chains) {
    if (!ch.partId) continue;
    if (!chainsByPartId.has(ch.partId)) chainsByPartId.set(ch.partId, []);
    chainsByPartId.get(ch.partId).push(ch);
  }

  // Runtime state
  let lang =
    options.lang === 'en' || options.lang === 'zh'
      ? options.lang
      : typeof navigator !== 'undefined' && String(navigator.language || '').toLowerCase().startsWith('zh')
        ? 'zh'
        : 'en';

  const ambientWind = {
    enabled: true,
    speed: Number(idleCfg.ambientWind?.speed ?? 65),
    angleDeg: Number(idleCfg.ambientWind?.angleDeg ?? 12),
    gustAmp: Number(idleCfg.ambientWind?.gustAmp ?? 0.45),
    gustFreqHz: Number(idleCfg.ambientWind?.gustFreqHz ?? 0.33),
    loopSeconds,
  };

  const hairdryer = {
    enabled: false,
    visible: false,
    x: Math.round(W * 0.14),
    y: Math.round(H * 0.36),
    angleDeg: 0,
    power: 0.0,
    maxSpeed: 880,
    coneHalfAngleDeg: 22,
    range: Math.round(Math.max(W, H) * 0.56),
    nozzleRadius: 26,
    turbulence: 0.14,
  };

  let playing = options.autoplay !== false;
  let gazeFollow = true;
  let showDebug = false;
  let captureMode = false;
  let visiblePartSet = null;
  let simTime = 0.0;
  let lastRafTs = null;
  let rafId = null;
  let destroyed = false;

  // Manual expression overrides during live interactive playback
  let manualBlinkActive = false;
  let manualMouthOpen = false;
  let currentExpr = { blink: 0, lookX: 0, lookY: 0, mouth: 0 };
  let activePoseMode = false;
  let lastPoseHeadDeg = null;
  let poseShowHairdryer = false;
  let poseShowDebug = false;
  let lastGroupMatrices = {};
  let lastWindUsed = { ambient: { ...ambientWind }, hairdryer: { ...hairdryer } };

  // Smooth pointer gaze target
  let pointerActive = false;
  let pointerTargetX = 0;
  let pointerTargetY = 0;
  let smoothPointerX = 0;
  let smoothPointerY = 0;
  let draggingDryer = false;

  // Build DOM structure
  mountEl.innerHTML = '';
  const rootEl = document.createElement('div');
  rootEl.className = 'l2d-root';

  const viewportEl = document.createElement('div');
  viewportEl.className = 'l2d-viewport';

  const stageEl = document.createElement('div');
  stageEl.className = 'l2d-stage';
  stageEl.style.width = `${W}px`;
  stageEl.style.height = `${H}px`;

  // Shared SVG <defs> host (width/height 0, never display:none so clipPath url(#...) always works!)
  const sharedDefsSvg = document.createElementNS(SVG_NS, 'svg');
  sharedDefsSvg.setAttribute('class', 'l2d-shared-defs');
  sharedDefsSvg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  sharedDefsSvg.setAttribute('aria-hidden', 'true');
  const sharedDefsEl = document.createElementNS(SVG_NS, 'defs');
  sharedDefsSvg.appendChild(sharedDefsEl);
  stageEl.appendChild(sharedDefsSvg);

  const addedDefIds = new Set();

  // Partition sortedParts into minimal contiguous PNG / SVG slices preserving exact zIndex order
  const slices = [];
  const partEntries = [];
  const partById = new Map();
  const restSvgInnerById = new Map();

  for (const part of sortedParts) {
    const kind = part.kind === 'svg' ? 'svg' : 'png';
    let curSlice = slices[slices.length - 1];
    if (!curSlice || curSlice.kind !== kind) {
      if (kind === 'png') {
        const canvasEl = document.createElement('canvas');
        canvasEl.className = 'l2d-slice l2d-canvas-slice';
        canvasEl.width = W;
        canvasEl.height = H;
        stageEl.appendChild(canvasEl);
        curSlice = {
          kind: 'png',
          el: canvasEl,
          ctx: canvasEl.getContext('2d'),
          parts: [],
        };
      } else {
        const svgEl = document.createElementNS(SVG_NS, 'svg');
        svgEl.setAttribute('class', 'l2d-slice l2d-svg-slice');
        svgEl.setAttribute('viewBox', `0 0 ${W} ${H}`);
        svgEl.setAttribute('width', String(W));
        svgEl.setAttribute('height', String(H));
        stageEl.appendChild(svgEl);
        curSlice = {
          kind: 'svg',
          el: svgEl,
          parts: [],
        };
      }
      slices.push(curSlice);
    }

    const attachedChains = chainsByPartId.get(part.id) || [];
    const entry = {
      id: part.id,
      kind,
      group: part.group || null,
      pivot: Array.isArray(part.pivot) ? part.pivot : [W / 2, H / 2],
      clipBy: part.clipBy || null,
      blendMode: part.blendMode === 'sheet' ? 'sheet' : 'isolated',
      meshCols: part.meshCols ?? null,
      meshRows: part.meshRows ?? null,
      chains: attachedChains,
      image: null,
      mesh: null,
      deformedXY: null,
      svgGroupEl: null,
      svgPartEl: null,
      svgChainEl: null,
    };

    if (kind === 'svg') {
      const parsed = parseSvgPartContent(svgPartsMap[part.id]);
      if (parsed.defs) {
        const tmpDefs = document.createElementNS(SVG_NS, 'defs');
        appendSvgMarkup(tmpDefs, parsed.defs);
        for (const child of Array.from(tmpDefs.childNodes)) {
          if (child.nodeType !== 1) continue;
          const id = child.getAttribute('id');
          if (id && addedDefIds.has(id)) continue;
          if (id) addedDefIds.add(id);
          sharedDefsEl.appendChild(child);
        }
      }

      const grpEl = document.createElementNS(SVG_NS, 'g');
      grpEl.setAttribute('class', 'l2d-svg-group');
      if (entry.group) grpEl.setAttribute('data-group', entry.group);

      const partWrap = document.createElementNS(SVG_NS, 'g');
      partWrap.setAttribute('class', 'l2d-svg-part');
      partWrap.setAttribute('data-part-id', entry.id);
      if (entry.clipBy) {
        partWrap.setAttribute('clip-path', `url(#${entry.clipBy})`);
      }

      let contentTarget = partWrap;
      if (attachedChains.length > 0) {
        const chainWrap = document.createElementNS(SVG_NS, 'g');
        chainWrap.setAttribute('class', 'l2d-svg-chain');
        partWrap.appendChild(chainWrap);
        entry.svgChainEl = chainWrap;
        contentTarget = chainWrap;
      }

      appendSvgMarkup(contentTarget, parsed.inner);
      restSvgInnerById.set(entry.id, serializeChildNodesXml(contentTarget));
      grpEl.appendChild(partWrap);
      curSlice.el.appendChild(grpEl);

      entry.svgGroupEl = grpEl;
      entry.svgPartEl = partWrap;
    }

    curSlice.parts.push(entry);
    partEntries.push(entry);
    partById.set(entry.id, entry);
  }

  // Snapshot pristine sanitized shared <defs> before any blink/gaze DOM mutation runs
  const restDefsXml = serializeChildNodesXml(sharedDefsEl);

  // Overlay FX canvas (hairdryer streamlines + bones/mesh debug)
  const fxCanvas = document.createElement('canvas');
  fxCanvas.className = 'l2d-fx-canvas';
  fxCanvas.width = W;
  fxCanvas.height = H;
  const fxCtx = fxCanvas.getContext('2d');
  stageEl.appendChild(fxCanvas);

  // Interactive Hairdryer Widget Layer
  const dryerLayer = document.createElement('div');
  dryerLayer.className = 'l2d-dryer-layer';
  const dryerEl = document.createElement('div');
  dryerEl.className = 'l2d-dryer';
  const dryerRotEl = document.createElement('div');
  dryerRotEl.className = 'l2d-dryer-rot';

  const dryerBodyEl = document.createElement('div');
  dryerBodyEl.className = 'l2d-dryer-body';
  dryerBodyEl.innerHTML =
    '<svg viewBox="0 0 44 28" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M5 10 C5 6.5 8 5 13 5 L28 6.5 L35 8 L35 16 L28 17.5 L13 19 C8 19 5 17.5 5 14 Z"/>' +
    '<path d="M12 19 L10 26 L16 26 L18 18.6"/>' +
    '<line x1="37.5" y1="9" x2="41.5" y2="9"/>' +
    '<line x1="37.5" y1="12" x2="42.5" y2="12"/>' +
    '<line x1="37.5" y1="15" x2="41.5" y2="15"/>' +
    '</svg>';

  const dryerStemEl = document.createElement('div');
  dryerStemEl.className = 'l2d-dryer-stem';

  const dryerAimEl = document.createElement('div');
  dryerAimEl.className = 'l2d-dryer-aim';

  const dryerBadgeEl = document.createElement('div');
  dryerBadgeEl.className = 'l2d-dryer-badge';

  dryerRotEl.appendChild(dryerStemEl);
  dryerRotEl.appendChild(dryerBodyEl);
  dryerRotEl.appendChild(dryerAimEl);
  dryerEl.appendChild(dryerRotEl);
  dryerEl.appendChild(dryerBadgeEl);
  dryerLayer.appendChild(dryerEl);
  stageEl.appendChild(dryerLayer);

  viewportEl.appendChild(stageEl);
  rootEl.appendChild(viewportEl);

  // Build compact neutral bottom control dock
  const dockEl = document.createElement('div');
  dockEl.className = 'l2d-dock';

  const playBtn = document.createElement('button');
  playBtn.type = 'button';
  playBtn.className = 'l2d-btn';

  const dryerToggleBtn = document.createElement('button');
  dryerToggleBtn.type = 'button';
  dryerToggleBtn.className = 'l2d-btn';

  const powerSegEl = document.createElement('div');
  powerSegEl.className = 'l2d-seg';
  const powerBtns = new Map();
  for (const lvl of POWER_LEVELS) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'l2d-btn';
    b.dataset.powerId = lvl.id;
    powerSegEl.appendChild(b);
    powerBtns.set(lvl.id, b);
  }

  const breezeBtn = document.createElement('button');
  breezeBtn.type = 'button';
  breezeBtn.className = 'l2d-btn';

  const gazeBtn = document.createElement('button');
  gazeBtn.type = 'button';
  gazeBtn.className = 'l2d-btn';

  const debugBtn = document.createElement('button');
  debugBtn.type = 'button';
  debugBtn.className = 'l2d-btn';

  const blinkBtn = document.createElement('button');
  blinkBtn.type = 'button';
  blinkBtn.className = 'l2d-btn';

  const mouthBtn = document.createElement('button');
  mouthBtn.type = 'button';
  mouthBtn.className = 'l2d-btn';

  const exportPsdBtn = document.createElement('button');
  exportPsdBtn.type = 'button';
  exportPsdBtn.className = 'l2d-btn';

  const exportZipBtn = document.createElement('button');
  exportZipBtn.type = 'button';
  exportZipBtn.className = 'l2d-btn';

  const langBtn = document.createElement('button');
  langBtn.type = 'button';
  langBtn.className = 'l2d-btn';

  let exportBusy = null; // null | 'psd' | 'zip'
  let exportFailedKind = null; // null | 'psd' | 'zip'
  let exportFailTimer = null;

  function makeDockGroup(...els) {
    const g = document.createElement('div');
    g.className = 'l2d-dock-group';
    for (const el of els) g.appendChild(el);
    return g;
  }
  function makeSep() {
    const s = document.createElement('div');
    s.className = 'l2d-dock-sep';
    return s;
  }

  dockEl.appendChild(makeDockGroup(playBtn));
  dockEl.appendChild(makeSep());
  dockEl.appendChild(makeDockGroup(dryerToggleBtn, powerSegEl));
  dockEl.appendChild(makeSep());
  dockEl.appendChild(makeDockGroup(breezeBtn, gazeBtn, debugBtn));
  dockEl.appendChild(makeSep());
  dockEl.appendChild(makeDockGroup(blinkBtn, mouthBtn));
  dockEl.appendChild(makeSep());
  dockEl.appendChild(makeDockGroup(exportPsdBtn, exportZipBtn));
  dockEl.appendChild(makeSep());
  dockEl.appendChild(makeDockGroup(langBtn));

  rootEl.appendChild(dockEl);
  mountEl.appendChild(rootEl);

  // Scoped SVG element discovery for eyes & mouth
  function findInStage(id) {
    if (!id) return null;
    try {
      const escaped = typeof CSS !== 'undefined' && CSS.escape ? CSS.escape(id) : id.replace(/([^\w-])/g, '\\$1');
      return stageEl.querySelector(`#${escaped}`) || stageEl.querySelector(`[data-part-id="${escaped}"]`);
    } catch {
      return null;
    }
  }

  function cacheBaseTransform(el) {
    if (!el) return '';
    if (el.dataset.l2dBaseTransform === undefined) {
      el.dataset.l2dBaseTransform = el.getAttribute('transform') || '';
    }
    return el.dataset.l2dBaseTransform;
  }

  function applyTranslate(el, dx, dy) {
    if (!el) return;
    const base = cacheBaseTransform(el);
    if (Math.abs(dx) < 1e-4 && Math.abs(dy) < 1e-4) {
      if (base) el.setAttribute('transform', base);
      else el.removeAttribute('transform');
      return;
    }
    const tr = `translate(${dx.toFixed(2)}, ${dy.toFixed(2)})`;
    el.setAttribute('transform', base ? `${base} ${tr}` : tr);
  }

  const eyeControllers = ['R', 'L'].map((side) => {
    const cfg = rig.eyes?.[side] || {};
    const apertureEl = findInStage(cfg.apertureId || `aperture_${side}`);
    let shapeEl = findInStage(cfg.apertureShapeId || `ap_${side}`);
    if (!shapeEl && apertureEl) {
      shapeEl = apertureEl.querySelector('ellipse, path');
    }
    const lidUpperEl = findInStage(cfg.lidUpperId || `lashes_upper_${side}`);
    const lidUpperPathEl =
      findInStage(cfg.lidUpperPathId) ||
      (lidUpperEl && lidUpperEl.tagName.toLowerCase() === 'path'
        ? lidUpperEl
        : lidUpperEl?.querySelector('path') || null);
    const lidLowerEl = findInStage(cfg.lidLowerId || `lashes_lower_${side}`);
    const browEl = findInStage(cfg.browId || `brow_${side}`);
    const gazeClass = cfg.gazeClass || `gaze${side}`;
    const gazeEls = Array.from(stageEl.querySelectorAll(`.${gazeClass}`));
    for (const el of gazeEls) cacheBaseTransform(el);
    cacheBaseTransform(lidUpperEl);
    cacheBaseTransform(lidLowerEl);
    cacheBaseTransform(browEl);

    const openCy =
      cfg.openCenterY != null
        ? Number(cfg.openCenterY)
        : shapeEl && shapeEl.hasAttribute('cy')
          ? parseFloat(shapeEl.getAttribute('cy'))
          : 0;
    const openRy =
      cfg.openRy != null
        ? Number(cfg.openRy)
        : shapeEl && shapeEl.hasAttribute('ry')
          ? parseFloat(shapeEl.getAttribute('ry'))
          : 20;
    const closedY = cfg.closedY != null ? Number(cfg.closedY) : openCy + openRy * 0.25;

    const apertureMorph =
      cfg.apertureOpenPath && cfg.apertureClosedPath
        ? compilePathMorph(cfg.apertureOpenPath, cfg.apertureClosedPath)
        : null;
    const lidUpperMorph =
      cfg.lidUpperOpenPath && cfg.lidUpperClosedPath
        ? compilePathMorph(cfg.lidUpperOpenPath, cfg.lidUpperClosedPath)
        : null;

    return {
      side,
      shapeEl,
      lidUpperEl,
      lidUpperPathEl,
      lidLowerEl,
      browEl,
      gazeEls,
      openCy,
      openRy,
      closedY,
      apertureMorph,
      lidUpperMorph,
    };
  });

  const mouthClosedId = rig.mouth?.closedId || 'mouth_closed';
  const mouthOpenId = rig.mouth?.openId || 'mouth_open';
  const mouthClosedEl = findInStage(mouthClosedId);
  const mouthOpenEl = findInStage(mouthOpenId);
  const mouthClosedPart = partById.get(mouthClosedId) || null;
  const mouthOpenPart = partById.get(mouthOpenId) || null;

  // Responsive stage fitting
  function fitStage() {
    if (captureMode) {
      stageEl.style.width = `${W}px`;
      stageEl.style.height = `${H}px`;
      return;
    }
    const vw = viewportEl.clientWidth || W;
    const vh = viewportEl.clientHeight || H;
    const scale = Math.min(vw / W, vh / H);
    const sw = Math.max(120, Math.floor(W * scale));
    const sh = Math.max(120, Math.floor(H * scale));
    stageEl.style.width = `${sw}px`;
    stageEl.style.height = `${sh}px`;
    syncDryerWidget();
  }

  let resizeObserver = null;
  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => fitStage());
    resizeObserver.observe(viewportEl);
  }
  const onWindowResize = () => fitStage();
  if (typeof window !== 'undefined') {
    window.addEventListener('resize', onWindowResize);
  }

  // Group transform evaluator
  function computeGroupMatrices(time, opts = {}) {
    const phase = (PLAYER_TWO_PI * time) / loopSeconds;
    const breathWave = Math.sin(phase * 2.0);
    const swayWave = Math.sin(phase);
    const nodWave = Math.sin(phase * 2.0);
    const allowPointer = opts.allowPointer !== false && gazeFollow && !activePoseMode && opts.headDeg == null;

    const mats = {};
    for (const gid of groupOrder) {
      const g = groupsCfg[gid];
      const px = Number(g.pivot?.[0] ?? W / 2);
      const py = Number(g.pivot?.[1] ?? H / 2);
      const breathY = (Number(g.breathY) || 0) * breathWave;
      const nodY = (Number(g.nodY) || 0) * nodWave;
      const sy = 1.0 + (Number(g.breathScaleY) || 0) * breathWave;

      let rotDeg = (Number(g.swayDeg) || 0) * swayWave;
      let extraY = 0;
      const isHeadLike = gid === 'head' || (g.swayDeg != null && Math.abs(Number(g.swayDeg)) > 0);
      if (isHeadLike) {
        if (opts.headDeg != null && Number.isFinite(Number(opts.headDeg))) {
          rotDeg = Number(opts.headDeg);
        } else if (allowPointer) {
          rotDeg += smoothPointerX * 3.0;
          extraY += smoothPointerY * 2.2;
        }
      }

      const local = makePivotMat(px, py, 0, breathY + nodY + extraY, (rotDeg * Math.PI) / 180.0, 1.0, sy);
      const parentMat = g.parent && mats[g.parent] ? mats[g.parent] : null;
      mats[gid] = parentMat ? mulMat2D(parentMat, local) : local;
    }
    return mats;
  }

  function isPartVisible(partId) {
    return visiblePartSet === null || visiblePartSet.has(partId);
  }

  function applyVisibility() {
    for (const entry of partEntries) {
      if (entry.kind === 'svg' && entry.svgPartEl) {
        entry.svgPartEl.style.display = isPartVisible(entry.id) ? '' : 'none';
      }
    }
    applyMouthState(currentExpr.mouth);
  }

  function applyMouthState(mouthVal) {
    const isOpen = Number(mouthVal) >= 0.5;
    let showOpen = isOpen;
    let showClosed = !isOpen;

    if (visiblePartSet !== null) {
      const hasOpen = visiblePartSet.has(mouthOpenId);
      const hasClosed = visiblePartSet.has(mouthClosedId);
      if (hasOpen && !hasClosed) {
        showOpen = true;
        showClosed = false;
      } else if (hasClosed && !hasOpen) {
        showOpen = false;
        showClosed = true;
      } else if (!hasOpen && !hasClosed) {
        showOpen = false;
        showClosed = false;
      }
    }

    if (mouthOpenEl) mouthOpenEl.style.display = showOpen ? '' : 'none';
    if (mouthClosedEl) mouthClosedEl.style.display = showClosed ? '' : 'none';
    if (mouthOpenPart && mouthOpenPart.svgPartEl) {
      mouthOpenPart.svgPartEl.style.display = showOpen && isPartVisible(mouthOpenId) ? '' : 'none';
    }
    if (mouthClosedPart && mouthClosedPart.svgPartEl) {
      mouthClosedPart.svgPartEl.style.display = showClosed && isPartVisible(mouthClosedId) ? '' : 'none';
    }
  }

  function applyExpressions(blink, lookX, lookY, mouth) {
    const b = clampNum(Number(blink) || 0, 0, 1);
    const lx = clampNum(Number(lookX) || 0, eyeRange.lookX[0], eyeRange.lookX[1]);
    const ly = clampNum(Number(lookY) || 0, eyeRange.lookY[0], eyeRange.lookY[1]);
    currentExpr = { blink: b, lookX: lx, lookY: ly, mouth: Number(mouth) || 0 };

    for (const eye of eyeControllers) {
      // 1) Aperture blink (path morph OR ellipse ry/cy)
      if (eye.apertureMorph && eye.shapeEl && eye.shapeEl.tagName.toLowerCase() === 'path') {
        eye.shapeEl.setAttribute('d', morphSvgPath(eye.apertureMorph, null, b));
      } else if (eye.shapeEl && eye.shapeEl.tagName.toLowerCase() === 'ellipse') {
        const ry = b >= 0.998 ? 0 : Math.max(0.05, eye.openRy * (1.0 - b));
        const cy = eye.openCy + (eye.closedY - eye.openCy) * b;
        eye.shapeEl.setAttribute('ry', ry.toFixed(2));
        eye.shapeEl.setAttribute('cy', cy.toFixed(2));
      }

      // 2) Upper eyelid (path morph OR smooth vertical translation toward closedY)
      if (eye.lidUpperMorph && eye.lidUpperPathEl) {
        eye.lidUpperPathEl.setAttribute('d', morphSvgPath(eye.lidUpperMorph, null, b));
      } else if (eye.lidUpperEl) {
        const drop = (eye.closedY - eye.openCy + eye.openRy * 0.78) * b;
        applyTranslate(eye.lidUpperEl, 0, drop);
      }

      // 3) Subtle lower lid and brow follow (strictly 0 when blink=0 & lookY=0)
      if (eye.lidLowerEl) {
        applyTranslate(eye.lidLowerEl, 0, -eye.openRy * 0.08 * b);
      }
      if (eye.browEl) {
        applyTranslate(eye.browEl, 0, 1.5 * b + 0.35 * ly);
      }

      // 4) Gaze translation on all matching .gazeR / .gazeL elements
      for (const gEl of eye.gazeEls) {
        applyTranslate(gEl, lx, ly);
      }
    }

    applyMouthState(mouth);
  }

  function isPartAtRest(entry, groupMat) {
    if (!entry.chains || entry.chains.length === 0) return true;
    for (let c = 0; c < entry.chains.length; c++) {
      const ch = entry.chains[c];
      for (let i = 1; i < ch.nNodes; i++) {
        const rx = groupMat.a * ch.restPts[i].x + groupMat.b * ch.restPts[i].y + groupMat.tx;
        const ry = groupMat.c * ch.restPts[i].x + groupMat.d * ch.restPts[i].y + groupMat.ty;
        if (Math.hypot(ch.posX[i] - rx, ch.posY[i] - ry) > 0.025) {
          return false;
        }
      }
    }
    return true;
  }

  function computeChainMeanSignedDeg(ch, groupMat) {
    if (!ch || ch.nSeg < 1) return 0;
    const gRot = Math.atan2(groupMat.c, groupMat.a);
    let sum = 0;
    for (let j = 0; j < ch.nSeg; j++) {
      const dx = ch.posX[j + 1] - ch.posX[j];
      const dy = ch.posY[j + 1] - ch.posY[j];
      if (dx * dx + dy * dy < 1e-6) continue;
      sum += wrapAngleRad(Math.atan2(dy, dx) - (ch.restAngles[j] + gRot));
    }
    return ((sum / ch.nSeg) * 180.0) / Math.PI;
  }

  function renderSlices(groupMatrices) {
    for (const slice of slices) {
      if (slice.kind === 'png') {
        const ctx = slice.ctx;
        ctx.clearRect(0, 0, W, H);
        for (const entry of slice.parts) {
          if (!isPartVisible(entry.id) || !entry.image) continue;
          const m = (entry.group && groupMatrices[entry.group]) || PLAYER_IDENTITY_MAT;
          if (entry.mesh && !isPartAtRest(entry, m)) {
            deformMeshVertices(entry.mesh, physics.chainById, m, entry.deformedXY);
            drawDeformedMeshCanvas2D(ctx, entry.image, entry.mesh, entry.deformedXY, { bleedPx: 0.65 });
          } else {
            ctx.save();
            ctx.transform(m.a, m.c, m.b, m.d, m.tx, m.ty);
            ctx.drawImage(entry.image, 0, 0, W, H);
            ctx.restore();
          }
        }
      } else {
        for (const entry of slice.parts) {
          const m = (entry.group && groupMatrices[entry.group]) || PLAYER_IDENTITY_MAT;
          const tr = matToSvgTransform(m);
          if (tr) entry.svgGroupEl.setAttribute('transform', tr);
          else entry.svgGroupEl.removeAttribute('transform');

          if (entry.svgChainEl && entry.chains.length > 0) {
            const ch = entry.chains[0];
            const deg = computeChainMeanSignedDeg(ch, m);
            if (Math.abs(deg) > 0.02) {
              const px = ch.restPts[0].x;
              const py = ch.restPts[0].y;
              entry.svgChainEl.setAttribute('transform', `rotate(${deg.toFixed(2)} ${px.toFixed(1)} ${py.toFixed(1)})`);
            } else {
              entry.svgChainEl.removeAttribute('transform');
            }
          }
        }
      }
    }
  }

  function renderFxOverlay(groupMatrices) {
    fxCtx.clearRect(0, 0, W, H);
    const drawDryerFx =
      !captureMode &&
      ((activePoseMode && poseShowHairdryer) ||
        (!activePoseMode && hairdryer.enabled && hairdryer.power > 0.01));
    const drawDebug = activePoseMode ? poseShowDebug : showDebug && !captureMode;

    // 1) Hairdryer jet cone & subtle animated streamlines
    if (drawDryerFx) {
      const hd = activePoseMode && lastWindUsed.hairdryer?.enabled ? lastWindUsed.hairdryer : hairdryer;
      const rad = (hd.angleDeg * Math.PI) / 180.0;
      const ux = Math.cos(rad);
      const uy = Math.sin(rad);
      const nx = -uy;
      const ny = ux;
      const range = hd.range || 480;
      const coneTan = Math.tan(((hd.coneHalfAngleDeg || 22) * Math.PI) / 180.0);
      const r0 = hd.nozzleRadius || 26;
      const rEnd = r0 + range * coneTan;
      const pwr = clampNum(hd.power ?? (hd.speed ? hd.speed / 880 : 0.6), 0.15, 1.2);

      fxCtx.save();
      // Subtle translucent cone boundary
      fxCtx.beginPath();
      fxCtx.moveTo(hd.x + nx * r0, hd.y + ny * r0);
      fxCtx.lineTo(hd.x + ux * range + nx * rEnd, hd.y + uy * range + ny * rEnd);
      fxCtx.lineTo(hd.x + ux * range - nx * rEnd, hd.y + uy * range - ny * rEnd);
      fxCtx.lineTo(hd.x - nx * r0, hd.y - ny * r0);
      fxCtx.closePath();
      const grad = fxCtx.createLinearGradient(hd.x, hd.y, hd.x + ux * range, hd.y + uy * range);
      grad.addColorStop(0, `rgba(241, 245, 249, ${(0.09 * pwr).toFixed(3)})`);
      grad.addColorStop(1, 'rgba(241, 245, 249, 0)');
      fxCtx.fillStyle = grad;
      fxCtx.fill();

      if (draggingDryer) {
        fxCtx.setLineDash([5, 5]);
        fxCtx.strokeStyle = 'rgba(241, 245, 249, 0.25)';
        fxCtx.lineWidth = 1;
        fxCtx.stroke();
        fxCtx.setLineDash([]);
      }

      // Animated flowing streamlines
      const streamCount = Math.round(7 + pwr * 7);
      const flowSpeed = 240 + pwr * 480;
      fxCtx.lineCap = 'round';
      for (let i = 0; i < streamCount; i++) {
        const lane = streamCount > 1 ? (i / (streamCount - 1)) * 2 - 1 : 0; // -1..1
        const seed = (i * 0.371) % 1.0;
        const prog = ((simTime * (flowSpeed / range) + seed) % 1.0 + 1.0) % 1.0;
        const segLen = Math.min(range * 0.28, 36 + pwr * 68);
        const dStart = prog * range;
        const dEnd = Math.min(range, dStart + segLen);
        if (dEnd - dStart < 6) continue;

        const alpha = Math.sin(prog * Math.PI) * (0.16 + 0.36 * pwr) * (1.0 - 0.35 * Math.abs(lane));
        const wStart = (r0 + dStart * coneTan) * lane * 0.82;
        const wMid = (r0 + 0.5 * (dStart + dEnd) * coneTan) * lane * 0.82 + Math.sin(simTime * 12 + i * 1.9) * 3.5;
        const wEnd = (r0 + dEnd * coneTan) * lane * 0.82;

        fxCtx.beginPath();
        fxCtx.moveTo(hd.x + ux * dStart + nx * wStart, hd.y + uy * dStart + ny * wStart);
        fxCtx.quadraticCurveTo(
          hd.x + ux * (0.5 * (dStart + dEnd)) + nx * wMid,
          hd.y + uy * (0.5 * (dStart + dEnd)) + ny * wMid,
          hd.x + ux * dEnd + nx * wEnd,
          hd.y + uy * dEnd + ny * wEnd
        );
        fxCtx.strokeStyle = `rgba(241, 245, 249, ${alpha.toFixed(3)})`;
        fxCtx.lineWidth = 1.2 + 0.8 * pwr;
        fxCtx.stroke();
      }
      fxCtx.restore();
    }

    // 2) Bones & Mesh Debug Overlay
    if (drawDebug) {
      fxCtx.save();
      // Mesh triangle wireframes
      fxCtx.strokeStyle = 'rgba(255, 255, 255, 0.16)';
      fxCtx.lineWidth = 0.75;
      for (const entry of partEntries) {
        if (!entry.mesh || !isPartVisible(entry.id)) continue;
        const m = (entry.group && groupMatrices[entry.group]) || PLAYER_IDENTITY_MAT;
        const xy = deformMeshVertices(entry.mesh, physics.chainById, m, entry.deformedXY);
        const idx = entry.mesh.indices;
        fxCtx.beginPath();
        for (let t = 0; t < idx.length; t += 3) {
          const i0 = idx[t] * 2;
          const i1 = idx[t + 1] * 2;
          const i2 = idx[t + 2] * 2;
          fxCtx.moveTo(xy[i0], xy[i0 + 1]);
          fxCtx.lineTo(xy[i1], xy[i1 + 1]);
          fxCtx.lineTo(xy[i2], xy[i2 + 1]);
          fxCtx.lineTo(xy[i0], xy[i0 + 1]);
        }
        fxCtx.stroke();
      }

      // Sheet weft links
      if (physics.weftLinks.length > 0) {
        fxCtx.strokeStyle = 'rgba(148, 163, 184, 0.35)';
        fxCtx.setLineDash([3, 3]);
        fxCtx.lineWidth = 1;
        fxCtx.beginPath();
        for (const lk of physics.weftLinks) {
          fxCtx.moveTo(lk.chainA.posX[lk.nodeA], lk.chainA.posY[lk.nodeA]);
          fxCtx.lineTo(lk.chainB.posX[lk.nodeB], lk.chainB.posY[lk.nodeB]);
        }
        fxCtx.stroke();
        fxCtx.setLineDash([]);
      }

      // Physics bone chains with material colors & labels
      fxCtx.font = '11px ui-monospace, SFMono-Regular, Menlo, monospace';
      for (const ch of physics.chains) {
        const col = ch.mat.color || MATERIAL_PRESETS.long_hair.color;
        fxCtx.strokeStyle = col;
        fxCtx.lineWidth = 2.4;
        fxCtx.beginPath();
        for (let i = 0; i < ch.nNodes; i++) {
          if (i === 0) fxCtx.moveTo(ch.posX[0], ch.posY[0]);
          else fxCtx.lineTo(ch.posX[i], ch.posY[i]);
        }
        fxCtx.stroke();

        for (let i = 0; i < ch.nNodes; i++) {
          fxCtx.beginPath();
          fxCtx.arc(ch.posX[i], ch.posY[i], i === 0 ? 4.5 : 3.0, 0, PLAYER_TWO_PI);
          fxCtx.fillStyle = i === 0 ? '#ffffff' : col;
          fxCtx.fill();
          if (i === 0) {
            fxCtx.strokeStyle = col;
            fxCtx.lineWidth = 1.6;
            fxCtx.stroke();
          }
        }

        const label = `${ch.id} (${ch.mat.id})`;
        fxCtx.fillStyle = 'rgba(15, 16, 20, 0.78)';
        const tw = fxCtx.measureText(label).width;
        const lx = clampNum(ch.posX[0] + 7, 4, W - tw - 10);
        const ly = clampNum(ch.posY[0] - 8, 14, H - 6);
        fxCtx.fillRect(lx - 3, ly - 10, tw + 6, 14);
        fxCtx.fillStyle = col;
        fxCtx.fillText(label, lx, ly);
      }
      fxCtx.restore();
    }
  }

  // Hairdryer UI widget synchronization
  function currentPowerLevelId() {
    if (!hairdryer.enabled || hairdryer.power <= 0.01) return 'off';
    let best = POWER_LEVELS[1];
    let bestDiff = Infinity;
    for (let i = 1; i < POWER_LEVELS.length; i++) {
      const d = Math.abs(POWER_LEVELS[i].power - hairdryer.power);
      if (d < bestDiff) {
        bestDiff = d;
        best = POWER_LEVELS[i];
      }
    }
    return best.id;
  }

  function syncDryerWidget() {
    const showWidget = !captureMode && !activePoseMode && (hairdryer.visible || hairdryer.enabled);
    dryerEl.classList.toggle('is-visible', showWidget);
    dryerEl.classList.toggle('is-blowing', hairdryer.enabled && hairdryer.power > 0.01);
    dryerEl.classList.toggle('is-dragging', draggingDryer);
    dryerEl.style.left = `${(hairdryer.x / W) * 100}%`;
    dryerEl.style.top = `${(hairdryer.y / H) * 100}%`;
    dryerRotEl.style.transform = `rotate(${hairdryer.angleDeg.toFixed(1)}deg)`;
    const spd = hairdryer.enabled ? Math.round(hairdryer.power * hairdryer.maxSpeed) : 0;
    const pLvl = POWER_LEVELS.find((l) => l.id === currentPowerLevelId()) || POWER_LEVELS[0];
    dryerBadgeEl.textContent = `${lang === 'zh' ? pLvl.zh : pLvl.en} · ${spd}`;
  }

  function syncDockUI() {
    const t = PLAYER_I18N[lang] || PLAYER_I18N.en;
    playBtn.textContent = playing ? t.pause : t.play;
    playBtn.classList.toggle('is-active', playing);

    dryerToggleBtn.textContent = t.dryer;
    dryerToggleBtn.classList.toggle('is-active', hairdryer.visible || hairdryer.enabled);
    dryerBodyEl.title = t.dragTip;
    dryerAimEl.title = t.dragTip;

    const activePid = currentPowerLevelId();
    for (const lvl of POWER_LEVELS) {
      const b = powerBtns.get(lvl.id);
      b.textContent = lang === 'zh' ? lvl.zh : lvl.en;
      b.classList.toggle('is-active', lvl.id === activePid);
    }

    breezeBtn.textContent = t.breeze;
    breezeBtn.classList.toggle('is-active', ambientWind.enabled);

    gazeBtn.textContent = t.gaze;
    gazeBtn.classList.toggle('is-active', gazeFollow);

    debugBtn.textContent = t.debug;
    debugBtn.classList.toggle('is-active', showDebug);

    blinkBtn.textContent = t.blink;
    blinkBtn.classList.toggle('is-active', manualBlinkActive);

    mouthBtn.textContent = t.mouth;
    mouthBtn.classList.toggle('is-active', manualMouthOpen);

    exportPsdBtn.textContent =
      exportBusy === 'psd' ? t.exporting : exportFailedKind === 'psd' ? t.exportFailed : t.exportPsd;
    exportPsdBtn.title = t.exportPsdTitle;
    exportPsdBtn.disabled = exportBusy !== null;

    exportZipBtn.textContent =
      exportBusy === 'zip' ? t.exporting : exportFailedKind === 'zip' ? t.exportFailed : t.exportZip;
    exportZipBtn.title = t.exportZipTitle;
    exportZipBtn.disabled = exportBusy !== null;

    langBtn.textContent = t.langToggle;
    syncDryerWidget();
  }

  function currentPausedGroupMatrices() {
    return activePoseMode
      ? lastGroupMatrices
      : computeGroupMatrices(simTime, { headDeg: lastPoseHeadDeg, allowPointer: false });
  }

  function setPowerById(pid) {
    const lvl = POWER_LEVELS.find((l) => l.id === pid) || POWER_LEVELS[0];
    hairdryer.power = lvl.power;
    hairdryer.enabled = lvl.power > 0;
    if (lvl.power > 0) hairdryer.visible = true;
    activePoseMode = false;
    syncDockUI();
    if (!playing) {
      renderFxOverlay(currentPausedGroupMatrices());
    }
  }

  // Dock button bindings
  playBtn.addEventListener('click', () => {
    if (playing) api.stop();
    else api.play();
  });

  dryerToggleBtn.addEventListener('click', () => {
    if (hairdryer.visible || hairdryer.enabled) {
      hairdryer.visible = false;
      hairdryer.enabled = false;
      hairdryer.power = 0;
    } else {
      hairdryer.visible = true;
      hairdryer.enabled = true;
      hairdryer.power = POWER_LEVELS[2].power; // Med
    }
    activePoseMode = false;
    syncDockUI();
    if (!playing) renderFxOverlay(currentPausedGroupMatrices());
  });

  for (const lvl of POWER_LEVELS) {
    powerBtns.get(lvl.id).addEventListener('click', () => setPowerById(lvl.id));
  }

  breezeBtn.addEventListener('click', () => {
    ambientWind.enabled = !ambientWind.enabled;
    activePoseMode = false;
    syncDockUI();
  });

  gazeBtn.addEventListener('click', () => {
    gazeFollow = !gazeFollow;
    if (!gazeFollow) {
      pointerActive = false;
      pointerTargetX = 0;
      pointerTargetY = 0;
    }
    syncDockUI();
  });

  debugBtn.addEventListener('click', () => {
    showDebug = !showDebug;
    poseShowDebug = showDebug;
    syncDockUI();
    if (!playing) renderFxOverlay(currentPausedGroupMatrices());
  });

  blinkBtn.addEventListener('pointerdown', () => {
    manualBlinkActive = true;
    syncDockUI();
    if (!playing) applyExpressions(1, currentExpr.lookX, currentExpr.lookY, currentExpr.mouth);
  });
  const releaseBlink = () => {
    if (!manualBlinkActive) return;
    manualBlinkActive = false;
    syncDockUI();
    if (!playing) applyExpressions(0, currentExpr.lookX, currentExpr.lookY, currentExpr.mouth);
  };
  blinkBtn.addEventListener('pointerup', releaseBlink);
  blinkBtn.addEventListener('pointerleave', releaseBlink);
  blinkBtn.addEventListener('pointercancel', releaseBlink);

  mouthBtn.addEventListener('click', () => {
    manualMouthOpen = !manualMouthOpen;
    syncDockUI();
    if (!playing) applyExpressions(currentExpr.blink, currentExpr.lookX, currentExpr.lookY, manualMouthOpen ? 1 : 0);
  });

  function flashExportError(kind) {
    exportFailedKind = kind;
    if (exportFailTimer) clearTimeout(exportFailTimer);
    exportFailTimer = setTimeout(() => {
      exportFailedKind = null;
      exportFailTimer = null;
      if (!destroyed) syncDockUI();
    }, 2400);
  }

  exportPsdBtn.addEventListener('click', async () => {
    if (exportBusy !== null) return;
    exportBusy = 'psd';
    exportFailedKind = null;
    syncDockUI();
    try {
      await new Promise((r) => requestAnimationFrame(() => r()));
      await api.downloadPsd();
    } catch (err) {
      if (typeof console !== 'undefined' && console.error) console.error('PSD export failed:', err);
      flashExportError('psd');
    } finally {
      exportBusy = null;
      if (!destroyed) syncDockUI();
    }
  });

  exportZipBtn.addEventListener('click', async () => {
    if (exportBusy !== null) return;
    exportBusy = 'zip';
    exportFailedKind = null;
    syncDockUI();
    try {
      await new Promise((r) => requestAnimationFrame(() => r()));
      await api.downloadZip();
    } catch (err) {
      if (typeof console !== 'undefined' && console.error) console.error('ZIP export failed:', err);
      flashExportError('zip');
    } finally {
      exportBusy = null;
      if (!destroyed) syncDockUI();
    }
  });

  langBtn.addEventListener('click', () => {
    lang = lang === 'zh' ? 'en' : 'zh';
    syncDockUI();
  });

  // Pointer interaction: Hairdryer drag & aim + gaze tracking
  function clientToCanvas(clientX, clientY) {
    const rect = stageEl.getBoundingClientRect();
    if (!rect.width || !rect.height) return { x: W / 2, y: H / 2 };
    return {
      x: ((clientX - rect.left) / rect.width) * W,
      y: ((clientY - rect.top) / rect.height) * H,
    };
  }

  let dragMode = null; // 'move' | 'aim'
  let dragOffsetX = 0;
  let dragOffsetY = 0;

  dryerBodyEl.addEventListener('pointerdown', (e) => {
    e.stopPropagation();
    dryerBodyEl.setPointerCapture(e.pointerId);
    const pt = clientToCanvas(e.clientX, e.clientY);
    dragMode = 'move';
    draggingDryer = true;
    dragOffsetX = hairdryer.x - pt.x;
    dragOffsetY = hairdryer.y - pt.y;
    syncDryerWidget();
  });

  dryerBodyEl.addEventListener('dblclick', (e) => {
    e.stopPropagation();
    const curIdx = POWER_LEVELS.findIndex((l) => l.id === currentPowerLevelId());
    const nextLvl = POWER_LEVELS[(curIdx + 1) % POWER_LEVELS.length];
    setPowerById(nextLvl.id);
    if (nextLvl.id === 'off') hairdryer.visible = true;
    syncDockUI();
  });

  dryerAimEl.addEventListener('pointerdown', (e) => {
    e.stopPropagation();
    dryerAimEl.setPointerCapture(e.pointerId);
    dragMode = 'aim';
    draggingDryer = true;
    syncDryerWidget();
  });

  const onDryerPointerMove = (e) => {
    if (!dragMode) return;
    const pt = clientToCanvas(e.clientX, e.clientY);
    if (dragMode === 'move') {
      hairdryer.x = clampNum(pt.x + dragOffsetX, -40, W + 40);
      hairdryer.y = clampNum(pt.y + dragOffsetY, -40, H + 40);
    } else if (dragMode === 'aim') {
      hairdryer.angleDeg = (Math.atan2(pt.y - hairdryer.y, pt.x - hairdryer.x) * 180.0) / Math.PI;
    }
    syncDryerWidget();
    if (!playing) renderFxOverlay(currentPausedGroupMatrices());
  };

  const onDryerPointerUp = () => {
    if (!dragMode) return;
    dragMode = null;
    draggingDryer = false;
    syncDryerWidget();
  };

  dryerBodyEl.addEventListener('pointermove', onDryerPointerMove);
  dryerBodyEl.addEventListener('pointerup', onDryerPointerUp);
  dryerBodyEl.addEventListener('pointercancel', onDryerPointerUp);
  dryerAimEl.addEventListener('pointermove', onDryerPointerMove);
  dryerAimEl.addEventListener('pointerup', onDryerPointerUp);
  dryerAimEl.addEventListener('pointercancel', onDryerPointerUp);

  const onDryerWheel = (e) => {
    e.preventDefault();
    hairdryer.angleDeg = ((hairdryer.angleDeg + (e.deltaY > 0 ? 6 : -6) + 540) % 360) - 180;
    syncDryerWidget();
    if (!playing) renderFxOverlay(currentPausedGroupMatrices());
  };
  dryerBodyEl.addEventListener('wheel', onDryerWheel, { passive: false });
  dryerAimEl.addEventListener('wheel', onDryerWheel, { passive: false });

  const onViewportPointerMove = (e) => {
    if (!gazeFollow || draggingDryer || captureMode) return;
    const rect = stageEl.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    pointerActive = true;
    pointerTargetX = clampNum(((e.clientX - rect.left) / rect.width) * 2 - 1, -1, 1);
    pointerTargetY = clampNum(((e.clientY - rect.top) / rect.height) * 2 - 1, -1, 1);
  };
  const onViewportPointerLeave = () => {
    pointerActive = false;
    pointerTargetX = 0;
    pointerTargetY = 0;
  };
  viewportEl.addEventListener('pointermove', onViewportPointerMove);
  viewportEl.addEventListener('pointerleave', onViewportPointerLeave);

  // Animation Loop
  function tick(ts) {
    if (destroyed || !playing) {
      rafId = null;
      return;
    }
    if (lastRafTs === null) lastRafTs = ts;
    const dt = clampNum((ts - lastRafTs) / 1000.0, 1 / 240, 0.05);
    lastRafTs = ts;
    simTime += dt;

    // Ease pointer follow
    const ease = 1 - Math.exp(-9.0 * dt);
    smoothPointerX += (pointerTargetX - smoothPointerX) * ease;
    smoothPointerY += (pointerTargetY - smoothPointerY) * ease;

    const groupMatrices = computeGroupMatrices(simTime, { allowPointer: true });
    lastGroupMatrices = groupMatrices;
    lastWindUsed = {
      ambient: { ...ambientWind },
      hairdryer: { ...hairdryer },
    };
    physics.step(dt, simTime, groupMatrices, lastWindUsed);

    // Compute live idle / interactive expressions
    const blinkVal = manualBlinkActive ? 1.0 : computeIdleBlink(simTime, blinkIntervalSec);
    let lx = 0;
    let ly = 0;
    if (gazeFollow && pointerActive) {
      lx =
        smoothPointerX >= 0
          ? smoothPointerX * eyeRange.lookX[1]
          : -smoothPointerX * eyeRange.lookX[0];
      ly =
        smoothPointerY >= 0
          ? smoothPointerY * eyeRange.lookY[1]
          : -smoothPointerY * eyeRange.lookY[0];
    } else if (gazeWanderEnabled) {
      const wp = (PLAYER_TWO_PI * simTime) / loopSeconds;
      lx = Math.sin(wp) * 0.42 * eyeRange.lookX[1];
      ly = Math.sin(wp * 2.0 + 0.6) * 0.25 * eyeRange.lookY[1];
    }
    const mouthVal = manualMouthOpen ? 1.0 : 0.0;

    applyExpressions(blinkVal, lx, ly, mouthVal);
    renderSlices(groupMatrices);
    renderFxOverlay(groupMatrices);

    rafId = requestAnimationFrame(tick);
  }

  function startLoop() {
    if (destroyed || rafId !== null) return;
    lastRafTs = null;
    rafId = requestAnimationFrame(tick);
  }

  function stopLoop() {
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    lastRafTs = null;
  }

  // Public deterministic & interactive API
  const api = {
    ready: null,
    range: {
      lookX: [...eyeRange.lookX],
      lookY: [...eyeRange.lookY],
    },
    partIds: [...partIds],

    stop() {
      playing = false;
      stopLoop();
      syncDockUI();
    },

    play() {
      activePoseMode = false;
      lastPoseHeadDeg = null;
      poseShowHairdryer = false;
      poseShowDebug = false;
      playing = true;
      syncDockUI();
      startLoop();
    },

    pose(state = {}) {
      playing = false;
      stopLoop();
      activePoseMode = true;
      poseShowHairdryer = Boolean(state.showHairdryer);
      poseShowDebug = Boolean(state.showDebug);

      const t = Number(state.time ?? 0) || 0;
      const blink = clampNum(Number(state.blink ?? 0) || 0, 0, 1);
      const lookX = clampNum(Number(state.lookX ?? 0) || 0, eyeRange.lookX[0], eyeRange.lookX[1]);
      const lookY = clampNum(Number(state.lookY ?? 0) || 0, eyeRange.lookY[0], eyeRange.lookY[1]);
      const mouth = Number(state.mouth ?? 0) || 0;
      const headDeg =
        state.headDeg != null && Number.isFinite(Number(state.headDeg))
          ? Number(state.headDeg)
          : null;
      lastPoseHeadDeg = headDeg;

      simTime = t;
      const groupMatrices = computeGroupMatrices(t, { headDeg, allowPointer: false });
      lastGroupMatrices = groupMatrices;

      const hasWind = state.wind != null;
      const hasDryer = state.hairdryer != null;
      const reqSteps =
        state.physicsSteps != null ? Math.max(0, Math.round(Number(state.physicsSteps))) : null;

      if (hasWind || hasDryer || (reqSteps !== null && reqSteps > 0)) {
        const poseWind = {
          ambient: hasWind
            ? {
                enabled: true,
                gustAmp: 0,
                gustFreqHz: 0,
                loopSeconds,
                ...state.wind,
              }
            : hasDryer
              ? { enabled: false, speed: 0 }
              : { ...ambientWind },
          hairdryer: hasDryer
            ? {
                ...hairdryer,
                enabled: true,
                ...state.hairdryer,
              }
            : { enabled: false, power: 0 },
        };
        lastWindUsed = poseWind;
        physics.reset(groupMatrices);
        const steps = reqSteps ?? 90;
        const stepDt = 1.0 / 60.0;
        for (let k = 1; k <= steps; k++) {
          physics.step(stepDt, t + k * stepDt, groupMatrices, poseWind);
        }
      } else {
        lastWindUsed = {
          ambient: { enabled: false, speed: 0 },
          hairdryer: { enabled: false, power: 0 },
        };
        physics.reset(groupMatrices);
      }

      applyExpressions(blink, lookX, lookY, mouth);
      renderSlices(groupMatrices);
      renderFxOverlay(groupMatrices);
      syncDockUI();
    },

    setVisibleParts(ids) {
      if (ids == null) {
        visiblePartSet = null;
      } else {
        visiblePartSet = new Set(Array.isArray(ids) ? ids : []);
      }
      applyVisibility();
      const groupMatrices = activePoseMode
        ? lastGroupMatrices
        : computeGroupMatrices(simTime, { headDeg: lastPoseHeadDeg, allowPointer: !activePoseMode });
      renderSlices(groupMatrices);
      renderFxOverlay(groupMatrices);
    },

    setWind(cfg = {}) {
      if (cfg && typeof cfg === 'object') {
        Object.assign(ambientWind, cfg);
      }
      syncDockUI();
    },

    setHairdryer(cfg = {}) {
      if (cfg && typeof cfg === 'object') {
        Object.assign(hairdryer, cfg);
        if (cfg.enabled) hairdryer.visible = true;
      }
      syncDockUI();
      if (!playing) {
        const gm = activePoseMode ? lastGroupMatrices : computeGroupMatrices(simTime, { allowPointer: false });
        renderFxOverlay(gm);
      }
    },

    getPhysicsState() {
      const chains = physics.getMetrics();
      const byId = {};
      for (const m of chains) byId[m.id] = m;
      return {
        time: simTime,
        chains,
        byId,
      };
    },

    enterCaptureMode() {
      captureMode = true;
      document.documentElement.classList.add('l2d-capture-mode');
      document.body.classList.add('l2d-capture-mode');
      rootEl.classList.add('is-capture-mode');
      fitStage();
      const groupMatrices = activePoseMode
        ? lastGroupMatrices
        : computeGroupMatrices(simTime, { headDeg: lastPoseHeadDeg, allowPointer: false });
      renderSlices(groupMatrices);
      renderFxOverlay(groupMatrices);
      syncDryerWidget();
    },

    exitCaptureMode() {
      captureMode = false;
      document.documentElement.classList.remove('l2d-capture-mode');
      document.body.classList.remove('l2d-capture-mode');
      rootEl.classList.remove('is-capture-mode');
      fitStage();
      const groupMatrices = activePoseMode
        ? lastGroupMatrices
        : computeGroupMatrices(simTime, { headDeg: lastPoseHeadDeg, allowPointer: !activePoseMode });
      renderSlices(groupMatrices);
      renderFxOverlay(groupMatrices);
      syncDryerWidget();
    },

    async exportPsdBytes() {
      if (api.ready) await api.ready;
      return exportLive2DPsdBytes({
        width: W,
        height: H,
        sortedParts,
        partById,
        restDefsXml,
        restSvgInnerById,
        mouthOpenId,
      });
    },

    exportZipBytes() {
      return buildLive2DBundleZip({
        title: bundleTitle,
        rig,
        pngDataUrls,
        svgParts: svgPartsMap,
      });
    },

    async downloadPsd(filename) {
      const bytes = await api.exportPsdBytes();
      const outName = filename || `${exportSlug}.psd`;
      triggerBinaryDownload(bytes, outName, 'image/vnd.adobe.photoshop');
      return outName;
    },

    async downloadZip(filename) {
      if (api.ready) await api.ready;
      const bytes = api.exportZipBytes();
      const outName = filename || `${exportSlug}-live2d-bundle.zip`;
      triggerBinaryDownload(bytes, outName, 'application/zip');
      return outName;
    },

    destroy() {
      destroyed = true;
      stopLoop();
      if (exportFailTimer) {
        clearTimeout(exportFailTimer);
        exportFailTimer = null;
      }
      if (resizeObserver) resizeObserver.disconnect();
      if (typeof window !== 'undefined') window.removeEventListener('resize', onWindowResize);
      if (options.exposeGlobal !== false && typeof window !== 'undefined' && window.live2d === api) {
        delete window.live2d;
      }
      mountEl.innerHTML = '';
    },
  };

  // Preload all PNG layers, build LBS meshes for parts with chains, and render initial frame
  api.ready = (async () => {
    const pngEntries = partEntries.filter((e) => e.kind === 'png');
    const images = await Promise.all(pngEntries.map((e) => loadImage(pngDataUrls[e.id])));

    let offCanvas = null;
    let offCtx = null;

    for (let i = 0; i < pngEntries.length; i++) {
      const entry = pngEntries[i];
      const img = images[i];
      entry.image = img;
      if (!img || entry.chains.length === 0) continue;

      if (!offCanvas) {
        offCanvas = document.createElement('canvas');
        offCanvas.width = W;
        offCanvas.height = H;
        offCtx = offCanvas.getContext('2d', { willReadFrequently: true });
      }
      offCtx.clearRect(0, 0, W, H);
      offCtx.drawImage(img, 0, 0, W, H);
      const rgba = offCtx.getImageData(0, 0, W, H).data;
      const bbox = computeAlphaBbox(rgba, W, H, 8);
      if (!bbox.empty) {
        entry.mesh = buildLayerMesh(bbox, W, H, entry.chains, {
          cols: entry.meshCols,
          rows: entry.meshRows,
          blendMode: entry.blendMode,
          alphaData: rgba,
          alphaWidth: W,
          alphaHeight: H,
        });
        entry.deformedXY = new Float32Array(entry.mesh.vertexCount * 2);
      }
    }

    if (destroyed) return api;
    fitStage();
    syncDockUI();
    applyVisibility();
    const initMats = computeGroupMatrices(0, { allowPointer: false });
    lastGroupMatrices = initMats;
    physics.reset(initMats);
    applyExpressions(0, 0, 0, 0);
    renderSlices(initMats);
    renderFxOverlay(initMats);
    if (playing) startLoop();
    return api;
  })();

  if (options.exposeGlobal !== false && typeof window !== 'undefined') {
    window.live2d = api;
  }

  return api;
}

export const createPlayer = createLive2DPlayer;
