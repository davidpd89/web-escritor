"""El lector no lee códigos de idioma: «el idioma es es» → «el idioma es castellano» (25/12/2026)."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('build_reading_catalogue_idioma', ROOT / 'scripts/build-reading-catalogue.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class IdiomaEnCodigo(unittest.TestCase):
    def test_se_escribe_castellano(self):
        for texto, limpio in (
                ('La fecha es 2026-10-20 y el idioma es es.', 'La fecha es 20 de octubre de 2026 y el idioma es castellano.'),
                ('pero el idioma de esta edición es es.', 'pero el idioma de esta edición es castellano.'),
                ('Aporta 192 páginas en idioma es bajo el ISBN', 'Aporta 192 páginas en idioma castellano bajo el ISBN'),
                ('Academica Espanola, idioma es, con 56 páginas.', 'Academica Espanola, idioma castellano, con 56 páginas.')):
            self.assertEqual(build.human_dates(texto), limpio)

    def test_lo_demas_no_cambia(self):
        for texto in ('el idioma es castellano.', 'su idioma es el español', 'el idioma es una barrera, y es de Lima.'):
            self.assertEqual(build.human_dates(texto), texto)


if __name__ == '__main__':
    unittest.main()
