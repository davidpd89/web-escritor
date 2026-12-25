"""El barrido de precios y portadas de Amazon tiene su propio job, fuera del camino crítico de la carga (18/12/2026).

Medido (run 50182197198): dentro de la carga de datos (job intake, 240 min), el barrido (hasta 8640 peticiones a 1,1 s,
~2 h 38 min) empezó a los 85 min y GitHub canceló el job sin guardar nada. #2460 le puso plazo, pero en una noche
normal apenas le quedaban minutos. Contrato:

- existe .github/workflows/reading-prices-sync.yml (Precios Amazon) con su timeout, su PUBLICAR_HASTA y el MISMO
  grupo de concurrencia que la carga (no escriben a la vez data/reading-catalogue.json), y cabe el barrido entero;
- la carga ya no llama al barrido (`--precios` no va en su workflow; market_refresh(barrido=False) salvo respaldo,
  cubierto en tests/test_reading_reanudar_barrido.py);
- precios_job publica por el camino de la carga (punto de guardado + assemble) y no abre PR encima de otra PR de datos abierta;
- RESERVA_PUBLICAR se define una vez: montaje (MIN_TRASLADO) + un ciclo de CI de la PR.
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_precios_job', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)

PRECIOS = ROOT / '.github/workflows/reading-prices-sync.yml'
CARGA = ROOT / '.github/workflows/reading-catalogue-sync.yml'
PETICIONES_MAX, SEGUNDOS_POR_PETICION, PORTADAS_MAX = 8640, 1.1, 600


def flujo(ruta):
    return yaml.safe_load(ruta.read_text(encoding='utf-8'))


class WorkflowDePrecios(unittest.TestCase):
    def setUp(self):
        self.job = flujo(PRECIOS)['jobs']['precios']
        self.intake = flujo(CARGA)['jobs']['intake']

    def test_comparte_grupo_de_concurrencia_con_la_carga_sin_cancelar(self):
        self.assertEqual(self.job['concurrency']['group'], self.intake['concurrency']['group'])
        self.assertIs(self.job['concurrency']['cancel-in-progress'], False)
        self.assertEqual(self.job['concurrency'].get('queue'), 'max')

    def test_timeout_propio_y_publicar_hasta_diez_minutos_antes(self):
        timeout = self.job['timeout-minutes']
        self.assertGreater(timeout, self.intake['timeout-minutes'], 'presupuesto propio, mayor que el de la carga')
        self.assertLessEqual(timeout, 360, 'límite de GitHub para runners alojados')
        limite = next(s['run'] for s in self.job['steps'] if 'PUBLICAR_HASTA' in str(s.get('run', '')))
        self.assertIn(f'+ {timeout - 10} * 60', limite)

    def test_cabe_el_barrido_entero_antes_de_la_reserva_de_publicar(self):
        timeout = self.job['timeout-minutes']
        barrido = (PETICIONES_MAX + PORTADAS_MAX) * SEGUNDOS_POR_PETICION
        preparacion = 15 * 60  # checkout, dependencias y almacén de portadas
        self.assertGreaterEqual((timeout - 10) * 60 - refresh.RESERVA_PUBLICAR - preparacion, barrido)

    def test_corre_el_modo_precios_y_el_cron_es_de_madrugada(self):
        pasos = '\n'.join(str(s.get('run', '')) for s in self.job['steps'])
        self.assertIn('refresh-reading-catalogue.py --publish --precios', pasos)
        horas = [int(c['cron'].split()[1]) for c in flujo(PRECIOS)[True]['schedule']]
        self.assertTrue(horas and all(0 <= h <= 5 for h in horas), horas)

    def test_la_carga_no_ejecuta_el_barrido_en_su_camino_critico(self):
        self.assertNotIn('--precios', CARGA.read_text(encoding='utf-8'))
        fuente = (ROOT / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn('market_refresh(config, barrido=respaldo)', fuente)
        llamadas = re.findall(r'(?<!def )market_refresh\(config', fuente)
        self.assertEqual(len(llamadas), 1, 'una sola llamada, la del respaldo')


class ReservaUnica(unittest.TestCase):
    def test_una_sola_definicion_montaje_mas_ciclo_de_ci(self):
        fuente = (ROOT / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertEqual(len(re.findall(r'^RESERVA_PUBLICAR\s*=', fuente, re.M)), 1)
        self.assertEqual(refresh.RESERVA_PUBLICAR, refresh.MIN_TRASLADO + refresh.CICLO_CI_PR)
        self.assertEqual(refresh.RESERVA_TRAS_PRECIOS, refresh.SINOPSIS_MINIMO + refresh.AUTORES_MINIMO
                         + refresh.SELLOS_MINIMO + refresh.RESERVA_PUBLICAR)


class PreciosJob(unittest.TestCase):
    CONFIG = {'autopublish': True, 'amazon_price_refresh': {'enabled': True}}

    def correr(self, *, abiertas=(), puntos=(), cambia=True, portadas=True, ultimo='2026-12-24T00:00:00Z', ahora='2026-12-24T06:00:00Z'):
        llamadas = []
        parches = dict(
            ultimo_barrido=lambda root=refresh.ROOT: ultimo,
            ahora_utc=lambda: ahora,
            degrade=lambda fase, exc, queda: llamadas.append(('aviso', fase)),
            read_json=lambda ruta, *a: dict(self.CONFIG),
            checkpoints=lambda root=refresh.ROOT: list(puntos),
            barrido_amazon=lambda config, market=None, reserva=None, solo_portadas=False: llamadas.append(
                ('portadas' if solo_portadas else 'barrido', reserva)) or (portadas if solo_portadas else cambia),
            save_checkpoint=lambda day, root=refresh.ROOT, branch=None: llamadas.append('guardado') or 'automation/reading-datos-x',
            follow_main=lambda root=refresh.ROOT: llamadas.append('follow_main'),
            assemble=lambda report, **k: llamadas.append(('assemble', report, k)) or 'publicado',
        )
        with patch.multiple(refresh, **parches), \
             patch.object(refresh.subprocess, 'check_output', return_value=''), \
             patch.object(refresh.gh_listas, 'lista', return_value=[{'headRefName': r} for r in abiertas]):
            refresh.precios_job(publish=True)
        return llamadas

    def test_barre_con_su_reserva_y_publica_por_el_camino_de_la_carga(self):
        llamadas = self.correr()
        self.assertEqual(llamadas[0], ('barrido', refresh.RESERVA_PUBLICAR))
        self.assertEqual(llamadas[1:3], ['guardado', 'follow_main'])
        (_, informe, extra), = [c for c in llamadas if c[0] == 'assemble']
        self.assertEqual(informe['new_books'], [])
        self.assertEqual(informe['stats']['fuente'], refresh.PRECIOS_FUENTE)
        self.assertEqual(extra, {'changed': True, 'checkpoint': 'automation/reading-datos-x'})

    def test_con_una_carga_esperando_guarda_y_suelta_el_turno(self):
        # 25/12/2026, run 51734572705: publicar con la carga esperando le quitó el turno más de una hora.
        with patch.object(refresh, 'Cesion', lambda: lambda: True):
            self.assertEqual(self.correr(), [('barrido', refresh.RESERVA_PUBLICAR), 'guardado'])

    def test_no_abre_pr_encima_de_una_carga_en_vuelo_pero_repasa_las_portadas(self):
        """22-25/12/2026 (run 51586894993): con datos en vuelo se saltaba también el repaso de portadas. Ahora se
        repasan y van a un punto de guardado propio: ni precios, ni follow_main, ni PR encima de la abierta."""
        self.assertEqual(self.correr(abiertas=['automation/reading-catalogue-2026-12-18-1']),
                         [('portadas', refresh.RESERVA_PUBLICAR), 'guardado'])

    def test_repaso_aparte_sin_cambios_no_guarda(self):
        self.assertEqual(self.correr(abiertas=['automation/reading-catalogue-2026-12-18-1'], portadas=False),
                         [('portadas', refresh.RESERVA_PUBLICAR)])

    def test_aplazado_dos_dias_avisa(self):
        self.assertEqual(self.correr(abiertas=['automation/reading-catalogue-2026-12-18-1'], ahora='2026-12-26T06:00:00Z')[0],
                         ('aviso', 'precios y portadas'))


    def test_un_punto_de_guardado_de_una_carga_caida_no_lo_frena(self):
        """20-24/12/2026: cinco noches sin precios ni portadas, en verde, porque cada carga caída dejaba uno."""
        self.assertEqual(self.correr(puntos=['automation/reading-datos-2026-12-18-1'])[0], ('barrido', refresh.RESERVA_PUBLICAR))

    def test_sin_cambios_no_hay_pr(self):
        self.assertEqual(self.correr(cambia=False), [('barrido', refresh.RESERVA_PUBLICAR)])


class SoloPortadas(unittest.TestCase):
    def test_repasa_portadas_sin_barrer_precios_ni_tocar_el_mercado(self):
        import reading_amazon_market as ram
        hechas = []
        config = {'amazon_partner_tag': 't', 'amazon_price_refresh': {'enabled': True, 'cover_recheck_requests': 5}}
        with patch.dict(refresh.os.environ, {'AMAZON_CREATORS_CLIENT_ID': 'i', 'AMAZON_CREATORS_CLIENT_SECRET': 's'}),              patch.object(ram, 'CreatorsPrices', lambda *a: object()),              patch.object(ram, 'recheck_generated_covers', lambda *a, **k: hechas.append('portadas') or {}),              patch.object(ram, 'refresh_offers', lambda *a, **k: hechas.append('precios') or ({}, {})),              patch.object(refresh.catalogue_store, 'load', return_value={'libros': []}),              patch.object(refresh.catalogue_store, 'save', return_value=True),              patch.object(refresh, 'read_json', return_value={}),              patch.object(refresh, 'write_changed', side_effect=AssertionError('no escribe el mercado')),              patch.object(refresh, 'plazo_de_precios', return_value=None):
            self.assertTrue(refresh.barrido_amazon(config, solo_portadas=True))
        self.assertEqual(hechas, ['portadas'])


if __name__ == '__main__':
    unittest.main()
