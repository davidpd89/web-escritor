import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {execFileSync} from 'node:child_process';
import {readCatalogue} from './lib/reading-catalogue.mjs';
import {cataloguePageSize} from './lib/reading-catalogue.mjs';
const PAGE_SIZE = cataloguePageSize();

const base=process.env.RECOMMENDATIONS_BASE_URL||'http://127.0.0.1:4173';
const out=process.env.RECOMMENDATIONS_ARTIFACT_DIR||'.ci/reading-v2';
await fs.mkdir(out,{recursive:true});
execFileSync(process.env.PYTHON||'python',['qa/build-reading-scale-fixture.py',`${out}/scale.json`],{stdio:'inherit'});
const fixture=JSON.parse(await fs.readFile(`${out}/scale.json`,'utf8'));
const browser=await chromium.launch({headless:true,...(process.env.QA_CHROMIUM_EXECUTABLE_PATH?{executablePath:process.env.QA_CHROMIUM_EXECUTABLE_PATH}:{})});
const results=[];
// The newsletter has its own browser suite. Model a visitor who dismissed it
// so scrolling to pagination tests the catalogue rather than a modal overlay.
async function catalogueContext(options={}) {
  const context=await browser.newContext(options);
  await context.addInitScript(()=>localStorage.setItem('nl-popup-ts',String(Date.now())));
  return context;
}
// En móvil (≤900 px) los filtros se pliegan tras «Filtros» (#1004): abrirlos como haría el lector.
const openFilters = async page => {
  const toggle = page.locator('[data-catalogue-refine-toggle]');
  if (await toggle.isVisible() && await toggle.getAttribute('aria-expanded') === 'false') await toggle.click();
  await page.locator('[data-catalogue-refine] details').evaluateAll(details=>details.forEach(d=>{d.open=true;}));
};
try {
  for(const count of [100,200]) {
    const context=await catalogueContext({viewport:{width:390,height:900},reducedMotion:'reduce'});
    const page=await context.newPage(), errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.clock.install({time:new Date('2026-10-21T10:00:00Z')});
    await context.route('**/recomendaciones/',r=>r.fulfill({contentType:'text/html',body:fixture.catalogues[count].html}));
    // Un género con página propia cambia la ruta (/recomendaciones/generos/terror/): al recargar ahí se sirve el mismo
    // catálogo del fixture, que marca el género por la ruta; si no, llegaría la página real del servidor.
    await context.route(/\/recomendaciones\/generos\/[a-z0-9-]+\/$/,r=>r.fulfill({contentType:'text/html',body:fixture.catalogues[count].html}));
    for (const [path, body] of Object.entries(fixture.catalogues[count].pages)) await context.route('**'+path,r=>r.fulfill({contentType:'text/html',body}));
    await context.route('**/assets/reading-covers/qa-*',r=>r.fulfill({contentType:'image/png',body:Buffer.from(fixture.cover,'base64')}));
    await context.route('**/assets/reading-market.json',r=>r.fulfill({json:{schema_version:1,offers:[],ratings:[]}}));
    await page.goto(`${base}/recomendaciones/`,{waitUntil:'networkidle'});
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    assert.equal(await page.locator('[data-catalogue-book]').count(),Math.min(count,PAGE_SIZE));
    assert.equal(await page.locator('[data-reading-catalogue]').getAttribute('data-catalogue-total'),String(count));
    assert.equal(await page.locator('[data-catalogue-book]:visible').count(),Math.min(count,PAGE_SIZE));
    await page.locator('.catalogue-pagination').getByRole('link',{name:'Siguiente →'}).click();
    assert.equal(new URLSearchParams(new URL(page.url()).hash.slice(1)).get('pagina'),'2');
    assert.equal(await page.locator('.catalogue-pagination [aria-current="page"]').innerText(),'2');
    await page.locator('.catalogue-pagination').getByRole('link',{name:'Página 1',exact:true}).click();
    assert.equal(await page.locator('.catalogue-pagination [aria-current="page"]').innerText(),'1');
    await page.locator('.catalogue-pagination').getByRole('link',{name:'Página 2',exact:true}).click();
    await page.reload({waitUntil:'networkidle'});
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    assert.equal(await page.locator('.catalogue-pagination [aria-current="page"]').innerText(),'2');
    await openFilters(page);
    // Se mide hasta que la rejilla muestra el resultado (las ráfagas de teclas esperan 180 ms, #2556).
    const ms=await page.evaluate(() => new Promise(resolve => {
      const start=performance.now(), field=document.querySelector('[data-filter="q"]');
      field.value='Prueba técnica 099'; field.dispatchEvent(new Event('input',{bubbles:true}));
      const done=() => document.querySelectorAll('[data-catalogue-book]:not([hidden])').length===1 && !document.querySelector('[data-reading-catalogue]').dataset.cataloguePainting;
      const tick=() => done()||performance.now()-start>3000 ? resolve(performance.now()-start) : requestAnimationFrame(tick);
      tick();
    }));
    assert(ms<500,`filter ${count} books took ${ms}ms`);
    assert.equal(await page.locator('[data-catalogue-book]:visible').count(),1);
    assert.match(await page.locator('[data-catalogue-book]:visible h3').textContent(),/099/);
    // Extensiones sin libros con los filtros actuales: desactivadas; solo queda la del libro que sale.
    await page.waitForFunction(()=>!document.querySelector('[data-reading-catalogue]').dataset.facetsPending);
    const onlyRange=await page.locator('[data-catalogue-book]:visible').evaluate(e=>{const n=Number(e.dataset.pages);return !n?'':n<200?'breve':n<400?'media':n<600?'larga':'muy-larga';});
    assert.deepEqual(await page.locator('[data-filter="paginas"] option:not([value=""]):not(:disabled)').evaluateAll(os=>os.map(o=>o.value)),onlyRange?[onlyRange]:[],'extensiones sin libros siguen activas');
    // Precio y fechas: los límites de los campos se ciñen a los libros que salen (nunca quedan vacíos si hay libros).
    const limits=await page.evaluate(()=>{const e=document.querySelector('[data-catalogue-book]:not([hidden])'),f=n=>document.querySelector('[data-filter="'+n+'"]');const prices=(e.dataset.formatPrices||'').split(' ').filter(Boolean).map(x=>Number(x.split(':')[1]));return {prices,pmin:f('precio_min')?.min,pmax:f('precio_max')?.max,dmin:f('desde')?.min,dmax:f('hasta')?.max,dates:[e.dataset.published,e.dataset.publishedMonth,e.dataset.year]};});
    if(limits.prices.length){assert.equal(Number(limits.pmin),Math.floor(Math.min(...limits.prices)/100),'precio mínimo ajustado');assert.equal(Number(limits.pmax),Math.ceil(Math.max(...limits.prices)/100),'precio máximo ajustado');}
    if(limits.dates.some(Boolean)){assert.notEqual(limits.dmin,'1000-01-01','fecha mínima ajustada');assert.notEqual(limits.dmax,'2100-12-31','fecha máxima ajustada');}
    await page.getByRole('button',{name:'Restablecer',exact:true}).click();
    await page.waitForFunction(()=>document.querySelector('[data-filter="q"]').value==='');
    await page.locator('[data-filter="paginas"]').selectOption('breve');
    const pageCounts=await page.locator('[data-catalogue-book]:visible').evaluateAll(es=>es.map(e=>Number(e.dataset.pages)));
    assert(pageCounts.every(n=>n>0&&n<200));
    // Sin opción «sin dato»: los libros sin páginas solo salen con «Cualquier extensión».
    assert.equal(await page.locator('[data-filter="paginas"] option[value="sin-dato"]').count(),0);
    await page.locator('[data-filter="paginas"]').selectOption('larga');
    assert((await page.locator('[data-catalogue-book]:visible').evaluateAll(es=>es.map(e=>Number(e.dataset.pages)))).every(n=>n>=400&&n<600));
    await page.getByRole('button',{name:'Restablecer',exact:true}).click();
    assert.equal(await page.locator('.catalogue-quiz').count(),0,'El test tiene página propia');
    const genre = page.locator('[data-facet-group="genero"]');
    if (!(await genre.evaluate(el=>el.open))) await genre.locator('summary').click();
    await page.locator('input[data-facet="genero"][value="terror"]').check();
    await page.locator('[data-filter="desde"]').fill('2026-09-21');
    await page.locator('[data-filter="desde"]').dispatchEvent('change');
    assert(await page.locator('input[data-facet="genero"][value="terror"]').isChecked());
    assert.match(await page.locator('[data-filter="desde"]').inputValue(),/^\d{4}-\d\d-\d\d$/);
    assert(await page.locator('[data-catalogue-book]:visible').count()>0);
    const selected=await page.locator('[data-catalogue-book]:visible').evaluateAll(es=>es.map(e=>({cats:e.dataset.categories,date:e.dataset.published})));
    assert(selected.every(b=>b.cats.split(' ').includes('terror')));
    await page.reload({waitUntil:'networkidle'});
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    assert(await page.locator('input[data-facet="genero"][value="terror"]').isChecked());
    assert.equal(await page.locator('[data-facet="temporada"], [data-facet="tematica"], [data-facet="contenido"], [data-filter="valoracion"]').count(),0,'Solo filtros de fuente fiable');
    await page.locator('[data-catalogue-clear]').click();
    assert.equal(await page.locator('input[data-facet]:checked').count(),0);
    assert.equal(await page.locator('[data-filter="desde"]').inputValue(),'');
    assert(await page.locator('[data-catalogue-count]').evaluate(el=>el===document.activeElement));
    assert.deepEqual(errors,[]);
    results.push({books:count,filter_ms:Math.round(ms),filtered_results:selected.length});
    await context.close();
  }
  // Metamorphic facet contract on the existing 100-book generator fixture:
  // OR within groups, AND across group/season, dependent facet counts, empty
  // selections, serialized URL state and reload. The oracle reads source card
  // data independently of the catalogue's filtering implementation.
  {
    const context=await catalogueContext({viewport:{width:1280,height:900}});
    const page=await context.newPage(), errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.clock.install({time:new Date('2026-10-21T10:00:00Z')});
    await context.route('**/recomendaciones/',r=>r.fulfill({contentType:'text/html',body:fixture.catalogues[100].html}));
    // Al marcar terror la URL pasa a /recomendaciones/generos/terror/ y la recarga debe recibir el mismo catálogo del fixture.
    await context.route(/\/recomendaciones\/generos\/[a-z0-9-]+\/$/,r=>r.fulfill({contentType:'text/html',body:fixture.catalogues[100].html}));
    for (const [path, body] of Object.entries(fixture.catalogues[100].pages)) await context.route('**'+path,r=>r.fulfill({contentType:'text/html',body}));
    await context.route('**/assets/reading-market.json',r=>r.fulfill({json:{schema_version:1,offers:[],ratings:[]}}));
    await page.goto(base+'/recomendaciones/',{waitUntil:'networkidle'});
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    // En el DOM solo hay las tarjetas de la página visible: los registros salen del HTML estático (portada + páginas).
    const records=await page.evaluate(htmls=>{
      const byId=new Map();
      for(const html of htmls)for(const card of new DOMParser().parseFromString(html,'text/html').querySelectorAll('[data-catalogue-book]'))
        byId.set(card.dataset.bookId,{id:card.dataset.bookId,group:card.dataset.group,cats:card.dataset.categories.split(' '),search:[card.dataset.title,card.dataset.author,card.dataset.isbn||card.querySelector("[data-isbn]")?.dataset.isbn].join(" ")});
      return [...byId.values()];
    },[fixture.catalogues[100].html,...Object.values(fixture.catalogues[100].pages)]);
    assert.equal(records.length,100);
    assert(records.some(r=>r.group==='novela')&&records.some(r=>r.group==='cocina'));
    const expected=(groups=[],seasons=[],query='')=>records.filter(r=>
      (!groups.length||groups.includes(r.group))&&
      (!seasons.length||seasons.some(s=>r.cats.includes(s)))&&
      // Cada palabra por separado, en cualquier orden (#1942: «Prueba técnica 000» casa también con el 000 en el ISBN).
      query.toLocaleLowerCase('es').split(/\s+/).filter(Boolean).every(t=>r.search.toLocaleLowerCase('es').includes(t))
    ).map(r=>r.id);
    const verify=async (groups=[],seasons=[],query='')=>{
      const wanted=expected(groups,seasons,query);
      // Las tarjetas de la página se pintan tras filtrar (HTML estático bajo demanda): se espera a que el motor termine.
      await page.waitForFunction(()=>{const r=document.querySelector('[data-reading-catalogue]');return !r.dataset.facetsPending&&!r.dataset.cataloguePainting;},null,{timeout:60000});
      const label=await page.locator('[data-catalogue-count]').innerText();
      const count=Number(label.replace(/\./g, '').match(/^(\d+) libros?/)?.[1]);
      assert.equal(count,wanted.length,`Incorrect results for ${JSON.stringify({groups,seasons,query})}: ${label}`);
      const displayed=await page.locator('[data-catalogue-book]:visible').evaluateAll(cards=>cards.map(c=>c.dataset.bookId));
      assert.equal(displayed.length,Math.min(PAGE_SIZE,wanted.length));
      assert(displayed.every(id=>wanted.includes(id)),'Visible cards must all match independent filter oracle');
      assert.equal(await page.locator('[data-catalogue-empty]').isVisible(),wanted.length===0);
      return wanted.length;
    };
    const set=async (key,value,checked)=>{
      await page.locator(`details[data-facet-group="${key}"]`).evaluate(e=>e.open=true);
      await page.locator(`input[data-facet="${key}"][value="${value}"]`).setChecked(checked);
      await page.waitForFunction(()=>!document.querySelector('[data-facets-pending]'));
    };
    assert.equal(await verify(),100);
    await set('grupo','cocina',true); assert.equal(await verify(['cocina']),50);
    // A zero-result option is correctly disabled for new selections. A
    // previously shared URL can still contain that combination and must
    // remain recoverable; do not click an intentionally disabled checkbox.
    assert(await page.locator('input[data-facet="genero"][value="terror"]').isDisabled());
    await page.goto(base+'/recomendaciones/#grupo=cocina&genero=terror',{waitUntil:'networkidle'});
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    await page.waitForFunction(()=>!document.querySelector('[data-facets-pending]'));
    assert(await page.locator('input[data-facet="genero"][value="terror"]').isChecked());
    assert.equal(await verify(['cocina'],['terror']),0);
    const cooking=page.locator('input[data-facet="grupo"][value="cocina"]');
    assert(await cooking.isChecked()&&!await cooking.isDisabled(),'Selected zero-result facet stays removable');
    assert.equal(await cooking.locator('xpath=..').locator('[data-facet-count]').innerText(),'(0)');
    assert.equal(await page.locator('input[data-facet="grupo"][value="novela"]').locator('xpath=..').locator('[data-facet-count]').innerText(),'(25)');
    await set('grupo','novela',true); assert.equal(await verify(['cocina','novela'],['terror']),25);
    await set('grupo','cocina',false); assert.equal(await verify(['novela'],['terror']),25);
    await set('genero','terror',false); assert.equal(await verify(['novela']),50);
    await set('grupo','cocina',true); assert.equal(await verify(['novela','cocina']),100);
    await set('genero','terror',true); assert.equal(await verify(['novela','cocina'],['terror']),25);
    await set('grupo','cocina',false); assert.equal(await verify(['novela'],['terror']),25);
    await page.locator('[data-filter="q"]').fill('Prueba técnica 000');
    // verify() ya compara con el oráculo; el número exacto depende de qué ISBN del fixture contienen «000».
    const conBusqueda=await verify(['novela'],['terror'],'Prueba técnica 000');
    assert(conBusqueda>=1,'La búsqueda debe encontrar el libro buscado');
    const hash=new URLSearchParams(new URL(page.url()).hash.slice(1));
    assert.deepEqual(hash.getAll('grupo'),['novela']);
    // Un género con página propia va en la ruta (/recomendaciones/generos/terror/), no en el hash.
    const rutaTerror=await page.evaluate(()=>{try{return JSON.parse(document.querySelector('[data-reading-catalogue]').dataset.catalogueFormatRoutes||'{}')['genero:terror']?.url||'';}catch{return '';}});
    if(rutaTerror){assert.equal(new URL(page.url()).pathname,rutaTerror);assert.deepEqual(hash.getAll('genero'),[]);}
    else assert.deepEqual(hash.getAll('genero'),['terror']);
    assert.equal(hash.get('q'),'Prueba técnica 000');
    await page.reload({waitUntil:'networkidle'});
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    assert(await page.locator('input[data-facet="grupo"][value="novela"]').isChecked());
    assert(await page.locator('input[data-facet="genero"][value="terror"]').isChecked());
    assert.equal(await page.locator('[data-filter="q"]').inputValue(),'Prueba técnica 000');
    assert.equal(await verify(['novela'],['terror'],'Prueba técnica 000'),conBusqueda);
    assert.deepEqual(errors,[]);
    results.push({area:'facet-metamorphic',books:100,transitions:10,oracle:'card data'});
    await context.close();
  }
  // Civil Madrid dates, including the DST transition, without rebuilding HTML.
  for(const [time,today] of [['2026-10-21T22:30:00Z','2026-10-22'],['2026-10-25T23:30:00Z','2026-10-26']]) {
    const context=await catalogueContext(); const page=await context.newPage();
    await page.clock.install({time:new Date(time)});
    const dates=[0,29,30,31,45].map(days=>new Date(Date.parse(today+'T00:00:00Z')-days*86400000).toISOString().slice(0,10));
    await context.route('**/reading-boundary/',r=>r.fulfill({contentType:'text/html',body:'<main data-reading-catalogue>'+dates.map(date=>'<span class="catalogue-novelty" data-release-label="'+date+'" hidden>Novedad</span>').join('')+'</main><script src="/assets/reading-catalogue.js?v=81"></script>'}));
    await page.goto(base+'/reading-boundary/');
    assert.deepEqual(await page.locator('[data-release-label]').evaluateAll(es=>es.map(e=>e.hidden)),[false,false,false,true,true]);
    await page.clock.fastForward(86400000);
    assert.deepEqual(await page.locator('[data-release-label]').evaluateAll(es=>es.map(e=>e.hidden)),[false,false,true,true,true]);
    await context.close();
  }
  // Actual content: responsive layout, uniform fonts, all cards link externally.
  for(const width of [320,390,768,1024,1440]) {
    const page=await browser.newPage({viewport:{width,height:900},reducedMotion:'reduce'});
    await page.addInitScript(()=>localStorage.setItem('nl-popup-ts',String(Date.now())));
    await page.clock.install({time:new Date('2026-10-21T10:00:00Z')});
    await page.goto(base+'/recomendaciones/',{waitUntil:'networkidle'});
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    await page.evaluate(()=>document.fonts.ready);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`overflow ${width}`);
    const links=await page.locator('.catalogue-card__cover,.catalogue-card h3 a,.catalogue-card__buy').evaluateAll(es=>es.map(e=>({target:e.target,rel:e.rel,href:e.href})));
    assert(links.every(a=>a.target==='_blank'&&a.rel.includes('noopener')));
    const novelty=page.locator('[data-release-label]:not([hidden])');
    if(await novelty.count()) {
      assert((await novelty.first().evaluate(e=>getComputedStyle(e).fontFamily)).includes('CatalogueNovelty'));
      assert(await page.locator('main').evaluate(e=>e.classList.contains('catalogue-fonts-ready')));
    }
    await openFilters(page);
    // En escritorio solo queda abierto un bloque a la vez (#2675): abrir el de la fecha, como haría el lector.
    await page.locator('[data-filter="desde"]').evaluate(input => { const block = input.closest('details'); if (block) block.open = true; });
    await page.locator('[data-filter="desde"]').waitFor({ state: 'visible' });
    assert(await page.locator('[data-filter="desde"]').isVisible());
    await page.screenshot({path:`${out}/hub-${width}.png`,fullPage:true});
    await page.goto(base+'/recomendaciones/libros/coraline-edicion-ilustrada-coleccion-salamandra-middle-grade-9788418637032/',{waitUntil:'networkidle'});
    assert.equal(await page.locator('audio,.catalogue-fragment,[data-catalogue-speak]').count(),0);
    assert(await page.locator('.catalogue-book-layout > div > a.catalogue-buy-link').isVisible());
    // «Comprar» en la primera pantalla, sin scroll (D2, ficha tipo Penguin): el botón entero dentro del alto visible.
    const buyBottom=await page.locator('.catalogue-book-layout > div > a.catalogue-buy-link').evaluate(e=>({bottom:e.getBoundingClientRect().bottom,vh:innerHeight}));
    assert(buyBottom.bottom<=buyBottom.vh,`Comprar fuera de la primera pantalla a ${width}px: ${Math.round(buyBottom.bottom)} > ${buyBottom.vh}`);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await page.screenshot({path:`${out}/book-${width}.png`,fullPage:true});
    await page.close();
  }
  const staticContext=await catalogueContext({javaScriptEnabled:false});
  const staticPage=await staticContext.newPage(); await staticPage.goto(base+'/recomendaciones/');
  const published=readCatalogue().libros.filter(b=>b.estado==='publicado').length;
  assert.equal(await staticPage.locator('[data-catalogue-book]:visible').count(),Math.min(published,PAGE_SIZE));
  assert.equal(await staticPage.locator('.catalogue-quiz button').count(),0);
  assert.equal(await staticPage.locator('.catalogue-quiz').count(),0);
  await staticContext.close();
  const cold=await catalogueContext({viewport:{width:390,height:900}});
  const coldPage=await cold.newPage();
  // Reloj derivado del primer libro con fecha del listado (60 días antes: «Próximamente» vale para cualquier
  // fecha futura, no solo el mes siguiente). Una fecha fija dejaría fuera la primera página al crecer el catálogo.
  const firstRelease=(await fs.readFile('recomendaciones/index.html','utf8')).match(/data-release-label="(\d{4}-\d{2}-\d{2})"/)[1];
  await coldPage.clock.setFixedTime(new Date(Date.parse(firstRelease+'T10:00:00Z')-60*86400000));
  const noveltyFont=(await fs.readFile('assets/reading-catalogue.css','utf8')).match(/font-family:CatalogueNovelty;src:url\('([^']+)'/)[1];
  await cold.route('**'+noveltyFont,route=>route.abort());
  await coldPage.goto(base+'/recomendaciones/#estado=todos',{waitUntil:'networkidle'});
  await coldPage.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
  assert(await coldPage.locator('main').evaluate(el=>el.classList.contains('catalogue-fonts-failed')),'Font failure must preserve a stable visible badge');
  assert(await coldPage.locator('[data-release-label]:not([hidden])').first().isVisible());
  assert.equal(await coldPage.locator('[data-release-label]').first().textContent(),'Próximamente');
  await cold.close();
  await fs.writeFile(`${out}/results.json`,JSON.stringify(results,null,2));
  console.log('PASS catalogue v2: 100/200 books, pagination, page ranges, adaptive quiz, Madrid expiry, 5 viewports, new tabs, fonts and no-JS.');
} finally { await browser.close(); }
