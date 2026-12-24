"""r29 (02/12): la carga no se queda colgada en la red y guarda las altas antes de las fases largas."""
import ast
import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_r29', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)


class FetchConPlazo(unittest.TestCase):
    def test_fetch_colgado_se_repite_con_plazo(self):
        vistos = []

        def run(cmd, **kw):
            vistos.append(kw.get('timeout'))
            if len(vistos) == 1:
                raise subprocess.TimeoutExpired(cmd, kw['timeout'])
            return subprocess.CompletedProcess(cmd, 0, b'ok', b'')
        with patch.object(refresh.proceso, 'run', run), patch.object(refresh.time, 'sleep'):
            self.assertEqual(refresh.git('fetch', 'origin', 'main'), b'ok')
        self.assertEqual(vistos, [refresh.RED_PLAZO, refresh.RED_PLAZO])

    def test_fetch_colgado_siempre_acaba_en_error(self):
        def run(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, kw['timeout'])
        with patch.object(refresh.proceso, 'run', run), patch.object(refresh.time, 'sleep'):
            with self.assertRaises(subprocess.CalledProcessError) as caida:
                refresh.git('ls-remote', 'origin')
        self.assertEqual(caida.exception.returncode, refresh.proceso.VENCIDO)

    def test_ordenes_locales_sin_plazo_ni_reintento(self):
        vistos = []

        def run(cmd, **kw):
            vistos.append(kw)
            return subprocess.CompletedProcess(cmd, 0, b'', b'')
        with patch.object(refresh.proceso, 'run', run):
            refresh.git('status')
        self.assertIsNone(vistos[0].get('timeout'))


class BorradoSinBloqueo(unittest.TestCase):
    def test_push_fallido_solo_avisa(self):
        with patch.object(refresh, 'push', side_effect=RuntimeError('sin terminar')) as push:
            refresh.drop_checkpoint('automation/reading-datos-2026-12-02-1')
        self.assertEqual(push.call_args.args[0], ':refs/heads/automation/reading-datos-2026-12-02-1')
        self.assertEqual(push.call_args.kwargs['timeout'], refresh.RED_PLAZO)

    def test_sin_rama_no_hace_nada(self):
        with patch.object(refresh, 'push') as push:
            refresh.drop_checkpoint(None)
        push.assert_not_called()


class GuardadoAntesDePrecios(unittest.TestCase):
    def test_primer_guardado_va_antes_de_precios_y_sinopsis(self):
        fuente = (ROOT / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8')
        cuerpo = next(n for n in ast.parse(fuente).body if isinstance(n, ast.FunctionDef) and n.name == 'refresh')
        llamadas = sorted((n.lineno, n.func.id) for n in ast.walk(cuerpo) if isinstance(n, ast.Call)
                          and isinstance(n.func, ast.Name)
                          and n.func.id in ('save_checkpoint', 'market_refresh', 'follow_main'))
        orden = [nombre for _, nombre in llamadas]
        self.assertLess(orden.index('save_checkpoint'), orden.index('market_refresh'))
        self.assertLess(orden.index('market_refresh'), len(orden) - 1 - orden[::-1].index('save_checkpoint'))


class JobsPaginados(unittest.TestCase):
    """Una matriz (reflow, 8 shards más reintentos) pasa de la página de 30 jobs: el job requerido quedaba fuera."""

    def test_toda_lista_de_jobs_pasa_por_gh_listas(self):
        import re
        fuente = (ROOT / 'scripts/publish-radar-refresh.py').read_text(encoding='utf-8')
        sueltas = re.findall(r"json\.loads\(gh\('api', f'repos/\{repo\}/actions/runs/[^']*/jobs'\)\)", fuente)
        self.assertEqual(sueltas, [])
        self.assertGreaterEqual(fuente.count("/jobs', 'jobs')"), 2)


class ReconciliacionPorCron(unittest.TestCase):
    """r29 P0: con el evento workflow_run perdido, el cron del vigía recoge la carga muerta."""

    def test_abiertas_solo_en_curso_con_run(self):
        sys.path.insert(0, str(ROOT / 'scripts'))
        import noche
        libro = {'dia': '2026-12-03', 'intentos': [
            {'run': 1, 'intento': 1, 'resultado': 'publicado'},
            {'run': 2, 'intento': 2, 'resultado': 'en_curso'},
            {'run': None, 'intento': None, 'resultado': 'pendiente'},
            {'run': 3, 'intento': None, 'resultado': 'en_curso'}]}
        self.assertEqual(noche.abiertas(libro), [(2, 2), (3, 1)])
        self.assertEqual(noche.abiertas(None), [])

    def test_el_cron_coteja_y_recoge(self):
        wf = (ROOT / '.github/workflows/reading-catalogue-reaper.yml').read_text(encoding='utf-8')
        bloque = wf[wf.index('  reconciliar:'):]
        self.assertIn("github.event_name != 'workflow_run'", bloque)
        self.assertIn('python scripts/noche.py abiertas', bloque)
        self.assertIn('/attempts/$intento', bloque)
        self.assertIn('[ "$estado" != completed ]', bloque)
        self.assertIn('noche.py huerfana --run-muerto "$run" --intento-muerto "$intento"', bloque)
        self.assertIn('despachar_carga.sh reintento', bloque)
        self.assertIn('group: reading-catalogue-reaper', bloque)

    def test_el_cron_pide_respaldo_si_la_noche_no_arranco(self):
        """23-24/12: GitHub descartó los dos relojes de la noche y el reloj externo estaba parado: sin carga."""
        wf = (ROOT / '.github/workflows/reading-catalogue-reaper.yml').read_text(encoding='utf-8')
        bloque = wf[wf.index("Dispatch the backup when tonight's clocks were dropped"):]
        self.assertIn('python scripts/noche.py juez', bloque)
        self.assertIn('select(.status != "completed")', bloque)
        self.assertIn('despachar_carga.sh respaldo', bloque)
        self.assertIn('22|23|00|01|02|03|04', bloque)
        sh = (ROOT / 'scripts/despachar_carga.sh').read_text(encoding='utf-8')
        self.assertIn("campo='respaldo=true'", sh)


if __name__ == '__main__':
    unittest.main()
