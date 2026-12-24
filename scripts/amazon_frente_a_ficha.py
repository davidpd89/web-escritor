#!/usr/bin/env python3
"""Lo que da Amazon de cada libro frente a lo que publica la ficha (t20, 24/12/2026).

Solo lee, sin red: el almacén del lector local (`%LOCALAPPDATA%/amazon-fichas-estado/reading-amazon-audit/audit.json`,
o `--audit`) y el catálogo publicado (`data/reading-catalogue/libros`). Toma una muestra (por salir, último mes, más
vendidos) de libros que están en los dos y cuenta, campo a campo, cuántos lo tienen en Amazon y cuántos en la web.

    python scripts/amazon_frente_a_ficha.py [--audit RUTA] [--hoy 2026-12-24] [--json]
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = Path(os.environ.get('LOCALAPPDATA', '')) / 'amazon-fichas-estado/reading-amazon-audit/audit.json'


def _lleno(v):
    return v not in (None, '', [], {})


def _ficha(r):
    return r.get('ficha') or {}


# campo: (lo tiene Amazon según el lector, lo tiene la web)
CAMPOS = {
    'formatos (>1)': (lambda r: len(r.get('amazon') or {}) > 1, lambda b: len({o.get('formato') for o in b.get('formatos_compra') or []}) > 1),
    'portada por formato': (lambda r: _lleno(r.get('portadas_formato')), lambda b: _lleno(b.get('portadas_formato'))),
    'paginas': (lambda r: _lleno(_ficha(r).get('paginas')), lambda b: _lleno(b.get('numero_paginas'))),
    'peso': (lambda r: _lleno(_ficha(r).get('peso_g')), lambda b: _lleno(b.get('peso_g'))),
    'medidas': (lambda r: _lleno(_ficha(r).get('dimensiones_cm')), lambda b: _lleno(b.get('dimensiones_cm'))),
    'saga y numero': (lambda r: _lleno(_ficha(r).get('saga')) or _lleno(_ficha(r).get('serie')), lambda b: _lleno(b.get('saga_amazon'))),
    'edad': (lambda r: _lleno(_ficha(r).get('edad')), lambda b: _lleno(b.get('edad_recomendada'))),
    'traductor': (lambda r: _lleno(_ficha(r).get('traductores')), lambda b: _lleno(b.get('traductores'))),
    'ilustrador': (lambda r: _lleno(_ficha(r).get('ilustradores')), lambda b: _lleno(b.get('ilustradores'))),
    'valoracion y votos': (lambda r: _lleno((r.get('valoracion') or {}).get('numero_valoraciones')), lambda b: b['id'] in VALORADOS),
    'categorias': (lambda r: _lleno(_ficha(r).get('migas')), lambda b: _lleno(b.get('categorias_amazon'))),
    'fecha': (lambda r: _lleno(_ficha(r).get('fecha_publicacion')), lambda b: _lleno(b.get('fecha_publicacion'))),
    'sinopsis': (lambda r: _lleno(r.get('sinopsis_amazon')), lambda b: _lleno(b.get('sinopsis_completa'))),
    'audiolibro: narrador': (lambda r: _lleno(_ficha(r).get('narradores')), lambda b: _lleno(b.get('narradores'))),
    'audiolibro: duracion': (lambda r: _lleno(_ficha(r).get('duracion_min')), lambda b: _lleno(b.get('duracion_audiolibro_min'))),
    'mas vendidos': (lambda r: _lleno(_ficha(r).get('mas_vendidos')), lambda b: _lleno(b.get('mas_vendidos_amazon'))),
}


VALORADOS: set = set()  # libro_id con nota de Amazon en assets/reading-market.json (de donde la toma la web)


def valorados(raiz=ROOT):
    try:
        market = json.loads((raiz / 'assets/reading-market.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return set()
    return {r.get('libro_id') for r in market.get('ratings') or [] if isinstance(r, dict) and r.get('fuente') == 'amazon'}


def libros_publicados(raiz=ROOT):
    libros = {}
    for f in sorted((raiz / 'data/reading-catalogue/libros').glob('*.json')):
        for b in json.loads(f.read_text(encoding='utf-8')):
            if b.get('estado') == 'publicado':
                libros[b['id']] = b
    return libros


def muestra(libros, audit, hoy, por_salir=15, ultimo_mes=15, vendidos=10):
    """ids en los dos lados: los `por_salir` más próximos, los `ultimo_mes` más recientes y los `vendidos` mejor puestos."""
    comunes = [i for i in libros if (audit.get(i) or {}).get('estado') == 'ok']
    fecha = lambda i: libros[i].get('fecha_publicacion') or ''
    h, mes = hoy.isoformat(), (hoy - timedelta(days=31)).isoformat()
    a = sorted((i for i in comunes if fecha(i) > h), key=fecha)[:por_salir]
    b = sorted((i for i in comunes if mes <= fecha(i) <= h), key=fecha, reverse=True)[:ultimo_mes]
    puesto = lambda i: min((p.get('puesto') or 10**9 for p in _ficha(audit[i]).get('mas_vendidos') or []), default=10**9)
    c = sorted((i for i in comunes if i not in a and i not in b and puesto(i) < 10**9), key=puesto)[:vendidos]
    return a + b + c


def comparar(ids, libros, audit):
    filas = {}
    for campo, (en_amazon, en_web) in CAMPOS.items():
        am = [i for i in ids if en_amazon(audit[i])]
        web = [i for i in ids if en_web(libros[i])]
        filas[campo] = {'amazon': len(am), 'web': len(web), 'pierde': sorted(set(am) - set(web))}
    return filas


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--audit', type=Path, default=AUDIT)
    p.add_argument('--hoy', type=date.fromisoformat, default=date.today())
    p.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    audit = json.loads(a.audit.read_text(encoding='utf-8'))
    audit = audit.get('libros', audit)
    libros = libros_publicados()
    VALORADOS.update(valorados())
    ids = muestra(libros, audit, a.hoy)
    filas = comparar(ids, libros, audit)
    if a.json:
        print(json.dumps({'muestra': ids, 'campos': filas}, ensure_ascii=False, indent=1))
        return 0
    print(f'muestra: {len(ids)} libros')
    print(f"{'campo':24} amazon  web  pierde")
    for campo, f in filas.items():
        print(f"{campo:24} {f['amazon']:6} {f['web']:4}  {len(f['pierde'])} {' '.join(f['pierde'][:3])}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
