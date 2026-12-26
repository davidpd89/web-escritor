"""Mide el primer filtro del catálogo en móvil (390x844, CPU x4): tiempo hasta tener filtro y tarjetas, y bytes (gzip).

uso: python qa/medir-filtro-movil.py <repo> <salida_hub> <legacy|indice> [--buscar texto]
  <salida_hub> lo genera qa/generar-hub-catalogo.py (solo el hub, ~80 s); legacy bloquea el índice y fuerza la descarga de páginas.
Medido el 14/12 con 25.127 libros: legacy 24,8 s y 13,3 MB; índice 8,6 s y 2,5 MB."""
import gzip, http.server, json, mimetypes, sys, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright

repo, hub, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
query = sys.argv[sys.argv.index('--buscar') + 1] if '--buscar' in sys.argv else 'quijote'


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        path = self.path.split('?')[0]
        if path.endswith('/'): path += 'index.html'
        rel = path.lstrip('/')
        f = hub / rel if (hub / rel).is_file() and rel.startswith('recomendaciones/') else repo / rel
        if not f.is_file():
            self.send_response(404); self.end_headers(); return
        body = f.read_bytes()
        kind = mimetypes.guess_type(str(f))[0] or 'application/octet-stream'
        self.send_response(200)
        self.send_header('Content-Type', kind + ('; charset=utf-8' if kind.startswith('text') or kind.endswith('json') else ''))
        if kind.startswith('text') or kind.endswith(('json', 'javascript')):
            body = gzip.compress(body, 6); self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)


srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
res = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    try:
        ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, bypass_csp=True)
        page = ctx.new_page()
        cdp = ctx.new_cdp_session(page)
        cdp.send('Network.enable'); cdp.send('Emulation.setCPUThrottlingRate', {'rate': 4})
        sizes = {}
        reqs = {}
        page.on('response', lambda r: sizes.__setitem__(r.url, int(r.headers.get('content-length', 0))))
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        if mode == 'legacy':
            page.route('**/indice-catalogo.json*', lambda r: r.abort())
            page.route('**/indice-catalogo-*.json*', lambda r: r.abort())  # vista y resto (26/12)
        page.goto(f'http://127.0.0.1:{port}/recomendaciones/', wait_until='load')
        page.wait_for_timeout(2500)
        before = sum(sizes.values())
        t0 = time.time()
        t0 = time.time()
        page.evaluate("q => { const el = document.querySelector('[data-filter=\"q\"]'); el.focus(); el.value = q; el.dispatchEvent(new Event('input', {bubbles: true})); }", query)
        page.wait_for_function("document.querySelector('[data-reading-catalogue]').dataset.catalogueReady==='true' && /\\d/.test(document.querySelector('[data-catalogue-count]').textContent) && !document.querySelector('[data-reading-catalogue]').dataset.facetsPending", timeout=180000)
        res['filtro_listo_s'] = round(time.time() - t0, 2)
        page.wait_for_function("[...document.querySelectorAll('[data-catalogue-book]:not([hidden])')].every(c=>c.children.length>0)", timeout=60000)
        res['tarjetas_pintadas_s'] = round(time.time() - t0, 2)
        res['resultados'] = page.locator('[data-catalogue-count]').inner_text()
        res['visibles'] = page.locator('[data-catalogue-book]:not([hidden])').count()
        res['primer_titulo'] = page.locator('[data-catalogue-book]:not([hidden]) h3').first.inner_text()
        after = sum(sizes.values())
        res['bytes_carga_inicial'] = before
        res['bytes_primer_filtro'] = after - before
        res['peticiones_pagina'] = sum(1 for u in sizes if '/pagina/' in u)
        res['peticion_indice'] = sum(1 for u in sizes if 'indice-catalogo' in u)
        res['errores_js'] = errors[:3]
    finally:
        b.close()
        srv.shutdown()
print(json.dumps(res, ensure_ascii=False))
