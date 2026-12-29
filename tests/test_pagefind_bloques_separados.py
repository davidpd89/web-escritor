"""El texto de dos bloques seguidos no se pega en el buscador: «PróximamentePor la libre» no se podía buscar."""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('build_pagefind_index', Path(__file__).resolve().parents[1] / 'scripts/build-pagefind-index.py')
modulo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modulo)


class BloquesSeparadosTest(unittest.TestCase):
    def test_un_espacio_tras_cada_bloque(self):
        self.assertEqual(modulo.separate_blocks('<p>Uno</p><p>Dos</p>'), '<p>Uno</p> <p>Dos</p>')
        self.assertEqual(modulo.separate_blocks('<span class="x-badge">Próximamente</span>Por la libre'),
                         '<span class="x-badge">Próximamente</span> Por la libre')

    def test_no_parte_palabras_ni_toca_scripts(self):
        for texto in ('<p>De <b>gra</b>cia</p>', '<script>var a="<p>x</p><p>y</p>";</script>', '<style>a{}</style>'):
            self.assertEqual(modulo.separate_blocks(texto), texto)


if __name__ == '__main__':
    unittest.main()
