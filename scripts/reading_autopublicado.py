"""Autopublicados (KDP, Lulu, autor-editor): detector único y campo derivado `autopublicado`.

Desde que el catálogo entra por los listados de Amazon (#2686) llegan ediciones sin editorial que las respalde:
«Independently Published» (KDP), Lulu, CreateSpace, servicios de autoedición de pago (Círculo Rojo, Letrame…), ISBN
de autor-editor de la Agencia española (978-84-09) o el propio autor como sello. No se retiran: el campo
`autopublicado: true` lo calcula cada carga (reading_quarantine.repair_autopublicado, sobre todo el catálogo). Solo
tienen página los de portada_provisional.en_la_web, y en ella su editorial se lee «Autopublicado», sin ficha de sello.

Medido el 23/12/2026 sobre 28.156 publicados: 1.466 con sello de plataforma, 794 con ISBN 978-84-09, 679 con el
autor como sello (ver .ci/kdp-idiomas-2026-12-23.md).

Un solo sitio para las listas: reading_intake_pipeline (SELLOS_DE_PAGO, rechazo de fichas editoriales) y
reading_ttl_source (ISBN_AUTOR_EDITOR, barrido de todostuslibros) las importan de aquí.
"""
from __future__ import annotations

import re

from reading_intake_core import _UNKNOWN_PUBLISHERS, normalize_text

CAMPO = 'autopublicado'
# Sellos de autoedición de pago: la ficha no la respalda una editorial (rechazo de altas por fichas editoriales).
SELLOS_DE_PAGO = ('letrame', 'universo de letras', 'circulo rojo', 'caligrama', 'bubok', 'tregolam')
# Plataformas de autopublicación (texto normalizado, por palabras completas): las que aparecen en el catálogo.
PLATAFORMAS = SELLOS_DE_PAGO + (
    'independently published', 'createspace', 'kdp', 'kindle direct publishing', 'self publisher', 'self published',
    'autoeditado', 'autoedicion', 'autopublicado', 'autopublicacion', 'lulu', 'lulu com', 'palibrio', 'xlibris',
    'authorhouse', 'trafford publishing', 'blurb',
    # 24/12: seguían en la web con ficha de editorial (53 de BoD, 46 de ExLibric, 40 de Autografía, 22 de Punto Rojo…).
    'books on demand', 'bod', 'punto rojo', 'exlibric', 'libros indie', 'editorial autografia', 'draft2digital',
    'selfpublishing', 'kindle direct',
    # 26/12: plataformas que faltaban y sellos que fabrican en serie (Lucid Page Media: 71 libros de 71 autores en dos
    # meses; Tiptop: «El libro no oficial del váter para fans de…», uno por grupo de música).
    'publishdrive', 'bookmundo', 'lucid page media', 'tiptop', 'luprion', 'edumaterial',
    # 27/12: su propia ficha de sello, investigada en internet, dice que se dedican a la autoedición (Letra Minúscula tenía 194
    # libros a la vista). Las que combinan edición propia y servicios (NPQ, Cuatro Hojas, Ediquid) no entran.
    'editorial letra minuscula', 'editorial musa', 'mascaron de proa', 'uno editorial', 'esstudio ediciones', 'authors crib',
    'libros para el infinito', 'editorial autores de argentina', 'circulo lector', 'punto didot', 'liber factory',
    'editorial portable', 'editorial anafora', 'rubric', 'imprimelibros', 'servicios de escritura jphc',
    'galaxia literaria', 'coleccion dorada',
    # 27/12: servicios de autoedición de pago que entraron con las 5.927 altas (Pax1 LLP era la primera tarjeta del catálogo).
    'pax1', 'ibukku', 'grupo igneo', 'writers branding', 'citiofbooks', 'studio of books', 'milton hugo', 'balboa press',
    'epubli', 'tredition', 'iuniverse', 'westbow press', 'outskirts press', 'gatekeeper press', 'donbuk')
