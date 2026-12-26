"""Lector de fichas de amazon.es con un Edge de verdad (perfil propio, puerto CDP 9275).

La lectura por urllib dejó de servir: Amazon pinta el selector de formatos, los precios y Audible en el navegador y
la maqueta antigua (`tmm-grid-swatch-*`) ya no sale en el HTML. Aquí un Edge carga la ficha como una persona (espera a
que pinte, mueve el ratón, baja con la rueda a trozos irregulares), `amazon_edge_extraer.js` lee lo pintado y el JSON se
incrusta en el HTML devuelto como `<script type="application/json" id="edge-extract">`: los lectores de siempre
(`page_title`, `page_rating`, `page_synopsis`...) siguen leyendo el HTML y `reading_amazon_market.edge_extract` lee el
bloque nuevo. `fetch(url)` tiene la firma de `fetch_amazon_page`, así que los barridos lo usan sin cambiar.

Uso suelto: python scripts/amazon_edge.py https://www.amazon.es/dp/8427248423
"""
import json
import os
import random
import socket
import subprocess
import threading
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

PUERTO = int(os.environ.get('AMAZON_EDGE_PUERTO', '9275'))
PERFIL = Path(os.environ.get('AMAZON_EDGE_PERFIL', Path(os.environ.get('LOCALAPPDATA', '.')) / 'edge-amazon-lector'))
EDGE = os.environ.get('AMAZON_EDGE_EXE', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
EXTRACTOR = Path(__file__).with_name('amazon_edge_extraer.js')
CARGA_S = 45          # tope de espera a que la ficha termine de cargar
ARRANQUE_S = 40       # tope de espera a que un Edge recién lanzado abra su puerto
ENTERA_S = 12         # tope de espera a los bloques que solo cargan al bajar por la ficha
PAGINAS_POR_PESTANA = 100  # como el barrido: la misma pestaña todo el día llegó a 619 MB en 7 h (25/12)
OCUPADO_S = 90        # un Edge que escucha y no contesta se espera tanto antes de tratarlo como colgado
SW_SHOWMINNOACTIVE = 7
EXTRA_FLAGS = []      # opciones propias de quien reutiliza el lanzador (el barrido quita imágenes, GPU...)
VIDA_PESTANA_S = 900  # y la que lee poco también se renueva: una sola página con su JavaScript abierta 48 min tenía 470 MB (26/12)
BLANCA_S = 30         # una pestaña about:blank ajena que lleva tanto en blanco sobra
_PROPIAS = set()      # ids de pestañas de Lectores vivos de este proceso
_BLANCAS_VISTAS = {}  # id de pestaña about:blank -> primera vez que se vio (time.time())


def _json(path, method='GET'):
    from urllib.request import Request
    with urlopen(Request(f'http://127.0.0.1:{PUERTO}{path}', method=method), timeout=10) as r:
        return json.loads(r.read().decode('utf-8'))


def edge_vivo():
    try:
        _json('/json/version')
        return True
    except OSError:
        return False


def procesos_del_perfil():
    """PowerShell que lista los msedge de PERFIL exacto (seguido de espacio o comilla, no de otro sufijo)."""
    import re
    # los hijos lo llevan entre comillas (--user-data-dir="C:\...\perfil"), el principal sin ellas
    patron = ('--user-data-dir="?' + re.escape(str(PERFIL)) + r'("|\s|$)').replace("'", "''")
    return ("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
            f"Where-Object {{ $_.CommandLine -match '{patron}' }}")


def cerrar_perfil_colgado():
    """Cierra los Edge de PERFIL cuando el puerto no responde.

    22/12: el Edge de listados se colgó con el puerto abierto y sin contestar. Cada lanzar_edge abría otro msedge con
    el mismo perfil, que se entregaba a la instancia colgada y se quedaba esperando: 21 procesos y el lector parado.
    El perfil es exclusivo del lector, así que lo que quede con él y sin responder sobra.
    """
    if os.name != 'nt':
        return
    orden = procesos_del_perfil() + " | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    try:
        subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', orden], timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError):
        pass


def estado_edge():
    """'vivo', 'ocupado' (algo escucha pero no contesta a tiempo) o 'apagado' (nadie escucha en el puerto)."""
    try:
        _json('/json/version')
        return 'vivo'
    except (socket.timeout, TimeoutError):
        return 'ocupado'
    except URLError as exc:
        return 'ocupado' if isinstance(exc.reason, (socket.timeout, TimeoutError)) else 'apagado'
    except (OSError, ValueError):
        return 'apagado'


def argumentos_edge():
    """Línea de órdenes del Edge de PUERTO/PERFIL: minimizado, sin aviso de «restaurar páginas» y con EXTRA_FLAGS."""
    return [EDGE, f'--remote-debugging-port={PUERTO}', f'--user-data-dir={PERFIL}', '--no-first-run',
            '--no-default-browser-check', '--disable-extensions', '--hide-crash-restore-bubble',
            '--disable-session-crashed-bubble', '--start-minimized', '--window-size=1366,900',
            *EXTRA_FLAGS, 'about:blank']


def _arranque_sin_foco():
    """STARTUPINFO que abre la primera ventana minimizada y SIN activarla: no roba el foco a quien esté escribiendo."""
    if os.name != 'nt':
        return None
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = SW_SHOWMINNOACTIVE
    return info


_LANZANDO = threading.Lock()  # dos pestañas en dos hilos no lanzan dos Edge con el mismo perfil


def lanzar_edge():
    with _LANZANDO:
        _lanzar_edge()


def _lanzar_edge():
    """Levanta el Edge de PUERTO/PERFIL si no está, sin matar uno que solo está ocupado.

    23/12: con 4 pestañas cargando, /json/version tardaba más de 10 s; edge_vivo() lo daba por muerto,
    cerrar_perfil_colgado() lo mataba y el Edge nuevo salía en primer plano con el aviso «se cerró de forma inesperada»
    (08:26 y 10:27). Ahora un puerto que escucha y no contesta se espera hasta OCUPADO_S; solo entonces es un cuelgue.
    """
    estado = estado_edge()
    limite = time.time() + OCUPADO_S
    while estado == 'ocupado' and time.time() < limite:
        time.sleep(3)
        estado = estado_edge()
    if estado == 'vivo':
        return
    cerrar_perfil_colgado()
    PERFIL.mkdir(parents=True, exist_ok=True)
    flags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    # 23/12: Edge sobrevive al lector; si hereda su stdout (bucle.log) lo deja bloqueado y el siguiente arranque de la
    # tarea muere en silencio. Ningún handle del lector pasa a Edge.
    subprocess.Popen(argumentos_edge(), creationflags=flags, startupinfo=_arranque_sin_foco(),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    limite = time.time() + ARRANQUE_S
    while time.time() < limite:
        if edge_vivo():
            marcar_blancas_de_arranque()
            return
        time.sleep(1)
    raise OSError(f'Edge {PUERTO} sin puerto')


def marcar_blancas_de_arranque():
    """La about:blank con la que arranca Edge no la usa nadie: limpiar_blancas la cerrará sin esperar BLANCA_S."""
    try:
        for t in _json('/json/list'):
            if t.get('type') == 'page' and t.get('url') == 'about:blank' and t.get('id') not in _PROPIAS:
                _BLANCAS_VISTAS[t['id']] = 0.0
    except (OSError, ValueError):
        pass


def crear_pestana_fondo():
    """Pestaña nueva sin activar la ventana (23/12: /json/new la activaba y restauraba, y Edge saltaba al primer plano).

    CDP de navegador Target.createTarget con background=true; la URL ws de la pestaña sale de /json/list por targetId.
    Si algo falla, cae a /json/new como antes.
    """
    import websocket
    try:
        ws_nav = websocket.create_connection(_json('/json/version')['webSocketDebuggerUrl'], timeout=10,
                                             suppress_origin=True)
        try:
            ws_nav.send(json.dumps({'id': 1, 'method': 'Target.createTarget',
                                    'params': {'url': 'about:blank', 'background': True}}))
            for _ in range(50):
                msg = json.loads(ws_nav.recv())
                if msg.get('id') == 1:
                    if 'error' in msg:
                        raise OSError(str(msg['error']))
                    tid = msg['result']['targetId']
                    break
            else:
                raise OSError('createTarget sin respuesta')
        finally:
            ws_nav.close()
        for t in _json('/json/list'):
            if t.get('id') == tid and t.get('webSocketDebuggerUrl'):
                return t
        raise OSError('pestaña creada no listada')
    except Exception:  # noqa: BLE001 - cualquier fallo: método antiguo
        return _json('/json/new?about:blank', method='PUT')


def minimizar(lector):
    """Minimiza la ventana de la pestaña (no pinta, no molesta); si no se puede, se ignora."""
    try:
        w = lector.send('Browser.getWindowForTarget') or {}
        if w.get('windowId'):
            lector.send('Browser.setWindowBounds', {'windowId': w['windowId'], 'bounds': {'windowState': 'minimized'}})
    except Exception:  # noqa: BLE001
        pass


def limpiar_blancas(ahora=None):
    """Cierra las pestañas about:blank ajenas a todo Lector vivo que llevan en blanco más de BLANCA_S.

    Nunca toca pestañas con otra URL (amazon incluida) ni las propias. Devuelve los ids cerrados.
    """
    ahora = time.time() if ahora is None else ahora
    cerradas = []
    try:
        pestanas = _json('/json/list')
    except (OSError, ValueError):
        return cerradas
    blancas = {t['id'] for t in pestanas
               if t.get('type') == 'page' and t.get('url') == 'about:blank' and t.get('id') not in _PROPIAS}
    for tid in list(_BLANCAS_VISTAS):
        if tid not in blancas:
            del _BLANCAS_VISTAS[tid]
    for tid in blancas:
        desde = _BLANCAS_VISTAS.setdefault(tid, ahora)
        if ahora - desde > BLANCA_S:
            try:
                _json(f'/json/close/{tid}')
            except (OSError, ValueError):  # /json/close responde texto plano, no JSON
                pass
            _BLANCAS_VISTAS.pop(tid, None)
            cerradas.append(tid)
    return cerradas


class Lector:
    """Una pestaña propia del Edge lector; se cierra al salir del `with`."""

    def __init__(self):
        self.ws = None
        self.tab = None
        self.n = 0
        self.paginas = 0  # cargadas en la pestaña actual
        self.abierta = time.monotonic()  # cuándo se abrió la pestaña actual (reloj monótono)
        self.extractor = EXTRACTOR.read_text(encoding='utf-8')

    def __enter__(self):
        self.abrir()
        return self

    def __exit__(self, *exc):
        self.cerrar()

    def abrir(self):
        import websocket  # websocket-client
        # 22/12: un Edge lento dejó caer create_connection con WebSocketTimeoutException, que no es OSError; los turnos
        # llaman a abrir() fuera de su try y el bucle entero murió (lector de listados parado hasta el arranque diario).
        # Cualquier fallo al abrir sale como OSError y sin pestaña a medias: el turno lo cuenta como error y sigue.
        try:
            lanzar_edge()
            self.tab = crear_pestana_fondo()
            _PROPIAS.add(self.tab['id'])
            self.ws = websocket.create_connection(self.tab['webSocketDebuggerUrl'], timeout=CARGA_S, suppress_origin=True,
                                                  skip_utf8_validation=True)  # en Python puro costaba 1 s por ficha (25/12)
            self.paginas, self.abierta = 0, time.monotonic()
            self.send('Page.enable')
            minimizar(self)
            # 25/12: con la ventana minimizada cada movimiento de ratón esperaba 5 s a un fotograma que no llega (15 s
            # por página). Con el foco simulado la pestaña responde al momento y la ventana sigue minimizada.
            self.send('Emulation.setFocusEmulationEnabled', {'enabled': True})
            limpiar_blancas()
        except OSError:
            self.cerrar()
            raise
        except Exception as exc:  # noqa: BLE001 - websocket-client y respuestas raras de /json/new
            self.cerrar()
            raise OSError(f'Edge lector sin abrir: {exc!r}') from exc

    def cerrar(self):
        try:
            if self.ws:
                self.ws.close()
            if self.tab:
                _PROPIAS.discard(self.tab['id'])
                _json(f"/json/close/{self.tab['id']}")
        except (OSError, ValueError):  # /json/close responde texto plano, no JSON
            pass
        self.ws = self.tab = None

    def gastada(self):
        """La pestaña ha leído ya PAGINAS_POR_PESTANA o lleva abierta más de VIDA_PESTANA_S."""
        return self.paginas >= PAGINAS_POR_PESTANA or time.monotonic() - self.abierta > VIDA_PESTANA_S

    def renovar(self):
        """Cambia de pestaña para soltar la memoria acumulada. Abre la nueva antes de cerrar la vieja: si fuera la
        única, cerrarla primero cerraría Edge entero."""
        vieja = Lector.__new__(Lector)
        vieja.ws, vieja.tab = self.ws, self.tab
        self.ws = self.tab = None
        try:
            self.abrir()
        finally:
            vieja.cerrar()

    def send(self, method, params=None):
        self.n += 1
        mid = self.n
        self.ws.send(json.dumps({'id': mid, 'method': method, 'params': params or {}}))
        limite = time.time() + CARGA_S
        while time.time() < limite:
            msg = json.loads(self.ws.recv())
            if msg.get('id') == mid:
                if 'error' in msg:
                    raise OSError(f"CDP {method}: {msg['error']}")
                return msg.get('result', {})
        raise OSError(f'CDP {method}: sin respuesta')

    def evaluar(self, expresion):
        r = self.send('Runtime.evaluate', {'expression': expresion, 'returnByValue': True, 'awaitPromise': True})
        if r.get('exceptionDetails'):
            raise ValueError(f"Extractor: {json.dumps(r['exceptionDetails'])[:300]}")
        return r.get('result', {}).get('value')

    def _raton(self, x, y):
        self.send('Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': x, 'y': y})

    def mirar(self):
        """Un vistazo corto y un movimiento de ratón. Sin scroll: la ficha recién cargada ya trae en el HTML los
        formatos, la edad, la serie, las categorías, la sinopsis, la biografía y las reseñas (sondeo del 21/12/2026,
        docs/decisiones/0011-amazon-fuentes-edge.md). 23/12 (David): solo se abre y se copia; el captcha sigue
        frenando con su espera creciente."""
        time.sleep(random.uniform(0.2, 0.6))
        x, y = random.randint(300, 900), random.randint(200, 600)
        nx, ny = random.randint(150, 1200), random.randint(120, 780)
        for paso in range(1, 4):
            self._raton(x + (nx - x) * paso // 3, y + (ny - y) * paso // 3)
            time.sleep(random.uniform(0.02, 0.05))

    def cargar(self, url):
        if self.gastada():
            self.renovar()
        self.paginas += 1
        self.send('Page.navigate', {'url': url})
        limite = time.time() + CARGA_S
        time.sleep(0.4)
        # 23/12: el HTML ya está entero en `interactive`; esperar a `complete` era esperar imágenes y anuncios.
        while time.time() < limite:
            if self.evaluar('document.readyState') in ('interactive', 'complete'):
                return
            time.sleep(0.25)

    def pintar_entera(self, tope=ENTERA_S):
        """Hace que Amazon pinte los bloques de abajo («también compraron», más vendidos, vídeos). Solo se cargan al
        verse, y la ventana del lector está minimizada: se simula una pantalla tan alta como la página. 25/12/2026: la
        ficha sale completa en unos 6 s; bajar con la ventana minimizada no los cargaba ni en 12."""
        self.send('Emulation.setDeviceMetricsOverride', {'width': 1300, 'height': 14000, 'deviceScaleFactor': 1, 'mobile': False})
        try:
            limite, antes, iguales = time.time() + tope, None, 0
            while time.time() < limite and iguales < 3:
                time.sleep(1)
                ahora = self.evaluar("document.querySelectorAll('.a-carousel-container [data-a-carousel-options], "
                                     ".a-carousel-container, [data-hook=\"review\"], [data-video-url]').length")
                iguales, antes = iguales + 1 if ahora == antes else 0, ahora
        finally:
            self.send('Emulation.clearDeviceMetricsOverride')

    def fetch(self, url, entera=False):
        """HTML de la ficha con el bloque `edge-extract` incrustado. HTTPError 404 si Amazon dice que no existe.
        `entera`: espera también a lo que solo carga al bajar por la página (pintar_entera)."""
        if self.ws is None:
            self.abrir()
        try:
            self.cargar(url)
            self.mirar()
            if entera:
                self.pintar_entera()
            extraido = self.evaluar(self.extractor)
            documento = self.evaluar('document.documentElement.outerHTML') or ''
        except (OSError, ValueError):
            self.cerrar()  # pestaña perdida o Edge cerrado: la próxima ficha abre otra
            raise
        except Exception as exc:  # websocket cerrado a mitad: es fallo de red de esta ficha
            self.cerrar()
            raise OSError(f'Edge lector: {exc!r}') from exc
        datos = json.loads(extraido or '{}')
        if datos.get('no_encontrada'):
            raise HTTPError(url, 404, 'Ficha no encontrada', None, None)
        bloque = json.dumps(datos, ensure_ascii=False).replace('</', '<\\/')
        return f'{documento}\n<script type="application/json" id="edge-extract">{bloque}</script>'


class LectorLigero(Lector):
    """Ficha servida al Edge sin ejecutar la página ni bajar imágenes; el bloque lo saca amazon_plano del HTML.

    25/12: el barrido de categorías lleva meses navegando así, a unas 2.000 páginas por hora y sin un control de Amazon,
    mientras las peticiones sueltas de fichas (amazon_plano.fetch) se frenan por encima de ~200. Trae lo mismo que ellas."""

    def abrir(self):
        super().abrir()
        from amazon_barrido import IMAGENES
        self.send('Emulation.setScriptExecutionDisabled', {'value': True})
        self.send('Network.enable')
        self.send('Network.setBlockedURLs', {'urls': IMAGENES})

    def fetch(self, url, entera=False):
        import amazon_plano
        if self.ws is None:
            self.abrir()
        try:
            self.cargar(url)
            documento = self.evaluar('document.documentElement.outerHTML') or ''
        except (OSError, ValueError):
            self.cerrar()
            raise
        except Exception as exc:  # websocket cerrado a mitad
            self.cerrar()
            raise OSError(f'Edge lector: {exc!r}') from exc
        return amazon_plano.con_bloque(documento, url)

    def varias(self, urls):
        """{url: HTML o HTTPError/OSError}: las fichas de una tanda, pedidas a la vez desde la pestaña ya en amazon.es."""
        if self.ws is None:
            self.abrir()
            self.en_amazon = False
        try:
            if not getattr(self, 'en_amazon', False) or self.gastada():
                self.cargar(urls[0])  # renueva la pestaña si ya acumula muchas
                self.en_amazon = True
            self.paginas += len(urls)
            pedidas = self.evaluar(VARIAS % json.dumps(list(urls)))
        except (OSError, ValueError):
            self.cerrar()
            raise
        except Exception as exc:  # websocket cerrado a mitad
            self.cerrar()
            raise OSError(f'Edge lector: {exc!r}') from exc
        return {u: (html if estado == 200 else HTTPError(u, estado, 'Amazon', None, None) if estado else OSError(html))
                for u, estado, html in pedidas}


VARIAS = """Promise.all(%s.map(u => fetch(u, {credentials: 'include', signal: AbortSignal.timeout(30000)})
    .then(async r => [u, r.status, await r.text()]).catch(e => [u, 0, String(e)])))"""


class LectorParalelo:
    """`fetch(url)` para varios hilos: quien llega con la pestaña ocupada espera, y el siguiente turno se lleva de una vez
    todo lo que se haya juntado (hasta `tanda`). 25/12/2026: de una en una eran ~600 libros por hora; así, unos 5.000."""

    def __init__(self, ligero, tanda=16, juntar=0.05):
        self.ligero, self.tanda, self.juntar = ligero, tanda, juntar
        self._cola = []
        self._apuntar, self._turno = threading.Lock(), threading.Lock()

    def fetch(self, url):
        import amazon_plano
        ficha = [url, None]  # propia de esta llamada: dos hilos pueden pedir la misma dirección
        with self._apuntar:
            self._cola.append(ficha)
        while ficha[1] is None:
            with self._turno:
                if ficha[1] is None:
                    time.sleep(self.juntar)
                    self._tanda()
        if isinstance(ficha[1], Exception):
            raise ficha[1]
        return amazon_plano.con_bloque(ficha[1], url)

    def _tanda(self):
        with self._apuntar:
            van, self._cola = self._cola[:self.tanda], self._cola[self.tanda:]
        try:
            llegadas = self.ligero.varias(list(dict.fromkeys(u for u, _ in van)))
        except Exception as exc:  # noqa: BLE001 - la tanda entera falla; nadie puede quedarse esperando
            llegadas = {u: exc for u, _ in van}
        for ficha in van:
            ficha[1] = llegadas.get(ficha[0]) or OSError('Amazon no respondió')


_LECTOR = None


def lector():
    """La pestaña compartida del lector: fichas (fetch) y listados (amazon_listados) se turnan en ella."""
    global _LECTOR
    if _LECTOR is None:
        _LECTOR = Lector()
    return _LECTOR


def fetch(url):
    """Igual que `reading_amazon_market.fetch_amazon_page`, con el Edge lector; la pestaña se reutiliza."""
    return lector().fetch(url)


def cerrar():
    global _LECTOR
    if _LECTOR is not None:
        _LECTOR.cerrar()
        _LECTOR = None


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.path.insert(0, str(Path(__file__).parent))
    from reading_amazon_market import edge_extract
    try:
        for u in sys.argv[1:]:
            print(json.dumps(edge_extract(fetch(u)), ensure_ascii=False, indent=1))
    finally:
        cerrar()
