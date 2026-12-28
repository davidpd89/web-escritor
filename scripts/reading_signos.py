"""Signos que la fuente rompe al copiar un texto: comillas de Windows, frases pegadas y espacios convertidos en «á».

Medido el 28/12/2026 sobre 41.292 fichas: 105 textos con caracteres invisibles donde iban comillas o rayas, unos 1.250
con dos frases pegadas («los minerales.Los metales») y un puñado como «enáTambién esto pasaráádesatará». Las tres
clases se deshacen sin adivinar nada; un texto sano sale idéntico y una segunda pasada no cambia nada.

La cuarta, vista recorriendo la web ese mismo día: la letra con tilde se perdió y dejó un hueco («cat logo», «Colecci N»).
Solo se une cuando las dos mitades no son palabras y con una única letra dan una del vocabulario de las sinopsis.
"""
import functools
import re
from pathlib import Path

# Windows-1252 leído como Latin-1: «“» llega como U+0093, que no se ve. Los cinco bytes sin letra asignada se quitan.
CONTROLES = {n: bytes([n]).decode('cp1252', 'ignore') for n in range(0x80, 0xA0)}
# U+008A es «Š» solo dentro de una palabra; tras una letra y ante un espacio es la elipsis de otra tabla.
ELIPSIS = re.compile('(?<=[^\\W\\d_])\x8a(?=\\s|$)')

# Latin-1 leído como CP850: el espacio duro (0xA0) sale «á».
_MAYUSCULA = 'A-ZÁÉÍÓÚÑÜ'
_MINUSCULA = 'a-záéíóúñü'
ESPACIO_COMO_A = (
    (re.compile(f'(?<=[.!?»”])á+(?=[«“¡¿{_MAYUSCULA}])'), ' '),        # «Latinoamérica.áá«Cees»
    (re.compile(f'(?<=[{_MINUSCULA}])á(?=[{_MAYUSCULA}][{_MINUSCULA}]{{2}})'), ' '),  # «enáTambién»
    (re.compile(f'(?<=[{_MINUSCULA}]{{2}})áá(?=[{_MINUSCULA}]{{3}})(?!á)'), 'á '),   # «pasaráádesatará»
    (re.compile('(?<![^\\W\\d_])á{4,}(?![^\\W\\d_])'), ' '),            # una línea entera de relleno
)

# Dos frases pegadas. Con tres minúsculas delante y dos detrás quedan fuera siglas, iniciales y versiones («S.A.»,
# «J.R.R.», «v2.Beta»); direcciones web y nombres de dominio («Booking.Com») se saltan enteros.
PALABRA = re.compile(r'\S+')
PEGADAS = re.compile(f'(?:(?<=[{_MINUSCULA}]{{3}})|(?<=[{_MINUSCULA}][»”]))([.!?…:;,])(?=[¡¿«“]?[{_MAYUSCULA}][{_MINUSCULA}]{{2}})')
DIRECCION = re.compile(r'https?:|www\.|[@/#_]|\.(?:com|org|net|es|cat|info|exe)\b', re.I)


def controles_de_windows(texto):
    if not any('\x80' <= c <= '\x9f' for c in texto):
        return texto
    return ELIPSIS.sub('…', texto).translate(CONTROLES)


def _separar(m):
    palabra = m.group()
    return palabra if DIRECCION.search(palabra) else PEGADAS.sub(r'\1 ', palabra)


def frases_pegadas(texto):
    return PALABRA.sub(_separar, texto) if PEGADAS.search(texto) else texto


VOCABULARIO = Path(__file__).resolve().parents[1] / 'config' / 'vocabulario-sinopsis.txt'
MITADES = re.compile(r'(?<!\w)([^\W\d_]+) {1,3}([^\W\d_]+)(?!\w)')
LETRAS = re.compile(r'[^\W\d_]+')
# En un texto que ya ha demostrado estar roto, una consonante suelta también es una mitad: «m todos», «a n».
CONSONANTE = frozenset('bcdfghjklmnpqrstvwxz')


@functools.lru_cache(maxsize=1)
def _mitades():
    """(palabras, {(antes, después): palabra}) de cada palabra con tilde o eñe; las ambiguas («est n») no entran."""
    try:
        palabras = frozenset(VOCABULARIO.read_text(encoding='utf-8').split())
    except OSError:
        return frozenset(), {}
    uniones = {}
    for palabra in palabras:
        for i, letra in enumerate(palabra):
            if letra in 'áéíóúñü' and 0 < i < len(palabra) - 1:
                uniones.setdefault((palabra[:i], palabra[i + 1:]), set()).add(palabra)
    return palabras, {**{k: min(v) for k, v in uniones.items() if len(v) == 1}, ('m', 's'): 'más'}


def _hueco(antes, despues):
    """(palabra, segura) que forman las dos mitades, o None. La «a» suelta casi siempre es de verdad («gustar a», «campa a
    sus anchas»): nunca es segura."""
    palabras, uniones = _mitades()
    antes, despues = antes.lower(), despues.lower()
    palabra = uniones.get((antes, despues))
    if not palabra:
        return None
    if despues == 'a':
        return (palabra, False) if antes not in palabras else None
    if len(antes) + len(despues) >= 4 and (antes not in palabras or despues not in palabras):
        return palabra, True
    return (palabra, False) if {antes, despues} & CONSONANTE or (antes, despues) == ('a', 'os') else None


def letras_perdidas(texto):
    """Une «cat logo» → «catálogo». Lo dudoso («m s», «Poes a») solo se une si el texto tiene dos huecos seguros."""
    sueltas = LETRAS.findall(texto.lower())
    if _mitades()[1].keys().isdisjoint(zip(sueltas, sueltas[1:])):
        return texto  # casi todos: sin mirar par a par, que el catálogo entero son 180.000 textos
    seguros, desde = set(), 0
    while m := MITADES.search(texto, desde):
        hueco = _hueco(*m.groups())
        if hueco and hueco[1]:
            seguros.add(hueco[0])
        desde = m.start(2)
    if not seguros:
        return texto
    salida, desde = [], 0
    while m := MITADES.search(texto, desde):
        hueco = _hueco(*m.groups())
        if hueco and (hueco[1] or len(seguros) > 1):
            antes, letra = m[1], hueco[0][len(m[1])]
            gritan = antes.isupper() and m[2].isupper()
            letra = letra.upper() if gritan or antes.isupper() and len(antes) > 1 else letra
            salida += [texto[desde:m.start()], antes, letra, m[2] if gritan else m[2].lower()]
            desde = m.end()
        else:
            salida.append(texto[desde:m.start(2)])
            desde = m.start(2)
    return ''.join(salida) + texto[desde:]


def reparar_signos(texto):
    """El texto con las cuatro clases deshechas."""
    texto = controles_de_windows(texto)
    if 'á' in texto:
        for patron, bien in ESPACIO_COMO_A:
            texto = patron.sub(bien, texto)
    return letras_perdidas(frases_pegadas(texto))
