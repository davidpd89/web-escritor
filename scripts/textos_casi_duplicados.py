"""Textos casi duplicados e intercambiables entre fichas (shingles de palabras, Jaccard y MinHash/LSH).

Dos medidas, ambas locales y sin red:
  * copia literal: shingles del texto tal cual (`shingles`, `parejas_parecidas`, Jaccard exacto).
  * intercambiabilidad (tarea 4 del plan D4): se anonimiza cada bloque (título, autores, editorial, títulos
    enlazados, nombres propios, cifras y citas) y se compara con los bloques del MISMO módulo. Si dos bloques
    anonimizados se parecen mucho, el texto sirve para cualquier libro: no aporta nada propio de la ficha.

Con ~28 000 fichas por módulo no se compara todo con todo: firmas MinHash (numpy) y LSH por bandas dan las
parejas candidatas; la similitud de la firma estima el Jaccard y el exacto se calcula solo en los pares que se
informan.

La puerta de la publicación (`aviso_publicacion`, llamada desde reading-texts.py) va en modo AVISO: imprime los
bloques nuevos intercambiables y nunca bloquea hasta calibrar el umbral con la muestra clasificada a mano.

Uso:
  python scripts/textos_casi_duplicados.py [--json informe.json] [--md informe.md]
                                           [--muestra pares.csv] [--n-muestra 200] [--k 4]
"""
import argparse
import csv
import glob
import hashlib
import json
import random
import re
import sys
import tempfile
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

K_ANON = 4           # palabras por shingle en los textos anonimizados (bloques de ~45 palabras)
PERMUTACIONES = 64   # longitud de la firma MinHash
BANDAS = 16          # 16 bandas x 4 filas: una pareja con Jaccard 0,5 es candidata con prob. ~0,64; con 0,7, ~0,99
VENTANA = 8          # en un cubo LSH grande cada bloque se compara con los VENTANA siguientes (evita O(n^2))
UMBRAL_AVISO = 0.8   # provisional: se calibra con la muestra clasificada a mano antes de bloquear nada
TRAMOS = (0.3, 0.5, 0.7, 0.8, 0.9)
MARCA = 'np'         # un nombre propio, título o autor anonimizado
CIFRA = 'num'


def shingles(texto, k=5):
    """Conjunto de k-gramas de palabras (minusculas, sin signos). Un texto mas corto que k da un solo shingle."""
    palabras = re.findall(r'\w+', str(texto or '').lower())
    if not palabras:
        return set()
    return {' '.join(palabras[i:i + k]) for i in range(max(1, len(palabras) - k + 1))}


def jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def parejas_parecidas(items, umbral=0.5, k=5):
    """items: iterable de (id, texto). Devuelve ([(a, b, jaccard)], textos_comparados). Indice invertido: sin O(n^2)."""
    conj = {i: shingles(t, k) for i, t in items}
    conj = {i: s for i, s in conj.items() if s}
    indice = defaultdict(list)
    salida = []
    for i, s in conj.items():
        comunes = Counter()
        for h in s:
            for j in indice[h]:
                comunes[j] += 1
        for j, c in comunes.items():
            union = len(s) + len(conj[j]) - c
            if union and c / union >= umbral:
                salida.append((j, i, round(c / union, 3)))
        for h in s:
            indice[h].append(i)
    return sorted(salida, key=lambda p: -p[2]), len(conj)


# --- Anonimización ---------------------------------------------------------------------------------------------

_CITA = re.compile(r'«[^»]{1,200}»|“[^”]{1,200}”|"[^"]{1,200}"')
_NUMERO = re.compile(r'\d+(?:[.,]\d+)*')
_PALABRA = re.compile(r'\w+(?:[-\'’]\w+)*')
_PARTICULAS = {'de', 'del', 'la', 'las', 'los', 'y', 'e', 'i', 'van', 'von', 'der', 'da', 'das', 'do', 'dos', 'di', 'le'}
_ABRE_FRASE = set('.!?:;¡¿(«"\n')


def _es_palabra(c):
    return c.isalnum() or c == '_'


