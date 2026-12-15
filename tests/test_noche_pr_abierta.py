"""Una carga verde que deja su PR de datos abierta no consta «publicado» (30/11, carga 46380649780 y PR #1672):
el reloj que esperaba turno leyó «publicado», no cargó y nadie retomaba la PR."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import noche  # noqa: E402

# 01:19 de Madrid: el cierre (T + 4 h) y el reloj que espera (T + 4 h 1 min) siguen dentro de la noche.
T = datetime(2026, 11, 30, 0, 19, tzinfo=timezone.utc)


class PrAbiertaNoEsPublicada(unittest.TestCase):
    def cierra(self, informe, resultado='success', motivo='manual'):
        """El cierre real (`_cerrar`), con el informe tal como lo deja el publicador."""
        guardado = {}
        libro = noche.abrir(None, T, 1, 1, 'sha', motivo)[2]
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp, 'publisher-report.json')
            if informe is not None:
                ruta.write_text(informe, encoding='utf-8')
            # RUNNER_TEMP propio: el cierre lee las fases degradadas de ahí y no debe ver las de otro test (05/12).
            with patch.dict('os.environ', {'RUNNER_TEMP': tmp}), patch.object(noche, 'INFORME', ruta), patch.object(noche, 'leer', lambda: libro),                  patch.object(noche, 'escribir', lambda n, *_: guardado.update(n)),                  patch.object(noche, '_codigo', lambda: 'A'), patch.object(noche, '_fallo_anotado', lambda: (None, None)),                  redirect_stderr(io.StringIO()):
                noche._cerrar(T + timedelta(hours=4), 1, 1, SimpleNamespace(resultado=resultado))
        return guardado

    def test_the_waiting_clock_takes_over_the_open_pr(self):
        for clave in ('pr_abierta', 'traslado_aplazado', 'rojo_de_codigo_en_main'):
            with self.subTest(clave):
                libro = self.cierra(json.dumps({clave: 'CI timed out', 'stats': {}}))
                self.assertEqual([i['resultado'] for i in libro['intentos']], ['aplazado'])
                despues = T + timedelta(hours=4, minutes=1)
                self.assertEqual(noche.resumen(libro, despues)['fallidos'], 0)
                self.assertTrue(noche.decidir(libro, despues)[0])
                self.assertTrue(noche.abrir(libro, despues, 2, 1, 'sha', 'cron', 'A')[0])

    def test_published_still_stops_the_clocks(self):
        for informe in (json.dumps({'stats': {'accepted': 3}}), None, '{', '[]'):
            with self.subTest(informe):
                libro = self.cierra(informe)
                self.assertEqual(libro['intentos'][0]['resultado'], 'publicado')
                self.assertFalse(noche.decidir(libro, T + timedelta(hours=4, minutes=30))[0])

    def test_by_day_the_open_pr_waits_for_the_next_night(self):
        # 07/12 (carga 47801334437): el cron de las 03:17 UTC salió a las 10:33 tras una carga aplazada y congeló
        # todas las PR hasta la tarde. De día ningún reloj retoma; la noche siguiente sí carga.
        libro = self.cierra(json.dumps({'pr_abierta': 'CI timed out', 'stats': {}}))
        dia = datetime(2026, 11, 30, 9, 33, tzinfo=timezone.utc)
        cargar, porque = noche.decidir(libro, dia)
        self.assertFalse(cargar)
        self.assertIn('de día', porque)
        for motivo in ('cron', 'respaldo', 'cadena', 'reintento'):
            self.assertFalse(noche.abrir(noche.pendiente(libro, dia, 'cadena'), dia, 2, 1, 'sha', motivo, 'A')[0], motivo)
        self.assertTrue(noche.abrir(libro, dia, 2, 1, 'sha', 'manual', 'A')[0], 'la manual es una decisión expresa')
        self.assertTrue(noche.decidir(libro, datetime(2026, 12, 1, 0, 17, tzinfo=timezone.utc))[0])

    def test_a_queued_dispatch_still_loads_within_the_margin(self):
        libro = noche.pendiente(self.cierra(json.dumps({'pr_abierta': 'x', 'stats': {}})), T + timedelta(hours=4), 'cadena')
        tarde = datetime(2026, 11, 30, 5, 40, tzinfo=timezone.utc)  # 06:40 de Madrid: dentro del margen
        self.assertTrue(noche.abrir(libro, tarde, 2, 1, 'sha', 'cadena', 'A')[0])
        self.assertFalse(noche.decidir(libro, tarde)[0], 'un reloj no tiene margen')

    def test_a_red_load_stays_failed(self):
        libro = self.cierra(json.dumps({'pr_abierta': 'x'}), 'failure')
        self.assertEqual(libro['intentos'][0]['resultado'], 'fallido')

    def test_report_path_and_keys_are_the_publishers(self):
        fuente = (ROOT / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn(noche.INFORME.relative_to(ROOT).as_posix(), fuente)
        self.assertIn('pr_abierta=', fuente)
        self.assertIn('traslado_aplazado=', fuente)


if __name__ == '__main__':
    unittest.main()
