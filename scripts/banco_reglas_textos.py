"""Banco de reglas: los textos que el control devolvió a las IA, vueltos a pasar por las reglas de este árbol.

25/12: la regla «a qué lector» se puso sin probarla con textos reales y rechazó los mejores (16 de 92 en Meta). Antes de
poner o cambiar una regla se pasa por aquí, y su PR dice cuántos textos reales cambian de lado y enseña una muestra:

    python scripts/banco_reglas_textos.py                      # los de hoy
    python scripts/banco_reglas_textos.py --dias 3 --muestra 8

`reading-texts.py` apunta cada bloque devuelto en `.local/reading-texts/rechazos/AAAA-MM-DD.jsonl` (`apuntar_rechazos`).
Los que ahora pasan son los que la regla nueva recupera; los que siguen, lo que todavía cuesta un turno de corrección.
"""
import argparse
import collections
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def motivo_corto(error):
    return re.split(r'[:(«]', error, maxsplit=1)[0].strip()


def repasar(filas, payload_de, validar):
    """(recuperados, siguen): listas de (fila, motivos). `payload_de(id)` -> payload o None si el libro ya no está."""
    recuperados, siguen, vistos = [], [], set()
    for fila in filas:
        clave = (fila['id'], fila['bloque'].get('modulo'), fila['bloque'].get('texto'))
        if clave in vistos or not (p := payload_de(fila['id'])):
            continue
        vistos.add(clave)
        errores = validar(p, fila['bloque'])
        (siguen if errores else recuperados).append((fila, errores))
    return recuperados, siguen


def cargar(carpeta, dias):
    filas = []
    for f in sorted(Path(carpeta).glob('*.jsonl'))[-dias:]:
        for linea in f.read_text(encoding='utf-8').splitlines():
            try:
                filas.append(json.loads(linea))
            except ValueError:  # línea a medio escribir
                continue
    return filas


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--carpeta', default=r'C:/GIT/wt-textos-bucle/.local/reading-texts/rechazos')
    ap.add_argument('--dias', type=int, default=1)
    ap.add_argument('--muestra', type=int, default=4)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    spec = importlib.util.spec_from_file_location('reading_texts', ROOT / 'scripts/reading-texts.py')
    textos = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(textos)
    data = textos.catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    libros, guardados = {b['id']: b for b in data['libros']}, {}

    def payload_de(ident):
        if ident not in guardados:
            guardados[ident] = textos.payload(data, libros[ident]) if ident in libros else None
        return guardados[ident]

    def validar(p, bloque):
        return textos.errores_del_bloque(p, bloque)
    filas = cargar(args.carpeta, args.dias)
    recuperados, siguen = repasar(filas, payload_de, validar)
    print(f'{len(filas)} textos devueltos; con las reglas de este árbol pasarían {len(recuperados)} y {len(siguen)} siguen fuera')
    por_motivo = collections.defaultdict(list)
    for fila, errores in siguen:
        for e in errores:
            por_motivo[motivo_corto(e)].append((fila, e))
    for fila, _ in recuperados[-args.muestra:]:
        print(f"  RECUPERADO ({fila['motivo'][:80]}): {fila['bloque']['texto'][:300]}")
    for motivo, lista in sorted(por_motivo.items(), key=lambda x: -len(x[1])):
        print(f'\n{motivo}: {len(lista)}')
        for fila, e in lista[-args.muestra:]:
            print(f"  [{e[:120]}] {fila['bloque']['texto'][:300]}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
