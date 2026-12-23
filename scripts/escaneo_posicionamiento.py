#!/usr/bin/env python3
"""Posicionamiento por escaneo (D1, 23/12/2026): texto propio de autores y editoriales a partir de webs reales.

Tres pasos, cada uno comprobable por separado:

1. escanear: un Edge propio (perfil temporal, sin extensiones, puerto libre fuera de los reservados) busca en Google
   «<nombre> escritor» o «<nombre> editorial», abre hasta PAGINAS webs que no son Amazon ni tiendas y guarda el texto
   y la URL de cada una en `.local/escaneo/<tipo>/<slug>.json` (fuera de git). El Edge se cierra entero al acabar,
   también si falla. El conductor es el de `scripts/amazon_edge.py` (Lector CDP), con otro puerto y otro perfil.
2. escribir: ChatGPT web en Instant por el Edge 9263 (`scripts/gpt-consulta.mjs`, que cierra su pestaña tras cada
   consulta) con el prompt fijo `scripts/templates/escaneo-posicionamiento-prompt.md`. Devuelve un texto descriptivo
   y la lista de evidencias (dato, URL y la cita literal que lo sostiene).
3. validar/publicar: el texto pasa el validador de inferencias de #2733 (`reading-texts.py`: `inferencia`, OPINION,
   META, AI_TELLS) y la evidencia de `reading_evidence.clasificar_escaneo` (cada cita está en su página, nada de cifras
   ni nombres fuera de las webs, sin calco). Solo lo que pasa se copia a `data/posicionamiento-escaneo/`.

Este piloto no pinta nada en la web: el builder no lee `data/posicionamiento-escaneo/` (lo vigila un test).

    python scripts/escaneo_posicionamiento.py candidatos [--autores 10] [--editoriales 5]
    python scripts/escaneo_posicionamiento.py escanear --tipo autor --slug stephen-king
    python scripts/escaneo_posicionamiento.py escribir --tipo autor --slug stephen-king
    python scripts/escaneo_posicionamiento.py validar
    python scripts/escaneo_posicionamiento.py piloto [--autores 10] [--editoriales 5]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unicodedata
from datetime import date
from pathlib import Path
from urllib.parse import quote_plus, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_evidence  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ALMACEN = ROOT / '.local/escaneo'
PUBLICADOS = ROOT / 'data/posicionamiento-escaneo'
PROMPT = ROOT / 'scripts/templates/escaneo-posicionamiento-prompt.md'
VERSION = 1
PAGINAS = 10          # webs abiertas por autor o editorial
TEXTO_MAX = 6000      # caracteres guardados por página (el prompt lleva todas)
CARGA_S = 12         # tope de espera por web (amazon_edge espera 45 s a Amazon)
TEXTO_MIN = 300       # con menos, la página no dice nada (muro de cookies, error, índice)
GPT_PUERTO = '9263'   # Edge de Claude para GPT; nunca el 9240
CORRECCIONES = 2      # turnos de corrección en el mismo chat
# Puertos de otros servicios y trabajadores: el escaneo nunca los usa.
RESERVADOS = {9222, 9223, 9224, 9227, 9229, 9237, 9239, 9240, 9261, 9262, 9263, 9265, 9266, 9270, 9275, 9280}
COLECTIVOS = frozenset({'Varios autores', 'Anónimo'})  # mismo criterio que COLLECTIVE_AUTHORS del builder
TIPOS = {'autor': ('autores', 'escritor'), 'editorial': ('editoriales', 'editorial')}

# Tiendas, buscadores, redes con muro de acceso y vídeo: no describen al autor con texto propio o no se pueden leer.
EXCLUIDOS = re.compile(
    r'(^|\.)(amazon\.[a-z.]+|amzn\.|audible\.|casadellibro\.|fnac\.|elcorteingles\.|todostuslibros\.|agapea\.|'
    r'iberlibro\.|abebooks\.|ebay\.|carrefour\.|popularlibros\.|buscalibre\.|tagus\.|kobo\.|books\.apple\.|'
    r'play\.google\.|storytel\.|bookdepository\.|perlego\.|lafeltrinelli\.|libreriacentral\.|laie\.|'
    r'troa\.|nobel\.|libelista\.|marcialpons\.|wook\.|bertrand\.|walmart\.|aliexpress\.|mercadolibre\.|'
    r'google\.[a-z.]+|bing\.com|duckduckgo\.com|youtube\.com|youtu\.be|facebook\.com|instagram\.com|tiktok\.com|x\.com|'
    r'twitter\.com|pinterest\.|linkedin\.com|scribd\.com|dokumen\.|pdfcoffee\.|idoc\.|'
    # 23/12, revisión del piloto: librerías y papelerías con ficha de catálogo («6483 resultados para Editorial…»),
    # tiendas de ebooks y cómics, y nuestra propia web (citarnos a nosotros mismos no es evidencia).
    r'[\w-]*(librer|llibrer|papeler|bookshop|bookstore)[\w-]*\.|bibabuk\.|todo-libro\.|libroideas\.|libroslowcost\.|'
    r'machadolibros\.|margenlibros\.|pocketbook\.|universal-comics\.|abacus\.coop|cervantes\.com|momoko\.|'
    r'davidportodiaz\.)', re.I)
RUTA_TIENDA = re.compile(r'/(tienda|shop|comprar|carrito|cart|producto|product)s?(/|$)|[?&](add-to-cart|tienda)=|'
                         r'^/es/editorial/[^/]+/[A-Z0-9]{2,5}/?\?', re.I)  # url_admitida pasa ruta + '?' + consulta


def fold(texto):
    t = unicodedata.normalize('NFKD', str(texto or '').casefold())
    return ''.join(c for c in t if not unicodedata.combining(c))


def leer_json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return defecto


def escribir_json(ruta, valor):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix('.tmp')
    tmp.write_text(json.dumps(valor, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    tmp.replace(ruta)


def rt():
    """scripts/reading-texts.py: el validador de inferencias de #2733 y sus patrones."""
    if 'reading_texts' not in sys.modules:
        spec = importlib.util.spec_from_file_location('reading_texts', ROOT / 'scripts/reading-texts.py')
        modulo = importlib.util.module_from_spec(spec)
        sys.modules['reading_texts'] = modulo
        spec.loader.exec_module(modulo)
    return sys.modules['reading_texts']


