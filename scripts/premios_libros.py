"""Qué premios literarios han ganado los autores del catálogo: una página por premio con sus ganadores y los libros que hay aquí.

La lista de premios está escogida a mano en config/premios-literarios.json (solo literarios: ni órdenes, ni becas, ni honoris
causa). Quién lo ganó y cuándo lo lee de Wikidata scripts/enrich-reading-authors.py y lo guarda en data/reading-premios.json,
por slug de autor y con el QID del que salió: si el autor cambia de identidad, sus premios dejan de contar solos. Las páginas
las pinta scripts/build-reading-catalogue.py.
"""
import hashlib
import json
import re
import unicodedata
from pathlib import Path

DATOS = 'data/reading-premios.json'
PALMARES = 'data/reading-premios-palmares.json'  # lo escribe scripts/palmares_premios.py
LISTA = 'config/premios-literarios.json'
BASE = '/recomendaciones/premios/'
MIN_AUTORES = 3  # con menos ganadores en el catálogo no hay lista que enseñar


def lista(root) -> dict:
    return json.loads((Path(root) / LISTA).read_text(encoding='utf-8'))


def qids(conf) -> dict:
    """{QID de Wikidata: slug del premio}."""
    return {q: p['slug'] for p in conf['premios'] for q in p['qids']}


def version(conf) -> str:
    """Huella de los premios que se buscan: si la lista crece, se vuelve a preguntar por los autores ya leídos."""
    return hashlib.sha256(' '.join(sorted(qids(conf))).encode()).hexdigest()[:8]


def _fila_buena(fila) -> bool:
    return (isinstance(fila, dict) and re.fullmatch(r'Q\d+', str(fila.get('premio'))) is not None
            and (fila.get('anio') is None or re.fullmatch(r'\d{4}', str(fila['anio'])) is not None)
            and isinstance(fila.get('obra'), (str, type(None))) and isinstance(fila.get('refs', 0), int))


def leer(root) -> dict:
    """{slug: {qid, premios}} sin lo que venga mal formado: un dato roto deja fuera esa fila, no tumba la carga ni la web."""
    path = Path(root) / DATOS
    try:
        autores = json.loads(path.read_text(encoding='utf-8'))['autores'] if path.is_file() else {}
    except (ValueError, KeyError, TypeError):
        return {}
    salida = {}
    for slug, entrada in (autores.items() if isinstance(autores, dict) else ()):
        if not isinstance(entrada, dict) or not re.fullmatch(r'Q\d+', str(entrada.get('qid'))) or not isinstance(entrada.get('premios'), list):
            continue
        filas = [{'premio': f['premio'], 'anio': f.get('anio'), 'obra': f.get('obra'), 'refs': f.get('refs', 0)}
                 for f in entrada['premios'] if _fila_buena(f)]
        if filas:
            salida[slug] = {'qid': entrada['qid'], 'premios': filas}
    return salida


def leer_palmares(root) -> dict:
    """{'fecha', 'premios': {slug: [{'anio', 'qid', 'nombre', 'obra'}]}}; vacío si falta o está roto, y sin las filas mal formadas."""
    try:
        datos = json.loads((Path(root) / PALMARES).read_text(encoding='utf-8'))
        fecha, premios = str(datos['fecha']), datos['premios'].items()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {'fecha': '', 'premios': {}}
    return {'fecha': fecha, 'premios': {slug: [f for f in filas if isinstance(f, dict) and re.fullmatch(r'\d{4}', str(f.get('anio'))) and f.get('nombre')]
                                        for slug, filas in premios if isinstance(filas, list)}}


def manda_el_palmares(conf, ganadores, completos, autores=(), libros_de=None, preferencia=lambda autor, obra: 0) -> dict:
    """En los premios con palmarés entero, los `ganadores` del catálogo son los que dice él. Se quitan los que no están: eran
    finalistas, premios especiales o fechas mal puestas (Hugo Pratt en Angulema, George Orwell en el Hugo de 1996). Se añaden
    los que tienen página y les faltaba el premio. Cada fila del palmarés se queda en 'aqui' con la del catálogo que le toca.

    Se casa por identidad. Por nombre exacto, solo si uno de los dos no la tiene, y si es el autor, con la obra entre sus libros."""
    por_qid, por_nombre = {}, {}
    for autor in autores:
        por_nombre.setdefault(autor['nombre'], []).append(autor)
        if autor.get('wikidata'):
            por_qid.setdefault(autor['wikidata'], []).append(autor)

    def quienes(x):
        if x.get('qid') in por_qid:
            return por_qid[x['qid']]
        iguales = por_nombre.get(x['nombre'], ())
        if not x.get('qid'):
            return iguales if len(iguales) == 1 else ()
        return [a for a in iguales if not a.get('wikidata') and x.get('obra')
                and any(es_la_obra(x['obra'], b) for b in (libros_de or {}).get(a['nombre'], ()))]

    for premio in conf['premios']:
        entero = completos.get(premio['slug']) if premio.get('palmares') is not None else None
        if not entero:
            continue
        antes = {(f['anio'], a['slug']): f for f in ganadores.get(premio['slug'], ()) for a in (f['autor'], *f['tambien'])}
        filas = []
        for x in entero:
            firmas = quienes(x)
            fila = next((antes[x['anio'], a['slug']] for a in firmas if (x['anio'], a['slug']) in antes), None)
            if not fila and firmas:
                fila = _una_por_persona([{'autor': a, 'anio': x['anio'], 'obra': x.get('obra'), 'refs': 0} for a in firmas], preferencia)[0]
            if fila:
                x['aqui'] = fila = {**fila, 'obra': fila['obra'] or x.get('obra')}
                filas.append(fila)
        ganadores[premio['slug']] = _ordenadas(filas)
    return ganadores


