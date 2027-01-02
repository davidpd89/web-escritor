#!/usr/bin/env python3
"""Catálogo desde Amazon, en local: descargar → transformar → aplicar (cuarentena) → informe.

    python scripts/catalogo_amazon.py descargar [--peticiones 1500] [--profundidad 3]
    python scripts/catalogo_amazon.py transformar
    python scripts/catalogo_amazon.py aplicar
    python scripts/catalogo_amazon.py revisar       # foto de la BD y comparación con la anterior
    python scripts/catalogo_amazon.py todo          # las cuatro, una detrás de otra

Credenciales: AMAZON_CREATORS_CLIENT_ID / AMAZON_CREATORS_CLIENT_SECRET del entorno o de
`.env.local` (ignorado por git; se busca en este checkout y en el principal).

Nada se rechaza a ciegas: cada libro que no entra queda en `.local/catalogo/fallos.json` con su
motivo, agrupado, para corregir el MÉTODO (no el libro). La subida (commit/PR) es la última
comprobación, no la primera.

Los huecos que Amazon rellena más tarde (editorial, fecha, autoría…) no tiran el libro: van a
`.local/catalogo/pendientes.json` y la descarga de los días siguientes los vuelve a pedir con getItems.
Si tras el último reintento siguen sin llegar, pasan a `descartados.jsonl`. Lo que una norma deja fuera (otra edición,
idioma, autopublicado…) va con su motivo a `rechazados.json` y vuelve a probarse cuando caduca.

Los sellos grandes (Planeta, Random House…) llenan los 100 resultados de una búsqueda con preventas de
dentro de un año y nunca llegan a las novedades del mes. Por eso las altas se descubren por ISBN y por FECHA,
sin depender de qué sellos conozcamos: los listados por categoría de todostuslibros (CEGAL), en castellano y
ordenados por fecha de publicación, dan cada noche lo que sale de hoy−7 a hoy+30 (`semillas_fechas`); el
sitemap añade las altas sueltas (`semillas_ttl`). Todo va a la cola `.local/catalogo/semillas.json` y
`por_isbn` la resuelve empezando por la fecha más cercana a hoy. Los ISBN 978 se piden con getItems: su ISBN-10 es el ASIN del papel
(10 por petición, exacto; el mismo patrón que usan clientes públicos de PA-API). Los 979 no tienen ISBN-10 y
van en una búsqueda «isbn|isbn|…» de 10; si vuelve llena (10 resultados), lo que falta pudo quedar fuera por
el tope y se repite el mismo día en lotes de 5 sin gastar reintento.

`revisar` guarda una foto de los campos de cada libro publicado y la compara con la anterior: los
campos vaciados o los libros desaparecidos son regresión (código de salida 1).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from reading_amazon_market import (AMAZON_COVER_BASIS, FORMAT_ORDER, AccessDenied, BINDINGS, CreatorsPrices, NotFound, Unavailable,  # noqa: E402
                                   amazon_dict, amazon_list, api_cover_url, fetch_amazon_image,
                                   select_offers, store_prices)
from reading_amazon_radar import BOOKS_NODE, SPANISH  # noqa: E402
from fecha_cercana import lejana  # noqa: E402
from reading_ratings_refresh import isbn13, key  # noqa: E402
from reading_taxonomy import CHILD_IMPRINT, department_genre, node_audience, node_root, non_reading_reason  # noqa: E402
import reading_cover_store as cover_store  # noqa: E402
from reading_titles import proper_words, tidy_title, titulo_legible  # noqa: E402,F401
import reading_catalogue_store as catalogue_store  # noqa: E402

WORK = ROOT / '.local/catalogo'
SEARCH = 'https://creatorsapi.amazon/catalog/v1/searchItems'
NODES = 'https://creatorsapi.amazon/catalog/v1/getBrowseNodes'
ITEMS = 'https://creatorsapi.amazon/catalog/v1/getItems'
# Los hijos directos de Libros (599364031) son nodos técnicos («Shops», «Búsqueda avanzada»…); las materias
# de verdad cuelgan de «Categorías». Comprobado con la API real el 2026-11-06 (31 categorías).
CATEGORIES_NODE = '599365031'
# Categorías que no son lectura para el catálogo: se ahorran sus peticiones.
SKIP_NODES = {'calendarios y agendas', 'libros de texto', 'guias de estudio y repaso',
              'libros universitarios y de estudios superiores'}
RESOURCES = ['itemInfo.title', 'itemInfo.byLineInfo', 'itemInfo.contentInfo', 'itemInfo.classifications',
             'itemInfo.externalIds', 'browseNodeInfo.browseNodes',
             # Ancestros: «Paranormal» o «Militar» solos son ambiguos; con su rama (Juvenil > Novelas románticas)
             # no. Ranking de ventas para ordenar el fondo; productInfo trae releaseDate cuando falta publicationDate.
             'browseNodeInfo.browseNodes.ancestor', 'browseNodeInfo.websiteSalesRank', 'itemInfo.productInfo',
             'offersV2.listings.price', 'offersV2.listings.condition', 'offersV2.listings.availability',
             'offersV2.listings.dealDetails', 'offersV2.listings.type',
             # Cubierta de la edición: sin pedirla, cada libro nuevo salía con la tipográfica (08/11).
             'images.primary.large']
# Nodos que no dicen nada del libro: no son materia.
GENERIC_NODES = {'libros', 'categorias', 'books', 'tienda kindle', 'ebooks kindle', 'literatura y ficcion',
                 'libros en espanol', 'libros en idiomas extranjeros', 'novedades', 'mas vendidos',
                 # Raíces internas de Amazon: salían en los 113 libros sin materia de la tanda de semillas del 2026-11-06.
                 'special features stores', 'self service', 'arborist merchandising root', 'featured categories',
                 # Literaturas por región: dicen de dónde es el autor, no qué se lee; deciden los nodos hermanos.
                 'literatura britanica e irlandesa', 'literatura europea', 'literatura mundial',
                 'britanica e irlandesa', 'europea'}
# Nodos de escaparate de Amazon (idioma, formato, tienda de un sello…): ocupaban las tres plazas de materia
# y acababan como «temas» del catálogo («Libros en castellano» en 2258 de 4551 candidatos).
STORE_NODES = re.compile(r'^(?:libros en (?:castellano|espanol|ingles|catalan|gallego|euskera|valenciano|frances|'
                         r'aleman|italiano|portugues|otros idiomas|idiomas extranjeros)$|'
                         r'libros (?:excepto|fisicos|estructurados)\b|tienda\b|ficcion por genero$|'
                         r'(?:no )?ficcion$|consulta$|dia de las librerias$|promocion\b|botiga\b|'
                         r'(?:espanol|ingles|catalan|frances|aleman|italiano|portugues)$|regular stores$|'
                         r'[0-9a-f]{8} [0-9a-f]{4} [0-9a-f]{4} )')  # nodos internos con nombre de UUID
# Nodos que solo se entienden con su padre.
NODE_ALIASES = {'literaria': 'Ficción literaria'}
# Taxonomía cerrada: un nodo de Amazon solo da materia si está aquí. El valor es una materia que el catálogo ya
# clasifica (GENRES del pipeline) o un tema fijo («Religión y espiritualidad» → tema-religion-y-espiritualidad).
# El resto de nodos van a palabras clave: las reglas de reading_taxonomy pueden añadir sus categorías cerradas,
# pero ningún nodo nuevo crea una página «tema-» (431 temas finos por 1000 libros, medido el 2026-11-06).
AMAZON_SUBJECTS = {
    'Narrativa contemporánea': ['ficcion contemporanea', 'ficcion literaria', 'novelas y ficcion literaria',
                                'mujer contemporanea', 'ficcion femenina', 'saga familiar', 'multigeneracional',
                                'biografico y autoficcion'],
    'Aventuras': ['accion y aventura', 'accion y aventuras'],
    'Fantasía': ['fantasia', 'fantasia oscura', 'fantasia epica', 'dragones y criaturas miticas', 'magos y brujas',
                 'dragones, unicornios y criaturas mitologicas'],
    'Cómic y novela gráfica': ['comics y novelas graficas', 'comics, manga y novelas graficas', 'manga', 'shonen',
                               'shojo', 'seinen', 'superheroes', 'como crear comics y manga'],
    'Biografías y memorias': ['hechos reales', 'biografias y autobiografias', 'biografias, diarios y hechos reales', 'diarios y cartas',
                              'actores y artistas'],
    'Poesía': ['poesia'],
    'Filosofía': ['filosofia', 'etica'],
    'Historia': ['arqueologia', 'historia', 'historia del siglo xx y xxi', 'edad moderna hasta el siglo xx', 'historia social y cultural',
                 'antigua y clasica', 'antiguedad', 'historia militar'],
    'Psicología': ['psicologia', 'neurociencia'],
    'Novela histórica': ['novela historica', 'ficcion historica', 'historico'],
    'Ensayo': ['sociedad y ciencias sociales', 'sociedad y cultura', 'ensayos', 'ensayos y correspondencia', 'historia, teoria literaria y critica', 'historia y critica',
               'periodismo', 'sociologia', 'estudios de genero', 'estudios de medios',
               'lengua, linguistica y redaccion', 'linguistica', 'gramatica', 'retorica y oratoria',
               ],
    'Guías y referencia': ['enciclopedias y obras de consulta', 'diccionarios', 'diccionarios y referencia'],
    'Clásicos': ['ficcion clasica', 'clasicos'],
    'Misterio': ['novela negra', 'misterio', 'thrillers policiacos', 'thriller y suspense', 'thrillers psicologicos', 'suspense',
                 'misterio, thriller y suspense', 'misterios y detectives', 'detectives amateurs', 'investigadores privados'],
    'Terror': ['terror', 'fantasmas', 'monstruos'],
    'Romance': ['romance', 'romantica', 'romantico', 'novelas romanticas', 'novelas de amor contemporaneas', 'comedia romantica',
                'romance oscuro'],
    'Ciencia ficción': ['ciencia ficcion'],
    'Relatos': ['colecciones de cuentos cortos', 'relatos breves', 'historias cortas', 'antologias'],
    'Cocina': ['cocina, bebida y hospitalidad', 'cocina'],
    'Autoayuda': ['desarrollo personal y autoayuda', 'autoestima y amor propio', 'emociones y sentimientos'],
    'Familia y crianza': ['familia y relaciones', 'vida familiar', 'para padres'],
    'Salud': ['bienestar y vida sana', 'medicina preventiva', 'salud publica', 'medicina alternativa'],
    'Economía': ['empresa, estrategia y gestion', 'economia', 'industria y sectores economicos'],
    'Ciencia': ['ciencias de la tierra', 'biologia', 'ciencias, tecnologia y medicina', 'ciencias informaticas'],
    'Tiempo libre': ['deportes y aire libre', 'baloncesto', 'hogar, manualidades y estilos de vida', 'artesania, artes decorativas y manualidades',
                     'juegos y adivinanzas', 'futbol'],
    'Religión y espiritualidad': ['cristianismo', 'religion', 'teologia y filosofia de la religion'],
    'Derecho': ['derecho internacional', 'derecho', 'jurisprudencia', 'derecho publico', 'derecho privado', 'procesos y practica legal'],
    'Poder y política': ['politica', 'estructuras y procesos politicos', 'ideologias politicas', 'teoria politica',
                         'relaciones internacionales y globalizacion', 'libertad y seguridad'],
    'Viajes': ['guias turisticas', 'literatura de viaje'],
    'Arte y diseño': ['arte y fotografia', 'fotografia y video', 'pintura', 'arquitectura', 'dibujo', 'grafitis y arte callejero', 'diseno y moda', 'ilustracion', 'musica', 'artes escenicas', 'teatro'],
    'Infantil': ['infantil'],
    'Novela juvenil': ['juvenil'],
}
# Departamentos y ramas anchas: solo cuando ningún nodo más concreto da materia. El 25/12 unos 170 libros de una carga
# («Humor», «Salud, familia y desarrollo personal», «Mente, cuerpo y espiritualidad»…) se quedaban fuera de la web por no
# tener dónde ponerlos. Los géneros son los de reading_taxonomy.DEPARTMENT_GENRES, que ya clasifica así los publicados.
BROAD_SUBJECTS = {key(node): subject for node, subject in {
    'Humor': 'Humor', 'Humor y sátira': 'Humor', 'Ficción cómica': 'Humor', 'Erótica': 'Romance',
    'Libros de literatura y ficción erótica': 'Romance', 'Policíaca, negra y suspense': 'Misterio',
    'Economía y empresa': 'Economía', 'Salud, familia y desarrollo personal': 'Autoayuda',
    'Mente, cuerpo y espiritualidad': 'Religión y espiritualidad', 'Libros y guías de viaje': 'Viajes',
    'Informática, internet y medios digitales': 'Guías y referencia',
}.items()}
STUDY_NODES = re.compile(r'^(?:libros de texto|libros universitarios|guias de estudio)')


def broad_subjects(nodes):
    """Materia del departamento para un libro sin otra; nada si es material de estudio (va a revisión, como antes)."""
    keys = [key(n) for n in nodes]
    if any(STUDY_NODES.match(k) for k in keys):
        return []
    return list(dict.fromkeys(BROAD_SUBJECTS[k] for k in keys if k in BROAD_SUBJECTS))


# Un ensayo o una guía de sello general que Amazon solo tiene en la rama universitaria (Penguin Bolsillo, Aguilar,
# Gestión 2000: 26/12). El manual de estudio de verdad ya lo ha parado antes non_reading_reason.
UNIVERSITY = key('Libros universitarios y de estudios superiores')
UNIVERSITY_SUBJECTS = {key(rama): materia for rama, materia in {
    'Negocios y finanzas': 'Economía', 'Medicina y ciencias de la salud': 'Salud', 'Educación': 'Ensayo',
    'Ciencias sociales': 'Ensayo', 'Humanidades': 'Ensayo', 'Derecho': 'Derecho', 'Ciencias': 'Ciencia',
    'Informática': 'Guías y referencia', 'Ingeniería': 'Ciencia'}.items()}


def materia_de_estudio(rutas, publisher):
    """Último recurso: la rama universitaria dice la materia; «Libros de texto» a secas en un sello infantil es un libro
    infantil (Peppa Pig en Beascoa). Lo demás sigue yendo a revisión."""
    partes = [[key(p) for p in r.split(' > ')] for r in rutas or ()]
    hechas = [UNIVERSITY_SUBJECTS[p[1]] for p in partes if len(p) > 1 and p[0] == UNIVERSITY and p[1] in UNIVERSITY_SUBJECTS]
    if not hechas and partes and (CHILD_IMPRINT.search(key(publisher)) or key(publisher) == 'beascoa'):
        return ['Infantil']
    return list(dict.fromkeys(hechas))


def materia_de_rutas(rutas):
    """Materia por las categorías de Amazon, con el mismo traductor que da género a los libros ya publicados
    (reading_taxonomy.department_genre). «Consulta» sola no dice de qué va el libro y el material de estudio va a revisión."""
    from reading_intake_pipeline import GENRES
    rutas = [r for r in rutas or () if key(r) != 'consulta' and not any(STUDY_NODES.match(key(p)) for p in r.split(' > '))]
    genero = department_genre(rutas)
    return [next(nombre for ident, nombre in GENRES.values() if ident == genero)] if genero in {i for i, _ in GENRES.values()} else []


SUBJECT_OF_NODE = {key(node): subject for subject, nodes in AMAZON_SUBJECTS.items() for node in nodes}
# Encuadernaciones de papel que el mapa común no conoce: el libro de cartón infantil (79 en la descarga del
# 2026-11-06), el de tela, el de espiral y el grapado se compran igual que una tapa dura o blanda. «Libro» a secas
# no dice el formato y sigue fuera; los libros de texto también (no son lectura del portal).
PRINT_BINDINGS = {'libro de carton': 'tapa-dura', 'libro de tela': 'tapa-dura', 'tapa blanda reforzada': 'tapa-blanda',
                  'encuadernacion en espiral': 'tapa-blanda', 'grapado': 'tapa-blanda'}
AUTHOR_ROLES = {'autor', 'author', 'autora'}
COVER_BASIS = 'Portada tipográfica propia generada con los datos bibliográficos; no reproduce la cubierta editorial'
# Preferencia de edición = el orden común de formatos (reading_amazon_market.FORMAT_ORDER). Era una lista propia sin
# «bolsillo» y, desde que el bolsillo es su propio formato (#2647), una obra con bolsillo tumbaba todas las altas del
# lote (carga 51287535531, 23/12: ValueError: 'bolsillo' is not in list).
EDITION_PREFERENCE = list(FORMAT_ORDER)
# Huecos que Amazon suele rellenar días después del alta (sobre todo en «próximamente»): el libro no se
# descarta, se vuelve a pedir con getItems a 1, 2, 4, 8, 16 y 30 días hasta que llega el campo.
RETRYABLE = ('sin materia', 'sin título', 'sin autoría', 'sin editorial', 'sin fecha de publicación', 'encuadernación: vacía',
             'sin idioma y con ISBN extranjero', 'error inesperado')
# Un resultado de Amazon con una forma que el código no espera (tipo cambiado, campo que falta) aparta ese ASIN, no la
# carga: va a la cola con los demás reintentables y, si el fallo sigue, se descarta como cualquier otro (R2-01 GPT, 26/11).
UNEXPECTED = (AttributeError, IndexError, KeyError, TypeError, ValueError)
ASIN = re.compile(r'[A-Za-z0-9]{1,20}')
RETRY_DAYS = (1, 2, 4, 8, 16, 30)


# ---------------------------------------------------------------- entorno

def load_env():
    """Lee .env.local (este checkout o el principal) sin pisar lo que ya trae el entorno."""
    candidates = [ROOT / '.env.local']
    try:
        common = subprocess.run(['git', 'rev-parse', '--git-common-dir'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        candidates.append((ROOT / common).resolve().parent / '.env.local')
    except (OSError, subprocess.CalledProcessError):
        pass
    for path in candidates:
        if not path.is_file():
            continue
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            match = re.match(r'\s*(?:export\s+)?([A-Z][A-Z0-9_]*)\s*=\s*(.*)$', line)
            if match and match.group(1) not in os.environ:
                os.environ[match.group(1)] = match.group(2).strip().strip('"').strip("'")


# Un cliente por tag para toda la ejecución (caso 5 de la ronda 2 GPT, 25/11): cada fase creaba el suyo y el
# cortacircuitos volvía a cero, así que con Creators caído cada fase repetía sus CORTE caídas con reintentos.
# Compartirlo también reutiliza el token y el ritmo de 1,1 s entre peticiones.
_CLIENTES = {}


def provider(tag):
    load_env()
    client, secret = (os.getenv(k, '').strip() for k in ('AMAZON_CREATORS_CLIENT_ID', 'AMAZON_CREATORS_CLIENT_SECRET'))
    if not client or not secret:
        raise SystemExit('Faltan AMAZON_CREATORS_CLIENT_ID / AMAZON_CREATORS_CLIENT_SECRET en el entorno o en .env.local')
    clave = (client, secret, tag)
    if clave not in _CLIENTES:
        _CLIENTES[clave] = CreatorsPrices(client, secret, tag)
    return _CLIENTES[clave]


def read_json(path, default=None):
    return json.loads(Path(path).read_text(encoding='utf-8')) if Path(path).exists() else default


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def config():
    cfg = read_json(ROOT / 'data/reading-intake-config.json')
    return cfg['amazon_partner_tag'], cfg.get('amazon_catalogo', {})


# ---------------------------------------------------------------- 1. descargar

def search(prov, tag, node, page):
    return prov.post(SEARCH, {'marketplace': 'www.amazon.es', 'partnerTag': tag, 'searchIndex': 'Books',
                              'browseNodeId': node, 'sortBy': 'NewestArrivals', 'itemCount': 10, 'itemPage': page,
                              'availability': 'IncludeOutOfStock', 'condition': 'New', 'currencyOfPreference': 'EUR', 'resources': RESOURCES}, prov.headers())


def node_children(prov, tag, node):
    payload = prov.post(NODES, {'marketplace': 'www.amazon.es', 'partnerTag': tag, 'browseNodeIds': [node],
                                'resources': ['browseNodes.children']}, prov.headers())
    result = amazon_dict(payload.get('browseNodesResult') or payload.get('browseNodeResult'))
    out = []
    for item in amazon_list(result.get('browseNodes')):
        for child in amazon_list(amazon_dict(item).get('children')):
            child = amazon_dict(child)
            ident = str(child.get('id', ''))
            if re.fullmatch(r'\d+', ident):
                out.append((ident, child.get('displayName') or child.get('contextFreeName') or ''))
    return out


def isbn10(isbn):
    """ISBN-13 978 → ISBN-10, que en Amazon es el ASIN del libro en papel. Los 979 no tienen."""
    if not (isbn and len(isbn) == 13 and isbn.startswith('978') and isbn.isdigit()):
        return None
    body = isbn[3:12]
    check = (11 - sum((10 - i) * int(d) for i, d in enumerate(body)) % 11) % 11
    return body + ('X' if check == 10 else str(check))


# ---------------------------------------------------------------- semillas por ISBN

def seeds_path():
    return WORK / 'semillas.json'


SPLIT_AFTER, DROP_AFTER = 2, 4  # errores seguidos de un lote: se pregunta suelto / se descarta


def semillas_ttl(get, day, known, files=2):
    """Altas nuevas del sitemap de todostuslibros → cola de semillas. Se recuerdan los ISBN de cada fichero
    leído (no una posición): si el sitemap se reordena o se reescribe, entra solo lo que no se había visto.
    Tampoco vuelve lo ya descartado."""
    from reading_ttl_source import LOC, SITEMAP_INDEX, sitemap_children, url_isbn
    state = read_json(seeds_path(), {})
    queue = state.setdefault('cola', {})
    state.pop('leidos', None)  # formato anterior (posición por fichero)
    seen = {i for isbns in state.get('vistos', {}).values() for i in isbns} | discarded_isbns()
    current, added = {}, 0
    for url in reversed(sitemap_children(get(SITEMAP_INDEX), files)):  # del más antiguo al más nuevo
        isbns = [i for i in (url_isbn(u) for u in LOC.findall(get(url))) if i]
        for isbn in isbns:
            if isbn not in known and isbn not in queue and isbn not in seen:
                queue[isbn] = {'primera': day, 'intentos': 0, 'siguiente': day, 'fuente': 'todostuslibros'}
                added += 1
        current[url] = sorted(set(isbns))
    state['vistos'] = current  # solo los ficheros vigentes: el estado no crece sin límite
    write_json(seeds_path(), state)
    return added


# robots.txt de todostuslibros veta /busquedas pero no /categoria/: los listados de categoría filtran por idioma
# y ordenan por fecha de publicación (60 libros por página). La tarjeta no trae la fecha; la ficha (permitida)
# sí: con la última de cada página se sabe hasta qué día llega y dónde parar. Medido el 2026-11-07: infantil,
# próximas → 9/11 en la página 1, 13/11 en la 3; novedades → 5/11, 2/11, 26/10 en las páginas 1, 2 y 5.
TTL_HOST = 'https://www.todostuslibros.com'
TTL_CATEGORIES = (  # las 22 de primer nivel de /categorias/
    'ficcion_3', 'infantil-y-juvenil_6', 'comic-y-manga_23', 'biografias-y-estudios-literarios_26',
    'historia-y-arqueologia_5', 'desarrollo-personal-y-relaciones_17', 'mente-cuerpo-y-espiritu_14',
    'sociedad-y-ciencias-sociales_12', 'filosofia-y-religion_9', 'economia-y-empresa_11', 'artes_24',
    'estilos-de-vida-y-aficiones_7', 'deportes-y-ocio-al-aire-libre_15', 'matematicas-y-ciencias_21',
    'ciencias-de-la-tierra-y-medioambiente_8', 'medicina-y-veterinaria_27', 'informatica-y-computacion_2',
    'lingueistica-e-idiomas_22', 'derecho_18', 'consulta-interdisciplinar_16',
    'ingenieria-industria-agricultura-y-transportes_25', 'libros-de-texto-manuales-y-material-educativo_19')
TTL_LISTINGS = (('proximas_apariciones', 'asc'), ('novedades', 'desc'))  # de hoy hacia el futuro / el pasado
TTL_CARD_ISBN = re.compile(r'data-gtm-isbn="([\d-]+)"')
TTL_CARD_LINK = re.compile(r'href="(https://www\.todostuslibros\.com/libros/[^"]+)"')
TTL_STOP_AFTER_ERRORS = 5
TTL_LISTING_TRIES = 2  # fallos de un listado en una pasada antes de dejarlo para la siguiente


def ttl_listing_url(category, mode, order, page):
    return f'{TTL_HOST}/categoria/{category}?{mode}=true&idiomas%5B%5D=spa&sort=publication-date+{order}&page={page}'


def fechas_conocidas(libros, listados):
    """{isbn13: fecha de salida} de lo que ya tenemos en casa: las fichas del catálogo y lo que el Edge lector vio en los
    listados de Amazon (amazon-listados.json). semillas_fechas no pide la ficha de todostuslibros de esos ISBN."""
    fechas = {i: f for i, row in (listados or {}).items() if isinstance(row, dict) and (f := dia_valido(row.get('fecha')))}
    for libro in libros or ():
        fecha = dia_valido(libro.get('fecha_publicacion'))
        if fecha and libro.get('isbn13'):
            fechas[libro['isbn13']] = fecha  # la del catálogo manda: es la que la web publica
    return fechas


def semillas_fechas(get, day, known, max_requests=300, ahead=30, back=7, pause=1.0, conocidas=None):
    """Novedades y próximas apariciones en castellano de todostuslibros → cola de semillas con su `fecha`.
    Por rondas (la página 1 de cada listado antes que la 2 de ninguno): si el cupo se acaba, lo que queda sin
    leer es lo más lejano. Cada listado para al salir de [hoy−back, hoy+ahead], al vaciarse o al repetirse.
    Una vez al día: los lotes siguientes de la misma noche ya encuentran la cola hecha.

    02/01/2027: un listado que falla no es un listado terminado. Se reintenta una vez en la misma pasada y, si sigue sin
    responder (o el sitio cae, o se acaba el cupo), queda en `pendientes` por la página en la que iba: la siguiente llamada
    del mismo día sigue solo con esos, dentro del cupo diario `max_requests`. Al día siguiente se empieza de nuevo por la
    página 1, que cubre también lo que quedó.

    24/12 (run 51485895680): 1036 peticiones, 504 listados y ~532 fichas solo para leer la fecha de la última tarjeta.
    Con `conocidas` (fechas_conocidas) esa fecha sale de casa si el ISBN ya está en el catálogo o en los listados de
    Amazon, y la pausa de 1 s cuenta desde la petición anterior, no desde su respuesta: el mismo ritmo, sin esperar dos
    veces."""
    from reading_ttl_source import ttl_publication_date, url_isbn
    conocidas = conocidas or {}
    state = read_json(seeds_path(), {})
    hoy = state.get('fechas', {})
    if hoy.get('dia') != day:
        hoy = {}
    elif not hoy.get('pendientes') or hoy['peticiones'] >= max_requests:
        return {k: v for k, v in hoy.items() if k != 'pendientes'} | {'ya_leidas_hoy': True}
    queue = state.setdefault('cola', {})
    discarded = discarded_isbns()
    today = date.fromisoformat(day)
    first, last = (today - timedelta(days=back)).isoformat(), (today + timedelta(days=ahead)).isoformat()
    # `cota`: la fecha donde empieza la página (hoy en la primera; después, la última de la anterior). Es la
    # más cercana a hoy de todo lo que trae, y la que ordena su resolución en Amazon: la página 1 de «próximas»
    # (del 7 al 11/11) va antes que una de «novedades» que llega del 4 al 2/11.
    jobs = [dict(job) for job in hoy.get('pendientes', ())] or [
        {'categoria': c, 'modo': m, 'orden': o, 'pagina': 1, 'antes': None, 'cota': day}
        for c in TTL_CATEGORIES for m, o in TTL_LISTINGS]
    todos, aparte, fallos = [dict(job) for job in jobs], [], {}
    used, pages = hoy.get('peticiones', 0), hoy.get('paginas', 0)
    added, dated, from_home = hoy.get('nuevas', 0), hoy.get('fechadas', 0), hoy.get('fechas_de_casa', 0)
    errors, streak = list(hoy.get('errores', ())), 0
    last_start = None

    def fetch(url):
        nonlocal used, streak, last_start
        if last_start is not None and pause:
            time.sleep(max(0.0, pause - (time.monotonic() - last_start)))  # un visitante educado: una petición por segundo
        last_start = time.monotonic()
        used += 1
        try:
            document = get(url)
        except (OSError, ValueError) as exc:
            streak += 1
            errors.append(f'{url[len(TTL_HOST):][:90]}: {str(exc)[:80]}')
            return None
        streak = 0
        return document

    while jobs and used < max_requests and streak < TTL_STOP_AFTER_ERRORS:
        for job in list(jobs):
            if used >= max_requests or streak >= TTL_STOP_AFTER_ERRORS:
                break
            document = fetch(ttl_listing_url(job['categoria'], job['modo'], job['orden'], job['pagina']))
            if document is None:  # no respondió: no se sabe si hay más, así que no está terminado
                clave = (job['categoria'], job['modo'])
                fallos[clave] = fallos.get(clave, 0) + 1
                if fallos[clave] >= TTL_LISTING_TRIES:
                    jobs.remove(job)
                    aparte.append(job)
                continue
            isbns = list(dict.fromkeys(i for i in (isbn13(v.replace('-', '')) for v in
                                                   TTL_CARD_ISBN.findall(document or '')) if i))
            if not isbns or isbns == job['antes']:  # final del listado (o la web repite la última página)
                jobs.remove(job)
                continue
            pages += 1
            stamp = None
            for link in list(dict.fromkeys(TTL_CARD_LINK.findall(document)))[::-1][:2]:  # última tarjeta (o penúltima)
                stamp = conocidas.get(url_isbn(link))
                if stamp:
                    from_home += 1
                    break
                if used >= max_requests:
                    break
                stamp = ttl_publication_date(fetch(link) or '')
                if stamp:
                    break
            for isbn in isbns:
                if isbn in known or isbn in discarded:
                    continue
                row = queue.get(isbn)
                if row is None:
                    row = queue[isbn] = {'primera': day, 'intentos': 0, 'siguiente': day, 'fuente': 'todostuslibros-fechas'}
                    added += 1
                if not dia_valido(row.get('fecha')) or abs(date.fromisoformat(job['cota']) - today) < abs(date.fromisoformat(row['fecha']) - today):
                    row['fecha'] = job['cota']
                    dated += 1
            if stamp and (stamp > last if job['orden'] == 'asc' else stamp < first):
                jobs.remove(job)  # la página ya sale de la ventana: la siguiente quedaría entera fuera
            else:
                job['pagina'], job['antes'] = job['pagina'] + 1, isbns
                if stamp:
                    job['cota'] = stamp
    pendientes = jobs + aparte
    if not pages and not pendientes:  # 22 categorías sin una sola tarjeta: bloqueo o cambio de la web, no un día sin libros
        pendientes = todos
        errors.append('ningún listado trajo tarjetas')
    state['fechas'] = {'dia': day, 'peticiones': used, 'paginas': pages, 'nuevas': added, 'fechadas': dated,
                       'fechas_de_casa': from_home,
                       'ventana': [first, last], 'listados_sin_terminar': len(pendientes), 'errores': errors[-5:],
                       'pendientes': pendientes}
    write_json(seeds_path(), state)
    return {k: v for k, v in state['fechas'].items() if k != 'pendientes'}


# P10-5 (19/12): «presencia en listas» de todostuslibros. /mas_vendidos (permitido por robots) da el Top ~99 semanal de
# las librerías CEGAL con ISBN en cada tarjeta y la semana en el texto («Del 07/12/2026 al 14/12/2026»). Se guarda una
# foto por semana en el estado de la carga (rama catalogo-estado, fuera de las fichas) para un bloque futuro de «mayor
# presencia en las listas», y lo que aún no está en el catálogo entra a la cola con el escalón más alto de las semillas
# sin fecha: un libro que vende hoy en España es lo primero que debe tener ficha después de las novedades con fecha.
TTL_BEST_URL = TTL_HOST + '/mas_vendidos'
TTL_BEST_WEEK = re.compile(r'Del (\d{2})/(\d{2})/(\d{4}) al (\d{2})/(\d{2})/(\d{4})')
TTL_BEST_CARD = re.compile(r'data-gtm-titulo="([^"]*)"\s+data-gtm-isbn="([\d-]+)"(?:[^>]*?data-gtm-index="(\d+)")?', re.S)
ESCALON_MAS_VENDIDOS = -1   # antes que 0 (autor de novedades) en seed_order
BEST_WEEKS_KEPT = 104       # dos años de fotos semanales (~8 KB cada una)


def best_sellers_path():
    return WORK / 'mas-vendidos.json'


def parse_mas_vendidos(document):
    """(semana 'AAAA-MM-DD' o None, [(posición, isbn13, título)]) del HTML de /mas_vendidos."""
    import html as html_lib
    week = TTL_BEST_WEEK.search(document or '')
    start = dia_valido(f'{week.group(3)}-{week.group(2)}-{week.group(1)}') if week else None
    rows, seen = [], set()
    for n, (title, raw, index) in enumerate(TTL_BEST_CARD.findall(document or ''), 1):
        isbn = isbn13(raw.replace('-', ''))
        if not isbn or isbn in seen:
            continue
        seen.add(isbn)
        rows.append((int(index) if index else n, isbn, html_lib.unescape(title).strip()))
    return start, rows


def semillas_mas_vendidos(get, day, known):
    """Lee /mas_vendidos una vez al día (una petición): foto de su semana en mas-vendidos.json y los ausentes del catálogo a la cola."""
    fotos = read_json(best_sellers_path(), {})
    weeks = fotos.setdefault('semanas', {})
    if fotos.get('ultimo_dia') == day:
        return {'ya_leida_hoy': True, 'semanas': len(weeks)}
    start, rows = parse_mas_vendidos(get(TTL_BEST_URL))
    fotos['ultimo_dia'] = day
    if not rows:  # la página cambió de forma: no se inventa nada y se avisa en el informe
        write_json(best_sellers_path(), fotos)
        return {'error': 'sin tarjetas en /mas_vendidos', 'semanas': len(weeks)}
    week = start or day
    new_week = week not in weeks
    weeks[week] = {'leida': day, 'fuente': TTL_BEST_URL,
                   'puestos': [{'posicion': p, 'isbn13': i, 'titulo': t} for p, i, t in rows]}
    for old in sorted(weeks)[:-BEST_WEEKS_KEPT]:
        del weeks[old]
    write_json(best_sellers_path(), fotos)
    state = read_json(seeds_path(), {})
    queue = state.setdefault('cola', {})
    discarded = discarded_isbns()
    added = raised = 0
    for _, isbn, _ in rows:
        if isbn in known or isbn in discarded:
            continue
        row = queue.get(isbn)
        if row is None:
            row = queue[isbn] = {'primera': day, 'intentos': 0, 'siguiente': day, 'fuente': 'todostuslibros-mas-vendidos'}
            added += 1
        elif row.get('escalon', 9) > ESCALON_MAS_VENDIDOS:
            raised += 1
        row['escalon'] = ESCALON_MAS_VENDIDOS
    write_json(seeds_path(), state)
    return {'semana': week, 'semana_nueva': new_week, 'puestos': len(rows),
            'en_catalogo': sum(1 for _, i, _ in rows if i in known), 'nuevas': added, 'subidas': raised}


def amazon_listings_path():
    return WORK / 'amazon-listados.json'


def semillas_amazon_listados(day, known, ahead=None, back=None):
    """Libros que el barredor del Edge lector vio en los listados de Amazon por fecha (scripts/amazon_listados.py;
    llega de la rama catalogo-estado con el resto del estado) y el catálogo aún no tiene: a la cola con su fecha,
    para que seed_order los ponga por cercanía a hoy. Sin petición ninguna: el listado ya está leído."""
    listados = read_json(amazon_listings_path(), {})
    if not listados:
        return {'sin_listado': True}
    today = date.fromisoformat(day)
    ahead = FRESH_AHEAD if ahead is None else ahead  # la ventana de novedades de siempre (definida más abajo)
    back = FRESH_BACK if back is None else back
    first, last = (today - timedelta(days=back)).isoformat(), (today + timedelta(days=ahead)).isoformat()
    state = read_json(seeds_path(), {})
    queue = state.setdefault('cola', {})
    discarded = discarded_isbns()
    added = dated = out_of_window = past = other_edition = 0
    for isbn, row in listados.items():
        if isbn in known or isbn in discarded:
            continue
        if known.intersection(row.get('otras_ediciones') or ()):
            # La tarjeta de Amazon junta las ediciones de una obra: si otra ya está en el catálogo, la ingesta la
            # rechazaría como «otra edición de una obra del catálogo» después de gastar la consulta.
            other_edition += 1
            continue
        release = dia_valido(row.get('fecha'))
        if row.get('pasado'):
            past += 1  # carril del pasado (amazon_listados.carriles_fondo): entra aunque quede fuera de la ventana
        elif release and not first <= release <= last:
            out_of_window += 1  # lo lejano entra cuando se acerque: el barredor lo vuelve a ver cada día
            continue
        seed = queue.get(isbn)
        if seed is None:
            seed = queue[isbn] = {'primera': day, 'intentos': 0, 'siguiente': day, 'fuente': 'amazon-listados'}
            added += 1
        if release and not seed.get('fecha'):
            seed['fecha'] = release
            dated += 1
    write_json(seeds_path(), state)
    return {'vistos': len(listados), 'en_catalogo': sum(1 for i in listados if i in known), 'nuevas': added,
            'con_fecha': dated, 'fuera_de_ventana': out_of_window, 'pasado': past, 'otra_edicion': other_edition}


ESCALON_AUTOR_CON_FICHA = 1   # seed_order: detrás de los autores de novedades (0), delante de las sin escalón


def semillas_amazon_autores(day, known):
    """Libros de papel que el lector de páginas de autor vio (scripts/amazon_autores.py: `amazon-autores.json`, de la
    rama catalogo-estado como los listados) y el catálogo aún no tiene: a la cola como autor con ficha, porque el
    autor ya la tiene. Fuera las ediciones de los grupos de ISBN en inglés (978-0, 978-1): la página de autor de
    amazon.es las mezcla con las castellanas y solo gastarían intentos de la ingesta. Sin petición ninguna."""
    autores = read_json(WORK / 'amazon-autores.json', {})
    if not autores:
        return {'sin_autores': True}
    vistos = {isbn for fila in autores.values() if isinstance(fila, dict)
              for libro in fila.get('libros') or [] if isinstance(libro, dict)
              for isbn in libro.get('isbns') or [libro.get('isbn13')] if isbn}
    state = read_json(seeds_path(), {})
    queue = state.setdefault('cola', {})
    discarded = discarded_isbns()
    added = english = 0
    for isbn in sorted(vistos):
        if isbn in known or isbn in discarded:
            continue
        if isbn.startswith(('9780', '9781')):
            english += 1
            continue
        if isbn not in queue:
            queue[isbn] = {'primera': day, 'intentos': 0, 'siguiente': day, 'fuente': 'amazon-autores',
                           'escalon': ESCALON_AUTOR_CON_FICHA}
            added += 1
    write_json(seeds_path(), state)
    return {'vistos': len(vistos), 'en_catalogo': len(vistos & set(known)), 'nuevas': added, 'en_ingles': english}


FICHAS_VIEJAS = 3  # días sin renovarse a partir de los que la carga vuelve a buscar por su cuenta


def fichas_listas(day, known):
    """[entrada del raw] de los libros cuya ficha de Amazon ya leyó el lector (fase 2 de docs/PROCESO-CARGA-LIBROS.md) y
    no están en el catálogo; None si no hay fichero o lleva FICHAS_VIEJAS días parado (PC apagado): entonces la carga
    busca como antes.

    25/12/2026 (David): Amazon ya se recorre y se lee entero; la carga no vuelve a buscar libros, publica los leídos."""
    datos = read_json(WORK / 'amazon-fichas.json', None)
    if not isinstance(datos, dict) or not isinstance(datos.get('libros'), dict):
        print('::warning::Sin fichas leídas (amazon-fichas.json): la carga busca por todas las vías', flush=True)
        return None
    generado = dia_valido(datos.get('generado')) or ''
    if generado < (date.fromisoformat(day) - timedelta(days=FICHAS_VIEJAS)).isoformat():
        print(f'::warning::Fichas leídas sin renovar desde {generado or "nunca"}: la carga busca por todas las vías', flush=True)
        return None
    return [{**ficha, 'ruta': []} for isbn, ficha in sorted(datos['libros'].items()) if isbn not in known and isinstance(ficha, dict)]


def ficha_al_libro(book, record, day):
    """Saga, medidas, edad, más vendidos… de la ficha leída, con la misma función que la auditoría de Amazon."""
    global _AUDITORIA
    if _AUDITORIA is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location('reading_amazon_audit_carga', ROOT / 'scripts/reading-amazon-audit.py')
        _AUDITORIA = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_AUDITORIA)
    leida = {'estado': 'ok', 'asin': record['asin'], 'fecha': record.get('leida') or day, 'ficha': record['ficha'],
             'categorias_amazon': record.get('categorias') or []}
    _AUDITORIA.apply_ficha(book, leida)
    _AUDITORIA.amazon_listados_aplicar.aplicar_categorias(book, leida)


_AUDITORIA = None


def dia_valido(value):
    """El día AAAA-MM-DD de `value` si existe en el calendario; si no, None. Una fecha con la forma buena y el día
    imposible (2026-11-31, 2027-02-29) pasaba la expresión regular y tumbaba después con ValueError todo el lote que
    se ordenaba por cercanía a hoy (R4-02 GPT, 25/11)."""
    day = str(value or '')[:10]
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
        return None
    try:
        date.fromisoformat(day)
    except ValueError:
        return None
    return day


def seed_order(queue, isbns, day):
    """Orden de entrada (David, 29/12): primero lo presente y lo futuro, de lo más cercano a hoy a lo más lejano (en
    empate, lo futuro: es lo que aún se puede anunciar); después el fondo, por escalón (más vendidos, autores de
    novedades, autores con ficha y el resto). Un libro que salió hace más de FRESH_BACK días es fondo aunque se
    sepa su fecha: antes, uno de 1990 con fecha pasaba delante de lo más vendido de la semana sin ella."""
    today = date.fromisoformat(day)
    fresh, backlog = [], []
    for isbn in isbns:
        row = queue[isbn]
        try:
            gap = (date.fromisoformat(row['fecha']) - today).days
        except (KeyError, TypeError, ValueError):
            gap = None
        if gap is not None and gap >= -FRESH_BACK:
            fresh.append((abs(gap), gap < 0, isbn))
        else:
            backlog.append((row.get('primera', ''), isbn, gap))
    # Dentro del escalón (guardado al encolar, así el orden no depende de qué noche entró): los de fecha conocida, del
    # más reciente al más viejo, y luego los que no la tienen, las altas más recientes primero.
    backlog.sort(reverse=True)
    backlog.sort(key=lambda b: (queue[b[1]].get('escalon', 9), b[2] is None, -(b[2] or 0)))
    return [isbn for *_, isbn in sorted(fresh)] + [isbn for _, isbn, _ in backlog]


ILEGIBLE = object()   # marca de una línea JSONL que no se pudo decodificar ni leer


def lineas_jsonl(path):
    """(número, objeto o ILEGIBLE) de cada línea no vacía de un JSONL escrito en modo añadir.

    Se lee en binario y cada línea se decodifica dentro de su propio try (r22, 02/12): un corte a mitad de un
    carácter de varios bytes (la «ñ» son dos) dejaba UTF-8 truncado y `read_text` lanzaba antes de llegar al
    try por línea, tumbando la fase entera por una sola línea rota."""
    with open(path, 'rb') as fh:
        for number, raw_line in enumerate(fh, 1):
            if not raw_line.strip():
                continue
            try:
                yield number, json.loads(raw_line.decode('utf-8'))
            except ValueError:   # UnicodeDecodeError y JSONDecodeError son ValueError
                yield number, ILEGIBLE


def discarded_isbns():
    out = set()
    for _, entry in lineas_jsonl(discarded_path()) if discarded_path().exists() else ():
        if isinstance(entry, dict):
            out.add(entry.get('isbn13'))
    today = date.today().isoformat()
    out |= {isbn for isbn, row in read_json(rejected_path(), {}).items() if row.get('hasta', '') > today}
    return out - {None}


# Rechazos definitivos al transformar. Amazon devolvió el libro, así que sale de la cola de semillas, pero una norma lo
# deja fuera (otra edición de una obra del catálogo, idioma, autopublicado…). Hasta el 02/01/2027 el motivo solo iba al
# informe del día: la noche siguiente el mismo listado lo volvía a encolar y a pedir, y la cobertura lo daba por «sin
# explicar». No van a descartados.jsonl porque aquello no caduca y esto sí: la norma o el catálogo pueden cambiar.
REJECT_DAYS = 30
REJECT_DAYS_UNMAPPED = 7   # se arregla añadiendo el nodo a AMAZON_SUBJECTS: se mira antes
NOT_A_REJECTION = ('ya en el catálogo', 'enlace para un libro del catálogo', 'mismo ISBN que otro candidato',
                   'sale a más de seis meses')   # este entra solo al acercarse su fecha


def rejected_path():
    return WORK / 'rechazados.json'


def final_rejection(failure):
    return bool(failure.get('isbn13')) and not failure['motivo'].startswith(RETRYABLE + NOT_A_REJECTION)


def record_rejections(day, failures, accepted):
    """{isbn13: {motivo, dia, hasta, asin, obra}} de lo que una norma dejó fuera; caducado, se borra y vuelve a probarse.
    `accepted` son los que hoy sí valen: si antes se rechazaron, su motivo ya no es cierto."""
    rows = {isbn: row for isbn, row in read_json(rejected_path(), {}).items()
            if row.get('hasta', '') > day and isbn not in accepted}
    for f in failures:
        if final_rejection(f) and f['isbn13'] not in accepted:
            wait = REJECT_DAYS_UNMAPPED if f['motivo'] == 'materia sin mapear' else REJECT_DAYS
            rows[f['isbn13']] = {'motivo': f['motivo'], 'dia': day, 'asin': f.get('asin'),
                                 'hasta': (date.fromisoformat(day) + timedelta(days=wait)).isoformat()}
            if f.get('obra'):
                rows[f['isbn13']]['obra'] = f['obra']
    write_json(rejected_path(), dict(sorted(rows.items())))
    return len(rows)


def item_isbns(item):
    info = amazon_dict(amazon_dict(item).get('itemInfo'))
    values = amazon_list(amazon_dict(amazon_dict(info.get('externalIds')).get('eans')).get('displayValues'))
    return {isbn13(v) for v in values if isinstance(v, str)} - {None}


def seed_kind(isbn):
    return 'getitems' if isbn10(isbn) else 'busqueda'


CROWDED_BATCH = 5  # repetición de los que una búsqueda llena pudo dejar fuera


def seed_batches(due, queue):
    """Lotes de 10 por vía (getItems para los 978, búsqueda para los 979); lo que ya ha fallado varias veces
    va suelto para que un ISBN raro no arrastre a otros."""
    groups = {}
    for isbn in due:
        kind = seed_kind(isbn)
        if queue[isbn].get('errores', 0) >= SPLIT_AFTER:
            yield kind, [isbn]
            continue
        group = groups.setdefault(kind, [])
        group.append(isbn)
        if len(group) == 10:
            yield kind, groups.pop(kind)
    for kind, group in groups.items():
        yield kind, group


def ask_seeds(prov, tag, kind, batch):
    """Una petición a Amazon → (items, llena). «Llena» solo en la búsqueda: 10 resultados pueden haber
    dejado fuera a alguno de los pedidos; getItems devuelve uno por ASIN existente."""
    common = {'marketplace': 'www.amazon.es', 'partnerTag': tag, 'condition': 'New',
              'currencyOfPreference': 'EUR', 'resources': RESOURCES}
    if kind == 'getitems':
        payload = prov.post(ITEMS, common | {'itemIds': [isbn10(i) for i in batch], 'itemIdType': 'ASIN'}, prov.headers())
        return amazon_list(amazon_dict(payload.get('itemsResult') or payload.get('itemResults')).get('items')), False
    payload = prov.post(SEARCH, common | {'searchIndex': 'Books', 'keywords': '|'.join(batch), 'itemCount': 10,
                                          'availability': 'IncludeOutOfStock'}, prov.headers())
    items = amazon_list(amazon_dict(payload.get('searchResult')).get('items'))
    return items, len(items) >= 10


def discard_seed(queue, isbn, day, motivo):
    row = queue.pop(isbn)
    discarded_path().parent.mkdir(parents=True, exist_ok=True)
    with discarded_path().open('a', encoding='utf-8') as log:
        log.write(json.dumps({'isbn13': isbn, 'dia': day, 'motivo': motivo, 'primera': row['primera'],
                              'intentos': row['intentos'], 'errores': row.get('errores', 0)}, ensure_ascii=False) + '\n')


FRESH_BACK, FRESH_AHEAD = 60, 183   # ventana de novedades: la misma para descubrir, resolver y priorizar
AUTHOR_SEED_SKIP = {'ebook', 'audiolibro'}
AUTHOR_MAX_PAGE = 10   # tope de páginas de una búsqueda de SearchItems
URGENT_DAYS = 7        # un autor con novedad vuelve a buscarse a los 7 días (el resto, a los 60)


def author_seed_isbns(item, wanted):
    """ISBN de un resultado de «buscar por autor» que valen como semilla: el autor pedido figura como autor (no
    traductor ni prologuista, ni otro con el mismo apellido), la edición es de papel y está en castellano. Sin
    idioma en la ficha, solo los ISBN españoles (978-84, 979-13)."""
    info = amazon_dict(amazon_dict(item).get('itemInfo'))
    by = amazon_dict(info.get('byLineInfo'))
    if not any(key(person(c.get('name') or '')) == wanted and key(c.get('role') or '') in AUTHOR_ROLES
               for c in map(amazon_dict, amazon_list(by.get('contributors')))):
        return set()
    if BINDINGS.get(key(text(amazon_dict(info.get('classifications')).get('binding')))) in AUTHOR_SEED_SKIP:
        return set()
    isbns = item_isbns(item)
    langs = languages(info)
    if langs:
        return isbns if any(spanish_language(lang) for lang in langs) else set()
    return {i for i in isbns if i.startswith(('97884', '97913'))}


def autores_de_novedades(books, authors, day, back=FRESH_BACK, ahead=FRESH_AHEAD):
    """Autores (con o sin ficha) de los libros publicados entre `back` días atrás y `ahead` días vista: su obra
    completa es lo siguiente que se trae tras las novedades. Sin ficha, el slug es `n-<clave>` (solo sirve para
    llevar el turno de búsqueda: el catálogo no crea fichas)."""
    today = date.fromisoformat(day)
    low, high = (today - timedelta(days=back)).isoformat(), (today + timedelta(days=ahead)).isoformat()
    slugs = {key(person(a.get('nombre') or '')): a.get('slug') for a in authors if a.get('slug')}
    found = {}  # slug → (distancia en días a la novedad más cercana, autor); el orden es el de las fechas
    for book in books:
        published = (book.get('fecha_publicacion') or '')[:10]
        if not low <= published <= high or not dia_valido(published):
            continue
        distance = abs((date.fromisoformat(published) - today).days)
        for name in book.get('autores') or []:
            if person(name) in {'Varios autores', 'Anónimo'} or not key(person(name)):
                continue
            slug = slugs.get(key(person(name))) or 'n-' + key(person(name))
            if slug not in found or distance < found[slug][0]:
                found[slug] = (distance, {'slug': slug, 'nombre': name, 'distancia': distance})
    return [author for _, author in sorted(found.values(), key=lambda row: row[0])]


def autores_de_altas(books, intake, day, days=14):
    """Autores (con o sin ficha) de los libros que la carga dio de alta en los últimos `days` días, aunque sean de
    fondo: descubrir un autor nuevo es verlo en un libro que ya trajo Amazon y pedir entonces toda su obra por
    autor (no hay fuente externa). Mismo formato que `autores_de_novedades`; sin ficha, slug `n-<clave>`."""
    low = (date.fromisoformat(day) - timedelta(days=days)).isoformat()
    recent = {row.get('libro_id') for row in (intake.get('items') or {}).values()
              if row.get('fuente') == 'amazon_catalogo' and (row.get('publicado_en') or '') >= low}
    found = {}
    for book in books:
        if book.get('id') not in recent:
            continue
        for name in book.get('autores') or []:
            if person(name) in {'Varios autores', 'Anónimo'} or not key(person(name)):
                continue
            found.setdefault(key(person(name)), {'nombre': name})
    return [{'slug': None, 'clave': k, 'nombre': v['nombre']} for k, v in sorted(found.items())]


VENDIDOS = ROOT / 'data/reading-autores-vendidos.json'   # autores muy vendidos en España: semilla de búsqueda por autor


def autores_vendidos(authors, path=None):
    """Autores muy vendidos en España (data/reading-autores-vendidos.json) en el formato de `autores_de_novedades`:
    con ficha, su slug; sin ficha, `n-<clave>`. Sin ningún libro en el catálogo un autor no tiene ficha ni novedad ni
    alta, y la búsqueda por autor no lo pedía nunca (medido el 25/12: Jojo Moyes, Donna Leon, Sapkowski… a cero).
    La lista solo abre la búsqueda: lo que se encuentre entra por las semillas de siempre (castellano y papel)."""
    data = read_json(path or VENDIDOS, {}) or {}
    slugs = {key(person(a.get('nombre') or '')): a.get('slug') for a in authors if a.get('slug')}
    out, seen = [], set()
    for name in data.get('autores') or []:
        clave = key(person(name)) if isinstance(name, str) else ''
        if not clave or clave in seen or person(name) in {'Varios autores', 'Anónimo'}:
            continue
        seen.add(clave)
        out.append({'slug': slugs.get(clave) or 'n-' + clave, 'nombre': name})
    return out


def semillas_autores(prov, tag, day, known, authors, max_requests=100, pages=AUTHOR_MAX_PAGE, days=60, first=(), altas=(),
                     cobertura=None, vendidos=()):
    """Libros en Amazon de los autores que ya tienen ficha → cola de semillas (`fuente: autor`). La ficha del autor
    no crea nada: lo que falte entra por el camino normal (cuarentena, contrato) como cualquier otra semilla.
    Por turnos: primero los nunca buscados, luego los buscados hace más de `days` días, del más antiguo al más
    reciente; cada autor gasta hasta `pages` peticiones (orden de Amazon: relevancia, lo más vendido delante).
    `first`: autores de las novedades y futuros (con o sin ficha) que pasan delante de todos: su obra completa
    es la segunda prioridad tras las novedades.
    `cobertura`: libros del catálogo por autor (clave del normalizador) → entre los que tocan, los menos cubiertos
    primero (15/12): la ficha con 1-2 libros se completa antes que la que ya tiene veinte.
    `vendidos`: autores muy vendidos (`autores_vendidos`) que van justo detrás de los de novedades y delante del resto
    cuando les toca (cada `days` días): sin libro en el catálogo nadie más los pediría (25/12). Sin tope propio: el
    cupo es el de la noche y el 429/Retry-After lo gestiona el cliente (`errors`)."""
    cobertura = cobertura or {}
    state = read_json(seeds_path(), {})
    queue = state.setdefault('cola', {})
    searched = state.setdefault('autores', {})
    resume = state.setdefault('paginas', {})   # página donde se quedó un autor con más obra de la que cupo
    cutoff = (date.fromisoformat(day) - timedelta(days=days)).isoformat()
    recent = (date.fromisoformat(day) - timedelta(days=URGENT_DAYS)).isoformat()   # una novedad reabre al autor antes
    urgent = {a['slug'] for a in first}
    vendidos = [a for a in vendidos if a.get('slug') and a['slug'] not in urgent]
    pinned = urgent | {a['slug'] for a in vendidos}
    authors = list(first) + vendidos + [a for a in authors if a.get('slug') not in pinned]
    have = {key(person(a.get('nombre') or '')) for a in authors}
    recent_authors = {'n-' + a['clave'] for a in altas if a['clave'] not in have}   # autores nuevos vistos en altas recientes
    authors += [{'slug': 'n-' + a['clave'], 'nombre': a['nombre']} for a in altas if a['clave'] not in have]
    place = {a['slug']: n for n, a in enumerate(first)}  # las novedades más cercanas, primero
    place |= {a['slug']: len(first) for a in vendidos}  # luego los muy vendidos; el resto, detrás (len(first) + 1)
    # Autor activo (13/12): tras las novedades, el que quedó a medias va delante del resto aunque su última búsqueda
    # sea reciente: un autor prolífico se termina antes de abrir otro y no se pierde si cambia el cupo.
    turn = sorted((place.get(a['slug'], len(first) + 1), a['slug'] not in resume, a['slug'] in recent_authors,
                   cobertura.get(key(person(a.get('nombre') or '')), 0), searched.get(a['slug'], ''), a['slug'], a['nombre'])
                  for a in authors
                  if a.get('slug') and a.get('nombre')
                  and (a['slug'] in resume or searched.get(a['slug'], '') <= (recent if a['slug'] in urgent else cutoff)))
    skip = known | set(queue) | discarded_isbns()
    used = done = added = foreign = errors = 0
    for *_, slug, name in turn:
        if used >= max_requests or errors >= 3:  # Amazon falla seguido: mañana más
            break
        wanted, complete = key(name), True
        start = resume.get(slug, 1)
        for page in range(start, start + pages):
            if page > AUTHOR_MAX_PAGE:  # Amazon no sirve más páginas de una búsqueda
                break
            if used >= max_requests:  # cupo agotado a mitad: el autor repite turno mañana
                complete = False
                resume[slug] = page
                break
            used += 1
            try:
                payload = prov.post(SEARCH, {'marketplace': 'www.amazon.es', 'partnerTag': tag, 'searchIndex': 'Books',
                                             'author': name, 'itemCount': 10, 'itemPage': page,
                                             'availability': 'IncludeOutOfStock', 'condition': 'New',
                                             'currencyOfPreference': 'EUR', 'resources': RESOURCES}, prov.headers())
            except NotFound:
                break
            except RuntimeError as exc:  # como en por_isbn: sin acceso se para la noche; un fallo suelto, el autor repite
                if isinstance(exc, AccessDenied):
                    raise
                errors += 1
                complete = False
                break
            items = amazon_list(amazon_dict(payload.get('searchResult')).get('items'))
            for item in items:
                isbns = author_seed_isbns(item, wanted)
                foreign += not isbns
                for isbn in isbns - skip:
                    queue[isbn] = {'primera': day, 'intentos': 0, 'siguiente': day, 'fuente': 'autor', 'autor': slug,
                                   'escalon': 0 if slug in urgent else 1}
                    skip.add(isbn)
                    added += 1
            if len(items) < 10:
                break
            if page == start + pages - 1 and page < AUTHOR_MAX_PAGE:  # página llena y sin más cupo por pasada
                complete = False
                resume[slug] = page + 1   # el autor sigue donde lo dejó, no empieza de nuevo
        if complete:
            searched[slug] = day
            resume.pop(slug, None)
            done += 1
    names = {a.get('slug') for a in authors}
    state['autores'] = {s: d for s, d in searched.items() if s in names}
    state['paginas'] = {s: p for s, p in resume.items() if s in names}
    write_json(seeds_path(), state)
    return {'peticiones': used, 'autores': done, 'pendientes': len(turn) - done, 'nuevas': added, 'descartados': foreign, 'errores': errors}


CERCA = 7   # días a cada lado de la fecha de salida en que una semilla se pide a diario


def seed_release(row):
    try:
        return date.fromisoformat(row.get('fecha') or '')
    except (TypeError, ValueError):
        return None


def seed_near(row, day):
    """La semilla sale (o salió) a menos de CERCA días de `day`: es cuando Amazon suele dar de alta la ficha."""
    release = seed_release(row)
    return release is not None and abs((release - date.fromisoformat(day)).days) <= CERCA


def seed_next(row, day):
    """Día del siguiente intento de una semilla que Amazon no ha devuelto (ya con `intentos` sumado), o None si
    toca descartarla. El calendario sigue a la fecha de salida (21/12: 128 libros del 21/12 esperaban al 05/01
    porque el reintento ignoraba la fecha): antes de la ventana, el escalón normal sin pasar de su comienzo;
    dentro (fecha ± CERCA), a diario y sin descartar; después, el escalón normal hasta agotarlo. Dentro o antes
    de la ventana los intentos se quedan dos escalones por debajo del último: tras la salida aún quedan dos esperas."""
    today, release = date.fromisoformat(day), seed_release(row)
    if release is not None and today <= release + timedelta(days=CERCA):
        row['intentos'] = min(row['intentos'], len(RETRY_DAYS) - 2)
        start = release - timedelta(days=CERCA)
        if today >= start:
            return (today + timedelta(days=1)).isoformat()
        return min(today + timedelta(days=RETRY_DAYS[row['intentos'] - 1]), start).isoformat()
    if row['intentos'] > len(RETRY_DAYS):
        return None
    return (today + timedelta(days=RETRY_DAYS[row['intentos'] - 1])).isoformat()


def seeds_due(queue, day, only_dated=False, cerca=None):
    """ISBN de la cola que tocan hoy, del más cercano a hoy al más lejano. Junto a su salida toca a diario aunque un
    calendario anterior la dejara para más tarde (ver `seed_next`). `cerca=True`: solo las de la ventana ±CERCA."""
    return seed_order(queue, [isbn for isbn, row in queue.items()
                              if (row.get('siguiente', '') <= day or seed_near(row, day))
                              and (row.get('fecha') or not only_dated)
                              and (not cerca or seed_near(row, day))], day)


def por_isbn(prov, tag, day, out, budget, only_dated=False, cerca=None, excluir=()):
    """Semillas que tocan hoy, de 10 en 10 (getItems por ISBN-10 o búsqueda «isbn|isbn|…», ver `seed_batches`).
    Solo cuentan (y pasan al raw) los resultados cuyo ISBN se pidió: otra edición no da por encontrada la
    semilla. Las que Amazon aún no tiene vuelven con el calendario de reintentos; agotado, se descartan con su
    motivo. El informe separa peticiones y hallazgos por vía: `rendimiento` (encontradas por petición) cae si
    Amazon cambia cómo responde. `cerca=True` pide solo las de la ventana de salida (±CERCA días) y `excluir` deja
    fuera las ya pedidas: `main` hace la pasada cercana antes que el fondo de autores, para que un pico de novedades
    no la deje sin presupuesto (D7, 23/12/2026: el fondo de autores gastaba 235 de 600 peticiones antes que ellas),
    y después el resto, con las cercanas que ese fondo haya encolado."""
    state = read_json(seeds_path(), {})
    queue = state.get('cola', {})
    due = [isbn for isbn in seeds_due(queue, day, only_dated, cerca) if isbn not in excluir]
    tomorrow = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    used, found, foreign, failed = 0, set(), 0, 0
    by_kind = {kind: Counter() for kind in ('getitems', 'busqueda')}
    work = [(kind, batch, True) for kind, batch in seed_batches(due, queue)]
    work.reverse()  # pila: lo repetido por una búsqueda llena se pide justo después
    crowded = []
    while (work or crowded) and used < budget:
        if crowded and (len(crowded) >= CROWDED_BATCH or not work):
            kind, batch, first = 'busqueda', crowded[:CROWDED_BATCH], False
            del crowded[:CROWDED_BATCH]
        else:
            kind, batch, first = work.pop()
        used += 1
        by_kind[kind]['peticiones'] += 1
        try:
            items, full = ask_seeds(prov, tag, kind, batch)
        except NotFound:
            items, full = [], False
        except RuntimeError as exc:
            if isinstance(exc, AccessDenied):
                raise
            failed += 1
            # Creators sin responder (Unavailable, también antes de que salte el corte) no dice nada del lote: vuelve
            # mañana sin gastar errores. CodeRabbit en #1579: con solo `caido`, las de antes del corte se descartaban.
            if isinstance(exc, Unavailable) or getattr(prov, 'caido', False):
                continue
            for isbn in batch:  # sin respuesta: no gasta reintentos, pero tras varios fallos va suelto y luego fuera
                queue[isbn]['errores'] = queue[isbn].get('errores', 0) + 1
                if queue[isbn]['errores'] >= DROP_AFTER:
                    discard_seed(queue, isbn, day, f'error de Amazon: {str(exc)[:80]}')
                else:
                    queue[isbn]['siguiente'] = tomorrow
            continue
        wanted, hits = set(batch), set()
        for item in items:
            match = item_isbns(item) & wanted
            if not match:
                foreign += 1  # otra edición u otro libro: no entra por esta vía
                continue
            hits |= match
            out.write(json.dumps({'nodo': 'isbn', 'ruta': [], 'item': item}, ensure_ascii=False) + '\n')
        found |= hits
        by_kind[kind]['encontradas'] += len(hits)
        for isbn in batch:
            if isbn in hits:
                queue.pop(isbn, None)  # desde aquí lo sigue el flujo normal (por ASIN)
                continue
            row = queue[isbn]
            row.pop('errores', None)
            if full and first:  # el tope de 10 pudo dejarlo fuera: no es «Amazon no lo tiene»
                crowded.append(isbn)
                by_kind[kind]['desplazadas'] += 1
                continue
            if kind == 'getitems' and first and seed_near(row, day):
                # Junto a su salida, el ISBN-10 puede no responder aún como ASIN y la búsqueda sí encontrarlo
                # (21/12: 9788409902125 → B0HTJSFYK4): se repite hoy por búsqueda antes de gastar un intento.
                crowded.append(isbn)
                by_kind[kind]['repescadas'] += 1
                continue
            row['intentos'] += 1
            following = seed_next(row, day)
            if following is None:
                row['intentos'] -= 1
                discard_seed(queue, isbn, day, 'Amazon no lo tiene')
            else:
                row['siguiente'] = following
    write_json(seeds_path(), state)
    return {'peticiones': used, 'debidas': len(due), 'encontradas': len(found), 'ajenos': foreign,
            'lotes_fallidos': failed, 'en_cola': len(queue),
            'rendimiento': round(len(found) / used, 2) if used else None,
            'por_via': {kind: dict(counts) for kind, counts in by_kind.items() if counts}}


def sumar_semillas(first, second):
    """Informe único de las dos pasadas de `por_isbn` (cercanas y resto): suma contadores; `en_cola`, la última."""
    total = {k: first.get(k, 0) + second.get(k, 0) for k in ('peticiones', 'debidas', 'encontradas', 'ajenos', 'lotes_fallidos')}
    vias = {}
    for report in (first, second):
        for kind, counts in report.get('por_via', {}).items():
            vias[kind] = dict(Counter(vias.get(kind, {})) + Counter(counts))
    return total | {'en_cola': second.get('en_cola'), 'por_via': vias,
                    'rendimiento': round(total['encontradas'] / total['peticiones'], 2) if total['peticiones'] else None}


def enlaces_path(day):
    return WORK / f'enlaces-{day}.json'


def pending_path():
    return WORK / 'pendientes.json'


def discarded_path():
    return WORK / 'descartados.jsonl'


# Motivo de los aplazados por el cupo de altas: lo comparan la cola y el informe de cobertura (igualdad, no subcadena).
MOTIVO_CUPO = 'aplazado por cupo de altas'


def schedule(pending, asin, day, motivo, isbn=None):
    """Un intento más a 1/2/4/8/16/30 días; agotados, el libro sale de la cola y queda anotado. `isbn` (ISBN-13)
    viaja con la fila: un 979 no tiene ISBN-10 y su ASIN (B0…) no dice qué libro es; sin él no se puede seguir."""
    row = pending.get(asin) or {'primera': day, 'intentos': 0}
    if isbn:
        row['isbn13'] = isbn
    if row.get('ultima') == day:
        return
    row['intentos'] += 1
    if row['intentos'] > len(RETRY_DAYS):
        pending.pop(asin, None)
        discarded_path().parent.mkdir(parents=True, exist_ok=True)
        with discarded_path().open('a', encoding='utf-8') as out:
            out.write(json.dumps({'asin': asin, 'dia': day, 'motivo': motivo, 'primera': row['primera'],
                                  'intentos': row['intentos'] - 1}
                                 | ({'isbn13': row['isbn13']} if row.get('isbn13') else {}), ensure_ascii=False) + '\n')
        return
    row |= {'motivo': motivo, 'ultima': day,
            'siguiente': (date.fromisoformat(day) + timedelta(days=RETRY_DAYS[row['intentos'] - 1])).isoformat()}
    pending[asin] = row


def update_pending(day, failures, resolved, write=True):
    """Apunta los libros con huecos reintentables y quita los que ya llegaron completos. Con `write=False` no toca
    el fichero: quien llama (aplicar) escribe la cola una sola vez, ya con los no publicados reencolados."""
    pending = read_json(pending_path(), {})
    popped = {asin: pending.pop(asin) for asin in resolved if asin in pending}
    for f in failures:
        if f['motivo'].startswith(RETRYABLE) and f.get('asin'):
            schedule(pending, f['asin'], day, f['motivo'], f.get('isbn13'))
    if write:
        write_json(pending_path(), pending)
    return pending, popped


def reencolar(day, deferred, rejected, previous=None, pending=None):
    """Ningún candidato se pierde entre lotes: los raw y candidatos del día no se guardan en catalogo-estado (otro
    runner no los tiene), así que lo que no entra vuelve a la cola de ASIN. Los aplazados por cupo tocan ya, sin
    gastar intento; los rechazados al aplicar siguen el calendario de reintentos y, agotado, quedan en descartados
    (si entretanto se corrige el método, entran solos). Con cada uno van sus otras ediciones, que dan los formatos:
    `grupo` hace que se pidan juntas, y `ruta` guarda los nodos del recorrido, que también clasifican. `previous` son
    las filas que transformar quitó de la cola: con ellas se conserva desde cuándo espera cada libro. `pending` es la
    cola que transformar dejó sin escribir: así la cola se escribe una sola vez y un corte entre ambos no la vacía."""
    pending = read_json(pending_path(), {}) if pending is None else pending
    previous = previous or {}

    def row_of(record, asin):
        row = pending.get(asin) or dict(previous.get(asin) or {'primera': day, 'intentos': 0})
        row = row | {'grupo': record.get('asin') or asin, 'ruta': list(reversed(record.get('nodos') or record.get('palabras_clave') or []))}
        isbn = edition_isbn(record, asin)
        if isbn:
            row['isbn13'] = isbn  # para seguirlo por ISBN (un 979 no se deduce del ASIN)
        # Fecha de publicación de la edición: reintentar pide antes los que salen más cerca de hoy.
        published = dia_valido(record.get('fecha_publicacion_edicion'))
        if published:
            row['fecha'] = published
        return row
    for record in deferred:
        for asin in record_asins(record):
            pending[asin] = row_of(record, asin) | {'motivo': MOTIVO_CUPO, 'siguiente': day}
    for record in rejected:
        for asin in record_asins(record):
            pending[asin] = row_of(record, asin)
            schedule(pending, asin, day, 'rechazado al aplicar: ' + (record.get('rechazo') or 'ver fallos del día'))
    write_json(pending_path(), pending)
    return len(deferred), len(rejected)


def edition_isbn(record, asin):
    """ISBN-13 de la edición `asin` de un candidato: el suyo propio, nunca el de la edición principal."""
    if asin == record.get('asin') and record.get('isbn13'):
        return record['isbn13']
    for item in [record.get('item'), *record.get('otras_ediciones', [])]:
        if amazon_dict(item).get('asin') == asin:
            books = sorted(i for i in item_isbns(item) if i.startswith(('978', '979')))
            return books[0] if len(books) == 1 else None
    return None


def record_asins(record):
    items = [record.get('item'), *record.get('otras_ediciones', [])]
    return list(dict.fromkeys(a for a in ([record.get('asin')] + [amazon_dict(i).get('asin') for i in items]) if a))


NEAR_PER_OLD = 3  # en reintentar: por cada obra que más lleva esperando, tres de fecha cercana


def retry_order(rows, day):
    """Pendientes que tocan hoy, por obras (mismo `grupo`: sus ediciones van seguidas y vuelven juntas).

    El portal es de novedades: primero las obras que salen más cerca de hoy (hoy, mañana, ayer…, en la ventana de
    `priorizar`), y por cada NEAR_PER_OLD de esas, una de las que más llevan esperando, para que el fondo y las filas
    sin fecha no esperen siempre. Hasta el 14/11 iba solo por espera: con 9000 pendientes y 120 peticiones por lote,
    un libro de mañana aplazado ayer no volvía a pedirse a tiempo."""
    try:
        today = date.fromisoformat(day)
        window = (today - timedelta(days=FRESH_BACK), today + timedelta(days=FRESH_AHEAD))
    except ValueError:
        today = window = None
    groups = {}
    for asin, row in rows.items():
        if row.get('siguiente', '') <= day:
            groups.setdefault(row.get('grupo') or asin, []).append(asin)

    def distance(group):
        if today is None:
            return None
        gaps = []
        for asin in groups[group]:
            try:
                published = date.fromisoformat(rows[asin].get('fecha') or '')
            except ValueError:
                continue
            if window[0] <= published <= window[1]:
                gaps.append((abs((published - today).days), published < today))
        return min(gaps) if gaps else None
    gaps = {g: distance(g) for g in groups}
    near = sorted((g for g in groups if gaps[g] is not None), key=lambda g: (gaps[g], g))
    oldest = sorted(groups, key=lambda g: (min(rows[a].get('siguiente', '') for a in groups[g]),
                                           min(rows[a].get('primera', '') for a in groups[g]), g))
    ordered, seen, olds = [], set(), iter(oldest)
    for n, group in enumerate(near, 1):
        if group not in seen:
            ordered.append(group); seen.add(group)
        if n % NEAR_PER_OLD == 0:
            group = next((g for g in olds if g not in seen), None)
            if group is not None:
                ordered.append(group); seen.add(group)
    ordered += [g for g in oldest if g not in seen]
    return [a for g in ordered for a in sorted(groups[g])]


def reintentar(prov, tag, day, out, budget):
    """getItems de los pendientes que tocan hoy, de 10 en 10, al mismo raw que el recorrido (orden: `retry_order`)."""
    rows = read_json(pending_path(), {})
    due = retry_order(rows, day)
    used, asked, got = 0, set(), set()
    for start in range(0, len(due), 10):
        if used >= budget:
            break
        used += 1
        try:
            payload = prov.post(ITEMS, {'marketplace': 'www.amazon.es', 'partnerTag': tag, 'condition': 'New',
                                        'currencyOfPreference': 'EUR', 'resources': RESOURCES,
                                        'itemIds': due[start:start + 10], 'itemIdType': 'ASIN'}, prov.headers())
        except NotFound:
            payload = {}
        except RuntimeError:
            continue
        result = amazon_dict(payload.get('itemsResult') or payload.get('itemResults'))
        for item in amazon_list(result.get('items')):
            asin = amazon_dict(item).get('asin')
            got.add(asin)
            route = rows.get(asin, {}).get('ruta', [])
            out.write(json.dumps({'nodo': 'pendiente', 'ruta': route, 'item': item}, ensure_ascii=False) + '\n')
        asked.update(due[start:start + 10])
    # Lo que Amazon ya no devuelve (retirado, ASIN inválido) no se pide cada día: avanza su calendario.
    if asked - got:
        pending = read_json(pending_path(), {})
        for asin in sorted(asked - got):
            schedule(pending, asin, day, 'getItems sin respuesta')
        write_json(pending_path(), pending)
    return used, len(due)


def descargar(prov, tag, day, max_requests=1500, max_depth=3, pages=10, root_node=BOOKS_NODE, retry_budget=None):
    """Recorre el árbol de Libros por NewestArrivals; un nodo que llena sus 10 páginas se parte en
    hijos. Todo lo leído va a raw/<día>.jsonl al momento: un corte no pierde nada y se reanuda."""
    raw = WORK / 'raw' / f'{day}.jsonl'
    checkpoint = WORK / 'raw' / f'{day}.estado.json'
    state = read_json(checkpoint) or {'pendientes': [[root_node, 0, ['Libros']]], 'vistos': [root_node],
                                      'peticiones': 0, 'nodos_leidos': 0, 'nodos_llenos': 0, 'errores': []}
    seen = set(state['vistos'])
    raw.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with raw.open('a', encoding='utf-8') as out:
        if 'reintentos' not in state:  # una vez por día, antes del recorrido
            used, due = reintentar(prov, tag, day, out, max_requests // 5 if retry_budget is None else retry_budget)
            state['peticiones'] += used
            state['reintentos'] = due
            write_json(checkpoint, state)
        while state['pendientes'] and state['peticiones'] < max_requests:
            node, depth, path = state['pendientes'][0]
            filled = True
            for page in range(1, pages + 1):
                if state['peticiones'] >= max_requests:
                    filled = None
                    break
                try:
                    payload = search(prov, tag, node, page)
                except NotFound:
                    payload = {}  # 404 = página sin resultados: el nodo se acaba aquí
                except RuntimeError as exc:
                    state['errores'].append({'nodo': node, 'pagina': page, 'error': str(exc)})
                    if isinstance(exc, AccessDenied):
                        raise
                    filled = False
                    break
                finally:
                    state['peticiones'] += 1
                items = amazon_list(amazon_dict(payload.get('searchResult')).get('items'))
                for item in items:
                    out.write(json.dumps({'nodo': node, 'ruta': path, 'item': item}, ensure_ascii=False) + '\n')
                if len(items) < 10:
                    filled = False
                    break
            if filled is None:
                break  # Sin presupuesto a mitad de nodo: se repite entero en la próxima ejecución.
            state['pendientes'].pop(0)
            state['nodos_leidos'] += 1
            if filled:
                kids = []
                if depth < max_depth and state['peticiones'] < max_requests:
                    state['peticiones'] += 1
                    try:
                        parent = CATEGORIES_NODE if node == root_node == BOOKS_NODE else node
                        kids = [(k, n) for k, n in node_children(prov, tag, parent)
                                if k not in seen and key(n) not in SKIP_NODES]
                    except RuntimeError as exc:
                        state['errores'].append({'nodo': node, 'hijos': str(exc)})
                if kids:
                    seen.update(k for k, _ in kids)
                    state['pendientes'] += [[k, depth + 1, path + [n]] for k, n in kids]
                else:
                    state['nodos_llenos'] += 1
            state['vistos'] = sorted(seen)
            out.flush()
            write_json(checkpoint, state)
    state['segundos'] = round(time.monotonic() - started)
    write_json(checkpoint, state)
    return {k: state.get(k, 0) for k in ('peticiones', 'nodos_leidos', 'nodos_llenos', 'reintentos')} | {
        'nodos_pendientes': len(state['pendientes']), 'errores': len(state['errores']), 'raw': str(raw)}


def seller_names():
    """Sellos que se recorren: los del directorio, los del catálogo y los aprendidos en descargas anteriores."""
    names = [p.get('name', '') for p in read_json(ROOT / 'data/editoriales.json', {}).get('publishers', [])]
    names += [p.get('nombre', '') for p in read_json(ROOT / 'data/reading-publishers.json', {}).get('editoriales', [])]
    names += list(read_json(WORK / 'sellos.json', {}).values())
    # «Grupo Almuzara — Almuzara/Berenice» o «Pie de Mosca / MilMadres» no casan como brand: cada sello por separado.
    parts = [part.strip() for name in names for part in re.split(r'\s+[—–·-]\s+|\s*/\s*', name or '') if part.strip()]
    first = {}
    for part in parts:
        first.setdefault(key(part), part)  # una búsqueda por sello, con la primera grafía
    return list(first.values())


def short_name(name):
    return re.sub(r'^(?:Editorial|Ediciones|Edicions|Ed\.)\s+(?=\S{3})', '', (name or '').strip(), flags=re.I)


def spanish_language(lang):
    """«español», «español latino», «castellano»… (ya normalizado con key)."""
    spanish = {key(s) for s in SPANISH}
    return lang in spanish or (lang.split() or [''])[0] in spanish


def is_spanish(info):
    isbn = item_isbn(info) or ''
    return isbn.startswith(('97884', '97913')) or any(spanish_language(l) for l in languages(info))


def spelling_variants(name):
    """Otras escrituras con las que Amazon indexa el papel de un sello: «Plaza & Janés» solo trae Kindle y
    «Plaza & Janes» trae 10 de 10 en papel; «Planeta» trae Lonely Planet y «Editorial Planeta», Planeta
    (medido el 2026-11-06)."""
    fold = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode()
    core = re.sub(r'^editorial\s+', '', name, flags=re.I)
    other = core if core != name else f'Editorial {name}'  # nunca «Editorial Editorial X»
    return [v for v in dict.fromkeys((fold, other)) if v != name]


REPOSO = 21  # días sin preguntar a un sello estéril; luego se revalida solo


def rendimiento_path():
    return WORK / 'rendimiento-sellos.json'


def recorrido_path():
    """Cola del recorrido de sellos. Persiste en catalogo-estado: cada lote de la noche corre en un runner nuevo y,
    con el checkpoint por día que había hasta el 07/11, todos volvían a empezar por los mismos sellos."""
    return WORK / 'recorrido-sellos.json'


SPLIT_LEVELS = 3  # sello → categoría → subcategoría → …


def entry_label(entry):
    return entry if isinstance(entry, str) else f"{entry['sello']}>{entry['nodo']}"


def split_children(prov, tag, state, node):
    """Hijos de un nodo (las categorías si es la raíz del sello), sin las que no son lectura. Caché en el
    recorrido: los 27 de Categorías valen para todos los sellos."""
    node = node or CATEGORIES_NODE
    cache = state.setdefault('hijos', {})
    if node not in cache:
        state['peticiones'] += 1
        cache[node] = [[k, n] for k, n in node_children(prov, tag, node) if key(n) not in SKIP_NODES]
    return cache[node]


def por_sellos(prov, tag, day, max_requests=1500, pages=10, horizon_days=60, names=None, retry_budget=None):
    """Novedades por sello (brand + NewestArrivals): casi todo sale en español, al revés que por categorías,
    donde ~3 de cada 4 novedades son importaciones en inglés (medido el 2026-11-06). Un sello se deja de paginar
    al llegar a libros de hace más de `horizon_days`. Los sellos nuevos que aparecen en libros en español se
    aprenden (sellos.json) y entran en la cola del mismo recorrido.

    Amazon da como mucho 10 páginas por consulta y NewestArrivals empieza por las preventas más lejanas: en un sello
    grande las 100 plazas son de 2027 y la semana en curso no sale nunca (Planeta: 0 libros del 1 al 15/11; partido
    por categorías, 101; medido el 2026-11-07). Una consulta que se queda sin páginas antes de llegar al horizonte
    —o que corta en una página sin español después de haber dado libros en español, como «Planeta», que mezcla
    Lonely Planet— se parte en las categorías de Libros y, si una vuelve a llenarse, en sus hijos. El nombre de la
    categoría va en la `ruta` del raw y clasifica el libro.

    El recorrido sigue entre lotes y entre días (`recorrido_path`): uno nuevo empieza cuando el anterior acabó."""
    raw = WORK / 'raw' / f'{day}.jsonl'
    oldest = (date.fromisoformat(day) - timedelta(days=horizon_days)).isoformat()
    learned = read_json(WORK / 'sellos.json', {})
    # Memoria de rendimiento: un sello que no dio ni un libro en español no se pregunta en REPOSO días
    # (Plaza & Janés, Harlequin… por nombre no traen nada; Minotauro trae Minotaur Books en inglés).
    memory = read_json(rendimiento_path(), {})
    state = read_json(recorrido_path())
    if not state or (not state['cola'] and state.get('dia', '') < day):
        queue, keys = [], []
        for name in names if names is not None else seller_names():
            short = short_name(name)
            k = key(short)
            if len(k) >= 3 and k not in keys:
                keys.append(k)
                queue.append(short)
        state = {'dia': day, 'cola': queue, 'claves': keys, 'peticiones': 0, 'sellos_leidos': 0, 'sellos_nuevos': 0,
                 'libros_es': 0, 'errores': []}
    keys = state['claves']
    counters = ('peticiones', 'sellos_leidos', 'sellos_saltados', 'sellos_nuevos', 'sellos_llenos', 'libros_es',
                'particiones', 'errores_total')
    before = {c: state.get(c, 0) for c in counters}

    def spent():
        return state['peticiones'] - before['peticiones']
    raw.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with raw.open('a', encoding='utf-8') as out:
        if state.get('reintentos_dia') != day:
            used, due = reintentar(prov, tag, day, out, max_requests // 5 if retry_budget is None else retry_budget)
            state['peticiones'] += used
            state['reintentos'], state['reintentos_dia'] = due, day
            write_json(recorrido_path(), state)
        origins = state.setdefault('origen', {})
        groups = state.setdefault('grupos', {})  # sello partido → particiones por leer y libros que van dando
        while state['cola'] and spent() < max_requests:
            entry = state['cola'][0]
            part = isinstance(entry, dict)
            if part:
                name = origin = entry['sello']
                query, node, route, level = entry['consulta'], entry['nodo'], entry['ruta'], entry['nivel']
            else:
                name, node, route, level = entry, None, [], 0
                origin = origins.get(name, name)  # una variante de escritura cuenta para el sello original
            label = entry_label(entry)
            remembered = memory.get(key(origin), {})
            if not part:
                query = remembered.get('consulta', name) if name == origin else name
                if name == origin and remembered.get('saltar_hasta', '') > day:
                    state['cola'].pop(0)
                    state['sellos_saltados'] = state.get('sellos_saltados', 0) + 1
                    continue
            done, found, saturated, failed = True, 0, False, False
            for page in range(1, pages + 1):
                if spent() >= max_requests:
                    done = False
                    break
                body = {'marketplace': 'www.amazon.es', 'partnerTag': tag, 'searchIndex': 'Books', 'brand': query,
                        'sortBy': 'NewestArrivals', 'itemCount': 10, 'itemPage': page, 'availability': 'IncludeOutOfStock',
                        'condition': 'New', 'currencyOfPreference': 'EUR', 'resources': RESOURCES}
                if node:
                    body['browseNodeId'] = node
                try:
                    payload = prov.post(SEARCH, body, prov.headers())
                except NotFound:
                    payload = {}
                except RuntimeError as exc:
                    state['errores'] = (state['errores'] + [{'sello': label, 'pagina': page, 'error': str(exc)}])[-50:]
                    state['errores_total'] = state.get('errores_total', 0) + 1
                    failed = True
                    if isinstance(exc, AccessDenied):
                        raise
                    if label not in state.setdefault('reencolados', []):
                        state['reencolados'].append(label)
                        state['cola'].append(entry)
                    break
                finally:
                    state['peticiones'] += 1
                items = [amazon_dict(i) for i in amazon_list(amazon_dict(payload.get('searchResult')).get('items'))]
                dates, spanish = [], 0
                for item in items:
                    out.write(json.dumps({'nodo': 'sello:' + label, 'ruta': route, 'item': item}, ensure_ascii=False) + '\n')
                    info = amazon_dict(item.get('itemInfo'))
                    published = amazon_dict(amazon_dict(info.get('contentInfo')).get('publicationDate')).get('displayValue')
                    if isinstance(published, str):
                        dates.append(published[:10])
                    if not is_spanish(info):
                        continue
                    spanish += 1
                    found += bool(item_isbn(info))  # un sello que solo trae Kindle/Audible tampoco aporta
                    state['libros_es'] += 1
                    maker = short_name(publisher_name(amazon_dict(info.get('byLineInfo')).get('manufacturer')))
                    k = key(maker)
                    # «Salamandra Infantil y Juvenil» ya sale buscando «Salamandra»: solo se aprende lo que no cubre ninguno.
                    if len(k) >= 3 and not any(k == c or k.startswith(c + ' ') for c in keys):
                        keys.append(k)
                        state['cola'].append(maker)
                        learned[k] = maker
                        state['sellos_nuevos'] += 1
                reached = bool(dates) and max(dates) < oldest
                # Se deja de paginar: página incompleta, página sin un solo libro en español (brand es coincidencia
                # parcial: «Minotauro» trae Minotaur Books en inglés) o página entera más antigua que el horizonte.
                if len(items) < 10 or reached:
                    break
                if not spanish:
                    # Lleno y sin llegar al horizonte, en un sello que sí publica en español: lo de español está
                    # más abajo, tapado por otra marca que casa con el nombre. Partido, cada categoría lo destapa.
                    saturated = bool(found or remembered.get('libros_es') or remembered.get('particion', {}).get('libros_es'))
                    break
                if page == pages:
                    saturated = True  # 10 páginas llenas sin llegar al horizonte
            if not done:
                break  # sin presupuesto a mitad de consulta: se repite entera la próxima vez
            group = groups.get(key(origin))
            if group and part:
                group['libros_es'] += found
            if saturated and not failed:
                state['sellos_llenos'] = state.get('sellos_llenos', 0) + 1
                kids = []
                if level < SPLIT_LEVELS and spent() < max_requests:
                    try:
                        kids = split_children(prov, tag, state, node)
                    except RuntimeError as exc:
                        state['errores'] = (state['errores'] + [{'sello': label, 'hijos': str(exc)}])[-50:]
                        state['errores_total'] = state.get('errores_total', 0) + 1
                if kids:
                    group = groups.setdefault(key(origin), {'pendientes': 0, 'libros_es': 0 if part else found})
                    group['pendientes'] += len(kids)
                    state['particiones'] = state.get('particiones', 0) + len(kids)
                    # Delante: son las novedades de esta semana que el sello entero no dejaba ver.
                    state['cola'][1:1] = [{'sello': origin, 'consulta': query, 'nodo': k, 'ruta': route + [n],
                                           'nivel': level + 1} for k, n in kids]
            state['cola'].pop(0)
            if part:
                group = groups.get(key(origin))
                if group:
                    group['pendientes'] -= 1
                    if group['pendientes'] <= 0:
                        # Partido y sin un libro en español: reposa como cualquier sello estéril.
                        groups.pop(key(origin))
                        row = memory.get(key(origin), {'nombre': origin}) | {
                            'particion': {'libros_es': group['libros_es'], 'ultima': day}, 'ultima': day}
                        if group['libros_es']:
                            row.pop('saltar_hasta', None)
                        else:
                            row['saltar_hasta'] = (date.fromisoformat(day) + timedelta(days=REPOSO)).isoformat()
                        memory[key(origin)] = row
                        write_json(rendimiento_path(), memory)
            else:
                state['sellos_leidos'] += 1
                if not failed and not any(e.get('sello') == name for e in state['errores']):
                    tried = state.setdefault('variantes_probadas', [])
                    untried = [v for v in spelling_variants(origin) if f'{key(origin)}|{key(v)}' not in tried and v != query]
                    split = key(origin) in groups
                    if not found and untried and not split:
                        # Estéril con esta escritura: el papel suele estar indexado con otra (sin tilde, con
                        # «Editorial»). Se prueba la siguiente antes de dejar el sello en reposo.
                        tried.append(f'{key(origin)}|{key(untried[0])}')
                        origins[untried[0]] = origin
                        state['cola'].append(untried[0])
                    else:
                        # Partido: el reposo lo decide el total de sus particiones, no esta consulta.
                        memory[key(origin)] = {'nombre': origin, 'libros_es': found, 'ultima': day} | (
                            {'consulta': query} if found and query != origin else {}) | (
                            {'particion': remembered['particion']} if 'particion' in remembered else {}) | (
                            {'saltar_hasta': (date.fromisoformat(day) + timedelta(days=REPOSO)).isoformat()}
                            if not found and not split else {})
                        write_json(rendimiento_path(), memory)
            out.flush()
            write_json(recorrido_path(), state)
            write_json(WORK / 'sellos.json', learned)
    state['segundos'] = round(time.monotonic() - started)
    write_json(recorrido_path(), state)
    report = {c: state.get(c, 0) - before[c] for c in counters}
    report['errores'] = report.pop('errores_total')
    return report | {'reintentos': state.get('reintentos', 0) if state.get('reintentos_dia') == day else 0,
                     'segundos': state['segundos'], 'recorrido_desde': state['dia'],
                     'sellos_pendientes': sum(isinstance(e, str) for e in state['cola']),
                     'particiones_pendientes': sum(isinstance(e, dict) for e in state['cola']), 'raw': str(raw)}


# ---------------------------------------------------------------- 2. transformar

def text(value):
    value = amazon_dict(value).get('displayValue')
    return ' '.join(value.split()) if isinstance(value, str) else ''


def publisher_name(value):
    """Nombre de sello o ''. Los autoeditados traen como fabricante su ISBN («978-628-01-9180-5»): sin una
    letra no es un sello, ni para la ficha ni para aprenderlo en el radar."""
    name = text(value)
    return name if re.search(r'[^\W\d_]', name) else ''


def person(name):
    """«García Márquez, Gabriel» → «Gabriel García Márquez»; «ELI CYMET» → «Eli Cymet».
    «Cadoche y Anne de Montarlot, Elisabeth» → «Elisabeth Cadoche y Anne de Montarlot» (split_authors separa después)."""
    from reading_intake_core import clean_author
    name = ' '.join(str(name).split())
    parts = [p.strip() for p in name.split(',')]
    if (len(parts) == 2 and all(parts) and not re.search(r'\b(?:y|and|et)\b', parts[1])
            and not re.fullmatch(r'(?:jr|sr|hijo|ii|iii|iv|varios|otros)\.?', key(parts[1]))):  # «Juan Pérez, Jr.» ya está bien
        name = parts[1] + ' ' + parts[0]
    folded = re.sub(r'[\W_]', '', key(name))
    if folded in {'aavv', 'vvaa', 'varios', 'variosautores', 'vautores', 'vvautores', 'autoresvarios'}:
        return 'Varios autores'
    if folded in {'anonimo', 'anonima', 'anonymous'}:
        return 'Anónimo'
    return clean_author(name)


def item_isbn(info):
    eans = [isbn13(v) for v in amazon_list(amazon_dict(amazon_dict(info.get('externalIds')).get('eans')).get('displayValues'))
            if isinstance(v, str)]
    found = [i for i in eans if i and i.startswith(('978', '979'))]
    return next((i for i in found if i.startswith(('97884', '97913'))), found[0] if found else None)


def languages(info):
    """Idiomas en que está la edición. Amazon añade el «Idioma original» de la obra: con él, 306 ediciones en
    catalán, gallego, euskera o inglés de obras escritas en español pasaban por castellanas (descarga del
    2026-11-06). Si hay idioma «Publicado» manda ese; si no, vale cualquiera menos el original."""
    values = [amazon_dict(v) for v in amazon_list(amazon_dict(amazon_dict(info.get('contentInfo')).get('languages'))
                                                  .get('displayValues'))]
    values = [v for v in values if isinstance(v.get('displayValue'), str)]
    published = [v for v in values if key(v.get('type') or '') == 'publicado']
    chosen = published or [v for v in values if key(v.get('type') or '') != 'idioma original']
    return [key(v['displayValue']) for v in chosen]


def subjects(item, path):
    """Materias del libro: sus nodos de Amazon (de más concreto a más general) y la ruta del recorrido."""
    names = []
    for node in amazon_list(amazon_dict(item.get('browseNodeInfo')).get('browseNodes')):
        current = amazon_dict(node)
        while current:
            names.append(current.get('displayName') or current.get('contextFreeName') or '')
            current = amazon_dict(current.get('ancestor'))
    names += list(reversed(path or []))
    out, seen = [], set()
    for name in names:
        name = ' '.join(str(name).split())
        name = NODE_ALIASES.get(key(name), name)
        if name and key(name) not in GENERIC_NODES and not STORE_NODES.match(key(name)) and key(name) not in seen:
            seen.add(key(name))  # «Novela histórica» y «Novela Historica» son la misma plaza
            out.append(name)
    return out


ADULT_TOPICS = {'Familia y crianza', 'Autoayuda', 'Salud', 'Psicología', 'Economía', 'Derecho'}
AUDIENCE_SUBJECTS = ('Infantil', 'Novela juvenil', 'Juvenil')


def record_subjects(item, materias):
    """Las tres materias de género y, aparte, las de público, que no entran en el corte: «Infantil» es el nodo más
    general y el corte a tres lo dejaba fuera (Narnia como terror, 25/11). «Infantil» sigue a la mayoría de ramas
    (reading_taxonomy.node_audience): se añade si dominan las infantiles y se quita si dominan las de adultos."""
    audience = node_audience(item)
    ordered = sorted(materias, key=lambda m: m not in ('Cómic y novela gráfica', 'Guías y referencia'))
    kept, genres = [], 0
    for m in ordered:  # el orden se conserva: las de público no cuentan en el corte, pero no saltan delante
        if m in AUDIENCE_SUBJECTS:
            if not (m == 'Infantil' and audience == 'otro'):
                kept.append(m)
        elif genres < 3:
            kept.append(m)
            genres += 1
    if audience == 'infantil' and 'Infantil' not in kept:
        kept.insert(0, 'Infantil')
    return kept


def node_subjects(item):
    """Materias del mapa cerrado por rama de nodos, de lo concreto a lo general. En cada nivel cuenta antes el
    nombre sin contexto («Novelas románticas y paranormales para jóvenes»), que no es ambiguo, que el visible
    («Paranormal»)."""
    found = []
    for node in amazon_list(amazon_dict(item.get('browseNodeInfo')).get('browseNodes')):
        current, level = amazon_dict(node), 0
        # «Vida familiar» o «Emociones y sentimientos» dentro de «Infantil» son temas de un cuento, no un libro de
        # crianza ni de autoayuda (35 libros infantiles con «Desarrollo personal», 25/11).
        skip = ADULT_TOPICS if node_root(node) == 'infantil' else set()
        while current:
            for name in (current.get('contextFreeName'), current.get('displayName')):
                name = ' '.join(str(name or '').split())
                subject = SUBJECT_OF_NODE.get(key(NODE_ALIASES.get(key(name), name)))
                if subject in skip:
                    break
                if subject:
                    found.append((level, subject))
                    break
            current, level = amazon_dict(current.get('ancestor')), level + 1
    # Amazon no garantiza el orden de las ramas: el resultado (y el corte a tres) no debe depender de él.
    return list(dict.fromkeys(subject for _, subject in sorted(found)))


NON_FICTION_SUBJECTS = {'Biografías y memorias', 'Filosofía', 'Historia', 'Psicología', 'Ensayo', 'Guías y referencia',
                        'Cocina', 'Autoayuda', 'Familia y crianza', 'Salud', 'Economía', 'Ciencia', 'Tiempo libre',
                        'Religión y espiritualidad', 'Derecho', 'Poder y política', 'Viajes', 'Arte y diseño'}
FICTION_SUBJECTS = {'Narrativa contemporánea', 'Aventuras', 'Fantasía', 'Novela histórica', 'Clásicos', 'Misterio',
                    'Terror', 'Romance', 'Ciencia ficción', 'Relatos'}


def public_subjects(materias):
    """«Libros juveniles» es un público: sin ficción y con no ficción, «Novela juvenil» pasa a «Juvenil», que la
    clasificación lee como sección (público juvenil, sin género). Origen: B0HPDWJ7SJ, «Manifiesto comunista»."""
    if set(materias) & NON_FICTION_SUBJECTS and not set(materias) & FICTION_SUBJECTS:
        return ['Juvenil' if m == 'Novela juvenil' else m for m in materias]
    return list(materias)


def node_names(item):
    """Nombres de los nodos para el diagnóstico de lo no mapeado: el contextual, que es el que se añade al mapa."""
    names = []
    for node in amazon_list(amazon_dict(item.get('browseNodeInfo')).get('browseNodes')):
        current = amazon_dict(node)
        while current:
            name = ' '.join(str(current.get('contextFreeName') or current.get('displayName') or '').split())
            if name and key(name) not in GENERIC_NODES and not STORE_NODES.match(key(name)):
                names.append(name)
            current = amazon_dict(current.get('ancestor'))
    return list(dict.fromkeys(names))


def sales_rank(record):
    rank = amazon_dict(amazon_dict(amazon_dict(record.get('item')).get('browseNodeInfo')).get('websiteSalesRank')).get('salesRank')
    if isinstance(rank, str) and rank.strip().isdigit():
        rank = int(rank)
    return rank if isinstance(rank, int) and not isinstance(rank, bool) and rank > 0 else float('inf')


class Rejected(Exception):
    pass


def to_record(entry, day, proper=None):
    """Un resultado de Amazon → registro con la forma que espera make_book. Lanza Rejected(motivo)."""
    item = amazon_dict(entry.get('item'))
    info = amazon_dict(item.get('itemInfo'))
    asin = item.get('asin', '')
    isbn = item_isbn(info)
    if not isbn:
        raise Rejected('sin ISBN-13')
    langs = languages(info)
    spanish = any(spanish_language(l) for l in langs)
    if langs and not spanish:
        raise Rejected('idioma: ' + ', '.join(sorted(set(langs)))[:60])
    if not langs and not isbn.startswith(('97884', '97913')):
        raise Rejected('sin idioma y con ISBN extranjero')
    title = tidy_title(text(info.get('title')), proper)
    if not title or not titulo_legible(title):  # misma prueba que el contrato: «A» o «.» no identifican un libro
        raise Rejected('sin título')
    byline = amazon_dict(info.get('byLineInfo'))
    contributors = [amazon_dict(c) for c in amazon_list(byline.get('contributors'))]
    authors = [person(c['name']) for c in contributors if isinstance(c.get('name'), str)
               and key(c.get('role', '') or c.get('roleType', '')) in AUTHOR_ROLES]
    if not authors:
        authors = [person(c['name']) for c in contributors if isinstance(c.get('name'), str)][:3]
    # Mismo contrato que el control (normalize-reading-authors.py --check): una persona por elemento,
    # sin usuarios de redes («Lorena Gascón @lapsicologajaputa») ni parejas en una sola cadena.
    # Y con la grafía de la ficha de autor que ya existe («H.P. Lovecraft» -> «H. P. Lovecraft»).
    from reading_intake_core import canonical_authors, split_authors
    authors = canonical_authors(split_authors(a for a in authors if a))
    if not authors:
        raise Rejected('sin autoría')
    publisher = publisher_name(byline.get('manufacturer')) or publisher_name(byline.get('brand'))
    if not publisher:
        raise Rejected('sin editorial')
    # Solo libros con editorial (David, 23/12): un alta autopublicada no se monta. Mismo detector que el contrato
    # (reading_autopublicado, el que marca `autopublicado` en cada carga); no es reintentable, se descarta.
    from reading_autopublicado import motivo as autopublicado
    if why := autopublicado({'isbn13': isbn, 'asin': asin, 'editorial': publisher, 'autores': authors}):
        raise Rejected('autopublicado: ' + why)
    binding_text = text(amazon_dict(info.get('classifications')).get('binding'))
    # «Tapa blanda (Bunko)» (manga) es tapa blanda: la variante entre paréntesis no cambia el formato.
    fmt = PRINT_BINDINGS.get(key(binding_text)) or BINDINGS.get(key(binding_text)) or BINDINGS.get(key(re.sub(r'\s*\([^)]*\)\s*$', '', binding_text or '')))
    if not fmt or fmt == 'audiolibro':  # el catálogo es de libros para leer: un audiolibro no es su edición
        raise Rejected('encuadernación: ' + (binding_text or 'vacía'))
    content = amazon_dict(info.get('contentInfo'))
    published = text(content.get('publicationDate')) or text(amazon_dict(info.get('productInfo')).get('releaseDate'))
    if not re.match(r'\d{4}-\d{2}-\d{2}', published):
        raise Rejected('sin fecha de publicación')
    if not dia_valido(published):
        raise Rejected('fecha de publicación imposible: ' + published[:10])
    if lejana(published[:10], date.fromisoformat(day)):
        raise Rejected('sale a más de seis meses: ' + published[:10])
    pages = amazon_dict(content.get('pagesCount')).get('displayValue')
    nodes = subjects(item, entry.get('ruta'))
    # Un producto para rellenar, colorear o estudiar idiomas no es un libro de lectura aunque Amazon lo venda como
    # libro (non_reading_reason es la misma prueba que retira los ya publicados en la cuarentena).
    if why := non_reading_reason(title, nodes):
        raise Rejected('no es un libro de lectura: ' + why)
    materias = public_subjects(dict.fromkeys(node_subjects(item) + [SUBJECT_OF_NODE[key(n)] for n in nodes if key(n) in SUBJECT_OF_NODE]))
    materias = materias or broad_subjects(nodes) or materia_de_rutas(entry.get('categorias'))
    record = {
        'isbn13': isbn, 'asin': asin, 'titulo': title, 'autores': authors, 'editorial': publisher,
        'encuadernacion': binding_text[:1].upper() + binding_text[1:], 'formato_edicion': fmt,
        # Quitar el público nunca deja al libro sin nada: con una sección de Amazon reconocida, esa es su materia.
        'materias': record_subjects(item, materias) or materia_de_rutas(entry.get('categorias')) or materias
        or materia_de_estudio(entry.get('categorias'), publisher), 'palabras_clave': [], 'nodos': nodes[:12],
        'fecha_publicacion_edicion': published[:10], 'precision_fecha': 'dia',
        'numero_paginas': pages if isinstance(pages, int) and 2 < pages < 10000 else None,
        'portada_fuente_url': f'https://www.amazon.es/dp/{asin}', 'cover_use_basis': COVER_BASIS,
        'fuente_bibliografica_url': f'https://www.amazon.es/dp/{asin}',
        'item': item,
    }
    return record


def transformar(day, catalogue, write_pending=True):
    """raw → candidatos.json (uno por obra) y fallos de esta fase."""
    from reading_intake_pipeline import classify, work_key  # import tardío: carga el builder
    from reading_editorial_sources import SourceError
    raw = WORK / 'raw' / f'{day}.jsonl'
    if not raw.exists():
        raise SystemExit(f'No hay descarga para {day}: {raw}')
    known_isbn = {b.get('isbn13') for b in catalogue['libros']}
    # Libros del catálogo sin enlace directo: si Amazon devuelve su ISBN, el item no se tira, se guarda para
    # que «aplicar» les ponga formatos y precio (microcorrección, no alta).
    linkless = {b.get('isbn13') for b in catalogue['libros'] if b.get('estado') == 'publicado' and not b.get('formatos_compra')}
    links = defaultdict(list)
    known_work = {work_key(b['titulo'], b['autores']): b.get('isbn13') for b in catalogue['libros']}
    proper = proper_words(catalogue)
    by_work, failures, seen, complete = defaultdict(list), [], set(), set()
    total, best = 0, {}
    # Casos 17 y 18 de la ronda 2 GPT (25/11): el raw se escribe en modo añadir y un corte a mitad de línea dejaba
    # un JSON partido que tumbaba la fase entera; un item sin ASIN se juntaba con los demás bajo la clave None.
    # Lo ilegible y lo que no trae ASIN se anota como fallo y se sigue.
    for number, entry in lineas_jsonl(raw):
        if entry is ILEGIBLE:
            failures.append({'fase': 'transformar', 'motivo': f'línea {number} del raw ilegible'})
            continue
        asin = amazon_dict(entry.get('item') if isinstance(entry, dict) else None).get('asin')
        if not isinstance(asin, str) or not ASIN.fullmatch(asin):
            failures.append({'fase': 'transformar', 'motivo': f'línea {number} del raw sin ASIN'})
            continue
        # El mismo libro sale por varias búsquedas; se queda la aparición con la clasificación más completa.
        if asin not in best or len(node_names(entry['item'])) > len(node_names(best[asin]['item'])):
            best[asin] = entry
    for asin, entry in best.items():
        if asin in seen:
            continue
        seen.add(asin)
        total += 1
        found = item_isbn(amazon_dict(amazon_dict(entry.get('item')).get('itemInfo')))
        if found in linkless:
            links[found].append(entry['item'])
            complete.add(asin)
            failures.append({'asin': asin, 'isbn13': found, 'fase': 'transformar', 'motivo': 'enlace para un libro del catálogo'})
            continue
        try:
            record = to_record(entry, day, proper)
            if entry.get('ficha') is not None:  # leída por el lector: trae sinopsis, saga, medidas y su Kindle
                record.update(amazon_dict(entry.get('extra')), ficha=entry['ficha'], leida=entry.get('leida'),
                              categorias=entry.get('categorias') or [])
                record['otras'] = amazon_list(entry.get('otras'))
        except Rejected as exc:
            failures.append({'asin': asin, 'fase': 'transformar', 'motivo': str(exc)} | ({'isbn13': found} if found else {}))
            continue
        except UNEXPECTED as exc:
            failures.append({'asin': asin, 'fase': 'transformar', 'motivo': f'error inesperado: {type(exc).__name__}: {exc}'[:240]})
            continue
        try:
            # Solo nodos de escaparate: sin materia no hay dónde mostrarlo. Amazon suele asignarla días
            # después, así que se vuelve a pedir (pendientes) en vez de publicarlo sin clasificar.
            classify(dict(record), {**catalogue, 'categorias': list(catalogue.get('categorias', []))})
        except SourceError:
            # Con nodos que no están en el mapa, reintentar no cambia nada: va a revisión con los nodos,
            # que son la lista de lo que falta por mapear (AMAZON_SUBJECTS).
            nodes = node_names(entry['item']) or record.get('nodos') or []
            failures.append({'asin': asin, 'isbn13': record['isbn13'], 'fase': 'transformar',
                             'motivo': 'materia sin mapear' if nodes else 'sin materia'} | ({'nodos': nodes} if nodes else {}))
            continue
        except UNEXPECTED as exc:
            failures.append({'asin': asin, 'isbn13': record.get('isbn13'), 'fase': 'transformar',
                             'motivo': f'error inesperado: {type(exc).__name__}: {exc}'[:240]})
            continue
        complete.add(asin)
        if record['isbn13'] in known_isbn:
            failures.append({'asin': asin, 'isbn13': record['isbn13'], 'fase': 'transformar', 'motivo': 'ya en el catálogo'})
            continue
        work = work_key(record['titulo'], record['autores'])
        if work in known_work:
            failures.append({'asin': asin, 'isbn13': record['isbn13'], 'fase': 'transformar',
                             'motivo': 'otra edición de una obra del catálogo', 'obra': known_work[work]})
            continue
        by_work[work].append(record)
    candidates, chosen = [], set()
    for records in by_work.values():
        # Una ficha por obra: la edición en papel española; las demás aportan sus formatos y precios.
        records.sort(key=lambda r: (EDITION_PREFERENCE.index(r['formato_edicion']), not r['isbn13'].startswith(('97884', '97913'))))
        main, others = records[0], records[1:]
        # Dos ASIN con el mismo ISBN y títulos distintos caen en obras distintas (09/11: isbn-9791388351112).
        # La ficha se identifica por el ISBN: solo entra la primera; la otra iría a la misma id.
        if main['isbn13'] in chosen:
            failures.append({'asin': main.get('asin'), 'isbn13': main['isbn13'], 'fase': 'transformar',
                             'motivo': 'mismo ISBN que otro candidato de la tanda'})
            continue
        chosen.add(main['isbn13'])
        main['otras_ediciones'] = [i for r in records for i in r.pop('otras', [])] + [o['item'] for o in others]
        candidates.append(main)
    write_json(WORK / f'candidatos-{day}.json', candidates)
    write_json(enlaces_path(day), links)
    rejected = record_rejections(day, failures, chosen | known_isbn)
    # Un rechazo definitivo también sale de la cola por ASIN: su fila no avanzaba y se volvía a pedir cada noche.
    complete |= {f['asin'] for f in failures if final_rejection(f) and f.get('asin')}
    pending, popped = update_pending(day, failures, complete, write_pending)
    return {'leidos': total, 'candidatos': len(candidates), 'pendientes': len(pending), 'enlaces': len(links),
            'rechazados': rejected,
            'fallos': failures, 'resueltos': popped, 'cola': pending}


# ---------------------------------------------------------------- 3. aplicar

LEGAL_FORM = re.compile(r'[\s,]+(?:S\.?\s?A\.?\s?S\.?|S\.?\s?A\.?\s?U\.?|S\.?\s?L\.?\s?U\.?|S\.?\s?L\.?|S\.?\s?A\.?|S\.?\s?C\.?\s?P\.?)\s*$', re.I)
PREFIX = re.compile(r'^(?:Editorial|Ediciones)\s+(?=\S{4})', re.I)
# Clave de sello (publisher_key): vive en reading_catalogue_publishers para que el alta de fichas, la carga y el
# contrato de data/reading-publishers.json usen el mismo detector de duplicados (23/12).
from reading_catalogue_publishers import publisher_key  # noqa: E402


def publisher_key_index(directory, catalogue):
    """Clave → sello, solo cuando la clave señala uno. Si choca un sello del directorio con uno del catálogo
    («Maeva» y «Maeva Ediciones»), gana el del directorio, que es el que se enlaza primero."""
    found = {}
    for kind, entries in (('directorio', directory), ('catalogo', catalogue)):
        for entry in entries:
            for name in [entry['nombre'], *entry.get('alias', [])]:
                if k := publisher_key(name):
                    found.setdefault(k, {}).setdefault(kind, set()).add(entry['slug'])
    index = {}
    for k, kinds in found.items():
        slugs = kinds.get('directorio') or kinds.get('catalogo')
        if len(slugs) == 1:
            index[k] = (next(iter(slugs)), 'directorio' if 'directorio' in kinds else 'catalogo')
    return index


def pending_creation_path():
    """Autores y sellos que aparecen en libros publicados sin ficha propia: se crean aparte, por lotes."""
    return WORK / 'pendientes-creacion.json'


def priorizar(candidates, day, limit, known_authors=None, novelty_authors=None):
    """Altas de esta pasada, en el orden de David (26/12): presente y futuro semana a semana desde hoy, después lo salido
    en los últimos FRESH_BACK días (también por semanas, la última primero) y al final el fondo, autor por autor.
    Dentro de cada semana, en una primera vuelta un libro por día y género (el más vendido): así cada día de la página
    de novedades tiene de todo antes de que un género llene el cupo. El resto se aplaza (vuelve a la cola de pendientes).

    Hasta el 26/12 la distancia a hoy era absoluta (lo salido ayer pasaba delante de lo de pasado mañana), la vuelta por
    género recorría los seis meses antes de acabar esta semana y una cuarta parte del cupo era de los que más llevaban
    aplazados, casi siempre fondo."""
    from author_names import author_key
    today = date.fromisoformat(day)
    limit = max(0, limit)   # un cupo negativo recortaría por el final con [:-n] y se llevaría casi todo
    seen_isbn, unique = set(), []
    for record in candidates:   # un ISBN repetido (misma edición por dos vías) ocupa un solo hueco del cupo
        isbn = str(record.get('isbn13') or '')
        if isbn and isbn in seen_isbn:
            continue
        seen_isbn.add(isbn)
        unique.append(record)
    candidates = unique

    def days_to(record):
        published = dia_valido(record.get('fecha_publicacion_edicion'))   # fecha imposible (2026-11-31): no es novedad
        return (date.fromisoformat(published) - today).days if published else None

    def is_fresh(record):
        days = days_to(record)
        return days is not None and days >= -FRESH_BACK

    def closeness(record):
        days = days_to(record)
        return (0, days // 7, days) if days >= 0 else (1, (-days - 1) // 7, -days)
    fresh = sorted((r for r in candidates if is_fresh(r)), key=lambda r: (closeness(r), sales_rank(r)))
    slots, turn = set(), {}   # 0: el más vendido de su día y género; 1: los demás de esa semana
    for record in fresh:
        slot = (days_to(record), ((record.get('materias') or [''])[0]))
        turn[id(record)] = int(slot in slots)
        slots.add(slot)
    fresh.sort(key=lambda r: (closeness(r)[:2], turn[id(r)]))
    old_books = [r for r in candidates if not is_fresh(r)]

    # Fondo por autor (13/12): autores en orden de su libro más vendido y todos sus libros juntos, para ir
    # completando autores (las fichas de texto salen mejor por autor). Sin autor, cada libro va solo.
    def author_of(record):
        names = record.get('autores') or []
        return author_key(names[0]) if names else ''   # «H.P. Lovecraft» y «H. P. Lovecraft» son un autor
    best = {}
    for record in old_books:
        if author_of(record):
            best[author_of(record)] = min(best.get(author_of(record), float('inf')), sales_rank(record))
    # Escalones del fondo (13/12): 0 autores de las novedades de esta pasada (traer toda su obra), 1 autores que
    # ya tienen ficha, 2 autores nuevos: presente-futuro → su autor → autores con ficha → descubrir autores.
    # `novelty_authors`: autores de novedades ya publicadas en el catálogo (sus libros de hoy no son novedad, pero
    # su obra completa sigue siendo la segunda prioridad).
    # `novelty_authors`: {autor: días hasta su novedad más cercana}. Dentro del escalón 0 van antes los autores cuya
    # novedad está más cerca de hoy, como en la búsqueda por autor.
    near = {}
    for r in candidates:
        if is_fresh(r):
            distance = abs(days_to(r))
            for a in r.get('autores') or []:
                near[author_key(a)] = min(near.get(author_key(a), distance), distance)
    for a, distance in dict(novelty_authors or {}).items():
        near[author_key(a)] = min(near.get(author_key(a), distance), distance)
    fresh_names = set(near)
    known_names = {author_key(a) for a in (known_authors or ())}

    def tier(record):
        names = {author_key(a) for a in (record.get('autores') or [])}
        if names & fresh_names:
            return 0, min(near[n] for n in names & fresh_names)
        return (1 if names & known_names else 2), 0
    backlist = sorted(old_books, key=lambda r: (tier(r), best.get(author_of(r), sales_rank(r)), author_of(r), sales_rank(r),
                                                [-ord(c) for c in r.get('fecha_publicacion_edicion') or '']))
    ordered = fresh + backlist
    return ordered[:limit], ordered[limit:]


def registrar_ingesta(root, day, books):
    """Registro de procedencia en data/reading-intake-state.json: cada libro automático (isbn-) publicado
    consta allí. import-reading-sheet.py exige ese registro para conservar los libros que no vienen de la hoja."""
    path = root / 'data/reading-intake-state.json'
    state = read_json(path, {'schema_version': 1, 'items': {}})
    for book in books:
        entry = 'isbn13:' + book['isbn13']
        previous = state['items'].get(entry, {})
        state['items'][entry] = {**previous, 'isbn13': book['isbn13'], 'estado_ingesta': 'publicado',
                                 'libro_id': book['id'], 'fuente': 'amazon_catalogo',
                                 'primera_deteccion': previous.get('primera_deteccion', day),
                                 'publicado_en': previous.get('publicado_en', day)}
    state['items'] = dict(sorted(state['items'].items()))
    write_json(path, state)


def price_book(book, offers, day):
    """Guarda las ofertas y marca el libro como revisado hoy en Amazon, haya o no oferta.

    La revisión es la que lee el barrido diario de precios para saber a quién le toca y la que la CI exige a todo
    libro con precio (test_market_published_offer_chronology). Guardar precios sin marcarla tumbó la puerta.
    """
    if offers:
        store_prices(book, offers, day)
    book['precios_amazon_revision'] = day


PORTADAS_A_LA_VEZ = 4


def cover_for(record, fetch_image, convert, typographic):
    """Cubierta de la edición que trae la API (images.primary.large, a tamaño completo); la tipográfica solo
    si Amazon no da imagen o la que da no vale. Devuelve (imagen, miniatura, medidas, real)."""
    url = api_cover_url(record.get('item'))
    if url:
        try:
            image, small, dimensions = convert(fetch_image(url))
            record['portada_fuente_url'], record['cover_use_basis'] = url, AMAZON_COVER_BASIS
            return image, small, dimensions, True
        except Exception:  # noqa: BLE001 - imagen marcador, pequeña o caída del CDN: tipográfica
            pass
    return (*typographic(record), False)


def portadas(records, fetch_image, convert, typographic):
    """{id(record): futuro de su `cover_for`}, varias a la vez.

    27/12: en serie, 1.870 portadas (0,2 s de descarga y 0,7 de conversión) eran 30 min de cada carga. Pillow suelta el
    intérprete al convertir. El error de una sale al pedir su resultado: sigue siendo de su libro y no del lote."""
    pool = ThreadPoolExecutor(PORTADAS_A_LA_VEZ)
    futures = {id(r): pool.submit(cover_for, r, fetch_image, convert, typographic) for r in records}
    pool.shutdown(wait=False)
    return futures


def relink_published(books, resolve, skip=frozenset()):
    """Reparación en origen: un libro publicado sin enlace a sello cuyo sello ya tiene ficha se enlaza.

    `resolve(nombre)` es `publisher_for` de la carga. Cubre la clase entera (el sello pudo tener ficha después del alta,
    o el libro entró cuando su modelo editorial no era enlazable). Idempotente; nunca toca un libro ya enlazado ni
    inventa fichas: sin ficha, el libro se queda como estaba. Devuelve cuántos enlaza."""
    count = 0
    for book in books:
        if book.get('editorial_slug') or book.get('editorial_catalogo_slug') or not book.get('editorial'):
            continue
        if book.get('id') in skip or book.get('estado') != 'publicado':
            continue
        found = resolve(book['editorial'])
        if not found.get('slug'):
            continue
        book['editorial_catalogo_slug' if found.get('catalogo') else 'editorial_slug'] = found['slug']
        book['editorial'] = found['name']
        count += 1
    return count


def publisher_resolver(root=ROOT):
    """Resolución local compartida por las altas y la recuperación de datos."""
    from reading_catalogue_publishers import display_name
    from reading_intake_core import display_publisher, normalize_text, publisher_slug
    from reading_intake_publishers import resolve_publishers

    store = read_json(root / 'data/reading-publishers.json', {'schema_version': 1, 'editoriales': []})
    registry = read_json(root / 'data/editoriales.json')
    intake = read_json(root / 'data/reading-intake-config.json')
    allowed = resolve_publishers(registry, intake.get('publisher_aliases', []), include_existing=True)
    by_slug = {p['slug']: p for p in allowed}
    catalogue_names = {normalize_text(p['nombre']): p for p in store['editoriales']}
    catalogue_slugs = {p['slug']: p for p in store['editoriales']}
    key_index = publisher_key_index([{'nombre': p['name'], 'slug': p['slug'], 'alias': p.get('aliases', [])}
                                     for p in allowed], store['editoriales'])

    def publisher_for(name):
        # Amazon escribe el sello con forma jurídica o prefijo («Norma Editorial, S.a.», «Editorial Almuzara»):
        # se prueban esas variantes contra el directorio y el catálogo antes de darlo por desconocido.
        bare = LEGAL_FORM.sub('', name).strip(' ,')
        core = PREFIX.sub('', bare)
        tail = re.sub(r'\s+Editorial$', '', core, flags=re.I)
        for variant in dict.fromkeys((name, bare, core, tail, f'{tail} Editorial')):
            slug = publisher_slug(variant, allowed)
            if slug:
                return {'name': by_slug[slug]['name'], 'slug': slug}
            found = catalogue_names.get(normalize_text(variant))
            if found:
                return {'name': found['nombre'], 'slug': found['slug'], 'catalogo': True}
        slug, kind = key_index.get(publisher_key(name), (None, None))
        if kind == 'directorio':
            return {'name': by_slug[slug]['name'], 'slug': slug}
        if kind == 'catalogo':
            return {'name': catalogue_slugs[slug]['nombre'], 'slug': slug, 'catalogo': True}
        # Sello desconocido: el libro sale con el nombre en texto, sin enlace. Crear su ficha es trabajo aparte
        # (lista de pendientes de creación), no de la ingesta diaria.
        return {'name': display_publisher(display_name(name) or name), 'slug': None}

    return publisher_for


def reparar_local(catalogue, root=ROOT, *, resolve=None, skip=frozenset()):
    """Reparadores idempotentes sin red; el llamador valida y guarda el catálogo."""
    from reading_taxonomy import apply_derived

    relinked = relink_published(catalogue['libros'], resolve or publisher_resolver(root), skip)
    apply_derived(catalogue)
    return {'sellos_reenlazados': relinked}


def aplicar(day, tag, candidates, transform_failures, root=ROOT, fetch_image=fetch_amazon_image):
    from reading_intake_pipeline import amazon_cover_bytes, builder, classify, make_book, texts
    from reading_ttl_source import typographic_cover

    catalogue = catalogue_store.load(root / 'data/reading-catalogue.json')
    base_categories = {c['id'] for c in catalogue['categorias']}
    publisher_for = publisher_resolver(root)
    known_authors = {a['nombre'] for a in
                     read_json(root / 'data/reading-authors.json', {'autores': []}).get('autores', [])}
    from author_names import author_key
    known_author_keys = {author_key(n) for n in known_authors}
    waiting = read_json(pending_creation_path(), {'editoriales': {}, 'autores': {}})
    pending_keys = {}
    for pending in waiting['editoriales']:
        pending_keys.setdefault(publisher_key(pending) or pending, pending)
    now = datetime.now(timezone.utc)
    failures = list(transform_failures)
    added = {}

    def note(kind, name, isbn):
        if kind == 'editoriales':  # «GTM Ediciones» y «GTM Ediciones C.b.» son un solo sello por crear
            name = pending_keys.setdefault(publisher_key(name) or name, name)
        entry = waiting[kind].setdefault(name, {'libros': 0, 'primera': day, 'ejemplos': []})
        entry['libros'] += 1
        if len(entry['ejemplos']) < 3 and isbn not in entry['ejemplos']:
            entry['ejemplos'].append(isbn)

    published = {b['id'] for b in catalogue['libros']}
    covers = portadas([r for r in candidates if 'isbn-' + str(r.get('isbn13')) not in published],
                      fetch_image, amazon_cover_bytes, typographic_cover)
    for record in candidates:
        if 'isbn-' + str(record.get('isbn13')) in published | added.keys():
            # Una id repetida rompería la cuarentena: al apartar una copia se borra la portada de la otra.
            failures.append({'asin': record.get('asin'), 'isbn13': record.get('isbn13'), 'fase': 'aplicar',
                             'motivo': 'id repetida en el catálogo o en la tanda'})
            continue
        try:
            publisher = publisher_for(record['editorial'])
            record['editorial'] = publisher['name']
            image, small, dimensions, real = covers[id(record)].result()
            if not real:
                # Solo entran libros con cubierta (David, 20/12): sin ella el alta no se publica y `reencolar` la
                # vuelve a pedir con el calendario de reintentos hasta que Amazon publique la imagen.
                raise Rejected('sin portada')
            path = '/assets/reading-covers/isbn-' + record['isbn13'] + '.webp'
            book = make_book(record, publisher, tag, day, path, dimensions)
            book['portada_sustituida'] = True
            if not publisher['slug']:
                book.pop('editorial_slug', None)
            offers = []
            for item in [record['item'], *record.get('otras_ediciones', [])]:
                offers += select_offers(book, {'searchResult': {'items': [item]}}, tag, now)
            price_book(book, offers, day)
            if record.get('ficha'):
                ficha_al_libro(book, record, day)
            categories = classify(record, catalogue)
            catalogue['libros'].append(book)
            catalogue['libro_categorias'] += [{'libro_id': book['id'], 'categoria_id': c} for c in dict.fromkeys(categories)]
            added[book['id']] = (path, image, small, record)
        except Exception as exc:  # noqa: BLE001 - el lote sigue; el motivo queda registrado
            record['rechazo'] = str(exc)[:80]  # a la cola con su porqué: 410 esperaban portada y no se sabía (26/12)
            failures.append({'asin': record.get('asin'), 'isbn13': record.get('isbn13'), 'fase': 'aplicar',
                             'motivo': f'{type(exc).__name__}: {exc}'[:200]})
    # Microcorrección: formatos y precio para libros ya publicados que no tenían enlace directo. Cada uno se
    # valida solo; si no pasa, vuelve a como estaba (nunca tumba el lote).
    linked, links = 0, read_json(enlaces_path(day), {})
    # Relaciones por libro una sola vez: filtrarlas dentro del bucle era libros enlazados × relaciones (crece con
    # el catálogo). El bucle no añade ni quita relaciones, así que el índice sigue valiendo.
    rels_by_book = {}
    if links:
        for r in catalogue['libro_categorias']:
            rels_by_book.setdefault(r['libro_id'], []).append(r)
    for book in catalogue['libros']:
        items = links.get(book.get('isbn13')) if links and not book.get('formatos_compra') else None
        if not items:
            continue
        before = json.loads(json.dumps(book))
        try:
            offers = select_offers(book, {'searchResult': {'items': items}}, tag, now)
            if not offers:
                continue
            price_book(book, offers, day)
            builder.validate({'schema_version': 1, 'categorias': catalogue['categorias'], 'libros': [book],
                              'libro_categorias': rels_by_book.get(book['id'], [])}, root)
            linked += 1
        except Exception as exc:  # noqa: BLE001
            book.clear()
            book.update(before)
            failures.append({'isbn13': book.get('isbn13'), 'fase': 'enlazar', 'motivo': f'{type(exc).__name__}: {exc}'[:200]})
    repairs = reparar_local(catalogue, root, resolve=publisher_for, skip=set(added))
    with cover_store.lote(root):
        for path, image, small, _ in added.values():
            for relative, content in ((path, image), (path.replace('.webp', '-320.webp'), small)):
                if not (root / relative.lstrip('/')).exists() and not cover_store.is_stored(relative, root):
                    cover_store.put(root, relative, content)

    def drop(book_id, reason):
        if book_id not in added:  # ya apartado: nunca toca libros publicados
            return
        catalogue['libros'] = [b for b in catalogue['libros'] if b['id'] != book_id]
        catalogue['libro_categorias'] = [r for r in catalogue['libro_categorias'] if r['libro_id'] != book_id]
        path, _, _, record = added.pop(book_id)
        record['rechazo'] = reason[:80]
        for relative in (path, path.replace('.webp', '-320.webp')):
            (root / relative.lstrip('/')).unlink(missing_ok=True)
        failures.append({'asin': record.get('asin'), 'isbn13': record['isbn13'], 'fase': 'validar', 'motivo': reason[:200]})

    # Índice libro → categorías: sin él, cada libro nuevo recorre todas las relaciones por cada libro afín (O(n²)).
    index = {}
    for r in catalogue['libro_categorias']:
        index.setdefault(r['libro_id'], set()).add(r['categoria_id'])
    for module in (texts.catalogue, builder):
        module.CATEGORY_INDEX = (catalogue, index)
    # Contenido mínimo para orientar (lo exige la puerta de textos): se mide, no se adivina.
    for book in [b for b in catalogue['libros'] if b['id'] in added]:
        try:
            modules = {m['modulo'] for m in texts.payload(catalogue, book)['modulos_permitidos']}
        except Exception as exc:  # noqa: BLE001 - los textos de un libro raro no tumban el lote (R2-06 GPT, 26/11)
            drop(book['id'], f'textos no generados: {type(exc).__name__}: {exc}')
            continue
        if len(modules) < texts.MIN_BLOCKS or 'para_quien' not in modules:
            drop(book['id'], 'datos insuficientes para orientar: ' + (', '.join(sorted(modules)) or 'ningún bloque'))
    # Cuarentena en dos pasos. 1) Cada libro nuevo solo (milisegundos): sus campos, enlaces y portada.
    # La validación entera tarda ~10 s; hacerla por libro con 1000 altas serían horas.
    for book in [b for b in catalogue['libros'] if b['id'] in added]:
        alone = {'schema_version': 1, 'categorias': catalogue['categorias'], 'libros': [book],
                 'libro_categorias': [r for r in catalogue['libro_categorias'] if r['libro_id'] == book['id']]}
        if book['id'] not in added:
            continue
        try:
            builder.validate(alone, root)
        except builder.ValidationError as exc:
            # Solo está este libro: lo que no sea de un fichero común es suyo (aunque el texto no lo nombre).
            if not getattr(exc, 'general', False):
                drop(book['id'], str(exc))
        except (*UNEXPECTED, OSError) as exc:
            # R3-07 GPT (26/11): un fallo al leer su portada o un campo de tipo raro es de este libro, no del lote.
            drop(book['id'], f'validación: {type(exc).__name__}: {exc}'[:240])
    # 2) Las portadas repetidas, todas de una vez: cada una costaba validar el catálogo entero (28/12, carga 52186576262:
    # 56 repetidas, dos horas de altas y sin tiempo para publicar sus 4.477 libros).
    def digest(cover):
        local = cover_store.local_file(cover, root)
        return cover_store.stored_digest(cover, root) or (local and builder._huella_portada(local)[0])
    for book_id, owner in portadas_repetidas(catalogue['libros'], added, digest):
        drop(book_id, f'{book_id}: portada duplicada (igual que {owner})')
    # 3) El catálogo entero (duplicados entre libros): el libro nuevo que lo rompe sale y se repite.
    try:
        isolate_global(catalogue, added, lambda data: builder.validate(data, root), drop, base_categories)
    except builder.ValidationError:
        write_json(WORK / f'fallos-{day}.json', summarize(failures))
        raise
    # Las categorías que solo creó un libro apartado no se quedan vacías.
    used = {r['categoria_id'] for r in catalogue['libro_categorias']}
    catalogue['categorias'] = [c for c in catalogue['categorias'] if c['id'] in used or c['id'] in base_categories]
    builder.validate(catalogue, root)
    catalogue_store.save(root / 'data/reading-catalogue.json', catalogue)
    registrar_ingesta(root, day, [b for b in catalogue['libros'] if b['id'] in added])
    # Solo los libros que han quedado publicados apuntan autores y sellos pendientes de ficha.
    for book in [b for b in catalogue['libros'] if b['id'] in added]:
        if not book.get('editorial_slug') and not book.get('editorial_catalogo_slug'):
            note('editoriales', book['editorial'], book['isbn13'])
        for author in book['autores']:
            if author_key(author) not in known_author_keys:  # misma identidad que la carga y el builder
                note('autores', author, book['isbn13'])
    write_json(pending_creation_path(), waiting)
    report = summarize(failures)
    write_json(WORK / f'fallos-{day}.json', report)
    # Con los motivos viajan los nodos que faltan en AMAZON_SUBJECTS y dos ejemplos por motivo: el informe del
    # artefacto es lo único durable de una carga y sin ellos no se puede comprobar si un control rechaza libros válidos.
    return {'publicados': len(added), 'enlazados': linked, **repairs, 'fallos': len(failures), 'motivos': report['motivos'],
            'nodos_sin_mapear': dict(list(report['nodos_sin_mapear'].items())[:40]),
            'ejemplos': {r: items[:2] for r, items in report['ejemplos'].items()}}


def portadas_repetidas(books, added, digest):
    """[(id del libro nuevo, id del que ya tiene esa imagen)]. `digest(portada)`: huella, o None si no se puede leer
    (de ese caso decide la validación). La misma regla que builder.validate, que las aparta de una en una."""
    owner, repeated = {}, []
    for book in sorted(books, key=lambda b: b['id'] in added):  # los publicados mandan; entre nuevos, el primero
        value = digest(book.get('portada_local') or '')
        if value and value in owner and book['id'] in added:
            repeated.append((book['id'], owner[value]))
        elif value:
            owner.setdefault(value, book['id'])
    return repeated


def owners(exc, catalogue):
    """Ids de libro que un ValidationError nombra por sus atributos (libro, otro, posicion), no por su texto."""
    found = [getattr(exc, 'libro', None), getattr(exc, 'otro', None)]
    position = getattr(exc, 'posicion', None)
    if isinstance(position, int) and 0 <= position < len(catalogue['libros']):
        found.append(catalogue['libros'][position].get('id'))
    found += re.findall(r'isbn-\d{13}', str(exc))  # validadores antiguos que solo lo dicen en el mensaje
    return [i for i in dict.fromkeys(found) if isinstance(i, str)]


def subset(catalogue, keep, base_categories):
    """El catálogo con solo los libros de `keep` (y las categorías que sigan en uso o ya existieran)."""
    relations = [r for r in catalogue['libro_categorias'] if r['libro_id'] in keep]
    used = {r['categoria_id'] for r in relations}
    return {**catalogue, 'libros': [b for b in catalogue['libros'] if b['id'] in keep], 'libro_categorias': relations,
            'categorias': [c for c in catalogue['categorias'] if c['id'] in used or c['id'] in base_categories]}


def isolate_global(catalogue, added, validate, drop, base_categories=()):
    """Valida el catálogo entero apartando los libros nuevos que lo rompen, de uno en uno, hasta que pase.

    El culpable sale de los atributos del error; si no nombra ningún libro nuevo, búsqueda binaria: el prefijo más corto
    de altas que ya falla delata a la última (R2-06 GPT, 26/11: antes un error sin isbn en el texto tumbaba el lote).
    Si falla sin ninguna alta, el fallo ya estaba en el catálogo publicado y se propaga: apartar altas no lo arregla."""
    base_broken = None
    while True:
        try:
            validate(catalogue)
            return
        except Exception as exc:  # noqa: BLE001 - ValidationError u otro tipo: la búsqueda decide de quién es
            error = exc
        published = {b['id'] for b in catalogue['libros']} - set(added)
        new = [b['id'] for b in catalogue['libros'] if b['id'] in added]

        def fails(count):
            try:
                validate(subset(catalogue, published | set(new[:count]), base_categories))
                return False
            except Exception:  # noqa: BLE001
                return True
        # R3-04 GPT (26/11): si el catálogo sin altas ya falla, un alta citada en el error es contexto, no culpable.
        if base_broken is None:
            base_broken = bool(new) and fails(0)
        if not new or base_broken:
            raise error  # ya fallaba sin altas: apartar libros no lo arregla
        named = [i for i in owners(error, catalogue) if i in added]
        if named:
            drop(named[0], str(error))
            continue
        if not fails(len(new)):
            raise error  # el fallo no depende de las altas
        low, high = 1, len(new)
        while low < high:
            mid = (low + high) // 2
            if fails(mid):
                high = mid
            else:
                low = mid + 1
        drop(new[low - 1], f'rompe la validación del catálogo junto a los publicados: {error}')


def summarize(failures):
    reasons = Counter(re.sub(r'isbn-\d{13}|\d{3,}', '#', f['motivo']) for f in failures)
    by_reason = defaultdict(list)
    for f in failures:
        by_reason[re.sub(r'isbn-\d{13}|\d{3,}', '#', f['motivo'])].append(f)
    unmapped = Counter(n for f in failures for n in f.get('nodos', []))
    return {'total': len(failures), 'motivos': dict(reasons.most_common()),
            'ejemplos': {r: items[:5] for r, items in by_reason.items()},
            'nodos_sin_mapear': dict(unmapped.most_common(100))}  # lo siguiente que añadir a AMAZON_SUBJECTS


def guardar_informe_artefacto(report, day, phase, root=None):
    """Copia el informe de la carga (con nodos_sin_mapear y ejemplos de los fallos) en .ci/reading-intake/, la
    carpeta que el workflow sube como artefacto reading-intake-review; .local no se sube y es lo único durable de la
    carga. Sin romper la carga si no se puede escribir."""
    try:
        write_json((root or ROOT) / '.ci/reading-intake' / f'carga-{day}-{phase}.json', report)
    except OSError as exc:
        print(f'Aviso: informe de la carga no copiado al artefacto: {exc}', file=sys.stderr)


# ---------------------------------------------------------------- CLI

# ---------------------------------------------------------------- 4. revisar

# Campos que mira la revisión diaria. Los estables no deberían cambiar nunca en un libro publicado: si cambian,
# es un dato pisado (o una corrección legítima que conviene ver). Los demás solo se vigilan para que no se vacíen.
WATCH = ('titulo', 'autores', 'editorial', 'isbn13', 'idioma', 'formato_edicion', 'fecha_publicacion',
         'numero_paginas', 'sinopsis_breve', 'descripcion_breve', 'formatos_compra', 'portada_local', 'pvp_centimos')
STABLE = ('titulo', 'autores', 'editorial', 'isbn13', 'idioma')


def fingerprint(value):
    """Huella corta de un campo; None si está vacío."""
    if value in (None, '', [], {}):
        return None
    if isinstance(value, (str, int, float)):
        return str(value)[:120]
    return hashlib.sha1(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def revisar(day, catalogue):
    """Foto de los libros publicados y comparación con la última anterior: campos vacíos, vaciados, cambiados y
    libros desaparecidos. Lo vaciado o desaparecido es una regresión (sale con código 1); lo vacío es la lista de
    microcorrecciones pendientes."""
    folder = WORK / 'revision'
    folder.mkdir(parents=True, exist_ok=True)
    books = {b['id']: b for b in catalogue['libros'] if b.get('estado') == 'publicado'}
    snap = {i: {f: fingerprint(b.get(f)) for f in WATCH} for i, b in books.items()}
    earlier = sorted(p for p in folder.glob('foto-*.json') if p.stem[5:] < day)
    prev = read_json(earlier[-1], {}) if earlier else {}
    write_json(folder / f'foto-{day}.json', snap)
    empty = Counter(f for s in snap.values() for f, v in s.items() if v is None)
    emptied = [{'id': i, 'campo': f} for i, s in snap.items() if i in prev
               for f in WATCH if prev[i].get(f) is not None and s[f] is None]
    changed = [{'id': i, 'campo': f} for i, s in snap.items() if i in prev
               for f in STABLE if None not in (prev[i].get(f), s[f]) and prev[i].get(f) != s[f]]
    report = {'dia': day, 'publicados': len(books), 'comparado_con': earlier[-1].stem[5:] if earlier else None,
              'vacios': dict(empty.most_common()),
              'sin_enlace': sorted(i for i, b in books.items() if not b.get('formatos_compra'))[:50],
              'vaciados': emptied, 'cambiados': changed, 'desaparecidos': sorted(set(prev) - set(books))}
    report['regresion'] = bool(emptied or report['desaparecidos'])
    # Los sin enlace con ISBN 978 se piden por su ISBN-10 (ASIN del papel) en la próxima descarga.
    pending = read_json(pending_path(), {})
    queued = 0
    for b in books.values():
        asin = isbn10(b.get('isbn13')) if not b.get('formatos_compra') else None
        if asin and asin not in pending:
            pending[asin] = {'primera': day, 'intentos': 0, 'motivo': 'sin enlace directo', 'siguiente': day}
            queued += 1
    write_json(pending_path(), pending)
    report['enlaces_pedidos'] = queued
    write_json(folder / f'informe-{day}.json', report)
    return report


def http_get(url):
    from urllib.request import Request, urlopen
    request = Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; catalogo-lecturas/1.0)'})
    with urlopen(request, timeout=60) as response:
        return response.read().decode('utf-8', errors='replace')


def fase(nombre, desde, dato=None):
    """Una línea de registro por fase de las altas (24/12: 60 min sin ninguna). Devuelve el instante para la siguiente."""
    ahora = time.monotonic()
    extra = ''
    if isinstance(dato, dict):
        claves = ('peticiones', 'paginas', 'nuevas', 'fechas_de_casa', 'publicados', 'candidatos', 'fallos', 'vencidos')
        extra = ', '.join(f'{k} {dato[k]}' for k in claves if isinstance(dato.get(k), (int, float)))
    elif dato is not None:
        extra = str(dato)
    print(f'Altas · {nombre}: {ahora - desde:.0f} s' + (f' ({extra})' if extra else ''), flush=True)
    return ahora


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')  # consola Windows (cp1252): «→», «ñ» en ayuda e informe
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('fase', choices=['descargar', 'transformar', 'aplicar', 'revisar', 'todo'])
    parser.add_argument('--dia', default=date.today().isoformat())
    parser.add_argument('--peticiones', type=int, default=None)
    parser.add_argument('--profundidad', type=int, default=None)
    parser.add_argument('--altas', type=int, default=None, help='máximo de libros nuevos por pasada (1000)')
    parser.add_argument('--modo', choices=['sellos', 'nodos'], default='sellos',
                        help='sellos: novedades por editorial (por defecto, casi todo en español); nodos: por categorías')
    args = parser.parse_args(argv)
    tag, cfg = config()
    report = {'dia': args.dia, 'inicio': datetime.now().isoformat(timespec='seconds')}
    started = paso = time.monotonic()
    limit = args.altas or cfg.get('max_altas', 1000)
    leidas = None
    if args.fase in ('descargar', 'todo') and cfg.get('altas_de_fichas'):
        known = {b.get('isbn13') for b in catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']}
        leidas = fichas_listas(args.dia, known)
    if leidas is not None:
        raw = WORK / 'raw' / f'{args.dia}.jsonl'
        raw.parent.mkdir(parents=True, exist_ok=True)
        with raw.open('a', encoding='utf-8') as out:
            for entrada in leidas:
                out.write(json.dumps(entrada, ensure_ascii=False) + '\n')
        report['fichas'] = {'listas': len(leidas)}
        paso = fase('fichas leídas por el lector (sin buscar)', paso, report['fichas'])
    elif args.fase in ('descargar', 'todo'):
        budget = args.peticiones or cfg.get('max_requests', 1500)
        raw = WORK / 'raw' / f'{args.dia}.jsonl'
        raw.parent.mkdir(parents=True, exist_ok=True)
        # Primero lo que ya espera en la cola (aplazados por cupo, huecos, rechazados): son candidatos hechos,
        # los más antiguos delante. Con cupo propio, no las sobras de las semillas.
        # Reintentar solo pide lotes de 10 mientras haya vencidos, así que lo no usado vuelve al presupuesto. Una vez
        # por día: si el lote se relanza (otra pasada de la misma noche), los ya pedidos están en el raw.
        retry_budget = min(budget // 2, max(budget // 5, -(-3 * limit // 10)))
        marker = WORK / 'raw' / f'{args.dia}.reintentos.json'
        if marker.exists():
            report['reintentos'] = read_json(marker) | {'ya_hechos_hoy': True}
        else:
            with raw.open('a', encoding='utf-8') as out:
                used, due = reintentar(provider(tag), tag, args.dia, out, retry_budget)
            report['reintentos'] = {'peticiones': used, 'vencidos': due}
            write_json(marker, report['reintentos'])
            budget -= used
        paso = fase('reintentos (Creators)', paso, report['reintentos'])
        # Con más obras aplazadas de las que caben en tres pasadas no se buscan semillas nuevas: solo crecería la
        # cola. Cuenta obras (grupo), no ASIN: cada obra trae varias ediciones. Las semillas esperan en semillas.json.
        backlog = len({row.get('grupo', asin) for asin, row in read_json(pending_path(), {}).items()
                       if row.get('motivo') == MOTIVO_CUPO})
        libros = catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']
        known = {b.get('isbn13') for b in libros}
        dated = cfg.get('semillas_fechas', {})
        if dated.get('peticiones', 300):  # lo que sale cada día, sin depender de qué sellos conozcamos
            try:
                report['semillas_fechas'] = semillas_fechas(
                    http_get, args.dia, known, dated.get('peticiones', 300), dated.get('adelante', FRESH_AHEAD),
                    dated.get('atras', FRESH_BACK), conocidas=fechas_conocidas(libros, read_json(amazon_listings_path(), {})))
            except (OSError, ValueError) as exc:  # sin listados hoy: la cola de días anteriores sigue valiendo
                report['semillas_fechas'] = {'error': str(exc)[:120]}
            paso = fase('listados por fecha (todostuslibros)', paso, report['semillas_fechas'])
        if cfg.get('semillas_mas_vendidos', True):  # P10-5: Top semanal de librerías, foto + ausentes a la cola
            try:
                report['semillas_mas_vendidos'] = semillas_mas_vendidos(http_get, args.dia, known)
            except (OSError, ValueError) as exc:  # sin la lista hoy: la foto de la semana sigue valiendo
                report['semillas_mas_vendidos'] = {'error': str(exc)[:120]}
            paso = fase('más vendidos (todostuslibros)', paso, report['semillas_mas_vendidos'])
        if cfg.get('semillas_amazon_listados', True):  # ADR 0011 fase 3: lo que el Edge lector vio por fecha
            report['semillas_amazon_listados'] = semillas_amazon_listados(args.dia, known)
        if cfg.get('semillas_amazon_autores', True):  # todos los libros de los autores con ficha (página de autor)
            report['semillas_amazon_autores'] = semillas_amazon_autores(args.dia, known)
        paso = fase('listados y autores del lector de Amazon (sin peticiones)', paso)
        added = 0
        if backlog < 3 * limit and cfg.get('semillas_sitemaps', 2):
            try:
                added = semillas_ttl(http_get, args.dia, known, cfg.get('semillas_sitemaps', 2))
            except (OSError, ValueError) as exc:  # sin sitemap hoy: la cola de días anteriores sigue valiendo
                added = f'error: {str(exc)[:120]}'
            paso = fase('sitemap (todostuslibros)', paso, f'nuevas {added}')
        # Las cercanas (salen ±CERCA días de hoy) van antes que el fondo de autores: son la prioridad de la web y con
        # un pico de novedades el fondo se las comía (D7, 23/12/2026). La sobra sigue sirviendo al resto.
        only_dated = backlog >= 3 * limit
        reserve = cfg.get('reserva_sellos', budget // 4)
        near = set(seeds_due(read_json(seeds_path(), {}).get('cola', {}), args.dia, only_dated, cerca=True))
        with raw.open('a', encoding='utf-8') as out:
            near_report = por_isbn(provider(tag), tag, args.dia, out, max(budget - reserve, 0), only_dated, cerca=True)
        budget -= near_report['peticiones']
        paso = fase('semillas cercanas (Creators)', paso, near_report)
        by_author = cfg.get('semillas_autores')
        if backlog < 3 * limit and by_author is not None and budget > 0:  # catálogo de los autores con ficha
            authors = [a for a in read_json(ROOT / 'data/reading-authors.json', {}).get('autores', [])
                       if person(a.get('nombre') or '') not in {'Varios autores', 'Anónimo'}]
            books = libros  # el mismo catálogo de arriba: las semillas no lo cambian (cargarlo cuesta segundos)
            covered = Counter(key(person(n)) for b in books for n in b.get('autores') or [])
            # Sin `peticiones` propias: lo que quede de la noche tras reintentos, menos la mitad que se guarda para
            # resolver lo que esta fuente encole (semillas y sellos). El 429 lo para el propio cliente.
            share = min(by_author['peticiones'], budget) if by_author.get('peticiones') else budget // 2
            report['semillas_autores'] = semillas_autores(provider(tag), tag, args.dia, known, authors, share,
                                                          by_author.get('paginas', AUTHOR_MAX_PAGE), by_author.get('dias', 60),
                                                          first=autores_de_novedades(books, authors, args.dia),
                                                          altas=autores_de_altas(books, read_json(ROOT / 'data/reading-intake-state.json', {}), args.dia),
                                                          cobertura=covered, vendidos=autores_vendidos(authors))
            budget -= report['semillas_autores']['peticiones']
            paso = fase('autores con ficha (Creators)', paso, report['semillas_autores'])
        with raw.open('a', encoding='utf-8') as out:
            # Las semillas rinden ~98 %: van primero y a los sellos se les guarda solo una reserva. Con la cola de
            # aplazados llena, solo las fechadas: las novedades cercanas son la prioridad de la web.
            reserve = cfg.get('reserva_sellos', budget // 4)
            rest = por_isbn(provider(tag), tag, args.dia, out, max(budget - reserve, 0), only_dated, excluir=near)
            report['semillas'] = {'nuevas': added} | sumar_semillas(near_report, rest) | {'cercanas': near_report}
        if backlog >= 3 * limit:
            report['semillas']['en_espera_por_aplazados'] = backlog
        budget -= rest['peticiones']
        paso = fase('resto de semillas (Creators)', paso, rest)
        if args.modo == 'sellos':
            report['descargar'] = por_sellos(provider(tag), tag, args.dia, max_requests=budget,
                                             horizon_days=cfg.get('horizonte_dias', 60), retry_budget=0)
        else:
            report['descargar'] = descargar(provider(tag), tag, args.dia, max_requests=budget, retry_budget=0,
                                            max_depth=args.profundidad if args.profundidad is not None else cfg.get('max_depth', 3))
        paso = fase(f'novedades por {args.modo} (Creators)', paso, report['descargar'])
    if args.fase in ('transformar', 'aplicar', 'todo'):
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        result = transformar(args.dia, catalogue, write_pending=args.fase == 'transformar')
        report['transformar'] = {k: v for k, v in result.items() if k not in ('fallos', 'resueltos', 'cola')} | {'rechazos': len(result['fallos'])}
        paso = fase('transformar', paso, report['transformar'])
        if args.fase in ('aplicar', 'todo'):
            pool = read_json(WORK / f'candidatos-{args.dia}.json')
            previous = result['resueltos']
            candidates, deferred = priorizar(pool, args.dia, limit,
                                            [a['nombre'] for a in read_json(ROOT / 'data/reading-authors.json', {}).get('autores', [])]
                                            + [a['nombre'] for a in autores_vendidos([])],   # su fondo, con los de ficha
                                            {a['nombre']: a['distancia'] for a in autores_de_novedades(catalogue['libros'], [], args.dia)})
            paso = fase('priorizar', paso, f'candidatos {len(candidates)}, aplazados {len(deferred)}')
            report['aplicar'] = aplicar(args.dia, tag, candidates, result['fallos']) | {'aplazados': len(deferred)}
            paso = fase('aplicar (portadas, textos y cuarentena)', paso, report['aplicar'])
            published = {b['isbn13'] for b in catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']}
            report['aplicar']['reencolados'] = reencolar(
                args.dia, deferred, [r for r in candidates if r['isbn13'] not in published], previous, result['cola'])
        else:
            resumen = summarize(result['fallos'])
            write_json(WORK / f'fallos-{args.dia}.json', resumen)
            report['transformar'] |= {'nodos_sin_mapear': dict(list(resumen['nodos_sin_mapear'].items())[:40]),
                                      'ejemplos': {r: items[:2] for r, items in resumen['ejemplos'].items()}}
    if args.fase in ('revisar', 'todo'):
        review = revisar(args.dia, catalogue_store.load(ROOT / 'data/reading-catalogue.json'))
        report['revisar'] = {k: (len(v) if isinstance(v, list) else v) for k, v in review.items()}
        paso = fase('revisar', paso)
    report['segundos'] = round(time.monotonic() - started)
    write_json(WORK / f'informe-{args.dia}.json', report)
    guardar_informe_artefacto(report, args.dia, args.fase)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report.get('revisar', {}).get('regresion') else 0


if __name__ == '__main__':
    sys.exit(main())
