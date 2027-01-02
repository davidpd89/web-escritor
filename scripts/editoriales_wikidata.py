"""Enlaza las fichas de editorial con su entidad de Wikidata (CC0) sin inventar nada.

Fuente: Wikidata Query Service. Dos consultas: las entidades con la propiedad P3035 (prefijo de editor del ISBN) y, desde
el 27/12/2026, las de tipo editorial o sello de los países de lengua española, con su año de fundación, sede y web. Un
emparejamiento solo se acepta si el nombre coincide EXACTO (normalizado) con la etiqueta o un alias Y se confirma con una
segunda señal independiente: algún libro del catálogo de esa editorial tiene un ISBN cuyo prefijo de editor pertenece a
esa entidad, la web oficial comparte dominio o, si es la única entidad con ese nombre, la mayoría de sus libros tienen el
ISBN del país de la entidad. Sin segunda señal queda «sin confirmar» y no se publica.

Uso:
  python scripts/editoriales_wikidata.py descargar   # consulta Wikidata y guarda data/editoriales-wikidata-fuente.json
  python scripts/editoriales_wikidata.py emparejar   # escribe data/editoriales-wikidata.json (sin red)
"""
import collections
import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
FUENTE = ROOT / 'data/editoriales-wikidata-fuente.json'
SALIDA = ROOT / 'data/editoriales-wikidata.json'
ENDPOINT = 'https://query.wikidata.org/sparql'
UA = 'web-escritor-catalogo/1.0 (carga en lote de editoriales; CC0)'

QUERY = '''SELECT ?e ?eLabel ?prefix ?parentLabel ?web (GROUP_CONCAT(DISTINCT ?alias; separator="|") AS ?aliases) WHERE {
  ?e wdt:P3035 ?prefix.
  OPTIONAL { ?e wdt:P749 ?parent. }
  OPTIONAL { ?e wdt:P856 ?web. }
  OPTIONAL { ?e skos:altLabel ?alias. FILTER(LANG(?alias) IN ("es","en")) }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en". }
} GROUP BY ?e ?eLabel ?prefix ?parentLabel ?web'''


# País de la entidad → comienzo del ISBN que asigna su agencia.
PAISES = {'Q29': ('97884', '97913'), 'Q96': ('978968', '978970', '978607'), 'Q414': ('978950', '978987', '978631'),
          'Q739': ('978958', '978628'), 'Q298': ('978956',), 'Q419': ('978612', '9789972'), 'Q77': ('9789974', '9789915'),
          'Q717': ('978980',), 'Q736': ('9789942', '9789978'), 'Q241': ('978959',)}
# Editorial, editorial de libros, sello, editorial universitaria, de cómic… (P31)
TIPOS = ('Q2085381', 'Q1320047', 'Q2608849', 'Q149985', 'Q1114515', 'Q2996394', 'Q3918409')
QUERY_HISPANAS = '''SELECT ?e ?eLabel ?pais ?fund ?sedeLabel ?web ?grupoLabel ?art (GROUP_CONCAT(DISTINCT ?n; separator="|") AS ?nombres) WHERE {
  VALUES ?tipo { %s } ?e wdt:P31 ?tipo . VALUES ?pais { %s } ?e wdt:P17|wdt:P495|(wdt:P159/wdt:P17) ?pais .
  ?e rdfs:label|skos:altLabel ?n . FILTER(LANG(?n) IN ("es","en","ca","mul","gl","eu"))
  OPTIONAL { ?e wdt:P571 ?fund } OPTIONAL { ?e wdt:P159 ?sede } OPTIONAL { ?e wdt:P856 ?web } OPTIONAL { ?e wdt:P749 ?grupo }
  OPTIONAL { ?art schema:about ?e ; schema:isPartOf <https://es.wikipedia.org/> }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,en,ca,mul". }
} GROUP BY ?e ?eLabel ?pais ?fund ?sedeLabel ?web ?grupoLabel ?art''' % (
    ' '.join('wd:' + t for t in TIPOS), ' '.join('wd:' + p for p in PAISES))