def sin_ganador(filas) -> list:
    """Los años que faltan entre el primero y el último del palmarés."""
    anios = {int(f['anio']) for f in filas}
    return [str(a) for a in range(min(anios), max(anios)) if a not in anios] if anios else []


def _ordenadas(filas) -> list:
    return sorted(filas, key=lambda x: (-int(x['anio']), x['autor']['nombre']))


def _llano(texto) -> str:
    texto = unicodedata.normalize('NFD', texto.lower()).encode('ascii', 'ignore').decode()
    return ' '.join(re.findall('[a-z0-9]+', texto))


LOTE = re.compile(r'\b(?:estuche|pack|contiene|trilog[ií]a completa)\b', re.I)
ADAPTACION = re.compile(r'novela gr[aá]fica|c[oó]mic\b', re.I)
_PARENTESIS = re.compile(r'\([^()]*\)|\[[^\][]*\]')
# Lo que puede seguir a un nombre corto sin ser otro libro: «Patria. Edición especial», «El perfume: Historia de un asesino».
_DE_LA_EDICION = re.compile(r'\b(?:ed|edicion|ediciones|premio|serie|libro|novela|historia|prologo|tomo|volumen)\b|\d')
_CORTES = re.compile(r'[:|/]|\.\s| [-–—] ')


def _trozos(titulo) -> list:
    """El título sin paréntesis y cortado por sus signos: «Los errantes: 1016 (Panorama)» → ['los errantes', '1016']."""
    return [t for t in map(_llano, _CORTES.split(_PARENTESIS.sub(' ', titulo))) if t]


def es_la_obra(obra, libro) -> bool:
    """¿Es `libro` una edición de `obra`? Un trozo entero del título (o varios seguidos) tiene que ser el nombre de la obra:
    «El psicoanalista en la mira» no es «El psicoanalista». Ni su novela gráfica, ni el tomo 2 de una saga con ese nombre, ni
    un nombre corto seguido de otro título («Binti: Fuego sagrado»): así se llaman los tomos, y sin saga no se distinguen."""
    buscada = ' '.join(_trozos(obra))
    if not buscada or (ADAPTACION.search(libro['titulo']) and not ADAPTACION.search(obra)):
        return False
    saga = libro.get('saga_amazon') or {}
    numero = saga.get('numero') if _llano(saga.get('nombre') or '') == buscada else None
    if numero and numero != 1:
        return False
    trozos = _trozos(libro['titulo'])
    resto = ' '.join(trozos[1:])
    if not numero and len(buscada.split()) <= 2 and trozos[:1] == [buscada] and resto and buscada not in resto and not _DE_LA_EDICION.search(resto):
        return False
    return any(' '.join(trozos[i:j]) == buscada for i in range(len(trozos)) for j in range(i + 1, len(trozos) + 1))


def obras_del_titulo(conf, ganadores, libros_de) -> None:
    """Pone la obra que Wikidata no dice cuando la dice la cubierta: «Victoria: Premio Planeta 2024». Solo premios a un libro
    (los de `trayectoria` se anuncian en todos los del autor) y solo si todas las ediciones coinciden en la obra."""
    for premio in conf['premios']:
        if premio['grupo'] == 'trayectoria':
            continue
        corto = re.sub(r'(?:^(?:el )?premio )|(?: de novela$)', '', _llano(premio['nombre']))
        for fila in ganadores.get(premio['slug'], ()):
            if fila['obra']:
                continue
            anuncio = re.compile(r'\bpremio ' + re.escape(corto) + r'(?: de novela)? ' + fila['anio'] + r'\b')
            obras = {}
            for libro in libros_de.get(fila['autor']['nombre'], ()):
                titulo = libro['titulo']
                if not anuncio.search(_llano(titulo)) or LOTE.search(titulo):
                    continue
                antes = re.split(r'\bpremio\b', titulo, maxsplit=1, flags=re.I)[0].rstrip(' (:.,-–—|[')
                if _llano(antes):
                    obras.setdefault(_llano(antes), antes)
            if len(obras) == 1:
                fila['obra'] = next(iter(obras.values()))


