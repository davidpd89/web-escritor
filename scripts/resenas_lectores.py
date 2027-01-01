#!/usr/bin/env python3
"""Reseñas de lectores para posicionamiento: escaneo -> ChatGPT -> ficha (decisión de David, 23/12/2026).

Las reseñas NO las escribe Claude. Tres fases, cada una con su cola por libro, su estado y su reintento (la misma
arquitectura que scripts/reading-texts.py):

  escanear     Sin navegador (David, 25/12): las opiniones de la ficha de Amazon.es, que ya guarda el lector
               (scripts/amazon_fichas_completas.py) o se piden una vez; si traen poco texto, las de Goodreads por ISBN.
               Se comprueba que la página es del libro y se respetan robots.txt y 429/Retry-After. El texto ajeno queda
               en el almacén local, con su fuente y URL (fuera de git: no se publica). Prioridad: libros con más
               valoraciones en data/reading-amazon-audit.json, uno por obra.
  transformar  Una conversación de ChatGPT por libro (scripts/gpt-consulta.mjs; nunca los Edge 9240 ni 9261) con
               el bloque de opiniones y los datos de la ficha. Prompt versionado en config/resenas-lectores.json.
               La puerta de calidad (`contrato`) mide el solapamiento con las opiniones y la sinopsis; si falla, se
               repregunta en el mismo chat con los fallos.
  publicar     Lleva las reseñas que pasan la puerta a data/reading-resenas/<id>.json en un árbol limpio de
               origin/main, con commit de identidad bot, PR, regeneración de páginas en Actions y auto-merge.
               Con --aqui las escribe en este árbol (prueba manual, sin PR).
  estado       Resumen de la cola.
  bucle        escanear + transformar + publicar (lo que corre la tarea de Windows, que se deja DESACTIVADA).

  python scripts/resenas_lectores.py escanear --n 10
  GPT_PUERTO=9263 python scripts/resenas_lectores.py transformar --n 10
  python scripts/resenas_lectores.py publicar [--aqui]

Almacén: %LOCALAPPDATA%\\web-escritor\\resenas (RESENAS_ALMACEN lo cambia): opiniones/<id>.json, textos/<id>.json y
estado.json. Las opiniones guardan solo texto, estrellas, país, fuente y URL de la página: ni nombres ni perfiles de
quien las escribió.
"""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import html
import json
import os
import random
import re
import socket
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_fichas_completas as fichas  # noqa: E402
import gh_listas  # noqa: E402
import portada_provisional  # noqa: E402
import resenas_piloto as piloto  # noqa: E402  (listas del contrato del piloto y carga del catálogo)
import textos_casi_duplicados as tcd  # noqa: E402
from reading_amazon_market import edge_extract, page_is_captcha  # noqa: E402

