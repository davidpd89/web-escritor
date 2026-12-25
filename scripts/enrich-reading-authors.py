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
Wikidata no conocía hace `RECHECK_DAYS` días se completan solos.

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
import reading_author_links as third_party_links  # noqa: E402
from author_names import nombre_de_lugar, photo_credit_name  # noqa: E402
import reading_cover_store as cover_store  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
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
                          r'statue|estatua|monument|placa|plaque|\.svg$|\.pdf$|\.djvu$)', re.I)


def norm(text: str) -> str:
    text = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


def fetch(url: str, timeout: int, read):
    """Una petición en serie con reintentos: ante red caída o 429 espera lo que pida el servidor (Retry-After) o un
    plazo creciente. Es el único freno: sin él, una pasada sin pausa fija acabaría en errores por autor.
    Un 4xx distinto de 408/429 es permanente y sale sin reintentar; un Retry-After mayor que MAX_RETRY_AFTER no se
    adelanta: el error sube y el autor queda para la próxima pasada (CodeRabbit, #1863)."""
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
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
_NACIDO = re.compile(rf'\bnaci(?:ó|d[oa])\b[^.;()0-9]{{0,60}}(?:\d{{1,2}} de \w+ de )?{_ANIO}\b')
_NACIDO_ENTRE_PARENTESIS = re.compile(rf'\((?:[^()0-9]{{2,40}}, {_ANIO}|{_ANIO}\s*[-–]\s*\d{{4}})\)')
_NO_CONFUNDIR = re.compile(r'(?:no debe|sin) confundir(?:se|lo|la)? con ([^.;]{3,240})', re.I)
MARGEN_NACIMIENTO = 10  # años: por debajo suele ser la misma persona con la fecha mal en una de las dos fuentes


def _raices(text: str) -> set[str]:
    return {w[:6] for w in re.findall(r'[a-z]{6,}', norm(text or ''))}


def es_homonimo(author: dict, text: str) -> bool:
    """La ficha propia (escrita leyendo sus libros) habla de otra persona que el elemento de Wikidata enlazado.

    24/12: el nombre y el oficio de escribir no bastaban. 40 de 1.456 fichas contaban la vida de otro: Marcos Vázquez
    (Fitness Revolucionario) era un informático uruguayo; Carlos Simón, médico y teólogo, un árbitro brasileño; Julia
    Cameron, una fotógrafa de 1815; varias, con su foto. Dos señales: el año de nacimiento no cuadra ni de lejos, o el
    texto avisa «no debe confundirse con…» y describe justo a la persona enlazada."""
    if not author.get('wikidata') or not text:
        return False
    enlazado = (author.get('nacimiento') or '')[:4]
    found = _NACIDO.search(text) or _NACIDO_ENTRE_PARENTESIS.search(text[:200])
    if found and enlazado.isdigit() and abs(int(next(g for g in found.groups() if g)) - int(enlazado)) > MARGEN_NACIMIENTO:
        return True
    aviso = _NO_CONFUNDIR.search(text)
    if not aviso:
        return False
    otro = norm(aviso[1])
    propios = set(norm(author['nombre']).split())
    mismo_nombre = propios <= set(re.findall(r'\w+', otro)) or 'mismo nombre' in otro or 'homonim' in otro
    rasgos = _raices(f"{author.get('wikidata_descripcion') or ''} {author.get('biografia_breve') or ''}") - _raices(author['nombre'])
    return mismo_nombre and bool((enlazado and enlazado in otro) or rasgos & _raices(aviso[1]))


def soltar_identidad(author: dict, report: dict, today: dt.date) -> None:
    """Quita de la ficha lo que vino de un Q-id ajeno y lo deja descartado: ninguna pasada posterior lo vuelve a elegir."""
    entry = report.get(author['slug']) or {}
    descartados = sorted({*entry.get('descartados', ()), author['wikidata']})
    for key in DE_WIKIDATA:
        author.pop(key, None)
    if urllib.parse.urlparse((author.get('foto') or {}).get('fuente_url') or '').hostname == 'commons.wikimedia.org':
        author.pop('foto')
    if (urllib.parse.urlparse(author.get('biografia_fuente_url') or '').hostname or '').endswith('wikipedia.org'):
        for key in ('biografia_breve', 'biografia_fecha_revision', 'biografia_fuente_nombre', 'biografia_fuente_url'):
            author.pop(key, None)
    report[author['slug']] = {'qid': None, 'motivo': 'homónimo', 'fecha': today.isoformat(), 'descartados': descartados}


