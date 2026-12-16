#!/usr/bin/env python3
"""Recorridos de interacción «como lector» (todo menos /recomendaciones/): menú, buscador, pie, boletín,
herramientas con texto real, filtros de eventos/ferias/premios/convocatorias, 404 y modo sin conexión.

    python qa/recorrido_lector_interacciones.py [--puerto 9373] [--salida .tmp-recorrido-int]

Requiere el árbol generado (page-order.generated.js, /editoriales/, pagefind/); en un worktree ligero esos 404 son esperables.
Cada recorrido devuelve hallazgos (tipo + detalle); sale con código 1 si hay alguno (sirve de regresión).
Usa chromium.launch() sin opciones y cierra navegador y servidor siempre.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
import salida_qa  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recorrido_lector as base_mod  # noqa: E402

VPS = base_mod.VIEWPORTS
TEXTO = (
    "—No sé si debería entrar —dijo Ana—. La puerta seguía abierta y la luz del pasillo temblaba.\n\n"
    "—Entonces no entres —respondió Bruno—, pero yo ya he decidido. Entró despacio, como si el suelo pudiera romperse.\n\n"
    "La casa olía a papel viejo y a lluvia. De pronto, una voz lejana pronunció su nombre. Ana se quedó quieta; Bruno, "
    "en cambio, avanzó hacia la escalera. «Hazlo», pensó ella. Parecía que el tiempo se había detenido, como si nadie "
    "hubiera vivido allí durante años. Clara los esperaba arriba, sentada junto a la ventana, con un libro abierto sobre las rodillas.\n\n"
    "—Llegáis tarde —dijo—. El mapa dice que la ciudad cambia de sitio cada noche, y esta noche ya ha cambiado dos veces.\n\n"
    "Nadie contestó. Afuera, la lluvia golpeaba los cristales con una insistencia casi humana. Bruno abrió el cuaderno, "
    "escribió una línea y la tachó. Después escribió otra. Ana lo miraba sin entender, pero entendía demasiado.\n"
)
CAPITULOS = "CAPÍTULO 1\n" + TEXTO + "\nCAPÍTULO 2\n" + TEXTO + TEXTO + "\nCAPÍTULO 3\n" + TEXTO
CONSULTAS = [
    'noveris', 'magia', 'portal fantasy', 'worldbuilding', 'feria del libro', 'premios', 'convocatorias', 'contador de palabras',
    'legibilidad', 'boletín', 'boletin', 'kit de prensa', 'fantasía juvenil', 'fantasia juvenil', 'club de lectura', 'atlas literario',
    'biblioteca', 'Dublín', 'Barcelona', 'editoriales', 'eventos', 'manecillas del recuerdo', 'accesibilidad', 'privacidad',
    'cuaderno', 'herramientas', 'samuel entre mundos', 'sistema de magia', 'repeticiones', 'tiempo de lectura',
]


class Ctx:
    def __init__(self, browser, base: str, salida: Path):
        self.browser, self.base, self.salida = browser, base, salida
        self.puerto = int(base.rsplit(':', 1)[1])
        self.hallazgos: list[dict] = []
        self.recorridos: list[str] = []

    def nueva(self, vp: str, offline_ok: bool = False):
        ctx = self.browser.new_context(**VPS[vp])
        page = ctx.new_page()
        page._logs = []  # type: ignore[attr-defined]
        page.on('console', lambda m: page._logs.append(m.text[:200]) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('pageerror', lambda e: page._logs.append('PAGEERROR ' + str(e)[:200]))
        page._malas = []  # type: ignore[attr-defined]
        page.on('response', lambda r: page._malas.append(f'{r.status} {r.url[len(self.base):]}') if r.status >= 400 and r.url.startswith(self.base) else None)
        return ctx, page

    def anotar(self, rec: str, vp: str, tipo: str, detalle: str, page=None) -> None:
        self.hallazgos.append(dict(recorrido=rec, vp=vp, tipo=tipo, detalle=detalle))
        if page is not None:
            nombre = re.sub(r'[^a-z0-9]+', '-', f'{vp}-{rec}-{tipo}'.lower()).strip('-')[:90]
            try:
                page.screenshot(path=str(self.salida / f'{nombre}.png'))
            except Exception:  # noqa: BLE001
                pass

    def cierre(self, rec: str, vp: str, page, extra_ok_404: tuple = ()) -> None:
        for m in page._logs:
            self.anotar(rec, vp, 'consola', m, page)
        for m in sorted(set(page._malas)):
            if not any(x in m for x in extra_ok_404):
                self.anotar(rec, vp, 'peticion', m, page)
        d = page.evaluate('[document.documentElement.scrollWidth, document.documentElement.clientWidth]')
        if d[0] > d[1] + 1:
            self.anotar(rec, vp, 'desbordamiento', f'{d[0]}>{d[1]}', page)


def popup(ctx: Ctx, vp: str, rec: str, page) -> None:
    """Si el popup del boletín está abierto: Escape debe cerrarlo y no dejar la página bloqueada."""
    if not page.evaluate("!!document.querySelector('#nl-popup-dialog[open]')"):
        return
    dentro = page.evaluate("document.querySelector('#nl-popup-dialog').contains(document.activeElement)")
    if not dentro:
        ctx.anotar(rec, vp, 'popup-foco', 'el popup del boletín se abre sin llevarse el foco', page)
    page.keyboard.press('Escape'); page.wait_for_timeout(400)
    if page.evaluate("!!document.querySelector('#nl-popup-dialog[open]')"):
        ctx.anotar(rec, vp, 'popup', 'Escape no cierra el popup del boletín', page)
        page.evaluate("document.querySelector('#nl-popup-dialog').close()")


def seguro(ctx: Ctx, fn, vp: str, *args) -> None:
    try:
        fn(ctx, vp, *args)
    except Exception as e:  # noqa: BLE001
        ctx.anotar(f'{fn.__name__} {" ".join(args)}', vp, 'excepcion-del-recorrido', str(e).splitlines()[0][:200])


def pulsar(page, loc, vp: str) -> None:
    """Toque/clic real en las coordenadas del elemento (locator.click() lo desplaza a la vista y falsea el scroll)."""
    b = loc.bounding_box()
    x, y = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
    if vp == 'movil':
        page.touchscreen.tap(x, y)
    else:
        page.mouse.click(x, y)


def ir(ctx: Ctx, page, ruta: str) -> None:
    page.goto(ctx.base + ruta, wait_until='load', timeout=30000)
    page.wait_for_timeout(400)


# ---------------------------------------------------------------- menú
def r_menu(ctx: Ctx, vp: str, ruta: str) -> None:
    rec = f'menu {ruta}'
    ctx.recorridos.append(f'{vp} {rec}')
    c, page = ctx.nueva(vp)
    try:
        ir(ctx, page, ruta)
        # tras el intro de la portada
        page.evaluate("document.querySelector('[data-intro-enter]')?.click()")
        page.wait_for_timeout(1200)   # la salida de la intro (paneles) dura ~0,8 s y mientras tanto la cabecera no recibe toques
        popup(ctx, vp, rec, page)
        page.evaluate('window.scrollTo(0, 300)')
        page.wait_for_timeout(150)
        y0 = page.evaluate('window.scrollY')
        op = page.locator('[data-explore-open]:visible').first
        if not op.count():
            ctx.anotar(rec, vp, 'menu', 'no hay botón de menú visible', page)
            return
        pulsar(page, op, vp)
        page.wait_for_timeout(900)
        abierto = page.evaluate("document.querySelector('[data-explore-dialog]').open")
        if not abierto:
            ctx.anotar(rec, vp, 'menu', 'el botón no abre el menú', page)
            return
        info = page.evaluate("""() => { const a = document.activeElement; const d = document.querySelector('[data-explore-dialog]');
          const cs = a ? getComputedStyle(a) : null;
          return {dentro: d.contains(a), expandido: document.querySelector('[data-explore-open]').getAttribute('aria-expanded'),
            ov: getComputedStyle(document.documentElement).overflow + '|' + getComputedStyle(document.body).overflow,
            sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
            bw: Math.round(d.getBoundingClientRect().width), vw: innerWidth}; }""")
        if not info['dentro']:
            ctx.anotar(rec, vp, 'foco', 'al abrir el menú el foco no entra en el diálogo', page)
        if info['expandido'] != 'true':
            ctx.anotar(rec, vp, 'aria', f"aria-expanded={info['expandido']} con el menú abierto", page)
        # el foco debe verse
        page.keyboard.press('Tab'); page.keyboard.press('Shift+Tab')
        vis = page.evaluate("""() => { const a = document.activeElement; const cs = getComputedStyle(a);
          return (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) || cs.boxShadow !== 'none'; }""")
        if not vis:
            ctx.anotar(rec, vp, 'foco-sin-estilo', 'foco inicial del menú sin contorno ni sombra', page)
        # desbordamiento DENTRO del diálogo
        des = page.evaluate("""() => { const d = document.querySelector('[data-explore-dialog]'); const out = [];
          for (const el of d.querySelectorAll('*')) { const cs = getComputedStyle(el); if (cs.display==='none'||cs.visibility==='hidden') continue;
            if (el.closest('[hidden],[inert],.explore-row__children:not(.is-open)')) continue;
            const r = el.getBoundingClientRect(); if (!r.width) continue; if (r.right > innerWidth + 1 || r.left < -1) { out.push(el.tagName + '.' + (el.className||'') + ' ' + Math.round(r.left) + ',' + Math.round(r.right)); if (out.length>4) break; } }
          return out; }""")
        if des:
            ctx.anotar(rec, vp, 'fuera-de-pantalla', '; '.join(des), page)
        # Tab x 40: el foco se queda dentro
        for _ in range(40):
            page.keyboard.press('Tab')
        dentro = page.evaluate("document.querySelector('[data-explore-dialog]').contains(document.activeElement)")
        if not dentro:
            ctx.anotar(rec, vp, 'foco', 'tras 40 Tab el foco escapa del menú', page)
        # expandir cada toggle
        n = page.locator('.explore-row__toggle:visible').count()
        for i in range(n):
            t = page.locator('.explore-row__toggle:visible').nth(i)
            try:
                t.click(timeout=2000)
            except Exception as e:  # noqa: BLE001
                ctx.anotar(rec, vp, 'toggle', f'toggle {i} no se puede pulsar: {str(e)[:80]}', page)
                continue
            page.wait_for_timeout(120)
            ex = t.get_attribute('aria-expanded')
            if ex != 'true':
                ctx.anotar(rec, vp, 'toggle', f"toggle {i} ({t.get_attribute('aria-label')}) aria-expanded={ex} tras pulsar", page)
            t.click()
            page.wait_for_timeout(100)
        # cerrar con Escape
        page.keyboard.press('Escape')
        page.wait_for_timeout(300)
        cerr = page.evaluate("({open: document.querySelector('[data-explore-dialog]').open, cls: document.documentElement.classList.contains('explore-open'), ex: document.querySelector('[data-explore-open]').getAttribute('aria-expanded'), y: scrollY, act: document.activeElement && (document.activeElement.getAttribute('aria-label')||document.activeElement.tagName)})")
        if cerr['open'] or cerr['cls']:
            ctx.anotar(rec, vp, 'menu', f'Escape no cierra: {cerr}', page)
        if cerr['ex'] != 'false':
            ctx.anotar(rec, vp, 'aria', f"aria-expanded={cerr['ex']} con el menú cerrado", page)
        if abs(cerr['y'] - y0) > 4:
            ctx.anotar(rec, vp, 'scroll', f"el scroll salta al cerrar el menú: {y0} -> {cerr['y']}", page)
        if 'menú' not in str(cerr['act']).lower() and cerr['act'] != 'BUTTON':
            ctx.anotar(rec, vp, 'foco', f"al cerrar el foco no vuelve al botón: {cerr['act']}", page)
        # reabrir y cerrar con la X, y con clic fuera
        pulsar(page, op, vp); page.wait_for_timeout(500)
        pulsar(page, page.locator('[data-explore-close]'), vp); page.wait_for_timeout(250)
        if page.evaluate("document.querySelector('[data-explore-dialog]').open"):
            ctx.anotar(rec, vp, 'menu', 'la X no cierra el menú', page)
        # scroll bloqueado mientras está abierto: probar rueda/touch
        pulsar(page, op, vp); page.wait_for_timeout(500)
        y1 = page.evaluate('scrollY')
        page.mouse.move(vp == 'movil' and 5 or 5, 400)
        page.mouse.wheel(0, 600); page.wait_for_timeout(200)
        # el fondo no debe moverse
        y2 = page.evaluate('scrollY')
        if y2 != y1:
            ctx.anotar(rec, vp, 'scroll-bloqueado', f'con el menú abierto el fondo se desplaza {y1}->{y2}', page)
        page.keyboard.press('Escape')
        ctx.cierre(rec, vp, page)
    finally:
        c.close()


def r_menu_enlaces(ctx: Ctx, vp: str) -> None:
    rec = 'menu-enlaces'
    ctx.recorridos.append(f'{vp} {rec}')
    c, page = ctx.nueva(vp)
    try:
        ir(ctx, page, '/')
        hrefs = page.evaluate("[...new Set([...document.querySelectorAll('[data-explore-dialog] a[href], footer a[href], .masthead-nav a[href]')].map(a => a.getAttribute('href')))]")
        malos = []
        for h in hrefs:
            if h.startswith(('mailto:', 'tel:', 'javascript:', '#', 'http')):
                continue
            r = page.request.get(ctx.base + h.split('#')[0])
            if r.status >= 400:
                malos.append(f'{r.status} {h}')
        for m in malos:
            ctx.anotar(rec, vp, 'enlace-roto', m)
        ctx.recorridos[-1] += f' ({len(hrefs)} enlaces)'
    finally:
        c.close()


def r_buscar_widget(ctx: Ctx, vp: str, ruta: str) -> None:
    rec = f'asistente-lupa {ruta}'
    ctx.recorridos.append(f'{vp} {rec}')
    c, page = ctx.nueva(vp)
    try:
        ir(ctx, page, ruta)
        page.evaluate("document.querySelector('[data-intro-enter]')?.click()")
        b = page.locator('[data-assistant-search-open]:visible').first
        if not b.count():
            ctx.anotar(rec, vp, 'busqueda', 'sin botón de búsqueda visible', page)
            return
        b.click(); page.wait_for_timeout(1200)
        url = page.url
        panel = page.evaluate("""() => { const l = document.querySelector('.assistant-widget__launcher'); const p = document.querySelector('.assistant-widget__panel, .assistant-widget [role=dialog]');
          return {l: !!l, p: !!p, pv: p ? p.getBoundingClientRect().height : 0}; }""")
        if '/asistente' not in url and not panel['l']:
            ctx.anotar(rec, vp, 'busqueda', f'la lupa no abre nada ({url}, {panel})', page)
        page.screenshot(path=str(ctx.salida / f'{vp}-lupa.png'))
        ctx.cierre(rec, vp, page, extra_ok_404=('turnstile',))
    finally:
        c.close()


def r_pagefind(ctx: Ctx, vp: str) -> None:
    rec = 'pagefind-30-consultas'
    ctx.recorridos.append(f'{vp} {rec}')
    c, page = ctx.nueva(vp)
    try:
        ir(ctx, page, '/')
        ok = page.evaluate("import('/pagefind/pagefind.js').then(() => true).catch(e => String(e))")
        if ok is not True:
            ctx.anotar(rec, vp, 'busqueda', f'pagefind no carga: {ok}')
            return
        resumen = []
        for q in CONSULTAS:
            res = page.evaluate("""async (q) => { const pf = await import('/pagefind/pagefind.js'); const s = await pf.search(q);
              const datos = await Promise.all(s.results.slice(0, 5).map(r => r.data())); return datos.map(d => ({url: d.url, t: d.meta && d.meta.title})); }""", q)
            resumen.append((q, len(res)))
            if not res:
                ctx.anotar(rec, vp, 'busqueda-sin-resultados', f'«{q}» devuelve 0')
                continue
            for r in res[:3]:
                u = r['url']
                if u.startswith('/recomendaciones/') or '/lab/' in u:
                    pass
                st = page.request.get(ctx.base + u.split('#')[0]).status
                if st >= 400:
                    ctx.anotar(rec, vp, 'busqueda-enlace-roto', f'«{q}» -> {u} ({st})')
                if not (r['t'] or '').strip():
                    ctx.anotar(rec, vp, 'busqueda-sin-titulo', f'«{q}» -> {u}')
        ctx.recorridos[-1] += ' ' + json.dumps(resumen, ensure_ascii=False)
    finally:
        c.close()


# ---------------------------------------------------------------- boletín
def r_boletin(ctx: Ctx, vp: str, ruta: str) -> None:
    rec = f'boletin {ruta}'
    ctx.recorridos.append(f'{vp} {rec}')
    c, page = ctx.nueva(vp)
    enviados: list[str] = []
    try:
        page.route('**/subscribe*', lambda r: (enviados.append(r.request.url), r.fulfill(status=200, content_type='application/json', body='{"ok":true}')))
        page.route('**/*workers.dev*', lambda r: (enviados.append(r.request.url), r.fulfill(status=200, content_type='application/json', body='{"ok":true}')))
        ir(ctx, page, ruta)
        page.evaluate("document.querySelector('[data-intro-enter]')?.click()")
        f = page.locator('form[data-newsletter-source]:visible, form.newsletter__form:visible').first
        if not f.count():
            ctx.anotar(rec, vp, 'boletin', 'no hay formulario visible', page)
            return
        f.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        popup(ctx, vp, rec, page)
        # envío vacío: debe explicar el error y no enviar
        f.locator('[type=submit]').first.click(); page.wait_for_timeout(500)
        if enviados:
            ctx.anotar(rec, vp, 'boletin', 'envía con el campo vacío', page)
        msg = f.evaluate("el => (el.querySelector('[role=alert], [aria-live], .form-status, .form-error, [data-form-status]')||{}).textContent || ''")
        inv = f.evaluate("el => [...el.querySelectorAll('input')].some(i => i.getAttribute('aria-invalid') === 'true' || !i.checkValidity())")
        if not msg.strip() and not inv:
            ctx.anotar(rec, vp, 'boletin', 'envío vacío sin ningún mensaje ni campo marcado', page)
        em = f.locator('input[type=email]').first
        em.fill('esto-no-es-un-correo'); f.locator('[type=submit]').first.click(); page.wait_for_timeout(400)
        if enviados:
            ctx.anotar(rec, vp, 'boletin', 'envía un correo inválido', page)
        ctx.cierre(rec, vp, page, extra_ok_404=('turnstile',))
    finally:
        c.close()


# ---------------------------------------------------------------- herramientas
def r_herramienta(ctx: Ctx, vp: str, slug: str) -> None:
    rec = f'herramienta {slug}'
    ctx.recorridos.append(f'{vp} {rec}')
    c, page = ctx.nueva(vp)
    try:
        ir(ctx, page, f'/herramientas/{slug}/')
        ta = page.locator('main textarea:visible').first
        sub = page.locator('main button.primary-action:visible, main button[type=submit]:visible').first
        if not ta.count() or not sub.count():
            ctx.anotar(rec, vp, 'herramienta', 'sin textarea o sin botón principal visible', page)
            return
        antes = page.evaluate("document.querySelector('main').innerText.length")
        ta.fill(CAPITULOS if slug == 'manuscrito' else TEXTO)
        if slug == 'distribucion-pov':
            ta.fill('1.1 | Ana | 1420\n1.2 | Ana | 980\n2.1 | Bruno | 1310')
        if slug == 'nombres-personajes':
            ta.fill('Ana\nBruno\nClara\nAnabel\nBruna')
        sub.scroll_into_view_if_needed(); page.wait_for_timeout(300); popup(ctx, vp, rec, page); sub.click(); page.wait_for_timeout(1500)
        despues = page.evaluate("document.querySelector('main').innerText.length")
        if despues <= antes + 20:
            ctx.anotar(rec, vp, 'herramienta-no-responde', f'con texto real y «Analizar» el resultado no cambia ({antes}->{despues})', page)
        if re.search(r'\bNaN\b|undefined|\[object', page.evaluate("document.querySelector('main').innerText")):
            ctx.anotar(rec, vp, 'herramienta-valor-roto', 'NaN/undefined en el resultado', page)
        # borrar
        borrar = page.locator('main [data-wc-clear], main [data-readability-clear], main [data-repetition-clear], main [data-lexical-clear], main [data-mc-clear], main [data-chapter-clear], main [data-readaloud-clear], main [data-clear], main [data-dialogue-clear], main [data-pov-clear], main [data-dialogue-conv-clear]').first
        if borrar.count():
            borrar.click(); page.wait_for_timeout(300)
            if ta.input_value().strip():
                ctx.anotar(rec, vp, 'herramienta-borrar', 'Borrar no vacía el texto', page)
        ctx.cierre(rec, vp, page)
    finally:
        c.close()


def r_manuscrito_vacio(ctx: Ctx, vp: str) -> None:
    rec = 'herramienta contador vacio y ejemplo'
    ctx.recorridos.append(f'{vp} {rec}')
    c, page = ctx.nueva(vp)
    try:
        ir(ctx, page, '/herramientas/contador-palabras/')
        page.locator('main button.primary-action').first.click(); page.wait_for_timeout(400)
        page.locator('[data-wc-sample]').click(); page.wait_for_timeout(500)
        if not page.locator('[data-wc-input]').input_value().strip():
            ctx.anotar(rec, vp, 'herramienta', 'Probar un ejemplo no rellena el texto', page)
        page.locator('main button.primary-action').first.click(); page.wait_for_timeout(500)
        ctx.cierre(rec, vp, page)
    finally:
        c.close()


# ---------------------------------------------------------------- filtros / hash
def r_filtros(ctx: Ctx, vp: str, ruta: str) -> None:
    rec = f'filtros {ruta}'
    ctx.recorridos.append(f'{vp} {rec}')
    c, page = ctx.nueva(vp)
    try:
        ir(ctx, page, ruta)
        ctrls = page.locator('main select:visible, main input[type=search]:visible, main input[type=checkbox]:visible, main [role=tab]:visible, main button[aria-pressed]:visible')
        n = ctrls.count()
        if not n:
            ctx.recorridos[-1] += ' (sin filtros)'
        for i in range(min(n, 12)):
            el = ctrls.nth(i)
            tag = el.evaluate('e => e.tagName')
            try:
                if tag == 'SELECT':
                    opts = el.evaluate('e => [...e.options].map(o => o.value)')
                    if len(opts) > 1:
                        el.select_option(opts[1])
                elif tag == 'INPUT' and el.get_attribute('type') == 'search':
                    el.fill('zzzz-no-existe')
                else:
                    el.click(timeout=2000)
            except Exception:  # noqa: BLE001
                continue
            page.wait_for_timeout(250)
            txt = page.evaluate("document.querySelector('main').innerText")
            if re.search(r'\bNaN\b|undefined', txt):
                ctx.anotar(rec, vp, 'estado', f'NaN/undefined tras tocar el control {i}', page)
        ctx.cierre(rec, vp, page)
    finally:
        c.close()


# ---------------------------------------------------------------- 404 y offline
def r_404(ctx: Ctx, vp: str) -> None:
    rec = '404'
    ctx.recorridos.append(f'{vp} {rec}')
    c, page = ctx.nueva(vp)
    try:
        r = page.goto(ctx.base + '/esta-pagina-no-existe-xyz', wait_until='load')
        page.wait_for_timeout(600)
        if r.status != 404:
            ctx.anotar(rec, vp, '404', f'estado {r.status}', page)
        if not page.locator('main a[href]:visible').count():
            ctx.anotar(rec, vp, '404', 'la 404 no ofrece enlaces para salir', page)
        # un 404 no debe rellenar la consola con errores propios
        ctx.cierre(rec, vp, page, extra_ok_404=('/esta-pagina-no-existe-xyz',))
    finally:
        c.close()


def r_offline(ctx: Ctx, vp: str) -> None:
    rec = 'pwa-sin-conexion'
    ctx.recorridos.append(f'{vp} {rec}')
    srv2 = base_mod.servir(ctx.puerto + 50)
    b2 = f'http://127.0.0.1:{ctx.puerto + 50}'
    c, page = ctx.nueva(vp)
    try:
        page.goto(b2 + '/', wait_until='load'); page.wait_for_timeout(500)
        reg = page.evaluate("""async () => { if (!('serviceWorker' in navigator)) return 'sin-sw';
          try { const r = await navigator.serviceWorker.getRegistration(); if (r) { await navigator.serviceWorker.ready; return 'registrado'; }
            const n = await navigator.serviceWorker.register('/service-worker.js'); await navigator.serviceWorker.ready; return 'registrado-ahora'; } catch (e) { return 'error ' + e; } }""")
        if not str(reg).startswith('registrado'):
            ctx.anotar(rec, vp, 'pwa', f'service worker: {reg}')
            return
        page.reload(wait_until='load'); page.wait_for_timeout(1500)
        for ruta in ('/', '/cuaderno/', '/herramientas/'):   # las visita en línea, como un lector
            page.goto(b2 + ruta, wait_until='load'); page.wait_for_timeout(600)
        srv2.shutdown(); srv2.server_close()   # sin red de verdad (set_offline no afecta al service worker)
        for ruta in ('/', '/cuaderno/', '/herramientas/', '/ruta-nunca-visitada-offline/'):
            try:
                page.goto(b2 + ruta, wait_until='load', timeout=15000)
                t = page.evaluate("document.body.innerText.trim().length")
                h1 = page.locator('h1').first.inner_text() if page.locator('h1').count() else ''
                if t < 100:
                    ctx.anotar(rec, vp, 'pwa-offline', f'{ruta} sin conexión queda vacía', page)
                if ruta.startswith('/ruta') and not re.search(r'conexi', page.content(), re.I):
                    ctx.anotar(rec, vp, 'pwa-offline', f'ruta no visitada sin conexión no muestra la página offline (h1: {h1})', page)
            except Exception as e:  # noqa: BLE001
                ctx.anotar(rec, vp, 'pwa-offline', f'{ruta} sin conexión: {str(e)[:90]}')
    finally:
        srv2.shutdown()
        c.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--puerto', type=int, default=9373)
    ap.add_argument('--salida', default='.tmp-recorrido-int')
    a = ap.parse_args()
    salida = salida_qa.directorio(a.salida)
    srv = base_mod.servir(a.puerto)
    base = f'http://127.0.0.1:{a.puerto}'
    from playwright.sync_api import sync_playwright
    ctx = None
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch()
            try:
                ctx = Ctx(nav, base, salida)
                for vp in VPS:
                    for ruta in ('/', '/cuaderno/', '/herramientas/', '/eventos', '/prensa'):
                        seguro(ctx, r_menu, vp, ruta)
                    seguro(ctx, r_menu_enlaces, vp)
                    seguro(ctx, r_buscar_widget, vp, '/')
                    seguro(ctx, r_buscar_widget, vp, '/cuaderno/')
                    seguro(ctx, r_pagefind, vp)
                    for ruta in ('/', '/cuaderno/'):
                        seguro(ctx, r_boletin, vp, ruta)
                    for slug in ('contador-palabras', 'legibilidad', 'repeticiones', 'variedad-lexica', 'limpiador-manuscritos', 'manuscrito',
                                 'tiempo-lectura-voz-alta', 'nombres-personajes', 'dialogo', 'dialogo-convenciones', 'distribucion-pov'):
                        seguro(ctx, r_herramienta, vp, slug)
                    seguro(ctx, r_manuscrito_vacio, vp)
                    for ruta in ('/eventos', '/ferias', '/premios', '/prensa', '/convocatorias-escritores/', '/cuaderno/', '/herramientas/', '/editoriales/'):
                        seguro(ctx, r_filtros, vp, ruta)
                    seguro(ctx, r_404, vp)
                    seguro(ctx, r_offline, vp)
            finally:
                nav.close()
    finally:
        srv.shutdown()
    hall = ctx.hallazgos if ctx else []
    (salida / 'resultados.json').write_text(json.dumps(dict(recorridos=ctx.recorridos if ctx else [], hallazgos=hall), ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(ctx.recorridos)} recorridos; {len(hall)} hallazgos')
    for h in hall:
        print(f"- [{h['vp']}] {h['recorrido']} :: {h['tipo']} :: {h['detalle'][:160]}")
    return 1 if hall else 0


if __name__ == '__main__':
    sys.exit(main())
