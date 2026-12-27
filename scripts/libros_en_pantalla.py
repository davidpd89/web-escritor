#!/usr/bin/env python3
"""Qué libros del catálogo tienen película, serie o banda sonora en Amazon España → data/reading-pantalla.json.

  python scripts/libros_en_pantalla.py [--max N] [--dias 30]

1. Wikidata (por el espejo QLever; la consulta oficial va a una petición por minuto) dice qué película o serie «está
   basada en» qué obra y quién la escribió.
2. Se cruza con el catálogo por título Y autor: solo por título casarían obras distintas con el mismo nombre.
3. Se busca cada título en Prime Video y en la música de Amazon. Un resultado solo vale si es de Prime Video y coinciden
   título y año con una adaptación conocida; Amazon rellena con otras películas y con libros cuando no la tiene.

Lo buscado se guarda por título con su fecha y no se repite hasta pasados `--dias`. Si Amazon frena (503 o página
corta) se espera cada vez más; al tercer freno seguido la pasada para, conserva lo hecho y la siguiente continúa.
"""
import argparse
import glob
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
SALIDA = RAIZ / 'data/reading-pantalla.json'
CACHE = RAIZ / '.local/pantalla-busquedas.json'
WIKIDATA = RAIZ / '.local/pantalla-wikidata.json'
QLEVER = 'https://qlever.dev/api/wikidata?'
PREFIJOS = ('PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
            'PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> ')
SERIES = {'Q5398426', 'Q1259759', 'Q581714', 'Q63952888', 'Q117467246'}
TIPOS = sorted(SERIES | {'Q11424', 'Q24862', 'Q506240', 'Q202866', 'Q29168811', 'Q93204', 'Q229390'})
ARTICULO = re.compile(r'^(el|la|los|las|un|una|the|a|an) ')
PAUSA = 7
ESPERAS = (120, 420)  # segundos tras el primer y el segundo freno seguidos de Amazon
TITULOS_POR_OBRA = 4


def norm(texto):
    texto = unicodedata.normalize('NFKD', re.sub(r'\([^)]*\)', ' ', str(texto or ''))).encode('ascii', 'ignore').decode().lower()
    return ARTICULO.sub('', ' '.join(re.findall(r'[a-z0-9]+', texto)))


def claves(titulo):
    """Las formas en que el título de una edición puede nombrar la obra: entero, sin subtítulo y sin número de tomo."""
    formas = {norm(titulo), norm(titulo.split(':')[0]), norm(re.split(r' [-–|/] ', titulo)[0])}
    return {f for f in formas | {re.sub(r' \d+$', '', f) for f in formas} if len(f) > 2}


def mismo_autor(uno, otro):
    a, b = set(norm(uno).split()), set(norm(otro).split())
    return min(len(a), len(b)) > 1 and (a <= b or b <= a)


def consulta(cuerpo, intentos=12):
    """Filas de Wikidata. QLever reparte 600 s de consulta por hora y al agotarlos dice cuánto esperar: se espera eso."""
    peticion = urllib.request.Request(QLEVER + urllib.parse.urlencode({'query': PREFIJOS + cuerpo}),
                                      headers={'User-Agent': 'catalogo-libros/1.0', 'Accept': 'application/sparql-results+json'})
    for intento in range(1, intentos + 1):
        try:
            with urllib.request.urlopen(peticion, timeout=120) as respuesta:
                filas = json.load(respuesta)['results']['bindings']
            return [{k: v['value'].rsplit('/entity/', 1)[-1] for k, v in fila.items()} for fila in filas]
        except urllib.error.HTTPError as exc:
            espera = exc.headers.get('Retry-After') or ''
            if exc.code != 429 or intento == intentos or not espera.isdigit():
                raise
            print(f'QLever pide esperar {espera} s', flush=True)
            time.sleep(int(espera) + 5)


