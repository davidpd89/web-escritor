"""Microsoft 365 Copilot Chat (cuenta Business) por CDP en un navegador propio ya abierto (18/12/2026).

Mismo contrato que gemini_web: send(question, port, wait_min, follow_up) de reading-texts.converse.
Una pestaña fija por carril y varios lotes seguidos en el mismo «Chat temporal» (19/12: un chat por lote obligaba
a login y chat nuevos cada vez); chat nuevo al gastar MAX_TURNOS_CHAT o tras un error. Copilot no guarda esa
conversación en el historial, así que no queda nada que borrar al terminar. Si Microsoft pide el PingID se avisa
por ntfy («PING ID pc personal») y se espera en la misma pestaña hasta 20 min a que David lo meta. Work IQ (datos de la cuenta de trabajo: correo, archivos, reuniones) se apaga:
las fichas solo necesitan la web. Las pausas del servicio van en su propio directorio de control.
La sesión del chat vive en la pestaña: cada pestaña nueva de /home pasa por el login de Microsoft con la cuenta
recordada (un clic, y el SSO de la empresa entra sin pedir nada). La raíz copilot.cloud.microsoft enseña la
portada comercial aunque haya cuenta, por eso se entra por /home. Solo se pide ayuda si Microsoft pide contraseña.
"""
import re
import time
from urllib.parse import urlparse

from chat_envio import conectar, editor_vacio, enviar, esperar_respuesta, ultima_respuesta, vigilar_pagina
from meta_control import Control, control_dir, file_lock

# Cargar la página tarda segundos: una navegación que no acaba en 90 s está colgada; no se espera el turno entero.
NAVEGAR_MS = 90000
# 19/12: Copilot responde en 1-2 min; con 20 min por turno un turno atascado retenía 6 libros media hora.
TURNO_MAX_S = 6 * 60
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

# 19/12: con dos carriles y turnos de corrección, Copilot contesta en el chat «No podemos responder temporalmente a
# este volumen de solicitudes». Antes se tomaba por respuesta (o se agotaba el turno) y se seguía mandando, lo que
# alargaba el bloqueo. Ahora pausa a los dos carriles (pause.json compartido) con espera creciente y entre mensajes
# de cualquier carril queda un hueco. 19/12 22:00: con 5-10-12 min el aviso volvía en cada intento (la ventana de
# Copilot es más larga): esperas de hasta 1 h, que el hijo cumple en tramos de TRAMO_PAUSA_S (cada tramo escribe
# una línea, así el supervisor, que da por colgado al hijo tras 15 min sin salida, no lo reinicia).
LIMITE = re.compile(r'volumen de solicitudes|volume of requests|too many requests', re.I)
LIMITE_ESPERAS_S = (5 * 60, 15 * 60, 30 * 60, 60 * 60)
# 22/12 (David): un solo carril de Copilot al doble de ritmo; antes 60 s repartidos entre dos carriles (9264 y 9266).
# Si Copilot avisa de volumen, LIMITE_ESPERAS_S ya pausa 5/15/30/60 min.
ESPACIO_ENVIOS_S = 3  # 25/12: un solo carril y sin avisos de volumen con 30; el aviso, si vuelve, pausa solo
TRAMO_PAUSA_S = 10 * 60


def avisos_limite(page):
    try:
        return page.get_by_text(LIMITE).count()
    except Exception:  # página cerrada o navegando: el siguiente vistazo lo verá
        return 0


def espera_limite(seguidos):
    return LIMITE_ESPERAS_S[min(seguidos, len(LIMITE_ESPERAS_S)) - 1]


def espaciar(control, sleep=time.sleep, clock=time.time):
    """Deja ESPACIO_ENVIOS_S entre mensajes de cualquier carril; el último envío vive junto a pause.json."""
    path = control.root / 'ultimo-envio.json'
    with file_lock(control.root / 'envio.lock'):
        try:
            ultimo = float(path.read_text())
        except (OSError, ValueError):
            ultimo = 0
        hueco = ultimo + ESPACIO_ENVIOS_S - clock()
        if hueco > 0:
            sleep(hueco)
        path.write_text(str(clock()))


def comprobar_pausa(control, sleep=time.sleep):
    remaining = control.remaining()
    if remaining and remaining <= PAUSA_CORTA_S:
        sleep(remaining)
        remaining = control.remaining()
    if remaining:
        raise SinCupo(min(remaining, TRAMO_PAUSA_S))


def limpiar(text):
    # Copilot marca a veces la respuesta como «Borrador» encima del texto.
    text = text.strip()
    for prefix in ('Borrador\n', 'Draft\n', 'Copilot said:', 'Copilot dijo:'):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    return text


def respuesta(page):
    return ultima_respuesta(page, RESPONSE)


def esperar(page, previous, deadline, control, clock=time.monotonic, vigilar=None):
    def latido():
        if vigilar:
            vigilar()
        comprobar_pausa(control)
    return limpiar(esperar_respuesta(page, lambda p: respuesta(p), STOP, previous, deadline, latido, 'Copilot', clock))


