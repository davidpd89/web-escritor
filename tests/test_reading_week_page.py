"""Página «Libros que salen esta semana» (/recomendaciones/novedades-de-la-semana/): la pregunta que hacen a los
asistentes de IA («qué libros salen esta semana en España») necesita una URL estable con la respuesta en el HTML."""
import importlib.util
import json
import re
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
spec = importlib.util.spec_from_file_location('catalogue_builder_week', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class WeekPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = builder.published_books(cls.data)  # sin validate: no exige portadas locales
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        # La misma preparación que la web. Sin el índice activo, las sagas de todo el catálogo se recalculaban en cada libro y
        # la prueba no acababa en 900 s (28/12).
        builder.preparar_estado(ROOT, cls.data, cls.books)

    def render(self, day):
        builder.HOY = day
        try:
            return builder.render_week_page(self.books, self.data, self.template)
        finally:
            builder.HOY = None

    def test_week_runs_monday_to_sunday_and_lists_only_exact_days(self):
        anchor = builder.data_anchor(self.books)
        today = date.fromisoformat(anchor)
        monday = today - timedelta(days=today.weekday())
        html = self.render(anchor)
        week = [b for b in self.books if b.get('fecha_publicacion') and monday.isoformat() <= b['fecha_publicacion'] <= (monday + timedelta(days=6)).isoformat() and builder.en_espana(b)]
        self.assertIn(builder.week_range_label(monday), html)
        nodes = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)[1])['@graph']
        self.assertEqual([n['@type'] for n in nodes], ['CollectionPage', 'ItemList', 'BreadcrumbList'])
        self.assertEqual(nodes[0]['temporalCoverage'], monday.isoformat() + '/' + (monday + timedelta(days=6)).isoformat())
        listed = {i['url'].removeprefix(builder.SITE) for i in nodes[1]['itemListElement']}
        self.assertLessEqual(listed, {builder.url(b) for b in week})
        self.assertEqual(nodes[1]['numberOfItems'], len(nodes[1]['itemListElement']))
        self.assertIn('<link rel="canonical" href="' + builder.SITE + builder.WEEK_URL + '">', html)
        if week:
            self.assertIn(str(len(week)) + (' libro sale' if len(week) == 1 else ' libros salen'), html)

    def test_each_day_shows_at_most_the_limit_and_links_the_rest(self):
        html = self.render(builder.data_anchor(self.books))
        for section in re.findall(r'<section [^>]*aria-labelledby="week-\d{4}-\d\d-\d\d">.*?</section>', html, re.S):
            self.assertLessEqual(section.count('<li'), builder.WEEK_DAY_LIMIT)
            total = int(re.search(r' · (\d+) libros?</h2>', section)[1])
            if total > builder.WEEK_DAY_LIMIT:
                self.assertIn('#estado=todos&amp;desde=', section)

    def test_una_serie_de_un_mismo_sello_no_llena_el_dia(self):
        libro = lambda i, autor, sello: {'id': i, 'autores': [autor], 'editorial': sello}
        serie = [libro(f's{n}', 'Metacurso', 'Metacurso Editorial') for n in range(6)]
        otros = [libro('a', 'Ana', 'Uno'), libro('b', 'Luis', 'Dos')]
        orden = [b['id'] for b in builder.con_variedad(serie + otros)]
        self.assertEqual(orden, ['s0', 's1', 'a', 'b', 's2', 's3', 's4', 's5'])

    def test_range_label_crosses_month_and_year(self):
        self.assertEqual(builder.week_range_label(date(2026, 12, 7)), '7 al 13 de diciembre de 2026')
        self.assertEqual(builder.week_range_label(date(2026, 11, 30)), '30 de noviembre al 6 de diciembre de 2026')
        self.assertEqual(builder.week_range_label(date(2026, 12, 28)), '28 de diciembre de 2026 al 3 de enero de 2027')

    def test_empty_week_still_renders_with_message(self):
        html = self.render('1500-01-03')  # 1990 dejó de estar vacío con la carga del 26/12
        self.assertIn('no hay libros con día de salida', html)

    def test_discoverable_from_llms_categories_index_and_map(self):
        self.assertIn(builder.WEEK_URL, builder.render_llms_index(self.data, self.books, [], []))
        self.assertIn(builder.WEEK_URL, builder.render_categories_index(self.data, self.books, self.template))
        self.assertIn(builder.WEEK_URL, builder.render_map('<main></main>', self.books[:1]))

    def test_genres_of_the_week_are_amazon_ones(self):
        """Géneros de Amazon, con enlace a su página o al catálogo filtrado; nunca a las páginas de género retiradas."""
        html = self.render(builder.data_anchor(self.books))
        block = re.search(r'<section [^>]*aria-labelledby="week-genres">(.*?)</section>', html, re.S)
        if not block:
            self.skipTest('sin libros con día de salida esta semana en los datos')
        links = re.findall(r'<a href="([^"]+)">', block[1])
        self.assertTrue(links)
        for href in links:
            self.assertRegex(href, r'^/recomendaciones/(?:categorias/[a-z0-9-]+/(?:[a-z0-9-]+/)?$|#)')
        self.assertNotIn('/recomendaciones/generos/', html)


if __name__ == '__main__':
    unittest.main()
