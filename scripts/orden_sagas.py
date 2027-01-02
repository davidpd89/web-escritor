"""Qué entrega de qué saga es cada libro del catálogo, para que «Anterior / Siguiente» de la ficha siga la saga.

Lo aprobó David el 24/12/2026: por orden alfabético, «La asistenta» llevaba a «La asistenta te vigila (La asistenta 3)»
y se saltaba el segundo; y «Fire Force 10» iba antes que «Fire Force 2». La entrega sale, por este orden, de la saga del
texto propio del autor, de la serie de Amazon y del número del título («(La asistenta 2)», «Blue period, vol. 19»).
"""
from __future__ import annotations

import functools
import importlib.util
import json
import re
import sys
import unicodedata
from pathlib import Path

from reading_titles import enlaces_en_minuscula

AQUI = Path(__file__).resolve().parent
# «(Serie Pecados, 3)», «(La asistenta 2)», «(Crimson Moth. Libro 2)», «(Juego de canastas #1)»: nombre sin cifras y número.
PARENTESIS = re.compile(r'\(([^()\d]*[^\W\d_][^()\d]*?)[\s,.:;#-]*(\d{1,3})\)')
# «Fire Force 22», «Blue period, vol. 19», «Campamento Mestizo 1 - La zona rebelde»: el número cierra el título o va
# seguido de puntuación. «Los 7 hábitos…» no es una entrega, ni «Electromedicina 5.0» (decimal) ni «(La Palma, 5-7 de
# mayo)» o «No. 1-[3]» (intervalos).
TOMO = re.compile(r'^(\D*?[^\W\d_]\D*?)[\s,.:;#-]*\b(\d{1,3})(?![.,]\d)(?!\s*[-–/]\s*\[?\d)(?=\s*(?:$|[:.,;(\[–—-]))')
# «Rin-ne nº 10/40 (Manga Shonen)»: el tomo 10 de 40. Así titula Planeta sus mangas y cómics (945 fichas el 29/12/2026) y no
# se leía ninguno. Exige el «nº»: «22/11/63» o «Ley 1/2025» no son tomos. Aquí el nombre sí puede llevar cifras («Eyeshield 21»).
DE_TANTOS = re.compile(r'^(.*?[^\W\d_].*?)[\s,.:;-]*\bn[º°?]\s*(\d{1,3})/(\d{1,3})(?![\d/])', re.I)
# Lo que acompaña al número sin ser el nombre de la serie («(Module 3)» de un libro de texto tampoco es una serie).
ROTULO = re.compile(r'\b(?:libro|tomo|vol|volumen|volume|num|numero|n|no|parte|book|module|modulo|unidad)$')
# Un número que no es de entrega aunque cierre el paréntesis: edad de una colección editorial («(Tucán +10)»,
# «(Cuatrovientos +12)»), una fecha («(Centenario Generación del 27)») o una cifra pegada al nombre («(Español Somos8)»).
NO_ENTREGA = re.compile(r'(?:\+[\s,.:;#-]*|(?:^|\s)(?:de|del)[\s,.:;#-]*|[^\W\d_º°])$')
# Estuches y packs: reúnen varias entregas y no son ninguna («Divergente (estuche con: …)», «Pack Wistoria: volumen 1
# y 2», «(edición pack con: …)», «Saga La Catedral del Mar»; el cómic «Saga nº 01» sí es un tomo.
PACK = re.compile(r'\b(?:pack|estuche|box ?set)\b|^saga (?!.*\d)\w')
GENERICO = re.compile(r'^(?:(?:la|el)\s+)?(?:serie|saga|trilogia|bilogia|tetralogia|coleccion)\s+(?:(?:de|del)\s+)?')
ARTICULO = re.compile(r'^(?:la|el|los|las|the)\s+')
# Lo que la tienda añade al nombre de la serie: «Akira Color (Nuevo PVP)», «El rey de internet (3 volúmenes)»,
# «Inspectora Escudero. Novela policíaca negra de misterio y suspense.» (02/01/2027).
COLETILLA = re.compile(r'[ ]*[(](?:nuevo pvp|[ivx]+|[0-9]+ vol[uú]menes)[)]|[ ]+[-–][ ]*vol[uú]menes$'
                       r'|(?:[.]|[ ]+[-–])[ ]+(?:novela|fantas[ií]a|lectura|literatura)[ ]+(?:de|infantil|juvenil|polic[ií]aca|negra|rom[aá]ntica|hist[oó]rica)(?=[ .,]|$).*$', re.I)
SIGLA_FINAL = re.compile(r'[ .][^ .0-9][.]$')  # «Primos S. A.»: ese punto es del nombre
# Un «nombre de serie» hecho solo de estas palabras es un género, no una serie: Amazon llama «Infantil/Juvenil» a «Ana, la
# de Tejas Verdes» y «Juvenil» a «Seis grullas» (02/01/2027).
GENEROS = frozenset('infantil juvenil ficcion literatura romantica narrativa narrativas contemporanea novela novelas historica historicas '
                    'negra policiaca thriller suspense misterio terror fantasia fantastica poesia ensayo general cuentos libros '
                    'ilustrados adulto adultos cozy mystery de y'.split())
_CATALOGO = None


def es_genero(clave):
    """¿La clave de la serie (nombre_serie) son solo palabras de género o formato?"""
    return bool(clave) and GENEROS.issuperset(clave.split())


def catalogo():
    """build-reading-catalogue.py como módulo (claves de edición, lectura del catálogo y de los textos de autor)."""
    global _CATALOGO  # noqa: PLW0603 - una sola carga por proceso
    if _CATALOGO is None:
        spec = importlib.util.spec_from_file_location('catalogo_sagas', AQUI / 'build-reading-catalogue.py')
        _CATALOGO = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = _CATALOGO
        spec.loader.exec_module(_CATALOGO)
    return _CATALOGO


def _plain(texto):
    """Como `_plain` de build-reading-catalogue.py: sin tildes y en minúsculas (aquí, sin cargar el catálogo)."""
    return unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().casefold()


