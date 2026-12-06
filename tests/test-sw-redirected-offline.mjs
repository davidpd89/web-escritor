// Regression (05/12): since the apex moved to Cloudflare Workers (#1825),
// /offline.html answers 307 -> /offline. The service worker precached that
// redirected response and served it for an offline navigation; Chrome rejects
// a redirected response for a navigation (net::ERR_FAILED), so Live production
// PWA QA failed on main. Every stored or served response must drop the flag.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const origin = 'https://davidportodiaz.com';
const listeners = new Map();
const store = new Map();
const key = (r) => new URL(typeof r === 'string' ? r : r.url, origin).pathname;
function redirected(body) {
  const r = new Response(body, {status: 200, headers: {'Content-Type': 'text/html; charset=utf-8'}});
  Object.defineProperty(r, 'redirected', {value: true});
  return r;
}
// Entries are kept as {body, redirected} so every match() rebuilds a Response
// with the same flag, as CacheStorage does.
const entry = async (resp) => ({body: await resp.text(), redirected: resp.redirected});
const rebuild = (e) => { const r = new Response(e.body, {headers: {'Content-Type': 'text/html'}}); if (e.redirected) Object.defineProperty(r, 'redirected', {value: true}); return r; };
const cache = {
  addAll: async (reqs) => { for (const r of reqs) store.set(key(r), {body: '<h1>Sin conexión</h1>', redirected: true}); },
  match: async (r) => (store.has(key(r)) ? rebuild(store.get(key(r))) : undefined),
  put: async (r, resp) => { store.set(key(r), await entry(resp)); }
};
let online = true;
const sandbox = {
  URL, Response, Headers, console,
  Request: class extends Request { constructor(i, init) { super(typeof i === 'string' ? new URL(i, origin) : i, init); } },
  caches: {open: async () => cache, keys: async () => [], delete: async () => true},
  fetch: async () => { if (!online) throw new TypeError('offline'); return redirected('<p>pagina</p>'); },
  self: {location: {origin}, addEventListener: (t, f) => listeners.set(t, f), skipWaiting: async () => {}, clients: {claim: async () => {}}}
};
vm.runInNewContext(readFileSync('service-worker.js', 'utf8'), sandbox);

let install;
listeners.get('install')({waitUntil(p) { install = p; }});
await install;
for (const [path, resp] of store) assert.equal(resp.redirected, false, `precache kept a redirected response for ${path}`);

// Online navigation: the copy written to the page cache must be clean too.
let served;
const nav = (url) => ({request: new sandbox.Request(url, {mode: 'same-origin'}), respondWith(p) { served = p; }, waitUntil() {}});
const navEvent = nav('/libro/');
Object.defineProperty(navEvent.request, 'mode', {value: 'navigate'});
listeners.get('fetch')(navEvent);
await served;
assert.equal(store.get('/libro/').redirected, false, 'page cache stored a redirected response');

// Offline navigation to an uncached page falls back to offline.html without the flag.
online = false;
const offEvent = nav('/otra/');
Object.defineProperty(offEvent.request, 'mode', {value: 'navigate'});
listeners.get('fetch')(offEvent);
const fallback = await served;
assert.ok(fallback, 'offline navigation got no response');
assert.equal(fallback.redirected, false, 'offline fallback is a redirected response (net::ERR_FAILED in Chrome)');
assert.match(await fallback.text(), /Sin conexión/);

// Even a redirected entry left by an older worker is cleaned when served.
store.set('/offline.html', {body: '<h1>Sin conexión</h1>', redirected: true});
const oldEvent = nav('/vieja/');
Object.defineProperty(oldEvent.request, 'mode', {value: 'navigate'});
listeners.get('fetch')(oldEvent);
assert.equal((await served).redirected, false);
console.log('PASS redirected responses are never stored nor served');
