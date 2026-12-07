#!/usr/bin/env python3
"""CI-035 (auditoría 06/12): reconocer una PR cuyos cambios HTML son solo el `?v=N` de un asset compartido.

#1893 (Géneros en la barra de sección) cambió 2 assets y, por el cache-busting, 235 páginas: 234 solo pasaban de
el `?v=N` de `v1-shell.js` a `N+1`. Cada carpeta de páginas tiene su QA con filtro `paths`, así que la PR arrancó 62
workflows en cuatro segundos (48 en cola). Ninguna de esas páginas cambió su contenido: lo que cambió es el asset, y
el asset ya lo mide la QA común (navigation-menus-qa, section-context-parity-qa, los contratos de versiones) y
cualquier workflow que lo declare en sus `paths`.

`clasificar()` separa ese ruido página a página, con reglas estrictas (ante cualquier duda, `None` = nada es ruido
y cada workflow corre como siempre):

- solo es ruido una página que existe antes y después y cuyos hunks, línea a línea, son idénticos tras quitar el
  valor de `?v=` de los `/assets/…`; una página nueva, borrada o con cualquier otro cambio sigue en el diff;
- cada asset cuyo `?v=` cambia está en el diff y su versión nueva es la de `scripts/asset-version-hashes.json` de la
  PR, que también está en el diff (el manifiesto que check-asset-versions.py ata al hash del fichero);
- como mucho MAX_HTML páginas (descargar los blobs de una regeneración completa costaría más que lo que ahorra).

`efectivos()` devuelve entonces el diff sin esas páginas, y `dispara()` evalúa con él los filtros `paths` del propio
workflow: si sin el ruido el workflow no se habría disparado, su job pesado no arranca. No hay lista de rutas ni de
workflows: decide la declaración `paths` de cada uno, leída de la rama base.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import PurePosixPath

MAX_HTML = 1500
MANIFIESTO = 'scripts/asset-version-hashes.json'
_REF = re.compile(r'(/assets/[^"\'?\s<>]+)\?v=([^"\'&\s<>]+)')
_HUNK = re.compile(r'^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@')
_CABECERA_RARA = ('new file mode', 'deleted file mode', 'rename from', 'rename to', 'copy from', 'copy to',
                  'old mode', 'new mode', 'similarity index', 'dissimilarity index', 'Binary files', 'GIT binary patch')


def es_html(path: str) -> bool:
    return path.endswith(('.html', '.htm'))


def normalizar(linea: str) -> str:
    return _REF.sub(lambda m: m.group(1) + '?v=', linea)


def versiones(linea: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in _REF.finditer(linea)}


def parsear(diff: str) -> dict[str, list[tuple[list[str], list[str]]]] | None:
    """`git diff -U0` → {fichero: [(quitadas, añadidas) por hunk]}. None si aparece algo que no se sabe leer."""
    ficheros: dict[str, list[tuple[list[str], list[str]]]] = {}
    actual = hunk = None
    for linea in diff.splitlines():
        if linea.startswith('diff --git '):
            m = re.fullmatch(r'diff --git a/(.+) b/(.+)', linea)
            if not m or m.group(1) != m.group(2):
                return None
            actual, hunk = m.group(2), None
            ficheros[actual] = []
        elif actual is None:
            return None
        elif linea.startswith(_CABECERA_RARA):
            return None
        elif linea.startswith(('index ', '--- ', '+++ ')) and hunk is None:
            continue
        elif _HUNK.match(linea):
            hunk = ([], [])
            ficheros[actual].append(hunk)
        elif hunk is not None and linea.startswith('-'):
            hunk[0].append(linea[1:])
        elif hunk is not None and linea.startswith('+'):
            hunk[1].append(linea[1:])
        elif linea.startswith('\\ No newline'):
            continue
        else:
            return None
    return ficheros


def clasificar(estados: dict[str, str], diff_html: str, manifiesto: dict | None) -> dict | None:
    """{'assets': {ruta: (antes, después)}, 'paginas': [...]} si el diff HTML es solo cache-busting; si no, None.

    estados: {fichero: letra de `git diff --name-status`} de toda la PR. diff_html: `git diff -U0` de sus HTML.
    manifiesto: asset-version-hashes.json de la PR (None si no se pudo leer).
    """
    html = sorted(f for f in estados if es_html(f))
    if not html or len(html) > MAX_HTML or not isinstance(manifiesto, dict) or estados.get(MANIFIESTO) != 'M':
        return None
    hunks = parsear(diff_html)
    if hunks is None or sorted(hunks) != html:
        return None
    paginas, cambios = [], {}
    for f in html:
        # Una página nueva, borrada o con otro cambio sigue contando entera: solo es ruido la que únicamente sube ?v=.
        if estados[f] != 'M' or not hunks[f] or any(
                [normalizar(x) for x in q] != [normalizar(x) for x in a] for q, a in hunks[f]):
            continue
        propios = {}
        for quitadas, anadidas in hunks[f]:
            for q, a in zip(quitadas, anadidas):
                vq, va = versiones(q), versiones(a)
                if sorted(vq) != sorted(va):
                    return None
                for ruta, nueva in va.items():
                    if vq[ruta] != nueva:
                        propios.setdefault(ruta, set()).add((vq[ruta], nueva))
        if not propios:
            return None  # cambia y no es por versión (p. ej. espacios dentro de ?v=): no se sabe leer
        paginas.append(f)
        for ruta, pares in propios.items():
            cambios.setdefault(ruta, set()).update(pares)
    if not paginas:
        return None
    assets = {}
    for ruta, pares in cambios.items():
        fichero = ruta.lstrip('/')
        nuevas = {n for _, n in pares}
        entrada = manifiesto.get(PurePosixPath(fichero).relative_to('assets').as_posix())
        if (estados.get(fichero) != 'M' or len(nuevas) != 1 or not isinstance(entrada, dict)
                or str(entrada.get('version')) != next(iter(nuevas))):
            return None
        assets[fichero] = (','.join(sorted({v for v, _ in pares})), next(iter(nuevas)))
    return {'assets': assets, 'paginas': paginas}


def efectivos(estados: dict[str, str], clase: dict | None) -> list[str]:
    ruido = set(clase['paginas']) if clase else set()
    return [f for f in estados if f not in ruido]


# --- filtros `paths` de GitHub Actions -------------------------------------------------------------------------------

def glob_a_regex(patron: str) -> re.Pattern | None:
    """Sintaxis de filter pattern de Actions (`*`, `**`, `?`, `+`, `[...]`). None si no se sabe traducir."""
    i, partes = 0, []
    while i < len(patron):
        c = patron[i]
        if patron.startswith('**/', i):
            partes.append('(?:.*/)?')
            i += 3
            continue
        if patron.startswith('**', i):
            partes.append('.*')
            i += 2
            continue
        if c == '*':
            partes.append('[^/]*')
        elif c == '?':
            # En Actions `?` hace opcional el carácter anterior.
            if not partes:
                return None
            partes[-1] = f'(?:{partes[-1]})?'
        elif c == '+':
            if not partes:
                return None
            partes[-1] = f'(?:{partes[-1]})+'
        elif c == '[':
            fin = patron.find(']', i + 1)
            if fin < 0:
                return None
            partes.append(patron[i:fin + 1])
            i = fin + 1
            continue
        elif c == '\\' and i + 1 < len(patron):
            partes.append(re.escape(patron[i + 1]))
            i += 2
            continue
        else:
            partes.append(re.escape(c))
        i += 1
    try:
        return re.compile(''.join(partes) + r'\Z')
    except re.error:
        return None


def coincide(patrones: list[str], fichero: str) -> bool | None:
    """Regla de Actions: el último patrón que encaja decide (`!x` excluye). None si un patrón no se entiende."""
    dentro = False
    for p in patrones:
        negado = p.startswith('!')
        rx = glob_a_regex(p[1:] if negado else p)
        if rx is None:
            return None
        if rx.match(fichero):
            dentro = not negado
    return dentro


def dispara(filtro: dict | None, ficheros: list[str]) -> bool:
    """¿Habría disparado `on.pull_request` con estos ficheros? Ante la duda, sí."""
    if not isinstance(filtro, dict):
        return True
    paths, ignore = filtro.get('paths'), filtro.get('paths-ignore')
    if paths is None and ignore is None:
        return True
    if paths is not None:
        if not isinstance(paths, list):
            return True
        res = [coincide([str(p) for p in paths], f) for f in ficheros]
        return any(r is None or r for r in res)
    if not isinstance(ignore, list):
        return True
    res = [coincide([str(p) for p in ignore], f) for f in ficheros]
    return any(r is None or not r for r in res)


def filtro_pull_request(texto: str):
    """`on.pull_request` de un workflow (dict, o None = sin filtro). ValueError si no se sabe leer.

    PyYAML si está; si no (el python del runner puede no traerlo), un lector mínimo de la forma que usan los
    workflows del repo: `paths:` / `paths-ignore:` con una lista de `- 'patrón'` bajo `pull_request:`.
    """
    try:
        import yaml  # noqa: PLC0415
    except ImportError:
        return _filtro_sin_yaml(texto)
    try:
        datos = yaml.safe_load(texto) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f'YAML ilegible: {exc}') from exc
    on = datos.get(True, datos.get('on')) if isinstance(datos, dict) else None
    if isinstance(on, dict):
        return on.get('pull_request')
    return None


def _sin_comentario(linea: str) -> str:
    return re.sub(r'\s+#.*$', '', linea).rstrip()


def _filtro_sin_yaml(texto: str):
    lineas = [_sin_comentario(x) for x in texto.splitlines()]
    lineas = [x for x in lineas if x.strip() and not x.lstrip().startswith('#')]
    sangria = lambda x: len(x) - len(x.lstrip())  # noqa: E731
    i = next((k for k, x in enumerate(lineas) if re.fullmatch(r"(on|'on'|\"on\"):", x)), None)
    if i is None:
        raise ValueError('sin bloque on: legible')
    filtro, j = None, i + 1
    while j < len(lineas) and sangria(lineas[j]) > 0:
        x = lineas[j]
        if re.fullmatch(r'\s+pull_request:\s*(\{\})?', x):
            filtro, base = {}, sangria(x)
            j += 1
            clave = None
            while j < len(lineas) and sangria(lineas[j]) > base:
                y = lineas[j].strip()
                m = re.fullmatch(r'([\w-]+):\s*(.*)', y)
                if m and not y.startswith('-'):
                    clave = m.group(1)
                    if m.group(2) not in ('', '[]'):
                        if clave in ('paths', 'paths-ignore'):
                            raise ValueError(f'{clave} en línea: no soportado')
                    else:
                        filtro[clave] = [] if clave in ('paths', 'paths-ignore') else None
                elif y.startswith('- ') and clave in ('paths', 'paths-ignore'):
                    filtro[clave].append(y[2:].strip().strip('\'"'))
                j += 1
            continue
        j += 1
    return filtro


def git(raiz, *args: str) -> str:
    return subprocess.run(['git', *args], cwd=raiz, capture_output=True, text=True, check=True,
                          encoding='utf-8', errors='replace').stdout


def estados_git(raiz, rango: str) -> dict[str, str]:
    estados = {}
    for linea in git(raiz, 'diff', '--no-renames', '--name-status', rango).splitlines():
        letra, _, ruta = linea.partition('\t')
        if ruta:
            estados[ruta] = letra[:1]
    return estados
