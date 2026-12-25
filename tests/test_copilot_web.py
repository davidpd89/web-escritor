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
        # En pantalla solo quedan las 3 últimas; el orden de llegada (chat_envio.RESPUESTAS_JS) sigue subiendo.
        return SimpleNamespace(count=lambda: min(3, self.preguntas),
                               evaluate_all=lambda _js: {'n': self.preguntas, 'text': ''})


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

    def test_a_long_chat_that_only_shows_the_last_questions_still_counts_the_new_one(self):
        page = Chat()
        with mock.patch.object(copilot_web, 'enviar', self.enviar):
            for _ in range(6):
                self.assertEqual(copilot_web.mandar(page, Editor(page), 'otro lote', espera_ms=1000), 0)
        self.assertEqual(len(page.enviados), 6)  # cada mensaje, una sola vez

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


class PingIdTest(unittest.TestCase):
    """19/12: el PingID que David mete tarde tiene que servir: misma pestaña, aviso una vez y espera larga."""

    def test_verification_host_is_detected_outside_microsoft(self):
        self.assertTrue(copilot_web.en_verificacion('https://authenticator.pingone.eu/x'))
        self.assertTrue(copilot_web.en_verificacion('https://sso.empresa.example/idp'))
        self.assertFalse(copilot_web.en_verificacion('https://copilot.cloud.microsoft/home'))
        self.assertFalse(copilot_web.en_verificacion('https://' + copilot_web.LOGIN + '/authorize'))
        self.assertFalse(copilot_web.en_verificacion('about:blank'))

    def test_waits_past_the_old_four_minutes_and_warns_once(self):
        reloj = [0.0]
        avisos = []

        class Pagina:
            @property
            def url(self):
                return ('https://copilot.cloud.microsoft/home' if reloj[0] >= 600
                        else 'https://authenticator.pingone.eu/verify')

            def wait_for_timeout(self, ms):
                reloj[0] += ms / 1000

            def locator(self, sel):
                n = 1 if sel == copilot_web.EDITOR and reloj[0] >= 600 else 0
                return SimpleNamespace(count=lambda: n, filter=lambda **_k: SimpleNamespace(count=lambda: 0))

        with mock.patch('builtins.print') as salida:
            self.assertTrue(copilot_web.iniciar_sesion(Pagina(), 240000, clock=lambda: reloj[0],
                                                       aviso=lambda: avisos.append(reloj[0])))
        self.assertEqual(len(avisos), 1)
        latidos = [c for c in salida.call_args_list if 'sigue esperando' in str(c)]
        self.assertGreaterEqual(len(latidos), 2)  # el lanzador no lo da por colgado

    def test_gives_up_after_the_verification_window(self):
        reloj = [0.0]

        class Pagina:
            url = 'https://authenticator.pingone.eu/verify'

            def wait_for_timeout(self, ms):
                reloj[0] += ms / 1000

            def locator(self, _sel):
                return SimpleNamespace(count=lambda: 0)

        with mock.patch('builtins.print'), self.assertRaises(copilot_web.SinSesion):
            copilot_web.iniciar_sesion(Pagina(), 240000, clock=lambda: reloj[0], aviso=lambda: None)
        self.assertLess(reloj[0], copilot_web.PINGID_ESPERA_S + 60)

    def test_warning_uses_the_requested_title(self):
        with mock.patch('meta_web.avisar_login', return_value=True) as avisar:
            self.assertTrue(copilot_web.avisar_pingid(9264))
        self.assertEqual(avisar.call_args.kwargs['titulo'], 'PING ID pc personal')
        self.assertIn('9264', avisar.call_args.kwargs['texto'])


class PaginaChat:
    def __init__(self, url='about:blank'):
        self.url, self.cerrada, self.gotos = url, False, []

    def is_closed(self):
        return self.cerrada

    def goto(self, url, **_k):
        self.gotos.append(url)
        self.url = url

    def locator(self, _sel):
        n = 0 if copilot_web.en_verificacion(self.url) or self.url == 'about:blank' else 1
        return SimpleNamespace(count=lambda: n, first=SimpleNamespace(wait_for=lambda **_k: None))

    def set_default_timeout(self, _ms):
        pass

    def on(self, *_a):
        pass


class Navegador:
    def __init__(self, paginas=()):
        self.nuevas = []
        self.paginas = list(paginas)
        self.contexts = [SimpleNamespace(pages=self.paginas, new_page=self._nueva)]

    def _nueva(self):
        p = PaginaChat()
        self.nuevas.append(p)
        self.paginas.append(p)
        return p

    def is_connected(self):
        return True


