#!/usr/bin/env python3
"""Sube HEAD (un commit de automatización sobre main) a una rama nueva sin caer si main cambió un workflow.

Por qué (03/12/2026, run 47210994559 de radar-clock-refresh): el job hizo checkout de main a las 21:56Z, a las
21:59Z se fusionó #1753 (que tocaba `.github/workflows/runtime-scoping-qa.yml`) y el push de la rama nueva a las
22:01Z lo rechazó GitHub: «refusing to allow a GitHub App to create or update workflow ... without `workflows`
permission». GITHUB_TOKEN no tiene ese permiso y GitHub compara la rama nueva con el main de ese momento, así que
cualquier automatización que empuja una rama mientras se fusiona una PR que toca workflows cae, aunque su commit
no toque ninguno.

Remedio: ante ese rechazo, traer main y reaplicar solo el commit propio encima (`rebase --onto origin/main HEAD~1`,
que funciona también en clones superficiales) y volver a subir. Si el commit propio sí toca workflows, o la
reaplicación choca, se falla con el error original: no hay nada que reintentar.

  python scripts/push_rama.py automation/radar-clock-2026-12-03-123
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import git_estado  # noqa: E402  (CI-027: rutas de git leídas con -z)

RECHAZO = ('refusing to allow a github app to create or update workflow', 'without `workflows` permission',
           'refusing to allow an oauth app to create or update workflow')


def _git(cwd, *args, check=True):
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, encoding='utf-8',
                          errors='replace', check=check)


def rechazo_por_workflow(salida: str) -> bool:
    baja = salida.lower()
    return any(m in baja for m in RECHAZO)


def toca_workflows(cwd) -> bool:
    cambios = git_estado.nombres(cwd, 'diff', '--name-only', 'HEAD~1', 'HEAD', check=False) or []
    return any(p.startswith('.github/workflows/') for p in cambios)


def empujar(rama: str, cwd='.', remoto='origin', base='main', intentos=3) -> None:
    """`git push <remoto> HEAD:refs/heads/<rama>`; ante el rechazo por workflow, reaplica el commit sobre <base>."""
    ultimo = ''
    for intento in range(1, intentos + 1):
        r = _git(cwd, 'push', '--quiet', remoto, f'HEAD:refs/heads/{rama}', check=False)
        if r.returncode == 0:
            return
        ultimo = (r.stderr or r.stdout).strip()
        if not rechazo_por_workflow(ultimo) or intento == intentos:
            break
        if toca_workflows(cwd):
            raise RuntimeError(f'el commit toca .github/workflows y el token no puede subirlo: {ultimo[-300:]}')
        print(f'::notice::main cambió un workflow tras el checkout; se reaplica el commit sobre {remoto}/{base} '
              f'(intento {intento})', flush=True)
        _git(cwd, 'fetch', '--quiet', remoto, f'+refs/heads/{base}:refs/remotes/{remoto}/{base}')
        rb = _git(cwd, 'rebase', '--quiet', '--onto', f'{remoto}/{base}', 'HEAD~1', check=False)
        if rb.returncode != 0:
            _git(cwd, 'rebase', '--abort', check=False)
            raise RuntimeError(f'no se pudo reaplicar el commit sobre {remoto}/{base}: '
                               f'{(rb.stderr or rb.stdout).strip()[-300:]}; push rechazado: {ultimo[-300:]}')
    raise RuntimeError(f'git push a {rama} falló: {ultimo[-500:]}')


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('rama')
    p.add_argument('--cwd', default='.')
    p.add_argument('--base', default='main')
    a = p.parse_args(argv)
    try:
        empujar(a.rama, cwd=a.cwd, base=a.base)
    except (RuntimeError, subprocess.CalledProcessError) as exc:
        print(f'::error::{exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
