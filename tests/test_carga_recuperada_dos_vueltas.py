"""Una carga con datos recuperados que se aplaza no vuelve a la rama guardada más antigua (21→23/12).

Del 21 al 23/12 cada carga recuperaba `automation/reading-datos-2026-12-21-*`, guardaba otra rama con lo de la
noche, gastaba la primera vuelta de montaje en apartar libros y la segunda ya no cabía: se aplazaba y la siguiente
carga volvía a la del 21. Siete ramas sin montar y ninguna PR de datos en tres días. Dos arreglos:

- el guardado nuevo ya lleva lo recuperado, así que la rama consumida se borra en cuanto existe el nuevo;
- con datos recuperados, sinopsis, autores y sellos reservan una vuelta de montaje más (CICLO_CI_PR).
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_dos_vueltas', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)
FUENTE = (ROOT / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8')


class PlazoDeAutores(unittest.TestCase):
    def plazo_vencido(self, extra, restante):
        """¿Corta autores con `restante` segundos de job, pasado ya su mínimo garantizado?"""
        visto = {}

        def run(root, stop, log):
            visto['stop'] = stop()
            return {}

        reloj = iter([0.0] + [refresh.AUTORES_MINIMO + 1.0] * 10)
        with patch.object(refresh.publisher.publication, 'limite_del_job', return_value=refresh.AUTORES_MINIMO + 1.0 + restante), \
             patch.object(refresh.time, 'monotonic', side_effect=lambda: next(reloj)), \
             patch.object(refresh.author_photos, 'amazon_run', return_value={}), \
             patch.object(refresh.author_photos, 'run', return_value={}), \
             patch.object(refresh.authors_enrich, 'run', side_effect=run), \
             patch.object(refresh.authors_enrich.third_party_links, 'check', return_value={}), \
             patch.object(refresh, 'write_if_changed'), \
             patch.dict(refresh.RESERVA, {'extra': extra}):
            refresh.autores_refresh()
        return visto['stop']

    def test_sin_recuperados_basta_una_vuelta(self):
        self.assertFalse(self.plazo_vencido(0, refresh.RESERVA_PUBLICAR + 60))

    def test_con_recuperados_guarda_una_vuelta_mas(self):
        self.assertTrue(self.plazo_vencido(refresh.CICLO_CI_PR, refresh.RESERVA_PUBLICAR + 60))
        self.assertFalse(self.plazo_vencido(refresh.CICLO_CI_PR, refresh.RESERVA_PUBLICAR + refresh.CICLO_CI_PR + 60))


class Fuente(unittest.TestCase):
    def test_tres_fases_usan_la_reserva_extra(self):
        self.assertEqual(len(re.findall(r"< RESERVA_PUBLICAR \+ RESERVA\['extra'\]", FUENTE)), 3)
        self.assertNotRegex(FUENTE, r"< RESERVA_PUBLICAR\)")

    def test_reserva_extra_antes_de_las_fases(self):
        fija = FUENTE.index("RESERVA['extra'] = CICLO_CI_PR if heredado else 0")
        self.assertLess(fija, FUENTE.index('sinopsis_refresh(config, publish=True)'))
        self.assertLess(fija, FUENTE.index('changed = (not urgente and autores_refresh()) or changed'))

    def test_consumida_se_borra_tras_el_guardado_nuevo(self):
        guardado = FUENTE.index('saved = save_checkpoint(day, branch=temprano)')
        borrado = FUENTE.index('drop_checkpoint(consumido)')
        montaje = FUENTE.index('result = assemble(report, changed=changed, checkpoint=saved')
        self.assertLess(guardado, borrado)
        self.assertLess(borrado, montaje)


if __name__ == '__main__':
    unittest.main()
