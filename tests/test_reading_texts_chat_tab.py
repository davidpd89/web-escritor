"""chat() anota su pestaña de ChatGPT como propia y la olvida al acabar, también si falla.

Sin ese registro, `close_if_idle` de otro proceso en el mismo Edge veía la pestaña como ajena y cerraba el navegador
a media respuesta (02/12: autores con TargetClosedError en bucle). No abre navegador: RRSS y Playwright van simulados.
"""
import contextlib
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_texts_chat_tab', ROOT / 'scripts/reading-texts.py')
texts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(texts)


class Login(Exception):
    pass


def fakes(log, login=False, recover=None):
    page = mock.MagicMock(url='https://chatgpt.com/g/proyecto')
    browser = mock.MagicMock(contexts=[mock.MagicMock(**{'new_page.return_value': page})])
    cc = types.SimpleNamespace(
        browser_target=lambda: (9261, 'chatgpt_browser'), PROJECT_URL='https://chatgpt.com/g/proyecto', SEND_BUTTON='button',
        _login_button_visible=lambda pg: login(), notify_login_needed=lambda t: None, ChatGPTLoginRequired=Login,
        assert_expected_project=lambda url: None, _wait_answer=lambda pg, minutes, label: ('{"ok": 1}', None),
        _close_dedicated_if_idle=lambda: log.append('close_if_idle'))
    bc = types.ModuleType('browser_common')
    bc.connect_cdp = lambda chromium, url: browser
    bc.sweep_orphans = lambda port: log.append(('sweep', port)) or 0
    bc.register_owned = lambda pg, port: log.append(('register', port)) or 'T1'
    bc.forget_owned = lambda target: log.append(('forget', target))
    al = types.ModuleType('action_ledger')
    al.browser_session = lambda **kw: contextlib.nullcontext()
    sync_api = types.ModuleType('playwright.sync_api')
    sync_api.sync_playwright = lambda: mock.MagicMock()
    ce = types.ModuleType('chatgpt_edge')
    ce.ensure_session = lambda port, force=False: log.append(('copia', port, force)) or (recover() if recover else False)
    modules = {'chatgpt_edge': ce, 'browser_common': bc, 'action_ledger': al, 'playwright': types.ModuleType('playwright'), 'playwright.sync_api': sync_api}
    return cc, modules


class ChatTabOwnershipTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(mock.patch.dict(os.environ, {'CHATGPT_PAUSA_DIR': tmp}))

    def run_chat(self, login=False, recover=None):
        log = []
        state = {'login': login}
        cc, modules = fakes(log, lambda: state['login'], recover and (lambda: recover(state)))
        with mock.patch.dict(sys.modules, modules), mock.patch.object(texts, 'rrss', return_value=cc), \
                mock.patch.object(texts, 'instant_power'):
            try:
                texts.chat('pregunta', 9261, 1, lambda answer, n: None)
            except Login:
                log.append('login')
        return log

    def test_tab_is_registered_before_use_and_forgotten_before_idle_close(self):
        log = self.run_chat()
        self.assertEqual(log, [('sweep', 9261), ('register', 9261), ('forget', 'T1'), 'close_if_idle'])

    def test_tab_is_forgotten_when_the_chat_fails(self):
        log = self.run_chat(login=True)
        self.assertEqual(log, [('sweep', 9261), ('register', 9261), ('copia', 9261, True), ('forget', 'T1'), 'close_if_idle', 'login'])

    def test_expired_session_is_copied_from_another_edge_and_the_chat_goes_on(self):
        # 03/12: sesión perdida al reiniciar el Edge; otro Edge vivo la tiene: se copia, se recarga y no se aparta el lote
        log = self.run_chat(login=True, recover=lambda state: state.update(login=False) or True)
        self.assertEqual(log, [('sweep', 9261), ('register', 9261), ('copia', 9261, True), ('forget', 'T1'), 'close_if_idle'])

    def test_unusual_activity_libera_pestana_y_no_pide_otro_turno(self):
        log = []
        cc, modules = fakes(log, lambda: False)
        cc._wait_answer = lambda *_: ("We've detected unusual activity from your device. Try again later.", None)
        follow = mock.Mock()
        with mock.patch.dict(sys.modules, modules), mock.patch.object(texts, 'rrss', return_value=cc), \
             mock.patch.object(texts, 'instant_power'), self.assertRaises(texts.chatgpt_pausa.ChatGPTUnusualActivity):
            texts.chat('pregunta', 0, 1, follow)
        follow.assert_not_called()
        self.assertEqual(log, [('sweep', 9261), ('register', 9261), ('forget', 'T1'), 'close_if_idle'])

    def test_timeout_con_aviso_visible_tambien_activa_pausa_larga(self):
        log = []
        cc, modules = fakes(log, lambda: False)
        page = modules['browser_common'].connect_cdp(None, '').contexts[0].new_page()
        page.is_closed.return_value = False

        def wait(*_):
            page.get_by_text.return_value.all.return_value = [mock.Mock(**{
                'is_visible.return_value': True,
                'inner_text.return_value': 'Unusual activity has been detected from your device.'})]
            raise RuntimeError('fin de plazo')

        cc._wait_answer = wait
        with mock.patch.dict(sys.modules, modules), mock.patch.object(texts, 'rrss', return_value=cc), \
             mock.patch.object(texts, 'instant_power'), self.assertRaises(texts.chatgpt_pausa.ChatGPTUnusualActivity):
            texts.chat('pregunta', 0, 1, lambda *_: None)
        self.assertEqual(log, [('sweep', 9261), ('register', 9261), ('forget', 'T1'), 'close_if_idle'])

    def test_texto_de_excepcion_sin_aviso_visible_no_activa_pausa(self):
        log = []
        cc, modules = fakes(log, lambda: False)
        page = modules['browser_common'].connect_cdp(None, '').contexts[0].new_page()
        page.is_closed.return_value = False
        cc._wait_answer = mock.Mock(side_effect=RuntimeError('Diagnostic: unusual activity has been detected'))
        with mock.patch.dict(sys.modules, modules), mock.patch.object(texts, 'rrss', return_value=cc), \
             mock.patch.object(texts, 'instant_power'), self.assertRaises(RuntimeError) as caught:
            texts.chat('pregunta', 0, 1, lambda *_: None)
        self.assertNotIsInstance(caught.exception, texts.chatgpt_pausa.ChatGPTUnusualActivity)
        self.assertEqual(texts.chatgpt_pausa.control().remaining(), 0)


