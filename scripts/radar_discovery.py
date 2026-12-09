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
BDNS_NOT_FOR_WRITERS = re.compile(r'subvenci|nominativ|convenio|organizaci[oó]n de|aportaci[oó]n|transferencia', re.I)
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


def known_index(data: dict) -> list[tuple[set[str], str]]:
    out = []
    for item in [*data.get('items', []), *data.get('watchlist', [])]:
        out.append((tokens(item.get('title', '')), (item.get('source_url') or '').rstrip('/')))
    return out


def already_known(title: str, urls: list[str], index) -> bool:
    """Mismo premio: misma URL oficial o títulos casi iguales (sin ordinales, años ni palabras vacías)."""
    mine = tokens(title)
    clean = {u.rstrip('/') for u in urls if u}
    for theirs, url in index:
        if url and url in clean:
            return True
        if mine and theirs and len(mine & theirs) / len(mine | theirs) >= 0.6:
            return True
    return False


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
            'genres': item.get('genre') or [], 'restricted': bool(eligibility.get('residence') or eligibility.get('nationality')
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
                       ('bdns', lambda: from_bdns(fetch_bdns(get), today))):
        try:
            found.extend(load())
        except Exception as exc:  # noqa: BLE001 - cada fuente es independiente
            errors[name] = type(exc).__name__
    fresh, seen = [], []
    for cand in found:
        urls = [cand['official_url'], cand['discovery_url']]
        if already_known(cand['title'], urls, index) or already_known(cand['title'], urls, seen):
            continue
        seen.append((tokens(cand['title']), cand['official_url'].rstrip('/')))
        fresh.append(cand)
    fresh.sort(key=lambda c: (not c['official_url'], c['restricted'], c['deadline'] or '9999', c['title']))
    return {'today': today.isoformat(), 'candidates': fresh, 'errors': errors,
            'counts': {o: sum(1 for c in fresh if c['origin'] == o) for o in ('convoca', 'bdns')}}


def markdown(report: dict, limit: int = 40) -> str:
    cands = report['candidates']
    lines = [f"# Radar de concursos: convocatorias nuevas para revisar ({report['today']})", '',
             f"{len(cands)} candidatas que el radar no tiene (Convoca {report['counts']['convoca']}, BDNS {report['counts']['bdns']}). "
             'Antes de publicar, verificar las bases oficiales.', '']
    if report['errors']:
        lines += ['Fuentes que fallaron: ' + ', '.join(f'{k} ({v})' for k, v in sorted(report['errors'].items())), '']
    for c in cands[:limit]:
        bits = [c['organizer'], c['country'], f"cierra {c['deadline']}" if c['deadline'] else 'plazo en las bases', f"cuota {c['fee']}"]
        if c['restricted']:
            bits.append('con requisitos de residencia/edad')
        link = c['official_url'] or c['discovery_url']
        mark = 'fuente oficial' if c['official_url'] else 'solo agregador'
        lines.append(f"- **{c['title']}** — {' · '.join(b for b in bits if b)} — {mark}: {link}")
    if len(cands) > limit:
        lines.append(f"- … y {len(cands) - limit} más en el artefacto `radar-discovery` (candidates.json).")
    if not cands:
        lines.append('Ninguna convocatoria nueva.')
    lines += ['', 'Pistas de Convoca (convocaliteraria.com), compilación CC BY 4.0; BDNS, datos públicos del Ministerio de Hacienda.']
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
