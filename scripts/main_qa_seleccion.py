#!/usr/bin/env python3
"""Orquestador de la QA de main (ADR 0004, corte del 23/12/2026): qué QA lanzar tras un despliegue.

Ninguna QA que prueba la web escucha `push`: en cada push a main competían por los runners con «Deploy Pages» y el
despliegue se quedaba en cola (23/12: Deploy Pages de 07:54 UTC seguía «queued» a las 08:35). main-qa.yml corre tras
cada «Deploy Pages» en verde de main y, para cada QA del inventario (`config/qa-main.json`):

- base = SHA de su último run no cancelado en main (lo que ya probó; un run en cola o en curso también cuenta);
- se lanza (`workflow_dispatch` sobre main) si algún fichero de base..head casa con sus `paths`, si no hay base o
  si la base no es ancestro de head;
- `cada_horas` (las pesadas): si su último run empezó hace menos de N horas, se aplaza; el siguiente despliegue
  tras la ventana la lanza con el diff acumulado (la base no avanza) y el programado nocturno la cubre igual.

Las QA que declaran la entrada `base_sha` la reciben (miden su diff desde ahí, como antes con `github.event.before`).
Los `paths` siguen la semántica de GitHub: `*` no cruza `/`, `**` sí, los patrones se leen en orden y decide el
último que casa (`!` excluye).
https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#filter-pattern-cheat-sheet

  python3 scripts/main_qa_seleccion.py --head SHA [--lanzar] [--guardar] [--todas]
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
import gh_listas  # noqa: E402
import git_estado  # noqa: E402

SHA = re.compile(r'^[0-9a-f]{40}$')
WORKFLOWS = RAIZ / '.github' / 'workflows'
CONFIG = RAIZ / 'config' / 'qa-main.json'
ORQUESTADOR = 'main-qa.yml'
SALIDA = 'seleccion.json'  # nombre fijo: ninguna ruta de escritura llega por argumentos (Sonar S8707)


def patron(glob):
    """Glob de GitHub a regex anclada."""
    out, i = [], 0
    while i < len(glob):
        if glob.startswith('**/', i):
            out.append('(?:.*/)?')
            i += 3
        elif glob.startswith('**', i):
            out.append('.*')
            i += 2
        elif glob[i] == '*':
            out.append('[^/]*')
            i += 1
        else:
            out.append(re.escape(glob[i]))
            i += 1
    return re.compile(''.join(out) + r'\Z')


def compilar(paths):
    return [(p.startswith('!'), patron(p[1:] if p.startswith('!') else p)) for p in paths]


def incluido(fichero, reglas):
    dentro = False
    for negado, rx in reglas:
        if rx.match(fichero):
            dentro = not negado
    return dentro


def entradas(config=CONFIG):
    """{fichero: {'paths': [...], 'cada_horas'?: N}} del inventario."""
    return json.loads(Path(config).read_text(encoding='utf-8'))['workflows']


def suites(config=CONFIG):
    """{fichero: [patrones]} de las QA de main."""
    return {wf: list(e.get('paths') or ['**']) for wf, e in entradas(config).items()}


def seleccionar(cambiados, inventario):
    reglas = {wf: compilar(p) for wf, p in inventario.items()}
    return sorted(wf for wf, r in reglas.items() if any(incluido(f, r) for f in cambiados))


def sha(valor):
    """Solo un SHA completo llega a git: ni opciones (`--output=...`) ni rangos."""
    if not SHA.match(valor or ''):
        raise ValueError(f'no es un SHA: {valor!r}')
    return valor


def cambiados(base, head):
    return [f for f in git_estado.nombres(RAIZ, 'diff', '--name-only', sha(base), sha(head), '--') if f]


def es_ancestro(a, b):
    if not (SHA.match(a or '') and SHA.match(b or '')):
        return False
    return subprocess.run(['git', 'merge-base', '--is-ancestor', a, b], cwd=RAIZ, capture_output=True).returncode == 0


def api(ruta, datos=None):
    req = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{ruta}",
                                 data=None if datos is None else json.dumps(datos).encode(),
                                 method='GET' if datos is None else 'POST',
                                 headers={'Authorization': f"Bearer {os.environ['GH_TOKEN']}",
                                          'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        cuerpo = r.read()
    return json.loads(cuerpo) if cuerpo else {}


def ultimo_probado(wf, consultar=api):
    """Último run no cancelado de wf en main (en cola, en curso o terminado): {'head_sha', 'created_at'} o None."""
    runs = gh_listas.rest_ultimas(consultar, f'actions/workflows/{wf}/runs?branch=main', 'workflow_runs', 30)
    for run in runs:
        if run.get('conclusion') not in ('cancelled', 'skipped') and run.get('head_branch') == 'main':
            return run
    return None


def _fecha(texto):
    return datetime.strptime(texto, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def decidir(wf, entrada, head, ahora, consultar=api, ancestro=es_ancestro, diff=cambiados):
    """(lanzar, motivo, base) para una QA."""
    ultimo = ultimo_probado(wf, consultar)
    if not ultimo:
        return True, 'sin run previo en main', ''
    base = ultimo.get('head_sha') or ''
    cada = entrada.get('cada_horas')
    if cada and ultimo.get('created_at') and ahora - _fecha(ultimo['created_at']) < timedelta(hours=cada):
        return False, f'aplazada: su último run tiene menos de {cada} h', base
    if base == head:
        return False, 'ya probada en este SHA', base
    if ancestro(head, base):  # un dispatch corre la punta de main: ya probó una versión posterior a la desplegada
        return False, f'ya probada en {base[:12]}, posterior a lo desplegado', base
    if not ancestro(base, head):
        return True, f'base {base[:12]} no es ancestro', ''
    tocados = seleccionar(diff(base, head), {wf: list(entrada.get('paths') or ['**'])})
    return (True, f'cambia lo suyo desde {base[:12]}', base) if tocados else (False, f'nada suyo desde {base[:12]}', base)


def acepta_base(wf, directorio=WORKFLOWS):
    on = yaml.safe_load((directorio / wf).read_text(encoding='utf-8')).get(True) or {}
    disp = on.get('workflow_dispatch') if isinstance(on, dict) else None
    return 'base_sha' in ((disp or {}).get('inputs') or {})


def lanzar(wf, base, consultar=api, acepta=acepta_base):
    cuerpo = {'ref': 'main'}
    if base and acepta(wf):
        cuerpo['inputs'] = {'base_sha': base}
    consultar(f'actions/workflows/{wf}/dispatches', cuerpo)


def plan(head, inventario, ahora=None, consultar=api, ancestro=es_ancestro, diff=cambiados, todas=False):
    ahora = ahora or datetime.now(timezone.utc)
    out = {}
    for wf, entrada in sorted(inventario.items()):
        if todas:
            out[wf] = (True, 'todas (a mano)', '')
            continue
        try:
            out[wf] = decidir(wf, entrada, head, ahora, consultar, ancestro, diff)
        except Exception as e:  # noqa: BLE001 - ante la duda, se prueba
            out[wf] = (True, f'no se pudo decidir ({type(e).__name__}): se lanza', '')
    return out


def informe(decision):
    lanzadas = sorted(wf for wf, (si, _m, _b) in decision.items() if si)
    lineas = [f'Lanzadas {len(lanzadas)} de {len(decision)} QA.']
    for wf, (si, motivo, _b) in sorted(decision.items(), key=lambda kv: (not kv[1][0], kv[0])):
        lineas.append(f"- {'LANZA' if si else 'no'} {wf}: {motivo}")
    return '\n'.join(lineas)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--head', required=True, type=sha)
    ap.add_argument('--lanzar', action='store_true', help='lanza las seleccionadas (sin esto, solo informa)')
    ap.add_argument('--todas', action='store_true', help='lanza todo el inventario')
    ap.add_argument('--guardar', action='store_true', help=f'escribe el resultado en {SALIDA} (directorio actual)')
    a = ap.parse_args(argv)

    decision = plan(a.head, entradas(), todas=a.todas)
    fallos = []
    if a.lanzar:
        for wf, (si, _motivo, base) in sorted(decision.items()):
            if si:
                try:
                    lanzar(wf, base)
                except Exception as e:  # noqa: BLE001 - se informa y el run sale en rojo al final
                    fallos.append(f'{wf}: {e}')
    texto = informe(decision) + (('\nNo se pudieron lanzar: ' + '; '.join(fallos)) if fallos else '')
    print(texto)
    if a.guardar:
        res = {'head': a.head, 'decision': {wf: {'lanza': si, 'motivo': m, 'base': b}
                                            for wf, (si, m, b) in decision.items()}}
        Path(SALIDA).write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write('## QA de main tras el despliegue\n\n' + texto + '\n')
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
