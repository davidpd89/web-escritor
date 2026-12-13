#!/usr/bin/env python3
"""Mide los relacionados finales (carrusel) sin generar el HTML: entrantes por libro, huerfanos y calidad de los enlaces nuevos.

python scripts/medir-relacionados.py [--json nombre.json (se guarda en .ci/)] [--muestra 30]

Usa el mismo codigo que el build (related_reciprocal). Solo lectura. Los enlaces nuevos son los de la lista final que no
estaban en la base (_related_base).
"""
import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402

spec = importlib.util.spec_from_file_location('build_reading', ROOT / 'scripts/build-reading-catalogue.py')
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


def entrantes(listas, ids):
    n = dict.fromkeys(ids, 0)
    for picks in listas:
        for c in picks:
            n[c['id']] += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json')
    ap.add_argument('--muestra', type=int, default=30)
    a = ap.parse_args()
    data = store.load(ROOT / 'data/reading-catalogue.json')
    b.index_categories(data)
    pool = b.related_pool(data)
    final = b.related_reciprocal(data, pool)
    ids = [x['id'] for x in pool['books']]
    by_id = {x['id']: x for x in pool['books']}
    antes = entrantes(pool['base'].values(), ids)
    desp = entrantes((p for p, _ in final.values()), ids)
    nuevos = [(h, c) for h, (picks, _) in final.items() for c in [p['id'] for p in picks] if c not in {q['id'] for q in pool['base'][h]}]
    serie = getattr(b, 'series_key', None)
    ajeno = [(h, c) for h, c in nuevos if not set(by_id[h]['autores']) & set(by_id[c]['autores'])]
    cruce = sum(1 for h, c in ajeno if pool['publics'][h] != pool['publics'][c] and ('infantil' in (pool['publics'][h], pool['publics'][c]) or (pool['publics'][h] and pool['publics'][c])))
    misma_serie = sum(1 for h, c in nuevos if serie and serie(by_id[h]) and serie(by_id[h]) == serie(by_id[c]))
    comp = [len(pool['cats'][h] & pool['cats'][c]) for h, c in ajeno]
    res = {
        'libros': len(ids),
        'enlaces_nuevos': len(nuevos),
        'con_0_entrantes_base': sum(1 for v in antes.values() if v == 0), 'con_0_entrantes_final': sum(1 for v in desp.values() if v == 0),
        'con_1_entrante_base': sum(1 for v in antes.values() if v == 1), 'con_1_entrante_final': sum(1 for v in desp.values() if v == 1),
        'huerfanos_creados': sum(1 for i in ids if antes[i] > 0 and desp[i] == 0),
        'nuevos_mismo_autor': len(nuevos) - len(ajeno),
        'nuevos_de_otro_autor_cruce_publico': cruce,
        'nuevos_misma_serie': misma_serie,
        'nuevos_de_otro_autor_con_menos_de_2_cats': sum(1 for v in comp if v < 2),
    }
    print(json.dumps(res, indent=1))
    paso = max(1, len(nuevos) // a.muestra)
    muestra = nuevos[::paso][:a.muestra]
    res['muestra'] = [[by_id[h]['titulo'], by_id[c]['titulo'], pool['publics'][h], pool['publics'][c], sorted(pool['cats'][h] & pool['cats'][c])] for h, c in muestra]
    if a.json:
        (Path('.ci') / os.path.basename(a.json)).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