def _sustituir(texto, forma, marca):
    """Cambia `forma` (sin distinguir mayúsculas y como palabra entera) por `marca`. Sin regex: compilar un patrón
    por nombre costaba ~1 ms y son ~90 000 bloques."""
    bajo, f = texto.lower(), forma.lower()
    if len(bajo) != len(texto):   # minúsculas de otra longitud (raro): camino lento
        return re.sub(r'(?<!\w)' + re.escape(forma) + r'(?!\w)', marca, texto, flags=re.IGNORECASE)
    trozos, desde, i = [], 0, bajo.find(f)
    while i >= 0:
        fin = i + len(f)
        if (i == 0 or not _es_palabra(bajo[i - 1])) and (fin == len(bajo) or not _es_palabra(bajo[fin])):
            trozos += [texto[desde:i], marca]
            desde = fin
        i = bajo.find(f, max(i + 1, desde))
    return ''.join(trozos) + texto[desde:]


def _abre_frase(texto, pos):
    """La palabra que empieza en `pos` abre frase: antes solo hay espacios y un signo de puntuación o de apertura."""
    j = pos - 1
    while j >= 0 and texto[j].isspace():
        if texto[j] == '\n':
            return True
        j -= 1
    return j < 0 or texto[j] in _ABRE_FRASE


def plegar(texto):
    """Minúsculas y sin tildes (la ñ se queda en n): «Canción» y «cancion» son la misma palabra."""
    base = unicodedata.normalize('NFKD', str(texto or '').lower())
    return ''.join(c for c in base if not unicodedata.combining(c))


def _formas(nombre):
    """Formas con que un título o un autor aparece en el texto: entero, antes de «:» o «(», y cada apellido."""
    nombre = str(nombre or '').strip()
    if not nombre:
        return set()
    formas = {nombre, re.split(r'\s*[:(\-–—]\s*', nombre)[0]}
    return {f.strip() for f in formas if len(f.strip()) >= 3}


def nombres_de(libro):
    """Formas propias de un libro del catálogo: título, autores (y sus palabras con mayúscula) y editorial."""
    formas = set(_formas(libro.get('titulo')))
    autores = libro.get('autores') or []
    if isinstance(autores, str):
        autores = [autores]
    for autor in autores:
        formas |= _formas(autor)
        formas |= {p for p in re.findall(r'\w[\w.\'’-]+', str(autor)) if len(p) >= 3 and p[0].isupper()}
    formas |= _formas(libro.get('editorial'))
    return formas


def anonimizar(texto, nombres=()):
    """Cambia por marcas lo que es propio de un libro: los `nombres` dados (título, autores, editorial, títulos de los
    libros enlazados), las citas entre comillas, las palabras con mayúscula que no abren frase y las cifras. Una tira
    seguida de marcas cuenta como una sola: «Gabriel García Márquez» y «Cervantes» dejan el mismo hueco."""
    texto = str(texto or '')
    bajo = texto.lower()
    for forma in sorted({n for n in nombres if n and n.lower() in bajo}, key=len, reverse=True):
        texto = _sustituir(texto, forma, f' {MARCA.upper()} ')
    texto = _CITA.sub(lambda _m: f' {MARCA.upper()} ', texto)
    texto = _NUMERO.sub(lambda _m: f' {CIFRA.upper()} ', texto)
    salida = []
    for m in _PALABRA.finditer(texto):
        palabra = m.group(0)
        inicio_frase = not salida or _abre_frase(texto, m.start())
        if palabra in (MARCA.upper(), CIFRA.upper()):
            salida.append(palabra.lower())
        elif palabra[0].isupper() and not inicio_frase:
            salida.append(MARCA)
        else:
            salida.append(plegar(palabra))
    colapsada = []
    for p in salida:
        if p == MARCA and colapsada[-1:] == [MARCA]:
            continue
        if p == MARCA and colapsada[-2:-1] == [MARCA] and colapsada[-1] in _PARTICULAS:
            colapsada.pop()        # «Pere Vidal i Soler», «Historia de Roma»: un solo hueco
            continue
        colapsada.append(p)
    return ' '.join(colapsada)


def shingles_anonimos(texto_anonimo, k=K_ANON):
    palabras = texto_anonimo.split()
    if not palabras:
        return set()
    return {' '.join(palabras[i:i + k]) for i in range(max(1, len(palabras) - k + 1))}


# --- MinHash y LSH ---------------------------------------------------------------------------------------------

def _np():
    import numpy  # noqa: PLC0415 - ya instalado en el repo; solo lo pide el análisis en masa
    return numpy


