"""El driver no entrega respuestas anteriores, parciales o generándose."""
import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import gemini_web


class Page:
    def __init__(self):
        self.second = 0
        self.stopping_until = 0

    def wait_for_timeout(self, _ms):
        self.second += 1

    def locator(self, _selector):
        return self

    def count(self):
        return int(self.second < self.stopping_until)


class Pause:
    def remaining(self):
        return 0


class GeminiWebTests(unittest.TestCase):
    def test_driver_uses_configured_budget_for_connection_editor_and_response(self):
        for wait_min, timeout_ms in [(1, 120000), (20, 1200000)]:
            with self.subTest(wait_min=wait_min):
                control = Mock()
                control.remaining.return_value = 0
                lifecycle = Mock()
                lifecycle.worker.return_value = nullcontext()
                factory = MagicMock()
                pw = factory.__enter__.return_value
                browser = pw.chromium.connect_over_cdp.return_value
                page = Mock()
                browser.contexts = [Mock()]
                browser.contexts[0].new_page.return_value = page
                page.locator.return_value.count.return_value = 0
                page.locator.return_value.filter.return_value.count.return_value = 0
                fake_api = ModuleType('playwright.sync_api')
                fake_api.sync_playwright = lambda: factory
                fake_package = ModuleType('playwright')
                fake_package.sync_api = fake_api
                with patch.object(gemini_web, 'Control', side_effect=[control, lifecycle]), \
                     patch.dict(sys.modules, {'playwright': fake_package, 'playwright.sync_api': fake_api}), \
                     patch.object(gemini_web, 'respuesta', return_value={'n': 0, 'text': ''}), \
                     patch.object(gemini_web, 'esperar', return_value='respuesta') as response, \
                     patch.object(gemini_web, 'enviar') as sent, \
                     patch.object(gemini_web.time, 'monotonic', return_value=100), \
                     patch('chat_envio._leer', return_value=b'[]'):
                    send = gemini_web.make_send(9229)
                    send('consulta', 9229, wait_min, lambda answer, turn: None)
                pw.chromium.connect_over_cdp.assert_called_once_with(
                    'http://127.0.0.1:9229', timeout=min(timeout_ms, 60000))
                page.set_default_timeout.assert_called_once_with(min(timeout_ms, 60000))
                page.goto.assert_called_once_with(
                    gemini_web.URL, wait_until='domcontentloaded', timeout=min(timeout_ms, gemini_web.NAVEGAR_MS))
                page.locator.return_value.first.wait_for.assert_called_once_with(
                    state='visible', timeout=min(timeout_ms, 90000))
                response.assert_called_once_with(page, 0, 100 + timeout_ms / 1000, control)
                sent.assert_called_once_with(page, page.locator.return_value.first, gemini_web.SEND, gemini_web.STOP)
                page.close.assert_called_once()

    def test_waits_until_stream_finishes_and_response_is_stable(self):
        page = Page()
        page.stopping_until = 11
        def response(_page):
            return {'n': 2, 'text': 'parcial' if page.second < 3 else 'completa'}
        with patch.object(gemini_web, 'respuesta', side_effect=response):
            text = gemini_web.esperar(page, 1, 20, Pause(), clock=lambda: page.second)
        self.assertEqual(text, 'completa')
        self.assertEqual(page.second, 11)

    def test_never_returns_previous_message(self):
        page = Page()
        with patch.object(gemini_web, 'respuesta', return_value={'n': 1, 'text': 'anterior'}):
            with self.assertRaises(TimeoutError):
                gemini_web.esperar(page, 1, 15, Pause(), clock=lambda: page.second)

    def test_timeout_does_not_accept_partial_generation(self):
        page = Page()
        page.stopping_until = 100
        with patch.object(gemini_web, 'respuesta', return_value={'n': 1, 'text': 'incompleta'}):
            with self.assertRaises(TimeoutError):
                gemini_web.esperar(page, 0, 15, Pause(), clock=lambda: page.second)

    def test_generation_that_dies_without_text_is_not_waited_until_the_deadline(self):
        """26/12: Gemini se quedó en «Buscando en la Web», sin botón de detener, y el carril esperó 20 minutos."""
        page = Page()
        page.stopping_until = 30
        with patch.object(gemini_web, 'respuesta', return_value={'n': 1, 'text': ''}):
            with self.assertRaisesRegex(TimeoutError, 'dejó de generar'):
                gemini_web.esperar(page, 0, 1200, Pause(), clock=lambda: page.second)
        self.assertLess(page.second, 130)

    def test_search_longer_than_the_stop_limit_is_still_waited(self):
        page = Page()
        page.stopping_until = 300
        with patch.object(gemini_web, 'respuesta',
                          side_effect=lambda p: {'n': 1, 'text': 'lista' if page.second >= 320 else ''}):
            self.assertEqual(gemini_web.esperar(page, 0, 1200, Pause(), clock=lambda: page.second), 'lista')

    def test_service_pause_stops_without_another_request(self):
        control = Pause()
        control.remaining = lambda: 125
        with self.assertRaises(gemini_web.SinCupo) as caught:
            gemini_web.comprobar_pausa(control)
        self.assertEqual(caught.exception.segundos, 125)

    def test_short_service_pause_is_waited_out_without_dropping_the_batch(self):
        control = Pause()
        left = iter([20, 0])
        control.remaining = lambda: next(left)
        slept = []
        gemini_web.comprobar_pausa(control, sleep=slept.append)
        self.assertEqual(slept, [20])


if __name__ == '__main__':
    unittest.main()