def en_chat(page, timeout_ms, clock=time.monotonic):
    """True con el editor visible; False en cuanto la página pide entrar (login o portada) o se acaba el plazo."""
    deadline = clock() + timeout_ms / 1000
    while clock() < deadline:
        if page.locator(EDITOR).count():
            return True
        if LOGIN in page.url or en_verificacion(page.url) or page.locator(ENTRAR).filter(has_text=ENTRAR_TEXTO).count():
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


MICROSOFT = ('cloud.microsoft', 'microsoft.com', 'microsoftonline.com', 'office.com', 'live.com', 'msauth.net',
             'msftauth.net', 'office.net', 'sharepoint.com')
# 19/12: tras la cuenta, la empresa pide PingID en otra web; David lo mete a mano. Antes se esperaban 4 min, se
# cerraba la pestaña y el siguiente lote abría otra con un PingID nuevo: el código metido ya no servía para nada.
PINGID_ESPERA_S = 20 * 60
PINGID_LATIDO_S = 4 * 60  # una línea en el registro: el lanzador corta al hijo que no escribe en 30 min
PINGID_AVISO_H = 10 / 60


def en_verificacion(url):
    """True fuera de Microsoft durante el login: la verificación de la empresa (PingID u otra)."""
    host = (urlparse(url).hostname or '').lower()
    if not host or host in ('about', 'blank'):
        return False
    return 'ping' in host or not any(host == d or host.endswith('.' + d) for d in MICROSOFT)


def avisar_pingid(puerto):
    """ntfy a David: «PING ID pc personal», como mucho uno cada 10 min por puerto. Nunca tumba el lote."""
    try:
        import meta_web
        return meta_web.avisar_login(
            puerto, horas=PINGID_AVISO_H, nombre='Copilot', titulo='PING ID pc personal',
            texto=f'Copilot pide PingID en el Edge del puerto {puerto} del PC personal. Mételo en esa pestaña: '
                  'el carril espera y sigue solo.',
            marca=meta_web.Path(meta_web.__file__).resolve().parents[1] / '.local' / f'copilot-pingid-aviso-{puerto}.txt')
    except Exception as exc:  # noqa: BLE001 - el aviso es un extra
        print(f'Aviso de PingID sin enviar: {type(exc).__name__}', flush=True)
        return False


