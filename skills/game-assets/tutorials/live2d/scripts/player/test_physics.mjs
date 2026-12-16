import test from 'node:test';
import assert from 'node:assert/strict';

import { MATERIAL_ORDER, MATERIAL_PRESETS, resolveChainMaterial } from './materials.js';
import { PhysicsWorld, sampleWind } from './physics.js';
import { computeAlphaBbox, buildLayerMesh, deformMeshVertices } from './mesh.js';
import { compilePathMorph, morphSvgPath } from './player.js';
import {
  buildLive2DBundleZip,
  buildZipArchive,
  computeCrc32,
  cropLayerRgba,
  decodeDataUrlBytes,
  encodePackBitsRow,
  encodePsdDocument,
  sanitizeSlug,
} from './exporters.js';

function makeHangingPoints(x, y0, nSeg = 4, segLen = 45) {
  const pts = [];
  for (let i = 0; i <= nSeg; i++) {
    pts.push([x, y0 + i * segLen]);
  }
  return pts;
}

function stepFrames(world, frames, windState, startTime = 0, groupMatrices = {}) {
  const dt = 1.0 / 60.0;
  let t = startTime;
  for (let f = 1; f <= frames; f++) {
    t = startTime + f * dt;
    world.step(dt, t, groupMatrices, windState);
  }
  return t;
}

test('Test 1: Mass vs Wind Separation under steady 140 px/s breeze', () => {
  const materials = ['metal_chain', 'heavy_tassel', 'cape', 'long_hair', 'soft_cloth', 'silk_ribbon', 'feather', 'antenna'];
  const chains = materials.map((mat, idx) => ({
    id: `c_${mat}`,
    partId: `p_${mat}`,
    material: mat,
    pinRoot: true,
    points: makeHangingPoints(100 + idx * 100, 120, 4, 45),
    radius: 36,
  }));

  const world = new PhysicsWorld(chains);
  const breeze = {
    ambient: { enabled: true, speed: 140, angleDeg: 0, gustAmp: 0, gustFreqHz: 0 },
  };
  stepFrames(world, 180, breeze);

  const metrics = new Map(world.getMetrics().map((m) => [m.material, m]));
  const summary = materials.map((k) => `${k}=${metrics.get(k).meanAngleDeg.toFixed(2)}deg`).join(', ');
  console.log('[Test 1 Breeze 140 px/s]', summary);

  const metal = metrics.get('metal_chain').meanAngleDeg;
  const tassel = metrics.get('heavy_tassel').meanAngleDeg;
  const hair = metrics.get('long_hair').meanAngleDeg;
  const silk = metrics.get('silk_ribbon').meanAngleDeg;
  const feather = metrics.get('feather').meanAngleDeg;

  assert.ok(metal < 5.0, `metal_chain should barely move in 140 px/s breeze, got ${metal.toFixed(2)} deg`);
  assert.ok(metal < tassel, `expected metal_chain (${metal}) < heavy_tassel (${tassel})`);
  assert.ok(tassel < hair, `expected heavy_tassel (${tassel}) < long_hair (${hair})`);
  assert.ok(hair < silk, `expected long_hair (${hair}) < silk_ribbon (${silk})`);
  assert.ok(metal < feather, `expected metal_chain (${metal}) < feather (${feather})`);
  assert.ok(silk >= metal * 4.0, `expected silk_ribbon (${silk}) >= 4x metal_chain (${metal})`);
  assert.ok(feather >= metal * 4.0, `expected feather (${feather}) >= 4x metal_chain (${metal})`);

  // Also verify calibrated physical regimes
  assert.ok(hair >= 8.0 && hair <= 22.0, `long_hair expected ~8..22 deg at breeze, got ${hair.toFixed(2)}`);
  assert.ok(silk >= 25.0 && silk <= 58.0, `silk_ribbon expected ~25..58 deg at breeze, got ${silk.toFixed(2)}`);
  assert.ok(feather >= 30.0 && feather <= 68.0, `feather expected ~30..68 deg at breeze, got ${feather.toFixed(2)}`);
});

