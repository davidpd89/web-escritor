#!/usr/bin/env python3
"""Protege la navegación hacia editoriales desde libros publicados."""
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path

from contrato_libros import incumplen
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import portada_provisional  # noqa: E402
import reading_autopublicado  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

class PublisherLinks(HTMLParser):
    SOLO = ('a',)  # solo mira enlaces: sin trocear cada ficha entera (02/01: 900 s en Contratos del catálogo)

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            values = dict(attrs)
            if 'catalogue-publisher' in values.get('class', '').split():
                self.links.append(values.get('href', ''))

catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
errors = []
malos = {}  # id del libro -> motivo
checked = 0

for book in catalogue['libros']:
    # Un autopublicado tiene página, pero «Autopublicado» no es una editorial y no enlaza a ninguna (02/01).
    if not portada_provisional.en_la_web(book) or reading_autopublicado.sin_sello(book):
        continue
    # 09/12: los sellos del directorio también tienen ficha de catálogo; el del catálogo manda si hay los dos.
    # 02/01: la misma regla que el constructor (un autopublicado no enlaza a ninguna ficha de sello), no una copia.
    slug = reading_autopublicado.slug_ficha_editorial(book)
    if not slug:
        continue
    expected = '/recomendaciones/editoriales/' + slug + '/'
    relative = Path('recomendaciones/libros') / book['slug'] / 'index.html'
    path = ROOT / relative
    if not path.is_file():
        malos[book['id']] = 'ficha inexistente'
        continue
    parser = PublisherLinks()
    parser.feed(path.read_text(encoding='utf-8'))
    checked += 1
    if expected not in parser.links:
        malos[book['id']] = f'editorial esperada {expected}; enlaces {parser.links}'
    target = ROOT / expected.lstrip('/') / 'index.html'
    if not target.is_file():
        malos[book['id']] = f'destino editorial inexistente: {expected}'

assert checked > 0, 'No se encontraron libros publicados con editorial enlazada'
incumplen('enlace a la editorial desde la ficha', malos)
assert not errors, '\n'.join(errors[:60])
print(f'PASS: {checked} enlaces editoriales verificados')