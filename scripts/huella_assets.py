#!/usr/bin/env python3
"""Huella de contenido de los assets en el artefacto publicado (ADR 0006, fase 1).

Cada referencia `<asset>.(css|js|mjs)?v=<lo que sea>` del dist que apunta a un fichero del propio dist pasa a
`?v=<sha256 del fichero>[:10]`. El `?v=N` que se sube a mano en el repo deja de decidir qué versión ve el
visitante: decide el contenido. Si un asset cita a otro (un JS que carga un CSS), su huella se calcula con la huella
del citado ya puesta, para que cambiar el CSS cambie también la del JS (orden topológico; un ciclo es un error).

Motivo (10/12/2026): dos PR que tocan assets chocaban siempre en los `?v=N` de HTML, generadores y
asset-version-hashes.json (#2075: 20 ficheros en conflicto solo por versiones). La fase 2 retira el bump manual.

Lo que no se resuelve a un fichero del dist (URL externa, asset inexistente, plantilla `?v=${…}`) se deja igual.
Es idempotente: aplicarlo dos veces da el mismo dist.

  python scripts/huella_assets.py --dist .preview-dist [--dry-run]
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

LARGO = 10
TEXTO = {'.html', '.htm', '.css', '.js', '.mjs', '.webmanifest'}
CITABLE = {'.css', '.js', '.mjs'}
# Ruta del asset (sin esquema: `//` o `http:` quedan fuera porque `:` no entra) + ?v= + valor literal.
REF_RE = re.compile(r'(?<![A-Za-z0-9_./~:-])(?P<ref>[A-Za-z0-9_./~-]*[A-Za-z0-9_-]\.(?:css|js|mjs))\?v=(?P<v>[A-Za-z0-9_.-]+)')


class CicloError(RuntimeError):
    pass


def _resolver(dist: Path, fichero: Path, ref: str, por_nombre: dict[str, Path | None]) -> Path | None:
    if ref.startswith('//'):
        return None
    if ref.startswith('/'):
        cand = dist / ref.lstrip('/')
    else:
        cand = fichero.parent / ref
    try:
        cand = cand.resolve()
        cand.relative_to(dist)
    except (OSError, ValueError):
        cand = None
    if cand is not None and cand.is_file():
        return cand
    if '/' not in ref:  # nombre suelto en un JS ('v1-shell.css?v=21'): solo si es único en el dist
        return por_nombre.get(ref)
    return None


def _indice_nombres(citables: list[Path]) -> dict[str, Path | None]:
    idx: dict[str, Path | None] = {}
    for p in citables:
        idx[p.name] = None if p.name in idx else p
    return idx


def aplicar(dist: Path, *, escribir: bool = True) -> dict:
    dist = dist.resolve()
    ficheros = [p for p in dist.rglob('*') if p.is_file() and p.suffix.lower() in TEXTO]
    citables = [p.resolve() for p in ficheros if p.suffix.lower() in CITABLE]
    por_nombre = _indice_nombres(citables)
    texto: dict[Path, str] = {}

    def leer(p: Path) -> str | None:
        if p not in texto:
            try:
                texto[p] = p.read_bytes().decode('utf-8')  # bytes: sin traducir finales de línea
            except UnicodeDecodeError:
                texto[p] = None  # binario con extensión de texto: no se toca
        return texto[p]

    huella: dict[Path, str] = {}
    en_curso: set[Path] = set()

    def reescribir(p: Path, contenido: str) -> tuple[str, int, list[str]]:
        cambios = 0
        sueltas: list[str] = []

        def sub(m: re.Match) -> str:
            nonlocal cambios
            destino = _resolver(dist, p, m.group('ref'), por_nombre)
            if destino is None:
                sueltas.append(m.group(0))
                return m.group(0)
            h = calcular(destino)
            if m.group('v') != h:
                cambios += 1
            return f"{m.group('ref')}?v={h}"
        return REF_RE.sub(sub, contenido), cambios, sueltas

    def calcular(p: Path) -> str:
        if p in huella:
            return huella[p]
        if p in en_curso:
            raise CicloError(f'ciclo de referencias entre assets: {p.relative_to(dist).as_posix()}')
        en_curso.add(p)
        contenido = leer(p)
        if contenido is None:
            datos = p.read_bytes()
        else:
            contenido, _, _ = reescribir(p, contenido)
            texto[p] = contenido
            datos = contenido.encode('utf-8')
        en_curso.discard(p)
        huella[p] = hashlib.sha256(datos).hexdigest()[:LARGO]
        return huella[p]

    resumen = {'ficheros': 0, 'referencias': 0, 'sin_resolver': 0, 'muestra_sin_resolver': []}
    pendientes: list[tuple[Path, str]] = []
    for p in ficheros:
        p = p.resolve()
        try:
            original = p.read_bytes().decode('utf-8')
        except UnicodeDecodeError:
            continue
        # reescribir es determinista con las huellas memorizadas: un asset ya calculado da el mismo texto
        nuevo, cambios, sueltas = reescribir(p, original)
        resumen['sin_resolver'] += len(sueltas)
        resumen['muestra_sin_resolver'] += [f'{p.relative_to(dist).as_posix()}: {s}' for s in sueltas]
        if nuevo != original:
            resumen['ficheros'] += 1
            resumen['referencias'] += cambios
            pendientes.append((p, nuevo))
    if escribir:  # al final: un ciclo (CicloError) no deja el dist a medio reescribir
        for p, nuevo in pendientes:
            p.write_bytes(nuevo.encode('utf-8'))
    resumen['muestra_sin_resolver'] = resumen['muestra_sin_resolver'][:10]
    resumen['assets'] = len(huella)
    return resumen


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--dist', type=Path, required=True)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args(argv)
    r = aplicar(args.dist, escribir=not args.dry_run)
    print(f"Huella de assets: {r['assets']} assets, {r['referencias']} referencias en {r['ficheros']} ficheros; "
          f"{r['sin_resolver']} sin resolver (se dejan igual)")
    for s in r['muestra_sin_resolver']:
        print('  ', s)
    return 0


if __name__ == '__main__':
    sys.exit(main())
