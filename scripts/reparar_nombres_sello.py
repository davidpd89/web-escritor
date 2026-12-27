"""Corrige en los datos los nombres y grupos de sello con el mismo código que la carga (27/12).

La carga nocturna ya lo hace sola en `editoriales_desde_libros.procesar` (reparar_nombres, reparar_grupos y la cola por
ISBN de los libros con editorial solo de oficio), pero recorre toda la cola de sellos. Esto aplica solo esas piezas,
para dejar la corrección en una PR o rehacerla sobre un main más nuevo si la PR choca con una carga:

1. Libros sin enlace cuya editorial es solo oficio («Editorial»): cada uno a su sello según el registro de su ISBN
   en todostuslibros (con red; `--sin-red` lo salta). Un 403/429 corta la consulta y se guarda lo hecho.
2. `reparar_nombres`: fichas sin razón social, dominio ni cero pegado; fusiona las dadas de alta dos veces.
3. `reparar_grupos`: grupos sin rótulos («MiEditorial», «Normativa de seguridad - …»).

Uso: python scripts/reparar_nombres_sello.py [--raiz .] [--sin-red] [--pausa 2] [--escribir]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import editoriales_desde_libros as edl  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_catalogue_publishers import publisher_key  # noqa: E402


def corregir(root, consulta=None, today=None):
    """Aplica las reparaciones en memoria. Devuelve (catálogo, sellos, estadísticas)."""
    catalogue = catalogue_store.load(root / 'data/reading-catalogue.json')
    store = json.loads((root / 'data/reading-publishers.json').read_text(encoding='utf-8'))
    directory, names, slugs = edl.directory_entries(root)
    stats = {}
    if consulta is not None:
        solo_oficio = [b for b in catalogue['libros'] if b.get('editorial') and not edl.linked(b)
                       and not publisher_key(b['editorial'])]
        stats.update(edl.asignar(solo_oficio, store, directory, names, slugs, consulta, 1,
                                 today or date.today().isoformat()))
        stats['libros_solo_oficio'] = len(solo_oficio)
    stats['nombres_reparados'] = edl.reparar_nombres(store, catalogue['libros'], names)
    stats['grupos_reparados'] = edl.reparar_grupos(store)
    return catalogue, store, stats


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--raiz', type=Path, default=ROOT)
    parser.add_argument('--sin-red', action='store_true')
    parser.add_argument('--pausa', type=float, default=2.0, help='segundos entre peticiones a todostuslibros')
    parser.add_argument('--escribir', action='store_true')
    args = parser.parse_args(argv)
    root = args.raiz.resolve()
    consulta = None
    if not args.sin_red:
        from reading_ttl_source import consulta_ttl
        consulta = consulta_ttl(pausa=args.pausa)
    catalogue, store, stats = corregir(root, consulta)
    if args.escribir:
        (root / 'data/reading-publishers.json').write_text(
            json.dumps(store, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
        catalogue_store.save(root / 'data/reading-catalogue.json', catalogue)
    print(json.dumps({k: v for k, v in dict(stats).items() if v}, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
