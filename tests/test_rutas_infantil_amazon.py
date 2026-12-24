"""Libros para niños que Amazon pone solo en categorías de adultos (24/12, decisión delegada por David): si nuestros datos
dicen que son infantiles o juveniles (grupo antiguo), reciben además la ruta de Infantil y juvenil y conservan la de
Amazon (Triceratops sigue en Mascotas y sale también en Infantil). Por regla (`amazon_rutas_catalogo.aplicar_infantil`),
nunca por lista de ISBN. Libros sintéticos: infantil solo en adultos, infantil ya en infantil y adulto."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_rutas_catalogo as m  # noqa: E402

MASCOTAS = 'hogar-y-manualidades|mascotas||ocio-y-viajes'
CUENTOS = 'infantil|cuentos||infantil-y-juvenil'
THRILLER = 'thriller-y-policiaca|||novela'


def datos():
    rutas = [MASCOTAS, CUENTOS, THRILLER]
    return {'fuente': {'libros': 4}, 'rutas': rutas, 'heredadas': [],
            'nombres': {'tipo': {'hogar-y-manualidades': 'Hogar', 'infantil': 'Infantil', 'thriller-y-policiaca': 'Thriller'},
                        'gen': {'mascotas': 'Mascotas', 'cuentos': 'Cuentos'}, 'sub': {}},
            # triceratops: infantil solo en Mascotas; cuento: infantil ya en Infantil; novela: adulto; juvenil: sin ruta
            'libros': {'triceratops': [0], 'cuento': [1, 0], 'novela': [2], 'novela-mascotas': [0]}}


def rutas_de(d, bid):
    return sorted(d['rutas'][i] for i in d['libros'].get(bid, []))


class AplicarInfantil(unittest.TestCase):
    def setUp(self):
        self.antes = datos()
        publico = {bid: p for bid, (grupo, edad) in {
            'triceratops': ('infantil', ''), 'cuento': ('infantil', 'De 3 a 5 años'), 'novela': ('novela', 'A partir de 16 años'),
            'novela-mascotas': ('ocio', 'A partir de 7 años'), 'juvenil': ('juvenil', '')}.items()
                   if (p := m.publico_infantil(grupo, edad))}
        self.despues = m.aplicar_infantil(self.antes, publico)

    def test_infantil_solo_en_adultos_gana_la_ruta_y_conserva_la_suya(self):
        self.assertEqual(rutas_de(self.despues, 'triceratops'), sorted([MASCOTAS, m.RUTA_INFANTIL['infantil']]))
        self.assertEqual(rutas_de(self.despues, 'juvenil'), [m.RUTA_INFANTIL['juvenil']])
        self.assertEqual(self.despues['nombres']['tipo'].get('juvenil'), 'Juvenil')
        self.assertEqual(self.despues['fuente']['infantiles'], 2)
        self.assertNotIn('triceratops', self.despues['heredadas'])  # sigue siendo ruta de Amazon, no heredada

    def test_infantil_ya_en_infantil_no_cambia(self):
        self.assertEqual(rutas_de(self.despues, 'cuento'), rutas_de(self.antes, 'cuento'))

    def test_adulto_no_cambia(self):
        for bid in ('novela', 'novela-mascotas'):  # la edad o la colección solas no bastan
            self.assertEqual(rutas_de(self.despues, bid), rutas_de(self.antes, bid))

    def test_no_toca_los_datos_de_entrada(self):
        self.assertEqual(self.antes, datos())

    def test_edad_de_adultos_descarta_el_grupo(self):
        self.assertIsNone(m.publico_infantil('infantil', 'Adultos'))
        self.assertIsNone(m.publico_infantil('juvenil', 'A partir de 18 años'))
        self.assertEqual(m.publico_infantil('juvenil', 'A partir de 12 años'), 'juvenil')
        self.assertIsNone(m.publico_infantil('comic', ''))

    def test_sin_publico_devuelve_lo_mismo(self):
        self.assertIs(m.aplicar_infantil(self.antes, {}), self.antes)


if __name__ == '__main__':
    unittest.main()
