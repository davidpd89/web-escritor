#!/usr/bin/env python3
"""Películas, series, documentales y bandas sonoras de los libros del catálogo → data/reading-pantalla.json.

Trabaja solo, dentro del lector diario de Amazon (scripts/reading-amazon-audit.py):
1. Wikidata, una vez al mes y en un hilo aparte (`refrescar_wikidata`), por el espejo QLever: qué se ha rodado a partir de
   qué obra, con dirección, reparto, duración y música.
2. Cruce con el catálogo por título Y autor. El título puede ser el del libro, el de la adaptación, el de la saga o el de
   otro tomo de ella: así aparece la serie que no se llama como el libro («Juego de tronos» en cada tomo de la saga).
3. Un turno de cada TURNO_CADA del lector (`Pantalla.turno`) busca un título en Prime Video o en la música de Amazon. Solo
   vale el resultado de Prime Video con el título y el año de una adaptación conocida; Amazon rellena con otras cosas.
4. Al publicar, `escribir` deja el fichero en el árbol y la PR de Amazon lo lleva a main. La ficha lo pinta extras_amazon.py.

  python scripts/libros_en_pantalla.py wikidata            # refresca lo de Wikidata ahora
  python scripts/libros_en_pantalla.py amazon [--max N]    # busca en Amazon con el Edge del lector, sin esperar a sus turnos
  python scripts/libros_en_pantalla.py escribir            # reúne lo que hay en data/reading-pantalla.json
"""
import argparse
import html
import json
import os
import random
import re
import sys
import threading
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
import obras_pantalla  # noqa: E402

DATOS = 'data/reading-pantalla.json'
LOCAL = RAIZ / '.local/reading-amazon-audit'  # el mismo estado que el lector: sobrevive a rehacer su worktree
QLEVER = 'https://qlever.dev/api/wikidata'
PREFIJOS = ('PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
            'PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> PREFIX wikibase: <http://wikiba.se/ontology#> '
            'PREFIX schema: <http://schema.org/> ')
TIPOS = {
    'Q11424': 'Película', 'Q229390': 'Película', 'Q506240': 'Telefilme', 'Q24862': 'Cortometraje',
    'Q202866': 'Película de animación', 'Q29168811': 'Película de animación', 'Q93204': 'Documental',
    'Q5398426': 'Serie', 'Q1259759': 'Miniserie', 'Q581714': 'Serie de animación', 'Q117467246': 'Serie de animación', 'Q63952888': 'Anime',
}
PRIORIDAD = ['Anime', 'Serie de animación', 'Miniserie', 'Película de animación', 'Telefilme', 'Documental', 'Cortometraje', 'Serie', 'Película']
SERIES = {'Serie', 'Miniserie', 'Serie de animación', 'Anime'}
ARTICULO = re.compile(r'^(el|la|los|las|un|una|the|a|an) ')
SEPARADOR = re.compile(r':| [-–|/] ')
WIKIDATA_DIAS = 30
AMAZON_DIAS = 30       # un título buscado no se repite hasta entonces: el catálogo de Prime cambia cada mes
PIEZAS_POR_OBRA = 8
BUSQUEDAS_POR_OBRA = 4
TURNO_CADA = 6
PAGINAS_PESTANA = 100


def norm(texto):
    texto = unicodedata.normalize('NFKD', re.sub(r'\([^)]*\)', ' ', str(texto or ''))).encode('ascii', 'ignore').decode().lower()
    return ARTICULO.sub('', ' '.join(re.findall(r'[a-z0-9]+', texto)))


# «El hobbit. Ilustrado por Alan Lee», «El hobbit. Edición especial con cantos decorados»: la coletilla es de la edición.
EDICION = re.compile(r'\s*[.,:;–-]\s+(?:(?:nueva|primera|segunda)\s+)?(?:edici[oó]n|ilustrad[oa]s?|ilustraciones|versi[oó]n|traducci[oó]n|texto)\b', re.I)


def claves(titulo):
    """Las formas en que el título de una edición puede nombrar la obra: entero, sin subtítulo, sin número de tomo y sin la
    saga delante («Los juegos del hambre 2 - En llamas»). El autor también tiene que casar."""
    trozos = SEPARADOR.split(titulo)
    formas = {norm(titulo), norm(trozos[-1]), norm(titulo.split(':')[0]), norm(re.split(r' [-–|/] ', titulo)[0]),
              norm(EDICION.split(titulo)[0])}
    return {f for f in formas | {re.sub(r' \d+$', '', f) for f in formas} if len(f) > 2}


def mismo_autor(uno, otro):
    a, b = set(norm(uno).split()), set(norm(otro).split())
    return min(len(a), len(b)) > 1 and (a <= b or b <= a)


