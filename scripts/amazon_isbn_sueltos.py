"""Búsqueda suelta por ISBN de la ruta de categorías de Amazon (David, 23/12: las categorías salen de Amazon, no de la IA).

El barrido por listados (scripts/amazon_listados.py) no llega a todos los libros publicados: miles se quedan sin
`categorias_amazon`. Para ellos, el lector (scripts/reading-amazon-audit.py, Edge 9275 de scripts/amazon_edge.py)
abre la ficha por su ISBN cuando no tiene otra cosa que hacer y lee las migas (#wayfinding-breadcrumbs) con el mismo
extractor de la ficha (amazon_edge_extraer.js: `migas` y `migas_nodos`).

Dentro de la cadena que ya existe, sin sistema paralelo:
- cola: ISBN-13 de los libros publicados sin `categorias_amazon`, sin ruta en las filas de los listados
  (amazon_listados_aplicar.filas_locales + arbol_local) y sin migas en el registro de la ficha; los más cercanos a hoy
  primero. Se recalcula cada vez que el bucle refresca el catálogo de origin/main.
- búsqueda: /dp/ISBN-10 (el ASIN de un libro impreso es su ISBN-10); si no hay ficha, o el ISBN es 979, la búsqueda
  /s?k=ISBN y la ficha de su primer resultado, que solo vale si su ISBN-13 es el del libro.
- salida: una fila con `nodos` (la miga más fina) en fondo.jsonl y las migas en el árbol (ARBOL_ISBN, debajo del del
  barredor en amazon_listados.arbol_completo). La publicación (amazon_listados_aplicar.registro → aplicar_categorias)
  la lleva al libro como cualquier fila del listado.

Tapas con ASIN B0… (21/12: una tapa dura de 2028, B0H8Z34ZBR): el listado no da su ISBN y antes contaban como
solo_digital. amazon_listados las guarda en IMPRESOS_B0; aquí, si su fecha cae en la ventana de la carga, se abre su
ficha (/dp/B0…), se lee el ISBN-13 de los detalles y su fila del listado va a fondo.jsonl con ese ISBN. Van delante
de los ISBN sin ruta: son libros frescos.

Sin topes propios: solo frena ante un captcha o un 429/503 (el bucle espera, el ISBN sigue el primero de la cola).
Cada ISBN buscado se apunta en HECHOS y no vuelve a la cola hasta REPETIR_DIAS después.
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import amazon_listados  # noqa: E402
import amazon_listados_aplicar  # noqa: E402
import fecha_cercana  # noqa: E402

HECHOS = amazon_listados.LOCAL / 'isbn-sueltos.json'  # {isbn13: {'visto': día, 'estado': ...}}
CERCANOS_DIAS = 14  # impresos sin ISBN salidos desde hace tanto (y todo el futuro): no esperan a las fichas
FILAS_B0 = 1000  # filas de impresos en memoria: de sobra para la media hora entre dos poner_cola
REPETIR_DIAS = 30  # un ISBN buscado (con ruta o sin ficha) vuelve a la cola al cabo de tanto
FRENO = (429, 503)  # estados HTTP de la página con los que Amazon pide frenar, como un captcha
FICHA_JS = Path(__file__).with_name('amazon_edge_extraer.js')
ESTADO_JS = "(performance.getEntriesByType('navigation')[0] || {}).responseStatus || 0"


def isbn10(isbn):
    """ISBN-13 978… -> ISBN-10 (el ASIN de la edición impresa); None para 979 o lo que no sea un ISBN-13."""
    isbn = str(isbn or '')
    if not re.fullmatch(r'978\d{10}', isbn):
        return None
    cuerpo = isbn[3:12]
    control = (11 - sum((10 - i) * int(d) for i, d in enumerate(cuerpo)) % 11) % 11
    return cuerpo + ('X' if control == 10 else str(control))


def url_busqueda(isbn):
    return f'https://www.amazon.es/s?k={isbn}&i=stripbooks'


def con_ruta(isbn, filas, arbol):
    return bool(amazon_listados_aplicar.rutas((filas.get(isbn) or {}).get('nodos'), arbol))


def cola(libros, filas, arbol, hechos, hoy, registros=None):
    """ISBN-13 de los libros publicados sin ruta de Amazon, los más cercanos a hoy primero. Fuera: los que ya tienen
    `categorias_amazon`, los que una fila de los listados ya cuelga del árbol, los que el registro de la ficha trae
    con migas (apply_ficha las lleva al libro) y los buscados hace menos de REPETIR_DIAS."""
    limite = (date.fromisoformat(hoy) - timedelta(days=REPETIR_DIAS)).isoformat()
    registros = registros or {}
    hoy_d = date.fromisoformat(hoy)
    salida, vistos = [], set()
    for b in libros:
        isbn = b.get('isbn13')
        if b.get('estado') != 'publicado' or not isbn or isbn in vistos or b.get('categorias_amazon'):
            continue
        vistos.add(isbn)
        if con_ruta(isbn, filas, arbol) or ((registros.get(b.get('id')) or {}).get('ficha') or {}).get('migas'):
            continue
        if ((hechos.get(isbn) or {}).get('visto') or '') > limite:
            continue
        salida.append((fecha_cercana.de_libro(b, hoy_d), isbn))
    return [isbn for _, isbn in sorted(salida)]


def cola_impresos(impresos, hechos, hoy):
    """ASIN B0… de tapas sin ISBN en el listado (amazon_listados.IMPRESOS_B0) cuya fecha cae en la ventana de la carga
    (de hoy − VENTANA_CARGA en adelante), los más cercanos a hoy primero. Fuera los abiertos hace menos de REPETIR_DIAS."""
    hoy_d = date.fromisoformat(hoy)
    desde = (hoy_d - timedelta(days=amazon_listados.VENTANA_CARGA)).isoformat()
    limite = (hoy_d - timedelta(days=REPETIR_DIAS)).isoformat()
    salida = [(fecha_cercana.cercania(fila.get('fecha'), hoy_d), asin) for asin, fila in impresos.items()
              if isinstance(fila, dict) and (fila.get('fecha') or '') >= desde
              and ((hechos.get(asin) or {}).get('visto') or '') <= limite]
    return [asin for _, asin in sorted(salida)]


def isbn13_valido(isbn):
    isbn = str(isbn or '')
    return (bool(re.fullmatch(r'97[89]\d{10}', isbn))
            and sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(isbn)) % 10 == 0)


def ruta_de_migas(datos):
    """Migas de la ficha -> [(nodo, nombre, padre)] desde «Libros», o None si no cuelgan de Libros o falta un nodo."""
    nombres, nodos = datos.get('migas') or [], datos.get('migas_nodos') or []
    if not nombres or len(nombres) != len(nodos) or any(not n for n in nodos) or nodos[0] != amazon_listados.BOOKS_NODE:
        return None
    return [(nodo, str(nombre).strip(), nodos[i - 1] if i else None) for i, (nodo, nombre) in enumerate(zip(nodos, nombres))]


def isbn_de_ficha(datos):
    texto = (datos.get('detalles') or {}).get('ISBN-13') or ''
    digitos = re.sub(r'\D', '', str(texto))
    return digitos if len(digitos) == 13 else None


class Sueltos:
    """Un ISBN por turno en la pestaña del lector (amazon_edge.Lector: siempre crear_pestana_fondo, minimizada)."""

    def __init__(self, lector, pausa=(1.5, 4.0)):
        self.lector = lector
        self.pausa = pausa
        self.ficha_js = FICHA_JS.read_text(encoding='utf-8')
        self.listado_js = amazon_listados.EXTRACTOR.read_text(encoding='utf-8')
        self.hechos = amazon_listados._leer(HECHOS, {})
        self.pendientes, self.previas, self.impresos = [], {}, []
        self.filas_b0 = {}  # filas de los primeros impresos de la cola: abrir uno no relee los 69 MB de IMPRESOS_B0

    def poner_cola(self, libros, hoy, registros=None):
        """Recalcula la cola con el catálogo publicado y las filas y el árbol locales; devuelve su largo (ISBN sin
        ruta más tapas B0… por abrir)."""
        filas, arbol = amazon_listados_aplicar.filas_locales(), amazon_listados_aplicar.arbol_local()
        self.pendientes = cola(libros, filas, arbol, self.hechos, hoy, registros)
        # La fila que ya hubiera de un ISBN de la cola (listado sin nodo en el árbol) se conserva al añadirle la ruta.
        self.previas = {isbn: filas[isbn] for isbn in self.pendientes if isbn in filas}
        impresos = self.quitar_abiertos(amazon_listados._leer(amazon_listados.IMPRESOS_B0, {}))
        self.impresos = cola_impresos(impresos, self.hechos, hoy)
        self.filas_b0 = {asin: impresos[asin] for asin in self.impresos[:FILAS_B0]}
        print(f'ISBN sueltos sin ruta de Amazon: {len(self.pendientes)} en cola; impresos B0 sin ISBN: '
              f'{len(self.impresos)}', flush=True)
        return len(self.pendientes) + len(self.impresos)

    def pendiente(self, hoy=None):
        return bool(self.pendientes or self.impresos)

    def quitar_abiertos(self, impresos):
        """IMPRESOS_B0 sin los ya abiertos (con ISBN o sin él) desde que el listado los vio; se quitan todos de una vez
        al rehacer la cola y no uno a uno, que reescribía el fichero entero en cada ficha."""
        fuera = [asin for asin, fila in impresos.items()
                 if (h := self.hechos.get(asin)) and h.get('estado') in ('isbn', 'sin_isbn')
                 and (h.get('visto') or '') >= ((fila or {}).get('visto') or '')]
        for asin in fuera:
            del impresos[asin]
        if fuera:
            amazon_listados._escribir(amazon_listados.IMPRESOS_B0, impresos)
        return impresos

    def impreso_cercano(self, hoy):
        """¿El primer impreso B0… de la cola sale desde hoy − CERCANOS_DIAS en adelante? Esos no esperan a que se acaben
        las fichas: son libros que faltan en el catálogo (24/12/2026: 1.756 sin abrir, la cola nunca llegaba)."""
        if not self.impresos:
            return False
        fecha = (self.filas_b0.get(self.impresos[0]) or {}).get('fecha') or ''
        return fecha >= (date.fromisoformat(hoy) - timedelta(days=CERCANOS_DIAS)).isoformat()

    def leer(self, url, extractor):
        """(estado HTTP, datos) de la página; OSError si la pestaña se pierde."""
        if getattr(self.lector, 'ws', True) is None:
            self.lector.abrir()  # Lector.abrir: crear_pestana_fondo, nunca una pestaña en primer plano
        try:
            self.lector.cargar(url)
            time.sleep(random.uniform(*self.pausa))
            estado = int(self.lector.evaluar(ESTADO_JS) or 0)
            return estado, json.loads(self.lector.evaluar(extractor) or '{}')
        except (OSError, ValueError):
            self.lector.cerrar()
            raise
        except Exception as exc:  # noqa: BLE001 - websocket cerrado a mitad: fallo de red de este turno
            self.lector.cerrar()
            raise OSError(f'Edge lector: {exc!r}') from exc

    def buscar(self, isbn):
        """Datos de la ficha del ISBN: dict, 'captcha' o None si Amazon no tiene ficha de ese ISBN."""
        if (corto := isbn10(isbn)):
            estado, datos = self.leer(f'https://www.amazon.es/dp/{corto}', self.ficha_js)
            if estado in FRENO or datos.get('captcha'):
                return 'captcha'
            if not datos.get('no_encontrada') and (isbn_de_ficha(datos) or isbn) == isbn:
                return datos
        estado, lista = self.leer(url_busqueda(isbn), self.listado_js)
        if estado in FRENO or lista.get('captcha'):
            return 'captcha'
        asin = next((t.get('asin') for t in lista.get('tarjetas') or [] if not t.get('patrocinado') and t.get('asin')), None)
        if not asin:
            return None
        estado, datos = self.leer(f'https://www.amazon.es/dp/{asin}', self.ficha_js)
        if estado in FRENO or datos.get('captcha'):
            return 'captcha'
        # De un resultado de búsqueda solo vale la ficha que dice ser de este ISBN.
        return datos if not datos.get('no_encontrada') and isbn_de_ficha(datos) == isbn else None

    def guardar(self, isbn, datos, hoy):
        """Fila con la miga más fina -> fondo.jsonl; migas -> ARBOL_ISBN. Devuelve 'ruta' o 'sin_migas'."""
        ruta = ruta_de_migas(datos)
        if not ruta or len(ruta) < 2:
            return 'sin_migas'
        arbol = amazon_listados._leer(amazon_listados.ARBOL_ISBN, {})
        for nodo, nombre, padre in ruta:
            arbol[nodo] = {'nombre': nombre, 'padre': padre}
        amazon_listados._escribir(amazon_listados.ARBOL_ISBN, arbol)
        previa = self.previas.pop(isbn, None) or {}
        hoja = ruta[-1][0]
        fila = dict(previa, nodos=sorted(set(previa.get('nodos') or []) | {hoja}))
        abierta = re.search(r'/dp/([A-Z0-9]{10})', str(datos.get('url') or ''))
        if (asin := abierta.group(1) if abierta else isbn10(isbn)):
            fila.setdefault('asin', asin)  # registro() pide asin y visto, como cualquier fila del listado
        fila.setdefault('visto', hoy)
        amazon_listados.FONDO.parent.mkdir(parents=True, exist_ok=True)
        with open(amazon_listados.FONDO, 'a', encoding='utf-8') as f:
            f.write(json.dumps([isbn, fila], ensure_ascii=False, sort_keys=True) + '\n')
        return 'ruta'

    def turno_impreso(self, hoy):
        """Abre la ficha de la primera tapa B0… de la cola y lee su ISBN-13: con él, la fila del listado va a fondo.jsonl
        como la de cualquier impreso (y la miga más fina, si la ficha la trae). 'captcha', 'isbn' o 'sin_isbn'."""
        asin = self.impresos[0]
        try:
            estado, datos = self.leer(f'https://www.amazon.es/dp/{asin}', self.ficha_js)
        except OSError:
            self.apuntar_impreso(asin, 'error', hoy)
            raise
        if estado in FRENO or datos.get('captcha'):
            print(f'Impreso B0 {asin}: captcha o 429', flush=True)
            return 'captcha'
        isbn = None if datos.get('no_encontrada') else isbn_de_ficha(datos)
        resultado = 'sin_isbn'
        if isbn13_valido(isbn):
            fila = dict(self.filas_b0.get(asin) or amazon_listados._leer(amazon_listados.IMPRESOS_B0, {}).get(asin) or {},
                        asin=asin)
            fila.setdefault('visto', hoy)
            if (ruta := ruta_de_migas(datos)) and len(ruta) >= 2:
                arbol = amazon_listados._leer(amazon_listados.ARBOL_ISBN, {})
                for nodo, nombre, padre in ruta:
                    arbol[nodo] = {'nombre': nombre, 'padre': padre}
                amazon_listados._escribir(amazon_listados.ARBOL_ISBN, arbol)
                fila['nodos'] = sorted(set(fila.get('nodos') or []) | {ruta[-1][0]})
            amazon_listados.FONDO.parent.mkdir(parents=True, exist_ok=True)
            with open(amazon_listados.FONDO, 'a', encoding='utf-8') as f:
                f.write(json.dumps([isbn, fila], ensure_ascii=False, sort_keys=True) + '\n')
            resultado = 'isbn'
        self.apuntar_impreso(asin, resultado, hoy)
        print(f'Impreso B0 {asin}: {resultado}{" " + isbn if resultado == "isbn" else ""} '
              f'(quedan {len(self.impresos)})', flush=True)
        return resultado

    def apuntar_impreso(self, asin, resultado, hoy):
        """Fuera de la cola y apuntado en HECHOS; de IMPRESOS_B0 lo saca `quitar_abiertos` al rehacer la cola (si el
        listado lo vuelve a ver, vuelve; HECHOS frena REPETIR_DIAS)."""
        if self.impresos and self.impresos[0] == asin:
            self.impresos.pop(0)
        self.hechos[asin] = {'visto': hoy, 'estado': resultado}
        amazon_listados._escribir(HECHOS, self.hechos)

    def turno(self, hoy):
        """Una tapa B0… por abrir primero (libros de la ventana, frescos); si no, el primer ISBN de la cola:
        'captcha' (se queda el primero), 'ruta', 'sin_migas', 'sin_ficha', 'isbn', 'sin_isbn' o None."""
        if self.impresos:
            return self.turno_impreso(hoy)
        if not self.pendientes:
            return None
        isbn = self.pendientes[0]
        try:
            datos = self.buscar(isbn)
        except OSError:
            self.apuntar(isbn, 'error', hoy)  # pestaña perdida: el bucle lo cuenta; el ISBN vuelve a los REPETIR_DIAS
            raise
        if datos == 'captcha':
            print(f'ISBN suelto {isbn}: captcha o 429', flush=True)
            return 'captcha'
        resultado = 'sin_ficha' if datos is None else self.guardar(isbn, datos, hoy)
        self.apuntar(isbn, resultado, hoy)
        print(f'ISBN suelto {isbn}: {resultado} (quedan {len(self.pendientes)})', flush=True)
        return resultado

    def apuntar(self, isbn, resultado, hoy):
        if self.pendientes and self.pendientes[0] == isbn:
            self.pendientes.pop(0)
        self.hechos[isbn] = {'visto': hoy, 'estado': resultado}
        amazon_listados._escribir(HECHOS, self.hechos)


def main(argv=None):
    """Cuenta la cola con el catálogo de origin/main y lo local de este equipo (no abre Amazon)."""
    import argparse
    import subprocess
    import reading_catalogue_store as catalogue_store
    argparse.ArgumentParser(description=main.__doc__).parse_args(argv)
    root = amazon_listados.ROOT
    data = catalogue_store.from_git(root, 'origin/main')
    try:
        publicado = json.loads(subprocess.run(['git', 'show', 'origin/main:data/reading-amazon-audit.json'], cwd=root,
                                              capture_output=True, text=True, encoding='utf-8', check=True).stdout)
        registros = publicado.get('libros') or {}
    except (subprocess.CalledProcessError, ValueError):
        registros = {}
    registros.update(amazon_listados._leer(root / '.local/reading-amazon-audit/audit.json', {}))
    hoy = date.today().isoformat()
    filas, arbol = amazon_listados_aplicar.filas_locales(), amazon_listados_aplicar.arbol_local()
    n = len(cola(data['libros'], filas, arbol, amazon_listados._leer(HECHOS, {}), hoy, registros))
    print(json.dumps({'cola': n, 'filas_locales': len(filas), 'nodos_arbol': len(arbol)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