# P159 a veces es la calle, el edificio o el país, no la ciudad («Avenida Diagonal», «Casa de la Ciudad de Barcelona»).
NO_ES_CIUDAD = re.compile(r'(?i)^(?:avenida|calle|plaza|paseo|casa|edificio|campus|universidad|palacio|torre)\b|'
                          r'^(?:España|México|Argentina|Colombia|Chile|Perú|Uruguay|Venezuela|Ecuador|Cuba|Manoteras)$')


def normalizar(texto):
    t = unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode().lower()
    t = re.sub(r'[^a-z0-9]+', ' ', t)  # antes de quitar «s a», «s l»: vienen como «S.A.», «S.L.»
    t = re.sub(r'\b(editorial|ediciones|edicions|ed|s l|s a|sl|sa|slu|y|and)\b', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def host(url):
    m = re.match(r'https?://(?:www\.)?([^/:?#]+)', url or '')
    return m.group(1).lower() if m else ''


_CACHE = {}


def wikidata_url(slug, root=ROOT):
    """URL de Wikidata de una editorial ya emparejada y confirmada, o '' (las demás no se enlazan)."""
    path = Path(root) / 'data/editoriales-wikidata.json'
    clave = str(path)
    if clave not in _CACHE:
        _CACHE[clave] = json.loads(path.read_text(encoding='utf-8'))['editoriales'] if path.exists() else {}
        logos = Path(root) / 'data/reading-publisher-logos.json'  # quien abre esas webs anota las que ya son de otro
        ocupadas = json.loads(logos.read_text(encoding='utf-8')).get('webs_ocupadas', {}) if logos.exists() else {}
        for e in _CACHE[clave].values():
            if host(e.get('web')) in ocupadas:
                del e['web']
    return _CACHE[clave].get(slug, {}).get('url', '')


def web_oficial(slug, root=ROOT):
    """Web oficial (P856) de una editorial emparejada y confirmada, o ''. Se pinta solo si el control la dio por viva
    y no está entre las `webs_ocupadas`: dominios caducados que ahora son de otro (scripts/editoriales_logos.py)."""
    wikidata_url(slug, root)
    return _CACHE[str(Path(root) / 'data/editoriales-wikidata.json')].get(slug, {}).get('web', '')


def datos_publicos(slug, root=ROOT):
    """{'fundacion': 1949, 'sede': 'Barcelona', 'articulo': 'https://es.wikipedia.org/…'} de una editorial emparejada, o {}."""
    wikidata_url(slug, root)
    e = _CACHE[str(Path(root) / 'data/editoriales-wikidata.json')].get(slug, {})
    return {k: e[k] for k in ('fundacion', 'sede', 'articulo') if e.get(k)}


def consultar(query):
    req = urllib.request.Request(ENDPOINT, data=urllib.parse.urlencode({'query': query}).encode(),
                                 headers={'User-Agent': UA, 'Accept': 'application/sparql-results+json'})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return [{k: v['value'] for k, v in fila.items()} for fila in json.load(resp)['results']['bindings']]


def sumar_hispanas(entidades, filas):
    """Añade a `entidades` (qid → entidad) las de la segunda consulta. Un dato que Wikidata da con dos valores distintos
    (dos fechas de fundación, dos sedes) no se elige: se deja fuera."""
    vistos = collections.defaultdict(lambda: collections.defaultdict(set))
    for f in filas:
        qid = f['e'].rsplit('/', 1)[-1]
        nombre = f.get('eLabel') or ''
        nombre = f['nombres'].split('|')[0] if re.fullmatch(r'Q\d+', nombre) else nombre
        e = entidades.setdefault(qid, {'qid': qid, 'nombre': nombre, 'prefijos': [],
                                       'grupo': '', 'web': '', 'alias': []})
        e['alias'] = sorted({*e['alias'], *(n for n in f['nombres'].split('|') if n and n != e['nombre'])})
        e['paises'] = sorted({*e.get('paises', []), f['pais'].rsplit('/', 1)[-1]})
        if re.match(r'\d{4}-', f.get('fund') or ''):
            vistos[qid]['fundacion'].add(int(f['fund'][:4]))
        for clave, campo in (('sedeLabel', 'sede'), ('art', 'articulo')):
            if f.get(clave) and not re.fullmatch(r'Q\d+', f[clave]) and not (campo == 'sede' and NO_ES_CIUDAD.search(f[clave])):
                vistos[qid][campo].add(f[clave])
        if f.get('web') and not e['web']:
            e['web'] = f['web']
        if f.get('grupoLabel') and not e['grupo'] and not re.fullmatch(r'Q\d+', f['grupoLabel']):
            e['grupo'] = f['grupoLabel']
    for qid, campos in vistos.items():
        entidades[qid].update({k: next(iter(v)) for k, v in campos.items() if len(v) == 1})


def descargar():
    filas = [{k: {'value': v} for k, v in f.items()} for f in consultar(QUERY)]
    entidades = {}
    for f in filas:
        qid = f['e']['value'].rsplit('/', 1)[-1]
        e = entidades.setdefault(qid, {'qid': qid, 'nombre': f['eLabel']['value'], 'prefijos': [], 'grupo': '', 'web': '', 'alias': []})
        p = f['prefix']['value']
        if p.count('-') >= 2 and p not in e['prefijos']:
            e['prefijos'].append(p)
        if f.get('parentLabel') and not e['grupo'] and not re.fullmatch(r'Q\d+', f['parentLabel']['value']):
            e['grupo'] = f['parentLabel']['value']
        if f.get('web') and not e['web']:
            e['web'] = f['web']['value']
        for a in (f.get('aliases', {}).get('value') or '').split('|'):
            if a and a not in e['alias']:
                e['alias'].append(a)
    entidades = {q: e for q, e in entidades.items() if e['prefijos']}
    sumar_hispanas(entidades, consultar(QUERY_HISPANAS))
    lista = sorted(entidades.values(), key=lambda e: e['qid'])
    FUENTE.write_text(json.dumps({'fuente': 'Wikidata (CC0): P3035 y editoriales hispanas', 'entidades': lista}, ensure_ascii=False, indent=0) + '\n', encoding='utf-8', newline='\n')
    print(f'{len(lista)} entidades guardadas')


def emparejar_datos(entidades, editoriales, libros):
    """Núcleo puro. entidades: lista de la fuente; editoriales: [{slug, name, website_url}]; libros: slug -> [isbn13].
    Devuelve (confirmadas, sin_confirmar, sin_candidato). Un nombre solo no basta: hace falta una segunda señal."""
    por_nombre = collections.defaultdict(set)
    for e in entidades:
        for n in [e['nombre']] + e['alias']:
            if len(normalizar(n)) > 2:  # «Ediciones B» queda en «b»: no identifica a nadie
                por_nombre[normalizar(n)].add(e['qid'])
    por_qid = {e['qid']: e for e in entidades}
    largos = sorted({len(p.replace('-', '')) for e in entidades for p in e['prefijos']})
    resultado, sin_confirmar, sin_candidato = {}, [], []
    for r in editoriales:
        slug = r['slug']
        candidatos = por_nombre.get(normalizar(r['name']), set())
        if not candidatos:
            sin_candidato.append(slug)
            continue
        confirmados = []
        for qid in sorted(candidatos):
            e = por_qid[qid]
            prefijos_e = {p.replace('-', '') for p in e['prefijos']}
            por_isbn = any(i[:n] in prefijos_e for i in libros.get(slug, []) for n in largos)
            por_web = bool(host(e['web']) and host(e['web']) == host(r.get('website_url')))
            if por_isbn or por_web:
                confirmados.append((qid, 'isbn' if por_isbn else 'web'))
        if (not confirmados and len(candidatos) == 1 and mismo_pais(por_qid[min(candidatos)], libros.get(slug, []))
                and se_llama(r['name'], por_qid[min(candidatos)])):
            confirmados = [(min(candidatos), 'pais')]
        if len(confirmados) != 1:
            sin_confirmar.append({'slug': slug, 'candidatos': sorted(candidatos), 'confirmados': len(confirmados)})
            continue
        qid, via = confirmados[0]
        e = por_qid[qid]
        resultado[slug] = {'qid': qid, 'url': f'https://www.wikidata.org/wiki/{qid}', 'nombre_wikidata': e['nombre'],
                           'grupo_wikidata': e['grupo'], 'confirmado_por': via}
        # La web oficial (P856) viaja con el emparejado: 25/12, 144 sellos con más de 20 libros salían sin otra fuente
        # que una tienda teniéndola en Wikidata. Solo https (la ficha no enlaza http) y solo de entidades confirmadas.
        if re.match(r'https://[^\s<>"]+$', e.get('web') or ''):
            resultado[slug]['web'] = e['web']
        resultado[slug].update({k: e[k] for k in ('fundacion', 'sede', 'articulo') if e.get(k)})
    # Dos fichas nuestras con la misma entidad («Norma Editorial», «Norma S.A. Editorial»): la que da nombre a la web
    # («Colex», colex.es), si no la del nombre principal («Ediciones Destino», no «Destino Infantil»), si no la de más libros.
    nombres = {r['slug']: normalizar(r['name']) for r in editoriales}

    def rango(slug, x):
        return (nombres[slug].replace(' ', '') not in host(por_qid[x['qid']]['web']),
                nombres[slug] != normalizar(x['nombre_wikidata']), -len(libros.get(slug, [])), slug)

    por_entidad = collections.defaultdict(list)
    for slug, x in resultado.items():
        por_entidad[x['qid']].append(slug)
    for slugs in por_entidad.values():
        for slug in sorted(slugs, key=lambda s: rango(s, resultado[s]))[1:]:
            sin_confirmar.append({'slug': slug, 'candidatos': [resultado.pop(slug)['qid']], 'confirmados': 0})
    return resultado, sorted(sin_confirmar, key=lambda x: x['slug']), sin_candidato


def se_llama(nombre, entidad):
    """Un alias suelto no basta con la señal del país: «Caduceus» es un sello de Grupo Ígneo, no el grupo. El nombre
    principal comparte alguna palabra, o la web lo lleva en la dirección (Colex, «Constitución y Leyes», colex.es)."""
    mio = normalizar(nombre)
    return bool(set(mio.split()) & set(normalizar(entidad['nombre']).split())) or mio.replace(' ', '') in host(entidad['web'])


def mismo_pais(entidad, isbns):
    """¿La mayoría de sus libros (2 o más) llevan el ISBN del país de la entidad?"""
    inicios = tuple(i for p in entidad.get('paises', []) for i in PAISES.get(p, ()))
    return bool(inicios) and len(isbns) >= 2 and 2 * sum(i.startswith(inicios) for i in isbns) > len(isbns)


def emparejar():
    import reading_catalogue_store as store
    entidades = json.loads(FUENTE.read_text(encoding='utf-8'))['entidades']
    libros = collections.defaultdict(list)
    for b in store.load(ROOT / 'data/reading-catalogue.json')['libros']:
        slug = b.get('editorial_catalogo_slug') or b.get('editorial_slug')
        if b['estado'] == 'publicado' and slug:
            libros[slug].append(b['isbn13'])
    # Dos listas de fichas: las que aceptan manuscritos (editoriales.json) y las del catálogo (reading-publishers.json).
    editoriales = {r['slug']: {'slug': r['slug'], 'name': r['name'], 'website_url': r.get('website_url')}
                   for r in json.loads((ROOT / 'data/editoriales.json').read_text(encoding='utf-8'))['publishers']}
    for r in json.loads((ROOT / 'data/reading-publishers.json').read_text(encoding='utf-8'))['editoriales']:
        editoriales.setdefault(r['slug'], {'slug': r['slug'], 'name': r['nombre'], 'website_url': None})
    resultado, sin_confirmar, sin_candidato = emparejar_datos(entidades, [editoriales[k] for k in sorted(editoriales)], libros)
    SALIDA.write_text(json.dumps({'fuente': 'Wikidata (CC0)', 'editoriales': resultado, 'sin_confirmar': sin_confirmar,
                                  'sin_candidato': sin_candidato}, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    print(f'{len(resultado)} confirmadas, {len(sin_confirmar)} sin confirmar, {len(sin_candidato)} sin candidato de {len(editoriales)}')


if __name__ == '__main__':
    {'descargar': descargar, 'emparejar': emparejar}[sys.argv[1] if len(sys.argv) > 1 else 'emparejar']()
