#!/usr/bin/env python3
"""Fichas de autor con texto propio para SEO: ChatGPT web en razonamiento alto y con búsqueda en internet.

Una consulta por autor (un chat nuevo), con hasta REPAIR_TURNS correcciones en el mismo chat si el validador
rechaza algo. Cada respuesta válida se guarda en `.local/reading-author-texts/out/<slug>.json`; la publicación
de textos de `scripts/reading-texts.py publish` la copia a `data/reading-author-texts/` (revalidada) y el
constructor la pinta en la ficha: por dónde empezar, obras en orden de publicación, sagas, biografía,
autores parecidos con motivo, preguntas frecuentes y fuentes.

A diferencia de los textos de libros (Instant, solo con las evidencias de la ficha), aquí se pide High y que
busque en internet: el valor está en datos que no tenemos (año original, sagas, trayectoria), y las fuentes
se publican con la fecha de revisión.

Uso:
  python scripts/reading-author-texts.py pending
  python scripts/reading-author-texts.py prompt --slug stephen-king
  python scripts/reading-author-texts.py run [--max 50] [--hours 24] [--publish-every 25]
  python scripts/reading-author-texts.py validate .local/reading-author-texts/out/*.json
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_catalogue_store as catalogue_store  # noqa: E402
from gpt_modo import modo as gpt_modo  # noqa: E402
from reading_titles import display_title  # noqa: E402
import coherencia_sagas  # noqa: E402  (el número en la saga no es el puesto en nuestra lista)
import demanda_google  # noqa: E402
import portada_provisional  # noqa: E402  (qué libros tienen página)
import texto_fuentes  # noqa: E402  (fuentes que no lo son y frases de lo que no se encontró)
import textos_ya_publicados  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '.local/reading-author-texts/out'
STATE = ROOT / '.local/reading-author-texts/state.json'
PROMPT = ROOT / 'scripts/templates/reading-author-texts-prompt.md'
PUBLISHED = 'data/reading-author-texts'
VERSION = 1
MAX_ATTEMPTS = 3
NOVELTY_DAYS = 90  # un libro es novedad 90 días; los que salen en 45 cuentan ya
REPAIR_TURNS = 2
# 11/12: Instant devuelve las partes secundarias más cortas que Alta (autores parecidos 21,6 -> 15,8 palabras; fichas sin parecidos
# 4,5 % -> 21 %). Se sigue en Instant y, en el mismo chat, se pide mejorar SOLO lo que una comprobación automática detecta flojo
# (`weak_parts`), hasta IMPROVE_PASSES pasadas extra. Una ficha sin partes flojas no gasta ninguna.
IMPROVE_PASSES = 2
MIN_REASON = 10      # palabras mínimas de un motivo de «parecidos» y de «por dónde empezar» (Alta: 21,6 y 27,9 de media)
MIN_ANSWER = 10      # y de una respuesta de preguntas frecuentes (Alta: 33,9)
MIN_INTRO, MIN_BIO = 50, 150
REFRESH_DAYS = 180  # el último libro y los próximos salen del catálogo; el texto se revisa dos veces al año
MAX_BOOKS_IN_PROMPT = 40
MIN_YEAR = -3000  # año de obra más antiguo admitido (a. C. en negativo)
CANDIDATES = 8
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')


def load_module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load_module('reading_texts_for_authors', 'scripts/reading-texts.py')
INSTANT_POWER = rt.instant_power  # el de reading-texts, antes de que converse lo cambie
catalogue = rt.catalogue
read_json, write_json = rt.read_json, rt.write_json


def fold(text):
    t = unicodedata.normalize('NFKD', str(text or '')).encode('ascii', 'ignore').decode().casefold()
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def words(text):
    return len(re.findall(r'\w+', str(text or '')))


# ---------------------------------------------------------------- qué autores y con qué datos

def context(root=ROOT, data=None):
    if data is None:  # el carril de libros pasa el suyo: una segunda copia son ~500 MB
        data = catalogue_store.load(root / 'data/reading-catalogue.json')
    # `catalogue` no es aquí el mismo módulo que el del carril: sin su índice, cada autor recorría los 50.000 libros (31/12:
    # 1.200 fichas, 49 minutos de CPU por catálogo nuevo).
    catalogue.con_indice(data)
    books = [b for b in data['libros'] if b['estado'] == 'publicado']
    authors = [a for a in read_json(root / 'data/reading-authors.json')['autores'] if a.get('slug')]
    return data, books, authors


AMAZON_BIOS_TTL = 3600  # el lector de autores publica amazon-autores.json cada hora (scripts/amazon_autores.py)
_amazon_bios = {'leido': None, 'bios': {}}


def amazon_bios(now=None, leer=None):
    """{amazon_autor_id: biografía} de la página de autor de Amazon (rama catalogo-estado). Se relee como mucho una vez
    por hora; si no se puede leer, sigue con lo último leído: sin bio de Amazon el modelo investiga como antes."""
    now = time.time() if now is None else now
    if _amazon_bios['leido'] is None or now - _amazon_bios['leido'] >= AMAZON_BIOS_TTL:
        _amazon_bios['leido'] = now
        try:
            import amazon_autores
            if leer is None:
                import catalogo_estado
                leer = catalogo_estado.leer
            bios = amazon_autores.biografias(leer(amazon_autores.NOMBRE))
            if bios:
                _amazon_bios['bios'] = bios
        except Exception as exc:  # noqa: BLE001 - la bio de Amazon es una ayuda, nunca para el bucle
            print(f'Bios de Amazon no disponibles: {exc}', file=sys.stderr)
    return _amazon_bios['bios']


def with_amazon_bios(authors, bios):
    """Pone `biografia_amazon` en los autores con `amazon_autor_id` leído; known_facts la pasa al modelo."""
    for a in authors or ():
        if bio := bios.get(a.get('amazon_autor_id') or ''):
            a['biografia_amazon'] = bio
    return authors


# Fichas de Amazon que el lector guarda en este PC (scripts/amazon_fichas_completas.py).
FICHAS = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'amazon-fichas-estado/reading-amazon-audit/completas'
FICHAS_POR_AUTOR = 6
PERSONA_AL_EMPEZAR = re.compile(r"\W*((?:[A-ZÁÉÍÓÚÜÑÇ][\w.'’-]*\s+){1,4}[A-ZÁÉÍÓÚÜÑÇ][\w'’-]+)\s*(?:\(|,|\.|es\b|naci|\w+ó\b)")


def habla_de(bio, nombre):
    """False si la biografía empieza nombrando a otra persona: la de «Petra Bienvenido» es la de Marcos Villar."""
    m = PERSONA_AL_EMPEZAR.match(bio)
    return not m or bool({w for w in fold(m[1]).split() if len(w) > 2} & set(fold(nombre).split()))


def biografia_editorial(a, mine, leer=None):
    """La biografía que la editorial pone en la ficha de Amazon de un libro suyo, para quien no tiene página de autor.

    27/12: en 253 de 2.500 fichas guardadas estaba y el modelo investigaba a ciegas a ese autor. Solo de libros con un
    único autor: con dos no se sabe de quién habla. Se lee al coger el autor, no para los 20.000 pendientes."""
    import amazon_fichas_completas as fichas
    leer = leer or fichas.Almacen(FICHAS).leer
    solos = [b for b in mine if len(b.get('autores') or ()) == 1][:FICHAS_POR_AUTOR]
    for b in solos:
        for asin in dict.fromkeys(filter(None, (fichas.asin_de(f.get('fuente_url')) for f in b.get('formatos_compra') or ()))):
            bio = ' '.join((((leer(asin) or {}).get('bloque') or {}).get('bio_editorial') or '').split())
            if len(bio) >= 80 and habla_de(bio, a['nombre']):
                return bio[:2500]
    return ''


_CON_BIOGRAFIA = {}


def con_biografia_editorial(a, mine):
    """Se recuerda: pending() se recalcula a menudo y abrir las fichas de 10.000 autores lleva unos 6 segundos."""
    key = (a['slug'], len(mine))
    if key not in _CON_BIOGRAFIA:
        _CON_BIOGRAFIA[key] = bool(biografia_editorial(a, mine))
    return _CON_BIOGRAFIA[key]


_BOOKS_BY_AUTHOR = {}


def books_by_author(books):
    """Índice nombre → libros, uno por lista de libros: recorrer los ~28 000 libros por cada uno de los ~4 000 autores
    hacía que pending() tardara más de 3 minutos (y el bucle lo calcula antes de cada autor)."""
    key = (id(books), len(books))
    if key not in _BOOKS_BY_AUTHOR:
        index = {}
        for b in books:
            for name in dict.fromkeys(b.get('autores') or ()):
                index.setdefault(name, []).append(b)
        _BOOKS_BY_AUTHOR.clear()
        _BOOKS_BY_AUTHOR[key] = (books, index)  # guarda la lista: su id no se reutiliza mientras siga en el índice
    return _BOOKS_BY_AUTHOR[key][1]


def author_books(a, books):
    return catalogue._newest_first(list(books_by_author(books).get(a['nombre'], ())))


def payload(a, data, books, authors):
    """Lo que sabe la web del autor: sus ediciones en España y los candidatos a «parecidos» (mismo cálculo que la ficha)."""
    mine = author_books(a, books)
    de_saga = catalogue.author_obras(data, a).numero_de
    seen, rows = set(), []
    for b in mine:
        k = catalogue.edition_key(b['titulo'])
        if k in seen:
            continue
        seen.add(k)
        # Como se muestra (display_title) y sin «(edición cantos tintados)» y similares. 26/12: quitar solo el paréntesis
        # dejaba suelto el número de colección de Amazon («Nueva York: 6 (La Línea del Horizonte)» → «Nueva York: 6») y
        # el modelo lo copiaba en la biografía (8 ficheros, .ci/repaso-final-web-2026-12-25.md, clase 8).
        shown = display_title(b['titulo'])
        title = re.sub(r'\s*\([^)]*\)', '', shown).strip() or shown
        rows.append({k2: v for k2, v in (('titulo', title), ('editorial', b.get('editorial')),
                                          ('edicion', (b.get('fecha_publicacion') or '')[:4] or None)) if v}
                    | dict(zip(('saga', 'numero_en_la_saga'), de_saga(b['titulo']) or ())))
    similar = catalogue.similar_authors(a, data, catalogue.published_books(data), authors, limit=CANDIDATES)  # solo autores con página
    p = {'slug': a['slug'], 'nombre': a['nombre'], 'libros_en_la_web': rows[:MAX_BOOKS_IN_PROMPT],
         'candidatos_parecidos': [o['nombre'] for o in similar]}
    for k in ('nacimiento', 'fallecimiento', 'wikidata'):
        if a.get(k):
            p[k] = a[k]
    if a.get('identificadores', {}).get('wikipedia'):
        p['wikipedia'] = a['identificadores']['wikipedia']
    known = known_facts(a)
    if not known.get('biografia') and not known.get('biografia_amazon') and (bio := biografia_editorial(a, mine)):
        known['biografia_de_su_editorial'] = bio
    if known:
        p['datos_conocidos'] = known
    return p


def known_facts(a):
    """Lo ya verificado del autor (bio de Wikipedia o editorial, descripción de Wikidata, bio de Amazon): el modelo lo
    reescribe con texto propio y solo busca lo que falte, en vez de investigar desde cero. No entra en source_hash: una
    bio nueva no obliga a reescribir una ficha vigente, solo abarata la siguiente."""
    known = {}
    if a.get('biografia_breve') and not a.get('biografia_descartada'):
        known['biografia'] = a['biografia_breve']
        if a.get('biografia_fuente_url'):
            known['biografia_fuente'] = a['biografia_fuente_url']
    if a.get('biografia_amazon'):
        known['biografia_amazon'] = a['biografia_amazon']
    if a.get('wikidata_descripcion'):
        known['descripcion_wikidata'] = a['wikidata_descripcion']
    return known


def source_hash(p):
    """Solo la identidad del autor: los libros nuevos no obligan a reescribir (la ficha los toma del catálogo)."""
    stable = {k: p.get(k) for k in ('slug', 'nombre', 'nacimiento', 'fallecimiento', 'wikidata')}
    stable['version'] = VERSION
    return hashlib.sha256(json.dumps(stable, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def eligible(a, books):
    return a['nombre'] not in catalogue.COLLECTIVE_AUTHORS and bool(author_books(a, books))


def pending(data, books, authors, state=None, out=OUT, today=None, buscados=None):
    """Autores sin texto vigente: primero los que Google ya enseña (`buscados`, de más a menos impresiones), luego los identificados (Wikidata, biografía de Amazon o, con novedad, la de su
    editorial: 2.731 autores el 27/12, entre ellos Leonardo Padura, esperaban detrás de todos); entre ellos, los que tienen
    una novedad (el 82 % de los clics de Google es de libros de los últimos 90 días), los más valorados en Amazon y los de
    más libros. Hasta el 27/12 los de un solo libro, miles, iban por orden alfabético."""
    state = state or {}
    today = today or datetime.now(ZoneInfo('Europe/Madrid')).date()
    since, until = ((today + timedelta(days=d)).isoformat() for d in (-NOVELTY_DAYS, NOVELTY_DAYS // 2))
    votes = catalogue.audit_ratings()
    rows = []
    for a in authors:
        # 31/12: 2.234 textos hechos (el 12 %) eran de autores sin ningún libro con página, así que nadie los veía. Entran solos
        # cuando su libro tiene portada. Es solo la cola: lo ya hecho se conserva y se publica igual.
        if not eligible(a, books) or not any(map(portada_provisional.en_la_web, author_books(a, books))):
            continue
        # La huella solo mira la identidad: montar aquí el payload entero (con sus autores parecidos) de cada uno costaba
        # minutos con los 26.000 autores que ya tienen página (25/12).
        h = source_hash({k: v for k, v in a.items() if v})
        saved = read_json(out / (a['slug'] + '.json'))
        if saved and saved.get('fuente_hash') == h and not rt.tildes.algun_campo_sin_tildes(saved.get('intro'), saved.get('biografia')) \
                and not habla_de_la_web(saved):
            revised = saved.get('fecha_revision', '')[:10]
            if revised and (today - datetime.fromisoformat(revised).date()) < timedelta(days=REFRESH_DAYS):
                continue
        entry = state.get(a['slug'], {})
        if entry.get('hash') == h and entry.get('intentos', 0) >= MAX_ATTEMPTS:
            continue
        mine = author_books(a, books)
        novedad = any(since <= (b.get('fecha_publicacion') or '') <= until for b in mine)
        # 27/12: 3.000 autores empataban (una novedad, sin valoraciones) y salían por orden alfabético: primero la más próxima a hoy.
        lejos = min((abs((date.fromisoformat(f) - today).days) for b in mine if len(f := b.get('fecha_publicacion') or '') == 10), default=9999)
        rows.append((-(buscados or {}).get(a['slug'], 0), not (a.get('wikidata') or a.get('biografia_amazon') or novedad and con_biografia_editorial(a, mine)), not novedad,
                     -len(str(max((votes.get(b.get('id')) or (0, 0))[1] for b in mine))), -len(mine), lejos // 7, a['slug'], a))
    # Sin Wikidata suelen ser marcas o sellos (Disney, DK): van al final; si GPT no los identifica, no se publican.
    return [r[-1] for r in sorted(rows, key=lambda r: r[:-1])]


def build_prompt(p):
    return PROMPT.read_text(encoding='utf-8').replace('{{AUTOR}}', json.dumps(p, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- validación

TEXT_FIELDS = ('intro', 'biografia')
NO_MARKUP = re.compile(r'https?://|www\.|\*\*|\[[^\]]*\]\(|^#|<[a-z/]', re.I | re.M)
BAD_SOURCE = re.compile(r'chatgpt\.com|openai\.com|amazon\.|bing\.com/search|google\.[a-z.]+/search', re.I)
SHOP_QUESTION = re.compile(r'compr|amazon|precio|descarg|pdf|gratis', re.I)


# 25/12 (t23): unos 160 textos de autor hablan de la web o de sus fichas («en el catálogo español», «según las fichas de
# autor», «catálogo facilitado»): describen el proceso, no al autor. «Su catálogo» (el del sello) sí es contenido.
# 02/01: 36 textos citaban el encargo («el identificador de Wikidata Q19628629», «en el registro de partida»).
DATOS_INTERNOS = re.compile(r'\bwikidata\b|\bQ\d{4,}\b|\b(?:VIAF|BNE XX|GND) ?\d{4,}|\b(?:registros?|datos) de partida\b', re.I)
SOBRE_LA_WEB = re.compile(
    r'\ben el cat[aá]logo (?:español|bibliográfico|de referencia|disponible|de la web)|'
    r'\bcat[aá]logo (?:facilitado|verificado|consultado|disponible en la web)|\ben (?:esta|su) ficha\b|\bde esta ficha\b|'
    r'\bseg[uú]n las? fichas?\b|\bfichas? (?:consultadas?|bibliográficas?|de autor|editoriales?)\b|\ben las fichas\b|'
    r'\ben (?:la|esta) web (?:constan|figuran|se)|\brecogid[oa]s? en (?:la|esta) web\b|\bcatalogad[oa]s? en (?:la|esta) web\b|'
    # 30/12: otros 360 lo decían de otra forma («Es la obra vinculada al catálogo de la web», «su título presente en la web»).
    # «La web de la editorial» o «la web oficial» sí son contenido.
    r'\bcat[aá]log(?:o|aci[oó]n) (?:\w+ ){0,2}(?:de|en) (?:la|esta|nuestra) web\b|\bcat[aá]logo (?:agrupa|mezcla) bajo\b|\ben el cat[aá]logo coinciden\b|'
    r'\b(?:en|de|por) (?:esta|nuestra) web\b|\bnuestro cat[aá]logo\b|'
    r'\b(?:presentes?|disponibles?|vinculad[oa]s?|incorporad[oa]s?|incluid[oa]s?|registrad[oa]s?|figuran?|constan?|aparecen?|tienen?|t[ií]tulos?|obras?|libros?|ediciones|referencia|recientes?|selección)'
    r'(?: en| de)? la web\b(?! (?:de|del|oficial|personal|propia|www|literaria|profesional)\b)', re.I)


def habla_del_proceso(text):
    """La expresión que habla de la web, de sus fichas o de los datos del encargo, no del autor."""
    return SOBRE_LA_WEB.search(text) or DATOS_INTERNOS.search(text)


def textos_visibles(t):
    # Todo lo que se lee en la ficha de un autor o de un sello.
    yield from (t.get(k) or '' for k in ('intro', 'biografia', 'historia'))
    yield from (x.get('motivo') or '' for k in ('por_donde_empezar', 'parecidos') for x in t.get(k) or [])
    yield from (x.get(k) or '' for x in t.get('faq') or [] for k in ('pregunta', 'respuesta'))


def habla_de_la_web(t):
    return any(habla_del_proceso(x) for x in textos_visibles(t))


def habla_de_fuentes(text):
    """La expresión que habla de las fuentes o de datos ausentes. El apellido «de la Fuente» no lo es."""
    return next((m[0] for m in rt.META.finditer(text) if not re.fullmatch(r'[Ll]as? Fuentes?', m[0])), None)


def frase_prohibida(text):
    return any(r.search(text) for r in (rt.OPINION, rt.AI_TELLS, SOBRE_LA_WEB, DATOS_INTERNOS)) or habla_de_fuentes(text)


# «En el catálogo español figura…» sobra entero: sin él la frase dice lo mismo (3 de las 12 primeras correcciones con motivo, 27/12).
_EN_EL_CATALOGO = r'n el cat[aá]logo (?:español|bibliográfico|de referencia|de la web)\b'
CATALOGO_AL_EMPEZAR = re.compile(r'(?:^|(?<=[.!?] )|(?<=\n))E' + _EN_EL_CATALOGO + r',? +(\w)')
CATALOGO_EN_MEDIO = re.compile(r'(,?) e' + _EN_EL_CATALOGO + r'(,?)')


def sin_en_el_catalogo(text):
    text = CATALOGO_AL_EMPEZAR.sub(lambda m: m[1].upper(), text)
    return CATALOGO_EN_MEDIO.sub(lambda m: m[2] if not m[1] else '', text)


def _text_errors(label, text, minimum, maximum):
    errors = []
    n = words(text)
    if not minimum <= n <= maximum:
        errors.append(f'{label}: {n} palabras (de {minimum} a {maximum})')
    if rt.tildes.unaccented_prose(text):
        errors.append(f'{label}: escrito sin tildes ni eñes: reescríbelo con la ortografía española completa')
    if NO_MARKUP.search(text):
        errors.append(f'{label}: sin enlaces, Markdown ni HTML')
    if rt.OPINION.search(text):
        errors.append(f'{label}: valoración o adjetivo de promoción («{rt.OPINION.search(text).group(0)}»)')
    if fuente := habla_de_fuentes(text):
        errors.append(f'{label}: habla de las fuentes o de datos ausentes («{fuente}»)')
    if rt.AI_TELLS.search(text):
        errors.append(f'{label}: muletilla («{rt.AI_TELLS.search(text).group(0)}»)')
    if web := habla_del_proceso(text):
        errors.append(f'{label}: habla de la web o de sus fichas («{web.group(0)}»): describe al autor, no el catálogo de la web')
    return errors


def sin_frases_prohibidas(text, minimum, presenta=True):
    """Quita las frases con adjetivos de promoción, muletillas o que hablan de las fuentes si queda texto de sobra (un 20 % más del
    mínimo). La primera, que presenta al autor, no se toca. 27/12: pedir que se reescribiera una costaba otro turno del navegador, y
    había 5.000 correcciones para 2.100 fichas."""
    text = sin_en_el_catalogo(text)
    if not frase_prohibida(text):
        return text
    parrafos = [texto_fuentes.frases(p) for p in text.split('\n\n')]
    primera = parrafos[0][0]
    for frases in parrafos:
        for f in list(frases):
            if presenta and f is primera or not frase_prohibida(f):
                continue
            if sum(words(x) for p in parrafos for x in p) - words(f) >= minimum * 1.2:
                frases.remove(f)
    return '\n\n'.join(' '.join(p) for p in parrafos if p)


# Número de colección de Amazon pegado a un título citado con su editorial o su año: «Nueva York: 6 (La Línea…, 2026)»,
# «La campaña escarlata: 2 (2014)». Es ruido del dato, no del título; el texto lo cita sin él (26/12).
NUMERO_DE_COLECCION = re.compile(r'(?<=[^\W\d_]): \d{1,4}(?= \()')


def sin_numero_de_coleccion(text):
    """El texto sin el número de colección de Amazon tras los títulos citados."""
    return NUMERO_DE_COLECCION.sub('', text)


def obras_de(p):
    """Los libros del encargo con su saga y su número, para las comprobaciones de `coherencia_sagas`."""
    return coherencia_sagas.Obras([{'titulo': x['titulo'], 'autores': [p['nombre']], 'saga_amazon': {'nombre': x['saga'], 'numero': x['numero_en_la_saga']}} if x.get('saga')
                                   else {'titulo': x['titulo'], 'autores': [p['nombre']]} for x in p.get('libros_en_la_web', [])], catalogue.edition_key)


def clean_text(value):
    """Sin marcado del chat ni nombres internos; lo que no se puede limpiar queda vacío y falla o se omite."""
    return rt.tildes.clean_generated(re.sub(r'[ \t]+', ' ', str(value or '').replace('\r', '')).strip()) or ''


def validate(p, t, year=None):
    """(texto limpio, errores). Lo dudoso que se puede quitar sin perder la ficha se quita; lo que la deja
    coja (intro, biografía, fuentes) es error y se pide corregir."""
    year = year or datetime.now(ZoneInfo('Europe/Madrid')).year
    if not isinstance(t, dict):
        return None, ['la respuesta no es un objeto JSON']
    if t.get('slug') != p['slug']:
        return None, [f'slug distinto: debe ser {p["slug"]}']
    if t.get('identificado') is False:
        return {'slug': p['slug'], 'identificado': False}, []
    errors, out = [], {'slug': p['slug'], 'identificado': True}
    for field, lo, hi in (('intro', 40, 110), ('biografia', 100, 320)):
        text = sin_frases_prohibidas(texto_fuentes.sin_ausencias(sin_numero_de_coleccion(clean_text(t.get(field)))), lo)
        errors += _text_errors(field, text, lo, hi)
        out[field] = text
    surname = fold(p['nombre']).split()[-1] if fold(p['nombre']) else ''
    if surname and surname not in fold(out['intro']):
        errors.append('intro: debe nombrar al autor')
    start = [x for x in t.get('por_donde_empezar') or [] if isinstance(x, dict) and clean_text(x.get('titulo')) and clean_text(x.get('motivo'))]
    out['por_donde_empezar'] = [{'titulo': clean_text(x['titulo']), 'motivo': sin_frases_prohibidas(sin_numero_de_coleccion(clean_text(x['motivo'])), 10, False)}
                                for x in start[:3]]
    # Un motivo que no pasa se cae si queda otro bueno: pedir otra vez la ficha entera por él era un tercio de las correcciones.
    buenos = [x for x in out['por_donde_empezar'] if not _text_errors('', x['motivo'], 5, 70)]
    out['por_donde_empezar'] = buenos or out['por_donde_empezar']
    if not out['por_donde_empezar']:
        errors.append('por_donde_empezar: de 2 a 3 obras con su motivo')
    for x in out['por_donde_empezar']:
        errors += _text_errors('por_donde_empezar «' + x['titulo'] + '»', x['motivo'], 5, 70)
    works, keys = [], set()
    for x in t.get('obras') or []:
        if not isinstance(x, dict) or not clean_text(x.get('titulo')):
            continue
        try:
            anio = int(x.get('anio'))
        except (TypeError, ValueError):
            continue
        k = fold(x['titulo'])
        # Clásicos (Lao-Tse, San Agustín, Homero): obras anteriores al año 1000 y a. C. en negativo; sin el año 0.
        if not MIN_YEAR <= anio <= year + 2 or anio == 0 or k in keys:
            continue
        keys.add(k)
        w = {'titulo': clean_text(x['titulo']), 'anio': anio}
        original = clean_text(x.get('titulo_original'))
        if original and fold(original) != k:
            w['titulo_original'] = original
        if clean_text(x.get('saga')) and str(x.get('saga')).lower() != 'null':
            w['saga'] = clean_text(x['saga'])
        works.append(w)
    out['obras'] = sorted(works, key=lambda w: (w['anio'], fold(w['titulo'])))[:40]
    if not out['obras']:
        errors.append('obras: al menos una obra con su año de primera publicación')
    out['sagas'] = [{'nombre': clean_text(s['nombre']), 'libros': [clean_text(b) for b in s['libros'] if clean_text(b)]}
                    for s in t.get('sagas') or [] if isinstance(s, dict) and clean_text(s.get('nombre')) and isinstance(s.get('libros'), list)
                    and len([b for b in s['libros'] if clean_text(b)]) >= 2][:8]
    # Sin tomos sueltos como obras ni títulos repetidos. Los números no se guardan: cambian al entrar otro tomo y los pone la web.
    obras = obras_de(p)
    out['obras'] = coherencia_sagas.limpia_obras(out, obras)
    out['sagas'] = [{'nombre': s['nombre'], 'libros': s['libros']} for s in coherencia_sagas.ordena_sagas(out, obras) if len(s['libros']) >= 2]
    allowed = {fold(n): n for n in p.get('candidatos_parecidos', [])}
    out['parecidos'] = [{'nombre': allowed[fold(x['nombre'])], 'motivo': clean_text(x['motivo'])} for x in t.get('parecidos') or []
                        if isinstance(x, dict) and fold(x.get('nombre')) in allowed and clean_text(x.get('motivo'))
                        and not _text_errors('', clean_text(x['motivo']), 4, 60)][:4]
    faq = []
    for x in t.get('faq') or []:
        if not isinstance(x, dict):
            continue
        q, r = clean_text(x.get('pregunta')), sin_numero_de_coleccion(clean_text(x.get('respuesta')))
        if q.endswith('?') and r and not SHOP_QUESTION.search(q) and not habla_del_proceso(q) and not _text_errors('', r, 4, 90):
            faq.append({'pregunta': q if q.startswith('¿') else '¿' + q, 'respuesta': r})
    out['faq'] = faq[:5]
    if len(out['faq']) < 2:
        errors.append('faq: de 3 a 5 preguntas concretas sobre este autor, respuesta de 1 a 3 frases sin valoraciones')
    sources, urls = [], set()
    for x in t.get('fuentes') or []:
        u = clean_text(x.get('url')) if isinstance(x, dict) else ''
        if re.fullmatch(r'https://[^\s<>"]+', u) and not BAD_SOURCE.search(u) and u not in urls and texto_fuentes.fuente_util(u, p['nombre']):
            urls.add(u)
            sources.append({'titulo': sin_numero_de_coleccion(clean_text(x.get('titulo'))) or re.sub(r'^https://(www\.)?', '', u).split('/')[0], 'url': u})
    out['fuentes'] = sources[:6]
    # Con su biografía de Amazon, de la editorial o Wikidata delante, una página más que hable del autor basta.
    if len(out['fuentes']) < (1 if p.get('datos_conocidos') else 2):
        errors.append('fuentes: al menos dos páginas consultadas que hablen de este autor, con URL https completa (ni davidportodiaz.com ni la portada de un sitio)')
    return out, errors


def weak_parts(p, text):
    """Partes que pasan el validador pero salieron flojas (lista de instrucciones, vacía si ninguna).
    Un autor «no identificado» también cuenta: Instant a veces no busca y descarta a autores con Wikipedia (Fernando Trías de Bes)."""
    if text is None:
        return []
    if text.get('identificado') is False:
        hints = ([f'su Wikipedia es {p["wikipedia"]}'] if p.get('wikipedia') else [])
        hints += [f'su Wikidata es {p["wikidata"]}'] if p.get('wikidata') else []
        books = ', '.join('«' + x['titulo'] + '»' for x in p.get('libros_en_la_web', [])[:3])
        return ['identificado: dices que no identificas a ' + p['nombre'] + ' (' + '; '.join(hints + ([f'tiene en España {books}'] if books else []))
                + '). Búscalo en internet con esos datos y con la editorial de esos libros; usa identificado=false solo si ni así aparece']
    weak = []
    near = p.get('candidatos_parecidos', [])
    similar = text.get('parecidos', [])
    if len(near) >= 2 and len(similar) < 2:
        weak.append(f'parecidos: solo {len(similar)} válidos; elige de 2 a 4 de estos candidatos, con el nombre tal cual ({", ".join(near)}), '
                    'cada uno con un motivo de 12 a 30 palabras sobre lo que comparten (tema, tono, público o época), sin valoraciones')
    elif similar and min(words(x['motivo']) for x in similar) < MIN_REASON:
        weak.append(f'parecidos: hay motivos de menos de {MIN_REASON} palabras; di en 12 a 30 qué comparten (tema, tono, público o época)')
    faq = text.get('faq', [])
    if len(faq) < 3 or min(words(x['respuesta']) for x in faq) < MIN_ANSWER:
        weak.append('faq: de 3 a 5 preguntas concretas sobre este autor, cada respuesta de 15 a 50 palabras con datos (año, título, premio)')
    start = text.get('por_donde_empezar', [])
    # Con un solo libro en la web puede no haber escrito otro: 46 de 358 fichas gastaban ahí sus dos mejoras (27/12).
    if len(start) < min(2, len(p.get('libros_en_la_web', []))) or min((words(x['motivo']) for x in start), default=0) < MIN_REASON + 2:
        weak.append('por_donde_empezar: de 2 a 3 obras, cada motivo de 15 a 40 palabras (qué la hace buena entrada)')
    numeradas = {coherencia_sagas.orden_sagas.nombre_serie(x['saga']) for x in p.get('libros_en_la_web', []) if x.get('saga')}
    for x, clave, nombre, n in coherencia_sagas.inicios_intermedios(text, obras_de(p)):
        if clave in numeradas:
            weak.append(f'por_donde_empezar: «{x["titulo"]}» es el libro {n} de la saga «{nombre}»; recomienda el primero, aunque no esté en nuestra '
                        'lista, y pon la saga desde su libro 1 (si este se lee sin los anteriores, dilo en el motivo)')
    if len(text.get('obras', [])) < min(3, len(p.get('libros_en_la_web', []))):
        weak.append('obras: lista sus libros principales con el año de primera publicación (hay más en nuestra web)')
    if words(text.get('intro')) < MIN_INTRO:
        weak.append(f'intro: de {MIN_INTRO} a 90 palabras')
    if words(text.get('biografia')) < MIN_BIO:
        weak.append(f'biografia: de {MIN_BIO} a 250 palabras con origen, formación, obras clave y premios verificados')
    return weak


def richness(text):
    """Palabras de las partes secundarias: a igual número de partes flojas, gana la ficha más completa."""
    if not text or not text.get('identificado'):
        return 0
    return (sum(words(x['motivo']) for x in text.get('parecidos', [])) + sum(words(x['respuesta']) for x in text.get('faq', []))
            + sum(words(x['motivo']) for x in text.get('por_donde_empezar', [])) + len(text.get('obras', [])))


def improve_prompt(weak):
    return ('La ficha pasa el control, pero estas partes han salido flojas:\n' + '\n'.join('- ' + x for x in weak)
            + '\n\nMejóralas buscando de nuevo en internet lo que haga falta, sin inventar nada, y devuelve el objeto COMPLETO con las mismas '
              'reglas en un único bloque ```json (conserva lo que ya estaba bien).')


def publishable(p, record):
    """Lo que se publica: solo un texto identificado que pasa el validador vigente."""
    if not record or not record.get('identificado'):
        return None
    text, errors = validate(p, record)
    return None if errors else text


# ---------------------------------------------------------------- consulta

def high_power(pg, _level=None):
    """Selector de ChatGPT al máximo (High): aquí importa la búsqueda y el razonamiento, no la rapidez."""
    try:
        button = pg.locator('button[aria-label*="modelo" i], button[aria-label*="model" i]').first
        button.wait_for(state='visible', timeout=20000)
        if re.search(r'High|Alto|Pro', button.inner_text() or ''):
            return True
        button.click()
        pg.wait_for_timeout(1200)
        slider = pg.locator('[role="slider"], input[type="range"]').first
        if slider.count():
            slider.focus()
            for _ in range(4):
                pg.keyboard.press('ArrowRight')
                pg.wait_for_timeout(600)
        pg.keyboard.press('Escape')
        pg.wait_for_timeout(500)
        return bool(re.search(r'High|Alto|Pro', button.inner_text() or ''))
    except Exception:  # noqa: BLE001 - sin selector se escribe con el nivel que haya
        return False


def extract(answer):
    fenced = re.findall(r'```(?:json)?\s*(\{.*?\})\s*```', answer or '', re.S)
    tail = (answer or '')[(answer or '').find('{'):(answer or '').rfind('}') + 1]
    for chunk in fenced[::-1] + [tail]:
        try:
            value = json.loads(chunk)
        except ValueError:
            continue
        if isinstance(value, dict) and 'slug' in value:
            return value
    return None


def converse_with(p, port, wait_min, send, check, prompt, proceso, weak=None):
    """Ficha (autor o editorial) tras hasta REPAIR_TURNS correcciones y, en instant, hasta IMPROVE_PASSES pasadas de mejora
    si `weak(p, texto)` detecta partes flojas: (texto, errores). La pasada de mejora solo sustituye a la ficha si vuelve
    entera y sin errores y deja menos partes flojas (o las mismas y más completa)."""
    send = send or rt.chat
    # rt.chat llama a instant_power al abrir la pestaña: el modo sale de config/gpt-modos.json.
    rt.instant_power = high_power if gpt_modo(proceso) == 'high' else INSTANT_POWER
    instant = gpt_modo(proceso) == 'instant'
    result = {'text': None, 'errors': ['sin respuesta'], 'weak': []}
    passes = {'n': 0, 'active': False, 'flojas': None}

    def rank(text, flaws):
        # Identificada gana a «no identificada»; luego menos partes flojas; luego más completa.
        return (not (text or {}).get('identificado'), len(flaws), -richness(text))

    def improvement(n):
        if not (instant and weak and result['weak'] and passes['n'] < IMPROVE_PASSES):
            return None
        # Si la mejora anterior no quitó ninguna parte floja, otra igual tampoco: 128 de 171 segundas (27/12).
        if result['text'].get('identificado') is not False and passes['flojas'] is not None and len(result['weak']) >= passes['flojas']:
            return None
        passes['flojas'] = len(result['weak'])
        passes['n'] += 1
        passes['active'] = True
        print(f'  turno {n + 1}: mejora {passes["n"]}/{IMPROVE_PASSES} ({len(result["weak"])} partes flojas)', flush=True)
        return improve_prompt(result['weak'])

    def follow_up(answer, n):
        t = extract(answer)
        if passes['active']:
            text, errors = check(p, t) if t is not None else (None, ['sin JSON'])
            if text is not None and not errors:
                flaws = weak(p, text)
                if rank(text, flaws) < rank(result['text'], result['weak']):
                    result.update(text=text, weak=flaws)
            return improvement(n)
        if t is None:
            result['errors'] = ['respuesta sin JSON']
            return None if n > REPAIR_TURNS else 'Devuelve otra vez la respuesta completa en un único bloque ```json con el objeto pedido.'
        text, errors = check(p, t)
        if text is not None and (not errors or result['text'] is None or len(errors) <= len(result['errors'])):
            result.update(text=text, errors=errors, weak=weak(p, text) if weak and not errors else [])
        if not errors:
            return improvement(n)
        if n > REPAIR_TURNS:
            return None
        print(f'  turno {n + 1}: corrección ({"; ".join(e[:70] for e in errors)})', flush=True)
        return ('Algunos campos no pasan el control. Corrígelos con las mismas reglas y vuelve a enviar el objeto COMPLETO '
                'en un único bloque ```json:\n' + '\n'.join('- ' + e for e in errors))

    send(prompt, port, wait_min, follow_up)
    return result['text'], result['errors']


def converse(p, port, wait_min, send=None):
    return converse_with(p, port, wait_min, send, validate, build_prompt(p), 'textos-autor', weak_parts)


def save(p, text, errors, state, out=OUT, origen=None):
    entry = state.get(p['slug'], {})
    h = source_hash(p)
    base = entry if entry.get('hash') == h else {'hash': h, 'intentos': 0}
    if text is not None and not errors:
        write_json(out / (p['slug'] + '.json'), {**text, 'fuente_hash': h, 'version': VERSION, 'origen': origen or 'chatgpt-web-' + gpt_modo('textos-autor'),
                                                  'fecha_revision': datetime.now(ZoneInfo('Europe/Madrid')).strftime('%Y-%m-%d')})
        state[p['slug']] = {'hash': h, 'intentos': 0}
        return True
    state[p['slug']] = {**base, 'intentos': base.get('intentos', 0) + 1, 'errores': errors[:8]}
    return False


RESERVA_S = 3 * 3600  # una ficha con correcciones no pasa de una hora; más es un trabajador muerto


def reservar(slug, out=OUT, now=None):
    """Reserva el autor para este proceso: los carriles de libros ociosos y el bucle de ChatGPT eligen del mismo orden de
    pendientes y, sin reserva, escribirían la misma ficha a la vez. Una reserva más vieja que RESERVA_S se reutiliza."""
    path = out / '.reservas' / slug
    path.parent.mkdir(parents=True, exist_ok=True)
    now = time.time() if now is None else now
    try:
        if now - path.stat().st_mtime < RESERVA_S:
            return False
        path.unlink()
    except FileNotFoundError:
        pass
    try:
        with open(path, 'x', encoding='utf-8') as fh:
            fh.write(str(os.getpid()))
    except FileExistsError:
        return False
    return True


def liberar(slug, out=OUT):
    try:
        (out / '.reservas' / slug).unlink()
    except FileNotFoundError:
        pass


def save_shared(p, text, errors, state_path, out, origen=None):
    """save() sobre el estado leído en el momento: varios procesos escriben el mismo state.json."""
    state = read_json(state_path, {})
    ok = save(p, text, errors, state, out, origen)
    write_json(state_path, state)
    return ok


_PENDING = {'at': 0.0, 'rows': []}
PENDING_TTL_S = 1800


def una_ficha(send, port, wait_min, out=OUT, state_path=STATE, now=time.time, datos=None, solo_preparar=False,
              preparada=None):
    """Una ficha de autor con el `send` de otro proveedor (Copilot, Gemini, Meta): la usan los carriles de libros cuando
    no les queda ningún libro. La lista de pendientes se recalcula cada PENDING_TTL_S; lo ya escrito por otro proceso
    se salta por su fichero o su reserva. Devuelve None si no hay autor libre, o True/False según se guardó.
    `solo_preparar`: lo reserva y devuelve su payload sin consultar; `preparada`: escribe el que devolvió esa llamada."""
    if preparada:
        try:
            return escribir_ficha(preparada, send, port, wait_min, out, state_path)
        finally:
            liberar(preparada['slug'], out)
    data, books, authors = context(data=datos) if datos is not None else context()
    with_amazon_bios(authors, amazon_bios())
    if now() - _PENDING['at'] > PENDING_TTL_S or not _PENDING['rows']:
        _PENDING.update(at=now(), rows=[a['slug'] for a in pending(data, books, authors, read_json(state_path, {}), out)])
    by_slug = {a['slug']: a for a in authors}
    while _PENDING['rows']:
        slug = _PENDING['rows'].pop(0)
        if slug not in by_slug or (out / (slug + '.json')).exists() or not reservar(slug, out):
            continue
        entregada = False
        try:
            p = payload(by_slug[slug], data, books, authors)
            if solo_preparar:
                entregada = True
                return p
            return escribir_ficha(p, send, port, wait_min, out, state_path)
        finally:
            if not entregada:
                liberar(slug, out)
    return None


def reservada(slug, out=OUT, now=None):
    """¿Tiene otro proceso la reserva viva de este autor? Mira sin reservar."""
    try:
        return (time.time() if now is None else now) - (out / '.reservas' / slug).stat().st_mtime < RESERVA_S
    except FileNotFoundError:
        return False


def candidatas(n, out=OUT, state_path=STATE, datos=None):
    """Payloads de las n primeras fichas pendientes que siguen sin escribir ni reservar, sin reservarlas: las deja en
    disco el preparador de reading-texts.py (26/12: el carril ya no tiene el catálogo) y el carril reserva la suya al
    usarla con tomar_candidata. El mismo orden y los mismos filtros que una_ficha."""
    data, books, authors = context(data=datos) if datos is not None else context()
    with_amazon_bios(authors, amazon_bios())
    by_slug = {a['slug']: a for a in authors}
    elegidas = []
    for a in pending(data, books, authors, read_json(state_path, {}), out, buscados=demanda_google.impresiones('autores')):
        if len(elegidas) >= n:
            break
        slug = a['slug']
        if slug in by_slug and not (out / (slug + '.json')).exists() and not reservada(slug, out):
            elegidas.append(payload(by_slug[slug], data, books, authors))
    return elegidas


def libre(p, out=OUT, _momento=None):
    """¿Sigue sin escribir ni reservar una candidata de un relevo anterior? Mira sin reservar."""
    return not (out / (p['slug'] + '.json')).exists() and not reservada(p['slug'], out)


def tomar_candidata(p, out=OUT, _momento=None):
    """Reserva una ficha de `candidatas` si sigue sin escribir: la comprobación de una_ficha antes de escribirla."""
    return not (out / (p['slug'] + '.json')).exists() and reservar(p['slug'], out)


def escribir_ficha(p, send, port, wait_min, out, state_path):
    origen = getattr(send, 'origen', None)
    print(f'Autor {p["slug"]} ({len(p["libros_en_la_web"])} obras) con {origen}', flush=True)
    text, errors = converse(p, port, wait_min, send)
    ok = save_shared(p, text, errors, state_path, out, origen)
    print('  autor guardado' if ok else '  autor rechazado: ' + '; '.join(errors), flush=True)
    return ok


def loop(args):
    state = read_json(STATE, {})
    result = {'since': 0, 'publishing': None}
    try:
        return _loop(args, state, result)
    finally:
        # Lo guardado tras la última publicación se publica al salir (fin de pendientes, de tiempo o de --max, o
        # sesión caída): si no, el siguiente arranque no lo ve como pendiente y nunca se publicaría (Codex, PR #1546).
        if result['publishing'] is not None:
            result['publishing'].wait()
        if args.publish_every and result['since']:
            print('Publicación final de', result['since'], 'textos', flush=True)
            rt.start_publish().wait()


def _loop(args, state, result):
    deadline, done = time.time() + args.hours * 3600, 0
    while time.time() < deadline and done < args.max:
        data, books, authors = context()
        with_amazon_bios(authors, amazon_bios())
        todo = [a for a in pending(data, books, authors, read_json(STATE, {}))
                if (not args.slug or a['slug'] in args.slug) and not (OUT / '.reservas' / a['slug']).exists()][:1]
        if not todo:
            print('Sin pendientes', flush=True)
            break
        if not reservar(todo[0]['slug']):
            continue
        p = payload(todo[0], data, books, authors)
        print(f'{p["slug"]} ({len(p["libros_en_la_web"])} obras en la web)', flush=True)
        try:
            text, errors = converse(p, args.port, args.wait_min)
        except Exception as exc:  # noqa: BLE001 - un fallo del navegador no gasta intentos del autor
            liberar(p['slug'])
            wait = rt.idle_seconds(exc)
            print(f'  {type(exc).__name__}: {exc}; espera {wait // 60:.0f} min', flush=True)
            if type(exc).__name__ == 'ChatGPTLoginRequired':
                return 2
            time.sleep(wait)
            continue
        ok = save_shared(p, text, errors, STATE, OUT)
        liberar(p['slug'])
        done += 1
        result['since'] += ok
        print('  guardado' + (' (no identificado: no se publica)' if ok and not text.get('identificado') else '') if ok else '  rechazado: ' + '; '.join(errors), flush=True)
        # Una sola publicación a la vez: comparten el árbol .local/reading-texts/main, que cada una limpia al empezar.
        if result['publishing'] is not None and result['publishing'].poll() is not None:
            result['publishing'] = None
        if args.publish_every and result['since'] >= args.publish_every and result['publishing'] is None:
            result['publishing'] = rt.start_publish()
            result['since'] = 0
    return 0


# ---------------------------------------------------------------- publicación (la llama reading-texts.py publish)

def misma_identidad(a, record):
    return record.get('fuente_hash') in (None, source_hash({k: v for k, v in a.items() if v}))


def copy_valid(tree, out=OUT):
    """Copia a `tree/data/reading-author-texts` los textos que pasan el validador con los datos de `tree`."""
    if not out.exists():
        return 0
    data, books, authors = context(tree)
    by_slug = {a['slug']: a for a in authors if eligible(a, books)}
    con_ficha = {a['nombre'] for a in by_slug.values()}
    target = tree / PUBLISHED
    copied = 0
    for path in textos_ya_publicados.por_revisar(out, target, out.parent / 'ya-publicados.json'):
        a = by_slug.get(path.stem)
        record = read_json(path)
        # Escrito con otra identidad (un homónimo que ya se soltó): `pending` lo vuelve a encargar; copiarlo devolvía la biografía ajena.
        if a and record and not misma_identidad(a, record):
            continue
        # Los parecidos se eligieron entre los candidatos del día del encargo (validate lo comprobó al guardar): aquí basta
        # con que sigan teniendo ficha. Exigir los candidatos de hoy los borraba cada vez que cambiaba la lista.
        text = publishable(payload(a, data, books, authors)
                           | {'candidatos_parecidos': [x['nombre'] for x in record.get('parecidos') or [] if x.get('nombre') in con_ficha]}, record) if a and record else None
        if text:
            target.mkdir(parents=True, exist_ok=True)
            write_json(target / path.name, {**text, 'fecha_revision': record['fecha_revision'], 'origen': record.get('origen')})
            copied += 1
    return copied


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('pending')
    pr = sub.add_parser('prompt')
    pr.add_argument('--slug', required=True)
    va = sub.add_parser('validate')
    va.add_argument('files', nargs='+', type=Path)
    ru = sub.add_parser('run')
    ru.add_argument('--port', type=int, default=9240)
    ru.add_argument('--max', type=int, default=10 ** 6)
    ru.add_argument('--hours', type=float, default=24)
    ru.add_argument('--wait-min', type=int, default=25)
    ru.add_argument('--slug', nargs='*', help='solo estos autores')
    ru.add_argument('--publish-every', type=int, default=0, help='0 = solo guardar en .local')
    args = parser.parse_args(argv)
    if args.cmd == 'run':
        return loop(args)
    data, books, authors = context()
    by_slug = {a['slug']: a for a in authors}
    if args.cmd == 'pending':
        rows = pending(data, books, authors, read_json(STATE, {}))
        print(f'{len(rows)} pendientes')
        for a in rows[:20]:
            print(a['slug'], len(author_books(a, books)))
    elif args.cmd == 'prompt':
        print(build_prompt(payload(by_slug[args.slug], data, books, authors)))
    elif args.cmd == 'validate':
        bad = 0
        for path in args.files:
            record = read_json(path)
            a = by_slug.get(record.get('slug'))
            _, errors = validate(payload(a, data, books, authors), record) if a else (None, ['autor desconocido'])
            bad += bool(errors)
            print(path.stem, 'OK' if not errors else '; '.join(errors))
        return 1 if bad else 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
