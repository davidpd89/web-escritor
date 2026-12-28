"""Sinopsis cortadas por la FUENTE: detector y reparador únicos (15/12/2026).

Dos cortes que no hacemos nosotros (medido sobre data/reading-catalogue/libros, ver
.ci/samuel57-sinopsis-cortadas-2026-12-15.md):
- Planeta sirve un adelanto de unos 400 caracteres que acaba en «...» (292 fichas).
- todostuslibros/Penguin sirven el bloque visible de la sinopsis, cortado a mitad de palabra
  («…sociedades ibér», caso Antequera, isbn-9791388381577).

NO son cortes (y no se tocan): la sinopsis_breve acaba en «…» a propósito; un «...» de suspense en la
sinopsis de otra editorial («...el humanitarismo...»); firmas, listas de reseñas, títulos o series sin punto final.

Reparación: se recorta a la última frase completa; si queda demasiado corta, se descarta la sinopsis_completa.
26/12: entonces la ficha publicaba como sinopsis entera su sinopsis_breve, que acaba en «…» (es un extracto): 24 fichas
cortadas a la vista y fuera de toda cola de lectura (`sin_sinopsis` solo relee libros sin breve ni completa). Una ficha
cuya única sinopsis es la breve en «…» también es un corte: se quitan breve, tipo y fuente y vuelve a la cola
(sinopsis_almacen, reading-amazon-audit); la sinopsis no se inventa. Lo mismo importa `reparar_en_origen` (regla `sinopsis_cortada`) y lo usa el
contrato tests/test_reading_sinopsis_cortada.py: lo que el contrato rechaza es exactamente lo que se repara.

Uso sobre los datos existentes (mismo código que la carga):
    python scripts/reading_sinopsis_corte.py            # solo informa
    python scripts/reading_sinopsis_corte.py --aplicar  # reescribe los trozos de data/reading-catalogue/libros
"""
from __future__ import annotations

import json
import re
import sys
from bisect import bisect_left
from collections import Counter
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

SALTO = chr(10)
PUNTOS_SUSPENSIVOS = '...'
LONGITUD_ADELANTO_PLANETA = 450   # los adelantos miden 200-400; más largo con «...» es suspense del texto
MINIMO_TRAS_RECORTAR = 100        # caracteres: por debajo no hay sinopsis que merezca la pena publicar
FRASE_FIN = re.compile(r'[.!?…][»”"’)\]]*(?=\s|$)')
PALABRAS = re.compile(r'[^\W\d_]+(?:[-’\'][^\W\d_]+)*')
# Palabras funcionales: un texto que acaba en una de ellas sin puntuación está cortado, no «acabado en nombre».
VACIAS = frozenset('a al ante con contra de del desde e el en entre es ha hay la las le les lo los me mi mis ni no o para'
                   ' por que se si sin sobre su sus te tu un una uno unos unas y ya'.split())
VOCABULARIO = Path(__file__).resolve().parents[1] / 'config' / 'vocabulario-sinopsis.txt'
MINIMO_VOCABULARIO = 5   # veces que una palabra aparece completa (no al final de un texto) para entrar en el vocabulario


@lru_cache(maxsize=1)
def _vocabulario():
    """Palabras completas de las sinopsis (config/vocabulario-sinopsis.txt), ordenadas. Vacío si falta el fichero."""
    try:
        return tuple(sorted(set(VOCABULARIO.read_text(encoding='utf-8').split())))
    except OSError:
        return ()


def _palabra_truncada(palabra):
    """True si no es una palabra conocida pero sí el comienzo de una conocida («entrev» → «entrevistas»)."""
    vocab = _vocabulario()
    palabra = palabra.lower()
    if len(palabra) < 3 or not vocab:
        return False
    i = bisect_left(vocab, palabra)
    if i < len(vocab) and vocab[i] == palabra:
        return False
    return i < len(vocab) and vocab[i].startswith(palabra) and len(vocab[i]) >= len(palabra) + 2


