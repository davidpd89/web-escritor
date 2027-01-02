const CACHE_NAMESPACE = "david-porto-pwa";
const CACHE_VERSION = `${CACHE_NAMESPACE}-v18`;
const STATIC_CACHE = `${CACHE_VERSION}-static`;
const PAGE_CACHE = `${CACHE_VERSION}-pages`;
const CURRENT_CACHES = new Set([STATIC_CACHE, PAGE_CACHE]);

// Known cache keys from previous versions of this PWA. Keep this explicit:
// activation must never delete unrelated CacheStorage entries on the origin.
const LEGACY_PWA_CACHES = new Set([
  "david-porto-v2026-08-20-launch-1-static",
  "david-porto-v2026-08-20-launch-1-pages",
  "david-porto-pwa-v2-20260813",
  "david-porto-pwa-v2-20260813-assets",
  // v14 -> v15 (2026-09-05): a returning visitor could have cached
  // editorial-public-facts.mjs's stale purchaseUrl:null (from before #384)
  // into v14's STATIC_CACHE before #388 made .mjs network-first. That fix
  // closes it while online, but the same visitor going offline without ever
  // re-fetching it online first could still see the stale copy served as
  // the offline fallback -- a version bump purges the whole cache instead
  // of leaving that narrow window open indefinitely.
  "david-porto-pwa-v14-static",
  "david-porto-pwa-v14-pages",
  // v15 -> v16 (2026-10-05): favicon/PWA icon assets kept the same public
  // URLs while their bytes changed back to the yellow DP brand. Purging v15
  // prevents a returning visitor from being served the stale black-on-white
  // icon from CacheStorage after the restoration deploy.
  "david-porto-pwa-v15-static",
  "david-porto-pwa-v15-pages",
  // v17 -> v18 (2026-12-05): since the apex moved to Cloudflare Workers
  // (#1825) /offline.html answers 307 -> /offline. v17 precached that
  // *redirected* response, and Chrome refuses a redirected response for a
  // navigation (net::ERR_FAILED), so the offline page itself broke.
  "david-porto-pwa-v16-static",
  "david-porto-pwa-v16-pages",
  "david-porto-pwa-v17-static",
  "david-porto-pwa-v17-pages"
]);

// Stable offline shell only. Editorial pages remain network-first and are not
// precached. The two fonts are the minimum V1 subset used by offline.html.
const APP_SHELL = [
  "/offline.html",
  "/manifest.json",
  "/favicon.ico",
  "/assets/david-porto-favicon.png",
  "/assets/icon-512.png",
  "/assets/icon-512-maskable.png",
  "/assets/fonts/is-normal-400-latin.woff2",
  "/assets/fonts/mr-normal-400-700-latin.woff2"
];

function offlineResponse() {
  return new Response("Offline", {
    status: 504,
    statusText: "Offline",
    headers: { "Content-Type": "text/plain; charset=utf-8" }
  });
}

// A response that followed a redirect cannot answer a navigation: Chrome fails
// it with net::ERR_FAILED. Any host may start redirecting a cached URL
// (e.g. /offline.html -> /offline on Cloudflare Workers), so every response is
// stored and served without the redirect flag.
async function withoutRedirect(response) {
  if (!response || !response.redirected) return response;
  return new Response(await response.blob(), {
    status: response.status,
    statusText: response.statusText,
    headers: response.headers
  });
}

async function putIfCacheable(cache, request, response) {
  const cacheControl = response?.headers?.get("Cache-Control") || "";
  const restrictedCache = cacheControl.split(",").some((directive) =>
    /^(?:no-store|private)(?:\s*(?:=|$))/.test(directive.trim().toLowerCase())
  ) || response?.headers?.has("Set-Cookie");
  const pathname = new URL(request.url).pathname.toLowerCase();
  const mime = (response?.headers?.get("Content-Type") || "")
    .split(";", 1)[0].trim().toLowerCase();
  const isJavaScript = /\.(?:js|mjs)$/.test(pathname);
  const isCss = pathname.endsWith(".css");
  const validJavaScriptMime = /^(?:text|application)\/(?:javascript|ecmascript|x-javascript|x-ecmascript)$/.test(mime);
  const compatibleMime = isJavaScript ? validJavaScriptMime : isCss ? mime === "text/css" : true;
  if (response && response.ok && response.status !== 206 && !restrictedCache && compatibleMime) {
    try {
      await cache.put(request, await withoutRedirect(response.clone()));
    } catch (error) {
      // CacheStorage is optional: a failed write must not hide a valid
      // network response or trigger an offline/stale fallback.
      console.warn("PWA cache write failed:", error);
    }
  }
  return response;
}

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(STATIC_CACHE);
    // Atomic by design: every APP_SHELL entry is contract-tested. If one is
    // missing, keep the previous worker rather than activating a partial shell.
    await cache.addAll(APP_SHELL.map((url) => new Request(url, { cache: "reload" })));
    for (const url of APP_SHELL) {
      const stored = await cache.match(url);
      if (stored && stored.redirected) await cache.put(url, await withoutRedirect(stored));
    }
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(
      keys
        .filter((key) => {
          const obsoleteNamespaced = key.startsWith(`${CACHE_NAMESPACE}-`) && !CURRENT_CACHES.has(key);
          return obsoleteNamespaced || LEGACY_PWA_CACHES.has(key);
        })
        .map((key) => caches.delete(key))
    );
    await self.clients.claim();
  })());
});

