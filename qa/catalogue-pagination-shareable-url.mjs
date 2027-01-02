import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {readFileSync} from 'node:fs';

const BASE=(process.env.QA_ORIGIN||process.env.SITE_BASE_URL||'http://127.0.0.1:4173').replace(/\/$/,'');
const route='/recomendaciones/';
const browser=await chromium.launch({headless:true});
const pintado=page=>page.waitForFunction(()=>{const root=document.querySelector('[data-reading-catalogue]');return !!root&&!('cataloguePainting' in root.dataset);},null,{timeout:60000});
// Las tarjetas de las páginas 2+ se rellenan al pintarlas (fetch de /pagina/N/): se espera a que todas las visibles tengan portada.
const snapshot=async page=>{await pintado(page);await page.waitForFunction(()=>{const v=[...document.querySelectorAll('[data-catalogue-book]')].filter(c=>!c.hidden);return v.length>0&&v.every(c=>c.querySelector('img')?.getAttribute('src'));},null,{timeout:15000}).catch(()=>{});return snapshotNow(page);};
const snapshotNow=page=>page.evaluate(()=>[...document.querySelectorAll('[data-catalogue-book]')].filter(c=>!c.hidden).map(c=>({id:c.dataset.bookId,cover:c.querySelector('img')?.getAttribute('src')||(c.querySelector('.pcover')?'provisional':'')})));
try {
  const context=await browser.newContext();
  await context.addInitScript(()=>localStorage.setItem('nl-popup-ts',String(Date.now())));
  // QA_LOCAL_JS=assets/reading-catalogue.js: sirve ese JS en lugar del publicado (probar un arreglo con datos reales).
  if(process.env.QA_LOCAL_JS){const body=readFileSync(process.env.QA_LOCAL_JS,'utf8');await context.route(/\/assets\/reading-catalogue\.js(\?|$)/,r=>r.fulfill({contentType:'application/javascript; charset=utf-8',body}));}

  // Antes del primer toque (QA 24/12): /kindle/ y /audiolibros/ no tenían paginador hasta tocar un control (48 libros
  // y nada más), y la página 1 decía «de 544» con 504 páginas en la vista. Sin forzar la hidratación: tal cual llega.
  for(const path of [route,route+'kindle/',route+'audiolibros/']){
    const page=await context.newPage();
    const res=await page.goto(BASE+path,{waitUntil:'load'});
    if(path!==route&&res?.status()===404){await page.close();continue;}
    const info=()=>page.evaluate(()=>{const root=document.querySelector('[data-reading-catalogue]');const nav=[...document.querySelectorAll('.catalogue-pagination')].find(n=>!n.hidden&&n.offsetParent!==null);return{total:Number((document.querySelector('[data-catalogue-count]')?.textContent||'').replace(/\D/g,'')),size:Number(root?.dataset.cataloguePageSize)||0,nav:nav?.querySelector('.catalogue-pagination__position')?.textContent||'',ids:[...document.querySelectorAll('[data-catalogue-book]')].filter(c=>c.offsetParent!==null).map(c=>c.dataset.bookId)};});
    const s=await info();
    if(!s.size||s.total<=s.size){await page.close();continue;}
    const pages=Math.ceil(s.total/s.size);
    assert.equal(s.nav,`Página 1 de ${pages}`,`${path}: antes de tocar nada, el paginador dice «${s.nav}» y la vista tiene ${s.total} libros (${pages} páginas)`);
    await page.locator('.catalogue-pagination:visible a').filter({hasText:'Siguiente'}).first().click();
    await page.waitForFunction(p=>[...document.querySelectorAll('.catalogue-pagination')].some(n=>!n.hidden&&n.textContent.includes(`Página 2 de ${p}`)),pages,{timeout:60000});
    // El paginador ya dice «Página 2» mientras la lista anterior sigue atenuada a la espera de las tarjetas nuevas.
    await pintado(page);
    const s2=await info();
    assert.ok(s2.ids.length,`${path}: «Siguiente» antes de hidratar deja la página 2 sin libros a la vista`);
    const repetidos=s2.ids.filter(id=>s.ids.includes(id));
    assert.deepEqual(repetidos,[],`${path}: «Siguiente» antes de hidratar repite ${repetidos.length} de ${s2.ids.length} libros de la página 1 (¿la página servida es de otro día?)`);
    await page.close();
  }

  const first=await context.newPage();
  await first.goto(BASE+route,{waitUntil:'domcontentloaded'});
  await first.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
  await first.waitForFunction(()=>document.querySelector('[data-catalogue-pagination] a[href]'));
  const initial=await snapshot(first);
  const next=first.locator('[data-catalogue-pagination] a').filter({hasText:'Siguiente'});
  assert.match(await next.getAttribute('href'), /pagina=2/, 'Siguiente debe tener un enlace compartible');
  await next.click();
  await first.waitForFunction(()=>new URLSearchParams(location.hash.slice(1)).get('pagina')==='2');
  const expected=await snapshot(first);
  assert.ok(expected.length>0,`${route}: segunda página vacía`);
  assert.ok(expected.every(x=>x.id&&x.cover),`${route}: segunda página con identificadores o portadas ausentes`);
  assert.ok(!expected.some(x=>initial.some(y=>y.id===x.id)),`${route}: libros repetidos entre páginas`);
  const shared=first.url();
  const second=await context.newPage();
  await second.goto(shared,{waitUntil:'domcontentloaded'});
  await second.waitForFunction(()=>document.querySelector('[data-catalogue-pagination]')?.textContent?.includes('Página 2'));
  assert.deepEqual(await snapshot(second),expected,`${route}: URL ${shared} no recupera las mismas cubiertas`);

  // Páginas fuera de rango: la URL debe quedar igual que la vista (página limitada), sin historial nuevo.
  // Las tarjetas que faltan se piden por red y el paginador se pinta al llegar: leer antes veía la URL ya en la página
  // 13 y el paginador todavía vacío (PR #3223, 26/12).
  const state=async page=>{await pintado(page);return page.evaluate(()=>({pagina:new URLSearchParams(location.hash.slice(1)).get('pagina'),hash:location.hash,count:document.querySelector('[data-catalogue-count]')?.textContent||'',nav:document.querySelector('[data-catalogue-pagination]')?.textContent||'',length:history.length}));};
  const pageCount=async page=>{const m=(await state(page)).nav.match(/[Pp]ágina (\d+) de (\d+)/);return m?Number(m[2]):1;};
  const open=async hash=>{const page=await context.newPage();await page.goto(BASE+route+hash,{waitUntil:'domcontentloaded'});await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });return page;};
  const total=await pageCount(second);
  assert.ok(total>=3,`${route}: se esperaban al menos 3 páginas para probar la normalización (hay ${total})`);
  // Fuera de rango se deriva del total: con el catálogo creciendo, un número fijo (99) acaba siendo una página válida.
  const beyond=total+1;
  for (const [hash,expected] of [[`#pagina=${beyond}`,String(total)],['#pagina=100000',String(total)],[`#pagina=${total}`,String(total)],['#pagina=2','2'],['#pagina=1',null],['#pagina=0',null],['#pagina=-3',null],['#pagina=abc',null],['#pagina=',null]]) {
    const page=await open(hash);
    const s=await state(page);
    assert.equal(s.pagina,expected,`${route}${hash}: la URL dice pagina=${s.pagina} y la vista muestra «${s.count}»`);
    assert.ok(s.nav.includes(`Página ${expected||1} de ${total}`),`${route}${hash}: paginación «${s.nav}» no coincide con la URL`);
    const before=await snapshot(page);
    await page.reload({waitUntil:'domcontentloaded'});
    await page.waitForFunction(() => { const root = document.querySelector('[data-reading-catalogue]'); if (root?.dataset.catalogueReady) return true; window.dispatchEvent(new HashChangeEvent('hashchange')); return false; }, null, { polling: 250 });
    assert.deepEqual(await snapshot(page),before,`${route}${hash}: recargar la URL normalizada no reproduce la vista`);
    await page.close();
  }

  // Filtros múltiples: se conservan y la página se limita a las coincidencias filtradas.
  const facet=await second.evaluate(()=>{const boxes=[...document.querySelectorAll('input[data-facet]')];const by={};for(const b of boxes)(by[b.dataset.facet]??=[]).push(b.value);const [k,vals]=Object.entries(by).find(([,v])=>v.length>=2)||[];return k?{k,vals:vals.slice(0,2)}:null;});
  assert.ok(facet,`${route}: no hay una faceta con dos valores para probar filtros múltiples`);
  const filtered=await open(`#${facet.k}=${encodeURIComponent(facet.vals[0])}&${facet.k}=${encodeURIComponent(facet.vals[1])}&pagina=100000`);
  const fs=await state(filtered), fp=await pageCount(filtered), fhash=new URLSearchParams(fs.hash.slice(1));
  assert.deepEqual(fhash.getAll(facet.k).sort(),[...facet.vals].sort(),`${route}: la normalización perdió filtros repetidos (${fs.hash})`);
  assert.equal(fs.pagina,fp>1?String(fp):null,`${route}: con filtros, pagina=${fs.pagina} y la vista «${fs.count}»`);
  await filtered.close();

  // Cero resultados: sin página en la URL, búsqueda conservada.
  const empty=await open('#q=zzqxjw-sin-resultados&pagina=5');
  const es=await state(empty);
  assert.equal(es.pagina,null,`${route}: cero resultados con pagina=${es.pagina}`);
  assert.equal(new URLSearchParams(es.hash.slice(1)).get('q'),'zzqxjw-sin-resultados',`${route}: se perdió la búsqueda (${es.hash})`);
  assert.equal(await empty.locator('[data-catalogue-empty]').isVisible(),true,`${route}: sin aviso de catálogo vacío`);
  // Con cero resultados se ofrece qué filtro quitar y cuántos libros saldrían.
  const relax=empty.locator('.catalogue-relax button').first();
  await relax.waitFor({state:'visible',timeout:10000}).catch(()=>{});
  assert.equal(await relax.count(),1,`${route}: cero resultados sin sugerencia de filtro que quitar`);
  assert.match(await relax.textContent(),/^Quitar «.+» · \d{1,3}(?:\.\d{3})* \S+$/,`${route}: sugerencia con texto inesperado`);
  // El lector de pantalla se entera por el recuento (role=status), no solo por los botones.
  assert.match(await empty.locator('[data-catalogue-count]').textContent(),/para ampliar la búsqueda$/,`${route}: las sugerencias no se anuncian`);
  await relax.click();
  await empty.waitForFunction(()=>document.querySelector('[data-catalogue-empty]')?.hidden!==false);
  assert.equal(new URLSearchParams((await state(empty)).hash.slice(1)).get('q'),null,`${route}: quitar la búsqueda no la borró de la URL`);
  await empty.close();

  // Hash heredado con un N enorme (#novedad=N): antes daba una fecha inválida y el catálogo no llegaba a arrancar.
  const legacyErrors=[];
  const legacyPage=await context.newPage();
  legacyPage.on('pageerror',e=>legacyErrors.push(e.message));
  await legacyPage.goto(BASE+route+'#novedad=999999999',{waitUntil:'domcontentloaded'});
  await legacyPage.waitForFunction(()=>document.querySelector('[data-reading-catalogue]')?.dataset.catalogueReady,null,{timeout:20000}).catch(()=>{});
  assert.deepEqual(legacyErrors,[],`${route}#novedad=999999999: errores de página`);
  assert.match(await legacyPage.locator('[data-catalogue-count]').textContent(),/\d+ libros?/,`${route}#novedad=999999999: el catálogo no arrancó`);
  // Solo enteros: «1e3» no es mil días (parseInt lo leía como 1).
  await legacyPage.goto(BASE+route+'#novedad=1e3',{waitUntil:'domcontentloaded'});
  await legacyPage.reload({waitUntil:'domcontentloaded'});
  await legacyPage.waitForFunction(()=>document.querySelector('[data-reading-catalogue]')?.dataset.catalogueReady,null,{timeout:20000}).catch(()=>{});
  if(await legacyPage.locator('[data-filter="desde"]').count()) assert.equal(await legacyPage.locator('[data-filter="desde"]').inputValue(),'',`${route}#novedad=1e3 no debe fijar «desde»`);
  await legacyPage.close();

  // Hash cambiado en la misma página: una sola entrada de historial, sin bucles, y Atrás vuelve.
  const nav=await open('');
  const length=(await state(nav)).length;
  await nav.evaluate(b=>{location.hash=`#pagina=${b}`;},beyond);
  await nav.waitForFunction(t=>new URLSearchParams(location.hash.slice(1)).get('pagina')===t,String(total));
  await nav.waitForTimeout(300);
  const ns=await state(nav);
  assert.equal(ns.length,length+1,`${route}: la normalización añadió entradas al historial (${length} → ${ns.length})`);
  assert.equal(ns.pagina,String(total));
  await nav.goBack();
  await nav.waitForFunction(()=>!location.hash);
  await nav.waitForFunction(()=>document.querySelector('[data-catalogue-pagination]')?.textContent?.includes('Página 1 de'));
  await nav.close();
  await context.close();
} finally {await browser.close();}
console.log('PASS catalogue-pagination-shareable-url');
