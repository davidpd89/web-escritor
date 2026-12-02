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
        with patch.object(refresh.subprocess, 'run', run), patch.object(refresh.time, 'sleep'):
            self.assertEqual(refresh.git('fetch', 'origin', 'main'), b'ok')
        self.assertEqual(vistos, [refresh.RED_PLAZO, refresh.RED_PLAZO])

    def test_fetch_colgado_siempre_acaba_en_error(self):
        def run(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, kw['timeout'])
        with patch.object(refresh.subprocess, 'run', run), patch.object(refresh.time, 'sleep'):
            with self.assertRaises(subprocess.TimeoutExpired):
                refresh.git('ls-remote', 'origin')

    def test_ordenes_locales_sin_plazo_ni_reintento(self):
        vistos = []

        def run(cmd, **kw):
            vistos.append(kw)
            return subprocess.CompletedProcess(cmd, 0, b'', b'')
        with patch.object(refresh.subprocess, 'run', run):
            refresh.git('status')
        self.assertNotIn('timeout', vistos[0])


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


if __name__ == '__main__':
    unittest.main()
