import assert from 'node:assert/strict';
import fs from 'node:fs';
import { cleanSha, rememberTip, rememberedTip } from './lib/release-superseded-state.mjs';

// If the exact marker never appears, the release may simply have been superseded
// (a newer deploy of main went live before this audit ran). In that case the newer
// main tip's marker is live and auditing the stale SHA is a false positive. If the
// tip is the expected SHA, or the tip marker is not live either, the original
// failure is kept.
async function tipSuperseded({base, expected, tipUrl, timeoutMs}) {
  try {
    const headers={'user-agent':'david-porto-production-release-marker/1.0',accept:'application/vnd.github+json'};
    if(process.env.GITHUB_TOKEN) headers.authorization=`Bearer ${process.env.GITHUB_TOKEN}`;
    const r=await fetch(tipUrl,{headers,signal:AbortSignal.timeout(timeoutMs)});
    if(r.status!==200) return null;
    const tip=String((await r.json()).sha||'').trim().toLowerCase();
    if(!/^[0-9a-f]{40}$/.test(tip)||tip===expected) return null;
    const m=await fetch(`${base}/_release/${tip}.json?qa_release=tip`,{headers:{'cache-control':'no-cache'},signal:AbortSignal.timeout(timeoutMs)});
    if(m.status!==200) return null;
    assert.deepEqual(await m.json(),{schemaVersion:1,sha:tip});
    return tip;
  }catch{return null}
}

export async function assertProductionRelease({origin, sha, label='release', attempts=8, delayMs=1500, timeoutMs=15000, tipUrl, exitOnSuperseded=true}) {
  const expected=String(sha||'').trim().toLowerCase();
  if(!expected) return;
  const known=rememberedTip(expected);
  if(known) return superseded({label,expected,tip:known,exitOnSuperseded,remembered:true});
  const base=String(origin||'').replace(/\/$/,'');
  let lastError=null;
  const startedAt=Date.now();
  for(let attempt=1;attempt<=attempts;attempt++){
    try{
      const url=`${base}/_release/${expected}.json?qa_release=${encodeURIComponent(label)}&attempt=${attempt}`;
      const response=await fetch(url,{
        redirect:'follow',
        headers:{'cache-control':'no-cache','user-agent':'david-porto-production-release-marker/1.0'},
        signal:AbortSignal.timeout(timeoutMs),
      });
      if(response.status===200){
        const body=await response.json();
        assert.deepEqual(body,{schemaVersion:1,sha:expected},'release marker mismatch');
        // Medición (16/12): el log no distinguía un 200 al primer intento de uno tras reintentos.
        if(attempt>1) console.warn(`WARN release marker [${String(label).replace(/[^\w.-]/g,'_')}] disponible en el intento ${attempt}/${attempts} tras ${Date.now()-startedAt} ms`);
        return {superseded:false};
      }
      lastError=new Error(`release marker HTTP ${response.status} (attempt ${attempt}/${attempts})`);
    }catch(error){
      lastError=error;
    }
    if(attempt<attempts) await new Promise(resolve=>setTimeout(resolve,delayMs*attempt));
  }
  const repo=process.env.GITHUB_REPOSITORY;
  const url=tipUrl||(repo?`https://api.github.com/repos/${repo}/commits/main`:'');
  if(url){
    const tip=await tipSuperseded({base,expected,tipUrl:url,timeoutMs});
    if(tip) return superseded({label,expected,tip,exitOnSuperseded});
  }
  throw new Error(`release marker unavailable after ${attempts} attempts: ${lastError?.message||lastError}`);
}

// ADR 0004: «producción sirve otro SHA» es SUPERSEDED, una auditoría no válida, nunca un PASS ni un rojo. Se
// registra (aviso y resumen del job), se recuerda en el runner para que los pasos siguientes no repitan los
// reintentos, y la auditoría termina aquí: seguir comparando el build de un SHA con el de otro daba falsos rojos
// (26 auditorías ignoraban el resultado y continuaban).
function superseded({label,expected,tip,exitOnSuperseded,remembered=false}){
  // Todo lo que va al log es saneado: el tip viene de la API o del estado del runner.
  label=String(label).replace(/[^\w.-]/g,'_');
  expected=cleanSha(expected);
  tip=cleanSha(tip);
  const msg=`SUPERSEDED [${label}]: producción sirve ${tip}, no ${expected}; auditoría no válida (no cuenta como PASS)`;
  console.warn(`WARN ${msg}${remembered?' (ya detectado en este job)':''}`);
  if(process.env.GITHUB_ACTIONS==='true') console.log(`::notice title=SUPERSEDED::${msg}`);
  const summary=process.env.GITHUB_STEP_SUMMARY;
  if(summary) try{fs.appendFileSync(summary,`- **SUPERSEDED** \`${label}\`: producción sirve \`${tip.slice(0,12)}\`, se auditaba \`${expected.slice(0,12)}\`.\n`)}catch{}
  if(!remembered) rememberTip(expected,tip);
  if(exitOnSuperseded){
    // Terminar aquí: el llamante no sigue auditando. (En Windows, Node 24 puede abortar al salir con sockets
    // de fetch cerrándose, libuv async.c; la CI corre en Linux y el selftest lo tolera solo en win32.)
    process.exit(0);
  }
  return {superseded:true,tip};
}
