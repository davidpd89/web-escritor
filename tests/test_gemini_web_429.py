"""Un 429 observado durante una llamada CDP debe impedir el siguiente envío."""
from contextlib import nullcontext
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import gemini_web


class Page:
    def __init__(self, event):
        self.event = event
        self.callback = None
        self.pressed = []
        self.closed = False

    def on(self, _event, callback):
        self.callback = callback

    def set_default_timeout(self, _ms):
        pass

    def limit(self):
        self.callback(SimpleNamespace(status=429, url='https://gemini.google.com/backend',
                                      all_headers=lambda: {'retry-after': '300'}))

    def goto(self, _url, **_kwargs):
        if self.event.startswith('goto-429'):
            self.limit()
        if self.event == 'goto-429-error':
            raise TimeoutError('navigation timeout')

    def locator(self, selector):
        if 'ServiceLogin' in selector:
            return SimpleNamespace(count=lambda: 0)
        return self

    @property
    def first(self):
        return self

    def filter(self, **_kwargs):  # botón «Iniciar sesión» de la cabecera: con sesión
        return SimpleNamespace(count=lambda: 0)

    def wait_for_timeout(self, _ms):
        pass

    def wait_for(self, **_kwargs):
        if self.event in ('goto-429-editor-missing', 'plain-timeout'):
            raise TimeoutError('editor timeout')

    def fill(self, _message):
        if self.event.startswith('fill-429'):
            self.limit()
        if self.event == 'fill-429-error':
            raise TimeoutError('fill timeout')

    def press(self, key):
        self.pressed.append(key)

    def close(self):
        self.closed = True


class Gemini429(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = mock.patch.dict(os.environ, {'META_CONTROL_DIR': self.temp.name})
        env.start()
        self.addCleanup(env.stop)

    def send(self, page):
        browser = SimpleNamespace(contexts=[SimpleNamespace(new_page=lambda: page)])
        pw = SimpleNamespace(chromium=SimpleNamespace(connect_over_cdp=lambda *a, **k: browser))
        fake = SimpleNamespace(sync_playwright=lambda: nullcontext(pw))
        with mock.patch.dict(sys.modules, {'playwright.sync_api': fake}), \
             mock.patch.object(gemini_web, 'respuesta', return_value={'n': 0, 'text': ''}):
            gemini_web.make_send(9229)('pregunta', 9229, 3, lambda _answer, _turn: None)

    def assert_pause(self, event):
        page = Page(event)
        with self.assertRaises(gemini_web.SinCupo) as caught:
            self.send(page)
        self.assertGreater(caught.exception.segundos, 295)
        self.assertLessEqual(caught.exception.segundos, 300)
        self.assertEqual(page.pressed, [])
        self.assertTrue(page.closed)

    def test_429_navigation_without_editor_is_service_pause(self):
        self.assert_pause('goto-429-editor-missing')

    def test_429_navigation_error_is_service_pause(self):
        self.assert_pause('goto-429-error')

    def test_429_during_fill_prevents_enter(self):
        self.assert_pause('fill-429')

    def test_429_during_failed_fill_is_service_pause(self):
        self.assert_pause('fill-429-error')

    def test_plain_timeout_keeps_original_error_and_closes_page(self):
        page = Page('plain-timeout')
        with self.assertRaisesRegex(TimeoutError, 'editor timeout'):
            self.send(page)
        self.assertEqual(page.pressed, [])
        self.assertTrue(page.closed)


if __name__ == '__main__':
    unittest.main()