# ------------------------------------------------------------------------------------------------ candidatos

def candidatos(n_autores, n_editoriales, root=ROOT):
    """Autores y editoriales con ficha en la web y sin texto propio, primero los que más libros publicados tienen."""
    import reading_catalogue_store as store  # noqa: PLC0415 - solo aquí hace falta el catálogo
    data = store.load(root / 'data/reading-catalogue.json', quitar=('resenas', 'portada_fuente_url', 'portada_local'))
    libros = [b for b in data['libros'] if b.get('estado') == 'publicado']
    por_autor, por_editorial = {}, {}
    for b in libros:
        for nombre in dict.fromkeys(b.get('autores') or ()):
            por_autor[nombre] = por_autor.get(nombre, 0) + 1
        if b.get('editorial'):
            k = fold(b['editorial'])
            por_editorial[k] = por_editorial.get(k, 0) + 1
    con_texto = {p.stem for p in (root / 'data/reading-author-texts').glob('*.json')}
    hechos = {(t, p.stem) for t, (carpeta, _) in TIPOS.items() for p in (root / 'data/posicionamiento-escaneo' / carpeta).glob('*.json')}
    autores = [a for a in leer_json(root / 'data/reading-authors.json', {}).get('autores', [])
               if a.get('slug') and a['slug'] not in con_texto and ('autor', a['slug']) not in hechos
               and por_autor.get(a['nombre']) and a['nombre'] not in COLECTIVOS]
    autores.sort(key=lambda a: (-por_autor[a['nombre']], a['slug']))
    # Las del directorio de manuscritos (data/editoriales.json) ya tienen su resumen propio.
    con_resumen = {fold(e['name']) for e in leer_json(root / 'data/editoriales.json', {}).get('publishers', [])}
    editoriales = [e for e in leer_json(root / 'data/reading-publishers.json', {}).get('editoriales', [])
                   if fold(e['nombre']) not in con_resumen and ('editorial', e['slug']) not in hechos
                   and por_editorial.get(fold(e['nombre']))]
    editoriales.sort(key=lambda e: (-por_editorial[fold(e['nombre'])], e['slug']))
    return ([{'tipo': 'autor', 'slug': a['slug'], 'nombre': a['nombre'], 'libros': por_autor[a['nombre']]} for a in autores[:n_autores]]
            + [{'tipo': 'editorial', 'slug': e['slug'], 'nombre': e['nombre'], 'libros': por_editorial[fold(e['nombre'])]}
               for e in editoriales[:n_editoriales]])


