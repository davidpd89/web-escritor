"""Categorías de Amazon para los filtros del catálogo: Tipo de libro → Género → Subgénero → Sub-subgénero.

Lee el barrido local de las categorías de libros de amazon.es (`.local/amazon-barrido`: árbol de nodos y una tarjeta
por libro y nodo) y escribe `data/reading-amazon-rutas.json`, que usa `build-reading-catalogue.py` para las casillas.

Cada libro del catálogo se casa con las tarjetas del barrido por ISBN-13 y por ASIN (enlaces /dp/ de sus formatos).
Cada nodo donde aparece da una «ruta» (departamento > … > hoja) que se guarda ya traducida a los valores de las
casillas: «género|subgénero|subsub1,subsub2|tipo». Las casillas filtran ruta a ruta (un libro de Thriller y de
Universitarios no sale al marcar Thriller + Derecho). El árbol (tipos, grupos grandes, sinónimos y edades) sale de
`config/generos-jerarquia.json` vía `generos_jerarquia.py` (David, D6, 23/12; ADR 0012): por compatibilidad con las
casillas, el tipo de libro va en la faceta «grande», el género en «tipo», el subgénero en «gen» y el resto en «sub».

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

import generos_jerarquia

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
    def __init__(self, arbol, config=None):
        self.arbol = arbol
        self.tipo, self.gen, self.sub = Valores(), Valores(), Valores()
        self.jer = generos_jerarquia.Jerarquia(config, [v[0] for v in arbol.values()] + list(CORTO.values()))
        tipos = self.jer.cfg['tipos']
        self.grandes = [(t['slug'], t['nombre']) for t in tipos]
        # Tipo de libro base de un camino: el primero (en el orden de la configuración) con un nodo en el camino, o con
        # el último nodo en sus «exactos» (sin hija), para que no se pierda ninguno.
        self.por_nodo = [(t['slug'], set(t.get('nodos') or ()), set(t.get('exactos') or ())) for t in tipos if t.get('nodos') or t.get('exactos')]

    def nombre(self, n):
        return CORTO.get(n) or self.arbol[n][0]

    def camino(self, nodo):
        r, visto = [], set()
        while nodo and nodo != RAIZ and nodo in self.arbol and nodo not in visto:
            visto.add(nodo)
            r.insert(0, nodo)
            nodo = self.arbol[nodo][1]
        return r if nodo == RAIZ else []

    def tipo_base(self, r):
        return next((t for t, ids, exactos in self.por_nodo if r[-1] in exactos or any(x in r for x in ids)), '')

    def niveles(self, r):
        """Camino de nodos → (tipo de libro, [género, subgénero, sub-subgéneros…]) según la configuración."""
        i = 2 if len(r) > 2 and r[1] in CONTENEDOR else 1
        base = self.tipo_base(r)
        if not base:
            return '', []
        return self.jer.niveles(base, self.nombre(r[0]), [self.nombre(x) for x in r[i:]])

    def texto(self, r):
        """Camino de nodos → «género|subgénero|subsubs|tipo» (valores de casilla; ver el docstring del módulo)."""
        tipo, niv = self.niveles(r)
        partes = [self.tipo.valor(niv[0]) if niv else '', self.gen.valor(niv[1]) if len(niv) > 1 else '',
                  ','.join(sorted({self.sub.valor(x) for x in niv[2:]}))]
        return '|'.join(partes + [tipo])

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


def primer_nivel(datos):
    """{tipo de libro: {género de primer nivel: nº de libros}} de unas rutas generadas (contrato y resumen de la PR)."""
    out = collections.defaultdict(lambda: collections.defaultdict(set))
    for bid, idx in datos['libros'].items():
        for i in idx:
            gen, _sub, _subsub, tipo = datos['rutas'][i].split('|')
            if tipo and gen:
                out[tipo][gen].add(bid)
    return {t: {g: len(b) for g, b in v.items()} for t, v in out.items()}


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
    errores = generos_jerarquia.Jerarquia().errores_arbol(primer_nivel(datos))
    if errores:  # contrato del árbol (ADR 0012): no se escribe un catálogo con un tipo de 75 géneros
        sys.exit('Árbol de géneros fuera de contrato:\n' + '\n'.join(errores))
    a.salida.write_text(json.dumps(datos, ensure_ascii=False, separators=(',', ':'), sort_keys=False) + '\n', encoding='utf-8', newline='\n')  # LF también en Windows
    f = datos['fuente']
    print(f"{a.salida.name}: {f['casados']} casados + {f['aprendidos']} aprendidos de {f['libros']} libros "
          f"({f['sin_ruta']} sin ruta); {len(datos['rutas'])} rutas; tarjetas {f['tarjetas']}")


if __name__ == '__main__':
    main()
