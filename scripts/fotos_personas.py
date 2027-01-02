"""Fotos de quienes actúan, dirigen o ponen música en las películas y series de los libros (data/reading-personas-fotos.json).

La persona no se busca por su nombre, que puede ser de varias: se pregunta a Wikidata quién figura en el reparto, la
dirección o la música de sus mismas películas, y de ahí sale su retrato (P18). Solo entra con licencia libre y va al almacén
de portadas, como las fotos de autor. El QID guardado dice también si es
la misma persona que un autor del catálogo con ese nombre.

Quien traduce, ilustra o narra no tiene películas con las que comprobarlo (Wikidata no liga traductores a ediciones): entra solo
si su nombre es poco corriente, es de una única persona en Wikidata y esa persona tiene ese oficio. Va aparte (`oficios`).

python scripts/fotos_personas.py [--maximo N]
"""
import argparse
import datetime as dt
import json
import re
import sys
import urllib.parse
from collections import Counter, defaultdict
from importlib import util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import libros_en_pantalla  # noqa: E402
import oficios_libro  # noqa: E402
import reading_catalogue_store  # noqa: E402
import reading_cover_store as cover_store  # noqa: E402

_spec = util.spec_from_file_location('fotos_personas_autores', ROOT / 'scripts/enrich-reading-authors.py')
autores = util.module_from_spec(_spec)
_spec.loader.exec_module(autores)

DATOS = 'data/reading-personas-fotos.json'
PANTALLA = 'data/reading-pantalla.json'
PROPIEDAD = {'reparto': 'P161', 'direccion': 'P57', 'musica': 'P86'}
# Wikidata enlazó a la música de una serie a un futbolista de su mismo nombre (01/01): su oficio tiene que ser de esto.
OFICIO = 'actor|actress|direct|compos|music|film|sing|screen|conduct|comed|danc|perform|theat|televis|animat'
NO_ES_SU_CARA = re.compile(r'poster|cartel|busto', re.I)  # además de lo que tampoco vale para un autor
LADO_MINIMO = 120  # por debajo, ampliada en la ficha, es una mancha
# Miradas una a una (01/01): salen varias personas, otra distinta, un objeto o una caricatura, o no se ve la cara. Va el
# fichero y no la persona: si Wikidata le pone otra foto, se vuelve a probar.
DESCARTADAS = frozenset((
    'Bundesarchiv B 145 Bild-P097042, Verleihung der Berliner Kunstpreise.jpg',
    'Bundesarchiv Bild 183-N1215-0008, Berlin, Solidaritätskonzert im "Berliner Ensemble".jpg',
    'Busto de Manuel Esperón G. (2024).jpg',
    'Carlo Savina, Gianni Ravera, Bruno Rosettani, Vittorio Tognarelli, Nella Colombo.jpg',
    'Dictator charlie4.jpg',
    'El mentir de los demás.jpg',
    'F. Martin Thornton (cropped).jpg',
    'Ford Escort (Demon Tweeks).jpg',
    'Freaks (1932 film poster).jpg',
    'Geoff Collins 1950.jpg',
    'Geoffrey Burgon at Hales Grove.jpg',
    'Graeme revell.jpg',
    'InBleakMidWPicCen151223 (19 of 26) (53400670974).jpg',
    'Ingrid Pitt in Beyond the Rave.jpg',
    'Little Lord Fauntleroy (1936) 4.jpg',
    'Malcolm Arnold.jpg',
    'Mike Todd Frank Sinatra Around the World in 80 Days 1956.JPG',
    'Minoru Chiaki - from, Making of Throne of Blood Scan10020-1 (cropped).jpg',
    'Nicole Garcia, Jeanne Moreau, Cyrille Thouvenin et Josée Dayan sur le tournage des "Parents Terribles" (2003).jpg',
    'Omar the Tentmaker (1922) 1.jpg',
    'Ongaku kigeki horoyoi jinsei.jpg',
    'Paco-Sagarzazu-zinemira.jpg',
    'Suds Mary Pickford Jack Dillon 03 Harold Goodwin.png',
    'Tangerine Dream 1980something (12882520393).jpg',
    'Theo-Lingen.jpg',
    'Wuthering Heights 1920.jpg',
    'Байкове кладовище (діячі кіно) 08.jpg',
))
REPASO_DIAS = 90  # quien no tenía foto se vuelve a mirar
# Medido el 02/01/2027: de 1.880 sin foto, 142 dan con una sola persona con retrato y 84 pasan las tres condiciones.
OFICIO_DE_LIBRO = {'traductores': 'translat', 'ilustradores': 'illustrat|comic|cartoon|graphic|draughts|drafts',
                   'narradores': 'actor|actress|voice|narrat|dub|announc'}