def _host(url):
    return (urlsplit(url or '').hostname or '').removeprefix('www.')


def _frases(texto):
    """Finales de frase reales: «Dr.», «No.», «W.» (abreviatura o inicial en mayúscula) y «...» no cierran frase."""
    return [m for m in FRASE_FIN.finditer(texto)
            if texto[m.start() - 1:m.start()] != '.'   # «fueres...» no cierra frase: es el adelanto cortado
            and not re.search(r'(?<![^\W\d_])(?:[A-ZÁÉÍÓÚÑ]|Dra?|Sra?|Prof|No|Nº|Fr|Mons)\.$', texto[:m.end()])]


def _cola(texto):
    """Lo que sigue a la última frase terminada del último párrafo, y si ese párrafo tiene alguna frase terminada."""
    parrafo = texto.rsplit('\n\n', 1)[-1]
    fines = _frases(parrafo)
    if not fines:
        return parrafo, False
    return parrafo[fines[-1].end():], True


# --- renglones de imprenta convertidos en párrafos (28/12/2026) ------------------------------------------------------
# «La compañia blanca» llegó de Amazon con cada renglón del original como un párrafo («…narra las peripecias y aventuras
# que» / «acontecen a tres amigos…») y, además, cortada a media frase: el detector de cortes mira el último párrafo y ahí
# solo había medio renglón. 538 fichas publicadas tenían la misma forma. Un poema también parte la frase, pero en versos:
# solo se une la cadena en la que algún renglón pasa de VERSO_MAXIMO (medido: por debajo son versos, listas y pareados).
# El renglón que sigue en mayúscula se deja: la mitad de las veces es otra frase tras un punto que falta.
PARRAFO = SALTO + SALTO
VERSO_MAXIMO = 60


def _sigue(antes, despues):
    """La frase de `antes` continúa en `despues`: acaba en letra o coma y sigue en minúscula."""
    return bool(antes) and (antes[-1].isalpha() or antes[-1] == ',') and despues[:1].islower()


def unir_renglones(texto):
    """El texto con las frases partidas en renglones otra vez enteras; idéntico si no las tiene (o si son versos)."""
    if not isinstance(texto, str) or PARRAFO not in texto:
        return texto
    parrafos = [p.strip() for p in texto.split(PARRAFO)]
    cadenas = [[parrafos[0]]]
    for parrafo in parrafos[1:]:
        if _sigue(cadenas[-1][-1], parrafo):
            cadenas[-1].append(parrafo)
        else:
            cadenas.append([parrafo])
    unidos = [p for c in cadenas for p in ([' '.join(c)] if max(map(len, c)) > VERSO_MAXIMO else c)]
    return texto if len(unidos) == len(parrafos) else PARRAFO.join(unidos)


def detecta_sinopsis_en_renglones(book):
    texto = book.get('sinopsis_completa')
    return 'sinopsis con las frases partidas en renglones' if unir_renglones(texto) != texto else None


def repara_sinopsis_en_renglones(book, ctx=None):
    if not detecta_sinopsis_en_renglones(book):
        return 0
    book['sinopsis_completa'] = unir_renglones(book['sinopsis_completa'])
    return 1


