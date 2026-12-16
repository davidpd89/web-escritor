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
await assert.rejects(assertProductionRelease({origin:o,sha:OLD,tipUrl:`${o}/none`,...opt}),/unavailable/);
// expected is the tip but its marker is missing -> still fails
tipSha=OLD;
await assert.rejects(assertProductionRelease({origin:o,sha:OLD,tipUrl:`${o}/tip`,...opt}),/unavailable/);
// tip marker not live -> still fails
tipSha='c'.repeat(40);
await assert.rejects(assertProductionRelease({origin:o,sha:OLD,tipUrl:`${o}/tip`,...opt}),/unavailable/);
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

// Un solo sitio comprueba el marcador (08/12): seis auditorías lo pedían a mano, sin el caso «sustituido», y un
// despliegue posterior las ponía en rojo («release marker missing») auditando un SHA que ya no estaba publicado.
{
  const fs=await import('node:fs');
  const path=await import('node:path');
  const qa=path.join(path.dirname(new URL(import.meta.url).pathname.replace(/^\/(\w:)/,'$1')),'..','qa');
  const manual=fs.readdirSync(qa).filter(f=>f.endsWith('.mjs')&&f!=='production-release-marker.mjs')
    .filter(f=>fs.readFileSync(path.join(qa,f),'utf8').includes('/_release/'));
  assert.deepEqual(manual,[],`marker fetched by hand (use assertProductionRelease): ${manual.join(', ')}`);
}
console.log('PASS production release marker selftest');
