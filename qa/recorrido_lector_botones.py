#!/usr/bin/env python3
"""Barrido de botones inertes: pulsa cada botón visible (sin enviar formularios) y marca los que no cambian nada
(sin mutaciones del DOM, sin navegación, sin diálogo, sin portapapeles) o que provocan errores de consola.

    python qa/recorrido_lector_botones.py [--puerto 9378] [paginas...]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recorrido_lector as base_mod  # noqa: E402

PAGINAS = [
    '/', '/cuaderno/', '/herramientas/', '/eventos', '/ferias', '/premios', '/prensa', '/autor', '/mapa-del-sitio/', '/empieza-aqui/',
    '/atlas-literario/', '/atlas-literario/barcelona/', '/clubes-de-lectura/', '/comunidad/', '/lectores-beta/', '/apoyar/', '/accesibilidad/',
    '/herramientas/contador-palabras/', '/herramientas/que-tipo-de-lector-eres/', '/herramientas/tarjeta-estoy-leyendo/',
    '/herramientas/kit-prensa-escritores/', '/herramientas/json-ld-escritores/', '/herramientas/eventos-ics/', '/herramientas/personajes/',
    '/herramientas/entrevista-familiar/', '/herramientas/auditor-pagina-libro/', '/herramientas/metadatos-libro/', '/asistente/',
    '/cuaderno/sistema-de-magia-noveris/', '/cuaderno/que-es-el-portal-fantasy/', '/gracias-suscripcion/', '/convocatorias-escritores/',
]
OMITIR = ('submit', 'reset')
JS_OBS = """() => { window.__mut = 0; const o = new MutationObserver(l => { window.__mut += l.length; }); o.observe(document, {subtree: true, childList: true, attributes: true, characterData: true}); window.__obs = o; }"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--puerto', type=int, default=9378)
    ap.add_argument('paginas', nargs='*')
    a = ap.parse_args()
    paginas = a.paginas or PAGINAS
    srv = base_mod.servir(a.puerto)
    base = f'http://127.0.0.1:{a.puerto}'
    fallos: list[str] = []
    total = 0
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch()
            try:
                for vp in ('movil', 'escritorio'):
                    c = nav.new_context(**base_mod.VIEWPORTS[vp], permissions=['clipboard-read', 'clipboard-write'])
                    for ruta in paginas:
                        page = c.new_page()
                        errs: list[str] = []
                        page.on('pageerror', lambda e: errs.append('PAGEERROR ' + str(e)[:140]))
                        page.on('console', lambda m: errs.append(m.text[:140]) if m.type == 'error' and 'Failed to load' not in m.text else None)
                        page.route('**/*workers.dev*', lambda r: r.fulfill(status=200, content_type='application/json', body='{}'))
                        try:
                            page.goto(base + ruta, wait_until='load', timeout=30000)
                            page.wait_for_timeout(500)
                            page.evaluate("document.querySelector('[data-intro-enter]')?.click()")
                            n = page.locator('button:visible, summary:visible, [role=button]:visible, [role=tab]:visible').count()
                            for i in range(min(n, 60)):
                                if page.url != base + ruta and not page.url.startswith(base + ruta.split('#')[0]):
                                    page.goto(base + ruta, wait_until='load'); page.wait_for_timeout(300)
                                el = page.locator('button:visible, summary:visible, [role=button]:visible, [role=tab]:visible').nth(i)
                                try:
                                    tipo = el.get_attribute('type') or ''
                                    if tipo in OMITIR or el.is_disabled():
                                        continue
                                    etq = (el.get_attribute('aria-label') or el.inner_text() or el.get_attribute('class') or '?').strip().replace('\n', ' ')[:50]
                                    if el.evaluate("e => !!e.closest('[data-explore-dialog], dialog')"):
                                        continue
                                    url0 = page.url
                                    page.evaluate(JS_OBS)
                                    antes_dlg = page.evaluate("document.querySelectorAll('dialog[open]').length")
                                    el.scroll_into_view_if_needed(timeout=2000)
                                    b = el.bounding_box()
                                    if not b:
                                        continue
                                    total += 1
                                    if vp == 'movil':
                                        page.touchscreen.tap(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)
                                    else:
                                        page.mouse.click(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)
                                    page.wait_for_timeout(350)
                                    mut = page.evaluate('window.__mut || 0')
                                    dlg = page.evaluate("document.querySelectorAll('dialog[open]').length")
                                    if page.url == url0 and mut == 0 and dlg == antes_dlg:
                                        # ¿tiene aria-expanded/pressed/selected? entonces debería haber cambiado (ya contado en mut)
                                        fallos.append(f'[{vp}] {ruta}: botón «{etq}» no cambia nada al pulsarlo')
                                    if dlg > antes_dlg:
                                        page.keyboard.press('Escape'); page.wait_for_timeout(200)
                                except Exception as e:  # noqa: BLE001
                                    if 'Timeout' not in str(e):
                                        fallos.append(f'[{vp}] {ruta}: botón {i}: {str(e).splitlines()[0][:100]}')
                        finally:
                            for m in dict.fromkeys(errs):
                                fallos.append(f'[{vp}] {ruta}: consola: {m}')
                            page.close()
                    c.close()
            finally:
                nav.close()
    finally:
        srv.shutdown()
    print(f'{total} botones pulsados; {len(fallos)} hallazgos')
    for f in fallos:
        print('-', f)
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
