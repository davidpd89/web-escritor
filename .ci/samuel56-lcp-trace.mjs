import { chromium } from 'file:///C:/GIT/web-escritor/node_modules/playwright/index.mjs';
const b = await chromium.launch({ args:['--disable-extensions'] });
try {
  const c = await b.newContext({ viewport:{width:412,height:823}, deviceScaleFactor:2, isMobile:true, userAgent:'Mozilla/5.0 (Linux; Android 11; moto g power) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36' });
  const p = await c.newPage();
  const cdp = await c.newCDPSession(p);
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions',{offline:false,latency:150,downloadThroughput:1.6*1024*1024/8,uploadThroughput:750*1024/8});
  await cdp.send('Emulation.setCPUThrottlingRate',{rate:4});
  await p.addInitScript(()=>{window.__l=[];new PerformanceObserver(l=>{for(const e of l.getEntries())window.__l.push([Math.round(e.startTime),e.element&&(e.element.tagName+'.'+e.element.className),(e.url||'').slice(-50),e.size])}).observe({type:'largest-contentful-paint',buffered:true});});
  for (const u of process.argv.slice(2)) {
    await p.goto('https://davidportodiaz.com'+u,{waitUntil:'load'}); await p.waitForTimeout(15000);
    console.log(u, JSON.stringify(await p.evaluate(()=>window.__l)));
  }
} finally { await b.close(); }
