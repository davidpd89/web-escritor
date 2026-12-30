"""La sincronización del directorio del Atlas publica las páginas de destino que reciben lugares nuevos."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_atlas_directory', ROOT / 'scripts/refresh-atlas-directory.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class AllowedPath(unittest.TestCase):
    def test_destination_pages_hub_sitemap_and_search_index(self):
        # 02/11 y 09/11: falló con atlas-literario/dublin y oxford, que muestran lugares del directorio.
        for path in ('atlas-literario/dublin/index.html', 'atlas-literario/oxford/index.html', 'atlas-literario/index.html',
                     'data/atlas/directory.json', 'data/atlas/visitas.json', 'sitemap.xml', 'pagefind/fragment/es_1.pf_fragment'):
            with self.subTest(path):
                self.assertTrue(mod.allowed_path(path))

    def test_anything_else_stays_out(self):
        for path in ('index.html', 'atlas-literario/../index.html', 'atlas-literario/dublin/app.js',
                     'data/atlas/catalogue.json', 'scripts/build-atlas-pages.py', 'pagefind/../x'):
            with self.subTest(path):
                self.assertFalse(mod.allowed_path(path))


class TandaDeTextos(unittest.TestCase):
    def test_la_tanda_regenerada_admite_las_paginas_del_atlas(self):
        # 30/12 (#3509): regenerar-pr.yml rehízo 65 páginas del Atlas y su manifiesto, y el publicador las rechazó.
        spec = importlib.util.spec_from_file_location('publish_reading_refresh', ROOT / 'scripts/publish-reading-refresh.py')
        pub = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pub)
        for path in ('atlas-literario/index.html', 'atlas-literario/alicante/index.html', 'data/atlas-routes-manifest.json'):
            with self.subTest(path):
                self.assertTrue(pub.allowed_path(path))
        for path in ('atlas-literario/../index.html', 'atlas-literario/dublin/app.js', 'data/atlas/catalogue.json'):
            with self.subTest(path):
                self.assertFalse(pub.allowed_path(path))


class PublicaSinEsperar(unittest.TestCase):
    def test_abre_la_pr_con_auto_merge_y_no_espera_a_su_ci(self):
        """Del 08/12 al 25/12 todas las sincronizaciones acabaron en rojo esperando a la CI de su propia PR."""
        import subprocess
        from unittest import mock
        with (mock.patch.object(mod.git_estado, 'rutas', side_effect=[[], ['data/atlas/directory.json']]),
              mock.patch.object(mod.git_estado, 'preparar'), mock.patch.object(mod, 'command'),
              mock.patch.object(mod.gh_listas, 'lista', return_value=[]),
              mock.patch.object(mod.publication, 'fresh_branch', side_effect=lambda prefijo, cwd: prefijo + '1'),
              mock.patch.object(mod.publication, 'publish_generated') as espera,
              mock.patch.object(mod.radar_abrir_pr, 'abrir_y_terminar') as abre,
              mock.patch.object(subprocess, 'check_output', return_value=' M data/atlas/directory.json')):
            mod.refresh(publish=True)
        espera.assert_not_called()
        self.assertRegex(abre.call_args[0][0], mod.BRANCH_RE)
        flujo = (ROOT / '.github/workflows/atlas-directory-sync.yml').read_text(encoding='utf-8')
        self.assertIn('REPARADOR_APP_PRIVATE_KEY', flujo)  # sin la App la PR no lanza CI y no se fusionaría nunca


class VisitasDeViator(unittest.TestCase):
    def test_solo_con_clave_y_un_fallo_no_para_el_directorio(self):
        import os
        import subprocess
        from unittest import mock
        with mock.patch.object(subprocess, 'run') as run, mock.patch.dict(os.environ):
            os.environ.pop('VIATOR_API_KEY', None)
            mod.revisar_visitas()
            run.assert_not_called()
            os.environ['VIATOR_API_KEY'] = 'x'
            mod.revisar_visitas()
            self.assertEqual(run.call_args[0][0][1:], ['scripts/viator_visitas.py', '--quitar'])
            self.assertFalse(run.call_args[1]['check'])
            run.side_effect = subprocess.TimeoutExpired('x', 1)
            mod.revisar_visitas()
        flujo = (ROOT / '.github/workflows/atlas-directory-sync.yml').read_text(encoding='utf-8')
        self.assertIn('secrets.VIATOR_API_KEY', flujo)


class ArbolYaTocado(unittest.TestCase):
    def test_lo_que_dejo_la_materializacion_no_impide_publicar_ni_se_publica(self):
        """24/12 (run 51679110718): el job deja generados tocados y «exige un checkout limpio» impedía publicar siempre."""
        import subprocess
        from unittest import mock
        preparadas, estado = [], [['index.html'], ['index.html', 'data/atlas/directory.json', 'atlas-literario/index.html']]

        class Stop(Exception):
            pass

        def preparar(cwd, paths, env=None):
            if estado:   # la primera llamada solo deja a la vista de los generadores lo recién hecho
                return
            preparadas.extend(paths)
            raise Stop

        with (mock.patch.object(mod.git_estado, 'rutas', side_effect=lambda cwd: estado.pop(0)),
              mock.patch.object(mod.git_estado, 'preparar', preparar), mock.patch.object(mod, 'command'),
              mock.patch.object(mod.gh_listas, 'lista', return_value=[]),
              mock.patch.object(subprocess, 'check_output', return_value=' M data/atlas/directory.json')):
            with self.assertRaises(Stop):
                mod.refresh(publish=True)
        self.assertEqual(preparadas, ['data/atlas/directory.json', 'atlas-literario/index.html'])


class PendingBotPr(unittest.TestCase):
    """09/11: la PR #1250 cayó en broken-links y se conservaba, así que bloqueaba cada sincronización siguiente."""

    def _refresh(self, merge_state, checks):
        import json
        from unittest import mock
        calls = []

        def gh(*args):
            calls.append(args)
            if args[:2] == ('pr', 'list'):
                return json.dumps([{'headRefName': 'automation/atlas-directory-2026-11-09-1'}])
            if args[:2] == ('pr', 'view'):
                return json.dumps({'number': 1250, 'mergeStateStatus': merge_state, 'statusCheckRollup': checks,
                                   'author': {'is_bot': True, 'login': 'app/github-actions'}})
            return ''

        class Stop(Exception):
            pass

        def command(*args):
            raise Stop   # tras decidir sobre la PR pendiente, la regeneración no interesa aquí
        with mock.patch.object(mod.publication, 'gh', gh), mock.patch.object(mod, 'command', command):
            try:
                mod.refresh(publish=False)
            except Stop:
                pass
        return [c for c in calls if c[:2] == ('pr', 'close')]

    def test_a_red_check_closes_and_regenerates(self):
        self.assertTrue(self._refresh('BLOCKED', [{'name': 'check-links', 'conclusion': 'FAILURE', 'workflowName': 'Broken links'}]))

    def test_an_external_reviewer_in_red_keeps_the_batch(self):
        self.assertFalse(self._refresh('BLOCKED', [
            {'__typename': 'StatusContext', 'context': 'DeepSource: Python', 'state': 'FAILURE'},
            {'__typename': 'CheckRun', 'name': 'SonarCloud Code Analysis', 'conclusion': 'FAILURE', 'workflowName': ''}]))

    def test_a_failed_status_from_the_publisher_still_counts(self):
        self.assertTrue(self._refresh('BLOCKED', [
            {'__typename': 'StatusContext', 'context': 'public-artifact-contract', 'state': 'FAILURE'}]))

    def test_a_pr_still_running_is_kept(self):
        self.assertFalse(self._refresh('BLOCKED', [{'name': 'check-links', 'conclusion': None, 'status': 'IN_PROGRESS', 'workflowName': 'Broken links'}]))

    def test_behind_main_closes(self):
        self.assertTrue(self._refresh('BEHIND', []))


if __name__ == '__main__':
    unittest.main()
