"""Quién traduce, ilustra y pone voz a los libros del catálogo: una página por persona (David, 27/12/2026).

Los nombres salen de la ficha de Amazon de cada edición (`traductores`, `ilustradores`, `narradores`). Aquí se decide qué es
una persona y qué no (empresas, «Varios narradores»…), se juntan las formas de un mismo nombre y se reúnen sus libros. Las
páginas las pinta scripts/build-reading-catalogue.py.
"""
import re
import unicodedata
from collections import Counter
from functools import lru_cache

MIN_OBRAS = 3  # con menos, una búsqueda ya da las fichas de sus libros: sería una página vacía

OFICIOS = {
    'traductores': {'base': '/recomendaciones/traductores/', 'campo': 'traductores', 'uno': 'Traducción', 'muchos': 'Traductores',
                    'hizo': 'tradujo', 'que': 'traducidos por', 'del_libro': 'Quién traduce los libros', 'schema': 'translator', 'id': 'traductor'},
    'ilustradores': {'base': '/recomendaciones/ilustradores/', 'campo': 'ilustradores', 'uno': 'Ilustración', 'muchos': 'Ilustradores',
                     'hizo': 'ilustró', 'que': 'ilustrados por', 'del_libro': 'Quién ilustra los libros', 'schema': 'illustrator', 'id': 'ilustrador'},
    'narradores': {'base': '/recomendaciones/narradores/', 'campo': 'narradores', 'uno': 'Voz de audiolibros', 'muchos': 'Voces de audiolibros',
                   'hizo': 'narra', 'que': 'narrados por', 'del_libro': 'Quién pone voz a los audiolibros', 'schema': 'readBy', 'id': 'narrador'},
}
NO_PERSONA = re.compile(
    r'\b(?:s\.? ?l\.?(?: ?u\.?)?|s\.? ?a\.?|s\.? ?c\.? ?p\.?|inc|ltd|llc|gmbh|serveis|servicios|services|ling[uü][ií]stics?|traducci(?:on|ón)(?:es)?|traductors?|'
    r'translations?|studios?|estudio|editorial|ediciones|editors?|books|libros|publishing|press|grupo|group|equipo|team|colectivo|asociaci[oó]n|'
    r'universidad|instituto|fundaci[oó]n|varios|varias|various|staff|full cast|elenco|an[oó]nimo|desconocido|virtual voice|voz virtual|www|ai|ia|dk|a\.a\.v\.v|aa\.? ?vv|vv\.? ?aa)\b', re.I)


PARTICULAS = {'de', 'del', 'la', 'las', 'los', 'y', 'i', 'da', 'dos'}


@lru_cache(maxsize=None)
def llave(nombre):
    """El nombre sin tildes ni la «i» o la «y» entre apellidos: «Albert Vitó i Godina» es «Albert Vitó Godina»."""
    llano = re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFKD', nombre).encode('ascii', 'ignore').decode().lower()).strip('-')
    return re.sub(r'-[iy]-', '-', llano)


def nombres_de(b, campo):
    """Los nombres de una ficha, uno a uno: a veces dos personas vienen en el mismo («Bente Teigen y Mónica Sainz»)."""
    salida = []
    for n in b.get(campo) or ():
        for parte in str(n).split(';'):
            trozos = parte.split(' y ')
            salida += trozos if len(trozos) > 1 and all(len(x.split()) >= 2 for x in trozos) else [parte]
    return list(dict.fromkeys(x for n in salida if (x := ' '.join(n.split()).strip(' ,.'))))


def es_persona(nombre):
    """Nombre y apellido, sin pinta de empresa ni de fórmula («Varios narradores»)."""
    return len(nombre.split()) >= 2 and len(nombre) <= 60 and not re.search(r'\d|[|/@&+,;]', nombre) and not NO_PERSONA.search(nombre)