# 978-84-09: la Agencia del ISBN lo asigna a autores-editores (autoedición), sin sello que respalde la ficha.
ISBN_AUTOR_EDITOR = ('9788409',)
# Bloques de ISBN que reparte una plataforma: el autor escribe el sello que quiere («Jack Press», «Woods Press»), pero el
# número es de la plataforma. Medido el 27/12 en 35.365 libros: 978-0-557 (Lulu), 96 y ninguno de una editorial;
# 979-8-23, 130 repartidos entre decenas de sellos de una sola persona.
ISBN_PLATAFORMA = ('9780557', '979823')
# Un sello con nombre de empresa no es el autor firmando como editor («Susaeta Ediciones», «RBA Coleccionables»).
_EMPRESA = re.compile(r'\b(editorial|editoriales|ediciones|edicions|edicion|edition|editions|editores|editora|press|'
                      r'publishing|publishers|publications|books|libros|libretas|coleccionables|grupo|group|sl|sa|'
                      r'inc|llc|ltd)\b')
_PLATAFORMA = re.compile(r'\b(' + '|'.join(re.escape(p) for p in sorted(PLATAFORMAS, key=len, reverse=True)) + r')\b')
# Editoriales de verdad con un ISBN 978-84-09 o que firman como autor («Guía Macarfi», «D&D Ravenloft», 01/01/2027).
EDITORIALES_RECONOCIDAS = frozenset({'rba libros', 'harpercollins uk ltd', 'wizards of the coast', 'casa nazarena de publicaciones'})
# Lo que se lee como editorial en la web (David, 01/01/2027). El dato guardado conserva el sello real.
ROTULO = 'Autopublicado'
_ASIN_KDP = re.compile(r'B0[A-Z0-9]{8}\Z')


def motivo(book) -> str | None:
    """Por qué la edición es autopublicada; None si tiene editorial que la respalde (o no hay datos para decirlo)."""
    if not isinstance(book, dict):
        return None
    editorial = normalize_text(book.get('editorial') or '') if isinstance(book.get('editorial'), str) else ''
    if editorial in EDITORIALES_RECONOCIDAS:
        return None
    isbn = str(book.get('isbn13') or '')
    if not isbn and _ASIN_KDP.match(str(book.get('asin') or '')):
        return 'ASIN de Kindle sin ISBN'
    if editorial and (editorial in _UNKNOWN_PUBLISHERS or _PLATAFORMA.search(editorial)):
        return f"plataforma de autopublicación: {book['editorial']}"
    if isbn.startswith(ISBN_AUTOR_EDITOR):
        return 'ISBN de autor-editor (978-84-09)'
    if isbn.startswith(ISBN_PLATAFORMA):
        return f'ISBN de una plataforma de autopublicación ({isbn[:7]})'
    sello = book.get('editorial_catalogo_slug') or book.get('editorial_slug')
    if editorial and not sello and len(editorial.split()) >= 2 and not _EMPRESA.search(editorial):
        autores = book.get('autores') if isinstance(book.get('autores'), list) else []
        if any(isinstance(a, str) and normalize_text(a) == editorial for a in autores):
            return 'el autor figura como editorial'
    return None


def marca(book) -> bool:
    """Pone o quita `autopublicado: true` según el detector. Devuelve True si cambió el libro."""
    if not isinstance(book, dict):
        return False
    if motivo(book):
        if book.get(CAMPO) is True:
            return False
        book[CAMPO] = True
        return True
    return book.pop(CAMPO, None) is not None


def sin_sello(book) -> bool:
    """¿Se presenta como «Autopublicado», sin ficha de editorial? Marcado y con motivo: la marca sola puede ser vieja."""
    return isinstance(book, dict) and book.get(CAMPO) is True and motivo(book) is not None


def slug_ficha_editorial(book) -> str:
    """Slug de la ficha de sello a la que enlaza el libro, o '' si no enlaza a ninguna (autopublicado o sin sello).

    Regla única del constructor y de los contratos que comprueban el enlace (02/01: #3741 publicó los autopublicados,
    el constructor ya no les ponía enlace y el contrato de paridad lo seguía exigiendo con su propia copia de la regla)."""
    if not isinstance(book, dict) or sin_sello(book):
        return ''
    return book.get('editorial_catalogo_slug') or book.get('editorial_slug') or ''


def editorial_visible(book) -> str:
    """La editorial que se lee en la web y en los canales."""
    return ROTULO if sin_sello(book) else str(book.get('editorial') or '')


def rotular(books):
    """Solo al pintar: cambia la editorial por el rótulo y quita el enlace a su ficha. Nunca antes de guardar el catálogo."""
    for book in books:
        if sin_sello(book):
            book['editorial'] = ROTULO
            book.pop('editorial_slug', None)
            book.pop('editorial_catalogo_slug', None)
    return books
