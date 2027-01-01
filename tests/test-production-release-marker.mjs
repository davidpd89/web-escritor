import assert from 'node:assert/strict';
import http from 'node:http';
import { assertProductionRelease } from '../qa/production-release-marker.mjs';

const OLD='a'.repeat(40), TIP='b'.repeat(40);
let tipSha=TIP;
const srv=http.createServer((q,s)=>{
  const p=q.url.split('?')[0];
  if(p==='/tip'){s.setHeader('content-type','application/json');return s.end(JSON.stringify({sha:tipSha}))}
  if(p===`/_release/${TIP}.json`){s.setHeader('content-type','application/json');return s.end(JSON.stringify({schemaVersion:1,sha:TIP}))}
  s.statusCode=404;s.end('no');
});
await new Promise(r=>srv.listen(0,'127.0.0.1',r));
const o=`http://127.0.0.1:${srv.address().port}`;
const opt={attempts:2,delayMs:1,timeoutMs:2000};
assert.equal((await assertProductionRelease({origin:o,sha:TIP,...opt})).superseded,false);
// stale sha, newer tip live -> superseded, not a failure
assert.equal((await assertProductionRelease({origin:o,sha:OLD,tipUrl:`${o}/tip`,...opt,exitOnSuperseded:false})).superseded,true);
// SUPERSEDED (ADR 0004): por defecto la auditoría termina con 0, deja aviso y resumen, y el siguiente paso del
// mismo runner lo sabe sin repetir los reintentos.
{
  const fs=await import('node:fs');
  const os=await import('node:os');
  const path=await import('node:path');
  const {execFile}=await import('node:child_process');  // asíncrono: el servidor de prueba vive en este proceso
  const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'release-'));
  const summary=path.join(tmp,'summary.md');
  const marker=new URL('../qa/production-release-marker.mjs',import.meta.url).href;
  const run=(tipUrl)=>new Promise(res=>execFile(process.execPath,['--input-type=module','-e',
    `import {assertProductionRelease} from ${JSON.stringify(marker)};
     await assertProductionRelease({origin:${JSON.stringify(o)},sha:'${OLD}',label:'hija',tipUrl:${JSON.stringify(tipUrl)},attempts:1,delayMs:1,timeoutMs:2000});
     console.log('SIGUIO');`],
    {encoding:'utf8',env:{...process.env,RUNNER_TEMP:tmp,GITHUB_STEP_SUMMARY:summary,GITHUB_ACTIONS:'true'}},
    (err,stdout,stderr)=>{
      let status=err?(err.code??1):0;
      // Node 24 en Windows aborta a veces en process.exit con sockets de fetch cerrándose (libuv async.c,
      // 0xC0000409). No es de este código; la CI (Linux) exige el 0 real.
      if(process.platform==='win32'&&status===3221226505&&/UV_HANDLE_CLOSING/.test(stderr)) status=0;
      res({status,stdout,stderr});
    }));
  // NO VERIFICADO: sin otro SHA live, el marcador ausente no es rojo (exit 0, aviso, resumen) y el paso siguiente no espera.
  const runSha=(sha,extraEnv={})=>new Promise(res=>execFile(process.execPath,['--input-type=module','-e',
    `import {assertProductionRelease} from ${JSON.stringify(marker)};
     await assertProductionRelease({origin:${JSON.stringify(o)},sha:'${sha}',label:'hija',tipUrl:${JSON.stringify(`${o}/none`)},attempts:1,delayMs:1,timeoutMs:2000});
     console.log('SIGUIO');`],
    {encoding:'utf8',env:{...process.env,RUNNER_TEMP:tmp,GITHUB_STEP_SUMMARY:summary,GITHUB_ACTIONS:'true',GITHUB_EVENT_NAME:'workflow_run',...extraEnv}},
    (err,stdout,stderr)=>{
      let status=err?(err.code??1):0;
      if(process.platform==='win32'&&status===3221226505&&/UV_HANDLE_CLOSING/.test(stderr)) status=0;
      res({status,stdout,stderr});
    }));
  const LOST='e'.repeat(40);
  const nv1=await runSha(LOST);
  assert.equal(nv1.status,0,nv1.stderr);
  assert.doesNotMatch(nv1.stdout,/SIGUIO/);
  assert.match(nv1.stdout,/::warning title=RELEASE-MARKER-NO-PROPAGADO::/);
  assert.match(fs.readFileSync(summary,'utf8'),/NO VERIFICADO/);
  const nv2=await runSha(LOST);
  assert.equal(nv2.status,0,nv2.stderr);
  assert.match(nv2.stderr,/ya detectado en este job/);
  // En la ejecucion nocturna (schedule) la ausencia es real: rojo.
  const nv3=await runSha('f'.repeat(40),{GITHUB_EVENT_NAME:'schedule'});
  assert.notEqual(nv3.status,0,'schedule debe fallar');
  assert.match(nv3.stderr,/release marker unavailable/);
  const first=await run(`${o}/tip`);
  assert.equal(first.status,0,first.stderr);
  assert.doesNotMatch(first.stdout,/SIGUIO/,'la auditoría no debe seguir tras SUPERSEDED');
  assert.match(first.stdout,/::notice title=SUPERSEDED::/);
  assert.match(fs.readFileSync(summary,'utf8'),/SUPERSEDED/);
  // Segundo paso: aunque la API ya no conteste, el runner recuerda que el SHA fue sustituido.
  const second=await run(`${o}/none`);
  assert.equal(second.status,0,second.stderr);
  assert.match(second.stderr,/ya detectado en este job/);
  fs.rmSync(tmp,{recursive:true,force:true});
}
// stale sha without tip info -> still fails
await assert.rejects(assertProductionRelease({origin:o,sha:OLD,tipUrl:`${o}/none`,...opt,strict:true}),/unavailable/);
// expected is the tip but its marker is missing -> still fails
tipSha=OLD;
await assert.rejects(assertProductionRelease({origin:o,sha:OLD,tipUrl:`${o}/tip`,...opt,strict:true}),/unavailable/);
// tip marker not live -> still fails
tipSha='c'.repeat(40);
await assert.rejects(assertProductionRelease({origin:o,sha:OLD,tipUrl:`${o}/tip`,...opt,strict:true}),/unavailable/);
srv.close();

