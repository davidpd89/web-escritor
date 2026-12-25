"""Muestra estratificada de libros publicados con lo que la web enseña de su clasificación (revisión lectora, 25/12).

Por libro: título, autor, sello, sinopsis, géneros propios (libro-categorias), público/tipo de libro (book_group) y las
rutas de Amazon tal como las pinta el catálogo (barrido + migas + equivalencias + infantil). Sirve para juzgar a mano
si encajan y para medir una regla antes y después (--todo: todo el catálogo publicado, sin sinopsis).

Uso: python scripts/muestra_clasificacion.py [--desde 2026-11-25] [--hasta 2027-02-28] [--n 300] [--semilla 1225]
                                              [--todo] --salida FICHERO.jsonl
"""
from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402


def cargar_build():
    spec = importlib.util.spec_from_file_location('build_reading_catalogue', ROOT / 'scripts' / 'build-reading-catalogue.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def filas(data, build, libros):
    """Una fila por libro con su clasificación visible."""
    index = build.category_index(data)
    build.set_route_genres(data, libros)
    build.set_route_ages(libros)
    rutas = build.amazon_routes()
    nombres = {k: dict(v) for k, v in rutas['names'].items()}
    out = []
    for b in libros:
        cats = build.categories(data, b, index)
        caminos = []
        for i in rutas['books'].get(b['id'], ()):
            v = rutas['values'][i]
            caminos.append(' > '.join(filter(None, [','.join(nombres['grande'].get(s, s) for s in v['grande']),
                                                     ','.join(nombres['tipo'].get(s, s) for s in v['tipo']),
                                                     ','.join(nombres['gen'].get(s, s) for s in v['gen']),
                                                     ','.join(nombres['sub'].get(s, s) for s in v['sub'])])))
        out.append({'id': b['id'], 'titulo': b.get('titulo'), 'autores': b.get('autores'), 'editorial': b.get('editorial'),
                    'fecha': b.get('fecha_publicacion'), 'edad': b.get('edad_recomendada') or '',
                    'generos': [c['id'] for c in cats if c.get('tipo', 'genero') == 'genero'],
                    'otras': [c['id'] for c in cats if c.get('tipo', 'genero') != 'genero'],
                    'grupo': build.book_group(cats, b), 'amazon': caminos,
                    'heredada': b['id'] in rutas['heredadas'], 'migas': b.get('categorias_amazon') or [],
                    'sinopsis': ' '.join((b.get('sinopsis_breve') or b.get('sinopsis_completa') or b.get('descripcion_breve') or '').split())[:260]})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--desde', default='2026-11-25')
    ap.add_argument('--hasta', default='2027-02-28')
    ap.add_argument('--n', type=int, default=300)
    ap.add_argument('--semilla', type=int, default=1225)
    ap.add_argument('--todo', action='store_true')
    ap.add_argument('--salida', required=True)
    a = ap.parse_args(argv)
    build = cargar_build()
    data = store.load(ROOT / 'data' / 'reading-catalogue.json')
    pub = [b for b in data['libros'] if b.get('estado') == 'publicado']
    if a.todo:
        res = filas(data, build, pub)
        for r in res:
            r.pop('sinopsis')
    else:
        rango = [b for b in pub if a.desde <= (b.get('fecha_publicacion') or '') <= a.hasta]
        res = filas(data, build, rango)
        estratos = collections.defaultdict(list)
        for r in res:
            estratos[(r['generos'] or ['sin-genero'])[0]].append(r)
        rnd = random.Random(a.semilla)
        cupo = {g: max(1, round(a.n * len(v) / len(res))) for g, v in estratos.items()}
        while sum(cupo.values()) > a.n:  # recorta los estratos grandes hasta el total
            g = max(cupo, key=lambda k: cupo[k])
            cupo[g] -= 1
        res = [r for g in sorted(estratos) for r in rnd.sample(estratos[g], min(cupo[g], len(estratos[g])))]
        print(f'{len(rango)} en rango, {len(estratos)} estratos, {len(res)} en la muestra', file=sys.stderr)
    with open(a.salida, 'w', encoding='utf-8') as f:
        for r in res:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
