"""Sellos que aparecen en las fichas oficiales pero no en el directorio de editoriales.

El directorio (data/editoriales.json) trata de recepción de manuscritos; un sello como Debate
o Taurus puede publicar libros sin estar ahí. Estos sellos se registran aparte, con su fuente,
en data/reading-publishers.json y tienen su propia ficha dentro de «Libros recomendados».
Sin modelos ni costes; el nombre sale de la ficha oficial del libro.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from reading_intake_core import normalize_text
from reading_titles import fix_mojibake

SMALL_WORDS = {'de', 'del', 'la', 'las', 'el', 'los', 'y', 'e', 'en', 'para', 'a', 'i'}
GROUPS = {'www.penguinlibros.com': 'Penguin Random House Grupo Editorial', 'www.planetadelibros.com': 'Grupo Planeta'}
# Fuentes que no son de una editorial: el grupo lo da la propia ficha (datos del fabricante).
SOURCE_TITLES = {'www.todostuslibros.com': 'Ficha del libro en todostuslibros.com (CEGAL)',
                 'www.amazon.es': 'Ficha del libro en Amazon.es (datos del fabricante)'}
# Letras de cualquier lengua (catalán, gallego, euskera: «Politècnica», «Mollà») y «/» de los sellos compartidos.
# Un único límite de nombre para toda la cadena (alta automática y contrato de data/reading-publishers.json); el
# slug se trunca aparte y la colisión de dos nombres largos con el mismo inicio la rechaza catalogue_publisher.
NOMBRE_MAX = 120
SLUG_MAX = 60
_VALID_NAME = re.compile(r"[^\W_](?:[^\W_]|[ &.,'’·/-]){1,%d}\Z" % (NOMBRE_MAX - 2))
_GENERIC = {'editorial', 'varios', 'sin editorial', 'desconocida', 'desconocido', 'n/a'}
# Marcas de autoedición que no nombran a ningún sello: «Autoedición» llegó a tener ficha con libros de ISBN 978-84-09
# de autores distintos (auditoría como lector de editoriales, 25/12). Las empresas de autoedición (Letrame, Círculo
# Rojo) sí son sellos con nombre y no entran aquí.
SIN_SELLO = {'autoedicion', 'autoeditado', 'autoeditada', 'autopublicado', 'autopublicacion', 'edicion de autor',
              'edicion del autor', 'autor editor', 'el autor', 'independently published', 'self published',
              'self publishing', 'publicacion independiente', 'kdp', 'createspace', 'amazon kdp'}
# Forma jurídica al final («, S.A.», «S.L.U.»). La clave de casado (catalogo_amazon.publisher_key) ya la ignora.
LEGAL_FORM = re.compile(r'[\s,]+(?:(?i:s\.\s?[alc]\.?(?:\s?[asupbc]\.?)?(?:\s+de\s+c\.?\s?v\.?)?|s\s?[alc]\.(?:\s?[asup]\.?)?|c\.\s?[ab]\.?'
                        r'|ltd\.?|inc\.?|llc|gmbh)|S[ALC][ASUP]?|CB)\s*$')
# Paréntesis final: año, país, sello matriz o razón social («BLUME (Naturart)», «Esdrújula Ediciones (2020)»).
_TRAILING_PAREN = re.compile(r'\([^()]*\)\s*$')  # sin espacio delante: lineal (Sonar); bare_name hace el strip


def bare_name(raw: str) -> str:
    """El nombre del sello sin el paréntesis ni la forma jurídica del final, como lo casa publisher_key."""
    text = ' '.join(str(raw or '').split())
    for _ in range(2):
        text = LEGAL_FORM.sub('', _TRAILING_PAREN.sub('', text).rstrip()).strip(' ,')
    return text


# Clave de sello: lo que queda al quitar forma jurídica, paréntesis y palabras de oficio. En la tanda del
# 2026-11-06 salían como «pendientes» sellos que ya tenían ficha: «Grijalbo Comercial, S.a.», «Molino,editorial»,
# «Errata Naturae Editores S.l», «Hoaki Books», «Altamarea Edición de Libros SL». «Libros» y «Press» no son de
# oficio: «Ediciones la Cúpula» no es «Libros Cúpula» ni «Peninsula Press» es Península.
# Con puntos vale cualquier caja («S.a.», «S.l», «C.b.»); sin puntos solo en mayúsculas («SL», «SA», «CB»), para
# no comerse un nombre que acabe en «As», «Sa» o «Cb».
KEY_TRADE_WORDS = {'editorial', 'editoriales', 'ediciones', 'edicions', 'edicion', 'editores', 'editora', 'edition',
                   'comercial', 'publicaciones', 'publishing', 'publishers', 'books', 'de', 'del', 'la', 'el', 'y',
                   'los', 'las'}  # «Los Libros del Lince» = «Libros del Lince» (P13, 18/12)


def publisher_key(name):
    """«Grijalbo Comercial, S.a.» y «Grijalbo» → «grijalbo»; vacía si no queda nada propio."""
    text = re.sub(r'\([^)]*\)', ' ', name or '')
    # Forma jurídica con puntos en medio, entre comas: «Aranzadi,s.a.,editorial» (18/12).
    text = re.sub(r',\s*s\.\s?[alc]\.(?:\s?u\.?)?\s*(?=,)', ' ', text, flags=re.I)
    for _ in range(2):
        text = LEGAL_FORM.sub('', text).strip(' ,')
    text = normalize_text(re.sub(r'[,\-/&]', ' ', text))
    text = re.sub(r"(?:^| )edicion(?:es)? de libros(?= |$)", " ", text)  # «Altamarea Edición de Libros SL»
    # «Letrame Grupo Editorial» = «Letrame»; «Grupo» suelto sí es nombre («Grupo Anaya» no es «Anaya»). P13, 18/12.
    words = re.sub(r"(?:^| )grupo editorial(?= |$)", " ", text).split()
    words = [w for w in words if w not in KEY_TRADE_WORDS]
    if len(words) > 1 and words[-1] == 'libros':  # «Atelier Libros» = «Atelier»; «Libros Cúpula» delante sí es nombre
        words.pop()
    # Sin espacios: Amazon parte o junta el nombre («Harper Collins»/«Harpercollins», «Salterrae»/«Sal Terrae»).
    return ''.join(words)


# Grupo editorial: texto de nombre, no código. La ficha de todostuslibros de Ediciones La Librería traía su propio
# <script> dentro de «Datos del fabricante» y el grupo llegó a ser «document.documentElement.className = 'js';» (09/12).
# Otras fichas traen un BOM delante («﻿EDICIONES OBELISCO») o la etiqueta pegada («Nombre de la empresa: …»).
_VALID_GROUP = re.compile(r"[^\W_][\w &.,'’·()/+-]{1,79}", re.UNICODE)
_GROUP_LABEL = re.compile(r'(?:nombre(?: de la empresa)?|raz[oó]n social|empresa|fabricante|editorial)\s*:\s*', re.I)


# Rótulos del bloque «Datos del fabricante» que el lector toma por la empresa (25/12: 5 de 1.195 sellos nuevos).
_NO_ES_GRUPO = re.compile(r'(?:contacto|informaci[oó]n) de (?:contacto|seguridad)|aviso legal|atenci[oó]n al|datos de la editorial', re.I)


def clean_group(text: str) -> str:
    """El grupo editorial limpio, o '' si no tiene pinta de nombre (letras, cifras y puntuación de razón social)."""
    # UTF-8 leído como Windows-1252 («KÃ³kinos», 24/12): así llegaba el grupo a la ficha y al listado de sellos.
    text = re.sub(r'[﻿​-‍⁠]', '', fix_mojibake(text or '')).strip()
    text = _GROUP_LABEL.sub('', text, count=1).strip().rstrip('.').strip() if _GROUP_LABEL.match(text) else text
    return text if _VALID_GROUP.fullmatch(text) and not _NO_ES_GRUPO.search(text) else ''


def plausible_group(text: str) -> bool:
    return bool(text) and clean_group(text) == text


def display_name(raw: str) -> str:
    """«PENGUIN CLÁSICOS» → «Penguin Clásicos»; las siglas cortas (DK, IJC) se conservan."""
    words = ' '.join(str(raw).split()).split(' ')
    out = []
    for i, word in enumerate(words):
        if word.isupper() and len(word) <= 3 and word.isalpha() and word.lower() not in SMALL_WORDS:
            out.append(word)
        elif i and word.lower() in SMALL_WORDS:
            out.append(word.lower())
        else:
            out.append(word[:1].upper() + word[1:].lower())
    # Siglas con «&» o con puntos: «A&V PUBLISHING» daba «A&v Publishing» y «J.M. BOSCH» «J.m. Bosch» (auditoría
    # como lector de editoriales, 25/12). «Liberlibro.com» sigue en minúsculas: solo letras sueltas entre puntos.
    text = re.sub(r'(?<=&)([a-z])', lambda m: m.group(1).upper(), ' '.join(out))
    return re.sub(r'\b(?:[A-Za-z]\.){2,}', lambda m: m.group(0).upper(), text)


def slugify(name: str) -> str:
    return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', normalize_text(name))).strip('-')[:SLUG_MAX].strip('-')


class PublisherError(ValueError):
    pass


def directory_slug_by_key(raw_name: str, records: list[dict]) -> str | None:
    """Slug del único sello del directorio (nombre o alias) con la misma publisher_key que `raw_name`; None si no hay
    ninguno o hay varios. La ingesta lo prueba antes de crear ficha: «Maeva Ediciones» es «Ediciones Maeva» (23/12),
    y sin esto el libro se quedaba fuera al prohibir catalogue_publisher la ficha duplicada."""
    own = publisher_key(raw_name)
    if not own:
        return None
    slugs = {r['slug'] for r in records if r.get('enabled') is not False and r.get('slug')
             and any(publisher_key(n) == own for n in (r.get('name', ''), *r.get('aliases', [])) if n)}
    return next(iter(slugs)) if len(slugs) == 1 else None


def catalogue_publisher(raw_name: str, store: dict, source_url: str, today: str, *,
                        directory_names: set[str], directory_slugs: set[str], group: str = '') -> dict:
    """Devuelve (y registra si falta) el sello del catálogo para `raw_name`.

    `directory_names` son los nombres/alias normalizados de TODO el directorio: si el nombre ya
    está ahí no se duplica (el sello debe resolverse por alias, no por una ficha nueva).
    """
    name = display_name(bare_name(raw_name))
    key = normalize_text(name)
    # Misma clave que la carga y el contrato (publisher_key): «Editorial Planeta», «PLANETA» y «Planeta, S.A.» son un
    # solo sello. Sin ella, «Maeva Ediciones» se creó junto a «Ediciones Maeva» del directorio (medido el 23/12).
    own_key = publisher_key(name)
    # Sin clave propia el nombre es solo oficio («Ediciones», «Editores», «Publishing»): no identifica a un sello y su
    # ficha juntaría libros de editoriales distintas (25/12).
    if not key or key in _GENERIC or key in SIN_SELLO or not own_key or own_key in {'libros', 'press'}             or not _VALID_NAME.fullmatch(name):
        raise PublisherError('Nombre de sello no válido para una ficha automática')
    if key in directory_names or (own_key and own_key in {publisher_key(n) for n in directory_names}):
        raise PublisherError('El sello ya existe en el directorio: añadir un alias en la configuración')
    host = urlsplit(source_url).hostname
    group = GROUPS.get(host) or (group if host in SOURCE_TITLES else '')
    group = clean_group(group)
    if normalize_text(group) == normalize_text(bare_name(raw_name)):
        group = name  # «ALTROCANTO» como grupo de «Altrocanto»: independiente, con una sola grafía
    if not group or not 2 <= len(group) <= 80:
        raise PublisherError('Fuente de sello no revisada')
    title = SOURCE_TITLES.get(host, 'Ficha oficial de un libro del sello')
    slug = slugify(name)
    if not slug or slug in directory_slugs:
        raise PublisherError('Identificador de sello ambiguo con el directorio')
    same_slug = next((item for item in store['editoriales'] if item['slug'] == slug), None)
    if same_slug and normalize_text(same_slug['nombre']) != key:
        raise PublisherError('Dos sellos distintos comparten identificador')
    existing = same_slug or next((item for item in store['editoriales'] if own_key and publisher_key(item['nombre']) == own_key), None)
    if existing:
        if source_url not in {s['url'] for s in existing['fuentes']} and len(existing['fuentes']) < 5:
            existing['fuentes'].append({'titulo': title, 'url': source_url})
        return existing
    item = {'slug': slug, 'nombre': name, 'grupo': group,
            'fuentes': [{'titulo': title, 'url': source_url}],
            'fecha_verificacion': today}
    store['editoriales'].append(item)
    store['editoriales'].sort(key=lambda p: p['slug'])
    return item
