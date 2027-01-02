"""Los libros publicados, de 16 en 16: una búsqueda de Amazon con sus ISBN trae sus tarjetas (scripts/reading-amazon-audit.py run).

25/12/2026: la web deja de enseñar un precio a los tres días de comprobarlo (OFFER_MAX_DAYS) y 21.613 formatos llevaban
sin comprobarse desde el día 13; el recorrido por categorías solo había visto 11.436 de los 29.980 publicados. La tarjeta
trae formatos con su ASIN, precio, valoración, opiniones, «Más vendido» y Kindle Unlimited; la ficha, abierta una a una,
ya no trae el precio de los formatos que no son el suyo. Todo el catálogo son unas 1.900 páginas.

Cada tarjeta se guarda como una fila más de los listados (amazon_listados.FONDO) y se publica por su mismo camino
(amazon_listados_aplicar). Solo cuenta la tarjeta del libro pedido: por ISBN, por el ASIN que ya tiene en el catálogo o,
en las tapas con ASIN B0…, por su título si no hay otro igual en el lote.

Repesca (02/01/2027): 11.000 ofertas seguían sin precio porque la tarjeta del papel no lista todos los formatos. Cuando
no queda ISBN por preguntar, se buscan sus ASIN de 16 en 16 (Amazon devuelve esos productos, de cualquier formato). Esas
tarjetas no traen una fila completa del libro, así que su precio va aparte (amazon_listados.PRECIOS_ASIN) y no al fondo.
El audiolibro queda fuera: la tarjeta mezcla el precio de socio con el público.

Detrás de los publicados van los que la carga aparcó (`aparcados`): su tarjeta los mete en el fondo y desde ahí el lector
de fichas los trata como a cualquiera (amazon_fichas_completas.cola_de).
"""
import json
import random
import subprocess
import time
from datetime import date, timedelta
from urllib.parse import quote

import amazon_barrido
import amazon_listados
from reading_amazon_market import asin_from_url, key

LOTE = 16        # las tarjetas de una página: con más ISBN, Amazon devuelve 16 igual
CADA_DIAS = 2    # la web enseña un precio tres días: con dos siempre queda uno de margen
ESTRENO_DIAS = 7  # recién salido se pregunta a diario: el primer día Amazon enseña una sola tapa y las demás y el Kindle, después
APARCADOS_DIAS = 30  # un aparcado visto o no encontrado no se vuelve a preguntar hasta entonces
CERCA = 60       # días de alrededor de hoy que van primero
PAGINAS_PESTANA = 100
HECHOS = amazon_listados.LOCAL / 'lotes.json'  # {isbn13: último día en que se preguntó y Amazon no lo enseñó}
DEPARTAMENTO = {'ebook': 'digital-text', 'tapa-blanda': 'stripbooks', 'tapa-dura': 'stripbooks', 'bolsillo': 'stripbooks'}
SIN_PRECIO_DIAS = 30  # una oferta que Amazon no enseña o enseña sin precio no se vuelve a preguntar hasta entonces


def aparcados(pendientes, descartados, en_catalogo):
    """Libros que la carga dejó fuera por algo que su ficha sí dice y que nadie iba a abrir: la API no daba su materia, su
    autor o su fecha. El 26/12/2026 había 1.235 de editoriales españolas sin estar ni en el fondo de los listados.
    `pendientes` es {ASIN: {isbn13…}} y `descartados`, las líneas de descartados.jsonl (catalogo-estado)."""
    salida = {}
    for asin, dato in [*((d.get('asin'), d) for d in descartados), *pendientes.items()]:
        isbn = (dato or {}).get('isbn13') or amazon_listados.isbn_de_asin(asin)
        if isbn and isbn.startswith(('97884', '97913')) and isbn not in en_catalogo:
            salida[isbn] = {'isbn13': isbn, 'formatos_compra': [{'url': f'https://www.amazon.es/dp/{asin}'}]}
    return list(salida.values())