TOCAYOS_MAXIMO = 0.5  # oficios_libro.homonimos_esperados: «Pablo Martín Sánchez», 3,7; «Miguel Sáenz», 0,27
LOTE_NOMBRES = 350


def leer(root=ROOT):
    """{'fotos': {slug: {nombre, qid, foto}}, 'sin_foto': {slug: fecha}}"""
    ruta = root / DATOS
    return json.loads(ruta.read_text(encoding='utf-8')) if ruta.is_file() else {'fotos': {}, 'sin_foto': {}}


def personas(pantalla):
    """{slug: {'nombre', 'piezas': {id}}} de quienes salen en dos películas o series o más: con una no hay página."""
    gente = {}
    for x in {x['id']: x for o in pantalla['obras'].values() for x in o['piezas']}.values():
        for campo in PROPIEDAD:
            for nombre in x.get(campo) or ():
                slug = oficios_libro.llave(nombre)
                if slug and not oficios_libro.NO_PERSONA.search(nombre):
                    p = gente.setdefault(slug, {'nombres': Counter(), 'piezas': set()})
                    p['nombres'][nombre] += 1
                    p['piezas'].add(x['id'])
    return {s: {'nombre': p['nombres'].most_common(1)[0][0], 'piezas': p['piezas']} for s, p in gente.items() if len(p['piezas']) > 1}


def candidatas(gente, filas):
    """{slug: (QID, fichero de Commons)}: la persona de Wikidata con ese nombre en más películas suyas. Si dos empatan, ninguna."""
    en_pieza, ficheros = defaultdict(set), defaultdict(set)
    for fila in filas:
        en_pieza[fila['f'], oficios_libro.llave(fila['l'])].add(fila['p'])
        ficheros[fila['p']].add(urllib.parse.unquote(fila['img'].rsplit('/', 1)[-1]).replace('_', ' '))
    salida = {}
    for slug, p in gente.items():
        votos = Counter(q for pieza in p['piezas'] for q in en_pieza.get((pieza, slug), ())).most_common(2)
        if votos and (len(votos) == 1 or votos[0][1] > votos[1][1]):
            salida[slug] = (votos[0][0], sorted(ficheros[votos[0][0]])[0])
    return salida


def preguntar(piezas):
    valores = ' '.join('wd:' + q for q in sorted(piezas))
    return [fila for p in PROPIEDAD.values() for fila in libros_en_pantalla.consulta(
        f'SELECT DISTINCT ?f ?p ?l ?img WHERE {{ VALUES ?f {{ {valores} }} ?f wdt:{p} ?p . ?p wdt:P18 ?img . '
        '?p rdfs:label ?l . FILTER(LANG(?l) IN ("es", "en", "mul")) '
        f'?p wdt:P106 ?o . ?o rdfs:label ?ol . FILTER(LANG(?ol) = "en" && REGEX(?ol, "{OFICIO}", "i")) }}')]


def es_retrato(fichero):
    return not (fichero in DESCARTADAS or autores.NOT_PORTRAIT.search(fichero) or NO_ES_SU_CARA.search(fichero))


def pendientes(gente, datos, hoy):
    limite = (hoy - dt.timedelta(days=REPASO_DIAS)).isoformat()
    return {s: p for s, p in gente.items() if s not in datos['fotos'] and datos['sin_foto'].get(s, '') < limite}