def filas_wikidata(dias):
    """{relación, autores, títulos y fechas}. Cada consulta se guarda al llegar: si el cupo se agota no se repiten todas."""
    guardado = json.loads(WIKIDATA.read_text(encoding='utf-8')) if WIKIDATA.is_file() else {}
    limite = (date.today() - timedelta(days=dias)).isoformat()
    pieza = '?f wdt:P31 ?tipo ; wdt:P144 ?w . VALUES ?tipo { ' + ' '.join('wd:' + t for t in TIPOS) + ' } '
    idiomas = 'FILTER(LANG(?l)="es" || LANG(?l)="en")'
    consultas = {
        'relacion': 'SELECT DISTINCT ?f ?tipo ?w WHERE { ' + pieza + '}',
        'autores': 'SELECT DISTINCT ?w ?l WHERE { ' + pieza + '?w wdt:P50 ?a . ?a rdfs:label ?l . FILTER(LANG(?l)="es") }',
        'obras': 'SELECT DISTINCT ?w ?l WHERE { ' + pieza + '?w rdfs:label ?l . ' + idiomas + ' }',
        'titulos': 'SELECT DISTINCT ?f ?l (LANG(?l) AS ?i) WHERE { ' + pieza + '?f rdfs:label ?l . ' + idiomas + ' }',
        'estrenos': 'SELECT DISTINCT ?f ?l WHERE { ' + pieza + '?f wdt:P577 ?l . }',
        'inicios': 'SELECT DISTINCT ?f ?l WHERE { ' + pieza + '?f wdt:P580 ?l . }',
    }
    WIKIDATA.parent.mkdir(parents=True, exist_ok=True)
    for nombre, cuerpo in consultas.items():
        if guardado.get(nombre, {}).get('fecha', '') < limite:
            guardado[nombre] = {'fecha': date.today().isoformat(), 'filas': consulta(cuerpo)}
            WIKIDATA.write_text(json.dumps(guardado, ensure_ascii=False), encoding='utf-8')
            print(nombre, len(guardado[nombre]['filas']), flush=True)
    return {nombre: guardado[nombre]['filas'] for nombre in consultas}


def adaptaciones(filas):
    """{obra: {'titulos', 'autores', 'piezas': {id: {'titulos', 'anios', 'serie'}}}}"""
    piezas = {}
    obras = defaultdict(lambda: {'titulos': set(), 'autores': set(), 'piezas': {}})
    for f in filas['relacion']:
        pieza = piezas.setdefault(f['f'], {'titulos': {}, 'anios': set(), 'serie': False})
        pieza['serie'] |= f['tipo'] in SERIES
        obras[f['w']]['piezas'][f['f']] = pieza
    for f in filas['autores']:
        if f['w'] in obras:
            obras[f['w']]['autores'].add(f['l'])
    for f in filas['obras']:
        if f['w'] in obras:
            obras[f['w']]['titulos'].add(norm(f['l']))
    for f in filas['titulos']:
        if f['f'] in piezas:
            piezas[f['f']]['titulos'][f['i']] = f['l']
    for f in filas['estrenos'] + filas['inicios']:
        if f['l'][:4].isdigit() and f['f'] in piezas:
            piezas[f['f']]['anios'].add(int(f['l'][:4]))
    for obra in obras.values():
        obra['titulos'] |= {norm(p['titulos'].get('es')) for p in obra['piezas'].values()}
        obra['titulos'].discard('')
    return {k: o for k, o in obras.items() if o['autores']}


def cruce(obras):
    """{id de libro: [obras]} de los libros que están en la web. Deja en obra['libro'] los títulos con los que casó."""
    import portada_provisional
    indice = defaultdict(set)
    for clave, obra in obras.items():
        for titulo in obra['titulos']:
            indice[titulo].add(clave)
    salida = {}
    for fichero in sorted(glob.glob(str(RAIZ / 'data/reading-catalogue/libros/*.json'))):
        for libro in json.loads(Path(fichero).read_text(encoding='utf-8')):
            if not portada_provisional.en_la_web(libro):
                continue
            halladas = set()
            for titulo in claves(libro['titulo']):
                for o in indice.get(titulo, ()):
                    if any(mismo_autor(a, b) for a in libro.get('autores') or [] for b in obras[o]['autores']):
                        halladas.add(o)
                        obras[o].setdefault('libro', set()).add(titulo)
            if halladas:
                salida[libro['id']] = sorted(halladas)
    return salida


class Frenado(Exception):
    """Amazon pide captcha o corta."""


