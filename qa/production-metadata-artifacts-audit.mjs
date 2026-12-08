import assert from 'node:assert/strict';
import { assertProductionRelease } from './production-release-marker.mjs';
import { expectedPublished, readPublished } from './lib/cover-store-view.mjs';
import fs from 'node:fs';
import { auditUrl, fetchWithBackoff } from './production-fetch.mjs';
import { sitemapChildren } from './sitemap-urls.mjs';
import { scopePages } from './lib/audit-scope.mjs';

const ORIGIN=(process.env.SITE_BASE_URL||'https://davidportodiaz.com').replace(/\/$/,'');
const SHA=(process.env.EXPECTED_RELEASE_SHA||'').trim().toLowerCase();
const read=p=>readPublished(p);
const norm=s=>String(s||'').replace(/\r\n?/g,'\n').trim();

function attrs(tag){
  const out={};
  for(const m of tag.matchAll(/([:\w-]+)\s*=\s*(["'])(.*?)\2/gs)) out[m[1].toLowerCase()]=m[3];
  return out;
}
function meta(html,key,value){
  for(const tag of html.match(/<meta\b[^>]*>/gi)||[]){
    const a=attrs(tag);
    if((a[key]||'').toLowerCase()===value.toLowerCase()) return a.content||'';
  }
  return '';
}
function canonical(html){
  for(const tag of html.match(/<link\b[^>]*>/gi)||[]){
    const a=attrs(tag);
    if((a.rel||'').toLowerCase().split(/\s+/).includes('canonical')) return a.href||'';
  }
  return '';
}
function robots(html){
  return meta(html,'name','robots').toLowerCase().split(',').map(x=>x.trim()).filter(Boolean).sort();
}
function jsonld(html,label){
  const docs=[];
  let i=0;
  for(const m of html.matchAll(/<script\b[^>]*type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi)){
    i++;
    try{docs.push(JSON.parse(m[1]))}catch(e){throw new Error(`${label}: invalid JSON-LD #${i}: ${e.message}`)}
  }
  return docs;
}
async function request(route){
  const u=new URL(route,ORIGIN);
  return fetchWithBackoff(auditUrl(u,ORIGIN),{redirect:'follow',headers:{'cache-control':'no-cache','user-agent':'david-porto-production-metadata-artifacts/1.0'}});
}
async function pool(xs,n,fn){
  let i=0;
  await Promise.all(Array.from({length:n},async()=>{
    while(true){
      const k=i++;
      if(k>=xs.length)return;
      await fn(xs[k]);
    }
  }));
}

// Compara el build de SHA con producción: si otro despliegue lo sustituyó, no hay nada que comparar (08/12).
if((await assertProductionRelease({origin:ORIGIN,sha:SHA,label:'metadata-artifacts-audit'})||{}).superseded) process.exit(0);

const registry=JSON.parse(read('data/content-registry.json'));
const defs=registry.defaults||{};
const pages=scopePages(registry.entries.map(x=>({...defs,...x}))
  .filter(x=>x.status==='public'&&String(x.sourceFile||'').endsWith('.html')),{label:'metadata-artifacts-audit'});

const fields=[
  ['name','description'],
  ['name','robots'],
  ['property','og:title'],
  ['property','og:description'],
  ['property','og:url'],
  ['property','og:type'],
  ['property','og:image'],
  ['name','twitter:card'],
  ['name','twitter:title'],
  ['name','twitter:description'],
  ['name','twitter:image'],
];
const failures=[];
const socialImages=new Set();
await pool(pages,10,async x=>{
  try{
    const local=read(x.sourceFile);
    const prod=await request(x.url);
    assert.equal(prod.status,200,`${x.url}: HTTP ${prod.status}`);
    const ct=(prod.headers.get('content-type')||'').toLowerCase();
    assert.match(ct,/text\/html|application\/xhtml\+xml/,`${x.url}: HTML content-type ${ct}`);

    assert.equal(canonical(prod.body),canonical(local),`${x.url}: canonical drift`);
    assert.deepEqual(robots(prod.body),robots(local),`${x.url}: robots drift`);
    for(const [kind,key] of fields){
      assert.equal(meta(prod.body,kind,key),meta(local,kind,key),`${x.url}: ${key} drift`);
    }
    assert.deepEqual(jsonld(prod.body,x.url),jsonld(local,x.sourceFile),`${x.url}: JSON-LD drift`);

    const c=canonical(prod.body);
    const og=meta(prod.body,'property','og:url');
    if(c&&og) assert.equal(og,c,`${x.url}: og:url differs from canonical`);
    for(const [kind,key] of [['property','og:image'],['name','twitter:image']]){
      const v=meta(prod.body,kind,key);
      if(v){
        assert.doesNotThrow(()=>new URL(v),`${x.url}: invalid ${key}`);
        if(new URL(v).origin===ORIGIN) socialImages.add(new URL(v).pathname);
      }
    }
  }catch(e){failures.push(String(e?.message||e))}
});

async function binary(route){
  const u=new URL(route,ORIGIN);
  return fetchWithBackoff(auditUrl(u,ORIGIN),{headers:{'cache-control':'no-cache','user-agent':'david-porto-production-social-image/1.0'}},{read:'buffer'});
}
// Una imagen por libro (miles): GitHub Pages limita el ritmo y, aun tras el backoff de production-fetch, alguna
// sigue en 429. Un 429 dice que el host frena, no que la imagen falte: queda «sin comprobar». Solo falla si
// el host deja sin comprobar una parte apreciable (más del 2 %, mínimo 5); cualquier otro estado sí falla.
const throttled=[];
await pool([...socialImages],4,async route=>{
  try{
    const r=await binary(route);
    if(r.status===429){throttled.push(route);return}
    assert.equal(r.status,200,`${route}: social image HTTP ${r.status}`);
    assert.match((r.headers.get('content-type')||'').toLowerCase(),/^image\//,`${route}: social image content-type`);
    assert.ok(r.body.length>1024,`${route}: social image suspiciously small (${r.body.length} bytes)`);
  }catch(e){failures.push(String(e?.message||e))}
});

const artifacts=[
  {route:'/manifest.json',file:'manifest.json',type:/application\/(?:manifest\+json|json)|text\/json/i,validate:b=>JSON.parse(b)},
  {route:'/sitemap.xml',file:'sitemap.xml',type:/(?:application|text)\/xml/i,validate:b=>assert.match(b,/<(?:urlset|sitemapindex)\b/i)},
  // Hijos del indice sitemap.xml: cada uno debe servirse identico a la release.
  ...sitemapChildren('.').map(f=>({route:'/'+f,file:f,type:/(?:application|text)\/xml/i,validate:b=>assert.match(b,/<urlset\b/i)})),
  {route:'/editoriales-sitemap.xml',file:'editoriales-sitemap.xml',type:/(?:application|text)\/xml/i,validate:b=>assert.match(b,/<urlset\b/i)},
  {route:'/cuaderno/feed.xml',file:'cuaderno/feed.xml',type:/(?:application|text)\/(?:atom\+)?xml/i,validate:b=>assert.match(b,/<(?:feed|rss)\b/i)},
  {route:'/convocatorias-escritores/deadlines.ics',file:'convocatorias-escritores/deadlines.ics',type:null,validate:b=>{assert.match(b,/BEGIN:VCALENDAR/);assert.match(b,/END:VCALENDAR/)}},
  {route:'/convocatorias-escritores/opportunities.json',file:'convocatorias-escritores/opportunities.json',type:/application\/json|text\/json/i,validate:b=>JSON.parse(b)},
  {route:'/editoriales/editoriales-data.json',file:'editoriales/editoriales-data.json',type:/application\/json|text\/json/i,validate:b=>JSON.parse(b)},
];
for(const a of artifacts){
  const r=await request(a.route);
  assert.equal(r.status,200,`${a.route}: HTTP ${r.status}`);
  const ct=(r.headers.get('content-type')||'').toLowerCase();
  assert.doesNotMatch(ct,/text\/html/,`${a.route}: artifact served as HTML`);
  if(a.type) assert.match(ct,a.type,`${a.route}: unexpected content-type ${ct}`);
  a.validate(r.body);
  assert.equal(norm(r.body),norm(expectedPublished(read(a.file),{html:/\.html$/.test(a.file)})),`${a.route}: production artifact differs from release`);
}

const maxThrottled=Math.max(5,Math.ceil(socialImages.size*0.02));
if(throttled.length>maxThrottled) failures.push(`GitHub Pages dejó en 429 ${throttled.length} de ${socialImages.size} imágenes sociales (tope ${maxThrottled}): ${throttled.slice(0,10).join(', ')}`);
else if(throttled.length) console.log(`WARN ${throttled.length} imágenes sociales sin comprobar por 429 del host (tope ${maxThrottled}): ${throttled.slice(0,10).join(', ')}`);
assert.deepEqual(failures,[],failures.slice(0,60).join('\n'));
console.log(`PASS production metadata/artifacts: ${pages.length} public HTML routes + ${socialImages.size} social images + ${artifacts.length} non-HTML artifacts`);
