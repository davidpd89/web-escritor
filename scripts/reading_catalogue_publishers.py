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
# 27/12: también las de tres letras y las asociaciones («Conais Gestión, S.a.l.», «Librooks Barcelona S.l.l.»,
# «Liberlibro.com A.c.», «San Marcos E.i.r.l.», «Kit-book, S.c.p», «Excalibur Srl», «Cooperativa S.Coop.»).
LEGAL_FORM = re.compile(r'[\s,]+(?:(?i:s\.\s?[alc]\.?(?:\s?[asupbcl]\.?)?(?:\s?n\.?\s?e\.?)?(?:\s+de\s+c\.?\s?v\.?)?|s\s?[alc]\.(?:\s?[asup]\.?)?'
                        r'|c\.\s?[ab]\.?|a\.\s?c\.?|s\.\s?coop\.?|e\.\s?i\.\s?r\.\s?l\.?|s\.?r\.?l\.?'
                        r'|ltd\.?|inc\.?|llc|gmbh)|S[ALC][ASUP]?|CB)\s*$')
# Paréntesis final: año, país, sello matriz o razón social («BLUME (Naturart)», «Esdrújula Ediciones (2020)»).
_TRAILING_PAREN = re.compile(r'\([^()]*\)\s*$')  # sin espacio delante: lineal (Sonar); bare_name hace el strip
# El registro del ISBN trae a veces un cero pegado al final («Salto al Vacío0», «Lefebvre-El Derecho, S.A.0»,
# «Ediciones Camelot0»): no es parte del nombre. Solo tras dos letras o un punto, para no tocar «Cp67» ni «Hgn3».
_CERO_PEGADO = re.compile(r'(?:(?<=[^\W\d_]{2})|(?<=\.))0$')
# Dirección web por nombre («Docecalles.com», «Www.siglantana.com», «Editorial Masonica.es»): el sello es la marca.
_DOMINIO = re.compile(r'(?:^(?i:www)\.(?=\w))|(?:(?<=\w)\.(?i:com|es|net|org|eu|cat|info)$)')
_HAY_DOMINIO = re.compile(r'(?:^\s*(?i:www)\.\w)|(?:\w\.(?i:com|es|net|org|eu|cat|info)\b)')


def bare_name(raw: str, *, parentesis: bool = True) -> str:
    """El nombre del sello sin el paréntesis, la forma jurídica, el dominio web ni el cero pegado del final, como lo
    casa publisher_key. `parentesis=False` (grupos): el paréntesis se queda («Editorial Luis Vives (Edelvives)»)."""
    text = _CERO_PEGADO.sub('', ' '.join(str(raw or '').split()))
    for _ in range(2):
        text = _TRAILING_PAREN.sub('', text).rstrip() if parentesis else text
        text = LEGAL_FORM.sub('', text).strip(' ,')
        text = _DOMINIO.sub('', text).strip(' ,')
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
    text = re.sub(r'\([^)]*\)', ' ', _CERO_PEGADO.sub('', (name or '').strip()))
    # Forma jurídica con puntos en medio, entre comas: «Aranzadi,s.a.,editorial» (18/12).
    text = re.sub(r',\s*s\.\s?[alc]\.(?:\s?u\.?)?\s*(?=,)', ' ', text, flags=re.I)
    for _ in range(2):
        # El dominio no se quita aquí: «Edita.es» y «Editorial Edita» son dos sellos (prefijos de ISBN y empresa
        # distintos) y la clave los juntaría. La ficha sí se llama sin él (nombre_de_sello).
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
_NO_ES_GRUPO = re.compile(r'(?:contacto|informaci[oó]n) de (?:contacto|seguridad)|aviso legal|atenci[oó]n al|datos de la editorial'
                          # 01/01: títulos del aviso legal, no empresas («Pertenece a Datos de contacto GPSR»).
                          r'|^contact[oe]\b|^(?:datos|documento) de contacto|reglamento sobre|declaraci[oó]n de conformidad'
                          r'|^seguridad de los productos|^desconocido$|^la empresa$|^infocont$', re.I)


