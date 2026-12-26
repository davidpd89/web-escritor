"""Textos del catálogo con el chat web de Meta AI, vía CDP en un Edge propio.

Mismo contrato que `llm_api.make_send`: `send(question, port, wait_min, follow_up)` abre un chat nuevo, manda la
pregunta, espera la respuesta y, mientras `follow_up(respuesta, turno)` devuelva texto, sigue en el mismo chat.
Cada lote usa su propia pestaña y la cierra al acabar, aunque falle: así no se acumulan pestañas ni se pisa
la de otro proceso.

Edge con sesión iniciada en Meta AI y sin extensiones: puerto 9265 por defecto (`META_PUERTO`),
perfil %USERPROFILE%\\.edge-meta-9265, en el menú de «Abrir Edge por puerto». Cada chat es una entrada de SITIOS:
sumar otro es dar su URL y sus selectores, no copiar el módulo. Perplexity se abandonó el 11/12 (18 textos en total
y el cupo gratuito agotado): ya no hay entrada ni ejecución para él.

10/12 (David: memoria): el Edge 9265 quedaba abierto (~550 MB) cuando el bucle no hacía nada. Ahora se abre bajo
demanda si el puerto está cerrado (`abrir_edge`) y `send.reposo()` lo cierra por CDP (`Browser.close`, guarda las
cookies; nunca un kill) cuando no queda ninguna pestaña con trabajo. reading-texts lo llama tras REPOSO_S de espera
sin lotes, y también al salir del proceso.

11/12: el Edge 9265 se cayó el 10/12 a las 18:23 y el bucle no se recuperó (1048 textos ese día, 0 al siguiente).
Se cubre la clase, no el caso (mismo método que `chatgpt_edge` de RRSS, que ya hacía esto con el 9224):
- Edge cerrado: se reabre (`abrir_edge`) y se repite el lote.
- Edge colgado (puerto abierto que no responde) o con un proceso del perfil vivo sin puerto: se cierra solo ese perfil
  por su `--user-data-dir` (`matar_perfil`) y se reabre.
- Edge «vivo pero inútil» (clic o carga que agotan el plazo lote tras lote): tras FALLOS_REINICIO fallos seguidos se
  reinicia (`cerrar_edge`: por CDP si responde y, si no, a la fuerza por perfil), como mucho una vez cada REINICIO_MIN_S.
- Sesión perdida: se reponen las cookies de la última sesión buena (copia solo en memoria, nunca en un fichero) y, si
  no basta, se avisa a David por ntfy (`avisar_login`), se deja abierta la pestaña de inicio de sesión y se sigue
  intentando cada SIN_SESION_ESPERA_S, de modo que el bucle sigue solo en cuanto David entra.
"""
import atexit
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from meta_control import Control, file_lock, retry_after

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
# 11/12: Meta AI dibuja la respuesta JSON como un árbol plegado («JSON{"fichas":[{3 keys}]}»), sin el texto: todos los lotes
# salían «sin respuesta» y se rechazaban. El botón «Raw» de la cabecera del bloque devuelve el texto completo.
VER_RAW = '''(sel) => {
  const todas = document.querySelectorAll(sel);
  if (!todas.length) return 0;
  let n = 0;
  todas[todas.length - 1].querySelectorAll('.ur-json-tree-toolbar__button').forEach(b => {
    if (b.textContent.trim().toLowerCase() === 'raw' && !b.classList.contains('ur-json-tree-toolbar__button--active')) { b.click(); n++; }
  });
  return n;
}'''
GENERANDO = 'button[aria-label*="Detener" i], button[aria-label*="Stop" i], [data-testid*="stop" i]'
ESTABLE_S = 6       # la respuesta no cambia durante este tiempo y no hay botón de detener: terminada
SIN_SESION = ('Iniciar sesión', 'Log in')
# La portada pública sirve botones visibles dentro de un árbol excluido de accesibilidad.
# get_by_role no los encuentra aunque el DOM y el texto estén presentes.
ACCESO_SESION = '[data-testid="login-button"]:visible'
# Sin sesión: se vuelve a mirar cada tanto; en cuanto David entra en la pestaña que se deja abierta, el bucle sigue.
SIN_SESION_ESPERA_S = 5 * 60
AVISO_H = 3         # un aviso de ntfy como mucho cada tantas horas mientras falte la sesión
# Plan gratuito agotado («Has alcanzado tu límite…», visto en Perplexity el 09/12). El aviso no impide escribir pero no
# responde: cada lote moría tras 20 min y se apartaba sin culpa del libro. «Unas horas» es todo lo que dice el servicio:
# se duerme ese plazo y se vuelve a mirar.
SIN_CUPO = ('alcanzado tu límite', 'alcanzado el límite', 'reached your limit', 'reached the limit')
SIN_CUPO_ESPERA_S = 3 * 3600
EDGE = os.environ.get('META_EDGE_EXE', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
ARRANQUE_S = 30
FALLOS_REINICIO = 2     # fallos seguidos de infraestructura antes de reiniciar el Edge
REINICIO_MIN_S = 600    # y como mucho un reinicio cada tanto: si no lo arregla, no se entra en bucle
VIGILA_S = 20           # durante un lote se sondea el Edge cada tanto…
VIGILA_FALLOS = 4       # …y a la cuarta vez seguida sin respuesta (~80 s) se cierra su perfil: está colgado
COOKIES_S = 600         # cada cuánto se refresca la copia en memoria de las cookies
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
}


