#!/usr/bin/env python3
"""Genera las guías con enlaces de afiliado de /recursos/ (una por fichero en scripts/guias/).

La cabecera y el pie salen de la portada de Herramientas, como en build-piktochart.py, y el diseño es el de las
entrevistas. Cada guía define en su módulo un diccionario GUIA; aquí solo está la plantilla.

    python scripts/build-guias.py [--check]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from html import escape
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, quote_plus

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / 'scripts' / 'guias'
SITIO = 'https://davidportodiaz.com'
PUBLICADO = REVISADO = '2027-01-02'


def awin(programa: int, guia: str, destino: str) -> str:
    """Enlace de afiliado de Awin. clickref dice en el panel desde qué guía se pulsó."""
    return (f'https://www.awin1.com/cread.php?awinmid={programa}&awinaffid=3201722'
            f'&clickref={guia}&ued={quote(destino, safe="")}')


def amazon(busqueda: str) -> str:
    return f'https://www.amazon.es/s?k={quote_plus(busqueda)}&tag=davidporto-21'


def boton(url: str, texto: str, evento: str, clase: str = 'solapa-boton') -> str:
    return (f'<a class="{clase}" href="{escape(url)}" target="_blank" rel="sponsored nofollow noopener noreferrer" '
            f'data-gc="{evento}">{texto}<span class="sr-only"> (se abre en otra pestaña)</span></a>')


def producto(imagen: str, nombre: str, texto: str, url: str, llamada: str, evento: str) -> str:
    return (f'<li><img src="/assets/guias/{imagen}.webp" width="800" height="800" loading="lazy" decoding="async" '
            f'alt="{escape(nombre)}"><h3>{nombre}</h3><p>{texto}</p>{boton(url, llamada, evento)}</li>')


def rejilla(productos: list[str]) -> str:
    return f'<ul class="g-rejilla">{"".join(productos)}</ul>'


def desplegable(titulo: str, cuerpo: str) -> str:
    return f'<details class="solapa-fondo"><summary>{escape(titulo)}</summary><div>{cuerpo}</div></details>'


def cargar() -> list[dict]:
    guias = []
    for fichero in sorted(CARPETA.glob('*.py')):
        spec = importlib.util.spec_from_file_location(f'guia_{fichero.stem}', fichero)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        guias.append(modulo.guia(SimpleNamespace(**globals())))
    return guias


def principal(g: dict) -> str:
    secciones = ''.join(
        f'<section class="solapa-bloque" id="{ancla}"><header><h2>{titulo}</h2></header>{cuerpo}</section>'
        for ancla, _corto, titulo, cuerpo in g['secciones'])
    preguntas = ''.join(desplegable(p, f'<p>{escape(r)}</p>') for p, r in g['preguntas'])
    secciones += (f'<section class="solapa-bloque" id="preguntas"><header><h2>Preguntas frecuentes</h2></header>{preguntas}</section>'
                  '<div class="g-dudas"><p><strong>¿Tienes dudas?</strong> Escríbeme y te echo una mano.</p>'
                  '<p><a class="solapa-boton" href="/prensa#contacto" data-email-reveal data-email-label-after="Escríbeme" '
                  f'data-email-subject="Dudas: {escape(g["miga"])}">Escríbeme</a></p></div>'
                  '<section class="solapa-bloque" id="sigue"><header><h2>Sigue leyendo</h2></header><ul>'
                  + ''.join(f'<li><a href="{u}">{t}</a></li>' for u, t in g['relacionados']) + '</ul></section>')
    indice = ''.join(f'<li><a href="#{a}">{c}</a></li>' for a, c, _t, _h in g['secciones'])
    indice += '<li><a href="#preguntas">Preguntas</a></li>'
    figura = ''
    if g['retrato']:
        imagen, alt = g['retrato']
        figura = (f'<figure class="solapa-retrato"><img src="/assets/guias/{imagen}.webp" width="800" height="800" '
                  f'fetchpriority="high" alt="{escape(alt)}"></figure>')
    return f'''<main id="contenido" tabindex="-1" class="v1-main solapa">
<nav class="breadcrumb" aria-label="Ruta"><a href="/">Inicio</a> / <span aria-current="page">{g['miga']}</span></nav>
<div class="solapa-cabecera">
<div>
<p class="solapa-etiqueta">{g['etiqueta']}</p>
<h1><span class="solapa-nombre">{g['h1']}</span></h1>
<p class="solapa-frase">{g['frase']}</p>
<p class="pk-acciones">{g['acciones']}</p>
</div>
{figura}
</div>
<div class="solapa-columnas">
<article>
<p class="solapa-entradilla">{g['entradilla']}</p>
{secciones}
</article>
<aside class="solapa-lado pk-indice">
<nav class="solapa-lado__sigue" aria-label="En esta guía"><p class="solapa-etiqueta">En esta guía</p><ul>{indice}</ul></nav>
</aside>
</div>
</main>'''


def datos(g: dict) -> str:
    url = f'{SITIO}/recursos/{g["slug"]}/'
    bloques = [
        {'@context': 'https://schema.org', '@type': 'Article', 'headline': g['titulo'], 'description': g['descripcion'],
         'url': url, 'inLanguage': 'es', 'datePublished': PUBLICADO, 'dateModified': REVISADO,
         **({'image': f'{SITIO}/assets/guias/{g["retrato"][0]}.webp'} if g['retrato'] else {}),
         'author': {'@type': 'Person', 'name': 'David Porto Díaz', 'url': f'{SITIO}/autor'}},
        {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Inicio', 'item': f'{SITIO}/'},
            {'@type': 'ListItem', 'position': 2, 'name': g['miga'], 'item': url}]},
        # Sin FAQPage: el sitio lo retiró (tests/test-faq-schema-retirement.py); las preguntas siguen visibles.
    ]
    return ''.join(f'<script type="application/ld+json">{json.dumps(d, ensure_ascii=False)}</script>\n' for d in bloques)


def al_dia(texto: str, g: dict) -> str:
    """Solo lo que es de la guía: contenido y datos estructurados. La tarjeta de compartir, las huellas de CSS y el
    armazón los ponen otros pasos y se conservan."""
    texto = re.sub(r'(?:<script type="application/ld\+json">.*?</script>\n)+', lambda _: datos(g), texto, count=1, flags=re.S)
    return re.sub(r'<main\b.*?</main>', lambda _: principal(g), texto, count=1, flags=re.S)


def pagina(g: dict) -> str:
    url = f'{SITIO}/recursos/{g["slug"]}/'
    texto = (RAIZ / 'herramientas' / 'index.html').read_text(encoding='utf-8').replace(' data-herramientas-page', '')
    texto = texto.replace(f'{SITIO}/herramientas/" />', f'{url}" />')
    texto = re.sub(r'<title>.*?</title>', lambda _: f'<title>{g["titulo"]}</title>', texto, count=1)
    for clave, valor in (('name="description"', g['descripcion']), ('property="og:title"', g['titulo']),
                         ('property="og:description"', g['descripcion']), ('name="twitter:title"', g['titulo']),
                         ('name="twitter:description"', g['descripcion'])):
        texto = re.sub(rf'(<meta {clave} content=")[^"]*(")', lambda m, v=valor: m[1] + escape(v) + m[2], texto, count=1)
    # Sin barra de sección: la de la portada de Herramientas no vale para una guía de lectores.
    texto = re.sub(r'<!-- section-context:start.*?<!-- section-context:end -->\n?', '', texto, flags=re.S)
    texto = re.sub(r'<script type="application/ld\+json">.*?</script>\n?', '', texto, flags=re.S)
    estilos = ('<link rel="stylesheet" href="/assets/entrevista.css?v=3" />\n'
               '<link rel="stylesheet" href="/assets/piktochart.css?v=3" />\n'
               '<link rel="stylesheet" href="/assets/guias.css?v=1" />\n')
    texto = texto.replace('</head>', estilos + datos(g) + '</head>', 1)
    texto = re.sub(r'<main\b.*?</main>', lambda _: principal(g), texto, count=1, flags=re.S)
    return re.sub(r'\s*<script src="/assets/herramientas-hub\.js[^>]*></script>', '', texto)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='falla si alguna guía no está al día')
    args = parser.parse_args()
    atrasadas = []
    for g in cargar():
        # Los mismos límites que scripts/check-seo-meta-quality.py, que solo se ejecuta entero en main.
        for campo, minimo, maximo in (('titulo', 20, 75), ('descripcion', 40, 175)):
            if not minimo <= len(g[campo]) <= maximo:
                sys.exit(f"{g['slug']}: {campo} de {len(g[campo])} caracteres (de {minimo} a {maximo})")
        salida = RAIZ / 'recursos' / g['slug'] / 'index.html'
        if args.check:
            # El armazón (cabecera y pie) lo vigila build-site-shell.py: aquí solo el contenido propio.
            if not salida.exists() or principal(g) not in salida.read_text(encoding='utf-8'):
                atrasadas.append(g['slug'])
            continue
        salida.parent.mkdir(parents=True, exist_ok=True)
        contenido = al_dia(salida.read_text(encoding='utf-8'), g) if salida.exists() else pagina(g)
        salida.write_text(contenido, encoding='utf-8', newline='\n')
        print(salida.relative_to(RAIZ).as_posix())
    if atrasadas:
        print(f'guías desactualizadas ({", ".join(atrasadas)}): python scripts/build-guias.py', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
