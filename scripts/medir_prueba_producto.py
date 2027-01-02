"""Compara en Google las páginas de una prueba y las de control, antes y después de publicarla.

    python scripts/medir_prueba_producto.py antes/gsc-rendimiento.json despues/gsc-rendimiento.json [--prueba respuesta]

Pruebas: `producto` (la ficha se declara también `Product`; por defecto), `respuesta` (título y descripción dicen sinopsis y
edad) y `enlace` (las fichas de libro enlazan al autor por su nombre: se miran las páginas de autor y lo que cuenta es el
puesto). Usan bits distintos del mismo resumen del slug: cada una reparte por igual las mitades de la otra.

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


# Prueba → bit del resumen del slug; el mismo que en_prueba_producto, en_prueba_respuesta y en_prueba_enlace del constructor.
PRUEBAS = {'producto': 0, 'respuesta': 1, 'enlace': 2}
SECCION = {'enlace': 'autores'}  # las demás, sobre las fichas de libro


def en_prueba(slug, prueba='producto'):
    return (zlib.crc32(slug.encode()) >> PRUEBAS[prueba]) % 2 == 0


def fichas(informe, seccion='libros'):
    """{slug: (clics, impresiones, puesto × impresiones)}; las anclas suman a su ficha."""
    suma = {}
    for fila in informe.get('todas_las_paginas') or []:
        partes = urlsplit(fila['keys'][0]).path.strip('/').split('/')
        if len(partes) == 3 and partes[:2] == ['recomendaciones', seccion]:
            c, i, p = suma.get(partes[2], (0, 0, 0))
            vistas = fila['impressions']
            suma[partes[2]] = (c + fila['clicks'], i + vistas, p + fila['position'] * vistas)
    return suma


def grupo(paginas, slugs):
    clics, vistas, puesto = (sum(paginas[s][n] for s in slugs) for n in range(3))
    return {'fichas': len(slugs), 'clics': clics, 'impresiones': vistas,
            'ctr': clics / vistas if vistas else 0, 'puesto': puesto / vistas if vistas else 0}


def comparar(antes, despues, cual='producto'):
    a, d = (fichas(x, SECCION.get(cual, 'libros')) for x in (antes, despues))
    comunes = a.keys() & d.keys()
    res = {}
    for nombre, prueba in ((cual, True), ('control', False)):
        slugs = [s for s in comunes if en_prueba(s, cual) is prueba]
        res[nombre] = {'antes': grupo(a, slugs), 'despues': grupo(d, slugs)}
    cambio = {n: r['despues']['ctr'] - r['antes']['ctr'] for n, r in res.items()}
    # En negativo, sube en Google: el puesto 1 es el primero.
    subida = {n: r['despues']['puesto'] - r['antes']['puesto'] for n, r in res.items()}
    res['efecto_ctr'] = cambio[cual] - cambio['control']
    res['efecto_puesto'] = subida[cual] - subida['control']
    # Dos errores típicos de una proporción: por debajo, la diferencia es ruido.
    res['ruido'] = 2 * sum(g['ctr'] * (1 - g['ctr']) / g['impresiones'] for n in (cual, 'control')
                           for g in res[n].values() if g['impresiones']) ** 0.5
    return res


def main(argv=None):
    rutas = list(sys.argv[1:] if argv is None else argv)
    cual = 'producto'
    if '--prueba' in rutas[:-1]:
        i = rutas.index('--prueba')
        cual = rutas[i + 1]
        del rutas[i:i + 2]
    if len(rutas) != 2 or cual not in PRUEBAS:
        print(__doc__)
        return 2
    res = comparar(*(json.loads(Path(r).read_text(encoding='utf-8')) for r in rutas), cual)
    for nombre in (cual, 'control'):
        for cuando, g in res[nombre].items():
            print(f"{nombre:10}{cuando:8}{g['fichas']:7} fichas {g['clics']:7} clics {g['impresiones']:9} impr. "
                  f"CTR {g['ctr']:.2%} puesto {g['puesto']:.1f}")
    veredicto = 'supera el ruido' if abs(res['efecto_ctr']) > res['ruido'] else 'no se distingue del ruido'
    print(f"Efecto en el CTR: {res['efecto_ctr'] * 100:+.3f} puntos (ruido ±{res['ruido'] * 100:.3f}): {veredicto}")
    print(f"Efecto en el puesto: {res['efecto_puesto']:+.2f} (negativo = sube)")
    return 0


if __name__ == '__main__':
    sys.exit(main())
