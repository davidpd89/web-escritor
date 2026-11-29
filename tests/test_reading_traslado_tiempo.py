"""Un avance de main cerca del límite del job no acaba en una carga cancelada (29/11, carga 46194398024).

#1609 entró en main a las 23:53 UTC. El publicador no lo vio hasta las 02:13, al acabar la CI completa de #1647
sobre una base ya vieja. Entonces lanzó StaleMerge, y el segundo intento empezó a trasladar y regenerar (~26 min)
con 16 min por delante: GitHub canceló el job a los 240 min. Dos arreglos, cada uno para su clase de fallo:
- durante la CI se mira main cada VIGILAR_MAIN segundos y se suelta en cuanto cambia una entrada de lo generado;
- un traslado que no cabe antes de PUBLICAR_HASTA se aplaza: los datos siguen guardados y la cadena encarga la
  siguiente carga, que los traslada al empezar, con el job entero.
"""
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_traslado_tiempo', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)
publication = refresh.publisher.publication


class TrasladoSinTiempo(unittest.TestCase):
    def test_poco_tiempo_aplaza_y_encarga_la_cadena(self):
        with patch.object(publication, 'limite_del_job', return_value=1000.0), \
             patch.object(refresh.time, 'monotonic', return_value=1000.0 - 16 * 60), \
             patch.object(refresh, 'chain_report') as report:
            self.assertTrue(refresh.sin_tiempo_para_trasladar('automation/reading-catalogue-x'))
        report.assert_called_once_with(0, traslado_aplazado='automation/reading-catalogue-x')

    def test_con_tiempo_o_sin_limite_traslada(self):
        for limite in (None, 1000.0):
            with self.subTest(limite=limite), patch.object(publication, 'limite_del_job', return_value=limite), \
                 patch.object(refresh.time, 'monotonic', return_value=1000.0 - 2 * refresh.MIN_TRASLADO), \
                 patch.object(refresh, 'chain_report') as report:
                self.assertFalse(refresh.sin_tiempo_para_trasladar('automation/reading-datos-x'))
                report.assert_not_called()

    def test_aplazado_deja_la_consulta_pendiente(self):
        """La cadena (noche.py cadena --consulta-pendiente) despacha la siguiente carga aunque no hubo altas."""
        escritos = {}
        with patch.object(refresh, 'write_if_changed', lambda ruta, datos: escritos.update(datos)), \
             patch.object(refresh, 'checkpoints', return_value=['automation/reading-datos-x']):
            refresh.chain_report(0, traslado_aplazado='automation/reading-datos-x')
        self.assertEqual(escritos['stats']['consulta_pendiente'], 1)
        self.assertEqual(escritos['stats']['checkpoints_restantes'], 1)

    def test_pr_pendiente_no_se_toca_si_no_hay_tiempo(self):
        """La PR verde pero detrás de main sigue abierta: ni se traslada, ni se cierra, ni se consulta."""
        with patch.object(refresh, 'read_json', return_value={'autopublish': True}), \
             patch.object(refresh.subprocess, 'check_output', return_value=''), \
             patch.object(refresh, 'reconcile_deploy'), \
             patch.object(refresh.gh_listas, 'lista', return_value=[{'headRefName': 'automation/reading-catalogue-x'}]), \
             patch.object(refresh, 'pending_batches', return_value=['automation/reading-catalogue-x']), \
             patch.object(refresh, 'reconcile_pending', side_effect=lambda p: p[-1]), \
             patch.object(refresh.publisher, 'resume_pending', return_value='carry'), \
             patch.object(refresh, 'sin_tiempo_para_trasladar', return_value=True), \
             patch.object(refresh, 'carry') as carry, \
             patch.object(refresh.publisher, 'close_proposal') as close, \
             patch.object(refresh, 'amazon_intake') as amazon:
            refresh.refresh(publish=True)
        carry.assert_not_called()
        close.assert_not_called()
        amazon.assert_not_called()