# ------------------------------------------------------------------------------------------------ escaneo

def puerto_libre(desde=9300, hasta=9400):
    for p in range(desde, hasta):
        if p in RESERVADOS:
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('127.0.0.1', p))
            except OSError:
                continue
        return p
    raise OSError('sin puerto libre para el Edge del escaneo')


def url_admitida(url):
    """Web que puede describir al autor: https/http, ni tienda ni buscador ni red con muro de acceso."""
    try:
        u = urlparse(url)
    except ValueError:
        return False
    host = (u.hostname or '').lower()
    return u.scheme in ('http', 'https') and bool(host) and not EXCLUIDOS.search(host) and not RUTA_TIENDA.search(u.path + '?' + u.query)


def consulta(item):
    return f'"{item["nombre"]}" {TIPOS[item["tipo"]][1]}'


RESULTADOS_JS = r'''(() => {
  const out = [];
  const enlaces = location.hostname.includes('duckduckgo.') ? document.querySelectorAll('a.result__a')
                                                             : document.querySelectorAll('#search a:has(h3), #rso a:has(h3)');
  for (const a of enlaces) { if (a.href && !out.includes(a.href)) out.push(a.href); }
  return JSON.stringify(out);
})()'''

CONSENTIMIENTO_JS = r'''(() => {
  const b = [...document.querySelectorAll('button, input[type=submit]')]
    .find(x => /^(Rechazar todo|Reject all|Aceptar todo|Accept all)$/i.test((x.innerText || x.value || '').trim()));
  if (b) { b.click(); return true; } return false;
})()'''

TEXTO_JS = r'''(() => {
  const raiz = document.querySelector('article') || document.querySelector('main') || document.body;
  if (!raiz) return JSON.stringify({titulo: document.title || '', texto: ''});
  const copia = raiz.cloneNode(true);
  copia.querySelectorAll('script,style,noscript,nav,footer,header,aside,form,iframe,svg,button').forEach(n => n.remove());
  return JSON.stringify({titulo: document.title || '', texto: (copia.innerText || copia.textContent || '')});
})()'''


def desenvolver(url):
    """El destino real de un enlace de DuckDuckGo (//duckduckgo.com/l/?uddg=<url>)."""
    from urllib.parse import parse_qs  # noqa: PLC0415
    u = urlparse(url)
    if (u.hostname or '').endswith('duckduckgo.com') and u.path.startswith('/l/'):
        return parse_qs(u.query).get('uddg', [url])[0]
    return url


def limpiar_texto(texto):
    lineas = [re.sub(r'\s+', ' ', x).strip() for x in str(texto or '').splitlines()]
    return '\n'.join(x for x in lineas if len(x) > 1)[:TEXTO_MAX]


