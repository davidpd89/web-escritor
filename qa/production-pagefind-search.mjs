import assert from 'node:assert/strict';
import { assertProductionRelease } from './production-release-marker.mjs';
import { chromium } from 'playwright';

const O=(process.env.SITE_BASE_URL||'https://davidportodiaz.com').replace(/\/$/,'');
const S=(process.env.EXPECTED_RELEASE_SHA||'').trim();
const failures=[];

async function retryFetch(url){
  let last;
  for(let i=0;i<3;i++){
    try{
      const r=await fetch(url,{headers:{'cache-control':'no-cache','user-agent':'david-porto-production-pagefind/1.0'},signal:AbortSignal.timeout(15000)});
      if(r.status!==429&&(r.status<500||r.status>599)) return r;
      last=new Error('transient HTTP '+r.status+' '+url);
    }catch(e){last=e}
    await new Promise(r=>setTimeout(r,700*(i+1)));
  }
  throw last;
}
// Compara el build de S con producción: si otro despliegue lo sustituyó, no hay nada que comparar (08/12).
if((await assertProductionRelease({origin:O,sha:S,label:'pagefind-search'})||{}).superseded) process.exit(0);

// Durante un deploy Pages puede servir pagefind.js y trozos del índice de versiones distintas
// (o un 503): la búsqueda devuelve cero resultados o «invalid gzip data». Se repite el audit
// completo en un contexto limpio; un fallo persistente sigue fallando con su causa.
const ATTEMPTS=3;
const RETRY_DELAY=Number(process.env.PAGEFIND_RETRY_DELAY_MS||20000);
async function audit(browser){
  const context=await browser.newContext({viewport:{width:1280,height:800},reducedMotion:'reduce'});
  try{
  const page=await context.newPage();
  await page.route(/(?:gc\.zgo\.at|goatcounter\.com|metricool\.com|clarity\.ms|c\.bing\.com)/,r=>r.abort());
  const errors=[];
  page.on('pageerror',e=>errors.push(String(e)));
  const nav=await page.goto(`${O}/?qa_live_pagefind=1`,{waitUntil:'domcontentloaded',timeout:25000});
  assert.equal(nav?.status(),200,'home navigation failed');

  const pf=await page.request.get(`${O}/pagefind/pagefind.js?qa_live_pagefind=1`);
  assert.equal(pf.status(),200,'deployed pagefind.js missing');
  assert.match((pf.headers()['content-type']||'').toLowerCase(),/(javascript|text\/plain)/,'pagefind.js wrong MIME');

  async function search(query){
    return page.evaluate(async q=>{
      const pagefind=await import('/pagefind/pagefind.js');
      const result=await pagefind.search(q);
      return Promise.all((result.results||[]).slice(0,10).map(async r=>{
        const d=await r.data();
        return {url:d.url,title:d.meta?.title||'',excerpt:d.excerpt||'',score:r.score};
      }));
    },query);
  }

  const cases=[
    ['Las manecillas del recuerdo',/\/las-manecillas-del-recuerdo\//],
    ['Samuel entre mundos',/\/(libros\/samuel-entre-mundos|fragmento)\//],
    ['editoriales',/\/editoriales\//],
    ['convocatorias',/\/convocatorias-escritores\//],
    ['contador de palabras',/\/herramientas\/contador-palabras\//],
  ];
  for(const [q,re] of cases){
    const results=await search(q);
    assert.ok(results.length>0,`"${q}" returned zero results`);
    assert.ok(results.some(x=>re.test(x.url)),`"${q}" missing expected destination: ${JSON.stringify(results)}`);
    assert.ok(results.every(x=>x.url.startsWith('/')&&!x.url.startsWith('//')),`"${q}" returned non-local URL`);
    assert.ok(results.every(x=>x.title.trim()),`"${q}" returned empty title`);
    for(const x of results.slice(0,3)){
      const r=await retryFetch(new URL(x.url,O));
      assert.equal(r.status,200,`search result is not live: ${x.url}`);
    }
  }

  const plain=await search('fantasia');
  const accented=await search('fantasía');
  assert.ok(plain.length>0&&accented.length>0,'accent variants must both return results');
  assert.ok(plain.some(a=>accented.some(b=>a.url===b.url)),'accent variants should share at least one destination');

  const zero=await search('zzqqwwjjkk99inexistente');
  // Pagefind casa por prefijo: una palabra de una o dos letras del corpus («generación Z») sale
  // con «zzqq…». Eso no es una búsqueda rota; sí lo es resaltar una palabra real del índice.
  // Cuántas páginas tienen esa letra suelta crece con el catálogo («Dragon Ball Z», «de la A a la Z»):
  // no se cuenta, se exige que cada resultado venga solo de ese prefijo corto.
  const marks=x=>(x.excerpt.match(/<mark>[^<]*<\/mark>/g)||[]).map(m=>m.replace(/<\/?mark>|[^\p{L}\p{N}]/gu,''));
  const real=zero.filter(x=>marks(x).some(m=>m.length>2));
  const unexplained=zero.filter(x=>!marks(x).some(m=>m.length>0&&m.length<=2));
  assert.deepEqual(unexplained.map(x=>x.url),[],'nonsense query returned results without a short prefix match');
  assert.equal(real.length,0,'nonsense query must return zero results: '+JSON.stringify(real.map(x=>x.url+' '+x.excerpt.slice(0,160))));

  for(const q of ['política de privacidad datos personales','aviso legal responsabilidad']){
    const results=await search(q);
    assert.equal(results.some(x=>x.url==='/privacidad'||x.url==='/aviso-legal'),false,`noindex/legal page leaked for "${q}"`);
  }
  const gated=await search('dónde empieza la jaula');
  assert.equal(gated.some(x=>x.url.includes('donde-empieza-la-jaula')),false,'gated route leaked into production search');
  assert.deepEqual(errors,[],'page errors: '+errors.join(' | '));
  }finally{
    await context.close();
  }
}

const browser=await chromium.launch({headless:true});
try{
  for(let attempt=1;attempt<=ATTEMPTS;attempt++){
    try{
      await audit(browser);
      if(attempt>1) console.log(`production Pagefind recovered on attempt ${attempt}`);
      failures.length=0;
      break;
    }catch(e){
      failures.push(`attempt ${attempt}: ${String(e?.message||e)}`);
      if(attempt<ATTEMPTS){
        console.warn(`production Pagefind attempt ${attempt} failed, retrying: ${String(e?.message||e).split('\n')[0]}`);
        await new Promise(r=>setTimeout(r,RETRY_DELAY));
      }
    }
  }
}finally{
  await browser.close();
}
assert.deepEqual(failures,[],failures.join('\n'));
console.log('PASS production Pagefind: deployed index, ranking smoke, accents, exclusions and live result URLs');
