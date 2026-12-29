"""Sinopsis de los libros publicados que no la tienen, recogidas aparte de la carga (.github/workflows/reading-sinopsis.yml).

25/12/2026: faltaban 22.356 sinopsis y solo se habían pedido 404. La búsqueda iba la última en «Autores pendientes», que
comparte turno con la carga: sin tiempo o cedía. Aquí `recoger` pide la ficha de todostuslibros por ISBN, una por
segundo y las fechas más cercanas primero, y guarda lo que encuentra en `sinopsis.json` de la rama catalogo-estado: no
toca el catálogo ni ocupa el turno. Quien publica (sinopsis_refresh) las coloca de golpe con `aplicar`, sin red.

26/12/2026: 1.769 libros ya publicados seguían sin sinopsis en todostuslibros, Amazon y Google Books. En una muestra de
60 (.ci/sinopsis-fuentes-ia-2026-12-26.md) la web de la editorial la tenía en 8, Marcial Pons en 3 y Popular Libros en 1;
Agapea solo enseña un avance cortado (el texto entero va por un AJAX que su robots.txt veta), Open Library en ninguno, y
Casa del Libro y La Central vetan su buscador y no tienen ficha por ISBN. Si todostuslibros no la tiene, se miran
Marcial Pons (`/libros/x/<ISBN>/`) y Popular Libros (`LIBRERIAS`): la sinopsis se guarda literal (los mismos
limpiadores que la ficha editorial), con la URL de la página, y solo si el JSON-LD de esa página declara ese ISBN.
Las webs de editorial no tienen una ruta común: las encuentra el carril de ChatGPT (scripts/sinopsis_documentada.py).

Fechas (David, 26/12): un libro que ninguna fuente tiene se vuelve a mirar el día de su salida si aún no ha salido,
a los 2 días si salió esta semana y a los 30 si es más antiguo (`reintento`); una marca anterior a la salida vence ese
día. Solo un libro ya publicado y mirado otra vez después de salir pasa a la sinopsis documentada (`para_ia`).

sinopsis.json: {ISBN: {url, breve, completa}} (o {url, breve, tipo: 'resumen_documentado', fuentes} del carril); si
ninguna fuente la tiene, {ISBN: {hasta, mirado, miradas: [...], ia?}} (no se repite hasta `hasta`; una fuente nueva sí
se mira antes). El formato anterior, {ISBN: 'AAAA-MM-DD'}, cuenta como mirado solo en todostuslibros 30 días antes.
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import re
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogo_estado  # noqa: E402
import fecha_cercana  # noqa: E402
import sinopsis_google_books as respaldo  # noqa: E402
from reading_sinopsis_corte import detecta_sinopsis_cortada  # noqa: E402
from reading_sinopsis_idioma import detecta_sinopsis_idioma  # noqa: E402
from reading_ttl_source import consulta_ttl, ttl_sinopsis  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NOMBRE = 'sinopsis.json'
REINTENTO_DIAS = 30
RECIEN_DIAS = 7        # «salió esta semana»
RECIEN_REINTENTO = 2   # ...se vuelve a mirar a los 2 días, no a los 30
GUARDAR_CADA = 40 * 60
TTL = 'todostuslibros'
# Librería -> segundos entre peticiones (ninguna pide Crawl-delay en su robots.txt; se va a una por segundo).
LIBRERIAS = {'marcialpons': 1.0, 'popularlibros': 1.0}
FUENTES = (TTL, *LIBRERIAS)
TIPO_DOCUMENTADO = 'resumen_documentado'
UA = 'DavidPortoReadingCatalogue/1.0 (davidportodiaz.com)'
SIN_IA = re.compile(r'^\s*content-signal:[^\n]*ai-input\s*=\s*no', re.I | re.M)
GUION = re.compile(r'<script\b([^>]*)>(.*?)</script>', re.S | re.I)


def abrir(leer=catalogo_estado.leer):
    crudo = leer(NOMBRE)
    return json.loads(crudo) if crudo else {}


def hallada(valor):
    """¿Es una sinopsis recogida (y no la marca de «ninguna fuente la tiene»)?"""
    return isinstance(valor, dict) and bool(valor.get('url'))


def _campos(texto):
    """Campos del catálogo. La documentada (redactada con hechos de varias páginas) solo lleva el texto breve y su
    propio tipo: nunca pasa por `sinopsis_completa` de la editorial."""
    if texto.get('tipo') == TIPO_DOCUMENTADO:
        return {'sinopsis_fuente_url': texto['url'], 'sinopsis_breve': texto['breve'], 'sinopsis_tipo': TIPO_DOCUMENTADO}
    return {'sinopsis_fuente_url': texto['url'], 'sinopsis_breve': texto['breve'],
            'sinopsis_completa': texto['completa'], 'sinopsis_tipo': 'extracto_editorial'}


def valida(libro, texto):
    """La misma vara que el contrato del catálogo: ni cortada ni en otro idioma."""
    puesto = {**libro, **_campos(texto)}
    if RECORTADA.search(puesto.get('sinopsis_completa') or puesto['sinopsis_breve']):
        return False
    return not detecta_sinopsis_cortada(puesto) and not detecta_sinopsis_idioma(puesto)


def aplicar(catalogo, almacen):
    """Coloca en los libros sin sinopsis la que ya está recogida; devuelve cuántas. Sin red."""
    puestas = 0
    for libro in catalogo['libros']:
        texto = almacen.get(libro.get('isbn13'))
        if hallada(texto) and respaldo.sin_sinopsis(libro) and valida(libro, texto):
            libro.update(_campos(texto))
            puestas += 1
    return puestas


def podar(catalogo, almacen):
    """Fuera del almacén lo que ya está en el catálogo: solo queda lo pendiente de publicar y los intentos fallidos."""
    faltan = {b['isbn13'] for b in catalogo['libros'] if respaldo.sin_sinopsis(b)}
    for isbn in [i for i in almacen if i not in faltan]:
        del almacen[isbn]


# --- Fechas: cuándo se vuelve a mirar y cuándo pasa a la sinopsis documentada ---------------------------------

def salida(libro):
    """Primer día de la fecha de publicación (una de mes o de año cuenta desde su día 1); None si no se lee."""
    tramo = fecha_cercana.periodo(libro.get('fecha_publicacion'))
    return tramo[0] if tramo else None


def reintento(libro, hoy):
    """Día en que se vuelve a mirar un libro que ninguna fuente tiene: el de su salida si aún no ha salido (nunca más
    tarde que REINTENTO_DIAS), a los RECIEN_REINTENTO si salió esta semana, a los REINTENTO_DIAS si es anterior."""
    normal = hoy + timedelta(days=REINTENTO_DIAS)
    dia = salida(libro)
    if dia and dia > hoy:
        return min(dia, normal).isoformat()
    if dia and (hoy - dia).days < RECIEN_DIAS:
        return (hoy + timedelta(days=RECIEN_REINTENTO)).isoformat()
    return normal.isoformat()


def _marca(valor):
    """(hasta, mirado, miradas) de una marca de «no la tiene»; None si no hay marca."""
    if isinstance(valor, str):  # formato anterior: solo todostuslibros, REINTENTO_DIAS antes del vencimiento
        try:
            mirado = (date.fromisoformat(valor) - timedelta(days=REINTENTO_DIAS)).isoformat()
        except ValueError:
            mirado = ''
        return valor, mirado, (TTL,)
    if isinstance(valor, dict) and not hallada(valor) and valor.get('hasta'):
        return valor['hasta'], valor.get('mirado', ''), tuple(valor.get('miradas', ()))
    return None


def vence(valor, libro):
    """Día en que vence la marca: su `hasta`, o el día de salida si se miró antes de que el libro saliera."""
    marca = _marca(valor)
    if not marca:
        return ''
    hasta, mirado, _ = marca
    dia = salida(libro)
    return min(hasta, dia.isoformat()) if dia and mirado < dia.isoformat() else hasta


def por_mirar(valor, hoy_iso, libro=None):
    """Fuentes que faltan por mirar para un ISBN según lo guardado; () si ya está o si todas dijeron que no."""
    if hallada(valor):
        return ()
    marca = _marca(valor)
    if marca and vence(valor, libro or {}) > hoy_iso:
        return tuple(f for f in FUENTES if f not in marca[2])
    return FUENTES


def para_ia(libro, valor, hoy):
    """¿Toca la sinopsis documentada? 'si' solo para un libro ya publicado (fecha de hoy o anterior) al que todas
    las fuentes de siempre han vuelto a mirar después de su salida. Si no: 'hallada', 'sin_fecha' (a revisión, no se
    genera), 'futuro' (se queda con las fuentes de siempre) o 'esperando' (falta volver a mirar tras la salida)."""
    if hallada(valor):
        return 'hallada'
    dia = salida(libro)
    if not dia:
        return 'sin_fecha'
    if dia > hoy:
        return 'futuro'
    marca = _marca(valor)
    if not marca or marca[1] < dia.isoformat() or por_mirar(valor, hoy.isoformat(), libro):
        return 'esperando'
    return 'si'


def recoger(catalogo, almacen, hoy, *, consulta, guardar, segundos, librerias=None, reloj=time.monotonic):
    """Pide las que faltan hasta agotar `segundos`: primero todostuslibros (`consulta(isbn)`), luego cada librería
    (`librerias[nombre](libro)` -> {url, breve, completa} | '' si no la tiene | None si falla). Una fuente que frena
    (403/429) se deja para la próxima pasada sin parar las demás. Devuelve el recuento."""
    librerias = {} if librerias is None else librerias
    podar(catalogo, almacen)
    hoy_iso = hoy.isoformat()
    cola = sorted((b for b in catalogo['libros'] if respaldo.sin_sinopsis(b) and por_mirar(almacen.get(b['isbn13']), hoy_iso, b)),
                  key=lambda b: (respaldo.cercania(b, hoy), b['isbn13']))
    cuenta = {'cola': len(cola), 'encontradas': 0, 'sin_sinopsis': 0, 'errores': 0, 'freno': 0,
              'por_fuente': {f: 0 for f in FUENTES}, 'frenadas': []}
    inicio = guardado = reloj()
    for libro in cola:
        activas = [f for f in FUENTES if f not in cuenta['frenadas'] and (f == TTL or f in librerias)]
        ahora = reloj()
        if ahora - inicio >= segundos or not activas:
            break
        if ahora - guardado >= GUARDAR_CADA:
            guardar(almacen, cuenta)
            guardado = reloj()
        isbn = libro['isbn13']
        anterior = almacen.get(isbn)
        pendientes = por_mirar(anterior, hoy_iso, libro)
        miradas = [f for f in FUENTES if f not in pendientes]  # las que ya dijeron que no y siguen vigentes
        antes = len(miradas)
        pasajero = False
        for fuente in [f for f in pendientes if f in activas]:
            try:
                texto = _de_ttl(consulta, isbn) if fuente == TTL else librerias[fuente](libro)
            except HTTPError:
                cuenta['frenadas'].append(fuente)
                cuenta['freno'] = 1
                pasajero = True
                continue
            if texto is None:  # fallo pasajero: esa fuente vuelve en la próxima pasada
                pasajero = True
                continue
            if texto and valida(libro, texto):
                almacen[isbn] = texto
                cuenta['encontradas'] += 1
                cuenta['por_fuente'][fuente] += 1
                break
            miradas.append(fuente)
        else:
            if pasajero:
                cuenta['errores'] += 1
            if len(miradas) > antes:  # alguna fuente respondió que no la tiene
                vigente = _marca(anterior) and vence(anterior, libro) > hoy_iso
                marca = {'hasta': vence(anterior, libro) if vigente else reintento(libro, hoy),
                         'mirado': hoy_iso, 'miradas': sorted(set(miradas))}
                if isinstance(anterior, dict) and anterior.get('ia'):
                    marca['ia'] = anterior['ia']
                almacen[isbn] = marca
                cuenta['sin_sinopsis'] += 1
    guardar(almacen, cuenta)
    return cuenta


def _de_ttl(consulta, isbn):
    respuesta = consulta(isbn)
    if respuesta is None:
        return None
    hallado = respaldo._textos(ttl_sinopsis, respuesta, isbn)
    return {'url': hallado[0], 'breve': hallado[1][0], 'completa': hallado[1][1]} if hallado else ''


# --- Librerías: ficha por ISBN, comprobada en la página, sinopsis literal ---------------------------------------

def pedidor(pausas=None, timeout=20, dormir=time.sleep, reloj=time.monotonic, abrir_url=urlopen, robots=None, ia=False):
    """pedir(url) -> (url final, HTML); ('', '') si no existe o su robots.txt la veta; None ante fallo pasajero;
    HTTPError 403/429 si la web frena. Respeta la pausa de cada host (1 s si no se dice otra) y su robots.txt; con
    `ia` (el texto irá a ChatGPT), también su `Content-Signal: ai-input=no`."""
    pausas = {} if pausas is None else pausas
    ultimo = {}
    robots = {} if robots is None else robots

    def esperar(host):
        espera = pausas.get(host, 1.0) - (reloj() - ultimo.get(host, -1e9))
        if espera > 0:
            dormir(espera)
        ultimo[host] = reloj()

    def permitido(url):
        partes = urlsplit(url)
        origen = f'{partes.scheme}://{partes.netloc}'
        if origen not in robots:
            reglas = RobotFileParser()
            esperar(partes.netloc)
            try:
                with abrir_url(Request(origen + '/robots.txt', headers={'User-Agent': UA}), timeout=timeout) as r:  # skipcq: BAN-B310 - https
                    crudo = r.read().decode('utf-8', errors='replace')
                if ia and SIN_IA.search(crudo):
                    crudo = 'User-agent: *\nDisallow: /'
                reglas.parse(crudo.splitlines())
            except HTTPError as exc:  # sin robots.txt se puede; si lo niega (401/403), nada
                reglas.parse(['User-agent: *', 'Disallow: /'] if exc.code in (401, 403) else [])
            except (OSError, ValueError):
                return None
            robots[origen] = reglas
        return robots[origen].can_fetch(UA, url)

    def pedir(url):
        if not url.startswith('https://'):
            return '', ''
        ok = permitido(url)
        if not ok:
            return None if ok is None else ('', '')
        esperar(urlsplit(url).netloc)
        cabeceras = {'User-Agent': UA, 'Accept-Language': 'es-ES,es;q=0.9'}
        try:
            with abrir_url(Request(url, headers=cabeceras), timeout=timeout) as r:  # skipcq: BAN-B310 - solo https
                if 'html' not in (r.headers.get('Content-Type') or 'text/html'):
                    return '', ''
                return r.geturl(), r.read(3_000_000).decode('utf-8', errors='replace')
        except HTTPError as exc:
            if exc.code in (403, 429):
                raise  # la web frena: se deja esa fuente para la próxima pasada
            return ('', '') if exc.code in (404, 410) else None
        except (OSError, ValueError):
            return None

    def retirado(url):
        """True solo si consta que el destino ya no está (404, 410 o enviado a la portada); en la duda, False."""
        if not permitido(url):
            return False
        esperar(urlsplit(url).netloc)
        try:
            with abrir_url(Request(url, headers={'User-Agent': UA}, method='HEAD'), timeout=timeout) as r:  # skipcq: BAN-B310 - https
                return urlsplit(r.geturl()).path in ('', '/')
        except HTTPError as exc:
            return exc.code in (404, 410)
        except (OSError, ValueError):
            return False
    pedir.retirado = retirado
    return pedir


def libros_ld(pagina):
    """Objetos Book/Product del JSON-LD de la página (sueltos, en lista, en @graph o en workExample)."""
    for atributos, bloque in GUION.findall(pagina or ''):
        if 'application/ld+json' not in atributos.lower():
            continue
        try:
            datos = json.loads(bloque, strict=False)
        except ValueError:
            continue
        pila = datos if isinstance(datos, list) else [datos]
        while pila:
            nodo = pila.pop(0)
            if not isinstance(nodo, dict):
                continue
            for clave in ('@graph', 'workExample', 'mainEntity'):
                hijos = nodo.get(clave)
                pila.extend(hijos if isinstance(hijos, list) else [hijos] if hijos else [])
            tipo = nodo.get('@type')
            tipos = tipo if isinstance(tipo, list) else [tipo]
            if 'Book' in tipos or 'Product' in tipos:
                yield nodo


def es_del_isbn(nodo, isbn):
    """El nodo es el de ese ISBN: lo declara (con o sin guiones; no basta con que salga en otra parte de la página)."""
    return isbn in re.findall(r'97[89]\d{10}', re.sub(r'(?<=\d)[-\s](?=\d)', '', json.dumps(nodo, ensure_ascii=False)))


def literal_de(pagina, url, isbn):
    """{url, breve, completa} con la descripción literal del JSON-LD que declara ese ISBN; '' si no la hay."""
    for nodo in libros_ld(pagina):
        if es_del_isbn(nodo, isbn):
            texto = _texto(nodo.get('url') if str(nodo.get('url', '')).startswith('https://') else url,
                           html.unescape(str(nodo.get('description') or '')))
            if texto:
                return texto
    return ''


# Avance de ficha recortado por la propia web («... Con humor,...»): Casa del Libro lo pone así en su JSON-LD y el
# detector de cortadas del catálogo no lo ve porque acaba en puntos.
RECORTADA = re.compile(r'(?:[,;:]\s*|\b[a-záéíóúñ]+)(?:\.\.\.|…)\s*$')


def _texto(url, sinopsis):
    textos = respaldo.sinopsis_de(sinopsis) if sinopsis else None
    if not textos or RECORTADA.search(textos[1]):
        return ''
    return {'url': url, 'breve': textos[0], 'completa': textos[1]}


def marcialpons(pedir):
    """Marcial Pons: /libros/<cualquier cosa>/<ISBN>/ es la ficha de ese ISBN (404 si no lo tiene)."""
    def consulta(libro):
        isbn = libro['isbn13']
        ficha = pedir(f'https://www.marcialpons.es/libros/x/{isbn}/')
        if ficha is None:
            return None
        url, pagina = ficha
        if not pagina or not any(es_del_isbn(nodo, isbn) for nodo in libros_ld(pagina)):
            return ''
        # El JSON-LD recorta las largas («...»); la pestaña «Resumen» lleva el texto entero.
        pestana = re.search(r'(?is)id="tab_resumen"[^>]*>(.*?)</div>', pagina)
        crudo = re.sub(r'(?i)<br\s*/?>|</p>', '\n\n', pestana.group(1)) if pestana else ''
        texto = _texto(url, html.unescape(re.sub(r'<[^>]+>', ' ', crudo)).strip().strip('"')) or literal_de(pagina, url, isbn)
        return texto if texto and 'En Marcial Pons Librero' not in texto['completa'] else ''
    return consulta


def popularlibros(pedir):
    """Popular Libros: el buscador por ISBN da la lista; la ficha /libro/… lleva la sinopsis en su JSON-LD."""
    def consulta(libro):
        isbn = libro['isbn13']
        lista = pedir(f'https://www.popularlibros.com/busqueda/listaLibros.php?tipoBus=full&palabrasBusqueda={isbn}')
        if lista is None:
            return None
        enlaces = list(dict.fromkeys(re.findall(r'href="(/libro/[a-z0-9-]+_\d+)"', lista[1])))
        if len(enlaces) != 1:  # ninguno o varios: no es una búsqueda exacta por ISBN
            return ''
        ficha = pedir('https://www.popularlibros.com' + quote(enlaces[0]))
        if ficha is None:
            return None
        return literal_de(ficha[1], ficha[0], isbn) if ficha[1] else ''
    return consulta


def librerias_reales():
    pedir = pedidor(pausas={'www.marcialpons.es': LIBRERIAS['marcialpons'], 'www.popularlibros.com': LIBRERIAS['popularlibros']})
    return {'marcialpons': marcialpons(pedir), 'popularlibros': popularlibros(pedir)}


# --- Guardar: solo lo que cambió esta pasada, sobre lo que haya en la rama (el carril también escribe) ----------

def fusionar(remoto, local, original):
    """Bytes del almacén: el remoto con los cambios de esta pasada (lo que difiere de `original`) encima."""
    datos = json.loads(remoto) if remoto else {}
    for isbn in set(local) | set(original):
        if isbn not in local:
            datos.pop(isbn, None)
        elif local[isbn] != original.get(isbn):
            datos[isbn] = local[isbn]
    return json.dumps(datos, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode('utf-8')


def guardador(original, escribir=catalogo_estado.escribir):
    """guardar(almacen, cuenta): sube los cambios sobre la cabeza de la rama (compare-and-swap de catalogo_estado)."""
    def guardar(almacen, cuenta):
        local = copy.deepcopy(almacen)
        datos = fusionar(None, local, {})
        escribir(NOMBRE, datos, f'Sinopsis recogidas: {sum(hallada(v) for v in local.values())} por publicar',
                 rehacer=lambda remoto: fusionar(remoto, local, original))
        print(f'Sinopsis guardadas: {json.dumps(cuenta)}, {len(datos) // 1024} KB', flush=True)
    return guardar


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--minutos', type=float, default=330)
    args = parser.parse_args()
    import reading_catalogue_store as catalogue_store
    almacen = abrir()
    cuenta = recoger(catalogue_store.load(ROOT / 'data/reading-catalogue.json'), almacen,
                     datetime.now(ZoneInfo('Europe/Madrid')).date(), consulta=consulta_ttl(),
                     guardar=guardador(copy.deepcopy(almacen)), segundos=args.minutos * 60, librerias=librerias_reales())
    if cuenta['cola'] and not cuenta['encontradas'] and not cuenta['sin_sinopsis']:
        sys.exit(f'::error::Ninguna sinopsis pedida de {cuenta["cola"]} que faltan: {json.dumps(cuenta)}')


if __name__ == '__main__':
    main()
