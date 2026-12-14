"""Muestra real contra Amazon: ¿qué formatos tiene un libro que la web no enseña, y por qué se perdieron?

Uso:
  python scripts/muestra_formatos_amazon.py antes <n> [semilla] [salida.json]
      Elige n libros publicados sin ebook o sin audiolibro, pregunta a Amazon (getVariations = verdad, búsqueda de
      Kindle/audio/solo título = lo que hacía la carga) y clasifica cada formato que Amazon vende y la web no tiene.
  python scripts/muestra_formatos_amazon.py fixture <antes.json> <salida.json> [isbn13 extra ...]
      Guarda para cada libro con formato perdido (y los ISBN extra, p. ej. el caso de control) la respuesta de getVariations
      recortada y los formatos verificados: es tests/fixtures/formatos_amazon_verificados.json.
  python scripts/muestra_formatos_amazon.py despues <antes.json> [salida.json]
      Pasa los MISMOS libros por la carga actual (refresh_offers con el proveedor real, sobre copias) y cuenta cuántos
      formatos perdidos quedan. Los libros se leen de data/ (la carga de hoy), no se escribe nada en el catálogo.
Credenciales: entorno o .env.local. Sin topes propios: solo el 429 de Amazon (CreatorsPrices ya espera el Retry-After).
"""
import copy
import json
import os
import random
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_amazon_market as m  # noqa: E402
import reading_catalogue_store as store  # noqa: E402
from sondeo_amazon_formatos import env_local  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DIGITAL = {'ebook', 'audiolibro'}
TAG = 'davidporto-21'
FORMATOS = ('ebook', 'audiolibro', 'tapa-dura', 'tapa-blanda')


def formats_of(book):
    return {o['formato'] for o in book.get('formatos_compra', [])}


def provider():
    env_local()
    return m.CreatorsPrices(os.environ['AMAZON_CREATORS_CLIENT_ID'], os.environ['AMAZON_CREATORS_CLIENT_SECRET'], TAG)


def items_of(payload):
    container = next((v for f in m.RESULT_FIELDS if isinstance(v := (payload or {}).get(f), dict)), {})
    return [i for i in container.get('items', []) if isinstance(i, dict)]


def why_dropped(book, item):
    """Primer motivo por el que select_offers descarta un resultado digital (mismo recorrido que select_offers)."""
    info = item.get('itemInfo') or {}
    title_ok, author_ok = m.edition_matches(info, book, False)
    if not title_ok and not m.digital_title_matches(((info.get('title') or {}).get('displayValue')) or '', book['titulo']):
        return 'titulo_distinto'
    if not author_ok and not m.loose_author_match(info, book):
        return 'autor_distinto'
    if not m.in_spanish(info):
        return 'no_espanol'
    listings = (item.get('offersV2') or {}).get('listings') or []
    if not listings:
        return 'sin_precio'
    return 'oferta_no_valida'


def safe(call, *args):
    try:
        return call(*args)
    except m.NotFound:
        return {}
    except RuntimeError as exc:
        return {'_error': str(exc)}


def measure_book(api, book, now):
    asin = m.page_asin(book)
    have = formats_of(book)
    variations = safe(api.variations, asin) if asin and len(asin) == 10 else {}
    search = safe(api.discover, book)
    audio = safe(api.discover_audio, book)
    title_only = safe(api.discover_title, book) if not items_of(search) else {}
    truth = {o['formato']: o for o in m.variation_offers(book, variations, TAG, now)}
    old_way = {o['formato'] for payload in (search, audio) for o in m.select_offers(book, payload, TAG, now)}
    lost = {}
    reason = m.discovery_reason(book, now)
    for fmt, offer in truth.items():
        if fmt in have:
            continue
        asin_found = m.asin_from_url(offer['url'])
        if fmt in old_way:
            if not book.get('formatos_amazon_buscados'):
                cause = 'nunca_buscado'
            elif reason == 'metodo':
                cause = 'buscado_con_metodo_antiguo_pendiente_de_repetir'
            elif reason:
                cause = 'pendiente_' + reason
            else:
                cause = 'buscado_hallable_y_no_guardado'
            detail = ''
        else:
            pool = {i.get('asin'): i for payload in (search, audio) for i in items_of(payload)}
            if asin_found in pool:
                cause, detail = 'descartado_por_select_offers', why_dropped(book, pool[asin_found])
            elif not items_of(search) and fmt == 'ebook':
                found_title_only = asin_found in {i.get('asin') for i in items_of(title_only)}
                cause = 'busqueda_kindle_vacia_con_autor' + ('_y_solo_titulo_si_lo_halla' if found_title_only else '_tampoco_solo_titulo')
                detail = m.search_title(book) != (book.get('titulo') or '') and 'titulo_con_suciedad' or ''
            else:
                cause, detail = 'fuera_de_los_10_resultados', ''
        lost[fmt] = {'asin': asin_found, 'causa': cause, 'detalle': detail, 'precio_centimos': offer['precio_centimos']}
    return {'id': book['id'], 'isbn13': book.get('isbn13'), 'titulo': book['titulo'], 'autores': book.get('autores'),
            'asin_base': asin, 'tiene': sorted(have), 'amazon_vende': sorted(truth), 'perdidos': lost,
            'pagina_leida': bool(book.get('formatos_pagina_buscados')),
            'variaciones': [{'asin': i.get('asin'), 'binding': (((i.get('itemInfo') or {}).get('classifications') or {}).get('binding') or {}).get('displayValue')}
                            for i in items_of(variations)],
            'error': variations.get('_error') or search.get('_error')}


