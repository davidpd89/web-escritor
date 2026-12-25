#!/usr/bin/env python3
"""Vocabulario para corregir títulos: qué palabras llevan tilde o mayúscula, según las propias sinopsis del catálogo.

Amazon y los distribuidores entregan títulos sin tildes («Psicologia», «Coleccion») o con los nombres propios en
minúscula («Una promesa a okinawa»). Las sinopsis, escritas por las editoriales, sí lo llevan bien: si en decenas de
libros una palabra aparece siempre de una forma, esa es la buena.

`python scripts/vocabulario_titulos.py` regenera config/vocabulario-titulos.json (a mano, cuando interese ampliarlo);
el normalizador de la carga solo lee ese fichero, así que su resultado no cambia de un día a otro."""
from __future__ import annotations

import functools
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FICHERO = ROOT / 'config' / 'vocabulario-titulos.json'
PALABRA = re.compile(r'[^\W\d_]+')
MITAD_DE_FRASE = re.compile(r'[a-záéíóúñü,] ')
MINIMO_LIBROS = 8
# Sin tilde también existen (verbo, apellido, otro idioma): no se puede saber cuál es sin leer la frase.
AMBIGUAS = frozenset("""practica practicas practico critica criticas critico publica publicas publico titulo titulos
numero numeros termino terminos animo limite limites fabrica fabricas transito deposito arbitro calculo circulo celebre
continuo continua domestico intimo intima interprete interpretes liquido liquida marques frances milan latin vision union
samurai manga genesis sabana ingles valido valida medio esta este esto aquel solo sean tomas lucas marin martin cortes
rotulo equivoco intercambio musico maquina estimulo indico integro integra simultaneo prospero vinculo vinculos dialogo
dialogos crepes records requiem album comic comics emile nicolas adrian ivan ruben""".split())
# Acento en la última sílaba acabada en vocal, «-s» o «-n» (menos «-ón» e «-ín», que nunca son verbo): casi siempre hay otra forma verbal («llevo/llevó»,
# «veras/verás», «pagaran/pagarán»). Solo pasan las que no la tienen.
AGUDA_VERBAL = re.compile('(?:[áéíóú]|[áé]s|[áé]n)$')
AGUDAS_SUELTAS = frozenset("""ademas demas detras atras jamas quizas alla alli aqui tambien segun sofa cafe bebe bebes cartone
capitan catalan aleman huracan volcan refran interes estres despues traves almacen jerusalen""".split())
COMUNES = frozenset(('iris',))  # «arco iris»: nombre propio en las sinopsis, común en los títulos
INGLES = re.compile(r"\b(?:the|and|of|for|from|with|in|to|a (?:guide|story|novel))\b", re.I)


def plegar(palabra):
    """Minúsculas y sin tildes (la eñe se queda)."""
    return ''.join(c for c in unicodedata.normalize('NFKD', palabra.lower()) if not unicodedata.combining(c) or c == '\u0303')


def contar(libros):
    """{palabra plegada: Counter(forma escrita -> nº de libros)} en mitad de frase, donde la mayúscula significa algo."""
    formas = defaultdict(Counter)
    for libro in libros:
        texto = libro.get('sinopsis_completa') or ''
        if libro.get('idioma') != 'es' or not texto:
            continue
        vistas = {m[0] for m in PALABRA.finditer(texto)
                  if MITAD_DE_FRASE.fullmatch(texto[max(0, m.start() - 2):m.start()]) and not (len(m[0]) > 1 and m[0].isupper())}
        for forma in vistas:
            formas[plegar(forma)][forma] += 1
    return formas


def _segura(plegada, forma):
    if plegada in AMBIGUAS:
        return False
    return not AGUDA_VERBAL.search(forma) or plegada in AGUDAS_SUELTAS


def generar(libros):
    tildes, propios = {}, {}
    for plegada, formas in sorted(contar(libros).items()):
        total = sum(formas.values())
        if total < MINIMO_LIBROS or len(plegada) < 4:
            continue
        minusculas = Counter()
        for forma, n in formas.items():
            minusculas[forma.lower()] += n
        forma, n = minusculas.most_common(1)[0]
        if forma != plegada and re.fullmatch('[a-záéíóúñü]+', forma) and n >= .95 * total and _segura(plegada, forma):
            tildes[plegada] = forma
        if sum(n for f, n in formas.items() if f[0].isupper()) >= .97 * total and plegada not in COMUNES:
            propios[plegada] = formas.most_common(1)[0][0]
    return {'tildes': tildes, 'propios': propios}


@functools.lru_cache(maxsize=1)
def vocabulario():
    return json.loads(FICHERO.read_text(encoding='utf-8'))


def titulo_con_vocabulario(titulo):
    """El título con tildes y mayúsculas de nombre propio. No toca la primera palabra más que para la tilde, ni lo que
    va en inglés (tras « / » o con palabras inglesas), ni lo que ya lleva tilde o mayúscula. Idempotente."""
    datos = vocabulario()

    def cambiar(m):
        palabra, plegada = m[0], plegar(m[0])
        if palabra.lower() == plegada and plegada in datos['tildes']:
            forma = datos['tildes'][plegada]
            palabra = forma.upper() if palabra.isupper() else forma.capitalize() if palabra[0].isupper() else forma
        if m.start() and palabra.islower() and plegada in datos['propios']:
            palabra = palabra[0].upper() + palabra[1:]
        return palabra

    partes = re.split(r'(\s/\s)', titulo)
    return ''.join(p if i % 2 or INGLES.search(p) else PALABRA.sub(cambiar, p) if i == 0 else p for i, p in enumerate(partes))


def main():
    libros = []
    for fichero in sorted((ROOT / 'data' / 'reading-catalogue' / 'libros').glob('*.json')):
        datos = json.loads(fichero.read_text(encoding='utf-8'))
        libros += datos if isinstance(datos, list) else datos.get('libros') or list(datos.values())
    datos = generar(libros)
    FICHERO.write_text(json.dumps(datos, ensure_ascii=False, indent=0, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    print(f"{len(datos['tildes'])} palabras con tilde y {len(datos['propios'])} nombres propios en {FICHERO.relative_to(ROOT)}")


if __name__ == '__main__':
    main()
