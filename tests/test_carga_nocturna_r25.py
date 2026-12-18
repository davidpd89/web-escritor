"""Fallos latentes de la carga nocturna hallados en la revisión r25 (02/12/2026).

01  Un deploy de Pages posterior que terminó en success sin job deploy (cron fuera de su día) no publica nada:
    seguirlo tras cancelarse el nuestro daba la carga por publicada.
03  Lo consultado se guarda en la rama de datos antes de trasladarlo a main: un replay fallido ya no lo tira.
04  `gh api` colgado no agota el job: plazo y reintento como «sin respuesta».
05  update-branch es asíncrono: se espera a la cabeza nueva antes de validar la PR.
"""
import ast
import importlib.util
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def cargar(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / 'scripts' / fichero)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


radar = cargar('publish_radar_r25', 'publish-radar-refresh.py')


class DeploySinPublicar(unittest.TestCase):
    def _gh(self, jobs):
        def gh(*args):
            if args[:2] == ('run', 'list'):
                return json.dumps([{'databaseId': 12, 'headSha': 'merged', 'status': 'completed', 'conclusion': 'success'},
                                   {'databaseId': 13, 'headSha': 'merged', 'status': 'completed', 'conclusion': 'success'}])
            if args[0] == 'api' and args[1].endswith('/jobs'):
                return jobs[int(args[1].split('/')[-2])]
            raise AssertionError(args)
        return gh

    def test_cron_saltado_no_cuenta_y_sigue_al_siguiente(self):
        gh = self._gh({12: 'skipped' + chr(10), 13: 'success' + chr(10)})
        with patch.object(radar, 'gh', gh):
            self.assertEqual(radar.superseding_pages('o/r', 'merged', 10)['databaseId'], 13)

    def test_sin_deploy_real_no_hay_sustituto(self):
        gh = self._gh({12: 'skipped', 13: ''})
        with patch.object(radar, 'gh', gh):
            self.assertIsNone(radar.superseding_pages('o/r', 'merged', 10))


class GhApiConPlazo(unittest.TestCase):
    def test_colgado_es_sin_respuesta(self):
        vistos = []

        def colgado(cmd, **kw):
            vistos.append(kw.get('timeout'))
            raise subprocess.TimeoutExpired(cmd, kw.get('timeout'))
        with patch.object(radar.subprocess, 'run', colgado):
            self.assertEqual(radar.consultar_ejecucion('o/r', 5), (0, None))
        self.assertEqual(vistos, [radar.GH_API_PLAZO])


class CabezaTrasUpdateBranch(unittest.TestCase):
    def setUp(self):
        self.lectura = cargar('publish_reading_r25', 'publish-reading-refresh.py')

    def test_espera_a_que_cambie(self):
        cabezas = iter(['vieja', 'vieja', 'nueva'])
        with patch.object(self.lectura.publication, 'gh', lambda *a: json.dumps({'headRefOid': next(cabezas)})), \
             patch.object(self.lectura.time, 'sleep', lambda s: None):
            self.assertEqual(self.lectura.esperar_cabeza_nueva('automation/reading-catalogue-x', 'vieja'), 'nueva')

    def test_sin_mover_falla(self):
        ahora = [0.0]

        def dormir(s):
            ahora[0] += s
        with patch.object(self.lectura.publication, 'gh', lambda *a: json.dumps({'headRefOid': 'vieja'})), \
             patch.object(self.lectura.time, 'sleep', dormir), patch.object(self.lectura.time, 'monotonic', lambda: ahora[0]):
            with self.assertRaises(RuntimeError):
                self.lectura.esperar_cabeza_nueva('automation/reading-catalogue-x', 'vieja', espera=20)

    def test_run_espera_tras_update_branch(self):
        fuente = (ROOT / 'scripts/publish-reading-refresh.py').read_text(encoding='utf-8')
        update = fuente.index('/update-branch')
        self.assertIn('esperar_cabeza_nueva(', fuente[update:update + 400])


class CheckpointAntesDeTrasladar(unittest.TestCase):
    def test_orden(self):
        arbol = ast.parse((ROOT / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8'))
        # Solo el flujo de la carga (refresh): precios_job es otra entrada (job propio, sin ingesta) y repite a
        # propósito guardar y luego trasladar. guardar_apartados reescribe un punto ya guardado (branch=): no cuenta.
        cuerpo = next(n for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name == 'refresh')
        llamadas = sorted((n.lineno, n.func.id) for n in ast.walk(cuerpo) if isinstance(n, ast.Call)
                          and isinstance(n.func, ast.Name) and n.func.id in ('save_checkpoint', 'follow_main')
                          and not any(k.arg == 'branch' for k in n.keywords))
        self.assertEqual([nombre for _, nombre in llamadas], ['save_checkpoint', 'follow_main'])


if __name__ == '__main__':
    unittest.main()
