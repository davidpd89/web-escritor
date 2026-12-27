"""Quién traduce, ilustra y pone voz a los libros del catálogo: una página por persona (David, 27/12/2026).

Los nombres salen de la ficha de Amazon de cada edición (`traductores`, `ilustradores`, `narradores`). Aquí se decide qué es
una persona y qué no (empresas, «Varios narradores»…), se juntan las formas de un mismo nombre y se reúnen sus libros. Las
páginas las pinta scripts/build-reading-catalogue.py.
"""
import re
import unicodedata
from collections import Counter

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
    r'universidad|instituto|fundaci[oó]n|varios|varias|various|staff|full cast|elenco|an[oó]nimo|desconocido|virtual voice|voz virtual|ai|ia|dk|a\.a\.v\.v|aa\.? ?vv|vv\.? ?aa)\b', re.I)


PARTICULAS = {'de', 'del', 'la', 'las', 'los', 'y', 'i', 'da', 'dos'}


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


def _formas(por_llave):
    """{llave: llave principal}. «Cristina Macía» es «Cristina Macía Orio» si es la única que empieza igual y comparten autor
    traducido; con dos candidatas no se decide."""
    alias = {}
    for corta in por_llave:
        if corta.count('-') < 1:
            continue
        largas = [k for k in por_llave if k.startswith(corta + '-')]
        if len(largas) == 1 and por_llave[corta]['autores'] & por_llave[largas[0]]['autores']:
            alias[corta] = largas[0]
    return alias


def _escrito(nombres):
    """La forma más usada que no vaya a gritos: «MONICA RODRIGUEZ» → «Mónica Rodríguez»; si todas gritan, con mayúscula inicial."""
    nombre = next((n for n, _ in nombres.most_common() if not n.isupper()), '')
    return nombre or ' '.join(x if x in PARTICULAS else x.capitalize() for x in nombres.most_common(1)[0][0].lower().split())


def personas(books, oficio, obra):
    """[{nombre, slug, url, libros, obras}] de un oficio con MIN_OBRAS o más, primero quien tiene más. `obra(libro)` es la clave
    de la obra: diez ediciones del mismo libro son una traducción."""
    datos, por_llave = OFICIOS[oficio], {}
    for b in books:
        for nombre in nombres_de(b, datos['campo']):
            # Quien firma el libro y además lo ilustra o lo lee ya tiene su página de autor.
            if not es_persona(nombre) or nombre in b['autores']:
                continue
            p = por_llave.setdefault(llave(nombre), {'nombres': Counter(), 'libros': {}, 'autores': set()})
            p['nombres'][nombre] += 1
            p['libros'][b['id']] = b
            p['autores'] |= set(b['autores'])
    for corta, larga in _formas(por_llave).items():
        if corta in por_llave and larga in por_llave:
            sale = por_llave.pop(corta)
            por_llave[larga]['libros'].update(sale['libros'])
            por_llave[larga]['formas'] = [*por_llave[larga].get('formas', ()), *sale['nombres']]
    salida = []
    for slug, p in por_llave.items():
        obras = {obra(b) for b in p['libros'].values()}
        if len(obras) >= MIN_OBRAS and slug != 'pagina':
            salida.append({'nombre': _escrito(p['nombres']), 'slug': slug, 'url': datos['base'] + slug + '/', 'oficio': oficio,
                           'libros': list(p['libros'].values()), 'obras': len(obras), 'formas': {*p['nombres'], *p.get('formas', ())}})
    return sorted(salida, key=lambda p: (-p['obras'], p['slug']))


def enlaces(gente):
    """{(oficio, nombre tal como sale en la ficha): página}, para enlazar desde la ficha de cada libro."""
    return {(p['oficio'], n): p['url'] for p in gente for n in p['formas']}