test('Test 2: Hairdryer Heavy Blast moves metal_chain then settles back smoothly', () => {
  const chains = [
    {
      id: 'gold_chain',
      partId: 'gold_chain',
      material: 'metal_chain',
      pinRoot: true,
      points: makeHangingPoints(260, 140, 4, 45),
      radius: 28,
    },
    {
      id: 'hair_cmp',
      partId: 'hair_cmp',
      material: 'long_hair',
      pinRoot: true,
      points: makeHangingPoints(260, 140, 4, 45),
      radius: 36,
    },
    {
      id: 'silk_cmp',
      partId: 'silk_cmp',
      material: 'silk_ribbon',
      pinRoot: true,
      points: makeHangingPoints(260, 140, 4, 45),
      radius: 36,
    },
  ];

  const world = new PhysicsWorld(chains);
  const blast = {
    ambient: { enabled: false, speed: 0 },
    hairdryer: {
      enabled: true,
      x: 160,
      y: 230,
      angleDeg: 0,
      speed: 850,
      coneHalfAngleDeg: 28,
      range: 520,
      nozzleRadius: 42,
      turbulence: 0.08,
    },
  };

  let t = stepFrames(world, 150, blast, 0);
  const during = new Map(world.getMetrics().map((m) => [m.id, m]));
  const metalBlast = during.get('gold_chain').meanAngleDeg;
  const hairBlast = during.get('hair_cmp').meanAngleDeg;
  const silkBlast = during.get('silk_cmp').meanAngleDeg;
  console.log(
    `[Test 2 Blast 850 px/s] metal_chain=${metalBlast.toFixed(2)}deg, long_hair=${hairBlast.toFixed(2)}deg, silk_ribbon=${silkBlast.toFixed(2)}deg`
  );

  assert.ok(metalBlast > 12.0, `metal_chain should swing visibly under 850 px/s hairdryer, got ${metalBlast.toFixed(2)} deg`);
  assert.ok(hairBlast >= 38.0 && hairBlast <= 68.0, `long_hair expected ~38..68 deg under blast, got ${hairBlast.toFixed(2)} deg`);
  assert.ok(silkBlast >= 58.0 && silkBlast <= 84.0, `silk_ribbon expected ~58..84 deg under blast, got ${silkBlast.toFixed(2)} deg`);

  // Turn hairdryer OFF and let heavy pendulum swing back toward vertical
  const calm = { ambient: { enabled: false, speed: 0 }, hairdryer: { enabled: false, power: 0 } };
  stepFrames(world, 240, calm, t);
  const settled = new Map(world.getMetrics().map((m) => [m.id, m]));
  const metalSettled = settled.get('gold_chain').meanAngleDeg;
  console.log(`[Test 2 Settled after 240f OFF] metal_chain=${metalSettled.toFixed(2)}deg`);

  assert.ok(metalSettled < 5.0, `metal_chain should settle back < 5 deg after 240 frames OFF, got ${metalSettled.toFixed(2)} deg`);
});

