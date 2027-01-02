#!/usr/bin/env python3
"""Qué páginas dan clics a Amazon y a los programas de prueba, leído de GoatCounter.

script.js manda con cada clic la página donde se pulsó (como referente del evento) desde el 02/01/2027; antes se
guardaba de dónde llegó el lector («Google»). Aquí solo se cuentan los referentes que son una ruta propia.

  python scripts/clics_amazon_por_pagina.py [--dias 28] [--top 50] [--json salida.json]

Solo lee, y se queda en local: cuánto vende cada ficha no va al repositorio público.
"""
import argparse
import collections
import datetime as dt
import json
import sys
import time

import visibilidad as v


def paginas(refs):
    """{ruta: clics} de los referentes de un evento que son una ruta de la web."""
    out = collections.Counter()
    for r in refs:
        nombre = r.get('name') or ''
        if nombre.startswith('/'):
            out[nombre.rstrip('/') + '/'] += int(r['count'])
    return out


def _todo(ruta, clave, token, pedir, dormir):
    filas = []
    while True:
        r = pedir(f'{v.GOAT}{ruta}&limit=100&offset={len(filas)}', token)
        tanda = r.get(clave) or []
        filas += tanda
        dormir(0.3)  # la API admite 4 peticiones por segundo
        if not tanda or not r.get('more'):
            return filas


def _eventos(rango, token, pedir, dormir):
    """Eventos del periodo. `stats/hits` no admite offset: se excluye lo ya visto."""
    vistos, out = [], []
    while True:
        r = pedir(f'{v.GOAT}stats/hits?{rango}&limit=100' + (f'&exclude_paths={",".join(map(str, vistos))}' if vistos else ''), token)
        filas = r.get('hits') or []
        out += [h for h in filas if h.get('event')]
        vistos += [h['path_id'] for h in filas]
        dormir(0.3)
        # Los eventos de compra están entre lo más visto: con 500 rutas sobra y la dirección no crece sin fin.
        if not filas or not r.get('more') or len(vistos) >= 500:
            return out


def leer(a, b, token, pedir=v.pedir, dormir=time.sleep):
    """({página: {evento: clics}}, clics totales de los eventos, clics con página)."""
    rango = v._rango_goat(a, b)
    por_pagina, total = collections.defaultdict(collections.Counter), 0
    for h in _eventos(rango, token, pedir, dormir):
        if h['path'].startswith(('article-', 'ver-', 'visita-', 'leer-', 'seguir-')):
            continue
        total += int(h['count'])
        for ruta, n in paginas(_todo(f"stats/hits/{h['path_id']}?{rango}", 'refs', token, pedir, dormir)).items():
            por_pagina[ruta][h['path']] += n
    return por_pagina, total, sum(sum(c.values()) for c in por_pagina.values())


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--dias', type=int, default=28)
    p.add_argument('--top', type=int, default=50)
    p.add_argument('--json')
    args = p.parse_args(argv)
    import pulso
    token = pulso._env_local('GOATCOUNTER_TOKEN')
    if not token:
        sys.exit('sin GOATCOUNTER_TOKEN')
    b = dt.date.today() - dt.timedelta(days=1)
    a = b - dt.timedelta(days=args.dias - 1)
    datos, total, con_pagina = leer(a, b, token)
    orden = sorted(datos.items(), key=lambda x: (-sum(x[1].values()), x[0]))
    print(f'{a} a {b}: {total} clics, {con_pagina} con su página, en {len(orden)} páginas')
    for ruta, eventos in orden[:args.top]:
        print(f'{sum(eventos.values()):5} {ruta}  ' + ', '.join(f'{e} {n}' for e, n in eventos.most_common(3)))
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump({'desde': str(a), 'hasta': str(b), 'total': total, 'paginas': dict(orden)}, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
