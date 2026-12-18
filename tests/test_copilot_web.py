"""Copilot vuelve a entrar solo con la cuenta recordada tras reiniciar Edge (18/12/2026)."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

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

        def click(timeout=None):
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


class Chat:
    """Editor y conversación de Copilot: `pierde` envíos se quedan sin llegar a la conversación."""

    def __init__(self, pierde=0):
        self.pierde, self.texto, self.preguntas, self.enviados = pierde, '', 0, []
        self.keyboard = SimpleNamespace(insert_text=self._insertar, press=self._tecla)

    def _insertar(self, texto):
        self.texto += texto

    def _tecla(self, tecla):
        if tecla == 'Delete':
            self.texto = ''

    def wait_for_timeout(self, _ms):
        pass

    def locator(self, selector):
        assert selector == copilot_web.PREGUNTA, selector
        return SimpleNamespace(count=lambda: self.preguntas)


class Editor:
    def __init__(self, chat):
        self.chat = chat

    def click(self):
        pass

    def inner_text(self, timeout=None):
        return self.chat.texto


class MandarTest(unittest.TestCase):
    def enviar(self, page, *_a):
        page.enviados.append(page.texto)
        page.texto = ''  # el editor se vacía siempre, llegue o no el mensaje
        if page.pierde:
            page.pierde -= 1
        else:
            page.preguntas += 1

    def test_a_lost_message_is_written_and_sent_again(self):
        page = Chat(pierde=1)
        with mock.patch.object(copilot_web, 'enviar', self.enviar):
            self.assertEqual(copilot_web.mandar(page, Editor(page), 'corrige', espera_ms=1000), 1)
        self.assertEqual(page.enviados, ['corrige', 'corrige'])
        self.assertEqual(page.preguntas, 1)

    def test_a_message_that_never_arrives_fails_instead_of_waiting_for_an_answer(self):
        page = Chat(pierde=9)
        with mock.patch.object(copilot_web, 'enviar', self.enviar):
            with self.assertRaisesRegex(RuntimeError, 'no recibió el mensaje'):
                copilot_web.mandar(page, Editor(page), 'corrige', espera_ms=1000)
        self.assertEqual(len(page.enviados), 3)



class ClicSinBloqueoTest(unittest.TestCase):
    def test_login_click_that_never_lands_is_retried_not_waited_twenty_minutes(self):
        intentos = []

        class Pegajoso:
            def click(self, timeout=None):
                intentos.append(timeout)
                raise TimeoutError('Locator.click: Timeout')

        copilot_web.clic(Pegajoso())
        copilot_web.clic(Pegajoso())
        self.assertEqual(intentos, [copilot_web.CLIC_MS] * 2)
        self.assertLessEqual(copilot_web.CLIC_MS, 10000)


class CuentaSinRepetirTest(unittest.TestCase):
    def test_account_tile_is_not_reclicked_while_the_company_verification_runs(self):
        reloj = [0.0]
        clics = []

        class Loc:
            def __init__(self, n):
                self.n = n
                self.first = self

            def count(self):
                return self.n

            def filter(self, **_k):
                return Loc(1)

            def click(self, timeout=None):
                clics.append(reloj[0])

        class Pagina:
            url = 'https://' + copilot_web.LOGIN + '/x'

            def wait_for_timeout(self, ms):
                reloj[0] += ms / 1000

            def locator(self, _sel):
                return Loc(0)

        with self.assertRaises(copilot_web.SinSesion):
            copilot_web.iniciar_sesion(Pagina(), 100000, clock=lambda: reloj[0])
        self.assertEqual(len(clics), 3)  # a los 1, 46 y 91 s, no uno por segundo

if __name__ == '__main__':
    unittest.main()