test('Test 3: Extreme Wind Stability & Inextensibility across all 8 presets at 1800 px/s', () => {
  assert.equal(MATERIAL_ORDER.length, 8);
  const chains = MATERIAL_ORDER.map((mat, idx) => ({
    id: `ext_${mat}`,
    partId: `p_${mat}`,
    material: mat,
    pinRoot: true,
    points: makeHangingPoints(120 + idx * 80, 100, 5, 42),
    radius: 35,
  }));

  const world = new PhysicsWorld(chains);
  const gale = {
    ambient: { enabled: true, speed: 1800, angleDeg: -10, gustAmp: 0.4, gustFreqHz: 0.9 },
  };
  stepFrames(world, 300, gale);

  const metrics = world.getMetrics();
  for (const m of metrics) {
    assert.equal(m.finite, true, `${m.id} became non-finite under 1800 px/s wind`);
    assert.ok(m.rootDriftPx < 1e-6, `${m.id} root drifted ${m.rootDriftPx} px`);
    assert.ok(
      m.maxSegmentErrorRatio < 0.02,
      `${m.id} segment stretch error ${m.maxSegmentErrorRatio} exceeded 2%`
    );
  }
  console.log(
    '[Test 3 Extreme 1800 px/s] maxSegErr=' +
      Math.max(...metrics.map((m) => m.maxSegmentErrorRatio)).toExponential(2) +
      ', maxRootDrift=' +
      Math.max(...metrics.map((m) => m.rootDriftPx)).toExponential(2)
  );
});

test('Test 4: Hairdryer Spatial Locality (near chain strongly affected, far chain unaffected)', () => {
  const chains = [
    {
      id: 'near_hair',
      partId: 'hair_L',
      material: 'long_hair',
      pinRoot: true,
      points: makeHangingPoints(200, 180, 4, 42),
      radius: 36,
    },
    {
      id: 'far_hair',
      partId: 'hair_R',
      material: 'long_hair',
      pinRoot: true,
      points: makeHangingPoints(700, 180, 4, 42),
      radius: 36,
    },
  ];

  const world = new PhysicsWorld(chains);
  const windState = {
    ambient: { enabled: false, speed: 0 },
    hairdryer: {
      enabled: true,
      x: 80,
      y: 260,
      angleDeg: 0,
      power: 0.85,
      maxSpeed: 880,
      coneHalfAngleDeg: 22,
      range: 320,
    },
  };

  // Sanity-check raw wind field locality
  const wNear = sampleWind(200, 260, 0.5, windState);
  const wFar = sampleWind(700, 260, 0.5, windState);
  assert.ok(wNear.x > 300, `expected strong jet at (200,260), got ${wNear.x}`);
  assert.equal(Math.hypot(wFar.x, wFar.y), 0, 'expected zero jet wind outside range at x=700');

  stepFrames(world, 120, windState);
  const byId = new Map(world.getMetrics().map((m) => [m.id, m]));
  const nearDisp = byId.get('near_hair').tipDispPx;
  const farDisp = byId.get('far_hair').tipDispPx;
  console.log(`[Test 4 Locality] nearTipDisp=${nearDisp.toFixed(2)}px, farTipDisp=${farDisp.toFixed(2)}px`);

  assert.ok(nearDisp > 25, `near chain tipDispPx should exceed 25px, got ${nearDisp.toFixed(2)}`);
  assert.ok(
    farDisp < nearDisp * 0.15,
    `far chain tipDispPx (${farDisp.toFixed(2)}) should be < 15% of near (${nearDisp.toFixed(2)})`
  );
});