class SinSesion(RuntimeError):
    """El chat pide iniciar sesión: ningún lote saldrá hasta que alguien entre en el Edge. `segundos` es lo que
    espera reading-texts antes de volver a probar (la sesión la repone David, en la pestaña que se deja abierta)."""
    segundos = SIN_SESION_ESPERA_S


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


def _esperar_respuesta(page, previas, plazo_s, sitio=SITIOS['meta'], control=None):
    """Espera a que aparezca una respuesta nueva (más de `previas`) y deje de crecer."""
    fin = time.time() + plazo_s
    texto, desde = '', time.time()
    while time.time() < fin:
        page.wait_for_timeout(1500)
        if control:
            _comprobar_pausa(control)
        page.evaluate(VER_RAW, sitio.respuesta)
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
    try:
        caja.click(timeout=15000)
    except Exception:  # noqa: BLE001 - el compositor se cambia por el real al hidratar la página: una segunda vez basta
        page.wait_for_timeout(3000)
        page.locator(sitio.compositor).first.click()
    # insert_text no pasa por el portapapeles, que comparten los demás bucles del equipo.
    page.keyboard.insert_text(texto)
    page.wait_for_timeout(500)
    caja.press('Enter')


# ---------------------------------------------------------------- el Edge: abrir, vigilar, reiniciar

def puerto_abierto(puerto, host='127.0.0.1', timeout=0.6):
    try:
        with socket.create_connection((host, puerto), timeout=timeout):
            return True
    except OSError:
        return False


def edge_responde(puerto, timeout=5):
    """True si el Edge contesta a CDP (`/json/version`): un puerto abierto que no contesta es un Edge colgado."""
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{puerto}/json/version', timeout=timeout) as r:  # skipcq: BAN-B310
            return r.status == 200
    except Exception:  # noqa: BLE001 - cualquier fallo de red local = no responde
        return False


def vaciar_pestanas(puerto, timeout=5):
    """Deja el Edge abierto con una sola pestaña en blanco: la sesión sigue en su proceso y la página no ocupa memoria
    entre turnos (24/12/2026: la de Copilot, 600 MB todo el día para una hora de uso). True si quedó así."""
    base = f'http://127.0.0.1:{puerto}/json'
    try:
        with urllib.request.urlopen(f'{base}/list', timeout=timeout) as r:  # skipcq: BAN-B310
            viejas = [t['id'] for t in json.loads(r.read()) if t.get('type') == 'page']
        nueva = urllib.request.Request(f'{base}/new?about:blank', method='PUT')
        with urllib.request.urlopen(nueva, timeout=timeout) as r:  # skipcq: BAN-B310 - antes que cerrar: sin pestañas Edge se cierra
            json.loads(r.read())['id']
        for pestana in viejas:
            with urllib.request.urlopen(f'{base}/close/{pestana}', timeout=timeout):  # skipcq: BAN-B310
                pass
        return True
    except (OSError, ValueError, KeyError):  # el turno ya acabó: la página abierta solo cuesta memoria
        return False