class CiSoltaEnCuantoMainCambia(unittest.TestCase):
    def test_entrada_de_main_corta_la_espera_y_libera_la_cola(self):
        reloj = {'t': 0.0}
        llamadas = []

        def gh(*args):
            llamadas.append(args)
            if args[:2] == ('repo', 'view'):
                return 'owner/repo'
            if args[:3] == ('api', '--paginate', '--slurp'):
                return json.dumps([[{'filename': 'data/x.json'}]])
            if args[:2] == ('pr', 'view'):
                return json.dumps({'number': 7, 'headRefOid': 'old', 'baseRefName': 'main', 'baseRefOid': 'b',
                                   'state': 'OPEN'})
            if args[0] == 'api' and '/compare/' in args[1]:
                return json.dumps({'ahead_by': 1, 'files': [{'filename': 'data/reading-catalogue.json'}]})
            if args[:2] == ('run', 'list'):  # la CI de la cabeza vieja sigue en marcha
                return json.dumps([{'databaseId': 5, 'headSha': 'old', 'status': 'in_progress', 'conclusion': None}])
            if args[:2] == ('run', 'cancel'):
                return ''
            raise AssertionError(args)

        def dormir(segundos):
            reloj['t'] += segundos

        with patch.object(publication, 'gh', gh), patch.object(publication.time, 'sleep', dormir), \
             patch.object(publication.time, 'monotonic', lambda: reloj['t']), \
             patch.dict(publication.os.environ, {'PUBLICAR_HASTA': ''}), \
             patch.object(publication, 'report_job', lambda *a, **k: None):
            with self.assertRaises(publication.StaleMerge) as caught:
                publication.publish_generated('automation/x', lambda p: True, ('qa.yml',), pr_wait=0, timeout=5400)
        self.assertIn('sin esperar al final de la CI', str(caught.exception))
        self.assertLess(reloj['t'], publication.VIGILAR_MAIN + 120)  # no esperó los 90 min de la CI
        self.assertIn(('run', 'cancel', '5'), llamadas)

    def test_fallo_al_cancelar_no_tapa_la_regeneracion(self):
        """CodeRabbit #1648: un listado o una cancelación que fallan no cambian StaleMerge por un error de la API."""
        reloj = {'t': 0.0, 'listados': 0}

        def gh(*args):
            if args[:2] == ('repo', 'view'):
                return 'owner/repo'
            if args[:3] == ('api', '--paginate', '--slurp'):
                return json.dumps([[{'filename': 'data/x.json'}]])
            if args[:2] == ('pr', 'view'):
                return json.dumps({'number': 7, 'headRefOid': 'old', 'baseRefName': 'main', 'baseRefOid': 'b',
                                   'state': 'OPEN'})
            if args[0] == 'api' and '/compare/' in args[1]:
                return json.dumps({'ahead_by': 1, 'files': [{'filename': 'data/reading-catalogue.json'}]})
            if args[:2] == ('run', 'list'):
                reloj['listados'] += 1
                if reloj['t'] >= publication.VIGILAR_MAIN and args[3] == 'b.yml':
                    raise publication.subprocess.TimeoutExpired('gh', 60)
                return json.dumps([{'databaseId': 5, 'headSha': 'old', 'status': 'in_progress', 'conclusion': None}])
            if args[:2] == ('run', 'cancel'):
                raise publication.subprocess.TimeoutExpired('gh', 60)
            raise AssertionError(args)

        with patch.object(publication, 'gh', gh),              patch.object(publication.time, 'sleep', lambda s: reloj.__setitem__('t', reloj['t'] + s)),              patch.object(publication.time, 'monotonic', lambda: reloj['t']),              patch.dict(publication.os.environ, {'PUBLICAR_HASTA': ''}),              patch.object(publication, 'report_job', lambda *a, **k: None):
            with self.assertRaises(publication.StaleMerge):
                publication.publish_generated('automation/x', lambda p: True, ('a.yml', 'b.yml'), pr_wait=0,
                                              timeout=5400)

    def test_main_sin_entradas_sigue_esperando(self):
        reloj = {'t': 0.0}

        def gh(*args):
            if args[:2] == ('repo', 'view'):
                return 'owner/repo'
            if args[:3] == ('api', '--paginate', '--slurp'):
                return json.dumps([[{'filename': 'data/x.json'}]])
            if args[:2] == ('pr', 'view'):
                return json.dumps({'number': 7, 'headRefOid': 'old', 'baseRefName': 'main', 'baseRefOid': 'b',
                                   'state': 'OPEN'})
            if args[0] == 'api' and '/compare/' in args[1]:
                return json.dumps({'ahead_by': 1, 'files': [{'filename': '.ci/social/snapshot.json'}]})
            if args[:2] == ('run', 'list'):
                return json.dumps([{'databaseId': 5, 'headSha': 'old', 'status': 'in_progress', 'conclusion': None}])
            raise AssertionError(args)

        with patch.object(publication, 'gh', gh), \
             patch.object(publication.time, 'sleep', lambda s: reloj.__setitem__('t', reloj['t'] + s)), \
             patch.object(publication.time, 'monotonic', lambda: reloj['t']), \
             patch.dict(publication.os.environ, {'PUBLICAR_HASTA': ''}), \
             patch.object(publication, 'report_job', lambda *a, **k: None):
            with self.assertRaises(publication.PrAbierta):  # llega al plazo de la CI, como antes
                publication.publish_generated('automation/x', lambda p: True, ('qa.yml',), pr_wait=0, timeout=1800)


if __name__ == '__main__':
    unittest.main()
