"""Envío comprobado y espera de respuesta en los chats web por CDP (Gemini, Copilot).

Enter no siempre envía: con un texto largo recién pegado el editor aún no lo ha procesado y la tecla se pierde.
El turno se quedaba esperando una respuesta que nunca llegaba hasta que alguien pulsaba el botón a mano (18/12/2026).
Aquí el envío solo se da por hecho cuando el editor queda vacío o aparece el botón de detener; si no, se pulsa el
botón de enviar y se vuelve a comprobar. Si tampoco sale, el turno falla en el momento, no al final del plazo.

Con el arreglo anterior Gemini siguió fallando de noche en el primer turno, pero en pruebas manuales enviaba bien.
Un aviso o diálogo de la web encima del editor explicaría las dos cosas. Por eso, entre intentos, se pulsa Escape
para cerrar cualquier capa, y si aun así no sale el error lleva el texto de los diálogos visibles y una captura.
"""
import os
import tempfile
import time
from urllib.parse import urlparse

from meta_control import retry_after

RESPUESTAS_JS = '''nodes => ({
    n: nodes.length, text: nodes.length ? nodes[nodes.length - 1].innerText.trim() : ''
})'''


def editor_vacio(editor):
    try:
        return not (editor.inner_text(timeout=2000) or '').strip()
    except Exception:  # editor sustituido al enviar: se comprueba en la siguiente vuelta
        return False


DIALOGOS_JS = '''() => [...document.querySelectorAll('[role=dialog], [role=alertdialog], .cdk-overlay-pane, [role=alert]')]
    .filter(n => n.offsetParent !== null).map(n => n.innerText.trim().slice(0, 200)).filter(Boolean).join(' | ')'''


def cerrar_capas(page):
    """Escape cierra avisos y menús que tapan el editor; el texto escrito no se pierde."""
    try:
        page.keyboard.press('Escape')
    except Exception:  # página sin teclado (pruebas) o cerrándose
        pass


def diagnostico(page):
    """Diálogos visibles y captura, para saber qué impidió enviar."""
    partes = []
    try:
        dialogos = page.evaluate(DIALOGOS_JS)
        if dialogos:
            partes.append(f'diálogos: {dialogos}')
    except Exception:
        pass
    try:
        ruta = os.path.join(tempfile.gettempdir(), f'chat-sin-enviar-{time.strftime("%Y%m%d-%H%M%S")}.png')
        page.screenshot(path=ruta)
        partes.append(f'captura: {ruta}')
    except Exception:
        pass
    return ('; ' + '; '.join(partes)) if partes else ''


def enviar(page, editor, boton, stop, intentos=3, espera_ms=4000):
    """Devuelve cuántos reintentos hicieron falta (0 = bastó Enter)."""
    editor.press('Enter')
    for intento in range(intentos):
        for _ in range(max(1, espera_ms // 500)):
            if editor_vacio(editor) or page.locator(stop).count():
                return intento
            page.wait_for_timeout(500)
        cerrar_capas(page)
        send = page.locator(boton)
        if send.count():
            try:
                send.last.click(timeout=5000)
            except Exception:  # botón aún deshabilitado: otra vuelta con Enter
                editor.press('Enter')
        else:
            editor.press('Enter')
    if editor_vacio(editor) or page.locator(stop).count():
        return intentos
    raise RuntimeError('El chat no envió el mensaje (ni con Enter ni con el botón de enviar)' + diagnostico(page))


def ultima_respuesta(page, selector):
    """Cuántas respuestas hay en la página y el texto de la última."""
    return page.locator(selector).evaluate_all(RESPUESTAS_JS)


def esperar_respuesta(page, leer, stop, previous, deadline, comprobar, nombre, clock=time.monotonic):
    """Texto de la respuesta nueva cuando deja de crecer 6 s y ya no está el botón de detener."""
    text, stable_since = '', clock()
    while clock() < deadline:
        comprobar()
        current = leer(page)
        if current['n'] > previous and current['text']:
            if current['text'] != text:
                text, stable_since = current['text'], clock()
            if clock() - stable_since >= 6 and not page.locator(stop).count():
                return text
        page.wait_for_timeout(1000)
    raise TimeoutError(f'{nombre} no terminó la respuesta en el plazo del turno')


def es_del_servicio(host, dominios):
    return any(host == d or host.endswith('.' + d) for d in dominios)


def abrir_pagina(pw, puerto, timeout_ms, control, dominios):
    """Pestaña nueva en el Edge del puerto; un 429 del propio servicio (no de terceros) pausa el proveedor."""
    browser = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{puerto}', timeout=timeout_ms)
    page = browser.contexts[0].new_page()
    page.set_default_timeout(timeout_ms)

    def response_http(response):
        host = urlparse(response.url).hostname or ''
        if response.status == 429 and es_del_servicio(host, dominios):
            control.pause(retry_after(response.all_headers().get('retry-after')))
    page.on('response', response_http)
    return page


def cerrar(page):
    try:
        page.close()
    except Exception:  # CDP cerrado: conservar el error original y desconectar Playwright.
        pass