def _semillas(np, n=PERMUTACIONES):
    return np.random.default_rng(20261223).integers(1, 2 ** 63 - 1, size=n, dtype=np.uint64)


def firmas(conjuntos, n=PERMUTACIONES):
    """Firma MinHash (n enteros sin signo) de cada conjunto de shingles. Mismo texto, misma firma en cada ejecución
    (hash blake2b del shingle y semillas fijas). Devuelve una matriz numpy (len(conjuntos), n)."""
    np = _np()
    semillas = _semillas(np, n)
    cache = {}
    salida = np.full((len(conjuntos), n), np.iinfo(np.uint64).max, dtype=np.uint64)
    c1, c2 = np.uint64(0xBF58476D1CE4E5B9), np.uint64(0x94D049BB133111EB)
    s30, s27, s31 = np.uint64(30), np.uint64(27), np.uint64(31)
    with np.errstate(over='ignore'):
        for i, conj in enumerate(conjuntos):
            if not conj:
                continue
            hs = []
            for s in conj:
                h = cache.get(s)
                if h is None:
                    h = cache[s] = int.from_bytes(hashlib.blake2b(s.encode('utf-8'), digest_size=8).digest(), 'little')
                hs.append(h)
            x = np.array(hs, dtype=np.uint64)[:, None] ^ semillas[None, :]
            x = (x ^ (x >> s30)) * c1           # mezcla splitmix64: una permutación distinta por semilla
            x = (x ^ (x >> s27)) * c2
            x ^= x >> s31
            salida[i] = x.min(axis=0)
    return salida


def similitud_firmas(fa, fb):
    """Jaccard estimado: fracción de posiciones iguales de las firmas (vectorizado por filas)."""
    return (fa == fb).mean(axis=-1)


def candidatas(sig, vacios=(), bandas=BANDAS, ventana=VENTANA):
    """Parejas (i, j) con i < j que comparten alguna banda de la firma. En un cubo con muchos bloques (plantilla
    repetida) cada uno se compara solo con los `ventana` siguientes: basta para su vecino más parecido."""
    np = _np()
    filas = sig.shape[1] // bandas
    vacios = set(vacios)
    pares = set()
    for b in range(bandas):
        cubos = defaultdict(list)
        trozo = np.ascontiguousarray(sig[:, b * filas:(b + 1) * filas])
        for i in range(sig.shape[0]):
            if i not in vacios:
                cubos[trozo[i].tobytes()].append(i)
        for miembros in cubos.values():
            for x, i in enumerate(miembros):
                for j in miembros[x + 1:x + 1 + ventana]:
                    pares.add((i, j))
    return pares


# --- Carga -----------------------------------------------------------------------------------------------------

def cargar_sinopsis(raiz=ROOT):
    items = []
    for f in sorted(glob.glob(str(Path(raiz) / 'data/reading-catalogue/libros/*.json'))):
        for b in json.loads(Path(f).read_text(encoding='utf-8')):
            if b.get('estado') == 'publicado':
                texto = b.get('sinopsis_completa') or b.get('sinopsis_breve') or ''
                if texto:
                    items.append((b['id'], texto))
    return items


def cargar_bloques(raiz=ROOT):
    grupos = defaultdict(list)
    for f in sorted(glob.glob(str(Path(raiz) / 'data/reading-texts/*.json'))):
        d = json.loads(Path(f).read_text(encoding='utf-8'))
        for b in d.get('bloques', []):
            grupos[b.get('modulo', '?')].append((d['id'], b.get('texto', '')))
    return grupos


def cargar_catalogo(raiz=ROOT):
    """id -> libro (título, autores, editorial) de todos los libros del catálogo, publicados o no."""
    libros = {}
    for f in sorted(glob.glob(str(Path(raiz) / 'data/reading-catalogue/libros/*.json'))):
        for b in json.loads(Path(f).read_text(encoding='utf-8')):
            if isinstance(b, dict) and b.get('id'):
                libros[b['id']] = {k: b.get(k) for k in ('titulo', 'autores', 'editorial')}
    return libros


