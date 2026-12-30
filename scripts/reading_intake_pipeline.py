#!/usr/bin/env python3
"""Reviewed publisher metadata -> isolated validation -> existing catalogue.

No paid API, LLM, personal session or Amazon scraping. The caller builds and
checks the site, submits a generated-only PR and respects main's normal gates.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from PIL import Image, ImageOps
from reading_editorial_sources import CachedHTTP, SourceError, penguin_edition, product_links, publisher_author_bio
from author_names import NOT_A_PERSON as _NOT_A_PERSON, author_key, may_have_card, preferred_name
from reading_intake_core import affiliate_destination, author_index, canonical_authors, clean_author, clean_title, split_authors, normalize_text, publisher_slug, tidy_prose
from reading_intake_fetch import read_json, write_if_changed
from reading_intake_publishers import resolve_publishers
import recursos_oficiales
import sinopsis_google_books
from fecha_cercana import cercania  # una sola regla de «fechas cercanas primero»
import reading_cover_store as cover_store
from reading_taxonomy import apply_derived, extra_categories, non_reading_reason, reference_work, REFERENCE_ID
from reading_catalogue_publishers import catalogue_publisher, directory_slug_by_key, PublisherError
from reading_generic_source import generic_edition, generic_links, reviewed_hosts
from reading_planeta_source import COVER_HOSTS as PLANETA_COVER_HOSTS, planeta_edition, planeta_links
from reading_ttl_source import consulta_ttl, ttl_sinopsis, sitemap_children, sitemap_products, ttl_edition, ttl_url, url_isbn
from reading_titles import etiqueta_paginas, proper_words, tidy_title, titulo_legible
from urllib.parse import urlsplit
from reading_author_wikipedia import WikipediaSummaries, fill_missing_bios
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_catalogue_store as catalogue_store  # noqa: E402
from campos_ficha_amazon import CAMPOS_LIBRO_FICHA  # noqa: E402

MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre')

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('catalogue_builder', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
texts_spec = importlib.util.spec_from_file_location('reading_texts_gate', ROOT / 'scripts/reading-texts.py')
texts = importlib.util.module_from_spec(texts_spec)
texts_spec.loader.exec_module(texts)

GENRES = {
    'poesia': ('poesia','Poesía'),
    'libros de poesia': ('poesia','Poesía'),
    'ensayo': ('ensayo','Ensayo'),
    'diccionarios y referencia': (REFERENCE_ID, 'Guías y referencia'),
    'guias y referencia': (REFERENCE_ID, 'Guías y referencia'),
    'filosofia': ('filosofia','Filosofía'),
    'historia': ('historia','Historia'),
    'psicologia': ('psicologia','Psicología'),
    'divulgacion cientifica': ('divulgacion-cientifica','Divulgación científica'),
    'nutricion belleza y fitness': ('nutricion-y-bienestar','Nutrición y bienestar'),
    'comic y novela grafica': ('comic-y-novela-grafica','Cómic y novela gráfica'),
    'libros infantiles': ('infantil','Infantil'),
    'clasicos': ('clasicos','Clásicos'),
    'grandes clasicos': ('clasicos','Clásicos'),
    'literatura contemporanea': ('narrativa', 'Narrativa contemporánea'),
    'novela negra misterio y thriller': ('misterio-y-thriller', 'Misterio y thriller'),
    'libros de fantasia': ('fantasia', 'Fantasía'),
    'fantasia': ('fantasia', 'Fantasía'),
    'ciencia ficcion': ('ciencia-ficcion', 'Ciencia ficción'),
    'libros de ciencia ficcion': ('ciencia-ficcion', 'Ciencia ficción'),
    'novela romantica': ('romance', 'Romance'),
    'libros de amor': ('romance', 'Romance'),
    'romance': ('romance', 'Romance'),
    'romantica': ('romance', 'Romance'),  # Planeta juvenil: «Juvenil» › «Romántica»
    'novela historica': ('novela-historica', 'Novela histórica'),
    'libros de aventura': ('aventuras', 'Aventuras'),
    'terror': ('terror', 'Terror'),
    'libros de terror': ('terror', 'Terror'),
    'relatos': ('relatos', 'Relatos'),
    'novela juvenil': ('narrativa-juvenil', 'Narrativa juvenil'),
    'literatura juvenil': ('narrativa-juvenil', 'Narrativa juvenil'),
    'libros juveniles': ('narrativa-juvenil', 'Narrativa juvenil'),
    'aventuras': ('aventuras', 'Aventuras'),
    'biografias y memorias': ('biografias-y-memorias', 'Biografías y memorias'),
    'autoayuda': ('desarrollo-personal', 'Desarrollo personal'),
    'familia y crianza': ('familia-y-crianza', 'Familia y crianza'),
    'cocina': ('cocina', 'Cocina'),
    'humor': ('humor', 'Humor'),
    # Sinónimos de las materias editoriales: una sola etiqueta por concepto en los filtros.
    'narrativa': ('narrativa', 'Narrativa contemporánea'),
    'narrativa contemporanea': ('narrativa', 'Narrativa contemporánea'),
    'novela contemporanea': ('narrativa', 'Narrativa contemporánea'),
    'novela literaria': ('narrativa', 'Narrativa contemporánea'),
    'ficcion literaria': ('narrativa', 'Narrativa contemporánea'),
    'novela grafica': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'comic': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'comics': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'comic juvenil': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'manga': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'manga shonen': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'manga seinen': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'manga shojo': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'manga josei': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'manga kodomo': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'comic manga': ('comic-y-novela-grafica', 'Cómic y novela gráfica'),
    'infantil': ('infantil', 'Infantil y juvenil'),
    'ciencia ficcion juvenil': ('ciencia-ficcion', 'Ciencia ficción'),
    'novela romantica juvenil': ('romance', 'Romance'),
    'misterio': ('misterio-y-thriller', 'Misterio y thriller'),
    'salud': ('nutricion-y-bienestar', 'Nutrición y bienestar'),
    'para padres': ('familia-y-crianza', 'Familia y crianza'),
    'ciencia': ('divulgacion-cientifica', 'Divulgación científica'),
    'tiempo libre': ('tema-ocio-y-tiempo-libre', 'Ocio y tiempo libre'),
    'tiempo libre juvenil': ('tema-ocio-y-tiempo-libre', 'Ocio y tiempo libre'),
    'ocio y entretenimiento': ('tema-ocio-y-tiempo-libre', 'Ocio y tiempo libre'),
    'business': ('tema-economia-y-empresa', 'Economía y empresa'),
    'economia': ('tema-economia-y-empresa', 'Economía y empresa'),
    'empresa': ('tema-economia-y-empresa', 'Economía y empresa'),
}
# Materias que solo nombran la sección de la web editorial, no el libro.
SECTION_SUBJECTS = {'adultos', 'juvenil', 'libros', 'inicio', 'tematicas', 'temas', 'novedades', 'narrativa adultos'}


def slug(value):
    return normalize_text(value).replace(' ', '-')[:75].strip('-')


def work_key(title, authors):
    # Remove edition labels only, never volume numbers or meaningful subtitles.
    title = re.sub(r'\([^)]*(?:edici[oó]n|tapa dura|tapa blanda|cantos)[^)]*\)', '', title, flags=re.I)
    return normalize_text(title), tuple(sorted(normalize_text(a) for a in authors))


def age_band(subject, catalogue, cats):
    """Categoría de edad de una franja editorial («De 9 a 12 años», «A partir de 7 años»), o None."""
    key = normalize_text(subject)
    if not re.fullmatch(r'(?:de \d+ a \d+ anos|a partir de \d+ anos)', key):
        return None
    age_id, age_name = 'edad-' + key.replace(' ', '-'), ' '.join(str(subject).split())
    if age_id not in cats:
        catalogue['categorias'].append({'id': age_id, 'slug': age_id, 'nombre': age_name, 'tipo': 'edad',
                                        'descripcion': 'Edad orientativa de la editorial: ' + age_name + '.',
                                        'orden': 150 + len(cats), 'activa': True})
        cats[age_id] = catalogue['categorias'][-1]
    if cats[age_id]['tipo'] == 'edad':
        # Las franjas se ordenan por edad, no por fecha de alta.
        cats[age_id]['orden'] = 140 + int(re.search(r'\d+', key).group())
    return age_id


def classify(record, catalogue):
    found = []
    cats = {c['id']: c for c in catalogue['categorias']}
    for subject in record['materias']:
        key = normalize_text(subject)
        age_id = age_band(subject, catalogue, cats)
        if age_id:
            # La «materia» de los libros infantiles de Penguin es su franja de edad.
            mapped = ('infantil', 'Infantil y juvenil')
            found.append(age_id)
        else:
            mapped = GENRES.get(key)
            if key.endswith(' juvenil') and 'juvenil' in cats:
                found.append('juvenil')
        if not mapped:
            # Preserve the source's actual subject even when it is new to the
            # catalogue. Age is never used as a substitute for a subject.
            name = ' '.join(str(subject).split())
            if not name or normalize_text(name) in SECTION_SUBJECTS:
                continue
            topic_slug=slug(name)
            if len(normalize_text(name).replace(' ','-'))>75:
                topic_slug=topic_slug[:65]+'-'+hashlib.sha256(normalize_text(name).encode()).hexdigest()[:8]
            mapped = ('tema-' + topic_slug, name)
        ident, name = mapped
        if ident not in cats:
            c = {'id': ident, 'slug': ident, 'nombre': name, 'tipo': 'tematica' if ident.startswith('tema-') else 'genero',
                 'descripcion': 'Clasificación editorial: ' + name + '.',
                 'orden': 150 + len(cats), 'activa': True}
            catalogue['categorias'].append(c)
            cats[ident] = c
        found.append(ident)
    for ident, name, kind in extra_categories(record):
        if ident not in cats:
            c = {'id': ident, 'slug': ident, 'nombre': name, 'tipo': kind,
                 'descripcion': 'Clasificación editorial: ' + name + '.',
                 'orden': 150 + len(cats), 'activa': True}
            catalogue['categorias'].append(c)
            cats[ident] = c
        found.append(ident)
    if reference_work(record.get('titulo',''), found):
        record['materias'] = [m for m in record['materias'] if normalize_text(m) != 'ensayo']
        if 'Guías y referencia' not in record['materias']:
            record['materias'].append('Guías y referencia')
        found = [c for c in found if c != 'ensayo']
        if REFERENCE_ID not in cats:
            catalogue['categorias'].append({'id':REFERENCE_ID,'slug':REFERENCE_ID,'nombre':'Guías y referencia',
                'tipo':'genero','descripcion':'Guías, diccionarios y obras de consulta.','orden':217,'activa':True})
            cats[REFERENCE_ID] = catalogue['categorias'][-1]
        found.append(REFERENCE_ID)
    if not found:
        raise SourceError('Materia editorial no clasificada; queda pendiente')
    if 'juvenil' in cats and any(normalize_text(s) == 'juvenil' for s in record['materias']):
        # La sección «Juvenil» no es materia, pero sí el público cuando la ficha no trae edad.
        found.append('juvenil')
    age = normalize_text(record.get('edad_recomendada', ''))
    youngest = re.fullmatch(r'(?:de|a partir de) (\d+)(?: a \d+)? anos', age)
    if age == 'adultos':
        found.append('adultos')
    elif 'juvenil' in age or (youngest and int(youngest.group(1)) >= 12):
        found.append('juvenil')
    elif youngest:
        # Planeta publica la franja infantil como edad, no como materia («De 9 a 12 años»).
        found += [age_band(record['edad_recomendada'], catalogue, cats)] + ['infantil'] * ('infantil' in cats)
    if not found:
        raise SourceError('Materia editorial no clasificada; queda pendiente')
    return list(dict.fromkeys(found))


def make_book(record, publisher, tag, today, cover, dimensions):
    ident = record['isbn13']
    description = f'{clean_title(record["titulo"])}, de {", ".join(record["autores"])}. '
    description += f'Edición de {publisher["name"]} en castellano, en {record["encuadernacion"].lower()}.'
    if record.get('numero_paginas'):
        description += f' Consta de {etiqueta_paginas(record["numero_paginas"])}.'
    subject = ', '.join(record['materias'])
    if subject:
        description += f' La editorial la incluye en {subject.lower()}.'
    published = record['fecha_publicacion_edicion']
    try:  # fecha legible en la página: «18 de julio de 2023», no «2023-07-18»
        d = date.fromisoformat(published)
        description += f' Publicación editorial: {d.day} de {MESES[d.month - 1]} de {d.year}.'
    except (TypeError, ValueError):
        description += f' Publicación editorial: {published}.'
    book = {
        'id': 'isbn-' + ident, 'slug': slug(clean_title(record['titulo'])) + '-' + ident,
        'titulo': clean_title(record['titulo']), 'autores': record['autores'], 'estado': 'publicado',
        'descripcion_breve': description, 'descripcion_original_confirmada': True,
        'isbn13': ident, 'editorial': publisher['name'],
        **({'editorial_catalogo_slug': publisher['slug']} if publisher.get('catalogo') else {'editorial_slug': publisher['slug']}),
        'idioma': 'es', 'formato_edicion': record['formato_edicion'],
        'edicion': record['encuadernacion'] + ' · ' + publisher['name'],
        'portada_local': cover, 'portada_ancho': dimensions[0], 'portada_alto': dimensions[1],
        'portada_fuente_url': record['portada_fuente_url'], 'portada_edicion_verificada': True,
        'autorizacion_o_base_uso': record['cover_use_basis'], 'portada_fecha_revision': today,
        'fuente_bibliografica_url': record['fuente_bibliografica_url'],
        'fuente_publicacion_url': record['fuente_bibliografica_url'],
        'fecha_verificacion': today, 'fecha_actualizacion': today,
        'anio_publicacion': int(published[:4]),
        'amazon_busqueda_isbn': affiliate_destination(ident, tag)['url'],
        'resenas': [{'titulo': 'Buscar reseñas en Goodreads', 'url': 'https://www.goodreads.com/search?' + urlencode({'q': ident}), 'fecha_verificacion': today}],
    }
    if record['precision_fecha'] == 'dia':
        book['fecha_publicacion'] = published
    elif record['precision_fecha'] == 'mes':
        book['fecha_publicacion_parcial'] = published
    if record.get('numero_paginas'):
        book['numero_paginas'] = record['numero_paginas']
    if record.get('pvp_centimos'):
        book.update(pvp_centimos=record['pvp_centimos'], pvp_fecha_verificacion=today)
    if record.get('edad_recomendada'):
        book['edad_recomendada'] = record['edad_recomendada']
        book['fuente_edad_url'] = record['fuente_bibliografica_url']
    if record.get('sinopsis_breve'):
        book.update(sinopsis_breve=record['sinopsis_breve'],
                    sinopsis_fuente_url=record['fuente_bibliografica_url'],
                    sinopsis_tipo='extracto_editorial')
        if record.get('sinopsis_completa'):
            book['sinopsis_completa'] = record['sinopsis_completa']
    if record.get('recursos_oficiales'):  # la ficha de la que sale ya los enlaza: sin otra lectura
        book['recursos_oficiales'] = recursos_oficiales.lista(record['recursos_oficiales'], today)
    return book


# Huella (media 16x16 en grises) del marcador «Imagen no disponible» que Amazon sirve como JPG normal
# (650x930, 41BYu3E77ML.jpg): pasaba todas las comprobaciones y se publicó como portada el 06/11.
NO_IMAGE_FINGERPRINT = int('7ffe7ffe7ffe7ffe7ffe7ffe7ffe7ffe7ffe7ffe007e00fe0f7e001c0001', 16)


def is_no_image_placeholder(image):
    gray = image.convert('L').resize((16, 16), Image.LANCZOS)
    pixels = list(gray.tobytes())
    mean = sum(pixels) / len(pixels)
    bits = int(''.join('1' if p > mean else '0' for p in pixels), 2)
    return mean > 235 and bin(bits ^ NO_IMAGE_FINGERPRINT).count('1') <= 24


# Un lienzo liso no es una cubierta: el hueco de Amazon 01GPsymQfEL (dos azules y una lupa) se quedaba en 464 bytes y
# sustituyó a la tipográfica de un libro. Mismo umbral que qa/production-metadata-artifacts-audit.mjs.
COVER_MIN_BYTES = 1025


def cover_bytes(raw, amazon=False):
    """Valida y reduce una cubierta. Las de webs editoriales deben ser verticales (un cuadrado suele ser un logo).
    Las de Amazon son siempre la cubierta del producto, y los cartonés infantiles y los álbumes apaisados son
    cuadrados o anchos: el 09/11 se descartaban así 110 cubiertas reales («Buenas noches, hada», «Hiroshima»…)."""
    with Image.open(io.BytesIO(raw)) as image:
        w, h = image.size
        if amazon:
            # Vertical desde 220x320 (la tarjeta la pinta a 320 px como mucho) y formas alargadas desde 0,3: el 26/12
            # «Drácula» (250x395), «Zelda» (256x360) y los libros dudú (370x1050) seguían sin página con su cubierta en
            # Amazon. Por arriba no se abre: a 2,2 empiezan los desplegados de contra, lomo y portada.
            bad = min(w, h) < 220 or max(w, h) < (320 if h > w else 400) or not .3 < w / h < 2.2
        else:
            bad = w < 250 or h < 380 or not .4 < w / h < .9
        if bad or w * h > 30_000_000:
            raise SourceError('Cubierta ausente, pequeña o proporción incompatible')
        if is_no_image_placeholder(image):
            raise SourceError('Cubierta ausente: marcador «Imagen no disponible»')
        image = ImageOps.exif_transpose(image).convert('RGB')
        image.thumbnail((800, 1300))
        out = io.BytesIO()
        image.save(out, 'WEBP', quality=82, method=6)
        if out.tell() < COVER_MIN_BYTES:
            raise SourceError('Cubierta ausente: imagen lisa')
        dimensions = image.size
        small = image.copy()
        small.thumbnail((320, 600))
        preview = io.BytesIO()
        small.save(preview, 'WEBP', quality=80, method=6)
        return out.getvalue(), preview.getvalue(), dimensions


def amazon_cover_bytes(raw):
    return cover_bytes(raw, amazon=True)


def author_record(name, key, authors_books, today):
    """Ficha bibliográfica de un autor a partir de sus libros publicados (descripción y fuentes del catálogo)."""
    titles = '; '.join(b['titulo'] for b in authors_books[:4])
    titles = f' incluidos en este catálogo: {titles}' if titles else ' en este catálogo'
    return {'slug': key, 'nombre': name, 'tipo': 'bibliografico',
            'descripcion': f'Libros de {name}{titles}. Consulta sus ediciones, fechas de publicación y fichas editoriales en los enlaces de cada libro.',
            'fuentes': [{'titulo': b['titulo'] + ' · ficha editorial', 'url': b['fuente_bibliografica_url']} for b in authors_books[:8]],
            'fecha_verificacion': today}


def books_by_author(catalogue):
    """Índice nombre → libros publicados, en el orden del catálogo: una pasada en vez de una por autor."""
    index = {}
    for book in catalogue['libros']:
        if book['estado'] == 'publicado':
            for name in book['autores']:
                index.setdefault(name, []).append(book)
    return index


# Letras que no se descomponen en letra y tilde: `slug` las quita («stanis-aw-lem», «s-ren-kierkegaard»). Solo en fichas
# nuevas: una dirección publicada no cambia.
LETRAS = str.maketrans({'ł': 'l', 'Ł': 'L', 'ø': 'o', 'Ø': 'O', 'đ': 'd', 'Đ': 'D', 'ð': 'd', 'Ð': 'D', 'þ': 'th', 'Þ': 'Th',
                        'æ': 'ae', 'Æ': 'Ae', 'œ': 'oe', 'Œ': 'Oe', 'ß': 'ss', 'ı': 'i'})


def _new_author_slug(name, used):
    key = slug(name.translate(LETRAS))
    if key in used or key == 'pagina':  # «pagina» está reservado para la paginación del índice
        key += '-' + hashlib.sha256(name.encode()).hexdigest()[:8]
    return key


def update_authors(payload, catalogue, new_books, today):
    known = {a['nombre']: a for a in payload['autores']}
    used = {a['slug'] for a in payload['autores']}
    index = books_by_author(catalogue)
    for book in new_books:
        for name in book['autores']:
            if name in COLLECTIVE_AUTHORS:
                continue  # Una firma colectiva no es una persona: sin ficha (como en alta_autores).
            if name in known and known[name].get('tipo') != 'bibliografico':
                continue  # Manual biography and birth date are pinned.
            if not index.get(name):
                continue  # Solo firma libros en borrador: una ficha sin fuentes no se construye (#3148, 25/12).
            old = known.get(name)
            key = old['slug'] if old else _new_author_slug(name, used)
            record = author_record(name, key, index.get(name, []), today)
            if old:
                old.update(record)
            else:
                payload['autores'].append(record)
            known[name] = old if old else record
            used.add(key)


# Firmas que no son personas: sin ficha de autor aunque firmen muchos libros (departamentos, sellos, colecciones).
COLLECTIVE_AUTHORS = frozenset({'Varios autores', 'Anónimo', 'Anonimo', 'VV.AA.', 'VV. AA.', 'AA.VV.', 'Autores varios'})
NOT_A_PERSON = _NOT_A_PERSON
FIRMA_CON_ACLARACION = re.compile(r'[()\[\]@/\d]|https?:')
MIN_BOOKS_NEW_AUTHOR = 1  # David, 25/12: ningún libro publicado con su autor sin página (antes 2: faltaban 21.700)


def alta_autores(payload, catalogue, today, minimo=MIN_BOOKS_NEW_AUTHOR, con_amazon=None):
    """Mantiene las fichas bibliográficas con el catálogo: da de alta a los autores con `minimo` libros publicados
    y pone al día la descripción y las fuentes de los ya dados de alta cuando cambian sus libros.

    05/12: desde el 06/11 las altas llegan por catalogo_amazon, que no crea autores (solo los anota), y la ingesta
    editorial que llamaba a `update_authors` ya no corre: 15.288 de 17.288 libros publicados no tenían ningún autor
    con ficha (García Lorca, Dickens, Quino…). Las fichas manuales (sin `tipo` bibliográfico) no se tocan.

    14/12: la identidad de un autor es `author_key` (la misma de la carga y del builder), no el nombre exacto: una
    persona escrita de varias formas («Geoff Johns» / «Johns, Geoff» / «Gastón Leroux» / «Gaston Leroux») suma sus
    libros en UNA ficha, con la grafía preferida (`preferred_name`) y sin duplicar una ficha existente. Los autores
    que la carga anota en `pendientes-creacion.json` siguen esta misma regla (no hay segunda vía ni biografías
    inventadas: la ficha es bibliográfica) y la clave impide crear una segunda ficha de la misma persona.

    `con_amazon` ({author_key: ID de Amazon}): el identificador con el que nace la ficha; de él cuelgan su foto y su
    biografía. Una firma con aclaraciones («Josep Maria Panes (Compilador)») espera a que la carga la limpie; con dos
    títulos ya no: es su nombre («72 Kilos», «Paola Calasanz (Dulcinea)») y el contrato de fichas la exige, así que
    esperar paraba la carga en cada vuelta (52030764875, 27/12)."""
    con_amazon = con_amazon or {}
    index = books_by_author(catalogue)
    people = {}
    for name, books in index.items():
        people.setdefault(author_key(name), {})[name] = books
    known = {a['nombre']: a for a in payload['autores']}
    by_key = {}
    for a in payload['autores']:
        by_key.setdefault(author_key(a['nombre']), []).append(a)
    used = {a['slug'] for a in payload['autores']}
    stats = {'altas': 0, 'actualizados': 0}
    for key, signatures in people.items():   # en el orden del catálogo: fija qué ficha se queda un slug
        books, seen = [], set()
        for name in signatures:
            for book in signatures[name]:
                if book['id'] not in seen:
                    seen.add(book['id'])
                    books.append(book)
        cards = by_key.get(key, [])
        if cards:
            for old in cards:
                if old.get('tipo') != 'bibliografico':
                    continue
                record = author_record(old['nombre'], old['slug'], books, today)
                if (record['descripcion'], record['fuentes']) != (old['descripcion'], old['fuentes']):
                    old.update(record)
                    stats['actualizados'] += 1
            continue
        name = preferred_name({n: len(b) for n, b in signatures.items()})
        works = {(b['titulo'].strip().casefold(), tuple(sorted(author_key(n) for n in b['autores']))) for b in books}
        # dos ISBN de la misma obra (título y autores iguales) cuentan como un libro: no bastan para una ficha
        en_espera = FIRMA_CON_ACLARACION.search(name) and len({b['titulo'].strip().casefold() for b in books}) < 2
        if len(works) < minimo or en_espera or not may_have_card(name) or name in COLLECTIVE_AUTHORS or not slug(name):
            continue
        record = author_record(name, _new_author_slug(name, used), books, today)
        if key in con_amazon:
            record['amazon_autor_id'] = con_amazon[key]
        payload['autores'].append(record)
        known[name] = record
        by_key[key] = [record]
        used.add(record['slug'])
        stats['altas'] += 1
    return stats


def fill_full_synopses(catalogue, providers, http, max_books=6):
    """Relee la ficha oficial de los libros sin sinopsis completa; nunca toca resúmenes propios."""
    changed = 0
    for book in catalogue['libros']:
        if changed >= max_books or http.requests >= http.budget:
            break
        if book.get('sinopsis_completa') or book.get('sinopsis_tipo') in ('resumen_propio', 'resumen_documentado'):
            continue
        url = book.get('fuente_bibliografica_url', '')
        source = provider_of(url, providers)
        if not source:
            continue
        try:
            record = read_edition(source, http.get(url, ttl=30 * 86400).decode('utf-8', errors='replace'), url)
        except (OSError, ValueError, KeyError, TypeError, TimeoutError):
            continue  # Una ficha caída conserva el extracto actual.
        full = record.get('sinopsis_completa', '')
        if record.get('isbn13') == book.get('isbn13') and 60 <= len(full) <= 4500:
            book['sinopsis_completa'] = full
            book.setdefault('sinopsis_fuente_url', url)
            book.setdefault('sinopsis_tipo', 'extracto_editorial')
            if not book.get('sinopsis_breve') and record.get('sinopsis_breve'):
                book['sinopsis_breve'] = record['sinopsis_breve']
            changed += 1
    return changed


def enrich_author_bios(authors, state, http, today, max_profiles=7):
    """Cover five new authors plus two refreshes within the shared HTTP budget."""
    sources = {}
    for item in state.get('items', {}).values():
        for name, source in (item.get('datos') or {}).get('fuentes_autores', {}).items():
            if re.fullmatch(r'https://www\.penguinlibros\.com/es/\d+-[a-z0-9-]+', source):
                sources[name] = source
    changed, attempted = 0, 0
    for author in sorted(authors['autores'], key=lambda a: (
            a.get('biografia_fecha_revision', ''),
            hashlib.sha256((today + a['nombre']).encode()).hexdigest())):
        source = sources.get(author['nombre'], '')
        if author.get('tipo') != 'bibliografico' or not re.fullmatch(r'https://www\.penguinlibros\.com/es/\d+-[a-z0-9-]+', source):
            continue
        reviewed = author.get('biografia_fecha_revision')
        truncated = (author.get('biografia_breve') or '').endswith('…')
        if reviewed and not truncated and (date.fromisoformat(today) - date.fromisoformat(reviewed)).days < 30:
            continue
        if attempted >= max_profiles or http.requests >= http.budget:
            break
        attempted += 1
        try:
            document = http.get(source, ttl=30 * 86400).decode('utf-8', errors='replace')
            biography = publisher_author_bio(document, source, author['nombre'])
            author.update(biografia_breve=biography, biografia_fuente_url=source,
                          biografia_fecha_revision=today)
            changed += 1
        except (OSError, ValueError, TimeoutError):
            continue  # A missing optional biography never blocks the books.
    return changed


def author_identity_conflicts(record,state):
    """A shared display name must not silently join two editorial profiles."""
    profile=re.compile(r'https://www\.penguinlibros\.com/es/\d+-[a-z0-9-]+\Z')
    known={}
    for item in state.get('items',{}).values():
        if item.get('estado_ingesta')!='publicado':
            continue
        for name,source in (item.get('datos') or {}).get('fuentes_autores',{}).items():
            if profile.fullmatch(source):
                known.setdefault(name,set()).add(source)
    return [name for name,source in record.get('fuentes_autores',{}).items()
            if profile.fullmatch(source) and name in known and source not in known[name]]


REVIEWED_PROVIDERS = {'penguin': ['www.penguinlibros.com'], 'planeta': ['www.planetadelibros.com'],
                      'todostuslibros': ['www.todostuslibros.com']}


class DeferredError(SourceError):
    """Rechazo con fecha conocida de nueva lectura (p. ej. una preventa aún lejana)."""
    def __init__(self, message, until):
        super().__init__(message)
        self.until = until


def provider_of(url, providers):
    host = urlsplit(url).hostname
    return next((s for s in providers if host in s['hosts']), None)


def reviewed_source(source):
    """Un conector solo se ejecuta con los hosts que están revisados en el código."""
    if source['provider'] == 'generic':
        reviewed_hosts(source)
        return True
    return REVIEWED_PROVIDERS.get(source['provider']) == source['hosts']


def discover_links(source, document, index):
    if source['provider'] == 'todostuslibros':
        # Hojas del mapa del sitio (altas recientes); la fuente sin índices recibe los ISBN del radar de Amazon.
        return sitemap_products(document) if '<urlset' in document[:400] else []
    if source['provider'] == 'generic':
        return generic_links(source, document, index)
    return planeta_links(document, index) if source['provider'] == 'planeta' else product_links(document, index)


def read_edition(source, document, url):
    """Límite común de los lectores: un fallo inesperado de una ficha es un SourceError con su URL y su tipo."""
    try:
        return _read_edition(source, document, url)
    except (OSError, ValueError, KeyError, TypeError, TimeoutError):
        raise
    except Exception as exc:  # noqa: BLE001 - AttributeError, IndexError…: la ficha defectuosa no tumba la tanda
        raise SourceError(f'Lector de {url}: {type(exc).__name__}: {exc}'[:220]) from exc


def _read_edition(source, document, url):
    if source['provider'] == 'todostuslibros':
        return ttl_edition(document, url)
    if source['provider'] == 'generic':
        return generic_edition(source, document, url)
    return planeta_edition(document, url) if source['provider'] == 'planeta' else penguin_edition(document, url)


# Techos de una ejecución: 250 fichas nuevas (cada una pasa las mismas validaciones, unos 6 s) y
# 1500 peticiones públicas, a 1,5 s entre peticiones (unos 38 min). El coste fijo de una carga (PR y CI,
# ~60 min) no depende del número de libros: cuantos más entran por carga, menos cargas hacen falta.
MAX_NEW_CEILING = 250
MAX_REQUESTS_CEILING = 1500


def candidate_isbn(url, source, known_urls):
    # Penguin lleva el ISBN en la URL; Planeta no: se conoce por una ficha ya publicada o se lee de la propia ficha.
    if source['provider'] == 'todostuslibros':
        return url_isbn(url)
    return url.rsplit('-', 1)[-1].rstrip('/') if source['provider'] == 'penguin' else known_urls.get(url)


def newer_pending(current, cached):
    """El estado de Git solo se reescribe cuando la carga publica: un reintento fallido sin publicación queda
    en la caché. Si Git conserva el pendiente anterior, gana la caché; si no, el mismo libro volvía a ocupar
    los huecos de reintento en cada carga y los demás pendientes no llegaban nunca."""
    if not current:
        return True
    if current.get('estado_ingesta') == 'publicado' and cached.get('estado_ingesta') == 'publicado':
        # Revisión fallida de un libro publicado: solo cuenta el aplazamiento; Git sigue siendo la autoridad de los datos.
        return (cached.get('retry_after') or '') > (current.get('retry_after') or '')
    if current.get('estado_ingesta') != 'pendiente_datos' or cached.get('estado_ingesta') != 'pendiente_datos':
        return False
    return (cached.get('retry_after') or '', int(cached.get('intentos') or 0)) > (current.get('retry_after') or '', int(current.get('intentos') or 0))


RETRY_PENDING = 4  # libros pendientes que ya no salen en los índices y se reintentan por su ficha en cada carga
FINAL_REASONS = ('fuera de la ventana', 'no bibliográfico', 'no identificada como castellano')
# Rechazos que no cambian con el tiempo: con el mapa del sitio vuelven a listarse en cada carga y se releían
# cada tres días (en la prueba del 05/11, la mitad eran ediciones en catalán, gallego o euskera).
LASTING_REASONS = FINAL_REASONS + ('encuadernación desconocida', 'isbn fuera del registro', 'autoedición')
LASTING_DAYS = 180
# Revisión de las reglas de lectura. Cada rechazo duradero guarda la suya; al corregir un lector (p. ej. el
# JSON-LD de todostuslibros con saltos de línea sin escapar, que daba 606 libros «no castellano» el 08/11) se
# sube la fecha y esos rechazos se releen una vez, por tandas, aunque su `retry_after` siga lejos.
READER_REVISION = '2026-11-08'
STALE_RETRY = 120  # rechazos de una revisión anterior que se releen por carga


def stale_rejection(item):
    return (item.get('estado_ingesta') == 'pendiente_datos' and item.get('lectura', '') < READER_REVISION
            and any(r in item.get('motivo', '').lower() for r in LASTING_REASONS))


def waiting(item, today):
    return item.get('retry_after', '') > today and not stale_rejection(item)


# Autopublicados (KDP, Lulu, autor-editor, sellos de pago): no entran (David, 23/12). Mismo detector que el contrato.
import reading_autopublicado  # noqa: E402


def retry_pending(state, queue, today):
    """Pendientes vencidos cuya ficha ya no aparece en los índices: sin esto solo se reintentaban si la editorial
    los volvía a listar, y un fallo de lectura ya corregido (p. ej. el UTF-8 de Penguin del 20/10) no se recuperaba.
    Se eligen los de reintento más antiguo, con tope fijo por carga, y se omiten los motivos definitivos,
    salvo los decididos con unas reglas de lectura ya corregidas (`stale_rejection`), con su propio tope."""
    stale = sorted((v.get('primera_deteccion', ''), v['fuente']) for v in state['items'].values()
                   if stale_rejection(v) and v.get('fuente', '').startswith('https://') and v['fuente'] not in queue)
    due = sorted((v.get('retry_after', ''), v['fuente']) for v in state['items'].values()
                 if v.get('estado_ingesta') == 'pendiente_datos' and v.get('fuente', '').startswith('https://')
                 and v.get('retry_after', '') <= today and v['fuente'] not in queue
                 and (v.get('aplazado') or not any(r in v.get('motivo', '').lower() for r in FINAL_REASONS)))
    return [url for _, url in due[:RETRY_PENDING]] + [url for _, url in stale[:STALE_RETRY]]


def read_candidates(queue, refresh_urls, http, limit, existing, known_urls, state, today):
    """Lee las fichas candidatas para conocer su fecha antes de elegir.

    Van primero las revisiones y después el orden de los índices (próximamente y novedades, de lo
    nuevo a lo antiguo), por turnos entre fuentes para que una editorial grande no deje sin sitio a
    las pequeñas. Se reserva presupuesto para cubiertas, sinopsis y biografías.
    """
    turns = {}
    for url, source in queue.items():
        turns.setdefault(source['id'], []).append(url)
    rank = {url: (url not in refresh_urls, position) for urls in turns.values() for position, url in enumerate(urls)}
    reserve = min(http.budget // 4, limit + 20)
    documents = {}
    for url, source in sorted(queue.items(), key=lambda item: rank[item[0]]):
        if http.requests >= http.budget - reserve:
            break
        isbn = candidate_isbn(url, source, known_urls)
        key = 'isbn13:' + isbn if isbn else 'url:' + url
        if (isbn in existing and url not in refresh_urls) or waiting(state['items'].get(key, {}), today):
            continue
        try:
            documents[url] = read_edition(source, http.get(url, ttl=7 * 86400).decode('utf-8', errors='replace'), url)
        except (OSError, ValueError, KeyError, TypeError, TimeoutError) as exc:
            documents[url] = exc
    return documents


def by_date(queue, refresh_urls, documents, today=None):
    """Revisiones primero; después por cercanía a hoy (`cercania`): lo que sale ya, luego lo próximo, luego lo
    publicado. Antes iba de la fecha más reciente a la más antigua y la preventa de dentro de seis meses se
    comía el cupo antes que lo que salía mañana."""
    hoy = date.fromisoformat(today) if today else datetime.now(ZoneInfo('Europe/Madrid')).date()

    def clave(item):
        record = documents.get(item[0])
        fecha = record.get('fecha_publicacion_edicion', '') if isinstance(record, dict) else ''
        return (item[0] not in refresh_urls, cercania(fecha, hoy))
    return sorted(queue.items(), key=clave)


def sinopsis_de_respaldo(catalogue, state, config, day, stats, parar=lambda: False):
    """Sinopsis para las fichas que la ficha editorial no cubre (altas de Amazon); anota en `stats` cuántas y la
    cobertura."""
    # Las altas de Amazon llegan sin sinopsis: primero la ficha de todostuslibros por ISBN (1 s por petición,
    # `max_ttl_synopsis` por noche (7.000 desde el 24/12, ~2 h, lo que deje `parar`), cercanas primero; sin ficha, se reintenta a la semana) y la misma noche Google Books
    # para lo que quede (sin resultado, otra vez a los 2 días). Lo que Google no da en dos intentos queda en
    # `sinopsis_pendientes` del informe; la auditoría local lee además la ficha de Amazon (reading-amazon-audit).
    red = os.getenv('READING_SYNOPSIS_NETWORK', '1') == '1' and not os.getenv('PYTEST_CURRENT_TEST')
    vacias = {b['isbn13']: b for b in catalogue['libros'] if sinopsis_google_books.sin_sinopsis(b)}
    if red:
        stats['synopses_ttl'] = sinopsis_google_books.rellenar(
            catalogue, consulta_ttl(), state.setdefault('sinopsis_ttl', {}), day,
            int(config.get('max_ttl_synopsis', 1000)), extraer=ttl_sinopsis, reintento_dias=7, parar=parar)
    # Respaldo para las fichas que siguen sin sinopsis: Google Books por ISBN exacto y en español (P1-11).
    # Sin clave (tests, ensayos locales) no sale a la red. Sin tope propio de libros (24/12: con 120 por carga y
    # ~99 % de acierto, 22.000 fichas sin sinopsis tardaban meses): el freno es la cuota de Google (403/429 la
    # detiene) y un plazo de 15 min para que una API lenta no alargue la carga.
    google_key = os.getenv('GOOGLE_BOOKS_API_KEY', '').strip()
    limite_google = time.monotonic() + int(config.get('google_synopsis_seconds', 900))
    stats['synopses_google'] = sinopsis_google_books.rellenar(
        catalogue, sinopsis_google_books.consulta_google(google_key), state.setdefault('sinopsis_google', {}),
        day, int(config.get('max_google_synopsis', 1000)),
        fallos=state.setdefault('sinopsis_fallos_google', {}),
        parar=lambda: parar() or time.monotonic() > limite_google) if google_key and red else 0
    # También se anota el acierto: si un contrato devuelve el libro a su versión sin sinopsis, no se vuelve a pedir
    # y a apartar cada noche (arrastraría sus precios); se reintenta a la semana.
    for isbn, book in vacias.items():
        if not sinopsis_google_books.sin_sinopsis(book):
            for registro in ('sinopsis_ttl', 'sinopsis_google'):
                state.setdefault(registro, {})[isbn] = (day + timedelta(days=7)).isoformat()
    # La lista, en el estado (para la búsqueda manual o con GPT); en el informe, cuántos son.
    # Plazo: con 20 días sin sinopsis entra en la lista aunque las fuentes sigan probando; ninguna llega a 30.
    state['sinopsis_pendientes'] = sinopsis_google_books.pendientes(
        catalogue, state.setdefault('sinopsis_fallos_google', {}), desde=state.setdefault('sinopsis_desde', {}),
        hoy=day)
    stats['synopses_pending_manual'] = len(state['sinopsis_pendientes'])
    stats['synopses_overdue_30d'] = sinopsis_google_books.vencidas(state['sinopsis_desde'], day)
    publicadas = [b for b in catalogue['libros'] if b.get('estado') == 'publicado']
    # Cobertura de sinopsis real (objetivo P1-11: ≥ 60 %), en el informe de cada carga.
    stats['synopsis_coverage'] = round(sum(bool(b.get('sinopsis_breve')) for b in publicadas) / max(1, len(publicadas)), 3)


def ingest(config, root, cache, *, max_new=None, max_requests=None, apply=False, today=None, isbns=()):
    """`isbns`: novedades y próximos lanzamientos que faltan según el radar de Amazon, de lo más
    nuevo a lo más antiguo. Solo se usan en esta ejecución; la ficha sale de todostuslibros."""
    if not 1 <= (max_new or config['max_new_books']) <= MAX_NEW_CEILING or not 1 <= config['max_requests'] <= MAX_REQUESTS_CEILING:
        raise ValueError('max_new_books o max_requests fuera de los techos de una ejecución')
    today = today or datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
    day = date.fromisoformat(today)
    if config.get('schema_version') != 1 or not config.get('enabled'):
        raise SourceError('La ingesta editorial no está habilitada')
    providers = [p for p in config['sources'] if p.get('enabled')]
    if not all(reviewed_source(p) for p in providers):
        raise SourceError('Conector editorial no revisado')
    fetch_hosts = [h for p in providers for h in p['hosts']] + (list(PLANETA_COVER_HOSTS) if any(p['provider'] == 'planeta' for p in providers) else []) + [h for p in providers if p['provider'] == 'generic' for h in p['cover_hosts']]
    http = CachedHTTP(cache / 'http', fetch_hosts, budget=max_requests or config['max_requests'], delay=config['request_delay_seconds'])
    catalogue = catalogue_store.load(root / 'data/reading-catalogue.json')
    authors = read_json(root / 'data/reading-authors.json')
    registry = read_json(root / 'data/editoriales.json')
    catalogue_publishers = read_json(root / 'data/reading-publishers.json', {'schema_version': 1, 'editoriales': []})
    directory_names = {normalize_text(n) for p in registry.get('publishers', []) for n in (p.get('name', ''), re.sub(r'^(?:Editorial|Ediciones)\s+', '', p.get('name', ''), flags=re.I))}
    for override in config.get('publisher_aliases', []):
        directory_names |= {normalize_text(a) for a in override.get('aliases', [])}
    directory_slugs = {p.get('slug') for p in registry.get('publishers', [])}
    allowed = resolve_publishers(registry, config.get('publisher_aliases', []))
    # Enlazar no exige que el sello sea «relevante» para buscar: basta con que su ficha exista.
    linkable = resolve_publishers(registry, config.get('publisher_aliases', []), include_existing=True)
    publishers = {p['slug']: p for p in linkable}
    existing = {b.get('isbn13') for b in catalogue['libros']}
    by_isbn = {b.get('isbn13'): b for b in catalogue['libros']}
    known_urls = {b['fuente_bibliografica_url']: b['isbn13'] for b in catalogue['libros'] if b.get('fuente_bibliografica_url')}
    works = {work_key(b['titulo'], b['autores']) for b in catalogue['libros']}
    proper = proper_words(catalogue)
    state = read_json(root / 'data/reading-intake-state.json', {'schema_version': 1, 'items': {}})
    cached_state = read_json(cache / 'state.json', {'schema_version': 1, 'items': {}})
    # Pending attempts survive in Actions cache; only published content is Git authority.
    for key, value in cached_state['items'].items():
        if newer_pending(state['items'].get(key), value):
            current = state['items'].get(key)
            if current and current.get('estado_ingesta') == 'publicado':
                state['items'][key] = {**current, **{k: value[k] for k in ('retry_after', 'ultima_revision_error', 'intentos') if k in value}}
            else:
                state['items'][key] = value
    # Identidades ya resueltas (Planeta, generic: el ISBN sale de la ficha): sin esto `waiting` buscaba `url:` y
    # no encontraba el aplazamiento guardado como `isbn13:`.
    for item in state['items'].values():
        if item.get('fuente', '').startswith('https://') and item.get('isbn13'):
            known_urls.setdefault(item['fuente'], item['isbn13'])
    stats = {'discovered': 0, 'examined': 0, 'accepted': 0, 'updated': 0, 'already_published': 0, 'pending': 0, 'publishers': {}, 'errors': []}
    queue = {}
    # Revisit at most two older automatic entries per run; manual books stay pinned.
    for book in sorted(catalogue['libros'], key=lambda b: b.get('fecha_verificacion', '')):
        if book['id'].startswith('isbn-') and (day - date.fromisoformat(book['fecha_verificacion'])).days >= 7:
            source = provider_of(book['fuente_bibliografica_url'], providers)
            if source and len(queue) < 2:
                queue[book['fuente_bibliografica_url']] = source
    refresh_urls = set(queue)
    for source in providers:
        for index in source['index_urls']:
            try:
                document = http.get(index, ttl=12 * 3600).decode('utf-8', errors='replace')
                pages = [document]
                if source['provider'] == 'todostuslibros' and '<sitemapindex' in document[:400]:
                    # Unas pocas peticiones descubren miles de altas; cada ficha se lee después una sola vez.
                    pages = [http.get(u, ttl=12 * 3600).decode('utf-8', errors='replace')
                             for u in sitemap_children(document, int(source.get('sitemap_files', 2)))]
                for page in pages:
                    for url in discover_links(source, page, index):
                        queue.setdefault(url, source)
            except (OSError, ValueError, TimeoutError) as exc:
                stats['errors'].append({'source': source['id'], 'error': str(exc)[:180]})
    for url in retry_pending(state, queue, today):
        if provider_of(url, providers):
            queue[url] = provider_of(url, providers)
    radar = next((p for p in providers if p['provider'] == 'todostuslibros'), None)
    if radar:
        for isbn in isbns:
            try:
                queue.setdefault(ttl_url(isbn), radar)
            except SourceError:
                continue
    stats['discovered'] = len(queue)
    if not queue:
        # Leave book data untouched; independent providers still refresh daily.
        stats.update(status='editorial_unavailable', requests=http.requests, cache_hits=http.hits)
        return {'schema_version':1, 'generated_at':datetime.now(ZoneInfo('Europe/Madrid')).isoformat(),
                'mode':'applied' if apply else 'dry-run', 'stats':stats,
                'new_books':[], 'updated_books':[], 'state':state}
    new_books = []
    updated_books = []
    assets = {}
    limit = max_new or config['max_new_books']
    with tempfile.TemporaryDirectory(prefix='reading-intake-') as directory:
        validation_root = Path(directory)
        for publisher in allowed:
            target = validation_root / 'editoriales' / publisher['slug'] / 'index.html'
            if (root / 'editoriales' / publisher['slug'] / 'index.html').is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()
        for folder in ('reading-covers', 'reading-audio'):
            source_dir = root / 'assets' / folder
            if source_dir.exists():
                shutil.copytree(source_dir, validation_root / 'assets' / folder)
        # Las portadas ya en el almacén externo solo existen por su registro: sin él la validación del catálogo
        # existente fallaba en cuanto la primera portada saliera del repo (Codex #1495).
        if (root / cover_store.MANIFEST).is_file():
            (validation_root / cover_store.MANIFEST).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / cover_store.MANIFEST, validation_root / cover_store.MANIFEST)
        documents =read_candidates(queue, refresh_urls, http, limit, existing, known_urls, state, today)
        for url, source in by_date(queue, refresh_urls, documents, today):
            if len(new_books) >= limit or http.requests >= http.budget:
                break
            isbn = candidate_isbn(url, source, known_urls)
            old_book = by_isbn.get(isbn)
            refresh = bool(old_book and url in refresh_urls)
            if isbn in existing and not refresh:
                stats['already_published'] += 1
                continue
            key = 'isbn13:' + isbn if isbn else 'url:' + url
            previous = state['items'].get(key, {})
            if waiting(previous, today) or url not in documents:
                continue
            stats['examined'] += 1
            if stats['examined'] % 10 == 0:
                print(f'Ingesta: {stats["examined"]} candidatos revisados; {len(new_books)} aceptados', file=sys.stderr, flush=True)
            record = None
            try:
                if isinstance(documents[url], Exception):
                    raise documents[url]
                record = documents[url]
                if not isbn:
                    isbn = record['isbn13']
                    known_urls[url] = isbn
                    key = 'isbn13:' + isbn
                    previous = state['items'].get(key, {})
                    old_book = by_isbn.get(isbn)
                    refresh = bool(old_book and url in refresh_urls)
                    if isbn in existing and not refresh:
                        stats['already_published'] += 1
                        stats['examined'] -= 1
                        continue
                    if waiting(previous, today):
                        stats['examined'] -= 1
                        continue
                if why := reading_autopublicado.motivo(record):
                    raise SourceError('Autopublicado: ' + why)
                if not record.get('sinopsis_breve'):
                    raise SourceError('Sinopsis editorial ausente; se conserva la ficha anterior o queda pendiente')
                if author_identity_conflicts(record,state):
                    raise SourceError('Autor homónimo o perfil editorial distinto; requiere desambiguación')
                record['cover_use_basis'] = source['cover_use_basis']
                canonical_publisher = publisher_slug(record['editorial'], linkable) or publisher_slug(
                    re.sub(r'^(?:Editorial|Ediciones)\s+(?=\S{4})', '', record['editorial'], flags=re.I), linkable) \
                    or directory_slug_by_key(record['editorial'], linkable)  # otra grafía del mismo sello (23/12)
                catalogue_only = None
                if not canonical_publisher:
                    # Sello fuera del directorio de manuscritos: ficha propia del catálogo, con fuente.
                    try:
                        catalogue_only = catalogue_publisher(record['editorial'], catalogue_publishers, url, today,
                                                             directory_names=directory_names, directory_slugs=directory_slugs,
                                                             group=record.get('grupo_editorial', ''))
                    except PublisherError as exc:
                        raise SourceError('Sello no presente en el registro editorial de la web: ' + str(exc))
                    canonical_publisher = catalogue_only['slug']
                    publishers = {**publishers, canonical_publisher: {'name': catalogue_only['nombre'], 'slug': canonical_publisher, 'catalogo': True}}
                record['editorial_slug'] = canonical_publisher
                # Source dates are edition dates. Unknown precision never becomes a day.
                if record['precision_fecha'] == 'dia':
                    delta = (day - date.fromisoformat(record['fecha_publicacion_edicion'])).days
                    if delta > config['lookback_days'] or delta < -config['preorder_days']:
                        # No se vuelve a leer cada tres días: la antigua no entra nunca y la lejana, al acercarse.
                        wait = (day + timedelta(days=365)) if delta > 0 else date.fromisoformat(record['fecha_publicacion_edicion']) - timedelta(days=config['preorder_days'])
                        raise DeferredError('Edición fuera de la ventana de selección configurada', wait.isoformat())
                if normalize_text(record['titulo']).startswith(('estuche ', 'pack ', 'caja ')):
                    raise SourceError('Estuche o pack: requiere relación de obras comprobada')
                if why := non_reading_reason(record['titulo'], record.get('nodos') or ()):
                    raise SourceError('No es un libro de lectura: ' + why)
                record['autores'] = canonical_authors(split_authors(record['autores']), author_index(a['nombre'] for a in authors['autores']))
                # Misma norma que la vía de Amazon: las fichas CEGAL llegan en mayúsculas («DESTAPE GAY, EL»).
                record['titulo'] = tidy_title(record['titulo'], proper)
                if not titulo_legible(record['titulo']):
                    raise SourceError('Título vacío o ilegible')
                work = work_key(record['titulo'], record['autores'])
                if work in works and (not refresh or work != work_key(old_book['titulo'], old_book['autores'])):
                    raise SourceError('Otra edición de una obra ya incluida; no se duplica la URL')
                # Isolate taxonomy changes and validate the entire proposed catalogue.
                trial = copy.deepcopy(catalogue)
                categories = classify(record, trial)
                if refresh:
                    if old_book.get('portada_sustituida'):
                        # The generated cover was replaced by the edition's real one: keep it.
                        record['portada_fuente_url'] = old_book['portada_fuente_url']
                        record['cover_use_basis'] = old_book.get('autorizacion_o_base_uso', record['cover_use_basis'])
                    if record['autores'] != old_book['autores'] or record['portada_fuente_url'] != old_book['portada_fuente_url']:
                        raise SourceError('Cambio de autoría o cubierta: requiere revisión editorial')
                    image = cover_store.read_bytes(old_book['portada_local'], root)
                    small = cover_store.read_bytes(old_book['portada_local'].replace('.webp', '-320.webp'), root)
                    dimensions = (old_book['portada_ancho'], old_book['portada_alto'])
                elif source['provider'] == 'todostuslibros':
                    # Solo entran libros con cubierta (David, 20/12): esta fuente no la trae y la portada sería la
                    # tipográfica. El mismo ISBN llega a la vía de Amazon por las semillas del sitemap
                    # (catalogo_amazon.semillas_ttl), que lo publica cuando Amazon tiene la imagen.
                    raise DeferredError('Sin portada: entra por la vía de Amazon cuando tenga cubierta',
                                        (day + timedelta(days=30)).isoformat())
                else:
                    image, small, dimensions = cover_bytes(http.get(record['portada_fuente_url'], ttl=30 * 86400))
                # Un refresco conserva la ruta publicada: una portada sustituida en el almacén lleva nombre propio.
                path = old_book['portada_local'] if refresh else '/assets/reading-covers/isbn-' + isbn + '.webp'
                mini = path.replace('.webp', '-320.webp')
                (validation_root / 'data').mkdir(parents=True, exist_ok=True)
                (validation_root / 'data/reading-publishers.json').write_text(json.dumps(catalogue_publishers), encoding='utf-8')
                for relative, content in ((path, image), (mini, small)):
                    dest = validation_root / relative.lstrip('/')
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(content)
                book = make_book(record, publishers[canonical_publisher], config['amazon_partner_tag'], today, path, dimensions)
                if refresh:
                    book['id'], book['slug'] = old_book['id'], old_book['slug']
                    for field in ('resenas', 'formatos_compra', 'precios_amazon_revision', 'formatos_amazon_buscados', 'formatos_pagina_buscados', 'portadas_amazon_buscadas', 'portada_sustituida', 'asin_ajenos', 'url_amazon_afiliada', 'fragmento_url', 'fragmento_texto', 'fragmento_uso_autorizado', 'fragmento_base_uso', 'audio_fragmento', 'avisos_contenido', 'lectura_personal_confirmada', 'evidencia_lectura', 'autoria_propia', 'categorias_excluidas', 'categorias_amazon', 'saga_amazon', *CAMPOS_LIBRO_FICHA):
                        if field in old_book:
                            book[field] = old_book[field]
                    if old_book.get('recursos_oficiales') and ('recursos_oficiales' not in book or recursos_oficiales.iguales(
                            book['recursos_oficiales'], old_book['recursos_oficiales'])):
                        book['recursos_oficiales'] = old_book['recursos_oficiales']  # volver a comprobarlos no es un cambio
                    changed = any(book.get(k) != old_book.get(k) for k in set(book) - {'fecha_verificacion', 'portada_fecha_revision', 'fecha_actualizacion'})
                    if not changed:
                        book['fecha_actualizacion'] = old_book['fecha_actualizacion']
                    if book['descripcion_breve'] == old_book['descripcion_breve']:
                        for field in ('audio_descripcion', 'audio_voz'):
                            if field in old_book:
                                book[field] = old_book[field]
                    trial['libros'] = [book if b['id'] == old_book['id'] else b for b in trial['libros']]
                    # Refresh is additive: preserve editorial tags assigned on
                    # the website rather than rebuilding them from the source.
                    categories = list(dict.fromkeys([
                        *(r['categoria_id'] for r in trial['libro_categorias'] if r['libro_id'] == book['id']),
                        *categories,
                    ]))
                    categories = [c for c in categories if c not in old_book.get('categorias_excluidas', [])]
                    if old_book.get('sinopsis_tipo') in ('resumen_propio', 'resumen_documentado'):
                        for field in ('sinopsis_breve', 'sinopsis_fuente_url', 'sinopsis_tipo', 'sinopsis_completa'):
                            if field in old_book:
                                book[field] = old_book[field]
                            else:
                                book.pop(field, None)
                    trial['libro_categorias'] = [r for r in trial['libro_categorias'] if r['libro_id'] != book['id']]
                else:
                    trial['libros'].append(book)
                trial['libro_categorias'] += [{'libro_id': book['id'], 'categoria_id': c} for c in categories]
                # Una ficha que no admite al menos dos bloques de orientación es contenido pobre y tumbaría
                # la puerta de tests de todo el lote: queda pendiente hasta que la fuente traiga más datos.
                modules = {m['modulo'] for m in texts.payload(trial, book)['modulos_permitidos']}
                if len(modules) < texts.MIN_BLOCKS or 'para_quien' not in modules:
                    raise SourceError('Datos insuficientes para orientar al lector: ' + (', '.join(sorted(modules)) or 'ningún bloque'))
                # Clasificación propia (Romantasy, temporadas, ediciones especiales) para el libro nuevo.
                apply_derived(trial)
                builder.validate(trial, validation_root)
                catalogue = trial
                assets[path] = image
                assets[mini] = small
                (updated_books if refresh else new_books).append(book)
                existing.add(isbn)
                works.add(work)
                state['items'][key] = {'isbn13': isbn, 'estado_ingesta': 'publicado', 'primera_deteccion': previous.get('primera_deteccion', today), 'publicado_en': previous.get('publicado_en', today), 'libro_id': book['id'], 'datos': record}
                stats['publishers'][canonical_publisher] = stats['publishers'].get(canonical_publisher, 0) + 1
            except Exception as exc:  # noqa: BLE001 - cualquier fallo de UN libro lo aparta; el lote sigue
                # Las excepciones inesperadas (AttributeError, IndexError…) llevan su tipo para agruparlas después.
                expected = isinstance(exc, (OSError, ValueError, KeyError, TypeError, TimeoutError))
                reason = (str(exc) if expected else f'{type(exc).__name__}: {exc}')[:220]
                attempts = int(previous.get('intentos', 0)) + 1
                if refresh:
                    state['items'][key] = {**previous, 'retry_after': (day + timedelta(days=3)).isoformat(), 'ultima_revision_error': reason, 'intentos': attempts}
                elif isinstance(exc, DeferredError) or any(r in reason.lower() for r in LASTING_REASONS):
                    until = exc.until if isinstance(exc, DeferredError) else (day + timedelta(days=LASTING_DAYS)).isoformat()
                    # Sin la ficha guardada: con miles de altas por carga, el estado crecería sin aportar nada.
                    state['items'][key] = {'isbn13': isbn, 'estado_ingesta': 'pendiente_datos', 'primera_deteccion': previous.get('primera_deteccion', today), 'retry_after': until, 'motivo': reason, 'fuente': url, 'intentos': attempts, 'lectura': READER_REVISION, **({'aplazado': True} if isinstance(exc, DeferredError) else {})}
                else:
                    state['items'][key] = {'isbn13': isbn, 'estado_ingesta': 'pendiente_datos', 'primera_deteccion': previous.get('primera_deteccion', today), 'retry_after': (day + timedelta(days=3)).isoformat(), 'motivo': reason, 'fuente': url, 'intentos': attempts, **({'datos': record} if record else {})}
                stats['pending'] += 1
        update_authors(authors, catalogue, new_books + updated_books, today)
        stats['synopses_completed'] = fill_full_synopses(catalogue, providers, http, int(config.get('max_synopsis_backfill', 6)))
        sinopsis_de_respaldo(catalogue, state, config, day, stats)
        stats['author_profiles_updated'] = enrich_author_bios(authors, state, http, today)
        wiki = config.get('author_wikipedia', {})
        if wiki.get('enabled'):
            # Alternativa abierta para autores sin ficha biográfica editorial (p. ej. clásicos).
            stats['author_profiles_updated'] += fill_missing_bios(authors, WikipediaSummaries(budget=int(wiki.get('requests_per_run', 10))), today)
        builder.validate(catalogue, validation_root)
    stats['accepted'] = len(new_books)
    stats['updated'] = len(updated_books)
    stats['requests'], stats['cache_hits'] = http.requests, http.hits
    write_if_changed(cache / 'state.json', state)
    if apply and (new_books or updated_books or stats['author_profiles_updated'] or stats['synopses_completed']
                  or stats.get('synopses_ttl') or stats.get('synopses_google')):
        write_if_changed(root / 'data/reading-publishers.json', catalogue_publishers)
        with cover_store.lote(root):
            for relative, content in assets.items():
                target = root / relative.lstrip('/')
                if target.exists() and target.read_bytes() != content:
                    raise SourceError('La cubierta existente está fijada; no se sobrescribe')
                cover_store.put(root, relative, content)
        if config.get('generate_audio'):
            from reading_audio import narrate
            for book in new_books:
                try:
                    narrate(book, root)
                except Exception as exc:
                    stats['errors'].append({'book': book['id'], 'optional_audio': type(exc).__name__})
                    break  # An unavailable optional provider is tried only once per batch.
        for book in catalogue['libros']:  # también cubre sinopsis completadas o heredadas de rondas previas
            for field in ('sinopsis_breve', 'sinopsis_completa'):
                if book.get(field):
                    book[field] = tidy_prose(book[field])
        builder.validate(catalogue, root)
        catalogue_store.save(root / 'data/reading-catalogue.json', catalogue)
        write_if_changed(root / 'data/reading-authors.json', authors)
        write_if_changed(root / 'data/reading-intake-state.json', state)
    return {'schema_version': 1, 'generated_at': datetime.now(ZoneInfo('Europe/Madrid')).isoformat(), 'mode': 'applied' if apply else 'dry-run', 'stats': stats, 'updated_books': [b['id'] for b in updated_books], 'new_books': [{'id': b['id'], 'isbn13': b['isbn13'], 'titulo': b['titulo'], 'editorial': b['editorial'], 'url': builder.url(b)} for b in new_books], 'state': state}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--live', action='store_true')
    p.add_argument('--apply', action='store_true')
    p.add_argument('--config', type=Path, default=ROOT / 'data/reading-intake-config.json')
    p.add_argument('--cache', type=Path, default=ROOT / '.ci/reading-editorial-cache')
    p.add_argument('--report', type=Path, default=ROOT / '.ci/reading-intake/publisher-report.json')
    p.add_argument('--max-new', type=int)
    p.add_argument('--max-requests', type=int)
    args = p.parse_args()
    if not args.live:
        p.error('La red requiere --live; las pruebas utilizan fixtures offline')
    if args.max_new is not None and not 1 <= args.max_new <= MAX_NEW_CEILING:
        p.error(f'--max-new debe estar entre 1 y {MAX_NEW_CEILING}')
    if args.max_requests is not None and not 1 <= args.max_requests <= MAX_REQUESTS_CEILING:
        p.error(f'--max-requests debe estar entre 1 y {MAX_REQUESTS_CEILING}')
    try:
        report = ingest(read_json(args.config), ROOT, args.cache, max_new=args.max_new, max_requests=args.max_requests, apply=args.apply)
        write_if_changed(args.report, report)
        print(json.dumps(report['stats'], ensure_ascii=True))
        return 0
    except (OSError, ValueError, KeyError, TimeoutError) as exc:
        print('Ingesta detenida sin publicación: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
