"""Gemini web por CDP en un navegador propio ya abierto; no gestiona ni reinicia Edge.

Contrato send(question, port, wait_min, follow_up) de reading-texts.converse.
Cada lote abre y cierra su pestaña. Las pausas de Gemini están separadas de Meta.
"""
import time

from chat_envio import enviar
from meta_control import Control, control_dir, retry_after

URL = 'https://gemini.google.com/app'
EDITOR = '[contenteditable="true"][role="textbox"]'
RESPONSE = 'model-response message-content'
STOP = 'button[aria-label*="Detener" i]:visible, button[aria-label*="Stop" i]:visible'
SEND = ('button.send-button:visible, button[aria-label="Enviar mensaje" i]:visible, '
        'button[aria-label="Send message" i]:visible')


class SinSesion(RuntimeError):
    segundos = 300


class SinCupo(RuntimeError):
    def __init__(self, seconds):
        super().__init__('Gemini web: pausa del servicio')
        self.segundos = seconds


def comprobar_pausa(control):
    remaining = control.remaining()
    if remaining:
        raise SinCupo(remaining)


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
                return text
        page.wait_for_timeout(1000)
    raise TimeoutError('Gemini no terminó la respuesta en el plazo del turno')


def make_send(puerto):
    """Se conecta únicamente al puerto explícito. Nunca abre, cierra o recupera el navegador."""
    if not isinstance(puerto, int) or not 1 <= puerto <= 65535:
        raise ValueError('Se requiere un puerto CDP explícito válido')
    control = Control(puerto, root=control_dir() / 'gemini')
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
                    # Recursos ajenos a Gemini no pueden pausar el proveedor.
                    from urllib.parse import urlparse
                    host = urlparse(response.url).hostname or ''
                    if response.status == 429 and (host == 'google.com' or host.endswith('.google.com')):
                        control.pause(retry_after(response.all_headers().get('retry-after')))
                page.on('response', response_http)
                page.goto(URL, wait_until='domcontentloaded', timeout=timeout_ms)
                comprobar_pausa(control)
                if page.locator('a[href*="accounts.google.com/ServiceLogin"]:visible').count():
                    raise SinSesion('Gemini pide iniciar sesión')
                editor = page.locator(EDITOR).first
                editor.wait_for(state='visible')
                message, turn = question, 0
                while message:
                    comprobar_pausa(control)
                    previous = respuesta(page)['n']
                    editor.fill(message)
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

    send.origen = 'gemini-web'
    return send
