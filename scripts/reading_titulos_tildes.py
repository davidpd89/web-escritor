"""Títulos que la tienda guarda sin tildes («Guia», «jubilacion», «Mexico») y su propia sinopsis escribe bien.

Medido el 28/12/2026 en las 41.292 fichas: unas 600 palabras de título sin su tilde. No hay diccionario que mantener:
la prueba está en los datos. Una palabra del título recibe la tilde solo si se cumple todo:
- la sinopsis de esa misma ficha la escribe con tilde, de una única forma, y nunca sin ella;
- en las sinopsis del catálogo la forma con tilde sale en MIN_FICHAS fichas o más, y la forma sin tilde en, como mucho,
  un MAX_SIN_TILDE de esas: «como/cómo», «esta/está», «dragon/dragón» o «paris/parís» son dos palabras válidas (o un
  nombre extranjero) y no se tocan;
- el título no la lleva ya con tilde (las ediciones bilingües repiten el nombre: «Asterix in Britain. Astérix en…»);
- su tramo del título no está en otro idioma («Parenting with a Global Vision», «A Força Aerea Portuguesa»).
Un título con una tilde confirmada así es español mal acentuado: en él se completan también las palabras que el catálogo
escribe con tilde casi siempre (INEQUIVOCA), aunque su sinopsis no las use («Psicologia y psicoanalisis»).
Sin esa confirmación, las INEQUIVOCAS se corrigen solo donde el propio título demuestra que es español (30/12/2026):
su tramo lleva «los», «las», «y» o una palabra en «-ción». «La filosofia» sola es catalán o italiano correcto.
Solo el acento agudo: la eñe y la diéresis distinguen palabras. Se conserva la mayúscula o minúscula de cada letra.
"""
from __future__ import annotations

import functools
import re
import unicodedata
from collections import Counter

AGUDO = chr(0x301)
MIN_LETRAS, MIN_FICHAS, MAX_SIN_TILDE = 4, 5, 0.04
INEQUIVOCA = (50, 0.01)  # fichas con tilde como mínimo y proporción sin ella como máximo
PALABRA = re.compile(r'[^\W\d_]+')
TRAMO = re.compile(r'[^:/()\[\].]+')
# Palabras de enlace que no existen en español: delatan el idioma del tramo. «les» y «os» no valen: son pronombres
# («en que se les da…»).
EXTRANJERAS = frozenset('the of and for with from your my an at on by to in du et aux avec pour der und von il '
                        'em um uma ao'.split())
# Lo que delata que el nombre de una colección está en español (en él no hay sinopsis que lo confirme).
ESPANOLAS = frozenset('el la los las del que un una y mis sus tus para por'.split())

# Delatan español seguro: en catalán, italiano o portugués, «filosofia» o «poesia» van sin tilde y están bien.
SOLO_ESPANOLAS = frozenset('los las y'.split())


@functools.lru_cache(maxsize=200_000)
def sin_agudo(palabra):
    """La palabra sin acentos agudos; eñes y diéresis se quedan."""
    return unicodedata.normalize('NFC', ''.join(c for c in unicodedata.normalize('NFD', palabra) if c != AGUDO))


def _palabras(texto):
    return {p.lower() for p in PALABRA.findall(unicodedata.normalize('NFC', texto if isinstance(texto, str) else ''))}


def _con_su_caja(original, nueva):
    return ''.join(n.upper() if o.isupper() else n for o, n in zip(original, nueva))


def _extranjero(tramo):
    return bool(_palabras(tramo) & EXTRANJERAS) or any(c in 'ãõç' for c in tramo.lower())


def _candidatas(libro):
    """{palabra del título sin tilde: la única forma con tilde que usa su sinopsis}."""
    titulo = _palabras(libro.get('titulo'))
    sueltas = {p for p in titulo if len(p) >= MIN_LETRAS and sin_agudo(p) == p}
    if not sueltas:
        return {}
    sinopsis = _palabras(libro.get('sinopsis_completa'))
    formas = {}
    for palabra in sinopsis:
        llana = sin_agudo(palabra)
        if llana != palabra and llana in sueltas:
            formas.setdefault(llana, []).append(palabra)
    return {llana: con[0] for llana, con in formas.items()
            if len(con) == 1 and llana not in sinopsis and con[0] not in titulo}


def _corrige(titulo, seguras):
    def palabra(m):
        con = seguras.get(m[0].lower())
        return _con_su_caja(m[0], con) if con else m[0]

    def tramo(m):
        return m[0] if _extranjero(m[0]) else PALABRA.sub(palabra, m[0])

    return TRAMO.sub(tramo, unicodedata.normalize('NFC', titulo))


def _llanas(titulo):
    return {p for p in _palabras(titulo) if len(p) >= MIN_LETRAS and sin_agudo(p) == p}


def _espanol(tramo):
    palabras = _palabras(tramo)
    return not _extranjero(tramo) and (palabras & SOLO_ESPANOLAS or any(sin_agudo(p).endswith('cion') for p in palabras))


def _demostradas(titulo):
    """Palabras sin tilde de un título que él mismo demuestra que está en español."""
    if not isinstance(titulo, str):
        return set()
    return {p for m in TRAMO.finditer(unicodedata.normalize('NFC', titulo)) if _espanol(m[0]) for p in _llanas(m[0])}


