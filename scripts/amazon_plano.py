"""Ficha de amazon.es sin navegador, con el mismo contrato que scripts/amazon_edge.py.

`fetch(url)` devuelve el HTML de la ficha con el bloque `edge-extract` incrustado, así que `audit_book` y los demás
lectores lo usan sin saber de dónde viene. El bloque lo saca el MISMO extractor (amazon_edge_extraer.js) sobre un DOM de
cheerio (amazon_plano_dom.mjs, un node que se reutiliza).

25/12/2026: el HTML de una petición normal ya trae formatos con su ASIN, detalles, migas, más vendidos, firma y precio
de la ficha. Lo que solo pinta el navegador es el precio de cada formato del selector y parte de los carruseles.
"""
import atexit
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reading_amazon_market import fetch_amazon_page  # noqa: E402

DOM = Path(__file__).with_name('amazon_plano_dom.mjs')
RAIZ = DOM.parents[1]
OCULTA = getattr(subprocess, 'CREATE_NO_WINDOW', 0)  # sin ventana de consola en Windows

PLAZO = 60  # s por ficha: una página retorcida puede colgar el lector de HTML (avisos de parse5 y domutils)


def carpeta_modulos():
    """El package.json con node_modules al lado: el de este árbol, uno por encima o el del checkout principal del repo."""
    candidatas = [RAIZ, *RAIZ.parents]
    try:
        comun = subprocess.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], cwd=RAIZ, timeout=30,
                               capture_output=True, text=True, encoding='utf-8', creationflags=OCULTA).stdout.strip()
        candidatas += [Path(comun).parent] if comun else []
    except (OSError, subprocess.SubprocessError):
        pass
    return next((c / 'package.json' for c in candidatas if (c / 'node_modules/cheerio').is_dir()), None)


class Extractor:
    """El node que pasa el extractor: se abre con la primera ficha y se reabre si se cae."""

    def __init__(self):
        self.proceso = None
        self.turno = threading.Lock()
        fd, nombre = tempfile.mkstemp(prefix='amazon-plano-', suffix='.html')
        os.close(fd)
        self.fichero = Path(nombre)

    def cerrar(self):
        proceso, self.proceso = self.proceso, None
        if proceso is not None and proceso.poll() is None:
            proceso.stdin.close()
            try:
                proceso.wait(5)
            except subprocess.TimeoutExpired:
                proceso.kill()

    def borrar(self):
        self.cerrar()
        self.fichero.unlink(missing_ok=True)

    def extraer(self, html, url):
        with self.turno:
            if self.proceso is None or self.proceso.poll() is not None:
                modulos = carpeta_modulos()
                if modulos is None:
                    raise OSError('Extractor de fichas: falta cheerio (npm ci en el checkout principal)')
                self.proceso = subprocess.Popen(['node', str(DOM), str(modulos)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                encoding='utf-8', creationflags=OCULTA)
            self.fichero.write_text(html, encoding='utf-8')
            vencido = threading.Event()
            proceso = self.proceso
            alarma = threading.Timer(PLAZO, lambda: (vencido.set(), proceso.kill()))
            alarma.daemon = True
            alarma.start()
            try:
                self.proceso.stdin.write(json.dumps({'url': url, 'fichero': str(self.fichero)}) + '\n')
                self.proceso.stdin.flush()
                linea = self.proceso.stdout.readline()
            except OSError as exc:
                self.cerrar()
                raise OSError(f'Extractor de fichas: {exc!r}') from exc
            finally:
                alarma.cancel()
            if not linea:
                self.cerrar()
                if vencido.is_set():
                    raise OSError(f'Extractor de fichas: sin respuesta en {PLAZO} s con {url}')
                raise OSError('Extractor de fichas: node terminó sin responder')
        datos = json.loads(linea)
        if datos.get('error'):
            raise ValueError(f'Extractor de fichas: {datos["error"]}')
        return datos


_EXTRACTOR = None


def extractor():
    global _EXTRACTOR
    if _EXTRACTOR is None:
        _EXTRACTOR = Extractor()
        atexit.register(_EXTRACTOR.borrar)
    return _EXTRACTOR


PORTADA = re.compile(r'<img\b[^>]*\bid="(?:landingImage|ebooksImgBlkFront|imgBlkFront|main-image)"[^>]*>')
GRANDE = re.compile(r'(?:data-old-hires="|data-a-dynamic-image="\{&quot;)(https://m\.media-amazon\.com/images/I/[^"&]+)')


def portada_grande(html):
    """El `src` de la portada llega con la miniatura (otra imagen, de ~300 px); el navegador lo cambia al pintar por la
    grande que trae la misma etiqueta. Aquí igual: si no, 10 de 14 portadas salían pequeñas."""
    def cambiar(m):
        grande = GRANDE.search(m.group(0))
        return re.sub(r'\bsrc="[^"]*"', lambda _: f'src="{grande.group(1)}"', m.group(0), count=1) if grande else m.group(0)
    return PORTADA.sub(cambiar, html)


def con_bloque(html, url):
    """El HTML con el bloque `edge-extract`, como lo devuelve amazon_edge.Lector.fetch."""
    html = portada_grande(html)
    datos = extractor().extraer(html, url)
    if datos.get('no_encontrada'):
        raise HTTPError(url, 404, 'Ficha no encontrada', None, None)
    bloque = json.dumps(datos, ensure_ascii=False).replace('</', '<\\/')
    return f'{html}\n<script type="application/json" id="edge-extract">{bloque}</script>'


def fetch(url, pedir=fetch_amazon_page):
    return con_bloque(pedir(url), url)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    from reading_amazon_market import edge_extract
    for u in sys.argv[1:]:
        print(json.dumps(edge_extract(fetch(u)), ensure_ascii=False, indent=1))