CONFIG = ROOT / 'config' / 'resenas-lectores.json'
AUDITORIA = ROOT / 'data' / 'reading-amazon-audit.json'
DESTINO = 'data/reading-resenas'
FICHAS = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'amazon-fichas-estado/reading-amazon-audit/completas'
EDGE = os.environ.get('RESENAS_EDGE_EXE', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
PUERTOS_PROHIBIDOS = {9240, 9261}   # libros y fichas: el escaneo y la transformación nunca los tocan
RRSS_TOOLS = Path(os.environ.get('RRSS_TOOLS', r'C:\GIT\RRSS_DavidPorto\tools'))
FALLO_GPT = 'gpt-consulta salió con'
PLAZO_CONSULTA_MIN = 7               # menos que la tanda (20 min): una consulta colgada no se la come entera
MAX_INTENTOS = 3                    # fallos de escaneo o de transformación antes de aparcar el libro
BOT = {'GIT_AUTHOR_NAME': 'github-actions[bot]', 'GIT_COMMITTER_NAME': 'github-actions[bot]',
       'GIT_AUTHOR_EMAIL': '41898282+github-actions[bot]@users.noreply.github.com',
       'GIT_COMMITTER_EMAIL': '41898282+github-actions[bot]@users.noreply.github.com'}
RAMA = 'automation/reading-catalogue-resenas-'
# Además de las listas del piloto: ni plataformas ni polémica en el texto publicado.
PLATAFORMAS = [r'\bamazon\b', r'\bgoodreads\b', r'\bkindle\b', r'\bcompra verificada\b', r'\blecturalia\b',
               r'\bbabelio\b', r'\bcasa del libro\b', r'\bfnac\b', r'\bblog\w*', r'\bbooktub\w*', r'\bbookstagram\w*',
               r'\bwebs? de rese[ñn]as\b', r'\bportal(es)? de (rese[ñn]as|lectura)\b', r'\brese[ñn]as? (en|de) internet\b',
               r'\bforos? de lectores\b']
UA_ROBOTS = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36 Edg/131.0'
POLEMICA = [r'pol[eé]mic', r'\bcr[ií]ticas? (negativ|dur)', r'\bdetractor', r'\bhaters?\b', r'\bno (es|será) para todos\b']
# Aperturas de molde: la prueba del 23/12 repitió el mismo esqueleto en los 10 textos (ambientación, personajes,
# escritura, a quién le gusta). Con miles de fichas eso es una plantilla: se rechaza al inicio de párrafo.
MOLDE = [r'^la ambientaci[oó]n (es|constituye) uno de los (grandes|principales) atractivos',
         r'^los personajes aportan', r'^la (escritura|prosa) de [^.]{1,60}? (destaca|combina)',
         r'\bes una elecci[oó]n especialmente acertada para', r'\bresulta especialmente atractiv[oa] para',
         r'\bconstituye una lectura especialmente atractiva para',
         r'\buno de los (?:grandes|mayores) (?:atractivos|aciertos)\b']
# 25/12 (t23): «especialmente» sale 32 veces en los 80 párrafos de 15 de las 16 reseñas guardadas.
MAX_ESPECIALMENTE = 2


def cargar_config(ruta=CONFIG):
    return json.loads(Path(ruta).read_text(encoding='utf-8'))


def almacen():
    base = os.environ.get('RESENAS_ALMACEN') or Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'web-escritor' / 'resenas'
    base = Path(base)
    for sub in ('opiniones', 'textos'):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def leer(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return defecto


def escribir(ruta, valor):
    ruta = Path(ruta)
    tmp = ruta.with_suffix(ruta.suffix + '.tmp')
    tmp.write_text(json.dumps(valor, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    os.replace(tmp, ruta)


def hoy():
    return dt.date.today().isoformat()


# --- cola --------------------------------------------------------------------------------------------------------

BUSCA_OPINIONES = re.compile(r'opini[oó]n|rese[ñn]a|cr[ií]tica|resumen|sinopsis|de qu[eé] trata|merece la pena')
CASI_ARRIBA = 4, 15                # puestos desde los que una ficha mejor gana clics
CASI_IMPRESIONES = 100
DEMANDA_DIAS = 7                    # Search Console se descarga una vez por semana (gsc-sitemaps.yml, los lunes)


def demanda_de(informe):
    """{id: impresiones} de las fichas que Google enseña a quien busca opiniones, reseñas o de qué trata un libro.

    Detrás de todas ellas (peso menor que 1) van las que salen a menudo entre los puestos 4 y 15: el 01/01 eran 474 libros con
    152.878 impresiones y solo 87 tenían reseñas."""
    suma = {}
    for fila in informe.get('consultas_paginas') or []:
        url = next((k for k in fila['keys'] if k.startswith('http')), '')
        isbn = re.search(r'/recomendaciones/libros/.*(97[89]\d{10})/?$', url)
        if isbn and any(BUSCA_OPINIONES.search(k) for k in fila['keys'] if k != url):
            clave = 'isbn-' + isbn.group(1)
            suma[clave] = suma.get(clave, 0) + int(fila.get('impressions') or 0)
    for fila in informe.get('todas_las_paginas') or []:
        isbn = re.search(r'/recomendaciones/libros/.*(97[89]\d{10})/?$', fila['keys'][0])
        veces = int(fila.get('impressions') or 0)
        if isbn and veces >= CASI_IMPRESIONES and CASI_ARRIBA[0] <= (fila.get('position') or 0) <= CASI_ARRIBA[1]:
            suma.setdefault('isbn-' + isbn.group(1), veces / 10 ** 9)
    return suma


def demanda(base, bajar=None):
    """Lo guardado en `demanda.json`, renovado cada semana con el último informe de Search Console. Sin red, lo que haya."""
    ruta = Path(base) / 'demanda.json'
    guardado = leer(ruta, {}) or {}
    if guardado.get('fecha', '') > (dt.date.today() - dt.timedelta(days=DEMANDA_DIAS)).isoformat():
        return guardado.get('libros') or {}
    try:
        libros = demanda_de((bajar or bajar_informe)())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f'  demanda de búsquedas sin renovar: {type(exc).__name__}', flush=True)
        return guardado.get('libros') or {}
    escribir(ruta, {'fecha': hoy(), 'libros': libros})
    return libros


def bajar_informe():
    run = gh_listas.ultimas(gh, 'run', 'list', '--workflow', 'gsc-sitemaps.yml', '-s', 'success', '--json', 'databaseId', n=1)
    with tempfile.TemporaryDirectory() as tmp:
        gh('run', 'download', str(run[0]['databaseId']), '-n', 'gsc-rendimiento', '-D', tmp)
        return json.loads(next(Path(tmp).rglob('gsc-rendimiento.json')).read_text(encoding='utf-8'))


def prioridad(catalogo, auditoria, buscados=None):
    """Primero los libros cuyas opiniones busca la gente en Google; después, los de más valoraciones en Amazon. Publicados,
    con sinopsis y uno por obra. 25/12: a los buscados no se les pide el número de valoraciones: la auditoría no lo tiene
    en las novedades y dejaba fuera a 416 de los 526 más buscados. Si no hay opiniones, el escaneo los aparta."""
    cola, obras = [], set()
    for clave in sorted(buscados or {}, key=lambda k: (-buscados[k], k)):
        libro = catalogo.get(clave) or {}
        if (portada_provisional.en_la_web(libro) and (libro.get('sinopsis_completa') or '').strip()
                and (libro.get('fecha_publicacion') or '9') <= hoy() and piloto.clave_obra(libro) not in obras):
            obras.add(piloto.clave_obra(libro))
            cola.append((libro, ((auditoria.get(clave) or {}).get('valoracion') or {}).get('numero_valoraciones') or 0))
    cola += [(e['libro'], e['valoracion']['numero_valoraciones']) for e in piloto.seleccionar(catalogo, auditoria, n=10 ** 6)
             if piloto.clave_obra(e['libro']) not in obras]
    return [{'id': libro['id'], 'libro': libro, 'asin': (auditoria.get(libro['id']) or {}).get('asin'), 'valoraciones': n}
            for libro, n in cola]


def marcar(estado, libro_id, fase, valor, cuenta=True, **extra):
    """Con cuenta=False el fallo no es del libro (navegador caído) y no gasta uno de sus intentos."""
    fila = estado.setdefault(libro_id, {})
    previo = fila.get(fase) or {}
    intentos = previo.get('intentos', 0) + (1 if valor == 'error' and cuenta else 0)
    fila[fase] = {'estado': valor, 'fecha': dt.datetime.now().isoformat(timespec='seconds'), 'intentos': intentos, **extra}


def pendiente(estado, libro_id, fase):
    fila = (estado.get(libro_id) or {}).get(fase) or {}
    return fila.get('estado') in (None, 'error') and fila.get('intentos', 0) < MAX_INTENTOS


# --- Edge de ChatGPT -------------------------------------------------------------------------------------------------


def puerto_abierto(puerto):
    try:
        with socket.create_connection(('127.0.0.1', puerto), timeout=0.6):
            return True
    except OSError:
        return False


def matar_perfil(ruta):
    """Cierra a la fuerza solo los Edge de este perfil (nunca un taskkill de msedge: hay otros Edge vivos)."""
    if os.name != 'nt':
        return
    arg = ruta.replace("'", "''")
    script = ("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -and "
              f"$_.CommandLine.Contains('{arg}') }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force "
              "-ErrorAction SilentlyContinue }")
    subprocess.run(['powershell', '-NoProfile', '-Command', script], capture_output=True, timeout=60, check=False)


def abrir_edge(puerto, ruta, *opciones):
    """Abre el Edge de ese perfil si su puerto está cerrado. Devuelve True si lo abrió este proceso (y lo cierra él)."""
    if puerto_abierto(puerto):
        return False
    matar_perfil(ruta)   # uno del mismo perfil vivo sin puerto se queda los arranques nuevos
    subprocess.Popen([EDGE, f'--remote-debugging-port={puerto}', f'--user-data-dir={ruta}', '--no-first-run',
                      '--no-default-browser-check', '--disable-extensions', '--disable-sync',
                      '--disable-background-mode', '--renderer-process-limit=2', '--mute-audio', *opciones],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))
    for _ in range(40):
        if puerto_abierto(puerto):
            return True
        time.sleep(1)
    matar_perfil(ruta)
    raise RuntimeError(f'el Edge {puerto} no abre su puerto')


def pausa(rango):
    time.sleep(random.uniform(*rango))


# --- escaneo -----------------------------------------------------------------------------------------------------

class Bloqueado(Exception):
    """La página pide verificación, responde 401/403 o sigue en 429 tras esperar su Retry-After."""


class NoPermitido(Exception):
    """robots.txt no deja leer esa URL."""


_ROBOTS = {}


def _plano(texto):
    sin_tildes = ''.join(c for c in unicodedata.normalize('NFKD', str(texto or '')) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', sin_tildes.lower()).strip()


def es_del_libro(pagina, libro):
    """¿La página es de ESE libro? Vale el ISBN en el texto, o el título en la cabecera (pestaña o h1) más el
    apellido de una de las personas autoras en el texto. `pagina` = {'cabecera', 'texto'} (JS_PAGINA)."""
    texto = str(pagina.get('texto') or '')
    isbn = isbn_de(libro)
    if isbn and isbn in re.sub(r'(?<=\d)[-\s](?=\d)', '', texto):
        return True
    corto = piloto.titulo_corto(libro.get('titulo'))
    titulos = {_plano(corto), _plano(titulo_busqueda(libro))} - {''}
    cabecera = f" {_plano(pagina.get('cabecera'))} "
    plano = f" {_plano(pagina.get('cabecera'))} {_plano(texto)} "
    apellidos = [_plano(a).split()[-1] for a in libro.get('autores') or [] if _plano(a)]
    return any(f' {t} ' in cabecera for t in titulos) and any(f' {a} ' in plano for a in apellidos)


def dominio(url):
    return urllib.parse.urlsplit(url).netloc.lower().removeprefix('www.')


def permitido(url):
    """robots.txt del sitio para cualquier agente (*). Sin robots legible (5xx, red) o con 401/403, no se entra; un
    404 permite todo (la norma de robots.txt)."""
    p = urllib.parse.urlsplit(url)
    base = f'{p.scheme}://{p.netloc}'
    if base not in _ROBOTS:
        rp = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(base + '/robots.txt', headers={'User-Agent': UA_ROBOTS})
            with urllib.request.urlopen(req, timeout=20) as r:
                rp.parse(r.read().decode('utf-8', 'replace').splitlines())
        except urllib.error.HTTPError as exc:
            rp.parse(['User-agent: *', 'Disallow: /'] if exc.code in (401, 403) or exc.code >= 500 else [])
        except (OSError, ValueError):
            rp.parse(['User-agent: *', 'Disallow: /'])
        _ROBOTS[base] = rp
    return _ROBOTS[base].can_fetch('*', url)


def segundos_retry_after(valor, defecto=60):
    """Retry-After en segundos o como fecha HTTP."""
    if not valor:
        return defecto
    if str(valor).strip().isdigit():
        return int(valor)
    try:
        cuando = email.utils.parsedate_to_datetime(valor)
        return max(0, int((cuando - dt.datetime.now(cuando.tzinfo)).total_seconds()))
    except (TypeError, ValueError):
        return defecto


def titulo_busqueda(libro):
    """Título sin subtítulo ni coletilla: «Las Hijas de la Criada. Premio Planeta 2023 / The Maid…» -> «Las Hijas de
    la Criada»."""
    return re.split(r'\.\s', piloto.titulo_corto(libro.get('titulo')))[0].strip()


def isbn_de(libro):
    return libro.get('isbn13') or re.sub(r'^isbn-', '', libro['id'])


def sumar(opiniones, nuevas, tope):
    """Añade las nuevas sin repetir texto hasta el tope; devuelve cuántas entraron."""
    vistas = {o['texto'][:300] for o in opiniones}
    antes = len(opiniones)
    for o in nuevas:
        if len(opiniones) >= tope:
            break
        if o['texto'][:300] not in vistas:
            vistas.add(o['texto'][:300])
            opiniones.append(o)
    return len(opiniones) - antes


def cuenta_fuentes(opiniones):
    cuenta = {}
    for o in opiniones:
        cuenta[o.get('fuente') or '?'] = cuenta.get(o.get('fuente') or '?', 0) + 1
    return cuenta


def pedir(url, cfg):
    """(url final, HTML) con una petición normal. Respeta robots.txt y espera una vez lo que pida un 429."""
    if not permitido(url):
        raise NoPermitido(url)
    for intento in range(2):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA_ROBOTS, 'Accept-Language': 'es-ES,es;q=0.9'})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.geturl(), r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as exc:
            espera = segundos_retry_after(exc.headers.get('Retry-After'))
            if exc.code == 429 and intento == 0 and espera <= cfg['escaneo']['max_retry_after_s']:
                print(f'  429 en {dominio(url)}: espero {espera} s (Retry-After)', flush=True)
                time.sleep(espera)
                continue
            if exc.code == 404:
                return url, ''
            raise Bloqueado(f'{exc.code} en {dominio(url)}') from exc
    raise Bloqueado(f'429 en {dominio(url)}')


def ficha_amazon(asin):
    """Bloque de la ficha de Amazon: el que ya guardó el lector (fase 2 de docs/PROCESO-CARGA-LIBROS.md) o, si aún no
    está, una petición sin navegador que queda guardada para todos."""
    almacen_fichas = fichas.Almacen(FICHAS)
    if (guardada := almacen_fichas.leer(asin)) and guardada['bloque'].get('opiniones'):
        return guardada['bloque']
    import amazon_plano
    documento = almacen_fichas.guardando(amazon_plano.fetch, hoy)(f'https://www.amazon.es/dp/{asin}')
    if page_is_captcha(documento):
        raise Bloqueado('captcha de Amazon')
    return edge_extract(documento)


def opiniones_amazon(libro, asin):
    """(opiniones, material de apoyo) de la ficha. El material son textos ajenos: ayuda a escribir y no se copia."""
    url, bloque = f'https://www.amazon.es/dp/{asin}', ficha_amazon(asin)
    pagina = {'cabecera': bloque.get('titulo'), 'texto': ' '.join([*(bloque.get('detalles') or {}).values(), *(
        a.get('nombre') or '' for a in bloque.get('firma') or [])])}
    if not es_del_libro(pagina, libro):
        print('  amazon.es: la ficha no es de este libro', flush=True)
        return [], []
    vistas = [{'texto': o['texto'], 'estrellas': o.get('estrellas'), 'pais': o.get('pais') or '', 'fuente': 'amazon.es', 'url': url}
              for o in bloque.get('opiniones') or [] if len(o.get('texto') or '') >= 40]
    return vistas, [t for t in (bloque.get('resumen_opiniones'), bloque.get('bio_editorial')) if t]


def opiniones_goodreads(libro, cfg):
    """Reseñas de la ficha de Goodreads del ISBN: vienen en el JSON de la propia página."""
    url, documento = pedir(f'https://www.goodreads.com/book/isbn/{isbn_de(libro)}', cfg)
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', documento, re.S)
    if '/book/show/' not in url or not m:
        return []   # el ISBN no tiene ficha: Goodreads cae a su buscador
    cabecera = re.search(r'<title>(.*?)</title>', documento, re.S)
    if not es_del_libro({'cabecera': cabecera and html.unescape(cabecera[1]), 'texto': html.unescape(re.sub(r'<[^>]+>', ' ', documento))}, libro):
        return []
    datos = json.loads(m[1])['props']['pageProps'].get('apolloState') or {}
    salida = []
    for clave, r in datos.items():
        if clave.startswith('Review:') and isinstance(r, dict):
            texto = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', r.get('text') or '')).split())
            if len(texto) >= 40:
                salida.append({'texto': texto, 'estrellas': r.get('rating') or None, 'pais': '', 'fuente': 'goodreads', 'url': url.split('?')[0]})
    return salida


def escanear_libro(item, cfg):
    """(opiniones, material). Amazon basta en 4 de cada 5 libros (25/12/2026: 39 de 47 con más de 1.500 caracteres);
    Goodreads solo se pide cuando Amazon se queda corto."""
    libro, tope, opiniones, material = item['libro'], cfg['escaneo']['max_opiniones'], [], []
    if item.get('asin'):
        nuevas, material = opiniones_amazon(libro, item['asin'])
        print(f'  amazon.es: +{sumar(opiniones, nuevas, tope)}', flush=True)
    if len(opiniones) < cfg['escaneo']['min_opiniones'] or sum(len(o['texto']) for o in opiniones) < cfg['escaneo']['min_caracteres_amazon']:
        try:
            print(f'  goodreads: +{sumar(opiniones, opiniones_goodreads(libro, cfg), tope)}', flush=True)
        except (Bloqueado, NoPermitido, OSError, ValueError, KeyError) as exc:  # sin la segunda fuente se sigue con la primera
            print(f'  goodreads falló: {type(exc).__name__}: {str(exc)[:160]}', flush=True)
    return opiniones, material


def escanear(cfg, cola, n, base, estado):
    """Lee los n primeros pendientes, sin navegador. Ante un captcha de Amazon para la pasada y no gasta intentos."""
    hechos = []
    for item in [c for c in cola if pendiente(estado, c['id'], 'escaneo')][:n]:
        if hechos:
            pausa(cfg['escaneo']['pausa_libro_s'])
        print('escaneo', item['id'], piloto.titulo_corto(item['libro'].get('titulo')), flush=True)
        try:
            opiniones, material = escanear_libro(item, cfg)
        except Bloqueado as exc:
            marcar(estado, item['id'], 'escaneo', 'error', cuenta=False, motivo=str(exc)[:200])
            print(f'  {exc}: paro el escaneo', flush=True)
            break
        except Exception as exc:  # noqa: BLE001 - un libro que falla no para la cola
            marcar(estado, item['id'], 'escaneo', 'error', motivo=f'{type(exc).__name__}: {str(exc)[:200]}')
            print('  fallo:', type(exc).__name__, str(exc)[:200], flush=True)
            continue
        cuenta = cuenta_fuentes(opiniones)
        escribir(base / 'opiniones' / f"{item['id']}.json",
                 {'id': item['id'], 'fuente': '+'.join(cuenta) or 'ninguna', 'fuentes': cuenta, 'fecha': hoy(),
                  'opiniones': opiniones, 'material': material})
        valor = 'ok' if len(opiniones) >= cfg['escaneo']['min_opiniones'] else 'sin_opiniones'
        marcar(estado, item['id'], 'escaneo', valor, fuente='+'.join(cuenta), n=len(opiniones))
        print(f'  total {len(opiniones)} opiniones {cuenta}', flush=True)
        hechos.append(item['id'])
        escribir(base / 'estado.json', estado)
    return hechos


# --- transformación ----------------------------------------------------------------------------------------------

def opiniones_para_prompt(guardadas, cfg):
    """Opiniones positivas (o sin estrellas), recortadas al tope de caracteres: aprenden el tono, no se copian."""
    minimo = cfg['escaneo']['min_estrellas_prompt']
    buenas = [o for o in guardadas if o.get('estrellas') is None or o['estrellas'] >= minimo]
    salida, total = [], 0
    for o in buenas:
        texto = o['texto'][:1800]
        if total + len(texto) > cfg['gpt']['max_caracteres_opiniones']:
            break
        salida.append(texto)
        total += len(texto)
    return salida


def prompt_de(libro, opiniones, cfg, material=()):
    bloque = '\n'.join(f'[{i}] {t}' for i, t in enumerate(opiniones, 1))
    texto = '\n'.join(cfg['prompt']).format(
        sinopsis=(libro.get('sinopsis_completa') or '').strip(), opiniones=bloque, n_opiniones=len(opiniones),
        **piloto.variables(libro))
    if material:
        texto += '\n\nMATERIAL DE APOYO sobre el libro y su autoría (mismas reglas: no copies ninguna frase):\n' + '\n'.join(material)
    return texto


def nombres_libro(libro):
    """Formas propias del libro (las de #2738) más el título sin coletillas («Las hijas de la criada. Premio
    Planeta 2023» -> «Las hijas de la criada»): un título repetido no es una frase copiada."""
    titulo = str(libro.get('titulo') or '')
    return tcd.nombres_de(libro) | {f for f in (piloto.titulo_corto(titulo), re.split(r'\.\s', titulo)[0].strip())
                                    if len(f) >= 3}


def _tokens(texto, nombres):
    return tcd.anonimizar(texto, nombres).split()


def _ngramas(tokens, n):
    marcas = {tcd.MARCA, tcd.MARCA.lower(), tcd.CIFRA.lower()}
    return {' '.join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)
            if sum(t in marcas for t in tokens[i:i + n]) <= 1}   # «np en el pazo de np» no es una frase copiada


