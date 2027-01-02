#!/usr/bin/env python3
"""Completa las fichas de autor con Wikidata y Wikimedia Commons: vida, Q-id, ID de autor de Amazon y foto libre.

Solo añade datos verificables y nunca pisa lo que ya hay:
- Identidad: el autor se casa con un humano de Wikidata cuyo nombre (etiqueta o alias) coincide sin tildes ni
  mayúsculas. Entre varios homónimos gana el único con oficio de escritura (escritor, novelista, ilustrador...);
  si quedan dos o ninguno, el autor se deja como estaba y se apunta como ambiguo. Mejor sin datos que con los de otro.
- La foto pide además que un libro del catálogo salga en su Wikipedia o entre sus obras en Wikidata (`same_person`).
- Vida: P569/P570 con precisión de día (AAAA-MM-DD) o de año (AAAA); el resto se descarta.
- Amazon: P4862 (Amazon author ID) alimenta la página de autor de Amazon con el tag de afiliado.
- Foto: P18 o, si no tiene, la imagen principal libre de su artículo de Wikipedia (es, en, ca, gl, eu, fr, it, de,
  pt); nunca firmas, escudos, logotipos ni dibujos vectoriales. Solo con licencia libre (CC0, CC BY, CC BY-SA, dominio público); se reduce a 320 px en WebP y se guarda
  en el almacén externo de portadas (`READING_COVERS_STORE_DIR`) con su crédito y licencia. Sin almacén no hay foto:
  las imágenes no engordan este repositorio.

La carga nocturna lo llama cada noche (`run`, con plazo): los autores nuevos, los pendientes de foto y los que
Wikidata no conocía hace `RECHECK_DAYS` días se completan solos. La identidad se decide por lotes (una consulta SPARQL
por `LOTE` nombres, `candidatos_lote`); la búsqueda de uno en uno queda para los que el lote no encuentra.

Uso: python scripts/enrich-reading-authors.py [--limite N] [--solo slug,slug] [--sin-fotos] [--subir] [--segundos N]
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import premios_libros
import reading_author_links as third_party_links  # noqa: E402
from author_names import nombre_de_lugar, photo_credit_name  # noqa: E402
import reading_cover_store as cover_store  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_signos import reparar_signos  # noqa: E402
from reading_author_wikipedia import WikipediaSummaries, fill_bios_by_qid  # noqa: E402

AUTHORS = ROOT / 'data/reading-authors.json'
REPORT = ROOT / 'data/reading-authors-wikidata.json'
WD = 'https://www.wikidata.org/w/api.php'
COMMONS = 'https://commons.wikimedia.org/w/api.php'
UA = 'catalogo-lecturas-bot/1.0 (generador estatico; contacto en la web)'
COLLECTIVE = {'Varios autores', 'Anónimo'}
# Sin pausa propia entre peticiones (06/12): con 1 s fijo cada autor costaba ~16 s y la carga solo miraba 182 de 801
# por noche. Wikimedia pide peticiones en serie, no un ritmo; el freno real es su 429 con Retry-After, que get_json y
# get_bytes respetan. WIKIMEDIA_PAUSA permite poner una pausa opcional (0 = sin pausa).
PAUSE = float(os.getenv('WIKIMEDIA_PAUSA', '0') or 0)
MAX_RETRY_AFTER = 120  # s: un plazo mayor aplaza el autor en vez de esperar en la pasada
# Oficios de escritura y libro ilustrado: deshacen empates entre homónimos.
WRITING = {
    'Q36180', 'Q482980', 'Q6625963', 'Q49757', 'Q4853732', 'Q11774202', 'Q12144794', 'Q15949613', 'Q15980158',
    'Q10297252', 'Q18844224', 'Q18814623', 'Q214917', 'Q28389', 'Q8178443', 'Q1930187', 'Q1607826', 'Q333634',
    'Q644687', 'Q715301', 'Q3658608', 'Q201788', 'Q4964182',
}  # escritor, autor, novelista, poeta, infantil, ensayista, prosista, cuentos, no ficción, policiaca, ciencia
# ficción, autobiógrafo, dramaturgo, guionista, libretista, periodista, editor, traductor, ilustrador, historietista,
# caricaturista, historiador, filósofo
FREE = re.compile(r'^(cc0|cc[ -]by(?:[ -]sa)?(?: [0-9.]+)?|public domain|pd(?:-.*)?|dominio público)', re.I)
PHOTO_WIDTH = 320
# Versión de la búsqueda de foto: al añadir una fuente nueva se sube y los autores sin foto se vuelven a mirar.
# 3 (23/12): las claves de título también sin el ruido de edición del final (EDITION_NOISE).
PHOTO_SEARCH = 3
# Ruido de edición al final de un título del catálogo, ya normalizado: «Nausicaä nº 05», «El mundo de Sofía. Volumen I»,
# «Astérix y los normandos. Edición especial», «Cunetas (2.ª edición)», «Estuche Saga Compostela». Con él, el título no
# sale tal cual en la Wikipedia del autor ni entre sus obras en Wikidata y la foto se perdía (23/12: 163 autores con P18
# libre). Se añade la clave sin el ruido, no se quita la original («Fahrenheit 451» sigue valiendo entera).
EDITION_NOISE = re.compile(r'(?: (?:no|num|numero|vol|volumen|tomo|parte) [0-9ivxlc]+(?: [0-9]+)?'
                           r'| (?:[0-9]+a )?edicion(?: (?:especial|coleccionista|de lujo|ilustrada|integral|aniversario|'
                           r'revisada|definitiva|limitada|[0-9]+a))?| estuche| [0-9]+)+$')
RECHECK_DAYS = 60  # un autor que Wikidata no conocía se vuelve a buscar pasado este plazo
WIKIS = ('es', 'en', 'ca', 'gl', 'eu', 'fr', 'it', 'de', 'pt')
NOT_PORTRAIT = re.compile(r'(firma|signature|signatur|autograph|logo|escudo|coat[ _]of[ _]arms|grave|tumba|cemetery|cementerio|'
                          r'cmentarz|friedhof|cimeti[èe]re|cimitero|кладовище|кладбищ|могила|'
                          r'statue|estatua|monument|placa|plaque|\.svg$|\.pdf$|\.djvu$)', re.I)


def norm(text: str) -> str:
    text = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


# Lo que cuesta la pasada (26/12, medido en local con 30 autores nuevos y el método de uno en uno: 2,6 peticiones
# por autor, un 429 cada ~11 peticiones con Retry-After de ~56 s: 359 de 384 s fueron espera, 12,8 s por autor).
CONTADOR = {'peticiones': 0, 'esperas_429': 0, 'espera_429_s': 0}


def fetch(url: str, timeout: int, read, *, data: bytes | None = None, headers: dict | None = None):
    """Una petición en serie con reintentos: ante red caída o 429 espera lo que pida el servidor (Retry-After) o un
    plazo creciente. Es el único freno: sin él, una pasada sin pausa fija acabaría en errores por autor.
    Un 4xx distinto de 408/429 es permanente y sale sin reintentar; un Retry-After mayor que MAX_RETRY_AFTER no se
    adelanta: el error sube y el autor queda para la próxima pasada (CodeRabbit, #1863)."""
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, data=data, headers={'User-Agent': UA, **(headers or {})})
            CONTADOR['peticiones'] += 1
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return read(resp)
        except Exception as exc:  # noqa: BLE001 - red, 5xx, 408 o 429: se reintenta
            code = getattr(exc, 'code', None)
            if attempt == 3 or (isinstance(code, int) and 400 <= code < 500 and code not in (408, 429)):
                raise
            wait = getattr(exc, 'headers', None) and exc.headers.get('Retry-After')
            if wait and str(wait).isdigit():
                if int(wait) > MAX_RETRY_AFTER:
                    raise
                if code == 429:
                    CONTADOR['esperas_429'] += 1
                    CONTADOR['espera_429_s'] += int(wait)
                time.sleep(int(wait))
            else:
                time.sleep(10 * (attempt + 1))
    return None


def get_json(url: str, params: dict) -> dict:
    query = urllib.parse.urlencode({**params, 'format': 'json', 'formatversion': 2})
    return fetch(f'{url}?{query}', 30, json.load) or {}


def get_bytes(url: str) -> bytes:
    return fetch(url, 60, lambda resp: resp.read())


def search(name: str) -> list[str]:
    ids = []
    for lang in ('es', 'en'):
        data = get_json(WD, {'action': 'wbsearchentities', 'search': name, 'language': lang, 'uselang': lang,
                             'type': 'item', 'limit': 10})
        ids += [hit['id'] for hit in data.get('search', []) if hit['id'] not in ids]
        time.sleep(PAUSE)
    return ids


