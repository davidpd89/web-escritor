"""check-orphan-assets: mismo resultado leyendo de uno en uno (26/12/2026: juntar toda la web en memoria tumbaba el runner)."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_orphan_assets', ROOT / 'scripts/check-orphan-assets.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class HuerfanosTest(unittest.TestCase):
    def test_como_buscar_la_subcadena_en_todo_el_texto(self):
        textos = {'a.html': '<img src="/assets/portada.webp"> url(fondo-2x.png)', 'b.json': '{"i": "assets/mini-lomo.JPG"}',
                  'c.md': 'la foto «mi foto rara.png» y logo.svgz', 'd.py': 'solo_en_python.png'}
        nombres = {'portada.webp', 'fondo-2x.png', 'lomo.JPG', 'mi foto rara.png', 'otra foto.png', 'logo.svg', 'suelta.avif',
                   'solo_en_python.png'}
        with tempfile.TemporaryDirectory() as d:
            for n, t in textos.items():
                (Path(d) / n).write_text(t, encoding='utf-8')
            files = sorted(Path(d).iterdir())
            todo = '\n'.join(t for n, t in textos.items() if not n.endswith('.py'))
            self.assertEqual(m.unreferenced(nombres, files), {n for n in nombres if n not in todo})


if __name__ == '__main__':
    unittest.main()
