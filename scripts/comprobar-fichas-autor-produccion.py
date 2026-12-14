#!/usr/bin/env python3
"""Comprueba en producción (UA de navegador) que la ficha de un autor lista todos sus libros del catálogo y que
cada libro enlaza de vuelta a la ficha.

  python scripts/comprobar-fichas-autor-produccion.py [--autores 10] [--muestra 6] [--base https://davidportodiaz.com]
                                                      [--nombres "Jane Austen,George Orwell"] [--json RUTA]

Toma los autores con más libros y ficha del catálogo local. Un libro «listado» es el que aparece como enlace
`/recomendaciones/libros/<slug>/` en la ficha, o dentro de una «otra edición» agrupada (su ISBN en la página).
Producción puede ir por detrás del catálogo local (la carga publica de noche): lo que falte se cuenta aparte
como `no_publicado_aun` si la página del libro responde 404.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
from author_names import is_collective  # noqa: E402

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/131.0.0.0 Safari/537.36')


def fetch(url, tries=3):
    for i in range(tries):
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html'})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get('Retry-After') or 5))
                continue
            return e.code, ''
        except OSError:
            time.sleep(2)
    return 0, ''


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--autores', type=int, default=10)
    ap.add_argument('--muestra', type=int, default=6)
    ap.add_argument('--base', default='https://davidportodiaz.com')
    ap.add_argument('--nombres')
    ap.add_argument('--json')
    args = ap.parse_args(argv)
    books = [b for b in store.load(ROOT / 'data/reading-catalogue.json')['libros'] if b.get('estado') == 'publicado']
    cards = {a['nombre']: a['slug'] for a in
             json.loads((ROOT / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']}
    by_author = collections.defaultdict(list)
    for b in books:
        for n in b['autores']:
            by_author[n].append(b)
    if args.nombres:
        chosen = [n.strip() for n in args.nombres.split(',')]
    else:
        ranked = sorted((n for n in by_author if n in cards and not is_collective(n)), key=lambda n: -len(by_author[n]))
        # los autores de libros con muchos coautores o sellos con ficha no son el caso: mejor personas conocidas
        chosen = [n for n in ranked if 'Ediciones' not in n and n not in {'Disney', 'Great Minds'}][:args.autores]
    report = []
    for name in chosen:
        slug = cards[name]
        expected = by_author[name]
        status, html = fetch(f'{args.base}/recomendaciones/autores/{slug}/')
        listed = [b for b in expected if b['isbn13'] in html or f'/recomendaciones/libros/{b["slug"]}' in html]
        missing = [b for b in expected if b not in listed]
        unpublished = []
        for b in missing:
            code, _ = fetch(f'{args.base}/recomendaciones/libros/{b["slug"]}/')
            if code == 404:
                unpublished.append(b['isbn13'])
        step = max(1, len(listed) // args.muestra)
        sample = listed[::step][:args.muestra]
        no_backlink = []
        for b in sample:
            code, page = fetch(f'{args.base}/recomendaciones/libros/{b["slug"]}/')
            if code != 200 or f'/recomendaciones/autores/{slug}/' not in page:
                no_backlink.append([b['isbn13'], code])
        report.append({'autor': name, 'slug': slug, 'http': status, 'libros_catalogo': len(expected),
                       'listados': len(listed), 'faltan': len(missing) - len(unpublished),
                       'no_publicado_aun': len(unpublished), 'faltan_isbn': [b['isbn13'] for b in missing
                                                                            if b['isbn13'] not in unpublished][:8],
                       'muestra_enlace_de_vuelta': len(sample), 'sin_enlace_de_vuelta': no_backlink})
        print(json.dumps(report[-1], ensure_ascii=False))
    bad = [r for r in report if r['http'] != 200 or r['faltan'] or r['sin_enlace_de_vuelta']]
    print(f'{len(report)} autores comprobados; con problemas: {len(bad)}')
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