# Búsqueda por lotes (26/12): una consulta SPARQL con LOTE nombres decide de una vez lo que antes costaba 2-3
# peticiones y casi 13 s por autor (run 51832251393: 104 de 24.586 pendientes en 34 min). Busca humanos (P31 Q5) cuya
# etiqueta o alias en es, en, ca o mul es exactamente el nombre; choose() elige entre ellos con las mismas reglas.
SPARQL = 'https://query.wikidata.org/sparql'
LOTE = 100  # nombres por consulta: 50 tardaban 1,6 s y 200, 20 s (medido el 26/12)
LOTES_FALLIDOS = 3
LOTE_IDIOMAS = ('es', 'en', 'ca', 'mul')


PARTICULAS = re.compile(r'(?<=\S )(De|Del|La|Las|Los|Du|Da|Di|Do|Dos|Das|Van|Von|Der|Den|Le|Y|E)(?= \S)')


def variantes(nombre: str) -> list[str]:
    """El nombre tal cual y las formas que la etiqueta exacta suele llevar distintas: sin tildes («Fernando Trias de
    Bes»), con las iniciales juntas o separadas («J.R.R. Tolkien» / «J. R. R. Tolkien»), con las partículas en
    minúscula («Daphne Du Maurier» / «Daphne du Maurier») y, si viene en mayúsculas, en forma de nombre («PEYO»)."""
    base = re.sub(r'\s+', ' ', nombre or '').strip()
    out = [base] if base else []
    sin_tildes = ''.join(c for c in unicodedata.normalize('NFKD', base) if not unicodedata.combining(c))
    juntas = re.sub(r'\b([A-Z])\. (?=[A-Z]\.)', r'\1.', base)
    sueltas = re.sub(r'\b([A-Z])\.(?=[A-Z])', r'\1. ', base)
    particulas = PARTICULAS.sub(lambda m: m[1].lower(), base)
    nombre_propio = base.title() if base.isupper() else ''
    for forma in (sin_tildes, juntas, sueltas, particulas, nombre_propio):
        if forma and forma not in out:
            out.append(forma)
    return out


def literal(texto: str) -> str:
    return '"' + texto.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ').replace('\r', ' ') + '"'


def candidatos_lote(nombres: list[str]) -> dict[str, list[str]]:
    """{nombre: [QID...]} de los humanos con ese nombre exacto (o una de sus variantes) como etiqueta o alias, para
    todos los nombres (lista vacía si no hay ninguno). Un solo hilo, con el mismo `fetch` (Retry-After) y la misma
    identificación genérica. Si el servicio falla, el error sube y esos autores van a la búsqueda de uno en uno."""
    por_texto: dict[str, set[str]] = {}
    for nombre in nombres:
        for forma in variantes(nombre):
            por_texto.setdefault(forma, set()).add(nombre)
    if not por_texto:
        return {nombre: [] for nombre in nombres}
    vals = ' '.join(f'{literal(forma)}@{lang}' for forma in por_texto for lang in LOTE_IDIOMAS)
    query = ('SELECT DISTINCT ?n ?item WHERE { VALUES ?n { ' + vals + ' } '
             '?item rdfs:label|skos:altLabel ?n . ?item wdt:P31 wd:Q5 . }')
    data = fetch(SPARQL, 90, json.load, data=urllib.parse.urlencode({'query': query}).encode(),
                 headers={'Accept': 'application/sparql-results+json',
                          'Content-Type': 'application/x-www-form-urlencoded'})
    if not isinstance(data, dict) or not isinstance(data.get('results', {}).get('bindings'), list):
        raise ValueError('respuesta SPARQL sin resultados')
    out: dict[str, list[str]] = {nombre: [] for nombre in nombres}
    for fila in data['results']['bindings']:
        qid = str(fila.get('item', {}).get('value', '')).rsplit('/', 1)[-1]
        if not re.fullmatch(r'Q\d+', qid):
            continue
        for nombre in por_texto.get(fila.get('n', {}).get('value', ''), ()):
            if qid not in out[nombre]:
                out[nombre].append(qid)
    return out


# «mul» es la etiqueta común a todos los idiomas: Wikidata está quitando las etiquetas por idioma que la repiten
# (06/12: Michel Foucault, Q44272, solo tenía «mul» y el nombre ya no casaba → «sin candidato»).
LANGUAGES = 'mul|es|en|ca|gl|eu|fr|it|de|pt'


def entities(ids: list[str]) -> dict:
    out = {}
    for i in range(0, len(ids), 50):
        data = get_json(WD, {'action': 'wbgetentities', 'ids': '|'.join(ids[i:i + 50]),
                             'props': 'labels|aliases|descriptions|claims|sitelinks', 'languages': LANGUAGES})
        out.update(data.get('entities', {}))
        time.sleep(PAUSE)
    return out


def eswiki_titles(qids: list[str]) -> dict:
    """Título del artículo de es.wikipedia enlazado desde cada elemento (sitelink eswiki)."""
    out = {}
    for i in range(0, len(qids), 50):
        data = get_json(WD, {'action': 'wbgetentities', 'ids': '|'.join(qids[i:i + 50]), 'props': 'sitelinks',
                             'sitefilter': 'eswiki'})
        for qid, entity in data.get('entities', {}).items():
            title = ((entity.get('sitelinks') or {}).get('eswiki') or {}).get('title')
            if title:
                out[qid] = title
        time.sleep(PAUSE)
    return out


def altas(payload: dict, root: Path, today: dt.date) -> dict:
    """Autores nuevos y fichas bibliográficas al día con el catálogo publicado (reading_intake_pipeline.alta_autores)."""
    from reading_intake_pipeline import alta_autores
    path = root / 'data/reading-catalogue.json'
    if not catalogue_store.exists(path):
        return {'altas': 0, 'actualizados': 0}
    return alta_autores(payload, catalogue_store.load(path), today.isoformat())


def values(entity: dict, prop: str) -> list:
    return [c['mainsnak'].get('datavalue', {}).get('value') for c in entity.get('claims', {}).get(prop, [])
            if c.get('rank') != 'deprecated' and c['mainsnak'].get('snaktype') == 'value']


def names_of(entity: dict, *, alias: bool = True) -> set[str]:
    found = {v['value'] for v in entity.get('labels', {}).values()}
    if alias:
        found |= {a['value'] for group in entity.get('aliases', {}).values() for a in group}
    return {norm(n) for n in found}


# Lo que la ficha tiene por su Q-id: si el Q-id era de otra persona, se va todo con él.
DE_WIKIDATA = ('wikidata', 'wikidata_descripcion', 'identificadores', 'nacimiento', 'fallecimiento', 'pais', 'pais_wikidata',
               'lugar_nacimiento')
_ANIO = r'(1\d{3}|20[0-2]\d)'
# Entre «nacido» y su año no puede empezar otra cosa: «nacido en Alemania y nacionalizado estadounidense en 1940» (28/12: Einstein).
_HASTA_SU_ANIO = r'(?:(?!nacionaliz|vinculad|afincad|residente|desde|became|década)[^.;()0-9]){0,60}'
_NACIDO = re.compile(rf'\bnaci(?:ó|d[oa])\b{_HASTA_SU_ANIO}(?:\d{{1,2}} de \w+ de )?{_ANIO}\b')
_NACIDO_ENTRE_PARENTESIS = re.compile(rf'\((?:[^()0-9]{{2,40}}, {_ANIO}|{_ANIO}\s*[-–]\s*\d{{4}})\)')
_NO_CONFUNDIR = re.compile(r'(?:no debe|sin) confundir(?:se|lo|la)? con ([^.;]{3,240})', re.I)
MARGEN_NACIMIENTO = 10  # años: por debajo suele ser la misma persona con la fecha mal en una de las dos fuentes
MARGEN_CON_OTRO_LUGAR = 1  # salvo que tampoco cuadre el sitio: otro año y otro lugar son otra persona


def _raices(text: str) -> set[str]:
    return {w[:6] for w in re.findall(r'[a-z]{6,}', norm(text or ''))}


def anios_de_nacimiento(text: str) -> list[int]:
    """Los años de nacimiento que da el texto propio de una ficha."""
    found = list(_NACIDO.finditer(text)) or list(_NACIDO_ENTRE_PARENTESIS.finditer(text[:200]))
    return [int(next(g for g in m.groups() if g)) for m in found]


