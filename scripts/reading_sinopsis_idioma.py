"""Sinopsis en otro idioma: detector y reparador únicos.

Algunas fuentes (todostuslibros, Google Books) devuelven para ediciones españolas la sinopsis inglesa, italiana,
catalana... de otra edición. Publicada así, la ficha en castellano muestra un texto que el lector no espera y que
Google ve como contenido en otro idioma.

Detector: palabras vacías propias de cada idioma (las que el castellano no usa). Un texto es de otro idioma cuando sus
palabras propias de ese idioma superan con claro margen a las propias del castellano frente a él; un texto bilingüe
(«El escudo del valor / The Value Shield» con las dos versiones) tiene las dos cuentas altas y se conserva.

Reparador: retira la sinopsis que no es castellana (la ficha sigue con su descripción breve); si no queda ninguna, se
retiran también su procedencia y tipo, para que la auditoría la vuelva a pedir. Lo mismo importa `reparar_en_origen`
(regla `sinopsis_idioma`) y lo usa el contrato tests/test_reading_sinopsis_idioma.py.

    python scripts/reading_sinopsis_idioma.py            # solo informa
    python scripts/reading_sinopsis_idioma.py --aplicar  # reescribe los trozos de data/reading-catalogue/libros
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

CAMPOS = ('sinopsis_completa', 'sinopsis_breve')
PROCEDENCIA = ('sinopsis_fuente_url', 'sinopsis_tipo')
MINIMO_PALABRAS = 15      # textos más cortos (títulos, rótulos, listas) no dan para decidir
MINIMO_PROPIAS = 5        # palabras propias del otro idioma que hacen falta como mínimo
MARGEN = 2.0              # veces que deben superar a las propias del castellano frente a ese idioma
PALABRAS = re.compile(r"[a-záéíóúüñàèìòùçâêîôûãõäößœ·]+")   # «l'universo», «d'en»: el apóstrofo separa

VACIAS = {
    'es': 'el la los las de del que y en un una por con para es se no su sus al lo como más pero sobre este esta '
          'entre cuando también desde hasta muy sin ya le les nos fue era han ha hay porque donde',
    'en': 'the of and to in is that for with on as by this from his her are was it an be their which into have has '
          'who will can its they you your our not but or at been were',
    'it': 'il lo la i gli le l di del della dei che e è un una per con non nel nella sono dal dalla anche come più '
          'questo questa tra quando ma al alla delle degli si suo sua loro ancora ha nei sul sulla ai',
    'pt': 'o os as de do da dos das que e em um uma por com para não no na se ao mais como seu sua mas também são pelo '
          'pela foi às nos nas uma ele ela',
    'gl': 'o os as de do da dos das que e en un unha por con para non no na se ao máis como seu súa pero tamén son '
          'polo pola foi ás nos nas',
    'fr': 'le la les l d des du de et un une pour avec dans est qui que au aux sur pas plus par ce cette son ses il '
          'elle sont leur nous vous mais où',
    'ca': 'el la els les l d de del que i en un una per amb és no al com més però sobre aquest aquesta entre quan també '
          'fins molt sense seu seva hi ha va dels pels',
    'de': 'der die das und ist nicht mit den dem des ein eine einen zu von im auf für sich auch als wie aus bei '
          'nach über werden wird sind war',
}
VACIAS = {idioma: frozenset(texto.split()) for idioma, texto in VACIAS.items()}


def idioma_de(texto):
    """Código del idioma ajeno ('en', 'it'...) si el texto no es castellano; None si lo es o no se puede asegurar."""
    if not isinstance(texto, str):
        return None
    palabras = PALABRAS.findall(texto.casefold())
    if len(palabras) < MINIMO_PALABRAS:
        return None
    mejor, propias_mejor, propias_es = None, 0, 0
    for idioma, vacias in VACIAS.items():
        if idioma == 'es':
            continue
        propias = sum(p in vacias and p not in VACIAS['es'] for p in palabras)
        castellanas = sum(p in VACIAS['es'] and p not in vacias for p in palabras)
        if propias > propias_mejor:
            mejor, propias_mejor, propias_es = idioma, propias, castellanas
    if mejor and propias_mejor >= MINIMO_PROPIAS and propias_mejor >= MARGEN * max(propias_es, 1):
        return mejor
    return None


# Cola traducida: Amazon pone tras la sinopsis española la cabecera «ENGLISH DESCRIPTION» y el mismo texto en inglés,
# en su párrafo o en línea tras el punto final («…aporta. ENGLISH DESCRIPTION Why do…», 10 libros 22/12). El
# extractor (reading_editorial_sources._synopsis_paragraphs) corta ahí con este mismo patrón; el reparador recorta lo ya
# guardado.
TRANSLATION_INLINE = re.compile(
    r'(?<=[.!?…»"”)])\s+(english (description|version|synopsis|summary)|(descripci[oó]n|sinopsis|versi[oó]n) en ingl[eé]s)'
    r'\b', re.I)


# Las editoriales de arte pegan la misma sinopsis en varias lenguas separadas por una raya («…pintora. " --- Berthe Morisot
# war die erste…»): 14 libros el 26/12, con el alemán y el inglés a la vista en la ficha.
SEPARADOR_DE_LENGUAS = re.compile(r'\s(?:-{3,}|\*{3,}|_{3,})\s')


def _rotulo_ajeno(palabras, idioma):
    """Un párrafo corto que es del otro idioma: alguna palabra propia suya y ninguna del castellano."""
    propias = VACIAS.get(idioma) or frozenset()
    return any(p in propias and p not in VACIAS['es'] for p in palabras) and not any(p in VACIAS['es'] and p not in propias for p in palabras)


def _parrafos_ajenos(texto):
    """Posición desde la que todos los párrafos que quedan están en otro idioma, con castellano delante; None si no la hay.

    Los facsímiles (Legare Street) pegan su aviso legal en inglés tras la sinopsis: ~350 libros publicados se quedaban sin
    ella porque el texto entero contaba como inglés (26/12/2026)."""
    corte = None
    for salto in reversed(list(re.finditer(r'\n\n', texto))):
        parrafo = texto[salto.end():].split('\n\n', 1)[0]
        palabras = PALABRAS.findall(parrafo.casefold())
        if len(palabras) >= MINIMO_PALABRAS:
            if not idioma_de(parrafo):
                break  # un párrafo en castellano (o sin rasgos claros): de aquí para arriba no se toca
            corte = salto.start()
        elif corte is not None and _rotulo_ajeno(palabras, idioma_de(texto[corte:])):
            corte = salto.start()  # el rótulo de la otra versión («The Great Divorce»)
        elif corte is not None and any(p in VACIAS['es'] for p in palabras):
            break  # frase corta en castellano: es el final de la sinopsis
        elif corte is None and not idioma_de(texto[salto.end():]) and any(p in VACIAS['es'] for p in palabras):
            break
    if corte is None or idioma_de(texto[:corte]) or len(PALABRAS.findall(texto[:corte].casefold())) < MINIMO_PALABRAS:
        return None
    return corte


def cola_traducida(texto):
    """Posición donde empieza la traducción pegada detrás del texto (con su cabecera, tras una raya o en párrafos
    aparte); None si no la hay."""
    if not isinstance(texto, str):
        return None
    cabecera = TRANSLATION_INLINE.search(texto)
    if cabecera:
        return cabecera.start()
    rayas = list(SEPARADOR_DE_LENGUAS.finditer(texto))
    for raya, fin in zip(rayas, [r.start() for r in rayas[1:]] + [len(texto)]):
        if idioma_de(texto[raya.end():fin]) and not idioma_de(texto[:raya.start()]):
            return raya.start()
    return _parrafos_ajenos(texto)


def sin_cola(texto):
    """El texto sin la traducción de detrás; igual si no la lleva. Si le faltaba el punto final se le pone: detrás venía otro
    párrafo, así que la frase estaba entera (sin él, el contrato la daba por cortada y se perdía: 15 libros, 26/12)."""
    corte = cola_traducida(texto)
    if corte is None:
        return texto
    texto = texto[:corte].rstrip()
    return texto + '.' if texto and texto[-1].isalnum() else texto


def cabeza_traducida(texto):
    """Posición donde empieza el castellano si delante va su traducción y una raya («Magical Artifacts… ___ ¿Y si los
    grandes mitos…», 26/12); None si no la hay."""
    if not isinstance(texto, str):
        return None
    rayas = list(SEPARADOR_DE_LENGUAS.finditer(texto))
    for raya, fin in zip(rayas, [r.start() for r in rayas[1:]] + [len(texto)]):
        detras = texto[raya.end():fin]
        if idioma_de(texto[:raya.start()]) and len(PALABRAS.findall(detras)) >= MINIMO_PALABRAS and not idioma_de(detras):
            return raya.end()
    return None


def detecta_sinopsis_idioma(book):
    """Motivo si alguna sinopsis del libro está en otro idioma o lleva detrás su traducción; None si cumple."""
    for campo in CAMPOS:
        if cola_traducida(book.get(campo)) is not None:
            return f'{campo} con una traducción detrás'
        if cabeza_traducida(book.get(campo)) is not None:
            return f'{campo} con una traducción delante'
    for campo in CAMPOS:
        idioma = idioma_de(book.get(campo))
        if idioma:
            return f'{campo} en otro idioma ({idioma})'
    return None


NOMBRES = {'en': 'inglés', 'it': 'italiano', 'pt': 'portugués', 'gl': 'gallego', 'fr': 'francés', 'ca': 'catalán',
           'de': 'alemán', 'eu': 'euskera'}
# El título lo dice sin dudas: «(català)», «(Versión en inglés)», «(English Edition)».
_MARCAS = {'ca': r'catal[aà]n?|catalana', 'gl': r'galego|gallego', 'eu': r'euskara|euskera', 'en': r'ingl[eé]s|english',
           'fr': r'franc[eé]s|fran[cç]ais', 'it': r'italiano', 'pt': r'portugu[eé]s', 'de': r'alem[aá]n|deutsch'}
MARCA_TITULO = re.compile(r'\((?:(?:versi[oó]n|edici[oó]n?|edition) en |)(' + '|'.join(_MARCAS.values()) +
                          r')(?: edition)?\)', re.I)
# Los mangas de Planeta Cómic en catalán: «Naruto Català n. 50/72», «Bola de Drac Sèrie Vermella n. 274» (en castellano
# es «Bola de Dragón»). No vale la palabra suelta: «La vida de Neus Català convertida en novela» es castellano.
CATALAN_SIN_PARENTESIS = re.compile(r'\bbola de drac\b|\bcatal[aà] n(?:\.|º|[uú]m)', re.I)


def lengua_del_titulo(titulo, candidata=None):
    """Lengua de la edición según el título: una marca explícita, o (con la lengua de su sinopsis como candidata)
    alguna palabra propia de esa lengua y ninguna propia del castellano. «Diari d'una apàtrida» con sinopsis
    catalana es catalán; «El amor de una madre» con sinopsis inglesa sigue siendo castellano."""
    if not isinstance(titulo, str):
        return None
    marca = MARCA_TITULO.search(titulo)
    if marca:
        return next(c for c, patron in _MARCAS.items() if re.fullmatch(patron, marca.group(1), re.I))
    if CATALAN_SIN_PARENTESIS.search(titulo):
        return 'ca'
    if candidata not in VACIAS:
        return None
    # «Art for All: Surrealistas»: el nombre de la colección no dice la lengua; manda lo que sigue a los dos puntos.
    final = PALABRAS.findall(titulo.rsplit(':', 1)[-1].casefold())
    palabras = PALABRAS.findall(titulo.casefold())
    propias = any(p in VACIAS[candidata] and p not in VACIAS['es'] for p in final)
    castellanas = any(p in VACIAS['es'] and p not in VACIAS[candidata] for p in palabras)
    return candidata if propias and not castellanas else None


# Sin sinopsis que lo diga (23/12/2026): las altas de los listados de Amazon (#2686) traen ediciones sin texto propio
# cuyo único dato es el título. Solo se decide con un ISBN de fuera del ámbito hispano y un título sin rastro del
# castellano; lo bilingüe («Vivir adrede / To Live Purposely», «in English and Spanish»), lo que va entre paréntesis
# («Puedo ser fuerte (I Can Be)», «(Seinen - The Fable)») y los sellos de nombre castellano («Pika Ediciones») se
# conservan. Medido: 4 de 28.156 publicados (ver .ci/kdp-idiomas-2026-12-23.md).
ISBN_HISPANOS = ('97884', '97913', '978607', '978968', '978970', '978950', '978987', '978956', '978958', '978612',
                 '9789972', '978980', '9789942', '9789978', '978959', '97899905', '9789974', '97899953', '9789968',
                 '9789945', '97899934', '97899939', '97899923', '97899926', '97899924', '9789962')
BILINGUE = re.compile(r'/\s|\b(spanish|espa[ñn]ol|castellano|biling[üu]e|bilingual|dual)\b', re.I)
SELLO_CASTELLANO = re.compile(r'\b(ediciones|editorial|libros|espa[ñn]ol)\b', re.I)
SOLO_CASTELLANO = re.compile(r'[ñ¿¡]')
TILDES_AGUDAS = re.compile(r'[áíóú]')   # ni el inglés, ni el alemán, ni el francés, ni el italiano las usan
MINIMO_TITULO = 2                       # palabras propias (distintas) de la otra lengua en el título


def texto_castellano(book):
    """True si alguna sinopsis da para decidir (MINIMO_PALABRAS) y no es de otra lengua."""
    return any(isinstance(book.get(c), str) and len(PALABRAS.findall(book[c].casefold())) >= MINIMO_PALABRAS
               and not idioma_de(book[c]) for c in CAMPOS)


def lengua_sin_sinopsis(book):
    """Lengua de una edición sin sinopsis castellana, solo por su título y su ISBN; None si no se puede asegurar."""
    isbn, titulo = str(book.get('isbn13') or ''), book.get('titulo')
    if not isinstance(titulo, str) or not isbn or isbn.startswith(ISBN_HISPANOS) or texto_castellano(book):
        return None
    editorial = book.get('editorial') if isinstance(book.get('editorial'), str) else ''
    if BILINGUE.search(titulo) or SOLO_CASTELLANO.search(titulo) or SELLO_CASTELLANO.search(editorial):
        return None
    limpio = re.sub(r'\([^)]*\)|\[[^\]]*\]', ' ', titulo)
    palabras = PALABRAS.findall(limpio.casefold())
    mejor, propias_mejor = None, 0
    for idioma, vacias in VACIAS.items():
        if idioma == 'es' or (idioma in ('en', 'de', 'fr', 'it') and TILDES_AGUDAS.search(limpio)):
            continue
        if any(p in VACIAS['es'] and p not in vacias for p in palabras):
            continue
        propias = len({p for p in palabras if p in vacias and p not in VACIAS['es']})  # «n.E.E» no son dos «e»
        if propias > propias_mejor:
            mejor, propias_mejor = idioma, propias
    return mejor if propias_mejor >= MINIMO_TITULO else None


def codigo_lengua(nombre):
    """«Inglés», «English», «portugués»… (el «Idioma» de la ficha de Amazon) → 'en', 'pt'…; 'es' para el castellano;
    None si no se reconoce.

    Una edición en varias lenguas las trae todas por orden alfabético («Alemán, Español, Francés»): si está el castellano,
    es la que cuenta. 26/12/2026: de 125 fichas así entre 25.359, 35 lo traían detrás y sus libros salían del catálogo."""
    if not isinstance(nombre, str) or not nombre.strip():
        return None
    plano = ''.join(c for c in unicodedata.normalize('NFKD', nombre.strip().casefold()) if not unicodedata.combining(c))
    if any(re.match(r'(espa[ñn]ol|castellano|spanish)\b', parte.strip()) for parte in plano.split(',')):
        return 'es'
    return next((c for c, patron in _MARCAS.items() if re.match(r'(?:' + patron + r')\b', plano, re.I)), None)


def lengua_de_la_edicion(book):
    """Lengua de la edición si no es castellano; None si lo es o no se puede asegurar."""
    if book.get('idioma') and book['idioma'] != 'es':
        return book['idioma']
    candidata = next((idioma_de(book.get(c)) for c in CAMPOS if idioma_de(book.get(c))), None)
    return lengua_del_titulo(book.get('titulo'), candidata) or lengua_sin_sinopsis(book)


def titulo_en_castellano(titulo, lengua):
    """True si el título (sin paréntesis) tiene palabras vacías solo castellanas frente a `lengua` y ninguna solo de ella.
    26/12/2026: Amazon da por inglesa «Microcosmos del movimiento. Una mirada funcional al desarrollo» y por catalana
    «Madre de lunas y cunas»; «Russian painting» o «On és el Bru?» no cumplen esto y siguen a la ficha."""
    palabras = set(PALABRAS.findall(re.sub(r'\([^)]*\)', ' ', titulo or '').casefold()))
    otras = VACIAS.get(lengua, frozenset())
    return bool(palabras & (set(VACIAS['es']) - set(otras))) and not palabras & (set(otras) - set(VACIAS['es']))


PARTES_DE_TITULO = re.compile(r'\s[/·-]\s|:\s')


def contradice_castellano(book, lengua):
    """True si la propia ficha desmiente que la edición esté solo en `lengua`, la que dice Amazon.

    26/12/2026: con el dato de Amazon a secas, la carga ya había retirado «Steve McQueen. 66-76-26» y la obra de Mozart
    editada y traducida por Hiperión. Lo desmienten: el título en castellano, entero o en una de sus partes («El cor no
    en té mai prou · El corazón no tiene nunca suficiente»), y una sinopsis castellana, salvo en las otras lenguas de
    España, cuyos libros la llevan a menudo."""
    titulo = str(book.get('titulo') or '')
    if any(titulo_en_castellano(parte, lengua) for parte in (titulo, *PARTES_DE_TITULO.split(titulo))):
        return True
    return lengua not in ('ca', 'eu', 'gl') and texto_castellano(book) and not lengua_del_titulo(titulo, lengua)


def marca_lengua(book):
    """Una edición en otra lengua que la fuente dio por castellana: corrige `idioma` y la descripción base
    («Edición de X en castellano»). La carga la retira después (reading_quarantine.repair_retire_otra_lengua),
    porque el catálogo es de ediciones en castellano. Devuelve True si cambió algo."""
    lengua = lengua_de_la_edicion(book)
    if not lengua or book.get('idioma') == lengua:
        return False
    book['idioma'] = lengua
    if isinstance(book.get('descripcion_breve'), str):
        book['descripcion_breve'] = book['descripcion_breve'].replace(' en castellano,', f' en {NOMBRES.get(lengua, lengua)},')
    return True


def repara_sinopsis_idioma(book, ctx=None):
    """Retira las sinopsis en otro idioma (y su procedencia si no queda ninguna). Antes, si el título confirma que la
    edición entera está en esa lengua, lo anota (marca_lengua). Devuelve los campos retirados."""
    retirados = int(marca_lengua(book))
    for campo in CAMPOS:
        if (inicio := cabeza_traducida(book.get(campo))) is not None:
            book[campo] = book[campo][inicio:].lstrip()
            retirados += 1
        if cola_traducida(book.get(campo)) is not None:
            book[campo] = sin_cola(book[campo])
            if not book[campo]:
                del book[campo]
            retirados += 1
    for campo in CAMPOS:
        if idioma_de(book.get(campo)):
            del book[campo]
            retirados += 1
    if retirados and not any(book.get(campo) for campo in CAMPOS):
        for campo in PROCEDENCIA:
            retirados += book.pop(campo, None) is not None
    return retirados


def aplicar(raiz, escribir=False):
    """Pasa el mismo reparador por cada trozo del catálogo. Devuelve (motivos, ids)."""
    motivos, ids = {}, []
    for ruta in sorted((raiz / 'data/reading-catalogue/libros').glob('*.json')):
        libros = json.loads(ruta.read_text(encoding='utf-8'))
        cambiado = False
        for libro in libros:
            motivo = detecta_sinopsis_idioma(libro)
            if not motivo:
                if not marca_lengua(libro):
                    continue
                motivo = f"edición en {libro['idioma']} según el título"
            repara_sinopsis_idioma(libro)
            motivos[motivo] = motivos.get(motivo, 0) + 1
            ids.append(libro.get('id'))
            cambiado = True
        if cambiado and escribir:
            ruta.write_text(json.dumps(libros, ensure_ascii=False, sort_keys=True, indent=2) + '\n',
                            encoding='utf-8', newline='\n')
    return motivos, ids


if __name__ == '__main__':
    raiz = Path(__file__).resolve().parents[1]
    motivos, ids = aplicar(raiz, escribir='--aplicar' in sys.argv)
    print(json.dumps({'libros': len(ids), 'motivos': motivos, 'aplicado': '--aplicar' in sys.argv}, ensure_ascii=False))
    if '--ver' in sys.argv:
        print('\n'.join(ids))
