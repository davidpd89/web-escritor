#!/usr/bin/env python3
"""scripts/agente/guarda.py: bloquea lo que tiene lección registrada y deja pasar todo lo demás.

Cada bloqueo es una lección de config/lecciones.json convertida en barrera (docs/decisiones/0001-metodo-de-trabajo.md).
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('guarda', RAIZ / 'scripts' / 'agente' / 'guarda.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

CFG = {'no_fusionar': [1892]}
libre = lambda: (0, '')  # noqa: E731
en_curso = lambda: (1, 'Carga en curso: reading-catalogue-sync.yml 1 in_progress')  # noqa: E731
sin_mirar = lambda: (2, 'no se pudo consultar')  # noqa: E731


def bloquea(orden, carga=libre, cfg=CFG):
    return g.motivo(orden, cfg, consultar_carga=carga)


# Borradores
assert bloquea('gh pr create --draft --title x --body y')
assert bloquea('cd repo && gh pr create -d -t x -b y')
assert not bloquea('gh pr create --title "draft de algo" --body y'), 'la palabra en el título no es la opción'
assert bloquea('gh pr ready 1900')
assert not bloquea('gh pr view 1900 --json isDraft')

# Ensayo de la carga
assert bloquea('gh workflow run reading-catalogue-sync.yml --ref rama -f dry_run=true')
assert not bloquea('gh workflow run reading-catalogue-sync.yml')
assert not bloquea('gh workflow run regenerar-pr.yml -f pr=1859')

# Hooks y push forzado
assert bloquea('git commit --no-verify -m x')
assert bloquea('git push --force origin main')
assert bloquea('git push -f origin HEAD:main')
assert not bloquea('git push --force-with-lease origin fix/rama')
assert not bloquea('git push origin fix/rama')

# Marcadores de salto de CI, también con ; dentro del mensaje y en ficheros -F
assert bloquea('git commit -m "arreglo; [skip ci]"')
assert bloquea('gh pr create --title t --body "x [ci skip]"')
with tempfile.TemporaryDirectory() as d:
    msg = Path(d) / 'msg.txt'
    msg.write_text('Arreglo\n\nskip-checks: true\n', encoding='utf-8')
    assert bloquea(f'git commit -F {msg.as_posix()}')
    msg.write_text('Arreglo limpio\n', encoding='utf-8')
    assert not bloquea(f'git commit -F {msg.as_posix()}')
assert not bloquea('grep -rn "skip ci" tests'), 'buscar el marcador no es usarlo'

# Fusiones
assert bloquea('gh pr merge 1892 --squash'), 'lista no_fusionar'
assert bloquea('gh pr merge https://github.com/o/r/pull/1892 --squash')
assert bloquea('gh pr merge 1920 --squash', carga=en_curso)
assert bloquea('gh pr merge 1920 --squash', carga=sin_mirar), 'sin poder mirar = tratar como en curso'
assert not bloquea('gh pr merge 1920 --squash --delete-branch', carga=libre)
assert not bloquea('gh pr merge 1920', carga=lambda: (None, '')), 'sin el script no se bloquea'
assert 'reading-catalogue-sync' in bloquea('gh pr merge 1920', carga=en_curso), 'el motivo enseña la carga'

# Stash: la pila es común a todos los worktrees (07/12: un stash al final de una cadena escondió el trabajo)
assert bloquea('python x.py; git stash -q 2>/dev/null; true')
assert bloquea('git stash')
assert bloquea('git stash push -m wip')
for orden in ('git stash list', 'git stash pop', 'git stash show -p stash@{0}', 'git stash apply'):
    assert not bloquea(orden), orden

# Lo corriente pasa
for orden in ('git status', 'python tests/test_agente_guarda.py', 'gh pr list', 'Get-ChildItem', ''):
    assert not bloquea(orden), orden

# De punta a punta: stdin JSON -> código 2 con motivo, o 0
def correr(datos):
    return subprocess.run([sys.executable, str(RAIZ / 'scripts' / 'agente' / 'guarda.py')], input=datos,
                          capture_output=True, text=True, encoding='utf-8', timeout=60)


r = correr(json.dumps({'tool_name': 'Bash', 'tool_input': {'command': 'gh pr ready 5'}}))
assert r.returncode == 2 and 'borrador' in r.stderr, (r.returncode, r.stderr)
r = correr(json.dumps({'tool_name': 'PowerShell', 'tool_input': {'command': 'git status'}}))
assert r.returncode == 0, r.stderr
r = correr('esto no es json')
assert r.returncode == 0, 'un fallo propio del hook no bloquea'

# La configuración real se lee y es válida
cfg = json.loads((RAIZ / 'config' / 'agente.json').read_text(encoding='utf-8'))
assert all(isinstance(n, int) for n in cfg['no_fusionar'])

print('ok test_agente_guarda')