def _leer(ruta, vacio):
    try:
        return json.loads(ruta.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return vacio


def _guardar(ruta, valor):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    nuevo = ruta.with_suffix('.nuevo')
    nuevo.write_text(json.dumps(valor, ensure_ascii=False), encoding='utf-8')
    nuevo.replace(ruta)


# --- Wikidata -------------------------------------------------------------------------------------------------------

def consulta(cuerpo, intentos=40):
    """Filas de Wikidata. QLever reparte 600 s de consulta por hora y al agotarlos dice cuánto esperar: se espera eso."""
    peticion = urllib.request.Request(QLEVER, data=urllib.parse.urlencode({'query': PREFIJOS + cuerpo}).encode(),
                                      headers={'User-Agent': 'catalogo-libros/1.0', 'Accept': 'application/sparql-results+json'})
    for intento in range(1, intentos + 1):
        try:
            with urllib.request.urlopen(peticion, timeout=180) as respuesta:
                filas = json.load(respuesta)['results']['bindings']
            return [{k: v['value'].rsplit('/entity/', 1)[-1] for k, v in fila.items()} for fila in filas]
        except urllib.error.HTTPError as exc:
            espera = exc.headers.get('Retry-After') or ''
            espera = espera if espera.isdigit() else '300'  # a veces rechaza sin decir cuánto
            if exc.code != 429 or intento == intentos:
                raise
            time.sleep(max(60, int(espera)) + 5)  # dice «7 s», pero a los 7 s sigue sin cupo (27/12)
    return []


_TIPO = '?f wdt:P31 ?tipo . VALUES ?tipo { ' + ' '.join('wd:' + t for t in TIPOS) + ' } '
_DE = _TIPO + '{ ?f wdt:P144 ?w } UNION { ?w wdt:P4969 ?f } '
# «mul» es el nombre común a todos los idiomas: Wikidata borra el español cuando es igual («Harry Potter», y muchos actores).
_IDIOMAS = 'FILTER(LANG(?l) IN ("es", "en", "mul"))'
CONSULTA_VERSION = 2  # al cambiar una consulta: lo guardado con la anterior se vuelve a pedir
CONSULTAS = {
    'relacion': 'SELECT DISTINCT ?f ?tipo ?w WHERE { ' + _DE + '}',
    'autores': 'SELECT DISTINCT ?w ?l WHERE { ' + _DE + '?w wdt:P50 ?a . ?a rdfs:label ?l . ' + _IDIOMAS + ' }',
    'nombres': 'SELECT DISTINCT ?w ?l (LANG(?l) AS ?i) WHERE { ' + _DE + '?w rdfs:label ?l . ' + _IDIOMAS + ' }',
    # Los tomos de una serie de libros adaptada: «Festín de cuervos» → «Canción de hielo y fuego».
    'tomos': 'SELECT DISTINCT ?w ?l WHERE { ' + _DE + '?t wdt:P179 ?w ; rdfs:label ?l . ' + _IDIOMAS + ' }',
    # Qué obra adaptada es tomo de qué serie: «El retorno del Rey» → «El Señor de los Anillos», aunque su libro suelto no esté.
    'partes': 'SELECT DISTINCT ?w ?s WHERE { ' + _DE + '?w wdt:P179 ?s . }',
    'titulos': 'SELECT DISTINCT ?f ?l (LANG(?l) AS ?i) WHERE { ' + _DE + '?f rdfs:label ?l . ' + _IDIOMAS + ' }',
    'estrenos': 'SELECT DISTINCT ?f ?l WHERE { ' + _DE + '{ ?f wdt:P577 ?l } UNION { ?f wdt:P580 ?l } }',
    'fama': 'SELECT DISTINCT ?f ?l WHERE { ' + _DE + '?f wikibase:sitelinks ?l . }',
    # «Basada en una obra de X», sin decir cuál: vale si se llama como un libro de X.
    'de_autor': 'SELECT DISTINCT ?f ?tipo ?l WHERE { ' + _TIPO + '?f wdt:P1877 ?a . ?a rdfs:label ?l . ' + _IDIOMAS + ' }',
    'de_autor_titulos': 'SELECT DISTINCT ?f ?l (LANG(?l) AS ?i) WHERE { ' + _TIPO + '?f wdt:P1877 ?a ; rdfs:label ?l . ' + _IDIOMAS + ' }',
    'de_autor_estrenos': 'SELECT DISTINCT ?f ?l WHERE { ' + _TIPO + '?f wdt:P1877 ?a ; wdt:P577 ?l . }',
    'de_autor_fama': 'SELECT DISTINCT ?f ?l WHERE { ' + _TIPO + '?f wdt:P1877 ?a ; wikibase:sitelinks ?l . }',
}
# Los detalles, por la API de entidades de Wikidata: 50 por petición y sin el cupo de QLever, que el 27/12 los tuvo horas parados.
API = 'https://www.wikidata.org/w/api.php'
PERSONAS = {'direccion': 'P57', 'creacion': 'P170', 'musica': 'P86', 'reparto': 'P161', 'pais': 'P495'}
PROPIEDADES = {*PERSONAS.values(), 'P2047', 'P136', 'P1476'}
DETALLE_VERSION = 7  # al sumar una propiedad: las fichas guardadas sin ella se vuelven a pedir
DETALLES = ('titulo_es', 'titulo_en', *PERSONAS, 'minutos', 'adultos', 'original')
# España, México, Argentina, Chile, Colombia, Perú, Uruguay, Venezuela y Cuba
DE_HABLA_HISPANA = {'Q29', 'Q96', 'Q414', 'Q298', 'Q739', 'Q419', 'Q77', 'Q717', 'Q241'}
# El nombre en inglés de Wikidata solo es el título original si la película es de uno de estos países.
DE_HABLA_INGLESA = {'Estados Unidos', 'Reino Unido', 'Canadá', 'Australia', 'Irlanda', 'Nueva Zelanda'}
# Parodias porno: Wikidata las da por adaptaciones y el 28/12 dos salían en la obra de Batman. Por género y, si no lo dice, por título.
GENEROS_ADULTOS = {'Q185529', 'Q16254232', 'Q128145358'}  # cine porno, parodia porno y porno gay
NO_ADULTAS = {'Q3210561'}  # «La novia ensangrentada», de Vicente Aranda: terror de 1972 que Wikidata da también por porno
TITULO_ADULTO = obras_pantalla.TITULO_ADULTO
REPARTO = 30  # Wikidata no los da por importancia: con 12 faltaba Jennifer Lawrence en «Los juegos del hambre»
MINUTOS = {'Q7727': 1, 'Q25235': 60, 'Q11574': 1 / 60}
OFICIO = re.compile(r'\b(?:act(?:or|ress|riz)|comedian|singer|performer|dancer|model|seiy|cantante|cómic|humorista)', re.I)
_REFRESCO = threading.Lock()


def _filas(guardado, nombre, cuerpo, limite, clave=''):
    """La consulta guardada o hecha ahora. Una a una: si el servicio falla a medias, lo ya traído no se repite."""
    previo = guardado.get(nombre) or {}
    if previo.get('fecha', '') <= limite or previo.get('clave', '') != clave or previo.get('version') != CONSULTA_VERSION:
        filas = consulta(cuerpo)
        if not filas and previo.get('filas'):
            raise ValueError(f'Wikidata devolvió «{nombre}» vacía; se conserva la anterior')
        guardado[nombre] = {'fecha': date.today().isoformat(), 'clave': clave, 'version': CONSULTA_VERSION, 'filas': filas}
        _guardar(LOCAL / 'pantalla-wikidata.json', guardado)
        print(f'Películas: Wikidata, {nombre}: {len(filas)}', flush=True)
    return guardado[nombre]['filas']


def _recorta(e):
    """De una entidad, lo que se usa: entera pesa unos 100 KB."""
    claims = {p: v for p, v in (e.get('claims') or {}).items() if p in PROPIEDADES}
    enlaces = {k: {'title': v.get('title')} for k, v in (e.get('sitelinks') or {}).items()}
    return {k: v for k, v in (('labels', e.get('labels')), ('descriptions', e.get('descriptions')), ('claims', claims), ('sitelinks', enlaces)) if v}


def _entidades_guardadas(ruta, props, dias):
    """Lo ya traído, una entidad por línea. El 27/12 un corte a los 25 minutos perdió la descarga entera."""
    limite, salida = (date.today() - timedelta(days=dias)).isoformat(), {}
    try:
        with open(ruta, encoding='utf-8') as fh:
            for linea in fh:
                try:
                    x = json.loads(linea)
                except ValueError:
                    continue  # la última línea de una descarga cortada
                if x['props'] == props and x['dia'] >= limite and ('claims' not in props or x.get('v') == DETALLE_VERSION):
                    salida[x['id']] = x['e']
    except FileNotFoundError:
        pass
    return salida


def entidades(ids, props, ruta=None, dias=WIKIDATA_DIAS, idiomas='es|mul|en'):
    """{id: entidad} de la API de Wikidata, de 50 en 50 y sin prisa; si pide esperar, se espera lo que diga. Cada tanda queda
    en disco: si se corta, la siguiente vez sigue donde iba."""
    ruta = ruta or LOCAL / 'pantalla-entidades.jsonl'
    guardadas = _entidades_guardadas(ruta, props, dias)
    salida = {i: guardadas[i] for i in set(ids) & set(guardadas)}
    ids = sorted(set(ids) - set(salida))
    print(f'Wikidata: {len(salida)} entidades en disco, {len(ids)} por traer', flush=True)
    for n in range(0, len(ids), 50):
        pide = {'action': 'wbgetentities', 'ids': '|'.join(ids[n:n + 50]), 'props': props, 'languages': idiomas, 'format': 'json', 'maxlag': '5'}
        peticion = urllib.request.Request(API + '?' + urllib.parse.urlencode(pide), headers={'User-Agent': 'catalogo-libros/1.0'})
        for intento in range(1, 9):
            espera = ''
            try:
                with urllib.request.urlopen(peticion, timeout=90) as respuesta:
                    datos = json.load(respuesta)
                if 'error' not in datos:
                    nuevas = {i: _recorta(e) for i, e in (datos.get('entities') or {}).items()}
                    ruta.parent.mkdir(parents=True, exist_ok=True)
                    with open(ruta, 'a', encoding='utf-8') as fh:
                        fh.writelines(json.dumps({'id': i, 'props': props, 'dia': date.today().isoformat(), 'v': DETALLE_VERSION, 'e': e}, ensure_ascii=False) + '\n'
                                      for i, e in nuevas.items())
                    salida.update(nuevas)
                    if n % 1000 == 0:
                        print(f'  {n + len(nuevas)} de {len(ids)}', flush=True)
                    break
                if datos['error'].get('code') != 'maxlag':
                    raise ValueError(f"Wikidata: {datos['error']}")
            except urllib.error.HTTPError as exc:
                if exc.code not in (429, 503):
                    raise
                espera = exc.headers.get('Retry-After') or ''
            if intento == 8:
                raise ValueError('Wikidata pide esperar demasiadas veces seguidas')
            time.sleep(max(10 * intento, int(espera) if espera.isdigit() else 0))
        time.sleep(1)
    return salida


def _nombre(entidad):
    return next((x['value'] for i in ('es', 'mul', 'en') if (x := (entidad.get('labels') or {}).get(i))), '')


def _valores(entidad, propiedad):
    """[(valor, calificadores)] de una propiedad; si alguno está marcado como preferente, solo esos, y nunca los retirados."""
    filas = [x for x in (entidad.get('claims') or {}).get(propiedad, ()) if x.get('rank') != 'deprecated' and (x['mainsnak'].get('datavalue') or {}).get('value')]
    filas = [x for x in filas if x.get('rank') == 'preferred'] or filas
    return [(x['mainsnak']['datavalue']['value'], x.get('qualifiers') or {}) for x in filas]


def detalles_api(piezas):
    """{detalle: filas} de las piezas: títulos de Wikipedia, dirección, música, país, minutos y reparto con su personaje."""
    obras = entidades(piezas, 'claims|sitelinks')
    enlaces, quien = [], set()  # (detalle, pieza, persona, personaje)
    filas = {k: [] for k in DETALLES}
    for f, e in obras.items():
        for idioma in ('es', 'en'):
            if titulo := ((e.get('sitelinks') or {}).get(idioma + 'wiki') or {}).get('title'):
                filas['titulo_' + idioma].append({'f': f, 'l': titulo})
        for nombre, propiedad in PERSONAS.items():
            for valor, notas in _valores(e, propiedad)[:REPARTO if nombre == 'reparto' else 4]:
                papel = next((x['datavalue']['value']['id'] for x in notas.get('P453', ()) if x.get('datavalue')), '')
                dicho = next((x['datavalue']['value'] for x in notas.get('P4633', ()) if x.get('datavalue')), '')
                enlaces.append((nombre, f, valor['id'], papel, dicho))
                quien |= {valor['id'], papel} - {''}
        for valor, _notas in _valores(e, 'P2047'):
            if factor := MINUTOS.get(valor.get('unit', '').rsplit('/', 1)[-1]):
                filas['minutos'].append({'f': f, 'l': str(float(valor['amount']) * factor)})
        # Con varios (el de cada país donde se estrenó), el español solo es el original si la película es de un país que lo habla.
        propios = [valor for valor, _notas in _valores(e, 'P1476') if valor.get('text')]
        hispana = any(valor['id'] in DE_HABLA_HISPANA for valor, _notas in _valores(e, 'P495'))
        if propio := next((x for x in propios if (x.get('language') == 'es') == hispana), None) or next(iter(propios), None):
            filas['original'].append({'f': f, 'l': propio['text']})
        if f not in NO_ADULTAS and any(valor['id'] in GENEROS_ADULTOS for valor, _notas in _valores(e, 'P136')):
            filas['adultos'].append({'f': f, 'l': 'sí'})
    gente = entidades(quien, 'labels|descriptions|sitelinks')
    for nombre, f, persona, papel, dicho in enlaces:
        e = gente.get(persona) or {}
        fila = {'f': f, 'l': _nombre(e)}
        if not fila['l']:
            continue
        if nombre == 'reparto':
            # Hay personajes mal enlazados, como san Juan Diego en un reparto: vale quien tiene papel o es actor en su descripción.
            personaje = (_nombre(gente.get(papel) or {}) or dicho).split(':')[0].strip()  # «Clove: Los juegos del hambre»
            if not personaje and not any(OFICIO.search(x['value']) for x in (e.get('descriptions') or {}).values()):
                continue
            fila.update(n=str(len(e.get('sitelinks') or ())), id=persona, **({'papel': personaje} if personaje else {}))
        filas[nombre].append(fila)
    return filas


def refrescar_wikidata(libros, dias=WIKIDATA_DIAS):
    """Trae lo que falte o tenga más de `dias`. Los detalles, solo de las piezas que van a salir en alguna ficha."""
    with _REFRESCO:
        guardado = _leer(LOCAL / 'pantalla-wikidata.json', {})
        limite = (date.today() - timedelta(days=dias)).isoformat()
        for nombre, cuerpo in CONSULTAS.items():
            _filas(guardado, nombre, cuerpo, limite)
        obras = adaptaciones(guardado)
        piezas = sorted({p for o in usadas_en(cruce(obras, libros), obras) for p in elegidas(obras[o])})
        # Los libros cambian cada día y las piezas con ellos: solo se vuelven a pedir si faltan detalles de alguna.
        pedidas = set((guardado.get('direccion') or {}).get('clave', '').split())
        clave = ' '.join(sorted(pedidas | set(piezas))) if set(piezas) - pedidas else (guardado.get('direccion') or {}).get('clave', '')
        previos = [guardado.get(nombre) or {} for nombre in DETALLES]
        if any(x.get('fecha', '') <= limite or x.get('clave') != clave or x.get('version') != DETALLE_VERSION for x in previos):
            nuevas = detalles_api(clave.split())
            if len(nuevas['direccion']) < len((guardado.get('direccion') or {}).get('filas') or ()) / 2:
                raise ValueError('Wikidata devolvió la mitad de detalles; se conservan los anteriores')
            for nombre, filas in nuevas.items():
                guardado[nombre] = {'fecha': date.today().isoformat(), 'clave': clave, 'version': DETALLE_VERSION, 'filas': filas}
                print(f'Películas: Wikidata, {nombre}: {len(filas)}', flush=True)
            _guardar(LOCAL / 'pantalla-wikidata.json', guardado)


def adaptaciones(guardado):
    """{obra: {'nombre', 'propios', 'tomos', 'titulos', 'autores', 'piezas': {id: {...}}}} con lo guardado de Wikidata; {} si aún no hay nada."""
    if not guardado.get('relacion'):
        return {}
    filas = lambda nombre: (guardado.get(nombre) or {}).get('filas') or ()  # noqa: E731
    piezas = {}
    obras = defaultdict(lambda: {'nombre': '', 'propios': set(), 'tomos': set(), 'titulos': set(), 'autores': set(), 'piezas': {}})

    def pieza(f):
        p = piezas.setdefault(f['f'], {'titulos': {}, 'anios': set(), 'tipo': '', 'fama': 0})
        tipo = TIPOS[f['tipo']]
        if not p['tipo'] or PRIORIDAD.index(tipo) < PRIORIDAD.index(p['tipo']):
            p['tipo'] = tipo
        return p

    for f in filas('relacion'):
        obras[f['w']]['piezas'][f['f']] = pieza(f)
    for f in filas('de_autor'):
        obras['de-' + f['f']]['piezas'][f['f']] = pieza(f)
        obras['de-' + f['f']]['autores'].add(f['l'])
    for f in (*filas('titulos'), *filas('de_autor_titulos')):
        if f['f'] in piezas:
            titulo = re.sub(r'\s*\([^)]*\)$', '', f['l'])  # «Magic Tree House (película)»
            if f['i'] == 'mul':
                piezas[f['f']]['titulos'].setdefault('en', titulo)
            else:
                piezas[f['f']]['titulos'][f['i']] = titulo
    for f in filas('titulo_es'):
        if f['f'] in piezas:
            piezas[f['f']]['titulos'].setdefault('es', re.sub(r'\s*\([^)]*\)$', '', f['l']))
    for f in (*filas('estrenos'), *filas('de_autor_estrenos')):
        if f['l'][:4].isdigit() and f['f'] in piezas:
            piezas[f['f']]['anios'].add(int(f['l'][:4]))
    for f in (*filas('fama'), *filas('de_autor_fama')):
        if f['f'] in piezas:
            piezas[f['f']]['fama'] = int(f['l'])
    for f in filas('autores'):
        if f['w'] in obras:
            obras[f['w']]['autores'].add(f['l'])
    for f in filas('nombres'):
        if f['w'] in obras:
            obras[f['w']]['propios'].add(norm(f['l']))
            if f['i'] == 'es' or not obras[f['w']]['nombre']:
                obras[f['w']]['nombre'] = re.sub(r'\s*\([^)]*\)$', '', f['l'])
    for f in filas('partes'):
        if f['w'] in obras and f['s'] in obras and f['w'] != f['s']:
            obras[f['s']].setdefault('partes', set()).add(f['w'])
    for f in filas('tomos'):
        if f['w'] in obras:
            obras[f['w']]['tomos'].add(norm(f['l']))
    hoy = date.today().year
    adultos = {f['f'] for f in filas('adultos')} | {k for k, p in piezas.items() if any(TITULO_ADULTO.search(t) for t in p['titulos'].values())}
    for obra in obras.values():
        # Lo anunciado para otro año aún no se puede ver, y sin artículo en ninguna Wikipedia no hay quien lo confirme.
        obra['piezas'] = {k: p for k, p in obra['piezas'].items() if k not in adultos and p['anios'] and min(p['anios']) <= hoy and p['fama']}
        obra['titulos'] = (obra['propios'] | {norm(p['titulos'].get('es')) for p in obra['piezas'].values()}) - {''}
        obra['tomos'] -= obra['titulos'] | {''}
    return {k: o for k, o in obras.items() if o['autores']}


def cruce(obras, libros):
    """{id de libro: {'libro': [obras], 'saga': [obras]}}: adaptaciones de ese libro y, aparte, las de su saga, que no son
    lo mismo para quien lee («Leal» no tiene película; «Divergente», sí). Deja en obra['libro'] los títulos con los que casó."""
    import portada_provisional
    indice, de_tomo = defaultdict(set), defaultdict(set)
    for clave, obra in obras.items():
        for titulo in obra['titulos']:
            indice[titulo].add(clave)
        for titulo in obra['tomos']:
            de_tomo[titulo].add(clave)
    salida = {}
    for libro in libros:
        if libro.get('estado') != 'publicado' or not portada_provisional.en_la_web(libro):
            continue
        propias, saga = claves(libro['titulo']), claves((libro.get('saga_amazon') or {}).get('nombre') or '')
        halladas = {'libro': set(), 'saga': set()}
        for donde, titulos, tabla in (('libro', propias - saga, indice), ('saga', saga, indice), ('saga', propias, de_tomo)):
            for titulo in titulos:
                for o in tabla.get(titulo, ()):
                    if any(mismo_autor(a, b) for a in libro.get('autores') or [] for b in obras[o]['autores']):
                        halladas[donde].add(o)
                        if tabla is indice:
                            obras[o].setdefault('libro', set()).add(titulo)
        # «Dune» es el libro y la saga: sin número, o con el 1, la obra es el libro.
        if (libro.get('saga_amazon') or {}).get('numero') in (None, 1):
            halladas['libro'] |= {o for t in propias & saga for o in halladas['saga'] if t in obras[o]['titulos']}
        halladas['saga'] -= halladas['libro']
        if halladas['libro'] or halladas['saga']:
            salida[libro['id']] = {k: sorted(v) for k, v in halladas.items() if v}
    return salida


def usadas_en(asignados, obras=None):
    """Las obras de los libros y, con `obras`, también los tomos de sus series."""
    suyas = {o for v in asignados.values() for de in v.values() for o in de}
    return sorted(suyas | {p for o in suyas for p in (obras or {}).get(o, {}).get('partes', ()) if p in obras})


def elegidas(obra):
    """Las adaptaciones que se enseñan: con título y año, las más conocidas; un corto, solo si no hay otra cosa."""
    validas = {k: p for k, p in obra['piezas'].items() if p['titulos'] and p['anios']}
    largas = {k: p for k, p in validas.items() if p['tipo'] != 'Cortometraje'}
    return sorted(largas or validas, key=lambda k: (-(largas or validas)[k]['fama'], k))[:PIEZAS_POR_OBRA]


# --- Amazon ---------------------------------------------------------------------------------------------------------

def direccion(texto, indice):
    return 'https://www.amazon.es/s?' + urllib.parse.urlencode({'k': texto, 'i': indice})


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


def caratulas(cuerpo):
    """{asin: imagen} de los resultados: la carátula que enseña Amazon, a un tamaño único."""
    salida = {}
    for trozo in re.split(r'(?=<div[^>]*[ ]data-asin="B[0-9A-Z]{9}")', cuerpo)[1:]:
        imagen = re.search(r'<img[^>]*[ ]src="(https://m[.]media-amazon[.]com/images/I/[^"]+)"', trozo)
        if imagen and (url := caratula(imagen.group(1))):
            salida.setdefault(re.search(r'data-asin="(B[0-9A-Z]{9})"', trozo).group(1), url)
    return salida


def caratula(url):
    """La misma imagen de Amazon a 480 px, sin las marcas de tamaño que trajera; '' si no es una imagen suya."""
    suya = re.fullmatch(r'https://m[.]media-amazon[.]com/images/I/([A-Za-z0-9+%-]+)[.](?:[^/]*[.])?(jpg|png|webp)', url or '')
    return f'https://m.media-amazon.com/images/I/{suya.group(1)}._UL480_.{suya.group(2)}' if suya else ''


def leer_video(cuerpo):
    salida, imagenes = [], caratulas(cuerpo)
    for asin, titulo, texto in resultados(cuerpo):
        if 'Prime Video' not in texto or re.search(r'Tapa (blanda|dura)|Versión Kindle|DVD|Blu-ray', texto[:400]):
            continue
        anio = re.search(r'\b((?:18|19|20)\d\d)\b', texto[texto.find(titulo) + len(titulo):][:60])
        salida.append({'asin': asin, 'titulo': titulo, 'anio': int(anio.group(1)) if anio else None,
                       'prime': bool(re.search(r'0,00 ?€ con una suscripción a Prime|Incluido con Prime', texto)),
                       **({'imagen': imagenes[asin]} if asin in imagenes else {})})
    return salida


def leer_musica(cuerpo):
    return [{'asin': a, 'titulo': t} for a, t, texto in resultados(cuerpo)
            if 'Música MP3' in texto and re.search(r'soundtrack|banda sonora|music from|original score|bso\b', t, re.I)]


LECTORES = {'v': ('instant-video', leer_video), 'm': ('digital-music', leer_musica)}
TEMPORADA = re.compile(r'\s*[-–:,(]*\s*(?:temporada|season|miniserie|la serie|serie completa)\b.*$', re.I)


def casa_video(hallado, pieza, titulos_obra=()):
    """Mismo título que la adaptación, o que la propia obra («Un cuento de Navidad», 1984), y su año."""
    titulos = ({norm(t) for t in pieza['titulos'].values()} | set(titulos_obra)) - {''}
    if norm(TEMPORADA.sub('', hallado['titulo'])) not in titulos or not hallado['anio'] or not pieza['anios']:
        return False
    if pieza['tipo'] in SERIES:  # Amazon da el año de la temporada
        return min(pieza['anios']) - 1 <= hallado['anio'] <= max(pieza['anios']) + 12
    return any(abs(hallado['anio'] - a) <= 1 for a in pieza['anios'])


# Canción suelta de otra película («Maniac (From "Flashdance" Soundtrack)» en un cuento de Poe) o música de teatro, corto o videojuego.
NO_ES_BANDA = re.compile(r'''\(from\s+["'“”‘’«]|\b(?:theat(?:er|re)|short film|game soundtrack)\b''', re.I)
# El disco de la serie «Vinyl», de HBO, no es de la película que se llama igual. Al revés no vale: Amazon rotula «Motion Picture» muchas series.
DE_TELEVISION = re.compile(r'^(?!.*(?:film|movie|motion picture)).*\b(?:television|tv|hbo|netflix|prime original|season \d+)\b', re.I)


def casa_musica(hallado, pieza):
    if NO_ES_BANDA.search(hallado['titulo']):
        return False
    if DE_TELEVISION.search(hallado['titulo']) and pieza['tipo'] not in SERIES | {'Telefilme', 'Documental'}:
        return False
    antes = re.split(r'[(\[:]|\s[-–]\s|original|soundtrack|banda sonora|music from', hallado['titulo'], maxsplit=1, flags=re.I)[0]
    return norm(antes) in {norm(t) for t in pieza['titulos'].values()} - {''}


def por_buscar(obras, usadas, cache, hoy, dias=AMAZON_DIAS):
    """[(clave, texto)] sin buscar en los últimos `dias`. El vídeo va delante y, dentro, lo que nunca se ha buscado."""
    limite = (date.fromisoformat(hoy) - timedelta(days=dias)).isoformat()
    cola = {}
    for o in usadas:
        obra = obras[o]
        piezas = [obra['piezas'][p] for p in elegidas(obra)]
        titulos = sorted(obra.get('libro', ()), key=len)[:2] + [p['titulos'].get('es') or p['titulos'].get('en') for p in piezas]
        for titulo in list(dict.fromkeys(t for t in titulos if t))[:BUSQUEDAS_POR_OBRA + 1]:
            cola.setdefault('v:' + norm(titulo), titulo)
        for p in piezas[:2]:
            titulo = p['titulos'].get('en') or p['titulos'].get('es')
            cola.setdefault('m:' + norm(titulo), titulo + ' soundtrack')
    faltan = [(c, t) for c, t in cola.items() if (cache.get(c) or {}).get('fecha', '') <= limite]
    return sorted(faltan, key=lambda x: (x[0][0] != 'v', (cache.get(x[0]) or {}).get('fecha', '')))


class Pantalla:
    """Los turnos de películas del lector diario, con la misma forma que amazon_lotes.Lotes."""

    def __init__(self, lector, pausa=(1.0, 2.5)):
        self.lector, self.pausa = lector, pausa
        self.cache = _leer(LOCAL / 'pantalla-busquedas.json', {})
        self.cola, self.paginas, self.turnos, self.hilo, self.dia = [], 0, 0, None, ''

    def poner_cola(self, libros, hoy):
        """Lo que falta por buscar, una vez al día. Wikidata se refresca en un hilo: sus esperas no paran al lector."""
        if self.dia == hoy:
            return len(self.cola)
        def refrescar():
            try:
                refrescar_wikidata(libros)
            except (OSError, ValueError, KeyError) as exc:
                print(f'Películas: Wikidata sin refrescar: {exc}', flush=True)
        if self.hilo is None or not self.hilo.is_alive():
            self.hilo = threading.Thread(target=refrescar, name='pantalla-wikidata', daemon=True)
            self.hilo.start()
        obras = adaptaciones(_leer(LOCAL / 'pantalla-wikidata.json', {}))
        self.dia = hoy if obras else ''  # la primera vez, hasta que Wikidata termine
        usadas = usadas_en(cruce(obras, libros), obras)
        self.cola = por_buscar(obras, usadas, self.cache, hoy)
        print(f'Películas y bandas sonoras: {len(self.cola)} búsquedas pendientes de {len(usadas)} obras', flush=True)
        return len(self.cola)

    def toca(self):
        """Uno de cada TURNO_CADA turnos del bucle, mientras quede algo por buscar."""
        self.turnos += 1
        return bool(self.cola) and self.turnos % TURNO_CADA == 0

    def turno(self, hoy):
        """Una búsqueda: 'captcha', 'pantalla' o None si no queda nada. OSError si se pierde la pestaña (sigue en cola)."""
        if not self.cola:
            return None
        import amazon_barrido
        clave, texto = self.cola[0]
        indice, leer = LECTORES[clave[0]]
        try:
            if self.lector.ws is None or self.paginas >= PAGINAS_PESTANA:  # una pestaña vieja acumula memoria
                self.lector.cerrar()
                self.lector.abrir()
                self.paginas = 0
            amazon_barrido.cargar_rapido(self.lector, direccion(texto, indice))
            self.paginas += 1
            cuerpo = self.lector.evaluar('document.documentElement.outerHTML') or ''
        except Exception as exc:  # noqa: BLE001 - websocket cerrado a mitad
            self.lector.cerrar()
            raise OSError(f'Edge lector: {exc!r}') from exc
        if 'validateCaptcha' in cuerpo:
            return 'captcha'
        self.cola.pop(0)
        if 'data-asin' not in cuerpo and not re.search(r'no hay resultados|no se han encontrado', cuerpo, re.I):
            self.cola.append((clave, texto))  # página a medias: al final de la cola
            raise OSError(f'búsqueda sin resultados legibles: {texto}')
        self.cache[clave] = {'fecha': hoy, 'r': leer(cuerpo)}
        _guardar(LOCAL / 'pantalla-busquedas.json', self.cache)
        if len(self.cola) % 25 == 0:
            print(f'Películas y bandas sonoras: quedan {len(self.cola)} búsquedas', flush=True)
        time.sleep(random.uniform(*self.pausa))
        return 'pantalla'


# --- Salida ---------------------------------------------------------------------------------------------------------

def titulo_original(p, pieza):
    """El de estreno en su país, o '' si no se sabe o es el mismo. El 29/12, 359 películas francesas, suecas o españolas
    enseñaban como original su nombre en inglés: «La chica de nieve», «The Snow Girl»."""
    original = pieza.get('original')
    if not original and DE_HABLA_INGLESA & set(pieza.get('pais') or ()):
        original = p['titulos'].get('en')
    if not original or original.casefold() == pieza['titulo'].casefold():
        return ''
    return '' if norm(original) and norm(original) == norm(pieza['titulo']) else original


def ficha_obra(obra, detalles, cache):
    """{'piezas': [...], 'musica': [...]}: las adaptaciones elegidas, con su enlace si está en Prime Video."""
    titulos = sorted({norm(t) for p in obra['piezas'].values() for t in p['titulos'].values()} | obra.get('libro', set()))
    vistos = {}
    for t in titulos:
        guardado = cache.get('v:' + t) or {}
        for h in guardado.get('r', ()):
            posibles = [k for k, p in obra['piezas'].items() if p['tipo'] != 'Cortometraje' and casa_video(h, p, obra['propios'])]
            clave = min(posibles, key=lambda k: (min(abs(h['anio'] - a) for a in obra['piezas'][k]['anios']), k), default=None)
            previo = vistos.get(clave)
            if clave and (previo is None or (h['prime'], guardado['fecha']) > (previo['prime'], previo['visto'])):
                vistos[clave] = {**h, 'visto': guardado['fecha']}
    palabras = {p for t in obra['titulos'] for p in t.split() if len(p) > 3}
    piezas = []
    for k in dict.fromkeys([*elegidas(obra), *vistos]):
        p, visto = obra['piezas'][k], vistos.get(k)
        titulo = p['titulos'].get('es') or p['titulos'].get('en')
        en_amazon = TEMPORADA.sub('', visto['titulo']) if visto else ''
        # El de Amazon si es el del libro o si no hay otro en español; nunca a gritos («LA ASISTENTA»).
        if en_amazon and not en_amazon.isupper() and (norm(en_amazon) in obra['titulos'] or norm(titulo) == norm(p['titulos'].get('en'))):
            titulo = en_amazon
        pieza = {'id': k, 'titulo': titulo, 'anio': min(p['anios']), 'tipo': p['tipo'], **(detalles.get(k) or {})}
        original = titulo_original(p, pieza)
        pieza.pop('original', None)
        if original:
            pieza['original'] = original
        if visto:
            pieza.update(asin=visto['asin'], prime=visto['prime'], visto=visto['visto'])
            if visto.get('imagen'):
                pieza['imagen'] = visto['imagen']
        parecida = (norm(titulo) in obra['titulos'], bool(palabras & set(norm(titulo).split())))
        piezas.append(((bool(visto), bool(visto and visto['prime']), *parecida, p['fama']), pieza))
    # Primero las que se pueden ver; entre ellas, la que se llama como el libro («Donkey Xote» no abre la del Quijote).
    piezas = [p for _o, p in sorted(piezas, key=lambda x: x[0], reverse=True)][:PIEZAS_POR_OBRA]
    musica = {}
    for t in titulos:
        guardado = cache.get('m:' + t) or {}
        for h in guardado.get('r', ()):
            if any(casa_musica(h, p) for p in obra['piezas'].values()):
                musica.setdefault(h['asin'], {**h, 'visto': guardado['fecha']})
    return {k: v for k, v in (('nombre', obra['nombre']), ('piezas', piezas), ('musica', list(musica.values())[:2])) if v}


def leer_detalles(guardado):
    """{pieza: {'direccion': [...], 'reparto': [...], 'papeles': {actor: personaje}, 'musica': [...], 'pais': [...], 'minutos': n}}"""
    salida = defaultdict(dict)
    orden = {'reparto': lambda f: (not f.get('papel'), -int(f.get('n') or 0))}  # quien tiene personaje, y los más conocidos
    for nombre, tope in (('direccion', 2), ('creacion', 2), ('musica', 1), ('reparto', 8), ('pais', 2)):
        for f in sorted((guardado.get(nombre) or {}).get('filas') or (), key=orden.get(nombre, lambda f: f['l'])):
            lista = salida[f['f']].setdefault(nombre, [])
            # El director que asoma en su película (Lynch en «Dune») no es del reparto: ya está en su línea.
            if len(lista) < tope and f['l'] not in lista and not (nombre == 'reparto' and f['l'] in salida[f['f']].get('direccion', ())):
                lista.append(f['l'])
                if f.get('papel'):
                    salida[f['f']].setdefault('papeles', {})[f['l']] = f['papel']
    for f in (guardado.get('minutos') or {}).get('filas') or ():
        try:
            minutos = round(float(f['l']))
        except ValueError:
            continue
        if 20 <= minutos <= 400:
            salida[f['f']]['minutos'] = max(minutos, salida[f['f']].get('minutos', 0))
    for f in (guardado.get('original') or {}).get('filas') or ():
        salida[f['f']]['original'] = f['l']
    return dict(salida)


def reunir(libros):
    """El contenido de data/reading-pantalla.json con lo que haya ahora; None si Wikidata aún no se ha leído."""
    guardado = _leer(LOCAL / 'pantalla-wikidata.json', {})
    obras = adaptaciones(guardado)
    if not obras:
        return None
    cache, detalles, asignados = _leer(LOCAL / 'pantalla-busquedas.json', {}), leer_detalles(guardado), cruce(obras, libros)
    fichas = {o: f for o in usadas_en(asignados, obras) if (f := ficha_obra(obras[o], detalles, cache)).get('piezas')}
    for o in usadas_en(asignados):
        if o in fichas and (partes := sorted(p for p in obras[o].get('partes', ()) if p in fichas)):
            fichas[o]['tomos'] = partes
    asignados = {i: {k: r for k, os in v.items() if (r := [o for o in os if o in fichas])} for i, v in sorted(asignados.items())}
    return {'obras': fichas, 'libros': {i: v for i, v in asignados.items() if v}}


def con_video(datos):
    return [p for o in datos.get('obras', {}).values() for p in o.get('piezas', ()) if p.get('asin')]


def guardar(ruta, datos):
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8', newline='\n')


def poner_caratulas(arbol, pedir):
    """Pide a la API de Amazon (`pedir(asins)`, de diez en diez) las carátulas que faltan. Devuelve cuántas pone."""
    ruta = Path(arbol) / DATOS
    datos = _leer(ruta, {})
    faltan = sorted({p['asin'] for p in con_video(datos) if not p.get('imagen')})
    halladas = {}
    for i in range(0, len(faltan), 10):
        for item in (pedir(faltan[i:i + 10]).get('itemsResult') or {}).get('items') or ():
            grande = (((item.get('images') or {}).get('primary') or {}).get('large') or {}).get('url')
            if url := caratula(grande):
                halladas[item['asin']] = url
    for p in con_video(datos):
        if p['asin'] in halladas:
            p['imagen'] = halladas[p['asin']]
    if halladas:
        guardar(ruta, datos)
    print(f'Carátulas: {len(halladas)} de {len(faltan)} que faltaban', flush=True)
    return len(halladas)


def escribir(arbol, libros):
    """Deja el fichero en el árbol que se publica. Sin datos, o con la mitad de libros que antes, no toca el que hay."""
    nuevo, ruta = reunir(libros), Path(arbol) / DATOS
    antes = _leer(ruta, {'libros': {}})
    if nuevo is None or len(nuevo['libros']) < len(antes['libros']) / 2:
        print(f'Películas: sin escribir ({0 if nuevo is None else len(nuevo["libros"])} libros frente a {len(antes["libros"])})', flush=True)
        return 0
    # Una búsqueda guardada antes de recoger carátulas no borra la que ya se tenía.
    imagenes = {p['asin']: p['imagen'] for p in con_video(antes) if p.get('imagen')}
    for p in con_video(nuevo):
        if not p.get('imagen') and p['asin'] in imagenes:
            p['imagen'] = imagenes[p['asin']]
    guardar(ruta, nuevo)
    en_prime = sum(any(p.get('asin') for o in usadas_en({0: v}) for p in nuevo['obras'][o]['piezas']) for v in nuevo['libros'].values())
    print(f'Películas: {len(nuevo["libros"])} libros con adaptación, {en_prime} con alguna en Prime Video y '
          f'{sum(any(nuevo["obras"][o].get("musica") for o in usadas_en({0: v})) for v in nuevo["libros"].values())} con banda sonora', flush=True)
    return len(nuevo['libros'])


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('accion', choices=('wikidata', 'amazon', 'escribir', 'caratulas'))
    ap.add_argument('--max', type=int, default=5000)
    args = ap.parse_args()
    if args.accion == 'caratulas':
        import reading_amazon_market as mercado
        from sondeo_amazon_formatos import env_local
        claves = {**(env_local() or {}), **os.environ}
        mercado.RESOURCES = ['images.primary.large']
        api = mercado.CreatorsPrices(claves['AMAZON_CREATORS_CLIENT_ID'], claves['AMAZON_CREATORS_CLIENT_SECRET'], 'davidporto-21')
        poner_caratulas(RAIZ, api.items)
        return
    import reading_catalogue_store
    libros = reading_catalogue_store.load(RAIZ / 'data/reading-catalogue.json')['libros']
    if args.accion == 'wikidata':
        refrescar_wikidata(libros)
    elif args.accion == 'escribir':
        escribir(RAIZ, libros)
    else:
        import amazon_edge
        lector, espera = amazon_edge.LectorLigero(), 0
        pantalla = Pantalla(lector)
        pantalla.poner_cola(libros, date.today().isoformat())
        try:
            for _n in range(args.max):
                try:
                    que = pantalla.turno(date.today().isoformat())
                except OSError as exc:
                    print(exc, flush=True)
                    que = 'error'
                if que is None:
                    break
                espera = min(max(espera * 2, 300), 3600) if que == 'captcha' else 0
                time.sleep(espera or (10 if que == 'error' else 0))
        finally:
            lector.cerrar()


if __name__ == '__main__':
    main()