@functools.lru_cache(maxsize=1 << 17)
def nombre_serie(texto):
    """Clave de una serie: sin tildes, rótulos («Serie…», «Libro»), coletilla de tienda ni artículo inicial. '' si no
    queda un nombre. La coletilla se quita aquí y en `nombre_visible`: si solo la quita una, el nombre limpio se descarta
    y se enseña la clave («Rey de internet 3 volumenes», 02/01/2027)."""
    texto = texto.strip()
    t = re.sub(r'[^a-z0-9]+', ' ', _plain(COLETILLA.sub('', texto) or texto)).strip()
    t = ROTULO.sub('', t).strip()
    t = ARTICULO.sub('', GENERICO.sub('', t)).strip()
    return t if len(t) >= 3 else ''


BORDE = ' ,.:;#-–—(["«'
# «CHICOS DE TOMMEN, LOS», «Chica Lobo, La/Wolf Girl»; «Perla, la súper perrita» no lleva el artículo pospuesto.
POSPUESTO = re.compile(r'^([^,]+), (el|la|los|las)(?=$|/)', re.I)
DELANTE = frozenset(('serie', 'saga', 'colección', 'coleccion'))
DETRAS = frozenset(('libro', 'tomo', 'vol', 'volumen', 'volume', 'num', 'núm', 'numero', 'número', 'n', 'nº', 'n°', 'no', 'parte'))


def nombre_visible(texto):
    """El nombre de la serie como se enseña: sin «Serie», «Libro», «vol.» ni la puntuación de alrededor."""
    texto = COLETILLA.sub('', texto.strip()) or texto
    punto = '.' if SIGLA_FINAL.search(texto) else ''
    palabras = re.sub(r'(?<=[a-z]{3}):(?=[^ 0-9])', ': ', texto).strip(BORDE).split()  # «Dragon Quest:The Hero»
    if len(''.join(palabras[1:])) > 2 and palabras[0].lower() in DELANTE:  # «Saga Y» no se queda en «Y»
        palabras = palabras[1:]
    if len(palabras) > 1 and palabras[-1].lower().replace('.', '').replace('?', '') in DETRAS:
        palabras = palabras[:-1]
    t = ' '.join(palabras).strip(BORDE) + punto
    if t.isupper() and len(t) > 6:  # «HERO ORGANIZATION»; «MAD» o «GOAT» se quedan
        t = t.lower()
    return t[:1].upper() + t[1:]


def _mismo_largo(texto):
    """Sin tildes y en minúsculas, letra por letra: lo que se encuentre aquí está en la misma posición del original."""
    return ''.join((unicodedata.normalize('NFD', c)[0].lower() or c)[:1] for c in texto)


def nombres_del_texto(texto):
    """Cómo puede enseñarse el nombre que da el texto del autor, con sus tildes: tal cual (nombre_visible) y sin el
    rótulo que quita nombre_serie («Serie de divulgación histórica» → «Divulgación histórica»). Sin el segundo, la
    clave no casaba con ningún nombre escrito y la saga salía con la clave sin tildes, «Divulgacion historica»
    (30/12, check-copy-tildes en rojo, run 52796291660)."""
    plano = _mismo_largo(texto.strip(BORDE))
    corte = GENERICO.match(plano)
    sin_rotulo = texto.strip(BORDE)[corte.end():] if corte else ''
    return [n for n in (nombre_visible(texto), nombre_visible(sin_rotulo) if sin_rotulo else '') if n]


def textos_de(libro):
    """Dónde se lee cómo se escribe la serie de este libro: su título, su sinopsis y quien lo firma."""
    return libro['titulo'], libro.get('sinopsis_completa') or libro.get('descripcion_breve'), *libro['autores']


def nombre_saga(amazon, textos=()):
    """El nombre de la serie de Amazon como se enseña: el artículo delante («CHICOS DE TOMMEN, LOS») y sin gritar.
    Las mayúsculas y las tildes salen de cómo lo escriben el título y la sinopsis de sus propios libros («HARRY POTTER» →
    «Harry Potter», «LA BENDICION…» → «La bendición…»); si no lo nombran, mayúscula inicial y los nombres propios que usen."""
    t = POSPUESTO.sub(lambda m: f'{m.group(2)} {m.group(1)}', amazon.strip())
    if not t.isupper():
        return enlaces_en_minuscula(nombre_visible(t))  # «Vuelo Y Gloria» → «Vuelo y Gloria»
    corto, textos = len(t) <= 6, [unicodedata.normalize('NFC', x) for x in textos if x]
    t = t if corto else nombre_visible(t)
    votos, planos = {}, [(x, _mismo_largo(x)) for x in textos]

    def escrito(trozo, dentro):
        """Cómo escriben los textos este trozo; con `dentro`, solo a mitad de frase: la inicial no la obliga el punto."""
        antes = r'(?<=[a-z,] )' if dentro else r'\b'
        patron = re.compile(antes + re.escape(_mismo_largo(trozo)) + r'\b')
        votos.clear()
        for original, plano in planos:
            for m in patron.finditer(plano):
                v = original[m.start():m.end()]
                if not v.isupper():
                    votos[v] = votos.get(v, 0) + 1
        return max(sorted(votos), key=votos.get) if votos else ''

    def tildes(palabra):
        """Las tildes que le ponen los textos aunque la griten: «BIBLIOTECA CLASICA» con el título «(BIBLIOTECA CLÁSICA
        SIGLO XXI)» da «clásica» (28/12, check-copy-tildes en rojo con «Biblioteca clasica de siglo veintiuno»)."""
        patron = re.compile(r'\b' + re.escape(_mismo_largo(palabra)) + r'\b')
        for original, plano in planos:
            for m in patron.finditer(plano):
                v = original[m.start():m.end()]
                if _mismo_largo(v) != v.lower():
                    return ''.join(o.upper() if c.isupper() else o.lower() for o, c in zip(v, palabra))
        return palabra
    if entero := escrito(t, dentro=False):
        return entero[:1].upper() + entero[1:]
    if corto:
        return t
    palabras = [escrito(p, dentro=True) or tildes(p) if len(p) > 3 else p for p in t.split()]
    t = ' '.join(palabras)
    return t[:1].upper() + t[1:]


