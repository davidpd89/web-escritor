"""Envío comprobado en los chats web por CDP (Gemini, Copilot).

Enter no siempre envía: con un texto largo recién pegado el editor aún no lo ha procesado y la tecla se pierde.
El turno se quedaba esperando una respuesta que nunca llegaba hasta que alguien pulsaba el botón a mano (18/12/2026).
Aquí el envío solo se da por hecho cuando el editor queda vacío o aparece el botón de detener; si no, se pulsa el
botón de enviar y se vuelve a comprobar. Si tampoco sale, el turno falla en el momento, no al final del plazo.
"""


def editor_vacio(editor):
    try:
        return not (editor.inner_text(timeout=2000) or '').strip()
    except Exception:  # editor sustituido al enviar: se comprueba en la siguiente vuelta
        return False


def enviar(page, editor, boton, stop, intentos=3, espera_ms=4000):
    """Devuelve cuántos reintentos hicieron falta (0 = bastó Enter)."""
    editor.press('Enter')
    for intento in range(intentos):
        for _ in range(max(1, espera_ms // 500)):
            if editor_vacio(editor) or page.locator(stop).count():
                return intento
            page.wait_for_timeout(500)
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
    raise RuntimeError('El chat no envió el mensaje (ni con Enter ni con el botón de enviar)')