def confirma_identidad(author: dict, text: str) -> bool:
    """El texto propio da el nacimiento del elemento enlazado: si la biografía de Amazon dice otro, el homónimo es el de
    Amazon (28/12: el filósofo Juan Arnau, de 1968, perdía su identidad por el Juan Arnau de los clubes, de 1956).

    No basta si el enlazado murió antes de que naciera el de Amazon: ese texto se escribió con la identidad equivocada
    delante (Dalai Lama contaba la vida del quinto, 1617-1682, y sus libros son del actual, de 1935)."""
    enlazado, muerte = ((author.get(k) or '')[:4] for k in ('nacimiento', 'fallecimiento'))
    en_amazon = nacido_segun_amazon(author['nombre'], author.get('amazon_biografia') or '')
    if en_amazon and muerte.isdigit() and int(muerte) < en_amazon:
        return False
    return enlazado.isdigit() and any(abs(a - int(enlazado)) <= MARGEN_NACIMIENTO for a in anios_de_nacimiento(text or ''))


def es_homonimo(author: dict, text: str) -> bool:
    """La ficha propia (escrita leyendo sus libros) habla de otra persona que el elemento de Wikidata enlazado.

    24/12: el nombre y el oficio de escribir no bastaban. 40 de 1.456 fichas contaban la vida de otro: Marcos Vázquez
    (Fitness Revolucionario) era un informático uruguayo; Carlos Simón, médico y teólogo, un árbitro brasileño; Julia
    Cameron, una fotógrafa de 1815; varias, con su foto. Dos señales: el año de nacimiento no cuadra ni de lejos, o el
    texto avisa «no debe confundirse con…» y describe justo a la persona enlazada."""
    if not author.get('wikidata') or not text:
        return False
    enlazado = (author.get('nacimiento') or '')[:4]
    # Todas las menciones, no la primera: «nacida en Madrid y vinculada a Almería desde 1981» no es su nacimiento si la
    # biografía dice luego «nació en Madrid el 23 de octubre de 1945» (26/12: Ana María Romero Yebra perdía su Q-id).
    # Basta una mención que cuadre con el enlazado para que sea la misma persona.
    anios = anios_de_nacimiento(text)
    # 02/01: con menos de diez años de diferencia, el lugar decide. Mikel Alonso (Bilbao, 1973), investigador, llevaba los
    # datos del futbolista de Tolosa de 1980; 26 fichas así. Francesco Patrizi (1528 o 1529) es el mismo.
    lugar = norm(author.get('lugar_nacimiento') or '')
    margen = MARGEN_CON_OTRO_LUGAR if lugar and lugar not in norm(text) else MARGEN_NACIMIENTO
    if anios and enlazado.isdigit() and enlazado not in text and all(abs(a - int(enlazado)) > margen for a in anios):
        return True
    aviso = _NO_CONFUNDIR.search(text)
    if not aviso:
        return False
    otro = norm(aviso[1])
    propios = set(norm(author['nombre']).split())
    mismo_nombre = propios <= set(re.findall(r'\w+', otro)) or 'mismo nombre' in otro or 'homonim' in otro
    rasgos = _raices(f"{author.get('wikidata_descripcion') or ''} {author.get('biografia_breve') or ''}") - _raices(author['nombre'])
    return mismo_nombre and bool((enlazado and enlazado in otro) or rasgos & _raices(aviso[1]))


# Lo que sigue al nombre al empezar una biografía de Amazon: «(Zaragoza, 1960)», «(1950-2023)», « nació en Popayán en 1978»,
# « was born in Madrid, 1986». Se admite un apellido o dos más entre medias («Diana García Palacios (Madrid, 1981)»).
_MAS_APELLIDOS = r'(?:,? (?:de |del |la )*[A-ZÁÉÍÓÚÑÜ][\w-]+){0,3},? ?'
_TRAS_EL_NOMBRE = re.compile(
    _MAS_APELLIDOS + rf'(?:\((?:[^()0-9]{{2,60}}, |(?:n\.|born|nacid[oa])[^()]{{0,25}}? )?{_ANIO}(?:\s*[-–]\s*\d{{4}})?\)'
    rf'|[^.;()0-9]{{0,40}}?\b(?:naci(?:ó|d[oa])|born)\b{_HASTA_SU_ANIO}(?:\d{{1,2}} de \w+ de(?:l)? |\d{{1,2}},? )?{_ANIO}\b)')
_SELLO = re.compile(r'\bes (?:el|un|una) (?:nuevo |nueva )?(?:sello|editorial|imprenta)\b')


def nacido_segun_amazon(name: str, text: str) -> int | None:
    """Año de nacimiento con el que se presenta al autor su biografía de Amazon, o None.

    Solo el que va pegado a su nombre, al empezar: más adelante hay años de premios y de libros, y muchas biografías de
    Amazon son del traductor, del ilustrador o del prologuista (28/12: Radclyffe Hall, John Stuart Mill)."""
    words = name.split()
    inicio = re.match(rf'[^.;()]{{0,40}}?\b{re.escape(words[0])}\b', text)
    if not inicio:
        return None
    resto = text[inicio.end():]
    for word in words[1:]:  # «Arancha Rodríguez nació…» para «Arancha Rodríguez Fernández»
        sigue = re.match(rf'[^.;()]{{0,20}}?\b{re.escape(word)}\b', resto[:40])
        if not sigue:
            if word is words[1]:
                return None
            break
        resto = resto[sigue.end():]
    m = _TRAS_EL_NOMBRE.match(resto)
    return int(next(g for g in m.groups() if g)) if m else None


def contradice_amazon(author: dict) -> bool:
    """La biografía de Amazon presenta a otra persona que el elemento de Wikidata enlazado, o a un sello editorial.

    28/12: 19 fichas sin texto propio contaban la vida de otro: el nutricionista Carlos Ríos era un novelista argentino;
    el pediatra Carlos González, un beisbolista; la cantante María Jiménez, una traductora uruguaya; y Origen, el sello
    de Penguin Random House, un teólogo del siglo III."""
    text = author.get('amazon_biografia') or ''
    enlazado = (author.get('nacimiento') or '')[:4]
    if not author.get('wikidata') or not text:
        return False
    if re.match(re.escape(author['nombre']) + r'\b', text, re.I) and _SELLO.match(text[len(author['nombre']):].lstrip()):
        return True
    anio = nacido_segun_amazon(author['nombre'], text)
    # El año enlazado en cualquier parte del texto basta para que sea la misma persona.
    return bool(anio and enlazado.isdigit() and abs(anio - int(enlazado)) > MARGEN_NACIMIENTO and enlazado not in text)


def restos_de_identidad(author: dict, entry: dict) -> list[str]:
    """Campos de Wikidata que siguen en una ficha cuyo Q-id ya se soltó por ser de otra persona.

    02/01: 38 fichas conservaban el país y el lugar del homónimo (se soltaron antes de que esos campos existieran)."""
    if author.get('wikidata') or not (entry or {}).get('descartados'):
        return []
    return [key for key in DE_WIKIDATA if key in author]


def soltar_identidad(author: dict, report: dict, today: dt.date, motivo: str = 'homónimo') -> None:
    """Quita de la ficha lo que vino de un Q-id ajeno y lo deja descartado: ninguna pasada posterior lo vuelve a elegir."""
    entry = report.get(author['slug']) or {}
    descartados = sorted({*entry.get('descartados', ()), *filter(None, [author.get('wikidata')])})
    for key in DE_WIKIDATA:
        author.pop(key, None)
    if urllib.parse.urlparse((author.get('foto') or {}).get('fuente_url') or '').hostname == 'commons.wikimedia.org':
        author.pop('foto')
    if (urllib.parse.urlparse(author.get('biografia_fuente_url') or '').hostname or '').endswith('wikipedia.org'):
        for key in ('biografia_breve', 'biografia_fecha_revision', 'biografia_fuente_nombre', 'biografia_fuente_url'):
            author.pop(key, None)
    report[author['slug']] = {'qid': None, 'motivo': motivo, 'fecha': today.isoformat(), 'descartados': descartados}


