"""Reparto de un bucle «página a página» entre los núcleos de la máquina, con el mismo resultado que en serie.

31/12: construir la web tardaba 18 min en la CI con un solo núcleo de cuatro. Nació en el catálogo (fichas) y lo usan
también la cabecera, el sitemap y el buscador: todos leen las ~65.000 páginas de una en una."""
from __future__ import annotations

import gc
import multiprocessing
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

MINIMO = 2000  # con menos páginas, abrir procesos cuesta más de lo que ahorra
EN_CASA = 60  # las primeras las hace este proceso: llenan las cachés que heredan los demás

_TANDA = None  # (función, tareas) de la tanda en curso; los procesos hijos la heredan con todo lo cargado


def procesos_libres(paginas):
    """Cuántos procesos caben: uno por núcleo libre y, como cada uno puede acabar copiando toda la memoria de este,
    solo los que quepan en la que queda. 1 = en serie (Windows, máquina justa o pocas páginas)."""
    if paginas < MINIMO or not sys.platform.startswith('linux'):
        return 1
    try:
        propia = int(re.search(r'VmRSS:\s+(\d+)', Path('/proc/self/status').read_text()).group(1))
        libre = int(re.search(r'MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text()).group(1))
    except (OSError, AttributeError):
        return 1
    return max(1, min(os.cpu_count() or 1, libre // max(propia, 1)))


def _hace_tarea(numero):
    """Por número: enviada como dato, la tarea llegaría copiada y las cachés comparan por identidad (`una_vez`)."""
    hace, tareas = _TANDA
    return hace(tareas[numero])


def repartir(tareas, hace, procesos=None):
    """`hace(tarea)` de cada tarea, en su orden, repartido entre procesos hijos que heredan lo ya cargado.

    `hace` no puede dejar nada apuntado en tablas globales (se perdería en el hijo): lo que tenga que contar, lo
    devuelve. Si un hijo muere, lo que falte se hace aquí, en serie; por eso repetir una tarea tiene que dar igual."""
    global _TANDA  # skipcq: PYL-W0603 - es la forma de que la hereden los hijos sin copiarla
    tareas = list(tareas)
    procesos = procesos or procesos_libres(len(tareas))
    en_casa = len(tareas) if procesos < 2 else EN_CASA
    for tarea in tareas[:en_casa]:
        yield hace(tarea)
    resto = tareas[en_casa:]
    if not resto:
        return
    hechas, _TANDA = 0, (hace, resto)
    gc.collect()
    gc.freeze()  # el recolector del hijo no toca (ni copia) lo heredado
    try:
        with ProcessPoolExecutor(procesos, mp_context=multiprocessing.get_context('fork')) as grupo:
            for salida in grupo.map(_hace_tarea, range(len(resto)), chunksize=50):
                hechas += 1
                yield salida
    except BrokenProcessPool:
        print(f'::warning title=Reparto cortado::Un proceso murió; {len(resto) - hechas} páginas siguen en serie', file=sys.stderr, flush=True)
        for tarea in resto[hechas:]:
            yield hace(tarea)
    finally:
        _TANDA = None
        gc.unfreeze()
