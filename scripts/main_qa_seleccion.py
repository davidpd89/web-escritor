#!/usr/bin/env python3
"""Selección de las QA de main por el diff desde el último SHA validado (ADR 0004, P1).

Fase sombra: solo calcula y compara. Para cada push a main dice qué QA habría lanzado el orquestador y lo compara
con los workflows que GitHub disparó de verdad por sus filtros `paths`, para el mismo diff (`before..sha`). Paridad =
ningún workflow que GitHub lanzó y la selección no (eso sería perder cobertura al cortar). Lo que la selección
añade de más es seguro y se informa aparte.

Las QA son los workflows con un job en un grupo `qa-main-carril-N` (ADR 0003 fase 1e) y sus filtros, los de
`on.push.paths`, con la semántica de GitHub: `*` no cruza `/`, `**` sí, los patrones se leen en orden y decide el
último que casa (`!` excluye).
https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#filter-pattern-cheat-sheet

  python3 scripts/main_qa_seleccion.py --head SHA [--base SHA|auto] [--comparar-con-before SHA] [--salida FICHERO]
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
import gh_listas  # noqa: E402
import git_estado  # noqa: E402

SHA = re.compile(r'^[0-9a-f]{40}$')
WORKFLOWS = RAIZ / '.github' / 'workflows'
MARCA = re.compile(r"'qa-main-carril-\d+'")
ORQUESTADOR = 'main-qa.yml'
SIN_SHA = re.compile(r'^0+$')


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


def suites(directorio=WORKFLOWS):
    """{fichero: [patrones]} de las QA de main. Sin `paths`, todo fichero cuenta (lista ['**'])."""
    out = {}
    for ruta in sorted(directorio.glob('*.yml')):
        texto = ruta.read_text(encoding='utf-8')
        if not MARCA.search(texto):
            continue
        on = yaml.safe_load(texto).get(True) or {}
        push = on.get('push') if isinstance(on, dict) else None
        if push is None:
            continue
        out[ruta.name] = list((push or {}).get('paths') or ['**'])
    return out


def seleccionar(cambiados, inventario):
    reglas = {wf: compilar(p) for wf, p in inventario.items()}
    return sorted(wf for wf, r in reglas.items() if any(incluido(f, r) for f in cambiados))


def sha(valor):
    """Solo un SHA completo llega a git: ni opciones (`--output=...`) ni rangos."""
    if not SHA.match(valor or ''):
        raise ValueError(f'no es un SHA: {valor!r}')
    return valor


def base_o_modo(valor):
    """'auto', 'todas', el SHA nulo de un push que crea la rama, o un SHA."""
    return valor if valor in ('auto', 'todas') or SIN_SHA.match(valor or '') else sha(valor)


def fichero_local(valor):
    """Solo un nombre de fichero en el directorio actual: nada de rutas que salgan de él."""
    if Path(valor).name != valor or valor in ('.', '..'):
        raise ValueError(f'--salida debe ser un nombre de fichero, no una ruta: {valor!r}')
    return Path.cwd() / valor


def cambiados(base, head):
    return [f for f in git_estado.nombres(RAIZ, 'diff', '--name-only', sha(base), sha(head), '--') if f]


def es_ancestro(a, b):
    if not (SHA.match(a or '') and SHA.match(b or '')):
        return False
    return subprocess.run(['git', 'merge-base', '--is-ancestor', a, b], cwd=RAIZ, capture_output=True).returncode == 0


def api(ruta):
    req = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{ruta}",
                                 headers={'Authorization': f"Bearer {os.environ['GH_TOKEN']}",
                                          'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def base_validada(head, consultar=api, ancestro=es_ancestro):
    """Último SHA con el orquestador en verde que es ancestro de head; None = sin base (se lanzan todas)."""
    runs = gh_listas.rest_ultimas(consultar, f'actions/workflows/{ORQUESTADOR}/runs?branch=main&status=success',
                                  'workflow_runs', 50)
    for run in runs:
        sha = run.get('head_sha')
        if sha and sha != head and ancestro(sha, head):
            return sha
    return None


def disparados_por_github(head, inventario, consultar=api, esperas=(20, 40, 60)):
    """Workflows del inventario que GitHub lanzó por push para head. Los runs se crean al recibir el push, pero
    la API puede tardar en listarlos: se reintenta mientras el número crezca."""
    previo = None
    for espera in (0, *esperas):
        time.sleep(espera)
        runs = gh_listas.rest_todas(consultar, f'actions/runs?head_sha={head}&event=push', 'workflow_runs')
        vistos = sorted({Path(r['path']).name for r in runs if Path(r.get('path', '')).name in inventario})
        if vistos == previo:
            break
        previo = vistos
    return previo or []


def informe(sel, github=None):
    lineas = [f'Selección: {len(sel)} QA.']
    if github is not None:
        perdidas = sorted(set(github) - set(sel))
        extra = sorted(set(sel) - set(github))
        lineas.append(f'GitHub disparó {len(github)}. Paridad: {"sí" if not perdidas else "NO"}.')
        if perdidas:
            lineas.append('Lanzadas por GitHub y no por la selección (cobertura perdida): ' + ', '.join(perdidas))
        if extra:
            lineas.append('Solo en la selección (de más, seguro): ' + ', '.join(extra))
    return '\n'.join(lineas)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--head', required=True, type=sha)
    ap.add_argument('--base', default='auto', type=base_o_modo, help="SHA, 'auto' (último validado) o 'todas'")
    ap.add_argument('--comparar-con-before', type=base_o_modo, help='before del push: compara con lo que GitHub disparó')
    ap.add_argument('--salida', type=fichero_local, help='JSON con el resultado (nombre en el directorio actual)')
    a = ap.parse_args(argv)

    inventario = suites()
    base = a.base
    if base == 'auto':
        base = base_validada(a.head)
    if not base or base == 'todas' or SIN_SHA.match(base):
        seleccion, motivo = sorted(inventario), 'sin base validada: todas'
    else:
        seleccion, motivo = seleccionar(cambiados(base, a.head), inventario), f'diff {base[:12]}..{a.head[:12]}'
    res = {'base': base, 'motivo': motivo, 'seleccion': seleccion, 'total': len(inventario)}

    if a.comparar_con_before and not SIN_SHA.match(a.comparar_con_before):
        res['sombra'] = seleccionar(cambiados(a.comparar_con_before, a.head), inventario)
        res['github'] = disparados_por_github(a.head, inventario)
        res['perdidas'] = sorted(set(res['github']) - set(res['sombra']))
    texto = informe(res['seleccion']) + f' ({motivo})'
    if 'github' in res:
        texto += '\nMismo diff que GitHub (before..sha): ' + informe(res['sombra'], res['github'])
    print(texto)
    if a.salida:
        Path(a.salida).write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write('## QA de main: selección (sombra)\n\n' + texto.replace('\n', '\n\n') + '\n')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as fh:
            fh.write(f"suites={json.dumps(seleccion)}\nparidad={'false' if res.get('perdidas') else 'true'}\n")
    return 0


if __name__ == '__main__':
    sys.exit(main())
