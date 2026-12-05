#!/usr/bin/env python3
"""Reescribe tests/contratos-lentos.txt con los tiempos reales de todos los contratos Python.

run-python-contracts.sh arranca los ficheros en el orden de esa lista y reparte guion en trozos por ella: con solo
8 lentos conocidos el resto iba alfabético y la mitad 1 tardó 1154 s frente a 535 s de la 2 (05/12). Este script
lee el grupo «Tiempos de todos los contratos» de los logs de los últimos runs verdes (puerta y main) y ordena por
la mediana de cada fichero.

  python scripts/contratos_lentos.py            # escribe la lista
  python scripts/contratos_lentos.py --runs 5 --dry-run
"""
import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LISTA = ROOT / 'tests/contratos-lentos.txt'
WORKFLOWS = ('main-contratos.yml', 'required-merge-gate.yml')
CABECERA = ('# Orden de arranque de run-python-contracts.sh: los más lentos primero; reparte también los trozos de guion.\n'
            '# Solo orden: un fichero que falte o sobre no cambia qué se ejecuta. Generado con scripts/contratos_lentos.py.\n')
ANSI = re.compile(r'\x1b\[[0-9;]*m')
LINEA = re.compile(r'^(?:\S+\s+)?(\d+) s (tests/\S+\.py)\s*$')


def tiempos_de_log(texto):
    """{fichero: segundos} del grupo «Tiempos de todos los contratos» de un log de job (con o sin marca de hora)."""
    dentro, out = False, {}
    for linea in ANSI.sub('', texto).splitlines():
        if 'Tiempos de todos los contratos' in linea and '##[group]' in linea:
            dentro = True
        elif dentro and '##[endgroup]' in linea:
            dentro = False
        elif dentro and (m := LINEA.match(linea.strip())):
            out[m.group(2)] = int(m.group(1))
    return out


def ordenar(observaciones):
    """Ficheros de más a menos lento por la mediana; empate por nombre para que el resultado sea estable."""
    return sorted(observaciones, key=lambda f: (-statistics.median(observaciones[f]), f))


GH = shutil.which('gh') or 'gh'


def gh(*args):
    """gh con argumentos fijos de este script: los ids que vienen de la API se fuerzan antes a entero."""
    env = dict(os.environ, MSYS_NO_PATHCONV='1')
    return subprocess.run([GH, *map(str, args)], cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8',
                          errors='replace', check=True).stdout


def leer_log(job_id):
    """Registro del job; gh actual exige --allow-escape-sequences si trae colores y el antiguo no lo conoce."""
    ruta = f'repos/{{owner}}/{{repo}}/actions/jobs/{int(job_id)}/logs'
    for opciones in (['--allow-escape-sequences'], []):
        try:
            return gh('api', *opciones, ruta)
        except subprocess.CalledProcessError:
            continue
    return None


def recoger(runs):
    observaciones = {}
    for wf in WORKFLOWS:
        lista = gh_listas.ultimas(gh, 'run', 'list', '-w', wf, '-s', 'success', '--json', 'databaseId', n=int(runs))
        for run in lista:
            jobs = gh_listas.rest_todas(lambda ruta: json.loads(gh('api', ruta)),
                                        f"repos/{{owner}}/{{repo}}/actions/runs/{int(run['databaseId'])}/jobs", 'jobs')
            for job in jobs:
                if 'ontratos' not in job['name'] or job.get('conclusion') != 'success':
                    continue
                log = leer_log(int(job['id']))
                if log is None:
                    continue
                for fichero, segundos in tiempos_de_log(log).items():
                    observaciones.setdefault(fichero, []).append(segundos)
    return observaciones


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--runs', type=int, default=3, help='runs verdes por workflow (por defecto 3)')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    observaciones = recoger(args.runs)
    if not observaciones:
        sys.exit('Ningún log con «Tiempos de todos los contratos»: ¿ya corrió run-python-contracts.sh nuevo?')
    orden = [f for f in ordenar(observaciones) if (ROOT / f).exists()]
    for f in orden[:10]:
        print(f'{statistics.median(observaciones[f]):6.0f} s  {f}')
    print(f'{len(orden)} ficheros')
    if not args.dry_run:
        LISTA.write_text(CABECERA + ''.join(f + '\n' for f in orden), encoding='utf-8', newline='\n')
        print(f'Escrito {LISTA.relative_to(ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
