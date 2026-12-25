"""R5-1: el sitio tiene presupuesto (Pages 1 GB) y la carga nocturna lo respeta (fable-direccion-2026-11-18 §2.0)."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import presupuesto_sitio as ps  # noqa: E402

spec = importlib.util.spec_from_file_location('refresh_presupuesto', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)
MB = 1024 * 1024


class Medir(unittest.TestCase):
    def test_measures_bytes_files_and_folders_and_cost_per_published_book(self):
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)
            (dist / 'libro').mkdir()
            (dist / 'libro/a.html').write_bytes(b'x' * 300)
            (dist / 'libro/b.html').write_bytes(b'x' * 500)
            (dist / 'index.html').write_bytes(b'x' * 200)
            catalogo = {'libros': [{'estado': 'publicado'}, {'estado': 'publicado'}, {'estado': 'borrador'}]}
            medida = ps.medir(dist, catalogo)
        self.assertEqual(medida['bytes'], 1000)
        self.assertEqual(medida['ficheros'], 3)
        self.assertEqual(medida['por_carpeta'], {'libro': 800, '.': 200})
        self.assertEqual(medida['libros'], 2)
        self.assertEqual(medida['coste_por_libro'], 500)

    def test_over_900_mb_fails_before_upload(self):
        self.assertTrue(ps.comprobar({'bytes': 901 * MB}))
        self.assertEqual(ps.comprobar({'bytes': 899 * MB}), [])


class AltasMax(unittest.TestCase):
    medida = {'bytes': 700 * MB, 'libros': 1000, 'coste_por_libro': MB // 10}

    def test_without_tope_only_space_limits_the_day(self):
        # 700 MB medidos: quedan 150 MB = 1500 libros, hechas o no hoy.
        self.assertEqual(ps.altas_max(self.medida, libros_ahora=1000, hechas_hoy=0), 1500)
        self.assertEqual(ps.altas_max(self.medida, libros_ahora=1000, hechas_hoy=900), 1500)

    def test_optional_tope_minus_what_is_already_done(self):
        self.assertEqual(ps.altas_max(self.medida, libros_ahora=1000, hechas_hoy=0, tope=250), 250)
        self.assertEqual(ps.altas_max(self.medida, libros_ahora=1000, hechas_hoy=200, tope=250), 50)
        self.assertEqual(ps.altas_max(self.medida, libros_ahora=1000, hechas_hoy=300, tope=250), 0)

    def test_tope_comes_from_env_and_zero_or_garbage_means_none(self):
        self.assertEqual(ps.tope_dia({'READING_TOPE_ALTAS_DIA': '250'}), 250)
        for valor in ('', '0', '-3', 'mucho'):
            self.assertIsNone(ps.tope_dia({'READING_TOPE_ALTAS_DIA': valor}))
        self.assertIsNone(ps.tope_dia({}))

    def test_room_left_under_850_mb_caps_the_night(self):
        # 840 MB medidos: quedan 10 MB = 100 libros.
        medida = dict(self.medida, bytes=840 * MB)
        self.assertEqual(ps.altas_max(medida, libros_ahora=1000, hechas_hoy=0), 100)

    def test_books_added_since_the_measurement_count_against_the_budget(self):
        medida = dict(self.medida, bytes=840 * MB)
        self.assertEqual(ps.altas_max(medida, libros_ahora=1060, hechas_hoy=0), 40)
        self.assertEqual(ps.altas_max(medida, libros_ahora=1200, hechas_hoy=0), 0)

    def test_no_measurement_means_no_new_books(self):
        self.assertEqual(ps.altas_max(None, libros_ahora=10, hechas_hoy=0), 0)
        self.assertEqual(ps.altas_max({'bytes': 1, 'libros': 0, 'coste_por_libro': 0}, libros_ahora=10, hechas_hoy=0), 0)



class MedidaYRegistro(unittest.TestCase):
    """Un artefacto o un registro estropeados no tumban la carga: sin medida legible no hay altas."""

    def test_unreadable_or_incomplete_measurement_is_no_measurement(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'm.json'
            for texto in ('{roto', '[]', '{"bytes": 1, "libros": 2}', '{"bytes": "1", "libros": 2, "coste_por_libro": 3}',
                          '{"bytes": -1, "libros": 2, "coste_por_libro": 3}'):
                with self.subTest(texto):
                    path.write_text(texto, encoding='utf-8')
                    self.assertIsNone(ps.leer_medida(path))
            path.write_text('{"bytes": 1, "libros": 2, "coste_por_libro": 3}', encoding='utf-8')
            self.assertEqual(ps.leer_medida(path)['coste_por_libro'], 3)

    def test_ultima_medida_skips_a_broken_artifact_and_takes_the_next(self):
        llamadas = []

        def fake(cmd, **kw):
            llamadas.append(cmd)
            if cmd[:3] == ['gh', 'run', 'list']:
                return type('R', (), {'stdout': '[{"databaseId": 11}, {"databaseId": 22}]', 'returncode': 0})()
            destino = Path(cmd[cmd.index('-D') + 1]) / f'{ps.ARTEFACTO}.json'
            destino.write_text('{roto' if cmd[3] == '11' else '{"bytes": 5, "libros": 1, "coste_por_libro": 5}',
                               encoding='utf-8')
            return type('R', (), {'stdout': '', 'returncode': 0})()
        with patch.object(ps.subprocess, 'run', fake), patch.object(ps.shutil, 'which', return_value='gh'):
            self.assertEqual(ps.ultima_medida()['bytes'], 5)
        self.assertIn('completed', llamadas[0], 'un despliegue fallido por tamaño también trae medida')

    def test_ultima_medida_without_gh_or_any_download_is_no_measurement(self):
        def sin_gh(cmd, **kw):
            raise FileNotFoundError('gh')
        with patch.object(ps.subprocess, 'run', sin_gh), patch.object(ps.shutil, 'which', return_value='gh'):
            self.assertIsNone(ps.ultima_medida())
        with patch.object(ps.shutil, 'which', return_value=None):
            self.assertIsNone(ps.ultima_medida(), 'sin gh en PATH no hay medida')

        def descarga_falla(cmd, **kw):
            if cmd[:3] == ['gh', 'run', 'list']:
                return type('R', (), {'stdout': '[{"databaseId": 11}, {"databaseId": 22}]', 'returncode': 0})()
            if cmd[3] == '11':
                raise ps.subprocess.TimeoutExpired(cmd, 120)
            return type('R', (), {'stdout': '', 'returncode': 1})()
        with patch.object(ps.subprocess, 'run', descarga_falla), patch.object(ps.shutil, 'which', return_value='gh'):
            self.assertIsNone(ps.ultima_medida())

    def test_anotar_never_leaves_a_half_written_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            ps.anotar(tmp, '2026-11-01', 3)
            with patch.object(ps.os, 'replace', side_effect=OSError('corte')), self.assertRaises(OSError):
                ps.anotar(tmp, '2026-11-01', 2)
            self.assertEqual(ps._ledger(tmp), {'2026-11-01': 3})

    def test_malformed_ledger_counts_as_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ps.LEDGER
            for texto in ('{roto', '[1, 2]', '"x"'):
                with self.subTest(texto):
                    path.write_text(texto, encoding='utf-8')
                    self.assertEqual(ps._ledger(tmp), {})
            path.write_text('{"2026-11-01": 3, "2026-11-02": "x", "2026-11-03": -1, "2026-11-04": true}',
                            encoding='utf-8')
            self.assertEqual(ps._ledger(tmp), {'2026-11-01': 3})
            ps.anotar(tmp, '2026-11-01', 2)
            self.assertEqual(ps._ledger(tmp), {'2026-11-01': 5})

    def test_anotar_keeps_only_the_last_14_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            for dia in range(1, 21):
                ps.anotar(tmp, f'2026-11-{dia:02d}', dia)
            ledger = ps._ledger(tmp)
            self.assertEqual(sorted(ledger), [f'2026-11-{d:02d}' for d in range(7, 21)])
            self.assertEqual(ledger['2026-11-20'], 20)


class CargaSinPresupuesto(unittest.TestCase):
    @staticmethod
    def run_intake(cupo, nuevos=(), workers=False, **ajustes):
        config = {'amazon_catalogo': {'enabled': True, 'altas': 1000, 'peticiones': 600, **ajustes}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / 'w'
            work.mkdir()
            (root / 'data').mkdir()
            cat = root / 'data/reading-catalogue.json'
            cat.write_text(json.dumps({'libros': [{'id': 'a', 'estado': 'publicado'}]}), encoding='utf-8')
            fake = type(sys)('catalogo_amazon')
            fake.WORK = work
            calls = []

            def main(argv):
                calls.append(argv)
                data = json.loads(cat.read_text(encoding='utf-8'))
                data['libros'] += [{'id': n, 'estado': 'publicado'} for n in nuevos]
                cat.write_text(json.dumps(data), encoding='utf-8')
                return 0
            fake.main = main
            with patch.dict(sys.modules, {'catalogo_amazon': fake}), \
                 patch.object(refresh, 'ROOT', root), \
                 patch.object(refresh.estado, 'restaurar'), \
                 patch.object(refresh.estado, 'WORK', work), \
                 patch.object(refresh.presupuesto, 'cupo_de_hoy', return_value=cupo), \
                 patch.object(refresh.presupuesto, 'primario_efectivo', return_value=workers), \
                 patch.object(refresh.presupuesto, 'publicadas_en_main', return_value={__import__('datetime').date.today().isoformat(): 5}), \
                 patch.object(refresh, 'write_if_changed'):
                report = refresh.amazon_intake(config, publish=True)
                ledger = json.loads((work / ps.LEDGER).read_text(encoding='utf-8')) if (work / ps.LEDGER).exists() else {}
        return report, calls, ledger

    def test_zero_budget_skips_new_books_and_ends_degraded_not_failed(self):
        with patch.object(refresh, 'open_issue') as issue:
            report, calls, _ = self.run_intake(0)
        # No en silencio (27/11-02/12 pasó noches sin altas sin que nadie lo viera), pero sin despertar al reparador.
        issue.assert_called_once()
        self.assertEqual(issue.call_args.kwargs.get('label'), 'aviso-carga')
        self.assertEqual(calls, [])
        self.assertEqual(report['stats']['accepted'], 0)
        self.assertEqual(report['stats']['degradada'], 'presupuesto')
        self.assertNotIn('error', report['stats'])

    def test_con_workers_primario_sin_cupo_es_el_tope_y_no_avisa_de_sitio_lleno(self):
        """05/12: sin este parche el test preguntaba a producción (primario_efectivo) y cayó tras el corte (#1825)."""
        with patch.object(refresh, 'open_issue') as issue:
            report, calls, _ = self.run_intake(0, workers=True)
        issue.assert_not_called()
        self.assertEqual((calls, report['stats']['degradada']), ([], 'tope'))

    def test_altas_en_pausa_no_consulta_ni_avisa_y_sigue_la_carga(self):
        """25/12, David: la carga trabaja para los libros publicados; pausar no es una noche degradada."""
        with patch.object(refresh, 'open_issue') as issue:
            report, calls, ledger = self.run_intake(1000, nuevos=['b'], altas_en_pausa='motivo')
        issue.assert_not_called()
        self.assertEqual((calls, report['new_books'], report['stats']['accepted'], ledger), ([], [], 0, {}))
        self.assertNotIn('degradada', report['stats'])

    def test_budget_caps_the_altas_argument_and_records_the_night(self):
        report, calls, ledger = self.run_intake(30, nuevos=['b', 'c'])
        argv = calls[0]
        self.assertEqual(argv[argv.index('--altas') + 1], '30')
        self.assertEqual(report['stats']['accepted'], 2)
        # Guardadas (enteros por día) aparte de las publicadas en main (`_publicadas`, 24/12).
        self.assertEqual(sum(v for v in ledger.values() if isinstance(v, int)), 2)
        self.assertIn(ps.PUBLICADAS, ledger)

    def test_ledger_is_persisted_with_the_load_state(self):
        self.assertIn(ps.LEDGER, refresh.estado.FILES)


class WorkersPrimario(unittest.TestCase):
    """Tras el corte del apex los Workers sirven el dominio: el 1 GB de Pages ya no frena ni la carga ni el despliegue."""

    @staticmethod
    def _plan(tmp, **campos):
        plan = {'host': 'piloto.davidportodiaz.com', 'zona': 'davidportodiaz.com', 'bloqueante': False}
        plan.update(campos)
        path = Path(tmp) / 'plan.json'
        path.write_text(json.dumps(plan), encoding='utf-8')
        return path

    def test_only_apex_host_and_blocking_plan_is_primary(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(ps.workers_primario(self._plan(tmp)))
            self.assertFalse(ps.workers_primario(self._plan(tmp, host='davidportodiaz.com')))
            self.assertFalse(ps.workers_primario(self._plan(tmp, bloqueante=True)))
            self.assertTrue(ps.workers_primario(self._plan(tmp, host='davidportodiaz.com', bloqueante=True)))
            self.assertFalse(ps.workers_primario(self._plan(tmp, host='davidportodiaz.com', bloqueante='true')))
            roto = Path(tmp) / 'roto.json'
            roto.write_text('{', encoding='utf-8')
            self.assertFalse(ps.workers_primario(roto))
            self.assertFalse(ps.workers_primario(Path(tmp) / 'no-existe.json'))

    def test_repo_plan_reads_without_error(self):
        # El corte del apex cambia solo config/workers-reparto.json: el test acepta piloto y primario.
        self.assertIsInstance(ps.workers_primario(), bool)

    def test_zero_quota_cause_tells_tope_from_full_site(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(ps.os.environ, {'READING_TOPE_ALTAS_DIA': '50'}):
            ps.anotar(tmp, '2026-12-02', 50)
            self.assertEqual(ps.motivo_sin_cupo(tmp, '2026-12-02', 1, primario=False), 'tope')
            self.assertEqual(ps.motivo_sin_cupo(tmp, '2026-12-02', 1, primario=True), 'tope')
        with tempfile.TemporaryDirectory() as tmp, patch.dict(ps.os.environ, {'READING_TOPE_ALTAS_DIA': ''}):
            with patch.object(ps, 'ultima_medida', return_value={'mb': 999}):
                self.assertEqual(ps.motivo_sin_cupo(tmp, '2026-12-02', 1, primario=False), 'espacio')
            with patch.object(ps, 'ultima_medida', return_value=None):
                self.assertEqual(ps.motivo_sin_cupo(tmp, '2026-12-02', 1, primario=False), 'sin-medida')

    def test_primary_has_no_space_brake_and_never_asks_for_a_measurement(self):
        with tempfile.TemporaryDirectory() as tmp,                 patch.object(ps, 'ultima_medida', side_effect=AssertionError('no debe medir')),                 patch.dict(ps.os.environ, {'READING_TOPE_ALTAS_DIA': ''}):
            self.assertEqual(ps.cupo_de_hoy(tmp, '2026-12-02', 99999, primario=True), ps.SIN_FRENO)

    def test_primary_still_honours_the_optional_daily_tope(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(ps.os.environ, {'READING_TOPE_ALTAS_DIA': '300'}):
            ps.anotar(tmp, '2026-12-02', 120)
            self.assertEqual(ps.cupo_de_hoy(tmp, '2026-12-02', 1, primario=True), 180)

    def test_pages_mode_still_brakes_on_space(self):
        medida = {'bytes': 881 * MB, 'libros': 17291, 'coste_por_libro': 53430}
        with tempfile.TemporaryDirectory() as tmp, patch.object(ps, 'ultima_medida', return_value=medida),                 patch.dict(ps.os.environ, {'READING_TOPE_ALTAS_DIA': ''}):
            self.assertEqual(ps.cupo_de_hoy(tmp, '2026-12-02', 17291, primario=False), 0)

    def test_medir_does_not_fail_over_900_mb_when_primary(self):
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp) / 'dist'
            dist.mkdir()
            (dist / 'index.html').write_bytes(b'x' * 2048)
            catalogo = Path(tmp) / 'cat.json'
            catalogo.write_text(json.dumps({'libros': [{'estado': 'publicado'}]}), encoding='utf-8')
            args = ['medir', '--dist', str(dist), '--catalogo', str(catalogo), '--out', str(Path(tmp) / 'm.json'),
                    '--max-mb', '0']
            with patch.object(ps, 'workers_primario', return_value=False):
                self.assertEqual(ps.main(args), 1)
            with patch.object(ps, 'workers_primario', return_value=True):
                self.assertEqual(ps.main(args), 0)



class _Resp:
    def __init__(self, headers):
        self.headers = headers

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class PrimarioEfectivo(unittest.TestCase):
    """Un corte fallido repone el DNS a Pages pero deja el plan en «primario»: la carga tiene que seguir frenando."""

    @staticmethod
    def _plan(tmp):
        path = Path(tmp) / 'plan.json'
        path.write_text(json.dumps({'host': 'davidportodiaz.com', 'zona': 'davidportodiaz.com', 'bloqueante': True}),
                        encoding='utf-8')
        return path

    def test_pages_headers_or_no_answer_keep_the_brake(self):
        self.assertTrue(ps.sirve_pages('davidportodiaz.com', lambda *a, **k: _Resp({'X-GitHub-Request-Id': '1'})))
        self.assertTrue(ps.sirve_pages('davidportodiaz.com', lambda *a, **k: _Resp({'Server': 'GitHub.com'})))
        self.assertFalse(ps.sirve_pages('davidportodiaz.com', lambda *a, **k: _Resp({'Server': 'cloudflare'})))

        def caido(*a, **k):
            raise ps.urllib.error.URLError('sin red')
        self.assertTrue(ps.sirve_pages('davidportodiaz.com', caido))

    def test_http_error_without_github_headers_keeps_the_brake(self):
        for code in (404, 502, 503):
            def falla(*a, code=code, **k):
                raise ps.urllib.error.HTTPError('https://davidportodiaz.com/version.json', code, 'x',
                                                {'Server': 'cloudflare'}, None)
            self.assertTrue(ps.sirve_pages('davidportodiaz.com', falla), code)

    def test_foreign_host_is_never_requested_and_keeps_the_brake(self):
        def no(*a, **k):
            raise AssertionError('no debe consultar un host ajeno')
        for host in ('x.com', 'davidportodiaz.com.evil.io', '169.254.169.254', 'a/b.davidportodiaz.com', None):
            self.assertTrue(ps.sirve_pages(host, no))
        self.assertTrue(ps.host_propio('piloto.davidportodiaz.com'))
        self.assertTrue(ps.sirve_pages('piloto.davidportodiaz.com', no))  # solo apex y www tienen sonda fija

    def test_the_probe_url_is_a_constant(self):
        vistas = []

        def abrir(req, **k):
            vistas.append(req.full_url)
            return _Resp({'Server': 'cloudflare'})
        ps.sirve_pages('davidportodiaz.com', abrir)
        ps.sirve_pages('www.davidportodiaz.com', abrir)
        self.assertEqual(vistas, ['https://davidportodiaz.com/version.json', 'https://www.davidportodiaz.com/version.json'])

    def test_primary_plan_counts_only_once_pages_no_longer_serves_the_apex(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._plan(tmp)
            self.assertFalse(ps.primario_efectivo(plan, lambda *a, **k: _Resp({'Server': 'GitHub.com'})))
            self.assertTrue(ps.primario_efectivo(plan, lambda *a, **k: _Resp({'Server': 'cloudflare'})))

    def test_pilot_plan_never_asks_the_network(self):
        def no(*a, **k):
            raise AssertionError('no debe consultar el apex')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'plan.json'
            path.write_text(json.dumps({'host': 'piloto.x.com', 'zona': 'x.com', 'bloqueante': False}), encoding='utf-8')
            self.assertFalse(ps.primario_efectivo(path, no))

    def test_missing_measurement_has_its_own_warning(self):
        with patch.object(refresh, 'open_issue') as issue, patch.dict(refresh.os.environ, {}, clear=False):
            refresh.os.environ.pop('GITHUB_STEP_SUMMARY', None)
            refresh.sin_altas_por_espacio('2026-12-02', 'sin-medida')
            titulo, texto = issue.call_args[0][:2]
            self.assertIn('falta la medida', titulo)
            self.assertNotIn('pasa del freno', texto)
            refresh.sin_altas_por_espacio('2026-12-02', 'espacio')
            self.assertIn('sitio lleno', issue.call_args[0][0])


if __name__ == '__main__':
    unittest.main()
