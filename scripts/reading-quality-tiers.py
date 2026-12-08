"""Puerta de calidad A/B/C de las fichas de libros, solo informe (SEO P0, plan revisado con GPT el 08/12/2026).

No cambia ninguna página: clasifica y cuenta. El noindex de las C llegará después, en pilotos de ≤3 % separados
28 días, y nunca para una ficha protegida (con clics o impresiones en GSC, nueva, o sin datos de GSC).

- A (preferente): núcleo bibliográfico, páginas, ≥2 bloques propios con ≥1 específico y clasificación temática.
- B (bibliográfica): núcleo y ≥1 bloque propio o una sinopsis con su fuente.
- C (insuficiente): el resto. Portada, PVP o sinopsis no son requisito de indexación por sí solos.

Un bloque es específico si se apoya en algo más que título, autores y categorías (páginas, formato, edición,
afines del catálogo…): son los que ayudan a decidir y no se trasladan intactos a cientos de libros.

Uso: python scripts/reading-quality-tiers.py [--json salida.json]
"""
import argparse
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERIC_EVIDENCE = {'titulo', 'autores', 'categorias'}
CORE_FIELDS = ('titulo', 'editorial', 'idioma', 'formato_edicion', 'fuente_bibliografica_url')


def load_builder():
    spec = importlib.util.spec_from_file_location('reading_catalogue_tiers', ROOT / 'scripts/build-reading-catalogue.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    return builder


def core_valid(book, valid_isbn):
    return bool(book.get('autores')) and all(book.get(k) for k in CORE_FIELDS) and valid_isbn(book.get('isbn13', ''))


def specific(block):
    return bool(set(block.get('evidencias') or ()) - GENERIC_EVIDENCE)


def tier(book, blocks, has_categories, valid_isbn):
    """'A', 'B' o 'C' con sus motivos, para que el informe diga qué le falta a cada ficha."""
    if not core_valid(book, valid_isbn):
        return 'C', ['núcleo bibliográfico incompleto']
    falta = []
    if not book.get('numero_paginas'):
        falta.append('sin páginas')
    if len(blocks) < 2:
        falta.append('menos de 2 bloques propios')
    if not any(specific(b) for b in blocks):
        falta.append('ningún bloque específico')
    if not has_categories:
        falta.append('sin clasificación')
    if not falta:
        return 'A', []
    if blocks or (book.get('sinopsis_completa') and book.get('sinopsis_fuente_url')):
        return 'B', falta
    return 'C', falta + ['sin texto propio ni sinopsis con fuente']


def classify(data, own_texts, builder):
    builder.index_categories(data)
    out = {}
    for book in builder.published_books(data):
        blocks = (own_texts.get(book['id']) or {}).get('bloques') or []
        out[book['id']] = tier(book, blocks, bool(builder.categories(data, book)), builder.valid_isbn)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--json', type=Path, help='escribir id → {nivel, falta}')
    args = ap.parse_args(argv)
    builder = load_builder()
    sys.path.insert(0, str(ROOT / 'scripts'))
    import reading_catalogue_store as store
    data = store.load(ROOT / 'data/reading-catalogue.json')
    result = classify(data, builder.load_own_texts(ROOT), builder)
    niveles = Counter(t for t, _ in result.values())
    total = len(result) or 1
    print(f'Fichas publicadas: {len(result)}')
    for t in 'ABC':
        print(f'  {t}: {niveles[t]} ({100 * niveles[t] / total:.1f} %)')
    print('Motivos más frecuentes en C:')
    for motivo, n in Counter(m for t, f in result.values() if t == 'C' for m in f).most_common(5):
        print(f'  {n} {motivo}')
    print('Solo informe: ninguna ficha cambia de indexación (sin datos de GSC, toda C cuenta como protegida).')
    if args.json:
        args.json.write_text(json.dumps({k: {'nivel': t, 'falta': f} for k, (t, f) in sorted(result.items())},
                                        ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
