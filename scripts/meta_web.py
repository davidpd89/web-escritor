"""Textos del catálogo con un chat web (Meta AI o Perplexity), vía CDP en un Edge propio.

Mismo contrato que `llm_api.make_send`: `send(question, port, wait_min, follow_up)` abre un chat nuevo, manda la
pregunta, espera la respuesta y, mientras `follow_up(respuesta, turno)` devuelva texto, sigue en el mismo chat.
Cada lote usa su propia pestaña y la cierra al acabar, aunque falle: así no se acumulan pestañas ni se pisa
la de otro proceso.

Edge con sesión iniciada en Meta AI y en Perplexity y sin extensiones: puerto 9265 por defecto (`META_PUERTO`),
perfil %USERPROFILE%\\.edge-meta-9265, en el menú de «Abrir Edge por puerto». Cada chat es una entrada de SITIOS:
sumar otro es dar su URL y sus selectores, no copiar el módulo.

10/12 (David: memoria): el Edge 9265 quedaba abierto (~550 MB) cuando el bucle no hacía nada. Ahora se abre bajo
demanda si el puerto está cerrado (`abrir_edge`) y `send.reposo()` lo cierra por CDP (`Browser.close`, guarda las
cookies; nunca un kill) cuando no queda ninguna pestaña con trabajo. reading-texts lo llama tras REPOSO_S de espera
sin lotes, y también al salir del proceso.
"""
import atexit
import os
import socket
import subprocess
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
GENERANDO = 'button[aria-label*="Detener" i], button[aria-label*="Stop" i], [data-testid*="stop" i]'
ESTABLE_S = 6       # la respuesta no cambia durante este tiempo y no hay botón de detener: terminada
SIN_SESION = ('Iniciar sesión', 'Log in')
# Plan gratuito agotado (Perplexity, 09/12: «Has alcanzado tu límite de búsquedas gratuitas. Tu acceso se
# restablecerá en unas horas»). El aviso no impide escribir pero no responde: cada lote moría tras 20 min y se
# apartaba sin culpa del libro. «Unas horas» es todo lo que dice el servicio: se duerme ese plazo y se vuelve a mirar.
SIN_CUPO = ('alcanzado tu límite', 'alcanzado el límite', 'reached your limit', 'reached the limit')
SIN_CUPO_ESPERA_S = 3 * 3600
EDGE = os.environ.get('META_EDGE_EXE', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
ARRANQUE_S = 30
# Error de un Edge cerrado a mitad de lote (por otro proceso que lo puso en reposo, o por David): se reconecta y se
# repite el lote una vez en vez de contarlo como fallo del libro.
CERRADO = ('Target page, context or browser has been closed', 'Browser has been closed', 'Connection closed',
           'Target closed', 'ECONNREFUSED')
# Aviso de cookies que tapa el compositor la primera vez (o cuando caduca la elección).
COOKIES = ('Solo las necesarias', 'Only necessary', 'Rechazar todo', 'Reject all')


@dataclass(frozen=True)
class Sitio:
    nombre: str
    url: str
    compositor: str
    respuesta: str
    origen: str


SITIOS = {
    'meta': Sitio('Meta AI', META_URL, COMPOSITOR, RESPUESTA, 'meta-web'),
    # Perplexity: editor Lexical (contenteditable) y una respuesta `.prose` por turno.
    'perplexity': Sitio('Perplexity', 'https://www.perplexity.ai/', 'div[contenteditable="true"][role="textbox"]:visible',
                        'div.prose', 'perplexity-web'),
}


class SinSesion(RuntimeError):
    """El chat pide iniciar sesión: ningún lote saldrá hasta que alguien entre en el Edge."""


class SinCupo(RuntimeError):
    """Cupo gratuito agotado. Mismo contrato que llm_api.SinCupo: reading-texts duerme `segundos` sin apartar
    el lote."""

    def __init__(self, segundos, motivo):
        super().__init__(motivo)
        self.segundos = segundos


def _comprobar_cupo(page, sitio):
    try:
        texto = page.inner_text('body', timeout=5000).lower()
    except Exception:  # noqa: BLE001 - pestaña cerrada o sin cuerpo: no se sabe, no se presume agotado
        return
    if any(m.lower() in texto for m in SIN_CUPO):
        raise SinCupo(SIN_CUPO_ESPERA_S, f'{sitio.nombre}: límite gratuito agotado; se reintenta en '
                                         f'{SIN_CUPO_ESPERA_S // 3600} h')


def _cerrar_cookies(page):
    for nombre in COOKIES:
        try:
            boton = page.get_by_role('button', name=nombre)
            if boton.count():
                boton.first.click(timeout=3000)
                return
        except Exception:  # noqa: BLE001 - el aviso es opcional: si no se deja cerrar, se sigue igual
            return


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
            return texto
    raise TimeoutError(f'{sitio.nombre} sin respuesta completa en {plazo_s // 60} min')


def _enviar(page, texto, sitio=SITIOS['meta']):
    caja = page.locator(sitio.compositor).first
    caja.click()
    # insert_text no pasa por el portapapeles, que comparten los demás bucles del equipo.
    page.keyboard.insert_text(texto)
    page.wait_for_timeout(500)
    caja.press('Enter')


def puerto_abierto(puerto, host='127.0.0.1', timeout=0.6):
    try:
        with socket.create_connection((host, puerto), timeout=timeout):
            return True
    except OSError:
        return False


def perfil(puerto):
    return os.path.join(os.path.expanduser('~'), f'.edge-meta-{puerto}')


def edge_args(puerto):
    """Edge ligero y propio: su perfil (con la sesión de Meta AI y Perplexity), sin extensiones ni ventana inicial."""
    return [f'--remote-debugging-port={puerto}', f'--user-data-dir={perfil(puerto)}', '--no-first-run',
            '--no-default-browser-check', '--disable-extensions', '--disable-sync', '--no-startup-window']


def abrir_edge(puerto, espera_s=ARRANQUE_S, lanzar=subprocess.Popen, abierto=puerto_abierto, dormir=time.sleep):
    """Abre el Edge del puerto si está cerrado. True si lo abrió este proceso; False si ya estaba abierto."""
    if abierto(puerto):
        return False
    if not os.path.exists(EDGE):
        raise RuntimeError(f'Edge {puerto} cerrado y no se encuentra {EDGE} para abrirlo')
    flags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    lanzar([EDGE, *edge_args(puerto)], creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(espera_s):
        if abierto(puerto):
            return True
        dormir(1)
    raise RuntimeError(f'el Edge {puerto} no abre el puerto en {espera_s} s')


def _con_trabajo(url):
    """Pestaña que frena el reposo: cualquiera salvo en blanco o la portada de un chat (la deja el menú al abrir)."""
    url = (url or '').rstrip('/')
    if not url or url.startswith(('about:', 'edge://', 'chrome://')):
        return False
    return url not in {s.url.rstrip('/') for s in SITIOS.values()}


def _edge_cerrado(exc):
    return any(m in str(exc) for m in CERRADO)


def _abrir(contexto, sitio=SITIOS['meta']):
    page = contexto.new_page()
    try:
        page.goto(sitio.url, timeout=60000)
        page.locator(sitio.compositor).first.wait_for(timeout=30000)
        _cerrar_cookies(page)
        _comprobar_cupo(page, sitio)
    except SinCupo:
        page.close()
        raise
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
            abrir_edge(puerto)
            estado['pw'] = sync_playwright().start()
            navegador = estado['pw'].chromium.connect_over_cdp(f'http://127.0.0.1:{puerto}', timeout=15000)
            estado['nav'], estado['ctx'] = navegador, navegador.contexts[0]
        return estado['ctx']

    def soltar():
        pw = estado.pop('pw', None)
        estado.pop('ctx', None)
        estado.pop('nav', None)
        if pw:
            try:
                pw.stop()
            except Exception:  # noqa: BLE001 - conexión ya caída
                pass

    def reposo():
        """Cierra el Edge si no queda ninguna pestaña con trabajo (de este u otro bucle). True si lo cerró."""
        if 'ctx' not in estado:
            return False
        try:
            if any(_con_trabajo(p.url) for p in estado['ctx'].pages):
                return False
            sesion = estado['nav'].new_browser_cdp_session()
            try:
                sesion.send('Browser.close')
            except Exception:  # noqa: BLE001 - el navegador corta la conexión al cerrarse
                pass
            return True
        except Exception:  # noqa: BLE001 - sin respuesta: se deja como esté
            return False
        finally:
            soltar()

    def send(question, _port, wait_min, follow_up):
        try:
            return _send(question, wait_min, follow_up)
        except (SinSesion, SinCupo):
            raise
        except Exception as exc:
            if not _edge_cerrado(exc):
                raise
            # Edge cerrado a mitad de lote: se reabre y se repite una vez.
            soltar()
            return _send(question, wait_min, follow_up)

    def _send(question, wait_min, follow_up):
        plazo = max(120, wait_min * 60)
        try:
            page = _abrir(contexto(), sitio)
        except (SinSesion, SinCupo):
            raise
        except Exception:
            # Edge reiniciado o conexión CDP caída: se reconecta en el siguiente intento.
            soltar()
            raise
        try:
            message, n = question, 0
            while message:
                previas = page.evaluate(LEER, sitio.respuesta)['n']
                try:
                    _enviar(page, message, sitio)
                    answer = _esperar_respuesta(page, previas, plazo, sitio)
                except Exception:
                    # Clic que no entra o respuesta que no llega: si el motivo es el cupo, que se diga así.
                    _comprobar_cupo(page, sitio)
                    raise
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
    send.reposo = reposo
    atexit.register(reposo)
    return send