# Palabras de enlace: no dicen nada por sí solas, así que no cuentan para saber si un tramo repetido es una frase copiada.
ENLACE = frozenset("""a al algo ante antes aquel aquella asi aun aunque cada como con contra cual cuando de del desde donde
    dos durante e el ella ellas ellos en entre era es esa ese eso esta estas este esto estos fue ha han hasta hay la las le les
    lo los mas me mientras muy ni no nos o para pero por porque que quien se ser si sin sobre son su sus tambien tan todo todos
    tras un una unas uno unos y ya""".split())
CON_CONTENIDO = 4                   # palabras con contenido de una ventana literal para tratarla como copia
TRAMO_LARGO = 9                     # palabras seguidas iguales que son copia aunque casi todo sean enlaces


def frases_copiadas(tokens, ajenos, ventana):
    """Tramos iguales que de verdad son una frase ajena. «Tras la muerte de su padre» o «de un niño de once años» salen
    en cualquier texto sobre ese libro: contarlas como copia costaba otra pregunta a GPT en 40 reseñas (31/12)."""
    marcas = {tcd.MARCA, tcd.MARCA.lower(), tcd.CIFRA.lower()}
    cortos = set().union(*(_ngramas(t, ventana) for t in ajenos)) if ajenos else set()
    largos = set().union(*(_ngramas(t, TRAMO_LARGO) for t in ajenos)) if ajenos else set()
    con_peso = {g for g in _ngramas(tokens, ventana) & cortos
                if sum(t not in ENLACE and t not in marcas for t in g.split()) >= CON_CONTENIDO}
    return con_peso | (_ngramas(tokens, TRAMO_LARGO) & largos)


