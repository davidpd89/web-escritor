#!/usr/bin/env python3
"""Pide la revisión de Codex y CodeRabbit en las PR de revisión diaria, con la cuenta de David (08/12).

Las abre la App del reparador (scripts/revision_existente.py, 05:40) y sus propios `@codex review` /
`@coderabbitai full review` no sirven:
  - CodeRabbit se salta las PR y las órdenes de un bot («Bot user detected»);
  - Codex responde «create a Codex account and connect to github», porque la App no tiene cuenta de Codex.
Del 19/11 al 08/12 ningún paquete se revisó. Escritos desde una cuenta personal, los dos revisan.

Una App de GitHub no puede comentar como una persona y guardar el token personal como secreto de Actions lo
expondría a todos los workflows. Por eso lo lanza el `gh` de David desde una tarea de Windows
(scripts/install-revision-disparos-task.ps1), cada mañana después de las 05:40 y al encender el equipo si estaba
apagado. Es idempotente: solo comenta la orden que esa cuenta aún no ha escrito en esa PR.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

REPO = 'davidpd89/web-escritor'  # la tarea corre desde una copia fuera del repo: gh no lo deduce del cwd
PREFIX = 'revision/'
BASE = PREFIX + 'base-'
# `full review`: con `review` CodeRabbit contesta que no re-revisa commits ya vistos (los vio al saltarse la PR del bot).
ORDENES = ('@codex review', '@coderabbitai full review')


def gh(*args):
    return subprocess.run(['gh', *args], check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()


def pendientes(prs, yo):
    """[(numero, orden)] que faltan: PR de revisión abiertas (no sus ramas base) sin esa orden escrita por `yo`."""
    faltan = []
    for pr in prs:
        rama = pr.get('headRefName') or ''
        if not rama.startswith(PREFIX) or rama.startswith(BASE):
            continue
        hechas = {(c.get('body') or '').strip() for c in pr.get('comments') or []
                  if (c.get('author') or {}).get('login') == yo}
        faltan += [(pr['number'], orden) for orden in ORDENES if orden not in hechas]
    return faltan


def main(argv=None, gh=gh):
    publicar = '--publicar' in (argv if argv is not None else sys.argv[1:])
    yo = gh('api', 'user', '--jq', '.login')
    if yo.endswith('[bot]'):
        raise SystemExit(f'{yo} es un bot: los revisores ignoran sus órdenes')
    prs = gh_listas.lista(gh, 'pr', 'list', '--repo', REPO, '--state', 'open', '--search', 'head:' + PREFIX,
                          '--json', 'number,headRefName,comments', tope=50)
    faltan = pendientes(json.loads(prs) if isinstance(prs, str) else prs, yo)
    for numero, orden in faltan:
        print(f'#{numero}: {orden}' + ('' if publicar else ' (ensayo)'))
        if publicar:
            gh('pr', 'comment', str(numero), '--repo', REPO, '--body', orden)
    if not faltan:
        print('Sin órdenes pendientes')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
