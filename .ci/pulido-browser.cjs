const {chromium}=require('../../../node_modules/playwright');
const fs=require('node:fs');
const path=require('node:path');
const http=require('node:http');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const preview=path.join(root,'.local/pulido-preview');
const main=path.resolve(root,'../..');
const stage=process.argv[2]||'01-antes';
const out=path.join(root,'.ci/pulido-capturas',stage);
fs.mkdirSync(out,{recursive:true});
const types={'.html':'text/html; charset=utf-8','.css':'text/css','.js':'text/javascript','.json':'application/json','.svg':'image/svg+xml','.woff2':'font/woff2','.jpg':'image/jpeg','.webp':'image/webp','.png':'image/png','.avif':'image/avif'};
const server=http.createServer((req,res)=>{
 let rel=decodeURIComponent(new URL(req.url,'http://localhost').pathname).replace(/^\//,'');
 if(stage==='01-antes' && rel==='assets/reading-catalogue.css'){
  res.writeHead(200,{'Content-Type':'text/css'});res.end(fs.readFileSync(path.join(root,'.local/pulido-antes.css')));return;
 }
 if(!path.extname(rel))rel=rel.replace(/\/$/,'')+'/index.html';
 for(const base of [preview,root,main]){
  const file=path.resolve(base,rel);
  if(file.startsWith(base+path.sep)&&fs.existsSync(file)&&fs.statSync(file).isFile()){
   res.writeHead(200,{'Content-Type':types[path.extname(file)]||'application/octet-stream','Cache-Control':'no-store'});fs.createReadStream(file).pipe(res);return;
  }
 }
 res.writeHead(404);res.end('Not found');
});
const results={stage,viewports:[],errors:[]};
(async()=>{
 let browser;
 await new Promise(resolve=>server.listen(4177,'127.0.0.1',resolve));
 try{
  browser=await chromium.launchPersistentContext(path.join(root,'.local/pulido-edge'),{
   executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,
   args:['--disable-extensions','--remote-debugging-port=9277']
  });
  await browser.addInitScript(()=>{
   localStorage.setItem('nl-popup-ts',String(Date.now()));
   window.__perf={lcp:0,cls:0};
   new PerformanceObserver(l=>{for(const e of l.getEntries())window.__perf.lcp=e.startTime;}).observe({type:'largest-contentful-paint',buffered:true});
   new PerformanceObserver(l=>{for(const e of l.getEntries())if(!e.hadRecentInput)window.__perf.cls+=e.value;}).observe({type:'layout-shift',buffered:true});
  });
  for(const width of [1440,390]){
   const page=await browser.newPage();await page.setViewportSize({width,height:1000});
   page.on('pageerror',e=>results.errors.push(e.message));
   const response=await page.goto('http://127.0.0.1:4177/recomendaciones/',{waitUntil:'networkidle'});
   await page.screenshot({path:path.join(out,`catalogo-${width}.png`)});
   const metrics=await page.evaluate(()=>({...window.__perf,overflow:document.documentElement.scrollWidth>innerWidth,h1:document.querySelector('h1')?.textContent,cards:document.querySelectorAll('[data-card="libro"]').length}));
   metrics.htmlBytes=(await response.body()).length;
   metrics.seo=await page.evaluate(()=>({title:document.title,h1:document.querySelector('h1')?.textContent,description:document.querySelector('meta[name="description"]')?.content,canonical:document.querySelector('link[rel="canonical"]')?.href}));
   if(stage.startsWith('02-')&&stage.endsWith('despues')){
    metrics.toolbar=await page.evaluate(()=>{
     const nav=document.querySelector('[data-catalogue-views]');const r=nav.getBoundingClientRect();const count=document.querySelector('[data-catalogue-count]').getBoundingClientRect();const sort=document.querySelector('.catalogue-sort').getBoundingClientRect();
     return {inside:nav.parentElement.classList.contains('catalogue-results-head'),width:r.width,overflow:nav.scrollWidth-nav.clientWidth,top:r.top,countTop:count.top,sortTop:sort.top,heights:[...nav.children].map(a=>a.getBoundingClientRect().height),hrefs:[...nav.children].map(a=>a.getAttribute('href'))};
    });
    assert(metrics.toolbar.inside);assert(metrics.toolbar.overflow<2);assert(metrics.toolbar.heights.every(h=>h>=44));
    if(width===1440)assert(Math.abs(metrics.toolbar.countTop-metrics.toolbar.sortTop)<20,'Orden fuera de la barra');
   }
   assert.equal(metrics.overflow,false,`Desbordamiento a ${width}`);
   await page.goto('http://127.0.0.1:4177/casos/',{waitUntil:'networkidle'});
   const cards=page.locator('[data-card="libro"]');
   if(stage.startsWith('02-')&&stage.endsWith('despues')){
    for(const view of ['proximos','todos','novedades','publicados']){
     const link=page.locator(`[data-catalogue-view="${view}"]`);await link.focus();await page.keyboard.press('Enter');
     await page.waitForFunction(v=>document.querySelector(`[data-catalogue-view="${v}"]`)?.getAttribute('aria-current')==='true',view);
    }
   }
   for(const [name,title] of [['ultimo-pago','El Último Pago'],['cada-noche','Cada noche te escribo']]){
    await page.locator(`[data-card="libro"][data-title^="${title}"]`).screenshot({path:path.join(out,`${name}-${width}.png`)});
   }
   metrics.caseCards=await cards.evaluateAll(els=>els.map(el=>{
    const r=el.getBoundingClientRect();const cover=el.querySelector('.catalogue-card__cover').getBoundingClientRect();
    const formats=el.querySelector('.catalogue-formats--card').getBoundingClientRect();
    const actions=el.querySelector('.catalogue-card__actions').getBoundingClientRect();
    return {title:el.dataset.title,top:r.top,bottom:r.bottom,coverHeight:cover.height,formatsTop:formats.top,actionsBottom:actions.bottom,gapBelow:r.bottom-actions.bottom,rows:[...el.querySelectorAll('.catalogue-format')].map(e=>({label:e.firstElementChild.textContent,height:e.getBoundingClientRect().height})),sponsored:[...el.querySelectorAll('a[href*="amazon"]')].every(a=>a.rel.includes('sponsored'))};
   }));
   if(stage.endsWith('despues')){
    for(const c of metrics.caseCards){
     assert.equal(c.rows.length,4);assert(c.sponsored);
     assert(c.gapBelow<16,`Hueco bajo ${c.title}: ${c.gapBelow}`);
     assert(Math.max(...c.rows.map(r=>r.height))-Math.min(...c.rows.map(r=>r.height))<1);
    }
    if(width===1440){
     const row=metrics.caseCards.filter(c=>Math.abs(c.top-metrics.caseCards[0].top)<1);
     assert(Math.max(...row.map(c=>c.formatsTop))-Math.min(...row.map(c=>c.formatsTop))<1,'Pies no alineados');
    }
   }
   results.viewports.push({width,...metrics});await page.close();
  }
  assert.equal(results.errors.length,0);
  console.log(JSON.stringify({stage,viewports:results.viewports.map(({caseCards,...v})=>v),errors:results.errors}));
 }catch(e){results.failure=e.stack;throw e;}
 finally{fs.writeFileSync(path.join(out,'resultados.json'),JSON.stringify(results,null,2));await browser?.close();await new Promise(r=>server.close(r));}
})().catch(e=>{console.error(e);process.exitCode=1;});
