#!/usr/bin/env python3
"""Teclado como lector: enlace «saltar al contenido» y foco visible en los primeros 40 Tab de cada página.

    python qa/recorrido_lector_foco.py [--puerto 9380] [paginas...]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recorrido_lector as base_mod  # noqa: E402

PAGINAS = ['/', '/cuaderno/', '/herramientas/', '/eventos', '/ferias', '/premios', '/prensa', '/autor', '/mapa-del-sitio/', '/empieza-aqui/',
           '/atlas-literario/', '/clubes-de-lectura/', '/comunidad/', '/lectores-beta/', '/apoyar/', '/convocatorias-escritores/',
           '/herramientas/contador-palabras/', '/cuaderno/sistema-de-magia-noveris/', '/404.html']
JS_ESTILO = """() => { const a = document.activeElement; if (!a || a === document.body) return null; const cs = getComputedStyle(a); const r = a.getBoundingClientRect();
  const visible = (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0 && cs.outlineColor !== 'rgba(0, 0, 0, 0)') || (cs.boxShadow && cs.boxShadow !== 'none') || cs.textDecorationLine.includes('underline') || a.matches('input,textarea,select');
  return {tag: a.tagName.toLowerCase() + (a.id ? '#' + a.id : '') + (a.className && typeof a.className === 'string' ? '.' + a.className.trim().split(/\\s+/)[0] : ''), txt: (a.getAttribute('aria-label') || a.textContent || '').trim().slice(0, 30), visible,
    enPantalla: r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth, w: r.width, h: r.height}; }"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--puerto', type=int, default=9380)
    ap.add_argument('paginas', nargs='*')
    a = ap.parse_args()
    srv = base_mod.servir(a.puerto)
    base = f'http://127.0.0.1:{a.puerto}'
    fallos: list[str] = []
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch()
            try:
                c = nav.new_context(**base_mod.VIEWPORTS['escritorio'])
                for ruta in a.paginas or PAGINAS:
                    page = c.new_page()
                    try:
                        page.goto(base + ruta, wait_until='load'); page.wait_for_timeout(500)
                        page.evaluate("document.querySelector('[data-intro-enter]')?.click()"); page.wait_for_timeout(500)
                        page.keyboard.press('Tab')
                        primero = page.evaluate(JS_ESTILO)
                        if not primero or not re_skip(primero['txt']):
                            fallos.append(f'{ruta}: el primer Tab no cae en «saltar al contenido» (cae en {primero and primero["txt"]!r})')
                        vistos = set()
                        for i in range(40):
                            e = page.evaluate(JS_ESTILO)
                            if e is None:
                                fallos.append(f'{ruta}: Tab {i}: el foco se pierde (body)')
                                break
                            clave = e['tag'] + e['txt']
                            if clave in vistos and i > 3:
                                break
                            vistos.add(clave)
                            if not e['visible']:
                                fallos.append(f'{ruta}: Tab {i}: «{e["txt"]}» ({e["tag"]}) sin indicador de foco visible')
                            if not e['enPantalla'] and e['w'] > 0:
                                fallos.append(f'{ruta}: Tab {i}: «{e["txt"]}» ({e["tag"]}) enfocado pero fuera de pantalla')
                            page.keyboard.press('Tab')
                    finally:
                        page.close()
                c.close()
            finally:
                nav.close()
    finally:
        srv.shutdown()
    unicos = list(dict.fromkeys(fallos))
    print(f'{len(unicos)} hallazgos')
    for f in unicos:
        print('-', f)
    return 1 if unicos else 0


def re_skip(txt: str) -> bool:
    t = txt.lower()
    return 'salt' in t or 'ir al' in t or 'contenido' in t


if __name__ == '__main__':
    sys.exit(main())
