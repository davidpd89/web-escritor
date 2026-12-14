#!/usr/bin/env python3
"""Mide el estado de las fichas de autor y de la agrupación por autor sobre los datos reales.

  python scripts/medir-fichas-autor.py [--json RUTA]

Cifras (solo libros `publicado`):
- libros con algún autor sin ficha enlazada (por nombre exacto) y cuántos enlazaría la clave canónica;
- autores con >= 3 libros sin ficha (y cuántos están ya en `pendientes-creacion.json`);
- el mismo autor escrito de varias formas (clave `author_names.author_key`) entre firmas de libros y fichas;
- libros de la misma obra y autor que no se agrupan (clave de obra de `author_names.work_key`);
- fichas o libros con autor «Varios»/vacío.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import reading_catalogue_store as store  # noqa: E402
from author_names import (author_key, is_collective, work_key)  # noqa: E402


def medir(books, authors, pending_names=()):
    published = [b for b in books if b.get('estado') == 'publicado']
    exact = {a['nombre'] for a in authors}
    by_key = collections.defaultdict(set)
    for a in authors:
        by_key[author_key(a['nombre'])].add(a['nombre'])

    sin_ficha_exacta, sin_ficha_clave, vacios, colectivos = 0, 0, 0, 0
    firmas = collections.Counter()
    for b in published:
        names = b.get('autores') or []
        if not names:
            vacios += 1
        if any(is_collective(n) for n in names):
            colectivos += 1
        miss = [n for n in names if n not in exact and not is_collective(n)]
        if miss:
            sin_ficha_exacta += 1
            if any(len(by_key.get(author_key(n), ())) != 1 for n in miss):
                sin_ficha_clave += 1
        for n in names:
            firmas[n] += 1

    # autores con >= 3 libros y sin ficha (ni exacta ni por clave)
    pend = {author_key(n) for n in pending_names}
    sin_ficha = {n: c for n, c in firmas.items()
                 if c >= 3 and n not in exact and not is_collective(n) and not by_key.get(author_key(n))}
    # una misma persona con varias firmas
    grupos = collections.defaultdict(set)
    for n in list(firmas) + [a['nombre'] for a in authors]:
        if not is_collective(n):
            grupos[author_key(n)].add(n)
    variantes = {k: sorted(v) for k, v in grupos.items() if len(v) > 1}
    fichas_dobles = {k: sorted(v) for k, v in by_key.items() if len(v) > 1}

    # obras duplicadas: mismo autor principal y misma obra, ediciones sin agrupar
    obras = collections.defaultdict(list)
    for b in published:
        names = b.get('autores') or []
        if names:
            obras[(author_key(names[0]), work_key(b['titulo']))].append(b)
    duplicadas = {k: v for k, v in obras.items() if len(v) > 1}
    return {
        'libros_publicados': len(published),
        'fichas_autor': len(authors),
        'libros_con_autor_sin_ficha_exacta': sin_ficha_exacta,
        'libros_sin_ficha_ni_por_clave': sin_ficha_clave,
        'libros_sin_autor': vacios,
        'libros_con_autor_colectivo': colectivos,
        'autores_3_libros_sin_ficha': len(sin_ficha),
        'autores_3_libros_sin_ficha_en_pendientes': sum(1 for n in sin_ficha if author_key(n) in pend),
        'personas_con_varias_firmas': len(variantes),
        'fichas_con_misma_clave': len(fichas_dobles),
        'obras_con_varias_ediciones': len(duplicadas),
        'ediciones_en_obras_repetidas': sum(len(v) for v in duplicadas.values()),
        'fichas_colectivas': sum(1 for a in authors if is_collective(a['nombre'])),
        'ejemplos': {
            'sin_ficha': sorted(sin_ficha.items(), key=lambda t: -t[1])[:15],
            'variantes': list(variantes.values())[:15],
            'fichas_dobles': list(fichas_dobles.values())[:15],
        },
    }


def pending_names(root=ROOT):
    path = root / '.local/catalogo/pendientes-creacion.json'
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding='utf-8'))
    out = []
    for item in data.get('autores', []) if isinstance(data, dict) else []:
        out.append(item['nombre'] if isinstance(item, dict) else item)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--json')
    ap.add_argument('--root', default=str(ROOT))
    args = ap.parse_args(argv)
    root = Path(args.root)
    books = store.load(root / 'data/reading-catalogue.json')['libros']
    authors = json.loads((root / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']
    result = medir(books, authors, pending_names(root))
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json:
        Path(args.json).write_text(text + '\n', encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