def solapamiento(texto, fuentes, libro, cfg):
    """(tramos literales de `ventana_literal` palabras, fracción de shingles de `shingle_solape` palabras del texto que
    aparecen en las fuentes). Se mide sobre el texto anonimizado: los nombres propios no cuentan como copia."""
    c = cfg['contrato']
    nombres = nombres_libro(libro)
    propio = _tokens(texto, nombres)
    ajenos = [_tokens(f, nombres) for f in fuentes if f]
    literal = frases_copiadas(propio, ajenos, c['ventana_literal'])
    mios = _ngramas(propio, c['shingle_solape'])
    suyos = set().union(*(_ngramas(t, c['shingle_solape']) for t in ajenos)) if ajenos else set()
    return sorted(literal), (round(len(mios & suyos) / len(mios), 3) if mios else 0.0)


def contrato(parrafos, libro, opiniones, cfg):
    """Fallos (bloquean y vuelven a GPT) y avisos (revisión humana) de una reseña."""
    c = cfg['contrato']
    fallos, avisos = [], []
    if not isinstance(parrafos, list) or not all(isinstance(p, str) and p.strip() for p in parrafos):
        return ['parrafos debe ser una lista de párrafos de texto'], avisos
    texto = '\n'.join(parrafos)
    n = len(piloto.palabras(texto))
    if not c['palabras'][0] <= n <= c['palabras'][1]:
        fallos.append(f'{n} palabras (entre {c["palabras"][0]} y {c["palabras"][1]})')
    if not c['parrafos'][0] <= len(parrafos) <= c['parrafos'][1]:
        fallos.append(f'{len(parrafos)} párrafos (entre {c["parrafos"][0]} y {c["parrafos"][1]})')
    fuentes = list(opiniones) + [str(libro.get(k) or '') for k in ('sinopsis_completa', 'sinopsis_breve', 'descripcion_breve')]
    literal, solape = solapamiento(texto, fuentes, libro, cfg)
    if literal:
        fallos.append(f'{len(literal)} tramos de {c["ventana_literal"]} palabras copiados de las opiniones o de la '
                      'sinopsis: ' + '; '.join(literal[:3]))
    if solape > c['solape_max']:
        fallos.append(f'solapamiento con las opiniones y la sinopsis {solape} > {c["solape_max"]}: reescribe con palabras propias')
    for cita in re.findall(r'[«"“]([^»"”]+)[»"”]', texto):
        if len(piloto.palabras(cita)) > c['cita_max']:
            fallos.append(f'cita entre comillas demasiado larga: «{cita[:60]}»')
    for nombre, patrones in (('juicio negativo', piloto.NEGATIVOS), ('firma o atribución a personas', piloto.FIRMA),
                             ('cifra de valoración', piloto.VALORACION), ('frase comodín', piloto.COMODIN),
                             ('dato de edición (va en la ficha)', piloto.EDICION), ('plataforma', PLATAFORMAS),
                             ('polémica', POLEMICA)):
        hallado = piloto._buscar(patrones, texto)
        if hallado:
            fallos.append(f'{nombre}: ' + ', '.join(hallado))
    molde = sorted({m.group(0) for p in parrafos for pat in MOLDE for m in [re.search(pat, p.strip(), re.I)] if m})
    if molde:
        fallos.append('apertura de plantilla (estructura propia de este libro): ' + ', '.join(molde))
    muletilla = len(re.findall(r'\bespecialmente\b', texto, re.I))
    if muletilla > MAX_ESPECIALMENTE:
        fallos.append(f'«especialmente» {muletilla} veces (máximo {MAX_ESPECIALMENTE}): varía la fórmula o quítala')
    posible = piloto._buscar(piloto.SPOILER, texto)
    if posible:
        avisos.append('posible destripe, revisar: ' + ', '.join(posible))
    return fallos, avisos


