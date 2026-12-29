#!/usr/bin/env python3
"""Regenera por lotes las portadas tipográficas antiguas con el diseño crema A (scripts/portada_provisional.py).

  python scripts/regenerar_portadas_provisionales.py --contar
  python scripts/regenerar_portadas_provisionales.py --tam 75 --almacen DIR --url URL [--aplicar]

Una portada necesita regenerarse cuando el libro es provisional (`es_provisional`) y la huella registrada de su imagen
en el manifiesto no es la del render actual. Tras aplicar un lote la huella coincide, así que el libro deja de ser
candidato: repetir el comando sin argumentos nuevos toma el siguiente lote (sin estado aparte).

Sin --aplicar es un ensayo: solo cuenta y lista. Con --aplicar, por cada libro del lote:
  - la imagen y la miniatura nuevas se escriben en el almacén clonado en DIR con nombre versionado (`fresh_name`) y se
    dan de alta en el manifiesto (los objetos anteriores no se tocan: el almacén es de solo añadir y las URL inmutables);
  - `portada_local` del libro pasa a la ruta nueva (la ficha vieja de Telegram/OG sigue sirviendo la imagen antigua);
  - al final `flush` sube el almacén. Un fallo de subida devuelve las portadas al repo (ver reading_cover_store.flush).
La verificación de lo publicado (HTTP 200 y SHA-256) es de `scripts/almacen_portadas.py verificar` o del paso siguiente
del procedimiento (.ci/portadas-regeneracion-por-lotes.md).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import portada_provisional as pp  # noqa: E402
import reading_cover_store as store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LIBROS = 'data/reading-catalogue/libros'


def cargar_ficheros(root: Path) -> dict[Path, list[dict]]:
    return {p: json.loads(p.read_text(encoding='utf-8')) for p in sorted((root / LIBROS).glob('*.json'))}


def guardar(path: Path, libros: list[dict]) -> None:
    with path.open('w', encoding='utf-8', newline='\n') as f:  # LF también en Windows: el diff solo muestra los libros tocados
        f.write(json.dumps(libros, ensure_ascii=False, indent=2) + '\n')


def candidatos(ficheros: dict[Path, list[dict]], digests: dict[str, str], limite: int | None):
    """Genera (fichero, libro, imagen, miniatura) de cada provisional cuya huella registrada no es la del render actual."""
    encontrados = 0
    libros = sorted(((p, b) for p, bs in ficheros.items() for b in bs if pp.es_provisional(b) and b.get('portada_local')),
                    key=lambda x: str(x[1].get('isbn13') or x[1]['id']))
    for fichero, libro in libros:
        nombre = libro['portada_local'].rsplit('/', 1)[-1]
        imagen, mini, _ = pp.render(libro)
        if digests.get(nombre) == store.digest(imagen):
            continue
        yield fichero, libro, imagen, mini
        encontrados += 1
        if limite is not None and encontrados >= limite:
            return


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--contar', action='store_true', help='cuenta todos los candidatos y sale')
    ap.add_argument('--tam', type=int, default=75, help='portadas por lote (50-100)')
    ap.add_argument('--aplicar', action='store_true')
    ap.add_argument('--almacen', type=Path, help='clon local del almacén activo')
    ap.add_argument('--url', help='URL de Pages del almacén activo')
    args = ap.parse_args()

    ficheros = cargar_ficheros(ROOT)
    digests = store.load(ROOT)['sha256']
    if args.contar:
        total = sum(1 for _ in candidatos(ficheros, digests, None))
        print(f'candidatos: {total}')
        return 0
    lote = list(candidatos(ficheros, digests, args.tam))
    print(f'lote de {len(lote)} portadas')
    if not args.aplicar:
        for _, libro, _, _ in lote[:10]:
            print(' ', libro.get('isbn13'), libro['portada_local'], libro['titulo'][:50])
        return 0
    if not (args.almacen and args.url):
        ap.error('--aplicar necesita --almacen y --url')
    os.environ[store.STORE_DIR_ENV] = str(args.almacen)
    os.environ[store.STORE_URL_ENV] = args.url.rstrip('/')
    cambios, tocados = [], set()
    with store.lote(ROOT):
        for _, libro, imagen, mini in lote:
            nueva = store.fresh_name(libro['portada_local'], imagen)
            store.put(ROOT, nueva, imagen)
            store.put(ROOT, nueva.replace('.webp', '-320.webp'), mini)
    for fichero, libro, imagen, mini in lote:
        antes = libro['portada_local']
        nueva = store.fresh_name(antes, imagen)
        libro['portada_local'] = nueva
        libro['portada_ancho'], libro['portada_alto'] = pp.ANCHO, pp.ALTO
        tocados.add(fichero)
        cambios.append({'isbn13': libro.get('isbn13'), 'antes': antes, 'despues': nueva, 'sha256': store.digest(imagen)})
    publicados = store.flush(f'Portadas provisionales en diseño crema: lote de {len(lote)}', root=ROOT)
    # Lo que no llegó al almacén vuelve al repo y sale del manifiesto: solo se enlaza lo registrado o presente en disco.
    vigente = set(store.names(ROOT))
    for c in list(cambios):
        nombre = c['despues'].rsplit('/', 1)[-1]
        if nombre not in vigente and not (ROOT / c['despues'].lstrip('/')).is_file():
            raise SystemExit(f'Falta {nombre}: ni en el almacén ni en el repo; no se escribe ningún dato')
    for fichero in tocados:
        guardar(fichero, ficheros[fichero])
    print(f'aplicado: {len(cambios)} libros, {publicados} ficheros publicados en el almacén')
    print(json.dumps(cambios[:3], ensure_ascii=False))
    (ROOT / '.ci').mkdir(exist_ok=True)
    with (ROOT / '.ci' / 'portadas-lote-ultimo.json').open('w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(cambios, ensure_ascii=False, indent=1) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
