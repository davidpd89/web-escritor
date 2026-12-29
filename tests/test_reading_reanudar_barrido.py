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

PR = 'automation/reading-catalogue-2026-12-17-49673334539'
PUNTO = 'automation/reading-datos-2026-12-17-1'
PUNTO_DE_AYER = 'automation/reading-datos-2026-12-16-1'
HOY = '2026-12-17T00:20:00+00:00'  # 01:20 en Madrid: el día de la carga es el 17


def libro(id_, revision, estado='publicado'):
    return {'id': id_, 'estado': estado, 'precios_amazon_revision': revision}


class ContratoDeLaFecha(unittest.TestCase):
    def test_barrido_de_mas_de_un_dia_se_consulta(self):
        self.assertTrue(refresh.barrido_vencido('2026-12-13T05:30:00Z', HOY))
        self.assertTrue(refresh.barrido_vencido('2026-12-16T00:10:00Z', HOY))

    def test_barrido_del_job_de_precios_de_ayer_no_se_repite_en_la_carga(self):
        # El job Precios Amazon barrió ayer a las 05:30: la carga de las 00:17 no lo repite (18/12).
        self.assertFalse(refresh.barrido_vencido('2026-12-16T05:30:00Z', HOY))
        self.assertFalse(refresh.barrido_vencido(HOY, HOY))

    def test_sin_barrido_se_consulta(self):
        self.assertTrue(refresh.barrido_vencido('', HOY))

    def test_el_ultimo_barrido_sale_de_los_puestos_de_ventas_no_de_las_altas(self):
        # Las altas fechan precios_amazon_revision hoy: solo refresh_offers escribe los puestos de ventas.
        mercado = {'sales_ranks': [{'libro_id': 'a', 'actualizado_en': '2026-12-12T03:00:00Z'},
                                   {'libro_id': 'b', 'actualizado_en': '2026-12-13T05:31:00Z'}]}
        with patch.object(refresh, 'read_json', return_value=mercado):
            self.assertEqual(refresh.ultimo_barrido(), '2026-12-13T05:31:00Z')
        with patch.object(refresh, 'read_json', return_value={}):
            self.assertEqual(refresh.ultimo_barrido(), '')

    def test_las_altas_reanudadas_se_suman_a_las_de_la_consulta(self):
        informe = {'new_books': ['b', 'x'], 'updated_books': [], 'stats': {'accepted': 2}}
        unido = refresh.unir_heredado(informe, {'new_books': ['a', 'b']})
        self.assertEqual(unido['new_books'], ['a', 'b', 'x'])
        self.assertEqual(unido['stats']['accepted'], 4)
        self.assertTrue(unido['stats']['reanudada_con_barrido_vencido'])


