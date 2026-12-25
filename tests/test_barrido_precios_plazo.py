"""El barrido de precios para a tiempo y guarda lo hecho (carga 50182197198, 18/12/2026).

Medido: tras «Portadas (repaso)» a las 01:38Z el log no dio ninguna línea en 2 h 34 min hasta que GitHub canceló el
job a los 240 min. refresh_offers no tenía plazo: 8640 peticiones a 1,1 s (~2 h 38 min) no cabían tras 85 min de
carga, y como el catálogo solo se guarda al volver, se perdió el barrido entero.

Contrato (proveedor y reloj falsos):
- con el plazo vencido a mitad, refresh_offers devuelve los grupos ya guardados, marca cortado_por_tiempo y no lanza;
- da una línea de avance mientras dura (el vigilante «RUN SIN AVANCE» no ve silencio);
- el repaso de portadas tampoco pide nada pasado el plazo;
- market_refresh calcula el plazo desde PUBLICAR_HASTA menos la reserva y guarda el catálogo con los precios parciales;
- sin PUBLICAR_HASTA no hay plazo.
"""
import importlib.util
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_amazon_market as market_mod  # noqa: E402
from reading_amazon_market import recheck_generated_covers, refresh_offers  # noqa: E402

spec = importlib.util.spec_from_file_location('refresh_barrido_plazo', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)

NOW = datetime(2026, 12, 18, 1, tzinfo=timezone.utc)
HOY = NOW.date().isoformat()


def respuesta():
    return {'searchResult': {'items': [{'asin': '8498382378', 'itemInfo': {
        'title': {'displayValue': 'Coraline (Spanish Edition)'},
        'byLineInfo': {'contributors': [{'name': 'Neil Gaiman', 'role': 'Author'}]},
        'externalIds': {'eans': {'displayValues': ['9788498382372']}},
        'classifications': {'binding': {'displayValue': 'Paperback'}}},
        'offersV2': {'listings': [{'condition': {'value': 'New'}, 'availability': {'type': 'IN_STOCK'},
                                   'price': {'money': {'amount': 11.35, 'currency': 'EUR'}}}]}}]}}


def libros(n):
    return [{'id': f'lib-{i}', 'titulo': 'Coraline', 'autores': ['Neil Gaiman'], 'isbn13': '9788498382372',
             'estado': 'publicado', 'formato_edicion': 'tapa-blanda', 'precios_amazon_revision': f'2026-12-0{i % 9 + 1}'}
            for i in range(n)]


class Reloj:
    """Reloj falso: cada petición a Amazon avanza `paso` segundos."""

    def __init__(self, paso=60.0):
        self.t, self.paso = 0.0, paso

    def __call__(self):
        return self.t


class Proveedor:
    def __init__(self, reloj):
        self.reloj, self.llamadas = reloj, 0

    def __call__(self, libro):
        self.llamadas += 1
        self.reloj.t += self.reloj.paso
        return respuesta()


def revisados(catalogo):
    return {b['id'] for b in catalogo['libros'] if b.get('precios_amazon_revision') == HOY}


def tocados(catalogo):
    """Libros cuya revisión de precios cambió. market_refresh fecha con el reloj real (no con NOW): contar «== HOY»
    hacía fallar el test cualquier día distinto del 18/12/2026 (main-contratos rojo desde las 00:00Z del 19/12)."""
    originales = {b['id']: b['precios_amazon_revision'] for b in libros(len(catalogo['libros']))}
    return {b['id'] for b in catalogo['libros'] if b.get('precios_amazon_revision') != originales.get(b['id'])}


