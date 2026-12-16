/**
 * Offline Live2D Exporters (`exporters.js`).
 *
 * Pure-JS, zero-dependency, 100% offline encoders for:
 *  1) Adobe Photoshop `.psd` (8-bit RGBA, PackBits RLE, tight per-layer bounds,
 *     UTF-16BE `luni` names, Photoshop clipping masks for iris/highlight on sclera,
 *     and merged composite preview) — directly importable in Live2D Cubism Editor,
 *     Photoshop, Photopea, CLIP STUDIO PAINT, and Krita.
 *  2) Portable `.zip` bundle (`rig.json`, `layers/*.{png,svg}`, `manifest.json`,
 *     `README.md`) — ZIP 2.0 Store with IEEE CRC-32 and UTF-8 flags, ready for
 *     external renderers and game engines.
 *
 * Works in both browser (ES module or bundled IIFE) and Node.js unit tests.
 */

import { MATERIAL_PRESETS } from './materials.js';

const EXP_SVG_NS = 'http://www.w3.org/2000/svg';
const TEXT_ENCODER = typeof TextEncoder !== 'undefined' ? new TextEncoder() : null;

// Compact standard sRGB ICC profile (LittleCMS sRGB built-in, 588 bytes, "No copyright, use freely")
const SRGB_ICC_PROFILE_B64 =
  'AAACTGxjbXMEQAAAbW50clJHQiBYWVogB+oADAAQABAAKQAYYWNzcEFQUEwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPbWAAEAAAAA0y1sY21z' +
  'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAALZGVzYwAAAQgAAAA2Y3BydAAAAUAAAABMd3RwdAAAAYwAAAAU' +
  'Y2hhZAAAAaAAAAAsclhZWgAAAcwAAAAUYlhZWgAAAeAAAAAUZ1hZWgAAAfQAAAAUclRSQwAAAggAAAAgZ1RSQwAAAggAAAAgYlRSQwAAAggAAAAg' +
  'Y2hybQAAAigAAAAkbWx1YwAAAAAAAAABAAAADGVuVVMAAAAaAAAAHABzAFIARwBCACAAYgB1AGkAbAB0AC0AaQBuAABtbHVjAAAAAAAAAAEAAAAM' +
  'ZW5VUwAAADAAAAAcAE4AbwAgAGMAbwBwAHkAcgBpAGcAaAB0ACwAIAB1AHMAZQAgAGYAcgBlAGUAbAB5WFlaIAAAAAAAAPbWAAEAAAAA0y1zZjMy' +
  'AAAAAAABDEIAAAXe///zJQAAB5MAAP2Q///7of///aIAAAPcAADAblhZWiAAAAAAAABvoAAAOPUAAAOQWFlaIAAAAAAAACSfAAAPhAAAtsNYWVog' +
  'AAAAAAAAYpcAALeHAAAY2XBhcmEAAAAAAAMAAAACZmYAAPKnAAANWQAAE9AAAApbY2hybQAAAAAAAwAAAACj1wAAVHsAAEzNAACZmgAAJmYAAA9c';

function utf8Bytes(str) {
  const s = String(str ?? '');
  if (TEXT_ENCODER) return TEXT_ENCODER.encode(s);
  const out = [];
  for (let i = 0; i < s.length; i++) {
    let c = s.charCodeAt(i);
    if (c < 0x80) {
      out.push(c);
    } else if (c < 0x800) {
      out.push(0xc0 | (c >> 6), 0x80 | (c & 0x3f));
    } else if (c >= 0xd800 && c <= 0xdbff && i + 1 < s.length) {
      const c2 = s.charCodeAt(++i);
      const cp = 0x10000 + (((c & 0x3ff) << 10) | (c2 & 0x3ff));
      out.push(
        0xf0 | (cp >> 18),
        0x80 | ((cp >> 12) & 0x3f),
        0x80 | ((cp >> 6) & 0x3f),
        0x80 | (cp & 0x3f)
      );
    } else {
      out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 0x3f), 0x80 | (c & 0x3f));
    }
  }
  return new Uint8Array(out);
}

function bytesToBase64(bytes) {
  if (typeof Buffer !== 'undefined' && typeof btoa === 'undefined') {
    return Buffer.from(bytes).toString('base64');
  }
  let bin = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}

export function decodeDataUrlBytes(dataUrl) {
  if (typeof dataUrl !== 'string') return new Uint8Array(0);
  const comma = dataUrl.indexOf(',');
  if (comma < 0) return new Uint8Array(0);
  const meta = dataUrl.slice(0, comma);
  const payload = dataUrl.slice(comma + 1);
  if (/;base64$/i.test(meta)) {
    if (typeof atob === 'function') {
      const bin = atob(payload);
      const out = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
      return out;
    }
    if (typeof Buffer !== 'undefined') {
      return new Uint8Array(Buffer.from(payload, 'base64'));
    }
  }
  return utf8Bytes(decodeURIComponent(payload));
}

export function sanitizeSlug(name, fallback = 'live2d-character') {
  const cleaned = String(name || '')
    .trim()
    .replace(/\s*[—–-]\s*Live2D\s*Preview\s*$/i, '')
    .replace(/[^\p{L}\p{N}_-]+/gu, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '');
  return cleaned || fallback;
}

