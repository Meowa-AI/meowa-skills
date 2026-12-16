/**
 * Live2D 混合分层门禁的浏览器驱动：只负责截图与采样运行态物理指标，判定全部在 check_rig.py 里完成。
 *
 *   node scripts/qa/render_frames.mjs --dir <交付目录> --out <qa/render> --states <states.json>
 *
 * 输出（画布 1:1、透明背景 PNG + runtime.json）：
 *   frames/<name>.png          preview.html 经 window.live2d.pose(state) 冻结后的整图
 *   frames/<name>__<tag>.png   同一帧仅显示 states.json 中 only 指定的部件子集
 *   runtime.json               { errors, hasApi, range, partIds, states, physicsByState }
 *
 * 浏览器查找顺序：$CATGEN_CHROME → /usr/local/bin/chromium-task → 本机 Chrome（channel 'chrome'）。
 */
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const arg = (k) => {
  const i = process.argv.indexOf(k);
  return i > 0 ? process.argv[i + 1] : undefined;
};
const pwEntry = arg('--playwright');
const { chromium } = await import(pwEntry ? pathToFileURL(path.resolve(pwEntry)).href : 'playwright-core');
const dir = path.resolve(arg('--dir'));
const out = path.resolve(arg('--out'));
const plan = JSON.parse(fs.readFileSync(arg('--states'), 'utf8'));
const [W, H] = plan.canvas;
const clip = { x: 0, y: 0, width: W, height: H };

async function launch() {
  const args = ['--disable-gpu', '--hide-scrollbars'];
  const found = [process.env.CATGEN_CHROME, '/usr/local/bin/chromium-task'].filter(
    (p) => p && fs.existsSync(p)
  );
  if (found.length) {
    return chromium.launch({ executablePath: found[0], headless: true, args });
  }
  return chromium.launch({ channel: 'chrome', headless: true, args });
}

const browser = await launch();
try {
  const framesDir = path.join(out, 'frames');
  fs.mkdirSync(framesDir, { recursive: true });

  const page = await browser.newPage({
    viewport: { width: W, height: H },
    deviceScaleFactor: 1,
  });

  const errors = [];
  const isAllowedOfflineUrl = (u) =>
    typeof u === 'string' &&
    (u.startsWith('file:') || u.startsWith('data:') || u.startsWith('blob:') || u === 'about:blank');
  await page.route('**/*', (route) => {
    const url = route.request().url();
    if (isAllowedOfflineUrl(url)) return route.continue();
    errors.push(`external request blocked: ${url}`);
    return route.abort('blockedbyclient');
  });
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(`console: ${m.text()}`);
  });
  page.on('request', (r) => {
    const url = r.url();
    if (!isAllowedOfflineUrl(url)) errors.push(`external request: ${url}`);
  });
  page.on('requestfailed', (r) => errors.push(`requestfailed: ${r.url()}`));

  await page.goto(pathToFileURL(path.join(dir, 'preview.html')).href, { waitUntil: 'load' });

  // 等待 window.live2d.ready（含全部 PNG 预加载与 LBS 网格构建）
  const readyState = await page.evaluate(async () => {
    const api = window.live2d;
    if (!api) return { ready: false, reason: 'window.live2d missing' };
    if (api.ready && typeof api.ready.then === 'function') {
      await Promise.race([
        api.ready,
        new Promise((_, reject) => setTimeout(() => reject(new Error('window.live2d.ready timeout')), 15000)),
      ]);
    }
    return { ready: true };
  }).catch((e) => {
    errors.push(`ready: ${e.message}`);
    return { ready: false };
  });

  // 自动播放一段时长，捕获运行时 / rAF 报错
  await page.waitForTimeout(plan.autoplayMs ?? 3500);

  const info = await page.evaluate(() => {
    const api = window.live2d;
    const hasApi = Boolean(
      api &&
        typeof api.stop === 'function' &&
        typeof api.pose === 'function' &&
        typeof api.setVisibleParts === 'function' &&
        typeof api.enterCaptureMode === 'function' &&
        typeof api.getPhysicsState === 'function'
    );
    if (hasApi) {
      api.stop();
      api.enterCaptureMode();
    }
    return {
      hasApi,
      range: api && api.range ? api.range : null,
      partIds: Array.isArray(api?.partIds) ? api.partIds : [],
    };
  });

  const physicsByState = {};

  if (readyState.ready && info.hasApi) {
    const validRange = (r) =>
      Array.isArray(r) && r.length === 2 && r.every(Number.isFinite) && r[0] < r[1];

    for (const st of plan.states) {
      const [axis, end] = st.fromRange ?? [];
      if (axis && info.range && validRange(info.range[axis])) {
        st.state[axis] = info.range[axis][end];
      }

      const physState = await page.evaluate(async (s) => {
        window.live2d.setVisibleParts(null);
        window.live2d.pose(s);
        await new Promise((r) => requestAnimationFrame(() => r()));
        return window.live2d.getPhysicsState();
      }, st.state);

      physicsByState[st.name] = physState;
      await page.screenshot({
        path: path.join(framesDir, `${st.name}.png`),
        omitBackground: true,
        clip,
      });

      const onlyEntries = Object.entries(st.only ?? {});
      if (onlyEntries.length > 0) {
        for (const [tag, ids] of onlyEntries) {
          await page.evaluate(async (keep) => {
            window.live2d.setVisibleParts(keep);
            await new Promise((r) => requestAnimationFrame(() => r()));
          }, ids);
          await page.screenshot({
            path: path.join(framesDir, `${st.name}__${tag}.png`),
            omitBackground: true,
            clip,
          });
        }
        await page.evaluate(async () => {
          window.live2d.setVisibleParts(null);
          await new Promise((r) => requestAnimationFrame(() => r()));
        });
      }
    }
  }

  fs.writeFileSync(
    path.join(out, 'runtime.json'),
    JSON.stringify(
      {
        errors,
        hasApi: info.hasApi,
        range: info.range,
        partIds: info.partIds,
        states: plan.states,
        physicsByState,
      },
      null,
      2
    )
  );
} finally {
  await browser.close();
}