def de_la_carga(en_catalogo):
    """`aparcados` de la rama catalogo-estado; [] si no se puede leer (otra vuelta será)."""
    import catalogo_estado
    try:
        pendientes = json.loads(catalogo_estado.leer('pendientes.json') or b'{}')
        lineas = (catalogo_estado.leer('descartados.jsonl') or b'').decode('utf-8').splitlines()
        return aparcados(pendientes, [json.loads(x) for x in lineas if x.strip()], en_catalogo)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'Aparcados de la carga sin leer: {exc}', flush=True)
        return []


def url(pedidos, departamento='stripbooks'):
    return f'https://www.amazon.es/s?i={departamento}&k={quote("|".join(pedidos))}'


def sin_precio(libros, preguntados, hoy, en_cola):
    """[(departamento, [(asin, isbn13, formato)…de LOTE en LOTE])] de las ofertas publicadas cuyo precio no se ve o
    está a punto de caducar. Los libros que ya van en la cola por ISBN se dejan para después."""
    dia = date.fromisoformat(hoy)
    corte = (dia - timedelta(days=CADA_DIAS)).isoformat()
    hace = (dia - timedelta(days=SIN_PRECIO_DIAS)).isoformat()
    por_departamento = {}
    for b in libros:
        isbn = b.get('isbn13')
        if b.get('estado') != 'publicado' or not isbn or isbn in en_cola:
            continue
        for o in b.get('formatos_compra') or []:
            fmt = o.get('formato')
            asin = asin_from_url(o.get('fuente_url') or o.get('url'))
            if fmt not in DEPARTAMENTO or not asin:
                continue
            if o.get('precio_centimos') and (o.get('fecha_verificacion') or '') > corte:
                continue
            antes = (preguntados.get(isbn) or {}).get(fmt) or {}
            if antes.get('asin') == asin and antes.get('visto', '') > (corte if antes.get('precio_centimos') else hace):
                continue
            por_departamento.setdefault(DEPARTAMENTO[fmt], []).append((asin, isbn, fmt))
    return [(dep, pedidos[i:i + LOTE]) for dep, pedidos in sorted(por_departamento.items())
            for i in range(0, len(pedidos), LOTE)]


def precios_de(datos, asins):
    """{asin: céntimos} de los `asins` pedidos que las tarjetas enseñan con precio."""
    precios = {}
    for t in datos.get('tarjetas') or []:
        if t.get('patrocinado'):
            continue
        for f in t.get('formatos') or []:
            if f.get('asin') in asins and (c := amazon_listados.centimos(f.get('precio'))):
                precios.setdefault(f['asin'], c)
    return precios


def vistos_en_fondo(isbns, path=None):
    """{isbn13: último día visto con tarjeta} de `isbns`, sin cargar el fondo entero en memoria (medio millón de filas)."""
    vistos = {}
    try:
        with open(path or amazon_listados.FONDO, encoding='utf-8', errors='replace') as f:
            for linea in f:
                isbn = linea[2:15]
                if isbn not in isbns:
                    continue
                try:
                    fila = json.loads(linea)[1]
                except (ValueError, IndexError):
                    continue  # línea a medias
                if fila.get('titulo') and (fila.get('visto') or '') > vistos.get(isbn, ''):  # sin título es solo la ruta
                    vistos[isbn] = fila['visto']
    except OSError:
        pass
    return vistos


def titulo_corto(texto):
    return key(str(texto or '').split(':')[0].split('(')[0])


