"""Gemini sin sesión se reconoce por el botón «Iniciar sesión» de la cabecera (18/12/2026)."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import gemini_web


class Page:
    def __init__(self, botones=(), enlace=0):
        self.botones, self.enlace = botones, enlace

    def locator(self, selector):
        if 'ServiceLogin' in selector:
            return SimpleNamespace(count=lambda: self.enlace)
        assert selector == gemini_web.ENTRAR

        def filtrar(has_text):
            n = sum(1 for b in self.botones if has_text.search(b))
            return SimpleNamespace(count=lambda: n)
        return SimpleNamespace(filter=filtrar)


class SinSesionTest(unittest.TestCase):
    def test_header_sign_in_button_means_no_session(self):
        self.assertTrue(gemini_web.sin_sesion(Page(botones=['Descargar aplicación', ' Iniciar sesión '])))

    def test_old_service_login_link_still_counts(self):
        self.assertTrue(gemini_web.sin_sesion(Page(enlace=1)))

    def test_signed_in_header_is_a_session(self):
        self.assertFalse(gemini_web.sin_sesion(Page(botones=['Descargar aplicación', 'Nuevo chat'])))


if __name__ == '__main__':
    unittest.main()
