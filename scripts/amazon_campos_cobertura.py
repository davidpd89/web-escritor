#!/usr/bin/env python3
"""Cobertura real de los campos de Amazon que guardamos (docs/amazon-campos.md, bloque «Cobertura medida»).

Cuenta, campo a campo, cuántos registros lo traen en lo que de verdad se guardó: la auditoría de fichas del Edge
lector (`.local/reading-amazon-audit/audit.json`) y el barredor de listados (`.local/amazon-listados/
amazon-listados.json`). No mira el código ni lo que «debería» salir: si un campo no está en los datos, sale 0.

También cuenta lo guardado que está mal (sinopsis que es el carrusel de detalles, valoraciones fuera de rango),
para que el documento no diga «capturado» de algo que se capturó roto.

    python scripts/amazon_campos_cobertura.py                # imprime la tabla
    python scripts/amazon_campos_cobertura.py --doc          # la escribe en docs/amazon-campos.md
    python scripts/amazon_campos_cobertura.py --raiz C:/GIT/wt-amazon-edge-lector --doc
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / 'docs/amazon-campos.md'
INICIO, FIN = '<!-- cobertura:inicio -->', '<!-- cobertura:fin -->'
# Restos de la ficha que no son descripción: si aparecen en una sinopsis, se leyó el bloque equivocado.
SINOPSIS_ROTA = re.compile(r'Informar de un problema|Diapositiva (?:anterior|siguiente)|<div|Ver todos los detalles')


def leer(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def filas(datos):
    """Registros de un JSON {clave: registro} o {'libros': {...}}."""
    if not isinstance(datos, dict):
        return []
    datos = datos.get('libros', datos)
    return [v for v in (datos.values() if isinstance(datos, dict) else datos) if isinstance(v, dict)]


def campos(registros, anidados=('ficha', 'valoracion')):
    """Counter de campo -> registros que lo traen con valor; los anidados como «ficha.paginas»."""
    cuenta = Counter()
    for r in registros:
        for k, v in r.items():
            if v in (None, '', [], {}):
                continue
            cuenta[k] += 1
            if k in anidados and isinstance(v, dict):
                cuenta.update(f'{k}.{s}' for s, w in v.items() if w not in (None, '', [], {}))
    return cuenta


def rotos(registros):
    """Lo guardado que está mal, por tipo."""
    malos = Counter()
    for r in registros:
        if SINOPSIS_ROTA.search(r.get('sinopsis_amazon') or ''):
            malos['sinopsis_amazon: carrusel de detalles en vez de descripción'] += 1
        valoracion = r.get('valoracion')
        # La ficha guarda {'puntuacion': 4.7, ...}; el barredor de listados, el texto tal cual («4,7»).
        nota = valoracion.get('puntuacion') if isinstance(valoracion, dict) else valoracion
        if isinstance(nota, str):
            try:
                nota = float(nota.replace(',', '.'))
            except ValueError:
                nota = 0
        if nota is not None and not 1 <= nota <= 5:
            malos['valoracion: nota fuera de 1-5'] += 1
        if r.get('estado') == 'ok' and r.get('sinopsis_amazon') is not None and r.get('sinopsis_v') is None:
            malos['sinopsis_amazon: leída con el extractor v1 (se relee)'] += 1
    return malos


def tabla(nombre, registros):
    if not registros:
        return f'**{nombre}**: sin datos guardados todavía.\n'
    n = len(registros)
    lineas = [f'**{nombre}**: {n} registros.', '', '| campo | registros | % |', '|---|---:|---:|']
    for campo, c in sorted(campos(registros).items(), key=lambda x: (-x[1], x[0])):
        lineas.append(f'| `{campo}` | {c} | {round(100 * c / n)} |')
    malos = rotos(registros)
    if malos:
        lineas += ['', 'Guardado pero roto:', '']
        lineas += [f'- {k}: {v}' for k, v in sorted(malos.items())]
    return '\n'.join(lineas) + '\n'


# Los checkouts (este, sus worktrees y el del Edge lector) cuelgan de la carpeta GIT; fuera de ella no se lee nada.
CHECKOUTS = next((p for p in ROOT.resolve().parents if p.name.lower() == 'git'), ROOT.resolve().parent)


def acotar(raiz):
    raiz = Path(raiz).resolve()
    if not raiz.is_relative_to(CHECKOUTS):
        raise SystemExit(f'--raiz debe estar dentro de {CHECKOUTS}')
    return raiz


def informe(raiz):
    raiz = Path(raiz)
    fichas = filas(leer(raiz / '.local/reading-amazon-audit/audit.json'))
    listados = filas(leer(raiz / '.local/amazon-listados/amazon-listados.json'))
    return (f'Medido el {date.today().isoformat()} con `python scripts/amazon_campos_cobertura.py --doc` '
            f'sobre `{raiz.name}`.\n\n' + tabla('Fichas /dp/ (auditoría)', fichas) + '\n'
            + tabla('Listados /s (barredor)', listados))


def escribir_doc(texto, doc=DOC):
    actual = doc.read_text(encoding='utf-8')
    if INICIO not in actual or FIN not in actual:
        raise SystemExit(f'{doc}: faltan las marcas {INICIO} / {FIN}')
    antes, resto = actual.split(INICIO, 1)
    despues = resto.split(FIN, 1)[1]
    doc.write_bytes((antes + INICIO + '\n' + texto + FIN + despues).encode('utf-8'))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--raiz', default=str(ROOT), help='checkout con .local/ (el del Edge lector)')
    p.add_argument('--doc', action='store_true', help='escribir el bloque en docs/amazon-campos.md')
    a = p.parse_args(argv)
    texto = informe(acotar(a.raiz))
    if a.doc:
        escribir_doc(texto)
    print(texto)


if __name__ == '__main__':
    main()
