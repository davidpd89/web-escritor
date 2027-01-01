"""Lo que cuenta una editorial en su propia web, para que las IA escriban su ficha con datos de primera mano.

Baja la portada y las páginas «quiénes somos», historia, colecciones, manuscritos y contacto, y se queda con el texto. Va a una
carpeta local (`.local/reading-publisher-texts/webs/`): no se publica, solo entra en el encargo de la ficha.

python scripts/editoriales_web.py <slug> …
"""
import datetime as dt
import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.robotparser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import editoriales_logos as logos  # noqa: E402

CACHE = ROOT / '.local/reading-publisher-texts/webs'
REPASO_DIAS, SIN_RESPUESTA_DIAS = 90, 7
PAGINAS, POR_PAGINA, EN_TOTAL = 6, 3000, 9000
UTIL = 500  # caracteres de frases, sin contar menús ni títulos sueltos: con menos no hay nada que contar
# Qué páginas interesan, de más a menos.
TEMAS = tuple(re.compile(p) for p in (
    r'quienes-?somos|qui-?som|sobre-?nosotr|sobre-?la-?editorial|la-?editorial\b|^(?:la-)?editorial$|nosotr[oa]s|nosaltres|about|conocenos|somos|^presentacion$',
    r'historia\b|history|trayectoria|filosofia',
    r'manuscrito|originales|originals|submission',
    r'^(?:nuestr[ao]s-|las-|ver-todas-las-|ver-todas-)?(?:colecciones|sellos)\b|^col-leccions|lineas-editoriales',
    r'contact',
))
FUERA = re.compile(r'(?i)cookie|privacidad|privacy|condiciones|carrito|cart\b|login|cuenta|account|\.(?:pdf|jpe?g|png|zip|epub)$|/(?:producto|product|libro|tag|autor|evento?s?|noticias?|blog)/|[_/=]\d+$')


