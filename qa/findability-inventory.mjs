import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';

const BASE=process.env.BASE_SHA;assert(BASE,'BASE_SHA requerido');
const paths=['empieza-aqui/index.html','mapa-del-sitio/index.html','404.html'];
const outDir=process.env.QA_OUT||'qa-artifacts';fs.mkdirSync(outDir,{recursive:true});
const strip=s=>String(s||'').replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim();
const one=(html,re)=>(html.match(re)||[])[1]||'';
const captures=(html,re)=>[...html.matchAll(re)].map(m=>m[1]);
const tags=(html,re)=>[...html.matchAll(re)].map(m=>m[0]);
const attr=(tag,name)=>one(tag,new RegExp(`${name}\\s*=\\s*["']([^"']*)["']`,'i'));
function inventory(html){
  const metaTags=tags(html,/<meta\b[^>]*>/gi),linkTags=tags(html,/<link\b[^>]*>/gi),scriptTags=tags(html,/<script\b[^>]*>[\s\S]*?<\/script>/gi);
  const hrefs=captures(html,/<a\b[^>]*href\s*=\s*["']([^"']+)["'][^>]*>/gi);
  const sectionTags=tags(html,/<section\b[^>]*>/gi);
  return {
    title:strip(one(html,/<title>([\s\S]*?)<\/title>/i)),
    description:attr(metaTags.find(t=>/name\s*=\s*["']description["']/i.test(t))||'','content'),
    robots:attr(metaTags.find(t=>/name\s*=\s*["']robots["']/i.test(t))||'','content'),
    canonical:attr(linkTags.find(t=>/rel\s*=\s*["']canonical["']/i.test(t))||'','href'),
    h1:captures(html,/<h1\b[^>]*>([\s\S]*?)<\/h1>/gi).map(strip),h2:captures(html,/<h2\b[^>]*>([\s\S]*?)<\/h2>/gi).map(strip),h3:captures(html,/<h3\b[^>]*>([\s\S]*?)<\/h3>/gi).map(strip),
    hrefs:[...new Set(hrefs)],
    ariaCurrent:tags(html,/<[^>]+aria-current\s*=\s*["']page["'][^>]*>/gi).map(t=>({tag:t,href:attr(t,'href')})),
    jsonLd:scriptTags.filter(s=>/application\/ld\+json/i.test(s)).map(strip),
    scripts:captures(html,/<script\b[^>]*src\s*=\s*["']([^"']+)["'][^>]*>/gi),
    stylesheets:linkTags.filter(t=>/rel\s*=\s*["']stylesheet["']/i.test(t)).map(t=>attr(t,'href')).filter(Boolean),
    localAssets:[...new Set(captures(html,/(?:src|href)\s*=\s*["'](\/assets\/[^"']+)["']/gi))],
    sections:sectionTags.map(t=>attr(t,'id')||'(sin id)')
  };
}
const baseText=p=>execFileSync('git',['show',`${BASE}:${p}`],{encoding:'utf8',maxBuffer:256*1024*1024});

// A baseline destination may only disappear if it was already broken: the
// target file does not exist, or its #anchor matches no id in that file.
// Anything still reachable must be preserved, so this stays a real guard
// against silently dropping working links.
// 06/12 (#1859): `/autor.html` → `/autor` es el mismo destino servido por Workers (html_handling auto-trailing-slash),
// no un destino perdido. Cualquier enlace que solo cambie a su URL pública sin `.html` cuenta como preservado.
function publicRoute(href){
  const m=/^([^?#]*)(.*)$/.exec(href);
  return m[1].replace(/(^|\/)index\.html$/,'$1').replace(/\.html$/,'')+m[2];
}
function samePublicRoute(href,afterHrefs){
  const target=publicRoute(href);
  return target!==href&&afterHrefs.some(h=>publicRoute(h)===target)?`misma URL pública: ${target}`:'';
}
function brokenInBaseline(href){
  if(!href.startsWith('/')||href.startsWith('//'))return null;
  const [rawPath,hash]=href.split('#');
  let target=(rawPath||'/').replace(/^\//,'');
  if(target===''||target.endsWith('/'))target+='index.html';
  let html;
  try {
    html=baseText(target);
  } catch (error) {
    if(error.status!==128)throw error;
    // Como en producción: /prensa sirve prensa.html (#1859).
    const sinExtension=!/\.[^/]*$/.test(target);
    try { if(!sinExtension)throw error; html=baseText(target+'.html'); target+='.html'; }
    catch (err) { if(err.status===128)return `fichero inexistente en BASE_SHA: ${target}`; throw err; }
  }
  if(!hash)return null;
  const hasId=new RegExp(`\\bid\\s*=\\s*["']${hash.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')}["']`,'i').test(html);
  return hasId?null:`anchor inexistente: #${hash} en ${target}`;
}

const esc=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const mainWithId=(html,id)=>new RegExp(`<main\\b[^>]*\\bid\\s*=\\s*["']${esc(id)}["']`,'i').test(html);
function skipTarget(html){
  const m=html.match(/<a\b[^>]*class\s*=\s*["'][^"']*skip-link[^"']*["'][^>]*href\s*=\s*["']#([^"']+)["']/i)
        ||html.match(/<a\b[^>]*href\s*=\s*["']#([^"']+)["'][^>]*class\s*=\s*["'][^"']*skip-link/i);
  return m?m[1]:null;
}

// A link can also be legitimately dropped because its destination was
// deliberately taken out of publication (data/content-registry.json status
// moved into the same gated/deprecated set build-public-dist.py excludes
// from the deployed site) -- the file may still exist in the repo, so
// brokenInBaseline() alone would not catch this, but the page it points to
// no longer exists in production either way.
const GATED_REGISTRY_STATUS = new Set(['noindex', 'internal', 'gated', 'deprecated']);
const registryStatusByUrl = (() => {
  const map = new Map();
  try {
    const data = JSON.parse(fs.readFileSync('data/content-registry.json', 'utf8'));
    const defaultStatus = data.defaults?.status || 'public';
    for (const entry of data.entries || []) map.set(entry.url, entry.status || defaultStatus);
  } catch {}
  return map;
})();
function deprecatedDestination(href) {
  const url = href.split('#')[0];
  const status = registryStatusByUrl.get(url);
  return status && GATED_REGISTRY_STATUS.has(status) ? `destino retirado de publicación (status: ${status})` : null;
}

// AIII-11: the registry's canonical URL for "La memoria de las tierras del
// norte" moved from the anthology publisher's external page to the book's
// own internal section (/libros/#memoria-tierras-norte), which now appears
// in `added`. The external URL isn't gone from the site -- it still lives
// as visible editorial content inside that same section ("Conocer la
// antología") -- it just stopped being the destination these three pages'
// nav links point at. A generic "was this replaced by something reachable"
// check would be broad enough to hide real silent removals, so this is a
// one-entry, dated allowlist instead: extend it deliberately, don't loosen
// the matching.
const KNOWN_EDITORIAL_URL_MIGRATIONS = new Map([
  ['https://www.diversidadliteraria.com/la-memoria-de-las-tierras-del-norte', 'AIII-11 2026-08-27: canonical URL moved to /libros/#memoria-tierras-norte'],
  ['/cuaderno/sistema-de-magia-noveris/', '2026-10-29: artículo en cuarentena (noindex, fuera del sitemap y del índice); deja de enlazarse desde el mapa HTML, MW-0008'],
  ['/las-manecillas-del-recuerdo/fragmentos/', '2026-10-28: «Leer un fragmento» sale del desplegable de Obras; sigue en la página de Las manecillas del recuerdo'],
  ['/las-manecillas-del-recuerdo/kindle/', '2026-10-28: «Comprar en Kindle» sale del desplegable de Obras; sigue en la página de Las manecillas del recuerdo'],
  ['https://www.threads.net/@davidportodiaz', '2026-09-01: Meta moved Threads profile URLs from threads.net to threads.com'],
  ['https://www.amazon.es/dp/B0GB6LGQFH?tag=davidporto-21', '2026-09-04: global header Comprar button retargeted from a hardcoded Samuel Amazon link to Las manecillas del recuerdo\'s real Kindle purchase URL (editorial-facts.json purchaseUrl, now https://amzn.to/3SM4Oxu) -- Samuel\'s own dedicated purchase links elsewhere on the site are unaffected'],
  ['https://amzn.to/3SM4Oxu', '2026-09-07: the Kindle URL used as a temporary stand-in above was itself superseded once the paperback edition got its own real, verified Amazon affiliate link (editorial-facts.json purchaseUrl, now https://amzn.to/4zW6Yeu) -- the Kindle edition keeps its own separate purchase link on its dedicated page (/las-manecillas-del-recuerdo/kindle/) and in ai/index.html, prensa.html, llms.txt'],
]);
function knownEditorialMigration(href) {
  return KNOWN_EDITORIAL_URL_MIGRATIONS.get(href) || null;
}

// Fichas de autor combinadas («A y B», «A @usuario») que se dividieron en una por persona
// (scripts/normalize-reading-authors.py). Solo cuenta como sustituida si todas las fichas
// herederas existen en esta rama; una baja sin herederas sigue fallando.
const AUTHOR_RETIREMENTS = (() => {
  try {
    return new Map(JSON.parse(fs.readFileSync('data/reading-author-retirements.json', 'utf8')).retiradas.map(r => [r.url, r]));
  } catch { return new Map(); }
})();
function retiredAuthorProfile(href) {
  const record = AUTHOR_RETIREMENTS.get(href.split('#')[0]);
  if (!record?.sustituidaPor?.length) return null;
  const heirs = record.sustituidaPor;
  if (!heirs.every(url => fs.existsSync(`${url.replace(/^\//, '')}index.html`))) return null;
  return `ficha de autor dividida (${record.retirada}): ${heirs.join(', ')}`;
}

// The one same-page case that is a rename rather than a removal: the fragment
// named this page's <main> landmark, and the page still exposes that landmark
// under a new id with its skip link resolving to it. Deliberately narrow — it
// checks that the destination is still <main> and still reachable from the
// skip link, so a page that simply dropped its skip link, or points it at
// something that is not the landmark, still fails. That the target is also
// focusable is asserted separately by scripts/check-heading-structure.py.
function landmarkRenamed(href,beforeHtml,afterHtml){
  if(!href.startsWith('#'))return null;
  const id=href.slice(1);
  if(!mainWithId(beforeHtml,id))return null;
  const now=skipTarget(afterHtml);
  if(!now||!mainWithId(afterHtml,now))return null;
  return `landmark <main> renombrado: #${id} -> #${now}`;
}

// #1919: the site map no longer lists every book and author (4 MB with 19k
// fichas, pa11y timed out); it links the paginated catalogue and author
// listings instead, which reach every ficha. Narrow on purpose: only the map,
// only book/author fichas, and only if the ficha still exists — a ficha that
// was deleted still fails here.
const MAP_PAGE='mapa-del-sitio/index.html';
function mapListingCovered(page,href){
  if(page!==MAP_PAGE)return null;
  const url=href.split('#')[0];
  if(!/^\/recomendaciones\/(?:libros|autores)\/[^/]+\/$/.test(url))return null;
  if(!fs.existsSync(`${url.replace(/^\//,'')}index.html`))return null;
  return 'ficha accesible desde los listados paginados que enlaza el mapa (mapa acotado, #1919)';
}

// An unresolvable BASE_SHA would make every page look new and pass the gate
// in vacuum, so the ref is verified before anything else.
try{execFileSync('git',['rev-parse','--verify',`${BASE}^{commit}`],{stdio:'ignore'});}
catch{throw new Error(`BASE_SHA no resuelve a un commit: ${BASE}`);}
const existsInBase=p=>{
  try{execFileSync('git',['cat-file','-e',`${BASE}:${p}`],{stdio:'ignore'});return true;}
  catch{return false;}
};

const report={baseSha:BASE,pages:{},introduced:[]};
for(const p of paths){
  // A page that did not exist in the base has no destinations to preserve.
  // Narrow on purpose: it only covers "new in this branch", so deleting a page
  // still fails on readFileSync below.
  if(!existsInBase(p)){report.introduced.push(p);continue;}
  const beforeHtml=baseText(p),afterHtml=fs.readFileSync(p,'utf8');
  const before=inventory(beforeHtml),after=inventory(afterHtml);
  const removed=before.hrefs.filter(x=>!after.hrefs.includes(x)),added=after.hrefs.filter(x=>!before.hrefs.includes(x));
    const removedJustification=Object.fromEntries(removed.map(h=>[h,samePublicRoute(h,after.hrefs)||brokenInBaseline(h)||landmarkRenamed(h,beforeHtml,afterHtml)||deprecatedDestination(h)||knownEditorialMigration(h)||retiredAuthorProfile(h)||mapListingCovered(p,h)]));
  const unjustified=removed.filter(h=>!removedJustification[h]);
  assert.deepEqual(unjustified,[],`${p}: destinos eliminados sin preservar: ${unjustified.join(', ')}`);
  report.pages[p]={before,after,addedDestinations:added,removedDestinations:removed,removedJustification,metadataChanges:{title:before.title===after.title?null:[before.title,after.title],description:before.description===after.description?null:[before.description,after.description],robots:before.robots===after.robots?null:[before.robots,after.robots],canonical:before.canonical===after.canonical?null:[before.canonical,after.canonical]}};
}
fs.writeFileSync(`${outDir}/findability-inventory.json`,JSON.stringify(report,null,2));
if(report.introduced.length)console.log(`FINDABILITY INVENTORY: ${report.introduced.length} página(s) nuevas respecto a la base, sin destinos que preservar: ${report.introduced.join(', ')}`);
console.log('FINDABILITY INVENTORY/PRESERVATION: OK');
