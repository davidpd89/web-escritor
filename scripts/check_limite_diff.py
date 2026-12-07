#!/usr/bin/env python3
"""Rojo si el límite de 3.000 ficheros de GitHub deja sin ejecutar algún workflow de QA con `paths` (CI-031).

GitHub solo evalúa los filtros `on.pull_request.paths` contra los 3.000 primeros ficheros del diff: si lo que
encaja queda más allá, el workflow no se ejecuta y no deja ni un check en rojo
(https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#git-diff-comparisons).
Unos 65 workflows usan `paths`. Una PR de catálogo con 8.000 fichas y un script al final (orden de git:
`scripts/` va detrás de `data/` y `recomendaciones/`) se saltaría en silencio la QA de ese script.

La puerta obligatoria (sin `paths`, se evalúa siempre) repite la decisión de GitHub con las dos listas:

- ≤3.000 ficheros: GitHub ve el diff entero; los filtros deciden bien. No se calcula nada.
- >3.000: para cada workflow con `pull_request.paths`, ¿encaja con el diff entero pero no con los 3.000 primeros
  (orden de git)? Esos son los que GitHub se saltaría. Si alguno lo dispara un fichero que no es contenido
  generado, rojo con su nombre: se separa la PR. El contenido generado lo cubre la auditoría nocturna, así que una
  carga nocturna de 15.000 fichas y páginas pasa.

Falla hacia lo seguro: si no se puede calcular el diff completo o leer un workflow, rojo.

  MERGE_SHA=<github.sha> CHANGED_FILES=N python3 scripts/check_limite_diff.py
"""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMITE = 3000  # documentado por GitHub: «more than 3,000 files»


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


content_lane = _load('ci_content_lane', 'ci_content_lane.py')


def git(*args: str) -> str:
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True,  # skipcq: BAN-B607
                          check=True).stdout


def ficheros_diff(merge: str) -> list[str]:
    """Todos los ficheros que aporta la PR, en el orden de git, con los dos lados de cada renombrado.

    `merge` es el commit de fusión de prueba que GitHub crea para la PR (github.sha en pull_request): su primer
    padre es la base. Comparar con él da lo que aporta la PR, sin lo que avanzó main (un diff base..head lo sumaría).
    El checkout de la puerta es superficial: se traen ese commit y su padre sin blobs (solo árboles).
    """
    git('fetch', '--no-tags', '--filter=blob:none', '--depth=2', 'origin', merge)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import git_estado  # noqa: E402  (CI-027: -z y --no-renames; una ruta con tilde no sale citada)
    return git_estado.nombres(ROOT, 'diff', '--name-only', f'{merge}^1', merge)


def glob_regex(pattern: str) -> re.Pattern:
    """Patrón de filtro de GitHub → regex: `**` cruza `/`, `*` no, `?` un carácter, `[...]` clase."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith('**', i):
            i += 2
            if pattern.startswith('/', i):  # `a/**/b` también encaja con `a/b`
                out.append('(?:.*/)?')
                i += 1
            else:
                out.append('.*')
            continue
        c = pattern[i]
        if c == '*':
            out.append('[^/]*')
        elif c == '?':
            out.append('[^/]')
        elif c == '[':
            j = pattern.find(']', i)
            if j < 0:
                out.append(re.escape(c))
            else:
                out.append(pattern[i:j + 1])
                i = j
        else:
            out.append(re.escape(c))
        i += 1
    return re.compile(''.join(out) + r'\Z')


def encaja(patrones: list[str], files) -> bool:
    """Semántica de GitHub: el último patrón que encaja decide; los `!` excluyen."""
    reglas = [(p.startswith('!'), glob_regex(p[1:] if p.startswith('!') else p)) for p in patrones]
    for f in files:
        incluido = False
        for negado, rx in reglas:
            if rx.match(f):
                incluido = not negado
        if incluido:
            return True
    return False


def filtros_pr(wf_dir: Path = ROOT / '.github' / 'workflows') -> dict[str, list[str]]:
    """{workflow: patrones} de los workflows con `on.pull_request.paths`."""
    import yaml  # solo por encima del límite; el python3 del runner trae PyYAML (cloud-init)
    out = {}
    for p in sorted(wf_dir.glob('*.y*ml')):
        data = yaml.safe_load(p.read_text(encoding='utf-8')) or {}
        on = data.get('on', data.get(True))
        pr = on.get('pull_request') if isinstance(on, dict) else None
        if isinstance(pr, dict) and pr.get('paths'):
            out[p.name] = [str(x) for x in pr['paths']]
    return out


def decidir(total: int, listar, filtros) -> tuple[bool, str]:
    """(ok, motivo). `listar()` y `filtros()` solo se llaman por encima del límite."""
    if total <= LIMITE:
        return True, f'{total} fichero(s): GitHub evalúa los filtros de ruta sobre el diff entero'
    try:
        files = listar()
        reglas = filtros()
    except Exception as exc:  # noqa: BLE001 - cualquier fallo aquí es rojo (falla hacia lo seguro)
        return False, f'{total} ficheros (>{LIMITE}) y no se pudo calcular el diff o leer los workflows ({exc}): ' \
                      'no se puede demostrar que ningún workflow con `paths` se haya saltado'
    if not files:
        return False, f'{total} ficheros según GitHub pero el diff local sale vacío: no se puede comprobar'
    # --no-renames cuenta cada renombrado dos veces; GitHub, una. Se recorta el tramo visto en esa diferencia
    # para no dar por visto un fichero que GitHub dejó fuera.
    vistos = files[:max(0, LIMITE - max(0, len(files) - total))]
    # Un workflow que GitHub se salta solo importa si lo dispara algo que no es contenido generado: el contenido
    # (scripts/ci_content_lane.py, la política del publicador) lo cubre la auditoría completa nocturna
    # (weekly-full-audit.yml), como en cualquier PR de contenido. Así una carga de 15.000 ficheros pasa.
    resto = [f for f in files[len(vistos):] if not content_lane.is_content([f])]
    saltados = sorted(wf for wf, pats in reglas.items() if encaja(pats, resto) and not encaja(pats, vistos))
    if not saltados:
        return True, f'{len(files)} ficheros (>{LIMITE}): todos los workflows con `paths` que tocan ya encajan ' \
                     f'en los {LIMITE} primeros'
    return False, (f'{len(files)} ficheros (>{LIMITE}): GitHub solo mira los {LIMITE} primeros para los filtros '
                   f'`paths` y no ejecutaría {len(saltados)} workflow(s) que esta PR necesita: '
                   + ', '.join(saltados) + '. Separa la PR (código por un lado, contenido generado por otro).')


def main() -> int:
    merge = os.environ.get('MERGE_SHA', '')
    if not merge:
        print('Sin PR (MERGE_SHA vacío): nada que comprobar')
        return 0
    try:
        total = int(os.environ.get('CHANGED_FILES') or '')
    except ValueError:
        total = LIMITE + 1  # sin el recuento de GitHub: se calcula el diff y se decide con él
    ok, motivo = decidir(total, lambda: ficheros_diff(merge), filtros_pr)
    print(('ok: ' if ok else 'ERROR: ') + motivo)
    if not ok and os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write(f'### PR demasiado grande para los filtros de ruta\n{motivo}\n')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
