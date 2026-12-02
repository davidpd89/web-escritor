"""r24: sameAs del autor solo con fichas que identifican a la persona; editoriales y reseñas van a `citation`."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('build_catalogue_r24', ROOT / 'scripts' / 'build-reading-catalogue.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class AutoridadSameAs(unittest.TestCase):
    def test_autoridades(self):
        for url in ('https://es.wikipedia.org/wiki/Neil_Gaiman', 'https://www.wikidata.org/wiki/Q1',
                    'https://viaf.org/viaf/1', 'https://datos.bne.es/persona/X', 'https://www.goodreads.com/author/show/1'):
            self.assertTrue(build.is_authority_url(url), url)

    def test_no_autoridades(self):
        for url in ('https://www.penguinlibros.com/es/autores/x', 'https://www.planetadelibros.com/autor/x/1',
                    'https://notwikipedia.org/x', 'https://wikipedia.org.evil.com/x', 'no es url'):
            self.assertFalse(build.is_authority_url(url), url)

    def test_render_reparte_same_y_citation(self):
        fuente = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        cuerpo = fuente[fuente.index('def render_author('):fuente.index('def render_author_filters(')]
        self.assertIn('same=[u for u in sources if is_authority_url(u)]', cuerpo)
        self.assertIn("{'citation':cited}", cuerpo)


if __name__ == '__main__':
    unittest.main()
