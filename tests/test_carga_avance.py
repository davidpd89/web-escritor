"""El avance de la carga se sube a su rama y un fallo de red no la para."""
import base64
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import carga_avance  # noqa: E402

ENTORNO = {'GITHUB_REPOSITORY': 'o/r', 'GITHUB_RUN_ID': '7', 'GH_TOKEN': 'x'}


class AvanceTest(unittest.TestCase):
    def setUp(self):
        carga_avance._LINEAS.clear()
        self.addCleanup(carga_avance._LINEAS.clear)

    def test_sube_todas_las_fases_del_run(self):
        subidas = []

        def gh(*args, entrada=None):
            if entrada is None:
                return '{"sha": "s"}'
            subidas.append(json.loads(entrada))
            return '{}'
        with patch.dict('os.environ', ENTORNO):
            carga_avance.anotar('páginas', gh)
            carga_avance.anotar('contratos', gh)
        texto = base64.b64decode(subidas[-1]['content']).decode('utf-8')
        self.assertIn('actions/runs/7', texto)
        self.assertLess(texto.index('páginas'), texto.index('contratos'))
        self.assertEqual((subidas[-1]['branch'], subidas[-1]['sha']), (carga_avance.RAMA, 's'))

    def test_un_fallo_de_red_no_para_la_carga(self):
        def gh(*args, entrada=None):
            raise subprocess.TimeoutExpired('gh', 30)
        with patch.dict('os.environ', ENTORNO):
            carga_avance.anotar('páginas', gh)


if __name__ == '__main__':
    unittest.main()