def sinopsis_cortada(texto, fuente_url=''):
    """Motivo si la sinopsis está cortada por la fuente; None si cumple o si no se puede asegurar."""
    if not isinstance(texto, str):
        return None
    texto = texto.rstrip()
    if (texto.endswith(PUNTOS_SUSPENSIVOS) and not texto.endswith('....') and _host(fuente_url) == 'planetadelibros.com'
            and len(texto) <= LONGITUD_ADELANTO_PLANETA):
        return 'adelanto de Planeta cortado con «...»'
    if not texto or not (texto[-1].isalpha() or texto[-1] == ','):
        return None   # acaba en puntuación o cifra (firma, serie, reseña): no hay corte demostrable
    cola, hay_prosa = _cola(texto)
    palabras = PALABRAS.findall(cola)
    if (texto[-1].isalpha() and (hay_prosa and len(palabras) >= 3 or len(palabras) >= 6)
            and not palabras[-1].isupper() and len(palabras) >= 2
            and (palabras[-1][0].islower() or palabras[-2][0].islower())   # «José Luis Ara»: lista de nombres, no corte
            and (palabras[-1][0].islower() or len(palabras[-1]) >= 5)   # «Grit», «Mac»: nombres cortos, se conservan
            and _palabra_truncada(palabras[-1])):
        return 'palabra cortada a mitad'   # «…numerosas entrev»: la última no existe y empieza una que sí
    if texto[-1] not in 'abcdefghijklmnopqrstuvwxyzáéíóúüñç,':
        return None   # acaba en mayúscula (firma, serie, reseña): no hay corte demostrable
    if not hay_prosa or not palabras:
        return None   # párrafo sin ninguna frase terminada: lista, título o firma
    ultima = palabras[-1]
    if not ultima[0].islower():
        return None   # «… El País», «Resumen», «Filología Inglesa»: firma o rótulo, no una frase cortada
    if len(palabras) >= 6 or texto[-1] == ',' or ultima.lower() in VACIAS:
        return 'frase cortada sin puntuación final'
    if len(palabras) >= 3 and len(ultima) <= 4:
        return 'palabra cortada a mitad'
    return None


def sinopsis_sin_final(texto):
    """El último párrafo no termina ninguna frase y acaba en una palabra que no puede cerrarla («…de última hora, la»).
    `sinopsis_cortada` lo deja pasar por si es una lista o una firma, pero ninguna acaba en artículo o preposición: 34
    fichas publicadas el 28/12. «cada una» y «solo puede quedar uno» sí cierran frase."""
    if not isinstance(texto, str) or not texto.strip():
        return None
    palabras = PALABRAS.findall(_cola(texto.rstrip())[0])
    if (len(palabras) >= 6 and texto.rstrip()[-1].isalpha() and palabras[-1] in VACIAS - {'uno', 'unos', 'unas'}
            and palabras[-2].lower() != 'cada'):
        return 'párrafo final sin terminar'
    return None


def detecta_sinopsis_sin_final(book):
    return sinopsis_sin_final(book.get('sinopsis_completa'))


def descarta_completa(book):
    """Fuera la sinopsis completa rechazada, y la breve si está igual de cortada: sola en la ficha seguiría
    viéndose cortada y el libro no volvería a la cola de lectura."""
    texto = book.pop('sinopsis_completa').strip()
    breve = book.get('sinopsis_breve')
    breve = breve.strip() if isinstance(breve, str) else ''
    if (breve and (sinopsis_sin_final(breve) or texto.startswith(breve) and breve[-1].isalnum())
            and book.get('sinopsis_tipo') != 'resumen_propio'):
        for campo in CAMPOS_SINOPSIS:
            book.pop(campo, None)


def repara_sinopsis_sin_final(book, ctx=None):
    """Hasta la última frase completa; sin ninguna, fuera el texto: vuelve a la cola de lectura."""
    if not detecta_sinopsis_sin_final(book):
        return 0
    if arreglada := recortar_a_frase(book['sinopsis_completa']):
        book['sinopsis_completa'] = arreglada
    else:
        descarta_completa(book)
    return 1


def recortar_a_frase(texto):
    """La sinopsis hasta su última frase completa, o '' si queda demasiado corta."""
    texto = texto.rstrip()
    if texto.endswith(PUNTOS_SUSPENSIVOS):
        texto = texto[:-len(PUNTOS_SUSPENSIVOS)].rstrip()
    fines = _frases(texto)
    corte = texto[:fines[-1].end()].rstrip() if fines else ''
    return corte if len(corte) >= MINIMO_TRAS_RECORTAR else ''


CAMPOS_SINOPSIS = ('sinopsis_breve', 'sinopsis_tipo', 'sinopsis_fuente_url')


