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
 if(stage==='05-antes' && ['assets/reading-catalogue.css','assets/reading-catalogue.js'].includes(rel)){
  const ext=path.extname(rel);res.writeHead(200,{'Content-Type':types[ext]});res.end(fs.readFileSync(path.join(root,'.local/pulido-05-antes'+ext)));return;
 }
 if(stage==='01-antes' && rel==='assets/reading-catalogue.css'){
  res.writeHead(200,{'Content-Type':'text/css'});res.end(fs.readFileSync(path.join(root,'.local/pulido-antes.css')));return;
 }
 if(stage==='04-antes' && rel==='assets/reading-catalogue.css'){
  res.writeHead(200,{'Content-Type':'text/css'});res.end(fs.readFileSync(path.join(root,'.local/pulido-04-antes.css')));return;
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
   await page.emulateMedia({reducedMotion:'reduce'});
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
   assert.equal(await page.locator('[data-related-carousel]').count(),0,'Carrusel en catálogo');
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
   if(stage.startsWith('03-')){
    await page.locator('[data-filter="q"]').fill('Pago');
    await page.locator('.catalogue-chip').first().waitFor({state:'visible'});
    const helpers=await import(require('node:url').pathToFileURL(path.join(root,'qa/lib/catalogue-panel.mjs')).href);
    const box=page.locator('.catalogue-refine input[type="checkbox"]').first();
    await helpers.revealFilter(page,'.catalogue-refine input[type="checkbox"]');
    await box.check();await helpers.closeFilters(page);
    const active=page.locator('[data-catalogue-view][aria-current="true"]');await active.focus();await page.keyboard.press('Tab');await page.keyboard.press('Shift+Tab');
    metrics.colors=await page.evaluate(()=>{
     const style=s=>{const e=document.querySelector(s);const c=getComputedStyle(e);return {color:c.color,background:c.backgroundColor,border:c.borderColor,outline:c.outlineColor,outlineWidth:c.outlineWidth,focusVisible:e.matches(':focus-visible')};};
     return {active:style('[data-catalogue-view][aria-current="true"]'),chip:style('.catalogue-chip'),missing:style('.catalogue-format.is-missing strong'),checkbox:getComputedStyle(document.querySelector('.catalogue-refine input:checked')).accentColor};
    });
    const luminance=color=>{
     const rgb=color.match(/[\d.]+/g).slice(0,3).map(Number).map(x=>{x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;});return rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722;
    };
    const ratio=(a,b)=>{const [lo,hi]=[luminance(a),luminance(b)].sort((a,b)=>a-b);return (hi+.05)/(lo+.05);};
    metrics.contrast={active:ratio(metrics.colors.active.color,metrics.colors.active.background),chip:ratio(metrics.colors.chip.color,metrics.colors.chip.background),missing:ratio(metrics.colors.missing.color,'rgb(255,255,255)'),checkbox:ratio(metrics.colors.checkbox,'rgb(255,255,255)')};
    if(stage.endsWith('despues')){
     for(const [name,value] of Object.entries(metrics.contrast))assert(value>=4.5,`Contraste ${name}: ${value}`);
     assert(metrics.colors.active.focusVisible);assert(parseFloat(metrics.colors.active.outlineWidth)>=2);
     assert.equal(metrics.colors.active.outline,metrics.colors.checkbox,'Foco sin azul del sitio');
    }
    await page.screenshot({path:path.join(out,`interaccion-${width}.png`)});
   }
   if(stage.startsWith('04-')){
    metrics.buttons=await page.locator('[data-title^="Cada noche te escribo"] .catalogue-card__actions a').evaluateAll(es=>es.map(e=>{const s=getComputedStyle(e);const r=e.getBoundingClientRect();return {text:e.textContent.trim(),height:r.height,radius:s.borderRadius,color:s.color,background:s.backgroundColor,border:s.borderColor,href:e.getAttribute('href'),rel:e.rel,target:e.target};}));
    if(stage.endsWith('despues')){
     for(const button of metrics.buttons){assert(button.height>=(width===390?44:40));assert.equal(button.radius,'6px');assert.equal(button.target,'_blank');}
     assert(metrics.buttons[1].rel.includes('sponsored'));
     const popupPromise=browser.waitForEvent('page');await page.locator('[data-title^="Cada noche te escribo"] .catalogue-card__ficha').click();
     const popup=await popupPromise;await popup.waitForLoadState('domcontentloaded');assert(popup.url().includes('/recomendaciones/libros/cada-noche-te-escribo'));await popup.close();
    }
    const manifest=JSON.parse(fs.readFileSync(path.join(preview,'manifest.json')));
    await page.goto('http://127.0.0.1:4177'+manifest.detail,{waitUntil:'networkidle'});
    await page.screenshot({path:path.join(out,`ficha-${width}.png`)});
   }
   if(stage.startsWith('05-')){
    const manifest=JSON.parse(fs.readFileSync(path.join(preview,'manifest.json')));
    await page.goto('http://127.0.0.1:4177'+manifest.detail,{waitUntil:'networkidle'});
    const section=page.locator('.catalogue-related');const list=section.locator('ul');
    await section.scrollIntoViewIfNeeded();
    metrics.related=await section.locator('li>a:not(.catalogue-related__cover)').evaluateAll(es=>es.map(e=>({title:e.textContent,href:e.getAttribute('href')})));
    assert.equal(metrics.related.length,6);
    await section.screenshot({path:path.join(out,`relacionados-${width}.png`)});
    if(stage.endsWith('despues')){
     const next=page.getByRole('button',{name:'Ver libros relacionados siguientes',exact:true});const previous=page.getByRole('button',{name:'Ver libros relacionados anteriores',exact:true});
     assert(await previous.isDisabled());await next.click();await page.waitForFunction(()=>document.querySelector('#related-books-list').scrollLeft>0);
     await list.focus();await page.keyboard.press('End');await page.waitForFunction(()=>{const e=document.querySelector('#related-books-list');return e.scrollLeft+e.clientWidth>=e.scrollWidth-2;});
     assert(await next.isDisabled());await page.keyboard.press('Home');await page.waitForFunction(()=>document.querySelector('#related-books-list').scrollLeft<2);
     await page.keyboard.press('ArrowRight');await page.waitForFunction(()=>document.querySelector('#related-books-list').scrollLeft>0);
     assert.equal(await list.evaluate(e=>getComputedStyle(e).scrollSnapType),'x mandatory');
     const nojs=await browser.newPage();await nojs.setViewportSize({width,height:1000});const session=await browser.newCDPSession(nojs);await session.send('Emulation.setScriptExecutionDisabled',{value:true});
     await nojs.goto('http://127.0.0.1:4177'+manifest.detail,{waitUntil:'networkidle'});
     const nativeList=nojs.locator('.catalogue-related ul');await nativeList.scrollIntoViewIfNeeded();
     assert.equal(await nativeList.locator('li>a:not(.catalogue-related__cover)').count(),6);assert(await nojs.locator('[data-related-controls]').isHidden());
     await nativeList.hover();await nojs.mouse.wheel(700,0);await nojs.waitForTimeout(600);
     const nativeScroll=await nativeList.evaluate(e=>({left:e.scrollLeft,width:e.clientWidth,total:e.scrollWidth}));
     assert(nativeScroll.left>0,`Scroll nativo sin JS: ${JSON.stringify(nativeScroll)}`);
     await nojs.locator('.catalogue-related').screenshot({path:path.join(out,`relacionados-sin-js-${width}.png`)});
     metrics.relatedNoJs=true;await nojs.close();
    }
   }
   results.viewports.push({width,...metrics});await page.close();
  }
  assert.equal(results.errors.length,0);
  console.log(JSON.stringify({stage,viewports:results.viewports.map(({caseCards,...v})=>v),errors:results.errors}));
 }catch(e){results.failure=e.stack;throw e;}
 finally{fs.writeFileSync(path.join(out,'resultados.json'),JSON.stringify(results,null,2));await browser?.close();await new Promise(r=>server.close(r));}
})().catch(e=>{console.error(e);process.exitCode=1;});