def pagina(texto, indice):
    from reading_amazon_market import fetch_amazon_page
    try:
        cuerpo = fetch_amazon_page('https://www.amazon.es/s?' + urllib.parse.urlencode({'k': texto, 'i': indice}))
    except OSError as exc:
        raise Frenado(f'{texto}: {exc}') from exc
    if 's-search-results' not in cuerpo and 'data-asin' not in cuerpo:
        raise Frenado(f'{texto}: respuesta sin resultados ({len(cuerpo)} bytes)')
    return cuerpo


def resultados(cuerpo):
    """[(asin, título, texto)] de cada resultado de la búsqueda."""
    trozos = re.split(r'(?=<div[^>]*\bdata-asin="B[0-9A-Z]{9}"[^>]*\bdata-component-type="s-search-result")', cuerpo)
    if len(trozos) == 1:
        trozos = re.split(r'(?=<div[^>]*\bdata-asin="B[0-9A-Z]{9}")', cuerpo)
    salida = []
    for trozo in trozos[1:]:
        asin = re.search(r'data-asin="(B[0-9A-Z]{9})"', trozo).group(1)
        titulo = re.search(r'<h2[^>]*>(.*?)</h2>', trozo, re.S)
        limpio = re.sub(r'<(script|style)\b.*?</\1>', ' ', trozo, flags=re.S)
        texto = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', limpio)).split())
        if titulo:
            salida.append((asin, ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', titulo.group(1))).split()), texto))
    return salida


def leer_video(cuerpo):
    salida = []
    for asin, titulo, texto in resultados(cuerpo):
        if 'Prime Video' not in texto or re.search(r'Tapa (blanda|dura)|Versión Kindle|DVD|Blu-ray', texto[:400]):
            continue
        anio = re.search(r'\b((?:18|19|20)\d\d)\b', texto[texto.find(titulo) + len(titulo):][:60])
        salida.append({'asin': asin, 'titulo': titulo, 'anio': int(anio.group(1)) if anio else None,
                       'prime': bool(re.search(r'0,00 ?€ con una suscripción a Prime|Incluido con Prime', texto))})
    return salida


def leer_musica(cuerpo):
    return [{'asin': a, 'titulo': t} for a, t, texto in resultados(cuerpo)
            if 'Música MP3' in texto and re.search(r'soundtrack|banda sonora|music from|original score|bso\b', t, re.I)]


TEMPORADA = re.compile(r'\s*[-–:,(]*\s*(?:temporada|season|miniserie|la serie|serie completa)\b.*$', re.I)


def casa_video(hallado, pieza, titulos_obra=()):
    """Mismo título que la adaptación, o que la propia obra («Un cuento de Navidad», 1984), y su año."""
    titulos = ({norm(t) for t in pieza['titulos'].values()} | set(titulos_obra)) - {''}
    if norm(TEMPORADA.sub('', hallado['titulo'])) not in titulos or not hallado['anio'] or not pieza['anios']:
        return False
    if pieza['serie']:
        return min(pieza['anios']) - 1 <= hallado['anio'] <= max(pieza['anios']) + 12
    return any(abs(hallado['anio'] - a) <= 1 for a in pieza['anios'])


def casa_musica(hallado, pieza):
    antes = re.split(r'[(\[:]|\s[-–]\s|original|soundtrack|banda sonora|music from', hallado['titulo'], maxsplit=1, flags=re.I)[0]
    return norm(antes) in {norm(t) for t in pieza['titulos'].values()} - {''}


def titulos_a_buscar(obra):
    """El título del libro y los de sus adaptaciones, los más repetidos y recientes primero."""
    peso, forma = defaultdict(lambda: [0, 0]), {}
    for pieza in obra['piezas'].values():
        titulo = pieza['titulos'].get('es') or pieza['titulos'].get('en')
        if titulo and pieza['anios']:
            clave = norm(titulo)
            forma.setdefault(clave, titulo)
            peso[clave][0] += 1
            peso[clave][1] = max(peso[clave][1], *pieza['anios'])
    propios = sorted(obra.get('libro', ()), key=len)[:2]
    otros = sorted((c for c in peso if c not in propios), key=lambda c: peso[c], reverse=True)
    return propios + [forma[c] for c in otros[:TITULOS_POR_OBRA - 1]]


def buscar(obras, usadas, maximo, dias):
    cache = json.loads(CACHE.read_text(encoding='utf-8')) if CACHE.is_file() else {}
    limite = (date.today() - timedelta(days=dias)).isoformat()
    pendientes = []
    for clave in usadas:
        for titulo in titulos_a_buscar(obras[clave]):
            pendientes.append(('v:' + norm(titulo), titulo, 'instant-video', leer_video))
        originales = [p['titulos'].get('en') or p['titulos'].get('es') for p in
                      sorted(obras[clave]['piezas'].values(), key=lambda p: max(p['anios'] or {0}), reverse=True)]
        for titulo in list(dict.fromkeys(t for t in originales if t))[:2]:
            pendientes.append(('m:' + norm(titulo), titulo + ' soundtrack', 'digital-music', leer_musica))
    vistas = set()
    pendientes = [p for p in pendientes if not (p[0] in vistas or vistas.add(p[0]))
                  and cache.get(p[0], {}).get('fecha', '') < limite]
    # El vídeo va primero: es lo que tienen casi todas las obras; la música solo unas pocas.
    pendientes.sort(key=lambda p: p[2] != 'instant-video')
    print(f'por buscar {len(pendientes)}', flush=True)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    hoy = date.today().isoformat()
    for i, (clave, texto, indice, lector) in enumerate(pendientes[:maximo], 1):
        for espera in (*ESPERAS, None):
            try:
                cache[clave] = {'fecha': hoy, 'r': lector(pagina(texto, indice))}
                break
            except Frenado as exc:
                print(f'{i}: Amazon frena ({exc}); ' + (f'espero {espera} s' if espera is not None else 'paro'), flush=True)
                if espera is not None:
                    time.sleep(espera)
        if clave not in cache or cache[clave]['fecha'] != hoy:
            print(f'::warning::Pasada parada en {i} de {len(pendientes)}; la siguiente continúa', flush=True)
            break
        if i % 10 == 0:
            CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding='utf-8')
            print(i, 'buscados', flush=True)
        time.sleep(PAUSA)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding='utf-8')
    return cache


