#!/usr/bin/env python3
"""Auditoría semanal de las portadas del almacén sin pedirlas una a una (broken-links.yml, t16 24/12).

La auditoría completa de enlaces pedía a lychee cada portada del almacén: ~64.700 URL del mismo host
(davidpd89.github.io), de una en una por `--host-concurrency 1` y 750 ms entre peticiones. Son más de 13 h:
el programado se cancelaba a los 120 min sin informe en 5 de las 6 últimas semanas, y no revisaba nada.

Ahora lychee excluye el almacén también en la auditoría completa y este script comprueba lo mismo de otra forma:
1. Cada portada del manifiesto está en el repositorio de su almacén: un clon sin blobs (`--filter=blob:none
   --depth 1`) da la lista entera de ficheros en segundos y sin gastar cupo de la API.
2. Pages sirve esos ficheros con los bytes registrados: una muestra por almacén (rota cada día) se descarga y se
   compara con su sha256, como `almacen_portadas.verificar`.
Las portadas que no están en el manifiesto siguen siendo ficheros locales y lychee las comprueba en disco.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import almacen_portadas  # noqa: E402
import reading_cover_store as store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MUESTRA = 24  # por almacén: con 16 hilos son segundos; prueba que Pages publica lo que dice el repositorio
PAGES = re.compile(r'https://([A-Za-z0-9-]+)\.github\.io/([A-Za-z0-9._-]+)')


def repo_de(url: str) -> str:
    """`https://<dueño>.github.io/<repo>` -> `<dueño>/<repo>` (los almacenes son repos de Pages de proyecto)."""
    m = PAGES.fullmatch(url.rstrip('/'))
    if not m:
        raise ValueError(f'almacén sin forma de Pages de proyecto: {url!r}')
    return f'{m[1]}/{m[2]}'


def ficheros_git(repo: str, run=subprocess.run) -> set[str]:
    """Nombres de la raíz del repositorio del almacén (las portadas viven ahí), sin descargar ninguna imagen."""
    with tempfile.TemporaryDirectory() as tmp:
        destino = str(Path(tmp) / 'almacen')
        run(['git', 'clone', '--quiet', '--filter=blob:none', '--no-checkout', '--depth', '1',
             f'https://github.com/{repo}.git', destino], check=True, timeout=600)
        salida = run(['git', '-C', destino, 'ls-tree', '-z', '--name-only', 'HEAD'], check=True, capture_output=True,
                     timeout=300).stdout
    texto = salida.decode('utf-8') if isinstance(salida, bytes) else salida
    return {n for n in texto.split('\0') if n}


def muestra(nombres: list[str], n: int = MUESTRA, semilla: str = '') -> list[str]:
    """Muestra estable dentro del día y distinta cada día: en unas semanas pasa por todo el almacén."""
    clave = lambda nombre: hashlib.sha256((semilla + nombre).encode()).hexdigest()  # noqa: E731
    return sorted(nombres, key=clave)[:n]


def auditar(root: Path = ROOT, *, listar=ficheros_git, probe=almacen_portadas._responde, semilla: str | None = None,
            n: int = MUESTRA) -> list[str]:
    """Problemas encontrados (vacío si todo está bien)."""
    data = store.load(root)
    semilla = date.today().isoformat() if semilla is None else semilla
    por_almacen: dict[str, list[str]] = {}
    for nombre in data['archivos']:
        por_almacen.setdefault(store.url_of(data, nombre).rstrip('/'), []).append(nombre)
    problemas = []
    for url, nombres in sorted(por_almacen.items()):
        presentes = listar(repo_de(url))
        faltan = sorted(set(nombres) - presentes)
        print(f'{url}: {len(nombres)} portadas en el manifiesto, {len(presentes)} ficheros en el repositorio, '
              f'{len(faltan)} ausentes', flush=True)
        problemas += [f'{url}/{nombre}: no está en el repositorio del almacén' for nombre in faltan]
        elegidas = muestra([x for x in nombres if x not in set(faltan)], n, semilla)
        with ThreadPoolExecutor(16) as pool:
            servidas = list(pool.map(lambda x: probe(f'{url}/{x}', data['sha256'][x]), elegidas))
        problemas += [f'{url}/{x}: Pages no la sirve con los bytes registrados' for x, ok in zip(elegidas, servidas) if not ok]
        print(f'{url}: muestra de {len(elegidas)} servida por Pages: {sum(servidas)} correctas', flush=True)
    return problemas


def main(argv=None) -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    problemas = auditar()
    for p in problemas[:50]:
        print(f'FAIL {p}', flush=True)
    if len(problemas) > 50:
        print(f'... y {len(problemas) - 50} más', flush=True)
    print('PASS almacén de portadas' if not problemas else f'FAIL almacén de portadas: {len(problemas)} problemas')
    return 1 if problemas else 0


if __name__ == '__main__':
    sys.exit(main())