def bloques_anonimos(registros, catalogo):
    """registros: iterable de dicts de data/reading-texts. Devuelve {modulo: [(id, texto, anonimo)]}."""
    grupos = defaultdict(list)
    for d in registros:
        ident = d.get('id')
        propios = nombres_de(catalogo.get(ident) or {})
        for b in d.get('bloques') or []:
            if not isinstance(b, dict) or not isinstance(b.get('texto'), str):
                continue
            nombres = set(propios)
            for enlazado in b.get('enlaces') or []:
                nombres |= nombres_de(catalogo.get(enlazado) or {})
            grupos[b.get('modulo', '?')].append((ident, b['texto'], anonimizar(b['texto'], nombres)))
    return grupos


def leer_registros(raiz=ROOT):
    for f in sorted(glob.glob(str(Path(raiz) / 'data/reading-texts/*.json'))):
        try:
            yield json.loads(Path(f).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue


# --- Análisis --------------------------------------------------------------------------------------------------

def analizar_modulo(filas, k=K_ANON, top=20, azar=2000):
    """filas: [(id, texto, anonimo)]. Devuelve el vecino más parecido de cada bloque (Jaccard estimado), la
    distribución, una línea base con parejas al azar y los `top` pares más parecidos (Jaccard exacto anonimizado
    y literal). Los pares se dan como índices en `filas`."""
    np = _np()
    conj = [shingles_anonimos(a, k) for _i, _t, a in filas]
    vacios = [i for i, c in enumerate(conj) if not c]
    sig = firmas(conj)
    pares = sorted(candidatas(sig, vacios))
    vecino = np.zeros(len(filas))
    estim = np.zeros(0)
    if pares:
        a = np.fromiter((p[0] for p in pares), dtype=np.int64, count=len(pares))
        b = np.fromiter((p[1] for p in pares), dtype=np.int64, count=len(pares))
        estim = np.concatenate([similitud_firmas(sig[a[x:x + 200000]], sig[b[x:x + 200000]])
                                for x in range(0, len(pares), 200000)])
        np.maximum.at(vecino, a, estim)
        np.maximum.at(vecino, b, estim)
    validos = [i for i in range(len(filas)) if conj[i]]
    rng = random.Random(len(filas))
    base = []
    if len(validos) > 1:
        for _ in range(azar):
            i, j = rng.sample(validos, 2)
            base.append(jaccard(conj[i], conj[j]))
    orden = np.argsort(-estim, kind='stable')[:top * 20] if len(estim) else []
    exactos = []
    for x in orden:
        i, j = pares[x]
        if filas[i][0] == filas[j][0]:
            continue
        literal = round(jaccard(shingles(filas[i][1], 5), shingles(filas[j][1], 5)), 3)
        exactos.append((round(jaccard(conj[i], conj[j]), 3), literal, i, j))
    # A igual Jaccard anonimizado, antes el que menos se parece literalmente: la plantilla con otros nombres es más
    # intercambiable que la copia literal (que ya ve `parejas_parecidas`).
    exactos.sort(key=lambda e: (-e[0], e[1], e[2], e[3]))
    mejores = [{'a': i, 'b': j, 'jaccard_anonimo': s, 'jaccard_literal': lit} for s, lit, i, j in exactos[:top]]
    con_texto = vecino[validos] if validos else np.zeros(0)
    tramos = Counter()
    for v in con_texto:
        tramos[sum(v >= t for t in TRAMOS)] += 1
    nombres_tramo = ['<0.3'] + [f'>={t}' for t in TRAMOS]
    return {
        'bloques': len(filas),
        'vacios': len(vacios),
        'parejas_candidatas': len(pares),
        'vecino_percentiles': {f'p{q}': round(float(np.percentile(con_texto, q)), 3) for q in (50, 75, 90, 95, 99)}
        if len(con_texto) else {},
        'vecino_tramos': {nombres_tramo[t]: tramos.get(t, 0) for t in range(len(nombres_tramo))},
        'azar_percentiles': {f'p{q}': round(float(np.percentile(base, q)), 3) for q in (50, 90, 99)} if base else {},
        'top': mejores,
        '_pares': pares,
        '_estim': estim,
    }


def muestra_estratificada(resultados, n=200, semilla=20261223):
    """`n` pares para clasificar a mano, repartidos por tramos de similitud estimada (≥0,3) y por módulo, sin
    repetir bloque. Devuelve [(modulo, i, j, estimada)]."""
    cortes = [(0.3, 0.5), (0.5, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)]
    rng = random.Random(semilla)
    por_tramo = defaultdict(list)
    for modulo, r in sorted(resultados.items()):
        for (i, j), e in zip(r['_pares'], r['_estim']):
            for t, (lo, hi) in enumerate(cortes):
                if lo <= e < hi:
                    por_tramo[t].append((modulo, i, j, round(float(e), 3)))
    salida, usados = [], set()
    cupo = n // len(cortes)
    for t in range(len(cortes)):
        lista = por_tramo[t]
        rng.shuffle(lista)
        modulos = sorted({m for m, *_ in lista})
        ronda = {m: [x for x in lista if x[0] == m] for m in modulos}
        elegidos = []
        while len(elegidos) < cupo and any(ronda.values()):
            for m in modulos:   # turno por módulo: los módulos pequeños también salen
                while ronda[m] and len(elegidos) < cupo:
                    modulo, i, j, e = ronda[m].pop()
                    if (modulo, i) in usados or (modulo, j) in usados:
                        continue
                    usados |= {(modulo, i), (modulo, j)}
                    elegidos.append((modulo, i, j, e))
                    break
        salida += elegidos
    return salida


def informe_markdown(resultados, grupos, segundos):
    lineas = ['| módulo | bloques | candidatas | vecino p50 | p90 | p99 | ≥0,7 | ≥0,8 | ≥0,9 | azar p50 | azar p99 |',
              '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for modulo, r in sorted(resultados.items(), key=lambda x: -x[1]['bloques']):
        vp, t, az = r['vecino_percentiles'], r['vecino_tramos'], r['azar_percentiles']
        n = max(1, r['bloques'] - r['vacios'])
        def pct(*claves):
            v = sum(t.get(c, 0) for c in claves)
            return f'{v} ({100 * v / n:.0f} %)'
        lineas.append(f"| {modulo} | {r['bloques']} | {r['parejas_candidatas']} | {vp.get('p50', '-')} | "
                      f"{vp.get('p90', '-')} | {vp.get('p99', '-')} | {pct('>=0.7', '>=0.8', '>=0.9')} | "
                      f"{pct('>=0.8', '>=0.9')} | {pct('>=0.9')} | {az.get('p50', '-')} | {az.get('p99', '-')} |")
    todos = []
    for modulo, r in resultados.items():
        for p in r['top']:
            todos.append((p['jaccard_anonimo'], modulo, p))
    todos.sort(key=lambda x: (-x[0], x[2]['jaccard_literal'], x[1]))
    def listar(pares, cuantos):
        vistos, salida = set(), []
        for s, modulo, p in pares:      # sin repetir bloque: un bloque muy genérico no copa la lista
            if len(salida) >= cuantos or (modulo, p['a']) in vistos or (modulo, p['b']) in vistos:
                continue
            vistos |= {(modulo, p['a']), (modulo, p['b'])}
            fa, fb = grupos[modulo][p['a']], grupos[modulo][p['b']]
            salida += [f"- **{modulo}** {s} ({p['jaccard_literal']}): `{fa[0]}` / `{fb[0]}`",
                       f"  - A: {fa[1][:220]}", f"  - B: {fb[1][:220]}"]
        return salida

    lineas += ['', '### 20 pares más parecidos (Jaccard de shingles anonimizados; literal entre paréntesis)', '']
    lineas += listar(todos, 20 * 3)
    lineas += ['', '### Los 3 más parecidos de cada módulo', '']
    for modulo in sorted(resultados, key=lambda m: -resultados[m]['bloques']):
        lineas += listar([x for x in todos if x[1] == modulo], 3 * 3)
    lineas += ['', f'Tiempo de análisis: {segundos:.0f} s.']
    return '\n'.join(lineas)


def analizar(raiz=ROOT, k=K_ANON):
    catalogo = cargar_catalogo(raiz)
    grupos = bloques_anonimos(leer_registros(raiz), catalogo)
    return grupos, {m: analizar_modulo(f, k) for m, f in grupos.items()}


# --- Puerta en la publicación (modo AVISO) ---------------------------------------------------------------------

def aviso_publicacion(raiz, nuevos, umbral=UMBRAL_AVISO, k=K_ANON, imprimir=print, maximo=10):
    """Bloques de las fichas `nuevos` (ids) cuyo vecino más parecido del mismo módulo, ya anonimizados, supera
    `umbral`. Solo avisa: devuelve la lista [(modulo, id, id_vecino, similitud)] y nunca bloquea la publicación
    (el umbral aún no está calibrado; ver .ci/textos-intercambiables-2026-12-23.md)."""
    nuevos = set(nuevos)
    if not nuevos:
        return []
    grupos = bloques_anonimos(leer_registros(raiz), cargar_catalogo(raiz))
    hallados = []
    for modulo, filas in sorted(grupos.items()):
        if not any(f[0] in nuevos for f in filas):
            continue
        conj = [shingles_anonimos(a, k) for _i, _t, a in filas]
        sig = firmas(conj)
        mejor = {}
        for i, j in candidatas(sig, [x for x, c in enumerate(conj) if not c]):
            if filas[i][0] == filas[j][0] or not (filas[i][0] in nuevos or filas[j][0] in nuevos):
                continue
            s = jaccard(conj[i], conj[j])
            for a, b in ((i, j), (j, i)):
                if filas[a][0] in nuevos and s >= umbral and s > mejor.get(a, (0, None))[0]:
                    mejor[a] = (s, b)
        hallados += [(modulo, filas[a][0], filas[b][0], round(s, 3)) for a, (s, b) in sorted(mejor.items())]
    if hallados:
        fichas = len({h[1] for h in hallados})
        imprimir(f'AVISO textos intercambiables (no bloquea): {len(hallados)} bloques de {fichas} fichas nuevas '
                 f'con Jaccard anonimizado >= {umbral} frente a otra ficha del mismo módulo', flush=True)
        for modulo, a, b, s in hallados[:maximo]:
            imprimir(f'  {modulo}: {a} ~ {b} ({s})', flush=True)
    return hallados


# --- CLI -------------------------------------------------------------------------------------------------------

def _acotar(ruta, *bases):
    """Ruta de argv dentro de una base permitida (Sonar S8707: ruta de argv sin acotar)."""
    real = Path(ruta).resolve()
    if any(real.is_relative_to(Path(b).resolve()) for b in bases):
        return real
    raise SystemExit(f'textos_casi_duplicados: {ruta} fuera del repo y del directorio temporal')


def escribir_muestra(ruta, muestra, grupos):
    with open(ruta, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['n', 'modulo', 'similitud_estimada', 'id_a', 'id_b', 'texto_a', 'texto_b',
                    'clase (intercambiable / distinto)', 'nota'])
        for n, (modulo, i, j, e) in enumerate(muestra, 1):
            a, b = grupos[modulo][i], grupos[modulo][j]
            w.writerow([n, modulo, e, a[0], b[0], a[1], b[1], '', ''])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--k', type=int, default=K_ANON)
    ap.add_argument('--json')
    ap.add_argument('--md')
    ap.add_argument('--muestra', help='CSV con pares para clasificar a mano')
    ap.add_argument('--n-muestra', type=int, default=200)
    ap.add_argument('--estricto', action='store_true', help=f'sale con 1 si algún bloque tiene vecino >= {UMBRAL_AVISO}')
    a = ap.parse_args(argv)
    inicio = time.time()
    grupos, resultados = analizar(ROOT, a.k)
    segundos = time.time() - inicio
    for modulo, r in sorted(resultados.items(), key=lambda x: -x[1]['bloques']):
        print(f"{modulo}: {r['bloques']} bloques, vecino {r['vecino_percentiles']}, tramos {r['vecino_tramos']}, "
              f"azar {r['azar_percentiles']}")
    bases = (ROOT, tempfile.gettempdir())
    if a.md:
        _acotar(a.md, *bases).write_text(informe_markdown(resultados, grupos, segundos) + '\n', encoding='utf-8')
    if a.json:
        limpio = {m: {k: v for k, v in r.items() if not k.startswith('_')} for m, r in resultados.items()}
        for m, r in limpio.items():
            r['top'] = [{**p, 'a': grupos[m][p['a']][0], 'b': grupos[m][p['b']][0]} for p in r['top']]
        _acotar(a.json, *bases).write_text(json.dumps(limpio, ensure_ascii=False, indent=1), encoding='utf-8')
    if a.muestra:
        escribir_muestra(_acotar(a.muestra, *bases), muestra_estratificada(resultados, a.n_muestra), grupos)
    altos = sum(r['vecino_tramos'].get('>=0.8', 0) + r['vecino_tramos'].get('>=0.9', 0) for r in resultados.values())
    return 1 if (a.estricto and altos) else 0


if __name__ == '__main__':
    sys.exit(main())