def menciona(nombre, texto):
    """La página nombra al autor o la editorial (todas las palabras del nombre, sin tildes): si no, es otro tema."""
    t = fold(texto)
    return all(w in t for w in re.findall(r'\w{2,}', fold(nombre)))


class EdgeEscaneo:
    """Edge propio del escaneo con el conductor de amazon_edge (Lector CDP); __exit__ lo cierra entero y borra el perfil."""

    def __init__(self, puerto=None):
        import amazon_edge  # noqa: PLC0415 - conductor CDP compartido
        self.ae = amazon_edge
        self.puerto = puerto or puerto_libre()
        if self.puerto in RESERVADOS:
            raise ValueError(f'puerto {self.puerto} reservado')
        self.perfil = Path(tempfile.mkdtemp(prefix=f'edge-escaneo-{self.puerto}-'))
        self.lector = None

    def __enter__(self):
        self.ae.PUERTO, self.ae.PERFIL = self.puerto, self.perfil
        self.ae.CARGA_S = CARGA_S  # una web lenta no frena el escaneo: se lee lo que haya pintado
        self.ae.EXTRA_FLAGS = ['--blink-settings=imagesEnabled=false', '--lang=es-ES', '--disable-sync', '--no-pings']
        self.ae.ARRANQUE_S = 120  # con la máquina cargada un Edge nuevo tardó más de 40 s en abrir el puerto (23/12)
        self.lector = self.ae.Lector()
        try:
            self.lector.abrir()
        except BaseException:
            self.__exit__()  # sin esto, un arranque fallido dejaba 5 msedge del perfil temporal vivos (23/12)
            raise
        return self

    def __exit__(self, *exc):
        try:
            if self.lector:
                self.lector.cerrar()
        finally:
            self.ae.PUERTO, self.ae.PERFIL = self.puerto, self.perfil
            self.ae.cerrar_perfil_colgado()  # mata todos los msedge de este perfil, también si algo falló
            time.sleep(1.5)
            shutil.rmtree(self.perfil, ignore_errors=True)

    def evaluar_json(self, expresion):
        return json.loads(self.lector.evaluar(expresion) or 'null')

    def buscar(self, q):
        """(motor, URLs de resultados). Google primero; con captcha o sin resultados, DuckDuckGo."""
        self.lector.cargar('https://www.google.com/search?hl=es&gl=es&num=20&q=' + quote_plus(q))
        time.sleep(1.5)
        if 'consent.' in (self.lector.evaluar('location.hostname') or ''):
            self.lector.evaluar(CONSENTIMIENTO_JS)
            time.sleep(3)
        urls, motor = [], 'google'
        if '/sorry/' not in (self.lector.evaluar('location.href') or ''):
            urls = self.evaluar_json(RESULTADOS_JS) or []
            if urls and len(urls) < 2 * PAGINAS:  # Google da ~8 por página; tiendas y descartes se comen parte
                time.sleep(1.5)
                self.lector.cargar('https://www.google.com/search?hl=es&gl=es&start=10&q=' + quote_plus(q))
                time.sleep(1.5)
                if '/sorry/' not in (self.lector.evaluar('location.href') or ''):
                    urls += [u for u in self.evaluar_json(RESULTADOS_JS) or [] if u not in urls]
        if not urls:
            # Respaldo: DuckDuckGo HTML respeta las comillas (Bing las ignoró y devolvió webs de «Antonio», 23/12).
            motor = 'duckduckgo'
            self.lector.cargar('https://html.duckduckgo.com/html/?kl=es-es&q=' + quote_plus(q))
            time.sleep(2)
            urls = [desenvolver(u) for u in self.evaluar_json(RESULTADOS_JS) or []]
        return motor, urls

    def leer(self, url):
        self.lector.cargar(url)
        time.sleep(1.0)
        datos = self.evaluar_json(TEXTO_JS) or {}
        return {'url': self.lector.evaluar('location.href') or url, 'titulo': (datos.get('titulo') or '')[:200],
                'texto': limpiar_texto(datos.get('texto'))}


