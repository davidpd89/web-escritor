"""Las fichas de autor y sello pendientes tienen su propio job de día (Autores pendientes, 18/12/2026).

La carga nocturna solo les garantiza AUTORES_MINIMO + SELLOS_MINIMO: con ~30 s por autor (Wikidata, Commons y
Wikipedia en serie), el 18/12 quedaban 2.522 autores sin buscar, meses al ritmo de la noche. Contrato:

- existe .github/workflows/reading-authors-sync.yml con el MISMO grupo de concurrencia que la carga y que Precios
  Amazon (nunca escriben a la vez), su PUBLICAR_HASTA, un cron de día (fuera de la noche y del barrido) y `--autores`;
- autores_job publica por el camino de la carga (punto de guardado + assemble) y no abre PR encima de otra PR de datos abierta;
- una fase caída se avisa con `degrade` y no impide publicar lo de la otra; sin cambios no hay PR;
- los publicadores automáticos le ceden el paso igual que a la carga (CARGA en publish-radar-refresh.py).
"""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_autores_job', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)

AUTORES = ROOT / '.github/workflows/reading-authors-sync.yml'
PRECIOS = ROOT / '.github/workflows/reading-prices-sync.yml'
CARGA = ROOT / '.github/workflows/reading-catalogue-sync.yml'


def flujo(ruta):
    return yaml.safe_load(ruta.read_text(encoding='utf-8'))


class WorkflowDeAutores(unittest.TestCase):
    def setUp(self):
        self.job = flujo(AUTORES)['jobs']['autores']

    def test_comparte_grupo_con_la_carga_y_con_precios_sin_cancelar(self):
        intake = flujo(CARGA)['jobs']['intake']['concurrency']['group']
        precios = flujo(PRECIOS)['jobs']['precios']['concurrency']['group']
        self.assertEqual(self.job['concurrency']['group'], intake)
        self.assertEqual(self.job['concurrency']['group'], precios)
        self.assertIs(self.job['concurrency']['cancel-in-progress'], False)
        self.assertEqual(self.job['concurrency'].get('queue'), 'max')

    def test_publicar_hasta_diez_minutos_antes_del_timeout(self):
        timeout = self.job['timeout-minutes']
        self.assertLessEqual(timeout, 360, 'límite de GitHub para runners alojados')
        limite = next(s['run'] for s in self.job['steps'] if 'PUBLICAR_HASTA' in str(s.get('run', '')))
        self.assertIn(f'+ {timeout - 10} * 60', limite)
        self.assertGreater((timeout - 10) * 60 - refresh.RESERVA_PUBLICAR, 60 * 60, 'al menos una hora de búsqueda')

    def test_corre_el_modo_autores_de_dia(self):
        pasos = '\n'.join(str(s.get('run', '')) for s in self.job['steps'])
        self.assertIn('refresh-reading-catalogue.py --publish --autores', pasos)
        horas = [int(c['cron'].split()[1]) for c in flujo(AUTORES)[True]['schedule']]
        # Fuera de la cadena nocturna (hasta las 06:00 de Madrid) y del barrido de precios (desde las 05:23 UTC).
        self.assertTrue(horas and all(11 <= h <= 16 for h in horas), horas)

    def test_los_publicadores_automaticos_le_ceden_el_paso(self):
        spec_radar = importlib.util.spec_from_file_location('publish_radar_autores', ROOT / 'scripts/publish-radar-refresh.py')
        radar = importlib.util.module_from_spec(spec_radar)
        spec_radar.loader.exec_module(radar)
        self.assertIn('reading-authors-sync.yml', radar.CARGA)


class AutoresJob(unittest.TestCase):
    CONFIG = {'autopublish': True}

    def correr(self, *, abiertas=(), puntos=(), cambia=True, caidas=()):
        llamadas = []
        fotos = iter([{}, {'data/reading-authors.json': b'x'} if cambia else {}])
        parches = dict(
            read_json=lambda ruta, *a: dict(self.CONFIG),
            checkpoints=lambda root=refresh.ROOT: list(puntos),
            fichas_de_autor_y_sello=lambda: llamadas.append('fichas') or list(caidas),
            audiolibros_del_job=lambda: llamadas.append('audiolibros') or [],
            sinopsis_del_job=lambda config: llamadas.append('sinopsis') or [],  # 24/12: ya no van en la carga
            degrade=lambda fase, exc, resto: llamadas.append(('degrade', fase)),
            save_checkpoint=lambda day, root=refresh.ROOT, branch=None: llamadas.append('guardado') or 'automation/reading-datos-x',
            follow_main=lambda root=refresh.ROOT: llamadas.append('follow_main'),
            assemble=lambda report, **k: llamadas.append(('assemble', report, k)) or 'publicado',
        )
        with patch.multiple(refresh, **parches), \
             patch.object(refresh.git_estado, 'foto', side_effect=lambda *a: next(fotos)), \
             patch.object(refresh.subprocess, 'check_output', return_value=''), \
             patch.object(refresh.gh_listas, 'lista', return_value=[{'headRefName': r} for r in abiertas]):
            refresh.autores_job(publish=True)
        return llamadas

    def test_busca_y_publica_por_el_camino_de_la_carga(self):
        llamadas = self.correr()
        self.assertEqual(llamadas[:5], ['audiolibros', 'sinopsis', 'fichas', 'guardado', 'follow_main'])
        (_, informe, extra), = [c for c in llamadas if c[0] == 'assemble']
        self.assertEqual(informe['new_books'], [])
        self.assertEqual(informe['stats']['fuente'], refresh.AUTORES_FUENTE)
        self.assertEqual(extra, {'changed': True, 'checkpoint': 'automation/reading-datos-x'})

    def test_con_una_carga_esperando_guarda_y_suelta_el_turno(self):
        # 25/12/2026, run 51734572705: publicar con la carga esperando le quitó el turno más de una hora.
        with patch.object(refresh, 'Cesion', lambda: lambda: True):
            self.assertEqual(self.correr(), ['audiolibros', 'sinopsis', 'fichas', 'guardado'])

    def test_no_abre_pr_encima_de_una_carga_en_vuelo(self):
        self.assertEqual(self.correr(abiertas=['automation/reading-catalogue-2026-12-18-1']), [])

    def test_un_punto_de_guardado_de_una_carga_caida_no_lo_frena(self):
        self.assertEqual(self.correr(puntos=['automation/reading-datos-2026-12-18-1'])[:3], ['audiolibros', 'sinopsis', 'fichas'])

    def test_sin_cambios_no_hay_pr(self):
        self.assertEqual(self.correr(cambia=False), ['audiolibros', 'sinopsis', 'fichas'])

    def test_fase_caida_avisa_y_publica_lo_de_la_otra(self):
        llamadas = self.correr(caidas=[('fichas de sello', RuntimeError('ttl caído'))])
        self.assertIn(('degrade', 'fichas de sello'), llamadas)
        self.assertTrue(any(c[0] == 'assemble' for c in llamadas if isinstance(c, tuple)))


if __name__ == '__main__':
    unittest.main()
