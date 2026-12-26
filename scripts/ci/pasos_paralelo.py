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

26/12: con --parte K/N corre solo su parte de la lista, para repartirla en N jobs de una matriz. Los comandos se
dan del más lento al más rápido y se reparten en serpiente (1..N, N..1, 1..N…): cada parte recibe uno de los lentos
de cada vuelta y las N quedan parejas. Todas las partes juntas son exactamente la lista entera, sin repetir ni
perder ninguno (tests/test_pasos_paralelo.py). Medido: el paso tardaba 1.829 s el 25/12 y 2.376 s el 26/12 en un
solo job (runs 51761305140 y 51920769544); con 3 jobs, unos 13 min cada uno con los tiempos del 26/12.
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


def parte(comandos: list[str], k: int, n: int) -> list[str]:
    """Los comandos de la parte k (1..n) en serpiente, en el mismo orden relativo (del más lento al más rápido)."""
    if not 1 <= k <= n:
        raise ValueError(f'parte {k}/{n} fuera de rango')
    return [cmd for i, cmd in enumerate(comandos) if (i % (2 * n) if i % (2 * n) < n else 2 * n - 1 - i % (2 * n)) == k - 1]


def _parte(texto: str) -> tuple[int, int]:
    k, _, n = texto.partition('/')
    try:
        valor = int(k), int(n)
    except ValueError:
        raise argparse.ArgumentTypeError(f'--parte espera K/N, no {texto!r}') from None
    if not 1 <= valor[0] <= valor[1]:
        raise argparse.ArgumentTypeError(f'--parte {texto}: K debe estar entre 1 y N')
    return valor


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--jobs', type=int, default=int(os.environ.get('PASOS_JOBS') or 3),
                    help='comandos a la vez (1 = en serie)')
    ap.add_argument('--plazo', type=float, default=float(os.environ.get('PASO_TIMEOUT_S') or PLAZO_S),
                    help='segundos por comando; al vencer cae su árbol y cuenta como fallido (rc 124)')
    ap.add_argument('--parte', type=_parte, default=(1, 1),
                    help='K/N: solo la parte K de N (matriz de jobs); la lista va del más lento al más rápido')
    ap.add_argument('comandos', nargs='+')
    args = ap.parse_args(argv)
    comandos = parte(args.comandos, *args.parte)
    if args.parte[1] > 1:
        print(f'Parte {args.parte[0]}/{args.parte[1]}: {len(comandos)} de {len(args.comandos)} comandos', flush=True)
    with tempfile.TemporaryDirectory(prefix='pasos-') as tmp, ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futuros = [pool.submit(ejecutar, cmd, Path(tmp), i, args.plazo) for i, cmd in enumerate(comandos)]
        resultados = [f.result() for f in futuros]
    fallos = [cmd for cmd, rc, _ in resultados if rc != 0]
    print('Más lentos: ' + '; '.join(f'{d:.0f} s {c}' for c, _, d in sorted(resultados, key=lambda r: -r[2])[:5]))
    if fallos:
        print('\n'.join(f'PASO FALLIDO: {c}' for c in fallos))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
