"""Sinopsis de respaldo desde Google Books por ISBN (P1-11).

La ficha editorial sigue siendo la primera fuente (`fill_full_synopses`). Para las fichas publicadas que siguen
sin sinopsis, se pide a Google Books el volumen con ese ISBN-13 exacto y en español, y su descripción se guarda
como extracto editorial con procedencia https. Las más cercanas a hoy primero (novedades antes que fondo).

Cada ISBN sin resultado útil se vuelve a pedir pasados `reintento_dias` (2 por defecto: la misma noche ya pasa a
la fuente siguiente, así que esperar más solo deja la ficha vacía). El registro vive en el estado de la ingesta
(`sinopsis_ttl`/`sinopsis_google`, ISBN -> fecha de reintento) y se poda solo. `fallos` (ISBN -> veces sin
resultado) señala los que ninguna fuente automática da: pasan a la lista de pendientes para buscarlos a mano.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import fecha_cercana
from reading_editorial_sources import editorial_excerpt, editorial_synopsis
from reading_sinopsis_corte import unir_renglones
from reading_sinopsis_idioma import sin_cola
from reading_sinopsis_indice import indice_de_capitulos
from reading_sinopsis_librero import anuncio_de_librero

API = 'https://www.googleapis.com/books/v1/volumes'
REINTENTO_DIAS = 2
UA = 'DavidPortoReadingCatalogue/1.0 (davidportodiaz.com)'


def consulta_google(clave, timeout=18):
    """isbn -> JSON; None ante error transitorio, HTTPError 403/429 ante falta de acceso/cuota."""
    def consulta(isbn):
        params = {'q': f'isbn:{isbn}', 'maxResults': 5, 'printType': 'books'}
        if clave:
            params['key'] = clave
        req = Request(API + '?' + urlencode(params), headers={'Accept': 'application/json', 'User-Agent': UA})
        try:
            with urlopen(req, timeout=timeout) as resp:  # skipcq: BAN-B310 - URL fija https (API)
                return json.load(resp)
        except HTTPError as exc:
            if exc.code in (403, 429):
                raise  # Acceso/cuota de la fuente: detenerla, no solo saltar este ISBN.
            return None
        except (OSError, ValueError):
            return None
    return consulta


def volumen_del_isbn(respuesta, isbn):
    """El primer volumen en español cuyo ISBN-13 coincide exactamente (nunca otro libro del mismo autor)."""
    for item in (respuesta or {}).get('items') or []:
        info = item.get('volumeInfo') or {}
        ids = {i.get('identifier') for i in info.get('industryIdentifiers') or [] if i.get('type') == 'ISBN_13'}
        if isbn in ids and info.get('language') == 'es' and item.get('id'):
            return item['id'], info.get('description') or ''
    return None


def sinopsis_de(texto):
    """(breve, completa) válidas para el builder, o None; mismos limpiadores que la ficha editorial."""
    texto = sin_cola(texto)  # «…una verdadera joya.» + aviso legal en inglés del facsímil
    completa = editorial_synopsis(texto) if texto else ''
    completa = completa if isinstance(completa, str) else '\n\n'.join(completa or [])
    completa = unir_renglones(completa)
    # Se miran también ya limpias: con «<p>» delante el arranque no se reconoce y la cuarentena la quitaría después.
    if any(anuncio_de_librero(t) or indice_de_capitulos(t) for t in (texto, completa)):
        return None  # «Barcelona. 24 cm. […] segunda mano» (vendedor) o «Prólogo Introducción Capítulo 1: …» (índice)
    if not 60 <= len(completa) <= 4500:
        return None
    breve = editorial_excerpt(texto)
    if not 30 <= len(breve) <= 700:
        return None
    return breve, completa


def cercania(book, hoy):
    """Fechas cercanas primero (scripts/fecha_cercana.py): la misma regla que las altas."""
    return fecha_cercana.de_libro(book, hoy)


def de_google(respuesta, isbn):
    hallado = volumen_del_isbn(respuesta, isbn)
    return (f'https://books.google.com/books?id={hallado[0]}', hallado[1]) if hallado else None


def sin_sinopsis(book):
    """Publicada, sin sinopsis propia ni extraída y con un ISBN-13 que se pueda pedir."""
    return (book.get('estado') == 'publicado' and not book.get('sinopsis_breve') and not book.get('sinopsis_completa')
            and book.get('sinopsis_tipo') != 'resumen_propio' and bool(re.fullmatch(r'97[89]\d{10}', book.get('isbn13') or '')))


def candidatos(catalogo, intentos, hoy):
    """Fichas a pedir hoy, las de fecha más cercana primero; poda de `intentos` los reintentos ya vencidos."""
    hoy_iso = hoy.isoformat()
    for isbn in [i for i, hasta in intentos.items() if hasta <= hoy_iso]:
        del intentos[isbn]
    return sorted((b for b in catalogo['libros'] if sin_sinopsis(b) and b['isbn13'] not in intentos),
                  key=lambda b: (cercania(b, hoy), b['isbn13']))


def _textos(extraer, respuesta, isbn):
    """(url, (breve, completa)) o None; una ficha rara no tumba el lote: ese libro, a reintentar."""
    try:
        hallado = extraer(respuesta, isbn)
        textos = sinopsis_de(hallado[1]) if hallado else None
    except Exception:  # noqa: BLE001  # skipcq: PYL-W0703 - una ficha rara no tumba el lote
        return None
    return (hallado[0], textos) if textos else None


def rellenar(catalogo, consulta, intentos, hoy, max_libros=120, extraer=de_google, reintento_dias=REINTENTO_DIAS,
             fallos=None, parar=lambda: False):
    """Pone sinopsis a las fichas publicadas que no tienen; devuelve cuántas. `intentos` se modifica en sitio.

    `consulta(isbn)` devuelve None ante un error transitorio del ISBN (se sigue sin marcar). Un HTTP 403/429
    detiene la fuente; `parar()` detiene por plazo sin nuevas peticiones. `extraer(respuesta, isbn)` da
    (url de procedencia, texto) solo si la respuesta es de ese ISBN exacto.
    """
    fallos = {} if fallos is None else fallos
    puestas = 0
    for book in candidatos(catalogo, intentos, hoy)[:max_libros]:
        if parar():
            break
        isbn = book['isbn13']
        try:
            respuesta = consulta(isbn)
        except HTTPError as exc:
            if exc.code in (403, 429):
                break
            continue
        except OSError:
            continue
        if respuesta is None:
            continue  # Un ISBN defectuoso no bloquea la cola ni cuenta como ausencia de sinopsis.
        hallado = _textos(extraer, respuesta, isbn)
        if not hallado:
            intentos[isbn] = (hoy + timedelta(days=reintento_dias)).isoformat()
            fallos[isbn] = fallos.get(isbn, 0) + 1
            continue
        book['sinopsis_fuente_url'], (book['sinopsis_breve'], book['sinopsis_completa']) = hallado
        book['sinopsis_tipo'] = 'extracto_editorial'
        fallos.pop(isbn, None)
        puestas += 1
    return puestas


PLAZO_MANUAL = 20  # días sin sinopsis antes de pasar a mano o a GPT (el compromiso es que ninguna llegue a 30)
VENCIDA = 30


def vacio(book):
    """Publicada con ISBN y sin ninguna sinopsis (ni propia ni extraída)."""
    return (book.get('estado') == 'publicado' and bool(book.get('isbn13')) and not book.get('sinopsis_breve')
            and not book.get('sinopsis_completa') and book.get('sinopsis_tipo') != 'resumen_propio')


def podar(registro, vigentes):
    """Quita del registro los ISBN que ya no están en `vigentes`."""
    for isbn in [i for i in registro if i not in vigentes]:
        del registro[isbn]


def pendientes(catalogo, fallos, minimo=2, desde=None, hoy=None, plazo=PLAZO_MANUAL):
    """ISBN publicados sin sinopsis a buscar a mano (o con GPT): los que Google ya falló `minimo` veces y, con
    `desde` (ISBN -> primer día visto sin sinopsis, se anota aquí), los que llevan `plazo` días o más, aunque las
    fuentes automáticas sigan intentándolo. Los más antiguos primero. Poda `fallos` y `desde` de los que ya tienen
    sinopsis o dejaron de estar publicados."""
    vacios = {b['isbn13'] for b in catalogo['libros'] if vacio(b)}
    podar(fallos, vacios)
    lista = {i for i, n in fallos.items() if n >= minimo}
    if desde is not None:
        podar(desde, vacios)
        if hoy is not None:
            for isbn in vacios:
                desde.setdefault(isbn, hoy.isoformat())
            lista |= {i for i in vacios if dias_sin(desde, i, hoy) >= plazo}
    return sorted(lista, key=lambda i: (-dias_sin(desde or {}, i, hoy), i))


def dias_sin(desde, isbn, hoy):
    """Días que lleva el ISBN sin sinopsis según `desde` (0 si no consta o la fecha no se lee)."""
    try:
        return (hoy - date.fromisoformat(desde[isbn])).days
    except (KeyError, TypeError, ValueError):
        return 0


def vencidas(desde, hoy, limite=VENCIDA):
    """Cuántos ISBN llevan `limite` días o más sin sinopsis (debe ser 0: lo vigila el informe de cada carga)."""
    return sum(dias_sin(desde, i, hoy) >= limite for i in desde)
