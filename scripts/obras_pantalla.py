"""Las obras de los libros llevadas al cine, a series o con banda sonora (data/reading-pantalla.json), una por obra de verdad.

Lo usan la construcción (página de cada obra) y scripts/reading-screen-texts.py (su texto propio): con dos cuentas distintas,
un texto podía quedarse sin página.
"""
import functools
import importlib.util
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

DATOS = 'data/reading-pantalla.json'
TEXTOS = 'data/reading-screen-texts'
# Parodias porno que Wikidata da por adaptaciones: ni en los datos ni en los textos
TITULO_ADULTO = re.compile(r'xxx|\bporn|\bhentai\b|\bpussy\b', re.I)
MAX_PIEZAS = 14  # una saga con decenas de adaptaciones (Poirot) enseña estas; las demás están en la página de su libro


def plano(texto):
    return ' '.join(re.findall(r'\w+', unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().lower()))


def corto(titulo):
    """El título sin edición ni subtítulo: «El principito: Incluye las acuarelas del autor» → «El principito»."""
    titulo = re.sub(r'-? \d{4}$', '', ' '.join(titulo.split()))
    titulo = re.sub(r'^serie (?!de )', '', titulo, flags=re.I)
    titulo = titulo.capitalize() if titulo.isupper() and len(titulo) > 4 else titulo
    return re.sub(r'(?:[(\[:]| - | n[º.]).*', '', titulo).strip(' .,') or titulo


@functools.lru_cache(maxsize=1)
def _tildes():
    spec = importlib.util.spec_from_file_location('tildes_pantalla', Path(__file__).resolve().parent / 'check-copy-tildes.py')
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.restore_accents


def leer(root):
    """Los datos, con las tildes que Wikidata se come en el nombre de la obra y el título de cada pieza («Corazon de tinta» dejó
    en rojo «Check content indexes» el 28/12). Todo el que lea el fichero pasa por aquí. Ni personas, ni papeles, ni discos."""
    ruta = Path(root) / DATOS
    datos = json.loads(ruta.read_text(encoding='utf-8')) if ruta.is_file() else {'libros': {}, 'obras': {}}
    for obra in datos['obras'].values():
        for cosa, campo in ((obra, 'nombre'), *((x, 'titulo') for x in obra.get('piezas') or ())):
            if cosa.get(campo):
                cosa[campo] = _tildes()(cosa[campo])
    return datos