@functools.lru_cache(maxsize=1 << 17)
def _dice(titulo):
    """(clave de la serie, número, nombre como está escrito) que dice el título, o None."""
    for patron in (DE_TANTOS, PARENTESIS, TOMO):
        for m in patron.finditer(titulo):
            if patron is DE_TANTOS and not 0 < int(m.group(2)) <= int(m.group(3)):
                continue
            if patron is PARENTESIS and NO_ENTREGA.search(titulo[m.start(1):m.start(2)].lower()):
                continue
            if nombre := nombre_serie(m.group(1)):
                return nombre, int(m.group(2)), m.group(1)
    return None


def del_titulo(titulo):
    """(clave de la serie, número) que dice el título, o None. Manda el paréntesis: es la serie, no el nombre del tomo."""
    dicho = _dice(titulo)
    return dicho and dicho[:2]


# Un número tras «Nivel», «Parte» o «hasta que cumplas» no es el del tomo.
OTRA_CUENTA = re.compile(r'\b(?:parte|nivel|cumplas)\W*$')

# «My Hero Academia nº 01 (novela)» no es el tomo 1 del manga, ni «One Piece nº 02 (3 en 1)» el 2.
OTRO_FORMATO = re.compile(r'\d\s*\((?:novela|\d+ en \d+)\)', re.I)


def saga_corregida(titulo, saga):
    """`saga_amazon` con el número que lleva impreso el libro cuando su título nombra la misma serie y dice otro.

    Amazon numera por el orden en que tiene los tomos: «Vinland Saga nº 29» era el 28 y «Tomie» 1 y 2 iban cruzados (47
    de 1.405 el 26/12/2026). «La era de Drácula: 127» es el número de la colección: tras dos puntos no cuenta.

    Si Amazon da la serie sin número («Los problemas de Emma (Emma 2)»), vale el del título: sin él, «Naruto», «Mafalda»
    o «Diario de Nikki» no tenían página de saga (02/01/2027)."""
    if not isinstance(saga, dict) or es_pack(titulo):
        return saga
    if type(saga.get('numero')) is not int:
        dicho = _dice(titulo)
        if (not dicho or dicho[0] != nombre_serie(saga.get('nombre') or '') or dicho[1] < 1
                or OTRA_CUENTA.search(_plain(dicho[2])) or OTRO_FORMATO.search(titulo)
                or titulo.split(dicho[2], 1)[1].lstrip().startswith(':')):
            return saga
        return {**saga, 'numero': dicho[1]}
    for patron in (PARENTESIS, TOMO):
        for m in patron.finditer(titulo):
            if nombre_serie(m.group(1)) != nombre_serie(saga.get('nombre') or ''):
                continue
            numero = int(m.group(2))
            if (numero < 1 or numero == saga['numero'] or ':' in titulo[m.end(1):m.start(2)] or OTRA_CUENTA.search(_plain(m.group(1)))):
                return saga
            nueva = {**saga, 'numero': numero}
            if type(nueva.get('total')) is int and nueva['total'] < numero:
                del nueva['total']
            return nueva
    return saga


ES_EDICION = re.compile(r'^(?:edicion )?(?:especial|limitada|coleccionista) ')
ENLACES = frozenset('de del la el los las y the of'.split())


def _sin_enlaces(texto):
    return frozenset(nombre_serie(texto).split()) - ENLACES


def _es_solo_la_entrega(titulo, serie):
    """¿El título no dice nada más que `serie` y su número? Entonces puede ser el nombre del libro y no el de la serie."""
    resto = re.sub(r'\([^()]*\)', ' ', titulo.replace(serie, ' ', 1))
    return not any(w not in DETRAS for w in re.findall(r'[^\W\d_]{2,}', resto.lower()))


def series_de_edicion(libros):
    """{(autor, nombre de Amazon): nombre de la serie} cuando Amazon llama a la serie como a una edición de su primer tomo.

    «Especial The Striker Dioses juego» eran los dos primeros tomos de «Dioses del juego» (02/01/2027): la ficha de la
    autora enseñaba dos sagas. El nombre bueno es el que dicen los títulos, y todas sus palabras tienen que estar en el malo.
    Igual si la llama como a un género («Infantil/Juvenil»), siempre que sus títulos digan una sola serie, y que sea la
    serie: «La batalla del grial (II)» y «Wilf salva el mundo. Libro 1» solo dicen el título de ese libro. Lo prueba que
    la lleven dos números distintos o que el título diga algo más («La promesa del dragón (Seis grullas, 2)»)."""
    malos, pruebas = {}, {}
    for libro in libros:
        nombre = (libro.get('saga_amazon') or {}).get('nombre') or ''
        if libro.get('autores') and (ES_EDICION.search(nombre_serie(nombre)) or es_genero(nombre_serie(nombre))):
            malos.setdefault(libro['autores'][0], {}).setdefault(nombre, {})
    for libro in libros:
        for nombre, dichos in malos.get(autor_de(libro), {}).items():
            dicho = _dice(libro.get('titulo') or '')
            if es_genero(nombre_serie(nombre)):  # un género no se parece a la serie: solo valen los títulos que lo llevan
                vale = dicho and (libro.get('saga_amazon') or {}).get('nombre') == nombre and not es_genero(dicho[0])
            else:
                vale = dicho and not ES_EDICION.search(dicho[0]) and _sin_enlaces(dicho[0]) and _sin_enlaces(dicho[0]) < _sin_enlaces(nombre)
            if vale:
                visible = nombre_visible(dicho[2])
                dichos[visible] = dichos.get(visible, 0) + 1
                prueba = dicho[1] if _es_solo_la_entrega(libro['titulo'], dicho[2]) else 'otro texto'
                pruebas.setdefault((autor_de(libro), nombre), set()).add(prueba)
    return {(autor, nombre): min(dichos, key=lambda d: (-dichos[d], d))
            for autor, suyos in malos.items() for nombre, dichos in suyos.items()
            if dichos and (not es_genero(nombre_serie(nombre)) or (len({nombre_serie(d) for d in dichos}) == 1
                           and (len(pruebas[autor, nombre]) > 1 or 'otro texto' in pruebas[autor, nombre])))}


def autor_de(libro):
    return (libro.get('autores') or [None])[0]


