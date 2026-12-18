import assert from 'node:assert/strict';
import { expectedPublished, readPublished } from './lib/cover-store-view.mjs';
import fs from 'node:fs';
import { releaseAuditDay, siteCivilDate } from './site-civil-clock.mjs';
import { assertProductionRelease } from './production-release-marker.mjs';
import { childName, parseSitemap } from './sitemap-urls.mjs';

const ROOT=process.cwd();
const ORIGIN=(process.env.SITE_BASE_URL||'https://davidportodiaz.com').replace(/\/$/,'');
const SHA=(process.env.EXPECTED_RELEASE_SHA||'').trim().toLowerCase();
const REAL_TODAY=siteCivilDate();
const read=p=>readPublished(p);
const json=p=>JSON.parse(read(p));
const norm=s=>String(s||'').replace(/\r\n?/g,'\n').trim();
const text=s=>norm(String(s||'').replace(/<[^>]*>/g,' ').replace(/\s+/g,' '));
const title=h=>text(h.match(/<title\b[^>]*>([\s\S]*?)<\/title>/i)?.[1]);
const h1=h=>text(h.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1]);
const canonical=h=>[...(h.match(/<link\b[^>]*>/gi)||[])].find(x=>/rel=["'][^"']*canonical/i.test(x))?.match(/href=["']([^"']+)/i)?.[1]||'';
const locs=x=>[...x.matchAll(/<loc>(.*?)<\/loc>/gis)].map(m=>m[1].trim());
const days=(a,b)=>(Date.parse(a+'T00:00:00Z')-Date.parse(b+'T00:00:00Z'))/86400000;

async function get(route){
  const u=new URL(route,ORIGIN);u.searchParams.set('__qa',SHA||REAL_TODAY);
  const r=await fetch(u,{redirect:'follow',headers:{'cache-control':'no-cache','user-agent':'david-porto-postdeploy-audit/1.0'},signal:AbortSignal.timeout(15000)});
  return {status:r.status,body:await r.text(),url:r.url,headers:r.headers};
}
async function retry(route){let last,e;for(let i=0;i<4;i++){try{last=await get(route);if(last.status!==429&&(last.status<500||last.status>599))return last;e=null}catch(x){e=x}if(i<3)await new Promise(r=>setTimeout(r,800*(i+1)))}if(last)return last;throw e}
async function exact(route,file,isJson=false){const r=await retry(route);assert.equal(r.status,200,route);if(isJson)assert.deepEqual(JSON.parse(r.body),JSON.parse(expectedPublished(read(file))),route);else assert.equal(norm(r.body),norm(expectedPublished(read(file),{html:/\.html$/.test(file)})),route);return r}
async function pool(xs,n,fn){let i=0;await Promise.all(Array.from({length:n},async()=>{while(i<xs.length){const x=xs[i++];await fn(x)}}))}

if(SHA)await assertProductionRelease({origin:ORIGIN,sha:SHA,label:'professional-resources'});

// Día de la auditoría = el día de Madrid con el que se construyó lo publicado (/version.json «hoy»), no el reloj al
// ejecutar: si la medianoche cae entre el despliegue y esta auditoría, el radar publicado sigue siendo correcto para su día.
// Sin version.json legible se usa el reloj real. Ver releaseAuditDay para el límite de frescura (hoy o ayer).
const versionRes=await retry('/version.json');
const TODAY=releaseAuditDay(versionRes.status===200?JSON.parse(versionRes.body).hoy:undefined);

// Press-media contract: production must serve the exact prensa source from the
// audited release, and every high-resolution media request must use the single
// restricted Google Drive kit instead of the legacy email flow.
const PRESS_MEDIA_DRIVE='https://drive.google.com/drive/folders/16DoCPC-s5ySXzxHwQX-6O6QOJ6FzXnMz?usp=sharing';
const pressHtml=(await exact('/prensa','prensa.html')).body;
assert.equal(pressHtml.split(PRESS_MEDIA_DRIVE).length-1,5,'prensa: deben existir exactamente 5 accesos al kit privado de Drive');
assert.doesNotMatch(pressHtml,/bajo petici[oó]n/i,'prensa: reapareció copy legacy de petición por email');
assert.doesNotMatch(pressHtml,/solicitar (?:foto|fotos|portada)[^<]{0,80}alta resoluci[oó]n/i,'prensa: reapareció CTA legacy de assets por email');
const authorPress=JSON.parse((await exact('/press-kit/david-porto-diaz.json','press-kit/david-porto-diaz.json',true)).body);
const manecillasPress=JSON.parse((await exact('/press-kit/las-manecillas-del-recuerdo.json','press-kit/las-manecillas-del-recuerdo.json',true)).body);
const samuelPress=JSON.parse((await exact('/press-kit/samuel-entre-mundos.json','press-kit/samuel-entre-mundos.json',true)).body);
assert.equal(authorPress.contact?.mediaAssets,PRESS_MEDIA_DRIVE,'press-kit autor: mediaAssets no apunta al kit privado');
assert.equal(manecillasPress.press?.mediaAssets,PRESS_MEDIA_DRIVE,'press-kit Manecillas: mediaAssets no apunta al kit privado');
assert.equal(samuelPress.press?.mediaAssets,PRESS_MEDIA_DRIVE,'press-kit Samuel: mediaAssets no apunta al kit privado');

const ed=JSON.parse((await exact('/editoriales/editoriales-data.json','editoriales/editoriales-data.json',true)).body);
assert.ok(ed.publishers.length>=100,`editorial corpus too small: ${ed.publishers.length}`);
const radar=JSON.parse((await exact('/convocatorias-escritores/opportunities.json','convocatorias-escritores/opportunities.json',true)).body);
// generated_for solo cambia cuando el reloj altera el contenido (radar-clock-refresh no regenera si nada cambia);
// la vigencia real la acotan abajo los plazos vencidos y verified_at.
assert.ok(radar.generated_for<=TODAY,`generated_for in the future ${radar.generated_for}`);
for(const x of radar.items){assert.ok(x.deadline>=TODAY,`${x.id}: expired ${x.deadline}`);assert.ok(x.verified_at<=TODAY&&days(TODAY,x.verified_at)<=30,`${x.id}: stale verification`)}
for(const x of radar.watchlist||[])assert.ok(x.verified_at<=TODAY&&days(TODAY,x.verified_at)<=30,`${x.id}: stale watch`);
// RFC 5545 §3.1: las líneas de más de 75 octetos se pliegan (CRLF + espacio o tabulador). Se despliegan antes de
// buscar propiedades: un UID largo (dramaturgia-…-fit-cadiz-2026@…) partido en dos tumbaba la auditoría el 10/12.
const ics=(await exact('/convocatorias-escritores/deadlines.ics','convocatorias-escritores/deadlines.ics')).body.replace(/\r\n/g,'\n').replace(/\n[ \t]/g,'');
assert.equal((ics.match(/BEGIN:VEVENT/g)||[]).length,radar.items.length,'ICS count');
for(const x of radar.items){assert.ok(ics.includes(`UID:${x.id}@davidportodiaz.com`),`ICS UID ${x.id}`);assert.ok(ics.includes(`DTSTART;VALUE=DATE:${x.deadline.replaceAll('-','')}`),`ICS date ${x.id}`)}

const reg=json('data/content-registry.json'),defs=reg.defaults||{};
const routes=reg.entries.map(x=>({...defs,...x})).filter(x=>x.status==='public'&&/^(editoriales\/|convocatorias-escritores\/|metodologia-editorial\/)/.test(x.sourceFile||'')&&(x.sourceFile||'').endsWith('.html'));
const failures=[];
await pool(routes,10,async x=>{try{const r=await retry(x.url);assert.equal(r.status,200,x.url);const local=expectedPublished(read(x.sourceFile),{html:true});assert.equal(title(r.body),title(local),`${x.url} title`);assert.equal(canonical(r.body),canonical(local),`${x.url} canonical`);assert.equal(h1(r.body),h1(local),`${x.url} h1`);assert.match(r.body,/<html\b[^>]*lang=["']es["']/i,`${x.url} lang`);assert.doesNotMatch(r.body,/name=["']robots["'][^>]*content=["'][^"']*noindex/i,`${x.url} noindex`)}catch(e){failures.push(e.message)}});
assert.deepEqual(failures,[],failures.join('\n'));

const es=await retry('/editoriales-sitemap.xml');assert.equal(es.status,200);assert.deepEqual(locs(es.body),locs(read('editoriales-sitemap.xml')),'editorial sitemap');
const sm=await retry('/sitemap.xml');assert.equal(sm.status,200);const all=(await parseSitemap(sm.body,async loc=>{const r=await retry('/'+childName(loc));assert.equal(r.status,200,`sitemap child ${loc}`);return r.body})).map(x=>x.trim());assert.equal(new Set(all).size,all.length,'duplicate sitemap URLs');for(const x of routes)assert.ok(all.includes(new URL(x.url,ORIGIN).href),`sitemap missing ${x.url}`);
await exact('/llms.txt','llms.txt');await exact('/llms-full.txt','llms-full.txt');
for(const p of ['/editoriales','/convocatorias-escritores','/metodologia-editorial']){const r=await retry(p);assert.equal(r.status,200);assert.equal(new URL(r.url).pathname,p+'/')}
const miss=await retry('/editoriales/__qa-missing__/');assert.equal(miss.status,404,'missing editorial must 404');
console.log(`PASS production parity: ${ed.publishers.length} editorials, ${radar.items.length} opportunities, ${routes.length} professional routes`);