def _limpios(filas) -> list:
    """Una fila por premio y año; sin año no se puede saber si ganó o quedó finalista, así que no se publica."""
    vistos = {}
    for fila in filas:
        if not fila.get('anio'):
            continue
        clave = (fila['premio'], fila['anio'])
        antes = vistos.get(clave) or {}
        obra = _PARENTESIS.sub('', fila.get('obra') or '').strip()  # «James (novela)»: la aclaración es de Wikidata
        vistos[clave] = {**fila, 'obra': antes.get('obra') or obra or None, 'refs': max(antes.get('refs', 0), fila.get('refs', 0))}
    return list(vistos.values())


def _una_por_persona(filas, preferencia) -> list:
    """Quien firma con dos nombres (John Banville y Benjamin Black) tiene dos páginas y un solo premio: una fila, con la firma
    que prefiera `preferencia(autor, obra)` (mayor gana) y las demás en 'tambien'."""
    personas = {}
    for fila in filas:
        personas.setdefault((fila['autor'].get('wikidata') or fila['autor']['slug'], fila['anio']), []).append(fila)
    salida = []
    for grupo in personas.values():
        obra = next((f['obra'] for f in grupo if f['obra']), None)
        grupo.sort(key=lambda f: f['autor']['slug'])
        mejor = max(grupo, key=lambda f: preferencia(f['autor'], obra))
        salida.append({**mejor, 'obra': obra, 'refs': max(f['refs'] for f in grupo),
                       'tambien': [f['autor'] for f in grupo if f is not mejor]})
    return salida


def palmares(conf, datos, autores, preferencia=lambda autor, obra: 0) -> dict:
    """{slug del premio: [{'autor', 'anio', 'obra', 'tambien'}]} del más reciente al más antiguo, con los autores que tienen página.

    `autores`: los del catálogo (dicts con slug, nombre y wikidata)."""
    de_qid, fuera = qids(conf), {tuple(x) for x in conf.get('excluidos', ())}
    unicos = {p['slug'] for p in conf['premios'] if p.get('unico')}
    filas = {}
    for autor in autores:
        entrada = datos.get(autor['slug']) or {}
        if not entrada or entrada['qid'] != autor.get('wikidata'):
            continue
        for fila in _limpios({**f, 'premio': de_qid.get(f['premio'])} for f in entrada['premios']
                             if f['premio'] in de_qid and (f['premio'], autor['slug'], f.get('anio')) not in fuera):
            filas.setdefault(fila['premio'], []).append({'autor': autor, 'anio': fila['anio'], 'obra': fila.get('obra'), 'refs': fila.get('refs', 0)})
    filas = {slug: _una_por_persona(f, preferencia) for slug, f in filas.items()}
    for slug in unicos & set(filas):
        por_anio = {}
        for fila in filas[slug]:
            por_anio.setdefault(fila['anio'], []).append(fila)
        # Dos ganadores donde solo puede haber uno: Wikidata ha anotado a un finalista. Vale el único con referencia; si no se sabe cuál, ninguno.
        filas[slug] = [f for grupo in por_anio.values() for f in ([x for x in grupo if x['refs']] if len(grupo) > 1 else grupo)
                       if len(grupo) == 1 or sum(1 for x in grupo if x['refs']) == 1]
    return {slug: _ordenadas(f) for slug, f in filas.items()}


def con_pagina(conf, ganadores) -> list:
    """Los premios que tienen página, en el orden de la lista: [{**premio, 'url', 'filas', 'autores'}]."""
    salida = []
    for premio in conf['premios']:
        filas = ganadores.get(premio['slug']) or []
        gente = len({f['autor'].get('wikidata') or f['autor']['slug'] for f in filas})
        if gente >= MIN_AUTORES:
            salida.append({**premio, 'url': BASE + premio['slug'] + '/', 'filas': filas, 'autores': gente})
    return salida


def de_cada_autor(conf, ganadores, paginas) -> dict:
    """{slug del autor: [{'nombre', 'anio', 'obra', 'url' o None}]}, del más reciente al más antiguo."""
    nombre = {p['slug']: p['nombre'] for p in conf['premios']}
    url = {p['slug']: p['url'] for p in paginas}
    salida = {}
    for slug, filas in ganadores.items():
        for f in filas:
            for autor in (f['autor'], *f['tambien']):
                salida.setdefault(autor['slug'], []).append(
                    {'nombre': nombre[slug], 'anio': f['anio'], 'obra': f['obra'], 'url': url.get(slug)})
    return {a: sorted(p, key=lambda x: (-int(x['anio']), x['nombre'])) for a, p in salida.items()}
