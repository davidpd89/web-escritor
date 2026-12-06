#!/usr/bin/env python3
"""Chrome UX Report: cómo cargan las páginas para los lectores reales (Core Web Vitals de campo, 05/12).

Lighthouse mide una carga de laboratorio; CrUX da el percentil 75 de los usuarios de Chrome de los últimos 28 días.
Consulta el origen y las páginas fijas (las de gsc_rendimiento) en móvil y escritorio, y deja una tabla con LCP, INP,
CLS, FCP y TTFB y su categoría (buena / mejorable / mala).

Informativo: 404 en una URL es «sin tráfico suficiente en CrUX» y no es fallo. Sin clave sale con 0 y un aviso; una
clave sin la API habilitada (403) también avisa, con el enlace para habilitarla. Solo biblioteca estándar.

    CRUX_API_KEY=... python scripts/crux_campo.py [--salida crux.json]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from gsc_rendimiento import FIJAS, ORIGEN

API = 'https://chromeuxreport.googleapis.com/v1/records:queryRecord?key='
METRICAS = [('largest_contentful_paint', 'LCP', 'ms'), ('interaction_to_next_paint', 'INP', 'ms'),
            ('cumulative_layout_shift', 'CLS', ''), ('first_contentful_paint', 'FCP', 'ms'),
            ('experimental_time_to_first_byte', 'TTFB', 'ms')]
# Umbrales públicos de web.dev (bueno hasta, malo desde).
UMBRALES = {'LCP': (2500, 4000), 'INP': (200, 500), 'CLS': (0.1, 0.25), 'FCP': (1800, 3000), 'TTFB': (800, 1800)}
FACTORES = ['PHONE', 'DESKTOP']


def consultar(clave, cuerpo):
    req = Request(API + clave, data=json.dumps(cuerpo).encode('utf-8'), method='POST',
                  headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=60) as resp:  # noqa: S310  # skipcq: BAN-B310 - URL fija https de googleapis
        return json.load(resp)


def categoria(nombre, valor):
    if valor is None:
        return '—'
    bueno, malo = UMBRALES[nombre]
    return 'buena' if valor <= bueno else ('mala' if valor > malo else 'mejorable')


def resumir(registro):
    """{'LCP': 2100.0, ...} con el p75 de cada métrica presente."""
    metricas = (registro.get('record') or {}).get('metrics') or {}
    out = {}
    for clave, nombre, _ in METRICAS:
        p75 = ((metricas.get(clave) or {}).get('percentiles') or {}).get('p75')
        out[nombre] = float(p75) if p75 is not None else None
    return out


def medir(clave, objetivos):
    filas = []
    for etiqueta, cuerpo in objetivos:
        for factor in FACTORES:
            try:
                valores = resumir(consultar(clave, {**cuerpo, 'formFactor': factor}))
            except HTTPError as e:
                if e.code == 404:
                    filas.append({'objetivo': etiqueta, 'factor': factor, 'sin_datos': True})
                    continue
                raise
            filas.append({'objetivo': etiqueta, 'factor': factor, 'valores': valores})
    return filas


def _fmt(nombre, valor):
    if valor is None:
        return '—'
    texto = f'{valor:.2f}' if nombre == 'CLS' else f'{valor:.0f} ms'
    return f'{texto} ({categoria(nombre, valor)})'


def informe(filas):
    nombres = [n for _, n, _ in METRICAS]
    lineas = ['## Chrome UX Report (usuarios reales, p75 de 28 días)', '',
              '| Página | Dispositivo | ' + ' | '.join(nombres) + ' |', '|---|---|' + '---|' * len(nombres)]
    for f in filas:
        celdas = (['sin tráfico suficiente'] + [''] * (len(nombres) - 1) if f.get('sin_datos')
                  else [_fmt(n, f['valores'][n]) for n in nombres])
        lineas.append(f"| {f['objetivo']} | {f['factor']} | " + ' | '.join(celdas) + ' |')
    malas = [f"{f['objetivo']} {f['factor']} {n}" for f in filas if not f.get('sin_datos')
             for n in nombres if categoria(n, f['valores'][n]) == 'mala']
    if malas:
        lineas += ['', '**Métricas en zona mala:** ' + '; '.join(malas)]
    return '\n'.join(lineas) + '\n'


def avisar(texto):
    print(f'::warning::{texto}')
    resumen = os.environ.get('GITHUB_STEP_SUMMARY')
    if resumen:
        with open(resumen, 'a', encoding='utf-8') as f:
            f.write(f'## Chrome UX Report\n\n{texto}\n')


def motivo_403(cuerpo):
    """Qué arreglar según el `reason` de Google: un 403 no siempre es «API sin habilitar»."""
    if 'SERVICE_DISABLED' in cuerpo:
        return ('La Chrome UX Report API no está habilitada en el proyecto de la clave: habilitarla en '
                'https://console.cloud.google.com/apis/library/chromeuxreport.googleapis.com.')
    if 'API_KEY_SERVICE_BLOCKED' in cuerpo or 'ACCESS_DENIED' in cuerpo or 'PERMISSION_DENIED' in cuerpo:
        return ('La clave tiene restricciones que no incluyen la Chrome UX Report API: en '
                'https://console.cloud.google.com/apis/credentials, editar la clave → «Restricciones de API» → '
                'añadir «Chrome UX Report API» (o crear una clave restringida solo a ella).')
    return 'CrUX denegó el acceso (403) a la clave.'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--salida', type=Path, help='JSON con todo el detalle')
    args = ap.parse_args(argv)
    clave = (os.environ.get('CRUX_API_KEY') or '').strip()
    if not clave:
        avisar('Sin CRUX_API_KEY: no se consulta CrUX.')
        return 0
    objetivos = [('origen', {'origin': ORIGEN})] + [(p, {'url': ORIGEN + p}) for p in FIJAS]
    try:
        filas = medir(clave, objetivos)
    except HTTPError as e:
        cuerpo = e.read().decode('utf-8', 'replace')
        detalle = cuerpo[:300]
        if e.code == 403:
            avisar(motivo_403(cuerpo) + f' Respuesta: {detalle}')
            return 0
        print(f'CrUX respondió {e.code}: {detalle}', file=sys.stderr)
        return 1
    texto = informe(filas)
    print(texto)
    resumen = os.environ.get('GITHUB_STEP_SUMMARY')
    if resumen:
        with open(resumen, 'a', encoding='utf-8') as f:
            f.write(texto)
    if args.salida:
        salida = args.salida.resolve()
        if not salida.is_relative_to(Path.cwd().resolve()):
            print(f'--salida debe quedar dentro del directorio de trabajo: {salida}', file=sys.stderr)
            return 2
        salida.write_text(json.dumps(filas, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
