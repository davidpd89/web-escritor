"""«Por dónde empezar» en las páginas de género (GPT UX r4, P0 n.º 3): una selección editorial fija con motivo,
encima de las listas por fecha. Un libro retirado se salta; con pocos vivos la sección no se pinta."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
spec = importlib.util.spec_from_file_location('catalogue_builder_picks', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class GenrePicksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = builder.published_books(cls.data)
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.hubs = builder.genre_hubs(cls.data, cls.books)

    def tearDown(self):
        builder.GENRE_PICKS.clear()
        builder.GENRE_PICKS.update(builder.load_genre_picks(ROOT))

    def test_committed_picks_follow_the_contract(self):
        # Sin cruzar con el catálogo vivo: la carga retira libros y el builder ya los salta (test de abajo);
        # exigir que existan tumbaría cada PR tras una retirada y obligaría a meterlo en la puerta de datos.
        picks = builder.load_genre_picks(ROOT)
        self.assertGreaterEqual(len(picks), 1)
        self.assertTrue(all(items for items in picks.values()), 'género con la lista de elegidos vacía')

    def test_section_renders_first_with_reasons_and_skips_retired_ids(self):
        c, selected = self.hubs[0]
        chosen = selected[:5]
        builder.GENRE_PICKS.clear()
        builder.GENRE_PICKS[c['slug']] = [('isbn-no-existe', 'Este libro ya no está y debe saltarse sin romper nada.')] + [
            (b['id'], 'Motivo de prueba número ' + str(i) + ' para entrar en el género.') for i, b in enumerate(chosen)]
        html = builder.render_genre(c, selected, self.data, self.books, self.template, self.hubs)
        self.assertIn('id="genre-start"', html)
        self.assertIn('href="#genre-start"', html)
        self.assertLess(html.index('id="genre-start"'), html.index('id="genre-context"'))
        self.assertIn('class="reading-itinerary__why">Motivo de prueba número 0', html)
        self.assertNotIn('isbn-no-existe', html)
        label = builder._genre_label(c)
        self.assertIn('<h1>' + builder.esc('Libros de ' + label + ' recomendados: por dónde empezar'), html)
        self.assertIn('recomendados y novedades', html[html.index('<title>'):html.index('</title>')])
        start = html.index('id="genre-start"')
        block = html[start:html.index('</section>', start)]
        self.assertEqual(block.count('<li class="reading-itinerary__step">'), len(chosen))
        self.assertIn('<ul class="reading-itinerary__steps">', block)  # selección: sin orden ni etiquetas de progresión
        self.assertNotIn('reading-itinerary__label', block)
        latest = html.find('id="genre-latest"')
        if latest != -1:
            rest = html[latest:html.index('</section>', latest)]
            for b in chosen:
                self.assertNotIn('href="' + builder.url(b) + '"', rest, 'un libro de la selección no se repite en «Más recientes»')

    def test_too_few_live_picks_hide_the_section(self):
        c, selected = self.hubs[0]
        builder.GENRE_PICKS.clear()
        builder.GENRE_PICKS[c['slug']] = [(b['id'], 'Motivo suficientemente largo para el contrato.') for b in selected[:builder.GENRE_PICKS_MIN - 1]]
        html = builder.render_genre(c, selected, self.data, self.books, self.template, self.hubs)
        self.assertNotIn('genre-start', html)
        self.assertIn(': novedades y próximos lanzamientos</h1>', html)

    def test_contract_rejects_bad_files(self):
        bad = [{'schema_version': 2, 'generos': {}},
               {'schema_version': 1, 'generos': {'Mal Slug': [{'id': 'a', 'motivo': 'x' * 30}]}},
               {'schema_version': 1, 'generos': {'fantasia': [{'id': 'a', 'motivo': 'corto'}]}},
               {'schema_version': 1, 'generos': {'fantasia': [{'id': 'a', 'motivo': 'x' * 30}, {'id': 'a', 'motivo': 'y' * 30}]}}]
        for payload in bad:
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / 'data').mkdir()
                (Path(tmp) / 'data/reading-genre-picks.json').write_text(json.dumps(payload), encoding='utf-8')
                with self.assertRaises(builder.ValidationError):
                    builder.load_genre_picks(Path(tmp))


if __name__ == '__main__':
    unittest.main()
