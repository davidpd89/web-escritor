"""Microsoft 365 Copilot Chat (cuenta Business) por CDP en un navegador propio ya abierto (18/12/2026).

Mismo contrato que gemini_web: send(question, port, wait_min, follow_up) de reading-texts.converse.
Cada lote abre su pestaña en «Chat temporal»: Copilot no guarda esa conversación en el historial, así que no
queda nada que borrar al terminar. Work IQ (datos de la cuenta de trabajo: correo, archivos, reuniones) se apaga:
las fichas solo necesitan la web. Las pausas del servicio van en su propio directorio de control.
La sesión del chat vive en la pestaña: cada pestaña nueva de /home pasa por el login de Microsoft con la cuenta
recordada (un clic, y el SSO de la empresa entra sin pedir nada). La raíz copilot.cloud.microsoft enseña la
portada comercial aunque haya cuenta, por eso se entra por /home. Solo se pide ayuda si Microsoft pide contraseña.
"""
import re
import time

from chat_envio import abrir_pagina, cerrar, editor_vacio, enviar, esperar_respuesta, ultima_respuesta
from meta_control import Control, control_dir

# Cargar la página tarda segundos: una navegación que no acaba en 90 s está colgada; no se espera el turno entero.
NAVEGAR_MS = 90000
URL = 'https://copilot.cloud.microsoft/home'
EDITOR = '[role="textbox"][contenteditable="true"], [role="textbox"][aria-label*="Copilot"]'
RESPONSE = '[data-testid="markdown-reply"]'
PREGUNTA = '[data-testid="chatQuestion"]'  # cada mensaje enviado que ya está en la conversación
STOP = 'button[aria-label="Dejar de generar" i]:visible, button[aria-label*="Stop generating" i]:visible'
SEND = 'button[aria-label="Enviar" i]:visible, button[aria-label="Send" i]:visible'
TEMPORAL = 'button[aria-label="Chat temporal" i], button[aria-label="Temporary chat" i]'
WORK_IQ = 'button[role="switch"][aria-label="Work IQ"]'
LOGIN = 'login.microsoftonline.com'
ENTRAR = 'a:visible, button:visible'
ENTRAR_TEXTO = re.compile(r'^\s*(Iniciar sesión|Sign in)\s*$', re.I)
CUENTA = '[data-test-id]:visible, div[role="button"]:visible'
MANTENER = '#idSIButton9:visible'
CLAVE = 'input[type="password"]:visible'


class SinSesion(RuntimeError):
    segundos = 300


class SinCupo(RuntimeError):
    def __init__(self, seconds):
        super().__init__('Copilot web: pausa del servicio')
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


def limpiar(text):
    # Copilot marca a veces la respuesta como «Borrador» encima del texto.
    text = text.strip()
    for prefix in ('Borrador\n', 'Draft\n', 'Copilot said:', 'Copilot dijo:'):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    return text


def respuesta(page):
    return ultima_respuesta(page, RESPONSE)


def esperar(page, previous, deadline, control, clock=time.monotonic):
    return limpiar(esperar_respuesta(page, lambda p: respuesta(p), STOP, previous, deadline,
                                     lambda: comprobar_pausa(control), 'Copilot', clock))


def en_chat(page, timeout_ms, clock=time.monotonic):
    """True con el editor visible; False en cuanto la página pide entrar (login o portada) o se acaba el plazo."""
    deadline = clock() + timeout_ms / 1000
    while clock() < deadline:
        if page.locator(EDITOR).count():
            return True
        if LOGIN in page.url or page.locator(ENTRAR).filter(has_text=ENTRAR_TEXTO).count():
            return False
        page.wait_for_timeout(1000)
    return False


CLIC_MS = 10000
REPETIR_CUENTA_S = 45


def clic(locator):
    """Clic de login que no bloquea: si el elemento no acepta el clic, el bucle de iniciar_sesion vuelve a mirar."""
    try:
        locator.click(timeout=CLIC_MS)
    except Exception:  # se reintenta en la siguiente vuelta, dentro del plazo
        pass