def _serie_buena(libro, series):
    """El nombre que `series_de_edicion` da a este libro, o None. El género de Amazon («Juvenil») lo comparten también los
    libros sueltos del autor: ahí solo vale para los que nombran la serie en su título."""
    nombre = (libro.get('saga_amazon') or {}).get('nombre')
    buena = series.get((autor_de(libro), nombre))
    # «Cozy Mystery» es la colección de Alma y su número sí es el tomo: «Secretos entre huesos», 5, es de Flavia de Luce.
    if nombre_serie(nombre or '').startswith('cozy mystery') and type(libro['saga_amazon'].get('numero')) is int:
        return buena
    if buena and es_genero(nombre_serie(nombre)):
        serie = re.compile(r'\b' + r'\W+'.join(map(re.escape, nombre_serie(buena).split())) + r'\b')
        if not serie.search(_plain(libro.get('titulo') or '')):
            return None
    return buena


def corrige_numeros(libros):
    """Pasa `series_de_edicion` y `saga_corregida` a los libros ya guardados. Devuelve cuántos cambian."""
    cambiados, series = 0, series_de_edicion(libros)
    for libro in libros:
        saga = libro.get('saga_amazon')
        if saga and (buena := _serie_buena(libro, series)):
            libro['saga_amazon'] = saga = {k: v for k, v in {**saga, 'nombre': buena}.items() if k != 'total'}  # contaba solo esa edición
            cambiados += 1
        if saga and (nueva := saga_corregida(libro.get('titulo') or '', saga)) != saga:
            libro['saga_amazon'] = nueva
            cambiados += 1
    return cambiados


def es_pack(titulo):
    """Estuche o pack de varias entregas: no es un tomo de la saga."""
    return bool(PACK.search(_plain(titulo)))


# Lo que un estuche dice de sí mismo y no es un tomo.
PACK_RELLENO = set('y e con de del la el los las contiene contienen incluye incluyen libro libros tomo tomos vol vols volumen volumenes '
                   'estuche pack box set edicion especial limitada premium serie saga trilogia bilogia tetralogia formada por completa coleccion'.split())
PACK_CUANTOS = {'bilogia': 2, 'trilogia': 3, 'tetralogia': 4}


def _palabras(texto):
    return re.findall(r'[a-z0-9]+', texto)


def tomos_de_pack(titulo, saga, entregas):
    """Los números de la saga que trae un estuche, o [] si su título no lo deja claro (28/12: comparar el estuche con los
    tomos sueltos exige saber exactamente cuáles son). `entregas`: [(número, título corto)].

    Vale la lista de títulos («contiene: A | B»), si no nombra nada más; los números tras el nombre («Boni vs. Mono 1-2»), y
    «Trilogía X» a secas."""
    plano = ' '.join(_plain(titulo).split())
    marcado, vistos = plano, []
    for n, t in sorted(entregas, key=lambda x: -len(x[1])):
        t = ' '.join(_plain(t).split())
        if len(t) >= 4 and (nuevo := re.sub(r'(?<![a-z0-9])' + re.escape(t) + r'(?![a-z0-9])', lambda _m, n=n: f' §{n}§ ', marcado)) != marcado:
            marcado = nuevo
            vistos.append(n)
    if len(vistos) > 1:
        ini, fin = marcado.index('§'), marcado.rindex('§') + 1
        antes = re.split(r'[(:\[]', marcado[:ini])[-1]
        dentro = re.sub(r'§\d+§', ' ', marcado[ini:fin])
        despues = re.split(r'[(:)\]]', marcado[fin:])[0]
        # El nombre de la saga dentro de la lista también sobra: es otro tomo («Sapiens | 21 lecciones… | Homo Deus»).
        sobra = set(_palabras(antes + ' ' + dentro + ' ' + despues)) - PACK_RELLENO
        return sorted(vistos) if not {x for x in sobra if not x.isdigit()} else []
    cuerpo = re.sub(r'\((?![\d\s,y-]+\))[^)]*\)?', ' ', plano).split(':')[0]
    nombre = [x for x in _palabras(_plain(saga)) if x not in PACK_RELLENO]
    hay = [x for x in _palabras(cuerpo) if x not in PACK_RELLENO]
    if not nombre or hay[:len(nombre)] != nombre:
        return []
    resto, numeros = hay[len(nombre):], {n for n, _ in entregas}
    if len(resto) > 1 and all(x.isdigit() for x in resto):
        dados = [int(x) for x in resto]
        if len(dados) == 2 and dados[0] < dados[1] <= dados[0] + 20 and re.search(r'\d\s*-\s*\d', cuerpo):
            dados = list(range(dados[0], dados[1] + 1))
        return dados if set(dados) <= numeros and len(set(dados)) == len(dados) else []
    cuantos = next((c for p, c in PACK_CUANTOS.items() if p in _palabras(cuerpo)), 0)
    return list(range(1, cuantos + 1)) if cuantos and not resto and set(range(1, cuantos + 1)) <= numeros else []


def _amazon(libro):
    """(clave, número) de `saga_amazon`, o None."""
    amazon = libro.get('saga_amazon')
    if isinstance(amazon, dict) and type(amazon.get('numero')) is int and (nombre := nombre_serie(amazon.get('nombre') or '')):
        return nombre, amazon['numero']
    return None


def _subserie(libro, nombre):
    """(clave, número) del título si nombra una subserie de `nombre` tras punto o dos puntos, o None."""
    t = del_titulo(libro['titulo'])
    if not t or t[0] == nombre or not t[0].startswith(nombre + ' '):
        return None
    serie = r'\W+'.join(map(re.escape, nombre.split()))
    return t if re.search(r'\b' + serie + r'\s*[.:]\s*\w', _plain(libro['titulo'])) else None


COLECCION_FIRMAS = 4  # con 4 autores o más sin relación, los 15 nombres del 27/12/2026 eran colecciones; con 3 ya hay sagas
SELLO_COMUN = frozenset('editorial ediciones edicion editores libros books press grupo publishing publicaciones comics comic '
                        'infantil juvenil espana independently published'.split())
SERIE_DICHA = re.compile(r'^(?:trilogia|bilogia|tetralogia|saga)\b')


# Colecciones de editorial que la regla de las firmas no ve: las firman menos de COLECCION_FIRMAS autores.
COLECCIONES_VISTAS = frozenset({'biblioteca rosa', 'para descubrir a los clasicos'})


