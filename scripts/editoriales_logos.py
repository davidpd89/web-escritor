"""Logos de las editoriales, cogidos de su propia web (data/reading-publisher-logos.json).

Dos orígenes, por este orden:
1. Las páginas donde Planeta y Penguin enseñan todos sus sellos, cada uno con su nombre y su logo.
2. La web oficial del sello: la del directorio de editoriales, la confirmada en Wikidata o, entre las fuentes de su
   presentación, la que se llama como él. En ella vale la imagen de la cabecera que se declara logo.

El logo se pinta (los SVG también, así no se sirve código ajeno), se recorta a su tinta y va al almacén de portadas. Un logo
blanco, hecho para una cabecera oscura, se guarda con `fondo: oscuro`. Lo que no llega a verse bien no entra.

Un logo malo que alguien ha visto se apunta en `descartados` ({slug: motivo}) y ese sello no se vuelve a mirar. Un dominio
caducado que ahora es de otro queda en `webs_ocupadas` y la ficha deja de enlazarlo.

python scripts/editoriales_logos.py [--maximo N] [--solo slug …] [--webs]
"""
import argparse
import base64
import datetime as dt
import io
import json
import re
import sys
import urllib.parse
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# `requests`, `bs4` y PIL se importan donde se usan: el generador del catálogo carga este módulo solo para leer los datos.

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import editoriales_wikidata  # noqa: E402
import reading_cover_store as cover_store  # noqa: E402
from site_clock import site_today  # noqa: E402

DATOS = 'data/reading-publisher-logos.json'
AGENTE = 'Mozilla/5.0 (compatible; catalogo-libros/1.0)'
REPASO_DIAS, SIN_RESPUESTA_DIAS = 90, 7  # cada cuánto se vuelve a mirar una web sin logo, o que no contestó
ALTO, ANCHO = 160, 480  # el doble de lo que ocupa en la ficha
BAJO, CORTO = 18, 50  # por debajo no se lee
MAXIMO_BYTES = 3_000_000
GRUPOS = (
    ('https://www.penguinlibros.com/es/4-editoriales', 'div.subcategory-image img', re.compile(r'^(?P<sello>.+)$')),
    ('https://www.planetadelibros.com/editoriales', 'img[alt^="Logo editorial de"]', re.compile(r'^Logo editorial de (?P<sello>.+?)\. Ir ')),
)
# El mismo sello con otro nombre en la web de su grupo.
ALIAS = {'random house': 'literatura random house', 'suma': 'suma de letras', 'austral': 'austral editorial',
         'alfaguara ijc': 'alfaguara infantil'}
# Logos de otra cosa que también hay en una cabecera o un pie.
AJENO = re.compile(r'(?i)facebook|instagram|twitter|youtube|tiktok|whatsapp|linkedin|pinterest|visa|mastercard|paypal|bizum|redsys|'
                   r'ministerio|next-?generation|uni[oó]n-?europea|feder|kit-?digital|gobierno|generalitat|ayuntamiento|diputaci|'
                   r'cookie|payment|pago|google|app-?store|cart|carrito|search|buscar|menu|loading|spinner|banner|slide|award|premio')
# El dominio caducado enseña el logo de quien lo vende o lo aloja.
APARCADO = re.compile(r'(?i)namecheap|godaddy|hostinger|dinahosting|sedoparking|parkingcrew|hostgator|bluehost|ovhcloud|cdmon')
# Lo que pone quien se queda un dominio caducado: apuestas, venta del dominio o una página en otra escritura.
OCUPADA = re.compile(r'(?i)\bcasinos?\b|\bslots?\b|\btogel\b|\bjudi\b|\bpoker\b|\bgacor\b|\bbetting\b|'
                     r'\b(?:domain|dominio)\b.{0,40}(?:for sale|en venta|a la venta|expired|caducado)|buy this domain|'
                     r'[\u0e00-\u0eff\u3040-\u30ff\u4e00-\u9fff\u0400-\u04ff\u0600-\u06ff\uac00-\ud7af]{3}')
