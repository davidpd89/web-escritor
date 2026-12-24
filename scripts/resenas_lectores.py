#!/usr/bin/env python3
"""Reseñas de lectores para posicionamiento: escaneo -> ChatGPT -> ficha (decisión de David, 23/12/2026).

Las reseñas NO las escribe Claude. Tres fases, cada una con su cola por libro, su estado y su reintento (la misma
arquitectura que scripts/reading-texts.py):

  escanear     Edge propio por CDP (puerto 9295, perfil %USERPROFILE%\\.edge-resenas-9295, sin extensiones, una
               pestaña, ritmo humano) y SIN iniciar sesión en ningún sitio (decisión de David, 24/12). Suma fuentes
               hasta `max_opiniones`: las destacadas de la ficha /dp/ de Amazon.es, Goodreads por ISBN, los
               comentarios de Lecturalia y, si aún faltan, blogs que hayan reseñado el libro (buscados en
               DuckDuckGo HTML: Google y Bing prohíben /search en su robots.txt). Cada página se comprueba (título y
               autor, o ISBN) y respeta robots.txt y 429/Retry-After; un portal que bloquea al navegador
               automatizado se descarta y se apunta. Guarda el texto con su fuente y URL en el almacén local
               (fuera de git: el texto ajeno no se publica). Prioridad: libros con más valoraciones en
               data/reading-amazon-audit.json, uno por obra.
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
import json
import os
import random
import re
import socket
import subprocess
import sys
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
import resenas_piloto as piloto  # noqa: E402  (listas del contrato del piloto y carga del catálogo)
import textos_casi_duplicados as tcd  # noqa: E402

CONFIG = ROOT / 'config' / 'resenas-lectores.json'
AUDITORIA = ROOT / 'data' / 'reading-amazon-audit.json'
DESTINO = 'data/reading-resenas'
EDGE = os.environ.get('RESENAS_EDGE_EXE', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
PUERTOS_PROHIBIDOS = {9240, 9261}   # libros y fichas: el escaneo y la transformación nunca los tocan
RRSS_TOOLS = Path(os.environ.get('RRSS_TOOLS', r'C:\GIT\RRSS_DavidPorto\tools'))
FALLO_GPT = 'gpt-consulta salió con'
CAIDAS_MAX = 2                      # veces que se reabre el Edge del escaneo en una pasada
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
# Portales con reseñas públicas de lectores probados el 24/12 sin sesión. Los descartados no se visitan.
PORTALES_DESCARTADOS = {'babelio': 'es.babelio.com responde 403 «Vérification de sécurité» al navegador automatizado (24/12)'}
# Dominios que no son blogs de reseñas (tiendas, portales que ya se leen aparte, redes y buscadores).
NO_BLOGS = ('amazon.', 'goodreads.', 'lecturalia.', 'babelio.', 'casadellibro.', 'fnac.', 'elcorteingles.',
            'todostuslibros.', 'agapea.', 'iberlibro.', 'abebooks.', 'ebay.', 'tagus.', 'audible.', 'storytel.',
            'scribd.', 'perlego.', 'kobo.', 'google.', 'bing.', 'duckduckgo.', 'youtube.', 'instagram.', 'facebook.',
            'tiktok.', 'twitter.', 'x.com', 'pinterest.', 'wikipedia.', 'planetadelibros.', 'penguinlibros.',
            'megustaleer.', 'lafeltrinelli.', 'buscalibre.', 'gandhi.', 'mercadolibre.', 'elsotano.', 'carrefour.',
            'dokumen.', 'reddit.', 'linkedin.', 'spotify.', 'apple.', 'ivoox.',
            # Resúmenes comerciales, tiendas y el texto de la obra (prueba del 24/12): no son reseñas de lectores.
            '12min.', 'blinkist.', 'bookfinderia.', 'tulibro.', 'worldhistory.', 'getabstract.', 'resumido.')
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

def prioridad(catalogo, auditoria):
    """Libros publicados con más valoraciones en Amazon, con sinopsis y uno por obra (el orden del piloto), con su ASIN."""
    elegidos = piloto.seleccionar(catalogo, auditoria, n=10 ** 6)
    return [{'id': e['libro']['id'], 'libro': e['libro'], 'asin': (auditoria.get(e['libro']['id']) or {}).get('asin'),
             'valoraciones': e['valoracion']['numero_valoraciones']} for e in elegidos]


def marcar(estado, libro_id, fase, valor, cuenta=True, **extra):
    """Con cuenta=False el fallo no es del libro (navegador caído) y no gasta uno de sus intentos."""
    fila = estado.setdefault(libro_id, {})
    previo = fila.get(fase) or {}
    intentos = previo.get('intentos', 0) + (1 if valor == 'error' and cuenta else 0)
    fila[fase] = {'estado': valor, 'fecha': dt.datetime.now().isoformat(timespec='seconds'), 'intentos': intentos, **extra}


def pendiente(estado, libro_id, fase):
    fila = (estado.get(libro_id) or {}).get(fase) or {}
    return fila.get('estado') in (None, 'error') and fila.get('intentos', 0) < MAX_INTENTOS


# --- Edge propio -------------------------------------------------------------------------------------------------

def perfil(cfg):
    return os.path.expandvars(cfg['escaneo']['perfil'].replace('%USERPROFILE%', str(Path.home())))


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


# Solo se lee texto: ni imágenes, ni vídeo, ni anuncios (los de Goodreads llenaban 700 MB de una sola ficha, 24/12).
SOBRA = ['*.jpg*', '*.jpeg*', '*.png*', '*.gif*', '*.webp*', '*.avif*', '*.mp4*', '*.woff*', '*amazon-adsystem.com*',
         '*doubleclick.net*', '*googlesyndication.com*', '*googletagmanager.com*', '*google-analytics.com*',
         '*connatix.com*', '*minutemedia*', '*criteo*', '*pubmatic.com*', '*rubiconproject.com*', '*taboola.com*']


def aligerar(contexto, pagina):
    cdp = contexto.new_cdp_session(pagina)
    cdp.send('Network.enable')
    cdp.send('Network.setBlockedURLs', {'urls': SOBRA})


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


@contextmanager
def edge_propio(cfg):
    """Edge del escaneo: lo abre si está cerrado y, si lo abrió este proceso, lo cierra entero al salir (también si
    falla). Si ya estaba abierto no lo cierra: no es suyo. Nunca se inicia sesión en él (decisión de David, 24/12)."""
    puerto = int(cfg['escaneo']['puerto'])
    if puerto in PUERTOS_PROHIBIDOS:
        raise SystemExit(f'el Edge {puerto} no es del escaneo de reseñas')
    ruta = perfil(cfg)
    abierto_aqui = abrir_edge(puerto, ruta, '--disable-gpu', 'about:blank')
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        navegador = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{puerto}', timeout=30000)
        contexto = navegador.contexts[0]
        pagina = contexto.new_page()       # nueva: la que hubiera puede estar caída por falta de memoria
        for extra in contexto.pages:       # una sola pestaña
            if extra is not pagina:
                try:
                    extra.close()
                except Exception as exc:  # noqa: BLE001 - una pestaña caída puede no responder al cierre
                    print(f'  pestaña vieja sin cerrar: {type(exc).__name__}', flush=True)
        aligerar(contexto, pagina)
        yield pagina
    finally:
        pw.stop()
        if abierto_aqui:
            matar_perfil(ruta)


def pausa(rango):
    time.sleep(random.uniform(*rango))


def bajar_como_persona(pagina, cfg, pasos=(6, 10)):
    for _ in range(random.randint(*pasos)):
        pagina.mouse.move(random.randint(200, 900), random.randint(150, 650))
        pagina.mouse.wheel(0, random.randint(500, 1300))
        pausa(cfg['escaneo']['pausa_paso_s'])


# --- escaneo -----------------------------------------------------------------------------------------------------
#
# Sin sesión en ningún sitio (decisión de David, 24/12): nada de cuentas asociadas al escaneo. Las fuentes se SUMAN,
# en este orden, hasta `max_opiniones`: Amazon.es /dp/ -> Goodreads -> Lecturalia -> blogs. Cada opinión guarda su
# fuente y la URL de la página (nunca el nombre ni el perfil de quien la escribió).

class Bloqueado(Exception):
    """La página pide verificación, responde 401/403 o sigue en 429 tras esperar su Retry-After."""


class NoPermitido(Exception):
    """robots.txt no deja leer esa URL."""


JS_AMAZON = r'''() => {
  const captcha = location.href.includes('captcha') || !!document.querySelector('form[action*="validateCaptcha"]');
  const vistas = new Set(), out = [];
  for (const r of document.querySelectorAll('[data-hook="review"]')) {
    const cuerpo = r.querySelector('[data-hook="reviewText"], [data-hook="review-body"]');
    const texto = (cuerpo ? cuerpo.innerText : '').replace(/\s+/g, ' ').trim();
    if (texto.length < 40 || vistas.has(texto)) continue;
    vistas.add(texto);
    const est = r.querySelector('[data-hook="review-star-rating"], [data-hook="cmps-review-star-rating"]');
    const m = est ? /(\d)[.,]?\d?\s*de\s*5/.exec(est.innerText || est.getAttribute('aria-label') || '') : null;
    const fecha = r.querySelector('[data-hook="review-date"]');
    const pais = fecha ? (/Reseñado en ([^\d]+?) el /.exec(fecha.innerText) || [])[1] || '' : '';
    out.push({texto, estrellas: m ? Number(m[1]) : null, pais: pais.trim()});
  }
  return {captcha, opiniones: out};
}'''

JS_GOODREADS = r'''() => {
  const vistas = new Set(), out = [];
  for (const c of document.querySelectorAll('article.ReviewCard')) {
    const cuerpo = c.querySelector('.ReviewText__content, section.ReviewText');
    const texto = (cuerpo ? cuerpo.innerText : '').replace(/\s+/g, ' ').trim();
    if (texto.length < 40 || vistas.has(texto)) continue;
    vistas.add(texto);
    const est = c.querySelector('.RatingStars');
    const m = est ? /Rating (\d)/.exec(est.getAttribute('aria-label') || '') : null;
    out.push({texto, estrellas: m ? Number(m[1]) : null, pais: ''});
  }
  return {opiniones: out};
}'''

# Lecturalia: comentarios de lectores en la ficha /libro/<n>/<slug>. Solo el texto del comentario (.text), no la
# cabecera con el alias.
JS_LECTURALIA = r'''() => {
  const vistas = new Set(), out = [];
  for (const c of document.querySelectorAll('li.commentbox')) {
    const cuerpo = c.querySelector('.text') || c.querySelector('.commentbox__content');
    const texto = (cuerpo ? cuerpo.innerText : '').replace(/\s+/g, ' ').trim();
    if (texto.length < 40 || vistas.has(texto)) continue;
    vistas.add(texto);
    out.push({texto, estrellas: null, pais: ''});
  }
  return {opiniones: out};
}'''

# Cabecera (título de la pestaña y h1) y texto visible: para comprobar que la página es de ESE libro.
JS_PAGINA = r'''() => ({cabecera: document.title + ' \n ' + ((document.querySelector('h1') || {}).innerText || ''),
                       texto: (document.body ? document.body.innerText : '').slice(0, 40000)})'''

# Blogs: solo el cuerpo de la entrada (párrafos), sin comentarios, barras, autoría, botones ni entradas relacionadas.
JS_BLOG = r'''() => {
  const zona = document.querySelector('[itemprop="articleBody"], .entry-content, .post-body, .post-content, ' +
                                      '.article-content, .td-post-content, .single-content, article');
  if (!zona) return '';
  const copia = zona.cloneNode(true);
  for (const x of copia.querySelectorAll('script, style, nav, aside, footer, form, iframe, figcaption, ' +
      '.sharedaddy, .jp-relatedposts, #comments, .comments, .comment-list, .wp-block-buttons, [class*="related"], ' +
      '[class*="author"], [class*="share"], [class*="comment"]')) x.remove();
  return [...copia.querySelectorAll('p')].map(p => p.innerText.replace(/\s+/g, ' ').trim())
    .filter(t => t.length > 60).join('\n');
}'''

JS_DDG = r'''() => ({reto: !!document.querySelector('.anomaly-modal, #challenge-form, form[action*="anomaly"]')
                     || /bots use DuckDuckGo|Unfortunately, bots/i.test(document.body ? document.body.innerText : ''),
                     urls: [...document.querySelectorAll('a.result__a')].map(a => a.href)})'''

RETO = ('vérification de sécurité', 'verificación de seguridad', 'just a moment', 'un momento', 'attention required',
        'access denied', 'acceso denegado', 'are you a robot', 'robot check', 'captcha')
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


class PaginaCaida(RuntimeError):
    """La pestaña o el Edge han muerto (falta de memoria): con ellos ya no se lee nada, ni de este libro ni de otro."""


def caida(exc):
    return any(m in str(exc) for m in ('Page crashed', 'Target crashed', 'has been closed', 'Target closed'))


def visitar(pagina, url, cfg):
    """Abre la URL si robots.txt la deja; ante un 429 (o 503 con Retry-After) espera lo que pida el sitio una vez.
    Una verificación anti-robots, 401/403 o un segundo 429 lanzan Bloqueado: no se intenta saltar."""
    if not permitido(url):
        raise NoPermitido(url)
    for intento in range(2):
        r = pagina.goto(url, timeout=90000, wait_until='domcontentloaded')
        codigo = r.status if r else 200
        espera = r.headers.get('retry-after') if r else None
        if codigo == 429 or (codigo == 503 and espera):
            segundos = segundos_retry_after(espera)
            if intento == 0 and segundos <= cfg['escaneo'].get('max_retry_after_s', 900):
                print(f'  {codigo} en {dominio(url)}: espero {segundos} s (Retry-After)', flush=True)
                time.sleep(segundos)
                continue
            raise Bloqueado(f'{codigo} en {dominio(url)}')
        break
    pausa((3, 6))
    titulo = (pagina.title() or '').lower()
    if codigo in (401, 403) or any(m in titulo for m in RETO):
        raise Bloqueado(f'{codigo} «{titulo[:60]}» en {dominio(url)}')
    return codigo


def url_real(href):
    """Destino de un resultado de DuckDuckGo (/l/?uddg=...); los anuncios (y.js) y lo que no es http(s) se quitan."""
    p = urllib.parse.urlsplit(href or '')
    if p.netloc.endswith('duckduckgo.com') and p.path.startswith('/l/'):
        href = urllib.parse.parse_qs(p.query).get('uddg', [''])[0]
        p = urllib.parse.urlsplit(href)
    if p.scheme not in ('http', 'https') or p.netloc.endswith('duckduckgo.com'):
        return ''
    return href


def buscar(pagina, consulta, cfg):
    """Resultados de DuckDuckGo HTML (su robots.txt lo permite; el /search de Google y Bing no)."""
    url = 'https://html.duckduckgo.com/html/?' + urllib.parse.urlencode({'q': consulta, 'kl': 'es-es'})
    visitar(pagina, url, cfg)
    datos = pagina.evaluate(JS_DDG)
    if datos['reto']:
        raise Bloqueado('duckduckgo pide verificación')
    return [u for u in (url_real(h) for h in datos['urls']) if u]


def es_blog(url):
    d = dominio(url)
    return bool(d) and not any(x in d for x in NO_BLOGS)


def escanear_amazon(pagina, libro, asin, cfg):
    """Destacadas de la ficha /dp/ de Amazon.es (6-14), que se ven sin sesión. /product-reviews/ (todas, por
    estrellas con filterByStar o recientes con sortBy=recent) redirige a /ap/signin sin sesión (comprobado el 24/12
    en 4 libros): no se visita. Devuelve (opiniones, captcha)."""
    url = f'https://www.amazon.es/dp/{asin}'
    visitar(pagina, url, cfg)
    rechazar = pagina.locator('#sp-cc-rejectall-link')
    if rechazar.count():
        rechazar.first.click()
        pausa((1, 2))
    bajar_como_persona(pagina, cfg)
    datos = pagina.evaluate(JS_AMAZON)
    if datos['captcha']:
        return [], True
    if not es_del_libro(pagina.evaluate(JS_PAGINA), libro):
        print('  amazon.es: la ficha no es de este libro', flush=True)
        return [], False
    return [dict(o, fuente='amazon.es', url=url) for o in datos['opiniones']], False


def escanear_goodreads(pagina, libro, cfg):
    visitar(pagina, f'https://www.goodreads.com/book/isbn/{isbn_de(libro)}', cfg)
    if '/book/show/' not in pagina.url:
        return []   # el ISBN no tiene ficha: Goodreads cae a su buscador
    cerrar = pagina.locator('.Overlay__window button[aria-label="Close"]')
    if cerrar.count():
        cerrar.first.click()
        pausa((1, 2))
    bajar_como_persona(pagina, cfg, pasos=(8, 12))
    if not es_del_libro(pagina.evaluate(JS_PAGINA), libro):
        return []
    url = pagina.url.split('?')[0]
    return [dict(o, fuente='goodreads', url=url) for o in pagina.evaluate(JS_GOODREADS)['opiniones']]


def titulo_busqueda(libro):
    """Título sin subtítulo ni coletilla: «Las Hijas de la Criada. Premio Planeta 2023 / The Maid…» -> «Las Hijas de
    la Criada»."""
    return re.split(r'\.\s', piloto.titulo_corto(libro.get('titulo')))[0].strip()


def consulta_de(libro, extra=''):
    autor = (libro.get('autores') or [''])[0]
    return f'"{titulo_busqueda(libro)}" {autor} {extra}'.strip()


def escanear_lecturalia(pagina, libro, cfg):
    urls = [u for u in buscar(pagina, 'site:lecturalia.com ' + consulta_de(libro), cfg)
            if re.match(r'https://www\.lecturalia\.com/libro/\d+/', u)][:2]
    for url in urls:
        pausa(cfg['escaneo']['pausa_paso_s'])
        visitar(pagina, url, cfg)
        bajar_como_persona(pagina, cfg, pasos=(4, 7))
        if es_del_libro(pagina.evaluate(JS_PAGINA), libro):
            return [dict(o, fuente='lecturalia', url=url) for o in pagina.evaluate(JS_LECTURALIA)['opiniones']]
    return []


def escanear_blogs(pagina, libro, cfg, faltan):
    """Blogs que reseñan el libro: una entrada por dominio, solo su cuerpo y solo si la página es de ESE libro."""
    e = cfg['escaneo']
    urls, dominios = [], set()
    for u in buscar(pagina, consulta_de(libro, 'reseña'), cfg):
        if es_blog(u) and dominio(u) not in dominios:
            dominios.add(dominio(u))
            urls.append(u)
    salida = []
    for url in urls[:e.get('max_blogs', 6)]:
        if len(salida) >= faltan:
            break
        pausa(e['pausa_paso_s'])
        try:
            visitar(pagina, url, cfg)
            bajar_como_persona(pagina, cfg, pasos=(3, 6))
            if not es_del_libro(pagina.evaluate(JS_PAGINA), libro):
                continue
            cuerpo = pagina.evaluate(JS_BLOG)
        except (Bloqueado, NoPermitido) as exc:
            print(f'  blog saltado ({type(exc).__name__}): {dominio(url)}', flush=True)
            continue
        except Exception as exc:  # noqa: BLE001 - un blog roto no para el libro
            print(f'  blog con fallo {dominio(url)}: {type(exc).__name__}', flush=True)
            continue
        if len(cuerpo) >= e.get('min_caracteres_blog', 400):
            salida.append({'texto': cuerpo[:e.get('max_caracteres_blog', 6000)], 'estrellas': None, 'pais': '',
                           'fuente': 'blog', 'url': url})
    return salida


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


def escanear_libro(pagina, item, cfg, estado):
    """Opiniones de un libro sumando fuentes. Devuelve (opiniones, captcha_de_amazon)."""
    libro, tope = item['libro'], cfg['escaneo']['max_opiniones']
    bloqueados = estado.setdefault('_avisos', {}).setdefault('portales_bloqueados', {})
    opiniones = []
    if item.get('asin'):
        try:
            nuevas, captcha = escanear_amazon(pagina, libro, item['asin'], cfg)
        except Bloqueado as exc:
            nuevas, captcha = [], True
            print('  amazon.es:', exc, flush=True)
        except Exception as exc:  # noqa: BLE001 - una ficha que no carga no deja al libro sin las demás fuentes
            nuevas, captcha = [], False
            print(f'  amazon.es falló: {type(exc).__name__}: {str(exc)[:120]}', flush=True)
        if captcha:
            return opiniones, True
        print(f'  amazon.es: +{sumar(opiniones, nuevas, tope)}', flush=True)
    fuentes = (('goodreads', lambda: escanear_goodreads(pagina, libro, cfg)),
               ('lecturalia', lambda: escanear_lecturalia(pagina, libro, cfg)),
               ('blog', lambda: escanear_blogs(pagina, libro, cfg, tope - len(opiniones))))
    for nombre, leer_fuente in fuentes:
        if len(opiniones) >= tope:
            break
        sin_buscador = 'duckduckgo' in bloqueados.get('_pasada', ()) and nombre != 'goodreads'
        if nombre in PORTALES_DESCARTADOS or nombre in bloqueados or sin_buscador:
            continue
        pausa(cfg['escaneo']['pausa_paso_s'])
        try:
            n = sumar(opiniones, leer_fuente(), tope)
            print(f'  {nombre}: +{n}', flush=True)
        except Bloqueado as exc:
            print(f'  {nombre} bloquea al navegador automatizado: se descarta ({exc})', flush=True)
            if 'duckduckgo' in str(exc):
                bloqueados.setdefault('_pasada', []).append('duckduckgo')   # solo esta pasada
            else:
                bloqueados[nombre] = {'fecha': hoy(), 'motivo': str(exc)[:200]}
        except NoPermitido as exc:
            print(f'  {nombre}: robots.txt no permite {exc}', flush=True)
        except Exception as exc:  # noqa: BLE001 - una fuente que falla no para las demás
            if caida(exc):
                raise PaginaCaida(str(exc)[:160]) from exc
            print(f'  {nombre} falló: {type(exc).__name__}: {str(exc)[:160]}', flush=True)
    return opiniones, False


def cuenta_fuentes(opiniones):
    cuenta = {}
    for o in opiniones:
        cuenta[o.get('fuente') or '?'] = cuenta.get(o.get('fuente') or '?', 0) + 1
    return cuenta


def escanear(cfg, cola, n, base, estado):
    """Escanea los n primeros pendientes. Para en seco ante un captcha de Amazon (lo apunta en el estado)."""
    hechos = []
    todos = [c for c in cola if pendiente(estado, c['id'], 'escaneo')][:n]
    if not todos:
        return hechos
    avisos = estado.setdefault('_avisos', {})
    avisos.pop('amazon_pide_sesion', None)   # ya no se visita /product-reviews/ ni se pide sesión
    try:
        for vuelta in range(CAIDAS_MAX + 1):
            try:
                hechos += _escanear_tanda(cfg, todos, base, estado, avisos)
                break
            except PaginaCaida as exc:
                print(f'  pestaña caída ({exc}); se abre otro Edge', flush=True)
                if vuelta == CAIDAS_MAX:
                    raise
    finally:
        (avisos.get('portales_bloqueados') or {}).pop('_pasada', None)
    return hechos


def _escanear_tanda(cfg, todos, base, estado, avisos):
    """Lee los libros de `todos` y los va sacando de la lista; si la pestaña cae, el libro a medias se queda en ella."""
    hechos = []
    if todos:
        with edge_propio(cfg) as pagina:
            primero = True
            while todos:
                item = todos[0]
                if not primero:
                    pausa(cfg['escaneo']['pausa_libro_s'])
                primero = False
                print('escaneo', item['id'], piloto.titulo_corto(item['libro'].get('titulo')), flush=True)
                inicio = time.monotonic()
                try:
                    opiniones, captcha = escanear_libro(pagina, item, cfg, estado)
                except PaginaCaida:
                    raise
                except Exception as exc:  # noqa: BLE001 - un libro que falla no para la cola
                    todos.pop(0)
                    marcar(estado, item['id'], 'escaneo', 'error', motivo=f'{type(exc).__name__}: {str(exc)[:200]}')
                    print('  fallo:', type(exc).__name__, str(exc)[:200], flush=True)
                    continue
                todos.pop(0)
                if captcha:
                    marcar(estado, item['id'], 'escaneo', 'error', motivo='captcha de Amazon')
                    avisos['captcha'] = hoy()
                    print('  captcha de Amazon: paro el escaneo', flush=True)
                    break
                cuenta = cuenta_fuentes(opiniones)
                escribir(base / 'opiniones' / f"{item['id']}.json",
                         {'id': item['id'], 'fuente': '+'.join(cuenta) or 'ninguna', 'fuentes': cuenta,
                          'fecha': hoy(), 'opiniones': opiniones})
                valor = 'ok' if len(opiniones) >= cfg['escaneo']['min_opiniones'] else 'sin_opiniones'
                marcar(estado, item['id'], 'escaneo', valor, fuente='+'.join(cuenta), n=len(opiniones))
                print(f'  total {len(opiniones)} opiniones {cuenta} ({time.monotonic() - inicio:.0f} s)', flush=True)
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


def prompt_de(libro, opiniones, cfg):
    bloque = '\n'.join(f'[{i}] {t}' for i, t in enumerate(opiniones, 1))
    return '\n'.join(cfg['prompt']).format(
        sinopsis=(libro.get('sinopsis_completa') or '').strip(), opiniones=bloque, n_opiniones=len(opiniones),
        **piloto.variables(libro))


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


def solapamiento(texto, fuentes, libro, cfg):
    """(tramos literales de `ventana_literal` palabras, fracción de shingles de `shingle_solape` palabras del texto que
    aparecen en las fuentes). Se mide sobre el texto anonimizado: los nombres propios no cuentan como copia."""
    c = cfg['contrato']
    nombres = nombres_libro(libro)
    propio = _tokens(texto, nombres)
    ajenos = [_tokens(f, nombres) for f in fuentes if f]
    literal = set()
    for t in ajenos:
        literal |= _ngramas(propio, c['ventana_literal']) & _ngramas(t, c['ventana_literal'])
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
    env = dict(os.environ, GPT_PUERTO=str(puerto_gpt(cfg)), GPT_MODO=cfg['gpt']['modo'])
    cmd = ['node', str(ROOT / 'scripts' / 'gpt-consulta.mjs')] + ([url] if url else [])
    try:
        p = subprocess.run(cmd, input=texto, capture_output=True, text=True, encoding='utf-8', env=env, timeout=1800)
    except subprocess.TimeoutExpired as exc:
        raise SinChatGPT('gpt-consulta sin respuesta en 30 min') from exc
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
    textos_ajenos = [o['texto'] for o in escaneo['opiniones']]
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
        respuesta, url = enviar(prompt_de(item['libro'], opiniones, cfg), cfg)
        g = guardar(piloto.extraer_json(respuesta).get('parrafos'), url, 1)
        tope = 1 + cfg['gpt']['reintentos']
    while not g['contrato']['ok'] and g['rondas'] < tope:
        fallos = g['contrato']['fallos']
        print(f"  ronda {g['rondas']} ({g['chat']}):", '; '.join(fallos)[:300], flush=True)
        respuesta, url = enviar('\n'.join(cfg['repregunta']).format(fallos='\n'.join(f'- {f}' for f in fallos)),
                                cfg, g['chat'])
        g = guardar(piloto.extraer_json(respuesta).get('parrafos'), url, g['rondas'] + 1)
    return g


def reponer(estado):
    """Devuelve los intentos a los libros aparcados porque ChatGPT no respondía, no por su texto."""
    for fila in estado.values():
        fase = fila.get('transformacion') or {}
        if fase.get('estado') == 'error' and str(fase.get('motivo', '')).startswith(FALLO_GPT):
            fase['intentos'] = 0


def transformar(cfg, cola, n, base, estado, abrir=edge_gpt):
    hechos = []
    reponer(estado)
    listos = [c for c in cola if ((estado.get(c['id']) or {}).get('escaneo') or {}).get('estado') == 'ok'
              and pendiente(estado, c['id'], 'transformacion')][:n]
    if not listos:
        return hechos
    with abrir(cfg) as puerto:
        caidas = 0
        for item in listos:
            print('transformación', item['id'], piloto.titulo_corto(item['libro'].get('titulo')), flush=True)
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
    cola = prioridad(piloto.cargar_catalogo(), json.loads(AUDITORIA.read_text(encoding='utf-8'))['libros'])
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
