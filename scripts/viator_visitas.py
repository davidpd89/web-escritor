#!/usr/bin/env python3
"""Comprueba que las visitas de Viator del atlas (`data/atlas/visitas.json`) siguen a la venta.

Una visita retirada lleva a una página de error y pierde al lector y la comisión. Pregunta a la API de afiliados por cada
código de producto; con `--quitar` saca del fichero las retiradas y las páginas se quedan sin ese enlace. La clave está en
`.env.local` del ordenador (`VIATOR_API_KEY`), nunca en el repositorio. De Viator no se publica texto ni opiniones: sus
condiciones no dejan que los buscadores los indexen.

    python scripts/viator_visitas.py [--quitar]
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VISITAS = ROOT / 'data/atlas/visitas.json'
API = 'https://api.viator.com/partner'
ENV = (ROOT / '.env.local', Path('C:/GIT/web-escritor/.env.local'))


def clave():
    if valor := os.environ.get('VIATOR_API_KEY'):
        return valor
    for ruta in ENV:
        if ruta.exists() and (m := re.search(r'^VIATOR_API_KEY=(\S+)', ruta.read_text(encoding='utf-8'), re.M)):
            return m[1]
    raise SystemExit('Falta VIATOR_API_KEY en .env.local')


def codigo(url):
    """El código del producto: lo que va tras el destino («…/d562-5574BCNMOVIESHADOW»)."""
    m = re.search(r'/d\d+-([A-Za-z0-9]+)$', url)
    return m[1] if m else None


def estado(producto, key, abrir=urllib.request.urlopen, dormir=time.sleep):
    """«ACTIVE», «INACTIVE»…, «NO EXISTE» o None si no se ha podido saber: con la duda no se quita nada."""
    peticion = urllib.request.Request(f'{API}/products/{producto}', headers={
        'exp-api-key': key, 'Accept': 'application/json;version=2.0', 'Accept-Language': 'es-ES', 'User-Agent': 'catalogo-libros/1.0'})
    for _ in range(4):
        try:
            with abrir(peticion, timeout=60) as r:
                return json.load(r).get('status')
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return 'NO EXISTE'
            if exc.code != 429:
                return None
            espera = exc.headers.get('Retry-After') or ''
            dormir(int(espera) if espera.isdigit() else 15)
        except OSError:
            return None
    return None


def quitar(datos, claves):
    """El fichero sin esas visitas ni las páginas que se quedan vacías."""
    return {**datos, 'revisado': date.today().isoformat(),
            'visitas': {k: v for k, v in datos['visitas'].items() if k not in claves},
            'paginas': {p: r for p, ks in datos['paginas'].items() if (r := [k for k in ks if k not in claves])}}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--quitar', action='store_true')
    args = ap.parse_args()
    datos, key, retiradas, dudas = json.loads(VISITAS.read_text(encoding='utf-8')), clave(), set(), []
    for k, v in datos['visitas'].items():
        como = estado(codigo(v['url']), key)
        if como is None:
            dudas.append(k)
        elif como != 'ACTIVE':
            retiradas.add(k)
            print(f'{como}: {k} «{v["titulo"]}» en {", ".join(p for p, ks in datos["paginas"].items() if k in ks)}')
        time.sleep(1)
    print(f'{len(datos["visitas"])} visitas: {len(retiradas)} retiradas, {len(dudas)} sin respuesta')
    if args.quitar and retiradas:
        VISITAS.write_text(json.dumps(quitar(datos, retiradas), ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    return 1 if retiradas else 0


if __name__ == '__main__':
    raise SystemExit(main())
