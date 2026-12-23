"""Un sello, una grafía: el nombre visible del sello no cambia de un libro a otro (QA 23/12/2026).

Causa (68 sellos con varias grafías en las fichas publicadas de main el 23/12): la tienda escribe el mismo sello de
varias formas y la tarjeta y la ficha enseñaban la que trajo cada libro: «Editorial Academica Espanola» (43) junto a
«Editorial Académica Española» (19), «Almuzarauniversidad» (12) junto a «Almuzara Universidad», «Lulu Press, Inc.»
(87) junto a «Lulu Press» (213). La clase es «misma palabra, otra escritura» (tildes, mayúsculas, espacios,
puntuación, forma jurídica final); palabras distintas pueden ser sellos distintos y se respetan. El detector es uno
(reparar_en_origen.grafias_de_editorial) y lo comparten la regla de lote editorial_grafia_unica y este control.
"""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402


def _libros(*pares, estado='publicado'):
    """[(editorial, veces)] → fichas sintéticas con ese sello."""
    salida = []
    for nombre, veces in pares:
        for _ in range(veces):
            salida.append({'id': f'isbn-{len(salida):013d}', 'estado': estado, 'titulo': 'T', 'autores': ['A'],
                           'editorial': nombre})
    return salida


class GrafiaUnica(unittest.TestCase):
    def queda(self, *pares):
        libros = _libros(*pares)
        origen.repara_grafia_de_editorial(libros)
        nombres = {b['editorial'] for b in libros}
        self.assertEqual(len(nombres), 1, nombres)
        return nombres.pop()

    def test_gana_la_grafia_con_tildes_aunque_sea_minoria(self):
        self.assertEqual(self.queda(('Editorial Academica Espanola', 43), ('Editorial Académica Española', 19)),
                         'Editorial Académica Española')

    def test_gana_la_grafia_con_las_palabras_separadas(self):
        self.assertEqual(self.queda(('Almuzarauniversidad', 12), ('Almuzara Universidad', 1)), 'Almuzara Universidad')

    def test_una_letra_suelta_no_cuenta_como_palabra(self):
        self.assertEqual(self.queda(('Teresa Isabel Molinas', 3), ('Teresa I Sabel Molinas', 2)), 'Teresa Isabel Molinas')

    def test_gana_la_grafia_sin_forma_juridica(self):
        self.assertEqual(self.queda(('Lulu Press', 213), ('Lulu Press, Inc.', 87)), 'Lulu Press')
        self.assertEqual(self.queda(('Teacher Created Materials, Inc', 34), ('Teacher Created Materials', 21)),
                         'Teacher Created Materials')
        self.assertEqual(self.queda(('Ediciones Universidad de Navarra, S.a.', 51), ('Ediciones Universidad de Navarra,s.a', 4)),
                         'Ediciones Universidad de Navarra, S.a.')

    def test_mayusculas_y_puntuacion_las_decide_la_mayoria(self):
        self.assertEqual(self.queda(('PRH Grupo Editorial', 24), ('Prh Grupo Editorial', 2)), 'PRH Grupo Editorial')
        self.assertEqual(self.queda(('Olifante, Ediciones de Poesia', 2), ('Olifante Ediciones de Poesía', 4),
                                    ('Olifante. Ediciones de Poesia', 8)), 'Olifante Ediciones de Poesía')

    def test_palabras_distintas_son_sellos_distintos(self):
        for pares in ((('Arco Libros', 5), ('Editorial Arco', 1)), (('Independiente', 1), ('Editorial Independiente', 2)),
                      (('Megastar', 1), ('Megastar Editorial', 9)), (('Magazzini Salani (dep)', 1), ('Magazzini Salani', 21))):
            libros = _libros(*pares)
            antes = copy.deepcopy(libros)
            self.assertEqual(origen.grafias_de_editorial(libros), {}, pares)
            self.assertEqual(origen.repara_grafia_de_editorial(libros), 0)
            self.assertEqual(libros, antes)

    def test_el_borrador_toma_la_grafia_elegida_y_no_vota(self):
        libros = _libros(('Editorial Académica Española', 1), ('Editorial Academica Espanola', 2))
        libros += _libros(('EDITORIAL ACADEMICA ESPANOLA', 50), estado='borrador')
        reparados = origen.repara_grafia_de_editorial(libros)
        nombres = set(map(lambda libro: libro['editorial'], libros))
        self.assertEqual(reparados, 52)
        self.assertEqual(nombres, {'Editorial Académica Española'})

    def test_entra_en_reparar_y_es_idempotente(self):
        libros = _libros(('Lulu Press, Inc.', 2), ('Lulu Press', 3))
        self.assertEqual(origen.reparar(libros).get('editorial_grafia_unica'), 2)
        antes = copy.deepcopy(libros)
        self.assertIsNone(origen.reparar(libros).get('editorial_grafia_unica'))
        self.assertEqual(libros, antes)

    def test_sin_editorial_no_falla(self):
        libros = [{'id': 'isbn-1', 'estado': 'publicado'}, {'id': 'isbn-2', 'estado': 'publicado', 'editorial': ''},
                  {'id': 'isbn-3', 'estado': 'publicado', 'editorial': None}, {'id': 'isbn-4', 'estado': 'publicado', 'editorial': ', S.L.'}]
        self.assertEqual(origen.repara_grafia_de_editorial(libros), 0)

    def test_tras_reparar_ningun_sello_publicado_conserva_dos_grafias(self):
        """Control de la CLASE sobre el catálogo real tras el repaso de entrada de cada carga."""
        libros = [dict(b) for b in store.load(ROOT / 'data/reading-catalogue.json')['libros']]
        origen.repara_grafia_de_editorial(libros)
        restos = origen.grafias_de_editorial(libros)
        self.assertEqual(sorted(restos.items())[:5], [], f'{len(restos)} grafías de sello siguen tras el reparador')


if __name__ == '__main__':
    unittest.main()
