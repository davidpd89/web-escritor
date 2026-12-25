"""Un proceso largo usa un solo código aunque main cambie a mitad (25/12/2026, run 51669058403)."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import modulos_propios  # noqa: E402

CARGA = ROOT / 'scripts/refresh-reading-catalogue.py'


class ModulosPropios(unittest.TestCase):
    def test_ve_las_importaciones_dentro_de_funciones_y_las_indirectas(self):
        vistos = modulos_propios.alcanzables(CARGA)
        self.assertIn('catalogo_amazon', vistos)     # dentro de una función de la carga
        self.assertIn('reparar_en_origen', vistos)   # dentro de una función de reading_quarantine

    def test_todos_cargan_sin_aviso_y_quedan_en_memoria(self):
        codigo = ('import sys; sys.path.insert(0, "scripts"); import modulos_propios as m; '
                  f'r = {str(CARGA)!r}; m.cargar(r); print("FALTAN", sorted(m.alcanzables(r) - set(sys.modules)))')
        salida = subprocess.run([sys.executable, '-c', codigo], cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                                timeout=120)
        self.assertEqual(salida.returncode, 0, salida.stderr[-600:])
        self.assertNotIn('::warning::', salida.stdout)
        self.assertIn('FALTAN []', salida.stdout)

    def test_la_carga_los_trae_antes_de_nada(self):
        cuerpo = CARGA.read_text(encoding='utf-8').split('def main(publish', 1)[1]
        self.assertLess(cuerpo.index('modulos_propios.cargar(__file__)'), cuerpo.index('precios_job('))


if __name__ == '__main__':
    unittest.main()