def soltar_homonimos(payload: dict, report: dict, root: Path, today: dt.date) -> int:
    sueltos = 0
    for author in payload['autores']:
        path = root / 'data/reading-author-texts' / f"{author['slug']}.json"
        if author.get('tipo') != 'bibliografico' or not author.get('wikidata') or not path.is_file():
            continue
        own = json.loads(path.read_text(encoding='utf-8'))
        if es_homonimo(author, f"{own.get('intro') or ''} {own.get('biografia') or ''}"):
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


def life(entity: dict, prop: str) -> str | None:
    for v in values(entity, prop):
        if not isinstance(v, dict) or not str(v.get('time', '')).startswith('+'):
            continue  # fechas antes de Cristo o sin valor
        stamp, precision = v['time'][1:], v.get('precision', 0)
        year = stamp[:4]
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


def place_labels(qids) -> dict:
    """Nombre en español de cada lugar (o el multilingüe): {QID: nombre}. Los que no lo tienen se quedan fuera."""
    out, qids = {}, sorted(set(qids))
    for i in range(0, len(qids), 50):
        data = get_json(WD, {'action': 'wbgetentities', 'ids': '|'.join(qids[i:i + 50]), 'props': 'labels',
                             'languages': PLACE_LANGS})
        for qid, entity in data.get('entities', {}).items():
            labels = entity.get('labels') or {}
            name = nombre_de_lugar(re.sub(r'\s+', ' ', (labels.get('es') or labels.get('mul') or {}).get('value', '')).strip())
            if 2 <= len(name) <= 80 and not re.fullmatch(r'Q\d+', name):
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
    names = place_labels(q for pair in picks.values() for q in pair if q) if picks else {}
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
        if entry and entry.get('qid') == author['wikidata']:
            entry['lugar'] = LUGAR
    return filled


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


def titles_by_author(root: Path) -> dict:
    path, out = root / 'data/reading-catalogue.json', {}
    if catalogue_store.exists(path):
        for book in catalogue_store.load(path).get('libros', []):
            for name in book.get('autores') or []:
                out.setdefault(norm(name), []).append(book.get('titulo', ''))
    return out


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
        return entry.get('fecha', '') < (today - dt.timedelta(days=RECHECK_DAYS)).isoformat()
    return ('ids' not in entry or entry.get('descripcion') != DESCRIPCION
            or (photos and not author.get('foto') and entry.get('fotos') != PHOTO_SEARCH))


def save(payload: dict, report: dict, root: Path) -> None:
    (root / AUTHORS.relative_to(ROOT)).write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='')
    (root / REPORT.relative_to(ROOT)).write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='')


