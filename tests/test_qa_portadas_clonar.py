"""El clonador de almacenes saca cada repo de Pages del manifiesto y nunca tumba la QA si un clon falla."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import qa_portadas_clonar as clonador  # noqa: E402


class Repos(unittest.TestCase):
    def test_todos_los_almacenes_en_orden_y_sin_repetir(self):
        m = {'base_url': 'https://u.github.io/portadas', 'almacenes': ['https://u.github.io/portadas-2/',
                                                                       'https://u.github.io/portadas', 'https://otro.host/x']}
        self.assertEqual(clonador.repos(m), ['u/portadas', 'u/portadas-2'])

    def test_el_manifiesto_real_tiene_almacenes(self):
        import json
        self.assertTrue(clonador.repos(json.loads(clonador.MANIFEST.read_text(encoding='utf-8'))))


class Clonar(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)

    def test_fallo_o_plazo_solo_avisan(self):
        def falla(*a, **k):
            return subprocess.CompletedProcess(a, 128, '', 'fatal: no')

        def lento(*a, **k):
            raise subprocess.TimeoutExpired('git', 1)
        self.assertIsNone(clonador.clonar('u/p', self.dir, run=falla))
        self.assertIsNone(clonador.clonar('u/p', self.dir, run=lento))

    def test_clon_correcto_y_ya_existente(self):
        llamadas = []

        def ok(cmd, **k):
            llamadas.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, '', '')
        self.assertEqual(clonador.clonar('u/p', self.dir, run=ok), self.dir / 'u__p')
        self.assertIn('--depth', llamadas[0])
        (self.dir / 'u__p/.git').mkdir(parents=True)
        self.assertEqual(clonador.clonar('u/p', self.dir, run=ok), self.dir / 'u__p')
        self.assertEqual(len(llamadas), 1)


class DestinoTest(unittest.TestCase):
    def test_solo_acepta_destinos_dentro_del_temporal(self):
        dentro = Path(tempfile.gettempdir()) / 'qa-portadas-almacen'
        self.assertEqual(clonador.destino_seguro(str(dentro)), dentro.resolve())
        self.assertIsNone(clonador.destino_seguro(str(Path(tempfile.gettempdir()) / '..' / 'fuera')))
        self.assertIsNone(clonador.destino_seguro(tempfile.gettempdir()))  # la raíz misma, no
        self.assertEqual(clonador.main([str(Path(tempfile.gettempdir()).parent / 'x')]), 2)


if __name__ == '__main__':
    unittest.main()
