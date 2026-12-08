"""Textos del catálogo con Meta AI (https://www.meta.ai) por el chat web, vía CDP en un Edge propio.

Mismo contrato que `llm_api.make_send`: `send(question, port, wait_min, follow_up)` abre un chat nuevo, manda la
pregunta, espera la respuesta y, mientras `follow_up(respuesta, turno)` devuelva texto, sigue en el mismo chat.
Cada lote usa su propia pestaña y la cierra al acabar, aunque falle: así no se acumulan pestañas ni se pisa
la de otro proceso.

Edge con sesión iniciada en Meta AI y sin extensiones: puerto 9265 por defecto (`META_PUERTO`), perfil
%USERPROFILE%\\.edge-meta-9265, en el menú de «Abrir Edge por puerto».
"""
import os
import time

META_URL = 'https://www.meta.ai/'
PUERTO = int(os.environ.get('META_PUERTO', '9265'))
COMPOSITOR = 'div[contenteditable="true"]:visible, textarea:visible'
RESPUESTA = '[data-testid="assistant-message"]'
# Texto de la última respuesta sin el bloque de razonamiento («Mostrar razonamiento»).
LEER = '''(sel) => {
  const todas = document.querySelectorAll(sel);
  if (!todas.length) return {n: 0, t: ''};
  const copia = todas[todas.length - 1].cloneNode(true);
  copia.querySelectorAll('[data-testid="thinking-status"], [data-testid*="reasoning"], button').forEach(e => e.remove());
  return {n: todas.length, t: copia.innerText.trim()};
}'''
GENERANDO = 'button[aria-label*="Detener" i], button[aria-label*="Stop" i], [data-testid*="stop" i]'
ESTABLE_S = 6       # la respuesta no cambia durante este tiempo y no hay botón de detener: terminada
SIN_SESION = ('Iniciar sesión', 'Log in')


class SinSesion(RuntimeError):
    """Meta AI pide iniciar sesión: ningún lote saldrá hasta que alguien entre en el Edge."""


def _esperar_respuesta(page, previas, plazo_s):
    """Espera a que aparezca una respuesta nueva (más de `previas`) y deje de crecer."""
    fin = time.time() + plazo_s
    texto, desde = '', time.time()
    while time.time() < fin:
        page.wait_for_timeout(1500)
        r = page.evaluate(LEER, RESPUESTA)
        if r['n'] <= previas:
            continue
        if r['t'] != texto:
            texto, desde = r['t'], time.time()
            continue
        if texto and time.time() - desde >= ESTABLE_S and not page.locator(GENERANDO).count():
            return texto
    raise TimeoutError(f'Meta AI sin respuesta completa en {plazo_s // 60} min')


def _enviar(page, texto):
    caja = page.locator(COMPOSITOR).first
    caja.click()
    # insert_text no pasa por el portapapeles, que comparten los demás bucles del equipo.
    page.keyboard.insert_text(texto)
    page.wait_for_timeout(500)
    caja.press('Enter')


def _abrir(contexto):
    page = contexto.new_page()
    page.goto(META_URL, timeout=60000)
    try:
        page.locator(COMPOSITOR).first.wait_for(timeout=30000)
    except Exception:
        if any(page.get_by_role('button', name=n).count() or page.get_by_role('link', name=n).count()
               for n in SIN_SESION):
            raise SinSesion(f'Meta AI sin sesión en el Edge {PUERTO}') from None
        raise
    return page


def make_send(puerto=None):
    from playwright.sync_api import sync_playwright

    puerto = puerto or PUERTO
    estado = {}

    def contexto():
        if 'ctx' not in estado:
            estado['pw'] = sync_playwright().start()
            navegador = estado['pw'].chromium.connect_over_cdp(f'http://127.0.0.1:{puerto}', timeout=15000)
            estado['ctx'] = navegador.contexts[0]
        return estado['ctx']

    def send(question, _port, wait_min, follow_up):
        plazo = max(120, wait_min * 60)
        try:
            page = _abrir(contexto())
        except SinSesion:
            raise
        except Exception:
            # Edge reiniciado o conexión CDP caída: se reconecta en el siguiente lote.
            if estado.get('pw'):
                estado.pop('pw').stop()
            estado.pop('ctx', None)
            raise
        try:
            message, n = question, 0
            while message:
                previas = page.evaluate(LEER, RESPUESTA)['n']
                _enviar(page, message)
                answer = _esperar_respuesta(page, previas, plazo)
                n += 1
                if n == 1 and not answer:
                    raise RuntimeError('respuesta vacía de Meta AI')
                message = follow_up(answer, n)
        finally:
            try:
                page.close()
            except Exception:  # noqa: BLE001 - la pestaña ya no existe
                pass

    send.origen = 'meta-web'
    return send
