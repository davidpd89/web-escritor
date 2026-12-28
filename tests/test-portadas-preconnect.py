"""Las páginas con portada abren la conexión al host de las portadas antes de pedir la imagen (LCP, 15/12).

Las portadas viven en davidpd89.github.io (otro origen); sin preconnect el navegador paga DNS+TCP+TLS
cuando ya ha leído el <img>. Medido en vivo (4G emulada, 3 pasadas): LCP de ficha 2,7 s -> 1,2 s.
Sin `crossorigin`: las imágenes sin ese atributo usan el grupo de conexiones con credenciales.
"""
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

HOST = 'https://davidpd89.github.io'
LINK = re.compile(r'<link\b[^>]*\brel="preconnect"[^>]*>')

spec = importlib.util.spec_from_file_location('reading_catalogue', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def preconnects(html):
    head = html.split('</head>', 1)[0]
    return [l for l in LINK.findall(head) if f'href="{HOST}"' in l]


template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
found = preconnects(template)
assert len(found) == 1, 'la plantilla del catálogo debe llevar un único preconnect al host de portadas'
assert 'crossorigin' not in found[0], 'el preconnect de imágenes va sin crossorigin'
assert template.index(found[0]) < template.index('rel="stylesheet"'), 'el preconnect va antes de las hojas de estilo'

data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
m.index_categories(data, reparto=False)  # sin índice, pintar una ficha rehace los derivados de todo el catálogo (6 min)
book = next(b for b in data['libros'] if b['estado'] == 'publicado')
assert len(preconnects(m.render_book(data, book, template))) == 1, 'la ficha generada lleva el preconnect'
assert len(preconnects(m.render_hub(data, [book], template))) == 1, 'el listado generado lleva el preconnect'
print('portadas-preconnect: ok')
