"""Copilot vuelve a entrar solo con la cuenta recordada tras reiniciar Edge (18/12/2026)."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import copilot_web


class Login:
    """Portada pública → login.microsoftonline (cuenta recordada, opcional «mantener sesión») → chat."""

    def __init__(self, url, pide_clave=False, mantener=False):
        self.url, self.pide_clave, self.mantener = url, pide_clave, mantener
        self.clicks = []

    def wait_for_timeout(self, _ms):
        pass

    def _loc(self, n, nombre, destino=None):
        page = self

        def click():
            page.clicks.append(nombre)
            if nombre == 'cuenta' and page.mantener:
                page.mantener, page.estado_mantener = False, True
                return
            if destino:
                page.url = destino
        first = SimpleNamespace(click=click)
        loc = SimpleNamespace(count=lambda: n, first=first)
        loc.filter = lambda has_text=None: loc
        return loc

    def locator(self, selector):
        login = copilot_web.LOGIN in self.url
        if selector == copilot_web.ENTRAR:
            return self._loc(0 if login else 1, 'entrar', 'https://' + copilot_web.LOGIN + '/authorize')
        if selector == copilot_web.EDITOR:
            return self._loc(0 if login or 'portada' in self.url else 1, 'editor')
        if selector == copilot_web.CLAVE:
            return self._loc(1 if login and self.pide_clave else 0, 'clave')
        if selector == copilot_web.MANTENER:
            return self._loc(1 if login and getattr(self, 'estado_mantener', False) else 0, 'mantener',
                             'https://copilot.cloud.microsoft/home')
        if selector == copilot_web.CUENTA:
            return self._loc(1 if login and not self.pide_clave else 0, 'cuenta', 'https://copilot.cloud.microsoft/home')
        raise AssertionError(selector)


class Reloj:
    def __init__(self):
        self.t = 0

    def __call__(self):
        self.t += 1
        return self.t


class IniciarSesionTest(unittest.TestCase):
    def test_public_landing_signs_in_with_the_remembered_account(self):
        page = Login('https://copilot.cloud.microsoft/es-es/portada')
        self.assertTrue(copilot_web.iniciar_sesion(page, 30000, Reloj()))
        self.assertEqual(page.clicks, ['entrar', 'cuenta'])

    def test_stay_signed_in_prompt_is_accepted(self):
        page = Login('https://' + copilot_web.LOGIN + '/authorize', mantener=True)
        self.assertTrue(copilot_web.iniciar_sesion(page, 30000, Reloj()))
        self.assertEqual(page.clicks, ['cuenta', 'mantener'])

    def test_password_prompt_asks_for_a_manual_sign_in(self):
        page = Login('https://' + copilot_web.LOGIN + '/authorize', pide_clave=True)
        with self.assertRaisesRegex(copilot_web.SinSesion, 'contraseña'):
            copilot_web.iniciar_sesion(page, 30000, Reloj())

    def test_unknown_page_is_not_a_sign_in_problem(self):
        page = Login('https://copilot.cloud.microsoft/error')
        page.locator = lambda _s: SimpleNamespace(count=lambda: 0, filter=lambda has_text=None: SimpleNamespace(count=lambda: 0))
        self.assertFalse(copilot_web.iniciar_sesion(page, 30000, Reloj()))

    def test_sign_in_text_matches_only_the_button(self):
        self.assertTrue(copilot_web.ENTRAR_TEXTO.search(' Iniciar sesión '))
        self.assertFalse(copilot_web.ENTRAR_TEXTO.search('Iniciar sesión con otra cuenta'))


if __name__ == '__main__':
    unittest.main()
