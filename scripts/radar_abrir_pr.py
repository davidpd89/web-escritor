#!/usr/bin/env python3
"""Abre la PR del refresco del reloj del radar, activa el auto-merge y TERMINA sin esperar a su CI.

Antes el job esperaba hasta 110 min a la CI de la PR que él mismo abría (run 49832628725: 1 runner ocupado 3 h 09 min,
y PR viejas sin fusionar, #2397 y #2408). Ahora la PR se abre con el token de la App `reparador`: GitHub lanza sus
comprobaciones `pull_request` de siempre, y el auto-merge la fusiona cuando las reglas de main lo permitan. El token
por defecto no vale: una PR abierta con GITHUB_TOKEN no lanza CI y el auto-merge esperaría para siempre, así que sin
App se falla ANTES de empujar nada.

  python scripts/radar_abrir_pr.py --branch automation/radar-clock-2026-12-17-123 --today 2026-12-17
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAMA = re.compile(r'automation/radar-clock-[a-zA-Z0-9-]+')
INTENTOS_AUTOMERGE = 3


def cargar(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, HERE / fichero)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def abrir(branch, today, *, publicador=None, run=subprocess.run, dormir=time.sleep):
    if not RAMA.fullmatch(branch):
        raise ValueError('Solo se aceptan ramas automation/radar-clock-*')
    titulo = f'chore(resources): refresh radar clock {today}'
    cuerpo = (f'Actualización automática del radar al día civil de Madrid `{today}`. Solo artefactos deterministas permitidos. '
              'La abre la App para que lance su CI; el auto-merge la fusiona cuando pasen las comprobaciones obligatorias. '
              'Si main avanza, la actualiza el controlador de fusión; si otra regeneración la sustituye, se cierra sola.')
    return abrir_y_terminar(branch, titulo, cuerpo, publicador=publicador, run=run, dormir=dormir)


def abrir_y_terminar(branch, titulo, cuerpo, *, publicador=None, run=subprocess.run, dormir=time.sleep):
    """Empuja la rama, abre la PR con la App, deja el auto-merge y vuelve. La comparten el radar y el Atlas."""
    pub = publicador or cargar('publish_radar_refresh', 'publish-radar-refresh.py')
    env = pub.app_env()
    if env is None:
        raise RuntimeError('sin token de la App: una PR abierta con GITHUB_TOKEN no lanza CI y el auto-merge no llegaría; '
                           'no se empuja nada')
    # Mismo orden que antes: rama, PR; solo cambia que aquí se acaba.
    subprocess.run([sys.executable, str(HERE / 'push_rama.py'), branch], check=True)
    url = pub.gh('pr', 'create', '--base', 'main', '--head', branch, '--title', titulo, '--body', cuerpo)
    print(f'PR abierta: {url}', flush=True)
    ultimo = ''
    for intento in range(1, INTENTOS_AUTOMERGE + 1):
        hecho = run(['gh', 'pr', 'merge', branch, '--auto', '--squash'], env=env, capture_output=True, text=True,
                    encoding='utf-8', errors='replace')
        if hecho.returncode == 0:
            print(f'Auto-merge activado en {url}; el job termina sin esperar a la CI', flush=True)
            return url
        ultimo = (hecho.stderr or hecho.stdout or '').strip()
        print(f'gh pr merge --auto falló ({intento}/{INTENTOS_AUTOMERGE}): {ultimo}', file=sys.stderr, flush=True)
        if intento < INTENTOS_AUTOMERGE:
            dormir(10 * intento)
    raise RuntimeError(f'no se pudo activar el auto-merge de {url}: {ultimo}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--branch', required=True)
    parser.add_argument('--today', required=True)
    args = parser.parse_args()
    try:
        abrir(args.branch, args.today)
    except (ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f'RADAR ABRIR PR: {exc}') from exc
