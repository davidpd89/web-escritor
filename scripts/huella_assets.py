#!/usr/bin/env python3
"""Huella de contenido de los assets en el artefacto publicado (ADR 0006, fase 1).

Cada referencia `<asset>.(css|js|mjs)?v=<lo que sea>` del dist que apunta a un fichero del propio dist pasa a
`?v=<sha256 del fichero>[:10]`. El `?v=N` que se sube a mano en el repo deja de decidir qué versión ve el
visitante: decide el contenido. Si un asset cita a otro (un JS que carga un CSS), su huella se calcula con la huella
del citado ya puesta, para que cambiar el CSS cambie también la del JS (orden topológico; un ciclo es un error).

Motivo (10/12/2026): dos PR que tocan assets chocaban siempre en los `?v=N` de HTML, generadores y
asset-version-hashes.json (#2075: 20 ficheros en conflicto solo por versiones). La fase 2 retira el bump manual.

A los sprites de iconos (`<use href="….svg#id">`) se les añade el `?v=` aunque en el repo no lo lleven.

Lo que no se resuelve a un fichero del dist (URL externa, asset inexistente, plantilla `?v=${…}`) se deja igual.
Es idempotente: aplicarlo dos veces da el mismo dist.

  python scripts/huella_assets.py --dist .preview-dist [--dry-run]
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import re
import sys
from pathlib import Path

LARGO = 10
TEXTO = {'.html', '.htm', '.css', '.js', '.mjs', '.webmanifest'}
CITABLE = {'.css', '.js', '.mjs'}
# Ruta del asset (sin esquema: `//` o `http:` quedan fuera porque `:` no entra) + ?v= + valor literal.
# Los bordes cortan en cualquier carácter de ruta (\w es Unicode, % de escapes, $ { + de plantillas): sin ellos
# `niño.js?v=1` casaba `o.js?v=1` y `?v=1${x}` se quedaba en `?v=1` (crítica GPT High 10/12/2026).
# Se busca primero `?v=`, que es raro, y desde ahí la ruta hacia atrás: empezar por la ruta probaba cada letra de 2 GB
# de HTML (74 s frente a 5, 24/12). La ruta es la tira más larga de caracteres de ruta que acaba en `?v=`.
VERSION_RE = re.compile(r'\?v=(?P<v>[A-Za-z0-9_.-]+)(?![\w.%$+{-])')
RUTA = frozenset('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_./~-')
ASSET_RE = re.compile(r'[A-Za-z0-9_./~-]*[A-Za-z0-9_-]\.(?:css|js|mjs)')
ANTES_RE = re.compile(r'[\w./~:%-]')
# Sprites (`<use href="/assets/iconos.svg#id">`): van sin `?v=` en el repo y se les pone aquí. Sin él, quien guardaba
# el sprite anterior no encontraba un icono nuevo y el botón salía vacío (WhatsApp, 01/01/2027).
SPRITE_RE = re.compile(r'<use\s+(?:xlink:)?href="(?P<ref>[A-Za-z0-9_./~-]+\.svg)(?:\?v=(?P<v>[A-Za-z0-9_.-]+))?(?=#)')


def citas(texto: str):
    """(inicio, fin, ref, v) de cada cita a un asset, en orden. `v` es None en un sprite que aún no lleva versión."""
    sprites = ((m.start('ref'), m.end(), m['ref'], m['v']) for m in SPRITE_RE.finditer(texto))
    return heapq.merge(_citas_con_version(texto), sprites)


def _citas_con_version(texto: str):
    hasta = 0
    for m in VERSION_RE.finditer(texto):
        ini = m.start()
        while ini > hasta and texto[ini - 1] in RUTA:
            ini -= 1
        if ASSET_RE.fullmatch(texto, ini, m.start()) and not (ini and ANTES_RE.match(texto[ini - 1])):
            yield ini, m.end(), texto[ini:m.start()], m['v']
            hasta = m.end()


class CicloError(RuntimeError):
    pass


def _resolver(dist: Path, fichero: Path, ref: str) -> Path | None:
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
    # Solo lo que el navegador resolvería desde este fichero; un nombre suelto que no existe
    # junto al fichero queda sin resolver (no se adivina por nombre único en el dist).
    return cand if cand is not None and cand.is_file() else None


def aplicar(dist: Path, *, escribir: bool = True) -> dict:
    dist = dist.resolve()
    ficheros = [p for p in dist.rglob('*') if p.is_file() and p.suffix.lower() in TEXTO]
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
    # El dist no cambia mientras se calcula y casi todas las páginas citan los mismos assets con ruta absoluta:
    # resolver cada cita en el disco eran 860.280 `resolve()` para 132 assets, casi 4 min por construcción (24/12).
    resueltos: dict[tuple[Path | None, str], Path | None] = {}

    def resolver(p: Path, ref: str) -> Path | None:
        clave = (None if ref.startswith('/') else p.parent, ref)
        if clave not in resueltos:
            resueltos[clave] = _resolver(dist, p, ref)
        return resueltos[clave]

    def reescribir(p: Path, contenido: str) -> tuple[str, int, list[str]]:
        cambios = 0
        sueltas: list[str] = []

        partes: list[str] = []
        hasta = 0
        for ini, fin, ref, v in citas(contenido):
            destino = resolver(p, ref)
            if destino is None:
                sueltas.append(contenido[ini:fin])
                continue
            h = calcular(destino)
            if v != h:
                cambios += 1
                partes += (contenido[hasta:ini], ref, '?v=', h)
                hasta = fin
        return (''.join((*partes, contenido[hasta:])) if partes else contenido), cambios, sueltas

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