class RefreshOffersConPlazo(unittest.TestCase):
    def test_plazo_vencido_a_mitad_devuelve_lo_hecho_sin_lanzar(self):
        reloj = Reloj(60)
        proveedor = Proveedor(reloj)
        catalogo = {'libros': libros(6)}
        avances = []
        with patch.object(market_mod, 'PRICE_GROUP', 2), patch.object(market_mod, 'PROGRESS_SECONDS', 100):
            # Cada grupo (2 libros) gasta 120 s: el plazo de 150 s vence durante el segundo grupo, que se termina y
            # guarda; el tercero ya no empieza.
            _, stats = refresh_offers(catalogo, {'offers': []}, proveedor, 'contrato-21', NOW, sweep_days=1,
                                      deadline=150, clock=reloj, log=avances.append)
        self.assertTrue(stats['cortado_por_tiempo'])
        self.assertEqual(proveedor.llamadas, 4)
        self.assertEqual(stats['updated'], 4)
        self.assertEqual(len(revisados(catalogo)), 4)
        self.assertTrue(all(b.get('formatos_compra') for b in catalogo['libros'] if b['id'] in revisados(catalogo)),
                        'los libros revisados conservan su precio')
        self.assertNotIn('status', stats, 'cortar por tiempo no es una caída del proveedor')
        self.assertTrue(avances and avances[0].startswith('Precios Amazon (avance): peticiones=2 libros=2/6 restante='))

    def test_lo_no_revisado_vuelve_primero_en_la_siguiente_carga(self):
        reloj = Reloj(60)
        catalogo = {'libros': libros(6)}
        with patch.object(market_mod, 'PRICE_GROUP', 2):
            refresh_offers(catalogo, {'offers': []}, Proveedor(reloj), 'contrato-21', NOW, sweep_days=1,
                           deadline=1, clock=reloj, log=lambda _: None)
            pendientes = {b['id'] for b in catalogo['libros']} - revisados(catalogo)
            segundo = Proveedor(Reloj(60))
            _, stats = refresh_offers(catalogo, {'offers': []}, segundo, 'contrato-21', NOW, sweep_days=1,
                                      log=lambda _: None)
        self.assertEqual(stats['updated'], len(pendientes), 'sin plazo, la carga siguiente acaba lo que quedó')
        self.assertNotIn('cortado_por_tiempo', stats)

    def test_sin_plazo_no_corta(self):
        reloj = Reloj(3600)
        with patch.object(market_mod, 'PRICE_GROUP', 2):
            _, stats = refresh_offers({'libros': libros(6)}, {'offers': []}, Proveedor(reloj), 'contrato-21', NOW,
                                      sweep_days=1, clock=reloj, log=lambda _: None)
        self.assertEqual(stats['updated'], 6)
        self.assertNotIn('cortado_por_tiempo', stats)


class CesionDelTurno(unittest.TestCase):
    """25/12: la carga de la noche esperó horas detrás del barrido de precios, que comparte su turno."""

    def test_cede_tras_el_minimo_y_solo_si_una_carga_espera(self):
        reloj, espera, consultas = Reloj(0), [False], []

        def esperando():
            consultas.append(reloj.t)
            return espera[0]
        cesion = refresh.Cesion(esperando, lambda: reloj.t)
        self.assertFalse(cesion())
        self.assertEqual(consultas, [], 'antes del mínimo ni pregunta')
        reloj.t += refresh.CESION_MINIMO
        self.assertFalse(cesion())
        espera[0] = True
        self.assertFalse(cesion(), 'no pregunta a GitHub en cada libro')
        reloj.t += refresh.CESION_CADA
        self.assertTrue(cesion())
        espera[0] = False
        self.assertTrue(cesion(), 'una vez cedido, se publica')
        self.assertEqual(len(consultas), 2)

    def test_carga_esperando_mira_el_estado_y_aguanta_sin_gh(self):
        for estados, esperado in ((['in_progress', 'completed'], False), (['pending', 'in_progress'], True)):
            with patch.object(refresh.gh_listas, 'ultimas', return_value=[{'status': e} for e in estados]):
                self.assertEqual(refresh.carga_esperando(), esperado)
        with patch.object(refresh.gh_listas, 'ultimas', side_effect=RuntimeError('gh caído')):
            self.assertFalse(refresh.carga_esperando())

    def test_el_barrido_para_y_guarda_lo_hecho(self):
        reloj = Reloj(60)
        catalogo = {'libros': libros(6)}
        with patch.object(market_mod, 'PRICE_GROUP', 2):
            _, stats = refresh_offers(catalogo, {'offers': []}, Proveedor(reloj), 'contrato-21', NOW, sweep_days=1,
                                      clock=reloj, log=lambda _: None, stop=lambda: len(revisados(catalogo)) >= 2)
        self.assertTrue(stats['cortado_por_tiempo'])
        self.assertEqual(len(revisados(catalogo)), 2)


