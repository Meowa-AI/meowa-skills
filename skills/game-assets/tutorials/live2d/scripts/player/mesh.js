/**
 * Multi-Chain Linear Blend Skinning (LBS) Mesh Deformation & Canvas 2D Renderer (`mesh.js`).
 *
 * Algorithmic core works identically in Node.js and browsers (zero DOM dependency).
 * `drawDeformedMeshCanvas2D` renders textured triangles with subtle outward edge bleed
 * to prevent Canvas 2D anti-aliasing hairline seams.
 */

const MESH_IDENTITY_MAT = Object.freeze({ a: 1, b: 0, c: 0, d: 1, tx: 0, ty: 0 });
const MESH_MAX_INFLUENCES = 6;

function meshSmoothstep(edge0, edge1, x) {
  if (edge1 <= edge0) return x >= edge1 ? 1.0 : 0.0;
  const t = Math.max(0.0, Math.min(1.0, (x - edge0) / (edge1 - edge0)));
  return t * t * (3.0 - 2.0 * t);
}

/**
 * Find the tight opaque bounding box of an RGBA pixel buffer.
 *
 * @param {Uint8ClampedArray | Uint8Array} rgbaData
 * @param {number} width
 * @param {number} height
 * @param {number} [alphaThreshold=8]
 * @returns {{ x: number, y: number, w: number, h: number, empty: boolean }}
 */
