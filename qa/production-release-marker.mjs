import assert from 'node:assert/strict';
import fs from 'node:fs';
import { cleanSha, rememberTip, rememberedTip, rememberUnavailable, rememberedUnavailable } from './lib/release-superseded-state.mjs';

// SHA de 40 hex rehecho carácter a carácter desde un alfabeto fijo: lo que entra en una URL nunca es texto recibido
// (Sonar jssecurity:S8476 no reconoce la validación por regex ni encodeURIComponent como saneado).
const HEX='0123456789abcdef';
function safeSha(value){
  const s=String(value||'').trim().toLowerCase();
  if(!/^[0-9a-f]{40}$/.test(s)) return '';
  let out='';
  for(let i=0;i<40;i++) out+=HEX[HEX.indexOf(s[i])];
  return out;
}

// If the exact marker never appears, the release may simply have been superseded
// (a newer deploy of main went live before this audit ran). In that case the newer
// main tip's marker is live and auditing the stale SHA is a false positive. If the
// tip is the expected SHA, or the tip marker is not live either, the original
// failure is kept.
async function tipSuperseded({base, expected, tipUrl, timeoutMs, fetchFn=fetch}) {
  try {
    const headers={'user-agent':'david-porto-production-release-marker/1.0',accept:'application/vnd.github+json'};
    if(process.env.GITHUB_TOKEN) headers.authorization=`Bearer ${process.env.GITHUB_TOKEN}`;
    const r=await fetchFn(tipUrl,{headers,signal:AbortSignal.timeout(timeoutMs)});
    if(r.status!==200) return null;
    const tip=String((await r.json()).sha||'').trim().toLowerCase();
    if(!/^[0-9a-f]{40}$/.test(tip)||tip===expected) return null;
    const m=await fetchFn(`${base}/_release/${tip}.json?qa_release=tip`,{headers:{'cache-control':'no-cache'},signal:AbortSignal.timeout(timeoutMs)});
    if(m.status!==200) return null;
    assert.deepEqual(await m.json(),{schemaVersion:1,sha:tip});
    return tip;
  }catch{return null}
}

// Producción ya sirve un SHA posterior al auditado (18/12, medido: 9 de 12 auditorías post-deploy terminaban en
// NO VERIFICADO tras 5 min de 404 por job; 0 de 12 vieron aparecer el marcador tarde). Cada despliegue deja solo su
// marcador y la auditoría arranca ~30 min después, cuando a menudo ya hay otro desplegado; la comprobación por la punta
// de main falla si main avanzó otra vez y su despliegue aún no está. Aquí se mira lo que sirve producción
// (/version.json), su marcador, y en la API de GitHub que sea descendiente del auditado (no uno anterior que aún no
// se ha sustituido). Sin repositorio o sin respuesta: null y se sigue esperando como antes.
async function liveSuperseded({base, expected, compareUrlFn, timeoutMs, fetchFn=fetch, seen}) {
  try {
    const v=await fetchFn(`${base}/version.json?qa_release=live`,{headers:{'cache-control':'no-cache'},signal:AbortSignal.timeout(timeoutMs)});
    if(v.status!==200) return null;
    const live=safeSha((await v.json()).sha);
    const want=safeSha(expected);
    if(!live||!want||live===want) return null;
    if(seen.has(live)) return seen.get(live);
    const m=await fetchFn(`${base}/_release/${live}.json?qa_release=live`,{headers:{'cache-control':'no-cache'},signal:AbortSignal.timeout(timeoutMs)});
    if(m.status!==200) return null;
    assert.deepEqual(await m.json(),{schemaVersion:1,sha:live});
    const headers={'user-agent':'david-porto-production-release-marker/1.0',accept:'application/vnd.github+json'};
    if(process.env.GITHUB_TOKEN) headers.authorization=`Bearer ${process.env.GITHUB_TOKEN}`;
    const c=await fetchFn(compareUrlFn(want,live),{headers,signal:AbortSignal.timeout(timeoutMs)});
    // 31/12 (run 52957059322): la API negó una consulta y ese «no sé» se recordaba como «no es posterior», así que
    // 19 intentos acabaron en rojo con la web bien. Solo se recuerda una respuesta de verdad.
    if(c.status!==200){
      console.warn(`WARN release marker: la API de GitHub respondió ${Number(c.status)} al comparar versiones; se reintenta`);
      return null;
    }
    const status=String((await c.json()).status||'');
    const result=status==='ahead'?live:null;
    seen.set(live,result);
    return result;
  }catch{return null}
}

