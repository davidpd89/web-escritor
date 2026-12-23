"""Páginas de género: lo que dice la cabecera y lo que muestran las listas tienen que cuadrar (ronda exploratoria samuel84).

- Un libro no sale dos veces en la misma página (antes «Por dónde empezar» y «Novedades» podían repetirlo, y el
  ItemList de schema.org también).
- «N libros (X ya publicados y Y próximos lanzamientos)»: si X + Y no llega a N, la cabecera dice cuántos faltan
  (libros solo con mes o año futuro) en vez de dejar un hueco sin explicar."""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
spec = importlib.util.spec_from_file_location('catalogue_builder_coherencia', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def list_hrefs(html):
    """Enlaces «Ver ficha» de todas las listas de la página, en orden."""
    return re.findall(r'class="catalogue-list-ficha" href="([^"]+)"', html)


class GenreCoherenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = builder.published_books(cls.data)
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.hubs = builder.genre_hubs(cls.data, cls.books)
        # Como el constructor: un solo hub_context para todos los géneros, y cada página se renderiza una vez para
        # todos los tests (639 s en CI al recalcular el contexto del catálogo entero en cada render, tres veces por género).
        cls.ctx = builder.hub_context(cls.data, cls.books)
        cls._html = {}

    def tearDown(self):
        builder.GENRE_PICKS.clear()
        builder.GENRE_PICKS.update(builder.load_genre_picks(ROOT))

    def render(self, c, selected, cached=True):
        if not cached:
            return builder.render_genre(c, selected, self.data, self.books, self.template, self.hubs, (), self.ctx)
        if c['id'] not in self._html:
            self._html[c['id']] = self.render(c, selected, cached=False)
        return self._html[c['id']]

    def test_pick_that_is_also_a_novelty_is_listed_once(self):
        anchor = builder.data_anchor(self.books)
        for c, selected in self.hubs:
            recent = [b for b in builder._newest_first([b for b in selected if builder.is_released(b, anchor)]) if builder.badge(b, anchor) == 'novedad']
            if len(recent) >= builder.GENRE_PICKS_MIN:
                break
        else:
            self.skipTest('ningún género con novedades en los datos')
        builder.GENRE_PICKS.clear()
        builder.GENRE_PICKS[c['slug']] = [(b['id'], 'Motivo de prueba número ' + str(i) + ' para entrar en el género.') for i, b in enumerate(recent[:builder.GENRE_PICKS_MIN])]
        hrefs = list_hrefs(self.render(c, selected, cached=False))
        self.assertEqual(len(hrefs), len(set(hrefs)), 'un libro sale dos veces en la misma página de género')

    def test_no_genre_page_repeats_a_book(self):
        for c, selected in self.hubs:
            html = self.render(c, selected)
            hrefs = list_hrefs(html)
            self.assertEqual(len(hrefs), len(set(hrefs)), c['id'] + ': libro repetido en las listas')
            ld = re.findall(r'"url": ?"(https://[^"]+/libros/[^"]+)"', html)
            self.assertEqual(len(ld), len(set(ld)), c['id'] + ': libro repetido en el ItemList')

    def test_header_split_accounts_for_every_book(self):
        checked = 0
        for c, selected in self.hubs:
            html = self.render(c, selected)
            m = re.search(r'<p>[^<]*?([\d]+) libros? en este catálogo \(([^)]*)\)', html)
            if not m:
                continue
            total = int(m.group(1))
            numbers = [int(n) for n in re.findall(r'(\d+) (?:ya publicados?|próximos? lanzamientos?|sin día)', m.group(2))]
            checked += 1
            self.assertEqual(sum(numbers), total, c['id'] + ': «' + m.group(0) + '» no suma el total')
        self.assertGreater(checked, 0)

    def test_header_names_the_books_without_exact_day(self):
        anchor = builder.data_anchor(self.books)
        for c, selected in self.hubs:
            pending = [b for b in selected if not builder.is_released(b, anchor) and b.get('fecha_publicacion', '') <= anchor]
            upcoming = [b for b in selected if b.get('fecha_publicacion', '') > anchor]
            if pending and upcoming:
                self.assertRegex(self.render(c, selected), r'\(\d+ ya publicados?, \d+ próximos? lanzamientos? y ' + str(len(pending)) + ' sin día')
                return
        self.skipTest('ningún género con libros solo de mes/año futuro en los datos')

    def test_catalogue_genres_are_the_catalogue_with_the_genre_checked(self):
        """Todos los géneros (A+, 20-21/12): la página del género es el catálogo con ese género marcado y su URL; el JS
        conoce la ruta para que marcar solo ese género en /recomendaciones/ lleve a ella."""
        ctx = self.ctx
        seen = 0
        for c, selected in self.hubs:
            if not builder.is_catalogue_genre(c):
                continue
            seen += 1
            html = self.render(c, selected)
            box = f'id="genero={c["id"]}" name="genero" value="{c["id"]}" data-facet="genero" checked>'
            self.assertIn(box, html, c['id'] + ': sin la casilla del género marcada')
            self.assertIn('data-catalogue-format-page="genero"', html)
            self.assertIn('data-route-extra="genero:' + c['id'] + '"', html)
            self.assertIn('genero:' + c['id'], ctx['genre_routes'])
            self.assertEqual(html.count('application/ld+json'), 1, c['id'] + ': un solo JSON-LD (@graph)')
            self.assertNotIn('class="catalogue-pager', html)
        self.assertGreater(seen, 0)


if __name__ == '__main__':
    unittest.main()