class RepasoDePortadasConPlazo(unittest.TestCase):
    def test_pasado_el_plazo_no_pide_ni_marca_libros(self):
        reloj = Reloj(60)
        pedidos = []

        def proveedor(libro):
            pedidos.append(libro['id'])
            reloj.t += 60
            return {}

        catalogo = {'libros': [dict(b, portada_local=f'assets/{b["id"]}.webp') for b in libros(4)]}
        with patch.object(market_mod, 'generated_cover', return_value=True):
            stats = recheck_generated_covers(catalogo, ROOT, proveedor, lambda url: b'', lambda data: None, NOW,
                                             deadline=90, clock=reloj)
        self.assertTrue(stats['cortado_por_tiempo'])
        self.assertEqual(len(pedidos), 2)
        self.assertEqual(stats['error'], 'plazo del job agotado')
        self.assertFalse([b for b in catalogo['libros'] if b.get('portadas_amazon_buscadas') == HOY],
                         'lo no mirado no se da por buscado hoy')


class MarketRefreshGuardaLoParcial(unittest.TestCase):
    def correr(self, entorno):
        reloj = Reloj(60)
        proveedor = Proveedor(reloj)
        catalogo = {'libros': libros(6)}
        guardados = []
        config = {'amazon_partner_tag': 'contrato-21',
                  'amazon_price_refresh': {'enabled': True, 'sweep_days': 1, 'cover_recheck_requests': 0}}
        with patch.dict(os.environ, {'AMAZON_CREATORS_CLIENT_ID': 'id', 'AMAZON_CREATORS_CLIENT_SECRET': 'secreto',
                                     **entorno}), \
             patch.object(market_mod, 'PRICE_GROUP', 2), \
             patch.object(market_mod, 'CreatorsPrices', lambda *a: proveedor), \
             patch('time.monotonic', reloj), patch('time.time', lambda: 1_000_000 + reloj.t), \
             patch.object(refresh, 'read_json', return_value={'offers': []}), \
             patch.object(refresh, 'write_changed', return_value=False), \
             patch.object(refresh, 'write_if_changed'), \
             patch.object(refresh.catalogue_store, 'load', return_value=catalogo), \
             patch.object(refresh.catalogue_store, 'save',
                          side_effect=lambda ruta, datos: guardados.append(len(tocados(datos))) or True):
            cambiado = refresh.market_refresh(config)
        return cambiado, guardados, proveedor, catalogo

    def test_plazo_desde_publicar_hasta_y_catalogo_guardado_con_precios_parciales(self):
        # Quedan reserva + 150 s: el plazo de precios vence durante el segundo grupo.
        hasta = 1_000_000 + refresh.RESERVA_TRAS_PRECIOS + 150
        cambiado, guardados, proveedor, catalogo = self.correr({'PUBLICAR_HASTA': str(hasta)})
        self.assertTrue(cambiado)
        self.assertEqual(proveedor.llamadas, 4)
        self.assertEqual(guardados, [4], 'el catálogo se guarda con los precios del barrido cortado')
        self.assertTrue(refresh.MARKET_STATUS.get('precios') not in refresh.PROVIDER_DOWN)

    def test_sin_publicar_hasta_no_hay_plazo(self):
        entorno = {k: v for k, v in os.environ.items() if k != 'PUBLICAR_HASTA'}
        with patch.dict(os.environ, entorno, clear=True):
            self.assertIsNone(refresh.plazo_de_precios())
            _, guardados, proveedor, _ = self.correr({})
        self.assertEqual(proveedor.llamadas, 6)
        self.assertEqual(guardados, [6])

    def test_la_reserva_cubre_montaje_y_un_ciclo_de_ci(self):
        self.assertGreaterEqual(refresh.RESERVA_TRAS_PRECIOS, refresh.MIN_TRASLADO + refresh.CICLO_CI_PR)


if __name__ == '__main__':
    unittest.main()
