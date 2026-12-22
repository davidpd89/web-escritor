"""El <title> y la meta propia de la ficha usan el título limpio, sin la colección o campaña de Amazon (08/12).

`book_title` devolvía «Con tal de verte volar (Best Seller | Ficción) · Miguel Gane» porque cabía en 75 caracteres,
aunque el H1 ya mostraba display_title. Si dos ediciones del mismo autor quedan con el mismo título limpio, se
conserva el comportamiento anterior (título completo y, si hace falta, el ISBN), que garantiza títulos únicos.
"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('rcb', ROOT / 'scripts/build-reading-catalogue.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def libro(i, titulo, autores=('Miguel Gane',)):
    return {'id': i, 'titulo': titulo, 'autores': list(autores), 'estado': 'publicado'}


class TituloLimpio(unittest.TestCase):
    def test_quita_la_coleccion_del_title(self):
        b = libro('a', 'Con tal de verte volar (Best Seller | Ficción)')
        t = build.book_title(b, [b])
        self.assertTrue(t.startswith('Con tal de verte volar · Miguel Gane'), t)

    def test_conserva_el_numero_de_serie(self):
        b = libro('a', 'Deseo (Pecados placenteros 2)', ('Eva Muñoz',))
        self.assertIn('(Pecados placenteros 2)', build.book_title(b, [b]))

    def test_dos_ediciones_iguales_al_limpiar_no_chocan(self):
        a = libro('a', 'Rayuela (Austral)', ('Julio Cortázar',))
        b = libro('b', 'Rayuela (Booket)', ('Julio Cortázar',))
        ta, tb = build.book_title(a, [a, b]), build.book_title(b, [a, b])
        self.assertNotEqual(ta, tb)
        self.assertIn('(Austral)', ta)

    def test_tomos_con_numero_repetido_no_chocan_al_cortar_el_subtitulo(self):
        # 22/12 (#2670): «Saga: El largo viaje del héroe y la sombra nº 08: 8 (Manga)» y su «nº 09: 9» se mostraban sin el
        # tomo repetido y el corte por subtítulo daba a los dos «Saga · …».
        autores = ('Autora Uno', 'Autor Dos')
        a = libro('a', 'Saga: El largo viaje del héroe y la sombra del volcán nº 08: 8 (Manga)', autores)
        b = libro('b', 'Saga: El largo viaje del héroe y la sombra del volcán nº 09: 9 (Manga)', autores)
        self.assertNotEqual(build.book_title(a, [a, b]), build.book_title(b, [a, b]))

    def test_sin_coleccion_no_cambia(self):
        b = libro('a', 'Rayuela', ('Julio Cortázar',))
        self.assertTrue(build.book_title(b, [b]).startswith('Rayuela · Julio Cortázar'))


if __name__ == '__main__':
    unittest.main()
