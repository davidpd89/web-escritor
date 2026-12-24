"""Las novedades se revisan primero en el barrido de precios (24/12/2026).

Medido: una novedad del 23/12 seguía con el precio y los formatos del 13/12 (la ficha decía que no había Kindle). Las
novedades iban al final de la cola de la noche y el corte por tiempo las dejaba fuera. Contrato: con un plazo que solo
da para un grupo, el primer grupo son los libros que salen en RELEASE_WATCH_DAYS o salieron hace menos de
RECENT_RELEASE_DAYS, aunque su turno semanal no toque; los de hace más días esperan su turno.
"""
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_amazon_market as market_mod  # noqa: E402
from reading_amazon_market import recently_released, refresh_offers  # noqa: E402
from test_barrido_precios_plazo import NOW, HOY, Proveedor, Reloj, libros, revisados  # noqa: E402


def dia(delta):
    return (NOW.date() + timedelta(days=delta)).isoformat()


class NovedadesPrimero(unittest.TestCase):
    def catalogo(self):
        cat = {'libros': libros(8)}
        # Revisadas ayer (no les toca el turno semanal) pero recién salidas o a punto de salir.
        for b, salida in zip(cat['libros'][-2:], (dia(-1), dia(2))):
            b.update(precios_amazon_revision=dia(-1), fecha_publicacion=salida)
        # Salió hace un mes: espera su turno.
        cat['libros'][-3].update(precios_amazon_revision=dia(-1), fecha_publicacion=dia(-30))
        return cat

    def test_con_plazo_corto_las_novedades_van_en_el_primer_grupo(self):
        reloj = Reloj(60)
        cat = self.catalogo()
        with patch.object(market_mod, 'PRICE_GROUP', 2):
            _, stats = refresh_offers(cat, {'offers': []}, Proveedor(reloj), 'contrato-21', NOW, sweep_days=4,
                                      deadline=1, clock=reloj, log=lambda _: None)
        self.assertTrue(stats['cortado_por_tiempo'])
        self.assertEqual(revisados(cat), {'lib-6', 'lib-7'})

    def test_sin_plazo_entran_las_novedades_y_el_turno_pero_no_la_antigua(self):
        cat = self.catalogo()
        with patch.object(market_mod, 'PRICE_GROUP', 2):
            refresh_offers(cat, {'offers': []}, Proveedor(Reloj(1)), 'contrato-21', NOW, sweep_days=4,
                           log=lambda _: None)
        hechos = revisados(cat)
        self.assertIn('lib-6', hechos)
        self.assertIn('lib-7', hechos)
        self.assertNotIn('lib-5', hechos)

    def test_ventana_de_recien_salidos(self):
        self.assertTrue(recently_released({'fecha_publicacion': dia(-1)}, NOW))
        self.assertTrue(recently_released({'fecha_publicacion': dia(-market_mod.RECENT_RELEASE_DAYS)}, NOW))
        self.assertFalse(recently_released({'fecha_publicacion': dia(-market_mod.RECENT_RELEASE_DAYS - 1)}, NOW))
        self.assertFalse(recently_released({'fecha_publicacion': HOY}, NOW))  # hoy ya lo cubre releases_soon
        self.assertFalse(recently_released({'fecha_publicacion': 'sin fecha'}, NOW))


if __name__ == '__main__':
    unittest.main()