function sanitizeArchivePath(relPath, fallback) {
  const raw = String(relPath || fallback || 'file')
    .replace(/\u0000/g, '')
    .replace(/[\x01-\x1f\x7f]/g, '')
    .replace(/\\/g, '/')
    .replace(/^[a-zA-Z]:+/, '');
  const parts = raw
    .split('/')
    .map((p) => p.trim().replace(/^[a-zA-Z]:+/, ''))
    .filter((p) => p && p !== '.' && p !== '..');
  return parts.length ? parts.join('/') : fallback;
}

function makeUniqueArchivePath(candidate, seenPaths) {
  let path = candidate;
  if (!seenPaths.has(path)) {
    seenPaths.add(path);
    return path;
  }
  const slash = candidate.lastIndexOf('/');
  const dir = slash >= 0 ? candidate.slice(0, slash + 1) : '';
  const base = slash >= 0 ? candidate.slice(slash + 1) : candidate;
  const dot = base.lastIndexOf('.');
  const stem = dot > 0 ? base.slice(0, dot) : base;
  const ext = dot > 0 ? base.slice(dot) : '';
  let n = 2;
  while (seenPaths.has(`${dir}${stem}_${n}${ext}`)) n++;
  path = `${dir}${stem}_${n}${ext}`;
  seenPaths.add(path);
  return path;
}

/* =========================================================================
 * 1. Pure-JS ZIP Archive Builder (ZIP 2.0 Store + IEEE CRC-32 + UTF-8)
 * ========================================================================= */

let _crc32Table = null;
function getCrc32Table() {
  if (_crc32Table) return _crc32Table;
  const tbl = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) {
      c = (c & 1) !== 0 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    tbl[i] = c >>> 0;
  }
  _crc32Table = tbl;
  return tbl;
}