def perfil(puerto):
    propio = os.environ.get('META_EDGE_PROFILE')
    return os.path.abspath(propio) if propio else os.path.join(os.path.expanduser('~'), f'.edge-meta-{puerto}')


def edge_args(puerto):
    """Edge ligero y propio: su perfil (con la sesión), sin extensiones ni ventana inicial.

    Usa una sola pestaña de chat: con 4 procesos de renderizado sobra, y sin modo en segundo plano no quedan
    procesos vivos tras cerrarlo (RAM al 93 % el 18/12/2026, 7 GB en Edge).
    """
    return [f'--remote-debugging-port={puerto}', f'--user-data-dir={perfil(puerto)}', '--no-first-run',
            '--no-default-browser-check', '--disable-extensions', '--disable-sync', '--no-startup-window',
            '--renderer-process-limit=4', '--disable-background-mode']


def matar_perfil(puerto, ejecutar=subprocess.run):
    """Cierra a la fuerza los Edge cuyo `--user-data-dir` es el perfil de este puerto, y nada más (nunca un
    `taskkill msedge`: hay otros Edge de David y de otros bucles). Devuelve los pid cerrados. Solo Windows.
    Mismo método que `_kill_profile_orphans` de RRSS (tools/chatgpt_edge.py)."""
    if os.name != 'nt':
        return []
    ruta = os.path.normcase(os.path.abspath(perfil(puerto)))
    # Tras quitar las comillas del argumento, exigir el final del valor; un prefijo no es el mismo perfil.
    argumento = ('--user-data-dir=' + ruta).replace("'", "''")
    script = ("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -and "
              "$_.CommandLine.Replace('\"','').ToLower() -match "
              "('(?<!\\S)' + [regex]::Escape('" + argumento + "') + '(?=\\s+--|$)') -and "
              "$_.CommandLine -notmatch '--type=' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force "
              "-ErrorAction SilentlyContinue; $_.ProcessId }")
    try:
        salida = ejecutar(['powershell', '-NoProfile', '-Command', script], capture_output=True, text=True,
                          timeout=60).stdout
    except Exception as exc:  # noqa: BLE001 - sin PowerShell no hay nada que cerrar
        print(f'No se pudo cerrar el Edge {puerto}: {type(exc).__name__}', flush=True)
        return []
    return [x for x in salida.split() if x.isdigit()]