test('Test 5: Multi-Chain Sheet Skinning & Lateral Weft Coupling prevent crossing and anchor root', () => {
  const capeChains = [
    {
      id: 'cape_L',
      partId: 'cape',
      material: 'cape',
      sheetGroup: 'cape',
      pinRoot: true,
      points: makeHangingPoints(220, 200, 4, 60),
      radius: 52,
    },
    {
      id: 'cape_C',
      partId: 'cape',
      material: 'cape',
      sheetGroup: 'cape',
      pinRoot: true,
      points: makeHangingPoints(320, 200, 4, 60),
      radius: 52,
    },
    {
      id: 'cape_R',
      partId: 'cape',
      material: 'cape',
      sheetGroup: 'cape',
      pinRoot: true,
      points: makeHangingPoints(420, 200, 4, 60),
      radius: 52,
    },
  ];

  const bbox = { x: 180, y: 185, w: 280, h: 270 };
  const mesh = buildLayerMesh(bbox, 640, 640, capeChains, {
    cols: 12,
    rows: 10,
    blendMode: 'sheet',
  });

  // 1) Find a mid-height vertex in the gap between cape_L (x=220) and cape_C (x=320) -> around (270, 330)
  let gapVert = -1;
  let bestGapDist = Infinity;
  let rootVert = -1;
  let bestRootDist = Infinity;
  for (let v = 0; v < mesh.vertexCount; v++) {
    const dg = Math.hypot(mesh.restX[v] - 270, mesh.restY[v] - 330);
    if (dg < bestGapDist) {
      bestGapDist = dg;
      gapVert = v;
    }
    const dr = Math.hypot(mesh.restX[v] - 320, mesh.restY[v] - 190);
    if (dr < bestRootDist) {
      bestRootDist = dr;
      rootVert = v;
    }
  }

  assert.ok(gapVert >= 0 && rootVert >= 0);
  const wL = mesh.vertexChainWeights[gapVert * 3 + 0];
  const wC = mesh.vertexChainWeights[gapVert * 3 + 1];
  console.log(
    `[Test 5 Sheet Weights] gapVert(${mesh.restX[gapVert].toFixed(0)},${mesh.restY[gapVert].toFixed(0)}): wL=${wL.toFixed(3)}, wC=${wC.toFixed(3)}; rootRigidW=${mesh.vertexRigidWeight[rootVert].toFixed(3)}`
  );
  assert.ok(wL > 0.15 && wC > 0.15, `expected smooth cross-chain blend in gap, got wL=${wL}, wC=${wC}`);
  assert.ok(
    mesh.vertexRigidWeight[rootVert] > 0.95,
    `expected root-edge vertex anchored rigidly, got rigidW=${mesh.vertexRigidWeight[rootVert]}`
  );

  // 2) Verify exact rest-pose identity of deformMeshVertices
  const world = new PhysicsWorld(capeChains);
  const restXY = deformMeshVertices(mesh, world.chainById);
  let maxRestErr = 0;
  for (let v = 0; v < mesh.vertexCount; v++) {
    const err = Math.hypot(restXY[v * 2] - mesh.restX[v], restXY[v * 2 + 1] - mesh.restY[v]);
    if (err > maxRestErr) maxRestErr = err;
  }
  assert.ok(maxRestErr < 1e-4, `rest-pose LBS error should be ~0, got ${maxRestErr}`);

  // 3) Simulate strong uneven hairdryer pushing cape_L toward cape_C -> lateral order must never cross!
  const sideBlast = {
    ambient: { enabled: true, speed: 220, angleDeg: 5, gustAmp: 0.5, gustFreqHz: 0.7 },
    hairdryer: {
      enabled: true,
      x: 110,
      y: 340,
      angleDeg: 0,
      power: 0.95,
      maxSpeed: 880,
      coneHalfAngleDeg: 18,
      range: 260,
    },
  };
  for (let f = 0; f < 180; f++) {
    world.step(1 / 60, f / 60, {}, sideBlast);
    const chL = world.chainById.get('cape_L');
    const chC = world.chainById.get('cape_C');
    const chR = world.chainById.get('cape_R');
    for (let i = 1; i <= 4; i++) {
      assert.ok(
        chL.posX[i] < chC.posX[i] && chC.posX[i] < chR.posX[i],
        `lateral cape chains crossed at frame ${f} node ${i}: L=${chL.posX[i].toFixed(1)}, C=${chC.posX[i].toFixed(1)}, R=${chR.posX[i].toFixed(1)}`
      );
    }
  }

  // Root-edge vertex stays strictly pinned during wind deformation
  const liveXY = deformMeshVertices(mesh, world.chainById);
  const rootMove = Math.hypot(liveXY[rootVert * 2] - mesh.restX[rootVert], liveXY[rootVert * 2 + 1] - mesh.restY[rootVert]);
  assert.ok(rootMove < 0.05, `root-edge vertex should remain anchored, moved ${rootMove.toFixed(4)} px`);

  // Verify computeAlphaBbox helper
  const rgba = new Uint8ClampedArray(20 * 20 * 4);
  rgba[(5 * 20 + 7) * 4 + 3] = 255;
  rgba[(12 * 20 + 14) * 4 + 3] = 200;
  const ab = computeAlphaBbox(rgba, 20, 20, 8);
  assert.deepEqual(ab, { x: 7, y: 5, w: 8, h: 8, empty: false });
  assert.equal(resolveChainMaterial('unknown_preset').id, MATERIAL_PRESETS.long_hair.id);
});