def colecciones(libros):
    """Claves de «serie» de Amazon que son una colección de editorial y no una saga: la firman autores sin relación
    («Andanzas», «Guías De cerca Lonely Planet») o lleva el nombre del sello («Planeta Internacional», «Espasa Narrativa»),
    o es un género («Juvenil»). Ahí el número no es un orden de lectura."""
    firmas, claves = {}, set()
    for libro in libros:
        amazon = libro.get('saga_amazon')
        clave = nombre_serie(amazon.get('nombre') or '') if isinstance(amazon, dict) else ''
        if not clave or libro.get('estado') != 'publicado':
            continue
        if clave in COLECCIONES_VISTAS or es_genero(nombre_serie(nombre_visible(amazon['nombre']))):
            claves.add(clave)
        autores, grupos = set(libro.get('autores') or ()), firmas.setdefault(clave, [])
        firmas[clave] = [g for g in grupos if not g & autores] + [autores.union(*(g for g in grupos if g & autores))]
        nombre = _plain(amazon['nombre'])
        sello = {w for w in re.findall(r'[a-z0-9]{4,}', _plain(libro.get('editorial') or '')) if w not in SELLO_COMUN}
        if sello and sello <= set(re.findall(r'[a-z0-9]+', nombre)) and not SERIE_DICHA.match(nombre):
            claves.add(clave)
    return claves | {k for k, grupos in firmas.items() if len(grupos) >= COLECCION_FIRMAS}


def series_ajenas(libros):
    """{id(libro): (clave, número)} de los libros a los que Amazon pone la serie de otro autor.

    Rick Riordan tenía la saga «Mile High», que es de Liz Tomforde: Amazon llama así a seis libros de «Los héroes del
    Olimpo» (01/01/2027). Vale lo que escriben los títulos si ninguno del grupo nombra la serie de Amazon, ni en su
    sinopsis, y al menos dos, y la mayoría, escriben otra misma serie con el mismo número."""
    grupos, salida = {}, {}
    for libro in libros:
        if libro.get('autores') and (dicho := _amazon(libro)):
            grupos.setdefault((libro['autores'][0], dicho[0]), []).append((libro, dicho[1]))
    for (_, clave), suyos in grupos.items():
        votos = {}
        for libro, numero in suyos:
            if (t := del_titulo(libro['titulo'])) and t[0] != clave and t[1] == numero:
                votos.setdefault(t[0], set()).add(numero)
        if DE_EDICION.search(clave):
            continue
        escrita = max(sorted(votos), key=lambda k: len(votos[k]), default='')
        if not escrita or len(votos[escrita]) < 2 or 2 * len(votos[escrita]) <= len({n for _, n in suyos}):
            continue
        nombra = re.compile(r'\b' + r'\W+'.join(map(re.escape, clave.split())) + r'\b')
        if any(nombra.search(_plain(x)) for libro, _ in suyos for x in textos_de(libro)[:2] if x):
            continue
        salida.update((id(libro), (escrita, numero)) for libro, numero in suyos)
    return salida


def subseries(libros):
    """{id(libro): (clave, número) de su subserie} de los libros a los que Amazon da el número de otro tomo de la serie.

    Amazon numera «Magic Animals. Misiones especiales 2» como «Magic Animals» 2, el mismo número que «Magic Animals 2.
    La invasión de las ranas gigantes». Solo cuenta si choca con un tomo de la serie: «Criaturas imposibles: Gran
    fenómeno internacional: 1» es el 1 de la serie aunque el título añada un lema.

    El número dentro de una colección de editorial tampoco vale: ahí solo cuenta el título, o None."""
    por_numero, de_sello = {}, colecciones(libros)
    for libro in libros:
        if dicho := _amazon(libro):
            por_numero.setdefault(dicho, []).append(libro)
    salida = series_ajenas(libros)
    for (nombre, _), mismos in por_numero.items():
        if nombre in de_sello:
            salida.update((id(x), t if (t := del_titulo(x['titulo'])) and t[0] not in de_sello else None) for x in mismos)
            continue
        sub = {id(x): t for x in mismos if (t := _subserie(x, nombre))}
        if sub and len(sub) < len(mismos):
            salida.update(sub)
    return salida


def numero_explicito(libro, sub=None):
    """(clave de la serie, número) que declaran Amazon o el título, o None. Manda Amazon salvo en una subserie (`sub`,
    de `subseries`)."""
    if sub and id(libro) in sub:
        return sub[id(libro)]
    return _amazon(libro) or del_titulo(libro['titulo'])


CUENTA_SAGA = {'bilogia': 2, 'dilogia': 2, 'duologia': 2, 'trilogia': 3, 'tetralogia': 4}
ABRE_SAGA = re.compile(r'\b(?:primer[ao]? (?:entrega|novela|libro|tomo|volumen|titulo|parte)|abre|inicia|inaugura|da inicio|comienza|arranca|empieza)\b')
SOLO_CATALOGO = re.compile(r'\b(?:disponible|catalogo|recientes?)\b')


def suma_sin_subtitulo(dichos, explicitos, obras, edition_key):
    """Añade a `explicitos` y a `obras` cada título sin su subtítulo, que es como lo cita la lista del autor.

    «El umbral de la mentira: Los huesos nunca mienten» declara el 2 y la lista dice «El umbral de la mentira»: sin
    esto el 2 se perdía, se contaba por posición y «El secreto del rey cuervo» salía como el 16 (29/12/2026).
    `dichos`: [(título, (clave de serie, número) o None)]. No cuenta lo que va delante de los dos puntos si es la
    propia serie («Los Compas: …») ni si dos libros con números distintos empiezan igual."""
    series = {dicho[0] for _, dicho in dichos if dicho}
    numeros = {}
    for titulo, dicho in dichos:
        corto = titulo.partition(': ')[0]
        obra = edition_key(corto) if corto != titulo and nombre_serie(corto) not in series else ''
        if obra:
            obras.add(obra)
            if dicho:
                numeros.setdefault((obra, dicho[0]), set()).add(dicho[1])
    for clave, vistos in numeros.items():
        if len(vistos) == 1:
            explicitos.setdefault(clave, *vistos)


def _declarado(titulo, clave, explicitos, edition_key):
    """El número de este título en la serie `clave`: el que declara el catálogo o el que lleva escrito; None si ninguno."""
    n = explicitos.get((edition_key(titulo), clave))
    if n is None and (dicho := del_titulo(titulo)) and dicho[0] == clave:
        n = dicho[1]
    return n


