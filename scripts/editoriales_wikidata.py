"""Enlaza las fichas de editorial con su entidad de Wikidata (CC0) sin inventar nada.

Fuente: Wikidata Query Service, entidades con la propiedad P3035 (prefijo de editor del ISBN). Un emparejamiento solo
se acepta si el nombre coincide EXACTO (normalizado) con la etiqueta o un alias Y se confirma con una segunda señal
independiente: algún libro del catálogo de esa editorial tiene un ISBN cuyo prefijo de editor pertenece a esa entidad,
o la web oficial comparte dominio. Sin segunda señal queda «sin confirmar» y no se publica.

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
    return _CACHE[clave].get(slug, {}).get('url', '')


def web_oficial(slug, root=ROOT):
    """Web oficial (P856) de una editorial emparejada y confirmada, o ''. Se pinta solo si el control la dio por viva."""
    wikidata_url(slug, root)
    return _CACHE[str(Path(root) / 'data/editoriales-wikidata.json')].get(slug, {}).get('web', '')


def descargar():
    req = urllib.request.Request(ENDPOINT + '?' + urllib.parse.urlencode({'query': QUERY, 'format': 'json'}), headers={'User-Agent': UA})
    filas = json.load(urllib.request.urlopen(req, timeout=180))['results']['bindings']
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
    lista = sorted((e for e in entidades.values() if e['prefijos']), key=lambda e: e['qid'])
    FUENTE.write_text(json.dumps({'fuente': 'Wikidata P3035 (CC0)', 'entidades': lista}, ensure_ascii=False, indent=0) + '\n', encoding='utf-8', newline='\n')
    print(f'{len(lista)} entidades con prefijo de editor guardadas')


def emparejar_datos(entidades, editoriales, libros):
    """Núcleo puro. entidades: lista de la fuente; editoriales: [{slug, name, website_url}]; libros: slug -> [isbn13].
    Devuelve (confirmadas, sin_confirmar, sin_candidato). Un nombre solo no basta: hace falta una segunda señal."""
    por_nombre = collections.defaultdict(set)
    for e in entidades:
        for n in [e['nombre']] + e['alias']:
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
    return resultado, sin_confirmar, sin_candidato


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
    SALIDA.write_text(json.dumps({'fuente': 'Wikidata (CC0), propiedad P3035', 'editoriales': resultado, 'sin_confirmar': sin_confirmar,
                                  'sin_candidato': sin_candidato}, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    print(f'{len(resultado)} confirmadas, {len(sin_confirmar)} sin confirmar, {len(sin_candidato)} sin candidato de {len(editoriales)}')


if __name__ == '__main__':
    {'descargar': descargar, 'emparejar': emparejar}[sys.argv[1] if len(sys.argv) > 1 else 'emparejar']()