LOGO = re.compile(r'(?i)logo|brand|marca')


def leer(root=ROOT):
    """{'logos': {slug: {url, ancho, alto, fuente[, fondo]}}, 'sin_logo': {slug: fecha}}"""
    ruta = root / DATOS
    return json.loads(ruta.read_text(encoding='utf-8')) if ruta.is_file() else {'logos': {}, 'sin_logo': {}}


def guardar(datos, root=ROOT):
    (root / DATOS).write_text(json.dumps(datos, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8', newline='')


def llave(nombre):
    n = editoriales_wikidata.normalizar(nombre)
    return editoriales_wikidata.normalizar(ALIAS.get(n, n)).replace(' ', '')


def sellos(root=ROOT):
    """{slug: nombre} del catálogo y del directorio."""
    catalogo = json.loads((root / 'data/reading-publishers.json').read_text(encoding='utf-8'))['editoriales']
    directorio = json.loads((root / 'data/editoriales.json').read_text(encoding='utf-8'))['publishers']
    return {**{p['slug']: p['name'] for p in directorio}, **{p['slug']: p['nombre'] for p in catalogo}}


def web_de(slug, nombre, directorio, root=ROOT):
    """Web oficial del sello o ''. Una página dentro de la web de su grupo no vale: su logo sería el del grupo."""
    for web in (directorio.get(slug, ''), editoriales_wikidata.web_oficial(slug, root)):
        if web and urllib.parse.urlparse(web).path.strip('/').count('/') == 0 and se_llama(web, nombre):
            return web
    ruta = root / f'data/reading-publisher-texts/{slug}.json'
    fuentes = json.loads(ruta.read_text(encoding='utf-8')).get('fuentes') or [] if ruta.is_file() else []
    return next(('https://' + urllib.parse.urlparse(f['url']).netloc for f in fuentes if se_llama(f.get('url', ''), nombre)), '')


RELLENO = re.compile(r'^(?:editorial|ediciones|edicions|libros|grupo)|(?:editorial|ediciones|edicions|libros|editores|books|ed)$')


def se_llama(web, nombre):
    """¿El dominio es el nombre del sello? «edicionesurano.com» y «Urano», sí; «todostuslibros.com» y «Urano», no."""
    dominio = re.sub(r'[^a-z0-9]', '', editoriales_wikidata.host(web).rsplit('.', 1)[0])
    suyo = llave(nombre)
    corto = RELLENO.sub('', suyo) or suyo
    return len(corto) > 2 and (dominio == suyo or (RELLENO.sub('', dominio) or dominio) == corto)


def bajar(url):
    import requests
    r = requests.get(url, headers={'User-Agent': AGENTE}, timeout=(8, 15))
    r.raise_for_status()
    if len(r.content) > MAXIMO_BYTES:
        raise ValueError('demasiado grande')
    return r.content, r.url


def ocupada(pagina):
    """¿El título de la página es de quien se ha quedado el dominio?"""
    from bs4 import BeautifulSoup
    titulo = BeautifulSoup(pagina, 'lxml').title
    return bool(titulo and OCUPADA.search(titulo.get_text(' ', strip=True)))


def revisar_webs(datos, root=ROOT, *, hoy, todas=False, traer=bajar):
    """Abre cada mes las webs que enlazan las fichas, repartidas por días. Devuelve las que han cambiado de manos."""
    ruta = root / 'data/editoriales-wikidata.json'
    fichas = json.loads(ruta.read_text(encoding='utf-8'))['editoriales'] if ruta.is_file() else {}
    webs = {editoriales_wikidata.host(e['web']): e['web'] for e in fichas.values() if e.get('web')}
    ocupadas = datos.setdefault('webs_ocupadas', {})

    def mirar(nombre):
        try:
            return ocupada(traer(webs[nombre])[0])
        except Exception:  # noqa: BLE001 - sin respuesta no se sabe: se queda como estaba
            return None

    toca, cambian = [h for h in sorted(webs) if todas or zlib.crc32(h.encode()) % 30 == hoy.toordinal() % 30], []
    with ThreadPoolExecutor(8) as hilos:
        for nombre, es in zip(toca, hilos.map(mirar, toca)):
            if es is None or es == (nombre in ocupadas):
                continue
            cambian.append(nombre)
            if es:
                ocupadas[nombre] = hoy.isoformat()
            else:
                del ocupadas[nombre]
    return cambian


def _src(img):
    for campo in ('src', 'data-src', 'data-lazy-src', 'data-original'):
        valor = (img.get(campo) or '').strip()
        if valor and not valor.startswith('data:'):
            return valor
    return ''


def candidatos(pagina, base, nombre):
    """URL de las imágenes que pueden ser el logo, de más a menos segura. Primero, la que la web declara suya en sus datos."""
    from bs4 import BeautifulSoup
    sopa, notas = BeautifulSoup(pagina, 'lxml'), {}
    for guion in sopa.find_all('script', type='application/ld+json'):
        m = re.search(r'"logo"\s*:\s*(?:\{[^{}]*?"(?:url|contentUrl)"\s*:\s*)?"([^"{}]+\.(?:png|svg|webp|jpe?g)[^"{}]*)"', guion.string or '')
        if m and not AJENO.search(m[1].rsplit('/', 1)[-1]):
            notas.setdefault(urllib.parse.urljoin(base, m[1].replace('\\/', '/')), (-99, 0))
    inicio = urllib.parse.urlparse(base).netloc.removeprefix('www.')
    for orden, img in enumerate(sopa.find_all('img')[:60]):
        src = _src(img)
        if not src:
            continue
        enlace, caja = img.find_parent('a'), img.find_parent(['header', 'nav'])
        suyo = ' '.join([src.rsplit('/', 1)[-1], img.get('alt') or '', img.get('id') or '', *(img.get('class') or [])])
        padres = ' '.join(' '.join([p.get('id') or '', *(p.get('class') or [])]) for p in list(img.parents)[:3] if p.name not in (None, 'body', 'html', '[document]'))
        if AJENO.search(suyo) or APARCADO.search(suyo) or img.find_parent('footer'):
            continue
        destino = urllib.parse.urlparse(urllib.parse.urljoin(base, enlace.get('href') or '')) if enlace else None
        a_inicio = bool(destino and destino.netloc.removeprefix('www.') == inicio and destino.path.strip('/') in ('', 'es', 'ca', 'inicio', 'index.php', 'index.html', 'home'))
        nota = 3 * bool(LOGO.search(suyo)) + 2 * bool(LOGO.search(padres)) + 2 * a_inicio + 2 * bool(caja) + (llave(nombre) in llave(img.get('alt') or ''))
        if nota >= 5:
            url = urllib.parse.urljoin(base, src)
            notas.setdefault(url, (-nota, orden))
    return [u for u in sorted(notas, key=notas.get) if not APARCADO.search(u)][:3]


class SinNavegador(RuntimeError):
    """Este equipo no puede pintar un SVG: el logo queda para otra pasada."""


class Pintor:
    """Pinta un SVG con un navegador: como <img> no ejecuta código ni pide nada fuera."""

    def __init__(self):
        self._juego = self._navegador = self._hoja = None
        self._roto = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self._navegador:
            self._navegador.close()
            self._juego.stop()

    def __call__(self, svg):
        if self._roto:
            raise SinNavegador
        if not self._navegador:
            try:
                from playwright.sync_api import sync_playwright  # solo si hay algún SVG
                self._juego = sync_playwright().start()
                self._navegador = self._juego.chromium.launch()
            except Exception as exc:
                self._roto = True
                if self._juego:
                    self._juego.stop()
                raise SinNavegador from exc
            self._hoja = self._navegador.new_page(viewport={'width': 1000, 'height': 700})
        dato = base64.b64encode(svg).decode()
        self._hoja.set_content('<body style="margin:0;background:transparent"><img style="display:block;width:960px;height:640px;object-fit:contain" '
                               f'src="data:image/svg+xml;base64,{dato}">')
        self._hoja.evaluate('document.images[0].decode()')
        return self._hoja.locator('img').screenshot(omit_background=True)


def preparar(contenido, pintar):
    """(webp, ancho, alto, fondo) con el logo recortado a su tinta, o None si no se vería bien."""
    from PIL import Image, ImageChops, ImageStat
    if b'<svg' in contenido[:2000].lower():
        contenido = pintar(contenido)
    imagen = Image.open(io.BytesIO(contenido))
    imagen.seek(0)
    imagen = imagen.convert('RGBA')
    alfa = imagen.getchannel('A')
    transparente = alfa.getextrema()[0] < 200
    caja = alfa.point(lambda v: 255 if v > 16 else 0).getbbox()
    if transparente and caja and ImageStat.Stat(alfa.crop(caja)).mean[0] > 242:
        # Trae su propio fondo y solo le sobran las esquinas: se trata como una imagen opaca.
        entera = Image.new('RGBA', imagen.size, 'white')
        entera.alpha_composite(imagen)
        imagen, transparente = entera.crop(caja), False
    if not transparente:  # fondo liso: el color de su esquina
        plano = imagen.convert('RGB')
        fondo = Image.new('RGB', plano.size, plano.getpixel((0, 0)))
        caja = ImageChops.difference(plano, fondo).convert('L').point(lambda v: 255 if v > 24 else 0).getbbox()
    if not caja:
        return None
    imagen = imagen.crop(caja)
    ancho, alto = imagen.size
    if min(ancho, alto) < BAJO or max(ancho, alto) < CORTO or not 0.33 <= ancho / alto <= 9:
        return None
    escala = min(ALTO / alto, ANCHO / ancho, 1)
    if escala < 1:
        imagen = imagen.resize((max(1, round(ancho * escala)), max(1, round(alto * escala))), Image.LANCZOS)
    gris, mascara = imagen.convert('L'), imagen.getchannel('A').point(lambda v: 255 if v > 128 else 0)
    if transparente:
        tinta = ImageStat.Stat(gris, mascara)
        if not tinta.count[0]:
            return None
        tonos = gris.histogram(mascara)
        blanco, negro = sum(tonos[225:]) / sum(tonos), sum(tonos[:90]) / sum(tonos)
        oscuro = tinta.mean[0] > 205 or (blanco > 0.2 and negro < 0.05)  # parte del nombre va en blanco
    else:
        if ImageStat.Stat(gris).stddev[0] < 6:
            return None
        oscuro = False
    salida = io.BytesIO()
    imagen.save(salida, 'WEBP', quality=88, method=6)
    return salida.getvalue(), imagen.width, imagen.height, 'oscuro' if oscuro else ''


def de_los_grupos(nombres, log=print, traer=bajar):
    """{slug: (url del logo, página)} de los sellos que Planeta y Penguin enseñan en su web."""
    from bs4 import BeautifulSoup
    por_llave = {}
    for slug, nombre in nombres.items():
        por_llave.setdefault(llave(nombre), []).append(slug)
    salida = {}
    for pagina, selector, patron in GRUPOS:
        try:
            html, base = traer(pagina)
        except Exception as exc:  # noqa: BLE001 - se repite en la siguiente pasada
            log(f'{pagina}: {type(exc).__name__}: {exc}')
            continue
        for img in BeautifulSoup(html, 'lxml').select(selector):
            m = patron.match((img.get('alt') or '').strip())
            for slug in por_llave.get(llave(m['sello']), ()) if m and _src(img) else ():
                salida.setdefault(slug, (urllib.parse.urljoin(base, _src(img)), pagina))
    return salida


def run(root=ROOT, *, hoy=None, maximo=None, solo=(), webs=False, log=print, traer=bajar):
    hoy, datos, nombres = hoy or site_today(), leer(root), sellos(root)
    limite = (hoy - dt.timedelta(days=REPASO_DIAS)).isoformat()
    for slug in [s for s, x in datos['logos'].items() if not cover_store.exists(x['url'], root)]:
        del datos['logos'][slug]
    cambian = revisar_webs(datos, root, hoy=hoy, todas=webs, traer=traer)
    if cambian:
        log(f'Webs de editorial que han cambiado de manos: {", ".join(cambian)}')
    faltan = [s for s in nombres if (not solo or s in solo) and s not in datos['logos'] and s not in datos.get('descartados', {})
              and (solo or datos['sin_logo'].get(s, '') < limite)]
    faltan = sorted(faltan)[:maximo]
    directorio = {p['slug']: p.get('website_url') or '' for p in json.loads((root / 'data/editoriales.json').read_text(encoding='utf-8'))['publishers']}
    cuenta, grupos = Counter(mirados=len(faltan)), de_los_grupos(nombres, log, traer) if faltan else {}

    def buscar(slug):
        """Lista de (bytes, fuente) por probar, None si la web no contestó."""
        try:
            if slug in grupos:
                return [(traer(grupos[slug][0])[0], grupos[slug][1])]
            web = web_de(slug, nombres[slug], directorio, root)
            if not web:
                return []
            html, base = traer(web)
            if not se_llama(base, nombres[slug]) or ocupada(html):  # el dominio lleva ahora a otra web
                return []
            bajadas = []
            for u in candidatos(html, base, nombres[slug]):
                try:
                    bajadas.append((traer(u)[0], web))
                except Exception:  # noqa: BLE001 - imagen rota: se prueba la siguiente
                    continue
            return bajadas
        except Exception:  # noqa: BLE001 - una web caída no para las demás
            return None

    with ThreadPoolExecutor(8) as hilos, Pintor() as pintar, cover_store.lote(root):
        for slug, hallados in zip(faltan, hilos.map(buscar, faltan)):
            logo = None
            for contenido, fuente in hallados or ():
                try:
                    hecho = preparar(contenido, pintar)
                except SinNavegador:
                    hallados = None
                    break
                except Exception:  # noqa: BLE001 - no es una imagen que se pueda abrir
                    continue
                if hecho:
                    webp, ancho, alto, fondo = hecho
                    ruta = cover_store.fresh_name(f'/assets/reading-covers/logo-{slug}.webp', webp)
                    cover_store.put(root, ruta, webp)
                    logo = {'url': ruta, 'ancho': ancho, 'alto': alto, 'fuente': fuente, **({'fondo': fondo} if fondo else {})}
                    break
            if logo:
                datos['logos'][slug] = logo
                datos['sin_logo'].pop(slug, None)
                cuenta['logos'] += 1
            elif hallados is None:
                cuenta['web_sin_respuesta'] += 1
                datos['sin_logo'][slug] = (hoy - dt.timedelta(days=REPASO_DIAS - SIN_RESPUESTA_DIAS)).isoformat()
            else:
                datos['sin_logo'][slug] = hoy.isoformat()
    guardar(datos, root)
    return dict(cuenta)


if __name__ == '__main__':
    opciones = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opciones.add_argument('--maximo', type=int)
    opciones.add_argument('--solo', nargs='*', default=())
    opciones.add_argument('--webs', action='store_true', help='abre todas las webs enlazadas, no solo las de hoy')
    o = opciones.parse_args()
    print(json.dumps(run(maximo=o.maximo, solo=o.solo, webs=o.webs), ensure_ascii=False))
    print('Subidas al almacén:', cover_store.flush('Logos de editoriales'))
