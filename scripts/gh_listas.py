#!/usr/bin/env python3
"""Listas de GitHub que no se cortan en silencio (Fable R4-12, F9).

`gh run|pr|issue list` devuelve como mucho `--limit` elementos (30 o 20 si no se pone) y la API REST, `per_page`;
ninguno avisa de que quedan más. Una lista cortada parecía completa: una PR de la carga que no se veía, una
ejecución en curso que no contaba. Toda lista pasa por aquí y dice qué quiere:

  lista(gh, *args, tope)        todas; si llegan `tope`, `Truncada` (mejor fallar que decidir con media lista);
  ultimas(gh, *args, n)         las n más recientes a propósito (gh ordena de nueva a antigua): una ventana;
  rest_todas(api, ruta, clave)  REST página a página hasta una página corta, sin repetidos por id (la lista
                                cambia entre páginas: un elemento nuevo empuja otro a la página siguiente);
  rest_ultimas(api, ruta, clave, n)  REST, la primera página de n a propósito;
  medir_api(ruta)               `gh api` para medidas: deja de pedir cuando solo queda la reserva del cupo.

tests/test_gh_listas.py exige que ningún script use `--limit` o `per_page` fuera de este módulo.
"""
from __future__ import annotations

import json
import re
import subprocess
import threading

TOPE = 200
POR_PAGINA = 100
MAX_PAGINAS = 50
# Parte del cupo por hora que una medida deja a los demás. Es una proporción porque el límite cambia: 5.000 con la
# cuenta (que comparten todos los procesos del PC) y 1.000 con el GITHUB_TOKEN de un workflow.
RESERVA = 0.4
_cupo_bajo = threading.Event()


class Truncada(RuntimeError):
    """La lista llegó al tope: puede haber más elementos que no se ven."""


class CupoBajo(RuntimeError):
    """Solo queda la reserva del cupo de la API: la medida no pide más."""


def medir_api(ruta: str):
    """JSON de `gh api <ruta>` para medidas que hacen una llamada por run o por PR.

    El 24/12 una medida de 3 días agotó las 5.000 llamadas y la carga del catálogo no se pudo lanzar en casi una hora.
    El cupo se lee de la cabecera de cada respuesta: `gh api rate_limit` decía 4.900 libres con todo ya rechazado."""
    if _cupo_bajo.is_set():
        raise CupoBajo(f'gh api {ruta}: no se pide, queda menos del {RESERVA:.0%} del cupo')
    r = subprocess.run(['gh', 'api', '-i', ruta], capture_output=True, text=True, encoding='utf-8')
    cabecera, _, cuerpo = (r.stdout or '').replace('\r\n', '\n').partition('\n\n')
    cupo = {k: int(v) for k, v in re.findall(r'^x-ratelimit-(limit|remaining): *(\d+)', cabecera.lower(), re.M)}
    if len(cupo) == 2 and cupo['remaining'] < cupo['limit'] * RESERVA:
        _cupo_bajo.set()
    if r.returncode:
        raise RuntimeError(f'gh api {ruta}: {(r.stderr or "").strip()[:300]}')
    return json.loads(cuerpo or 'null')


def _json(salida):
    return json.loads(salida or '[]') if isinstance(salida, (str, bytes)) else (salida or [])


def lista(gh, *args, tope: int = TOPE) -> list:
    """`gh <args> --limit tope` completa. `gh(*args)` devuelve el stdout (o el JSON ya leído)."""
    items = _json(gh(*args, '--limit', str(tope)))
    if len(items) >= tope:
        raise Truncada(f'gh {" ".join(args[:2])} llegó al tope de {tope}: la lista puede estar incompleta')
    return items


def ultimas(gh, *args, n: int) -> list:
    """Las `n` más recientes, a propósito: una ventana, no la lista entera."""
    return _json(gh(*args, '--limit', str(n)))


def _con(ruta: str, **params) -> str:
    return ruta + ('&' if '?' in ruta else '?') + '&'.join(f'{k}={v}' for k, v in params.items())


def rest_todas(api, ruta: str, clave: str | None = None, por_pagina: int = POR_PAGINA,
               max_paginas: int = MAX_PAGINAS) -> list:
    """Todas las páginas de un listado REST. `api(ruta)` devuelve el JSON; `clave` es la lista dentro del objeto
    (`workflow_runs`, `jobs`, `artifacts`) o None si la respuesta ya es una lista."""
    todo, vistos = [], set()
    for pagina in range(1, max_paginas + 1):
        datos = api(_con(ruta, per_page=por_pagina, page=pagina))
        items = datos[clave] if clave else datos
        for item in items:
            ident = item.get('id') if isinstance(item, dict) else None
            if ident is not None:
                if ident in vistos:
                    continue
                vistos.add(ident)
            todo.append(item)
        if len(items) < por_pagina:
            return todo
    raise Truncada(f'{ruta}: más de {max_paginas} páginas')


def rest_ultimas(api, ruta: str, clave: str | None, n: int) -> list:
    """Los `n` primeros (los más recientes en los listados de Actions), a propósito."""
    datos = api(_con(ruta, per_page=n))
    return datos[clave] if clave else datos