def soltar_homonimos(payload: dict, report: dict, root: Path, today: dt.date) -> int:
    sueltos = 0
    for author in payload['autores']:
        entry = report.get(author['slug']) or {}
        if restos_de_identidad(author, entry):
            soltar_identidad(author, report, today, entry.get('motivo') or 'homónimo')
            sueltos += 1
            continue
        if author.get('wikidata') and author['wikidata'] in (entry.get('descartados') or ()):
            # Un QID ya descartado que vuelve a la ficha se suelta siempre, sin mirar textos ni tipo: una carga de una
            # rama anterior a la corrección lo reintroduce al trasladar sus datos (26/12: #3054 devolvió Q583076 a
            # juan-martinez tras #2983, y check-wikidata-sameas tumbó el merge gate). Un QID verificado distinto se queda.
            verificado = entry.get('qid') if entry.get('motivo') in VERIFICADO else None
            soltar_identidad(author, report, today)
            if verificado:
                report[author['slug']] = entry
            sueltos += 1
            continue
        path = root / 'data/reading-author-texts' / f"{author['slug']}.json"
        if author.get('tipo') != 'bibliografico' or not author.get('wikidata'):
            continue
        own = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
        texto = f"{own.get('intro') or ''} {own.get('biografia') or ''}"
        if es_homonimo(author, texto) or (contradice_amazon(author) and not confirma_identidad(author, texto)):
            soltar_identidad(author, report, today)
            sueltos += 1
    return sueltos


def is_human(entity: dict) -> bool:
    return any(isinstance(v, dict) and v.get('id') == 'Q5' for v in values(entity, 'P31'))


def writes(entity: dict) -> bool:
    return any(isinstance(v, dict) and v.get('id') in WRITING for v in values(entity, 'P106'))


# Motivos con los que el QID cuenta como verificado (los mismos que acepta check-wikidata-sameas.py).
VERIFICADO = frozenset({'escritor', 'escritor más conocido'})


def choose(name: str, found: dict) -> tuple[str | None, str]:
    """Q-id del autor o None con el motivo (sin candidatos / ambiguo)."""
    wanted = norm(name)
    # Una sola palabra casa con el apellido o el apodo de cualquiera («Kishimoto» era el autor de Naruto y «Carlos», un
    # actor): ahí solo vale el nombre principal del elemento, no sus alias.
    people = [e for e in found.values() if is_human(e) and wanted in names_of(e, alias=len(wanted.split()) > 1)]
    if not people:
        return None, 'sin candidato'
    writers = [e for e in people if writes(e)]
    if len(writers) == 1:
        return writers[0]['id'], 'escritor'
    if not writers:
        return None, f'sin oficio de escritura ({len(people)})'
    # Un alias no iguala a un nombre principal (25/12: «Emily Brontë» salía ambiguo porque Charlotte Brontë la lleva de
    # alias y 14 libros se quedaban sin ficha): si solo uno de los escritores se llama así en su etiqueta, es ese.
    propios = [e for e in writers if wanted in names_of(e, alias=False)]
    if len(propios) == 1 and len(wanted.split()) > 1:
        return propios[0]['id'], 'escritor'
    # Homónimos escritores: gana el claramente más conocido (el doble de Wikipedias que el siguiente, y al menos 10).
    ranked = sorted(writers, key=lambda e: len(e.get('sitelinks', {})), reverse=True)
    top, second = (len(e.get('sitelinks', {})) for e in ranked[:2])
    if top >= 10 and top >= 2 * second:
        return ranked[0]['id'], 'escritor más conocido'
    return None, f'ambiguo ({len(writers)})'


def falta_confirmar(name: str, entity: dict) -> bool:
    """Un nombre de una sola palabra no identifica a nadie aunque hoy Wikidata conozca a un único escritor que se llame así.

    02/01: «Disney» era un director de cine indio; «Perilla» (A Business Proposal), una poeta romana, y «Turner», Tina
    Turner. Salvo que sea muy conocido (Platón, Quino), hace falta un libro del catálogo que lo una a esa persona."""
    return len(norm(name).split()) == 1 and len(entity.get('sitelinks', {})) < 10


def life(entity: dict, prop: str) -> str | None:
    for v in values(entity, prop):
        if not isinstance(v, dict) or not str(v.get('time', '')).startswith('+'):
            continue  # fechas antes de Cristo o sin valor
        stamp, precision = v['time'][1:], v.get('precision', 0)
        year = stamp[:4]
        if prop == 'P569' and year < '1000' and not values(entity, 'P570'):
            continue  # quien solo publica el día de su cumpleaños consta con un año inventado (02/01: Miman, «0007»)
        if precision >= 11 and stamp[5:10] != '00-00':
            return stamp[:10]
        if precision >= 9:
            return year
    return None


def amazon_id(entity: dict) -> str | None:
    for v in values(entity, 'P4862'):
        if isinstance(v, str) and re.fullmatch(r'[A-Z0-9]{10}', v):
            return v
    return None


IDENTIFIERS = {'P214': ('viaf', 'https://viaf.org/viaf/{}'), 'P213': ('isni', 'https://isni.org/isni/{}'),
               'P950': ('bne', 'https://datos.bne.es/resource/{}'), 'P2963': ('goodreads', 'https://www.goodreads.com/author/show/{}')}


def identifiers(entity: dict) -> dict:
    """Fichas de autoridad del mismo autor (sameAs): Wikipedia en español, VIAF, ISNI, BNE, Goodreads y web oficial."""
    out = {}
    title = entity.get('sitelinks', {}).get('eswiki', {}).get('title')
    if title:
        out['wikipedia'] = 'https://es.wikipedia.org/wiki/' + urllib.parse.quote(title.replace(' ', '_'))
    for prop, (name, pattern) in IDENTIFIERS.items():
        found = [v for v in values(entity, prop) if isinstance(v, str) and re.fullmatch(r'[0-9A-Za-z_.-]{1,40}', v.replace(' ', ''))]
        if found:
            out[name] = pattern.format(urllib.parse.quote(found[0].replace(' ', '')))
    web = [v for v in values(entity, 'P856') if isinstance(v, str) and re.match(r'https://[^\s<>]+$', v)]  # la ficha solo enlaza https
    if web:
        out['web'] = web[0]
    return out


DESCRIPCION = 1  # versión de la búsqueda de descripción: subirla vuelve a mirar a los casados
LUGAR = 1  # versión de la búsqueda de país y lugar de nacimiento (P27/P19): subirla vuelve a mirar a los casados
PREMIOS_DIAS = 90  # cada cuánto se vuelve a mirar si un autor ha ganado algún premio
PREMIOS_POR_PASADA = 2000  # 40 consultas: un cambio en la lista de premios se reparte en unas noches
PLACE_LANGS = 'es|mul'  # solo nombres en español (o el multilingüe): un «Germany» en la ficha es peor que nada


def item_claim(entity: dict, prop: str) -> str | None:
    """QID del valor vigente de una propiedad de elemento: el de rango preferente; si no, el primero sin fecha de fin
    (P582: una ciudadanía perdida no es el país del autor); si todos tienen fin, el primero."""
    claims = [c for c in entity.get('claims', {}).get(prop, [])
              if c.get('rank') != 'deprecated' and c.get('mainsnak', {}).get('snaktype') == 'value'
              and isinstance(c['mainsnak'].get('datavalue', {}).get('value'), dict)
              and str(c['mainsnak']['datavalue']['value'].get('id', '')).startswith('Q')]
    if not claims:
        return None
    best = ([c for c in claims if c.get('rank') == 'preferred'] or [c for c in claims if 'P582' not in c.get('qualifiers', {})]
            or claims)[0]
    return best['mainsnak']['datavalue']['value']['id']


def place_labels(qids, limpia=None, maximo: int = 80, sin_respuesta: set | None = None) -> dict:
    """Nombre en español de cada lugar (o el multilingüe): {QID: nombre}. Los que no lo tienen se quedan fuera.
    Sirve también para títulos de obras, con su propia `limpia`. En `sin_respuesta` se apuntan los que Wikidata no contestó
    (un error de la API): no es que no tengan nombre, hay que volver a preguntar."""
    limpia = limpia or nombre_de_lugar
    out, qids = {}, sorted(set(qids))
    for i in range(0, len(qids), 50):
        data = get_json(WD, {'action': 'wbgetentities', 'ids': '|'.join(qids[i:i + 50]), 'props': 'labels',
                             'languages': PLACE_LANGS})
        if sin_respuesta is not None and 'entities' not in data:
            sin_respuesta.update(qids[i:i + 50])
        for qid, entity in data.get('entities', {}).items():
            labels = entity.get('labels') or {}
            name = limpia(re.sub(r'\s+', ' ', (labels.get('es') or labels.get('mul') or {}).get('value', '')).strip())
            if 2 <= len(name) <= maximo and not re.fullmatch(r'Q\d+', name):
                out[qid] = name
        time.sleep(PAUSE)
    return out


