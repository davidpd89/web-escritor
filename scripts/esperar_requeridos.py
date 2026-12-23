"""Espera solo a los checks obligatorios del ruleset de main y nada más.

07/12: #1934 tardó horas porque se esperaba a toda la CI, también a los checks no obligatorios, y cada vigilante se
montaba a mano (uno dio FIN con 0 checks). Este script lee del ruleset qué es obligatorio y sale:

  0  todos los obligatorios en verde (fusionar ya; lo no obligatorio se arregla después en main)
  1  un obligatorio en rojo (lo nombra: arreglar la clase de fallo, no esperar al resto)
  2  sin respuesta en --plazo minutos
  3  obligatorios en verde, pero --fusionar no pudo fusionar (lo nombra)

Uso: python scripts/esperar_requeridos.py 1935 [--plazo 90] [--fusionar]
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'ci'))
from checks_vigentes import vigentes  # noqa: E402
import proceso  # noqa: E402

REPO = 'davidpd89/web-escritor'
PLAZO_GH_S = 300


def numero_pr(pr) -> str:
    """El número como texto, solo si es un entero positivo: nada más llega a gh."""
    n = int(pr)
    if n <= 0:
        raise ValueError(f'número de PR no válido: {pr!r}')
    return str(n)


def gh(*args: str) -> str:
    return proceso.run(['gh', *args], timeout=PLAZO_GH_S, capture_output=True, stdin=subprocess.DEVNULL, text=True,
                       encoding='utf-8', check=True).stdout


def obligatorios(rama: str = 'main') -> set[str]:
    reglas = json.loads(gh('api', f'repos/{REPO}/rules/branches/{rama}'))
    return {c['context'] for r in reglas if r.get('type') == 'required_status_checks'
            for c in r['parameters']['required_status_checks']}


def estado(pr: int, requeridos: set[str]) -> tuple[list[str], list[str]]:
    """(rojos, pendientes) entre los obligatorios. Un obligatorio que aún no aparece cuenta como pendiente."""
    # 15/12 (#2323): el rojo de un run sustituido por otro del mismo workflow no cuenta (scripts/checks_vigentes.py).
    checks = vigentes(json.loads(_checks(pr)), enlace='link', flujo='workflow')
    vistos: dict[str, str] = {}
    for c in checks:
        if c['name'] in requeridos:
            # Un check relanzado aparece dos veces: manda el peor que siga vivo o el último verde.
            previo = vistos.get(c['name'])
            if previo != 'pass' or c['bucket'] == 'pass':
                vistos[c['name']] = c['bucket']
    # 08/12: la concurrencia cancela el run viejo al llegar un push o un update-branch y el vigilante lo daba por
    # rojo. Un cancelado no es un fallo del cambio: sigue pendiente hasta su relanzamiento (o hasta --plazo).
    rojos = sorted(n for n, b in vistos.items() if b == 'fail')
    pendientes = sorted(n for n in requeridos if vistos.get(n) not in ('pass', 'skipping', 'fail'))
    return rojos, pendientes


def _checks(pr: int) -> str:
    # gh pr checks sale con código 8 mientras hay pendientes y 1 con rojos: no es un error de la llamada.
    # Sin respuesta a tiempo cuenta como «sin checks»: todo sigue pendiente y se vuelve a preguntar.
    try:
        r = proceso.run(['gh', 'pr', 'checks', numero_pr(pr), '-R', REPO, '--json', 'name,bucket,link,workflow'],
                        timeout=PLAZO_GH_S, capture_output=True, stdin=subprocess.DEVNULL, text=True, encoding='utf-8')
    except subprocess.TimeoutExpired:
        return '[]'
    return r.stdout or '[]'


def estado_pr(pr: int) -> str:
    """OPEN, MERGED o CLOSED; vacío si gh no contesta a tiempo."""
    try:
        r = proceso.run(['gh', 'pr', 'view', numero_pr(pr), '-R', REPO, '--json', 'state', '-q', '.state'],
                        timeout=PLAZO_GH_S, capture_output=True, stdin=subprocess.DEVNULL, text=True, encoding='utf-8')
    except subprocess.TimeoutExpired:
        return ''
    return (r.stdout or '').strip()


def fusionar(pr: int) -> int:
    """Squash con plazo y sin entrada. 23/12: cuatro vigilantes (#2711, #2713, #2714, #2704) seguían vivos horas
    después de que el auto-merge fusionara sus PR: `gh pr merge` sin plazo y con la entrada heredada se quedó
    esperando. Ya fusionada (por el auto-merge) cuenta como éxito; el plazo mata el árbol de gh, no solo el hijo."""
    if estado_pr(pr) == 'MERGED':
        print(f'#{pr}: ya fusionada', flush=True)
        return 0
    try:
        r = proceso.run(['gh', 'pr', 'merge', numero_pr(pr), '-R', REPO, '--squash'], timeout=PLAZO_GH_S,
                        capture_output=True, stdin=subprocess.DEVNULL, text=True, encoding='utf-8')
    except subprocess.TimeoutExpired:
        r = None
    if r is not None and r.returncode == 0:
        return 0
    if estado_pr(pr) == 'MERGED':
        print(f'#{pr}: ya fusionada', flush=True)
        return 0
    motivo = 'sin respuesta de gh pr merge en %d s' % PLAZO_GH_S if r is None else (r.stderr or r.stdout or '').strip()
    print(f'#{pr}: no se pudo fusionar: {motivo}', flush=True)
    return 3


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('pr', type=int)
    ap.add_argument('--plazo', type=float, default=120, help='minutos')
    ap.add_argument('--cada', type=float, default=60, help='segundos entre consultas')
    ap.add_argument('--fusionar', action='store_true', help='squash en cuanto lo obligatorio esté verde')
    a = ap.parse_args(argv)
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding='utf-8', errors='replace')
    requeridos = obligatorios()
    fin = time.monotonic() + a.plazo * 60
    while True:
        rojos, pendientes = estado(a.pr, requeridos)
        if rojos:
            print(f'#{a.pr}: obligatorio en rojo: {", ".join(rojos)}', flush=True)
            return 1
        if not pendientes:
            print(f'#{a.pr}: los {len(requeridos)} obligatorios en verde', flush=True)
            return fusionar(a.pr) if a.fusionar else 0
        if time.monotonic() > fin:
            print(f'#{a.pr}: sin terminar en {a.plazo:.0f} min: {", ".join(pendientes)}', flush=True)
            return 2
        time.sleep(a.cada)


if __name__ == '__main__':
    sys.exit(main())
