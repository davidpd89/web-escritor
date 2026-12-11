"""Muestra real contra Amazon: ¿qué formatos digitales tiene un libro que la web no enseña?

Uso: python scripts/muestra_formatos_amazon.py <n> [semilla] [salida.json]
Elige n libros publicados sin ebook (o sin audiolibro) y repite la búsqueda de discover() con select_offers,
anotando por qué se descarta cada resultado digital. Credenciales: entorno o .env.local.
"""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_amazon_market as m  # noqa: E402
import reading_catalogue_store as store  # noqa: E402
from sondeo_amazon_formatos import env_local  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DIGITAL = {'ebook', 'audiolibro'}


def digital_items(payload):
    container = next((v for f in ('searchResult', 'itemsResult', 'itemResults')
                      if isinstance(v := payload.get(f), dict)), {})
    for item in container.get('items', []):
        binding = ((item.get('itemInfo', {}).get('classifications') or {}).get('binding') or {}).get('displayValue', '')
        if m.BINDINGS.get(m.key(binding)) in DIGITAL or 'kindle' in binding.lower() or 'audio' in binding.lower():
            yield item, binding


def why_dropped(book, item, now, tag):
    """Mismo recorrido que select_offers, devolviendo el primer motivo de descarte del resultado digital."""
    info = item.get('itemInfo') or {}
    title_ok, author_ok = m.edition_matches(info, book, False)
    if not title_ok:
        return 'titulo_distinto'
    if not author_ok:
        return 'autor_distinto'
    if not m.in_spanish(info):
        return 'no_espanol'
    listings = (item.get('offersV2') or {}).get('listings') or []
    if not listings:
        return 'sin_listings'
    reasons = []
    for l in listings:
        if (l.get('condition') or {}).get('value') != 'New':
            reasons.append('no_nuevo')
        elif l.get('type'):
            reasons.append('type=' + str(l.get('type')))
        elif (l.get('dealDetails') or {}).get('accessType') not in (None, 'ALL'):
            reasons.append('acceso=' + str(l['dealDetails'].get('accessType')))
        elif m.money_cents(((l.get('price') or {}).get('money'))) is None:
            reasons.append('precio_invalido')
        elif not m.PRICE_MIN_CENTS <= m.money_cents((l.get('price') or {}).get('money')) <= m.PRICE_MAX_CENTS:
            reasons.append('precio_fuera_rango')
        else:
            reasons.append('disponibilidad=' + str((l.get('availability') or {}).get('type')))
    return '|'.join(sorted(set(reasons)))


def main():
    env_local()
    import os
    n = int(sys.argv[1])
    random.seed(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    catalogue = store.load(ROOT / 'data/reading-catalogue.json')
    pool = [b for b in catalogue['libros'] if b.get('estado') == 'publicado' and b.get('formatos_amazon_buscados')
            and not ({'ebook'} <= {o['formato'] for o in b.get('formatos_compra', [])})]
    sample = random.sample(pool, min(n, len(pool)))
    tag = 'davidporto-21'
    provider = m.CreatorsPrices(os.environ['AMAZON_CREATORS_CLIENT_ID'], os.environ['AMAZON_CREATORS_CLIENT_SECRET'], tag)
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    rows = []
    for book in sample:
        try:
            payload = provider.discover(book)
        except RuntimeError as exc:
            rows.append({'id': book['id'], 'error': str(exc)})
            continue
        found = m.select_offers(book, payload, tag, now)
        digital = []
        for item, binding in digital_items(payload):
            digital.append({'asin': item.get('asin'), 'binding': binding,
                            'titulo': (item['itemInfo'].get('title') or {}).get('displayValue'),
                            'motivo': why_dropped(book, item, now, tag)})
        rows.append({'id': book['id'], 'titulo': book['titulo'], 'fecha_publicacion': book.get('fecha_publicacion'),
                     'buscado': book.get('formatos_amazon_buscados'), 'formatos': sorted(o['formato'] for o in book.get('formatos_compra', [])),
                     'select_offers': [o['formato'] for o in found], 'digital_en_respuesta': digital,
                     'n_items': len(((payload.get('searchResult') or {}).get('items')) or [])})
    text = json.dumps(rows, ensure_ascii=False, indent=1)
    if out:
        out.write_text(text, encoding='utf-8')
    else:
        print(text)


if __name__ == '__main__':
    main()