export function computeAlphaBbox(rgbaData, width, height, alphaThreshold = 8) {
  let minX = width;
  let minY = height;
  let maxX = -1;
  let maxY = -1;

  for (let y = 0; y < height; y++) {
    const rowOff = y * width * 4;
    for (let x = 0; x < width; x++) {
      if (rgbaData[rowOff + x * 4 + 3] >= alphaThreshold) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }

  if (maxX < minX || maxY < minY) {
    return { x: 0, y: 0, w: 0, h: 0, empty: true };
  }
  return {
    x: minX,
    y: minY,
    w: maxX - minX + 1,
    h: maxY - minY + 1,
    empty: false,
  };
}

function cellHasOpaqueAlpha(alphaData, imgW, imgH, x0, y0, x1, y1, canvasW, canvasH, threshold) {
  const sx = imgW / canvasW;
  const sy = imgH / canvasH;
  const px0 = Math.max(0, Math.floor(x0 * sx) - 2);
  const py0 = Math.max(0, Math.floor(y0 * sy) - 2);
  const px1 = Math.min(imgW - 1, Math.ceil(x1 * sx) + 2);
  const py1 = Math.min(imgH - 1, Math.ceil(y1 * sy) + 2);
  for (let y = py0; y <= py1; y++) {
    const rowOff = y * imgW * 4;
    for (let x = px0; x <= px1; x++) {
      if (alphaData[rowOff + x * 4 + 3] >= threshold) return true;
    }
  }
  return false;
}

function normalizeChainPoints(chain) {
  if (chain.restPts && chain.restPts.length >= 2) {
    return chain.restPts.map((p) => [p.x, p.y]);
  }
  if (Array.isArray(chain.points) && chain.points.length >= 2) {
    return chain.points.map((p) => [Number(p[0]) || 0, Number(p[1]) || 0]);
  }
  return [];
}

/**
 * Build a triangulated LBS skinning mesh over a PNG layer's opaque bbox, bound to one or more bone chains.
 *
 * @param {{ x: number, y: number, w: number, h: number }} bbox
 * @param {number} canvasW
 * @param {number} canvasH
 * @param {Array<object>} chains
 * @param {object} [options]
 * @returns {object}
 */
export function buildLayerMesh(bbox, canvasW, canvasH, chains = [], options = {}) {
  const padPx = Number(options.padPx ?? 4);
  const blendMode = options.blendMode === 'sheet' ? 'sheet' : 'isolated';
  const alphaData = options.alphaData || null;
  const alphaW = Number(options.alphaWidth ?? canvasW);
  const alphaH = Number(options.alphaHeight ?? canvasH);
  const alphaThreshold = Number(options.alphaThreshold ?? 4);

  const bx0 = Math.max(0, Math.floor((bbox?.x ?? 0) - padPx));
  const by0 = Math.max(0, Math.floor((bbox?.y ?? 0) - padPx));
  const bx1 = Math.min(canvasW, Math.ceil((bbox?.x ?? 0) + (bbox?.w ?? canvasW) + padPx));
  const by1 = Math.min(canvasH, Math.ceil((bbox?.y ?? 0) + (bbox?.h ?? canvasH) + padPx));
  const bw = Math.max(2, bx1 - bx0);
  const bh = Math.max(2, by1 - by0);

  // Adaptive mesh resolution (8..14 by default, respecting explicit overrides)
  const validChains = [];
  for (let c = 0; c < (chains || []).length; c++) {
    const ch = chains[c];
    const pts = normalizeChainPoints(ch);
    if (pts.length >= 2) {
      validChains.push({
        id: ch.id || `chain_${c}`,
        radius: Math.max(12, Number(ch.radius) || 40),
        pts,
      });
    }
  }

  let cols = Number(options.cols ?? options.meshCols);
  let rows = Number(options.rows ?? options.meshRows);
  if (!Number.isFinite(cols) || cols < 2) {
    const aspect = bw / Math.max(1, bh);
    const chainHint = validChains.length > 1 ? Math.min(14, validChains.length * 4) : 8;
    cols = Math.max(8, Math.min(14, Math.round(Math.max(chainHint, 10 * Math.sqrt(aspect)))));
  }
  if (!Number.isFinite(rows) || rows < 2) {
    const aspect = bh / Math.max(1, bw);
    rows = Math.max(8, Math.min(14, Math.round(10 * Math.sqrt(aspect))));
  }
  cols = Math.max(2, Math.min(32, Math.round(cols)));
  rows = Math.max(2, Math.min(32, Math.round(rows)));

  // Build candidate grid coordinates
  const stride = cols + 1;
  const gridVertCount = (cols + 1) * (rows + 1);
  const gridX = new Float32Array(gridVertCount);
  const gridY = new Float32Array(gridVertCount);
  for (let r = 0; r <= rows; r++) {
    const y = by0 + (bh * r) / rows;
    for (let c = 0; c <= cols; c++) {
      const idx = r * stride + c;
      gridX[idx] = bx0 + (bw * c) / cols;
      gridY[idx] = y;
    }
  }

  // Filter cells by alpha mask if provided & build triangles
  const rawTris = [];
  for (let r = 0; r < rows; r++) {
    const y0 = by0 + (bh * r) / rows;
    const y1 = by0 + (bh * (r + 1)) / rows;
    for (let c = 0; c < cols; c++) {
      const x0 = bx0 + (bw * c) / cols;
      const x1 = bx0 + (bw * (c + 1)) / cols;
      if (alphaData && !cellHasOpaqueAlpha(alphaData, alphaW, alphaH, x0, y0, x1, y1, canvasW, canvasH, alphaThreshold)) {
        continue;
      }
      const v00 = r * stride + c;
      const v10 = v00 + 1;
      const v01 = v00 + stride;
      const v11 = v01 + 1;
      if ((r + c) % 2 === 0) {
        rawTris.push(v00, v10, v11, v00, v11, v01);
      } else {
        rawTris.push(v00, v10, v01, v10, v11, v01);
      }
    }
  }

  // Fallback to full grid if alpha mask somehow filtered everything out
  if (rawTris.length === 0) {
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const v00 = r * stride + c;
        const v10 = v00 + 1;
        const v01 = v00 + stride;
        const v11 = v01 + 1;
        rawTris.push(v00, v10, v11, v00, v11, v01);
      }
    }
  }

  // Compact referenced vertices
  const remap = new Int32Array(gridVertCount).fill(-1);
  const compX = [];
  const compY = [];
  const indices = new Uint16Array(rawTris.length);
  for (let i = 0; i < rawTris.length; i++) {
    const gv = rawTris[i];
    let nv = remap[gv];
    if (nv === -1) {
      nv = compX.length;
      remap[gv] = nv;
      compX.push(gridX[gv]);
      compY.push(gridY[gv]);
    }
    indices[i] = nv;
  }

  const vertexCount = compX.length;
  const restX = new Float32Array(compX);
  const restY = new Float32Array(compY);

  // Build flat bone descriptors across all chains attached to this part
  const bones = [];
  const chainGeom = [];
  let sumSeg0Len = 0.0;
  for (let c = 0; c < validChains.length; c++) {
    const vc = validChains[c];
    const pts = vc.pts;
    const nSeg = pts.length - 1;
    const segs = [];
    let sAcc = 0.0;
    for (let j = 0; j < nSeg; j++) {
      const ax = pts[j][0];
      const ay = pts[j][1];
      const bx = pts[j + 1][0];
      const by = pts[j + 1][1];
      const dx = bx - ax;
      const dy = by - ay;
      const len = Math.max(1.0, Math.hypot(dx, dy));
      const rc = dx / len;
      const rs = dy / len;
      const boneIdx = bones.length;
      bones.push({
        boneIdx,
        chainLocalIdx: c,
        chainId: vc.id,
        segIdx: j,
        ox: ax,
        oy: ay,
        rc,
        rs,
        len,
      });
      segs.push({
        boneIdx,
        ax,
        ay,
        bx,
        by,
        rc,
        rs,
        len,
        sStart: sAcc,
        sMid: sAcc + 0.5 * len,
        sEnd: sAcc + len,
      });
      sAcc += len;
    }
    sumSeg0Len += segs[0].len;
    chainGeom.push({
      chainLocalIdx: c,
      id: vc.id,
      radius: vc.radius,
      totalLen: sAcc,
      rootX: pts[0][0],
      rootY: pts[0][1],
      rootCos: segs[0].rc,
      rootSin: segs[0].rs,
      segs,
    });
  }

  // Compute typical inter-chain spacing for smooth sheet blending
  let sheetSpacing = bw / Math.max(1, chainGeom.length);
  if (chainGeom.length >= 2) {
    const sortedRoots = [...chainGeom].sort((a, b) => a.rootX - b.rootX);
    let sumGap = 0;
    for (let c = 0; c < sortedRoots.length - 1; c++) {
      sumGap += Math.hypot(
        sortedRoots[c + 1].rootX - sortedRoots[c].rootX,
        sortedRoots[c + 1].rootY - sortedRoots[c].rootY
      );
    }
    sheetSpacing = Math.max(24, sumGap / (sortedRoots.length - 1));
  }

  const avgSeg0 = chainGeom.length > 0 ? sumSeg0Len / chainGeom.length : 40;
  const pinRampLen =
    blendMode === 'sheet'
      ? Math.min(48.0, Math.max(16.0, 0.9 * avgSeg0))
      : Math.min(28.0, Math.max(10.0, 0.52 * avgSeg0));

  // Skin every vertex
  const boneIndices = new Int16Array(vertexCount * MESH_MAX_INFLUENCES);
  const boneWeights = new Float32Array(vertexCount * MESH_MAX_INFLUENCES);
  const boneCounts = new Uint8Array(vertexCount);
  const vertexRigidWeight = new Float32Array(vertexCount);
  // Optional summary: weight per chain per vertex for diagnostics & tests
  const chainCount = chainGeom.length;
  const vertexChainWeights = new Float32Array(vertexCount * Math.max(1, chainCount));

  for (let v = 0; v < vertexCount; v++) {
    const vx = restX[v];
    const vy = restY[v];
    const baseOff = v * MESH_MAX_INFLUENCES;

    if (chainCount === 0) {
      boneIndices[baseOff] = -1;
      boneWeights[baseOff] = 1.0;
      boneCounts[v] = 1;
      vertexRigidWeight[v] = 1.0;
      continue;
    }

    // 1) Evaluate distance, signed longitudinal arc-length s_c, and within-chain segment weights for each chain
    const chainDist = new Float64Array(chainCount);
    const chainS = new Float64Array(chainCount);
    const chainRawW = new Float64Array(chainCount);
    let rawWSum = 0.0;
    let minDist = Infinity;
    let nearestRadius = 40.0;

    for (let c = 0; c < chainCount; c++) {
      const cg = chainGeom[c];
      let bestD = Infinity;
      let bestS = 0.0;

      // Signed projection before root along negative segment-0 tangent
      const rootDot = (vx - cg.rootX) * cg.rootCos + (vy - cg.rootY) * cg.rootSin;

      for (let j = 0; j < cg.segs.length; j++) {
        const seg = cg.segs[j];
        const px = vx - seg.ax;
        const py = vy - seg.ay;
        const t = Math.max(0.0, Math.min(1.0, (px * seg.rc + py * seg.rs) / seg.len));
        const cx = seg.ax + seg.rc * (t * seg.len);
        const cy = seg.ay + seg.rs * (t * seg.len);
        const d = Math.hypot(vx - cx, vy - cy);
        if (d < bestD) {
          bestD = d;
          bestS = seg.sStart + t * seg.len;
        }
      }

      // If vertex sits behind the root plane, preserve negative longitudinal s so scalp/collar stays pinned
      if (rootDot < 0) {
        bestS = rootDot;
      }

      chainDist[c] = bestD;
      chainS[c] = bestS;
      if (bestD < minDist) {
        minDist = bestD;
        nearestRadius = cg.radius;
      }

      let rw;
      if (blendMode === 'sheet') {
        const sigma = Math.max(cg.radius, 0.72 * sheetSpacing);
        const g = Math.exp(-0.5 * (bestD / sigma) * (bestD / sigma));
        const idw = 1.0 / ((bestD / sigma) * (bestD / sigma) + 0.35);
        rw = g + 0.25 * idw;
      } else {
        const rEff = Math.max(14, cg.radius);
        const normD = bestD / (0.65 * rEff);
        rw = Math.exp(-normD * normD) / (normD * normD + 0.08);
      }
      chainRawW[c] = rw;
      rawWSum += rw;
    }

    if (rawWSum <= 1e-12) rawWSum = 1.0;

    // 2) Compute weighted longitudinal coordinate s_avg for seamless root-pinning
    let sAvg = 0.0;
    for (let c = 0; c < chainCount; c++) {
      sAvg += (chainRawW[c] / rawWSum) * chainS[c];
    }

    let freeFactor = meshSmoothstep(0.0, pinRampLen, sAvg);
    if (blendMode === 'isolated') {
      // Smoothly blend back to rigid parent for distant regions outside chain influence radius
      const outerStart = 1.35 * nearestRadius;
      if (minDist > outerStart) {
        const ex = (minDist - outerStart) / Math.max(16, 0.85 * nearestRadius);
        freeFactor *= Math.exp(-ex * ex);
      }
    }
    const rigidW = Math.max(0.0, Math.min(1.0, 1.0 - freeFactor));

    // 3) Distribute (1 - rigidW) across chains and smooth Gaussian segment kernels within each chain
    const candidates = [];
    if (rigidW > 0.004) {
      candidates.push({ boneIdx: -1, weight: rigidW });
    }

    const chainTotalScale = 1.0 - rigidW;
    for (let c = 0; c < chainCount; c++) {
      const cw = chainTotalScale * (chainRawW[c] / rawWSum);
      vertexChainWeights[v * chainCount + c] = cw;
      if (cw <= 0.003) continue;

      const cg = chainGeom[c];
      const sClamped = Math.max(0.0, Math.min(cg.totalLen, chainS[c]));
      let segWSum = 0.0;
      const segWs = new Float64Array(cg.segs.length);
      for (let j = 0; j < cg.segs.length; j++) {
        const seg = cg.segs[j];
        const sigmaS = Math.max(10.0, 0.82 * seg.len);
        const ds = sClamped - seg.sMid;
        const sw = Math.exp(-0.5 * (ds / sigmaS) * (ds / sigmaS));
        segWs[j] = sw;
        segWSum += sw;
      }
      if (segWSum <= 1e-12) {
        segWs[0] = 1.0;
        segWSum = 1.0;
      }
      for (let j = 0; j < cg.segs.length; j++) {
        const w = cw * (segWs[j] / segWSum);
        if (w > 0.003) {
          candidates.push({ boneIdx: cg.segs[j].boneIdx, weight: w });
        }
      }
    }

    // Keep top MESH_MAX_INFLUENCES weights and strictly normalize sum to 1.0
    candidates.sort((a, b) => b.weight - a.weight);
    const keepCount = Math.min(MESH_MAX_INFLUENCES, candidates.length);
    let wSum = 0.0;
    for (let k = 0; k < keepCount; k++) wSum += candidates[k].weight;

    if (keepCount === 0 || wSum <= 1e-9) {
      boneIndices[baseOff] = -1;
      boneWeights[baseOff] = 1.0;
      boneCounts[v] = 1;
      vertexRigidWeight[v] = 1.0;
    } else {
      let normRigid = 0.0;
      for (let k = 0; k < keepCount; k++) {
        const nw = candidates[k].weight / wSum;
        boneIndices[baseOff + k] = candidates[k].boneIdx;
        boneWeights[baseOff + k] = nw;
        if (candidates[k].boneIdx === -1) normRigid = nw;
      }
      boneCounts[v] = keepCount;
      vertexRigidWeight[v] = normRigid;
    }
  }

  return {
    canvasW,
    canvasH,
    bbox: { x: bx0, y: by0, w: bw, h: bh },
    cols,
    rows,
    blendMode,
    vertexCount,
    triangleCount: indices.length / 3,
    restX,
    restY,
    indices,
    bones,
    chainIds: chainGeom.map((c) => c.id),
    chainCount,
    boneIndices,
    boneWeights,
    boneCounts,
    vertexRigidWeight,
    vertexChainWeights,
  };
}

