// Lo que la página pide fresco (`no-store` o `no-cache`) no puede salir de una copia vieja del service worker.
// El 11/12 una reversión de diseño (#2103) se llevó por delante la protección de `no-cache`: la primera visita
// del día recibía los precios de la anterior. `no-cache` conserva la copia, pero solo para cuando no hay red.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const origin='https://davidportodiaz.com';
const source=readFileSync('service-worker.js','utf8');

async function pedir({path,cache,mode='cors',online=true}){
  const listeners=new Map(),writes=[];
  const store={
    match:async()=>new Response('{"version":"vieja"}'),
    put:async(req,res)=>writes.push(await res.text()),
    addAll:async()=>{}
  };
  vm.runInNewContext(source,{URL,Request,Response,Headers,console,
    caches:{open:async()=>store,keys:async()=>[],delete:async()=>true},
    fetch:async()=>{
      if(!online) throw new TypeError('Failed to fetch');
      return new Response('{"version":"actual"}',{status:200,headers:{'Content-Type':'application/json'}});
    },
    self:{location:{origin},addEventListener:(type,fn)=>listeners.set(type,fn),skipWaiting:async()=>{},clients:{claim:async()=>{}}}
  });
  let result;
  listeners.get('fetch')({
    request:{method:'GET',url:origin+path,mode,cache,destination:'',headers:new Headers()},
    respondWith(p){result=Promise.resolve(p);},
    waitUntil(){}
  });
  assert.ok(result,`El service worker no interceptó ${path}`);
  return {version:async()=>(await (await result).json()).version,result,writes};
}

const FRESCOS=['/assets/reading-market.json','/recomendaciones/ofertas-estado.json','/recomendaciones/','/version.json'];
for(const path of FRESCOS){
  for(const cache of ['no-store','no-cache']){
    assert.equal(await (await pedir({path,cache})).version(),'actual',`${cache} ${path} recibió datos antiguos`);
  }
  // Sin red: `no-cache` enseña la copia guardada y `no-store` falla, que es lo que pidió la página.
  assert.equal(await (await pedir({path,cache:'no-cache',online:false})).version(),'vieja',`${path} sin red perdió la copia guardada`);
  await assert.rejects((await pedir({path,cache:'no-store',online:false})).result,/Failed to fetch/);
  const fresco=await pedir({path,cache:'no-store'});
  await fresco.result;
  assert.deepEqual(fresco.writes,[],`no-store guardó ${path}`);
}
// Recargar una página también llega como `no-cache`: sin red debe seguir saliendo la guardada.
assert.equal(await (await pedir({path:'/recomendaciones/',cache:'no-cache',mode:'navigate',online:false})).version(),'vieja');
console.log('PASS service worker: no-store y no-cache reciben datos actuales');