class MismoChatTest(unittest.TestCase):
    """19/12 (David): varios lotes en el mismo chat; chat nuevo solo al llenarse o tras un error."""

    def montar(self, navegador, esperar=None):
        import contextlib
        control = mock.MagicMock()
        control.remaining.return_value = 0
        control.worker.return_value = contextlib.nullcontext()
        pw = mock.MagicMock()
        fake = SimpleNamespace(sync_playwright=lambda: SimpleNamespace(start=lambda: pw))
        self.preparados = []
        pila = contextlib.ExitStack()
        self.addCleanup(pila.close)
        pila.enter_context(mock.patch.dict(sys.modules, {'playwright.sync_api': fake}))
        pila.enter_context(mock.patch.object(copilot_web, 'Control', return_value=control))
        pila.enter_context(mock.patch.object(copilot_web, 'control_dir', return_value=Path('.')))
        pila.enter_context(mock.patch.object(copilot_web, 'conectar', return_value=navegador))
        pila.enter_context(mock.patch.object(copilot_web, 'en_chat', return_value=True))
        pila.enter_context(mock.patch.object(copilot_web, 'preparar', lambda p: self.preparados.append(p)))
        pila.enter_context(mock.patch.object(copilot_web, 'respuesta', return_value={'n': 0}))
        pila.enter_context(mock.patch.object(copilot_web, 'mandar'))
        pila.enter_context(mock.patch.object(copilot_web, 'espaciar'))
        self.control = control
        pila.enter_context(mock.patch.object(copilot_web, 'esperar', esperar or (lambda *a, **k: 'ok')))
        return copilot_web.make_send(9264, aviso=lambda: None)

    @staticmethod
    def un_turno(_answer, _turn):
        return None

    def test_consecutive_batches_share_tab_and_chat(self):
        nav = Navegador()
        send = self.montar(nav)
        for _ in range(4):
            send('lote', 9264, 5, self.un_turno)
        self.assertEqual(len(nav.nuevas), 1)
        self.assertEqual(len(nav.nuevas[0].gotos), 1)
        self.assertEqual(len(self.preparados), 1)

    def test_new_chat_when_the_turn_budget_runs_out(self):
        nav = Navegador()
        send = self.montar(nav)
        with mock.patch.object(copilot_web, 'MAX_TURNOS_CHAT', 6):
            for _ in range(3):
                send('lote', 9264, 5, lambda a, t: 'corrige' if t < 2 else None)  # 2 turnos por lote
        self.assertEqual(len(nav.nuevas), 1)  # misma pestaña
        self.assertEqual(len(self.preparados), 2)  # 2 + 4 > 6 al tercer lote

    def test_failed_batch_starts_a_new_chat_in_the_same_tab(self):
        nav = Navegador()
        fallos = [RuntimeError('lleno'), 'ok', 'ok']
        def esperar(*_a, **_k):
            r = fallos.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        send = self.montar(nav, esperar)
        with self.assertRaises(RuntimeError):
            send('lote', 9264, 5, self.un_turno)
        send('lote', 9264, 5, self.un_turno)
        send('lote', 9264, 5, self.un_turno)
        self.assertEqual(len(nav.nuevas), 1)
        self.assertEqual(len(self.preparados), 2)

    def test_pending_pingid_tab_is_adopted_without_navigating(self):
        pagina = PaginaChat('https://authenticator.pingone.eu/verify')
        nav = Navegador([pagina])
        send = self.montar(nav)

        def iniciar(page, *_a, **_k):
            page.url = 'https://copilot.cloud.microsoft/home'  # David mete el PingID
            return True
        with mock.patch.object(copilot_web, 'en_chat', return_value=False), \
             mock.patch.object(copilot_web, 'iniciar_sesion', iniciar):
            send('lote', 9264, 5, self.un_turno)
        self.assertEqual(nav.nuevas, [])
        self.assertEqual(pagina.gotos, [])

if __name__ == '__main__':
    unittest.main()


class LimiteSolicitudesTest(MismoChatTest):
    """19/12: «No podemos responder temporalmente a este volumen de solicitudes» pausa a los dos carriles."""

    def test_throttle_notice_pauses_both_lanes_with_growing_wait(self):
        nav = Navegador()
        send = self.montar(nav, lambda *a, **k: (_ for _ in ()).throw(TimeoutError('turno')))
        avisos = iter([0, 1, 1, 2])  # antes de mandar / tras el turno, en dos lotes
        with mock.patch.object(copilot_web, 'avisos_limite', lambda _p: next(avisos)):
            with self.assertRaises(copilot_web.SinCupo) as primero:
                send('lote', 9264, 5, self.un_turno)
            with self.assertRaises(copilot_web.SinCupo) as segundo:
                send('lote', 9264, 5, self.un_turno)
        self.assertEqual(primero.exception.segundos, 5 * 60)
        self.assertEqual(segundo.exception.segundos, copilot_web.TRAMO_PAUSA_S)
        self.assertEqual([c.args[0] for c in self.control.pause.call_args_list], [300, 900])

    def test_old_notice_in_the_same_chat_does_not_pause_again(self):
        nav = Navegador()
        send = self.montar(nav)
        with mock.patch.object(copilot_web, 'avisos_limite', lambda _p: 1):
            send('lote', 9264, 5, self.un_turno)
        self.control.pause.assert_not_called()

    def test_waits_grow_and_stop_at_the_longest(self):
        self.assertEqual(copilot_web.espera_limite(99), max(copilot_web.LIMITE_ESPERAS_S))
        self.assertEqual(list(copilot_web.LIMITE_ESPERAS_S), sorted(copilot_web.LIMITE_ESPERAS_S))

    def test_a_long_pause_is_served_in_slices_under_the_supervisor_hang_window(self):
        control = mock.Mock()
        control.remaining.return_value = 3600
        with self.assertRaises(copilot_web.SinCupo) as ctx:
            copilot_web.comprobar_pausa(control, sleep=lambda _s: None)
        self.assertLessEqual(ctx.exception.segundos, copilot_web.TRAMO_PAUSA_S)
        self.assertLess(copilot_web.TRAMO_PAUSA_S, 15 * 60)

    def test_notice_text_is_recognised(self):
        self.assertTrue(copilot_web.LIMITE.search('No podemos responder temporalmente a este volumen de solicitudes.'))


class EspaciarTest(unittest.TestCase):
    def test_second_lane_waits_for_the_gap(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            control = SimpleNamespace(root=Path(d))
            esperas, ahora = [], [1000.0]
            copilot_web.espaciar(control, sleep=esperas.append, clock=lambda: ahora[0])
            ahora[0] += 10
            copilot_web.espaciar(control, sleep=esperas.append, clock=lambda: ahora[0])
        self.assertEqual(esperas, [copilot_web.ESPACIO_ENVIOS_S - 10])
