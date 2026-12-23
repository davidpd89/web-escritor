"""Categorías de Amazon para los filtros del catálogo (David, 22/12): Tipo de libro → Género → Subgénero.

Lee el barrido local de las categorías de libros de amazon.es (`.local/amazon-barrido`: árbol de nodos y una tarjeta
por libro y nodo) y escribe `data/reading-amazon-rutas.json`, que usa `build-reading-catalogue.py` para las casillas.

Cada libro del catálogo se casa con las tarjetas del barrido por ISBN-13 y por ASIN (enlaces /dp/ de sus formatos).
Cada nodo donde aparece da una «ruta» (departamento > … > hoja) que se guarda ya traducida a los valores de las
casillas: «tipo|género|sub1,sub2|grande1,grande2». Las casillas filtran ruta a ruta (un libro de Thriller y de
Universitarios no sale al marcar Thriller + Derecho).

Libros sin tarjeta en el barrido: se les da la ruta que tienen los libros ya casados con sus mismas categorías
antiguas, solo si es clara (≥ 60 % de al menos 8 libros); si no, se queda sin ruta (no inventa).

Uso: python scripts/amazon_rutas_catalogo.py [--barrido DIR] [--salida data/reading-amazon-rutas.json]
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAIZ = '599364031'  # Libros (amazon.es)
SALIDA = ROOT / 'data' / 'reading-amazon-rutas.json'

# Nombres cortos de los departamentos (los de Amazon son largos para una casilla).
CORTO = {'902613031': 'Cocina', '902498031': 'Biografías y memorias', '902503031': 'Ciencia y tecnología',
         '902610031': 'Hogar y manualidades', '902652031': 'Informática', '902665031': 'Idiomas y lengua',
         '15246790031': 'Universitarios', '902729031': 'Viajes', '902716031': 'Salud y desarrollo personal',
         '902721031': 'Sociedad', '902685031': 'Thriller y policíaca', '902516031': 'Cómic y manga',
         '902520031': 'Deportes', '902599031': 'Guías de estudio', '902674031': 'Literatura y ficción',
         '27198630031': 'LGBTQ+', '902502031': 'Calendarios y agendas', '902486031': 'Arte y fotografía'}
# Género = 2.º nivel; si ese nivel es solo un contenedor («Ficción por género», «Manga»…), baja uno.
CONTENEDOR = {'14177618031', '28166967031', '28166968031'}
# Departamentos de lectura: sus géneros se juntan por nombre (Terror de novela + cómic + infantil + juvenil). En los
# demás el nombre lleva el tipo detrás para no mezclar («Terror (Arte y fotografía)» son libros de cine).
LECTURA = {'902674031', '902685031', '902686031', '1349107031', '902681031', '902620031', '27198630031', '902516031',
           '902621031', '12942013031'}
# Fila de arriba «para vagos» (orden fijo): un libro entra si alguna ruta pasa por uno de los nodos, o si cuelga
# justo de un nodo de «exactos» (sin hija), para que no se pierda ninguno.
GRANDES = [
    ('Novela', ['902675031', '902676031', '902679031', '902680031', '902681031', '902678031', '14177602031', '14177711031',
                '902682031', '902620031', '14177707031', '27198630031', '14177712031', '14177717031', '14177718031',
                '14177618031', '30465606031', '902684031', '902691031', '14177706031', '902686031', '902692031',
                '902687031', '902685031'], ['902674031', '1349107031']),
    ('Cómic y manga', ['902516031'], []),
    ('Infantil y juvenil', ['902621031', '12942013031'], []),
    ('Historia y ensayo', ['902486031', '902498031', '902503031', '14177597031', '902600031', '902693031', '902702031',
                           '902721031', '902690031'], []),
    ('Salud y crecimiento', ['902716031'], []),
    ('Cocina', ['902613031'], []),
    ('Ocio y viajes', ['902502031', '902520031', '902610031', '902729031'], []),
    ('Estudio y trabajo', ['902517031', '902590031', '902595031', '902599031', '902665031', '902652031', '902673031',
                           '15246790031'], []),
]
MIN_APRENDIDO, CUOTA_APRENDIDO = 8, 0.6


def slug(texto):
    plano = unicodedata.normalize('NFD', texto.casefold())
    plano = ''.join(c for c in plano if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9]+', '-', plano).strip('-') or 'x'


class Valores:
    """Nombre visible → valor de casilla, estable y sin choques (un choque de slug con otro nombre lleva sufijo)."""

    def __init__(self):
        self.por_nombre, self.nombres = {}, {}

    def valor(self, nombre):
        if nombre not in self.por_nombre:
            base, n, v = slug(nombre), 2, slug(nombre)
            while v in self.nombres:
                v, n = f'{base}-{n}', n + 1
            self.por_nombre[nombre], self.nombres[v] = v, nombre
        return self.por_nombre[nombre]


def cargar_arbol(barrido):
    arbol = json.loads((barrido / 'estado.json').read_text(encoding='utf-8'))['arbol']
    return {n: (v['nombre'], v['padre']) for n, v in arbol.items()}


class Rutas:
    def __init__(self, arbol):
        self.arbol = arbol
        self.tipo, self.gen, self.sub = Valores(), Valores(), Valores()
        self.grandes = [(slug(n), n) for n, _ids, _ex in GRANDES]

    def nombre(self, n):
        return CORTO.get(n) or self.arbol[n][0]

    def camino(self, nodo):
        r, visto = [], set()
        while nodo and nodo != RAIZ and nodo in self.arbol and nodo not in visto:
            visto.add(nodo)
            r.insert(0, nodo)
            nodo = self.arbol[nodo][1]
        return r if nodo == RAIZ else []

    def clave(self, n, r):
        return self.nombre(n) if r[0] in LECTURA else f'{self.nombre(n)} ({self.nombre(r[0])})'

    def texto(self, r):
        """Camino de nodos → «tipo|género|subs|grandes» (valores de casilla)."""
        i = 2 if len(r) > 2 and r[1] in CONTENEDOR else 1
        gen = self.gen.valor(self.clave(r[i], r)) if len(r) > i else ''
        subs = sorted({self.sub.valor(self.clave(x, r)) for x in r[i + 1:]})
        grandes = [s for (s, _n), (_g, ids, exactos) in zip(self.grandes, GRANDES) if r[-1] in exactos or any(x in r for x in ids)]
        return '|'.join([self.tipo.valor(self.nombre(r[0])), gen, ','.join(subs), ','.join(grandes)])

    def prefijos(self, r):
        """Rutas menos concretas de un camino para los aprendidos: hasta el género y solo el tipo."""
        i = 2 if len(r) > 2 and r[1] in CONTENEDOR else 1
        return [self.texto(r[:i + 1]), self.texto(r[:1])] if len(r) > i + 1 else [self.texto(r[:1])] if len(r) > 1 else []


def libros_catalogo(root):
    libros = []
    for p in sorted(glob.glob(str(root / 'data' / 'reading-catalogue' / 'libros' / '*.json'))):
        libros += json.loads(Path(p).read_text(encoding='utf-8'))
    return libros


def claves_libro(b):
    isbns = {str(v).replace('-', '') for v in [b.get('isbn13')] + re.findall(r'97[89]\d{10}', b.get('amazon_busqueda_isbn') or '') if v}
    asins = set()
    for o in b.get('formatos_compra') or []:
        m = re.search(r'/dp/([A-Z0-9]{10})', (o.get('url') or '') + ' ' + (o.get('fuente_url') or ''))
        if m:
            asins.add(m.group(1))
    return isbns, asins


def lineas_tarjetas(tarjetas):
    """Líneas de tarjetas.jsonl y de sus rotados (tarjetas-SELLO.jsonl, barrido continuo), del más viejo al actual."""
    from amazon_barrido import ficheros_tarjetas
    for path in ficheros_tarjetas(tarjetas):
        with open(path, encoding='utf-8') as f:
            yield from f


def nodos_por_libro(libros, tarjetas):
    por_isbn, por_asin = {}, {}
    for b in libros:
        isbns, asins = claves_libro(b)
        for v in isbns:
            por_isbn.setdefault(v, b['id'])
        for v in asins:
            por_asin.setdefault(v, b['id'])
    nodos, total = collections.defaultdict(set), 0
    for linea in lineas_tarjetas(tarjetas):
        try:
            t = json.loads(linea)
        except ValueError:
            continue  # línea a medio escribir mientras el barrido sigue
        total += 1
        ids = {por_isbn[t['isbn']]} if t.get('isbn') in por_isbn else set()
        ids |= {por_asin[a] for a in [t.get('asin')] + [fm.get('asin') for fm in t.get('formatos') or []] if a in por_asin}
        for i in ids:
            nodos[i].add(t.get('nodo'))
    return nodos, total


def caminos_libro(rutas, nodos):
    caminos = [c for c in (rutas.camino(n) for n in nodos) if c]
    # Un camino que es principio de otro del mismo libro (nodo padre y su hoja) no añade nada.
    return [c for c in caminos if not any(len(o) > len(c) and o[:len(c)] == c for o in caminos)]


def generar(barrido, root=ROOT):
    arbol = cargar_arbol(barrido)
    rutas = Rutas(arbol)
    libros = libros_catalogo(root)
    nodos, total = nodos_por_libro(libros, barrido / 'tarjetas.jsonl')
    relaciones = json.loads((root / 'data' / 'reading-catalogue' / 'libro-categorias.json').read_text(encoding='utf-8'))
    firma_de = collections.defaultdict(set)
    for r in relaciones:
        firma_de[r['libro_id']].add(r['categoria_id'])
    firma = {i: tuple(sorted(c)) for i, c in firma_de.items()}

    asignadas, aprender = {}, collections.defaultdict(collections.Counter)
    for b in libros:
        caminos = caminos_libro(rutas, nodos.get(b['id'], ()))
        if not caminos:
            continue
        asignadas[b['id']] = sorted({rutas.texto(c) for c in caminos})
        vistos = set()
        for c in caminos:
            vistos |= {rutas.texto(c), *rutas.prefijos(c)}
        if b['id'] in firma:
            aprender[firma[b['id']]].update(vistos)
            aprender[firma[b['id']]]['#'] += 1
    aprendidos = 0
    for b in libros:
        if b['id'] in asignadas or b['id'] not in firma:
            continue
        cuenta = aprender.get(firma[b['id']])
        if not cuenta or cuenta['#'] < MIN_APRENDIDO:
            continue
        # La más concreta que sea clara: ruta entera, luego hasta el género, luego solo el tipo.
        claras = [(r.count(',') + len([p for p in r.split('|')[:3] if p]), r) for r, n in cuenta.items() if r != '#' and n / cuenta['#'] >= CUOTA_APRENDIDO]
        if claras:
            asignadas[b['id']] = [max(claras)[1]]
            aprendidos += 1

    usadas = sorted({r for rs in asignadas.values() for r in rs})
    indice = {r: i for i, r in enumerate(usadas)}
    vivos = {k: {v for r in usadas for v in filter(None, r.split('|')[pos].split(','))} for k, pos in (('tipo', 0), ('gen', 1), ('sub', 2))}
    return {
        'schema_version': 1,
        'generado': date.today().isoformat(),
        'fuente': {'tarjetas': total, 'nodos': len(arbol), 'libros': len(libros), 'casados': len(asignadas) - aprendidos,
                   'aprendidos': aprendidos, 'sin_ruta': len(libros) - len(asignadas)},
        'nombres': {k: {v: n for v, n in sorted(getattr(rutas, k).nombres.items()) if v in vivos[k]} for k in ('tipo', 'gen', 'sub')},
        'grandes': [list(g) for g in rutas.grandes],
        'rutas': usadas,
        'libros': {i: [indice[r] for r in rs] for i, rs in sorted(asignadas.items())},
    }


def main(argv=None):
    # La consola de Windows (cp1252) no sabe escribir «→» del docstring: --help reventaba con UnicodeEncodeError.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--barrido', type=Path, default=ROOT / '.local' / 'amazon-barrido')
    ap.add_argument('--salida', type=Path, default=SALIDA)
    a = ap.parse_args(argv)
    a.salida = a.salida.resolve()
    if not a.salida.is_relative_to(ROOT.resolve()):  # solo escribe dentro del repo; el barrido se lee de donde esté
        sys.exit(f'--salida fuera del repo: {a.salida}')
    if not (a.barrido / 'estado.json').exists():
        sys.exit(f'Sin barrido en {a.barrido}')
    datos = generar(a.barrido)
    a.salida.write_text(json.dumps(datos, ensure_ascii=False, separators=(',', ':'), sort_keys=False) + '\n', encoding='utf-8', newline='\n')  # LF también en Windows
    f = datos['fuente']
    print(f"{a.salida.name}: {f['casados']} casados + {f['aprendidos']} aprendidos de {f['libros']} libros "
          f"({f['sin_ruta']} sin ruta); {len(datos['rutas'])} rutas; tarjetas {f['tarjetas']}")


if __name__ == '__main__':
    main()
