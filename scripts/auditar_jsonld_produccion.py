#!/usr/bin/env python3
"""Auditoría del JSON-LD en producción (23/12/2026).

Descarga una muestra del sitemap de https://davidportodiaz.com (fichas de libro, autores, editoriales, géneros, páginas
fijas, herramientas), aplica `jsonld_reglas.errores_pagina`, compara los Book con el HTML visible (título, autor, ISBN,
precio, fecha) y comprueba que las URL propias de @id/url respondan 200. Escribe un resumen agrupado por código.

    python scripts/auditar_jsonld_produccion.py --dir <carpeta-temporal> [--muestra 150] [--json salida.json]
"""
from __future__ import annotations

import argparse
import html as htmllib
import json
import random
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jsonld_reglas  # noqa: E402

DOMAIN = 'https://davidportodiaz.com'
UA = 'Mozilla/5.0 (auditoria-jsonld)'
CUOTAS = [('libro', '/recomendaciones/libros/', 45), ('autor', '/recomendaciones/autores/', 25),
          ('editorial', '/recomendaciones/editoriales/', 15), ('categoria', '/recomendaciones/categorias/', 12),
          ('herramienta', '/herramientas/', 15), ('listado', '/recomendaciones/pagina/', 5)]


def get(url: str, metodo: str = 'GET') -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={'User-Agent': UA}, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, (r.read() if metodo == 'GET' else b'')
    except urllib.error.HTTPError as e:
        return e.code, b''
    except Exception:  # noqa: BLE001
        return 0, b''


def locs(xml: str) -> list[str]:
    return [htmllib.unescape(x) for x in re.findall(r'<loc>([^<]+)</loc>', xml)]


def muestra(n: int, semilla: int, factor: int = 1) -> list[tuple[str, str]]:
    hijos = locs(get(f'{DOMAIN}/sitemap.xml')[1].decode('utf-8'))
    urls: list[str] = []
    with ThreadPoolExecutor(8) as ex:
        for _, body in ex.map(get, hijos):
            urls += locs(body.decode('utf-8', 'replace'))
    rnd = random.Random(semilla)
    elegidas, usadas = [], set()
    for clase, prefijo, cuota in CUOTAS:
        grupo = [u for u in urls if urlsplit(u).path.startswith(prefijo) and urlsplit(u).path != prefijo]
        for u in rnd.sample(grupo, min(cuota * factor, len(grupo))):
            elegidas.append((clase, u))
            usadas.add(u)
    resto = [u for u in urls if u not in usadas and not any(urlsplit(u).path.startswith(p) and urlsplit(u).path != p
                                                            for _, p, _ in CUOTAS)]
    for u in rnd.sample(resto, min(max(n - len(elegidas), 0), len(resto))):
        elegidas.append(('fija', u))
    return elegidas


def urls_propias(textos: list[str]) -> set[str]:
    out = set()
    for t in textos:
        try:
            v = json.loads(t)
        except ValueError:
            continue
        for _, node in jsonld_reglas.nodos(v):
            for k in ('@id', 'url', 'item'):
                u = node.get(k)
                if isinstance(u, str) and u.startswith(DOMAIN):
                    p = urlsplit(u)
                    out.add(urlunsplit((p.scheme, p.netloc, p.path, p.query, '')))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--muestra', type=int, default=150)
    ap.add_argument('--semilla', type=int, default=20261223)
    ap.add_argument('--json')
    ap.add_argument('--factor', type=int, default=1, help='multiplica las cuotas por tipo de página')
    ap.add_argument('--sin-urls', action='store_true', help='no comprueba que las URL de @id/url respondan 200')
    args = ap.parse_args()
    carpeta = Path(args.dir)
    carpeta.mkdir(parents=True, exist_ok=True)
    elegidas = muestra(args.muestra, args.semilla, args.factor)
    with ThreadPoolExecutor(8) as ex:
        cuerpos = list(ex.map(lambda cu: get(cu[1]), elegidas))
    por_codigo: dict[str, list[str]] = defaultdict(list)
    clases = Counter()
    propias: set[str] = set()
    for (clase, url), (status, body) in zip(elegidas, cuerpos):
        clases[clase] += 1
        if status != 200:
            por_codigo['pagina-no-200'].append(f'{url} ({status})')
            continue
        html = body.decode('utf-8', 'replace')
        (carpeta / (re.sub(r'[^a-z0-9]+', '_', urlsplit(url).path.lower()).strip('_')[:120] + '.html')).write_text(html, encoding='utf-8')
        textos = jsonld_reglas.bloques(html)
        if not textos:
            por_codigo['sin-jsonld'].append(f'{url} [{clase}]')
        for cod, det in jsonld_reglas.errores_pagina(textos) + jsonld_reglas.paridad(html, jsonld_reglas.libros(textos, url)):
            por_codigo[cod].append(f'{url} [{clase}] {det}')
        propias |= urls_propias(textos)
    pagina_urls = {u for _, u in elegidas}
    revisar = [] if args.sin_urls else sorted(propias - pagina_urls)
    with ThreadPoolExecutor(8) as ex:
        estados = list(ex.map(lambda u: get(u, 'HEAD')[0], revisar))
    for u, st in zip(revisar, estados):
        if st != 200:
            por_codigo['url-jsonld-no-200'].append(f'{u} ({st})')
    resumen = {'paginas': len(elegidas), 'por_clase': dict(clases), 'urls_jsonld_revisadas': len(revisar),
               'errores': {k: {'n': len(v), 'paginas': len({x.split(' ')[0] for x in v}), 'ejemplos': v[:5]}
                           for k, v in sorted(por_codigo.items(), key=lambda kv: -len(kv[1]))}}
    print(f"{resumen['paginas']} páginas {dict(clases)}; {len(revisar)} URL de @id/url revisadas")
    for k, v in resumen['errores'].items():
        print(f"  {k}: {v['n']} en {v['paginas']} páginas | {v['ejemplos'][0][:200]}")
    if args.json:
        Path(args.json).write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding='utf-8')
    return 1 if por_codigo else 0


if __name__ == '__main__':
    raise SystemExit(main())
