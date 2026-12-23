#!/usr/bin/env python3
"""Guardia de baselines visuales en la PR (23/12/2026, tras #2774 → #2790).

#2774 cambió el CSS de todo el sitio, se fusionó sin recapturar qa/visual-baselines/ y Visual regression (que desde
ADR 0009 solo corre en main) quedó rojo en main. Esta guardia corre en el check obligatorio «Marcadores de salto de
CI» (pr-marcadores.yml): si la PR cambia CSS, JS o plantillas comunes que pintan las rutas medidas
(scripts/ci_plan.py: assets_medidos, baselines_pendientes) sin un commit de recaptura posterior, escribe
`pendientes=true` en GITHUB_OUTPUT. El paso siguiente bloquea y el job «Lanzar recaptura de baselines» despacha
baselines-pr.yml, que captura en ubuntu-24.04 y sube los PNG a la rama con la App (identidad bot); ese push relanza el
check, que ya pasa.

No compara píxeles ni cambia el umbral: solo exige que las baselines se recapturen en la misma PR.

Entorno: BASE_SHA, HEAD_SHA. Sale siempre 0 (bloquea el paso siguiente con `pendientes`, así el job de recaptura lee
la salida de un paso superado); si git no puede leer la PR, ante la duda pendientes=true.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_plan  # noqa: E402

MENSAJE = """\
Baselines visuales sin recapturar: esta PR cambia CSS, JS o plantillas comunes que pintan las rutas de la regresión
visual (qa/visual-regression-routes.json) y no trae un commit de recaptura posterior:
{ficheros}
Si se fusiona así, Visual regression queda rojo en main (pasó con #2774 → #2790).
- Lo normal: el job «Lanzar recaptura de baselines» despacha baselines-pr.yml, que las captura en ubuntu-24.04 y
  las sube a la rama como commit del bot («{trailer}»); con ese push este check se relanza y pasa. Revisa los PNG
  en el diff.
- Si no llega (PR desde un fork, App sin credenciales, rama movida durante la captura): relánzalo con
  `gh workflow run baselines-pr.yml --ref main -f pr=<número>`, o lanza Visual regression sobre la rama con
  capture_baseline=true, copia el artefacto visual-baselines en qa/visual-baselines/ y haz commit (nunca captures en
  local: otro sistema pinta distinto el texto).
"""


def veredicto(base: str, head: str) -> list[str]:
    def leer(path: str) -> str:
        return ci_plan.git('show', f'{head or "HEAD"}:{path}')
    return ci_plan.baselines_pendientes(ci_plan.commits_pr(base, head), ci_plan.assets_medidos(leer))


def main() -> int:
    base, head = os.environ.get('BASE_SHA', ''), os.environ.get('HEAD_SHA', '')
    try:
        pendientes = veredicto(base, head) if base else []
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f'baselines_guardia: no se pudo leer la PR ({exc}); se bloquea por si acaso', file=sys.stderr)
        pendientes = ['(no se pudo calcular el diff de la PR)']
    if pendientes:
        print(MENSAJE.format(ficheros='\n'.join(f'  - {f}' for f in pendientes), trailer=ci_plan.TRAILER_RECAPTURA))
    else:
        print('Baselines visuales al día: la PR no cambia CSS ni plantillas de las rutas medidas, o ya las recapturó.')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as fh:
            fh.write(f"pendientes={'true' if pendientes else 'false'}\n")
    if pendientes and os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write('### Baselines visuales sin recapturar\n' + '\n'.join(f'- `{f}`' for f in pendientes) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
