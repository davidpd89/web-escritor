"""Páginas por emoción (/recomendaciones/emociones/<clave>/): solo las emociones habilitadas con libros suficientes,
la selección «Por dónde empezar» se apaga si su cita ya no está en la sinopsis, las fichas enlazan a la página (o al
catálogo filtrado si no la hay) y las rutas están en la lista de generados y en el publicador."""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('catalogue_builder_moods', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

SINOPSIS = 'Una detective persigue a un asesino por los canales helados de la ciudad mientras el tiempo se agota.'


def book(i, sinopsis=SINOPSIS):
    return {'id': f'libro-{i}', 'titulo': f'Libro {i}', 'autores': ['Autora'], 'sinopsis_tipo': 'extracto_editorial',
            'sinopsis_completa': sinopsis}


class MoodHubsTest(unittest.TestCase):
    def setUp(self):
        self.saved = (dict(builder.MOODS), dict(builder.MOOD_DEFS), dict(builder.MOOD_PICKS))
        builder.MOODS.clear()
        builder.MOOD_DEFS.clear()
        builder.MOOD_PICKS.clear()
        builder.MOOD_DEFS.update({'tension': {'nombre': 'Tensión'}, 'reir': {'nombre': 'Reír'}})
        self.books = [book(i) for i in range(builder.MOOD_HUB_MIN + 5)]
        for b in self.books:
            builder.MOODS[b['id']] = ['tension']
        for b in self.books[:3]:
            builder.MOODS[b['id']] = ['tension', 'reir']

    def tearDown(self):
        for target, value in zip((builder.MOODS, builder.MOOD_DEFS, builder.MOOD_PICKS), self.saved):
            target.clear()
            target.update(value)

    def test_hub_only_above_threshold_and_enabled(self):
        self.assertEqual([k for k, _, _ in builder.mood_hubs(self.books)], ['tension'])
        builder.MOOD_DEFS.pop('tension')  # emoción deshabilitada: sin página aunque tenga libros
        self.assertEqual(builder.mood_hubs(self.books), [])

    def test_picks_need_minimum_and_literal_quote(self):
        good = [(b['id'], 'Un motivo suficientemente largo para la selección.', 'canales helados de la ciudad') for b in self.books[:4]]
        builder.MOOD_PICKS['tension'] = good
        picks, notes = builder.mood_picks('tension', self.books)
        self.assertEqual([b['id'] for b in picks], [b['id'] for b in self.books[:4]])
        self.assertEqual(len(notes), 4)
        # La sinopsis de uno cambia: su cita ya no es literal y la selección baja del mínimo → no se enseña.
        self.books[0]['sinopsis_completa'] = 'Otra sinopsis distinta sin aquella frase.'
        self.assertEqual(builder.mood_picks('tension', self.books), ([], {}))
        # Un libro que salió de la emoción tampoco cuenta.
        self.books[0]['sinopsis_completa'] = SINOPSIS
        self.assertEqual(len(builder.mood_picks('tension', self.books[1:])[0]), 0)

    def test_book_links_to_page_or_filtered_catalogue(self):
        html = builder.mood_links(self.books[0], {'tension'})
        self.assertIn('href="/recomendaciones/emociones/tension/"', html)
        # Sin página propia: al índice de emociones; nunca a un fragmento #emocion= (el catálogo ya no tiene esa faceta).
        self.assertIn('href="/recomendaciones/emociones/"', html)
        self.assertNotIn('#emocion=', html)
        self.assertEqual(builder.mood_links({'id': 'sin-emocion'}, {'tension'}), '')

    def test_genre_links_only_hubs(self):
        links = builder.genre_mood_links(self.books, {'tension'})
        self.assertEqual(re.findall(r'href="([^"]+)"', links), ['/recomendaciones/emociones/tension/'])

    def test_redirect_is_noindex(self):
        html = builder.mood_redirect('tension')
        self.assertIn('noindex', html)
        self.assertIn('/recomendaciones/emociones/', html)
        self.assertNotIn('#emocion=', html)


class MoodTextsTest(unittest.TestCase):
    def write(self, root, intros=None, picks=None):
        (root / 'data').mkdir(exist_ok=True)
        if intros is not None:
            (root / 'data/reading-mood-intros.json').write_text(json.dumps(intros), encoding='utf-8')
        if picks is not None:
            (root / 'data/reading-mood-picks.json').write_text(json.dumps(picks), encoding='utf-8')

    def test_repo_texts_are_valid(self):
        intros, picks = builder.load_mood_texts(ROOT)
        self.assertTrue(intros.get(''))
        for key, items in picks.items():
            self.assertIn(key, intros)
            self.assertEqual(len({i for i, _, _ in items}), len(items))

    def test_invalid_texts_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, intros={'schema_version': 1, 'indice': '', 'emociones': {'tension': 'corta'}})
            with self.assertRaises(builder.ValidationError):
                builder.load_mood_texts(root)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            item = {'id': 'a', 'motivo': 'Un motivo suficientemente largo.', 'cita': 'una cita literal'}
            self.write(root, picks={'schema_version': 1, 'emociones': {'tension': [item, item]}})
            with self.assertRaises(builder.ValidationError):
                builder.load_mood_texts(root)


class MoodRoutesTest(unittest.TestCase):
    def test_generated_globs_and_publisher(self):
        lane = (ROOT / 'scripts/ci_content_lane.py').read_text(encoding='utf-8')
        for glob in ('recomendaciones/emociones/index.html', 'recomendaciones/emociones/*/index.html'):
            self.assertIn(f"'{glob}'", lane)
        publisher = (ROOT / 'scripts/publish-reading-refresh.py').read_text(encoding='utf-8')
        self.assertIn("'recomendaciones/emociones/index.html'", publisher)
        self.assertIn('|emociones)/', publisher)


if __name__ == '__main__':
    unittest.main()