class RefreshConBarridoVencido(unittest.TestCase):
    """refresh() con una PR pendiente (carry) o un punto de guardado: consulta o no según el día del barrido."""

    CONFIG = {'autopublish': True, 'amazon_catalogo': {'enabled': True}}

    def correr(self, *, barrido, pendiente=None, puntos=(), trasladados=('isbn-1', 'isbn-2'), altas=('nuevo',)):
        """Devuelve (llamadas, assemble) de un refresh() con todo lo lento simulado."""
        llamadas = []

        def intake(config, publish):
            llamadas.append('amazon_intake')
            return {'new_books': list(altas), 'updated_books': [], 'stats': {'accepted': len(altas)}}

        parches = dict(
            read_json=lambda ruta: dict(self.CONFIG),
            reconcile_deploy=lambda: None,
            pending_batches=lambda opened: [pendiente] if pendiente else [],
            reconcile_pending=lambda p: p[-1],
            checkpoints=lambda root=refresh.ROOT: list(puntos),
            sin_tiempo_para_trasladar=lambda origen: False,
            pr_en_rojo=lambda rama: False,
            carry=lambda origen, root=refresh.ROOT, skipped=None: list(trasladados),
            report_skipped=lambda *a, **k: None,
            chain_report=lambda *a, **k: llamadas.append(('chain_report', k)),
            ultimo_barrido=lambda root=refresh.ROOT: barrido,
            ahora_utc=lambda: HOY,
            amazon_intake=intake,
            write_if_changed=lambda *a, **k: None,
            save_checkpoint=lambda day, root=refresh.ROOT, branch=None: 'automation/reading-datos-nuevo',
            market_refresh=lambda config, barrido=True: llamadas.append(('market_refresh', barrido)) or False,
            sinopsis_refresh=lambda config, publish=False: llamadas.append('sinopsis'),
            altas_de_autor=lambda: None,  # la de verdad escribe data/reading-authors.json del repo
            sinopsis_guardadas=lambda: llamadas.append('sinopsis_guardadas') or 0,
            autores_refresh=lambda: llamadas.append('autores'),
            sellos_refresh=lambda: llamadas.append('sellos'),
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
             patch.object(refresh.cover_store, 'reconcile_local', side_effect=lambda root: llamadas.append('reconcile_local')), \
             patch.object(refresh.reading_quarantine, 'apply', side_effect=lambda root: llamadas.append('cuarentena') or []), \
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
        self.assertFalse(extra['amplia'], 'main se adelantó: la PR no había fallado')
        for fallan, amplia in (([], False), (['Construir generados'], True)):
            with patch.object(refresh.publisher.publication, 'gh', return_value='{"headRefOid": "c"}'), \
                 patch.object(refresh.publisher, 'failed_checks', return_value=fallan):
                self.assertIs(refresh.pr_en_rojo(PR), amplia)
        with patch.object(refresh.publisher.publication, 'gh', side_effect=OSError):
            self.assertTrue(refresh.pr_en_rojo(PR), 'ante la duda, se comprueba')

    def test_las_portadas_trasladadas_se_reconcilian_antes_de_las_altas(self):
        # 24/12 (run 51485895680): una portada trasladada con otra huella tiraba todas las altas de Amazon.
        for origen in ({'pendiente': PR}, {'puntos': [PUNTO]}):
            llamadas = self.correr(barrido='2026-12-13', **origen)
            self.assertLess(llamadas.index('reconcile_local'), llamadas.index('amazon_intake'))

    def test_un_libro_defectuoso_se_aparta_antes_de_las_altas(self):
        # 21-24/12: tres días sin publicar porque las altas validan el catálogo entero y la cuarentena solo corría al montar.
        for origen in ({}, {'pendiente': PR}, {'puntos': [PUNTO]}):
            llamadas = self.correr(barrido='2026-12-13', **origen)
            self.assertLess(llamadas.index('cuarentena'), llamadas.index('amazon_intake'))

    def test_con_libros_esperando_primero_se_publica(self):
        repasos = {'sinopsis', 'autores', 'sellos'}
        for origen in ({'pendiente': PR}, {'puntos': [PUNTO_DE_AYER]}):
            llamadas = self.correr(barrido='2026-12-13', **origen)
            self.assertFalse(repasos & {c for c in llamadas if isinstance(c, str)})
            self.assertNotIn(('market_refresh', True), llamadas)  # valoraciones sí; el barrido, en su job
            self.assertTrue([c for c in llamadas if c[0] == 'assemble'])
        # 24/12 (run 51485895680, 932 altas esperando tras 47 min de repasos): las altas de hoy también esperan; los
        # repasos van en sus jobs (Precios Amazon; Autores pendientes, también sinopsis).
        llamadas = self.correr(barrido='2026-12-13')
        self.assertFalse(repasos & {c for c in llamadas if isinstance(c, str)})
        self.assertLess(llamadas.index('amazon_intake'), [i for i, c in enumerate(llamadas) if c[0] == 'assemble'][0])
        # Una carga sin libros que publicar sí hace los repasos.
        for extra in ({'altas': ()}, {'puntos': [PUNTO], 'trasladados': (), 'altas': ()}):
            self.assertLessEqual(repasos, {c for c in self.correr(barrido='2026-12-13', **extra) if isinstance(c, str)})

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

    def test_la_carga_no_barre_precios_si_el_job_propio_barrio(self):
        # 18/12 (run 50182197198): el barrido dentro de la carga se comió el job. Lo hace el job Precios Amazon.
        llamadas = self.correr(barrido='2026-12-16T05:30:00Z', altas=())
        self.assertIn(('market_refresh', False), llamadas)

    def test_la_carga_barre_de_respaldo_si_el_job_propio_no_corrio_en_un_dia(self):
        llamadas = self.correr(barrido='2026-12-15T05:30:00Z', altas=())
        self.assertIn(('market_refresh', True), llamadas)
        # Con altas esperando, ni el de respaldo va antes de publicarlas.
        self.assertIn(('market_refresh', False), self.correr(barrido='2026-12-15T05:30:00Z'))

    def test_punto_de_guardado_con_barrido_de_hoy_no_consulta(self):
        llamadas = self.correr(barrido=HOY, puntos=[PUNTO])
        self.assertNotIn('amazon_intake', llamadas)
        self.assertTrue([c for c in llamadas if c[0] == 'chain_report'])

    def test_punto_de_guardado_de_ayer_consulta_las_fuentes(self):
        # 14-19/12: la carga de respaldo publicaba el guardado del día anterior «sin nueva consulta» y no había altas.
        llamadas = self.correr(barrido=HOY, puntos=[PUNTO_DE_AYER])
        self.assertIn('amazon_intake', llamadas)
        self.assertIn(('drop', PUNTO_DE_AYER), llamadas)
        (_, informe, _), = [c for c in llamadas if c[0] == 'assemble']
        self.assertEqual(informe['new_books'], ['isbn-1', 'isbn-2', 'nuevo'])

    def test_punto_de_guardado_sin_altas_consulta_las_fuentes(self):
        llamadas = self.correr(barrido=HOY, puntos=[PUNTO], trasladados=())
        self.assertIn('amazon_intake', llamadas)
        (_, informe, _), = [c for c in llamadas if c[0] == 'assemble']
        self.assertEqual(informe['new_books'], ['nuevo'])

    def test_traslado_de_ayer_consulta_las_fuentes(self):
        llamadas = self.correr(barrido=HOY, pendiente=PR.replace('2026-12-17', '2026-12-16'))
        self.assertIn('amazon_intake', llamadas)


class MotivoParaConsultar(unittest.TestCase):
    def setUp(self):
        self.parche = patch.object(refresh, 'ultimo_barrido', return_value=HOY)
        self.parche.start()
        self.addCleanup(self.parche.stop)

    def test_mismo_dia_madrid_con_altas_no_consulta(self):
        self.assertIsNone(refresh.motivo_para_consultar(PUNTO, ['a'], HOY))
        # 23:30 UTC del 16 ya es 17 en Madrid.
        self.assertIsNone(refresh.motivo_para_consultar(PUNTO, ['a'], '2026-12-16T23:30:00Z'))

    def test_otro_dia_sin_altas_o_sin_fecha_consulta(self):
        self.assertIn('otro día', refresh.motivo_para_consultar(PUNTO_DE_AYER, ['a'], HOY))
        self.assertEqual(refresh.motivo_para_consultar(PUNTO, [], HOY), 'sin altas')
        self.assertIn('sin fecha', refresh.motivo_para_consultar('automation/reading-datos-x', ['a'], HOY))


if __name__ == '__main__':
    unittest.main()
