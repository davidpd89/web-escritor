#!/usr/bin/env python3
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)
import rutas_publicas  # noqa: E402  (URL pública → fichero, como Workers)
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [
    re.compile(r'''\.href\s*=\s*['\"](/[^'\"]+)['\"]'''),
    re.compile(r'''(?:location\.assign|location\.replace|window\.open)\s*\(\s*['\"](/[^'\"]+)['\"]'''),
]
SKIP = ('/api/', '/cdn-cgi/')
names = arbol_publicado.check_output(['git', 'ls-files', '-z', '*.js', '*.mjs'], cwd=ROOT).decode().split('\0')
errors = []
checked = 0
for name in names:
    if not name or not (name == 'script.js' or name.startswith('assets/')):
        continue
    text = (ROOT / name).read_text(encoding='utf-8')
    for pattern in PATTERNS:
        for match in pattern.finditer(text):
            value = match.group(1)
            if value.startswith(SKIP) or '${' in value:
                continue
            path = unquote(urlsplit(value).path)
            if not path:
                continue
            checked += 1
            dest = rutas_publicas.fichero_de_ruta(ROOT, path)
            if not dest.is_file() and not path.endswith('/') and not Path(path).suffix:
                dest = ROOT / path.lstrip('/') / 'index.html'
            if not dest.is_file():
                errors.append(f'{name}: {value}')
assert checked > 0, 'No se inspeccionó ninguna navegación JS'
assert not errors, '\n'.join(errors)
print(f'PASS JavaScript navigation literals: {checked}')
