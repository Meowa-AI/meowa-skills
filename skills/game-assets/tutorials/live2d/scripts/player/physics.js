/**
 * Mass-accurate Continuum Soft-Body Physics Engine (`physics.js`).
 *
 * Pure ES module (works identically in Node.js and browsers, zero DOM dependency).
 * Implements:
 * - Voronoi lumped dry mass with root-to-tip taper
 * - Anisotropic relative-airflow aerodynamics (area-scaled, NOT mass-scaled) + normal added fluid mass
 * - Periodic travelling-wave ambient breeze + localized spatial Hairdryer jet cone
 * - XPBD inextensible rod + O(N) coupled pentadiagonal Euler-Bernoulli bending + Kelvin-Voigt damping
 * - Smooth per-joint angle limits + cross-chain lateral weft coupling for sheet groups
 */

import { resolveChainMaterial } from './materials.js';

const PHYS_GRAVITY = 980.0;
const PHYS_SUB_DT = 1.0 / 180.0;
const PHYS_SOLVER_ITERS = 5;
const PHYS_SPEED_LIMIT = 2600.0;
const PHYS_EPS = 1e-8;
const PHYS_TWO_PI = Math.PI * 2.0;

const IDENTITY_MAT = Object.freeze({ a: 1, b: 0, c: 0, d: 1, tx: 0, ty: 0 });

function wrapRad(a) {
  let r = a;
  while (r > Math.PI) r -= PHYS_TWO_PI;
  while (r < -Math.PI) r += PHYS_TWO_PI;
  return r;
}

