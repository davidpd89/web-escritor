"""Revisar cada página del árbol publicado repartiéndolas entre los núcleos, con el resultado en el mismo orden.

30/12: trocear 65.000 páginas de una en una eran 1.134 s (check-dom-integrity) y 1.454 s
(check-interaction-a11y-contracts), y toda la puerta esperaba a esas dos con el resto de la máquina parada.
"""
from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor

MINIMO = 2000   # con menos páginas, arrancar procesos cuesta más que revisarlas


def revisar(funcion, paginas: list) -> list:
    """[funcion(p) for p in paginas]. `funcion` tiene que ser de primer nivel del guion que se ejecuta.

    Si el guion se importa (los tests lo cargan por ruta, con un nombre que otro proceso no puede importar), en serie."""
    nucleos = os.cpu_count() or 1
    if len(paginas) < MINIMO or nucleos < 2 or funcion.__module__ != "__main__":
        return [funcion(p) for p in paginas]
    with ProcessPoolExecutor(max_workers=nucleos) as procesos:
        return list(procesos.map(funcion, paginas, chunksize=64))
