"""Compara en Google las fichas de libro con `Product` y las de control, antes y después de publicarlo.

    python scripts/medir_prueba_producto.py antes/gsc-rendimiento.json despues/gsc-rendimiento.json

Los dos ficheros son el artefacto `gsc-rendimiento` de gsc-sitemaps.yml. El reparto es el del constructor: sale del slug,
así que basta la dirección. Solo entran las páginas que Google enseñó en los dos periodos, para no comparar libros
distintos; lo que cuenta es cuánto cambia el CTR del grupo de prueba MENOS lo que cambia el de control. Las fichas sin
precio vigente (un 5 %) siguen como `Book` en ambos grupos: rebajan un poco la diferencia, no la inventan."""
from __future__ import annotations

import json
import sys
import zlib
from pathlib import Path
from urllib.parse import urlsplit


def en_prueba(slug):
    return zlib.crc32(slug.encode()) % 2 == 0


def fichas(informe):
    """{slug: (clics, impresiones, puesto × impresiones)}; las anclas suman a su ficha."""
    suma = {}
    for fila in informe.get('todas_las_paginas') or []:
        partes = urlsplit(fila['keys'][0]).path.strip('/').split('/')
        if len(partes) == 3 and partes[:2] == ['recomendaciones', 'libros']:
            c, i, p = suma.get(partes[2], (0, 0, 0))
            vistas = fila['impressions']
            suma[partes[2]] = (c + fila['clicks'], i + vistas, p + fila['position'] * vistas)
    return suma


def grupo(paginas, slugs):
    clics, vistas, puesto = (sum(paginas[s][n] for s in slugs) for n in range(3))
    return {'fichas': len(slugs), 'clics': clics, 'impresiones': vistas,
            'ctr': clics / vistas if vistas else 0, 'puesto': puesto / vistas if vistas else 0}


def comparar(antes, despues):
    a, d = fichas(antes), fichas(despues)
    comunes = a.keys() & d.keys()
    res = {}
    for nombre, prueba in (('producto', True), ('control', False)):
        slugs = [s for s in comunes if en_prueba(s) is prueba]
        res[nombre] = {'antes': grupo(a, slugs), 'despues': grupo(d, slugs)}
    cambio = {n: r['despues']['ctr'] - r['antes']['ctr'] for n, r in res.items()}
    res['efecto_ctr'] = cambio['producto'] - cambio['control']
    # Dos errores típicos de una proporción: por debajo, la diferencia es ruido.
    res['ruido'] = 2 * sum(g['ctr'] * (1 - g['ctr']) / g['impresiones'] for n in ('producto', 'control')
                           for g in res[n].values() if g['impresiones']) ** 0.5
    return res


def main(argv=None):
    rutas = sys.argv[1:] if argv is None else argv
    if len(rutas) != 2:
        print(__doc__)
        return 2
    res = comparar(*(json.loads(Path(r).read_text(encoding='utf-8')) for r in rutas))
    for nombre in ('producto', 'control'):
        for cuando, g in res[nombre].items():
            print(f"{nombre:9}{cuando:8}{g['fichas']:7} fichas {g['clics']:7} clics {g['impresiones']:9} impr. "
                  f"CTR {g['ctr']:.2%} puesto {g['puesto']:.1f}")
    veredicto = 'supera el ruido' if abs(res['efecto_ctr']) > res['ruido'] else 'no se distingue del ruido'
    print(f"Efecto en el CTR: {res['efecto_ctr'] * 100:+.3f} puntos (ruido ±{res['ruido'] * 100:.3f}): {veredicto}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