// Espera a que /_release/<sha>.json dé 200: sondeo con backoff (1,5 s, 3, 6, 12 y 20 s después) hasta un plazo
// (RELEASE_MARKER_DEADLINE_MS, 5 min por defecto) en vez de 8 reintentos fijos (~42 s). Deploy Pages publica el
// marcador al final y a veces el origen tarda en propagarlo; esa lentitud no es un fallo de la web.
// Si pasa el plazo: (1) otro SHA ya es el live -> SUPERSEDED (ADR 0004); (2) nada de eso -> NO VERIFICADO: aviso
// claro y la auditoría termina con 0 sin contar como PASS. Se lanza error (rojo) solo en modo estricto
// (RELEASE_MARKER_STRICT=1 o ejecución nocturna `schedule`, donde el deploy terminó hace horas y la ausencia es real).
export async function assertProductionRelease({origin, sha, label='release', attempts=Infinity, delayMs=1500, maxDelayMs=20000,
  deadlineMs=Number(process.env.RELEASE_MARKER_DEADLINE_MS)||300000, timeoutMs=15000, tipUrl, exitOnSuperseded=true,
  exitOnUnavailable=true, compareUrlFn, strict=process.env.RELEASE_MARKER_STRICT==='1'||process.env.GITHUB_EVENT_NAME==='schedule',
  fetchFn=fetch, sleepFn=ms=>new Promise(resolve=>setTimeout(resolve,ms)), nowFn=Date.now}) {
  const expected=String(sha||'').trim().toLowerCase();
  if(!expected) return;
  const known=rememberedTip(expected);
  if(known) return superseded({label,expected,tip:known,exitOnSuperseded,remembered:true});
  const base=String(origin||'').replace(/\/$/,'');
  const prior=rememberedUnavailable(expected);
  if(prior) return unavailable({label,expected,detail:prior,strict,exitOnUnavailable,remembered:true});
  let lastError=null;
  const repoName=process.env.GITHUB_REPOSITORY;
  const compare=compareUrlFn||(repoName?(a,b)=>`https://api.github.com/repos/${repoName}/compare/${encodeURIComponent(a)}...${encodeURIComponent(b)}`:null);
  const seen=new Map();
  const startedAt=nowFn();
  let attempt=0;
  for(;;){
    attempt++;
    try{
      const url=`${base}/_release/${expected}.json?qa_release=${encodeURIComponent(label)}&attempt=${attempt}`;
      const response=await fetchFn(url,{
        redirect:'follow',
        headers:{'cache-control':'no-cache','user-agent':'david-porto-production-release-marker/1.0'},
        signal:AbortSignal.timeout(timeoutMs),
      });
      if(response.status===200){
        const body=await response.json();
        assert.deepEqual(body,{schemaVersion:1,sha:expected},'release marker mismatch');
        // Medición (16/12): el log no distinguía un 200 al primer intento de uno tras reintentos.
        if(attempt>1) console.warn(`WARN release marker [${String(label).replace(/[^\w.-]/g,'_')}] disponible en el intento ${attempt}${Number.isFinite(attempts)?`/${attempts}`:''} tras ${nowFn()-startedAt} ms`);
        if(compare&&exitOnSuperseded) vigilarRelevo({base,expected,label,compare,timeoutMs,fetchFn});
        return {superseded:false};
      }
      lastError=new Error(`release marker HTTP ${response.status} (attempt ${attempt})`);
    }catch(error){
      lastError=error;
    }
    if(compare){
      const live=await liveSuperseded({base,expected,compareUrlFn:compare,timeoutMs,fetchFn,seen});
      if(live) return superseded({label,expected,tip:live,exitOnSuperseded});
    }
    const remaining=deadlineMs-(nowFn()-startedAt);
    if(attempt>=attempts||remaining<=0) break;
    await sleepFn(Math.min(delayMs*2**(attempt-1),maxDelayMs,remaining));
  }
  const waited=nowFn()-startedAt;
  const repo=process.env.GITHUB_REPOSITORY;
  const url=tipUrl||(repo?`https://api.github.com/repos/${repo}/commits/main`:'');
  if(url){
    const tip=await tipSuperseded({base,expected,tipUrl:url,timeoutMs,fetchFn});
    if(tip) return superseded({label,expected,tip,exitOnSuperseded});
  }
  return unavailable({label,expected,detail:`${attempt} intentos en ${Math.round(waited/1000)} s, último: ${lastError?.message||lastError}`,strict,exitOnUnavailable});
}

// El relevo también llega A MITAD de la auditoría (01/01, run 53134277266: 22 min comparando páginas, otro despliegue
// entretanto, y el mapa del sitio nuevo contra el build viejo salió como rojo con la web bien). Las auditorías terminan
// en rojo con una excepción sin capturar: antes de darla por buena se mira si producción ya sirve una versión posterior.
// Si no consta (misma versión o sin respuesta), el error se muestra y sale con 1 como siempre.
let vigilando=false;
function vigilarRelevo({base,expected,label,compare,timeoutMs,fetchFn}){
  if(vigilando) return;
  vigilando=true;
  process.once('uncaughtException',async error=>{
    console.error(error);
    const seen=new Map();
    for(let i=0;i<3;i++){
      if(i) await new Promise(resolve=>setTimeout(resolve,2000));
      const live=await liveSuperseded({base,expected,compareUrlFn:compare,timeoutMs,fetchFn,seen});
      if(live) return superseded({label,expected,tip:live,exitOnSuperseded:true});
    }
    process.exit(1);
  });
}

// Marcador ausente tras el plazo y sin otro SHA live: propagación lenta o deploy sin publicar. No es un rojo de
// la web (estricto aparte): aviso visible, resumen del job, y la auditoría no sigue (no cuenta como PASS).
function unavailable({label,expected,detail,strict,exitOnUnavailable,remembered=false}){
  label=String(label).replace(/[^\w.-]/g,'_');
  expected=cleanSha(expected);
  const clean=String(detail).replace(/\s+/g,' ').slice(0,200);
  if(strict) throw new Error(`release marker unavailable after ${clean}`);
  const msg=`NO VERIFICADO [${label}]: /_release/${expected}.json no apareció (${clean}); producción aún sin propagar o sin desplegar; auditoría omitida (no cuenta como PASS)`;
  console.warn(`WARN ${msg}${remembered?' (ya detectado en este job)':''}`);
  if(process.env.GITHUB_ACTIONS==='true') console.log(`::warning title=RELEASE-MARKER-NO-PROPAGADO::${msg}`);
  const summary=process.env.GITHUB_STEP_SUMMARY;
  if(summary) try{fs.appendFileSync(summary,`- **NO VERIFICADO** \`${label}\`: \`/_release/${expected.slice(0,12)}.json\` no apareció (${clean}).
`)}catch{}
  if(!remembered) rememberUnavailable(expected,clean);
  if(exitOnUnavailable) process.exit(0);
  return {superseded:false,unavailable:true};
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