def fill_places_by_qid(payload: dict, report: dict, *, only=frozenset(), stop=lambda: False) -> int:
    """País (P27, ciudadanía) y lugar de nacimiento (P19) de los autores ya casados con Wikidata, por lotes de 50:
    base del Atlas por autor (P10-16). Solo rellena lo que falta; el informe guarda la versión (LUGAR) para no volver
    a pedir cada noche a los que Wikidata no tiene. Devuelve cuántos autores ganaron algún dato."""
    targets = [a for a in payload['autores'] if a.get('wikidata') and (a['slug'] in only if only else True)
               and (report.get(a['slug']) or {}).get('lugar') != LUGAR]
    if not targets or stop():
        return 0
    found = entities(sorted({a['wikidata'] for a in targets}))
    picks = {a['slug']: (item_claim(found.get(a['wikidata'], {}), 'P27'), item_claim(found.get(a['wikidata'], {}), 'P19'))
             for a in targets if a['wikidata'] in found}
    sin_respuesta = set()
    names = place_labels((q for pair in picks.values() for q in pair if q), sin_respuesta=sin_respuesta) if picks else {}
    filled = 0
    for author in targets:
        if author['slug'] not in picks:
            continue  # sin respuesta para su QID: se reintenta en la próxima pasada
        country, birthplace = picks[author['slug']]
        gained = False
        if country in names and not author.get('pais'):
            author['pais'], author['pais_wikidata'] = names[country], country
            gained = True
        if birthplace in names and not author.get('lugar_nacimiento'):
            author['lugar_nacimiento'] = names[birthplace]
            gained = True
        filled += gained
        entry = report.get(author['slug'])
        if entry and entry.get('qid') == author['wikidata'] and not sin_respuesta & {country, birthplace}:
            entry['lugar'] = LUGAR
    return filled


def premios_de(entity: dict, buscados) -> list[dict]:
    """Premios (P166) de la lista curada, con año (P585), obra premiada (P1686, aún como QID) y nº de referencias."""
    def valor(snaks, clave):
        value = ((snaks or [{}])[0].get('datavalue') or {}).get('value')
        return value.get(clave) if isinstance(value, dict) else None
    filas = []
    for claim in entity.get('claims', {}).get('P166', []):
        premio = valor([claim['mainsnak']], 'id')
        if premio not in buscados or claim.get('rank') == 'deprecated':
            continue
        detalle = claim.get('qualifiers') or {}
        anio = re.match(r'\+(\d{4})-', valor(detalle.get('P585'), 'time') or '')
        filas.append({'premio': premio, 'anio': anio.group(1) if anio else None, 'obra': valor(detalle.get('P1686'), 'id'),
                      'refs': len(claim.get('references') or [])})
    return filas


def fill_awards_by_qid(payload: dict, report: dict, premios: dict, conf: dict, *, today: dt.date, only=frozenset(),
                       stop=lambda: False) -> int:
    """Premios literarios de los autores ya casados con Wikidata, por lotes de 50, en `premios` ({slug: {qid, premios}}).
    El informe apunta con qué lista y qué día se leyó cada autor: se repasa cada PREMIOS_DIAS, porque un premio se gana
    cualquier año, y también si la lista cambia. Devuelve cuántos autores cambiaron."""
    lista = premios_libros.version(conf)

    def leido(slug: str) -> str:
        return (report.get(slug) or {}).get('premios') or ''

    def toca(slug: str) -> bool:
        huella, _, fecha = leido(slug).partition(' ')
        return huella != lista or (today - dt.date.fromisoformat(fecha)).days >= PREMIOS_DIAS
    cambios = 0
    qid_de = {a['slug']: a.get('wikidata') for a in payload['autores']}
    for slug in [s for s, e in premios.items() if e['qid'] != qid_de.get(s)]:  # otra identidad (u homónimo descartado): no son suyos
        del premios[slug]
        (report.get(slug) or {}).pop('premios', None)  # la identidad nueva se lee ya, sin esperar al repaso
        cambios += 1
    targets = [a for a in payload['autores'] if a.get('wikidata') and (a['slug'] in only if only else True)
               and (report.get(a['slug']) or {}).get('qid') == a['wikidata'] and toca(a['slug'])]
    targets.sort(key=lambda a: leido(a['slug']).partition(' ')[2])  # el que lleva más tiempo sin leer, primero
    targets, buscados = targets[:PREMIOS_POR_PASADA], premios_libros.qids(conf)
    for i in range(0, len(targets), 50):
        if stop():  # se mira en cada lote: lo leído hasta aquí queda y lo demás va en la próxima pasada
            break
        cambios += _leer_premios(targets[i:i + 50], report, premios, buscados, f'{lista} {today.isoformat()}')
    return cambios


def _leer_premios(autores: list, report: dict, premios: dict, buscados: dict, huella: str) -> int:
    """Un lote de fill_awards_by_qid: hasta 50 autores, una consulta por ellos y las de los títulos de sus obras."""
    cambios, sin_respuesta = 0, set()
    found = entities(sorted({a['wikidata'] for a in autores}))
    filas = {a['slug']: premios_de(found[a['wikidata']], buscados) for a in autores if a['wikidata'] in found}
    titulos = place_labels({f['obra'] for fs in filas.values() for f in fs if f['obra']}, str, 160, sin_respuesta)
    for author in autores:
        slug = author['slug']
        if slug not in filas or any(f['obra'] in sin_respuesta for f in filas[slug]):
            continue  # Wikidata no contestó por el autor o por una de sus obras: queda lo que había y se reintenta
        nuevo = [{**f, 'obra': titulos.get(f['obra'])} for f in filas[slug]]
        nuevo.sort(key=lambda f: (f['premio'], f['anio'] or '', f['obra'] or ''))
        antes = premios.get(slug)
        if nuevo:
            premios[slug] = {'qid': author['wikidata'], 'premios': nuevo}
        else:
            premios.pop(slug, None)
        cambios += premios.get(slug) != antes
        report[slug]['premios'] = huella
    return cambios


def description(entity: dict) -> str | None:
    """Descripción corta en español de Wikidata («economista indio», «escritora española»): dato verificable para la
    ficha, en vez de la frase genérica sacada de los géneros. Solo español; nada de páginas de desambiguación."""
    text = re.sub(r'\s+', ' ', entity.get('descriptions', {}).get('es', {}).get('value', '')).strip().rstrip('.')
    if not 3 <= len(text) <= 120 or re.search(r'desambiguaci|wikimedia|^\d', text, re.I):
        return None
    return text[0].lower() + text[1:] if text[:2].istitle() and not text.split()[0].isupper() else text


def strip_html(text: str) -> str:
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', text or ''))).strip()


def lead_images(entity: dict):
    """Imágenes principales con licencia libre del artículo de Wikipedia del autor, por orden de idioma. Perezoso: solo
    consulta el siguiente idioma si la imagen anterior no sirvió (escudo, tumba, otra persona; Codex #1753)."""
    sitelinks, seen = entity.get('sitelinks', {}), set()
    for lang in WIKIS:
        title = sitelinks.get(f'{lang}wiki', {}).get('title')
        if not title:
            continue
        data = get_json(f'https://{lang}.wikipedia.org/w/api.php', {'action': 'query', 'titles': title, 'prop': 'pageimages',
                                                                     'piprop': 'name', 'pilicense': 'free'})
        time.sleep(PAUSE)
        pages = data.get('query', {}).get('pages', [])
        name = pages[0].get('pageimage') if pages else None
        if name and name not in seen:
            seen.add(name)
            yield name


def title_keys(titles) -> set[str]:
    """Títulos del catálogo que sirven para reconocer a su autor: sin subtítulo y lo bastante largos para no salir de
    casualidad en un artículo ajeno («Momo» o «El mar» no prueban nada)."""
    keys = {norm(re.split(r'[:(]| [-–—] ', title)[0]) for title in titles}
    keys |= {EDITION_NOISE.sub('', k) for k in keys}
    return {k for k in keys if len(k) >= 12 or (len(k) >= 8 and len(k.split()) >= 2)}


def mentions(lang: str, article: str, keys: set[str]) -> bool:
    data = get_json(f'https://{lang}.wikipedia.org/w/api.php', {'action': 'query', 'titles': article, 'redirects': 1,
                                                                 'prop': 'extracts', 'explaintext': 1})
    time.sleep(PAUSE)
    pages = data.get('query', {}).get('pages', [])
    text = f" {norm(pages[0].get('extract', ''))} " if pages else ''
    return any(f' {key} ' in text for key in keys)


def works(qid: str) -> set[str]:
    """Títulos de las obras que Wikidata atribuye (P50) a esa persona."""
    data = get_json(WD, {'action': 'query', 'list': 'search', 'srsearch': f'haswbstatement:P50={qid}', 'srlimit': 50})
    ids = [hit['title'] for hit in data.get('query', {}).get('search', [])]
    return {name for entity in entities(ids).values() for name in names_of(entity)} if ids else set()