def iniciar_sesion(page, timeout_ms=60000, clock=time.monotonic):
    """Entra con la cuenta recordada. False si la página no es ni la portada pública ni el login de Microsoft."""
    if LOGIN not in page.url:
        boton = page.locator(ENTRAR).filter(has_text=ENTRAR_TEXTO)
        if not boton.count():
            return False
        boton.first.click(timeout=CLIC_MS)
    deadline = clock() + timeout_ms / 1000
    ultimo_clic = None
    while clock() < deadline:
        page.wait_for_timeout(1000)
        if LOGIN not in page.url:
            if page.locator(EDITOR).count():
                return True
            continue
        if page.locator(CLAVE).count():
            raise SinSesion('Copilot pide contraseña: hay que iniciar sesión a mano en el Edge del carril')
        if page.locator(MANTENER).count():  # «¿Mantener la sesión iniciada?»: sí, para que dure tras reiniciar
            clic(page.locator(MANTENER).first)
            continue
        cuenta = page.locator(CUENTA).filter(has_text='@')
        # La cuenta de empresa sale a PingID y vuelve sola en 30-60 s: no se repite el clic mientras tanto,
        # que reinicia la verificación.
        if cuenta.count() and (ultimo_clic is None or clock() - ultimo_clic >= REPETIR_CUENTA_S):
            clic(cuenta.first)
            ultimo_clic = clock()
    raise SinSesion('Copilot no volvió a entrar con la cuenta recordada')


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


def escribir(page, editor, message):
    editor.click()
    if not editor_vacio(editor):  # restos de un intento anterior: se sustituyen, no se suman
        page.keyboard.press('Control+A')
        page.keyboard.press('Delete')
    # fill no dispara los eventos de entrada de este editor; insert_text sí (como pegar).
    page.keyboard.insert_text(message)


def mandar(page, editor, message, intentos=3, espera_ms=15000):
    """Escribe y envía hasta que el mensaje aparece en la conversación.

    18/12: en los lotes con tres correcciones el cuarto mensaje no llegaba a la conversación (editor vacío, sin
    botón de detener) y enviar() lo daba por enviado; el turno esperaba entonces una respuesta que no iba a
    llegar hasta agotar el plazo. Lo que cuenta es el mensaje en la conversación, no el editor vacío."""
    antes = page.locator(PREGUNTA).count()
    for intento in range(intentos):
        if intento == 0 or editor_vacio(editor):
            escribir(page, editor, message)
        enviar(page, editor, SEND, STOP)
        for _ in range(max(1, espera_ms // 500)):
            if page.locator(PREGUNTA).count() > antes:
                return intento
            page.wait_for_timeout(500)
    raise RuntimeError(f'Copilot no recibió el mensaje tras {intentos} envíos')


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
            page = abrir_pagina(pw, puerto, timeout_ms, control, ('cloud.microsoft', 'microsoft.com', 'office.com'))
            try:
                page.goto(URL, wait_until='domcontentloaded', timeout=min(timeout_ms, NAVEGAR_MS))
                comprobar_pausa(control)
                editor = page.locator(EDITOR).first
                # Cada pestaña nueva pasa por el login con la cuenta recordada (la sesión del chat es por pestaña):
                # en cuanto aparece se entra, sin esperar a que el editor agote su plazo.
                if not en_chat(page, min(timeout_ms, 90000)) and not iniciar_sesion(page, min(timeout_ms, 240000)):
                    raise RuntimeError(f'Copilot sin editor ni login en {page.url[:80]}')
                editor.wait_for(state='visible', timeout=min(timeout_ms, 90000))
                preparar(page)
                editor = page.locator(EDITOR).first
                message, turn = question, 0
                while message:
                    comprobar_pausa(control)
                    previous = respuesta(page)['n']
                    mandar(page, editor, message)
                    answer = esperar(page, previous, time.monotonic() + turn_seconds, control)
                    turn += 1
                    message = follow_up(answer, turn)
            except Exception:
                comprobar_pausa(control)
                raise
            finally:
                cerrar(page)

    send.origen = 'copilot-web'
    return send
