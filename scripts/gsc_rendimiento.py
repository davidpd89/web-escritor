#!/usr/bin/env python3
"""Search Console: consultas, páginas, oportunidades e indexación de una muestra (05/12).

Complementa a gsc_sitemaps.py con lo que dice qué hacer después:
- Rendimiento de los últimos 28 días (Search Analytics): totales, consultas y páginas con más clics.
- Oportunidades: consultas en posición 5-20 con impresiones, donde subir unos puestos trae clics.
- Indexación (URL Inspection) de una muestra del sitemap: estado de cobertura por URL y recuento por estado.
- Funciones de IA de Google (AI Overviews, AI Mode): `scope: generativeAi` de Search Analytics (12/2026). Da clics,
  impresiones y CTR por página, sin posición ni consultas. Si la API no lo acepta, se avisa y el resto sigue.
- Google Imágenes y Discover (02/01/2027): `type: image` y `type: discover`, que no entran en los totales de la búsqueda web.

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
import time
import xml.etree.ElementTree as ET  # skipcq: BAN-B405 - solo lee sitemap-*.xml generados por el propio repo
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sitemap_urls  # noqa: E402

SITE = 'sc-domain:davidportodiaz.com'
ORIGEN = 'https://davidportodiaz.com'
API = 'https://www.googleapis.com/webmasters/v3/sites/'
INSPECCION = 'https://searchconsole.googleapis.com/v1/urlInspection/index:inspect'
SITEMAP_PUBLICADO = ORIGEN + '/sitemap.xml'
ROOT = Path(__file__).resolve().parents[1]
NS = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}  # NOSONAR - nombre de espacio XML, no se descarga
# Siempre se inspeccionan: la portada y las entradas de cada sección (si caen, cae todo lo de debajo).
FIJAS = ['/', '/recomendaciones/', '/editoriales/', '/libros/samuel-entre-mundos/', '/las-manecillas-del-recuerdo/',
         '/recomendaciones/autores/']


def _espera_429(e, intento):
    """Segundos que pide el servicio en un 429 (Retry-After); sin cabecera, espera exponencial corta. Sin topes propios:
    la cuota la marca Google (URL Inspection: 600/min y 2000/día por propiedad), aquí solo se obedece su respuesta."""
    valor = (e.headers or {}).get('Retry-After') if getattr(e, 'headers', None) is not None else None
    try:
        return max(1.0, float(valor))
    except (TypeError, ValueError):
        return float(min(60, 2 ** intento))


def llamar(metodo, url, token, cuerpo=None, dormir=time.sleep, reintentos=8):
    datos = json.dumps(cuerpo).encode('utf-8') if cuerpo is not None else None
    cabeceras = {'Authorization': 'Bearer ' + token}
    if datos is not None:
        cabeceras['Content-Type'] = 'application/json'
    for intento in range(reintentos + 1):
        req = Request(url, data=datos, method=metodo, headers=cabeceras)
        try:
            with urlopen(req, timeout=60) as resp:  # noqa: S310  # skipcq: BAN-B310 - URL fija https de googleapis
                texto = resp.read()
            return json.loads(texto) if texto.strip() else {}
        except OSError as e:  # HTTPError incluido; sin código = corte de red, que no debe tirar las ~270 inspecciones
            codigo = getattr(e, 'code', None)
            if intento == reintentos or (codigo is not None and codigo != 429 and codigo < 500):
                raise
            espera = _espera_429(e, intento)
            _avance(f'{codigo or type(e).__name__}: espero {espera:.0f} s')
            dormir(espera)
    raise AssertionError('inalcanzable')


# Superficies que Google cuenta aparte de la búsqueda web: {type de la API: nombre}. Discover no da consultas ni posición.
SUPERFICIES = {'image': 'Google Imágenes', 'discover': 'Discover'}


def _filtro(alcance):
    """Lo que se añade al cuerpo: una superficie va en `type`; lo demás es un `scope` de la búsqueda web."""
    if not alcance:
        return {}
    return {'type': alcance} if alcance in SUPERFICIES else {'type': 'web', 'scope': alcance}


def consultar(token, inicio, fin, dimensiones, filas=250, alcance=None):
    url = API + quote(SITE, safe='') + '/searchAnalytics/query'
    cuerpo = {'startDate': inicio, 'endDate': fin, 'dimensions': dimensiones, 'rowLimit': filas, 'dataState': 'all',
              **_filtro(alcance)}
    return llamar('POST', url, token, cuerpo).get('rows') or []


def todas_las_paginas(token, inicio, fin, lote=25000, dimensiones=('page',), alcance=None):
    """Todas las páginas con impresiones (la API pagina con startRow): con 250 no se podía comparar un grupo de
    fichas con otro ni ordenar la carga de sinopsis por demanda (11/12/2026). Con ('query', 'page') se ve qué URL
    compite con cuál por la misma búsqueda."""
    url = API + quote(SITE, safe='') + '/searchAnalytics/query'
    filas = []
    while True:
        cuerpo = {'startDate': inicio, 'endDate': fin, 'dimensions': list(dimensiones), 'rowLimit': lote,
                  'startRow': len(filas), 'dataState': 'all', **_filtro(alcance)}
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


def rendimiento_superficies(token, inicio, fin):
    """{superficie: totales, páginas y consultas (solo Imágenes)}; None en la que la API no dé (no tumba el informe)."""
    out = {}
    for tipo, nombre in SUPERFICIES.items():
        try:
            out[tipo] = {'totales': consultar(token, inicio, fin, [], 1, tipo),
                         'paginas': consultar(token, inicio, fin, ['page'], 250, tipo),
                         'consultas': consultar(token, inicio, fin, ['query'], 250, tipo) if tipo == 'image' else []}
        except HTTPError as e:
            print(f'Search Console ({nombre}) respondió {e.code}; sigue sin esa sección', file=sys.stderr)
            out[tipo] = None
    return out


def _tabla_ia(filas):
    out = ['| Página | Clics | Impresiones | CTR |', '|---|---|---|---|']
    for f in filas:
        out.append('| {} | {} | {} | {:.1%} |'.format(
            f['keys'][0].replace(ORIGEN, '').replace('|', '\\|'), int(f.get('clicks') or 0),
            int(f.get('impressions') or 0), float(f.get('ctr') or 0)))
    return out


def _avance(texto):
    """Progreso por stderr: el 23/12/2026 una ejecución se agotó a los 20 min sin decir en qué paso estaba."""
    print(f'[{time.strftime("%H:%M:%S")}] {texto}', file=sys.stderr, flush=True)


def _get(url):
    _avance(f'sitemap {url}')
    req = Request(url, headers={'User-Agent': 'web-escritor-gsc/1.0'})
    with urlopen(req, timeout=60) as resp:  # noqa: S310  # skipcq: BAN-B310 - sitemap propio por https
        return resp.read().decode('utf-8')


def urls_del_sitemap(root=None, get=_get):
    """Todas las <loc> de los sitemaps hijos (sitemap-*.xml). Los hijos no se versionan (los genera el build): sin
    ficheros locales se lee el sitemap publicado. Hasta el 23/12/2026 solo se miraba el repo y la muestra semanal se
    quedaba en las 6 fijas sin avisar."""
    urls = []
    for f in sorted((root or ROOT).glob('sitemap-*.xml')):
        try:
            arbol = ET.parse(f)  # noqa: S314  # skipcq: BAN-B314 - fichero propio del repo
        except ET.ParseError:
            continue
        urls += [loc.text.strip() for loc in arbol.getroot().iterfind('s:url/s:loc', NS) if loc.text]
    if urls or root is not None:
        return urls
    return list(sitemap_urls.fetch(SITEMAP_PUBLICADO, get))


# Tipo de página por ruta: la indexación se resume por tipo para ver causas propias de cada plantilla.
TIPOS = (('libro', '/recomendaciones/libros/'), ('autor', '/recomendaciones/autores/'),
         ('editorial', '/recomendaciones/editoriales/'), ('editorial', '/editoriales/'),
         ('genero', '/recomendaciones/generos/'), ('categoria', '/recomendaciones/categorias/'), ('paginacion', '/recomendaciones/pagina/'),
         ('saga', '/recomendaciones/sagas/'), ('pantalla', '/recomendaciones/en-pantalla/'),
         ('premio', '/recomendaciones/premios/'), ('persona', '/recomendaciones/actores/'),
         ('persona', '/recomendaciones/traductores/'), ('persona', '/recomendaciones/narradores/'),
         ('persona', '/recomendaciones/directores/'), ('persona', '/recomendaciones/ilustradores/'),
         ('persona', '/recomendaciones/musicos/'), ('atlas', '/atlas-literario/'),
         ('herramienta', '/herramientas/'), ('articulo', '/cuaderno/'))


def tipo_de_pagina(url):
    ruta = url.replace(ORIGEN, '', 1) or '/'
    for tipo, prefijo in TIPOS:
        if ruta.startswith(prefijo) and len(ruta) > len(prefijo):
            return tipo
    return 'fija'


def muestra(urls, n, semilla):
    """Las fijas más n repartidas por tipo de página (por turnos, al azar dentro de cada tipo), reproducible por
    semilla (la fecha): cada semana mira otras páginas y ninguna plantilla se queda sin mirar por ser minoritaria."""
    fijas = [ORIGEN + p for p in FIJAS]
    azar = random.Random(str(semilla))
    grupos = {}
    for u in sorted(set(urls) - set(fijas)):
        grupos.setdefault(tipo_de_pagina(u), []).append(u)
    for lista in grupos.values():
        azar.shuffle(lista)
    elegidas = []
    while len(elegidas) < n and any(grupos.values()):
        for tipo in sorted(grupos):
            if grupos[tipo] and len(elegidas) < n:
                elegidas.append(grupos[tipo].pop())
    return fijas + elegidas


def enriquecidos(resultado):
    """Lo que Google reconoce para resultados enriquecidos: {tipo: {'elementos': n, 'problemas': ['ERROR: …']}}.
    Sin `richResultsResult` (la página no tiene ninguno, o no está indexada) queda vacío."""
    out = {}
    for d in (resultado.get('richResultsResult') or {}).get('detectedItems') or []:
        fila = out.setdefault(d.get('richResultType') or '?', {'elementos': 0, 'problemas': []})
        for e in d.get('items') or []:
            fila['elementos'] += 1
            for p in e.get('issues') or []:
                texto = f"{p.get('severity', '?')}: {p.get('issueMessage', '?')}"
                if texto not in fila['problemas']:
                    fila['problemas'].append(texto)
    return out


def inspeccionar(token, url):
    r = llamar('POST', INSPECCION, token, {'inspectionUrl': url, 'siteUrl': SITE, 'languageCode': 'es'})
    resultado = r.get('inspectionResult') or {}
    idx = resultado.get('indexStatusResult') or {}
    return {'url': url, 'tipo': tipo_de_pagina(url), 'veredicto': idx.get('verdict', '?'),
            'cobertura': idx.get('coverageState', '?'), 'rastreo': (idx.get('lastCrawlTime') or '')[:10],
            'canonical_google': idx.get('googleCanonical', ''), 'canonical_propia': idx.get('userCanonical', ''),
            'indexacion': idx.get('indexingState', ''), 'robots': idx.get('robotsTxtState', ''),
            'descarga': idx.get('pageFetchState', ''), 'enlazada_desde': len(idx.get('referringUrls') or []),
            'en_sitemap': len(idx.get('sitemap') or []), 'enriquecidos': enriquecidos(resultado)}


def inspeccionar_todas(token, urls, a_la_vez=8):
    """Las inspecciones en el orden de `urls`. Google tarda unos 6 s en cada una: de una en una, 270 eran 29 min de los
    45 del job (29/12/2026). Con 8 a la vez salen unas 80 por minuto, lejos de las 600 de la cuota."""
    out = []
    with ThreadPoolExecutor(a_la_vez) as hilos:
        for i in hilos.map(lambda u: inspeccionar(token, u), urls):
            out.append(i)
            if len(out) % 20 == 0 or len(out) == len(urls):
                _avance(f'inspeccionadas {len(out)}/{len(urls)}')
    return out


# Tandas de fichas por días desde su alta. El fondo entra por miles: si Google deja de indexar lo nuevo se ve aquí, y no en
# la muestra del sitemap entero, donde lo antiguo lo tapa (26/12/2026).
TANDAS = ((8, 14), (15, 28), (29, 60))


def tandas_de_altas(altas, urls, hoy, n, semilla):
    """{(desde, hasta): hasta `n` URL al azar} de las fichas dadas de alta hace esos días. `altas` es `items` de
    data/reading-intake-state.json; la ficha se encuentra en el sitemap por el ISBN en que acaba su dirección."""
    por_isbn = {u.rstrip('/')[-13:]: u for u in urls if '/recomendaciones/libros/' in u}
    out = {t: [] for t in TANDAS}
    for a in altas.values():
        url = por_isbn.get(str(a.get('isbn13') or ''))
        try:
            dias = (hoy - dt.date.fromisoformat(str(a.get('publicado_en'))[:10])).days
        except ValueError:
            continue
        for t in TANDAS:
            if url and t[0] <= dias <= t[1]:
                out[t].append(url)
    azar = random.Random(str(semilla))  # noqa: S311  # nosec B311 - elegir una muestra, no es criptografía
    return {t: azar.sample(sorted(u), min(n, len(u))) for t, u in out.items()}


def tabla_de_tandas(tandas, inspecciones):
    """Porcentaje de cada tanda que Google ya tiene indexado."""
    estado = {i['url']: i for i in inspecciones}
    out = ['', '## Fichas nuevas: ¿las indexa Google?', '', '| Días desde el alta | Fichas miradas | Indexadas |', '|---|---|---|']
    for (desde, hasta), urls in tandas.items():
        vistas = [estado[u] for u in urls if u in estado]
        si = sum(i['veredicto'] == 'PASS' for i in vistas)
        out.append(f'| {desde}-{hasta} | {len(vistas)} | ' + (f'{si} ({100 * si / len(vistas):.0f} %)' if vistas else 'sin altas') + ' |')
    return '\n'.join(out) + '\n'


def por_tipo(inspecciones):
    """Recuento de estados de cobertura por tipo de página y canónicas elegidas por Google distintas de la propia."""
    tabla = {}
    for i in inspecciones:
        fila = tabla.setdefault(i.get('tipo') or tipo_de_pagina(i['url']), Counter())
        fila['total'] += 1
        fila[i['cobertura']] += 1
        if i.get('canonical_google') and i.get('canonical_propia') and i['canonical_google'] != i['canonical_propia']:
            fila['canónica distinta'] += 1
    return tabla


def tabla_enriquecidos(inspecciones):
    """Por tipo de página y de resultado enriquecido: en cuántas URL lo ve Google y qué problemas les pone."""
    urls, problemas = Counter(), {}
    for i in inspecciones:
        for tipo, d in (i.get('enriquecidos') or {}).items():
            clave = (i.get('tipo') or tipo_de_pagina(i['url']), tipo)
            urls[clave] += 1
            problemas.setdefault(clave, Counter()).update(d['problemas'])
    if not urls:
        return []
    lineas = ['', '### Resultados enriquecidos que reconoce Google', '', '| Página | Resultado | URL | Problemas |',
              '|---|---|---|---|']
    for clave, n in sorted(urls.items()):
        detalle = '; '.join(f'{p} ({k})' for p, k in problemas[clave].most_common(5)) or 'ninguno'
        lineas.append(f"| {clave[0]} | {clave[1]} | {n} | {detalle.replace('|', '/')} |")
    return lineas


def oportunidades(filas, tope=25):
    """Páginas con más impresiones en posición 5-20, cada una con las búsquedas que se las dan.

    `filas` es el cruce entero (consulta, página). Hasta el 02/01/2027 se elegía entre las 1.000 consultas con más
    clics: las de cero clics, que son las que más tienen que ganar, no salían (7 de las 25 primeras, «gege akutami»
    con 2.812 impresiones entre ellas), y una misma página ocupaba hasta cuatro puestos."""
    grupos = {}
    for f in filas:
        if 5 <= float(f.get('position') or 0) <= 20 and int(f.get('impressions') or 0) > 0:
            grupos.setdefault(f['keys'][1], []).append(f)
    out = []
    for pagina, suyas in grupos.items():
        suyas.sort(key=lambda f: (-int(f['impressions']), f['keys'][0]))
        impresiones = sum(int(f['impressions']) for f in suyas)
        clics = sum(int(f.get('clicks') or 0) for f in suyas)
        out.append({'keys': [pagina], 'consultas': [f['keys'][0] for f in suyas[:3]], 'total_consultas': len(suyas),
                    'clicks': clics, 'impressions': impresiones, 'ctr': clics / impresiones,
                    'position': sum(float(f['position']) * int(f['impressions']) for f in suyas) / impresiones})
    return sorted(out, key=lambda o: (-o['impressions'], o['keys'][0]))[:tope]


def _oportunidad(o):
    resto = o['total_consultas'] - len(o['consultas'])
    return f"{o['keys'][0].replace(ORIGEN, '')} — {', '.join(o['consultas'])}" + (f' y {resto} más' if resto else '')


class _SinSeguir(HTTPRedirectHandler):
    def redirect_request(self, *_args):
        return None


def estado_http(url, abrir=build_opener(_SinSeguir).open):
    """Código con el que responde la página, sin seguir redirecciones; None si no contestó."""
    req = Request(url, method='HEAD', headers={'User-Agent': 'web-escritor-gsc/1.0'})
    try:
        with abrir(req, timeout=30) as resp:
            return resp.status
    except HTTPError as e:
        return e.code
    except (URLError, TimeoutError, OSError):
        return None


def paginas_perdidas(filas, urls, estado=estado_http, tope=400, a_la_vez=8):
    """Páginas que Google enseña y que ya no existen. Las que están en el sitemap viven; del resto se piden las `tope`
    con más clics y se quedan las que dan 404 o 410 (una redirección conserva la visita). En diciembre de 2026 eran la
    cuarta parte de los clics y ningún informe lo decía: el resumen de indexación solo mira URL del sitemap."""
    vivas = {u.rstrip('/') for u in urls}
    if not vivas:  # sin sitemap todo parecería perdido
        return None
    suma = {}
    for f in filas:
        url = f['keys'][0].split('#')[0].split('?')[0]
        if url.startswith(ORIGEN) and url.rstrip('/') not in vivas:
            c, i = suma.get(url, (0, 0))
            suma[url] = (c + int(f.get('clicks') or 0), i + int(f.get('impressions') or 0))
    fuera = sorted(suma.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))
    with ThreadPoolExecutor(max_workers=a_la_vez) as ex:
        codigos = list(ex.map(lambda x: estado(x[0]), fuera[:tope]))
    rotas = [{'url': u, 'clics': c, 'impresiones': i, 'estado': cod}
             for (u, (c, i)), cod in zip(fuera, codigos) if cod in (404, 410)]
    return {'fuera': len(fuera), 'miradas': len(codigos), 'sin_respuesta': codigos.count(None), 'rotas': rotas,
            'clics_total': sum(int(f.get('clicks') or 0) for f in filas)}


def informe_perdidas(p, tope=25):
    if p is None:
        return ''
    rotas = p['rotas']
    clics = sum(r['clics'] for r in rotas)
    lineas = ['', '## Páginas que Google enseña y ya no existen', '',
              f"{len(rotas)} direcciones dan 404 o 410: {clics} clics en 28 días"
              + (f" ({clics / p['clics_total']:.1%} del total)" if p['clics_total'] else '') + '. '
              f"Miradas las {p['miradas']} con más clics de {p['fuera']} que no están en el sitemap"
              + (f"; {p['sin_respuesta']} no contestaron" if p['sin_respuesta'] else '') + '.', '']
    if rotas:
        por = {}
        for r in rotas:
            n, c, i = por.get(tipo_de_pagina(r['url']), (0, 0, 0))
            por[tipo_de_pagina(r['url'])] = (n + 1, c + r['clics'], i + r['impresiones'])
        lineas += ['| Tipo | Páginas | Clics | Impresiones |', '|---|---|---|---|']
        lineas += [f'| {t} | {n} | {c} | {i} |' for t, (n, c, i) in sorted(por.items(), key=lambda x: -x[1][1])]
        lineas += ['', '<details><summary>Las que más clics pierden</summary>', '']
        lineas += [f"- {r['url'].replace(ORIGEN, '')}: {r['clics']} clics, {r['impresiones']} impresiones" for r in rotas[:tope]]
        lineas += ['', '</details>']
    return '\n'.join(lineas) + '\n'


def _tabla(filas, cabecera, clave):
    out = [f'| {cabecera} | Clics | Impresiones | CTR | Posición |', '|---|---|---|---|---|']
    for f in filas:
        out.append('| {} | {} | {} | {:.1%} | {:.1f} |'.format(
            clave(f).replace('|', '\\|'), int(f.get('clicks') or 0), int(f.get('impressions') or 0),
            float(f.get('ctr') or 0), float(f.get('position') or 0)))
    return out


def informe(totales, consultas, paginas, opps, inspecciones, ia=None, superficies=None):
    t = totales[0] if totales else {}
    lineas = ['## Search Console: rendimiento (28 días)', '',
              f"Clics {int(t.get('clicks') or 0)} · impresiones {int(t.get('impressions') or 0)} · "
              f"CTR {float(t.get('ctr') or 0):.1%} · posición media {float(t.get('position') or 0):.1f}", '',
              '### Consultas con más clics', '']
    lineas += _tabla(consultas[:20], 'Consulta', lambda f: f['keys'][0])
    lineas += ['', '### Páginas con más clics', '']
    lineas += _tabla(paginas[:20], 'Página', lambda f: f['keys'][0].replace(ORIGEN, ''))
    lineas += ['', '### Oportunidades (posición 5-20, por impresiones)', '']
    lineas += _tabla(opps, 'Página y búsquedas', _oportunidad)
    if ia is not None:
        ti = ia['totales'][0] if ia['totales'] else {}
        lineas += ['', '### Funciones de IA de Google (AI Overviews, AI Mode)', '',
                   f"Clics {int(ti.get('clicks') or 0)} · impresiones {int(ti.get('impressions') or 0)} · "
                   f"CTR {float(ti.get('ctr') or 0):.1%} (sin posición: la API no la da en este alcance)", '']
        lineas += _tabla_ia(ia['paginas'][:20])
    for tipo, s in (superficies or {}).items():
        if s is None:
            continue
        ts = s['totales'][0] if s['totales'] else {}
        lineas += ['', f'### {SUPERFICIES[tipo]}', '',
                   f"Clics {int(ts.get('clicks') or 0)} · impresiones {int(ts.get('impressions') or 0)} · "
                   f"CTR {float(ts.get('ctr') or 0):.1%}", '']
        if s['paginas']:
            lineas += _tabla_ia(s['paginas'][:20])
        if s['consultas']:
            lineas += ['', *_tabla(s['consultas'][:20], 'Consulta', lambda f: f['keys'][0])]
    if inspecciones:
        recuento = Counter(i['cobertura'] for i in inspecciones)
        lineas += ['', f'## Indexación de una muestra ({len(inspecciones)} URL)', '', '| Estado | URL |', '|---|---|']
        lineas += [f'| {estado} | {n} |' for estado, n in recuento.most_common()]
        lineas += ['', '### Por tipo de página', '', '| Tipo | URL | Estados |', '|---|---|---|']
        for tipo, fila in sorted(por_tipo(inspecciones).items()):
            estados = ', '.join(f'{k} {v}' for k, v in fila.most_common() if k != 'total')
            lineas.append(f"| {tipo} | {fila['total']} | {estados} |")
        lineas += tabla_enriquecidos(inspecciones)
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
    ap.add_argument('--altas', type=Path, help='data/reading-intake-state.json: mide también las fichas nuevas por tandas')
    ap.add_argument('--por-tanda', type=int, default=60, help='fichas nuevas que se inspeccionan de cada tanda')
    ap.add_argument('--salida', type=Path, help='JSON con todo el detalle')
    ap.add_argument('--perdidas', type=Path, help='Markdown con las páginas que Google enseña y dan 404')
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
        superficies = rendimiento_superficies(token, inicio, fin)
        _avance('Search Analytics hecho; sitemap publicado')
        todas_las_urls = urls_del_sitemap() if args.muestra >= 0 else []
        urls = muestra(todas_las_urls, args.muestra, hoy.isocalendar()[:2]) if args.muestra >= 0 else []
        tandas = {}
        if args.altas and args.altas.is_file():
            altas = json.loads(args.altas.read_text(encoding='utf-8')).get('items') or {}
            tandas = tandas_de_altas(altas, todas_las_urls, hoy, args.por_tanda, hoy.isocalendar()[:2])
        urls_nuevas = [u for grupo in tandas.values() for u in grupo if u not in urls]
        todas_inspeccionadas = inspeccionar_todas(token, urls + urls_nuevas)
        inspecciones, nuevas = todas_inspeccionadas[:len(urls)], todas_inspeccionadas[len(urls):]
    except HTTPError as e:
        print(f'Search Console respondió {e.code}: {e.read()[:300].decode("utf-8", "replace")}', file=sys.stderr)
        return 1
    opps = oportunidades(cruce)
    texto = informe(totales, consultas, paginas, opps, inspecciones, ia, superficies)
    if tandas:
        texto += tabla_de_tandas(tandas, inspecciones + nuevas)
    perdidas = paginas_perdidas(todas, todas_las_urls)
    texto_perdidas = informe_perdidas(perdidas)
    texto += texto_perdidas
    print(texto)
    resumen = os.environ.get('GITHUB_STEP_SUMMARY')
    if resumen:
        with open(resumen, 'a', encoding='utf-8') as f:
            f.write(texto)
    for ruta in (args.salida, args.perdidas):
        if ruta and not ruta.resolve().is_relative_to(Path.cwd().resolve()):
            print(f'La salida debe quedar dentro del directorio de trabajo: {ruta}', file=sys.stderr)
            return 2
    if args.perdidas:
        args.perdidas.resolve().write_text(texto_perdidas, encoding='utf-8')
    if args.salida:
        salida = args.salida.resolve()
        salida.write_text(json.dumps({'desde': inicio, 'hasta': fin, 'totales': totales, 'consultas': consultas,
                                           'paginas': paginas, 'oportunidades': opps, 'inspecciones': inspecciones, 'inspecciones_altas': nuevas,
                                           'ia': ia, 'superficies': superficies, 'todas_las_paginas': todas, 'consultas_paginas': cruce, 'perdidas': perdidas},
                                          ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