def iniciar_sesion(page, timeout_ms=60000, clock=time.monotonic, aviso=None):
    """Entra con la cuenta recordada. False si la página no es ni la portada pública ni el login de Microsoft.

    En la verificación de la empresa (PingID) avisa con `aviso()` y espera hasta PINGID_ESPERA_S sin volver a pulsar
    la cuenta, que reiniciaría la verificación."""
    if LOGIN not in page.url and not en_verificacion(page.url):
        boton = page.locator(ENTRAR).filter(has_text=ENTRAR_TEXTO)
        if not boton.count():
            return False
        boton.first.click(timeout=CLIC_MS)
    deadline = clock() + timeout_ms / 1000
    ultimo_clic = verificando = latido = None
    while clock() < deadline:
        page.wait_for_timeout(1000)
        if LOGIN not in page.url:
            if page.locator(EDITOR).count():
                return True
            if en_verificacion(page.url):
                ahora = clock()
                if verificando is None:
                    verificando = latido = ahora
                    deadline = max(deadline, ahora + PINGID_ESPERA_S)
                    print('Copilot espera la verificación de la empresa (PingID); aviso por ntfy', flush=True)
                    if aviso:
                        aviso()
                elif ahora - latido >= PINGID_LATIDO_S:
                    latido = ahora
                    print(f'Copilot sigue esperando PingID ({int((ahora - verificando) // 60)} min)', flush=True)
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
    # Por orden de llegada, no cuántas hay: Copilot solo deja en pantalla las últimas (3 el 25/12) y desde ahí el recuento no
    # subía nunca; cada mensaje se daba por no recibido, se mandaba tres veces y se perdía el lote.
    antes = ultima_respuesta(page, PREGUNTA)['n']
    for intento in range(intentos):
        if intento == 0 or editor_vacio(editor):
            escribir(page, editor, message)
        enviar(page, editor, SEND, STOP)
        for _ in range(max(1, espera_ms // 500)):
            if ultima_respuesta(page, PREGUNTA)['n'] > antes:
                return intento
            page.wait_for_timeout(500)
    raise RuntimeError(f'Copilot no recibió el mensaje tras {intentos} envíos')


DOMINIOS = ('cloud.microsoft', 'microsoft.com', 'office.com')
# 19/12 (David): un chat por lote era lento (pestaña, login y chat nuevos cada vez) y Copilot no aprendía el formato.
# Varios lotes van seguidos en el mismo chat; uno nuevo al llegar a este número de turnos, tras un error o si el chat
# se llena (entonces el lote falla y el siguiente empieza chat nuevo). Cada lote usa de 1 a 4 turnos.
MAX_TURNOS_CHAT = 24
TURNOS_LOTE = 4


def adoptar(browser):
    """Pestaña de Copilot que ya está en el Edge del carril (de un hijo anterior o de un PingID a medias): con el
    editor primero, luego la del login o la verificación; None si no hay ninguna."""
    paginas = [p for p in browser.contexts[0].pages if not p.is_closed()]
    for p in paginas:
        try:
            if 'cloud.microsoft' in (urlparse(p.url).hostname or '') and p.locator(EDITOR).count():
                return p
        except Exception:  # pestaña cerrándose
            continue
    for p in paginas:
        if LOGIN in p.url or en_verificacion(p.url):
            return p
    return None


def make_send(puerto, aviso=None):
    """Se conecta únicamente al puerto explícito. Nunca abre ni cierra el navegador.

    La conexión y la pestaña duran entre lotes (la sesión del chat es por pestaña: cada pestaña nueva pasaba por el
    login y el PingID). Al acabar el proceso la pestaña queda en el Edge y el siguiente hijo la adopta."""
    if not isinstance(puerto, int) or not 1 <= puerto <= 65535:
        raise ValueError('Se requiere un puerto CDP explícito válido')
    control = Control(puerto, root=control_dir() / 'copilot')
    lifecycle = Control(puerto)
    aviso = aviso or (lambda: avisar_pingid(puerto))
    estado = {'pw': None, 'browser': None, 'page': None, 'turnos': None}

    def soltar():
        """Desconecta Playwright sin cerrar la pestaña (un PingID a medias sigue valiendo)."""
        try:
            if estado['pw'] is not None:
                estado['pw'].stop()
        except Exception:  # CDP ya caído
            pass
        estado.update(pw=None, browser=None, page=None, turnos=None)

    def pagina(timeout_ms):
        page, browser = estado['page'], estado['browser']
        try:
            if page is not None and browser.is_connected() and not page.is_closed():
                return page
        except Exception:  # conexión rota: se rehace abajo
            pass
        soltar()
        from playwright.sync_api import sync_playwright
        estado['pw'] = sync_playwright().start()
        try:
            browser = conectar(estado['pw'], puerto, timeout_ms, DOMINIOS)
            page = adoptar(browser) or browser.contexts[0].new_page()
        except Exception:
            soltar()
            raise
        estado.update(browser=browser, page=vigilar_pagina(page, timeout_ms, control, DOMINIOS), turnos=None)
        return estado['page']

    def chat_nuevo(page, timeout_ms):
        if not en_verificacion(page.url):  # a mitad de PingID no se navega: se perdería lo que David mete
            page.goto(URL, wait_until='domcontentloaded', timeout=min(timeout_ms, NAVEGAR_MS))
        comprobar_pausa(control)
        if not en_chat(page, min(timeout_ms, 90000)) and not iniciar_sesion(page, min(timeout_ms, 240000),
                                                                             aviso=aviso):
            raise RuntimeError(f'Copilot sin editor ni login en {page.url[:80]}')
        if en_verificacion(page.url) or LOGIN in page.url or 'cloud.microsoft' not in page.url:
            page.goto(URL, wait_until='domcontentloaded', timeout=min(timeout_ms, NAVEGAR_MS))
        page.locator(EDITOR).first.wait_for(state='visible', timeout=min(timeout_ms, 90000))
        preparar(page)
        estado['turnos'] = 0

    def send(question, _port, wait_min, follow_up):
        turn_seconds = min(TURNO_MAX_S, max(120, wait_min * 60))
        timeout_ms = turn_seconds * 1000
        comprobar_pausa(control)
        with lifecycle.worker():
            page = pagina(timeout_ms)
            try:
                turnos = estado['turnos']
                if turnos is None or turnos + TURNOS_LOTE > MAX_TURNOS_CHAT or not page.locator(EDITOR).count():
                    chat_nuevo(page, timeout_ms)
                editor = page.locator(EDITOR).first
                message, turn = question, 0
                while message:
                    comprobar_pausa(control)
                    espaciar(control)
                    previous = respuesta(page)['n']
                    limites = avisos_limite(page)
                    mandar(page, editor, message)
                    estado['turnos'] += 1

                    def vigilar():
                        if avisos_limite(page) > limites:
                            estado['limites'] = estado.get('limites', 0) + 1
                            control.pause(espera_limite(estado['limites']))
                            print(f'Copilot: límite de solicitudes; pausa de {espera_limite(estado["limites"]) // 60} '
                                  'min para los dos carriles', flush=True)
                            raise SinCupo(min(espera_limite(estado['limites']), TRAMO_PAUSA_S))

                    try:
                        answer = esperar(page, previous, time.monotonic() + turn_seconds, control, vigilar=vigilar)
                    except SinCupo:
                        raise
                    except Exception:
                        vigilar()  # el aviso a veces no cuenta como respuesta: el turno se agota y el aviso está ahí
                        raise
                    vigilar()
                    estado['limites'] = 0
                    turn += 1
                    message = follow_up(answer, turn)
            except Exception:
                estado['turnos'] = None  # el siguiente lote empieza chat nuevo
                try:
                    if not estado['browser'].is_connected() or page.is_closed():
                        soltar()
                except Exception:
                    soltar()
                comprobar_pausa(control)
                raise

    send.origen = 'copilot-web'
    send.soltar = soltar
    return send
