"""Las páginas de categoría y el RSS de novedades solo enlazan fichas publicadas que existen.

Entra en la puerta de datos de la carga por el patrón `test_*_smoke.py`. El fallo nombra los libros responsables
(los que una página de categoría o el RSS enlaza sin ficha) para que la cuarentena los aparte y el resto siga.
"""
import json
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
sys.path.insert(0, str(ROOT / 'tests'))
from contrato_libros import incumplen  # noqa: E402

SITE = 'https://davidportodiaz.com/'


def published_by_path():
    data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    return {f"recomendaciones/libros/{b['slug']}/": b['id'] for b in data['libros'] if b['estado'] == 'publicado'}, \
        {f"recomendaciones/libros/{b['slug']}/": b['id'] for b in data['libros']}


class CategoryPagesSmoke(unittest.TestCase):
    def test_lists_and_feed_only_link_existing_published_books(self):
        published, every = published_by_path()
        links = []
        for page in sorted((ROOT / 'recomendaciones/categorias').glob('*/**/index.html')):
            html = page.read_text(encoding='utf-8')
            if 'noindex' in html[:400]:
                continue
            graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)[1])['@graph']
            items = next((n for n in graph if n['@type'] == 'ItemList'), {'itemListElement': []})['itemListElement']
            links += [(page.parent.name, i['url'].removeprefix(SITE)) for i in items]
        feed = ROOT / 'recomendaciones/novedades.xml'
        if feed.exists():
            links += [('novedades.xml', i.findtext('link').removeprefix(SITE)) for i in ET.parse(feed).getroot().iter('item')]
        bad = {every.get(rel, rel): f'{origen}: enlaza {rel} sin ficha publicada' for origen, rel in links
               if rel not in published or not (ROOT / rel / 'index.html').exists()}
        incumplen('página de categoría o RSS con un libro sin ficha', bad)


if __name__ == '__main__':
    unittest.main()
