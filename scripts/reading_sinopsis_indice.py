"""Sinopsis que en realidad es el índice del libro: detector y reparador únicos (02/01/2027).

Las librerías publican a veces como descripción la tabla de contenidos: «Prólogo Introducción Capítulo 1: Conceptos
fundamentales… Capítulo 2: Dinero y emociones…». La web la pintaba como «Sinopsis de la editorial».

Solo cuenta el texto que EMPIEZA por el índice: arranca con «Índice», «Prólogo», «Introducción»… o con el capítulo 1,
el capítulo 1 llega en las primeras palabras y le siguen el 2 y el 3. Una sinopsis con su índice detrás empieza por la
sinopsis y no se toca.

Lo usan la puerta común de las sinopsis de fuera (`sinopsis_google_books.sinopsis_de`) para no aceptarla y
`reparar_en_origen` (regla `sinopsis_indice`) para quitarla de lo publicado: la ficha se queda sin sinopsis y vuelve a
la cola de lectura; no se inventa otra.
"""
from __future__ import annotations

import re

from reading_sinopsis_librero import CAMPOS_SINOPSIS

# «La mujer del porvenir Concepción Arenal Índice»: título y autor pueden ir delante de «Índice».
ARRANQUE = re.compile(
    r'\W*(?:(?:.{0,80}\s)?(?:Índice|ÍNDICE|Tabla de contenidos?)\b'
    r'|(?:Prólogo|PRÓLOGO|Prefacio|PREFACIO|Presentación|PRESENTACIÓN|Introducción|INTRODUCCIÓN|Agradecimientos)\b'
    r'|(?:Capítulo|CAPÍTULO)\s+(?:1|I)\b)', re.S)
CAPITULO = re.compile(r'\b(?:Cap[ií]tulo|CAP[IÍ]TULO)\s+(\d{1,2}|[IVX]{1,5})\b')
CAPITULO_1_ANTES_DE = 300
ROMANOS = {'I': 1, 'II': 2, 'III': 3}


def indice_de_capitulos(texto):
    """El arranque del índice si el texto es la tabla de contenidos; None si es una sinopsis."""
    if not isinstance(texto, str) or not ARRANQUE.match(texto):
        return None
    capitulos = list(CAPITULO.finditer(texto))[:3]
    numeros = [int(c[1]) if c[1].isdigit() else ROMANOS.get(c[1], 0) for c in capitulos]
    if numeros != [1, 2, 3] or capitulos[0].start() > CAPITULO_1_ANTES_DE:
        return None
    return ' '.join(texto[:60].split())


def detecta_sinopsis_indice(book):
    """Motivo si la sinopsis del libro es su índice; None si cumple."""
    if book.get('sinopsis_tipo') == 'resumen_propio':
        return None
    if trozo := indice_de_capitulos(book.get('sinopsis_completa')):
        return f'sinopsis_completa es el índice del libro: «{trozo}»'
    return None


def repara_sinopsis_indice(book, ctx=None):
    """Quita la sinopsis y su procedencia. Devuelve 1 si cambia algo."""
    if not detecta_sinopsis_indice(book):
        return 0
    for campo in CAMPOS_SINOPSIS:
        book.pop(campo, None)
    return 1
