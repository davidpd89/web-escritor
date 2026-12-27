#!/usr/bin/env python3
"""Descubre convocatorias que el radar aún no tiene y las deja como candidatas para revisar.

El monitor (radar_source_monitor.py) solo vigila fuentes que ya están en
data/radar-opportunities.json; con él el radar se vacía cuando las convocatorias cierran. Este
descubridor añade la entrada que faltaba, con fuentes abiertas y sin claves:

- Convoca Literaria (convocaliteraria.com/contests-open.json, compilación CC BY 4.0): pistas de
  convocatorias abiertas en castellano con su fecha límite.
- BDNS (Base de Datos Nacional de Subvenciones, API pública de infosubvenciones.es): certámenes
  y premios literarios convocados por administraciones españolas, aunque ningún agregador los
  recoja todavía.

No publica nada: la web exige verificar cada ficha contra sus bases oficiales. Deja la lista de
candidatas (las de fuente oficial, primero) para el mismo issue de revisión que el monitor.
Uso: python scripts/radar_discovery.py [--out .ci/radar-discovery] [--min-days 7]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import radar_bdns  # noqa: E402

AGENT = 'DavidPortoRadarDiscovery/1.0 (+https://davidportodiaz.com)'
CONVOCA_URL = 'https://convocaliteraria.com/contests-open.json'
BDNS_SEARCH = 'https://www.infosubvenciones.es/bdnstrans/api/convocatorias/busqueda'
BDNS_PUBLIC = 'https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/'
BDNS_TERMS = ('certamen literario', 'concurso literario', 'premio literario', 'premio de poesía',
              'premio de novela', 'concurso de relatos', 'microrrelatos', 'creación literaria')
BDNS_WINDOW_DAYS = 150
# Agregadores: sirven para descubrir, no como fuente de una ficha.
AGGREGATORS = ('escritores.org', 'convocaliteraria.com', 'letrasenconcurso.com', 'letrasespanolas.com',
               'concursos-literarios.es', 'concursosliterarios.com', 'mundoarti.com',
               # Redes sociales: anuncian, pero no son las bases.
               'instagram.com', 'facebook.com', 'x.com', 'twitter.com', 'tiktok.com')
# En BDNS también salen subvenciones para ORGANIZAR un certamen: no son convocatorias para escritores.
# «Subvención» a secas no basta para descartar: muchos premios municipales en metálico se tramitan como
# subvención en concurrencia competitiva (GPT r2, 09/12). Se descarta la financiación del certamen, no el premio.
BDNS_NOT_FOR_WRITERS = re.compile(r'nominativ|centros? (?:escolares|educativos|docentes)|para llevar a cabo|en (?:valenci|catal)[aà]|convenio|organizaci[oó]n de|aportaci[oó]n|transferencia|'
                                  r'subvenci[oó]n (?:directa|para (?:la )?(?:celebraci|realizaci|organizaci))', re.I)
# BOE: sumario diario por la API de datos abiertos (sin clave). Secciones III (otras disposiciones) y V-B
# (otros anuncios oficiales), donde salen las convocatorias y sus extractos. Unos días hacia atrás para que
# un fallo del workflow no deje huecos.
BOE_SUMARIO = 'https://www.boe.es/datosabiertos/api/boe/sumario/'
BOE_SECTIONS = ('3', '5B')
BOE_DAYS = 7
BOE_CONVOCA = re.compile(r'convoca', re.I)
BOE_AWARD = re.compile(r'premio|certamen|concurso', re.I)
BOE_NOT_CALL = re.compile(r'se conceden?|se otorgan?|fallo|concesi[oó]n|se resuelve|jurado|correcci[oó]n de errores', re.I)
BDNS_LITERARY = re.compile(r'literari|poes[ií]a|poema|novela|relato|cuento|narrativ|ensayo|microrrelat|escritura|teatro|dramat', re.I)
STOP = {'de', 'del', 'la', 'el', 'los', 'las', 'y', 'en', 'a', 'para', 'por', 'con', 'premio', 'premios',
        'concurso', 'certamen', 'literario', 'literaria', 'internacional', 'nacional', 'edicion', 'convocatoria'}
ROMAN = re.compile(r'^[ivxlcdm]+$')


def norm(text: str) -> str:
    text = unicodedata.normalize('NFKD', str(text or '').lower())
    return ''.join(c for c in text if not unicodedata.combining(c))


def tokens(title: str) -> set[str]:
    words = re.findall(r'[a-z0-9]+', norm(title))
    return {w for w in words if w not in STOP and not w.isdigit() and not ROMAN.match(w) and len(w) > 2}


def host(url: str) -> str:
    netloc = urlsplit(url or '').netloc.lower()
    return netloc[4:] if netloc.startswith('www.') else netloc


def is_aggregator(url: str) -> bool:
    h = host(url)
    return not h or any(h == a or h.endswith('.' + a) for a in AGGREGATORS)


def known_index(data: dict) -> list[tuple]:
    """(tokens, url, fecha límite, id) de lo que el radar ya tiene; la fecha distingue una edición cerrada."""
    out = []
    for item in [*data.get('items', []), *data.get('watchlist', [])]:
        out.append((tokens(item.get('title', '')), (item.get('source_url') or '').rstrip('/'),
                    item.get('deadline') or '', item.get('id') or ''))
    return out


GENRE_FAMILIES = {
    'poesia': {'poesia', 'poemas', 'poema', 'poetico', 'haiku', 'versos'},
    'relato': {'relato', 'relatos', 'cuento', 'cuentos', 'narrativa', 'microrrelato', 'microrrelatos', 'microcuentos'},
    'novela': {'novela', 'novelas'},
    'teatro': {'teatro', 'dramaturgia', 'dramatico', 'teatral'},
    'ensayo': {'ensayo', 'ensayos'},
    'comic': {'comic', 'comics', 'historieta', 'ilustracion'},
    'infantil': {'infantil', 'juvenil'},
}


def genre_set(words: set[str]) -> set[str]:
    return {family for family, members in GENRE_FAMILIES.items() if words & members}


def genres_clash(mine: set[str], theirs: set[str]) -> bool:
    """Las asociaciones que convocan varias modalidades (Cómic y Microrrelatos del mismo Ateneo) dan títulos casi
    iguales: si los dos nombran género y no comparten ninguno, son premios distintos."""
    a, b = genre_set(mine), genre_set(theirs)
    return bool(a and b and not a & b)


def match_known(title: str, urls: list[str], index) -> tuple | None:
    """Mismo premio: misma URL oficial o títulos casi iguales (sin ordinales, años ni palabras vacías)."""
    mine = tokens(title)
    clean = {u.rstrip('/') for u in urls if u}
    for entry in index:
        theirs, url = entry[0], entry[1]
        if url and url in clean:
            return entry
        if mine and theirs and len(mine & theirs) / len(mine | theirs) >= 0.6 and not genres_clash(mine, theirs):
            return entry
    return None


def already_known(title: str, urls: list[str], index) -> bool:
    return match_known(title, urls, index) is not None


def new_edition_of(entry: tuple | None, cand: dict, today: str) -> str:
    """Id de la ficha conocida si la candidata es una edición posterior: la conocida ya cerró y la candidata
    cierra después (o su plazo está en las bases). El título sin ordinales ni años identifica la serie, no la
    edición: sin esto, la convocatoria de cada año se perdía por parecerse a la del anterior."""
    if not entry or len(entry) < 4:
        return ''
    known_deadline = entry[2]
    if not known_deadline or known_deadline >= today:
        return ''
    if cand['deadline'] and cand['deadline'] <= known_deadline:
        return ''
    return entry[3] or 'sin-id'


def tier(cand: dict) -> tuple[str, list[str]]:
    """Nivel de revisión. «lista»: fuente oficial, plazo conocido, gratuidad acreditada y sin requisitos;
    todo lo demás, «revisar», con el motivo. Nada se publica sin verificar las bases: el nivel ordena el trabajo.
    La ausencia de cuota en los datos no es gratuidad («no consta» ≠ «gratis»)."""
    flags = []
    if not cand['official_url']:
        flags.append('solo agregador')
    if not cand['deadline']:
        flags.append('plazo en las bases')
    if cand['fee'] == 'de pago':
        flags.append('cuota de inscripción')
    elif cand['fee'] != 'gratis':
        flags.append('gratuidad sin acreditar')
    if cand['restricted']:
        flags.append('requisitos de residencia/edad')
    if cand.get('vanity'):
        flags.append('posible vanity: ' + '; '.join(cand['vanity']))
    if cand.get('rights'):
        flags.append('cesión de derechos: leer alcance')
    return ('lista' if not flags else 'revisar'), flags


# Convoca escribe algunas fichas en catalán aunque el certamen admita castellano: esas no se copian a una web en español.
CATALAN = re.compile(r"\b(?:premi|premis|amb|publicaci[óo]|i el|i la|els|dels|obres|segon|jurat|fulls|paraules|p[àa]gines|una?s? relats?)\b|[lL]·l|\bd'", re.I)
UNIDADES = ('páginas', 'palabras', 'versos', 'caracteres')
CAMPO_MAX = 220


def _corto(texto) -> str:
    """Texto de Convoca listo para la ficha: en español, sin saltos y cortado entre palabras."""
    texto = ' '.join(str(texto or '').split()).strip(' .;,')
    if not texto or CATALAN.search(texto):
        return ''
    if len(texto) > CAMPO_MAX:
        texto = texto[:CAMPO_MAX].rsplit(' ', 1)[0].rstrip(' ,;:.(') + '…'
    return texto[:1].upper() + texto[1:]


def _miles(n) -> str:
    return f'{n:,}'.replace(',', '.') if n >= 10000 or n % 1000 == 0 and n >= 1000 else f'{n}'


def extension(length: dict) -> str:
    """«Entre 5 y 15 páginas», «Hasta 4.000 caracteres»; '' si Convoca no da la medida."""
    lo, hi, unidad = length.get('min'), length.get('max'), length.get('unit')
    if unidad not in UNIDADES or not (lo or hi):
        return ''
    if lo and hi:
        return f'{_miles(lo)} {unidad}' if lo == hi else f'Entre {_miles(lo)} y {_miles(hi)} {unidad}'
    return f'Hasta {_miles(hi)} {unidad}' if hi else f'Desde {_miles(lo)} {unidad}'


def datos_convoca(item: dict) -> dict:
    """Premio, quién puede participar y cómo se envía, tal como los da Convoca (CC BY 4.0). Lo que no consta, no sale."""
    elig = item.get('eligibility') or {}
    quien = _corto(elig.get('open_to'))
    if elig.get('no_restrictions') and quien.lower() == 'sin restricciones':
        quien = 'Cualquier persona, sin límite de edad, residencia ni nacionalidad'
    quien = re.sub(r'^Mayores (\d+)', r'Mayores de \1', re.sub(r'^Menores (\d+)', r'Menores de \1', quien))
    envio = item.get('submission') or {}
    como = [extension(item.get('length') or {})]
    if envio.get('by_email') is not None:
        como.append('se envía por correo electrónico' if envio['by_email'] else 'no se envía por correo electrónico')
    if envio.get('anonymous'):
        como.append('con seudónimo o plica')
    if elig.get('unpublished_work'):
        como.append('obra inédita')
    como = '; '.join(x for x in como if x)
    out = {'prize': _corto(item.get('prize_text')), 'eligibility': quien, 'submission_mode': como[:1].upper() + como[1:]}
    return {k: v for k, v in out.items() if v}


def from_convoca(payload: dict, today: date, min_days: int) -> list[dict]:
    out = []
    for item in payload.get('contests', []):
        if 'es' not in (item.get('language_codes') or []) or item.get('status') != 'open':
            continue
        eligibility = item.get('eligibility') or {}
        if eligibility.get('by_nomination'):
            continue  # premios por propuesta de terceros: no se puede participar
        try:
            deadline = date.fromisoformat(item.get('deadline') or '')
        except ValueError:
            continue
        if deadline < today + timedelta(days=min_days):
            continue
        official = [u for u in [*(s.get('url') for s in item.get('sources') or [] if isinstance(s, dict)),
                                (item.get('official_record') or {}).get('url'), item.get('source_url'),
                                (item.get('bases_reading') or {}).get('document_url')] if u and not is_aggregator(u)]
        fee = item.get('fee') or {}
        out.append({
            'origin': 'convoca', 'external_id': f"convoca:{item.get('id')}", 'title': item.get('title', ''),
            'organizer': item.get('entity') or '', 'country': item.get('country') or '', 'deadline': deadline.isoformat(),
            'official_url': official[0] if official else '', 'discovery_url': item.get('convoca_url') or item.get('source_url') or '',
            'fee': 'gratis' if fee.get('free') else ('de pago' if fee.get('amount_eur') else 'no consta'),
            'genres': item.get('genre') or [], **datos_convoca(item), 'restricted': bool(eligibility.get('residence') or eligibility.get('nationality')
                                                                   or eligibility.get('age_max')),
        })
    return out


def from_bdns(rows: list[dict], today: date) -> list[dict]:
    out, seen = [], set()
    for row in rows:
        text = row.get('descripcion') or ''
        number = str(row.get('numeroConvocatoria') or '')
        if not number or number in seen or BDNS_NOT_FOR_WRITERS.search(text) or not BDNS_LITERARY.search(text):
            continue
        try:
            received = date.fromisoformat(row.get('fechaRecepcion') or '')
        except ValueError:
            continue
        if received < today - timedelta(days=BDNS_WINDOW_DAYS):
            continue
        seen.add(number)
        out.append({
            'origin': 'bdns', 'external_id': f'bdns:{number}', 'title': ' '.join(text.split())[:200],
            'organizer': row.get('nivel3') or row.get('nivel2') or '', 'country': 'España', 'deadline': '',
            'official_url': BDNS_PUBLIC + number, 'discovery_url': BDNS_PUBLIC + number, 'fee': 'no consta',
            'genres': [], 'restricted': False, 'registered': received.isoformat(),
        })
    return out


BDNS_DETAIL = 'https://www.infosubvenciones.es/bdnstrans/api/convocatorias?vpd=GE&numConv='
BDNS_DOCUMENT = 'https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento='
# Señales internas para ordenar la revisión, nunca para publicar ni descartar solas (roadmap GPT r2, P1).
FEE_PAID = re.compile(r'(?<!sin )(?<!ninguna )(?<!no hay )(?<!exento de )(?:cuota|derechos?|tasa)s? de (?:inscripci|participaci)[oó]n(?! gratuit)|'
                      r'abon(?:ar|o de) (?:una cantidad|la cantidad|\d)|\d+(?:[.,]\d+)? ?(?:€|euros) (?:en concepto|por (?:obra|participa|inscrip))', re.I)
FEE_FREE = re.compile(r'(?:participaci[oó]n|inscripci[oó]n) (?:ser[aá] |es )?(?:totalmente )?gratuit|sin (?:coste|cuota) de (?:inscripci|participaci)', re.I)
RESTRICTED = re.compile(r'empadronad|residentes? en|nacid[oa]s? en|natural(?:es)? de|vecin[oa]s? de|'
                        r'alumn[oa]s? (?:de|matriculad)|menores de \d|mayores de \d|entre (?:los )?\d+ y \d+ años|hasta (?:los )?\d+ años', re.I)
VANITY = re.compile(r'compr(?:a|ar|ometerse a comprar) (?:de )?(?:\w+ )?ejemplares|adquirir (?:\w+ )?ejemplares|coedici[oó]n|'
                    r'aportaci[oó]n (?:econ[oó]mica )?del autor|cesi[oó]n (?:en )?exclusiva|cesi[oó]n (?:de (?:los )?derechos )?(?:a perpetuidad|perpetua|por tiempo indefinido)|'
                    r'todos los derechos de explotaci[oó]n', re.I)
# Cesión de derechos de ganadoras o finalistas: no es vanity, pero obliga a leer el alcance (caso Lenteja de
# Tierra de Campos 2026: bases gratuitas con condiciones amplias de derechos en la cuarta página).
RIGHTS = re.compile(r'ced(?:er|en|erán|erá) (?:\w+ ){0,4}derechos|cesi[oó]n de (?:los )?derechos|'
                    r'derechos (?:de|sobre) (?:\w+ ){0,3}(?:reproducci[oó]n|explotaci[oó]n|edici[oó]n|publicaci[oó]n)|'
                    r'(?:pasar[aá]n|quedar[aá]n) (?:a ser )?(?:en )?(?:propiedad|poder) de|'
                    r'se reserva el derecho (?:de|a) (?:publicar|editar|reproducir|difundir)', re.I)


def text_signals(text: str) -> dict:
    """Cuota, gratuidad explícita, requisitos y posibles cláusulas de vanity en el texto de unas bases."""
    plain = ' '.join(re.sub(r'<[^>]+>', ' ', text or '').split())
    return {'fee': 'de pago' if FEE_PAID.search(plain) else ('gratis' if FEE_FREE.search(plain) else ''),
            'restricted': bool(RESTRICTED.search(plain)),
            'vanity': sorted({m.group(0).lower() for m in VANITY.finditer(plain)}),
            'rights': bool(RIGHTS.search(plain))}


def enrich_bdns(cands: list[dict], get, today: date, min_days: int) -> list[dict]:
    """Ficha de cada convocatoria BDNS: plazo real, bases y señales del anuncio. La búsqueda no trae plazo, así
    que antes todo salía «plazo en las bases». Una ficha que falla deja la candidata como estaba."""
    out = []
    for cand in cands:
        number = cand['external_id'].split(':', 1)[1]
        try:
            detail = get(BDNS_DETAIL + number) or {}
        except Exception:  # noqa: BLE001 - una ficha caída no tumba la fuente
            out.append(cand)
            continue
        if 'direct' in str(detail.get('tipoConvocatoria') or '').lower():
            continue  # concesión directa: no hay concurso al que presentarse
        end = radar_bdns.fecha_fin(detail)
        completo = ' '.join(str(detail.get('descripcion') or cand['title']).split())
        if BDNS_NOT_FOR_WRITERS.search(completo):
            continue
        cand['title'] = radar_bdns.titulo(completo)[:200] or cand['title']  # la búsqueda corta el texto; la ficha, no
        cand['organizer'] = radar_bdns.sin_gritos(cand['organizer'])
        if end:
            try:
                if date.fromisoformat(end) < today + timedelta(days=min_days):
                    continue
                cand['deadline'] = end
            except ValueError:
                pass
        docs = radar_bdns.bases(detail)
        if docs:
            cand['bases_url'] = BDNS_DOCUMENT + str(docs[0])
        text = ' '.join(str(a.get('texto') or '') for a in detail.get('anuncios') or [] if isinstance(a, dict))
        signals = text_signals(text)
        if signals['fee']:
            cand['fee'] = signals['fee']
        cand['restricted'] = cand['restricted'] or signals['restricted']
        if signals['vanity']:
            cand['vanity'] = signals['vanity']
        if signals['rights']:
            cand['rights'] = True
        out.append(cand)
    return out


def _boe_items(node):
    """Todas las disposiciones de un sumario del BOE: la API anida departamento/epígrafe/item como lista
    o como objeto suelto según haya una o varias."""
    if isinstance(node, list):
        for child in node:
            yield from _boe_items(child)
    elif isinstance(node, dict):
        if node.get('identificador') and node.get('titulo'):
            yield node
            return
        for value in node.values():
            if isinstance(value, (dict, list)):
                yield from _boe_items(value)


def from_boe(summaries: list[tuple[str, dict]], today: date) -> list[dict]:
    """Convocatorias de premios literarios en los sumarios del BOE: título con «convoca», premio/certamen y un
    término literario; fuera concesiones, fallos y correcciones. El BOE no da la fecha límite: va en las bases."""
    out, seen = [], set()
    for day, payload in summaries:
        diario = ((payload or {}).get('data') or {}).get('sumario', {}).get('diario') or []
        for issue in diario if isinstance(diario, list) else [diario]:
            sections = issue.get('seccion') or []
            for section in sections if isinstance(sections, list) else [sections]:
                if str(section.get('codigo')) not in BOE_SECTIONS:
                    continue
                for item in _boe_items(section.get('departamento')):
                    title = ' '.join(str(item['titulo']).split())
                    ident = str(item['identificador'])
                    if ident in seen or not (BOE_CONVOCA.search(title) and BOE_AWARD.search(title)
                                             and BDNS_LITERARY.search(title)):
                        continue
                    if BOE_NOT_CALL.search(title) or BDNS_NOT_FOR_WRITERS.search(title):
                        continue
                    seen.add(ident)
                    url = item.get('url_html') or f'https://www.boe.es/diario_boe/txt.php?id={ident}'
                    out.append({
                        'origin': 'boe', 'external_id': f'boe:{ident}', 'title': title[:200], 'organizer': '',
                        'country': 'España', 'deadline': '', 'official_url': url, 'discovery_url': url,
                        'fee': 'no consta', 'genres': [], 'restricted': False, 'registered': day,
                    })
    return out


def fetch_boe(get, today: date, days: int = BOE_DAYS) -> list[tuple[str, dict]]:
    """Sumarios de los últimos días; un día sin boletín (domingo) o caído no corta los demás."""
    out = []
    for back in range(days):
        day = (today - timedelta(days=back)).isoformat()
        try:
            out.append((day, get(BOE_SUMARIO + day.replace('-', ''))))
        except Exception:  # noqa: BLE001 - 404 en días sin BOE
            continue
    return out


def get_json(url: str, opener=urlopen):
    with opener(Request(url, headers={'User-Agent': AGENT, 'Accept': 'application/json'}), timeout=30) as response:
        return json.loads(response.read(8_000_000).decode('utf-8'))


def fetch_bdns(get) -> list[dict]:
    rows = []
    for term in BDNS_TERMS:
        query = urlencode({'descripcion': term, 'page': 0, 'pageSize': 50, 'order': 'numeroConvocatoria',
                           'direccion': 'desc', 'vpd': 'GE'})
        rows.extend((get(BDNS_SEARCH + '?' + query) or {}).get('content') or [])
    return rows


def discover(data: dict, get, today: date, *, min_days: int = 7) -> dict:
    """Candidatas nuevas por fuente; una fuente caída queda en `errors` y no tumba a las demás."""
    index = known_index(data)
    found, errors = [], {}
    for name, load in (('convoca', lambda: from_convoca(get(CONVOCA_URL), today, min_days)),
                       ('bdns', lambda: enrich_bdns(from_bdns(fetch_bdns(get), today), get, today, min_days)),
                       ('boe', lambda: from_boe(fetch_boe(get, today), today))):
        try:
            found.extend(load())
        except Exception as exc:  # noqa: BLE001 - cada fuente es independiente
            errors[name] = type(exc).__name__
    fresh, seen = [], []
    for cand in found:
        urls = [cand['official_url'], cand['discovery_url']]
        entry = match_known(cand['title'], urls, index)
        edition_of = new_edition_of(entry, cand, today.isoformat())
        if (entry and not edition_of) or already_known(cand['title'], urls, seen):
            continue
        seen.append((tokens(cand['title']), cand['official_url'].rstrip('/')))
        if edition_of:
            cand['new_edition_of'] = edition_of
        cand['tier'], cand['flags'] = tier(cand)
        fresh.append(cand)
    fresh.sort(key=lambda c: (c['tier'] != 'lista', not c['official_url'], c['restricted'],
                              c['deadline'] or '9999', c['title']))
    return {'today': today.isoformat(), 'candidates': fresh, 'errors': errors,
            'counts': {o: sum(1 for c in fresh if c['origin'] == o) for o in ('convoca', 'bdns', 'boe')}}


def markdown(report: dict, limit: int = 40) -> str:
    cands = report['candidates']
    lines = [f"# Radar de concursos: convocatorias nuevas para revisar ({report['today']})", '',
             f"{len(cands)} candidatas que el radar no tiene (Convoca {report['counts'].get('convoca', 0)}, "
             f"BDNS {report['counts'].get('bdns', 0)}, BOE {report['counts'].get('boe', 0)}; "
             f"{sum(1 for c in cands if c.get('tier') == 'lista')} listas para alta). "
             'Antes de publicar, verificar las bases oficiales.', '']
    if report['errors']:
        lines += ['Fuentes que fallaron: ' + ', '.join(f'{k} ({v})' for k, v in sorted(report['errors'].items())), '']
    for c in cands[:limit]:
        bits = [c['organizer'], c['country'], f"cierra {c['deadline']}" if c['deadline'] else 'plazo en las bases', f"cuota {c['fee']}"]
        if c['restricted']:
            bits.append('con requisitos de residencia/edad')
        link = c['official_url'] or c['discovery_url']
        mark = 'fuente oficial' if c['official_url'] else 'solo agregador'
        level = '[lista]' if c.get('tier') == 'lista' else '[revisar: ' + ', '.join(c.get('flags') or ['sin señales']) + ']'
        edition = f" — nueva edición de `{c['new_edition_of']}`" if c.get('new_edition_of') else ''
        edition += f" — bases: {c['bases_url']}" if c.get('bases_url') else ''
        lines.append(f"- {level} **{c['title']}** — {' · '.join(b for b in bits if b)} — {mark}: {link}{edition}")
    if len(cands) > limit:
        lines.append(f"- … y {len(cands) - limit} más en el artefacto `radar-discovery` (candidates.json).")
    if not cands:
        lines.append('Ninguna convocatoria nueva.')
    lines += ['', 'Pistas de Convoca (convocaliteraria.com), compilación CC BY 4.0; BDNS, datos públicos del Ministerio de Hacienda; '
              'BOE, Agencia Estatal Boletín Oficial del Estado (datos abiertos, reutilización autorizada citando la fuente).']
    return '\n'.join(lines) + '\n'


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / '.ci/radar-discovery')
    parser.add_argument('--min-days', type=int, default=7)
    args = parser.parse_args()
    data = json.loads((ROOT / 'data/radar-opportunities.json').read_text(encoding='utf-8'))
    report = discover(data, get_json, date.today(), min_days=args.min_days)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'candidates.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    (args.out / 'report.md').write_text(markdown(report), encoding='utf-8')
    print(markdown(report, limit=15))
    return 0


if __name__ == '__main__':
    sys.exit(main())