def _desde_el_principio(saga, texto, edition_key):
    """¿Algo confirma que la lista empieza en el primer libro? Que se llame trilogía y sean tres, o que el texto diga que
    su primer título abre la serie."""
    if _cuenta_cerrada(saga):
        return True
    primero = edition_key(saga['libros'][0])
    motivos = [_plain(x.get('motivo') or '') for x in (texto or {}).get('por_donde_empezar') or []
               if edition_key(x.get('titulo') or '') == primero]
    return any(ABRE_SAGA.search(m) and not SOLO_CATALOGO.search(m) for m in motivos)


ROMANOS = ((10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I'))


def _lo_escribe(titulo, numero):
    """¿El título lleva escrito ese número, en cifras («Yona 45, princesa del amanecer») o en romanos («Libro XXIV»)?
    Un romano de una sola letra no cuenta: «X» o «V» pueden ser cualquier cosa."""
    if str(numero) in [x.lstrip('0') for x in re.findall('[0-9]+', titulo)]:
        return True
    romano, resto = '', numero
    for valor, letras in ROMANOS:
        romano += letras * (resto // valor)
        resto %= valor
    return len(romano) > 1 and romano in re.findall('[A-Z]+', titulo)


def _cuenta_cerrada(saga):
    """¿El nombre dice cuántos libros son (trilogía…) y la lista tiene justo esos?"""
    dichas = re.findall('|'.join(CUENTA_SAGA), _plain(saga['nombre']))
    return any(CUENTA_SAGA[x] == len(saga['libros']) for x in dichas)


def numeros_de_lista(saga, edition_key, explicitos=None, catalogo=(), texto=None):
    """Número real en la saga de cada título de una lista del texto de autor, o None donde no se sabe.

    La posición en la lista no es el número: «Witch Watch» tenía apuntados solo los tomos 21 y 22 de nuestro catálogo y la
    web decía que eran el primero y el segundo (29/12/2026; 182 fichas y 126 autores con el mismo fallo). Manda lo
    declarado; lo demás se deduce solo si la cuenta cuadra con lo declarado a su alrededor. Sin nada declarado, la
    posición vale salvo que la lista sea un trozo: todos sus títulos son de nuestro catálogo y nada dice que empiece
    por el primero.
    Pasado el último número declarado no se sigue contando: las listas acaban en precuelas, novelas cortas y derivados
    («Holly», spin-off, salía como el 4 de «Belladonna»). Medido el 29/12/2026 contra lo declarado: entre dos números
    fallan 2 de 3.744; a varios pasos del último, 35 de 132. Ahí solo vale si el propio título lleva ese número o si la
    serie se llama trilogía y la lista tiene los tres.
    `explicitos`: {(clave de edición, clave de serie): número}; `catalogo`: claves de edición de los libros del autor."""
    libros, clave = saga['libros'], nombre_serie(saga['nombre'])
    dados = [_declarado(x, clave, explicitos or {}, edition_key) for x in libros]
    fijos = [i for i, n in enumerate(dados) if n is not None]
    if not fijos:
        trozo = all(edition_key(x) in catalogo for x in libros) and not _desde_el_principio(saga, texto, edition_key)
        return [None if trozo else i + 1 for i in range(len(libros))]
    salida = list(dados)
    for i, n in enumerate(dados):
        if n is not None:
            continue
        antes = max((j for j in fijos if j < i), default=None)
        despues = min((j for j in fijos if j > i), default=None)
        if antes is None:
            vale = dados[despues] == despues + 1
        elif despues is None:
            vale = (_lo_escribe(libros[i], dados[antes] + i - antes)
                    or dados[antes] == antes + 1 and _cuenta_cerrada(saga))
        else:
            vale = dados[despues] - dados[antes] == despues - antes
        if vale:
            salida[i] = i + 1 if antes is None else dados[antes] + i - antes
    return salida


def _claves_del_texto(saga, nombre, explicitos, edition_key):
    """Clave de orden de cada título de la saga del texto del autor: (número, 0) si alguna edición lo declara y, si no,
    (número del anterior numerado, posición tras él). La lista del texto incluye precuelas y novelas cortas («La boda
    de la asistenta» entre el 2 y el 3): contar posiciones ponía «La asistenta te vigila (La asistenta 3)» como 4.ª y
    chocaba con otro 4 que sí lo es."""
    ultimo, tras, claves = 0, 0, []
    for x in saga['libros']:
        n = _declarado(x, nombre, explicitos, edition_key)
        if n is None:
            tras += 1
            claves.append((ultimo, tras))
        else:
            ultimo, tras = n, 0
            claves.append((n, 0))
    return claves


def sagas(libros, autores, textos):
    """Listas de entregas (con_nombre, sin nombres ni números)."""
    return [[ediciones for _, ediciones in entregas] for _, entregas in con_nombre(libros, autores, textos)]


def _une_coautores(grupos, nombres, numero_de, clave_obra):
    """La serie de dos autores, entera aunque unos tomos firmen primero con el guionista y otros con el dibujante: «Blue
    Lock» salía dos veces en la ficha de sus dos autores, con 14 y 13 tomos. Se unen dos grupos de la misma serie si
    todos los libros de uno llevan al primer autor del otro y ningún número es de dos obras distintas: esas son dos
    ediciones con su propia numeración («Murena», 4)."""
    por_serie = {}
    for clave in grupos:
        por_serie.setdefault(clave[1], []).append(clave)
    firman = lambda clave, autor: all(autor in x['autores'] for e in grupos[clave].values() for x in e)
    obras = lambda clave, numero: {clave_obra(x['titulo']) for x in grupos[clave][numero]}
    for serie, claves in por_serie.items():
        claves.sort(key=lambda c: (-len(grupos[c]), c))  # la que más tomos tiene recibe a las demás
        for i, destino in enumerate(claves):
            for otra in claves[i + 1:]:
                if destino not in grupos or otra not in grupos or not (firman(otra, destino[0]) or firman(destino, otra[0])):
                    continue
                if any(obras(destino, n) != obras(otra, n) for n in grupos[destino].keys() & grupos[otra].keys()):
                    continue
                for numero, ediciones in grupos.pop(otra).items():
                    grupos[destino].setdefault(numero, []).extend(ediciones)
                for nombre, peso in nombres.pop(otra, {}).items():
                    votos = nombres.setdefault(destino, {})
                    votos[nombre] = votos.get(nombre, 0) + peso
                for numero, dado in numero_de.get(otra, {}).items():
                    numero_de.setdefault(destino, {}).setdefault(numero, dado)


TRATAMIENTOS = frozenset('doctor doctora dr dra inspector inspectora detective comisario comisaria comandante capitan capitana teniente '
                         'sargento sargenta subinspector subinspectora'.split())
DE_PASO = frozenset('el la los las the de del y ciclo serie saga'.split())
# Lo que distingue otra edición o una serie derivada de la misma obra: nunca se junta con la principal.
DE_EDICION = re.compile(r'\b(?:edicion|edition|ilustrad[oa]s?|integral|recopilatori[oa]|color|novelas?|manga|comic|'
                        r'twin|deluxe|kanzenban|omnibus|catala|estuche|perfect|maximum|bolsillo)\b')


def _misma_obra(una, otra):
    """«La víctima 2117» y «La víctima 2117. Un caso que sigue abierto»: las claves de dos ediciones del mismo libro."""
    return una == otra or una.startswith(otra + ' ') or otra.startswith(una + ' ')


def _suma_numeros(suyas, ajenas):
    """({obra: número} que `ajenas` añade a `suyas`, obras que chocan): choca la que trae un número que ya es de otro
    libro. Si es otra edición de uno que ya está, lleva el número de ese."""
    nuevas, chocan = {}, set()
    for obra, n in ajenas.items():
        if obra in suyas or not any(m == n and not _misma_obra(obra, x) for x, m in suyas.items()):
            nuevas[obra] = suyas.get(obra, n)
        elif (m := next((m for x, m in suyas.items() if _misma_obra(obra, x)), None)) is not None:
            nuevas[obra] = m
        else:
            chocan.add(obra)
    return nuevas, chocan


def _equivalen(una, otra, obras, listas):
    """¿Son dos formas de escribir el nombre de la misma saga de un autor? `obras`: {clave: {obra: número}}; `listas`:
    {clave: obras de la lista del texto del autor}. Si sus números ya son de otros libros, son dos series («Viaje al Reino
    de la fantasía» y «El Reino de la Fantasía»); si se salen de la cuenta, son de una colección («Leo Caldas 547»)."""
    suyas, ajenas = obras.get(una, {}), obras.get(otra, {})
    nuevas, chocan = _suma_numeros(suyas, ajenas)
    comunes = ajenas.keys() & (suyas.keys() | listas.get(una, set())) | suyas.keys() & listas.get(otra, set())
    tope = max([len(listas.get(una, ())), *suyas.values()]) + 10
    if una in listas and otra in listas or 3 * len(chocan) > len(comunes) or max(nuevas.values(), default=0) > tope:
        return False
    a, b = set(una.split()) - DE_PASO, set(otra.split()) - DE_PASO
    trato_a, trato_b = a & TRATAMIENTOS, b & TRATAMIENTOS
    a, b = a - TRATAMIENTOS, b - TRATAMIENTOS
    if not a or not b or not (a <= b or b <= a) or DE_EDICION.search(' '.join(a ^ b)):
        return False
    if a == b or trato_a and trato_a == trato_b:  # «Doctora Kay Scarpetta», «Inspector (John) Rebus»
        return True
    return bool(comunes)


def nombres_equivalentes(obras, listas):
    """{clave: clave} con la que se queda cada saga de un autor escrita de varias formas.

    «Kay Scarpetta» y «Doctora Kay Scarpetta», «Departamento Q» y «Los casos del Departamento Q» salían como dos sagas,
    cada una con los números que le faltaban a la otra (01/01/2027). Manda el nombre del texto del autor y, si no, el que
    llevan más entregas. Apunta en `obras` los números que la saga no tenía; los que ya tenía no se tocan."""
    salida = {}
    claves = sorted(obras.keys() | listas.keys(), key=lambda k: (k not in listas, -len(obras.get(k, {})), k))
    for i, buena in enumerate(claves):
        if buena in salida:
            continue
        for otra in claves[i + 1:]:
            if otra not in salida and _equivalen(buena, otra, obras, listas):
                salida[otra] = buena
                obras[buena] = obras.get(buena, {}) | _suma_numeros(obras.get(buena, {}), obras.get(otra, {}))[0]
    return salida


def _une_nombres(autor_texto, explicitos, obras_del_autor, edition_key):
    """Junta en `explicitos` las sagas de un autor escritas de varias formas y devuelve {clave: clave que se queda}."""
    obras, listas = {}, {}
    for s in (autor_texto or {}).get('sagas', []):
        if clave := nombre_serie(s['nombre']):
            claves = [edition_key(x) for x in s['libros']]
            listas.setdefault(clave, set()).update(claves)
            for obra, n in zip(claves, numeros_de_lista(s, edition_key, explicitos, obras_del_autor, autor_texto)):
                if n is not None and obra in obras_del_autor:  # el resto puede ser uno nuestro con el título en inglés
                    obras.setdefault(clave, {}).setdefault(obra, n)
    for (obra, clave), n in explicitos.items():
        obras.setdefault(clave, {}).setdefault(obra, n)
    iguales = nombres_equivalentes(obras, listas)
    for buena in set(iguales.values()):
        for obra, n in obras[buena].items():
            explicitos.setdefault((obra, buena), n)
    return iguales


def con_nombre(libros, autores, textos, b=None):
    """[(nombre de la saga, [(número o None, ediciones)])]: listas de entregas en orden de lectura; cada entrega es la lista de sus ediciones (la primera publicada, delante).

    Una saga es del mismo primer autor (o de los mismos dos, los firme quien los firme primero) y tiene al menos dos entregas distintas. El primer libro, que casi nunca lleva
    número («La asistenta»), entra como el 1 si se titula como la serie. Un mismo número es una sola entrega: sus
    ediciones («Rey de la gula (Pecados 6)» y «Pecados 6. Rey de la gula. Edición especial») comparten vecinos, en vez
    de que «Siguiente» lleve de una edición a la otra. Los estuches y packs no son entregas.
    `b`: lo que se usa de build-reading-catalogue.py, para que él mismo pueda llamar sin cargarse otra vez."""
    b = b or catalogo()
    slug_de = {}
    for a in autores:
        slug_de.setdefault(a['nombre'], a.get('slug'))
    candidatos, explicitos, sub, catalogo_de, numero_de, dichos, iguales = [], {}, subseries(libros), {}, {}, {}, {}
    for libro in libros:
        if (libro.get('estado') != 'publicado' or not libro.get('autores') or libro['autores'][0] in b.COLLECTIVE_AUTHORS
                or es_pack(libro['titulo'])):
            continue
        autor, obra, dicho = libro['autores'][0], b.edition_key(libro['titulo']), numero_explicito(libro, sub)
        candidatos.append((autor, obra, dicho, libro))
        catalogo_de.setdefault(autor, set()).add(obra)
    for autor, obra, dicho, libro in candidatos:
        if dicho:
            explicitos.setdefault(autor, {}).setdefault((obra, dicho[0]), dicho[1])
        dichos.setdefault(autor, []).append((libro['titulo'], dicho))
    for autor, obra, _, libro in candidatos:  # el título, cuando Amazon habla de otra serie: «The Defender (Dioses del juego, 2)»
        if escrito := del_titulo(libro['titulo']):
            explicitos.setdefault(autor, {}).setdefault((obra, escrito[0]), escrito[1])
    for autor, suyos in dichos.items():
        suma_sin_subtitulo(suyos, explicitos.setdefault(autor, {}), catalogo_de[autor], b.edition_key)
        iguales[autor] = _une_nombres(textos.get(slug_de.get(autor)), explicitos[autor], catalogo_de[autor], b.edition_key)
    grupos, sueltos, claves_texto, nombres = {}, {}, {}, {}
    for autor, obra, explicito, libro in candidatos:
        dicho, del_texto = None, ''
        if explicito and (obra, buena := iguales[autor].get(explicito[0])) in explicitos[autor]:
            explicito = buena, explicitos[autor][obra, buena]
        for i, s in enumerate((textos.get(slug_de.get(autor)) or {}).get('sagas', [])):
            if any(b.edition_key(x) == obra for x in s['libros']) and (nombre := nombre_serie(s['nombre'])):
                if (autor, i) not in claves_texto:
                    claves_texto[autor, i] = _claves_del_texto(s, nombre, explicitos.get(autor, {}), b.edition_key)
                    dados = numeros_de_lista(s, b.edition_key, explicitos.get(autor, {}), catalogo_de[autor], textos[slug_de[autor]])
                    for k, n in zip(claves_texto[autor, i], dados):
                        numero_de.setdefault((autor, nombre), {}).setdefault(k, n)
                dicho = nombre, claves_texto[autor, i][b.saga_position(s, libro['titulo'])]
                del_texto = s['nombre']
                break
        if not dicho and explicito:
            dicho = explicito[0], (explicito[1], 0)
        if dicho:
            grupos.setdefault((autor, dicho[0]), {}).setdefault(dicho[1], []).append(libro)
            votos = nombres.setdefault((autor, dicho[0]), {})
            amazon, titulo = (libro.get('saga_amazon') or {}).get('nombre') or '', _dice(libro['titulo'])
            del_autor = next((n for n in nombres_del_texto(del_texto) if nombre_serie(n) == dicho[0]), '')
            for nombre, peso in ((del_autor, 100), (nombre_saga(amazon, textos_de(libro)), 10),
                                 (nombre_visible(titulo[2]) if titulo else '', 1)):
                if nombre and iguales[autor].get(c := nombre_serie(nombre), c) == dicho[0]:
                    votos[nombre] = votos.get(nombre, 0) + peso
        else:
            sueltos.setdefault((autor, nombre_serie(re.sub(r'\([^()]*\)', ' ', libro['titulo']))), []).append(libro)
    _une_coautores(grupos, nombres, numero_de, b.edition_key)
    salida = []
    for clave, entregas in sorted(grupos.items()):
        primera = min(entregas)  # (n, 0) numerada; (0, k) k-ésima del texto antes de cualquier número
        # El título sin número es el primero si lo que falta es el principio; «Meditaciones: 103 (Los pequeños libros
        # de la sabiduría)» lleva el número de su colección, no es la entrega 103 de «Meditaciones».
        if 1 < primera[0] <= 20 or (primera[0] == 0 and primera[1] > 1):
            for libro in sueltos.get(clave, ()):
                entregas.setdefault((0, 0), []).append(libro)
        if len(entregas) >= 2:
            votos = nombres.get(clave) or {}
            orden = sorted(entregas)
            # Lo que solo está en la lista del autor lleva el número que esa lista permite saber (numeros_de_lista) o
            # ninguno; (0, 0) es el que abre la serie.
            dados = numero_de.get(clave, {})
            numeros = [(k[0] or 1) if not k[1] else dados.get(k) for k in orden]
            salida.append((max(votos, key=lambda n: (votos[n], n)) if votos else clave[1].capitalize(),
                           [(n, sorted(entregas[k], key=lambda x: (x.get('fecha_publicacion') or '9999', x['slug'])))
                            for n, k in zip(numeros, orden)]))
    return salida


def textos_con_saga(carpeta):
    """{slug: texto} de los autores identificados con sagas. Sin load_author_texts: repara la prosa de los 2.700 textos
    (50 s) y aquí solo se comparan títulos por su clave de edición."""
    textos = {}
    for path in sorted(Path(carpeta).glob('*.json')):
        try:
            t = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            continue  # load_author_texts ya avisa del fichero roto
        if isinstance(t, dict) and t.get('identificado') is True and isinstance(t.get('sagas'), list) and t['sagas']:
            textos[path.stem] = t
    return textos


def del_repositorio(root):
    """Las sagas del catálogo de `root` como listas de entregas de rutas de ficha; [] si no hay catálogo."""
    b = catalogo()
    datos = b.catalogue_store.load(Path(root) / 'data' / 'reading-catalogue.json')
    autores = b.load_author_records(Path(root) / 'data' / 'reading-authors.json')
    return [[[f"/recomendaciones/libros/{x['slug']}/" for x in ediciones] for ediciones in entregas]
            for entregas in sagas(datos['libros'], autores, textos_con_saga(Path(root) / b.AUTHOR_TEXTS_DIR))]
