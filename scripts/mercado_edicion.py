"""País en el que se publica una edición, para no llamar «en España» a lo que sale en otro sitio.

Amazon.es vende también ediciones de México, Argentina o Estados Unidos: que un libro tenga ficha allí no dice que se
publique en España (la de Murakami anunciaba como «próximo libro en España» la edición de Planeta Mexicana, 01/01/2027).
El dato que sí lo dice es el prefijo del ISBN, que asigna la agencia de cada país. Cuando no basta (los prefijos del
inglés los usan por igual Estados Unidos, el Reino Unido y la autopublicación) no se afirma ningún país.
"""
import re

from editoriales_wikidata import PAISES

ESPANA = 'España'
NOMBRES = {'Q29': ESPANA, 'Q96': 'México', 'Q414': 'Argentina', 'Q739': 'Colombia', 'Q298': 'Chile', 'Q419': 'Perú',
           'Q77': 'Uruguay', 'Q717': 'Venezuela', 'Q736': 'Ecuador', 'Q241': 'Cuba'}
PREFIJOS = tuple((prefijo, NOMBRES[q]) for q, prefijos in PAISES.items() for prefijo in prefijos)
# Andorra distribuye en España (Trotalibros), y Dorling Kindersley edita su fondo español con ISBN de Londres.
DISTRIBUYEN_AQUI = ('97899920', '9780241')
# Casas de fuera con línea en castellano para las librerías españolas, aunque su ISBN sea francés, inglés o alemán.
SELLOS_AQUI = re.compile(r'(?i)^(?:ediciones usborne|usborne|pika ediciones|taschen|k[oö]nemann|librero(?: ibp)?|jonglez|auzou|ballon)\b')
RAZON_MEXICANA = re.compile(r'(?i)\bmexicana\b|\bde m[eé]xico\b|\bs\.?\s?a\.? de c\.?\s?v\b')


def pais(book):
    """El país de la edición («España», «México»…) o '' si los datos no lo dicen."""
    isbn = re.sub(r'[^0-9]', '', str(book.get('isbn13') or ''))
    sello = str(book.get('editorial') or '').strip()
    if isbn.startswith(DISTRIBUYEN_AQUI):
        return ESPANA
    de_isbn = next((nombre for prefijo, nombre in PREFIJOS if isbn.startswith(prefijo)), '')
    if de_isbn in ('', ESPANA) and RAZON_MEXICANA.search(sello):
        return 'México'
    if not de_isbn and SELLOS_AQUI.match(sello):
        return ESPANA
    return de_isbn


def en_espana(book):
    """True solo si consta que la edición es para España; con la duda, no se dice."""
    return pais(book) == ESPANA


def extranjera(book):
    """El país de una edición que consta que es de fuera, o ''."""
    p = pais(book)
    return '' if p == ESPANA else p
