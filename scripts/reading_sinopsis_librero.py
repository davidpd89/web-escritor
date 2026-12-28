"""Sinopsis que en realidad es el anuncio de un librero de segunda mano: detector y reparador únicos (26/12/2026).

Amazon sirve a veces como descripción del libro la ficha que escribe la librería que lo vende usado: «Barcelona. 24 cm.
462 p. Encuadernación en tapa dura de editorial con sobrecubierta ilustrada. […] Este libro es de segunda mano y tiene
o puede tener marcas y señales de su anterior propietario». La web la pintaba como «Sinopsis de la editorial» en 12
fichas («Textos recobrados 1919-1929», «La familia de Pascual Duarte», «Tan poca vida»…; ver
.ci/porto-datos-web-2026-12-26.md).

Solo cuenta lo que escribe el vendedor: la ficha de catálogo que empieza por «Ciudad. NN cm. NNN p.», la
encuadernación «de editorial» y el aviso de ejemplar usado. Una novela cuyo argumento dice «de segunda mano» (una
tienda, un coche, una librería), la colección «Ex Libris» o el asesino que marca «EXLIBRIS» no se tocan.

Lo usan la puerta común de las sinopsis de fuera (`sinopsis_google_books.sinopsis_de`: ficha de Amazon, Google Books,
almacén) para no aceptarla y `reparar_en_origen` (regla `sinopsis_de_librero`) para quitarla de lo ya publicado: la
ficha se queda sin sinopsis y vuelve a la cola de lectura; la sinopsis no se inventa.
"""
from __future__ import annotations

import re

CAMPOS_SINOPSIS = ('sinopsis_completa', 'sinopsis_breve', 'sinopsis_fuente_url', 'sinopsis_tipo')
_CIUDAD = r'[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü]+(?: [A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü]+){0,2}'
ANUNCIO = (
    # Ficha de catálogo del librero al empezar: «Barcelona. 24 cm. 462 p.», «Buenos Aires. 25 cm. 126 páginas».
    re.compile(r'^\s*' + _CIUDAD + r'\.\s+\d{1,2}\s?cm\.\s+\d+\s?(?:p|pp|págs?|páginas)\b'),
    re.compile(r'\bEncuadernación en tapa (?:dura|blanda) de editorial\b', re.I),
    re.compile(r'\bEste libro es de segunda mano\b', re.I),
    re.compile(r'\bTodos nuestros libros son de segunda mano\b', re.I),
    re.compile(r'\bseñales de su anterior propietario\b', re.I),
    re.compile(r'\bFirma (?:del? )?anterior propietario\b', re.I),
    # 28/12, «Cazadores de microbios»: «Disponemos de toda la colección. Con fotos. El servicio contra reembolso tiene un
    # coste adicional de 3 euros». Condiciones de venta: 0 casos en las 45.601 fichas publicadas ese día.
    re.compile(r'\b(?:env[ií]os?|servicio|pagos?) (?:a )?contra ?reembolso\b', re.I),
    re.compile(r'\bDisponemos de toda la colección\b', re.I),
    re.compile(r'\bcoste adicional de \d+(?:[.,]\d+)?\s?(?:€|euros?\b)', re.I),
)


def anuncio_de_librero(texto):
    """El trozo que delata el anuncio del vendedor, o None si el texto no lo es."""
    if not isinstance(texto, str):
        return None
    for patron in ANUNCIO:
        if m := patron.search(texto):
            return m.group(0).strip()
    return None


def detecta_sinopsis_de_librero(book):
    """Motivo si la sinopsis del libro es el anuncio de un librero de segunda mano; None si cumple."""
    if book.get('sinopsis_tipo') == 'resumen_propio':
        return None
    for campo in ('sinopsis_completa', 'sinopsis_breve'):
        if trozo := anuncio_de_librero(book.get(campo)):
            return f'{campo} es el anuncio de un librero de segunda mano: «{trozo[:60]}»'
    return None


def repara_sinopsis_de_librero(book, ctx=None):
    """Quita la sinopsis y su procedencia: la ficha sale sin ella y la relee la cola. Devuelve 1 si cambia algo."""
    if not detecta_sinopsis_de_librero(book):
        return 0
    for campo in CAMPOS_SINOPSIS:
        book.pop(campo, None)
    return 1