def same_person(entity: dict, titles) -> bool:
    """El nombre no basta para publicar una cara: hace falta que un libro del catálogo aparezca en su Wikipedia o entre
    sus obras en Wikidata. Un homónimo (otra persona, o un autor novel que se llama como uno conocido) no lo cumple."""
    keys = title_keys(titles)
    if not keys:
        return False
    sitelinks = entity.get('sitelinks', {})
    for lang in WIKIS[:2] + tuple(w for w in WIKIS[2:] if f'{w}wiki' in sitelinks)[:2]:
        article = sitelinks.get(f'{lang}wiki', {}).get('title')
        if article and mentions(lang, article, keys):
            return True
    return bool(keys & works(entity['id']))


def catalogo_por_autor(root: Path, today: dt.date) -> dict:
    """{nombre normalizado: {'titulos', 'publicados', 'proximos'}}: los títulos reconocen al autor en su Wikipedia y las
    cifras ordenan la pasada (un libro en borrador o con fecha futura es una novedad próxima)."""
    path, out = root / 'data/reading-catalogue.json', {}
    if catalogue_store.exists(path):
        for book in catalogue_store.load(path).get('libros', []):
            proximo = book.get('estado') != 'publicado' or str(book.get('fecha_publicacion') or '') > today.isoformat()
            for name in book.get('autores') or []:
                fila = out.setdefault(norm(name), {'titulos': [], 'publicados': 0, 'proximos': 0})
                fila['titulos'].append(book.get('titulo', ''))
                fila['proximos' if proximo else 'publicados'] += 1
    return out


def titles_by_author(root: Path) -> dict:
    return {key: fila['titulos'] for key, fila in catalogo_por_autor(root, dt.date.today()).items()}


def prioridad(author: dict, entry: dict | None, catalogo: dict) -> tuple:
    """Orden de la pasada: primero quien tiene novedades próximas, luego quien tiene más libros publicados; a igualdad,
    los autores nuevos, luego los casados a medias y al final las rebúsquedas."""
    fila = catalogo.get(norm(author['nombre'])) or {}
    grupo = 0 if entry is None else 1 if entry.get('qid') else 2
    return (0 if fila.get('proximos') else 1, -fila.get('publicados', 0), grupo)


def photo(entity: dict, slug: str, root: Path) -> dict | None:
    """P18 y, si falta o no vale (licencia, firma, escudo), la imagen principal libre de su Wikipedia."""
    p18 = [v for v in values(entity, 'P18') if isinstance(v, str)][:1]
    sources = (lambda: p18, lambda: (n for n in lead_images(entity) if n not in p18))
    for source in sources:
        for name in source():
            if NOT_PORTRAIT.search(name) or (source is not sources[0] and not names_author(name, entity)):
                continue
            if found := photo_file('File:' + name, slug, root):
                return found
    return None


def names_author(filename: str, entity: dict) -> bool:
    """La imagen principal de un artículo puede ser su tumba, una portada o una librería (sonda del 03/12:
    Kishimoto -> librería de manga, Juan Muñoz -> una revista): solo vale si el fichero nombra el apellido."""
    plain = norm(filename)
    surnames = {norm(label['value']).split()[-1] for label in (entity.get('labels') or {}).values()
                if norm(label.get('value', '')).split()}
    return any(len(s) >= 3 and s in plain for s in surnames)


def store_photo(raw: bytes, slug: str, root: Path) -> dict:
    """La imagen reducida a PHOTO_WIDTH en WebP, guardada en el almacén de portadas: {url, ancho, alto}."""
    from PIL import Image
    image = Image.open(io.BytesIO(raw))
    image = image.convert('RGB')
    if image.width > PHOTO_WIDTH:
        image = image.resize((PHOTO_WIDTH, round(image.height * PHOTO_WIDTH / image.width)), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, 'WEBP', quality=80, method=6)
    content = buffer.getvalue()
    path = cover_store.fresh_name(f'{cover_store.LOGICAL_PREFIX}autor-{slug}.webp', content)
    cover_store.put(root, path, content)
    return {'url': path, 'ancho': image.width, 'alto': image.height}


def photo_file(title: str, slug: str, root: Path) -> dict | None:
    data = get_json(COMMONS, {'action': 'query', 'titles': title, 'prop': 'imageinfo',
                              'iiprop': 'url|extmetadata', 'iiurlwidth': PHOTO_WIDTH})
    time.sleep(PAUSE)
    pages = data.get('query', {}).get('pages', [])
    info = (pages[0].get('imageinfo') or [None])[0] if pages else None
    if not info or not info.get('thumburl'):
        return None
    meta = info.get('extmetadata', {})
    licence = strip_html(meta.get('LicenseShortName', {}).get('value', ''))
    artist = photo_credit_name(strip_html(re.sub(r'<[^>]+>', ' ', meta.get('Artist', {}).get('value', '')))) or 'Autor desconocido'
    if not FREE.match(licence):
        return None
    result = {**store_photo(get_bytes(info['thumburl']), slug, root), 'autor': artist[:120], 'licencia': licence[:60],
              'fuente_url': info.get('descriptionurl') or f'https://commons.wikimedia.org/wiki/{urllib.parse.quote(title)}'}
    licence_url = meta.get('LicenseUrl', {}).get('value', '')
    if licence_url.startswith('http'):
        result['licencia_url'] = 'https://' + licence_url.split('://', 1)[1]
    return result


def soltar_fotos_sin_fichero(payload: dict, report: dict, root: Path) -> int:
    """Quita de la ficha una foto cuyo fichero no está en el repo ni en el almacén y borra la marca de búsqueda hecha,
    para que la pasada la vuelva a pedir. 15/12 (run 49441665706): cinco fotos llegaron a la ficha sin sus bytes (la
    recuperación del punto de guardado fusiona la ficha, no las portadas) y la web enlazaba ficheros inexistentes."""
    if not (root / 'assets/reading-covers').is_dir():
        return 0
    n = 0
    for author in payload['autores']:
        foto = author.get('foto')
        if foto and not cover_store.exists(foto['url'], root):
            del author['foto']
            (report.get(author['slug']) or {}).pop('fotos', None)
            n += 1
    return n


def unfinished(author: dict, entry: dict | None, photos: bool, today: dt.date) -> bool:
    """Qué autores mirar en esta pasada: nuevos, casados a medias, sin foto con una búsqueda de foto anterior, y los
    que Wikidata no conocía hace más de RECHECK_DAYS días (entradas sin fecha cuentan como viejas)."""
    if entry is None:
        return True
    if not entry.get('qid'):
        return (entry.get('busqueda') == 'lote'  # el lote no lo encontró: falta una búsqueda de uno en uno
                or entry.get('fecha', '') < (today - dt.timedelta(days=RECHECK_DAYS)).isoformat())
    return ('ids' not in entry or entry.get('descripcion') != DESCRIPCION
            or (photos and not author.get('foto') and entry.get('fotos') != PHOTO_SEARCH))


def save(payload: dict, report: dict, root: Path) -> None:
    (root / AUTHORS.relative_to(ROOT)).write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='')
    (root / REPORT.relative_to(ROOT)).write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='')


def entidad_para_foto(entity: dict) -> dict:
    """Lo que necesitan same_person() y photo() de una entidad: la fase de fotos no guarda las entidades enteras."""
    return {'id': entity['id'], 'labels': entity.get('labels', {}), 'sitelinks': entity.get('sitelinks', {}),
            'claims': {'P18': entity.get('claims', {}).get('P18', [])}}