def titulos_sin_tilde(libros):
    """{posición en `libros`: título corregido}: el detector de la regla de lote `titulo_sin_tilde`."""
    pendientes = {i: c for i, libro in enumerate(libros) if (c := _candidatas(libro))}
    demostradas = {i: d for i, libro in enumerate(libros) if (d := _demostradas(libro.get('titulo')))}
    if not pendientes and not demostradas:
        return {}
    llanas = {p for i in pendientes for p in _llanas(libros[i]['titulo'])}.union(*demostradas.values())
    fichas, formas = Counter(), {}
    for libro in libros:
        for palabra in _palabras(libro.get('sinopsis_completa')):
            if (llana := sin_agudo(palabra)) in llanas:
                fichas[palabra] += 1
                if llana != palabra:
                    formas.setdefault(llana, set()).add(palabra)

    def segura(llana, con, minimo, maximo):
        return fichas[con] >= minimo and fichas[llana] <= fichas[con] * maximo

    # Una palabra con dos formas acentuadas (raro) nunca es inequívoca.
    inequivocas = {llana: con for llana, varias in formas.items()
                   if len(varias) == 1 and segura(llana, con := next(iter(varias)), *INEQUIVOCA)}
    cambios = {}
    for i, candidatas in pendientes.items():
        titulo = libros[i]['titulo']
        confirmadas = {a: b for a, b in candidatas.items() if segura(a, b, MIN_FICHAS, MAX_SIN_TILDE)}
        # Se compara en NFC: que el título venga con los acentos sueltos no confirma ninguna tilde.
        if confirmadas and _corrige(titulo, confirmadas) != unicodedata.normalize('NFC', titulo):
            # La palabra que el título ya escribe con tilde en otro tramo tampoco se completa (edición bilingüe).
            # Ni la que su propia sinopsis escribe sin ella: ahí es otra palabra («lo que publico»).
            puestas = _palabras(titulo)
            llanas_propias = _palabras(libros[i].get('sinopsis_completa'))
            completas = {a: b for a, b in inequivocas.items() if b not in puestas and a not in llanas_propias}
            cambios[i] = _corrige(titulo, completas | confirmadas)
    for i, palabras in demostradas.items():
        titulo = cambios.get(i, libros[i]['titulo'])
        vetadas = _palabras(libros[i].get('sinopsis_completa'))
        propias = {a: b for a in palabras - vetadas if (b := inequivocas.get(a)) and b not in _palabras(titulo)}
        if propias and (nuevo := _corrige(titulo, propias)) != unicodedata.normalize('NFC', titulo):
            cambios[i] = nuevo
    return cambios


def repara_titulos_sin_tilde(libros):
    """Pone la tilde en su sitio. Devuelve los libros cambiados."""
    cambios = titulos_sin_tilde(libros)
    for i, titulo in cambios.items():
        libro, viejo = libros[i], libros[i]['titulo']
        breve = libro.get('descripcion_breve')
        if isinstance(breve, str) and breve.startswith(viejo):  # la descripción empieza por el título
            libro['descripcion_breve'] = titulo + breve[len(viejo):]
        libro['titulo'] = titulo
    return len(cambios)


def _saga(libro):
    saga = libro.get('saga_amazon')
    nombre = saga.get('nombre') if isinstance(saga, dict) else None
    return nombre if isinstance(nombre, str) else ''


def repara_sagas_sin_tilde(libros):
    """«BIBLIOTECA CLASICA DE SIGLO VEINTIUNO» -> «BIBLIOTECA CLÁSICA…». Devuelve los libros cambiados.

    La frase de la ficha copia el nombre de la colección tal como lo escribe la tienda, a menudo en mayúsculas sin
    acentos. Solo las palabras INEQUIVOCAS y solo si el nombre va todo en mayúsculas o lleva una palabra de enlace
    española: «Dragon Ball Heroes» y «Vision Collection» se quedan como están."""
    nombres = {n for b in libros if (n := _saga(b)) and (n.isupper() or _palabras(n) & ESPANOLAS)}
    llanas = {p for n in nombres for p in _palabras(n) if len(p) >= MIN_LETRAS and sin_agudo(p) == p}
    if not llanas:
        return 0
    fichas, formas = Counter(), {}
    for libro in libros:
        for palabra in _palabras(libro.get('sinopsis_completa')):
            if (llana := sin_agudo(palabra)) in llanas:
                fichas[palabra] += 1
                if llana != palabra:
                    formas.setdefault(llana, set()).add(palabra)
    minimo, maximo = INEQUIVOCA
    seguras = {llana: con for llana, varias in formas.items() if len(varias) == 1
               and fichas[con := next(iter(varias))] >= minimo and fichas[llana] <= fichas[con] * maximo}
    cambios = 0
    for libro in libros:
        if (nombre := _saga(libro)) in nombres and (nuevo := _corrige(nombre, seguras)) != unicodedata.normalize('NFC', nombre):
            libro['saga_amazon'] = {**libro['saga_amazon'], 'nombre': nuevo}
            cambios += 1
    return cambios
