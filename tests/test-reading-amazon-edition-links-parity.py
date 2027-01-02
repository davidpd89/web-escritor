#!/usr/bin/env python3
"""Protege los destinos Amazon de cada formato de compra."""
import importlib.util
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import portada_provisional  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

class Anchors(HTMLParser):
    SOLO = ('a',)  # solo mira enlaces: sin trocear cada ficha entera (02/01: 900 s en Contratos del catálogo)

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.anchors = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.anchors.append(dict(attrs))

catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
spec = importlib.util.spec_from_file_location('reading_builder', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
builder.sin_audiolibros_de_otra_lengua(catalogue['libros'])  # la web no los enseña
errors = []
checked = 0

for book in catalogue['libros']:
    if not portada_provisional.en_la_web(book):
        continue
    options = book.get('formatos_compra', [])
    if not options:
        continue
    relative = Path('recomendaciones/libros') / book['slug'] / 'index.html'
    path = ROOT / relative
    if not path.is_file():
        errors.append(f'{relative}: ficha inexistente')
        continue
    parser = Anchors()
    parser.feed(path.read_text(encoding='utf-8'))
    hrefs = {a.get('href') for a in parser.anchors}
    solo_terceros = (book.get('formatos_solo_terceros') or {}).get('formatos') or ()
    papel_con_precio = any(o.get('precio_centimos') for o in options
                           if o.get('formato') in ('tapa-dura', 'tapa-blanda', 'bolsillo') and o.get('formato') not in solo_terceros)
    for option in options:
        if option.get('formato') in solo_terceros:  # la web no enlaza a lo que solo venden terceros (#2822)
            continue
        # Igual que purchase_formats: un formato hermano sin precio de la API se busca en Amazon, no se enlaza.
        if not option.get('precio_centimos') and option.get('formato') != book.get('formato_edicion'):
            continue
        # El bolsillo solo se enseña con precio, y una tapa sin él solo si ninguna lo tiene (format_box, 27/12).
        if not option.get('precio_centimos') and (option.get('formato') == 'bolsillo' or (
                option.get('formato') in ('tapa-dura', 'tapa-blanda') and papel_con_precio)):
            continue
        checked += 1
        expected = option['url']
        parsed = urlsplit(expected)
        tag = parse_qs(parsed.query).get('tag', [])
        if parsed.hostname not in ('amazon.es', 'www.amazon.es') or not tag or not tag[0]:
            errors.append(f'{relative}: {option["formato"]}: destino sin afiliación válida: {expected}')
        # La web añade language=es_ES para que Amazon.es no muestre el recuadro de compra en inglés.
        if expected not in hrefs and expected + ('&' if '?' in expected else '?') + 'language=es_ES' not in hrefs:
            errors.append(f'{relative}: {option["formato"]}: falta el enlace exacto {expected}')

assert checked > 0, 'No hay formatos de compra declarados para comprobar'
assert not errors, '\n'.join(errors[:60])
print(f'PASS: {checked} destinos comerciales por formato')