function resolveLiveChainNode(chainObj, idx) {
  if (chainObj.posX && chainObj.posY) {
    return { x: chainObj.posX[idx], y: chainObj.posY[idx] };
  }
  const p = chainObj.points[idx];
  return { x: Number(p[0]) || 0, y: Number(p[1]) || 0 };
}

/**
 * Evaluate deformed 2D canvas positions for every mesh vertex via normalized LBS.
 *
 * @param {object} mesh
 * @param {Map<string, object> | Array<object>} liveChains
 * @param {{ a: number, b: number, c: number, d: number, tx: number, ty: number }} [groupMatrix]
 * @param {Float32Array} [outXY]
 * @returns {Float32Array}
 */
export function deformMeshVertices(mesh, liveChains, groupMatrix = MESH_IDENTITY_MAT, outXY = null) {
  const m = groupMatrix || MESH_IDENTITY_MAT;
  const vCount = mesh.vertexCount;
  const out = outXY && outXY.length >= vCount * 2 ? outXY : new Float32Array(vCount * 2);

  // Lookup live chain runtime objects by chainId
  let chainLookup;
  if (liveChains instanceof Map) {
    chainLookup = liveChains;
  } else {
    chainLookup = new Map();
    if (Array.isArray(liveChains)) {
      for (let i = 0; i < liveChains.length; i++) {
        const ch = liveChains[i];
        if (ch && ch.id) chainLookup.set(ch.id, ch);
      }
    }
  }

  // Precompute live rigid transform (ax, ay, dc, ds) per bone
  const nBones = mesh.bones.length;
  const liveAx = new Float64Array(nBones);
  const liveAy = new Float64Array(nBones);
  const liveDc = new Float64Array(nBones);
  const liveDs = new Float64Array(nBones);
  const boneValid = new Uint8Array(nBones);

  for (let b = 0; b < nBones; b++) {
    const bone = mesh.bones[b];
    const ch = chainLookup.get(bone.chainId);
    if (!ch) continue;
    const pA = resolveLiveChainNode(ch, bone.segIdx);
    const pB = resolveLiveChainNode(ch, bone.segIdx + 1);
    const dx = pB.x - pA.x;
    const dy = pB.y - pA.y;
    const len = Math.hypot(dx, dy);
    if (len <= 1e-6) continue;
    const lc = dx / len;
    const ls = dy / len;
    liveAx[b] = pA.x;
    liveAy[b] = pA.y;
    liveDc[b] = lc * bone.rc + ls * bone.rs;
    liveDs[b] = ls * bone.rc - lc * bone.rs;
    boneValid[b] = 1;
  }

  const restX = mesh.restX;
  const restY = mesh.restY;
  const boneIndices = mesh.boneIndices;
  const boneWeights = mesh.boneWeights;
  const boneCounts = mesh.boneCounts;

  for (let v = 0; v < vCount; v++) {
    const rx = restX[v];
    const ry = restY[v];
    const count = boneCounts[v];
    const baseOff = v * MESH_MAX_INFLUENCES;
    let sumX = 0.0;
    let sumY = 0.0;
    let sumW = 0.0;

    for (let k = 0; k < count; k++) {
      const bIdx = boneIndices[baseOff + k];
      const w = boneWeights[baseOff + k];
      if (w <= 0) continue;
      if (bIdx === -1 || !boneValid[bIdx]) {
        sumX += w * (m.a * rx + m.b * ry + m.tx);
        sumY += w * (m.c * rx + m.d * ry + m.ty);
        sumW += w;
      } else {
        const bone = mesh.bones[bIdx];
        const dx = rx - bone.ox;
        const dy = ry - bone.oy;
        const dc = liveDc[bIdx];
        const ds = liveDs[bIdx];
        sumX += w * (liveAx[bIdx] + dc * dx - ds * dy);
        sumY += w * (liveAy[bIdx] + ds * dx + dc * dy);
        sumW += w;
      }
    }

    if (sumW > 1e-9) {
      out[v * 2] = sumX / sumW;
      out[v * 2 + 1] = sumY / sumW;
    } else {
      out[v * 2] = m.a * rx + m.b * ry + m.tx;
      out[v * 2 + 1] = m.c * rx + m.d * ry + m.ty;
    }
  }

  return out;
}

