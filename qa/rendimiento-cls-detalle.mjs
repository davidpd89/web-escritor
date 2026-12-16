import { chromium } from 'playwright';

// Detalle de los layout-shift de una pagina en movil 390x844, CPU x4, 4G: momento, elemento, rectangulos antes/despues.
// Uso: PERF_BASE=https://davidportodiaz.com node qa/rendimiento-cls-detalle.mjs /recomendaciones/editoriales/ [scroll]
const BASE = (process.env.PERF_BASE || 'https://davidportodiaz.com').replace(/\/$/, '');
const route = process.argv[2] || '/';
const scroll = process.argv[3] === 'scroll';
const browser = await chromium.launch();
try {
  for (let run = 0; run < Number(process.env.PERF_RUNS || 3); run += 1) {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true });
    const page = await context.newPage();
    const cdp = await context.newCDPSession(page);
    await cdp.send('Network.enable');
    await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 150, downloadThroughput: (1.6 * 1024 * 1024) / 8, uploadThroughput: (750 * 1024) / 8 });
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
    await page.addInitScript(() => {
      window.__shifts = [];
      new PerformanceObserver((l) => {
        for (const e of l.getEntries()) {
          if (e.hadRecentInput) continue;
          window.__shifts.push({
            v: +e.value.toFixed(4), t: Math.round(e.startTime), scrollY: Math.round(scrollY),
            src: (e.sources || []).slice(0, 3).map((s) => ({
              n: `${s.node ? s.node.nodeName.toLowerCase() : '?'}${s.node && s.node.className ? '.' + String(s.node.className).split(' ').join('.') : ''}`,
              from: [s.previousRect.x, s.previousRect.y, s.previousRect.width, s.previousRect.height].map(Math.round),
              to: [s.currentRect.x, s.currentRect.y, s.currentRect.width, s.currentRect.height].map(Math.round),
            })),
          });
        }
      }).observe({ type: 'layout-shift', buffered: true });
    });
    await page.goto(BASE + route, { waitUntil: 'load', timeout: 90000 });
    await page.waitForTimeout(3000);
    if (scroll) { await page.mouse.wheel(0, 3000); await page.waitForTimeout(2000); }
    console.log(`run ${run}`, JSON.stringify(await page.evaluate(() => window.__shifts), null, 0));
    await context.close();
  }
} finally {
  await browser.close();
}
