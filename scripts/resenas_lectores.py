#!/usr/bin/env python3
"""Reseñas de lectores para posicionamiento: escaneo -> ChatGPT -> ficha (decisión de David, 23/12/2026).

Las reseñas NO las escribe Claude. Tres fases, cada una con su cola por libro, su estado y su reintento (la misma
arquitectura que scripts/reading-texts.py):

  escanear     Edge propio por CDP (puerto 9295, perfil %USERPROFILE%\\.edge-resenas-9295, sin extensiones, una
               pestaña, ritmo humano) abre las opiniones de Amazon.es del ASIN y, si no hay, las de Goodreads por
               ISBN, y guarda su texto por libro en el almacén local (fuera de git: el texto ajeno no se publica).
               Prioridad: libros con más valoraciones en data/reading-amazon-audit.json, uno por obra.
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
estado.json. Las opiniones guardan solo texto, estrellas y país: ni nombres ni perfiles de quien las escribió.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import socket
import subprocess
import sys
import time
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
MAX_INTENTOS = 3                    # fallos de escaneo o de transformación antes de aparcar el libro
BOT = {'GIT_AUTHOR_NAME': 'github-actions[bot]', 'GIT_COMMITTER_NAME': 'github-actions[bot]',
       'GIT_AUTHOR_EMAIL': '41898282+github-actions[bot]@users.noreply.github.com',
       'GIT_COMMITTER_EMAIL': '41898282+github-actions[bot]@users.noreply.github.com'}
RAMA = 'automation/reading-catalogue-resenas-'
# Además de las listas del piloto: ni plataformas ni polémica en el texto publicado.
PLATAFORMAS = [r'\bamazon\b', r'\bgoodreads\b', r'\bkindle\b', r'\bcompra verificada\b']
POLEMICA = [r'pol[eé]mic', r'\bcr[ií]ticas? (negativ|dur)', r'\bdetractor', r'\bhaters?\b', r'\bno (es|será) para todos\b']
# Aperturas de molde: la prueba del 23/12 repitió el mismo esqueleto en los 10 textos (ambientación, personajes,
# escritura, a quién le gusta). Con miles de fichas eso es una plantilla: se rechaza al inicio de párrafo.
MOLDE = [r'^la ambientaci[oó]n (es|constituye) uno de los (grandes|principales) atractivos',
         r'^los personajes aportan', r'^la (escritura|prosa) de [^.]{1,60}? (destaca|combina)',
         r'\bes una elecci[oó]n especialmente acertada para', r'\bresulta especialmente atractiv[oa] para',
         r'\bconstituye una lectura especialmente atractiva para']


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


def marcar(estado, libro_id, fase, valor, **extra):
    fila = estado.setdefault(libro_id, {})
    previo = fila.get(fase) or {}
    intentos = previo.get('intentos', 0) + (1 if valor == 'error' else 0)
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


@contextmanager
def edge_propio(cfg):
    """Edge del escaneo: lo abre si está cerrado y, si lo abrió este proceso, lo cierra entero al salir (también si
    falla). Si ya estaba abierto (David iniciando sesión en Amazon) no lo cierra."""
    puerto = int(cfg['escaneo']['puerto'])
    if puerto in PUERTOS_PROHIBIDOS:
        raise SystemExit(f'el Edge {puerto} no es del escaneo de reseñas')
    ruta = perfil(cfg)
    abierto_aqui = not puerto_abierto(puerto)
    if abierto_aqui:
        subprocess.Popen([EDGE, f'--remote-debugging-port={puerto}', f'--user-data-dir={ruta}', '--no-first-run',
                          '--no-default-browser-check', '--disable-extensions', '--disable-sync',
                          '--disable-background-mode', '--renderer-process-limit=2', 'about:blank'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))
        for _ in range(40):
            if puerto_abierto(puerto):
                break
            time.sleep(1)
        else:
            matar_perfil(ruta)
            raise RuntimeError(f'el Edge {puerto} no abre su puerto')
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    try:
        navegador = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{puerto}', timeout=30000)
        contexto = navegador.contexts[0]
        pagina = contexto.pages[0] if contexto.pages else contexto.new_page()
        for extra in contexto.pages[1:]:   # una sola pestaña
            extra.close()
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

JS_AMAZON = r'''() => {
  const sesion = location.pathname.startsWith('/ap/signin');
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
  return {sesion, captcha, opiniones: out};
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


def escanear_amazon(pagina, asin, cfg):
    """Opiniones de Amazon.es: primero la página de opiniones (pide sesión desde 2024) y, si la pide, las destacadas
    de la ficha /dp/, que se ven sin sesión. Devuelve (opiniones, pide_sesion, captcha)."""
    pide_sesion = False
    for url in (f'https://www.amazon.es/product-reviews/{asin}/?reviewerType=all_reviews&sortBy=helpful',
                f'https://www.amazon.es/dp/{asin}'):
        pagina.goto(url, timeout=90000, wait_until='domcontentloaded')
        pausa((3, 6))
        rechazar = pagina.locator('#sp-cc-rejectall-link')
        if rechazar.count():
            rechazar.first.click()
            pausa((1, 2))
        bajar_como_persona(pagina, cfg)
        datos = pagina.evaluate(JS_AMAZON)
        if datos['captcha']:
            return [], pide_sesion, True
        if datos['sesion']:
            pide_sesion = True
            continue
        if datos['opiniones']:
            return datos['opiniones'], pide_sesion, False
    return [], pide_sesion, False


def escanear_goodreads(pagina, isbn, cfg):
    pagina.goto(f'https://www.goodreads.com/book/isbn/{isbn}', timeout=90000, wait_until='domcontentloaded')
    pausa((4, 7))
    cerrar = pagina.locator('.Overlay__window button[aria-label="Close"]')
    if cerrar.count():
        cerrar.first.click()
        pausa((1, 2))
    bajar_como_persona(pagina, cfg, pasos=(8, 12))
    return pagina.evaluate(JS_GOODREADS)['opiniones']


def isbn_de(libro):
    return libro.get('isbn13') or re.sub(r'^isbn-', '', libro['id'])


def escanear(cfg, cola, n, base, estado):
    """Escanea los n primeros pendientes. Para en seco ante un captcha (lo apunta en el estado)."""
    hechos = []
    tope = cfg['escaneo']['max_opiniones']
    todos = [c for c in cola if pendiente(estado, c['id'], 'escaneo')][:n]
    if not todos:
        return hechos
    with edge_propio(cfg) as pagina:
        for i, item in enumerate(todos):
            if i:
                pausa(cfg['escaneo']['pausa_libro_s'])
            libro = item['libro']
            print('escaneo', item['id'], piloto.titulo_corto(libro.get('titulo')), flush=True)
            inicio = time.monotonic()
            try:
                opiniones, pide_sesion, captcha = escanear_amazon(pagina, item['asin'], cfg) if item['asin'] else ([], False, False)
                if captcha:
                    marcar(estado, item['id'], 'escaneo', 'error', motivo='captcha de Amazon')
                    estado.setdefault('_avisos', {})['captcha'] = hoy()
                    print('  captcha de Amazon: paro el escaneo', flush=True)
                    break
                if pide_sesion:
                    estado.setdefault('_avisos', {})['amazon_pide_sesion'] = hoy()
                fuente = 'amazon.es'
                if not opiniones:
                    opiniones, fuente = escanear_goodreads(pagina, isbn_de(libro), cfg), 'goodreads'
            except Exception as exc:  # noqa: BLE001 - un libro que falla no para la cola
                marcar(estado, item['id'], 'escaneo', 'error', motivo=f'{type(exc).__name__}: {str(exc)[:200]}')
                print('  fallo:', type(exc).__name__, str(exc)[:200], flush=True)
                continue
            opiniones = opiniones[:tope]
            escribir(base / 'opiniones' / f"{item['id']}.json",
                     {'id': item['id'], 'fuente': fuente, 'fecha': hoy(), 'pide_sesion_amazon': pide_sesion,
                      'opiniones': opiniones})
            valor = 'ok' if len(opiniones) >= cfg['escaneo']['min_opiniones'] else 'sin_opiniones'
            marcar(estado, item['id'], 'escaneo', valor, fuente=fuente, n=len(opiniones))
            print(f'  {fuente}: {len(opiniones)} opiniones ({time.monotonic() - inicio:.0f} s)', flush=True)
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
    posible = piloto._buscar(piloto.SPOILER, texto)
    if posible:
        avisos.append('posible destripe, revisar: ' + ', '.join(posible))
    return fallos, avisos


def puerto_gpt(cfg):
    puerto = int(os.environ.get('GPT_PUERTO') or cfg['gpt']['puerto'])
    if puerto in PUERTOS_PROHIBIDOS:
        raise SystemExit(f'el Edge {puerto} es de libros o fichas: usa otro GPT_PUERTO')
    return puerto


def preguntar(texto, cfg, url=None):
    env = dict(os.environ, GPT_PUERTO=str(puerto_gpt(cfg)), GPT_MODO=cfg['gpt']['modo'])
    cmd = ['node', str(ROOT / 'scripts' / 'gpt-consulta.mjs')] + ([url] if url else [])
    p = subprocess.run(cmd, input=texto, capture_output=True, text=True, encoding='utf-8', env=env, timeout=1800)
    if p.returncode:
        raise RuntimeError(f'gpt-consulta salió con {p.returncode}: {p.stderr[-300:]}')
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


def transformar(cfg, cola, n, base, estado):
    hechos = []
    listos = [c for c in cola if ((estado.get(c['id']) or {}).get('escaneo') or {}).get('estado') == 'ok'
              and pendiente(estado, c['id'], 'transformacion')][:n]
    for item in listos:
        print('transformación', item['id'], piloto.titulo_corto(item['libro'].get('titulo')), flush=True)
        try:
            g = transformar_uno(item, base, cfg)
        except (RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            marcar(estado, item['id'], 'transformacion', 'error', motivo=str(exc)[:200])
            print('  fallo:', str(exc)[:200], flush=True)
        else:
            ok = g['contrato']['ok']
            marcar(estado, item['id'], 'transformacion', 'ok' if ok else 'error', chat=g['chat'],
                   **({} if ok else {'motivo': '; '.join(g['contrato']['fallos'])[:300]}))
            print(f"  {'ok' if ok else 'NO CUMPLE'}: {len(piloto.palabras(' '.join(g['parrafos'])))} palabras, "
                  f"solape {g['solape']}", flush=True)
            hechos.append(item['id'])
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
