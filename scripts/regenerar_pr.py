#!/usr/bin/env python3
"""Sube `?v=N` de los assets versionados cuyo contenido cambió sin subir versión (03/12).

Una PR que toca assets/reading-catalogue.css queda roja en content-indexes («file content changed but ?v=36 was
not bumped») hasta que alguien cambia la versión en TRACKED_ASSETS y en las miles de páginas que la citan
(#1752, #1766). El criterio es el de scripts/check-asset-versions.py (versión registrada = actual y hash distinto):
aquí se pasa a N+1 en TRACKED_ASSETS y en todos los ficheros seguidos que citan `<asset>?v=N`, builders incluidos,
y se registra el hash nuevo. Lo demás (rebase sobre main, builders, comprobaciones) ya lo hace
scripts/rebase-regenerando.py; el workflow regenerar-pr.yml encadena los dos.
"""
import argparse
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHEQUEO = ROOT / 'scripts/check-asset-versions.py'
GIT = shutil.which('git') or 'git'
MAX_RONDAS = 20


def versiones(chequeo=CHEQUEO):
    """Carga check-asset-versions.py desde el fuente, nunca desde __pycache__.

    Con SourceFileLoader, reescribir `"x": "1"` → `"x": "2"` en el mismo segundo deja tamaño y fecha iguales y se
    reutiliza el .pyc de la carga anterior con las versiones viejas (Codex #1768).
    """
    chequeo = Path(chequeo)
    if not chequeo.is_file():
        raise SystemExit(f'falta {chequeo}')
    mod = types.ModuleType('check_asset_versions')
    mod.__file__ = str(chequeo)
    exec(compile(chequeo.read_text(encoding='utf-8'), str(chequeo), 'exec'), mod.__dict__)  # noqa: S102  # skipcq: PYL-W0122 -- fichero propio del repo; exec evita el .pyc viejo
    return mod


def assets_cambiados(mod):
    """[(asset, versión)] cuya versión registrada es la actual pero cuyo contenido ya no coincide con el hash."""
    lock = mod.load_hash_lock()
    cambiados = []
    for asset, version in mod.TRACKED_ASSETS.items():
        ruta = mod.resolve_asset_path(asset)
        registrado = lock.get(asset) or {}
        if ruta and registrado.get('version') == version and registrado.get('sha256') != mod.sha256_of(ruta):
            cambiados.append((asset, version))
    return cambiados


def sustituir(texto, asset, version, nueva):
    """`<asset>?v=N` → `<asset>?v=N+1` sin tocar otro asset con el mismo final ni `?v=N0`."""
    patron = re.compile(r'(?<![\w.-])' + re.escape(f'{asset}?v={version}') + r'(?![\w.-])')
    return patron.sub(lambda _m: f'{asset}?v={nueva}', texto)


def siguiente_version(version):
    """`36` → `37`; `202610-launch-33` → `202610-launch-34` (se sube el número final, conservando sus ceros)."""
    m = re.fullmatch(r'(.*?)(\d+)', version)
    if not m:
        return None
    numero = m.group(2)
    return m.group(1) + str(int(numero) + 1).zfill(len(numero))


def subir_version(asset, version, root=ROOT, chequeo=CHEQUEO):
    """Sube la versión en los ficheros seguidos y en TRACKED_ASSETS. Devuelve la nueva.

    06/12 (#1859): la versión de script.js (`202610-launch-NN`) no era «numérica», se avisaba y se devolvía None; el asset seguía
    cambiado y regenerar() daba 20 rondas para acabar en «no convergen». Sin número final se para aquí, con el motivo.
    """
    nueva = siguiente_version(version)
    if nueva is None:
        raise SystemExit(f'{asset}: versión «{version}» sin número final que subir; ponle uno en TRACKED_ASSETS')
    # tests/ fuera: sus fixtures citan versiones fijas a propósito y subirlas rompe el test (04/12, #1789).
    salida = subprocess.run([GIT, 'grep', '-lzF', f'{asset}?v={version}', '--', '.', ':(exclude)tests/'], cwd=root, capture_output=True,
                            text=True, encoding='utf-8', check=False).stdout
    tocados = 0
    for nombre in filter(None, salida.split('\0')):
        ruta = Path(root) / nombre
        if ruta.resolve() == Path(chequeo).resolve():
            continue
        texto = ruta.read_text(encoding='utf-8')
        nuevo = sustituir(texto, asset, version, nueva)
        if nuevo != texto:
            ruta.write_text(nuevo, encoding='utf-8', newline='')
            tocados += 1
    texto = Path(chequeo).read_text(encoding='utf-8')
    entrada = re.compile(r'("' + re.escape(asset) + r'"\s*:\s*")' + re.escape(version) + '"')
    if not entrada.search(texto):
        raise SystemExit(f'{asset}: no encuentro su entrada en TRACKED_ASSETS')
    Path(chequeo).write_text(entrada.sub(lambda m: m.group(1) + nueva + '"', texto, count=1),
                             encoding='utf-8', newline='')
    print(f'{asset}: ?v={version} → ?v={nueva} ({tocados} ficheros)')
    return nueva


def detectar(chequeo):
    return assets_cambiados(versiones(chequeo))


def regenerar(root=ROOT, detectar=detectar, subir=subir_version):
    """Sube versiones hasta que no quede asset cambiado sin subir. Devuelve los assets subidos.

    Subir `core.mjs` reescribe `core.mjs?v=N` dentro de los assets que lo importan, que pasan a estar cambiados
    con su versión de siempre: hacen falta más rondas (Codex #1768). Un asset ya subido no vuelve a salir, porque
    su versión registrada en el lock es la vieja.
    """
    chequeo = Path(root) / 'scripts/check-asset-versions.py'
    subidos = []
    for _ in range(MAX_RONDAS):
        cambiados = detectar(chequeo)
        if not cambiados:
            return subidos
        for asset, version in cambiados:
            subir(asset, version, root=root, chequeo=chequeo)
            subidos.append(asset)
    raise SystemExit(f'las versiones no convergen tras {MAX_RONDAS} rondas: {subidos}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # El workflow ejecuta la copia de main sobre la rama de la PR, que puede no tener este script (Codex #1768).
    ap.add_argument('--raiz', type=Path, default=ROOT, help='checkout donde subir versiones')
    raiz = ap.parse_args(argv).raiz.resolve()
    # «→» en la consola cp1252 de Windows con la salida redirigida: UnicodeEncodeError (puerta previa 07/12).
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding='utf-8', errors='replace')
    # ADR 0006 fase 2 (16/12/2026): ya no se suben versiones. El ?v= del repo queda fijo y el publicado es la huella
    # del contenido (scripts/huella_assets.py); subirlo aquí era lo que hacía chocar a las PR entre sí.
    print('Versiones congeladas (ADR 0006 fase 2): no se sube ningún ?v=')
    return 0


if __name__ == '__main__':
    sys.exit(main())
