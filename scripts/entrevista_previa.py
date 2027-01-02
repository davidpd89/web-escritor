#!/usr/bin/env python3
"""Cómo va a quedar una entrevista sin publicarla: la pinta, la fotografía en ordenador y móvil y la guarda fuera del repo.

Uso: python scripts/entrevista_previa.py <slug> [--puerto 9297] [--guardar]

Escribe en ~/Entrevistas/<slug>/previa/ (nunca en el escritorio) las dos capturas y la imagen para mandársela («asi-va-tu-pagina.jpg», sin
el pie de la web). Con --guardar mueve después su ficha y sus imágenes a ~/Entrevistas/<slug>/borrador/: el repositorio es
público y hasta que esté aprobada no se sube. Si ya están allí, las trae, hace la previa y las devuelve.
Las portadas del almacén externo salen en blanco en local: el despliegue reescribe sus direcciones.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import importlib.util
import json
import shutil
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARPETA = Path.home() / 'Entrevistas'


def mueve(slug: str, origen: Path, destino: Path) -> int:
    """La ficha y las imágenes `<slug>-*` entre el repo y su carpeta de borrador. `origen`/`destino` son raíces."""
    pares = [(origen / f'data/entrevistas/{slug}.json', destino / f'data/entrevistas/{slug}.json')]
    pares += [(x, destino / 'assets/entrevistas' / x.name) for x in (origen / 'assets/entrevistas').glob(f'{slug}-*')]
    hechos = 0
    for de, a in pares:
        if de.exists():
            a.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(de), a)
            hechos += 1
    return hechos


def fotografia(slug: str, puerto: int, salida: Path) -> None:
    from PIL import Image
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(ROOT / 'scripts'))
    spec = importlib.util.spec_from_file_location('constructor', ROOT / 'scripts/build-reading-catalogue.py')
    constructor = importlib.util.module_from_spec(spec)
    sys.modules['constructor'] = constructor
    spec.loader.exec_module(constructor)
    item = json.loads((ROOT / f'data/entrevistas/{slug}.json').read_text(encoding='utf-8'))
    for bloque in ('preguntas', 'rapidas', 'propias'):
        item[bloque] = [q for q in item.get(bloque, []) if str(q.get('r') or '').strip()]
    destino = ROOT / f'recomendaciones/entrevistas/{slug}/index.html'
    destino.parent.mkdir(parents=True, exist_ok=True)
    plantilla = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
    destino.write_text(constructor.render_interview_page(plantilla, item), encoding='utf-8')

    class Callado(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    servidor = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Callado, directory=str(ROOT)))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    salida.mkdir(parents=True, exist_ok=True)
    try:
        with sync_playwright() as juego:
            pagina = juego.chromium.connect_over_cdp(f'http://127.0.0.1:{puerto}').contexts[0].new_page()
            for nombre, ancho in (('ordenador', 1280), ('movil', 390)):
                pagina.set_viewport_size({'width': ancho, 'height': 900})
                pagina.goto(f'http://127.0.0.1:{servidor.server_port}/recomendaciones/entrevistas/{slug}/', wait_until='load')
                pagina.wait_for_timeout(2500)
                for y in range(0, pagina.evaluate('document.body.scrollHeight'), 700):
                    pagina.evaluate(f'scrollTo(0,{y})')
                    pagina.wait_for_timeout(100)
                if pagina.get_by_text('Ahora no').count() and pagina.get_by_text('Ahora no').first.is_visible():
                    pagina.get_by_text('Ahora no').first.dispatch_event('click')
                pagina.evaluate('scrollTo(0,0)')
                pagina.wait_for_timeout(1500)
                pie = pagina.evaluate("Math.round(document.querySelector('main').getBoundingClientRect().bottom)")
                pagina.screenshot(path=str(salida / f'{nombre}.png'), full_page=True)
                if nombre == 'ordenador':
                    with Image.open(salida / 'ordenador.png') as imagen:
                        imagen.convert('RGB').crop((0, 0, imagen.width, min(pie, imagen.height))).save(salida / 'asi-va-tu-pagina.jpg', quality=85)
            pagina.close()
    finally:
        servidor.shutdown()
        shutil.rmtree(destino.parent, ignore_errors=True)
    print(salida)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('slug')
    p.add_argument('--puerto', type=int, default=9297)
    p.add_argument('--guardar', action='store_true')
    a = p.parse_args()
    borrador = CARPETA / a.slug / 'borrador'
    traida = not (ROOT / f'data/entrevistas/{a.slug}.json').exists()
    if traida and not mueve(a.slug, borrador, ROOT):
        raise SystemExit(f'No hay ficha de {a.slug} ni en el repo ni en {borrador}')
    try:
        fotografia(a.slug, a.puerto, CARPETA / a.slug / 'previa')
    finally:
        if a.guardar or traida:
            mueve(a.slug, ROOT, borrador)


if __name__ == '__main__':
    main()