def _llano(texto):
    sin = ''.join(c for c in unicodedata.normalize('NFD', str(texto or '').lower()) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', '-', sin).strip('-')


def enlaces(pagina, base):
    """Páginas de la misma web que hablan de la editorial: primero una de cada tema."""
    from bs4 import BeautifulSoup
    casa, hallados = urllib.parse.urlparse(base).netloc.removeprefix('www.'), {}
    for a in BeautifulSoup(pagina, 'lxml').find_all('a', href=True):
        try:
            destino = urllib.parse.urldefrag(urllib.parse.urljoin(base, a['href'].strip()))[0]
            partes = urllib.parse.urlparse(destino)
        except ValueError:  # un enlace mal escrito
            continue
        if partes.scheme not in ('http', 'https') or partes.netloc.removeprefix('www.') != casa or not partes.path.strip('/') or FUERA.search(destino):
            continue
        rotulo, final = _llano(a.get_text(' ', strip=True)), _llano(partes.path.rstrip('/').rsplit('/', 1)[-1])
        for tema, patron in enumerate(TEMAS):
            if (len(rotulo) < 45 and patron.search(rotulo)) or patron.search(final):
                hallados.setdefault(tema, {}).setdefault(destino)
                break
    filas = [(puesto, tema, url) for tema, urls in hallados.items() for puesto, url in enumerate(urls)]
    return list(dict.fromkeys(url for _, _, url in sorted(filas)))[:PAGINAS - 1]


def texto_de(pagina):
    """(título, líneas de texto) de una página, sin menús, formularios ni código."""
    from bs4 import BeautifulSoup
    sopa = BeautifulSoup(pagina, 'lxml')
    titulo = sopa.title.get_text(' ', strip=True) if sopa.title else ''
    for x in sopa(['script', 'style', 'noscript', 'nav', 'header', 'form', 'svg', 'template', 'iframe', 'select', 'button']):
        x.decompose()
    for corte in sopa.find_all(['p', 'li', 'br', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'td', 'address', 'section']):
        corte.insert_before('\n')
        corte.append('\n')
    lineas = (re.sub(r'\s+', ' ', x).strip() for x in (sopa.body or sopa).get_text().split('\n'))
    return titulo[:150], [x for x in lineas if len(x) > 2]


def leer_web(web, traer=logos.bajar):
    """Páginas [{url, titulo, texto}] de la web, con la portada al final, o [] si no dice nada que sirva."""
    html, base = traer(web)
    normas = urllib.robotparser.RobotFileParser()
    try:
        normas.parse(traer(urllib.parse.urljoin(base, '/robots.txt'))[0].decode('utf-8', 'replace').splitlines())
    except Exception:  # noqa: BLE001 - sin robots.txt no hay nada vetado
        normas.parse([])
    if not normas.can_fetch(logos.AGENTE, base):
        return []
    bajadas = []
    for url in enlaces(html, base):
        if not normas.can_fetch(logos.AGENTE, url):
            continue
        try:
            contenido, final = traer(url)
        except Exception:  # noqa: BLE001 - una página rota no deja sin las demás
            continue
        bajadas.append((final, contenido))
    bajadas.append((base, html))  # casi todo lo de la portada son libros a la venta
    vistas, paginas, quedan = set(), [], EN_TOTAL
    for url, contenido in bajadas:
        titulo, lineas = texto_de(contenido)
        nuevas = [x for x in dict.fromkeys(lineas) if x not in vistas]  # el pie se repite en todas
        vistas.update(nuevas)
        texto = '\n'.join(nuevas)[:min(POR_PAGINA, quedan)].strip()
        if texto:
            paginas.append({'url': url, 'titulo': titulo, 'texto': texto})
            quedan -= len(texto)
    prosa = sum(len(x) for p in paginas for x in p['texto'].split('\n') if len(x) >= 60)
    return paginas if prosa >= UTIL else []


def directorio(root=ROOT):
    """{slug: web} del directorio de editoriales."""
    ruta = root / 'data/editoriales.json'
    return {p['slug']: p.get('website_url') or '' for p in json.loads(ruta.read_text(encoding='utf-8'))['publishers']} if ruta.is_file() else {}


def guardada(slug, cache=CACHE, hoy=None):
    """Lo leído de su web si sigue vigente ({url, fecha, paginas}), o None si toca pedirla."""
    try:
        x = json.loads((cache / f'{slug}.json').read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return None
    dias = ((hoy or dt.date.today()) - dt.date.fromisoformat(x['fecha'])).days
    return x if dias < (SIN_RESPUESTA_DIAS if x.get('caida') else REPASO_DIAS) else None


def de(slug, nombre, web, cache=CACHE, hoy=None, traer=logos.bajar):
    """{url, fecha, paginas} de la web del sello; `paginas` vacía si no contesta, si lleva a otro sitio o si no cuenta nada."""
    hoy = hoy or dt.date.today()
    if x := guardada(slug, cache, hoy):
        return x
    x = {'url': web, 'fecha': hoy.isoformat(), 'paginas': []}

    def suya(url):
        contenido, final = traer(url)
        if not logos.se_llama(final, nombre):  # el dominio lleva ahora a otra web
            raise ValueError('lleva a otra web')
        return contenido, final
    try:
        x['paginas'] = leer_web(web, suya)
    except Exception as exc:  # noqa: BLE001 - una web caída no para las fichas
        x['caida'] = type(exc).__name__
    cache.mkdir(parents=True, exist_ok=True)
    provisional = cache / f'{slug}.json.tmp'
    provisional.write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding='utf-8')
    provisional.replace(cache / f'{slug}.json')
    return x


PALABRA = re.compile(r'\w+')


def copiado(texto, paginas, seguidas=14):
    """Primer trozo de `texto` calcado de la web, o ''. Una lista de autores o títulos coincide sin ser copia."""
    def trozos(palabras):
        return (palabras[i:i + seguidas] for i in range(len(palabras) - seguidas + 1))
    suyos = {tuple(x.lower() for x in t) for p in paginas for t in trozos(PALABRA.findall(p['texto']))}
    return next((' '.join(t) for t in trozos(PALABRA.findall(str(texto or '')))
                 if tuple(x.lower() for x in t) in suyos and sum(x.islower() for x in t) >= 8), '')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    nombres, webs = logos.sellos(), directorio()
    for s in sys.argv[1:]:
        w = logos.web_de(s, nombres[s], webs) if s in nombres else ''
        leido = de(s, nombres[s], w) if w else None
        print(s, w or 'sin web', [(p['url'], len(p['texto'])) for p in leido['paginas']] if leido else '', (leido or {}).get('caida', ''))
