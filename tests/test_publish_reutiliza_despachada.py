"""Una PR de datos que retoma otra carga no repite la CI que ya despachó la anterior, ni la suelta con job por delante.

30/11, #1666: la carga 46328358761 volvió a despachar reading-intake-qa sobre el mismo commit, con la de la carga
anterior en marcha (acabó verde 18 min después), y esperó a la copia, en cola, con un plazo fijo de 90 min.
"""
import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_publisher', ROOT / 'scripts/publish-reading-refresh.py')
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)
publication = publisher.publication


def ejecucion(numero, status='completed', conclusion='success', sha='sha'):
    return {'databaseId': numero, 'headSha': sha, 'status': status, 'conclusion': conclusion, 'attempt': 1}


class ReutilizaDespachada(unittest.TestCase):
    def publicar(self, previas, acaban=True):
        """(ids despachados para qa.yml, ¿se fusionó?). Las pendientes acaban en verde tras la primera pausa."""
        runs, despachos, fusion = list(previas), [], []
        reloj = {'t': 0.0}

        def gh(*args):
            if args[:2] == ('repo', 'view'):
                return 'owner/repo'
            if args[:3] == ('api', '--paginate', '--slurp'):
                return json.dumps([[{'filename': 'data/x.json'}]])
            if args[:2] == ('pr', 'view'):
                if args[-1] == 'state,mergeCommit':
                    return json.dumps({'state': 'MERGED', 'mergeCommit': {'oid': 'merged'}})
                return json.dumps({'number': 7, 'headRefOid': 'sha', 'baseRefName': 'main', 'baseRefOid': 'b',
                                   'state': 'OPEN'})
            if args[0] == 'api' and '/git/ref/heads/' in args[1]:
                return '{}'
            if args[:2] == ('run', 'list'):
                return json.dumps(runs if args[args.index('--event') + 1] == 'workflow_dispatch' else [])
            if args[:3] == ('api', '--method', 'POST') and args[3].endswith('/dispatches'):
                if args[3].split('/')[-2] == 'qa.yml':
                    despachos.append(99)
                    runs.insert(0, ejecucion(99))
                return json.dumps({'workflow_run_id': 99})
            if args[0] == 'api' and '/compare/' in args[1]:
                return json.dumps({'ahead_by': 0, 'files': []})
            if args[:2] == ('pr', 'merge'):
                fusion.append(1)
                return ''
            raise AssertionError(args)

        def dormir(segundos):
            reloj['t'] += segundos
            for item in runs if acaban else ():
                if item['status'] != 'completed':
                    item.update(status='completed', conclusion='success')

        with patch.object(publication, 'gh', gh), patch.object(publication.time, 'sleep', dormir), \
             patch.object(publication.time, 'monotonic', lambda: reloj['t']), \
             patch.dict(publication.os.environ, {'PUBLICAR_HASTA': ''}):
            publication.publish_generated('automation/x', lambda p: True, ('qa.yml',), pr_wait=0)
        return despachos, bool(fusion)

    def test_en_marcha_o_verde_sobre_el_mismo_commit_no_se_repite(self):
        for previa in (ejecucion(5), ejecucion(5, 'in_progress', None), ejecucion(5, 'queued', None)):
            with self.subTest(previa['status']):
                self.assertEqual(self.publicar([previa]), ([], True))

    def test_una_verde_gana_a_una_copia_en_cola(self):
        self.assertEqual(self.publicar([ejecucion(6, 'queued', None), ejecucion(5)], acaban=False), ([], True))

    def test_fallo_cancelada_u_otro_commit_se_despachan(self):
        for nombre, previas in (('rojo', [ejecucion(5, conclusion='failure')]),
                                ('rojo y verde', [ejecucion(6), ejecucion(5, conclusion='failure')]),
                                ('cancelada', [ejecucion(5, conclusion='cancelled')]),
                                ('otro commit', [ejecucion(5, sha='viejo')]), ('ninguna', [])):
            with self.subTest(nombre):
                self.assertEqual(self.publicar(previas), ([99], True))


class ModosDeDespacho(unittest.TestCase):
    def test_solo_se_reutilizan_los_flujos_sin_inputs(self):
        self.assertTrue(publication.admite_inputs('visual-regression-qa.yml'))
        self.assertTrue(publication.admite_inputs('broken-links.yml'))
        self.assertFalse(publication.admite_inputs('reading-intake-qa.yml'))

    def test_una_captura_verde_no_vale_por_la_comparacion(self):
        with patch.object(publication, 'admite_inputs', return_value=True):
            self.assertEqual(ReutilizaDespachada().publicar([ejecucion(5)]), ([99], True))


class PlazoDeLaCi(unittest.TestCase):
    def test_es_lo_que_queda_de_job(self):
        with patch.object(publication, 'limite_del_job', return_value=10000.0), \
             patch.object(publisher.time, 'monotonic', return_value=1000.0):
            self.assertEqual(publisher.plazo_ci(), 9000.0)

    def test_sin_limite_de_job_sigue_acotado(self):
        with patch.object(publication, 'limite_del_job', return_value=None):
            self.assertEqual(publisher.plazo_ci(), 5400)


if __name__ == '__main__':
    unittest.main()
