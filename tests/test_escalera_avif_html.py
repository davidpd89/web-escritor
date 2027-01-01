"""Las páginas versionadas no muestran una portada WebP de la escalera sin su AVIF delante.

El comprobador entero corre tras fusionar y pide las páginas generadas; esto mira solo lo que se escribe a mano."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import arbol_publicado  # noqa: E402

spec = importlib.util.spec_from_file_location('escalera', ROOT / 'scripts' / 'check-image-format-ladder.py')
escalera = importlib.util.module_from_spec(spec)
spec.loader.exec_module(escalera)


def fuentes():
    entradas = json.loads((ROOT / 'data/image-format-ladder.json').read_text(encoding='utf-8'))['eligible_sources']
    return {Path(e['source']).name: e for e in entradas}


class PaginasVersionadasConAvif(unittest.TestCase):
    def test_ninguna_portada_sin_su_avif(self):
        paginas = [ROOT / r for r in arbol_publicado.versionados(ROOT, '*.html')
                   if 'lab/' not in r and (ROOT / r).exists()]
        self.assertGreater(len(paginas), 20)
        self.assertEqual(escalera.html_errors(ROOT, paginas, fuentes()), [])

    def test_detecta_la_imagen_suelta(self):
        import tempfile
        nombre = next(iter(fuentes()))
        with tempfile.TemporaryDirectory() as d:
            pagina = Path(d) / 'x.html'
            pagina.write_text(f'<img src="/assets/{nombre}">', encoding='utf-8')
            self.assertEqual(len(escalera.html_errors(Path(d), [pagina], fuentes())), 1)


if __name__ == '__main__':
    unittest.main()
