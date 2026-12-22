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


def cola_traducida(texto):
    """Posición donde empieza la cabecera de la traducción en el texto; None si no la tiene."""
    if not isinstance(texto, str):
        return None
    cabecera = TRANSLATION_INLINE.search(texto)
    return cabecera.start() if cabecera else None


def detecta_sinopsis_idioma(book):
    """Motivo si alguna sinopsis del libro está en otro idioma o lleva detrás su traducción; None si cumple."""
    for campo in CAMPOS:
        if cola_traducida(book.get(campo)) is not None:
            return f'{campo} con la traducción inglesa detrás'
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


def lengua_del_titulo(titulo, candidata=None):
    """Lengua de la edición según el título: una marca explícita, o (con la lengua de su sinopsis como candidata)
    alguna palabra propia de esa lengua y ninguna propia del castellano. «Diari d'una apàtrida» con sinopsis
    catalana es catalán; «El amor de una madre» con sinopsis inglesa sigue siendo castellano."""
    if not isinstance(titulo, str):
        return None
    marca = MARCA_TITULO.search(titulo)
    if marca:
        return next(c for c, patron in _MARCAS.items() if re.fullmatch(patron, marca.group(1), re.I))
    if candidata not in VACIAS:
        return None
    # «Art for All: Surrealistas»: el nombre de la colección no dice la lengua; manda lo que sigue a los dos puntos.
    final = PALABRAS.findall(titulo.rsplit(':', 1)[-1].casefold())
    palabras = PALABRAS.findall(titulo.casefold())
    propias = any(p in VACIAS[candidata] and p not in VACIAS['es'] for p in final)
    castellanas = any(p in VACIAS['es'] and p not in VACIAS[candidata] for p in palabras)
    return candidata if propias and not castellanas else None


def lengua_de_la_edicion(book):
    """Lengua de la edición si no es castellano; None si lo es o no se puede asegurar."""
    if book.get('idioma') and book['idioma'] != 'es':
        return book['idioma']
    candidata = next((idioma_de(book.get(c)) for c in CAMPOS if idioma_de(book.get(c))), None)
    return lengua_del_titulo(book.get('titulo'), candidata)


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
        corte = cola_traducida(book.get(campo))
        if corte is not None:
            book[campo] = book[campo][:corte].rstrip()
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
