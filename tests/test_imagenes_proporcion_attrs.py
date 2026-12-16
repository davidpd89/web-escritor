"""Una <img> con width/height reserva el hueco con esa proporción: si no es la del fichero, el hueco cambia al cargar.

Ronda 92 (portadas e imágenes): /libros/ declaraba la antología «La memoria de las tierras del norte» como 420×640
(0,66) y el fichero es 447×558 (0,80): el navegador reservaba un hueco 22 % más alto que la imagen y el texto
saltaba al cargar. Clase: cualquier <img src="/assets/…"> con width y height distintos de los del fichero.
"""
import re
import sys
import unittest
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: el fuente versionado, sin git a pelo)
GENERADOS = ('recomendaciones/', 'pagefind/', 'lab/', 'research/')
IMG = re.compile(r'<img\b[^>]*>')
SRC = re.compile(r'\bsrc="(/assets/[^"?#]+)"')
ANCHO = re.compile(r'\bwidth="(\d+)"')
ALTO = re.compile(r'\bheight="(\d+)"')
TOLERANCIA = 0.03


def paginas_estaticas() -> list[str]:
    return [f for f in arbol_publicado.versionados(ROOT, '*.html') if not f.startswith(GENERADOS)]


def desajustes(texto: str, abrir) -> list[tuple[str, int, int, int, int]]:
    """Etiquetas <img> cuyo width/height no tienen la proporción del fichero que cargan."""
    malas = []
    for etiqueta in IMG.findall(texto):
        src, ancho, alto = SRC.search(etiqueta), ANCHO.search(etiqueta), ALTO.search(etiqueta)
        if not (src and ancho and alto):
            continue
        real = abrir(src.group(1))
        if real is None:
            continue
        w, h = int(ancho.group(1)), int(alto.group(1))
        if abs(w / h - real[0] / real[1]) / (real[0] / real[1]) > TOLERANCIA:
            malas.append((src.group(1), w, h, real[0], real[1]))
    return malas


def tamano_en_disco(ruta: str):
    fichero = ROOT / ruta.lstrip('/')
    if not fichero.is_file() or fichero.suffix == '.svg':
        return None
    try:
        with Image.open(fichero) as im:
            return im.size
    except OSError:
        return None


@unittest.skipIf(Image is None, 'Pillow no disponible')
class ProporcionAtributosImagenTest(unittest.TestCase):
    def test_detecta_proporcion_distinta(self):
        etiqueta = '<img src="/assets/x.webp" width="420" height="640" alt="x">'
        self.assertEqual(desajustes(etiqueta, lambda _r: (447, 558)), [('/assets/x.webp', 420, 640, 447, 558)])
        self.assertEqual(desajustes(etiqueta, lambda _r: (420, 640)), [])

    def test_las_paginas_estaticas_reservan_la_proporcion_real(self):
        malas = {}
        for pagina in paginas_estaticas():
            texto = (ROOT / pagina).read_text(encoding='utf-8', errors='replace')
            encontradas = desajustes(texto, tamano_en_disco)
            if encontradas:
                malas[pagina] = encontradas
        self.assertEqual(malas, {}, 'width/height no coinciden con la proporción del fichero (salto de diseño al cargar)')


if __name__ == '__main__':
    unittest.main()
