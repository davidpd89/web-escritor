import assert from 'node:assert/strict';
import fs from 'node:fs';
import { chromium } from 'playwright';
import { assertProductionRelease } from './production-release-marker.mjs';
import { rutaCanonica } from './lib/ruta-canonica.mjs';

const O=(process.env.SITE_BASE_URL||'https://davidportodiaz.com').replace(/\/$/,'');
const S=(process.env.EXPECTED_RELEASE_SHA||'').trim();
const registry=JSON.parse(fs.readFileSync('data/content-registry.json','utf8'));
const defs=registry.defaults||{};

// Sin await de nivel superior: el parser de DeepSource no lo admite en .mjs (#1826).
async function main(){
await assertProductionRelease({origin:O,sha:S,label:'pagefind-coverage'});

const candidates=registry.entries.map(x=>({...defs,...x}))
  .filter(x=>x.status==='public'&&x.searchIndex&&String(x.sourceFile||'').endsWith('.html')&&!String(x.url||'').includes('#'))
  .filter(x=>String(x.label||'').trim().length>=12&&String(x.label||'').trim().split(/\s+/).length>=2);

function score(s){let h=2166136261;for(const ch of String(s)){h^=ch.codePointAt(0);h=Math.imul(h,16777619)}return h>>>0}
const byTerritory=new Map();
for(const x of candidates){const k=x.territory||'sin-territorio';if(!byTerritory.has(k))byTerritory.set(k,[]);byTerritory.get(k).push(x)}
const sample=[];
for(const [territory,items] of [...byTerritory].sort(([a],[b])=>a.localeCompare(b))){
  const picked=[...items].sort((a,b)=>score(a.id)-score(b.id)).slice(0,Math.min(4,items.length));
  sample.push(...picked.map(x=>({...x,territory})));
}
assert.ok(sample.length>=12,`Pagefind distributed sample too small: ${sample.length}`);

// Cobertura = la página está en el índice y su propia etiqueta la encuentra. El puesto no es cobertura: con 18.000
// páginas, «Editorial La Calle» quedaba en el 33 tras fichas tituladas «La calle…» y el empleado llevaba noches en
// rojo sin que faltara nada (05/12). Se recorre todo el resultado; quedar fuera de los TOP primeros solo avisa.
const TOP=20, MAX_RESULTS=1500;
const browser=await chromium.launch({headless:true});
const failures=[], lowRank=[];
try{
  const context=await browser.newContext({viewport:{width:1280,height:800},reducedMotion:'reduce'});
  const page=await context.newPage();
  await page.route(/(?:gc\.zgo\.at|goatcounter\.com|metricool\.com|clarity\.ms|c\.bing\.com)/,r=>r.abort());
  const nav=await page.goto(`${O}/?qa_pagefind_coverage=${encodeURIComponent(S||'live')}`,{waitUntil:'domcontentloaded',timeout:25000});
  assert.equal(nav?.status(),200,'Pagefind coverage bootstrap failed');
  for(const x of sample){
    try{
      const expected=rutaCanonica(x.url,O);
      const {total,rank,top}=await page.evaluate(async ([query,expected,TOP,MAX])=>{
        const canon=u=>{let p=new URL(u,location.origin).pathname.replace(/\/index\.html$/,'/').replace(/\.html$/,'');if(p.length>1)p=p.replace(/\/+$/,'');return p||'/'};
        const pagefind=await import('/pagefind/pagefind.js');
        const all=(await pagefind.search(query)).results||[];
        const urls=[];
        for(let i=0;i<Math.min(all.length,MAX);i+=50){
          urls.push(...await Promise.all(all.slice(i,i+50).map(async r=>(await r.data()).url)));
          const hit=urls.findIndex(u=>canon(u)===expected);
          if(hit>=0)return {total:all.length,rank:hit,top:[]};
        }
        return {total:all.length,rank:-1,top:urls.slice(0,TOP)};
      },[x.label,expected,TOP,MAX_RESULTS]);
      assert.ok(rank>=0,`${x.territory}/${x.id}: search for "${x.label}" missing ${expected} among ${total} results; top: ${top.map(u=>new URL(u,O).pathname).join(', ')}`);
      if(rank>=TOP)lowRank.push(`${x.territory}/${x.id}: "${x.label}" -> ${expected} at #${rank+1} of ${total}`);
    }catch(e){failures.push(String(e?.message||e))}
  }
  await context.close();
}finally{await browser.close()}

for(const w of lowRank)console.log(`::warning title=Pagefind ranking::${w}`);
assert.deepEqual(failures,[],failures.join('\n'));
console.log(`PASS production Pagefind distributed coverage: ${sample.length} pages across ${byTerritory.size} territories`);
}

main().catch(e=>{console.error(e);process.exitCode=1});