class StuckBatchTest(unittest.TestCase):
    """02/12: el mismo lote agotó el plazo de 00:05 a 04:20 y ningún otro libro salió."""

    def test_a_batch_failing_twice_in_a_row_is_parked_and_the_next_one_goes(self):
        books = [{'id': f'b{i}'} for i in range(7)]
        streak, parked = {}, set()
        first = texts.next_batch(books, parked, 5)
        for _ in range(texts.STUCK_AFTER):
            self.assertEqual(texts.next_batch(books, parked, 5), first)
            streak = texts.note_failure([b['id'] for b in first], streak, parked)
        self.assertEqual([b['id'] for b in texts.next_batch(books, parked, 5)], ['b5', 'b6'])

    def test_failures_of_different_batches_do_not_add_up(self):
        streak, parked = {}, set()
        streak = texts.note_failure(['a'], streak, parked)
        streak = texts.note_failure(['b'], streak, parked)
        self.assertEqual(parked, set())

    def test_when_every_book_is_parked_they_are_retried(self):
        books = [{'id': 'a'}, {'id': 'b'}]
        self.assertEqual(texts.next_batch(books, {'a', 'b'}, 5), books)


class CatalogueRefreshTest(unittest.TestCase):
    """03/12: releer 49 MB tras cada lote, con la RAM llena, dejó el bucle 20 min en json.loads."""

    def test_catalogue_is_parsed_again_only_when_main_changes_it(self):
        calls, blob = [], {'id': 'a1'}

        def git(*args, capture=False, timeout=None):
            calls.append(args[0])
            if args[0] == 'fetch':
                self.assertEqual(timeout, texts.FETCH_TIMEOUT)  # 21/12: un fetch sin tope dejó el bucle colgado dos días
            if args[0] == 'rev-parse':
                return blob['id'] + chr(10)
            return None

        def from_git(root, ref, quitar=()):
            calls.append('show')
            return {'libros': [{'id': blob['id']}]}
        with mock.patch.object(texts, 'git', side_effect=git), \
                mock.patch.object(texts.catalogue_store, 'from_git', side_effect=from_git):
            data, seen = texts.refreshed_catalogue({'libros': []}, None)
            self.assertEqual((data['libros'][0]['id'], seen), ('a1', 'a1'))
            same, seen = texts.refreshed_catalogue(data, seen)
            self.assertIs(same, data)
            blob['id'] = 'b2'
            data, seen = texts.refreshed_catalogue(data, seen)
            self.assertEqual(seen, 'b2')
        self.assertEqual(calls.count('show'), 2)

    def test_las_altas_de_la_carga_en_camino_entran_si_main_no_ha_cambiado_de_catalogo(self):
        arbol = {'MAIN': 'viejo', 'BASE': 'viejo', 'RAMA': 'altas'}

        def git(*args, capture=False, timeout=None):
            if args[0] == 'for-each-ref':
                return 'RAMA' + chr(10)
            if args[0] == 'merge-base':
                return 'BASE' + chr(10)
            if args[0] == 'rev-parse':
                return arbol.get(args[1].split(':')[0], 'MAIN') + chr(10)
            return None
        with mock.patch.object(texts, 'git', side_effect=git):
            self.assertEqual(texts.catalogo_en_main(), ('RAMA', 'altas'))
            arbol['MAIN'] = 'otra carga'  # main cambió desde que salió la rama: manda main
            self.assertEqual(texts.catalogo_en_main(), ('MAIN', 'otra carga'))
            arbol['MAIN'] = 'altas'  # la carga ya entró
            self.assertEqual(texts.catalogo_en_main(), ('MAIN', 'altas'))

    def test_git_passes_timeout_to_subprocess(self):
        # Con tope pasa por proceso.run: al vencer cae el árbol entero, no queda el git.exe real huérfano.
        with mock.patch.object(texts.proceso, 'run') as run:
            texts.git('fetch', 'origin', timeout=7)
        self.assertEqual(run.call_args.kwargs['timeout'], 7)


if __name__ == '__main__':
    unittest.main()