export function computeCrc32(bytes) {
  const tbl = getCrc32Table();
  let crc = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) {
    crc = tbl[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function getDosDateTime(date = new Date()) {
  const yr = Math.max(1980, Math.min(2107, date.getFullYear()));
  const mo = date.getMonth() + 1;
  const da = date.getDate();
  const hr = date.getHours();
  const mi = date.getMinutes();
  const se = Math.floor(date.getSeconds() / 2);
  return {
    dosDate: ((yr - 1980) << 9) | (mo << 5) | da,
    dosTime: (hr << 11) | (mi << 5) | se,
  };
}

/**
 * Build a standard ZIP 2.0 archive (Store method, UTF-8 filenames).
 *
 * @param {Array<{ name: string, data: Uint8Array | string }>} entries
 * @param {Date} [mtime]
 * @returns {Uint8Array}
 */
export function buildZipArchive(entries, mtime = new Date()) {
  if (!Array.isArray(entries)) {
    throw new Error('buildZipArchive requires an array of entries');
  }
  if (entries.length > 0xffff) {
    throw new Error(`ZIP entry count ${entries.length} exceeds ZIP 2.0 limit (65535)`);
  }
  const { dosDate, dosTime } = getDosDateTime(mtime);
  const prepared = [];
  const seenNames = new Set();
  let localTotal = 0;
  let centralTotal = 0;

  for (const item of entries) {
    const safeName = makeUniqueArchivePath(sanitizeArchivePath(item.name, 'file.bin'), seenNames);
    const nameBytes = utf8Bytes(safeName);
    if (nameBytes.length > 0xffff) {
      throw new Error(`ZIP entry name exceeds 65535 bytes: ${safeName.slice(0, 64)}`);
    }
    const dataBytes =
      item.data instanceof Uint8Array
        ? item.data
        : typeof item.data === 'string'
          ? utf8Bytes(item.data)
          : new Uint8Array(item.data || 0);
    if (dataBytes.length > 0xffffffff) {
      throw new Error(`ZIP entry size exceeds 4 GiB ZIP 2.0 limit: ${safeName}`);
    }
    const crc = computeCrc32(dataBytes);
    const offset = localTotal;
    if (offset > 0xffffffff) {
      throw new Error('ZIP archive offset exceeds 4 GiB ZIP 2.0 limit');
    }
    localTotal += 30 + nameBytes.length + dataBytes.length;
    centralTotal += 46 + nameBytes.length;
    if (localTotal > 0xffffffff || centralTotal > 0xffffffff) {
      throw new Error('ZIP archive total size exceeds 4 GiB ZIP 2.0 limit');
    }
    prepared.push({ nameBytes, dataBytes, crc, offset });
  }

  const out = new Uint8Array(localTotal + centralTotal + 22);
  const view = new DataView(out.buffer);
  let pos = 0;

  // Local file headers + file data
  for (const e of prepared) {
    view.setUint32(pos, 0x04034b50, true);
    view.setUint16(pos + 4, 20, true); // version needed 2.0
    view.setUint16(pos + 6, 0x0800, true); // UTF-8 flag
    view.setUint16(pos + 8, 0, true); // Store
    view.setUint16(pos + 10, dosTime, true);
    view.setUint16(pos + 12, dosDate, true);
    view.setUint32(pos + 14, e.crc, true);
    view.setUint32(pos + 18, e.dataBytes.length, true);
    view.setUint32(pos + 22, e.dataBytes.length, true);
    view.setUint16(pos + 26, e.nameBytes.length, true);
    view.setUint16(pos + 28, 0, true); // extra length
    pos += 30;
    out.set(e.nameBytes, pos);
    pos += e.nameBytes.length;
    out.set(e.dataBytes, pos);
    pos += e.dataBytes.length;
  }

  // Central directory records
  const centralStart = pos;
  for (const e of prepared) {
    view.setUint32(pos, 0x02014b50, true);
    view.setUint16(pos + 4, 20, true); // version made by
    view.setUint16(pos + 6, 20, true); // version needed
    view.setUint16(pos + 8, 0x0800, true); // UTF-8 flag
    view.setUint16(pos + 10, 0, true); // Store
    view.setUint16(pos + 12, dosTime, true);
    view.setUint16(pos + 14, dosDate, true);
    view.setUint32(pos + 16, e.crc, true);
    view.setUint32(pos + 20, e.dataBytes.length, true);
    view.setUint32(pos + 24, e.dataBytes.length, true);
    view.setUint16(pos + 28, e.nameBytes.length, true);
    view.setUint16(pos + 30, 0, true); // extra
    view.setUint16(pos + 32, 0, true); // comment
    view.setUint16(pos + 34, 0, true); // disk start
    view.setUint16(pos + 36, 0, true); // internal attrs
    view.setUint32(pos + 38, 0, true); // external attrs
    view.setUint32(pos + 42, e.offset, true);
    pos += 46;
    out.set(e.nameBytes, pos);
    pos += e.nameBytes.length;
  }

  // End of Central Directory (EOCD)
  view.setUint32(pos, 0x06054b50, true);
  view.setUint16(pos + 4, 0, true);
  view.setUint16(pos + 6, 0, true);
  view.setUint16(pos + 8, prepared.length, true);
  view.setUint16(pos + 10, prepared.length, true);
  view.setUint32(pos + 12, centralTotal, true);
  view.setUint32(pos + 16, centralStart, true);
  view.setUint16(pos + 20, 0, true);

  return out;
}

/**
 * Build a portable Live2D asset bundle ZIP (rig.json + layers/*.{png,svg} + manifest + README).
 *
 * @param {{ rig: object, pngDataUrls?: Record<string, string>, svgParts?: Record<string, any>, title?: string }} bundle
 * @returns {Uint8Array}
 */
export function buildLive2DBundleZip(bundle) {
  const rig = bundle?.rig || {};
  const pngDataUrls = bundle?.pngDataUrls || {};
  const svgParts = bundle?.svgParts || {};
  const title = bundle?.title || 'Live2D Character';
  const parts = Array.isArray(rig.parts) ? rig.parts : [];
  const chains = Array.isArray(rig.chains) ? rig.chains : [];

  // Reserve metadata paths first and rewrite cloned rig.parts[].file to match actual ZIP paths 1:1
  const seenPaths = new Set(['rig.json', 'manifest.json', 'README.md']);
  const exportedParts = [];
  const layerEntries = [];

  for (const part of parts) {
    const pid = String(part?.id || 'part');
    const kind = part?.kind === 'svg' ? 'svg' : 'png';
    const fallbackPath = `layers/${sanitizeSlug(pid, 'part')}.${kind}`;
    const candidate = sanitizeArchivePath(part?.file || fallbackPath, fallbackPath);
    const relPath = makeUniqueArchivePath(candidate, seenPaths);
    exportedParts.push({ ...part, file: relPath });

    if (kind === 'png') {
      const bytes = decodeDataUrlBytes(pngDataUrls[pid] || '');
      layerEntries.push({ name: relPath, data: bytes });
    } else {
      const raw = svgParts[pid];
      let svgText = '';
      if (typeof raw === 'string') {
        svgText = raw;
      } else if (raw && typeof raw === 'object') {
        const w = Array.isArray(rig.canvas) ? rig.canvas[0] : 896;
        const h = Array.isArray(rig.canvas) ? rig.canvas[1] : 1200;
        const defs = raw.defs ? `<defs>${raw.defs}</defs>` : '';
        svgText = `<svg xmlns="${EXP_SVG_NS}" viewBox="0 0 ${w} ${h}">${defs}${raw.inner || ''}</svg>\n`;
      }
      layerEntries.push({ name: relPath, data: svgText });
    }
  }

  const exportedRig = { ...rig, parts: exportedParts };
  const rigJsonText = JSON.stringify(exportedRig, null, 2) + '\n';
  const materials = Array.from(new Set(chains.map((c) => c?.material).filter(Boolean))).sort();
  const materialPresets = {};
  for (const key of Object.keys(MATERIAL_PRESETS || {})) {
    materialPresets[key] = { ...MATERIAL_PRESETS[key] };
  }

  const fileManifest = ['rig.json', ...layerEntries.map((e) => e.name), 'manifest.json', 'README.md'];
  const manifestObj = {
    format: 'meowa-live2d-hybrid-v2',
    version: Number(rig.version) || 2,
    title,
    canvas: Array.isArray(rig.canvas) ? rig.canvas : [896, 1200],
    partCount: exportedParts.length,
    pngCount: exportedParts.filter((p) => p?.kind !== 'svg').length,
    svgCount: exportedParts.filter((p) => p?.kind === 'svg').length,
    chainCount: chains.length,
    materials,
    materialPresets,
    exportedAt: new Date().toISOString(),
    files: fileManifest,
  };

  const mouthOpenId = rig?.mouth?.openId || 'mouth_open';
  const readmeText = [
    `# ${title} — Live2D Hybrid Asset Bundle`,
    '',
    'Exported offline from Meowa Live2D Hybrid Player.',
    '',
    '## Contents',
    '- `rig.json`: Complete Live2D v2 rig specification (canvas, hierarchical `groups`, `zIndex`-ordered `parts`, `eyes`, `mouth`, `chains` physics, `idle`). Every `parts[].file` matches its exact path in this ZIP.',
    '- `layers/*.png`: Full-canvas transparent RGBA raster parts (pixel-aligned to `rig.json` canvas).',
    '- `layers/*.svg`: Pure-vector facial/micro parts (`viewBox="0 0 W H"`).',
    '- `manifest.json`: Inventory plus complete `materialPresets` physics parameters for all 8 material tiers.',
    '',
    '## Rendering Rules for External Renderers',
    '1. **Order & Canvas**: Render `rig.parts` in ascending `zIndex` order under the shared pixel canvas `[0, W] x [0, H]`.',
    '2. **Shared SVG `<defs>` & `clipBy`**: Lift `<defs>` (such as `clipPath#aperture_R` / `aperture_L` and gradients, typically declared in `sclera_R/L.svg`) into a shared `<defs>` container before rendering SVG parts, and apply `clip-path="url(#<part.clipBy>)"` to every SVG part that declares `clipBy`.',
    `3. **Default Mouth State**: Hide \`${mouthOpenId}\` (\`rig.mouth.openId\`) when \`mouth < 0.5\`, and hide \`rig.mouth.closedId\` when \`mouth >= 0.5\`.`,
    '4. **Soft-Body Physics**: For PNG parts attached to `rig.chains`, look up each chain\'s `material` in `manifest.json` (`materialPresets`), apply optional `chain.overrides`, and deform meshes via LBS skinning (`blendMode: "isolated"` or `"sheet"`).',
    '5. **Live2D Cubism / Photoshop**: Use **Export PSD** in the preview page to get an 8-bit sRGB layered `.psd` (in Live2D Cubism Editor, set `iris_R/L` and `highlight_R/L` Clipping IDs to `sclera_R/L` after import so full unclipped irises support gaze movement).',
    '',
  ].join('\n');

  const entries = [
    { name: 'rig.json', data: rigJsonText },
    ...layerEntries,
    { name: 'manifest.json', data: JSON.stringify(manifestObj, null, 2) + '\n' },
    { name: 'README.md', data: readmeText },
  ];

  return buildZipArchive(entries);
}

/* =========================================================================
 * 2. Pure-JS Adobe Photoshop PSD Encoder (8-bit RGBA + PackBits RLE)
 * ========================================================================= */

/**
 * PackBits RLE encoder for a single scanline (Adobe Photoshop spec).
 *
 * @param {Uint8Array} row
 * @returns {Uint8Array}
 */
export function encodePackBitsRow(row) {
  const n = row.length;
  if (n === 0) return new Uint8Array(0);
  const out = [];
  let i = 0;

  while (i < n) {
    // Check for a run of >= 3 identical bytes
    let runLen = 1;
    while (i + runLen < n && runLen < 128 && row[i + runLen] === row[i]) {
      runLen++;
    }
    if (runLen >= 3) {
      out.push((257 - runLen) & 0xff, row[i]);
      i += runLen;
      continue;
    }

    // Collect literal bytes until a run of >= 3 starts or 128 bytes reached
    const litStart = i;
    let litLen = 0;
    while (i < n && litLen < 128) {
      if (i + 2 < n && row[i] === row[i + 1] && row[i] === row[i + 2]) {
        break;
      }
      i++;
      litLen++;
    }
    if (litLen > 0) {
      out.push((litLen - 1) & 0xff);
      for (let k = 0; k < litLen; k++) out.push(row[litStart + k]);
    }
  }
  return new Uint8Array(out);
}

function encodePlanarChannel(plane, w, h) {
  if (w <= 0 || h <= 0) {
    // Compression 0 (raw), 0 bytes of pixel data
    return new Uint8Array([0, 0]);
  }
  const encodedRows = new Array(h);
  let totalPayload = 0;
  let canRle = true;

  for (let y = 0; y < h; y++) {
    const row = plane.subarray(y * w, (y + 1) * w);
    const rle = encodePackBitsRow(row);
    if (rle.length > 0xffff) {
      canRle = false;
      break;
    }
    encodedRows[y] = rle;
    totalPayload += rle.length;
  }

  if (!canRle) {
    const raw = new Uint8Array(2 + plane.length);
    raw[0] = 0;
    raw[1] = 0;
    raw.set(plane, 2);
    return raw;
  }

  const out = new Uint8Array(2 + h * 2 + totalPayload);
  const dv = new DataView(out.buffer);
  dv.setUint16(0, 1, false); // PackBits RLE
  let off = 2;
  for (let y = 0; y < h; y++) {
    dv.setUint16(off, encodedRows[y].length, false);
    off += 2;
  }
  for (let y = 0; y < h; y++) {
    out.set(encodedRows[y], off);
    off += encodedRows[y].length;
  }
  return out;
}

class BinaryBuilder {
  constructor() {
    this.chunks = [];
    this.length = 0;
  }
  pushBytes(u8) {
    if (!u8 || u8.length === 0) return;
    this.chunks.push(u8);
    this.length += u8.length;
  }
  pushAscii(str) {
    const b = new Uint8Array(str.length);
    for (let i = 0; i < str.length; i++) b[i] = str.charCodeAt(i) & 0x7f;
    this.pushBytes(b);
  }
  pushU8(v) {
    this.pushBytes(new Uint8Array([v & 0xff]));
  }
  pushI16(v) {
    const b = new Uint8Array(2);
    new DataView(b.buffer).setInt16(0, v, false);
    this.pushBytes(b);
  }
  pushU16(v) {
    const b = new Uint8Array(2);
    new DataView(b.buffer).setUint16(0, v, false);
    this.pushBytes(b);
  }
  pushI32(v) {
    const b = new Uint8Array(4);
    new DataView(b.buffer).setInt32(0, v, false);
    this.pushBytes(b);
  }
  pushU32(v) {
    const b = new Uint8Array(4);
    new DataView(b.buffer).setUint32(0, v >>> 0, false);
    this.pushBytes(b);
  }
  padTo(align) {
    const rem = this.length % align;
    if (rem !== 0) {
      this.pushBytes(new Uint8Array(align - rem));
    }
  }
  toUint8Array() {
    const out = new Uint8Array(this.length);
    let off = 0;
    for (const c of this.chunks) {
      out.set(c, off);
      off += c.length;
    }
    return out;
  }
}

function buildLayerExtraData(name) {
  const safeName = String(name || 'layer');
  const b = new BinaryBuilder();

  // Layer mask data (length 0) & blending ranges (length 0)
  b.pushU32(0);
  b.pushU32(0);

  // Pascal string (ASCII, padded to a multiple of 4 bytes)
  const asciiChars = [];
  for (let i = 0; i < safeName.length && asciiChars.length < 255; i++) {
    const code = safeName.charCodeAt(i);
    asciiChars.push(code >= 0x20 && code <= 0x7e ? code : 0x5f);
  }
  b.pushU8(asciiChars.length);
  b.pushBytes(new Uint8Array(asciiChars));
  const pascalRem = (1 + asciiChars.length) % 4;
  if (pascalRem !== 0) b.pushBytes(new Uint8Array(4 - pascalRem));

  // Additional Layer Info: Unicode layer name ('luni', UTF-16BE + trailing NUL, 4-byte padded)
  const luni = new BinaryBuilder();
  luni.pushU32(safeName.length);
  for (let i = 0; i < safeName.length; i++) {
    luni.pushU16(safeName.charCodeAt(i));
  }
  luni.pushU16(0); // UTF-16 NUL terminator per Adobe Unicode string format
  luni.padTo(4);
  const luniBytes = luni.toUint8Array();

  b.pushAscii('8BIM');
  b.pushAscii('luni');
  b.pushU32(luniBytes.length);
  b.pushBytes(luniBytes);

  return b.toUint8Array();
}

/**
 * Compute tight alpha bounding box and extract cropped RGBA pixels for a PSD layer.
 *
 * @param {Uint8ClampedArray | Uint8Array} fullRgba
 * @param {number} width
 * @param {number} height
 */
export function cropLayerRgba(fullRgba, width, height) {
  let minX = width;
  let minY = height;
  let maxX = -1;
  let maxY = -1;

  for (let y = 0; y < height; y++) {
    const rowOff = y * width * 4;
    for (let x = 0; x < width; x++) {
      if (fullRgba[rowOff + x * 4 + 3] > 0) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }

  if (maxX < minX || maxY < minY) {
    return { top: 0, left: 0, bottom: 0, right: 0, rgba: new Uint8Array(0) };
  }

  const left = minX;
  const top = minY;
  const right = maxX + 1;
  const bottom = maxY + 1;
  const cw = right - left;
  const ch = bottom - top;
  const cropped = new Uint8Array(cw * ch * 4);

  for (let y = 0; y < ch; y++) {
    const srcStart = ((top + y) * width + left) * 4;
    cropped.set(fullRgba.subarray(srcStart, srcStart + cw * 4), y * cw * 4);
  }
  return { top, left, bottom, right, rgba: cropped };
}

/**
 * Encode an Adobe Photoshop `.psd` document (Version 1, 8-bit RGBA, PackBits RLE).
 *
 * @param {{
 *   width: number,
 *   height: number,
 *   layers: Array<{
 *     name: string,
 *     top: number,
 *     left: number,
 *     bottom: number,
 *     right: number,
 *     rgba: Uint8Array | Uint8ClampedArray,
 *     hidden?: boolean,
 *     clipping?: boolean,
 *     opacity?: number,
 *   }>,
 *   compositeRgba: Uint8Array | Uint8ClampedArray,
 * }} doc
 * @returns {Uint8Array}
 */
export function encodePsdDocument(doc) {
  const width = Math.max(1, Math.min(30000, Math.round(doc.width)));
  const height = Math.max(1, Math.min(30000, Math.round(doc.height)));
  const layers = Array.isArray(doc.layers) ? doc.layers : [];
  const compositeRgba = doc.compositeRgba;
  if (!compositeRgba || compositeRgba.length < width * height * 4) {
    throw new Error('encodePsdDocument requires compositeRgba of length width * height * 4');
  }

  const psd = new BinaryBuilder();

  // 1. File Header (26 bytes)
  psd.pushAscii('8BPS');
  psd.pushU16(1); // Version 1 (PSD)
  psd.pushBytes(new Uint8Array(6)); // Reserved
  psd.pushU16(4); // Channels: R, G, B, Alpha
  psd.pushU32(height);
  psd.pushU32(width);
  psd.pushU16(8); // 8 bits per channel
  psd.pushU16(3); // Color mode: RGB

  // 2. Color Mode Data (empty for RGB)
  psd.pushU32(0);

  // 3. Image Resources (72 DPI ResolutionInfo ID 1005 + sRGB ICC Profile ID 1039)
  const resBlock = new BinaryBuilder();
  resBlock.pushAscii('8BIM');
  resBlock.pushU16(1005); // ResolutionInfo
  resBlock.pushU16(0); // Empty Pascal name (2-byte aligned)
  resBlock.pushU32(16); // Data length
  resBlock.pushU32(72 << 16); // hRes 72.0 fixed-point
  resBlock.pushU16(1); // hResUnit = pixels/inch
  resBlock.pushU16(2); // widthUnit = cm
  resBlock.pushU32(72 << 16); // vRes 72.0 fixed-point
  resBlock.pushU16(1); // vResUnit = pixels/inch
  resBlock.pushU16(2); // heightUnit = cm

  const iccBytes = decodeDataUrlBytes(`data:application/octet-stream;base64,${SRGB_ICC_PROFILE_B64}`);
  if (iccBytes.length > 0) {
    resBlock.pushAscii('8BIM');
    resBlock.pushU16(1039); // ICC Profile (sRGB)
    resBlock.pushU16(0); // Empty Pascal name (2-byte aligned)
    resBlock.pushU32(iccBytes.length);
    resBlock.pushBytes(iccBytes);
    resBlock.padTo(2);
  }
  const resBytes = resBlock.toUint8Array();
  psd.pushU32(resBytes.length);
  psd.pushBytes(resBytes);

  // 4. Layer and Mask Information
  const layerInfo = new BinaryBuilder();
  // Negative layer count indicates the 4th channel in composite is transparency
  layerInfo.pushI16(layers.length > 0 ? -layers.length : 0);

  const encodedChannelStreams = [];
  const channelOrder = [-1, 0, 1, 2]; // Alpha, R, G, B
  const rgbaOffsets = [3, 0, 1, 2];

  for (const layer of layers) {
    const top = Math.round(layer.top || 0);
    const left = Math.round(layer.left || 0);
    const bottom = Math.round(layer.bottom || 0);
    const right = Math.round(layer.right || 0);
    const lw = Math.max(0, right - left);
    const lh = Math.max(0, bottom - top);
    const nPx = lw * lh;
    const rgba = layer.rgba || new Uint8Array(0);

    const layerStreams = [];
    for (let c = 0; c < 4; c++) {
      const plane = new Uint8Array(nPx);
      const srcOff = rgbaOffsets[c];
      for (let p = 0; p < nPx; p++) {
        plane[p] = rgba[p * 4 + srcOff];
      }
      layerStreams.push(encodePlanarChannel(plane, lw, lh));
    }
    encodedChannelStreams.push(layerStreams);

    // Layer Record
    layerInfo.pushI32(top);
    layerInfo.pushI32(left);
    layerInfo.pushI32(bottom);
    layerInfo.pushI32(right);
    layerInfo.pushU16(4); // 4 channels
    for (let c = 0; c < 4; c++) {
      layerInfo.pushI16(channelOrder[c]);
      layerInfo.pushU32(layerStreams[c].length);
    }
    layerInfo.pushAscii('8BIM');
    layerInfo.pushAscii('norm');
    const opacity = layer.opacity == null ? 255 : Math.max(0, Math.min(255, Math.round(layer.opacity)));
    layerInfo.pushU8(opacity);
    layerInfo.pushU8(layer.clipping ? 1 : 0);
    layerInfo.pushU8(layer.hidden ? 0x02 : 0x00);
    layerInfo.pushU8(0); // filler

    const extra = buildLayerExtraData(layer.name);
    layerInfo.pushU32(extra.length);
    layerInfo.pushBytes(extra);
  }

  for (const layerStreams of encodedChannelStreams) {
    for (let c = 0; c < 4; c++) {
      layerInfo.pushBytes(layerStreams[c]);
    }
  }
  layerInfo.padTo(2);
  const layerInfoBytes = layerInfo.toUint8Array();

  const layerAndMask = new BinaryBuilder();
  layerAndMask.pushU32(layerInfoBytes.length);
  layerAndMask.pushBytes(layerInfoBytes);
  layerAndMask.pushU32(0); // Global layer mask info length = 0
  const layerAndMaskBytes = layerAndMask.toUint8Array();

  psd.pushU32(layerAndMaskBytes.length);
  psd.pushBytes(layerAndMaskBytes);

  // 5. Merged Composite Image Data (planar R, G, B, A with PackBits RLE)
  const totalPx = width * height;
  const compPlanes = [
    new Uint8Array(totalPx),
    new Uint8Array(totalPx),
    new Uint8Array(totalPx),
    new Uint8Array(totalPx),
  ];
  for (let p = 0; p < totalPx; p++) {
    const a = compositeRgba[p * 4 + 3];
    if (a === 0) {
      compPlanes[0][p] = 255;
      compPlanes[1][p] = 255;
      compPlanes[2][p] = 255;
      compPlanes[3][p] = 0;
    } else if (a === 255) {
      compPlanes[0][p] = compositeRgba[p * 4];
      compPlanes[1][p] = compositeRgba[p * 4 + 1];
      compPlanes[2][p] = compositeRgba[p * 4 + 2];
      compPlanes[3][p] = 255;
    } else {
      // Composite straight RGB over white matte per Adobe PSD transparency composite convention
      const invA = 255 - a;
      compPlanes[0][p] = Math.round((compositeRgba[p * 4] * a + 255 * invA) / 255);
      compPlanes[1][p] = Math.round((compositeRgba[p * 4 + 1] * a + 255 * invA) / 255);
      compPlanes[2][p] = Math.round((compositeRgba[p * 4 + 2] * a + 255 * invA) / 255);
      compPlanes[3][p] = a;
    }
  }

  const allRleRows = [];
  let canCompRle = true;
  for (let c = 0; c < 4 && canCompRle; c++) {
    for (let y = 0; y < height; y++) {
      const rle = encodePackBitsRow(compPlanes[c].subarray(y * width, (y + 1) * width));
      if (rle.length > 0xffff) {
        canCompRle = false;
        break;
      }
      allRleRows.push(rle);
    }
  }

  if (canCompRle) {
    psd.pushU16(1); // PackBits RLE
    for (let i = 0; i < allRleRows.length; i++) {
      psd.pushU16(allRleRows[i].length);
    }
    for (let i = 0; i < allRleRows.length; i++) {
      psd.pushBytes(allRleRows[i]);
    }
  } else {
    psd.pushU16(0); // Raw fallback
    for (let c = 0; c < 4; c++) psd.pushBytes(compPlanes[c]);
  }

  return psd.toUint8Array();
}

/* =========================================================================
 * 3. Browser Rasterization & Download Helpers
 * ========================================================================= */

function rasterizeSvgMarkupToCanvas(svgBodyMarkup, sharedDefsMarkup, width, height, clipBy) {
  const clipAttr = clipBy ? ` clip-path="url(#${clipBy})"` : '';
  const defsPart = sharedDefsMarkup ? `<defs>${sharedDefsMarkup}</defs>` : '';
  const fullSvg =
    `<svg xmlns="${EXP_SVG_NS}" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">` +
    defsPart +
    `<g${clipAttr}>${svgBodyMarkup || ''}</g></svg>`;
  const b64 = bytesToBase64(utf8Bytes(fullSvg));
  const dataUri = 'data:' + 'image/svg+xml;base64,' + b64;

  return new Promise((resolve, reject) => {
    const img = new Image();
    img.decoding = 'async';
    img.onload = () => {
      try {
        const c = document.createElement('canvas');
        c.width = width;
        c.height = height;
        const ctx = c.getContext('2d', { willReadFrequently: true });
        if (!ctx) throw new Error('Failed to allocate 2D canvas context for SVG rasterization');
        ctx.clearRect(0, 0, width, height);
        ctx.drawImage(img, 0, 0, width, height);
        resolve(c);
      } catch (err) {
        reject(err);
      }
    };
    img.onerror = () => reject(new Error('Failed to rasterize SVG layer for PSD export'));
    img.src = dataUri;
  });
}

export function serializeChildNodesXml(parentEl) {
  if (!parentEl || typeof XMLSerializer === 'undefined') return '';
  const ser = new XMLSerializer();
  const out = [];
  for (const child of Array.from(parentEl.childNodes)) {
    if (child.nodeType === 1) out.push(ser.serializeToString(child));
  }
  return out.join('');
}

/**
 * Within any maximal contiguous run of parts that all carry a `clipBy` (typically
 * `sclera_R`, `sclera_L`, `iris_R`, `iris_L`, `highlight_R`, `highlight_L`),
 * stably cluster parts by `clipBy` so each eye's iris/highlight sit directly above
 * their own `sclera_*` base layer for Photoshop / Live2D Cubism clipping masks.
 */
function orderPartsForPsd(sortedParts) {
  const out = [];
  let i = 0;
  while (i < sortedParts.length) {
    if (!sortedParts[i]?.clipBy) {
      out.push(sortedParts[i]);
      i++;
      continue;
    }
    const start = i;
    while (i < sortedParts.length && sortedParts[i]?.clipBy) i++;
    const run = sortedParts.slice(start, i);
    const groups = new Map();
    for (const p of run) {
      const key = String(p.clipBy);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(p);
    }
    for (const bucket of groups.values()) {
      for (const p of bucket) out.push(p);
    }
  }
  return out;
}

/**
 * Determine for each part whether it can use a Photoshop clipping mask onto a
 * `sclera_*` base layer directly below it, preserving full unclipped iris/highlight
 * pixels for Live2D Cubism Editor while keeping Photoshop visual appearance exact.
 */
function computePsdClippingPlan(psdOrderedParts) {
  const plan = new Map();
  let activeClipBaseId = null;

  for (const part of psdOrderedParts) {
    const id = String(part?.id || '');
    const clipBy = part?.clipBy || null;
    if (clipBy && /^sclera_/i.test(id)) {
      activeClipBaseId = clipBy;
      plan.set(id, { usePsdClippingMask: false, applySvgClip: true });
    } else if (clipBy && activeClipBaseId === clipBy && /^(?:iris_|highlight_)/i.test(id)) {
      plan.set(id, { usePsdClippingMask: true, applySvgClip: false });
    } else {
      activeClipBaseId = null;
      plan.set(id, { usePsdClippingMask: false, applySvgClip: Boolean(clipBy) });
    }
  }
  return plan;
}

function stripMatchingClipPathAttr(markup, clipBy) {
  if (!markup || !clipBy) return markup || '';
  const escaped = String(clipBy).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const re = new RegExp(`\\sclip-path=(["'])url\\(\\s*['"]?#${escaped}['"]?\\s*\\)\\1`, 'gi');
  return markup.replace(re, '');
}

/**
 * Export the current character (all PNG + SVG layers in pristine neutral open rest pose)
 * as an Adobe Photoshop `.psd` `Uint8Array` directly in the browser.
 *
 * @param {{
 *   width: number,
 *   height: number,
 *   sortedParts: Array<object>,
 *   partById: Map<string, object>,
 *   restDefsXml: string,
 *   restSvgInnerById: Map<string, string>,
 *   mouthOpenId: string,
 * }} ctxInfo
 * @returns {Promise<Uint8Array>}
 */
export async function exportLive2DPsdBytes(ctxInfo) {
  const { width, height, sortedParts, partById, restDefsXml, restSvgInnerById, mouthOpenId } = ctxInfo;
  const psdOrderedParts = orderPartsForPsd(sortedParts);
  const clipPlan = computePsdClippingPlan(psdOrderedParts);

  const scratch = document.createElement('canvas');
  scratch.width = width;
  scratch.height = height;
  const sCtx = scratch.getContext('2d', { willReadFrequently: true });

  const compCanvas = document.createElement('canvas');
  compCanvas.width = width;
  compCanvas.height = height;
  const compCtx = compCanvas.getContext('2d', { willReadFrequently: true });
  compCtx.clearRect(0, 0, width, height);

  const psdLayers = [];

  for (const part of psdOrderedParts) {
    const entry = partById.get(part.id);
    if (!entry) continue;
    const hidden = part.id === mouthOpenId;
    const cPlan = clipPlan.get(part.id) || { usePsdClippingMask: false, applySvgClip: Boolean(part.clipBy) };

    if (entry.kind === 'png') {
      sCtx.clearRect(0, 0, width, height);
      if (entry.image) {
        sCtx.drawImage(entry.image, 0, 0, width, height);
        if (!hidden) compCtx.drawImage(entry.image, 0, 0, width, height);
      }
      const fullRgba = sCtx.getImageData(0, 0, width, height).data;
      const cropped = cropLayerRgba(fullRgba, width, height);
      psdLayers.push({
        name: part.id,
        ...cropped,
        hidden,
        clipping: false,
      });
    } else {
      const rawInnerXml = restSvgInnerById?.get(part.id) ?? '';
      const layerInnerXml = cPlan.usePsdClippingMask
        ? stripMatchingClipPathAttr(rawInnerXml, part.clipBy)
        : rawInnerXml;

      // Layer bitmap (unclipped for iris/highlight when clipped onto sclera in PSD)
      const layerCanvas = await rasterizeSvgMarkupToCanvas(
        layerInnerXml,
        restDefsXml || '',
        width,
        height,
        cPlan.applySvgClip ? part.clipBy : null
      );
      const layerCtx = layerCanvas.getContext('2d', { willReadFrequently: true });
      const fullRgba = layerCtx.getImageData(0, 0, width, height).data;
      const cropped = cropLayerRgba(fullRgba, width, height);
      psdLayers.push({
        name: part.id,
        ...cropped,
        hidden,
        clipping: cPlan.usePsdClippingMask,
      });

      if (!hidden) {
        if (cPlan.usePsdClippingMask && part.clipBy) {
          const clippedComp = await rasterizeSvgMarkupToCanvas(
            rawInnerXml,
            restDefsXml || '',
            width,
            height,
            part.clipBy
          );
          compCtx.drawImage(clippedComp, 0, 0, width, height);
          clippedComp.width = 0;
          clippedComp.height = 0;
        } else {
          compCtx.drawImage(layerCanvas, 0, 0, width, height);
        }
      }
      layerCanvas.width = 0;
      layerCanvas.height = 0;
    }
  }

  const compositeRgba = compCtx.getImageData(0, 0, width, height).data;
  scratch.width = 0;
  scratch.height = 0;
  compCanvas.width = 0;
  compCanvas.height = 0;
  return encodePsdDocument({
    width,
    height,
    layers: psdLayers,
    compositeRgba,
  });
}

export function triggerBinaryDownload(bytes, filename, mimeType) {
  const blob = new Blob([bytes], { type: mimeType || 'application/octet-stream' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.style.display = 'none';
  document.body.appendChild(a);
  a.click();
  setTimeout(() => {
    if (a.parentNode) a.parentNode.removeChild(a);
    URL.revokeObjectURL(url);
  }, 1500);
}
