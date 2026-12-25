"""Auditoría de clases de dato raro en el catálogo publicado (solo lectura; imprime recuento y 5 ejemplos por clase).

Uso: python scripts/auditar_datos_lector.py [--json salida.json]
"""
from __future__ import annotations

import collections
import glob
import json
import re
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
HOY = date(2026, 12, 25)
LIMITE_FUTURO = date(2028, 6, 25)
EDITORIAL_EN_AUTOR = re.compile(r'\b(editorial|ediciones|edicions|editores|publishing|press|books|libros|s\.?\s?l\.?|s\.?\s?a\.?|grupo|planeta|penguin|anaya|santillana|edebé|oxford|cambridge)\b', re.I)
CODIGO_TITULO = re.compile(r'(\b97[89]\d{10}\b|\b\d{9}[\dXx]\b|\bB0[A-Z0-9]{8}\b|\bISBN\b|amazon|casa del libro|fnac|el corte ingl[eé]s|todostuslibros|\bpvp\b)', re.I)
SL_REPETIDO = re.compile(r'(s\.?\s?l\.?\s*,?\s*){2,}', re.I)
INFANTIL = {'infantil', 'edad-de-0-a-3-anos', 'edad-de-3-a-5-anos', 'edad-a-partir-de-4-anos', 'edad-de-6-a-8-anos', 'edad-a-partir-de-7-anos'}
ADULTO = {'adultos', 'terror', 'romance', 'romantasy', 'politica-y-actualidad', 'derecho', 'economia-y-empresa', 'religion-y-espiritualidad', 'tema-derecho'}


def cargar():
    libros = []
    for f in sorted(glob.glob(str(RAIZ / 'data/reading-catalogue/libros/*.json'))):
        libros += json.load(open(f, encoding='utf-8'))
    cats = collections.defaultdict(set)
    for x in json.load(open(RAIZ / 'data/reading-catalogue/libro-categorias.json', encoding='utf-8')):
        cats[x['libro_id']].add(x['categoria_id'])
    mercado = json.load(open(RAIZ / 'assets/reading-market.json', encoding='utf-8'))
    return [b for b in libros if b.get('estado') == 'publicado'], cats, mercado


def fecha(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def auditar():
    libros, cats, mercado = cargar()
    c = collections.defaultdict(list)

    def a(clase, b, detalle=''):
        c[clase].append((b['id'], b.get('slug'), b.get('titulo'), detalle))

    claves, portadas, sagas = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    for b in libros:
        fc = {x['formato']: x for x in b.get('formatos_compra', [])}
        for f, x in fc.items():
            p, r = x.get('precio_centimos'), x.get('precio_referencia_centimos')
            if p is not None and (p <= 0 or p > 30000):
                a('precio_imposible_0_o_mas_300', b, f'{f}={p}')
            if p is not None and r is not None and r < p:
                a('referencia_menor_que_precio', b, f'{f} precio={p} ref={r}')
        if b.get('pvp_centimos') is not None and (b['pvp_centimos'] <= 0 or b['pvp_centimos'] > 30000):
            a('precio_imposible_0_o_mas_300', b, f"pvp={b['pvp_centimos']}")
        k, td = fc.get('ebook', {}).get('precio_centimos'), fc.get('tapa-dura', {}).get('precio_centimos')
        if k and td and k > td:
            a('kindle_mas_caro_que_tapa_dura', b, f'ebook={k} tapa-dura={td}')
        pvp = b.get('pvp_centimos')
        for f in ('tapa-blanda', 'tapa-dura', 'bolsillo'):
            x = fc.get(f)
            if x and pvp and x.get('precio_centimos') and x['precio_centimos'] < pvp and x.get('precio_referencia_centimos') is None and f == b.get('formato_edicion'):
                a('rebaja_sin_precio_anterior', b, f'{f} precio={x["precio_centimos"]} pvp={pvp} sin referencia')
        n = b.get('numero_paginas')
        if n is not None and (n <= 10 or n > 3000):
            a('paginas_0_10_o_mas_3000', b, str(n))
        fp = fecha(b.get('fecha_publicacion'))
        if fp and (fp.year < 1950 or fp > LIMITE_FUTURO):
            a('fecha_anterior_1950_o_futura_18_meses', b, str(fp))
        if b.get('anio_publicacion') and (b['anio_publicacion'] < 1950 or b['anio_publicacion'] > 2028):
            a('anio_fuera_de_rango', b, str(b['anio_publicacion']))
        if b.get('idioma') != 'es':
            a('idioma_no_espanol', b, str(b.get('idioma')))
        t = b.get('titulo') or ''
        if CODIGO_TITULO.search(t):
            a('titulo_con_codigo_isbn_o_tienda', b, t)
        for au in b.get('autores', []):
            ed = (b.get('editorial') or '').strip().lower()
            if EDITORIAL_EN_AUTOR.search(au) or (ed and au.strip().lower() == ed):
                a('autor_es_editorial', b, au)
            elif len(au) > 3 and au.upper() == au and re.search(r'[A-ZÁÉÍÓÚÑ]{3}', au):
                a('autor_firma_en_mayusculas', b, au)
        if not b.get('autores'):
            a('sin_autor', b)
        ed = (b.get('editorial') or '').strip()
        if not ed:
            a('editorial_vacia', b)
        elif SL_REPETIDO.search(ed):
            a('editorial_SL_repetido', b, ed)
        claves[(re.sub(r'\W+', ' ', t.lower()).strip(), tuple(sorted(x.lower() for x in b.get('autores', []))), b.get('formato_edicion'), ed.lower())].append(b)
        if b.get('portada_local'):
            portadas[b['portada_local']].append(b)
        s = b.get('saga_amazon')
        if s and s.get('numero') is not None:
            sagas[(s['nombre'].lower(), s['numero'])].append(b)
        cs = cats.get(b['id'], set())
        if cs & INFANTIL and cs & ADULTO:
            a('infantil_con_genero_adulto', b, ','.join(sorted(cs & ADULTO)))
    for k, bs in claves.items():
        if len(bs) > 1:
            for b in bs[1:]:
                a('mismo_libro_dos_veces', b, f"{bs[0]['id']} = {b['id']}")
    for k, bs in portadas.items():
        if len({x['id'] for x in bs}) > 1 and len({(x.get('titulo'), tuple(x.get('autores', []))) for x in bs}) > 1:
            for b in bs[1:]:
                a('portada_repetida_en_libros_distintos', b, k)
    for k, bs in sagas.items():
        if len({(x.get('titulo')) for x in bs}) > 1:
            for b in bs[1:]:
                a('saga_dos_libros_mismo_numero', b, f'{k[0]} #{k[1]}: {bs[0]["titulo"]!r}')
    ids = {b['id'] for b in libros}
    for r in mercado.get('ratings', []):
        if r.get('libro_id') in ids and (not r.get('numero_valoraciones')) and r.get('puntuacion'):
            c['valoracion_sin_votos'].append((r['libro_id'], '', '', f"{r['puntuacion']} con {r.get('numero_valoraciones')} votos"))
    return len(libros), c


if __name__ == '__main__':
    n, c = auditar()
    print(f'{n} fichas publicadas')
    for clase, v in sorted(c.items(), key=lambda kv: -len(kv[1])):
        print(f'\n## {clase}: {len(v)}')
        for e in v[:5]:
            print('  ', e)
    if '--json' in sys.argv:
        Path(sys.argv[sys.argv.index('--json') + 1]).write_text(json.dumps({k: len(v) for k, v in c.items()}, indent=1), encoding='utf-8')
