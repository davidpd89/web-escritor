#!/usr/bin/env python3
"""ESLint sobre el JS público (assets/*.js) con eslint.config.mjs.

21/12: #2599 borró `apartReady` y dejó una asignación suelta que en modo estricto lanzaba ReferenceError y
rompía la búsqueda del catálogo; ningún contrato lo vio. Este paso lo corre la puerta previa (verificador tras
fusionar, solo si cambia JS) y el workflow js-lint.yml.

Sin node_modules/eslint (worktree sin `npm ci`) avisa y sale 0, salvo con --estricto (la CI).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def lista_ficheros() -> list[str]:
    """JS público (assets/*.js) y recorridos de QA (qa/**/*.mjs: 23/12, `s` sin declarar rompía recorrido-bugs-movil)."""
    rutas = [*(RAIZ / 'assets').glob('*.js'), *(RAIZ / 'qa').rglob('*.mjs')]
    return sorted(p.relative_to(RAIZ).as_posix() for p in rutas)


def main(argv: list[str] | None = None) -> int:
    estricto = '--estricto' in (argv if argv is not None else sys.argv[1:])
    bin_eslint = RAIZ / 'node_modules' / 'eslint' / 'bin' / 'eslint.js'
    node = shutil.which('node')
    if not bin_eslint.exists() or not node:
        print('[js-lint] sin node o sin node_modules/eslint (corre `npm ci`); no se comprueba.')
        return 1 if estricto else 0
    ficheros = lista_ficheros()
    # Capturada y reimpresa: heredando la salida, node en Windows la perdía al escribir a una tubería o un fichero.
    r = subprocess.run([node, str(bin_eslint), *ficheros], cwd=RAIZ, check=False, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    sys.stdout.write(r.stdout + r.stderr)
    if r.returncode:
        print('[js-lint] FALLA: variable sin declarar o sin usar en assets/*.js o qa/*.mjs (ver arriba). Una global de otro '
              'script se declara en eslint.config.mjs; lo demás se arregla en el código.')
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())
