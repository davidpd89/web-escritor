#!/usr/bin/env python3
"""Ejecuta comprobaciones independientes a la vez y conserva la lista completa de fallos (05/12).

El paso «Validate reading catalogue and fixture interactions» corría 22 scripts en serie (17 min) sobre un servidor
estático de solo lectura; cada script lanza su propio Chromium y escribe en su propia carpeta. Aquí corren en un
grupo de N a la vez: la salida de cada uno va a un fichero y se vuelca entera en un ::group:: al terminar, con su
duración, para que el log siga siendo legible. Todos corren aunque falle uno; al final se listan los fallidos (la
carga recibe la lista completa de una vez) y los más lentos.

    python scripts/ci/pasos_paralelo.py --jobs 3 'cmd 1' 'cmd 2' ...

Los comandos son fijos del workflow y se ejecutan con bash -c, igual que antes.

06/12 (CI-024): cada comando tiene plazo (--plazo, PASO_TIMEOUT_S; 1200 s por defecto: los 22 en serie tardaban
17 min en total). Al vencer cae su árbol entero (scripts/ci/proceso.py), cuenta como fallido con rc 124 y los demás
siguen; antes uno colgado se comía el job entero (55 min) y no se veía qué paso era.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proceso  # noqa: E402

_lock = threading.Lock()
PLAZO_S = 1200


def ejecutar(cmd: str, carpeta: Path, indice: int, plazo: float = PLAZO_S) -> tuple[str, int, float]:
    log = carpeta / f'{indice:02d}.log'
    inicio = time.monotonic()
    with log.open('w', encoding='utf-8') as salida:
        rc, aviso = proceso.ejecutar(['bash', '-c', cmd], plazo, salida=salida)  # skipcq: BAN-B607 - bash del runner
        if rc == proceso.VENCIDO:
            salida.write(f'\n::error::{aviso.splitlines()[0]}: {cmd}\n')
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
    ap.add_argument('--plazo', type=float, default=float(os.environ.get('PASO_TIMEOUT_S') or PLAZO_S),
                    help='segundos por comando; al vencer cae su árbol y cuenta como fallido (rc 124)')
    ap.add_argument('comandos', nargs='+')
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix='pasos-') as tmp, ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futuros = [pool.submit(ejecutar, cmd, Path(tmp), i, args.plazo) for i, cmd in enumerate(args.comandos)]
        resultados = [f.result() for f in futuros]
    fallos = [cmd for cmd, rc, _ in resultados if rc != 0]
    print('Más lentos: ' + '; '.join(f'{d:.0f} s {c}' for c, _, d in sorted(resultados, key=lambda r: -r[2])[:5]))
    if fallos:
        print('\n'.join(f'PASO FALLIDO: {c}' for c in fallos))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
