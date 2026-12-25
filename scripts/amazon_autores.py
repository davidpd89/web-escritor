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
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from amazon_listados import _escribir, _leer, isbn_de_asin  # noqa: E402

LOCAL = ROOT / '.local/amazon-autores'
SALIDA = LOCAL / 'autores.json'
NOMBRE = 'amazon-autores.json'  # en la rama catalogo-estado (scripts/catalogo_estado.py, AJENOS)
AUTORES = 'data/reading-authors.json'
REVISAR_DIAS = 30  # mantenimiento: cada autor se vuelve a leer al mes (precios, opiniones, libros nuevos)
PUBLICAR_CADA = 3600
MADRID = ZoneInfo('Europe/Madrid')
CAPTCHA = re.compile(r'validateCaptcha|id="captchacharacters"')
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


def extraer(html):
    """Lo que la página de autor trae en su HTML. {'captcha': True} si Amazon pide captcha; {} si no es página de autor."""
    if CAPTCHA.search(html or ''):
        return {'captcha': True}
    out = {}
    for bio in _bloques(html, '"biography":'):
        if isinstance(bio, list) and any(isinstance(x, str) and x.strip() for x in bio):
            out['biografia'] = '\n\n'.join(unescape(x).strip() for x in bio if isinstance(x, str) and x.strip())
            break
    if (m := OG_IMAGE.search(html)) and 'amzn-author-media' in m.group(1):
        out['foto'] = m.group(1)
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
    if libros:
        out['libros'] = list(libros.values())
    for total in _bloques(html, '"totalResultCount":'):
        if isinstance(total, int):
            out['total_libros'] = total
            break
    return out


def pendientes(ids, almacen, hoy, revisar_dias=REVISAR_DIAS):
    """IDs por leer hoy: primero los nunca leídos (en el orden dado), luego los más antiguos ya vencidos."""
    corte = (date.fromisoformat(hoy) - timedelta(days=revisar_dias)).isoformat()
    nuevos = [i for i in ids if not (almacen.get(i) or {}).get('leido')]  # solo visto en una ficha = sin leer
    vencidos = sorted((i for i in ids if (almacen.get(i) or {}).get('leido') and almacen[i]['leido'] <= corte),
                      key=lambda i: almacen[i].get('leido') or '')
    return nuevos + vencidos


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

    def __init__(self, lector, pausa=(1.5, 4.0)):
        self.lector = lector  # amazon_edge.Lector (o un doble en los tests): cargar(url), mirar() y evaluar(js)
        self.pausa = pausa
        self.primero = []  # autores de los libros por publicar (amazon_fichas_completas): su ficha se hace con la página ya leída
        self.ids = []  # los pone el bucle desde data/reading-authors.json de origin/main
        self.almacen = _leer(SALIDA, {})
        self.publicado = time.time()
        self.cambios = 0

    def cola(self):
        """Los ID de los autores de los libros por publicar, los del catálogo y, detrás, los que las fichas descubrieron."""
        return list(dict.fromkeys([*self.primero, *self.ids, *self.almacen]))

    def primero_los_de(self, records, hoy):
        """Autores de libros aún sin publicar: al almacén y al principio de la cola."""
        self.de_fichas(records, hoy)
        ids = [a.get('id') for r in records for a in r['ficha'].get('autores_amazon') or [] if a.get('id') in self.almacen]
        self.primero = list(dict.fromkeys([*self.primero, *ids]))

    def pendiente(self, hoy):
        return bool(pendientes(self.cola(), self.almacen, hoy))

    def de_ficha(self, record, hoy):
        """Autores de la ficha de un libro recién auditado (reading-amazon-audit): al almacén y a la cola."""
        ficha = record.get('ficha') or {}
        if not ficha.get('autores_amazon') or not record.get('asin'):
            return []
        nuevos = de_ficha(self.almacen, ficha['autores_amazon'], f"https://www.amazon.es/dp/{record['asin']}", hoy)
        self.cambios += 1
        _escribir(SALIDA, self.almacen)
        return nuevos

    def de_fichas(self, records, hoy):
        """Como `de_ficha` con varias a la vez: el almacén (15 MB) se escribe una sola vez."""
        con_autor = [r for r in records if r.get('asin') and (r.get('ficha') or {}).get('autores_amazon')]
        nuevos = [n for r in con_autor for n in
                  de_ficha(self.almacen, r['ficha']['autores_amazon'], f"https://www.amazon.es/dp/{r['asin']}", hoy)]
        if con_autor:
            self.cambios += len(con_autor)
            _escribir(SALIDA, self.almacen)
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
        cola = pendientes(self.cola(), self.almacen, hoy)
        if not cola:
            return None
        autor_id = cola[0]
        datos = extraer(self.leer(url_autor(autor_id)))
        if datos.get('captcha'):
            print(f'Autor {autor_id}: captcha', flush=True)
            return 'captcha'
        resultado = 'leido' if datos else 'vacia'
        ficha = (self.almacen.get(autor_id) or {}).get('ficha')
        # vacía también se apunta: no se relee hasta el mes. Lo que dijeron las fichas de sus libros se conserva.
        self.almacen[autor_id] = {'leido': hoy, **datos, **({'ficha': ficha} if ficha else {})}
        self.cambios += 1
        _escribir(SALIDA, self.almacen)
        print(f"Autor {autor_id}: {resultado}, {len(datos.get('libros') or [])} libros, "
              f"bio={'sí' if datos.get('biografia') else 'no'}, foto={'sí' if datos.get('foto') else 'no'}", flush=True)
        return resultado

    def publicar(self, forzar=False):
        """Sube el almacén a la rama catalogo-estado si hay cambios y toca (cada hora)."""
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
            return (json.dumps(fusionar(viejo, propio), ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8')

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
            formatos = fila.get('formatos')
            isbns = {fila.get('isbn13')} | {isbn_de_asin(a) for a in (formatos.values() if isinstance(formatos, dict) else ()) if isinstance(a, str)}
            for isbn in isbns - {None, ''}:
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
            formatos = fila.get('formatos') if isinstance(fila.get('formatos'), dict) else {}
            isbns = [fila.get('isbn13'), *(isbn_de_asin(a) for a in formatos.values() if isinstance(a, str))]
            libro_id = next((id_por_isbn[i] for i in isbns if i and i in id_por_isbn), None)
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