def por_obra(obra, cache):
    video, musica = {}, {}
    todos = sorted({norm(t) for p in obra['piezas'].values() for t in p['titulos'].values()} | obra.get('libro', set()))
    palabras = {p for t in obra['titulos'] for p in t.split() if len(p) > 3}
    for clave in todos:
        for hallado in cache.get('v:' + clave, {}).get('r', ()):
            pieza = next((p for p in obra['piezas'].values() if casa_video(hallado, p, obra['titulos'])), None)
            if pieza:
                video[hallado['asin']] = {**hallado, 'serie': pieza['serie'], 'visto': cache['v:' + clave]['fecha']}
        for hallado in cache.get('m:' + clave, {}).get('r', ()):
            if any(casa_musica(hallado, p) for p in obra['piezas'].values()):
                musica[hallado['asin']] = {**hallado, 'visto': cache['m:' + clave]['fecha']}
    # Primero las incluidas con Prime; entre ellas, la que se llama como el libro («Donkey Xote» no abre la del Quijote).
    orden = sorted(video.values(), key=lambda v: (v['prime'], norm(v['titulo']) in obra['titulos'],
                                                  bool(palabras & set(norm(v['titulo']).split())), v['anio']), reverse=True)
    return {k: v for k, v in (('video', orden[:4]), ('musica', list(musica.values())[:2])) if v}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('--max', type=int, default=2000)
    ap.add_argument('--dias', type=int, default=30)
    args = ap.parse_args()
    obras = adaptaciones(filas_wikidata(args.dias))
    libros = cruce(obras)
    usadas = sorted({o for v in libros.values() for o in v})
    print(f'{len(obras)} obras adaptadas; {len(libros)} libros del catálogo, {len(usadas)} obras', flush=True)
    cache = buscar(obras, usadas, args.max, args.dias)
    fichas = {o: f for o in usadas if (f := por_obra(obras[o], cache))}
    asignados = {i: [o for o in v if o in fichas] for i, v in libros.items()}
    asignados = {i: v for i, v in sorted(asignados.items()) if v}
    SALIDA.write_text(json.dumps({'obras': fichas, 'libros': asignados}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    print(f'{len(asignados)} libros con algo en Amazon; vídeo {sum("video" in f for f in fichas.values())} obras, '
          f'música {sum("musica" in f for f in fichas.values())}')


if __name__ == '__main__':
    main()
