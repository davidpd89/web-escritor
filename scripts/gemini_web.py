"""Gemini web por CDP en un navegador propio ya abierto; no gestiona ni reinicia Edge.

Contrato send(question, port, wait_min, follow_up) de reading-texts.converse.
Cada lote abre y cierra su pestaña. Las pausas de Gemini están separadas de Meta.
Sin sesión, Gemini sigue mostrando el editor (modo anónimo) y solo un botón «Iniciar sesión» lo delata: el
18/12 el carril pasó horas fallando con «no envió el mensaje» en vez de pedir la sesión.
"""
import re
import time

from chat_envio import abrir_pagina, cerrar, enviar, esperar_respuesta, ultima_respuesta
from meta_control import Control, control_dir

# Cargar la página tarda segundos: una navegación que no acaba en 90 s está colgada; no se espera el turno entero.
NAVEGAR_MS = 90000
# El editor corta en silencio lo que pase de 32.000 caracteres (medido 18/12/2026): el lote se ajusta antes.
MAX_CHARS = 31000
URL = 'https://gemini.google.com/app'
EDITOR = '[contenteditable="true"][role="textbox"]'
RESPONSE = 'model-response message-content'
STOP = 'button[aria-label*="Detener" i]:visible, button[aria-label*="Stop" i]:visible'
SEND = ('button.send-button:visible, button[aria-label="Enviar mensaje" i]:visible, '
        'button[aria-label="Send message" i]:visible')
ENTRAR = 'a:visible, button:visible'
ENTRAR_TEXTO = re.compile(r'^\s*(Iniciar sesión|Sign in)\s*$', re.I)


def sin_sesion(page):
    return bool(page.locator('a[href*="accounts.google.com/ServiceLogin"]:visible').count()
                or page.locator(ENTRAR).filter(has_text=ENTRAR_TEXTO).count())


# Recién abierto el Edge, Google renueva la sesión y la cabecera enseña «Iniciar sesión» unos segundos: el 25 y el 26/12
# el carril descansó una hora por eso y a la vuelta seguía con la misma sesión. Solo cuenta si aguanta las recargas.
CONFIRMAR_SESION_S = (5, 15, 30)


def confirmar_sesion(page, timeout_ms):
    """True si hay sesión; recarga y vuelve a mirar antes de darla por perdida."""
    for espera in CONFIRMAR_SESION_S:
        if not sin_sesion(page):
            return True
        page.wait_for_timeout(espera * 1000)
        page.goto(URL, wait_until='domcontentloaded', timeout=timeout_ms)
        page.locator(EDITOR).first.wait_for(state='visible', timeout=timeout_ms)
        page.wait_for_timeout(3000)
    return not sin_sesion(page)


class SinSesion(RuntimeError):
    segundos = 300


class SinCupo(RuntimeError):
    def __init__(self, seconds):
        super().__init__('Gemini web: pausa del servicio')
        self.segundos = seconds


# Un 429 con Retry-After de segundos es un tropiezo, no falta de cupo: se espera aquí y el lote sigue.
PAUSA_CORTA_S = 90


def comprobar_pausa(control, sleep=time.sleep):
    remaining = control.remaining()
    if remaining and remaining <= PAUSA_CORTA_S:
        sleep(remaining)
        remaining = control.remaining()
    if remaining:
        raise SinCupo(remaining)


def respuesta(page):
    return ultima_respuesta(page, RESPONSE)


def esperar(page, previous, deadline, control, clock=time.monotonic):
    return esperar_respuesta(page, lambda p: respuesta(p), STOP, previous, deadline,
                             lambda: comprobar_pausa(control), 'Gemini', clock)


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
            page = abrir_pagina(pw, puerto, timeout_ms, control, ('google.com',))
            try:
                page.goto(URL, wait_until='domcontentloaded', timeout=min(timeout_ms, NAVEGAR_MS))
                comprobar_pausa(control)
                editor = page.locator(EDITOR).first
                editor.wait_for(state='visible', timeout=min(timeout_ms, 90000))
                page.wait_for_timeout(1500)  # el botón de la cabecera llega después que el editor
                if not confirmar_sesion(page, min(timeout_ms, NAVEGAR_MS)):
                    raise SinSesion('Gemini sin sesión de Google: hay que iniciarla a mano en el Edge del carril')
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
                cerrar(page)

    send.origen = 'gemini-web'
    send.max_chars = MAX_CHARS
    return send
