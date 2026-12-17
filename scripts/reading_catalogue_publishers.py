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
_GENERIC = {'editorial', 'varios', 'sin editorial', 'desconocida', 'n/a'}
# Forma jurídica al final («, S.A.», «S.L.U.»). La clave de casado (catalogo_amazon.publisher_key) ya la ignora.
LEGAL_FORM = re.compile(r'[\s,]+(?:(?i:s\.\s?[alc]\.?(?:\s?[asup]\.?)?|s\s?[alc]\.(?:\s?[asup]\.?)?|c\.\s?b\.?'
                        r'|ltd\.?|inc\.?|llc|gmbh)|S[ALC][ASUP]?|CB)\s*$')
# Paréntesis final: año, país, sello matriz o razón social («BLUME (Naturart)», «Esdrújula Ediciones (2020)»).
_TRAILING_PAREN = re.compile(r'\([^()]*\)\s*$')  # sin espacio delante: lineal (Sonar); bare_name hace el strip


def bare_name(raw: str) -> str:
    """El nombre del sello sin el paréntesis ni la forma jurídica del final, como lo casa publisher_key."""
    text = ' '.join(str(raw or '').split())
    for _ in range(2):
        text = LEGAL_FORM.sub('', _TRAILING_PAREN.sub('', text).rstrip()).strip(' ,')
    return text
# Grupo editorial: texto de nombre, no código. La ficha de todostuslibros de Ediciones La Librería traía su propio
# <script> dentro de «Datos del fabricante» y el grupo llegó a ser «document.documentElement.className = 'js';» (09/12).
# Otras fichas traen un BOM delante («﻿EDICIONES OBELISCO») o la etiqueta pegada («Nombre de la empresa: …»).
_VALID_GROUP = re.compile(r"[^\W_][\w &.,'’·()/+-]{1,79}", re.UNICODE)
_GROUP_LABEL = re.compile(r'(?:nombre(?: de la empresa)?|raz[oó]n social|empresa|fabricante|editorial)\s*:\s*', re.I)


def clean_group(text: str) -> str:
    """El grupo editorial limpio, o '' si no tiene pinta de nombre (letras, cifras y puntuación de razón social)."""
    text = re.sub(r'[﻿​-‍⁠]', '', text or '').strip()
    text = _GROUP_LABEL.sub('', text, count=1).strip().rstrip('.').strip() if _GROUP_LABEL.match(text) else text
    return text if _VALID_GROUP.fullmatch(text) else ''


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
    return ' '.join(out)


def slugify(name: str) -> str:
    return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', normalize_text(name))).strip('-')[:SLUG_MAX].strip('-')


class PublisherError(ValueError):
    pass


def catalogue_publisher(raw_name: str, store: dict, source_url: str, today: str, *,
                        directory_names: set[str], directory_slugs: set[str], group: str = '') -> dict:
    """Devuelve (y registra si falta) el sello del catálogo para `raw_name`.

    `directory_names` son los nombres/alias normalizados de TODO el directorio: si el nombre ya
    está ahí no se duplica (el sello debe resolverse por alias, no por una ficha nueva).
    """
    name = display_name(bare_name(raw_name))
    key = normalize_text(name)
    if not key or key in _GENERIC or not _VALID_NAME.fullmatch(name):
        raise PublisherError('Nombre de sello no válido para una ficha automática')
    if key in directory_names:
        raise PublisherError('El sello ya existe en el directorio: añadir un alias en la configuración')
    host = urlsplit(source_url).hostname
    group = GROUPS.get(host) or (group if host in SOURCE_TITLES else '')
    group = clean_group(group)
    if not group or not 2 <= len(group) <= 80:
        raise PublisherError('Fuente de sello no revisada')
    title = SOURCE_TITLES.get(host, 'Ficha oficial de un libro del sello')
    slug = slugify(name)
    if not slug or slug in directory_slugs:
        raise PublisherError('Identificador de sello ambiguo con el directorio')
    for item in store['editoriales']:
        if item['slug'] == slug:
            if normalize_text(item['nombre']) != key:
                raise PublisherError('Dos sellos distintos comparten identificador')
            if source_url not in {s['url'] for s in item['fuentes']} and len(item['fuentes']) < 5:
                item['fuentes'].append({'titulo': title, 'url': source_url})
            return item
    item = {'slug': slug, 'nombre': name, 'grupo': group,
            'fuentes': [{'titulo': title, 'url': source_url}],
            'fecha_verificacion': today}
    store['editoriales'].append(item)
    store['editoriales'].sort(key=lambda p: p['slug'])
    return item
