#!/usr/bin/env python3
"""Ejecuta comprobaciones independientes a la vez y conserva la lista completa de fallos (05/12).

El paso «Validate reading catalogue and fixture interactions» corría 22 scripts en serie (17 min) sobre un servidor
estático de solo lectura; cada script lanza su propio Chromium y escribe en su propia carpeta. Aquí corren en un
grupo de N a la vez: la salida de cada uno va a un fichero y se vuelca entera en un ::group:: al terminar, con su
duración, para que el log siga siendo legible. Todos corren aunque falle uno; al final se listan los fallidos (la
carga recibe la lista completa de una vez) y los más lentos.

    python scripts/ci/pasos_paralelo.py --jobs 3 'cmd 1' 'cmd 2' ...

Los comandos son fijos del workflow y se ejecutan con bash -c, igual que antes.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_lock = threading.Lock()


def ejecutar(cmd: str, carpeta: Path, indice: int) -> tuple[str, int, float]:
    log = carpeta / f'{indice:02d}.log'
    inicio = time.monotonic()
    with log.open('wb') as salida:
        rc = subprocess.run(['bash', '-c', cmd], stdout=salida, stderr=subprocess.STDOUT, check=False).returncode  # noqa: S603  # nosec B603  # skipcq: BAN-B607 - bash del runner, comandos fijos del workflow
    dur = time.monotonic() - inicio
    texto = log.read_text(encoding='utf-8', errors='replace')
    with _lock:  # un grupo entero cada vez: los logs no se mezclan
        print(f'::group::{cmd} ({dur:.0f} s{"" if rc == 0 else f", rc={rc}"})', flush=True)
        sys.stdout.write(texto if texto.endswith('\n') or not texto else texto + '\n')
        print('::endgroup::', flush=True)
        if rc != 0:
            print(f'::error::Paso fallido: {cmd}', flush=True)
    return cmd, rc, dur


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--jobs', type=int, default=int(os.environ.get('PASOS_JOBS') or 3),
                    help='comandos a la vez (1 = en serie)')
    ap.add_argument('comandos', nargs='+')
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix='pasos-') as tmp, ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futuros = [pool.submit(ejecutar, cmd, Path(tmp), i) for i, cmd in enumerate(args.comandos)]
        resultados = [f.result() for f in futuros]
    fallos = [cmd for cmd, rc, _ in resultados if rc != 0]
    print('Más lentos: ' + '; '.join(f'{d:.0f} s {c}' for c, _, d in sorted(resultados, key=lambda r: -r[2])[:5]))
    if fallos:
        print('\n'.join(f'PASO FALLIDO: {c}' for c in fallos))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