def repartir(filas, impresos, libros):
    """{isbn13 pedido: fila} de las tarjetas de una página. `filas` e `impresos` son los de amazon_listados.libros."""
    hechas, usadas = {}, set()
    for isbn, fila in filas.items():
        suyos = [isbn, *fila.get('otras_ediciones', [])]
        for pedido in (i for i in suyos if i in libros and i not in hechas):
            propio = fila
            if pedido != isbn:  # el libro pedido es otro formato de la tarjeta: su ASIN, no el de delante, ni su portada
                asin = next((f['asin'] for f in fila.get('formatos') or [] if amazon_listados.isbn_de_asin(f['asin']) == pedido), None)
                if not asin:
                    continue
                propio = {**{k: v for k, v in fila.items() if k not in ('imagen', 'formato', 'precio_centimos', 'pvp_centimos')}, 'asin': asin}
            hechas[pedido] = propio
            usadas.add(fila['asin'])
    de_asin = {a: i for i, b in libros.items() for o in b.get('formatos_compra') or []
               if (a := asin_from_url(o.get('fuente_url') or o.get('url')))}
    sueltas = []
    for fila in impresos.values():
        asins = [fila['asin'], *(f['asin'] for f in fila.get('formatos') or [])]
        pedido = next((de_asin[a] for a in asins if a in de_asin), None)
        if pedido and pedido not in hechas:
            hechas[pedido] = fila
        elif not pedido:
            sueltas.append(fila)
    faltan = {}
    for isbn, b in libros.items():
        if isbn not in hechas:
            faltan.setdefault(titulo_corto(b.get('titulo')), []).append(isbn)
    por_titulo = {}
    for fila in sueltas:
        por_titulo.setdefault(titulo_corto(fila.get('titulo')), []).append(fila)
    for titulo, isbns in faltan.items():
        if titulo and len(isbns) == 1 and len(por_titulo.get(titulo, [])) == 1:
            hechas[isbns[0]] = por_titulo[titulo][0]
    return {i: {k: v for k, v in f.items() if k != 'nodos'} for i, f in hechas.items()}