def escanear(item, edge, paginas=PAGINAS):
    q = consulta(item)
    motor, resultados = edge.buscar(q)
    guardadas, vistos, descartes = [], set(), []
    abiertas = 0
    for url in resultados:
        if len(guardadas) >= paginas or abiertas >= 2 * paginas:
            break
        if url in vistos:
            continue
        vistos.add(url)
        # Google enlaza sus resultados por /goto?url=<cifrado> o /url?q=: el destino se sabe al abrirlo.
        if not (redirige := bool(re.match(r'https://www\.google\.[a-z.]+/(goto|url)\?', url))) and not url_admitida(url):
            descartes.append({'url': url, 'motivo': 'tienda, buscador o red'})
            continue
        abiertas += 1
        try:
            pagina = edge.leer(url)
        except Exception as exc:  # noqa: BLE001 - una web que no carga no para el escaneo
            descartes.append({'url': url, 'motivo': f'no carga: {str(exc)[:80]}'})
            continue
        if redirige:
            pagina['url'] = re.sub(r'#:~:text=.*$', '', pagina['url'])
        host = (urlparse(pagina['url']).hostname or '').lower()
        if pagina['url'] in {p['url'] for p in guardadas}:
            continue
        if not url_admitida(pagina['url']):
            descartes.append({'url': pagina['url'], 'motivo': 'tienda, buscador o red'})
        elif len(pagina['texto']) < TEXTO_MIN:
            descartes.append({'url': url, 'motivo': 'sin texto'})
        elif not menciona(item['nombre'], pagina['texto']):
            descartes.append({'url': url, 'motivo': 'no nombra a ' + item['nombre']})
        else:
            pagina['host'] = host
            guardadas.append(pagina)
    return {'version': VERSION, 'tipo': item['tipo'], 'slug': item['slug'], 'nombre': item['nombre'], 'consulta': q,
            'motor': motor, 'fecha': date.today().isoformat(), 'paginas': guardadas,
            'descartes': descartes}


def ruta_almacen(tipo, slug, parte='paginas'):
    return ALMACEN / TIPOS[tipo][0] / f'{slug}.{parte}.json'


# ------------------------------------------------------------------------------------------------ escritura

def construir_prompt(escaneo):
    bloques = [f'[{i}] {p["url"]}\n{p["texto"]}' for i, p in enumerate(escaneo['paginas'], 1)]
    plantilla = re.sub(r'<!--.*?-->\s*', '', PROMPT.read_text(encoding='utf-8'), flags=re.S)
    return (plantilla.replace('{{TIPO}}', escaneo['tipo']).replace('{{SLUG}}', escaneo['slug'])
            .replace('{{NOMBRE}}', escaneo['nombre']).replace('{{PAGINAS}}', '\n\n'.join(bloques)))


def extraer(respuesta):
    for trozo in re.findall(r'```(?:json)?\s*(\{.*?\})\s*```', respuesta or '', re.S)[::-1] + [
            (respuesta or '')[(respuesta or '').find('{'):(respuesta or '').rfind('}') + 1]]:
        try:
            valor = json.loads(trozo)
        except ValueError:
            continue
        if isinstance(valor, dict) and 'texto' in valor:
            return valor
    return None


def gpt(pregunta, chat=None, puerto=GPT_PUERTO):
    """(respuesta, url del chat). gpt-consulta.mjs abre una pestaña propia y la cierra al acabar (bien o mal)."""
    if puerto == '9240':
        raise ValueError('el 9240 es de los textos de fichas')
    entorno = {**os.environ, 'GPT_PUERTO': puerto, 'GPT_MODO': 'instant'}
    orden = ['node', str(ROOT / 'scripts/gpt-consulta.mjs')] + ([chat] if chat else [])
    r = subprocess.run(orden, input=pregunta, capture_output=True, text=True, encoding='utf-8', env=entorno,
                       timeout=30 * 60, cwd=ROOT)
    m = re.search(r'https://chatgpt\.com/c/[\w-]+', r.stderr or '')
    if r.returncode != 0:
        raise OSError(f'gpt-consulta salió con {r.returncode}: {(r.stderr or "")[-300:]}')
    return r.stdout, (m.group(0) if m else chat)