test('Test 6: SVG Path Morphing & Parent Group Sway Root Pinning', () => {
  const openP = 'M 374 250 Q 398 226 422 250 Q 398 274 374 250 Z';
  const closedP = 'M 374 256 Q 398 256 422 256 Q 398 256 374 256 Z';
  const compiled = compilePathMorph(openP, closedP);
  assert.equal(compiled.fallback, false);
  assert.equal(morphSvgPath(compiled, null, 0), openP);
  assert.equal(morphSvgPath(compiled, null, 1), closedP);
  assert.equal(morphSvgPath(compiled, null, 0.5), 'M 374 253 Q 398 241 422 253 Q 398 265 374 253 Z');

  // Compact negative-sign separator regression: M10-5L20-6Z -> M10 5L20 6Z must not merge tokens into M100L200Z
  assert.equal(morphSvgPath('M10-5L20-6Z', 'M10 5L20 6Z', 0.5), 'M10 0L20 0Z');
  assert.equal(morphSvgPath('M10-5L20-6Z', 'M10 5L20 6Z', 0.25), 'M10-2.5L20-3Z');

  // Thin 1-pixel vertical strand inside a large cell must NOT be dropped when a separate patch also exists
  const thinW = 200;
  const thinH = 200;
  const thinRgba = new Uint8ClampedArray(thinW * thinH * 4);
  // Separate opaque patch on left
  for (let y = 20; y <= 60; y++) {
    for (let x = 20; x <= 60; x++) {
      thinRgba[(y * thinW + x) * 4 + 3] = 255;
    }
  }
  // 1px-wide vertical hair strand on an odd x coordinate (x=151) on the right
  for (let y = 120; y <= 180; y++) {
    thinRgba[(y * thinW + 151) * 4 + 3] = 255;
  }
  const thinBbox = computeAlphaBbox(thinRgba, thinW, thinH, 8);
  const thinMesh = buildLayerMesh(thinBbox, thinW, thinH, [], {
    cols: 8,
    rows: 8,
    alphaData: thinRgba,
    alphaWidth: thinW,
    alphaHeight: thinH,
  });
  let coversStrand = false;
  for (let t = 0; t < thinMesh.indices.length; t += 3) {
    const i0 = thinMesh.indices[t];
    const i1 = thinMesh.indices[t + 1];
    const i2 = thinMesh.indices[t + 2];
    const minX = Math.min(thinMesh.restX[i0], thinMesh.restX[i1], thinMesh.restX[i2]);
    const maxX = Math.max(thinMesh.restX[i0], thinMesh.restX[i1], thinMesh.restX[i2]);
    const minY = Math.min(thinMesh.restY[i0], thinMesh.restY[i1], thinMesh.restY[i2]);
    const maxY = Math.max(thinMesh.restY[i0], thinMesh.restY[i1], thinMesh.restY[i2]);
    if (minX <= 151 && maxX >= 151 && minY <= 150 && maxY >= 150) {
      coversStrand = true;
      break;
    }
  }
  assert.equal(coversStrand, true, '1px vertical strand at odd x=151 must remain covered by mesh');

  // Verify parent group rotation pins root strictly and induces inertial lag on distal nodes
  const world = new PhysicsWorld([
    {
      id: 'bangs',
      partId: 'bangs',
      group: 'head',
      material: 'long_hair',
      pinRoot: true,
      points: makeHangingPoints(448, 180, 4, 40),
    },
  ]);

  const dt = 1 / 60;
  let lastMat = { a: 1, b: 0, c: 0, d: 1, tx: 0, ty: 0 };
  for (let f = 1; f <= 45; f++) {
    const t = f * dt;
    const rad = ((8 * Math.sin(t * 4)) * Math.PI) / 180;
    const px = 448;
    const py = 460;
    const c = Math.cos(rad);
    const s = Math.sin(rad);
    lastMat = {
      a: c,
      b: -s,
      c: s,
      d: c,
      tx: px - (c * px - s * py),
      ty: py - (s * px + c * py),
    };
    world.step(dt, t, { head: lastMat }, { ambient: { enabled: false, speed: 0 } });
  }
  const m = world.getMetrics({ head: lastMat })[0];
  assert.equal(m.finite, true);
  assert.ok(m.rootDriftPx < 1e-6, `root drifted under head sway: ${m.rootDriftPx}`);
  assert.ok(m.maxSegmentErrorRatio < 0.01, `segment stretch under head sway: ${m.maxSegmentErrorRatio}`);
  assert.ok(m.tipDispPx > 1.0, `expected inertial lag tip displacement under head sway, got ${m.tipDispPx}`);
});

