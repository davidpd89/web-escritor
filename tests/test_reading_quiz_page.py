"""Test de lectura en su página (/recomendaciones/test-de-lectura/): el catálogo enlaza al test y a las emociones, la
emoción del test solo ordena (no excluye), los enlaces antiguos #emocion=… migran a la página de la emoción y la ruta
nueva está en el publicador y en las listas de generados."""
import importlib.util
import inspect
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('catalogue_builder_quiz', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

JS = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
CSS = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')
PATH = 'recomendaciones/test-de-lectura/index.html'


class QuizPageContractTest(unittest.TestCase):
    def test_url_y_textos(self):
        self.assertEqual(builder.QUIZ_URL, '/' + PATH.removesuffix('index.html'))
        self.assertIn('test de lectura', builder.QUIZ_TITLE.lower())
        self.assertLessEqual(len(builder.QUIZ_DESCRIPTION), 170)

    def test_preferir_solo_en_la_pagina_del_test(self):
        self.assertIs(inspect.signature(builder.render_filters).parameters['moods'].default, False)
        src = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertTrue('data-filter="preferir"' in src)
        self.assertTrue('moods=quiz' in src, 'la faceta de emoción y «preferir» solo van en la página del test')

    def test_rutas_de_emocion_validas(self):
        data, books = {}, []
        original = builder.mood_hub_keys
        try:
            builder.mood_hub_keys = lambda d, b: {'miedo', 'ternura'}
            routes = builder.emotion_routes(data, books)
        finally:
            builder.mood_hub_keys = original
        self.assertEqual(sorted(routes), sorted(builder.reading_moods.PREFIJO + k for k in ('miedo', 'ternura')))
        for url in routes.values():
            self.assertRegex(url, r'^/recomendaciones/emociones/[a-z0-9-]+/$')

    def test_cliente_migra_hash_antiguo_y_la_emocion_ordena(self):
        for needle in ("root.dataset.emotionRoutes", ".has('emocion')", "location.replace(", 'data-quiz-page',
                       'data-mood-match', "'/recomendaciones/emociones/'", 'sin descartar las demás', 'prefer: true',
                       "catalogueHydrate !== 'now'"):
            self.assertTrue(needle in JS, needle)

    def test_estilos(self):
        for sel in ('.catalogue-quiz--page', '[data-quiz-page] .catalogue-sidebar', '.catalogue-test-link',
                    '.catalogue-emotions-link', '[data-mood-match]'):
            self.assertIn(sel, CSS)

    def test_entradas_del_registro_con_campos_obligatorios(self):
        """Cada entrada que el constructor añade al registro trae lo que exige check-navigation-coverage."""
        import json
        nav = importlib.util.spec_from_file_location('nav_coverage_quiz', ROOT / 'scripts/check-navigation-coverage.py')
        nav_mod = importlib.util.module_from_spec(nav)
        sys.modules['nav_coverage_quiz'] = nav_mod
        nav.loader.exec_module(nav_mod)
        defaults = json.loads((ROOT / 'data/content-registry.json').read_text(encoding='utf-8')).get('defaults', {})
        src = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        lines = [ln for ln in src.splitlines() if "registry['entries']" in ln and "'id'" in ln]
        self.assertTrue(lines)
        for ln in lines:
            keys = set(re.findall(r"'(\w+)'\s*:", ln))
            missing = nav_mod.REQUIRED_EFFECTIVE_FIELDS - set(defaults) - keys
            self.assertFalse(missing, f'faltan {sorted(missing)} en: {ln.strip()[:120]}')

    def test_ruta_en_publicador_y_generados(self):
        for rel in ('scripts/publish-reading-refresh.py', 'scripts/ci_content_lane.py'):
            self.assertIn(PATH, (ROOT / rel).read_text(encoding='utf-8'), rel)
        for wf in (ROOT / '.github/workflows').glob('*.yml'):
            s = wf.read_text(encoding='utf-8')
            if "'!recomendaciones/emociones/index.html'" in s:
                self.assertIn("'!" + PATH + "'", s, wf.name)

    def test_sin_enlaces_hash_emocion_en_el_constructor(self):
        src = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertFalse(re.search(r"['\"]#emocion=", src), 'el constructor aún genera enlaces #emocion=')

    def test_el_mapa_del_sitio_enlaza_el_test(self):
        # check-global-discoverability exige toda ruta del sitemap en el mapa del sitio (#2074 cayó en la puerta).
        mapa = builder.render_map('<main></main>', [{'id': 'x'}])
        self.assertIn(f'href="{builder.QUIZ_URL}"', mapa)


if __name__ == '__main__':
    unittest.main()