class Lotes:
    def __init__(self, lector, pausa=(1.0, 2.5)):
        self.lector, self.pausa = lector, pausa
        self.extractor = amazon_listados.EXTRACTOR.read_text(encoding='utf-8')
        self.hechos = amazon_listados._leer(HECHOS, {})
        self.vistos, self.conocidos, self.cola, self.paginas = {}, set(), [], 0
        self.precios, self.repesca = amazon_listados._leer(amazon_listados.PRECIOS_ASIN, {}), []

    def poner_cola(self, libros, hoy, aparcados=()):
        """Los publicados sin tarjeta de los últimos CADA_DIAS (un día si acaban de salir), los de fecha más cercana a hoy delante, y detrás los
        `aparcados` por la carga; devuelve cuántos."""
        publicados = {b['isbn13']: b for b in libros if b.get('estado') == 'publicado' and b.get('isbn13')}
        fuera = {b['isbn13']: b for b in aparcados if b['isbn13'] not in publicados}
        if (nuevos := (set(publicados) | set(fuera)) - self.conocidos):
            self.vistos.update(vistos_en_fondo(nuevos))
            self.conocidos |= nuevos
        dia = date.fromisoformat(hoy)
        corte, ayer = ((dia - timedelta(days=d)).isoformat() for d in (CADA_DIAS, 1))
        estreno = (dia - timedelta(days=ESTRENO_DIAS)).isoformat()

        def toca(isbn):
            salio = publicados[isbn].get('fecha_publicacion') or ''
            return self.ultimo(isbn) <= (ayer if estreno <= salio <= hoy else corte)

        def orden(isbn):
            try:
                lejos = abs((date.fromisoformat(publicados[isbn].get('fecha_publicacion') or '') - dia).days)
            except ValueError:
                lejos = 9999
            visto = self.ultimo(isbn)
            return (0, lejos) if lejos <= CERCA else (1, visto, lejos)
        self.cola = [publicados[i] for i in sorted(filter(toca, publicados), key=orden)]
        hace = (dia - timedelta(days=APARCADOS_DIAS)).isoformat()
        por_ver = [b for i, b in fuera.items() if self.ultimo(i) <= hace]
        print(f'Precios y formatos: {len(self.cola)} libros publicados y {len(por_ver)} aparcados por la carga por preguntar, '
              f'de {LOTE} en {LOTE}', flush=True)
        self.cola += por_ver
        self.repesca = sin_precio(libros, self.precios, hoy, {b['isbn13'] for b in self.cola})
        if self.repesca:
            print(f'Precios y formatos: {sum(len(p) for _, p in self.repesca)} ofertas sin precio por preguntar por ASIN',
                  flush=True)
        return len(self.cola) + sum(len(p) for _, p in self.repesca)

    def ultimo(self, isbn):
        return max(self.vistos.get(isbn, ''), self.hechos.get(isbn, ''))

    def pendiente(self):
        return bool(self.cola or self.repesca)

    def leer(self, direccion):
        if self.lector.ws is None or self.paginas >= PAGINAS_PESTANA:  # una pestaña vieja acumula memoria
            self.lector.cerrar()
            self.lector.abrir()
            self.paginas = 0
        amazon_barrido.cargar_rapido(self.lector, direccion)
        self.paginas += 1
        return json.loads(self.lector.evaluar(self.extractor) or '{}')

    def pagina(self, direccion):
        """Las tarjetas de una búsqueda o None si hay captcha. OSError si se pierde la pestaña o no trae nada."""
        try:
            datos = self.leer(direccion)
        except Exception as exc:  # noqa: BLE001 - websocket cerrado a mitad
            self.lector.cerrar()
            raise OSError(f'Edge lector: {exc!r}') from exc
        if datos.get('captcha'):
            return None
        if not datos.get('tarjetas') and not datos.get('sin_resultados'):
            self.lector.cerrar()
            raise OSError('búsqueda sin tarjetas')
        return datos

    def turno_repesca(self, hoy):
        departamento, pedidos = self.repesca[0]
        datos = self.pagina(url([a for a, _, _ in pedidos], departamento))
        if datos is None:
            return 'captcha'
        precios = precios_de(datos, {a for a, _, _ in pedidos})
        for asin, isbn, fmt in pedidos:
            self.precios.setdefault(isbn, {})[fmt] = {'asin': asin, 'visto': hoy,
                                                      **({'precio_centimos': precios[asin]} if asin in precios else {})}
        amazon_listados._escribir(amazon_listados.PRECIOS_ASIN, self.precios)
        self.repesca = self.repesca[1:]
        print(f'Precios y formatos por ASIN: {len(precios)} de {len(pedidos)} (quedan {len(self.repesca)} búsquedas)', flush=True)
        return self.hecho()

    def hecho(self):
        if not self.pendiente():
            self.lector.cerrar()
        time.sleep(random.uniform(*self.pausa))
        return 'lote'

    def turno(self, hoy):
        """Una página: 'captcha', 'lote' o None si no queda nada. OSError si se pierde la pestaña (el lote sigue en cola)."""
        if not self.cola:
            return self.turno_repesca(hoy) if self.repesca else None
        libros = {b['isbn13']: b for b in self.cola[:LOTE]}
        datos = self.pagina(url(libros))
        if datos is None:
            return 'captcha'
        impresos = {}
        filas, _ = amazon_listados.libros(datos, '', hoy, impresos)
        hechas = repartir(filas, impresos, libros)
        amazon_listados.FONDO.parent.mkdir(parents=True, exist_ok=True)
        with open(amazon_listados.FONDO, 'a', encoding='utf-8') as f:
            for isbn, fila in hechas.items():
                f.write(json.dumps([isbn, fila], ensure_ascii=False, sort_keys=True) + '\n')
        for isbn in libros:
            if isbn in hechas:
                self.vistos[isbn] = hoy
                self.hechos.pop(isbn, None)
            else:
                self.hechos[isbn] = hoy
        amazon_listados._escribir(HECHOS, self.hechos)
        self.cola = self.cola[len(libros):]
        print(f'Precios y formatos: {len(hechas)} de {len(libros)} (quedan {len(self.cola)})', flush=True)
        return self.hecho()