def escribir(escaneo, enviar=gpt):
    """Texto y evidencias del chat, con hasta CORRECCIONES turnos en el mismo chat si la validación falla."""
    respuesta, chat = enviar(construir_prompt(escaneo))
    registro = extraer(respuesta)
    fallos = validar(registro, escaneo) if registro else ['la respuesta no trae el objeto JSON']
    for _ in range(CORRECCIONES):
        if not fallos or (registro and not (registro.get('texto') or '').strip()):
            break
        respuesta, chat = enviar('El texto no pasa el control:\n' + '\n'.join('- ' + f for f in fallos)
                                 + '\n\nCorrígelo con las mismas reglas y usando solo las páginas que te di, y devuelve el '
                                   'objeto completo en un único bloque ```json. Si no se puede sin inventar, devuelve "texto": "".', chat)
        registro = extraer(respuesta) or registro
        fallos = validar(registro, escaneo) if registro else ['la respuesta no trae el objeto JSON']
    return {'registro': registro, 'fallos': fallos, 'chat': chat, 'fecha': date.today().isoformat()}


# ------------------------------------------------------------------------------------------------ validación

FRASE = re.compile(r'[^.!?]+[.!?]')


def frases(texto):
    return [x.strip() for x in FRASE.findall(re.sub(r'\s+', ' ', texto or '')) if x.strip()]


def errores_forma(texto, nombre):
    """Forma y validador de inferencias de #2733 (lo que se comprueba sin las páginas: también en el test de data/)."""
    r = rt()
    fallos = []
    texto = texto or ''
    if not texto.strip():
        return ['texto vacío']
    f = frases(texto)
    if not 2 <= len(f) <= 4:
        fallos.append(f'forma: {len(f)} frases (de 2 a 4)')
    if len(texto) > 850:
        fallos.append(f'forma: {len(texto)} caracteres (850 como máximo)')
    if len(r.words(texto)) < 30:
        fallos.append('forma: menos de 30 palabras')
    if re.search(r'[¿?¡!]', texto):
        fallos.append('forma: sin preguntas ni exclamaciones')
    if len(re.findall(r'\w+mente\b', texto, re.I)) > 1:
        fallos.append('forma: más de un adverbio en «-mente»')
    if len(re.findall(r'\bcomo si\b', texto, re.I)) > 1:
        fallos.append('forma: más de un «como si»')
    inicios = [fold(x).split()[0] for x in f if x.split()]
    if len(inicios) != len(set(inicios)):
        fallos.append('forma: dos frases empiezan con la misma palabra')
    if re.search(r'https?://|www\.|\*\*|\[[^\]]*\]\(|<[a-z/]', texto, re.I):
        fallos.append('forma: sin enlaces, Markdown ni HTML')
    if inf := r.inferencia(texto):
        fallos.append(f'inferencia ({inf[0]}): «{inf[1]}»')
    if m := reading_evidence.INFERENCIA.search(texto):
        fallos.append(f'inferencia: «{m.group()}»')
    for nombre_patron, patron in (('valoración', r.OPINION), ('habla de las fuentes', r.META), ('muletilla', r.AI_TELLS),
                                  ('frase intercambiable', r.INTERCAMBIABLE)):
        if m := patron.search(texto):
            fallos.append(f'{nombre_patron}: «{m.group(0)}»')
    apellido = fold(nombre).split()[-1] if fold(nombre).split() else ''
    if apellido and apellido not in fold(texto):
        fallos.append('debe nombrar a ' + nombre)
    return fallos


