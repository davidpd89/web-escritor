#!/usr/bin/env python3
"""Clona (--depth 1) los repositorios del almacén de portadas para que la QA de navegador las sirva sin red (03/12).

#1713 hizo que scripts/qa_static_server.py esperara el Retry-After de GitHub Pages en vez de devolver 404. Pero el
evento `load` del navegador espera a las imágenes, y cada `page.goto` tiene 30 s: con Pages respondiendo 429, las
páginas con portadas sin caché agotaban el plazo y la batería «recommendations» caía en todas las PR (03/12, 09:00-).
La clase de fallo es depender en la QA de un servicio con cuota por petición. Un clon de git no pasa por esa cuota:
cada almacén baja de una vez y el servidor lee las portadas de disco. Si un clon falla, solo avisa y el servidor
vuelve a bajar de Pages como antes (con la caché entre runs y el Retry-After), así que nunca empeora.

Uso: qa_portadas_clonar.py DESTINO   (escribe QA_COVERS_DIRS en $GITHUB_ENV si existe; si no, lo imprime)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "ci"))
import proceso  # noqa: E402  (al vencer cae el árbol entero)

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'data/reading-covers-store.json'
PAGES = re.compile(r'https://([A-Za-z0-9-]+)\.github\.io/([A-Za-z0-9._-]+)/?')
PLAZO = int(os.environ.get('QA_COVERS_CLON_PLAZO', '600'))


def repos(manifest: dict) -> list[str]:
    """owner/repo de cada almacén de Pages del manifiesto, en orden y sin repetir."""
    out = []
    for url in [manifest.get('base_url', ''), *manifest.get('almacenes', [])]:
        m = PAGES.fullmatch(url or '')
        if m and f'{m[1]}/{m[2]}' not in out:
            out.append(f'{m[1]}/{m[2]}')
    return out


def clonar(repo: str, destino: Path, *, run=proceso.run) -> Path | None:
    target = destino / repo.replace('/', '__')
    if (target / '.git').is_dir():
        return target
    try:
        r = run(['git', 'clone', '-q', '--depth', '1', '--single-branch', '--no-tags',
                 f'https://github.com/{repo}.git', str(target)], capture_output=True, text=True, timeout=PLAZO, check=False)
    except subprocess.TimeoutExpired:
        print(f'::warning::Clon del almacén {repo} sin terminar en {PLAZO} s; las portadas se bajarán de Pages.')
        return None
    if r.returncode != 0:
        print(f'::warning::No se pudo clonar el almacén {repo} ({r.stderr.strip()[-200:]}); se bajará de Pages.')
        return None
    return target


def destino_seguro(arg: str) -> Path | None:
    """El clon solo se escribe bajo RUNNER_TEMP o el temporal del sistema (SonarCloud S8707: ruta del argumento)."""
    destino = Path(arg).resolve()
    raices = [Path(r).resolve() for r in (os.environ.get('RUNNER_TEMP'), tempfile.gettempdir()) if r]
    return destino if any(destino != r and destino.is_relative_to(r) for r in raices) else None


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    destino = destino_seguro(argv[0])
    if destino is None:
        print(f'::error::El destino del clon debe estar dentro del temporal del runner o del sistema: {argv[0]!r}')
        return 2
    destino.mkdir(parents=True, exist_ok=True)
    lista = repos(json.loads(MANIFEST.read_text(encoding='utf-8')))
    with ThreadPoolExecutor(max_workers=max(1, len(lista))) as pool:
        dirs = [d for d in pool.map(lambda r: clonar(r, destino), lista) if d]
    valor = os.pathsep.join(str(d) for d in dirs)
    print(f'Almacenes clonados: {len(dirs)}/{len(lista)}')
    env = os.environ.get('GITHUB_ENV')
    if env:
        with open(env, 'a', encoding='utf-8') as fh:
            fh.write(f'QA_COVERS_DIRS={valor}\n')
    else:
        print(f'QA_COVERS_DIRS={valor}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
