#!/usr/bin/env python3
"""Sube `?v=N` de los assets versionados cuyo contenido cambió sin subir versión (03/12).

Una PR que toca assets/reading-catalogue.css queda roja en content-indexes («file content changed but ?v=36 was
not bumped») hasta que alguien cambia la versión en TRACKED_ASSETS y en las miles de páginas que la citan
(#1752, #1766). El criterio es el de scripts/check-asset-versions.py (versión registrada = actual y hash distinto):
aquí se pasa a N+1 en TRACKED_ASSETS y en todos los ficheros seguidos que citan `<asset>?v=N`, builders incluidos,
y se registra el hash nuevo. Lo demás (rebase sobre main, builders, comprobaciones) ya lo hace
scripts/rebase-regenerando.py; el workflow regenerar-pr.yml encadena los dos.
"""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHEQUEO = ROOT / 'scripts/check-asset-versions.py'


def versiones(chequeo=CHEQUEO):
    spec = importlib.util.spec_from_file_location('check_asset_versions', chequeo)
    assert spec and spec.loader, f'falta {chequeo}'
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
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
    return patron.sub(f'{asset}?v={nueva}', texto)


def subir_version(asset, version, root=ROOT, chequeo=CHEQUEO):
    """Sube la versión en los ficheros seguidos y en TRACKED_ASSETS. Devuelve la nueva o None si no es numérica."""
    if not version.isdigit():
        print(f'::warning::{asset}: versión «{version}» no numérica; súbela a mano')
        return None
    nueva = str(int(version) + 1)
    salida = subprocess.run(['git', 'grep', '-lzF', f'{asset}?v={version}'], cwd=root, capture_output=True,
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


def main():
    cambiados = assets_cambiados(versiones())
    for asset, version in cambiados:
        subir_version(asset, version)
    if not cambiados:
        print('Ningún asset versionado cambió sin subir versión')
        return 0
    # Módulo recién cargado: TRACKED_ASSETS ya trae las versiones nuevas y registra solo esas.
    return versiones().update_hashes()


if __name__ == '__main__':
    sys.exit(main())