# Rótulos pegados a la empresa en «Datos del fabricante» (27/12, medido en data/reading-publishers.json): el contacto
# de la plataforma de la librería («MiEditorial (Atención al usuario) A fin de cuentos editorial s.l.»; el paréntesis
# ya lo quita ttl_publisher), «Normativa de seguridad - Ediciones Morata», «Seguridad del producto - Antonio Ramos
# Alves», «Contacta Con La Editorial Betagarri Liburuak», «GRUPO EDITORIAL LUIS VIVES, Experiencia del cliente.».
_ROTULO_DELANTE = re.compile(r'^(?:mi\s?editorial\b(?:\s*\(at(?:enci[oó]n)?\.?\s+al\s+(?:usuario|cliente)\))?'
                             r'|(?:GPSR|seguridad a efectos GPSR|normativa de seguridad|seguridad (?:del|de) producto|contacta con la editorial)\b\s*[-:–]?)\s*', re.I)
_ROTULO_DETRAS = re.compile(r'[,\-–]\s*(?:experiencia|atenci[oó]n|servicio) (?:del|al) cliente\.?$', re.I)


def clean_group(text: str) -> str:
    """El grupo editorial limpio, o '' si no tiene pinta de nombre (letras, cifras y puntuación de razón social) o es
    solo oficio («Editorial», «MiEditorial»)."""
    # UTF-8 leído como Windows-1252 («KÃ³kinos», 24/12): así llegaba el grupo a la ficha y al listado de sellos.
    text = re.sub(r'[﻿​-‍⁠]', '', fix_mojibake(text or '')).strip()
    text = re.sub(r'^(?:þÿ|ÿþ)', '', text)  # marca de orden de bytes de un PDF, leída como letras
    text = _GROUP_LABEL.sub('', text, count=1).strip().rstrip('.').strip() if _GROUP_LABEL.match(text) else text
    text = _ROTULO_DETRAS.sub('', _ROTULO_DELANTE.sub('', text, count=1)).strip()
    return text if _VALID_GROUP.fullmatch(text) and not _NO_ES_GRUPO.search(text) and publisher_key(text) else ''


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
            # Tras un guion, la mayúscula del original se respeta: «Lefebvre-El Derecho» daba «Lefebvre-el Derecho».
            out.append('-'.join(p[:1].upper() + p[1:].lower() if not j or p[:1].isupper() else p.lower()
                                for j, p in enumerate(word.split('-'))))
    # Siglas con «&» o con puntos: «A&V PUBLISHING» daba «A&v Publishing» y «J.M. BOSCH» «J.m. Bosch» (auditoría
    # como lector de editoriales, 25/12). «Liberlibro.com» sigue en minúsculas: solo letras sueltas entre puntos.
    text = re.sub(r'(?<=&)([a-z])', lambda m: m.group(1).upper(), ' '.join(out))
    return re.sub(r'\b(?:[A-Za-z]\.){2,}', lambda m: m.group(0).upper(), text)


def nombre_de_sello(raw: str, group: str = '', *, mayusculas: bool = True) -> str:
    """Nombre de ficha de un sello: sin forma jurídica, dominio ni cero pegado, con mayúsculas de nombre. Si el
    registro da una dirección web por nombre y la empresa es esa misma marca bien escrita, manda la empresa:
    «Docecalles.com» de «Doce Calles», «Www.siglantana.com» de «Editorial Siglantana».
    `mayusculas=False` (fichas ya creadas): solo se quita lo que sobra; «HarperCollins» no pasa a «Harpercollins»."""
    bare = bare_name(raw)
    name = display_name(bare) if mayusculas else bare[:1].upper() + bare[1:]
    company = bare_name(clean_group(group))
    compact = lambda text: normalize_text(text).replace(' ', '')  # noqa: E731
    if company and _HAY_DOMINIO.search(str(raw or '')) and (
            compact(company) == compact(name) or publisher_key(company) == publisher_key(name)):
        return display_name(company) if company.isupper() else company
    return name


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
    name = nombre_de_sello(raw_name, group)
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
    # «ALTROCANTO» como grupo de «Altrocanto», «Fandogamia Editorial, C.b.» de «Fandogamia Editorial»: independiente,
    # con una sola grafía (la razón social del propio sello no es un grupo).
    if normalize_text(group) == normalize_text(bare_name(raw_name)) or (group and publisher_key(bare_name(group)) == own_key):
        group = name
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
