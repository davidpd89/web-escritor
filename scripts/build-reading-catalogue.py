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
import itertools
import importlib.util
import json
import heapq
import math
import tempfile
import zlib
import os
import re
import unicodedata
import sys
import types
import time
from collections import Counter
from collections.abc import MutableMapping
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, quote_plus, urlparse
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_shell import inject_shell_auto
from cerrojo_build_pesado import cerrojo  # un solo build pesado a la vez entre worktrees
from reading_grupo_sello import grupo_para_mostrar
from reading_catalogue_publishers import NOMBRE_MAX as PUBLISHER_NAME_MAX, publisher_key
from reading_intake_core import strip_shouting, decode_text_entities, credit_key, display_author_page, display_credits, display_publisher
from reading_titles import display_title, etiqueta_paginas, sin_campana_en_titulo, sin_etiqueta_de_edicion
from miles_es import miles
from reparto import repartir  # las páginas, entre los núcleos de la máquina
from panel_catalogo import ID_CASILLA, date_fields, facet_group, filter_panel, filter_section, search_box, sort_select, view_switch
from author_names import EDITION_NOISE as EDITION_NOISE_SHARED, pais_de_autor, photo_credit_name, work_key
import editoriales_logos  # noqa: E402 - logos de su web
import reading_cover_store as cover_store
import reading_evidence
from texto_sin_puestos import sin_puestos
import texto_fuentes  # fuentes que no lo son y frases sobre lo que no se encontró
import edicion_especial
import seo_grupos
import portada_provisional
import reading_autopublicado
import registro_contenido
import reading_author_links as third_party_links
import site_clock
import amazon_rutas_catalogo
import canales_comunidad
import coherencia_clasificacion
import generos_jerarquia
import idiomas_libro
import lugares_libro
import extras_amazon
import obras_pantalla
import oficios_libro
import entrevista_paginas
import entrevistas  # noqa: E402
import premios_libros
from pruebas_amazon import AUDIBLE_TITLE_TRIAL, AUDIBLE_TRIAL, KINDLE_UNLIMITED_TRIAL, audible_trial_url, precio_socio  # noqa: F401
import coherencia_sagas  # el texto de autor, sin contradecir los números reales de sus sagas
import orden_sagas  # clave de serie y número del título, compartidos con «Siguiente» de la ficha
import reading_catalogue_store as catalogue_store  # noqa: E402
from editoriales_wikidata import datos_publicos, web_oficial, wikidata_url  # noqa: E402
from mercado_edicion import en_espana, extranjera  # noqa: E402

_tildes_spec = importlib.util.spec_from_file_location('check_copy_tildes', Path(__file__).resolve().parent / 'check-copy-tildes.py')
copy_tildes = importlib.util.module_from_spec(_tildes_spec)
_tildes_spec.loader.exec_module(copy_tildes)

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://davidportodiaz.com"
COMMUNITIES = ROOT / "data" / "communities.json"


def whatsapp_invite(config) -> str:
    """El canal diario de WhatsApp, el mismo que /comunidad/."""
    return next((g.get('invite') or '' for g in config.get('groups') or [] if g.get('id') == 'whatsapp-resumen'), '')


@functools.lru_cache(maxsize=1)
def catalogue_channels():
    """Canales oficiales compartidos con /comunidad/, sin duplicar invitaciones."""
    config = json.loads(COMMUNITIES.read_text(encoding='utf-8'))
    digest = next(g for g in config['groups'] if g['id'] == 'todos')
    return {'whatsapp': whatsapp_invite(config),
            'telegram': digest.get('invite') or config['platforms']['telegram']['invite'],
            'discord': config['platforms']['discord']['invite']}


SHARE_ICON = '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M12 3v12M7.5 7.5 12 3l4.5 4.5M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/></svg>'


def share_button(b):
    """Botón de compartir la ficha del libro (Web Share API; sin ella copia el enlace). Lo gestiona reading-catalogue.js."""
    return (f'<button type="button" class="catalogue-share" data-share-url="{esc(url(b))}" data-share-title="{esc(display_title(b["titulo"]))}" '
            f'aria-label="Compartir {esc(display_title(b["titulo"]))}" title="Compartir">{SHARE_ICON}</button>')


ICONO_WHATSAPP = ('<svg viewBox="0 0 24 24" width="19" height="19" aria-hidden="true">'
                  '<path fill="currentColor" d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z"/></svg>')


def catalogue_channel_links(icons=False):
    nombres = {'whatsapp': 'WhatsApp', 'telegram': 'Telegram', 'discord': 'Discord'}
    paths = {
        'telegram': 'M21.4 3.6 2.9 10.8c-1.2.5-1.2 1.2-.2 1.5l4.7 1.5 1.8 5.6c.2.6.4.8.9.8.4 0 .6-.2.9-.5l2.3-2.2 4.7 3.5c.9.5 1.5.2 1.7-.8l3.1-14.5c.3-1.3-.5-1.8-1.4-1.5zM9.6 14.4l-.4 4.1-1.4-4.6 10.4-6.6-8.6 7.1z',
        'discord': 'M19.3 5.3A16.6 16.6 0 0 0 15.2 4l-.5 1a15.4 15.4 0 0 0-5.4 0L8.8 4a16.6 16.6 0 0 0-4.1 1.3C2.1 9.2 1.4 13 1.7 16.7a16.7 16.7 0 0 0 5.1 2.6l1.1-1.8-1.7-.9.4-.3a11.9 11.9 0 0 0 10.8 0l.4.3-1.7.9 1.1 1.8a16.6 16.6 0 0 0 5.1-2.6c.4-4.3-.7-8-3-11.4zM8.7 14.4c-1 0-1.8-.9-1.8-2s.8-2 1.8-2 1.8.9 1.8 2-.8 2-1.8 2zm6.6 0c-1 0-1.8-.9-1.8-2s.8-2 1.8-2 1.8.9 1.8 2-.8 2-1.8 2z'}
    return ' '.join(f'<a href="{esc(url)}" class="catalogue-channel catalogue-channel--{key}" title="Seguir en {nombres[key]}" aria-label="Seguir en {nombres[key]}">'
                    + ((ICONO_WHATSAPP if key == 'whatsapp' else f'<svg viewBox="0 0 24 24" width="19" height="19" aria-hidden="true"><path fill="currentColor" d="{paths[key]}"/></svg>') if icons else nombres[key])
                    + '</a>' for key, url in catalogue_channels().items())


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
        '<details class="catalogue-community"><summary class="catalogue-upcoming-link">Recíbelos en WhatsApp, Telegram o Discord</summary>'
        '<div class="catalogue-community__panel" id="comunidad" role="region" aria-labelledby="catalogue-community-title">'
        '<h3 id="catalogue-community-title">Únete a la comunidad de WhatsApp, Telegram o Discord</h3>'
        '<p>Cada día a las 11:30 avisamos de los libros que salen a la venta en España. Tú eliges cuántos mensajes recibes:</p>'
        '<ul class="catalogue-community__options">'
        f'<li><strong>1 mensaje al día.</strong> {html.escape(digest["name"])}: todos los libros de hoy y un enlace para verlos juntos en Amazon.</li>'
        '<li><strong>1 mensaje los lunes.</strong> Próximos lanzamientos: lo que sale en los 7 días siguientes.</li>'
        '<li><strong>Libro a libro.</strong> Portada, editorial y sinopsis de cada novedad, también solo de tus géneros (thriller, romántica, fantasía, histórica…).</li>'
        f'<li><strong>Kindle.</strong> <a href="{html.escape(groups["kindle"]["invite"])}" rel="noopener">Libros gratis y ofertas</a>, con el precio comprobado cada tarde.</li>'
        f'<li><strong>Audiolibros.</strong> <a href="{html.escape(groups["audiolibros"]["invite"])}" rel="noopener">Novedades para escuchar</a> y la prueba gratis de Audible.</li>'
        '</ul><p class="catalogue-community__actions">'
        f'<a class="catalogue-community__join catalogue-community__join--whatsapp" href="{html.escape(whatsapp_invite(config))}" rel="noopener">WhatsApp · 1 mensaje al día</a>'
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


@functools.lru_cache(maxsize=1)
def _veredictos():
    from reading_taxonomy import load_verdicts
    return load_verdicts()


def genre_channel(cats, config=None, rutas=(), libro=None):
    """Canal temático de Telegram que corresponde a un libro o a un género (GPT Telegram r1: uno por página,
    determinista). Recorre las categorías en su orden (género antes que temática), y para cada una el primer grupo
    «temas» activo, completo y con invitación válida que la incluya, en el orden de data/communities.json (el orden es
    intención editorial). Sin coincidencia, None. Con `rutas` (las categorías de la web del libro) decide
    canales_comunidad.canal_de, la regla del publicador: el botón lleva al canal donde sale de verdad ese libro."""
    if config is None:
        config = _community_config()
    groups = [g for g in config.get("groups", ())
              if g.get("section") == "temas" and g.get("status") == "active"
              and g.get("id") and g.get("name") and valid_telegram_invite(g.get("invite"))]
    ordered = sorted(cats, key=lambda c: (0 if c.get("tipo") == "genero" else 1))
    if rutas:
        ids = sorted((c["id"] for c in ordered), key=lambda i: i != "infantil")
        return canales_comunidad.canal_de({"rutas": rutas, "categories": ids, "title": (libro or {}).get("titulo", ""),
                                           "veredicto": _veredictos().get((libro or {}).get("id"))}, groups)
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
    whatsapp = whatsapp_invite(config)
    whatsapp_link = (f'<a class="text-action" href="{html.escape(whatsapp, quote=True)}" rel="noopener">También en WhatsApp</a>'
                     if whatsapp.startswith("https://whatsapp.com/channel/") else "")
    title_id = html.escape("genre-channel-" + str(group["id"]), quote=True)
    discord_text = "Mismo canal en Discord" if propio.startswith("https://discord.gg/") else "Comunidad en Discord"
    discord_link = (f'<a class="text-action" href="{html.escape(discord, quote=True)}" rel="noopener">{discord_text}</a>'
                    if discord.startswith("https://") else "")
    return (
        f'<aside class="catalogue-community__panel catalogue-genre-channel" aria-labelledby="{title_id}" data-pagefind-ignore="all">'
        + (f'<h2 id="{title_id}">No te pierdas las novedades de {html.escape(_channel_topic(group))}</h2>' if source == 'book' else
           f'<h2 id="{title_id}">Novedades de {html.escape(_channel_topic(group))} en Telegram</h2>') +
        f'<p>{html.escape(_channel_cadence(group))}</p>'
        '<p class="catalogue-community__actions">'
        f'<a class="catalogue-community__join catalogue-community__join--telegram" href="{html.escape(invite, quote=True)}" rel="noopener">Unirme en Telegram</a>'
        f'{whatsapp_link}'
        f'{discord_link}'
        '<a class="text-action" href="/comunidad/">Ver todos los canales</a></p>'
        '</aside>'
    )


FICHA_CSS = '<link rel="stylesheet" href="/assets/ficha-libro.css?v=7">'
# Lo que la ficha de autor y la de sello añaden a la de libro (27/12): foto redonda, bloques y cajas plegadas. Va aparte
# para no cambiar ficha-libro.css (y su ?v=) ni una letra de las fichas de libro.
PERFIL_CSS = '<link rel="stylesheet" href="/assets/ficha-perfil.css?v=8">'


def with_community_css(page):
    if 'catalogue-genre-channel' in page and COMMUNITY_CSS not in page:
        page = page.replace('</head>', COMMUNITY_CSS + '</head>', 1)
    return page
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
TYPES = {"genero": "Género", "tematica": "Temática", "edad": "Edad", "contenido": "Contenido", "epoca": "Época", "temporada": "Temporada"}
# Lo único que se enseña y se filtra: género (materias de Amazon y de la editorial) y edad (la declarada).
# Temática, contenido y época son reglas propias sobre palabras clave: «Día de la Madre» salía en cualquier
# libro de crianza y San Valentín en cualquier romance (David, 08/11). Siguen en los datos solo para agrupar
# (Tipo de libro) y relacionar fichas; nunca como etiqueta, filtro ni texto. Las temporadas (David, 17/12) salen
# solo del título o la colección (reading_taxonomy.SEASONS) y no se enseñan (sus páginas se retiraron el 24/12).
PUBLIC_TYPES = ("genero", "edad")


def public(cats):
    return [c for c in cats if c["tipo"] in PUBLIC_TYPES]
NO_AGE = {"tipo": "edad", "id": "sin-edad", "nombre": "Sin edad indicada"}
NO_GENRE = {"tipo": "genero", "id": "sin-genero", "nombre": "Sin género indicado"}
NO_VALUE = {"edad": NO_AGE, "genero": NO_GENRE}  # por faceta: valor de reserva para los libros que no traen ninguno


def facet_categories(cats):
    """Categorías públicas para filtrar; un libro sin franja de edad o sin género entra en «Sin edad indicada» /
    «Sin género indicado» en vez de quedar fuera del filtro (6 787 de 7 427 no traen edad; 23 no traen género) o de
    contarse como «Adultos» sin saberlo. Vale también para los libros que traiga la carga nocturna."""
    shown = public(cats)
    return shown + [fallback for kind, fallback in NO_VALUE.items() if not any(c["tipo"] == kind for c in shown)]


PRICE_FIELDS = {'precio_centimos', 'precio_referencia_centimos'}
# Lo que Amazon dijo al leer el precio (reading_amazon_market.disponibilidad_schema); sin dato no está la clave.
DISPONIBILIDADES = {'InStock', 'PreOrder', 'BackOrder'}
# Una oferta solo se muestra si Amazon la confirmó hace como mucho estos días; después desaparece sola.
OFFER_MAX_DAYS = 3
# Día del último barrido de precios (máxima fecha_verificacion con precio). Las ofertas reconfirmadas ese día
# no llevan fecha en el HTML: el navegador la lee de ofertas-estado.json, así reconfirmar no reescribe fichas.
OFFERS_SWEEP = ''
OFFERS_STATE_PATH = 'recomendaciones/ofertas-estado.json'
BOOK_FIELDS = set("id slug titulo autores descripcion_breve estado portada_local portada_fuente_url portada_edicion_verificada autorizacion_o_base_uso portada_fecha_revision portada_ancho portada_alto fuente_bibliografica_url fecha_verificacion descripcion_original_confirmada url_amazon_afiliada isbn13 edicion editorial fecha_publicacion anio_publicacion numero_paginas fuente_publicacion_url idioma edad_recomendada fuente_edad_url avisos_contenido lectura_personal_confirmada evidencia_lectura autoria_propia resenas fragmento_url fecha_actualizacion editorial_catalogo_slug pvp_centimos pvp_fecha_verificacion audio_descripcion audio_voz formatos_compra fragmento_texto fragmento_uso_autorizado fragmento_base_uso audio_fragmento".split())
# «Bolsillo»: otra edición en tapa blanda que Amazon vende en la misma ficha; una fila más con su precio (David, 21/12).
FORMATS = {"tapa-blanda": "Tapa blanda", "tapa-dura": "Tapa dura", "bolsillo": "Bolsillo", "ebook": "Kindle", "audiolibro": "Audiolibro"}
BOOK_FIELDS.update({'editorial_slug', 'formato_edicion', 'amazon_busqueda_isbn', 'fecha_publicacion_parcial', 'precios_amazon_revision', 'formatos_amazon_buscados', 'formatos_pagina_buscados', 'portadas_amazon_buscadas', 'portada_sustituida'})
BOOK_FIELDS.update({'sinopsis_breve', 'sinopsis_fuente_url', 'sinopsis_tipo', 'categorias_excluidas', 'sinopsis_completa'})
# Público según la mayoría de ramas de Amazon de la edición impresa (barrido de precios; reading_taxonomy.node_audience).
BOOK_FIELDS.add('publico_amazon')
# Departamentos de Amazon donde los listados vieron el libro («Infantil > Fantasía»): evidencia para clasificar.
BOOK_FIELDS.add('categorias_amazon')
# ASIN que el barrido de la API vio como otro libro: no se vuelven a meter como formato (reading_amazon_market.drop_foreign_asins).
BOOK_FIELDS.add('asin_ajenos')
# Saga que declara la ficha de Amazon ({nombre, numero, total}): orden de lectura cuando el texto del autor no la trae.
BOOK_FIELDS.add('saga_amazon')
# Portada propia de Kindle y de audiolibro ({formato: {asin, portada_local, ancho, alto, fuente_url, fecha}}): la tarjeta
# la enseña al filtrar por ese formato (reading_amazon_market.apply_format_covers; David, 21/12).
BOOK_FIELDS.add('portadas_formato')
FORMAT_COVER_KEYS = ('ebook', 'audiolibro')
# Derivado en cada carga (reading_autopublicado): KDP, Lulu, autor-editor. Solo `true`; si no, el campo no está.
BOOK_FIELDS.add('autopublicado')
# Lo demás que trae la ficha de Amazon (también compraron, medidas, traductores, más vendidos…): docs/amazon-campos.md §8.
from campos_ficha_amazon import CAMPOS_LIBRO_FICHA, campos_invalidos as campos_ficha_amazon_invalidos, personas_jsonld  # noqa: E402
BOOK_FIELDS.update(CAMPOS_LIBRO_FICHA)
# Ficha de la editorial, primer capítulo, avance de la obra y guía de lectura, solo enlazados (scripts/recursos_oficiales.py).
import recursos_oficiales  # noqa: E402
BOOK_FIELDS.add('recursos_oficiales')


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


FALLOS_ENV = 'CATALOGO_FALLOS'  # fichero donde main() deja {id de libro: motivo} de lo que no se pudo pintar


class FichasSinPintar(ValidationError):
    """Libros que validan pero no se pueden pintar: {id: motivo}."""

    def __init__(self, fallos):
        libro, regla = next(iter(fallos.items()))
        super().__init__('Fichas sin pintar: ' + '; '.join(f'{i}: {r}' for i, r in list(fallos.items())[:20]), libro=libro, regla=regla)
        self.fallos = fallos


def con_dueno(posicion):
    """Un error al pintar un libro sale como ValidationError con su id, para que la carga aparte ese libro.

    24/12: el primer libro en edición de bolsillo lanzó «KeyError: 'bolsillo'», sin decir de quién era, y la carga perdió
    2 h y 932 altas. Los fallos de validate() ya tenían dueño; los de pintar, no."""
    def decorar(pintar):
        @functools.wraps(pintar)
        def pinta(*args, **kwargs):
            try:
                return pintar(*args, **kwargs)
            except ValidationError:
                raise
            except (LookupError, TypeError, ValueError, AttributeError) as exc:
                libro = args[posicion]['id']
                regla = f'no se puede pintar: {type(exc).__name__} {exc}'
                raise ValidationError(f'{libro}: {regla}', libro=libro, regla=regla) from exc
        return pinta
    return decorar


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


OFICIOS_DE_FICHA = ('traductores', 'ilustradores', 'narradores')


def presentar_nombres(libros):
    """Autor y sello de cada libro con el nombre que se muestra («osvaldo cibils» → «Osvaldo Cibils», «DOBBS.» → «DOBBS»).
    Las fichas de autor y de sello pasan por las mismas funciones al leerse, así el nombre sigue uniendo libro y ficha.
    Idempotente: la cuarentena vuelve a validar el mismo lote."""
    for b in libros:
        b['autores'] = [display_author_page(n) for n in b['autores']]
        if b.get('editorial'):
            b['editorial'] = display_publisher(b['editorial'])
    # Quien traduce, ilustra o narra, igual: el 01/01/2027, 300 salían «SARAH JENNINGS» o partidos, «YOLANDA, FONTAL RUEDA».
    formas = Counter(n for b in libros for campo in ('autores', *OFICIOS_DE_FICHA) for n in b.get(campo) or ()
                     if ' ' in n and ';' not in n and not n.isupper())
    conocidas = {}
    for n, _ in formas.most_common():
        conocidas.setdefault(credit_key(n), n)
    for b in libros:
        for campo in OFICIOS_DE_FICHA:
            if b.get(campo) and not (limpios := display_credits(b[campo], conocidas)):
                del b[campo]  # solo quedaba un resto («, S»): mejor no nombrar a nadie
                b.pop(campo + '_fuente', None)
            elif b.get(campo):
                b[campo] = limpios
        if b.get('otros_papeles'):
            b['otros_papeles'] = [{**p, 'nombre': display_author_page(p['nombre'])} for p in b['otros_papeles']]
    return libros


def con_libro(valida):
    """Un fallo dentro de la ficha de un libro sale con ese libro en `ValidationError.libro` (y su motivo en
    `regla`): `valida` anota en `actual['libro']` la ficha que está revisando."""
    @functools.wraps(valida)
    def envuelta(data, root):
        actual = {}
        try:
            return presentar_nombres(valida(data, root, actual))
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
        # Una ficha por obra en la web: un borrador no se publica, así que la edición retirada por
        # reading_quarantine.repair_reunir_ediciones puede seguir en los datos sin chocar con la que queda.
        if b['estado'] != 'borrador':
            work = (b['titulo'].strip().casefold(), tuple(sorted(a.strip().casefold() for a in b['autores'])))
            unico(work_owner, work, name, 'obra duplicada; reunir las ediciones en una ficha')
        require(b.get('publico_amazon') in (None, 'infantil'), f"{name}: publico_amazon inválido")
        rutas_amazon = b.get('categorias_amazon')  # no «cats»: ese nombre es la lista de categorías de validate
        require(rutas_amazon is None or (isinstance(rutas_amazon, list)
                                         and all(isinstance(r, str) and r.strip() for r in rutas_amazon)),
                f"{name}: categorias_amazon debe ser lista de rutas")
        saga_amz = b.get('saga_amazon')
        # «Parte de la serie» sin número (detalles de Amazon) es una saga sin posición: el total exige número.
        require(saga_amz is None or (isinstance(saga_amz, dict) and isinstance(saga_amz.get('nombre'), str) and saga_amz['nombre'].strip()
                                     and (saga_amz.get('numero') is None or type(saga_amz['numero']) is int and saga_amz['numero'] > 0)
                                     and (saga_amz.get('total') is None or type(saga_amz.get('numero')) is int and type(saga_amz['total']) is int and saga_amz['total'] >= saga_amz['numero'])),
                f"{name}: saga_amazon inválida")
        for problema in campos_ficha_amazon_invalidos(b):
            require(False, f"{name}: {problema}", regla='campo de la ficha de Amazon inválido')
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
            require(b.get('sinopsis_tipo') in {'extracto_editorial', 'resumen_propio', 'resumen_documentado'} and https(b.get('sinopsis_fuente_url')), f'{name}: sinopsis sin procedencia')
        if 'sinopsis_completa' in b:
            require(isinstance(b['sinopsis_completa'], str) and 60 <= len(b['sinopsis_completa']) <= 4500 and https(b.get('sinopsis_fuente_url')), f'{name}: sinopsis completa inválida')
        if b.get('categorias_excluidas'):
            require(isinstance(b['categorias_excluidas'], list) and all(c in ids for c in b['categorias_excluidas']), f'{name}: exclusiones de categorías inválidas')
        for key in ("portada_fuente_url", "fuente_bibliografica_url", "fuente_publicacion_url", "fuente_edad_url", "fragmento_url"):
            if b.get(key):
                require(https(b[key]), f"{name}: {key} debe ser HTTPS")
        if 'recursos_oficiales' in b:
            fallos = recursos_oficiales.errores(b['recursos_oficiales'])
            require(not fallos, f"{name}: recursos oficiales inválidos ({'; '.join(fallos)})")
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
        require(b.get("autopublicado", True) is True, f"{name}: autopublicado solo puede ser true")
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
        own_covers = b.get('portadas_formato', {})
        for fmt, own in own_covers.items() if isinstance(own_covers, dict) else [(None, None)]:
            require(fmt in FORMAT_COVER_KEYS and isinstance(own, dict) and isinstance(own.get('asin'), str), f"{name}: portadas_formato inválido", regla='portada de formato')
            if own.get('portada_local') is not None:
                require(bool(re.fullmatch(r"/assets/reading-covers/[a-z0-9-]+\.webp", own['portada_local'])) and cover_store.exists(own['portada_local'], root)
                        and all(type(own.get(k)) is int and own[k] > 0 for k in ('ancho', 'alto')), f"{name}: portada de {fmt} inexistente o sin medidas", regla='portada de formato')
        if local is not None or not stored:
            _, size, fmt, corrupta = _huella_portada(file)
            if corrupta:
                raise ValidationError(f"{name}: portada corrupta", libro=name, regla='portada corrupta') from corrupta
            if size != (b['portada_ancho'], b['portada_alto']):
                # Ancho y alto son derivados de la imagen: la imagen manda. Un dato desfasado (portada sustituida en
                # el almacén sin reescribir la ficha) tumbaba la regeneración entera de la PR de datos (#2669, 22/12);
                # se corrige en memoria y lo publicado lleva las medidas reales.
                print(f"aviso: {name}: medidas de portada {b['portada_ancho']}x{b['portada_alto']} -> {size[0]}x{size[1]} (las de la imagen)", file=sys.stderr)
                b['portada_ancho'], b['portada_alto'] = size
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
            require(isinstance(option, dict) and set(option) - PRICE_FIELDS - {'disponibilidad'} == {'formato', 'url', 'fuente_url', 'fecha_verificacion'}, f'{name}: formato de compra inválido')
            require(option.get('disponibilidad', 'InStock') in DISPONIBILIDADES, name + ': disponibilidad inválida')
            for key in PRICE_FIELDS:
                require(key not in option or (type(option[key]) is int and (50 if option.get('formato') in DIGITAL_FORMATS else 100) <= option[key] <= 100000), f'{name}: precio de formato fuera de rango')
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
    # En la web solo lo publicado con portada real (portada_provisional.en_la_web): el resto sigue validado arriba.
    published = [b for b in books if portada_provisional.en_la_web(b)]
    # Toda forma de pintar pasa por aquí (render_outputs, tests que llaman a render_hub/render_book): fijar el
    # barrido solo en render_outputs dejaba al resto pintando sin él y el hub no casaba con el generado (#1873).
    global OFFERS_SWEEP  # skipcq: PYL-W0603 - derivado de los libros validados, antes de pintar
    OFFERS_SWEEP = offers_sweep(published)
    # Igual que el barrido: el tramo de edad de Infantil y juvenil sale de aquí, así render_hub y los tests que
    # pintan una página suelta ven las mismas rutas que render_outputs (#2728 rojo por omitir set_route_ages).
    set_route_genres(data, books)
    set_route_ages(books)
    return published


def url(b):
    return f"/recomendaciones/libros/{b['slug']}/"


# Índice libro → categorías que main() activa solo mientras pinta: sin él, cada ficha recorre todas las relaciones
# por cada libro afín y el coste crece con el cubo del catálogo. Fuera de main() (tests) se calcula al vuelo.
CATEGORY_INDEX = None
# False: solo lo que necesita cada ficha, sin lo que se decide mirando todo el catálogo: los afines salen de _related_base,
# sin reparto recíproco, y no hay piloto «Esta edición en datos».
REPARTO = True


def index_categories(data, reparto=True):
    """Activa el índice para `data` (main() y los tests que pintan el catálogo real). Mutar data después lo invalida.

    `reparto=False` es para quien pinta unas pocas fichas: el reparto recíproco calcula los afines de TODOS los libros
    antes de pintar la primera (28/12: 45.887; varios contratos tardaban de 4 a 9 min cada uno solo por eso)."""
    global CATEGORY_INDEX, REPARTO
    REPARTO = reparto
    index = {}
    for r in data.get('libro_categorias', ()):
        index.setdefault(r['libro_id'], set()).add(r['categoria_id'])
    CATEGORY_INDEX = (data, index)


def con_indice(data):
    """Activa el índice de `data` si no es ya el activo: repetirlo tiraría lo calculado."""
    if CATEGORY_INDEX is None or CATEGORY_INDEX[0] is not data:
        index_categories(data)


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


_POR_LISTA: dict[str, tuple] = {}


def una_vez(nombre, entradas, compute):
    """`compute()` una sola vez por construcción para las mismas `entradas` (los mismos objetos, no iguales).

    Sellos y autores recorrían el catálogo entero en cada ficha, y las 85 páginas del índice de autores rehacían las
    filas y las tarjetas de los 4.000 autores. Solo con el índice activo (index_categories): fuera de la
    construcción, los tests cambian los datos entre llamadas y se calcula al vuelo."""
    if CATEGORY_INDEX is None:
        return compute()
    clave = (CATEGORY_INDEX, *entradas)
    hit = _POR_LISTA.get(nombre)
    if hit is None or len(hit[0]) != len(clave) or any(a is not b for a, b in zip(hit[0], clave)):
        hit = _POR_LISTA[nombre] = (clave, compute())
    return hit[1]


def libros_por(books, nombre, claves):
    """{clave: [libros]} en el orden de `books`; `claves(b)` da las de cada libro."""
    def compute():
        out = {}
        for b in books:
            for clave in dict.fromkeys(claves(b)):
                out.setdefault(clave, []).append(b)
        return out
    return una_vez(nombre, (books,), compute)


def published_books(data):
    return cached(data, 'published', lambda: [x for x in data['libros'] if portada_provisional.en_la_web(x)])


HEADING_FORMATS = {'tapa-dura': 'tapa dura', 'tapa-blanda': 'tapa blanda', 'bolsillo': 'bolsillo', 'ebook': 'ebook', 'audiolibro': 'audiolibro'}


def book_headings(data):
    """{id: (título limpio, lo que lo distingue)} de las fichas que comparten título con otra publicada (ediciones u homónimos).
    Cada una lleva solo lo mínimo que la separa del resto: autor, editorial, formato y año, y el ISBN si nada de eso basta.
    El <title> y la meta ya eran únicos; el H1 repetía el título en 255 grupos. Hasta el 01/01/2027 bastaba con que dos
    ediciones del grupo empataran para que las demás enseñaran también su ISBN."""
    def compute():
        groups = {}
        for x in published_books(data):
            groups.setdefault(display_title(x['titulo']).casefold(), []).append(x)
        attrs = (lambda x: ', '.join(x['autores']),
                 lambda x: x.get('editorial') or '',
                 lambda x: HEADING_FORMATS.get(x.get('formato_edicion'), ''),
                 lambda x: 'edición de ' + edition_date(x)[:4] if edition_date(x) else '')
        combos = [c for n in range(1, len(attrs) + 1) for c in itertools.combinations(range(len(attrs)), n)]
        out = {}
        for group in groups.values():
            if len(group) < 2:
                continue
            values = {x['id']: tuple(f(x) for f in attrs) for x in group}
            veces = {c: Counter(tuple(v[i] for i in c) for v in values.values()) for c in combos}
            usados = set()
            for x in group:
                v = values[x['id']]
                elegido = next((c for c in combos if all(v[i] for i in c) and veces[c][tuple(v[i] for i in c)] == 1), None)
                rasgo = ' · '.join(v[i] for i in elegido) if elegido else ''
                if not rasgo or rasgo in usados:
                    rasgo = x.get('isbn13') or x['id']
                usados.add(rasgo)
                out[x['id']] = display_title(x['titulo']), rasgo
        return out
    return cached(data, 'book_headings', compute)


def book_heading(data, b):
    return ' · '.join(book_headings(data).get(b['id']) or (display_title(b['titulo']),))


def book_heading_html(data, b):
    """El H1 de la ficha: el título, y en pequeño lo que distingue a esta edición."""
    titulo, rasgo = book_headings(data).get(b['id']) or (display_title(b['titulo']), '')
    return esc(titulo) + ('<span class="bk-edicion"><span class="sr-only"> · </span>' + esc(rasgo) + '</span>' if rasgo else '')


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
HEAD_TAGS = 5           # etiquetas de la cabecera de la ficha: una línea en escritorio
CARD_TITLE_CHARS = 44   # dos líneas de la tarjeta (~22 caracteres por línea a 200 px)
# Tarjetas iguales (David, 23/12): la sinopsis llena el hueco hasta los precios y el CSS la corta en la última línea
# entera (7 líneas como mucho). El texto de origen tiene que sobrar en cualquier ancho: con 200/150 caracteres se
# quedaba una línea en blanco. La cabecera ya mide lo mismo con o sin «Novedad», así que el corte es el mismo.
# 27/12 (David, «no autoajustas la sinopsis»): con menos filas de formatos el hueco es mayor y el texto también.
CARD_SYNOPSIS = 320
CARD_SYNOPSIS_FILAS = {0: 640, 1: 600, 2: 540, 3: 440}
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
# Los mismos colores para los géneros con nombre de Amazon (24/12); los que coinciden en id ya están arriba.
GENRE_FAMILY.update({'romantica-y-erotica': 'romance', 'historica': 'historia', 'comic-y-manga': 'comic', 'infantil-y-juvenil': 'infantil',
                     **dict.fromkeys(('novela', 'contemporanea-y-literaria', 'accion-y-aventura', 'biografica-y-autoficcion', 'lgbtq'), 'narrativa'),
                     **dict.fromkeys(('ensayo-y-critica-literaria', 'ciencia-y-tecnologia', 'politica', 'sociedad', 'consulta', 'informatica',
                                      'idiomas-y-lengua', 'libros-de-texto', 'estudio-y-trabajo'), 'ensayo'),
                     **dict.fromkeys(('desarrollo-personal-y-autoayuda', 'bienestar-y-vida-sana', 'familia-y-relaciones', 'religion',
                                      'mente-cuerpo-y-espiritualidad', 'arte-y-fotografia', 'deportes', 'hogar-y-manualidades',
                                      'ocio-y-viajes'), 'bienestar')})


def genre_family(cats):
    """Familia de color del primer género con familia; '' si no hay ninguno (tarjeta neutra)."""
    for c in cats:
        if c.get('tipo', 'genero') == 'genero' and c['id'] in GENRE_FAMILY:
            return GENRE_FAMILY[c['id']]
    return ''


def genre_attr(cats):
    fam = genre_family(cats)
    return f' data-genero="{fam}"' if fam else ''


def tag_href(c):
    """Filtro del catálogo de una categoría; las de Amazon (amazon_genres) ya traen su enlace."""
    if c.get('href'):
        return esc(c['href'])
    return f'/recomendaciones/#{esc(c["tipo"])}={esc(c["id"])}'


def tags(cats, compact=False, limit=None):
    cats = public(cats)
    def group(items):
        # La época ya no es filtro del catálogo: se muestra como etiqueta sin enlace.
        return '<ul class="catalogue-tags' + (' catalogue-tags--compact' if compact else '') + '">' + ''.join(f'<li><span>{esc(c["nombre"])}</span></li>' if c['tipo'] == 'epoca' else f'<li><a href="{tag_href(c)}"{genre_attr([c]) if c["tipo"] == "genero" else ""}>{esc(c["nombre"])}</a></li>' for c in items) + '</ul>'
    if compact:
        # La edad ya la sugiere la portada: se queda en filtros y ficha, no en la tarjeta.
        cats = [c for c in cats if c['tipo'] != 'edad']
    if compact or limit:
        # Las más informativas primero; la tarjeta resume y la ficha tiene un hueco fijo.
        from reading_taxonomy import category_priority
        cats = sorted(cats, key=category_priority)[:CARD_TAGS if compact else limit]
    return group(cats)


ISO_DATE = re.compile(r'\b(\d{4})-(\d{2})-(\d{2})\b')
# «el idioma indicado es es.», «en idioma es bajo el ISBN…»: el texto copió el código del dato (25/12/2026, ~60 fichas).
IDIOMA_EN_CODIGO = re.compile(r'(\bidioma(?: de esta edición| indicado| registrado)?(?: es|,|:)?) es(?=[.,;]|$| (?:y|e|con|bajo|sin) )')


def human_dates(text):
    """«Publicación editorial: 2023-07-18» → «18 de julio de 2023»: la carga guardaba la fecha ISO en la descripción.
    Y «el idioma es es» → «el idioma es castellano»."""
    def long(m):
        year, month, day = (int(x) for x in m.groups())
        return f'{day} de {MONTHS_ES[month]} de {year}' if 1 <= month <= 12 and 1 <= day <= 31 else m.group(0)
    return IDIOMA_EN_CODIGO.sub(lambda m: m.group(1) + ' castellano', ISO_DATE.sub(long, text))


# Descripción base de la carga («X, de Y. Edición de Z en castellano, en tapa blanda…»). Repaso de lector 25/12/2026:
# repetía el título crudo de Amazon que el h1 ya limpia («Nacemos para florecer…: 1 (En órbita)», 10.802 fichas) y el
# sello con razón social o nombre largo que la ficha ya da limpio («Palmito Books, S.l.», «Editorial Kairós SA»,
# 2.018). Y la materia con preposición se leía «la incluye en para padres» / «en de 0 a 3 años» (8).
BASE_EDICION = re.compile(r'(?:^|(?<=\. ))Edición de (.+?)(?= en [a-záéíóúñ]+, en )')
BASE_MATERIA_PREPOSICION = re.compile(r'\bLa editorial la incluye en ((?:para|de) [^.]+)\.')


@functools.lru_cache(maxsize=1 << 16)
def base_description(text, titulo, editorial):
    if titulo:
        text = cita_limpia(text, [titulo])
    if editorial == reading_autopublicado.ROTULO:
        text = BASE_EDICION.sub('Edición autopublicada', text, count=1)
    elif editorial and (key := publisher_key(editorial)):
        text = BASE_EDICION.sub(lambda m: 'Edición de ' + (editorial if publisher_key(m[1]) == key else m[1]), text, count=1)
    return BASE_MATERIA_PREPOSICION.sub(lambda m: f'La editorial la incluye en su sección «{m[1]}».', text)


def synopsis(b):
    text = b.get('sinopsis_breve') or base_description(b['descripcion_breve'], b.get('titulo') or '', b.get('editorial') or '')
    return human_dates(strip_shouting(' '.join(decode_text_entities(text).split())))


def clip(text, limit):
    text = ' '.join(text.split())
    return text if len(text) <= limit else text[:limit].rsplit(' ', 1)[0].rstrip(' ,;:.') + '…'


def schema_synopsis(b):
    """Descripción del libro para el JSON-LD: la sinopsis, no la meta de la ficha (que describe la página)."""
    return clip(synopsis(b), 500)


def cita_limpia(text, titles):
    """Los modelos copian el título con la etiqueta de Amazon («(Campaña | Black Friday)», «(Novela histórica)»): al
    publicar se cita como en la tarjeta (display_title). El más largo primero: un título puede contener a otro."""
    for raw in sorted(set(titles) - {''}, key=len, reverse=True):
        shown = display_title(raw)
        if shown != raw:
            text = text.replace(raw, shown)
    return text


def own_summary(b):
    """«Para quién es» validado, en una línea para índices de texto (llms.txt)."""
    t = OWN_TEXTS.get(b['id'])
    block = next((x for x in t['bloques'] if x['modulo'] == 'para_quien'), None) if t else None
    return clip(cita_limpia(block['texto'], [b['titulo']]), 200) if block else ''


def synopsis_paragraphs(b):
    """Sinopsis entera para la ficha; el extracto breve si la fuente aún no se ha releído.
    Sin titulares en mayúsculas ni citas de prensa pegados al texto (ficha, tarjeta y meta)."""
    if b.get('sinopsis_tipo') != 'resumen_propio' and b.get('sinopsis_completa'):
        return [_clean_paragraph(p) for p in b['sinopsis_completa'].split('\n\n') if p.strip()]
    return [synopsis(b)]


@functools.lru_cache(maxsize=1 << 16)
def _clean_paragraph(text):
    """Un párrafo de sinopsis limpio. Función pura del texto: el mismo libro se pinta en el catálogo, su género, su
    sello, su autor y su ficha, y la limpieza (strip_shouting) era la mitad del coste de cada tarjeta (23/12: con la
    ficha de autor en book_card son unas 15.000 tarjetas más por build)."""
    return strip_shouting(' '.join(decode_text_entities(text).split()))


def cut(text, limit):
    """Corte en origen por palabra con «…». La sinopsis de la tarjeta sale más larga de lo que cabe y el CSS la corta
    en la última línea entera (tarjetas iguales, 23/12); el título sigue cortándose aquí."""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(' ', 1)[0].rstrip(' ,;:-–—') + '…'


def card_synopsis(b, limit=CARD_SYNOPSIS):
    """Primer tramo de la sinopsis completa, con margen para que llene el hueco de la tarjeta (lo corta el CSS)."""
    return cut(card_text(b), limit)


# Bloques de la ficha propia que resumen el libro, del más descriptivo al más general.
CARD_OWN_MODULES = ('temas_y_enfoque', 'contenido_y_uso', 'encaje_documentado', 'como_se_utiliza', 'para_quien',
                    'edad_y_sensibilidad', 'edad_y_formato', 'esta_edicion')


def card_text(b):
    """Texto de la tarjeta: la sinopsis editorial y, sin ella, el resumen validado de la ficha propia. Nunca la
    descripción base de la carga («X, de Y. Edición de Z en castellano, en tapa blanda. Consta de N páginas…»), que
    repite lo que la tarjeta ya enseña: era el texto del 80 % de las tarjetas (David, 21/12/2026)."""
    if not has_real_synopsis(b) and (t := OWN_TEXTS.get(b.get('id'))):
        blocks = {x.get('modulo'): x.get('texto') for x in t.get('bloques') or ()}
        text = next((blocks[m] for m in CARD_OWN_MODULES if isinstance(blocks.get(m), str) and blocks[m].strip()), '')
        if text:
            return ' '.join(cita_limpia(text, [b.get('titulo') or '']).split())
    return ' '.join(synopsis_paragraphs(b))


def card_title(b):
    """Título de la tarjeta en dos líneas: primero la versión sin serie ni subtítulo, y si aún no cabe, «…»."""
    titles = short_titles(display_title(b['titulo']))
    name = next((t for t in titles if len(t) <= CARD_TITLE_CHARS), titles[-1])
    return cut(name, CARD_TITLE_CHARS)


def accessible_name_with_visible(visible, label):
    """aria-label que contiene el texto visible del enlace (WCAG 2.5.3, axe label-content-name-mismatch).

    El título de la tarjeta sale abreviado («Los diarios de la boticaria (la novela…»): con el título completo como
    etiqueta, quien maneja por voz no podía decir lo que ve y el lector de pantalla leía otra cosa. Si el texto visible
    ya está en la etiqueta no se toca; si no, va delante y el título completo detrás."""
    return label if visible.strip().casefold() in label.casefold() else f'{visible.strip()}: {label}'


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


def has_real_synopsis(b):
    """La editorial dio sinopsis (breve o completa). Sin ella, `synopsis` cae en la descripción base de la carga
    («Edición de X en castellano, en tapa blanda. Consta de N páginas. La editorial la incluye en…»), que no describe el libro."""
    return bool(b.get('sinopsis_breve') or (b.get('sinopsis_tipo') != 'resumen_propio' and b.get('sinopsis_completa')))


def edition_meta(b):
    """Meta de una ficha sin sinopsis (79 % del catálogo el 11/12/2026): título, autoría y datos de la edición en un
    texto que cabe entero en 160 caracteres, sin «…», y con el ISBN, que busca quien tiene el libro delante y que hace
    única cada ficha. Solo hechos de la ficha. Cae en etapas: sin editorial, sin páginas, título más corto, autoría
    «y otros» y, al final, título recortado por palabra."""
    fmt = (b.get('formato_edicion') or '').replace('-', ' ')
    pages = etiqueta_paginas(b['numero_paginas']) if b.get('numero_paginas') else ''
    publisher = b.get('editorial') or ''
    isbn = f"ISBN {b['isbn13'].strip()}"
    authors = [', '.join(b['autores'])] + ([b['autores'][0] + ' y otros'] if len(b['autores']) > 1 else [])
    titles = short_titles(display_title(b['titulo']))
    text = ''
    for who in authors:
        for name in titles:
            for facts in ((fmt, pages, publisher), (fmt, pages), (fmt,), ()):
                text = f"{name}, de {who}: " + ', '.join(x for x in (*facts, isbn) if x) + '.'
                if len(text) <= 160:
                    return text
    who = authors[-1]
    room = 160 - len(f", de {who}: {isbn}.")
    return f"{clip_words(titles[-1], max(room, 20))}, de {who}: {isbn}."


def book_meta_description(data, b):
    """Descripción meta única: si otra ficha publicada comparte el texto editorial
    (sagas con la misma contracubierta) en lo que se ve de la meta, se antepone el título.

    Se compara la meta visible (visible_meta), no un prefijo fijo: el 07/12/2026 dos tomos de una saga diferían
    entre el corte en palabra y el carácter 157, salieron iguales y tumbaron la PR de datos entera (#1926)."""
    if not has_real_synopsis(b) and b.get('autores') and (b.get('isbn13') or '').strip():
        return edition_meta(b)
    books = published_books(data)
    key = cached(data, 'published_key', lambda: tuple(x['id'] for x in books))
    if _SHARED_META.get('key') != key:
        # Una sola limpieza por libro: hay más párrafos que huecos en la caché de `_clean_paragraph`.
        textos = [meta_synopsis(x) for x in books]
        vistas = [visible_meta(t) for t in textos]
        seen = {}
        for x, vista in zip(books, vistas, strict=True):
            seen.setdefault(vista, set()).add(x['id'])
        shared = {text for text, ids in seen.items() if len(ids) > 1}
        titled = Counter(visible_meta(x['titulo'] + ': ' + t) for x, t, vista in zip(books, textos, vistas, strict=True) if vista in shared)
        _SHARED_META.update(key=key, shared=shared, titled={text for text, n in titled.items() if n > 1})
    text = meta_synopsis(b)
    if visible_meta(text) not in _SHARED_META['shared']:
        return text
    titled = b['titulo'] + ': ' + text
    # Mismo título y misma contracubierta («Fuente Ovejuna» para ESO en dos ISBN, 26/12): la distingue su edición.
    return edition_meta(b) if visible_meta(titled) in _SHARED_META['titled'] and (b.get('isbn13') or '').strip() else titled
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
# En la ficha van como preguntas frecuentes, al final (David, 26/12). {t}: el título corto del libro.
MODULE_QUESTIONS = {
    'para_quien': '¿Para quién es {t}?',
    'edad_y_sensibilidad': '¿Qué contenido tiene y para qué edad?',
    'encaje_documentado': '¿Qué tipo de lectura propone?',
    'esta_edicion': '¿Qué distingue esta edición?',
    'temas_y_enfoque': '¿Qué temas trata {t}?',
    'contenido_y_uso': '¿Qué incluye y cómo está organizado?',
    'como_se_utiliza': '¿Cómo se juega con este libro?',
    'edad_y_formato': '¿Cómo es por dentro y para qué edad?',
    'que_formato_elegir': '¿Qué formato elegir?',
    'lecturas_afines': '¿Con qué otros libros compararlo?',
}


# «Qué formato elegir» (legado, ya no se pide desde #2811) afirma qué formatos existen el día en que se escribió:
# envejece por diseño (24/12: la ficha de LETIZIA decía que no había Kindle y lo había). El selector de formatos ya
# lo dice con datos del barrido, así que no se pinta en ninguna ficha, tampoco en el control D4; el JSON no se toca.
MODULOS_FUERA = frozenset({'que_formato_elegir'})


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
        blocks = []
        for x in t.get('bloques', []):
            if x.get('modulo') in MODULOS_FUERA:
                continue
            texto = publishable_prose(x.get('texto', ''))
            if texto is None:
                print(f"::warning::{path.name}: bloque {x['modulo']} retirado (marcado, nombres internos o tildes sin arreglo)", flush=True)
                continue
            # La comparación con otros libros no se toca: sus enlaces se casan con los títulos que nombra.
            if x['modulo'] != 'lecturas_afines' and not (texto := sin_puestos(texto)):
                continue
            blocks.append({**x, 'texto': texto})
        if blocks:
            texts[t['id']] = {**t, 'bloques': blocks}
    return texts


# D4, tarea 2 (23/12/2026, .ci/posicionamiento-d4-2026-12-23.md): en las obras del grupo de tratamiento de la fase
# vigente (seo_grupos.FASE), los bloques que reading_evidence.clasificar da por «suppress» (solo título, formato,
# páginas o metadatos; o «Qué formato elegir», que ya dice el selector) no se pintan. Se quitan de OWN_TEXTS, así que
# el mismo filtro vale para la ficha (y Pagefind, que la indexa), la metadescripción (y la descripción del WebPage en
# el JSON-LD), la tarjeta y llms.txt. data/reading-texts no se toca: con FASE = 0 las fichas vuelven a como estaban.
# El control (seo_grupos, cubos 0-19) y el resto no cambian.
RETIRADOS = {}  # id de ficha → [(módulo, motivo)] retirados en esta build


def retirar_sin_evidencia(texts, data, root, fase=None):
    """Quita de `texts` (id → textos de load_own_texts) los bloques suppress de las fichas del grupo tratamiento.

    Una ficha que se queda sin bloques sale de `texts`: sin «Antes de elegir este libro» ni la cabecera «Sinopsis de la
    editorial» que lo cierra, y con la meta de una ficha sin textos propios. Devuelve {id: [(módulo, motivo)]}."""
    fase = seo_grupos.FASE if fase is None else fase
    ediciones = seo_grupos.ediciones_de_obra(root)
    fichas = {b['id']: b for b in data['libros']}
    retirados = {}
    for bid in list(texts):
        ficha = fichas.get(bid)
        if ficha is None or seo_grupos.grupo_libro(bid, ediciones, fase) != 'tratamiento':
            continue
        quedan, fuera = [], []
        for x in texts[bid]['bloques']:
            estado, motivo = reading_evidence.clasificar(x, ficha)
            if estado == 'suppress':
                fuera.append((x['modulo'], motivo))
            else:
                quedan.append(x)
        if not fuera:
            continue
        retirados[bid] = fuera
        if quedan:
            texts[bid] = {**texts[bid], 'bloques': quedan}
        else:
            del texts[bid]
    vacias = sum(1 for bid in retirados if bid not in texts)
    print(f'[D4 fase {fase} %] {len(retirados)} fichas del grupo tratamiento sin {sum(map(len, retirados.values()))} '
          f'bloques suppress ({vacias} sin ningún bloque)', file=sys.stderr, flush=True)
    return retirados


WORKS_PATH = 'data/reading-works.json'
# Obras verificadas con más de una edición publicada: id de obra → (título, autores, [ediciones]). Lo rellena
# render_outputs con data/reading-works.json (scripts/reading-works.py, que actualiza la carga antes del builder).
WORK_EDITIONS = {}
WORK_OF = {}


def load_works(root, books):
    """Índices de obra para el JSON-LD: solo obras `verificada` con ≥2 ediciones publicadas hoy."""
    learn_collections(books)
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


def work_schema(b, anchor=None):
    """`exampleOfWork` para el Book de la edición, o {} si no pertenece a una obra publicada.

    La obra va anidada y no como nodo propio del @graph: la página sigue teniendo un único Book de primer nivel (la
    edición, que es lo que vende), y cada edición repite el mismo @id de obra, así que los buscadores las agrupan."""
    wid = WORK_OF.get(b['id'])
    if not wid:
        return {}
    title, authors, editions = WORK_EDITIONS[wid]
    return {'exampleOfWork': {'@type': 'Book', '@id': WORK_ID_PREFIX + wid, 'name': title,
                              'author': [{'@type': 'Person', 'name': a} for a in authors],
                              'workExample': [edition_example(e, anchor) for e in editions if e['id'] != b['id']]}}


# Comparador de ediciones (D4, tarea 7; diseño aprobado por David el 23/12/2026, tablero «Tarea 7»). Solo obras del
# registro verificado con 2+ ediciones publicadas (las mismas de `exampleOfWork`). Cada celda sale de un campo de la
# ficha; sin dato, «—»; una fila sin dato en ninguna columna no se pinta. El ISBN no se ve: va solo en el JSON-LD.
EDITION_COMPARE_SCROLL = 5  # desde aquí, desplazamiento lateral con la primera columna fija
EDITION_FAQ_ID = '#preguntas-ediciones'
BOOK_FORMATS_SCHEMA = {'tapa-dura': 'Hardcover', 'tapa-blanda': 'Paperback', 'bolsillo': 'Paperback', 'ebook': 'EBook', 'audiolibro': 'AudiobookFormat'}


def work_editions(b):
    """Ediciones publicables de la obra de `b` (2 o más), de la más reciente a la más antigua; [] si no hay obra."""
    wid = WORK_OF.get(b['id'])
    if not wid:
        return []
    return sorted(WORK_EDITIONS[wid][2], key=lambda e: (edition_date(e), e['id']), reverse=True)


def edition_date(e):
    """La fecha más precisa que consta («2024-03-01», «2024-03» o «2024»); '' si ninguna."""
    return str(e.get('fecha_publicacion') or e.get('fecha_publicacion_parcial') or e.get('anio_publicacion') or '')


PAPERBACKS = ('tapa-blanda', 'bolsillo')


def edition_price(e, anchor):
    """Oferta vigente del formato de la propia edición (no la de otro formato que agrupe la ficha), o None."""
    own = e.get('formato_edicion')
    found = next((o for o in purchase_formats(e) if o.get('formato') == own and o.get('precio_centimos')
                  and offer_is_current(o, anchor)), None)
    if found or own not in PAPERBACKS:
        return found
    # La editorial llama «tapa blanda» a lo que Amazon vende como «bolsillo» (más de 500 libros el 28/12): es el mismo
    # ejemplar, y la tabla decía «Precio —» debajo de un botón con su precio. Vale el del botón si es rústica y es este
    # mismo ISBN: en 17 libros el botón lleva a otra edición, y su precio no es el de esta.
    offer = main_offer(e, anchor)
    return offer if offer and offer['formato'] in PAPERBACKS and own_isbn(e, offer['url']) else None


def edition_format(e):
    """«Tapa dura», «Libro de bolsillo»…: la primera parte de `edicion`, la misma fila «Edición» de la ficha."""
    return (e.get('edicion') or '').split(' · ')[0].strip()


def formato_corto(e):
    """«Tapa dura sin sobrecubierta (cartoné)» → «Tapa dura»: en la tarjeta, el formato largo se comía la editorial."""
    return edition_format(e).split(' (')[0].split(' sin ')[0]


def edition_subtitle(e, editions):
    """Lo que el título de la edición añade al título común de la obra: «Cumbres borrascosas (edición especial
    conmemorativa)» → «Edición especial conmemorativa». '' si no añade nada."""
    titles = [x['titulo'].strip() for x in editions]
    common = os.path.commonprefix([t.casefold() for t in titles])
    # Prefijo cortado en una palabra: se retrocede al último separador si algún título sigue con una letra.
    while common and any(len(t) > len(common) and t[len(common)].isalnum() and common[-1].isalnum() for t in titles):
        common = common[:-1]
    common = common.rstrip(' .:,;-–—([')
    if len(common) < 3:
        return ''
    rest = e['titulo'].strip()[len(common):]
    parts = [re.sub(r'\s+', ' ', p).strip(' .:,;-–—') for p in re.split(r'[()\[\]]', rest)]
    # Un número suelto es el del tomo («… ilustrada por Jonny Duddle] 2)»), y el título de Amazon repite a veces la coletilla.
    parts = {p.casefold(): p for p in reversed(parts) if p and not (p.isdigit() and len(p) < 4)}
    text = ' · '.join(reversed(parts.values()))
    return (text[:1].upper() + text[1:])[:90]


def edition_extras(e):
    """Extras con fuente (otros papeles de la ficha de Amazon: ilustración, prólogo…); '' si no consta ninguno."""
    return '; '.join(x['papel'][:1].upper() + x['papel'][1:] + ': ' + x['nombre'] for x in e.get('otros_papeles') or [])


def sello_real(b):
    """La editorial del libro, o '' si es autopublicado: «Autopublicado» se lee en la ficha, pero no es una empresa que
    contar, enlazar ni declarar a los buscadores."""
    return '' if b.get('editorial') == reading_autopublicado.ROTULO else b.get('editorial') or ''


def edition_label(e, with_format=True):
    """Cómo se nombra una edición en las respuestas: «la de Penguin Clásicos (tapa dura, 2021)»."""
    detail = ', '.join(x for x in (with_format and edition_format(e).lower(), edition_date(e)[:4]) if x)
    return ('la autopublicada' if e.get('editorial') and not sello_real(e) else 'la de ' + (sello_real(e) or 'otra editorial')) + (f' ({detail})' if detail else '')


def unique_extreme(values, pick):
    """Índice del único valor máximo/mínimo (`pick`) entre los que constan, con al menos dos datos; None si empata."""
    known = [(v, i) for i, v in enumerate(values) if v is not None]
    if len(known) < 2:
        return None
    best = pick(v for v, _ in known)
    winners = [i for v, i in known if v == best]
    return winners[0] if len(winners) == 1 else None


def edition_badges(editions, prices):
    """Insignia por columna: Novedad (la más reciente), La más económica (menor precio con dato) y Para regalar (tapa
    dura especial o conmemorativa). Sin dato o con empate, sin insignia."""
    out = [[] for _ in editions]
    for i, e in enumerate(editions):
        if e.get('formato_edicion') == 'tapa-dura' and (EDITION_BADGE.search(e['titulo']) or EDITION_BADGE.search(e.get('edicion') or '')):
            out[i].append('Para regalar')
    dates = [edition_date(e) or None for e in editions]
    newest = unique_extreme(dates, max)
    # «2024» frente a «2024-05»: no se sabe cuál es más reciente.
    if newest is not None and not any(d and j != newest and dates[newest].startswith(d) for j, d in enumerate(dates)):
        out[newest].insert(0, 'Novedad')
    cheapest = unique_extreme([o['precio_centimos'] if o else None for o in prices], min)
    if cheapest is not None:
        out[cheapest].append('La más económica')
    return out


def edition_differences(editions):
    """«Qué la distingue»: solo diferencias comprobadas entre las ediciones (formato único, más o menos páginas, marca
    de edición en el título, traducción o extras que no tienen las demás). '' en la columna que no difiere en nada."""
    formats = [edition_format(e) or None for e in editions]
    pages = [e.get('numero_paginas') or None for e in editions]
    most, least = unique_extreme(pages, max), unique_extreme(pages, min)
    translators = [tuple(e.get('traductores') or ()) for e in editions]
    out = []
    for i, e in enumerate(editions):
        said = []
        mark = EDITION_BADGE.search(e['titulo'])
        if mark and sum(1 for x in editions if EDITION_BADGE.search(x['titulo'])) < len(editions):
            said.append('Edición ' + mark.group(1).lower())
        if formats[i] and len({f for f in formats if f}) > 1 and formats.count(formats[i]) == 1:
            said.append('La única en ' + formats[i].lower())
        if i == most:
            said.append('La de más páginas')
        elif i == least:
            said.append('La de menos páginas')
        if translators[i] and sum(1 for t in translators if t) > 1 and translators.count(translators[i]) == 1:
            said.append('Traducción distinta')
        if e.get('otros_papeles') and sum(1 for x in editions if x.get('otros_papeles')) < len(editions):
            said.append('Con extras que no traen las demás')
        out.append('; '.join(said))
    return out


def edition_faq(editions, prices):
    """[(pregunta, respuesta)] de «Preguntas sobre las ediciones», generadas de los datos; la que no tiene dato no sale."""
    faq = []
    priced = sorted(((o['precio_centimos'], e, o) for e, o in zip(editions, prices) if o), key=lambda x: x[0])
    if unique_extreme([o['precio_centimos'] if o else None for o in prices], min) is not None:
        cents, e, o = priced[0]
        rest = '; '.join(f'{edition_label(x)}, {money(c)}' for c, x, _ in priced[1:])
        faq.append(('¿Qué edición es más barata?',
                    f'La más económica es {edition_label(e)}: {money(cents)} en Amazon (precio comprobado el {fecha_es(o["fecha_verificacion"])}). '
                    f'Las demás con precio: {rest}.'))
    hard = [e for e in editions if e.get('formato_edicion') == 'tapa-dura']
    if hard:
        names = [edition_label(e, with_format=False) for e in hard]
        joined = names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' y ' + names[-1]
        faq.append(('¿Cuál tiene tapa dura?', ('Tiene tapa dura ' if len(hard) == 1 else 'Tienen tapa dura ') + joined + '.'))
    translated = [e for e in editions if e.get('traductores')]
    if translated:
        faq.append(('¿Quién traduce cada edición?', ' '.join(
            f"{(lbl := edition_label(e))[:1].upper() + lbl[1:]}: traducción de {', '.join(e['traductores'])}." for e in translated)))
    return faq


def edition_example(e, anchor=None):
    """Nodo `workExample` de una edición para el Book de la obra: identificadores y datos de la edición con su oferta.
    Sin `name`: el @id ya la nombra, y repetir el título haría chocar la obra con la edición que se llama igual
    (scripts/check-canonical-entity-ids.py)."""
    anchor = anchor or (HOY or site_clock.site_today().isoformat())
    node = {'@type': 'Book', '@id': SITE + url(e) + '#book', 'url': SITE + url(e)}
    if e.get('isbn13'):
        node['isbn'] = e['isbn13']
    if e.get('formato_edicion') in BOOK_FORMATS_SCHEMA:
        node['bookFormat'] = 'https://schema.org/' + BOOK_FORMATS_SCHEMA[e['formato_edicion']]
    if e.get('numero_paginas'):
        node['numberOfPages'] = e['numero_paginas']
    d = e.get('fecha_publicacion') or e.get('fecha_publicacion_parcial')
    if d and d <= (e.get('fecha_actualizacion') or d):
        node['datePublished'] = d
    if sello_real(e):
        node['publisher'] = {'@type': 'Organization', 'name': e['editorial']}
    if e.get('idioma'):
        node['inLanguage'] = e['idioma']
    if e.get('traductores'):
        node['translator'] = [{'@type': 'Person', 'name': n} for n in e['traductores']]
    o = edition_offer(e, anchor)
    if o:
        node['offers'] = {'@type': 'Offer', 'price': f"{o['precio_centimos'] / 100:.2f}", 'priceCurrency': 'EUR',
                          **availability_schema(o, e, anchor), 'url': amazon_es(o['url'])}
    return node


# Formato de la caja de compra -> bookFormat de schema.org (el bolsillo es una tapa blanda; schema.org no lo distingue).
PURCHASE_FORMAT_SCHEMA = BOOK_FORMATS_SCHEMA


def availability_schema(o, b, anchor):
    """`availability` de la oferta: la que dio Amazon al leer ese precio, o nada. No se deduce de la fecha de salida:
    un libro publicado puede estar agotado (02/01). Una preventa leída antes de salir el libro ya no dice nada."""
    estado = o.get('disponibilidad')
    if not estado or (estado == 'PreOrder' and (b.get('fecha_publicacion') or '9999') <= anchor):
        return {}
    return {'availability': 'https://schema.org/' + estado}


def same_edition(b, o):
    """¿La oferta es de la edición de esta ficha? Su mismo ISBN o, si Amazon le da un código propio, su mismo formato.
    Un ASIN que es otro ISBN-10 es otro libro impreso, y si otra opción ya lleva este ISBN, la edición es esa."""
    if own_isbn(b, o['url']):
        return True
    if any(own_isbn(b, x['url']) for x in b.get('formatos_compra') or () if x.get('url')):
        return False
    return o.get('formato') == b.get('formato_edicion') and not re.fullmatch(r'\d{9}[\dX]', amazon_asin(o['url']) or '')


def edition_offer(b, anchor):
    """Oferta vigente de esta misma edición para los datos estructurados, o None. El botón puede llevar a otro formato
    que sí se vende; declarar ese precio bajo este ISBN es falso (02/01: unas 650 fichas, tapas con precio de Kindle)."""
    vigentes = [o for o in purchase_formats(b) if o.get('precio_centimos') and offer_is_current(o, anchor) and same_edition(b, o)]
    return next((o for o in vigentes if own_isbn(b, o['url'])), vigentes[0] if vigentes else None)


def offer_schema(o, b, anchor):
    """Offer de un formato de compra, o None si su precio no es fiable y reciente.

    Mismo criterio que el botón «Ver en Amazon · precio» (main_offer): precio de la API comprobado hace como mucho
    OFFER_MAX_DAYS días respecto a la fecha de los datos. Además exige el enlace de afiliado (tag=): la oferta lleva al
    mismo sitio que la casilla del formato. Guías de Google (Book, merchant listing): price + priceCurrency obligatorios;
    availability y url, recomendados."""
    link = amazon_es(o.get('url') or '')
    if not (o.get('precio_centimos') and offer_is_current(o, anchor) and 'tag=' in link):
        return None
    return {'@type': 'Offer', 'price': f"{o['precio_centimos'] / 100:.2f}", 'priceCurrency': 'EUR',
            **availability_schema(o, b, anchor), 'url': link}


def format_examples(b, anchor):
    """`workExample` del Book de la ficha: un Book por formato de la caja «Formatos y precios en Amazon» (H-119).

    Cada nodo lleva su bookFormat, el ISBN solo en el formato de la propia edición (los de otros formatos no constan) y
    un Offer solo con precio fiable y reciente (offer_schema). Sin @id ni name: no son entidades con página propia y
    un name repetido chocaría con el Book de la ficha (scripts/check-canonical-entity-ids.py). Con un solo formato no
    se añade: repetiría el bookFormat y el offers que ya lleva el Book."""
    own = b.get('formato_edicion')
    nodes, seen = [], set()
    for o in purchase_formats(b):
        f = o.get('formato')
        if f not in PURCHASE_FORMAT_SCHEMA or f in seen:
            continue
        seen.add(f)
        node = {'@type': 'Book', 'bookFormat': 'https://schema.org/' + PURCHASE_FORMAT_SCHEMA[f]}
        if f == own and b.get('isbn13') and same_edition(b, o):
            node['isbn'] = b['isbn13']
        if offer := offer_schema(o, b, anchor):
            node['offers'] = offer
        nodes.append(node)
    return {'workExample': nodes} if len(nodes) >= 2 else {}


def saga_schema(b, saga, canonical, coleccion=False, numero=None):
    """isPartOf (BookSeries) y position del Book (H-120): la saga del texto propio del autor y, si no, la de Amazon.

    La posición es el número real en la saga (`numero`, de `numero_en_saga`) o el de la serie de Amazon, nunca el puesto
    en una lista; sin número no se inventa."""
    if saga:
        return {'isPartOf': {'@type': 'BookSeries', '@id': canonical + '#saga', 'name': saga['nombre']},
                **({'position': numero} if numero else {})}
    if b.get('saga_amazon') and not coleccion:  # «Andanzas» no es una BookSeries
        return {'isPartOf': {'@type': 'BookSeries', '@id': canonical + '#saga', 'name': amazon_saga_name(b)},
                **({'position': b['saga_amazon']['numero']} if b['saga_amazon'].get('numero') else {})}
    return {}


def saga_order_schema(b, saga, canonical):
    """[ItemList #orden-saga] de la ficha: los títulos conocidos de la saga con su número real. Sin el número de todos no se
    publica orden; y no se dice cuántos libros tiene la saga, porque la lista puede no traerlos todos."""
    numeros = saga_numeros(saga) if saga else []
    if not numeros or None in numeros:
        return []
    mio = saga_position(saga, b['titulo'])
    return [{'@type': 'ItemList', '@id': canonical + '#orden-saga', 'name': 'Orden de lectura de ' + saga['nombre'],
             'itemListElement': [{'@type': 'ListItem', 'position': n, 'name': x,
                                  'item': {'@id': canonical + '#book'} if i == mio else {'@type': 'Book', 'name': x}}
                                 for i, (n, x) in enumerate(zip(numeros, saga['libros']))]}]


def edition_compare(b, anchor):
    """(tabla «Compara las ediciones», «Preguntas sobre las ediciones», FAQPage o None). Vacío con menos de 2 ediciones."""
    editions = work_editions(b)
    if len(editions) < 2:
        return '', '', None
    prices = [edition_price(e, anchor) for e in editions]
    badges = edition_badges(editions, prices)
    heads = []
    for e, marks in zip(editions, badges):
        cover = image(e, True, '72px', 'catalogue-editions__cover', '')
        cover = cover if e['id'] == b['id'] else f'<a href="{url(e)}" tabindex="-1" aria-hidden="true">{cover}</a>'
        name = esc(e.get('editorial') or edition_format(e) or 'Edición')
        name = f'<span aria-current="page">{name}</span>' if e['id'] == b['id'] else f'<a href="{url(e)}">{name}</a>'
        sub = edition_subtitle(e, editions)
        heads.append('<th scope="col">' + cover + f'<span class="catalogue-editions__name">{name}</span>'
                     + (f'<span class="catalogue-editions__sub">{esc(sub)}</span>' if sub else '')
                     + ''.join(f'<span class="catalogue-editions__badge">{esc(x)}</span>' for x in marks) + '</th>')
    rows = [('Formato', [edition_format(e) for e in editions]),
            ('Páginas', [etiqueta_paginas(e['numero_paginas']) if e.get('numero_paginas') else '' for e in editions]),
            ('Precio', [money(o['precio_centimos']) if o else '' for o in prices]),
            ('Traducción', [', '.join(e.get('traductores') or []) for e in editions]),
            ('Extras', [edition_extras(e) for e in editions]),
            ('Publicada', [publication_date_label(e) for e in editions]),
            ('Qué la distingue', edition_differences(editions))]
    body = ''.join(f'<tr><th scope="row">{label}</th>' + ''.join(f'<td>{esc(v) if v else "—"}</td>' for v in values) + '</tr>'
                   for label, values in rows if any(values))
    buttons = []
    for e in editions:
        href = amazon_destination(e)
        buttons.append(f'<td><a class="catalogue-buy-link catalogue-editions__buy" href="{esc(href)}" target="_blank" rel="sponsored nofollow noopener noreferrer" '
                       f'aria-label="Ver en Amazon: {esc(e.get("editorial") or display_title(e["titulo"]))}, {esc(edition_format(e).lower())} (otra pestaña)">Ver en Amazon</a></td>'
                       if href else '<td>—</td>')
    body += '<tr><th scope="row"><span class="sr-only">Comprar</span></th>' + ''.join(buttons) + '</tr>'
    many = ' data-editions-scroll' if len(editions) >= EDITION_COMPARE_SCROLL else ''
    table = ('<section class="catalogue-editions" aria-labelledby="compara-ediciones"><h2 id="compara-ediciones">Compara las ediciones</h2>'
             f'<div class="catalogue-editions__scroll" role="region" aria-labelledby="compara-ediciones" tabindex="0">'
             f'<table class="catalogue-editions__table" data-editions="{len(editions)}"{many}>'
             '<thead><tr><td></td>' + ''.join(heads) + '</tr></thead><tbody>' + body + '</tbody></table></div></section>')
    faq = edition_faq(editions, prices)
    if not faq:
        return table, '', None
    faq_html = ''.join(detail_question(q, '<p>' + esc(a) + '</p>', 'catalogue-editions-faq') for q, a in faq)
    return table, faq_html, faq


def edition_faq_schema(canonical, faq):
    """FAQPage con las mismas preguntas y respuestas que «Preguntas sobre las ediciones» (excepción acotada a la
    retirada A.7: solo este nodo y solo en fichas de libro; scripts/check-recomendaciones-no-faqpage.py)."""
    return {'@type': 'FAQPage', '@id': canonical + EDITION_FAQ_ID,
            'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faq]}


AUTHOR_TEXTS_DIR = 'data/reading-author-texts'
AUTHOR_TEXTS = {}
AUTHOR_TEXT_KEYS = ('intro', 'biografia', 'por_donde_empezar', 'obras', 'faq', 'fuentes')


def autores_guardados(root):
    try:
        return json.loads((root / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']
    except (OSError, ValueError, KeyError):
        return []


def author_qids(root):
    """{slug: QID} de los autores casados con Wikidata y comprobados (data/reading-authors.json)."""
    return {a['slug']: a['wikidata'] for a in autores_guardados(root) if a.get('wikidata')}


def sin_wikidata_ajena(fuentes, qid):
    """Fuentes sin las fichas de Wikidata que no son la comprobada de ese autor. La IA cita a veces la de un homónimo
    y nadie la verifica: salía como fuente y como identidad (`sameAs`) de la persona (24/12/2026, 12 autores)."""
    return [f for f in fuentes if not re.search(r'(?:^|\.)wikidata\.org$', urlparse(f['url']).hostname or '')  # también m.
            or (qid and re.search('/' + qid + r'(?:[/?#]|$)', f['url']))]


# «Edición limitada (a precio especial)» al final es la edición de ese día, no la obra; a veces llega cortado («a precio espe»).
EDICION_LIMITADA_FINAL = re.compile(r'(?<=[\w?!])[\s:.,·–-]+\(?edici[oó]n limitada(?: a precio espe\w*)?\)?\s*$', re.I)


def titulo_de_obra(titulo):
    """El título de la obra sin la etiqueta de la tienda, la campaña ni la edición limitada."""
    if not isinstance(titulo, str):
        return titulo
    return EDICION_LIMITADA_FINAL.sub('', sin_campana_en_titulo(sin_etiqueta_de_edicion(titulo)))


def obras_sin_etiqueta(nodo, clave=''):
    """El texto con los títulos de obra sin la etiqueta de la tienda: la IA los copió del catálogo cuando la llevaba y
    «Por dónde empezar» decía «Arrugas [Español]» (02/01/2027, 12 autores) o «Aquitania: Edición limitada a precio
    especial» (unas 70 obras). Las fuentes conservan el suyo: no son obras."""
    if isinstance(nodo, dict):
        return {k: v if k == 'fuentes' else obras_sin_etiqueta(v, k) for k, v in nodo.items()}
    if isinstance(nodo, list):
        return [obras_sin_etiqueta(v, clave) for v in nodo]
    return titulo_de_obra(nodo) if clave in ('titulo', 'libros') else nodo


def load_author_texts(root):
    """Fichas de autor validadas por scripts/reading-author-texts.py, una por slug. Un fichero roto se ignora con aviso
    y la ficha sigue con los datos de Wikidata y del catálogo."""
    texts, qids, nombres = {}, author_qids(root), {a['slug']: a.get('nombre') for a in autores_guardados(root)}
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
        t = obras_sin_etiqueta(t)
        t['fuentes'] = texto_fuentes.fuentes_utiles(sin_wikidata_ajena(t['fuentes'], qids.get(t['slug'])), nombres.get(t['slug']))
        if not t['fuentes']:
            print(f'::warning::{path.name}: texto de autor ignorado (ninguna fuente habla de él)', flush=True)
            continue
        t.update({k: texto_fuentes.sin_ausencias(t[k]) for k in ('intro', 'biografia')})
        t = None if copy_tildes.unaccented_prose(t['intro'] + ' ' + t['biografia']) else repair_text_record(t, titles=tuple(record_titles(t)))
        if t is None:
            print(f'::warning::{path.name}: texto de autor ignorado (marcado, nombres internos o tildes sin arreglo)', flush=True)
            continue
        texts[t['slug']] = t
    return texts


# Campos de las fichas de autor y de sello que son prosa propia (los títulos y URL se publican como vienen). El nombre
# entra desde el 26/12: una línea «INGLES» dejó en rojo los índices de main (run 51968988277).
PROSE_KEYS = ('intro', 'biografia', 'historia', 'motivo', 'descripcion', 'pregunta', 'respuesta', 'nombre',
              'argumento', 'orden_lectura', 'para_quien', 'texto')


def publishable_prose(text, titles=()):
    """Prosa propia sin marcado ni nombres internos y con sus tildes; None si ese texto no se puede publicar."""
    text = copy_tildes.clean_generated(text)
    return None if text is None else copy_tildes.repair_prose(human_dates(text), titles)


def record_titles(node, key=''):
    """Valores de los campos `titulo*`: los mismos que check-copy-tildes exime en las fichas de autor."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from record_titles(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from record_titles(v, key)
    elif isinstance(node, str) and key.startswith('titulo'):
        yield node


def repair_text_record(node, titles=(), key='', prose=PROSE_KEYS):
    """El mismo registro limpio (prosa y también títulos, nombres y URL), o None si algo no puede publicarse."""
    if isinstance(node, str):
        return publishable_prose(node, titles) if key in prose else copy_tildes.clean_generated(node)
    if isinstance(node, dict):
        out = {k: repair_text_record(v, titles, k, prose) for k, v in node.items()}
        return None if any(out[k] is None and node[k] is not None for k in out) else out
    if isinstance(node, list):
        out = [repair_text_record(v, titles, key, prose) for v in node]
        return None if any(o is None and v is not None for o, v in zip(out, node)) else out
    return node


# Lo que pinta la página «del libro a la pantalla». El título de una fuente también: la página no lo exime y la fuente es
# la misma Wikipedia que se cita en español («Captain Tsubasa - Wikipedia en ingles», run 52343182256).
SCREEN_PROSE_KEYS = PROSE_KEYS + ('diferencias', 'leer_o_ver', 'musica', 'texto', 'titulo')


def record_strings(node):
    if isinstance(node, dict):
        for v in node.values():
            yield from record_strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from record_strings(v)
    elif isinstance(node, str):
        yield node


def publishable_screen_text(t, name=''):
    """El texto propio de una obra con sus tildes, o None: como los de autor y sello, uno escrito entero sin tildes se vuelve
    a pedir, no se repara. 28/12: #3357 publicó 463 y «Check content indexes» se quedó en rojo con 13 de sus páginas."""
    prose = ' '.join([t['intro'], t['diferencias'], t['leer_o_ver'], t.get('musica') or '', *(p['texto'] for p in t['piezas']),
                      *(q['pregunta'] + ' ' + q['respuesta'] for q in t['faq'])])
    # El nombre de un personaje («Frances») no se «repara»: el comprobador lo reconoce igual (copy_tildes.names_in).
    names = tuple(w.capitalize() for w in copy_tildes.names_in(list(record_strings(t))))
    out = None if copy_tildes.unaccented_prose(prose) else repair_text_record(t, titles=names, prose=SCREEN_PROSE_KEYS)
    if out is None:
        print(f'::warning::{name or t["slug"]}: texto de película ignorado (marcado, nombres internos o tildes sin arreglo)', flush=True)
    return out


PUBLISHER_TEXTS_DIR = 'data/reading-publisher-texts'
PUBLISHER_TEXTS = {}
PUBLISHER_TEXT_KEYS = ('intro', 'historia', 'faq', 'fuentes')
# Campos que pinta cada entrada anidada: una entrada incompleta («faq»: [{}]) rompía la construcción con KeyError.
PUBLISHER_NESTED_KEYS = {'colecciones': ('nombre', 'descripcion'), 'faq': ('pregunta', 'respuesta'), 'fuentes': ('titulo', 'url')}


def _entradas_completas(t):
    return all(isinstance(t.get(k, []), list)
               and all(isinstance(x, dict) and all(isinstance(x.get(c), str) and x[c].strip() for c in campos) for x in t.get(k, []))
               for k, campos in PUBLISHER_NESTED_KEYS.items())


def a_https(url):
    """El enlace que sale de una web leída se publica en https: un «http://» en la página es contenido mixto y tumba
    check-public-html-safety (02/01: Rayo Verde citaba http://www.rayoverde.es/contacto/ y main quedó en rojo)."""
    return re.sub(r'^http://', 'https://', url.strip(), flags=re.I) if isinstance(url, str) else url


def _envio_valido(x):
    if isinstance(x, dict) and 'url' in x:
        x['url'] = a_https(x['url'])
    return isinstance(x, dict) and isinstance(x.get('texto'), str) and bool(x['texto'].strip()) \
        and bool(re.fullmatch(r'https://[^\s<>"]+', str(x.get('url') or '')))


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
        if ok and not _envio_valido(t.get('manuscritos')):
            t.pop('manuscritos', None)
        if not ok:
            print(f'::warning::{path.name}: texto de editorial ignorado (slug distinto, incompleto o con fuentes no https)', flush=True)
            continue
        # Como en los autores: el Wikidata que no es el comprobado de la editorial no es fuente ni identidad (30/12).
        qid = wikidata_url(t['slug'], root).rsplit('/', 1)[-1]
        t['fuentes'] = texto_fuentes.fuentes_utiles(sin_wikidata_ajena(t['fuentes'], qid), t['slug'].replace('-', ' '))
        if not t['fuentes']:
            print(f'::warning::{path.name}: texto de editorial ignorado (ninguna fuente habla de ella)', flush=True)
            continue
        t.update({k: texto_fuentes.sin_ausencias(t[k]) for k in ('intro', 'historia')})
        t = None if copy_tildes.unaccented_prose(t['intro'] + ' ' + t['historia']) else repair_text_record(t)
        if t is None:
            print(f'::warning::{path.name}: texto de editorial ignorado (marcado, nombres internos o tildes sin arreglo)', flush=True)
            continue
        # El título de la página citada sale tal cual en «Fuentes»: «historias para el corazon» dejó main en rojo (27/12).
        for f in t['fuentes']:
            f['titulo'] = publishable_prose(f['titulo'], ()) or urlparse(f['url']).netloc.removeprefix('www.')
        texts[t['slug']] = t
    return texts


SAGA_TEXTS_DIR = 'data/reading-saga-texts'
SAGA_TEXTS = {}
SAGA_TEXT_KEYS = ('intro', 'argumento', 'orden_lectura', 'para_quien')
SAGA_ORDEN_VISIBLES = 12  # con más entregas, el resto se pliega: un manga de cien tomos era una página interminable


def load_saga_texts(root):
    """Textos de saga validados por scripts/reading-saga-texts.py, uno por slug. Un fichero roto se ignora con aviso y la
    página sigue con los datos del catálogo."""
    texts = {}
    for path in sorted((root / SAGA_TEXTS_DIR).glob('*.json')):
        try:
            t = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            t = None
        ok = isinstance(t, dict) and t.get('slug') == path.stem and t.get('identificado') is True \
            and all(isinstance(t.get(k), str) and t[k].strip() for k in SAGA_TEXT_KEYS) and t.get('fuentes') and _entradas_completas(t) \
            and all(isinstance(x, dict) and isinstance(x.get('id'), str) and isinstance(x.get('texto'), str) for x in t.get('entregas', [])) \
            and all(re.fullmatch(r'https://[^\s<>"]+', x['url']) for x in t['fuentes'])
        if ok:
            t.update({k: texto_fuentes.sin_ausencias(t[k]) for k in SAGA_TEXT_KEYS})
            prosa = ' '.join([t[k] for k in SAGA_TEXT_KEYS] + [x['texto'] for x in t.get('entregas', [])])
            t = None if copy_tildes.unaccented_prose(prosa) else repair_text_record(t)
        if not ok or t is None:
            print(f'::warning::{path.name}: texto de saga ignorado (slug distinto, incompleto, marcado o tildes sin arreglo)', flush=True)
            continue
        for f in t['fuentes']:
            f['titulo'] = publishable_prose(f['titulo'], ()) or urlparse(f['url']).netloc.removeprefix('www.')
        texts[t['slug']] = t
    return texts


def saga_claves(saga):
    """Una clave por entrega, sacada del título: el texto sigue en su libro aunque cambie la edición elegida o el número."""
    usadas, claves = Counter(), []
    for x in saga['entregas']:
        clave = slugify(edition_key(x['libro']['titulo'])) or 'libro'
        usadas[clave] += 1
        claves.append(clave if usadas[clave] == 1 else f'{clave}-{usadas[clave]}')
    return claves


def publisher_text_parts(p, t):
    """Historia y colecciones del texto propio de un sello, como (ancla, rótulo, cuerpo), y sus preguntas en HTML."""
    name = esc(p['nombre'])
    parts = {'historia': ('publisher-history', 'Historia de ' + name, ''.join('<p>' + esc(x.strip()) + '</p>' for x in t['historia'].split('\n\n') if x.strip()))}
    if t.get('colecciones'):
        parts['colecciones'] = ('publisher-collections', 'Colecciones de ' + name,
                                motivos((None, '<strong>' + esc(x['nombre']) + '</strong>', x['descripcion']) for x in t['colecciones']))
    if envio := t.get('manuscritos'):
        leida = (t.get('web_leida') or {}).get('fecha')
        parts['manuscritos'] = ('publisher-manuscripts', 'Enviar un manuscrito a ' + name, '<p>' + esc(envio['texto']) + '</p><p>'
                                + fuente_enlazada(envio['url'], 'Instrucciones en la web de la editorial')
                                + (' <span class="catalogue-source">Comprobado ' + esc(_on_date(life_date_label(leida))) + '.</span>' if leida else '') + '</p>')
    parts['faq'] = ''.join(detail_question(x['pregunta'], '<p>' + esc(x['respuesta']) + '</p>') for x in t['faq'])
    return parts


def detail_question(question, body, cls='', ident=''):
    """Una pregunta plegada de la ficha; el texto va siempre en el HTML. `ident`: su ancla, si algo enlaza a ella."""
    return '<details' + (f' id="{ident}"' if ident else '') + ' class="catalogue-details' + (' ' + cls if cls else '') + '"><summary>' + esc(question) + '</summary>' + body + '</details>'


def own_block_html(x, live, own_title=''):
    """Un módulo; las comparaciones enlazan cada título a su ficha y desaparecen si un afín ya no está publicado.

    Las posiciones se resuelven sobre el texto ORIGINAL, no sobre el texto ya etiquetado: un reemplazo en cadena
    (text.replace tras otro text.replace) anidaba un <a> dentro de otro cuando un título era substring de otro
    (p. ej. «Japón 2027-2028» dentro de «Explora Japón 2027-2028 (Guías Explora Lonely Planet)»), lo que test-dom-integrity.py
    rechaza como anidamiento interactivo inválido.
    """
    if any(i not in live for i in x.get('enlaces', [])):
        return ''
    text = esc(cita_limpia(x['texto'], [own_title, *(live[i]['titulo'] for i in x.get('enlaces', []))]))
    spans = []  # (inicio, fin, i) resueltos sobre el texto original, sin solaparse entre sí
    for i in x.get('enlaces', []):
        title = esc(display_title(live[i]['titulo']))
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
    return detail_question(MODULE_QUESTIONS[x['modulo']].format(t=own_title), '<p>' + ''.join(out) + '</p>')


def own_text_section(b, data=None):
    """Nuestro texto como preguntas («¿Para quién es…?»): solo aparece si el libro tiene módulos validados."""
    t = OWN_TEXTS.get(b['id'])
    if not t:
        return ''
    live = cached(data, 'published_by_id', lambda: {x['id']: x for x in published_books(data)}) if data else {}
    blocks = ''.join(own_block_html(x, live, faq_title(b)) for x in t['bloques'])
    return '<div class="catalogue-own-text">' + blocks + '</div>' if blocks else ''


def clamped(ident, lines, paragraphs, body, attrs=''):
    """Texto largo recortado a `lines` líneas con «Leer más», sin JavaScript (casilla y CSS): el texto entero va en el HTML.
    `paragraphs` decide si sobra: con menos texto no hay botón. ~78 caracteres por línea en escritorio."""
    if sum(math.ceil(len(p) / 78) + .5 for p in paragraphs) <= lines + 2:
        return f'<div{attrs}>{body}</div>'
    return (f'<input type="checkbox" class="bk-mas" id="{ident}"><div{attrs} data-recorte="{lines}">{body}</div>'
            f'<label class="bk-mas__boton" for="{ident}"><span>Leer más</span><span>Leer menos</span></label>')


def synopsis_section(b):
    """La sinopsis, lo primero que busca quien llega (David, 26/12), recortada con «Leer más»."""
    paragraphs = synopsis_paragraphs(b)
    if not paragraphs:
        return ''
    # Sin sinopsis de la editorial va la descripción base de la carga («Edición de X en castellano… Consta de N
    # páginas»): rotularla «Sinopsis» prometía un argumento que no hay (t22, 24/12, «La guerra de los mundos»).
    heading = 'Sinopsis de la editorial' if has_real_synopsis(b) else 'Descripción de la edición'
    return ('<h2 class="catalogue-synopsis-heading sr-only">' + heading + '</h2>'
            + clamped('sinopsis-entera', 9, paragraphs, ''.join('<p>' + esc(p) + '</p>' for p in paragraphs), ' class="catalogue-synopsis" data-catalogue-description'))


# Reseñas de lectores (scripts/resenas_lectores.py, decisión de David del 23/12/2026): síntesis sin firma de opiniones
# públicas, redactada con ChatGPT y validada por su puerta. Sin Review ni AggregateRating: Google no admite como propias
# valoraciones de otros sitios (docs/resenas-seo-metodo.md §3).
READER_REVIEWS_DIR = 'data/reading-resenas'
READER_REVIEWS = {}
READER_REVIEW_NOTE = ('Síntesis editorial de opiniones públicas de lectores, redactada con ayuda de IA. '
                      '<a href="/recomendaciones/politica-de-recomendaciones/">Cómo elegimos y presentamos los libros</a>.')


def load_reader_reviews(root):
    """id → párrafos de data/reading-resenas. Un fichero roto o con prosa no publicable se salta con aviso."""
    reviews = {}
    for path in sorted((root / READER_REVIEWS_DIR).glob('*.json')):
        try:
            r = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            print(f'::warning::{path.name}: reseña de lectores ilegible', flush=True)
            continue
        paragraphs = r.get('parrafos') if isinstance(r, dict) else None
        if not isinstance(paragraphs, list) or not paragraphs or r.get('id') != path.stem:
            print(f'::warning::{path.name}: reseña de lectores ignorada (id distinto del fichero o sin párrafos)', flush=True)
            continue
        clean = [publishable_prose(p) if isinstance(p, str) else None for p in paragraphs]
        if any(p is None for p in clean):
            print(f'::warning::{path.name}: reseña de lectores retirada (marcado, nombres internos o tildes sin arreglo)', flush=True)
            continue
        reviews[r['id']] = [p for p in clean if p.strip()]
    return reviews


def reader_review_section(b):
    """«Qué destacan los lectores»: solo si el libro tiene reseña validada, recortada con «Leer más»."""
    paragraphs = READER_REVIEWS.get(b['id'])
    if not paragraphs:
        return ''
    return ('<section class="bk-caja catalogue-reader-review" id="resena"><h2>Qué destacan los lectores</h2>' + amazon_rating_line(b)
            + clamped('resena-entera', 5, paragraphs, ''.join('<p>' + esc(p) + '</p>' for p in paragraphs))
            + '<p class="bk-nota"><small>' + READER_REVIEW_NOTE + '</small></p></section>')


BOOK_PLACES = {}


def places_section(b):
    """«Escenarios y lugares del libro» (scripts/lugares_libro.py); vacía si no consta ninguno."""
    rows = BOOK_PLACES.get(b['id'])
    return ficha_seccion('lugares', 'Escenarios y lugares del libro', lugares_libro.lista(rows), 'bk-caja') if rows else ''


def age_phrase(age):
    return '' if not age else age[0].lower() + age[1:] if age.startswith(('A partir', 'De ', 'Desde ')) else 'para ' + age.lower()


def own_meta_description(b, data=None):
    """Meta con lo que dice «Para quién es» (textos con ENCARGO_META) o, si no, con los datos de la edición.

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
    key = tuple(x['id'] for x in data['libros'] if portada_provisional.en_la_web(x) and x['id'] in OWN_TEXTS)
    if _OWN_META_SHARED.get('key') != key:
        _OWN_META_SHARED.update(key=key, shared=_compute_shared_own_metas(data))
    return _OWN_META_SHARED['shared']


def _compute_shared_own_metas(data):
    seen = {}
    for x in published_books(data):
        if x['id'] in OWN_TEXTS:
            seen.setdefault(_own_meta(x), set()).add(x['id'])
    return {t for t, ids in seen.items() if len(ids) > 1}


# 25/12/2026: desde el encargo 2 (scripts/reading-texts.py, ENCARGO) «Para quién es» abre respondiendo con lo propio del
# libro y pasa el control de calidad; antes la meta era solo «… Antes de elegirlo: para quién es», igual en todas.
ENCARGO_META = 2
FRASE = re.compile(r'(?<=[.!?»])(?<!\b[A-ZÁÉÍÓÚÑ]\.)\s+(?=[A-ZÁÉÍÓÚÑ¿¡«\d])')


def meta_para_quien(b, ident=''):
    """«Título, de Autoría. Primera frase de Para quién es.» sin cortar ninguna frase, en 160 caracteres; None si no cabe."""
    t = OWN_TEXTS[b['id']]
    texto = next((x['texto'] for x in t['bloques'] if x['modulo'] == 'para_quien'), '') if t.get('encargo', 0) >= ENCARGO_META else ''
    frases = FRASE.split(' '.join(texto.split()))
    if len(frases[0]) < 50 or frases[0][-1] != '.':
        return None
    quien = b['autores'][0] + (' y otros' if len(b['autores']) > 1 else '') if b['autores'] else ''
    entradas = [f'{name}, de {quien}. ' for name in short_titles(display_title(b['titulo']))] if quien else []
    edad, salidas = edad_en_meta(b, texto), salida_en_meta(b, texto)
    # Ni la edad ni la fecha de salida quitan el título de delante: si con ellas no cabe, cae antes la edad y luego la fecha.
    for grupo in (entradas, ['']):
        for datos in dict.fromkeys((s, e) for s in (*salidas, '') for e in (edad, '')):
            cola = ''.join(f' {x}.' for x in (*datos, ident) if x)
            for entrada in grupo:
                for n in (2, 1):
                    if len(meta := entrada + ' '.join(frases[:n]) + cola) <= 160 and meta.endswith('.'):
                        return meta
    return None


def en_prueba_respuesta(b):
    """Mitad de las fichas (fija por slug, independiente de en_prueba_producto) cuyo título y descripción contestan a lo que
    más se busca junto al nombre de un libro. Search Console, diciembre de 2026, puestos 8-10: «opiniones», que el título
    dice, 2,62 % de clics; «edad recomendada» y «sinopsis», que no decía nadie, 0,38 % con 5.000 impresiones. A los 28 días
    `scripts/medir_prueba_producto.py --prueba respuesta` compara las dos mitades; si gana, se quita esta función."""
    return (zlib.crc32(b['slug'].encode()) >> 1) % 2 == 0


def edad_en_meta(b, texto):
    """«Edad: a partir de 16 años» para la descripción, si la ficha la tiene y «Para quién es» no da ya una."""
    edad = b.get('edad_recomendada') or ''
    if not edad or 'años' in texto or not en_prueba_respuesta(b):
        return ''
    return 'Edad: ' + edad[0].lower() + edad[1:]


def salida_en_meta(b, texto=''):
    """Formas, de larga a corta, de decir en la descripción cuándo sale un libro que aún no está a la venta: «Sale el 29 de abril
    de 2027» y «Sale el 29/4/2027». Ninguna si ya ha salido o el texto lo dice.

    La ficha lo enseñaba, pero Google no: en diciembre de 2026 las fichas de próximos libros sumaron 55.705 impresiones."""
    fecha = b.get('fecha_publicacion') or ''
    if fecha <= (HOY or site_clock.site_today().isoformat()) or not (dicha := fecha_es(fecha)):
        return ()
    a, m, d = fecha.split('-')
    return () if dicha.rsplit(' de ', 1)[0] in texto else (f'Sale el {dicha}', f'Sale el {int(d)}/{int(m)}/{a}')


def cola_titulo(b):
    """Final del <title>: lo que la ficha contesta y se busca con el nombre del libro; nunca algo que la página no tenga."""
    if b['id'] in READER_REVIEWS:
        return 'Opiniones y reseña'
    if not has_real_synopsis(b) or not en_prueba_respuesta(b):
        return 'Libros recomendados'
    return 'Sinopsis y edad' if b.get('edad_recomendada') else 'Sinopsis y ficha'


def _own_meta(b, ident=''):
    if meta := meta_para_quien(b, ident):
        return meta
    t = OWN_TEXTS[b['id']]
    fmt, pages, age = (b.get('formato_edicion', '').replace('-', ' '), etiqueta_paginas(b['numero_paginas']) if b.get('numero_paginas') else '',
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
    # El hueco se calcula con el tema que lleva de verdad: con «para quién es» fijo, los temas más largos se pasaban de 160.
    tema = MODULE_TITLES[t['bloques'][0]['modulo']].lower()
    stages += [(who, [clip_words(plain[-1], 160 - len(f", de {who}. Antes de elegirlo: {tema}.") - (len(ident) + 2 if ident else 0))]) for who in authors[-1:]]
    salidas = salida_en_meta(b)
    # En cada etapa, primero con la fecha de salida: pesa más que el formato o las páginas, menos que título y autoría.
    for who, names, sale in ((who, names, sale) for who, names in stages for sale in (*salidas, '')):
        # El identificador de edición (solo si hay choque con otra ficha) no cae nunca.
        for parts in ((ident, fmt, pages, age), (ident, fmt, age), (ident, age), (ident,)):
            facts = ', '.join(f for f in parts if f)
            for name in names:
                for n in (2, 1):
                    topics = ' y '.join(MODULE_TITLES[x['modulo']].lower() for x in t['bloques'][:n])
                    text = f"{name}, de {who}" + (': ' + facts if facts else '') + (f'. {sale}' if sale else '') + '. Antes de elegirlo: ' + topics + '.'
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


def format_cover_attrs(b):
    """Portada propia de Kindle y de audiolibro en la imagen de la tarjeta (data-cover-<formato>, su srcset y medidas):
    reading-catalogue.js la pone al filtrar por ese formato; sin ella se queda la general (David, 21/12)."""
    out = ''
    for fmt in FORMAT_COVER_KEYS:
        own = (b.get('portadas_formato') or {}).get(fmt) or {}
        if own.get('portada_local'):
            path = own['portada_local']
            out += (f' data-cover-{fmt}="{esc(path)}" data-cover-{fmt}-srcset="{esc(path.replace(".webp", "-320.webp"))} 320w, {esc(path)} {own["ancho"]}w"'
                    f' data-cover-{fmt}-size="{own["ancho"]} {own["alto"]}"')
    return out


def image(b, lazy=False, sizes='(max-width: 600px) 35vw, 260px', cls='catalogue-book-cover', alt=None, extra=''):
    if portada_provisional.es_provisional(b):
        # La portada tipográfica nuestra se dibuja con el componente único, no con la imagen guardada (11/12).
        return portada_provisional.html(b, alt)
    loading = 'loading="lazy"' if lazy else 'fetchpriority="high"'
    preview = b['portada_local'].replace('.webp', '-320.webp')
    responsive = f' srcset="{esc(preview)} 320w, {esc(b["portada_local"])} {b["portada_ancho"]}w" sizes="{esc(sizes)}"' if b['portada_local'].startswith('/assets/reading-covers/isbn-') else ''
    alt = f'Portada de {display_title(b["titulo"])} — {b["edicion"]}' if alt is None else alt
    return f'<img class="{cls}" src="{esc(b["portada_local"])}"{responsive} alt="{esc(alt)}" width="{b["portada_ancho"]}" height="{b["portada_alto"]}" {loading} decoding="async"{extra}>'


def novelty(b, fallback):
    if not b.get('fecha_publicacion'):
        return ''
    return '<span class="catalogue-novelty" data-release-label="' + esc(b.get('fecha_publicacion', '')) + '" hidden>Novedad</span>'


def title_that_fits(options, limit=62):
    """La primera forma que cabe (o la última). 62: con «: página 12» detrás no llega a 75, que es donde
    render_detail_page corta el <title> y le pega un código (27/12: «Libros parecidos a Comunismo queer… · 4da78b71»)."""
    options = list(options)
    if fits := next((t for t in options if len(t) <= limit), None):
        return fits
    # Ni la más corta cabe (un título largo sin subtítulo que quitar): por palabras, sin acabar en «de» o «y».
    return re.sub(r'(?:[\s,;:·–-]+\w{0,3})+$', '', options[-1][:limit - 1].rsplit(' ', 1)[0]) + '…'


def sin_parentesis_abierto(t):
    """El corte puede caer dentro de un paréntesis («…(Harry Potter [edición ilustrada] 6)»): se quita también lo abierto."""
    for abre, cierra in ('()', '[]'):
        while t.count(abre) > t.count(cierra):
            t = t[:t.rindex(abre)].rstrip(' -–—:.,([')
    return t


def short_titles(title):
    """Versiones cada vez más cortas del título: sin la nota de edición, sin la serie entre paréntesis y sin subtítulo."""
    out = [title]
    for pattern in (r'\s*[(\[]?\s*\bedici[oó]n\s+(?:especial|limitada|coleccionista|ilustrada|exclusiva|aniversario|conmemorativa|deluxe|serie)\b.*$', r'\s*\([^()]*\)\s*$', r'\s*:[^:]*$'):
        t = sin_parentesis_abierto(re.sub(pattern, '', out[-1], flags=re.I).strip(' -–—:.,'))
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


def title_siblings(data, b):
    """Publicados con el mismo PRIMER firmante: los que pueden chocar con el título de `b` (la cola «primer autor y
    otros» es la misma aunque la lista de autores sea distinta). Superconjunto de same_author_books."""
    def group():
        groups = {}
        for x in published_books(data):
            groups.setdefault(author_stub(x['autores'][0]) if x.get('autores') else None, []).append(x)
        return groups
    # Por la forma corta del primer firmante: dos firmas distintas que se abrevian igual («Departamento de Documentación
    # Iberley» / «… de Iberley» → «Departamento de…») también pueden chocar (20/12, carga 50567045622).
    return cached(data, 'by_lead_stub', group).get(author_stub(b['autores'][0]) if b.get('autores') else None, [])


def book_title(b, books=()):
    """Título SEO de hasta 75 caracteres que conserva el autor; el ISBN solo entra si el título corto choca con otra ficha."""
    if isinstance(books, dict):
        # Firma de main: el catálogo entero; solo cuentan las fichas publicadas.
        books = [x for x in books.get('libros', []) if portada_provisional.en_la_web(x)]
    authors = ', '.join(b['autores'])
    clash = {x['titulo'].casefold() for x in books if x['id'] != b['id'] and x['autores'] == b['autores']}
    clash |= {t.casefold() for x in books if x['id'] != b['id'] and x['autores'] == b['autores'] for t in short_titles(x['titulo'])}
    clash |= {display_title(x['titulo']).casefold() for x in books if x['id'] != b['id'] and x['autores'] == b['autores']}
    # Y los cortes del título mostrado: al quitar el tomo repetido («nº 08: 8») el corte por subtítulo de dos tomos es el
    # mismo («Dragon Quest») aunque los del título de origen difieran (22/12, #2670).
    clash |= {t.casefold() for x in books if x['id'] != b['id'] and x['autores'] == b['autores'] for t in short_titles(display_title(x['titulo']))}
    # Las colas «primer autor y otros» / «primer autor» son iguales para fichas con otra lista de autores pero el mismo
    # primer firmante: un corte que otra de ellas también tendría repite el <title> (14/12, cargas 49194337627 y
    # anteriores: Cuerpo de Profesores…, Neurocomunicación y neuromarketing…, Libros de Cámara del Concejo).
    lead_clash = {x['titulo'].casefold() for x in books if x['id'] != b['id'] and x['autores'] and b['autores']
                  and x['autores'][0] == b['autores'][0] and x['autores'] != b['autores']}
    # La forma corta «Departamento de…» es la misma para firmantes distintos que empiezan igual: el corte con ella no puede
    # repetir el de ninguno (20/12, carga 50567045622: dos «Supuestos prácticos…» de Iberley con el mismo <title>).
    stub_clash = {x['titulo'].casefold() for x in books if x['id'] != b['id'] and x['autores'] and b['autores']
                  and author_stub(x['autores'][0]) == author_stub(b['autores'][0])}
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
        # 25/12: «opiniones», «reseña» y «de qué trata» suman 10.000 impresiones al mes; quien ya tiene reseña lo dice.
        cola = cola_titulo(b)
        for title, limit in ((f'{name} · {authors} | {cola}', 60), (f'{name} · {authors}', 75)):
            if len(title) <= limit:
                return title
    # Con muchas firmas (guías, obras colectivas) cabe «primer autor y otros»: el autor no se pierde nunca.
    lead = ' · ' + b['autores'][0] + (' y otros' if len(b['autores']) > 1 else '')
    tails = list(dict.fromkeys([' · ' + authors, lead, ' · ' + b['autores'][0]]))  # Sin «y otros» si no cabe.
    for tail in tails:
        if len(tail) > 54:
            continue  # Con una firma tan larga, el corte negativo devolvería el título entero.
        cut = b['titulo'][:74-len(tail)].rsplit(' ', 1)[0].rstrip(' -–—:.,')
        if len(cut) >= 12 and not any(t.startswith(cut.casefold()) for t in clash | (lead_clash if tail != ' · ' + authors else set())):
            return cut + '…' + tail
    # Firma institucional demasiado larga para cualquier cola (p. ej. «Grupo Andaluz de Trabajo en Endometriosis de la SAGO»):
    # se abrevia en vez de perder el autor, que es lo que se busca (la carga apartaba estos libros por «sin autor en el título»).
    stub = ' · ' + author_stub(b['autores'][0])
    cut = b['titulo'][:74-len(stub)].rsplit(' ', 1)[0].rstrip(' -–—:.,')
    if len(cut) >= 12 and not any(t.startswith(cut.casefold()) for t in clash | lead_clash | stub_clash):
        return cut + '…' + stub
    # 27/12: dos ediciones de la misma obra se distinguen por el sello, no por el ISBN («Antifrágil · Nassim Nicholas Taleb ·
    # Booket»), si ninguna otra ficha del mismo firmante y sello puede acabar con el mismo título.
    house = sello_real(b)
    rivals = {t.casefold() for x in books if x['id'] != b['id'] and (x.get('editorial') or '').casefold() == house.casefold()
              for t in [x['titulo'], *short_titles(x['titulo']), *short_titles(display_title(x['titulo']))]}
    for name in names if house else ():
        title = name + ' · ' + b['autores'][0] + ' · ' + house
        if len(title) <= 75 and name.casefold() not in rivals:
            return title
    suffix = ' · ' + (b.get('isbn13') or hashlib.sha256(b['id'].encode()).hexdigest()[:8])
    # Con hermanos de título casi idéntico y firma larga, la forma corta del autor acompaña al ISBN: nunca queda sin autor.
    tail = next((t for t in [*tails, stub] if len(t) <= 31), '')
    suffix = tail + suffix  # El autor es lo que se busca: se queda también junto al ISBN.
    return b['titulo'][:74-len(suffix)].rsplit(' ', 1)[0] + '…' + suffix


AUTHOR_CACHE = {}


def presentar_registros(registros, mostrar):
    """Fichas con el nombre que se muestra; si dos fichas acabaran con el mismo nombre se deja la grafía de origen."""
    nuevos = [mostrar(r['nombre']) for r in registros]
    repetidos = {n for n in nuevos if nuevos.count(n) > 1} if len(set(nuevos)) != len(nuevos) else set()
    for r, nombre in zip(registros, nuevos):
        if nombre not in repetidos:
            r['nombre'] = nombre
    return registros


def author_records(root=ROOT):
    """Autores validados; se leen una vez por versión del archivo, no una por ficha."""
    path = root / 'data/reading-authors.json'
    if not path.exists():
        return []
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    if key not in AUTHOR_CACHE:
        AUTHOR_CACHE.clear()
        AUTHOR_CACHE[key] = sin_fotos_sin_fichero(presentar_registros(load_author_records(path), display_author_page), root)
    return AUTHOR_CACHE[key]


FOTOS_SIN_FICHERO = []  # slugs cuya foto no está en el repo ni en el almacén: la ficha sale sin foto (15/12)


def sin_fotos_sin_fichero(authors, root=ROOT):
    """Ninguna página enlaza una foto de autor que no exista (disco o almacén): sin fichero, la ficha cae a las iniciales.

    15/12 (run 49441665706, lote 3): cinco fotos de autor llegaron a data/reading-authors.json sin su fichero ni su alta en
    el manifiesto (la recuperación del punto de guardado fusiona la ficha, no las portadas) y check-local-assets tumbó el
    lote. La ficha se conserva; solo la foto se omite aquí y la carga la vuelve a pedir (enrich-reading-authors)."""
    FOTOS_SIN_FICHERO.clear()
    if not (root / 'assets/reading-covers').is_dir():
        return authors
    out = []
    for a in authors:
        if a.get('foto') and not cover_store.exists(a['foto']['url'], root):
            FOTOS_SIN_FICHERO.append(a['slug'])
            a = {k: v for k, v in a.items() if k != 'foto'}
        out.append(a)
    if FOTOS_SIN_FICHERO:
        print(f'Aviso fotos de autor: {len(FOTOS_SIN_FICHERO)} sin fichero ni alta en el almacén; sus fichas salen sin foto: {", ".join(FOTOS_SIN_FICHERO[:10])}', file=sys.stderr)
    return out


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
                    'biografia_descartada', 'amazon_autor_id_probado', 'pais', 'pais_wikidata', 'lugar_nacimiento',
                    # Página de autor de Amazon (scripts/amazon_autores.datos_catalogo): solo datos, no se pintan.
                    'amazon_biografia', 'amazon_biografia_origen', 'amazon_libro_popular', 'amazon_libros',
                    'amazon_total_libros', 'amazon_leido'}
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
        if 'amazon_biografia' in a or 'amazon_biografia_origen' in a:
            require(isinstance(a.get('amazon_biografia'), str) and 30 <= len(a['amazon_biografia']) <= 8000
                    and a.get('amazon_biografia_origen') in ('pagina', 'editorial', 'tarjeta'), 'Biografía de Amazon inválida')
        require(('amazon_libros' in a) == ('amazon_libro_popular' in a)
                and (not a.get('amazon_libros') or (isinstance(a['amazon_libros'], list) and 1 <= len(a['amazon_libros']) <= 60
                     and all(isinstance(i, str) and i for i in a['amazon_libros']) and a['amazon_libro_popular'] == a['amazon_libros'][0])),
                'Libros de Amazon del autor inválidos')
        require('amazon_total_libros' not in a or (type(a['amazon_total_libros']) is int and a['amazon_total_libros'] > 0), 'amazon_total_libros inválido')
        if 'amazon_leido' in a:
            day(a['amazon_leido'], 'amazon_leido')
        for key in ('pais', 'lugar_nacimiento'):
            require(key not in a or (isinstance(a[key], str) and 2 <= len(a[key]) <= 80 and a[key].strip() == a[key]), f'{key} de autor inválido')
        require(('pais' in a) == ('pais_wikidata' in a) and (not a.get('pais_wikidata') or re.fullmatch(r'Q[1-9]\d*', a['pais_wikidata'])), 'País de autor sin QID o QID inválido')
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
        PUBLISHER_CACHE[key] = presentar_registros(load_publisher_records(path), display_publisher)
    return PUBLISHER_CACHE[key]


@fallo_general
def load_publisher_records(path):
    payload = json.loads(path.read_text(encoding='utf-8'))
    # `retiradas` (opcional): fichas unidas a otra, para la redirección (editoriales_desde_libros.apuntar_retiradas).
    require(set(payload) - {'retiradas'} == {'schema_version', 'editoriales'} and payload['schema_version'] == 1, 'Contrato de sellos inválido')
    slugs, names, keys = set(), set(), set()
    for p in payload['editoriales']:
        require(set(p) == {'slug', 'nombre', 'grupo', 'fuentes', 'fecha_verificacion'}, 'Campos de sello inválidos')
        require(SLUG.fullmatch(p['slug']) and p['slug'] not in slugs and p['nombre'].casefold() not in names, 'Sello duplicado o slug inválido')
        # Duplicado por grafía («Editorial Planeta» / «PLANETA»): el mismo detector que el alta (catalogue_publisher).
        key = publisher_key(p['nombre'])
        require(not key or key not in keys, 'Sello duplicado por grafía: ' + p['nombre'])
        keys.add(key)
        require(2 <= len(p['nombre']) <= PUBLISHER_NAME_MAX and 2 <= len(p['grupo']) <= 80, 'Nombre o grupo de sello inválido')
        day(p['fecha_verificacion'], 'sello verificado')
        require(p['fuentes'] and all(set(s) == {'titulo', 'url'} and s['titulo'] and https(s['url']) for s in p['fuentes']), 'Sello sin fuentes')
        slugs.add(p['slug']); names.add(p['nombre'].casefold())
    return payload['editoriales']


def directory_group(d):
    """Grupo de un sello del directorio. El directorio lo guarda como ruta «Sello · Grupo» («Alfaguara · Penguin Random
    House Grupo Editorial», «Alianza Editorial · Grupo Anaya» para Runas): la ficha decía «Pertenece a Alfaguara ·
    Penguin Random House…». El grupo es el último tramo (auditoría como lector de editoriales, 25/12)."""
    group = (d.get('group') or '').split(' · ')[-1].strip()
    return group or d['name']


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
        rows.append({'slug': d['slug'], 'nombre': display_publisher(d['name']), 'grupo': directory_group(d),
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
    return [con_grupo_del_texto(p) for p in own + [p for p in directory_publisher_records(root) if p['slug'] not in taken]]


def con_grupo_del_texto(p):
    """El registro con el grupo que se enseña: el del catálogo ya limpio o, si no lo hay, el de su presentación (copia: no
    toca la caché). Sin grupo queda el propio nombre, que es como el catálogo guarda los independientes."""
    intro = (PUBLISHER_TEXTS.get(p['slug']) or {}).get('intro')
    return {**p, 'grupo': grupo_para_mostrar(p['nombre'], p.get('grupo'), intro) or p['nombre']}


def book_publisher_slug(b):
    """Slug de la ficha de sello de un libro, venga del catálogo o del directorio. Un autopublicado no enlaza a ninguna."""
    return reading_autopublicado.slug_ficha_editorial(b)


def collection_modified(record, books):
    """Fecha de la página de autor o editorial: su última verificación o la última actualización de sus libros."""
    return max([record.get('fecha_verificacion', ''), *(b['fecha_actualizacion'] for b in books)])


def publisher_url(p):
    return '/recomendaciones/editoriales/' + p['slug'] + '/'


def publisher_page_url(p, number):
    return catalogue_page_url(number, publisher_url(p))


def publisher_books(p, books):
    return _newest_first(list(libros_por(books, 'por-sello', lambda b: (book_publisher_slug(b),)).get(p['slug'], ())))


def publisher_page_count(p, books):
    """Páginas de la ficha de un sello: de CATALOGUE_PAGE_SIZE en CATALOGUE_PAGE_SIZE, como el catálogo y los autores.
    Penguin Bolsillo (895 libros) pesaba 856 KB en una sola página (issue #1828)."""
    return max(1, math.ceil(len(publisher_books(p, books)) / CATALOGUE_PAGE_SIZE))


# Autores nombrados en la ficha de un sello; con más, los que tienen más libros y «y N más» (issue #1828).
PUBLISHER_AUTHORS_SHOWN = 24


def author_url(a):
    return '/recomendaciones/autores/' + a['slug'] + '/'


def author_page_url(a, number):
    return catalogue_page_url(number, author_url(a))


def author_page_count(works_count):
    """Páginas de la ficha de un autor con ese número de tarjetas: de CATALOGUE_PAGE_SIZE en CATALOGUE_PAGE_SIZE, como el catálogo y los sellos.
    «Varios autores» listaba 354 libros (649 KB) en producción y ~1100 con los datos del 21/12: la simulación de
    crecimiento (qa/reading-growth-simulation.py) fallaba con +0 libros porque la ficha crecía con el catálogo."""
    return max(1, math.ceil(works_count / CATALOGUE_PAGE_SIZE))


def juntar_ediciones(obras):
    """Une las entradas que la ficha de libro ya da por ediciones de la misma obra (`OTRAS_EDICIONES`, que mira número de
    colección, páginas y sinopsis): «Emma: 16 (Club Victoria)» y «Emma (Pocket)» tienen títulos distintos y son «Emma»."""
    de, out = {}, []
    for principal, otras in obras:
        suyas = [principal, *otras]
        casas = []
        for b in suyas:
            for e in OTRAS_EDICIONES.get(b['id'], ()):
                casa = de.get(e['id'])
                if casa is not None and not any(casa is c for c in casas):
                    casas.append(casa)
        casas.sort(key=lambda c: next(i for i, x in enumerate(out) if x is c))
        casa = casas[0] if casas else []
        if not casas:
            out.append(casa)
        for otra in casas[1:]:  # esta entrada une dos que iban aparte
            casa.extend(otra)
            out = [x for x in out if x is not otra]
        casa.extend(suyas)
        de.update((b['id'], casa) for b in casa)
    for x in out:
        # La edición mexicana de «La hora antes del alba» salió después y tapaba la que se compra en España (02/01).
        if extranjera(x[0]):
            aqui = next((i for i, b in enumerate(x) if en_espana(b)), 0)
            x.insert(0, x.pop(aqui))
    return [(x[0], x[1:]) for x in out]


def author_works(selected, anchor):
    """(próximas, publicadas) de un autor, una entrada por obra: [(edición que se enseña, [las demás])]. 02/01 (David):
    «Orgullo y prejuicio» salía 15 veces en la ficha de Jane Austen, una por edición. Próximas y publicadas se agrupan por
    separado: la reedición que está por salir no esconde la que ya se puede comprar. Lo usan la ficha, el número de
    páginas y la cuarentena, para que siempre cuenten lo mismo."""
    today = (anchor or '')[:10]
    ordered = catalogue_order(selected)
    # Próximo = su primer día posible cae después de hoy: una fecha parcial del mes en curso sigue en la lista.
    upcoming = sorted((b for b in ordered if today and release_lower_bound(b) > today), key=lambda b: (release_lower_bound(b), b['titulo']))
    ids = {b['id'] for b in upcoming}
    publicadas = [b for b in ordered if b['id'] not in ids]
    return juntar_ediciones(group_editions(upcoming)), juntar_ediciones(group_editions(publicadas))


def author_pages_total(selected, anchor):
    """Páginas de la ficha de un autor con estos libros: una tarjeta por obra, CATALOGUE_PAGE_SIZE por página."""
    return author_page_count(sum(map(len, author_works(selected, anchor))))


def author_book_counts(books):
    """Nombre de autor → libros en los que figura (una vez por libro), en una sola pasada sobre el catálogo."""
    counts = {}
    for b in books:
        for name in set(b['autores']):
            counts[name] = counts.get(name, 0) + 1
    return counts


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


def author_link_items(b, authors=None):
    by_name = author_index(author_records() if authors is None else authors)
    # Enlace interno: misma pestaña (03/12). En otra pestaña el lector perdía la ficha y el móvil acumulaba pestañas.
    return [f'<a href="{author_url(a)}">{esc(name)}</a>' if (a := by_name.get(name)) else esc(name) for name in b['autores']]


def author_links(b, authors=None):
    return ', '.join(author_link_items(b, authors))


def card_author_links(b):
    """Autoría de la tarjeta, en una línea: del segundo autor en adelante, cada uno va con su coma en un bloque que, si
    no cabe, salta entero a la línea que la tarjeta oculta (27/12, p19: salía «Hyuganatsu Minoji, Kur» cortado a medias).
    El texto y los enlaces son los mismos que con author_links."""
    first, *rest = author_link_items(b) or ['']
    return first + ''.join('<span class="catalogue-author__mas">, ' + x + '</span>' for x in rest)


def author_countries(b, authors=None):
    """Países (P27 de Wikidata, ya en la ficha del autor) de quien firma el libro, sin repetir y en el orden de la
    autoría. Lista vacía si ningún autor está casado con Wikidata o no consta su país: la fila no se pinta."""
    by_name = author_index(author_records() if authors is None else authors)
    seen = []
    for name in b['autores']:
        country = pais_de_autor(by_name.get(name) or {})
        if country and country not in seen:
            seen.append(country)
    return seen


def more_author_link(data, b):
    """«Más del autor» en la ficha de un autor con una sola ficha publicada: sin lista propia que enseñar, el enlace
    lleva a Autores ya filtrado por su nombre (solo si el autor tiene ficha en ese índice). Con varias fichas no se añade nada: sus libros ya salen en relacionados."""
    if len(b['autores']) != 1:
        return ''
    name = b['autores'][0]
    # Sin ficha de autor el índice de Autores no lo lista: el enlace llevaría a «0 autores» (16/12, 55 % de 40 fichas).
    record = author_index(author_records()).get(name)
    if record is None:
        return ''
    def counts():
        c = {}
        for x in published_books(data):
            for n in set(x['autores']):
                c[n] = c.get(n, 0) + 1
        return c
    if cached(data, 'books_per_author', counts).get(name, 0) != 1:
        return ''
    # Un autor fino tiene ficha pero el índice tampoco lo lista (author_is_thin): otra vez «0 autores» (26/12).
    if author_is_thin(record, 1):
        return ''
    return '<p class="catalogue-more-author"><a href="/recomendaciones/autores/#q=' + quote(name, safe='') + '">Más del autor</a></p>'


def purchase_formats(b):
    """Formatos que se enlazan: los que tienen precio de la API y el de la propia edición (su ISBN existe aunque aún no
    haya precio). Un formato hermano sin precio no se enlaza ni cuenta en los filtros: el 08/11, de 39 «Ver precio», 8
    estaban agotados en Amazon y varios eran de otra edición (la ficha de una edición especial agrupa la normal). Su
    casilla queda como búsqueda en esa sección de Amazon hasta que el barrido le encuentre precio."""
    own = b.get('formato_edicion')
    return [o for o in b.get('formatos_compra', []) if (o.get('precio_centimos') or o.get('formato') == own) and o.get('formato') not in solo_terceros(b)]


def solo_terceros(b):
    """Formatos que Amazon no vende (la ficha dice «1 opción a partir de…» u «otros vendedores»): no se enlazan, ni
    su botón ni la portada (amazon_destination); su casilla queda como búsqueda. El aviso visible es diseño, con David."""
    return set((b.get('formatos_solo_terceros') or {}).get('formatos') or ())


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


AHORRO_PAPEL_MIN = 10  # %: por debajo, decirlo no ayuda a elegir


def ahorro_papel(b, o, anchor):
    """% que cuesta de menos el Kindle que el libro en papel, o None. No es una rebaja (price_discount la calla a propósito y no
    entra en «Solo con descuento»): es la comparación que Amazon enseña con la edición impresa. 28/12, David, «Letizia»: 11,39 €
    frente a 22,70 € en papel. Se compara con el precio más bajo del papel, para no exagerar."""
    if o.get('formato') != 'ebook' or not o.get('precio_centimos') or not o.get('fecha_verificacion') or not anchor or not offer_is_current(o, anchor):
        return None
    # El PVP no caduca; el precio de Amazon del papel, sí: uno viejo daría un ahorro que ya no existe.
    vigentes = [p['precio_centimos'] for p in purchase_formats(b) if p['formato'] not in DIGITAL_FORMATS and p.get('precio_centimos') and p.get('fecha_verificacion') and offer_is_current(p, anchor)]
    papel = min([*vigentes, *filter(None, [b.get('pvp_centimos')])], default=0)
    pct = ((papel - o['precio_centimos']) * 200 + papel) // (2 * papel) if papel else 0
    return pct if pct >= AHORRO_PAPEL_MIN else None


def en_prueba_producto(b):
    """Mitad de las fichas (fija por slug) que se declaran también `Product` para Google. Search Console, 02/01/2027: de 182
    fichas de libro indexadas solo reconocía las migas, porque `Book` con `offers` no da precio en los resultados; la
    guía de Product snippet admite páginas que no venden ellas mismas. La otra mitad es el control: a los 28 días
    `scripts/medir_prueba_producto.py` compara el CTR de las dos. Si gana, se quita esta función; si no, el tipo."""
    return zlib.crc32(b['slug'].encode()) % 2 == 0


def main_offer(b, anchor):
    """Oferta a la que lleva el botón principal, con precio comprobado y vigente; None si no la hay.

    Es la misma cifra que la caja de formatos muestra y el botón repite. El JSON-LD declara la de edition_offer.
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
    # esa referencia es la «versión impresa», no un descuento. Salvo que la rebaja sea pequeña: frente al papel siempre es
    # grande, y un 5 % es el del propio Kindle (David, 27/12, «El palacio del agua»: 261 libros lo callaban).
    if o['formato'] == 'ebook' and paper and base * 5 >= min(paper) * 4 and (base - o.get('precio_centimos', 0)) * 10 > base:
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
    """Verified product page (the edition's own format first), otherwise tagged ISBN search.

    Solo formatos que Amazon vende hoy (con precio) cuando hay alguno: el formato de la edición sin precio (agotado o
    solo de otros vendedores, «1 opción a partir de…») mandaba el botón a una tapa dura que no se puede comprar
    mientras la tarjeta enseñaba la tapa blanda con su precio (21/12, David). Sin ningún precio, o en preventa (su
    formato aún puede no tener precio y ya se reserva), como antes."""
    offers = purchase_formats(b)
    # Sin --hoy, el día de Madrid: el bucle de textos llama aquí con el catálogo aligerado (sin fechas de revisión).
    out = (b.get('fecha_publicacion') or '9999') <= (HOY or site_clock.site_today().isoformat())
    priced = [o for o in offers if o.get('precio_centimos')] if out else []
    usable = priced or offers
    own = b.get('url_amazon_afiliada')
    if amazon_asin(own) and amazon_asin(own) in {amazon_asin(o['url']) for o in b.get('formatos_compra', []) if o.get('formato') in solo_terceros(b)}:
        own = None  # el enlace propio es un formato que solo venden terceros
    elif b.get('formato_edicion') in solo_terceros(b) and not any(amazon_asin(o['url']) == amazon_asin(own) for o in offers):
        own = None  # la propia edición (sin opción en formatos_compra) solo la venden terceros
    if priced and amazon_asin(own) in {amazon_asin(o['url']) for o in offers if not o.get('precio_centimos')}:
        own = None  # el enlace propio es el formato sin precio: va al que se vende
    printed = {o['formato']: o['url'] for o in usable}
    order = (b.get('formato_edicion'), 'tapa-blanda', 'tapa-dura') + (tuple(FORMATS) if priced else ())
    edition = next((printed[f] for f in order if f in printed), None)
    # El sync renueva la URL de cada formato (detailPageURL de Amazon); si el enlace propio es el
    # mismo ASIN, se usa esa URL para que portada y botón del formato lleven al mismo sitio.
    same = next((o['url'] for o in usable if own and amazon_asin(o['url']) and amazon_asin(o['url']) == amazon_asin(own)), None)
    # Delante de todo, la oferta con el ISBN de esta ficha: el bolsillo de «El palacio del agua» consta como tapa blanda y su
    # botón vendía la tapa dura, 21,75 € en vez de 11,35 € (28/12; 666 ediciones de bolsillo).
    propia = next((o['url'] for o in usable if own_isbn(b, o['url'])), None)
    return amazon_es(propia or same or own or edition or b.get('amazon_busqueda_isbn'))


def amazon_asin(link):
    match = re.search(r'amazon\.es/(?:[^?#]*/)?(?:dp|gp/product)/([A-Z0-9]{10})', link or '')
    return match[1] if match else None


def own_isbn(b, link):
    """El enlace lleva a la ficha de este mismo ISBN: el ASIN de un libro impreso es su ISBN-10."""
    isbn = b.get('isbn13') or ''
    return isbn[:3] == '978' and (amazon_asin(link) or '')[:9] == isbn[3:12]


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


def release_line(b, upcoming=False, ribbon=False):
    """«Próximamente · 18 de noviembre de 2026» en la línea superior, sin un bloque aparte.
    `ribbon`: la cinta Novedad va aparte, en la esquina de la portada (tarjetas del catálogo)."""
    when = publication_date_label(b)
    if not when:
        return ''
    stamp = b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial') or str(b.get('anio_publicacion'))
    line = ('' if ribbon else novelty(b, '')) + '<time class="catalogue-date" datetime="' + esc(stamp) + '"' + (f' data-corta="{esc(fecha_corta(b))}"' if ribbon else '') + '>' + esc(when) + '</time>'
    if upcoming:
        line += '<a class="catalogue-calendar" href="/' + ICS_PATH + '">Añadir al calendario</a>'
    return line


def byline(b):
    """Editorial y páginas justo debajo del autor, sin etiquetas. Si la web tiene otra edición de la misma obra, también la
    encuadernación: con la misma portada parecían el libro repetido (David, 31/12)."""
    pub = publisher_link(b)
    parts = [pub if pub.startswith('<') else ('<span class="catalogue-publisher">' + pub + '</span>' if pub else ''), ('<span class="catalogue-pages">' + esc(etiqueta_paginas(b['numero_paginas'])).replace(' ', ' ') + '</span>') if b.get('numero_paginas') else '']
    formato = formato_corto(b) if b['id'] in OTRAS_EDICIONES else ''
    if formato:
        parts.append(f'<span class="catalogue-pages">{esc(formato)}</span>')
    full = ' · '.join(x for x in (b.get('editorial') or '', etiqueta_paginas(b['numero_paginas']) if b.get('numero_paginas') else '', formato) if x)
    return '<p class="catalogue-byline" title="' + esc(full) + '">' + '<span aria-hidden="true"> · </span>'.join(x for x in parts if x) + '</p>' if any(parts) else ''


@functools.lru_cache(maxsize=4)
def market_payload(root=None):
    """assets/reading-market.json (valoraciones y puestos de venta); {} si falta o no se lee."""
    try:
        payload = json.loads(((root or ROOT) / 'assets/reading-market.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


@functools.lru_cache(maxsize=4)
def amazon_ratings(root=None):
    """{libro_id: (nota, número de valoraciones)} de Amazon, la más reciente de cada libro. Solo Amazon: la tarjeta
    enseña la nota de la tienda a la que lleva (David, 21/12)."""
    best = {}
    for r in market_payload(root).get('ratings') or []:
        if not (isinstance(r, dict) and r.get('fuente') == 'amazon' and isinstance(r.get('libro_id'), str)):
            continue
        score, count = r.get('puntuacion'), r.get('numero_valoraciones')
        if not (isinstance(score, (int, float)) and 1 <= score <= 5 and type(count) is int and count > 0):
            continue
        when = str(r.get('actualizado_en') or '')
        if r['libro_id'] not in best or when > best[r['libro_id']][0]:
            best[r['libro_id']] = (when, (float(score), count))
    return {k: v for k, (_, v) in best.items()}


@functools.lru_cache(maxsize=4)
def amazon_sales_ranks(root=None):
    """{libro_id: último puesto leído en Libros de Amazon.es}, sin caducidad: para elegir qué portada representa a un
    sello vale el último puesto conocido aunque ya no sirva para la insignia «Más vendido»."""
    last = {}
    for r in market_payload(root).get('sales_ranks') or []:
        if not (isinstance(r, dict) and r.get('fuente') == 'amazon_es_books' and isinstance(r.get('libro_id'), str)
                and type(r.get('posicion')) is int and r['posicion'] > 0):
            continue
        when = str(r.get('actualizado_en') or '')
        if r['libro_id'] not in last or when > last[r['libro_id']][0]:
            last[r['libro_id']] = (when, r['posicion'])
    return {k: v for k, (_, v) in last.items()}


def best_selling_order():
    """La regla de «más vendido», como clave de ordenación: primero el puesto en Libros de Amazon.es (de la lectura de
    puestos o de la ficha), luego el número de valoraciones de Amazon, que crece con las ventas."""
    ranks, ratings = amazon_sales_ranks(), amazon_ratings()

    def key(b):
        found = [x['puesto'] for x in (b.get('mas_vendidos_amazon') or {}).get('puestos') or []
                 if isinstance(x, dict) and str(x.get('categoria', '')).casefold() == 'libros' and type(x.get('puesto')) is int]
        if b['id'] in ranks:
            found.append(ranks[b['id']])
        return min(found) if found else math.inf, -ratings.get(b['id'], (0, 0))[1]
    return key


def best_selling(bs):
    """El libro que mejor se vende de una lista (la portada que representa a un sello); a igualdad, el orden en que
    llega la lista (lo más reciente primero)."""
    return min(bs, key=best_selling_order(), default=None)


def best_selling_works(bs, n, obra=lambda b: edition_key(b['titulo'])):
    """Los `n` libros que mejor se venden, con la misma regla que best_selling y una sola edición por `obra`; los de
    portada tipográfica nuestra solo si no hay bastantes con portada de verdad."""
    chosen, seen, order = [], set(), best_selling_order()
    for b in sorted(bs, key=lambda b: (bool(portada_provisional.es_provisional(b)), *order(b))):
        if len(chosen) >= n:
            break
        if obra(b) not in seen:
            seen.add(obra(b))
            chosen.append(b)
    return chosen


BESTSELLER_TOP = 100  # «Más vendido»: entre los 100 primeros de Libros en Amazon.es
BESTSELLER_DAYS = 9   # como el JS (216 h): un puesto más viejo ya no dice que se venda ahora


@functools.lru_cache(maxsize=4)
def bestseller_ids(today, root=None):
    """Libros entre los BESTSELLER_TOP más vendidos de Amazon.es con el puesto leído hace ≤ BESTSELLER_DAYS días."""
    since = (date.fromisoformat(today) - timedelta(days=BESTSELLER_DAYS)).isoformat()
    return frozenset(r['libro_id'] for r in market_payload(root).get('sales_ranks') or []
                     if isinstance(r, dict) and r.get('fuente') == 'amazon_es_books' and isinstance(r.get('libro_id'), str)
                     and type(r.get('posicion')) is int and 0 < r['posicion'] <= BESTSELLER_TOP
                     and str(r.get('actualizado_en') or '')[:10] >= since)


def numero_uno_reciente(b, today):
    """Nº 1 de Amazon en algún departamento (la insignia «Más vendido» de su tarjeta en los listados, o el puesto de su
    ficha) leído hace ≤ BESTSELLER_DAYS días: es lo mismo que Amazon marca como «Más vendido»."""
    mv = b.get('mas_vendidos_amazon') or {}
    since = (date.fromisoformat(today) - timedelta(days=BESTSELLER_DAYS)).isoformat()
    return str(mv.get('fecha') or '')[:10] >= since and any(p.get('puesto') == 1 for p in mv.get('puestos') or [])


def cover_badges(*badges):
    """Insignias de la portada separadas por un espacio: el texto visible del enlace de la portada es «Más vendido Novedad», no
    «Más vendidoNovedad», y su nombre accesible lo repite tal cual (WCAG 2.5.3; la web lo completa en reading-catalogue.js)."""
    return ''.join(' ' + x for x in badges if x)


def bestseller_badge(b):
    """Insignia «Más vendido» arriba a la izquierda de la portada, sin número ni categoría (David, 21/12)."""
    today = HOY or site_clock.site_today().isoformat()
    if b['id'] not in bestseller_ids(today) and not numero_uno_reciente(b, today):
        return ''
    return '<span class="catalogue-badge catalogue-badge--bestseller">Más vendido</span>'


# Detector único (edicion_especial.py, David 23/12): banda, filtro y categoría derivada usan la misma regla.
EDITION_BADGE = edicion_especial.TITULO_EDICION


SPECIAL_EDITION = 'edicion-especial'
EDITION_KINDS = {edicion_especial.ESPECIAL: 'edicion-solo-especial', **{t: 'edicion-' + k for k, t in edicion_especial.ETIQUETAS.items()}}


def special_edition(b):
    """Misma regla que la banda: el filtro «Ediciones especiales» enseña justo los libros que la llevan."""
    return edicion_especial.es_especial(b)


def edition_tokens(b):
    """Valores del grupo «Edición» del panel que lleva el libro (data-categories y recuentos): el de todas y el de la suya,
    la misma que dice su banda (David, 26/12: quien busca una edición coleccionista no tiene que ver las demás).
    Los autopublicados no tienen casilla (David, 23/12)."""
    label = edicion_especial.etiqueta(b)
    return [SPECIAL_EDITION, EDITION_KINDS[label]] if label else []


KINDLE_UNLIMITED = 'kindle-unlimited'
DE_SAGA = 'de-saga'
# {id: «nombre de la saga|0003»} de los libros con saga: la casilla «Sagas» del panel (David, 25/12) y el orden de sus
# resultados. Lo llena render_outputs; vacío, no hay casilla.
EN_SAGA: dict[str, str] = {}
# {id: formatos digitales que ya representa otra edición}. Lo llena preparar_estado con `digitales_repetidos`.
DIGITAL_REPETIDO: dict[str, set[str]] = {}
OTRAS_EDICIONES: dict[str, list[dict]] = {}


def extra_tokens(b):
    """[(grupo, valor)] de los grupos del panel que no son categorías: edición especial, incluido en Kindle Unlimited y
    lenguas a las que está traducido (David, 25/12). Los llevan data-categories y los recuentos."""
    return ([('edicion', t) for t in edition_tokens(b)] + ([('suscripcion', KINDLE_UNLIMITED)] if included(b, 'ebook') else [])
            + [('idioma', t) for t in idiomas_libro.fichas_filtro(b)] + ([('saga', DE_SAGA)] if b['id'] in EN_SAGA else []) + extras_amazon.tokens(b))


def edition_badge(b):
    """Banda «Edición especial / ilustrada / coleccionista / limitada» abajo a la izquierda de la portada (la cinta
    Novedad va abajo a la derecha). La decide edicion_especial.etiqueta: el título («Orgullo y prejuicio. Edición
    ilustrada», «cantos tintados») o la sinopsis de la editorial («en una edición de lujo»); «Atlas … ilustrado» no."""
    label = edicion_especial.etiqueta(b)
    if not label:
        return ''
    return f'<span class="catalogue-badge catalogue-badge--edition" data-edicion-especial>{esc(label)}</span>'


RATING_FRESH_DAYS = 30  # D4, tarea 9 (David, 23/12): la nota de Amazon solo se enseña con un dato de 30 días o menos
AMAZON_REVIEWS_URL = re.compile(r'https://www\.amazon\.es/\S+$')


@functools.lru_cache(maxsize=4)
def amazon_ratings_dated(root=None):
    """{libro_id: (día 'AAAA-MM-DD', nota, número de valoraciones, enlace a las opiniones)} de Amazon, la lectura más
    reciente de cada libro. Una lectura sin día, sin nota de 1 a 5 o sin número no cuenta."""
    best = {}
    for r in market_payload(root).get('ratings') or []:
        if not (isinstance(r, dict) and r.get('fuente') == 'amazon' and isinstance(r.get('libro_id'), str)):
            continue
        score, count = r.get('puntuacion'), r.get('numero_valoraciones')
        when = str(r.get('actualizado_en') or '')
        if not (isinstance(score, (int, float)) and 1 <= score <= 5 and type(count) is int and count > 0
                and re.match(r'\d{4}-\d{2}-\d{2}', when)):
            continue
        link = r.get('url') if isinstance(r.get('url'), str) and AMAZON_REVIEWS_URL.match(r['url']) else ''
        if r['libro_id'] not in best or when > best[r['libro_id']][0]:
            best[r['libro_id']] = (when, float(score), count, link)
    return {k: (when[:10], score, count, link) for k, (when, score, count, link) in best.items()}


def amazon_rating_fresh(b, today=None):
    """(nota, número, día 'AAAA-MM-DD', enlace) de Amazon si la última lectura tiene RATING_FRESH_DAYS días o menos;
    None sin dato, con un dato viejo o con uno fechado en el futuro. Solo para la web visible: nunca va al JSON-LD."""
    hit = amazon_ratings_dated().get(b['id'])
    if not hit:
        return None
    today = (today or HOY or site_clock.site_today().isoformat())[:10]
    since = (date.fromisoformat(today) - timedelta(days=RATING_FRESH_DAYS)).isoformat()
    when, score, count, link = hit
    return (score, count, when, link) if since <= when <= today else None


def rating_facts(hit):
    """«4,6», «1.497 valoraciones» y «20/12/2026» de una nota vigente."""
    score, count, when, _ = hit
    noun = 'valoración' if count == 1 else 'valoraciones'
    return f'{score:.1f}'.replace('.', ','), f'{miles(count)} {noun}', '/'.join(reversed(when.split('-')))


def votos_cortos(count):
    """497, y desde mil en miles enteros: 1K, 2K, 28K (David, 24/12). Se corta hacia abajo: 1.999 es 1K, nunca 2K."""
    return str(count) if count < 1000 else f'{count // 1000}K'


def card_rating(b):
    """«★ 4,6 (1K)» de Amazon en la línea de la fecha de la tarjeta, a la derecha (David, 24/12), solo con un dato
    vigente (≤ 30 días); sin él, nada."""
    hit = amazon_rating_fresh(b)
    if not hit:
        return ''
    shown, votes, day = rating_facts(hit)
    return (f'<span class="catalogue-card-rating" role="img" aria-label="{shown} de 5 estrellas en Amazon, {votes}, dato del {day}">'
            f'<span class="catalogue-card-rating__star" aria-hidden="true">★</span><span aria-hidden="true">{shown} ({votos_cortos(hit[1])})</span></span>')


def amazon_rating_link(b, hit):
    """Enlace de afiliado a las opiniones: el que guardó la carga con la nota o, si falta, la ficha del producto."""
    link = hit[3]
    if not link:
        dest = amazon_destination(b) or ''
        link = dest + '#customerReviews' if '/dp/' in dest and '#' not in dest else ''
    base, _, fragment = link.partition('#')
    return amazon_es(base) + ('#' + fragment if fragment else '') if link else ''


def amazon_rating_line(b):
    """«★★★★½ 4,6 (1.497)» de Amazon en la ficha, entre el autor y la editorial (David, 24/12), con enlace
    a las opiniones. Solo con un dato vigente; nada en el JSON-LD (Google no admite notas de otras webs en el marcado)."""
    hit = amazon_rating_fresh(b)
    if not hit:
        return ''
    shown, votes, day = rating_facts(hit)
    link = amazon_rating_link(b, hit)
    # Medias estrellas por atributo y CSS: un style en línea chocaría con el CSP sin 'unsafe-inline'.
    line = (f'<span class="catalogue-rating-line__icons" data-half="{round(hit[0] * 2)}" aria-hidden="true"></span>'
            f'<span>{shown}<span class="sr-only"> de 5 en Amazon, dato del {day}</span> ({miles(hit[1])}<span class="sr-only"> {votes.split()[1]}</span>)</span>')
    if link:
        line = f'<a href="{esc(link)}" target="_blank" rel="sponsored nofollow noopener noreferrer">{line}{NEW_TAB}</a>'
    return f'<p class="catalogue-rating-line">{line}</p>'


def faq_title(b):
    """El título como lo diría un lector: sin edición, colección ni subtítulo («Harry Potter y el cáliz de fuego»)."""
    title = display_title(b['titulo'])
    short = re.split(r'\s*[(\[:]', title)[0].strip()
    return short if len(short) > 2 else title


def titulo_en_saga(b, saga):
    """`faq_title`, salvo si al cortar queda solo el nombre de la saga: «Tom Gates: Festival de genialidades» y los otros 20
    salían todos como «Tom Gates» (02/01/2027)."""
    corto, entero = faq_title(b), display_title(b['titulo']).split('(')[0].strip()
    dice_mas = ':' in entero and any(c.isalpha() for c in entero.split(':', 1)[1])
    return entero if dice_mas and orden_sagas.nombre_serie(corto) == orden_sagas.nombre_serie(saga) else corto


SAGA_FAQ_MAX = 12  # con más entregas la respuesta sería una lista interminable: el orden está en la página de la saga


def saga_completa(entregas):
    """Solo se llama orden de lectura a una lista sin huecos: con el 3 y el 4 a secas parecería que se empieza por el 3."""
    return 1 < len(entregas) <= SAGA_FAQ_MAX and [str(n) for n, _ in entregas] == [str(i) for i in range(1, len(entregas) + 1)]


def orden_de_lectura(entregas, hoy, nombre, mio=None, libro=None):
    """« 1. Uno; 2. Dos (sale el 3 de marzo de 2027).»: las entregas por su nombre; la de esta ficha, con su edición."""
    trozos = []
    for i, e in enumerate(entregas):
        x = libro if i == mio else _entrega(e, hoy)
        sale = '' if is_released(x, hoy) or not x.get('fecha_publicacion') else f' (sale {_on_date(life_date_label(x["fecha_publicacion"]))})'
        trozos.append(f'{e[0]}. {titulo_en_saga(x, nombre)}{sale}')
    return 'Orden de lectura: ' + '; '.join(trozos) + '.'


def author_saga_faq(data, selected, own=None):
    """«¿Cuántos libros son…?» y «… en orden» por cada saga completa del autor: es lo que más se pregunta en Google con
    su nombre (18.000 veces en un mes, 26/12/2026) y la respuesta estaba solo en las portadas. Las tres más largas; la que
    ya responde el texto propio no se repite."""
    hoy, sagas = data_anchor(published_books(data)), {}
    for b in selected:
        if saga := saga_of(data, b):
            sagas[id(saga[1])] = saga
    dichas = [orden_sagas._plain(x['pregunta']) for x in (own or {}).get('faq') or [] if re.search('orden|cuantos', orden_sagas._plain(x['pregunta']))]
    return [(f'¿Cuántos libros son y en qué orden se lee «{nombre}»?', f'En este catálogo son {len(entregas)} libros. ' + orden_de_lectura(entregas, hoy, nombre))
            for nombre, entregas, _ in sorted(sagas.values(), key=lambda s: (-len(s[1]), s[0]))
            if saga_completa(entregas) and not any(orden_sagas.nombre_serie(nombre) in d for d in dichas)][:3]


def saga_faq(b, data):
    """(pregunta, respuesta) con el orden de lectura de la saga; None sin saga o sin números."""
    if data is None or not (saga := saga_of(data, b)):
        return None
    nombre, entregas, mio = saga
    if not entregas[mio][0] or len(entregas) < 2:
        return None
    hoy = ancla_publicados(data)
    answer = f'{titulo_en_saga(b, nombre)} es el libro {entregas[mio][0]} de la saga «{nombre}».'
    titulo = lambda i: titulo_en_saga(b if i == mio else _entrega(entregas[i], hoy), nombre)
    if saga_completa(entregas):
        return (f'¿Cuántos libros son y en qué orden se lee la saga «{nombre}»?',
                answer[:-1] + f', que en este catálogo tiene {len(entregas)}. ' + orden_de_lectura(entregas, hoy, nombre, mio, b))
    # Con un hueco en medio, el vecino es el de este catálogo, no el de la saga: del 8 al 10 falta el 9 (29/12)
    def seguidos(i):
        a, b_ = str(entregas[i][0]), str(entregas[i + 1][0])
        return a.isdigit() and b_.isdigit() and int(b_) == int(a) + 1
    if mio and entregas[mio - 1][0]:
        answer += (' Antes va' if seguidos(mio - 1) else ' El anterior que tenemos en este catálogo es') + f' {titulo(mio - 1)} (libro {entregas[mio - 1][0]}).'
    if mio + 1 < len(entregas) and entregas[mio + 1][0]:
        answer += (' Después,' if seguidos(mio) else ' El siguiente que tenemos en este catálogo es') + f' {titulo(mio + 1)} (libro {entregas[mio + 1][0]}).'
    return f'¿Qué número de la saga «{nombre}» es {titulo_en_saga(b, nombre)}?', answer


def book_faq(b, data=None):
    """Preguntas de la ficha con respuesta en los datos: sin el dato, la pregunta no sale."""
    faq, title = [], faq_title(b)
    if saga := saga_faq(b, data):
        faq.append(saga)
    age = (b.get('edad_recomendada') or '').strip()
    if age:
        faq.append((f'¿Para qué edad es {title}?', 'Es un libro para adultos, según la ficha de Amazon.' if age == 'Adultos'
                    else f'La edad recomendada en Amazon es {age[:1].lower() + age[1:]}.'))
    prices = amazon_prices(b)
    if len(prices) > 1:
        names = [FORMATS[o['formato']].lower() if o['formato'] != 'ebook' else 'Kindle' for o in prices]
        low = min(prices, key=lambda o: o['precio_centimos'])
        low_name = names[prices.index(low)]
        faq.append((f'¿En qué formatos está {title}?', f'En {_spanish_list(names)}. El más barato en Amazon es {low_name}, por {money(low["precio_centimos"])}'
                    + (f' (precio del {fecha_es(low["fecha_verificacion"])})' if low.get('fecha_verificacion') else '') + '.'))
    if included(b, 'ebook'):
        faq.append((f'¿Está {title} en Kindle Unlimited?', 'Sí: Amazon lo ofrecía dentro de Kindle Unlimited, que ahora se llama Kindle+, el '
                    + fecha_es(b['formatos_en_suscripcion']['ebook']) + '. Conviene confirmarlo en su ficha, porque el catálogo cambia.'))
    # «Título + pdf gratis» es la búsqueda de Google con más clics por impresión (7,4 %, 26/12/2026): se contesta con lo legal.
    if (any(o['formato'] == 'ebook' for o in prices) or included(b, 'ebook')) and is_released(b, HOY or site_clock.site_today().isoformat()):
        faq.append((f'¿Se puede leer {title} gratis o en PDF?', 'Aquí no enlazamos copias en PDF. En digital está en Kindle, y Amazon suele dejar leer una muestra gratis antes de comprarlo.'
                    + (' Con Kindle+ (antes Kindle Unlimited) se lee sin pagarlo aparte.' if included(b, 'ebook') else '')
                    + ' En España, tu biblioteca pública puede tenerlo en préstamo gratuito en eBiblio.'))
    if screen := extras_amazon.pregunta(b, title, HOY or site_clock.site_today().isoformat()):
        faq.append(screen)
    if b.get('narradores'):
        long = f' y dura {duracion_texto(b["duracion_audiolibro_min"])}' if b.get('duracion_audiolibro_min') else ''
        faq.append((f'¿Quién narra el audiolibro de {title}?', f'Lo narra{"n" if len(b["narradores"]) > 1 else ""} {_spanish_list(b["narradores"])}{long}.'))
    if acento := acento_audiolibro(b):
        faq.append((f'¿El audiolibro de {title} está en castellano o en español latino?', f'La grabación que enlazamos está en {acento}, según Audible.'
                    + (f' También hay una en castellano, con la voz de {_spanish_list(otra["voces"][:2])}.' if (otra := audiolibro_castellano(b)) else '')))
    if hit := amazon_rating_fresh(b):
        shown, votes, day = rating_facts(hit)
        faq.append((f'¿Qué opinan los lectores de {title}?',
                    f'Tiene una nota media de {shown} sobre 5 en Amazon, con {votes} (dato del {day}).'))
    return faq


def book_faq_html(b, data=None, before='', after=''):
    """Bloque «Preguntas frecuentes» del final: nuestro texto (`before`), lo que responden los datos y lo demás (`after`)."""
    items = before + ''.join(detail_question(q, '<p>' + esc(r) + '</p>') for q, r in book_faq(b, data)) + siguiente_pregunta(b, data) + estuche_pregunta(b, data) + after
    return ficha_preguntas('book-faq', 'Preguntas frecuentes', items)


# Piezas comunes de las fichas de libro, autor y sello (David, 27/12: «que todo utilice más o menos el mismo código»). El
# estilo es el de ficha-libro.css; autor y sello añaden ficha-perfil.css, que solo cargan ellas.
def ficha_preguntas(ident, heading, items):
    """Caja de preguntas frecuentes (bk-preguntas) con `items` ya en HTML (detail_question); vacía si no hay ninguna."""
    return ('<section aria-labelledby="' + ident + '" class="bk-caja catalogue-faq"><h2 id="' + ident + '">' + heading + '</h2><div class="bk-preguntas">'
            + items + '</div></section>') if items else ''


def ficha_migas(items):
    """Ruta de navegación de una ficha; `items` son los <li> ya en HTML."""
    return '<nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol>' + items + '</ol></nav>'


def ficha_cabecera(cover, heading, buy, text):
    """Rejilla de cabecera (bk-firma): imagen, lo esencial (`heading`, dentro del <header>), la caja de compra y el texto."""
    return ('<article class="catalogue-book-layout"><div class="catalogue-cover-panel">' + cover + '</div>'
            '<header class="catalogue-book-heading">' + heading + '</header>' + buy + '<div class="bk-texto">' + text + '</div></article>')


def ficha_pestanas(tabs):
    """Pestañas de la ficha: [(ancla, rótulo)] de las secciones que de verdad se pintan."""
    return '<nav class="bk-pestanas" aria-label="Secciones de la ficha">' + ''.join(f'<a href="#{i}">{t}</a>' for i, t in tabs) + '</nav>'


def boton_amazon(href, text, label):
    """Botón de Amazon de la cabecera (con la etiqueta de afiliado que ya trae `href`). El nombre accesible empieza por el
    texto visible (WCAG 2.5.3); `label` añade lo que el texto no dice."""
    return ('<a class="catalogue-buy-link" href="' + esc(href) + '" target="_blank" aria-label="' + esc(label) + ' (otra pestaña)" rel="sponsored nofollow noopener noreferrer">'
            + esc(text) + ' <span aria-hidden="true">↗</span></a>')


def ficha_seccion(ident, heading, body, cls=''):
    """Bloque a la vista de una ficha de autor o sello."""
    return '<section class="bk-bloque' + (' ' + cls if cls else '') + '" aria-labelledby="' + ident + '"><h2 id="' + ident + '">' + heading + '</h2>' + body + '</section>'


def ficha_fila(ident, heading, body, which, label):
    """Fila deslizante de tarjetas (bk-fila) con las flechas del carrusel de la ficha de libro: mismo marcado y mismo JS
    ([data-related-carousel]). Remate 2 (27/12): en escritorio la sexta tarjeta salía cortada sin nada que dijera que
    había más."""
    body = body.replace('<ul class="catalogue-grid"', '<ul id="' + ident + '-list" tabindex="0" aria-label="' + esc(label) + '" class="catalogue-grid"', 1)
    return ('<section class="bk-bloque bk-fila" data-related-carousel aria-labelledby="' + ident + '"><div class="catalogue-related__head"><h2 id="' + ident + '">'
            + heading + '</h2>' + carousel_controls(ident, which) + '</div>' + body + '</section>')


def ficha_plegada(ident, heading, body, cls=''):
    """Caja plegada (bk-caja): lo que sirve sobre todo a los buscadores (biografía larga, datos, fuentes). El texto va
    entero en el HTML; abrirla no necesita JavaScript."""
    return ('<details class="bk-caja bk-plegada' + (' ' + cls if cls else '') + '"><summary><h2 id="' + ident + '">' + heading + '</h2></summary>'
            '<div class="bk-plegada__cuerpo">' + body + '</div></details>')


def ficha_portada(migas, heading, body, intro=''):
    """<main> de un listado de Recomendaciones (sagas, premios, categorías, novedades…): la misma ruta, el mismo titular y
    los mismos bloques. `migas`: [(rótulo, dirección)] con la página abierta al final; `heading` e `intro`, ya en HTML."""
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in migas[:-1]) + '<li aria-current="page">' + esc(migas[-1][0]) + '</li>'
    return ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs)
            + '<header class="bk-continuacion"><h1>' + heading + '</h1>' + intro + '</header>' + body + '</main>')


FICHA_PORTADAS = 3
FICHA_CANDIDATAS = 12  # un tipo y sus géneros comparten los más vendidos: con margen para no repetir portada


def tarjetas_enlace(items):
    """Listado de enlaces como tarjetas con portadas, el formato del resto de la web (David, 01/01: «sin diseño»).
    `items`: [(dirección, texto, dato, libros)]; de `libros`, por orden de preferencia, salen hasta FICHA_PORTADAS
    portadas que no estén ya en otra tarjeta de la misma lista. El enlace es solo el nombre: el CSS lo extiende a la tarjeta."""
    vistas, out = set(), ''
    for href, text, small, libros in items:
        suyos = [b for b in libros if b['id'] not in vistas and not portada_provisional.es_provisional(b)][:FICHA_PORTADAS]
        vistas.update(b['id'] for b in suyos)
        fotos = ''.join(image(b, True, '64px', 'bk-fichas__img', '') for b in suyos)
        out += ('<li><span class="bk-fichas__portadas" aria-hidden="true">' + fotos + '</span><a href="' + esc(href) + '">' + esc(text)
                + '</a> <small>' + esc(small) + '</small></li>')
    return '<ul class="bk-fichas">' + out + '</ul>'


def mas_vendidos_de(nombre, libros):
    """Los más vendidos de una lista con nombre propio (una categoría), calculados una sola vez por construcción."""
    return una_vez('mas-vendidos-de:' + nombre, (libros,), lambda: best_selling_works(libros, FICHA_CANDIDATAS))


def busca_en_lista(label):
    """Buscador de los índices que son una lista de enlaces (sagas, premios, oficios, categorías): filtra lo que ya está en
    la página (assets/lista-busca.js, solo en estas páginas). Desactivado hasta que carga el JS, como los del catálogo."""
    return ('<div class="catalogue-search-area bk-busca"><label class="catalogue-search"><span class="sr-only">' + esc(label) + '</span><input type="search" maxlength="100" autocomplete="off" placeholder="'
            + esc(label) + '" data-lista-busca disabled></label><p class="bk-busca__estado" role="status" data-lista-estado></p></div><script defer src="/assets/lista-busca.js?v=3"></script>')


BOX_ORDER = ('tapa-dura', 'tapa-blanda', 'bolsillo', 'ebook', 'audiolibro')
# Formatos del filtro y de la ordenación por precio: el bolsillo se compra desde la casilla, no se filtra aparte.
PRICE_FILTER_FORMATS = ('tapa-dura', 'tapa-blanda', 'ebook', 'audiolibro')


def amazon_es(link):
    """Amazon.es en español aunque el navegador tenga otro idioma guardado (el recuadro de compra salía en inglés)."""
    if not link or not re.match(r'https://(www\.)?amazon\.es/', link) or 'language=' in link:
        return link
    return link + ('&' if '?' in link else '?') + 'language=es_ES'


def _trial_tag(o):
    return (parse_qs(urlparse(o.get('url') or '').query).get('tag') or [''])[0]


KINDLE_PLUS = 'Kindle+'  # Amazon le cambió el nombre a Kindle Unlimited; comprobado en su web el 27/12/2026
INCLUDED_DAYS = 45  # Kindle Unlimited cambia: sin volver a verlo en este plazo no se afirma


def included(b, fmt):
    """¿Amazon enseñó hace poco este formato a 0 € con su suscripción (Kindle Unlimited o Audible)?"""
    seen = (b.get('formatos_en_suscripcion') or {}).get(fmt)
    return bool(seen) and (date.fromisoformat(HOY or site_clock.site_today().isoformat()) - date.fromisoformat(seen)).days <= INCLUDED_DAYS


def digital_offer(b, fmt):
    """El Kindle o el audiolibro del libro en Amazon, con precio o sin él; {} si no lo hay o Amazon no lo vende."""
    if fmt in solo_terceros(b):
        return {}
    return next((o for o in b.get('formatos_compra') or [] if o.get('formato') == fmt), {})


@functools.cache
def _acentos_audiolibro():
    ruta = ROOT / 'data/reading-audiolibros.json'
    return json.loads(ruta.read_text(encoding='utf-8')) if ruta.is_file() else {}


ACENTOS_AUDIOLIBRO = {'castellano': 'castellano (español de España)', 'latino': 'español latino'}


def acento_audiolibro(b):
    """«castellano» o «español latino»: la voz del audiolibro que enlazamos, según Audible. Va por el código de Amazon del
    enlace, así que si mañana enlazamos otra grabación el dato deja de salir en vez de mentir. '' si no consta."""
    codigo = re.search(r'/dp/([A-Z0-9]{10})', digital_offer(b, 'audiolibro').get('url') or '')
    return ACENTOS_AUDIOLIBRO.get(_acentos_audiolibro().get(codigo[1]), '') if codigo else ''


@functools.cache
def _audiolibros_castellanos():
    ruta = ROOT / 'data/reading-audiolibros-castellanos.json'
    return json.loads(ruta.read_text(encoding='utf-8')) if ruta.is_file() else {}


def audiolibro_castellano(b):
    """{codigo, voces, minutos} de la grabación en castellano de la misma obra cuando la que enlazamos es la latina
    (28/12: «El Principito» o «Piense y hágase rico» tienen las dos). None si no consta."""
    codigo = re.search(r'/dp/([A-Z0-9]{10})', digital_offer(b, 'audiolibro').get('url') or '')
    otra = _audiolibros_castellanos().get(codigo[1]) if codigo else None
    # 31/12: la carga puede reclasificar la «castellana» como latina (B0CL5CQZB4); entonces no se ofrece.
    if otra and _acentos_audiolibro().get(otra['codigo'], 'castellano') != 'castellano':
        return None
    return otra if otra and acento_audiolibro(b) == ACENTOS_AUDIOLIBRO['latino'] else None


def castellano_enlazado(b, texto):
    """La voz de la grabación en castellano, con enlace a ella en Amazon."""
    otra = audiolibro_castellano(b)
    href = amazon_es('https://www.amazon.es/dp/' + otra['codigo'] + '?tag=' + AUTHOR_TAG)
    return Marca(f'<a href="{esc(href)}" target="_blank" rel="sponsored nofollow noopener noreferrer" data-gc="audiolibro-castellano-ficha">{esc(texto)}'
                 '<span class="sr-only"> (en Amazon, otra pestaña)</span></a>')


def sin_audiolibros_de_otra_lengua(books):
    """Fuera el audiolibro grabado en otra lengua (27/12: «Kenobi», en español, ofrecía la grabación inglesa de Jonathan
    Davis). El fichero de acentos guarda su lengua («en», «pt», «gl») en vez de un acento."""
    ajenos = {k for k, v in _acentos_audiolibro().items() if v not in ACENTOS_AUDIOLIBRO}
    for b in books:
        malos = [o for o in b.get('formatos_compra') or [] if o.get('formato') == 'audiolibro' and ajenos & set(re.findall(r'/dp/([A-Z0-9]{10})', o['url']))]
        if malos and b.get('idioma', 'es') == 'es':
            b['formatos_compra'] = [o for o in b['formatos_compra'] if o not in malos]
            for campo in ('narradores', 'duracion_audiolibro_min'):
                b.pop(campo, None)


def trial_offers(b):
    """{formato: oferta} de lo que se puede leer o escuchar gratis con la prueba de su servicio: el ebook que Amazon enseñó
    hace poco dentro de Kindle+ y el audiolibro que exista. Nada más (David, 27/12: «que Audible solo salga cuando el libro
    tenga audiolibro»). Del 15/12 al 27/12 las dos pruebas salían en todos y parecía que cualquier libro estaba incluido."""
    offers = {'ebook': digital_offer(b, 'ebook') if included(b, 'ebook') else {}, 'audiolibro': digital_offer(b, 'audiolibro')}
    return {f: o for f, o in offers.items() if o and _trial_tag(o)}


def trial_url(fmt, offer):
    tag = _trial_tag(offer)
    return audible_trial_url(offer, tag) if fmt == 'audiolibro' else KINDLE_UNLIMITED_TRIAL + '?tag=' + quote_plus(tag)


def trial_links(b, by_format):
    """Botones «Kindle+» y «Audible» de la ficha (David, 26/12), solo si este libro está en ese servicio (trial_offers).

    Audible abre la prueba de ese título (bonus de 10-15 €); comprarlo va en su casilla de «Formatos y precios». Que la prueba
    se renueva de pago lo dice el nombre accesible, y la afiliación, «Cómo recomendamos», como en el resto de la web."""
    offers = trial_offers(b)
    if not offers:
        return ''
    text = {'ebook': ('ku', 'kindle-unlimited-incluido-ficha', KINDLE_PLUS, 'Incluido: léelo con la prueba gratis'),
            'audiolibro': ('audible', 'audible-prueba-casilla-ficha', 'Audible',
                           f'En {acento.split(" (")[0]}, con la prueba gratis' if (acento := acento_audiolibro(b)) else 'Escúchalo con la prueba gratis')}
    title = 'Léelo o escúchalo gratis' if len(offers) == 2 else 'Léelo gratis' if 'ebook' in offers else 'Escúchalo gratis'
    return (f'<div class="bk-pruebas"><p>{title}</p>' + ''.join(
        f'<a class="bk-prueba bk-prueba--{text[f][0]}" href="{esc(trial_url(f, o))}" target="_blank" rel="sponsored nofollow noopener noreferrer" data-gc="{text[f][1]}"><span><strong>{text[f][2]}</strong> {text[f][3]}'
        '<span class="sr-only"> (suscripción de Amazon que se renueva de pago; otra pestaña)</span></span></a>' for f, o in offers.items()) + '</div>')


PAPER_PAIR = ('tapa-dura', 'tapa-blanda', 'bolsillo')
CARD_PAPER_ROWS = 2


def card_paper_rows(b, by_format, own):
    """[(formato, oferta)] de papel que enseña la tarjeta, como mucho CARD_PAPER_ROWS."""
    rows = []
    for f in PAPER_PAIR:
        o = by_format.get(f)
        if not o and f == own and b.get('amazon_busqueda_isbn'):
            o = {'formato': f, 'url': b['amazon_busqueda_isbn']}
        if o and not (f == 'bolsillo' and not o.get('precio_centimos')):
            rows.append((f, o))
    # Tapas solo con precio (David, 27/12); sin ninguna con precio se queda la de esta edición, «Ver».
    rows = [r for r in rows if r[1].get('precio_centimos')] or rows
    if len(rows) > CARD_PAPER_ROWS:
        # Tarjeta de alto fijo: como mucho dos filas de papel (con Kindle y audiolibro, 4). Se queda la de esta
        # edición y la más barata del resto; la ficha sigue enseñando todas (22/12, tapa dura+blanda+bolsillo).
        keep = sorted(rows, key=lambda r: (r[0] != own, r[1].get('precio_centimos') or 10**9))[:CARD_PAPER_ROWS]
        rows = [r for r in rows if r in keep]
    return rows


def card_offers(b):
    """Ofertas con precio que enseña la tarjeta del catálogo: las de papel que caben y las digitales. Es lo que cuenta
    la comprobación de insignias de descuento (22/12: con el tope de filas de papel desaparecían 6 insignias de tapas
    descartadas y la comprobación, que contaba todas las ofertas, tumbaba la carga)."""
    by_format = {o['formato']: o for o in purchase_formats(b)}
    return ([o for _, o in card_paper_rows(b, by_format, b.get('formato_edicion'))]
            + [by_format[f] for f in BOX_ORDER if f not in PAPER_PAIR and f in by_format])


def paper_pair_cell(b, by_format, own, anchor):
    """Tarjeta, papel: una fila por tapa (dura, blanda), etiqueta a la izquierda y precio a la derecha, como Kindle o
    Audible. Sin ninguna, no hay fila. Cada precio es un enlace con su `data-purchase-format` (David, 15/12, móvil de 390 px)."""
    cells = []
    for f, o in card_paper_rows(b, by_format, own):
        price = money(o['precio_centimos']) if o.get('precio_centimos') else 'Ver'
        found = price_discount(b, o, anchor) if anchor and o.get('fecha_verificacion') else None
        badge = f' <em class="catalogue-format__off"{offer_checked_attr(o)}>-{found[1]} %</em>' if found else ''
        said = f', {found[1]} % de descuento sobre {money(found[0])}' if found else ''
        cells.append(f'<li data-cell-format="{f}"><a class="catalogue-format" data-purchase-format="{f}" href="{esc(amazon_es(o["url"]))}" target="_blank" rel="sponsored nofollow noopener noreferrer"><span>{FORMATS[f]}</span> <strong>{price}{badge}</strong><span class="sr-only">{said} (otra pestaña)</span></a></li>')
    # Una fila por tapa, como Kindle y Audiolibro (etiqueta a la izquierda, precio a la derecha). En dos columnas
    # dejaban un hueco y el precio no se alineaba con el de las otras filas (David 20/12).
    return ''.join(cells)


def book_tag(b, by_format):
    """Etiqueta de afiliado del propio libro (la de cualquiera de sus enlaces de compra); '' si no hay."""
    for raw in [o.get('url') for o in by_format.values()] + [b.get('amazon_busqueda_isbn'), b.get('url_amazon_afiliada')]:
        if tag := _trial_tag({'url': raw}):
            return tag
    return ''


def card_trial_cell(f, o, incluido=False, menos=None, compra=True):
    """Fila de la tarjeta para el libro que está en Kindle+ o tiene audiolibro: abre la prueba. Con precio guarda la compra en
    data-buy-*: en la vista Kindle o Audiolibros el JS pone dos filas, lo que cuesta comprarlo y lo que cuesta con la
    suscripción (data-socio: «Incluido» o, en Audible, el precio de socio)."""
    name, gc = (KINDLE_PLUS, 'kindle-unlimited-prueba-tarjeta') if f == 'ebook' else ('Audible', 'audible-prueba-casilla-tarjeta')
    price = money(o['precio_centimos']) if o.get('precio_centimos') else ''
    socio = 'Incluido' if incluido else money(precio_socio(o['precio_centimos'])) if f == 'audiolibro' and price else ''
    extra = f' data-socio="{socio}"' if socio else ''
    if compra:
        extra += f' data-purchase-format="{f}" data-buy-href="{esc(amazon_es(o["url"]))}" data-buy-price="{price or "Ver precio"}"'
    if menos:
        extra += f' data-buy-papel="{menos}"' + offer_checked_attr(o)  # el JS pinta el ahorro y caduca con su precio
    what = 'el ebook' if f == 'ebook' else 'el audiolibro'
    alt = f' <em class="catalogue-format__o" aria-hidden="true">o {price}</em>' if price and compra else ''
    return (f'<li data-cell-format="{f}"><a class="catalogue-format is-trial" data-trial-format="{f}"{extra} data-gc="{gc}" href="{esc(trial_url(f, o))}" '
            f'target="_blank" rel="sponsored nofollow noopener noreferrer"><span>{name}</span> <strong>Prueba gratis{alt}</strong>'
            f'<span class="sr-only"> (suscripción de Amazon que se renueva de pago{f"; {what} cuesta {price}" if price else ""}; otra pestaña)</span></a></li>')


def format_box(b, compact=False, anchor=None, trial=True):
    """Los cuatro formatos siempre en el mismo orden.

    Precio de Amazon cuando el barrido lo comprobó. El formato de esta edición (ISBN) existe siempre: sin precio
    comprobado lleva a la búsqueda por ISBN. Los demás formatos sin comprobar no se marcan como «no disponible»
    (que el barrido no los encontrase no prueba que no existan): se ofrecen como búsqueda en su sección de Amazon.
    """
    by_format = {o['formato']: o for o in purchase_formats(b)}
    main = None if compact else primary_format(b)
    own = b.get('formato_edicion')
    trials = trial_offers(b) if compact else {}
    papel_con_precio = any(by_format[f].get('precio_centimos') for f in PAPER_PAIR if f in by_format)
    cells = []
    for f in BOX_ORDER:
        if compact and f in PAPER_PAIR:
            if f == PAPER_PAIR[0]:
                cells.append(paper_pair_cell(b, by_format, own, anchor))
            continue
        o = by_format.get(f)
        if not o and f == own and b.get('amazon_busqueda_isbn'):
            o = {'formato': f, 'url': b['amazon_busqueda_isbn']}
        # Como en la tarjeta: una tapa sin precio solo sale si ninguna lo tiene, y el bolsillo nunca. El bolsillo de «El
        # palacio del agua» repetía «Tapa blanda: Ver precio» junto a sus 11,35 € (27/12).
        if o and f in PAPER_PAIR and not o.get('precio_centimos') and (f == 'bolsillo' or papel_con_precio):
            o = None
        # Con un descuento vigente se enseña el precio rebajado: el filtro de ofertas promete esa insignia.
        rebaja = o and anchor and o.get('fecha_verificacion') and price_discount(b, o, anchor)
        if compact and f in trials and not rebaja:
            cells.append(card_trial_cell(f, trials[f], included(b, f), ahorro_papel(b, trials[f], anchor)))
        elif o:
            price = money(o['precio_centimos']) if o.get('precio_centimos') else 'Ver precio'
            found = price_discount(b, o, anchor) if anchor and o.get('fecha_verificacion') else None
            # Porcentaje rojo junto al precio; el navegador lo muestra solo si la comprobación sigue vigente.
            badge = f' <em class="catalogue-format__off"{offer_checked_attr(o)}>-{found[1]} %</em>' if found else ''
            said = f', {found[1]} % de descuento sobre {money(found[0])}' if found else ''
            menos = None if found else ahorro_papel(b, o, anchor)
            if menos:
                badge = f' <em class="catalogue-format__papel"{offer_checked_attr(o)}>-{menos} % que en papel</em>'
            cells.append(f'<li data-cell-format="{f}"><a class="catalogue-format{" is-primary" if f == main else ""}" data-purchase-format="{f}" href="{esc(amazon_es(o["url"]))}" target="_blank" rel="sponsored nofollow noopener noreferrer"><span>{FORMATS[f]}</span> <strong>{price}{badge}</strong><span class="sr-only">{said} en Amazon (otra pestaña)</span></a></li>')
            # Rebajado y además en Kindle+: las dos cosas (28/12; la rebaja escondía que se puede leer gratis).
            if compact and f == 'ebook' and f in trials:
                cells.append(card_trial_cell(f, trials[f], included(b, f), compra=False))
    # La película, la serie o la banda sonora del libro (David, 27/12): una fila, solo donde la hay. Sin slug no hay ficha
    # a la que llevar «Reparto y datos» (tarjetas sueltas de las pruebas: KeyError desde #3649).
    if compact:
        cells.append(extras_amazon.fila_tarjeta(b, book_tag(b, by_format), HOY or site_clock.site_today().isoformat(), url(b) if b.get('slug') else ''))
    if compact:
        # The enclosing region already names Amazon; retain format, price and new-tab hint.
        cells = [cell.replace(' en Amazon (otra pestaña)', ' (otra pestaña)').replace(' comprobado en Amazon</span>', ' comprobado</span>') for cell in cells]
    heading = '' if compact else '<h2>Formatos y precios</h2>'
    trial_html = '' if compact or not trial else trial_links(b, by_format)
    # En la tarjeta no es una región: con 20 tarjetas por página salían 20 landmarks con el mismo nombre (axe landmark-unique)
    # y la lista de regiones del lector de pantalla quedaba inservible. Es un grupo con el título del libro; en la ficha sigue siendo la región.
    if compact:
        return (f'<div class="catalogue-formats catalogue-formats--card" role="group" aria-label="Formatos y precios de {esc(display_title(b["titulo"]))} en Amazon">'
                '<ul>' + ''.join(cells) + '</ul>' + trial_html + '</div>')
    listado = '<ul>' + ''.join(cells) + '</ul>' if cells else ''
    return f'<section class="catalogue-formats" id="formatos" aria-label="Formatos y precios en Amazon">{heading if cells else ""}{listado}</section>' + trial_html


def languages_box(b):
    """Ediciones en otros idiomas, detrás de «Ver en Amazon»: con los 11 idiomas de «Coraline» el botón se salía de la
    primera pantalla del móvil (918 px de 900, 26/12). La clase de los formatos le da el mismo aspecto que tenía dentro."""
    html = idiomas_libro.en_ficha(b, book_tag(b, {o['formato']: o for o in purchase_formats(b)}))
    return f'<section class="catalogue-formats" aria-label="Ediciones en otros idiomas">{html}</section>' if html else ''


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


# Importado (tests, QA) manda el mismo día fijado que en la construcción: el sitio de la puerta se genera con
# CATALOGO_HOY y un render en proceso sin él tomaba el día de los datos y discrepaba al cruzar medianoche (23/12).
HOY = dia_del_despliegue(None, os.environ)


def data_anchor(books):
    """Fecha de referencia: el día del despliegue (`--hoy`) o, sin él, la derivada de los datos (no del reloj).
    Así el portal cambia de día aunque una noche no haya carga, y la salida sigue siendo determinista."""
    if HOY:
        return HOY
    # Una vez por lista: cada ficha de sello la pide varias veces y releía los 31.000 libros (la carga no fija HOY).
    return una_vez('ancla', (books,), lambda: max((b.get('fecha_actualizacion') or b.get('fecha_verificacion') or '' for b in books), default=''))


def ancla_publicados(data):
    """data_anchor() de los libros publicados, una vez por catálogo: autores, sagas y fichas la piden en cada página."""
    return cached(data, 'anchor', lambda: data_anchor(published_books(data)))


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
             *(f'- {FORMAT_PAGES[f]["h1"]}: {SITE}{FORMAT_PAGES[f]["url"]}' for f in FORMAT_PAGES if format_page_books(books, f)),
             *([f'- Libros por categoría, con novedades y próximos lanzamientos ({len(pages)}): {SITE}{CATEGORIES_BASE}'] if (pages := category_pages(data, books)) else []),
             *(f'  - {c["title"]} ({len(c["libros"])}): {SITE}{c["link"]}' for c in pages),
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
    formats = HEADING_FORMATS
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
                   b.get('numero_paginas') and etiqueta_paginas(b['numero_paginas']), b.get('isbn13') and 'ISBN ' + b['isbn13']]
        edition = '. '.join(f.rstrip('.') for f in edition if f)
        facts = llms_authors(b['autores'], max(40, LLMS_FACTS_END - len(head) - len(edition) - 4)) + '. ' + edition
        age = b.get('edad_recomendada') or ', '.join(c['nombre'] for c in cats if c['tipo'] == 'edad')
        extras = [label + ': ' + ', '.join(names) for label, tipo in (('Género', 'genero'),)
                  if (names := [c['nombre'] for c in amazon_genres(b)] or [c['nombre'] for c in cats if c['tipo'] == tipo])] + [age and 'Edad: ' + age]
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


def fecha_corta(b):
    """«30 sep 2026»: la fecha de la tarjeta cuando la larga no cabe junto a la nota (columnas estrechas)."""
    return re.sub(r'([a-z]{3})[a-z]*', r'\1', publication_date_label(b).replace(' de ', ' '))


def edition_date_html(b):
    """Fecha de la edición (no la de publicación original) en <time datetime>, con la misma precisión que el dato."""
    label = publication_date_label(b)
    when = b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial') or str(b.get('anio_publicacion') or '')
    return f'<time datetime="{esc(when)}">{esc(label)}</time>' if label and when else esc(label)


def age_order(c):
    """Adultos y Juvenil primero; después las franjas de edad de menor a mayor («De 0 a 3» antes que «A partir de 4»)."""
    if c['id'] in ('adultos', 'juvenil'):
        return (0 if c['id'] == 'adultos' else 1, 0, 0)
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


def out_by_anchor(b, anchor):
    """¿Ya ha salido el libro en la fecha de los datos? Mismo criterio que el JS (hasReleased) al hidratar."""
    lower = b.get('fecha_publicacion') or ''
    if not lower and (month := b.get('fecha_publicacion_parcial')):
        lower = month + '-01'
    if not lower and b.get('anio_publicacion'):
        lower = f"{b['anio_publicacion']}-01-01"
    return not (lower and anchor and lower > anchor)


def in_default_view(b, anchor, group):
    """¿Sale el libro en la vista por defecto del catálogo? Mismo criterio que el JS al hidratar: el recuento y las
    casillas del HTML estático deben coincidir con los de la vista cargada (salía 27.758 al entrar y 25.863 tras
    marcar y desmarcar una casilla, David 20/12). Fuera quedan los próximos, los libros sin portada real (siguen con
    su ficha y vuelven solos cuando llega la portada). Todos los tipos de libro salen mezclados (David, 21/12): las
    casillas «Solo mostrar» (SHOW_ONLY_GROUPS) acotan, no ocultan nada por defecto."""
    return out_by_anchor(b, anchor) and not portada_provisional.es_provisional(b)


# Filtros por las categorías de Amazon (David, 22/12; árbol D6, 23/12, ADR 0012): Tipo de libro (la fila de arriba)
# > Género > Subgénero > Sub-subgénero, dependientes entre sí. Los datos los prepara scripts/amazon_rutas_catalogo.py
# a partir del barrido de las categorías de Amazon y de config/generos-jerarquia.json; sin el fichero, el catálogo
# sigue con los filtros de antes. Las claves de faceta son las de antes por compatibilidad con las casillas y los
# enlaces (#grande=…&tipo=…): «grande» es el tipo de libro, «tipo» el género, «gen» el subgénero y «sub» el resto.
AMAZON_ROUTES_PATH = ROOT / 'data' / 'reading-amazon-rutas.json'
ROUTE_FACETS = ('tipo', 'gen', 'sub', 'grande')
ROUTE_LABELS = {'grande': 'Tipo de libro', 'tipo': 'Género', 'sub': 'Sub-subgénero', 'gen': 'Subgénero'}
# Tramo de edad de cada libro de Infantil y juvenil (primer nivel de ese tipo): lo fija validate (set_route_ages),
# por donde pasa toda forma de pintar, para que las rutas y las tarjetas de todas las páginas usen los mismos números.
ROUTE_AGES: dict = {}
# Migas de Amazon de cada libro (`categorias_amazon`, David 22/12): la regla de entrada de amazon_rutas_catalogo
# (aplicar_migas) las convierte en rutas al construir, sin esperar a regenerar el JSON con otro barrido.
ROUTE_MIGAS: dict = {}
# Géneros de antes de cada libro: solo para dar categoría de Amazon a los que aún no la tienen (24/12: 4.344 libros sin
# ninguna no salían en los filtros). La fija validate, como las edades y las migas.
ROUTE_GENRES: dict = {}
# Público infantil o juvenil de cada libro según su grupo antiguo (book_group): los que Amazon pone solo en categorías
# de adultos reciben además la ruta de Infantil y juvenil (amazon_rutas_catalogo.aplicar_infantil, 24/12).
ROUTE_CHILDREN: dict = {}
# Título de cada libro: el sello escribe a veces la colección («(Manga Shonen)») y coherencia_clasificacion la usa.
ROUTE_TITLES: dict = {}


def set_route_genres(data, books=()):
    genres = {}
    for r in data['libro_categorias']:
        genres.setdefault(r['libro_id'], set()).add(r['categoria_id'])
    index = category_index(data) if books else None
    children = {b['id']: p for b in books
                if (p := amazon_rutas_catalogo.publico_infantil(book_group(categories(data, b, index), b), b.get('edad_recomendada') or ''))}
    if genres != ROUTE_GENRES or children != ROUTE_CHILDREN:
        ROUTE_GENRES.clear()
        ROUTE_GENRES.update(genres)
        ROUTE_CHILDREN.clear()
        ROUTE_CHILDREN.update(children)
        amazon_routes.cache_clear()


def set_route_ages(books):
    """Edad recomendada de cada libro (ficha de Amazon o editorial) para el primer nivel de Infantil y juvenil; sin
    ella, la que dicen su título o su sinopsis (edad_de_texto) o su colección (edad_de_coleccion). Sin ninguna, «Edad sin
    indicar».
    Fija también las migas de Amazon (ROUTE_MIGAS) y los títulos (ROUTE_TITLES): todo depende de los libros validados."""
    jer = generos_jerarquia.Jerarquia()
    ages = {b['id']: age for b in books if (age := b.get('edad_recomendada') or jer.edad_de_texto(b) or jer.edad_de_coleccion(b))}
    migas = {b['id']: list(b['categorias_amazon']) for b in books if b.get('categorias_amazon')}
    titles = {b['id']: b.get('titulo') or '' for b in books}
    if ages != ROUTE_AGES or migas != ROUTE_MIGAS or titles != ROUTE_TITLES:
        ROUTE_TITLES.clear()
        ROUTE_TITLES.update(titles)
        ROUTE_AGES.clear()
        ROUTE_AGES.update(ages)
        ROUTE_MIGAS.clear()
        ROUTE_MIGAS.update(migas)
        amazon_routes.cache_clear()


def route_is_season(slug, name):
    """Las temporadas no son filtro (David, 08/11 y 17/12). Amazon sí las tiene como categoría
    («Halloween», «Navidad»…), así que se quitan de las facetas con los mismos patrones que reading_taxonomy.SEASONS."""
    import reading_taxonomy
    plain = unicodedata.normalize('NFKD', f'{slug.replace("-", " ")} {name}'.lower())
    plain = ''.join(c for c in plain if not unicodedata.combining(c))
    return any(slug == sid or (rx and re.search(rx, plain)) for sid, _n, _d, rx in reading_taxonomy.SEASONS)


@functools.cache
def amazon_routes():
    """Rutas de Amazon compactadas para la página: nombres por faceta (alfabéticos; los grandes, en su orden fijo)
    y cada ruta como índices «tipo|género|sub,sub|grande,grande». Las tarjetas llevan los números de sus rutas."""
    if not AMAZON_ROUTES_PATH.exists():
        return None
    raw = amazon_rutas_catalogo.aplicar_migas(json.loads(AMAZON_ROUTES_PATH.read_text(encoding='utf-8')), ROUTE_MIGAS)
    raw = amazon_rutas_catalogo.aplicar_equivalencias(raw, ROUTE_GENRES)
    raw = coherencia_clasificacion.aplicar(raw, ROUTE_TITLES)  # ADR 0013: lo que Amazon coloca donde no es
    raw = route_ages(amazon_rutas_catalogo.aplicar_infantil(raw, ROUTE_CHILDREN))
    names = {k: sorted(((s, t) for s, t in raw['nombres'][k].items() if not route_is_season(s, t)), key=lambda item: genre_sort_key(item[1]))
             for k in ('tipo', 'gen', 'sub')}
    names['grande'] = [tuple(g) for g in raw['grandes']]
    pos = {k: {slug: i for i, (slug, _n) in enumerate(names[k])} for k in ROUTE_FACETS}
    routes, values = [], []
    for text in raw['rutas']:
        parts = dict(zip(ROUTE_FACETS, text.split('|')))
        own = {k: [s for s in (parts.get(k) or '').split(',') if s in pos[k]] for k in ROUTE_FACETS}
        values.append(own)
        routes.append('|'.join(','.join(str(pos[k][s]) for s in own[k]) for k in ROUTE_FACETS))
    books = {bid: [i for i in idx if 0 <= i < len(routes)] for bid, idx in raw['libros'].items()}
    # «heredadas»: libros cuya ruta sale de sus categorías de antes (sin migas ni barrido de Amazon), para quien la use.
    return {'names': names, 'routes': routes, 'values': values, 'books': books, 'order': raw.get('orden') or {},
            'heredadas': frozenset(raw.get('heredadas') or ()), 'principal': raw.get('principal') or {}}


def route_ages(raw):
    """Infantil y juvenil agrupa primero por edad (David, D6): en sus rutas el primer nivel (Infantil o Juvenil, el
    departamento de Amazon) se cambia por el tramo de edad del libro; sin edad recomendada, el del departamento.
    Solo se crean las rutas que usa algún libro, en un orden fijo (el de los datos)."""
    jer = generos_jerarquia.Jerarquia()
    edad = jer.cfg.get('edad') or {}
    tipo_edad = edad.get('tipo')
    if not tipo_edad:
        return raw
    bands = jer.bandas()
    dept_name = raw['nombres'].get('tipo', {})
    is_age = lambda text: text.split('|')[3:4] == [tipo_edad]
    # Las rutas sin edad conservan su orden; detrás, las de edad (departamento → tramo) según aparecen.
    routes = [t for t in raw['rutas'] if not is_age(t)]
    index = {t: i for i, t in enumerate(routes)}
    libros = {}
    for bid, idx in raw['libros'].items():
        out = []
        for i in idx:
            if not 0 <= i < len(raw['rutas']):
                continue
            text = raw['rutas'][i]
            if is_age(text):
                parts = text.split('|')
                text = '|'.join([jer.banda_edad(ROUTE_AGES.get(bid, ''), dept_name.get(parts[0], ''))] + parts[1:])
            if text not in index:
                index[text] = len(routes)
                routes.append(text)
            if index[text] not in out:
                out.append(index[text])
        libros[bid] = out
    used = {t.split('|')[0] for t in routes}
    nombres = dict(raw['nombres'])
    nombres['tipo'] = {**{s: t for s, t in nombres.get('tipo', {}).items() if s in used}, **{b['slug']: b['nombre'] for b in bands if b['slug'] in used}}
    return {**raw, 'rutas': routes, 'libros': libros, 'nombres': nombres, 'orden': {'tipo': [b['slug'] for b in bands]}}


def book_routes(b):
    data = amazon_routes()
    return data['books'].get(b['id'], []) if data else []


# Tipos de libro que ya son un género para quien lee («Poesía», «Cocina»): su etiqueta es el tipo, no lo que cuelga de él.
GENRE_IS_TYPE = ('comic-y-manga', 'infantil-y-juvenil', 'poesia', 'teatro', 'cocina')
VAGUE_GENRES = amazon_rutas_catalogo.VAGUE_GENRES
CARD_TAG_CHARS = 34


def ordered_routes(b):
    """Rutas del libro como {grande, tipo, gen, sub}, de la principal a la menos: el tipo y el género que más se repiten,
    con los cajones detrás. Una sola regla para la tarjeta, la ficha, la miga y los datos estructurados."""
    data = amazon_routes()
    return amazon_rutas_catalogo.ordenar([v for i in book_routes(b) if (v := data['values'][i])['grande']],
                                         (data or {}).get('principal', {}).get(b['id'], ''))


def _route_chip(level, slug, trail):
    names = _route_names()
    return {'tipo': 'genero', 'id': slug, 'nombre': names[level][slug],
            'href': '/recomendaciones/#' + '&'.join(f'{k}={s}' for k, s in trail),
            'ruta': (trail[0][1], trail[1][1] if len(trail) > 1 else None)}


def _route_names():
    data = amazon_routes()
    if 'por_slug' not in data:  # una vez por construcción: por tarjeta eran 24 s con 28.000 libros
        data['por_slug'] = {k: dict(names) for k, names in data['names'].items()}
    return data['por_slug']


def amazon_genres(b):
    """Géneros del libro con los nombres de Amazon, del principal al menos, con la forma de las categorías ({tipo, id,
    nombre, href}): lo que cuentan las páginas de autor y de sello. [] sin rutas."""
    out = {}
    for v in ordered_routes(b) if amazon_routes() else ():
        grande, genre = v['grande'][0], (v['tipo'] or [None])[0]
        if genre and grande not in GENRE_IS_TYPE:
            out.setdefault(genre, _route_chip('tipo', genre, [('grande', grande), ('tipo', genre)]))
        else:
            out.setdefault(grande, _route_chip('grande', grande, [('grande', grande)]))
    if len(out) > 1:
        out.pop('universitarios', None)
    return list(out.values())


def card_genres(b, limit=None):
    """Etiquetas de la tarjeta (David, 24/12: las de Amazon, no las de antes): la categoría principal y lo que la concreta;
    si sobra sitio, la siguiente. La edad no va: la sugiere la portada. [] sin rutas."""
    out = {}
    for v in ordered_routes(b) if amazon_routes() else ():
        grande = v['grande'][0]
        trail = [('grande', grande)]
        if grande in GENRE_IS_TYPE:
            out.setdefault(grande, _route_chip('grande', grande, trail))
        for level in ('tipo', 'gen'):
            if not v[level]:
                break
            slug = v[level][0]
            trail = trail + [(level, slug)]
            if not (level == 'tipo' and grande == 'infantil-y-juvenil'):
                out.setdefault(slug, _route_chip(level, slug, trail))
        if len(trail) == 1:
            out.setdefault(grande, _route_chip('grande', grande, trail))
    chips = list({c['nombre'].casefold(): c for c in reversed(out.values())}.values())[::-1]
    # Un nombre secundario muy largo («Guías de estilos personales y estilos de vida») se queda para la ficha.
    return (chips[:1] + [c for c in chips[1:] if len(c['nombre']) <= CARD_TAG_CHARS])[:limit or CARD_TAGS]


def card_tags(b, cats):
    chips = card_genres(b)
    if not chips:
        return tags(cats, compact=True)
    family = genre_attr(cats)
    return ('<ul class="catalogue-tags catalogue-tags--compact">'
            + ''.join(f'<li><a href="{esc(c["href"])}"{family}>{esc(c["nombre"])}</a></li>' for c in chips) + '</ul>')


def category_links(data, books):
    """Enlace rastreable de cada categoría de Amazon con página propia: {(tipo, género|None): url}."""
    def compute():
        nodes = {}
        for t in amazon_categories(data, books):
            for n in (t, *t['generos']):
                if '#' not in n['link']:
                    nodes[(t['slug'], n['slug'] if n is not t else None)] = n['link']
        return nodes
    return cached(data, 'category_links', compute)


def nombre_en_ficha(slug, nombre):
    """Nombre de un tramo de edad dentro de la ficha de un libro. «Juvenil (desde 12 años)» explica el tramo en su página y
    en los filtros, pero en la ficha de un libro marcado desde 16 años contradecía su propia edad."""
    return nombre.split(' (')[0] if slug == 'edad-juvenil' else nombre


def book_trail(b, data, books):
    """Miga de la ficha entre «Libros recomendados» y el título: tipo de libro y género de su categoría principal, solo los
    que tienen página (nunca un fragmento ni un 404)."""
    routes = ordered_routes(b) if amazon_routes() else []
    if not routes:
        return []
    names, links = _route_names(), category_links(data, books)
    grande, genre = routes[0]['grande'][0], (routes[0]['tipo'] or [None])[0]
    trail = [(names['grande'][grande], links.get((grande, None)))]
    if genre:
        trail.append((nombre_en_ficha(genre, names['tipo'][genre]), links.get((grande, genre))))
    seen, out = set(), []
    for label, href in trail:
        if href and href not in seen:
            seen.add(href)
            out.append((label, href))
    return out


def schema_genres(b):
    """`genre` del JSON-LD: los géneros y subgéneros de Amazon del libro, sin edades ni repetidos."""
    names, out = (_route_names(), []) if amazon_routes() else ({}, [])
    for v in ordered_routes(b) if names else ():
        levels = ('grande', 'gen') if v['grande'][0] == 'infantil-y-juvenil' or not v['tipo'] else ('tipo', 'gen')
        if v['grande'][0] in GENRE_IS_TYPE and levels[0] == 'tipo':
            levels = ('grande', 'tipo', 'gen')
        out += [names[k][s] for k in levels for s in v[k]]
    return list(dict.fromkeys(out))


def amazon_tags(b, limit=None, links=None):
    """Etiquetas de la ficha: solo categorías de Amazon (David, 22/12 y 24/12): tipo, géneros y subgéneros del libro, con la
    principal delante. Cada una enlaza a su página si la tiene (`links`, category_links)
    y, si no, al catálogo con ese camino marcado (#grande=…&tipo=…). Vacío si el libro no tiene rutas."""
    if not amazon_routes():
        return ''
    levels, names = ('grande', 'tipo', 'gen', 'sub'), _route_names()
    pages = links or {}
    chips, seen = [], set()
    for v in ordered_routes(b):
        trail = []
        for k in levels:
            slugs = [s for s in v[k] if s in names[k]]
            if not slugs:
                break
            for s in slugs:
                label = nombre_en_ficha(s, names[k][s])
                # «Edad sin indicar» sirve para filtrar; en la ficha no dice nada y se contradecía con «A partir de 9 años».
                if label.casefold() not in seen and not label.casefold().endswith('sin indicar'):
                    seen.add(label.casefold())
                    page = (pages.get((s, None)) if k == 'grande' else pages.get((v['grande'][0], s)) if k == 'tipo'
                            else None)
                    href = page or '/recomendaciones/#' + '&'.join(f'{kk}={ss}' for kk, ss in trail + [(k, s)])
                    chips.append((levels.index(k), f'<li><a href="{esc(href)}">{esc(label)}</a></li>'))
            trail.append((k, slugs[0]))
    if not chips:
        return ''
    chips.sort(key=lambda item: item[0])
    return '<ul class="catalogue-tags" data-amazon-tags>' + ''.join(html for _lvl, html in chips[:limit]) + '</ul>'


def route_facet_keys(b):
    """Valores de las facetas de Amazon de un libro (la unión de todas sus rutas), para los recuentos iniciales."""
    data = amazon_routes()
    if not data:
        return set()
    return {(k, s) for i in book_routes(b) for k in ROUTE_FACETS for s in data['values'][i][k]}


def route_filters(counts):
    """Los cuatro grupos de casillas de Amazon y sus datos. Las casillas las crea reading-catalogue.js a partir del
    JSON (1.500 subgéneros en HTML doblaban el peso de la página); el filtro sin JavaScript ya no funcionaba."""
    data = amazon_routes()
    if not data:
        return ''
    n = (lambda k, s: counts.get((k, s), 0)) if counts is not None else (lambda k, s: 0)
    payload = {'names': {k: [[s, t, n(k, s)] for s, t in data['names'][k]] for k in ROUTE_FACETS}, 'routes': data['routes'], 'orden': data['order']}
    script = '<script type="application/json" data-catalogue-routes>' + json.dumps(payload, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c') + '</script>'
    group = lambda k, label, extra='': (f'<details class="catalogue-facet" data-facet-group="{k}" data-route-facet{extra}><summary>{esc(label)} <small data-facet-selected></small></summary>'
                                       '<div class="catalogue-facet__options"></div></details>')
    # Tipo, Género y Subgénero se ven en el panel (David, 23/12: #2701 los sacó y el panel se quedó sin ellos). Son las
    # mismas casillas que lee la cascada de arriba, así que elegir en uno marca el otro sin lógica duplicada. Solo el
    # grupo grande queda fuera de escena: su mando es la fila de botones de arriba.
    off = ' data-facet-offstage hidden'
    return script + group('tipo', ROUTE_LABELS['tipo']) + group('gen', ROUTE_LABELS['gen']) + group('sub', ROUTE_LABELS['sub']) + group('grande', ROUTE_LABELS['grande'], off)


# Facetas que el panel de filtros tiene que enseñar siempre (David, 23/12): con rutas de Amazon, Tipo/Género/Subgénero;
# sin ellas, el «Tipo de libro» de antes. Un cambio que las deje ocultas tumba la construcción, no llega a producción.
PANEL_REQUIRED = {True: ('tipo', 'gen', 'sub'), False: ('grupo',)}


def visible_facet_groups(facets):
    """Claves de los grupos de casillas del panel que no están ocultos ni fuera de escena."""
    return {m.group(1) for m in re.finditer(r'<details class="catalogue-facet" data-facet-group="([\w-]+)"([^>]*)>', facets)
            if not re.search(r'\b(hidden|data-facet-offstage)\b', m.group(2))}


def check_panel_facets(facets, routes_on):
    missing = [k for k in PANEL_REQUIRED[routes_on] if k not in visible_facet_groups(facets)]
    if missing:
        raise RuntimeError('El panel de filtros se queda sin ' + ', '.join(missing) + ': tienen que verse, no solo la cascada')


def top_row_groups(grandes):
    """Los 8 grupos fijos de arriba (maqueta 4, David 23/12): [(nombre, [tipos])] en el orden de
    `fila_arriba` de config/generos-jerarquia.json, solo con los tipos que hay en los datos. Un tipo que la
    configuración no ponga en ningún grupo sale como grupo propio al final: ningún libro se queda sin botón."""
    known = [s for s, _t in grandes]
    names = dict(grandes)
    rows, seen = [], set()
    for g in generos_jerarquia.cargar().get('fila_arriba') or ():
        tipos = [t for t in g['tipos'] if t in names and t not in seen]
        seen.update(tipos)
        if tipos:
            rows.append((g['nombre'], tipos))
    return rows + [(names[s], [s]) for s in known if s not in seen]


def route_chips(counts, categories=()):
    """Fila de grupos arriba (David, 22/12: «para vagos»; maqueta 4, 23/12: 8 grupos fijos). Cada botón marca el
    primer tipo de su grupo (la casilla oculta del grupo «grande» del panel); los demás tipos del grupo (Poesía y
    Teatro en Novela) van en `data-route-siblings` y la cascada los ofrece como hijos del grupo.
    Fila 004 (jefe 24/12, por delegación de David): sin scroll lateral, como mucho 2 líneas (reading-catalogue.js
    esconde los que no caben) y un último chip «Ver todas» que abre la hoja con las categorías que tienen página,
    enlaces <a href> rastreables sin JS."""
    data = amazon_routes()
    if not data:
        return ''
    has = lambda s: counts is None or counts.get(('grande', s), 0)
    items = ''
    for name, tipos in top_row_groups(data['names']['grande']):
        live = [t for t in tipos if has(t)]
        if not live:
            continue
        siblings = f' data-route-siblings="{esc(" ".join(live[1:]))}"' if len(live) > 1 else ''
        items += (f'<label class="catalogue-show-only__item"><input type="checkbox" value="{esc(live[0])}" data-show-only data-facet-for="grande"'
                  f'{siblings} data-route-group="{esc(name)}" disabled><span>{esc(name)}</span></label>')
    if not items:
        return ''
    sheet = category_sheet(categories)
    more = ('<button type="button" class="catalogue-show-only__item catalogue-show-only__all" data-genres-open aria-haspopup="dialog" '
            'aria-expanded="false">Ver todas</button>') if sheet else ''
    row = f'<fieldset class="catalogue-show-only catalogue-show-only--grandes" data-catalogue-show-only><legend class="sr-only">Tipo de libro</legend>{items}{more}</fieldset>'
    return f'<div class="quick-genres quick-genres--rutas">{row}{sheet}</div>' if sheet else row


ELEGIR_JS = '/assets/catalogue-elegir.mjs?v=1'
# Los grupos que se pueden quitar a la vista (David, 02/01); el resto, en «Ver más».
HIDE_ROW = (('Novela', 'novela'), ('Cómic y manga', 'comic'), ('Infantil y juvenil', 'infantil juvenil'), ('Manuales', 'manuales'))


def catalogue_picker(chips):
    """Encima de la lista (David, 02/01): el test, la fila «Ver solo» y «Quita lo que NO quieras ver»."""
    if not chips:
        return chips
    label = '<p class="catalogue-row-label" aria-hidden="true">Ver solo</p>'
    return f'<div class="catalogue-picker">{quiz_button()}{label}{chips}{hide_row()}</div>'


def quiz_button():
    return (f'<button type="button" class="catalogue-elegir-test" data-elegir="test" data-src="{ELEGIR_JS}" aria-haspopup="dialog" disabled>'
            'Haz el test y descubre tu próxima lectura</button>')


def hide_row():
    """«Quita lo que NO quieras ver»: todo marcado; lo desmarcado queda en gris y sale de la lista. Los dos campos
    ocultos llevan lo quitado (sin) y el género elegido en el test (solo) a la dirección, como cualquier filtro."""
    boxes = ''.join(f'<label class="catalogue-hide__item"><input type="checkbox" value="{esc(v)}" data-ocultar checked disabled><span>{esc(t)}</span></label>' for t, v in HIDE_ROW)
    more = f'<button type="button" class="catalogue-hide__more" data-elegir="ocultar" data-src="{ELEGIR_JS}" aria-haspopup="dialog" disabled>Ver más</button>'
    hidden = ''.join(f'<input type="text" hidden data-filter="{k}" form="catalogue-search-form">' for k in ('sin', 'solo'))
    return f'<fieldset class="catalogue-hide"><legend>Quita lo que <b>NO</b> quieras ver</legend>{boxes}{more}</fieldset>{hidden}'


def facet_counts(data, books, anchor):
    """Recuentos de la vista por defecto (sin filtros) para cada casilla, con la misma lógica que las fichas (grupo,
    categorías públicas y formatos). El catálogo completo solo se descarga al primer toque (rendimiento), y hasta
    entonces las casillas salían sin número: «Novela» sin «(411)» (David, 13/11). El JS los recalcula después."""
    counts = {}
    index = category_index(data)
    for b in books:
        if portada_provisional.es_provisional(b):
            continue
        # «Sagas» enseña también los tomos por salir (el JS pasa la vista a «todos» al marcarla): se cuentan aquí.
        if b['id'] in EN_SAGA:
            counts[('saga', DE_SAGA)] = counts.get(('saga', DE_SAGA), 0) + 1
        if not out_by_anchor(b, anchor):
            continue
        cats = categories(data, b, index)
        group = book_group(cats, b)
        counts[('grupo', group)] = counts.get(('grupo', group), 0) + 1
        keys = [(c['tipo'], c['id']) for c in facet_categories(cats)]
        # Tipo de libro de cada género (filtros por tipo y subgénero, David 21/12): cuántos libros de ese género caen
        # en cada tipo; el género se pinta bajo el tipo que más libros le da (genre_sections).
        keys += [('seccion', cid, group) for kind, cid in keys if kind == 'genero']
        keys += [('formato', f) for f in book_formats(b)]  # los mismos que filtra la tarjeta: sin el Kindle repetido entre ediciones
        keys += [k for k in extra_tokens(b) if k[0] != 'saga']
        keys += list(route_facet_keys(b))
        for key in keys:
            counts[key] = counts.get(key, 0) + 1
    return counts


def genre_sections(counts, type_options):
    """Género -> tipo de libro bajo el que se lista: el que más libros de ese género reúne (desempate: orden del panel).
    Un género que reparten dos tipos («Fantasía»: novela y juvenil) sale una sola vez; al marcar un tipo, el JS ya
    enseña solo los géneros con libros de ese tipo, así que también aparece al marcar el otro."""
    order = {gid: i for i, (gid, _label) in enumerate(type_options)}
    best = {}
    for key, n in (counts or {}).items():
        if key[0] != 'seccion' or key[2] not in order:
            continue
        _k, cid, gid = key
        if cid not in best or (n, -order[gid]) > (best[cid][0], -order[best[cid][1]]):
            best[cid] = (n, gid)
    return {cid: gid for cid, (_n, gid) in best.items()}


def show_only_bar(type_options, show_only):
    """Casillas «Solo mostrar» arriba, junto a «Filtrar por género» (David, 21/12): espejo de las de «Tipo de libro»
    para los tipos que no son novela de librería. Se suman (Infantil + Cómic enseña los dos) y filtran en la misma
    página; sin ninguna marcada sale todo mezclado. No llevan name: el estado vive en las casillas del panel, que
    reading-catalogue.js marca al tocar estas (data-show-only = valor del grupo)."""
    present = dict(type_options)
    items = ''.join(f'<label class="catalogue-show-only__item"><input type="checkbox" value="{esc(g)}" data-show-only disabled><span>{esc(SHOW_ONLY_NAMES.get(g, present[g]))}</span></label>'
                    for g in show_only if g in present)
    if not items:
        return ''
    return f'<fieldset class="catalogue-show-only" data-catalogue-show-only><legend>Solo mostrar:</legend>{items}</fieldset>'


def genre_sort_key(name):
    """Orden alfabético español: sin distinguir tildes ni mayúsculas y con la «ñ» detrás de la «n»."""
    plain = unicodedata.normalize('NFD', name.casefold().replace('ñ', 'n~'))
    return ''.join(ch for ch in plain if unicodedata.category(ch) != 'Mn')


def category_sheet(categories):
    """Hoja (dialog) de «Ver todas» con las categorías que tienen página, por orden alfabético: enlaces HTML, rastreables
    sin JS. El tipo de libro acompaña al nombre porque se repite (Terror: Novela y Cómic). La abre un botón con
    data-genres-open dentro del mismo .quick-genres."""
    listed = sorted(((c['nombre'], (c.get('parent') or {}).get('nombre', ''), c) for c in categories), key=lambda x: (genre_sort_key(x[0]), genre_sort_key(x[1])))
    if not listed:
        return ''
    grid = ''.join(f'<li><a href="{esc(c["link"])}" data-genre-name="{esc((name + " " + parent).strip().casefold())}"><span>{esc(name)}</span>'
                   f'<small>{esc(parent + " · " if parent else "")}{miles(len(c["libros"]))}</small></a></li>' for name, parent, c in listed)
    return ('<dialog class="genres-sheet" aria-label="Elegir categoría"><div class="genres-sheet__head"><strong>Categorías</strong>'
            '<button type="button" data-genres-close aria-label="Cerrar">×</button></div>'
            '<label class="genres-sheet__search"><span class="sr-only">Buscar una categoría</span><input type="search" placeholder="Buscar una categoría" autocomplete="off" data-genres-search></label>'
            f'<ul class="genres-sheet__grid">{grid}</ul><p class="genres-sheet__empty" hidden>Ninguna categoría con ese nombre.</p></dialog>')


def price_fields():
    """Desde, hasta y «Solo con descuento»: van dentro del grupo «Formato y precio», que les dice en qué formatos mirar."""
    # Se conserva el parámetro antiguo en un campo oculto para enlaces ya compartidos.
    price = '<select hidden aria-label="Formato del precio" name="precio_formato" data-filter="precio_formato"><option value=""></option>' + ''.join(f'<option value="{k}">{esc(FORMATS[k])}</option>' for k in PRICE_FILTER_FORMATS) + '</select>'
    price += '<div class="catalogue-price-range__fields">' + ''.join(f'<label>{t}<input type="number" min="0" max="100000" step="0.01" inputmode="decimal" name="{k}" data-filter="{k}" placeholder="{ph}"></label>' for k, t, ph in (('precio_min', 'Precio desde (€)', '0'), ('precio_max', 'Precio hasta (€)', '100'))) + '</div>'
    price += '<label class="catalogue-check"><input type="checkbox" name="descuento" value="1" data-filter="descuento" data-market-control="offers"><span>Solo con descuento</span></label>'
    return price


def render_filters(data, type_options, counts=None, show_only=(), categories=()):
    def select(key, label, options, extra=''):
        return f'<label><span class="sr-only">{label}</span><select name="{key}" data-filter="{key}" {extra}>' + ''.join(f'<option value="{esc(v)}">{esc(t)}</option>' for v, t in options) + '</select></label>'
    search = search_box('Buscar por título, autor o ISBN', 'Buscar por título, autor o ISBN')
    used = {r['categoria_id'] for r in data['libro_categorias']}
    facets = facet_group('grupo', 'Tipo de libro', type_options, True, counts)
    for kind, label in TYPES.items():
        if kind not in PUBLIC_TYPES or kind == 'edad':
            continue
        # Una categoría sin libros solo añadiría una casilla muerta al filtro.
        choices = sorted((c for c in data['categorias'] if c['tipo'] == kind and c['activa'] and c['id'] in used), key=age_order if kind == 'edad' else lambda c: (c['orden'], c['id']))
        if not choices:
            continue
        # «Sin género indicado» / «Sin edad indicada» solo si algún libro de la vista por defecto los tiene: un valor con 0 resultados no se ofrece.
        options = [(c['id'], c['nombre']) for c in choices] + ([(NO_VALUE[kind]['id'], NO_VALUE[kind]['nombre'])] if kind in NO_VALUE and (counts is None or counts.get((kind, NO_VALUE[kind]['id']), 0) > 0) else [])
        # Las ofertas de Amazon se filtran con «Ofertas» (descuento vigente), no como temporada.
        facets += facet_group(kind, label, options, counts=counts, sections=(type_options, genre_sections(counts, type_options)) if kind == 'genero' and counts else None)
    # Las facetas de Amazon solo si algún libro de la vista tiene rutas: sin ninguna (libros aún sin barrer, fixtures)
    # el panel sigue con los filtros de antes en vez de enseñar casillas vacías.
    routes_on = bool(amazon_routes()) and (counts is None or any(k[0] in ('tipo', 'gen', 'sub') and v for k, v in counts.items()))
    if routes_on:
        # Con las categorías de Amazon, «Tipo de libro» y «Género» de antes quedan fuera de la vista: las páginas de
        # género y los enlaces ya compartidos (#genero=…) siguen marcando sus casillas y filtrando igual.
        for key in ('grupo', 'genero'):
            facets = facets.replace(f'<details class="catalogue-facet" data-facet-group="{key}" open>', f'<details class="catalogue-facet" data-facet-group="{key}">')
            facets = facets.replace(f'<details class="catalogue-facet" data-facet-group="{key}"', f'<details class="catalogue-facet" data-facet-group="{key}" data-facet-offstage hidden')
        facets = route_filters(counts) + facets
    check_panel_facets(facets, routes_on)
    # En el filtro, «Edición de bolsillo» (David, 22/12); los botones de las tarjetas siguen diciendo «Bolsillo».
    # El precio va dentro de este grupo, encima de las casillas (David, 24/12): sin formato marcado cuenta el más barato.
    formats = facet_group('formato', 'Formato y precio', [(k, 'Edición de bolsillo' if k == 'bolsillo' else t) for k, t in FORMATS.items()], counts=counts)
    facets += formats.replace('</summary>', '</summary><div class="catalogue-panel-fields">' + price_fields() + '</div>', 1)
    # Ediciones especiales (David, 22/12): la casilla filtra por la categoría que lleva la tarjeta con la cinta;
    # reading-catalogue.js trata cualquier faceta nueva como categoría, sin código propio.
    # Sin casilla de autopublicados (David, 23/12).
    if counts is None or counts.get(('edicion', SPECIAL_EDITION), 0):
        facets += facet_group('edicion', 'Edición', [(SPECIAL_EDITION, 'Todas las ediciones especiales'), *((v, t) for t, v in EDITION_KINDS.items())], counts=counts)
    if (counts or {}).get(('saga', DE_SAGA), 0):
        facets += facet_group('saga', 'Sagas', [(DE_SAGA, 'Libros de una saga, en orden')], counts=counts)
    if counts is None or counts.get(('suscripcion', KINDLE_UNLIMITED), 0):
        facets += facet_group('suscripcion', KINDLE_PLUS, [(KINDLE_UNLIMITED, 'Incluidos en Kindle+ (antes Unlimited)')], counts=counts)
    for key, label, options in extras_amazon.GRUPOS:
        if options := [(v, t) for v, t in options if (counts or {}).get((key, v), 0)]:
            facets += facet_group(key, label, options, counts=counts)
    if languages := idiomas_libro.opciones_filtro(counts):
        facets += facet_group('idioma', 'Traducido a', languages, counts=counts)
    # El panel aprobado ordena tipo, género, formato y precio, páginas y fecha de publicación.
    controls = select('paginas', 'Páginas', [('', 'Cualquier extensión'), ('breve', 'Menos de 200 páginas'), ('media', 'De 200 a 399 páginas'), ('larga', 'De 400 a 599 páginas'), ('muy-larga', '600 páginas o más')])
    controls = filter_section('paginas', 'Páginas', controls)
    controls += date_fields()
    # Con las rutas de Amazon el género se elige en el panel (tipo → género → subgénero): el botón «Filtrar por
    # género» sobraba entre el buscador y la fila de grupos (David, 22/12).
    quick_links = route_chips(counts, categories) if routes_on else show_only_bar(type_options, show_only)
    if routes_on:
        quick_links = catalogue_picker(quick_links)
    return filter_panel(search, facets, controls, quick_links)


# Tipo de libro para el selector «Todos / Novela / Cocina…» junto al catálogo.
# Orden = prioridad: gana el primer grupo que contenga alguna categoría del libro.
BOOK_GROUPS = (
    # Primero (05/12): un cómic de historia o una adaptación de novela es cómic para quien lo busca; antes caía en
    # «Ensayo» (o en «Novela» si solo tenía el género) y no había forma de filtrarlo.
    ('comic', 'Cómic y novela gráfica', {'comic-y-novela-grafica'}),
    ('cocina', 'Cocina y alimentación', {'cocina', 'nutricion-y-bienestar'}),
    # Crecimiento personal = autoayuda y crianza (David, 21/12: «está mezclado»). Antes entraban 1.234 libros solo por
    # «ocio y tiempo libre» (colorear, deporte, ajedrez) y 469 solo por «psicología» (manuales de terapia): van a
    # «Ocio, deporte y aficiones» y a «Psicología». Un libro de autoayuda con psicología sigue aquí (va antes).
    ('crecimiento', 'Crecimiento personal', {'desarrollo-personal', 'familia-y-crianza', 'mindfulness', 'motivacion'}),
    ('psicologia', 'Psicología', {'psicologia'}),
    # Teatro (09/12): sin grupo caía en «Ensayo» por omisión (151 obras, de Molière a Valle-Inclán).
    ('poesia', 'Poesía y teatro', {'poesia', 'teatro'}),
    # Infantil y juvenil separados (20/12): son públicos distintos y los dos tienen casilla «Solo mostrar».
    ('infantil', 'Infantil', {'infantil'}),
    ('juvenil', 'Juvenil', {'narrativa-juvenil', 'juvenil', 'fantasia-juvenil'}),
    ('viajes', 'Viajes', {'tema-viajes'}),
    # «Ensayo, historia y memorias» (9.700 libros) desglosado (David, 20/12): religión y manuales van aparte.
    ('religion', 'Religión y espiritualidad', {'religion-y-espiritualidad', 'tema-religion-y-espiritualidad'}),
    # Antes que manuales: la editorial añade «economía y empresa» a libros de deporte y aficiones («A pie de pista»).
    ('ocio', 'Ocio, deporte y aficiones', {'tema-ocio-y-tiempo-libre', 'ocio-y-aficiones'}),
    # Sin categoría de la fuente: lo asigna es_videojuego() por título o colección.
    ('videojuegos', 'Videojuegos', set()),
    ('manuales', 'Manuales, economía y derecho', {'manuales-y-formacion', 'guias-y-referencia', 'derecho', 'economia-y-empresa', 'tema-economia-y-empresa'}),
    ('historia', 'Historia y memorias', {'biografias-y-memorias', 'historia', 'tema-cronica', 'tema-memoria'}),
    ('ensayo', 'Ensayo y divulgación', {'ensayo', 'divulgacion-cientifica', 'psicologia', 'filosofia', 'tema-poder-y-politica',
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
# Tampoco a uno de autoayuda, psicología, religión u ocio cuyo título no hable de comer (revisión lectora de 300
# libros, 25/12: yin yoga, longevidad con ejercicios o aromaterapia salían en «Cocina y alimentación»). Con comida en
# el título («Alimentación vegetariana en la infancia», «Comer puede ser maravilloso») sigue en Cocina.
WEAK_COOKING = 'nutricion-y-bienestar'
OVER_WEAK_COOKING = ('novela', 'infantil', 'juvenil', 'poesia')
OVER_WEAK_COOKING_NO_FOOD = ('crecimiento', 'psicologia', 'religion', 'ocio')
FOOD_TITLE = re.compile(r'\b(aliment\w*|nutri\w*|diet\w*|recetas?|comidas?|cocin\w*|comer|come|ayun\w*|microbiota|'
                        r'intestin\w*|digest\w*|keto|vegan\w*|vegetarian\w*|gluten|desayun\w*|men[uú]s?|platos?|'
                        r'az[uú]car\w*|prote[ií]nas?|calor[ií]as?|adelgaz\w*|obesidad|suplement\w*|vitaminas?|'
                        r'superalimentos?|fibra|antiinflamatori\w*|gastr\w*|bebidas?|zumos?|gluc\w*)\b', re.I)
# Grupos de no ficción a los que la ficción gana (ver FICTION_GENRES): antes solo «ensayo», que los englobaba a todos.
NONFICTION_GROUPS = ('crecimiento', 'psicologia', 'religion', 'ocio', 'manuales', 'historia', 'ensayo')
# Casillas «Solo mostrar» de arriba (David, 21/12), en este orden. Antes (20/12) estos grupos se ocultaban por
# defecto («Secciones aparte»); ahora todo sale mezclado y las casillas solo acotan.
SHOW_ONLY_GROUPS = ('comic', 'infantil', 'juvenil', 'religion', 'manuales')
# Nombres cortos para la fila de arriba (en móvil, «Manuales, economía y derecho» ocupaba una línea entera).
SHOW_ONLY_NAMES = {'comic': 'Cómic', 'infantil': 'Infantil', 'juvenil': 'Juvenil', 'religion': 'Religión', 'manuales': 'Manuales'}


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
    return _texto_de_comic(f"{book.get('titulo') or ''} ({book.get('coleccion') or ''})")


@functools.lru_cache(maxsize=1 << 17)
def _texto_de_comic(texto):
    return bool(COMIC_TITLE.search(texto)) and not NO_COMIC.search(texto)


# Libros sobre videojuegos (David, 21/12): la fuente no tiene categoría propia y los de la colección «Videojuegos
# legendarios» (World of Warcraft, League of Legends, Skyrim) llegan como «economía, arte y diseño»: caían en Manuales.
# Lo dice el título o la colección. La palabra «videojuego» basta; el nombre de una saga, solo si el libro no es
# infantil (una guía Pokémon para niños sigue en Infantil). Nunca la ficción ni el cómic: una novela de League of
# Legends es novela y «Los Gamers Piratas» es infantil.
VIDEOJUEGO_PALABRA = re.compile(r'\bvideo-?juegos?\b|\bvideogames?\b|\bgamers?\b|\be-?sports?\b', re.I)
VIDEOJUEGO_SAGA = re.compile(r"\b(?:warcraft|league of legends|skyrim|elder scrolls|minecraft|fortnite|zelda|pok[eé]mon|"
                             r"playstation|nintendo|final fantasy|assassin'?s creed|elden ring|dark souls|resident evil|"
                             r"metal gear|god of war|call of duty|grand theft auto|tomb raider|super mario|baldur'?s gate|"
                             r"half-life|castlevania|silent hill|monkey island|gran turismo|donkey kong|the last of us)\b", re.I)
NO_VIDEOJUEGO = FICTION_GENRES | {'aventuras', 'narrativa-juvenil', 'fantasia-juvenil', 'humor', 'clasicos', 'comic-y-novela-grafica',
                                  'familia-y-crianza', 'psicologia'}


def es_videojuego(book, ids):
    if ids & NO_VIDEOJUEGO:
        return False
    palabra, saga = _texto_de_videojuego(f"{book.get('titulo') or ''} ({book.get('coleccion') or ''})")
    return palabra or ('infantil' not in ids and saga)


@functools.lru_cache(maxsize=1 << 17)
def _texto_de_videojuego(texto):
    """(dice «videojuego», nombra una saga de videojuegos)."""
    return bool(VIDEOJUEGO_PALABRA.search(texto)), bool(VIDEOJUEGO_SAGA.search(texto))


def book_group(cats, book=None):
    ids = {c['id'] for c in cats}
    if book and comic_por_formato(book):
        return 'comic'
    if book and es_videojuego(book, ids):
        return 'videojuegos'
    if WEAK_COOKING in ids and 'cocina' not in ids:
        other = next((gid for gid, _label, members in BOOK_GROUPS if gid != 'cocina' and ids & members), None)
        if other in OVER_WEAK_COOKING:
            return other
        # Ocio solo con el género (yoga, entrenamiento): el tema «ocio y tiempo libre» suelto es demasiado débil.
        if (other in OVER_WEAK_COOKING_NO_FOOD and (other != 'ocio' or 'ocio-y-aficiones' in ids)
                and book and not FOOD_TITLE.search(book.get('titulo') or '')):
            return other
    # Sin cajón «Otros»: lo que no encaja en ningún tipo es no ficción (crónica, actualidad, religión…).
    group = next((gid for gid, _label, members in BOOK_GROUPS if ids & members), 'ensayo')
    if group in NONFICTION_GROUPS and ids & FICTION_GENRES and not ids & NONFICTION_GENRES:
        return 'novela'
    return group


def group_options(groups):
    """Tipos de libro en orden alfabético (David, 22/12): todos a la vista y fáciles de encontrar, sin «Ver todas»."""
    return sorted(((gid, label) for gid, label, _m in BOOK_GROUPS if gid in groups), key=lambda g: genre_sort_key(g[1]))


# 48 (18/12): Lighthouse móvil con 96/48/24 tarjetas = LCP 6,0/4,65/4,1 s, TBT 97-191/0/0 ms, 4.814/2.600/1.438 nodos.
# 48 quita casi todo el coste; 24 solo gana 0,5 s más y vuelve a duplicar páginas.
CATALOGUE_PAGE_SIZE = 48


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


# Sin JavaScript los filtros no funcionan (el <fieldset> sigue deshabilitado): estos enlaces son la salida rastreable
# y navegable desde cualquier página del catálogo, además de Anterior/Siguiente (14/12/2026, ronda GPT 7).
NOSCRIPT_CATALOGO = ('<noscript><p>Puedes consultar todas las fichas recorriendo las páginas del catálogo. Los filtros requieren JavaScript; '
                     'sin ellos, explora por <a href="/recomendaciones/categorias/" target="_self">categoría</a>, '
                     '<a href="/recomendaciones/autores/" target="_self">autor</a>, '
                     '<a href="/recomendaciones/editoriales/" target="_self">editorial</a> o '
                     '<a href="/recomendaciones/novedades-de-la-semana/" target="_self">novedades de la semana</a>.</p></noscript>')


# La afiliación se explica en el aviso legal y en la política (los dos, en el pie de cada página), no junto a los enlaces (David, 27/12).
POLICY_URL = '/recomendaciones/politica-de-recomendaciones/'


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
    prev = link(number - 1, '← Anterior', ' rel="prev" class="catalogue-pagination__step"') if number > 1 else '<span class="catalogue-pagination__step" aria-disabled="true">← Anterior</span>'
    nxt = link(number + 1, 'Siguiente →', ' rel="next" class="catalogue-pagination__step"') if number < pages else '<span class="catalogue-pagination__step" aria-disabled="true">Siguiente →</span>'
    jump = (f'<form class="catalogue-pagination__jump" data-catalogue-jump hidden><label>Ir a la página '
            f'<input type="number" name="pagina" min="1" max="{pages}" value="{number}" inputmode="numeric" required></label> '
            f'<span>de {pages}</span><button type="submit" aria-label="Ir a la página indicada">→</button></form>')
    jumps = pager_jumps(number, pages)
    ranges = ('<span class="catalogue-pagination__ranges">Saltar a la página '
              + ' '.join(f'<a href="{catalogue_page_url(page, base)}" target="_self" aria-label="Página {page}">{page}</a>'
                         for page in jumps) + '</span>') if jumps else ''
    return (f'<nav class="catalogue-pagination catalogue-static-pagination" data-catalogue-static-pagination data-catalogue-page-count="{pages}" aria-label="Páginas del catálogo">'
            + prev + '<span class="catalogue-pagination__pages">' + numbers + '</span>' + nxt
            + f'<span class="catalogue-pagination__position sr-only">Página {number} de {pages}</span>' + ('<noscript>' + ranges + '</noscript>' if ranges else '') + jump + '</nav>')


# Atributos vacíos que el JS trata igual que ausentes: no se escriben ni en la tarjeta ni en el índice.
CARD_OPTIONAL_ATTRS = ('data-isbn', 'data-publisher', 'data-published', 'data-published-month', 'data-year', 'data-pages', 'data-format-prices', 'data-format-discounts')


def book_formats(b):
    """Formatos del libro tal como los filtra el catálogo (data-formats): ofertas comprobadas y el de la propia edición."""
    return set([o['formato'] for o in purchase_formats(b)] + ([b['formato_edicion']] if b.get('formato_edicion') else [])) - DIGITAL_REPETIDO.get(b['id'], set())


def digitales_repetidos(books):
    """{id: {formato}} de las ediciones cuyo Kindle o audiolibro es el mismo producto de Amazon que el de otra: la normal, la
    limitada y la latinoamericana llevan a la misma página, y el filtro la enseñaba dos o tres veces (28/12: 1.649 tarjetas de
    más en Kindle y 1.122 en audiolibros). La casilla se queda con una; su botón de compra y el catálogo sin filtrar no cambian."""
    anchor, productos = data_anchor(books), {}
    for b in books:
        for o in purchase_formats(b):
            codigo = o['formato'] in DIGITAL_FORMATS and re.search(r'/dp/([A-Z0-9]{10})', o.get('url') or '')
            if codigo:
                productos.setdefault((o['formato'], codigo[1]), {})[b['id']] = b

    def preferencia(b, formato):
        return (release_lower_bound(b) > anchor, b.get('formato_edicion') != formato, not b.get('isbn13', '').startswith(('97884', '97913')),
                portada_provisional.es_provisional(b), bool(edicion_especial.etiqueta(b)), len(b['titulo']), b['id'])
    repetidos = {}
    for (formato, _), ediciones in productos.items():
        for b in sorted(ediciones.values(), key=lambda b: preferencia(b, formato))[1:]:
            repetidos.setdefault(b['id'], set()).add(formato)
    return repetidos


def card_attr_pairs(b, cats, anchor):
    """Atributos data-* de una tarjeta del catálogo, en orden. Valor None = atributo booleano.

    Los usan la tarjeta estática y el índice JSON (`catalogue_index`): una sola fuente para que no diverjan."""
    formats = ' '.join(sorted(book_formats(b)))
    published = b.get('fecha_publicacion', '')
    year = '' if published or b.get('fecha_publicacion_parcial') else b.get('anio_publicacion', '')
    pairs = [('data-group', book_group(cats, b)), ('data-book-id', b['id']),
             ('data-categories', ' '.join([c['id'] for c in facet_categories(cats)] + [t for _k, t in extra_tokens(b)])), ('data-title', b['titulo']),
             ('data-author', ', '.join(b['autores'])), ('data-publisher', b.get('editorial') or ''), ('data-isbn', b.get('isbn13', '')), ('data-formats', formats),
             ('data-published', published)]
    if portada_provisional.es_provisional(b):
        pairs.append(('data-no-cover', None))
    pairs += [('data-published-month', b.get('fecha_publicacion_parcial', '')), ('data-year', year),
              ('data-pages', b.get('numero_paginas', '')), ('data-format-prices', format_prices(b)),
              ('data-format-discounts', format_discounts(b, anchor))]
    pairs = [(k, v) for k, v in pairs if not (k in CARD_OPTIONAL_ATTRS and str(v) == '')]
    fam = genre_family(public(cats))
    if fam:
        pairs.append(('data-genero', fam))
    routes = book_routes(b)
    if routes:
        pairs.append(('data-rutas', ' '.join(map(str, routes))))
    if b['id'] in EN_SAGA:
        pairs.append(('data-saga', EN_SAGA[b['id']]))
    return pairs


def card_attrs(pairs):
    return 'data-catalogue-book' + ''.join(f' {k}' if v is None else f' {k}="{esc(v)}"' for k, v in pairs)


def catalogue_order(books):
    """Orden del catálogo: del más reciente al más antiguo y, dentro de cada día, los libros con portada real antes que
    los de portada provisional (sin imagen de Amazon). La ficha de autor lo usa también (23/12): mismo orden que el catálogo."""
    return sorted(books, key=lambda b: (b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial') or str(b.get('anio_publicacion', '')), not portada_provisional.es_provisional(b), b['titulo'].casefold()), reverse=True)


def hub_context(data, books):
    """Lo que no depende de la página: orden, ancla, versión y grupos de todo el catálogo.

    Se calculaba en cada página y con 181 páginas el coste era cuadrático (03/12: 27 min en la puerta).
    render_hub_pages lo calcula una vez para todas.
    """
    books = catalogue_order(books)
    # Lo que no sale en la vista por defecto (próximos, sin portada real, grupos aparte) va detrás: así el HTML ya
    # coincide con la vista cargada y el primer filtrado del JS no mueve la página (CLS); sin JS siguen todas las fichas.
    anchor = data_anchor(books)
    index = category_index(data)
    group_of = {b['id']: book_group(categories(data, b, index), b) for b in books}
    books.sort(key=lambda b: not in_default_view(b, anchor, group_of[b['id']]))
    groups = {}
    for group in group_of.values():
        groups[group] = groups.get(group, 0) + 1
    return {'books': books, 'anchor': anchor, 'index': index, 'groups': groups, 'group_of': group_of,
            'page_count': max(1, math.ceil(len(books) / CATALOGUE_PAGE_SIZE)),
            # «Solo con descuento» se enseña antes de bajar el índice: los 20 de la página 1 pueden no tener ninguno (25/12).
            'discounts': any(format_discounts(b, anchor) for b in books),
            'version': hashlib.sha256(json.dumps(books, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16],
            'modified': max((b['fecha_actualizacion'] for b in books), default='2026-10-20')}


def render_hub_pages(data, books, template, ctx=None):
    """Todas las páginas del catálogo, de la 1 a la última, con el contexto común calculado una sola vez."""
    ctx = ctx or hub_context(data, books)
    return [render_hub(data, books, template, n, ctx) for n in range(1, ctx['page_count'] + 1)]


CATALOGUE_INDEX_PATH = 'recomendaciones/indice-catalogo.json'
CATALOGUE_INDEX_COLS = ('book-id', 'group', 'categories', 'title', 'author', 'publisher', 'isbn', 'formats', 'published', 'no-cover',
                        'published-month', 'year', 'pages', 'format-prices', 'format-discounts', 'genero', 'rutas', 'saga')
# Solo hacen falta para buscar: van en otro fichero. Eran tres cuartos de lo que bajaba el primer filtro (24/12: 1,2 MB,
# 10 s con móvil lento) y para filtrar por género, formato o fecha no se usan.
CATALOGUE_TEXTS_PATH = 'recomendaciones/indice-textos.json'
CATALOGUE_TEXT_COLS = ('title', 'author', 'publisher')
# El de filtrar, partido en dos (26/12, qa/medir-pestanas-movil.mjs): al tocar una pestaña en el móvil se bajaba entero
# (532 KB con zstd, ~3 s con 4G lento) solo para saber qué libros van en ella, en qué orden y cuántos son. La «vista» lleva
# lo justo para eso en cualquier pestaña y ruta de formato (identidad, fechas, portada provisional y formatos: 158 KB) y el
# «resto» (casillas, rutas, precios, páginas, sagas) se pide detrás de las tarjetas, antes de los recuentos del panel.
# `indice-catalogo.json` sigue entero: lo lee el JS que el navegador o el service worker tengan de antes.
CATALOGUE_VIEW_PATH = 'recomendaciones/indice-catalogo-vista.json'
CATALOGUE_REST_PATH = 'recomendaciones/indice-catalogo-resto.json'
CATALOGUE_VIEW_COLS = ('book-id', 'isbn', 'formats', 'published', 'no-cover', 'published-month', 'year')


def catalogue_index_rows(data, ctx):
    """Índice compacto de todo el catálogo para filtrar sin descargar las páginas (13 MB en móvil, 12/12).

    Una fila por libro, en el orden de las páginas (la fila i está en la página i // page_size + 1), con exactamente los
    atributos data-* de su tarjeta (`card_attr_pairs`). El HTML de la tarjeta solo se descarga para las que se pintan."""
    rows = []
    for b in ctx['books']:
        values = {k[5:]: ('1' if v is None else str(v)) for k, v in card_attr_pairs(b, categories(data, b, ctx['index']), ctx['anchor'])}
        rows.append([values.get(col, '') for col in CATALOGUE_INDEX_COLS])
    return rows


CATALOGUE_CARDS_DIR = 'recomendaciones/tarjetas'
CATALOGUE_CARDS_SIZE = 12
_CARD_START = '<li class="catalogue-card" data-catalogue-book'


def _static_cards(hubs):
    """{id: (atributos del <li>, contenido)} de todas las tarjetas, tal como están en las páginas."""
    cards = {}
    for page in hubs:
        start = page.index('<ul class="catalogue-grid">')
        end = page.rindex('</ul>', start, page.index('data-catalogue-static-pagination', start)) if 'data-catalogue-static-pagination' in page[start:] else page.index('</section>', start)
        for piece in page[start:end].split(_CARD_START)[1:]:
            attrs, inner = piece.split('>', 1)
            cards[html.unescape(re.search(r' data-book-id="([^"]*)"', attrs)[1])] = (attrs, inner[:inner.rindex('</li>')])
    return cards


def catalogue_first_tap_files(ctx, hubs):
    """El resultado de pulsar un botón de la fila de arriba, ya hecho: total, recuento de sus hijos y primera página.

    La primera pulsación esperaba a bajar y leer el índice de los 44.000 libros (3-6 s, 29/12). Con esto el JS pinta el
    filtro sin el índice, que se lee después. Tiene que dar lo mismo que apply() con solo ese tipo de libro marcado:
    vista por defecto, orden del catálogo y, por hijo, los libros con alguna ruta que pase por los dos."""
    data = amazon_routes()
    if not data:
        return {}
    values, mine, tipos = data['values'], {}, {}
    for route in values:
        for g in route['grande']:
            tipos.setdefault(g, set()).update(route['tipo'])
    for b in ctx['books']:
        if not in_default_view(b, ctx['anchor'], ctx['group_of'][b['id']]):
            continue
        routes = [values[i] for i in book_routes(b)]
        for g in {g for route in routes for g in route['grande']}:
            mine.setdefault(g, []).append((b, [route for route in routes if g in route['grande']]))
    cards, files = _static_cards(hubs), {}
    for _name, group in top_row_groups(data['names']['grande']):
        slug = next((t for t in group if t in mine), None)  # el que marca el botón (route_chips)
        if slug is None:
            continue
        # Un tipo de libro con un solo género no enseña ese paso (skipTipo en el JS): sus hijos son los subgéneros.
        level, kids = 'tipo' if len(tipos[slug]) > 1 else 'gen', {}
        for _book, routes in mine[slug]:
            for value in {v for route in routes for v in route[level]}:
                kids[value] = kids.get(value, 0) + 1
        shown = [cards[b['id']] for b, _routes in mine[slug][:CATALOGUE_PAGE_SIZE]]
        files[f'{CATALOGUE_CARDS_DIR}/inicio-{slug}.json'] = json.dumps(
            {'version': ctx['version'], 'total': len(mine[slug]), 'nivel': level, 'hijos': dict(sorted(kids.items())),
             'tarjetas': [f'{_CARD_START}{attrs}>{inner}</li>' for attrs, inner in shown]}, ensure_ascii=False, separators=(',', ':')) + '\n'
    # La casilla Kindle+ de la vista Kindle (David, 01/01): mismas tarjetas del catálogo, el JS les pone la vista.
    plus = [b for b in ctx['books'] if in_default_view(b, ctx['anchor'], ctx['group_of'][b['id']]) and 'ebook' in book_formats(b) and included(b, 'ebook')]
    if plus:
        files[f'{CATALOGUE_CARDS_DIR}/inicio-{KINDLE_UNLIMITED}.json'] = json.dumps(
            {'version': ctx['version'], 'total': len(plus), 'tarjetas': [f'{_CARD_START}{attrs}>{inner}</li>' for attrs, inner in (cards[b['id']] for b in plus[:CATALOGUE_PAGE_SIZE])]},
            ensure_ascii=False, separators=(',', ':')) + '\n'
    return files


def _card_file_numbers(ctx):
    """{id: número del fichero de su tarjeta}. La misma cuenta que `shards` en el JS."""
    routes = (amazon_routes() or {}).get('routes') or []
    groups, numbers, total = {}, {}, 0
    for b in ctx['books']:
        own = book_routes(b)
        parts = routes[own[0]].split('|') if own else ['', '', '', '']
        group = groups.setdefault((parts[0], parts[1], parts[3]), [0, 0])
        if group[0] % CATALOGUE_CARDS_SIZE == 0:
            group[1], total = total, total + 1
        group[0] += 1
        numbers[b['id']] = group[1]
    return numbers


def catalogue_card_files(ctx, hubs):
    """Tarjetas en ficheros de CATALOGUE_CARDS_SIZE, juntas por categoría (tipo, género y grupo de su primera ruta).

    Al filtrar, el JS sacaba cada tarjeta de su página estática: los 48 de «Acción y aventura» están en 27 páginas (1 MB,
    8 s con móvil lento, 26/12). Aquí caben en unos pocos ficheros de ~8 KB. El número de fichero no se publica: el JS
    lo calcula con el índice (`shards`), así que la cuenta de las dos partes tiene que ser la misma."""
    cards, numbers, files = {i: inner for i, (_attrs, inner) in _static_cards(hubs).items()}, _card_file_numbers(ctx), {}
    for b in ctx['books']:
        files.setdefault(numbers[b['id']], {})[b['id']] = cards[b['id']]
    return {f'{CATALOGUE_CARDS_DIR}/{n}.json': json.dumps({'version': ctx['version'], 'tarjetas': own}, ensure_ascii=False, separators=(',', ':')) + '\n'
            for n, own in files.items()}


# Palabras que están en miles de títulos: no llevan a ningún libro y harían enorme su fichero de búsqueda.
CATALOGUE_SEARCH_COMMON = frozenset("""and como con cuando del desde donde edicion edition ella ellas ellos entre esta este esto for from hasta las libro
    los mas muy nos para pero por porque que ser sin sobre son spanish sus the todo todos tus una uno unos unas with your""".split())


def _search_words(text):
    """Las palabras de un texto como las saca el JS (`wordsOf`): sin tildes, en minúsculas y partidas por lo que no sea letra o número."""
    plain = re.sub('[\u0300-\u036f]', '', unicodedata.normalize('NFD', text or '')).lower()
    return ''.join(c if c.isalnum() else ' ' for c in plain).split()


def catalogue_search_files(data, ctx):
    """Primeros resultados de una búsqueda sin el índice: un fichero por cada comienzo de tres letras.

    La primera búsqueda esperaba a los textos de los 44.000 libros (1,3 MB, detrás de otro 1 MB de índice): 16 s con móvil
    lento (31/12). Quien escribe «quijote» solo necesita los libros con una palabra que empieza por «qui» en el título o el
    autor. Cada fila lleva lo justo para casar y puntuar (`relevance`) y el número del fichero de su tarjeta. Van en el orden
    por defecto de apply() (fecha, con portada antes, orden del catálogo), que es el desempate a igual puntuación.
    `comunes` y `palabras` dicen cuándo faltan libros: palabras sin indexar y palabras de editorial con ese comienzo."""
    numbers, at = _card_file_numbers(ctx), {c: i for i, c in enumerate(CATALOGUE_INDEX_COLS)}

    def date(row):
        month, year = row[at['published-month']], row[at['year']]
        return row[at['published']] or (month and month + '-01') or (year and year + '-01-01')

    def starts(words):
        return {w[:3] for w in words if re.fullmatch('[a-z0-9]{3}', w[:3])}

    rows = [(b['id'], row) for b, row in zip(ctx['books'], catalogue_index_rows(data, ctx))]
    rows.sort(key=lambda r: bool(r[1][at['no-cover']]))
    rows.sort(key=lambda r: date(r[1]), reverse=True)  # estable, y sin fecha ('') al final
    found, publishers = {}, {}
    for book_id, row in rows:
        title, author, publisher = (row[at[c]] for c in CATALOGUE_TEXT_COLS)
        for start in starts(w for w in _search_words(title) + _search_words(author) if w not in CATALOGUE_SEARCH_COMMON):
            found.setdefault(start, []).append((book_id, title, author, publisher, numbers[book_id]))
        for word in _search_words(publisher):
            publishers.setdefault(word[:3], set()).add(word)
    files = {}
    for start, own in found.items():
        names = sorted({row[3] for row in own})
        where = {name: i for i, name in enumerate(names)}
        files[f'{CATALOGUE_CARDS_DIR}/buscar-{start}.json'] = json.dumps(
            {'version': ctx['version'], 'comunes': sorted(w for w in CATALOGUE_SEARCH_COMMON if w.startswith(start)),
             'palabras': sorted(publishers.get(start, ())), 'sellos': names,
             'libros': [[i, title, author, where[publisher], n] for i, title, author, publisher, n in own]}, ensure_ascii=False, separators=(',', ':')) + '\n'
    return files


def catalogue_index_files(data, ctx):
    """Los ficheros del índice, con las filas en el mismo orden: el de filtrar entero, sus dos mitades (vista y resto) y el
    de buscar (CATALOGUE_TEXT_COLS). La vista dice qué columnas faltan (`rest`) para que el JS sepa qué esperar."""
    rows, files = catalogue_index_rows(data, ctx), {}
    filters = tuple(c for c in CATALOGUE_INDEX_COLS if c not in CATALOGUE_TEXT_COLS)
    # Como en el de buscar, las filas casan por posición; versión y total comprueban que son del mismo catálogo.
    rest =tuple(c for c in filters if c not in CATALOGUE_VIEW_COLS)
    for path, cols, extra in ((CATALOGUE_INDEX_PATH, filters, {}), (CATALOGUE_VIEW_PATH, CATALOGUE_VIEW_COLS, {'rest': list(rest)}),
                              (CATALOGUE_REST_PATH, rest, {}), (CATALOGUE_TEXTS_PATH, CATALOGUE_TEXT_COLS, {})):
        at = [CATALOGUE_INDEX_COLS.index(c) for c in cols]
        packed = encode_catalogue_index([[row[i] for i in at] for row in rows], ctx['version'], cols)
        files[path] = json.dumps({**packed, **extra}, ensure_ascii=False, separators=(',', ':')) + '\n'
    return files


def encode_catalogue_index(rows, version, cols=CATALOGUE_INDEX_COLS):
    """Formato 2 del índice (23/12): 7,8 MB / 2,1 MB gzip con 28.156 libros en el formato 1 de filas, y crece con el catálogo.

    Sin perder datos: por columnas (`columns[col][i]` es la fila i), y cada columna con valores repetidos va como
    diccionario (`dict[col]`, más frecuente primero) más índices enteros; `book-id` vale 0 cuando es «isbn-» + ISBN.
    `decode_catalogue_index` (y el JS, `decodeIndex`) devuelven exactamente las filas de texto del formato 1."""
    columns, dicts = {}, {}
    for c, col in enumerate(cols):
        values = [row[c] for row in rows]
        if col == 'book-id' and 'isbn' in cols:  # los índices de autores y sellos no llevan ISBN
            isbn = cols.index('isbn')
            columns[col] = [0 if v == 'isbn-' + row[isbn] and row[isbn] else v for v, row in zip(values, rows)]
            continue
        counts = Counter(values)
        if len(counts) < len(values):
            order = [v for v, _ in counts.most_common()]
            position = {v: i for i, v in enumerate(order)}
            plain = sum(len(json.dumps(v, ensure_ascii=False)) for v in values)
            packed = sum(len(str(position[v])) for v in values) + len(json.dumps(order, ensure_ascii=False))
            if packed < plain:
                dicts[col], columns[col] = order, [position[v] for v in values]
                continue
        columns[col] = values
    return {'schema_version': 2, 'version': version, 'total': len(rows), 'page_size': CATALOGUE_PAGE_SIZE,
            'cols': list(cols), 'dict': dicts, 'columns': columns}


def decode_catalogue_index(index):
    """Filas del formato 1 (texto, en el orden de `cols`) a partir del índice en formato 2. Misma lógica que el JS."""
    cols, dicts, columns = index['cols'], index['dict'], index['columns']
    isbn = cols.index('isbn') if 'isbn' in cols else None

    def value(col, i):
        v = columns[col][i]
        return dicts[col][v] if col in dicts else v

    rows = []
    for i in range(index['total']):
        row = [value(col, i) for col in cols]
        if row[0] == 0:
            row[0] = 'isbn-' + row[isbn]
        rows.append(row)
    return rows


def format_routes():
    """Rutas de las vistas: el JS cambia URL, título y h1 al filtrar solo Kindle o solo audiolibros (misma vista)."""
    routes = {'': {'url': '/recomendaciones/', 'title': 'Libros recomendados | David Porto Díaz', 'h1': 'Catálogo'}}
    routes.update({f: {'url': m['url'], 'title': m['title'] + ' | David Porto Díaz', 'h1': m['heading'], 'boton': m['boton']} for f, m in FORMAT_PAGES.items()})
    return json.dumps(routes, ensure_ascii=False, separators=(',', ':'))


def audiolibro_de_muestra(books):
    """Oferta del audiolibro ya comprobado más reciente: su página de alta da siempre los 30 días gratis. La general cambia
    con las campañas (25/12/2026: 0,99 € al mes durante 3 meses, sin prueba) y pierde el código de la promoción."""
    return next((o for b in books for o in b.get('formatos_compra') or []
                 if o.get('formato') == 'audiolibro' and o.get('precio_centimos') and '/mfpdp/' in audible_trial_url(o, AUTHOR_TAG)), {})


def format_intro(f, current, audio=None):
    """Aviso de la vista Kindle o Audiolibros: la prueba gratis y, para quien ya la tiene, cómo se compra. Está en todas las
    páginas del catálogo y el JS lo muestra al entrar en la vista; el dibujo es el de los demás filtros (extras_amazon.aviso)."""
    if ':' in f:
        return extras_amazon.aviso_vista(f, AUTHOR_TAG, current == f)
    canal = next(g for g in _community_config()['groups'] if g['id'] == ('kindle' if f == 'ebook' else 'audiolibros'))
    if f == 'ebook':
        datos = ('ku', '¿Aún no tienes Kindle+?', 'Muchos de estos ebooks van incluidos (antes se llamaba Kindle Unlimited). ¿Prefieres comprarlos? Pulsa el precio.',
                 'Pruébalo gratis', KINDLE_UNLIMITED_TRIAL + '?tag=' + quote_plus(AUTHOR_TAG), 'kindle-unlimited-prueba-vista', KINDLE_PLUS)
    else:
        datos = ('audible', '¿Aún no tienes Audible?', 'Escucha tu primer audiolibro con la prueba. ¿Ya eres socio o prefieres comprarlos? Pulsa el precio.',
                 'Pruébalo gratis 30 días', audible_trial_url(audio or {}, AUTHOR_TAG), 'audible-prueba-vista', 'Audible')
    canal = f'<a class="catalogue-aviso__canal" href="{esc(canal["invite"])}" rel="noopener" data-gc="telegram-canal-{canal["id"]}">{esc(canal["name"])} en Telegram</a>'
    return extras_amazon.aviso(f'data-format-intro="{f}"', *datos, renueva=True, extra=canal, visible=current == f)


# Sin editorial ni páginas la línea queda vacía: todas las tarjetas miden lo mismo (David, 23/12, «tarjetas iguales»).
CARD_EMPTY_BYLINE = '<p class="catalogue-byline"></p>'


def ficha_link(css, href, name, new_tab=True):
    """Único enlace «Ver ficha» de tarjetas y listas. El nombre va dentro del enlace, en texto para lector de pantalla, y no
    en aria-label: así el texto del enlace dice a qué ficha lleva (Google lee el texto, no el aria-label) y se oye lo mismo.
    A la vista sigue poniendo «Ver ficha». Lo vigila scripts/check-internal-graph.py."""
    tab = ' target="_blank" rel="noopener noreferrer"' if new_tab else ''
    return (f'<a class="{css}" href="{href}"{tab}>Ver ficha<span class="sr-only"> de {esc(name)}</span>'
            + (NEW_TAB if new_tab else '') + '</a>')


@con_dueno(0)
def card_box(attrs, cover_link, cover, body, ficha, ficha_label, buy):
    """Caja de tarjeta única (26/12, David: «mismo código» en catálogo, autores y editoriales): portada o retrato con su
    enlace, lo propio de cada tipo y la fila «Ver ficha · botón de Amazon». Un cambio aquí llega a los tres listados."""
    return (f'<li class="catalogue-card" {attrs} data-card="libro"><a class="catalogue-card__cover" {cover_link}>{cover}</a><div>{body}'
            f'<div class="catalogue-card__actions">' + ficha_link('catalogue-card__ficha', ficha, ficha_label) + buy + '</div></div></li>')


def card_editions(editions, anchor):
    """«6 ediciones» dentro de la tarjeta de una obra (ficha de autor): todas, también la que se enseña, cada una con su
    enlace a la ficha, para elegir formato, editorial o precio. '' si solo hay una."""
    if len(editions) < 2:
        return ''
    filas = []
    for e in editions:
        oferta = edition_price(e, anchor)
        rasgos = ' · '.join(x for x in (formato_corto(e), e.get('editorial'), edition_date(e)[:4]) if x) or display_title(e['titulo'])
        precio = ' <b>' + money(oferta['precio_centimos']) + '</b>' if oferta else ''
        filas.append(f'<li><a href="{url(e)}" target="_blank" rel="noopener noreferrer">{esc(rasgos)}{precio}</a></li>')
    return f'<details class="catalogue-card__ediciones"><summary>{len(editions)} ediciones</summary><ul>{"".join(filas)}</ul></details>'


def book_card(b, cats, anchor, lazy=True, editions=()):
    """Tarjeta de libro del catálogo: la misma en el catálogo, sus géneros y vistas y en la ficha de cada sello.

    23/12 (David, «editoriales»): la ficha de sello pintaba su propia lista (list_book) y un libro se veía distinto
    según desde dónde se llegara. Un solo componente: lo que cambie aquí cambia en todas.
    `editions`: todas las ediciones de la obra, si la tarjeta la representa entera (ficha de autor)."""
    attrs = card_attrs(card_attr_pairs(b, cats, anchor))
    affiliate_link = amazon_destination(b)
    affiliate_cta = ('<a class="catalogue-buy-link catalogue-card__buy" href="' + esc(affiliate_link) + '" target="_blank" aria-label="' + esc(amazon_action_label(b)) + ': ' + esc(display_title(b["titulo"])) + ' (otra pestaña)" rel="sponsored nofollow noopener noreferrer">' + esc(amazon_action_label(b)) + ' <span aria-hidden="true">↗</span></a>') if affiliate_link else ''
    # Portada y título llevan directamente a Amazon con la etiqueta de afiliado; «Ver ficha» abre la ficha propia.
    # Sin enlace de Amazon comprobado, portada y título siguen abriendo la ficha.
    if affiliate_link:
        amazon_attrs = f'href="{esc(affiliate_link)}" target="_blank" rel="sponsored nofollow noopener noreferrer"'
        cover_link = amazon_attrs + f' aria-label="{esc(display_title(b["titulo"]))} en Amazon (otra pestaña)"'
        title_link = amazon_attrs + f' aria-label="{esc(accessible_name_with_visible(card_title(b), display_title(b["titulo"]) + " en Amazon (otra pestaña)"))}"'
    else:
        cover_link = f'href="{url(b)}" target="_blank" rel="noopener noreferrer" aria-label="Ver ficha de {esc(display_title(b["titulo"]))} (otra pestaña)"'
        title_link = f'href="{url(b)}" target="_blank" rel="noopener noreferrer" aria-label="Abrir ficha de {esc(display_title(b["titulo"]))} en otra pestaña"'
    # Sin caja: portada con la cinta en su esquina, fecha, título, autoría, editorial, géneros como texto, sinopsis, formatos
    # y una fila «Ver ficha · Comprar en Amazon». La tarjeta entera abre Amazon (el título estira su enlace por CSS).
    ribbon = novelty(b, '')
    formats = format_box(b, compact=True, anchor=anchor)
    synopsis_html = esc(card_synopsis(b, CARD_SYNOPSIS_FILAS.get(formats.count('<li') - formats.count('<li hidden'), CARD_SYNOPSIS)))
    return card_box(attrs, cover_link, f'<span class="catalogue-cover-box">{image(b,lazy,extra=format_cover_attrs(b))}{cover_badges(bestseller_badge(b), edition_badge(b), ribbon)}{idiomas_libro.en_portada(b)}</span>',
                    f'<p class="eyebrow catalogue-when">{release_line(b, ribbon=True)}{card_rating(b)}</p><h3><a {title_link}>{esc(card_title(b))}</a></h3><p class="catalogue-author">{card_author_links(b)}</p>{byline(b) or CARD_EMPTY_BYLINE}{card_tags(b, cats)}<p class="catalogue-card__description"><span>{synopsis_html}</span></p>{formats}{card_editions(editions, anchor)}',
                    url(b), display_title(b["titulo"]), affiliate_cta + share_button(b))



def render_hub(data, books, template, page_number=1, ctx=None, fmt=None):
    """Una página del catálogo. Con `fmt` (clave de FORMAT_PAGES), la vista Kindle, Audiolibros, Películas o Música: el mismo catálogo
    con su casilla marcada y su URL propia; marcar esa casilla en el panel da exactamente esta misma vista."""
    template = template.replace('{{reading_channels}}', esc(json.dumps(catalogue_channels(), ensure_ascii=False)))
    ctx = ctx or hub_context(data, books)
    cards = []
    books, anchor, index, groups = ctx['books'], ctx['anchor'], ctx['index'], ctx['groups']
    page_count, version = ctx['page_count'], ctx['version']
    require(type(page_number) is int and 1 <= page_number <= page_count, 'Página de catálogo fuera de rango')
    require(fmt is None or (fmt in FORMAT_PAGES and page_number == 1), 'Vista de formato desconocida')
    offset = (page_number - 1) * CATALOGUE_PAGE_SIZE
    pool = format_page_books(books, fmt) if fmt else books
    visible_books = pool[offset:offset + CATALOGUE_PAGE_SIZE]
    canonical = SITE + (FORMAT_PAGES[fmt]['url'] if fmt else catalogue_page_url(page_number))
    for i,b in enumerate(visible_books):
        cards.append(tarjeta_en_vista(book_card(b, categories(data,b,index), anchor, i>1), fmt))
    sort = sort_select([('editorial', 'Más recientes'), ('fecha_asc', 'Más antiguos'), ('paginas_asc', 'Páginas · menor a mayor'), ('paginas_desc', 'Páginas · mayor a menor')]
                       + [(f'precio_{k}', f'{FORMATS[k]} · del más barato al más caro') for k in PRICE_FILTER_FORMATS],
                       '<option value="valoracion_desc" data-sort-market="ratings" disabled hidden>Mejor valorados</option><option value="ventas" data-sort-market="sales_ranks" disabled hidden>Amazon.es · más vendidos</option>')
    # Lo primero que se ve son los libros ya publicados (los más recientes arriba); los próximos lanzamientos van aparte.
    show = '<select hidden aria-label="Vista del catálogo" name="estado" data-filter="estado" form="catalogue-search-form" disabled><option value="">Ya publicados (todos al buscar)</option><option value="publicados">Solo ya publicados (también al buscar)</option><option value="novedades" id="estado=novedades">Novedades · 7 días</option><option value="proximos" id="estado=proximos">Próximos lanzamientos</option><option value="todos" id="estado=todos">Todos</option></select>'
    # Barra de vistas (20/12, David): un conmutador «Incluir próximamente» (role=switch sobre un enlace con hash: el JS
    # alterna publicados ↔ todos y conserva los demás filtros) y los accesos a las páginas de Kindle y audiolibros, que
    # son páginas propias indexables. Novedades y próximos siguen como enlaces profundos (#estado=…) del select oculto.
    # Sin JS el conmutador no filtra: la barra queda oculta hasta que el catálogo está listo.
    # Kindle y Audiolibros (20/12, David): botones que filtran el catálogo por ese formato, igual que la casilla del panel;
    # sin JS son enlaces a su vista (/recomendaciones/kindle/, /audiolibros/), que es esa misma página ya filtrada.
    views = ('<nav class="catalogue-views" aria-label="Vistas del catálogo" data-catalogue-views>'
             + view_switch()
             + ''.join(f'<a class="catalogue-views__format" href="{"/recomendaciones/" if f == fmt else FORMAT_PAGES[f]["url"]}" role="button" aria-pressed="{"true" if f == fmt else "false"}" data-format-view="{f}" data-gc="vista-{FORMAT_PAGES[f]["slug"]}">{esc(FORMAT_PAGES[f]["name"])}</a>' for f in FORMAT_PAGES)
             + '</nav>' + ''.join(format_intro(f, fmt, audiolibro_de_muestra(books)) for f in FORMAT_PAGES) + extras_amazon.avisos_filtro(AUTHOR_TAG))
    # Sin enlace «Ver los próximos»: la pestaña «Próximamente» ya lo cubre y, con el arranque diferido, el JS no llegaba a ocultarlo.
    # «Resumen de la semana» es otra página: va fuera de la barra oculta y funciona sin JS.
    upcoming = '<div class="catalogue-shortcuts">' + f'<a class="catalogue-views__week" href="{WEEK_URL}">Resumen de la semana</a>' + catalogue_channel_links(icons=True) + '</div>'
    # Los filtros solo van en la página 1: facet_counts recorre todo el catálogo y no se calcula para las demás.
    # En la vista de un formato las casillas cuentan lo que da marcarlas con ese formato (como el JS); las de formato,
    # todo el catálogo. Con los números del catálogo entero, la lista de géneros cambiaba al cargar /kindle/.
    counts, (faceta, valor) = None, view_facet(fmt or '')
    if page_number == 1:
        counts = facet_counts(data, books, anchor)
        if fmt:
            counts = {k: n for k, n in counts.items() if k[0] == faceta} | {k: n for k, n in facet_counts(data, pool, anchor).items() if k[0] != faceta}
    filters = render_filters(data, group_options(groups), counts, SHOW_ONLY_GROUPS, category_pages(data, books)).replace('<form class=', '<form id="catalogue-search-form" class=',1) if page_number == 1 else ''
    if fmt:
        checkbox = f'id="{ID_CASILLA}{faceta}={valor}" name="{faceta}" value="{valor}" data-facet="{faceta}">'
        require(filters.count(checkbox) == 1, 'Falta la casilla de la vista')
        filters = filters.replace(checkbox, checkbox[:-1] + ' checked>')
    if page_number > 1:
        show = sort = upcoming = views = ''
    # Página 1: el recuento de la vista por defecto, el mismo que da el JS al cargar; las demás son el listado completo.
    static_count = f'{(sum(in_default_view(b, anchor, ctx["group_of"][b["id"]]) for b in pool) if page_number == 1 else len(pool)):,} libros'.replace(',', '.')
    catalogue ='<section class="catalogue-section" id="catalogo" aria-label="Buscar libros recomendados"><div class="' + ('catalogue-layout' if page_number == 1 else 'catalogue-static-layout') + '">' + filters + '<div class="catalogue-main"><div class="catalogue-results-head"><div class="catalogue-results-controls">' + show + sort + '</div>' + '<div class="catalogue-count-line"><p role="status" aria-live="polite" data-catalogue-count>' + static_count + '</p>' + ('<button type="button" class="catalogue-clear-link" data-catalogue-clear hidden>Eliminar filtros</button>' if filters else '') + '</div>' + ('<div class="catalogue-active" data-catalogue-active hidden></div>' if filters else '') + '</div><h2 class="sr-only">Libros recomendados</h2><ul class="catalogue-grid">' + ''.join(cards) + '</ul>' + ('' if fmt else catalogue_pager(page_number, page_count)) + '<div class="catalogue-empty" data-catalogue-empty' + (' hidden' if pool else '') + '><h2>' + ('No hay libros con estos filtros' if books else 'Estamos preparando la selección') + '</h2><p>Prueba con otros filtros o restablece la búsqueda.</p>' + ('<button type="button" class="catalogue-clear-link" data-catalogue-clear-all>Quitar filtros</button>' if books and filters else '') + '</div>' + NOSCRIPT_CATALOGO + '</div></div></section>'
    if page_number > 1:
        catalogue = '<p class="catalogue-static-note">Estás en el listado completo, sin filtros. <a class="text-action" href="/recomendaciones/#catalogo" target="_self">Filtrar, buscar y ordenar todo el catálogo</a></p>' + catalogue
    # Las vistas pertenecen a la barra de resultados, junto al contador y al orden.
    catalogue = catalogue.replace('<div class="catalogue-results-head">', '<div class="catalogue-results-head">' + views, 1)
    toolbar = ''
    notice = '<p class="catalogue-daily" data-catalogue-daily hidden>Cada mañana, las novedades en tu móvil: ' + catalogue_channel_links() + '</p>'
    page = template.replace('{{catalogue_shortcuts}}', upcoming).replace('{{catalogue}}', toolbar + notice + catalogue)
    if page_number == 1:
        # Sin fijar la ?v= de reading-catalogue.css: al subirla, un replace literal dejaba de inyectar en silencio.
        page = re.sub(r'(<link rel="stylesheet" href="/assets/reading-catalogue\.css\?v=\d+">)',
                      r'\1<link rel="stylesheet" href="/assets/v1-catalogue-community.css?v=3">', page, count=1)
    mode = (f' data-format-mode="{fmt}" data-catalogue-format-page="{fmt}" data-catalogue-page-count="{page_count}"' if fmt else '')
    if ctx['discounts']:
        mode += ' data-catalogue-discounts'
    routes_attr = esc(format_routes())
    page = page.replace('data-reading-catalogue data-family=', f'data-reading-catalogue data-catalogue-total="{len(books)}" data-catalogue-page-size="{CATALOGUE_PAGE_SIZE}" data-catalogue-version="{version}" data-catalogue-index="/{CATALOGUE_INDEX_PATH}?v={version}" data-catalogue-tarjetas="{CATALOGUE_CARDS_SIZE}" data-catalogue-format-routes="{routes_attr}"{mode} data-family=')
    modified = ctx['modified']
    page=re.sub(r'("dateModified":\s*")[^"]*',lambda match:match[1]+modified,page,count=1)
    if books:
        schema={'@context':'https://schema.org','@type':'ItemList','@id':canonical+'#catalogo','name':'Libros recomendados','numberOfItems':len(visible_books),'itemListElement':[{'@type':'ListItem','position':i+1,'item':{'@type':'Book','@id':SITE+url(b)+'#book','name':display_title(b['titulo']),'url':SITE+url(b),'image':SITE+b['portada_local'],**({'author':[{'@type':'Person','name':n} for n in b['autores']]} if b.get('autores') else {})}} for i,b in enumerate(visible_books)]}
        page=page.replace('</head>','<script type="application/ld+json">'+json.dumps(schema,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')+'</script>\n</head>')
    crumbs = [('Inicio','/'),('Libros recomendados','/recomendaciones/')] + ([(f'Página {page_number}', catalogue_page_url(page_number))] if page_number > 1 else []) + ([(FORMAT_PAGES[fmt]['name'], FORMAT_PAGES[fmt]['url'])] if fmt else [])
    breadcrumb={'@context':'https://schema.org',**_breadcrumb_schema(crumbs)}
    page=page.replace('</head>','<script type="application/ld+json">'+json.dumps(breadcrumb,ensure_ascii=False)+'</script>\n</head>',1)
    if page_number > 1 or fmt:
        if fmt:
            meta = FORMAT_PAGES[fmt]
            title = meta['title'] + ' | David Porto Díaz'
            description = f'{len(pool):,}'.replace(',', '.') + ' ' + meta['resumen']
            page = page.replace('<h1>Catálogo</h1>', f'<h1>{esc(meta["heading"])}</h1>')
            page = page.replace('<li aria-current="page">Libros recomendados</li>', f'<li><a href="/recomendaciones/">Libros recomendados</a></li><li aria-current="page">{esc(meta["name"])}</li>')
        else:
            title = f'Libros recomendados: página {page_number} | David Porto Díaz'
            description = f'Página {page_number} del catálogo de libros recomendados: fichas de lectura, autores, formatos y fuentes. Vuelve al catálogo para buscar en todas las páginas.'
            page = page.replace(' data-reading-catalogue ', ' ')
            page = page.replace('<h1>Catálogo</h1>', f'<h1>Catálogo · página {page_number}</h1>')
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


_MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre')


def fecha_es(iso):
    """«2026-12-12» -> «12 de diciembre de 2026»; vacío si no es una fecha ISO."""
    m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', str(iso or ''))
    return f'{int(m[3])} de {_MESES[int(m[2]) - 1]} de {m[1]}' if m and 1 <= int(m[2]) <= 12 else ''


def editorial_signals(b=None, selected=None):
    """Bloque breve de señales editoriales (SEO P1, 12/12): método, procedencia, fecha real del precio y afiliación.

    Solo datos presentes en la ficha: la fecha sale de la verificación más reciente de un precio de Amazon (o del PVP
    de la editorial) y, si no hay ninguna, no se afirma ninguna. Sin IA ni frases inventadas. Estilos ya existentes."""
    books = [b] if b else list(selected or [])
    dates = [o['fecha_verificacion'] for x in books for o in amazon_prices(x) if o.get('fecha_verificacion')]
    dates = dates or [x['pvp_fecha_verificacion'] for x in books if x.get('pvp_fecha_verificacion')]
    when = fecha_es(max(dates)) if dates else ''
    if b:
        origin = ('Los datos de la edición (título, autor, ISBN-13, editorial y páginas) vienen de la ficha de la editorial o de la fuente bibliográfica enlazada; '
                  'formatos y precios, de Amazon.es.')
    else:
        origin = 'Los datos de cada edición (título, ISBN-13, editorial y páginas) vienen de la ficha de la editorial o de la fuente bibliográfica; formatos y precios, de Amazon.es.'
    price = f' Precio comprobado por última vez el {when}; puede haber cambiado desde entonces.' if when else ' No mostramos precio actualizado de esta ficha.'
    return ('<details class="catalogue-details catalogue-signals"><summary>Cómo recomendamos y de dónde salen los datos</summary>'
            f'<p>Los libros relacionados se ordenan por categorías compartidas, autor y edad lectora; la afiliación no decide qué obras se incluyen ni en qué orden. <a href="{POLICY_URL}#como-se-verifica">Metodología</a>.</p>'
            f'<p>{esc(origin)}{esc(price)}</p>'
            '</details>')

PILOT_LIMIT = 25127  # piloto SEO P0 (13/12: 1.500 -> 4.500 -> 9.000 -> sin tope práctico; 15.000 y 25.127 dan lo mismo: 12.815 fichas elegibles): las fichas con menos texto propio; el resto queda igual
PILOT_DUP_MAX = 0.5  # Jaccard de shingles de 5 palabras: un bloque que lo alcance frente a otro ya elegido no se publica


def _shingles5(texto):
    palabras = re.findall(r'\w+', re.sub(r'<[^>]+>', ' ', texto).lower())
    return {' '.join(palabras[i:i + 5]) for i in range(max(1, len(palabras) - 4))} if palabras else set()


def _pilot_prefix(size):
    """Cuántos shingles (los más raros primero) indexar y consultar de un bloque de `size` para no perder ningún par
    con Jaccard >= PILOT_DUP_MAX (filtro por prefijo, Bayardo et al. 2007): un par así comparte al menos
    ceil(t·size) shingles, así que sus prefijos de size - ceil(t·size) + 1 se cortan. Uno de margen frente al redondeo."""
    return size - max(1, math.ceil(PILOT_DUP_MAX * size) - 1) + 1


def pilot_blocks(data):
    """{id: html} del piloto: publicadas, sin textos propios y con la sinopsis más corta (orden estable), saltando los
    bloques casi idénticos a uno ya elegido (tomos de una serie con las mismas fichas). Solo con índice activo.

    17/12: comparar cada bloque con todos los elegidos que comparten algún shingle costaba ~105 s del build (51 M
    comparaciones: las frases fijas del bloque las comparten casi todos). Ahora solo se buscan los elegidos que
    comparten un shingle del prefijo de rareza (`_pilot_prefix`) y a esos se les calcula el Jaccard exacto con la
    misma división: mismos elegidos, mismo orden."""
    def pick():
        # Las fichas que la D4 deja sin bloques no entran: el piloto cambiaría de fichas, también las del control.
        pool = [x for x in published_books(data) if x['id'] not in OWN_TEXTS and x['id'] not in RETIRADOS]
        pool.sort(key=lambda x: (len(x.get('sinopsis_completa') or x.get('descripcion_breve') or ''), x['id']))
        # Los PILOT_LIMIT primeros se pintan siempre (cada vuelta elige como mucho uno): de ellos sale el orden fijo
        # de rareza de los shingles, igual para todos los bloques (lo exige el filtro por prefijo).
        head = min(len(pool), PILOT_LIMIT)
        blocks = [isbn_facts_block(data, x, _pilot=True) for x in pool[:head]]
        shingles = [_shingles5(html) if html else set() for html in blocks]
        freq = {}
        for sh in shingles:
            for h in sh:
                freq[h] = freq.get(h, 0) + 1
        chosen, index, kept = {}, {}, {}
        for n, x in enumerate(pool):
            if len(chosen) >= PILOT_LIMIT:
                break
            html = blocks[n] if n < head else isbn_facts_block(data, x, _pilot=True)
            if not html:
                continue
            sh = shingles[n] if n < head else _shingles5(html)
            prefix = sorted(sh, key=lambda h: (freq.get(h, 0), h))[:_pilot_prefix(len(sh))]
            seen, dup = set(), False
            for h in prefix:
                for j in index.get(h, ()):
                    if j in seen:
                        continue
                    seen.add(j)
                    c = len(sh & kept[j])
                    if c / (len(sh) + len(kept[j]) - c) >= PILOT_DUP_MAX:
                        dup = True
                        break
                if dup:
                    break
            if dup:
                continue
            chosen[x['id']] = html
            kept[x['id']] = sh
            for h in prefix:
                index.setdefault(h, []).append(x['id'])
        return chosen
    return cached(data, 'pilot_blocks', pick)


def pilot_ids(data):
    return set(pilot_blocks(data))


def isbn_facts_block(data, b, _pilot=False):
    """«Esta edición en datos» (piloto): solo hechos que ya constan en la ficha, sin reformular la sinopsis.

    Formato, páginas y fecha; otras ediciones del mismo título; lugar en la saga y en su orden de lectura; dos libros
    parecidos con el motivo que ya usa el carrusel. Cada frase se omite si falta su dato; sin dos datos no hay bloque."""
    if not _pilot:
        # Sin reparto (pocas fichas) tampoco se elige el piloto: pinta los bloques de cientos de libros para escoger.
        return pilot_blocks(data).get(b['id'], '') if REPARTO and catalogue_cache(data) is not None else ''
    facts = []
    kind = (b.get('edicion') or '').split(' · ')[0]
    own = [x for x in (kind and 'formato: ' + kind.lower(), b.get('numero_paginas') and etiqueta_paginas(b['numero_paginas']),
                       b.get('fecha_publicacion') and 'publicada el ' + fecha_es(b['fecha_publicacion'])) if x]
    if own:
        who = ' de ' + ' y '.join(b['autores'][:2]) if b.get('autores') else ''
        facts.append('<p>' + esc(display_title(b['titulo']) + who) + ', esta edición: ' + esc('; '.join(own)) + '.</p>')
    own_key = work_group_key(b['titulo'])
    others = [x for x in same_author_books(data, b) if x['id'] != b['id'] and work_group_key(x['titulo']) == own_key][:4]
    if others:
        facts.append('<p>' + esc(display_title(b['titulo'])) + ' también se publica en: ' + '; '.join(
            '<a href="' + url(x) + '">' + esc((x.get('edicion') or 'otra edición') + (f" ({x['anio_publicacion']})" if x.get('anio_publicacion') else '')) + '</a>' for x in others) + '.</p>')
    saga = book_saga(b, author_records(), data)
    if saga:
        if numero := numero_en_saga(data, b, saga):
            facts.append(f"<p>Orden de lectura: {esc(display_title(b['titulo']))} es el libro {numero} de la saga «{esc(saga['nombre'])}».</p>")
        else:
            facts.append(f"<p>{esc(display_title(b['titulo']))} forma parte de la saga «{esc(saga['nombre'])}».</p>")
    elif (amz := b.get('saga_amazon')) and amazon_coleccion(data, b):
        facts.append(f"<p>{esc(display_title(b['titulo']))} forma parte de la colección «{esc(amazon_saga_name(b))}».</p>")
    elif amz and amz.get('numero'):
        de = f" de {amz['total']}" if amz.get('total') else ''
        facts.append(f"<p>Orden de lectura: {esc(display_title(b['titulo']))} es el libro {amz['numero']}{de} de la saga «{esc(amazon_saga_name(b))}».</p>")
    elif amz:
        facts.append(f"<p>{esc(display_title(b['titulo']))} forma parte de la serie «{esc(amazon_saga_name(b))}».</p>")
    pool = related_pool(data)
    if CATEGORY_INDEX is not None and CATEGORY_INDEX[0] is data and b['id'] in pool['cats']:
        near = related_final(data, b, pool)[0][:2]
        if len(near) == 2:
            facts.append('<p>Si te gusta ' + esc(display_title(b['titulo'])) + ', compara con ' + ' y '.join('<a href="' + url(x) + '">' + esc(display_title(x['titulo'])) + '</a>' for x in near) + '.</p>')
    return detail_question('Esta edición en datos', ''.join(facts), 'catalogue-isbn-facts') if len(facts) >= 2 else ''


def _cm(x):
    return f'{x:g}'.replace('.', ',')


# Papeles de la firma que van a «Datos de la edición» (D4 tarea 8): el resto, en amazon_edition_rows.
PAPEL_CUBIERTA = re.compile(r'\b(cubierta|portada)\b', re.I)
PAPEL_PROLOGO = re.compile(r'pr[oó]log|ep[ií]log|introducci[oó]n|\bnotas?\b', re.I)


def _papeles(b, patron):
    return [x['nombre'] for x in b.get('otros_papeles') or [] if patron.search(x.get('papel') or '') and (x.get('nombre') or '').strip()]


def edition_data_rows(b):
    """Filas de «Datos de la edición» (diseño aprobado por David, 23/12, D4 tarea 8), en este orden: traducción, título
    original con año, ilustración de cubierta, prólogo o notas, colección y publicación. Una fila sin dato no sale.
    El ISBN no va aquí: está en el JSON-LD (Book.isbn) y en <meta property="book:isbn">."""
    original = (b.get('titulo_original') or '').strip()
    if original and b.get('titulo_original_anio'):
        original += f" ({b['titulo_original_anio']})"
    publicacion = ', '.join(x for x in ((b.get('editorial') or '').strip(), publication_date_label(b)) if x)
    rows = [('Traducción', ', '.join(n.strip() for n in b.get('traductores') or [] if n and n.strip())),
            ('Título original', original),
            ('Ilustración de cubierta', ', '.join(_papeles(b, PAPEL_CUBIERTA))),
            ('Prólogo o notas', ', '.join(_papeles(b, PAPEL_PROLOGO))),
            ('Colección', (b.get('coleccion') or '').strip()),
            ('Publicación', publicacion)]
    return [(k, v) for k, v in rows if v]


def edition_data_section(b, rows=None):
    """«Ficha técnica» en cuadrícula; '' si no queda ninguna fila. Un valor que ya es HTML (enlaces) llega como Marca."""
    rows = edition_data_rows(b) if rows is None else rows
    if not rows:
        return ''
    return ('<section class="bk-caja catalogue-edition-data" aria-labelledby="ficha-tecnica"><h2 id="ficha-tecnica">Ficha técnica</h2><dl>'
            + ''.join(f'<div><dt>{esc(k)}</dt><dd>{v if isinstance(v, Marca) else esc(v)}</dd></div>' for k, v in rows) + '</dl></section>')


class Marca(str):
    """HTML ya escapado."""


def technical_rows(data, b):
    """Todas las filas de la ficha técnica, con el ISBN a la vista (David, 26/12: hay quien busca por él, y lo enseñan Planeta,
    Casa del Libro y Amazon). Una fila sin dato no sale."""
    saga, countries = saga_of(data, b), author_countries(b)
    en_saga = f'{saga[0]}, libro {saga[1][saga[2]][0]}' if saga and saga[1][saga[2]][0] else saga[0] if saga else ''
    rows = [('Autor' if len(b['autores']) == 1 else 'Autores', Marca(author_links(b))), ('Editorial', Marca(publisher_link(b))),
            ('Publicación', publication_date_label(b)), ('Formato', b['edicion'].split(' · ')[0]), ('Páginas', str(b.get('numero_paginas') or '')),
            ('Idioma', LANGUAGES.get(b.get('idioma'), b.get('idioma'))), ('ISBN', b.get('isbn13')), ('Edad recomendada', b.get('edad_recomendada')), ('Saga', en_saga),
            *((k, oficio_enlazado(data, b, {'Traducción': 'traductores', 'Narración del audiolibro': 'narradores'}[k])) if k in ('Traducción', 'Narración del audiolibro') else (k, castellano_enlazado(b, v) if k == 'Audiolibro en castellano' else acento_enlazado(b, v) if k == 'Voz del audiolibro' else v)
              for k, v in (*(r for r in edition_data_rows(b) if r[0] != 'Publicación'), *([('Ilustración', oficio_enlazado(data, b, 'ilustradores'))] if b.get('ilustradores') else []), *amazon_edition_rows(b))),
            ('País del autor' if len(b['autores']) == 1 else 'País de la autoría', ', '.join(countries)),
            *((label, enlace_oficial(b, tipo)) for label, tipo in (('Ficha de la editorial', 'ficha_editorial'), ('Guía de lectura', 'guia_lectura')))]
    return [(k, v) for k, v in rows if v]


def enlace_oficial(b, tipo):
    """Enlace discreto a un recurso oficial, con la web de destino por rótulo; '' si el libro no lo tiene."""
    r = recursos_oficiales.de_tipo(b, tipo)
    return Marca(fuente_enlazada(r['url'], urlparse(r['fuente_url']).hostname.removeprefix('www.'))) if r else ''


def data_strip(b):
    """Tira de datos con iconos bajo la sinopsis: lo que se mira antes de comprar."""
    stamp = b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial') or str(b.get('anio_publicacion') or '')
    when = publication_date_label(b)
    cells = [('paginas', 'Páginas', esc(b.get('numero_paginas') or '')), ('edad', 'Edad', esc((b.get('edad_recomendada') or '').replace('A partir de', 'Desde'))),
             ('idioma', 'Idioma', esc(LANGUAGES.get(b.get('idioma'), b.get('idioma')) or '')), ('editorial', 'Editorial', publisher_link(b)),
             ('fecha', 'Publicación', f'<time class="catalogue-date" datetime="{esc(stamp)}">{esc(when)}</time>' if when else ''),
             ('formato', 'Formato', esc(b['edicion'].split(' · ')[0])),
             ('audio', 'Audiolibro', esc(duracion_texto(b['duracion_audiolibro_min']) if b.get('duracion_audiolibro_min') else ''))]
    return '<ul class="bk-datos">' + ''.join(f'<li data-dato="{key}"><span>{label}</span> <strong>{value}</strong></li>' for key, label, value in cells if value) + '</ul>'


def paginas_del_libro(b):
    """Las páginas de referencia de esta misma edición (JSON-LD `sameAs`): la fuente de sus datos y la ficha editorial."""
    ficha = recursos_oficiales.de_tipo(b, 'ficha_editorial') or {}
    return list(dict.fromkeys(u for u in (b.get('fuente_bibliografica_url'), ficha.get('url')) if (u or '').startswith('https://')))


def entrevistas_del_libro(b):
    """Entrevistas sobre este libro entre las fuentes ya documentadas de sus autores: sin red ni otra búsqueda."""
    fichas = _author_by_name(author_records())
    fuentes = [f for nombre in b['autores'] for f in (AUTHOR_TEXTS.get((fichas.get(nombre) or {}).get('slug')) or {}).get('fuentes') or []]
    return [e for e in recursos_oficiales.entrevistas(b, fuentes) if third_party_links.alive(e['url'])]


def sample_link(b):
    """«Empieza a leer»: solo con enlace al fragmento oficial de la editorial (`fragmento_url` puesto a mano o el recurso
    oficial de esta edición). Si lo que hay es un avance de la obra (el primer tomo de la serie), se dice: no es de este
    libro. Se enlaza; el texto nunca se copia."""
    recurso = recursos_oficiales.de_tipo(b, 'fragmento', 'avance_obra') or {}
    href = b.get('fragmento_url') or recurso.get('url') or ''
    if not href.startswith('https://'):
        return ''
    if not b.get('fragmento_url') and recurso['tipo'] == 'avance_obra':
        return ('<p class="catalogue-sample"><a class="text-action" href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">'
                'Leer un avance de la obra<span class="sr-only">: avance oficial de la editorial</span>' + NEW_TAB + '</a></p>')
    return ('<p class="catalogue-sample"><a class="text-action" href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">'
            'Empieza a leer<span class="sr-only">: fragmento oficial de la editorial</span>' + NEW_TAB + '</a></p>')


def duracion_texto(minutos):
    """750 → «12 h 30 min»."""
    h, m = divmod(minutos, 60)
    return ' '.join(x for x in (f'{h} h' if h else '', f'{m} min' if m else '') if x)


def amazon_edition_rows(b):
    """Lo que la ficha de Amazon dice de esta edición (docs/amazon-campos.md §8): otros papeles, medidas, peso, narración del audiolibro y los
    puestos en los más vendidos (los tres mejores por categoría, sin el general de «Libros», con su fecha). Traducción,
    cubierta y prólogo van en «Datos de la edición» (edition_data_rows), no aquí."""
    rows, papeles = [], {}  # dos ilustradores, una sola fila
    for x in b.get('otros_papeles') or []:
        if PAPEL_CUBIERTA.search(x.get('papel') or '') or PAPEL_PROLOGO.search(x.get('papel') or ''):
            continue
        papeles.setdefault(x['papel'][:1].upper() + x['papel'][1:], []).append(x['nombre'])
    rows += [(papel, ', '.join(nombres)) for papel, nombres in papeles.items()]
    if b.get('dimensiones_cm'):
        rows.append(('Medidas', ' × '.join(_cm(x) for x in b['dimensiones_cm']) + ' cm'))
    if b.get('peso_g'):
        rows.append(('Peso', f"{b['peso_g']} g"))
    if b.get('narradores'):
        rows.append(('Narración del audiolibro', ', '.join(b['narradores'])))
    if acento := acento_audiolibro(b):
        rows.append(('Voz del audiolibro', acento[:1].upper() + acento[1:]))
    if otra := audiolibro_castellano(b):
        rows.append(('Audiolibro en castellano', f'Con la voz de {_spanish_list(otra["voces"][:2])} ({duracion_texto(otra["minutos"])})'))
    if b.get('duracion_audiolibro_min'):
        rows.append(('Duración del audiolibro', duracion_texto(b['duracion_audiolibro_min'])))
    mv = b.get('mas_vendidos_amazon')
    if mv:
        puestos = best_ranks(b)[:3]
        if puestos:
            fecha = mv['fecha'][:10]
            cuando = f" ({int(fecha[8:10])} de {MONTHS_ES[int(fecha[5:7])]} de {fecha[:4]})" if re.fullmatch(r'\d{4}-\d{2}-\d{2}', fecha) else ''
            rows.append(('Más vendidos en Amazon', '; '.join(f"nº {p['puesto']} en {p['categoria']}" for p in puestos) + cuando))
    return rows


HEAD_RANK_TOP = 50  # un puesto peor no dice nada a quien está eligiendo


def best_ranks(b):
    """Puestos por categoría en los más vendidos de Amazon, del mejor al peor y sin el general de «Libros»."""
    return sorted((p for p in (b.get('mas_vendidos_amazon') or {}).get('puestos', []) if p['categoria'].casefold() != 'libros'), key=lambda p: p['puesto'])


def bestseller_line(b):
    """Insignia «Nº 3 más vendido en Thrillers sobrenaturales»: el mejor puesto, si está entre los 50 primeros; con su fecha en la ficha técnica."""
    best = next(iter(best_ranks(b)), None)
    if not best or best['puesto'] > HEAD_RANK_TOP:
        return ''
    return f'<span class="bk-puesto"><strong>Nº {best["puesto"]} más vendido</strong> en {esc(best["categoria"])}</span>'


# Quien lee estos mundos tiene su apartado en la guía de regalos (afiliados, 02/01/2027).
REGALOS_DE_MUNDO = (('Rowling', 'harry-potter', 'Regalos de Harry Potter para la estantería'),
                    ('Tolkien', 'tierra-media', 'Regalos de la Tierra Media para quien lee a Tolkien'))


def regalos_de_mundo(autores):
    for autor, ancla, texto in REGALOS_DE_MUNDO:
        if any(autor in nombre for nombre in autores):
            return f'<p class="catalogue-end"><a class="text-action" href="/recursos/regalos-para-lectores/#{ancla}">{texto}</a></p>'
    return ''


@con_dueno(1)
def render_book(data,b,template):  # skipcq: PY-R1000 (orden P2-1: refactor con hash idéntico pendiente)
    canonical=SITE+url(b)
    title=book_title(b,title_siblings(data,b))
    description=own_meta_description(b,data) or book_meta_description(data,b)
    cats=categories(data,b)
    trail=book_trail(b,data,published_books(data))
    anchor=ancla_publicados(data)
    # Comparación directa: buscar `b` en la lista de próximos recorría miles de libros por cada ficha.
    upcoming=b.get('fecha_publicacion','') > anchor and portada_provisional.en_la_web(b)
    reviews=approved_reviews_for(b)
    extra=render_approved_reviews(reviews)
    external=[r for r in b.get('resenas', []) if not r['url'].startswith('https://www.goodreads.com/search?')]
    external+=[e for e in entrevistas_del_libro(b) if e['url'] not in {r['url'] for r in external}]
    if external:
        extra+='<details class="catalogue-details"><summary>Opiniones y referencias externas ('+str(len(external))+')</summary><ul>'+''.join(f'<li><a href="{esc(r["url"])}" target="_blank" rel="noopener noreferrer">{esc(r["titulo"])}{NEW_TAB}</a></li>' for r in external)+'</ul></details>'
    destination=amazon_destination(b)
    offer=main_offer(b, anchor)
    # Botón «Ver en Amazon · precio» (diseño D4 tarea 8). El nombre accesible empieza por el texto visible (WCAG 2.5.3)
    # y añade el formato al que lleva, que la caja de formatos ya enseña.
    buy_text='Ver en Amazon'+(' · '+money(offer['precio_centimos']) if offer else '')
    buy_label=buy_text+(' · '+FORMATS[fmt] if (fmt:=primary_format(b)) else '')
    button=boton_amazon(destination,buy_text,buy_label) if destination else ''
    tag,today=book_tag(b, {o['formato']: o for o in purchase_formats(b)}),HOY or site_clock.site_today().isoformat()
    formats,trials,rest=format_box(b, anchor=anchor).partition('<div class="bk-pruebas">')
    # data-barra: nombre accesible de la barra de compra del móvil (reading-catalogue.js la crea desde esta caja).
    buy='<div class="bk-compra" data-barra="Comprar este libro">'+formats+button+trials+rest+extras_amazon.bloque(b, tag, today)+languages_box(b)+'</div>'
    cover=image(b, sizes='(max-width: 700px) 32vw, 250px')
    amazon_href = amazon_destination(b)
    if amazon_href:
        cover='<a href="'+esc(amazon_href)+'" aria-label="'+esc(amazon_action_label(b))+': '+esc(display_title(b['titulo']))+' (otra pestaña)" target="_blank" rel="sponsored nofollow noopener noreferrer">'+cover+'</a>'
    # Título visible sin el paréntesis de colección/sello/campaña de Amazon (siempre un prefijo del original, que
    # sigue en los datos y en alternateName del JSON-LD): el mismo que ya usan los relacionados.
    shown=display_title(b['titulo'])
    crumbs=''.join('<li><a href="'+esc(href)+'">'+esc(label)+'</a></li>' for label,href in [('Libros recomendados','/recomendaciones/'),*trail])
    pills=novelty(b,'')+bestseller_line(b)
    heading=(('<p class="bk-insignias">'+pills+'</p>' if pills else '')+'<h1>'+book_heading_html(data,b)+'</h1>'
             '<div class="bk-firma"><p class="catalogue-author">'+author_links(b)+'</p>'+amazon_rating_line(b)+'</div>'+saga_link(data,b)
             +(amazon_tags(b, limit=HEAD_TAGS, links=category_links(data, published_books(data))) or tags(cats, limit=HEAD_TAGS)))
    charlas=entrevistas.de_libro(b.get('isbn13'))
    text=synopsis_section(b)+sample_link(b)+''.join(entrevistas.enlace_desde_ficha(e,'Entrevista a '+e['nombre']+' sobre este libro')+entrevistas.en_la_ficha_del_libro(e) for e in charlas)
    if b.get('avisos_contenido'):
        text+='<p><strong>Sobre el contenido:</strong> '+esc(b['avisos_contenido'])+'</p>'
    if b.get('autoria_propia'):
        text+='<p>Obra de David Porto Díaz.</p>'
    text+=data_strip(b)+('<p class="bk-aviso"><a class="catalogue-calendar" href="/'+ICS_PATH+'">Añadir al calendario</a></p>' if upcoming else '')
    main=('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk" data-family="recomendaciones" data-reading-catalogue>'
          +ficha_migas(crumbs+'<li aria-current="page" class="sr-only">'+esc(shown)+'</li>')+ficha_cabecera(cover,heading,buy,text))
    channel=genre_channel(cats,rutas=canales_comunidad.claves_de(ordered_routes(b)) if amazon_routes() else (),libro=b)
    compare,compare_faq,faq=edition_compare(b,anchor)
    ediciones='' if compare else editions_carousel(b)
    saga_row,review,places=saga_carousel(data,b),reader_review_section(b),places_section(b)
    viewed,related,sold=book_carousels(data,b)
    near=viewed or related
    screen=extras_amazon.seccion(b,faq_title(b),tag,today,(pantalla_de(data).get(b['id']) or {}).get('url'), gente_pantalla_enlaces(data))
    tabs=[(i,t) for i,t,on in (('saga-libros','La saga',saga_row),('compara-ediciones','Ediciones',compare),('otras-ediciones','Ediciones',ediciones),('ficha-tecnica','Ficha técnica',True),('en-la-pantalla',extras_amazon.titulo_seccion(b),screen),('resena','Reseña',review),('lugares','Lugares',places),
                               ('vieron' if viewed else 'related-books','Libros parecidos',near),('book-faq','Preguntas',True)) if on]
    main+=ficha_pestanas(tabs)
    main+=saga_row+compare+ediciones+edition_data_section(b,technical_rows(data,b))+screen+review+places+near+genre_channel_cta(channel,'book')+author_carousel(data,b)+(author_about(b) or more_author_link(data,b))
    main+=(related if viewed else '')+parecidos_link(data,b)+sold
    main+=book_faq_html(b,data,own_text_section(b,data)+start_reading(data,b),compare_faq+isbn_facts_block(data,b)+extra+editorial_signals(b))+regalos_de_mundo(b['autores'])+'</main>'
    authors=author_records()
    work_props=work_schema(b,anchor)
    saga=book_saga(b,authors,data)
    propia=edition_offer(b,anchor)
    schema={'@context':'https://schema.org','@graph':[{'@type':['Book','Product'] if propia and en_prueba_producto(b) else 'Book','@id':canonical+'#book','url':canonical,'name':shown,**work_props,**({'alternateName':b['titulo']} if shown!=b['titulo'] else {}),'description':schema_synopsis(b),'author':[{'@type':'Organization' if es_organizacion(_author_by_name(authors).get(name) or {'nombre':name}) else 'Person','name':name,**({'@id':SITE+author_url(a)+'#person','url':SITE+author_url(a),**({'nationality':{'@type':'Country','name':pais_de_autor(a)}} if pais_de_autor(a) and not es_organizacion(a) else {})} if (a:=_author_by_name(authors).get(name)) else {})} for name in b['autores']],**personas_jsonld(b),'image':SITE+b['portada_local'],'bookEdition':b['edicion'] if sello_real(b) else b['edicion'].split(' · ')[0],**({'publisher':{'@type':'Organization','name':b['editorial'],**({'url':SITE+'/recomendaciones/editoriales/'+book_publisher_slug(b)+'/'} if book_publisher_slug(b) else {})}} if sello_real(b) else {}),**({'inLanguage':b['idioma']} if b.get('idioma') else {}),**({'numberOfPages':b['numero_paginas']} if b.get('numero_paginas') else {}),**({'bookFormat':'https://schema.org/'+BOOK_FORMATS_SCHEMA[b['formato_edicion']]} if b.get('formato_edicion') else {}),**({'genre':g} if (g:=schema_genres(b) or [c['nombre'] for c in cats if c['tipo']=='genero']) else {}),**({'keywords':', '.join(k)} if (k:=[c['nombre'] for c in cats if c['tipo'] in ('tematica','epoca')]) else {}),**({'audience':{'@type':'PeopleAudience','audienceType':e[0]}} if (e:=[c['nombre'] for c in cats if c['tipo']=='edad']) else {}),**saga_schema(b,saga,canonical,amazon_coleccion(data,b),numero_en_saga(data,b,saga) if saga else None),**({'sameAs':mismas} if (mismas:=paginas_del_libro(b)) else {}),**({'isbn':b['isbn13']} if b.get('isbn13') else {}),**({'datePublished':d} if (d:=b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial')) and d<=b['fecha_actualizacion'] else {}),**({'offers':{'@type':'Offer','@id':canonical+'#offer','price':f"{propia['precio_centimos']/100:.2f}",'priceCurrency':'EUR',**availability_schema(propia,b,anchor),'url':amazon_es(propia['url']),'seller':{'@type':'Organization','name':'Amazon.es'}}} if propia else {}),**format_examples(b,anchor)},{'@type':'WebPage','@id':canonical+'#page','url':canonical,'name':title,'description':description,'dateModified':b['fecha_actualizacion'],'mainEntity':{'@id':canonical+'#book'}},{'@type':'BreadcrumbList','itemListElement':[{'@type':'ListItem','position':i+1,'name':label,'item':SITE+href} for i,(label,href) in enumerate([('Inicio','/'),('Libros recomendados','/recomendaciones/'),*trail,(shown,url(b))])]}]+saga_order_schema(b,saga,canonical)}
    if places:
        schema['@graph'][0]['contentLocation']=lugares_libro.esquema(BOOK_PLACES[b['id']])
    if charlas:
        schema['@graph'][0]['subjectOf']=[{'@id':SITE+entrevistas.url(e)} for e in charlas]
    # La serie de Amazon con página propia (render_saga): el BookSeries de la ficha apunta a ella.
    if (series_page := saga_page_of(data, b)) and not saga and b.get('saga_amazon') and schema['@graph'][0].get('isPartOf', {}).get('name') == amazon_saga_name(b):
        schema['@graph'][0]['isPartOf']['url'] = SITE + saga_url(series_page)
    if faq:
        schema['@graph'].append(edition_faq_schema(canonical,faq))
    if reviews:
        schema['@graph'][0]['review']=[{'@type':'Review','author':{'@type':'Person','name':r['nombre_publico']},'datePublished':r['fecha_envio'],'name':r['titulo_resena'],'reviewBody':r['texto_resena'],'reviewRating':{'@type':'Rating','ratingValue':r['puntuacion'],'bestRating':5,'worstRating':1}} for r in reviews]
        schema['@graph'][0]['aggregateRating']={'@type':'AggregateRating','ratingValue':round(sum(r['puntuacion'] for r in reviews)/len(reviews),2),'ratingCount':len(reviews),'bestRating':5,'worstRating':1}
    return with_community_css(render_detail_page(template,main,canonical,title,description,schema,b)).replace('</head>',FICHA_CSS+'</head>',1)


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


def suelo_novedad(b, ancla):
    """Cifras de valoraciones que se le suponen como mínimo a un libro reciente: 3 (cientos) si salió o sale en 45 días y 2
    (decenas) hasta los 120 de publicado. Desempata entre libros igual de parecidos; un superventas sigue por delante."""
    f = b.get('fecha_publicacion') or ''
    if not f or not ancla:
        return 0
    dias = (date.fromisoformat(ancla[:10]) - date.fromisoformat(f)).days
    return 3 if abs(dias) <= 45 else 2 if 0 < dias <= 120 else 0


def related_pool(data):
    """Rasgos de los libros publicados (categorías activas, público, edad) y cuántos tiene cada categoría.

    Con el índice de main() se calcula una vez por índice: recalculado por ficha, el coste crecía con el cuadrado
    del catálogo y medio (55 s con 1.841 libros, ~30 min con 10.000). Sin índice (tests) se calcula al vuelo.
    """
    indexed = CATEGORY_INDEX is not None and CATEGORY_INDEX[0] is data
    if indexed and _RELATED_POOL.get('index') is CATEGORY_INDEX:
        return _RELATED_POOL
    books = [x for x in data['libros'] if portada_provisional.en_la_web(x)]
    index = category_index(data)
    cats = {x['id']: {c['id'] for c in categories(data, x, index)} for x in books}
    counts = {}
    for ids in cats.values():
        for c in ids:
            counts[c] = counts.get(c, 0) + 1
    genre_ids = {c['id'] for c in data['categorias'] if c.get('tipo') == 'genero'}
    pool = {'books': books, 'cats': cats, 'counts': counts, 'genre_ids': genre_ids,
            'genres': {x['id']: formato_real(x, cats[x['id']] & genre_ids) for x in books},
            'publics': {i: audience(ids) for i, ids in cats.items()}, 'ages': {x['id']: min_age(x) for x in books}}
    # Índices inversos (categoría → posiciones, autor → posiciones): cada ficha solo mira los libros que comparten
    # algo con ella, no el catálogo entero.
    by_cat, by_author = {}, {}
    for n, x in enumerate(books):
        for c in cats[x['id']]:
            by_cat.setdefault(c, []).append(n)
        for name in x['autores']:
            by_author.setdefault(name, []).append(n)
    # Desempate calculado una vez por libro y no en cada comparación de cada ficha: antes los más leídos (órdenes de
    # magnitud de valoraciones en Amazon) y, a igualdad, un reparto fijo. 25/12: era el título, y un libro de humor
    # recomendaba «100% Jaimito», «101 maneras…», «111 cosas…» y «15 consejos…».
    # 27/12: una novedad aún no tiene valoraciones y perdía siempre ese desempate: los libros del último mes recibían 8 enlaces
    # desde otras fichas y los de más de un año 24, cuando el 82 % de los clics de Google es de los últimos 90 días.
    votos, ancla = audit_ratings(), data_anchor(books)
    pool.update(by_cat=by_cat, by_author=by_author, palabras=related_words(books), ties=[
        (-max(len(str((votos.get(x['id']) or (0, 0))[1])), suelo_novedad(x, ancla)), zlib.crc32(x['id'].encode()), x['id']) for x in books])
    if indexed:
        _RELATED_POOL.clear()
        _RELATED_POOL.update(pool, index=CATEGORY_INDEX)
        # El mismo dict que las llamadas siguientes: devolver la copia local dejaba su pool['final'] fuera de la
        # caché y related_reciprocal se calculaba dos veces por build (52.250 fichas para 26.125 libros, 16/12/2026).
        return _RELATED_POOL
    return pool


def formato_real(libro, generos):
    """Los géneros sin «cómic» si el libro solo trata de cómics (un ensayo): la misma regla que las categorías."""
    if COMIC_GENRE in generos and generos & coherencia_clasificacion.no_ficcion():
        propios = coherencia_clasificacion.criterio(libro.get('titulo'), _veredictos().get(libro['id']))[0]
        if propios and not coherencia_clasificacion.es_comic(propios):
            return generos - {COMIC_GENRE}
    return generos


def related_fit(a, b):
    """¿Dos libros de otros autores se parecen en lo que son? Compartir un tema no basta (29/12/2026: un manga puesto por
    Amazon en «Diseño y moda» recomendaba manuales de diseño): hace falta un género común y el mismo formato, cómic o
    no. `a` y `b`: sus géneros; sin dato de alguno no se descarta."""
    return not a or not b or not a.isdisjoint(b) and (COMIC_GENRE in a) == (COMIC_GENRE in b)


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


COMIC_GENRE = coherencia_clasificacion.COMIC
RELATED_LIMIT = 6        # huecos del carrusel
RELATED_RECIPROCAL = 5   # huecos como maximo que un libro cede a otros que lo tienen entre sus afines (de los 6)
RELATED_WEAK = 2         # solo se refuerza a libros con 2 entrantes o menos
RELATED_ROUNDS = 5       # pasadas de reparto: cada una cuenta con el reparto de la anterior
RELATED_HEAD = 48        # candidatos de cada ficha entre los que se elige por parecido
RELATED_SHARED_TOP = 72  # filas ajenas guardadas por clave compartida (si no bastan, se calcula la ficha entera)
RELATED_WORD = re.compile(r'[a-z0-9]{5,}')


def related_words(books):
    """Por libro, {palabra: rareza} de su título y su sinopsis real: de qué va, para elegir entre los que empatan a
    categorías. Fuera las que lleva más de un 2 % del catálogo («historia», «mundo») y las que solo lleva uno."""
    sets = [frozenset(RELATED_WORD.findall(_plain(f"{x['titulo']} {(x.get('sinopsis_completa') or x.get('sinopsis_breve') or '')[:900] if has_real_synopsis(x) else ''}")))
            for x in books]
    df = {}
    for words in sets:
        for w in words:
            df[w] = df.get(w, 0) + 1
    top = max(20, len(books) // 50)
    peso = {w: round(math.log(len(books) / n), 3) for w, n in df.items() if 1 < n <= top}
    return [{w: peso[w] for w in sorted(words) if w in peso} for words in sets]


def related_by_words(pool, book, head):
    """`head` con los empates a (autor, categorías) ordenados por lo que comparten sus sinopsis, y luego por ties."""
    if 'at' not in pool:
        pool['at'] = {x['id']: n for n, x in enumerate(pool['books'])}
    at = pool['at'].get(book['id'])
    own = pool['palabras'][at] if at is not None else related_words([book, book])[0]
    def parecido(n):
        theirs = pool['palabras'][n]
        return round(sum(p for w, p in own.items() if w in theirs), 3)
    return sorted(head, key=lambda r: (r[0], r[1], -parecido(r[3]), r[2]))


def _related_shared_head(pool, shared, book, wanted, own_public, age, authors, weight):
    """Las RELATED_HEAD primeras filas del orden de _related_base, con la puntuación compartida entre libros.

    Dentro del pool, la puntuación de un candidato ajeno y el filtro de público y edad solo dependen de (categorías
    buscadas, formato real, público, edad mínima): 26.125 libros comparten 1.996 claves (16/12/2026) y puntuar cada ficha por
    separado era la fase dominante del build (941 s de 1.540 en local). Se guarda por clave el principio del orden
    ajeno; los libros del mismo autor (siempre delante) se puntúan aparte con las mismas sumas en el mismo orden, así
    que salen los mismos floats. None si las filas guardadas no bastan: entonces se calcula como siempre."""
    books_,ties,order=pool['books'],pool['ties'],sorted(wanted)
    mine=formato_real(book,wanted&pool['genre_ids'])
    key=(frozenset(wanted),frozenset(mine),own_public,age)
    rows=shared.get(key)
    if rows is None:
        publics,ages,genres=pool['publics'],pool['ages'],pool['genres']
        score={}
        for c in order:
            w=weight[c]
            for n in pool['by_cat'].get(c,()):
                score[n]=score.get(n,0)+w
        ranked=[]
        for n,s in score.items():
            cid=books_[n]['id']
            other,other_age=publics[cid],ages[cid]
            if (own_public and other and own_public!=other) or (age is not None and other_age is not None and abs(age-other_age)>4) or not related_fit(mine,genres[cid]):
                continue
            ranked.append((0,-round(s,9),ties[n],n))
        rows=shared[key]=(heapq.nsmallest(RELATED_SHARED_TOP,ranked),len(ranked)>RELATED_SHARED_TOP)
    same=set()
    for name in authors:
        same.update(pool['by_author'].get(name,()))
    head=[]
    for n in same:
        candidate=books_[n]
        if candidate['id']==book['id']:
            continue
        theirs,s=pool['cats'][candidate['id']],0
        for c in order:
            if c in theirs:
                s=s+weight[c]
        head.append((-1,-round(s,9),ties[n],n))
    head.sort()
    del head[RELATED_HEAD:]
    top,truncated=rows
    for row in top:
        if len(head)>=RELATED_HEAD:
            return head
        candidate=books_[row[3]]
        if candidate['id']!=book['id'] and authors.isdisjoint(candidate['autores']):
            head.append(row)
    return head if len(head)>=RELATED_HEAD or not truncated else None


def _related_base(data, book, wider=None, shared=None):  # skipcq: PY-R1000 (orden P2-1: refactor con hash idéntico pendiente)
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
    head=_related_shared_head(pool,shared,book,wanted,own_public,age,authors,weight) if shared is not None and inside else None
    if head is None:
        head=_related_head(pool,book,wanted,own_public,age,authors,weight)
    head=related_by_words(pool,book,head)
    # r30 (02/12): otra edición de la misma obra no es una recomendación (347 fichas se recomendaban a sí mismas
    # en otra edición) y dos ediciones de una misma obra ajena ocupan un hueco cada una. Se mira solo entre las
    # mejores y entre libros del mismo autor. La colección entre paréntesis («(Vintage)», «(Austral Mínima)») no
    # separa obras; un número sí («(Libro 2)», «(Tomo 3)»): es otra entrega y se recomienda.
    books_=pool['books']
    anchor=related_work(book)
    seen=[]
    picked=[]
    for row in head:
        candidate=books_[row[3]]
        w=related_work(candidate)
        if same_work_as(anchor,w) or w in seen:
            continue
        seen.append(w)
        if wider is not None:
            wider.append(candidate)
        if len(picked)<RELATED_LIMIT:
            picked.append(candidate)
        if len(picked)==RELATED_LIMIT and wider is None:
            break
    return picked,(authors,weight,mine)


def _related_head(pool, book, wanted, own_public, age, authors, weight):
    """Las RELATED_HEAD primeras filas (autor propio primero, más puntuación, título, id) de una ficha, sin compartir."""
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
    books_,publics,ages,ties,genres,mine=pool['books'],pool['publics'],pool['ages'],pool['ties'],pool['genres'],formato_real(book,wanted&pool['genre_ids'])
    for n in near:
        candidate=books_[n]
        if candidate['id']==book['id']:
            continue
        same_author=not authors.isdisjoint(candidate['autores'])
        if not same_author:
            other,other_age=publics[candidate['id']],ages[candidate['id']]
            if (own_public and other and own_public!=other) or (age is not None and other_age is not None and abs(age-other_age)>4) or not related_fit(mine,genres[candidate['id']]):
                continue
        # Clave de orden ya montada: (autor propio primero, más puntuación, título, id), como la key de antes.
        ranked.append((-same_author,-round(score.get(n,0),9),ties[n],n))
    return heapq.nsmallest(RELATED_HEAD,ranked)


@functools.lru_cache(maxsize=None)
def entrega(title):
    """Números de entrega de los paréntesis. Penguin mete la edición dentro del de la saga («(Trilogía Original Mistborn:
    edición ilustrada 1)»): edition_subject lo descarta entero y, sin el 1, dos ediciones del mismo tomo parecían dos
    obras y se recomendaban juntas (la carga 52030764875 cayó por eso, 27/12/2026). El número final se conserva."""
    numeros = tuple(re.findall(r'\d+', edition_subject(title)))
    if numeros:
        return numeros
    marcados = (a or b for a, b in BRACKETS.findall(_plain(title)))
    return tuple(p.split()[-1] for p in marcados if EDITION_WORDS.search(p) and re.fullmatch(r'\d{1,3}', p.split()[-1]))


def related_work(b):
    return (frozenset(b['autores']),edition_key(b['titulo']),entrega(b['titulo']))


def same_work_as(anchor,other):
    """¿`other` (salida de related_work) es otra edición del libro `anchor`? Misma clave y, si los dos llevan número de
    entrega entre paréntesis, el mismo. Si solo uno lo lleva («(Game Changers 1)» frente a «(Game Changers)» o a nada,
    «(Books4pocket narrativa)» frente a «(Titania fresh)», «(13/20)» frente a la colección de otro sello) el número es
    de colección, no una entrega distinta: la ficha no recomienda otra edición de sí misma (15 fichas, 16/12/2026).
    Solo frente al libro propio: entre dos recomendados ajenos el número sigue separando («(Libro 1)» ≠ «(Libro 2)»)."""
    return anchor[:2]==other[:2] and (anchor[2]==other[2] or not anchor[2] or not other[2])


SERIES_VOLUME = re.compile(r'\s+(?:(?:n[^\w\s]{0,2}o?[^\w\s]{0,2}|tomo|vol\w*|libro|parte|num\w*)\s*)?\d+(?!\w).*$')


def series_key(b):
    """Serie de un tomo («Fire Force 22», "Princess Jellyfish n.º 08/09") o None: autores + titulo sin el numero de
    tomo ni lo que le sigue. Los tomos de una serie cuentan como la misma obra al reforzar (no se recomiendan entre si)."""
    t = SERIES_VOLUME.sub('', re.sub(r'[(\[][^)\]]*[)\]]', ' ', _plain(b['titulo'])).strip())
    t = re.sub(r'[^a-z0-9]+', ' ', t).strip()
    return (frozenset(b['autores']), t) if len(t) >= 3 and t != re.sub(r'[^a-z0-9]+', ' ', _plain(b['titulo'])).strip() else None


def _reinforce_ok(pool, host, weak, hb, wb):
    """Un libro flojo solo entra en el carrusel de otro si encajan: mismo publico (infantil nunca se mezcla, ni con
    \"sin dato\"), edades a menos de 5 anios, 2 categorias comunes o mismo autor, un genero comun (related_fit), y no son tomos de una misma serie."""
    if set(hb['autores']) & set(wb['autores']):
        return True
    ph, pw = pool['publics'][host], pool['publics'][weak]
    if ph != pw and ('infantil' in (ph, pw) or (ph and pw)):
        return False
    ah, aw = pool['ages'][host], pool['ages'][weak]
    if ah is not None and aw is not None and abs(ah - aw) > 4:
        return False
    return len(pool['cats'][host] & pool['cats'][weak]) >= 2 and related_fit(pool['genres'][host], pool['genres'][weak])


def related_reciprocal(data, pool):
    """Relacionados finales de cada libro: los de _related_base y, en hasta RELATED_RECIPROCAL huecos, libros flojos
    (RELATED_WEAK entrantes o menos) que lo tienen entre sus ~24 afines (los 6 del carrusel y los siguientes del mismo
    orden), para subir los enlaces entrantes de los que casi no tienen (13.383 sin ninguno y 2.705 con uno en el
    carrusel, 13/12/2026; el algoritmo anterior solo devolvia el enlace a quien ya te recomendaba y los 6 de un libro
    popular se agotaban). Los libros mas flojos van primero y se repite por rondas (RELATED_ROUNDS).

    Un hueco solo se libera quitando un relacionado con 3 o mas entrantes vivos (y 2 mas que el reforzado): asi nunca
    deja un libro sin entrantes ni empeora el reparto. Orden fijo del catalogo, sin azar. Cacheado en el pool; solo con indice.
    """
    if 'final' in pool:
        return pool['final']
    books=pool['books']
    base,wider,shared={},{},{}
    for x in books:
        extra=[]
        base[x['id']]=_related_base(data,x,wider=extra,shared=shared)
        wider[x['id']]=extra
    by_id={x['id']:x for x in books}
    work={x['id']:related_work(x) for x in books}
    series={x['id']:series_key(x) for x in books}
    order={x['id']:(x['titulo'].casefold(),x['id']) for x in books}
    live={}
    for picks,_ in base.values():
        for c in picks:
            live[c['id']]=live.get(c['id'],0)+1
    current={i:list(v[0]) for i,v in base.items()}
    ceded={}
    for _ in range(RELATED_ROUNDS):
        edges=sorted((live.get(i,0),live.get(c['id'],0),order[i],i,c['id']) for i in current if live.get(i,0)<=RELATED_WEAK for c in wider[i])
        changed=0
        for _w,_l,_o,weak,host in edges:
            if live.get(weak,0)>RELATED_WEAK or ceded.get(host,0)>=RELATED_RECIPROCAL:
                continue
            picks=current[host]
            if any(c['id']==weak for c in picks) or same_work_as(work[host],work[weak]) or any(work[c['id']]==work[weak] for c in picks):
                continue
            if not _reinforce_ok(pool,host,weak,by_id[host],by_id[weak]) or (series[weak] and (series[weak]==series[host] or any(series[c['id']]==series[weak] for c in picks))):
                continue
            drop=[c for c in picks if live.get(c['id'],0)>=max(3,live.get(weak,0)+2)]
            if not drop:
                continue
            out=max(drop,key=lambda c:(live[c['id']],picks.index(c)))
            picks.remove(out)
            live[out['id']]-=1
            picks.append(by_id[weak])
            live[weak]=live.get(weak,0)+1
            ceded[host]=ceded.get(host,0)+1
            changed+=1
        if not changed:
            break
    pool['base']={i:v[0] for i,v in base.items()}
    pool['wider']=wider
    pool['final']={i:(current[i],base[i][1]) for i in base}
    return pool['final']


AMAZON_RELATED_MAX = 3  # de los RELATED_LIMIT huecos, como mucho estos salen de «también compraron/vieron»


def amazon_related(data, book, tope=AMAZON_RELATED_MAX):
    """Libros publicados que los clientes de Amazon compraron o vieron junto a este (tambien_compraron primero), sin
    otras ediciones de la misma obra: [(None, motivo, libro)] para delante del carrusel. Es la señal de lectores
    reales que el reparto por categorías no tiene; el resto de huecos sigue saliendo de related_reciprocal."""
    ids = [*(book.get('tambien_compraron') or []), *(book.get('tambien_vieron') or [])]
    if not ids:
        return []
    by_id = cached(data, 'published_by_id', lambda: {x['id']: x for x in published_books(data)})
    own = related_work(book)
    indice = cached(data, 'related_category_index', lambda: category_index(data))
    publico, edad = audience({c['id'] for c in categories(data, book, indice)}), min_age(book)
    out, seen, works = [], set(), set()
    for campo, motivo in (('tambien_compraron', 'También lo compraron en Amazon'), ('tambien_vieron', 'También lo vieron en Amazon')):
        for i in book.get(campo) or []:
            x = by_id.get(i)
            if x is None or i in seen or i == book['id'] or same_work_as(own, work := related_work(x)) or work in works:
                continue
            # La misma regla que el resto del carrusel (25/12: los «Cuentos de la selva» llevaban a un crimen juvenil).
            otro, suya = audience({c['id'] for c in categories(data, x, indice)}), min_age(x)
            if (publico and otro and publico != otro) or (None not in (edad, suya) and abs(edad - suya) > 4):
                continue
            seen.add(i)
            works.add(work)
            out.append((None, motivo, x))
            if len(out) == tope:
                return out
    return out


def related_final(data, book, pool):
    """Afines de una ficha con el índice activo: los del reparto recíproco o, con REPARTO en False, solo los suyos."""
    return related_reciprocal(data, pool)[book['id']] if REPARTO else _related_base(data, book)


CAROUSEL_MIN, CAROUSEL_MAX = 5, 12  # con menos de cinco portadas el hueco queda a medio llenar


def related_ranked(data, book, amazon):
    """[(libro, motivo)] del reparto por categorías, con los de Amazon delante y sin los del carrusel del autor."""
    pool=related_pool(data)
    indexed=CATEGORY_INDEX is not None and CATEGORY_INDEX[0] is data and book['id'] in pool['cats']
    ranked,(authors,weight,mine)=(related_final(data,book,pool) if indexed else _related_base(data,book))
    ranked=[(None,related_reason(data,candidate,authors,weight,mine),candidate) for candidate in ranked]
    if amazon:
        taken={related_work(c) for _,_,c in amazon}  # por obra: el resto podía traer otra edición de la misma
        ranked=amazon+[r for r in ranked if related_work(r[2]) not in taken]
    # Los del autor ya salen en su carrusel: aquí dejan sitio a otros, salvo que no quede casi nada que enseñar.
    propios={x['id'] for x in author_carousel_books(data,book)}
    otros=[r for r in ranked if r[2]['id'] not in propios]
    return [(c,why) for _,why,c in (otros if len(otros)>=3 else ranked)[:6]]


def related_books(data, book):
    """«También te puede interesar»; '' si no hay ninguno."""
    books=related_ranked(data,book,amazon_related(data,book))
    return carousel('related-books','También te puede interesar','Libros relacionados','relacionados',books,full=True) if books else ''


def bestsellers_by_category(data):
    """{categoría de Amazon: [libros publicados en español, del más al menos vendido]} con el puesto que enseñó Amazon."""
    def index():
        out = {}
        for x in published_books(data):
            if x.get('idioma') == 'es':
                for p in best_ranks(x):
                    out.setdefault(p['categoria'], []).append((p['puesto'], x['id'], x))
        return {c: [x for _, _, x in sorted(rows, key=lambda r: r[:2])[:40]] for c, rows in out.items()}
    return cached(data, 'bestsellers_by_category', index)


def book_carousels(data, book):
    """(vistos en Amazon, también te puede interesar, los más vendidos de su categoría), sin repetir libro entre ellos ni con la
    saga y el autor. Un carrusel con menos de cinco libros no sale: los de Amazon pasan entonces delante de los nuestros."""
    saga, taken = saga_of(data, book), {related_work(book)}
    taken |= {related_work(x) for _, ediciones in (saga[1] if saga else ()) for x in ediciones[:1]}
    taken |= {related_work(x) for x in author_carousel_books(data, book)}

    def fresh(books):
        out = []
        for x, why in books:
            if (work := related_work(x)) not in taken and not same_work_as(related_work(book), work):
                taken.add(work)
                out.append((x, why))
        return out
    antes = set(taken)
    viewed = fresh([(x, None) for _, _, x in amazon_related(data, book, CAROUSEL_MAX)])
    if len(viewed) >= CAROUSEL_MIN:
        related = fresh(related_ranked(data, book, []))
        seen_html = carousel('vieron', 'Quien miró este libro también vio', 'Libros que vieron otros lectores', 'vistos', viewed, full=True)
        related_html = carousel('related-books', 'También te puede interesar', 'Libros relacionados', 'relacionados', related, full=True) if len(related) >= 3 else ''
    else:
        taken.clear()
        taken.update(antes)
        rows = related_ranked(data, book, amazon_related(data, book))
        taken.update(related_work(x) for x, _ in rows)
        seen_html, related_html = '', carousel('related-books', 'También te puede interesar', 'Libros relacionados', 'relacionados', rows, full=True) if rows else ''
    genres = related_pool(data)['genres']
    for p in best_ranks(book)[:3]:
        top = bestsellers_by_category(data).get(p['categoria'], [])
        if sum(related_fit(genres.get(book['id']), genres.get(x['id'])) for x in top) < CAROUSEL_MIN:
            continue  # Amazon lo vende en un estante que no es el suyo: un manga en «Diseño y moda»
        sold = fresh([(x, None) for x in top])[:CAROUSEL_MAX]
        if len(sold) >= CAROUSEL_MIN:
            return seen_html, related_html, carousel('mas-vendidos', 'Los más vendidos en ' + p['categoria'], 'Los más vendidos en ' + p['categoria'], 'más vendidos', sold, full=True)
    return seen_html, related_html, ''


def carousel_facts(b, formato=None):
    """Nota y precio de un libro del carrusel, como en Casa del Libro o Amazon; con `formato`, el precio de ese formato."""
    hit = amazon_rating_fresh(b)
    nota = (f'<p class="catalogue-rating-line"><span class="catalogue-rating-line__icons" data-half="{round(hit[0] * 2)}" aria-hidden="true"></span>'
            f'<span>{rating_facts(hit)[0]}<span class="sr-only"> de 5 en Amazon</span> ({miles(hit[1])})</span></p>') if hit else ''
    offer = digital_offer(b, formato) if formato else main_offer(b, HOY or site_clock.site_today().isoformat())
    return nota + (f'<p class="bk-precio">{money(offer["precio_centimos"])}</p>' if offer and offer.get('precio_centimos') else '')


def carousel_badge(b):
    return '<span class="catalogue-badge catalogue-badge--proximo">Próximamente</span>' if (b.get('fecha_publicacion') or '') > (HOY or site_clock.site_today().isoformat()) else bestseller_badge(b)


def carousel_controls(ident, which):
    """Flechas de las filas de portadas; las enseña reading-catalogue.js ([data-related-carousel]) solo si la fila no cabe."""
    return ('<div class="catalogue-related__controls" data-related-controls hidden>'
            f'<button type="button" data-related-prev aria-controls="{ident}-list" aria-label="Ver libros {which} anteriores">←</button>'
            f'<button type="button" data-related-next aria-controls="{ident}-list" aria-label="Ver libros {which} siguientes">→</button></div>')


# En el móvil estas portadas se ven a 122 px. Con su ancho real, una pantalla de densidad 3 pide 360 y descarga la
# original (hasta 270 KB), porque la reducida es de 320. Con 84 la reducida vale hasta densidad 3,8 sin que se note.
PORTADA_CARRUSEL = '(max-width: 700px) 84px, 150px'


def carousel_items(books, authors=True, full=True, here=None, formato=None, destinos=None):
    """Las portadas de `carousel`, sin la fila: la página de parecidos las enseña en rejilla."""
    def item(x, why):
        cover = image(x, True, PORTADA_CARRUSEL, 'catalogue-related__image', '')
        fuera = ''
        if x.get('sin_ficha'):
            href, title = esc(amazon_title_search(x['titulo'], ' '.join(x['autores']))), esc(x['titulo'])
            fuera, title = ' target="_blank" rel="sponsored nofollow noopener noreferrer"', title + ' <span aria-hidden="true">↗</span>' + NEW_TAB
        else:
            href, title = (destinos or {}).get(x['id']) or (url(x), display_title(x['titulo']))
            title = esc(title)
        badge = carousel_badge(x) if full and not fuera else ''
        if x['id'] == here:
            head = f'<span class="catalogue-related__cover">{badge}{cover}</span><strong aria-current="page">{title}</strong>'
        else:
            head = f'<a class="catalogue-related__cover" href="{href}"{fuera} tabindex="-1" aria-hidden="true">{badge}{cover}</a><a href="{href}"{fuera}>{title}</a>'
        who = '<p>' + esc(', '.join(x['autores'])) + '</p>' if authors else ''
        return ('<li' + (' class="bk-aqui"' if x['id'] == here else '') + '>' + head + who + (f'<p class="catalogue-related__why">{esc(why)}</p>' if why else '')
                + (carousel_facts(x, formato) if full and not fuera else '') + '</li>')
    return ''.join(item(x, why) for x, why in books)


def carousel(ident, heading, label, which, books, authors=True, full=False, here=None, more='', formato=None, destinos=None):
    """Fila de portadas con flechas; `books`: [(libro, motivo o None)]. `full` (ficha de libro): insignia, nota y precio;
    `here`: id de la ficha abierta, que se marca y no se enlaza; `more`: enlace detrás de la fila;
    `destinos`: {id: (dirección, nombre)} cuando la portada representa otra cosa que su libro (una saga)."""
    items = carousel_items(books, authors, full, here, formato, destinos)
    return (f'<section class="catalogue-related" data-related-carousel aria-labelledby="{ident}">'
            f'<div class="catalogue-related__head"><h2 id="{ident}">{esc(heading)}</h2>' + carousel_controls(ident, which) + '</div>'
            f'<ul id="{ident}-list" tabindex="0" aria-label="{esc(label)}">' + items + '</ul>' + more + '</section>')


def sin_ficha(titulo, autor=''):
    """Un título que nombramos y no está en el catálogo, para pintarlo con nuestra portada tipográfica como a los demás."""
    return {'id': '', 'titulo': titulo, 'autores': [autor] if autor else [], 'editorial': '', 'sin_ficha': True,
            'autorizacion_o_base_uso': portada_provisional.GENERATED_BASIS}


def motivos(items, tag='ul'):
    """Tarjetas con portada, título y por qué: «Por dónde empezar», «Si te gusta…» y las colecciones de un sello. Es el
    único dibujo de estas listas (David, 31/12: eran texto suelto, «un diseño plano de Word»).
    `items`: (libro de la portada o None, título ya en HTML, motivo); `ol` cuando el orden importa."""
    def item(b, title, why):
        con_portada = b and (portada_provisional.es_provisional(b) or b.get('portada_local'))
        cover = image(b, True, '76px', 'bk-motivos__img', '') if con_portada else ''
        return ('<li>' + (f'<span class="bk-motivos__portada" aria-hidden="true">{cover}</span>' if cover else '')
                + '<div>' + title + (f'<p>{esc(why)}</p>' if why else '') + '</div></li>')
    return f'<{tag} class="catalogue-author-start bk-motivos">' + ''.join(item(*x) for x in items) + f'</{tag}>'


FILA_FICHAS = 16


def fichas_con_portada(ident, titulo, cuales, fichas, resto='Otros', unidad=''):
    """Personas u obras con la portada de un libro suyo, en la fila de siempre (1/1: eran listas de nombres en texto).
    `fichas`: [(dirección o None, nombre, dato, [libros suyos])]. Cada libro ilustra una sola ficha; lo que no cabe, no tiene
    página o se queda sin portada va debajo, plegado: no se pierde ningún enlace."""
    fila, destinos, otras = [], {}, []
    for href, nombre, dato, suyos in fichas:
        b = next((x for x in suyos if x['id'] not in destinos), None) if href and len(fila) < FILA_FICHAS else None
        if b:
            destinos[b['id']] = (href, nombre)
            fila.append((b, dato))
        else:
            otras.append('<li>' + (f'<a href="{href}">{esc(nombre)}</a>' if href else f'<span>{esc(nombre)}</span>') + f' <small>{esc(dato)}</small></li>')
    lista = '<ul class="bk-ranking">' + ''.join(otras) + '</ul>'
    if not fila:
        return ficha_seccion(ident, esc(titulo), lista, 'bk-caja')
    mas = ('<details class="bk-caja bk-plegada"><summary><h3>' + resto + ' ' + miles(len(otras)) + unidad + '</h3></summary>' + lista + '</details>') if len(otras) > 1 else lista if otras else ''
    if len(fila) < 4:
        return ficha_seccion(ident, esc(titulo), motivos((b, f'<strong><a href="{destinos[b["id"]][0]}">{esc(destinos[b["id"]][1])}</a></strong>', dato) for b, dato in fila) + mas)
    return carousel(ident, titulo, titulo, cuales, fila, authors=False, destinos=destinos, more=mas)


AUTHOR_CAROUSEL = (3, 12)  # con menos de 3 obras más, el autor ya sale en «También te puede interesar»


def author_carousel_books(data, book):
    """Otras obras publicadas del primer autor, una por obra: las próximas y las más valoradas primero."""
    def por_autor():
        out = {}
        for x in published_books(data):
            for n in dict.fromkeys(x['autores']):
                out.setdefault(n, []).append(x)
        ratings, hoy = audit_ratings(), ancla_publicados(data)
        for libros in out.values():
            libros.sort(key=lambda x: (not (x.get("fecha_publicacion") or "") > hoy, -(ratings.get(x['id']) or (0, 0))[1], x['id']))
        return out
    if not book.get('autores'):
        return []
    own, out, works = related_work(book), [], set()
    ediciones = {e['id'] for e in OTRAS_EDICIONES.get(book['id'], ())}
    for x in cached(data, 'author_carousel', por_autor).get(book['autores'][0], []):
        work = related_work(x)
        if x['id'] == book['id'] or x['id'] in ediciones or same_work_as(own, work) or work in works:
            continue
        works.add(work)
        ediciones.update(e['id'] for e in OTRAS_EDICIONES.get(x['id'], ()))
        out.append(x)
        if len(out) == AUTHOR_CAROUSEL[1]:
            break
    return out if len(out) >= AUTHOR_CAROUSEL[0] else []


PUBLISHER_SAGAS = 6  # filas de saga en la ficha de un sello: las de más libros
SAGA_CAROUSEL = 16  # portadas de la saga en la ficha; el resto está en la ficha de cada una


def saga_index(data):
    """{id: (nombre, entregas, puesto)} de todos los libros con saga."""
    def index():
        por_idioma, out = {}, {}
        for x in published_books(data):
            por_idioma.setdefault(x.get('idioma'), []).append(x)
        propio = types.SimpleNamespace(edition_key=edition_key, saga_position=saga_position, COLLECTIVE_AUTHORS=COLLECTIVE_AUTHORS)
        for libros in por_idioma.values():
            for nombre, entregas in orden_sagas.con_nombre(libros, author_records(), AUTHOR_TEXTS, propio):
                for i, (_, ediciones) in enumerate(entregas):
                    for x in ediciones:
                        out.setdefault(x['id'], (nombre, entregas, i))
        return out
    return cached(data, 'saga_of', index)


def saga_of(data, b):
    """(nombre, [(número o None, ediciones)], puesto de esta ficha) de la saga de este libro, o None. Es el mismo orden que
    el «Siguiente» del pie (orden_sagas): texto del autor, serie de Amazon y número del título. Cada idioma, su saga."""
    return saga_index(data).get(b['id'])


def _entrega(entrega, hoy):
    """La edición que representa a una entrega: la última que ha salido o, si ninguna, la primera en salir."""
    salidas = [x for x in entrega[1] if is_released(x, hoy)]
    return salidas[-1] if salidas else entrega[1][0]


def saga_rows(data, books):
    """[(saga, [(libro, «Libro N» o None)])] de `books`, en orden de lectura; las de más libros delante. En un sello solo
    entran los libros que publica él."""
    hoy, mios, sagas = ancla_publicados(data), {b['id'] for b in books}, {}
    for b in books:
        if saga := saga_of(data, b):
            sagas[id(saga[1])] = saga
    filas = []
    for nombre, entregas, _ in sagas.values():
        propias = [(n, [x for x in ediciones if x['id'] in mios]) for n, ediciones in entregas]
        propias = [e for e in propias if e[1]]
        if len(propias) >= 2:
            filas.append((nombre, [(_entrega(e, hoy), f'Libro {e[0]}' if e[0] else None) for e in propias]))
    return sorted(filas, key=lambda f: (-len(f[1]), f[0]))


def saga_order_link(data, libros):
    """Enlace a la página con el orden de lectura de la saga de estas portadas: la de la mayoría de sus libros. Sin él, la
    ficha del autor, que es donde cae «orden de los libros de…», no llevaba a ninguna (01/01/2027)."""
    paginas = Counter(saga['slug'] for b, _ in libros if b['id'] and (saga := saga_page_of(data, b)))
    slug, cuantos = paginas.most_common(1)[0] if paginas else (None, 0)
    if 2 * cuantos <= sum(1 for b, _ in libros if b['id']):
        return ''
    saga = next(s for s in amazon_sagas(data) if s['slug'] == slug)
    return f'<p class="bk-ver-todo"><a href="{saga_url(saga)}">Orden de lectura de «{esc(saga["nombre"])}»</a></p>'


def saga_carousels(filas, full=False, data=None):
    """Una fila de portadas por saga; cada una de `filas` es (nombre, libros) o (nombre, libros, nota al pie).
    `full`: insignia, nota y precio, como en la ficha de libro; con `data`, enlace a la página de cada saga."""
    rotulo = lambda n: n if _SAGA_DICHA.match(n) else 'Saga ' + n
    return ''.join(carousel(f'saga-{i}', rotulo(nombre), 'Libros de la saga ' + nombre, 'de la saga', libros, authors=False, full=full,
                            more=''.join(nota) + (saga_order_link(data, libros) if data else ''))
                   for i, (nombre, libros, *nota) in enumerate(filas, 1))


_SAGA_DICHA = re.compile(r'(?:saga|serie|trilog[ií]a|bilog[ií]a|duolog[ií]a|tetralog[ií]a|pentalog[ií]a|ciclo|colecci[oó]n)\b', re.I)


def saga_shelves(data, books, tope=None, full=False):
    """Las sagas de `books` en filas de portadas (ficha de sello, y de autor sin sagas en su texto propio)."""
    return saga_carousels(saga_rows(data, books)[:tope], full, data)


def author_saga_rows(a, t, by_key, filas):
    """Las sagas del autor: las del catálogo (`filas`) y las de su texto propio, sin repetir ninguna. La que el catálogo no
    tiene entera sale completa, con lo que falta en portada tipográfica y enlace a su búsqueda en Amazon."""
    clave = lambda nombre: orden_sagas.nombre_serie(orden_sagas.nombre_visible(nombre))
    salen, vistas = [], set()

    def la_del_catalogo(s):
        """Su fila del catálogo: la que se llama igual o, si no, la que tiene la mayoría de sus libros en esta («De la
        familia del Valle» y «Familia del Valle» son la misma)."""
        suyos = {edition_key(x) for x in s['libros']}
        libres = [f for f in filas if f[0] not in vistas]
        igual = next((f for f in libres if clave(f[0]) == clave(s['nombre'])), None)
        return igual or next((f for f in libres if 2 * sum(edition_key(x['titulo']) in suyos for x, _ in f[1]) > len(f[1])), (None, []))

    for s in t.get('sagas') or []:
        nombre, libros = la_del_catalogo(s)
        if nombre and all(edition_key(x) in by_key for x in s['libros']):
            continue
        vistas.add(nombre)
        por_numero = {why: b for b, why in libros if why}
        fila = []
        for n, titulo in zip(saga_numeros(s), s['libros']):
            why = f'Libro {n}' if n else None
            fila.append((by_key.get(edition_key(titulo)) or por_numero.get(why) or sin_ficha(titulo, a['nombre']), why))
        dentro, numeros = {b['id'] for b, _ in fila if b['id']}, {why for _, why in fila if why}
        claves = {edition_key(x) for x in s['libros']}
        # Lo que ha entrado en el catálogo después de escribirse el texto.
        nuevos = [(b, why) for b, why in libros if b['id'] not in dentro and why not in numeros and edition_key(b['titulo']) not in claves]
        fila += nuevos
        orden = [re.fullmatch(r'Libro (\d+)', why or '') for _, why in fila]
        if nuevos and all(orden):
            fila = [x for _, x in sorted(zip((int(m[1]) for m in orden), fila), key=lambda p: p[0])]
        salen.append((nombre or orden_sagas.nombre_visible(s['nombre']), fila, '' if nuevos else saga_gaps_note(s)))
    salen += [f for f in filas if f[0] not in vistas]
    return sorted(salen, key=lambda f: (-sum(not b.get('sin_ficha') for b, _ in f[1]), -len(f[1]), f[0]))


def saga_carousel(data, b):
    """«La saga X en orden» (David, 26/12): las entregas en orden de lectura con esta marcada «Estás aquí»."""
    if not (saga := saga_of(data, b)):
        return ''
    nombre, entregas, mio = saga
    hoy, page = ancla_publicados(data), saga_page_of(data, b)
    desde = 0 if mio < 5 else mio - 2  # que la de esta ficha se vea sin mover la fila
    filas = []
    for i, (numero, _) in list(enumerate(entregas))[desde:desde + SAGA_CAROUSEL]:
        filas.append((b if i == mio else _entrega(entregas[i], hoy), ' · '.join(x for x in ('Estás aquí' if i == mio else '', f'Libro {numero}' if numero else '') if x)))
    more = f'<p class="bk-ver-todo"><a href="{saga_url(page)}">Ver la saga entera</a></p>' if page and len(filas) < len(entregas) else ''
    return carousel('saga-libros', f'La saga «{nombre}» en orden', 'Libros de la saga', 'de la saga', filas, authors=False, full=True, here=b['id'], more=more)


def author_carousel(data, book):
    """«Otros libros de…» en la ficha (David, 25/12)."""
    books = author_carousel_books(data, book)
    return carousel('author-books', 'Otros libros de ' + book['autores'][0], 'Otros libros del autor', 'del autor', [(x, None) for x in books], authors=False, full=True) if books else ''


def biography_source_line(a):
    """La línea «Nota biográfica: …» con su enlace y su licencia; vacía si el autor no tiene nota con fuente."""
    if not a.get('biografia_breve') or not a.get('biografia_fuente_url'):
        return ''
    label = 'Nota biográfica: ' + esc(a.get('biografia_fuente_nombre') or 'editorial')
    if not third_party_links.dead(a['biografia_fuente_url']):
        label = '<a href="' + esc(a['biografia_fuente_url']) + '" target="_blank" rel="noopener noreferrer">' + label + ' ↗' + NEW_TAB + '</a>'
    return '<p class="catalogue-source">' + label + (' · Texto de Wikipedia con licencia CC BY-SA 4.0' if a.get('biografia_fuente_nombre') == 'Wikipedia' else '') + '</p>'


def en_prueba_enlace(a):
    """Mitad de los autores (fija por slug) a los que sus fichas de libro enlazan por su nombre y con lo que se busca junto
    a él. Search Console, diciembre de 2026: lo más buscado de un autor es «X libros en orden» y sus páginas salen en los
    puestos 8-12 enlazadas con un texto igual para todos. A los 28 días `scripts/medir_prueba_producto.py --prueba enlace`
    compara las dos mitades; si gana, se quita esta función."""
    return (zlib.crc32(a['slug'].encode()) >> 2) % 2 == 0


def author_link_text(a):
    """Texto del enlace de la ficha de libro a la de su autor. Solo promete el orden si esa página lo lleva."""
    if en_prueba_enlace(a) and len((AUTHOR_TEXTS.get(a['slug']) or {}).get('obras') or ()) > 1:
        return 'Todos los libros de ' + esc(a['nombre']) + ' en orden y por dónde empezar'
    return 'Todos sus libros y por dónde empezar'


def author_about(b):
    """«Sobre el autor»: foto, dos frases de nuestra presentación y enlace a su página, como en Penguin y Planeta. Sin texto
    propio, las de su nota biográfica, con la fuente a la vista; sin ninguna de las dos no sale."""
    a = _author_by_name(author_records()).get(b['autores'][0]) if b.get('autores') else None
    if a is None or a['nombre'] in COLLECTIVE_AUTHORS:
        return ''
    intro = ((AUTHOR_TEXTS.get(a['slug']) or {}).get('intro') or '').strip()
    source = '' if intro else biography_source_line(a)
    if not intro and source:
        intro = a['biografia_breve'].strip()
    if not intro:
        return ''
    text = ' '.join(re.split(r'(?<=[.!?])(?<!\b[A-ZÁÉÍÓÚÑ]\.)\s+(?=[«¿¡A-ZÁÉÍÓÚÑ])', intro)[:2])
    return ('<section class="bk-caja bk-autor" aria-labelledby="sobre-autor">' + author_photo(a) + '<div><h2 id="sobre-autor">Sobre ' + esc(a['nombre']) + '</h2><p>' + esc(text)
            + '</p>' + source + '<p><a href="' + author_url(a) + '">' + author_link_text(a) + '</a></p></div></section>')


# «Por dónde empezar» en la ficha (David, 23/12): qué leer primero de la saga o del autor de este libro. Solo con
# datos que lo sostienen (orden de la saga, valoraciones de Amazon de data/reading-amazon-audit.json); sin ellos no sale.
START_MIN_VOTES = 20  # valoraciones mínimas para que una nota cuente al comparar libros del mismo autor


@functools.lru_cache(maxsize=4)
def audit_ratings(root=None):
    """{libro_id: (nota, número de valoraciones)} de la auditoría de Amazon (data/reading-amazon-audit.json)."""
    try:
        payload = json.loads(((root or ROOT) / 'data/reading-amazon-audit.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    out = {}
    for ident, row in ((payload.get('libros') or {}) if isinstance(payload, dict) else {}).items():
        v = row.get('valoracion') if isinstance(row, dict) else None
        score, count = (v.get('puntuacion'), v.get('numero_valoraciones')) if isinstance(v, dict) else (None, None)
        if isinstance(score, (int, float)) and 1 <= score <= 5 and type(count) is int and count > 0:
            out[ident] = (float(score), count)
    return out


TITLE_VOLUME = re.compile(r'(?:^|\s)(\d{1,2})(?=\)|:|$)')  # «Para Dafne 2», «Solo un beso más (CAR HOCKEY 2)»


def saga_rank(b, authors, data=None):
    """Posición conocida de esta obra en su saga (0 = la primera) o None si no consta en ninguna saga. Sin saga en
    los datos, un número de tomo al final del título o del paréntesis («… 2)») cuenta como esa posición. Si está en una
    saga de la que solo se conoce un trozo, no es la primera: no consta que lo sea."""
    if (own := book_saga(b, authors, data)) is not None and (pos := saga_position(own, b['titulo'])) is not None:
        n = numero_en_saga(data, b, own) if data else pos + 1
        return n - 1 if n else max(pos, 1)
    s = b.get('saga_amazon')
    if isinstance(s, dict) and type(s.get('numero')) is int and s['numero'] > 0:
        return s['numero'] - 1
    volumes = [int(n) for n in TITLE_VOLUME.findall(b['titulo'])]
    return volumes[-1] - 1 if volumes and volumes[-1] > 0 else None


def _start_saga_item(data, b, authors):
    """(libro de la portada, título enlazado o no, motivo) del primero de la saga de esta ficha, o None si no hay orden fiable.

    Primero la saga del texto propio del autor (la del JSON-LD #orden-saga) y, si no, la serie de Amazon con página
    propia. El primero es el que lleva el número 1, no el primero que tenemos; si no está en el catálogo se dice. Si Amazon
    numera esta entrega de otra forma que la saga propia, no se dice nada; y el primer título de la saga propia solo se
    nombra si está en el catálogo o si Amazon confirma la posición de esta ficha."""
    own = book_saga(b, authors, data)
    numbered = b.get('saga_amazon') if isinstance(b.get('saga_amazon'), dict) and type(b['saga_amazon'].get('numero')) is int else None
    if own and len(own['libros']) >= 2 and (pos := saga_position(own, b['titulo'])) is not None:
        numero = numero_en_saga(data, b, own)
        if not numero or (numbered and numbered['numero'] != numero):
            return None
        name = own['nombre']
        if numero == 1:
            others = {edition_key(x) for i, x in enumerate(own['libros']) if i != pos} - {edition_key(b['titulo'])}
            if not numbered and not any(edition_key(x['titulo']) in others for x in same_author_books(data, b)):
                return None
            return b, '<strong>' + esc(display_title(b['titulo'])) + '</strong>', 'Es el primer libro de la saga «' + name + '»: puedes empezar por aquí.'
        first = next((x for x, n in zip(own['libros'], saga_numeros(own)) if n == 1), None)
        if first is None:  # un título anterior sin número podría ser el primero
            return None if None in saga_numeros(own)[:pos] else _start_missing_first(data, b, name, numero, authors)
        key = edition_key(first)
        anchor = ancla_publicados(data)
        hits = sorted((x for x in same_author_books(data, b) if edition_key(x['titulo']) == key),
                      key=lambda x: (x.get('idioma') != 'es', not is_released(x, anchor), x['id']))
        if not hits and not numbered:
            return None
        shown = ('<a href="' + url(hits[0]) + '">' + esc(display_title(hits[0]['titulo'])) + '</a>') if hits else esc(first)
        aviso = '' if hits else ', aunque todavía no tiene ficha en este catálogo'
        return hits[0] if hits else sin_ficha(first, b['autores'][0]), '<strong>' + shown + '</strong>', 'Es el primer libro de la saga «' + name + '»' + aviso + '; este es el ' + str(numero) + '.º en el orden de lectura.'
    page = saga_page_of(data, b)
    if page and page['entregas'][0]['numero'] == 1:
        entry = page['entregas'][0]
        name = page['nombre']
        if any(e['id'] == b['id'] for e in entry['ediciones']):
            return b, '<strong>' + esc(display_title(b['titulo'])) + '</strong>', 'Es el libro 1 de la saga «' + name + '»: puedes empezar por aquí.'
        first, numero = entry['libro'], saga_number_of(page, b)
        return (first, '<strong><a href="' + url(first) + '">' + esc(display_title(first['titulo'])) + '</a></strong>',
                'Es el libro 1 de la saga «' + name + '»' + ('; este es el libro ' + str(numero) if numero else '') + '.')
    if page:
        return _start_missing_first(data, b, page['nombre'], saga_number_of(page, b), authors)
    if numbered and not amazon_coleccion(data, b):
        return _start_missing_first(data, b, amazon_saga_name(b), numbered['numero'], authors)
    return None


def _start_missing_first(data, b, name, numero, authors):
    """Entrada de «Por dónde empezar» de un tomo del que consta el número pero cuya lista no trae el libro 1. Si el 1 ya
    tiene ficha (entró después de escribirse el texto del autor) se enlaza; si no, se dice, con su título solo si consta
    en la lista contrastada del autor. None si el 1 solo está en otro idioma o si ese tipo de libro no se lee en orden."""
    if not numero or numero < 2 or not b.get('autores'):
        return None
    clave = orden_sagas.nombre_serie(name)
    obras = author_obras(data, {'nombre': b['autores'][0]})
    if not obras.con_orden(b['titulo'], clave) or coherencia_sagas.contradice(b['titulo'], name, numero):
        return None
    a = _author_by_name(authors).get(b['autores'][0])
    conocido = coherencia_sagas.primero_conocido(clave, name, (author_own(data, a) if a else None) or {}, obras)
    if titulo := coherencia_sagas.primera_obra(name, obras) or (conocido[0] if conocido and conocido[1] else None):
        key, anchor = edition_key(titulo), ancla_publicados(data)
        hits = sorted((x for x in same_author_books(data, b) if edition_key(x['titulo']) == key and x.get('idioma') == b.get('idioma')),
                      key=lambda x: (not is_released(x, anchor), x['id']))
        return (hits[0], '<strong><a href="' + url(hits[0]) + '">' + esc(display_title(hits[0]['titulo'])) + '</a></strong>',
                'Es el libro 1 de la saga «' + name + '»; este es el libro ' + str(numero) + '.') if hits else None
    if conocido:
        return (sin_ficha(display_title(conocido[0]), b['autores'][0]), '<strong>' + esc(display_title(conocido[0])) + '</strong>', 'Es el libro 1 de la saga «' + name + '», aunque '
                'todavía no tiene ficha en este catálogo; este es el libro ' + str(numero) + '.')
    return (None, '<strong>' + esc('Libro 1 de la saga «' + name + '»') + '</strong>',
            'El orden de lectura empieza por él, pero todavía no tiene ficha en este catálogo; este es el libro ' + str(numero) + '.')


def _start_author_item(data, b, authors):
    """(libro, título enlazado, motivo) del libro mejor valorado en Amazon del autor de esta ficha, o None.

    Solo con una firma individual y dos o más obras del autor en el catálogo con START_MIN_VOTES valoraciones o más; una
    entrega que no es la primera de su saga no cuenta (no es por donde empezar) y un empate en la nota no da ganador."""
    if len(b['autores']) != 1 or b['autores'][0] in COLLECTIVE_AUTHORS:
        return None
    ratings = audit_ratings()
    works = {}
    for x in same_author_books(data, b):
        works.setdefault(edition_key(x['titulo']), []).append(x)
    if len(works) < 2:
        return None
    scored = []
    for key, editions in works.items():
        rated = [(ratings[e['id']], e) for e in editions if e['id'] in ratings and ratings[e['id']][1] >= START_MIN_VOTES]
        if not rated or any((r := saga_rank(e, authors, data)) is not None and r > 0 for e in editions):
            continue
        (score, count), best = max(rated, key=lambda t: (t[0][1], t[1]['idioma'] == 'es', t[1]['id']))
        scored.append((round(score, 1), count, key, best))
    if len(scored) < 2:
        return None
    scored.sort(key=lambda t: (-t[0], -t[1]))
    if scored[0][0] == scored[1][0]:
        return None
    _, _, key, best = scored[0]
    name = b['autores'][0]
    reason = (f'De los {len(scored)} libros de {name} en el catálogo con {START_MIN_VOTES} valoraciones o más en Amazon, '
              'es el de nota más alta')
    if key == edition_key(b['titulo']):
        return b, '<strong>' + esc(display_title(b['titulo'])) + '</strong>', reason + ': buen libro para empezar.'
    return best, '<strong><a href="' + url(best) + '">' + esc(display_title(best['titulo'])) + '</a></strong>', reason + '.'


def start_reading(data, b, authors=None):
    """Bloque «Por dónde empezar» de la ficha: hasta dos entradas (saga y autor) con el diseño del de las páginas de
    autor (catalogue-author-start); '' si ninguna tiene datos fiables."""
    authors = author_records() if authors is None else authors
    items = [x for x in (_start_saga_item(data, b, authors), _start_author_item(data, b, authors)) if x]
    if len(items) == 2 and items[0][1] == items[1][1]:
        items = [(*items[0][:2], items[0][2] + ' ' + items[1][2])]
    if not items:
        return ''
    return detail_question('¿Por dónde empezar?', motivos(items, 'ol'), 'catalogue-book-start')


def render_detail_page(template,main,canonical,title,description,schema,b=None):
    template = template.replace('{{reading_channels}}', esc(json.dumps(catalogue_channels(), ensure_ascii=False)))
    # 27/12: la marca es lo primero que sobra. Antes se cortaba el título y se le pegaba un código («Planeta Gastro… · b3214d75»).
    title = title if len(title) <= 75 else title.removesuffix(' | David Porto Díaz')
    if len(title) > 75:
        title = title[:63].rsplit(' ', 1)[0] + ' · ' + hashlib.sha256(canonical.encode()).hexdigest()[:8]
    page=template.replace('{{catalogue_shortcuts}}','').replace('{{catalogue}}','')
    page=re.sub(r'<main\b[\s\S]*?</main>',lambda _:main,page,count=1)
    page=re.sub(r'<title>.*?</title>',lambda _:'<title>'+esc(title)+'</title>',page,count=1)
    description=visible_meta(description)
    values={'description':description,'og:title':title,'og:description':description,'og:url':canonical,'twitter:title':title,'twitter:description':description}
    if b:
        values.update({'og:image':SITE+b['portada_local'],'og:image:alt':'Portada de '+display_title(b['titulo']),'og:image:width':b['portada_ancho'],'og:image:height':b['portada_alto'],'twitter:image':SITE+b['portada_local'],'twitter:image:alt':'Portada de '+display_title(b['titulo'])})
    book=next((n for n in schema.get('@graph',[]) if n.get('@type') in ('Book',['Book','Product'])),None)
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
    """Géneros del autor por número de libros (los temas no cuentan como «escribe»). Se cuentan por nombre: la categoría de
    Amazon y la propia se llaman igual y Eloy Moreno salía con «Infantil y juvenil» dos veces (02/01)."""
    counted = {}
    for b in selected:
        for c in amazon_genres(b) or public(categories(data, b)):
            if c['tipo'] == 'genero':
                counted.setdefault(c['nombre'].casefold(), [c, 0])[1] += 1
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


def author_faq(a, selected, genres, anchor, own=None):
    """Preguntas con respuesta en los propios datos: lo que se busca de un autor y lo que un buscador o una IA puede citar."""
    name, out = a['nombre'], []
    released = [b for b in selected if (b.get('fecha_publicacion') or '') <= anchor]
    upcoming = sorted((b for b in selected if (b.get('fecha_publicacion') or '') > anchor), key=lambda b: b['fecha_publicacion'])
    if upcoming:
        # «En España» solo si la edición lo es: Amazon.es vende también las de México o Estados Unidos.
        aqui = [b for b in upcoming if en_espana(b)]
        b, reedicion = proximo(released, aqui or upcoming, {name} if a.get('fallecimiento') else frozenset())
        donde = ' en España' if aqui else f' (edición de {extranjera(b)})' if extranjera(b) else ''
        question = f'¿Hay nuevas ediciones de {name}?' if reedicion else f'¿Qué libros de {name} se publican próximamente?'
        out.append((question, f'{"La próxima reedición" if reedicion else "Su próximo libro"}{donde} es «{b["titulo"]}», con salida prevista ' + _on_date(life_date_label(b['fecha_publicacion'])) + (f' en {b["editorial"].rstrip(".")}' if sello_real(b) else '') + '.'))
    if released:
        espanolas = [b for b in released if en_espana(b)]
        b = (espanolas or released)[0]
        when = publication_date_label(b)
        fechados = sorted(((x['fecha_publicacion'], x) for x in espanolas or released if x.get('fecha_publicacion')), key=lambda x: (x[0], x[1]['titulo']), reverse=True)
        obra = ultima_obra(fechados, own)[0] if own and fechados else b
        antes = ''
        if edition_key(obra['titulo']) != edition_key(b['titulo']):  # misma regla que «Última publicación» en la cabecera
            antes = f'Su obra más reciente en este catálogo es «{obra["titulo"]}», publicada ' + _on_date(publication_date_label(obra)) + '. '
        pregunta = f'¿Cuál es el último libro de {name}' + (' publicado en España?' if espanolas else '?')
        nuevo, mas_nueva = released[0], ''
        if nuevo is not b and edition_key(nuevo['titulo']) != edition_key(b['titulo']) and (nuevo.get('fecha_publicacion') or '') > (b.get('fecha_publicacion') or ''):
            mas_nueva = f' Después ha salido «{nuevo["titulo"]}»' + (f', en edición de {extranjera(nuevo)}' if extranjera(nuevo) else '') + '.'
        out.append((pregunta, antes + f'En este catálogo, la edición {"" if nuevo is b else "española "}más reciente es «{b["titulo"]}»' + (', publicada ' + _on_date(when) if when else '') + (f' por {b["editorial"].rstrip(".")}' if sello_real(b) else '') + (f' (edición de {extranjera(b)})' if extranjera(b) else '') + '.' + mas_nueva))
    if a.get('nacimiento'):
        answer = _on_date(life_date_label(a['nacimiento']))
        if a.get('fallecimiento'):
            answer += '; falleció ' + _on_date(life_date_label(a['fallecimiento']))
        out.append((f'¿Cuándo nació {name}?', answer[0].upper() + answer[1:] + '.'))
    if genres:
        names = [g['nombre'].lower() for g in genres[:3]]
        out.append((f'¿Qué tipo de libros escribe {name}?', 'En este catálogo, sobre todo ' + (', '.join(names[:-1]) + ' y ' + names[-1] if len(names) > 1 else names[0]) + '.'))
    titles = ', '.join('«' + b['titulo'] + '»' for b in selected[:3])
    label = amazon_author_label(a, selected)
    if label == 'Un libro en Amazon':
        # El botón lleva a Amazon, no a una ficha de esta web: se nombra el libro (prueba en vivo GPT 15/12, hallazgo 7).
        book = next(b for b in _newest_first(list(selected)) if amazon_asin(amazon_destination(b)))
        cta = f', y el botón «Un libro en Amazon» abre en Amazon.es «{book["titulo"]}», su libro más reciente con enlace comprobado'
    else:
        cta = {'Sus libros en Amazon': ', y el botón «Sus libros en Amazon» abre su página de autor en Amazon',
               'Buscar en Amazon': ', y el botón «Buscar en Amazon» busca sus libros por nombre en Amazon.es'}[label]
    out.append((f'¿Dónde comprar los libros de {name}?', 'Las fichas del catálogo incluyen enlaces a Amazon.es cuando están disponibles' + (f' ({titles}' + (' y más)' if len(selected) > 3 else ')') if titles else '') + cta + '.'))
    return out


EDITION_WORDS = re.compile(r'edicion|ed\.|bolsillo|ilustrad[ao]|coleccionista|limitad[ao]|especial|exclusiva|aniversario|rustica|tapa (?:dura|blanda)|cartone|estuche|best ?seller|booket|debolsillo|movie tie|serie de netflix')
EDITION_NOISE = EDITION_NOISE_SHARED
BRACKETS = re.compile(r'\(([^)]*)\)|\[([^\]]*)\]')
EDITION_INNER_BRACKET = re.compile(r'\[[^\]()]*\](?=[^()]*\))')  # corchete dentro de un paréntesis


def _plain(title):
    return unicodedata.normalize('NFKD', title).encode('ascii', 'ignore').decode().casefold()


# Funciones puras del título, memorizadas (17/12): el build las pedía ~850.000 veces para ~26.000 títulos (68 s).
@functools.lru_cache(maxsize=None)
def edition_key(title):
    """Misma obra en otra edición: título sin acentos, sin marcas de edición ni paréntesis («(Bolsillo)»,
    «(Biblioteca Agatha Christie)»). Los paréntesis que distinguen obras los separa `group_editions`."""
    return work_key(title, subtitle=False)


# Paréntesis que, enteros, dicen que el libro es OTRA cosa que el texto original: «Odisea (cómic)» no es una edición de
# «Odisea». Solo el paréntesis completo: «(Mi primer cómic)» es una colección y «Austral Cómic» un sello.
# También las colecciones que solo publican adaptaciones («Clásicos a Medida» de Anaya, «Clásicos en cómic» de SM).
ADAPTATION_BRACKET = re.compile(r'\((?:(?:clasicos - )?clasicos a medida|clasicos en comic|pack con[^)]*|album ilustrado|edicion[^)]{0,30} adaptada|(?:el )?comic(?: europeo| clasico)?|la novela original|(?:la )?novela grafica|manga|graphic novel|adaptad[ao][^)]{0,40}|'
                                r'version (?:libre|juvenil|infantil)|resumen)\)')


# Lo mismo tras dos puntos: «Soldados de Salamina: Novela Gráfica/ Graphic Novel» no es la novela de Cercas.
ADAPTATION_SUBTITLE = re.compile(r':\s*(?:la )?(novela grafica)\b')


@functools.lru_cache(maxsize=None)
def adaptation_kind(title):
    """'comic', 'novela grafica'… si el título lo marca como adaptación; '' si es el texto de siempre."""
    plain = _plain(title)
    if hit := ADAPTATION_SUBTITLE.search(plain):
        return hit[1]
    hit = ADAPTATION_BRACKET.search(plain)
    return hit.group(0).strip('()').removeprefix('la ').removeprefix('el ') if hit else ''


def work_group_key(title):
    """Clave de «misma obra»: la de edición más el tipo de adaptación, para que un cómic no cuelgue de la novela."""
    return edition_key(title), adaptation_kind(title)


@functools.lru_cache(maxsize=None)
def edition_subject(title):
    """Lo que dicen los paréntesis que no son marca de edición: «(Química)» → «quimica»; «(Bolsillo)» → ''."""
    # Una marca de edición entre corchetes dentro del paréntesis de serie («(Harry Potter [edición ilustrada] 3)») se
    # quita antes: si no, el paréntesis entero contaba como marca de edición y se perdía la serie con su número, y la
    # ficha recomendaba dos ediciones del mismo tomo (#2635, 22/12/2026).
    plain = EDITION_INNER_BRACKET.sub(' ', ADAPTATION_BRACKET.sub(' ', _plain(title)))
    parts = [a or b for a, b in BRACKETS.findall(plain)]  # la adaptación ya va en la clave
    manga = 'manga' in plain  # «My Hero Academia nº 01 (novela): 1 (Manga Shonen)» no es el tomo 1 del manga
    return ' '.join(p for p in (_bracket_key(p) for p in parts if not EDITION_WORDS.search(p))
                    if manga or p not in COLLECTIONS).strip()


def _bracket_key(text):
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


# Colecciones de editorial aprendidas del catálogo: un paréntesis que llevan libros de 3 autores o más. «(Novela)» de
# Booket y «(Autores Españoles e Iberoamericanos)» de Planeta no hacen de «Mamá está dormida» dos obras: así se quedaban
# partidas 229 obras, sin comparador de ediciones y contadas dos veces en la página del autor (27/12/2026).
COLLECTIONS: set = set()
COLLECTION_AUTHORS = 3
# Un tomo no es una colección aunque lo lleven muchos autores.
NOT_A_COLLECTION = re.compile(r'\d|\b(?:tomo|volumen|vol|parte|libro [ivx]+)\b')


def learn_collections(books):
    '''Rellena COLLECTIONS con el catálogo entero. Vacía las claves memorizadas, que dependen de ella.'''
    authors = {}
    for b in books:
        plain = EDITION_INNER_BRACKET.sub(' ', ADAPTATION_BRACKET.sub(' ', _plain(b['titulo'])))
        for a, c in BRACKETS.findall(plain):
            if (key := _bracket_key(a or c)) and b.get('autores') and not NOT_A_COLLECTION.search(key):
                authors.setdefault(key, set()).add(b['autores'][0])
    COLLECTIONS.clear()
    COLLECTIONS.update(k for k, who in authors.items() if len(who) >= COLLECTION_AUTHORS)
    edition_subject.cache_clear()


def group_editions(selected):
    """[(principal, [otras ediciones])] en el orden de `selected`; la principal es la primera (la más reciente).
    Dentro de un mismo título, dos paréntesis distintos que no son de edición («(Química)», «(Hostelería y
    Turismo)») son obras distintas; uno solo (una colección, una serie) no separa nada."""
    groups = {}
    for b in selected:
        groups.setdefault(work_group_key(b['titulo']), []).append(b)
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


NUMERO_COLECCION = re.compile(r':\s*(\d{1,4})\s*(?=\(|$)')  # «Al este del Edén: 496 (Andanzas)»
CORTE_TITULO = re.compile(r'(?:[:(\[]|\.\s+(?=(?:nueva |primera |esta )?edicion\b))')


def partes_titulo(titulo):
    """(obra, subtítulo, número de colección, {paréntesis}) para comparar dos ediciones; la obra es lo que va antes del primer
    corte. Las marcas de edición («Edición ilustrada», «(Bolsillo)») no cuentan en ninguna parte."""
    plano = _plain(titulo)
    numero = NUMERO_COLECCION.search(plano)
    plano = NUMERO_COLECCION.sub(' ', plano)
    base, resto = CORTE_TITULO.split(plano, 1)[0].rstrip(), ''
    if len(base) < len(plano):
        resto = plano[len(base):]
    parentesis = {k for k in (_bracket_key(a or b) for a, b in BRACKETS.findall(resto) if not EDITION_WORDS.search(a or b)) if k}
    trozos = [' '.join(re.findall(r'\w+', t)) for t in re.split(r'[:.]|\s-\s', BRACKETS.sub(' ', resto)) if not EDITION_WORDS.search(t)]
    subtitulo = ' '.join(dict.fromkeys(t for t in trozos if t))
    return ' '.join(re.findall(r'\w+', base)), subtitulo, int(numero[1]) if numero else 0, parentesis


def otras_ediciones(books):
    """{id: [las demás ediciones de la misma obra con página]}, de la más reciente a la más antigua.

    Mismo primer autor y misma obra antes del subtítulo, y nada que las separe: ni el número de entrega, ni ser cómic una y la
    otra no, ni más del doble y medio de páginas (una adaptación), ni dos subtítulos distintos. Dos paréntesis distintos valen
    si son colecciones, es decir, si los llevan libros de tres autores o más: «(Clásicos)» sí, «(Asómate y mira)» no. En la
    misma editorial, además, las dos sinopsis tienen que hablar de lo mismo."""
    por_obra, usan = {}, {}
    for b in books:
        if not b.get('autores') or not portada_provisional.en_la_web(b):
            continue
        obra, subtitulo, numero, parentesis = partes_titulo(b['titulo'])
        for k in parentesis:
            usan.setdefault(k, set()).add(b['autores'][0])
        if obra:
            por_obra.setdefault((b['autores'][0], obra, adaptation_kind(b['titulo'])), []).append((b, subtitulo, numero, parentesis))

    def parecidas(a, b, minimo):
        x, y = (set(re.findall(r'\w{5,}', _plain(e.get('sinopsis_completa') or e.get('sinopsis') or ''))) for e in (a, b))
        return bool(x and y) and len(x & y) >= minimo * min(len(x), len(y))

    def misma(uno, otro):
        (a, sub_a, num_a, par_a), (b, sub_b, num_b, par_b) = uno, otro
        paginas = sorted((a.get('numero_paginas') or 0, b.get('numero_paginas') or 0))
        entregas = entrega(a['titulo']), entrega(b['titulo'])
        if (paginas[0] and paginas[1] > paginas[0] * 2.5) or (all(entregas) and entregas[0] != entregas[1]):
            return False
        if re.findall(r'\d+', sub_a) != re.findall(r'\d+', sub_b) or (num_a and num_b and num_a != num_b):
            return False
        if sub_a == sub_b and par_a == par_b and num_a == num_b:
            return True
        # Dos subtítulos distintos suelen ser dos títulos de una serie («Tom Gates: Planes geniales»): ahí se pide casi el mismo texto.
        if parecidas(a, b, 0.75 if sub_a and sub_b and sub_a != sub_b else 0.4):
            return True
        raros = [k for k in par_a ^ par_b if len(usan[k]) < 3]
        return not (raros or 0 < num_a + num_b < 20 or (sub_a and sub_b and sub_a != sub_b) or a.get('editorial') == b.get('editorial'))
    out = {}
    for libros in por_obra.values():
        libros.sort(key=lambda x: (edition_date(x[0]), x[0]['id']), reverse=True)
        for uno in libros if len(libros) > 1 else ():
            demas = [otro[0] for otro in libros if otro[0]['id'] != uno[0]['id'] and misma(uno, otro)]
            if demas:
                out[uno[0]['id']] = demas
    return out


def editions_carousel(b):
    """«Otras ediciones de este libro»: portada, encuadernación, editorial y año de cada una; '' si no hay."""
    demas = OTRAS_EDICIONES.get(b['id'])
    if not demas:
        return ''
    rasgos = [(e, ' · '.join(x for x in (edition_format(e), e.get('editorial'), edition_date(e)[:4]) if x)) for e in demas]
    return carousel('otras-ediciones', 'Otras ediciones de este libro', 'Otras ediciones de ' + faq_title(b), 'de otras ediciones', rasgos, authors=False, full=True)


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
    _SIMILAR_MODEL.pop('listas_de', None)  # las listas guardadas eran de otro catálogo
    return model


SIMILAR_GUARDADOS = 40


def autores_conocidos(books):
    """{autor: valoraciones de su libro más valorado en Amazon}: cuánta gente lo ha leído."""
    def compute():
        votos, out = audit_ratings(), {}
        for b in books:
            n = votos.get(b['id'], (0, 0))[1]
            for nombre in b['autores']:
                out[nombre] = max(out.get(nombre, 0), n)
        return out
    return una_vez('autores-conocidos', (books,), compute)


def autores_vecinos(books):
    """{autor: [autores cuyos libros miran o compran en Amazon las mismas personas]}, los de más coincidencias primero."""
    def compute():
        por_id, cuenta = {b['id']: b for b in books}, {}
        for b in books:
            for otro in {*(b.get('tambien_vieron') or ()), *(b.get('tambien_compraron') or ())}:
                o = por_id.get(otro)
                # Dos libros con un autor en común no dicen nada de los demás que los firman.
                if not o or set(o['autores']) & set(b['autores']):
                    continue
                for x in b['autores']:
                    for y in o['autores']:
                        if x not in COLLECTIVE_AUTHORS and y not in COLLECTIVE_AUTHORS:
                            cuenta.setdefault(x, Counter())[y] += 1
                            cuenta.setdefault(y, Counter())[x] += 1
        conocidos = autores_conocidos(books)
        return {x: sorted(c, key=lambda y: (-c[y], -conocidos.get(y, 0), y)) for x, c in cuenta.items()}
    return una_vez('autores-vecinos', (books,), compute)


def similar_authors(a, data, books, all_authors, limit=6):
    """Autores parecidos: primero los que comparten lectores en Amazon; después, los de los mismos géneros, pesando más los
    géneros poco frecuentes (un género que escriben todos no acerca a nadie) y normalizando por la amplitud (coseno).

    Entre géneros igual de cercanos, los más leídos, repartidos de forma estable según quién pregunta. Desempatar por
    nombre hacía que el 80 % de los autores enlazados empezara por «A» (01/01/2027)."""
    by_author, weight, norms = similar_model(data, books)
    propio = a['nombre']
    registro = una_vez('autores-por-nombre', (all_authors,), lambda: {o['nombre']: o for o in all_authors})
    elegidos = [registro[n] for n in autores_vecinos(books).get(propio, ()) if n in registro][:limit]
    mine = by_author.get(propio, set())
    if not mine or len(elegidos) >= limit:
        return elegidos
    norm_mine = norms[propio] or 1
    # Los mismos géneros dan los mismos candidatos: con una página por cada uno de los 26.000 autores, compararlos todos
    # con todos no acaba. Se guardan por niveles de cercanía y cada autor ordena los suyos.
    if _SIMILAR_MODEL.get('listas_de') is not all_authors:
        _SIMILAR_MODEL.update(listas={}, listas_de=all_authors, grupos=_grupos_por_genero(all_authors, by_author, autores_conocidos(books)))
    hechas, clave = _SIMILAR_MODEL['listas'], frozenset(mine)
    if clave not in hechas:
        hechas[clave] = _niveles_parecidos(mine, weight, norms, norm_mine, autores_conocidos(books))
    vistos = {propio, *(o['nombre'] for o in elegidos)}
    for nivel in hechas[clave]:
        for o in sorted(nivel, key=lambda o: hashlib.md5((propio + '|' + o['nombre']).encode(), usedforsecurity=False).digest()):
            if o['nombre'] not in vistos:
                elegidos.append(o)
                if len(elegidos) == limit:
                    return elegidos
    return elegidos


def _niveles_parecidos(mine, weight, norms, norm_mine, conocidos):
    """Candidatos por niveles de cercanía de géneros (de décima en décima), cada uno con sus autores más leídos.

    Se puntúa cada combinación de géneros, no cada autor, y solo las que comparten alguno (31/12/2026: autor por autor,
    preparar la cola de textos y publicarlos pasaba de una hora)."""
    grupos, con_genero = _SIMILAR_MODEL['grupos']
    suma = {}
    for g in sorted(mine):
        for i in con_genero.get(g, ()):
            suma[i] = suma.get(i, 0) + weight[g] ** 2
    puntuados = {}
    for i, total in suma.items():
        score = round(total / (norm_mine * (norms[grupos[i][0]] or 1)), 9)
        if score >= 0.35:
            puntuados.setdefault(round(score, 1), []).extend(grupos[i][1][:SIMILAR_GUARDADOS])
    niveles, cuantos = [], 0
    for score in sorted(puntuados, reverse=True):
        niveles.append(sorted(puntuados[score], key=lambda o: (-conocidos.get(o['nombre'], 0), o['nombre']))[:SIMILAR_GUARDADOS])
        cuantos += len(niveles[-1])
        if cuantos >= SIMILAR_GUARDADOS:
            break
    return niveles


def _grupos_por_genero(all_authors, by_author, conocidos):
    """Autores que comparten exactamente los mismos géneros (los más leídos primero), y qué grupos tiene cada género."""
    por_clave = {}
    for o in all_authors:
        generos = by_author.get(o['nombre'])
        if generos and o['nombre'] not in COLLECTIVE_AUTHORS:
            por_clave.setdefault(frozenset(generos), []).append(o)
    grupos, con_genero = [], {}
    for generos, autores in por_clave.items():
        for g in generos:
            con_genero.setdefault(g, []).append(len(grupos))
        grupos.append((autores[0]['nombre'], sorted(autores, key=lambda o: (-conocidos.get(o['nombre'], 0), o['nombre']))))
    return grupos, con_genero


AUTHOR_WORK_NUMBER = re.compile(r'\s*:\s*(\d{1,4})\s*$')


def author_work_title(title, b):
    """Título de una obra del catálogo en el texto del autor sin el número de colección de Amazon que arrastra
    («Una historia romántica: 694», n.º 694 de Andanzas; t22, 24/12): solo si la tarjeta de su ficha tampoco lo
    muestra. Se conserva la grafía del texto del autor."""
    m = AUTHOR_WORK_NUMBER.search(title)
    if not m or re.search(r':\s*' + m.group(1) + r'\b', display_title(b['titulo'])):
        return title
    return title[:m.start()]


def amazon_title_search(title, author):
    """Búsqueda en Amazon de un título que no está en el catálogo."""
    return amazon_es('https://www.amazon.es/s?k=' + quote(title + ' ' + author) + '&i=stripbooks&tag=' + AUTHOR_TAG)


def author_title_link(title, a, by_key):
    """Título de una obra: a su ficha si está en el catálogo; si no, a la búsqueda de Amazon con el autor y el tag."""
    b = by_key.get(edition_key(title))
    if b:
        return '<a href="' + url(b) + '">' + esc(author_work_title(title, b)) + '</a>'
    return ('<a href="' + esc(amazon_title_search(title, a['nombre'])) + '" target="_blank" rel="sponsored nofollow noopener noreferrer">' + esc(title)
            + ' <span aria-hidden="true">↗</span>' + NEW_TAB + '</a>')


def work_year_label(year):
    """Año de una obra en la ficha de autor: los a. C. llegan en negativo (Lao-Tse, Homero)."""
    return f'{-year} a. C.' if year < 0 else str(year)


def obras_en_orden(t):
    """Obras del texto propio por año y, las de una misma saga en un mismo año, por su número: «Marfil» (Enfrentados 1)
    salía detrás de «Ébano» (Enfrentados 2), las dos de 2019 (26/12/2026). El resto conserva su orden."""
    puesto = {(s['nombre'], edition_key(x)): i for s in t.get('sagas') or [] for i, x in enumerate(s['libros'])}
    obras = sorted(t['obras'], key=lambda w: w['anio'])
    huecos = {}
    for i, w in enumerate(obras):
        if (w.get('saga'), edition_key(w['titulo'])) in puesto:
            huecos.setdefault((w['anio'], w['saga']), []).append(i)
    for (_, saga), sitio in huecos.items():
        for i, w in zip(sitio, sorted((obras[i] for i in sitio), key=lambda w: puesto[(saga, edition_key(w['titulo']))])):
            obras[i] = w
    return obras


_AUTHOR_BY_NAME: dict = {}


def _author_by_name(authors):
    """{nombre: primer autor con ese nombre} de `authors`, como el next() que recorría la lista en cada ficha; se
    rehace si cambia la lista (otro objeto u otra longitud)."""
    hit = _AUTHOR_BY_NAME.get('v')
    if hit and hit[0] is authors and hit[1] == len(authors):
        return hit[2]
    by_name = {}
    for a in authors:
        by_name.setdefault(a['nombre'], a)
    _AUTHOR_BY_NAME['v'] = (authors, len(authors), by_name)
    return by_name


def author_obras(data, a):
    """Lo que el catálogo declara de los libros de este autor (número, serie y grupo): `coherencia_sagas.Obras`."""
    def por_autor():
        out = {}
        for x in published_books(data):
            for nombre in dict.fromkeys(x.get('autores') or []):
                out.setdefault(nombre, []).append(x)
        return out

    def obras():
        colecciones = cached(data, 'colecciones', lambda: orden_sagas.colecciones(published_books(data)))
        return coherencia_sagas.Obras(cached(data, 'libros-de-autor', por_autor).get(a['nombre'], []), edition_key, colecciones,
                                      lambda x: book_group(categories(data, x), x))
    return cached(data, ('obras-de-autor', a['nombre']), obras)


def author_own(data, a):
    """El texto propio de este autor como se publica: contrastado con los números reales de sus sagas, o None. La IA que lo
    escribió solo vio los libros del catálogo y daba por principio de la saga el primero que teníamos (29/12/2026)."""
    t = AUTHOR_TEXTS.get(a.get('slug'))
    return cached(data, ('texto-de-autor', a['slug']), lambda: coherencia_sagas.normaliza(t, author_obras(data, a))) if t else None


def saga_numeros(saga):
    """Número real de cada título de la saga (None donde no se sabe). Una saga sin contrastar no los trae: ninguno."""
    return saga.get('numeros') or [None] * len(saga['libros'])


def numero_en_saga(data, b, saga):
    """Número real de este libro en la saga de su autor, o None si no consta: el de la lista contrastada o, si calla, el que
    declara Amazon para esa misma serie."""
    pos = saga_position(saga, b['titulo'])
    if pos is not None and (n := saga_numeros(saga)[pos]):
        return n
    amazon = orden_sagas._amazon(b)
    return amazon[1] if amazon and amazon[0] == orden_sagas.nombre_serie(saga['nombre']) and not amazon_coleccion(data, b) else None


def book_saga(b, authors, data=None):
    """Saga del texto propio del primer autor que incluye esta obra (misma obra en otra edición cuenta), o None. Con
    `data`, contrastada con el catálogo y con sus `numeros`."""
    a = _author_by_name(authors).get(b['autores'][0]) if b.get('autores') else None
    key = edition_key(b['titulo'])
    own = (author_own(data, a) if data else AUTHOR_TEXTS.get(a.get('slug'))) if a else None
    for s in (own or {}).get('sagas') or []:
        if any(edition_key(x) == key for x in s['libros']):
            return s
    return None


def saga_position(saga, title):
    """Posición (desde 0) de este libro en el orden de lectura de su saga, o None si no consta.

    La lista de la saga distingue entregas con paréntesis que `edition_key` descarta («Justice Society of America
    (2007)» y «(2022)», «Harley Quinn (2013-2016)» y «(Rebirth, 2016)»): con varias entradas de la misma clave la ficha
    decía siempre «libro 2 de 3» y el JSON-LD marcaba las dos como esta ficha. Se elige la que más palabras de paréntesis
    comparte con el título (a igualdad, la primera)."""
    key = edition_key(title)
    hits = [i for i, x in enumerate(saga['libros']) if edition_key(x) == key]
    if len(hits) < 2:
        return hits[0] if hits else None
    mine = set(edition_subject(title).split())
    return max(hits, key=lambda i: (len(mine & set(edition_subject(saga['libros'][i]).split())), -i))


def similar_section(a, similar, portadas):
    """«Si te gusta X»: (ancla, rótulo, tarjetas) de [(autor, motivo)], cada uno con la portada de un libro suyo."""
    return ('parecidos', 'Si te gusta ' + esc(a['nombre']), motivos(
        (portadas.get(o['nombre']), '<strong><a href="' + esc(author_url(o)) + '">' + esc(o['nombre']) + '</a></strong>', m) for o, m in similar))


def libro_de_autor(nombre, books):
    """El libro con que se ilustra a un autor: el que mejor se vende de los suyos; None si no tiene ninguno."""
    def compute():
        return next(iter(best_selling_works(libros_por(books, 'por-autor', lambda b: b['autores']).get(nombre, ()), 1)), None)
    return una_vez('libro-de-autor:' + nombre, (books,), compute)


def tabla_obras(obras, link):
    """Obras de un autor por año, una por fila: el año, el título y, debajo, su título original y su saga (David, 02/01:
    en dos columnas con viñetas no se leía)."""
    def fila(w):
        detalle = [x for x in (w.get('titulo_original') and '<i>' + esc(w['titulo_original']) + '</i>', w.get('saga') and esc(w['saga'])) if x]
        return ('<tr><th scope="row">' + work_year_label(w['anio']) + '</th><td>' + link(w['titulo'])
                + ('<small>' + ' · '.join(detalle) + '</small>' if detalle else '') + '</td></tr>')
    return ('<table class="catalogue-author-works"><caption id="orden">Año de la primera edición original.</caption>'
            '<thead><tr><th scope="col">Año</th><th scope="col">Libro</th></tr></thead><tbody>'
            + ''.join(map(fila, obras)) + '</tbody></table>')


def author_text_parts(a, t, selected, related_by_name, filas=(), start_shown=False, portadas=None, data=None):
    """Bloques del texto propio de un autor: {clave: (ancla, rótulo ya escapado, cuerpo en HTML)}, solo los que tienen algo.

    Claves: empezar, obras, sagas, biografia y parecidos. La ficha decide cuáles van a la vista y cuáles plegados.
    `start_shown`: la cabecera ya enseña el primero con su primera frase («Empieza aquí»); aquí esa frase no se repite y el
    bloque arranca por lo que añade: el orden completo (remate 2, 27/12). `filas`: las sagas del catálogo (saga_rows);
    `portadas`: {autor: libro} con que se ilustra a cada autor parecido."""
    name = esc(a['nombre'])
    by_key = {}
    votos = audit_ratings()
    # La edición corriente antes que la especial y, de esas, la más leída: es la que se enlaza y la que pone la portada.
    for b in sorted(selected, key=lambda x: (special_edition(x), -(votos.get(x['id']) or (0, 0))[1])):
        by_key.setdefault(edition_key(b['titulo']), b)
    link = lambda title: author_title_link(title, a, by_key)
    parts = {'empezar': ('empezar', 'Por dónde empezar a leer a ' + name, motivos(
        ((by_key.get(edition_key(x['titulo'])) or sin_ficha(x['titulo'], a['nombre']), '<strong>' + link(x['titulo']) + '</strong>',
          (start_reason(x['motivo'], rest=True) or first_work_note(x['titulo'], t)) if start_shown and not i else x['motivo'])
         for i, x in enumerate(t['por_donde_empezar'])), 'ol')),
             'obras': ('obras', 'Libros de ' + name + ' en orden de publicación', tabla_obras(obras_en_orden(t), link))}
    if sagas := author_saga_rows(a, t, by_key, filas):
        parts['sagas'] = ('sagas', 'Sagas', saga_carousels(sagas, full=True, data=data))
    paragraphs = [p.strip() for p in t['biografia'].split('\n\n') if p.strip()]
    # 01/01 (David, punto 16): sin la línea «Fuentes… Revisado el…» a la vista; el registro del texto las conserva.
    parts['biografia'] = ('biografia', 'Biografía de ' + name, ''.join('<p>' + esc(p) + '</p>' for p in paragraphs))
    similar = [(related_by_name[x['nombre']], x['motivo']) for x in t.get('parecidos', []) if x.get('nombre') in related_by_name]
    if similar:
        parts['parecidos'] = similar_section(a, similar, portadas or {})
    return parts


PARECIDOS_A_LA_VISTA = 6


def parecidos_de_la_ficha(a, own, related, con_ficha, data, books, topics):
    """[(autor, motivo)] de «Si te gusta X»: los de su texto que comparten lectores, los demás que los comparten, el resto
    de su texto y, si faltan, los de sus géneros. Cada uno, una vez."""
    vecinos = autores_vecinos(books).get(a['nombre'], ())
    texto = {x['nombre']: x['motivo'] for x in (own or {}).get('parecidos') or [] if x.get('nombre') in con_ficha}
    suyos, comun = similar_model(data, books)[0], {c['id']: c['nombre'].lower() for c in topics}

    def motivo(nombre):
        if nombre in texto:
            return texto[nombre]
        libro = libro_de_autor(nombre, books)
        if nombre in vecinos:
            base = 'En Amazon, quienes miran sus libros también se interesan por los de ' + a['nombre'] + '.'
        else:
            en_comun = [comun[g] for g in comun if g in suyos.get(nombre, ())][:2]
            base = 'Géneros en común: ' + _join_titles(en_comun) + '.' if en_comun else 'Escribe géneros parecidos.'
        return base + (' En la portada, «' + faq_title(libro) + '».' if libro else '')
    calculados = [o['nombre'] for o in related]
    orden = [*(n for n in vecinos if n in texto), *(n for n in calculados if n in vecinos)][:PARECIDOS_A_LA_VISTA - 2]
    orden = list(dict.fromkeys([*orden, *texto, *calculados]))[:PARECIDOS_A_LA_VISTA]
    por_nombre = {**{o['nombre']: o for o in related}, **{n: con_ficha[n] for n in texto}}
    return [(por_nombre[n], motivo(n)) for n in orden if n != a['nombre']]


def saga_gaps_note(saga):
    """Qué números le faltan a la lista de esta saga, del 1 al último que trae; '' si va entera o no se sabe."""
    faltan = coherencia_sagas.faltan(saga_numeros(saga))
    if not faltan:
        return ''
    if len(faltan) == 1:
        return f'<p>Falta en esta lista el libro {faltan[0]}.</p>'
    seguidos = len(faltan) > 2 and faltan[-1] - faltan[0] == len(faltan) - 1
    return '<p>Faltan en esta lista los libros ' + (f'{faltan[0]} a {faltan[-1]}' if seguidos else _spanish_list(faltan)) + '.</p>'


def first_work_note(titulo, t):
    """Lo que se dice del primer libro cuando su único motivo ya está en la cabecera: su año y su saga, no una frase vacía."""
    obra = next((w for w in t.get('obras') or [] if edition_key(w['titulo']) == edition_key(titulo)), None)
    if not obra:
        return 'Nuestra primera recomendación.'
    frase = 'Publicado originalmente en ' + work_year_label(obra['anio']) + (', forma parte de «' + obra['saga'] + '»' if obra.get('saga') else '')
    return frase.rstrip('.') + '.'


def start_reason(motivo, rest=False):
    """Primera frase del motivo de «Por dónde empezar» (la de la cabecera); con `rest`, lo que queda detrás, o '' si no hay más."""
    first, *others = re.split(r'(?<=[.!?])\s+(?=[«¿¡A-ZÁÉÍÓÚÑ])', motivo.strip(), maxsplit=1)
    return ' '.join(others) if rest else first


def author_start_card(own, selected, anchor):
    """«Empieza aquí» en la cabecera del autor (diseño aprobado por David, 26/12): portada, motivo y compra del primer libro
    recomendado, con el resto a un toque. Solo si ese libro está en el catálogo, ya ha salido y se puede comprar."""
    first = next(iter((own or {}).get('por_donde_empezar') or []), None)
    if not first or first.get('sin_ficha') or first.get('sin_primero'):
        return ''
    key = edition_key(first['titulo'])
    editions = [x for x in selected if edition_key(x['titulo']) == key and is_released(x, anchor) and amazon_destination(x)]
    if not editions:
        return ''
    # La edición corriente antes que la limitada o de regalo («Marfil», 26/12), y de esas la más leída.
    votes = audit_ratings()
    b = min(editions, key=lambda x: (special_edition(x), -(votes.get(x['id']) or (0, 0))[1]))
    reason = start_reason(first['motivo'])
    return ('<aside class="catalogue-start-card" aria-label="Por dónde empezar">'
            + '<a class="catalogue-start-card__cover" href="' + url(b) + '" tabindex="-1" aria-hidden="true">' + image(b, True, '96px', 'catalogue-start-card__img', '') + '</a>'
            + '<div><span class="catalogue-start-badge">Empieza aquí</span><p class="catalogue-start-card__title"><a href="' + url(b) + '">' + esc(faq_title(b)) + '</a></p>'
            + '<p>' + esc(reason) + '</p><a class="catalogue-buy-link" href="' + esc(amazon_destination(b)) + '" target="_blank" rel="sponsored nofollow noopener noreferrer" aria-label="Comprar en Amazon: '
            + esc(faq_title(b)) + ' (otra pestaña)">Comprar en Amazon <span aria-hidden="true">↗</span></a>'
            + '<p class="catalogue-start-card__more"><a href="#empezar">Otras formas de empezar</a></p></div></aside>')


def author_lead(a, genre_names, person_like, summary):
    """Entradilla de un autor sin biografía: quién es según Wikidata («economista indio», con años) si se sabe, y si no
    la frase de géneros. Un colectivo se queda con el recuento."""
    tail = ' Aquí están sus ediciones con fecha y sello, y los próximos lanzamientos.'
    dead = bool(a.get('fallecimiento'))
    # Wikidata a veces escribe sin tilde («clerigo frances»): 27/12 (#3331, run 52168864370) dos entradillas tumbaron
    # check-copy-tildes en main. Se reparan aquí, como el resto de la prosa; si no es reparable, frase de géneros.
    desc = copy_tildes.repair_prose(a.get('wikidata_descripcion') or '') if person_like else None
    if desc:
        born = (a.get('nacimiento') or '')[:4]
        years = born + ('–' + a['fallecimiento'][:4] if dead and born else '')
        return (a['nombre'] + (' (' + years + ')' if years else '') + (' fue ' if dead else ' es ') + desc + '.'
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


_SNIPPET_NUMBER = re.compile(r':\s*\d{1,3}$')


def _short_title(t, limit=40):
    """Título para un snippet: sin «(ed. actualizada)» y, si es largo, hasta el subtítulo."""
    t = ' '.join(re.sub(r'\((?:ed\.|edición|edicion)[^)]*\)', '', t).split())
    # 26/12: 447 de 2.942 autores enseñaban en Google «El tigre y el lobo: 119» (número de colección de Amazon) y 116,
    # «El niño que fuimos / The Child We Were» (el título repetido en inglés por las ediciones de EE. UU.).
    if (m := _SNIPPET_NUMBER.search(t)) and sum(c.isalpha() for c in t[:m.start()]) >= 2:
        t = t[:m.start()]
    idioma, barra, otro = t.partition(' / ')
    if barra and len(idioma) > 3 and len(otro) > 2:
        t = idioma.rstrip()
    if len(t) > limit:
        for sep in (':', '. ', ' (', ' - ', ' / '):
            if sep in t and 3 <= t.index(sep) <= limit:
                return t[:t.index(sep)].strip()
    return t if len(t) <= limit else ''


def _some(titles, n):
    return ', '.join(titles[:n]) + ' y más' if len(titles) > n else _join_titles(titles[:n])


def _join_titles(titles, last=' y '):
    return titles[0] if len(titles) == 1 else ', '.join(titles[:-1]) + last + titles[-1]


def author_saga_names(data, a, selected):
    """[(saga, entregas)] del autor para su título en Google, primero la más leída: por número de libros, Eloy Moreno salía
    con «Cuentos para entender el mundo» y no con «Invisible» (02/01). Solo sagas con página y de una o dos firmas: Amazon
    llama saga también a colecciones de editorial («Andanzas», «Contraluz»), donde firman muchos."""
    count, votos = {}, cached(data, 'votos_amazon', audit_ratings)
    for b in selected:
        s = saga_page_of(data, b)
        if s and len(s['autores']) <= 2 and a['nombre'] in s['autores'] and _saga_name_key(s['nombre']) != _saga_name_key(a['nombre']):
            leida = max([(votos.get(b['id']) or (0, 0))[1], *(count[s['slug']][:1] if s['slug'] in count else ())])
            count[s['slug']] = (leida, s['nombre'].strip(), len(s['entregas']))
    return [x[1:] for x in sorted(count.values(), key=lambda x: (-x[0], -x[2], x[1]))]


def author_seo(a, selected, own, genres, has_bio, person_like, sagas=()):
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

    # «Orden» y nombre de saga es lo que se busca de un autor de series, y con la frase común el CTR era del 0,84 % en la
    # posición 8 (Search Console, 24/12): el título dice qué sagas son.
    names = [s for s, _ in sagas]
    # Si no cabe con «Libros de», mejor sin él que sin la saga: «Jussi Adler-Olsen en orden: Los casos del Departamento Q».
    in_order = [o for o in (start + name + ' en orden: ' + tail for start in ('Libros de ', '') for tail in
                            ([names[0] + ', ' + names[1] + ' y más'] if len(names) > 2 else []) + ([_join_titles(names[:2])] if len(names) > 1 else [])
                            + ([names[0] + ' y más'] if len(names) > 1 else []) + names[:1]) if len(o) <= 60]
    if own:
        starts = [_short_title(x['titulo']) for x in own.get('por_donde_empezar', []) if not x.get('sin_ficha')]
        starts = [s for s in starts if s][:3]
        saga = own['sagas'][0]['nombre'] if own.get('sagas') else ''
        rest = (' Sagas como ' + saga + ', biografía' if saga else ' Biografía') + (' y novedades en España.' if any(map(en_espana, selected)) else ' y novedades.')
        meta = fit(['Libros de ' + name + ' en orden y por dónde empezar: ' + _join_titles(starts[:n], ' o ') + '.' + r
                    for n in (3, 2, 1) if len(starts) >= n for r in (rest, ' Orden de lectura y biografía.')]
                   + [name + ': libros en orden de publicación, por dónde empezar' + (', sagas' if saga else '') + ' y biografía.'], 158)
        years = (' (' + a['nacimiento'][:4] + '–' + a['fallecimiento'][:4] + ')') if a.get('fallecimiento') and a.get('nacimiento') else ''
        title = fit(in_order[:1] + [name + years + ': libros en orden' + (', sagas' if saga else '') + ' y por dónde empezar',
                     name + years + ': libros en orden y por dónde empezar', name + ': libros en orden y biografía'], 60)
        return title, meta
    if not person_like:
        meta = fit([name + ': ' + _join_titles(titles[:n]) + '. Sinopsis, fecha de publicación y dónde comprarlos.' for n in (3, 2, 1) if len(titles) >= n]
                   + [name + ': libros, fechas de publicación y dónde comprarlos.'], 158)
        return 'Libros de ' + name + ': títulos y novedades', meta
    tail_bio = ', biografía' if has_bio else ''
    if len(selected) == 1:
        b = selected[0]
        facts = ', '.join(str(v) for v in (sello_real(b), (b.get('fecha_publicacion') or '')[:4] or b.get('anio_publicacion')) if v)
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
    if names:
        listed = [s + ' (' + str(n) + ' libros)' for s, n in sagas]
        meta = fit(['Libros de ' + w + ' en orden: ' + _some(listed, n) + '. Sinopsis, novedades' + tail_bio + ' y dónde comprarlos.'
                    for n in (3, 2, 1) for w in (who, name) if len(listed) >= n] + [meta], 158)
    title = fit(in_order[:1] + ['Libros de ' + name + ': ' + _some(titles, n) for n in (2, 1) if len(titles) >= n]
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


def amazon_author_line(a, selected):
    """Frase para «Su obra en este catálogo» con lo que leyó el escáner en la página de autor de Amazon
    (scripts/amazon_autores.datos_catalogo): su libro más popular de los que tenemos y cuántos títulos le cuenta Amazon.
    Texto propio con datos, nada copiado. Vacía si el libro popular no es suyo en este catálogo y no hay recuento."""
    by_id = {b['id']: b for b in selected}
    popular = by_id.get(a.get('amazon_libro_popular') or '')
    total = a.get('amazon_total_libros') if type(a.get('amazon_total_libros')) is int else 0
    parts = []
    if popular and len(selected) > 1:
        parts.append('De sus libros en este catálogo, el más popular en Amazon es <a href="' + url(popular) + '">'
                     + esc(popular['titulo']) + '</a>.')
    if total > len(selected):
        parts.append('Su página de autor en Amazon recoge ' + miles(total) + ' títulos en todos los idiomas y formatos.')
    return '<p>' + ' '.join(parts) + '</p>' if parts else ''


def amazon_author_sameas(a):
    """Página de autor de Amazon.es para el sameAs del Person, solo si el escáner la ha leído (existe y es suya);
    sin etiqueta de afiliado: es identidad, no enlace de compra."""
    return ['https://www.amazon.es/stores/author/' + a['amazon_autor_id']] if a.get('amazon_autor_id') and a.get('amazon_leido') else []


def author_is_thin(a, books_count):
    """Autor con un solo libro y sin nada contado de él (ni texto propio ni biografía): su página existe y su libro la
    enlaza, pero sale «noindex,follow» y fuera del índice de autores, como los sellos finos. Al ganar un segundo libro,
    una biografía o su texto se indexa sola."""
    return (a.get('tipo') == 'bibliografico' and books_count <= 1 and not a.get('biografia_breve')
            and a.get('slug') not in AUTHOR_TEXTS and not entrevistas.de_autor(a.get('slug')))


def foto_de_amazon(a):
    return '//www.amazon.es/' in ((a.get('foto') or {}).get('fuente_url') or '')


def author_photo_credit_line(a):
    """El crédito de la foto bajo la ficha: a la página de créditos o, si es de su página de autor en Amazon, a ella."""
    if foto_de_amazon(a):
        return ('<p class="catalogue-source">Foto: <a href="'+esc(amazon_es(a['foto']['fuente_url']+'?tag='+AUTHOR_TAG))+'" target="_blank" rel="sponsored nofollow noopener noreferrer">página de '
                +esc(a['nombre'])+' en Amazon'+NEW_TAB+'</a></p>')
    return '<p class="catalogue-source"><a href="'+PHOTO_CREDITS_URL+'#'+esc(a['slug'])+'">Créditos de la foto</a></p>'


def ver_orden(a):
    """Enlace de la lista de libros (por fecha de edición) a la de publicación, plegada entre las preguntas. Va a un elemento
    de dentro: el navegador abre el <details> que contiene el ancla, pero no el que la lleva él mismo."""
    return '<p class="bk-ver-todo"><a href="#orden">Ver los libros de ' + esc(a['nombre']) + ' en orden de publicación</a></p>'


def author_questions(a, faq, obras, premiado, context):
    """Todas las preguntas de un autor en un solo bloque: las suyas, el orden de publicación, los premios y su obra aquí.
    Si una de las suyas ya pregunta por el orden o por los premios, la lista va dentro de esa y no se pregunta dos veces."""
    def pregunta(q, tipo):
        q = orden_sagas._plain(q)
        return bool(re.search('orden', q) and not re.search('saga|serie|logia', q)) if tipo == 'obras' else bool(re.search('premi|galard', q))
    pendientes = {}
    if obras:
        pendientes['obras'] = ('obras', '¿En qué orden se publicaron los libros de ' + a['nombre'] + '?', obras[2])
    if premiado:
        pendientes['premios'] = ('author-premios', '¿Qué premios literarios ha ganado ' + a['nombre'] + '?', premios_autor_html(premiado))
    salen, larga = [], ''
    for q, answer in faq:
        body, ident = '<p>' + esc(answer) + '</p>', ''
        for tipo in list(pendientes):
            if '«' not in q and pregunta(q, tipo):
                ident, _, lista = pendientes.pop(tipo)
                body += lista
                break
        if ident == 'obras':
            larga = detail_question(q, body, 'bk-larga', ident)
        else:
            salen.append(detail_question(q, body, '', ident))
    for ident, q, body in pendientes.values():
        if ident == 'obras':
            larga = detail_question(q, body, 'bk-larga', ident)
        else:
            salen.append(detail_question(q, body, '', ident))
    # La de la bibliografía ocupa la fila entera: al final, o parte en dos la rejilla y deja un hueco (David, 01/01, p18).
    return ''.join(salen) + detail_question('¿Qué géneros y editoriales tiene ' + a['nombre'] + ' en este catálogo?', context, '', 'author-context') + larga


def render_author(a,data,books,template,all_authors=(),anchor=None,page_number=1):  # skipcq: PY-R1000
    """Ficha de autor. Con más de CATALOGUE_PAGE_SIZE obras sigue en .../pagina/N/ como los sellos: la página 1 no cambia
    de URL y conserva todo lo editorial; las siguientes solo listan sus libros (próximos primero y luego publicados)."""
    selected=catalogue_order(list(libros_por(books, 'por-autor',lambda b:b['autores']).get(a['nombre'],())))
    anchor=anchor or data_anchor(books)
    obras_proximas,obras_publicadas=author_works(selected,anchor)
    obras=obras_proximas+obras_publicadas
    pages=author_page_count(len(obras))
    require(type(page_number) is int and 1 <= page_number <= pages, 'Página de autor fuera de rango')
    first=page_number==1
    canonical=SITE+author_page_url(a,page_number)
    base=SITE+author_url(a)
    topics={c['id']:c for b in selected for c in amazon_genres(b) or categories(data,b) if c['tipo'] in {'genero','tematica'}}
    genres=author_genres(data,selected)
    publishers={b.get('editorial_slug') or b.get('editorial'):b for b in selected if sello_real(b)}
    count=len(selected)
    person_like=a['nombre'] not in COLLECTIVE_AUTHORS and a.get('entidad') != 'organizacion'
    summary=a['nombre']+': '+str(count)+(' libro disponible' if count==1 else ' libros disponibles')+' en este catálogo.'
    has_bio=bool(a.get('biografia_breve')) or a.get('tipo') != 'bibliografico'
    genre_names=[g['nombre'].lower() for g in genres[:2]]
    genre_line=author_lead(a,genre_names,person_like,summary)
    own=author_own(data,a) if person_like else None
    bio=a.get('biografia_breve') or (a['descripcion'] if a.get('tipo') != 'bibliografico' else genre_line)
    if own:
        bio=own['intro']
        has_bio=True
    biography_source='' if own else biography_source_line(a)
    context='<p>'+esc(summary)+'</p>'
    if topics:
        context+='<p>Géneros y temas presentes en sus libros:</p>'+tags(list(topics.values()))
    if publishers:
        context+='<p>Editoriales: '+', '.join(publisher_link(b) for b in publishers.values())+'.</p>'
    related=similar_authors(a,data,books,all_authors) if all_authors else []
    # Los parecidos de su texto se eligieron entre los de aquel día: vale cualquiera que siga teniendo ficha. Exigir que
    # siguieran entre los 8 primeros de hoy borraba 29 de 63 al cambiar el catálogo (31/12).
    con_ficha=una_vez('autores-por-nombre',(all_authors,),lambda:{o['nombre']:o for o in all_authors}) if own else {}
    context+=amazon_author_line(a,selected)
    # Paginación: la secuencia es próximas + publicadas (el orden en que se pintan) y cada página toma su tramo de obras.
    offset=(page_number-1)*CATALOGUE_PAGE_SIZE
    tramo=obras[offset:offset+CATALOGUE_PAGE_SIZE]
    page_upcoming=[b for b,_ in obras_proximas[offset:offset+CATALOGUE_PAGE_SIZE]]
    page_released=[b for b,_ in tramo[len(page_upcoming):]]
    ediciones={b['id']:[b,*demas] for b,demas in tramo}
    page_ids={e['id'] for todas in ediciones.values() for e in todas}
    listed=[b for b in selected if b['id'] in page_ids]
    # 23/12 (David, «autores homogéneos con catálogo»): la misma tarjeta (book_card) y la misma rejilla que el catálogo
    # y las fichas de sello. 02/01: una por obra, con sus ediciones dentro.
    items=card_grid(page_released,data,anchor,ediciones) if page_released else ''
    position=('<p class="catalogue-count-line">Mostrando '+miles(offset+1)+'–'+miles(offset+len(tramo))+' de '+miles(len(obras))+' obras.</p>') if pages>1 else ''
    pager=catalogue_pager(page_number,pages,author_url(a))
    # 27/12: la tarjeta del catálogo (con su fecha de salida), en una fila que se desliza en el móvil (ficha-perfil.css).
    coming=card_grid(page_upcoming,data,anchor,ediciones) if page_upcoming else ''
    upcoming_html=ficha_fila('author-upcoming','Próximas ediciones',('' if items else position)+coming+('' if items else pager),'por salir','Próximas ediciones de '+a['nombre']) if coming else ''
    works=len(group_editions(selected))
    count_text=(str(count)+(' libro' if count==1 else ' libros')+' en el catálogo') if works==count else (str(count)+' ediciones · '+str(works)+(' obra' if works==1 else ' obras'))
    count_anchor='#author-books' if items else ('#author-upcoming' if coming else '')
    count_html=('<a href="'+count_anchor+'">'+count_text+'</a>') if count_anchor else count_text
    por_salir=sum(1+len(demas) for _,demas in obras_proximas)
    breakdown_html=('<span class="catalogue-author-breakdown"> · '+str(por_salir)+(' próxima edición' if por_salir==1 else ' próximas ediciones')+'</span>') if por_salir else ''
    life=life_line(a,birthplace=True) if person_like else ''
    chips=''.join('<li><a href="'+tag_href(g)+'"'+genre_attr([g])+'>'+esc(g['nombre'])+'</a></li>' for g in genres[:3])
    photo=author_photo(a,False) if person_like else ''
    faq=author_faq(a,selected,genres,anchor,own) if person_like else []
    filas=saga_rows(data,selected) if first else []
    # #3269: «¿Cuántos libros son y en qué orden se lee…?» por cada saga completa, dentro del bloque de preguntas.
    faq=(author_saga_faq(data,selected,own) if person_like and first else [])+faq
    parts={}
    if own:
        parts=author_text_parts(a,own,selected,con_ficha,filas,start_shown=bool(author_start_card(own,selected,anchor)),data=data)
        # Las del catálogo que el texto propio ya responde (nacimiento, géneros) ceden su sitio a las suyas.
        faq=[(x['pregunta'],x['respuesta']) for x in own['faq']]+[(q,r) for q,r in faq if not q.startswith(('¿Cuándo nació','¿Qué tipo de libros escribe'))]
    if first and (parecidos:=parecidos_de_la_ficha(a,own,related,con_ficha,data,books,topics.values())):
        parts['parecidos']=similar_section(a,parecidos,{o['nombre']:libro_de_autor(o['nombre'],books) for o,_ in parecidos})
    # 01/01 (David, punto 17): sin «Más sobre X: Wikipedia» a la vista; la identidad va en sameAs.
    charla=entrevistas.de_autor(a['slug'])
    links=entrevistas.enlace_desde_ficha(charla,'Leer su entrevista en '+entrevistas.SECCION) if charla else ''
    premiado=premios(data)['de_autor'].get(a['slug'])
    faq_html=ficha_preguntas('author-faq','Preguntas frecuentes sobre '+esc(a['nombre']),author_questions(a,faq,parts.get('obras'),premiado,context+editorial_signals(selected=selected)))
    trail=[('Inicio','/'),('Libros recomendados','/recomendaciones/'),('Autores',AUTHORS_BASE),(a['nombre'],author_url(a))]
    if not first:
        # Continuación (como las de sello): solo sus libros; lo editorial vive en la página 1, que no cambia de URL.
        trail.append(('Página '+str(page_number),author_page_url(a,page_number)))
        photo=faq_html=''
        parts={}
    crumbs=''.join('<li><a href="'+href+'">'+esc(label)+'</a></li>' for label,href in trail[:-1])+'<li aria-current="page">'+esc(trail[-1][0])+'</li>'
    books_html=upcoming_html+(ficha_seccion('author-books','Libros de '+esc(a['nombre']),position+items+pager
                                            +(ver_orden(a) if parts.get('obras') else '')) if items else '')
    if first:
        # Cabecera de la ficha de libro (bk-firma): foto redonda, nombre, fechas y país, géneros, recuento y Amazon.
        # Remate 2: fechas, lugar de nacimiento (#3272) y país en una sola línea; el país no se repite si ya va en el lugar.
        country=pais_de_autor(a) if person_like else ''
        country='' if country in life else country
        life_html=' · '.join(x for x in (life,country) if x)
        firma=(('<p class="catalogue-author-life">'+esc(life_html)+'</p>' if life_html else '')
               +'<p class="catalogue-author-count">'+count_html+breakdown_html+'</p>')
        heading='<h1>'+esc(a['nombre'])+'</h1><div class="bk-firma">'+firma+'</div>'+('<ul class="catalogue-tags catalogue-tags--compact">'+chips+'</ul>' if chips else '')
        label=amazon_author_label(a,selected)
        # 01/01 (David, punto 17): primero qué libro comprar, después lo último y lo próximo, y al final toda su obra.
        buy=author_start_card(own,selected,anchor)+release_milestones(selected,anchor,own)+(boton_amazon(amazon_author_destination(a,selected),label,label+': '+a['nombre']) if person_like else '')
        # Y la biografía entera en el mismo bloque que la presentación, con un solo «Leer más», como la sinopsis de un libro.
        vida=parts.get('biografia') or ('biografia','Biografía de '+esc(a['nombre']),'')
        presentacion=('<h2 id="'+vida[0]+'" class="sr-only">'+vida[1]+'</h2>' if person_like else '')+clamped('bio-entera',9,[bio,*re.findall('<p>(.*?)</p>',vida[2])],'<p>'+esc(bio)+'</p>'+vida[2])
        hero=ficha_cabecera(photo,heading,'<div class="bk-compra" data-barra="'+esc('Libros de '+a['nombre']+' en Amazon')+'">'+buy+'</div>' if buy else '',presentacion+biography_source+links)
        sagas='<div id="sagas">'+(parts['sagas'][2] if 'sagas' in parts else saga_carousels(filas,full=True,data=data))+'</div>' if 'sagas' in parts or filas else ''
        visible=[(i,t) for i,t,on in (('empezar','Por dónde empezar',parts.get('empezar')),('sagas','Sagas',sagas),('author-upcoming','Próximas',upcoming_html),('author-books','Libros',items),('orden','En orden',parts.get('obras')),
                                          ('parecidos','Si te gusta',parts.get('parecidos')),('author-faq','Preguntas',faq_html)) if on]
        tabs=ficha_pestanas(visible) if len(visible)>=3 else ''
        # David, 31/12: sagas y parecidos, con portadas como en la ficha de libro; y el orden de publicación, los premios y
        # su obra en el catálogo, dentro de las preguntas y no como otras cajas iguales. 01/01: las sagas, antes que las
        # tarjetas: el orden de lectura es lo que más se busca de un autor y quedaba debajo de todos sus libros.
        body=((ficha_seccion(*parts['empezar'],'catalogue-author-text') if parts.get('empezar') else '')+sagas+books_html
              +(author_atlas_places(a) if person_like else '')+(ficha_seccion(*parts['parecidos'],'catalogue-author-text') if parts.get('parecidos') else ''))
    else:
        hero=('<header class="bk-continuacion"><h1>'+esc(a['nombre'])+': página '+str(page_number)+'</h1>'
              '<p>'+esc(summary)+' <a class="text-action" href="'+author_url(a)+'">Volver a la ficha del autor</a></p></header>')
        tabs=''
        body=books_html
    main=('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">'+ficha_migas(crumbs)
          +hero+tabs+body+faq_html+'<div class="catalogue-end"><a class="text-action" href="'+AUTHORS_BASE+'">Ver todos los autores</a> <a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div>'
          +(author_photo_credit_line(a) if photo and a.get('foto') else '')+(regalos_de_mundo([a['nombre']]) if first else '')+'</main>')
    person={'@type':'Organization' if es_organizacion(a) else 'Person','@id':base+'#person','name':a['nombre'],'url':base,'description':bio}
    if a.get('nacimiento'):
        person['birthDate']=a['nacimiento']
    if a.get('fallecimiento'):
        person['deathDate']=a['fallecimiento']
    if person_like and a.get('lugar_nacimiento'):
        person['birthPlace']={'@type':'Place','name':a['lugar_nacimiento']}
    if person_like and (country:=pais_de_autor(a)):
        person['nationality']={'@type':'Country','name':country}
    if ganados:=premios(data)['de_autor'].get(a['slug']):
        person['award']=[f'{x["nombre"]} ({x["anio"]})' for x in ganados]
    if person['@type']!='Person':  # Disney, un museo: schema.org solo admite estos datos en personas (carga 52040424785)
        for clave in ('birthDate','deathDate','birthPlace','nationality','award'):
            person.pop(clave,None)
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
    same+=amazon_author_sameas(a)
    same+=[r['url'] for r in (charla or {}).get('redes',[])]
    if same:
        person['sameAs']=list(dict.fromkeys(same))
    if charla:
        person['subjectOf']={'@id':SITE+entrevistas.url(charla)}
    modified=max(collection_modified(a,selected),(own or {}).get('fecha_revision',''))
    page_name=a['nombre']+' · Información y libros'+('' if first else ': página '+str(page_number))
    graph=[person,{'@type':'CollectionPage','@id':canonical,'url':canonical,'name':page_name,'dateModified':modified,'mainEntity':{'@id':base+'#person'},'hasPart':[{'@id':SITE+url(b)+'#book'} for b in listed],**({'citation':cited} if cited and first else {})},_breadcrumb_schema(trail)]
    if own and first:
        graph.append({'@type':'ItemList','@id':canonical+'#obras','name':'Libros de '+a['nombre']+' en orden de publicación','itemListOrder':'https://schema.org/ItemListOrderAscending',
                      'itemListElement':[{'@type':'ListItem','position':i,'item':{'@type':'Book','name':w['titulo'],**({'datePublished':f"{w['anio']:04d}"} if 0 < w['anio'] <= int((anchor or data_anchor(books))[:4]) else {}),'author':{'@id':canonical+'#person'}}} for i,w in enumerate(obras_en_orden(own),1)]})
    elif selected and person_like and first:
        graph.append({'@type':'ItemList','@id':canonical+'#libros','name':'Libros de '+a['nombre'],'numberOfItems':len(selected),
                      'itemListElement':[{'@type':'ListItem','position':i,'url':SITE+url(b)} for i,b in enumerate(listed,1)]})
    schema={'@context':'https://schema.org','@graph':graph}
    title,meta=author_seo(a,selected,own,genres,has_bio,person_like,author_saga_names(data,a,selected))
    if not first:
        title=a['nombre']+': página '+str(page_number)
        meta='Página '+str(page_number)+' de '+str(pages)+' de los libros de '+a['nombre']+' en el catálogo, de los más recientes a los más antiguos.'
    if len(title)+len(' | David Porto Díaz')<=75:
        title+=' | David Porto Díaz'
    page=render_detail_page(template,main,canonical,title,meta if a.get('tipo') != 'bibliografico' or count else bio,schema,selected[0] if selected else None).replace('</head>',FICHA_CSS+PERFIL_CSS+'</head>',1)
    if author_is_thin(a,count):
        page=page.replace('<meta name="robots" content="index,follow,max-image-preview:large" />','<meta name="robots" content="noindex,follow" />',1)
    return page

REEDICION = re.compile(r'\b(?:bolsillo|tubolsillo|debolsillo|booket|edicion (?:especial|limitada|ilustrada|coleccionista|'
                       r'aniversario|pelicula)|aniversario)\b')


def obra_del_libro(title, claves, de_saga=frozenset()):
    """Clave de la obra de la bibliografía a la que pertenece un libro: la suya o, si Amazon rodea el título con la saga
    («Rey de la IRA: 1 (Pecados)», «Pecados 6. Rey de la gula. Edición Especial»), la obra más larga que aparezca entera
    dentro, de dos palabras o más. Ana Huang salía con un libro de 2022 como «Última publicación» (26/12). Con un número
    de tomo solo vale si la obra es un libro de una saga con otro nombre: «Honey lemon soda 4» es un tomo nuevo de la
    serie, no otra edición."""
    clave = edition_key(title)
    if clave in claves:
        return clave
    # El paréntesis es la colección: «Qué drama, Goa (Me llamo Goa)» no es otra edición de «Me llamo Goa».
    dentro = ' ' + ' '.join(re.findall('[a-z0-9]+', _plain(re.sub('[(][^)]*[)]', ' ', title)))) + ' '
    casan = [k for k, palabras in claves.items() if ' ' in palabras and f' {palabras} ' in dentro
             and (k in de_saga or not any(c.isdigit() for c in dentro.replace(palabras, '')))]
    return max(casan, key=lambda k: len(claves[k]), default=clave)


def ultima_obra(past, own):
    """(libro, rótulo) de «Última publicación» de un autor con bibliografía propia. La edición más nueva puede ser el
    bolsillo de un libro anterior: Dani Francis salía con «Élite plateada» (Tubolsillo) y no con su novela nueva (26/12).
    Si lo es, se enseña la obra más reciente que esté en la web; si no hay otra posterior, se dice que es una edición."""
    ultimo = past[0][1]
    sitio = {}
    for i, w in enumerate(obras_en_orden(own) if own and own.get('obras') else ()):
        sitio.setdefault(edition_key(w['titulo']), (i, w))
    claves = {k: ' '.join(re.findall('[a-z0-9]+', _plain(w['titulo']))) for k, (_, w) in sitio.items()}
    sagas = {k: ' '.join(re.findall('[a-z0-9]+', _plain(w.get('saga') or ''))) for k, (_, w) in sitio.items()}
    de_saga = {k for k, s in sagas.items() if s and s not in claves[k] and claves[k] not in s}
    clave_de = {id(b): obra_del_libro(b['titulo'], claves, de_saga) for _, b in past} if claves else {}
    propia = clave_de.get(id(ultimo))
    _, obra = sitio.get(propia, (0, None))
    if not obra:
        return ultimo, 'Última publicación'

    def reeditado(b, fecha, anio):
        marca = _plain(' '.join(str(b.get(k) or '') for k in ('titulo', 'editorial', 'edicion', 'formato_edicion')))
        return anio < int(str(fecha)[:4]) and bool(REEDICION.search(marca) or int(str(fecha)[:4]) - anio >= 4)
    otras = [(sitio[k][0], fecha, b) for fecha, b in past if (k := clave_de[id(b)]) in sitio]
    saga_sigue = obra.get('saga') and any(sitio[clave_de[id(b)]][1].get('saga') == obra['saga'] and i > sitio[propia][0] for i, _, b in otras)
    if not (saga_sigue or reeditado(ultimo, past[0][0], obra['anio'])):
        return ultimo, 'Última publicación'
    _, fecha, nueva = max(otras, key=lambda x: (x[0], x[1]))
    clave = clave_de[id(nueva)]
    if clave == propia or reeditado(nueva, fecha, sitio[clave][1]['anio']):
        return ultimo, 'Última edición'
    return nueva, 'Última publicación'


def obra_de_edicion(b):
    """La obra de una edición: título sin formato ni añadidos y primer autor (tapa dura y bolsillo son la misma)."""
    return edition_key(b['titulo']), tuple(sorted(b.get('autores') or [])[:1])


@functools.lru_cache(maxsize=1)
def autores_muertos():
    return frozenset(a['nombre'] for a in author_records() if a.get('fallecimiento'))


def es_reedicion(b, en_la_calle, muertos=frozenset()):
    """Una edición por salir de una obra que ya se podía leer: la obra ya estaba en la calle, lo dice el título, ya tiene
    opiniones o su autor murió. La misma regla para los próximos lanzamientos y para lo próximo de un autor o un sello."""
    votos = (audit_ratings().get(b['id']) or (0, 0))[1]  # con opiniones antes de salir, la obra ya estaba en la calle
    return bool(obra_de_edicion(b) in en_la_calle or votos >= 10 or LAUNCH_REISSUE.search(b['titulo'])
                or (muertos or autores_muertos()).intersection((b.get('autores') or [])[:1]))


def proximo(past, future, muertos=frozenset()):
    """(libro, si es una reedición) de lo que viene: antes un libro nuevo que una reedición, aunque la reedición salga primero."""
    en_la_calle = {obra_de_edicion(b) for b in past}
    nuevo = next((b for b in future if not es_reedicion(b, en_la_calle, muertos)), None)
    return (nuevo, False) if nuevo else (future[0], True) if future else (None, False)


def release_milestones(selected, anchor, own=None):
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
    # Lo que viene, antes en edición de España; si solo llega de fuera, se dice de dónde.
    viene, reedicion = proximo([b for _, b in past], [b for _, b in future if en_espana(b)] or [b for _, b in future])
    for label, b in (('Última publicación', past[0][1] if past else None), ('Próxima reedición' if reedicion else 'Próximo libro', viene)):
        if b:
            if b is not viene and own:
                b, label = ultima_obra(past, own)
            if b is not viene and extranjera(b):  # la misma obra, mejor en su edición de España (Isabel Allende, 02/01)
                b = next((x for _, x in past if en_espana(x) and obra_de_edicion(x) == obra_de_edicion(b)), b)
            day = ' · '.join(x for x in (publication_date_label(b), 'edición de ' + extranjera(b) if extranjera(b) else '') if x)
            titulo = display_title(b['titulo'])
            if label in ('Última publicación', 'Próximo libro'):  # anuncia la obra; la edición se dice en su ficha
                titulo = edicion_especial.sin_nota_edicion(titulo)
            mini = ('<a class="catalogue-milestone__cover" href="' + url(b) + '" tabindex="-1" aria-hidden="true">' + image(b, True, '48px', 'catalogue-milestone__img', '') + '</a>') if b.get('portada_local') or portada_provisional.es_provisional(b) else ''
            rows.append('<li>' + mini + '<span class="catalogue-milestone__label">' + label + ':</span> <a href="' + url(b) + '">' + esc(titulo) + '</a>'
                        + (' <span class="catalogue-milestone-date">' + esc(day) + '</span>' if day else '') + '</li>')
    return ('<ul class="catalogue-milestones">' + ''.join(rows) + '</ul>') if rows else ''


def _newest_first(books):
    return sorted(books, key=lambda b: (b.get('fecha_publicacion') or b.get('fecha_publicacion_parcial') or str(b.get('anio_publicacion', '')), b['titulo']), reverse=True)


def list_book(b, anchor, metadata, extra='', upcoming=False, new_tab=False):
    """Libro en una lista de autor, sello, género o semana. Portada y título abren Amazon (con la etiqueta de afiliado);
    el formato va junto al precio («Tapa blanda · 15,00 € en Amazon»); «Ver ficha» lleva a la ficha propia.
    Sin enlace de Amazon comprobado, portada y título abren la ficha. `metadata` ya viene escapado."""
    buy = amazon_destination(b)
    ficha_attrs = ' target="_blank" rel="noopener noreferrer"' if new_tab else ''
    ficha_tab = NEW_TAB if new_tab else ''
    if not buy:
        return ('<li><a href="' + url(b) + '"' + ficha_attrs + '>' + image(b, True) + '<span>' + esc(display_title(b['titulo'])) + '</span>' + ficha_tab + '</a><p>' + metadata + '</p>' + extra + '</li>')
    amazon = ' target="_blank" rel="sponsored nofollow noopener noreferrer"'
    suffix = '' if upcoming else buy_suffix(b, anchor)
    if upcoming:
        text, label = 'Ver en Amazon', 'Ver en Amazon: «' + display_title(b['titulo']) + '» (otra pestaña)'
    else:
        text = ('<span class="catalogue-list-buy__fmt">' + esc(suffix[3:]) + '</span> en Amazon') if suffix else 'Comprar en Amazon'
        # WCAG 2.5.3: el nombre accesible empieza por el texto visible («Tapa blanda · 15,00 € en Amazon»); el título va detrás.
        label = (suffix[3:] + ' en Amazon' if suffix else 'Comprar en Amazon') + ': «' + display_title(b['titulo']) + '» (otra pestaña)'
    return ('<li><a class="catalogue-list-book" href="' + esc(buy) + '"' + amazon + ' aria-label="' + esc(display_title(b['titulo'])) + ' en Amazon (otra pestaña)">' + image(b, True) + '<span>' + esc(display_title(b['titulo'])) + '</span></a><p>' + metadata + '</p>' + extra
            + '<p class="catalogue-list-actions"><a class="catalogue-list-buy" href="' + esc(buy) + '"' + amazon + ' aria-label="' + esc(label) + '">' + text + ' <span aria-hidden="true">↗</span></a>'
            + ficha_link('catalogue-list-ficha', url(b), display_title(b['titulo']), new_tab) + '</p></li>')


def _book_items(selected, notes=None, anchor=None):
    """Lista de libros; notes ({id: texto}) añade una línea editorial bajo los datos de la edición."""
    items = ''
    for b in selected:
        metadata = ' · '.join(str(v) for v in (publication_date_label(b), b.get('editorial'), etiqueta_paginas(b['numero_paginas']) if b.get('numero_paginas') else '') if v)
        note = (notes or {}).get(b['id'])
        items += list_book(b, anchor, esc(metadata), ('<p class="genre-pick-why">' + esc(note) + '</p>') if note else '', new_tab=True)
    return items


def _breadcrumb_schema(trail):
    return {'@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'name': label, 'item': SITE + href} for i, (label, href) in enumerate(trail)]}


def card_grid(selected, data, anchor, editions=None):
    """Rejilla de tarjetas del catálogo (book_card) para una ficha de sello o de autor: mismo marcado y CSS que el catálogo.
    Sin data-reading-catalogue en la página, el JS de filtros no la toca; data-pagefind-ignore la deja fuera de los
    extractos de búsqueda como la lista anterior (ul.catalogue-author-books), para que el sello no se busque por sinopsis.
    `editions`: {id: ediciones de su obra} cuando cada tarjeta es una obra."""
    editions = editions or {}
    return ('<ul class="catalogue-grid" data-pagefind-ignore>'
            + ''.join(book_card(b, categories(data, b), anchor, i > 1, editions.get(b['id'], ())) for i, b in enumerate(selected)) + '</ul>')


# Fichas finas (15/12): un sello con tan pocos libros, sin texto propio y sin próximos lanzamientos no ofrece nada que
# una búsqueda no encuentre ya en las fichas de sus libros. Sale «noindex,follow», fuera del sitemap y del índice de
# búsqueda, pero la página existe y los libros siguen enlazándola. Al crecer (más libros, texto o lanzamiento) se indexa sola.
# 23/12: de 2 a 5 libros. Muestra de URL Inspection (.ci/gsc-indexacion-2026-12-23.md): ninguna de las fichas de sello
# con 3-5 libros estaba indexada (7 de 7 «descubierta, sin indexar» o desconocida para Google) y las 271 de ese tamaño
# sumaban 4 clics en 28 días. Con 10 o más libros se indexa más de la mitad.
PUBLISHER_THIN_MAX_BOOKS = 5


def publisher_is_thin(p, books, anchor):
    every = publisher_books(p, books)
    return (len(every) <= PUBLISHER_THIN_MAX_BOOKS and p['slug'] not in PUBLISHER_TEXTS
            and not publisher_release_blocks(every, anchor)[0])


FOUNDED = re.compile(r'(?:fund|naci|cre[aó]|surg|arranc|abri)[^.]{0,60}?\b(1[5-9]\d\d|20[0-3]\d)\b', re.I)


def publisher_origin(facts, own):
    '''«Fundada en 1949, con sede en Barcelona. » (Wikidata, 27/12/2026). Si el texto propio ya cuenta la fundación no se
    repite, y si da otro año tampoco: la ficha no se contradice.'''
    own = dict(own or {})
    suya = own.pop('sede', None)
    year, city = facts.get('fundacion'), facts.get('sede') or suya
    said = FOUNDED.search(' '.join(str(v) for v in own.values() if isinstance(v, (str, list, dict)))) if own else None
    if year and not said:
        return f'Fundada en {year}' + (f', con sede en {esc(city)}' if city else '') + '. '
    return f'Tiene su sede en {esc(city)}. ' if city and not (own and city in str(own)) else ''


PUBLISHER_SAYS_SO = re.compile(r'(?i)\b(?:edi(?:tor|ci|torial)|publica|universi|prensas|fundaci|institu|ministerio|ayuntamiento|diputaci'
                               r'|consej|colegio|asociaci|academia|sociedad|museo|servi|gobierno|agencia|centr[eo]|books|press)')


def publisher_title(p, news):
    """Título de la página: las búsquedas que llegan son «editorial X», «X editorial» y «X catálogo» (Search Console,
    27/12/2026: 4.222 impresiones y 7 clics), y el anterior («X · Libros del catálogo») no llevaba «editorial»."""
    name = p['nombre'].rstrip('. ')
    also = ' y novedades' if news else ' y autores'
    long = name + ('' if PUBLISHER_SAYS_SO.search(name) else ', editorial') + ': catálogo de libros' + also
    return title_that_fits((long, name + ': catálogo de libros', name + ': libros', name))


def render_publisher(p, data, books, template, author_names=(), authors=(), page_number=1):  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    """Ficha de un sello que aparece en el catálogo (distinta del directorio de manuscritos).
    Con más de CATALOGUE_PAGE_SIZE libros sigue en .../pagina/N/: cada página lista solo sus libros (issue #1828)."""
    every = publisher_books(p, books)
    pages = max(1, math.ceil(len(every) / CATALOGUE_PAGE_SIZE))
    require(type(page_number) is int and 1 <= page_number <= pages, 'Página de sello fuera de rango')
    first = page_number == 1
    offset = (page_number - 1) * CATALOGUE_PAGE_SIZE
    # 24/12 (QA taxonomías): como en la ficha de autor, la secuencia paginada es próximos + novedades + el resto, y la
    # rejilla «Libros de X» no repite lo ya pintado arriba (antes salía cada novedad dos veces en la misma página).
    coming, recent = publisher_release_blocks(every, data_anchor(books))
    shown_ids = {b['id'] for b in coming + recent}
    sequence = coming + recent + [b for b in every if b['id'] not in shown_ids]
    selected = sequence[offset:offset + CATALOGUE_PAGE_SIZE]
    listed = [b for b in selected if b['id'] not in shown_ids] if first else selected
    canonical = SITE + publisher_page_url(p, page_number)
    base = SITE + publisher_url(p)
    count = len(every)
    topics = {c['id']: c for b in every for c in amazon_genres(b) or categories(data, b) if c['tipo'] in {'genero', 'tematica'}}
    profiles_list = authors
    # Desempate por el nombre exacto: «Varios Autores»/«VARIOS AUTORES» empataban y el orden del set cambiaba la
    # página en cada ejecución (2026-11-06, --check fallaba en un sello distinto cada vez).
    authors = sorted({name for b in every for name in b['autores']}, key=lambda n: (n.casefold(), n))
    summary = p['nombre'] + (' (sello independiente)' if publisher_is_independent(p) else ' (' + p['grupo'] + ')') + ': ' + str(count) + (' libro' if count == 1 else ' libros') + ' en este catálogo.'
    own = PUBLISHER_TEXTS.get(p['slug'])
    # La web oficial de Wikidata (P856, de un emparejado confirmado) solo si el control de enlaces la dio por viva.
    web = web_oficial(p['slug'])
    own_sources = [f for f in ([{'titulo': 'Web oficial de ' + p['nombre'], 'url': web}] if web and third_party_links.alive(web) else [])
                   + (own or {}).get('fuentes', []) if f['url'] not in {s['url'] for s in p['fuentes']}]
    anchor = data_anchor(books)
    belongs = 'Es un sello independiente' if publisher_is_independent(p) else 'Pertenece a ' + esc(p['grupo'])
    facts = datos_publicos(p['slug'])
    context = '<p>' + publisher_origin(facts, own) + belongs + ' y reúne ' + str(count) + (' libro' if count == 1 else ' libros') + ' de este catálogo (no toda su producción).</p>'
    autores_html = ''
    if authors:
        # 27/12 (David): los autores con más libros en el sello, con cuántos y enlace a su ficha.
        profiles = una_vez('autores-por-nombre', (profiles_list,), lambda: {a['nombre']: a for a in profiles_list})
        books_by = {n: sum(n in b['autores'] for b in every) for n in authors}
        named = sorted(authors, key=lambda n: -books_by[n])[:PUBLISHER_AUTHORS_SHOWN]
        rest = len(authors) - len(named)
        del_sello = libros_por(every, 'por-autor-del-sello', lambda b: b['autores'])
        autores_html = fichas_con_portada('publisher-authors', 'Autores con más libros' if rest else 'Autores', 'de autores', [
            (author_url(profiles[n]) if n in profiles else None, n, f'{books_by[n]} ' + ('libro' if books_by[n] == 1 else 'libros'),
             best_selling_works(del_sello[n], 3)) for n in named], unidad=' autores')
    if topics:
        # Géneros y temas que publica, de más a menos libros (de los datos del catálogo).
        topic_count = Counter(c['id'] for b in every for c in {x['id']: x for x in amazon_genres(b) or categories(data, b) if x['tipo'] in {'genero', 'tematica'}}.values())
        ranked = sorted(public(list(topics.values())), key=lambda c: (c['tipo'] != 'genero', -topic_count[c['id']], c['nombre']))
        context += ('<h3>Géneros y temas de sus libros</h3><ul class="catalogue-tags">'
                    + ''.join('<li><a href="' + tag_href(c) + '"' + (genre_attr([c]) if c['tipo'] == 'genero' else '') + '>' + esc(c['nombre']) + ' <small>(' + str(topic_count[c['id']]) + ')</small></a></li>' for c in ranked) + '</ul>')
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Editoriales del catálogo', '/recomendaciones/editoriales/'), (p['nombre'], publisher_url(p))]
    # 27/12: novedades y próximos con la tarjeta del catálogo, en una fila que se desliza en el móvil (ficha-perfil.css).
    releases = ''
    if coming:
        releases += ficha_fila('publisher-upcoming', 'Próximos lanzamientos', card_grid(coming, data, anchor), 'por salir', 'Próximos lanzamientos de ' + p['nombre'])
    if recent:
        releases += ficha_fila('publisher-recent', 'Novedades de los últimos ' + str(PUBLISHER_RECENT_DAYS) + ' días', card_grid(recent, data, anchor), 'nuevos', 'Novedades de ' + p['nombre'])
    parts = publisher_text_parts(p, own) if own and first else {}
    if not first:
        trail.append(('Página ' + str(page_number), publisher_page_url(p, page_number)))
        context = releases = ''
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">' + esc(trail[-1][0]) + '</li>'
    position = ('<p class="catalogue-count-line">Mostrando ' + miles(offset + 1) + '–' + miles(offset + len(selected)) + ' de ' + miles(count) + ' libros.</p>') if pages > 1 else ''
    sources = ('<ul>' + ''.join('<li>' + fuente_enlazada(s['url'], s['titulo']) + '</li>' for s in p['fuentes'])
               + ''.join('<li>' + (fuente_enlazada(f['url'], f['titulo']) if third_party_links.alive(f['url']) else esc(f['titulo'])) + '</li>' for f in own_sources)
               + '</ul>' + ('<p class="catalogue-source">Historia y preguntas revisadas ' + esc(_on_date(life_date_label(own['fecha_revision']))) + '.</p>' if own and own.get('fecha_revision') else '')) if first and (p['fuentes'] or own_sources or (own and own.get('fecha_revision'))) else ''
    grid = ficha_seccion('publisher-books', 'Libros de ' + esc(p['nombre']) + ' en el catálogo', position + (card_grid(listed, data, anchor) if listed else '<p>Todos sus libros del catálogo están en las secciones de arriba.</p>')
                         + catalogue_pager(page_number, pages, publisher_url(p)))
    if first:
        # Cabecera de la ficha de libro (bk-firma): portada de su libro más vendido, nombre, grupo, qué publica, recuento y Amazon.
        # Remate 2 (27/12, David): a la izquierda, un abanico con sus tres libros más vendidos, cada uno con enlace a su ficha; el
        # más vendido delante. Una portada sola parecía su logo, y la inicial en un círculo no decía nada.
        fan = best_selling_works(every, 3)
        cover = ('<ul class="bk-abanico" aria-label="' + esc('Libros más vendidos de ' + p['nombre']) + '">'
                 + ''.join('<li><a href="' + url(b) + '">' + image(b, sizes='(max-width: 700px) 16vw, 116px') + '</a></li>' for b in fan) + '</ul>') if fan else ''
        genre_chips = ''.join('<li><a href="' + tag_href(g) + '"' + genre_attr([g]) + '>' + esc(g['nombre']) + '</a></li>' for g in author_genres(data, every)[:3])
        # 01/01 (David): el logo de su web, al lado del nombre. Sin alt: el nombre ya se lee en el <h1>.
        logo = publisher_logos(data).get(p['slug'])
        marca = (f'<img class="bk-logo{" bk-logo--oscuro" if logo.get("fondo") else ""}" src="{esc(logo["url"])}" width="{logo["ancho"]}" height="{logo["alto"]}" alt="" decoding="async">') if logo else ''
        heading = (('<div class="bk-marca">' + marca + '<h1>' + esc(p['nombre']) + '</h1></div>' if marca else '<h1>' + esc(p['nombre']) + '</h1>') + '<div class="bk-firma"><p class="bk-grupo">' + ('Sello independiente' if publisher_is_independent(p) else esc(p['grupo'])) + '</p>'
                   '<p class="catalogue-author-count"><a href="#publisher-books">' + str(count) + (' libro' if count == 1 else ' libros') + ' en el catálogo</a></p></div>'
                   + ('<ul class="catalogue-tags catalogue-tags--compact">' + genre_chips + '</ul>' if genre_chips else ''))
        buy = '<div class="bk-compra" data-barra="' + esc('Libros de ' + p['nombre'] + ' en Amazon') + '">' + release_milestones(every, anchor) + boton_amazon(publisher_amazon_destination(p), 'Sus libros en Amazon', 'Sus libros en Amazon: buscar libros de ' + p['nombre']) + '</div>'
        # Con presentación propia, la frase del recuento sobra: repite lo que ya dicen el grupo y el recuento de arriba.
        hero = ficha_cabecera(cover, heading, buy, '<p>' + esc(own['intro'] if own else summary) + '</p>')
        sagas = saga_shelves(data, every, PUBLISHER_SAGAS, full=True)
        context = ficha_seccion('publisher-context', 'Este sello en el catálogo', context) + autores_html
        visible = [(i, t) for i, t, on in (('publisher-upcoming' if coming else 'publisher-recent', 'Novedades', releases), ('publisher-context', 'El sello', True), ('publisher-books', 'Libros', True),
                                          ('saga-1', 'Sagas', sagas), ('publisher-history', 'Historia', parts), ('publisher-faq', 'Preguntas', parts.get('faq'))) if on]
        folded = ''.join(ficha_plegada(*parts[k]) for k in ('historia', 'colecciones', 'manuscritos') if k in parts) + (ficha_plegada('publisher-sources', 'Fuentes', sources) if sources else '')
        body = ficha_pestanas(visible) + releases + context + grid + sagas + folded + ficha_preguntas('publisher-faq', 'Preguntas frecuentes sobre ' + esc(p['nombre']), parts.get('faq', ''))
    else:
        hero = ('<header class="bk-continuacion"><h1>' + esc(p['nombre']) + ': página ' + str(page_number) + '</h1>'
                '<p>' + esc(summary) + ' <a class="text-action" href="' + publisher_url(p) + '">Volver a la ficha del sello</a></p></header>')
        body = grid
    cuerpo = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs) + hero + body
              + '<div class="catalogue-end"><a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div></main>')
    # Un sello que comparte nombre con un autor (p. ej. «DK») se distingue para no mezclar entidades.
    org_name = p['nombre'] + ' (editorial)' if p['nombre'] in author_names else p['nombre']
    org = {'@type': 'Organization', '@id': base + '#org', 'name': org_name, 'url': base}
    if wikidata_url(p['slug']):
        org['sameAs'] = [wikidata_url(p['slug']), *([facts['articulo']] if facts.get('articulo') else [])]
    if p['slug'] in publisher_logos(data):
        org['logo'] = SITE + publisher_logos(data)[p['slug']]['url']
    if publisher_origin(facts, own).startswith('Fundada en'):
        org['foundingDate'] = str(facts['fundacion'])
    if facts.get('sede'):
        org['location'] = {'@type': 'Place', 'name': facts['sede']}
    if not publisher_is_independent(p):
        org['parentOrganization'] = {'@type': 'Organization', 'name': p['grupo']}
    if own:
        org['description'] = own['intro']
        if own.get('fundacion'):
            org['foundingDate'] = str(own['fundacion'])
    name = publisher_title(p, bool(coming or recent)) + ('' if first else ': página ' + str(page_number))
    schema = {'@context': 'https://schema.org', '@graph': [org, {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': name, 'dateModified': max(collection_modified(p, every), (own or {}).get('fecha_revision', '')), 'mainEntity': {'@id': base + '#org'}, 'hasPart': [{'@id': SITE + url(b) + '#book'} for b in selected]},
                                                  _breadcrumb_schema(trail)]}
    topic_names = [c['nombre'].lower() for c in topics.values() if c['tipo'] == 'genero'][:3]
    if first:
        meta = summary if len(summary) <= META_LIMIT else first_sentence(summary)
        news = len(coming) + len(recent)
        ratings = amazon_ratings()
        weight = Counter()
        for b in every:
            for n in b['autores']:
                weight[n] += ratings.get(b['id'], (0, 0))[1]
        known = una_vez('autores-por-nombre', (profiles_list,), lambda: {a['nombre']: a for a in profiles_list})
        leading = sorted(authors, key=lambda n: (n not in known, -weight[n]))[:3]
        meta = fill_meta(meta, [(str(news) + ' novedades y próximos lanzamientos.') if news > 1 else '',
                                ('Autores: ' + _join_es(leading) + '.') if leading else '', ('Géneros: ' + _join_es(topic_names) + '.') if topic_names else '', _years_phrase(every)])
    else:
        meta = 'Página ' + str(page_number) + ' de ' + str(pages) + ' de los libros de ' + p['nombre'] + ' en el catálogo, de los más recientes a los más antiguos.'
    page = render_detail_page(template, cuerpo, canonical, name + ' | David Porto Díaz', meta, schema, best_selling(every)).replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)
    if publisher_is_thin(p, books, data_anchor(books)):
        page = page.replace('<meta name="robots" content="index,follow,max-image-preview:large" />', '<meta name="robots" content="noindex,follow" />', 1)
    return page


# Páginas de género rastreables. Las etiquetas del catálogo filtran con un fragmento (#genero=…) que ningún buscador ni
# asistente de IA indexa: sin estas páginas, «novedades de romantasy» o «próximos libros de terror» no tenían una URL
# que responder. Solo para géneros con libros suficientes para ser una lista útil (no páginas casi vacías).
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


FEED_ITEMS = 30
NEWS_FEED_PATH = 'recomendaciones/novedades.xml'


def render_feed(title, link, description, selected, anchor, self_path):
    """RSS 2.0 de lo ya publicado, de lo más reciente a lo más antiguo; la fecha es la de salida del libro."""
    from email.utils import format_datetime
    released = _newest_first([b for b in selected if b.get('fecha_publicacion') and b['fecha_publicacion'] <= anchor])[:FEED_ITEMS]
    def stamp(day):
        return format_datetime(datetime.combine(date.fromisoformat(day), datetime.min.time(), tzinfo=timezone.utc))
    items = ''.join('<item><title>' + esc(b['titulo'] + ' · ' + ', '.join(b['autores'])) + '</title><link>' + SITE + url(b) + '</link><guid isPermaLink="true">'
                    + SITE + url(b) + '</guid><pubDate>' + stamp(b['fecha_publicacion']) + '</pubDate><description>' + esc(clip(synopsis(b), 400)) + '</description></item>'
                    for b in released)
    last = stamp(released[0]['fecha_publicacion']) if released else ''
    return ('<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel><title>' + esc(title) + '</title><link>' + SITE + link
            + '</link><atom:link href="' + SITE + '/' + self_path + '" rel="self" type="application/rss+xml"/>'
            + '<description>' + esc(description) + '</description><language>es-ES</language>' + ('<lastBuildDate>' + last + '</lastBuildDate>' if last else '') + items + '</channel></rss>\n')


# Páginas de saga (plan D4 de posicionamiento, tarea 6; tests/test_paginas_saga.py). Salen de `saga_amazon`, la serie
# y el número que Amazon declara en la ficha del libro o en la página del autor (ADR 0011, fases 2 y 4), nunca de una
# deducción por el título. Una URL por saga con SAGA_MIN_ENTRIES o más entregas en castellano publicadas; con menos
# no hay página (ni sitemap ni enlace). Basta con que Amazon declare un tomo: los del mismo autor cuyo título dice la
# serie y un número libre («Diario de Greg 4: días de perros») completan la saga y cuentan para el mínimo (26/12/2026:
# 27 sagas más, «Ciudad Medialuna», «Divergente»…). Solo con títulos no se crea ninguna. Si el título y Amazon dicen
# números distintos de la misma serie manda el título, corregido en el dato (orden_sagas.saga_corregida). Si faltan
# números se dice cuáles, y nunca se afirma que la saga esté completa (el «total» de Amazon cambia y no se pinta).
SAGAS_BASE = '/recomendaciones/sagas/'
SAGA_MIN_ENTRIES = 3


def saga_url(saga):
    return SAGAS_BASE + saga['slug'] + '/'


def _saga_name_key(name):
    return re.sub(r'[^a-z0-9]+', ' ', _plain(name)).strip()


def une_partidas(components):
    """Los grupos de autoría de una misma serie, juntos si son trozos de una sola: Amazon les da el mismo total y ningún número
    se repite. «Bernie Gunther» tenía dos páginas porque unos tomos los firma «Phillip Kerr», y «Txano y Óscar» otras dos
    porque otros los firma la ilustradora (02/01/2027)."""
    grupos = [(i, comp, {b['saga_amazon'].get('total') for b in comp}, {b['saga_amazon']['numero'] for b in comp}) for i, comp in components.items()]
    juntos = []
    for i, comp, totales, numeros in grupos:
        total = next(iter(totales)) if len(totales) == 1 else None
        destino = next((g for g in juntos if total and g[2] == total and not g[3] & numeros), None)
        if destino:
            destino[1].extend(comp)
            destino[3].update(numeros)
        else:
            juntos.append((i, list(comp), total, set(numeros)))
    return {i: comp for i, comp, _, _ in juntos}


def build_amazon_sagas(books, anchor):
    """Sagas con página: [{'nombre', 'slug', 'autores', 'entregas': [{'numero', 'libro', 'ediciones'}]}].

    Se agrupan por el nombre de la serie (sin tildes ni mayúsculas) y, dentro, por autoría compartida: dos series
    homónimas de autores distintos son dos sagas. Cada número es una entrega; sus varias ediciones (tapa dura,
    bolsillo…) van juntas y la tarjeta es la publicada más reciente (o, si ninguna ha salido, la primera en salir)."""
    groups, sub = {}, orden_sagas.subseries(books)
    for b in books:
        s = b.get('saga_amazon')
        if b.get('estado') != 'publicado' or b.get('idioma') != 'es' or not isinstance(s, dict) or type(s.get('numero')) is not int:
            continue
        key = orden_sagas.nombre_serie(s.get('nombre') or '') or _saga_name_key(s.get('nombre') or '')
        if key and id(b) not in sub and not orden_sagas.es_genero(key) and not orden_sagas.es_pack(b['titulo']):
            groups.setdefault(key, []).append(b)
    by_title = {}
    for b in books:
        s = b.get('saga_amazon')
        if (b.get('estado') == 'publicado' and b.get('idioma') == 'es' and not (isinstance(s, dict) and type(s.get('numero')) is int)
                and not orden_sagas.es_pack(b['titulo']) and (t := orden_sagas.del_titulo(b['titulo']))):
            by_title.setdefault(t[0], []).append((t[1], b))
    sagas = []
    for key in sorted(groups):
        members = sorted(groups[key], key=lambda b: b['id'])
        parent = list(range(len(members)))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        first_by_author = {}
        for i, b in enumerate(members):
            for name in b['autores']:
                if name in COLLECTIVE_AUTHORS:
                    continue
                if name in first_by_author:
                    parent[root(i)] = root(first_by_author[name])
                else:
                    first_by_author[name] = i
        # «Vicente Raga» y «Vicente Raga Segarra» firman la misma serie: dentro de una misma saga son la misma persona.
        signed = {name: set(_saga_name_key(name).split()) for name in first_by_author}
        for name, words in signed.items():
            for other, longer in signed.items():
                if len(words) > 1 and words < longer:
                    parent[root(first_by_author[name])] = root(first_by_author[other])
        components = {}
        for i, b in enumerate(members):
            components.setdefault(root(i), []).append(b)
        components = une_partidas(components)
        # Amazon pone a «Los héroes del Olimpo» (Riordan) en «Mile High» (Tomforde): entre homónimas, si los títulos de
        # una dicen la serie y los de otra no la nombran nunca, la que no la nombra no tiene página.
        says = {i: any(key in _saga_name_key(b['titulo']) for b in comp) for i, comp in components.items()}
        for i, comp in components.items():
            if any(says.values()) and not says[i]:
                continue
            by_number = {}
            for b in comp:
                by_number.setdefault(b['saga_amazon']['numero'], []).append(b)
            people = {a for b in comp for a in b['autores'] if a not in COLLECTIVE_AUTHORS}
            gaps = {}
            for number, b in by_title.get(key, ()):
                if number not in by_number and people & set(b['autores']):
                    gaps.setdefault(number, []).append(b)
            by_number.update(gaps)  # nombre y autoría de la página siguen saliendo solo de Amazon
            if len(by_number) < SAGA_MIN_ENTRIES:  # con los del título: Amazon solo numeraba un tomo de «Blue Exorcist»
                continue
            entries = []
            for number in sorted(by_number):
                released = sorted((b for b in by_number[number] if is_released(b, anchor)), key=lambda b: (b.get('fecha_publicacion') or '', b['id']), reverse=True)
                pending = sorted((b for b in by_number[number] if not is_released(b, anchor)), key=lambda b: (b.get('fecha_publicacion') or '9999', b['id']))
                editions = released + pending
                entries.append({'numero': number, 'libro': editions[0], 'ediciones': editions})
            names, authors = {}, {}
            for b in comp:
                names[b['saga_amazon']['nombre'].strip()] = names.get(b['saga_amazon']['nombre'].strip(), 0) + 1
                for a in b['autores']:
                    authors[a] = authors.get(a, 0) + 1
            name = sorted(names.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            shown = orden_sagas.nombre_saga(name, [x for b in comp for x in orden_sagas.textos_de(b)]) or name
            sagas.append({'nombre': shown, 'slug': slugify(name), 'entregas': entries,  # la dirección no cambia
                          'autores': [a for a, _ in sorted(authors.items(), key=lambda kv: (-kv[1], kv[0]))]})
    used = set()
    for saga in sorted(sagas, key=lambda s: (s['slug'], s['autores'][0] if s['autores'] else '')):
        slug = saga['slug'] or 'saga'
        if slug in used and saga['autores']:
            slug = slug + '-' + slugify(saga['autores'][0])
        base, n = slug, 2
        while slug in used:
            slug, n = f'{base}-{n}', n + 1
        used.add(slug)
        saga['slug'] = slug
    named = Counter(s['nombre'].casefold() for s in sagas)
    for saga in sagas:
        saga['homonima'] = named[saga['nombre'].casefold()] > 1
    return sorted(sagas, key=lambda s: s['slug'])


def amazon_coleccion(data, b):
    """¿La «serie» de Amazon de este libro es una colección de editorial («Planeta Internacional»)?"""
    claves = cached(data, 'colecciones', lambda: orden_sagas.colecciones(published_books(data)))
    return orden_sagas.nombre_serie((b.get('saga_amazon') or {}).get('nombre') or '') in claves


def amazon_saga_name(b):
    """La serie de Amazon de este libro como se enseña: «Los chicos de Tommen», no «CHICOS DE TOMMEN, LOS»."""
    return orden_sagas.nombre_saga(b['saga_amazon']['nombre'], orden_sagas.textos_de(b)) or b['saga_amazon']['nombre']


def sagas_de_ficha(data, con_pagina, anchor):
    """Sagas que la ficha ya numera y se quedaban sin página porque Amazon da el nombre de la serie y no el número (28/12: 92,
    con «La asistenta», «Cincuenta sombras» y «Taberna Kamogawa»). Vale si Amazon nombra así dos entregas o si los tres primeros
    números van seguidos: «Cumbres borrascosas» 1, 2 y 5 son números de colección, no una saga.
    Un libro de la lista del autor cuyo número no consta ocupa su sitio con `numero` None: callar un número no borra la página
    (29/12/2026: «Shetland», «Nate el Grande» y ocho más se quedaban sin la suya)."""
    ya, vistas, extra = {e['id'] for s in con_pagina for x in s['entregas'] for e in x['ediciones']}, set(), []
    corto = lambda titulo: _saga_name_key(re.split(r'[:(]', titulo)[0])  # noqa: E731
    por_titulo = {}
    for b in published_books(data):
        if b.get('idioma') == 'es' and not orden_sagas.es_pack(b['titulo']):
            for a in b['autores']:
                por_titulo.setdefault((a, corto(b['titulo'])), []).append(b)
    for nombre, entregas, _ in saga_index(data).values():
        if id(entregas) in vistas:
            continue
        vistas.add(id(entregas))
        numeradas = [(n, ediciones) for n, ediciones in entregas if type(n) is int and n > 0]
        con_sitio = [(n, ediciones) for n, ediciones in entregas if n is None or type(n) is int and n > 0]  # ya en orden de lectura
        libros = [b for _, ediciones in entregas for b in ediciones]
        if not numeradas or len(con_sitio) < SAGA_MIN_ENTRIES or any(b['id'] in ya or b.get('idioma') != 'es' for b in libros):
            continue
        numeros, clave = sorted(n for n, _ in numeradas), orden_sagas.nombre_serie(nombre)
        nombradas = sum(any(orden_sagas.nombre_serie((b.get('saga_amazon') or {}).get('nombre') or '') == clave for b in ediciones) for _, ediciones in con_sitio)
        seguidos = len(numeros) >= 3 and numeros[2] - numeros[0] == 2
        de_lista = len(con_sitio) > len(numeradas)  # sin número solo se entra por la lista contrastada del autor: es una saga
        if len(set(numeros)) < len(numeros) or numeros[-1] > 4 * len(con_sitio) or not (nombradas >= 2 or seguidos or de_lista):
            continue
        filas = []
        claves = Counter(corto(ediciones[0]['titulo']) for _, ediciones in con_sitio)
        firman = {a for b in libros for a in b['autores'] if a not in COLLECTIVE_AUTHORS}
        for n, ediciones in con_sitio:
            # La edición que ya se vende no siempre dice el número: «La asistenta» de 2023 frente al bolsillo de 2027, que sí.
            if claves[clave_libro := corto(ediciones[0]['titulo'])] == 1:
                suyas = {b['id'] for b in ediciones}
                ediciones = [*ediciones, *(b for a in sorted(firman) for b in por_titulo.get((a, clave_libro), ()) if b['id'] not in suyas and b['id'] not in ya)]
                ediciones = list({b['id']: b for b in ediciones}.values())
            fuera = sorted((b for b in ediciones if is_released(b, anchor)), key=lambda b: (b.get('fecha_publicacion') or '', b['id']), reverse=True)
            espera = sorted((b for b in ediciones if not is_released(b, anchor)), key=lambda b: (b.get('fecha_publicacion') or '9999', b['id']))
            filas.append({'numero': n, 'libro': (fuera + espera)[0], 'ediciones': fuera + espera})
        autores = Counter(a for b in libros for a in b['autores'])
        extra.append({'nombre': nombre, 'slug': slugify(nombre), 'entregas': filas, 'autores': [a for a, _ in sorted(autores.items(), key=lambda kv: (-kv[1], kv[0]))]})
    return extra


def completa_huecos(data, sagas, anchor):
    """Pone en la página de su saga los libros del catálogo cuyo número solo consta en la lista contrastada del autor. Sin
    esto la página decía «no está en el catálogo el libro 4» y la ficha enseñaba ese 4 («Nadie vale más que otro», 29/12/2026).
    Un número al que aspiran dos obras distintas no se reparte: se queda como hueco."""
    ya = {e['id'] for s in sagas for x in s['entregas'] for e in x['ediciones']}
    perfiles = author_records()
    ficha_de, por_autor = _author_by_name(perfiles), {}
    for b in published_books(data):
        if b['id'] not in ya and b.get('idioma') == 'es' and b.get('autores') and not orden_sagas.es_pack(b['titulo']):
            por_autor.setdefault(b['autores'][0], []).append(b)
    for s in sagas:
        if saga_sin_numero(s):  # sale de esa misma lista: ya los trae todos
            continue
        clave, tiene, nuevos = orden_sagas.nombre_serie(s['nombre']), {x['numero'] for x in s['entregas']}, {}
        # Solo los títulos que el autor lista en esta saga: contrastar los textos de todos los autores costaba minutos.
        listados = {a: {edition_key(x) for t in (AUTHOR_TEXTS.get((ficha_de.get(a) or {}).get('slug')) or {}).get('sagas') or []
                        if orden_sagas.nombre_serie(t['nombre']) == clave for x in t['libros']} for a in s['autores']}
        for b in (b for a in s['autores'] if listados[a] for b in por_autor.get(a, ()) if edition_key(b['titulo']) in listados[a]):
            propia = book_saga(b, perfiles, data)
            if b['id'] not in ya and propia and orden_sagas.nombre_serie(propia['nombre']) == clave:
                n = numero_en_saga(data, b, propia)
                if n and n not in tiene and not coherencia_sagas.contradice(b['titulo'], propia['nombre'], n):
                    nuevos.setdefault(n, []).append(b)
        for n, libros in nuevos.items():
            if len({edition_key(b['titulo']) for b in libros}) > 1:
                continue
            ya.update(b['id'] for b in libros)
            fuera = sorted((b for b in libros if is_released(b, anchor)), key=lambda b: (b.get('fecha_publicacion') or '', b['id']), reverse=True)
            espera = sorted((b for b in libros if not is_released(b, anchor)), key=lambda b: (b.get('fecha_publicacion') or '9999', b['id']))
            s['entregas'].append({'numero': n, 'libro': (fuera + espera)[0], 'ediciones': fuera + espera})
        s['entregas'].sort(key=lambda x: x['numero'])
    return sagas


def amazon_sagas(data):
    def todas():
        anchor = ancla_publicados(data)
        sagas = build_amazon_sagas(published_books(data), anchor)
        usadas = {s['slug'] for s in sagas}  # con el nombre ya puesto no entra otra: Amazon mete «Los héroes del Olimpo» en «Mile High»
        for s in sorted(sagas_de_ficha(data, sagas, anchor), key=lambda s: (s['slug'], s['autores'][:1])):
            if s['slug'] and s['slug'] not in usadas and '[' not in s['nombre']:
                usadas.add(s['slug'])
                sagas.append(s)
        completa_huecos(data, sagas, anchor)
        nombres = Counter(s['nombre'].casefold() for s in sagas)
        for s in sagas:
            s['homonima'] = nombres[s['nombre'].casefold()] > 1
        return sorted(sagas, key=lambda s: s['slug'])
    return cached(data, 'amazon_sagas', todas)


def saga_page_of(data, b):
    """Saga con página a la que pertenece esta ficha (cualquiera de las ediciones de una entrega), o None."""
    def index():
        return {e['id']: s for s in amazon_sagas(data) for x in s['entregas'] for e in x['ediciones']}
    return cached(data, 'amazon_saga_of', index).get(b['id'])


def saga_number_of(saga, b):
    """Número de esta ficha en la página de su saga. Sale de la página, no de `saga_amazon`: desde el 25/12 (#3056) un
    libro sin serie de Amazon puede ocupar un hueco por su título, y leer su `saga_amazon` tumbó el despliegue."""
    return next(x['numero'] for x in saga['entregas'] if any(e['id'] == b['id'] for e in x['ediciones']))


def saga_siguiente(data, b):
    """La entrega que va justo después de esta ficha en la página de su saga; None si es la última, si falta la siguiente o si
    los números de los dos títulos no son seguidos (Amazon numeró 2 los sudokus de «Nivel 4», 28/12)."""
    page = saga_page_of(data, b) if data else None
    if not page:
        return None
    numero = saga_number_of(page, b)
    x = next((x for x in page['entregas'] if numero and x['numero'] == numero + 1), None)
    cifras = [re.search(r'\d+', faq_title(l)) for l in (b, x['libro'])] if x else []
    return None if cifras and all(cifras) and int(cifras[1][0]) != int(cifras[0][0]) + 1 else x


def siguiente_pregunta(b, data):
    """«¿Qué libro va después de…?»: con el título de cada tomo se busca más que con el nombre de la saga (28/12)."""
    x = saga_siguiente(data, b)
    if not x or faq_title(x['libro']) == faq_title(b):  # tomos sin número en el título: «¿Qué va después de X? X»
        return ''
    libro, page = x['libro'], saga_page_of(data, b)
    # Con varias ediciones u opiniones, una fecha futura es la de una reedición, no la del estreno
    nuevo = (not is_released(libro, HOY or site_clock.site_today().isoformat()) and len(x['ediciones']) == 1
             and (audit_ratings().get(libro['id']) or (0, 0))[1] < 10)
    return detail_question(f'¿Qué libro va después de {faq_title(b)}?',
                           '<p><a href="' + url(libro) + '">' + esc(faq_title(libro)) + '</a>, el libro ' + str(x['numero'])
                           + ' de la saga «' + esc(page['nombre']) + '»' + (', que sale el ' + esc(publication_date_label(libro)) if nuevo else '')
                           + '. Aquí está el <a href="' + saga_url(page) + '">orden de lectura' + ('' if saga_missing_numbers(page) or saga_sin_numero(page) else ' completo') + '</a>.</p>')


def saga_link(data, b):
    """«Libro 3 de la saga «…»»: enlace a la página de la saga o, si no tiene, a sus portadas en esta ficha, con la clase del enlace «Más del autor» (sin diseño nuevo)."""
    page, saga = saga_page_of(data, b), saga_of(data, b)
    if not page and not saga:
        return ''
    numero = saga_number_of(page, b) if page else saga[1][saga[2]][0]
    return ('<p class="catalogue-more-author"><a href="' + (saga_url(page) if page else '#saga-libros') + '">'
            + (f'Libro {numero} de la saga' if numero else 'Pertenece a la saga') + ' «' + esc(page['nombre'] if page else saga[0]) + '»</a>'
            + ('<br><a href="' + url(x['libro']) + '" data-gc="saga-siguiente">Siguiente: ' + esc(faq_title(x['libro']) if faq_title(x['libro']) != faq_title(b) else f'libro {x["numero"]}') + '</a>' if (x := saga_siguiente(data, b)) else '') + '</p>')


def saga_sin_numero(saga):
    """Entregas que están en la lista del autor y de las que no consta qué número llevan."""
    return [x for x in saga['entregas'] if x['numero'] is None]


def saga_missing_numbers(saga):
    """Números, del 1 al último que tenemos, sin entrega en el catálogo. Nada si alguna no lleva número: podría ser esa."""
    if saga_sin_numero(saga):
        return []
    have = {x['numero'] for x in saga['entregas']}
    return [n for n in range(1, max(have) + 1) if n not in have]


def _spanish_list(items):
    items = [str(x) for x in items]
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' y ' + items[-1]


def saga_meta_description(name, authors, count):
    """Meta description de una saga: entera y de 160 caracteres como mucho (visible_meta la cortaba a media frase)."""
    tail = ' ' + str(count) + ' libros en orden de lectura, con edición, fecha y precio.'
    for by in ((' de ' + _spanish_list(authors)) if authors else '', ''):
        text = 'Saga «' + name + '»' + by + ':' + tail
        if len(text) <= 160:
            return text
    return clip_words('Saga «' + name + '»:' + tail, 160).rstrip('…') + '.'


def saga_precios(saga):
    """[(«en Kindle», céntimos)] de comprar todas las entregas: en papel, la edición más barata de cada una. Solo si todas tienen precio."""
    out = []
    for como, formatos in (('en papel', PAPER_PAIR), ('en Kindle', ('ebook',))):
        precios = [min((o['precio_centimos'] for b in x['ediciones'] for o in amazon_prices(b) if o['formato'] in formatos), default=None) for x in saga['entregas']]
        if None not in precios:
            out.append((como, sum(precios)))
    return out


def saga_estuches(saga, data):
    """[(estuche, números, formato, céntimos, céntimos sueltos)] de los que dicen qué tomos traen y se pueden comparar: el
    estuche en papel (o en Kindle) con la edición más barata de cada uno de esos tomos. El de más tomos, primero."""
    packs = cached(data, 'estuches', lambda: [b for b in published_books(data) if b.get('idioma') == 'es' and orden_sagas.es_pack(b['titulo'])])
    tomos = {x['numero']: x for x in saga['entregas'] if x['numero']}
    out = []
    for b in packs:
        if not set(b['autores']) & set(saga['autores']):
            continue
        numeros = orden_sagas.tomos_de_pack(b['titulo'], saga['nombre'], [(n, faq_title(x['libro'])) for n, x in tomos.items()])
        if len(numeros) < 2:
            continue
        for como, formatos in (('en papel', PAPER_PAIR), ('en Kindle', ('ebook',))):
            precio = min((o['precio_centimos'] for o in amazon_prices(b) if o['formato'] in formatos), default=None)
            sueltos = [min((o['precio_centimos'] for e in tomos[n]['ediciones'] for o in amazon_prices(e) if o['formato'] in formatos), default=None) for n in numeros]
            if precio and None not in sueltos:
                out.append((b, numeros, como, precio, sum(sueltos)))
    return sorted(out, key=lambda x: (-len(x[1]), x[2] != 'en papel', x[3], x[0]['id']))


def saga_incluidas(saga, fmt):
    """Números de las entregas que entran en la suscripción de ese formato en alguna de sus ediciones."""
    return [x['numero'] for x in saga['entregas'] if any(included(e, fmt) for e in x['ediciones'])]


def saga_suscripcion(saga):
    """«¿Está en Kindle+ o en Audible?»: [(pregunta, respuesta)], o nada si no entra ninguna entrega."""
    total, frases = len(saga['entregas']), []
    for fmt, plan in (('ebook', 'Kindle+ (antes Kindle Unlimited)'), ('audiolibro', 'la suscripción de Audible')):
        dentro = saga_incluidas(saga, fmt)
        if len(dentro) == total:
            frases.append(f'Los {total} libros están incluidos en {plan}.')
        elif None in dentro:
            frases.append(f'En {plan} {"está 1" if len(dentro) == 1 else f"están {len(dentro)}"} de los {total} libros; el resto se compra aparte.')
        elif dentro:
            frases.append(f'En {plan} {"está el libro" if len(dentro) == 1 else "están los libros"} {_spanish_list([str(n) for n in dentro])}; el resto se compra aparte.')
    return [(f'¿Está {saga["nombre"]} en Kindle+ o en Audible?', ' '.join(frases) + ' Conviene confirmarlo en Amazon, porque el catálogo cambia.')] if frases else []


def estuche_frase(numeros, como, precio, sueltos):
    """«Los libros 1, 2 y 3 en papel: 34,06 € el estuche y 38,85 € sueltos. Ahorras 4,79 €.»"""
    frase = f'Los libros {_spanish_list([str(n) for n in numeros])} {como}: {money(precio)} el estuche y {money(sueltos)} sueltos'
    ahorro = sueltos - precio
    return frase + (f'. Ahorras {money(ahorro)} con el estuche.' if ahorro >= 50 else f'. Sale mejor comprarlos sueltos, {money(-ahorro)} menos.' if ahorro <= -50 else ', casi lo mismo.')


def estuche_de(data):
    """{id de cada edición de un tomo: el mejor estuche que lo trae}, para decirlo en su ficha."""
    def todos():
        out = {}
        for saga in amazon_sagas(data):
            for x in saga_estuches(saga, data):
                for e in saga['entregas']:
                    if e['numero'] in x[1]:
                        for b in e['ediciones']:
                            out.setdefault(b['id'], x)
        return out
    return cached(data, 'estuche_de', todos)


def estuche_pregunta(b, data):
    """«¿Hay estuche…?» en la ficha de un tomo, con enlace; '' si no lo hay o no se sabe qué trae."""
    hallado = estuche_de(data).get(b['id']) if data else None
    if not hallado:
        return ''
    estuche, *datos = hallado
    return detail_question(f'¿Hay un estuche con {faq_title(b)}?', '<p>Sí: <a href="' + url(estuche) + '">' + esc(faq_title(estuche)) + '</a>. ' + esc(estuche_frase(*datos)) + '</p>')


SAGA_TEMAS_PREGUNTA = (r'cu[aá]ntos (?:libros|tomos|novelas)', r'(?:por (?:qu[eé]|cu[aá]l)[^?]*empez|primer libro)', r'cu[aá]ndo sale', r'estuche')


def saga_misma_pregunta(a, b):
    """Dos preguntas de una saga que piden lo mismo con otras palabras."""
    return any(re.search(p, a, re.I) and re.search(p, b, re.I) for p in SAGA_TEMAS_PREGUNTA)


def render_saga(saga, data, template):
    """Página de una saga: orden de lectura con la tarjeta de las listas del catálogo (list_book) y una nota «Libro N»
    por entrega; el ItemList repite la lista del HTML en el mismo orden, con posiciones 1..N sin huecos."""
    books = published_books(data)
    anchor = data_anchor(books)
    canonical = SITE + saga_url(saga)
    name = saga['nombre']
    shown = [x['libro'] for x in saga['entregas']]
    count = len(shown)
    profiles = author_index(author_records())
    authors = [a for a in saga['autores'] if a not in COLLECTIVE_AUTHORS][:3]
    by = (' de ' + _spanish_list(authors)) if authors else ''
    heading = 'Saga ' + name + ': orden de lectura'
    own_name = name + (by if saga.get('homonima') else '')
    title = title_that_fits(own_name + tail_ for tail_ in (': orden de lectura de la saga', ': orden de lectura', ' en orden'))
    summary = ('Orden de lectura de la saga «' + name + '»' + by + ': ' + str(count) + ' libros en castellano en el catálogo, '
               + ('' if saga_sin_numero(saga) else 'por su número de tomo, ') + 'con edición, fecha y precio de cada uno.')
    meta_summary = saga_meta_description(name, authors, count)
    missing = saga_missing_numbers(saga)
    author_html = _spanish_list(['<a href="' + author_url(profiles[a]) + '">' + esc(a) + '</a>' if a in profiles else esc(a) for a in authors]) if authors else ''
    facts = '<p>La numeración es la que lleva el título y, si no la dice, la de Amazon.'
    if missing:
        facts += ' No están en el catálogo los libros ' + esc(_spanish_list(missing)) + ' de esa numeración.'
    if saga_sin_numero(saga):
        facts += ' Los que no llevan número van en el lugar que ocupan en la lista de su autor: ese número no consta.'
    facts += '</p>'
    # «La asistenta», sin la frase de la portada; en un manga todos quedarían en «Boruto» y se deja el título entero.
    repes = Counter(map(faq_title, shown))
    corto = lambda b: faq_title(b) if repes[faq_title(b)] == 1 else display_title(b['titulo'])  # noqa: E731
    first = saga['entregas'][0]
    numerado = lambda x: f' (libro {x["numero"]})' if x['numero'] else ''  # noqa: E731
    facts += ('<p>Para empezar por el principio: «' + esc(corto(first['libro'])) + '» (libro 1).</p>' if first['numero'] == 1
              else '<p>La primera entrega de la saga que está en el catálogo es «' + esc(corto(first['libro'])) + '»' + numerado(first) + '.</p>')
    propio = SAGA_TEXTS.get(saga['slug'])
    de_entrega = {x['id']: x['texto'] for x in (propio or {}).get('entregas', [])}
    tarjetas = [(x['libro'], '<strong><a href="' + url(x['libro']) + '">' + esc(corto(x['libro'])) + '</a></strong><br><small>' + esc(' · '.join(v for v in (
        f'Libro {x["numero"]} de la saga' if x['numero'] else 'Número sin confirmar', publication_date_label(x['libro']),
        f'{len(x["ediciones"])} ediciones en el catálogo' if len(x['ediciones']) > 1 else '') if v)) + '</small>', de_entrega.get(clave, ''))
        for clave, x in zip(saga_claves(saga), saga['entregas'])]
    resto = tarjetas[SAGA_ORDEN_VISIBLES:]
    if len(resto) < 4:  # plegar uno o dos no ahorra nada
        resto = []
    orden = motivos(tarjetas[:len(tarjetas) - len(resto)], 'ol') + (
        '<details class="bk-caja bk-plegada"><summary><h3>Los otros ' + str(len(resto)) + ' libros, en orden</h3></summary>' + motivos(resto, 'ol') + '</details>' if resto else '')
    faq = [(f'¿Por qué libro se empieza {name}?', f'Por «{corto(first["libro"])}», que es el número {first["numero"]}.')] if first['numero'] == 1 else []
    faq.append((f'¿Cuántos libros tiene {name}?', f'En este catálogo hay {count} en castellano' + (f', numerados hasta el {max(x["numero"] for x in saga["entregas"])}.' if missing else '.')))
    precios = saga_precios(saga)
    if precios:
        faq.append((f'¿Cuánto cuesta leer los {count} libros?', 'Sumando el precio de Amazon de cada uno, ' + _spanish_list([f'{money(c)} {como}' for como, c in precios]) + '.'))
    pendientes = [x for x in saga['entregas'] if not is_released(x['libro'], anchor) and len(x['ediciones']) == 1
                  and (audit_ratings().get(x['libro']['id']) or (0, 0))[1] < 10]  # con opiniones es una reedición, no «el siguiente»
    if pendientes:
        faq.append((f'¿Cuándo sale el siguiente de {name}?', '; '.join(f'«{corto(x["libro"])}»{numerado(x)}: {publication_date_label(x["libro"])}' for x in pendientes[:3]) + '.'))
    faq += saga_suscripcion(saga)
    # La escrita sabe más que la calculada («tres novelas y un relato» frente a «hay 4»): si preguntan lo mismo, queda la escrita.
    escritas = [(x['pregunta'], x['respuesta']) for x in (propio or {}).get('faq', [])]
    faq = [x for x in faq if not any(saga_misma_pregunta(x[0], q) for q, _ in escritas)] + escritas
    estuches = saga_estuches(saga, data)
    en_estuche = list({x[0]['id']: x[0] for x in estuches}.values())[:4]
    estuches = [x for x in estuches if x[0] in en_estuche]
    if estuches:
        faq.append((f'¿Sale a cuenta el estuche de {name}?', estuche_frase(*estuches[0][1:])))
    comparados = (motivos(((None, '<strong><a href="' + url(b) + '">' + esc(faq_title(b)) + '</a></strong>', estuche_frase(*x)) for b, *x in estuches), 'ul')
                  + '<p class="catalogue-source">Precios de Amazon; de cada tomo suelto, su edición más barata.</p>' + card_grid(en_estuche, data, anchor)) if estuches else ''
    argumento = ficha_seccion('saga-argumento', 'De qué trata ' + esc(name), ''.join('<p>' + esc(x.strip()) + '</p>' for x in propio['argumento'].split('\n\n') if x.strip())
                              + '<h3>Para quién es</h3><p>' + esc(propio['para_quien']) + '</p>',
                              'bk-caja') if propio else ''
    chips = ''.join('<li><a href="' + tag_href(g) + '"' + genre_attr([g]) + '>' + esc(g['nombre']) + '</a></li>' for g in author_genres(data, shown)[:3])
    cover = ('<ul class="bk-abanico" aria-label="' + esc('Primeros libros de ' + name) + '">'
             + ''.join('<li><a href="' + url(b) + '">' + image(b, sizes='(max-width: 700px) 16vw, 116px') + '</a></li>' for b in shown[:3]) + '</ul>')
    cabecera = ('<h1>' + esc(heading) + '</h1><div class="bk-firma">' + ('<p class="bk-grupo">' + author_html + '</p>' if author_html else '')
                + '<p class="catalogue-author-count"><a href="#saga-libros">' + str(count) + ' libros en el catálogo</a></p></div>'
                + ('<ul class="catalogue-tags catalogue-tags--compact">' + chips + '</ul>' if chips else ''))
    buy = '<div class="bk-compra" data-barra="' + esc('Saga ' + name) + '"><a class="catalogue-buy-link" href="' + url(shown[0]) + '">' + ('Empezar por ' if first['numero'] == 1 else 'Ver ') + esc('«' + corto(shown[0]) + '»') + '</a></div>'
    crumbs = '<li><a href="/">Inicio</a></li><li><a href="/recomendaciones/">Libros recomendados</a></li><li><a href="/recomendaciones/sagas/">Sagas</a></li><li aria-current="page">' + esc(name) + '</li>'
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs)
            + ficha_cabecera(cover, cabecera, buy, '<p>' + esc(propio['intro'] if propio else summary) + '</p>')
            + ficha_pestanas([(i, t) for i, t, on in (('saga-orden', 'Orden de lectura', True), ('saga-argumento', 'De qué trata', propio), ('saga-libros', 'Libros', True), ('saga-estuche', 'Estuche', estuches), ('saga-faq', 'Preguntas', True)) if on])
            + ficha_seccion('saga-orden', 'Orden de lectura de ' + esc(name), '<p>' + esc(propio['orden_lectura']) + '</p>' + orden + facts.replace('<p>', '<p class="catalogue-source">', 1).split('<p>')[0] if propio else facts + orden)
            + argumento
            + ficha_seccion('saga-libros', 'Los libros de ' + esc(name), card_grid(shown, data, anchor))
            + (ficha_seccion('saga-estuche', 'Estuche o tomos sueltos', comparados) if estuches else '')
            + ficha_preguntas('saga-faq', 'Preguntas sobre ' + esc(name), ''.join(detail_question(q, '<p>' + esc(r) + '</p>') for q, r in faq))
            + regalos_de_mundo(saga['autores'])
            + '<div class="catalogue-end"><a class="text-action" href="' + SAGAS_BASE + '">Todas las sagas</a></div></main>')
    item_list = {'@type': 'ItemList', '@id': canonical + '#orden', 'name': 'Orden de lectura de ' + name, 'itemListOrder': 'https://schema.org/ItemListOrderAscending',
                 'numberOfItems': count,
                 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': SITE + url(b), 'name': display_title(b['titulo'])} for i, b in enumerate(shown)]}
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': heading, 'description': summary, 'inLanguage': 'es',
         'about': {'@type': 'BookSeries', '@id': canonical + '#saga', 'name': name,
                   **({'author': [{'@type': 'Person', 'name': a, **({'url': SITE + author_url(profiles[a])} if a in profiles else {})} for a in authors]} if authors else {})},
         'dateModified': max(b['fecha_actualizacion'] for b in shown), 'mainEntity': {'@id': canonical + '#orden'}},
        item_list,
        _breadcrumb_schema([('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Sagas', SAGAS_BASE), (name, saga_url(saga))])]}
    page = render_detail_page(template, main, canonical, title, meta_summary, schema, shown[0])
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


SAGAS_NOMBRE = 'Sagas de libros en orden'


def saga_registry_entries(sagas):
    """Entradas del registro (y del sitemap, que rastrea el HTML) de las sagas con página: solo las de
    SAGA_MIN_ENTRIES o más entregas, que son las únicas que build_amazon_sagas devuelve."""
    return [{'id': 'reading-saga-' + s['slug'], 'url': saga_url(s), 'label': 'Saga ' + s['nombre'] + ': orden de lectura', 'shortLabel': s['nombre'],
             'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub',
             'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': saga_url(s).lstrip('/') + 'index.html'}
            for s in sagas if len(s['entregas']) >= SAGA_MIN_ENTRIES]


def pagina_de_paso(destino, titulo, enlace):
    """Página mínima que lleva a otra: noindex y con la política de seguridad de todas. Sin ella, cuatro páginas que dejaron de
    existir a mitad de la carga la tumbaron entera (27/12, test-security-published-csp)."""
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8">'
            "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'none'; object-src 'none'; base-uri 'none'\">"
            '<meta name="robots" content="noindex,follow"><meta http-equiv="refresh" content="0; url=' + destino + '">'
            '<title>' + titulo + '</title></head><body><p><a href="' + destino + '">' + enlace + '</a></p></body></html>\n')


def saga_redirect():
    """Página mínima para una saga que ya no llega al mínimo de entregas: noindex y vuelta al catálogo."""
    return pagina_de_paso('/recomendaciones/', 'Saga sin página propia', 'Ver el catálogo')


# Páginas «Si te gustó X» (fila «Ideas SEO de GPT» de .ci/PENDIENTES.md; tests/test_paginas_parecidos.py). Una URL fija
# por libro, /recomendaciones/parecidos/<slug de la ficha>/, solo para las fichas con PARECIDOS_MIN parecidos fiables:
# otra obra publicada que comparte con ella un género de Amazon (reading-amazon-rutas.json: tipo de libro, género y
# subgénero, no la categoría suelta) y, además, la franja de edad o la autoría o la saga. Otra edición de la misma obra
# no es un parecido (memoria «relacionados-misma-obra»: la colección entre paréntesis no separa obras, el número sí;
# same_work_as y el registro de obras). El texto sale de los datos (cuántos, qué género, qué franja), sin IA.
# Piloto: PARECIDOS_FASE fichas en un orden fijo por hash, nunca del control de seo_grupos (la ficha gana un enlace y
# el control no cambia). Indexable y en el sitemap solo si pasa el umbral de calidad (parecidos_indexable); si no,
# «noindex,follow» y fuera del sitemap, como los sellos finos: las páginas nuevas con poco contenido no se indexan (D4).
PARECIDOS_BASE = '/recomendaciones/parecidos/'
PARECIDOS_FASE = 50  # fichas del piloto (0 = sin páginas); la sube la tarea que amplíe el piloto, nunca el build
PARECIDOS_MIN = 6  # parecidos fiables para que la ficha tenga página
PARECIDOS_MAX = 12  # libros que lista la página
PARECIDOS_MISMA_FIRMA = 4  # como mucho, del mismo autor o saga: la página no repite «Más del autor» ni la saga
PARECIDOS_POR_FIRMA_AJENA = 2  # como mucho, de cada otro autor u otra saga: variedad, no la serie de otro
PARECIDOS_INDEX_OTROS = 4  # umbral de calidad: parecidos de otra autoría y otra saga
PARECIDOS_INDEX_SINOPSIS = 4  # umbral de calidad: parecidos con sinopsis publicada
PARECIDOS_SAL = 'parecidos-2026-12'  # orden fijo del piloto; cambiarla cambia las 50 fichas


def parecidos_url(b):
    return PARECIDOS_BASE + b['slug'] + '/'


def parecidos_rutas(data):
    """{id: (géneros de Amazon, franjas)} y los nombres de las facetas. Un género es (tipo de libro, primer nivel,
    género) de una ruta con género; en Infantil y juvenil el primer nivel es el tramo de edad (route_ages), así que
    ahí el género es (tipo de libro, género) y el tramo es la franja. Fuera de Infantil y juvenil la franja es «adultos»."""
    def build():
        if not AMAZON_ROUTES_PATH.exists():
            return {}, {}
        raw = json.loads(AMAZON_ROUTES_PATH.read_text(encoding='utf-8'))
        raw = route_ages(coherencia_clasificacion.aplicar(raw, {b['id']: b.get('titulo') or '' for b in data['libros']}))
        edad = (generos_jerarquia.Jerarquia().cfg.get('edad') or {}).get('tipo') or ''
        parsed = []
        for text in raw['rutas']:
            parts = dict(zip(ROUTE_FACETS, text.split('|')))
            tipo, gen, grande = parts.get('tipo') or '', (parts.get('gen') or '').split(',')[0], parts.get('grande') or ''
            if not gen or not grande:
                parsed.append(None)
            elif grande == edad:
                parsed.append(((grande, '', gen), tipo or ''))
            else:
                parsed.append(((grande, tipo, gen), 'adultos'))
        out = {}
        for bid, idx in raw['libros'].items():
            genres, bands = set(), set()
            for i in idx:
                if 0 <= i < len(parsed) and parsed[i]:
                    genres.add(parsed[i][0])
                    if parsed[i][1]:
                        bands.add(parsed[i][1])
            if genres:
                out[bid] = (frozenset(genres), frozenset(bands))
        return out, raw.get('nombres') or {}
    return cached(data, 'parecidos_rutas', build)


def _parecidos_firma(b):
    authors = {a for a in b['autores'] if a not in COLLECTIVE_AUTHORS}
    s = b.get('saga_amazon')
    return authors, (_saga_name_key(s.get('nombre') or '') if isinstance(s, dict) else '')


def parecido_motivo(book, other, rutas):
    """Por qué `other` es un parecido fiable de `book`, o None. ('autor' | 'saga' | 'franja', géneros compartidos).
    Siempre hace falta un género de Amazon común; con él, basta la misma franja de edad, la misma autoría o la saga."""
    mine, theirs = rutas.get(book['id']), rutas.get(other['id'])
    if not mine or not theirs or other['id'] == book['id']:
        return None
    shared = mine[0] & theirs[0]
    if not shared:
        return None
    if book.get('idioma') and other.get('idioma') and book['idioma'] != other['idioma']:
        return None
    (authors, saga), (other_authors, other_saga) = _parecidos_firma(book), _parecidos_firma(other)
    if saga and saga == other_saga:
        return 'saga', shared
    if authors & other_authors:
        return 'autor', shared
    if mine[1] & theirs[1]:
        return 'franja', shared
    return None


def parecidos_de(data, book):
    """Parecidos fiables de una ficha, ordenados: [(libro, motivo, géneros compartidos)], hasta PARECIDOS_MAX.

    Más géneros de Amazon compartidos primero; después, con sinopsis publicada, más categorías del catálogo en común
    (por rareza), título e id. Una obra
    entra una vez (sus otras ediciones no); como mucho PARECIDOS_MISMA_FIRMA son del mismo autor o saga y
    PARECIDOS_POR_FIRMA_AJENA de cada otro autor o saga."""
    rutas, _ = parecidos_rutas(data)
    if book['id'] not in rutas:
        return []
    books = published_books(data)

    def index():
        by_genre = {}
        for n, x in enumerate(books):
            for g in rutas.get(x['id'], ((),))[0]:
                by_genre.setdefault(g, []).append(n)
        return by_genre
    by_genre = cached(data, 'parecidos_por_genero', index)
    near = set()
    for g in rutas[book['id']][0]:
        near.update(by_genre.get(g, ()))
    pool = related_pool(data)
    mine = {c['id'] for c in categories(data, book)}
    total = len(pool['books']) + 1
    anchor = related_work(book)
    ranked = []
    for n in near:
        x = books[n]
        why = parecido_motivo(book, x, rutas)
        if why is None or same_work_as(anchor, related_work(x)) or (WORK_OF.get(x['id']) and WORK_OF.get(x['id']) == WORK_OF.get(book['id'])):
            continue
        # Categorías del catálogo en común, cada una por lo rara que es (como el carrusel), en orden fijo y redondeado.
        common = sum(math.log(total / (1 + pool['counts'].get(c, 0))) for c in sorted(mine & (pool['cats'].get(x['id']) or {c['id'] for c in categories(data, x)})))
        ranked.append((-len(why[1]), -bool(x.get('sinopsis_breve')), -round(common, 9), x['titulo'].casefold(), x['id'], x, why))
    ranked.sort(key=lambda r: r[:5])
    out, seen, firma, ajenas = [], set(), 0, {}
    for *_, x, (kind, shared) in ranked:
        work = WORK_OF.get(x['id']) or related_work(x)
        if work in seen:
            continue
        if kind != 'franja':
            if firma >= PARECIDOS_MISMA_FIRMA:
                continue
            firma += 1
        else:
            authors, saga = _parecidos_firma(x)
            keys = {('a', a) for a in authors} | ({('s', saga)} if saga else set())
            if any(ajenas.get(k, 0) >= PARECIDOS_POR_FIRMA_AJENA for k in keys):
                continue
            for k in keys:
                ajenas[k] = ajenas.get(k, 0) + 1
        seen.add(work)
        out.append((x, kind, shared))
        if len(out) == PARECIDOS_MAX:
            break
    return out


def parecidos_indexable(picks):
    """Umbral de calidad (D4: las páginas nuevas con poco contenido no se indexan): PARECIDOS_MIN parecidos, de ellos
    PARECIDOS_INDEX_OTROS de otra autoría y otra saga (si no, la página es «Más del autor» otra vez) y
    PARECIDOS_INDEX_SINOPSIS con sinopsis publicada (si no, solo son portadas)."""
    return (len(picks) >= PARECIDOS_MIN
            and sum(kind == 'franja' for _, kind, _ in picks) >= PARECIDOS_INDEX_OTROS
            and sum(bool(x.get('sinopsis_breve')) for x, _, _ in picks) >= PARECIDOS_INDEX_SINOPSIS)


def parecidos_piloto(data, fase=None):
    """{id: parecidos} de las fichas del piloto: publicadas, ya a la venta, fuera del control de seo_grupos y con
    PARECIDOS_MIN parecidos fiables, en un orden fijo (hash de la obra con PARECIDOS_SAL) hasta `fase` fichas. Todas
    las ediciones de una obra comparten hash: entra la primera por id y las demás no (serían la misma página)."""
    fase = PARECIDOS_FASE if fase is None else fase

    def pick():
        if fase <= 0:
            return {}
        books = published_books(data)
        anchor = data_anchor(books)
        ediciones = seo_grupos.ediciones_de_obra(ROOT)
        rutas, _ = parecidos_rutas(data)
        order = sorted((hashlib.sha256(f'{PARECIDOS_SAL}:{seo_grupos.obra(b["id"], ediciones)}'.encode('utf-8')).hexdigest(), b['id'], b)
                       for b in books if b['id'] in rutas)
        chosen, works = {}, set()
        for _, _, b in order:
            work = seo_grupos.obra(b['id'], ediciones)
            if work in works or not is_released(b, anchor) or seo_grupos.grupo(work) == 'control':
                continue
            picks = parecidos_de(data, b)
            if len(picks) < PARECIDOS_MIN:
                continue
            works.add(work)
            chosen[b['id']] = picks
            if len(chosen) >= fase:
                break
        return chosen
    return pick() if fase != PARECIDOS_FASE else cached(data, 'parecidos_piloto', pick)


def parecidos_link(data, b):
    """Enlace de la ficha a su página de parecidos, con la clase del enlace «Más del autor» (sin diseño nuevo)."""
    picks = parecidos_piloto(data).get(b['id'])
    if not picks:
        return ''
    return ('<p class="catalogue-more-author"><a href="' + parecidos_url(b) + '">Si te gustó «' + esc(display_title(b['titulo']))
            + '»: ' + str(len(picks)) + ' libros parecidos</a></p>')


def _genre_names(shared, nombres):
    gen = nombres.get('gen') or {}
    return sorted({gen.get(g[2], g[2].replace('-', ' ')) for g in shared})


def render_parecidos(b, picks, data, template):
    """Página «Si te gustó X»: la tarjeta de las listas del catálogo por parecido, con su motivo en una línea, y un
    texto corto hecho con los datos. El ItemList repite la lista del HTML en el mismo orden."""
    books = published_books(data)
    anchor = data_anchor(books)
    canonical = SITE + parecidos_url(b)
    _, nombres = parecidos_rutas(data)
    shown = display_title(b['titulo'])
    authors = [a for a in b['autores'] if a not in COLLECTIVE_AUTHORS][:3]
    by = (' de ' + _spanish_list(authors)) if authors else ''
    genres = _genre_names(set().union(*(s for _, _, s in picks)), nombres)
    heading = 'Si te gustó «' + shown + '»: libros parecidos'
    title = title_that_fits('Libros parecidos a ' + t for t in short_titles(shown))
    otros = sum(kind == 'franja' for _, kind, _ in picks)
    bands = parecidos_rutas(data)[0].get(b['id'], ((), ()))[1]
    band_names = sorted(n for x in bands if x not in VAGUE_GENRES and (n := nombres.get('tipo', {}).get(x)))
    franja = (' y su franja de edad (' + _spanish_list(band_names) + ')') if band_names else ' y el público adulto' if 'adultos' in bands else ' y que son para niños o jóvenes'
    summary = (str(len(picks)) + ' libros del catálogo parecidos a «' + shown + '»' + by + ': comparten con él su género en Amazon ('
               + _spanish_list(genres[:3]) + ')' + (franja if otros else '') + '.')
    notes = {}
    for x, kind, shared in picks:
        lead = {'saga': 'De la misma saga', 'autor': 'Del mismo autor', 'franja': 'Mismo género'}[kind]
        notes[x['id']] = lead + ': ' + _spanish_list(_genre_names(shared, nombres)[:2])
    facts = ('<p>Cada libro comparte con «' + esc(shown) + '» al menos un género de Amazon y, además, el público, el autor o la saga. '
             'No se cuentan otras ediciones del mismo libro.</p>'
             '<p><a href="' + url(b) + '">Ver la ficha de «' + esc(shown) + '»</a></p>')
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), (shown, url(b)), ('Libros parecidos', parecidos_url(b))]
    main = ficha_portada(trail, esc(heading),
                         ficha_seccion('parecidos-lista', 'Libros parecidos a ' + esc(shown), '<ul class="catalogue-related__rejilla">' + carousel_items([(x, notes[x['id']]) for x, _, _ in picks]) + '</ul>', 'catalogue-related catalogue-related--rejilla')
                         + ficha_seccion('parecidos-criterio', 'Cómo se eligen', facts, 'bk-caja')
                         + '<div class="catalogue-end"><a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div>', '<p>' + esc(summary) + '</p>')
    item_list = {'@type': 'ItemList', '@id': canonical + '#parecidos', 'name': title, 'numberOfItems': len(picks),
                 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': SITE + url(x), 'name': display_title(x['titulo'])} for i, (x, _, _) in enumerate(picks)]}
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': heading, 'description': summary, 'inLanguage': 'es',
         'about': {'@id': SITE + url(b) + '#book'},
         'dateModified': max(x['fecha_actualizacion'] for x in [b, *(x for x, _, _ in picks)]), 'mainEntity': {'@id': canonical + '#parecidos'}},
        item_list,
        _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, title + ' | David Porto Díaz', summary, schema, b)
    page = page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)
    if not parecidos_indexable(picks):
        page = page.replace('<meta name="robots" content="index,follow,max-image-preview:large" />', '<meta name="robots" content="noindex,follow" />', 1)
    return page


# Páginas «del libro a la pantalla» (David, 27/12: contenido propio de las películas y de la música para quien busca la
# película). Una por obra con texto propio (scripts/reading-screen-texts.py): sin él no hay página, solo la caja de la ficha.
PANTALLA_BASE = '/recomendaciones/en-pantalla/'
PANTALLA_NOMBRE = 'Qué cambia del libro a la pantalla'
PANTALLA_LIBROS = 24  # libros de la obra o de su saga que enseña la página
PANTALLA_VISTA = 9  # adaptaciones antes del desplegable


def paginas_pantalla(data, root=ROOT):
    """[{…obras_pantalla.grupos, url, texto}] de las obras con texto propio, con una dirección por nombre."""
    def build():
        textos, vistas, out = {k: t for k, v in obras_pantalla.leer_textos(root).items() if (t := publishable_screen_text(v, k)) is not None}, set(), []
        if not textos:
            return out
        for g in grupos_pantalla(data, root):
            # La obra principal del grupo puede cambiar al llegar otra: vale el texto de cualquiera de las suyas.
            if (texto := next((textos[o.lower()] for o in g['obras'] if o.lower() in textos), None)) is None:
                continue
            slug = slugify(g['nombre']) or g['slug']
            if slug in vistas or slug == 'pagina':  # dos obras con el mismo nombre: la segunda lleva a su autor
                slug = slugify(g['nombre'] + ' ' + (g['libros'][0][1]['autores'] or [g['slug']])[0])
            if slug in vistas:
                slug = g['slug']
            vistas.add(slug)
            out.append({**g, 'url': PANTALLA_BASE + slug + '/', 'texto': texto})
        return out
    return cached(data, 'paginas_pantalla', build)


def pantalla_de(data):
    """{id de libro: página de su obra}, para enlazarla desde la ficha."""
    return cached(data, 'pantalla_de', lambda: {b['id']: g for g in reversed(paginas_pantalla(data)) for _, b in g['libros']})


def pantalla_tipo(g):
    """«película», «serie» o «películas y series», según lo que se haya hecho de la obra."""
    return extras_amazon.que_son(g['piezas'])


def reparto_ld(nombre, personaje=None):
    """Un actor para los datos estructurados; con su personaje, como pide schema.org (PerformanceRole)."""
    actor = {'@type': 'Person', 'name': nombre}
    return {'@type': 'PerformanceRole', 'actor': actor, 'characterName': personaje} if personaje else actor


def pantalla_continuacion(g, libro, data):
    """«Ya la he visto, ¿por qué libro sigo?»: la entrega siguiente a la adaptada. Solo si todo sale de una misma obra y lleva
    el nombre de ese tomo, no el de la saga: con «InuYasha» o «Harry Bosch» no sabemos hasta dónde llega lo que ha visto."""
    x = saga_siguiente(data, libro) if len(g['obras']) == 1 else None
    nombre = slugify(g['nombre'])
    if not x or not slugify(faq_title(libro)).endswith(nombre) or slugify(saga_page_of(data, libro)['nombre']).startswith(nombre) or faq_title(x['libro']) == faq_title(libro):
        return ''
    page = saga_page_of(data, libro)
    return detail_question(f'Ya he visto {g["nombre"]} en la pantalla, ¿por qué libro sigo?',
                           '<p>Lo que has visto parte de «' + esc(faq_title(libro)) + '», el libro ' + str(x['numero'] - 1) + ' de la saga «' + esc(page['nombre'])
                           + '». El siguiente es <a href="' + url(x['libro']) + '">' + esc(faq_title(x['libro'])) + '</a>. Si prefieres empezar desde el principio, este es el <a href="'
                           + saga_url(page) + '">orden de lectura</a>.</p>')


def render_pantalla(g, data, template):
    """Página de una obra: qué se ha hecho con ella, qué cambia respecto al libro, qué leer antes, su música y sus libros."""
    t, nombre, tag, today = g['texto'], esc(g['nombre']), AUTHOR_TAG, HOY or site_clock.site_today().isoformat()
    canonical, que = SITE + g['url'], pantalla_tipo(g)
    libros = [b for _, b in g['libros']]
    mejores = best_selling_works([b for orden, b in g['libros'] if orden == g['libros'][0][0]], 3)
    shown = list({edition_key(b['titulo']): b for b in reversed(best_selling_works(libros, len(libros)))}.values())[::-1][:PANTALLA_LIBROS]
    cover = ('<ul class="bk-abanico" aria-label="' + esc('Libros de ' + g['nombre']) + '">'
             + ''.join('<li><a href="' + url(b) + '">' + image(b, sizes='(max-width: 700px) 16vw, 116px') + '</a></li>' for b in mejores) + '</ul>')
    heading = ('<h1>' + nombre + ': del libro a la pantalla</h1><div class="bk-firma"><p class="bk-grupo">' + esc(que[:1].upper() + que[1:]) + '</p>'
               '<p class="catalogue-author-count"><a href="#pantalla-libros">' + str(len(shown)) + (' libro' if len(shown) == 1 else ' libros') + ' en el catálogo</a></p></div>')
    buy = '<div class="bk-compra" data-barra="' + esc('El libro de ' + g['nombre']) + '"><a class="catalogue-buy-link" href="' + url(mejores[0]) + '">Ver el libro</a></div>'
    textos = {p['id']: p['texto'] for p in t['piezas']}
    # Delante, las que tienen texto; dentro de cada grupo, la que se puede ver y la más nueva.
    piezas = sorted(g['piezas'], key=lambda p: (p['id'] not in textos, not p.get('asin'), -p['anio']))
    adaptaciones = extras_amazon.lista_piezas(piezas, tag, today, textos, 'prime-video-obra', PANTALLA_VISTA, gente_pantalla_enlaces(data))

    def parrafos(texto, antes='<p>', despues='</p>'):
        return ''.join(antes + esc(x.strip()) + despues for x in texto.split('\n\n') if x.strip())
    # Con las piezas de la ficha de libro (David, 01/01/2027: «texto plano de word ahí colocado sin más»): cada cambio en su
    # recuadro, el consejo junto al libro y la música al lado de sus discos.
    diferencias = ('<ul class="bk-cambios">' + parrafos(t['diferencias'], '<li><p>', '</p></li>') + '</ul>'
                   '<div class="bk-antes"><a class="bk-antes__libro" href="' + url(mejores[0]) + '" tabindex="-1" aria-hidden="true">' + image(mejores[0], True, '84px', alt='') + '</a>'
                   '<div><h3>Qué leer y qué ver antes</h3>' + parrafos(t['leer_o_ver'])
                   + '<a class="text-action" href="' + url(mejores[0]) + '">Ver «' + esc(faq_title(mejores[0])) + '»</a></div></div>')
    sobre_musica, discos = parrafos(t.get('musica') or ''), extras_amazon.lista_musica(g['musica'], tag)
    musica = '<div class="bk-musica">' + ('<div>' + sobre_musica + '</div>' if sobre_musica else '') + discos + '</div>' if sobre_musica or discos else ''
    faq = pantalla_continuacion(g, mejores[0], data) + ''.join(detail_question(x['pregunta'], '<p>' + esc(x['respuesta']) + '</p>') for x in t['faq'])
    fuentes = ('<ul>' + ''.join('<li>' + (fuente_enlazada(f['url'], f['titulo']) if third_party_links.alive(f['url']) else esc(f['titulo'])) + '</li>' for f in t['fuentes'])
               + '</ul><p class="catalogue-source">Texto revisado ' + esc(_on_date(life_date_label(t['fecha_revision']))) + '. Las fechas, el reparto y la dirección son de Wikidata.</p>')
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), (PANTALLA_NOMBRE, PANTALLA_BASE), (g['nombre'], g['url'])]
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">' + nombre + '</li>'
    body = (ficha_pestanas([(i, x) for i, x, on in (('pantalla-versiones', 'Versiones', True), ('pantalla-diferencias', 'Libro y pantalla', True), ('pantalla-musica', 'Música', musica),
                                                    ('pantalla-libros', 'Libros', True), ('pantalla-faq', 'Preguntas', faq)) if on])
            + '<section class="bk-caja bk-pantalla" aria-labelledby="pantalla-versiones"><h2 id="pantalla-versiones">' + esc(que[:1].upper() + que[1:]) + ' de ' + nombre + '</h2>' + adaptaciones + '</section>'
            + ficha_seccion('pantalla-diferencias', 'Qué cambia entre el libro y la pantalla', diferencias, 'bk-caja')
            + (ficha_seccion('pantalla-musica', 'Música y banda sonora', musica, 'bk-caja') if musica else '')
            + ficha_seccion('pantalla-libros', 'Libros de ' + nombre, card_grid(shown, data, data_anchor(published_books(data))))
            + ficha_preguntas('pantalla-faq', 'Preguntas sobre ' + nombre, faq) + ficha_plegada('pantalla-fuentes', 'Fuentes', fuentes))
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs)
            + ficha_cabecera(cover, heading, buy, '<p>' + esc(t['intro']) + '</p>') + body
            + '<div class="catalogue-end"><a class="text-action" href="' + PANTALLA_BASE + '">Más libros llevados a la pantalla</a></div></main>')
    title = title_that_fits([f'{g["nombre"]}: libro y {que}, diferencias y orden', f'{g["nombre"]}: diferencias entre libro y {que}', f'{g["nombre"]}: libro y {que}', g['nombre']])
    summary = first_sentence(t['intro']) if len(t['intro']) > META_LIMIT else t['intro']
    obra = {'@type': 'CreativeWork', '@id': canonical + '#obra', 'name': g['nombre'], 'author': [{'@type': 'Person', 'name': a} for a in libros[0]['autores'][:3] if a not in COLLECTIVE_AUTHORS]}
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'WebPage', '@id': canonical, 'url': canonical, 'name': title, 'description': summary, 'inLanguage': 'es', 'dateModified': t['fecha_revision'],
         'about': {'@id': canonical + '#obra'}, 'mentions': [{'@id': SITE + url(b) + '#book'} for b in shown[:8]]}, obra,
        *({'@type': 'TVSeries' if p['tipo'] in extras_amazon.SERIES else 'Movie', '@id': canonical + '#' + p['id'], 'name': p['titulo'], 'dateCreated': str(p['anio']),
           'sameAs': 'https://www.wikidata.org/wiki/' + p['id'], 'isBasedOn': {'@id': canonical + '#obra'},
           **({'director': [{'@type': 'Person', 'name': n} for n in p['direccion']]} if p.get('direccion') else {}),
           **({'actor': [reparto_ld(n, (p.get('papeles') or {}).get(n)) for n in p['reparto']]} if p.get('reparto') else {})} for p in g['piezas']),
        _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, title + ' | David Porto Díaz', summary, schema, mejores[0])
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


def obra_rows(paginas, data, anchor):
    """Una fila por obra con película o serie. Las más leídas primero; su fecha es la de su última película o serie."""
    index, leidos, rows = category_index(data), audit_ratings(), []
    opiniones = lambda b: (leidos.get(b['id']) or (0, 0))[1]  # noqa: E731
    for g in paginas:
        libros = sorted((b for _, b in g['libros']), key=opiniones, reverse=True)
        anio = max(int(p['anio']) for p in g['piezas'])
        latest = min(f'{anio}-01-01', anchor)
        rows.append({**entity_stats(libros, data, index, anchor), 'g': g, 'leidos': libros, 'name': g['nombre'], 'owners': [], 'score': opiniones(libros[0]),
                     'latest': latest, 'dates': [latest], 'upcoming': [], 'upcoming_label': '', 'cuando': f'Lo último · {anio}'})
    return sorted(rows, key=lambda r: (-r['score'], [-ord(c) for c in r['latest']], r['name'].casefold()))


def obra_card(r, lazy=True):
    """La tarjeta de una obra llevada a la pantalla: la portada y la compra de su libro más leído, y sus películas y series."""
    g, libros = r['g'], r['leidos']
    piezas = sorted(g['piezas'], key=lambda p: int(p['anio']), reverse=True)
    star = next((b for b in libros if amazon_destination(b)), libros[0])
    autores = [a for a in star['autores'] if a not in COLLECTIVE_AUTHORS][:2]
    enlace = amazon_destination(star) or amazon_author_destination({'nombre': autores[0] if autores else g['nombre']}, libros)
    cover = '<span class="catalogue-cover-box">' + image(star, lazy, "(max-width: 600px) 35vw, 200px", "catalogue-book-cover", "Portada de " + display_title(star["titulo"])) + '</span>'
    filas = ''.join(f'<li><a href="{g["url"]}"><span>{esc(p["titulo"])}</span><small>{esc(str(p["anio"]))}</small></a></li>' for p in piezas[:HUB_CARD_BOOKS])
    buscable = ' '.join([g['nombre'], *dict.fromkeys(x for b in libros for x in (*b['autores'], b['titulo'])), *dict.fromkeys(p['titulo'] for p in piezas)])
    return hub_card(r, g, PANTALLA_BASE, cover, buscable, g['url'], enlace, ', '.join(autores), (f'{len(piezas)} {extras_amazon.que_son(piezas)}',), hub_text(libros, g['texto']),
                    books_html=f'<ul class="catalogue-hub-books" aria-label="Películas y series de {esc(g["nombre"])}">{filas}</ul>', buy_text='Libro en Amazon',
                    amazon_label='Libro en Amazon: ' + display_title(star['titulo']))


OBRA_HUB_SORTS = (('editorial', 'Las más leídas'), ('fecha_desc', 'Llevadas hace menos a la pantalla'), ('nombre', 'Nombre · A–Z'))


def obra_hub_spec():
    return {'key': 'pantalla', 'hub_class': 'catalogue-sagas-hub', 'base': PANTALLA_BASE, 'noun_one': 'obra', 'noun_many': 'obras', 'todos': 'todas las', 'crumb': PANTALLA_NOMBRE,
            'h1': PANTALLA_NOMBRE, 'h2': 'Las obras', 'lead': 'En la página de cada obra están las diferencias entre el libro y su película o su serie, qué conviene leer antes y su banda sonora.',
            'quiz': '', 'min_owners': 2, 'fechas': False, 'search_label': 'Buscar por obra, autor, película o serie', 'search_placeholder': 'Obra, autor o película',
            'title': 'Del libro a la película o la serie: qué cambia | David Porto Díaz',
            'description': '{n} obras con película o serie: qué cambia respecto al libro, qué leer antes y su banda sonora.',
            'other_link': f'<a class="text-action" href="{FORMAT_PAGES["pantalla:" + extras_amazon.EN_PANTALLA]["url"]}">Todos los libros con película o serie</a>',
            'card': obra_card, 'sorts': lambda rows: OBRA_HUB_SORTS, 'orden': 'score',
            'schema_item': lambda r: {'@type': 'WebPage', 'name': r['name'], 'url': SITE + r['g']['url']}}


def render_pantalla_indice(paginas, data, template, page_number=1):
    """Las obras con página, con el mismo componente que los autores y las sagas (David, 01/01: «tiene un formato diferente»)."""
    rows = una_vez('filas-pantalla', (paginas, data), lambda: obra_rows(paginas, data, data_anchor(published_books(data))))
    return render_hub_index(obra_hub_spec(), rows, published_books(data), template, data, page_number)


def pantalla_index_files(paginas, data, template):
    rows = una_vez('filas-pantalla', (paginas, data), lambda: obra_rows(paginas, data, data_anchor(published_books(data))))
    return {**{catalogue_page_url(n, PANTALLA_BASE).lstrip('/') + 'index.html': render_pantalla_indice(paginas, data, template, n) for n in range(1, personas_page_count(paginas) + 1)},
            **hub_index_files(obra_hub_spec(), rows)}


def pantalla_registry_entries(paginas):
    if not paginas:
        return []
    comun = {'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary',
             'audience': ['reader'], 'jobs': ['buscar-lecturas']}
    return [{'id': 'reading-index-en-pantalla', 'url': PANTALLA_BASE, 'label': PANTALLA_NOMBRE, 'shortLabel': PANTALLA_NOMBRE, **comun,
             'sourceFile': PANTALLA_BASE.lstrip('/') + 'index.html'}] + [
        {'id': f'reading-page-en-pantalla-{n}', 'url': catalogue_page_url(n, PANTALLA_BASE), 'label': f'{PANTALLA_NOMBRE}: página {n}', 'shortLabel': f'{PANTALLA_NOMBRE} · página {n}',
         **{k: v for k, v in comun.items() if k not in ('audience', 'jobs')}, 'searchIndex': False, 'sourceFile': catalogue_page_url(n, PANTALLA_BASE).lstrip('/') + 'index.html'}
        for n in range(2, personas_page_count(paginas) + 1)] + [
        {'id': 'reading-pantalla-' + g['slug'], 'url': g['url'], 'label': g['nombre'] + ': del libro a la pantalla', 'shortLabel': g['nombre'], **comun,
         'sourceFile': g['url'].lstrip('/') + 'index.html'} for g in sorted(paginas, key=lambda g: g['url'])]


OFICIO_TARJETAS = 24  # tarjetas a la vista en la página de quien traduce, ilustra o narra; los demás libros, en lista


def oficios(data):
    """{oficio: [persona]} de oficios_libro con página propia."""
    return cached(data, 'oficios', lambda: {o: oficios_libro.personas(published_books(data), o, lambda b: (edition_key(b['titulo']), (b['autores'] or [''])[0]), lambda libros: len(obras_de_oficio(libros)))
                                            for o in oficios_libro.OFICIOS})


def oficio_enlazado(data, b, oficio):
    """Los nombres de la ficha técnica, con enlace a su página si la tienen."""
    con_pagina = cached(data, 'oficios_enlaces', lambda: {k: v for gente in oficios(data).values() for k, v in oficios_libro.enlaces(gente).items()})
    nombres = oficios_libro.nombres_de(b, oficios_libro.OFICIOS[oficio]['campo'])
    return Marca(', '.join(f'<a href="{con_pagina[oficio, n]}">{esc(n)}</a>' if (oficio, n) in con_pagina else esc(n) for n in nombres))


def oficio_verbo(p):
    """«ha traducido al español», «ha ilustrado», «pone voz a»; sin idioma si traduce a varios."""
    if p['oficio'] == 'traductores':
        return 'ha traducido' + (' al español' if {b.get('idioma') for b in p['libros']} == {'es'} else '')
    return 'ha ilustrado' if p['oficio'] == 'ilustradores' else 'pone voz a'


DE_OFICIO_APARTE = re.compile(r'\b(?:tomo|vol|volumen|parte|estuche|contiene|comic|novela grafica|adaptacion)\b')


def clave_de_oficio(b):
    """Obra de un libro para contar las de quien traduce, ilustra o narra. Amazon mete la edición dentro del título: «Harry
    Potter y la Orden del Fénix – Ravenclaw (…)» y «(…) (edición con marcapáginas)» son la misma obra. Vale el título hasta
    el primer paréntesis, sin la palabra suelta tras el guion; un tomo («(II)», «nº 07/14») sigue siendo otra obra."""
    titulo = b['titulo']
    corto, _, resto = titulo.partition(' (')
    while resto != (menos := re.sub(r'[(\[][^()\[\]]*[)\]]', ' ', resto)):
        resto = menos
    fuera = resto.partition(')')[2]
    if not corto.strip() or re.match(r'[IVX]+\)', resto) or re.search(r'\d', fuera) or DE_OFICIO_APARTE.search(_plain(titulo)):
        corto = titulo
    elif re.fullmatch(r'\S+(?: \S+){2,} [-–] [^\W\d]+', corto):
        corto = re.split(r' [-–] ', corto)[0]
    # El estuche que solo lo dice entre paréntesis («Dune (estuche con: …)») perdería esa marca en 'edition_key'.
    otra = sorted(set(DE_OFICIO_APARTE.findall(_plain(titulo))) - {'tomo', 'vol', 'volumen', 'parte'})
    return edition_key(corto), adaptation_kind(titulo), tuple(otra), (b['autores'] or [''])[0]


def obras_de_oficio(libros):
    """Un libro por obra, de más a menos vendida: lo que lista la página de la persona y lo que cuenta el índice."""
    return best_selling_works(libros, len(libros), clave_de_oficio)


def render_oficio(p, data, template, autores):
    """Página de quien traduce, ilustra o narra: a qué autores, qué géneros y todos sus libros. Solo cuenta lo que dicen las
    fichas; el nombre puede ser de dos personas y por eso se habla de «los libros que llevan su nombre»."""
    o, nombre, anchor = oficios_libro.OFICIOS[p['oficio']], esc(p['nombre']), data_anchor(published_books(data))
    canonical, verbo = SITE + p['url'], oficio_verbo(p)
    libros = p['libros']
    obras = obras_de_oficio(libros)
    mejores = obras[:3]
    por_autor = Counter(a for b in obras for a in b['autores'] if a not in COLLECTIVE_AUTHORS)
    generos = author_genres(data, libros)[:3]
    titulos = _spanish_list(list(dict.fromkeys(f'«{short_titles(display_title(b["titulo"]))[-1]}»' for b in mejores)))  # sin serie ni subtítulo
    con = [a for a, _ in por_autor.most_common(3)]
    de = _spanish_list(con) if con else ''
    intro = f'{p["nombre"]} {verbo} {miles(len(obras))} obras de este catálogo, entre ellas {titulos}.'
    if con:
        intro += f' {"El autor que más se repite es" if len(por_autor) > 1 and por_autor.most_common(2)[0][1] > por_autor.most_common(2)[1][1] else "Son libros de"} ' + (con[0] if len(por_autor) > 1 and por_autor.most_common(2)[0][1] > por_autor.most_common(2)[1][1] else de) + '.'
    horas = sum(b.get('duracion_audiolibro_min') or 0 for b in obras) // 60 if p['oficio'] == 'narradores' else 0
    if horas:
        intro += f' Suman unas {miles(horas)} horas de audio.'
    suyo = autores.get(p['nombre'])
    aparte = f'<p>También escribe: <a href="{author_url(suyo)}">sus libros como autor o autora</a>.</p>' if suyo else ''
    charla = entrevistas.de_oficio(p['url'])
    if charla:
        aparte += entrevistas.enlace_desde_ficha(charla, 'Leer su entrevista en ' + entrevistas.SECCION)
    cover = ('<ul class="bk-abanico" aria-label="' + esc('Libros ' + o['que'] + ' ' + p['nombre']) + '">'
             + ''.join('<li><a href="' + url(b) + '">' + image(b, sizes='(max-width: 700px) 16vw, 116px') + '</a></li>' for b in mejores) + '</ul>')
    foto = foto_de_persona(p, data, autores)
    if foto:
        cover = author_photo({'nombre': p['nombre'], 'foto': foto}, False)
    chips = ''.join('<li><a href="' + tag_href(g) + '"' + genre_attr([g]) + '>' + esc(g['nombre']) + '</a></li>' for g in generos)
    heading = ('<h1>' + nombre + '</h1><div class="bk-firma"><p class="bk-grupo">' + esc(o['uno']) + '</p><p class="catalogue-author-count"><a href="#oficio-libros">'
               + miles(len(obras)) + ' obras en el catálogo</a></p></div>' + ('<ul class="catalogue-tags catalogue-tags--compact">' + chips + '</ul>' if chips else ''))
    buy = '<div class="bk-compra" data-barra="' + esc('Libros ' + o['que'] + ' ' + p['nombre']) + '"><a class="catalogue-buy-link" href="' + url(mejores[0]) + '">Ver ' + esc('«' + card_title(mejores[0]) + '»') + '</a></div>'
    suyos = {}
    for b in obras:
        for a in b['autores']:
            suyos.setdefault(a, []).append(b)
    lista_autores = [(author_url(autores[a]) if a in autores else None, a, f'{n} ' + ('obra' if n == 1 else 'obras'), suyos[a]) for a, n in por_autor.most_common(40)]
    resto = obras[OFICIO_TARJETAS:]
    mas = ('<details class="bk-caja bk-plegada"><summary><h3>Otras ' + miles(len(resto)) + ' obras</h3></summary><ul class="bk-ranking">' + ''.join(
        '<li><a href="' + url(b) + '">' + esc(display_title(b['titulo'])) + '</a> <small>' + esc(', '.join(b['autores'][:2])) + '</small></li>' for b in resto) + '</ul></details>') if resto else ''
    accion = {'traductores': ('traducido', 'traduce'), 'ilustradores': ('ilustrado', 'ilustra'), 'narradores': ('narrado', 'narra')}[p['oficio']]
    faq = [(f'¿Qué libros ha {accion[0]} {p["nombre"]}?', f'{miles(len(obras))} obras del catálogo llevan su nombre. Entre las más vendidas: '
            + '; '.join(f'«{display_title(b["titulo"])}»' + (f', de {_spanish_list(b["autores"][:2])}' if b['autores'] else '') for b in obras[:5]) + '.')]
    if len(por_autor) > 1:
        faq.append((f'¿A qué autores {accion[1]} {p["nombre"]}?', 'A ' + _spanish_list([f'{a} ({n})' if n > 1 else a for a, n in por_autor.most_common(8)]) + (', entre otros.' if len(por_autor) > 8 else '.')))
    if generos:
        faq.append((f'¿Qué tipo de libros {accion[1]}?', 'Sobre todo ' + _spanish_list([g['nombre'].lower() for g in generos]) + '.'))
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), (o['muchos'], o['base']), (p['nombre'], p['url'])]
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">' + nombre + '</li>'
    fuente = ('<p class="catalogue-source">Los nombres salen de la ficha de cada edición en Amazon. Se cuentan los libros que llevan este nombre: '
              'si lo comparten dos personas, aparecen juntas.</p>')
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs)
            + ficha_cabecera(cover, heading, buy, '<p>' + esc(intro) + '</p>' + aparte)
            + ficha_pestanas([(i, t) for i, t, on in (('oficio-libros', 'Libros', True), ('oficio-autores', 'Autores', len(por_autor) > 1), ('oficio-faq', 'Preguntas', True)) if on])
            + ficha_seccion('oficio-libros', 'Libros ' + o['que'] + ' ' + nombre, card_grid(obras[:OFICIO_TARJETAS], data, anchor) + mas)
            + (fichas_con_portada('oficio-autores', 'Autores', 'de autores', lista_autores, unidad=' autores') if len(por_autor) > 1 else '')
            + ficha_preguntas('oficio-faq', 'Preguntas sobre ' + nombre, ''.join(detail_question(q, '<p>' + esc(r) + '</p>') for q, r in faq)) + fuente + persona_foto_credito(p, data, autores)
            + '<div class="catalogue-end"><a class="text-action" href="' + o['base'] + '">Ver todos: ' + esc(o['muchos']) + '</a></div></main>')
    rol = {'traductores': 'traducción', 'ilustradores': 'ilustración', 'narradores': 'voz de audiolibros'}[p['oficio']]
    title = title_that_fits([f'{p["nombre"]}, {rol}: {len(obras)} libros y autores', f'{p["nombre"]}: {rol} y libros', f'{p["nombre"]}: {rol}', p['nombre']])
    persona = persona_jsonld(p, data, autores, o['uno'])
    if charla:
        persona['subjectOf'] = {'@id': SITE + entrevistas.url(charla)}
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': title, 'description': intro, 'inLanguage': 'es', 'dateModified': anchor, 'mainEntity': {'@id': persona['@id']}},
        persona,
        {'@type': 'ItemList', '@id': canonical + '#lista', 'numberOfItems': len(obras), 'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'url': SITE + url(b), 'name': display_title(b['titulo'])} for i, b in enumerate(obras[:OFICIO_TARJETAS])]}, _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, title + ' | David Porto Díaz', descripcion_corta(intro), schema, mejores[0])
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


def premios(data, autores=None, root=ROOT):
    """{'paginas': [premio con página], 'de_autor': {slug: [premio]}}. Se calcula una vez, antes de pintar a los autores, con los
    que tienen libros (`autores`); quien pinta una ficha suelta, sin ellos, no tiene premios que enseñar."""
    vacio = {'paginas': [], 'de_autor': {}}
    if autores is None:
        return (catalogue_cache(data) or {}).get('premios') or vacio
    conf, de = premios_libros.lista(root), libros_por(published_books(data), 'por-autor', lambda b: b['autores'])
    firma = lambda a, obra: (libro_premiado(obra, de.get(a['nombre'], ())) is not None, len(de.get(a['nombre'], ())))  # noqa: E731
    ganadores, completo = premios_libros.palmares(conf, premios_libros.leer(root), autores, firma), premios_libros.leer_palmares(root)
    premios_libros.obras_del_titulo(conf, ganadores, de)
    premios_libros.manda_el_palmares(conf, ganadores, completo['premios'], autores, de, firma)
    paginas = [{**p, 'entero': completo['premios'].get(p['slug'], []) if p.get('palmares') is not None else [], 'fecha': completo['fecha']}
               for p in premios_libros.con_pagina(conf, ganadores)]
    hechos = {'paginas': paginas, 'de_autor': premios_libros.de_cada_autor(conf, ganadores, paginas)}
    if (cache := catalogue_cache(data)) is not None:
        cache['premios'] = hechos
    return hechos


def libro_premiado(obra, libros):
    """La edición más vendida de la obra premiada entre `libros` (los de su autor), o None si no está. Un estuche no lo es."""
    sueltos = [b for b in libros if not premios_libros.LOTE.search(b['titulo']) and premios_libros.es_la_obra(obra, b)] if obra else []
    return best_selling_works(sueltos, 1)[0] if sueltos else None


def premios_autor_html(filas):
    """Los premios de un autor para su ficha: nombre (con enlace si el premio tiene página), año y obra premiada."""
    return '<ul class="bk-ranking bk-ranking--papel">' + ''.join(
        '<li>' + (f'<a href="{f["url"]}">{esc(f["nombre"])}</a>' if f['url'] else esc(f['nombre']))
        + ' <small>' + f['anio'] + (f', por «{esc(f["obra"])}»' if f['obra'] else '') + '</small></li>' for f in filas) + '</ul>'


WIKIDATA_ENLACE = '<a href="https://www.wikidata.org/" rel="noopener noreferrer" target="_blank">Wikidata<span class="sr-only"> (otra pestaña)</span></a>'
PREMIOS_FUENTE = ('<p class="catalogue-source">Los premios y los años salen de ' + WIKIDATA_ENLACE + '; la obra premiada, de ahí o de la cubierta del libro. '
                  'Solo figuran los autores con libros en este catálogo: no es el palmarés completo.</p>')
PALMARES_VISTA = 12  # ganadores del palmarés entero a la vista; los demás, plegados


def palmares_entero_html(p, libro_de):
    """Todos los ganadores de un premio, estén o no en el catálogo: enlaza a los autores y las obras que sí. `libro_de`: {id de la fila: libro}."""
    def fila(x):
        aqui = x.get('aqui')
        quien = '<a href="' + author_url(aqui['autor']) + '">' + esc(aqui['autor']['nombre']) + '</a>' if aqui else esc(x['nombre'])
        obra, libro = aqui['obra'] if aqui else x.get('obra'), libro_de.get(id(aqui)) if aqui else None
        titulo = '«' + esc(obra or '') + '»'
        return ('<li><span><b>' + x['anio'] + '</b> ' + quien + '</span>'
                + ('<small>' + ('<a href="' + url(libro) + '">' + titulo + '</a>' if libro else titulo) + '</small>' if obra else '') + '</li>')

    lista = lambda xs: '<ol class="bk-ranking bk-ranking--papel">' + ''.join(map(fila, xs)) + '</ol>'  # noqa: E731
    filas, faltan = p['entero'], premios_libros.sin_ganador(p['entero'])
    resto = filas[PALMARES_VISTA:]
    return (lista(filas[:PALMARES_VISTA])
            + ('<details class="bk-caja bk-plegada"><summary><h3>Ganadores de ' + resto[0]['anio'] + ' a ' + resto[-1]['anio'] + '</h3></summary>' + lista(resto) + '</details>' if resto else '')
            + ('<p>Sin ganador en la lista: ' + _spanish_list(faltan) + '. Esos años quedó desierto, no se convocó o no consta.</p>' if faltan else ''))


def render_premio(p, data, template):
    """Página de un premio: quién lo ha ganado de los autores del catálogo, por qué obra y qué libros suyos hay."""
    books = published_books(data)
    de, anchor, canonical = libros_por(books, 'por-autor', lambda b: b['autores']), data_anchor(books), SITE + p['url']
    filas = [{**f, 'libros': de[f['autor']['nombre']]} for f in p['filas']]
    for f in filas:
        f['libro'] = libro_premiado(f['obra'], f['libros'])
    entero, libro_de = p.get('entero') or [], {id(antes): f['libro'] for antes, f in zip(p['filas'], filas)}
    # Una tarjeta por fila: la obra premiada si está; si no, el libro más vendido de quien lo ganó.
    tarjetas = list({b['id']: b for b in (f['libro'] or best_selling_works(f['libros'], 1)[0] for f in filas)}.values())
    ultimo, premiadas = filas[0], sum(1 for f in filas if f['libro'])
    por = lambda f: f', por «{f["obra"]}»' if f['obra'] else ''  # noqa: E731
    if entero:  # quién lo ganó el último año, tenga o no libros aquí
        ganaron = _spanish_list([x['nombre'] + por({'obra': (x.get('aqui') or x).get('obra')}) for x in entero if x['anio'] == entero[0]['anio']]) + '.'
        intro = f'{p["nombre"]} {entero[0]["anio"]}: {ganaron} {p["que"]} {miles(p["autores"])} de sus ganadores tienen libros en este catálogo.'
    else:
        intro = (f'{p["que"]} {miles(p["autores"])} de sus ganadores tienen libros en este catálogo; el más reciente, '
                 f'{ultimo["autor"]["nombre"]} ({ultimo["anio"]}{por(ultimo)}).')
    if premiadas:
        intro += ' También está la obra premiada de uno de ellos.' if premiadas == 1 else f' También están {miles(premiadas)} obras premiadas.'
    cover = ('<ul class="bk-abanico" aria-label="' + esc('Libros de ganadores: ' + p['nombre']) + '">'
             + ''.join('<li><a href="' + url(b) + '">' + image(b, sizes='(max-width: 700px) 16vw, 116px') + '</a></li>' for b in tarjetas[:3]) + '</ul>')
    heading = ('<h1>' + esc(p['nombre']) + '</h1><div class="bk-firma"><p class="bk-grupo">Premio literario</p><p class="catalogue-author-count"><a href="#premio-ganadores">'
               + miles(p['autores']) + ' ganadores en el catálogo</a></p></div>')
    rotulo = next((f['obra'] for f in filas if f['obra'] and f['libro'] is tarjetas[0]), card_title(tarjetas[0]))
    buy = ('<div class="bk-compra" data-barra="' + esc(p['nombre']) + '"><a class="catalogue-buy-link" href="' + url(tarjetas[0]) + '">Ver '
           + esc('«' + rotulo + '»') + '</a></div>')

    def fila(f):
        firmas = ' / '.join('<a href="' + author_url(a) + '">' + esc(a['nombre']) + '</a>' for a in (f['autor'], *f['tambien']))
        obra = '«' + esc(f['obra'] or '') + '»'
        if f['libro']:
            obra = '<a href="' + url(f['libro']) + '">' + obra + '</a>'
        return f['libro'] or best_selling_works(f['libros'], 1)[0], '<strong>' + firmas + '</strong><p>' + f['anio'] + (', por ' + obra if f['obra'] else '') + '</p>', ''

    faq = [(f'{p["nombre"]}: ¿quién ganó en {entero[0]["anio"]}?', ganaron)] if entero else []
    if not entero or 'aqui' not in entero[0]:
        faq.append(('¿Quién es el último ganador con libros en el catálogo?', f'{ultimo["autor"]["nombre"]}, premiado en {ultimo["anio"]}{por(ultimo)}.'))
    veces = Counter(x['aqui']['autor']['nombre'] if 'aqui' in x else x['nombre'] for x in entero) if entero else Counter(f['autor']['nombre'] for f in filas)
    if repiten := [f'{a} ({n} veces)' for a, n in veces.most_common(6) if n > 1]:
        faq.append(('¿Quién lo ha ganado más de una vez?', ('' if entero else 'De los autores del catálogo, ') + _spanish_list(repiten) + '.'))
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Premios literarios', premios_libros.BASE), (p['nombre'], p['url'])]
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">' + esc(p['nombre']) + '</li>'
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs)
            + ficha_cabecera(cover, heading, buy, '<p>' + esc(intro) + '</p>')
            + ficha_pestanas([('premio-ganadores', 'Ganadores'), *([('premio-palmares', 'Año a año')] if entero else []), ('premio-libros', 'Libros'), ('premio-faq', 'Preguntas')])
            + ficha_seccion('premio-ganadores', 'Ganadores con libros aquí', motivos(map(fila, filas[:FILA_FICHAS]))
                            + ('<details class="bk-caja bk-plegada"><summary><h3>Otros ' + miles(len(filas) - FILA_FICHAS) + ' ganadores, hasta ' + filas[-1]['anio'] + '</h3></summary>'
                               + motivos(map(fila, filas[FILA_FICHAS:])) + '</details>' if len(filas) > FILA_FICHAS else ''))
            + (ficha_seccion('premio-palmares', 'Todos los ganadores, año a año', palmares_entero_html(p, libro_de)) if entero else '')
            + ficha_seccion('premio-libros', 'Libros de los ganadores', card_grid(tarjetas[:OFICIO_TARJETAS], data, anchor))
            + ficha_preguntas('premio-faq', 'Preguntas sobre los ganadores', ''.join(detail_question(q, '<p>' + esc(r) + '</p>') for q, r in faq))
            + ('<p class="catalogue-source">Ganadores, años y obras: ' + WIKIDATA_ENLACE + ' y Wikipedia, consultadas el ' + fecha_es(p['fecha']) + '.</p>' if entero else PREMIOS_FUENTE)
            + '<div class="catalogue-end"><a class="text-action" href="' + premios_libros.BASE + '">Todos los premios literarios</a></div></main>')
    title = title_that_fits([*([f'{p["nombre"]}: todos los ganadores, año a año'] if entero else []), f'{p["nombre"]}: ganadores y sus libros', f'{p["nombre"]}: ganadores', p['nombre']])
    autores = list({f['autor']['slug']: f['autor'] for f in filas}.values())
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': title, 'description': intro, 'inLanguage': 'es', 'dateModified': anchor, 'mainEntity': {'@id': canonical + '#lista'}},
        {'@type': 'ItemList', '@id': canonical + '#lista', 'numberOfItems': len(autores), 'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'url': SITE + author_url(a), 'name': a['nombre']} for i, a in enumerate(autores)]}, _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, title + ' | David Porto Díaz', descripcion_corta(intro), schema, tarjetas[0])
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


def render_premios_indice(paginas, data, template, root=ROOT):
    """Los premios con página, por grupos (`grupos` de config/premios-literarios.json)."""
    books, canonical = published_books(data), SITE + premios_libros.BASE
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Premios literarios', premios_libros.BASE)]
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">Premios literarios</li>'
    summary = f'{miles(len(paginas))} premios literarios con los ganadores que tienen libros en el catálogo, el año y la obra premiada.'
    de, usados = libros_por(books, 'por-autor', lambda b: b['autores']), set()

    def fila(p):
        primera = (p.get('entero') or p['filas'])[0]
        ultimo = (primera.get('aqui') or primera).get('autor', primera)['nombre']
        suyos = [b for f in p['filas'][:12] if (b := libro_premiado(f['obra'], de[f['autor']['nombre']]) or libro_de_autor(f['autor']['nombre'], books))]
        b = next((x for x in suyos if x['id'] not in usados), suyos[0] if suyos else None)
        usados.add(b and b['id'])
        return (b, '<strong><a href="' + p['url'] + '">' + esc(p['nombre']) + '</a></strong>',
                f'{miles(p["autores"])} ganadores con libros aquí; el último{" premiado" if p.get("entero") else ""}, {ultimo} ({primera["anio"]})')

    grupos = [(g, [p for p in paginas if p['grupo'] == g['id']]) for g in premios_libros.lista(root)['grupos']]
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs)
            + '<header class="bk-continuacion"><h1>Premios literarios</h1><p>' + esc(summary) + '</p></header>' + busca_en_lista('Busca un premio o un ganador')
            + ''.join(ficha_seccion('premios-' + g['id'], esc(g['nombre']), motivos(map(fila, ps))) for g, ps in grupos if ps)
            + PREMIOS_FUENTE + '</main>')
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': 'Premios literarios', 'description': summary, 'inLanguage': 'es', 'mainEntity': {'@id': canonical + '#lista'}},
        {'@type': 'ItemList', '@id': canonical + '#lista', 'numberOfItems': len(paginas), 'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'url': SITE + p['url'], 'name': p['nombre']} for i, p in enumerate(paginas)]}, _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, 'Premios literarios: ganadores y sus libros | David Porto Díaz', summary, schema, best_selling_works(books, 1)[0])
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


def premios_registry_entries(paginas):
    comun = {'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary',
             'audience': ['reader'], 'jobs': ['buscar-lecturas']}
    if not paginas:
        return []
    return [{'id': 'reading-index-premios', 'url': premios_libros.BASE, 'label': 'Premios literarios', 'shortLabel': 'Premios literarios', **comun,
             'sourceFile': premios_libros.BASE.lstrip('/') + 'index.html'},
            *({'id': 'reading-premio-' + p['slug'], 'url': p['url'], 'label': p['nombre'] + ': ganadores y sus libros', 'shortLabel': p['nombre'], **comun,
               'sourceFile': p['url'].lstrip('/') + 'index.html'} for p in sorted(paginas, key=lambda p: p['slug']))]


def grupos_pantalla(data, root=ROOT):
    """Las obras llevadas a la pantalla con sus libros, tengan o no texto propio."""
    return cached(data, 'grupos_pantalla', lambda: obras_pantalla.grupos(published_books(data), obras_pantalla.leer(root)))


def gente_pantalla(data):
    """{actores | directores | musicos: [persona]} con página propia."""
    return cached(data, 'gente_pantalla', lambda: {o: oficios_libro.personas_pantalla(grupos_pantalla(data), o) for o in oficios_libro.PANTALLA})


def gente_pantalla_enlaces(data):
    return cached(data, 'gente_pantalla_enlaces', lambda: {k: v for gente in gente_pantalla(data).values() for k, v in oficios_libro.enlaces_pantalla(gente).items()})


def publisher_logos(data, root=ROOT):
    """{slug: {url, ancho, alto, fuente[, fondo]}} (scripts/editoriales_logos.py), solo los que tienen su fichero en el almacén."""
    return cached(data, 'publisher_logos', lambda: {s: x for s, x in editoriales_logos.leer(root)['logos'].items() if cover_store.exists(x['url'], root)})


def personas_fotos(data, root=ROOT):
    """{slug: {nombre, qid, foto}} de quienes actúan, dirigen o ponen música (scripts/fotos_personas.py). Una foto sin su
    fichero en el almacén no se enseña, como las de autor."""
    return cached(data, 'personas_fotos', lambda: _fotos_guardadas('fotos', root))


def oficios_fotos(data, root=ROOT):
    """Lo mismo de quienes traducen, ilustran o narran, con los `oficios` que Wikidata les reconoce."""
    return cached(data, 'oficios_fotos', lambda: _fotos_guardadas('oficios', root))


def _fotos_guardadas(clave, root):
    ruta = root / 'data/reading-personas-fotos.json'
    fotos = json.loads(ruta.read_text(encoding='utf-8')).get(clave, {}) if ruta.is_file() else {}
    return {s: x if cover_store.exists(x['foto']['url'], root) else {**x, 'foto': None} for s, x in fotos.items()}


def autor_de_persona(p, data, autores):
    """La ficha de autor de quien traduce, narra, actúa… En el cine el nombre no basta: el John Williams de las bandas sonoras
    no es el de Stoner. Allí es el mismo solo si Wikidata dice que es la misma persona."""
    suyo = autores.get(p['nombre'])
    if not suyo or p.get('oficio') not in oficios_libro.PANTALLA:
        return suyo
    qid = (personas_fotos(data).get(p.get('slug')) or {}).get('qid')
    return suyo if qid and qid == suyo.get('wikidata') else None


def foto_de_persona(p, data, autores):
    """El retrato de quien traduce, narra, actúa…: en el cine, el suyo; en los libros, el de su ficha de autor y,
    si no lo tiene, el que da Wikidata a quien tiene ese oficio."""
    de_autor = (autor_de_persona(p, data, autores) or {}).get('foto')
    if p.get('oficio') in oficios_libro.PANTALLA:
        return (personas_fotos(data).get(p.get('slug')) or {}).get('foto') or de_autor
    suya = oficios_fotos(data).get(p.get('slug')) or {}
    return de_autor or (suya.get('foto') if p.get('oficio') in suya.get('oficios', ()) else None)


def persona_foto_credito(p, data, autores):
    """De quién es el retrato de la ficha: la licencia pide decirlo."""
    foto, suyo = foto_de_persona(p, data, autores), autor_de_persona(p, data, autores)
    if not foto:
        return ''
    if suyo and suyo.get('foto') is foto:
        return author_photo_credit_line(suyo)
    licencia = esc(foto['licencia'])
    if foto.get('licencia_url'):
        licencia = '<a href="' + esc(foto['licencia_url']) + '" target="_blank" rel="noopener noreferrer license">' + licencia + NEW_TAB + '</a>'
    return ('<p class="catalogue-source">Foto de <a href="' + esc(foto['fuente_url']) + '" target="_blank" rel="noopener noreferrer">'
            + esc(photo_credit_name(foto['autor'])) + NEW_TAB + '</a> · ' + licencia + '</p>')


def persona_jsonld(p, data, autores, trabajo):
    """El nodo de quien traduce, narra, actúa, dirige…: la misma identidad en todas sus páginas. Es la de su ficha de autor si la
    tiene; si no, la de su primer oficio con página. Una por página partía a la persona en varias para Google y dejó «Check
    content indexes» en rojo en main (28/12, 114 personas, scripts/check-canonical-entity-ids.py). Quien solo comparte el
    nombre con un autor lleva otra identidad y lo dice (disambiguatingDescription)."""
    suyo = autor_de_persona(p, data, autores)
    tocayo = not suyo and p['nombre'] in autores
    if suyo:
        suya, ancla = author_url(suyo), '#person'
    else:
        primeras = cached(data, 'persona_primera_pagina' + ('_tocayos' if tocayo else ''), lambda: {q['nombre']: q['url'] for gente in reversed(
            [*(() if tocayo else oficios(data).values()), *gente_pantalla(data).values()]) for q in gente})
        suya, ancla = primeras.get(p['nombre'], p['url']), '#persona'
    empresa = es_organizacion(suyo or {'nombre': p['nombre']})
    foto = None if empresa else foto_de_persona(p, data, autores)
    return {'@type': 'Organization' if empresa else 'Person', '@id': SITE + suya + ancla, 'name': p['nombre'], 'url': SITE + suya,
            **({} if empresa else {'jobTitle': trabajo}), **({'image': photo_object({'foto': foto})} if foto else {}),
            **({'disambiguatingDescription': 'De las películas y series; no consta que sea quien firma los libros con este nombre.'} if tocayo else {})}


def oficios_con_lista(data):
    """[(oficio, rótulo, página)] de los que tienen a alguien: los de los libros y los de sus películas y series."""
    return [*((k, o['muchos'], o['base']) for k, o in oficios_libro.OFICIOS.items() if oficios(data)[k]),
            *((k, o['muchos'], o['base']) for k, o in oficios_libro.PANTALLA.items() if gente_pantalla(data)[k])]


def oficios_enlaces(data, sin=None):
    """Botones para pasar de un oficio a otro (autores, traductores, ilustradores, voces, reparto, dirección, música)."""
    todos = [('autores', 'Autores', AUTHORS_BASE), *oficios_con_lista(data), ('entrevistas', 'Entrevistas', entrevistas.BASE)]
    return ('<ul class="catalogue-tags catalogue-tags--compact oficios-nav" aria-label="Quién hace los libros y sus películas">' + ''.join(
        '<li><a href="' + base + '"' + (' aria-current="page"' if k == sin else '') + '>' + esc(n) + '</a></li>' for k, n, base in todos) + '</ul>')


def pieza_basada(x, g):
    """«Los juegos del hambre» (2012), basada en el libro de Suzanne Collins."""
    autores = [a for a in g['libros'][0][1]['autores'][:2] if a not in COLLECTIVE_AUTHORS]
    misma = obras_pantalla.plano(g['nombre']) == obras_pantalla.plano(x['titulo'])
    return f'«{x["titulo"]}» ({x["anio"]}), basada en ' + ('el libro' if misma else f'«{g["nombre"]}»' + (',' if autores else '')) + (f' de {_spanish_list(autores)}' if autores else '')


def descripcion_corta(texto):
    """El texto hasta META_LIMIT, por palabras: first_sentence corta «J. R. R. Tolkien» en la primera inicial."""
    return texto if len(texto) <= META_LIMIT else texto[:META_LIMIT - 1].rsplit(' ', 1)[0].rstrip(' ,;:.') + '…'


def persona_intro(p):
    """(presentación, pregunta) de quien actúa, dirige o pone música: la misma en su ficha y en su tarjeta del índice."""
    n, que = len(p['piezas']), extras_amazon.que_son([x for x, _, _ in p['piezas']])
    con_papel = [(x, g, papel) for x, g, papel in p['piezas'] if papel]
    if p['oficio'] == 'actores':
        if con_papel:
            x, g, papel = con_papel[0]
            intro = f'{p["nombre"]} hace de {papel} en {pieza_basada(x, g)}.'
            otros = list(dict.fromkeys((q, y['titulo']) for y, _, q in con_papel if q != papel))[:2]
            if otros:
                intro += ' También es ' + _spanish_list([f'{q} en «{t}»' for q, t in otros]) + '.'
        else:
            intro = f'{p["nombre"]} sale en {pieza_basada(*p["piezas"][0][:2])}.'
        resumen, preg = f'Sale en {n} {que} de libros de este catálogo.', f'¿En qué {que} basadas en libros sale {p["nombre"]}?'
    elif p['oficio'] == 'directores':
        intro = f'{p["nombre"]} dirige {pieza_basada(*p["piezas"][0][:2])}.'
        resumen, preg = f'En total, {n} {que} de libros de este catálogo.', f'¿Qué {que} basadas en libros ha dirigido {p["nombre"]}?'
    else:
        intro = f'{p["nombre"]} pone música a {pieza_basada(*p["piezas"][0][:2])}.'
        resumen, preg = f'En total, {n} {que} de libros de este catálogo.', f'¿A qué {que} basadas en libros ha puesto música {p["nombre"]}?'
    intro += ' ' + resumen
    return intro, preg


def render_persona_pantalla(p, data, template, autores):
    """Página de quien actúa, dirige o pone música: qué hizo en cada película o serie y los libros en que se basan."""
    o, nombre, tag, today = oficios_libro.PANTALLA[p['oficio']], esc(p['nombre']), AUTHOR_TAG, HOY or site_clock.site_today().isoformat()
    canonical, anchor, n = SITE + p['url'], data_anchor(published_books(data)), len(p['piezas'])
    piezas, que = [x for x, _, _ in p['piezas']], extras_amazon.que_son([x for x, _, _ in p['piezas']])
    grupos = list({g['slug']: g for _, g, _ in p['piezas']}.values())
    libros = []
    for g in grupos:  # de cada obra, sus libros más vendidos; con una sola saga, todos sus tomos
        propios = [b for orden, b in g['libros'] if orden == g['libros'][0][0]]
        unicos = list({edition_key(b['titulo']): b for b in reversed(best_selling_works(propios, len(propios)))}.values())[::-1]
        libros += unicos[:OFICIO_TARJETAS if len(grupos) == 1 else 4]
    libros = list({b['id']: b for b in libros}.values())[:OFICIO_TARJETAS]
    con_papel = [(x, g, papel) for x, g, papel in p['piezas'] if papel]
    intro, preg = persona_intro(p)
    ver = next((x for x in piezas if x.get('asin')), None)
    musica = [m for g in grupos for m in g['musica']] if p['oficio'] == 'musicos' else []
    if musica and tag:
        boton = (f'{extras_amazon.AMAZON}/dp/{musica[0]["asin"]}?tag={tag}', 'Escuchar en Amazon Music', 'amazon-music-persona')
    elif ver and tag:
        boton = (f'{extras_amazon.AMAZON}/dp/{ver["asin"]}?tag={tag}', 'Ver en Prime Video', 'prime-video-persona')
    else:
        boton = (url(libros[0]), 'Ver el libro', '')
    fuera = ' target="_blank" rel="sponsored nofollow noopener noreferrer" data-gc="' + boton[2] + '"' if boton[2] else ''
    buy = '<div class="bk-compra" data-barra="' + nombre + '"><a class="catalogue-buy-link" href="' + esc(boton[0]) + '"' + fuera + '>' + boton[1] + ('<span class="sr-only"> (otra pestaña)</span>' if fuera else '') + '</a></div>'
    suyo = autor_de_persona(p, data, autores)
    aparte = f'<p>También escribe: <a href="{author_url(suyo)}">sus libros</a>.</p>' if suyo else ''
    otras = [(oficios_libro.PANTALLA[k]['muchos'].lower(), q['url']) for k, gente in gente_pantalla(data).items() if k != p['oficio'] for q in gente if q['slug'] == p['slug']]
    if otras:
        aparte += '<p>También está en ' + _spanish_list([f'<a href="{u}">{k}</a>' for k, u in otras]) + '.</p>'
    cover = ('<ul class="bk-abanico" aria-label="' + esc('Libros de las películas de ' + p['nombre']) + '">'
             + ''.join('<li><a href="' + url(b) + '">' + image(b, sizes='(max-width: 700px) 16vw, 116px') + '</a></li>' for b in libros[:3]) + '</ul>')
    foto = foto_de_persona(p, data, autores)
    if foto:
        cover = author_photo({'nombre': p['nombre'], 'foto': foto}, False)
    heading = ('<h1>' + nombre + '</h1><div class="bk-firma"><p class="bk-grupo">' + esc(o['uno']) + '</p><p class="catalogue-author-count"><a href="#persona-piezas">'
               + f'{n} {que} de libros</a></p></div>')
    en_paginas = {g['slug']: g['url'] for g in paginas_pantalla(data)}
    obras = [(en_paginas.get(g['slug']) or url(g['libros'][0][1]), g['nombre'],
              _spanish_list([a for a in g['libros'][0][1]['autores'][:2] if a not in COLLECTIVE_AUTHORS]) or 'Varios autores', [b for _, b in g['libros']]) for g in grupos]
    faq = [(preg, _spanish_list([f'«{x["titulo"]}» ({x["anio"]})' for x in sorted(piezas, key=lambda x: x['anio'])[:14]]) + '.')]
    if len(con_papel) > 0:
        faq.append((f'¿Qué personajes interpreta {p["nombre"]}?', _spanish_list(list(dict.fromkeys(f'{q}, en «{x["titulo"]}»' for x, _, q in con_papel))[:8]) + '.'))
    faq.append((f'¿En qué libros se basan las {"películas" if "serie" not in que else que} de {p["nombre"]}?', _spanish_list([
        f'«{g["nombre"]}»' + (f', de {_spanish_list(a)}' if (a := [y for y in g['libros'][0][1]['autores'][:2] if y not in COLLECTIVE_AUTHORS]) else '') for g in grupos[:8]]) + '.'))
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), (o['muchos'], o['base']), (p['nombre'], p['url'])]
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">' + nombre + '</li>'
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs)
            + ficha_cabecera(cover, heading, buy, '<p>' + esc(intro) + '</p>' + aparte)
            + ficha_pestanas([(i, t) for i, t, on in (('persona-piezas', que[:1].upper() + que[1:], True), ('persona-libros', 'Libros', True), ('persona-obras', 'Obras', len(grupos) > 1), ('persona-faq', 'Preguntas', True)) if on])
            + '<section class="bk-caja bk-pantalla" aria-labelledby="persona-piezas"><h2 id="persona-piezas">' + esc(que[:1].upper() + que[1:]) + ' basadas en libros</h2>'
            + extras_amazon.lista_piezas(piezas, tag, today, None, 'prime-video-persona-lista', PANTALLA_VISTA, gente_pantalla_enlaces(data)) + '</section>'
            + ficha_seccion('persona-libros', 'Los libros', card_grid(libros, data, anchor))
            + (fichas_con_portada('persona-obras', 'Obras', 'de obras', obras, 'Otras', ' obras') if len(grupos) > 1 else '')
            + ficha_preguntas('persona-faq', 'Preguntas sobre ' + nombre, ''.join(detail_question(q, '<p>' + esc(r) + '</p>') for q, r in faq))
            + '<p class="catalogue-source">El reparto, la dirección y la música son de Wikidata.</p>' + persona_foto_credito(p, data, autores)
            + '<div class="catalogue-end"><a class="text-action" href="' + o['base'] + '">Ver todos: ' + esc(o['muchos']) + '</a></div></main>')
    basadas = {'películas': 'películas basadas en libros', 'series': 'series basadas en libros'}.get(que, 'películas y series basadas en libros')
    title = title_that_fits([f'{p["nombre"]}: {basadas} y sus personajes', f'{p["nombre"]}: {basadas}', f'{p["nombre"]}: libros y pantalla', p['nombre']] if con_papel
                            else [f'{p["nombre"]}: {"música de " if p["oficio"] == "musicos" else ""}{basadas}', f'{p["nombre"]}: libros y pantalla', p['nombre']])
    propiedad = {'actores': 'actor', 'directores': 'director', 'musicos': 'musicBy'}[p['oficio']]
    persona = persona_jsonld(p, data, autores, o['schema'])
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': title, 'description': intro, 'inLanguage': 'es', 'dateModified': anchor, 'mainEntity': {'@id': persona['@id']}},
        persona,
        *({'@type': 'TVSeries' if x['tipo'] in extras_amazon.SERIES else 'Movie', '@id': canonical + '#' + x['id'], 'name': x['titulo'], 'dateCreated': str(x['anio']),
           'sameAs': 'https://www.wikidata.org/wiki/' + x['id'], 'isBasedOn': {'@type': 'Book', 'name': g['nombre']},
           propiedad: {'@type': 'PerformanceRole', 'actor': {'@id': persona['@id']}, 'characterName': papel} if papel else {'@id': persona['@id']}} for x, g, papel in p['piezas'][:20]),
        _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, title + ' | David Porto Díaz', descripcion_corta(intro), schema, libros[0])
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


def oficio_registry_entries(todos):
    comun = {'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary',
             'audience': ['reader'], 'jobs': ['buscar-lecturas']}
    out = []
    for oficio, gente in todos.items():
        o = {**oficios_libro.OFICIOS, **oficios_libro.PANTALLA}[oficio]
        if gente:
            out.append({'id': 'reading-index-' + oficio, 'url': o['base'], 'label': o['muchos'], 'shortLabel': o['muchos'], **comun, 'sourceFile': o['base'].lstrip('/') + 'index.html'})
            out += [{'id': f'reading-page-{oficio}-{n}', 'url': catalogue_page_url(n, o['base']), 'label': f'{o["muchos"]}: página {n}', 'shortLabel': f'{o["muchos"]} · página {n}',
                     **{k: v for k, v in comun.items() if k not in ('audience', 'jobs')}, 'searchIndex': False, 'sourceFile': catalogue_page_url(n, o['base']).lstrip('/') + 'index.html'}
                    for n in range(2, personas_page_count(gente) + 1)]
        out += [{'id': f'reading-{o["id"]}-{p["slug"]}', 'url': p['url'], 'label': f'{p["nombre"]}: {o["uno"].lower()}', 'shortLabel': p['nombre'], **comun,
                 'sourceFile': p['url'].lstrip('/') + 'index.html'} for p in sorted(gente, key=lambda p: p['slug'])]
    return out


def parecidos_registry_entries(pilot, by_id):
    """Entradas del registro de las páginas del piloto; las que no pasan el umbral, fuera del sitemap y del buscador."""
    return [{'id': 'reading-parecidos-' + by_id[i]['slug'], 'url': parecidos_url(by_id[i]), 'label': 'Libros parecidos a ' + display_title(by_id[i]['titulo']),
             'shortLabel': 'Parecidos a ' + display_title(by_id[i]['titulo']), 'type': 'article', 'territory': 'recomendaciones',
             'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'],
             'jobs': ['buscar-lecturas'], 'sourceFile': parecidos_url(by_id[i]).lstrip('/') + 'index.html',
             **({} if parecidos_indexable(picks) else {'searchIndex': False, 'sitemap': False})}
            for i, picks in sorted(pilot.items(), key=lambda kv: by_id[kv[0]]['slug'])]


def parecidos_redirect(target):
    """Página mínima para una ficha que sale del piloto: noindex y vuelta a su ficha (o al catálogo)."""
    return pagina_de_paso(target, 'Libros parecidos', 'Ver la ficha')


# Páginas por categoría de Amazon (David, 23/12; .ci/seo-categorias-amazon-2026-12-23.md): /recomendaciones/categorias/
# <tipo>/ y /<tipo>/<género>/, con el mismo árbol que los filtros del catálogo (ADR 0012, data/reading-amazon-rutas.json).
# Los filtros van por fragmento (#grande=…&tipo=…), que no se indexa; estas URL sí. config/categorias-amazon-seo.json
# fija los mínimos (libros y autores), las categorías sin intención de lista y los títulos. Las páginas de
# género propias (/generos/…) se retiraron el 24/12: config/generos-retirados.json dice a qué categoría va cada una.
CATEGORIES_BASE = '/recomendaciones/categorias/'
CATEGORIES_CONFIG_PATH = ROOT / 'config' / 'categorias-amazon-seo.json'
CATEGORY_RECENT = 12
CATEGORY_UPCOMING = 12
CATEGORY_LIST = 24
CATEGORY_CHILDREN = 12
CATEGORY_RELATED = 8


@functools.cache
def category_config():
    raw = json.loads(CATEGORIES_CONFIG_PATH.read_text(encoding='utf-8'))
    require(raw.get('schema_version') == 1 and isinstance(raw.get('minimo_libros'), int) and raw['minimo_libros'] >= 10
            and isinstance(raw.get('minimo_autores'), int) and raw['minimo_autores'] >= 1
            and all(isinstance(raw.get(k), list) for k in ('excluir',))
            and all(isinstance(raw.get(k), dict) for k in ('titulos', 'prefijos')), 'Contrato de categorías de Amazon inválido')
    return raw


def category_url(tipo, genero=None):
    return CATEGORIES_BASE + tipo + '/' + (genero + '/' if genero else '')


def _lower_first(name):
    return name[:1].lower() + name[1:] if name[:2] != name[:2].upper() else name


def amazon_categories(data, books):
    return cached(data, 'amazon_categories', lambda: build_amazon_categories(data, books))


def build_amazon_categories(data, books):
    """Árbol de categorías con sus libros publicados: [{slug, nombre, libros, page, link, generos: [...]}], los tipos en
    el orden fijo del árbol y los géneros por tamaño. Cada nodo dice si tiene página (page), y adónde enlaza (link):
    su página o, si no llega a los mínimos, el catálogo filtrado."""
    routes = amazon_routes()
    if not routes:
        return []
    cfg = category_config()
    names = {k: dict(routes['names'][k]) for k in ('grande', 'tipo', 'gen')}
    by_type, by_genre, by_sub = {}, {}, {}
    for b in books:
        for i in book_routes(b):
            v = routes['values'][i]
            for g in v['grande']:
                by_type.setdefault(g, {})[b['id']] = b
                for t in v['tipo']:
                    by_genre.setdefault((g, t), {})[b['id']] = b
                    for s in v['gen']:
                        by_sub.setdefault((g, t), {}).setdefault(s, set()).add(b['id'])
    excluded = set(cfg['excluir'])

    def authors_of(selected):
        return {a for b in selected for a in b['autores'] if a not in COLLECTIVE_AUTHORS}

    def node(key, name, selected, fragment):
        page = (key not in excluded and len(selected) >= cfg['minimo_libros']
                and len(authors_of(selected)) >= cfg['minimo_autores'])
        link = category_url(*key.split('/')) if page else '/recomendaciones/#' + fragment
        return {'key': key, 'nombre': name, 'libros': _newest_first(list(selected)), 'page': page, 'link': link}

    tree = []
    for g, gname in routes['names']['grande']:
        if g not in by_type:
            continue
        item = node(g, gname, by_type[g].values(), 'grande=' + g)
        item.update(slug=g, tipo=g, title=cfg['titulos'].get(g) or 'Libros de ' + _lower_first(gname))
        genres = []
        for (gg, t), selected in by_genre.items():
            if gg != g or t not in names['tipo']:
                continue
            key = g + '/' + t
            child = node(key, names['tipo'][t], selected.values(), 'grande=' + g + '&tipo=' + t)
            prefix = cfg['prefijos'].get(g, 'Libros de')
            child.update(slug=t, tipo=g, parent=item, title=cfg['titulos'].get(key) or prefix + ' ' + _lower_first(names['tipo'][t]),
                         subs=sorted(((s, names['gen'][s], len(ids), [selected[i] for i in sorted(ids)]) for s, ids in by_sub.get((g, t), {}).items() if s in names['gen']),
                                     key=lambda x: (-x[2], x[1].casefold(), x[0])))
            genres.append(child)
        item['generos'] = sorted(genres, key=lambda c: (-len(c['libros']), c['nombre'].casefold(), c['slug']))
        tree.append(item)
    # Dos tipos con un género del mismo nombre («Europea» en Poesía y en Teatro, carga del 26/12) daban el mismo título.
    repeated = Counter(g['title'] for t in tree for g in t['generos'])
    for t in tree:
        for g in t['generos']:
            if repeated[g['title']] > 1:
                g['title'] += ' (' + t['nombre'] + ')'
    return tree


def category_pages(data, books):
    """Nodos con página propia (tipos y géneros), en orden del árbol."""
    out = []
    for t in amazon_categories(data, books):
        out += ([t] if t['page'] else []) + [g for g in t['generos'] if g['page']]
    return out


def _category_title(heading):
    for tail in (': novedades y próximos | David Porto Díaz', ': novedades y próximos', ' | David Porto Díaz', ''):
        if len(heading + tail) <= 75:
            return heading + tail
    return heading


def render_category(c, data, books, template, active_authors=()):
    """Página de una categoría: intro con cifras del catálogo, subcategorías, novedades, próximos, lo más reciente,
    autores, preguntas frecuentes (sin FAQPage) y categorías hermanas. El ItemList es la lista del HTML, en su orden."""
    anchor = data_anchor(books)
    selected = c['libros']
    canonical = SITE + c['link']
    heading = c['title']
    count = len(selected)
    upcoming = sorted((b for b in selected if b.get('fecha_publicacion', '') > anchor), key=lambda b: (b['fecha_publicacion'], b['titulo'].casefold(), b['id']))
    released = [b for b in selected if is_released(b, anchor)]
    recent = [b for b in released if badge(b, anchor) == 'novedad']
    shown_recent = recent[:CATEGORY_RECENT]
    shown_upcoming = upcoming[:CATEGORY_UPCOMING]
    seen = {b['id'] for b in shown_recent + shown_upcoming}
    latest = [b for b in released if b['id'] not in seen][:CATEGORY_LIST]
    profiles = {a['nombre']: a for a in active_authors}
    by_author = Counter(a for b in selected for a in b['autores'] if a not in COLLECTIVE_AUTHORS)
    top_authors = sorted(by_author.items(), key=lambda kv: (-kv[1], kv[0].casefold(), kv[0]))[:10]
    publishers = {b['editorial'] for b in selected if sello_real(b)}
    parent = c.get('parent')
    path = (parent['nombre'] + ' > ' + c['nombre']) if parent else c['nombre']

    def author_link(n):
        return '<a href="' + author_url(profiles[n]) + '">' + esc(n) + '</a>' if n in profiles else esc(n)

    # Intro corta solo con datos (GPT High 23/12): cuántos, de cuántos autores y sellos, qué ha salido y qué viene.
    facts = [miles(count) + (' libro' if count == 1 else ' libros') + ' de la categoría «' + path + '» de Amazon en el catálogo, de '
             + miles(len(by_author)) + (' autor' if len(by_author) == 1 else ' autores') + ' y ' + miles(len(publishers)) + (' editorial.' if len(publishers) == 1 else ' editoriales.')]
    news = []
    if recent:
        news.append(str(len(recent)) + (' se ha publicado' if len(recent) == 1 else ' se han publicado') + ' en los últimos ' + str(NOVELTY_DAYS) + ' días')
    if upcoming:
        news.append(str(len(upcoming)) + (' tiene' if len(upcoming) == 1 else ' tienen') + ' fecha de salida próxima')
    if news:
        facts.append(' y '.join(news) + '.')
    summary = ' '.join(facts)
    intro_html = '<p>' + esc(summary) + (' Con más libros: ' + _spanish_list([author_link(n) + ' (' + str(k) + ')' for n, k in top_authors[:3]]) + '.' if top_authors else '') + '</p>'

    def section(key, title, label, which, items, more=''):
        return carousel('category-' + key, title, label, which, [(b, publication_date_label(b)) for b in items], full=True, more=more) if items else ''

    # Con «Incluir próximamente»: la cifra del enlace cuenta también lo que aún no ha salido (789, no 722).
    whole = '&estado=todos'
    de_nodo = lambda g: (g['link'], g['title'], len(g['libros']), mas_vendidos_de(g['key'], g['libros']))  # noqa: E731
    if parent:
        fragment = 'grande=' + c['tipo'] + '&tipo=' + c['slug']
        children = [('/recomendaciones/#' + fragment + '&gen=' + s + whole, n, k, mas_vendidos_de(c['key'] + '/' + s, suyos)) for s, n, k, suyos in c['subs'][:CATEGORY_CHILDREN]]
        children_title = 'Subgéneros'
        siblings = [g for g in parent['generos'] if g is not c and g['page']]
        related = [de_nodo(g) for g in ([parent] if parent['page'] else []) + siblings][:CATEGORY_RELATED]
    else:
        fragment = 'grande=' + c['tipo']
        children = [de_nodo(g)
                    for g in c['generos'] if g['key'] not in category_config()['excluir']][:CATEGORY_CHILDREN]
        children_title = 'Géneros'
        related = [de_nodo(t) for t in amazon_categories(data, books)
                   if t is not c and t['page']][:CATEGORY_RELATED]
    cuantos = lambda filas: tarjetas_enlace([(href, text, miles(k) + (' libro' if k == 1 else ' libros'), libros) for href, text, k, libros in filas])  # noqa: E731
    children_html = ficha_seccion('category-children', children_title + ' de ' + esc(_lower_first(heading)), cuantos(children), 'bk-caja') if children else ''
    suyos = {}
    for b in c['libros'] if top_authors else ():
        for a in b['autores']:
            suyos.setdefault(a, []).append(b)
    authors_html = fichas_con_portada('category-authors', 'Autores con más libros', 'de autores', [
        (author_url(profiles[n]) if n in profiles else None, n, miles(k) + (' libro' if k == 1 else ' libros'), best_selling_works(suyos.get(n, ()), 3)) for n, k in top_authors], unidad=' autores') if top_authors else ''
    label = _lower_first(heading)
    faq = []
    if upcoming:
        faq.append(('¿Qué libros salen próximamente en ' + label + '?', 'Los próximos, por fecha: ' + '; '.join('«' + display_title(b['titulo']) + '», de ' + ', '.join(b['autores']) + ' (' + publication_date_label(b) + ')' for b in upcoming[:3]) + '.'))
    if released:
        faq.append(('¿Cuáles son las últimas novedades en ' + label + '?', 'Las más recientes: ' + '; '.join('«' + display_title(b['titulo']) + '», de ' + ', '.join(b['autores']) + ' (' + publication_date_label(b) + ')' for b in released[:3]) + '.'))
    if top_authors:
        faq.append(('¿Qué autores tienen más libros en ' + label + '?', ', '.join(n + ' (' + str(k) + ')' for n, k in top_authors[:5]) + '.'))
    faq_html = ficha_preguntas('category-faq', 'Preguntas', ''.join(detail_question(q, '<p>' + esc(a) + '</p>') for q, a in faq))
    related_html = ficha_seccion('category-related', 'Categorías relacionadas', cuantos(related), 'bk-caja') if related else ''
    all_link = '/recomendaciones/#' + esc(fragment + whole)
    all_html = '<p class="bk-ver-todo"><a href="' + all_link + '">Ver los ' + miles(count) + ' libros con filtros</a></p>'
    tabs = ficha_pestanas([('category-' + key, text) for key, text, on in (('recent', 'Novedades', shown_recent), ('upcoming', 'Próximos', shown_upcoming), ('latest', 'Más libros', latest),
                                                                         ('children', children_title, children), ('authors', 'Autores', top_authors), ('faq', 'Preguntas', faq)) if on])
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Categorías', CATEGORIES_BASE)]
    if parent:
        trail.append((parent['nombre'], parent['link']))
    trail.append((c['nombre'], c['link']))
    main = ficha_portada(trail, esc(heading), tabs
                         + section('recent', 'Novedades', 'Novedades de ' + label, 'nuevos', shown_recent)
                         + section('upcoming', 'Próximos lanzamientos', 'Próximos lanzamientos de ' + label, 'próximos', shown_upcoming)
                         + section('latest', 'Más libros recientes', 'Más libros de ' + label, 'recientes', latest)
                         + children_html + authors_html + faq_html + related_html
                         + '<div class="catalogue-end"><a class="text-action" href="' + CATEGORIES_BASE + '">Todas las categorías</a> · <a class="text-action" href="' + all_link + '">Explorar con filtros</a></div>', intro_html + all_html)
    listed = shown_recent + shown_upcoming + latest
    item_list = {'@type': 'ItemList', '@id': canonical + '#lista', 'name': heading, 'numberOfItems': len(listed),
                 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': SITE + url(b), 'name': display_title(b['titulo'])} for i, b in enumerate(listed)]}
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': heading, 'description': summary, 'inLanguage': 'es',
         'about': {'@type': 'Thing', 'name': c['nombre']}, 'dateModified': genre_modified(selected, anchor),
         'mainEntity': {'@id': canonical + '#lista'}, 'isPartOf': {'@id': SITE + (parent['link'] if parent and parent['page'] else CATEGORIES_BASE)}},
        item_list, _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, _category_title(heading), summary, schema, (listed or selected)[0])
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


def render_categories_index(data, books, template):
    """Índice /recomendaciones/categorias/: cada tipo de libro con sus géneros que tienen página."""
    canonical = SITE + CATEGORIES_BASE
    tree = amazon_categories(data, books)
    pages = category_pages(data, books)
    blocks, sueltas = '', []

    def tarjetas(nodos):
        return tarjetas_enlace([(g['link'], g['title'], miles(len(g['libros'])) + ' libros', mas_vendidos_de(g['key'], g['libros'])) for g in nodos])

    for t in tree:
        items = [g for g in t['generos'] if g['page']]
        if not (t['page'] or items):
            continue
        if not items:  # sin géneros propios no llena un bloque: va con los demás en «Más categorías»
            sueltas.append(t)
            continue
        head = '<a href="' + t['link'] + '">' + esc(t['nombre']) + '</a>' if t['page'] else esc(t['nombre'])
        blocks += ficha_seccion('cat-' + t['slug'], head + ' <small>' + miles(len(t['libros'])) + ' libros</small>', tarjetas(items), 'bk-caja')
    if sueltas:
        blocks += ficha_seccion('cat-mas', 'Más categorías', tarjetas(sueltas), 'bk-caja')
    summary = (miles(len(pages)) + ' categorías de libros del árbol de Amazon con página propia, de ' + miles(len(tree))
               + ' tipos de libro: novedades, próximos lanzamientos y autores con más libros de cada una.')
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Categorías', CATEGORIES_BASE)]
    main = ficha_portada(trail, 'Libros por categoría', busca_en_lista('Busca una categoría') + blocks
                         + '<div class="catalogue-end"><a class="text-action" href="' + WEEK_URL + '">Libros que salen esta semana</a> · <a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div>', '<p>' + esc(summary) + '</p>')
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': 'Libros por categoría', 'description': summary, 'inLanguage': 'es',
         'dateModified': genre_modified(books, data_anchor(books)), 'hasPart': [{'@id': SITE + c['link']} for c in pages]},
        _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, 'Libros por categoría: novedades y próximos | David Porto Díaz', summary, schema)
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


def category_registry_entries(pages):
    """Entradas del registro (el sitemap rastrea el HTML): solo las categorías con página propia y su índice."""
    entries = [{'id': 'reading-category-' + c['key'].replace('/', '-'), 'url': c['link'], 'label': c['title'], 'shortLabel': c['nombre'],
                'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub',
                'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': c['link'].lstrip('/') + 'index.html'} for c in pages]
    if pages:
        entries.append({'id': 'reading-index-categorias', 'url': CATEGORIES_BASE, 'label': 'Libros por categoría', 'shortLabel': 'Categorías', 'type': 'article',
                        'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary',
                        'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': CATEGORIES_BASE.lstrip('/') + 'index.html'})
    return entries


def category_redirect():
    """Página mínima para una categoría que ya no llega a los mínimos: noindex y vuelta al catálogo."""
    return pagina_de_paso('/recomendaciones/', 'Categoría sin página propia', 'Ver el catálogo')


WEEK_URL = '/recomendaciones/novedades-de-la-semana/'
WEEK_DAY_LIMIT = 12  # portadas por día; el resto, enlace al catálogo filtrado (una semana trae cientos de libros)
WEEK_AHEAD = 8
WEEK_GENRES = 8  # dos filas de cuatro tarjetas, como las próximas semanas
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


WEEK_POR_FIRMA = 2  # libros seguidos del mismo autor o sello antes de dar paso a los demás


def con_variedad(books, limite=WEEK_POR_FIRMA):
    """El mismo orden, con los que pasan de `limite` por autor o por editorial detrás de todos los demás. El 25/12/2026
    una serie de autoedición de título casi igual («Curso Completo de Maestría…») llenaba las 12 portadas del lunes."""
    cuenta, delante, detras = Counter(), [], []
    for b in books:
        firmas = {('autor', n) for n in b['autores'] if n not in COLLECTIVE_AUTHORS} | {('sello', sello_real(b) or b['id'])}
        if any(cuenta[f] >= limite for f in firmas):
            detras.append(b)
        else:
            delante.append(b)
            cuenta.update(firmas)
    return delante + detras


def render_week_page(books, data, template):
    """Libros que salen esta semana (lunes a domingo del día de referencia), por día, y lo que viene las siguientes.
    Solo cuenta el día exacto de salida: un libro con solo mes o año no se coloca en ningún día."""
    anchor = data_anchor(books)
    if not anchor:
        return None
    today = date.fromisoformat(anchor)
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    canonical = SITE + WEEK_URL
    pages = category_links(data, books) if amazon_routes() else {}
    # Solo ediciones de España: la página lo dice en el título, y el catálogo tiene también las de otros países.
    dated = sorted((b for b in books if b.get('fecha_publicacion') and en_espana(b)), key=lambda b: (b['fecha_publicacion'], b['titulo'].casefold(), b['id']))

    def between(first, last):
        return [b for b in dated if first.isoformat() <= b['fecha_publicacion'] <= last.isoformat()]

    def top_genres(selected, limit):
        """Géneros de Amazon con más libros, sin los cajones que no dicen de qué trata el libro."""
        found = [c for b in selected for c in amazon_genres(b) if c['id'] not in VAGUE_GENRES]
        by_id, counts = {c['id']: c for c in found}, Counter(c['id'] for c in found)
        return [(by_id[i], n) for i, n in sorted(counts.items(), key=lambda kv: (-kv[1], by_id[kv[0]]['nombre'].casefold()))[:limit]]

    # Dentro de cada día, primero lo que más se busca: autores con más libros en el catálogo, con sinopsis y con
    # precio comprobado. Por título salían antes reediciones menores y la portada del día no decía nada.
    per_author = {}
    for b in books:
        for name in b['autores']:
            if name not in COLLECTIVE_AUTHORS:
                per_author[name] = per_author.get(name, 0) + 1

    def weight(b):
        known = max((per_author.get(n, 0) for n in b['autores']), default=0)
        return -(min(known, 20) + (5 if has_real_synopsis(b) else 0) + (3 if amazon_prices(b) else 0))

    week = between(monday, sunday)
    publishers = {b['editorial'] for b in week if sello_real(b)}
    label = week_range_label(monday)
    if week:
        summary = (str(len(week)) + (' libro sale' if len(week) == 1 else ' libros salen') + ' en España esta semana, del ' + label
                   + (', de ' + str(len(publishers)) + (' editorial' if len(publishers) == 1 else ' editoriales') if publishers else '')
                   + ': por día de salida, con editorial y edición de cada uno.')
    else:
        summary = 'Esta semana, del ' + label + ', no hay libros con día de salida en el catálogo. Debajo, lo que llega las próximas semanas.'
    shown, tabs = [], []
    days = ''
    for offset in range(7):
        day = monday + timedelta(days=offset)
        selected = between(day, day)
        if not selected:
            continue
        visible = con_variedad(sorted(selected, key=lambda b: (weight(b), b['titulo'].casefold(), b['id'])))[:WEEK_DAY_LIMIT]
        shown += visible
        name = DAYS_ES[offset].capitalize() + ' ' + str(day.day) + ' de ' + MONTHS_ES[day.month]
        state = 'hoy' if day == today else ('ya a la venta' if day < today else 'próximamente')
        more = ('<p class="bk-ver-todo"><a href="' + esc(catalogue_range_url(day, day)) + '">Ver todos los libros del ' + esc(DAYS_ES[offset]) + ', también de otros países</a></p>') if len(selected) > len(visible) else ''
        days += carousel('week-' + day.isoformat(), name + ' · ' + str(len(selected)) + (' libro' if len(selected) == 1 else ' libros'), 'Libros del ' + DAYS_ES[offset], 'del ' + DAYS_ES[offset],
                         [(b, state.capitalize()) for b in visible], full=True, more=more)
        tabs.append(('week-' + day.isoformat(), DAYS_ES[offset].capitalize() + ' ' + str(day.day)))
    genres = top_genres(week, WEEK_GENRES)

    def los_de(ruta):
        return best_selling_works([b for b in week if any(c['ruta'] == ruta for c in amazon_genres(b))], FICHA_CANDIDATAS)

    context = ''
    if genres:
        context = ficha_seccion('week-genres', 'Géneros de la semana', tarjetas_enlace([(pages.get(c['ruta'], c['href']), c['nombre'], str(n) + (' libro' if n == 1 else ' libros'), los_de(c['ruta'])) for c, n in genres])
                                + '<p class="bk-ver-todo"><a href="' + esc(catalogue_range_url(monday, sunday)) + '">Ver con filtros todos los libros de la semana, también de otros países</a></p>', 'bk-caja')
    ahead, ahead_facts = [], []
    for k in range(1, WEEK_AHEAD + 1):
        first = monday + timedelta(days=7 * k)
        selected = between(first, first + timedelta(days=6))
        if not selected:
            continue
        lead = top_genres(selected, 3)
        ahead.append((catalogue_range_url(first, first + timedelta(days=6)), 'Semana del ' + week_range_label(first),
                      str(len(selected)) + (' libro' if len(selected) == 1 else ' libros') + (': ' + ', '.join(c['nombre'] + ' ' + str(n) for c, n in lead) if lead else ''),
                      best_selling_works(selected, FICHA_PORTADAS)))
        ahead_facts.append('del ' + week_range_label(first) + ', ' + str(len(selected)) + (' libro' if len(selected) == 1 else ' libros'))
    upcoming_html = ficha_seccion('week-ahead', 'Las próximas semanas', tarjetas_enlace(ahead)
                                  + '<p class="bk-ver-todo"><a href="/' + ICS_PATH + '">Añadir los próximos lanzamientos a tu calendario</a> · <a href="/' + NEWS_FEED_PATH + '">Novedades por RSS</a></p>', 'bk-caja') if ahead else ''
    faq = [('¿Qué libros salen esta semana en España?',
            ('Del ' + label + ' salen ' + str(len(week)) + ' libros del catálogo; por ejemplo: ' + '; '.join('«' + display_title(b['titulo']) + '», de ' + ', '.join(b['autores']) + ' (' + publication_date_label(b) + ')' for b in sorted(week, key=lambda b: (weight(b), b['fecha_publicacion'], b['titulo'].casefold(), b['id']))[:3]) + '.') if week
            else 'Del ' + label + ' no hay libros con día de salida en el catálogo.')]
    if genres:
        faq.append(('¿Qué géneros tienen más novedades esta semana?', ', '.join(c['nombre'] + ' (' + str(n) + ')' for c, n in genres[:5]) + '.'))
    if ahead_facts:
        faq.append(('¿Qué libros salen las próximas semanas?', 'Semana ' + '; semana '.join(ahead_facts[:3]) + '. Puedes suscribirte al calendario de próximos lanzamientos.'))
    faq_html = ficha_preguntas('week-faq', 'Preguntas', ''.join(detail_question(q, '<p>' + esc(a) + '</p>') for q, a in faq))
    tabs += [(i, t) for i, t, on in (('week-genres', 'Géneros', genres), ('week-ahead', 'Próximas semanas', ahead), ('week-faq', 'Preguntas', True)) if on]
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Novedades de la semana', WEEK_URL)]
    main = ficha_portada(trail, 'Libros que salen esta semana en España (' + esc(label) + ')', ficha_pestanas(tabs) + days + context + upcoming_html + launch_links(launch_slugs(data, books)) + faq_html
                         + '<div class="catalogue-end"><a class="text-action" href="' + CATEGORIES_BASE + '">Libros por categoría</a> · <a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div>', '<p>' + esc(summary) + '</p>')
    item_list = {'@type': 'ItemList', '@id': canonical + '#lista', 'name': 'Libros que salen del ' + label, 'numberOfItems': len(shown),
                 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': SITE + url(b), 'name': display_title(b['titulo'])} for i, b in enumerate(shown)]}
    modified = max([monday.isoformat()] + ([genre_modified(week, anchor)] if week else []))
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': 'Libros que salen esta semana en España', 'description': summary,
         'inLanguage': 'es', 'dateModified': min(modified, anchor), 'temporalCoverage': monday.isoformat() + '/' + sunday.isoformat(), 'mainEntity': {'@id': canonical + '#lista'}},
        item_list,
        _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, 'Libros que salen esta semana en España | David Porto Díaz', summary, schema, (shown or dated or books)[0])
    feed = '<link rel="alternate" type="application/rss+xml" title="Novedades de libros" href="/' + NEWS_FEED_PATH + '">'
    return page.replace('</head>', feed + '\n' + FICHA_CSS + PERFIL_CSS + '</head>', 1)


# Próximos lanzamientos de un género, por semanas (David, 27/12: la de misterio, aprobada; las demás, con el mismo diseño). Una página fija que se renueva sola, no una por
# mes que caduca: en Google se busca «próximos lanzamientos novela histórica» (posición 7 sin página propia).
LAUNCHES_BASE = '/recomendaciones/proximos-lanzamientos/'
LAUNCH_GENRES = {slug: {'ruta': ruta, 'nombre': nombre, **resto} for slug, ruta, nombre, resto in (
    ('misterio-y-thriller', ('novela', 'misterio-y-thriller'), 'misterio y thriller', {}),
    ('novela-romantica', ('novela', 'romantica-y-erotica'), 'novela romántica', {}),
    ('fantasia', ('novela', 'fantasia'), 'fantasía', {}),
    ('novela-historica', ('novela', 'historica'), 'novela histórica', {'semanas': 20, 'minimo': 6}),  # salen menos, y es la que ya se busca
    ('novela-contemporanea', ('novela', 'contemporanea-y-literaria'), 'novela contemporánea y literaria', {}),
    ('comic-y-manga', ('comic-y-manga', None), 'cómic y manga', {}),
    ('infantil-y-juvenil', ('infantil-y-juvenil', None), 'literatura infantil y juvenil', {}),
    ('historia', ('historia-y-ensayo', 'historia'), 'historia', {}),
    ('biografias-y-memorias', ('historia-y-ensayo', 'biografias-y-memorias'), 'biografías y memorias', {}),
    ('autoayuda', ('salud-y-crecimiento', 'desarrollo-personal-y-autoayuda'), 'desarrollo personal y autoayuda', {}),
)}
LAUNCH_WEEKS = 10
LAUNCH_ROW = 12  # portadas por semana; las demás, con el enlace al catálogo filtrado
LAUNCH_REISSUE = re.compile(r'edici[oó]n (?:limitada|especial|coleccionista|conmemorativa|aniversario)|colecci[oó]n especial|campaña|bolsillo|estuche', re.I)
LAUNCH_MIN = 12  # con menos libros con día de salida no es una página, es un hueco


def launch_books(data, books, genre, anchor):
    """(nuevos, sagas que siguen, reediciones) del género con día de salida por delante. Reedición: la misma obra o entrega ya
    estaba en la calle, lo dice el título, ya tiene opiniones o su autor murió; un título repetido entre los que vienen (tapa dura y bolsillo) sale una vez."""
    limite = (date.fromisoformat(anchor) + timedelta(days=7 * genre.get('semanas', LAUNCH_WEEKS))).isoformat()
    obra = obra_de_edicion
    fuera = {obra(b) for b in books if (b.get('fecha_publicacion') or '9') <= anchor}
    nuevos, sagas, reediciones, vistos = [], [], [], set()
    for b in sorted(books, key=lambda b: (b.get('fecha_publicacion') or '', b['titulo'].casefold(), b['id'])):
        fecha = b.get('fecha_publicacion') or ''
        if not (len(fecha) == 10 and anchor < fecha <= limite) or not en_espana(b) or genre['ruta'] not in {c['ruta'] for c in amazon_genres(b)} or obra(b) in vistos:
            continue
        vistos.add(obra(b))
        saga = saga_of(data, b)
        if (es_reedicion(b, fuera)
                or saga and any(x['fecha_publicacion'] <= anchor for x in saga[1][saga[2]][1] if x.get('fecha_publicacion'))):
            reediciones.append(b)
        elif saga and saga[1][saga[2]][0] and saga[2]:
            sagas.append((b, f'Libro {saga[1][saga[2]][0]} de «{saga[0]}»'))
        else:
            nuevos.append(b)
    return nuevos, sagas, reediciones


def launch_slugs(data, books):
    """Los géneros que hoy tienen página de próximos lanzamientos."""
    def vivos():
        anchor = data_anchor(books)
        return [slug for slug, genre in LAUNCH_GENRES.items() if anchor and sum(map(len, launch_books(data, books, genre, anchor)[:2])) >= genre.get('minimo', LAUNCH_MIN)]
    return una_vez('lanzamientos', (books, data), vivos)


def launch_links(slugs, sin=None):
    """Enlaces a los próximos lanzamientos de cada género; '' si no hay ninguno."""
    filas = ''.join(f'<li><a href="{LAUNCHES_BASE}{x}/">{esc(LAUNCH_GENRES[x]["nombre"][:1].upper() + LAUNCH_GENRES[x]["nombre"][1:])}</a></li>' for x in slugs if x != sin)
    return ('<section aria-labelledby="lanzamientos-generos"><h2 id="lanzamientos-generos">Próximos lanzamientos ' + ('de otros géneros' if sin else 'por género')
            + '</h2><ul class="catalogue-tags catalogue-tags--compact">' + filas + '</ul></section>') if filas else ''


def render_launches(slug, books, data, template):
    """Calendario de lo que viene de un género: sagas que siguen, novedades por semana y reediciones aparte. None si hay poco."""
    genre, anchor = LAUNCH_GENRES[slug], data_anchor(books)
    if not anchor:
        return None
    nuevos, sagas, reediciones = launch_books(data, books, genre, anchor)
    todos = sorted([*nuevos, *(b for b, _ in sagas)], key=lambda b: (b['fecha_publicacion'], b['titulo'].casefold()))
    if len(todos) < genre.get('minimo', LAUNCH_MIN):
        return None
    canonical, nombre, today = SITE + LAUNCHES_BASE + slug + '/', genre['nombre'], date.fromisoformat(anchor)
    dia = lambda b: _on_date(life_date_label(b['fecha_publicacion'])).removeprefix('el ')  # noqa: E731
    conocidos = Counter(a for b in books for a in b['autores'] if a not in COLLECTIVE_AUTHORS)
    peso = lambda b: (-min(max((conocidos[a] for a in b['autores']), default=0), 20), not has_real_synopsis(b), b['titulo'].casefold())  # noqa: E731
    semanas, grupos, lunes = '', [], today - timedelta(days=today.weekday())
    for k in range(genre.get('semanas', LAUNCH_WEEKS) + 1):
        first = lunes + timedelta(days=7 * k)
        suyos = [b for b in nuevos if first.isoformat() <= b['fecha_publicacion'] <= (first + timedelta(days=6)).isoformat()]
        if suyos:
            visibles = sorted(con_variedad(sorted(suyos, key=peso))[:LAUNCH_ROW], key=lambda b: (b['fecha_publicacion'], peso(b)))
            resto = len(suyos) - len(visibles)
            semanas += carousel('semana-' + first.isoformat(), 'Semana del ' + week_range_label(first), 'Libros de la semana', 'de la semana', [(b, 'Sale el ' + dia(b)) for b in visibles], full=True,
                                more=f'<p class="bk-ver-todo"><a href="{esc(catalogue_range_url(first, first + timedelta(days=6)))}">Ver todos los libros de esa semana</a></p>' if resto else '')
            grupos.append(first)
    filas_saga = carousel('lanzamientos-sagas', 'Sagas que continúan', 'Libros de sagas que continúan', 'de sagas', [(b, f'{why}, {dia(b)}') for b, why in sagas], full=True) if sagas else ''
    filas_re = carousel('lanzamientos-reediciones', 'Vuelven a las librerías', 'Reediciones', 'reeditados', [(b, 'Nueva edición, ' + dia(b)) for b in sorted(reediciones, key=peso)[:LAUNCH_ROW]], full=True) if reediciones else ''
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), (f'Próximos lanzamientos de {nombre}', LAUNCHES_BASE + slug + '/')]
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">' + esc(trail[-1][0]) + '</li>'
    hasta = date.fromisoformat(todos[-1]['fecha_publicacion'])
    destacados = ([b for b, _ in sagas] + sorted(nuevos, key=peso))[:3]
    summary = (f'{len(todos)} libros de {nombre} que salen en España hasta {MONTHS_ES[hasta.month]} de {hasta.year}, por semanas: '
               + _spanish_list([f'«{display_title(b["titulo"])}»' for b in destacados[:2]]) + ' y más.')
    faq = [(f'¿Qué libros de {nombre} salen próximamente?', '; '.join(f'«{display_title(b["titulo"])}», de {_spanish_list(b["autores"][:2])} ({dia(b)})' for b in sorted(destacados, key=lambda b: b['fecha_publicacion'])) + '.')]
    if sagas:
        faq.append((f'¿Qué sagas de {nombre} continúan?', '; '.join(f'«{display_title(b["titulo"])}» ({why[:1].lower() + why[1:]}, {dia(b)})' for b, why in sagas[:4]) + '.'))
    meses = sorted({b['fecha_publicacion'][:7] for b in todos})
    cuenta = Counter(b['fecha_publicacion'][:7] for b in todos)
    por_mes = _spanish_list([f'{cuenta[m]} en {MONTHS_ES[int(m[5:])]} de {m[:4]}' for m in meses])
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs)
            + f'<header class="bk-continuacion"><h1>Próximos lanzamientos de {esc(nombre)}</h1><p>{len(todos)} libros con fecha de salida en España: {esc(por_mes)}. Se actualiza cada día.</p></header>'
            + ficha_pestanas([(i, x) for i, x, on in (('lanzamientos-sagas', 'Sagas que siguen', sagas), ('semana-' + grupos[0].isoformat() if grupos else '', 'Por semanas', grupos),
                                                      ('lanzamientos-reediciones', 'Reediciones', reediciones), ('lanzamientos-faq', 'Preguntas', True)) if on])
            + filas_saga + semanas + filas_re
            + ficha_preguntas('lanzamientos-faq', 'Preguntas', ''.join(detail_question(q, '<p>' + esc(r) + '</p>') for q, r in faq))
            + launch_links(launch_slugs(data, books), sin=slug)
            + f'<div class="catalogue-end"><a class="text-action" href="{WEEK_URL}">Libros que salen esta semana</a> · <a class="text-action" href="/{ICS_PATH}">Añadir los lanzamientos a tu calendario</a></div></main>')
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': trail[-1][0], 'description': summary, 'inLanguage': 'es', 'dateModified': anchor,
         'temporalCoverage': anchor + '/' + todos[-1]['fecha_publicacion'], 'mainEntity': {'@id': canonical + '#lista'}},
        {'@type': 'ItemList', '@id': canonical + '#lista', 'numberOfItems': len(todos), 'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'url': SITE + url(b), 'name': display_title(b['titulo'])} for i, b in enumerate(todos[:50])]}, _breadcrumb_schema(trail)]}
    title = title_that_fits([f'Próximos lanzamientos de {nombre} ({today.year}-{hasta.year})' if hasta.year != today.year else f'Próximos lanzamientos de {nombre} {hasta.year}', trail[-1][0]])
    page = render_detail_page(template, main, canonical, title + ' | David Porto Díaz', summary, schema, destacados[0])
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


def render_launches_hub(slugs, books, data, template):
    """Portada de los próximos lanzamientos: lo que sale de cada género, con el enlace a su calendario completo."""
    anchor, canonical, total = data_anchor(books), SITE + LAUNCHES_BASE, {}
    dia = lambda b: _on_date(life_date_label(b['fecha_publicacion'])).removeprefix('el ')  # noqa: E731
    filas = ''
    for slug in slugs:
        genre = LAUNCH_GENRES[slug]
        nuevos, sagas, _ = launch_books(data, books, genre, anchor)
        suyos = {b['id']: b for b in [*(b for b, _ in sagas), *nuevos]}
        total.update(suyos)
        porque = {b['id']: why for b, why in sagas}
        vistos = sorted(con_variedad([*(b for b, _ in sagas[:4]), *sorted(nuevos, key=lambda b: (not has_real_synopsis(b), b['fecha_publicacion']))])[:LAUNCH_ROW], key=lambda b: b['fecha_publicacion'])
        nombre = genre['nombre'][:1].upper() + genre['nombre'][1:]
        filas += carousel('lanzamientos-' + slug, nombre, 'Próximos libros de ' + genre['nombre'], 'de ' + genre['nombre'],
                          [(b, (porque[b['id']] + ', ' if b['id'] in porque else 'Sale el ') + dia(b)) for b in vistos], full=True,
                          more=f'<p class="bk-ver-todo"><a href="{LAUNCHES_BASE}{slug}/">Los {len(suyos)} próximos de {esc(genre["nombre"])}, por semanas</a></p>')
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Próximos lanzamientos', LAUNCHES_BASE)]
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">Próximos lanzamientos</li>'
    summary = f'{miles(len(total))} libros con día de salida en España, por género y por semanas: sagas que siguen, novedades y precio de reserva.'
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs)
            + '<header class="bk-continuacion"><h1>Próximos lanzamientos de libros</h1><p>' + esc(summary) + '</p></header>' + launch_links(slugs) + filas
            + f'<div class="catalogue-end"><a class="text-action" href="{WEEK_URL}">Libros que salen esta semana</a> · <a class="text-action" href="/{ICS_PATH}">Añadir los lanzamientos a tu calendario</a></div></main>')
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': 'Próximos lanzamientos de libros', 'description': summary, 'inLanguage': 'es', 'dateModified': anchor,
         'hasPart': [{'@id': SITE + LAUNCHES_BASE + x + '/'} for x in slugs]}, _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, f'Próximos lanzamientos de libros {date.fromisoformat(anchor).year + (anchor[5:7] == "12")} por género | David Porto Díaz', summary, schema,
                              min(total.values(), key=lambda b: (b['fecha_publicacion'], b['id'])))
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


MENU_PATH = 'recomendaciones/menu.json'  # lo lee buildLibraryMenus (assets/v1-editorial-interior-v4.js) en la barra de «Libros recomendados»


def menu_libros(data, books, launches, en_pantalla):
    """Los desplegables de la barra (David, 27/12): solo páginas que existen hoy. Va en un fichero y no en el HTML: son 70.000 páginas."""
    gente = {**oficios(data), **gente_pantalla(data)}
    nombre = lambda k: {**oficios_libro.OFICIOS, **oficios_libro.PANTALLA}[k]  # noqa: E731
    tipos = [t for t in amazon_categories(data, books) if t['page']]
    novedades = [['Libros de esta semana', WEEK_URL], *([['Todos los próximos lanzamientos', LAUNCHES_BASE]] if launches else []),
                 *([LAUNCH_GENRES[x]['nombre'][:1].upper() + LAUNCH_GENRES[x]['nombre'][1:], f'{LAUNCHES_BASE}{x}/'] for x in launches)]
    formatos = [[FORMAT_PAGES[f]['title'], FORMAT_PAGES[f]['url']] for f in FORMAT_PAGES if format_page_books(books, f)]
    formatos += [[ACCENT_PAGES[k][1], ACCENT_BASE + ACCENT_PAGES[k][0] + '/'] for k in accent_slugs(books)]
    if en_pantalla:
        formatos.append([PANTALLA_NOMBRE, PANTALLA_BASE])
    grupo = lambda titulo, enlaces: {'titulo': titulo, 'enlaces': enlaces}  # noqa: E731
    menus = {'/recomendaciones/': [grupo('Novedades y lanzamientos', novedades),
                                   grupo('Categorías', [['Todas las categorías', CATEGORIES_BASE], *([[SAGAS_NOMBRE, SAGAS_BASE]] if amazon_sagas(data) else []), *([t['nombre'], t['link']] for t in tipos)]),
                                   grupo('Kindle, audio y pantalla', formatos)],
             AUTHORS_BASE: [grupo('De los libros', [['Autores', AUTHORS_BASE], *([nombre(k)['muchos'], nombre(k)['base']] for k in oficios_libro.OFICIOS if gente[k]),
                                                  *([['Premios literarios', premios_libros.BASE]] if premios(data)['paginas'] else []),
                                                  ['Entrevistas', entrevistas.BASE]]),
                            grupo('De sus películas y series', [[nombre(k)['muchos'], nombre(k)['base']] for k in oficios_libro.PANTALLA if gente[k]])]}
    return json.dumps({k: [g for g in v if g['enlaces']] for k, v in menus.items()}, ensure_ascii=False, separators=(',', ':')) + '\n'


# Vistas por formato (20/12, David): el catálogo con el filtro «Formato: Kindle» o «Audiolibro» y URL propia indexable.
# Mismas tarjetas, filtros y orden que el catálogo; en la vista, cada tarjeta enlaza la compra de ese formato y la
# cabecera ofrece la prueba gratis del servicio (Kindle Unlimited 3 €, Audible 10 € por alta).
FORMAT_PAGES = {
    'ebook': {'url': '/recomendaciones/kindle/', 'name': 'Kindle', 'title': 'Libros en Kindle',
              'h1': 'Libros en Kindle: novedades y próximos lanzamientos', 'heading': 'Libros en Kindle',
              'resumen': 'libros en ebook Kindle con precio en Amazon: novedades y próximos lanzamientos. Prueba Kindle+ (antes Kindle Unlimited) gratis o compra cada libro directamente.',
              'slug': 'kindle', 'boton': 'Comprar en Kindle'},
    'audiolibro': {'url': '/recomendaciones/audiolibros/', 'name': 'Audiolibros', 'title': 'Audiolibros',
                   'h1': 'Audiolibros: novedades y próximos lanzamientos', 'heading': 'Audiolibros',
                   'resumen': 'libros en audiolibro con precio en Amazon: novedades y próximos lanzamientos. Prueba Audible gratis o compra cada audiolibro directamente.',
                   'slug': 'audiolibros', 'boton': 'Comprar el audiolibro'},
    # Vistas que no son un formato (28/12, David): clave «faceta:valor». Solo entra lo que se puede ver u oír desde aquí.
    f'pantalla:{extras_amazon.EN_PANTALLA}': {
        'url': '/recomendaciones/peliculas/', 'name': 'Películas', 'title': 'Películas y series basadas en libros',
        'h1': 'Películas y series basadas en libros', 'heading': 'Películas y series de libros',
        'resumen': 'libros con película o serie: mira cuáles van incluidas con Prime, cuáles se alquilan o se compran en Prime Video y el reparto de cada una.',
        'slug': 'peliculas', 'boton': 'Ver en Prime Video'},
    f'pantalla:{extras_amazon.CON_MUSICA}': {
        'url': '/recomendaciones/musica/', 'name': 'Música', 'title': 'Bandas sonoras de libros llevados al cine',
        'h1': 'Bandas sonoras de libros llevados al cine y a la televisión', 'heading': 'Bandas sonoras de libros',
        'resumen': 'libros con la banda sonora de su película o su serie en Amazon Music, para escucharla mientras lees.',
        'slug': 'musica', 'boton': 'Escuchar en Amazon'},
}


def view_facet(f):
    """(faceta, valor) de la casilla que marca una vista: 'ebook' → formato=ebook; 'pantalla:x' → pantalla=x."""
    return tuple(f.split(':', 1)) if ':' in f else ('formato', f)


# Audiolibros por acento (27/12): «en castellano» o «en español latino» es lo que se pregunta antes de escuchar, y Amazon no lo
# dice en la lista. El dato es el de Audible (data/reading-audiolibros.json).
ACCENT_BASE = '/recomendaciones/audiolibros/'
ACCENT_PAGES = {'castellano': ('en-castellano', 'Audiolibros en castellano', 'con voces de España'),
                'latino': ('en-espanol-latino', 'Audiolibros en español latino', 'con voces de América')}
ACCENT_MIN, ACCENT_ROW = 60, 16


def accent_books(books, acento):
    """Los audiolibros de ese acento, del más vendido al menos; cada grabación una vez, aunque la enlacen varias ediciones."""
    suyos = [b for b in books if acento_audiolibro(b) == ACENTOS_AUDIOLIBRO[acento]]
    grabacion = lambda b: digital_offer(b, 'audiolibro')['url'].split('?')[0]  # noqa: E731
    return list({grabacion(b): b for b in reversed(best_selling_works(suyos, len(suyos)))}.values())[::-1]


def acento_enlazado(b, texto):
    """«Español latino» en la ficha técnica, con enlace a los demás audiolibros de ese acento."""
    pagina = next((p for k, p in ACCENT_PAGES.items() if ACENTOS_AUDIOLIBRO[k] == acento_audiolibro(b)), None)
    return Marca(f'<a href="{ACCENT_BASE}{pagina[0]}/">{esc(texto)}</a>') if pagina else texto


def accent_slugs(books):
    return una_vez('acentos', (books,), lambda: [k for k in ACCENT_PAGES if len(accent_books(books, k)) >= ACCENT_MIN])


def render_accent(acento, books, data, template):
    slug, nombre, voces = ACCENT_PAGES[acento]
    canonical, anchor, libros = SITE + ACCENT_BASE + slug + '/', data_anchor(books), accent_books(books, acento)
    porque = lambda b: ' · '.join(x for x in ('Lo narra ' + b['narradores'][0] if b.get('narradores') else '',  # noqa: E731
                                              duracion_texto(b['duracion_audiolibro_min']) if b.get('duracion_audiolibro_min') else '') if x)
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Audiolibros', FORMAT_PAGES['audiolibro']['url']), (nombre, ACCENT_BASE + slug + '/')]
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">' + esc(nombre) + '</li>'
    summary = f'{miles(len(libros))} {nombre[:1].lower() + nombre[1:]}, {voces}: quién los narra, cuánto duran y cómo escuchar el primero gratis.'
    otros = [k for k in accent_slugs(books) if k != acento]
    cruce = ''.join(f'<p class="bk-ver-todo"><a href="{ACCENT_BASE}{ACCENT_PAGES[k][0]}/">¿Los prefieres {ACENTOS_AUDIOLIBRO[k].split(" (")[0].replace("castellano", "en castellano").replace("español latino", "en español latino")}? Ver {ACCENT_PAGES[k][1][:1].lower() + ACCENT_PAGES[k][1][1:]}</a></p>' for k in otros)
    fila = lambda ident, titulo, lista: carousel('audio-' + ident, titulo, titulo + ', los más vendidos', 'de ' + titulo.lower(), [(b, porque(b)) for b in lista[:ACCENT_ROW]], full=True, formato='audiolibro')  # noqa: E731
    filas, puestos = fila('vendidos', 'Los más vendidos', libros), {b['id'] for b in libros[:ACCENT_ROW]}
    for genero, g in LAUNCH_GENRES.items():
        suyos = [b for b in libros if g['ruta'] in {c['ruta'] for c in amazon_genres(b)}]
        if len(suyos) >= 6:
            filas += fila(genero, g['nombre'][:1].upper() + g['nombre'][1:], suyos)
            puestos |= {b['id'] for b in suyos[:ACCENT_ROW]}
    resto = sorted((b for b in libros if b['id'] not in puestos), key=lambda b: display_title(b['titulo']).casefold())
    lista = ('<details class="bk-caja bk-plegada"><summary><h2>Otros ' + miles(len(resto)) + ' ' + esc(nombre[:1].lower() + nombre[1:]) + '</h2></summary><ul class="bk-ranking bk-ranking--papel">' + ''.join(
        '<li><a href="' + url(b) + '">' + esc(display_title(b['titulo'])) + '</a> <small>' + esc(', '.join(x for x in (', '.join(b['autores'][:2]), porque(b)) if x)) + '</small></li>' for b in resto) + '</ul></details>') if resto else ''
    voz = Counter(n for b in libros for n in b.get('narradores') or []).most_common(5)
    faq = [('¿Cómo sé si un audiolibro está en castellano o en español latino?', 'En la ficha de cada libro está el dato «Voz del audiolibro», tomado de Audible. Muchos superventas tienen dos grabaciones, una para cada público, y en Amazon se venden por separado: conviene escuchar la muestra antes de elegir.'),
           ('¿Se puede escuchar uno gratis?', 'Sí, con el mes de prueba de Audible, que incluye el catálogo de su suscripción. Al acabar se renueva de pago si no se cancela antes.')]
    if voz and voz[0][1] > 2:
        faq.append((f'¿Quién narra más {nombre[:1].lower() + nombre[1:]}?', 'En este catálogo, ' + _spanish_list([f'{n} ({c})' for n, c in voz]) + '.'))
    main = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil" data-family="recomendaciones">' + ficha_migas(crumbs)
            + '<header class="bk-continuacion"><h1>' + esc(nombre) + '</h1><p>' + esc(summary) + '</p>' + cruce + '</header>'
            + extras_amazon.aviso('data-audio-prueba', 'audible', '¿Aún no tienes Audible?', 'Escucha tu primer audiolibro con la prueba.', 'Pruébalo gratis 30 días',
                                  audible_trial_url(digital_offer(libros[0], 'audiolibro'), AUTHOR_TAG), 'audible-prueba-acento', 'Audible', renueva=True, visible=True)
            + filas + lista + ficha_preguntas('audio-faq', 'Preguntas', ''.join(detail_question(q, '<p>' + esc(r) + '</p>') for q, r in faq))
            + f'<div class="catalogue-end"><a class="text-action" href="{FORMAT_PAGES["audiolibro"]["url"]}">Todos los audiolibros, con filtros</a></div></main>')
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': nombre, 'description': summary, 'inLanguage': 'es', 'dateModified': anchor, 'mainEntity': {'@id': canonical + '#lista'}},
        {'@type': 'ItemList', '@id': canonical + '#lista', 'numberOfItems': len(libros), 'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'url': SITE + url(b), 'name': display_title(b['titulo'])} for i, b in enumerate(libros[:50])]}, _breadcrumb_schema(trail)]}
    page = render_detail_page(template, main, canonical, f'{nombre}: los más vendidos y quién los narra | David Porto Díaz', summary, schema, libros[0])
    return page.replace('</head>', FICHA_CSS + PERFIL_CSS + '</head>', 1)


def tarjeta_en_vista(tarjeta, f):
    """La tarjeta ya montada para su vista: portada, título y botón van a lo que se vende en ella (el Kindle, el audiolibro, la
    película, el disco) desde el primer momento. Antes lo cambiaba el JS al arrancar y, en un móvil lento, durante 2-5 s el
    botón decía «Comprar en Amazon» y llevaba al papel (28/12). Lo general queda en data-base-*: modeCards lo repone."""
    if not f:
        return tarjeta
    celda = re.search(rf'data-cell-view="{re.escape(f)}"[^>]*><a ([^>]*)>' if ':' in f else rf'<a ([^>]*data-purchase-format="{re.escape(f)}"[^>]*)>', tarjeta)
    datos = dict(re.findall(r'([a-z-]+)="([^"]*)"', celda[1])) if celda else {}
    # Una película que no está en Prime Video solo tiene enlace a su ficha: portada, título y botón siguen vendiendo el libro.
    destino = datos.get('data-ver-href') or ('' if ':' in f else datos.get('data-buy-href') or datos.get('href'))
    boton, obra = FORMAT_PAGES[f]['boton'], datos.get('data-obra')
    if not destino:
        return tarjeta
    con_destino = lambda m: f'{m[1]}href="{destino}" data-base-href="{m[2]}"'  # noqa: E731
    tarjeta = re.sub(r'(<a class="catalogue-card__cover[^"]*" )href="([^"]*)"(?=[^>]*rel="sponsored)', con_destino, tarjeta, count=1)
    tarjeta = re.sub(r'(<h3><a )href="([^"]*)"(?=[^>]*rel="sponsored)', con_destino, tarjeta, count=1)

    def compra(m):
        etiqueta = f'{boton}: {obra} (otra pestaña)' if obra else boton + m[3][m[3].index(':'):]
        return (f'{m[1]}href="{destino}" data-base-href="{m[2]}" data-base-label="{m[3]}" data-base-text="{m[5].strip()}"'
                + (' data-gc="pantalla-ver-vista"' if obra else '') + f' target="_blank" aria-label="{etiqueta}"{m[4]}>{boton} <')
    return re.sub(r'(<a class="catalogue-buy-link catalogue-card__buy" )href="([^"]*)" target="_blank" aria-label="([^"]*)"([^>]*)>([^<]*)<', compra, tarjeta, count=1)


def format_page_books(books, f):
    """Libros de una vista: los mismos que da su casilla del catálogo (data-formats o data-categories)."""
    if ':' in f:
        return [b for b in books if view_facet(f) in extras_amazon.tokens(b)]
    return [b for b in books if f in book_formats(b)]


def first_sentence(text, limit=160, minimo=50):
    """La primera frase; si es muy corta («Haikyu.») se le suman las siguientes hasta que diga algo."""
    sentence, *resto = re.split(r'(?<=[.!?])\s+', text.strip())
    while resto and len(sentence) < minimo:
        sentence += ' ' + resto.pop(0)
    return sentence if len(sentence) <= limit else sentence[:limit - 1].rsplit(' ', 1)[0].rstrip(' ,;:') + '…'




AUTHOR_TAG = 'davidporto-21'
# Obras colectivas, no personas: tienen ficha, pero no tarjeta de autor (ni foto, ni página de autor en Amazon).
COLLECTIVE_AUTHORS = frozenset({'Varios autores', 'Anónimo'})
# Firmas que no son una persona (27/12: unas 60, en 700 libros: Susaeta, Disney, Departamento de Documentación Iberley…). Las
# marcas sin una palabra que las delate van por su nombre; «Company» suelto no vale: Flavia Company es escritora.
MARCAS_FIRMANTES = frozenset({'Disney', 'Walt Disney', 'Marvel', 'DK', 'Bluey', 'Hasbro', 'Netflix', 'Nickelodeon', 'Lefebvre', 'Mattel', 'LEGO',
                              'The Pokémon Company', 'Wizards of the Coast', 'National Geographic', 'Magicbox', 'IAEA', 'Great Minds'})
FIRMA_DE_ORGANIZACION = re.compile(
    r'^(?:equipo|departamento|editorial|ediciones|grupo|instituto|universidad|ministerio|fundaci[oó]n|asociaci[oó]n|museo|colectivo|real academia|academia)\s+\S'
    r'|\S\s+(?:S\.?L\.?U?|S\.A\.(?:C\.)?|Inc|Ltd|Books|Publishing|Entertainment|Studios|Editorial|Ediciones|Publications)\.?$', re.I)


def es_organizacion(a):
    """Si quien firma es un sello, una marca o una institución: va a Google como Organization, no como persona."""
    nombre = a['nombre']
    return a.get('entidad') == 'organizacion' or nombre in COLLECTIVE_AUTHORS or nombre in MARCAS_FIRMANTES or bool(FIRMA_DE_ORGANIZACION.search(nombre))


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


def life_line(a, birthplace=False):
    born, died = life_date_label(a.get('nacimiento')), life_date_label(a.get('fallecimiento'))
    place = birthplace and a.get('lugar_nacimiento') or ''
    if born and died:
        return (place + ', ' if place else '') + born + ' – ' + died
    if died:
        return 'Falleció: ' + died
    return 'Nació: ' + ', '.join(x for x in (place, born) if x) if born or place else ''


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


def publisher_amazon_destination(p):
    """Búsqueda etiquetada de Amazon.es en Libros por el nombre del sello (ronda GPT N6: «Buscar libros de X en Amazon»)."""
    return amazon_es('https://www.amazon.es/s?i=stripbooks&k=' + quote(p['nombre'], safe='') + '&tag=' + AUTHOR_TAG)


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
    image = {'@type': 'ImageObject', 'contentUrl': SITE + foto['url'], 'creditText': photo_credit_name(foto['autor']) + ' · ' + foto['licencia'],
             'creator': {'@type': 'Person', 'name': photo_credit_name(foto['autor'])}, 'acquireLicensePage': foto['fuente_url']}
    if foto.get('licencia_url'):
        image['license'] = foto['licencia_url']
    return image


def photo_credit(a):
    foto = a['foto']
    licence = ('<a href="' + esc(foto['licencia_url']) + '" target="_blank" rel="noopener noreferrer license">' + esc(foto['licencia']) + NEW_TAB + '</a>'
               if foto.get('licencia_url') else esc(foto['licencia']))
    fuente, rel = foto['fuente_url'], 'noopener noreferrer'
    if '//www.amazon.es/' in fuente:  # foto de su página de autor en Amazon: con la etiqueta, como todo enlace a Amazon
        fuente, rel = amazon_es(fuente + '?tag=' + AUTHOR_TAG), 'sponsored nofollow noopener noreferrer'
    return ('<li id="' + esc(a['slug']) + '"><a href="' + author_url(a) + '">' + esc(a['nombre']) + '</a>: foto de <a href="' + esc(fuente)
            + '" target="_blank" rel="' + rel + '">' + esc(photo_credit_name(foto['autor'])) + NEW_TAB + '</a> · ' + licence + '</li>')


def render_photo_credits(authors, template):
    shown = sorted((a for a in authors if a.get('foto') and not foto_de_amazon(a)), key=lambda a: a['nombre'].casefold())
    trail = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Autores', AUTHORS_BASE), ('Créditos de las fotos', PHOTO_CREDITS_URL)]
    crumbs = ''.join('<li><a href="' + href + '">' + esc(label) + '</a></li>' for label, href in trail[:-1]) + '<li aria-current="page">Créditos de las fotos</li>'
    contenido = ('<main id="contenido" tabindex="-1" class="v1-main reading-catalogue" data-family="recomendaciones"><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol>' + crumbs + '</ol></nav>'
            '<h1>Créditos de las fotos de autores</h1><p>Las fotos de las fichas de autor proceden de Wikimedia Commons, con licencia libre, de la página del autor en Amazon o las ha cedido la propia persona. Aquí figuran su autor, su licencia o procedencia y la página de origen.</p>'
            '<ul class="catalogue-photo-credits">' + ''.join(photo_credit(a) for a in shown) + '</ul>'
            '<div class="catalogue-end"><a class="text-action" href="' + AUTHORS_BASE + '">Ver todos los autores</a></div></main>')
    canonical = SITE + PHOTO_CREDITS_URL
    schema = {'@context': 'https://schema.org', '@graph': [{'@type': 'WebPage', '@id': canonical, 'url': canonical, 'name': 'Créditos de las fotos de autores', 'dateModified': max((a.get('fecha_verificacion') or '' for a in shown), default='') or '2026-10-20'}, _breadcrumb_schema(trail)]}
    return render_detail_page(template, contenido, canonical, 'Créditos de las fotos de autores | David Porto Díaz',
                              'Autor, licencia y origen de cada foto de las fichas de autor de los libros recomendados.', schema)


def entity_stats(bs, data, index, anchor):
    """Lo común de una fila de autor y de una de sello: tipos, géneros, fechas, último y próximos libros y puntuación.
    Un solo cálculo para los dos índices (21/12: el de sellos iba aparte y se quedaba atrás en cada arreglo)."""
    cats = {b['id']: categories(data, b, index) for b in bs}
    shown = {}
    for b in bs:
        own = amazon_genres(b)  # los géneros, con los nombres de Amazon; la edad, la de siempre
        for c in own + [c for c in public(cats[b['id']]) if not own or c['tipo'] != 'genero']:
            shown.setdefault(c['tipo'], {}).setdefault(c['id'], [c, 0])[1] += 1
    genres = _dominant(sorted(shown.get('genero', {}).values(), key=lambda t: (-t[1], t[0]['nombre'])), len(bs))
    if 'genero' in shown:
        shown['genero'] = {c['id']: [c, n] for c, n in genres}
    pairs = [(kind, cid) for kind in PUBLIC_TYPES for cid in shown.get(kind, {})] + [(kind, NO_VALUE[kind]['id']) for kind in NO_VALUE if kind not in shown]
    spans = sorted(((s, b) for b in bs if (s := publication_bounds(b))), key=lambda t: (t[0], t[1]['id']))
    dates = sorted({lo for (lo, _hi), _b in spans})
    released = [(hi, b) for (lo, hi), b in spans if lo <= anchor]
    latest = max(released, key=lambda t: t[0]) if released else None
    coming = [b for (lo, _hi), b in spans if lo > anchor]
    viene, reedicion = proximo([b for _, b in released], coming)
    return {'books': _newest_first(bs), 'groups': sorted({book_group(cats[b['id']], b) for b in bs}), 'categories': [cid for _kind, cid in pairs], 'pairs': pairs,
            'genres': [g for g, _ in genres], 'dates': dates, 'latest': latest[0] if latest else '', 'upcoming': [publication_bounds(b)[0] for b in coming],
            'latest_label': fecha_corta(latest[1]) if latest else '', 'upcoming_label': (('Próxima reedición' if reedicion else 'Próximo libro') + ' · ' + fecha_corta(viene)) if viene else '',
            'score': author_score(dates, anchor, len(bs))}


def sort_hub_rows(rows):
    """Orden de la vista por defecto (con libros publicados, el último más reciente arriba); los que solo tienen
    próximos lanzamientos van detrás: el primer filtrado del JS no mueve la página."""
    rows.sort(key=lambda r: (r['latest'] or '', r['name'].casefold()), reverse=True)
    rows.sort(key=lambda r: bool(r['dates']) and not r['latest'])
    return rows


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
        stats = entity_stats(bs, data, index, anchor)
        imprints = {}
        for b in bs:
            if sello_real(b):
                imprints[b['editorial']] = imprints.get(b['editorial'], 0) + 1
        owners = sorted({groups_by_slug[book_publisher_slug(b)] for b in bs if book_publisher_slug(b) in groups_by_slug})
        extra = ([author_century(a)] if author_century(a) else []) + ['editorial-' + slugify(o) for o in owners]
        rows.append({**stats, 'a': a, 'name': a['nombre'], 'categories': stats['categories'] + extra,
                     'pairs': stats['pairs'] + [('epoca' if v.startswith('siglo-') else 'editorial', v) for v in extra],
                     'imprint': max(imprints.items(), key=lambda kv: (kv[1], kv[0]))[0] if imprints else '', 'owners': owners})
    return sort_hub_rows(rows)


def publisher_owner(p):
    return 'Sellos independientes' if publisher_is_independent(p) else p['grupo']


def publisher_rows(publishers, books, data, anchor):
    author_names = {n for b in books for n in b['autores']}
    """Una fila por sello con libros en el catálogo, con la misma forma que las de autores."""
    index = category_index(data)
    by_slug = {}
    for b in books:
        by_slug.setdefault(book_publisher_slug(b), []).append(b)
    rows = []
    for p in publishers:
        bs = by_slug.get(p['slug'])
        if not bs:
            continue
        stats = entity_stats(bs, data, index, anchor)
        owner = publisher_owner(p)
        extra = ['editorial-' + slugify(owner)]
        names = {n for b in bs for n in b['autores']}
        # Un sello que comparte nombre con un autor («DK», «Susaeta Ediciones») se distingue como en su ficha: el mismo nombre
        # con dos @id distintos rompe check-canonical-entity-ids (CI de #2262).
        rows.append({**stats, 'p': p, 'name': p['nombre'], 'org_name': p['nombre'] + ' (editorial)' if p['nombre'] in author_names else p['nombre'], 'owner': owner, 'owners': [owner], 'authors': len(names), 'categories': stats['categories'] + extra,
                     'pairs': stats['pairs'] + [('editorial', v) for v in extra]})
    return sort_hub_rows(rows)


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


HUB_CARD_BOOKS = 3


def hub_years(a):
    """«1842–1910», «Nació en 1975» o «Murió en 1910»: en la tarjeta bastan los años; la fecha entera está en la ficha."""
    born, died = (str(int(v[:4])) if v else '' for v in (a.get('nacimiento'), a.get('fallecimiento')))
    return f'{born}–{died}' if born and died else 'Nació en ' + born if born else 'Murió en ' + died if died else ''


def hub_count(n, one, many):
    return f'{n} {one if n == 1 else many}'


def hub_text(bs, own, short=''):
    """Lo que hace de sinopsis en la tarjeta de autor o de sello: su biografía breve o la presentación de su ficha, la
    que más cuente; sin ninguna, la sinopsis de su libro más vendido, diciendo de cuál es."""
    text = max((short or '').strip(), ((own or {}).get('intro') or '').strip(), key=len)
    if not text and (star := best_selling(bs)) and card_text(star):
        text = f'«{display_title(star["titulo"])}»: {card_text(star)}'
    return text


def hub_books(bs, name):
    """Sus libros más vendidos, del más nuevo al más antiguo y cada uno con enlace a su ficha: el recuento a secas no llevaba a ninguno (David, 01/01)."""
    rows = ''
    for b in _newest_first(best_selling_works(bs, HUB_CARD_BOOKS)):
        bounds = publication_bounds(b)
        rows += f'<li><a href="{url(b)}"><span>{esc(display_title(b["titulo"]))}</span>' + (f'<small>{bounds[0][:4]}</small>' if bounds else '') + '</a></li>'
    return f'<ul class="catalogue-hub-books" aria-label="Libros de {esc(name)}">{rows}</ul>' if rows else ''


def hub_card(r, entity, base, cover, search, ficha, amazon_url, line, facts, text, extra_attrs='', books_html=None, buy_text='Sus libros en Amazon', amazon_label=''):
    """Tarjeta base de los índices de autores y sellos (26/12): atributos para el JS común y, en el mismo orden y con las
    mismas alturas que la tarjeta de libro (David, 01/01): fecha, nombre, sello o grupo (`line`), datos en una línea
    (`facts`), géneros en una línea, texto, sus libros y botones."""
    bs, name = r['books'], entity['nombre']
    attrs = (f'data-catalogue-book data-group="{" ".join(r["groups"])}" data-book-id="{esc(entity["slug"])}" data-categories="{esc(" ".join(r["categories"]))}" data-title="{esc(name)}"'
             f' data-sort-name="{esc(name.casefold())}" data-score="{r["score"]}" data-search="{esc(search)}" data-books="{len(bs)}"'
             + (f' data-dates="{" ".join(r["dates"])}"' if r['dates'] else '') + (f' data-published="{r["latest"]}"' if r['latest'] else '') + extra_attrs)
    amazon = f'href="{esc(amazon_url)}" target="_blank" rel="sponsored nofollow noopener noreferrer"'
    when = r.get('cuando') or r['upcoming_label'] if r['upcoming'] or r.get('cuando') else ('Último libro · ' + r['latest_label']) if r['latest'] else ''
    genres = r['genres'][:2]  # los dos en los que más publica, en una sola línea
    chips = ''.join(f'<li><a href="{base}#genero={esc(c["id"])}"{genre_attr([c])}>{esc(c["nombre"])}</a></li>' for c in genres)
    attrs += genre_attr(genres) if genres else ''
    books = hub_books(bs, name) if books_html is None else books_html
    libros_en, ver_en = amazon_label or f'Libros de {name} en Amazon', amazon_label or f'Ver los libros de {name} en Amazon'
    text = cut(text, CARD_SYNOPSIS_FILAS.get(books.count('<li>'), CARD_SYNOPSIS))
    # Los huecos de fecha, sello, datos y géneros se pintan aunque falte el dato: así todo empieza a la misma altura.
    body = (f'<p class="eyebrow catalogue-when"><span class="catalogue-date">{esc(when)}</span></p>'
            f'<h3><a {amazon} aria-label="{esc(libros_en)} (otra pestaña)">{esc(name)}</a></h3>'
            f'<p class="catalogue-author">{esc(line)}</p><p class="catalogue-byline"><span class="catalogue-publisher">{esc(" · ".join(x for x in facts if x))}</span></p>'
            + (f'<ul class="catalogue-tags catalogue-tags--compact">{chips}</ul>' if chips else '<div class="catalogue-tags catalogue-tags--compact"></div>')
            + f'<p class="catalogue-card__description"><span>{esc(text)}</span></p>{books}')
    buy = f'<a class="catalogue-buy-link catalogue-card__buy" {amazon} aria-label="{esc(ver_en)} (otra pestaña)">{esc(buy_text)} <span aria-hidden="true">↗</span></a>'
    return card_box(attrs, f'{amazon} aria-label="{esc(libros_en)} (otra pestaña)"', cover, body, ficha, name, buy)


def author_card(r, lazy=True):
    a, bs = r['a'], r['books']
    titles = ' '.join(b['titulo'] for b in bs)
    isbns = ' '.join(b['isbn13'] for b in bs if b.get('isbn13'))
    born = a.get('nacimiento', '')[:4]
    text = hub_text(bs, AUTHOR_TEXTS.get(a['slug']), a.get('biografia_breve'))
    return hub_card(r, a, AUTHORS_BASE, author_photo(a, lazy), a['nombre'] + ' ' + titles + ' ' + isbns, author_url(a), amazon_author_destination(a, bs),
                    r['imprint'], (hub_years(a), hub_count(len(bs), 'libro', 'libros')), text, f' data-born="{born}"' if born else '')


AUTHOR_HUB_SORTS = (('editorial', 'Último libro · más reciente primero'), ('destacados', 'Destacados · próximos y novedades'), ('nombre', 'Nombre · A–Z'))
# Tamaño del catálogo (26/12): «libros_desc» ya lo ordena el JS (data-books); sirve a autores y a sellos.
HUB_SIZE_SORTS = (('libros_desc', 'Libros en el catálogo · de más a menos'),)
AUTHOR_BIRTH_SORTS = (('nacimiento_asc', 'Nacimiento · del más antiguo al más reciente'), ('nacimiento_desc', 'Nacimiento · del más reciente al más antiguo'))


author_facet_counts = lambda rows: hub_facet_counts(rows)  # compat: el cálculo es el de render_hub_index


def render_author_filters(data, rows, counts):
    return render_hub_filters(data, rows, counts, author_hub_spec())


def hub_type_chips(groups, counts):
    """Fila de tipos bajo el buscador, como la del catálogo: cada botón marca la casilla «grupo» del panel. De más a
    menos fichas; el JS esconde por el final los que no caben en dos líneas."""
    live = sorted(((s, name) for s, name in group_options(groups) if counts.get(('grupo', s), 0)), key=lambda x: (-counts[('grupo', x[0])], x[1]))
    if len(live) < 2:
        return ''
    items = ''.join(f'<label class="catalogue-show-only__item"><input type="checkbox" value="{esc(s)}" data-show-only disabled><span>{esc(name)}</span></label>' for s, name in live)
    return f'<fieldset class="catalogue-show-only catalogue-show-only--grandes" data-catalogue-show-only><legend class="sr-only">Tipo de libro</legend>{items}</fieldset>'


def render_hub_filters(data, rows, counts, spec):
    used = {v for r in rows for v in r['categories']}
    groups = {g for r in rows for g in r['groups']}
    # Plegadas como en el catálogo (26/12): antes «Tipo de libro» salía abierto y empujaba el resto del panel.
    facets = facet_group('grupo', 'Tipo que escribe' if spec['key'] == 'autores' else 'Tipo de libro', group_options(groups), counts=counts)
    for kind in (kind for kind in PUBLIC_TYPES if kind != 'edad'):
        choices = sorted({c['id']: c for r in rows for c in r['genres']}.values(), key=lambda c: genre_sort_key(c['nombre']))
        options = [(c['id'], c['nombre']) for c in choices] + ([(NO_VALUE[kind]['id'], NO_VALUE[kind]['nombre'])] if NO_VALUE[kind]['id'] in used else [])
        if options:
            facets += facet_group(kind, TYPES[kind] if kind == 'genero' else 'Edad del lector', options, counts=counts)
    centuries = sorted({v for v in used if v.startswith('siglo-')}, key=lambda v: int(v[6:]))
    if len(centuries) > 1:
        facets += facet_group('epoca', 'Época (nacimiento)', [(v, 'Siglo ' + ROMAN[int(v[6:])]) for v in centuries], counts=counts)
    # Solo los grupos con peso (autores: ≥5; sellos: ≥2): una casilla por grupo de un solo miembro no ayuda a descubrir a nadie.
    # Un rótulo por valor y siempre el mismo: «Grupo Anaya» y «GRUPO ANAYA» comparten slug y casefold, así que el orden
    # empataba y decidía el set, que sigue la semilla de hash del proceso; cada build pintaba un rótulo y el --check
    # de la carga salía rojo (10/12). Se prefiere la variante que no va en mayúsculas y, en empate, la menor.
    labels = {}
    for o in sorted({o for r in rows for o in r['owners']}):
        labels.setdefault(slugify(o), []).append(o)
    labels = {s: min(v, key=lambda o: (o.isupper(), o)) for s, v in labels.items()}
    owners = sorted((s for s in labels if counts.get(('editorial', 'editorial-' + s), 0) >= spec['min_owners']),
                    key=lambda s: (-counts[('editorial', 'editorial-' + s)], labels[s].casefold(), s))
    if len(owners) > 1:
        facets += facet_group('editorial', 'Grupo editorial', [('editorial-' + s, labels[s]) for s in owners], counts=counts)
    return filter_panel(search_box(spec['search_label'], spec['search_placeholder']), facets, date_fields(HUB_DATE_LABELS) if spec.get('fechas', True) else '', hub_type_chips(groups, counts))


# El JS compara con el último libro de cada autor o sello (data-published): «desde» = alguno desde esa fecha.
HUB_DATE_LABELS = ('Con algún libro publicado desde', 'Último libro publicado hasta')


def authors_page_url(number):
    return catalogue_page_url(number, AUTHORS_BASE)


def hub_page_url(spec, number):
    return catalogue_page_url(number, spec['base'])


def hub_static_count(rows, noun1, nounn, first, offset, shown):
    """Texto del recuento que viaja en el HTML estático del índice. En la primera página es lo que el JS pintará al arrancar
    (`noun(visible)` de reading-catalogue.js: «863 sellos», con puntos de millar y solo lo ya publicado, la vista por
    defecto). Antes decía «Mostrando 1–866 de 866 sellos», más ancho: en 390 px no cabía junto al enlace «Ver sellos con
    próximos lanzamientos» y al cambiar de texto el bloque saltaba 28 px (CLS 0,10 medido el 15/12/2026 en
    /recomendaciones/editoriales/). Las páginas estáticas 2..N sin JS sí llevan el rango."""
    if not first:
        return f'Mostrando {miles(offset + 1)}–{miles(offset + shown)} de {miles(len(rows))} {nounn}'
    released = sum(1 for r in rows if r['latest'])
    return miles(released) + ' ' + (noun1 if released == 1 else nounn)


def hub_cards(spec, rows):
    """(tarjetas de todas las filas, versión del índice): las mismas para todas sus páginas."""
    cards = [spec['card'](r, i > 3) for i, r in enumerate(rows)]
    return cards, hashlib.sha256(''.join(cards).encode()).hexdigest()[:16]


# Índice ligero de autores y sellos (26/12, QA de visitante en #3220): buscar en /recomendaciones/autores/ bajaba las 80
# páginas del índice (1,9 MB comprimidos, 13 MB de HTML, 4,6 s en PC); en editoriales, 39. Ahora el JS lee:
# - indice-<clave>.json: los data-* de cada tarjeta, con las mismas filas y en el mismo orden que las páginas, salvo el
#   texto de búsqueda. Basta para las pestañas, los filtros y el orden.
# - indice-<clave>-textos.json: lo que `data-search` añade al nombre (títulos e ISBN; en sellos, también el grupo). Solo
#   se pide al buscar: son dos tercios del peso.
# - tarjetas/<clave>-N.json: el HTML de HUB_CARDS_SIZE tarjetas seguidas (fila // HUB_CARDS_SIZE); solo se piden las que
#   se pintan. Si algo falla, el JS lee las páginas como antes.
HUB_CARDS_SIZE = 12


def hub_index_path(spec, part=''):
    return f"recomendaciones/indice-{spec['key']}{part}.json"


def hub_index_files(spec, rows):
    """Los tres tipos de fichero de arriba, sacados de las MISMAS tarjetas que pintan las páginas del índice (`hub_cards`):
    ni un autor más ni uno menos, y los atributos y el HTML tal cual."""
    all_cards, version = una_vez('tarjetas-' + spec['base'], (rows,), lambda: hub_cards(spec, rows))
    parsed = []
    for card in all_cards:
        require(card.startswith(_CARD_START) and card.endswith('</li>'), 'Tarjeta de índice inesperada')
        tag, inner = card[len(_CARD_START):].split('>', 1)
        attrs = {k: html.unescape(v) for k, v in re.findall(r' ([a-z][a-z0-9-]*)(?:="([^"]*)")?', tag)}
        attrs.pop('data-card', None)  # la marca de la caja la pone el JS en todas, no es un dato de la fila
        name, search = attrs.get('data-title', ''), attrs.pop('data-search', '')
        require(search.startswith(name + ' '), 'El texto de búsqueda de ' + name + ' no empieza por su nombre')
        parsed.append((attrs, search[len(name) + 1:], inner[:-len('</li>')]))
    cols = tuple(dict.fromkeys(k[5:] for attrs, _s, _h in parsed for k in attrs if k.startswith('data-')))
    require('book-id' in cols and all(re.fullmatch(r'[a-z][a-z-]*', c) for c in cols), 'Columnas del índice de ' + spec['noun_many'])
    rows_out = [[attrs.get('data-' + c, '') for c in cols] for attrs, _s, _h in parsed]
    files = {hub_index_path(spec): encode_catalogue_index(rows_out, version, cols),
             hub_index_path(spec, '-textos'): encode_catalogue_index([[s] for _a, s, _h in parsed], version, ('search',))}
    files = {path: json.dumps(packed, ensure_ascii=False, separators=(',', ':')) + '\n' for path, packed in files.items()}
    for n in range(0, len(parsed), HUB_CARDS_SIZE):
        own = {attrs['data-book-id']: inner for attrs, _s, inner in parsed[n:n + HUB_CARDS_SIZE]}
        files[f"{CATALOGUE_CARDS_DIR}/{spec['key']}-{n // HUB_CARDS_SIZE}.json"] = json.dumps({'version': version, 'tarjetas': own}, ensure_ascii=False, separators=(',', ':')) + '\n'
    return files


def render_hub_index(spec, rows, books, template, data, page_number=1):
    """Índice de un tipo de ficha del catálogo (autores, editoriales) con el mismo formato que el catálogo de libros:
    test, filtros con recuentos, «Mostrar», «Ordenar por», tarjetas y páginas estáticas de 96 que el JS une para filtrar y
    paginar de 24 en 24. Es el ÚNICO constructor: autores y editoriales solo aportan su `spec` (textos, tarjeta, orden),
    así que un arreglo aquí llega a los dos índices (tests/test_indices_componente_comun.py lo comprueba)."""
    base, noun1, nounn, todos = spec['base'], spec['noun_one'], spec['noun_many'], spec.get('todos', 'todos los')
    size = CATALOGUE_PAGE_SIZE  # 25/12: los 846 sellos iban en una sola página de 3 MB
    page_count = max(1, math.ceil(len(rows) / size))
    require(type(page_number) is int and 1 <= page_number <= page_count, 'Página de ' + nounn + ' fuera de rango')
    offset = (page_number - 1) * size
    visible = rows[offset:offset + size]
    canonical = SITE + hub_page_url(spec, page_number)
    all_cards, version = una_vez('tarjetas-' + base, (rows,), lambda: hub_cards(spec, rows))
    cards = all_cards[offset:offset + size]
    first = page_number == 1
    filters = render_hub_filters(data, rows, hub_facet_counts(rows), spec) if first else ''
    # P10-12: los índices se manejan y se ven como el catálogo: mismo control de orden y mismas vistas (barra de enlaces
    # con un select oculto que las sigue). Cambian las opciones, no el manejo. La pestaña «Próximamente» sustituye al
    # enlace «Ver … con próximos lanzamientos», que el JS ya ocultaba cuando hay barra de vistas.
    sort = sort_select(spec['sorts'](rows) + HUB_SIZE_SORTS) if first else ''
    show = ('<select hidden aria-label="Vista de ' + nounn + '" name="estado" data-filter="estado" form="catalogue-search-form" disabled><option value="">Con libros publicados</option><option value="publicados">Solo con libros publicados</option><option value="novedades" id="estado=novedades">Con novedades · 7 días</option><option value="proximos" id="estado=proximos">Con próximos lanzamientos</option><option value="todos" id="estado=todos">Todos</option></select>') if first else ''
    # Las vistas son las del catálogo (26/12): el conmutador «Incluir próximamente» en vez de tres pestañas propias.
    # «Solo próximos» y «novedades» siguen en el select oculto (#estado=proximos, #estado=novedades).
    views = ('<nav class="catalogue-views" aria-label="Vistas de ' + nounn + '" data-catalogue-views>' + view_switch() + '</nav>') if first and any(r['upcoming'] for r in rows) else ''
    static_count = hub_static_count(rows, noun1, nounn, first, offset, len(visible))
    catalogue = ('<section class="catalogue-section" id="catalogo" aria-label="Buscar ' + nounn + '"><div class="' + ('catalogue-layout' if first else 'catalogue-static-layout') + '">' + filters
                 + '<div class="catalogue-main"><div class="catalogue-results-head">' + views + '<div class="catalogue-results-controls">' + show + sort + '</div>'
                 + '<div class="catalogue-count-line"><p role="status" aria-live="polite" data-catalogue-count>' + static_count + '</p>' + ('<button type="button" class="catalogue-clear-link" data-catalogue-clear hidden>Eliminar filtros</button>' if first else '') + '</div>'
                 + ('<div class="catalogue-active" data-catalogue-active hidden></div>' if first else '') + '</div><h2 class="sr-only">' + spec['h2'] + '</h2><ul class="catalogue-grid">' + ''.join(cards) + '</ul>' + catalogue_pager(page_number, page_count, base)
                 + '<div class="catalogue-empty" data-catalogue-empty' + (' hidden' if rows else '') + '><h2>No hay ' + nounn + ' con estos filtros</h2><p>Prueba con otros filtros o restablece la búsqueda.</p><a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></div>'
                 '<noscript><p>Puedes consultar ' + todos + ' ' + nounn + ' recorriendo las páginas del índice. Los filtros requieren JavaScript.</p></noscript></div></div></section>')
    if not first:
        catalogue = f'<p class="catalogue-static-note">Estás en el listado completo, sin filtros. <a class="text-action" href="{base}#catalogo" target="_self">Filtrar, buscar y ordenar {todos} {nounn}</a></p>' + catalogue
    quiz = ('<details class="catalogue-quiz"><summary>' + spec['quiz'] + '</summary><div class="catalogue-quiz__panel"><p>Puedes recorrer las páginas del índice para consultar ' + todos + ' ' + nounn + '.</p></div></details>') if spec.get('quiz') and rows and first else ''
    crumbs = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), (spec['crumb'], base)] + ([(f'Página {page_number}', hub_page_url(spec, page_number))] if not first else [])
    nav = ''.join(f'<li><a href="{href}">{esc(label)}</a></li>' for label, href in crumbs[:-1]) + f'<li aria-current="page">{esc(crumbs[-1][0])}</li>'
    heading = spec['h1'] if first else f"{spec['h1']}: página {page_number}"
    root_attrs = (f' data-reading-catalogue data-catalogue-total="{len(rows)}" data-catalogue-page-size="{CATALOGUE_PAGE_SIZE}" data-catalogue-tarjetas="{HUB_CARDS_SIZE}"' + (' data-catalogue-orden="score"' if spec.get('orden') == 'score' else '') if first else '') + f' data-catalogue-version="{version}" data-catalogue-base="{base}" data-noun-one="{noun1}" data-noun-many="{nounn}" data-catalogue-market="off" data-catalogue-hub="{spec["key"]}"'
    main = (f'<main id="contenido" tabindex="-1" class="v1-main recommendations-hub reading-catalogue {spec["hub_class"]}"{root_attrs} data-family="recomendaciones">'
            f'<header class="catalogue-heading"><h1>{heading}</h1>{spec.get("botones", "") if first else ""}</header>'
            + catalogue + quiz + f'<p class="catalogue-intro">{spec["lead"]}</p><nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol>{nav}</ol></nav>'
            + '<p><a class="text-action" href="/recomendaciones/">Explorar todos los libros</a> · ' + spec['other_link'] + '</p></main>')
    title = spec['title'] if first else f"{spec['title'].split(' | ')[0]}: página {page_number} | David Porto Díaz"
    description = (spec['description'].format(n=len(rows)) if first else f"Página {page_number} del índice de {nounn} de los libros recomendados. Vuelve al índice para filtrar y buscar entre todos.")
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': title.split(' | ')[0], 'description': description, 'dateModified': collection_modified({}, books), 'inLanguage': 'es', 'isPartOf': {'@id': SITE + '/#website'}, 'mainEntity': {'@id': canonical + '#' + spec['key']}},
        {'@type': 'ItemList', '@id': canonical + '#' + spec['key'], 'name': re.sub('^L[oa]s ', '', spec['h2']).capitalize(), 'numberOfItems': len(visible), 'itemListElement': [{'@type': 'ListItem', 'position': offset + i + 1, 'item': spec['schema_item'](r)} for i, r in enumerate(visible)]},
        _breadcrumb_schema(crumbs)]}
    return render_detail_page(template, main, canonical, title, description, schema, None)


def hub_facet_counts(rows):
    """Recuentos de la vista por defecto (con algún libro publicado, sin filtros); el JS los recalcula."""
    counts = {}
    for r in rows:
        if r['dates'] and not r['latest']:
            continue
        for key in [('grupo', g) for g in r['groups']] + r['pairs']:
            counts[key] = counts.get(key, 0) + 1
    return counts


def author_hub_spec():
    return {'key': 'autores', 'hub_class': 'catalogue-authors-hub', 'base': AUTHORS_BASE, 'noun_one': 'autor', 'noun_many': 'autores', 'crumb': 'Autores', 'h1': 'Autores', 'h2': 'Los autores',
            'lead': 'Descubre a los autores de los libros recomendados: qué escriben, sus últimos y próximos libros, y dónde encontrarlos. '
                    '¿Escribes o traduces? <a href="/recomendaciones/entrevistas/">Cuenta tu trabajo en una entrevista</a>.',
            'quiz': '¿Qué te apetece leer? Haz el test y encuentra a tu próximo autor', 'min_owners': 5, 'search_label': 'Buscar por autor, título o ISBN', 'search_placeholder': 'Nombre, libro o ISBN',
            'title': 'Autores de los libros recomendados | David Porto Díaz', 'description': '{n} autores de los libros recomendados: filtra por tipo de libro, género y edad, y descubre sus últimos y próximos lanzamientos.',
            'other_link': '<a class="text-action" href="/recomendaciones/editoriales/">Editoriales del catálogo</a>',
            'card': author_card, 'sorts': lambda rows: AUTHOR_HUB_SORTS + (AUTHOR_BIRTH_SORTS if any(r['a'].get('nacimiento') for r in rows) else ()),
            'schema_item': lambda r: {'@type': 'Person', '@id': SITE + author_url(r['a']) + '#person', 'name': r['a']['nombre'], 'url': SITE + author_url(r['a'])}}


def render_authors_index(authors, books, template, data=None, page_number=1, publishers=()):
    rows = una_vez('filas-autores', (authors, books, data, publishers), lambda: author_rows(authors, books, data, publishers, data_anchor(books)))
    # Traductores, voces o reparto tienen índice propio: se pasa de uno a otro desde la cabecera, como en ellos.
    botones = oficios_enlaces(data, 'autores') if data and page_number == 1 else ''
    return render_hub_index({**author_hub_spec(), 'botones': botones}, rows, books, template, data, page_number)


def render_interviews_page(data, template, items):
    """/recomendaciones/entrevistas/: el contenido lo monta entrevistas.listado; aquí van la meta, las migas y el esquema."""
    title = 'Entrevistas a escritores, traductores e ilustradores | David Porto Díaz'
    description = ('Entrevistas a escritores, traductores, ilustradores y narradores: cómo trabajan, de dónde sale cada libro y qué leen. '
                   '¿Quieres contar tu historia?')
    canonical = SITE + entrevistas.BASE
    imagen = SITE + '/assets/entrevistas/listado-compartir.jpg'
    crumbs = [('Inicio', '/'), ('Libros recomendados', '/recomendaciones/'), ('Autores', AUTHORS_BASE), ('Entrevistas', entrevistas.BASE)]
    nav = ''.join(f'<li><a href="{href}">{esc(label)}</a></li>' for label, href in crumbs[:-1]) + f'<li aria-current="page">{crumbs[-1][0]}</li>'
    pie = (f'<nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol>{nav}</ol></nav>'
           f'<p><a class="text-action" href="{AUTHORS_BASE}">Ver todos los autores</a> <a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></p>')
    main = ('<main id="contenido" tabindex="-1" class="v1-main recommendations-hub reading-catalogue catalogue-authors-hub solapa" data-family="recomendaciones">'
            + entrevistas.listado(items, oficios_enlaces(data, 'entrevistas'), pie) + '</main>')
    coleccion = {'@type': 'CollectionPage', '@id': canonical, 'url': canonical, 'name': f'Entrevistas: {entrevistas.SECCION}', 'description': description,
                 'inLanguage': 'es', 'isPartOf': {'@id': SITE + '/#website'}, 'primaryImageOfPage': {'@type': 'ImageObject', 'url': imagen, 'width': 1200, 'height': 630}}
    if items:
        coleccion['mainEntity'] = {'@type': 'ItemList', 'numberOfItems': len(items), 'itemListElement': [
            {'@type': 'ListItem', 'position': n, 'url': canonical + i['slug'] + '/', 'name': f'Entrevista a {i["nombre"]}'} for n, i in enumerate(items, 1)]}
    schema = {'@context': 'https://schema.org', '@graph': [coleccion, _breadcrumb_schema(crumbs)]}
    page = render_detail_page(template, main, canonical, title, description, schema, None).replace('</head>', entrevistas.CSS + '\n</head>', 1)
    alt = f'{entrevistas.SECCION}: entrevistas en davidportodiaz.com'
    for key, value in (('og:image', imagen), ('twitter:image', imagen), ('og:image:width', '1200'), ('og:image:height', '630'),
                       ('og:image:alt', alt), ('twitter:image:alt', alt)):
        page = re.sub(r'(<meta (?:name|property)="' + key + r'" content=")[^"]*', lambda m, v=value: m[1] + esc(v), page)
    return page


def render_interview_guide(template):
    """La guía para quien sale entrevistado: scripts/entrevista_paginas.py."""
    ruta = entrevista_paginas.GUIA
    canonical = SITE + ruta
    crumbs = [('Inicio', '/'), ('Autores', AUTHORS_BASE), ('Entrevistas', entrevistas.BASE), ('Guía', ruta)]
    nav = ''.join(f'<li><a href="{href}">{esc(label)}</a></li>' for label, href in crumbs[:-1]) + '<li aria-current="page">Guía</li>'
    pie = (f'<nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol>{nav}</ol></nav>'
           f'<p><a class="text-action" href="{entrevistas.BASE}">Ver las entrevistas</a> <a class="text-action" href="/herramientas/">Herramientas para escritores</a></p>')
    main = f'<main id="contenido" tabindex="-1" class="v1-main reading-catalogue solapa" data-family="recomendaciones">{entrevista_paginas.guia(pie)}</main>'
    imagen = SITE + '/assets/entrevistas/listado-compartir.jpg'
    pagina = {'@type': 'Article', '@id': canonical, 'url': canonical, 'headline': entrevista_paginas.GUIA_TITULO, 'description': entrevista_paginas.GUIA_META,
              'inLanguage': 'es', 'image': imagen, 'datePublished': '2026-12-31', 'dateModified': '2026-12-31',
              'author': {'@type': 'Person', 'name': 'David Porto Díaz', 'url': SITE + '/david-porto-diaz/'}, 'isPartOf': {'@id': SITE + entrevistas.BASE}}
    page = render_detail_page(template, main, canonical, entrevista_paginas.GUIA_TITULO + ' | David Porto Díaz', entrevista_paginas.GUIA_META,
                              {'@context': 'https://schema.org', '@graph': [pagina, _breadcrumb_schema(crumbs)]}, None)
    page = page.replace('</head>', entrevistas.CSS + '\n' + entrevista_paginas.JS + '\n</head>', 1)
    for key, value in (('og:image', imagen), ('twitter:image', imagen), ('og:image:width', '1200'), ('og:image:height', '630')):
        page = re.sub(r'(<meta (?:name|property)="' + key + r'" content=")[^"]*', lambda m, v=value: m[1] + esc(v), page)
    return page


def interview_seo(item):
    """Título y descripción con lo que se busca: el nombre, la profesión y el libro. Se acortan por piezas, sin cortar frases."""
    oficio = item['profesion'][:1].lower() + item['profesion'][1:]
    quien = f'Entrevista a {item["nombre"]}, {oficio}'
    corto = f'Entrevista a {item["nombre"]}'  # con una profesión larga, sin ella
    titulos = (f'{quien}: «{item["libro"]}» | David Porto Díaz', f'{quien}: «{item["libro"]}»', f'{quien} | David Porto Díaz', quien,
               f'{corto}: «{item["libro"]}»', f'{corto} | David Porto Díaz')
    base = f'{quien}, sobre «{item["libro"]}»'
    # No promete apartados que quizá no haya: cada persona contesta lo que quiere. `descripcion_seo` la escribimos a mano.
    metas = (item.get('descripcion_seo') or '', f'{base}: cómo nació el libro y lo que cuenta de él.', f'{base}.',
             f'{corto}, sobre «{item["libro"]}».', f'{corto}: su historia y sus libros.')
    return next((t for t in titulos if len(t) <= 75), corto), next((d for d in metas if d and len(d) <= 160), metas[-1])


def interview_links(item, authors, books, data=None):
    """Sus páginas en el catálogo: (dirección, identidad) de su ficha, la de autor o, si no, la de quien traduce, ilustra o
    narra (vacías si no tiene), y los libros de los que habla, en el orden de `isbn`."""
    autor = next((a for a in authors if item.get('autor') and a['slug'] == item['autor']), None)
    gente = [p for g in oficios(data).values() for p in g] if data and item.get('ficha_oficio') else []
    oficio = next((p for p in gente if p['url'] == item['ficha_oficio']), None)
    por_isbn = {b.get('isbn13'): b for b in books if b.get('isbn13') in item.get('isbn', []) and portada_provisional.en_la_web(b)}
    sin = [x for x in item.get('isbn', []) if x not in por_isbn] + ([item['autor']] if item.get('autor') and not autor else [])
    sin += [item['ficha_oficio']] if item.get('ficha_oficio') and not oficio else []
    if sin:
        print(f'Entrevista {item["slug"]}: sin página en el catálogo, no se enlaza: {", ".join(sin)}', flush=True)
    ficha = ('', '')
    if autor:
        ficha = (author_url(autor), SITE + author_url(autor) + '#person')
    elif oficio:
        ficha = (oficio['url'], persona_jsonld(oficio, data, {a['nombre']: a for a in authors}, '')['@id'])
    return ficha, [por_isbn[x] for x in item.get('isbn', []) if x in por_isbn]


def render_interview_page(template, item, suya=('', ''), libros=()):
    """Una entrevista. Las de ejemplo van con noindex: así no entran en el sitemap ni se toman por reales."""
    canonical = SITE + entrevistas.BASE + item['slug'] + '/'
    canales = {**catalogue_channels(), 'whatsapp': 'https://whatsapp.com/channel/0029VbA1LByGOj9glpneqU28'}
    title, description = interview_seo(item)
    crumbs = [('Inicio', '/'), ('Autores', AUTHORS_BASE), ('Entrevistas', entrevistas.BASE), (item['nombre'], entrevistas.BASE + item['slug'] + '/')]
    ficha, identidad = suya
    persona = {'@type': 'Person', '@id': identidad if ficha else canonical + '#persona', 'name': item['nombre'], 'jobTitle': item['profesion'],
               'image': SITE + item['foto'], **({'url': SITE + ficha} if ficha else {})}
    if item.get('redes'):
        persona['sameAs'] = [r['url'] for r in item['redes']]
    obras = [{'@type': 'Book', '@id': SITE + url(b) + '#book', 'url': SITE + url(b), 'name': display_title(b['titulo'])} for b in libros] \
        or [{'@type': 'Book', 'name': item['libro']}]
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'Article', '@id': canonical, 'url': canonical, 'headline': title.removesuffix(' | David Porto Díaz'), 'description': description, 'inLanguage': 'es',
         'isPartOf': {'@id': SITE + entrevistas.BASE}, 'datePublished': item['fecha'], 'dateModified': item.get('actualizada') or item['fecha'], 'image': SITE + (item.get('compartir') or item['foto']),
         'author': {'@type': 'Person', 'name': 'David Porto Díaz', 'url': SITE + '/david-porto-diaz/'}, 'about': [persona, *obras]},
        _breadcrumb_schema(crumbs)]}
    cuerpo = entrevistas.cuerpo(item, canonical, canales, ficha, [(display_title(b['titulo']), url(b)) for b in libros])
    page = render_detail_page(template, cuerpo, canonical, title, description, schema, None)
    page = page.replace('</head>', entrevistas.CSS + '\n</head>', 1)
    if item.get('compartir'):
        for key, value in (('og:image', SITE + item['compartir']), ('twitter:image', SITE + item['compartir']),
                           ('og:image:width', '1200'), ('og:image:height', '630'),
                           ('og:image:alt', f'Entrevista a {item["nombre"]}'), ('twitter:image:alt', f'Entrevista a {item["nombre"]}')):
            page = re.sub(r'(<meta (?:name|property)="' + key + r'" content=")[^"]*', lambda m, v=value: m[1] + esc(v), page)
    if item.get('ejemplo'):
        page, puesto = re.subn(r'(<meta name="robots" content=")[^"]*', r'\1noindex,follow', page, count=1)
        if not puesto:
            page = page.replace('</head>', '<meta name="robots" content="noindex,follow">\n</head>', 1)
    return page


PUBLISHERS_BASE = '/recomendaciones/editoriales/'
PUBLISHER_SEARCH_BOOKS = 10
PUBLISHER_HUB_SORTS = (('editorial', 'Último libro · más reciente primero'), ('destacados', 'Destacados · próximos y novedades'), ('nombre', 'Nombre · A–Z'))


def publisher_card(r, lazy=True):
    p, bs = r['p'], r['books']
    star = best_selling(bs)  # la portada del sello es la de su libro más vendido, no la del último que publicó
    # Búsqueda por título e ISBN de los PUBLISHER_SEARCH_BOOKS libros más recientes: con los 895 de Penguin Bolsillo la
    # página pesaba 935 KB (14/12); el resto se encuentra desde la ficha del sello.
    searchable = bs[:PUBLISHER_SEARCH_BOOKS]
    titles = ' '.join(b['titulo'] for b in searchable)
    isbns = ' '.join(b['isbn13'] for b in searchable if b.get('isbn13'))
    owner = 'Sello independiente' if r['owner'] == 'Sellos independientes' else r['owner']
    cover = '<span class="catalogue-cover-box">' + image(star, lazy, "(max-width: 600px) 35vw, 200px", "catalogue-book-cover", "Portada de " + display_title(star["titulo"])) + '</span>'
    return hub_card(r, p, PUBLISHERS_BASE, cover, p['nombre'] + ' ' + r['owner'] + ' ' + titles + ' ' + isbns, publisher_url(p), publisher_amazon_destination(p),
                    owner, (hub_count(len(bs), 'libro', 'libros'), hub_count(r['authors'], 'autor', 'autores')), hub_text(bs, PUBLISHER_TEXTS.get(p['slug'])))


def publisher_hub_spec():
    return {'key': 'editoriales', 'hub_class': 'catalogue-publishers-hub', 'base': PUBLISHERS_BASE, 'noun_one': 'sello', 'noun_many': 'sellos', 'crumb': 'Editoriales del catálogo', 'h1': 'Editoriales del catálogo', 'h2': 'Los sellos',
            'lead': 'Editoriales de los libros recomendados: qué publican, sus últimos y próximos libros, y los autores con los que trabajan.',
            'quiz': '', 'min_owners': 2, 'search_label': 'Buscar por sello, título o ISBN', 'search_placeholder': 'Sello, libro o ISBN',
            'title': 'Editoriales de los libros recomendados | David Porto Díaz', 'description': '{n} editoriales de los libros recomendados: filtra por tipo de libro, género y grupo editorial, y descubre sus últimos y próximos lanzamientos.',
            'other_link': '<a class="text-action" href="/recomendaciones/autores/">Autores</a>',
            'card': publisher_card, 'sorts': lambda rows: PUBLISHER_HUB_SORTS,
            'schema_item': lambda r: {'@type': 'Organization', '@id': SITE + publisher_url(r['p']) + '#org', 'name': r['org_name'], 'url': SITE + publisher_url(r['p'])}}


def render_publishers_index(catalogue_publishers, books, template, data=None, page_number=1):
    """Sellos con libros en el catálogo, todos con su ficha de catálogo (también los del directorio, 09/12), con el
    mismo componente que el índice de autores y el catálogo (render_hub_index)."""
    rows = una_vez('filas-sellos', (catalogue_publishers, books, data), lambda: publisher_rows(catalogue_publishers, books, data, data_anchor(books)))
    return render_hub_index(publisher_hub_spec(), rows, books, template, data, page_number)


def saga_index_rows(sagas, data, anchor):
    """Una fila por saga, con la misma forma que las de autores y sellos. La puntuación es su puesto entre las más vendidas."""
    index = category_index(data)
    de_libro = {}
    for s in sagas:
        for x in s['entregas']:
            de_libro.setdefault(x['libro']['id'], s['slug'])
    vendidas = list(dict.fromkeys(de_libro[b['id']] for b in best_selling_works([x['libro'] for s in sagas for x in s['entregas']], 10 ** 6)))
    puesto = {slug: n for n, slug in enumerate(vendidas)}
    return sort_hub_rows([{**entity_stats([x['libro'] for x in s['entregas']], data, index, anchor), 's': s, 'name': s['nombre'], 'owners': [],
                           'score': len(sagas) - puesto.get(s['slug'], len(sagas))} for s in sagas])


def saga_card(r, lazy=True):
    """La tarjeta de una saga: portada y compra de su primera entrega, y las primeras de la serie por orden de lectura."""
    s, entregas = r['s'], r['s']['entregas']
    primera = entregas[0]
    en_venta = next((x for x in entregas if amazon_destination(x['libro'])), None)
    autores = [a for a in s['autores'] if a not in COLLECTIVE_AUTHORS][:2]
    enlace = amazon_destination(en_venta['libro']) if en_venta else amazon_author_destination({'nombre': autores[0] if autores else s['nombre']}, r['books'])
    boton = 'Primer libro en Amazon' if en_venta is primera and primera['numero'] == 1 else 'Ver en Amazon'
    star = primera['libro']
    cover = '<span class="catalogue-cover-box">' + image(star, lazy, "(max-width: 600px) 35vw, 200px", "catalogue-book-cover", "Portada de " + display_title(star["titulo"])) + '</span>'
    libros = ''.join(f'<li><a href="{url(x["libro"])}"><span>{esc(display_title(x["libro"]["titulo"]))}</span>' + (f'<small>n.º {x["numero"]}</small>' if x['numero'] is not None else '') + '</a></li>' for x in entregas[:HUB_CARD_BOOKS])
    buscable = ' '.join([s['nombre'], *s['autores'], *(x['libro']['titulo'] for x in entregas), *(x['libro']['isbn13'] for x in entregas if x['libro'].get('isbn13'))])
    return hub_card(r, s, SAGAS_BASE, cover, buscable, saga_url(s), enlace, ', '.join(autores), (hub_count(len(entregas), 'libro', 'libros'),), hub_text(r['books'], SAGA_TEXTS.get(s['slug'])),
                    books_html=f'<ul class="catalogue-hub-books" aria-label="Primeros libros de {esc(s["nombre"])}">{libros}</ul>', buy_text=boton,
                    amazon_label=f'{boton}: {display_title((en_venta or primera)["libro"]["titulo"])}')


SAGA_HUB_SORTS = (('editorial', 'Último libro · más reciente primero'), ('destacados', 'Más vendidas ahora'), ('nombre', 'Nombre · A–Z'))


def saga_hub_spec():
    return {'key': 'sagas', 'hub_class': 'catalogue-sagas-hub', 'base': SAGAS_BASE, 'noun_one': 'saga', 'noun_many': 'sagas', 'todos': 'todas las', 'crumb': 'Sagas', 'h1': SAGAS_NOMBRE, 'h2': 'Las sagas',
            'lead': 'En la página de cada saga están sus libros numerados, por cuál empezar y dónde seguir. El número es el que lleva el título y, si no lo dice, el que le da Amazon.',
            'quiz': '', 'min_owners': 2, 'fechas': False, 'search_label': 'Buscar por saga, autor o título', 'search_placeholder': 'Saga, autor o libro',
            'title': SAGAS_NOMBRE + ': por cuál empezar | David Porto Díaz', 'description': '{n} sagas con su orden de lectura: qué libro va primero, cuántos son y dónde seguir. Filtra por género y por tipo de libro.',
            'other_link': '<a class="text-action" href="/recomendaciones/autores/">Autores</a>',
            'card': saga_card, 'sorts': lambda rows: SAGA_HUB_SORTS,
            'schema_item': lambda r: {'@type': 'BookSeries', '@id': SITE + saga_url(r['s']) + '#saga', 'name': r['name'], 'url': SITE + saga_url(r['s'])}}


def saga_hub_rows(sagas, data):
    return una_vez('filas-sagas', (sagas, data), lambda: saga_index_rows(sagas, data, data_anchor(published_books(data))))


def render_sagas_index(sagas, data, template, page_number=1):
    """Todas las sagas con el mismo componente que el catálogo, los autores y los sellos (David, 01/01: antes, filas y una lista de la A a la Z)."""
    return render_hub_index(saga_hub_spec(), saga_hub_rows(sagas, data), published_books(data), template, data, page_number)




def oficio_rows(gente, data, autores, anchor):
    """Una fila por quien traduce, ilustra o narra: lo mismo que la de un autor, con las obras en las que trabaja."""
    index = category_index(data)
    return sort_hub_rows([{**entity_stats(obras_de_oficio(p['libros']), data, index, anchor), 'p': p, 'name': p['nombre'], 'owners': [], 'foto': foto_de_persona(p, data, autores),
                           'nodo': persona_jsonld(p, data, autores, '')} for p in gente])


def pantalla_rows(gente, data, autores, anchor):
    """Una fila por quien actúa, dirige o pone música. Los géneros son los de los libros en que se basan; la fecha y el
    orden, los de sus películas y series."""
    index, paginas, rows = category_index(data), {g['slug']: g['url'] for g in paginas_pantalla(data)}, []
    for p in gente:
        libros = list({b['id']: b for _, g, _ in p['piezas'] for _, b in g['libros']}.values())
        anio = max(int(x['anio']) for x, _, _ in p['piezas'])
        latest = min(f'{anio}-01-01', anchor)
        rows.append({**entity_stats(libros, data, index, anchor), 'p': p, 'name': p['nombre'], 'owners': [], 'foto': foto_de_persona(p, data, autores), 'nodo': persona_jsonld(p, data, autores, ''),
                     'score': len(p['piezas']), 'latest': latest, 'dates': [latest], 'upcoming': [], 'upcoming_label': '', 'cuando': f'Lo último · {anio}', 'paginas': paginas})
    return sorted(rows, key=lambda r: (-r['score'], [-ord(c) for c in r['latest']], r['name'].casefold()))


def persona_photo(r, lazy):
    return author_photo({'nombre': r['name'], 'foto': r['foto']}, lazy)


def oficio_card(r, lazy=True):
    """Tarjeta de quien traduce, ilustra o narra: como la de un autor, con los autores a los que más vuelve."""
    p, libros = r['p'], r['books']
    de = [a for a, _ in Counter(a for b in libros for a in b['autores'] if a not in COLLECTIVE_AUTHORS and a != p['nombre']).most_common(2)]
    mejor = next((b for b in best_selling_works(libros, len(libros)) if amazon_destination(b)), None)
    buscable = ' '.join([p['nombre'], *dict.fromkeys(a for b in p['libros'] for a in b['autores']), *(b['titulo'] for b in p['libros']), *(b['isbn13'] for b in p['libros'] if b.get('isbn13'))])
    return hub_card(r, p, oficios_libro.OFICIOS[p['oficio']]['base'], persona_photo(r, lazy), buscable, p['url'],
                    amazon_destination(mejor) if mejor else amazon_author_destination(p, libros), 'Con ' + _spanish_list(de) if de else '', (hub_count(len(libros), 'obra', 'obras'),),
                    hub_text(libros, None), **({'buy_text': 'Ver en Amazon', 'amazon_label': 'Ver en Amazon: ' + display_title(mejor['titulo'])} if mejor else {}))


def pantalla_card(r, lazy=True):
    """Tarjeta de quien actúa, dirige o pone música: su papel más conocido, sus películas y series y dónde verlas."""
    p, piezas = r['p'], r['p']['piezas']
    x, _, papel = next((y for y in piezas if y[2]), piezas[0])
    filas = ''.join(f'<li><a href="{r["paginas"].get(g["slug"]) or url(g["libros"][0][1])}"><span>{esc(y["titulo"])}</span><small>{esc(str(y["anio"]))}</small></a></li>' for y, g, _ in piezas[:HUB_CARD_BOOKS])
    ver = next((y for y, _, _ in piezas if y.get('asin')), None)
    libro = next((b for _, g, _ in piezas for _, b in g['libros'] if amazon_destination(b)), None)
    if ver:
        enlace, boton, que = f'{extras_amazon.AMAZON}/dp/{ver["asin"]}?tag={AUTHOR_TAG}', 'Ver en Prime Video', ver['titulo']
    elif libro:
        enlace, boton, que = amazon_destination(libro), 'Libro en Amazon', display_title(libro['titulo'])
    else:
        enlace, boton, que = amazon_author_destination({'nombre': r['books'][0]['autores'][0]}, r['books']), 'Libro en Amazon', r['books'][0]['titulo']
    buscable = ' '.join([p['nombre'], *dict.fromkeys(y['titulo'] for y, _, _ in piezas), *dict.fromkeys(q for _, _, q in piezas if q), *dict.fromkeys(b['titulo'] for b in r['books'])])
    return hub_card(r, p, oficios_libro.PANTALLA[p['oficio']]['base'], persona_photo(r, lazy), buscable, p['url'], enlace, (papel + ', ' if papel else '') + '«' + x['titulo'] + '»',
                    (f'{len(piezas)} {extras_amazon.que_son([y for y, _, _ in piezas])}',), persona_intro(p)[0],
                    books_html=f'<ul class="catalogue-hub-books" aria-label="Películas y series de {esc(p["nombre"])}">{filas}</ul>', buy_text=boton, amazon_label=f'{boton}: {que}')


PERSONA_HUB_SORTS = (('editorial', 'Último libro · más reciente primero'), ('destacados', 'Más destacados ahora'), ('nombre', 'Nombre · A–Z'))
PANTALLA_HUB_SORTS = (('editorial', 'Con más películas y series'), ('fecha_desc', 'Lo último · más reciente primero'), ('nombre', 'Nombre · A–Z'))
# Lo que cambia de un oficio a otro: singular, plural, título de la página y qué se encuentra en ella.
PERSONA_HUB = {
    'traductores': ('traductor', 'traductores', 'Traductores de libros al español', 'quién traduce los libros del catálogo, con todas sus obras y los autores con los que trabajan'),
    'ilustradores': ('ilustrador', 'ilustradores', 'Ilustradores de libros', 'quién ilustra los libros del catálogo, con todas sus obras y los autores con los que trabajan'),
    'narradores': ('voz', 'voces', 'Voces de audiolibros: narradores', 'quién pone voz a los audiolibros del catálogo, con todos los que narran y sus autores'),
    'actores': ('actor o actriz', 'actores y actrices', oficios_libro.PANTALLA['actores']['titulo'], 'con sus personajes'),
    'directores': ('director', 'directores', oficios_libro.PANTALLA['directores']['titulo'], 'con lo que han dirigido'),
    'musicos': ('músico', 'músicos', oficios_libro.PANTALLA['musicos']['titulo'], 'con sus bandas sonoras'),
}


def persona_hub_spec(oficio, data=None):
    """Lo propio del índice de un oficio (David, 01/01: «no sé por qué no lo haces como autores o catálogo»)."""
    pantalla = oficio in oficios_libro.PANTALLA
    o, (uno, muchos, titulo, que) = (oficios_libro.PANTALLA if pantalla else oficios_libro.OFICIOS)[oficio], PERSONA_HUB[oficio]
    todos = 'todas las' if oficio == 'narradores' else 'todos los'
    return {'key': oficio, 'hub_class': 'catalogue-authors-hub catalogue-oficio-hub', 'base': o['base'], 'noun_one': uno, 'noun_many': muchos, 'todos': todos,
            'crumb': o['muchos'], 'h1': o['muchos'], 'h2': ('Las ' if oficio == 'narradores' else 'Los ') + muchos, 'quiz': '', 'min_owners': 2, 'fechas': False,
            'lead': ('Solo salen quienes tienen al menos dos películas o series basadas en libros del catálogo. En la página de cada persona están todas, con los libros de los que salen.' if pantalla else
                     f'Solo salen quienes tienen al menos {oficios_libro.MIN_OBRAS} obras en el catálogo. En la página de cada persona están todas, con sus autores.')
                    + (' ¿Traduces? <a href="/recursos/traductor-autonomo-clientes-directos/">Cómo conseguir clientes directos</a>.' if oficio == 'traductores' else ''),
            'search_label': 'Buscar por nombre, película, serie o libro' if pantalla else 'Buscar por nombre, autor, título o ISBN',
            'search_placeholder': 'Nombre, película o libro' if pantalla else 'Nombre, autor o libro', 'title': titulo + ' | David Porto Díaz',
            'description': '{n} personas ' + ('con dos o más películas o series basadas en libros del catálogo, ' + que + ' y los libros de cada una.' if pantalla else 'en la lista: ' + que + '.'),
            'other_link': '<a class="text-action" href="/recomendaciones/autores/">Autores</a>', 'botones': oficios_enlaces(data, oficio) if data else '',
            'card': pantalla_card if pantalla else oficio_card, 'sorts': lambda rows: PANTALLA_HUB_SORTS if pantalla else PERSONA_HUB_SORTS, 'orden': 'score' if pantalla else '',
            'schema_item': lambda r: {'@type': r['nodo']['@type'], '@id': r['nodo']['@id'], 'name': r['name'], 'url': r['nodo']['url'],
                                      **{k: v for k, v in r['nodo'].items() if k == 'disambiguatingDescription'}}}


def persona_hub_rows(oficio, gente, data, autores):
    filas = pantalla_rows if oficio in oficios_libro.PANTALLA else oficio_rows
    return una_vez('filas-' + oficio, (gente, data, autores), lambda: filas(gente, data, autores, data_anchor(published_books(data))))


def render_personas_index(oficio, gente, data, template, autores, page_number=1):
    """Traductores, ilustradores, voces, reparto, dirección y música, con el mismo componente que los autores."""
    return render_hub_index(persona_hub_spec(oficio, data), persona_hub_rows(oficio, gente, data, autores), published_books(data), template, data, page_number)




def personas_index_files(oficio, gente, data, template, autores):
    """Las páginas del índice de un oficio y los ficheros con que el JS filtra, ordena y busca en él."""
    base = persona_hub_spec(oficio)['base']
    require(all(p['slug'] != 'pagina' for p in gente), f'Una persona con slug «pagina» chocaría con {base}pagina/N/')
    return {**{catalogue_page_url(n, base).lstrip('/') + 'index.html': render_personas_index(oficio, gente, data, template, autores, n) for n in range(1, personas_page_count(gente) + 1)},
            **hub_index_files(persona_hub_spec(oficio, data), persona_hub_rows(oficio, gente, data, autores))}


def personas_page_count(gente):
    return max(1, math.ceil(len(gente) / CATALOGUE_PAGE_SIZE))


def registry_entries(books):
    return [{"id": "reading-book-" + b["id"], "url": url(b), "label": b["titulo"], "shortLabel": b["titulo"], "type": "article", "territory": "recomendaciones", "parentId": "recommendations-hub", "hubId": "recommendations-hub", "discoverability": "secondary", "audience": ["reader"], "jobs": ["buscar-lecturas"], "sourceFile": url(b).lstrip('/') + 'index.html'} for b in books]


RETIRABLE = ('reading-book-', 'reading-author-', 'reading-publisher-', 'reading-saga-', 'reading-category-', 'reading-parecidos-', 'reading-pantalla-', 'reading-premio-', 'reading-interview-',
             'reading-page-autor-', 'reading-page-editorial-',  # reparto_workers.reglas_continuaciones las lleva a su ficha
             *(f'reading-{o["id"]}-' for o in {**oficios_libro.OFICIOS, **oficios_libro.PANTALLA}.values()))  # un oficio nuevo entra solo


# Ids que solo crea este builder: si ya no se generan, la entrada vieja se retira (retired_entries), no se arrastra.
# Un prefijo que falte deja la entrada sin página y tumba la carga (24/12: tres «parecidos» que salieron del piloto);
# tests/test_registro_idempotente.py exige que estén todos los del registro.
GENERATED_ID_PREFIXES = (*RETIRABLE, 'reading-index-', 'reading-page-', 'reading-genre-')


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


def render_map(original, books, authors=(), publishers=(), author_pages=1, publisher_index_pages=1, sagas=(), categories=(), author_continuations=(), launches=(), premiados=(), listas=(), saga_pages=1, paginas_personas=()):  # skipcq: PY-R1000
    """Bloque del catálogo en el mapa del sitio: listados paginados, editoriales, sagas y categorías.

    Ni libro a libro ni autor a autor: con 19 217 fichas el mapa pesaba 4 MB y pa11y lo agotaba en la carga del
    07/12. Cada ficha y cada autor se alcanzan por las páginas del catálogo y de autores, que el mapa enlaza todas;
    así el mapa crece con el número de páginas (1/CATALOGUE_PAGE_SIZE), no con el de libros.
    `authors` queda en la firma por compatibilidad con los llamadores; `author_continuations` son (autor, páginas) de
    las fichas de autor con más de una página, que se enlazan como las continuaciones de sello. `listas`: (rótulo,
    página) de los índices de personas y de adaptaciones; sus fichas se alcanzan por ellos."""
    del authors
    start, end = '<!-- reading-catalogue-map:start -->', '<!-- reading-catalogue-map:end -->'
    original = re.sub(re.escape(start) + r'[\s\S]*?' + re.escape(end) + r'\n?', '', original)
    if not books:
        return original
    continuation_links = ''.join(f'<li><a href="{catalogue_page_url(n)}">Catálogo: página {n}</a></li>' for n in range(2, math.ceil(len(books) / CATALOGUE_PAGE_SIZE) + 1))
    continuation_links += ''.join(f'<li><a href="{authors_page_url(n)}">Autores: página {n}</a></li>' for n in range(2, author_pages + 1))
    continuation_links += ''.join(f'<li><a href="{catalogue_page_url(n, PUBLISHERS_BASE)}">Editoriales: página {n}</a></li>' for n in range(2, publisher_index_pages + 1))
    continuation_links += ''.join(f'<li><a href="{catalogue_page_url(n, SAGAS_BASE)}">Sagas: página {n}</a></li>' for n in range(2, saga_pages + 1))
    continuation_links += ''.join(f'<li><a href="{catalogue_page_url(n, base)}">{rotulo}: página {n}</a></li>' for rotulo, base, paginas in paginas_personas for n in range(2, paginas + 1))
    continuation_links += ''.join(f'<li><a href="{publisher_page_url(p, n)}">{esc(p["nombre"])}: página {n}</a></li>' for p in publishers for n in range(2, publisher_page_count(p, books) + 1))
    continuation_links += ''.join(f'<li><a href="{author_page_url(a, n)}">{esc(a["nombre"])}: página {n}</a></li>' for a, pages in author_continuations for n in range(2, pages + 1))
    block = start + '<section class="directory-section"><h2>Libros recomendados</h2><p><a href="/recomendaciones/">Explorar el catálogo de lectura</a> · <a href="/recomendaciones/autores/">Autores</a> · <a href="/recomendaciones/editoriales/">Editoriales del catálogo</a> · <a href="' + PHOTO_CREDITS_URL + '">Créditos de las fotos de autores</a></p>'
    if continuation_links:
        block += '<details class="directory-reading-books"><summary>Ver todas las páginas del catálogo</summary><ul class="directory-list">' + continuation_links + '</ul></details>'
    con_libros = {book_publisher_slug(b) for b in books}
    publisher_links = ''.join(f'<li><a href="{publisher_url(p)}">{esc(p["nombre"])}</a></li>' for p in publishers if p['slug'] in con_libros and not publisher_is_thin(p, books, data_anchor(books)))
    if publisher_links:
        block += '<details class="directory-reading-books"><summary>Ver editoriales del catálogo</summary><ul class="directory-list">' + publisher_links + '</ul></details>'
    view_links = '<li><a href="' + WEEK_URL + '">Libros que salen esta semana</a></li>' + ''.join('<li><a href="' + FORMAT_PAGES[f]['url'] + '">' + esc(FORMAT_PAGES[f]['title']) + '</a></li>' for f in FORMAT_PAGES if format_page_books(books, f))
    view_links += ''.join(f'<li><a href="{ACCENT_BASE}{ACCENT_PAGES[k][0]}/">{ACCENT_PAGES[k][1]}</a></li>' for k in accent_slugs(books))
    if premiados:
        view_links += f'<li><a href="{premios_libros.BASE}">Premios literarios</a></li>'
    view_links += ''.join(f'<li><a href="{base}">{esc(rotulo)}</a></li>' for rotulo, base in listas)
    if launches:
        view_links += f'<li><a href="{LAUNCHES_BASE}">Próximos lanzamientos de libros</a></li>'
    view_links += ''.join(f'<li><a href="{LAUNCHES_BASE}{x}/">Próximos lanzamientos de {esc(LAUNCH_GENRES[x]["nombre"])}</a></li>' for x in launches)
    block += '<details class="directory-reading-books"><summary>Ver novedades y formatos</summary><ul class="directory-list">' + view_links + '</ul></details>'
    if sagas:
        block += '<details class="directory-reading-books"><summary>Ver sagas y su orden de lectura</summary><ul class="directory-list"><li><a href="' + SAGAS_BASE + '">' + SAGAS_NOMBRE + '</a></li>' + ''.join(f'<li><a href="{saga_url(s)}">{esc(s["nombre"])}</a></li>' for s in sagas) + '</ul></details>'
    if categories:
        block += ('<details class="directory-reading-books"><summary>Ver categorías de libros</summary><ul class="directory-list"><li><a href="' + CATEGORIES_BASE + '">Libros por categoría</a></li>'
                  + ''.join(f'<li><a href="{c["link"]}">{esc(c["title"])}</a></li>' for c in categories) + '</ul></details>')
    block += '</section>' + end + '\n'
    require('</main>' in original, 'Mapa del sitio sin main')
    return original.replace('</main>', block + '</main>', 1)


class _Fases:
    """Tiempo por fase de render_outputs (16/12): una línea por fase en stderr y, en CI, en el resumen del paso."""

    def __init__(self, nombre):
        self.nombre, self.filas = nombre, []
        self.inicio = self.ultimo = time.perf_counter()

    def marca(self, fase):
        ahora = time.perf_counter()
        self.filas.append((fase, ahora - self.ultimo))
        self.ultimo = ahora
        print(f'[{self.nombre}] {fase}: {self.filas[-1][1]:.1f} s', file=sys.stderr, flush=True)

    def cierra(self):
        total = time.perf_counter() - self.inicio
        print(f'[{self.nombre}] total: {total:.1f} s', file=sys.stderr, flush=True)
        resumen = os.environ.get('GITHUB_STEP_SUMMARY')
        if resumen:
            with open(resumen, 'a', encoding='utf-8', newline='\n') as fh:
                fh.write(f'### {self.nombre}: {total:.1f} s\n\n| fase | s |\n|---|---:|\n')
                fh.writelines(f'| {f} | {t:.1f} |\n' for f, t in self.filas)
                fh.write('\n')


def load_texts(root, data=None):
    """Carga los textos propios (fichas, autores, sellos, géneros) en sus tablas globales. render_outputs la llama;
    quien pinte una página suelta (tests de humo) también, para ver lo mismo que el build real (#2648). Con `data`
    (el catálogo) aplica además la retirada D4 de los bloques sin evidencia (retirar_sin_evidencia)."""
    OWN_TEXTS.clear()
    OWN_TEXTS.update(load_own_texts(root))
    RETIRADOS.clear()
    if data is not None:
        RETIRADOS.update(retirar_sin_evidencia(OWN_TEXTS, data, root))
    READER_REVIEWS.clear()
    READER_REVIEWS.update(load_reader_reviews(root))
    BOOK_PLACES.clear()
    BOOK_PLACES.update(lugares_libro.cargar(root, publishable_prose))
    AUTHOR_TEXTS.clear()
    AUTHOR_TEXTS.update(load_author_texts(root))
    PUBLISHER_TEXTS.clear()
    PUBLISHER_TEXTS.update(load_publisher_texts(root))
    SAGA_TEXTS.clear()
    SAGA_TEXTS.update(load_saga_texts(root))


def preparar_estado(root, data, books):
    """Textos, obras, categorías y sagas que usan las plantillas. Una sola función para el builder y sus pruebas: a mano,
    la prueba del catálogo se quedó sin las sagas (#3141) y dejó en rojo los contratos de main."""
    global OFFERS_SWEEP  # skipcq: PYL-W0603 - el barrido se fecha con las ofertas que quedan
    # El rótulo «Autopublicado» va aquí, solo al pintar: validate() lo usan también los que guardan el catálogo.
    reading_autopublicado.rotular(books)
    sin_audiolibros_de_otra_lengua(data['libros'])
    OFFERS_SWEEP = offers_sweep(books)
    load_texts(root, data)
    WORK_EDITIONS.clear()
    WORK_OF.clear()
    editions, work_of = load_works(root, books)
    WORK_EDITIONS.update(editions)
    WORK_OF.update(work_of)
    index_categories(data)
    EN_SAGA.clear()
    EN_SAGA.update({i: f'{nombre}|{puesto:04d}' for i, (nombre, _, puesto) in saga_index(data).items()})
    OTRAS_EDICIONES.clear()
    OTRAS_EDICIONES.update(otras_ediciones(books))
    DIGITAL_REPETIDO.clear()
    DIGITAL_REPETIDO.update(digitales_repetidos(books))


def fuente_enlazada(url_fuente, titulo):
    """Enlace de una fuente; si es una ficha de Amazon, como todos los nuestros: con el tag de afiliado y rel=sponsored."""
    rel = 'noopener noreferrer'
    if re.match(r'https://(www\.)?amazon\.(es|com)/', url_fuente):
        if 'tag=' not in url_fuente:
            url_fuente += ('&' if '?' in url_fuente else '?') + 'tag=' + AUTHOR_TAG
        url_fuente, rel = amazon_es(url_fuente), 'sponsored nofollow noopener noreferrer'
    return f'<a href="{esc(url_fuente)}" target="_blank" rel="{rel}">{esc(titulo)}{NEW_TAB}</a>'


class Salidas(MutableMapping):
    """{ruta: texto} con cada texto comprimido en un fichero temporal; en memoria solo queda dónde está cada uno.

    29/12: con 44.488 libros las ~86.000 páginas guardadas como texto llevaban el build a 12,8 GiB en una máquina de
    16 GB, y la carga de 4.242 libros la dejó sin memoria a media construcción (sin registro). El catálogo solo crece:
    nada que junte todas las páginas puede guardarlas como texto suelto."""

    def __init__(self, inicial=()):
        self._donde = {}
        self._fichero = tempfile.TemporaryFile()  # se borra solo al soltar el objeto
        self._fin = 0
        self.update(inicial)

    @staticmethod
    def comprime(texto):
        return zlib.compress(texto.encode('utf-8'), 1)

    def __setitem__(self, ruta, texto):
        self.pon_bloque(ruta, self.comprime(texto))

    def pon_bloque(self, ruta, bloque):
        """Guarda una página que ya viene de `comprime` (la pintó otro proceso)."""
        self._fichero.seek(self._fin)
        self._fichero.write(bloque)
        self._donde[ruta] = (self._fin, len(bloque))
        self._fin += len(bloque)

    def __getitem__(self, ruta):
        inicio, largo = self._donde[ruta]
        self._fichero.seek(inicio)
        return zlib.decompress(self._fichero.read(largo)).decode('utf-8')

    def __delitem__(self, ruta):
        del self._donde[ruta]

    def __contains__(self, ruta):  # sin esto, `in` descomprimiría la página
        return ruta in self._donde

    def __iter__(self):
        return iter(self._donde)

    def __len__(self):
        return len(self._donde)


def render_outputs(root, data):  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    """Every file this builder owns, as {relative path: text}; the publisher allowlist must admit them all."""
    fases = _Fases('render_outputs')
    books = validate(data, root)  # fija OFFERS_SWEEP y ROUTE_AGES
    fases.marca('validar')
    preparar_estado(root, data, books)
    authors = author_records(root)
    fases.marca('cargar textos, obras y autores')
    template = (root / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
    hub_ctx = hub_context(data, books)
    hubs = render_hub_pages(data, books, template, hub_ctx)
    outputs = Salidas({'recomendaciones/index.html': hubs[0], **catalogue_index_files(data, hub_ctx), **catalogue_card_files(hub_ctx, hubs), **catalogue_first_tap_files(hub_ctx, hubs), **catalogue_search_files(data, hub_ctx)})
    for number, page in enumerate(hubs[1:], start=2):
        outputs[catalogue_page_url(number).lstrip('/') + 'index.html'] = page
    fases.marca('hubs y portada')
    fallos = {}

    def pinta_libro(b):
        try:
            return url(b).lstrip('/') + 'index.html', Salidas.comprime(render_book(data, b, template)), None
        except ValidationError as exc:
            return exc.libro or b['id'], None, exc.regla or str(exc)

    for ruta, bloque, fallo in repartir(books, pinta_libro):
        if bloque is None:
            fallos[ruta] = fallo
        else:
            outputs.pon_bloque(ruta, bloque)
    if fallos:  # todos juntos: la carga los aparta de una vez, sin una vuelta por libro
        raise FichasSinPintar(fallos)
    fases.marca(f'fichas de libro ({len(books)})')
    names_with_books = {name for b in books for name in b['autores']}
    active_authors = [a for a in authors if a['nombre'] in names_with_books]
    anchor = data_anchor(books)
    require(all(a['slug'] != 'pagina' for a in active_authors), 'Un autor con slug «pagina» chocaría con /recomendaciones/autores/pagina/N/')
    author_counts = author_book_counts(books)
    libros_de = libros_por(books, 'por-autor', lambda b: b['autores'])
    author_pages_of = {a['slug']: author_pages_total(libros_de[a['nombre']], anchor) for a in active_authors}
    # El índice, los parecidos y el mapa llevan solo a los autores con algo que contar (author_is_thin).
    thin_authors = {a['slug'] for a in active_authors if author_is_thin(a, author_counts.get(a['nombre'], 0))}
    listed_authors = [a for a in active_authors if a['slug'] not in thin_authors]
    premiados = premios(data, active_authors, root)['paginas']

    def pinta_autor(tarea):
        a, number = tarea
        return author_page_url(a, number).lstrip('/') + 'index.html', Salidas.comprime(render_author(a, data, books, template, listed_authors, anchor, number))

    for ruta, bloque in repartir([(a, n) for a in active_authors for n in range(1, author_pages_of[a['slug']] + 1)], pinta_autor):
        outputs.pon_bloque(ruta, bloque)
    fases.marca(f'fichas de autor ({len(active_authors)}, {sum(author_pages_of.values())} páginas)')
    catalogue_publishers = all_publisher_records(root)
    author_pages = max(1, math.ceil(len(una_vez('filas-autores', (listed_authors, books, data, catalogue_publishers), lambda: author_rows(listed_authors, books, data, catalogue_publishers, data_anchor(books)))) / CATALOGUE_PAGE_SIZE))
    publisher_hub_rows = una_vez('filas-sellos', (catalogue_publishers, books, data), lambda: publisher_rows(catalogue_publishers, books, data, data_anchor(books)))
    publisher_index_pages = max(1, math.ceil(len(publisher_hub_rows) / CATALOGUE_PAGE_SIZE))
    saga_index_pages = max(1, math.ceil(len(amazon_sagas(data)) / CATALOGUE_PAGE_SIZE))
    charlas = entrevistas.load(root)
    outputs[entrevistas.BASE.lstrip('/') + 'index.html'] = render_interviews_page(data, template, [e for e in charlas if not e.get('ejemplo')])
    for e in charlas:
        outputs[entrevistas.BASE.lstrip('/') + e['slug'] + '/index.html'] = render_interview_page(template, e, *interview_links(e, active_authors, books, data))
    outputs[entrevista_paginas.GUIA.lstrip('/') + 'index.html'] = render_interview_guide(template)
    for number in range(1, author_pages + 1):
        outputs[authors_page_url(number).lstrip('/') + 'index.html'] = render_authors_index(listed_authors, books, template, data, number, catalogue_publishers)
    outputs.update(hub_index_files(author_hub_spec(), una_vez('filas-autores', (listed_authors, books, data, catalogue_publishers), lambda: author_rows(listed_authors, books, data, catalogue_publishers, data_anchor(books)))))
    fases.marca(f'índice de autores ({author_pages} páginas)')
    outputs[PHOTO_CREDITS_URL.lstrip('/') + 'index.html'] = render_photo_credits(active_authors, template)
    map_path = root / 'mapa-del-sitio/index.html'
    if map_path.exists():
        outputs['mapa-del-sitio/index.html'] = render_map(map_path.read_text(encoding='utf-8'), books, [a for a in authors if a['slug'] not in thin_authors], catalogue_publishers, author_pages, publisher_index_pages, amazon_sagas(data), category_pages(data, books), [(a, author_pages_of[a['slug']]) for a in active_authors if author_pages_of[a['slug']] > 1], launches=launch_slugs(data, books), saga_pages=saga_index_pages, paginas_personas=[(PANTALLA_NOMBRE, PANTALLA_BASE, personas_page_count(paginas_pantalla(data, root))), *((rotulo, base, personas_page_count({**oficios(data), **gente_pantalla(data)}[oficio])) for oficio, rotulo, base in oficios_con_lista(data))], premiados=premiados,
                                                           listas=[*([(PANTALLA_NOMBRE, PANTALLA_BASE)] if paginas_pantalla(data, root) else []), *((rotulo, base) for _, rotulo, base in oficios_con_lista(data)), ('Entrevistas', entrevistas.BASE), ('Guía para quienes hacen libros', entrevista_paginas.GUIA)])
    fases.marca('créditos y mapa')
    slugs_with_books = {book_publisher_slug(b) for b in books}
    require('pagina' not in slugs_with_books, 'Un sello con slug «pagina» chocaría con /recomendaciones/editoriales/pagina/N/')
    active_publishers = [p for p in catalogue_publishers if p['slug'] in slugs_with_books]
    publisher_pages = {p['slug']: publisher_page_count(p, books) for p in active_publishers}
    author_names = {a['nombre'] for a in authors}
    for p in active_publishers:
        for number in range(1, publisher_pages[p['slug']] + 1):
            outputs[publisher_page_url(p, number).lstrip('/') + 'index.html'] = render_publisher(p, data, books, template, author_names, active_authors, number)
    fases.marca(f'fichas de sello ({len(active_publishers)})')
    for number in range(1, publisher_index_pages + 1):
        outputs[catalogue_page_url(number, PUBLISHERS_BASE).lstrip('/') + 'index.html'] = render_publishers_index(catalogue_publishers, books, template, data, number)
    outputs.update(hub_index_files(publisher_hub_spec(), publisher_hub_rows))
    fases.marca(f'índice de sellos ({publisher_index_pages} páginas)')
    anchor_day = data_anchor(books)
    outputs[NEWS_FEED_PATH] = render_feed('Novedades de libros · David Porto Díaz', '/recomendaciones/', 'Últimos libros publicados en el catálogo, con ficha de edición.', books, anchor_day, NEWS_FEED_PATH)
    fases.marca('novedades por RSS')
    sagas = amazon_sagas(data)
    for saga in sagas:
        outputs[saga_url(saga).lstrip('/') + 'index.html'] = render_saga(saga, data, template)
    if sagas:
        require(all(s['slug'] != 'pagina' for s in sagas), 'Una saga con slug «pagina» chocaría con /recomendaciones/sagas/pagina/N/')
        for number in range(1, saga_index_pages + 1):
            outputs[catalogue_page_url(number, SAGAS_BASE).lstrip('/') + 'index.html'] = render_sagas_index(sagas, data, template, number)
        outputs.update(hub_index_files(saga_hub_spec(), saga_hub_rows(sagas, data)))
    # Una saga que baja de SAGA_MIN_ENTRIES deja de tener página: noindex y vuelta al catálogo, como los géneros.
    for stale in (root / SAGAS_BASE.strip('/')).glob('*/index.html'):
        if stale.relative_to(root).as_posix() not in outputs:
            outputs[stale.relative_to(root).as_posix()] = saga_redirect()
    fases.marca(f'sagas ({len(sagas)})')
    pilot = parecidos_piloto(data)
    by_id = {b['id']: b for b in books}
    for bid, picks in pilot.items():
        outputs[parecidos_url(by_id[bid]).lstrip('/') + 'index.html'] = render_parecidos(by_id[bid], picks, data, template)
    # Una ficha que sale del piloto deja su URL: noindex y vuelta a la ficha (o al catálogo si ya no está).
    by_slug = {b['slug']: b for b in books}
    for stale in (root / PARECIDOS_BASE.strip('/')).glob('*/index.html'):
        if stale.relative_to(root).as_posix() not in outputs:
            gone = by_slug.get(stale.parent.name)
            outputs[stale.relative_to(root).as_posix()] = parecidos_redirect(url(gone) if gone else '/recomendaciones/')
    fases.marca(f'parecidos ({len(pilot)})')
    en_pantalla = paginas_pantalla(data, root)
    for g in en_pantalla:
        outputs[g['url'].lstrip('/') + 'index.html'] = render_pantalla(g, data, template)
    if en_pantalla:
        outputs.update(pantalla_index_files(en_pantalla, data, template))
    for stale in (root / PANTALLA_BASE.strip('/')).glob('*/index.html'):
        if stale.relative_to(root).as_posix() not in outputs:
            outputs[stale.relative_to(root).as_posix()] = pagina_de_paso(PANTALLA_BASE if en_pantalla else '/recomendaciones/', PANTALLA_NOMBRE, 'Ver las demás obras')
    fases.marca(f'del libro a la pantalla ({len(en_pantalla)})')
    gente, autores_con_pagina = oficios(data), {a['nombre']: a for a in active_authors}
    for oficio, personas in gente.items():
        base = oficios_libro.OFICIOS[oficio]['base']
        for p in personas:
            outputs[p['url'].lstrip('/') + 'index.html'] = render_oficio(p, data, template, autores_con_pagina)
        if personas:
            outputs.update(personas_index_files(oficio, personas, data, template, autores_con_pagina))
        for stale in (root / base.strip('/')).glob('*/index.html'):
            if stale.relative_to(root).as_posix() not in outputs:
                outputs[stale.relative_to(root).as_posix()] = pagina_de_paso(base if personas else '/recomendaciones/', oficios_libro.OFICIOS[oficio]['muchos'], 'Ver la lista')
    reparto = gente_pantalla(data)
    for oficio, personas in reparto.items():
        base = oficios_libro.PANTALLA[oficio]['base']
        for p in personas:
            outputs[p['url'].lstrip('/') + 'index.html'] = render_persona_pantalla(p, data, template, autores_con_pagina)
        if personas:
            outputs.update(personas_index_files(oficio, personas, data, template, autores_con_pagina))
        for stale in (root / base.strip('/')).glob('*/index.html'):
            if stale.relative_to(root).as_posix() not in outputs:
                outputs[stale.relative_to(root).as_posix()] = pagina_de_paso(base if personas else '/recomendaciones/', oficios_libro.PANTALLA[oficio]['muchos'], 'Ver la lista')
    gente = {**gente, **reparto}
    for p in premiados:
        outputs[p['url'].lstrip('/') + 'index.html'] = render_premio(p, data, template)
    if premiados:
        outputs[premios_libros.BASE.lstrip('/') + 'index.html'] = render_premios_indice(premiados, data, template, root)
    for pattern in ('index.html', '*/index.html'):  # también el índice, si ya no queda ninguno con página
        for stale in (root / premios_libros.BASE.strip('/')).glob(pattern):
            if stale.relative_to(root).as_posix() not in outputs:
                outputs[stale.relative_to(root).as_posix()] = pagina_de_paso(premios_libros.BASE if premiados else '/recomendaciones/', 'Premios literarios', 'Ver la lista' if premiados else 'Ver los libros')
    fases.marca(f'oficios del libro y de la pantalla ({sum(map(len, gente.values()))})')
    categories_with_page = category_pages(data, books)
    for c in categories_with_page:
        outputs[c['link'].lstrip('/') + 'index.html'] = render_category(c, data, books, template, active_authors)
    if categories_with_page:
        outputs[CATEGORIES_BASE.lstrip('/') + 'index.html'] = render_categories_index(data, books, template)
    # Una categoría que baja de los mínimos (o pasa a tener género propio) deja de tener página: noindex y al catálogo.
    for pattern in ('index.html', '*/index.html', '*/*/index.html'):
        for stale in (root / CATEGORIES_BASE.strip('/')).glob(pattern):
            if stale.relative_to(root).as_posix() not in outputs:
                outputs[stale.relative_to(root).as_posix()] = category_redirect()
    fases.marca(f'categorías de Amazon ({len(categories_with_page)})')
    if week_page := render_week_page(books, data, template):
        outputs[WEEK_URL.lstrip('/') + 'index.html'] = week_page
    launches = [slug for slug in launch_slugs(data, books) if (page := render_launches(slug, books, data, template)) and outputs.update({f'{LAUNCHES_BASE.strip("/")}/{slug}/index.html': page}) is None]
    if launches:
        outputs[LAUNCHES_BASE.strip('/') + '/index.html'] = render_launches_hub(launches, books, data, template)
    for acento in accent_slugs(books):
        outputs[ACCENT_BASE.strip('/') + '/' + ACCENT_PAGES[acento][0] + '/index.html'] = render_accent(acento, books, data, template)
    outputs[MENU_PATH] = menu_libros(data, books, launches, en_pantalla)
    format_pages = {}
    for f in FORMAT_PAGES:
        if format_page_books(books, f):
            format_pages[f] = outputs[FORMAT_PAGES[f]['url'].lstrip('/') + 'index.html'] = render_hub(data, books, template, 1, hub_ctx, f)
    outputs[ICS_PATH] = render_release_ics(books)
    outputs[DEALS_PATH] = render_deals(books)
    outputs[OFFERS_STATE_PATH] = json.dumps({'schema_version': 1, 'comprobado': OFFERS_SWEEP}) + '\n'
    outputs.update(render_llms(data, books, active_authors, active_publishers, root))
    fases.marca('semana, ics, ofertas y llms')
    existing = root / 'recomendaciones/libros'
    orphans = [p for p in existing.glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/pagina').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/autores').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/autores/pagina').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/autores').glob('*/pagina/*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/editoriales').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/editoriales/pagina').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/sagas/pagina').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for o in (*oficios_libro.OFICIOS.values(), *oficios_libro.PANTALLA.values()) for p in (root / o['base'].strip('/') / 'pagina').glob('*/index.html') if p.relative_to(root).as_posix() not in outputs]
    orphans += [p for p in (root / 'recomendaciones/editoriales').glob('*/pagina/*/index.html') if p.relative_to(root).as_posix() not in outputs]
    fases.marca('huérfanas')
    require(not orphans, 'Hay fichas existentes fuera de los datos: revisar retirada/URL antes de eliminarlas. '
            f'Son {len(orphans)}: ' + ', '.join(p.relative_to(root).parent.as_posix() for p in orphans[:10]))
    # El registro versionado no entra en la huella de materializar: si solo cambia él, la caché de generados
    # devuelve el registro anterior. Un cambio a mano en el registro necesita tocar también una fuente.
    registry = json.loads((root / 'data/content-registry.json').read_text(encoding='utf-8'))
    previous = list(registry['entries'])
    registry['entries'] = registry_entries(books)
    registry['entries'] += [{'id': 'reading-author-' + a['slug'], 'url': author_url(a), 'label': a['nombre'], 'shortLabel': a['nombre'], 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': author_url(a).lstrip('/') + 'index.html', **({'searchIndex': False, 'sitemap': False} if a['slug'] in thin_authors else {})} for a in active_authors]
    registry['entries'] += [{'id': 'reading-publisher-' + p['slug'], 'url': publisher_url(p), 'label': p['nombre'], 'shortLabel': p['nombre'], 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': publisher_url(p).lstrip('/') + 'index.html', **({'searchIndex': False, 'sitemap': False} if publisher_is_thin(p, books, anchor) else {})} for p in active_publishers]
    registry['entries'] += [{'id': 'reading-index-' + key, 'url': '/recomendaciones/' + key + '/', 'label': label, 'shortLabel': label, 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'footerEligible': True, 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': 'recomendaciones/' + key + '/index.html'} for key, label in (('autores', 'Autores'), ('editoriales', 'Editoriales del catálogo'), ('entrevistas', 'Entrevistas'))]
    # La guía de las entrevistas es pública e indexable: va al sitemap y, por tanto, al registro (sin ella, check-navigation-coverage
    # falla con «sitemap route missing from registry», 31/12).
    registry['entries'].append({'id': 'reading-index-entrevistas-guia', 'url': entrevista_paginas.GUIA, 'label': entrevista_paginas.GUIA_TITULO, 'shortLabel': 'Guía de las entrevistas', 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['writer'], 'jobs': ['publicar-presentar'], 'sourceFile': entrevista_paginas.GUIA.lstrip('/') + 'index.html'})
    # Cada entrevista publicada (aprobada y no de ejemplo) va al sitemap: también al registro (01/01, alex-blau).
    registry['entries'] += [{'id': 'reading-interview-' + e['slug'], 'url': entrevistas.url(e), 'label': 'Entrevista a ' + e['nombre'], 'shortLabel': e['nombre'], 'type': 'article',
                             'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'],
                             'jobs': ['buscar-lecturas'], 'sourceFile': entrevistas.url(e).lstrip('/') + 'index.html'} for e in charlas if not e.get('ejemplo')]
    registry['entries'] += saga_registry_entries(sagas)
    if sagas:
        registry['entries'].append({'id': 'reading-index-sagas', 'url': SAGAS_BASE, 'label': SAGAS_NOMBRE, 'shortLabel': 'Sagas en orden', 'type': 'article', 'territory': 'recomendaciones',
                                    'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'],
                                    'sourceFile': SAGAS_BASE.lstrip('/') + 'index.html'})
    registry['entries'] += parecidos_registry_entries(pilot, by_id)
    registry['entries'] += pantalla_registry_entries(en_pantalla)
    registry['entries'] += oficio_registry_entries(gente)
    registry['entries'] += premios_registry_entries(premiados)
    registry['entries'] += category_registry_entries(categories_with_page)
    registry['entries'] += [{'id': 'reading-index-audiolibros-' + ACCENT_PAGES[k][0], 'url': ACCENT_BASE + ACCENT_PAGES[k][0] + '/', 'label': ACCENT_PAGES[k][1], 'shortLabel': ACCENT_PAGES[k][1],
                             'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary',
                             'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': ACCENT_BASE.lstrip('/') + ACCENT_PAGES[k][0] + '/index.html'} for k in accent_slugs(books)]
    if launches:
        registry['entries'].append({'id': 'reading-index-lanzamientos', 'url': LAUNCHES_BASE, 'label': 'Próximos lanzamientos de libros', 'shortLabel': 'Próximos lanzamientos', 'type': 'article',
                                    'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'],
                                    'jobs': ['buscar-lecturas'], 'sourceFile': LAUNCHES_BASE.lstrip('/') + 'index.html'})
    registry['entries'] += [{'id': 'reading-index-lanzamientos-' + slug, 'url': LAUNCHES_BASE + slug + '/', 'label': 'Próximos lanzamientos de ' + LAUNCH_GENRES[slug]['nombre'],
                             'shortLabel': 'Próximos: ' + LAUNCH_GENRES[slug]['nombre'], 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub',
                             'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'],
                             'sourceFile': LAUNCHES_BASE.lstrip('/') + slug + '/index.html'} for slug in launches]
    if week_page:
        registry['entries'] += [{'id': 'reading-index-novedades-semana', 'url': WEEK_URL, 'label': 'Libros que salen esta semana', 'shortLabel': 'Novedades de la semana', 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': WEEK_URL.lstrip('/') + 'index.html'}]
    registry['entries'] += [{'id': 'reading-index-formato-' + FORMAT_PAGES[f]['slug'], 'url': FORMAT_PAGES[f]['url'], 'label': FORMAT_PAGES[f]['h1'], 'shortLabel': FORMAT_PAGES[f]['name'], 'type': 'article', 'territory': 'recomendaciones', 'parentId': 'recommendations-hub', 'hubId': 'recommendations-hub', 'discoverability': 'secondary', 'audience': ['reader'], 'jobs': ['buscar-lecturas'], 'sourceFile': FORMAT_PAGES[f]['url'].lstrip('/') + 'index.html'} for f in format_pages]
    registry['entries'] += [{'id':f'reading-page-{n}','url':catalogue_page_url(n),'label':f'Libros recomendados: página {n}','shortLabel':f'Página {n}','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':catalogue_page_url(n).lstrip('/')+'index.html'} for n in range(2, max(1, math.ceil(len(books) / CATALOGUE_PAGE_SIZE)) + 1)]
    registry['entries'].append({'id':'reading-autores-creditos-fotos','url':PHOTO_CREDITS_URL,'label':'Créditos de las fotos de autores','shortLabel':'Créditos de fotos','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':PHOTO_CREDITS_URL.lstrip('/')+'index.html'})
    registry['entries'] += [{'id':f'reading-page-autores-{n}','url':authors_page_url(n),'label':f'Autores: página {n}','shortLabel':f'Autores · página {n}','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':authors_page_url(n).lstrip('/')+'index.html'} for n in range(2, author_pages + 1)]
    registry['entries'] += [{'id':f'reading-page-editoriales-{n}','url':catalogue_page_url(n, PUBLISHERS_BASE),'label':f'Editoriales: página {n}','shortLabel':f'Editoriales · página {n}','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':catalogue_page_url(n, PUBLISHERS_BASE).lstrip('/')+'index.html'} for n in range(2, publisher_index_pages + 1)]
    registry['entries'] += [{'id':f'reading-page-sagas-{n}','url':catalogue_page_url(n, SAGAS_BASE),'label':f'Sagas: página {n}','shortLabel':f'Sagas · página {n}','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':catalogue_page_url(n, SAGAS_BASE).lstrip('/')+'index.html'} for n in range(2, saga_index_pages + 1)]
    registry['entries'] += [{'id':f'reading-page-editorial-{p["slug"]}-{n}','url':publisher_page_url(p, n),'label':f'{p["nombre"]}: página {n}','shortLabel':f'{p["nombre"]} · página {n}','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':publisher_page_url(p, n).lstrip('/')+'index.html'} for p in active_publishers for n in range(2, publisher_pages[p['slug']] + 1)]
    registry['entries'] += [{'id':f'reading-page-autor-{a["slug"]}-{n}','url':author_page_url(a, n),'label':f'{a["nombre"]}: página {n}','shortLabel':f'{a["nombre"]} · página {n}','type':'article','territory':'recomendaciones','parentId':'recommendations-hub','hubId':'recommendations-hub','discoverability':'secondary','searchIndex':False,'sourceFile':author_page_url(a, n).lstrip('/')+'index.html'} for a in active_authors for n in range(2, author_pages_of[a['slug']] + 1)]
    registry['entries'] = merge_registry(previous, registry['entries'])
    outputs['data/content-registry.json'] = registro_contenido.serializar(registry)
    fases.marca('registro')
    fases.cierra()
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
        with cerrojo('build-reading-catalogue ' + ('--check' if args.check else '')):
            return _construir_y_comparar(args, root)
    except (ValidationError, ValueError, KeyError, TypeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        fallos = getattr(exc, 'fallos', None) or ({exc.libro: exc.regla or str(exc)} if getattr(exc, 'libro', None) else {})
        if fallos and os.environ.get(FALLOS_ENV):
            Path(os.environ[FALLOS_ENV]).write_text(json.dumps(fallos, ensure_ascii=False), encoding='utf-8', newline='\n')
        return 1


def _construir_y_comparar(args, root):
    data = catalogue_store.load(args.data or root / 'data/reading-catalogue.json')
    books, outputs = render_outputs(root, data)
    comparar = _Fases('comparar con disco')
    drift = []
    for rel, text in outputs.items():
        target = root / rel
        current = None if not target.exists() else (target.read_bytes().decode('utf-8') if rel.endswith('.ics') else target.read_text(encoding='utf-8'))
        if current != text:
            drift.append(rel)
            if not args.check:
                target.parent.mkdir(parents=True, exist_ok=True)
                (target.write_bytes(text.encode('utf-8')) if rel.endswith('.ics') else target.write_text(text, encoding='utf-8', newline='\n'))
    # Un trozo de tarjetas de más no es una página retirada: sobra porque hoy hay menos trozos, y se borra sin más.
    if not args.check:
        for target in (root / CATALOGUE_CARDS_DIR).glob('*.json'):
            if target.relative_to(root).as_posix() not in outputs:
                target.unlink()
    comparar.marca(f'{len(outputs)} archivos')
    comparar.cierra()
    require(not args.check or not drift, 'Catálogo desactualizado: ' + ', '.join(drift))
    print(f'Catálogo OK: {len(books)} libros publicados; {len(drift)} archivos {"pendientes" if args.check else "actualizados"}.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
