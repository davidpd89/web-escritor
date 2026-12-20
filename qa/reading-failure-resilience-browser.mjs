// Optional market transport must never reset a reader's work or hide books.
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import fs from 'node:fs/promises';
import {execFileSync} from 'node:child_process';
import {readCatalogue, cataloguePageSize} from './lib/reading-catalogue.mjs';
const PAGE_SIZE = cataloguePageSize();

const origin=(process.env.QA_BASE_URL||'http://127.0.0.1:4175').replace(/\/$/,'');
const out=process.env.QA_ARTIFACT_DIR||'.ci/reading-resilience';
const catalogue=readCatalogue();
const books=catalogue.libros.filter(b=>b.estado==='publicado');
const staticIds=new Set([...((await fs.readFile('recomendaciones/index.html','utf8')).matchAll(/data-book-id="([^"]+)"/g))].map(m=>m[1]));
const selected=books.find(b=>b.isbn13&&staticIds.has(b.id));
assert(selected,'The real catalogue must contain an ISBN to exercise search.');
const outside=books.find(b=>b.isbn13&&!staticIds.has(b.id));
const sha=execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim();
await fs.mkdir(out,{recursive:true});
const browser=await chromium.launch({headless:true,...(process.env.QA_CHROMIUM_EXECUTABLE_PATH?{executablePath:process.env.QA_CHROMIUM_EXECUTABLE_PATH}:{})});
const results=[];
const visible=page=>page.locator('[data-catalogue-book]:visible').evaluateAll(es=>es.map(e=>e.dataset.bookId));
// En móvil (≤900 px) los filtros se pliegan tras «Filtros» (#1004): abrirlos como haría el lector.
const openFilters=async page=>{const toggle=page.locator('[data-catalogue-refine-toggle]');if(await toggle.isVisible()&&await toggle.getAttribute('aria-expanded')==='false')await toggle.click();
  // Desde #2134 precio, páginas y fechas van en secciones plegables del panel lateral (también en escritorio).
  await page.locator('details[data-panel-section]').evaluateAll(sections=>sections.forEach(d=>{d.open=true;}));};

async function runCase(width,mode){
  const context=await browser.newContext({viewport:{width,height:900},reducedMotion:'reduce'});
  // Exercise first-party code only: no dependence on analytics availability.
  await context.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
  await context.addInitScript(()=>{
    sessionStorage.setItem('dp-intro-seen','1');
    localStorage.setItem('nl-popup-ts',String(Date.now()));
  });
  const page=await context.newPage(),errors=[];
  page.setDefaultTimeout(8000);
  page.setDefaultNavigationTimeout(20000);
  page.on('pageerror',e=>errors.push(e.message));
  let intercepted=0,release;
  const gate=new Promise(resolve=>release=resolve);
  let handled;
  const done=new Promise(resolve=>handled=resolve);
  const result={width,mode,status:'pass',release:sha};
  try{
    if(mode==='script-unavailable'){
      await context.route('**/assets/reading-catalogue.js*',async route=>{intercepted++;await route.abort();});
    }else{
      await context.route('**/assets/reading-market.json',async route=>{
        intercepted++;
        await gate;
        try{
          if(mode==='connection-failure')await route.abort('connectionfailed');
          else if(mode==='http-503')await route.fulfill({status:503,contentType:'text/plain',body:'Controlled service failure'});
          else if(mode==='malformed-json')await route.fulfill({contentType:'application/json',body:'{"schema_version":'});
          else if(mode==='wrong-shape')await route.fulfill({json:{schema_version:1,offers:null,ratings:{}}});
          else await route.fulfill({json:{schema_version:1,offers:[],ratings:[]}});
        }finally{handled();}
      });
    }
    const response=await page.goto(origin+'/recomendaciones/?utm_source=resilience-test',{waitUntil:'domcontentloaded'});
    assert.equal(response.status(),200,'Local catalogue response');
    if(mode==='script-unavailable'){
      await page.waitForLoadState('networkidle');
      assert(intercepted>0,'The intended script failure must actually be injected');
      assert.equal((await visible(page)).length,staticIds.size,'Every card in the static page remains available when JS delivery fails');
      assert(await page.locator('[data-catalogue-static-pagination]').isVisible(),'Static continuation stays available');
      assert(await page.locator('[data-catalogue-filters] fieldset').evaluate(n=>n.disabled),'Fallback fieldset must declare disabled');
      assert(await page.locator('[data-filter="q"]').isDisabled(),'Unavailable search must not pretend to work');
    }else{
      await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
      // Desde el índice paginado el DOM pinta una página; el catálogo completo se mide por el total y buscando fuera de ella.
      assert.equal(Number(await page.locator('[data-reading-catalogue]').getAttribute('data-catalogue-total')),books.length,'Enhanced search uses the complete real catalogue');
      assert.equal(await page.locator('[data-catalogue-book]').count(),Math.min(PAGE_SIZE,books.length),'Enhanced catalogue paints one page of cards');
      await page.waitForFunction(()=>document.querySelector('[data-filter="q"]'));
      if(outside){
        await page.locator('[data-filter="q"]').fill(outside.isbn13);
        await page.waitForFunction(id=>[...document.querySelectorAll('[data-catalogue-book]')].some(e=>e.dataset.bookId===id&&e.offsetParent),outside.id);
      }
      // The request remains pending until the user has changed both controls.
      await page.locator('[data-filter="q"]').fill(selected.isbn13);
      await page.locator('[data-filter="orden"]').selectOption('fecha_asc');
      assert.deepEqual(await visible(page),[selected.id],'Search works before market response arrives');
      const before=page.url();
      release();
      let timer;
      try{await Promise.race([done,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('The injected market response did not finish')),10000);})]);}
      finally{clearTimeout(timer);}
      await page.waitForLoadState('networkidle');
      assert.equal(intercepted,1,'The intended market request must actually be intercepted');
      assert.equal(await page.locator('[data-filter="q"]').inputValue(),selected.isbn13,'Market result must preserve user input');
      assert.equal(await page.locator('[data-filter="orden"]').inputValue(),'fecha_asc','Market result must preserve chosen order');
      assert.equal(page.url(),before,'Market result must preserve the shareable URL');
      assert.deepEqual(await visible(page),[selected.id],'Market failure must not reset or hide the result');
      assert.equal(await page.locator('[data-price-book]:visible').count(),0,'No fabricated price after failed or empty market response');
      const ratings = await page.locator('[data-rating-book]').evaluateAll(boxes => boxes.map(box => ({
        text: box.textContent.trim(),
        label: box.querySelector('a')?.getAttribute('aria-label'),
        fill: box.querySelector('.catalogue-stars')?.style.getPropertyValue('--rating')
      })));
      assert(ratings.every(r => !r.text || (r.text === 'Goodreads · ver opiniones' && !r.fill && !r.label)),'Without verified ratings only a neutral Goodreads link may appear, never a 0/5 score');
      assert.equal(await page.locator('[data-filter="valoracion"]').count(),0,'Sin filtro de valoración: la API no da notas');
      assert(await page.locator('[data-filter="precio_max"]').isEnabled(),'Static Amazon price filtering stays available without market data');
      const maximum = Math.ceil(Math.min(...(selected.formatos_compra||[]).map(o=>o.precio_centimos).filter(Boolean)) / 100);
      if (Number.isFinite(maximum)) {
        await openFilters(page);
        await page.locator('[data-filter="precio_max"]').fill(String(maximum));
        assert.deepEqual(await visible(page),[selected.id],'Static Amazon price works after market failure');
        await page.locator('[data-filter="precio_max"]').fill('0.01');
        assert.deepEqual(await visible(page),[],'Price filtering excludes editions above the limit');
        await page.locator('[data-filter="precio_max"]').fill('');
      }
      // Reload with the generated hash: the failure must not break shared links.
      await page.reload({waitUntil:'networkidle'});
      await page.waitForFunction(isbn=>document.querySelector('[data-filter="q"]')?.value===isbn,selected.isbn13);
      assert.deepEqual(await visible(page),[selected.id],'Shared search survives reload with failed market');
      assert.equal(await page.locator('[data-filter="orden"]').inputValue(),'fecha_asc','Shared ordering survives reload');
    }
    // Solo tarjetas visibles: filtrar con `has` las ~17.000 del catálogo completo superaba a veces los 8 s en 390 px.
    const card=page.locator('[data-catalogue-book]:not([hidden])').filter({has:page.locator(`a[href="/recomendaciones/libros/${selected.slug}/"]`)}).first();
    const amazon=card.locator('.catalogue-card__buy');
    assert.equal(await amazon.getAttribute('target'),'_blank','Purchase still opens another tab');
    assert.equal(new URL(await amazon.getAttribute('href')).searchParams.get('tag'),'davidporto-21','Purchase retains the affiliate tag');
    // Static price: only Amazon's (one of its formats), never the editorial PVP.
    const prices=(selected.formatos_compra||[]).map(o=>o.precio_centimos).filter(Boolean);
    if(prices.length){
      const text=(await card.locator('.catalogue-format:not(.is-missing)').allTextContents()).join(' ').replace(/\s/g,' ');
      assert(prices.some(c=>text.includes((c/100).toLocaleString('es-ES',{style:'currency',currency:'EUR'}).replace(/\s/g,' '))),'Static Amazon price remains available independently of market data');
    }
    assert.equal(new URL(page.url()).searchParams.get('utm_source'),'resilience-test','Source parameter survives interactions and reload');
    if(mode==='connection-failure'){
      await openFilters(page);
      await page.getByRole('button',{name:'Restablecer',exact:true}).click();
      await page.waitForFunction(([n,size])=>document.querySelectorAll('[data-catalogue-book]:not([hidden])').length===Math.min(size,n),[books.length,PAGE_SIZE]);
      assert.equal(new URL(page.url()).hash,'','Reset remains available after transport failure');
      // En móvil el cajón de filtros es modal y tapa la paginación: se cierra con «Aplicar filtros», como haría el lector.
      const toggle=page.locator('[data-catalogue-refine-toggle]');
      if(await toggle.isVisible()&&await toggle.getAttribute('aria-expanded')==='true')await page.locator('[data-catalogue-apply]').click();
      if(books.length>24){
        await page.locator('.catalogue-pagination a',{hasText:'Siguiente'}).click();
        assert.equal(new URLSearchParams(new URL(page.url()).hash.slice(1)).get('pagina'),'2','Pagination remains available after transport failure');
      }
    }
    assert.deepEqual(errors,[],'No uncaught first-party errors');
    result.visible=await visible(page);
  }catch(error){
    result.status='fail';result.error=error.stack||String(error);result.pageErrors=errors;
    result.url=page.url();result.visible=await visible(page).catch(()=>[]);
    await page.screenshot({path:`${out}/${width}-${mode}.png`,fullPage:true}).catch(()=>{});
  }finally{
    release();
    await context.close();
  }
  console.log(`${result.status.toUpperCase()} ${width} ${mode}${result.error?' '+result.error.split('\n')[0]:''}`);
  return result;
}

