"""Categorías de Amazon para los filtros del catálogo: Tipo de libro → Género → Subgénero → Sub-subgénero.

Lee el barrido local de las categorías de libros de amazon.es (`.local/amazon-barrido`: árbol de nodos y una tarjeta
por libro y nodo) y escribe `data/reading-amazon-rutas.json`, que usa `build-reading-catalogue.py` para las casillas.

Cada libro del catálogo se casa con las tarjetas del barrido por ISBN-13 y por ASIN (enlaces /dp/ de sus formatos).
Cada nodo donde aparece da una «ruta» (departamento > … > hoja) que se guarda ya traducida a los valores de las
casillas: «género|subgénero|subsub1,subsub2|tipo». Las casillas filtran ruta a ruta (un libro de Thriller y de
Universitarios no sale al marcar Thriller + Derecho). El árbol (tipos, grupos grandes, sinónimos y edades) sale de
`config/generos-jerarquia.json` vía `generos_jerarquia.py` (David, D6, 23/12; ADR 0012): por compatibilidad con las
casillas, el tipo de libro va en la faceta «grande», el género en «tipo», el subgénero en «gen» y el resto en «sub».

Migas de la ficha (David, 22/12: la taxonomía de Amazon en todo el catálogo, reparada en la entrada): las rutas de
`categorias_amazon` («Literatura y ficción > Ficción por género > Fantasía») se convierten con la misma regla que el
barrido mediante la tabla `migas` (camino de nombres del árbol → ruta), que va dentro del JSON. `aplicar_migas` la
usan este script y `build-reading-catalogue.py`, así un libro que la carga nocturna trae con migas se clasifica al
construir sin esperar a otro barrido.

Libros sin tarjeta ni migas: se les da la ruta que tienen los libros ya casados con sus mismas categorías antiguas,
solo si es clara (≥ 60 % de al menos 8 libros), y quedan en `heredadas` (clasificación de antes, no de Amazon). A los
que siguen sin ruta, `aplicar_equivalencias` les da al construir la de su género de antes (config/generos-a-amazon.json):
el 24/12 eran 4.344 libros, invisibles en los filtros. Y `aplicar_infantil` suma la ruta de Infantil y juvenil a los
libros de grupo antiguo infantil o juvenil que Amazon pone solo en categorías de adultos (268 el 24/12).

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
from pathlib import Path

import generos_jerarquia
from site_clock import site_today  # 24/12: el reloj de la cadena es site_today (R5-13), no date.today

ROOT = Path(__file__).resolve().parents[1]
RAIZ = '599364031'  # Libros (amazon.es)
SALIDA = ROOT / 'data' / 'reading-amazon-rutas.json'
EQUIVALENCIAS = ROOT / 'config' / 'generos-a-amazon.json'
SEP = ' > '  # separador de las migas y de categorias_amazon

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
        if r and r[-1] in CONTENEDOR:
            # Una miga que se queda en el contenedor («Cómics y novelas gráficas», «Ficción por género») no dice
            # género: el libro queda en su tipo (el barrido siempre llega a la hoja y nunca lo pintaba como género).
            r = r[:-1]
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


def indice_migas(rutas):
    """{«Departamento > … > nodo»: ruta} de cada nodo del árbol con tipo de libro, con los nombres largos de Amazon
    (los que llevan las migas y `categorias_amazon`), y los nombres de las casillas que usan esas rutas. Un nodo con
    la misma ruta que su padre no entra: `ruta_de_miga` sube al antecesor y da lo mismo (la tabla pesa la mitad)."""
    indice, de_nodo = {}, {}
    for c in sorted(filter(None, map(rutas.camino, rutas.arbol)), key=len):
        texto = rutas.texto(c)
        de_nodo[c[-1]] = texto
        if texto.split('|')[-1] and texto != de_nodo.get(c[-2] if len(c) > 1 else ''):
            indice.setdefault(SEP.join(rutas.arbol[x][0] for x in c), texto)
    vivos = valores_de(indice.values())
    return indice, {k: {v: n for v, n in sorted(getattr(rutas, k).nombres.items()) if v in vivos[k]} for k in ('tipo', 'gen', 'sub')}



def valores_de(textos):
    return {k: {v for r in textos for v in filter(None, r.split('|')[pos].split(','))} for k, pos in (('tipo', 0), ('gen', 1), ('sub', 2))}


def ruta_de_miga(indice, miga):
    """Una miga («Libros > Juvenil > Fantasía > Épica») → su ruta; si el último nodo no está en el árbol, la de su
    antecesor más fino que sí esté. '' si ni el departamento casa (Tienda Kindle…)."""
    partes = [p.strip() for p in str(miga or '').split('>') if p.strip()]
    if partes[:1] == ['Libros']:
        partes = partes[1:]
    while partes:
        if (texto := indice.get(SEP.join(partes))):
            return texto
        partes = partes[:-1]
    return ''


def _domina(a, b):
    """La ruta `b` dice todo lo de `a` y algo más (mismo tipo; género, subgénero y sub-subgéneros de `a` contenidos)."""
    ga, sa, ssa, ta = a.split('|')
    gb, sb, ssb, tb = b.split('|')
    return a != b and ta == tb and ga in ('', gb) and sa in ('', sb) and set(filter(None, ssa.split(','))) <= set(filter(None, ssb.split(',')))


def sin_prefijos(textos):
    """Quita las rutas que otra del mismo libro ya contiene (Fantasía|| junto a Fantasía|Épica|)."""
    return sorted(t for t in set(textos) if not any(_domina(t, o) for o in textos))


def en_bucle(miga):
    """¿La ruta pasa dos veces por el mismo tramo («Ficción histórica > Biográfica > Ficción histórica > Biográfica…»)?"""
    partes = miga.split(SEP)
    tramos = list(zip(partes, partes[1:]))
    return len(set(tramos)) != len(tramos)


def finales_de(migas):
    """{final de un camino del árbol: caminos que acaban así} de la tabla `migas`."""
    finales = collections.defaultdict(set)
    for camino in migas:
        partes = tuple(camino.split(SEP))
        for i in range(len(partes)):
            finales[partes[i:]].add(camino)
    return finales


def sin_bucles(categorias, finales):
    """Rutas de un libro con las que están en bucle cambiadas por su camino de verdad: el único del árbol que acaba como
    ella (el final más largo que exista). Si no hay ninguno o hay varios, la ruta se quita: no dice cuál es."""
    out = []
    for miga in categorias:
        if en_bucle(miga):
            partes = tuple(miga.split(SEP))
            caminos = next((c for n in range(min(8, len(partes)), 0, -1) if (c := finales.get(partes[-n:]))), ())
            miga = next(iter(caminos)) if len(caminos) == 1 else None
        if miga and miga not in out:
            out.append(miga)
    return out


def aplicar_migas(datos, migas_por_libro):
    """Regla de entrada: cada libro con migas de Amazon que casen con la tabla `migas` suma sus rutas a las del
    barrido; si tenía una heredada, la pierde y deja de estar en `heredadas`. Sin migas que casen, conserva lo que
    tenía. Devuelve unos datos nuevos (no toca los de entrada) con rutas, nombres y recuentos rehechos."""
    indice = datos.get('migas') or {}
    if not indice:
        return datos
    heredadas = set(datos.get('heredadas') or ())
    por_libro = {bid: [datos['rutas'][i] for i in idx] for bid, idx in datos['libros'].items()}
    con_migas = 0
    for bid, migas in migas_por_libro.items():
        nuevas = {t for m in migas or () if (t := ruta_de_miga(indice, m))}
        if not nuevas:
            continue
        con_migas += 1
        previas = [] if bid in heredadas else por_libro.get(bid, [])
        heredadas.discard(bid)
        por_libro[bid] = sin_prefijos({*previas, *nuevas})
    return _rehacer(datos, por_libro, heredadas, con_migas=con_migas)


def _rehacer(datos, por_libro, heredadas, **fuente):
    """Los datos con esas rutas por libro: rutas, nombres y recuentos rehechos."""
    usadas = sorted({r for rs in por_libro.values() for r in rs})
    pos = {r: i for i, r in enumerate(usadas)}
    vivos = valores_de(usadas)
    nombres = {k: {v: n for v, n in sorted({**(datos.get('migas_nombres') or {}).get(k, {}), **datos['nombres'].get(k, {})}.items()) if v in vivos[k]}
               for k in ('tipo', 'gen', 'sub')}
    fuente = {**datos.get('fuente', {}), **fuente, 'heredadas': len(heredadas),
              'sin_ruta': max(0, datos.get('fuente', {}).get('libros', 0) - len(por_libro))}
    return {**datos, 'fuente': fuente, 'nombres': nombres, 'rutas': usadas, 'heredadas': sorted(heredadas),
            'libros': {bid: [pos[r] for r in rs] for bid, rs in sorted(por_libro.items())}}


def rutas_de_generos(generos, tabla):
    """Rutas de Amazon que corresponden a los géneros de antes de un libro (config/generos-a-amazon.json); [] si a ninguno."""
    for genero, ruta in tabla['primero']:
        if genero in generos:
            return [ruta]
    for grupo in ('generos', 'genericos'):
        if rutas := {r for g in generos for r in tabla[grupo].get(g, ())}:
            return sorted(rutas)
    return []


def aplicar_equivalencias(datos, generos_por_libro, tabla=None):
    """Ningún libro sin categoría (David, 24/12): los que no tienen ruta reciben la de sus géneros de antes y quedan en
    `heredadas`, así que la de Amazon la sustituye en cuanto llega. Va después de `aplicar_migas`."""
    tabla = tabla or json.loads(EQUIVALENCIAS.read_text(encoding='utf-8'))
    nuevas = {bid: rutas for bid, generos in generos_por_libro.items()
              if not datos['libros'].get(bid) and (rutas := rutas_de_generos(generos, tabla))}
    if not nuevas:
        return datos
    por_libro = {bid: [datos['rutas'][i] for i in idx] for bid, idx in datos['libros'].items()}
    return _rehacer(datos, {**por_libro, **nuevas}, set(datos.get('heredadas') or ()) | set(nuevas))


# Libros para niños que Amazon pone solo en categorías de adultos (24/12, decisión delegada por David: colección
# Triceratops en Hogar > Mascotas, «Enganchados al fútbol» en Deportes): además de su ruta de Amazon, que se conserva,
# reciben la del departamento infantil o juvenil de su grupo antiguo. Por regla, nunca por lista de ISBN.
TIPO_INFANTIL = 'infantil-y-juvenil'
RUTA_INFANTIL = {'infantil': f'infantil|||{TIPO_INFANTIL}', 'juvenil': f'juvenil|||{TIPO_INFANTIL}'}
NOMBRE_INFANTIL = {'infantil': 'Infantil', 'juvenil': 'Juvenil'}


def publico_infantil(grupo, edad=''):
    """'infantil' o 'juvenil' si nuestros datos dicen que el libro es para ese público; None si no.
    El indicio es el grupo antiguo (Infantil o Juvenil, de las categorías de la editorial). La edad recomendada o la
    colección solas no bastan: el 24/12 eran 39 libros de otros grupos y casi todos de adultos («A partir de 16/18
    años», guías sobre adolescentes). Una edad de adultos lo descarta aunque el grupo sea infantil."""
    if grupo not in RUTA_INFANTIL:
        return None
    edad = (edad or '').strip().casefold()
    if edad.startswith('adult') or ((m := re.match(r'a partir de (\d+)', edad)) and int(m.group(1)) >= 18):
        return None
    return grupo


def aplicar_infantil(datos, publico_por_libro):
    """Suma la ruta infantil o juvenil (RUTA_INFANTIL) a los libros de `publico_por_libro` ({id: 'infantil'|'juvenil'})
    que no tienen ninguna ruta de Infantil y juvenil; conservan las suyas y no pasan a `heredadas`. Los que ya tienen
    una ruta infantil, aunque sea de otro departamento, no cambian. Va después de `aplicar_equivalencias`."""
    rutas = datos['rutas']
    es_infantil = lambda i: 0 <= i < len(rutas) and rutas[i].split('|')[3:4] == [TIPO_INFANTIL]
    nuevos = {bid: RUTA_INFANTIL[p] for bid, p in publico_por_libro.items()
              if p in RUTA_INFANTIL and not any(es_infantil(i) for i in datos['libros'].get(bid, ()))}
    if not nuevos:
        return datos
    por_libro = {bid: [rutas[i] for i in idx if 0 <= i < len(rutas)] for bid, idx in datos['libros'].items()}
    for bid, ruta in nuevos.items():
        por_libro[bid] = [*por_libro.get(bid, []), ruta]
    tipos = {**NOMBRE_INFANTIL, **datos['nombres'].get('tipo', {})}
    return _rehacer({**datos, 'nombres': {**datos['nombres'], 'tipo': tipos}}, por_libro, set(datos.get('heredadas') or ()),
                    infantiles=len(nuevos))


# Cajones de Amazon que no dicen de qué trata el libro: van detrás de cualquier otra categoría suya.
VAGUE_GENRES = ('universitarios', 'sociedad', 'edad-sin-indicar')
VAGUE_SUBGENRES = ('desarrollo-y-cuestiones-personales-y-sociales', 'actividades-manualidades-y-juegos')


def ordenar(valores, principal=''):
    """Rutas de un libro ({grande, tipo, gen…}: listas de slugs) de la principal a la menos: el tipo y el género que más
    se repiten, con los cajones detrás. Una sola regla para la web y para los canales de Telegram y Discord.
    `principal` («comic-y-manga», «novela/historica»): la que va delante si coherencia_clasificacion lo ha decidido."""
    nivel = 1 + principal.count('/')
    count = {}
    for v in valores:
        for key in ((v['grande'][0],), (v['grande'][0], *v['tipo'][:1])):
            count[key] = count.get(key, 0) + 1
    return sorted(valores, key=lambda v: (bool(principal) and '/'.join((v['grande'][0], *v['tipo'][:1])[:nivel]) != principal,
                                          v['tipo'][:1] in [[x] for x in VAGUE_GENRES], -count[(v['grande'][0],)],
                                          -count[(v['grande'][0], *v['tipo'][:1])], not v['gen'],
                                          v['gen'][:1] in [[x] for x in VAGUE_SUBGENRES]))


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


def ficheros_tarjetas(actual):
    """Rotados (del más viejo al más nuevo) y después el actual, si existen. Vive aquí y no en amazon_barrido para
    que el builder del catálogo, que importa este módulo, no arrastre el barrido de Amazon a sus FUENTES."""
    actual = Path(actual)
    rotados = sorted(actual.parent.glob(f'{actual.stem}-*{actual.suffix}'))
    return rotados + ([actual] if actual.exists() else [])


def lineas_tarjetas(tarjetas):
    """Líneas de tarjetas.jsonl y de sus rotados (tarjetas-SELLO.jsonl, barrido continuo), del más viejo al actual."""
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
    aprendidos, heredadas = 0, []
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
            heredadas.append(b['id'])
            aprendidos += 1

    usadas = sorted({r for rs in asignadas.values() for r in rs})
    indice = {r: i for i, r in enumerate(usadas)}
    vivos = valores_de(usadas)
    migas, migas_nombres = indice_migas(rutas)
    datos = {
        'schema_version': 2,
        'generado': site_today().isoformat(),
        'fuente': {'tarjetas': total, 'nodos': len(arbol), 'libros': len(libros), 'casados': len(asignadas) - aprendidos,
                   'aprendidos': aprendidos, 'sin_ruta': len(libros) - len(asignadas)},
        'nombres': {k: {v: n for v, n in sorted(getattr(rutas, k).nombres.items()) if v in vivos[k]} for k in ('tipo', 'gen', 'sub')},
        'grandes': [list(g) for g in rutas.grandes],
        'rutas': usadas,
        'libros': {i: [indice[r] for r in rs] for i, rs in sorted(asignadas.items())},
        'heredadas': sorted(heredadas),
        'migas': migas,
        'migas_nombres': migas_nombres,
    }
    datos = aplicar_migas(datos, {b['id']: b.get('categorias_amazon') for b in libros if b.get('categorias_amazon')})
    # En `migas_nombres` solo lo que no está ya en `nombres` (aplicar_migas junta los dos).
    datos['migas_nombres'] = {k: {v: n for v, n in migas_nombres[k].items() if v not in datos['nombres'][k]} for k in migas_nombres}
    return datos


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
    print(f"{a.salida.name}: {f['casados']} casados + {f['con_migas']} con migas + {f['heredadas']} heredadas de "
          f"{f['libros']} libros ({f['sin_ruta']} sin ruta); {len(datos['rutas'])} rutas; tarjetas {f['tarjetas']}")


if __name__ == '__main__':
    main()