def summary(rows):
    lost = [(fmt, v) for r in rows for fmt, v in r['perdidos'].items()]
    return {'libros': len(rows),
            'libros_con_formato_perdido': sum(1 for r in rows if r['perdidos']),
            'formatos_perdidos': len(lost),
            'por_formato': dict(Counter(f for f, _ in lost)),
            'por_causa': dict(Counter(v['causa'] + (':' + v['detalle'] if v['detalle'] else '') for _, v in lost)),
            'errores': sum(1 for r in rows if r.get('error'))}


def pool_of(catalogue):
    return [b for b in catalogue['libros'] if b.get('estado') == 'publicado' and m.isbn13(b.get('isbn13'))
            and not DIGITAL <= formats_of(b)]


def antes(n, seed, out):
    catalogue = store.load(ROOT / 'data/reading-catalogue.json')
    random.seed(seed)
    pool = pool_of(catalogue)
    sample = random.sample(pool, min(n, len(pool)))
    api, now = provider(), datetime.now(timezone.utc)
    rows = []
    for k, book in enumerate(sample, 1):
        rows.append(measure_book(api, book, now))
        if k % 25 == 0:
            print(f'{k}/{len(sample)}', file=sys.stderr)
    result = {'fecha': now.date().isoformat(), 'semilla': seed, 'pool': len(pool), 'resumen': summary(rows), 'libros': rows}
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(result['resumen'], ensure_ascii=False, indent=1))


KEEP_INFO = ('title', 'byLineInfo', 'classifications', 'contentInfo', 'externalIds')


def trim(item):
    info = item.get('itemInfo') or {}
    listings = [{k: l.get(k) for k in ('condition', 'availability', 'price', 'type', 'dealDetails') if k in l}
                for l in (item.get('offersV2') or {}).get('listings') or []]
    return {'asin': item.get('asin'), 'itemInfo': {k: info[k] for k in KEEP_INFO if k in info}, 'offersV2': {'listings': listings}}


def fixture(antes_path, out, extra):
    before = json.loads(antes_path.read_text(encoding='utf-8'))
    catalogue = store.load(ROOT / 'data/reading-catalogue.json')
    by_isbn = {b.get('isbn13'): b for b in catalogue['libros'] if b.get('estado') == 'publicado'}
    wanted = [r['isbn13'] for r in before['libros'] if r['perdidos']] + list(extra)
    api, now = provider(), datetime.now(timezone.utc)
    cases = []
    for isbn in dict.fromkeys(wanted):
        book = by_isbn.get(isbn)
        if not book:
            continue
        payload = safe(api.variations, m.page_asin(book))
        truth = {o['formato']: m.asin_from_url(o['url']) for o in m.variation_offers(book, payload, TAG, now)}
        keep = ('id', 'estado', 'isbn13', 'titulo', 'autores', 'editorial', 'formato_edicion', 'fecha_publicacion', 'formatos_compra',
                'formatos_amazon_buscados')
        cases.append({'libro': {k: book[k] for k in keep if k in book},
                      'verificados': {f: a for f, a in truth.items() if f not in formats_of(book)},
                      'variaciones': {'variationsResult': {'items': [trim(i) for i in items_of(payload)]}}})
    out.write_text(json.dumps({'fecha': now.date().isoformat(), 'casos': cases}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(len(cases), 'casos;', sum(len(c['verificados']) for c in cases), 'formatos verificados que faltan')


def despues(antes_path, out):
    before = json.loads(antes_path.read_text(encoding='utf-8'))
    ids = [r['id'] for r in before['libros']]
    catalogue = store.load(ROOT / 'data/reading-catalogue.json')
    by_id = {b['id']: b for b in catalogue['libros']}
    books = [copy.deepcopy(by_id[i]) for i in ids if i in by_id]
    # Antes del día del cambio de método la carga aún no repite la búsqueda: se simula la primera noche con el método nuevo.
    now = max(datetime.now(timezone.utc), datetime.combine(m.DISCOVERY_METHOD_DAY, datetime.min.time(), timezone.utc).replace(hour=3))
    api = provider()
    market, stats = m.refresh_offers({'libros': books}, {}, api, TAG, now, sweep_days=1)
    truth = {r['id']: r for r in before['libros']}
    left, recovered = [], 0
    for book in books:
        row = truth[book['id']]
        got = formats_of(book)
        for fmt in row['perdidos']:
            if fmt in got:
                recovered += 1
            else:
                left.append({'id': book['id'], 'titulo': book['titulo'], 'formato': fmt, 'asin': row['perdidos'][fmt]['asin'],
                             'causa_antes': row['perdidos'][fmt]['causa']})
    total = sum(len(r['perdidos']) for r in before['libros'])
    result = {'fecha': now.date().isoformat(), 'formatos_perdidos_antes': total, 'recuperados': recovered,
              'siguen_perdidos': len(left), 'peticiones': stats['requests'], 'fallos': stats['failures'][:10],
              'estado': stats.get('status'), 'quedan': left}
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'quedan'}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'antes':
        antes(int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 1,
              Path(sys.argv[4] if len(sys.argv) > 4 else 'muestra-antes.json'))
    elif mode == 'fixture':
        fixture(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:])
    elif mode == 'despues':
        despues(Path(sys.argv[2]), Path(sys.argv[3] if len(sys.argv) > 3 else 'muestra-despues.json'))
    else:
        sys.exit(__doc__)
