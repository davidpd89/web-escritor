"""Signos que la fuente rompe al copiar un texto: comillas de Windows, frases pegadas, espacios convertidos en «á» y tildes sueltas.

Medido el 28/12/2026 sobre 41.292 fichas: 105 textos con caracteres invisibles donde iban comillas o rayas, unos 1.250
con dos frases pegadas («los minerales.Los metales») y un puñado como «enáTambién esto pasaráádesatará». Las tres
clases (y la tilde suelta, medida aparte) se deshacen sin adivinar nada; un texto sano sale idéntico y una segunda pasada no cambia nada.
"""
import re
import unicodedata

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


# La tecla de la tilde suelta («´», «`»), en vez de un apóstrofo («O´Keeffe», «d´urgència») o de la tilde de la vocal
# («evolucio´n», «ma`s»). Lo que no es claramente una de las dos («Ihya `ulum», «`discurso´», «p´racticas», y todo en
# mayúsculas tras más de una letra: «EVOLUCIO´N») se queda.
APOSTROFOS = (
    re.compile(rf'(\b[^\W\d_]|[{_MINUSCULA}])[´`](?=[{_MAYUSCULA}])'),  # O´Keeffe, O´KEEFFE, Ana´D
    re.compile(r'([^\W\d_])[´`](?=(?:re|ve|ll)\b)'),          # You´re, We´ve, He´ll
    re.compile(r'\b([DdLl])[´`](?=[^\W\d_])'),                # d´urgència, l´obispu
    re.compile(r'([^\W\d_])[´`](?=[ltd]\b)'),                 # Li´l, Vela´l
    re.compile(r'([b-df-hj-np-tv-z])[´`](?=s\b)'),            # audry´s, Benjamin´s
)
TILDES_EN_VOCAL = (
    re.compile(rf'(?<=[^\W\d_])([aeiou])´(?=[{_MINUSCULA}]{{2}}|[an]\b)'),       # ine´ditos, di´a, evolucio´n
    re.compile(r'\b((?:[Mm]|[Jj]am|[Aa]dem|[Dd]etr|[Aa]tr|[Qq]uiz)a)[´`](?=s\b)'),  # ma`s
)


def controles_de_windows(texto):
    if not any('\x80' <= c <= '\x9f' for c in texto):
        return texto
    return ELIPSIS.sub('…', texto).translate(CONTROLES)


def tildes_sueltas(texto):
    if '´' not in texto and '`' not in texto:
        return texto
    texto = unicodedata.normalize('NFC', texto)  # «Can\u0303o´n»: con la ñ en dos signos la vocal no se reconoce
    for patron in APOSTROFOS:
        texto = patron.sub(r"\1'", texto)
    for patron in TILDES_EN_VOCAL:
        texto = patron.sub('\\1\u0301', texto)
    return unicodedata.normalize('NFC', texto)


def _separar(m):
    palabra = m.group()
    return palabra if DIRECCION.search(palabra) else PEGADAS.sub(r'\1 ', palabra)


def frases_pegadas(texto):
    return PALABRA.sub(_separar, texto) if PEGADAS.search(texto) else texto


def reparar_signos(texto):
    """El texto con las cuatro clases deshechas."""
    texto = tildes_sueltas(controles_de_windows(texto))  # antes que la «á» de relleno: «pasara´ádesatará»
    if 'á' in texto:
        for patron, bien in ESPACIO_COMO_A:
            texto = patron.sub(bien, texto)
    return frases_pegadas(texto)
