#!/usr/bin/env python3
"""Search Console: consultas, páginas, oportunidades e indexación de una muestra (05/12).

Complementa a gsc_sitemaps.py con lo que dice qué hacer después:
- Rendimiento de los últimos 28 días (Search Analytics): totales, consultas y páginas con más clics.
- Oportunidades: consultas en posición 5-20 con impresiones, donde subir unos puestos trae clics.
- Indexación (URL Inspection) de una muestra del sitemap: estado de cobertura por URL y recuento por estado.
- Funciones de IA de Google (AI Overviews, AI Mode): `scope: generativeAi` de Search Analytics (12/2026). Da clics,
  impresiones y CTR por página, sin posición ni consultas. Si la API no lo acepta, se avisa y el resto sigue.

Informativo: sale con 0 aunque haya páginas sin indexar; solo un fallo de la API sale con 1 para que se vea. Deja
el resumen en GITHUB_STEP_SUMMARY y el detalle en JSON (--salida). Solo biblioteca estándar.

    GSC_TOKEN=... python scripts/gsc_rendimiento.py [--muestra 40] [--salida gsc.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import sys
import xml.etree.ElementTree as ET  # skipcq: BAN-B405 - solo lee sitemap-*.xml generados por el propio repo
from collections import Counter
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

SITE = 'sc-domain:davidportodiaz.com'
ORIGEN = 'https://davidportodiaz.com'
API = 'https://www.googleapis.com/webmasters/v3/sites/'
INSPECCION = 'https://searchconsole.googleapis.com/v1/urlInspection/index:inspect'
ROOT = Path(__file__).resolve().parents[1]
NS = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}  # NOSONAR - nombre de espacio XML, no se descarga
# Siempre se inspeccionan: la portada y las entradas de cada sección (si caen, cae todo lo de debajo).
FIJAS = ['/', '/recomendaciones/', '/editoriales/', '/libros/samuel-entre-mundos/', '/las-manecillas-del-recuerdo/',
         '/recomendaciones/autores/']


def llamar(metodo, url, token, cuerpo=None):
    datos = json.dumps(cuerpo).encode('utf-8') if cuerpo is not None else None
    cabeceras = {'Authorization': 'Bearer ' + token}
    if datos is not None:
        cabeceras['Content-Type'] = 'application/json'
    req = Request(url, data=datos, method=metodo, headers=cabeceras)
    with urlopen(req, timeout=60) as resp:  # noqa: S310  # skipcq: BAN-B310 - URL fija https de googleapis
        texto = resp.read()
    return json.loads(texto) if texto.strip() else {}


def consultar(token, inicio, fin, dimensiones, filas=250, alcance=None):
    url = API + quote(SITE, safe='') + '/searchAnalytics/query'
    cuerpo = {'startDate': inicio, 'endDate': fin, 'dimensions': dimensiones, 'rowLimit': filas, 'dataState': 'all'}
    if alcance:
        cuerpo.update(type='web', scope=alcance)
    return llamar('POST', url, token, cuerpo).get('rows') or []


def todas_las_paginas(token, inicio, fin, lote=25000, dimensiones=('page',), alcance=None):
    """Todas las páginas con impresiones (la API pagina con startRow): con 250 no se podía comparar un grupo de
    fichas con otro ni ordenar la carga de sinopsis por demanda (11/12/2026). Con ('query', 'page') se ve qué URL
    compite con cuál por la misma búsqueda."""
    url = API + quote(SITE, safe='') + '/searchAnalytics/query'
    filas = []
    while True:
        cuerpo = {'startDate': inicio, 'endDate': fin, 'dimensions': list(dimensiones), 'rowLimit': lote,
                  'startRow': len(filas), 'dataState': 'all'}
        if alcance:
            cuerpo.update(type='web', scope=alcance)
        tanda = llamar('POST', url, token, cuerpo).get('rows') or []
        filas += tanda
        if len(tanda) < lote:
            return filas


def rendimiento_ia(token, inicio, fin):
    """Totales y páginas en las funciones de IA de Google; None si la API no lo da (no tumba el informe)."""
    try:
        return {'totales': consultar(token, inicio, fin, [], 1, 'generativeAi'),
                'paginas': consultar(token, inicio, fin, ['page'], 50, 'generativeAi'),
                # Todas, para sumar por grupo de medición (scripts/seo_grupos.py, D4 23/12/2026).
                'todas_las_paginas': todas_las_paginas(token, inicio, fin, alcance='generativeAi')}
    except HTTPError as e:
        print(f'Search Console (generativeAi) respondió {e.code}; sigue sin esa sección', file=sys.stderr)
        return None


def _tabla_ia(filas):
    out = ['| Página | Clics | Impresiones | CTR |', '|---|---|---|---|']
    for f in filas:
        out.append('| {} | {} | {} | {:.1%} |'.format(
            f['keys'][0].replace(ORIGEN, '').replace('|', '\\|'), int(f.get('clicks') or 0),
            int(f.get('impressions') or 0), float(f.get('ctr') or 0)))
    return out


def urls_del_sitemap(root=None):
    """Todas las <loc> de los sitemaps hijos versionados (sitemap-*.xml), sin el índice."""
    urls = []
    for f in sorted((root or ROOT).glob('sitemap-*.xml')):
        try:
            arbol = ET.parse(f)  # noqa: S314  # skipcq: BAN-B314 - fichero propio del repo
        except ET.ParseError:
            continue
        urls += [loc.text.strip() for loc in arbol.getroot().iterfind('s:url/s:loc', NS) if loc.text]
    return urls


def muestra(urls, n, semilla):
    """Las fijas más n al azar, reproducible por semilla (la fecha): cada semana mira otras páginas."""
    fijas = [ORIGEN + p for p in FIJAS]
    resto = sorted(set(urls) - set(fijas))
    return fijas + random.Random(str(semilla)).sample(resto, min(n, len(resto)))


def inspeccionar(token, url):
    r = llamar('POST', INSPECCION, token, {'inspectionUrl': url, 'siteUrl': SITE, 'languageCode': 'es'})
    idx = (r.get('inspectionResult') or {}).get('indexStatusResult') or {}
    return {'url': url, 'veredicto': idx.get('verdict', '?'), 'cobertura': idx.get('coverageState', '?'),
            'rastreo': (idx.get('lastCrawlTime') or '')[:10], 'canonical_google': idx.get('googleCanonical', ''),
            'canonical_propia': idx.get('userCanonical', '')}


def oportunidades(filas, tope=25):
    """Consultas en posición 5-20 ordenadas por impresiones: las que más clics ganan subiendo unos puestos."""
    utiles = [f for f in filas if 5 <= float(f.get('position') or 0) <= 20 and int(f.get('impressions') or 0) > 0]
    return sorted(utiles, key=lambda f: -int(f.get('impressions') or 0))[:tope]


def _tabla(filas, cabecera, clave):
    out = [f'| {cabecera} | Clics | Impresiones | CTR | Posición |', '|---|---|---|---|---|']
    for f in filas:
        out.append('| {} | {} | {} | {:.1%} | {:.1f} |'.format(
            clave(f).replace('|', '\\|'), int(f.get('clicks') or 0), int(f.get('impressions') or 0),
            float(f.get('ctr') or 0), float(f.get('position') or 0)))
    return out


def informe(totales, consultas, paginas, opps, inspecciones, ia=None):
    t = totales[0] if totales else {}
    lineas = ['## Search Console: rendimiento (28 días)', '',
              f"Clics {int(t.get('clicks') or 0)} · impresiones {int(t.get('impressions') or 0)} · "
              f"CTR {float(t.get('ctr') or 0):.1%} · posición media {float(t.get('position') or 0):.1f}", '',
              '### Consultas con más clics', '']
    lineas += _tabla(consultas[:20], 'Consulta', lambda f: f['keys'][0])
    lineas += ['', '### Páginas con más clics', '']
    lineas += _tabla(paginas[:20], 'Página', lambda f: f['keys'][0].replace(ORIGEN, ''))
    lineas += ['', '### Oportunidades (posición 5-20, por impresiones)', '']
    lineas += _tabla(opps, 'Consulta', lambda f: f['keys'][0])
    if ia is not None:
        ti = ia['totales'][0] if ia['totales'] else {}
        lineas += ['', '### Funciones de IA de Google (AI Overviews, AI Mode)', '',
                   f"Clics {int(ti.get('clicks') or 0)} · impresiones {int(ti.get('impressions') or 0)} · "
                   f"CTR {float(ti.get('ctr') or 0):.1%} (sin posición: la API no la da en este alcance)", '']
        lineas += _tabla_ia(ia['paginas'][:20])
    if inspecciones:
        recuento = Counter(i['cobertura'] for i in inspecciones)
        lineas += ['', f'## Indexación de una muestra ({len(inspecciones)} URL)', '', '| Estado | URL |', '|---|---|']
        lineas += [f'| {estado} | {n} |' for estado, n in recuento.most_common()]
        no = [i for i in inspecciones if i['veredicto'] != 'PASS']
        if no:
            lineas += ['', '<details><summary>Sin indexar o con problemas</summary>', '']
            lineas += [f"- {i['url'].replace(ORIGEN, '')}: {i['cobertura']}" for i in no]
            lineas += ['', '</details>']
    return '\n'.join(lineas) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--muestra', type=int, default=int(os.environ.get('GSC_MUESTRA') or 40),
                    help='URL al azar del sitemap que se inspeccionan además de las fijas (0 = solo las fijas; -1 = sin inspección)')
    ap.add_argument('--salida', type=Path, help='JSON con todo el detalle')
    args = ap.parse_args(argv)
    token = os.environ.get('GSC_TOKEN', '').strip()
    if not token:
        print('Falta GSC_TOKEN', file=sys.stderr)
        return 2
    hoy = dt.date.today()
    fin, inicio = (hoy - dt.timedelta(days=2)).isoformat(), (hoy - dt.timedelta(days=29)).isoformat()
    try:
        totales = consultar(token, inicio, fin, [], 1)
        consultas = consultar(token, inicio, fin, ['query'], 1000)
        todas = todas_las_paginas(token, inicio, fin)
        paginas = todas[:250]
        cruce = todas_las_paginas(token, inicio, fin, dimensiones=('query', 'page'))
        ia = rendimiento_ia(token, inicio, fin)
        urls = muestra(urls_del_sitemap(), args.muestra, hoy.isocalendar()[:2]) if args.muestra >= 0 else []
        inspecciones = [inspeccionar(token, u) for u in urls]
    except HTTPError as e:
        print(f'Search Console respondió {e.code}: {e.read()[:300].decode("utf-8", "replace")}', file=sys.stderr)
        return 1
    opps = oportunidades(consultas)
    texto = informe(totales, consultas, paginas, opps, inspecciones, ia)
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
        salida.write_text(json.dumps({'desde': inicio, 'hasta': fin, 'totales': totales, 'consultas': consultas,
                                           'paginas': paginas, 'oportunidades': opps, 'inspecciones': inspecciones,
                                           'ia': ia, 'todas_las_paginas': todas, 'consultas_paginas': cruce},
                                          ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
