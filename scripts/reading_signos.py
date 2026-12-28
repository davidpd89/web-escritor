"""Signos que la fuente rompe al copiar un texto: comillas de Windows, frases pegadas y espacios convertidos en «á».

Medido el 28/12/2026 sobre 41.292 fichas: 105 textos con caracteres invisibles donde iban comillas o rayas, unos 1.250
con dos frases pegadas («los minerales.Los metales») y un puñado como «enáTambién esto pasaráádesatará». Las tres
clases se deshacen sin adivinar nada; un texto sano sale idéntico y una segunda pasada no cambia nada.
"""
import re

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


def reparar_signos(texto):
    """El texto con las tres clases deshechas."""
    texto = controles_de_windows(texto)
    if 'á' in texto:
        for patron, bien in ESPACIO_COMO_A:
            texto = patron.sub(bien, texto)
    return frases_pegadas(texto)
