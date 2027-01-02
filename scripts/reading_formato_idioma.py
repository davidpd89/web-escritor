#!/usr/bin/env python3
"""Un formato de compra lleva a la edición en la lengua de la ficha, no a una traducción.

El selector «Idioma» de Amazon da `otros_idiomas` ([{idioma, asin}]) y su selector de formatos da `formatos_compra`; a
veces el mismo ASIN sale en los dos: el botón «Kindle» de una ficha en castellano abría el Kindle en inglés (02/01/2027:
243 formatos). Manda la lengua, salvo cuando la lengua es lo que Amazon tiene mal, que lo dice el propio ASIN:

- es el ISBN de la ficha (en castellano por definición del catálogo): no es una traducción de sí misma;
- es un formato de la ficha con ISBN de España o Hispanoamérica y la lengua que se le da no es catalán, gallego ni
  euskera: la «Rebeca» francesa con ISBN 84 es la castellana. Si solo sale en el selector de idioma se respeta: Cuento
  de Luz, Nubeocho o Kalandraka publican en inglés o italiano con ISBN español (medido: unas 410 entradas).

En esos casos se quita la entrada de `otros_idiomas` y se conserva el formato. Lo usan la entrada de datos
(reparar_en_origen.REGLAS), la publicación de Amazon (reading-amazon-audit.apply) y el contrato
tests/test_formato_en_otra_lengua_smoke.py.
"""
from reading_amazon_market import asin_from_url, drop_foreign_asins, isbn10
from reading_sinopsis_idioma import ISBN_HISPANOS

PENINSULARES = ('ca', 'gl', 'eu')


def _entradas(book):
    lista = book.get('otros_idiomas')
    return [x for x in lista if isinstance(x, dict)] if isinstance(lista, list) else []


def _asins_de_compra(book):
    return {asin_from_url(o.get('url')) for o in book.get('formatos_compra') or []}


def creible(book, entrada):
    """False si el ASIN de la entrada desmiente la lengua que Amazon le da."""
    asin = str(entrada.get('asin') or '')
    if asin == isbn10(book.get('isbn13')):
        return False
    if entrada.get('idioma') in PENINSULARES or asin not in _asins_de_compra(book):
        return True
    return not (asin[:9].isdigit() and f'978{asin}'.startswith(ISBN_HISPANOS))


def idiomas_creibles(book, entradas):
    return [x for x in entradas or [] if creible(book, x)]


def _formatos_ajenos(book):
    propia = book.get('idioma') or 'es'
    otros = {x['asin'] for x in idiomas_creibles(book, _entradas(book)) if x.get('idioma') != propia and isinstance(x.get('asin'), str)}
    return sorted(otros & _asins_de_compra(book))


def detecta_formato_en_otra_lengua(book):
    if any(not creible(book, x) for x in _entradas(book)):
        return 'otros_idiomas da por traducción una edición en castellano'
    ajenos = _formatos_ajenos(book)
    return f'formato de compra de una edición en otra lengua ({", ".join(ajenos)})' if ajenos else None


def repara_formato_en_otra_lengua(book):
    """Devuelve cuántas cosas ha quitado (entradas de lengua y formatos)."""
    antes = _entradas(book)
    buenas = idiomas_creibles(book, antes)
    if len(buenas) < len(antes):
        if buenas:
            book['otros_idiomas'] = buenas
        else:
            book.pop('otros_idiomas')
    quitados = drop_foreign_asins(book, [{'asin': a, 'libro_id': book['id']} for a in _formatos_ajenos(book)])
    return len(antes) - len(buenas) + len(quitados)