def solo_breve_cortada(book):
    """Motivo si la única sinopsis de la ficha es la breve y acaba en «…»: la ficha la pinta entera y se ve cortada."""
    if book.get('sinopsis_completa') or book.get('sinopsis_tipo') == 'resumen_propio':
        return None
    breve = book.get('sinopsis_breve')
    if isinstance(breve, str) and breve.rstrip().endswith(('…', PUNTOS_SUSPENSIVOS)):
        return 'solo la sinopsis breve, cortada en «…»'
    return None


def detecta_sinopsis_cortada(book):
    return sinopsis_cortada(book.get('sinopsis_completa'), book.get('sinopsis_fuente_url')) or solo_breve_cortada(book)


def repara_sinopsis_cortada(book, ctx=None):
    """Recorta la sinopsis_completa a la última frase completa o la descarta; si solo queda la breve cortada en «…»,
    la ficha se queda sin sinopsis y vuelve a la cola de lectura. Devuelve 1 si cambia algo."""
    if not detecta_sinopsis_cortada(book):
        return 0
    if sinopsis_cortada(book.get('sinopsis_completa'), book.get('sinopsis_fuente_url')):
        arreglada = recortar_a_frase(book['sinopsis_completa'])
        if arreglada:
            book['sinopsis_completa'] = arreglada
        else:
            descarta_completa(book)
    if solo_breve_cortada(book):
        for campo in CAMPOS_SINOPSIS:
            book.pop(campo, None)
    return 1


# --- datos existentes -----------------------------------------------------------------------------------------------
def aplicar(raiz, escribir=False):
    """Pasa el mismo reparador por cada trozo del catálogo. Devuelve (reparadas, descartadas, motivos, ids);
    descartadas = fichas sin sinopsis completa tras reparar (vuelven a la cola si tampoco les queda la breve)."""
    reparadas = descartadas = 0
    motivos, ids = {}, []
    for ruta in sorted((raiz / 'data/reading-catalogue/libros').glob('*.json')):
        libros = json.loads(ruta.read_text(encoding='utf-8'))
        cambiado = False
        for libro in libros:
            motivo = detecta_sinopsis_cortada(libro)
            if not motivo:
                continue
            repara_sinopsis_cortada(libro)
            motivos[motivo] = motivos.get(motivo, 0) + 1
            ids.append(libro.get('id'))
            descartadas += 'sinopsis_completa' not in libro
            reparadas += 'sinopsis_completa' in libro
            cambiado = True
        if cambiado and escribir:
            ruta.write_text(json.dumps(libros, ensure_ascii=False, sort_keys=True, indent=2) + '\n',
                            encoding='utf-8', newline='\n')
    return reparadas, descartadas, motivos, ids


def generar_vocabulario(raiz):
    """Escribe config/vocabulario-sinopsis.txt con las palabras completas (no finales de texto) de todas las sinopsis."""
    veces = Counter()
    for ruta in (raiz / 'data/reading-catalogue/libros').glob('*.json'):
        for libro in json.loads(ruta.read_text(encoding='utf-8')):
            texto = libro.get('sinopsis_completa')
            if isinstance(texto, str) and texto.strip():
                palabras = [p.lower() for p in PALABRAS.findall(texto.rstrip())]
                veces.update(palabras[:-1] if texto.rstrip()[-1].isalpha() else palabras)
    entran = sorted(p for p, n in veces.items() if n >= MINIMO_VOCABULARIO)
    (raiz / 'config' / 'vocabulario-sinopsis.txt').write_text(SALTO.join(entran) + SALTO, encoding='utf-8', newline=SALTO)
    return len(entran)


if __name__ == '__main__':
    if '--vocabulario' in sys.argv:
        print(generar_vocabulario(Path(__file__).resolve().parents[1]))
        sys.exit(0)
    raiz = Path(__file__).resolve().parents[1]
    reparadas, descartadas, motivos, ids = aplicar(raiz, escribir='--aplicar' in sys.argv)
    print(json.dumps({'recortadas': reparadas, 'descartadas': descartadas, 'motivos': motivos,
                      'aplicado': '--aplicar' in sys.argv}, ensure_ascii=False))
