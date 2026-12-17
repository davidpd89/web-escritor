#!/usr/bin/env python3
"""Sustituye en el catálogo el precio de socio de Audible por el público (reparar_en_origen.repara_precios).

Uso: python scripts/reparar_precio_socio_audible.py [--escribir]
Sin --escribir solo cuenta. La carga nocturna ya lo hace al entrar (reparar() recorre todos los libros); esto lo aplica
una vez al catálogo existente, sin tocar nada más de los libros.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
from reading_amazon_market import precio_de_socio_audible  # noqa: E402


def afectados(libro):
    return [o for o in libro.get('formatos_compra') or []
            if precio_de_socio_audible(o.get('formato'), o.get('precio_centimos'), o.get('precio_referencia_centimos'))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--escribir', action='store_true')
    args = ap.parse_args()
    ruta = ROOT / store.LEGACY
    datos = store.load(ruta)
    libros = [b for b in datos['libros'] if afectados(b)]
    for libro in libros:
        origen.repara_precios(libro, origen.Contexto())
    restantes = sum(1 for b in datos['libros'] if afectados(b))
    print(f'audiolibros con precio de socio: {len(libros)} libros reparados; quedan {restantes}')
    if args.escribir and libros:
        store.save(ruta, datos)
    return 1 if restantes else 0


if __name__ == '__main__':
    sys.exit(main())
