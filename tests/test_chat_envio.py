"""Envío comprobado: si Enter no envía se pulsa el botón; si nada envía, falla en el momento (18/12/2026)."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import chat_envio
import copilot_web


class Editor:
    def __init__(self, enter_sends, button_sends):
        self.text = 'mensaje largo'
        self.enter_sends, self.button_sends, self.pressed = enter_sends, button_sends, 0

    def press(self, _key):
        self.pressed += 1
        if self.enter_sends:
            self.text = ''

    def inner_text(self, timeout=None):
        return self.text


class Page:
    def __init__(self, editor):
        self.editor, self.clicks = editor, 0

    def locator(self, selector):
        page = self
        if selector == 'STOP':
            return SimpleNamespace(count=lambda: 0)

        def click(timeout=None):
            page.clicks += 1
            if page.editor.button_sends:
                page.editor.text = ''
        return SimpleNamespace(count=lambda: 1, last=SimpleNamespace(click=click))

    def wait_for_timeout(self, _ms):
        pass


class PageWithDialog(Page):
    """Un aviso tapa el editor: ni Enter ni el botón envían hasta que Escape lo cierra."""
    def __init__(self, editor):
        super().__init__(editor)
        self.dialog, self.escapes, self.shot = True, 0, None
        self.keyboard = SimpleNamespace(press=self.press_key)

    def press_key(self, key):
        if key == 'Escape':
            self.escapes += 1
            self.dialog = False
            self.editor.button_sends = True

    def evaluate(self, _js):
        return 'Novedades de Gemini' if self.dialog else ''

    def screenshot(self, path):
        self.shot = path


class ChatEnvioTests(unittest.TestCase):
    def test_enter_that_sends_needs_no_button(self):
        page = Page(Editor(enter_sends=True, button_sends=True))
        self.assertEqual(chat_envio.enviar(page, page.editor, 'SEND', 'STOP'), 0)
        self.assertEqual(page.clicks, 0)

    def test_lost_enter_is_recovered_with_send_button(self):
        page = Page(Editor(enter_sends=False, button_sends=True))
        self.assertEqual(chat_envio.enviar(page, page.editor, 'SEND', 'STOP'), 1)
        self.assertEqual(page.clicks, 1)

    def test_message_that_never_leaves_fails_now_instead_of_waiting(self):
        page = Page(Editor(enter_sends=False, button_sends=False))
        with self.assertRaises(RuntimeError):
            chat_envio.enviar(page, page.editor, 'SEND', 'STOP', espera_ms=500)
        self.assertEqual(page.clicks, 3)


    def test_dialog_over_the_editor_is_closed_with_escape_and_then_sends(self):
        page = PageWithDialog(Editor(enter_sends=False, button_sends=False))
        self.assertEqual(chat_envio.enviar(page, page.editor, 'SEND', 'STOP', espera_ms=500), 1)
        self.assertEqual(page.escapes, 1)

    def test_failure_reports_visible_dialogs_and_screenshot(self):
        page = PageWithDialog(Editor(enter_sends=False, button_sends=False))
        page.keyboard = SimpleNamespace(press=lambda _key: None)
        with self.assertRaises(RuntimeError) as error:
            chat_envio.enviar(page, page.editor, 'SEND', 'STOP', espera_ms=500)
        self.assertIn('Novedades de Gemini', str(error.exception))
        self.assertIn(page.shot, str(error.exception))


class CopilotTests(unittest.TestCase):
    def test_draft_and_heading_labels_are_removed(self):
        self.assertEqual(copilot_web.limpiar('Borrador\n{"fichas": []}'), '{"fichas": []}')
        self.assertEqual(copilot_web.limpiar('Copilot said:\n\nhola'), 'hola')

    def test_without_temporary_chat_nothing_is_sent(self):
        page = SimpleNamespace(locator=lambda _s: SimpleNamespace(
            count=lambda: 0, first=SimpleNamespace(wait_for=lambda **_k: None)), wait_for_timeout=lambda _ms: None)
        with self.assertRaises(RuntimeError):
            copilot_web.preparar(page)

    def test_only_the_service_own_429_pauses(self):
        dominios = ('cloud.microsoft', 'microsoft.com', 'office.com')
        self.assertTrue(chat_envio.es_del_servicio('copilot.cloud.microsoft', dominios))
        self.assertTrue(chat_envio.es_del_servicio('microsoft.com', dominios))
        self.assertFalse(chat_envio.es_del_servicio('evilmicrosoft.com', dominios))
        self.assertFalse(chat_envio.es_del_servicio('cdn.example.net', dominios))

    def test_port_is_required(self):
        with self.assertRaises(ValueError):
            copilot_web.make_send(None)


if __name__ == '__main__':
    unittest.main()
