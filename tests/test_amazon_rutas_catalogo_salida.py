"""amazon_rutas_catalogo.py solo escribe dentro del repo (Sonar, #2686: ruta de salida por argumento)."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_rutas_catalogo as m  # noqa: E402


class Salida(unittest.TestCase):
    def test_salida_fuera_del_repo_se_rechaza_antes_de_leer(self):
        # Carpeta propia: un rutas.json que otro proceso dejara en %TEMP% daba falso rojo en local.
        with tempfile.TemporaryDirectory() as tmp:
            fuera = Path(tmp) / 'rutas.json'
            with self.assertRaises(SystemExit) as cm:
                m.main(['--salida', str(fuera), '--barrido', str(ROOT / 'no-existe')])
            self.assertIn('fuera del repo', str(cm.exception.code))
            self.assertFalse(fuera.exists())

    def test_salida_dentro_del_repo_pasa_a_leer_el_barrido(self):
        with self.assertRaises(SystemExit) as cm:
            m.main(['--salida', str(ROOT / 'data' / 'x.json'), '--barrido', str(ROOT / 'no-existe')])
        self.assertIn('Sin barrido', str(cm.exception.code))


if __name__ == '__main__':
    unittest.main()
