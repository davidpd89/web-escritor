/* global catalogueRules -- const del bloque <reglas-catalogo> de assets/reading-catalogue.js, visible en page.evaluate */
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {filasDelIndice} from './lib/catalogo-indice.mjs';

// Matriz de filtros del catálogo real (David, 09/11: «tests de cada opción y combinación»).
// Cada opción de cada control, y combinaciones de dos y tres, se comprueban contra una reimplementación
// independiente de las reglas leída de los data-* de las fichas: el recuento anunciado tiene que coincidir con los
// libros que cumplen, ninguna ficha visible puede incumplir, añadir un filtro nunca suma libros, cada filtro activo
// tiene su etiqueta con × y «Eliminar todos» deja el catálogo como al cargar.
const BASE=(process.env.QA_ORIGIN||process.env.SITE_BASE_URL||'http://127.0.0.1:4173').replace(/\/$/,'');
const browser=await chromium.launch({headless:true,...(process.env.QA_CHROMIUM_EXECUTABLE_PATH?{executablePath:process.env.QA_CHROMIUM_EXECUTABLE_PATH}:{})});
const errors=[];
try {
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  await page.addInitScript(()=>localStorage.setItem('nl-popup-ts',String(Date.now())));
  await page.addInitScript(`window.__qaFilasDelIndice=${filasDelIndice}`); // índice v1 o v2 → filas de texto
  page.on('pageerror',e=>errors.push(e.message));
  assert.equal((await page.goto(BASE+'/recomendaciones/',{waitUntil:'networkidle'}))?.status(),200);
  await page.waitForFunction(()=>{const root=document.querySelector('[data-reading-catalogue]');if(root?.dataset.catalogueReady)return true;window.dispatchEvent(new HashChangeEvent('hashchange'));return false;},null,{timeout:120000,polling:500});
  await page.waitForFunction(()=>!document.querySelector('[data-reading-catalogue]').dataset.facetsPending,null,{timeout:60000});
  // Orden lógico de los controles: tipo → género → edad → formato → precio → extensión → fechas → ofertas.
  const order=await page.$$eval('[data-catalogue-filters] [data-facet-group], [data-catalogue-filters] [data-filter]',els=>els.map(e=>e.dataset.facetGroup||e.dataset.filter));
  const at=k=>order.indexOf(k);
  for (const [a,b] of [['grupo','genero'],['genero','formato'],['formato','precio_min'],['precio_min','descuento'],['descuento','paginas'],['paginas','desde'],['desde','hasta']]) assert.ok(at(a)>=0&&at(a)<at(b),`orden de filtros: ${a} debe ir antes que ${b} (${order.join(' ')})`);
  assert.equal(at('edad'),-1,'Edad se retiró del panel aprobado');
  assert.equal(await page.locator('[data-filter="novedad"], .catalogue-more-filters').count(),0,'«Novedades» y «Más filtros» ya no existen');

  const scenarios=await page.evaluate(()=>{
    const pick=(sel)=>[...document.querySelectorAll(sel)];
    const boxes=pick('[data-catalogue-filters] input[data-facet]').filter(b=>!b.closest('label').hidden&&Number(b.closest('label').dataset.count)>0);
    const byFacet={};for(const b of boxes)(byFacet[b.dataset.facet]??=[]).push(b.value);
    const opts=k=>pick(`[data-filter="${k}"] option`).map(o=>o.value).filter(Boolean);
    // El «hoy» de la página es el de Madrid (assets/reading-catalogue.js), no el UTC: entre las 22/23 y las 00 UTC difieren.
    const day=t=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Madrid'}).format(new Date(t)), today=day(Date.now()), ago=d=>day(Date.now()-d*864e5), ahead=d=>day(Date.now()+d*864e5);
    const single=[];
    for(const [k,vs] of Object.entries(byFacet)) for(const v of vs) single.push({estado:'todos',[k]:[v]});
    for(const v of opts('paginas')) single.push({paginas:v},{estado:'todos',paginas:v});
    for(const v of opts('estado')) single.push({estado:v});
    single.push({descuento:'1'});
    single.push({desde:ago(30)},{hasta:ago(365)},{desde:ago(400),hasta:ago(30)},{estado:'proximos',desde:today,hasta:ahead(60)},{estado:'todos',desde:ago(7),hasta:ahead(7)});
    single.push({precio_max:'10'},{precio_min:'20'},{precio_min:'10',precio_max:'15'});
    for(const f of opts('precio_formato')) single.push({precio_formato:f,precio_max:'12'});
    const combos=[];
    const firsts=Object.fromEntries(Object.entries(byFacet).map(([k,vs])=>[k,vs.slice(0,3)]));
    const facets=Object.keys(firsts);
    for(let i=0;i<facets.length;i++)for(let j=i+1;j<facets.length;j++)for(const a of firsts[facets[i]])for(const b of firsts[facets[j]].slice(0,2))combos.push({estado:'todos',[facets[i]]:[a],[facets[j]]:[b]});
    for(const k of facets)if(firsts[k].length>1)combos.push({estado:'todos',[k]:firsts[k].slice(0,2)}); // dentro de una faceta: O
    for(const p of opts('paginas'))for(const k of facets)combos.push({estado:'todos',paginas:p,[k]:[firsts[k][0]]});
    for(const k of facets)combos.push({precio_max:'15',desde:ago(365),[k]:[firsts[k][0]]},{descuento:'5',[k]:[firsts[k][0]]});
    combos.push({estado:'proximos',paginas:'media',precio_max:'25'},{descuento:'10',paginas:'larga',desde:ago(720)});
    return {single,combos,facets};
  });
  assert.ok(scenarios.single.length>=40,`solo ${scenarios.single.length} opciones`);

  const run=state=>page.evaluate(async state=>{
    const root=document.querySelector('[data-reading-catalogue]'), form=document.querySelector('[data-catalogue-filters]');
    const fields=[...document.querySelectorAll('[data-filter]')].filter(f=>f.form===form||form.contains(f)||f.getAttribute('form')===form.id);
    for(const f of fields) if(f.dataset.filter!=='orden') { if(f.type==='checkbox') {f.checked=false;f.value='1';} else f.value=''; }
    for(const b of form.querySelectorAll('input[data-facet]')) b.checked=false;
    for(const [k,v] of Object.entries(state)){
      if(Array.isArray(v)) for(const x of v) form.querySelector(`input[data-facet="${k}"][value="${CSS.escape(x)}"]`).checked=true;
      else {const field=document.querySelector(`[data-filter="${k}"]`);field.value=v;if(field.type==='checkbox')field.checked=!!v;}
    }
    document.querySelector('[data-filter="q"]').dispatchEvent(new Event('input',{bubbles:true}));
    // Las fichas del índice compacto (#2241) se rellenan tras filtrar: se espera a que el motor quite `data-catalogue-painting`.
    // Las facetas y la cascada de las rutas de Amazon se pintan un fotograma después (`data-facets-pending`): sin esperarlas,
    // las etiquetas del camino aún no estaban y salía «1 etiquetas para 3 filtros» (run 51402850799).
    await new Promise((ok,ko)=>{const t0=performance.now();const t=()=>!root.dataset.cataloguePainting&&!root.dataset.facetsPending?ok():performance.now()-t0>30000?ko(new Error('pintado sin terminar')):setTimeout(t,20);t();});
    // Reglas independientes, solo con los data-* publicados. Sin «precio en», el precio se mira en los formatos marcados.
    const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Madrid'}).format(new Date());  // el «hoy» de Madrid, como la página
    // Vista por defecto, fechas, portada y rutas de Amazon: las reglas de la web (bloque <reglas-catalogo> de
    // assets/reading-catalogue.js, global en la página), no una copia: la copia vieja no conocía las rutas (23/12).
    const R=catalogueRules;
    const tabla=R.routeTable((()=>{try{return JSON.parse(document.querySelector('script[data-catalogue-routes]')?.textContent||'null');}catch{return null;}})());
    const facetKeys=[...new Set([...form.querySelectorAll('input[data-facet]')].map(b=>b.dataset.facet))], routeKeys=R.ROUTE_KEYS.filter(k=>facetKeys.includes(k));
    const bounds=c=>{const b=R.bounds(c.dataset);return[b.lower,b.upper];};
    const range=c=>{const n=Number(c.dataset.pages);return !n?'':n<200?'breve':n<400?'media':n<600?'larga':'muy-larga';};
    const prices=c=>(c.dataset.formatPrices||'').split(' ').filter(Boolean).map(x=>x.split(':')).map(([f,v])=>[f,Number(v)]);
    const ok=c=>{
      const [lo,up]=bounds(c);
      if(!R.coverOk(c.dataset,state)||!R.inView(c.dataset,state,today))return false;
      if(state.desde&&!(up&&up>=state.desde))return false;
      if(state.hasta&&!(lo&&lo<=state.hasta))return false;
      if(state.paginas&&range(c)!==state.paginas)return false;
      if(state.precio_min||state.precio_max){const min=state.precio_min?Math.round(state.precio_min*100):0,max=state.precio_max?Math.round(state.precio_max*100):Infinity;
        if(!prices(c).some(([f,v])=>(state.precio_formato?f===state.precio_formato:!state.formato||state.formato.includes(f))&&v>=min&&v<=max))return false;}
      if(!R.routesMatch(R.routesOf(c.dataset,tabla),state,routeKeys))return false;
      for(const k of facetKeys.filter(k=>!routeKeys.includes(k))){const want=state[k];if(!want||!want.length)continue;
        const have=k==='grupo'?R.groups(c.dataset):k==='formato'?(c.dataset.formats||'').split(' '):R.categories(c.dataset);
        if(!want.some(w=>have.includes(w)))return false;}
      return true;
    };
    // El día de hoy y los descuentos (precios del día en el navegador) quedan fuera de la comprobación estricta.
    const edge=c=>bounds(c)[0]===today;
    // Oráculo con el índice completo (en el DOM solo está la página visible, #2383); lo visible, del DOM.
    const idx=window.__qaIndice||(window.__qaIndice=window.__qaFilasDelIndice(await (await fetch(new URL(root.dataset.catalogueIndex||'/recomendaciones/indice-catalogo.json',location.href))).json()));
    const keys=idx.cols.map(k=>k.replace(/-([a-z])/g,(_,ch)=>ch.toUpperCase()));
    const cards=idx.rows.map(r=>{const dataset={};keys.forEach((k,i)=>{if(r[i]!=='')dataset[k]=String(r[i]);});return{dataset};});
    const expected=cards.filter(ok), visible=[...root.querySelectorAll('[data-catalogue-book]')].filter(c=>!c.hidden);
    const announced=Number((root.querySelector('[data-catalogue-count]').textContent.replace(/\./g, '').match(/\d+/)||[0])[0]);
    // Sin resultados, el aviso propone «Quitar «X» · N libros» con la misma clase: no son etiquetas de filtros activos.
    // Poesía o Teatro elegidos desde Novela: el camino de la cascada empieza por el grupo (Novela › Poesía, #2823), una
    // etiqueta de contexto que no es un filtro más. Se descuenta solo esa: una de más sobre las rutas elegidas, con un único «grande».
    const routeChosen=routeKeys.reduce((n,k)=>n+(state[k]?.length||0),0), cascadeChips=root.querySelectorAll('.catalogue-cascade__chip').length;
    const groupLead=state.grande?.length===1&&cascadeChips===routeChosen+1?1:0;
    const chips=root.querySelectorAll('.catalogue-chip:not([data-catalogue-empty] *)').length-groupLead;
    // Como el motor (formatMode): en una vista con ruta propia (Kindle, Audiolibros, Películas, Música) lo que la define no
    // es un filtro que quitar y no lleva etiqueta (activeFilters). Las rutas de Amazon sí cuentan: su camino de la cascada usa .catalogue-chip.
    const routes=(()=>{try{return JSON.parse(root.dataset.catalogueFormatRoutes||'{}');}catch{return {};}})();
    const formatos=state.formato||[], pantallas=state.pantalla||[];
    let mode='';
    if(routes['']&&formatos.length){if(formatos.length===1&&routes[formatos[0]])mode='formato:'+formatos[0];}
    else if(routes['']&&pantallas.length===1&&routes['pantalla:'+pantallas[0]]&&!/^precio_/.test(state.orden||'')&&!Object.keys(state).some(k=>/^precio_/.test(k)&&state[k]))mode='pantalla:'+pantallas[0];
    const active=Object.entries(state).filter(([k,v])=>!(k==='precio_formato'&&!state.precio_min&&!state.precio_max)).reduce((n,[k,v])=>n+(Array.isArray(v)?v.filter(x=>k+':'+x!==mode).length:v?1:0),0);
    return {announced,expected:expected.length,edges:cards.filter(edge).length,wrong:visible.filter(c=>!ok(c)&&!edge(c)).map(c=>c.dataset.title).slice(0,3),
      // Las fichas traídas por la hidratación se rellenan al mostrarse: ninguna visible puede quedar vacía ni con «Novedad» desfasada.
      hollow:visible.filter(c=>!c.querySelector('img.catalogue-book-cover, .pcover')||!c.querySelector('.catalogue-card__ficha')).map(c=>c.dataset.title).slice(0,3),
      badNovelty:visible.filter(c=>{const l=c.querySelector('[data-release-label]');if(!l||l.dataset.releaseFallback!==undefined)return false;const d=(Date.parse(today)-Date.parse(l.dataset.releaseLabel))/864e5;return l.hidden===((d>=0&&d<=30)||d<0);}).map(c=>c.dataset.title).slice(0,3),
      chips,active,clearShown:!root.querySelector('[data-catalogue-clear]').hidden,overflow:document.documentElement.scrollWidth>innerWidth+1};
  },state);

  const baseline=await run({});
  assert.equal(baseline.chips,0); assert.equal(baseline.clearShown,false);
  let checked=0;
  const verify=async(state,parentCount)=>{
    const r=await run(state), label=JSON.stringify(state);
    assert.deepEqual(r.wrong,[],`${label}: fichas visibles que no cumplen`);
    assert.deepEqual(r.hollow,[],`${label}: fichas visibles sin contenido`);
    assert.deepEqual(r.badNovelty,[],`${label}: etiqueta Novedad/Próximamente desfasada`);
    if(!state.descuento) assert.ok(Math.abs(r.announced-r.expected)<=r.edges,`${label}: anuncia ${r.announced}, cumplen ${r.expected}`);
    if(parentCount!=null) assert.ok(r.announced<=parentCount,`${label}: un filtro más no puede sumar libros (${r.announced} > ${parentCount})`);
    // «Publicado y próximos» también es un filtro con etiqueta; «Ya publicados» (por defecto) no.
    assert.equal(r.chips,r.active,`${label}: ${r.chips} etiquetas para ${r.active} filtros`);
    assert.equal(r.clearShown,r.active>0,`${label}: «Eliminar filtros» debe verse solo con filtros`);
    assert.equal(r.overflow,false,`${label}: desborde horizontal`);
    checked++;
    return r.announced;
  };
  const all=(await run({estado:'todos'})).announced;
  for(const s of scenarios.single) await verify(s);
  for(const s of scenarios.combos) await verify(s);
  // Monotonía: cada filtro añadido sobre otro nunca suma.
  for(const k of scenarios.facets){const s={estado:'todos'};const a=await verify(s,all);s.paginas='media';const b=await verify({...s},a);await verify({...s,precio_max:'15'},b);}
  const steps=['1','5','10','25','50'];let prev=all;for(const d of steps)prev=await verify({estado:'todos',descuento:d},prev);
  // «Eliminar todos» deja el catálogo como al cargar.
  await run({estado:'todos',paginas:'media',precio_max:'20',[scenarios.facets[0]]:[]});
  await page.getByRole('button',{name:'Eliminar todos',exact:true}).click();
  const reset=await page.evaluate(()=>{const root=document.querySelector('[data-reading-catalogue]');
    return {announced:Number((root.querySelector('[data-catalogue-count]').textContent.replace(/\./g, '').match(/\d+/)||[0])[0]),chips:root.querySelectorAll('.catalogue-chip').length,
      dirty:[...document.querySelectorAll('[data-catalogue-filters] input[data-facet]:checked')].length+[...document.querySelectorAll('[data-filter]')].filter(f=>f.dataset.filter!=='orden'&&(f.type==='checkbox'?f.checked:f.value)).length};});
  assert.deepEqual(reset,{announced:baseline.announced,chips:0,dirty:0},'«Eliminar todos» no dejó el catálogo como al cargar');
  assert.deepEqual(errors,[],'errores de JavaScript');
  console.log(`PASS matriz de filtros: ${checked} combinaciones (${scenarios.single.length} opciones sueltas), orden lógico, etiquetas y «Eliminar todos».`);
} finally { await browser.close(); }