def guardar(datos, root=ROOT):
    (root / DATOS).write_text(json.dumps(datos, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8', newline='')


def _bajar_fotos(orden, halladas, fotos, sin_foto, prefijo, cuenta, root, hoy, maximo, stop, log, bajar):
    with cover_store.lote(root):
        for slug, p in orden:
            if stop() or (maximo is not None and cuenta['miradas'] >= maximo):
                break
            cuenta['miradas'] += 1
            qid, fichero = halladas.get(slug, (None, ''))
            try:
                foto = bajar('File:' + fichero, prefijo + slug, root) if qid and es_retrato(fichero) else None
            except Exception as exc:  # noqa: BLE001 - una descarga caída se repite en la siguiente pasada
                cuenta['errores'] += 1
                log(f'Foto de {slug}: {type(exc).__name__}: {exc}')
                continue
            if foto and min(foto['ancho'], foto['alto']) >= LADO_MINIMO:
                fotos[slug] = {'nombre': p['nombre'], 'qid': qid, 'foto': foto, **({'oficios': p['oficios']} if 'oficios' in p else {})}
                sin_foto.pop(slug, None)
                cuenta['fotos'] += 1
            else:
                sin_foto[slug] = hoy.isoformat()


def gente_de_oficio(books, con_foto=frozenset()):
    """{slug: {'nombre', 'oficios', 'libros'}} de quienes traducen, ilustran o narran y no tienen foto en su ficha de autor."""
    gente, tocayos = {}, oficios_libro.homonimos_esperados(books)
    for oficio in oficios_libro.OFICIOS:
        for p in oficios_libro.personas(books, oficio, lambda b: (b['titulo'], (b['autores'] or [''])[0])):
            if p['slug'] not in con_foto and tocayos(p['slug']) <= TOCAYOS_MAXIMO:
                x = gente.setdefault(p['slug'], {'nombre': p['nombre'], 'oficios': [], 'libros': 0})
                x['oficios'].append(oficio)
                x['libros'] += len(p['libros'])
    return gente


def candidatas_de_oficio(gente, con_retrato, tocayos):
    """{slug: (QID, fichero, oficios)}. `con_retrato`: filas {l, p, img, ol}; `tocayos`: {l, p} de toda persona con ese nombre."""
    quienes, fichero, trabajos = defaultdict(set), {}, defaultdict(set)
    for fila in [*con_retrato, *tocayos]:
        quienes[oficios_libro.llave(fila['l'])].add(fila['p'])
    for fila in con_retrato:
        nombre = urllib.parse.unquote(fila['img'].rsplit('/', 1)[-1]).replace('_', ' ')
        fichero[fila['p']] = min(nombre, fichero.get(fila['p'], nombre))
        trabajos[fila['p']].add(fila['ol'])
    salida = {}
    for slug, p in gente.items():
        if len(quienes[slug]) != 1 or (qid := next(iter(quienes[slug]))) not in fichero:
            continue
        suyos = [o for o in p['oficios'] if any(re.search(OFICIO_DE_LIBRO[o], t, re.I) for t in trabajos[qid])]
        if suyos:
            salida[slug] = (qid, fichero[qid], suyos)
    return salida


def _valores(nombres, idiomas):
    return ' '.join(f'{json.dumps(n, ensure_ascii=False)}@{i}' for n in nombres for i in idiomas)


def preguntar_oficios(gente):
    """(con retrato y oficio, todos los que se llaman igual). Lo segundo, solo de quienes salen en lo primero."""
    nombres, filas = sorted({p['nombre'] for p in gente.values()}), []
    for i in range(0, len(nombres), LOTE_NOMBRES):
        filas += libros_en_pantalla.consulta(
            f'SELECT DISTINCT ?l ?p ?img ?ol WHERE {{ VALUES ?l {{ {_valores(nombres[i:i + LOTE_NOMBRES], ("es", "en", "mul"))} }} '
            '?p rdfs:label ?l . ?p wdt:P31 wd:Q5 . ?p wdt:P18 ?img . ?p wdt:P106 ?o . ?o rdfs:label ?ol . FILTER(LANG(?ol) = "en") }')
    vistos = sorted({f['l'] for f in filas})
    return filas, libros_en_pantalla.consulta(
        f'SELECT DISTINCT ?l ?p WHERE {{ VALUES ?l {{ {_valores(vistos, ("es", "en", "mul", "ca", "gl", "pt"))} }} '
        '?p rdfs:label ?l . ?p wdt:P31 wd:Q5 . }') if vistos else []


def run_oficios(books, root=ROOT, *, hoy=None, maximo=None, stop=lambda: False, log=print, filas=None, bajar=None):
    """Como `run`, para quien traduce, ilustra o narra. Primero, quien tiene más libros."""
    hoy, bajar, datos = hoy or dt.date.today(), bajar or autores.photo_file, leer(root)
    suyos = {'fotos': datos.get('oficios', {}), 'sin_foto': datos.get('sin_foto_oficios', {})}
    fichas = root / 'data/reading-authors.json'
    con_foto = {oficios_libro.llave(a['nombre']) for a in json.loads(fichas.read_text(encoding='utf-8'))['autores'] if a.get('foto')} if fichas.is_file() else set()
    gente = gente_de_oficio(books, con_foto)
    for slug in [s for s, x in suyos['fotos'].items() if not cover_store.exists(x['foto']['url'], root)]:
        del suyos['fotos'][slug]
    faltan = pendientes(gente, suyos, hoy)
    cuenta = Counter(personas=len(gente), pendientes=len(faltan))
    if not faltan or stop():
        return dict(cuenta)
    halladas = candidatas_de_oficio(faltan, *(preguntar_oficios(faltan) if filas is None else filas))
    for slug, (_, _, oficios) in halladas.items():
        faltan[slug] = {**faltan[slug], 'oficios': oficios}
    orden = sorted(faltan.items(), key=lambda t: (-t[1]['libros'], t[0]))
    _bajar_fotos(orden, {s: x[:2] for s, x in halladas.items()}, suyos['fotos'], suyos['sin_foto'], 'oficio-', cuenta, root, hoy, maximo, stop, log, bajar)
    guardar({**datos, 'oficios': suyos['fotos'], 'sin_foto_oficios': suyos['sin_foto']}, root)
    return dict(cuenta)


def run(root=ROOT, *, hoy=None, maximo=None, stop=lambda: False, log=print, filas=None, bajar=None):
    """Una pasada: pregunta por los que faltan, baja sus fotos (primero quien sale en más películas) y guarda."""
    hoy, bajar, datos = hoy or dt.date.today(), bajar or autores.photo_file, leer(root)
    gente = personas(json.loads((root / PANTALLA).read_text(encoding='utf-8')))
    for slug in [s for s, x in datos['fotos'].items() if not cover_store.exists(x['foto']['url'], root)]:
        del datos['fotos'][slug]  # la ficha llegó sin su imagen: se vuelve a pedir
    faltan = pendientes(gente, datos, hoy)
    cuenta = Counter(personas=len(gente), pendientes=len(faltan))
    if not faltan or stop():
        return dict(cuenta)
    halladas = candidatas(faltan, preguntar({q for p in faltan.values() for q in p['piezas']}) if filas is None else filas)
    orden = sorted(faltan.items(), key=lambda t: (-len(t[1]['piezas']), t[0]))
    _bajar_fotos(orden, halladas, datos['fotos'], datos['sin_foto'], 'persona-', cuenta, root, hoy, maximo, stop, log, bajar)
    guardar(datos, root)
    return dict(cuenta)


if __name__ == '__main__':
    opciones = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opciones.add_argument('--maximo', type=int)
    tope = opciones.parse_args().maximo
    print(json.dumps(run(maximo=tope), ensure_ascii=False))
    libros = reading_catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']
    print(json.dumps(run_oficios([b for b in libros if b.get('estado', 'publicado') == 'publicado'], maximo=tope), ensure_ascii=False))
    print('Subidas al almacén:', cover_store.flush('Fotos de personas'))