def validar(registro, escaneo):
    """Motivos de rechazo del texto de GPT frente al escaneo guardado (lista vacía: se publica)."""
    if not isinstance(registro, dict):
        return ['la respuesta no es un objeto JSON']
    if registro.get('slug') not in (None, escaneo['slug']):
        return [f'slug distinto: debe ser {escaneo["slug"]}']
    fallos = errores_forma(registro.get('texto'), escaneo['nombre'])
    if fallos == ['texto vacío']:
        return fallos
    # Un escaneo guardado con un filtro anterior puede traer tiendas: ni sus páginas ni sus evidencias cuentan.
    escaneo = {**escaneo, 'paginas': [p for p in escaneo['paginas'] if url_admitida(p['url'])]}
    estado, motivos = reading_evidence.clasificar_escaneo(registro.get('texto') or '', registro.get('evidencias'),
                                                          escaneo['paginas'], nombres=[escaneo['nombre']])
    return fallos + ([] if estado == 'keep' else motivos)


def publicable(registro, escaneo):
    """Lo que se copia a data/: texto, evidencias (dato y URL, sin la cita) y fuentes; None si no pasa."""
    if validar(registro, escaneo):
        return None
    urls = {p['url']: p for p in escaneo['paginas']}
    evidencias = [{'dato': ' '.join(str(e['dato']).split()), 'url': e['url']} for e in registro['evidencias']]
    usadas = list(dict.fromkeys(e['url'] for e in evidencias))
    return {'version': VERSION, 'tipo': escaneo['tipo'], 'slug': escaneo['slug'], 'nombre': escaneo['nombre'],
            'texto': ' '.join(registro['texto'].split()), 'evidencias': evidencias,
            'fuentes': [{'titulo': urls[u]['titulo'] or urlparse(u).hostname, 'url': u} for u in usadas],
            'fecha_escaneo': escaneo['fecha'], 'fecha_revision': date.today().isoformat(),
            'paginas_escaneadas': len(escaneo['paginas']), 'motor': escaneo.get('motor', 'google'),
            'prompt': PROMPT.relative_to(ROOT).as_posix()}


def ruta_publicada(tipo, slug, raiz=PUBLICADOS):
    return raiz / TIPOS[tipo][0] / f'{slug}.json'


# ------------------------------------------------------------------------------------------------ órdenes

def validar_todo(publicar=False):
    resumen = []
    for tipo, (carpeta, _) in TIPOS.items():
        for ruta in sorted((ALMACEN / carpeta).glob('*.texto.json')):
            slug = ruta.name.removesuffix('.texto.json')
            escaneo = leer_json(ruta_almacen(tipo, slug))
            texto = leer_json(ruta) or {}
            fallos = validar(texto.get('registro'), escaneo) if escaneo else ['sin escaneo']
            if publicar and not fallos:
                escribir_json(ruta_publicada(tipo, slug), publicable(texto['registro'], escaneo))
            resumen.append({'tipo': tipo, 'slug': slug, 'ok': not fallos, 'fallos': fallos})
    return resumen