function decodePackBitsRow(rle, expectedLen) {
  const out = [];
  let i = 0;
  while (i < rle.length) {
    const n = rle[i] > 127 ? rle[i] - 256 : rle[i];
    i++;
    if (n >= 0) {
      const count = n + 1;
      for (let k = 0; k < count; k++) out.push(rle[i++]);
    } else if (n !== -128) {
      const count = 1 - n;
      const val = rle[i++];
      for (let k = 0; k < count; k++) out.push(val);
    }
  }
  assert.equal(out.length, expectedLen);
  return new Uint8Array(out);
}

test('Test 7: Offline PSD & ZIP Exporters (PackBits RLE, Layer Bounds, CRC-32, Bundle)', () => {
  // 1) PackBits round-trip on mixed runs + literals + long runs (> 128)
  const sampleRow = new Uint8Array(300);
  sampleRow.fill(42, 0, 150);
  for (let i = 150; i < 210; i++) sampleRow[i] = (i * 17) & 0xff;
  sampleRow.fill(255, 210, 299);
  sampleRow[299] = 7;
  const rle = encodePackBitsRow(sampleRow);
  const decoded = decodePackBitsRow(rle, sampleRow.length);
  assert.deepEqual(decoded, sampleRow);

  // 2) PSD binary structure with tight bbox + hidden + clipping flags
  const W = 16;
  const H = 12;
  const fullLayer = new Uint8Array(W * H * 4);
  for (let y = 3; y < 8; y++) {
    for (let x = 4; x < 10; x++) {
      const p = (y * W + x) * 4;
      fullLayer[p] = 200;
      fullLayer[p + 1] = 80;
      fullLayer[p + 2] = 40;
      fullLayer[p + 3] = x === 4 ? 128 : 255;
    }
  }
  const cropped = cropLayerRgba(fullLayer, W, H);
  assert.equal(cropped.top, 3);
  assert.equal(cropped.left, 4);
  assert.equal(cropped.bottom, 8);
  assert.equal(cropped.right, 10);

  const psd = encodePsdDocument({
    width: W,
    height: H,
    layers: [
      { name: 'sclera_R', ...cropped, hidden: false, clipping: false },
      { name: 'iris_R', ...cropped, hidden: false, clipping: true },
      { name: 'mouth_open', top: 0, left: 0, bottom: 0, right: 0, rgba: new Uint8Array(0), hidden: true },
    ],
    compositeRgba: fullLayer,
  });
  const dv = new DataView(psd.buffer, psd.byteOffset, psd.byteLength);
  assert.equal(String.fromCharCode(psd[0], psd[1], psd[2], psd[3]), '8BPS');
  assert.equal(dv.getUint16(4, false), 1);
  assert.equal(dv.getUint16(12, false), 4);
  assert.equal(dv.getUint32(14, false), H);
  assert.equal(dv.getUint32(18, false), W);
  assert.equal(dv.getUint16(22, false), 8);
  assert.equal(dv.getUint16(24, false), 3);

  // Verify Image Resources include both 1005 (ResolutionInfo) and 1039 (sRGB ICC Profile)
  const cmLen = dv.getUint32(26, false);
  const irStart = 30 + cmLen;
  const irLen = dv.getUint32(irStart, false);
  const resIds = [];
  let roff = irStart + 4;
  while (roff < irStart + 4 + irLen) {
    assert.equal(String.fromCharCode(psd[roff], psd[roff + 1], psd[roff + 2], psd[roff + 3]), '8BIM');
    const rid = dv.getUint16(roff + 4, false);
    resIds.push(rid);
    const nameLen = psd[roff + 6];
    const namePadded = (1 + nameLen) % 2 === 0 ? 1 + nameLen : 2 + nameLen;
    const dataLen = dv.getUint32(roff + 6 + namePadded, false);
    roff += 6 + namePadded + 4 + dataLen + (dataLen % 2);
  }
  assert.deepEqual(resIds, [1005, 1039]);

  // 3) ZIP CRC-32 known test vector ("123456789" -> 0xCBF43926) & live2d bundle path bijection
  const vec = new TextEncoder().encode('123456789');
  assert.equal(computeCrc32(vec), 0xcbf43926);
  assert.equal(sanitizeSlug('Coral Prince — Live2D Preview'), 'Coral-Prince');
  assert.equal(sanitizeSlug('コーラル — Live2D Preview'), 'コーラル');

  const tinyPngB64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';
  const pngBytes = decodeDataUrlBytes(`data:image/png;base64,${tinyPngB64}`);
  assert.equal(pngBytes[0], 0x89);
  assert.equal(pngBytes[1], 0x50);

  const zipBytes = buildLive2DBundleZip({
    title: 'Unit Test Char',
    rig: {
      version: 2,
      canvas: [64, 64],
      parts: [
        { id: 'face', file: 'C:\\layers\\face\u0000.png', kind: 'png', zIndex: 0 },
        { id: 'face_dup', file: 'layers/face.png', kind: 'png', zIndex: 1 },
        { id: 'brow_R', file: 'layers/brow_R.svg', kind: 'svg', zIndex: 2 },
      ],
      chains: [],
    },
    pngDataUrls: {
      face: `data:image/png;base64,${tinyPngB64}`,
      face_dup: `data:image/png;base64,${tinyPngB64}`,
    },
    svgParts: { brow_R: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><path d="M10 10 L20 10"/></svg>' },
  });
  const zdv = new DataView(zipBytes.buffer, zipBytes.byteOffset, zipBytes.byteLength);
  assert.equal(zdv.getUint32(0, true), 0x04034b50);
  assert.equal(zdv.getUint32(zipBytes.length - 22, true), 0x06054b50);
  assert.equal(zdv.getUint16(zipBytes.length - 12, true), 6); // rig.json + 3 layers + manifest.json + README.md

  // Verify rig.json inside ZIP matches normalized/deduped entry names 1:1
  const textAll = new TextDecoder().decode(zipBytes);
  assert.ok(textAll.includes('"file": "layers/face.png"'));
  assert.ok(textAll.includes('"file": "layers/face_2.png"'));
  assert.ok(textAll.includes('"materialPresets"'));

  const safeZip = buildZipArchive([{ name: '../evil/../../ok.txt', data: 'hi' }]);
  assert.ok(safeZip.length > 50);
  assert.throws(() => buildZipArchive([{ name: 'a'.repeat(70000), data: 'x' }]), /65535/);
});