// Un caso que falla se repite una vez (como `retries: 1` de Playwright): si pasa a la segunda queda como FLAKY en el
// informe y no tumba el check; si vuelve a fallar es un fallo real (04/12: 1 de 12 casos con timeout intermitente
// en 390 px rompía main sin defecto reproducible).
async function runCaseWithRetry(width,mode){
  const first=await runCase(width,mode);
  if(first.status!=='fail'){results.push(first);return;}
  const second=await runCase(width,mode);
  if(second.status!=='fail'){second.status='flaky';second.firstError=first.error;}
  results.push(second);
}

try{
  for(const width of [390,1280]){
    for(const mode of ['connection-failure','http-503','malformed-json','wrong-shape','delayed-empty','script-unavailable']){
      await runCaseWithRetry(width,mode);
    }
  }
}finally{
  await browser.close();
  await fs.writeFile(`${out}/results.json`,JSON.stringify({release:sha,results},null,2)+'\n');
  await fs.writeFile(`${out}/report.md`,['# Catalogue failure resilience','',`Source commit: ${sha}`,'',...results.map(r=>`- **${r.status.toUpperCase()}** ${r.width}px / ${r.mode}${r.error?': '+r.error.split('\n')[0]:''}`),''].join('\n'));
}
assert.equal(results.filter(r=>r.status==='fail').length,0,`See ${out}/results.json and failure screenshots.`);