function clampVal(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

function transformPt(m, x, y) {
  return {
    x: m.a * x + m.b * y + m.tx,
    y: m.c * x + m.d * y + m.ty,
  };
}

function invertMat(m) {
  const det = m.a * m.d - m.b * m.c;
  if (Math.abs(det) < 1e-12) return IDENTITY_MAT;
  const invDet = 1.0 / det;
  const a = m.d * invDet;
  const b = -m.b * invDet;
  const c = -m.c * invDet;
  const d = m.a * invDet;
  return {
    a,
    b,
    c,
    d,
    tx: -(a * m.tx + b * m.ty),
    ty: -(c * m.tx + d * m.ty),
  };
}

function mulMat(m1, m2) {
  return {
    a: m1.a * m2.a + m1.b * m2.c,
    b: m1.a * m2.b + m1.b * m2.d,
    c: m1.c * m2.a + m1.d * m2.c,
    d: m1.c * m2.b + m1.d * m2.d,
    tx: m1.a * m2.tx + m1.b * m2.ty + m1.tx,
    ty: m1.c * m2.tx + m1.d * m2.ty + m1.ty,
  };
}

function lerpMat(m0, m1, t) {
  return {
    a: m0.a + (m1.a - m0.a) * t,
    b: m0.b + (m1.b - m0.b) * t,
    c: m0.c + (m1.c - m0.c) * t,
    d: m0.d + (m1.d - m0.d) * t,
    tx: m0.tx + (m1.tx - m0.tx) * t,
    ty: m0.ty + (m1.ty - m0.ty) * t,
  };
}

function matRotRad(m) {
  return Math.atan2(m.c, m.a);
}

/**
 * Sample combined wind velocity (px/s) at world position `(x, y)` and `time`.
 * Combines periodic travelling-wave ambient breeze + localized spatial hairdryer jet cone.
 *
 * @param {number} x
 * @param {number} y
 * @param {number} time
 * @param {object | null | undefined} windState
 * @returns {{ x: number, y: number }}
 */
export function sampleWind(x, y, time, windState) {
  let wx = 0.0;
  let wy = 0.0;
  if (!windState) return { x: 0, y: 0 };

  // 1) Ambient breeze (accept either windState.ambient or top-level speed/angleDeg)
  const amb = windState.ambient !== undefined ? windState.ambient : windState;
  if (amb && amb.enabled !== false) {
    const speed = Number(amb.speed) || 0;
    if (Math.abs(speed) > 1e-4) {
      const angRad = ((Number(amb.angleDeg) || 0) * Math.PI) / 180.0;
      const ux = Math.cos(angRad);
      const uy = Math.sin(angRad);
      const nx = -uy;
      const ny = ux;
      const gustAmp = clampVal(Number(amb.gustAmp ?? 0), 0, 1.5);
      const gustFreq = Math.max(0, Number(amb.gustFreqHz ?? 0));
      const loopSec = Number(amb.loopSeconds ?? 0);
      const waveK = Number(amb.waveK ?? 0.007);

      if (gustAmp > 1e-5 && gustFreq > 1e-5) {
        const omega =
          loopSec > 1e-4
            ? (PHYS_TWO_PI * Math.max(1, Math.round(gustFreq * loopSec))) / loopSec
            : PHYS_TWO_PI * gustFreq;
        const proj = x * ux + y * uy;
        const phase = omega * time - waveK * proj;
        const mainMod = 1.0 + gustAmp * Math.sin(phase);
        const crossMod = 0.42 * gustAmp * Math.cos(omega * time - 1.25 * waveK * proj + 0.85);
        wx += speed * (ux * mainMod + nx * crossMod);
        wy += speed * (uy * mainMod + ny * crossMod);
      } else {
        wx += speed * ux;
        wy += speed * uy;
      }
    }
  }

  // 2) Localized Spatial Hairdryer Jet Cone
  const hd = windState.hairdryer;
  if (hd && hd.enabled) {
    const maxSpeed = Number(hd.maxSpeed ?? 880);
    const jetSpeed =
      hd.speed != null && Number.isFinite(Number(hd.speed))
        ? Number(hd.speed)
        : clampVal(Number(hd.power ?? 0), 0, 2.5) * maxSpeed;

    if (jetSpeed > 1e-3) {
      const hx = Number(hd.x ?? 0);
      const hy = Number(hd.y ?? 0);
      const angRad = ((Number(hd.angleDeg) || 0) * Math.PI) / 180.0;
      const ux = Math.cos(angRad);
      const uy = Math.sin(angRad);
      const nx = -uy;
      const ny = ux;

      const rx = x - hx;
      const ry = y - hy;
      const dPar = rx * ux + ry * uy;
      const range = Math.max(20, Number(hd.range ?? 480));

      if (dPar >= -15.0 && dPar <= range) {
        const dPerp = Math.abs(rx * nx + ry * ny);
        const coneHalfRad = ((clampVal(Number(hd.coneHalfAngleDeg ?? 22), 4, 75)) * Math.PI) / 180.0;
        const nozzleRadius = Math.max(6, Number(hd.nozzleRadius ?? 26));
        const coneW = nozzleRadius + Math.max(0, dPar) * Math.tan(coneHalfRad);

        if (dPerp <= 2.2 * coneW) {
          const rNorm = dPerp / coneW;
          // Smooth radial Gaussian envelope tapering cleanly to 0 at 2.2 * coneW
          const gauss = Math.exp(-2.2 * rNorm * rNorm);
          const edgeCut = rNorm > 1.7 ? clampVal((2.2 - rNorm) / 0.5, 0, 1) : 1.0;
          const radEnv = gauss * edgeCut;

          let rampIn;
          if (dPar < 0) {
            const u = clampVal((dPar + 15.0) / 15.0, 0, 1);
            rampIn = 0.5 * u * u;
          } else if (dPar < 20.0) {
            rampIn = 0.5 + 0.5 * (dPar / 20.0);
          } else {
            rampIn = 1.0;
          }

          const decay = Math.pow(Math.max(0, 1.0 - Math.max(0, dPar) / range), 1.15);
          const env = radEnv * rampIn * decay;

          if (env > 1e-5) {
            const turbAmp = Number(hd.turbulence ?? 0.14);
            const turbN =
              turbAmp > 1e-5
                ? turbAmp *
                  Math.sin(24.0 * time - 0.045 * dPar + 0.02 * dPerp) *
                  (0.6 + 0.4 * Math.cos(15.3 * time + 0.03 * dPar))
                : 0.0;
            const localSpeed = jetSpeed * env;
            wx += localSpeed * (ux + nx * turbN);
            wy += localSpeed * (uy + ny * turbN);
          }
        }
      }
    }
  }

  return { x: wx, y: wy };
}

/**
 * Exact O(N) symmetric positive-definite pentadiagonal LDL^T solver.
 */
function solveSpdPentadiagonal(n, a0, a1, a2, rhs, out) {
  if (n <= 0) return true;
  const d = new Float64Array(n);
  const l1 = new Float64Array(n);
  const l2 = new Float64Array(n);
  const y = new Float64Array(n);

  for (let j = 0; j < n; j++) {
    let dj = a0[j];
    if (j >= 2) {
      const l2j = a2[j] / d[j - 2];
      l2[j] = l2j;
      dj -= l2j * l2j * d[j - 2];
    }
    if (j >= 1) {
      let t1 = a1[j];
      if (j >= 2) {
        t1 -= l2[j] * l1[j - 1] * d[j - 2];
      }
      const l1j = t1 / d[j - 1];
      l1[j] = l1j;
      dj -= l1j * l1j * d[j - 1];
    }
    if (!Number.isFinite(dj) || dj <= 1e-18) return false;
    d[j] = dj;

    let yj = rhs[j];
    if (j >= 1) yj -= l1[j] * y[j - 1];
    if (j >= 2) yj -= l2[j] * y[j - 2];
    y[j] = yj;
  }

  for (let j = n - 1; j >= 0; j--) {
    let xj = y[j] / d[j];
    if (j + 1 < n) xj -= l1[j + 1] * out[j + 1];
    if (j + 2 < n) xj -= l2[j + 2] * out[j + 2];
    if (!Number.isFinite(xj)) return false;
    out[j] = xj;
  }
  return true;
}

function addedRespX(nx, ny, frac, vx, vy) {
  return vx - frac * (nx * vx + ny * vy) * nx;
}

function addedRespY(nx, ny, frac, vx, vy) {
  return vy - frac * (nx * vx + ny * vy) * ny;
}

function buildChainRuntime(cfg, index) {
  const rawPts = Array.isArray(cfg.points) ? cfg.points : [];
  const restPts = rawPts.map((p) => ({ x: Number(p[0]) || 0, y: Number(p[1]) || 0 }));
  const nNodes = restPts.length;
  const nSeg = Math.max(0, nNodes - 1);
  const mat = resolveChainMaterial(cfg.material, cfg.overrides);
  const pinRoot = cfg.pinRoot !== false;

  const baseLens = new Float64Array(nSeg);
  const restAngles = new Float64Array(nSeg);
  const restTurns = new Float64Array(nSeg);
  let totalLen = 0.0;
  for (let j = 0; j < nSeg; j++) {
    const dx = restPts[j + 1].x - restPts[j].x;
    const dy = restPts[j + 1].y - restPts[j].y;
    const l = Math.max(1.0, Math.hypot(dx, dy));
    baseLens[j] = l;
    restAngles[j] = Math.atan2(dy, dx);
    totalLen += l;
  }
  totalLen = Math.max(1.0, totalLen);
  for (let j = 1; j < nSeg; j++) {
    restTurns[j] = wrapRad(restAngles[j] - restAngles[j - 1]);
  }

  // Cumulative normalized arc length u_i in [0, 1]
  const uNodes = new Float64Array(nNodes);
  let sAcc = 0.0;
  for (let j = 0; j < nSeg; j++) {
    sAcc += baseLens[j];
    uNodes[j + 1] = sAcc / totalLen;
  }

  // Voronoi lumped dry mass m_i = mass * rho_L(u_i) * barH_i / 100
  const barH = new Float64Array(nNodes);
  const massArr = new Float64Array(nNodes);
  const invMass = new Float64Array(nNodes);
  let totalMass = 0.0;

  for (let i = 0; i < nNodes; i++) {
    if (i === 0) {
      barH[0] = nSeg > 0 ? 0.5 * baseLens[0] : 1.0;
    } else if (i === nNodes - 1) {
      barH[i] = 0.5 * baseLens[nSeg - 1];
    } else {
      barH[i] = 0.5 * (baseLens[i - 1] + baseLens[i]);
    }
    const u = uNodes[i];
    const rho = mat.massTipRatio + (1.0 - mat.massTipRatio) * Math.pow(Math.max(0, 1.0 - u), mat.massTaperPower);
    const m = Math.max(1e-4, (mat.mass * rho * barH[i]) / 100.0);
    massArr[i] = m;
    if (i === 0 && pinRoot) {
      invMass[0] = 0.0;
    } else {
      invMass[i] = 1.0 / m;
      totalMass += m;
    }
  }
  totalMass = Math.max(1e-4, totalMass);

  // Tapered flexural rigidity EI(u_j) and cantilever eigenfrequency-scaled Kelvin-Voigt relaxation betaK
  const eiProfile = new Float64Array(nSeg);
  let eiNum = 0.0;
  let eiDen = 0.0;
  for (let j = 0; j < nSeg; j++) {
    const u = uNodes[j];
    const taper = mat.eiTipRatio + (1.0 - mat.eiTipRatio) * Math.pow(Math.max(0, 1.0 - u), mat.eiTaperPower);
    const eiVal = Math.max(0, mat.rootEI * taper);
    eiProfile[j] = eiVal;
    const hj = j === 0 ? 0.5 * baseLens[0] : 0.5 * (baseLens[j - 1] + baseLens[j]);
    const w = hj * (1.0 - u) * (1.0 - u) + 1e-3 * hj;
    eiNum += eiVal * w;
    eiDen += w;
  }
  const eiEff = eiDen > 1e-9 ? Math.max(1.0, eiNum / eiDen) : 1.0;
  const omega1 = clampVal(
    3.516015 * Math.sqrt(eiEff / (totalMass * totalLen * totalLen * totalLen)),
    1.2,
    180.0
  );
  const betaK = clampVal((2.0 * mat.bendDamping) / omega1, 0.0, 0.25);

  const posX = new Float64Array(nNodes);
  const posY = new Float64Array(nNodes);
  const prevX = new Float64Array(nNodes);
  const prevY = new Float64Array(nNodes);
  const carriedX = new Float64Array(nNodes);
  const carriedY = new Float64Array(nNodes);
  const carryVelX = new Float64Array(nNodes);
  const carryVelY = new Float64Array(nNodes);
  const velX = new Float64Array(nNodes);
  const velY = new Float64Array(nNodes);
  const addNx = new Float64Array(nNodes);
  const addNy = new Float64Array(nNodes);
  const addFrac = new Float64Array(nNodes);

  for (let i = 0; i < nNodes; i++) {
    posX[i] = restPts[i].x;
    posY[i] = restPts[i].y;
    prevX[i] = restPts[i].x;
    prevY[i] = restPts[i].y;
    carriedX[i] = restPts[i].x;
    carriedY[i] = restPts[i].y;
  }

  return {
    index,
    id: cfg.id || `chain_${index}`,
    partId: cfg.partId || null,
    group: cfg.group || null,
    sheetGroup: cfg.sheetGroup || null,
    radius: Number(cfg.radius) || 38,
    pinRoot,
    mat,
    restPts,
    nNodes,
    nSeg,
    baseLens,
    totalLen,
    uNodes,
    restAngles,
    restTurns,
    barH,
    mass: massArr,
    invMass,
    eiProfile,
    betaK,
    maxAngleRad: (mat.maxAngleDeg * Math.PI) / 180.0,
    posX,
    posY,
    prevX,
    prevY,
    carriedX,
    carriedY,
    carryVelX,
    carryVelY,
    velX,
    velY,
    addNx,
    addNy,
    addFrac,
    lambdaLen: new Float64Array(nSeg),
    lambdaBend: new Float64Array(nSeg),
    lambdaLim: new Float64Array(nSeg),
    prevRel0: 0.0,
    lastGroupMat: IDENTITY_MAT,
  };
}

function buildWeftLinks(chains) {
  const bySheet = new Map();
  for (const ch of chains) {
    if (!ch.sheetGroup || ch.nSeg < 1) continue;
    if (!bySheet.has(ch.sheetGroup)) bySheet.set(ch.sheetGroup, []);
    bySheet.get(ch.sheetGroup).push(ch);
  }

  const links = [];
  for (const [, groupChains] of bySheet.entries()) {
    if (groupChains.length < 2) continue;
    groupChains.sort((a, b) => a.restPts[0].x - b.restPts[0].x);
    for (let c = 0; c < groupChains.length - 1; c++) {
      const chA = groupChains[c];
      const chB = groupChains[c + 1];
      const levels = Math.min(chA.nSeg, chB.nSeg);
      for (let i = 1; i <= levels; i++) {
        const dx = chB.restPts[i].x - chA.restPts[i].x;
        const dy = chB.restPts[i].y - chA.restPts[i].y;
        const restDist = Math.max(4.0, Math.hypot(dx, dy));
        links.push({
          chainA: chA,
          nodeA: i,
          chainB: chB,
          nodeB: i,
          group: chA.group || chB.group || null,
          restDist,
          minDist: Math.max(3.0, restDist * 0.62),
          maxDist: restDist * 1.28,
          latX: dx / restDist,
          latY: dy / restDist,
          minLat: Math.max(2.0, restDist * 0.30),
          lambda: 0.0,
        });
      }
    }
  }
  return links;
}

export class PhysicsWorld {
  constructor(chainsConfig = [], options = {}) {
    this.gravity = Number(options.gravity ?? PHYS_GRAVITY);
    this.subDt = Number(options.subDt ?? PHYS_SUB_DT);
    this.solverIters = Math.max(2, Number(options.solverIters ?? PHYS_SOLVER_ITERS));
    this.speedLimit = Number(options.speedLimit ?? PHYS_SPEED_LIMIT);

    this.chains = (chainsConfig || [])
      .filter((c) => Array.isArray(c.points) && c.points.length >= 2)
      .map((c, idx) => buildChainRuntime(c, idx));
    this.chainById = new Map(this.chains.map((c) => [c.id, c]));
    this.weftLinks = buildWeftLinks(this.chains);
    this.prevGroupMatrices = new Map();
    this.reset({});
  }

  _getMat(groupMatrices, groupId) {
    if (!groupId || !groupMatrices) return IDENTITY_MAT;
    return groupMatrices[groupId] || IDENTITY_MAT;
  }

  /**
   * Snap all chains strictly to rest pose under `groupMatrices`, zeroing velocity.
   */
  reset(groupMatrices = {}) {
    this.prevGroupMatrices.clear();
    if (groupMatrices) {
      for (const [gid, m] of Object.entries(groupMatrices)) {
        this.prevGroupMatrices.set(gid, { ...m });
      }
    }
    for (const ch of this.chains) {
      const m = this._getMat(groupMatrices, ch.group);
      ch.lastGroupMat = { ...m };
      for (let i = 0; i < ch.nNodes; i++) {
        const pt = transformPt(m, ch.restPts[i].x, ch.restPts[i].y);
        ch.posX[i] = pt.x;
        ch.posY[i] = pt.y;
        ch.prevX[i] = pt.x;
        ch.prevY[i] = pt.y;
        ch.carriedX[i] = pt.x;
        ch.carriedY[i] = pt.y;
        ch.carryVelX[i] = 0;
        ch.carryVelY[i] = 0;
        ch.velX[i] = 0;
        ch.velY[i] = 0;
        ch.addFrac[i] = 0;
        ch.addNx[i] = 0;
        ch.addNy[i] = 0;
      }
      ch.prevRel0 = 0;
    }
  }

  /**
   * Advance the simulation by `dtFrame` seconds using fixed substeps (`subDt = 1/180s`).
   */
  step(dtFrame, time, groupMatrices = {}, windState = null) {
    if (!this.chains.length) return;
    const clampedFrame = clampVal(Number(dtFrame) || 1 / 60, 1e-4, 0.08);
    const substeps = Math.max(1, Math.round(clampedFrame / this.subDt));
    const dt = clampedFrame / substeps;

    // Gather previous & target group matrices
    const groupIds = new Set();
    for (const ch of this.chains) {
      if (ch.group) groupIds.add(ch.group);
    }
    const startMats = new Map();
    const endMats = new Map();
    for (const gid of groupIds) {
      const target = this._getMat(groupMatrices, gid);
      const prev = this.prevGroupMatrices.get(gid) || target;
      startMats.set(gid, prev);
      endMats.set(gid, { ...target });
    }

    for (let s = 1; s <= substeps; s++) {
      const fracPrev = (s - 1) / substeps;
      const fracCurr = s / substeps;
      const subTime = time - clampedFrame + fracCurr * clampedFrame;

      const curMats = new Map();
      const prevMats = new Map();
      const deltaMats = new Map();
      for (const gid of groupIds) {
        const m0 = startMats.get(gid);
        const m1 = endMats.get(gid);
        const mp = lerpMat(m0, m1, fracPrev);
        const mc = lerpMat(m0, m1, fracCurr);
        prevMats.set(gid, mp);
        curMats.set(gid, mc);
        deltaMats.set(gid, mulMat(mc, invertMat(mp)));
      }

      // 1) Root carry + velocity prediction + mass-accurate aerodynamics & gravity
      for (const ch of this.chains) {
        const mPrev = ch.group ? prevMats.get(ch.group) : IDENTITY_MAT;
        const mCurr = ch.group ? curMats.get(ch.group) : IDENTITY_MAT;
        const mDelta = ch.group ? deltaMats.get(ch.group) : IDENTITY_MAT;
        ch.lastGroupMat = mCurr;

        // Save start-of-substep positions & root angle deviation
        for (let i = 0; i < ch.nNodes; i++) {
          ch.prevX[i] = ch.posX[i];
          ch.prevY[i] = ch.posY[i];
        }
        if (ch.nSeg > 0) {
          const prevRot = matRotRad(mPrev);
          const s0x = ch.prevX[1] - ch.prevX[0];
          const s0y = ch.prevY[1] - ch.prevY[0];
          if (s0x * s0x + s0y * s0y > PHYS_EPS * PHYS_EPS) {
            ch.prevRel0 = wrapRad(Math.atan2(s0y, s0x) - (ch.restAngles[0] + prevRot));
          } else {
            ch.prevRel0 = 0.0;
          }
        }

        // Pin root node strictly
        if (ch.pinRoot) {
          const r0 = transformPt(mCurr, ch.restPts[0].x, ch.restPts[0].y);
          ch.posX[0] = r0.x;
          ch.posY[0] = r0.y;
          ch.carriedX[0] = r0.x;
          ch.carriedY[0] = r0.y;
          ch.carryVelX[0] = 0;
          ch.carryVelY[0] = 0;
          ch.velX[0] = 0;
          ch.velY[0] = 0;
        }

        const mat = ch.mat;
        const damp = Math.exp(-mat.airDamping * dt);
        const gStepY = this.gravity * mat.gravityScale * dt;
        const carryFactor = 1.0 - mat.worldInertia;
        const startI = ch.pinRoot ? 1 : 0;

        for (let i = startI; i < ch.nNodes; i++) {
          // Rigid parent carry with worldInertia lag
          const px = ch.prevX[i];
          const py = ch.prevY[i];
          const rp = transformPt(mDelta, px, py);
          const cdx = (rp.x - px) * carryFactor;
          const cdy = (rp.y - py) * carryFactor;
          const cx = px + cdx;
          const cy = py + cdy;
          const cvx = cdx / dt;
          const cvy = cdy / dt;
          ch.carriedX[i] = cx;
          ch.carriedY[i] = cy;
          ch.carryVelX[i] = cvx;
          ch.carryVelY[i] = cvy;

          let vx = ch.velX[i] * damp;
          let vy = ch.velY[i] * damp;

          // Local segment tangent & normal from start-of-substep geometry
          let sx, sy;
          if (i === 0) {
            sx = ch.prevX[1] - ch.prevX[0];
            sy = ch.prevY[1] - ch.prevY[0];
          } else if (i + 1 < ch.nNodes) {
            sx = ch.prevX[i + 1] - ch.prevX[i - 1];
            sy = ch.prevY[i + 1] - ch.prevY[i - 1];
          } else {
            sx = ch.prevX[i] - ch.prevX[i - 1];
            sy = ch.prevY[i] - ch.prevY[i - 1];
          }
          const segLen = Math.hypot(sx, sy);

          if (segLen > PHYS_EPS) {
            const tx = sx / segLen;
            const ty = sy / segLen;
            const nx = -ty;
            const ny = tx;

            const rAdd = mat.addedMass;
            const newFrac = rAdd / (1.0 + rAdd);

            const vWind = sampleWind(cx, cy, subTime, windState);
            let relX = vx + cvx - vWind.x;
            let relY = vy + cvy - vWind.y;

            // Added-mass normal reorientation (dissipative impulse reconciliation)
            if (ch.addFrac[i] > 0.0 && newFrac > 0.0) {
              const mismatch = (ch.addNx[i] - nx) * relX + (ch.addNy[i] - ny) * relY;
              relX += nx * (newFrac * mismatch);
              relY += ny * (newFrac * mismatch);
            }
            ch.addNx[i] = nx;
            ch.addNy[i] = ny;
            ch.addFrac[i] = newFrac;

            const vn = relX * nx + relY * ny;
            const vt = relX * tx + relY * ty;

            // Mass-accurate aerodynamic drag: force ~ barH * windCatch (NOT dry mass!)
            const aeroFactor = (ch.barH[i] * mat.windCatch) / ch.mass[i];
            const cLin = mat.linearDrag;
            const cQuad = mat.normalDrag;
            const ktRatio = mat.tangentDragRatio;

            const dragN = (aeroFactor * (cLin + cQuad * Math.abs(vn))) / (1.0 + rAdd);
            const dragT = aeroFactor * ktRatio * (cLin + cQuad * Math.abs(vt));

            const vnNew = vn / (1.0 + dragN * dt);
            const vtNew = vt / (1.0 + dragT * dt);

            let vWorldX = vWind.x + nx * vnNew + tx * vtNew;
            let vWorldY = vWind.y + ny * vnNew + ty * vtNew;

            // Gravity weighted by added-mass inverse inertia along normal
            vWorldX += addedRespX(nx, ny, newFrac, 0.0, gStepY);
            vWorldY += addedRespY(nx, ny, newFrac, 0.0, gStepY);

            vx = vWorldX - cvx;
            vy = vWorldY - cvy;
          } else {
            ch.addFrac[i] = 0.0;
            vy += gStepY;
          }

          // Velocity safety valve
          const spd = Math.hypot(vx, vy);
          if (spd > this.speedLimit) {
            const sc = this.speedLimit / spd;
            vx *= sc;
            vy *= sc;
          }

          ch.posX[i] = cx + vx * dt;
          ch.posY[i] = cy + vy * dt;
        }

        // Reset XPBD multipliers for this substep
        ch.lambdaLen.fill(0);
        ch.lambdaBend.fill(0);
        ch.lambdaLim.fill(0);
      }

      for (let w = 0; w < this.weftLinks.length; w++) {
        this.weftLinks[w].lambda = 0;
      }

      // 2) XPBD Constraint Loop (Distance -> Coupled Bending -> Angle Limits -> Sheet Weft)
      for (let iter = 0; iter < this.solverIters; iter++) {
        for (const ch of this.chains) {
          this._projectDistance(ch);
          this._projectCoupledBending(ch, dt);
          this._projectAngleLimits(ch, dt);
        }
        if (this.weftLinks.length > 0) {
          this._projectWeftLinks(dt);
        }
      }

      // Final exact inextensibility polish pass
      for (const ch of this.chains) {
        this._projectDistance(ch);
      }

      // 3) Velocity derivation & finiteness guard
      for (const ch of this.chains) {
        const startI = ch.pinRoot ? 1 : 0;
        for (let i = startI; i < ch.nNodes; i++) {
          let vx = (ch.posX[i] - ch.carriedX[i]) / dt;
          let vy = (ch.posY[i] - ch.carriedY[i]) / dt;
          if (!Number.isFinite(ch.posX[i]) || !Number.isFinite(ch.posY[i]) || !Number.isFinite(vx) || !Number.isFinite(vy)) {
            ch.posX[i] = ch.prevX[i];
            ch.posY[i] = ch.prevY[i];
            vx = 0;
            vy = 0;
          } else {
            const spd = Math.hypot(vx, vy);
            if (spd > this.speedLimit) {
              const sc = this.speedLimit / spd;
              vx *= sc;
              vy *= sc;
            }
          }
          ch.velX[i] = vx;
          ch.velY[i] = vy;
        }
      }
    }

    // Commit group matrices for next frame
    for (const [gid, m] of endMats.entries()) {
      this.prevGroupMatrices.set(gid, m);
    }
  }

  _mobility(ch, i, ax, ay, bx, by) {
    const w = ch.invMass[i];
    if (w <= 0) return 0;
    const f = ch.addFrac[i];
    if (f <= 0) return w * (ax * bx + ay * by);
    const rx = addedRespX(ch.addNx[i], ch.addNy[i], f, bx, by);
    const ry = addedRespY(ch.addNx[i], ch.addNy[i], f, bx, by);
    return w * (ax * rx + ay * ry);
  }

  _projectDistance(ch) {
    for (let j = 0; j < ch.nSeg; j++) {
      const dx = ch.posX[j + 1] - ch.posX[j];
      const dy = ch.posY[j + 1] - ch.posY[j];
      const len = Math.hypot(dx, dy);
      if (len <= PHYS_EPS) continue;
      const err = len - ch.baseLens[j];
      if (Math.abs(err) <= 1e-7) continue;

      const dirX = dx / len;
      const dirY = dy / len;
      const w0 = ch.invMass[j];
      const w1 = ch.invMass[j + 1];
      const mob0 = w0 > 0 ? this._mobility(ch, j, dirX, dirY, dirX, dirY) : 0;
      const mob1 = w1 > 0 ? this._mobility(ch, j + 1, dirX, dirY, dirX, dirY) : 0;
      const denom = mob0 + mob1;
      if (denom <= 1e-12) continue;

      const dl = -err / denom;
      if (w0 > 0) {
        const f0 = ch.addFrac[j];
        const rx = f0 > 0 ? addedRespX(ch.addNx[j], ch.addNy[j], f0, dirX, dirY) : dirX;
        const ry = f0 > 0 ? addedRespY(ch.addNx[j], ch.addNy[j], f0, dirX, dirY) : dirY;
        ch.posX[j] -= rx * (w0 * dl);
        ch.posY[j] -= ry * (w0 * dl);
      }
      if (w1 > 0) {
        const f1 = ch.addFrac[j + 1];
        const rx = f1 > 0 ? addedRespX(ch.addNx[j + 1], ch.addNy[j + 1], f1, dirX, dirY) : dirX;
        const ry = f1 > 0 ? addedRespY(ch.addNx[j + 1], ch.addNy[j + 1], f1, dirX, dirY) : dirY;
        ch.posX[j + 1] += rx * (w1 * dl);
        ch.posY[j + 1] += ry * (w1 * dl);
      }
    }
  }

  _projectCoupledBending(ch, dt) {
    const nSeg = ch.nSeg;
    if (nSeg < 1 || ch.mat.rootEI <= 1e-3) return;

    const gammaB = ch.betaK / dt;
    const scaleG = 1.0 + gammaB;
    const dt2 = dt * dt;

    const a0 = new Float64Array(nSeg);
    const a1 = new Float64Array(nSeg);
    const a2 = new Float64Array(nSeg);
    const rhs = new Float64Array(nSeg);
    const active = new Uint8Array(nSeg);
    const gpX = new Float64Array(nSeg);
    const gpY = new Float64Array(nSeg);
    const gmX = new Float64Array(nSeg);
    const gmY = new Float64Array(nSeg);
    const gnX = new Float64Array(nSeg);
    const gnY = new Float64Array(nSeg);

    // Joint 0: root hinge restoring toward parent-transformed restAngle[0]
    {
      const e0x = ch.posX[1] - ch.posX[0];
      const e0y = ch.posY[1] - ch.posY[0];
      const l0 = Math.hypot(e0x, e0y);
      const ei0 = ch.eiProfile[0];
      if (l0 > 1e-3 && ei0 > 0 && ch.invMass[1] > 0) {
        const restAng0 = ch.restAngles[0] + matRotRad(ch.lastGroupMat);
        const rel0 = wrapRad(Math.atan2(e0y, e0x) - restAng0);
        const gnx = -e0y / (l0 * l0);
        const gny = e0x / (l0 * l0);
        const mob0 = this._mobility(ch, 1, gnx, gny, gnx, gny);
        const tildeA0 = (0.5 * l0) / (ei0 * dt2);
        const dRel0 = gammaB > 1e-9 ? wrapRad(rel0 - ch.prevRel0) : 0.0;
        gnX[0] = gnx;
        gnY[0] = gny;
        a0[0] = scaleG * mob0 + tildeA0;
        rhs[0] = -rel0 - tildeA0 * ch.lambdaBend[0] - gammaB * dRel0;
        active[0] = 1;
      }
    }

    // Interior joints j = 1..nSeg-1
    for (let j = 1; j < nSeg; j++) {
      const eiJ = ch.eiProfile[j];
      if (eiJ <= 0) continue;
      const e0x = ch.posX[j] - ch.posX[j - 1];
      const e0y = ch.posY[j] - ch.posY[j - 1];
      const e1x = ch.posX[j + 1] - ch.posX[j];
      const e1y = ch.posY[j + 1] - ch.posY[j];
      const l0 = Math.hypot(e0x, e0y);
      const l1 = Math.hypot(e1x, e1y);
      if (l0 <= 1e-3 || l1 <= 1e-3) continue;

      const curTurn = wrapRad(Math.atan2(e1y, e1x) - Math.atan2(e0y, e0x));
      const dev = wrapRad(curTurn - ch.restTurns[j]);

      const px = -e0y / (l0 * l0);
      const py = e0x / (l0 * l0);
      const nx = -e1y / (l1 * l1);
      const ny = e1x / (l1 * l1);
      const mx = -(px + nx);
      const my = -(py + ny);

      const mob =
        this._mobility(ch, j - 1, px, py, px, py) +
        this._mobility(ch, j, mx, my, mx, my) +
        this._mobility(ch, j + 1, nx, ny, nx, ny);
      if (mob <= 1e-12) continue;

      const hBar = 0.5 * (l0 + l1);
      const tildeA = hBar / (eiJ * dt2);
      const dC =
        gammaB > 1e-9
          ? px * (ch.posX[j - 1] - ch.prevX[j - 1]) +
            py * (ch.posY[j - 1] - ch.prevY[j - 1]) +
            mx * (ch.posX[j] - ch.prevX[j]) +
            my * (ch.posY[j] - ch.prevY[j]) +
            nx * (ch.posX[j + 1] - ch.prevX[j + 1]) +
            ny * (ch.posY[j + 1] - ch.prevY[j + 1])
          : 0.0;

      gpX[j] = px;
      gpY[j] = py;
      gmX[j] = mx;
      gmY[j] = my;
      gnX[j] = nx;
      gnY[j] = ny;
      a0[j] = scaleG * mob + tildeA;
      rhs[j] = -dev - tildeA * ch.lambdaBend[j] - gammaB * dC;
      active[j] = 1;
    }

    // Off-diagonals for active coupled joints; put identity on inactive rows
    for (let j = 0; j < nSeg; j++) {
      if (!active[j]) {
        a0[j] = 1.0;
        rhs[j] = 0.0;
        continue;
      }
      if (j >= 1 && active[j - 1]) {
        const cJm1 = this._mobility(ch, j - 1, gmX[j - 1], gmY[j - 1], gpX[j], gpY[j]);
        const cJ = this._mobility(ch, j, gnX[j - 1], gnY[j - 1], gmX[j], gmY[j]);
        a1[j] = scaleG * (cJm1 + cJ);
      }
      if (j >= 2 && active[j - 2]) {
        a2[j] = scaleG * this._mobility(ch, j - 1, gnX[j - 2], gnY[j - 2], gpX[j], gpY[j]);
      }
    }

    const dlam = new Float64Array(nSeg);
    if (!solveSpdPentadiagonal(nSeg, a0, a1, a2, rhs, dlam)) return;

    const dxArr = new Float64Array(ch.nNodes);
    const dyArr = new Float64Array(ch.nNodes);
    for (let j = 0; j < nSeg; j++) {
      if (!active[j]) continue;
      const dl = dlam[j];
      ch.lambdaBend[j] += dl;
      if (j >= 1 && ch.invMass[j - 1] > 0) {
        const s = ch.invMass[j - 1] * dl;
        dxArr[j - 1] += gpX[j] * s;
        dyArr[j - 1] += gpY[j] * s;
      }
      if (ch.invMass[j] > 0) {
        const s = ch.invMass[j] * dl;
        dxArr[j] += gmX[j] * s;
        dyArr[j] += gmY[j] * s;
      }
      if (ch.invMass[j + 1] > 0) {
        const s = ch.invMass[j + 1] * dl;
        dxArr[j + 1] += gnX[j] * s;
        dyArr[j + 1] += gnY[j] * s;
      }
    }

    const startI = ch.pinRoot ? 1 : 0;
    for (let i = startI; i < ch.nNodes; i++) {
      const f = ch.addFrac[i];
      let sx = f > 0 ? addedRespX(ch.addNx[i], ch.addNy[i], f, dxArr[i], dyArr[i]) : dxArr[i];
      let sy = f > 0 ? addedRespY(ch.addNx[i], ch.addNy[i], f, dxArr[i], dyArr[i]) : dyArr[i];
      const adjLen =
        i === 0
          ? ch.baseLens[0]
          : i < nSeg
            ? Math.min(ch.baseLens[i - 1], ch.baseLens[i])
            : ch.baseLens[nSeg - 1];
      const maxStep = 0.42 * adjLen;
      const mag = Math.hypot(sx, sy);
      if (mag > maxStep) {
        const sc = maxStep / mag;
        sx *= sc;
        sy *= sc;
      }
      ch.posX[i] += sx;
      ch.posY[i] += sy;
    }
  }

  _projectAngleLimits(ch, dt) {
    const nSeg = ch.nSeg;
    if (nSeg < 1) return;
    const lim = ch.maxAngleRad;
    const ramp = Math.min(0.06, 0.2 * lim);
    const wdt = 180.0 * dt;
    const invWdt2 = 1.0 / (wdt * wdt);

    // Joint 0 relative to parent-rotated rest direction
    {
      const e0x = ch.posX[1] - ch.posX[0];
      const e0y = ch.posY[1] - ch.posY[0];
      const l0 = Math.hypot(e0x, e0y);
      if (l0 > PHYS_EPS) {
        const restAng0 = ch.restAngles[0] + matRotRad(ch.lastGroupMat);
        let rel0 = wrapRad(Math.atan2(e0y, e0x) - restAng0);
        const cLim = softAngleExcess(rel0, lim, ramp);
        if (Math.abs(cLim) > 1e-6) {
          const dl = (-cLim - invWdt2 * ch.lambdaLim[0]) / (1.0 + invWdt2);
          ch.lambdaLim[0] += dl;
          rel0 += dl;
          const targetAng = restAng0 + rel0;
          ch.posX[1] = ch.posX[0] + Math.cos(targetAng) * l0;
          ch.posY[1] = ch.posY[0] + Math.sin(targetAng) * l0;
        }
      }
    }

    // Interior joints j = 1..nSeg-1
    for (let j = 1; j < nSeg; j++) {
      const e0x = ch.posX[j] - ch.posX[j - 1];
      const e0y = ch.posY[j] - ch.posY[j - 1];
      const e1x = ch.posX[j + 1] - ch.posX[j];
      const e1y = ch.posY[j + 1] - ch.posY[j];
      const l0 = Math.hypot(e0x, e0y);
      const l1 = Math.hypot(e1x, e1y);
      if (l0 <= 1e-3 || l1 <= 1e-3) continue;

      const dev = wrapRad(wrapRad(Math.atan2(e1y, e1x) - Math.atan2(e0y, e0x)) - ch.restTurns[j]);
      const cLim = softAngleExcess(dev, lim, ramp);
      if (Math.abs(cLim) <= 1e-6) continue;

      const px = -e0y / (l0 * l0);
      const py = e0x / (l0 * l0);
      const nx = -e1y / (l1 * l1);
      const ny = e1x / (l1 * l1);
      const mx = -(px + nx);
      const my = -(py + ny);

      const denom =
        this._mobility(ch, j - 1, px, py, px, py) +
        this._mobility(ch, j, mx, my, mx, my) +
        this._mobility(ch, j + 1, nx, ny, nx, ny);
      if (denom <= 1e-12) continue;

      const tildeA = denom * invWdt2;
      const dl = (-cLim - tildeA * ch.lambdaLim[j]) / (denom + tildeA);
      ch.lambdaLim[j] += dl;

      const maxDp = 0.28 * Math.min(l0, l1);
      this._applyNodeGrad(ch, j - 1, px, py, dl, maxDp);
      this._applyNodeGrad(ch, j, mx, my, dl, maxDp);
      this._applyNodeGrad(ch, j + 1, nx, ny, dl, maxDp);
    }
  }

  _applyNodeGrad(ch, i, gx, gy, dl, maxDp) {
    const w = ch.invMass[i];
    if (w <= 0) return;
    const f = ch.addFrac[i];
    const rx = f > 0 ? addedRespX(ch.addNx[i], ch.addNy[i], f, gx, gy) : gx;
    const ry = f > 0 ? addedRespY(ch.addNx[i], ch.addNy[i], f, gx, gy) : gy;
    let dx = rx * (w * dl);
    let dy = ry * (w * dl);
    const mag = Math.hypot(dx, dy);
    if (mag > maxDp) {
      const sc = maxDp / mag;
      dx *= sc;
      dy *= sc;
    }
    ch.posX[i] += dx;
    ch.posY[i] += dy;
  }

  _projectWeftLinks(dt) {
    // Soft compliant fabric weft coupling + strict non-crossing lateral projection
    const omegaWeft = 26.0;
    const invWdt2 = 1.0 / (omegaWeft * dt * (omegaWeft * dt));

    for (let k = 0; k < this.weftLinks.length; k++) {
      const lk = this.weftLinks[k];
      const chA = lk.chainA;
      const chB = lk.chainB;
      const iA = lk.nodeA;
      const iB = lk.nodeB;
      const wA = chA.invMass[iA];
      const wB = chB.invMass[iB];
      const wSum = wA + wB;
      if (wSum <= 1e-12) continue;

      // 1) Non-crossing lateral order projection along rotated sheet axis
      const rot = matRotRad(chA.lastGroupMat);
      const cR = Math.cos(rot);
      const sR = Math.sin(rot);
      const lx = lk.latX * cR - lk.latY * sR;
      const ly = lk.latX * sR + lk.latY * cR;

      let dx = chB.posX[iB] - chA.posX[iA];
      let dy = chB.posY[iB] - chA.posY[iA];
      const latProj = dx * lx + dy * ly;
      if (latProj < lk.minLat) {
        const push = lk.minLat - latProj;
        const pA = push * (wA / wSum);
        const pB = push * (wB / wSum);
        chA.posX[iA] -= lx * pA;
        chA.posY[iA] -= ly * pA;
        chB.posX[iB] += lx * pB;
        chB.posY[iB] += ly * pB;
        dx = chB.posX[iB] - chA.posX[iA];
        dy = chB.posY[iB] - chA.posY[iA];
      }

      // 2) Compliant weft distance spring (holds cohesive sheet width without locking sway)
      const dist = Math.hypot(dx, dy);
      if (dist <= PHYS_EPS) continue;
      let err = 0.0;
      if (dist > lk.maxDist) {
        err = dist - lk.maxDist;
      } else if (dist < lk.minDist) {
        err = dist - lk.minDist;
      } else {
        // Very gentle cohesive bias toward rest distance
        err = 0.18 * (dist - lk.restDist);
      }
      if (Math.abs(err) <= 1e-5) continue;

      const tildeA = wSum * invWdt2;
      const dl = (-err - tildeA * lk.lambda) / (wSum + tildeA);
      lk.lambda += dl;

      const ux = dx / dist;
      const uy = dy / dist;
      chA.posX[iA] -= ux * (wA * dl);
      chA.posY[iA] -= uy * (wA * dl);
      chB.posX[iB] += ux * (wB * dl);
      chB.posY[iB] += uy * (wB * dl);
    }
  }

  /**
   * Return quantitative per-chain metrics for QA, telemetry, and tests.
   */
  getMetrics(groupMatrices = null) {
    return this.chains.map((ch) => {
      const m = groupMatrices ? this._getMat(groupMatrices, ch.group) : ch.lastGroupMat;
      const groupRot = matRotRad(m);
      const restRoot = transformPt(m, ch.restPts[0].x, ch.restPts[0].y);
      const restTip = transformPt(m, ch.restPts[ch.nNodes - 1].x, ch.restPts[ch.nNodes - 1].y);

      const rootDriftPx = Math.hypot(ch.posX[0] - restRoot.x, ch.posY[0] - restRoot.y);
      const tipDispPx = Math.hypot(
        ch.posX[ch.nNodes - 1] - restTip.x,
        ch.posY[ch.nNodes - 1] - restTip.y
      );

      let finite = true;
      for (let i = 0; i < ch.nNodes; i++) {
        if (
          !Number.isFinite(ch.posX[i]) ||
          !Number.isFinite(ch.posY[i]) ||
          !Number.isFinite(ch.velX[i]) ||
          !Number.isFinite(ch.velY[i])
        ) {
          finite = false;
          break;
        }
      }

      let sumAngleDeg = 0.0;
      let lastAngleDeg = 0.0;
      let maxSegErr = 0.0;
      for (let j = 0; j < ch.nSeg; j++) {
        const dx = ch.posX[j + 1] - ch.posX[j];
        const dy = ch.posY[j + 1] - ch.posY[j];
        const len = Math.hypot(dx, dy);
        const errRatio = Math.abs(len - ch.baseLens[j]) / ch.baseLens[j];
        if (errRatio > maxSegErr) maxSegErr = errRatio;
        const curAng = Math.atan2(dy, dx);
        const restAng = ch.restAngles[j] + groupRot;
        const deg = Math.abs((wrapRad(curAng - restAng) * 180.0) / Math.PI);
        sumAngleDeg += deg;
        if (j === ch.nSeg - 1) lastAngleDeg = deg;
      }

      const meanAngleDeg = ch.nSeg > 0 ? sumAngleDeg / ch.nSeg : 0.0;
      return {
        id: ch.id,
        partId: ch.partId,
        group: ch.group,
        sheetGroup: ch.sheetGroup,
        material: ch.mat.id,
        mass: ch.mat.mass,
        rootDriftPx,
        tipDispPx,
        tipX: ch.posX[ch.nNodes - 1],
        tipY: ch.posY[ch.nNodes - 1],
        totalLen: ch.totalLen,
        meanAngleDeg,
        tipAngleDeg: lastAngleDeg,
        finite,
        maxSegmentErrorRatio: maxSegErr,
      };
    });
  }
}

function softAngleExcess(angle, limit, ramp) {
  if (angle > limit - ramp) {
    const ex = angle - (limit - ramp);
    return ex < ramp ? (0.5 * ex * ex) / ramp : ex - 0.5 * ramp;
  }
  if (angle < -limit + ramp) {
    const ex = -limit + ramp - angle;
    return -(ex < ramp ? (0.5 * ex * ex) / ramp : ex - 0.5 * ramp);
  }
  return 0.0;
}