// Aviso con intento y ms cuando el marcador llega tras reintentos (sin red: servidor local 404,404,200).
{
  const LATE='d'.repeat(40);
  let hits=0;
  const s2=http.createServer((q,s)=>{
    if(q.url.split('?')[0]===`/_release/${LATE}.json`&&++hits>=3){s.setHeader('content-type','application/json');return s.end(JSON.stringify({schemaVersion:1,sha:LATE}))}
    s.statusCode=404;s.end('no');
  });
  await new Promise(r=>s2.listen(0,'127.0.0.1',r));
  const o2=`http://127.0.0.1:${s2.address().port}`;
  const warns=[];const orig=console.warn;console.warn=(...a)=>warns.push(a.join(' '));
  try{
    assert.equal((await assertProductionRelease({origin:o2,sha:LATE,attempts:5,delayMs:1,timeoutMs:2000})).superseded,false);
    assert.equal(warns.length,1,warns.join('\n'));
    assert.match(warns[0],/intento 3\/5 tras \d+ ms/);
    // A la primera, sin aviso.
    await assertProductionRelease({origin:o2,sha:LATE,attempts:5,delayMs:1,timeoutMs:2000});
    assert.equal(warns.length,1,'sin aviso si llega al primer intento');
  }finally{console.warn=orig}
  s2.close();
}

