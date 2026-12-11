#!/usr/bin/env python3
"""Catálogo estático de lectura. Una obra, una URL; datos privados fuera del HTML.

python scripts/build-reading-catalogue.py [--check] [--root .] [--data ruta.json]
La carga desde Drive y Pinterest pertenecen a fases posteriores.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import html
import json
import heapq
import math
import os
import re
import unicodedata
import zlib
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, quote_plus, urlparse
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_shell import inject_shell_auto
from reading_intake_core import strip_shouting, decode_text_entities
from reading_titles import display_title
import reading_cover_store as cover_store
import reading_author_links as third_party_links
import site_clock
import reading_catalogue_store as catalogue_store  # noqa: E402
import reading_series  # noqa: E402
import reading_moods  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://davidportodiaz.com"
COMMUNITIES = ROOT / "data" / "communities.json"



def miles(n):
    """Separador de miles con punto desde 5 cifras (RAE); igual que miles() en reading-catalogue.js."""
    return f'{n:,}'.replace(',', '.') if n >= 10000 else str(n)

def community_cta() -> str:
    """Llamada a unirse a Telegram o Discord, plegada junto a «Ver los próximos lanzamientos» para no empujar
    la primera tarjeta (presupuesto de qa/catalogue-mobile-discovery.mjs). Los enlaces salen de
    data/communities.json, los mismos de /comunidad/."""
    config = json.loads(COMMUNITIES.read_text(encoding="utf-8"))
    groups = {g["id"]: g for g in config["groups"]}
    digest = groups["todos"]
    telegram = digest.get("invite") or config["platforms"]["telegram"]["invite"]
    discord = config["platforms"]["discord"]["invite"]
    return (
        '<details class="catalogue-community"><summary class="catalogue-upcoming-link">Recíbelos en Telegram o Discord</summary>'
        '<div class="catalogue-community__panel" id="comunidad" role="region" aria-labelledby="catalogue-community-title">'
        '<h3 id="catalogue-community-title">Únete a la comunidad de Telegram o Discord</h3>'
        '<p>Cada día a las 11:30 avisamos de los libros que salen a la venta en España. Tú eliges cuántos mensajes recibes:</p>'
        '<ul class="catalogue-community__options">'
        f'<li><strong>1 mensaje al día.</strong> {html.escape(digest["name"])}: todos los libros de hoy y un enlace para verlos juntos en Amazon.</li>'
        '<li><strong>1 mensaje los lunes.</strong> Próximos lanzamientos: lo que sale en los 7 días siguientes.</li>'
        '<li><strong>Libro a libro.</strong> Portada, editorial y sinopsis de cada novedad, también solo de tus géneros (thriller, romántica, fantasía, histórica…).</li>'
        '</ul><p class="catalogue-community__actions">'
        f'<a class="catalogue-community__join catalogue-community__join--telegram" href="{html.escape(telegram)}" rel="noopener">Telegram · 1 mensaje al día</a>'
        f'<a class="catalogue-community__join catalogue-community__join--discord" href="{html.escape(discord)}" rel="noopener">Entrar en Discord</a>'
        '<a class="text-action" href="/comunidad/">Ver todos los canales y elegir</a></p>'
        '<p class="catalogue-community__note">Gratis. Si un día no hay libros nuevos, no se publica nada. Puedes silenciar o abandonar cualquier canal cuando quieras.</p>'
        '</div></details>'
    )


COMMUNITY_CSS = '<link rel="stylesheet" href="/assets/v1-catalogue-community.css?v=3">'


TELEGRAM_INVITE = re.compile(r"https://t\.me/(?:\+[A-Za-z0-9_-]+|joinchat/[A-Za-z0-9_-]+|[A-Za-z0-9_]+)")
CADENCE_TIME = re.compile(r"(?:todos los d[ií]as|cada d[ií]a|diario)\D*(\d{1,2}:\d{2})", re.I)


@functools.cache
def _community_config():
    return json.loads(COMMUNITIES.read_text(encoding="utf-8"))


def valid_telegram_invite(url):
    return bool(TELEGRAM_INVITE.fullmatch(str(url or "")))


def resolve_invite(group, source):
    """Invitación por procedencia (invites.book / invites.genre) para medir de dónde llegan; si falta o no es válida,
    la general del grupo."""
    specific = (group.get("invites") or {}).get(source)
    return specific if valid_telegram_invite(specific) else group.get("invite")


def genre_channel(cats, config=None):
    """Canal temático de Telegram que corresponde a un libro o a un género (GPT Telegram r1: uno por página,
    determinista). Recorre las categorías en su orden (género antes que temática), y para cada una el primer grupo
    «temas» activo, completo y con invitación válida que la incluya, en el orden de data/communities.json (el orden es
    intención editorial). Sin coincidencia, None."""
    if config is None:
        config = _community_config()
    groups = [g for g in config.get("groups", ())
              if g.get("section") == "temas" and g.get("status") == "active"
              and g.get("id") and g.get("name") and valid_telegram_invite(g.get("invite"))]
    ordered = sorted(cats, key=lambda c: (0 if c.get("tipo") == "genero" else 1))
    for c in ordered:
        for g in groups:
            if c["id"] in g.get("categories", ()):
                return g
    return None


def _channel_topic(group):
    label = str(group.get("topic_label") or "").strip()
    if label:
        return label
    name = str(group["name"]).strip()
    return name[:1].lower() + name[1:]


def _channel_cadence(group):
    m = CADENCE_TIME.search(str(group.get("cadence") or ""))
    if m:
        return f"Recibe avisos de nuevos libros cada día a las {m.group(1)}. Canal gratuito y de solo lectura."
    return "Recibe avisos de nuevos libros en Telegram. Canal gratuito y de solo lectura."


def genre_channel_cta(group, source="book", config=None):
    """Bloque único «Novedades de X en Telegram» para fichas (source='book') y páginas de género (source='genre').
    Mismas clases que el desplegable del hub (assets/v1-catalogue-community.css); fuera del índice de búsqueda.
    Discord es opcional."""
    if not group:
        return ""
    if config is None:
        config = _community_config()
    invite = resolve_invite(group, source)
    if not valid_telegram_invite(invite):
        return ""
    # El canal del mismo género en Discord si tiene invitación propia; si no, el servidor entero.
    propio = str(group.get("discord_invite") or "")
    discord = propio or str(((config.get("platforms") or {}).get("discord") or {}).get("invite") or "")
    title_id = html.escape("genre-channel-" + str(group["id"]), quote=True)
    discord_text = "Mismo canal en Discord" if propio.startswith("https://discord.gg/") else "Comunidad en Discord"
    discord_link = (f'<a class="text-action" href="{html.escape(discord, quote=True)}" rel="noopener">{discord_text}</a>'
                    if discord.startswith("https://") else "")
    return (
        f'<aside class="catalogue-community__panel catalogue-genre-channel" aria-labelledby="{title_id}" data-pagefind-ignore="all">'
        f'<h2 id="{title_id}">Novedades de {html.escape(_channel_topic(group))} en Telegram</h2>'
        f'<p>{html.escape(_channel_cadence(group))}</p>'
        '<p class="catalogue-community__actions">'
        f'<a class="catalogue-community__join catalogue-community__join--telegram" href="{html.escape(invite, quote=True)}" rel="noopener">Unirme en Telegram</a>'
        f'{discord_link}'
        '<a class="text-action" href="/comunidad/">Ver todos los canales</a></p>'
        '</aside>'
    )


def with_community_css(page):
    if 'catalogue-genre-channel' in page and COMMUNITY_CSS not in page:
        page = page.replace('</head>', COMMUNITY_CSS + '</head>', 1)
    return page
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
TYPES = {"genero": "Género", "tematica": "Temática", "edad": "Edad", "contenido": "Contenido", "epoca": "Época"}
# Lo único que se enseña y se filtra: género (materias de Amazon y de la editorial) y edad (la declarada).
# Temática, temporada, contenido y época son reglas propias sobre palabras clave: «Día de la Madre» salía
# en cualquier libro de crianza y San Valentín en cualquier romance (David, 08/11). Siguen en los datos
# solo para agrupar (Tipo de libro) y relacionar fichas; nunca como etiqueta, filtro ni texto.
PUBLIC_TYPES = ("genero", "edad")


def public(cats):
    return [c for c in cats if c["tipo"] in PUBLIC_TYPES]
NO_AGE = {"tipo": "edad", "id": "sin-edad", "nombre": "Sin edad indicada"}
NO_GENRE = {"tipo": "genero", "id": "sin-genero", "nombre": "Sin género indicado"}
NO_VALUE = {"edad": NO_AGE, "genero": NO_GENRE}  # por faceta: valor de reserva para los libros que no traen ninguno


AGE_ADULTS = {"tipo": "edad", "id": "adultos", "nombre": "Adultos"}
AGE_YOUTH = {"tipo": "edad", "id": "juvenil", "nombre": "Juvenil"}
# Franja madre de todo libro infantil, traiga o no su edad exacta: elegirla muestra todos los infantiles.
AGE_CHILDREN = {"tipo": "edad", "id": "edad-infantil", "nombre": "Infantil (general)"}
YOUTH_GENRES = {'juvenil', 'fantasia-juvenil', 'narrativa-juvenil'}
# Rótulos del filtro (ronda GPT 10/12): «Adultos» afirmaba algo que no sabemos de un ensayo o una novela sin edad;
# es público general. «Infantil (general)» = infantil sin franja concreta, sin inventar edades.
AGE_FILTER_LABELS = {'adultos': 'Público general y adulto'}


def age_option(c):
    """(id, rótulo) de una casilla de edad del filtro."""
    return (c['id'], AGE_FILTER_LABELS.get(c['id'], c['nombre']))


def age_band(cats, book=None):
    """Franja de edad de un libro, siempre una (David, 10/12: «si queda uno sin clasificar, es un fallo»).

    Manda la edad declarada (categoría o `edad_recomendada`); sin ella, la clase del libro: géneros juveniles →
    Juvenil; género infantil, público infantil de Amazon o tipo «Infantil y juvenil» → Infantil; el resto es un
    libro para adultos (ensayo, cocina, novela de adultos…). El 92 % del catálogo no trae edad (10/12): con «Sin edad
    indicada» el filtro de edad escondía a casi todos."""
    ids = {c['id'] for c in cats}
    declared = [c for c in cats if c['tipo'] == 'edad']
    ages = [int(n) for c in declared for n in re.findall(r'\d+', c['id'])[:1]]
    if any(c['id'] == 'adultos' for c in declared):
        return AGE_ADULTS
    if any(c['id'] == 'juvenil' for c in declared):
        return AGE_YOUTH
    if ages:
        return AGE_CHILDREN if min(ages) <= 12 else AGE_YOUTH
    age = min_age(book) if book else None
    if age is not None:
        return AGE_CHILDREN if age <= 12 else AGE_YOUTH if age < 18 else AGE_ADULTS
    if ids & YOUTH_GENRES:
        return AGE_YOUTH
    if 'infantil' in ids or (book or {}).get('publico_amazon') == 'infantil' or book_group(cats, book) == 'infantil':
        return AGE_CHILDREN
    return AGE_ADULTS


def facet_categories(cats, book=None):
    """Categorías públicas para filtrar. La edad siempre lleva su franja (age_band): «Infantil (todas las edades)»
    se suma a la franja exacta de un infantil para que la casilla madre los muestre todos. Un libro sin género entra
    en «Sin género indicado» en vez de quedar fuera del filtro. Vale también para los libros de la carga nocturna."""
    shown = public(cats)
    band = age_band(cats, book)
    if not any(c['id'] == band['id'] for c in shown):
        shown = shown + [band]
    return shown + [fallback for kind, fallback in NO_VALUE.items() if kind != 'edad' and not any(c["tipo"] == kind for c in shown)]


PRICE_FIELDS = {'precio_centimos', 'precio_referencia_centimos'}
# Una oferta solo se muestra si Amazon la confirmó hace como mucho estos días; después desaparece sola.
OFFER_MAX_DAYS = 3
# Día del último barrido de precios (máxima fecha_verificacion con precio). Las ofertas reconfirmadas ese día
# no llevan fecha en el HTML: el navegador la lee de ofertas-estado.json, así reconfirmar no reescribe fichas.
OFFERS_SWEEP = ''
OFFERS_STATE_PATH = 'recomendaciones/ofertas-estado.json'
BOOK_FIELDS = set("id slug titulo autores descripcion_breve estado portada_local portada_fuente_url portada_edicion_verificada autorizacion_o_base_uso portada_fecha_revision portada_ancho portada_alto fuente_bibliografica_url fecha_verificacion descripcion_original_confirmada url_amazon_afiliada isbn13 edicion editorial fecha_publicacion anio_publicacion numero_paginas fuente_publicacion_url idioma edad_recomendada fuente_edad_url avisos_contenido lectura_personal_confirmada evidencia_lectura autoria_propia resenas fragmento_url fecha_actualizacion editorial_catalogo_slug pvp_centimos pvp_fecha_verificacion audio_descripcion audio_voz formatos_compra fragmento_texto fragmento_uso_autorizado fragmento_base_uso audio_fragmento".split())
FORMATS = {"tapa-blanda": "Tapa blanda", "tapa-dura": "Tapa dura", "ebook": "Kindle", "audiolibro": "Audiolibro"}
BOOK_FIELDS.update({'editorial_slug', 'formato_edicion', 'amazon_busqueda_isbn', 'fecha_publicacion_parcial', 'precios_amazon_revision', 'formatos_amazon_buscados', 'formatos_pagina_buscados', 'portadas_amazon_buscadas', 'portada_sustituida'})
BOOK_FIELDS.update({'sinopsis_breve', 'sinopsis_fuente_url', 'sinopsis_tipo', 'categorias_excluidas', 'sinopsis_completa'})
# Público según la mayoría de ramas de Amazon de la edición impresa (barrido de precios; reading_taxonomy.node_audience).
BOOK_FIELDS.add('publico_amazon')


class ValidationError(ValueError):
    """Fallo de validación con su dueño como dato: `libro` (id del libro, o None si es una regla general), `regla`
    (el motivo sin el libro, para agrupar incidencias) y `otro` (el libro gemelo de una portada duplicada). La
    cuarentena aparta por estos atributos; el texto es solo para personas y puede cambiar sin consecuencias.
    `general` marca un fallo de un fichero común (sellos, autores): nunca se atribuye a la ficha en curso, porque
    apartar ese libro ocultaría el error y el siguiente lote lo arrastraría.
    Sin id utilizable (id inválido o repetido) el dueño va por su sitio: `posicion` en `libros` o `relacion` en
    `libro_categorias` (R5-10). `otro` es el libro con el que choca cualquier unicidad entre dos fichas."""

    def __init__(self, message, libro=None, regla=None, otro=None, general=False, posicion=None, relacion=None):
        super().__init__(message)
        self.libro, self.regla, self.otro, self.general = libro, regla, otro, general
        self.posicion, self.relacion = posicion, relacion


def fallo_general(carga):
    """Los fallos al validar un fichero común salen como generales (`ValidationError.general`)."""
    @functools.wraps(carga)
    def envuelta(*args, **kwargs):
        try:
            return carga(*args, **kwargs)
        except ValidationError as exc:
            exc.general, exc.libro = True, None
            raise
    return envuelta


def require(ok, message, libro=None, regla=None, otro=None):
    if not ok:
        raise ValidationError(message, libro=libro, regla=regla, otro=otro)


def _regla(message, libro):
    """El motivo sin el id del libro delante («<id>: …» o «<id>.campo: …»)."""
    if libro and message.startswith(libro):
        return message[len(libro):].lstrip('.:').strip() or message
    return message


def esc(value):
    return html.escape(str(value), quote=True)


def https(raw):
    if not isinstance(raw, str) or re.search(r"[\s<>\x00-\x1f]", raw):
        return False
    try:
        p = urlparse(raw)
        return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password and p.port in (None, 443)
    except ValueError:
        return False


def day(raw, name):
    require(isinstance(raw, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw)), f"{name}: fecha ISO obligatoria")
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError(f"{name}: fecha inválida", regla='fecha inválida') from exc


def valid_isbn(value):
    return isinstance(value, str) and bool(re.fullmatch(r"97[89][0-9]{10}", value)) and sum(int(n) * (1 if i % 2 == 0 else 3) for i, n in enumerate(value)) % 10 == 0


def con_libro(valida):
    """Un fallo dentro de la ficha de un libro sale con ese libro en `ValidationError.libro` (y su motivo en
    `regla`): `valida` anota en `actual['libro']` la ficha que está revisando."""
    @functools.wraps(valida)
    def envuelta(data, root):
        actual = {}
        try:
            return valida(data, root, actual)
        except ValidationError as exc:
            if exc.libro is None and exc.posicion is None and exc.relacion is None and not exc.general:
                exc.libro = actual.get('libro')
                if exc.libro is None:
                    exc.posicion, exc.relacion = actual.get('posicion'), actual.get('relacion')
            if exc.regla is None:
                exc.regla = _regla(str(exc), exc.libro)
            raise
        except Exception as exc:
            # R5-10 (18): un dato con forma inesperada que revienta el código al recorrer una ficha o una relación
            # es de esa ficha; solo lo que salta fuera de ellas (esquema global) sigue sin dueño.
            libro, posicion, relacion = actual.get('libro'), actual.get('posicion'), actual.get('relacion')
            if libro is None and posicion is None and relacion is None:
                raise
            raise ValidationError(f'{libro or "libro"}: excepción {type(exc).__name__}: {exc}'[:300], libro=libro,
                                  regla='excepcion', posicion=None if libro else posicion,
                                  relacion=None if libro else relacion) from exc
    return envuelta


_HUELLAS: dict = {}  # ruta resuelta -> (firma del fichero, (sha256, tamaño, formato, error de PIL o None))


def _huella_portada(file: Path):
    """sha256, tamaño, formato y corrupción de una portada, calculados una vez por versión del fichero.

    La cuarentena repite validate() por cada libro que aparta (hasta 88 veces): leer, resumir y decodificar 7.900
    portadas en cada vuelta lo hacía cuadrático (caso 11 de la revisión GPT, 25/11). La firma (mtime_ns, tamaño,
    inodo) cambia con cualquier reescritura, así que una portada restaurada o sustituida se vuelve a comprobar."""
    st = file.stat()
    clave, firma = str(file), (st.st_mtime_ns, st.st_size, st.st_ino)
    hecho = _HUELLAS.get(clave)
    if hecho and hecho[0] == firma:
        return hecho[1]
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    try:
        with Image.open(file) as img:
            size, fmt = img.size, img.format
            img.verify()
        resultado = (digest, size, fmt, None)
    except OSError as exc:
        resultado = (digest, None, None, exc)
    _HUELLAS[clave] = (firma, resultado)
    return resultado


def directorio_editoriales(root):
    """Slugs con ficha /editoriales/<slug>/: build-editoriales.py hace una por cada registro del directorio.

    Se mira la fuente (data/editoriales.json) y no la página: las páginas de editoriales son generadas (no se
    versionan) y este builder corre antes que el de editoriales. Sin directorio en `root` (la carga valida en una
    carpeta temporal con las páginas simuladas) queda vacío y se mira la página.
    """
    fuente = Path(root) / 'data' / 'editoriales.json'
    if not fuente.is_file():
        return frozenset()
    return frozenset(p['slug'] for p in json.loads(fuente.read_text(encoding='utf-8'))['publishers']
                     if p.get('publish') is True)


def editorial_publicada(root, slug, directorio):
    return slug in directorio or (Path(root) / 'editoriales' / slug / 'index.html').is_file()


@con_libro
def validate(data, root, actual):
    raiz = Path(root).resolve()
    require(isinstance(data, dict) and data.get("schema_version") == 1, "schema_version debe ser 1")
    require(set(data) == {"schema_version", "categorias", "libros", "libro_categorias"}, "Campos raíz desconocidos o ausentes")
    cats, books, relations = data["categorias"], data["libros"], data["libro_categorias"]
    require(all(isinstance(items, list) for items in (cats, books, relations)), "Las entidades deben ser listas")
    directorio = directorio_editoriales(root)
    ids, slugs = set(), set()
    for c in cats:
        require(isinstance(c, dict) and set(c) == {"id", "slug", "nombre", "tipo", "descripcion", "orden", "activa"}, "Categoría: columnas inválidas")
        require(all(isinstance(c[k], str) and c[k].strip() for k in ("id", "slug", "nombre", "tipo", "descripcion")), "Categoría incompleta")
        require(SLUG.fullmatch(c["id"]) and SLUG.fullmatch(c["slug"]) and c["id"] not in ids and c["slug"] not in slugs, "Categoría duplicada o clave inválida")
        require(c["tipo"] in TYPES and type(c["activa"]) is bool and type(c["orden"]) is int, "Categoría: tipo/orden/activa inválidos")
        ids.add(c["id"]); slugs.add(c["slug"])
    book_ids, covers = set(), set()
    # Cada unicidad entre dos fichas guarda quién tenía ya el valor: el fallo lleva a los dos (`libro` y `otro`) y la
    # cuarentena aparta el que cambió, no el que ya estaba publicado así (R5-10, hallazgo 15).
    slug_owner, isbn_owner, amazon_owner, work_owner, desc_owner, hash_owner = ({} for _ in range(6))

    def unico(owners, key, name, regla):
        require(key not in owners, f'{name}: {regla} (igual que {owners.get(key)})', regla=regla, otro=owners.get(key))
        owners[key] = name

    for pos, b in enumerate(books):
        # Todo fallo desde aquí hasta el final de la ficha es de este libro: por su id si es utilizable y único; si
        # no, por su posición en la lista.
        actual['posicion'] = pos
        actual['libro'] = b['id'] if isinstance(b, dict) and isinstance(b.get('id'), str) and SLUG.fullmatch(b['id']) and b['id'] not in book_ids else None
        unknown = set(b) - BOOK_FIELDS if isinstance(b, dict) else set()
        # Nombrar el libro (y los campos) permite que la cuarentena aparte solo esa ficha; un campo colado
        # por una fase de la carga ya no tumba todo el lote con un error sin dueño.
        require(isinstance(b, dict) and not unknown,
                f"{b['id']}: campos desconocidos: {', '.join(sorted(unknown))}"
                if unknown and isinstance(b.get("id"), str) and SLUG.fullmatch(b["id"]) else "Libro: campos desconocidos")
        for key in ("id", "slug", "titulo", "estado"):
            require(isinstance(b.get(key), str) and b[key].strip(), f"Libro sin {key}")
        name = b["id"]
        require(SLUG.fullmatch(name) and name not in book_ids, f"{name}: id inválido o duplicado", regla='id inválido o duplicado')
        require(SLUG.fullmatch(b["slug"]), f"{name}: slug inválido")
        unico(slug_owner, b['slug'], name, 'slug duplicado')
        book_ids.add(name)
        require(b["estado"] in {"borrador", "listo", "publicado"}, f"{name}: estado inválido")
        require(isinstance(b.get("autores"), list) and b["autores"] and all(isinstance(a, str) and a.strip() for a in b["autores"]), f"{name}: autores debe ser una lista")
        work = (b['titulo'].strip().casefold(), tuple(sorted(a.strip().casefold() for a in b['autores'])))
        unico(work_owner, work, name, 'obra duplicada; reunir las ediciones en una ficha')
        require(b.get('publico_amazon') in (None, 'infantil'), f"{name}: publico_amazon inválido")
        if b.get("isbn13"):
            require(valid_isbn(b["isbn13"]), f"{name}: ISBN inválido")
            unico(isbn_owner, b['isbn13'], name, 'ISBN duplicado')
        if b.get('editorial_slug'):
            require(SLUG.fullmatch(b['editorial_slug']) and editorial_publicada(root, b['editorial_slug'], directorio), f'{name}: editorial inexistente')
        if b.get('editorial_catalogo_slug'):
            require(not b.get('editorial_slug') and b.get('editorial'), f'{name}: la editorial del catálogo excluye la del directorio')
            require(b['editorial_catalogo_slug'] in {p['slug'] for p in publisher_records(root)}, f'{name}: sello del catálogo inexistente')
        if b.get('formato_edicion'):
            require(b['formato_edicion'] in FORMATS, f'{name}: formato de edición inválido')
        if b.get('fecha_publicacion_parcial'):
            partial = b['fecha_publicacion_parcial']
            require(isinstance(partial, str) and bool(re.fullmatch(r'\d{4}-\d{2}', partial)), f'{name}: mes inválido')
            day(partial + '-01', name + '.mes')
            require(not b.get('fecha_publicacion') and b.get('anio_publicacion') == int(partial[:4]), f'{name}: fechas incompatibles')
        if b.get('amazon_busqueda_isbn'):
            raw = b['amazon_busqueda_isbn']
            p = urlparse(raw); query = parse_qs(p.query)
            require(https(raw) and p.hostname in {'www.amazon.es', 'amazon.es'} and p.path == '/s' and not p.fragment and set(query) == {'k', 'tag'} and query['k'] == [b.get('isbn13')] and len(query['tag']) == 1 and bool(re.fullmatch(r'[A-Za-z0-9-]+', query['tag'][0])), f'{name}: búsqueda Amazon inválida')
        if b["estado"] == "borrador":
            continue
        for key in ("descripcion_breve", "portada_local", "portada_fuente_url", "autorizacion_o_base_uso", "fuente_bibliografica_url", "fecha_verificacion", "portada_fecha_revision", "fecha_actualizacion", "edicion"):
            require(isinstance(b.get(key), str) and b[key].strip(), f"{name}: falta {key}")
        require(b.get("portada_edicion_verificada") is True and b.get("descripcion_original_confirmada") is True, f"{name}: falta confirmación de edición/descripción original")
        require(type(b.get("lectura_personal_confirmada", False)) is bool and type(b.get("autoria_propia", False)) is bool, f"{name}: confirmaciones deben ser booleanas")
        require(40 <= len(b["descripcion_breve"]) <= 1200, f"{name}: descripción debe tener 40–1200 caracteres")
        unico(desc_owner, b['descripcion_breve'].strip().casefold(), name, 'descripción duplicada')
        if b.get('sinopsis_breve'):
            require(isinstance(b['sinopsis_breve'], str) and 30 <= len(b['sinopsis_breve']) <= 700, f'{name}: sinopsis inválida')
            require(b.get('sinopsis_tipo') in {'extracto_editorial', 'resumen_propio'} and https(b.get('sinopsis_fuente_url')), f'{name}: sinopsis sin procedencia')
        if 'sinopsis_completa' in b:
            require(isinstance(b['sinopsis_completa'], str) and 60 <= len(b['sinopsis_completa']) <= 4500 and https(b.get('sinopsis_fuente_url')), f'{name}: sinopsis completa inválida')
        if b.get('categorias_excluidas'):
            require(isinstance(b['categorias_excluidas'], list) and all(c in ids for c in b['categorias_excluidas']), f'{name}: exclusiones de categorías inválidas')
        for key in ("portada_fuente_url", "fuente_bibliografica_url", "fuente_publicacion_url", "fuente_edad_url", "fragmento_url"):
            if b.get(key):
                require(https(b[key]), f"{name}: {key} debe ser HTTPS")
        for key in ("fecha_verificacion", "portada_fecha_revision", "fecha_actualizacion"):
            day(b[key], name + "." + key)
        if "fecha_publicacion" in b:  # presente pero null/vacía también se rechaza aquí, no al renderizar
            day(b["fecha_publicacion"], name + ".fecha_publicacion")
            require(https(b.get("fuente_publicacion_url")), f"{name}: publicación sin fuente")
        if b.get("edad_recomendada"):
            require(isinstance(b["edad_recomendada"], str) and https(b.get("fuente_edad_url")), f"{name}: edad sin fuente")
        if b.get("lectura_personal_confirmada"):
            require(isinstance(b.get("evidencia_lectura"), str) and b["evidencia_lectura"].strip(), f"{name}: lectura personal sin evidencia")
        for key in ("editorial", "idioma", "avisos_contenido"):
            require(not b.get(key) or isinstance(b[key], str), f"{name}: {key} debe ser texto")
        for key in ('anio_publicacion', 'numero_paginas'):
            require(not b.get(key) or type(b[key]) is int and b[key] > 0, f'{name}: {key} debe ser entero positivo')
        for field in ('precios_amazon_revision', 'formatos_amazon_buscados', 'formatos_pagina_buscados', 'portadas_amazon_buscadas'):
            if b.get(field):
                day(b[field], name + '.' + field)
        if b.get('pvp_centimos') is not None:
            require(type(b['pvp_centimos']) is int and 100 <= b['pvp_centimos'] <= 20000, f'{name}: pvp_centimos fuera de rango')
            day(b.get('pvp_fecha_verificacion'), name + '.pvp_fecha_verificacion')
        if b.get('audio_descripcion'):
            require(bool(re.fullmatch(r'/assets/reading-audio/[a-z0-9-]+\.mp3', b['audio_descripcion'])) and (root / b['audio_descripcion'].lstrip('/')).is_file(), f'{name}: audio local inválido o ausente')
        cover = b["portada_local"]
        require(bool(re.fullmatch(r"/assets/reading-covers/[a-z0-9-]+\.(?:jpg|jpeg|png|webp)", cover)), f"{name}: portada fuera de assets/reading-covers")
        # Portada del repo o, si está en el almacén externo (data/reading-covers-store.json), su copia local cuando la
        # carga la tiene a mano. Sin bytes (build sin copia del almacén) cuenta la huella registrada en el manifiesto:
        # la comprobación de duplicados es la misma para las dos (Codex/CodeRabbit #1495).
        stored = cover_store.stored_digest(cover, root)
        local = cover_store.local_file(cover, root)
        if local is None and stored:
            digest = stored
        else:
            # resolve() solo aquí: con 17 000 portadas del almacén sin copia local era ~8 s por validación (05/12).
            file = local.resolve() if local else (root / cover.lstrip("/")).resolve()
            inside = file.is_relative_to(raiz) or (stored is not None and local is not None)
            require(inside and file.is_file(), f"{name}: portada local inexistente")
            digest = _huella_portada(file)[0]
            require(stored is None or digest == stored, f"{name}: la portada del almacén no coincide con su huella", regla='portada corrupta')
        require(cover not in covers and digest not in hash_owner, f"{name}: portada duplicada (igual que {hash_owner.get(digest, 'otra ruta')})",
                regla='portada duplicada', otro=hash_owner.get(digest))
        covers.add(cover); hash_owner[digest] = b.get("id", name)
        require(all(type(b.get(k)) is int and b[k] > 0 for k in ("portada_ancho", "portada_alto")), f"{name}: dimensiones de portada obligatorias")
        if local is not None or not stored:
            _, size, fmt, corrupta = _huella_portada(file)
            if corrupta:
                raise ValidationError(f"{name}: portada corrupta", libro=name, regla='portada corrupta') from corrupta
            require(size == (b['portada_ancho'], b['portada_alto']), f"{name}: dimensiones no coinciden con la portada")
            require(fmt in {'JPEG', 'PNG', 'WEBP'}, f"{name}: formato de portada inválido")
        if b.get("url_amazon_afiliada"):
            url = b["url_amazon_afiliada"]
            require(https(url), f"{name}: URL Amazon inválida")
            parsed = urlparse(url)
            direct = parsed.hostname in {"amazon.es", "www.amazon.es"} and bool(re.fullmatch(r"/(?:[^/]+/)?(?:dp|gp/product)/[A-Z0-9]{10}/?", parsed.path)) and bool(re.fullmatch(r"[a-zA-Z0-9-]+", parse_qs(parsed.query).get("tag", [""])[0]))
            short = parsed.hostname == "amzn.to" and bool(re.fullmatch(r"/[A-Za-z0-9]+", parsed.path)) and not parsed.query
            require(direct or short, f"{name}: se requiere enlace de producto Amazon.es con tag o enlace corto verificado")
            product = (parsed.hostname, parsed.path) if short else re.search(r"(?:dp|gp/product)/([A-Z0-9]{10})", parsed.path).group(1)
            unico(amazon_owner, product, name, 'producto Amazon duplicado')
        formats = b.get('formatos_compra', [])
        require(isinstance(formats, list), f'{name}: formatos_compra debe ser una lista')
        seen_formats = set()
        for option in formats:
            require(isinstance(option, dict) and set(option) - PRICE_FIELDS == {'formato', 'url', 'fuente_url', 'fecha_verificacion'}, f'{name}: formato de compra inválido')
            for key in PRICE_FIELDS:
                require(key not in option or (type(option[key]) is int and 100 <= option[key] <= 100000), f'{name}: precio de formato fuera de rango')
            require(option['formato'] in FORMATS and option['formato'] not in seen_formats, f'{name}: formato duplicado o desconocido')
            seen_formats.add(option['formato'])
            p = urlparse(option['url'])
            require(https(option['url']) and p.hostname in {'www.amazon.es', 'amazon.es'} and bool(re.fullmatch(r'/(?:[^/]+/)?(?:dp|gp/product)/[A-Z0-9]{10}/?', p.path)) and bool(re.fullmatch(r'[A-Za-z0-9-]+', parse_qs(p.query).get('tag', [''])[0])), f'{name}: enlace directo afiliado obligatorio por formato')
            require(https(option['fuente_url']), f'{name}: formato sin fuente')
            day(option['fecha_verificacion'], name + '.formato')
        if b.get('fragmento_texto') or b.get('audio_fragmento'):
            require(b.get('fragmento_uso_autorizado') is True and bool(b.get('fragmento_base_uso')) and https(b.get('fragmento_url')), f'{name}: fragmento sin autorización de publicación/narración')
        if b.get('audio_fragmento'):
            require(bool(b.get('fragmento_texto')) and bool(re.fullmatch(r'/assets/reading-audio/[a-z0-9-]+\.mp3', b['audio_fragmento'])) and (root / b['audio_fragmento'].lstrip('/')).is_file(), f'{name}: audio del fragmento inválido')
        reviews = b.get("resenas", [])
        require(isinstance(reviews, list), f"{name}: reseñas debe ser lista")
        seen_reviews = set()
        for review in reviews:
            require(isinstance(review, dict) and set(review) == {"titulo", "url", "fecha_verificacion"}, f"{name}: reseña mal formada")
            require(isinstance(review["titulo"], str) and review["titulo"].strip() and https(review["url"]) and review["url"] not in seen_reviews, f"{name}: reseña sin título/URL o duplicada")
            day(review["fecha_verificacion"], name + ".reseña")
            seen_reviews.add(review["url"])
    actual['libro'] = actual['posicion'] = None
    excluded_by_book = {}
    for b in books:
        excluded = b.get('categorias_excluidas', [])
        require(isinstance(excluded, list) and all(isinstance(c, str) and c in ids for c in excluded), f"{b['id']}: exclusiones de categorías inválidas", libro=b['id'])
        excluded_by_book[b['id']] = set(excluded)
    seen = set()
    for i, rel in enumerate(relations):
        # Una relación rota es de su libro si existe; si no, de la propia relación (la cuarentena la quita).
        actual['relacion'] = i
        owner = rel.get('libro_id') if isinstance(rel, dict) else None
        actual['libro'] = owner if isinstance(owner, str) and owner in book_ids else None
        require(isinstance(rel, dict) and set(rel) == {"libro_id", "categoria_id"}
                and isinstance(rel["libro_id"], str) and isinstance(rel["categoria_id"], str), "Relación mal formada")
        pair = (rel["libro_id"], rel["categoria_id"])
        require(pair[0] in book_ids and pair[1] in ids and pair not in seen, "Relación duplicada o referencia inexistente")
        require(pair[1] not in excluded_by_book[pair[0]], f"{pair[0]}: categoría {pair[1]} asignada y excluida simultáneamente",
                libro=pair[0], regla='categoría asignada y excluida simultáneamente')
        seen.add(pair)
    actual['libro'] = actual['relacion'] = None
    # Conjunto precalculado: buscar por libro en todas las relaciones crecía con el cuadrado del catálogo.
    active = {c["id"] for c in cats if c["activa"]}
    with_active = {r["libro_id"] for r in relations if r["categoria_id"] in active}
    for b in books:
        if b["estado"] != "borrador":
            require(b["id"] in with_active, f"{b['id']}: sin categoría activa", libro=b['id'])
    published = [b for b in books if b["estado"] == "publicado"]
    # Toda forma de pintar pasa por aquí (render_outputs, tests que llaman a render_hub/render_book): fijar el
    # barrido solo en render_outputs dejaba al resto pintando sin él y el hub no casaba con el generado (#1873).
    global OFFERS_SWEEP  # skipcq: PYL-W0603 - derivado de los libros validados, antes de pintar
    OFFERS_SWEEP = offers_sweep(published)
    return published


def url(b):
    return f"/recomendaciones/libros/{b['slug']}/"


# Índice libro → categorías que main() activa solo mientras pinta: sin él, cada ficha recorre todas las relaciones
# por cada libro afín y el coste crece con el cubo del catálogo. Fuera de main() (tests) se calcula al vuelo.
CATEGORY_INDEX = None


def index_categories(data):
    """Activa el índice para `data` (main() y los tests que pintan el catálogo real). Mutar data después lo invalida."""
    global CATEGORY_INDEX
    index = {}
    for r in data['libro_categorias']:
        index.setdefault(r['libro_id'], set()).add(r['categoria_id'])
    CATEGORY_INDEX = (data, index)


_CATALOGUE_CACHE: dict[str, object] = {}


def catalogue_cache(data):
    """Derivados del catálogo (publicados, fecha de referencia, grupos por autor…) calculados una vez por índice.

    Recalculados en cada ficha, el build crecía con el cuadrado del catálogo (200 s con 4.946 libros, 850 s con
    9.946: qa/reading-growth-simulation.py). Sin índice activo (tests) devuelve None y cada función calcula al vuelo.
    """
    if CATEGORY_INDEX is None or CATEGORY_INDEX[0] is not data:
        return None
    if _CATALOGUE_CACHE.get('index') is not CATEGORY_INDEX:
        _CATALOGUE_CACHE.clear()
        _CATALOGUE_CACHE['index'] = CATEGORY_INDEX
    return _CATALOGUE_CACHE


def cached(data, key, compute):
    cache = catalogue_cache(data)
    if cache is None:
        return compute()
    if key not in cache:
        cache[key] = compute()
    return cache[key]


def published_books(data):
    return cached(data, 'published', lambda: [x for x in data['libros'] if x['estado'] == 'publicado'])


def category_index(data):
    """Índice libro → categorías: el de main() si está activo para `data`; si no, uno nuevo para esta llamada.

    Quien recorre muchos libros lo pide una vez y lo pasa a categories(): sin índice, cada libro recorre todas las
    relaciones y el coste crece con el cuadrado del catálogo (los contratos que pintan fichas tardaban minutos).
    """
    if CATEGORY_INDEX is not None and CATEGORY_INDEX[0] is data:
        return CATEGORY_INDEX[1]
    index = {}
    for r in data.get('libro_categorias', ()):
        index.setdefault(r['libro_id'], set()).add(r['categoria_id'])
    return index


def categories(data, b, index=None):
    if index is None and CATEGORY_INDEX is not None and CATEGORY_INDEX[0] is data:
        index = CATEGORY_INDEX[1]
    if index is not None:
        ids = index.get(b["id"], set())
        active = cached(data, 'active_categories', lambda: _active_by_id(data))
        # Mismo orden que el recorrido completo: la clave (orden, id) solo empata entre filas del mismo id.
        return sorted((c for i in ids for c in active.get(i, ())), key=lambda c: (c["orden"], c["id"]))
    ids = {r["categoria_id"] for r in data["libro_categorias"] if r["libro_id"] == b["id"]}
    return sorted((c for c in data["categorias"] if c["id"] in ids and c["activa"]), key=lambda c: (c["orden"], c["id"]))


def _active_by_id(data):
    active = {}
    for c in data["categorias"]:
        if c["activa"]:
            active.setdefault(c["id"], []).append(c)
    return active


# Contrato de la tarjeta y la ficha (docs/contrato-tarjeta-libro.md): todos los límites aquí, en un solo sitio.
CARD_TAGS = 2           # etiquetas visibles en la tarjeta
DETAIL_TAGS = 8         # hueco fijo de etiquetas en la ficha (alimentan los filtros)
CARD_TITLE_CHARS = 44   # dos líneas de la tarjeta (~22 caracteres por línea a 200 px)
CARD_SYNOPSIS = 200     # descripción sin distintivo
CARD_SYNOPSIS_BADGE = 150  # con «Novedad» o «Próximamente» la cabecera ocupa más: menos texto, misma altura
HEADING_TITLE_CHARS = 60  # h1 de la ficha: más largo y con «:» → obra en el h1, resto como subtítulo pequeño
NOVELTY_DAYS = 30       # «Novedad» desde el día de salida hasta un mes después; antes, «Próximamente»


# Familias de color por género (GPT UX r3, 08/12): el color orienta antes de leer. Trece familias, no 37 colores;
# un género sin familia usa el neutro. El CSS (reading-catalogue.css, [data-genero]) define cada familia.
GENRE_FAMILIES = {
    'fantasia': ('fantasia', 'fantasia-juvenil', 'fantasia-oscura'),
    'romantasy': ('romantasy',),
    'romance': ('romance',),
    'thriller': ('misterio-y-thriller',),
    'terror': ('terror',),
    'cifi': ('ciencia-ficcion',),
    'historia': ('novela-historica', 'historia'),
    'infantil': ('infantil', 'narrativa-juvenil'),
    'narrativa': ('narrativa', 'relatos', 'aventuras', 'humor', 'teatro'),
    'ensayo': ('ensayo', 'filosofia', 'divulgacion-cientifica', 'politica-y-actualidad', 'economia-y-empresa', 'derecho',
               'biografias-y-memorias', 'guias-y-referencia', 'manuales-y-formacion'),
    'comic': ('comic-y-novela-grafica',),
    'poesia': ('poesia',),
    'bienestar': ('desarrollo-personal', 'psicologia', 'familia-y-crianza', 'nutricion-y-bienestar', 'cocina',
                  'religion-y-espiritualidad', 'ocio-y-aficiones', 'viajes', 'arte-y-diseno'),
}
GENRE_FAMILY = {g: fam for fam, members in GENRE_FAMILIES.items() for g in members}


def genre_family(cats):
    """Familia de color del primer género con familia; '' si no hay ninguno (tarjeta neutra)."""
    for c in cats:
        if c.get('tipo', 'genero') == 'genero' and c['id'] in GENRE_FAMILY:
            return GENRE_FAMILY[c['id']]
    return ''


def genre_attr(cats):
    fam = genre_family(cats)
    return f' data-genero="{fam}"' if fam else ''


def tag_href(c, hubs=()):
    """Un género con página propia enlaza a ella (rastreable); el resto, al filtro del catálogo."""
    if c['tipo'] == 'genero' and c['id'] in hubs:
        return genre_url(c)
    return f'/recomendaciones/#{esc(c["tipo"])}={esc(c["id"])}'


def tags(cats, compact=False, limit=None, hubs=()):
    cats = public(cats)
    def group(items):
        # La época ya no es filtro del catálogo: se muestra como etiqueta sin enlace.
        return '<ul class="catalogue-tags' + (' catalogue-tags--compact' if compact else '') + '">' + ''.join(f'<li><span>{esc(c["nombre"])}</span></li>' if c['tipo'] == 'epoca' else f'<li><a href="{tag_href(c, hubs)}"{genre_attr([c]) if c["tipo"] == "genero" else ""}>{esc(c["nombre"])}</a></li>' for c in items) + '</ul>'
    if compact:
        # La edad ya la sugiere la portada: se queda en filtros y ficha, no en la tarjeta.
        cats = [c for c in cats if c['tipo'] != 'edad']
    if compact or limit:
        # Las más informativas primero; la tarjeta resume y la ficha tiene un hueco fijo.
        from reading_taxonomy import category_priority
        cats = sorted(cats, key=category_priority)[:CARD_TAGS if compact else limit]
    return group(cats)


ISO_DATE = re.compile(r'\b(\d{4})-(\d{2})-(\d{2})\b')


def human_dates(text):
    """«Publicación editorial: 2023-07-18» → «18 de julio de 2023»: la carga guardaba la fecha ISO en la descripción."""
    def long(m):
        year, month, day = (int(x) for x in m.groups())
        return f'{day} de {MONTHS_ES[month]} de {year}' if 1 <= month <= 12 and 1 <= day <= 31 else m.group(0)
    return ISO_DATE.sub(long, text)


def synopsis(b):
    return human_dates(strip_shouting(' '.join(decode_text_entities(b.get('sinopsis_breve') or b['descripcion_breve']).split())))


def clip(text, limit):
    text = ' '.join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(' ', 1)[0].rstrip(' ,;:.') + '…'


def schema_synopsis(b):
    """Descripción del libro para el JSON-LD: la sinopsis, no la meta de la ficha (que describe la página)."""
    return clip(synopsis(b), 500)


def own_summary(b):
    """«Para quién es» validado, en una línea para índices de texto (llms.txt)."""
    t = OWN_TEXTS.get(b['id'])
    block = next((x for x in t['bloques'] if x['modulo'] == 'para_quien'), None) if t else None
    return clip(block['texto'], 200) if block else ''


def synopsis_paragraphs(b):
    """Sinopsis entera para la ficha; el extracto breve si la fuente aún no se ha releído.
    Sin titulares en mayúsculas ni citas de prensa pegados al texto (ficha, tarjeta y meta)."""
    if b.get('sinopsis_tipo') != 'resumen_propio' and b.get('sinopsis_completa'):
        return [strip_shouting(' '.join(decode_text_entities(p).split())) for p in b['sinopsis_completa'].split('\n\n') if p.strip()]
    return [synopsis(b)]


def cut(text, limit):
    """Corte en origen por palabra con «…»: la tarjeta no recorta texto con CSS (reflujo al 200 %)."""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(' ', 1)[0].rstrip(' ,;:-–—') + '…'


def card_synopsis(b, limit=None, anchor=None):
    """Primer tramo de la sinopsis completa; más corto si la tarjeta lleva distintivo, para que todas cuadren."""
    if limit is None:
        limit = CARD_SYNOPSIS_BADGE if badge(b, anchor) else CARD_SYNOPSIS
    return cut(' '.join(synopsis_paragraphs(b)), limit)


def title_parts(title):
    """(obra, subtítulo) de un título comercial de Amazon: corte en el primer «:» si el título no cabe en el h1 y lo
    que queda delante es un título de verdad (al menos tres letras y no solo una cifra: «2001: Una odisea…» se queda
    entero). Los cortos («Dune: Mesías») no se parten. Siempre se cumple obra + subtítulo == título sin espacios."""
    head, sep, tail = title.partition(':')
    head, tail = head.strip(), tail.strip()
    if len(title) <= HEADING_TITLE_CHARS or not sep or not tail or sum(c.isalpha() for c in head) < 3:
        return title, ''
    return head, tail


def card_title(b):
    """Título de la tarjeta en dos líneas: primero la versión sin serie ni subtítulo, luego la obra antes del primer
    «:» (títulos comerciales con varios «:») y, si aún no cabe, «…»."""
    titles = short_titles(display_title(b['titulo']))
    work = title_parts(display_title(b['titulo']))[0]
    if work not in titles:
        titles.append(work)
    name = next((t for t in titles if len(t) <= CARD_TITLE_CHARS), titles[-1])
    return cut(name, CARD_TITLE_CHARS)


def badge(b, anchor=None):
    """'proximamente', 'novedad' o '' según la fecha de Amazon frente a hoy (la web lo recalcula cada día en JS)."""
    stamp = b.get('fecha_publicacion')
    if not stamp:
        return ''
    today = date.fromisoformat(anchor[:10]) if anchor else site_clock.site_today()
    days = (today - date.fromisoformat(stamp)).days
    return 'proximamente' if days < 0 else 'novedad' if days <= NOVELTY_DAYS else ''


def meta_synopsis(b):
    return ' '.join(synopsis_paragraphs(b)).rstrip('…')


_SHARED_META = {}


def visible_meta(text):
    """La descripción tal como sale en la página: hasta 160 caracteres, cortada en palabra con «…»."""
    return text if len(text) <= 160 else text[:157].rsplit(' ', 1)[0].rstrip('.,;:') + '…'


def book_meta_description(data, b):
    """Descripción meta única: si otra ficha publicada comparte el texto editorial
    (sagas con la misma contracubierta) en lo que se ve de la meta, se antepone el título.

    Se compara la meta visible (visible_meta), no un prefijo fijo: el 07/12/2026 dos tomos de una saga diferían
    entre el corte en palabra y el carácter 157, salieron iguales y tumbaron la PR de datos entera (#1926)."""
    books = published_books(data)
    key = cached(data, 'published_key', lambda: tuple(x['id'] for x in books))
    if _SHARED_META.get('key') != key:
        seen = {}
        for x in books:
            seen.setdefault(visible_meta(meta_synopsis(x)), set()).add(x['id'])
        _SHARED_META.update(key=key, shared={text for text, ids in seen.items() if len(ids) > 1})
    text = meta_synopsis(b)
    return b['titulo'] + ': ' + text if visible_meta(text) in _SHARED_META['shared'] else text
TEXTS_DIR = 'data/reading-texts'
OWN_TEXTS = {}
# Títulos visibles de cada módulo de orientación (scripts/reading-texts.py decide cuáles admite cada familia).
MODULE_TITLES = {
    'para_quien': 'Para quién es',
    'edad_y_sensibilidad': 'Edad recomendada y contenido',
    'encaje_documentado': 'Qué tipo de lectura propone',
    'esta_edicion': 'Qué distingue esta edición',
    'temas_y_enfoque': 'Qué cuestiones aborda',
    'contenido_y_uso': 'Qué incluye y cómo está organizado',
    'como_se_utiliza': 'Cómo se juega con este libro',
    'edad_y_formato': 'Edad y características del libro',
    'que_formato_elegir': 'Qué formato elegir',
    'lecturas_afines': 'Con qué otros libros compararlo',
}


def load_own_texts(root):
    """Módulos validados por scripts/reading-texts.py, uno por libro y fuera del JSON que reescribe el barrido."""
    texts = {}
    for path in sorted((root / TEXTS_DIR).glob('*.json')):
        t = json.loads(path.read_text(encoding='utf-8'))
        # Un fichero de textos roto no tumba el lote: se salta con aviso (la puerta de scripts/reading-texts.py lo
        # rechaza en su PR) y el libro conserva su descripción base.
        if t.get('id') != path.stem or not all(isinstance(x, dict) and x.get('modulo') in MODULE_TITLES for x in t.get('bloques', [])):
            print(f'::warning::{path.name}: textos propios ignorados (id distinto del fichero o módulo desconocido)', flush=True)
            continue
        if t.get('bloques'):
            texts[t['id']] = t
    return texts


WORKS_PATH = 'data/reading-works.json'
# Obras verificadas con más de una edición publicada: id de obra → (título, autores, [ediciones]). Lo rellena
# render_outputs con data/reading-works.json (scripts/reading-works.py, que actualiza la carga antes del builder).
WORK_EDITIONS = {}
WORK_OF = {}


def load_works(root, books):
    """Índices de obra para el JSON-LD: solo obras `verificada` con ≥2 ediciones publicadas hoy."""
    path = root / WORKS_PATH
    registry = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    obras, ediciones = registry.get('obras') or {}, registry.get('ediciones') or {}
    members = {}
    for b in books:
        wid = ediciones.get(b['id'])
        if wid and (obras.get(wid) or {}).get('estado') == 'verificada':
            members.setdefault(wid, []).append(b)
    editions = {wid: (obras[wid]['titulo'], obras[wid]['autores'], g) for wid, g in members.items() if len(g) >= 2}
    return editions, {b['id']: wid for wid, (_, _, g) in editions.items() for b in g}


# La obra no tiene página propia: su @id es un identificador estable, no una URL. Con https://dominio/id/obras/... la
# auditoría en vivo (qa/production-jsonld-link-integrity.mjs) lo pide y da 404; un URN no se resuelve ni se audita.
WORK_ID_PREFIX = 'urn:davidportodiaz:obra:'


def work_schema(b):
    """`exampleOfWork` para el Book de la edición, o {} si no pertenece a una obra publicada.

    La obra va anidada y no como nodo propio del @graph: la página sigue teniendo un único Book de primer nivel (la
    edición, que es lo que vende), y cada edición repite el mismo @id de obra, así que los buscadores las agrupan."""
    wid = WORK_OF.get(b['id'])
    if not wid:
        return {}
    title, authors, editions = WORK_EDITIONS[wid]
    return {'exampleOfWork': {'@type': 'Book', '@id': WORK_ID_PREFIX + wid, 'name': title,
                              'author': [{'@type': 'Person', 'name': a} for a in authors],
                              'workExample': [{'@id': SITE + url(e) + '#book'} for e in editions if e['id'] != b['id']]}}


AUTHOR_TEXTS_DIR = 'data/reading-author-texts'
AUTHOR_TEXTS = {}
AUTHOR_TEXT_KEYS = ('intro', 'biografia', 'por_donde_empezar', 'obras', 'faq', 'fuentes')


def load_author_texts(root):
    """Fichas de autor validadas por scripts/reading-author-texts.py, una por slug. Un fichero roto se ignora con aviso
    y la ficha sigue con los datos de Wikidata y del catálogo."""
    texts = {}
    for path in sorted((root / AUTHOR_TEXTS_DIR).glob('*.json')):
        try:
            t = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            t = None
        ok = isinstance(t, dict) and t.get('slug') == path.stem and t.get('identificado') is True and all(t.get(k) for k in AUTHOR_TEXT_KEYS) \
            and all(isinstance(t.get(k, []), list) for k in ('por_donde_empezar', 'obras', 'sagas', 'parecidos', 'faq', 'fuentes')) \
            and all(isinstance(x, dict) and re.fullmatch(r'https://[^\s<>"]+', str(x.get('url', ''))) for x in t['fuentes'])
        if not ok:
            print(f'::warning::{path.name}: texto de autor ignorado (slug distinto, incompleto o con fuentes no https)', flush=True)
            continue
        texts[t['slug']] = t
    return texts


PUBLISHER_TEXTS_DIR = 'data/reading-publisher-texts'
PUBLISHER_TEXTS = {}
# Emociones (D5, 09/12): {libro_id: [emoción]} y [(valor de faceta, nombre)] en el orden de config/reading-moods.json.
MOODS = {}
MOOD_OPTIONS = []
PUBLISHER_TEXT_KEYS = ('intro', 'historia', 'faq', 'fuentes')
# Campos que pinta cada entrada anidada: una entrada incompleta («faq»: [{}]) rompía la construcción con KeyError.
PUBLISHER_NESTED_KEYS = {'colecciones': ('nombre', 'descripcion'), 'faq': ('pregunta', 'respuesta'), 'fuentes': ('titulo', 'url')}


def _entradas_completas(t):
    return all(isinstance(t.get(k, []), list)
               and all(isinstance(x, dict) and all(isinstance(x.get(c), str) and x[c].strip() for c in campos) for x in t.get(k, []))
               for k, campos in PUBLISHER_NESTED_KEYS.items())


def load_publisher_texts(root):
    """Fichas de sello validadas por scripts/reading-publisher-texts.py, una por slug. Un fichero roto se ignora con
    aviso y la ficha sigue con los datos del catálogo."""
    texts = {}
    for path in sorted((root / PUBLISHER_TEXTS_DIR).glob('*.json')):
        try:
            t = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            t = None
        ok = isinstance(t, dict) and t.get('slug') == path.stem and t.get('identificado') is True and all(t.get(k) for k in PUBLISHER_TEXT_KEYS) \
            and isinstance(t.get('intro'), str) and isinstance(t.get('historia'), str) and _entradas_completas(t) \
            and all(re.fullmatch(r'https://[^\s<>"]+', x['url']) for x in t['fuentes'])
        if not ok:
            print(f'::warning::{path.name}: texto de editorial ignorado (slug distinto, incompleto o con fuentes no https)', flush=True)
            continue
        texts[t['slug']] = t
    return texts


def publisher_text_sections(p, t):
    """Historia y colecciones (antes de los libros) y preguntas frecuentes (después) del texto propio de un sello."""
    name = esc(p['nombre'])
    before = ('<section aria-labelledby="publisher-history"><h2 id="publisher-history">Historia de ' + name + '</h2>'
              + ''.join('<p>' + esc(x.strip()) + '</p>' for x in t['historia'].split('\n\n') if x.strip()) + '</section>')
    if t.get('colecciones'):
        before += ('<section aria-labelledby="publisher-collections"><h2 id="publisher-collections">Colecciones de ' + name + '</h2><ul class="catalogue-author-start">'
                   + ''.join('<li><strong>' + esc(x['nombre']) + '</strong><p>' + esc(x['descripcion']) + '</p></li>' for x in t['colecciones']) + '</ul></section>')
    after = ('<section aria-labelledby="publisher-faq" class="catalogue-faq"><h2 id="publisher-faq">Preguntas frecuentes sobre ' + name + '</h2>'
             + ''.join('<details class="catalogue-details"><summary>' + esc(x['pregunta']) + '</summary><p>' + esc(x['respuesta']) + '</p></details>' for x in t['faq']) + '</section>')
    return before, after


def own_block_html(x, live):
    """Un módulo; las comparaciones enlazan cada título a su ficha y desaparecen si un afín ya no está publicado.

    Las posiciones se resuelven sobre el texto ORIGINAL, no sobre el texto ya etiquetado: un reemplazo en cadena
    (text.replace tras otro text.replace) anidaba un <a> dentro de otro cuando un título era substring de otro
    (p. ej. «Japón 2027-2028» dentro de «Explora Japón 2027-2028 (Guías Explora Lonely Planet)»), lo que test-dom-integrity.py
    rechaza como anidamiento interactivo inválido.
    """
    text = esc(x['texto'])
    spans = []  # (inicio, fin, i) resueltos sobre el texto original, sin solaparse entre sí
    for i in x.get('enlaces', []):
        if i not in live:
            return ''
        title = esc(live[i]['titulo'])
        start = 0
        while True:
            pos = text.find(title, start)
            if pos == -1:
                break
            end = pos + len(title)
            if any(pos < e and s < end for s, e, _ in spans):
                start = pos + 1
                continue
            spans.append((pos, end, i))
            break
    out, cursor = [], 0
    for start, end, i in sorted(spans):
        out.append(text[cursor:start])
        out.append('<a href="' + url(live[i]) + '">' + text[start:end] + '</a>')
        cursor = end
    out.append(text[cursor:])
    return '<h3>' + MODULE_TITLES[x['modulo']] + '</h3><p>' + ''.join(out) + '</p>'


LEAD_MODULE = 'para_quien'


def own_lead(b, data=None):
    """«Para quién es» entero bajo el botón de compra y antes de «Formatos y precios» (P0 ficha, 10/12): la respuesta
    propia sube arriba sin repetirse en «Antes de elegir este libro». Sin módulo validado no hay bloque de relleno."""
    t = OWN_TEXTS.get(b['id'])
    x = next((x for x in t['bloques'] if x['modulo'] == LEAD_MODULE), None) if t else None
    if not x:
        return ''
    live = cached(data, 'published_by_id', lambda: {y['id']: y for y in published_books(data)}) if data else {}
    html = own_block_html(x, live)
    if not html:
        return ''
    return ('<section class="catalogue-own-lead" aria-labelledby="para-quien">'
            + html.replace('<h3>', '<h2 id="para-quien">', 1).replace('</h3>', '</h2>', 1) + '</section>')


def own_text_section(b, data=None):
    """«Antes de elegir este libro»: solo aparece si el libro tiene módulos validados (sin «Para quién es», que va arriba)."""
    t = OWN_TEXTS.get(b['id'])
    if not t:
        return ''
    live = cached(data, 'published_by_id', lambda: {x['id']: x for x in published_books(data)}) if data else {}
    blocks = ''.join(own_block_html(x, live) for x in t['bloques'] if x['modulo'] != LEAD_MODULE)
    if not blocks:
        return '<h2 class="catalogue-synopsis-heading">Sinopsis de la editorial</h2>' if own_lead(b, data) else ''
    return ('<section class="catalogue-own-text"><h2>Antes de elegir este libro</h2>' + blocks
            + '</section><h2 class="catalogue-synopsis-heading">Sinopsis de la editorial</h2>')


def age_phrase(age):
    return '' if not age else age[0].lower() + age[1:] if age.startswith(('A partir', 'De ', 'Desde ')) else 'para ' + age.lower()


def own_meta_description(b, data=None):
    """Meta con datos de la edición y lo que aporta la ficha; nunca la escribe el redactor.

    Única en el catálogo (02/12/2026, PR de textos roja por 10 grupos de ediciones con la misma meta): con `data`, si
    el texto coincide con el de otra ficha publicada (ediciones especiales, volúmenes, reimpresiones con otro ISBN que
    el acortado deja iguales), se rehace con el ISBN, que nunca se recorta. Mismo criterio que book_title."""
    if b['id'] not in OWN_TEXTS:
        return None
    text = _own_meta(b)
    if data is None:
        return text
    return _own_meta(b, 'ISBN ' + (b.get('isbn13') or b['id'])) if text in _shared_own_metas(data) else text


_OWN_META_SHARED: dict = {}


def _shared_own_metas(data):
    """Metas propias que comparten dos o más fichas publicadas: una pasada por catálogo, también sin índice activo
    (tests, comprobaciones sueltas), donde cached() recalcularía en cada ficha y el coste crecería con el cuadrado."""
    if catalogue_cache(data) is not None:
        return cached(data, 'own_meta_shared', lambda: _compute_shared_own_metas(data))
    key = tuple(x['id'] for x in data['libros'] if x['estado'] == 'publicado' and x['id'] in OWN_TEXTS)
    if _OWN_META_SHARED.get('key') != key:
        _OWN_META_SHARED.update(key=key, shared=_compute_shared_own_metas(data))
    return _OWN_META_SHARED['shared']


def _compute_shared_own_metas(data):
    seen = {}
    for x in published_books(data):
        if x['id'] in OWN_TEXTS:
            seen.setdefault(_own_meta(x), set()).add(x['id'])
    return {t for t, ids in seen.items() if len(ids) > 1}


def _own_meta(b, ident=''):
    t = OWN_TEXTS[b['id']]
    fmt, pages, age = (b.get('formato_edicion', '').replace('-', ' '), f"{b['numero_paginas']} páginas" if b.get('numero_paginas') else '',
                       age_phrase(b.get('edad_recomendada', '')))
    # Cabe en 160 sin cortar frases: primero cae el segundo tema y después la nota de edición o la serie del título;
    # si aún no cabe (autorías largas), los datos de la edición se recortan: páginas, formato y por último la edad.
    # Si ni así cabe (obras colectivas, títulos bilingües «… / …»), la autoría pasa a «primer autor y otros» y el
    # título pierde la traducción y, en último caso, palabras del final. La publicación de textos se paró las noches
    # del 09 y 10/11 con 17 y 33 metas largas, y el número solo crecía con el catálogo.
    first = b['autores'][0] if b['autores'] else ''
    authors = [', '.join(b['autores'])] + ([first + ' y otros'] if len(b['autores']) > 1 else [])
    # Título limpio (sin colección ni campaña de Amazon), como el H1; si dos fichas quedan iguales, own_meta_description
    # las rehace con el ISBN.
    titles = short_titles(display_title(b['titulo']))
    plain = titles + [n.split(' / ')[0].strip() for n in titles if ' / ' in n]
    # Etapas: autoría completa, «y otros», título sin traducción y, solo al final, título recortado por palabras.
    stages = [(who, titles) for who in authors] + [(who, plain) for who in authors]
    stages += [(who, [clip_words(plain[-1], 160 - len(f", de {who}. Antes de elegirlo: para quién es.") - (len(ident) + 2 if ident else 0))]) for who in authors[-1:]]
    for who, names in stages:
        # El identificador de edición (solo si hay choque con otra ficha) no cae nunca.
        for parts in ((ident, fmt, pages, age), (ident, fmt, age), (ident, age), (ident,)):
            facts = ', '.join(f for f in parts if f)
            for name in names:
                for n in (2, 1):
                    topics = ' y '.join(MODULE_TITLES[x['modulo']].lower() for x in t['bloques'][:n])
                    text = f"{name}, de {who}" + (': ' + facts if facts else '') + '. Antes de elegirlo: ' + topics + '.'
                    if len(text) <= 160:
                        return text
    return text


def clip_words(text, limit):
    """Recorta por palabra completa y marca el corte con «…»; sin cambios si ya cabe."""
    if len(text) <= limit:
        return text
    return text[:max(limit - 1, 1)].rsplit(' ', 1)[0].rstrip(' ,;:.-–—(') + '…' 




def synopsis_attribution(b):
    return ''


def approved_reviews_for(book, root=ROOT):
    path=root/'data/reading-reviews-approved.json'
    if not path.is_file():
        return []
    payload=json.loads(path.read_text(encoding='utf-8'))
    require(set(payload)=={'schema_version','reviews'} and payload['schema_version']==1 and isinstance(payload['reviews'],list), 'Reseñas públicas: contrato inválido')
    fields={'review_id','libro_id','isbn13','nombre_publico','puntuacion','titulo_resena','texto_resena','fecha_envio'}
    selected=[]
    seen=set()
    for review in payload['reviews']:
        require(isinstance(review,dict) and set(review)==fields, 'Reseña con campos no públicos o incompleta')
        require(isinstance(review['review_id'],str) and review['review_id'] and review['review_id'] not in seen, 'ID de reseña duplicado o vacío')
        seen.add(review['review_id'])
        require(type(review['puntuacion']) is int and 1<=review['puntuacion']<=5, 'Puntuación de reseña inválida')
        for key,limit in [('nombre_publico',80),('titulo_resena',120),('texto_resena',2000)]:
            require(isinstance(review[key],str) and 0<len(review[key].strip())<=limit, 'Texto de reseña inválido')
        day(review['fecha_envio'],'Fecha de reseña')
        if review['libro_id']==book['id']:
            require(review['isbn13']==book.get('isbn13'), 'La reseña no coincide con la edición')
            selected.append(review)
    return selected


def render_approved_reviews(reviews):
    if not reviews:
        return ''
    average=sum(r['puntuacion'] for r in reviews)/len(reviews)
    block='<details class="catalogue-details catalogue-reader-reviews"><summary>Opiniones de lectores ('+str(len(reviews))+')</summary><p>'+str(round(average,2)).replace('.',',')+'/5 · Opiniones publicadas en esta web</p>'
    for review in reviews:
        block+='<article><h3>'+esc(review['titulo_resena'])+'</h3><p>'+esc(review['nombre_publico'])+' · '+str(review['puntuacion'])+'/5 · <time datetime="'+review['fecha_envio']+'">'+esc(review['fecha_envio'])+'</time></p><p class="catalogue-review-text">'+esc(review['texto_resena'])+'</p></article>'
    return block+'</details>'


def image(b, lazy=False, sizes='(max-width: 600px) 35vw, 260px', cls='catalogue-book-cover', alt=None):
    loading = 'loading="lazy"' if lazy else 'fetchpriority="high"'
    preview = b['portada_local'].replace('.webp', '-320.webp')
    responsive = f' srcset="{esc(preview)} 320w, {esc(b["portada_local"])} {b["portada_ancho"]}w" sizes="{esc(sizes)}"' if b['portada_local'].startswith('/assets/reading-covers/isbn-') else ''
    alt = f'Portada de {b["titulo"]} — {b["edicion"]}' if alt is None else alt
    return f'<img class="{cls}" src="{esc(b["portada_local"])}"{responsive} alt="{esc(alt)}" width="{b["portada_ancho"]}" height="{b["portada_alto"]}" {loading} decoding="async">'


def novelty(b, fallback):
    if not b.get('fecha_publicacion'):
        return ''
    return '<span class="catalogue-novelty" data-release-label="' + esc(b.get('fecha_publicacion', '')) + '" hidden>Novedad</span>'


def short_titles(title):
    """Versiones cada vez más cortas del título: sin la nota de edición, sin la serie entre paréntesis y sin subtítulo."""
    out = [title]
    for pattern in (r'\s*[(\[]?\s*\bedici[oó]n\s+(?:especial|limitada|coleccionista|ilustrada|exclusiva|aniversario|conmemorativa|deluxe|serie)\b.*$', r'\s*\([^()]*\)\s*$', r'\s*:[^:]*$'):
        t = re.sub(pattern, '', out[-1], flags=re.I).strip(' -–—:.,')
        if t and t != out[-1]:
            out.append(t)
    return out


AUTHOR_STUB_MAX = 28


def author_stub(name):
    """Forma corta de un autor que no cabe entera en el título SEO: sus primeras palabras y «…». Cabe en 75 caracteres con
    un título de al menos 12; los autores que ya caben no se abrevian."""
    if len(name) <= AUTHOR_STUB_MAX:
        return name
    return name[:AUTHOR_STUB_MAX].rsplit(' ', 1)[0].rstrip(' -–—:.,') + '…'


def author_in_title(b, title):
    """El título nombra al primer autor, entero o en su forma corta."""
    return b['autores'][0] in title or author_stub(b['autores'][0]) in title


def same_author_books(data, b):
    """Publicados con exactamente las mismas firmas: los únicos que pueden chocar con el título corto de `b`."""
    def group():
        groups = {}
        for x in published_books(data):
            groups.setdefault(tuple(x['autores']), []).append(x)
        return groups
    return cached(data, 'by_signature', group).get(tuple(b['autores']), [])


def book_title(b, books=()):
    """Título SEO de hasta 75 caracteres que conserva el autor; el ISBN solo entra si el título corto choca con otra ficha."""
    if isinstance(books, dict):
        # Firma de main: el catálogo entero; solo cuentan las fichas publicadas.
        books = [x for x in books.get('libros', []) if x.get('estado') == 'publicado']
    authors = ', '.join(b['autores'])
    clash = {x['titulo'].casefold() for x in books if x['id'] != b['id'] and x['autores'] == b['autores']}
    clash |= {t.casefold() for x in books if x['id'] != b['id'] and x['autores'] == b['autores'] for t in short_titles(x['titulo'])}
    clash |= {display_title(x['titulo']).casefold() for x in books if x['id'] != b['id'] and x['autores'] == b['autores']}
    names = short_titles(b['titulo'])
    # 08/12: el <title> llevaba el paréntesis de colección o campaña de Amazon («(Best Seller | Ficción)») siempre que
    # cupiera. Va primero el título limpio, el del H1, salvo que otra ficha del mismo autor quede con el mismo.
    shown = display_title(b['titulo'])
    if shown != b['titulo'] and shown.casefold() not in clash:
        names = [shown] + [n for n in short_titles(shown) if n != shown]
    for i, name in enumerate(names):
        if i and name.casefold() in clash:
            break
        # El sufijo de marca solo si todo cabe en los ~60 caracteres que Google muestra sin cortar.
        for title, limit in ((f'{name} · {authors} | Libros recomendados', 60), (f'{name} · {authors}', 75)):
            if len(title) <= limit:
                return title
    # Con muchas firmas (guías, obras colectivas) cabe «primer autor y otros»: el autor no se pierde nunca.
    lead = ' · ' + b['autores'][0] + (' y otros' if len(b['autores']) > 1 else '')
    tails = list(dict.fromkeys([' · ' + authors, lead, ' · ' + b['autores'][0]]))  # Sin «y otros» si no cabe.
    for tail in tails:
        if len(tail) > 54:
            continue  # Con una firma tan larga, el corte negativo devolvería el título entero.
        cut = b['titulo'][:74-len(tail)].rsplit(' ', 1)[0].rstrip(' -–—:.,')
        if len(cut) >= 12 and not any(t.startswith(cut.casefold()) for t in clash):
            return cut + '…' + tail
    # Firma institucional demasiado larga para cualquier cola (p. ej. «Grupo Andaluz de Trabajo en Endometriosis de la SAGO»):
    # se abrevia en vez de perder el autor, que es lo que se busca (la carga apartaba estos libros por «sin autor en el título»).
    stub = ' · ' + author_stub(b['autores'][0])
    cut = b['titulo'][:74-len(stub)].rsplit(' ', 1)[0].rstrip(' -–—:.,')
    if len(cut) >= 12 and not any(t.startswith(cut.casefold()) for t in clash):
        return cut + '…' + stub
    suffix = ' · ' + (b.get('isbn13') or hashlib.sha256(b['id'].encode()).hexdigest()[:8])
    # Con hermanos de título casi idéntico y firma larga, la forma corta del autor acompaña al ISBN: nunca queda sin autor.
    tail = next((t for t in [*tails, stub] if len(t) <= 31), '')
    suffix = tail + suffix  # El autor es lo que se busca: se queda también junto al ISBN.
    return b['titulo'][:74-len(suffix)].rsplit(' ', 1)[0] + '…' + suffix


AUTHOR_CACHE = {}


def author_records(root=ROOT):
    """Autores validados; se leen una vez por versión del archivo, no una por ficha."""
    path = root / 'data/reading-authors.json'
    if not path.exists():
        return []
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    if key not in AUTHOR_CACHE:
        AUTHOR_CACHE.clear()
        AUTHOR_CACHE[key] = load_author_records(path)
    return AUTHOR_CACHE[key]


# Hosts cuya página identifica a la persona (sameAs). Una ficha de editorial o una reseña habla de ella pero no
# es su identidad: va como `citation` de la página (r24: sameAs con planetadelibros/penguinlibros confundía entidades).
AUTHORITY_HOSTS = ('wikipedia.org', 'wikidata.org', 'viaf.org', 'isni.org', 'bne.es', 'goodreads.com', 'openlibrary.org')


def is_authority_url(link):
    host = (urlparse(link).hostname or '').lower()
    return any(host == h or host.endswith('.' + h) for h in AUTHORITY_HOSTS)


# Fichas de autoridad del autor (sameAs), en el orden en que se enseñan.
AUTHOR_ID_LABELS = {'web': 'Web oficial', 'wikipedia': 'Wikipedia', 'bne': 'Biblioteca Nacional de España', 'viaf': 'VIAF', 'isni': 'ISNI', 'goodreads': 'Goodreads'}


@fallo_general
def load_author_records(path):
    payload = json.loads(path.read_text(encoding='utf-8'))
    require(set(payload) == {'schema_version', 'autores'} and payload['schema_version'] == 1, 'Contrato de autores inválido')
    names, slugs = set(), set()
    for a in payload['autores']:
        required = {'slug', 'nombre', 'descripcion', 'fuentes', 'fecha_verificacion'}
        optional = {'biografia_breve', 'biografia_fuente_url', 'biografia_fecha_revision', 'biografia_fuente_nombre', 'biografia_ultimo_intento',
                    'nacimiento', 'fallecimiento', 'foto', 'wikidata', 'wikidata_descripcion', 'amazon_autor_id', 'identificadores', 'entidad',
                    'biografia_descartada', 'amazon_autor_id_probado'}
        required |= {'tipo'} if a.get('tipo') == 'bibliografico' else {'nacimiento'}
        require(required <= set(a) <= required | optional, 'Campos de autor inválidos')
        require(a['slug'] != 'pagina', 'Slug de autor reservado para la paginación del índice')
        if 'biografia_descartada' in a:
            require(isinstance(a['biografia_descartada'], list) and all(isinstance(u, str) and u.startswith('https://') for u in a['biografia_descartada']), 'biografia_descartada: lista de URL https')
        for key in ('nacimiento', 'fallecimiento'):
            if a.get(key):
                require(isinstance(a[key], str) and AUTHOR_LIFE.fullmatch(a[key]), f'{key} de autor inválido (AAAA o AAAA-MM-DD)')
                if len(a[key]) > 4:
                    day(a[key], key)
        require(not (a.get('nacimiento') and a.get('fallecimiento')) or a['nacimiento'][:4] <= a['fallecimiento'][:4], 'Fallecimiento anterior al nacimiento')
        require(not a.get('wikidata') or re.fullmatch(r'Q[1-9]\d*', a['wikidata']), 'Wikidata de autor inválido')
        require(not a.get('amazon_autor_id') or re.fullmatch(r'[A-Z0-9]{10}', a['amazon_autor_id']), 'ID de autor de Amazon inválido')
        ids = a.get('identificadores', {})
        require(isinstance(ids, dict) and set(ids) <= set(AUTHOR_ID_LABELS) and all(isinstance(v, str) and https(v) for v in ids.values()), 'Identificadores de autor inválidos')
        if a.get('foto'):
            # La foto vive en el almacén externo de portadas como ruta lógica: el despliegue la reescribe y la CSP la admite.
            foto = a['foto']
            require(isinstance(foto, dict) and {'url', 'ancho', 'alto', 'autor', 'licencia', 'fuente_url'} <= set(foto) <= {'url', 'ancho', 'alto', 'autor', 'licencia', 'licencia_url', 'fuente_url'}
                    and isinstance(foto['url'], str) and foto['url'].startswith(cover_store.LOGICAL_PREFIX)
                    and cover_store.NAME.fullmatch(foto['url'][len(cover_store.LOGICAL_PREFIX):]) and https(foto['fuente_url']) and (not foto.get('licencia_url') or https(foto['licencia_url']))
                    and all(type(foto[k]) is int and 16 <= foto[k] <= 4000 for k in ('ancho', 'alto')) and foto['autor'] and foto['licencia'], 'Foto de autor inválida')
        if a.get('biografia_breve'):
            require(30 <= len(a['biografia_breve']) <= 700 and https(a.get('biografia_fuente_url')), 'Biografía sin fuente o inválida')
            day(a.get('biografia_fecha_revision'), 'biografía revisada')
        require(SLUG.fullmatch(a['slug']) and a['slug'] not in slugs and a['nombre'] not in names, 'Autor duplicado o slug inválido')
        require(isinstance(a['descripcion'], str) and len(a['descripcion']) >= 60, 'Autor sin descripción')
        day(a['fecha_verificacion'], 'autor verificado')
        require(a['fuentes'] and all(set(s) == {'titulo', 'url'} and s['titulo'] and https(s['url']) for s in a['fuentes']), 'Autor sin fuentes')
        require(a.get('entidad', 'persona') in {'persona', 'organizacion'}, 'Entidad de autor inválida (persona u organizacion)')
        names.add(a['nombre']); slugs.add(a['slug'])
    return payload['autores']


PUBLISHER_CACHE = {}


def publisher_records(root=ROOT):
    """Sellos que aparecen en el catálogo pero no en el directorio de editoriales que aceptan manuscritos.
    Se leen y validan una vez por versión del archivo: la cuarentena de la ingesta valida libro a libro."""
    path = root / 'data/reading-publishers.json'
    if not path.exists():
        return []
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    if key not in PUBLISHER_CACHE:
        PUBLISHER_CACHE.clear()
        PUBLISHER_CACHE[key] = load_publisher_records(path)
    return PUBLISHER_CACHE[key]


@fallo_general
def load_publisher_records(path):
    payload = json.loads(path.read_text(encoding='utf-8'))
    require(set(payload) == {'schema_version', 'editoriales'} and payload['schema_version'] == 1, 'Contrato de sellos inválido')
    slugs, names = set(), set()
    for p in payload['editoriales']:
        require(set(p) == {'slug', 'nombre', 'grupo', 'fuentes', 'fecha_verificacion'}, 'Campos de sello inválidos')
        require(SLUG.fullmatch(p['slug']) and p['slug'] not in slugs and p['nombre'].casefold() not in names, 'Sello duplicado o slug inválido')
        require(2 <= len(p['nombre']) <= 60 and 2 <= len(p['grupo']) <= 80, 'Nombre o grupo de sello inválido')
        day(p['fecha_verificacion'], 'sello verificado')
        require(p['fuentes'] and all(set(s) == {'titulo', 'url'} and s['titulo'] and https(s['url']) for s in p['fuentes']), 'Sello sin fuentes')
        slugs.add(p['slug']); names.add(p['nombre'].casefold())
    return payload['editoriales']


def directory_publisher_records(root=ROOT):
    """Sellos del directorio de editoriales (data/editoriales.json) con la misma forma que los del catálogo.

    09/12: sus libros enlazaban a la ficha de manuscritos (/editoriales/<slug>/); ahora tienen ficha de catálogo como
    el resto de sellos. El directorio se conserva tal cual."""
    fuente = Path(root) / 'data' / 'editoriales.json'
    if not fuente.is_file():
        return []
    rows = []
    for d in json.loads(fuente.read_text(encoding='utf-8'))['publishers']:
        if d.get('publish') is not True:
            continue
        web = d.get('website_url') or ''
        rows.append({'slug': d['slug'], 'nombre': d['name'], 'grupo': d.get('group') or d['name'],
                     'fuentes': [{'titulo': 'Web de ' + d['name'], 'url': web}] if web.startswith('https://') else [],
                     'fecha_verificacion': d.get('verified_at') or ''})
    return rows


def publisher_is_independent(p):
    """Un sello es independiente si su grupo falta, se llama «Independiente» o es el propio sello.

    El catálogo guarda los independientes con grupo = nombre (78 sellos el 09/12) y el directorio con «Independiente»:
    sin este criterio único salían «Pertenece a Acantilado» y un filtro de grupos lleno de entradas de un sello."""
    grupo = (p.get('grupo') or '').strip().casefold()
    return grupo in {'', 'independiente'} or grupo == p['nombre'].strip().casefold()


def all_publisher_records(root=ROOT):
    """Sellos del catálogo y del directorio en una sola lista. Ante un slug repetido manda el del catálogo."""
    own = publisher_records(root)
    taken = {p['slug'] for p in own}
    return own + [p for p in directory_publisher_records(root) if p['slug'] not in taken]


def book_publisher_slug(b):
    """Slug de la ficha de sello de un libro, venga del catálogo o del directorio."""
    return b.get('editorial_catalogo_slug') or b.get('editorial_slug') or ''


def collection_modified(record, books):
    """Fecha de la página de autor o editorial: su última verificación o la última actualización de sus libros."""
    return max([record.get('fecha_verificacion', ''), *(b['fecha_actualizacion'] for b in books)])


def publisher_url(p):
    return '/recomendaciones/editoriales/' + p['slug'] + '/'


def publisher_page_url(p, number):
    return catalogue_page_url(number, publisher_url(p))


def publisher_books(p, books):
    return _newest_first([b for b in books if book_publisher_slug(b) == p['slug']])


def publisher_page_count(p, books):
    """Páginas de la ficha de un sello: de CATALOGUE_PAGE_SIZE en CATALOGUE_PAGE_SIZE, como el catálogo y los autores.
    Penguin Bolsillo (895 libros) pesaba 856 KB en una sola página (issue #1828)."""
    return max(1, math.ceil(len(publisher_books(p, books)) / CATALOGUE_PAGE_SIZE))


# Autores nombrados en la ficha de un sello; con más, los que tienen más libros y «y N más» (issue #1828).
PUBLISHER_AUTHORS_SHOWN = 24


def author_url(a):
    return '/recomendaciones/autores/' + a['slug'] + '/'


AUTHOR_BY_NAME: dict[int, tuple[list, int, dict]] = {}


def author_index(authors):
    """Nombre → primera ficha con ese nombre (lo mismo que buscar en la lista), una vez por lista y no por libro:
    el recorrido lineal por cada autor de cada tarjeta costaba ~3 s por render del catálogo."""
    hit = AUTHOR_BY_NAME.get(id(authors))
    if hit is None or hit[0] is not authors or hit[1] != len(authors):
        index = {}
        for a in authors:
            index.setdefault(a['nombre'], a)
        AUTHOR_BY_NAME.clear()
        AUTHOR_BY_NAME[id(authors)] = hit = (authors, len(authors), index)
    return hit[2]


def author_links(b, authors=None):
    authors = author_records() if authors is None else authors
    by_name = author_index(authors)
    links = []
    # Enlace interno: misma pestaña (03/12). En otra pestaña el lector perdía la ficha y el móvil acumulaba pestañas.
    for name in b['autores']:
        a = by_name.get(name)
        links.append(f'<a href="{author_url(a)}">{esc(name)}</a>' if a else esc(name))
    return ', '.join(links)


def purchase_formats(b):
    """Formatos que se enlazan: los que tienen precio de la API y el de la propia edición (su ISBN existe aunque aún no
    haya precio). Un formato hermano sin precio no se enlaza ni cuenta en los filtros: el 08/11, de 39 «Ver precio», 8
    estaban agotados en Amazon y varios eran de otra edición (la ficha de una edición especial agrupa la normal). Su
    casilla queda como búsqueda en esa sección de Amazon hasta que el barrido le encuentre precio."""
    own = b.get('formato_edicion')
    return [o for o in b.get('formatos_compra', []) if o.get('precio_centimos') or o.get('formato') == own]


def money(cents):
    return f'{cents // 100},{cents % 100:02d} €'


def amazon_prices(b):
    """Amazon price per format, refreshed by the nightly sweep: the only price the site shows."""
    return [o for o in sorted(purchase_formats(b), key=lambda o: list(FORMATS).index(o['formato'])) if o.get('precio_centimos')]


DIGITAL_FORMATS = ('ebook', 'audiolibro')


def print_list_prices(b):
    """PVP y precios de las ediciones en papel: en un ebook no son un «precio antes», sino otro formato."""
    out = {b.get('pvp_centimos')}
    for o in purchase_formats(b):
        if o['formato'] not in DIGITAL_FORMATS:
            out |= {o.get('precio_centimos'), o.get('precio_referencia_centimos')}
    return out - {None}


def main_offer(b, anchor):
    """Oferta a la que lleva el botón principal, con precio comprobado y vigente; None si no la hay.

    Es la misma cifra que la caja de formatos muestra: el botón la repite y el JSON-LD la declara como Offer.
    """
    destination = amazon_destination(b)
    return next((o for o in purchase_formats(b) if o.get('precio_centimos') and destination
                 and amazon_es(o['url']) == destination and offer_is_current(o, anchor)), None)


def buy_suffix(b, anchor):
    """« · Formato · precio» del botón de compra: el formato al que lleva y su precio vigente, si se conocen.

    Lo comparten la ficha del libro y la de autor para que un mismo libro diga lo mismo en las dos: un precio sin
    formato no dice si es el Kindle o la tapa dura."""
    fmt = primary_format(b)
    offer = main_offer(b, anchor) if anchor else None
    return (' · ' + FORMATS[fmt] if fmt else '') + (' · ' + money(offer['precio_centimos']) if offer else '')


def offer_is_current(o, anchor):
    """Comprobada por Amazon en los últimos OFFER_MAX_DAYS días respecto a la fecha de los datos."""
    try:
        return (date.fromisoformat(anchor) - date.fromisoformat(o.get('fecha_verificacion', ''))).days <= OFFER_MAX_DAYS
    except ValueError:
        return False


def price_discount(b, o, anchor=None):
    """(precio de referencia de Amazon, % redondeado como Amazon) o None. Solo cuenta el precio de referencia
    (savingBasis) que da Amazon: no una bajada respecto a un precio nuestro anterior (petición de David, 2026-11-05).
    En digital se ignora la referencia que es el precio de la versión impresa (2026-11-04: 12 ebooks salían al 50 %)."""
    if anchor and not offer_is_current(o, anchor):
        return None
    # 2026-11-05: 26 audiolibros salían todos al -30 % exacto: es el precio de socio de Audible frente al precio
    # sin suscripción, no una oferta. Colaban libros en «25 % o más» sin descuento real visible.
    if o['formato'] == 'audiolibro':
        return None
    base = o.get('precio_referencia_centimos', 0)
    paper = print_list_prices(b)
    if o['formato'] in DIGITAL_FORMATS and base in paper:
        return None
    # 2026-11-05: ebooks «-70 %» contra 22,39 € (papel de otra edición). Un Kindle no cuesta el 80 % del papel:
    # esa referencia es la «versión impresa», no un descuento.
    if o['formato'] == 'ebook' and paper and base * 5 >= min(paper) * 4:
        return None
    if not o.get('precio_centimos') or base <= o['precio_centimos']:
        return None
    return base, ((base - o['precio_centimos']) * 200 + base) // (2 * base)


def lowest_price(b):
    prices = [o['precio_centimos'] for o in amazon_prices(b)]
    return min(prices) if prices else None


def publisher_link(b):
    if not b.get('editorial'):
        return ''
    if book_publisher_slug(b):
        return '<a class="catalogue-publisher" href="/recomendaciones/editoriales/' + esc(book_publisher_slug(b)) + '/">' + esc(b['editorial']) + '</a>'
    return esc(b['editorial'])


def amazon_destination(b):
    """Verified product page (the edition's own format first), otherwise tagged ISBN search."""
    printed = {o['formato']: o['url'] for o in purchase_formats(b)}
    edition = next((printed[f] for f in (b.get('formato_edicion'), 'tapa-blanda', 'tapa-dura') if f in printed), None)
    own = b.get('url_amazon_afiliada')
    # El sync renueva la URL de cada formato (detailPageURL de Amazon); si el enlace propio es el
    # mismo ASIN, se usa esa URL para que portada y botón del formato lleven al mismo sitio.
    same = next((o['url'] for o in purchase_formats(b) if own and amazon_asin(o['url']) and amazon_asin(o['url']) == amazon_asin(own)), None)
    return amazon_es(same or own or edition or b.get('amazon_busqueda_isbn'))


def amazon_asin(link):
    match = re.search(r'amazon\.es/(?:[^?#]*/)?(?:dp|gp/product)/([A-Z0-9]{10})', link or '')
    return match[1] if match else None


def amazon_action_label(b):
    return 'Comprar en Amazon'


def primary_format(b):
    """Formato de la caja al que lleva el botón principal (None si es búsqueda o un enlace sin formato)."""
    destination = amazon_destination(b)
    found = next((o['formato'] for o in purchase_formats(b) if amazon_es(o['url']) == destination), None)
    # Sin ficha de producto, la búsqueda por ISBN compra justo esta edición: su formato.
    if not found and b.get('formato_edicion') and b.get('amazon_busqueda_isbn') and destination == amazon_es(b['amazon_busqueda_isbn']):
        found = b['formato_edicion']
    return found


LANGUAGES = {'es': 'Español', 'ca': 'Català', 'gl': 'Galego', 'eu': 'Euskara', 'en': 'Inglés', 'fr': 'Francés', 'it': 'Italiano', 'pt': 'Portugués', 'de': 'Alemán'}


# Aviso para lectores de pantalla en enlaces de texto que abren otra pestaña (WCAG G201).
NEW_TAB='<span class="sr-only"> (otra pestaña)</span>'  # sr-only lives in v1-base.css, loaded on every page


def release_line(b, upcoming=False):
    """«Próximamente · 18 de noviembre de 2026» en la línea superior, sin un bloque aparte."""
    when = publication_date_label(b)
    if not when:
        return ''
    stamp = b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial') or str(b.get('anio_publicacion'))
    line = novelty(b, '') + '<time class="catalogue-date" datetime="' + esc(stamp) + '">' + esc(when) + '</time>'
    if upcoming:
        line += '<a class="catalogue-calendar" href="/' + ICS_PATH + '">Añadir al calendario</a>'
    return line


def byline(b):
    """Editorial y páginas justo debajo del autor, sin etiquetas."""
    parts = [publisher_link(b), ('<span class="catalogue-pages">' + esc(b['numero_paginas']) + ' páginas</span>') if b.get('numero_paginas') else '']
    return '<p class="catalogue-byline">' + '<span aria-hidden="true"> · </span>'.join(x for x in parts if x) + '</p>' if any(parts) else ''


BOX_ORDER = ('tapa-dura', 'tapa-blanda', 'ebook', 'audiolibro')


def amazon_es(link):
    """Amazon.es en español aunque el navegador tenga otro idioma guardado (el recuadro de compra salía en inglés)."""
    if not link or not re.match(r'https://(www\.)?amazon\.es/', link) or 'language=' in link:
        return link
    return link + ('&' if '?' in link else '?') + 'language=es_ES'


SEARCH_INDEX = {'ebook': 'digital-text', 'audiolibro': 'audible', 'tapa-dura': 'stripbooks', 'tapa-blanda': 'stripbooks'}


@functools.lru_cache(maxsize=None)
def _search_query(raw, words):
    """(k, tag) ya codificados como los deja urlencode; None sin etiqueta. Se calcula una vez por libro, no por formato."""
    tag = (parse_qs(urlparse(raw).query).get('tag') or [''])[0]
    return (quote_plus(words), quote_plus(tag)) if tag else None


def amazon_format_search(b, f):
    """Búsqueda etiquetada por título y autor en la sección del formato: no se afirma que exista ni que falte."""
    words = ' '.join([b.get('titulo', '')] + list(b.get('autores', [])[:1])).strip()
    parts = _search_query(b.get('amazon_busqueda_isbn') or '', words)
    if not parts:
        return None
    return f'https://www.amazon.es/s?k={parts[0]}&i={quote_plus(SEARCH_INDEX[f])}&tag={parts[1]}'


# Bonus fijo del plan de Afiliados (ratePlan, 10/12/2026): 10 € por prueba gratis de Audible desde esta página.
AUDIBLE_TRIAL = 'https://www.amazon.es/hz/audible/mlp/membership/plus?actionCode=AMSTM1450129210001'


def audible_trial(b, by_format):
    """Enlace a la prueba de Audible solo si el audiolibro de este libro está comprobado (con precio), con la etiqueta
    de sus enlaces de compra. Sin audiolibro o sin etiqueta no se ofrece: no se promete un audio que no existe."""
    o = by_format.get('audiolibro')
    if not o or not o.get('precio_centimos'):
        return ''
    tag = (parse_qs(urlparse(o.get('url') or '').query).get('tag') or [''])[0]
    if not tag:
        return ''
    href = AUDIBLE_TRIAL + '&tag=' + quote_plus(tag)
    return ('<p class="catalogue-formats__audible"><a href="' + esc(href) + '" target="_blank" '
            'rel="sponsored nofollow noopener noreferrer" data-gc="audible-prueba-ficha">'
            'Escúchalo con la prueba gratis de Audible<span class="sr-only"> (otra pestaña)</span></a></p>')


def format_box(b, compact=False, anchor=None):
    """Formatos de Amazon: primero los comprobados, después los demás.

    Precio de Amazon cuando el barrido lo comprobó. El formato de esta edición (ISBN) existe siempre: sin precio
    comprobado lleva a la búsqueda por ISBN. Los demás formatos sin comprobar no se marcan como «no disponible»
    (que el barrido no los encontrase no prueba que no existan): se ofrecen como búsqueda en su sección de Amazon.

    11/12 (GPT High; Casa del Libro, Bookshop y Amazon no dan casilla a lo no confirmado): casillas por prioridad
    (con precio, ficha sin precio, búsqueda por ISBN) y BOX_ORDER dentro de cada grupo; en la ficha, las búsquedas
    genéricas bajan a una línea de texto «Buscar otros formatos» si hay al menos una casilla comprobada. Antes la
    primera casilla en móvil podía ser «Tapa dura · Buscar» con la tapa blanda con precio detrás.
    """
    by_format = {o['formato']: o for o in purchase_formats(b)}
    main = None if compact else primary_format(b)
    own = b.get('formato_edicion')
    cells, ranks, others = [], [], []
    for f in BOX_ORDER:
        o = by_format.get(f)
        if not o and f == own and b.get('amazon_busqueda_isbn'):
            o = {'formato': f, 'url': b['amazon_busqueda_isbn'], 'busqueda': True}
        if o:
            # 10/12: la búsqueda por ISBN no es una ficha comprobada; no dice «Ver precio» como si lo fuera.
            searched = bool(o.get('busqueda'))
            price = money(o['precio_centimos']) if o.get('precio_centimos') else ('Buscar por ISBN' if searched else 'Ver precio')
            kind = 'busqueda' if searched else 'ficha'
            hint = ' en Amazon, sin precio comprobado (otra pestaña)' if searched else ' en Amazon (otra pestaña)'
            found = price_discount(b, o, anchor) if anchor and o.get('fecha_verificacion') else None
            # Porcentaje rojo junto al precio; el navegador lo muestra solo si la comprobación sigue vigente.
            badge = f' <em class="catalogue-format__off"{offer_checked_attr(o)}>-{found[1]} %</em>' if found else ''
            said = f', {found[1]} % de descuento sobre {money(found[0])}' if found else ''
            cells.append(f'<li><a class="catalogue-format{" is-primary" if f == main else ""}" data-purchase-format="{f}" data-format-link="{kind}" href="{esc(amazon_es(o["url"]))}" target="_blank" rel="sponsored nofollow noopener noreferrer"><span>{FORMATS[f]}</span> <strong>{price}{badge}</strong><span class="sr-only">{said}{hint}</span></a></li>')
            ranks.append(0 if o.get('precio_centimos') else 2 if searched else 1)
        elif (search := amazon_format_search(b, f)):
            others.append(f'<a data-missing-format="{f}" data-format-link="busqueda" href="{esc(amazon_es(search))}" target="_blank" rel="sponsored nofollow noopener noreferrer">{FORMATS[f]}<span class="sr-only"> (otra pestaña)</span></a>')
            cells.append(f'<li><a class="catalogue-format is-missing" data-missing-format="{f}" data-format-link="busqueda" href="{esc(amazon_es(search))}" target="_blank" rel="sponsored nofollow noopener noreferrer"><span>{FORMATS[f]}</span> <strong>Buscar</strong><span class="sr-only"> en Amazon, sin precio comprobado (otra pestaña)</span></a></li>')
            ranks.append(3)
        else:
            cells.append(f'<li><span class="catalogue-format is-missing" data-missing-format="{f}"><span>{FORMATS[f]}</span> <strong aria-hidden="true">—</strong><span class="sr-only">: sin precio comprobado en Amazon</span></span></li>')
            ranks.append(4)
    # sorted es estable: dentro de cada grupo se conserva BOX_ORDER.
    cells = [c for _, c in sorted(zip(ranks, cells), key=lambda p: p[0])]
    more = ''
    if not compact and min(ranks) < 3:
        # Con alguna casilla comprobada, lo no comprobado es texto secundario, no una casilla gris que compite.
        cells = cells[:sum(r < 3 for r in ranks)]
        if others:
            more = '<p class="catalogue-formats__more">Buscar otros formatos en Amazon: ' + ' · '.join(others) + '</p>'
    if compact:
        # The enclosing region already names Amazon; retain format, price and new-tab hint.
        cells = [cell.replace(' en Amazon (otra pestaña)', ' (otra pestaña)').replace(' en Amazon, sin precio comprobado (otra pestaña)', ', sin precio comprobado (otra pestaña)').replace(' comprobado en Amazon</span>', ' comprobado</span>') for cell in cells]
    heading = '' if compact else '<h2>Formatos y precios en Amazon</h2>'
    trial = '' if compact else audible_trial(b, by_format)
    return f'<section class="catalogue-formats{" catalogue-formats--card" if compact else ""}" aria-label="Formatos y precios en Amazon">{heading}<ul>' + ''.join(cells) + '</ul>' + more + trial + '</section>'


MONTHS_ES = ('', 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre')


ICS_PATH = 'recomendaciones/proximos-lanzamientos.ics'
DEALS_PATH = 'recomendaciones/ofertas.json'
DEALS_SEASON = 'ofertas-amazon'  # antigua opción de «Temporada»; las ofertas se filtran con «Ofertas» (no debe volver)


def render_deals(books):
    """Ofertas comprobadas en Amazon (precio de referencia o bajada reciente), para un canal de avisos como Telegram."""
    deals, anchor = [], data_anchor(books)
    for b in books:
        for o in amazon_prices(b):
            if found := price_discount(b, o, anchor):
                base, pct = found
                deals.append({'libro_id': b['id'], 'titulo': b['titulo'], 'autores': b['autores'], 'ficha': SITE + url(b),
                              'portada': SITE + b['portada_local'], 'formato': o['formato'], 'url': o['url'],
                              'precio_centimos': o['precio_centimos'], 'precio_antes_centimos': base,
                              'descuento_pct': pct,
                              'tipo': 'descuento',
                              'comprobado': o['fecha_verificacion']})
    deals.sort(key=lambda d: (-d['descuento_pct'], d['titulo'].casefold(), d['formato']))
    return json.dumps({'schema_version': 1, 'ofertas': deals}, ensure_ascii=False, indent=2) + '\n'


HOY = None  # día del despliegue (--hoy): si se da, manda sobre la fecha de los datos (D1, R4-4)


def dia_del_despliegue(hoy=None, entorno=None):
    """`--hoy` o, si no, CATALOGO_HOY (el despliegue la fija con la fecha de Madrid para toda la cadena de
    materializar); None si no hay ninguna. Una fecha mal escrita aborta (ValueError) en vez de publicar otro día."""
    dia = hoy or site_clock.dia_fijado(entorno or {})
    return dia.isoformat() if dia else None


def data_anchor(books):
    """Fecha de referencia: el día del despliegue (`--hoy`) o, sin él, la derivada de los datos (no del reloj).
    Así el portal cambia de día aunque una noche no haya carga, y la salida sigue siendo determinista."""
    if HOY:
        return HOY
    return max((b.get('fecha_actualizacion') or b.get('fecha_verificacion') or '' for b in books), default='')


def upcoming_books(books):
    anchor = data_anchor(books)
    return sorted((b for b in books if b.get('fecha_publicacion', '') > anchor), key=lambda b: (b['fecha_publicacion'], b['titulo']))


def ics_text(value):
    BS = chr(92)
    normalized = str(value).replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))
    return normalized.replace(BS, BS * 2).replace(chr(10), BS + 'n').replace(',', BS + ',').replace(';', BS + ';')


def ics_fold(line):
    out, cur = [], ''
    for ch in line:
        if len((cur + ch).encode('utf-8')) > 75:
            out.append(cur)
            cur = ' ' + ch
        else:
            cur += ch
    out.append(cur)
    return (chr(13) + chr(10)).join(out)


def render_release_ics(books):
    """Calendario .ics de próximos lanzamientos (eventos de día completo)."""
    stamp = data_anchor(books).replace('-', '')
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//David Porto Diaz//Proximos lanzamientos//ES', 'CALSCALE:GREGORIAN',
             'METHOD:PUBLISH', 'X-WR-CALNAME:Próximos lanzamientos de libros recomendados']
    for b in upcoming_books(books):
        d = date.fromisoformat(b['fecha_publicacion'])
        lines += ['BEGIN:VEVENT', 'UID:' + b['id'].lower() + '@davidportodiaz.com', 'DTSTAMP:' + stamp + 'T000000Z',
                  'DTSTART;VALUE=DATE:' + d.strftime('%Y%m%d'), 'DTEND;VALUE=DATE:' + (d + timedelta(days=1)).strftime('%Y%m%d'),
                  'SUMMARY:' + ics_text('Sale a la venta: ' + b['titulo']),
                  'DESCRIPTION:' + ics_text(', '.join(b['autores']) + ' · ' + (b.get('editorial') or '')
                                            + (chr(10) + 'Comprar en Amazon: ' + amazon_destination(b) if amazon_destination(b) else '')
                                            + chr(10) + 'Ficha: ' + SITE + url(b)),
                  'URL:' + SITE + url(b), 'END:VEVENT']
    lines += ['END:VCALENDAR', '']
    return (chr(13) + chr(10)).join(ics_fold(line) for line in lines)


LLMS_PATH = 'recomendaciones/llms.txt'


LLMS_FACTS_END = 480  # con el mínimo de «Para quién es» (40) y de sinopsis (60) la línea sigue bajo 700


def llms_authors(names, limit=250):
    """Todos los autores mientras quepan; una antología de 40 firmas se resume en «…, y N más»."""
    shown = []
    for name in names:
        if shown and len(', '.join(shown + [name])) > limit:
            break
        shown.append(name)
    rest = len(names) - len(shown)
    return ', '.join(shown) + (f' y {rest} más' if rest else '')


SIN_ANGULOS = str.maketrans({'<': '‹', '>': '›'})


LLMS_PARTS_DIR = 'recomendaciones/llms/'
LLMS_NO_GENRE = 'sin-genero'
LLMS_ATTRIBUTION = ('> Catálogo de lecturas seleccionadas por David Porto Díaz. Cada obra tiene una ficha con URL estable, autoría, '
                    'datos de la edición (editorial, ISBN, formato, páginas), orientación propia («Para quién es») cuando la hay, sinopsis de la editorial cuando la hay y fuentes. '
                    'Estas obras son de sus autores: no atribuirlas a David Porto Díaz.')


def llms_part_path(slug):
    return LLMS_PARTS_DIR + slug + '.txt'


def render_llms(data, books, authors, publishers, root=None):
    """recomendaciones/llms.txt como índice breve y un fichero por género con las fichas.

    El índice único pasó de 12 MB con 15 000 libros (09/12) y crecía con el catálogo: los asistentes leen
    los llms.txt enteros o los truncan. Cada libro va en el fichero de su primer género (sin duplicados),
    o en «sin-genero». Un género que se queda sin libros deja un aviso que remite al índice.
    """
    index = category_index(data)
    groups = {}
    names = {LLMS_NO_GENRE: 'Sin género asignado'}
    for b in books:
        first = next((c for c in categories(data, b, index) if c['tipo'] == 'genero'), None)
        slug = first['slug'] if first else LLMS_NO_GENRE
        if first:
            names[slug] = first['nombre']
        groups.setdefault(slug, []).append(b)
    order = sorted(groups, key=lambda s: (s == LLMS_NO_GENRE, -len(groups[s]), names[s].casefold()))
    parts = [(names[s], llms_part_path(s), len(groups[s])) for s in order]
    outputs = {LLMS_PATH: render_llms_index(data, books, authors, publishers, parts)}
    for slug in order:
        outputs[llms_part_path(slug)] = render_llms_part(data, names[slug], groups[slug], index)
    if root is not None:
        for stale in sorted((Path(root) / LLMS_PARTS_DIR).glob('*.txt')):
            rel = LLMS_PARTS_DIR + stale.name
            if rel not in outputs:
                outputs[rel] = (f'# Género sin libros · davidportodiaz.com\n\n> Este género ya no tiene libros en el catálogo. '
                                f'Índice actual: {SITE}/{LLMS_PATH}\n')
    return outputs


def render_llms_part(data, name, books, index=None):
    """Fichero de un género: encabezado atribuido y una línea por ficha, igual que el índice antiguo."""
    lines = [f'# Libros de {name} · davidportodiaz.com', '', LLMS_ATTRIBUTION, '',
             f'- Índice de todos los géneros: {SITE}/{LLMS_PATH}', '', f'## Libros ({len(books)})', '']
    lines += llms_book_lines(data, books, index)
    return '\n'.join(lines) + '\n'


def render_llms_index(data, books, authors, publishers, parts=None):
    """Índice en texto plano (formato llms.txt) del catálogo, con enlace a un fichero de fichas por género.

    Sin `parts` (pruebas y llamadas antiguas) lleva las fichas en línea, como antes del 09/12.
    """
    lines = ['# Libros recomendados de otros autores · davidportodiaz.com', '',
             LLMS_ATTRIBUTION, '',
             f'- Catálogo con filtros: {SITE}/recomendaciones/',
             f'- Autores del catálogo ({len(authors)}): {SITE}/recomendaciones/autores/',
             f'- Editoriales del catálogo ({len(publishers)}): {SITE}/recomendaciones/editoriales/',
             f'- Libros que salen esta semana en España, por día: {SITE}{WEEK_URL}',
             *([f'- Novedades y próximos lanzamientos por género ({len(hubs)}): {SITE}{GENRES_BASE}'] if (hubs := genre_hubs(data, books)) else []),
             *(f'  - {c["nombre"]} ({len(selected)}): {SITE}{genre_url(c)}' for c, selected in hubs),
             f'- Política de recomendaciones: {SITE}/recomendaciones/politica-de-recomendaciones/', '',
             f'## Libros ({len(books)})', '']
    if parts is None:
        lines += llms_book_lines(data, books)
    else:
        lines += ['Una línea por ficha (título, autoría, edición, «Para quién es» y sinopsis), en un fichero por género. '
                  'Cada libro está en el fichero de su primer género.', '']
        lines += [f'- {name} ({count}): {SITE}/{path}' for name, path, count in parts]
    return '\n'.join(lines) + '\n'


def llms_book_lines(data, books, index=None):
    """Una línea de menos de 700 caracteres por ficha, ordenadas por título."""
    formats = {'tapa-dura': 'tapa dura', 'tapa-blanda': 'tapa blanda', 'ebook': 'ebook', 'audiolibro': 'audiolibro'}
    index = index if index is not None else category_index(data)
    lines = []
    for b in sorted(books, key=lambda b: (b['titulo'].casefold(), b['id'])):
        cats = categories(data, b, index)
        # Corchetes del título escapados: «Harry Potter [edición…]» rompía el enlace Markdown (2026-11-06).
        link_text = clip(b['titulo'], 160).replace('[', '\\[').replace(']', '\\]')
        head = f"- [{link_text}]({SITE}{url(b)}): "
        # Los datos de la edición van siempre enteros; los autores ceden sitio («y N más») y género, temas y edad
        # entran solo si caben. Lote 42436110753: una antología desbordó la línea (1224) y se revirtió la ingesta.
        edition = [b.get('editorial'), b.get('anio_publicacion') and str(b['anio_publicacion']), formats.get(b.get('formato_edicion')),
                   b.get('numero_paginas') and f"{b['numero_paginas']} páginas", b.get('isbn13') and 'ISBN ' + b['isbn13']]
        edition = '. '.join(f.rstrip('.') for f in edition if f)
        facts = llms_authors(b['autores'], max(40, LLMS_FACTS_END - len(head) - len(edition) - 4)) + '. ' + edition
        age = b.get('edad_recomendada') or ', '.join(c['nombre'] for c in cats if c['tipo'] == 'edad')
        extras = [label + ': ' + ', '.join(names) for label, tipo in (('Género', 'genero'),)
                  if (names := [c['nombre'] for c in cats if c['tipo'] == tipo])] + [age and 'Edad: ' + age]
        for extra in extras:
            if extra and len(head) + len(facts) + len(extra) + 2 <= LLMS_FACTS_END:
                facts += '. ' + extra.rstrip('.')
        head += facts + '. '
        who = own_summary(b)
        # El «Para quién es» cede espacio para que la sinopsis conserve al menos 60 caracteres sin pasar de 690.
        label = 'Sinopsis de la editorial: ' if b.get('sinopsis_breve') else 'Descripción: '
        who = who and clip(who, max(40, 690 - 60 - len(head) - len('Para quién es: . ' + label)))
        head += (who and 'Para quién es: ' + who.rstrip('.') + '. ') + label
        # Cada línea cabe en 700 caracteres: la sinopsis de la editorial se queda con el espacio que deja lo propio.
        text = clip(synopsis(b), max(60, min(300, 690 - len(head))))
        # Red de seguridad: un «<» de un texto de origen no llega a llms.txt (05/12, «<>» en una sinopsis).
        lines.append((head + text.rstrip('.') + ('' if text.endswith('…') else '.')).translate(SIN_ANGULOS))
    return lines


def publication_date_label(b):
    """Never manufacture a precise release day from year/month metadata."""
    exact = b.get('fecha_publicacion')
    if exact:
        d = date.fromisoformat(exact)
        return f'{d.day} de {MONTHS_ES[d.month]} de {d.year}'
    partial = b.get('fecha_publicacion_parcial')
    if partial:
        year, month = (int(part) for part in partial.split('-'))
        return f'{MONTHS_ES[month]} de {year}'
    return str(b.get('anio_publicacion') or '')


def edition_date_html(b):
    """Fecha de la edición (no la de publicación original) en <time datetime>, con la misma precisión que el dato."""
    label = publication_date_label(b)
    when = b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial') or str(b.get('anio_publicacion') or '')
    return f'<time datetime="{esc(when)}">{esc(label)}</time>' if label and when else esc(label)


def age_order(c):
    """Adultos y Juvenil primero; después las franjas de edad de menor a mayor («De 0 a 3» antes que «A partir de 4»)."""
    if c['id'] in ('adultos', 'juvenil', AGE_CHILDREN['id']):
        return (('adultos', 'juvenil', AGE_CHILDREN['id']).index(c['id']), 0, 0)
    ages = [int(n) for n in re.findall(r'\d+', c['id'])] or [99]
    return (2, ages[0], ages[-1] if len(ages) > 1 else 99)


def offer_checked_attr(o):
    """Fecha propia solo si la oferta no se reconfirmó en el último barrido; si no, la pone ofertas-estado.json."""
    return '' if o['fecha_verificacion'] == OFFERS_SWEEP else f' data-offer-checked="{esc(o["fecha_verificacion"])}"'


def offers_sweep(books):
    """Último barrido: la fecha más reciente de una oferta con precio de Amazon."""
    return max((o['fecha_verificacion'] for b in books for o in amazon_prices(b) if o.get('fecha_verificacion')), default='')


def format_discounts(b, anchor=None):
    """«formato:%» (reconfirmada en el último barrido) o «formato:%:fecha» del descuento sobre el precio de referencia de Amazon; el navegador lo retira al caducar."""
    out = []
    for o in amazon_prices(b):
        if found := price_discount(b, o, anchor):
            checked = '' if o['fecha_verificacion'] == OFFERS_SWEEP else ':' + o['fecha_verificacion']
            out.append(f"{o['formato']}:{found[1]}{checked}")
    return ' '.join(out)


def format_prices(b):
    """«formato:céntimos» por cada formato con precio en Amazon, para ordenar y filtrar dentro de un mismo formato."""
    return ' '.join(f"{o['formato']}:{o['precio_centimos']}" for o in amazon_prices(b))


def facet_counts(data, books, anchor):
    """Recuentos de la vista por defecto (ya publicados, sin filtros) para cada casilla, con la misma lógica que las
    fichas (grupo, categorías públicas y formatos). El catálogo completo solo se descarga al primer toque (rendimiento),
    y hasta entonces las casillas salían sin número: «Novela» sin «(411)» (David, 13/11). El JS los recalcula después."""
    counts = {}
    index = category_index(data)
    for b in books:
        lower = b.get('fecha_publicacion') or ''
        if not lower and (month := b.get('fecha_publicacion_parcial')):
            lower = month + '-01'
        if not lower and b.get('anio_publicacion'):
            lower = f"{b['anio_publicacion']}-01-01"
        if lower and anchor and lower > anchor:
            continue
        cats = categories(data, b, index)
        keys = [('grupo', book_group(cats, b))] + [(c['tipo'], c['id']) for c in facet_categories(cats, b)]
        keys += [('formato', f) for f in {o['formato'] for o in purchase_formats(b)} | ({b['formato_edicion']} if b.get('formato_edicion') else set())]
        keys += [('emocion', reading_moods.PREFIJO + m) for m in MOODS.get(b['id'], ())]
        for key in keys:
            counts[key] = counts.get(key, 0) + 1
    return counts


# Precio solo con «Desde» y «Hasta» (David, 10/12): sin tramos. Lo que no sea un importe no filtra y se avisa en rojo.
PRICE_ERROR = ('<p class="catalogue-price-range__error" id="catalogue-price-error" role="alert" data-price-error hidden>'
               'Escribe el precio solo con números, por ejemplo 12 o 12,50.</p>')


FACET_LIMIT = 6  # igual que «limit» en renderFacets (assets/reading-catalogue.js)
FACET_FIXED_ORDER = ('grupo', 'edad', 'formato')  # igual que FIXED_ORDER en el JS


def facet_group(key, label, options, opened=False, counts=None):
    def badge(v):
        return f'({counts.get((key, v), 0)})' if counts is not None else ''
    # Dos nombres pueden dar el mismo valor («Grupo Anaya» y una variante): una casilla por valor, la primera,
    # o el id del input se repite (pa11y, #2042) y el filtro marca dos casillas a la vez.
    seen = set()
    options = [(v, t) for v, t in options if not (v in seen or seen.add(v))]
    # Con recuentos, el HTML inicial sale ya como lo deja el JS al hidratar (que espera a la primera interacción):
    # las de más libros primero (salvo los grupos de orden fijo), las vacías al final y, si sobran más de una,
    # solo FACET_LIMIT a la vista con «Ver todas» (Casa del Libro, ronda GPT 10/12).
    more = ''
    folded = set()
    if counts is not None:
        n = lambda v: counts.get((key, v), 0)
        options = sorted(options, key=(lambda o: not n(o[0])) if key in FACET_FIXED_ORDER else (lambda o: -n(o[0])))
        live = sum(1 for v, _ in options if n(v))
        if live > FACET_LIMIT + 1:
            folded = {v for v, _ in options[FACET_LIMIT:]}
            more = f'<button type="button" class="catalogue-facet__more" data-facet-more aria-expanded="false">Ver todas ({live})</button>'
    boxes = ''.join(f'<label class="catalogue-check' + (' is-collapsed' if v in folded else '') + f'"><input type="checkbox" id="{key}={esc(v)}" name="{key}" value="{esc(v)}" data-facet="{key}"><span>{esc(t)}</span><small data-facet-count>{badge(v)}</small></label>' for v, t in options)
    return f'<details class="catalogue-facet" data-facet-group="{key}"' + (' open' if opened else '') + f'><summary>{esc(label)} <small data-facet-selected></small></summary><div class="catalogue-facet__options">{boxes}</div>{more}</details>'


def render_filters(data, type_options, counts=None, moods=False):
    def select(key, label, options, extra=''):
        return f'<label>{label}<select name="{key}" data-filter="{key}" {extra}>' + ''.join(f'<option value="{esc(v)}">{esc(t)}</option>' for v, t in options) + '</select></label>'
    # El buscador va en la zona de resultados (HUB_SEARCH, asociado al formulario con form=): aquí solo filtros.
    search = ''
    used = {r['categoria_id'] for r in data['libro_categorias']}
    facets = facet_group('grupo', 'Tipo de libro', type_options, True, counts)
    # Emociones (D5): fuera del catálogo; solo la página del test las lleva, como opciones de su pregunta de orden.
    # «preferir» guarda la emoción elegida: ordena primero las que coinciden y no descarta ninguna ficha.
    if moods and MOOD_OPTIONS:
        facets += facet_group('emocion', '¿Qué te apetece sentir?', MOOD_OPTIONS, counts=counts)
        search += '<input type="hidden" name="preferir" data-filter="preferir">'
    for kind, label in TYPES.items():
        if kind not in PUBLIC_TYPES:
            continue
        # Una categoría sin libros solo añadiría una casilla muerta al filtro.
        pool = data['categorias'] + ([AGE_CHILDREN] if kind == 'edad' else [])
        # La edad se ofrece por lo que cuentan las tarjetas (age_band asigna franja a todos), no por las categorías
        # declaradas: «Adultos» sale aunque casi ningún libro la declare.
        choices = sorted((c for c in pool if c['tipo'] == kind and c.get('activa', True) and (counts.get((kind, c['id'])) if kind == 'edad' and counts is not None else c['id'] in used)), key=age_order if kind == 'edad' else lambda c: (c['orden'], c['id']))
        if not choices:
            continue
        # «Sin edad indicada» no se ofrece (David, 10/12): casi ningún libro trae edad y la casilla no ayuda a elegir.
        options = [age_option(c) if kind == 'edad' else (c['id'], c['nombre']) for c in choices] + ([(NO_VALUE[kind]['id'], NO_VALUE[kind]['nombre'])] if kind in NO_VALUE and kind != 'edad' else [])
        # Las ofertas de Amazon se filtran con «Ofertas» (descuento vigente), no como temporada.
        facets += facet_group(kind, label, options, counts=counts)
    facets += facet_group('formato', 'Formato', list(FORMATS.items()), counts=counts)
    price_format = '<label class="catalogue-price-range__format">Formato<select name="precio_formato" data-filter="precio_formato">' + '<option value="">Cualquier formato</option>' + ''.join(f'<option value="{k}">{esc(FORMATS[k])}</option>' for k in BOX_ORDER) + '</select></label>'
    facets += '<div class="catalogue-facet catalogue-price-range"><p class="catalogue-facet__title">Precio (€)</p><p class="catalogue-price-range__hint">Elige el formato para no mezclar precios de Kindle y de papel.</p>' + price_format + '<div class="catalogue-price-range__fields">' + ''.join(f'<label>{t}<input type="text" inputmode="decimal" maxlength="9" autocomplete="off" name="{k}" data-filter="{k}" placeholder="{ph}" aria-describedby="catalogue-price-error"></label>' for k, t, ph in (('precio_min', 'Desde', '0'), ('precio_max', 'Hasta', '100'))) + '</div>' + PRICE_ERROR + '</div>'
    # Orden de las preguntas (David, 09/11): qué libro (tipo, género, edad), cómo leerlo (formato, precio de ese
    # formato, extensión) y cuándo salió y si está de oferta. Sin «Novedades»: «Publicado desde» ya lo cubre.
    controls = select('paginas', 'Extensión', [('', 'Cualquier extensión'), ('breve', 'Menos de 200 páginas'), ('media', 'De 200 a 399 páginas'), ('larga', 'De 400 a 599 páginas'), ('muy-larga', '600 páginas o más')])
    for key,label in [('desde', 'Publicado desde'), ('hasta', 'Publicado hasta')]:
        controls += f'<label>{label}<input type="date" name="{key}" data-filter="{key}" min="1000-01-01" max="2100-12-31"></label>'
    controls += select('descuento', 'Ofertas', [('', 'Todos los precios'), ('1', 'Con descuento o bajada de precio'), ('5', '5 % o más'), ('10', '10 % o más'), ('25', '25 % o más'), ('50', '50 % o más')], 'data-market-control="offers" disabled')
    # En móvil (≤900 px) solo la búsqueda queda a la vista; el resto de filtros se pliega tras
    # «Filtros» para que los libros aparezcan en la primera pantalla. En escritorio el panel
    # siempre está abierto y el botón no se muestra (lo decide el CSS: sin salto al cargar).
    toggle = '<button type="button" class="catalogue-refine-toggle" aria-expanded="false" aria-controls="catalogue-refine" data-catalogue-refine-toggle>Filtros <span class="catalogue-refine-count" data-catalogue-refine-count></span><span aria-hidden="true">＋</span></button>'
    return ('<aside class="catalogue-sidebar"><form class="catalogue-filters" data-catalogue-filters><fieldset disabled><legend>Filtros</legend>' + search + toggle
            + REFINE_OPEN + '<div class="catalogue-facets">' + facets + '</div><div class="catalogue-filter-grid">' + controls + '</div>'
            '<div class="catalogue-filter-actions"><button type="submit">Buscar libros</button><button type="reset" disabled>Restablecer</button>' + REFINE_APPLY + '</div></div>' + REFINE_DIALOG + '</fieldset></form></aside>')


# Cajón de filtros (D1, Casa del Libro; GPT r2): en escritorio el panel va en línea; en móvil «Filtros»
# mueve ese mismo nodo (controles y listeners intactos, dentro del mismo <form>) a un <dialog> modal a
# pantalla completa con cabecera (título y cerrar) y pie fijo («Restablecer» y «Ver N libros»). Se filtra
# detrás al momento; «Ver» confirma y cerrar, Escape o Atrás devuelven lo que había al abrir. El <dialog>
# solo existe abierto en móvil: en escritorio nunca se muestra un diálogo cerrado. Sin JS no se abre.
# Buscador principal del catálogo (rediseño por referencias, 10/12): encima de los resultados y no en la barra lateral.
# Pertenece al formulario de filtros con form=, como «Ordenar»: el JS lo recoge en form.elements y lo habilita al cargar.
HUB_SEARCH = ('<div class="catalogue-searchbar"><label class="catalogue-search"><span class="sr-only">Buscar por título, autor o ISBN</span>'
              '<input type="search" name="q" data-filter="q" form="catalogue-search-form" maxlength="200" autocomplete="off" '
              'placeholder="Busca por título, autor o ISBN" disabled></label></div>')
REFINE_OPEN = '<div class="catalogue-refine" id="catalogue-refine" data-catalogue-refine>'
REFINE_APPLY = ('<button type="button" class="catalogue-refine-apply" data-catalogue-refine-apply>Ver resultados</button>'
                # Cero resultados en el cajón (GPT r2 09/12): «Ver» se desactiva y se dice cómo salir; el recuento se anuncia.
                '<p class="catalogue-refine-none" data-catalogue-refine-none hidden>Ningún resultado con estos filtros. Quita alguno o pulsa Restablecer.</p>'
                '<span class="catalogue-refine-status" role="status" aria-atomic="true" data-catalogue-refine-status></span>')
REFINE_DIALOG = ('<dialog class="catalogue-refine-dialog" data-catalogue-refine-dialog aria-labelledby="catalogue-refine-title">'
                 '<div class="catalogue-refine-head"><p class="catalogue-refine-title" id="catalogue-refine-title">Filtros</p>'
                 '<button type="button" class="catalogue-refine-close" data-catalogue-refine-close aria-label="Cerrar filtros">×</button></div></dialog>')


# Tipo de libro para el selector «Todos / Novela / Cocina…» junto al catálogo.
# Orden = prioridad: gana el primer grupo que contenga alguna categoría del libro.
BOOK_GROUPS = (
    # Primero (05/12): un cómic de historia o una adaptación de novela es cómic para quien lo busca; antes caía en
    # «Ensayo» (o en «Novela» si solo tenía el género) y no había forma de filtrarlo.
    ('comic', 'Cómic y novela gráfica', {'comic-y-novela-grafica'}),
    ('cocina', 'Cocina y alimentación', {'cocina', 'nutricion-y-bienestar'}),
    ('crecimiento', 'Crecimiento personal', {'desarrollo-personal', 'familia-y-crianza', 'tema-ocio-y-tiempo-libre', 'psicologia', 'mindfulness', 'motivacion'}),
    # Teatro (09/12): sin grupo caía en «Ensayo» por omisión (151 obras, de Molière a Valle-Inclán).
    ('poesia', 'Poesía y teatro', {'poesia', 'teatro'}),
    ('infantil', 'Infantil y juvenil', {'infantil', 'narrativa-juvenil', 'juvenil', 'fantasia-juvenil'}),
    ('viajes', 'Viajes', {'tema-viajes'}),
    ('ensayo', 'Ensayo, historia y memorias', {'biografias-y-memorias', 'historia', 'ensayo', 'divulgacion-cientifica', 'psicologia', 'filosofia',
                                               'tema-cronica', 'tema-memoria', 'tema-religion-y-espiritualidad', 'tema-poder-y-politica', 'tema-economia-y-empresa',
                                               'tema-economia-politica-sociedad-y-actualidad'}),
    ('novela', 'Novela', {'fantasia', 'fantasia-juvenil', 'fantasia-oscura', 'romantasy', 'romance', 'portales', 'magia-con-coste', 'terror', 'mundos-paralelos', 'misterio', 'misterio-y-thriller', 'novela-historica', 'narrativa', 'relatos', 'aventuras', 'ciencia-ficcion', 'clasicos', 'humor', 'tema-amor-y-pareja'}),
)
# Ficción que «Ensayo» se quedaba por ir antes en la prioridad (09/12): un tema (política, crónica, historia) no hace
# ensayo una novela («Patria», «El cuento de la criada», «Langley, séptimo piso (Novela)»: ~360 libros). Gana la ficción
# salvo que el libro tenga también un género de no ficción explícito; humor y aventuras no cuentan («Las leyes
# fundamentales de la estupidez humana», «Operación expolio»).
FICTION_GENRES = {'narrativa', 'relatos', 'novela-historica', 'misterio-y-thriller', 'ciencia-ficcion', 'fantasia', 'fantasia-oscura', 'romantasy', 'romance', 'terror'}
NONFICTION_GENRES = {'ensayo', 'biografias-y-memorias', 'divulgacion-cientifica', 'filosofia', 'manuales-y-formacion', 'guias-y-referencia', 'derecho',
                     'economia-y-empresa', 'politica-y-actualidad', 'arte-y-diseno', 'religion-y-espiritualidad'}


# «Nutrición y bienestar» sale de palabras clave editoriales como «salud», que también aparecen en cuentos
# infantiles y novelas: sin «cocina», no saca de su tipo a un libro de ficción, infantil o poesía.
WEAK_COOKING = 'nutricion-y-bienestar'
OVER_WEAK_COOKING = ('novela', 'infantil', 'poesia')


# Mangas y cómics a los que la fuente no dio la categoría (p. ej. «Star Wars Thrawn 01 (manga)» solo trae
# ciencia ficción): el formato lo dice el título o la colección, pero solo como marca de formato: entre paréntesis
# («(Manga Shonen)», «(Cómic infantil juvenil)»), tras un separador («1984. La novela gráfica», «Cómic 10») o como
# «edición manga». La palabra suelta no basta: «El reino de Manga por Hombro» es infantil, y una novela ligera de
# «Universo Planeta Manga» no es cómic (Codex, #1846).
_FORMATO = r'(?:manga|c[oó]mics?|novela gr[aá]fica)'
COMIC_TITLE = re.compile(rf'\([^()]*\b{_FORMATO}\b[^()]*\)|[:.\-–—]\s*(?:(?:la|el)\s+)?{_FORMATO}\b'
                         rf'|\bedici[oó]n\s+{_FORMATO}\b|^\s*{_FORMATO}\b|^\s*planeta manga\b|\buniverso manga\b|\b{_FORMATO}\s+\d', re.I)
NO_COMIC = re.compile(r'novela ligera|light novel|\(\s*novela\s*\)|\bmanga novela\b', re.I)


def comic_por_formato(book):
    texto = f"{book.get('titulo') or ''} ({book.get('coleccion') or ''})"
    return bool(COMIC_TITLE.search(texto)) and not NO_COMIC.search(texto)


def book_group(cats, book=None):
    ids = {c['id'] for c in cats}
    if book and comic_por_formato(book):
        return 'comic'
    if WEAK_COOKING in ids and 'cocina' not in ids:
        other = next((gid for gid, _label, members in BOOK_GROUPS if gid != 'cocina' and ids & members), None)
        if other in OVER_WEAK_COOKING:
            return other
    # Sin cajón «Otros»: lo que no encaja en ningún tipo es no ficción (crónica, actualidad, religión…).
    group = next((gid for gid, _label, members in BOOK_GROUPS if ids & members), 'ensayo')
    if group == 'ensayo' and ids & FICTION_GENRES and not ids & NONFICTION_GENRES:
        return 'novela'
    return group


def group_options(groups):
    display_order = ('novela', 'poesia', 'comic', 'infantil', 'cocina', 'crecimiento', 'ensayo', 'viajes')
    return sorted(((gid, label) for gid, label, _m in BOOK_GROUPS if gid in groups), key=lambda g: display_order.index(g[0]))


CATALOGUE_PAGE_SIZE = 96


def catalogue_page_url(number, base='/recomendaciones/'):
    return base if number == 1 else f'{base}pagina/{number}/'


def pager_window(number, pages):
    """Páginas visibles de un paginador (patrón GOV.UK): primera, última y vecinas de la actual; None = hueco «…»."""
    out, last = [], 0
    for page in sorted({1, pages, *range(max(1, number - 1), min(pages, number + 1) + 1)}):
        if page - last > 1:
            out.append(None)
        out.append(page)
        last = page
    return out


PAGER_MAX_JUMPS = 25


def pager_jumps(number, pages):
    """Saltos rastreables cada 10 páginas (o el múltiplo de 10 que deje como mucho PAGER_MAX_JUMPS), sin repetir las
    que ya enseña la ventana. Con Anterior/Siguiente, la página 150 de 215 quedaba a ~75 clics de la portada del
    catálogo; con saltos queda a 2 (ronda GPT UX r4, P1 «paginación por rangos», 09/12/2026)."""
    step = 10
    while pages // step > PAGER_MAX_JUMPS:
        step += 10
    shown = {page for page in pager_window(number, pages) if page}
    return [page for page in range(step, pages, step) if page not in shown]


def catalogue_pager(number, pages, base='/recomendaciones/'):
    """Paginador estático: Anterior · 1 … n-1 [n] n+1 … N · Siguiente, y caja «Ir a la página» (se activa con JS).
    Sin JS se recorre todo con Anterior/Siguiente; el JS sabe cuántas páginas hay por data-catalogue-page-count."""
    if pages <= 1:
        return ''
    def link(page, text, extra=''):
        return f'<a href="{catalogue_page_url(page, base)}" target="_self" data-catalogue-page{extra}>{text}</a>'
    numbers = ''.join('<span class="catalogue-pagination__gap" aria-hidden="true">…</span>' if page is None else
                      f'<span aria-current="page">{page}</span>' if page == number else
                      link(page, str(page), f' aria-label="Página {page}"')
                      for page in pager_window(number, pages))
    prev = link(number - 1, '← Anterior', ' rel="prev"') if number > 1 else ''
    nxt = link(number + 1, 'Siguiente →', ' rel="next"') if number < pages else ''
    jump = (f'<form class="catalogue-pagination__jump" data-catalogue-jump hidden><label>Ir a la página '
            f'<input type="number" name="pagina" min="1" max="{pages}" value="{number}" inputmode="numeric" required></label> '
            '<button type="submit">Ir</button></form>')
    jumps = pager_jumps(number, pages)
    # D4 (09/12): los saltos van plegados en «Ir a otra página» (siguen en el HTML, rastreables y sin JS); a la vista
    # quedan Anterior · ventana · Siguiente, también en móvil (la ventana es pulsable y accesible).
    ranges = ('<details class="catalogue-pagination__ranges"><summary>Ir a otra página</summary><span>'
              + ' '.join(f'<a href="{catalogue_page_url(page, base)}" target="_self" aria-label="Página {page}">{page}</a>'
                         for page in jumps) + '</span></details>') if jumps else ''
    return (f'<nav class="catalogue-pagination catalogue-static-pagination" data-catalogue-static-pagination data-catalogue-page-count="{pages}" aria-label="Páginas del catálogo">'
            + prev + '<span class="catalogue-pagination__pages">' + numbers + '</span>' + nxt
            + f'<span class="catalogue-pagination__position">Página {number} de {pages}</span>' + ranges + jump + '</nav>')


def hub_context(data, books):
    """Lo que no depende de la página: orden, ancla, versión y grupos de todo el catálogo.

    Se calculaba en cada página y con 181 páginas el coste era cuadrático (03/12: 27 min en la puerta).
    render_hub_pages lo calcula una vez para todas.
    """
    books = sorted(books, key=lambda b: (b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial') or str(b.get('anio_publicacion', '')), b['titulo'].casefold()), reverse=True)
    # Los próximos lanzamientos van detrás: así el HTML ya coincide con la vista por defecto («Ya publicados»)
    # y el primer filtrado del JS no mueve la página (CLS); sin JS siguen todas las fichas.
    anchor = data_anchor(books)
    books.sort(key=lambda b: b.get('fecha_publicacion', '') > anchor)
    index = category_index(data)
    groups = {}
    for book in books:
        group = book_group(categories(data, book, index), book)
        groups[group] = groups.get(group, 0) + 1
    return {'books': books, 'anchor': anchor, 'index': index, 'groups': groups,
            'page_count': max(1, math.ceil(len(books) / CATALOGUE_PAGE_SIZE)),
            'version': hashlib.sha256(json.dumps(books, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16],
            'modified': max((b['fecha_actualizacion'] for b in books), default='2026-10-20')}


QUIZ_URL = '/recomendaciones/test-de-lectura/'
QUIZ_TITLE = 'Test de lectura: ¿qué libro leer? | David Porto Díaz'
QUIZ_H1 = '¿Qué libro leer? Haz el test de lectura'
QUIZ_DESCRIPTION = ('Descubre qué libro leer según tus gustos, género favorito, edad, presupuesto y las emociones que buscas. '
                    'Encuentra lecturas entre miles de títulos.')
QUIZ_LEDE = ('¿No sabes qué leer? Elige tus preferencias y encuentra libros que encajen con tus gustos, tu presupuesto y lo '
             'que te apetece sentir.')
QUIZ_NOTE = ('Las recomendaciones tienen en cuenta el género, el público, el formato y el precio de los libros. Si eliges una '
             'emoción, tendrán prioridad las lecturas relacionadas con ella, sin descartar otros títulos compatibles.')


def emotion_routes(data, books):
    """Enlaces antiguos #emocion=…: valor de la faceta → página publicada de la emoción (la migración va en el cliente)."""
    return {reading_moods.PREFIJO + key: mood_url(key) for key in sorted(mood_hub_keys(data, books))}


def render_quiz_page(data, books, template, ctx=None):
    """/recomendaciones/test-de-lectura/: el motor del catálogo sin la rejilla a la vista; pinta los resultados del test."""
    return render_hub(data, books, template, 1, ctx, quiz=True)


def render_hub_pages(data, books, template):
    """Todas las páginas del catálogo, de la 1 a la última, con el contexto común calculado una sola vez."""
    ctx = hub_context(data, books)
    return [render_hub(data, books, template, n, ctx) for n in range(1, ctx['page_count'] + 1)]


def card_authors(b, authors=None):
    """Autores de la tarjeta: uno o dos enteros; con tres o más, «Primero + N autores» (D9, 10/12).

    La lista completa sigue en data-author (filtros) y en la ficha. Una antología con 30 firmas alargaba la tarjeta
    hasta romper la fila."""
    names = b['autores']
    if len(names) <= 2:
        return author_links(b, authors)
    first = author_links({**b, 'autores': names[:1]}, authors)
    return f'{first} <span class="rl-book__more">+ {len(names) - 1} autores</span>'


def card_price(b, anchor):
    """«12,30 € · Tapa blanda» del formato al que lleva el enlace de Amazon, con su descuento vigente; '' sin precio."""
    offer = main_offer(b, anchor) if anchor else None
    if not offer:
        return ''
    found = price_discount(b, offer, anchor) if offer.get('fecha_verificacion') else None
    badge = f' <em class="catalogue-format__off"{offer_checked_attr(offer)}>-{found[1]} %</em>' if found else ''
    return (f'<p class="rl-book__price">{money(offer["precio_centimos"])}{badge}'
            f' <small>· {FORMATS[offer["formato"]]}</small></p>')


def library_card(b, cats, attrs, lazy, anchor):
    """Tarjeta del catálogo (D9, ronda 4 GPT High, 10/12): portada y título llevan a la ficha; Amazon, enlace discreto.

    Altura natural: sin sinopsis, etiquetas ni caja de formatos, que siguen en la ficha. Los data-* de attrs son el
    contrato de filtros y orden del navegador: no se tocan."""
    title = esc(b['titulo'])
    ficha = f'href="{url(b)}" target="_blank" rel="noopener noreferrer"'
    genre = next((c['nombre'] for c in public(cats) if c['tipo'] == 'genero'), '')
    when = release_line(b)
    meta = '<span aria-hidden="true"> · </span>'.join(x for x in (esc(genre), when) if x)
    shop = amazon_destination(b)
    shop_link = (f'<a class="rl-book__shop catalogue-buy-link" href="{esc(shop)}" target="_blank" '
                 f'rel="sponsored nofollow noopener noreferrer" aria-label="{esc(amazon_action_label(b))}: {title} (otra pestaña)">'
                 'Ver en Amazon</a>') if shop else ''
    return (f'<li {attrs} class="rl-book"><article class="rl-book__article">'
            f'<a class="rl-book__cover" {ficha} aria-label="Ver ficha de {title} (otra pestaña)" tabindex="-1">'
            f'{image(b, lazy, sizes="(max-width: 600px) 45vw, 200px")}</a>'
            f'<div class="rl-book__body"><h3 class="rl-book__title"><a {ficha} aria-label="Abrir ficha de {title} en otra pestaña">{esc(card_title(b))}</a></h3>'
            f'<p class="rl-book__author">{card_authors(b)}</p>'
            + (f'<p class="rl-book__meta">{meta}</p>' if meta else '')
            + card_price(b, anchor) + shop_link + '</div></article></li>')


def render_hub(data, books, template, page_number=1, ctx=None, quiz=False):  # skipcq: PY-R1000
    ctx = ctx or hub_context(data, books)
    cards = []
    books, anchor, index, groups = ctx['books'], ctx['anchor'], ctx['index'], ctx['groups']
    page_count, version = ctx['page_count'], ctx['version']
    require(type(page_number) is int and 1 <= page_number <= page_count, 'Página de catálogo fuera de rango')
    offset = (page_number - 1) * CATALOGUE_PAGE_SIZE
    visible_books = books[offset:offset + CATALOGUE_PAGE_SIZE]
    canonical = SITE + (QUIZ_URL if quiz else catalogue_page_url(page_number))
    for i,b in enumerate(visible_books):
        cats = categories(data,b,index)
        group = book_group(cats, b)
        formats = ' '.join(sorted(set([o['formato'] for o in purchase_formats(b)] + ([b['formato_edicion']] if b.get('formato_edicion') else []))))
        published = b.get('fecha_publicacion', '')
        year = '' if published or b.get('fecha_publicacion_parcial') else b.get('anio_publicacion', '')
        attrs = f'data-catalogue-book data-group="{group}" data-book-id="{esc(b["id"])}" data-categories="{esc(" ".join([c["id"] for c in facet_categories(cats, b)] + [reading_moods.PREFIJO + m for m in MOODS.get(b["id"], ())]))}" data-title="{esc(b["titulo"])}" data-author="{esc(", ".join(b["autores"]))}" data-isbn="{esc(b.get("isbn13", ""))}" data-formats="{formats}" data-published="{esc(published)}" data-published-month="{esc(b.get("fecha_publicacion_parcial", ""))}" data-year="{esc(year)}" data-pages="{esc(b.get("numero_paginas", ""))}" data-format-prices="{format_prices(b)}" data-format-discounts="{format_discounts(b, anchor)}"'
        # Missing optional values have the same runtime meaning as empty ones.
        attrs = re.sub(r' data-(?:isbn|published|published-month|year|pages|format-prices|format-discounts)=""', '', attrs)
        attrs += genre_attr(public(cats))
        cards.append(library_card(b, cats, attrs, lazy=i > 1, anchor=anchor))
    sort = '<label>Ordenar por<select name="orden" data-filter="orden" form="catalogue-search-form" disabled><option value="editorial">Publicación · más reciente primero</option><option value="fecha_asc">Publicación · más antigua primero</option><option value="paginas_asc">Páginas · menor a mayor</option><option value="paginas_desc">Páginas · mayor a menor</option>' + ''.join(f'<option value="precio_{k}">{esc(FORMATS[k])} · del más barato al más caro</option>' for k in BOX_ORDER) + '<option value="ventas" data-sort-market="sales_ranks" disabled hidden>Amazon.es · más vendidos</option></select></label>'
    # Lo primero que se ve son los libros ya publicados (los más recientes arriba); los próximos lanzamientos van aparte.
    show = '<label class="sr-only">Mostrar<select name="estado" data-filter="estado" form="catalogue-search-form" tabindex="-1" disabled><option value="">Ya publicados (todos al buscar)</option><option value="publicados">Solo ya publicados (también al buscar)</option><option value="novedades" id="estado=novedades">Novedades · 7 días</option><option value="proximos" id="estado=proximos">Próximos lanzamientos</option><option value="todos" id="estado=todos">Todos</option></select></label>'
    # Vistas del catálogo como enlaces (no tabs ARIA, patrón GOV.UK Service Navigation): filtran con JS y conservan los demás filtros;
    # sin JS no filtran, por eso la barra queda oculta hasta que el catálogo está listo. La barra salta de línea, no se desplaza.
    views = ('<nav class="catalogue-views" aria-label="Vistas del catálogo" data-catalogue-views>'
             '<a href="#" data-catalogue-view="publicados" aria-current="true">Ya publicados</a>'
             '<a href="#estado=novedades" data-catalogue-view="novedades">Novedades · 7 días</a>'
             '<a href="#estado=proximos" data-catalogue-view="proximos">Próximos</a>'
             '<a href="#estado=todos" data-catalogue-view="todos">Todos</a></nav>')
    # Sin enlace «Ver los próximos»: la pestaña «Próximos» ya lo cubre y, con el arranque diferido, el JS no llegaba a ocultarlo.
    # «Resumen de la semana» es otra página: va fuera de la barra oculta y funciona sin JS.
    # El test y las emociones tienen página propia (D5): aquí, dos enlaces en la fila de atajos.
    upcoming = ('<div class="catalogue-shortcuts">' + f'<a class="catalogue-views__week" href="{WEEK_URL}">Resumen de la semana →</a>'
                + f'<a class="catalogue-test-link" href="{QUIZ_URL}">¿Qué libro leer? Haz el test</a>'
                + f'<a class="catalogue-emotions-link" href="{MOODS_BASE}">Explorar libros por emociones</a>' + community_cta() + '</div>')
    # Los filtros solo van en la página 1: facet_counts recorre todo el catálogo y no se calcula para las demás.
    filters = render_filters(data, group_options(groups), facet_counts(data, books, anchor), moods=quiz).replace('<form class=', '<form id="catalogue-search-form" class=',1) if page_number == 1 else ''
    if page_number > 1:
        show = sort = upcoming = views = ''
    if quiz:
        upcoming = views = ''
    # Atajos de descubrimiento (semana, test, emociones, comunidad) fuera de la barra de herramientas, tras la lista.
    discover = ('<aside class="catalogue-discover" aria-labelledby="catalogue-discover-title"><h2 id="catalogue-discover-title" class="catalogue-discover__title">'
                'Más formas de descubrir libros</h2>' + upcoming + '</aside>') if upcoming else ''
    static_count = f'Mostrando {miles(offset + 1)}–{miles(offset + len(visible_books))} de {miles(len(books))} libros' if books else '0 libros'
    catalogue = '<section class="catalogue-section" id="catalogo" aria-label="Buscar libros recomendados"><div class="' + ('catalogue-layout' if page_number == 1 else 'catalogue-static-layout') + '">' + (HUB_SEARCH if filters else '') + filters + '<div class="catalogue-main"><div class="catalogue-results-head"><h2 class="sr-only">El catálogo</h2><div class="catalogue-results-controls">' + views + show + sort + '</div><div class="catalogue-count-line"><p role="status" aria-live="polite" data-catalogue-count>' + static_count + '</p>' + ('<button type="button" class="catalogue-clear-link" data-catalogue-clear hidden>Eliminar filtros</button>' if filters else '') + '</div>' + ('<div class="catalogue-active" data-catalogue-active hidden></div>' if filters else '') + '</div><ul class="rl-grid" data-catalogue-grid>' + ''.join(cards) + '</ul>' + catalogue_pager(page_number, page_count) + discover + '<div class="catalogue-empty" data-catalogue-empty' + (' hidden' if books else '') + '><h2>' + ('No hay libros con estos filtros' if books else 'Estamos preparando la selección') + '</h2><p>Prueba con otros filtros o restablece la búsqueda.</p><a class="text-action" href="/cuaderno/#lecturas">Explorar las guías de lectura</a></div><noscript><p>Puedes consultar todas las fichas recorriendo las páginas del catálogo. Los filtros requieren JavaScript.</p></noscript></div></div></section>'
    if page_number > 1:
        catalogue = '<p class="catalogue-static-note">Estás en el listado completo, sin filtros. <a class="text-action" href="/recomendaciones/#catalogo" target="_self">Filtrar, buscar y ordenar todo el catálogo →</a></p>' + catalogue
    intro = ''
    if quiz:
        # Los resultados se pintan en la rejilla del motor, oculta hasta terminar el test; sin JS, el catálogo.
        catalogue = catalogue.replace('<section class="catalogue-section" id="catalogo"', '<section class="catalogue-section" id="catalogo" hidden', 1)
        intro = ('<section class="catalogue-quiz catalogue-quiz--page" aria-label="Test de lectura"><div class="catalogue-quiz__panel">'
                 '<p class="catalogue-quiz__progress" role="status">Preparando el test…</p>'
                 '<noscript><p>El test necesita JavaScript. <a class="text-action" href="/recomendaciones/">Buscar en el catálogo de libros →</a></p></noscript>'
                 '</div></section><p class="catalogue-quiz__about">' + esc(QUIZ_NOTE) + '</p>')
    page=template.replace('{{catalogue}}',intro+catalogue)
    if page_number == 1:
        # Sin fijar la ?v= de reading-catalogue.css: al subirla, un replace literal dejaba de inyectar en silencio.
        page = re.sub(r'(<link rel="stylesheet" href="/assets/reading-catalogue\.css\?v=\d+">)',
                      r'\1<link rel="stylesheet" href="/assets/v1-catalogue-community.css?v=3">', page, count=1)
    extra = ''
    if quiz:
        extra = ' data-quiz-page data-catalogue-hydrate="now"'
    elif page_number == 1:
        extra = ' data-emotion-routes="' + esc(json.dumps(emotion_routes(data, books), ensure_ascii=False, sort_keys=True, separators=(',', ':'))) + '"'
    page = page.replace('data-reading-catalogue data-family=', f'data-reading-catalogue data-catalogue-total="{len(books)}" data-catalogue-version="{version}"{extra} data-family=')
    modified = ctx['modified']
    page=re.sub(r'("dateModified":\s*")[^"]*',lambda match:match[1]+modified,page,count=1)
    if books and not quiz:
        schema={'@context':'https://schema.org','@type':'ItemList','@id':canonical+'#catalogo','name':'Libros recomendados','numberOfItems':len(visible_books),'itemListElement':[{'@type':'ListItem','position':i+1,'item':{'@type':'Book','@id':SITE+url(b)+'#book','name':display_title(b['titulo']),'url':SITE+url(b),'image':SITE+b['portada_local']}} for i,b in enumerate(visible_books)]}
        page=page.replace('</head>','<script type="application/ld+json">'+json.dumps(schema,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+'</script>\n</head>')
    crumbs = [('Inicio','/'),('Libros recomendados','/recomendaciones/')] + ([(f'Página {page_number}', catalogue_page_url(page_number))] if page_number > 1 else []) + ([('Test de lectura', QUIZ_URL)] if quiz else [])
    breadcrumb={'@context':'https://schema.org',**_breadcrumb_schema(crumbs)}
    page=page.replace('</head>','<script type="application/ld+json">'+json.dumps(breadcrumb,ensure_ascii=False)+'</script>\n</head>',1)
    if page_number > 1 or quiz:
        if quiz:
            title, description = QUIZ_TITLE, QUIZ_DESCRIPTION
            page = page.replace('<h1>Libros recomendados</h1>', '<h1>' + esc(QUIZ_H1) + '</h1>', 1)
            page = re.sub(r'(<header class="recommendations-hero catalogue-hero"><h1>.*?</h1>)<p>.*?</p>', lambda m: m[1] + '<p>' + esc(QUIZ_LEDE) + '</p>', page, count=1, flags=re.S)
            page = page.replace('<li aria-current="page">Libros recomendados</li>', '<li><a href="/recomendaciones/">Libros recomendados</a></li><li aria-current="page">Test de lectura</li>')
        else:
            title = f'Libros recomendados: página {page_number} | David Porto Díaz'
            description = f'Página {page_number} del catálogo de libros recomendados: fichas de lectura, autores, formatos y fuentes. Vuelve al catálogo para buscar en todas las páginas.'
            page = page.replace(' data-reading-catalogue ', ' ')
            page = page.replace('<h1>Libros recomendados</h1>', f'<h1>Libros recomendados: página {page_number}</h1>')
            page = page.replace('<li aria-current="page">Libros recomendados</li>', f'<li><a href="/recomendaciones/">Libros recomendados</a></li><li aria-current="page">Página {page_number}</li>')
        page = re.sub(r'<title>.*?</title>', lambda _: '<title>' + esc(title) + '</title>', page, count=1)
        for key, value in {'description':description,'og:title':title,'og:description':description,'og:url':canonical,'twitter:title':title,'twitter:description':description}.items():
            page = re.sub(r'(<meta (?:name|property)="'+re.escape(key)+r'" content=")[^"]*', lambda m:m[1]+esc(value), page)
        page = page.replace('href="'+SITE+'/recomendaciones/"', 'href="'+canonical+'"')
        def collection(match):
            node = json.loads(match[1])
            node.update({'@id':canonical,'url':canonical,'name':title,'description':description})
            return '<script type="application/ld+json">'+json.dumps(node, ensure_ascii=False)+'</script>'
        page = re.sub(r'<script type="application/ld\+json">(.*?)</script>', collection, page, count=1, flags=re.S)
    page = page.replace('</head>', '<link rel="alternate" type="application/rss+xml" title="Novedades de libros" href="/' + NEWS_FEED_PATH + '">\n</head>', 1)
    return inject_shell_auto(page)


def render_book(data,b,template):  # skipcq: PY-R1000 (orden P2-1: refactor con hash idéntico pendiente)
    canonical=SITE+url(b)
    title=book_title(b,same_author_books(data,b))
    description=own_meta_description(b,data) or book_meta_description(data,b)
    own_before=own_text_section(b,data)
    cats=categories(data,b)
    upcoming=b in cached(data,'upcoming',lambda:upcoming_books(published_books(data)))
    rows=[('Edición',b['edicion'].split(' · ')[0]),('ISBN-13',b.get('isbn13')),('Idioma',LANGUAGES.get(b.get('idioma'),b.get('idioma')))]
    # 10/12: los datos de la edición (ISBN, edición, idioma) van abiertos justo tras la sinopsis, como la ficha
    # técnica de Penguin; antes cerraban la ficha plegados y quien busca el ISBN para otra tienda no los veía.
    details='<details class="catalogue-details" data-edition-data open><summary>Datos de la edición</summary><dl>'+''.join(f'<dt>{esc(k)}</dt><dd>{esc(v)}</dd>' for k,v in rows if v)+'</dl></details>'
    fragment=''  # Audio and samples are not rendered until all editions can support them.
    reviews=approved_reviews_for(b)
    extra=render_approved_reviews(reviews)
    external=[r for r in b.get('resenas', []) if not r['url'].startswith('https://www.goodreads.com/search?')]
    if external:
        extra+='<details class="catalogue-details"><summary>Opiniones y referencias externas ('+str(len(external))+')</summary><ul>'+''.join(f'<li><a href="{esc(r["url"])}" target="_blank" rel="noopener noreferrer">{esc(r["titulo"])}{NEW_TAB}</a></li>' for r in external)+'</ul></details>'
    destination=amazon_destination(b)
    anchor=cached(data,'anchor',lambda:data_anchor(published_books(data)))
    offer=main_offer(b, anchor)
    buy_label=amazon_action_label(b)+buy_suffix(b, anchor)
    # D2 (09/12): el botón va antes que «Formatos y precios»; en 360x740 quedaba bajo la primera pantalla.
    buy=(('<a class="catalogue-buy-link" href="'+esc(destination)+'" target="_blank" aria-label="'+esc(buy_label)+' (otra pestaña)" rel="sponsored nofollow noopener noreferrer">'+esc(buy_label)+' <span aria-hidden="true">↗</span></a>') if destination else '')+own_lead(b,data)+format_box(b, anchor=anchor)
    cover=image(b, sizes='(max-width: 700px) 32vw, 400px')
    amazon_href = amazon_destination(b)
    if amazon_href:
        cover='<a href="'+esc(amazon_href)+'" aria-label="'+esc(amazon_action_label(b))+': '+esc(b['titulo'])+' (otra pestaña)" target="_blank" rel="sponsored nofollow noopener noreferrer">'+cover+'</a>'
    speech=''
    # Título visible sin el paréntesis de colección/sello/campaña de Amazon (siempre un prefijo del original, que
    # sigue en los datos y en alternateName del JSON-LD): el mismo que ya usan los relacionados.
    shown=display_title(b['titulo'])
    main='<main id="contenido" tabindex="-1" class="v1-main reading-catalogue" data-family="recomendaciones" data-reading-catalogue><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol><li><a href="/">Inicio</a></li><li><a href="/recomendaciones/">Libros recomendados</a></li><li aria-current="page">'+esc(title_parts(shown)[0])+'</li></ol></nav><article class="catalogue-book-layout"><div class="catalogue-cover-panel">'+cover+'</div><div><header class="catalogue-book-heading"><p class="eyebrow catalogue-when">'+release_line(b,upcoming)+'</p>'+heading(shown)+'<p class="catalogue-author">'+author_links(b)+'</p>'+byline(b)+'<div class="catalogue-rating" data-rating-book="'+esc(b['id'])+'" data-isbn="'+esc(b.get('isbn13',''))+'"></div></header>'+buy+itinerary_mention(data,b)+series_mention(data,b)+own_before+'<div class="catalogue-synopsis" data-catalogue-description>'+''.join('<p>'+esc(p)+'</p>' for p in synopsis_paragraphs(b))+'</div>'+details+tags(cats, limit=DETAIL_TAGS, hubs=genre_hub_ids(data, published_books(data)))+mood_links(b, mood_hub_keys(data, published_books(data)))
    if b.get('autoria_propia'):
        main+='<p>Obra de David Porto Díaz.</p>'
    if b.get('avisos_contenido'):
        main+='<p><strong>Sobre el contenido:</strong> '+esc(b['avisos_contenido'])+'</p>'
    # Segundo botón tras sinopsis y reseñas (Penguin y Casa del Libro repiten la compra al final del texto):
    # quien termina de leer no tiene que volver arriba. Mismo destino y etiqueta que el principal.
    if destination:
        extra+=('<p class="catalogue-author-cta catalogue-buy-again"><a class="catalogue-buy-link" href="'+esc(destination)+'" target="_blank" aria-label="'+esc(buy_label)+' (otra pestaña)" rel="sponsored nofollow noopener noreferrer">'+esc(buy_label)+' <span aria-hidden="true">↗</span></a></p>')
    channel=genre_channel(cats)
    main+=extra+'</div></article>'+series_block(data,b)+related_books(data,b)+about_author(b)+genre_channel_cta(channel,'book')+'<div class="catalogue-end"><a class="text-action" href="/recomendaciones/">Volver al catálogo</a></div></main>'
    authors=author_records()
    work_props=work_schema(b)
    schema={'@context':'https://schema.org','@graph':[{'@type':'Book','@id':canonical+'#book','url':canonical,'name':shown,**work_props,**({'alternateName':b['titulo']} if shown!=b['titulo'] else {}),'description':schema_synopsis(b),'author':[{'@type':'Person','name':name,**({'@id':SITE+author_url(a)+'#person','url':SITE+author_url(a)} if (a:=next((a for a in authors if a['nombre']==name),None)) else {})} for name in b['autores']],'image':SITE+b['portada_local'],'bookEdition':b['edicion'],**({'publisher':{'@type':'Organization','name':b['editorial'],**({'url':SITE+'/recomendaciones/editoriales/'+book_publisher_slug(b)+'/'} if book_publisher_slug(b) else {})}} if b.get('editorial') else {}),**({'inLanguage':b['idioma']} if b.get('idioma') else {}),**({'numberOfPages':b['numero_paginas']} if b.get('numero_paginas') else {}),**({'bookFormat':'https://schema.org/'+{'tapa-dura':'Hardcover','tapa-blanda':'Paperback','ebook':'EBook','audiolibro':'AudiobookFormat'}[b['formato_edicion']]} if b.get('formato_edicion') else {}),**({'genre':g} if (g:=[c['nombre'] for c in cats if c['tipo']=='genero']) else {}),**({'keywords':', '.join(k)} if (k:=[c['nombre'] for c in cats if c['tipo'] in ('tematica','epoca')]) else {}),**({'audience':{'@type':'PeopleAudience','audienceType':e[0]}} if (e:=[c['nombre'] for c in cats if c['tipo']=='edad']) else {}),**({'sameAs':[b['fuente_bibliografica_url']]} if b.get('fuente_bibliografica_url','').startswith('https://') else {}),**({'isbn':b['isbn13']} if b.get('isbn13') else {}),**({'datePublished':d} if (d:=b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial')) and d<=b['fecha_actualizacion'] else {}),**({'offers':{'@type':'Offer','price':f"{offer['precio_centimos']/100:.2f}",'priceCurrency':'EUR','url':destination,'seller':{'@type':'Organization','name':'Amazon.es'}}} if offer else {})},{'@type':'WebPage','@id':canonical+'#page','url':canonical,'name':title,'description':description,'dateModified':b['fecha_actualizacion'],'mainEntity':{'@id':canonical+'#book'}},{'@type':'BreadcrumbList','itemListElement':[{'@type':'ListItem','position':i+1,'name':label,'item':SITE+href} for i,(label,href) in enumerate([('Inicio','/'),('Libros recomendados','/recomendaciones/'),(shown,url(b))])]}]}
    if reviews:
        schema['@graph'][0]['review']=[{'@type':'Review','author':{'@type':'Person','name':r['nombre_publico']},'datePublished':r['fecha_envio'],'name':r['titulo_resena'],'reviewBody':r['texto_resena'],'reviewRating':{'@type':'Rating','ratingValue':r['puntuacion'],'bestRating':5,'worstRating':1}} for r in reviews]
        schema['@graph'][0]['aggregateRating']={'@type':'AggregateRating','ratingValue':round(sum(r['puntuacion'] for r in reviews)/len(reviews),2),'ratingCount':len(reviews),'bestRating':5,'worstRating':1}
    return with_community_css(render_detail_page(template,main,canonical,title,description,schema,b))


def heading(shown):
    """h1 de la ficha: la obra en grande y el subtítulo comercial, si lo hay, en pequeño dentro del mismo h1."""
    work, sub = title_parts(shown)
    if not sub:
        return '<h1>'+esc(shown)+'</h1>'
    return '<h1>'+esc(work)+'<span class="sr-only">: </span><span class="catalogue-subtitle">'+esc(sub)+'</span></h1>'


AUDIENCES=(('infantil',{'infantil'}),('juvenil',{'juvenil','fantasia-juvenil'}),('adultos',{'adultos'}))


def audience(cat_ids):
    """Público declarado (infantil, juvenil, adultos) o None si no consta."""
    return next((name for name,ids in AUDIENCES if cat_ids & ids),None)


def min_age(b):
    """Edad mínima de lectura declarada (Adultos = 18) o None."""
    age=b.get('edad_recomendada') or ''
    if age.casefold().startswith('adult'):
        return 18
    m=re.search(r'\d+',age)
    return int(m.group(0)) if m else None


_RELATED_POOL = {}


def related_pool(data):
    """Rasgos de los libros publicados (categorías activas, público, edad) y cuántos tiene cada categoría.

    Con el índice de main() se calcula una vez por índice: recalculado por ficha, el coste crecía con el cuadrado
    del catálogo y medio (55 s con 1.841 libros, ~30 min con 10.000). Sin índice (tests) se calcula al vuelo.
    """
    indexed = CATEGORY_INDEX is not None and CATEGORY_INDEX[0] is data
    if indexed and _RELATED_POOL.get('index') is CATEGORY_INDEX:
        return _RELATED_POOL
    books = [x for x in data['libros'] if x['estado'] == 'publicado']
    index = category_index(data)
    cats = {x['id']: {c['id'] for c in categories(data, x, index)} for x in books}
    counts = {}
    for ids in cats.values():
        for c in ids:
            counts[c] = counts.get(c, 0) + 1
    pool = {'books': books, 'cats': cats, 'counts': counts,
            'publics': {i: audience(ids) for i, ids in cats.items()}, 'ages': {x['id']: min_age(x) for x in books}}
    # Índices inversos (categoría → posiciones, autor → posiciones): cada ficha solo mira los libros que comparten
    # algo con ella, no el catálogo entero.
    by_cat, by_author = {}, {}
    for n, x in enumerate(books):
        for c in cats[x['id']]:
            by_cat.setdefault(c, []).append(n)
        for name in x['autores']:
            by_author.setdefault(name, []).append(n)
    # Desempate: posición de cada libro en el orden (título sin mayúsculas, id) multiplicada por una constante impar
    # módulo 2**32 (Knuth), una vez por catálogo. Cada ficha la mezcla con su crc32 (ver related_books).
    order = sorted(range(len(books)), key=lambda n: (books[n]['titulo'].casefold(), books[n]['id']))
    ties = [0] * len(books)
    for pos, n in enumerate(order):
        ties[n] = (pos * 2654435761) & 0xFFFFFFFF
    pool.update(by_cat=by_cat, by_author=by_author, ties=ties)
    if indexed:
        _RELATED_POOL.clear()
        _RELATED_POOL.update(pool, index=CATEGORY_INDEX)
    return pool


def related_reason(data, candidate, authors, weight, mine):
    """Por qué se recomienda, visible para el lector (SEO P1, 08/12): mismo autor o la categoría compartida más rara.

    Sale de los mismos datos que ordenan la lista; sin IA ni frases inventadas. None si no hay un motivo claro.
    """
    if not authors.isdisjoint(candidate['autores']):
        return 'Del mismo autor'
    theirs = {c['id'] for c in categories(data, candidate)}
    shared = [c for c in mine if c['id'] in weight and c['id'] in theirs]
    if not shared:
        return None
    best = max(shared, key=lambda c: (round(weight[c['id']], 9), c['id']))
    return f"Comparte «{best['nombre']}»"


_SERIES = {}


def book_series(data, book):
    """(serie, [(n, libro)]) de la saga del libro, o (None, []): lo usan «Serie en orden» y las exclusiones de los demás bloques."""
    if _SERIES.get('libros') is not data['libros']:
        _SERIES.clear()
        _SERIES.update(libros=data['libros'], index=reading_series.build_index(
            [x for x in data['libros'] if x['estado'] == 'publicado']))
    serie = _SERIES['index'].get(book['id'])
    return (serie, reading_series.ordered(serie, book)) if serie else (None, [])


def series_block(data, book):
    """«Serie en orden»: las entregas de la saga que hay en el catálogo, una edición por número (reading_series)."""
    serie, entries = book_series(data, book)
    if not serie:
        return ''
    target, kicker = series_pick(book, entries)
    items = []
    for n, x in entries:
        name = esc(reading_series.work(display_title(x['titulo'])))  # la obra, sin la serie ni la edición
        if x['id'] == book['id']:
            items.append(f'<li value="{n}" aria-current="page"><span class="catalogue-series__title">{name}</span> <span class="catalogue-series__here">(este libro)</span></li>')
        elif target is x:
            items.append(series_card(data, n, x, kicker))
        else:
            items.append(f'<li value="{n}"><a href="{url(x)}">{name}</a></li>')
    return ('<section class="catalogue-series" aria-labelledby="series-books"><h2 id="series-books">Serie en orden: '
            + esc(serie['nombre']) + '</h2><ol>' + ''.join(items) + '</ol><p class="catalogue-series__note">'
            'El número es el de la entrega; solo aparecen las que hay en el catálogo.</p></section>')


def series_pick(book, entries):
    """La entrega que se ofrece comprar desde la serie: la inmediatamente siguiente si está en el catálogo; en la
    última, la 1 para quien empieza por el final. Nunca una posterior como si fuera la siguiente (GPT High 10/12)."""
    own = next((n for n, x in entries if x['id'] == book['id']), None)
    if own is None:
        return None, ''
    following = next((x for n, x in entries if n == own + 1), None)
    if following:
        return following, f'Siguiente · libro {own + 1}'
    if entries[-1][0] == own and entries[0][0] == 1 and own != 1:
        return entries[0][1], 'Empieza por el libro 1'
    return None, ''


def series_card(data, n, x, kicker):
    """Una sola entrada enriquecida dentro de «Serie en orden» con portada y compra (veredicto GPT d3 y revisión
    High 10/12: dos tarjetas aparte duplicaban la lista y doblaban la altura en móvil). El precio solo si la oferta
    está vigente; el formato va encima, como dato, y el botón queda corto."""
    anchor = cached(data, 'anchor', lambda: data_anchor(published_books(data)))
    title = reading_series.work(display_title(x['titulo']))
    href = url(x)
    destination = amazon_destination(x)
    offer = main_offer(x, anchor)
    fmt = primary_format(x)
    short = 'Amazon · ' + money(offer['precio_centimos']) if offer else 'Ver en Amazon'
    label = 'Comprar «' + title + '» en Amazon' + buy_suffix(x, anchor)
    buy = ('<a class="catalogue-buy-link catalogue-series__buy" href="' + esc(destination) + '" target="_blank" '
           'rel="sponsored nofollow noopener noreferrer" aria-label="' + esc(label) + ' (otra pestaña)">'
           + esc(short) + ' <span aria-hidden="true">↗</span></a>') if destination else ''
    return (f'<li value="{n}" class="catalogue-series__card" data-series-offer>'
            f'<a class="catalogue-series__cover" href="{href}" tabindex="-1" aria-hidden="true">'
            + image(x, True, '64px', 'catalogue-series__image', '') + '</a><div>'
            f'<p class="catalogue-series__kicker">{esc(kicker)}</p><a href="{href}">{esc(title)}</a>'
            + (f'<p class="catalogue-series__format">{esc(FORMATS[fmt])}</p>' if fmt and destination else '')
            + buy + '</div></li>')


def series_mention(data, book):
    """Bajo la compra: qué entrega es y, si no es la primera y la primera está en el catálogo, por cuál empezar.

    10/12 (GPT High): «Serie en orden» quedaba al final de la ficha; quien llegaba a la entrega 3 compraba sin saber
    que era la tercera."""
    serie, entries = book_series(data, book)
    own = next((n for n, x in entries if x['id'] == book['id']), None)
    if not serie or own is None:
        return ''
    text = (f'Libro {own} de la serie «{esc(serie["nombre"])}». '
            '<a href="#series-books">Ver la serie en orden</a>')
    first_n, first = entries[0]
    if own != first_n and first_n == 1:
        text += f'. Si no la has empezado, el primero es <a href="{url(first)}">{esc(reading_series.work(display_title(first["titulo"])))}</a>'
    return '<p class="catalogue-series-mention" data-series-mention>' + text + '.</p>'


def related_books(data, book):  # skipcq: PY-R1000 (orden P2-1: refactor con hash idéntico pendiente)
    # Cada categoría compartida pesa por lo rara que es («Hockey» dice más que «Romance») y no se cruzan públicos.
    mine=categories(data,book)
    own={c['id'] for c in mine}
    wanted={c['id'] for c in mine if c['tipo'] in {'genero','tematica'}}
    pool=related_pool(data)
    inside=book['id'] in pool['cats']  # el propio libro no cuenta en el total ni en la rareza de sus categorías
    total=len(pool['books'])-inside+1
    df={c:1+pool['counts'].get(c,0)-(inside and c in own) for c in wanted}
    own_public,age=audience(own),min_age(book)
    authors=set(book['autores'])
    weight={c:math.log(total/df[c]) for c in wanted}  # mismo valor y mismo orden de suma que antes
    # Puntuación acumulada por categoría en orden fijo: cada candidato suma sus categorías compartidas en el mismo
    # orden que sum(weight[c] for c in sorted(shared)), así que da los mismos floats sin intersecar un conjunto por
    # candidato (las categorías comunes traen miles: 308 s del build con 17.290 libros, 04/12/2026). Orden fijo y
    # redondeo a 9 decimales: empates que math.log resolvía por el último bit cambiaban los relacionados entre
    # Windows y Linux (PR #1227).
    score={}
    for c in sorted(wanted):
        w=weight[c]
        for n in pool['by_cat'].get(c,()):
            score[n]=score.get(n,0)+w
    near=set(score)
    for name in authors:
        near.update(pool['by_author'].get(name,()))
    ranked=[]
    books_,publics,ages,ties=pool['books'],pool['publics'],pool['ages'],pool['ties']
    # D2 (09/12): a igual puntuación el orden alfabético ponía en todas las fichas los mismos «A siete años de ti»,
    # «Academia…», y rotar el alfabeto solo movía el tramo («Danza…», «De princesa…»). Clave = ties XOR crc32 del id:
    # biyección entera distinta en cada ficha, determinista entre Windows y Linux, una operación por candidato.
    shift=zlib.crc32(book['id'].encode('utf-8'))
    for n in near:
        candidate=books_[n]
        if candidate['id']==book['id']:
            continue
        same_author=not authors.isdisjoint(candidate['autores'])
        if not same_author:
            other,other_age=publics[candidate['id']],ages[candidate['id']]
            # D2 (GPT r3): público explícito y el mismo; sin el dato en uno de los dos, no se cruza.
            if own_public!=other or (age is not None and other_age is not None and abs(age-other_age)>4):
                continue
        # Clave de orden ya montada: (autor propio primero, más puntuación, desempate por ficha, posición).
        ranked.append((-same_author,-round(score.get(n,0),9),ties[n]^shift,n))
    # r30 (02/12): otra edición de la misma obra no es una recomendación (347 fichas se recomendaban a sí mismas
    # en otra edición) y dos ediciones de una misma obra ajena ocupan un hueco cada una. Se mira solo entre las
    # mejores y entre libros del mismo autor. La colección entre paréntesis («(Vintage)», «(Austral Mínima)») no
    # separa obras; un número sí («(Libro 2)», «(Tomo 3)»): es otra entrega y se recomienda.
    def work(b):
        return (frozenset(b['autores']),edition_key(b['titulo']),tuple(re.findall(r'\d+',edition_subject(b['titulo']))))
    # D2 (09/12, revisado con GPT): exclusión global en orden libro → serie → mismo autor → parecidos. Las entregas
    # de «Serie en orden» no se repiten abajo; «Más libros de» no lleva motivo (es obvio) y «Libros parecidos» solo
    # trae otros autores, con su motivo y como mucho 2 por autor para que un autor prolífico no llene el bloque.
    seen=[work(book)]+[work(x) for _,x in book_series(data,book)[1]]
    own_rows=[r for r in ranked if r[0]]
    other_rows=[r for r in ranked if not r[0]]
    mine_picked=[]

    def take_mine(candidate):
        w=work(candidate)
        if w in seen:
            return
        seen.append(w)
        mine_picked.append(candidate)
    pick_ranked(own_rows,books_,take_mine,lambda:len(mine_picked)>=RELATED_PER_BLOCK)
    similar=[]
    per_author={}

    def take_similar(candidate):
        w=work(candidate)
        people=[a for a in candidate['autores'] if a not in COLLECTIVE_AUTHORS]
        # Tope de 2 por autor contando a todos los coautores, no solo al primero (GPT r3).
        if w in seen or any(per_author.get(a,0)>=2 for a in people):
            return
        seen.append(w)
        for a in people:
            per_author[a]=per_author.get(a,0)+1
        similar.append((related_reason(data,candidate,authors,weight,mine),candidate))
    pick_ranked(other_rows,books_,take_similar,lambda:len(similar)>=RELATED_PER_BLOCK)
    out=''
    price_anchor=cached(data,'anchor',lambda:data_anchor(published_books(data))) if mine_picked or similar else None
    if mine_picked:
        names=[a for a in book['autores'] if a not in COLLECTIVE_AUTHORS]
        record=author_index(author_records()).get(names[0]) if len(names)==1 else None
        # Con varios autores, «sus autores»: «Más libros de A y B» sugeriría que todas las obras son conjuntas.
        heading='Más libros de '+(names[0] if len(names)==1 else 'sus autores')
        more=('<p class="catalogue-related__more"><a class="text-action" href="'+esc(author_url(record))+'">Ver todos los libros de '+esc(names[0])+'</a></p>') if record else ''
        out+=related_section('author-books',heading,[(None,c) for c in mine_picked],more,price_anchor)
    if similar:
        out+=related_section('related-books','Libros parecidos',similar,'',price_anchor)
    return out


RELATED_PER_BLOCK = 4


def pick_ranked(rows, books, take, full):
    """Recorre `rows` de mejor a peor dando cada libro a `take` hasta que `full()`. Mira primero los mejores 24 y amplía
    a 96 y al total solo si faltan (ediciones repetidas, entregas de la serie o el tope por autor vacían los primeros)."""
    done=0
    for limit in (RELATED_PER_BLOCK*6,RELATED_PER_BLOCK*24,len(rows)):
        best=heapq.nsmallest(limit,rows)
        for row in best[done:]:
            take(books[row[3]])
            if full():
                return
        done=len(best)
        if done>=len(rows):
            return


def related_card(candidate, why=None, price_anchor=None):
    """Tarjeta de libro recomendado, la misma en todos los bloques de la ficha; el motivo es opcional.

    Tarjeta comercial (veredicto GPT d3, 10/12; como Casa del Libro, Bookshop o Penguin): debajo del autor, la compra
    directa con el mismo botón corto que la tarjeta de «Serie en orden». El precio solo si la oferta está vigente."""
    href=url(candidate)
    destination=amazon_destination(candidate)
    buy=fmt_line=''
    if destination:
        fmt=primary_format(candidate)
        fmt_line=f'<p class="catalogue-related__format">{esc(FORMATS[fmt])}</p>' if fmt else ''
        title=display_title(candidate['titulo'])
        offer=main_offer(candidate,price_anchor) if price_anchor else None
        # Espacio duro: el precio y el € nunca quedan en líneas distintas.
        short='Amazon · '+money(offer['precio_centimos']).replace(' €',' €') if offer else 'Ver en Amazon'
        label='Comprar «'+title+'» en Amazon'+(buy_suffix(candidate,price_anchor) if price_anchor else '')
        buy=('<a class="catalogue-buy-link catalogue-related__buy" href="'+esc(destination)+'" target="_blank" '
             'rel="sponsored nofollow noopener noreferrer" aria-label="'+esc(label)+' (otra pestaña)">'
             +esc(short)+' <span aria-hidden="true">↗</span></a>')
    return ('<li><a class="catalogue-related__cover" href="'+href+'" tabindex="-1" aria-hidden="true">'+image(candidate,True,'120px','catalogue-related__image','')+'</a><a class="catalogue-related__title" href="'+href+'">'+esc(display_title(candidate['titulo']))+'</a><p>'+esc(', '.join(candidate['autores']))+'</p>'
            +(f'<p class="catalogue-related__why">{esc(why)}</p>' if why else '')+fmt_line+buy+'</li>')


def related_section(anchor, heading, cards, after='', price_anchor=None):
    return ('<section class="catalogue-related" aria-labelledby="'+anchor+'"><h2 id="'+anchor+'">'+esc(heading)+'</h2><ul>'
            +''.join(related_card(c,why,price_anchor) for why,c in cards)+'</ul>'+after+'</section>')


ABOUT_AUTHOR_WORDS = 60


_SENTENCE_END = re.compile(r'[.!?…]+[»”"\')]*(?=\s+[«“"¿¡(]?[A-ZÁÉÍÓÚÜÑ]|[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]|(?:\s*$))')  # «UNED.Ha»: fuente sin espacio
_NOT_SENTENCE_END = re.compile(r'(?:\b[A-ZÁÉÍÓÚÑa-záéíóúñ]|\b(?:Sr|Sra|Dr|Dra|St|Sto|Sta|Mr|Mrs|Ms|Jr|Vol|Eds?|pág|núm|aprox|etc|ca|vs|Av|Prof|Lic|Ing|Fr|Mons))$')


def sentences_within(text, limit=ABOUT_AUTHOR_WORDS):
    """El principio del texto hasta la última frase completa que cabe en `limit` palabras, sin tocar el original;
    '' si ni la primera cabe. Fin de frase = puntuación seguida de mayúscula o del final: «3.000», «J. K. Rowling»
    o «Sr. Pérez» no cortan (GPT r3)."""
    text=text.strip()
    cut=''
    for m in _SENTENCE_END.finditer(text):
        head=text[:m.start()]
        if m.group().startswith('.') and _NOT_SENTENCE_END.search(head) and m.end()<len(text):
            continue
        piece=text[:m.end()]
        if len(piece.split())>limit:
            break
        cut=piece
    return cut


def about_author(book, authors=None):
    """«Sobre [Autor]» (D2): solo con un único autor persona y nota biográfica verificada con fuente; si no, nada."""
    names=book.get('autores') or []
    if len(names)!=1 or names[0] in COLLECTIVE_AUTHORS:
        return ''
    a=author_index(author_records() if authors is None else authors).get(names[0])
    if not a or a.get('entidad')=='organizacion' or not a.get('biografia_breve') or not a.get('biografia_fuente_url'):
        return ''
    text=sentences_within(a['biografia_breve'])
    if not text:
        return ''
    source=a.get('biografia_fuente_nombre') or 'Fuente biográfica'  # sin nombre no consta que sea una editorial
    revised=a.get('biografia_fecha_revision') or ''
    note=('Nota biográfica: <a href="'+esc(a['biografia_fuente_url'])+'" target="_blank" rel="noopener noreferrer">'+esc(source)+' ↗'+NEW_TAB+'</a>'
          +(' · Texto de Wikipedia con licencia CC BY-SA 4.0' if source=='Wikipedia' else '')
          +(' · Revisada el '+esc('/'.join(reversed(revised.split('-'))))+'.' if re.fullmatch(r'\d{4}-\d{2}-\d{2}', revised) else ''))
    return ('<section class="catalogue-about-author" aria-labelledby="about-author"><h2 id="about-author">Sobre '+esc(a['nombre'])+'</h2><p>'+esc(text)+'</p>'
            '<p class="catalogue-source">'+note+'</p><p><a class="text-action" href="'+esc(author_url(a))+'">Biografía y libros de '+esc(a['nombre'])+'</a></p></section>')


def render_detail_page(template,main,canonical,title,description,schema,b=None):
    if len(title) > 75:
        title = title[:63].rsplit(' ', 1)[0] + ' · ' + hashlib.sha256(canonical.encode()).hexdigest()[:8]
    page=template.replace('{{catalogue}}','')
    page=re.sub(r'<main\b[\s\S]*?</main>',lambda _:main,page,count=1)
    page=re.sub(r'<title>.*?</title>',lambda _:'<title>'+esc(title)+'</title>',page,count=1)
    description=visible_meta(description)
    values={'description':description,'og:title':title,'og:description':description,'og:url':canonical,'twitter:title':title,'twitter:description':description}
    if b:
        values.update({'og:image':SITE+b['portada_local'],'og:image:alt':'Portada de '+b['titulo'],'og:image:width':b['portada_ancho'],'og:image:height':b['portada_alto'],'twitter:image':SITE+b['portada_local'],'twitter:image:alt':'Portada de '+b['titulo']})
    book=next((n for n in schema.get('@graph',[]) if n.get('@type')=='Book'),None)
    if book:
        values['og:type']='book'
    for key,value in values.items():
        page=re.sub(r'(<meta (?:name|property)="'+re.escape(key)+r'" content=")[^"]*',lambda m:m[1]+esc(value),page)
    if book:
        # Open Graph de libro: ISBN, páginas de autor y fecha de la edición.
        book_meta=[('book:isbn',book.get('isbn'))]+[('book:author',p.get('url')) for p in book['author']]+[('book:release_date',book.get('datePublished'))]
        page=re.sub(r'<meta property="og:type" content="book">',lambda m:m[0]+''.join(f'\n  <meta property="{k}" content="{esc(v)}">' for k,v in book_meta if v),page,count=1)
    page=page.replace('href="'+SITE+'/recomendaciones/"','href="'+canonical+'"')
    page=re.sub(r'<script type="application/ld\+json">[\s\S]*?</script>',lambda _:'<script type="application/ld+json">'+json.dumps(schema,ensure_ascii=False).replace('<','\\u003c')+'</script>',page,count=1)
    return inject_shell_auto(page)



META_LIMIT = 160


def fill_meta(base, extras, limit=META_LIMIT):
    """Alarga una meta corta con datos reales, por orden de prioridad, mientras quepa en `limit`.

    Bing marcaba «meta descriptions demasiado cortas» en ~600 fichas de autor y ~160 de editorial (02/12/2026): la
    frase fija daba 70-110 caracteres. Cada extra es una frase completa; uno que no cabe se salta y se prueba el siguiente,
    así nunca se corta una frase a medias."""
    out = base
    for extra in extras:
        if extra and len(out) + 1 + len(extra) <= limit:
            out += ' ' + extra
    return out


def _join_es(items):
    """Une en español («a, b y c»); si algún elemento ya lleva « y » (p. ej. «cómic y novela gráfica»), solo comas."""
    items = [x for x in items if x]
    if len(items) < 2:
        return items[0] if items else ''
    if any(' y ' in x for x in items):
        return ', '.join(items)
    return ', '.join(items[:-1]) + ' y ' + items[-1]


def _years_phrase(selected):
    years = sorted({d[:4] for b in selected if (d := b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial')) and d[:4].isdigit()})
    if not years:
        return ''
    return 'Ediciones de ' + years[0] + '.' if len(years) == 1 else 'Ediciones de ' + years[0] + ' a ' + years[-1] + '.'


def author_genres(data, selected):
    """Géneros del autor por número de libros (los temas no cuentan como «escribe»)."""
    counted = {}
    for b in selected:
        for c in public(categories(data, b)):
            if c['tipo'] == 'genero':
                counted.setdefault(c['id'], [c, 0])[1] += 1
    return [c for c, _ in _dominant(sorted(counted.values(), key=lambda t: (-t[1], t[0]['nombre'])), len(selected))]


def _dominant(ranked, total):
    """Con 4 libros o más, un género que cubre menos de la cuarta parte (o un solo libro) es la excepción, no lo que
    escribe: Roald Dahl no es «Cocina» por un libro de recetas. Siempre queda el principal."""
    if total < 4:
        return ranked
    return [t for i, t in enumerate(ranked) if i == 0 or (t[1] >= 2 and t[1] * 4 >= total)]


def _on_date(label):
    """«en 1999» si solo hay año; «el 3 de mayo de 1999» si hay día."""
    return ('en ' if len(label) == 4 else 'el ') + label


def author_faq(a, selected, genres, anchor):
    """Preguntas con respuesta en los propios datos: lo que se busca de un autor y lo que un buscador o una IA puede citar."""
    name, out = a['nombre'], []
    released = [b for b in selected if (b.get('fecha_publicacion') or '') <= anchor]
    upcoming = sorted((b for b in selected if (b.get('fecha_publicacion') or '') > anchor), key=lambda b: b['fecha_publicacion'])
    if upcoming:
        b = upcoming[0]
        question = f'¿Hay nuevas ediciones de {name}?' if a.get('fallecimiento') else f'¿Qué libros de {name} se publican próximamente?'
        out.append((question, f'La próxima edición en España es «{b["titulo"]}», con salida prevista ' + _on_date(life_date_label(b['fecha_publicacion'])) + (f' en {b["editorial"].rstrip(".")}' if b.get('editorial') else '') + '.'))
    if released:
        b = released[0]
        when = publication_date_label(b)
        out.append((f'¿Cuál es el último libro de {name} publicado en España?', f'La edición más reciente es «{b["titulo"]}»' + (', publicada ' + _on_date(when) if when else '') + (f' por {b["editorial"].rstrip(".")}' if b.get('editorial') else '') + '.'))
    if a.get('nacimiento'):
        answer = _on_date(life_date_label(a['nacimiento']))
        if a.get('fallecimiento'):
            answer += '; falleció ' + _on_date(life_date_label(a['fallecimiento']))
        out.append((f'¿Cuándo nació {name}?', answer[0].upper() + answer[1:] + '.'))
    if genres:
        names = [g['nombre'].lower() for g in genres[:3]]
        out.append((f'¿Qué tipo de libros escribe {name}?', 'En este catálogo, sobre todo ' + (', '.join(names[:-1]) + ' y ' + names[-1] if len(names) > 1 else names[0]) + '.'))
    titles = ', '.join('«' + b['titulo'] + '»' for b in selected[:3])
    cta = {'Sus libros en Amazon': ', y el botón «Sus libros en Amazon» abre su página de autor en Amazon',
           'Un libro en Amazon': ', y el botón de la cabecera abre la ficha de uno de sus libros',
           'Buscar en Amazon': ', y el botón de la cabecera busca sus libros por nombre'}[amazon_author_label(a, selected)]
    out.append((f'¿Dónde comprar los libros de {name}?', 'Las fichas del catálogo incluyen enlaces a Amazon.es cuando están disponibles' + (f' ({titles}' + (' y más)' if len(selected) > 3 else ')') if titles else '') + cta + '.'))
    return out


EDITION_WORDS = re.compile(r'edicion|ed\.|bolsillo|ilustrad[ao]|coleccionista|limitad[ao]|especial|exclusiva|aniversario|rustica|tapa (?:dura|blanda)|cartone|estuche|best ?seller|booket|debolsillo|movie tie|serie de netflix')
EDITION_NOISE = re.compile(r'\([^)]*\)|\[[^\]]*\]|edicion (?:especial|limitada|de bolsillo|ilustrada|de coleccionista|exclusiva)[^.:]*|coleccion especial')
BRACKETS = re.compile(r'\(([^)]*)\)|\[([^\]]*)\]')


def _plain(title):
    return unicodedata.normalize('NFKD', title).encode('ascii', 'ignore').decode().casefold()


def edition_key(title):
    """Misma obra en otra edición: título sin acentos, sin marcas de edición ni paréntesis («(Bolsillo)»,
    «(Biblioteca Agatha Christie)»). Los paréntesis que distinguen obras los separa `group_editions`."""
    t = EDITION_NOISE.sub(' ', _plain(title))
    return re.sub(r'[^a-z0-9]+', ' ', t).strip() or title


def edition_subject(title):
    """Lo que dicen los paréntesis que no son marca de edición: «(Química)» → «quimica»; «(Bolsillo)» → ''."""
    parts = [a or b for a, b in BRACKETS.findall(_plain(title))]
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', p).strip() for p in parts if not EDITION_WORDS.search(p)).strip()


def group_editions(selected):
    """[(principal, [otras ediciones])] en el orden de `selected`; la principal es la primera (la más reciente).
    Dentro de un mismo título, dos paréntesis distintos que no son de edición («(Química)», «(Hostelería y
    Turismo)») son obras distintas; uno solo (una colección, una serie) no separa nada."""
    groups = {}
    for b in selected:
        groups.setdefault(edition_key(b['titulo']), []).append(b)
    out = []
    for g in groups.values():
        subjects = {edition_subject(b['titulo']) for b in g} - {''}
        if len(subjects) < 2:
            out.append((g[0], g[1:]))
            continue
        parts = {}
        for b in g:  # el que no tiene paréntesis va con el primero que sí
            parts.setdefault(edition_subject(b['titulo']) or next(edition_subject(x['titulo']) for x in g if edition_subject(x['titulo'])), []).append(b)
        out.extend((p[0], p[1:]) for p in parts.values())
    first = {id(b): i for i, b in enumerate(selected)}
    return sorted(out, key=lambda pair: first[id(pair[0])])


_SIMILAR_MODEL: dict = {}


def similar_model(data, books):
    """Géneros por autor, pesos y normas: no dependen del autor que se pinta, así que se calculan una vez por
    (data, books). Recalculados en cada llamada (dos por autor) recorrían el catálogo entero: 234 s de 1.307 en el
    build local con 17.290 libros y 810 autores (04/12/2026)."""
    key = (id(data), id(books), len(books))
    hit = _SIMILAR_MODEL.get('model')
    if hit and hit[0] == key and hit[1] is data and hit[2] is books:
        return hit[3]
    index = category_index(data)
    by_author = {}
    for b in books:
        ids = {c['id'] for c in public(categories(data, b, index)) if c['tipo'] == 'genero'}
        for name in b['autores']:
            by_author.setdefault(name, set()).update(ids)
    total = len(by_author)
    df = {}
    for ids in by_author.values():
        for g in ids:
            df[g] = df.get(g, 0) + 1
    weight = {g: math.log(total / df[g]) for g in df}
    # Sumas en orden fijo: iterar un set de cadenas cambia con PYTHONHASHSEED y los empates decididos por el último
    # bit hacían que cada build reordenara «Si te gusta» (salida no determinista).
    norms = {name: math.sqrt(sum(weight[g] ** 2 for g in sorted(ids))) for name, ids in by_author.items()}
    model = (by_author, weight, norms)
    _SIMILAR_MODEL['model'] = (key, data, books, model)
    return model


def similar_authors(a, data, books, all_authors, limit=6):
    """Autores con los mismos géneros, pesando más los géneros poco frecuentes (un género que escriben
    todos no acerca a nadie) y normalizando por la amplitud de cada autor (coseno)."""
    by_author, weight, norms = similar_model(data, books)
    mine = by_author.get(a['nombre'], set())
    if not mine:
        return []
    norm_mine = norms[a['nombre']] or 1
    ranked = []
    for other in all_authors:
        theirs = by_author.get(other['nombre'], set())
        shared = mine & theirs
        if other['nombre'] == a['nombre'] or other['nombre'] in COLLECTIVE_AUTHORS or not shared:
            continue
        score = round(sum(weight[g] ** 2 for g in sorted(shared)) / (norm_mine * (norms[other['nombre']] or 1)), 9)
        if score >= 0.35:
            ranked.append((-score, other['nombre'], other))
    return [o for _, _, o in sorted(ranked, key=lambda t: (t[0], t[1]))[:limit]]


def author_title_link(title, a, by_key):
    """Título de una obra: a su ficha si está en el catálogo; si no, a la búsqueda de Amazon con el autor y el tag."""
    b = by_key.get(edition_key(title))
    if b:
        return '<a href="' + url(b) + '">' + esc(title) + '</a>'
    search = amazon_es('https://www.amazon.es/s?k=' + quote(title + ' ' + a['nombre']) + '&i=stripbooks&tag=' + AUTHOR_TAG)
    return ('<a href="' + esc(search) + '" target="_blank" rel="sponsored nofollow noopener noreferrer">' + esc(title)
            + ' <span aria-hidden="true">↗</span>' + NEW_TAB + '</a>')


ITINERARY_LABELS = ('Empieza aquí', 'Continúa con', 'Para ir más lejos')
ITINERARY_NOTE = 'Una ruta de lectura recomendada, no un orden obligatorio.'


def render_reading_itinerary(heading_id, title, steps, ordered=True, intro=None):
    """«Por dónde empezar» (D6, 09/12): un solo componente para autor y género, con dos variantes (GPT r2).
    ordered: ruta de un autor, numerada y con etiquetas de progresión si hay más de un paso.
    Sin ordered: selección de género, lista sin orden ni etiquetas (no hay una prioridad editorial validada).
    steps = [(libro del catálogo o None, título, autoría a mostrar o '', motivo, enlace externo o None)].
    Vertical y sin JS: portada decorativa, título como único enlace y motivo; sin precio ni compra."""
    if not steps:
        return ''
    numbered = ordered and len(steps) > 1
    items = ''
    for i, (b, title_text, authors, why, external) in enumerate(steps):
        label = ((str(i + 1) + ' · ' if numbered else '') + ITINERARY_LABELS[min(i, len(ITINERARY_LABELS) - 1)]) if ordered else ''
        cover = (image(b, True, sizes='80px', cls='reading-itinerary__img', alt='') if b and b.get('portada_local') and b.get('portada_ancho')
                 else '<span class="reading-itinerary__placeholder"></span>')
        if b:
            heading = '<a href="' + url(b) + '">' + esc(title_text) + '</a>'
        elif external:
            heading = ('<a href="' + esc(external) + '" target="_blank" rel="sponsored nofollow noopener noreferrer">' + esc(title_text)
                       + ' <span aria-hidden="true">↗</span>' + NEW_TAB + '</a>')
        else:
            heading = esc(title_text)
        aside = '<p class="reading-itinerary__aside">Sin ficha en nuestro catálogo: búsqueda en Amazon.</p>' if not b and external else ''
        items += ('<li class="reading-itinerary__step"><div class="reading-itinerary__cover" aria-hidden="true">' + cover + '</div><div class="reading-itinerary__body">'
                  + ('<p class="reading-itinerary__label">' + esc(label) + '</p>' if label else '')
                  + '<h3 class="reading-itinerary__title">' + heading + '</h3>'
                  + ('<p class="reading-itinerary__author">' + esc(authors) + '</p>' if authors else '')
                  + ('<p class="reading-itinerary__why">' + esc(why) + '</p>' if why else '')
                  + aside + '</div></li>')
    note = intro if intro is not None else (ITINERARY_NOTE if numbered else '')
    tag = 'ol' if numbered else 'ul'
    return ('<section class="reading-itinerary" aria-labelledby="' + heading_id + '"><h2 id="' + heading_id + '">' + esc(title) + '</h2>'
            + ('<p class="reading-itinerary__note">' + esc(note) + '</p>' if note else '')
            + '<' + tag + ' class="reading-itinerary__steps">' + items + '</' + tag + '></section>')


def itinerary_schema(page_url, fragment, title, steps, ordered=True):
    """ItemList con los mismos libros y el mismo orden que el HTML (solo los que tienen ficha).
    Ruta de autor: ascendente con posición; selección de género: sin orden y sin posición (GPT r2)."""
    listed = [st[0] for st in steps if st[0]]
    if not listed:
        return None
    item = lambda b: {'@id': SITE + url(b) + '#book', 'name': display_title(b['titulo']), 'url': SITE + url(b)}
    return {'@type': 'ItemList', '@id': page_url + '#' + fragment, 'name': title,
            'itemListOrder': 'https://schema.org/ItemListOrderAscending' if ordered else 'https://schema.org/ItemListUnordered',
            'numberOfItems': len(listed),
            'itemListElement': [{'@type': 'ListItem', **({'position': i + 1} if ordered else {}), 'item': item(b)} for i, b in enumerate(listed)]}


def author_itinerary_steps(a, t, selected):
    """Pasos del itinerario de un autor: su libro del catálogo si está; si no, búsqueda de Amazon con el tag."""
    by_key = {}
    for b in selected:
        by_key.setdefault(edition_key(b['titulo']), b)
    steps = []
    for x in t.get('por_donde_empezar') or ():
        b = by_key.get(edition_key(x['titulo']))
        external = None if b else amazon_es('https://www.amazon.es/s?k=' + quote(x['titulo'] + ' ' + a['nombre']) + '&i=stripbooks&tag=' + AUTHOR_TAG)
        # La autoría solo se repite si no es exactamente la de la página (coautorías).
        shown = ', '.join(b['autores']) if b and b.get('autores') and b['autores'] != [a['nombre']] else ''
        steps.append((b, x['titulo'], shown, x.get('motivo', ''), external))
    return steps


def genre_pick_index(data):
    """{id de libro: [géneros]} de las selecciones «Por dónde empezar» que se publican (las mismas reglas que la página)."""
    def build():
        index = {}
        for c, selected in genre_hubs(data, published_books(data)):
            for b in genre_picks(c, selected)[0]:
                index.setdefault(b['id'], []).append(c)
        return index
    return cached(data, 'genre_pick_index', build)


def itinerary_mention(data, b, authors=None):
    """Enlace inverso (D6, GPT r2): una nota bajo la compra si el libro está en un «Por dónde empezar» de su autor o de un género.
    Agrupa las dos recomendaciones en una frase, sin duplicar; cada enlace va al ancla de la sección."""
    parts = []
    key = edition_key(b['titulo'])
    people = author_index(author_records() if authors is None else authors)
    for name in b.get('autores') or ():
        a = people.get(name)
        if not a or name in COLLECTIVE_AUTHORS or a.get('entidad') == 'organizacion':
            continue
        route = (AUTHOR_TEXTS.get(a.get('slug')) or {}).get('por_donde_empezar') or ()
        at = next((i for i, x in enumerate(route) if edition_key(x['titulo']) == key), None)
        if at is None:
            continue
        link = '<a href="' + esc(author_url(a)) + '#empezar">' + esc(a['nombre']) + '</a>'
        parts.append(('nuestra recomendación para empezar a leer a ' if len(route) == 1 else 'nuestra primera recomendación para empezar a leer a ' if at == 0
                      else 'el paso ' + str(at + 1) + ' de nuestra ruta para leer a ') + link)
    genres = genre_pick_index(data).get(b['id'], [])
    if genres:
        parts.append('una de nuestras elecciones para empezar con ' + ' y '.join('<a href="' + genre_url(c) + '#genre-start">' + esc(_genre_label(c)) + '</a>' for c in genres))
    if not parts:
        return ''
    return ('<p class="reading-itinerary-mention"><strong>Por dónde empezar:</strong> es ' + (', '.join(parts[:-1]) + ' y ' + parts[-1] if len(parts) > 1 else parts[0]) + '.</p>')


def work_year_label(year):
    """Año de una obra en la ficha de autor: los a. C. llegan en negativo (Lao-Tse, Homero)."""
    return f'{-year} a. C.' if year < 0 else str(year)


def author_text_sections(a, t, selected, related_by_name, editions=('author-books', 'Ediciones en España')):
    """Secciones del texto propio: (índice de la página, antes de las ediciones, después de las ediciones).

    `editions` es la sección de ediciones que existe en la página (ancla, rótulo), o None: un autor con solo
    próximas ediciones no tiene #author-books y el índice enlazaba un ancla inexistente (pa11y, 10/12)."""
    name = a['nombre']
    by_key = {}
    for b in selected:
        by_key.setdefault(edition_key(b['titulo']), b)
    link = lambda title: author_title_link(title, a, by_key)
    nav = [('empezar', 'Por dónde empezar'), ('obras', 'Libros en orden')] + ([editions] if editions else [])
    before = render_reading_itinerary('empezar', 'Por dónde empezar a leer a ' + name, author_itinerary_steps(a, t, selected))
    before += ('<section class="catalogue-author-text" aria-labelledby="obras"><h2 id="obras">Libros de ' + esc(name) + ' en orden de publicación</h2>'
               '<p>Año de la primera edición original.</p><ol class="catalogue-author-works">'
               + ''.join('<li><span class="catalogue-author-works__year">' + work_year_label(w['anio']) + '</span> ' + link(w['titulo'])
                         + (' <span class="catalogue-author-works__original">(' + esc(w['titulo_original']) + ')</span>' if w.get('titulo_original') else '')
                         + (' · <span>' + esc(w['saga']) + '</span>' if w.get('saga') else '') + '</li>' for w in t['obras']) + '</ol></section>')
    if t.get('sagas'):
        nav.insert(2, ('sagas', 'Sagas'))
        before += ('<section class="catalogue-author-text" aria-labelledby="sagas"><h2 id="sagas">Sagas de ' + esc(name) + ' y orden de lectura</h2>'
                   + ''.join('<h3>' + esc(s['nombre']) + '</h3><ol class="catalogue-author-works">' + ''.join('<li>' + link(x) + '</li>' for x in s['libros']) + '</ol>' for s in t['sagas'])
                   + '</section>')
    paragraphs = [p.strip() for p in t['biografia'].split('\n\n') if p.strip()]
    after = ('<section class="catalogue-author-text" aria-labelledby="biografia"><h2 id="biografia">Biografía de ' + esc(name) + '</h2>' + ''.join('<p>' + esc(p) + '</p>' for p in paragraphs)
             + '<p class="catalogue-source">Fuentes: ' + ' · '.join(('<a href="' + esc(f['url']) + '" target="_blank" rel="noopener noreferrer">' + esc(f.get('titulo') or f['url']) + NEW_TAB + '</a>')
                                                                  if third_party_links.alive(f['url']) else esc(f.get('titulo') or f['url']) for f in t['fuentes'])
             + ('. Revisado ' + esc(_on_date(life_date_label(t['fecha_revision']))) if t.get('fecha_revision') else '') + '.</p></section>')
    nav.append(('biografia', 'Biografía'))
    similar = [(related_by_name[x['nombre']], x['motivo']) for x in t.get('parecidos', []) if x.get('nombre') in related_by_name]
    if similar:
        after += ('<section class="catalogue-author-text" aria-labelledby="parecidos"><h2 id="parecidos">Si te gusta ' + esc(name) + '</h2><ul class="catalogue-author-start">'
                  + ''.join('<li><strong><a href="' + esc(author_url(o)) + '">' + esc(o['nombre']) + '</a></strong><p>' + esc(m) + '</p></li>' for o, m in similar) + '</ul></section>')
        nav.append(('parecidos', 'Autores parecidos'))
    nav.append(('author-faq', 'Preguntas frecuentes'))
    nav_html = ('<nav class="catalogue-author-toc" aria-label="En esta página"><p>En esta página:</p><ul>'
                + ''.join('<li><a href="#' + i + '">' + esc(label) + '</a></li>' for i, label in nav) + '</ul></nav>')
    return nav_html, before, after


def author_lead(a, genre_names, person_like, summary):
    """Entradilla de un autor sin biografía: quién es según Wikidata («economista indio», con años) si se sabe, y si no
    la frase de géneros. Un colectivo se queda con el recuento."""
    tail = ' Aquí están sus ediciones con fecha y sello, y los próximos lanzamientos.'
    dead = bool(a.get('fallecimiento'))
    if person_like and a.get('wikidata_descripcion'):
        born = (a.get('nacimiento') or '')[:4]
        years = born + ('–' + a['fallecimiento'][:4] if dead and born else '')
        return (a['nombre'] + (' (' + years + ')' if years else '') + (' fue ' if dead else ' es ') + a['wikidata_descripcion'] + '.'
                + (' En este catálogo, sobre todo ' + ' y '.join(genre_names) + '.' if genre_names else '') + tail)
    if genre_names and person_like:
        return a['nombre'] + (' escribió sobre todo ' if dead else ' escribe sobre todo ') + ' y '.join(genre_names) + '.' + tail
    return summary


_ROLE_STEMS = ('escritor', 'novelista', 'poeta', 'periodista', 'ensayista', 'guionista', 'dramaturg', 'historiador', 'filósof',
               'psicólog', 'ilustrador', 'dibujante', 'divulgador', 'profesor', 'médic', 'científic', 'economista', 'investigador',
               'traductor', 'autor', 'cociner', 'chef', 'psiquiatra', 'neurocientífic', 'biólog', 'físic', 'abogad', 'empresari',
               'actor', 'actriz', 'cantante', 'músic', 'humorista', 'presentador', 'entrenador', 'nutricionista', 'creador',
               'pedagog', 'sociólog', 'antropólog', 'arqueólog', 'astrofísic', 'matemátic', 'veterinari', 'fotógraf', 'cineasta',
               'director', 'politólog', 'teólog', 'monje', 'chamán', 'maestr', 'terapeuta', 'psicoterapeuta', 'educador', 'artista')
_ROLE = re.compile(r'\b(?:es|fue|era)\s+(?:(?:una|un)\s+)?([^.;:()]{4,90}?)(?=\s+(?:nacid[oa]|que|con|cuy[oa]s?|conocid[oa]|especializad[oa]|'
                   r'licenciad[oa]|doctor[a]?|graduad[oa]|afincad[oa]|residente|reconocid[oa]|considerad[oa]|famos[oa]|ganador[a]?|'
                   r'premiad[oa]|y\s+(?:vive|reside|trabaja)|autor[a]?\s+de|desde|en\s+\w+)\b|[.;(]|$)')


def author_role(text):
    """«escritor y guionista británico» de «Neil Gaiman es un escritor y guionista británico nacido en…». Solo si empieza
    por un oficio: «es la séptima novela de…» no es un oficio y no da nada."""
    m = _ROLE.search(text or '')
    role = m.group(1).strip(' ,') if m else ''
    return role if role and len(role) <= 60 and role.lower().startswith(_ROLE_STEMS) else ''


def _short_title(t, limit=40):
    """Título para un snippet: sin «(ed. actualizada)» y, si es largo, hasta el subtítulo."""
    t = ' '.join(re.sub(r'\((?:ed\.|edición|edicion)[^)]*\)', '', t).split())
    if len(t) > limit:
        for sep in (':', '. ', ' (', ' - ', ' / '):
            if sep in t and 3 <= t.index(sep) <= limit:
                return t[:t.index(sep)].strip()
    return t if len(t) <= limit else ''


def _some(titles, n):
    return ', '.join(titles[:n]) + ' y más' if len(titles) > n else _join_titles(titles[:n])


def _join_titles(titles, last=' y '):
    return titles[0] if len(titles) == 1 else ', '.join(titles[:-1]) + last + titles[-1]


def author_seo(a, selected, own, genres, has_bio, person_like):
    """(title, description) de la ficha de autor, con lo que se busca («libros de X», «X libros en orden», «por dónde
    empezar con X») y datos propios de la persona (oficio, títulos, sagas, editorial) en vez de una plantilla común."""
    name = a['nombre']
    titles = []
    for b, _ in group_editions(selected):
        t = _short_title(b['titulo'])
        if t and t not in titles:
            titles.append(t)
    bio_text = (own or {}).get('intro') or a.get('biografia_breve') or (a.get('descripcion') if a.get('tipo') != 'bibliografico' else '')
    role = author_role(bio_text) if person_like else ''
    genre = genres[0]['nombre'].lower() if genres else ''
    who = name + (', ' + role if role else '')

    def fit(options, limit):
        return next((o for o in options if o and len(o) <= limit), options[-1])

    if own:
        starts = [_short_title(x['titulo']) for x in own.get('por_donde_empezar', [])]
        starts = [s for s in starts if s][:3]
        saga = own['sagas'][0]['nombre'] if own.get('sagas') else ''
        rest = (' Sagas como ' + saga + ', biografía' if saga else ' Biografía') + ' y novedades en España.'
        meta = fit(['Libros de ' + name + ' en orden y por dónde empezar: ' + _join_titles(starts[:n], ' o ') + '.' + r
                    for n in (3, 2, 1) if len(starts) >= n for r in (rest, ' Orden de lectura y biografía.')]
                   + [name + ': libros en orden de publicación, por dónde empezar' + (', sagas' if saga else '') + ' y biografía.'], 158)
        years = (' (' + a['nacimiento'][:4] + '–' + a['fallecimiento'][:4] + ')') if a.get('fallecimiento') and a.get('nacimiento') else ''
        title = fit([name + years + ': libros en orden' + (', sagas' if saga else '') + ' y por dónde empezar',
                     name + years + ': libros en orden y por dónde empezar', name + ': libros en orden y biografía'], 60)
        return title, meta
    if not person_like:
        meta = fit([name + ': ' + _join_titles(titles[:n]) + '. Sinopsis, fecha de publicación y dónde comprarlos.' for n in (3, 2, 1) if len(titles) >= n]
                   + [name + ': libros, fechas de publicación y dónde comprarlos.'], 158)
        return 'Libros de ' + name + ': títulos y novedades', meta
    tail_bio = ', biografía' if has_bio else ''
    if len(selected) == 1:
        b = selected[0]
        facts = ', '.join(str(v) for v in (b.get('editorial'), (b.get('fecha_publicacion') or '')[:4] or b.get('anio_publicacion')) if v)
        t = titles[0] if titles else _short_title(b['titulo'], 70) or b['titulo']
        meta = fit(['«' + t + '», de ' + who + ': sinopsis' + (', edición (' + facts + ')' if facts else '') + tail_bio + ' y dónde comprarlo.',
                    '«' + t + '», de ' + name + ': sinopsis' + (', edición (' + facts + ')' if facts else '') + tail_bio + ' y dónde comprarlo.',
                    '«' + t + '», de ' + name + ': sinopsis' + tail_bio + ' y dónde comprarlo.',
                    'Libros de ' + name + ': sinopsis' + tail_bio + ' y dónde comprarlos.'], 158)
        title = fit(['Libros de ' + name + ': «' + t + '»' + (' y biografía' if has_bio else ''), 'Libros de ' + name + ': «' + t + '»', 'Libros de ' + name + (' y biografía' if has_bio else '')], 60)
        return title, meta
    lead = 'Libros de ' + who + (' (' + genre + ')' if genre and not role else '') + ': '
    meta = fit([lead + _some(titles, n) + '. Sinopsis, novedades' + tail_bio + ' y dónde comprarlos.' for n in (3, 2, 1) if len(titles) >= n]
               + ['Libros de ' + name + ': ' + _join_titles(titles[:n]) + '. Sinopsis' + tail_bio + ' y dónde comprarlos.' for n in (2, 1) if len(titles) >= n]
               + ['Libros de ' + name + ': ' + str(len(selected)) + ' títulos con sinopsis, novedades' + tail_bio + ' y dónde comprarlos.'], 158)
    title = fit(['Libros de ' + name + ': ' + _some(titles, n) for n in (2, 1) if len(titles) >= n]
                + ['Libros de ' + name + (' y biografía' if has_bio else ': títulos y novedades')], 60)
    return title, meta


@functools.lru_cache(maxsize=1)
def _atlas():
    """El Atlas literario publicado, para los enlaces inversos de las fichas de autor. Sin datos del Atlas
    (worktree o prueba mínima) no hay sección: nunca se inventa un lugar."""
    path = ROOT / 'data' / 'atlas' / 'catalogue.json'
    if not path.is_file():
        return None, None
    import importlib.util
    spec = importlib.util.spec_from_file_location('build_atlas_pages', ROOT / 'scripts' / 'build-atlas-pages.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module, module.load_atlas(path)


def author_atlas_places(a):
    """«Lugares vinculados a X»: los del Atlas con una relación aprobada con el autor o con una obra suya
    (build-atlas-pages.places_for_author). Enlaza a la ficha del lugar o a la página que lo explica."""
    module, atlas = _atlas()
    places = module.places_for_author(atlas, a['nombre']) if atlas else []
    if not places:
        return ''
    rows = ''.join('<li><a href="'+esc(x['href'])+'">'+esc(x['name'])+'</a>'+(' · '+esc(x['where']) if x['where'] else '')
                   +'<br><small>'+esc(x['reason'])+(': '+esc(x['note']) if x['note'] else '')+'</small></li>' for x in places)
    return ('<section class="catalogue-author-atlas" aria-labelledby="author-atlas"><h2 id="author-atlas">Lugares vinculados a '+esc(a['nombre'])+'</h2>'
            '<p>Del <a href="/atlas-literario/">Atlas literario</a>: sitios que se pueden visitar, con su relación documentada.</p>'
            '<ul>'+rows+'</ul></section>')


def render_author(a,data,books,template,all_authors=(),anchor=None):
    selected=_newest_first([b for b in books if a['nombre'] in b['autores']])
    canonical=SITE+author_url(a)
    anchor=anchor or data_anchor(books)
    topics={c['id']:c for b in selected for c in categories(data,b) if c['tipo'] in {'genero','tematica'}}
    genres=author_genres(data,selected)
    publishers={b.get('editorial_slug') or b.get('editorial'):b for b in selected if b.get('editorial')}
    count=len(selected)
    person_like=a['nombre'] not in COLLECTIVE_AUTHORS and a.get('entidad') != 'organizacion'
    summary=a['nombre']+': '+str(count)+(' libro disponible' if count==1 else ' libros disponibles')+' en este catálogo.'
    has_bio=bool(a.get('biografia_breve')) or a.get('tipo') != 'bibliografico'
    genre_names=[g['nombre'].lower() for g in genres[:2]]
    genre_line=author_lead(a,genre_names,person_like,summary)
    own=AUTHOR_TEXTS.get(a.get('slug')) if person_like else None
    bio=a.get('biografia_breve') or (a['descripcion'] if a.get('tipo') != 'bibliografico' else genre_line)
    if own:
        bio=own['intro']
        has_bio=True
    biography_source='' if own else ('<p class="catalogue-source"><a href="'+esc(a['biografia_fuente_url'])+'" target="_blank" rel="noopener noreferrer">Nota biográfica: '+esc(a.get('biografia_fuente_nombre') or urlparse(a['biografia_fuente_url']).netloc.removeprefix('www.') or 'Fuente biográfica')+' ↗'+NEW_TAB+'</a>'+(' · Texto de Wikipedia con licencia CC BY-SA 4.0' if a.get('biografia_fuente_nombre') == 'Wikipedia' else '')+'</p>') if a.get('biografia_breve') else ''
    context='<section aria-labelledby="author-context"><h2 id="author-context">Su obra en este catálogo</h2><p>'+esc(summary)+'</p>'
    if topics:
        context+='<p>Géneros y temas presentes en sus libros:</p>'+tags(list(topics.values()), hubs=genre_hub_ids(data, books))
    if publishers:
        context+='<p>Editoriales: '+', '.join(publisher_link(b) for b in publishers.values())+'.</p>'
    related=similar_authors(a,data,books,all_authors) if all_authors else []
    related_pool={o['nombre']:o for o in (similar_authors(a,data,books,all_authors,limit=8) if own and all_authors else [])}
    if related and not (own and any(x.get('nombre') in related_pool for x in own.get('parecidos',[]))):
        context+='<p>Autores de géneros parecidos: '+', '.join('<a href="'+esc(author_url(o))+'">'+esc(o['nombre'])+'</a>' for o in related)+'.</p>'
    context+='</section>'
    sponsored=' target="_blank" rel="sponsored nofollow noopener noreferrer"'
    today=(anchor or '')[:10]
    # Próximo = su primer día posible cae después de hoy: una fecha parcial del mes en curso sigue en la lista.
    upcoming=sorted((b for b in selected if today and release_lower_bound(b)>today),key=lambda b:(release_lower_bound(b),b['titulo']))
    upcoming_ids={b['id'] for b in upcoming}
    released=[b for b in selected if b['id'] not in upcoming_ids]
    groups=group_editions(released)
    items=''
    for b,others in groups:
        metadata=' · '.join(v for v in (edition_date_html(b),esc(b.get('editorial') or ''),(str(b['numero_paginas'])+' páginas') if b.get('numero_paginas') else '') if v)
        buy=amazon_destination(b)
        # Formato y precio vigente del enlace del botón: lo mismo que dice el botón de la ficha del libro.
        price=buy_suffix(b, anchor)
        more=('<p>Otras ediciones: '+', '.join('<a href="'+url(o)+'">'+esc(' · '.join(str(v) for v in (o.get('editorial'),publication_date_label(o)) if v) or o['titulo'])+'</a>' for o in others)+'</p>') if others else ''
        items+=('<li><a href="'+url(b)+'">'+image(b,True)+'<span>'+esc(b['titulo'])+'</span></a><p>'+metadata+'</p>'+more
                +('<a class="catalogue-buy-link" href="'+esc(buy)+'"'+sponsored+' aria-label="Comprar «'+esc(b['titulo'])+'» en Amazon'+price+' (otra pestaña)">'+amazon_action_label(b)+price+' <span aria-hidden="true">↗</span></a>' if buy else '')+'</li>')
    coming=''
    for b in upcoming:
        buy=amazon_destination(b)
        metadata=' · '.join(v for v in ('Salida prevista: '+edition_date_html(b),esc(b.get('editorial') or '')) if v)
        coming+=('<li><a href="'+url(b)+'">'+image(b,True)+'<span>'+esc(b['titulo'])+'</span></a><p>'+metadata+'</p>'
                 +('<a class="catalogue-buy-link" href="'+esc(buy)+'"'+sponsored+' aria-label="Ver «'+esc(b['titulo'])+'» en Amazon (otra pestaña)">Ver en Amazon <span aria-hidden="true">↗</span></a>' if buy else '')+'</li>')
    upcoming_html=('<section aria-labelledby="author-upcoming"><h2 id="author-upcoming">Próximas ediciones</h2><p>Por fecha de salida prevista, de la más cercana a la más lejana.</p><ul class="catalogue-author-books">'+coming+'</ul></section>') if coming else ''
    works=len(group_editions(selected))
    count_text=(str(count)+(' libro' if count==1 else ' libros')+' en el catálogo') if works==count else (str(count)+' ediciones · '+str(works)+(' obra' if works==1 else ' obras'))
    count_anchor='#author-books' if items else ('#author-upcoming' if coming else '')
    count_html=('<a href="'+count_anchor+'">'+count_text+'</a>') if count_anchor else count_text
    breakdown_html=('<span class="catalogue-author-breakdown"> · '+str(len(upcoming))+(' próxima edición' if len(upcoming)==1 else ' próximas ediciones')+'</span>') if upcoming else ''
    life=life_line(a) if person_like else ''
    hubs=genre_hub_ids(data,books)
    chips=''.join('<li><a href="'+tag_href(g,hubs)+'"'+genre_attr([g])+'>'+esc(g['nombre'])+'</a></li>' for g in genres[:3])
    cta=('<p class="catalogue-author-cta"><a class="catalogue-buy-link" href="'+esc(amazon_author_destination(a,selected))+'"'+sponsored+'>'+amazon_author_label(a,selected)+' <span aria-hidden="true">↗</span>'+NEW_TAB+'</a></p>') if person_like else ''
    photo=('<figure class="catalogue-author-figure">'+author_photo(a,False)+'</figure>') if person_like else ''
    faq=author_faq(a,selected,genres,anchor) if person_like else []
    toc=before=after=''
    if own:
        editions=('author-books','Ediciones en España') if items else (('author-upcoming','Próximas ediciones') if coming else None)
        toc,before,after=author_text_sections(a,own,selected,related_pool,editions)
        # Las del catálogo que el texto propio ya responde (nacimiento, géneros) ceden su sitio a las suyas.
        faq=[(x['pregunta'],x['respuesta']) for x in own['faq']]+[(q,r) for q,r in faq if not q.startswith(('¿Cuándo nació','¿Qué tipo de libros escribe'))]
    shown_ids=[(AUTHOR_ID_LABELS[k],a['identificadores'][k]) for k in ('web','wikipedia') if k in a.get('identificadores',{}) and (k!='web' or third_party_links.alive(a['identificadores'][k]))]
    links=('<p class="catalogue-source">Más sobre '+esc(a['nombre'])+': '+' · '.join('<a href="'+esc(h)+'" target="_blank" rel="noopener noreferrer">'+esc(t)+NEW_TAB+'</a>' for t,h in shown_ids)+'</p>') if shown_ids else ''
    faq_html=('<section aria-labelledby="author-faq" class="catalogue-faq"><h2 id="author-faq">Preguntas frecuentes sobre '+esc(a['nombre'])+'</h2>'+''.join('<details class="catalogue-details"><summary>'+esc(q)+'</summary><p>'+esc(r)+'</p></details>' for q,r in faq)+'</section>') if faq else ''
    trail=[('Inicio','/'),('Libros recomendados','/recomendaciones/'),('Autores',AUTHORS_BASE),(a['nombre'],author_url(a))]
    crumbs=''.join('<li><a href="'+href+'">'+esc(label)+'</a></li>' for label,href in trail[:-1])+'<li aria-current="page">'+esc(a['nombre'])+'</li>'
    main=('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue catalogue-author-page" data-family="recomendaciones"><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol>'+crumbs+'</ol></nav>'
          '<header class="catalogue-author-hero'+(' catalogue-author-hero--photo' if photo else '')+'">'+photo+'<div><p class="eyebrow">Autores · Libros recomendados</p><h1>'+esc(a['nombre'])+'</h1>'
          +('<p class="catalogue-author-life">'+esc(life)+'</p>' if life else '')+'<p class="catalogue-author-count">'+count_html+breakdown_html+'</p>'+release_milestones(selected,anchor)+('<ul class="catalogue-tags catalogue-tags--compact">'+chips+'</ul>' if chips else '')
          +'<p>'+esc(bio)+'</p>'+biography_source+links+cta+'</div></header>'+toc+before
          +upcoming_html+('<section aria-labelledby="author-books"><h2 id="author-books">Libros de '+esc(a['nombre'])+'</h2><p>Ediciones ordenadas de la más reciente a la más antigua.</p><ul class="catalogue-author-books">'+items+'</ul></section>' if items else '')
          +after+(author_atlas_places(a) if person_like else '')+context+faq_html+'<div class="catalogue-end"><a class="text-action" href="'+AUTHORS_BASE+'">Ver todos los autores</a> <a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div>'
          +(('<p class="catalogue-source"><a href="'+PHOTO_CREDITS_URL+'#'+esc(a['slug'])+'">Créditos de la foto</a></p>') if photo and a.get('foto') else '')+'</main>')
    person={'@type':'Person' if person_like else 'Organization','@id':canonical+'#person','name':a['nombre'],'url':canonical,'description':bio}
    if a.get('nacimiento'):
        person['birthDate']=a['nacimiento']
    if a.get('fallecimiento'):
        person['deathDate']=a['fallecimiento']
    if a.get('foto'):
        person['image']=photo_object(a)
    if genres and person_like:
        person['knowsAbout']=[g['nombre'] for g in genres[:5]]
    sources=[a['biografia_fuente_url']] if a.get('biografia_fuente_url') else ([source['url'] for source in a['fuentes']] if a.get('tipo') != 'bibliografico' else [])
    same=[u for u in sources if is_authority_url(u)]
    cited=list(dict.fromkeys(u for u in sources if not is_authority_url(u)))
    if a.get('wikidata'):
        same.append('https://www.wikidata.org/wiki/'+a['wikidata'])
    same+=[a['identificadores'][k] for k in AUTHOR_ID_LABELS if k in a.get('identificadores',{}) and (k!='web' or third_party_links.alive(a['identificadores'][k]))]
    if same:
        person['sameAs']=list(dict.fromkeys(same))
    modified=max(collection_modified(a,selected),(own or {}).get('fecha_revision',''))
    graph=[person,{'@type':'CollectionPage','@id':canonical,'url':canonical,'name':a['nombre']+' · Información y libros','dateModified':modified,'mainEntity':{'@id':canonical+'#person'},'hasPart':[{'@id':SITE+url(b)+'#book'} for b in selected],**({'citation':cited} if cited else {})},_breadcrumb_schema(trail)]
    if own:
        graph.append({'@type':'ItemList','@id':canonical+'#obras','name':'Libros de '+a['nombre']+' en orden de publicación','itemListOrder':'https://schema.org/ItemListOrderAscending',
                      'itemListElement':[{'@type':'ListItem','position':i,'item':{'@type':'Book','name':w['titulo'],**({'datePublished':f"{w['anio']:04d}"} if 0 < w['anio'] <= int((anchor or data_anchor(books))[:4]) else {}),'author':{'@id':canonical+'#person'}}} for i,w in enumerate(own['obras'],1)]})
        if (route:=itinerary_schema(canonical,'por-donde-empezar','Por dónde empezar a leer a '+a['nombre'],author_itinerary_steps(a,own,selected))):
            graph.append(route)
    elif selected and person_like:
        graph.append({'@type':'ItemList','@id':canonical+'#libros','name':'Libros de '+a['nombre'],'numberOfItems':len(selected),
                      'itemListElement':[{'@type':'ListItem','position':i,'url':SITE+url(b)} for i,b in enumerate(selected,1)]})
    schema={'@context':'https://schema.org','@graph':graph}
    title,meta=author_seo(a,selected,own,genres,has_bio,person_like)
    if len(title)+len(' | David Porto Díaz')<=75:
        title+=' | David Porto Díaz'
    return render_detail_page(template,main,canonical,title,meta if a.get('tipo') != 'bibliografico' or count else bio,schema,selected[0] if selected else None)

def release_milestones(selected, anchor):
    """«Último libro» (publicado, fecha <= hoy en Madrid) y «Próximo» (el más cercano después de hoy) de una
    lista de libros: cabecera común de autor y sello. Una fecha parcial (año o año-mes) solo cuenta si cae
    entera antes o después de hoy; la del mes en curso no se clasifica, para no inventar el día."""
    anchor = (anchor or '')[:10]
    if not anchor:
        return ''

    def when(b):
        exact = b.get('fecha_publicacion')
        if exact:
            return exact, (exact <= anchor) - (exact > anchor)
        partial = str(b.get('fecha_publicacion_parcial') or b.get('anio_publicacion') or '')
        if not partial:
            return partial, 0
        today = anchor[:len(partial)]
        return partial, (partial < today) - (partial > today)

    dated = [(when(b), b) for b in selected]
    past = sorted(((k, b) for (k, s), b in dated if s > 0), key=lambda x: (x[0], x[1]['titulo']), reverse=True)
    future = sorted(((k, b) for (k, s), b in dated if s < 0), key=lambda x: (x[0], x[1]['titulo']))
    rows = []
    for label, pick in (('Última publicación', past), ('Próximo', future)):
        if pick:
            b = pick[0][1]
            day = publication_date_label(b)
            rows.append('<li><span>' + label + ':</span> <a href="' + url(b) + '">' + esc(b['titulo']) + '</a>'
                        + (' <span class="catalogue-milestone-date">(' + esc(day) + ')</span>' if day else '') + '</li>')
    return ('<ul class="catalogue-milestones">' + ''.join(rows) + '</ul>') if rows else ''


def _newest_first(books):
    return sorted(books, key=lambda b: (b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial') or str(b.get('anio_publicacion', '')), b['titulo']), reverse=True)


def _book_items(selected):
    """Lista de libros con los datos de la edición."""
    items = ''
    for b in selected:
        metadata = ' · '.join(str(v) for v in (publication_date_label(b), b.get('editorial'), (str(b['numero_paginas']) + ' páginas') if b.get('numero_paginas') else '') if v)
        items += ('<li><a href="' + url(b) + '" target="_blank" rel="noopener noreferrer">' + image(b, True) + '<span>' + esc(b['titulo']) + '</span>' + NEW_TAB + '</a><p>' + esc(metadata) + '</p></li>')
    return items


def _breadcrumb_schema(trail):
    return {'@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'name': label, 'item': SITE + href} for i, (label, href) in enumerate(trail)]}


def render_publisher(p, data, books, template, author_names=(), authors=(), page_number=1):  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    """Ficha de un sello que aparece en el catálogo (distinta del directorio de manuscritos).
    Con más de CATALOGUE_PAGE_SIZE libros sigue en .../pagina/N/: cada página lista solo sus libros (issue #1828)."""
    every = publisher_books(p, books)
    pages = max(1, math.ceil(len(every) / CATALOGUE_PAGE_SIZE))
    require(type(page_number) is int and 1 <= page_number <= pages, 'Página de sello fuera de rango')
    first = page_number == 1
    offset = (page_number - 1) * CATALOGUE_PAGE_SIZE
    selected = every[offset:offset + CATALOGUE_PAGE_SIZE]
    canonical = SITE + publisher_page_url(p, page_number)
    base = SITE + publisher_url(p)
    count = len(every)
    topics = {c['id']: c for b in every for c in categories(data, b) if c['tipo'] in {'genero', 'tematica'}}
    profiles_list = authors
    # Desempate por el nombre exacto: «Varios Autores»/«VARIOS AUTORES» empataban y el orden del set cambiaba la
    # página en cada ejecución (2026-11-06, --check fallaba en un sello distinto cada vez).
    authors = sorted({name for b in every for name in b['autores']}, key=lambda n: (n.casefold(), n))
    summary = p['nombre'] + (' (sello independiente)' if publisher_is_independent(p) else ' (' + p['grupo'] + ')') + ': ' + str(count) + (' libro' if count == 1 else ' libros') + ' en este catálogo, según las fichas oficiales de la editorial.'
    own = PUBLISHER_TEXTS.get(p['slug'])
    own_before, own_after = publisher_text_sections(p, own) if own else ('', '')
    own_sources = [f for f in (own or {}).get('fuentes', []) if f['url'] not in {s['url'] for s in p['fuentes']}]
    belongs = 'Es un sello independiente' if publisher_is_independent(p) else 'Pertenece a ' + esc(p['grupo'])
    context = '<section aria-labelledby="publisher-context"><h2 id="publisher-context">Este sello en el catálogo</h2><p>' + belongs + ' y reúne ' + str(count) + (' libro' if count == 1 else ' libros') + ' de este catálogo (no toda su producción).</p>'
    if topics:
        context += '<p>Géneros y temas de sus libros:</p>' + tags(list(topics.values()), hubs=genre_hub_ids(data, books))
    if authors:
        profiles = {a['nombre']: a for a in profiles_list}
        named = authors
        if len(authors) > PUBLISHER_AUTHORS_SHOWN:
            books_by = {n: sum(n in b['autores'] for b in every) for n in authors}
            named = sorted(authors, key=lambda n: -books_by[n])[:PUBLISHER_AUTHORS_SHOWN]
        rest = len(authors) - len(named)
        context += ('<p>' + ('Autores con más libros' if rest else 'Autores') + ': '
                    + ', '.join('<a href="' + author_url(profiles[n]) + '">' + esc(n) + '</a>' if n in profiles else esc(n) for n in named)
                    + (' y ' + str(rest) + (' autor más' if rest == 1 else ' autores más') if rest else '') + '.</p>')
    context += '</section>'
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Editoriales del catálogo', '/recomendaciones/editoriales/'), (p['nombre'], publisher_url(p))]
    coming, recent = publisher_release_blocks(every, data_anchor(books))
    releases = ''
    if coming:
        releases += '<section aria-labelledby="publisher-upcoming"><h2 id="publisher-upcoming">Próximos lanzamientos</h2><ul class="catalogue-author-books">' + _book_items(coming) + '</ul></section>'
    if recent:
        releases += '<section aria-labelledby="publisher-recent"><h2 id="publisher-recent">Novedades de los últimos ' + str(PUBLISHER_RECENT_DAYS) + ' días</h2><ul class="catalogue-author-books">' + _book_items(recent) + '</ul></section>'
    if not first:
        trail.append(('Página ' + str(page_number), publisher_page_url(p, page_number)))
        own_before = own_after = context = releases = ''
    toc = publisher_toc(own_before + context + releases) if first else ''
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">' + esc(trail[-1][0]) + '</li>'
    heading = esc(p['nombre']) if first else esc(p['nombre']) + ': página ' + str(page_number)
    lead = (('<p>' + esc(own['intro']) + '</p>' if own else '') + '<p>' + esc(summary) + '</p>') if first else ('<p>' + esc(summary) + ' <a class="text-action" href="' + publisher_url(p) + '">Volver a la ficha del sello</a></p>')
    position = ('<p class="catalogue-count-line">Mostrando ' + str(offset + 1) + '–' + str(offset + len(selected)) + ' de ' + str(count) + ' libros.</p>') if pages > 1 else ''
    sources = ('<details class="catalogue-details"><summary>Fuentes</summary><ul>' + ''.join('<li><a href="' + esc(s['url']) + '" target="_blank" rel="noopener noreferrer">' + esc(s['titulo']) + NEW_TAB + '</a></li>' for s in p['fuentes'])
               + ''.join('<li>' + ('<a href="' + esc(f['url']) + '" target="_blank" rel="noopener noreferrer">' + esc(f['titulo']) + NEW_TAB + '</a>' if third_party_links.alive(f['url']) else esc(f['titulo'])) + '</li>' for f in own_sources)
               + '</ul>' + ('<p class="catalogue-source">Historia y preguntas revisadas ' + esc(_on_date(life_date_label(own['fecha_revision']))) + '.</p>' if own and own.get('fecha_revision') else '') + '</details>') if first and (p['fuentes'] or own_sources or (own and own.get('fecha_revision'))) else ''
    cuerpo = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue catalogue-author-page" data-family="recomendaciones"><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol>' + crumbs + '</ol></nav>'
            '<header class="catalogue-author-hero"><p class="eyebrow">Editoriales · Libros recomendados</p><h1>' + heading + '</h1>' + lead + (release_milestones(every, data_anchor(books)) + publisher_amazon_cta(p) if first else '') + '</header>' + toc + releases + own_before + context
            + '<section aria-labelledby="publisher-books"><h2 id="publisher-books">Libros de ' + esc(p['nombre']) + ' en el catálogo</h2><p>Ediciones ordenadas de la más reciente a la más antigua.</p>' + position + '<ul class="catalogue-author-books">' + _book_items(selected) + '</ul>'
            + catalogue_pager(page_number, pages, publisher_url(p)) + '</section>' + own_after + sources
            + '<div class="catalogue-end"><a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div></main>')
    # Un sello que comparte nombre con un autor (p. ej. «DK») se distingue para no mezclar entidades.
    org_name = p['nombre'] + ' (editorial)' if p['nombre'] in author_names else p['nombre']
    org = {'@type': 'Organization', '@id': base + '#org', 'name': org_name, 'url': base}
    if not publisher_is_independent(p):
        org['parentOrganization'] = {'@type': 'Organization', 'name': p['grupo']}
    if own:
        org['description'] = own['intro']
        if own.get('fundacion'):
            org['foundingDate'] = str(own['fundacion'])
    name = p['nombre'] + ' · Libros del catálogo' + ('' if first else ': página ' + str(page_number))
    schema = {'@context': 'https://schema.org', '@graph': [org, {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': name, 'dateModified': max(collection_modified(p, every), (own or {}).get('fecha_revision', '')), 'mainEntity': {'@id': base + '#org'}, 'hasPart': [{'@id': SITE + url(b) + '#book'} for b in selected]},
                                                  _breadcrumb_schema(trail)]}
    topic_names = [c['nombre'].lower() for c in topics.values() if c['tipo'] == 'genero'][:3]
    if first:
        meta = summary if len(summary) <= META_LIMIT else first_sentence(summary)
        meta = fill_meta(meta, [('Autores: ' + _join_es(authors[:3]) + '.') if authors else '', ('Géneros: ' + _join_es(topic_names) + '.') if topic_names else '', _years_phrase(every)])
    else:
        meta = 'Página ' + str(page_number) + ' de ' + str(pages) + ' de los libros de ' + p['nombre'] + ' en el catálogo, de los más recientes a los más antiguos.'
    return render_detail_page(template, cuerpo, canonical, name + ' | David Porto Díaz', meta, schema, selected[0] if selected else None)


# Páginas de género rastreables. Las etiquetas del catálogo filtran con un fragmento (#genero=…) que ningún buscador ni
# asistente de IA indexa: sin estas páginas, «novedades de romantasy» o «próximos libros de terror» no tenían una URL
# que responder. Solo para géneros con libros suficientes para ser una lista útil (no páginas casi vacías).
GENRE_HUB_MIN = 20
GENRE_HUB_LIST = 24      # «Más recientes» además de próximos y novedades: la página resume, el catálogo filtra
GENRE_HUB_UPCOMING = 12
GENRES_BASE = '/recomendaciones/generos/'
GENRE_INTROS = {}
GENRE_PICKS = {}
GENRE_PICKS_MIN = 4     # con menos libros vivos de la selección, la sección no se muestra


def load_genre_intros(root):
    path = root / 'data/reading-genre-intros.json'
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding='utf-8'))
    require(payload.get('schema_version') == 1 and isinstance(payload.get('generos'), dict), 'Contrato de introducciones de género inválido')
    for key, text in payload['generos'].items():
        require(SLUG.fullmatch(key) and isinstance(text, str) and 80 <= len(text) <= 600, f'Introducción de género inválida: {key}')
    return payload['generos']


def apply_moods(root, data):
    """Fija MOODS y MOOD_OPTIONS antes de pintar: lo llama render_outputs y quien pinte el hub suelto (tests)."""
    moods, mood_options = load_moods(root, data)
    MOODS.clear()
    MOODS.update(moods)
    MOOD_OPTIONS[:] = mood_options
    cfg = root / 'config/reading-moods.json'
    MOOD_DEFS.clear()
    if moods and cfg.exists():
        MOOD_DEFS.update(json.loads(cfg.read_text(encoding='utf-8')).get('emociones') or {})
    intros, picks = load_mood_texts(root)
    MOOD_INTROS.clear()
    MOOD_INTROS.update(intros)
    MOOD_PICKS.clear()
    MOOD_PICKS.update(picks)


def load_moods(root, data):
    """Emociones publicables por libro (data/reading-mood-verdicts.json, scripts/reading-mood-verdicts.py): solo las
    habilitadas y con la huella vigente, así que una sinopsis o unas categorías cambiadas apagan la emoción de ese
    libro en vez de dejarla desfasada. Sin fichero o sin emociones habilitadas no hay faceta."""
    cfg_path, path = root / 'config/reading-moods.json', root / 'data/reading-mood-verdicts.json'
    if not (cfg_path.exists() and path.exists()):
        return {}, []
    emociones = json.loads(cfg_path.read_text(encoding='utf-8')).get('emociones') or {}
    payload = json.loads(path.read_text(encoding='utf-8'))
    require(isinstance(payload, dict) and isinstance(payload.get('libros'), dict) and isinstance(payload.get('meta'), dict), 'Contrato de emociones inválido')
    moods = reading_moods.publicadas(data, payload, emociones)
    used = {m for ms in moods.values() for m in ms}
    return moods, [(reading_moods.PREFIJO + k, e['nombre']) for k, e in emociones.items() if k in used]


def load_genre_picks(root):
    """Selección editorial permanente «Por dónde empezar» por género (GPT UX r4, P0 n.º 3): {slug: [(id, motivo)]}.
    Es un fichero a mano; un id que ya no está publicado se salta al pintar, no tumba la generación."""
    path = root / 'data/reading-genre-picks.json'
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding='utf-8'))
    require(payload.get('schema_version') == 1 and isinstance(payload.get('generos'), dict), 'Contrato de selección por género inválido')
    picks = {}
    for key, items in payload['generos'].items():
        require(SLUG.fullmatch(key) and isinstance(items, list) and 1 <= len(items) <= 10, f'Selección de género inválida: {key}')
        seen = set()
        for item in items:
            require(isinstance(item, dict) and isinstance(item.get('id'), str) and item['id'] not in seen
                    and isinstance(item.get('motivo'), str) and 20 <= len(item['motivo']) <= 160, f'Libro de selección inválido en {key}')
            seen.add(item['id'])
        picks[key] = [(item['id'], item['motivo']) for item in items]
    return picks


def genre_picks(c, selected):
    """Libros de la selección que siguen en el género, en el orden editorial, y sus motivos."""
    by_id = {b['id']: b for b in selected}
    chosen = [(by_id[i], why) for i, why in GENRE_PICKS.get(c['slug'], ()) if i in by_id]
    return ([b for b, _ in chosen], {b['id']: why for b, why in chosen}) if len(chosen) >= GENRE_PICKS_MIN else ([], {})


def genre_url(c):
    return GENRES_BASE + c['slug'] + '/'


def genre_hubs(data, books):
    """Géneros públicos y activos con al menos GENRE_HUB_MIN libros publicados: [(categoría, libros)], por tamaño."""
    index = category_index(data)
    members = {}
    for b in books:
        for c in categories(data, b, index):
            if c['tipo'] == 'genero':
                members.setdefault(c['id'], (c, []))[1].append(b)
    hubs = [(c, selected) for c, selected in members.values() if len(selected) >= GENRE_HUB_MIN]
    return sorted(hubs, key=lambda h: (-len(h[1]), h[0]['nombre'].casefold(), h[0]['id']))


def genre_hub_ids(data, books):
    return cached(data, 'genre_hub_ids', lambda: {c['id'] for c, _ in genre_hubs(data, books)})


GENRE_LABELS = {'infantil': 'literatura infantil y juvenil', 'narrativa-juvenil': 'narrativa juvenil', 'guias-y-referencia': 'consulta y referencia'}


def _genre_label(c):
    """Nombre del género dentro de una frase («Libros de romantasy»), sin bajar siglas."""
    if c['id'] in GENRE_LABELS:
        return GENRE_LABELS[c['id']]
    return c['nombre'][:1].lower() + c['nombre'][1:] if c['nombre'][:2] != c['nombre'][:2].upper() else c['nombre']


def release_lower_bound(b):
    """Primer día posible de salida: exacto, o el primero del mes/año si solo se conoce eso (igual que facet_counts)."""
    if b.get('fecha_publicacion'):
        return b['fecha_publicacion']
    if b.get('fecha_publicacion_parcial'):
        return b['fecha_publicacion_parcial'] + '-01'
    if b.get('anio_publicacion'):
        return f"{b['anio_publicacion']}-01-01"
    return ''


def is_released(b, anchor):
    """Publicado con seguridad: su primer día posible ya pasó. Un mes o año futuro no cuenta como novedad."""
    lower = release_lower_bound(b)
    return bool(lower) and lower <= anchor


def genre_modified(selected, anchor):
    """La página cambia cuando cambia una ficha, cuando un libro sale (pasa de próximo a novedad) y cuando deja de ser
    novedad: la última de esas fechas que ya llegó. Sin las transiciones, lastmod se quedaba atrás del contenido."""
    stamps = [b['fecha_actualizacion'] for b in selected]
    for b in selected:
        day = b.get('fecha_publicacion')
        if day:
            for moment in (day, (date.fromisoformat(day) + timedelta(days=NOVELTY_DAYS + 1)).isoformat()):
                if moment <= anchor:
                    stamps.append(moment)
    return max(stamps)


def render_genre(c, selected, data, books, template, hubs, authors=()):
    """Página de un género: próximos lanzamientos, novedades, lo más reciente, autores, editoriales y géneros cercanos."""
    anchor = data_anchor(books)
    canonical = SITE + genre_url(c)
    label = _genre_label(c)
    # Próximos: solo con día exacto futuro (se anuncian por fecha). Uno con solo mes/año futuro no es próximo ni novedad.
    upcoming = sorted((b for b in selected if b.get('fecha_publicacion', '') > anchor), key=lambda b: (b['fecha_publicacion'], b['titulo'].casefold(), b['id']))
    released = _newest_first([b for b in selected if is_released(b, anchor)])
    recent = [b for b in released if badge(b, anchor) == 'novedad']
    shown_upcoming = upcoming[:GENRE_HUB_UPCOMING]
    shown_recent = recent[:GENRE_HUB_UPCOMING]
    picks, pick_notes = genre_picks(c, selected)
    seen = {b['id'] for b in shown_upcoming + shown_recent + picks}
    latest = [b for b in released if b['id'] not in seen][:GENRE_HUB_LIST]
    count = len(selected)
    profiles = {a['nombre']: a for a in authors}
    by_author = {}
    for b in selected:
        for name in b['autores']:
            if name not in COLLECTIVE_AUTHORS:
                by_author[name] = by_author.get(name, 0) + 1
    top_authors = sorted(by_author.items(), key=lambda kv: (-kv[1], kv[0].casefold(), kv[0]))[:12]
    by_publisher = {}
    for b in selected:
        if b.get('editorial'):
            by_publisher[b['editorial']] = by_publisher.get(b['editorial'], 0) + 1
    top_publishers = sorted(by_publisher.items(), key=lambda kv: (-kv[1], kv[0].casefold(), kv[0]))[:8]
    index = category_index(data)
    hub_by_id = {h['id']: h for h, _ in hubs}
    near = {}
    for b in selected:
        for other in categories(data, b, index):
            if other['tipo'] == 'genero' and other['id'] != c['id'] and other['id'] in hub_by_id:
                near[other['id']] = near.get(other['id'], 0) + 1
    near_genres = [hub_by_id[i] for i, _ in sorted(near.items(), key=lambda kv: (-kv[1], kv[0]))[:6]]

    def section(key, title, intro, items):
        return ('<section aria-labelledby="genre-' + key + '"><h2 id="genre-' + key + '">' + esc(title) + '</h2><p>' + esc(intro)
                + '</p><ul class="catalogue-author-books">' + _book_items(items) + '</ul></section>') if items else ''

    genre_steps = [(b, b['titulo'], ', '.join(b['autores']), pick_notes.get(b['id'], ''), None) for b in picks]

    summary = (c['nombre'] + ': ' + str(count) + (' libro' if count == 1 else ' libros') + ' en este catálogo'
               + (' (' + str(len(released)) + ' ya publicados y ' + str(len(upcoming)) + (' próximo lanzamiento' if len(upcoming) == 1 else ' próximos lanzamientos') + ')' if upcoming else '')
               + ', con fecha de salida, editorial y edición de cada uno.')
    facts = []
    if upcoming:
        facts.append('El próximo lanzamiento es «' + upcoming[0]['titulo'] + '», de ' + ', '.join(upcoming[0]['autores']) + ', previsto para el ' + publication_date_label(upcoming[0]) + '.')
    if released:
        facts.append('La última novedad publicada es «' + released[0]['titulo'] + '», de ' + ', '.join(released[0]['autores']) + ' (' + publication_date_label(released[0]) + (', ' + released[0]['editorial'] if released[0].get('editorial') else '') + ').')
    faq = [('¿Qué libros de ' + label + ' salen próximamente?',
            ('Los próximos, por fecha: ' + '; '.join('«' + b['titulo'] + '», de ' + ', '.join(b['autores']) + ' (' + publication_date_label(b) + ')' for b in upcoming[:3]) + '.') if upcoming
            else 'Ahora mismo no hay próximos lanzamientos de ' + label + ' en el catálogo.')]
    if released:
        faq.append(('¿Cuáles son las últimas novedades de ' + label + '?',
                    'Las más recientes: ' + '; '.join('«' + b['titulo'] + '», de ' + ', '.join(b['autores']) + ' (' + publication_date_label(b) + ')' for b in released[:3]) + '.'))
    if top_authors:
        faq.append(('¿Qué autores de ' + label + ' tienen más libros en el catálogo?', ', '.join(n + ' (' + str(k) + ')' for n, k in top_authors[:5]) + '.'))
    context = ('<section aria-labelledby="genre-context"><h2 id="genre-context">' + esc(c['nombre']) + ' en el catálogo</h2><p>' + esc(GENRE_INTROS.get(c['slug']) or c['descripcion']) + '</p>'
               + ''.join('<p>' + esc(f) + '</p>' for f in facts))
    if top_authors:
        context += '<p>Autores con más libros: ' + ', '.join(('<a href="' + author_url(profiles[n]) + '">' + esc(n) + '</a>' if n in profiles else esc(n)) + ' (' + str(k) + ')' for n, k in top_authors) + '.</p>'
    if top_publishers:
        context += '<p>Editoriales con más títulos: ' + ', '.join(esc(n) + ' (' + str(k) + ')' for n, k in top_publishers) + '.</p>'
    if moods_here := genre_mood_links(selected, mood_hub_keys(data, books)):
        context += '<p>Por emociones: ' + moods_here + '.</p>'
    if near_genres:
        context += '<p>Géneros cercanos: ' + ', '.join('<a href="' + genre_url(g) + '">' + esc(g['nombre']) + '</a>' for g in near_genres) + '.</p>'
    context += '<p><a href="/recomendaciones/#genero=' + esc(c['id']) + '">Ver los ' + str(count) + ' libros de ' + esc(label) + ' con filtros de formato, edad y precio</a>.</p></section>'
    # Accesos directos bajo el H1 (GPT UX r3 G3): solo a secciones que existen, más el catálogo filtrado.
    actions = ([('#genre-start', 'Por dónde empezar')] if picks else []) + ([('#genre-recent', 'Ver novedades')] if shown_recent else []) + ([('#genre-upcoming', 'Próximos lanzamientos')] if shown_upcoming else [])
    actions.append(('/recomendaciones/#genero=' + esc(c['id']), 'Todos los libros'))
    genre_actions = '<nav class="genre-actions" aria-label="Explorar ' + esc(label) + '">' + ''.join('<a href="' + h + '">' + esc(t) + '</a>' for h, t in actions) + '</nav>'
    # Intención de búsqueda (GPT UX r4 P1): con selección editorial la página responde también a «libros de X recomendados».
    heading = ('Libros de ' + label + ' recomendados: por dónde empezar, novedades y próximos lanzamientos' if picks
               else 'Libros de ' + label + ': novedades y próximos lanzamientos')
    faq_html = '<section aria-labelledby="genre-faq"><h2 id="genre-faq">Preguntas frecuentes sobre ' + esc(label) + '</h2>' + ''.join('<h3>' + esc(q) + '</h3><p>' + esc(a) + '</p>' for q, a in faq) + '</section>'
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue catalogue-author-page" data-family="recomendaciones"><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol><li><a href="/">Inicio</a></li><li><a href="/recomendaciones/">Libros recomendados</a></li><li><a href="' + GENRES_BASE + '">Géneros</a></li><li aria-current="page">' + esc(c['nombre']) + '</li></ol></nav>'
            '<header class="catalogue-author-hero"' + genre_attr([c]) + '><p class="eyebrow">Géneros · Libros recomendados</p><h1>' + esc(heading) + '</h1><p>' + esc(summary) + '</p>'
            + genre_actions + '</header>'
            + render_reading_itinerary('genre-start', 'Por dónde empezar con ' + label, genre_steps, ordered=False, intro='Una selección de lecturas para adentrarte en el género.')
            + section('recent', 'Novedades de ' + label, 'Publicados en los últimos ' + str(NOVELTY_DAYS) + ' días.', shown_recent)
            + genre_channel_cta(genre_channel([c]), 'genre')
            + section('upcoming', 'Próximos lanzamientos de ' + label, 'Por fecha de salida prevista, de la más cercana a la más lejana.', shown_upcoming)
            + section('latest', 'Más libros recientes de ' + label, 'Ediciones ordenadas de la más reciente a la más antigua.', latest)
            + context
            + faq_html
            + '<div class="catalogue-end"><a class="text-action" href="' + GENRES_BASE + '">Todos los géneros</a> · <a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div></main>')
    listed = picks + shown_recent + shown_upcoming + latest
    route = itinerary_schema(canonical, 'por-donde-empezar', 'Por dónde empezar con ' + label, genre_steps, ordered=False)
    item_list = {'@type': 'ItemList', '@id': canonical + '#lista', 'name': 'Libros de ' + label, 'numberOfItems': len(listed),
                 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': SITE + url(b), 'name': display_title(b['titulo'])} for i, b in enumerate(listed)]}
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': heading, 'description': summary,
         'inLanguage': 'es', 'about': {'@type': 'Thing', 'name': c['nombre']}, 'dateModified': genre_modified(selected, anchor),
         'mainEntity': {'@id': canonical + '#lista'}, 'isPartOf': {'@id': SITE + GENRES_BASE}},
        item_list,
        *([route] if route else []),
        _breadcrumb_schema([('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Géneros', GENRES_BASE), (c['nombre'], genre_url(c))])]}
    title = 'Libros de ' + label + (' recomendados y novedades' if picks else ': novedades y próximos') + ' | David Porto Díaz'
    if len(title) > 75:
        title = 'Libros de ' + label + (' recomendados y novedades' if picks else ': novedades y próximos')
    page = render_detail_page(template, main, canonical, title, summary, schema, (listed or selected)[0])
    feed = '<link rel="alternate" type="application/rss+xml" title="Novedades de ' + esc(label) + '" href="' + genre_url(c) + 'feed.xml">'
    return with_community_css(page.replace('</head>', feed + '\n</head>', 1))


GENRE_FEED_ITEMS = 30
NEWS_FEED_PATH = 'recomendaciones/novedades.xml'


def genre_feed_path(c):
    return genre_url(c).lstrip('/') + 'feed.xml'


def render_feed(title, link, description, selected, anchor, self_path):
    """RSS 2.0 de lo ya publicado, de lo más reciente a lo más antiguo; la fecha es la de salida del libro."""
    from email.utils import format_datetime
    released = _newest_first([b for b in selected if b.get('fecha_publicacion') and b['fecha_publicacion'] <= anchor])[:GENRE_FEED_ITEMS]
    def stamp(day):
        return format_datetime(datetime.combine(date.fromisoformat(day), datetime.min.time(), tzinfo=timezone.utc))
    items = ''.join('<item><title>' + esc(b['titulo'] + ' · ' + ', '.join(b['autores'])) + '</title><link>' + SITE + url(b) + '</link><guid isPermaLink="true">'
                    + SITE + url(b) + '</guid><pubDate>' + stamp(b['fecha_publicacion']) + '</pubDate><description>' + esc(clip(synopsis(b), 400)) + '</description></item>'
                    for b in released)
    last = stamp(released[0]['fecha_publicacion']) if released else ''
    return ('<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>' + esc(title) + '</title><link>' + SITE + link
            + '</link><atom:link href="' + SITE + '/' + self_path + '" rel="self" type="application/rss+xml"/>'
            + '<description>' + esc(description) + '</description><language>es-ES</language>' + ('<lastBuildDate>' + last + '</lastBuildDate>' if last else '') + items + '</channel></rss>\n')


def genre_redirect(slug):
    """Página mínima para un género que ya no llega al mínimo: noindex y vuelta al catálogo filtrado."""
    target = '/recomendaciones/#genero=' + esc(slug)
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="robots" content="noindex,follow">'
            '<meta http-equiv="refresh" content="0; url=' + target + '">'
            '<title>Género sin página propia</title></head><body><p><a href="' + target + '">Ver este género en el catálogo</a></p></body></html>\n')


def render_genres_index(hubs, books, template):
    canonical = SITE + GENRES_BASE
    anchor = data_anchor(books)
    rows = ''
    used = set()
    for c, selected in hubs:
        upcoming = sum(1 for b in selected if b.get('fecha_publicacion', '') > anchor)
        released = _newest_first([b for b in selected if is_released(b, anchor)])
        # Abanico de tres portadas, como las listas de Bookshop.org (10/12). Un libro de varios géneros salía como
        # portada de todos ellos («Vínculos ambivalentes» en Amor y en Psicología): cada portada se usa una sola vez.
        fan = [b for b in released if b['id'] not in used][:3] or released[:3]
        used.update(b['id'] for b in fan)
        cover = ('<span class="genre-fan" aria-hidden="true">' + ''.join(image(b, True, '110px', 'catalogue-index__image', '') for b in fan) + '</span>') if fan else ''
        # Tarjeta como la de editoriales: enlace grande (portadas + nombre); una lista de enlaces sueltos de 22 px no
        # pasaba el tamaño mínimo de objetivo táctil (sitewide-reflow).
        rows += ('<li class="genre-card"' + genre_attr([c]) + '><a href="' + genre_url(c) + '">' + cover + '<span class="genre-card__name">' + esc(c['nombre']) + '</span></a><p class="genre-stats"><strong>'
                 + f'{len(selected):,}'.replace(',', '.') + '</strong> libros'
                 + (' · <span class="genre-upcoming">' + str(upcoming) + ' próximos</span>' if upcoming else '') + '</p></li>')
    summary = str(len(hubs)) + ' géneros con novedades y próximos lanzamientos de libros en España: fantasía, romance, thriller, novela histórica, cómic, infantil y más.'
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue catalogue-author-page" data-family="recomendaciones"><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol><li><a href="/">Inicio</a></li><li><a href="/recomendaciones/">Libros recomendados</a></li><li aria-current="page">Géneros</li></ol></nav>'
            '<header class="catalogue-author-hero"><h1>Libros por género: novedades y próximos lanzamientos</h1><p>' + esc(summary) + '</p></header>'
            '<section aria-labelledby="genres-list"><h2 id="genres-list" class="sr-only">Géneros del catálogo</h2><ul class="catalogue-author-books">' + rows + '</ul></section>'
            '<div class="catalogue-end"><a class="text-action" href="' + WEEK_URL + '">Libros que salen esta semana</a> · <a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div></main>')
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': 'Libros por género', 'description': summary, 'inLanguage': 'es',
         'dateModified': genre_modified(books, anchor), 'hasPart': [{'@id': SITE + genre_url(c)} for c, _ in hubs]},
        _breadcrumb_schema([('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Géneros', GENRES_BASE)])]}
    return render_detail_page(template, main, canonical, 'Libros por género: novedades y próximos | David Porto Díaz', summary, schema)


# Páginas por emoción (D5 PR4, dos rondas con GPT el 09/12). Cada emoción habilitada con al menos MOOD_HUB_MIN libros
# publicados tiene una URL rastreable; la faceta del catálogo (#emocion=…) es un fragmento que ningún buscador indexa.
# Una emoción que baja del mínimo deja de generarse y su URL pasa a una página noindex que vuelve al catálogo filtrado.
MOOD_HUB_MIN = 100
MOOD_HUB_LIST = 24
MOOD_HUB_RECENT = 12
MOODS_BASE = '/recomendaciones/emociones/'
MOOD_DEFS = {}
MOOD_INTROS = {}
MOOD_PICKS = {}
MOOD_PICKS_MIN = 4
# Title y H1 por emoción (GPT r2); la que no esté aquí usa «Libros para <nombre>».
MOOD_TITLES = {
    'tension': ('Libros de suspense y tensión que enganchan', 'Libros que te mantienen en tensión'),
    'pensar': ('Libros para pensar y reflexionar', 'Libros para pensar y reflexionar'),
    'emocionarte': ('Libros para emocionarte y conmoverte', 'Libros que te emocionan'),
    'enamorarte': ('Libros para enamorarte y sentir el amor', 'Libros para enamorarte'),
    'reir': ('Libros para reír y divertirte', 'Libros para reír'),
}
MOOD_METHOD = ('Clasificamos los libros según la experiencia de lectura que sugiere su sinopsis. Cada clasificación requiere dos '
               'análisis independientes mediante inteligencia artificial que coincidan en el resultado. Una obra puede aparecer en '
               'varias emociones o en ninguna. La experiencia de cada lector puede ser diferente.')


def _fold_quote(text):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', text or '')).strip().casefold()


def load_mood_texts(root):
    """Intro del índice y de cada emoción (data/reading-mood-intros.json) y selección «Por dónde empezar»
    (data/reading-mood-picks.json: id, motivo y la cita literal de la sinopsis en que se apoya). Ficheros a mano."""
    intros, picks = {}, {}
    path = root / 'data/reading-mood-intros.json'
    if path.exists():
        payload = json.loads(path.read_text(encoding='utf-8'))
        require(payload.get('schema_version') == 1 and isinstance(payload.get('emociones'), dict), 'Contrato de introducciones de emoción inválido')
        index_text = payload.get('indice', '')
        require(isinstance(index_text, str) and (not index_text or 120 <= len(index_text) <= 600), 'Introducción del índice de emociones inválida')
        intros[''] = index_text
        for key, text in payload['emociones'].items():
            require(SLUG.fullmatch(key) and isinstance(text, str) and 120 <= len(text) <= 700, f'Introducción de emoción inválida: {key}')
            intros[key] = text
    path = root / 'data/reading-mood-picks.json'
    if path.exists():
        payload = json.loads(path.read_text(encoding='utf-8'))
        require(payload.get('schema_version') == 1 and isinstance(payload.get('emociones'), dict), 'Contrato de selección por emoción inválido')
        for key, items in payload['emociones'].items():
            require(SLUG.fullmatch(key) and isinstance(items, list) and 1 <= len(items) <= 10, f'Selección de emoción inválida: {key}')
            seen = set()
            for item in items:
                require(isinstance(item, dict) and isinstance(item.get('id'), str) and item['id'] not in seen
                        and isinstance(item.get('motivo'), str) and 20 <= len(item['motivo']) <= 160
                        and isinstance(item.get('cita'), str) and 10 <= len(item['cita']) <= 120, f'Libro de selección inválido en {key}')
                seen.add(item['id'])
            picks[key] = [(item['id'], item['motivo'], item['cita']) for item in items]
    return intros, picks


def mood_url(key):
    return MOODS_BASE + key + '/'


def mood_hubs(books):
    """Emociones habilitadas con al menos MOOD_HUB_MIN libros publicados: [(clave, definición, libros)], por tamaño."""
    members = {}
    for b in books:
        for m in MOODS.get(b['id'], ()):
            if m in MOOD_DEFS:
                members.setdefault(m, []).append(b)
    hubs = [(k, MOOD_DEFS[k], selected) for k, selected in members.items() if len(selected) >= MOOD_HUB_MIN]
    return sorted(hubs, key=lambda h: (-len(h[2]), h[0]))


def mood_hub_keys(data, books):
    return cached(data, 'mood_hub_keys', lambda: {k for k, _, _ in mood_hubs(books)})


def mood_titles(key, e):
    return MOOD_TITLES.get(key) or (('Libros para ' + e['nombre'].lower(),) * 2)


def mood_picks(key, selected):
    """Selección vigente: el libro sigue en la emoción y la cita sigue siendo literal en su sinopsis actual."""
    by_id = {b['id']: b for b in selected}
    chosen = [(by_id[i], why) for i, why, quote in MOOD_PICKS.get(key, ())
              if i in by_id and _fold_quote(quote) in _fold_quote(reading_moods.sinopsis(by_id[i]))]
    return ([b for b, _ in chosen], {b['id']: why for b, why in chosen}) if len(chosen) >= MOOD_PICKS_MIN else ([], {})


def mood_links(b, keys):
    """Emociones de una ficha: enlace a su página si la tiene; si no, al índice de emociones."""
    moods = [m for m in MOODS.get(b['id'], ()) if m in MOOD_DEFS]
    if not moods:
        return ''
    items = ''.join('<li><a href="' + (mood_url(m) if m in keys else MOODS_BASE) + '">'
                    + esc(MOOD_DEFS[m]['nombre']) + '</a></li>' for m in moods)
    return '<div class="catalogue-moods"><p class="catalogue-moods__label">Para leer si te apetece:</p><ul class="catalogue-tags">' + items + '</ul></div>'


def genre_mood_links(selected, keys, limit=3):
    """Las emociones más frecuentes entre los libros de un género, solo las que tienen página."""
    counts = {}
    for b in selected:
        for m in MOODS.get(b['id'], ()):
            if m in keys:
                counts[m] = counts.get(m, 0) + 1
    top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
    return ', '.join('<a href="' + mood_url(m) + '">' + esc(MOOD_DEFS[m]['nombre']) + '</a>' for m, _ in top)


def render_mood(key, e, selected, data, books, template, genre_hubs_list, authors=()):
    """Página de una emoción: intro, por dónde empezar, catálogo filtrado, novedades, más recientes, géneros y autores."""
    anchor = data_anchor(books)
    canonical = SITE + mood_url(key)
    title_text, heading = mood_titles(key, e)
    # El catálogo ya no filtra por emoción: «ver todos» lleva al test, que ordena por la emoción sin descartar libros.
    filter_url = QUIZ_URL
    released = _newest_first([b for b in selected if is_released(b, anchor)])
    picks, pick_notes = mood_picks(key, selected)
    recent = [b for b in released if badge(b, anchor) == 'novedad' and b['id'] not in pick_notes][:MOOD_HUB_RECENT]
    seen = {b['id'] for b in recent + picks}
    latest = [b for b in released if b['id'] not in seen][:MOOD_HUB_LIST]
    count = len(selected)
    index = category_index(data)
    hub_by_id = {h['id']: h for h, _ in genre_hubs_list}
    near = {}
    for b in selected:
        for c in categories(data, b, index):
            if c['tipo'] == 'genero' and c['id'] in hub_by_id:
                near[c['id']] = near.get(c['id'], 0) + 1
    near_genres = [hub_by_id[i] for i, _ in sorted(near.items(), key=lambda kv: (-kv[1], kv[0]))[:6]]
    profiles = {a['nombre']: a for a in authors}
    by_author = {}
    for b in selected:
        for name in b['autores']:
            if name not in COLLECTIVE_AUTHORS:
                by_author[name] = by_author.get(name, 0) + 1
    top_authors = sorted(by_author.items(), key=lambda kv: (-kv[1], kv[0].casefold(), kv[0]))[:12]

    def section(slot, title, intro, items):
        return ('<section aria-labelledby="mood-' + slot + '"><h2 id="mood-' + slot + '">' + esc(title) + '</h2><p>' + esc(intro)
                + '</p><ul class="catalogue-author-books">' + _book_items(items) + '</ul></section>') if items else ''

    steps = [(b, b['titulo'], ', '.join(b['autores']), pick_notes.get(b['id'], ''), None) for b in picks]
    summary = (heading + ': ' + f'{count:,}'.replace(',', '.') + ' libros del catálogo para ' + e['nombre'].lower()
               + ', con novedades, géneros y autores. ' + 'Cada libro, con su ficha de edición.')
    intro = MOOD_INTROS.get(key) or (e['nombre'] + ': ' + e['definicion'] + '.')
    actions = ([('#mood-start', 'Por dónde empezar')] if picks else []) + [(filter_url, 'Haz el test de lectura')] + ([('#mood-recent', 'Novedades')] if recent else [])
    nav = '<nav class="genre-actions" aria-label="Explorar ' + esc(heading.lower()) + '">' + ''.join('<a href="' + h + '">' + esc(t) + '</a>' for h, t in actions) + '</nav>'
    related = ''
    if near_genres:
        related += ('<section aria-labelledby="mood-genres"><h2 id="mood-genres">Géneros relacionados</h2><p>'
                    + ', '.join('<a href="' + genre_url(g) + '">' + esc(g['nombre']) + '</a>' for g in near_genres) + '.</p></section>')
    if top_authors:
        related += ('<section aria-labelledby="mood-authors"><h2 id="mood-authors">Autores con más libros para ' + esc(e['nombre'].lower()) + '</h2><p>'
                    + ', '.join(('<a href="' + author_url(profiles[n]) + '">' + esc(n) + '</a>' if n in profiles else esc(n)) + ' (' + str(k) + ')' for n, k in top_authors) + '.</p></section>')
    method = '<section aria-labelledby="mood-method"><h2 id="mood-method">Cómo elegimos estos libros</h2><p>' + esc(MOOD_METHOD) + '</p></section>'
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue catalogue-author-page" data-family="recomendaciones"><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol><li><a href="/">Inicio</a></li><li><a href="/recomendaciones/">Libros recomendados</a></li><li><a href="' + MOODS_BASE + '">Emociones</a></li><li aria-current="page">' + esc(e['nombre']) + '</li></ol></nav>'
            '<header class="catalogue-author-hero"><p class="eyebrow">Emociones · Libros recomendados</p><h1>' + esc(heading) + '</h1><p>' + esc(intro) + '</p>'
            + nav + '</header>'
            + render_reading_itinerary('mood-start', 'Por dónde empezar', steps, ordered=False, intro='Una selección de lecturas con esta emoción en el centro.')
            + '<p class="mood-all"><a class="text-action" href="' + filter_url + '">Haz el test de lectura: género, formato, edad y precio</a></p>'
            + section('recent', 'Novedades', 'Publicados en los últimos ' + str(NOVELTY_DAYS) + ' días.', recent)
            + section('latest', 'Más recientes', 'Ediciones ordenadas de la más reciente a la más antigua.', latest)
            + related + method
            + '<div class="catalogue-end"><a class="text-action" href="' + MOODS_BASE + '">Todas las emociones</a> · <a class="text-action" href="' + GENRES_BASE + '">Libros por género</a> · <a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div></main>')
    listed = picks + recent + latest
    route = itinerary_schema(canonical, 'por-donde-empezar', 'Por dónde empezar', steps, ordered=False)
    item_list = {'@type': 'ItemList', '@id': canonical + '#lista', 'name': heading, 'numberOfItems': len(listed),
                 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': SITE + url(b), 'name': display_title(b['titulo'])} for i, b in enumerate(listed)]}
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': heading, 'description': summary,
         'inLanguage': 'es', 'about': {'@type': 'Thing', 'name': e['nombre']}, 'dateModified': genre_modified(selected, anchor),
         'mainEntity': {'@id': canonical + '#lista'}, 'isPartOf': {'@id': SITE + MOODS_BASE}},
        item_list,
        *([route] if route else []),
        _breadcrumb_schema([('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Emociones', MOODS_BASE), (e['nombre'], mood_url(key))])]}
    return render_detail_page(template, main, canonical, title_text + ' | David Porto Díaz', summary, schema, (listed or selected)[0])


def render_moods_index(hubs, books, template):
    canonical = SITE + MOODS_BASE
    anchor = data_anchor(books)
    rows = ''
    for key, e, selected in hubs:
        released = _newest_first([b for b in selected if is_released(b, anchor)])
        cover = image(released[0], True, '120px', 'catalogue-index__image', '') if released else ''
        rows += ('<li><a href="' + mood_url(key) + '">' + cover + '<span>' + esc(mood_titles(key, e)[1]) + '</span></a><p class="genre-stats"><strong>'
                 + f'{len(selected):,}'.replace(',', '.') + '</strong> libros</p></li>')
    summary = MOOD_INTROS.get('') or ('Libros según lo que te apetezca sentir al leer: ' + ', '.join(e['nombre'].lower() for _, e, _ in hubs) + '.')
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue catalogue-author-page" data-family="recomendaciones"><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol><li><a href="/">Inicio</a></li><li><a href="/recomendaciones/">Libros recomendados</a></li><li aria-current="page">Emociones</li></ol></nav>'
            '<header class="catalogue-author-hero"><p class="eyebrow">Libros recomendados</p><h1>Libros por emociones</h1><p>' + esc(summary) + '</p></header>'
            '<section aria-labelledby="moods-list"><h2 id="moods-list">¿Qué te apetece sentir?</h2><ul class="catalogue-author-books">' + rows + '</ul></section>'
            '<section aria-labelledby="mood-method"><h2 id="mood-method">Cómo elegimos estos libros</h2><p>' + esc(MOOD_METHOD) + '</p></section>'
            '<div class="catalogue-end"><a class="text-action" href="' + GENRES_BASE + '">Libros por género</a> · <a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div></main>')
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': 'Libros por emociones', 'description': summary, 'inLanguage': 'es',
         'dateModified': genre_modified([b for _, _, s in hubs for b in s], anchor), 'hasPart': [{'@id': SITE + mood_url(k)} for k, _, _ in hubs]},
        _breadcrumb_schema([('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Emociones', MOODS_BASE)])]}
    return render_detail_page(template, main, canonical, 'Libros según lo que quieras sentir | David Porto Díaz', summary, schema)


def mood_redirect(key):
    """Una emoción que ya no tiene página: noindex y vuelta al índice de emociones."""
    target = MOODS_BASE
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="robots" content="noindex,follow">'
            '<meta http-equiv="refresh" content="0; url=' + target + '">'
            '<title>Emoción sin página propia</title></head><body><p><a href="' + target + '">Ver los libros por emociones</a></p></body></html>\n')


WEEK_URL = '/recomendaciones/novedades-de-la-semana/'
WEEK_DAY_LIMIT = 12  # portadas por día; el resto, enlace al catálogo filtrado (una semana trae cientos de libros)
WEEK_AHEAD = 6
DAYS_ES = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')


def week_range_label(monday):
    """«7 al 13 de diciembre de 2026»; si cruza de mes o de año, cada extremo con lo suyo."""
    sunday = monday + timedelta(days=6)
    if monday.month == sunday.month:
        return f'{monday.day} al {sunday.day} de {MONTHS_ES[sunday.month]} de {sunday.year}'
    if monday.year == sunday.year:
        return f'{monday.day} de {MONTHS_ES[monday.month]} al {sunday.day} de {MONTHS_ES[sunday.month]} de {sunday.year}'
    return f'{monday.day} de {MONTHS_ES[monday.month]} de {monday.year} al {sunday.day} de {MONTHS_ES[sunday.month]} de {sunday.year}'


def catalogue_range_url(first, last):
    return '/recomendaciones/#estado=todos&desde=' + first.isoformat() + '&hasta=' + last.isoformat()


def render_week_page(books, data, template, hubs):
    """Libros que salen esta semana (lunes a domingo del día de referencia), por día, y lo que viene las siguientes.
    Solo cuenta el día exacto de salida: un libro con solo mes o año no se coloca en ningún día."""
    anchor = data_anchor(books)
    if not anchor:
        return None
    today = date.fromisoformat(anchor)
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    canonical = SITE + WEEK_URL
    index = category_index(data)
    hub_by_id = {c['id']: c for c, _ in hubs}
    dated = sorted((b for b in books if b.get('fecha_publicacion')), key=lambda b: (b['fecha_publicacion'], b['titulo'].casefold(), b['id']))

    def between(first, last):
        return [b for b in dated if first.isoformat() <= b['fecha_publicacion'] <= last.isoformat()]

    def top_genres(selected, limit):
        counts = {}
        for b in selected:
            for c in categories(data, b, index):
                if c['id'] in hub_by_id:
                    counts[c['id']] = counts.get(c['id'], 0) + 1
        return [(hub_by_id[i], n) for i, n in sorted(counts.items(), key=lambda kv: (-kv[1], hub_by_id[kv[0]]['nombre'].casefold()))[:limit]]

    # Dentro de cada día, primero lo que más se busca: autores con más libros en el catálogo, con sinopsis y con
    # precio comprobado. Por título salían antes reediciones menores y la portada del día no decía nada.
    per_author = {}
    for b in books:
        for name in b['autores']:
            if name not in COLLECTIVE_AUTHORS:
                per_author[name] = per_author.get(name, 0) + 1

    def weight(b):
        known = max((per_author.get(n, 0) for n in b['autores']), default=0)
        return -(min(known, 20) + (5 if synopsis(b) else 0) + (3 if amazon_prices(b) else 0))

    week = between(monday, sunday)
    publishers = {b['editorial'] for b in week if b.get('editorial')}
    label = week_range_label(monday)
    if week:
        summary = (str(len(week)) + (' libro sale' if len(week) == 1 else ' libros salen') + ' en España esta semana, del ' + label
                   + (', de ' + str(len(publishers)) + (' editorial' if len(publishers) == 1 else ' editoriales') if publishers else '')
                   + ': por día de salida, con editorial y edición de cada uno.')
    else:
        summary = 'Esta semana, del ' + label + ', no hay libros con día de salida en el catálogo. Debajo, lo que llega las próximas semanas.'
    shown = []
    days = ''
    for offset in range(7):
        day = monday + timedelta(days=offset)
        selected = between(day, day)
        if not selected:
            continue
        visible = sorted(selected, key=lambda b: (weight(b), b['titulo'].casefold(), b['id']))[:WEEK_DAY_LIMIT]
        shown += visible
        name = DAYS_ES[offset].capitalize() + ' ' + str(day.day) + ' de ' + MONTHS_ES[day.month]
        state = 'hoy' if day == today else ('ya a la venta' if day < today else 'próximamente')
        more = ('<p><a href="' + esc(catalogue_range_url(day, day)) + '">Ver los ' + str(len(selected)) + ' libros del ' + esc(DAYS_ES[offset]) + '</a></p>') if len(selected) > len(visible) else ''
        days += ('<section aria-labelledby="week-' + day.isoformat() + '"><h2 id="week-' + day.isoformat() + '">' + esc(name) + ' · ' + str(len(selected))
                 + (' libro' if len(selected) == 1 else ' libros') + '</h2><p>' + esc(state.capitalize()) + '.</p><ul class="catalogue-author-books">' + _book_items(visible) + '</ul>' + more + '</section>')
    genres = top_genres(week, 10)
    context = ''
    if genres:
        context = ('<section aria-labelledby="week-genres"><h2 id="week-genres">Géneros de la semana</h2><p>'
                   + ' · '.join('<a href="' + genre_url(c) + '">' + esc(c['nombre']) + '</a> (' + str(n) + ')' for c, n in genres) + '</p>'
                   + '<p><a href="' + esc(catalogue_range_url(monday, sunday)) + '">Ver los ' + str(len(week)) + ' libros de la semana con filtros de formato, edad y precio</a>.</p></section>')
    ahead = ''
    ahead_facts = []
    for k in range(1, WEEK_AHEAD + 1):
        first = monday + timedelta(days=7 * k)
        selected = between(first, first + timedelta(days=6))
        if not selected:
            continue
        lead = top_genres(selected, 3)
        ahead += ('<li><a href="' + esc(catalogue_range_url(first, first + timedelta(days=6))) + '">Semana del ' + esc(week_range_label(first)) + '</a>: '
                  + str(len(selected)) + (' libro' if len(selected) == 1 else ' libros') + (' (' + ', '.join(esc(c['nombre']) + ' ' + str(n) for c, n in lead) + ')' if lead else '') + '</li>')
        ahead_facts.append('del ' + week_range_label(first) + ', ' + str(len(selected)) + (' libro' if len(selected) == 1 else ' libros'))
    upcoming_html = ('<section aria-labelledby="week-ahead"><h2 id="week-ahead">Las próximas semanas</h2><ul>' + ahead + '</ul>'
                     '<p><a href="/' + ICS_PATH + '">Añadir los próximos lanzamientos a tu calendario</a> · <a href="/' + NEWS_FEED_PATH + '">Novedades por RSS</a></p></section>') if ahead else ''
    faq = [('¿Qué libros salen esta semana en España?',
            ('Del ' + label + ' salen ' + str(len(week)) + ' libros del catálogo; por ejemplo: ' + '; '.join('«' + display_title(b['titulo']) + '», de ' + ', '.join(b['autores']) + ' (' + publication_date_label(b) + ')' for b in sorted(week, key=lambda b: (weight(b), b['fecha_publicacion'], b['titulo'].casefold(), b['id']))[:3]) + '.') if week
            else 'Del ' + label + ' no hay libros con día de salida en el catálogo.')]
    if genres:
        faq.append(('¿Qué géneros tienen más novedades esta semana?', ', '.join(c['nombre'] + ' (' + str(n) + ')' for c, n in genres[:5]) + '.'))
    if ahead_facts:
        faq.append(('¿Qué libros salen las próximas semanas?', 'Semana ' + '; semana '.join(ahead_facts[:3]) + '. Puedes suscribirte al calendario de próximos lanzamientos.'))
    faq_html = '<section aria-labelledby="week-faq"><h2 id="week-faq">Preguntas frecuentes</h2>' + ''.join('<h3>' + esc(q) + '</h3><p>' + esc(a) + '</p>' for q, a in faq) + '</section>'
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue catalogue-author-page" data-family="recomendaciones"><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol><li><a href="/">Inicio</a></li><li><a href="/recomendaciones/">Libros recomendados</a></li><li aria-current="page">Novedades de la semana</li></ol></nav>'
            '<header class="catalogue-author-hero"><p class="eyebrow">Novedades · Libros recomendados</p><h1>Libros que salen esta semana en España (' + esc(label) + ')</h1><p>' + esc(summary) + '</p></header>'
            + context + days + upcoming_html + faq_html
            + '<div class="catalogue-end"><a class="text-action" href="' + GENRES_BASE + '">Novedades por género</a> · <a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div></main>')
    item_list = {'@type': 'ItemList', '@id': canonical + '#lista', 'name': 'Libros que salen del ' + label, 'numberOfItems': len(shown),
                 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': SITE + url(b), 'name': display_title(b['titulo'])} for i, b in enumerate(shown)]}
    modified = max([monday.isoformat()] + ([genre_modified(week, anchor)] if week else []))
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': 'Libros que salen esta semana en España', 'description': summary,
         'inLanguage': 'es', 'dateModified': min(modified, anchor), 'temporalCoverage': monday.isoformat() + '/' + sunday.isoformat(), 'mainEntity': {'@id': canonical + '#lista'}},
        item_list,
        _breadcrumb_schema([('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Novedades de la semana', WEEK_URL)])]}
    page = render_detail_page(template, main, canonical, 'Libros que salen esta semana en España | David Porto Díaz', summary, schema, (shown or dated or books)[0])
    feed = '<link rel="alternate" type="application/rss+xml" title="Novedades de libros" href="/' + NEWS_FEED_PATH + '">'
    return page.replace('</head>', feed + '\n</head>', 1)


def first_sentence(text, limit=160):
    sentence = re.split(r'(?<=[.!?])\s+', text, 1)[0]
    return sentence if len(sentence) <= limit else sentence[:limit - 1].rsplit(' ', 1)[0].rstrip(' ,;:') + '…'


AUTHORS_ASSET_VERSION = '2'


AUTHOR_TAG = 'davidporto-21'
# Obras colectivas, no personas: tienen ficha, pero no tarjeta de autor (ni foto, ni página de autor en Amazon).
COLLECTIVE_AUTHORS = frozenset({'Varios autores', 'Anónimo'})


def slugify(text):
    return re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()).strip('-')


AUTHORS_BASE = '/recomendaciones/autores/'
AUTHOR_LIFE = re.compile(r'\d{4}(?:-\d{2}-\d{2})?')
ROMAN = {15: 'XV', 16: 'XVI', 17: 'XVII', 18: 'XVIII', 19: 'XIX', 20: 'XX', 21: 'XXI'}


def life_date_label(value):
    """«10 de noviembre de 1960» o solo «1960» si la fuente da el año; nunca se inventa un día."""
    if not value:
        return ''
    if len(value) == 4:
        return value
    d = date.fromisoformat(value)
    return f'{d.day} de {MONTHS_ES[d.month]} de {d.year}'


def life_line(a):
    born, died = life_date_label(a.get('nacimiento')), life_date_label(a.get('fallecimiento'))
    if born and died:
        return born + ' – ' + died
    if died:
        return 'Falleció: ' + died
    return ('Nació: ' + born) if born else ''


def author_century(a):
    year = int(a['nacimiento'][:4]) if a.get('nacimiento') else 0
    century = (year - 1) // 100 + 1 if year else 0
    return f'siglo-{century}' if century in ROMAN else ''


PUBLISHER_RELEASES_SHOWN = 6
PUBLISHER_RECENT_DAYS = 90


def publisher_release_blocks(every, anchor):
    """Próximos (fecha exacta posterior al ancla, el más cercano primero) y novedades de los últimos
    PUBLISHER_RECENT_DAYS días (ronda GPT N6: un libro de hace tres años no es novedad). Solo fechas exactas."""
    anchor = (anchor or '')[:10]
    if not anchor:
        return [], []
    since = (date.fromisoformat(anchor) - timedelta(days=PUBLISHER_RECENT_DAYS)).isoformat()
    dated = [b for b in every if b.get('fecha_publicacion')]
    coming = sorted((b for b in dated if b['fecha_publicacion'] > anchor), key=lambda b: (b['fecha_publicacion'], b['titulo'], b['id']))
    recent = sorted((b for b in dated if since <= b['fecha_publicacion'] <= anchor), key=lambda b: (b['fecha_publicacion'], b['titulo'], b['id']), reverse=True)
    return coming[:PUBLISHER_RELEASES_SHOWN], recent[:PUBLISHER_RELEASES_SHOWN]


def publisher_toc(html_blocks):
    """«En esta página» con los h2 que de verdad se pintan: ningún ancla huérfana (ronda GPT N6)."""
    heads = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', html_blocks)
    heads.append(('publisher-books', 'Todos sus libros'))
    if len(heads) < 3:
        return ''
    return ('<nav class="catalogue-author-toc" aria-label="En esta página"><p>En esta página:</p><ul>'
            + ''.join('<li><a href="#' + i + '">' + t + '</a></li>' for i, t in heads) + '</ul></nav>')


def publisher_amazon_destination(p):
    """Búsqueda etiquetada de Amazon.es en Libros por el nombre del sello (ronda GPT N6: «Buscar libros de X en Amazon»)."""
    return amazon_es('https://www.amazon.es/s?i=stripbooks&k=' + quote(p['nombre'], safe='') + '&tag=' + AUTHOR_TAG)


def publisher_amazon_cta(p):
    return ('<p class="catalogue-author-cta"><a class="catalogue-buy-link" href="' + esc(publisher_amazon_destination(p)) + '" target="_blank" rel="sponsored nofollow noopener noreferrer">Buscar libros de '
            + esc(p['nombre']) + ' en Amazon <span aria-hidden="true">↗</span>' + NEW_TAB + '</a></p>')


def amazon_author_destination(a, books=()):
    """Página de autor de Amazon.es con la etiqueta. Sin ID (Amazon no le ha abierto página), la ficha de su libro más
    reciente con enlace verificado: la búsqueda por nombre mezclaba homónimos y coautores («Juana Cárdenas» para «Juan
    Cárdenas»). Sin libro verificado, búsqueda etiquetada por autor en Libros."""
    if a.get('amazon_autor_id'):
        return amazon_es('https://www.amazon.es/stores/author/' + a['amazon_autor_id'] + '?tag=' + AUTHOR_TAG)
    for b in _newest_first(list(books)):
        link = amazon_destination(b)
        if amazon_asin(link):
            return link
    return amazon_es('https://www.amazon.es/s?i=stripbooks&rh=' + quote('p_27:' + a['nombre'], safe='') + '&tag=' + AUTHOR_TAG)


def amazon_author_label(a, books=()):
    """Texto del botón de Amazon de la ficha de autor, fiel al destino de amazon_author_destination: su página de autor,
    la ficha de uno de sus libros o una búsqueda por su nombre. Rótulos no más anchos que «Sus libros en Amazon»:
    a 320 px con texto al 200 % y espaciado WCAG uno más largo desbordaba la cabecera (reflow de #2048)."""
    if a.get('amazon_autor_id'):
        return 'Sus libros en Amazon'
    if any(amazon_asin(amazon_destination(b)) for b in books):
        return 'Un libro en Amazon'
    return 'Buscar en Amazon'


def author_photo(a, lazy=True):
    foto = a.get('foto')
    if not foto:
        initials = ''.join(w[0] for w in re.findall(r'[^\W\d_][\w\'’-]*', a['nombre'])[:2]).upper() or '·'
        return f'<span class="catalogue-author-photo catalogue-author-photo--initials" aria-hidden="true">{esc(initials)}</span>'
    return (f'<img class="catalogue-author-photo" src="{esc(foto["url"])}" width="{foto["ancho"]}" height="{foto["alto"]}" alt="Retrato de {esc(a["nombre"])}"'
            + (' loading="lazy"' if lazy else ' fetchpriority="high"') + ' decoding="async">')


PHOTO_CREDITS_URL = AUTHORS_BASE + 'creditos-fotos/'


def photo_object(a):
    # La atribución que piden las licencias CC va en los datos de la imagen y en la página de créditos, no bajo la foto
    foto = a['foto']
    image = {'@type': 'ImageObject', 'contentUrl': SITE + foto['url'], 'creditText': foto['autor'] + ' · ' + foto['licencia'],
             'creator': {'@type': 'Person', 'name': foto['autor']}, 'acquireLicensePage': foto['fuente_url']}
    if foto.get('licencia_url'):
        image['license'] = foto['licencia_url']
    return image


def photo_credit(a):
    foto = a['foto']
    licence = ('<a href="' + esc(foto['licencia_url']) + '" target="_blank" rel="noopener noreferrer license">' + esc(foto['licencia']) + NEW_TAB + '</a>'
               if foto.get('licencia_url') else esc(foto['licencia']))
    return ('<li id="' + esc(a['slug']) + '"><a href="' + author_url(a) + '">' + esc(a['nombre']) + '</a>: foto de <a href="' + esc(foto['fuente_url'])
            + '" target="_blank" rel="noopener noreferrer">' + esc(foto['autor']) + NEW_TAB + '</a> · ' + licence + '</li>')


def render_photo_credits(authors, template):
    shown = sorted((a for a in authors if a.get('foto')), key=lambda a: a['nombre'].casefold())
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Autores', AUTHORS_BASE), ('Créditos de las fotos', PHOTO_CREDITS_URL)]
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">Créditos de las fotos</li>'
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue" data-family="recomendaciones"><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol>' + crumbs + '</ol></nav>'
            '<h1>Créditos de las fotos de autores</h1><p>Las fotos de las fichas de autor tienen licencia libre. Aquí figuran su autor, su licencia y la página de origen.</p>'
            '<ul class="catalogue-photo-credits">' + ''.join(photo_credit(a) for a in shown) + '</ul>'
            '<div class="catalogue-end"><a class="text-action" href="' + AUTHORS_BASE + '">Ver todos los autores</a></div></main>')
    canonical = SITE + PHOTO_CREDITS_URL
    schema = {'@context': 'https://schema.org', '@graph': [{'@type': 'WebPage', '@id': canonical, 'url': canonical, 'name': 'Créditos de las fotos de autores', 'dateModified': max((a.get('fecha_verificacion') or '' for a in shown), default='') or '2026-10-20'}, _breadcrumb_schema(trail)]}
    return render_detail_page(template, main, canonical, 'Créditos de las fotos de autores | David Porto Díaz',
                              'Autor, licencia y origen de cada foto de las fichas de autor de los libros recomendados.', schema)


def author_rows(authors, books, data, publishers, anchor):
    """Una fila por autor con libros: lo que piden la tarjeta, las facetas y la ordenación del índice."""
    index = category_index(data)
    groups_by_slug = {p['slug']: p['grupo'] for p in publishers}
    by_author = {}
    for b in books:
        for name in b['autores']:
            by_author.setdefault(name, []).append(b)
    rows = []
    for a in authors:
        bs = by_author.get(a['nombre'])
        if not bs or a['nombre'] in COLLECTIVE_AUTHORS:
            continue
        cats = {b['id']: categories(data, b, index) for b in bs}
        shown = {}
        for b in bs:
            # Con la franja de edad de cada libro (age_band): ningún autor queda en «Sin edad indicada».
            for c in [c for c in facet_categories(cats[b['id']], b) if c is not NO_GENRE]:
                shown.setdefault(c['tipo'], {}).setdefault(c['id'], [c, 0])[1] += 1
        genres = _dominant(sorted(shown.get('genero', {}).values(), key=lambda t: (-t[1], t[0]['nombre'])), len(bs))
        if 'genero' in shown:
            shown['genero'] = {c['id']: [c, n] for c, n in genres}
        pairs = [(kind, cid) for kind in PUBLIC_TYPES for cid in shown.get(kind, {})] + [(kind, NO_VALUE[kind]['id']) for kind in NO_VALUE if kind not in shown]
        facet_values = [cid for _kind, cid in pairs]
        spans = sorted(((s, b) for b in bs if (s := publication_bounds(b))), key=lambda t: (t[0], t[1]['id']))
        dates = sorted({lo for (lo, _hi), _b in spans})
        released = [(hi, b) for (lo, hi), b in spans if lo <= anchor]
        latest = max(released, key=lambda t: t[0]) if released else None
        coming = [b for (lo, _hi), b in spans if lo > anchor]
        imprints = {}
        for b in bs:
            if b.get('editorial'):
                imprints[b['editorial']] = imprints.get(b['editorial'], 0) + 1
        owners = sorted({groups_by_slug[book_publisher_slug(b)] for b in bs if book_publisher_slug(b) in groups_by_slug})
        extra = ([author_century(a)] if author_century(a) else []) + ['editorial-' + slugify(o) for o in owners]
        pairs += [('epoca' if v.startswith('siglo-') else 'editorial', v) for v in extra]
        rows.append({'a': a, 'books': _newest_first(bs), 'groups': sorted({book_group(cats[b['id']], b) for b in bs}), 'categories': facet_values + extra, 'pairs': pairs,
                     'genres': [g for g, _ in genres], 'dates': dates, 'latest': latest[0] if latest else '', 'upcoming': [publication_bounds(b)[0] for b in coming],
                     'latest_label': publication_date_label(latest[1]) if latest else '', 'upcoming_label': publication_date_label(coming[0]) if coming else '',
                     'imprint': max(imprints.items(), key=lambda kv: (kv[1], kv[0]))[0] if imprints else '', 'owners': owners,
                     'score': author_score(dates, anchor, len(bs))})
    # Orden de la vista por defecto (con libros publicados, el último más reciente arriba); los que solo tienen
    # próximos lanzamientos van detrás: el primer filtrado del JS no mueve la página.
    rows.sort(key=lambda r: (r['latest'] or '', r['a']['nombre'].casefold()), reverse=True)
    rows.sort(key=lambda r: bool(r['dates']) and not r['latest'])
    return rows


def publication_bounds(b):
    """(primer día, último día) posibles de la publicación, como `boundsOf` en las fichas de libro: un libro con solo
    mes o año no se queda sin fecha (Codex, PR #1546: «Eva está dormida», 2026-04, sacaba a Francesca Melandri del
    filtro «publicado desde» y del orden por fecha)."""
    if exact := b.get('fecha_publicacion'):
        return exact, exact
    if month := b.get('fecha_publicacion_parcial'):
        y, m = (int(p) for p in month.split('-'))
        return month + '-01', (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)).isoformat()
    if year := b.get('anio_publicacion'):
        return f'{year}-01-01', f'{year}-12-31'
    return None


def author_score(dates, anchor, count):
    """«Destacados»: próximo libro en 180 días (35), publicado en el último año (30), libros en el catálogo hasta 5 (20)
    y foto/biografía no cuentan; entero para que el orden sea estable y comparable en el JS."""
    day = date.fromisoformat(anchor)
    soon = any(anchor < d <= (day + timedelta(days=180)).isoformat() for d in dates)
    fresh = any((day - timedelta(days=365)).isoformat() <= d <= anchor for d in dates)
    return 35 * soon + 30 * fresh + 4 * min(count, 5)


def author_card(r, lazy=True):
    a, bs = r['a'], r['books']
    titles = ' '.join(b['titulo'] for b in bs)
    isbns = ' '.join(b['isbn13'] for b in bs if b.get('isbn13'))
    born = a.get('nacimiento', '')[:4]
    attrs = (f'data-catalogue-book data-group="{" ".join(r["groups"])}" data-book-id="{esc(a["slug"])}" data-categories="{esc(" ".join(r["categories"]))}" data-title="{esc(a["nombre"])}"'
             f' data-sort-name="{esc(a["nombre"].casefold())}" data-score="{r["score"]}" data-search="{esc(a["nombre"] + " " + titles + " " + isbns)}" data-books="{len(bs)}"'
             + (f' data-dates="{" ".join(r["dates"])}"' if r['dates'] else '') + (f' data-published="{r["latest"]}"' if r['latest'] else '') + (f' data-born="{born}"' if born else ''))
    destination = amazon_author_destination(a, bs)
    amazon = f'href="{esc(destination)}" target="_blank" rel="sponsored nofollow noopener noreferrer"'
    if r['upcoming']:
        when = 'Próximo libro · ' + r['upcoming_label']
    elif r['latest']:
        when = 'Último libro · ' + r['latest_label']
    else:
        when = ''
    genres = r['genres'][:2] if len(r['genres']) <= 2 else []
    chips = ''.join(f'<li><a href="{AUTHORS_BASE}#genero={esc(c["id"])}"{genre_attr([c])}>{esc(c["nombre"])}</a></li>' for c in genres) or ('<li><span>Varios géneros</span></li>' if r['genres'] else '')
    bio = a.get('biografia_breve')
    if bio:
        description = first_sentence(bio)
    else:
        names = [g['nombre'].lower() for g in r['genres'][:2]]
        description = (a['nombre'] + (' escribió sobre todo ' if a.get('fallecimiento') else ' escribe sobre todo ') + ' y '.join(names) + '.') if names else ''
    life = life_line(a)
    if genres:
        attrs += genre_attr(genres)
    return (f'<li {attrs} class="catalogue-card"><a class="catalogue-card__cover" {amazon} aria-label="Libros de {esc(a["nombre"])} en Amazon (otra pestaña)">{author_photo(a, lazy)}</a>'
            + '<div>' + (f'<p class="eyebrow catalogue-when">{esc(when)}</p>' if when else '') + (f'<ul class="catalogue-tags catalogue-tags--compact">{chips}</ul>' if chips else '')
            + f'<h3><a {amazon} aria-label="Libros de {esc(a["nombre"])} en Amazon (otra pestaña)">{esc(a["nombre"])}</a></h3>'
            + (f'<p class="catalogue-author-life">{esc(life)}</p>' if life else '')
            + f'<p class="author-book-count"><strong>{len(bs)}</strong> {"libro" if len(bs) == 1 else "libros"} en el catálogo</p>'
            + (f'<p class="catalogue-author">{esc(r["imprint"])}</p>' if r['imprint'] else '')
            + (f'<p class="catalogue-card__description">{esc(description)}</p>' if description else '')
            + f'<a class="text-action catalogue-card__ficha" href="{author_url(a)}" target="_blank" rel="noopener noreferrer" aria-label="Ver ficha de {esc(a["nombre"])} (se abre en otra pestaña)">Ver ficha</a>'
            + f'<a class="catalogue-buy-link catalogue-card__buy" {amazon} aria-label="Ver los libros de {esc(a["nombre"])} en Amazon (otra pestaña)">Sus libros en Amazon <span aria-hidden="true">↗</span></a></div></li>')


AUTHOR_HUB_SORTS = (('editorial', 'Último libro · más reciente primero'), ('destacados', 'Destacados · próximos y novedades'), ('nombre', 'Nombre · A–Z'))
AUTHOR_BIRTH_SORTS = (('nacimiento_asc', 'Nacimiento · del más antiguo al más reciente'), ('nacimiento_desc', 'Nacimiento · del más reciente al más antiguo'))


def author_facet_counts(rows):
    """Recuentos de la vista por defecto (autores con algún libro publicado, sin filtros); el JS los recalcula."""
    counts = {}
    for r in rows:
        if r['dates'] and not r['latest']:
            continue
        for key in [('grupo', g) for g in r['groups']] + r['pairs']:
            counts[key] = counts.get(key, 0) + 1
    return counts


def render_author_filters(data, rows, counts):
    used = {v for r in rows for v in r['categories']}
    groups = {g for r in rows for g in r['groups']}
    facets = facet_group('grupo', 'Tipo que escribe', group_options(groups), True, counts)
    for kind in PUBLIC_TYPES:
        choices = sorted((c for c in data['categorias'] + [AGE_CHILDREN] if c['tipo'] == kind and c.get('activa', True) and c['id'] in used), key=age_order if kind == 'edad' else lambda c: (c['orden'], c['id']))
        options = [age_option(c) if kind == 'edad' else (c['id'], c['nombre']) for c in choices] + ([(NO_VALUE[kind]['id'], NO_VALUE[kind]['nombre'])] if NO_VALUE[kind]['id'] in used else [])
        if options:
            facets += facet_group(kind, TYPES[kind] if kind == 'genero' else 'Edad del lector', options, counts=counts)
    centuries = sorted({v for v in used if v.startswith('siglo-')}, key=lambda v: int(v[6:]))
    if len(centuries) > 1:
        facets += facet_group('epoca', 'Época (nacimiento)', [(v, 'Siglo ' + ROMAN[int(v[6:])]) for v in centuries], counts=counts)
    # Solo los grupos con peso (≥5 autores): 77 casillas de un autor cada una no ayudan a descubrir a nadie.
    # Un rótulo por valor y siempre el mismo: «Grupo Anaya» y «GRUPO ANAYA» comparten slug y casefold, así que el orden
    # empataba y decidía el set, que sigue la semilla de hash del proceso; cada build pintaba un rótulo y el --check
    # de la carga salía rojo (10/12). Se prefiere la variante que no va en mayúsculas y, en empate, la menor.
    labels = {}
    for o in sorted({o for r in rows for o in r['owners']}):
        labels.setdefault(slugify(o), []).append(o)
    labels = {s: min(v, key=lambda o: (o.isupper(), o)) for s, v in labels.items()}
    owners = sorted((s for s in labels if counts.get(('editorial', 'editorial-' + s), 0) >= 5),
                    key=lambda s: (-counts[('editorial', 'editorial-' + s)], labels[s].casefold(), s))
    if len(owners) > 1:
        facets += facet_group('editorial', 'Grupo editorial', [('editorial-' + s, labels[s]) for s in owners], counts=counts)
    controls = '<label>Con algún libro publicado desde<input type="date" name="desde" data-filter="desde" min="1000-01-01" max="2100-12-31"></label>'
    search = '<label class="catalogue-search">Buscar por autor, título o ISBN<input type="search" name="q" data-filter="q" maxlength="200" autocomplete="off" placeholder="Nombre, libro o ISBN"></label>'
    toggle = '<button type="button" class="catalogue-refine-toggle" aria-expanded="false" aria-controls="catalogue-refine" data-catalogue-refine-toggle>Filtros <span class="catalogue-refine-count" data-catalogue-refine-count></span><span aria-hidden="true">＋</span></button>'
    return ('<aside class="catalogue-sidebar"><form id="catalogue-search-form" class="catalogue-filters" data-catalogue-filters><fieldset disabled><legend>Encuentra a tu próximo autor</legend>' + search + toggle
            + REFINE_OPEN + '<div class="catalogue-facets">' + facets + '</div><div class="catalogue-filter-grid">' + controls + '</div>'
            '<div class="catalogue-filter-actions"><button type="submit">Buscar autores</button><button type="reset" disabled>Restablecer</button>' + REFINE_APPLY + '</div></div>' + REFINE_DIALOG + '</fieldset></form></aside>')


def authors_page_url(number):
    return catalogue_page_url(number, AUTHORS_BASE)


def render_authors_index(authors, books, template, data=None, page_number=1, publishers=()):
    """Índice de autores con el mismo formato que el catálogo de libros: test, filtros con recuentos, «Mostrar»,
    «Ordenar por», tarjetas y páginas estáticas de 96 que el JS une para filtrar y paginar de 24 en 24."""
    anchor = data_anchor(books)
    rows = author_rows(authors, books, data, publishers, anchor)
    page_count = max(1, math.ceil(len(rows) / CATALOGUE_PAGE_SIZE))
    require(type(page_number) is int and 1 <= page_number <= page_count, 'Página de autores fuera de rango')
    offset = (page_number - 1) * CATALOGUE_PAGE_SIZE
    visible = rows[offset:offset + CATALOGUE_PAGE_SIZE]
    canonical = SITE + authors_page_url(page_number)
    all_cards = [author_card(r, i > 3) for i, r in enumerate(rows)]
    version = hashlib.sha256(''.join(all_cards).encode()).hexdigest()[:16]
    cards = all_cards[offset:offset + CATALOGUE_PAGE_SIZE]
    born = any(r['a'].get('nacimiento') for r in rows)
    first = page_number == 1
    filters = render_author_filters(data, rows, author_facet_counts(rows)) if first else ''
    sort = ('<label>Ordenar por<select name="orden" data-filter="orden" form="catalogue-search-form" disabled>' + ''.join(f'<option value="{v}">{esc(t)}</option>' for v, t in AUTHOR_HUB_SORTS + (AUTHOR_BIRTH_SORTS if born else ())) + '</select></label>') if first else ''
    show = '<label>Mostrar<select name="estado" data-filter="estado" form="catalogue-search-form" disabled><option value="">Con libros publicados</option><option value="proximos" id="estado=proximos">Con próximos lanzamientos</option><option value="todos">Todos</option></select></label>' if first else ''
    upcoming = '<div class="catalogue-shortcuts"><a class="catalogue-upcoming-link" href="#estado=proximos" data-catalogue-upcoming>Ver autores con próximos lanzamientos →</a></div>' if first and any(r['upcoming'] for r in rows) else ''
    static_count = f'Mostrando {offset + 1}–{offset + len(visible)} de {len(rows)} autores' if rows else '0 autores'
    catalogue = ('<section class="catalogue-section" id="catalogo" aria-label="Buscar autores"><div class="' + ('catalogue-layout' if first else 'catalogue-static-layout') + '">' + filters
                 + '<div class="catalogue-main"><div class="catalogue-results-head"><h2>Los autores</h2><div class="catalogue-results-controls">' + show + sort + '</div>' + upcoming
                 + '<div class="catalogue-count-line"><p role="status" aria-live="polite" data-catalogue-count>' + static_count + '</p>' + ('<button type="button" class="catalogue-clear-link" data-catalogue-clear hidden>Eliminar filtros</button>' if first else '') + '</div>'
                 + ('<div class="catalogue-active" data-catalogue-active hidden></div>' if first else '') + '</div><ul class="catalogue-grid" data-catalogue-grid>' + ''.join(cards) + '</ul>' + catalogue_pager(page_number, page_count, AUTHORS_BASE)
                 + '<div class="catalogue-empty" data-catalogue-empty' + (' hidden' if rows else '') + '><h2>No hay autores con estos filtros</h2><p>Prueba con otros filtros o restablece la búsqueda.</p><a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div>'
                 '<noscript><p>Puedes consultar todos los autores recorriendo las páginas del índice. Los filtros requieren JavaScript.</p></noscript></div></div></section>')
    if not first:
        catalogue = f'<p class="catalogue-static-note">Estás en el listado completo, sin filtros. <a class="text-action" href="{AUTHORS_BASE}#catalogo" target="_self">Filtrar, buscar y ordenar todos los autores →</a></p>' + catalogue
    quiz = '<details class="catalogue-quiz"><summary>¿Qué te apetece leer? Haz el test y encuentra a tu próximo autor</summary><div class="catalogue-quiz__panel"><p>Puedes recorrer las páginas del índice para consultar todos los autores.</p></div></details>' if rows and first else ''
    crumbs = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Autores', AUTHORS_BASE)] + ([(f'Página {page_number}', authors_page_url(page_number))] if not first else [])
    nav = ''.join(f'<li><a href="{href}">{esc(label)}</a></li>' for label, href in crumbs[:-1]) + f'<li aria-current="page">{esc(crumbs[-1][0])}</li>'
    heading = 'Autores' if first else f'Autores: página {page_number}'
    root_attrs = (f' data-reading-catalogue data-catalogue-total="{len(rows)}"' if first else '') + f' data-catalogue-version="{version}" data-catalogue-base="{AUTHORS_BASE}" data-noun-one="autor" data-noun-many="autores" data-catalogue-market="off"'
    main = (f'<main id="contenido" tabindex="-1" class="v1-main recommendations-hub reading-catalogue catalogue-authors-hub"{root_attrs} data-family="recomendaciones">'
            f'<nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol>{nav}</ol></nav>'
            f'<header class="recommendations-hero catalogue-hero"><p class="eyebrow">Catálogo · Autores</p><h1>{heading}</h1><p>Descubre a los autores de los libros recomendados: qué escriben, sus últimos y próximos libros, y dónde encontrarlos.</p></header>'
            + quiz + catalogue + '<p><a class="text-action" href="/recomendaciones/">Explorar todos los libros</a> · <a class="text-action" href="/recomendaciones/editoriales/">Editoriales del catálogo</a></p></main>')
    title = 'Autores de los libros recomendados | David Porto Díaz' if first else f'Autores de los libros recomendados: página {page_number} | David Porto Díaz'
    description = (f'{len(rows)} autores de los libros recomendados: filtra por tipo de libro, género y edad, y descubre sus últimos y próximos lanzamientos.' if first
                   else f'Página {page_number} del índice de autores de los libros recomendados. Vuelve al índice para filtrar y buscar entre todos.')
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': title.split(' | ')[0], 'description': description, 'dateModified': collection_modified({}, books), 'inLanguage': 'es', 'isPartOf': {'@id': SITE + '/#website'}, 'mainEntity': {'@id': canonical + '#autores'}},
        {'@type': 'ItemList', '@id': canonical + '#autores', 'name': 'Autores', 'numberOfItems': len(visible), 'itemListElement': [{'@type': 'ListItem', 'position': offset + i + 1, 'item': {'@type': 'Person', '@id': SITE + author_url(r['a']) + '#person', 'name': r['a']['nombre'], 'url': SITE + author_url(r['a'])}} for i, r in enumerate(visible)]},
        _breadcrumb_schema(crumbs)]}
    return render_detail_page(template, main, canonical, title, description, schema, None)


PUBLISHER_SORTS = (('nombre', 'Nombre · A–Z'), ('proximo', 'Próximo libro · el más cercano primero'), ('reciente', 'Último libro · el más reciente primero'), ('libros', 'Número de libros · de más a menos'))
PUBLISHER_STATES = (('', 'Todos los sellos'), ('proximos', 'Con próximos lanzamientos'), ('novedad', 'Con novedad en los últimos 30 días'))


def _index_select(key, label, options):
    return '<label>' + label + '<select name="' + key + '" data-index-filter="' + key + '">' + ''.join('<option value="' + esc(v) + '">' + esc(t) + '</option>' for v, t in options) + '</select></label>'


def render_publishers_index(catalogue_publishers, books, template, data=None):
    """Sellos con libros en el catálogo, todos con su ficha de catálogo (también los del directorio, 09/12).
    Mismos filtros que el índice de autores: el portal de novedades también se recorre por sello."""
    canonical = SITE + '/recomendaciones/editoriales/'
    anchor = data_anchor(books)
    by_slug = {p['slug']: p for p in catalogue_publishers}
    entries = {}
    for b in books:
        if book_publisher_slug(b) in by_slug:
            p = by_slug[book_publisher_slug(b)]
            owner = 'Sellos independientes' if publisher_is_independent(p) else p['grupo']
            entries.setdefault(p['slug'], [p['nombre'], publisher_url(p), [], owner])[2].append(b)
    ordered = sorted(entries.values(), key=lambda e: e[0].casefold())
    groups, owners, items = {}, {}, []
    for name, href, bs, owner in ordered:
        newest = _newest_first(bs)
        upcoming = sorted((b for b in bs if b.get('fecha_publicacion', '') > anchor), key=lambda b: b['fecha_publicacion'])
        latest = next((b for b in newest if b.get('fecha_publicacion', '') <= anchor), None)
        when = ('Próximo libro · ' + publication_date_label(upcoming[0])) if upcoming else ('Último libro · ' + publication_date_label(latest)) if latest and publication_date_label(latest) else ''
        kinds = sorted({book_group(categories(data, b), b) for b in bs}) if data else []
        for kind in kinds:
            groups[kind] = groups.get(kind, 0) + 1
        owner_id = re.sub(r'\W+', '-', owner.casefold()).strip('-')
        if owner_id:
            owners.setdefault(owner_id, [owner, 0])[1] += 1
        dates = ' '.join(sorted({b['fecha_publicacion'] for b in bs if b.get('fecha_publicacion')}))
        attrs = ' data-groups="' + ' '.join(kinds) + '" data-owner="' + owner_id + '" data-books="' + str(len(bs)) + '"' + (' data-dates="' + dates + '"' if dates else '')
        items.append('<li' + attrs + '><a href="' + href + '">' + image(newest[0], True, '120px', 'catalogue-index__image', '') + '<span>' + esc(name) + '</span></a>'
                     + ('<p class="eyebrow catalogue-when">' + esc(when) + '</p>' if when else '')
                     + '<p>' + str(len(bs)) + (' libro' if len(bs) == 1 else ' libros') + ' en el catálogo' + (' · ' + esc(owner) if owner else '') + '</p>'
                     + '<p class="catalogue-index__bio">' + esc(', '.join(b['titulo'] for b in newest[:2])) + ('…' if len(bs) > 2 else '') + '</p></li>')
    summary = 'Editoriales de los libros recomendados: ' + str(len(ordered)) + ' sellos con sus libros.'
    kinds = [('', 'Todos los tipos')] + [(gid, label + ' (' + str(groups[gid]) + ')') for gid, label in group_options(groups)]
    owner_options = [('', 'Todos los grupos')] + [(oid, o[0] + ' (' + str(o[1]) + ')') for oid, o in sorted(owners.items(), key=lambda kv: kv[1][0].casefold())]
    upcoming = any(b.get('fecha_publicacion', '') > anchor for b in books)
    # Sin JS el formulario queda desactivado y la lista completa sigue a la vista (enlaces rastreables).
    filters = ('<form class="catalogue-filters catalogue-authors-filters" data-index-filters data-noun="sellos" role="search" aria-label="Filtrar editoriales"><fieldset disabled><legend>Encuentra editoriales</legend><div class="catalogue-filter-grid">'
               '<label class="catalogue-search">Buscar por sello o título<input type="search" name="q" data-index-filter="q" maxlength="120" autocomplete="off" placeholder="Nombre del sello o de un libro"></label>'
               + (_index_select('tipo', 'Tipo de libro', kinds) if groups else '') + (_index_select('grupo', 'Grupo editorial', owner_options) if owners else '')
               + _index_select('estado', 'Mostrar', PUBLISHER_STATES) + _index_select('orden', 'Ordenar por', PUBLISHER_SORTS)
               + '</div><div class="catalogue-filter-actions"><button type="submit">Buscar editoriales</button>' + ('<button type="button" class="catalogue-upcoming-link" data-index-shortcut>Sellos con próximos lanzamientos →</button>' if upcoming else '') + '<button type="reset">Restablecer</button></div></fieldset></form>')
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue catalogue-author-page catalogue-authors-index" data-family="recomendaciones"><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol><li><a href="/">Inicio</a></li><li><a href="/recomendaciones/">Libros recomendados</a></li><li aria-current="page">Editoriales del catálogo</li></ol></nav>'
            '<header class="catalogue-author-hero"><p class="eyebrow">Libros recomendados</p><h1>Editoriales del catálogo</h1><p>' + esc(summary) + '</p></header>'
            + filters +
            '<section aria-labelledby="publishers-list"><div class="catalogue-results-head"><h2 id="publishers-list">Todos los sellos</h2><p role="status" aria-live="polite" data-index-count>' + str(len(ordered)) + ' sellos</p></div>'
            '<p class="catalogue-authors-empty" data-index-empty hidden>Ningún sello coincide con esos filtros. <button type="button" data-index-reset>Quitar filtros</button></p>'
            '<ul class="catalogue-author-books" data-index-list>' + ''.join(items) + '</ul></section>'
            '<div class="catalogue-end"><a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div></main>')
    schema = {'@context': 'https://schema.org', '@graph': [{'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': 'Editoriales del catálogo', 'dateModified': collection_modified({}, books)},
                                                  _breadcrumb_schema([('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Editoriales del catálogo', '/recomendaciones/editoriales/')])]}
    page = render_detail_page(template, main, canonical, 'Editoriales de los libros recomendados | David Porto Díaz', summary, schema, None)
    page = page.replace('</head>', '<link rel="stylesheet" href="/assets/catalogue-authors.css?v=' + AUTHORS_ASSET_VERSION + '">\n</head>', 1)
    return page.replace('</body>', '<script defer src="/assets/catalogue-authors.js?v=' + AUTHORS_ASSET_VERSION + '"></script>\n</body>', 1)


def registry_entries(books):
    return [{"id": "reading-book-" + b["id"], "url": url(b), "label": b["titulo"], "shortLabel": b["titulo"], "type": "article", "territory": "recomendaciones", "parentId": "recommendations-hub", "hubId": "recommendations-hub", "discoverability": "secondary", "audience": ["reader"], "jobs": ["buscar-lecturas"], "sourceFile": url(b).lstrip('/') + 'index.html'} for b in books]


RETIRABLE = ('reading-book-', 'reading-author-', 'reading-publisher-')


# Ids que solo crea este builder: si ya no se generan, la entrada vieja se retira (retired_entries), no se arrastra.
GENERATED_ID_PREFIXES = ('reading-book-', 'reading-author-', 'reading-publisher-', 'reading-index-', 'reading-page-', 'reading-genre-')


def retired_entries(previous, current):
    """Fichas que existían y ya no se generan (libro retirado, autor o sello sin libros): siguen en el registro como
    «deprecated», sin página, fuera de índices y del sitemap. El retiro queda declarado y no parece un enlace perdido;
    si la ficha vuelve, su entrada viva la sustituye."""
    live = {e['id'] for e in current}
    return [{**e, 'status': 'deprecated', 'searchIndex': False, 'sitemap': False, 'sourceFile': ''}
            for e in previous if e['id'].startswith(RETIRABLE) and e['id'] not in live]


def merge_registry(previous, generated):
    """Registro nuevo = entradas ajenas + las generadas + las retiradas. Idempotente por construcción: lo que este
    builder genera sustituye a su versión anterior, se llame como se llame (filtrar solo por prefijo duplicaba en
    cada pasada ids nuevos como reading-autores-creditos-fotos y el --check nunca cuadraba)."""
    own = {e['id'] for e in generated}
    foreign = [e for e in previous if e['id'] not in own and not e['id'].startswith(GENERATED_ID_PREFIXES)]
    merged = foreign + list(generated)
    return merged + retired_entries(previous, merged)


def render_map(original, books, authors=(), publishers=(), author_pages=1, genres=(), moods=()):  # skipcq: PY-R1000
    """Bloque del catálogo en el mapa del sitio: listados paginados, editoriales y géneros.

    Ni libro a libro ni autor a autor: con 19 217 fichas el mapa pesaba 4 MB y pa11y lo agotaba en la carga del
    07/12. Cada ficha y cada autor se alcanzan por las páginas del catálogo y de autores, que el mapa enlaza todas;
    así el mapa crece con el número de páginas (1/CATALOGUE_PAGE_SIZE), no con el de libros.
    `authors` queda en la firma por compatibilidad con los llamadores."""
    del authors
    start, end = '<!-- reading-catalogue-map:start -->', '<!-- reading-catalogue-map:end -->'
    original = re.sub(re.escape(start) + r'[\s\S]*?' + re.escape(end) + r'\n?', '', original)
    if not books:
        return original
    continuation_links = ''.join(f'<li><a href="{catalogue_page_url(n)}">Catálogo: página {n}</a></li>' for n in range(2, math.ceil(len(books) / CATALOGUE_PAGE_SIZE) + 1))
    continuation_links += ''.join(f'<li><a href="{authors_page_url(n)}">Autores: página {n}</a></li>' for n in range(2, author_pages + 1))
    continuation_links += ''.join(f'<li><a href="{publisher_page_url(p, n)}">{esc(p["nombre"])}: página {n}</a></li>' for p in publishers for n in range(2, publisher_page_count(p, books) + 1))
    block = start + '<section class="directory-section"><h2>Libros recomendados</h2><p><a href="/recomendaciones/">Explorar el catálogo de lectura</a> · <a href="' + QUIZ_URL + '">Test de lectura</a> · <a href="/recomendaciones/autores/">Autores</a> · <a href="/recomendaciones/editoriales/">Editoriales del catálogo</a> · <a href="' + PHOTO_CREDITS_URL + '">Créditos de las fotos de autores</a></p>'
    if continuation_links:
        block += '<details class="directory-reading-books"><summary>Ver todas las páginas del catálogo</summary><ul class="directory-list">' + continuation_links + '</ul></details>'
    publisher_links = ''.join(f'<li><a href="{publisher_url(p)}">{esc(p["nombre"])}</a></li>' for p in publishers if any(book_publisher_slug(b) == p['slug'] for b in books))
    if publisher_links:
        block += '<details class="directory-reading-books"><summary>Ver editoriales del catálogo</summary><ul class="directory-list">' + publisher_links + '</ul></details>'
    if genres:
        genre_links = '<li><a href="' + WEEK_URL + '">Libros que salen esta semana</a></li><li><a href="' + GENRES_BASE + '">Libros por género</a></li>' + ''.join(f'<li><a href="{genre_url(c)}">Libros de {esc(_genre_label(c))}</a></li>' for c in genres)
        block += '<details class="directory-reading-books"><summary>Ver géneros del catálogo</summary><ul class="directory-list">' + genre_links + '</ul></details>'
    if moods:
        mood_list = '<li><a href="' + MOODS_BASE + '">Libros por emociones</a></li>' + ''.join(f'<li><a href="{mood_url(k)}">{esc(mood_titles(k, e)[1])}</a></li>' for k, e, _ in moods)
        block += '<details class="directory-reading-books"><summary>Ver libros por emociones</summary><ul class="directory-list">' + mood_list + '</ul></details>'
    block += '</section>' + end + '\n'
    require('</main>' in original, 'Mapa del sitio sin main')
    return original.replace('</main>', block + '</main>', 1)


def render_outputs(root, data):  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    """Every file this builder owns, as {relative path: text}; the publisher allowlist must admit them all."""
    books = validate(data, root)  # fija OFFERS_SWEEP
    OWN_TEXTS.clear()
    OWN_TEXTS.update(load_own_texts(root))
    AUTHOR_TEXTS.clear()
    AUTHOR_TEXTS.update(load_author_texts(root))
    PUBLISHER_TEXTS.clear()
    PUBLISHER_TEXTS.update(load_publisher_texts(root))
    GENRE_INTROS.clear()
    GENRE_INTROS.update(load_genre_intros(root))
    GENRE_PICKS.clear()
    GENRE_PICKS.update(load_genre_picks(root))
    apply_moods(root, data)
    WORK_EDITIONS.clear()
    WORK_OF.clear()
    editions, work_of = load_works(root, books)
    WORK_EDITIONS.update(editions)
    WORK_OF.update(work_of)
    index_categories(data)
    authors = author_records(root)
    template = (root / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
    hubs = render_hub_pages(data, books, template)
    outputs = {'recomendaciones/index.html': hubs[0], QUIZ_URL.lstrip('/') + 'index.html': render_quiz_page(data, books, template)}
    for number, page in enumerate(hubs[1:], start=2):
        outputs[catalogue_page_url(number).lstrip('/') + 'index.html'] = page
    for b in books:
        outputs[url(b).lstrip('/') + 'index.html'] = render_book(data, b, template)
    active_authors = [a for a in authors if any(a['nombre'] in b['autores'] for b in books)]
    anchor = data_anchor(books)
    for a in active_authors:
        outputs[author_url(a).lstrip('/') + 'index.html'] = render_author(a, data, books, template, active_authors, anchor)
    catalogue_publishers = all_publisher_records(root)
    author_pages = max(1, math.ceil(len(author_rows(active_authors, books, data, catalogue_publishers, data_anchor(books))) / CATALOGUE_PAGE_SIZE))
    for number in range(1, author_pages + 1):
        outputs[authors_page_url(number).lstrip('/') + 'index.html'] = render_authors_index(active_authors, books, template, data, number, catalogue_publishers)
    outputs[PHOTO_CREDITS_URL.lstrip('/') + 'index.html'] = render_photo_credits(active_authors, template)
    map_path = root / 'mapa-del-sitio/index.html'
    if map_path.exists():
        outputs['mapa-del-sitio/index.html'] = render_map(map_path.read_text(encoding='utf-8'), books, authors, catalogue_publishers, author_pages, [c for c, _ in genre_hubs(data, books)], mood_hubs(books))
    active_publishers = [p for p in catalogue_publishers if any(book_publisher_slug(b) == p['slug'] for b in books)]
    publisher_pages = {p['slug']: publisher_page_count(p, books) for p in active_publishers}
    for p in active_publishers:
        for number in range(1, publisher_pages[p['slug']] + 1):
            outputs[publisher_page_url(p, number).lstrip('/') + 'index.html'] = render_publisher(p, data, books, template, {a['nombre'] for a in authors}, active_authors, number)
    outputs['recomendaciones/editoriales/index.html'] = render_publishers_index(catalogue_publishers, books, template, data)
    hubs = genre_hubs(data, books)
    for c, selected in hubs:
        outputs[genre_url(c).lstrip('/') + 'index.html'] = render_genre(c, selected, data, books, template, hubs, active_authors)
    anchor_day = data_anchor(books)
    for c, selected in hubs:
        outputs[genre_feed_path(c)] = render_feed('Novedades de ' + _genre_label(c) + ' · David Porto Díaz', genre_url(c), 'Últimos libros de ' + _genre_label(c) + ' publicados, con ficha de edición.', selected, anchor_day, genre_feed_path(c))
    outputs[NEWS_FEED_PATH] = render_feed('Novedades de libros · David Porto Díaz', '/recomendaciones/', 'Últimos libros publicados en el catálogo, con ficha de edición.', books, anchor_day, NEWS_FEED_PATH)
    if hubs:
        outputs[GENRES_BASE.lstrip('/') + 'index.html'] = render_genres_index(hubs, books, template)
    moods = mood_hubs(books)
    for key, e, selected in moods:
        outputs[mood_url(key).lstrip('/') + 'index.html'] = render_mood(key, e, selected, data, books, template, hubs, active_authors)
    if moods:
        outputs[MOODS_BASE.lstrip('/') + 'index.html'] = render_moods_index(moods, books, template)
    for stale in (root / MOODS_BASE.strip('/')).glob('*/index.html'):
        if stale.relative_to(root).as_posix() not in outputs:
            outputs[stale.relative_to(root).as_posix()] = mood_redirect(stale.parent.name)
    if week_page := render_week_page(books, data, template, hubs):
        outputs[WEEK_URL.lstrip('/') + 'index.html'] = week_page
    outputs[ICS_PATH] = render_release_ics(books)
    outputs[DEALS_PATH] = render_deals(books)
    outputs[OFFERS_STATE_PATH] = json.dumps({'schema_version': 1, 'comprobado': OFFERS_SWEEP}) + '\n'
    outputs.update(render_llms(data, books, active_authors, active_publishers, root))
    existing = root / 'recomendaciones/libros'
    orphans = [p for p in existing.glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/pagina').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/autores').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/autores/pagina').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/editoriales').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/editoriales').glob('*/pagina/*/index.html') if p.relative_to(root).as_posix() not in outputs]
    # Un género que baja del mínimo deja de tener página: no es una ficha retirada, su URL vuelve al catálogo filtrado.
    for stale in (root / 'recomendaciones/generos').glob('*/index.html'):
        if stale.relative_to(root).as_posix() not in outputs:
            outputs[stale.relative_to(root).as_posix()] = genre_redirect(stale.parent.name)
            outputs[stale.parent.relative_to(root).as_posix() + '/feed.xml'] = render_feed('Género sin página propia', '/recomendaciones/', 'Este género ya no tiene página propia.', [], data_anchor(books), stale.parent.relative_to(root).as_posix() + '/feed.xml')
    require(not orphans, 'Hay fichas existentes fuera de los datos: revisar retirada/URL antes de eliminarlas')
    registry = json.loads((root / 'data/content-registry.json').read_text(encoding='utf-8'))
    previous = list(registry['entries'])
    registry['entries'] = registry_entries(books)
    registry['entries'] += [{'id': 'reading-author-' + a['slug'], 'url': author_url(a), 'label': a['nombre'], 'shortLabel': a['nombre'], 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': author_url(a).lstrip('/') + 'index.html'} for a in active_authors]
    registry['entries'] += [{'id': 'reading-publisher-' + p['slug'], 'url': publisher_url(p), 'label': p['nombre'], 'shortLabel': p['nombre'], 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': publisher_url(p).lstrip('/') + 'index.html'} for p in active_publishers]
    registry['entries'] += [{'id': 'reading-index-' + key, 'url': '/recomendaciones/' + key + '/', 'label': label, 'shortLabel': label, 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'footerEligible': True, 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': 'recomendaciones/' + key + '/index.html'} for key, label in (('autores', 'Autores'), ('editoriales', 'Editoriales del catálogo'))]
    registry['entries'] += [{'id': 'reading-genre-' + c['slug'], 'url': genre_url(c), 'label': 'Libros de ' + _genre_label(c), 'shortLabel': c['nombre'], 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': genre_url(c).lstrip('/') + 'index.html'} for c, _ in hubs]
    if hubs:
        registry['entries'] += [{'id': 'reading-index-generos', 'url': GENRES_BASE, 'label': 'Libros por género', 'shortLabel': 'Géneros', 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'footerEligible': True, 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': GENRES_BASE.lstrip('/') + 'index.html'}]
    registry['entries'] += [{'id': 'reading-mood-' + k, 'url': mood_url(k), 'label': mood_titles(k, e)[1], 'shortLabel': e['nombre'], 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': mood_url(k).lstrip('/') + 'index.html'} for k, e, _ in moods]
    if moods:
        registry['entries'] += [{'id': 'reading-index-emociones', 'url': MOODS_BASE, 'label': 'Libros por emociones', 'shortLabel': 'Emociones', 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'footerEligible': True, 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': MOODS_BASE.lstrip('/') + 'index.html'}]
    if week_page:
        registry['entries'] += [{'id': 'reading-index-novedades-semana', 'url': WEEK_URL, 'label': 'Libros que salen esta semana', 'shortLabel': 'Novedades de la semana', 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': WEEK_URL.lstrip('/') + 'index.html'}]
    registry['entries'] += [{'id':f'reading-page-{n}','url':catalogue_page_url(n),'label':f'Libros recomendados: página {n}','shortLabel':f'Página {n}','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':catalogue_page_url(n).lstrip('/')+'index.html'} for n in range(2, max(1, math.ceil(len(books) / CATALOGUE_PAGE_SIZE)) + 1)]
    registry['entries'].append({'id':'reading-autores-creditos-fotos','url':PHOTO_CREDITS_URL,'label':'Créditos de las fotos de autores','shortLabel':'Créditos de fotos','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':PHOTO_CREDITS_URL.lstrip('/')+'index.html'})
    registry['entries'] += [{'id':f'reading-page-autores-{n}','url':authors_page_url(n),'label':f'Autores: página {n}','shortLabel':f'Autores · página {n}','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':authors_page_url(n).lstrip('/')+'index.html'} for n in range(2, author_pages + 1)]
    registry['entries'] += [{'id':f'reading-page-editorial-{p["slug"]}-{n}','url':publisher_page_url(p, n),'label':f'{p["nombre"]}: página {n}','shortLabel':f'{p["nombre"]} · página {n}','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':publisher_page_url(p, n).lstrip('/')+'index.html'} for p in active_publishers for n in range(2, publisher_pages[p['slug']] + 1)]
    registry['entries'].append({'id': 'reading-test-de-lectura', 'url': QUIZ_URL, 'label': 'Test de lectura: ¿qué libro leer?', 'shortLabel': 'Test de lectura', 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'sourceFile': QUIZ_URL.lstrip('/') + 'index.html'})
    registry['entries'] = merge_registry(previous, registry['entries'])
    outputs['data/content-registry.json'] = json.dumps(registry, ensure_ascii=False, indent=2) + '\n'
    return books, outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--data', type=Path)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--hoy', type=date.fromisoformat, help='día del despliegue (AAAA-MM-DD, Madrid); sin él, el de los datos')
    args = parser.parse_args()
    root = args.root.resolve()
    global HOY  # skipcq: PYL-W0603 - parámetro del proceso, se fija una vez al arrancar
    HOY = dia_del_despliegue(args.hoy, os.environ)
    try:
        data = catalogue_store.load(args.data or root / 'data/reading-catalogue.json')
        books, outputs = render_outputs(root, data)
        drift = []
        for rel, text in outputs.items():
            target = root / rel
            current = None if not target.exists() else (target.read_bytes().decode('utf-8') if rel.endswith('.ics') else target.read_text(encoding='utf-8'))
            if current != text:
                drift.append(rel)
                if not args.check:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    (target.write_bytes(text.encode('utf-8')) if rel.endswith('.ics') else target.write_text(text, encoding='utf-8', newline='\n'))
        require(not args.check or not drift, 'Catálogo desactualizado: ' + ', '.join(drift))
        print(f'Catálogo OK: {len(books)} libros publicados; {len(drift)} archivos {"pendientes" if args.check else "actualizados"}.')
        return 0
    except (ValidationError, ValueError, KeyError, TypeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