def homonimos_esperados(books):
    """Función {llave: cuántas personas cabe esperar que se llamen así}, según lo corrientes que son su nombre de pila y su
    apellido entre toda la gente del catálogo: «Kirsti Baggethun», ninguna más; «Ana Isabel Sánchez», varias."""
    gente = {llave(n) for b in books for campo in ('autores', *(o['campo'] for o in OFICIOS.values())) for n in nombres_de(b, campo) if es_persona(n)}
    pila, apellidos = Counter(), Counter()
    for k in gente:
        nombre, *resto = k.split('-')
        pila[nombre] += 1
        apellidos.update(set(resto))
    return lambda k: pila[k.split('-')[0]] * apellidos[k.split('-')[-1]] / max(len(gente), 1)


# Medido el 30/12/2026 con las 409 parejas de forma corta y larga sin autor en común. Con un sello en común se admite un
# nombre algo más corriente.
HOMONIMO_IMPROBABLE, HOMONIMO_IMPROBABLE_MISMO_SELLO = 0.1, 0.5


def _formas(por_llave, homonimos):
    """{llave: llave principal}. «Cristina Macía» es «Cristina Macía Orio» si es la única que empieza igual y comparten autor
    traducido o el nombre es tan poco corriente que no cabe esperar a otra persona; con dos candidatas no se decide."""
    alias, por_inicio = {}, {}
    for k in por_llave:
        partes = k.split('-')
        for i in range(2, len(partes)):
            por_inicio.setdefault('-'.join(partes[:i]), []).append(k)
    for corta, p in por_llave.items():
        largas = por_inicio.get(corta, ())
        if len(largas) != 1:
            continue
        larga = por_llave[largas[0]]
        tope = HOMONIMO_IMPROBABLE_MISMO_SELLO if p['sellos'] & larga['sellos'] else HOMONIMO_IMPROBABLE
        if p['autores'] & larga['autores'] or homonimos(corta) <= tope:
            alias[corta] = largas[0]
    return alias


def _escrito(nombres):
    """La forma más usada que no vaya a gritos: «MONICA RODRIGUEZ» → «Mónica Rodríguez»; si todas gritan, con mayúscula inicial."""
    nombre = next((n for n, _ in nombres.most_common() if not n.isupper()), '')
    return nombre or ' '.join(x if x in PARTICULAS else x.capitalize() for x in nombres.most_common(1)[0][0].lower().split())


def personas(books, oficio, obra, cuenta=None):
    """[{nombre, slug, url, libros, obras}] de un oficio con MIN_OBRAS o más, primero quien tiene más. `obra(libro)` es la clave
    de la obra: diez ediciones del mismo libro son una traducción. `cuenta(libros)`, si se da, dice cuántas obras
    son (las mismas que enseña su página); quién tiene página lo sigue decidiendo `obra`, para no retirar páginas publicadas."""
    datos, por_llave = OFICIOS[oficio], {}
    for b in books:
        for nombre in nombres_de(b, datos['campo']):
            # Quien firma el libro y además lo ilustra o lo lee ya tiene su página de autor.
            if not es_persona(nombre) or nombre in b['autores']:
                continue
            p = por_llave.setdefault(llave(nombre), {'nombres': Counter(), 'libros': {}, 'autores': set(), 'sellos': set()})
            p['nombres'][nombre] += 1
            p['libros'][b['id']] = b
            p['autores'] |= set(b['autores'])
            p['sellos'] |= {b['editorial']} if b.get('editorial') else set()
    for corta, larga in _formas(por_llave, homonimos_esperados(books)).items():
        if corta in por_llave and larga in por_llave:
            sale = por_llave.pop(corta)
            por_llave[larga]['libros'].update(sale['libros'])
            por_llave[larga]['formas'] = [*por_llave[larga].get('formas', ()), *sale['nombres']]
    salida = []
    for slug, p in por_llave.items():
        obras = {obra(b) for b in p['libros'].values()}
        if len(obras) >= MIN_OBRAS and slug != 'pagina':
            salida.append({'nombre': _escrito(p['nombres']), 'slug': slug, 'url': datos['base'] + slug + '/', 'oficio': oficio,
                           'libros': list(p['libros'].values()), 'obras': cuenta(list(p['libros'].values())) if cuenta else len(obras), 'formas': {*p['nombres'], *p.get('formas', ())}})
    return sorted(salida, key=lambda p: (-p['obras'], p['slug']))