def puerto_gpt(cfg):
    puerto = int(os.environ.get('GPT_PUERTO') or cfg['gpt']['puerto'])
    if puerto in PUERTOS_PROHIBIDOS:
        raise SystemExit(f'el Edge {puerto} es de libros o fichas: usa otro GPT_PUERTO')
    return puerto


class SinChatGPT(RuntimeError):
    """El navegador o la página de ChatGPT no responden: no es culpa del libro."""


def copiar_sesion(puerto, forzar=False):
    """Sesión de ChatGPT copiada de otro Edge vivo de este equipo (la misma vía que los textos de las fichas)."""
    if str(RRSS_TOOLS) not in sys.path:
        sys.path.append(str(RRSS_TOOLS))
    try:
        import chatgpt_edge
        return chatgpt_edge.ensure_session(puerto, force=forzar)
    except Exception as exc:  # noqa: BLE001 - sin RRSS se sigue con la sesión que tenga el perfil
        print(f'  sin copia de sesión: {type(exc).__name__}', flush=True)
        return False


@contextmanager
def edge_gpt(cfg):
    """Edge de ChatGPT de las reseñas: si está cerrado se abre y se cierra al acabar. Si ya estaba abierto lo usa otro
    y no se cierra. 24/12: nadie lo abría desde que las reseñas van en el carril único y todas fallaban."""
    puerto = puerto_gpt(cfg)
    ruta = str(Path.home() / f'.edge-gpt-{puerto}')
    abierto_aqui = abrir_edge(puerto, ruta, 'about:blank')
    try:
        copiar_sesion(puerto)
        yield puerto
    finally:
        if abierto_aqui:
            cerrar_edge(puerto, ruta)


