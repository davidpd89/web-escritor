"""Ficha de autor: el número de libros va bajo el nombre y lleva a la lista (03/12)."""
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_author_count', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class AuthorCountTest(unittest.TestCase):
    def test_recuento_bajo_el_h1_igual_que_la_lista(self):
        try:
            from reading_catalogue_store import load  # catálogo troceado (#1702): el JSON único deja de existir
        except ImportError:
            def load(p):
                return json.loads(Path(p).read_text(encoding='utf-8'))
        data = load(ROOT / 'data/reading-catalogue.json')
        books = builder.published_books(data)
        builder.index_categories(data)
        authors = [a for a in builder.author_records(ROOT) if any(a['nombre'] in b['autores'] for b in books[:300])][:5]
        self.assertTrue(authors)
        template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        for a in authors:
            html = builder.render_author(a, data, books, template, authors, builder.data_anchor(books))
            found = re.search(r'catalogue-author-count"><a href="#(author-(?:books|upcoming))">(\d+) (?:libros? en el catálogo|ediciones · \d+ obras?)</a>', html)
            self.assertTrue(found, a['nombre'])
            self.assertLess(html.index('</h1>'), found.start(), a['nombre'])
            self.assertLess(found.start(), html.index('id="' + found.group(1) + '"'), a['nombre'])
            # Mismo recuento (ediciones) que el resumen de «Su obra en este catálogo»; la lista agrupa otras ediciones.
            self.assertIn(': ' + found.group(2) + (' libro disponible' if found.group(2) == '1' else ' libros disponibles'), html)

            # Las ediciones agrupadas en «Otras ediciones» no llevan botón: basta con que salga alguno de los precios.
            prices = [' · ' + builder.money(o['precio_centimos']) + '</span> en Amazon <span aria-hidden="true">↗</span>' for b in books
                      if a['nombre'] in b['autores'] and (o := builder.main_offer(b, builder.data_anchor(books)))]
            if prices:
                self.assertTrue(any(p in html for p in prices), a['nombre'])


if __name__ == '__main__':
    unittest.main()
