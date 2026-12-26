#!/usr/bin/env python3
"""Sinopsis para los libros YA PUBLICADOS que ninguna fuente de siempre tiene, en el carril de ChatGPT (26/12/2026).

David, 26/12: los libros que aún no han salido no se generan (siguen con todostuslibros, Amazon y Google Books, que
los vuelven a mirar el día de su salida); los que no tienen fecha van a revisión; solo un libro publicado y mirado
otra vez tras salir (`sinopsis_almacen.para_ia`) entra aquí. Por cada lote:

1. ChatGPT busca en internet páginas concretas del libro (ficha de la editorial, librería, biblioteca, nota de prensa,
   reseña, índice) y da sus URL. No se le cree: cada página se pide (su robots.txt, una por segundo por web) y solo
   vale si trae ese ISBN, o el título y el apellido del autor.
2. Si una de ellas es una ficha cuyo JSON-LD declara ese ISBN y trae descripción, esa es la sinopsis: literal, con
   su URL, como extracto editorial (las mismas varas de `sinopsis_almacen.valida`).
3. Si no, ChatGPT redacta 2-3 frases SOLO con extractos de esas páginas. El código comprueba que cada nombre propio
   y cada cifra del texto salen de los extractos (o del título, autor y editorial) y la guarda como
   `sinopsis_tipo: resumen_documentado` con todas sus URL: nunca pasa por texto de la editorial.
4. Sin páginas comprobadas no se inventa nada: el libro va a `sinopsis-revision.json` con el motivo, y no se vuelve
   a intentar hasta pasados REINTENTO_DIAS.

Todo va al mismo almacén (`sinopsis.json` de catalogo-estado) y lo coloca la publicación con `sinopsis_almacen.aplicar`.

    python scripts/sinopsis_documentada.py --carril --minutos 15     # franja del carril (Edge del carril, 9240)
    GPT_PUERTO=9263 python scripts/sinopsis_documentada.py --libros 30 --sin-guardar --informe   # prueba
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogo_estado  # noqa: E402
import sinopsis_almacen as sa  # noqa: E402
import sinopsis_google_books as respaldo  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REVISION = 'sinopsis-revision.json'
INFORME = ROOT / '.local/sinopsis-documentada.json'
LOTE = 8
MAX_PAGINAS = 5
EXTRACTO = 2500        # caracteres de cada página que se le dan a ChatGPT para redactar
MIN_HECHOS = 200       # con menos texto comprobado no hay de qué escribir
REINTENTO_DIAS = 30
# ChatGPT no contestó por ese libro (JSON roto o cortado): no dice nada de sus fuentes, se repite al día siguiente.
PASAJEROS = {'sin_respuesta', 'sin_redaccion'}
CARRIL_ESPERA_MIN = 10

PROMPT_BUSCAR = '''Busca en internet páginas concretas sobre cada libro de la lista (ISBN | título | autor | editorial).
Sirven: la ficha del libro en la web de la editorial, fichas de librerías, la ficha de una biblioteca, notas de
prensa, reseñas o el índice. No sirven Amazon, Google Books ni todostuslibros.

Responde SOLO con un bloque JSON, una lista con un objeto por libro y sin texto alrededor:
[{"isbn": "...", "paginas": ["https://...", "https://..."]}]
Como mucho 5 URL por libro, las más informativas primero. No inventes URL: solo las que hayas visto en la búsqueda.
Si no encuentras nada de un libro, "paginas": [].

'''

PROMPT_REDACTAR = '''Escribe la sinopsis de cada libro de la lista usando EXCLUSIVAMENTE los hechos de sus "extractos"
(páginas web sobre ese libro).

Reglas:
- 2 o 3 frases, entre 200 y 500 caracteres, un solo párrafo, en español de España con todas sus tildes.
- Di de qué trata el libro (tema, contenido, a quién va dirigido) sin valorarlo ni recomendarlo.
- No añadas NINGÚN nombre propio, lugar, fecha ni cifra que no aparezca en los extractos o en los datos del libro.
- No copies frases enteras de los extractos: redacta de nuevo.
- Si los extractos no dicen de qué trata el libro, pon "sinopsis": "".

Responde SOLO con un bloque JSON, una lista con un objeto por libro y sin texto alrededor:
[{"isbn": "...", "sinopsis": "..."}]

'''

# Palabras que abren frase en mayúscula sin ser nombres propios: no se comprueban al principio de una frase.
ARRANQUES = set('''el la los las lo un una unos unas este esta estos estas ese esa aquel aquella en con sin de del al a
por para su sus tras desde entre sobre como cómo qué que se es son fue y o e ni mediante ante bajo hasta durante
según cada todo toda todos todas otro otra nuevo nueva primer primera segundo segunda gracias'''.split())


def plano(texto):
    """Minúsculas sin tildes y con los espacios juntados: para buscar un texto dentro de otro."""
    sin = unicodedata.normalize('NFKD', html.unescape(texto or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', sin)


def visible(pagina):
    """Texto visible del cuerpo de una página HTML: su <main> o <article> si lo tiene, y sin cabecera, menús ni pie
    (en una librería el título sale antes en la cabecera y el extracto se quedaba en el menú)."""
    sin_codigo = re.sub(r'(?is)<(script|style|noscript|svg|head|header|nav|footer|aside|form)\b[^>]*>.*?</\1>', ' ', pagina or '')
    cuerpo = re.search(r'(?is)<(main|article)\b[^>]*>(.*)</\1>', sin_codigo)
    if cuerpo and len(cuerpo.group(2)) > 500:
        sin_codigo = cuerpo.group(2)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', sin_codigo))).strip()


def titulo_corto(libro):
    return plano(re.split(r'[:(.]', libro.get('titulo') or '')[0]).strip()


COLECTIVOS = {'varios autores', 'vv. aa.', 'vv.aa.', 'aa. vv.', 'aa.vv.', 'autores varios', 'anonimo', 'vvaa'}


def apellidos(libro):
    """Apellidos del primer autor (todo menos el primer nombre: en «José Luis Lizarbe Osés» vale «lizarbe» u «oses»);
    () si es una autoría colectiva («Varios autores»)."""
    autores = libro.get('autores') or []
    nombre = plano(autores[0]).strip() if autores else ''
    if not nombre or nombre in COLECTIVOS:
        return ()
    partes = [p for p in re.findall(r'[a-z]+', nombre) if len(p) >= 3]
    return tuple(partes[1:] or partes)


def del_libro(texto, libro):
    """¿La página es de este libro? Su ISBN (con o sin guiones), o su título y un apellido de su autor; con autoría
    colectiva, un título largo (25 letras o más) basta."""
    if libro['isbn13'] in re.sub(r'(?<=\d)[-\s.](?=\d)', '', texto):
        return True
    p, tit, apes = plano(texto), titulo_corto(libro), apellidos(libro)
    if len(tit) < 8 or tit not in p:
        return False
    return any(a in p for a in apes) if apes else len(tit) >= 25


def extracto(texto, libro):
    """El trozo de la página alrededor de la primera mención del libro (ISBN o título)."""
    p = plano(texto)
    pos = [i for i in (p.find(titulo_corto(libro)), re.sub(r'(?<=\d)[-\s.](?=\d)', '', p).find(libro['isbn13'])) if i >= 0]
    inicio = max(0, min(pos) - 300) if pos else 0
    return texto[inicio:inicio + EXTRACTO]


def _sin_comprobar(resumen, fuentes):
    """Nombres propios y cifras del resumen que no salen de `fuentes` (texto plano). Lista vacía = todo comprobado."""
    faltan = []
    for cifra in re.findall(r'\d+(?:[.,]\d+)*', resumen):
        if re.sub(r'[.,]', '', cifra) not in re.sub(r'(?<=\d)[.,](?=\d)', '', fuentes):
            faltan.append(cifra)
    for frase in re.split(r'(?<=[.!?¡¿:;«"])\s+', resumen):
        palabras = re.findall(r"[\wÁÉÍÓÚÜÑáéíóúüñ'’-]+", frase)
        for i, palabra in enumerate(palabras):
            if not palabra[:1].isupper() or palabra.isdigit():
                continue
            if i == 0 and plano(palabra) in ARRANQUES:
                continue
            if i == 0 and not (len(palabras) > 1 and palabras[1][:1].isupper()):
                continue  # mayúscula de principio de frase: solo cuenta si va pegada a otro nombre
            if plano(palabra) not in fuentes:
                faltan.append(palabra)
    return faltan


def comprobar(resumen, extractos, libro):
    """Motivo por el que el resumen no vale, o '' si vale."""
    resumen = (resumen or '').strip()
    if not 150 <= len(resumen) <= 650:
        return f'longitud {len(resumen)}'
    fuentes = plano(' '.join([*extractos, libro.get('titulo') or '', *(libro.get('autores') or []), libro.get('editorial') or '']))
    faltan = _sin_comprobar(resumen, fuentes)
    if faltan:
        return 'sin fuente: ' + ', '.join(dict.fromkeys(faltan))
    return ''


def json_de(respuesta):
    """La lista JSON de una respuesta de ChatGPT (con o sin texto alrededor); [] si no se lee."""
    texto = respuesta or ''
    try:
        return json.loads(texto[texto.index('['):texto.rindex(']') + 1])
    except ValueError:
        return []


# --- ChatGPT -----------------------------------------------------------------------------------------------------

def enviar_puerto(pregunta):
    """Una consulta por scripts/gpt-consulta.mjs en el Edge de GPT_PUERTO (pruebas a mano; nunca el 9240)."""
    r = subprocess.run(['node', str(ROOT / 'scripts/gpt-consulta.mjs')], cwd=ROOT, input=pregunta, capture_output=True,
                       text=True, encoding='utf-8', errors='replace', timeout=1900,
                       env={**os.environ, 'GPT_MODO': os.environ.get('GPT_MODO', 'instant'), 'GPT_PROCESO': 'sinopsis-documentada'})
    return r.stdout if r.returncode == 0 else ''


def enviar_carril(pregunta):
    """Una consulta por el conductor de los textos (mismo Edge, turno y pausas que las fichas), como la clasificación;
    CarrilSinCupo si ChatGPT no puede contestar (la franja acaba)."""
    if 'clasificacion_para_sinopsis' not in sys.modules:
        import importlib.util
        spec = importlib.util.spec_from_file_location('clasificacion_para_sinopsis', ROOT / 'scripts/reading-classification-verdicts.py')
        modulo = importlib.util.module_from_spec(spec)
        sys.modules['clasificacion_para_sinopsis'] = modulo
        spec.loader.exec_module(modulo)
    return sys.modules['clasificacion_para_sinopsis'].preguntar_carril(pregunta)


def fila(libro):
    return f"{libro['isbn13']} | {libro.get('titulo')} | {', '.join(libro.get('autores') or [])} | {libro.get('editorial') or ''}"


# --- Un lote -----------------------------------------------------------------------------------------------------

def documentar_lote(libros, enviar, pedir, hoy):
    """{isbn: resultado} con resultado = {'sinopsis': {...}} para el almacén o {'motivo': '...'} para revisión."""
    hoy_iso = hoy.isoformat()
    propuestas = {str(p.get('isbn')): p.get('paginas') or [] for p in json_de(enviar(PROMPT_BUSCAR + '\n'.join(map(fila, libros))))
                  if isinstance(p, dict)}
    salida, hechos = {}, {}
    for libro in libros:
        isbn = libro['isbn13']
        urls = [u for u in propuestas.get(isbn, []) if isinstance(u, str) and u.startswith('https://')][:MAX_PAGINAS]
        if isbn not in propuestas:
            salida[isbn] = {'motivo': 'sin_respuesta'}
            continue
        if not urls:
            salida[isbn] = {'motivo': 'sin_paginas'}
            continue
        comprobadas = []
        for url in urls:
            try:
                ficha = pedir(url)
            except HTTPError:
                continue
            if not ficha or not ficha[1]:
                continue
            literal = sa.literal_de(ficha[1], ficha[0], isbn)
            if literal and sa.valida(libro, literal):
                salida[isbn] = {'sinopsis': {**literal, 'fecha': hoy_iso}}
                break
            texto = visible(ficha[1])
            if del_libro(texto, libro):
                comprobadas.append((ficha[0], extracto(texto, libro)))
        if isbn in salida:
            continue
        if not comprobadas:
            salida[isbn] = {'motivo': 'paginas_no_comprobadas', 'urls': urls}
        elif sum(len(e) for _, e in comprobadas) < MIN_HECHOS:
            salida[isbn] = {'motivo': 'sin_hechos', 'urls': [u for u, _ in comprobadas]}
        else:
            hechos[isbn] = comprobadas
    if hechos:
        pedido = [{'isbn': i, 'datos': fila(next(b for b in libros if b['isbn13'] == i)), 'extractos': [e for _, e in h]}
                  for i, h in hechos.items()]
        redactadas = {str(r.get('isbn')): r.get('sinopsis') or '' for r in json_de(enviar(PROMPT_REDACTAR + json.dumps(pedido, ensure_ascii=False)))
                      if isinstance(r, dict)}
        for isbn, comprobadas in hechos.items():
            libro = next(b for b in libros if b['isbn13'] == isbn)
            urls = [u for u, _ in comprobadas]
            resumen = re.sub(r'\s+', ' ', redactadas.get(isbn, '')).strip()
            if isbn not in redactadas:
                motivo = 'sin_redaccion'
            elif not resumen:  # ChatGPT dice que las páginas no cuentan de qué trata (precio, páginas, ISBN...)
                motivo = 'paginas_sin_contenido'
            else:
                motivo = comprobar(resumen, [e for _, e in comprobadas], libro)
            texto = {'url': urls[0], 'breve': resumen, 'tipo': sa.TIPO_DOCUMENTADO, 'fuentes': urls, 'fecha': hoy_iso}
            if not motivo and not sa.valida(libro, texto):
                motivo = 'cortada_o_en_otro_idioma'
            salida[isbn] = {'motivo': motivo, 'urls': urls} if motivo else {'sinopsis': texto}
    return salida


# --- Cola, revisión y franja ----------------------------------------------------------------------------------------

def cola(catalogo, almacen, hoy):
    """Publicados sin sinopsis a los que toca documentar, los más recientes primero; y la lista de los sin fecha."""
    hoy_iso = hoy.isoformat()
    toca, sin_fecha = [], []
    for libro in catalogo['libros']:
        if not respaldo.sin_sinopsis(libro):
            continue
        valor = almacen.get(libro['isbn13'])
        estado = sa.para_ia(libro, valor, hoy)
        intento = (valor or {}).get('ia') if isinstance(valor, dict) else None
        if estado == 'sin_fecha':
            sin_fecha.append(libro)
        elif estado == 'si' and not (intento and intento.get('hasta', '') > hoy_iso):
            toca.append(libro)
    toca.sort(key=lambda b: (respaldo.cercania(b, hoy), b['isbn13']))
    return toca, sin_fecha


def revision(catalogo, almacen, sin_fecha, hoy):
    """Lista de revisión: libros sin fecha (no se generan) y publicados sin fuente comprobada, con su motivo."""
    lista = {b['isbn13']: {'id': b['id'], 'titulo': b.get('titulo'), 'motivo': 'sin_fecha'} for b in sin_fecha}
    por_isbn = {b['isbn13']: b for b in catalogo['libros'] if respaldo.sin_sinopsis(b)}
    for isbn, valor in almacen.items():
        if isbn in por_isbn and isinstance(valor, dict) and not sa.hallada(valor) and valor.get('ia'):
            lista[isbn] = {'id': por_isbn[isbn]['id'], 'titulo': por_isbn[isbn].get('titulo'), **valor['ia']}
    return {'fecha': hoy.isoformat(), 'libros': dict(sorted(lista.items()))}


def documentar(catalogo, almacen, hoy, *, enviar, pedir, segundos, max_libros=None, reloj=time.monotonic,
               guardar=lambda almacen, cuenta: None):
    """Documenta lotes hasta agotar `segundos` (no empieza un lote pasado el plazo) y llama a `guardar` tras cada uno
    (si la franja se corta, lo hecho queda). Un lote que falla (ChatGPT sin cupo o sin sesión) acaba la franja. Cambia
    `almacen` en sitio y devuelve (cuenta, resultados)."""
    toca, sin_fecha = cola(catalogo, almacen, hoy)
    if max_libros:
        toca = toca[:max_libros]
    cuenta = {'cola': len(toca), 'sin_fecha': len(sin_fecha), 'literal': 0, 'documentada': 0, 'revision': 0}
    resultados, inicio = {}, reloj()
    for i in range(0, len(toca), LOTE):
        if reloj() - inicio >= segundos:
            break
        lote = toca[i:i + LOTE]
        try:
            hechos = documentar_lote(lote, enviar, pedir, hoy)
        except Exception as exc:  # noqa: BLE001 - sin cupo, sin sesión o web rota: acaba la franja, lo hecho se queda
            print(f'  franja acabada: {type(exc).__name__}: {str(exc)[:200]}', flush=True)
            break
        for isbn, r in hechos.items():
            resultados[isbn] = r
            if 'sinopsis' in r:
                almacen[isbn] = r['sinopsis']
                cuenta['documentada' if r['sinopsis'].get('tipo') == sa.TIPO_DOCUMENTADO else 'literal'] += 1
            else:
                marca = almacen.get(isbn) if isinstance(almacen.get(isbn), dict) else {}
                almacen[isbn] = {**marca, 'ia': {'fecha': hoy.isoformat(), 'motivo': r['motivo'],
                                                 'hasta': (hoy + timedelta(days=1 if r['motivo'] in PASAJEROS else REINTENTO_DIAS)).isoformat(),
                                                 **({'urls': r['urls']} if r.get('urls') else {})}}
                cuenta['revision'] += 1
        print(f'  lote {i // LOTE + 1}: {json.dumps(cuenta)}', flush=True)
        guardar(almacen, cuenta)
    return cuenta, resultados


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--carril', action='store_true', help='pregunta con el conductor del carril de textos')
    parser.add_argument('--minutos', type=float, default=15)
    parser.add_argument('--libros', type=int, default=0)
    parser.add_argument('--sin-guardar', action='store_true', help='prueba: no escribe en catalogo-estado')
    parser.add_argument('--informe', action='store_true', help=f'deja cada resultado en {INFORME.name} (prueba)')
    args = parser.parse_args(argv)
    import reading_catalogue_store as store
    from ci import proceso
    proceso.red(['git', 'fetch', '-q', 'origin', 'main'], cwd=ROOT)
    catalogo = store.from_git(ROOT, 'origin/main') or store.load(ROOT / 'data/reading-catalogue.json')
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    almacen = sa.abrir()
    guardar_almacen = sa.guardador(copy.deepcopy(almacen))

    def guardar(almacen, cuenta):
        if args.sin_guardar:
            return
        guardar_almacen(almacen, cuenta)
        _, sin_fecha = cola(catalogo, almacen, hoy)
        datos = json.dumps(revision(catalogo, almacen, sin_fecha, hoy), ensure_ascii=False, indent=1).encode('utf-8')
        catalogo_estado.escribir(REVISION, datos, f'Sinopsis a revisar: {len(json.loads(datos)["libros"])}')
    cuenta, resultados = documentar(catalogo, almacen, hoy, enviar=enviar_carril if args.carril else enviar_puerto,
                                    pedir=sa.pedidor(ia=True), segundos=args.minutos * 60, max_libros=args.libros or None,
                                    guardar=guardar)
    print(f'Sinopsis documentadas: {json.dumps(cuenta)}', flush=True)
    if args.informe:
        INFORME.parent.mkdir(exist_ok=True)
        INFORME.write_text(json.dumps(resultados, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
