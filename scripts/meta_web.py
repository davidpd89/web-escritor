"""Textos del catálogo con un chat web (Meta AI o Perplexity), vía CDP en un Edge propio.

Mismo contrato que `llm_api.make_send`: `send(question, port, wait_min, follow_up)` abre un chat nuevo, manda la
pregunta, espera la respuesta y, mientras `follow_up(respuesta, turno)` devuelva texto, sigue en el mismo chat.
Cada lote usa su propia pestaña y la cierra al acabar, aunque falle: así no se acumulan pestañas ni se pisa
la de otro proceso.

Edge con sesión iniciada en Meta AI y en Perplexity y sin extensiones: puerto 9265 por defecto (`META_PUERTO`),
perfil %USERPROFILE%\\.edge-meta-9265, en el menú de «Abrir Edge por puerto». Cada chat es una entrada de SITIOS:
sumar otro es dar su URL y sus selectores, no copiar el módulo.
"""
import os
import time
from dataclasses import dataclass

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
# Meta pinta cada bloque ```json como un árbol plegable («{"fichas":[{3 keys}]}»): su innerText no trae el JSON.
# Se pasa cada bloque de la última respuesta a la vista «Raw» antes de leerla. Devuelve cuántos ha cambiado.
CRUDO = '''([sel, bloque]) => {
  const todas = document.querySelectorAll(sel);
  if (!todas.length || !bloque) return 0;
  let n = 0;
  todas[todas.length - 1].querySelectorAll(bloque).forEach(b => {
    const raw = [...b.querySelectorAll('button')].find(x => x.textContent.trim() === 'Raw');
    if (raw && raw.getAttribute('aria-pressed') !== 'true') { raw.click(); n++; }
  });
  return n;
}'''
GENERANDO = 'button[aria-label*="Detener" i], button[aria-label*="Stop" i], [data-testid*="stop" i]'
ESTABLE_S = 6       # la respuesta no cambia durante este tiempo y no hay botón de detener: terminada
SIN_SESION = ('Iniciar sesión', 'Log in')




@dataclass(frozen=True)
class Sitio:
    nombre: str
    url: str
    compositor: str
    respuesta: str
    origen: str
    crudo: str = ''     # bloques de código con vista «Raw» que hay que activar para leer el JSON


SITIOS = {
    'meta': Sitio('Meta AI', META_URL, COMPOSITOR, RESPUESTA, 'meta-web', crudo='[data-server-code-block]'),
    # Perplexity: editor Lexical (contenteditable) y una respuesta `.prose` por turno.
    'perplexity': Sitio('Perplexity', 'https://www.perplexity.ai/', 'div[contenteditable="true"][role="textbox"]:visible',
                        'div.prose', 'perplexity-web'),
}


class SinSesion(RuntimeError):
    """El chat pide iniciar sesión: ningún lote saldrá hasta que alguien entre en el Edge."""


def _esperar_respuesta(page, previas, plazo_s, sitio=SITIOS['meta']):
    """Espera a que aparezca una respuesta nueva (más de `previas`) y deje de crecer."""
    fin = time.time() + plazo_s
    texto, desde = '', time.time()
    while time.time() < fin:
        page.wait_for_timeout(1500)
        r = page.evaluate(LEER, sitio.respuesta)
        if r['n'] <= previas:
            continue
        if r['t'] != texto:
            texto, desde = r['t'], time.time()
            continue
        if texto and time.time() - desde >= ESTABLE_S and not page.locator(GENERANDO).count():
            if sitio.crudo and page.evaluate(CRUDO, [sitio.respuesta, sitio.crudo]):
                page.wait_for_timeout(800)
                return page.evaluate(LEER, sitio.respuesta)['t']
            return texto
    raise TimeoutError(f'{sitio.nombre} sin respuesta completa en {plazo_s // 60} min')


def _enviar(page, texto, sitio=SITIOS['meta']):
    caja = page.locator(sitio.compositor).first
    caja.click()
    # insert_text no pasa por el portapapeles, que comparten los demás bucles del equipo.
    page.keyboard.insert_text(texto)
    page.wait_for_timeout(500)
    caja.press('Enter')


def _abrir(contexto, sitio=SITIOS['meta']):
    page = contexto.new_page()
    try:
        # Sin esperar a «load»: los chats cargan recursos sin fin y el compositor es lo que importa.
        page.goto(sitio.url, timeout=60000, wait_until='domcontentloaded')
        page.locator(sitio.compositor).first.wait_for(timeout=30000)
    except Exception:
        sin_sesion = any(page.get_by_role('button', name=n).count() or page.get_by_role('link', name=n).count()
                         for n in SIN_SESION)
        # La pestaña es nuestra: se cierra también cuando no llega a servir (antes quedaba abierta).
        try:
            page.close()
        except Exception:  # noqa: BLE001 - ya cerrada
            pass
        if sin_sesion:
            raise SinSesion(f'{sitio.nombre} sin sesión en el Edge {PUERTO}') from None
        raise
    return page


def make_send(puerto=None, sitio='meta'):
    from playwright.sync_api import sync_playwright

    puerto = puerto or PUERTO
    sitio = SITIOS[sitio]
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
            page = _abrir(contexto(), sitio)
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
                previas = page.evaluate(LEER, sitio.respuesta)['n']
                _enviar(page, message, sitio)
                answer = _esperar_respuesta(page, previas, plazo, sitio)
                n += 1
                if n == 1 and not answer:
                    raise RuntimeError(f'respuesta vacía de {sitio.nombre}')
                message = follow_up(answer, n)
        finally:
            try:
                page.close()
            except Exception:  # noqa: BLE001 - la pestaña ya no existe
                pass

    send.origen = sitio.origen
    return send
