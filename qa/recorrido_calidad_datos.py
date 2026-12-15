#!/usr/bin/env python3
"""Recorrido de calidad de datos del catálogo entero (lector real a escala, 15/12/2026).

Sin navegador: lee data/reading-catalogue/libros/*.json + data/reading-authors.json y cuenta, por clase, los
libros que un lector vería mal. Con --web además muestrea URLs del sitemap publicado con HEAD (respeta 429 y
Retry-After) y comprueba portadas en el almacén de portadas.

  python qa/recorrido_calidad_datos.py                 # resumen por clase con ejemplos
  python qa/recorrido_calidad_datos.py --json out.json # todos los casos
  python qa/recorrido_calidad_datos.py --web 3000      # + HEAD a 3000 URLs del sitemap

Los detectores de título/fecha/precio son los MISMOS que usa el contrato y el reparador en origen
(reading_titles, reparar_en_origen): lo que aquí sale es lo que el reparador no cubre.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import random
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
import author_names  # noqa: E402
import reading_titles  # noqa: E402
import reparar_en_origen  # noqa: E402
from reading_normalizar import normalizar_isbn  # noqa: E402

HOY = date.today()
SITIO = 'https://davidportodiaz.com'


def cargar():
    libros = []
    for f in sorted(glob.glob(str(RAIZ / 'data/reading-catalogue/libros/*.json'))):
        libros += json.load(open(f, encoding='utf-8'))
    autores = json.load(open(RAIZ / 'data/reading-authors.json', encoding='utf-8'))['autores']
    almacen = json.load(open(RAIZ / 'data/reading-covers-store.json', encoding='utf-8'))
    # Las portadas viven en dos sitios: el almacén externo (data/reading-covers-store.json) y el propio repo
    # (assets/reading-covers/, que el worktree ligero no descarga: git ls-files lo lista igual).
    en_repo = subprocess.run(['git', 'ls-files', 'assets/reading-covers'], cwd=RAIZ, capture_output=True, text=True,
                             encoding='utf-8').stdout.splitlines()
    nombres = set(almacen.get('archivos', [])) | {f.rsplit('/', 1)[-1] for f in en_repo if f}
    # El repo guarda «isbn-X-v1d5bdcb3.webp» (versión por contenido) y la ficha apunta a «isbn-X.webp».
    return libros, autores, nombres | {re.sub(r'-v[0-9a-f]{8}(?=\.)', '', n) for n in nombres}


def plegar(texto):
    t = unicodedata.normalize('NFKD', texto or '').lower()
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def isbn13_valido(isbn):
    if not re.fullmatch(r'\d{13}', isbn or ''):
        return False
    suma = sum(int(c) * (1 if k % 2 == 0 else 3) for k, c in enumerate(isbn[:12]))
    return (10 - suma % 10) % 10 == int(isbn[12])


def publicados(libros):
    return [b for b in libros if b.get('estado') == 'publicado']


def clase_portada(libros, archivos):
    for b in publicados(libros):
        loc = (b.get('portada_local') or '').rsplit('/', 1)[-1]
        if not loc:
            yield b, 'sin portada_local'
        elif loc not in archivos:
            yield b, f'{loc} no está ni en el almacén ni en el repo'
        elif (b.get('portada_ancho') or 0) < 60 or (b.get('portada_alto') or 0) < 80:
            yield b, f'portada diminuta {b.get("portada_ancho")}x{b.get("portada_alto")}'


def clase_autor_sin_pagina(libros, autores):
    """La ficha de autor se crea con 2 libros publicados (contrato test_author_names): con uno, enlaza al buscador."""
    nombres = {plegar(a['nombre']) for a in autores}
    libros_de = collections.Counter(a for b in publicados(libros) for a in dict.fromkeys(b.get('autores') or []))
    for b in publicados(libros):
        for a in b.get('autores') or []:
            if libros_de[a] >= 2 and plegar(a) not in nombres and author_names.may_have_card(a):
                yield b, f'autor con {libros_de[a]} libros y sin página: {a}'


def clase_autor_duplicado(libros, autores):
    """Dos grafías con el mismo nombre plegado (tildes/puntuación/orden de palabras)."""
    grupos = collections.defaultdict(set)
    for a in autores:
        grupos[' '.join(sorted(plegar(a['nombre']).split()))].add(a['nombre'])
    for k, v in grupos.items():
        if len(v) > 1:
            yield {'id': k, 'titulo': ' | '.join(sorted(v))}, 'autores en reading-authors con otra grafía'
    grupos = collections.defaultdict(set)
    for b in publicados(libros):
        for a in b.get('autores') or []:
            grupos[' '.join(sorted(plegar(a).split()))].add(a)
    for k, v in grupos.items():
        if len(v) > 1:
            yield {'id': k, 'titulo': ' | '.join(sorted(v))}, 'autor con grafías distintas entre libros'


def clase_fecha_futura(libros):
    for b in publicados(libros):
        f = b.get('fecha_publicacion') or ''
        # Hasta un año por delante es una preventa («Próximamente»); más allá es un dato mal volcado (regla fecha_imposible).
        motivo = reparar_en_origen.fecha_publicacion_imposible(b)
        if motivo:
            yield b, motivo


def clase_precio(libros):
    for b in publicados(libros):
        motivo = reparar_en_origen.detecta_precios(b)
        if motivo:
            yield b, str(motivo)
        for o in b.get('formatos_compra') or []:
            p = o.get('precio_centimos')
            if p is not None and (p <= 0 or p > 50000):
                yield b, f'precio {p} en {o.get("formato")}'
        p = b.get('pvp_centimos')
        if p is not None and (p <= 0 or p > 50000):
            yield b, f'pvp {p}'


def clase_sinopsis_repetida(libros):
    grupos = collections.defaultdict(list)
    for b in publicados(libros):
        t = plegar(b.get('sinopsis_completa') or b.get('sinopsis_breve') or '')
        if len(t) > 80:
            grupos[t].append(b)
    for t, lista in grupos.items():
        if len({plegar(x['titulo']) for x in lista} | {x['isbn13'] for x in lista}) > 1 and \
                len({plegar(x['titulo']) for x in lista}) > 1:
            yield lista[0], f'misma sinopsis en {len(lista)} libros: ' + ' | '.join(x['titulo'][:40] for x in lista[:3])


def clase_titulo(libros):
    for b in publicados(libros):
        t = b.get('titulo') or ''
        # «editorial en el título» no cuenta: el builder ya la quita al pintar (h1 y <title> salen limpios).
        for nombre, f in (('grita', reparar_en_origen.detecta_gritos), ('basura de la fuente', reparar_en_origen.detecta_basura_fuente),
                          ('vacío', reparar_en_origen.detecta_titulo_vacio), ('mojibake', reparar_en_origen.detecta_mojibake)):
            if f(b):
                yield b, f'título {nombre}: {t[:70]}'
        if re.search(r'\s{2,}|^[^\w¿¡«"\'(\[]|[<>{}\\]|&[a-z]+;|\bundefined\b|\(\s*\)', t) or t != t.strip():
            yield b, f'título con basura: {t[:70]!r}'


def clase_isbn(libros):
    for b in publicados(libros):
        i = b.get('isbn13') or ''
        if not isbn13_valido(i):
            yield b, f'isbn13 inválido {i!r}'


NUM = re.compile(r'^(?P<base>.+?)[\s,:]+(?:vol\.?|volumen|libro|tomo|n\.?º|#)?\s*0*(?P<n>\d{1,3})\s*(?:\(.*\))?$', re.I)


def clase_saga(libros):
    """Mismo autor + misma base + mismo número con ISBN distintos en la misma editorial (duplicado real)."""
    grupos = collections.defaultdict(list)
    for b in publicados(libros):
        m = re.match(r'^(?P<base>.+?)[\s,:]+(?:vol\.?|volumen|libro|tomo)\s*0*(?P<n>\d{1,3})\b', b['titulo'], re.I)
        if m:
            grupos[(plegar(m['base']), plegar(' '.join(b['autores'])), plegar(b.get('editorial', '')), int(m['n']))].append(b)
    for (base, aut, ed, n), lista in grupos.items():
        if len(lista) > 1:
            yield lista[0], f'«{base}» nº {n} repetido {len(lista)} veces en {ed}: ' + ', '.join(x['isbn13'] for x in lista)


def clases(libros, autores, archivos):
    return {
        'portadas': list(clase_portada(libros, archivos)),
        'autor_sin_pagina': list(clase_autor_sin_pagina(libros, autores)),
        'autor_grafia_duplicada': list(clase_autor_duplicado(libros, autores)),
        'fecha_futura_publicada': list(clase_fecha_futura(libros)),
        'precio_absurdo': list(clase_precio(libros)),
        'sinopsis_repetida': list(clase_sinopsis_repetida(libros)),
        'titulo_basura': list(clase_titulo(libros)),
        'isbn_invalido': list(clase_isbn(libros)),
        'saga_numero_repetido': list(clase_saga(libros)),
    }


def head(url, intentos=4):
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': 'qa-recorrido/1.0'})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(min(float(e.headers.get('Retry-After') or 5), 60))
                continue
            return e.code
        except Exception:
            time.sleep(1 + i)
    return 0


def sitemap_urls():
    def leer(u):
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'qa-recorrido/1.0'}), timeout=30) as r:
            return ET.fromstring(r.read())
    ns = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
    urls = []
    for s in leer(SITIO + '/sitemap.xml').iter(ns + 'loc'):
        urls += [x.text for x in leer(s.text).iter(ns + 'loc')]
    return urls


def recorrido_web(n):
    urls = sitemap_urls()
    muestra = random.Random(74).sample(urls, min(n, len(urls)))
    malos = collections.Counter()
    ejemplos = []
    for u in muestra:
        c = head(u)
        if c != 200:
            malos[c] += 1
            ejemplos.append((c, u))
    return len(urls), len(muestra), malos, ejemplos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json')
    ap.add_argument('--web', type=int, default=0)
    ap.add_argument('--ejemplos', type=int, default=5)
    a = ap.parse_args()
    libros, autores, archivos = cargar()
    res = clases(libros, autores, archivos)
    print(f'{len(libros)} libros ({len(publicados(libros))} publicados), {len(autores)} autores')
    for k, v in res.items():
        print(f'\n## {k}: {len(v)}')
        for b, m in v[:a.ejemplos]:
            print(f'  - {b.get("isbn13") or b.get("id")} {m}')
    if a.json:
        json.dump({k: [{'id': b.get('isbn13') or b.get('id'), 'motivo': m} for b, m in v] for k, v in res.items()},
                  open(a.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.web:
        total, n, malos, ej = recorrido_web(a.web)
        print(f'\n## web: {n} de {total} URLs del sitemap, no-200: {dict(malos)}')
        for c, u in ej[:20]:
            print(f'  - {c} {u}')


if __name__ == '__main__':
    main()