// Espera con backoff y plazo, sin red ni tiempo real: fetch, sleep y reloj inyectados (16/12: antes 8 reintentos
// fijos ~42 s; ahora sondeo hasta un plazo y, si no llega, aviso y no rojo).
{
  const fs=await import('node:fs');
  const os=await import('node:os');
  const path=await import('node:path');
  const SHA2='1'.repeat(40), TIP2='2'.repeat(40);
  const json=(status,body)=>({status,json:async()=>body});
  const rig=(handler)=>{
    const st={t:0,sleeps:[],urls:[]};
    return {st,opts:{fetchFn:async(u)=>{st.urls.push(String(u));return handler(String(u),st)},sleepFn:async ms=>{st.sleeps.push(ms);st.t+=ms},nowFn:()=>st.t}};
  };
  const capture=async fn=>{const w=[];const o=console.warn;console.warn=(...a)=>w.push(a.join(' '));try{return {r:await fn(),w}}finally{console.warn=o}};
  const saved={RUNNER_TEMP:process.env.RUNNER_TEMP,GITHUB_ACTIONS:process.env.GITHUB_ACTIONS,GITHUB_REPOSITORY:process.env.GITHUB_REPOSITORY,GITHUB_STEP_SUMMARY:process.env.GITHUB_STEP_SUMMARY};
  const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'release-mock-'));
  process.env.RUNNER_TEMP=tmp; delete process.env.GITHUB_ACTIONS; delete process.env.GITHUB_REPOSITORY; delete process.env.GITHUB_STEP_SUMMARY;
  try{
    // 404, 404, 200: espera 1,5 s y 3 s (backoff doble) y avisa del intento y del tiempo.
    {
      const {st,opts}=rig((u,s)=>s.urls.length>=3?json(200,{schemaVersion:1,sha:SHA2}):json(404));
      const {r,w}=await capture(()=>assertProductionRelease({origin:'http://x',sha:SHA2,label:'m1',...opts}));
      assert.equal(r.superseded,false);
      assert.deepEqual(st.sleeps,[1500,3000]);
      assert.equal(w.length,1);
      assert.match(w[0],/intento 3 tras 4500 ms/);
    }
    // Llega a los 4 min (dentro de 5): 200, sin rojo. Los retardos suben hasta el tope de 20 s.
    {
      const {st,opts}=rig((u,s)=>s.t>=240000?json(200,{schemaVersion:1,sha:SHA2}):json(404));
      const {r}=await capture(()=>assertProductionRelease({origin:'http://x',sha:SHA2,label:'m2',...opts}));
      assert.equal(r.superseded,false);
      assert.ok(Math.max(...st.sleeps)===20000&&st.t>=240000&&st.t<=260000,`t=${st.t}`);
    }
    // Nunca llega: espera el plazo completo (5 min, el ultimo sleep recortado) y avisa sin lanzar ni salir.
    {
      const {st,opts}=rig(()=>json(404));
      const {r,w}=await capture(()=>assertProductionRelease({origin:'http://x',sha:SHA2,label:'m3',exitOnUnavailable:false,...opts}));
      assert.equal(r.unavailable,true);
      assert.equal(st.t,300000,'espera exactamente el plazo');
      assert.ok(st.sleeps.every(ms=>ms<=20000));
      assert.match(w.join(' | '),/NO VERIFICADO \[m3\].*no cuenta como PASS/);
      // Paso siguiente del mismo runner: no vuelve a esperar ni a pedir nada.
      const again=rig(()=>json(404));
      const second=await capture(()=>assertProductionRelease({origin:'http://x',sha:SHA2,label:'m3b',exitOnUnavailable:false,...again.opts}));
      assert.equal(second.r.unavailable,true);
      assert.equal(again.st.urls.length,0);
      assert.match(second.w.join(' | '),/ya detectado en este job/);
    }
    // Modo estricto: mismo plazo y despues error.
    {
      const {st,opts}=rig(()=>json(404));
      await assert.rejects(capture(()=>assertProductionRelease({origin:'http://x',sha:'3'.repeat(40),label:'m4',strict:true,...opts})),/release marker unavailable after .*HTTP 404/);
      assert.equal(st.t,300000);
    }
    // Plazo configurable por entorno (RELEASE_MARKER_DEADLINE_MS) y por opcion.
    {
      const {st,opts}=rig(()=>json(404));
      await capture(()=>assertProductionRelease({origin:'http://x',sha:'4'.repeat(40),label:'m5',deadlineMs:10000,exitOnUnavailable:false,...opts}));
      assert.equal(st.t,10000);
    }
    // Agotado el plazo pero main ya sirve otro SHA: SUPERSEDED, no NO VERIFICADO.
    {
      const {opts}=rig((u)=>u.includes('/tip')?json(200,{sha:TIP2}):u.includes(`/_release/${TIP2}.json`)?json(200,{schemaVersion:1,sha:TIP2}):json(404));
      const {r}=await capture(()=>assertProductionRelease({origin:'http://x',sha:'5'.repeat(40),label:'m6',tipUrl:'http://x/tip',exitOnSuperseded:false,deadlineMs:5000,...opts}));
      assert.equal(r.superseded,true);
      assert.equal(r.tip,TIP2);
    }
    // Producción ya sirve un SHA posterior (version.json + marcador + compare «ahead»): SUPERSEDED al primer
    // 404, sin esperar el plazo, aunque la punta de main sea otra aún sin desplegar (18/12: 9/12 NO VERIFICADO).
    {
      const LIVE='6'.repeat(40), EXP='7'.repeat(40);
      const {st,opts}=rig((u)=>u.includes('/version.json')?json(200,{sha:LIVE,hoy:'2026-12-18'})
        :u.includes(`/_release/${LIVE}.json`)?json(200,{schemaVersion:1,sha:LIVE})
        :u.startsWith('cmp:')?json(200,{status:'ahead'}):json(404));
      const {r}=await capture(()=>assertProductionRelease({origin:'http://x',sha:EXP,label:'m7',exitOnSuperseded:false,
        compareUrlFn:(a,b)=>`cmp:${a}...${b}`,...opts}));
      assert.equal(r.superseded,true);
      assert.equal(r.tip,LIVE);
      assert.deepEqual(st.sleeps,[],'sin esperar');
    }
    // Producción sirve uno ANTERIOR (compare «behind»: el despliegue auditado aún no ha llegado): sigue esperando
    // el plazo, y la API se consulta una sola vez por SHA servido.
    {
      const LIVE='8'.repeat(40), EXP='9'.repeat(40);
      const {st,opts}=rig((u)=>u.includes('/version.json')?json(200,{sha:LIVE})
        :u.includes(`/_release/${LIVE}.json`)?json(200,{schemaVersion:1,sha:LIVE})
        :u.startsWith('cmp:')?json(200,{status:'behind'}):json(404));
      const {r}=await capture(()=>assertProductionRelease({origin:'http://x',sha:EXP,label:'m8',exitOnUnavailable:false,
        deadlineMs:10000,compareUrlFn:(a,b)=>`cmp:${a}...${b}`,...opts}));
      assert.equal(r.unavailable,true);
      assert.equal(st.t,10000);
      assert.equal(st.urls.filter(u=>u.startsWith('cmp:')).length,1);
    }
    // La API falla una vez (límite de peticiones) y luego contesta «ahead»: se reintenta y es SUPERSEDED, no rojo.
    {
      const LIVE='a'.repeat(40), EXP='b'.repeat(40);
      let consultas=0;
      const {opts}=rig((u)=>u.includes('/version.json')?json(200,{sha:LIVE})
        :u.includes(`/_release/${LIVE}.json`)?json(200,{schemaVersion:1,sha:LIVE})
        :u.startsWith('cmp:')?(++consultas===1?json(403,{}):json(200,{status:'ahead'})):json(404));
      const {r,w}=await capture(()=>assertProductionRelease({origin:'http://x',sha:EXP,label:'m9',strict:true,exitOnSuperseded:false,
        compareUrlFn:(a,b)=>`cmp:${a}...${b}`,...opts}));
      assert.equal(r.superseded,true);
      assert.equal(consultas,2);
      assert.match(w.join(' | '),/respondió 403/);
    }
  }finally{
    for(const [k,v] of Object.entries(saved)){if(v===undefined) delete process.env[k]; else process.env[k]=v}
    fs.rmSync(tmp,{recursive:true,force:true});
  }
}