def enlaces(gente):
    """{(oficio, nombre tal como sale en la ficha): página}, para enlazar desde la ficha de cada libro."""
    return {(p['oficio'], n): p['url'] for p in gente for n in p['formas']}


# Quienes actúan, dirigen o ponen música en las películas y series de los libros (data/reading-pantalla.json).
PANTALLA = {
    'actores': {'base': '/recomendaciones/actores/', 'campo': 'reparto', 'uno': 'Reparto de películas y series', 'muchos': 'Actores y actrices', 'id': 'actor',
                'titulo': 'Actores y actrices de películas y series basadas en libros', 'schema': 'Actor'},
    'directores': {'base': '/recomendaciones/directores/', 'campo': 'direccion', 'uno': 'Dirección de cine y series', 'muchos': 'Directores', 'id': 'director',
                   'titulo': 'Directores de películas y series basadas en libros', 'schema': 'Dirección'},
    'musicos': {'base': '/recomendaciones/musicos/', 'campo': 'musica', 'uno': 'Música de películas y series', 'muchos': 'Músicos', 'id': 'musico',
                'titulo': 'Músicos de películas y series basadas en libros', 'schema': 'Composición'},
}


def personas_pantalla(grupos, oficio):
    """[{nombre, slug, url, piezas: [(pieza, grupo, papel)]}] de un oficio de PANTALLA. Con una sola película no hay página; con
    dos, un actor la tiene si consta a quién interpreta. `grupos`: los de obras_pantalla.grupos (cada obra, sus piezas y libros)."""
    datos, gente = PANTALLA[oficio], {}
    # Una película repetida en dos grupos (el tomo y su saga) es del que tiene menos libros: «Las dos torres», de su tomo.
    de_pieza = {}
    for g in grupos:
        for x in g['piezas']:
            otro = de_pieza.get(x['id'])
            if otro is None or len(g['libros']) < len(otro[1]['libros']):
                de_pieza[x['id']] = (x, g)
    for x, g in de_pieza.values():
        for nombre in x.get(datos['campo']) or ():
            slug = llave(nombre)
            if not slug or slug == 'pagina' or len(nombre) > 60 or NO_PERSONA.search(nombre):
                continue
            p = gente.setdefault(slug, {'nombres': Counter(), 'piezas': []})
            p['nombres'][nombre] += 1
            p['piezas'].append((x, g, (x.get('papeles') or {}).get(nombre, '') if oficio == 'actores' else ''))
    salida = []
    for slug, p in gente.items():
        if len(p['piezas']) < 2 or (oficio == 'actores' and len(p['piezas']) == 2 and not any(papel for _, _, papel in p['piezas'])):
            continue
        # Delante, la que se puede ver; después, con personaje y la más nueva.
        piezas = sorted(p['piezas'], key=lambda x: (not x[0].get('asin'), not x[2], -x[0]['anio']))
        salida.append({'nombre': p['nombres'].most_common(1)[0][0], 'slug': slug, 'url': datos['base'] + slug + '/', 'oficio': oficio,
                       'piezas': piezas, 'formas': set(p['nombres'])})
    return sorted(salida, key=lambda p: (-len(p['piezas']), p['slug']))


def enlaces_pantalla(gente):
    """{(campo de la pieza, nombre): página}, para enlazar cada nombre desde la película."""
    return {(PANTALLA[p['oficio']]['campo'], n): p['url'] for p in gente for n in p['formas']}