def cerrar_edge(puerto, ruta):
    """Cierre normal por CDP, que guarda la sesión en el perfil; a la fuerza solo si no obedece."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pw.chromium.connect_over_cdp(f'http://127.0.0.1:{puerto}', timeout=15000).new_browser_cdp_session().send(
                'Browser.close')
    except Exception:  # noqa: BLE001 - el navegador corta la conexión al cerrarse
        pass
    for _ in range(10):
        if not puerto_abierto(puerto):
            break
        time.sleep(1)
    matar_perfil(ruta)


def preguntar(texto, cfg, url=None):
    env = dict(os.environ, GPT_PUERTO=str(puerto_gpt(cfg)), GPT_MODO=cfg['gpt']['modo'],
               GPT_PLAZO_MIN=str(PLAZO_CONSULTA_MIN), GPT_REDACTOR='1')
    cmd = ['node', str(ROOT / 'scripts' / 'gpt-consulta.mjs')] + ([url] if url else [])
    try:
        p = subprocess.run(cmd, input=texto, capture_output=True, text=True, encoding='utf-8', env=env,
                           timeout=(PLAZO_CONSULTA_MIN + 1) * 60)
    except subprocess.TimeoutExpired as exc:
        raise SinChatGPT(f'gpt-consulta sin respuesta en {PLAZO_CONSULTA_MIN + 1} min') from exc
    if p.returncode:
        raise SinChatGPT(f'{FALLO_GPT} {p.returncode}: {p.stderr[-300:]}')
    m = re.search(r'https://chatgpt\.com/c/[\w-]+', p.stderr + p.stdout)
    return p.stdout, (m.group(0) if m else url)


def transformar_uno(item, base, cfg, enviar=preguntar):
    """Reseña de un libro: la guardada si es de esta versión del prompt y cumple; si no, se pide (o se repregunta en
    su mismo chat con los fallos, hasta `reintentos` veces por pasada). Se guarda tras cada ronda: si la pasada se
    corta, la siguiente sigue en el mismo chat."""
    escaneo = leer(base / 'opiniones' / f"{item['id']}.json")
    opiniones = opiniones_para_prompt(escaneo['opiniones'], cfg)
    material = escaneo.get('material') or []
    textos_ajenos = [o['texto'] for o in escaneo['opiniones']] + material
    ruta = base / 'textos' / f"{item['id']}.json"
    previo = leer(ruta)

    def guardar(parrafos, url, rondas):
        fallos, avisos = contrato(parrafos, item['libro'], textos_ajenos, cfg)
        _, solape = solapamiento('\n'.join(parrafos) if isinstance(parrafos, list) else '', textos_ajenos
                                 + [item['libro'].get('sinopsis_completa') or ''], item['libro'], cfg)
        guardado = {'id': item['id'], 'version': cfg['version'], 'fecha': hoy(), 'parrafos': parrafos, 'chat': url,
                    'rondas': rondas, 'fuente': escaneo.get('fuente'), 'n_opiniones_prompt': len(opiniones),
                    'solape': solape, 'contrato': {'ok': not fallos, 'fallos': fallos, 'avisos': avisos}}
        escribir(ruta, guardado)
        return guardado

    if previo and previo.get('version') == cfg['version'] and previo.get('chat'):
        g = guardar(previo['parrafos'], previo['chat'], previo.get('rondas', 1))
        if g['contrato']['ok']:
            return g
        tope = g['rondas'] + cfg['gpt']['reintentos']
    else:
        respuesta, url = enviar(prompt_de(item['libro'], opiniones, cfg, material), cfg)
        g = guardar(piloto.extraer_json(respuesta).get('parrafos'), url, 1)
        tope = 1 + cfg['gpt']['reintentos']
    while not g['contrato']['ok'] and g['rondas'] < tope:
        fallos = g['contrato']['fallos']
        print(f"  ronda {g['rondas']} ({g['chat']}):", '; '.join(fallos)[:300], flush=True)
        try:
            respuesta, url = enviar('\n'.join(cfg['repregunta']).format(fallos='\n'.join(f'- {f}' for f in fallos)),
                                    cfg, g['chat'])
        except SinChatGPT:
            escribir(ruta, {**g, 'chat': None})   # conversación atascada: la próxima vez, una nueva
            raise
        g = guardar(piloto.extraer_json(respuesta).get('parrafos'), url, g['rondas'] + 1)
    return g


def reponer(estado):
    """Devuelve los intentos a los libros aparcados porque ChatGPT no respondía, no por su texto."""
    for fila in estado.values():
        fase = fila.get('transformacion') or {}
        if fase.get('estado') == 'error' and str(fase.get('motivo', '')).startswith(FALLO_GPT):
            fase['intentos'] = 0


def turno_de(estado, libro_id):
    """Primero los que nunca se intentaron; los que fallaron, después y por antigüedad. 25/12: un solo libro colgado era
    siempre el primero y se comió todas las tandas de 11 a 14 h."""
    fase = (estado.get(libro_id) or {}).get('transformacion') or {}
    return fase.get('fecha') or ''


def transformar(cfg, cola, n, base, estado, abrir=edge_gpt):
    hechos = []
    reponer(estado)
    listos = sorted((c for c in cola if ((estado.get(c['id']) or {}).get('escaneo') or {}).get('estado') == 'ok'
                     and pendiente(estado, c['id'], 'transformacion')), key=lambda c: turno_de(estado, c['id']))[:n]
    if not listos:
        return hechos
    with abrir(cfg) as puerto:
        caidas = 0
        for item in listos:
            print('transformación', item['id'], piloto.titulo_corto(item['libro'].get('titulo')), flush=True)
            # Anotado antes de preguntar: si el carril corta la tanda aquí, este libro pasa al final de la cola.
            marcar(estado, item['id'], 'transformacion', 'error', cuenta=False, motivo='tanda cortada a medias')
            escribir(base / 'estado.json', estado)
            try:
                g = transformar_uno(item, base, cfg)
            except SinChatGPT as exc:
                caidas += 1
                marcar(estado, item['id'], 'transformacion', 'error', cuenta=False, motivo=str(exc)[:200])
                print('  ChatGPT no responde:', str(exc)[:200], flush=True)
                escribir(base / 'estado.json', estado)
                if caidas > 1:
                    raise   # dos seguidas: no es un tropiezo; la pasada sale en rojo y la siguiente repite estos libros
                copiar_sesion(puerto, forzar=True)
                continue
            except (RuntimeError, ValueError) as exc:
                marcar(estado, item['id'], 'transformacion', 'error', motivo=str(exc)[:200])
                print('  fallo:', str(exc)[:200], flush=True)
            else:
                ok = g['contrato']['ok']
                marcar(estado, item['id'], 'transformacion', 'ok' if ok else 'error', chat=g['chat'],
                       **({} if ok else {'motivo': '; '.join(g['contrato']['fallos'])[:300]}))
                print(f"  {'ok' if ok else 'NO CUMPLE'}: {len(piloto.palabras(' '.join(g['parrafos'] or [])))} palabras, "
                      f"solape {g['solape']}", flush=True)
                hechos.append(item['id'])
            caidas = 0
            escribir(base / 'estado.json', estado)
    return hechos


# --- subida ------------------------------------------------------------------------------------------------------

def registro_publicable(guardado):
    return {'id': guardado['id'], 'parrafos': [p.strip() for p in guardado['parrafos']], 'fecha': guardado['fecha'],
            'version': guardado['version'], 'fuente_opiniones': guardado.get('fuente') or ''}


def puerta(base, catalogo, cfg, publicados=None):
    """Reseñas que se pueden publicar: contrato vigente (contra las opiniones guardadas y la sinopsis de hoy) y
    similitud anonimizada (#2738) por debajo de `similitud_max` frente a las demás reseñas, nuevas y publicadas."""
    candidatos = {}
    for ruta in sorted((base / 'textos').glob('*.json')):
        g = leer(ruta)
        libro = catalogo.get(ruta.stem)
        if not g or not libro or libro.get('estado') != 'publicado':
            continue
        ajenos = [o['texto'] for o in (leer(base / 'opiniones' / ruta.name) or {}).get('opiniones', [])]
        fallos, _ = contrato(g['parrafos'], libro, ajenos, cfg)
        if fallos:
            print('  fuera de la puerta', ruta.stem, '; '.join(fallos)[:200], flush=True)
            continue
        candidatos[ruta.stem] = g
    conj = {i: tcd.shingles_anonimos(tcd.anonimizar('\n'.join(g['parrafos']), tcd.nombres_de(catalogo[i])))
            for i, g in candidatos.items()}
    for i, r in (publicados or {}).items():
        if i not in conj and i in catalogo:
            conj[i] = tcd.shingles_anonimos(tcd.anonimizar('\n'.join(r['parrafos']), tcd.nombres_de(catalogo[i])))
    salida = {}
    for i, g in candidatos.items():
        peor = max((tcd.jaccard(conj[i], conj[j]) for j in conj if j != i), default=0.0)
        if peor >= cfg['contrato']['similitud_max']:
            print(f'  fuera de la puerta {i}: similitud {peor:.2f}', flush=True)
            continue
        salida[i] = registro_publicable(g)
    return salida


def publicados_en(tree):
    return {p.stem: leer(p) for p in sorted((Path(tree) / DESTINO).glob('*.json'))}


def escribir_en(tree, registros):
    destino = Path(tree) / DESTINO
    destino.mkdir(parents=True, exist_ok=True)
    cambiados = []
    for i, r in sorted(registros.items()):
        ruta = destino / f'{i}.json'
        if leer(ruta) != r:
            escribir(ruta, r)
            cambiados.append(f'{DESTINO}/{i}.json')
    return cambiados


def git(*args, cwd, env=None, capture=False):
    done = subprocess.run(['git', *args], cwd=cwd, check=True, timeout=600, env={**os.environ, **(env or {})},
                          capture_output=capture, text=True, encoding='utf-8')
    return done.stdout if capture else None


def gh(*args, cwd=ROOT):
    return subprocess.run(['gh', *args], cwd=cwd, check=True, capture_output=True, text=True, encoding='utf-8',
                          timeout=600).stdout.strip()


def publicar(base, cfg, aqui=False):
    """Sube las reseñas que pasan la puerta. Con `aqui`, a este árbol sin PR; si no, en un árbol limpio de
    origin/main, rama automation/reading-catalogue-resenas-*, commit bot, PR, regeneración en Actions y auto-merge."""
    if aqui:
        catalogo = piloto.cargar_catalogo(ROOT)
        cambiados = escribir_en(ROOT, puerta(base, catalogo, cfg, publicados_en(ROOT)))
        print(f'{len(cambiados)} reseñas escritas en {DESTINO}')
        return cambiados
    import importlib.util
    spec = importlib.util.spec_from_file_location('publish_reading_refresh', ROOT / 'scripts' / 'publish-reading-refresh.py')
    publisher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publisher)
    tree = publisher.clean_main_tree(ROOT, ROOT / '.local' / 'resenas' / 'main')
    catalogo = piloto.cargar_catalogo(tree)
    cambiados = escribir_en(tree, puerta(base, catalogo, cfg, publicados_en(tree)))
    if not cambiados:
        print('Sin reseñas nuevas que publicar')
        return []
    rama = RAMA + dt.datetime.now().strftime('%Y-%m-%d-%H%M%S')
    titulo = f'Reseñas de lectores en {len(cambiados)} fichas'
    git('switch', '-q', '-c', rama, cwd=tree)
    import git_estado  # las listas de rutas se preparan siempre por aquí (stdin, literales, borrados ya en índice)
    git_estado.preparar(tree, [str(c) for c in cambiados])
    git('commit', '-q', '-m', titulo, cwd=tree, env=BOT)
    import push_rama
    push_rama.empujar(rama, cwd=tree)
    cuerpo = (f'Añade {len(cambiados)} reseñas de lectores (data/reading-resenas), generadas por '
              'scripts/resenas_lectores.py: opiniones públicas escaneadas -> ChatGPT con config/resenas-lectores.json '
              '-> puerta de calidad (sin literales de las opiniones ni de la sinopsis, positivas, sin firma). '
              'Las páginas las regenera regenerar-pr.yml.')
    url = gh('pr', 'create', '--base', 'main', '--head', rama, '--title', titulo, '--body', cuerpo, cwd=tree)
    numero = re.search(r'/pull/(\d+)', url).group(1)
    git('switch', '-q', '--detach', cwd=tree)
    gh('workflow', 'run', 'regenerar-pr.yml', '-f', f'pr={numero}', '-f', 'rederivar_catalogo=false', cwd=tree)
    gh('pr', 'merge', numero, '--auto', '--squash', cwd=tree)
    print('PR', url, flush=True)
    return cambiados