def abrir_edge(puerto, espera_s=ARRANQUE_S, lanzar=subprocess.Popen, abierto=puerto_abierto, dormir=time.sleep,
               responde=edge_responde, matar=matar_perfil):
    """Abre el Edge del puerto si está cerrado. True si lo abrió este proceso; False si ya estaba abierto y vivo.
    Si el puerto está abierto pero no contesta (Edge colgado) se cierra ese perfil y se reabre. Si tras lanzarlo no
    abre el puerto, lo habitual es un Edge de este perfil vivo sin puerto que se queda los arranques (RRSS, 13/11):
    se cierra solo ese y se lanza una vez más."""
    if abierto(puerto):
        if responde(puerto) or responde(puerto):
            return False
        print(f'Edge {puerto} colgado (puerto abierto sin respuesta): se cierra y se reabre', flush=True)
        matar(puerto)
        dormir(2)
    if not os.path.exists(EDGE):
        raise RuntimeError(f'Edge {puerto} cerrado y no se encuentra {EDGE} para abrirlo')
    flags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    for intento in range(2):
        lanzar([EDGE, *edge_args(puerto)], creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(espera_s):
            if abierto(puerto):
                return True
            dormir(1)
        if intento == 0:
            matar(puerto)
            dormir(2)
    raise RuntimeError(f'el Edge {puerto} no abre el puerto en {espera_s} s')


def _cerrar_por_cdp(navegador):
    try:
        navegador.new_browser_cdp_session().send('Browser.close')
    except Exception:  # noqa: BLE001 - el navegador corta la conexión al cerrarse
        pass


def cerrar_edge(puerto, navegador=None, espera_s=10, dormir=time.sleep, abierto=puerto_abierto, matar=matar_perfil,
                responde=edge_responde):
    """Cierra el Edge del puerto: por CDP si hay conexión y el Edge contesta (guarda las cookies) y, si el puerto sigue
    abierto tras `espera_s` (colgado), a la fuerza por perfil. True si el puerto queda cerrado. Playwright no admite
    otro hilo: un Edge que no contesta ni se intenta cerrar por CDP."""
    if navegador is not None and responde(puerto):
        _cerrar_por_cdp(navegador)
    for _ in range(espera_s):
        if not abierto(puerto):
            return True
        dormir(1)
    matar(puerto)
    dormir(2)
    return not abierto(puerto)


def cerrar_guardando(puerto, cerrar=cerrar_edge, matar=matar_perfil):
    """Cierra el Edge del puerto como lo haría una persona, para que guarde sus cookies; a la fuerza solo si no puede.

    26/12: el carril mataba el Edge al acabar cada turno. Google renueva las cookies cada pocos minutos y con la vieja
    guardada acabó cerrando la sesión de Gemini, que solo se recupera con la contraseña."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            return cerrar(puerto, pw.chromium.connect_over_cdp(f'http://127.0.0.1:{puerto}', timeout=15000))
    except Exception:  # noqa: BLE001 - Edge colgado o ya cerrado
        matar(puerto)
        return False


class Vigilante:
    """Durante un lote sondea el Edge; si no contesta VIGILA_FALLOS veces seguidas cierra su perfil. Una llamada de
    Playwright contra un Edge colgado no tiene plazo propio y se queda esperando para siempre (probado el 11/12 con el
    proceso suspendido); al cerrarlo, la llamada acaba con «conexión cerrada» y entra por el camino normal de
    reapertura (`_edge_cerrado`)."""

    def __init__(self, puerto, matar=matar_perfil, responde=edge_responde, sondeo_s=VIGILA_S, gracia=VIGILA_FALLOS):
        self.puerto, self.matar, self.responde = puerto, matar, responde
        self.sondeo_s, self.gracia = sondeo_s, gracia
        self.disparado = False
        self._parar = threading.Event()
        self._hilo = threading.Thread(target=self._vigilar, daemon=True)

    def _vigilar(self):
        fallos = 0
        while not self._parar.wait(self.sondeo_s):
            fallos = 0 if self.responde(self.puerto) else fallos + 1
            if fallos >= self.gracia:
                print(f'Edge {self.puerto} sin respuesta durante el lote: se cierra su perfil', flush=True)
                self.matar(self.puerto)
                self.disparado, fallos = True, 0

    def __enter__(self):
        self._hilo.start()
        return self

    def __exit__(self, *_):
        self._parar.set()
        self._hilo.join(5)
        return False


def _con_trabajo(url):
    """Pestaña que frena el reposo: cualquiera salvo en blanco o la portada de un chat (la deja el menú al abrir)."""
    url = (url or '').rstrip('/')
    if not url or url.startswith(('about:', 'edge://', 'chrome://')):
        return False
    return url not in {s.url.rstrip('/') for s in SITIOS.values()}


def _edge_cerrado(exc):
    return any(m in str(exc) for m in CERRADO)


# ---------------------------------------------------------------- la sesión

def avisar_login(puerto, horas=AVISO_H, ahora=None, ntfy=None, marca=None, nombre='Meta AI', titulo=None, texto=None):
    """Aviso por ntfy de que un chat web (`nombre`) pide iniciar sesión: como mucho uno cada `horas` por puerto
    (la marca va en .local). Devuelve True si se envió. Sin tema de ntfy el aviso queda solo en el registro.
    19/12: Copilot 9264/9266 se quedaron en la verificación de PingID desde las 03:15 y repitieron «SinSesion» cada
    5 min sin avisar; ahora reading-texts avisa con esta misma función para cualquier chat."""
    ahora = ahora or time.time
    marca = marca or Path(__file__).resolve().parents[1] / '.local' / f'meta-login-aviso-{puerto}.txt'
    try:
        if ahora() - marca.stat().st_mtime < horas * 3600:
            return False
    except OSError:
        pass
    try:
        if ntfy is None:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from pulso import ntfy_david as ntfy  # iniciar sesión: solo puede él
        enviado = bool(ntfy(titulo or f'{nombre} sin sesión',
                            texto or f'{nombre} pide iniciar sesión en el Edge del puerto {puerto}. '
                                     'Entra en la pestaña que ha quedado abierta; el bucle sigue solo.'))
    except Exception as exc:  # noqa: BLE001 - el aviso es un extra: nunca tumba el lote
        print(f'Aviso de sesión sin enviar: {type(exc).__name__}', flush=True)
        enviado = False
    try:
        marca.parent.mkdir(parents=True, exist_ok=True)
        marca.write_text(time.strftime('%Y-%m-%d %H:%M:%S') + (' ntfy enviado' if enviado else ' ntfy NO enviado'),
                         encoding='utf-8')
    except OSError:
        pass
    return enviado


def _pide_sesion(page):
    try:
        return any(page.get_by_role('button', name=n).count() or page.get_by_role('link', name=n).count()
                   for n in SIN_SESION) or bool(page.locator(ACCESO_SESION).count())
    except Exception:  # noqa: BLE001 - página ya cerrada: no se sabe
        return False


def _ir_al_chat(page, sitio):
    page.goto(sitio.url, timeout=60000)
    page.locator(sitio.compositor).first.wait_for(timeout=30000)
    _cerrar_cookies(page)
    _comprobar_cupo(page, sitio)


def _cerrar_pestana(page):
    try:
        page.close()
    except Exception:  # noqa: BLE001 - ya cerrada
        pass


def _guardar_cookies(estado):
    """Copia en memoria de las cookies de la última sesión buena, para reponerlas si el Edge se reinicia sin ellas.
    Nunca se escribe en un fichero (misma norma que `chatgpt_edge.copy_session` de RRSS)."""
    if time.time() - estado.get('cookies_t', 0) < COOKIES_S:
        return
    try:
        estado['cookies'], estado['cookies_t'] = estado['ctx'].cookies(), time.time()
    except Exception:  # noqa: BLE001 - sin copia no se repone nada, pero el lote sigue
        pass


def _reponer_cookies(estado):
    if not estado.get('cookies'):
        return False
    try:
        estado['ctx'].add_cookies(estado['cookies'])
        return True
    except Exception:  # noqa: BLE001
        return False


def _login_abierto(estado):
    pagina = estado.get('login')
    if pagina is None:
        return False
    try:
        return not pagina.is_closed()
    except Exception:  # noqa: BLE001 - Edge reiniciado: la pestaña ya no existe
        return False


def _abrir(contexto, sitio=SITIOS['meta'], estado=None):
    estado = {} if estado is None else estado
    if estado.get('login') is not None:  # la pestaña de inicio de sesión de un intento anterior
        _cerrar_pestana(estado.pop('login'))
    page = contexto.new_page()
    try:
        if estado.get('control'):
            page.on('response', lambda response: _limite_http(response, estado['control']))
        _ir_al_chat(page, sitio)
    except SinCupo:
        page.close()
        raise
    except Exception:
        if estado.get('control') and estado['control'].remaining() > 0:
            _cerrar_pestana(page)
            _comprobar_pausa(estado['control'])
        if not _pide_sesion(page):
            # La pestaña es nuestra: se cierra también cuando no llega a servir (antes quedaba abierta).
            _cerrar_pestana(page)
            raise
        # Sesión perdida (Edge reiniciado sin las cookies de sesión): primero las de la última sesión buena.
        if _reponer_cookies(estado):
            try:
                _ir_al_chat(page, sitio)
            except SinCupo:
                page.close()
                raise
            except Exception:  # noqa: BLE001 - la copia no valía: se pide a David
                pass
            else:
                print('Sesión de Meta AI repuesta desde la copia en memoria', flush=True)
                return page
        # A David: la pestaña de inicio de sesión se queda abierta (el reposo no cierra el Edge) y se avisa.
        estado['login'] = page
        try:
            page.bring_to_front()
        except Exception:  # noqa: BLE001 - es solo comodidad
            pass
        avisar_login(estado.get('puerto', PUERTO))
        raise SinSesion(f'{sitio.nombre} sin sesión en el Edge {estado.get("puerto", PUERTO)}') from None
    _guardar_cookies(estado)
    return page


def _comprobar_pausa(control):
    remaining = control.remaining()
    if remaining > 0:
        raise SinCupo(remaining, 'Meta AI: pausa global del servicio')


def _limite_http(response, control):
    if response.status == 429:
        control.pause(retry_after(response.all_headers().get('retry-after')))


def make_send(puerto=None, sitio='meta'):
    from playwright.sync_api import sync_playwright

    puerto = puerto or PUERTO
    sitio = SITIOS[sitio]
    control = Control(puerto)
    estado = {'puerto': puerto, 'fallos': 0, 'control': control}

    def preparar_edge():
        _comprobar_pausa(control)
        if control.busy(estado.get('lease')):
            if not edge_responde(puerto):
                raise RuntimeError('Edge ocupado por otro trabajador y sin respuesta')
        else:
            abrir_edge(puerto)

    def contexto():
        if 'ctx' not in estado:
            with file_lock(control.mutex):
                preparar_edge()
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

    def _reposo():
        """Cierra el Edge si no queda ninguna pestaña con trabajo (de este u otro bucle). True si lo cerró."""
        if 'ctx' not in estado or _login_abierto(estado):  # con el inicio de sesión abierto, David lo necesita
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

    def reposo():
        return control.when_idle(_reposo)

    def reiniciar():
        """Edge «vivo pero inútil»: se cierra (por CDP o, si no contesta, por su perfil) y el siguiente lote lo reabre."""
        def cerrar():
            estado['reinicio'] = time.time()
            estado['fallos'] = 0
            cerrar_edge(puerto, estado.get('nav'))
            soltar()
            return True
        return control.when_idle(cerrar, exclude=estado.get('lease'))

    def fallo():
        estado['fallos'] += 1
        if estado['fallos'] >= FALLOS_REINICIO and time.time() - estado.get('reinicio', 0) > REINICIO_MIN_S:
            print(f'{estado["fallos"]} fallos seguidos con el Edge {puerto}: se reinicia', flush=True)
            reiniciar()

    def intento(question, _port, wait_min, follow_up):
        def matar_si_solo(p):
            return control.when_idle(lambda: matar_perfil(p), exclude=estado.get('lease'))
        try:
            try:
                with Vigilante(puerto, matar=matar_si_solo):
                    resultado = _send(question, wait_min, follow_up)
            except (SinSesion, SinCupo):
                raise
            except Exception as exc:
                if not _edge_cerrado(exc):
                    raise
                # Edge cerrado (o colgado y cerrado por el vigilante) a mitad de lote: se reabre y se repite una vez.
                soltar()
                with Vigilante(puerto, matar=matar_si_solo):
                    resultado = _send(question, wait_min, follow_up)
        except (SinSesion, SinCupo):
            raise
        except Exception:
            fallo()
            raise
        estado['fallos'] = 0
        return resultado

    def send(question, _port, wait_min, follow_up):
        _comprobar_pausa(control)
        with control.worker(start=preparar_edge) as lease:
            estado['lease'] = lease
            try:
                _comprobar_pausa(control)
                return intento(question, _port, wait_min, follow_up)
            except SinCupo as exc:
                control.pause(exc.segundos)
                raise
            finally:
                estado.pop('lease', None)

    def _send(question, wait_min, follow_up):
        plazo = max(120, wait_min * 60)
        try:
            page = _abrir(contexto(), sitio, estado)
        except (SinSesion, SinCupo):
            raise
        except Exception:
            # Edge reiniciado o conexión CDP caída: se reconecta en el siguiente intento.
            soltar()
            raise
        try:
            message, n = question, 0
            while message:
                _comprobar_pausa(control)
                previas = page.evaluate(LEER, sitio.respuesta)['n']
                try:
                    _enviar(page, message, sitio)
                    answer = _esperar_respuesta(page, previas, plazo, sitio, control=control)
                except Exception:
                    # Clic que no entra o respuesta que no llega: si el motivo es el cupo, que se diga así.
                    _comprobar_cupo(page, sitio)
                    raise
                n += 1
                if n == 1 and not answer:
                    raise RuntimeError(f'respuesta vacía de {sitio.nombre}')
                message = follow_up(answer, n)
        finally:
            _cerrar_pestana(page)

    send.origen = sitio.origen
    send.reposo = reposo
    atexit.register(reposo)
    return send
