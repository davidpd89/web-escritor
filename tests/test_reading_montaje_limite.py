"""Un montaje que no cabe en el job se aplaza con los datos a salvo, en vez de acabar cancelado por GitHub (29/11)."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import catalogo_amazon
spec = importlib.util.spec_from_file_location('refresh_montaje_limite', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)
publication = refresh.publisher.publication
CP = 'automation/reading-datos-x'
INFORME = {'new_books': ['a'], 'updated_books': [], 'stats': {}}


class FinDePrueba(Exception):
    """Corta el bucle cuando ya ha dado más vueltas de las que interesan."""


class MontajeLimite(unittest.TestCase):
    def montar(self, restante, dura_vuelta, guardar=None, **origen):
        """assemble con un libro nuevo señalado en cada vuelta; el reloj avanza `dura_vuelta` segundos por vuelta."""
        reloj, vueltas = [0.0], []

        def construir(*_a, **_k):
            if len(vueltas) == 3:
                raise FinDePrueba
            vueltas.append(1)
            reloj[0] += dura_vuelta
        # ROOT a un temporal: con read_json falseado, conservar_publicados «devolvía» los publicados al catálogo
        # real y lo reescribía como {'libros': [...]}, rompiendo a los tests que corrían a la vez (04/12, #1795).
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.object(refresh, 'ROOT', Path(tmp.name)), \
             patch.object(catalogo_amazon, 'reparar_local', return_value={}), \
             patch.object(refresh.catalogue_store, 'save'), \
             patch.object(publication, 'limite_del_job', return_value=float(restante)), \
             patch.object(refresh.time, 'monotonic', side_effect=lambda: reloj[0]), \
             patch.object(refresh.reading_quarantine, 'apply', return_value=[]), \
             patch.object(refresh.reading_quarantine, 'split_flagged',
                          side_effect=lambda *_: ({f'isbn-{len(vueltas)}': 'motivo'}, [])), \
             patch.object(refresh, 'read_json', return_value={'libros': []}), \
             patch.object(refresh.catalogue_store, 'load', return_value={'libros': []}), \
             patch.object(refresh.subprocess, 'check_output', return_value=''), \
             patch.object(refresh, 'command'), patch.object(refresh, 'drop_orphan_pages'), \
             patch.object(refresh, 'drop_checkpoint') as drop, \
             patch.object(refresh, 'save_checkpoint', guardar or MagicMock()), \
             patch.object(refresh.publisher, 'close_proposal') as close, \
             patch.object(refresh, 'data_contract_failures', return_value=[{'test': 't'}]), \
             patch.object(refresh, 'contratos_antes_de_construir', side_effect=lambda q: (q, None)), \
             patch.object(refresh.materializar, 'construir', construir), \
             patch.object(refresh.materializar, 'comprobar'):
            with self.assertRaises((refresh.MontajeAplazado, FinDePrueba)) as caught:
                refresh.assemble(INFORME, changed=True, **origen)
        drop.assert_not_called()
        close.assert_not_called()
        return len(vueltas), caught.exception

    def test_sin_tiempo_no_empieza_a_montar(self):
        vueltas, error = self.montar(refresh.MIN_TRASLADO - 1, 60, checkpoint=CP)
        self.assertEqual(vueltas, 0)
        self.assertEqual(error.origen, CP)

    def test_no_empieza_otra_vuelta_mas_larga_que_lo_que_queda(self):
        # Vuelta de 80 min y límite de 150: tras la primera quedan 70, más que MIN_TRASLADO pero menos que otra vuelta.
        vueltas, error = self.montar(150 * 60, 80 * 60, checkpoint=CP)
        self.assertEqual(vueltas, 1)
        self.assertIsInstance(error, refresh.MontajeAplazado)

    def test_traslado_de_pr_conserva_su_origen(self):
        _, error = self.montar(60, 60, source='automation/reading-catalogue-x', replaced=1)
        self.assertEqual(error.origen, 'automation/reading-catalogue-x')

    def test_sin_datos_a_salvo_sigue(self):
        vueltas, error = self.montar(60, 60)
        self.assertEqual(vueltas, 3)
        self.assertIsInstance(error, FinDePrueba)

    def test_con_tiempo_sigue_dando_vueltas(self):
        vueltas, error = self.montar(24 * 3600, 60, checkpoint=CP)
        self.assertEqual(vueltas, 3)
        self.assertIsInstance(error, FinDePrueba)

    def test_mira_el_tiempo_tambien_tras_construir_las_paginas(self):
        error = refresh.MontajeAplazado(CP, 2400, 2700)
        with patch.object(refresh, 'exigir_tiempo', side_effect=[None, error]):
            vueltas, _ = self.montar(50 * 60, 60, checkpoint=CP)
        self.assertEqual(vueltas, 0)

    def test_guarda_los_apartados_en_el_mismo_punto(self):
        guardar = MagicMock()
        self.montar(150 * 60, 80 * 60, guardar, checkpoint=CP)
        self.assertEqual([c.kwargs for c in guardar.call_args_list], [{'branch': CP}])

    def test_no_reescribe_una_pr_ni_para_si_falla_el_guardado(self):
        guardar = MagicMock(side_effect=RuntimeError('red'))
        self.montar(150 * 60, 80 * 60, guardar, source='automation/reading-catalogue-x', replaced=1)
        guardar.assert_not_called()
        vueltas, error = self.montar(24 * 3600, 60, guardar, checkpoint=CP)
        self.assertEqual(guardar.call_count, 3)
        self.assertEqual(vueltas, 3)
        self.assertIsInstance(error, FinDePrueba)

    def test_reglas_de_reparacion_nuevas_en_main_relevan_antes_de_montar(self):
        # 26/12, run 51870081469: con el contrato nuevo y el reparador viejo se apartaron 281 libros publicados.
        with patch.object(refresh.modulos_propios, 'cambiados', return_value=['reading_sinopsis_corte']):
            vueltas, error = self.montar(24 * 3600, 60, checkpoint=CP)
            self.assertEqual(vueltas, 0)
            self.assertIsInstance(error, refresh.MontajeAplazado)
            self.assertEqual(error.origen, CP)
            self.assertIn('reading_sinopsis_corte', str(error))
            vueltas, _ = self.montar(24 * 3600, 60)  # sin datos a salvo no hay relevo: sigue
            self.assertEqual(vueltas, 3)

    def test_main_lo_da_por_aplazado_y_encarga_la_cadena(self):
        informe = MagicMock()
        with patch.object(refresh, 'refresh', side_effect=refresh.MontajeAplazado(CP, 600, 2700)), \
             patch.object(refresh, 'chain_report', informe):
            refresh.main(True)
        informe.assert_called_once_with(0, traslado_aplazado=CP)


if __name__ == '__main__':
    unittest.main()
