#!/usr/bin/env python3
"""Grupos de medición SEO por obra (D4, tarea 0, 23/12/2026): tratamiento o control con un hash estable.

Los cambios de las fichas (retirar módulos sin evidencia, resúmenes propios…) se despliegan por fases (10, 25, 50 y
100 %) y se miden frente a un control que nunca cambia (.ci/posicionamiento-d4-2026-12-23.md). Para que la medida
valga:
- Todas las ediciones de una obra caen en el mismo grupo: la obra es el `work_id` de `data/reading-works.json` (el
  que el builder publica como `exampleOfWork`) y, si la ficha no está en ninguna obra, la propia ficha.
- El grupo sale de un hash del id de obra con una sal fija: no cambia entre ejecuciones, máquinas ni versiones de
  Python (nada de `hash()`), ni al publicar o retirar otras fichas.
- El control (cubos 0-19, el 20 % de las obras) no recibe nunca un tratamiento. Una fase del N % trata el N % de las
  obras restantes, siempre los mismos cubos más los nuevos: subir de fase no saca a nadie del tratamiento.

Límite conocido: si una ficha suelta entra después en una obra del registro, pasa a tener el grupo de la obra.

Informe semanal: clics, impresiones y CTR de Search Console clásico y de las funciones de IA (`generativeAi`) por
grupo, a partir del JSON de `scripts/gsc_rendimiento.py --salida` (lo genera cada lunes gsc-sitemaps.yml).

    python scripts/seo_grupos.py --gsc gsc-rendimiento.json [--fase 10] [--salida informe.md]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKS_PATH = 'data/reading-works.json'
SAL = 'seo-d4-2026-12'  # cambiarla reparte de nuevo todas las obras: no se toca mientras dure el experimento
CUBOS = 100
CONTROL = 20  # cubos [0, CONTROL): control estable
FASES = (10, 25, 50, 100)
FASE = 10  # fase vigente: la sube la tarea que despliega el tratamiento, nunca este script
GRUPOS = ('tratamiento', 'control', 'resto')
ISBN_URL = re.compile(r'(97[89]\d{10})/?(?:[?#].*)?$')


def ediciones_de_obra(root=ROOT, path=None):
    """id de ficha → work_id del registro de obras (todas, verificadas y probables: agrupar de más no sesga)."""
    path = path or root / WORKS_PATH
    if not path.exists():
        return {}
    return dict(json.loads(path.read_text(encoding='utf-8')).get('ediciones') or {})


def obra(libro_id, ediciones):
    return ediciones.get(libro_id) or libro_id


def cubo(id_obra):
    return int(hashlib.sha256(f'{SAL}:{id_obra}'.encode('utf-8')).hexdigest()[:12], 16) % CUBOS


def grupo(id_obra, fase=FASE):
    """'control', 'tratamiento' o 'resto' (aún sin tratar en esta fase) de una obra."""
    if not 0 <= fase <= 100:
        raise ValueError(f'fase fuera de rango: {fase}')
    c = cubo(id_obra)
    if c < CONTROL:
        return 'control'
    return 'tratamiento' if c - CONTROL < (CUBOS - CONTROL) * fase / 100 else 'resto'


def grupo_libro(libro_id, ediciones, fase=FASE):
    return grupo(obra(libro_id, ediciones), fase)


def asignar(libro_ids, ediciones, fase=FASE):
    return {i: grupo_libro(i, ediciones, fase) for i in libro_ids}


def libro_de_url(u):
    """Id de ficha (isbn-<ISBN-13>) de una URL de ficha, o None si la URL no es de un libro."""
    m = ISBN_URL.search(u) if '/recomendaciones/libros/' in u else None
    return 'isbn-' + m.group(1) if m else None


def sumar(filas, ediciones, fase=FASE):
    """Clics e impresiones por grupo de las filas (por página) de la API de Search Analytics."""
    out = {g: {'paginas': 0, 'clics': 0, 'impresiones': 0} for g in GRUPOS}
    for f in filas or ():
        libro = libro_de_url(f['keys'][0])
        if not libro:
            continue
        x = out[grupo_libro(libro, ediciones, fase)]
        x['paginas'] += 1
        x['clics'] += int(f.get('clicks') or 0)
        x['impresiones'] += int(f.get('impressions') or 0)
    for x in out.values():
        x['ctr'] = x['clics'] / x['impresiones'] if x['impresiones'] else 0.0
    return out


def informe(gsc, ediciones, fase=FASE, fichas=None):
    """Markdown con GSC clásico y generativeAi por grupo. `fichas`: ids publicados, para normalizar por ficha."""
    lineas = [f"## Grupos de medición SEO (fase {fase} %, {gsc.get('desde')} a {gsc.get('hasta')})", '']
    por_grupo = defaultdict(int)
    for i in fichas or ():
        por_grupo[grupo_libro(i, ediciones, fase)] += 1
    ia = gsc.get('ia') or {}
    fuentes = [('Búsqueda clásica', gsc.get('todas_las_paginas')),
               ('Funciones de IA (generativeAi)', ia.get('todas_las_paginas') or ia.get('paginas'))]
    for nombre, filas in fuentes:
        if filas is None:
            lineas += [f'{nombre}: sin datos en este informe.', '']
            continue
        if nombre.startswith('Funciones') and not ia.get('todas_las_paginas'):
            nombre += f' (solo las {len(filas)} primeras páginas)'
        datos = sumar(filas, ediciones, fase)
        lineas += [f'### {nombre}', '', '| Grupo | Fichas publicadas | Páginas con impresiones | Clics | Impresiones | CTR | Clics por 1.000 fichas |',
                   '|---|---|---|---|---|---|---|']
        for g in GRUPOS:
            x, n = datos[g], por_grupo.get(g, 0)
            por_mil = f"{1000 * x['clics'] / n:.1f}" if n else '—'
            lineas.append(f"| {g} | {n or '—'} | {x['paginas']} | {x['clics']} | {x['impresiones']} | {x['ctr']:.2%} | {por_mil} |")
        lineas.append('')
    return '\n'.join(lineas)


def fichas_publicadas(root=ROOT):
    """Ids publicados del catálogo, o None si el checkout no lo trae (gsc-sitemaps.yml solo baja scripts/)."""
    sys.path.insert(0, str(root / 'scripts'))
    try:
        import reading_catalogue_store as store  # noqa: PLC0415
        path = root / 'data' / 'reading-catalogue.json'
        if not store.exists(path):
            return None
        return [b['id'] for b in store.load(path)['libros'] if b.get('estado') == 'publicado']
    except (ImportError, OSError):
        return None


def ruta_cli(valor):
    """Ruta de argv acotada al repo, a la carpeta temporal o a RUNNER_TEMP (Sonar S8707, patrón de #2455)."""
    ruta = (ROOT / valor).resolve()  # una ruta absoluta sustituye a ROOT; se valida abajo
    for base in (ROOT, tempfile.gettempdir(), os.environ.get('RUNNER_TEMP')):
        if base and ruta.is_relative_to(Path(base).resolve()):
            return ruta
    raise SystemExit(f'ruta fuera del repo y de la carpeta temporal: {valor}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--gsc', required=True, help='JSON de scripts/gsc_rendimiento.py --salida')
    ap.add_argument('--obras', help=f'registro de obras (por defecto {WORKS_PATH})')
    ap.add_argument('--fase', type=int, default=FASE, choices=(0, *FASES))
    ap.add_argument('--salida', help='Markdown del informe')
    ap.add_argument('--sin-catalogo', action='store_true', help='no leer el catálogo (sin normalizar por ficha)')
    args = ap.parse_args(argv)
    gsc = ruta_cli(args.gsc)
    if gsc.exists():
        generar(gsc, args)
    else:
        print(f'No existe {gsc}: sin informe de grupos', file=sys.stderr)
    return 0


def generar(gsc, args):
    ediciones = ediciones_de_obra(path=ruta_cli(args.obras) if args.obras else None)
    fichas = None if args.sin_catalogo else fichas_publicadas()
    texto = informe(json.loads(gsc.read_text(encoding='utf-8')), ediciones, args.fase, fichas)
    print(texto)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write(texto + '\n')
    if args.salida:
        ruta_cli(args.salida).write_text(texto + '\n', encoding='utf-8')

if __name__ == '__main__':
    sys.exit(main())
