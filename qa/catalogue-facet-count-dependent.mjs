import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {hashDeOpcion} from './lib/catalogue-panel.mjs';

// Facetas dependientes: en cada estado base (ofertas, precio, extensión…) toda opción activa promete un número de
// libros; al añadirla sola a ese estado, el contador tiene que cumplir la promesa. Antes, con «Ofertas 5 %» el
// Kindle prometía 1226 libros y daba 581, y el audiolibro 198 y daba 0 (descuento contado en otra edición).
const BASE=(process.env.QA_ORIGIN||process.env.SITE_BASE_URL||'http://127.0.0.1:4173').replace(/\/$/,'');
const STATES=(process.env.FACET_STATES||'descuento=5;descuento=25;precio_max=10;precio_min=20&precio_max=30;descuento=10&precio_formato=ebook;paginas=breve;estado=todos&descuento=1').split(';');
// Con 24.188 libros eran 4.521 opciones (13-20 min, y vencía el plazo de 1200 s, 24/12) y crecen con cada etiqueta nueva.
// Por estado y faceta: las más y las menos numerosas (los extremos donde fallaba) y unas de en medio que rotan cada día,
// así el coste es fijo y todas acaban pasando. FACET_MUESTRA=0 las comprueba todas.
const MUESTRA=Number(process.env.FACET_MUESTRA??12);
const muestra=options=>{
  if (!MUESTRA) return options;
  const facetas=Map.groupBy(options,o=>o.facet), dia=Math.floor(Date.now()/864e5), out=[];
  for (const lista of facetas.values()) {
    if (lista.length<=MUESTRA) { out.push(...lista); continue; }
    const orden=[...lista].sort((a,b)=>b.count-a.count||a.value.localeCompare(b.value)), n=Math.floor(MUESTRA/3);
    const medio=orden.slice(n,-n), hueco=MUESTRA-2*n;
    out.push(...orden.slice(0,n),...orden.slice(-n),...Array.from({length:Math.min(hueco,medio.length)},(_,i)=>medio[(dia*hueco+i)%medio.length]));
  }
  return out;
};
const browser=await chromium.launch({headless:true,...(process.env.QA_CHROMIUM_EXECUTABLE_PATH?{executablePath:process.env.QA_CHROMIUM_EXECUTABLE_PATH}:{})});
const errors=[];
const ready=page=>page.waitForFunction(()=>document.querySelector('[data-reading-catalogue]')?.dataset.catalogueReady==='true',null,{timeout:90000});
const count=async page=>Number.parseInt((await page.locator('[data-catalogue-count]').innerText()).replace(/\./g,''),10)||0;
try {
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  await page.addInitScript(()=>{try{localStorage.setItem('nl-popup-ts',String(Date.now()));}catch{}});
  page.on('pageerror',e=>errors.push(e.message));
  let checked=0;
  for (const state of STATES) {
    await page.goto(`${BASE}/recomendaciones/#${state}`,{waitUntil:'networkidle'});
    await page.reload({waitUntil:'networkidle'});
    await ready(page); await page.waitForTimeout(500);
    const options=muestra(await page.$$eval('[data-catalogue-filters] input[data-facet]',boxes=>boxes
      .filter(b=>!b.closest('label').hidden&&!b.disabled&&!b.checked&&Number(b.closest('label').dataset.count)>0)
      .map(b=>({facet:b.dataset.facet,value:b.value,count:Number(b.closest('label').dataset.count)}))));
    for (const o of options) {
      // Mismo documento: el cambio de hash restaura el estado sin recargar (rápido y es lo que hace el enlace compartido).
      // Un paso con un solo formato con vista propia (formato=ebook|audiolibro) deja la URL en /recomendaciones/kindle/ o
      // /audiolibros/, y ahí la ruta manda sobre el formato del hash: se vuelve a /recomendaciones/ antes de cambiar solo el hash.
      await page.evaluate(h=>{if(location.pathname!=='/recomendaciones/')history.replaceState(history.state,'','/recomendaciones/'+location.hash);location.hash=h;},hashDeOpcion(o,state));
      // Se espera a que el motor termine (hash aplicado, casilla marcada, recuentos al día) y a que el contador llegue a la
      // promesa: con 26.000 libros, 60 ms fijos leían el contador de la opción anterior (31 en vez de 1.318, 23/12).
      await page.waitForFunction(({facet,value,n})=>{const r=document.querySelector('[data-reading-catalogue]');const box=document.querySelector(`input[data-facet="${facet}"][value="${CSS.escape(value)}"]`);
        return box?.checked&&!r.dataset.facetsPending&&!r.dataset.cataloguePainting&&(Number.parseInt(document.querySelector('[data-catalogue-count]').textContent.replace(/\./g,''),10)||0)===n;},{facet:o.facet,value:o.value,n:o.count},{timeout:5000}).catch(()=>{});
      const real=await count(page);
      assert.equal(real,o.count,`estado «${state}» + ${o.facet}=${o.value}: la etiqueta promete ${o.count} y el contador da ${real}`);
      checked++;
    }
    await page.evaluate(h=>{location.hash=h;},state);
  }
  assert.ok(checked>=40,`solo se comprobaron ${checked} opciones`);
  assert.deepEqual(errors,[],'errores de página: '+errors.join(' | '));
  console.log(`PASS catalogue-facet-count-dependent (${STATES.length} estados, ${checked} opciones)`);
} finally { await browser.close(); }
