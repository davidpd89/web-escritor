"""Carga de golpe los módulos de scripts/ que un proceso largo importaría más tarde, dentro de sus funciones.

La carga, los precios y los autores trabajan horas y a mitad traen el main más reciente (`follow_main`), que cambia los
ficheros bajo el proceso. Un `import` dentro de una función leía entonces el módulo nuevo con los demás ya cargados del
viejo: el 25/12/2026 el barrido de precios (run 51669058403) murió al publicar, tras cuatro horas, con «cannot import name
'articulo_delante' from 'reading_titles'». Con todo cargado al arrancar, el proceso entero usa un solo código."""
from __future__ import annotations

import ast
import importlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


def importados(ruta):
    """Módulos de scripts/ que importa el fichero, también dentro de funciones."""
    nombres = set()
    for nodo in ast.walk(ast.parse(Path(ruta).read_text(encoding='utf-8'))):
        if isinstance(nodo, ast.Import):
            nombres |= {a.name.split('.')[0] for a in nodo.names}
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and not nodo.level:
            nombres.add(nodo.module.split('.')[0])
    return {n for n in nombres if (RAIZ / f'{n}.py').is_file()}


def alcanzables(ruta):
    """Los de `importados` y los que importan ellos, hasta el final."""
    vistos, cola = set(), importados(ruta)
    while cola:
        nombre = cola.pop()
        vistos.add(nombre)
        cola |= importados(RAIZ / f'{nombre}.py') - vistos
    return vistos


def cargar(ruta):
    """Importa todos los alcanzables. Uno que no carga solo se avisa: quien lo necesite dará su error de siempre."""
    for nombre in sorted(alcanzables(ruta)):
        try:
            importlib.import_module(nombre)
        except Exception as exc:  # noqa: BLE001
            print(f'::warning::{nombre} no se pudo cargar por adelantado ({type(exc).__name__}: {exc})', flush=True)