/**
 * Draw a deformed textured triangle mesh onto a Canvas 2D context with subtle outward edge bleed
 * to prevent anti-aliasing hairline seams between neighboring triangles.
 *
 * @param {CanvasRenderingContext2D} ctx
 * @param {CanvasImageSource} image
 * @param {object} mesh
 * @param {Float32Array} deformedXY
 * @param {object} [options]
 */
export function drawDeformedMeshCanvas2D(ctx, image, mesh, deformedXY, options = {}) {
  const bleedPx = Number(options.bleedPx ?? 0.65);
  const imgW = image.naturalWidth || image.width || mesh.canvasW;
  const imgH = image.naturalHeight || image.height || mesh.canvasH;
  const uvScaleX = imgW / mesh.canvasW;
  const uvScaleY = imgH / mesh.canvasH;

  const restX = mesh.restX;
  const restY = mesh.restY;
  const indices = mesh.indices;

  for (let t = 0; t < indices.length; t += 3) {
    const i0 = indices[t];
    const i1 = indices[t + 1];
    const i2 = indices[t + 2];

    const u0 = restX[i0] * uvScaleX;
    const v0 = restY[i0] * uvScaleY;
    const u1 = restX[i1] * uvScaleX;
    const v1 = restY[i1] * uvScaleY;
    const u2 = restX[i2] * uvScaleX;
    const v2 = restY[i2] * uvScaleY;

    const du1 = u1 - u0;
    const dv1 = v1 - v0;
    const du2 = u2 - u0;
    const dv2 = v2 - v0;
    const det = du1 * dv2 - du2 * dv1;
    if (Math.abs(det) < 1e-6) continue;

    const x0 = deformedXY[i0 * 2];
    const y0 = deformedXY[i0 * 2 + 1];
    const x1 = deformedXY[i1 * 2];
    const y1 = deformedXY[i1 * 2 + 1];
    const x2 = deformedXY[i2 * 2];
    const y2 = deformedXY[i2 * 2 + 1];

    const dx1 = x1 - x0;
    const dy1 = y1 - y0;
    const dx2 = x2 - x0;
    const dy2 = y2 - y0;

    // Skip degenerate or orientation-inverted (folded-over) triangles
    const detSign = det > 0 ? 1.0 : -1.0;
    const area2 = dx1 * dy2 - dx2 * dy1;
    if (area2 * detSign < 0.05) continue;

    const invDet = 1.0 / det;
    const a = (dx1 * dv2 - dx2 * dv1) * invDet;
    const b = (dy1 * dv2 - dy2 * dv1) * invDet;
    const c = (dx2 * du1 - dx1 * du2) * invDet;
    const d = (dy2 * du1 - dy1 * du2) * invDet;
    const e = x0 - a * u0 - c * v0;
    const f = y0 - b * u0 - d * v0;

    // Expand destination clip triangle slightly outward from centroid to seal anti-aliasing seams
    let cx0 = x0, cy0 = y0, cx1 = x1, cy1 = y1, cx2 = x2, cy2 = y2;
    if (bleedPx > 0) {
      const mx = (x0 + x1 + x2) / 3.0;
      const my = (y0 + y1 + y2) / 3.0;
      const l0 = Math.hypot(x0 - mx, y0 - my) || 1.0;
      const l1 = Math.hypot(x1 - mx, y1 - my) || 1.0;
      const l2 = Math.hypot(x2 - mx, y2 - my) || 1.0;
      cx0 = x0 + ((x0 - mx) / l0) * bleedPx;
      cy0 = y0 + ((y0 - my) / l0) * bleedPx;
      cx1 = x1 + ((x1 - mx) / l1) * bleedPx;
      cy1 = y1 + ((y1 - my) / l1) * bleedPx;
      cx2 = x2 + ((x2 - mx) / l2) * bleedPx;
      cy2 = y2 + ((y2 - my) / l2) * bleedPx;
    }

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(cx0, cy0);
    ctx.lineTo(cx1, cy1);
    ctx.lineTo(cx2, cy2);
    ctx.closePath();
    ctx.clip();
    ctx.transform(a, b, c, d, e, f);
    ctx.drawImage(image, 0, 0);
    ctx.restore();
  }
}
