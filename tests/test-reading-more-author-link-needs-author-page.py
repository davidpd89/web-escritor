#!/usr/bin/env python3
"""«Más del autor» solo se enlaza si el autor tiene ficha: el índice de Autores solo lista autores con registro.

Clase: enlace interno cuyo destino filtrado no puede devolver resultados (16/12, samuel83: 22 de 40 fichas
de una sola obra llevaban a «0 autores»)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('brc', ROOT / 'scripts' / 'build-reading-catalogue.py')
brc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(brc)


class MoreAuthorLink(unittest.TestCase):
    def setUp(self):
        self.data = {'libros': [{'estado': 'publicado', 'autores': ['Con Ficha']},
                                {'estado': 'publicado', 'autores': ['Sin Ficha']}]}
        self.real = brc.author_records
        brc.author_records = lambda root=brc.ROOT: [{'nombre': 'Con Ficha', 'slug': 'con-ficha'}]
        brc.AUTHOR_BY_NAME.clear()

    def tearDown(self):
        brc.author_records = self.real
        brc.AUTHOR_BY_NAME.clear()

    def test_autor_con_ficha_enlaza(self):
        self.assertIn('Más del autor', brc.more_author_link(self.data, self.data['libros'][0]))

    def test_autor_sin_ficha_no_enlaza(self):
        self.assertEqual('', brc.more_author_link(self.data, self.data['libros'][1]))

    def test_autor_fino_no_enlaza(self):
        """Un autor fino (un libro, sin biografía ni texto propio) tiene ficha pero sale fuera del índice de Autores
        (author_is_thin): «Más del autor» llevaba a «0 autores» (26/12, ficha de «Los extraños hábitos de Tsumiki
        Ogami 05» → /recomendaciones/autores/#q=Miyu%20Morishita)."""
        brc.author_records = lambda root=brc.ROOT: [{'nombre': 'Con Ficha', 'slug': 'con-ficha', 'tipo': 'bibliografico'}]
        brc.AUTHOR_BY_NAME.clear()
        self.assertEqual('', brc.more_author_link(self.data, self.data['libros'][0]))

    def test_autor_bibliografico_con_biografia_enlaza(self):
        brc.author_records = lambda root=brc.ROOT: [{'nombre': 'Con Ficha', 'slug': 'con-ficha', 'tipo': 'bibliografico',
                                                     'biografia_breve': 'Escribe novelas.'}]
        brc.AUTHOR_BY_NAME.clear()
        self.assertIn('Más del autor', brc.more_author_link(self.data, self.data['libros'][0]))


if __name__ == '__main__':
    unittest.main()
