"""El driver no entrega respuestas anteriores, parciales o generándose."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def test_service_pause_stops_without_another_request(self):
        control = Pause()
        control.remaining = lambda: 125
        with self.assertRaises(gemini_web.SinCupo) as caught:
            gemini_web.comprobar_pausa(control)
        self.assertEqual(caught.exception.segundos, 125)


if __name__ == '__main__':
    unittest.main()
