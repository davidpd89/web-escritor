"""La publicación de la auditoría de Amazon prepara su árbol de main fuera de las carpetas enlazadas (24/12).

Desde el 22/12 el lanzador de la tarea web-escritor-amazon enlaza (mklink /J) .local/reading-amazon-audit y
.local/amazon-autores a %LOCALAPPDATA%. El árbol limpio de publicación vivía en .local/reading-amazon-audit/main, su
ruta real quedaba fuera del repo y reading_catalogue_store lo rechazaba: «Catálogo fuera del repo y de las carpetas
temporales». Del 22/12 al 24/12 no salió ninguna PR de auditoría y data/ de main se quedó sin traductores, papeles,
relacionados, más vendidos ni peso.
"""
import importlib.util
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import reading_catalogue_store  # noqa: E402


def auditoria():
    spec = importlib.util.spec_from_file_location('reading_amazon_audit_arbol', SCRIPTS / 'reading-amazon-audit.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def carpetas_enlazadas():
    """Carpetas de .local que amazon-edge.cmd sustituye por un junction a %LOCALAPPDATA%."""
    texto = (SCRIPTS / 'install-amazon-edge-task.ps1').read_text(encoding='utf-8')
    nombres = set()
    for lista in re.findall(r'for %%D in \(([^)]*)\)', texto):
        nombres.update(lista.split())
    nombres.update(re.findall(r'mklink /J "%WT%\\\.local\\([\w-]+)"', texto))
    return nombres


class ArbolDePublicacion(unittest.TestCase):
    def test_lanzador_enlaza_la_carpeta_del_registro(self):
        self.assertIn('reading-amazon-audit', carpetas_enlazadas())

    def test_arbol_fuera_de_las_carpetas_enlazadas(self):
        mod = auditoria()
        rel = mod.TREE.relative_to(ROOT / '.local')
        self.assertNotIn(rel.parts[0], carpetas_enlazadas(), 'el árbol quedaría fuera del repo tras el junction')
        self.assertFalse(mod.TREE.is_relative_to(mod.LOCAL))

    def test_publish_usa_el_arbol(self):
        texto = (SCRIPTS / 'reading-amazon-audit.py').read_text(encoding='utf-8')
        self.assertIn('clean_main_tree(ROOT, TREE)', texto)
        self.assertNotIn("LOCAL / 'main'", texto)

    def test_el_almacen_acepta_el_catalogo_del_arbol(self):
        destino = os.path.realpath(auditoria().TREE / 'data' / 'reading-catalogue.json')
        raices = reading_catalogue_store.allowed_roots()
        self.assertTrue(any(destino.startswith(r.rstrip(os.sep) + os.sep) for r in raices), (destino, raices))


if __name__ == '__main__':
    unittest.main()
