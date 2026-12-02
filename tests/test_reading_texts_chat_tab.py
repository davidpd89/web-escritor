"""chat() anota su pestaña de ChatGPT como propia y la olvida al acabar, también si falla.

Sin ese registro, `close_if_idle` de otro proceso en el mismo Edge veía la pestaña como ajena y cerraba el navegador
a media respuesta (02/12: autores con TargetClosedError en bucle). No abre navegador: RRSS y Playwright van simulados.
"""
import contextlib
import importlib.util
import sys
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


def fakes(log, login=False):
    page = mock.MagicMock(url='https://chatgpt.com/g/proyecto')
    browser = mock.MagicMock(contexts=[mock.MagicMock(**{'new_page.return_value': page})])
    cc = types.SimpleNamespace(
        browser_target=lambda: (9261, 'chatgpt_browser'), PROJECT_URL='https://chatgpt.com/g/proyecto', SEND_BUTTON='button',
        _login_button_visible=lambda pg: login, notify_login_needed=lambda t: None, ChatGPTLoginRequired=Login,
        assert_expected_project=lambda url: None, _wait_answer=lambda pg, minutes, label: ('{"ok": 1}', None),
        _close_dedicated_if_idle=lambda: log.append('close_if_idle'))
    bc = types.ModuleType('browser_common')
    bc.connect_cdp = lambda chromium, url: browser
    bc.register_owned = lambda pg, port: log.append(('register', port)) or 'T1'
    bc.forget_owned = lambda target: log.append(('forget', target))
    al = types.ModuleType('action_ledger')
    al.browser_session = lambda **kw: contextlib.nullcontext()
    sync_api = types.ModuleType('playwright.sync_api')
    sync_api.sync_playwright = lambda: mock.MagicMock()
    modules = {'browser_common': bc, 'action_ledger': al, 'playwright': types.ModuleType('playwright'), 'playwright.sync_api': sync_api}
    return cc, modules


class ChatTabOwnershipTest(unittest.TestCase):
    def run_chat(self, login=False):
        log = []
        cc, modules = fakes(log, login)
        with mock.patch.dict(sys.modules, modules), mock.patch.object(texts, 'rrss', return_value=cc), \
                mock.patch.object(texts, 'instant_power'):
            try:
                texts.chat('pregunta', 9261, 1, lambda answer, n: None)
            except Login:
                log.append('login')
        return log

    def test_tab_is_registered_before_use_and_forgotten_before_idle_close(self):
        log = self.run_chat()
        self.assertEqual(log, [('register', 9261), ('forget', 'T1'), 'close_if_idle'])

    def test_tab_is_forgotten_when_the_chat_fails(self):
        log = self.run_chat(login=True)
        self.assertEqual(log, [('register', 9261), ('forget', 'T1'), 'close_if_idle', 'login'])


if __name__ == '__main__':
    unittest.main()
