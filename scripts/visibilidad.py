#!/usr/bin/env python3
"""Visibilidad en buscadores e IA: histórico semanal por fuente y por tipo de página, e informe comparado (29/12/2026).

Cinco hechos distintos que no se suman ni se convierten en una puntuación:
- rastreo: peticiones de bots (Cloudflare, `verifiedBotCategory`). Un rastreo no es una cita.
- indexación: muestra de URL Inspection (gsc_rendimiento.py).
- aparición y cita: impresiones en Google y en sus funciones de IA (Search Console) y en Bing (API de
  Webmaster Tools); citas en Copilot (CSV de Bing, los descarga bing_web.py).
- visita: páginas vistas con referente de un asistente (GoatCounter).
- recomendación: que el asistente aconseje un libro del autor. Ninguna fuente lo mide: no se estima.

Semanas cerradas de sábado a viernes: el lunes el viernes ya es definitivo en Search Console y las ventanas no se
solapan. Cada fuente corta el día en su zona: Madrid (GoatCounter), UTC (Cloudflare), Pacífico (Search Console).
Cada fuente rellena las semanas que le falten, así que una ejecución perdida se recupera sola mientras la
fuente conserve el dato (Cloudflare, 31 días; Search Console, 16 meses).

El histórico es `visibilidad.json` en la rama `catalogo-estado`. El repo es público: solo agregados y rutas, nunca
consultas. Solo biblioteca estándar.

  python scripts/visibilidad.py recoger --fuentes gsc,cloudflare,goatcounter,bing [--semanas 4]
  python scripts/visibilidad.py recoger --fuentes goatcounter --rehacer   # vuelve a medir lo ya guardado
  python scripts/visibilidad.py recoger --fuentes gsc --parcial p.json   # y después: fundir p.json
  python scripts/visibilidad.py importar-bing por-dia.csv por-pagina.csv   # a mano, si bing_web.py falla
  python scripts/visibilidad.py informe [--salida informe.md]
Con --archivo FICHERO se trabaja sobre un JSON local en vez de la rama (pruebas).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import functools
import http.client
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogo_estado  # noqa: E402
import gsc_rendimiento as gsc  # noqa: E402
import robots_politica  # noqa: E402

FICHERO = 'visibilidad.json'
ZONA = 'davidportodiaz.com'
GRAPHQL = 'https://api.cloudflare.com/client/v4/graphql'
MADRID = ZoneInfo('Europe/Madrid')   # zona horaria configurada en GoatCounter
BING = 'https://ssl.bing.com/webmaster/api.svc/json/'
GOAT = 'https://davidportodiaz.goatcounter.com/api/v0/'
IA_DESDE = dt.date(2026, 5, 18)      # primer día con datos del alcance generativeAi
CF_DIAS = 30                         # Cloudflare conserva 31 días en el plan gratuito
RETRASO = {'gsc': 3, 'cloudflare': 1, 'goatcounter': 1, 'bing': 2, 'copilot': 2}
TOPE_PAGINAS = 15
COBERTURA_MINIMA = 0.9               # con menos, una caída por tipo puede ser de filas que Google no devolvió

# Umbrales de las señales. visibilidad_encargos.py mide con ellos si lo que se hizo funcionó.
VOLUMEN_BOT, MAX_ERRORES, MAX_404 = 50, 0.02, 0.10
MINIMO_CAIDA = 0.7                   # frente a la peor de las 4 semanas anteriores
MUESTRA_INDEXACION, MINIMO_INDEXADAS = 5, 0.5

ASISTENTES = {
    'ChatGPT': ('chatgpt.com', 'chat.openai.com'), 'Gemini': ('gemini.google.com',),
    'Perplexity': ('perplexity.ai',), 'Copilot': ('copilot.microsoft.com', 'copilot.com'),
    'Claude': ('claude.ai',), 'Meta AI': ('meta.ai',), 'Mistral': ('chat.mistral.ai',),
    'Grok': ('grok.com',), 'DeepSeek': ('chat.deepseek.com',),
}
BUSCADORES = {
    'Google': ('google', 'google.com', 'google.es'), 'Bing': ('bing.com', 'bing'), 'DuckDuckGo': ('duckduckgo.com',),
    'Brave': ('search.brave.com',), 'Ecosia': ('ecosia.org',), 'Yahoo': ('yahoo', 'yahoo.com', 'search.yahoo.com'),
}
PROPOSITO = {**dict.fromkeys(robots_politica.BUSCADORES, 'buscador'),
             **dict.fromkeys(robots_politica.RESPUESTAS_IA, 'respuesta de IA'),
             **dict.fromkeys(robots_politica.ENTRENAMIENTO, 'entrenamiento')}


class SinDatos(RuntimeError):
    """La fuente no se puede leer (credencial, permiso, API): se avisa y las demás siguen."""


# --- semanas -----------------------------------------------------------------------------------------------------

def semanas_cerradas(hoy, n, retraso):
    """Las n últimas semanas sábado-viernes cuyo viernes queda al menos `retraso` días atrás, de nueva a antigua."""
    limite = hoy - dt.timedelta(days=retraso)
    viernes = limite - dt.timedelta(days=(limite.weekday() - 4) % 7)
    return [(viernes - dt.timedelta(days=7 * i + 6), viernes - dt.timedelta(days=7 * i)) for i in range(n)]


# --- red ---------------------------------------------------------------------------------------------------------

def pedir(url, token=None, cuerpo=None, intentos=4, dormir=time.sleep):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(url, data=datos, headers={
        'Content-Type': 'application/json', 'User-Agent': 'visibilidad/1.0',
        **({'Authorization': f'Bearer {token}'} if token else {})})
    for intento in range(1, intentos + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310  # skipcq: BAN-B310 - URL https fijas
                return json.load(r)
        except urllib.error.HTTPError as e:
            if intento == intentos or (e.code != 429 and e.code < 500):
                raise SinDatos(f'HTTP {e.code} en {urllib.parse.urlsplit(url).netloc}') from e
        except (OSError, ValueError, http.client.HTTPException) as e:
            if intento == intentos:
                raise SinDatos(f'{type(e).__name__} en {urllib.parse.urlsplit(url).netloc}') from e
        dormir(2 ** intento)
    raise AssertionError('inalcanzable')


# --- Search Console ----------------------------------------------------------------------------------------------

def _suma_por_tipo(filas):
    out = {}
    for f in filas:
        t = out.setdefault(gsc.tipo_de_pagina(f['keys'][0]), {'clics': 0, 'impresiones': 0, 'paginas': 0})
        t['clics'] += int(f.get('clicks') or 0)
        t['impresiones'] += int(f.get('impressions') or 0)
        t['paginas'] += 1
    return out


def _bloque_gsc(token, a, b, alcance):
    """Totales de la propiedad y reparto por tipo. Google no garantiza devolver todas las filas por página: `cobertura`
    dice qué parte de los clics e impresiones de la propiedad explican las filas recibidas."""
    total = (gsc.consultar(token, a, b, [], 1, alcance) or [{}])[0]
    filas = gsc.todas_las_paginas(token, a, b, alcance=alcance)
    out = {'clics': int(total.get('clicks') or 0), 'impresiones': int(total.get('impressions') or 0),
           'tipos': _suma_por_tipo(filas)}
    if total.get('position') is not None and not alcance:
        out['posicion'] = round(float(total['position']), 2)
    out['cobertura'] = {k: round(sum(t[k] for t in out['tipos'].values()) / out[k], 3) if out[k] else None
                        for k in ('clics', 'impresiones')}
    orden = sorted(filas, key=lambda f: -int(f.get('impressions') or 0))[:TOPE_PAGINAS]
    out['top'] = [[f['keys'][0].replace(gsc.ORIGEN, ''), int(f.get('clicks') or 0), int(f.get('impressions') or 0)]
                  for f in orden]
    return out


def leer_gsc(a, b):
    token = os.environ.get('GSC_TOKEN', '').strip()
    if not token:
        raise SinDatos('falta GSC_TOKEN')
    def bloque(alcance):
        try:
            return _bloque_gsc(token, a.isoformat(), b.isoformat(), alcance)
        except urllib.error.HTTPError as e:
            raise SinDatos(f'Search Console respondió {e.code}') from e
        except (OSError, ValueError, http.client.HTTPException) as e:
            raise SinDatos(f'{type(e).__name__} en Search Console') from e
    out = {'web': bloque(None), 'ia': None}
    if a >= IA_DESDE:
        try:
            out['ia'] = bloque('generativeAi')
        except SinDatos as e:
            out['pendiente'] = f'funciones de IA: {e}'  # se guarda la web y la semana se vuelve a pedir
    for tipo, nombre in gsc.SUPERFICIES.items():
        try:
            out[tipo] = bloque(tipo)
        except SinDatos as e:
            out[tipo] = None
            out['pendiente'] = '; '.join(filter(None, (out.get('pendiente'), f'{nombre}: {e}')))
    return out


# --- Cloudflare --------------------------------------------------------------------------------------------------

def bot_de(ua):
    """(nombre, propósito) según robots_politica; el nombre más largo gana (Claude-SearchBot antes que ClaudeBot)."""
    bajo = (ua or '').lower()
    for nombre in sorted(PROPOSITO, key=len, reverse=True):
        if nombre.lower() in bajo:
            return nombre, PROPOSITO[nombre]
    return None, None


def _clase_estado(codigo):
    if codigo in (401, 403, 429):
        return 'bloqueadas'
    if codigo >= 500:
        return 'error_servidor'
    if codigo in (404, 410):
        return 'no_encontradas'
    return 'servidas'


def _alias_cf(alias, a, b, filtro, campos):
    return (f'{alias}:httpRequestsAdaptiveGroups(limit:10000,orderBy:[count_DESC],filter:{{datetime_geq:'
            f'"{a}T00:00:00Z",datetime_lt:"{b + dt.timedelta(days=1)}T00:00:00Z"{filtro}}})'
            f'{{count avg{{sampleInterval}} dimensions{{{campos}}}}}')


def resumir_cloudflare(grupos):
    """`grupos` = {'verificados': filas, 'declarados': filas, 't0'...: filas por prefijo de TIPOS}."""
    bots, otros, muestreo, peticiones = {}, {}, 0.0, 0
    for f in grupos['verificados']:
        d, n = f['dimensions'], int(f['count'])
        muestreo += float(f['avg']['sampleInterval']) * n
        peticiones += n
        nombre, proposito = bot_de(d['userAgent'])
        if not nombre:
            otros[d['verifiedBotCategory']] = otros.get(d['verifiedBotCategory'], 0) + n
            continue
        bot = bots.setdefault(nombre, {'proposito': proposito, 'servidas': 0})
        clase = _clase_estado(int(d['edgeResponseStatus']))
        bot[clase] = bot.get(clase, 0) + n
    sin_verificar = {}
    for f in grupos['declarados']:
        nombre, _ = bot_de(f['dimensions']['userAgent'])
        if nombre:
            sin_verificar[nombre] = sin_verificar.get(nombre, 0) + int(f['count'])
    tipos = {}
    for i, (tipo, _) in enumerate(gsc.TIPOS):
        for f in grupos.get(f't{i}') or []:
            _, proposito = bot_de(f['dimensions']['userAgent'])
            if proposito:
                fila = tipos.setdefault(tipo, {})
                fila[proposito] = fila.get(proposito, 0) + int(f['count'])
    return {'bots': bots, 'otros_verificados': otros, 'sin_verificar': sin_verificar, 'tipos': tipos,
            'muestreo': round(muestreo / peticiones, 2) if peticiones else None}


def leer_cloudflare(a, b, pedir_=pedir):
    if a < dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=CF_DIAS):
        raise SinDatos('la semana ya no está en la retención de Cloudflare')
    token = os.environ.get('CLOUDFLARE_ANALYTICS_TOKEN') or os.environ.get('CLOUDFLARE_API_TOKEN')
    if not token:
        import pulso  # solo en el equipo: .env.local o la sesión de wrangler
        token = pulso.token_cloudflare()
    if not token:
        raise SinDatos('sin token de Cloudflare')
    zonas = pedir_(f'https://api.cloudflare.com/client/v4/zones?name={ZONA}', token).get('result') or []
    if not zonas:
        raise SinDatos('el token de Cloudflare no ve la zona')
    verificado = ',verifiedBotCategory_neq:""'
    alias = [_alias_cf('verificados', a, b, verificado, 'userAgent verifiedBotCategory edgeResponseStatus'),
             _alias_cf('declarados', a, b, ',verifiedBotCategory:"",OR:[' + ','.join(
                 f'{{userAgent_like:"%{n}%"}}' for n in PROPOSITO) + ']', 'userAgent')]
    alias += [_alias_cf(f't{i}', a, b, f'{verificado},clientRequestPath_like:"{prefijo}_%"', 'userAgent')
              for i, (_, prefijo) in enumerate(gsc.TIPOS)]
    grupos = {}
    for i in range(0, len(alias), 5):
        r = pedir_(GRAPHQL, token, {'query': f'{{viewer{{zones(filter:{{zoneTag:"{zonas[0]["id"]}"}}){{'
                                             f'{" ".join(alias[i:i + 5])}}}}}}}'})
        if r.get('errors') or not (r.get('data') or {}).get('viewer'):
            # El mensaje de Cloudflare incluye el id de la zona: solo se enseña el código.
            raise SinDatos('GraphQL de Cloudflare: ' + ', '.join(
                str((e.get('extensions') or {}).get('code') or 'error') for e in r.get('errors') or [{}]))
        grupos.update(r['data']['viewer']['zones'][0])
    return resumir_cloudflare(grupos)


# --- GoatCounter -------------------------------------------------------------------------------------------------

def _quien(referente, tabla):
    host = (referente or '').lower().split('/')[0].removeprefix('www.').removeprefix('m.')
    return next((n for n, hosts in tabla.items() if host in hosts), None)


def _paginado(ruta, token, pedir_, dormir):
    filas = []
    while True:
        sep = '&' if '?' in ruta else '?'
        r = pedir_(f'{GOAT}{ruta}{sep}limit=100&offset={len(filas)}', token)
        tanda = r.get('stats') or []
        filas += tanda
        dormir(0.3)  # la API admite 4 peticiones por segundo
        if not tanda or not r.get('more'):
            return filas


def _rango_goat(a, b):
    """De las 00:00 del primer día a las 23:59:59 del último, hora de Madrid. Con solo la fecha, GoatCounter toma la
    medianoche UTC como fin y pierde el último día (29/12/2026: 20 visitas de 416)."""
    def utc(dia, hora):
        return dt.datetime.combine(dia, hora, MADRID).astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return urllib.parse.urlencode({'start': utc(a, dt.time()), 'end': utc(b, dt.time(23, 59, 59))})


def leer_goatcounter(a, b, pedir_=pedir, dormir=time.sleep):
    token = os.environ.get('GOATCOUNTER_TOKEN')
    if not token:
        import pulso
        token = pulso._env_local('GOATCOUNTER_TOKEN')
    if not token:
        raise SinDatos('sin GOATCOUNTER_TOKEN')
    rango = _rango_goat(a, b)
    total = pedir_(f'{GOAT}stats/total?{rango}', token)
    refs = _paginado(f'stats/toprefs?{rango}', token, pedir_, dormir)
    out = {'total': int(total.get('total') or 0) - int(total.get('total_events') or 0),
           'sin_referente': sum(int(r['count']) for r in refs if not r.get('name')), 'buscadores': {}, 'asistentes': {}}
    vistos = {}
    for r in refs:
        for tabla, destino in ((BUSCADORES, out['buscadores']), (ASISTENTES, out['asistentes'])):
            nombre = _quien(r.get('name'), tabla)
            if nombre:
                destino[nombre] = destino.get(nombre, 0) + int(r['count'])
                if tabla is ASISTENTES:
                    vistos.setdefault(r.get('id') or r['name'], None)
    tipos, paginas = {}, {}
    for ref in vistos:
        for f in _paginado(f'stats/toprefs/{urllib.parse.quote(ref, safe="")}?{rango}', token, pedir_, dormir):
            ruta = f.get('name') or ''
            if ruta.startswith('/'):  # los eventos de GoatCounter no empiezan por barra
                n = int(f['count'])
                tipo = gsc.tipo_de_pagina(gsc.ORIGEN + ruta)
                tipos[tipo] = tipos.get(tipo, 0) + n
                paginas[ruta] = paginas.get(ruta, 0) + n
    out['tipos_asistentes'] = tipos
    out['top_asistentes'] = sorted(([p, n] for p, n in paginas.items()), key=lambda x: (-x[1], x[0]))[:TOPE_PAGINAS]
    return out


# --- Bing --------------------------------------------------------------------------------------------------------

def _dia_bing(texto):
    """Día de `/Date(ms)/` o `/Date(ms-0700)/`. La API da las 00:00 UTC de cada día (comprobado el 29/12/2026)."""
    ms = int(re.match(r'/Date\((-?\d+)', texto)[1])
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date()


@functools.lru_cache(maxsize=None)
def _api_bing(metodo, pedir_):
    """{día: fila}. Cada método devuelve todo su histórico: una sola petición por ejecución."""
    clave = os.environ.get('BING_WEBMASTER_API_KEY')
    if not clave:
        import pulso
        clave = pulso._env_local('BING_WEBMASTER_API_KEY')
    if not clave:
        raise SinDatos('sin BING_WEBMASTER_API_KEY')
    # La clave va en la URL porque la API no admite otra forma; `pedir` solo nombra el host en sus errores.
    r = pedir_(f'{BING}{metodo}?' + urllib.parse.urlencode({'apikey': clave, 'siteUrl': f'{gsc.ORIGEN}/'}))
    return {_dia_bing(f['Date']): f for f in r.get('d') or []}


def leer_bing(a, b, pedir_=pedir):
    dias = [a + dt.timedelta(days=i) for i in range((b - a).days + 1)]
    trafico = _api_bing('GetRankAndTrafficStats', pedir_)
    if any(d not in trafico for d in dias):
        raise SinDatos('Bing no tiene los siete días de la semana')
    out = {'impresiones': sum(int(trafico[d]['Impressions']) for d in dias),
           'clics': sum(int(trafico[d]['Clicks']) for d in dias)}
    rastreo = _api_bing('GetCrawlStats', pedir_)
    if b in rastreo:
        out['indexadas'] = int(rastreo[b]['InIndex'])
    if all(d in rastreo for d in dias):  # Bing se salta días de rastreo: una suma con huecos no sería comparable
        out |= {
            nombre: sum(int(rastreo[d][campo]) for d in dias)
            for nombre, campo in (('rastreadas', 'CrawledPages'), ('error_4xx', 'Code4xx'), ('error_5xx', 'Code5xx'))}
    return out



COL_CITAS = ('citations', 'total citations', 'citas', 'citation count')
COL_PAGINA = ('page', 'url', 'pages', 'página', 'cited page')
COL_CONSULTA = ('grounding query', 'grounding queries', 'query', 'consulta')
COL_FECHA = ('date', 'fecha')


def _entero(v):
    return int(''.join(c for c in str(v or '') if c.isdigit()) or 0)


def leer_csv_bing(texto):
    """Resume un CSV de AI Performance por sus cabeceras. No hay API documentada para este informe. Si las cabeceras no
    se reconocen se para: adivinar columnas sería inventar el dato. De las consultas solo se guarda cuántas hay."""
    texto = texto.lstrip('\ufeff')
    cabecera = texto.splitlines()[0] if texto.strip() else ''
    sep = max(',;\t', key=cabecera.count)
    filas = list(csv.DictReader(io.StringIO(texto), delimiter=sep))
    columnas = {(c or '').strip().lower(): c for c in (filas[0] if filas else {})}

    def col(nombres):
        return next((columnas[n] for n in nombres if n in columnas), None)
    citas = col(COL_CITAS)
    if not citas or not (col(COL_PAGINA) or col(COL_CONSULTA) or col(COL_FECHA)):
        raise SinDatos(f'cabeceras no reconocidas en el CSV de Bing: {sorted(columnas)}')
    if col(COL_PAGINA):
        paginas, tipos = {}, {}
        for f in filas:
            ruta = urllib.parse.urlsplit(f[col(COL_PAGINA)].strip()).path or '/'
            paginas[ruta] = paginas.get(ruta, 0) + _entero(f[citas])
        for ruta, n in paginas.items():
            tipo = gsc.tipo_de_pagina(gsc.ORIGEN + ruta)
            tipos[tipo] = tipos.get(tipo, 0) + n
        top = sorted(([p, n] for p, n in paginas.items()), key=lambda x: (-x[1], x[0]))[:TOPE_PAGINAS]
        return {'paginas': {'citas': sum(paginas.values()), 'distintas': len(paginas), 'tipos': tipos, 'top': top}}
    total = sum(_entero(f[citas]) for f in filas)
    if col(COL_CONSULTA):
        return {'consultas': {'citas': total, 'distintas': len(filas)}}
    try:  # «9/29/2026 12:00:00 AM», visto en la exportación real del 29/12/2026
        dias = {dt.datetime.strptime(f[col(COL_FECHA)].split()[0], '%m/%d/%Y').date(): _entero(f[citas]) for f in filas}
    except (ValueError, IndexError) as e:
        raise SinDatos('fecha no reconocida en el CSV de Bing') from e
    if (max(dias) - min(dias)).days + 1 != len(filas):  # un hueco no es un cero, y delata un día y mes cambiados
        raise SinDatos('el CSV diario de Bing no trae días seguidos')
    return {'dias': dias}


def importar_bing(textos, hoy):
    """Lo que hay que guardar de los CSV de AI Performance: citas de cada semana completa y reparto por página del
    periodo que cubre el CSV diario."""
    partes = {}
    for texto in textos:
        partes.update(leer_csv_bing(texto))
    dias = partes.pop('dias', None)
    if not dias:
        raise SinDatos('falta el CSV por día: sin él no se sabe qué periodo cubren los demás')
    partes['diario'] = {'citas': sum(dias.values())}
    nuevo = {'semanas': {}, 'bing_ia': {f'{min(dias)}/{max(dias)}': partes}}
    # Con el retraso de la fuente: un viernes recién publicado aún puede cambiar, y lo guardado no se vuelve a bajar.
    for a, b in semanas_cerradas(hoy, (hoy - min(dias)).days // 7 + 1, RETRASO['copilot']):
        if a >= min(dias) and b <= max(dias):
            citas = sum(dias[a + dt.timedelta(days=i)] for i in range(7))
            nuevo['semanas'][a.isoformat()] = {'copilot': {'citas': citas, 'capturado': hoy.isoformat()}}
    return nuevo


# --- almacén -----------------------------------------------------------------------------------------------------

def _vacio():
    return {'version': 1, 'semanas': {}, 'bing_ia': {}}


def _cargar(datos):
    return json.loads(datos) if datos else _vacio()


def leer_historico(archivo=None):
    if archivo:
        return _cargar(archivo.read_text(encoding='utf-8') if archivo.exists() else None)
    return _cargar(catalogo_estado.leer(FICHERO))


def fundir(historico, nuevo):
    """Añade lo nuevo por semana y fuente sin tocar lo ya guardado de las demás."""
    for semana, fuentes in nuevo.get('semanas', {}).items():
        historico['semanas'].setdefault(semana, {}).update(fuentes)
    for periodo, partes in nuevo.get('bing_ia', {}).items():
        historico['bing_ia'].setdefault(periodo, {}).update(partes)
    historico['semanas'] = dict(sorted(historico['semanas'].items()))
    return historico


def guardar(nuevo, archivo=None):
    def rehacer(anterior):
        return (json.dumps(fundir(_cargar(anterior), nuevo), ensure_ascii=False, separators=(',', ':'),
                           sort_keys=True) + '\n').encode()
    if archivo:
        archivo.write_bytes(rehacer(archivo.read_bytes() if archivo.exists() else None))
    else:
        catalogo_estado.escribir(FICHERO, b'', 'Visibilidad: semanas medidas', rehacer=rehacer)


# --- recogida ----------------------------------------------------------------------------------------------------

LECTORES = {'gsc': leer_gsc, 'cloudflare': leer_cloudflare, 'goatcounter': leer_goatcounter, 'bing': leer_bing}


def recoger(historico, fuentes, n, hoy, lectores=None, rehacer=False):
    """(nuevo, fallos): solo lo que falta o quedó a medias (`pendiente`); con `rehacer`, todo. Un fallo de una fuente no impide guardar las demás."""
    lectores = lectores or LECTORES
    nuevo, fallos = {'semanas': {}}, []
    for fuente in fuentes:
        for a, b in semanas_cerradas(hoy, n, RETRASO[fuente]):
            previo = historico['semanas'].get(a.isoformat(), {}).get(fuente)
            if previo is not None and not rehacer and not previo.get('pendiente'):
                continue
            if fuente == 'cloudflare' and a < hoy - dt.timedelta(days=CF_DIAS):
                break
            try:
                dato = lectores[fuente](a, b)
            except SinDatos as e:
                fallos.append(f'{fuente} {a}: {e}')
                break
            if dato.get('pendiente'):
                fallos.append(f'{fuente} {a}: {dato["pendiente"]}')
            dato['capturado'] = hoy.isoformat()
            nuevo['semanas'].setdefault(a.isoformat(), {})[fuente] = dato
            print(f'{fuente} {a} a {b}: guardado', flush=True)
    return nuevo, fallos


def foto_del_sitio(inspecciones, urls):
    """Páginas publicadas por tipo (sitemap) y muestra de indexación por tipo, del día de la medición."""
    publicadas = {}
    for u in urls:
        t = gsc.tipo_de_pagina(u)
        publicadas[t] = publicadas.get(t, 0) + 1
    indexacion = {}
    for i in inspecciones:
        fila = indexacion.setdefault(gsc.tipo_de_pagina(i['url']), {'miradas': 0, 'indexadas': 0})
        fila['miradas'] += 1
        fila['indexadas'] += i.get('veredicto') == 'PASS'
    return {'publicadas': publicadas, 'indexacion': indexacion}


# --- informe -----------------------------------------------------------------------------------------------------

NOMBRES = {'fija': 'portadas y fijas', 'categoria': 'género', 'genero': 'género (URL antigua)', 'paginacion': 'paginación', 'articulo': 'artículo',
           'pantalla': 'en pantalla', 'persona': 'otras personas', 'atlas': 'atlas literario'}


def _n(v):
    return '—' if v is None else f'{v:,.0f}'.replace(',', '.')


def _pct(v):
    return '—' if v is None else f'{100 * v:.2f} %'.replace('.', ',')


def _cambio(ahora, antes, minimo=30):
    """Variación en %, solo si la base tiene volumen: con menos de `minimo` el porcentaje es ruido."""
    if ahora is None or antes is None:
        return '—'
    if antes < minimo:
        return 'poca base'
    return f'{100 * (ahora - antes) / antes:+.0f} %'


def _get(d, *claves):
    for c in claves:
        d = d.get(c) if isinstance(d, dict) else None
    return d


def _ultima(historico, fuente):
    return max((s for s, f in historico['semanas'].items() if fuente in f), default=None)


def _anteriores(historico, semana, fuente, *claves, n=4):
    """Valores de las n semanas anteriores (consecutivas en calendario); None donde no hay dato."""
    a = dt.date.fromisoformat(semana)
    return [_get(historico['semanas'], (a - dt.timedelta(days=7 * i)).isoformat(), fuente, *claves)
            for i in range(1, n + 1)]


def _media(valores):
    hay = [v for v in valores if v is not None]
    return sum(hay) / len(hay) if len(hay) == len(valores) and hay else None


def _errores(datos, bot):
    """(mal, 404, total) de un bot en una semana de Cloudflare.

    Con muestreo 1 de cada 100, una sola petición real figura como 100: se exigen al menos 5 observadas."""
    b = _get(datos, 'bots', bot)
    if b is None:
        return 0, 0, 0
    mal = b.get('bloqueadas', 0) + b.get('error_servidor', 0)
    return (0 if mal < 5 * (datos.get('muestreo') or 1) else mal, b.get('no_encontradas', 0),
            sum(v for k, v in b.items() if k != 'proposito'))


def senales(historico):
    """Señales con regla fija y volumen mínimo: {regla, objeto, valor, objetivo, semana, texto}.

    Dicen dónde mirar; no afirman la causa. `regla` None es solo informativa: no pide actuar."""
    out = []

    def senal(regla, objeto, valor, objetivo, texto):
        out.append({'regla': regla, 'objeto': objeto, 'valor': valor, 'objetivo': objetivo, 'semana': s, 'texto': texto})
    s = _ultima(historico, 'cloudflare')
    for nombre in sorted(_get(historico['semanas'], s, 'cloudflare', 'bots') or {}) if s else ():
        mal, perdidas, total = _errores(historico['semanas'][s]['cloudflare'], nombre)
        if total >= VOLUMEN_BOT and mal / total > MAX_ERRORES:
            senal('bot-errores', nombre, mal / total, MAX_ERRORES,
                  f'**{nombre}** recibió {_n(mal)} respuestas 401/403/429/5xx de {_n(total)} '
                       f'({_pct(mal / total)}): revisar el cortafuegos de Cloudflare y los errores del servidor.')
        if total >= VOLUMEN_BOT and perdidas / total > MAX_404:
            senal('bot-404', nombre, perdidas / total, MAX_404,
                  f'**{nombre}** pidió {_n(perdidas)} URL inexistentes de {_n(total)} '
                       f'({_pct(perdidas / total)}): revisar enlaces rotos y redirecciones.')
    s = _ultima(historico, 'gsc')
    if s:
        for bloque, donde in (('web', 'Google'), ('ia', 'las funciones de IA de Google')):
            d = _get(historico['semanas'], s, 'gsc', bloque)
            if not d:
                continue
            cobertura = d['cobertura']['impresiones']
            if cobertura is not None and cobertura < COBERTURA_MINIMA:
                senal(None, bloque, cobertura, COBERTURA_MINIMA,
                      f'El reparto por tipo en {donde} solo explica el {_pct(cobertura)} de las impresiones: esta '
                           'semana no se comparan los tipos.')
                continue
            anterior = (dt.date.fromisoformat(s) - dt.timedelta(days=7)).isoformat()
            tipos = set(d['tipos']) | set(_get(historico['semanas'], anterior, 'gsc', bloque, 'tipos') or {})
            for tipo in sorted(tipos):
                ahora = _get(d, 'tipos', tipo, 'impresiones')
                previas = _anteriores(historico, s, 'gsc', bloque, 'tipos', tipo, 'impresiones')
                if None in previas or min(previas) < 200:
                    continue
                caida = ('caida-google', f'{bloque}:{tipo}', ahora or 0, MINIMO_CAIDA * min(previas))
                if ahora is None:  # sin filas no es cero: con cobertura parcial pueden ser las que Google no devolvió
                    senal(*caida, f'**{NOMBRES.get(tipo, tipo)}**: sin filas en {donde}; la peor de las 4 semanas '
                               f'anteriores tuvo {_n(min(previas))} impresiones. Google puede no devolver todas: '
                               'confirmar en Search Console si ha desaparecido.')
                elif ahora < MINIMO_CAIDA * min(previas):
                    senal(*caida, f'**{NOMBRES.get(tipo, tipo)}**: {_n(ahora)} impresiones en {donde}, más de '
                               f'un 30 % por debajo de la peor de las 4 semanas anteriores ({_n(min(previas))}).')
    for tipo, f in sorted((_get(historico['semanas'], s, 'sitio', 'indexacion') or {}).items()) if s else ():
        if f['miradas'] >= MUESTRA_INDEXACION and f['indexadas'] / f['miradas'] < MINIMO_INDEXADAS:
            senal('indexacion', tipo, f['indexadas'] / f['miradas'], MINIMO_INDEXADAS,
                  f'**{NOMBRES.get(tipo, tipo)}**: {f["indexadas"]} de {f["miradas"]} páginas miradas están '
                       'indexadas. La muestra es pequeña: confirmar en Search Console antes de actuar.')
    return out


def avisos(historico):
    return [x['texto'] for x in senales(historico)]


FUENTE_DE = {'bot-errores': 'cloudflare', 'bot-404': 'cloudflare', 'caida-google': 'gsc', 'indexacion': 'sitio'}


def medir(historico, regla, objeto, semana):
    """(numerador, denominador) de lo que vigila una regla en una semana, o None si esa semana no se puede medir.

    Permite juntar varias semanas: la proporción del total, no la media de proporciones."""
    d = _get(historico['semanas'], semana, FUENTE_DE[regla])
    if d is None:
        return None
    if FUENTE_DE[regla] == 'cloudflare':
        mal, perdidas, total = _errores(d, objeto)
        return ((mal if regla == 'bot-errores' else perdidas), total) if total else None
    if regla == 'indexacion':
        f = _get(d, 'indexacion', objeto)
        return (f['indexadas'], f['miradas']) if f and f['miradas'] else None
    bloque, tipo = objeto.split(':', 1)
    cobertura = _get(d, bloque, 'cobertura', 'impresiones')
    if not _get(d, bloque) or (cobertura is not None and cobertura < COBERTURA_MINIMA):
        return None
    return _get(d, bloque, 'tipos', tipo, 'impresiones') or 0, 1


def atraso(historico, hoy, fuente):
    """Semanas cerradas sin medir desde la última de esa fuente; None si nunca se midió."""
    ultima = _ultima(historico, fuente)
    if ultima is None:
        return None
    esperada = semanas_cerradas(hoy, 1, RETRASO[fuente])[0][0]
    return max(0, (esperada - dt.date.fromisoformat(ultima)).days // 7)


def _tabla(cabecera, filas):
    return ['| ' + ' | '.join(cabecera) + ' |', '|' + '---|' * len(cabecera),
            *('| ' + ' | '.join(str(c) for c in f) + ' |' for f in filas), '']


def _rango(semana):
    a = dt.date.fromisoformat(semana)
    return f'{a:%d/%m/%Y} a {a + dt.timedelta(days=6):%d/%m/%Y}'


def _informe_google(h):
    s = _ultima(h, 'gsc')
    if not s:
        return ['## Google', '', 'Sin datos todavía.', '']
    d = h['semanas'][s]['gsc']
    out = [f'## Google: aparición y clics ({_rango(s)})', '']
    filas = []
    for clave, nombre in (('web', 'Búsqueda web'), ('ia', 'Funciones de IA (AI Overviews, AI Mode)'),
                          *gsc.SUPERFICIES.items()):
        b = d.get(clave)
        if not b:
            continue
        for campo in ('impresiones', 'clics'):
            prev = _anteriores(h, s, 'gsc', clave, campo)
            filas.append([f'{nombre}: {campo}', _n(b[campo]), _cambio(b[campo], prev[0]), _cambio(b[campo], _media(prev))])
        filas.append([f'{nombre}: CTR', _pct(b['clics'] / b['impresiones'] if b['impresiones'] else None), '', ''])
    out += _tabla(['Indicador', 'Semana', 'Frente a la anterior', 'Frente a la media de 4'], filas)
    publicadas = _get(h['semanas'], s, 'sitio', 'publicadas') or {}
    indexacion = _get(h['semanas'], s, 'sitio', 'indexacion') or {}
    visitas = _get(h['semanas'], s, 'goatcounter', 'tipos_asistentes')
    web, ia = d['web']['tipos'], (d.get('ia') or {}).get('tipos') or {}
    filas = []
    for t in sorted(set(web) | set(ia), key=lambda t: -(ia.get(t) or {}).get('impresiones', 0)):
        w, i, pub, idx = web.get(t) or {}, ia.get(t) or {}, publicadas.get(t), indexacion.get(t)
        filas.append([NOMBRES.get(t, t), _n(pub), f'{idx["indexadas"]}/{idx["miradas"]}' if idx else '—',
                      _n(w.get('impresiones', 0)), _n(w.get('clics', 0)), _n(i.get('impresiones', 0)),
                      _n(i.get('clics', 0)), _n(100 * i.get('impresiones', 0) / pub) if pub else '—',
                      _n(visitas.get(t, 0)) if visitas is not None else '—'])
    out += ['### Qué tipo de contenido se ve más', '',
            'Ordenado por impresiones en la IA de Google. «Por 100 páginas» permite comparar tipos con distinto número '
            'de páginas publicadas.', '']
    out += _tabla(['Tipo', 'Publicadas', 'Indexadas (muestra)', 'Impresiones web', 'Clics web', 'Impresiones IA',
                   'Clics IA', 'Impr. IA por 100 páginas', 'Visitas desde asistentes'], filas)
    if d.get('ia'):
        out += ['<details><summary>Páginas con más impresiones en la IA de Google</summary>', '']
        out += _tabla(['Página', 'Impresiones', 'Clics'], [[p, _n(i), _n(c)] for p, c, i in d['ia']['top']])
        out += ['</details>', '']
    cob = d['web']['cobertura']
    out += [f'El reparto por tipo explica el {_pct(cob["clics"])} de los clics y el {_pct(cob["impresiones"])} de las '
            'impresiones web. Puede no ser el 100 %: Google cuenta distinto por página que por propiedad y puede no '
            'devolver todas las filas.', '']
    return out


def _informe_rastreo(h):
    s = _ultima(h, 'cloudflare')
    if not s:
        return ['## Rastreo de bots', '', 'Sin datos todavía.', '']
    d = h['semanas'][s]['cloudflare']
    filas = []
    orden = {'buscador': 0, 'respuesta de IA': 1, 'entrenamiento': 2}
    for nombre, b in sorted(d['bots'].items(), key=lambda x: (orden[x[1]['proposito']], -x[1]['servidas'])):
        prev = _anteriores(h, s, 'cloudflare', 'bots', nombre, 'servidas', n=1)[0]
        filas.append([b['proposito'], nombre, _n(b['servidas']), _cambio(b['servidas'], prev), _n(b.get('no_encontradas', 0)),
                      _n(b.get('bloqueadas', 0)), _n(b.get('error_servidor', 0))])
    vistos = set(d['bots'])
    ausentes = [n for n in PROPOSITO if n not in vistos and not n.endswith('-Extended')]
    out = [f'## Rastreo de bots verificados por Cloudflare ({_rango(s)})', '',
           'Peticiones, no páginas distintas. Rastrear no implica indexar, citar ni recomendar.', '']
    out += _tabla(['Para qué', 'Bot', 'Servidas', 'Frente a la anterior', '404/410', 'Bloqueadas', '5xx'], filas)
    if ausentes:
        out += ['Sin peticiones verificadas esta semana: ' + ', '.join(ausentes) + '. No demuestra un bloqueo.', '']
    sin_verificar = [(n, v) for n, v in sorted(d['sin_verificar'].items(), key=lambda x: -x[1]) if v >= 50]
    if sin_verificar:
        out += ['Con el nombre de un bot pero sin verificar (pueden ser imitadores o bots que Cloudflare no verifica): '
                + ', '.join(f'{n} {_n(v)}' for n, v in sin_verificar) + '.', '']
    if d['otros_verificados']:
        out += ['Otros bots verificados, según la categoría de Cloudflare: ' + ', '.join(
            f'{n} {_n(v)}' for n, v in sorted(d['otros_verificados'].items(), key=lambda x: -x[1])[:6]) + '.', '']
    if d.get('muestreo') and d['muestreo'] > 1.5:
        out += [f'Cifras estimadas por Cloudflare con un muestreo medio de 1 de cada {d["muestreo"]:.0f}: las pequeñas '
                'no son fiables.', '']
    previa = _anteriores(h, s, 'cloudflare', 'muestreo', n=1)[0]
    if previa and previa > 1.5:
        out += [f'La semana anterior se midió con un muestreo de 1 de cada {previa:.0f}: su comparación es orientativa.', '']
    return out


def _informe_visitas(h):
    s = _ultima(h, 'goatcounter')
    if not s:
        return ['## Visitas', '', 'Sin datos todavía.', '']
    d = h['semanas'][s]['goatcounter']
    out = [f'## Visitas efectivas ({_rango(s)})', '']
    filas = []
    for clave, que in (('asistentes', 'Asistente'), ('buscadores', 'Buscador')):
        for nombre, n in sorted(d[clave].items(), key=lambda x: -x[1]):
            prev = _anteriores(h, s, 'goatcounter', clave, nombre)
            filas.append([que, nombre, _n(n), _cambio(n, prev[0]), _cambio(n, _media(prev))])
    out += _tabla(['Origen', 'Nombre', 'Visitas', 'Frente a la anterior', 'Frente a la media de 4'], filas)
    out += [f'De {_n(d["total"])} visitas, {_n(d["sin_referente"])} llegaron sin referente. Las de asistentes son un '
            'mínimo: muchas aplicaciones no lo envían. Un clic en AI Overviews cuenta como Google y uno en Copilot '
            'dentro de Bing, como Bing.', '']
    if d['top_asistentes']:
        out += ['<details><summary>Páginas a las que llegan desde asistentes</summary>', '']
        out += _tabla(['Página', 'Visitas'], [[p, _n(n)] for p, n in d['top_asistentes']]) + ['</details>', '']
    return out


def _informe_bing(h):
    out = []
    s = _ultima(h, 'bing')
    if s:
        d = h['semanas'][s]['bing']
        out += [f'## Bing: aparición, clics e índice ({_rango(s)})', '']
        filas = []
        for campo in ('impresiones', 'clics', 'indexadas', 'rastreadas'):
            prev = _anteriores(h, s, 'bing', campo)
            filas.append([{'indexadas': 'páginas en el índice (último día)', 'rastreadas': 'páginas rastreadas'}.get(campo, campo),
                          _n(d.get(campo)), _cambio(d.get(campo), prev[0]), _cambio(d.get(campo), _media(prev))])
        out += _tabla(['Indicador', 'Semana', 'Frente a la anterior', 'Frente a la media de 4'], filas)
        if d.get('error_4xx') is not None:
            out += [f'Al rastrear, Bing recibió {_n(d["error_4xx"])} respuestas 4xx y {_n(d["error_5xx"])} 5xx.', '']
    else:
        out += ['## Bing', '', 'Sin datos todavía.', '']
    out += ['## Citas en Copilot (Bing AI Performance)', '']
    s = _ultima(h, 'copilot')
    if s:
        semanas = [(s, _get(h['semanas'], s, 'copilot', 'citas'))]
        for i, n in enumerate(_anteriores(h, s, 'copilot', 'citas', n=5), 1):
            semanas.append(((dt.date.fromisoformat(s) - dt.timedelta(days=7 * i)).isoformat(), n))
        out += _tabla(['Semana', 'Citas', 'Frente a la anterior'],
                      [[_rango(a), _n(n), _cambio(n, semanas[i + 1][1])] for i, (a, n) in enumerate(semanas[:-1])])
    if not h['bing_ia']:
        return out + ([] if s else ['Sin datos todavía.', ''])
    periodo = max(h['bing_ia'], key=lambda p: p.split('/')[1])
    a, b = (dt.date.fromisoformat(x) for x in periodo.split('/'))
    paginas = h['bing_ia'][periodo].get('paginas')
    if paginas:
        out += [f'Del {a:%d/%m/%Y} al {b:%d/%m/%Y}: {_n(h["bing_ia"][periodo]["diario"]["citas"])} citas. Bing '
                f'atribuye {_n(paginas["citas"])} a {_n(paginas["distintas"])} páginas. Por tipo: ' + ', '.join(
                    f'{NOMBRES.get(t, t)} {_n(n)}' for t, n in sorted(paginas['tipos'].items(), key=lambda x: -x[1])) + '.',
                '', '<details><summary>Páginas más citadas</summary>', '',
                *_tabla(['Página', 'Citas'], [[p, _n(n)] for p, n in paginas['top']]), '</details>', '']
    return out + ['Son citas mostradas, no visitas.', '']


def informe(h, hoy):
    hay = avisos(h)
    out = ['# Visibilidad en buscadores e IA', '', f'Medido el {hoy:%d/%m/%Y}. Semanas de sábado a viernes.', '',
           '## Qué mirar esta semana', '']
    out += [f'- {a}' for a in hay] or ['- Ninguna señal supera los umbrales fijados en las fuentes disponibles.']
    for fuente, dias in RETRASO.items():
        esperada = semanas_cerradas(hoy, 1, dias)[0][0].isoformat()
        ultima = _ultima(h, fuente)
        if ultima is None or ultima < esperada:
            out.append(f'- Faltan datos de **{fuente}** de la semana {_rango(esperada)}'
                       + (f' (último: {_rango(ultima)}).' if ultima else ' (nunca medido).'))
    out.append('')
    out += _informe_google(h) + _informe_visitas(h) + _informe_rastreo(h) + _informe_bing(h)
    out += ['## Lo que estos datos no dicen', '',
            '- **Recomendación**: ninguna fuente indica si un asistente recomienda los libros; no se estima.',
            '- **Causa**: una subida o bajada no demuestra qué cambio la produjo.',
            '- Las cifras de las distintas fuentes no se suman: miden hechos distintos.', '']
    return '\n'.join(out)


def _ruta_escritura(ruta):
    """Ruta de argv resuelta, solo dentro del directorio de trabajo (Sonar S8707: ruta de argv sin acotar)."""
    if ruta is None:
        return None
    real = ruta.resolve()
    if real.is_relative_to(Path.cwd().resolve()):
        return real
    raise SystemExit(f'La ruta debe quedar dentro del directorio de trabajo: {real}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--archivo', type=Path)
    sub = ap.add_subparsers(dest='orden', required=True)
    r = sub.add_parser('recoger')
    r.add_argument('--fuentes', default=','.join(LECTORES))
    r.add_argument('--semanas', type=int, default=4)
    r.add_argument('--rehacer', action='store_true', help='vuelve a medir y sustituye las semanas ya guardadas')
    r.add_argument('--parcial', type=Path, help='deja lo nuevo en este fichero en vez de guardarlo (job sin escritura)')
    r.add_argument('--gsc-json', type=Path, help='salida de gsc_rendimiento.py: añade indexación y páginas publicadas')
    g = sub.add_parser('fundir')
    g.add_argument('parcial', type=Path)
    i = sub.add_parser('importar-bing')
    i.add_argument('csv', type=Path, nargs='+')
    f = sub.add_parser('informe')
    f.add_argument('--salida', type=Path)
    args = ap.parse_args(argv)
    archivo = _ruta_escritura(args.archivo)
    hoy = dt.datetime.now(dt.timezone.utc).date()
    if args.orden == 'informe':
        texto = informe(leer_historico(archivo), hoy)
        salida = _ruta_escritura(args.salida)
        if salida:
            salida.write_text(texto, encoding='utf-8')
        else:
            sys.stdout.reconfigure(encoding='utf-8')
            print(texto)
        return 0
    if args.orden == 'fundir':
        nuevo = json.loads(args.parcial.read_text(encoding='utf-8'))
        if nuevo['semanas']:
            guardar(nuevo, archivo)
        return 0
    if args.orden == 'importar-bing':
        try:
            nuevo = importar_bing([ruta.read_text(encoding='utf-8-sig') for ruta in args.csv], hoy)
        except SinDatos as e:
            print(e, file=sys.stderr)
            return 1
        guardar(nuevo, archivo)
        print(f'Importadas {len(nuevo["semanas"])} semanas de citas')
        return 0
    fuentes = [x for x in args.fuentes.split(',') if x]
    if set(fuentes) - set(LECTORES):
        ap.error(f'fuentes válidas: {", ".join(LECTORES)}')
    parcial = _ruta_escritura(args.parcial)  # antes de medir: una ruta mala no tira una medición entera
    nuevo, fallos = recoger(leer_historico(archivo), fuentes, args.semanas, hoy, rehacer=args.rehacer)
    if args.gsc_json and args.gsc_json.is_file():
        semana = semanas_cerradas(hoy, 1, RETRASO['gsc'])[0][0].isoformat()
        dato = json.loads(args.gsc_json.read_text(encoding='utf-8'))
        try:
            urls = gsc.urls_del_sitemap()
        except (OSError, ValueError, SyntaxError, http.client.HTTPException) as e:  # ParseError de XML es SyntaxError
            urls = []
            fallos.append(f'sitemap: {type(e).__name__}')
        nuevo['semanas'].setdefault(semana, {})['sitio'] = foto_del_sitio(dato.get('inspecciones') or [], urls)
    if parcial:
        parcial.write_text(json.dumps(nuevo, ensure_ascii=False), encoding='utf-8')
    elif nuevo['semanas']:
        guardar(nuevo, archivo)
    else:
        print('Nada nuevo que guardar')
    for x in fallos:
        print(f'::warning::visibilidad sin {x}')
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