// Relevo a mitad de la auditoría (01/01): el marcador estaba al empezar y la comprobación falla después. Si producción
// ya sirve una versión posterior es SUPERSEDED (0); si sirve la misma, el fallo es de verdad (1).
{
  const fs=await import('node:fs');
  const os=await import('node:os');
  const path=await import('node:path');
  const {execFile}=await import('node:child_process');
  const marker=new URL('../qa/production-release-marker.mjs',import.meta.url).href;
  const EXP='1'.repeat(40), NEW='2'.repeat(40);
  const caso=async(live)=>{
    const s3=http.createServer((q,s)=>{
      const p=q.url.split('?')[0];
      const json=b=>{s.setHeader('content-type','application/json');s.end(JSON.stringify(b))};
      if(p==='/version.json') return json({sha:live});
      if(p===`/_release/${EXP}.json`) return json({schemaVersion:1,sha:EXP});
      if(p===`/_release/${NEW}.json`) return json({schemaVersion:1,sha:NEW});
      if(p==='/cmp') return json({status:'ahead'});
      s.statusCode=404;s.end('no');
    });
    await new Promise(r=>s3.listen(0,'127.0.0.1',r));
    const o3=`http://127.0.0.1:${s3.address().port}`;
    const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'relevo-'));
    const r=await new Promise(res=>execFile(process.execPath,['--input-type=module','-e',
      `import assert from 'node:assert/strict';
       import {assertProductionRelease} from ${JSON.stringify(marker)};
       await assertProductionRelease({origin:${JSON.stringify(o3)},sha:'${EXP}',label:'mitad',compareUrlFn:()=>${JSON.stringify(`${o3}/cmp`)},timeoutMs:2000});
       assert.equal(1,2,'mapa distinto');`],
      {encoding:'utf8',env:{...process.env,RUNNER_TEMP:tmp,GITHUB_STEP_SUMMARY:path.join(tmp,'s.md'),GITHUB_ACTIONS:'true'}},
      (err,stdout,stderr)=>{
        let status=err?(err.code??1):0;
        if(process.platform==='win32'&&status===3221226505&&/UV_HANDLE_CLOSING/.test(stderr)) status=live===NEW?0:1;
        res({status,stdout,stderr});
      }));
    s3.close();
    fs.rmSync(tmp,{recursive:true,force:true});
    return r;
  };
  const [relevado,real]=await Promise.all([caso(NEW),caso(EXP)]);
  assert.equal(relevado.status,0,relevado.stderr);
  assert.match(relevado.stdout,/::notice title=SUPERSEDED::/);
  assert.match(relevado.stderr,/mapa distinto/,'el error se sigue viendo en el registro');
  assert.equal(real.status,1,real.stderr);
  assert.doesNotMatch(real.stdout,/SUPERSEDED/);
  assert.match(real.stderr,/mapa distinto/);
}

// Un solo sitio comprueba el marcador (08/12): seis auditorías lo pedían a mano, sin el caso «sustituido», y un
// despliegue posterior las ponía en rojo («release marker missing») auditando un SHA que ya no estaba publicado.
{
  const fs=await import('node:fs');
  const path=await import('node:path');
  const qa=path.join(path.dirname(new URL(import.meta.url).pathname.replace(/^\/(\w:)/,'$1')),'..','qa');
  const manual=fs.readdirSync(qa).filter(f=>f.endsWith('.mjs')&&f!=='production-release-marker.mjs')
    .filter(f=>fs.readFileSync(path.join(qa,f),'utf8').includes('/_release/'));
  const audit=fs.readFileSync(path.join(qa,'..','.github','workflows','postdeploy-deep-audit.yml'),'utf8');
  assert.match(audit.split(/^jobs:/m)[0],/^  GITHUB_TOKEN: /m,'la auditoría pasa el token: sin él la API limita por IP');
  assert.deepEqual(manual,[],`marker fetched by hand (use assertProductionRelease): ${manual.join(', ')}`);
}
console.log('PASS production release marker selftest');