def piloto(args):
    # La lista se fija en la primera pasada: al publicar, candidatos() ya no devolvería los hechos y el piloto crecería.
    lista = ALMACEN / 'piloto.json'
    items = leer_json(lista) or candidatos(args.autores, args.editoriales)
    escribir_json(lista, items)
    limite = time.time() + args.minutos * 60 if args.minutos else float('inf')
    print(f'{len(items)} candidatos: ' + ', '.join(i['slug'] for i in items), flush=True)
    # Un escaneo sin páginas útiles también cuenta como hecho: repetirlo en cada pasada daría lo mismo.
    pendientes = [i for i in items if leer_json(ruta_almacen(i['tipo'], i['slug'])) is None]
    if pendientes:
        with EdgeEscaneo() as edge:
            print(f'Edge del escaneo en el puerto {edge.puerto}', flush=True)
            for i in pendientes:
                if time.time() > limite:
                    print('  tope de minutos: el resto en la siguiente pasada', flush=True)
                    break
                try:
                    e = escanear(i, edge)
                except Exception as exc:  # noqa: BLE001 - un autor que falla no para el piloto
                    print(f'  {i["slug"]}: escaneo fallido ({str(exc)[:120]})', flush=True)
                    continue
                escribir_json(ruta_almacen(i['tipo'], i['slug']), e)
                print(f'  {i["slug"]}: {len(e["paginas"])} páginas ({e["motor"]}), {len(e["descartes"])} descartes', flush=True)
    for i in items:
        e = leer_json(ruta_almacen(i['tipo'], i['slug']))
        if not e or len(e.get('paginas') or ()) < 2:
            print(f'  {i["slug"]}: sin páginas bastantes; no se escribe', flush=True)
            continue
        if (leer_json(ruta_almacen(i['tipo'], i['slug'], 'texto')) or {}).get('registro') and not args.rehacer:
            continue
        if time.time() > limite:
            print('  tope de minutos: el resto en la siguiente pasada', flush=True)
            break
        try:
            r = escribir(e)
        except Exception as exc:  # noqa: BLE001
            print(f'  {i["slug"]}: GPT falló ({str(exc)[:160]})', flush=True)
            continue
        escribir_json(ruta_almacen(i['tipo'], i['slug'], 'texto'), r)
        print(f'  {i["slug"]}: {"OK" if not r["fallos"] else "NO: " + "; ".join(r["fallos"])[:300]} {r["chat"] or ""}', flush=True)
    resumen = validar_todo(publicar=True)
    print(json.dumps({'publicados': [r['slug'] for r in resumen if r['ok']],
                      'rechazados': {r['slug']: r['fallos'] for r in resumen if not r['ok']}}, ensure_ascii=False, indent=1))


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='orden', required=True)
    c = sub.add_parser('candidatos')
    p = sub.add_parser('piloto')
    for x in (c, p):
        x.add_argument('--autores', type=int, default=10)
        x.add_argument('--editoriales', type=int, default=5)
    p.add_argument('--minutos', type=float, default=0, help='no empieza otro autor pasado este tiempo (pasadas reanudables)')
    p.add_argument('--rehacer', action='store_true', help='vuelve a pedir el texto aunque ya haya uno guardado')
    for nombre in ('escanear', 'escribir'):
        x = sub.add_parser(nombre)
        x.add_argument('--tipo', choices=sorted(TIPOS), required=True)
        x.add_argument('--slug', required=True)
        x.add_argument('--nombre')
    v = sub.add_parser('validar')
    v.add_argument('--publicar', action='store_true')
    args = ap.parse_args(argv)
    if args.orden == 'candidatos':
        print(json.dumps(candidatos(args.autores, args.editoriales), ensure_ascii=False, indent=1))
    elif args.orden == 'piloto':
        piloto(args)
    elif args.orden == 'escanear':
        item = {'tipo': args.tipo, 'slug': args.slug, 'nombre': args.nombre or args.slug.replace('-', ' ').title()}
        with EdgeEscaneo() as edge:
            e = escanear(item, edge)
        escribir_json(ruta_almacen(args.tipo, args.slug), e)
        print(json.dumps({k: e[k] for k in ('motor', 'consulta')} | {'paginas': [p['url'] for p in e['paginas']],
                                                                    'descartes': e['descartes']}, ensure_ascii=False, indent=1))
    elif args.orden == 'escribir':
        e = leer_json(ruta_almacen(args.tipo, args.slug))
        r = escribir(e)
        escribir_json(ruta_almacen(args.tipo, args.slug, 'texto'), r)
        print(json.dumps(r, ensure_ascii=False, indent=1))
    elif args.orden == 'validar':
        print(json.dumps(validar_todo(args.publicar), ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