# --- órdenes -----------------------------------------------------------------------------------------------------

def resumen(estado):
    cuenta = {}
    for i, fila in estado.items():
        if i.startswith('_'):
            continue
        for fase, v in fila.items():
            cuenta[f"{fase}:{v.get('estado')}"] = cuenta.get(f"{fase}:{v.get('estado')}", 0) + 1
    return {**dict(sorted(cuenta.items())), 'avisos': estado.get('_avisos', {})}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('orden', choices=('escanear', 'transformar', 'publicar', 'estado', 'bucle'))
    ap.add_argument('--n', type=int, default=10, help='libros por fase y pasada')
    ap.add_argument('--ids', nargs='*', help='solo estos libros (en el orden de prioridad)')
    ap.add_argument('--aqui', action='store_true', help='publicar en este árbol, sin PR')
    ap.add_argument('--rehacer', action='store_true', help='con --ids: vuelve a escanear esos libros aunque ya estén')
    args = ap.parse_args(argv)
    cfg = cargar_config()
    base = almacen()
    estado = leer(base / 'estado.json', {}) or {}
    if args.orden == 'estado':
        print(json.dumps(resumen(estado), ensure_ascii=False, indent=1))
        return 0
    if args.orden == 'publicar':
        publicar(base, cfg, args.aqui)
        return 0
    cola = prioridad(piloto.cargar_catalogo(), json.loads(AUDITORIA.read_text(encoding='utf-8'))['libros'], demanda(base))
    if args.ids:
        cola = [c for c in cola if c['id'] in set(args.ids)]
        if args.rehacer:
            for c in cola:
                (estado.get(c['id']) or {}).pop('escaneo', None)
    if args.orden in ('escanear', 'bucle'):
        escanear(cfg, cola, args.n, base, estado)
    if args.orden in ('transformar', 'bucle'):
        transformar(cfg, cola, args.n, base, estado)
    escribir(base / 'estado.json', estado)
    if args.orden == 'bucle':
        publicar(base, cfg)
    print(json.dumps(resumen(estado), ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
