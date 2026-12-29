"""Coherencia entre la categoría de Amazon y lo que ya se sabe del libro, antes de que nada la use.

Amazon coloca libros donde vende, no donde corresponde: el manga «Witch Watch 22» solo en «Arte y fotografía > Diseño y
moda» y «El general en su laberinto» en «Fantasía > Paranormal». La respuesta correcta ya estaba guardada (veredicto o
segunda opinión), pero solo la consultaban los canales de Telegram. `aplicar` la lleva al único sitio del que salen los
filtros, las páginas de categoría, las fichas, los relacionados y los canales (ADR 0013). Va después de
`amazon_rutas_catalogo.aplicar_equivalencias` y antes de `aplicar_infantil`.

Quién decide, de más a menos: el veredicto (dos lecturas a ciegas y desempate), la colección que el sello escribe en el
título («(Manga Shonen)») y la segunda opinión de GPT (si discrepa, solo con motivo). Sin ninguna, manda Amazon.

Qué se corrige: solo lo incompatible (un cómic sin categoría de cómic, un cómic de ficción en «No ficción» o en «Cómo
crear cómics», una novela en no ficción o al revés, fantasía o ciencia ficción en un libro que no lo es). Los géneros vecinos (suspense romántico, terror gótico) se respetan. Los
datos de Amazon (`categorias_amazon`, data/reading-amazon-rutas.json) no se tocan: la corrección se calcula al construir
y desaparece sola si cambia el dato o el veredicto. Los dudosos no bloquean la carga: `dudosos` los pone los primeros en
la cola de veredictos.

Uso: python scripts/coherencia_clasificacion.py [--libro ID]   (informe; no escribe nada)
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter

import amazon_rutas_catalogo as rutas_amazon

COMIC = 'comic-y-novela-grafica'
TIPO_COMIC = 'comic-y-manga'
RUTA_COMIC = f'|||{TIPO_COMIC}'
COLECCION_COMIC = re.compile(r'\([^)]*\b(?:manga|manhwa|manhua|webtoon|sh[oôō]nen|sh[oôō]jo|seinen|josei)\b[^)]*\)', re.I)
# Tipos de libro que no dicen si es ficción: público o formato.
NEUTROS = {TIPO_COMIC, rutas_amazon.TIPO_INFANTIL, 'poesia', 'teatro'}
NOVELA = 'novela'
# Estantes de «novela» donde Amazon pone con razón libros de no ficción.
NOVELA_REAL = {'biografica-y-autoficcion', 'humor'}
# Donde Amazon mete los cómics por el dibujo o por el sello, no por el tema.
ESTANTES_DE_COMIC = {'arte-y-fotografia', 'universitarios', 'consulta', 'ensayo-y-critica-literaria'}
# Estante de manuales de dibujo donde Amazon mete también los tebeos («Astérix», «Thorgal»); el título delata al manual.
COMO_CREAR = 'como-crear-comics-y-manga'
DIDACTICO = re.compile(r'\b(?:dibuj|aprend|crear\b|curso\b|manual\b|gu[ií]a\b|t[eé]cnicas\b|taller\b|draw|how to\b)', re.I)
_FANTASTICO = {'fantasia', 'fantasia-oscura', 'fantasia-juvenil', 'romantasy', 'ciencia-ficcion', 'terror'}
# Género de Amazon → géneros propios que lo respaldan. Solo los dos que Amazon reparte sin criterio (mitos y sagas en
# novela histórica, «historia y crítica» en thrillers); en los demás, lo no respaldado suele ser un género vecino.
EXIGENTES = {'fantasia': _FANTASTICO, 'ciencia-ficcion': _FANTASTICO}
# Dicen la forma del libro, no de qué va: solos no desmienten que sea fantasía.
FORMAS = {'relatos', 'clasicos', 'humor', 'aventuras', 'infantil', 'juvenil', 'narrativa-juvenil'}


def criterio(titulo, veredicto=None, opinion=None):
    """(géneros propios, el principal primero; fuente) o ((), '') si nadie se ha pronunciado."""
    import reading_taxonomy
    generos = [g for g in (veredicto or {}).get('gen') or () if g != 'infantil']
    un_lado = reading_taxonomy.verdict_genres(generos, set(generos))  # ficción o no ficción, como en el catálogo
    generos = tuple(g for g in generos if g in un_lado)
    if generos:
        return generos, 'veredicto'
    if COLECCION_COMIC.search(titulo or ''):
        return (COMIC,), 'titulo'
    if opinion and (opinion.get('coincide') or str(opinion.get('motivo') or '').strip()):
        genero = reading_taxonomy.gpt_genre_id(opinion.get('genero_gpt'))
        if genero and genero != 'infantil':
            return (genero,), 'gpt'
    return (), ''


def desmentido(genero_amazon, generos, fuente='veredicto'):
    """¿Los géneros propios dicen que el libro no es de ese género exigente (fantasía, ciencia ficción)?"""
    if genero_amazon not in EXIGENTES or not generos or set(generos) & EXIGENTES[genero_amazon]:
        return False
    # Una sola opinión con «romance» no descarta la romantasy: solo nombra un género.
    return not set(generos) <= FORMAS | ({'romance', COMIC} if fuente != 'veredicto' else set())


def no_ficcion():
    """Géneros propios de no ficción, con los manuales (la taxonomía los deja fuera de su eje)."""
    from reading_taxonomy import NON_FICTION_GENRES
    return NON_FICTION_GENRES | {'manuales-y-formacion'}


def es_comic(generos):
    """Cómic de formato: el principal, o acompañando solo a ficción. Un ensayo sobre cómic no lo es."""
    return COMIC in generos and (generos[0] == COMIC or not set(generos) & no_ficcion())


def _tipo(ruta):
    return ruta.split('|')[3]


def _generos(ruta):
    return set(ruta.split('|')[0].split(','))


def _ruta_comic(ruta):
    return _tipo(ruta) == TIPO_COMIC or COMIC in ruta.split('|')[1].split(',')


def en_como_crear(ruta, titulo):
    """¿El libro está entre los manuales para dibujar cómics sin que su título diga que lo sea?"""
    return _tipo(ruta) == TIPO_COMIC and ruta.split('|')[1] == COMO_CREAR and not DIDACTICO.search(titulo or '')


def comic_desmentido(ruta, generos, titulo):
    """¿Es una ruta de cómic de no ficción que los géneros propios de un cómic niegan? «Cómic» a secas basta para sacarlo
    de los manuales; de «No ficción», solo un género de ficción. Las biografías se respetan (memorias noveladas)."""
    from reading_taxonomy import FICTION_GENRES
    if not es_comic(generos) or set(generos) & no_ficcion():
        return False
    return en_como_crear(ruta, titulo) or ruta == f'no-ficcion|||{TIPO_COMIC}' and bool(set(generos) & FICTION_GENRES)


def corregir(rutas, generos, fuente, tabla, titulo=''):
    """(rutas coherentes, clave principal «tipo» o «tipo/género» o '') de un libro. Las mismas si nada las contradice."""
    from reading_taxonomy import FICTION_GENRES
    if not rutas or not generos:
        return rutas, ''
    reales = no_ficcion()
    propios = set(generos)
    if es_comic(generos):
        ficcion = fuente == 'veredicto' and not propios & reales
        quedan = [r for r in rutas if not comic_desmentido(r, generos, titulo) and (
            _ruta_comic(r) or _tipo(r) in NEUTROS or _tipo(r) == NOVELA
            or not ficcion and not _generos(r) & ESTANTES_DE_COMIC)]
        if not any(map(_ruta_comic, quedan)):
            quedan.append(RUTA_COMIC)
        return quedan, TIPO_COMIC if any(_tipo(r) == TIPO_COMIC for r in quedan) else ''
    if generos[0] in FICTION_GENRES:
        real = bool(propios & reales)
        quedan = [r for r in rutas if _tipo(r) in NEUTROS or real and _tipo(r) != NOVELA
                  or _tipo(r) == NOVELA and not any(desmentido(g, generos, fuente) for g in _generos(r))]
    elif generos[0] in reales and not propios & FICTION_GENRES:
        quedan = [r for r in rutas if _tipo(r) != NOVELA or _generos(r) & NOVELA_REAL]
    else:
        return rutas, ''
    if quedan == rutas:
        return rutas, ''
    if fuente == 'gpt' and generos[0] in reales and all(_tipo(r) in NEUTROS for r in quedan):
        return rutas, ''  # una sola opinión no saca de novela («La cabaña del tío Tom», «historia»): a `dudosos`
    if all(_tipo(r) == rutas_amazon.TIPO_INFANTIL for r in quedan):
        quedan += [r for r in rutas_amazon.rutas_de_generos(generos, tabla) if r not in quedan]
    if not quedan:
        return rutas, ''  # sin equivalencia: mejor la de Amazon que ninguna
    principal = rutas_amazon.rutas_de_generos(generos[:1], tabla)
    clave = '/'.join(filter(None, (_tipo(principal[0]), principal[0].split('|')[0]))) if principal else ''
    return quedan, clave


def aplicar(datos, titulos, veredictos=None, opiniones=None, tabla=None):
    """Los datos de rutas con las incoherentes corregidas. `titulos`: {id: título} de los libros que interesan.
    Añade `principal` ({id: clave que va primera}, la usa `amazon_rutas_catalogo.ordenar`) y `coherencia` ({id: fuente,
    retiradas y añadidas}), la procedencia de cada corrección. Idempotente y sin tocar los datos de entrada."""
    import reading_taxonomy
    veredictos = reading_taxonomy.load_verdicts() if veredictos is None else veredictos
    opiniones = reading_taxonomy.cached_opinions() if opiniones is None else opiniones
    tabla = tabla or json.loads(rutas_amazon.EQUIVALENCIAS.read_text(encoding='utf-8'))
    por_libro = {bid: [datos['rutas'][i] for i in idx] for bid, idx in datos['libros'].items()}
    principal, cambios = dict(datos.get('principal') or {}), dict(datos.get('coherencia') or {})
    for bid, titulo in titulos.items():
        rutas = por_libro.get(bid)
        if not rutas:
            continue
        generos, fuente = criterio(titulo, veredictos.get(bid), opiniones.get(bid))
        nuevas, clave = corregir(rutas, generos, fuente, tabla, titulo)
        if clave:
            principal[bid] = clave
        if nuevas != rutas:
            por_libro[bid] = nuevas
            cambios[bid] = {'fuente': fuente, 'retiradas': [r for r in rutas if r not in nuevas],
                            'añadidas': [r for r in nuevas if r not in rutas]}
    salida = rutas_amazon._rehacer(datos, por_libro, set(datos.get('heredadas') or ()))
    return {**salida, 'principal': principal, 'coherencia': cambios}


def dudosos(datos, titulos, veredictos=None, opiniones=None):
    """Libros sin veredicto que se contradicen: los corregidos con una fuente más débil, los que Amazon pone a la vez
    en novela y en no ficción sin que nadie lo haya aclarado, las novelas que la segunda opinión cree no ficción y los
    que siguen entre los manuales de cómic sin parecerlo.
    `datos`: las rutas ya pasadas por `aplicar`."""
    import reading_taxonomy
    veredictos = reading_taxonomy.load_verdicts() if veredictos is None else veredictos
    opiniones = reading_taxonomy.cached_opinions() if opiniones is None else opiniones
    salida = set()
    for bid, titulo in titulos.items():
        if (veredictos.get(bid) or {}).get('gen'):
            continue
        rutas = [datos['rutas'][i] for i in datos['libros'].get(bid, ())]
        tipos = {_tipo(r) for r in rutas} - NEUTROS
        generos = criterio(titulo, None, opiniones.get(bid))[0]
        if bid in (datos.get('coherencia') or {}) or any(en_como_crear(r, titulo) for r in rutas) or NOVELA in tipos and (
                generos[0] in no_ficcion() if generos else len(tipos) > 1):
            salida.add(bid)
    return salida


def datos_del_catalogo(libros, libro_categorias, veredictos=None, opiniones=None, datos=None):
    """Las rutas de unos libros con todas las reglas de entrada, sin el tramo infantil: migas, equivalencias y
    coherencia. Una sola cadena para los canales, la cola de veredictos y el informe."""
    generos = {}
    for r in libro_categorias:
        generos.setdefault(r['libro_id'], set()).add(r['categoria_id'])
    datos = json.loads(rutas_amazon.SALIDA.read_text(encoding='utf-8')) if datos is None else datos
    datos = rutas_amazon.aplicar_migas(datos, {b['id']: b['categorias_amazon'] for b in libros if b.get('categorias_amazon')})
    datos = rutas_amazon.aplicar_equivalencias(datos, generos)
    return aplicar(datos, {b['id']: b.get('titulo') or '' for b in libros}, veredictos, opiniones)


def main(argv=None):
    import argparse
    import reading_catalogue_store as store
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--libro', help='solo ese libro, con lo que se le ha corregido')
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    data = store.load(rutas_amazon.ROOT / store.LEGACY)
    datos = datos_del_catalogo(data['libros'], data['libro_categorias'])
    titulos = {b['id']: b.get('titulo') or '' for b in data['libros']}
    if args.libro:
        print(json.dumps({'titulo': titulos.get(args.libro),
                          'rutas': [datos['rutas'][i] for i in datos['libros'].get(args.libro, ())],
                          'principal': datos['principal'].get(args.libro, ''),
                          'coherencia': datos['coherencia'].get(args.libro)}, ensure_ascii=False, indent=1))
        return 0
    print(f"{len(titulos)} libros; {len(datos['coherencia'])} corregidos",
          dict(Counter(c['fuente'] for c in datos['coherencia'].values())),
          f'; {len(dudosos(datos, titulos))} dudosos sin veredicto, primeros en la cola')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
