import assert from 'node:assert/strict';
import { assertProductionRelease } from './production-release-marker.mjs';
import { expectedPublished, readPublished } from './lib/cover-store-view.mjs';
import fs from 'node:fs';
import { sinBloqueCloudflare } from './lib/robots-cloudflare.mjs';
import { comprobar404 } from './lib/real-404.mjs';
import { auditUrl, fetchWithBackoff } from './production-fetch.mjs';
import { childName, parseSitemap } from './sitemap-urls.mjs';
import { scopePages } from './lib/audit-scope.mjs';

const ORIGIN=(process.env.SITE_BASE_URL||'https://davidportodiaz.com').replace(/\/$/,'');
const SHA=(process.env.EXPECTED_RELEASE_SHA||'').trim().toLowerCase();
const read=p=>readPublished(p);
const norm=s=>String(s||'').replace(/\r\n?/g,'\n').trim();
const strip=s=>norm(String(s||'').replace(/<script\b[\s\S]*?<\/script>/gi,' ').replace(/<style\b[\s\S]*?<\/style>/gi,' ').replace(/<[^>]*>/g,' ').replace(/\s+/g,' '));
const title=h=>strip(h.match(/<title\b[^>]*>([\s\S]*?)<\/title>/i)?.[1]||'');
const h1=h=>strip(h.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1]||'');
const canonical=h=>[...(h.match(/<link\b[^>]*>/gi)||[])].find(x=>/rel=["'][^"']*canonical/i.test(x))?.match(/href=["']([^"']+)/i)?.[1]||'';
const noindex=h=>/name=["']robots["'][^>]*content=["'][^"']*noindex/i.test(h);
const metaRefresh=h=>/<meta\b[^>]*http-equiv=["']refresh["']/i.test(h);
const htmlLang=h=>h.match(/<html\b[^>]*\blang=["']([^"']+)/i)?.[1]||'';
const canonicalUrl=u=>{const v=String(u||'').trim();return v===ORIGIN?ORIGIN+'/':v};

async function get(route){
  return fetchWithBackoff(auditUrl(route,ORIGIN),{redirect:'follow',headers:{'cache-control':'no-cache','user-agent':'david-porto-global-production-integrity/1.0'}});
}
function getWith(route,opts){
  return fetchWithBackoff(auditUrl(route,ORIGIN),{redirect:'follow',headers:{'cache-control':'no-cache','user-agent':'david-porto-global-production-integrity/1.0'}},opts);
}
async function pool(xs,n,fn){
  let i=0;
  await Promise.all(Array.from({length:n},async()=>{
    while(true){
      const k=i++;
      if(k>=xs.length) return;
      await fn(xs[k],k);
    }
  }));
}

// Compara el build de SHA con producción: si otro despliegue lo sustituyó, no hay nada que comparar (08/12).
if((await assertProductionRelease({origin:ORIGIN,sha:SHA,label:'global-integrity-audit'})||{}).superseded) process.exit(0);

const registry=JSON.parse(read('data/content-registry.json'));
const defs=registry.defaults||{};
const entries=registry.entries.map(x=>({...defs,...x}));
const pages=scopePages(entries.filter(x=>x.status==='public'&&String(x.sourceFile||'').endsWith('.html')),{label:'global-integrity-audit'}).filter(x=>!metaRefresh(read(x.sourceFile)));

const failures=[];
// Clase de fallo «red»: un timeout o error de red sin respuesta HTTP no es un defecto de la página. Se aparta y se
// reintenta al final en serie con más plazo; solo cuenta como fallo si tampoco responde así (04/12: 1 timeout entre
// ~18.000 rutas tumbaba la auditoría y el mensaje ni siquiera decía qué URL era).
const networkRetry=[];
const isNetworkError=e=>e?.name==='TimeoutError'||e?.name==='AbortError'||(e instanceof TypeError&&/fetch failed|network/i.test(e.message));
async function checkPage(x,fetchOpts){
  try{
    const local=expectedPublished(read(x.sourceFile),{html:true});  // vista publicada (portadas del almacén)
    const r=await (fetchOpts?getWith(x.url,fetchOpts):get(x.url));
    assert.equal(r.status,200,x.url+' status');
    const ct=(r.headers.get('content-type')||'').toLowerCase();
    assert.match(ct,/text\/html|application\/xhtml\+xml/,x.url+' content-type '+ct);

    const final=new URL(r.url);
    assert.equal(final.origin,ORIGIN,x.url+' origin redirect');
    assert.equal(final.pathname,new URL(x.url,ORIGIN).pathname,x.url+' path redirect');

    const body=r.body;
    assert.ok(body.length>300,x.url+' suspiciously small HTML');
    assert.equal(title(body),title(local),x.url+' title drift');
    assert.equal(h1(body),h1(local),x.url+' h1 drift');
    assert.equal(htmlLang(body),htmlLang(local),x.url+' lang drift');

    const lc=canonical(local), pc=canonical(body);
    if(lc||pc) assert.equal(pc,lc,x.url+' canonical drift');
    if(x.searchIndex) assert.equal(noindex(body),false,x.url+' accidental noindex');

    const visible=strip(body);
    assert.ok(visible.length>80,x.url+' soft-empty visible content');
    // «404» solo cuenta en título/h1 y solo si la build local no lo lleva: en títulos de libros es dato de catálogo
    // («Infancia, adolescencia, juventud (404 El Acantilado)», «36.404 sospechosos»; deep audit 2026-11-08 y 09).
    const heads=s=>title(s)+' '+h1(s);
    if(!/\b404\b/.test(heads(local))) assert.doesNotMatch(heads(body),/\b404\b/,x.url+' soft-404 signal (title/h1)');
    assert.doesNotMatch(visible,/página no encontrada|page not found/i,x.url+' soft-404 signal');
    assert.ok(!/id=["']not-found-title["']/.test(body),x.url+' soft-404 signal (404 shell)');
  }catch(e){
    if(!fetchOpts&&isNetworkError(e)) networkRetry.push(x);
    else failures.push(x.url+': '+String(e?.message||e));
  }
}
await pool(pages,12,x=>checkPage(x,null));
for(const x of networkRetry) await checkPage(x,{attempts:3,timeoutMs:60000});
if(networkRetry.length) console.log('Reintentadas por red en serie: '+networkRetry.length+' ('+networkRetry.slice(0,5).map(x=>x.url).join(', ')+')');

for(const [route,file] of [
  ['/robots.txt','robots.txt'],
  ['/manifest.json','manifest.json'],
  ['/service-worker.js','service-worker.js'],
  ['/humans.txt','humans.txt'],
  ['/llms.txt','llms.txt'],
  ['/llms-full.txt','llms-full.txt'],
]){
  const r=await get(route);
  assert.equal(r.status,200,route+' status');
  const publicado=route==='/robots.txt'?sinBloqueCloudflare(r.body):r.body;  // Cloudflare antepone su bloque
  assert.equal(norm(publicado),norm(expectedPublished(read(file),{html:/\.html$/.test(file)})),route+' differs from repository release');
}

const prodSitemap=await get('/sitemap.xml');
assert.equal(prodSitemap.status,200,'sitemap production status');
// sitemap.xml es un indice de hijos sitemap-<grupo>.xml: se comparan las URLs de todos los hijos.
const localLocs=(await parseSitemap(read('sitemap.xml'),loc=>read(childName(loc)))).map(canonicalUrl);
const prodLocs=(await parseSitemap(prodSitemap.body,async loc=>{
  const r=await get('/'+childName(loc));
  assert.equal(r.status,200,'sitemap child production status '+loc);
  return r.body;
})).map(canonicalUrl);
assert.deepEqual(prodLocs,localLocs,'production sitemap differs from repository sitemap');
const enSitemap=new Set(prodLocs);  // con `includes` eran 67.000 × 67.000 comparaciones
assert.equal(enSitemap.size,prodLocs.length,'duplicate production sitemap URLs');

for(const x of entries.filter(x=>x.status==='public'&&x.sitemap)){
  assert.ok(enSitemap.has(new URL(x.url,ORIGIN).href),'production sitemap missing '+x.url);
}

const infra=[];
for(const badRoute of ['/__qa-global-missing__','/editoriales/__qa-global-missing__/','/convocatorias-escritores/__qa-global-missing__/']){
  const c=comprobar404(badRoute,await get(badRoute));
  if(c.infra) infra.push(c.infra);
  if(c.error) failures.push(c.error);
}
for(const x of infra) console.log('::error::'+x);

assert.deepEqual(failures,[],failures.slice(0,40).join('\n'));
if(infra.length){
  console.error('INFRA: la plataforma no sirvió las rutas 404 (cupo o límite de Cloudflare); no es un fallo de la web');
  process.exit(75);
}
console.log('PASS global production integrity: '+pages.length+' public HTML routes + sitemap + real 404 semantics');
