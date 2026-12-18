"""Reanudar datos guardados no deja los precios en el día de ayer (13→17/12/2026).

Medido: el último barrido de precios de main era del 13/12. Cada PR de datos salía roja, la carga siguiente la
trasladaba «sin nueva consulta» (`carry`) o recuperaba su punto de guardado y volvía sin consultar Amazon, y la
cadena repetía lo mismo hasta las 06:00: ocho PR encadenadas (#2208 → #2407) y ningún barrido nuevo.

Contrato: reanudar sirve para no repetir trabajo dentro del mismo día. Si la fecha del barrido de los datos
reanudados es anterior a la de la carga, se consulta Amazon aunque se reanude lo demás.
"""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_reanudar_barrido', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)

PR = 'automation/reading-catalogue-2026-12-16-49673334539'
PUNTO = 'automation/reading-datos-2026-12-16-1'
HOY = '2026-12-17'


def libro(id_, revision, estado='publicado'):
    return {'id': id_, 'estado': estado, 'precios_amazon_revision': revision}


class ContratoDeLaFecha(unittest.TestCase):
    def test_barrido_anterior_a_la_carga_se_consulta(self):
        self.assertTrue(refresh.barrido_vencido('2026-12-13', HOY))
        self.assertTrue(refresh.barrido_vencido('2026-12-16', HOY))

    def test_barrido_de_hoy_se_reanuda_sin_consultar(self):
        self.assertFalse(refresh.barrido_vencido(HOY, HOY))
        self.assertFalse(refresh.barrido_vencido('2026-12-18', HOY))

    def test_sin_barrido_se_consulta(self):
        self.assertTrue(refresh.barrido_vencido('', HOY))

    def test_el_dia_del_barrido_es_la_revision_mas_reciente_de_los_publicados(self):
        libros = {'libros': [libro('a', '2026-12-12T03:00:00+00:00'), libro('b', '2026-12-13'),
                             libro('c', '2026-12-19', estado='borrador'), libro('d', '')]}
        with patch.object(refresh.catalogue_store, 'load', return_value=libros):
            self.assertEqual(refresh.dia_del_barrido(), '2026-12-13')
        with patch.object(refresh.catalogue_store, 'load', return_value={'libros': []}):
            self.assertEqual(refresh.dia_del_barrido(), '')

    def test_las_altas_reanudadas_se_suman_a_las_de_la_consulta(self):
        informe = {'new_books': ['b', 'x'], 'updated_books': [], 'stats': {'accepted': 2}}
        unido = refresh.unir_heredado(informe, {'new_books': ['a', 'b']})
        self.assertEqual(unido['new_books'], ['a', 'b', 'x'])
        self.assertEqual(unido['stats']['accepted'], 4)
        self.assertTrue(unido['stats']['reanudada_con_barrido_vencido'])


class RefreshConBarridoVencido(unittest.TestCase):
    """refresh() con una PR pendiente (carry) o un punto de guardado: consulta o no según el día del barrido."""

    CONFIG = {'autopublish': True, 'amazon_catalogo': {'enabled': True}}

    def correr(self, *, barrido, pendiente=None, puntos=()):
        """Devuelve (llamadas, assemble) de un refresh() con todo lo lento simulado."""
        llamadas = []

        def intake(config, publish):
            llamadas.append('amazon_intake')
            return {'new_books': ['nuevo'], 'updated_books': [], 'stats': {'accepted': 1}}

        parches = dict(
            read_json=lambda ruta: dict(self.CONFIG),
            reconcile_deploy=lambda: None,
            pending_batches=lambda opened: [pendiente] if pendiente else [],
            reconcile_pending=lambda p: p[-1],
            checkpoints=lambda root=refresh.ROOT: list(puntos),
            sin_tiempo_para_trasladar=lambda origen: False,
            carry=lambda origen, skipped=None: ['isbn-1', 'isbn-2'],
            report_skipped=lambda *a, **k: None,
            chain_report=lambda *a, **k: llamadas.append(('chain_report', k)),
            dia_del_barrido=lambda root=refresh.ROOT: barrido,
            hoy_utc=lambda: HOY,
            amazon_intake=intake,
            write_if_changed=lambda *a, **k: None,
            save_checkpoint=lambda day, root=refresh.ROOT, branch=None: 'automation/reading-datos-nuevo',
            market_refresh=lambda config: False,
            sinopsis_refresh=lambda config, publish=False: False,
            autores_refresh=lambda: False,
            sellos_refresh=lambda: False,
            follow_main=lambda root=refresh.ROOT: None,
            health_report=lambda config: None,
            drop_checkpoint=lambda branch, root=refresh.ROOT: llamadas.append(('drop', branch)),
            assemble=lambda report, **k: llamadas.append(('assemble', report, k)) or 'publicado',
        )
        with patch.multiple(refresh, **parches), \
             patch.object(refresh.subprocess, 'check_output', return_value=''), \
             patch.object(refresh.gh_listas, 'lista', return_value=[]), \
             patch.object(refresh.git_estado, 'foto', return_value={}), \
             patch.object(refresh.git_estado, 'restaurar'), \
             patch.object(refresh.estado, 'guardar'), \
             patch.object(refresh.publisher, 'resume_pending', return_value='carry'), \
             patch.object(refresh.publisher.publication, 'gh', return_value='{"number": 2345}'):
            refresh.refresh(publish=True)
        return llamadas

    def test_traslado_con_barrido_de_ayer_consulta_y_publica_todo_junto(self):
        llamadas = self.correr(barrido='2026-12-13', pendiente=PR)
        self.assertIn('amazon_intake', llamadas)
        self.assertFalse([c for c in llamadas if c[0] == 'chain_report'], 'no debe cerrar la carga como «sin consulta»')
        (_, informe, extra), = [c for c in llamadas if c[0] == 'assemble']
        self.assertEqual(informe['new_books'], ['isbn-1', 'isbn-2', 'nuevo'])
        self.assertEqual((extra['replaced'], extra['source']), (2345, PR))

    def test_traslado_con_barrido_de_hoy_no_consulta(self):
        llamadas = self.correr(barrido=HOY, pendiente=PR)
        self.assertNotIn('amazon_intake', llamadas)
        self.assertIn(('chain_report', {'trasladada_de': PR, 'new_books': ['isbn-1', 'isbn-2']}), llamadas)

    def test_punto_de_guardado_con_barrido_de_ayer_consulta_y_se_consume(self):
        llamadas = self.correr(barrido='2026-12-13', puntos=[PUNTO])
        self.assertIn('amazon_intake', llamadas)
        self.assertFalse([c for c in llamadas if c[0] == 'chain_report'])
        self.assertIn(('drop', PUNTO), llamadas)
        (_, informe, _), = [c for c in llamadas if c[0] == 'assemble']
        self.assertEqual(informe['new_books'], ['isbn-1', 'isbn-2', 'nuevo'])

    def test_punto_de_guardado_con_barrido_de_hoy_no_consulta(self):
        llamadas = self.correr(barrido=HOY, puntos=[PUNTO])
        self.assertNotIn('amazon_intake', llamadas)
        self.assertTrue([c for c in llamadas if c[0] == 'chain_report'])


if __name__ == '__main__':
    unittest.main()
