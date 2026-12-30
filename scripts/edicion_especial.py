"""Detector único de ediciones especiales (David, 23/12): banda «Edición especial» de la portada, filtro
«Ediciones especiales» del catálogo y categoría derivada `edicion-especial` de la taxonomía.

Señales, de más a menos fiable (medido sobre los 28.274 libros del 23/12):
- Título (sale de Amazon): «Edición ilustrada/coleccionista/limitada/especial/aniversario…», «Edición numerada»,
  «cantos tintados/pintados/decorados», «(60.º aniversario de Alfaguara)», «Deluxe/Limited/Collector's Edition».
- Sinopsis de la editorial, solo cuando habla de ESTA edición: «en una edición de lujo», «esta edición limitada»,
  «volumen de coleccionista», «con cantos tintados». «Llega la edición especial…» o «el coche de lujo» no cuentan,
  ni el resumen propio (no es de la editorial).
El campo `edicion` («Tapa dura · Planeta») y `formato_edicion` (tapa blanda/dura) no distinguen nada: no se usan.

`etiqueta(libro)` devuelve el texto de la banda ('' si no es edición especial); `es_especial(libro)` es su booleano.
"""
from __future__ import annotations

import functools
import re

ESPECIAL = 'Edición especial'
ETIQUETAS = {'ilustrada': 'Edición ilustrada', 'coleccionista': 'Edición coleccionista', 'limitada': 'Edición limitada'}

# Marca de edición en el título («Orgullo y prejuicio. Edición ilustrada»); «La edición de textos» no.
# El comparador de ediciones usa el grupo 1 («Edición conmemorativa»): no cambiar los grupos.
TITULO_EDICION = re.compile(r'\bedici[oó]n\b[^.:()\[\]]{0,30}?\b(especial|ilustrada|coleccionista|limitada|aniversario|'
                            r'conmemorativa|deluxe|de lujo)\b', re.I)
_CANTOS = r'\bcantos?\s+(?:tintad|pintad|decorad|coloread|rociad|dorad|ilustrad|impres)[oa]s?\b'
_TITULO_EXTRA = (
    (re.compile(_CANTOS, re.I), ESPECIAL),
    (re.compile(r'\bedici[oó]n\s+numerada\b', re.I), 'limitada'),
    (re.compile(r'\b(?:limited)\s+edition\b', re.I), 'limitada'),
    (re.compile(r"\bcollector'?s?\s+edition\b", re.I), 'coleccionista'),
    (re.compile(r'\billustrated\s+edition\b', re.I), 'ilustrada'),
    (re.compile(r'\b(?:deluxe|special|anniversary)\s+edition\b', re.I), ESPECIAL),
    # Aniversario como nota entre paréntesis o corchetes: «Rosa candida (60.º aniversario de Alfaguara)».
    # «Prince & Purple Rain. 40 Aniversario» es un libro SOBRE un aniversario: no cuenta.
    (re.compile(r'[(\[]\s*(?:edici[oó]n\s+)?(?:del?\s+)?(?:\d+\s*\.?\s*[ºo°]?|[XVLC]+)\s+aniversario\b', re.I), ESPECIAL),
    (re.compile(r'\b(?:en|con)\s+estuche\b', re.I), ESPECIAL),
)
# En la sinopsis solo cuenta si se refiere a esta edición: artículo o demostrativo delante («en una edición de lujo»,
# «esta edición del XXV aniversario», «una exquisita edición ilustrada»).
_SINOPSIS = (
    re.compile(_CANTOS, re.I),
    re.compile(r'\b(?:esta|una|en|nueva|primera)\s+(?:[a-záéíóúñ]+\s+)?edici[oó]n\s+(?:especial|limitada|numerada|'
               r'ilustrada|conmemorativa|deluxe|de\s+lujo|(?:de\s+)?coleccionista|aniversario|'
               r'(?:del?\s+)?(?:\d+\s*\.?\s*[ºo°]?|[XVLC]+)\s+aniversario)\b', re.I),
    re.compile(r'\b(?:libro|volumen|tomo|edici[oó]n)\s+de\s+coleccionista\b', re.I),
)
_TIPO_SINOPSIS = re.compile(r'\b(ilustrada|coleccionista|limitada|numerada)\b', re.I)


def _etiqueta_de(palabra: str) -> str:
    palabra = palabra.lower()
    return ETIQUETAS.get('limitada' if palabra == 'numerada' else palabra, ESPECIAL)


@functools.lru_cache(maxsize=1 << 17)  # 1,1 millones de llamadas por construcción para 28.000 libros
def marca_titulo(titulo: str) -> str:
    """Texto de la banda que pide el título solo ('' si no es edición especial)."""
    titulo = titulo or ''
    m = TITULO_EDICION.search(titulo)
    if m:
        return _etiqueta_de(m.group(1))
    for patron, tipo in _TITULO_EXTRA:
        if patron.search(titulo):
            return _etiqueta_de(tipo)
    return ''


_NOTA_ENTRE_PARENTESIS = re.compile(r'\s*[(\[][^()\[\]]*[)\]]')
_NOTA_SUELTA = re.compile(
    r'[\s\-–—:.,|]+(?:(?:una|en)\s+)?(?:'
    r'edici[oó]n\s+(?:[a-záéíóúñ]+\s+)?(?:especial|limitada|coleccionista|ilustrada|conmemorativa|deluxe|de\s+lujo|numerada|'
    r'con\s+cantos|(?:del?\s+)?\d+\s*\.?\s*[ºo°]?\s+aniversario)\b'
    r'|(?:con\s+)?cantos?\s+(?:tintad|pintad|decorad)[oa]s?\b|(?:limited|special|deluxe|collector\'?s?)\s+edition\b)'
    r'(?![^:]*(?:\bvol|\btomo|\bn[ºo°]|\d))[^:]*', re.I)


def sin_nota_edicion(titulo: str) -> str:
    """El nombre de la obra, sin la nota de su edición: «El día de la Trilla (Empíreo) Edición limitada con cantos
    tintados» → «El día de la Trilla (Empíreo)». Conserva subtítulo, serie y número de tomo; sin nota, el mismo título."""
    if not marca_titulo(titulo):
        return titulo
    corto = _NOTA_ENTRE_PARENTESIS.sub(lambda m: '' if marca_titulo(m.group()) else m.group(), titulo)
    corto = _NOTA_SUELTA.sub('', corto).strip(' -–—:.,|')
    return corto if len(corto) > 2 else titulo


@functools.lru_cache(maxsize=1 << 17)
def marca_sinopsis(texto: str) -> str:
    """Texto de la banda que pide la sinopsis de la editorial ('' si no habla de una edición especial)."""
    for patron in _SINOPSIS:
        m = patron.search(texto or '')
        if m:
            tipo = _TIPO_SINOPSIS.search(m.group(0))
            return _etiqueta_de(tipo.group(1)) if tipo else ESPECIAL
    return ''


def etiqueta(libro: dict) -> str:
    """Banda de la portada: primero el título; si no dice nada, la sinopsis de la editorial."""
    marca = marca_titulo(libro.get('titulo') or '')
    if marca:
        return marca
    # El resumen propio (sinopsis_tipo='resumen_propio') no es de la editorial: no prueba nada de la edición.
    campos = ('sinopsis_breve',) + (() if libro.get('sinopsis_tipo') == 'resumen_propio' else ('sinopsis_completa',))
    for campo in campos:
        marca = marca_sinopsis(libro.get(campo) or '')
        if marca:
            return marca
    return ''


def es_especial(libro: dict) -> bool:
    return bool(etiqueta(libro))