function isSameOriginGet(request) {
  if (request.method !== "GET") return false;
  return new URL(request.url).origin === self.location.origin;
}

function isRangeOrMediaRequest(request) {
  return request.headers.has("Range") || request.destination === "video" || request.destination === "audio";
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (!isSameOriginGet(request)) return;

  // Explicit no-store requests must bypass CacheStorage entirely.
  // Preserve the network response and rejection without stale fallback.
  if (request.cache === "no-store") {
    event.respondWith(fetch(request));
    return;
  }

  const url = new URL(request.url);

  // API responses are never owned by the PWA cache. This includes assistant
  // config/response endpoints and any future same-origin API: let the browser
  // network stack handle them directly so authenticated/dynamic JSON cannot be
  // served stale or copied into PAGE_CACHE.
  if (url.pathname === "/api" || url.pathname.startsWith("/api/")) return;

  // Do not put media/range traffic through the generic Cache API path. Video and
  // audio commonly use Range requests (206). Correctly serving partial responses
  // from CacheStorage needs dedicated range handling; these large resources are
  // not part of the offline contract, so normal browser/network caching owns them.
  if (isRangeOrMediaRequest(request)) return;

  if (request.mode === "navigate") {
    // Authenticated pages must never enter or read the shared page cache.
    if (request.headers.has("Authorization")) {
      event.respondWith(fetch(request).catch(() => offlineResponse()));
      return;
    }
    event.respondWith(networkFirstPage(request));
    return;
  }

  // Mutable code stays network-first. .mjs modules (editorial-public-facts.mjs,
  // assistant-*.mjs) are just as mutable as .js and were falling through to the
  // /assets/ stale-while-revalidate branch below -- confirmed live as a real
  // bug (2026-09-04): a visitor whose browser had cached editorial-public-
  // facts.mjs from before Las manecillas del recuerdo's purchaseUrl was set
  // (it was null before #384) got served that stale null value on their first
  // load of the new module-based Home CTAs, rendering href="null" (a literal
  // "/null" link) until the background revalidation caught up.
  if (url.pathname.endsWith(".css") || url.pathname.endsWith(".js") || url.pathname.endsWith(".mjs")) {
    event.respondWith(networkFirstStatic(request));
    return;
  }

  // `no-cache` means the page wants a revalidated copy (market prices, sweep
  // date, catalogue fragments). stale-while-revalidate would hand back the old
  // one first, so the network answers (ETag -> 304 in the HTTP cache) and the
  // stored copy is only the offline fallback. Kept after the navigation branch:
  // a page reload also arrives as `no-cache` and has its own offline page.
  if (request.cache === "no-cache") {
    event.respondWith(networkFirstStatic(request, url.pathname.startsWith("/assets/") ? STATIC_CACHE : PAGE_CACHE));
    return;
  }

  // Most /assets/ URLs are deliberately human-readable rather than content-
  // hashed. Cache-first would therefore keep the first bytes forever until a
  // manual CACHE_VERSION bump. That already caused a real stale-video incident.
  // Stale-while-revalidate preserves fast/offline image+font reuse but refreshes
  // the cache in the background whenever the resource is requested online.
  if (url.pathname.startsWith("/assets/")) {
    event.respondWith(staleWhileRevalidate(event, STATIC_CACHE));
    return;
  }

  // The sitemap must reflect the current server representation online.
  // An older cached copy is only an offline fallback.
  // sitemap.xml is an index of sitemap-<group>.xml children: same policy for all.
  if (/^\/sitemap(?:-[a-z0-9]+(?:-[a-z0-9]+)*)?\.xml$/.test(url.pathname)) {
    event.respondWith(networkFirstStatic(request));
    return;
  }

  // Other same-origin GET requests remain stale-while-revalidate.
  event.respondWith(staleWhileRevalidate(event, PAGE_CACHE));
});

async function networkFirstPage(request) {
  let response;
  try {
    response = await fetch(request);
  } catch {
    // The network failed: try cached content without assuming CacheStorage works.
    try {
      const pageCache = await caches.open(PAGE_CACHE);
      const cached = await pageCache.match(request);
      if (cached) return await withoutRedirect(cached);
    } catch (error) {
      console.warn("PWA page cache unavailable:", error);
    }
    try {
      const staticCache = await caches.open(STATIC_CACHE);
      const offline = await staticCache.match("/offline.html");
      if (offline) return await withoutRedirect(offline);
    } catch (error) {
      console.warn("PWA offline cache unavailable:", error);
    }
    return offlineResponse();
  }

  // A successful network request must survive CacheStorage failures.
  try {
    const pageCache = await caches.open(PAGE_CACHE);
    await putIfCacheable(pageCache, request, response);
  } catch (error) {
    console.warn("PWA page cache unavailable:", error);
  }
  return response;
}

async function networkFirstStatic(request, cacheName = STATIC_CACHE) {
  const cache = await caches.open(cacheName);
  try {
    const response = await fetch(request);
    await putIfCacheable(cache, request, response);
    return response;
  } catch {
    return (await cache.match(request)) || offlineResponse();
  }
}

async function staleWhileRevalidate(event, cacheName) {
  const { request } = event;
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  const networkPromise = (async () => {
    try {
      const response = await fetch(request);
      await putIfCacheable(cache, request, response);
      return response;
    } catch {
      return null;
    }
  })();

  if (cached) {
    event.waitUntil(networkPromise.then(() => undefined));
    return cached;
  }

  return (await networkPromise) || offlineResponse();
}