def grupos(books, datos):
    """[{slug, nombre, obras, libros: [(orden, libro)], piezas, musica}], primero las que salen en más libros. `orden` 0: el
    libro es la obra; 1: es de su saga. Wikidata separa a veces la misma obra: con el mismo nombre y autor es una sola."""
    por_id, de_obra = {b['id']: b for b in books if b['estado'] == 'publicado'}, {}
    for libro_id, v in (datos.get('libros') or {}).items():
        for orden, clave in enumerate(('libro', 'saga')):
            for obra in v.get(clave) or ():
                if libro_id in por_id and (datos['obras'].get(obra) or {}).get('piezas'):
                    de_obra.setdefault(obra, {}).setdefault(libro_id, orden)
    # Los tomos que son una obra con sus propias películas: «La Comunidad del Anillo» también es de «El Señor de los Anillos».
    for obra, suyos in de_obra.items():
        for tomo in datos['obras'][obra].get('tomos') or ():
            for libro_id, orden in list((de_obra.get(tomo) or {}).items()):
                if orden == 0:
                    suyos.setdefault(libro_id, 1)
    juntos, de_saga = {}, {}
    # La de más libros da nombre y slug al grupo; las «de-…» (sin obra propia en Wikidata) van detrás.
    for obra, suyos in sorted(de_obra.items(), key=lambda x: (x[0].startswith('de-'), -len(x[1]), x[0])):
        propios = sorted((por_id[i] for i, orden in suyos.items() if orden == min(suyos.values())), key=lambda b: (len(b['titulo']), b['id']))
        sagas = Counter(n for b in propios if (n := (b.get('saga_amazon') or {}).get('nombre'))) if min(suyos.values()) else None
        nombre = corto(datos['obras'][obra].get('nombre') or '')
        # Wikidata la llama a veces de otra forma que sus libros («A Christmas Carol», «Diary of a Wimpy Kid»): manda el libro.
        titulos = Counter(corto(b['titulo']) for b in propios if not re.match(r'(?:pack|estuche)\b', b['titulo'], re.I))
        con_nombre = sum(plano(nombre) in plano(por_id[i]['titulo']) for i in suyos) if nombre else 0
        if sagas and not con_nombre:
            nombre = corto(sagas.most_common(1)[0][0])
        elif titulos and not min(suyos.values()):
            comun = max(titulos, key=lambda t: (titulos[t], -len(t)))
            nombre = comun if titulos[comun] > con_nombre else nombre
        nombre = nombre or corto(propios[0]['titulo'])
        autores = {plano(a) for i in suyos for a in por_id[i]['autores']}
        clave = re.sub(r' [0-9]{1,2}$', '', plano(nombre))  # «Los Juegos del Hambre 1» es la misma obra
        grupo = next((g for g in juntos.get(clave, ()) if g['autores'] & autores), None)
        # Tomos sueltos con las mismas películas de saga y los mismos libros: es la saga («Las dos torres»).
        firma = frozenset(suyos) if min(suyos.values()) else None
        grupo = grupo or de_saga.get(firma)
        if grupo is None:
            grupo = {'nombre': nombre[:1].upper() + nombre[1:], 'autores': set(), 'obras': [], 'libros': {}}
            juntos.setdefault(clave, []).append(grupo)
        if firma:
            de_saga.setdefault(firma, grupo)
        grupo['obras'].append(obra)
        grupo['autores'] |= autores
        for i, orden in suyos.items():
            grupo['libros'][i] = min(orden, grupo['libros'].get(i, orden))
    # Con los mismos libros es la misma página, y una «de-…» metida en otra obra de su autor también («Greg» en «Diario de Greg»).
    lista = [g for gs in juntos.values() for g in gs]
    def peso(g):  # la principal: la que da título a más libros; la saga, si la nombran (sí «El Señor de los Anillos», no «Libros de Oz»)
        tomos = bool(datos['obras'][g['obras'][0]].get('tomos'))
        titula = sum(orden == 0 for orden in g['libros'].values())
        nombran = sum(plano(por_id[i]['titulo']).startswith(plano(g['nombre'])) for i in g['libros']) if tomos else 0
        return not g['obras'][0].startswith('de-'), max(titula, nombran), tomos, len(g['libros'])

    for g in sorted(lista, key=peso):
        suelta = g['obras'][0].startswith('de-')
        dentro = [x for x in lista if x is not g and x['autores'] & g['autores'] and (
            set(g['libros']) == set(x['libros']) or suelta and not x['obras'][0].startswith('de-') and set(g['libros']) < set(x['libros']))]
        if dentro:
            otra = max(dentro, key=lambda x: (-len(x['libros']), peso(x)))
            otra['obras'] += g['obras']
            for i, orden in g['libros'].items():
                otra['libros'][i] = min(orden, otra['libros'][i])
            lista.remove(g)
    # La saga reúne las películas de sus tomos: «El Señor de los Anillos» las tiene en Wikidata repartidas por volúmenes.
    tomos = {o: list(x['tomos']) for o, x in datos['obras'].items() if x.get('tomos')}
    for libro_id, v in (datos.get('libros') or {}).items():
        for saga in v.get('saga') or ():
            for tomo in v.get('libro') or ():
                if libro_id in por_id and tomo != saga and tomo not in tomos.setdefault(saga, []):
                    tomos[saga].append(tomo)
    salida = []
    for g in sorted(lista, key=lambda g: (-len(g['libros']), g['obras'][0])):
        piezas, musica = {}, {}
        for obra in g['obras']:
            for x in datos['obras'][obra]['piezas']:
                piezas.setdefault(x['id'], x)
            for m in datos['obras'][obra].get('musica') or ():
                musica.setdefault(m['asin'], m)
        for tomo in sorted({t for obra in g['obras'] for t in tomos.get(obra, ())} - set(g['obras'])):
            suyo = datos['obras'].get(tomo) or {}
            for x in suyo.get('piezas') or ():
                if len(piezas) < MAX_PIEZAS:
                    piezas.setdefault(x['id'], x)
            for m in suyo.get('musica') or ():
                musica.setdefault(m['asin'], m)
        salida.append({'slug': g['obras'][0].lower(), 'nombre': g['nombre'], 'obras': g['obras'], 'piezas': list(piezas.values()), 'musica': list(musica.values()),
                       'libros': [(orden, por_id[i]) for i, orden in sorted(g['libros'].items(), key=lambda x: (x[1], x[0]))]})
    return salida


def leer_textos(root):
    """{slug: texto propio}, con los campos que pinta la página; uno incompleto se ignora con aviso."""
    textos = {}
    for ruta in sorted((Path(root) / TEXTOS).glob('*.json')):
        try:
            t = json.loads(ruta.read_text(encoding='utf-8'))
            bien = t['slug'] == ruta.stem and t['identificado'] is True and all(isinstance(t[k], str) and t[k] for k in ('intro', 'diferencias', 'leer_o_ver')) \
                and all(p['id'] and p['texto'] for p in t['piezas']) and all(q['pregunta'] and q['respuesta'] for q in t['faq']) \
                and all(f['titulo'] and re.fullmatch(r'https://[^\s<>"]+', f['url']) for f in t['fuentes'])
        except (KeyError, TypeError, ValueError):
            bien = False
        if bien:
            textos[ruta.stem] = t
        else:
            print(f'::warning::{ruta.name}: texto de película ignorado (incompleto o roto)', flush=True)
    return textos
