"""Microsoft 365 Copilot Chat (cuenta Business) por CDP en un navegador propio ya abierto (18/12/2026).

Mismo contrato que gemini_web: send(question, port, wait_min, follow_up) de reading-texts.converse.
Cada lote abre su pestaña en «Chat temporal»: Copilot no guarda esa conversación en el historial, así que no
queda nada que borrar al terminar. Work IQ (datos de la cuenta de trabajo: correo, archivos, reuniones) se apaga:
las fichas solo necesitan la web. Las pausas del servicio van en su propio directorio de control.
"""
import time

from chat_envio import enviar
from meta_control import Control, control_dir, retry_after

URL = 'https://copilot.cloud.microsoft/'
EDITOR = '[role="textbox"][contenteditable="true"], [role="textbox"][aria-label*="Copilot"]'
RESPONSE = '[data-testid="markdown-reply"]'
STOP = 'button[aria-label="Dejar de generar" i]:visible, button[aria-label*="Stop generating" i]:visible'
SEND = 'button[aria-label="Enviar" i]:visible, button[aria-label="Send" i]:visible'
TEMPORAL = 'button[aria-label="Chat temporal" i], button[aria-label="Temporary chat" i]'
WORK_IQ = 'button[role="switch"][aria-label="Work IQ"]'
LOGIN = 'login.microsoftonline.com'


class SinSesion(RuntimeError):
    segundos = 300


class SinCupo(RuntimeError):
    def __init__(self, seconds):
        super().__init__('Copilot web: pausa del servicio')
        self.segundos = seconds


def comprobar_pausa(control):
    remaining = control.remaining()
    if remaining:
        raise SinCupo(remaining)


def limpiar(text):
    # Copilot marca a veces la respuesta como «Borrador» encima del texto.
    text = text.strip()
    for prefix in ('Borrador\n', 'Draft\n', 'Copilot said:', 'Copilot dijo:'):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    return text


def respuesta(page):
    return page.locator(RESPONSE).evaluate_all('''nodes => ({
        n: nodes.length, text: nodes.length ? nodes[nodes.length - 1].innerText.trim() : ''
    })''')


def esperar(page, previous, deadline, control, clock=time.monotonic):
    text, stable_since = '', clock()
    while clock() < deadline:
        comprobar_pausa(control)
        current = respuesta(page)
        if current['n'] > previous and current['text']:
            if current['text'] != text:
                text, stable_since = current['text'], clock()
            if clock() - stable_since >= 6 and not page.locator(STOP).count():
                return limpiar(text)
        page.wait_for_timeout(1000)
    raise TimeoutError('Copilot no terminó la respuesta en el plazo del turno')


def preparar(page):
    """Work IQ apagado y chat temporal (sin historial). Ambos son botones de la portada del chat."""
    try:
        page.locator(TEMPORAL).first.wait_for(state='visible', timeout=30000)
    except Exception:  # sin el botón no se envía: lo decide la comprobación de abajo
        pass
    switch = page.locator(WORK_IQ)
    if switch.count() and switch.first.get_attribute('aria-checked') == 'true':
        switch.first.click()
        page.wait_for_timeout(500)
    temporal = page.locator(TEMPORAL)
    if not temporal.count():
        raise RuntimeError('Copilot sin botón de chat temporal: no se envía para no dejar historial')
    temporal.first.click()
    page.wait_for_timeout(1000)


def make_send(puerto):
    """Se conecta únicamente al puerto explícito. Nunca abre, cierra o recupera el navegador."""
    if not isinstance(puerto, int) or not 1 <= puerto <= 65535:
        raise ValueError('Se requiere un puerto CDP explícito válido')
    control = Control(puerto, root=control_dir() / 'copilot')
    lifecycle = Control(puerto)

    def send(question, _port, wait_min, follow_up):
        from playwright.sync_api import sync_playwright
        turn_seconds = max(120, wait_min * 60)
        timeout_ms = turn_seconds * 1000
        comprobar_pausa(control)
        with lifecycle.worker(), sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{puerto}', timeout=timeout_ms)
            page = browser.contexts[0].new_page()
            page.set_default_timeout(timeout_ms)
            try:
                def response_http(response):
                    from urllib.parse import urlparse
                    host = urlparse(response.url).hostname or ''
                    if response.status == 429 and (host.endswith('.microsoft') or host.endswith('.microsoft.com')
                                                   or host.endswith('.office.com')):
                        control.pause(retry_after(response.all_headers().get('retry-after')))
                page.on('response', response_http)
                page.goto(URL, wait_until='domcontentloaded', timeout=timeout_ms)
                comprobar_pausa(control)
                editor = page.locator(EDITOR).first
                try:
                    editor.wait_for(state='visible', timeout=min(timeout_ms, 90000))
                except Exception:
                    if LOGIN in page.url:
                        raise SinSesion('Copilot pide iniciar sesión') from None
                    raise
                preparar(page)
                editor = page.locator(EDITOR).first
                message, turn = question, 0
                while message:
                    comprobar_pausa(control)
                    previous = respuesta(page)['n']
                    editor.click()
                    # fill no dispara los eventos de entrada de este editor; insert_text sí (como pegar).
                    page.keyboard.insert_text(message)
                    comprobar_pausa(control)
                    enviar(page, editor, SEND, STOP)
                    answer = esperar(page, previous, time.monotonic() + turn_seconds, control)
                    turn += 1
                    message = follow_up(answer, turn)
            except Exception:
                comprobar_pausa(control)
                raise
            finally:
                try:
                    page.close()
                except Exception:  # CDP cerrado: conservar el error original y desconectar Playwright.
                    pass

    send.origen = 'copilot-web'
    return send
