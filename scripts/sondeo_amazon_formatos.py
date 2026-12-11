"""Sondeo manual: respuesta cruda de Creators para un libro (sin credenciales en pantalla).

Uso: python scripts/sondeo_amazon_formatos.py <isbn13> [titulo autor]
Lee AMAZON_CREATORS_CLIENT_ID/SECRET del entorno o de ../../.env.local si existe.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_amazon_market as m  # noqa: E402


def env_local():
    for base in [Path.cwd(), *Path.cwd().parents]:
        candidate = base / '.env.local'
        if candidate.exists():
            for line in candidate.read_text(encoding='utf-8').splitlines():
                if '=' in line and not line.startswith('#'):
                    k, v = line.split('=', 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"\''))
            return


def resumen(payload):
    out = []
    container = next((v for f in ('searchResult', 'itemsResult', 'itemResults')
                      if isinstance(v := payload.get(f), dict)), {})
    for item in container.get('items', []):
        info = item.get('itemInfo', {})
        out.append({
            'asin': item.get('asin'),
            'titulo': (info.get('title') or {}).get('displayValue'),
            'binding': ((info.get('classifications') or {}).get('binding') or {}).get('displayValue'),
            'ean': ((info.get('externalIds') or {}).get('eans') or {}).get('displayValues'),
            'idioma': [l.get('displayValue') for l in ((info.get('contentInfo') or {}).get('languages') or {}).get('displayValues', [])],
            'listings': [{'cond': (l.get('condition') or {}).get('value'), 'type': l.get('type'),
                          'avail': (l.get('availability') or {}).get('type'),
                          'precio': ((l.get('price') or {}).get('money') or {}).get('amount'),
                          'deal': l.get('dealDetails')}
                         for l in (item.get('offersV2') or {}).get('listings', [])],
        })
    return out


if __name__ == '__main__':
    env_local()
    isbn = sys.argv[1]
    provider = m.CreatorsPrices(os.environ['AMAZON_CREATORS_CLIENT_ID'], os.environ['AMAZON_CREATORS_CLIENT_SECRET'], 'davidporto-21')
    book = {'isbn13': isbn, 'titulo': sys.argv[2] if len(sys.argv) > 2 else '', 'autores': [sys.argv[3] if len(sys.argv) > 3 else ''],
            'formatos_compra': []}
    print('== por ISBN')
    print(json.dumps(resumen(provider(book)), ensure_ascii=False, indent=1))
    if len(sys.argv) > 3:
        print('== discover KindleStore')
        print(json.dumps(resumen(provider.discover(book)), ensure_ascii=False, indent=1))
        book['formatos_compra'] = [{'formato': 'ebook'}]
        print('== discover All')
        print(json.dumps(resumen(provider.discover(book)), ensure_ascii=False, indent=1))
