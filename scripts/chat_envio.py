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

# Gemini pinta los bloques de código en un visor «JSON / Tree / Código» que arranca en el árbol (18/12/2026):
# innerText solo daba el árbol plegado, el JSON quedaba en un <code> oculto y todos los lotes salían «sin
# respuesta». Cada bloque cuyo código no aparezca ya en el texto visible se sustituye (o se añade) por su código.
# Copilot, al terminar, mete el bloque en un visor que solo pinta las primeras líneas (26/12/2026: de 21.800 caracteres
# visibles a 4.300) y deja el texto entero en un elemento oculto justo delante. Se leían 2 fichas de 20 y se le pedía
# escribir otra vez las 18 que ya había escrito.
RESPUESTAS_JS = r'''nodes => {
    const leer = node => {
        let text = node.innerText;
        const poner = (crudo, lang, visible) => {
            const fence = '```' + lang + '\n' + crudo + '\n```';
            text = visible && text.includes(visible) ? text.replace(visible, () => fence) : text + '\n' + fence;
        };
        for (const visor of node.querySelectorAll('.scriptor-component-code-block')) {
            const oculto = (visor.closest('[role="group"]') || visor).previousElementSibling;
            const crudo = oculto && !oculto.offsetHeight ? oculto.textContent.trim() : '';
            if (crudo && !text.includes(crudo)) poner(crudo, 'json', (visor.innerText || '').trim());
        }
        for (const bloque of node.querySelectorAll('code-block, pre')) {
            const code = bloque.querySelector('code[data-code-language]') || bloque.querySelector('code') || bloque;
            const crudo = (code.textContent || '').trim();
            if (!crudo || text.includes(crudo)) continue;
            const lang = code.getAttribute('data-code-language') || '';
            poner(crudo, lang, (bloque.innerText || '').trim());
        }
        return text.trim();
    };
    // n = número de orden de la última respuesta, no cuántas hay: Copilot deja en la página solo los últimos turnos
    // (18/12/2026, 3 respuestas) y con el recuento el cuarto turno nunca «llegaba» y agotaba el plazo.
    for (const node of nodes) {
        if (!node.dataset.ordenRespuesta) {
            window.__ordenRespuesta = (window.__ordenRespuesta || 0) + 1;
            node.dataset.ordenRespuesta = String(window.__ordenRespuesta);
        }
    }
    const ultima = nodes.length ? nodes[nodes.length - 1] : null;
    return {n: ultima ? Number(ultima.dataset.ordenRespuesta) : 0, text: ultima ? leer(ultima) : ''};
}'''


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


# 26/12: Gemini dejó de generar en «Buscando en la Web», sin texto ni botón de detener, y el carril esperó el plazo entero.
PARADA_SIN_TEXTO_S = 90


def esperar_respuesta(page, leer, stop, previous, deadline, comprobar, nombre, clock=time.monotonic):
    """Texto de la respuesta nueva cuando deja de crecer 6 s y ya no está el botón de detener.

    Si se la vio generar y lleva PARADA_SIN_TEXTO_S sin botón de detener y sin texto, está muerta: no se espera más."""
    text, stable_since, generando = '', clock(), None
    while clock() < deadline:
        comprobar()
        current = leer(page)
        if current['n'] > previous and current['text']:
            if current['text'] != text:
                text, stable_since = current['text'], clock()
            if clock() - stable_since >= 6 and not page.locator(stop).count():
                return text
        elif page.locator(stop).count():
            generando = clock()
        elif generando is not None and clock() - generando >= PARADA_SIN_TEXTO_S:
            raise TimeoutError(f'{nombre} dejó de generar sin dar respuesta')
        page.wait_for_timeout(1000)
    raise TimeoutError(f'{nombre} no terminó la respuesta en el plazo del turno')


def es_del_servicio(host, dominios):
    return any(host == d or host.endswith('.' + d) for d in dominios)


def _leer(url):
    import urllib.request
    with urllib.request.urlopen(url, timeout=10) as r:  # noqa: S310 - solo 127.0.0.1 del puerto CDP propio
        return r.read()


def pestanas(puerto, dominios, abrir=None):
    """Pestañas del servicio en el Edge del puerto, leídas por HTTP (no se cuelga aunque una pestaña lo esté)."""
    import json
    abrir = abrir or _leer
    try:
        targets = json.loads(abrir(f'http://127.0.0.1:{puerto}/json/list'))
    except Exception:  # Edge sin responder: lo decide la conexión de abajo
        return []
    return [t for t in targets if t.get('type') == 'page'
            and es_del_servicio(urlparse(t.get('url', '')).hostname or '', dominios)]


def cerrar_colgadas(puerto, dominios, todas=False, abrir=None):
    """Cierra por HTTP las pestañas del servicio que se quedaron a medio cargar (título vacío o about:blank).

    Una pestaña así deja la navegación sin terminar y bloquea connect_over_cdp de todo el navegador: el carril
    se quedaba parado sin enviar (Gemini 9229, 18/12/2026). Con todas=True cierra todas las del servicio: solo
    se usa cuando la conexión ya ha fallado; cada envío trabaja en su propia pestaña y la cierra al acabar.
    """
    abrir = abrir or _leer
    cerradas = 0
    for t in pestanas(puerto, dominios, abrir):
        if todas or (t.get('title') or 'about:blank') in ('about:blank', t.get('url')):
            try:
                abrir(f'http://127.0.0.1:{puerto}/json/close/{t["id"]}')
                cerradas += 1
            except Exception:  # ya cerrada
                pass
    return cerradas


def conectar(pw, puerto, timeout_ms, dominios, abrir=None):
    """connect_over_cdp sin quedarse colgado por una pestaña muerta del servicio."""
    cerrar_colgadas(puerto, dominios, abrir=abrir)
    url = f'http://127.0.0.1:{puerto}'
    try:
        return pw.chromium.connect_over_cdp(url, timeout=min(timeout_ms, 60000))
    except Exception:
        if not cerrar_colgadas(puerto, dominios, todas=True, abrir=abrir):
            raise
        return pw.chromium.connect_over_cdp(url, timeout=min(timeout_ms, 60000))


ACCION_MS = 60000


def abrir_pagina(pw, puerto, timeout_ms, control, dominios):
    """Pestaña nueva en el Edge del puerto; un 429 del propio servicio (no de terceros) pausa el proveedor."""
    browser = conectar(pw, puerto, timeout_ms, dominios)
    return vigilar_pagina(browser.contexts[0].new_page(), timeout_ms, control, dominios)


def vigilar_pagina(page, timeout_ms, control, dominios):
    """Plazo de acción y pausa por 429 en una pestaña (nueva o adoptada)."""
    # El plazo del turno es para esperar la respuesta (bucle propio); un clic o una espera de elemento
    # que no llega es un fallo que se reintenta, no 20 minutos de carril parado.
    page.set_default_timeout(min(timeout_ms, ACCION_MS))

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