def run(root: Path = ROOT, *, limit: int = 0, only: set[str] | frozenset = frozenset(), photos: bool | None = None,
        stop=lambda: False, today: dt.date | None = None, log=print, new_authors: bool = True) -> dict:
    """Una pasada de enriquecimiento. `stop()` se consulta antes de cada autor (plazo de la carga): lo hecho queda
    guardado y lo que falta se retoma la noche siguiente. Devuelve las cifras de la pasada."""
    today = today or dt.date.today()
    payload = json.loads((root / AUTHORS.relative_to(ROOT)).read_text(encoding='utf-8'))
    report_path = root / REPORT.relative_to(ROOT)
    report = json.loads(report_path.read_text(encoding='utf-8')) if report_path.is_file() else {}
    if photos is None:
        photos = cover_store.store_dir() is not None
    stats_sueltas = soltar_fotos_sin_fichero(payload, report, root)
    homonimos = soltar_homonimos(payload, report, root, today)
    nuevas = altas(payload, root, today) if new_authors and not only else {'altas': 0, 'actualizados': 0}
    pending = [a for a in payload['autores'] if a['nombre'] not in COLLECTIVE
               and (a['slug'] in only if only else unfinished(a, report.get(a['slug']), photos, today))]
    # Con plazo, primero lo que más se ve: autores nuevos, luego fotos pendientes y al final las rebúsquedas.
    pending.sort(key=lambda a: 0 if a['slug'] not in report else 1 if report[a['slug']].get('qid') else 2)
    if limit:
        pending = pending[:limit]
    titles = titles_by_author(root) if photos else {}
    stats = {**nuevas, 'fotos_sin_fichero': stats_sueltas, 'homonimos': homonimos, 'pendientes': len(pending), 'mirados': 0, 'casados': 0, 'fotos': 0, 'amazon': 0, 'vida': 0, 'descripciones': 0, 'sin casar': 0}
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
    stats['lugares'] = lugares(lambda: False)  # unas decenas de consultas por lotes de 50: sin plazo, como las fotos de Amazon
    for n, author in enumerate(pending, 1):
        if stop():
            log(f'Autores: plazo agotado tras {n - 1}/{len(pending)}; el resto, en la próxima pasada')
            break
        stats['mirados'] += 1
        previo, conocido = {}, None
        try:
            # Un QID ya verificado entra siempre entre los candidatos y se revalida con datos frescos: una búsqueda
            # vacía o caída no deshace la verificación (06/12: Michel Foucault, Q44272, quedó «sin candidato» en el
            # informe con la ficha aún enlazándolo, y check-wikidata-sameas tumbó la PR de la carga).
            previo = report.get(author['slug']) or {}
            conocido = previo.get('qid') if previo.get('motivo') in VERIFICADO else None
            descartados = previo.get('descartados') or []
            ids = [i for i in search(author['nombre']) if i not in descartados]
            if conocido and conocido not in ids:
                ids.append(conocido)
            found = entities(ids)
            if conocido and conocido not in found:
                log(f"Autores: {author['slug']} sin respuesta de Wikidata para {conocido}; se conserva lo verificado")
                continue
            qid, why = choose(author['nombre'], found)
            report[author['slug']] = {'qid': qid, 'motivo': why, 'fecha': today.isoformat(),
                                      **({'descartados': descartados} if descartados else {})}
            if not qid:
                stats['sin casar'] += 1
                continue
            entity = found[qid]
            stats['casados'] += 1
            ids = identifiers(entity)
            report[author['slug']]['ids'] = sorted(ids)
            for name, link in ids.items():
                author.setdefault('identificadores', {}).setdefault(name, link)
            author.setdefault('wikidata', qid)
            if (desc := description(entity)) and not author.get('wikidata_descripcion'):
                author['wikidata_descripcion'] = desc
                stats['descripciones'] += 1
            report[author['slug']]['descripcion'] = DESCRIPCION
            born, died = life(entity, 'P569'), life(entity, 'P570')
            if born and not author.get('nacimiento'):
                author['nacimiento'] = born
            if died and not author.get('fallecimiento') and (not author.get('nacimiento') or author['nacimiento'][:4] <= died[:4]):
                author['fallecimiento'] = died
            stats['vida'] += bool(born)
            if (amazon := amazon_id(entity)) and not author.get('amazon_autor_id'):
                author['amazon_autor_id'] = amazon
                stats['amazon'] += 1
            if (photos and not author.get('foto') and same_person(entity, titles.get(norm(author['nombre']), []))
                    and (found_photo := photo(entity, author['slug'], root))):
                author['foto'] = found_photo
                stats['fotos'] += 1
            if photos:
                report[author['slug']]['fotos'] = PHOTO_SEARCH
        except Exception as exc:  # un autor raro no tumba la pasada; se reintenta en la siguiente
            # Lo verificado se conserva (si no, el informe pierde el QID que la ficha sigue enlazando); lo nuevo se
            # quita para reintentarlo (CodeRabbit, #1863).
            if conocido:
                report[author['slug']] = previo
            elif previo.get('descartados'):
                report[author['slug']] = {'descartados': previo['descartados']}  # sin fecha: se reintenta sin olvidar al ajeno
            else:
                report.pop(author['slug'], None)
            log(f'  {author["slug"]}: error {type(exc).__name__}: {exc}')
        finally:  # también tras el `continue` de un autor sin casar: el punto de control nunca se salta
            if n % 25 == 0:
                save(payload, report, root)
                log(f'{n}/{len(pending)} {stats}')
    # Y otra vez después del bucle (si queda plazo): así entran también los casados esta misma noche.
    stats['lugares'] += lugares(stop)
    # Los intentos de biografía sin artículo no piden nada a Wikipedia pero sí fechan el informe: también se guardan.
    intentos = (intentos_antes != [(k, r.get('biografia')) for k, r in report.items()]
                or lugares_antes != [(k, r.get('lugar')) for k, r in report.items()])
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
