"""Catálogo en el móvil, filas 002, 004 y 005 (jefe 24/12, por delegación de David).

Contratos:
- 004: la fila de grupos termina en un chip «Ver todas» que abre la hoja con todos los géneros de los datos (hubs),
  como enlaces <a href> rastreables sin JS; sin géneros no hay chip ni hoja. El CSS ya no la hace deslizar en
  horizontal y el JS esconde lo que no cabe en 2 líneas.
- 005: el estado vacío del catálogo no enlaza al cuaderno y su acción es quitar los filtros.
- 002: en móvil, Telegram y Discord van en la línea del h1 (que sigue siendo texto) y «Resumen de la semana» debajo.
Sin libros fijos: rutas y géneros sintéticos.
"""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_catalogue_movil_decidido', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

ROUTES = {
    'nombres': {'tipo': {'fantasia': 'Fantasía', 'vegana': 'Vegana'}, 'gen': {}, 'sub': {}},
    'grandes': [['novela', 'Novela'], ['cocina', 'Cocina']],
    'rutas': ['fantasia|||novela', 'vegana|||cocina'],
    'libros': {'l1': [0], 'l2': [1]},
}
HUBS = [({'tipo': 'genero', 'id': 'terror', 'slug': 'terror', 'nombre': 'Terror'}, 7), ({'tipo': 'genero', 'id': 'cocina', 'slug': 'cocina', 'nombre': 'Cocina'}, 3),
        ({'tipo': 'genero', 'id': 'vacio', 'slug': 'vacio', 'nombre': 'Vacío'}, 0)]
SOURCE = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
JS = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
CSS = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')


class EstadoVacio(unittest.TestCase):
    def test_sin_cuaderno_y_con_quitar_filtros(self):
        self.assertNotIn('href="/cuaderno/#lecturas">Explorar las guías de lectura', SOURCE)
        self.assertIn('data-catalogue-clear-all>Quitar filtros</button>', SOURCE)
        self.assertIn("root.querySelector('[data-catalogue-clear-all]')?.addEventListener('click', clearAll)", JS)


class CabeceraMovil(unittest.TestCase):
    def test_iconos_en_la_linea_del_titulo(self):
        bloque = CSS[CSS.index('(fila 002'):]
        self.assertIn('.catalogue-heading .catalogue-channel{grid-row:1;}', bloque)
        self.assertIn('.catalogue-heading .catalogue-views__week{grid-row:2;grid-column:1/-1;', bloque)
        plantilla = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        self.assertIn('<header class="catalogue-heading"><h1>Catálogo</h1>{{catalogue_shortcuts}}</header>', plantilla)


if __name__ == '__main__':
    unittest.main()
