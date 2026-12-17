#!/usr/bin/env python3
"""Recorrido exploratorio «como lector» (todo menos /recomendaciones/).

Sirve el árbol del repo con un servidor propio (404.html como en Cloudflare) y recorre las páginas a 390x844
táctil y 1280x800 con chromium.launch() sin opciones. Por página recoge: errores de consola y pageerror,
peticiones 4xx/5xx, desbordamiento horizontal, elementos fuera de pantalla, imágenes rotas y página vacía.

    python qa/recorrido_lector.py [--puerto 9372] [--salida .tmp-recorrido] [--max 400]

Solo escribe en qa-artifacts/<--salida> (capturas + resultados.json). Cierra el navegador y el servidor siempre.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import re
import socketserver
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import salida_qa  # noqa: E402
from urllib.parse import urldefrag, urljoin, urlparse

ROOT = Path(__file__).resolve().parents[1]
EXCLUIDAS = ('/recomendaciones/', '/pagefind/', '/lab/', '/herramientas/auditor-web/')
VIEWPORTS = {
    'movil': dict(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, device_scale_factor=1),
    'escritorio': dict(viewport={'width': 1280, 'height': 800}, device_scale_factor=1),
}
# viewports extra (--extra): móvil estrecho, móvil apaisado y tableta
EXTRA = {
    'movil-320': dict(viewport={'width': 320, 'height': 568}, has_touch=True, is_mobile=True, device_scale_factor=1),
    'movil-apaisado': dict(viewport={'width': 844, 'height': 390}, has_touch=True, is_mobile=True, device_scale_factor=1),
    'tableta': dict(viewport={'width': 768, 'height': 1024}, has_touch=True, is_mobile=True, device_scale_factor=1),
}


class Manejador(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # silencio
        pass

    def translate_path(self, path):
        # Cloudflare Pages: /prensa -> prensa.html
        ruta = super().translate_path(path)
        p = Path(ruta)
        if not p.exists() and p.name and p.with_name(p.name + '.html').exists():
            return str(p.with_name(p.name + '.html'))
        return ruta

    def send_error(self, code, message=None, explain=None):
        if code == 404 and (ROOT / '404.html').exists():
            cuerpo = (ROOT / '404.html').read_bytes()
            self.send_response(404)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(cuerpo)))
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(cuerpo)
            return
        super().send_error(code, message, explain)


class Servidor(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def servir(puerto: int) -> Servidor:
    srv = Servidor(('127.0.0.1', puerto), functools.partial(Manejador, directory=str(ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def urls_del_sitio(max_urls: int, por_familia: int = 8) -> list[str]:
    """Rutas del mapa del sitio + sitemap, sin la zona del catálogo."""
    rutas: list[str] = []
    vistos: set[str] = set()

    def anadir(r: str) -> None:
        r = urldefrag(r)[0]
        if not r.startswith('/') or r in vistos or any(r.startswith(x) for x in EXCLUIDAS):
            return
        if re.search(r'\.(xml|txt|json|ics|png|jpe?g|webp|svg|pdf|js|css|ico)$', r):
            return
        vistos.add(r)
        rutas.append(r)

    mapa = ROOT / 'mapa-del-sitio' / 'index.html'
    if mapa.exists():
        for h in re.findall(r'href="([^"]+)"', mapa.read_text(encoding='utf-8')):
            if h.startswith('/'):
                anadir(h.split('?')[0])
    for sm in ROOT.glob('sitemap*.xml'):
        for loc in re.findall(r'<loc>([^<]+)</loc>', sm.read_text(encoding='utf-8')):
            anadir(urlparse(loc).path)
    # muestreo: como mucho `por_familia` páginas por primera carpeta (atlas, cuaderno… tienen cientos casi iguales)
    cuenta: dict[str, int] = {}
    muestra = []
    for r in rutas:
        fam = r.strip('/').split('/')[0]
        cuenta[fam] = cuenta.get(fam, 0) + 1
        if cuenta[fam] <= por_familia:
            muestra.append(r)
    return muestra[:max_urls]


JS_REVISION = r"""
() => {
  const de = document.documentElement, vw = de.clientWidth, out = {};
  out.scrollW = de.scrollWidth; out.clientW = vw;
  out.bodyScrollW = document.body.scrollWidth;
  out.texto = (document.body.innerText || '').trim().length;
  out.h1 = document.querySelectorAll('h1').length;
  const fuera = [];
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || cs.position === 'fixed') continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    if (el.closest('[hidden],[aria-hidden="true"],.sr-only,.visually-hidden,dialog:not([open]),pre,code,table,[data-scroll-x],.scroll-x')) continue;
    // ignora lo que vive dentro de un contenedor con scroll horizontal propio
    let p = el.parentElement, scroller = false;
    while (p && p !== document.body) {
      const o = getComputedStyle(p).overflowX;
      if ((o === 'auto' || o === 'scroll' || o === 'hidden') && p.scrollWidth > p.clientWidth) { scroller = true; break; }
      p = p.parentElement;
    }
    if (scroller) continue;
    if (r.right > vw + 1 || r.left < -1) {
      fuera.push((el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '')) + ' [' + Math.round(r.left) + ',' + Math.round(r.right) + ']');
      if (fuera.length >= 6) break;
    }
  }
  out.fuera = fuera;
  out.imgRotas = [...document.images].filter(i => i.complete && i.naturalWidth === 0 && i.currentSrc && !i.closest('[hidden]')).map(i => i.currentSrc).slice(0, 5);
  out.title = document.title;
  return out;
}
"""


def revisar_pagina(page, base: str, ruta: str, vp: str, hallazgos: list[dict], salida: Path, guardar: bool = True) -> None:
    consola: list[str] = []
    malas: list[str] = []

    def al_consola(m):
        if m.type in ('error',):
            t = m.text
            # los 4xx de recursos ya salen en 'malas'
            if 'Failed to load resource' in t:
                return
            consola.append(t[:200])

    def al_resp(r):
        if r.status >= 400 and r.url.startswith(base):
            malas.append(f'{r.status} {r.url[len(base):]}')

    page.on('console', al_consola)
    page.on('pageerror', lambda e: consola.append('PAGEERROR ' + str(e)[:200]))
    page.on('response', al_resp)
    try:
        resp = page.goto(base + ruta, wait_until='load', timeout=30000)
        page.wait_for_timeout(500)
        # recorrer la página para disparar lazy-load
        alto = page.evaluate('document.documentElement.scrollHeight')
        y = 0
        while y < min(alto, 12000):
            page.evaluate(f'window.scrollTo(0,{y})')
            page.wait_for_timeout(60)
            y += 700
        page.evaluate('window.scrollTo(0,0)')
        page.wait_for_timeout(200)
        info = page.evaluate(JS_REVISION)
    except Exception as e:  # noqa: BLE001
        hallazgos.append(dict(ruta=ruta, vp=vp, tipo='navegacion', detalle=str(e)[:200]))
        page.remove_listener('console', al_consola)
        return
    estado = resp.status if resp else None
    problemas = []
    if estado and estado >= 400 and ruta != '/404.html':
        problemas.append(('http', str(estado)))
    for m in consola:
        problemas.append(('consola', m))
    for m in sorted(set(malas)):
        problemas.append(('peticion', m))
    if info['scrollW'] > info['clientW'] + 1:
        problemas.append(('desbordamiento', f"scrollWidth {info['scrollW']} > {info['clientW']}"))
    if info['fuera']:
        problemas.append(('fuera-de-pantalla', '; '.join(info['fuera'])))
    for s in info['imgRotas']:
        problemas.append(('imagen-rota', s))
    if info['texto'] < 200:
        problemas.append(('pagina-vacia', f"{info['texto']} caracteres"))
    if info['h1'] != 1:
        problemas.append(('h1', f"{info['h1']} h1"))
    for tipo, det in problemas:
        hallazgos.append(dict(ruta=ruta, vp=vp, tipo=tipo, detalle=det))
    if problemas and guardar:
        nombre = re.sub(r'[^a-z0-9]+', '-', ruta.lower()).strip('-') or 'inicio'
        try:
            page.screenshot(path=str(salida / f'{vp}-{nombre[:80]}.png'), full_page=False)
        except Exception:  # noqa: BLE001
            pass
    page.remove_listener('console', al_consola)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--puerto', type=int, default=9372)
    ap.add_argument('--salida', default='.tmp-recorrido')
    ap.add_argument('--max', type=int, default=400)
    ap.add_argument('--por-familia', type=int, default=8)
    ap.add_argument('--extra', action='store_true', help='solo los viewports extra (320, apaisado, tableta)')
    a = ap.parse_args()
    salida = salida_qa.directorio(a.salida)
    rutas = urls_del_sitio(a.max, a.por_familia)
    srv = servir(a.puerto)
    base = f'http://127.0.0.1:{a.puerto}'
    hallazgos: list[dict] = []
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            navegador = p.chromium.launch()
            try:
                for vp, cfg in (EXTRA if a.extra else VIEWPORTS).items():
                    ctx = navegador.new_context(**cfg)
                    for ruta in rutas:
                        page = ctx.new_page()
                        try:
                            revisar_pagina(page, base, ruta, vp, hallazgos, salida)
                        finally:
                            page.close()
                    ctx.close()
            finally:
                navegador.close()
    finally:
        srv.shutdown()
    (salida / 'resultados.json').write_text(json.dumps(dict(paginas=len(rutas), hallazgos=hallazgos), ensure_ascii=False, indent=1), encoding='utf-8')
    por_tipo: dict[str, int] = {}
    for h in hallazgos:
        por_tipo[h['tipo']] = por_tipo.get(h['tipo'], 0) + 1
    print(f'{len(rutas)} páginas x 2 viewports; hallazgos: {por_tipo}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
