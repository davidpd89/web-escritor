"""Despachar CI sobre una rama de datos que ya no existe no tumba la carga (15/12, run 49428211342).

El lote 2 vio la PR #2281 abierta, esperó la CI de pull_request y, al despachar broken-links.yml, su rama ya estaba
borrada (fusionada a los 10 s): `gh api POST .../dispatches` devolvió HTTP 422 «No ref found» y la carga acabó en failure.
"""
import importlib.util
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_publisher', ROOT / 'scripts/publish-reading-refresh.py')
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)
publication = publisher.publication
RAMA = 'automation/reading-catalogue-2026-12-15-49401953712'


def fallo(texto):
    return subprocess.CalledProcessError(1, ['gh'], stderr=texto)


class RamaDesaparecida(unittest.TestCase):
    def publicar(self, *, rama_existe, estado_pr='MERGED', post_falla_422=False, ref_error=None):
        """(despachos hechos, fusiones pedidas). La rama deja de existir según `rama_existe`."""
        despachos, fusiones = [], []

        def gh(*args):
            if args[:2] == ('repo', 'view'):
                return 'owner/repo'
            if args[:3] == ('api', '--paginate', '--slurp'):
                return json.dumps([[{'filename': 'data/x.json'}]])
            if args[:2] == ('pr', 'view'):
                if args[-1] == 'state':
                    return json.dumps({'state': estado_pr})
                return json.dumps({'number': 2281, 'headRefOid': 'sha', 'baseRefName': 'main', 'baseRefOid': 'b',
                                   'state': 'OPEN'})
            if args[:2] == ('run', 'list'):
                return '[]'
            if args[0] == 'api' and '/git/ref/heads/' in args[1]:
                if ref_error:
                    raise fallo(ref_error)
                if rama_existe:
                    return '{}'
                raise fallo('gh: Not Found (HTTP 404)')
            if args[:3] == ('api', '--method', 'POST') and args[3].endswith('/dispatches'):
                if post_falla_422:
                    raise fallo(f'gh: No ref found for: {RAMA} (HTTP 422)')
                despachos.append(args[3])
                return json.dumps({'workflow_run_id': 99})
            if args[0] == 'api' and '/compare/' in args[1]:
                return json.dumps({'ahead_by': 0, 'files': []})
            if args[:2] == ('pr', 'merge'):
                fusiones.append(1)
                return ''
            raise AssertionError(args)

        with patch.object(publication, 'gh', gh), patch.object(publication.time, 'sleep', lambda s: None), \
             patch.dict(publication.os.environ, {'PUBLICAR_HASTA': ''}):
            publication.publish_generated(RAMA, lambda p: True, ('broken-links.yml',), pr_wait=0)
        return despachos, fusiones

    def test_rama_fusionada_no_despacha_ni_falla(self):
        self.assertEqual(self.publicar(rama_existe=False), ([], []))

    def test_422_real_de_la_carga_del_15_12_no_tumba_el_lote(self):
        # La rama existía al comprobar y desapareció antes del POST: el 422 se reinterpreta, no se propaga.
        existe = iter([True, False, False])
        with patch.object(publication, 'estado_rama', lambda *a: 'existe' if next(existe) else 'fusionada'):
            self.assertEqual(self.publicar(rama_existe=True, post_falla_422=True), ([], []))

    def test_rama_cerrada_sin_fusionar_pide_regenerar(self):
        with self.assertRaises(publication.StaleMerge):
            self.publicar(rama_existe=False, estado_pr='CLOSED')

    def test_422_con_la_rama_viva_si_es_un_fallo(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.publicar(rama_existe=True, post_falla_422=True)

    def test_error_de_api_que_no_es_404_se_propaga(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.publicar(rama_existe=True, ref_error='gh: Forbidden (HTTP 403)')


if __name__ == '__main__':
    unittest.main()
