"""El recorrido móvil avisa por ntfy una sola vez por ejecución, con ids y gravedad, y nada si hay 0 BUG."""
import importlib.util
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('recorrido_aviso', ROOT / 'scripts/recorrido_aviso.py')
ra = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ra)

LOG = """==== 22/12/2026 7:20:00
  BUG alta viejo-id: de ayer
salida=1
==== 23/12/2026 7:20:00
Pixel 7
  BUG baja pestanas-lentas: tardan 5 s
  BUG media hoja-genero: bajo el teclado
iPhone 13
  BUG baja pestanas-lentas: tardan 5 s
salida=1
"""


class RecorridoAviso(unittest.TestCase):
    def test_solo_la_ultima_ejecucion_y_sin_duplicados(self):
        bugs = ra.bugs_de(ra.ultima_ejecucion(LOG))
        self.assertEqual(bugs, [('media', 'hoja-genero'), ('baja', 'pestanas-lentas')])

    def test_resumen_unico(self):
        titulo, texto = ra.resumen(ra.bugs_de(ra.ultima_ejecucion(LOG)))
        self.assertIn('2 bug', titulo)
        self.assertEqual(texto, '• media hoja-genero\n• baja pestanas-lentas')

    def test_cero_bug_sin_aviso(self):
        self.assertIsNone(ra.resumen(ra.bugs_de(ra.ultima_ejecucion('==== x\nsalida=0\n'))))
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / 'r.log'
            log.write_text('==== x\nsalida=0\n', encoding='utf-8')
            with unittest.mock.patch.object(ra, 'cargar_pulso') as c:
                self.assertEqual(ra.main([str(log)]), 0)
                c.assert_not_called()

    def test_un_solo_envio_por_ejecucion(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / 'r.log'
            log.write_text(LOG, encoding='utf-8')
            with unittest.mock.patch.object(ra, 'cargar_pulso') as c:
                self.assertEqual(ra.main([str(log)]), 0)
                c.return_value.ntfy.assert_called_once()

    def test_prueba_en_seco_no_envia(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / 'r.log'
            log.write_text(LOG, encoding='utf-8')
            with unittest.mock.patch.object(ra, 'cargar_pulso') as c:
                self.assertEqual(ra.main([str(log), '--seco']), 0)
                c.assert_not_called()

    def test_lanzador_sigue_en_crlf_y_llama_al_aviso(self):
        datos = (ROOT / 'scripts/recorrido-bugs-movil.cmd').read_bytes()
        self.assertNotIn(b'\n', datos.replace(b'\r\n', b''))
        self.assertIn(b'recorrido_aviso.py', datos)


if __name__ == '__main__':
    unittest.main()