def premios_de_autores(payload: dict, report: dict, root: Path, today: dt.date, only, stop, log) -> int:
    """fill_awards_by_qid sobre los ficheros de `root`. Wikidata caída no tumba la pasada: quedan los premios que había y
    los de los lotes ya leídos, que el informe da por hechos y no se volverían a pedir hasta el repaso."""
    path = root / premios_libros.DATOS
    if not (root / premios_libros.LISTA).is_file():
        return 0
    premios, antes = None, None
    try:
        premios = premios_libros.leer(root)
        antes = json.dumps(premios, sort_keys=True)
        fill_awards_by_qid(payload, report, premios, premios_libros.lista(root), today=today, only=only, stop=stop)
    except Exception as exc:
        log(f'Premios: error {type(exc).__name__}: {exc}')
    if premios is None:
        return 0
    previos = json.loads(antes)
    cambios = sum(previos.get(slug) != premios.get(slug) for slug in previos.keys() | premios.keys())
    if cambios:
        path.write_text(json.dumps({'autores': premios}, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8', newline='')
    return cambios


def run(root: Path = ROOT, *, limit: int = 0, only: set[str] | frozenset = frozenset(), photos: bool | None = None,
        stop=lambda: False, stop_lotes=None, today: dt.date | None = None, log=print, new_authors: bool = True) -> dict:
    """Una pasada de enriquecimiento. `stop()` se consulta antes de cada lote y de cada autor (plazo de la carga): lo
    hecho queda guardado y lo que falta se retoma la noche siguiente. `stop_lotes()`, si se da, es el plazo propio de la
    fase 1. Devuelve las cifras de la pasada.

    Fase 1, por lotes de LOTE: candidatos_lote() (una consulta SPARQL) y entities() de 50 en 50 deciden la identidad
    de todos los pendientes con choose(). Fase 2, en orden de prioridad y con el plazo que quede: la búsqueda de uno en
    uno para lo que el lote no decidió (lote caído, o ningún humano con ese nombre exacto) y las fotos de los casados."""
    today = today or dt.date.today()
    payload = json.loads((root / AUTHORS.relative_to(ROOT)).read_text(encoding='utf-8'))
    report_path = root / REPORT.relative_to(ROOT)
    report = json.loads(report_path.read_text(encoding='utf-8')) if report_path.is_file() else {}
    if photos is None:
        photos = cover_store.store_dir() is not None
    stats_sueltas = soltar_fotos_sin_fichero(payload, report, root)
    for author in payload['autores']:  # comillas invisibles y frases pegadas, igual que en las sinopsis de los libros
        if author.get('amazon_biografia'):
            author['amazon_biografia'] = reparar_signos(author['amazon_biografia'])
    homonimos = soltar_homonimos(payload, report, root, today)
    nuevas = altas(payload, root, today) if new_authors and not only else {'altas': 0, 'actualizados': 0}
    pending = [a for a in payload['autores'] if a['nombre'] not in COLLECTIVE
               and (a['slug'] in only if only else unfinished(a, report.get(a['slug']), photos, today))]
    # Con plazo, primero lo que más se ve: novedades próximas y autores con más libros (prioridad()).
    try:
        catalogo = catalogo_por_autor(root, today) if pending else {}
    except Exception as exc:  # sin catálogo legible se busca igual, sin orden ni títulos para las fotos
        catalogo = {}
        log(f'Autores: catálogo ilegible ({type(exc).__name__}: {exc}); sin orden por libros')
    pending.sort(key=lambda a: prioridad(a, report.get(a['slug']), catalogo))
    if limit:
        pending = pending[:limit]
    stats = {**nuevas, 'fotos_sin_fichero': stats_sueltas, 'homonimos': homonimos, 'pendientes': len(pending), 'mirados': 0,
             'casados': 0, 'fotos': 0, 'amazon': 0, 'vida': 0, 'descripciones': 0, 'sin casar': 0, 'lotes': 0, 'por_lote': 0,
             'uno_a_uno': 0}
    gasto_inicial = dict(CONTADOR)

    def gasto() -> dict:
        return {k: CONTADOR[k] - gasto_inicial[k] for k in CONTADOR}
    # Biografías por identidad Wikidata, antes del bucle: con cientos de altas el bucle agota el plazo de la noche y
    # las dejaría sin turno (también las de autores casados en pasadas anteriores, que el bucle ya no mira).
    bios = WikipediaSummaries(budget=10 ** 6)
    intentos_antes = [(k, r.get('biografia')) for k, r in report.items()]
    try:
        stats['biografias'] = 0 if only else fill_bios_by_qid(payload, eswiki_titles, bios, report, today.isoformat(), stop=stop)
    except Exception as exc:  # Wikipedia caída no tumba la pasada: lo casado y las fotos se guardan igual
        stats['biografias'] = 0
        log(f'Biografías: error {type(exc).__name__}: {exc}')
    # País y lugar de nacimiento también antes del bucle, como las biografías: solo después, el plazo de la carga se
    # agotaba en el bucle y nunca llegaban (23/12: 1387 autores casados, 0 con país, 0 con «lugar» en el informe).
    lugares_antes = [(k, r.get('lugar')) for k, r in report.items()]

    def lugares(parar) -> int:
        try:
            return fill_places_by_qid(payload, report, only=only, stop=parar)
        except Exception as exc:  # Wikidata caída no tumba la pasada: lo demás se guarda igual
            log(f'Lugares: error {type(exc).__name__}: {exc}')
            return 0
    premios_antes = [(k, r.get('premios')) for k, r in report.items()]
    stats['premios'] = premios_de_autores(payload, report, root, today, only, stop, log)
    stats['lugares'] = lugares(lambda: False)  # unas decenas de consultas por lotes de 50: sin plazo, como las fotos de Amazon
    titles = {key: fila['titulos'] for key, fila in catalogo.items()}
    vistos: set[str] = set()
    gasto_bucle = dict(CONTADOR)

    def progreso(hechos: int, fase: str) -> None:
        stats['mirados'] = len(vistos)
        stats['sin casar'] = sum(1 for slug in vistos if not (report.get(slug) or {}).get('qid'))
        save(payload, report, root)
        usado = {k: CONTADOR[k] - gasto_bucle[k] for k in CONTADOR}
        por_autor = usado['peticiones'] / max(len(vistos), 1)
        log(f'{fase} {hechos}/{len(pending)} {stats} peticiones {usado["peticiones"]} ({por_autor:.2f}/autor), '
            f'429 {usado["esperas_429"]} ({usado["espera_429_s"]} s de espera)')

    def verificado(previo: dict) -> str | None:
        # Un QID ya verificado entra siempre entre los candidatos y se revalida con datos frescos: una búsqueda vacía o
        # caída no deshace la verificación (06/12: Michel Foucault, Q44272, quedó «sin candidato» en el informe con la
        # ficha aún enlazándolo, y check-wikidata-sameas tumbó la PR de la carga).
        return previo.get('qid') if previo.get('motivo') in VERIFICADO else None

    def casar(author: dict, previo: dict, found: dict, descartados: list, *, lote: bool) -> dict | None:
        """choose() entre los candidatos y los datos que trae la entidad . Devuelve la entidad casada.

        Sin red, salvo para confirmar de uno en uno un nombre de una sola palabra."""
        qid, why = choose(author['nombre'], found)
        conocido = verificado(previo)
        if conocido and 'missing' in found.get(conocido, {}):  # borrado en Wikidata (30/12: Gianni Palitta)
            if author.get('wikidata') == conocido:
                soltar_identidad(author, report, today, 'borrado en Wikidata')
            descartados = sorted({*descartados, conocido})
        elif conocido:
            # Lo verificado no se pierde porque hoy la elección dude: otro homónimo dado de alta («ambiguo») o un oficio
            # cambiado borraban el respaldo del informe y la ficha seguía enlazando el QID (30/12: Andreas Fels, Marco
            # Itri y SAGAR; sameAs en rojo). A un homónimo lo sueltan las pruebas de soltar_homonimos().
            qid, why = conocido, previo['motivo']
        sin_confirmar = bool(qid) and not conocido and falta_confirmar(author['nombre'], found[qid])
        if sin_confirmar and (lote or not same_person(found[qid], titles.get(norm(author['nombre']), []))):
            qid, why = None, 'una palabra sin obra que lo confirme'
        entry = {'qid': qid, 'motivo': why, 'fecha': today.isoformat(), **({'descartados': descartados} if descartados else {})}
        # El lote solo ve nombres exactos: si no halla ningún humano con ese nombre, falta la búsqueda de uno en uno
        # (tildes, mayúsculas o una etiqueta en otro idioma; 3 de 200 casados el 26/12). Con homónimos a la vista
        # («ambiguo», «sin oficio») el lote ya decidió. Se apunta y no se repite cada noche: si una búsqueda de uno en
        # uno anterior tampoco encontró nada, el «no» del lote vale hasta la próxima rebúsqueda.
        ya_buscado = bool(previo) and not previo.get('qid') and bool(previo.get('motivo')) and previo.get('busqueda') != 'lote'
        if lote and (sin_confirmar or why == 'sin candidato') and not ya_buscado:
            entry['busqueda'] = 'lote'
        report[author['slug']] = entry
        if not qid:
            return None
        entity = found[qid]
        stats['casados'] += 1
        ids = identifiers(entity)
        entry['ids'] = sorted(ids)
        for name, link in ids.items():
            author.setdefault('identificadores', {}).setdefault(name, link)
        author.setdefault('wikidata', qid)
        if (desc := description(entity)) and not author.get('wikidata_descripcion'):
            author['wikidata_descripcion'] = desc
            stats['descripciones'] += 1
        entry['descripcion'] = DESCRIPCION
        born, died = life(entity, 'P569'), life(entity, 'P570')
        if born and not author.get('nacimiento'):
            author['nacimiento'] = born
        if died and not author.get('fallecimiento') and (not author.get('nacimiento') or author['nacimiento'][:4] <= died[:4]):
            author['fallecimiento'] = died
        stats['vida'] += bool(born)
        if (amazon := amazon_id(entity)) and not author.get('amazon_autor_id'):
            author['amazon_autor_id'] = amazon
            stats['amazon'] += 1
        return entity

    def poner_foto(author: dict, entity: dict) -> None:
        if (not author.get('foto') and same_person(entity, titles.get(norm(author['nombre']), []))
                and (found_photo := photo(entity, author['slug'], root))):
            author['foto'] = found_photo
            stats['fotos'] += 1
        report[author['slug']]['fotos'] = PHOTO_SEARCH

    def deshacer(author: dict, previo: dict, conocido: str | None, exc: Exception) -> None:
        # Lo verificado se conserva (si no, el informe pierde el QID que la ficha sigue enlazando); lo nuevo se quita
        # para reintentarlo (CodeRabbit, #1863).
        if conocido:
            report[author['slug']] = previo
        elif previo.get('descartados'):
            report[author['slug']] = {'descartados': previo['descartados']}  # sin fecha: se reintenta sin olvidar al ajeno
        else:
            report.pop(author['slug'], None)
        log(f'  {author["slug"]}: error {type(exc).__name__}: {exc}')

    # Fase 1: la identidad de todos, por lotes. Los que esperan su búsqueda de uno en uno no vuelven al lote.
    decididos: set[str] = set()  # identidad decidida por el lote en esta pasada
    para_foto: dict[str, dict] = {}  # casados por el lote que esperan su foto (fase 2)
    por_lote = [a for a in pending if (report.get(a['slug']) or {}).get('busqueda') != 'lote']
    plazo = False
    fallidos = 0  # lotes seguidos sin respuesta
    for inicio in range(0, len(por_lote), LOTE):
        if (stop_lotes or stop)():
            plazo = True
            log(f'Autores: plazo agotado en los lotes tras {inicio}/{len(por_lote)}; el resto, en la próxima pasada')
            break
        lote = por_lote[inicio:inicio + LOTE]
        previos = {a['slug']: report.get(a['slug']) or {} for a in lote}
        try:
            cands = candidatos_lote([a['nombre'] for a in lote])
            stats['lotes'] += 1
            pedir = set()
            for a in lote:
                if a['nombre'] in cands:
                    descartados = previos[a['slug']].get('descartados') or []
                    pedir |= {q for q in cands[a['nombre']] if q not in descartados}
                    pedir |= {q for q in [verificado(previos[a['slug']])] if q}
            found = entities(sorted(pedir)) if pedir else {}
        except Exception as exc:  # el lote no decide: sus autores pasan a la búsqueda de uno en uno
            log(f'Autores: lote {inicio // LOTE + 1} sin respuesta ({type(exc).__name__}: {exc}); esos autores, de uno en uno')
            fallidos += 1
            if fallidos == LOTES_FALLIDOS:  # Wikidata caída o pidiendo parar: no se insiste con los 200 que quedan
                log(f'Autores: {fallidos} lotes seguidos sin respuesta; los demás, en la próxima pasada')
                break
            continue
        fallidos = 0
        for author in lote:
            if author['nombre'] not in cands:
                continue
            previo = previos[author['slug']]
            conocido, descartados = verificado(previo), previo.get('descartados') or []
            ids = [q for q in cands[author['nombre']] if q not in descartados]
            if conocido and conocido not in ids:
                ids.append(conocido)
            decididos.add(author['slug'])
            vistos.add(author['slug'])
            if conocido and conocido not in found:
                log(f"Autores: {author['slug']} sin respuesta de Wikidata para {conocido}; se conserva lo verificado")
                continue
            try:
                entity = casar(author, previo, {q: found[q] for q in ids if q in found}, descartados, lote=True)
            except Exception as exc:  # un autor raro no tumba el lote; se reintenta en la próxima pasada
                deshacer(author, previo, conocido, exc)
                continue
            stats['por_lote'] += 1
            if entity is not None and photos and not author.get('foto'):
                para_foto[author['slug']] = entidad_para_foto(entity)
            elif entity is not None and photos:
                report[author['slug']]['fotos'] = PHOTO_SEARCH
        progreso(len(vistos), 'Lotes')

    # Fase 2, por prioridad: primero las fotos de los casados por el lote (y los autores de un lote caído, por el camino
    # de siempre); después, la búsqueda de uno en uno de los que el lote no encontró.
    hechos = 0
    rescate = [a for a in pending if a['slug'] in decididos and (report.get(a['slug']) or {}).get('busqueda') == 'lote']
    fase2 = [a for a in pending if a['slug'] in para_foto or a['slug'] not in decididos] + rescate
    for author in fase2 if not plazo else ():
        slug = author['slug']
        foto_pendiente = slug in para_foto
        if stop():
            log(f'Autores: plazo agotado tras {hechos} de uno en uno; el resto, en la próxima pasada')
            break
        hechos += 1
        vistos.add(slug)
        previo = report.get(slug) or {}
        conocido = verificado(previo)
        try:
            if foto_pendiente:
                poner_foto(author, para_foto.pop(slug))
                continue
            stats['uno_a_uno'] += 1
            descartados = previo.get('descartados') or []
            ids = [i for i in search(author['nombre']) if i not in descartados]
            if conocido and conocido not in ids:
                ids.append(conocido)
            found = entities(ids)
            if conocido and conocido not in found:
                log(f"Autores: {slug} sin respuesta de Wikidata para {conocido}; se conserva lo verificado")
                continue
            entity = casar(author, previo, found, descartados, lote=False)
            if entity is not None and photos:
                poner_foto(author, entity)
        except Exception as exc:  # un autor raro no tumba la pasada; se reintenta en la siguiente
            if foto_pendiente:
                log(f'  {slug}: foto con error {type(exc).__name__}: {exc}')
            else:
                deshacer(author, previo, conocido, exc)
        finally:  # también tras un `continue`: el punto de control nunca se salta
            if hechos % 25 == 0:
                progreso(hechos, 'Uno a uno y fotos')
    stats['mirados'] = len(vistos)
    stats['sin casar'] = sum(1 for slug in vistos if not (report.get(slug) or {}).get('qid'))
    stats['busqueda_pendiente'] = sum(1 for e in report.values() if not e.get('qid') and e.get('busqueda') == 'lote')
    # Y otra vez después del bucle (si queda plazo): así entran también los casados esta misma noche.
    stats['lugares'] += lugares(stop)
    stats.update(gasto())
    # Los intentos de biografía sin artículo no piden nada a Wikipedia pero sí fechan el informe: también se guardan.
    intentos = (intentos_antes != [(k, r.get('biografia')) for k, r in report.items()]
                or lugares_antes != [(k, r.get('lugar')) for k, r in report.items()]
                or premios_antes != [(k, r.get('premios')) for k, r in report.items()])
    if homonimos or stats['mirados'] or stats['altas'] or stats['actualizados'] or bios.requests or intentos or stats['lugares']:
        save(payload, report, root)
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--limite', type=int, default=0, help='máximo de autores a consultar en esta pasada')
    parser.add_argument('--solo', default='', help='slugs separados por comas')
    parser.add_argument('--sin-fotos', action='store_true')
    parser.add_argument('--subir', action='store_true', help='sube al almacén las fotos nuevas al terminar')
    parser.add_argument('--segundos', type=int, default=0, help='plazo de la pasada (0 = sin plazo)')
    args = parser.parse_args()
    photos = not args.sin_fotos and cover_store.store_dir() is not None
    if not args.sin_fotos and not photos:
        print(f'Aviso: sin {cover_store.STORE_DIR_ENV} no se guardan fotos (solo datos).')
    end = time.monotonic() + args.segundos if args.segundos else None
    stats = run(limit=args.limite, only={s for s in args.solo.split(',') if s}, photos=photos,
                stop=lambda: end is not None and time.monotonic() > end)
    print(stats, flush=True)
    if args.subir and photos:
        print('Fotos subidas al almacén:', cover_store.flush('Fotos de autores (Wikimedia Commons)', ROOT))
    if stats['mirados']:  # una web oficial nueva no se enlaza hasta comprobarla: se comprueba ya, no en la próxima publicación
        print('Enlaces de terceros:', third_party_links.check(ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main())
