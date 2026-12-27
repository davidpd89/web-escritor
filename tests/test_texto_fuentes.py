#!/usr/bin/env python3
"""Fuentes que no lo son y frases de lo que no se encontró, con casos reales de las fichas publicadas el 27/12/2026."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from texto_fuentes import fuente_util, fuentes_utiles, sin_ausencias  # noqa: E402


class Fuentes(unittest.TestCase):
    def test_ni_esta_web_ni_portadas_ni_otra_persona(self):
        for url in ('https://davidportodiaz.com/autores/giles-andreae/', 'https://www.bne.es/', 'https://www.goodreads.com', 'https://www.fishpond.co.nz/', 'https://en.todocoleccion.net/',
                    'https://www.todostuslibros.com/creador/nick-ackland'):
            self.assertFalse(fuente_util(url, 'Giles Andreae'), url)

    def test_valen_su_pagina_su_web_y_las_paginas_concretas(self):
        for url in ('https://www.todostuslibros.com/creador/giles-andreae', 'https://gilesandreae.com/',
                    'https://www.goodreads.com/author/show/35722.Giles_Andreae', 'https://es.wikipedia.org/wiki/Giles_Andreae'):
            self.assertTrue(fuente_util(url, 'Giles Andreae'), url)
        self.assertTrue(fuente_util('https://www.todostuslibros.com/creador/emily-bronte', 'Emily Brontë'))

    def test_conserva_el_orden(self):
        buena = {'titulo': 'Web', 'url': 'https://gilesandreae.com/'}
        self.assertEqual(fuentes_utiles([{'titulo': 'BNE', 'url': 'https://www.bne.es/'}, buena], 'Giles Andreae'), [buena])


class Ausencias(unittest.TestCase):
    def test_quita_la_frase_y_la_coletilla(self):
        self.assertEqual(sin_ausencias('Escribe novela. No constan premios literarios ni adaptaciones. Vive en León.'),
                         'Escribe novela. Vive en León.')
        self.assertEqual(sin_ausencias('Publica ensayo, sin que consten adaptaciones audiovisuales de sus libros.'), 'Publica ensayo.')

    def test_conserva_la_frase_que_trae_un_dato(self):
        for texto in ('No consta que recibiera premios en vida; como reconocimiento póstumo, el gobernador lo homenajeó.',
                      'Aunque no consta una fecha exacta, en 1981 Editorial Destino anunció el Premio Apel·les Mestres.',
                      'Fue hijo de Mark R. Conway. No consta su título, pero dio clase en Harvard.'):
            self.assertEqual(sin_ausencias(texto), texto)

    def test_nunca_deja_vacio_ni_junta_parrafos(self):
        solo = 'No constan premios literarios.'
        self.assertEqual(sin_ausencias(solo), solo)
        self.assertEqual(sin_ausencias('Uno.\n\nNo constan premios.\n\nDos.'), 'Uno.\n\nDos.')


if __name__ == '__main__':
    unittest.main()
