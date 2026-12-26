"""Lector de páginas de autor de amazon.es (fase 4 de docs/decisiones/0011-amazon-fuentes-edge.md).

La página de autor (`/stores/author/ID`) trae en su HTML, sin scroll ni clics:
- la biografía (tile `aboutAuthor`, a menudo en inglés): va a la ficha de autor como `biografia_amazon`, que la cola
  de textos (scripts/reading-author-texts.py, `datos_conocidos`) reescribe y traduce; nunca se copia tal cual;
- la foto del autor (`og:image` de amzn-author-media);
- sus libros más vendidos con todo lo que la tarjeta sabe (tile `mostPopularBook`): ASIN por formato, saga con su
  número, valoración y opiniones, precio, insignia de más vendido con su categoría y portada. El ASIN de un impreso es
  su ISBN-10, así que cada libro queda atado a su ISBN-13.

El bucle del Edge lector (scripts/reading-amazon-audit.py) intercala un turno de autor entre fichas y listados. Cada
autor con `amazon_autor_id` se lee primero una vez (los nunca leídos van antes) y luego cada REVISAR_DIAS como
mantenimiento de precios y opiniones. Lo leído vive en `.local/amazon-autores/autores.json` y se sube cada hora a la
rama catalogo-estado como `amazon-autores.json`.

Uso suelto: python scripts/amazon_autores.py B001H6V7I0  (imprime lo extraído)
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
from datetime import date, datetime, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from amazon_listados import _leer, isbn_de_asin  # noqa: E402
from author_names import author_key, fold, may_have_card  # noqa: E402

LOCAL = ROOT / '.local/amazon-autores'
SALIDA = LOCAL / 'autores.json'
BUSCADOS = LOCAL / 'buscados.json'  # {author_key: día en que se buscó su página por el nombre}
REBUSCAR_DIAS = 60
NOMBRE = 'amazon-autores.json'  # en la rama catalogo-estado (scripts/catalogo_estado.py, AJENOS)
AUTORES = 'data/reading-authors.json'
REVISAR_DIAS = 30  # mantenimiento: cada autor se vuelve a leer al mes (precios, opiniones, libros nuevos)
PUBLICAR_CADA = 3600
MADRID = ZoneInfo('Europe/Madrid')
CAPTCHA = re.compile(r'validateCaptcha|id="captchacharacters"')
SILUETA = '01Kv-W2ysOL'  # la imagen de Amazon cuando el autor no tiene foto
TANDA = 16  # páginas de autor pedidas a la vez (LectorLigero.varias): 16 en 2 s el 25/12
GUARDAR_CADA = 30  # s: el almacén entero se reescribe; una parada pierde como mucho medio minuto de lecturas
FRENO_S = 1800
FALLOS_MAX = 3
AUTOR_V = 2  # lo que se saca de la página; al subirlo se vuelven a leer. 2 (25/12): la foto que no está en amzn-author-media
OG_IMAGE = re.compile(r'<meta\s+property="og:image"\s+content="([^"]+)"')
_DEC = json.JSONDecoder()


def url_autor(autor_id):
    return f'https://www.amazon.es/stores/author/{autor_id}'


def _bloques(html, clave):
    """Todos los valores JSON que siguen a `clave` (p. ej. '"products":', con o sin espacios) en el HTML."""
    patron = re.compile(re.escape(clave.rstrip(':')) + r'\s*:\s*')
    pos = 0
    while m := patron.search(html, pos):
        try:
            valor, fin = _DEC.raw_decode(html, m.end())
        except ValueError:
            pos = m.end()
            continue
        yield valor
        pos = fin


def _texto(v):
    return (v or {}).get('displayString') if isinstance(v, dict) else None


def libro(p):
    """Una tarjeta de producto de la página de autor, en el formato del almacén."""
    asin = str(p.get('asin') or '').upper()
    out = {'asin': asin}
    if isbn := isbn_de_asin(asin):
        out['isbn13'] = isbn
    if titulo := _texto(p.get('title')):
        out['titulo'] = unescape(titulo)
    binding = ((p.get('bindingInformation') or {}).get('binding') or {})
    if binding.get('symbol'):
        out['formato'] = binding['symbol']
    serie = p.get('bookSeriesInfo') or {}
    if serie.get('seriesTitle'):
        out['serie'] = {k2: serie[k1] for k1, k2 in (('seriesTitle', 'titulo'), ('position', 'numero'), ('total', 'total'))
                        if serie.get(k1) not in (None, '')}
    resenas = p.get('customerReviewsSummary') or {}
    if isinstance((resenas.get('rating') or {}).get('value'), (int, float)):
        out['valoracion'] = resenas['rating']['value']
    if isinstance((resenas.get('count') or {}).get('value'), int):
        out['opiniones'] = resenas['count']['value']
    oferta = (p.get('marketplaceOfferSummary') or {})
    precio = ((oferta.get('newOfferSummary') or oferta.get('anyOfferSummary') or {}).get('minPrice') or {})
    if isinstance(precio.get('amount'), (int, float)) and precio.get('currencyCode') == 'EUR':
        out['precio'] = round(precio['amount'] * 100)
    insignias = ((p.get('bestSellers') or {}).get('badges') or [])
    for b in insignias:
        if b.get('type') == 'TOP_SELLER' and isinstance(b.get('rank'), int):
            ver = b.get('viewOnAmazon') or {}
            nodo = re.search(r'/(\d{6,})(?:/|$)', ver.get('url') or '')
            out['mas_vendido'] = {'puesto': b['rank'], 'categoria': unescape(_texto(ver.get('data')) or ''),
                                  **({'nodo': nodo.group(1)} if nodo else {})}
            break
    formatos = {}
    for item in ((p.get('mediaMatrix') or {}).get('items') or []):
        simbolo = (item.get('binding') or {}).get('symbol')
        otro = re.search(r'/products/([A-Z0-9]{10})$', item.get('product') or '')
        if simbolo and otro:
            formatos.setdefault(simbolo, otro.group(1))
    if formatos:
        out['formatos'] = formatos
    imagenes = ((p.get('productImages') or {}).get('images') or [])
    if imagenes and ((imagenes[0].get('hiRes') or {}).get('url') or '').startswith('https://'):
        out['portada'] = imagenes[0]['hiRes']['url']
    return out


def _imagen(url):
    """Nombre de la imagen sin el tamaño: 81s7wYI6GBL._SY300_.jpg y 81s7wYI6GBL.jpg son la misma."""
    return url.rsplit('/', 1)[-1].split('.')[0]


def isbns_de(fila):
    """ISBN-13 de un libro de la página de autor: el suyo y los de sus otros formatos impresos."""
    if 'isbns' in fila:
        return fila['isbns']
    formatos = fila.get('formatos') if isinstance(fila.get('formatos'), dict) else {}
    return list(dict.fromkeys(i for i in (fila.get('isbn13'), *(isbn_de_asin(a) for a in formatos.values() if isinstance(a, str))) if i))


def compacto(reg):
    """El registro como se guarda: de cada libro solo su ISBN y su saga. Título, precio, portada y opiniones los da la
    ficha del propio libro; con ellos 1.700 autores ocupaban 26 MB y los 20.000 del catálogo no cabrían en la rama."""
    if not isinstance(reg, dict) or not isinstance(reg.get('libros'), list):
        return reg
    filas = [{'isbns': isbns, **({'serie': f['serie']} if f.get('serie') else {})}
             for f in reg['libros'] if isinstance(f, dict) and (isbns := isbns_de(f))]
    return {**{k: v for k, v in reg.items() if k != 'libros'}, **({'libros': filas} if filas else {})}


def en_texto(almacen):
    """JSON con un autor por línea: ocupa poco y las diferencias en git son pequeñas."""
    return '{\n' + ',\n'.join(json.dumps(i) + ':' + json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
                              for i, r in sorted(almacen.items())) + '\n}\n'


def extraer(html):
    """Lo que la página de autor trae en su HTML. {'captcha': True} si Amazon pide captcha; {} si no es página de autor."""
    if CAPTCHA.search(html or ''):
        return {'captcha': True}
    out = {}
    for bio in _bloques(html, '"biography":'):
        if isinstance(bio, list) and any(isinstance(x, str) and x.strip() for x in bio):
            out['biografia'] = '\n\n'.join(unescape(x).strip() for x in bio if isinstance(x, str) and x.strip())
            break
    for nombre in _bloques(html, '"authorName":'):
        if isinstance(nombre, str) and nombre.strip():
            out['nombre'] = unescape(nombre.strip())
            break
    mejor = []
    for productos in _bloques(html, '"products":'):
        if isinstance(productos, list) and len(productos) > len(mejor) and all(isinstance(p, dict) and p.get('asin') for p in productos):
            mejor = productos
    libros = {}
    for p in mejor:
        fila = libro(p)
        libros.setdefault(fila['asin'], fila)
    # La imagen de la página es la foto del autor, esté en amzn-author-media o en images/I (25/12: Lisa Kleypas y muchos
    # más salían «sin foto»). No lo es la silueta genérica ni la portada de uno de sus libros.
    if ((m := OG_IMAGE.search(html)) and m.group(1).startswith('https://m.media-amazon.com/images/') and SILUETA not in m.group(1)
            and _imagen(m.group(1)) not in {_imagen(f.get('portada') or '') for f in libros.values()}):
        out['foto'] = m.group(1)
    if libros:
        out['libros'] = list(libros.values())
    for total in _bloques(html, '"totalResultCount":'):
        if isinstance(total, int):
            out['total_libros'] = total
            break
    return out


def pendientes(ids, almacen, hoy, revisar_dias=REVISAR_DIAS):
    """IDs por leer hoy: primero los nunca leídos (en el orden dado), luego los leídos con un extractor anterior
    (AUTOR_V) y al final los más antiguos ya vencidos."""
    corte = (date.fromisoformat(hoy) - timedelta(days=revisar_dias)).isoformat()
    nuevos = [i for i in ids if not (almacen.get(i) or {}).get('leido')]  # solo visto en una ficha = sin leer
    leidos = [i for i in ids if (almacen.get(i) or {}).get('leido')]
    anteriores = [i for i in leidos if almacen[i].get('v', 1) < AUTOR_V]
    vencidos = sorted((i for i in leidos if almacen[i].get('v', 1) >= AUTOR_V and almacen[i]['leido'] <= corte),
                      key=lambda i: almacen[i]['leido'])
    return nuevos + anteriores + vencidos


def ids_de_autores(texto, libros_por_autor=None):
    """IDs de Amazon de data/reading-authors.json (texto JSON), sin repetir. En el orden del fichero o, si se pasa
    `libros_por_autor` ({nombre: nº de libros en el catálogo}), primero los de más libros (25/12: 120 autores con 5 o
    más libros seguían sin leer porque el fichero va por orden alfabético y la cola sigue el orden dado)."""
    try:
        autores = (json.loads(texto) or {}).get('autores') or []
    except ValueError:
        return []
    if libros_por_autor:
        autores = sorted(autores, key=lambda a: -libros_por_autor.get(a.get('nombre'), 0))
    vistos = []
    for a in autores:
        i = str(a.get('amazon_autor_id') or '')
        if re.fullmatch(r'[A-Z0-9]{10}', i) and i not in vistos:
            vistos.append(i)
    return vistos


RESULTADO = re.compile(r'data-asin="([A-Z0-9]{10})"[^>]*data-component-type="s-search-result"|data-component-type="s-search-result"[^>]*data-asin="([A-Z0-9]{10})"')
TITULO_RESULTADO = re.compile(r'<h2[^>]*aria-label="([^"]+)"')
AUTOR_RESULTADO = re.compile(r'<a[^>]*href="/[^"/]+/e/([A-Z0-9]{10})[^"]*"[^>]*>([^<]+)</a>')


def url_busqueda(nombre):
    return f'https://www.amazon.es/s?i=stripbooks&k={quote(nombre)}'


def resultados(html):
    """[(ISBN-13 o None, título, [(ID, nombre)])] de las tarjetas de una búsqueda de libros con el enlace a la página
    de cada autor que la tiene."""
    marcas = list(RESULTADO.finditer(html or ''))
    out = []
    for m, sig in zip(marcas, [*marcas[1:], None]):
        trozo = html[m.end():sig.start() if sig else m.end() + 60000]
        titulo = TITULO_RESULTADO.search(trozo)
        out.append((isbn_de_asin(m.group(1) or m.group(2)), unescape(titulo.group(1)) if titulo else '',
                    [(i, unescape(n).strip()) for i, n in AUTOR_RESULTADO.findall(trozo)]))
    return out


def titulo_corto(texto):
    return fold(re.split(r'[:(]', str(texto or ''))[0])


def libros_por_firma(libros):
    """{author_key: {nombre, isbns, titulos}} de los autores de los libros publicados que pueden tener ficha."""
    out = {}
    for b in libros:
        if b.get('estado') != 'publicado':
            continue
        for nombre in b.get('autores') or []:
            if may_have_card(nombre):
                suyo = out.setdefault(author_key(nombre), {'nombre': nombre, 'isbns': set(), 'titulos': set()})
                suyo['isbns'] |= {b['isbn13']} if b.get('isbn13') else set()
                suyo['titulos'].add(titulo_corto(b.get('titulo')))
    return out


def confirmados(almacen, por_firma):
    """{author_key: ID} de las páginas de autor con el nombre de una firma nuestra y al menos uno de sus libros: el
    nombre solo no basta, un homónimo colgaría su foto y su vida en la ficha de otro. Si varias páginas lo cumplen
    (Amazon tiene autores repetidos) gana la que trae biografía, luego foto y luego más libros."""
    out = {}
    for ident, reg in (almacen or {}).items():
        if not isinstance(reg, dict):
            continue
        ficha = reg.get('ficha') if isinstance(reg.get('ficha'), dict) else {}
        # Su página y la tarjeta del libro pueden escribirlo distinto («Ana Oncina» / «Ana Oncina Tortosa»): valen las dos.
        claves = {author_key(n) for n in (reg.get('nombre'), ficha.get('nombre')) if n} & por_firma.keys()
        if not claves:
            continue
        isbns = {i for f in reg.get('libros') or [] if isinstance(f, dict) for i in isbns_de(f)} | set(ficha.get('de') or [])
        merito = (bool(reg.get('biografia')), bool(reg.get('foto')), len(reg.get('libros') or []), ident)
        for clave in claves:
            if isbns & por_firma[clave]['isbns']:
                out[clave] = max(out.get(clave, merito), merito)
    return {k: v[-1] for k, v in out.items()}


def fusionar(viejo, nuevo):
    """Une dos almacenes {ID: registro}: de cada autor gana la lectura más reciente."""
    out = dict(viejo or {})
    for i, reg in (nuevo or {}).items():
        antes = out.get(i) or {}
        gana = dict(reg) if (reg.get('leido') or '') >= (antes.get('leido') or '') else dict(antes)
        # Lo que dijo la ficha de un libro (biografía de la editorial) va aparte de la página de autor: gana la más
        # reciente de las dos, venga del almacén que venga.
        fichas = [f for f in (antes.get('ficha'), reg.get('ficha')) if isinstance(f, dict)]
        if fichas:
            gana['ficha'] = max(fichas, key=lambda f: f.get('fecha') or '')
        out[i] = gana
    return out


def de_ficha(almacen, autores_amazon, fuente_url, hoy):
    """Apunta en el almacén lo que la ficha de un libro dice de sus autores (ID, nombre y biografía de la editorial o
    de la tarjeta «Sobre el autor»). No marca el autor como leído: su página entra en la cola. Devuelve los ID nuevos."""
    nuevos = []
    for a in autores_amazon or []:
        i = a.get('id') if isinstance(a, dict) else None
        if not isinstance(i, str) or not re.fullmatch(r'[A-Z0-9]{10}', i):
            continue
        if i not in almacen:
            nuevos.append(i)
        reg = almacen.setdefault(i, {})
        bio = a.get('bio_editorial') or a.get('bio_tarjeta')
        ficha = {'nombre': a.get('nombre') or '', 'fuente_url': fuente_url, 'fecha': hoy,
                 **({'biografia': bio, 'origen': 'editorial' if a.get('bio_editorial') else 'tarjeta'} if bio else {})}
        if not bio and (reg.get('ficha') or {}).get('biografia'):
            continue  # una ficha sin biografía no borra la que dio otro libro
        reg['ficha'] = ficha
    return nuevos


class Lector:
    """Lee una página de autor por turno; el bucle de la auditoría la intercala con fichas y listados."""

    def __init__(self, lector, pausa=(1.5, 4.0), ligero=None):
        self.ligero = ligero  # amazon_edge.LectorLigero: con él cada turno lee TANDA páginas a la vez
        self.guardado, self.frenado, self.fallos = 0.0, 0.0, {}
        self.lector = lector  # amazon_edge.Lector (o un doble en los tests): cargar(url), mirar() y evaluar(js)
        self.pausa = pausa
        self.primero = []  # autores de los libros por publicar (amazon_fichas_completas): su ficha se hace con la página ya leída
        self.ids = []  # los pone el bucle desde data/reading-authors.json de origin/main
        self.almacen = {i: compacto(r) for i, r in _leer(SALIDA, {}).items()}
        self.publicado = time.time()
        self.cambios = 0
        self.buscados, self.busquedas, self.por_firma = _leer(BUSCADOS, {}), [], {}

    def cola(self):
        """Los ID de los autores de los libros por publicar, los del catálogo y, detrás, los que las fichas descubrieron."""
        return list(dict.fromkeys([*self.primero, *self.ids, *self.almacen]))

    def primero_los_de(self, records, hoy):
        """Autores de libros aún sin publicar: al almacén y al principio de la cola."""
        self.de_fichas(records, hoy)
        ids = [a.get('id') for r in records for a in r['ficha'].get('autores_amazon') or [] if a.get('id') in self.almacen]
        self.primero = list(dict.fromkeys([*self.primero, *ids]))

    def por_leer(self, hoy):
        return [i for i in pendientes(self.cola(), self.almacen, hoy) if self.fallos.get(i, 0) < FALLOS_MAX]

    def pendiente(self, hoy):
        return time.time() >= self.frenado and bool(self.por_leer(hoy) or (self.ligero is not None and self.busquedas))

    def guardar(self, forzar=False):
        if forzar or time.time() - self.guardado > GUARDAR_CADA:
            SALIDA.parent.mkdir(parents=True, exist_ok=True)
            tmp = SALIDA.with_suffix('.tmp')
            tmp.write_text(en_texto(self.almacen), encoding='utf-8')
            tmp.replace(SALIDA)
            self.guardado = time.time()

    def poner_busquedas(self, libros, con_id, hoy):
        """Autores de libros publicados sin página de Amazon conocida, los de más libros delante. La ficha del libro solo
        enlaza a uno de cada tres (25/12); el buscador da la página de muchos de los demás. Devuelve cuántos."""
        self.por_firma = libros_por_firma(libros)
        sabidos = set(con_id) | set(confirmados(self.almacen, self.por_firma))
        corte = (date.fromisoformat(hoy) - timedelta(days=REBUSCAR_DIAS)).isoformat()
        self.busquedas = sorted((k for k in self.por_firma if k not in sabidos and self.buscados.get(k, '') < corte),
                                key=lambda k: (-len(self.por_firma[k]['titulos']), k))
        print(f'Autores: {len(self.por_firma)} con libros publicados, {len(sabidos & set(self.por_firma))} con página de Amazon, '
              f'{len(self.busquedas)} por buscar', flush=True)
        return len(self.busquedas)

    def buscar(self, hoy):
        """Busca TANDA autores por su nombre: las páginas de quien se llama igual entran en la cola de lectura y, si la
        tarjeta es de un libro suyo de los nuestros, ya confirmadas."""
        claves, self.busquedas = self.busquedas[:TANDA], self.busquedas[TANDA:]
        paginas = self.ligero.varias([url_busqueda(self.por_firma[k]['nombre']) for k in claves])
        candidatas, seguros, fallidas = 0, 0, []
        for clave in claves:
            suyo = self.por_firma[clave]
            pagina = paginas.get(url_busqueda(suyo['nombre']))
            if getattr(pagina, 'code', None) in (429, 503) or (isinstance(pagina, str) and CAPTCHA.search(pagina)):
                return self.frenar(claves[claves.index(clave):] + fallidas)
            if not isinstance(pagina, str) or 's-result' not in pagina:
                self.fallos[clave] = self.fallos.get(clave, 0) + 1
                if self.fallos[clave] < FALLOS_MAX:
                    fallidas.append(clave)
                continue
            self.buscados[clave] = hoy
            for isbn, titulo, autores in resultados(pagina):
                for ident, nombre in autores:
                    if author_key(nombre) != clave:
                        continue
                    reg = self.almacen.setdefault(ident, {})
                    if not reg.get('ficha'):
                        reg['ficha'] = {'nombre': nombre, 'fuente_url': url_busqueda(suyo['nombre']), 'fecha': hoy}
                        candidatas += 1
                    if isbn in suyo['isbns'] or titulo_corto(titulo) in suyo['titulos']:
                        nuestros = sorted(suyo['isbns'])[:3]
                        seguros += reg['ficha'].get('de') != nuestros
                        reg['ficha']['de'] = nuestros
                        self.cambios += 1
        self.busquedas += fallidas
        self.guardar()
        BUSCADOS.write_text(json.dumps(self.buscados, ensure_ascii=False, sort_keys=True), encoding='utf-8')
        print(f'Autores buscados: {len(claves)}, {candidatas} páginas nuevas, {seguros} confirmadas (quedan {len(self.busquedas)})', flush=True)
        return 'leido'

    def frenar(self, claves=()):
        self.busquedas = [*claves, *self.busquedas]
        self.frenado = time.time() + FRENO_S
        print(f'Amazon frena las páginas de autor: esperan {FRENO_S // 60} min', flush=True)
        return 'leido'

    def de_ficha(self, record, hoy):
        """Autores de la ficha de un libro recién auditado (reading-amazon-audit): al almacén y a la cola."""
        ficha = record.get('ficha') or {}
        if not ficha.get('autores_amazon') or not record.get('asin'):
            return []
        nuevos = de_ficha(self.almacen, ficha['autores_amazon'], f"https://www.amazon.es/dp/{record['asin']}", hoy)
        self.cambios += 1
        self.guardar()
        return nuevos

    def de_fichas(self, records, hoy):
        """Como `de_ficha` con varias a la vez: el almacén (15 MB) se escribe una sola vez."""
        con_autor = [r for r in records if r.get('asin') and (r.get('ficha') or {}).get('autores_amazon')]
        nuevos = [n for r in con_autor for n in
                  de_ficha(self.almacen, r['ficha']['autores_amazon'], f"https://www.amazon.es/dp/{r['asin']}", hoy)]
        if con_autor:
            self.cambios += len(con_autor)
            self.guardar()
        return nuevos

    def leer(self, url):
        if getattr(self.lector, 'ws', True) is None:
            self.lector.abrir()
        try:
            self.lector.cargar(url)
            if hasattr(self.lector, 'mirar'):
                self.lector.mirar()
            else:
                time.sleep(random.uniform(*self.pausa))
            return self.lector.evaluar('document.documentElement.outerHTML') or ''
        except (OSError, ValueError):
            self.lector.cerrar()
            raise
        except Exception as exc:  # websocket cerrado a mitad: fallo de red de este turno
            self.lector.cerrar()
            raise OSError(f'Edge lector: {exc!r}') from exc

    def turno(self, hoy):
        """Lee el autor que toca: 'captcha', 'vacia' (no es página de autor), 'leido' o None si no quedaba nadie."""
        cola = self.por_leer(hoy)
        if not cola and self.ligero is not None and self.busquedas:
            return self.buscar(hoy)
        if not cola:
            return None
        if self.ligero is not None:
            return self.tanda(cola, hoy)
        autor_id = cola[0]
        datos = extraer(self.leer(url_autor(autor_id)))
        if datos.get('captcha'):
            print(f'Autor {autor_id}: captcha', flush=True)
            return 'captcha'
        resultado = self.apuntar(autor_id, datos, hoy)
        self.guardar()
        print(f"Autor {autor_id}: {resultado}, {len(datos.get('libros') or [])} libros, "
              f"bio={'sí' if datos.get('biografia') else 'no'}, foto={'sí' if datos.get('foto') else 'no'}", flush=True)
        return resultado

    def apuntar(self, autor_id, datos, hoy):
        ficha = (self.almacen.get(autor_id) or {}).get('ficha')
        # vacía también se apunta: no se relee hasta el mes. Lo que dijeron las fichas de sus libros se conserva.
        self.almacen[autor_id] = {'leido': hoy, 'v': AUTOR_V, **compacto(datos), **({'ficha': ficha} if ficha else {})}
        self.cambios += 1
        return 'leido' if datos else 'vacia'

    def tanda(self, cola, hoy):
        """TANDA páginas de autor en una vuelta. Un control o un 429/503 de Amazon para solo a los autores FRENO_S; una
        página que falla vuelve a la cola y a la tercera se deja para el siguiente arranque."""
        ids = cola[:TANDA]
        paginas = self.ligero.varias([url_autor(i) for i in ids])
        leidos = con_foto = 0
        for autor_id in ids:
            pagina = paginas.get(url_autor(autor_id))
            codigo = getattr(pagina, 'code', None)
            datos = {} if codigo == 404 else extraer(pagina) if isinstance(pagina, str) else None
            if codigo in (429, 503) or (datos or {}).get('captcha'):
                self.frenar()
                break
            if datos is None:
                self.fallos[autor_id] = self.fallos.get(autor_id, 0) + 1
                continue
            self.apuntar(autor_id, datos, hoy)
            leidos += 1
            con_foto += bool(datos.get('foto'))
        self.guardar()
        print(f'Autores: {leidos} de {len(ids)} leídos, {con_foto} con foto (quedan {len(cola) - leidos})', flush=True)
        return 'leido'

    def publicar(self, forzar=False):
        """Sube el almacén a la rama catalogo-estado si hay cambios y toca (cada hora)."""
        if forzar and self.cambios:
            self.guardar(forzar=True)
        if not self.cambios or (not forzar and time.time() - self.publicado < PUBLICAR_CADA):
            return False
        import catalogo_estado
        hoy = datetime.now(MADRID).date().isoformat()
        propio = self.almacen

        def rehacer(remoto):
            try:
                viejo = json.loads(remoto.decode('utf-8')) if remoto else {}
            except ValueError:
                viejo = {}
            return en_texto({i: compacto(r) for i, r in fusionar(viejo, propio).items()}).encode('utf-8')

        catalogo_estado.escribir(NOMBRE, rehacer(None), f'Autores de Amazon {hoy}: {len(propio)} autores', rehacer=rehacer)
        self.publicado, self.cambios = time.time(), 0
        return True


def biografias(texto):
    """{ID: biografía} del `amazon-autores.json` publicado (texto JSON o bytes); vacío si no se puede leer."""
    try:
        almacen = json.loads(texto) if texto else {}
    except ValueError:
        return {}
    return {i: r['biografia'] for i, r in (almacen or {}).items()
            if isinstance(r, dict) and isinstance(r.get('biografia'), str) and r['biografia'].strip()}


def biografias_editoriales(texto):
    """{ID: {biografia, origen, fuente_url}} de lo que las fichas de libros dijeron del autor (#editorialReviews o la
    tarjeta «Sobre el autor»). Es materia para la cola de textos (ADR 0011): se reescribe, nunca se copia tal cual."""
    try:
        almacen = json.loads(texto) if texto else {}
    except ValueError:
        return {}
    out = {}
    for i, r in (almacen or {}).items():
        f = r.get('ficha') if isinstance(r, dict) else None
        if isinstance(f, dict) and isinstance(f.get('biografia'), str) and f['biografia'].strip():
            out[i] = {k: f[k] for k in ('biografia', 'origen', 'fuente_url') if f.get(k)}
    return out


def fotos(texto):
    """{ID: URL de la foto} del `amazon-autores.json` publicado; vacío si no se puede leer."""
    try:
        almacen = json.loads(texto) if texto else {}
    except ValueError:
        return {}
    return {i: r['foto'] for i, r in (almacen or {}).items()
            if isinstance(r, dict) and isinstance(r.get('foto'), str) and r['foto'].startswith('https://')}


def sagas_por_isbn(almacen):
    """{ISBN-13: {'nombre', 'numero'[, 'total']}} con la serie que la página de autor da a cada libro (tile
    `mostPopularBook`, `bookSeriesInfo`), para ponerla en `saga_amazon` de las fichas que no la tienen (páginas de
    saga, tests/test_paginas_saga.py). El ISBN sale del ASIN del libro y de los de sus otros formatos impresos. Solo
    entra con número entero; un ISBN que dos tarjetas dan con series o números distintos se descarta."""
    vistos, dudosos = {}, set()
    for registro in (almacen or {}).values():
        filas = registro.get('libros') if isinstance(registro, dict) else None
        for fila in filas if isinstance(filas, list) else []:
            serie = (fila.get('serie') if isinstance(fila, dict) else None) or {}
            nombre, numero, total = str(serie.get('titulo') or '').strip(), serie.get('numero'), serie.get('total')
            if not nombre or type(numero) is not int or numero < 1:
                continue
            saga = {'nombre': nombre, 'numero': numero, **({'total': total} if type(total) is int and total >= numero else {})}
            for isbn in isbns_de(fila):
                previo = vistos.setdefault(isbn, saga)
                if (previo['nombre'], previo['numero']) != (nombre, numero):
                    dudosos.add(isbn)
    return {i: s for i, s in vistos.items() if i not in dudosos}


BIO_MIN, BIO_MAX = 30, 8000  # mismos topes que valida build-reading-catalogue.load_author_records
LIBROS_MAX = 60  # «todos sus libros» del catálogo que la página de autor enseña (el tile trae ~20-40)
CAMPOS_AUTOR = ('amazon_biografia', 'amazon_biografia_origen', 'amazon_libro_popular', 'amazon_libros',
                'amazon_total_libros', 'amazon_leido')


def datos_catalogo(almacen, id_por_isbn):
    """{ID de autor: campos para su ficha en data/reading-authors.json} con lo que la página de autor (y, si no hay,
    la ficha de un libro) dijo de él. Solo datos, no se pintan (ADR 0011: la biografía es material para la IA, nunca se
    copia tal cual):
    - amazon_biografia + amazon_biografia_origen ('pagina', 'editorial' o 'tarjeta'): la biografía completa;
    - amazon_libro_popular: id del catálogo del primer libro del tile `mostPopularBook` que el catálogo tiene (Amazon lo
      ordena por popularidad);
    - amazon_libros: ids del catálogo de todos sus libros que la página enseña, en ese orden;
    - amazon_total_libros: cuántos libros dice Amazon que tiene; amazon_leido: día de la lectura.
    `id_por_isbn`: {ISBN-13: id del libro publicado}."""
    out = {}
    for autor_id, reg in (almacen or {}).items():
        if not isinstance(reg, dict) or not re.fullmatch(r'[A-Z0-9]{10}', str(autor_id)):
            continue
        campos = {}
        ficha = reg.get('ficha') if isinstance(reg.get('ficha'), dict) else {}
        for bio, origen in ((reg.get('biografia'), 'pagina'), (ficha.get('biografia'), ficha.get('origen') or 'editorial')):
            bio = bio.strip() if isinstance(bio, str) else ''
            if BIO_MIN <= len(bio) <= BIO_MAX and origen in ('pagina', 'editorial', 'tarjeta'):
                campos.update(amazon_biografia=bio, amazon_biografia_origen=origen)
                break
        ids = []
        for fila in reg.get('libros') if isinstance(reg.get('libros'), list) else []:
            if not isinstance(fila, dict):
                continue
            libro_id = next((id_por_isbn[i] for i in isbns_de(fila) if i in id_por_isbn), None)
            if libro_id and libro_id not in ids:
                ids.append(libro_id)
        if ids:
            campos.update(amazon_libro_popular=ids[0], amazon_libros=ids[:LIBROS_MAX])
        if type(reg.get('total_libros')) is int and reg['total_libros'] > 0:
            campos['amazon_total_libros'] = reg['total_libros']
        if campos and re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(reg.get('leido') or '')):
            campos['amazon_leido'] = reg['leido']
        if campos:
            out[autor_id] = campos
    return out


def quitar_id_compartido(autores, libros):
    """Quita el autor de Amazon (y lo leído de su página) a los coautores de un mismo libro publicado que lo comparten.

    26/12: Amazon enlaza a veces a los tres firmantes de un libro con la página de uno (B0GVX7RQMC, B0H3SH5KX4), y salían
    con la biografía y los libros de otro. No dice de quién es, así que no se le deja a ninguno. Devuelve sus nombres."""
    por_id = {}
    for a in autores or ():
        if isinstance(a, dict) and a.get('amazon_autor_id'):
            por_id.setdefault(a['amazon_autor_id'], {})[a.get('nombre')] = a
    repetidos = {n: i for i, fichas in por_id.items() if len(fichas) > 1 for n in fichas}
    malos = set()
    for b in libros if repetidos else ():
        if b.get('estado') == 'publicado':
            ids = [repetidos[n] for n in dict.fromkeys(b.get('autores') or []) if n in repetidos]
            malos |= {i for i in ids if ids.count(i) > 1}
    quitados = []
    for i in sorted(malos):
        for nombre, a in por_id[i].items():
            for campo in ('amazon_autor_id', *CAMPOS_AUTOR):
                a.pop(campo, None)
            quitados.append(nombre)
    return quitados


def aplicar_a_autores(autores, datos):
    """Pone los campos de `datos_catalogo` en cada autor con su `amazon_autor_id`; lo que Amazon ya no da se queda como
    estaba (una lectura vacía no borra). Devuelve cuántos autores cambiaron."""
    cambiados = 0
    for a in autores or ():
        campos = (datos or {}).get(a.get('amazon_autor_id') or '') if isinstance(a, dict) else None
        if not campos:
            continue
        antes = {k: a.get(k) for k in CAMPOS_AUTOR}
        a.update(campos)
        cambiados += antes != {k: a.get(k) for k in CAMPOS_AUTOR}
    return cambiados


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    import amazon_edge
    try:
        for autor in sys.argv[1:]:
            print(json.dumps(extraer(Lector(amazon_edge.lector()).leer(url_autor(autor))), ensure_ascii=False, indent=1))
    finally:
        amazon_edge.cerrar()
