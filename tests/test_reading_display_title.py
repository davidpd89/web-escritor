"""display_title: quita al mostrar las etiquetas de colección/campaña de Amazon y conserva series numeradas (03/12)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from reading_titles import display_title  # noqa: E402


class DisplayTitleTest(unittest.TestCase):
    def test_quita_coleccion_sello_y_campana(self):
        casos = {
            'La paciente silenciosa (Best Seller | Ficción)': 'La paciente silenciosa',
            'One Piece 1 (Shônen)': 'One Piece 1',
            'Hábitos atómicos (Campaña | Ahora por menos)': 'Hábitos atómicos',
            'El nombre del viento (Crónica del asesino de reyes 1) (Best Seller | Ficción)':
                'El nombre del viento (Crónica del asesino de reyes 1)',
            'Sapiens: De animales a dioses (Divulgación)': 'Sapiens: De animales a dioses',
            'Edición 2025 (Campaña | 2x1)': 'Edición 2025',
        }
        for original, esperado in casos.items():
            with self.subTest(original=original):
                self.assertEqual(display_title(original), esperado)

    def test_conserva_lo_que_es_titulo(self):
        for titulo in ('Pecados placenteros (Pecados placenteros 2)', 'El Aleph (y otros relatos)',
                       '(Mis) cuentos', 'IT (Eso)'[:0] + 'Ella (B)', 'Coraline', '1984'):
            with self.subTest(titulo=titulo):
                resultado = display_title(titulo)
                self.assertTrue(resultado)
                self.assertTrue(titulo.startswith(resultado))
        self.assertEqual(display_title('Pecados placenteros (Pecados placenteros 2)'), 'Pecados placenteros (Pecados placenteros 2)')
        self.assertEqual(display_title('El Aleph (y otros relatos)'), 'El Aleph (y otros relatos)')
        self.assertEqual(display_title('(Novela)'), '(Novela)')

    def test_siempre_prefijo_y_nunca_vacio_en_el_catalogo(self):
        import json
        ruta = Path(__file__).resolve().parents[1] / 'data/reading-catalogue.json'
        libros = json.loads(ruta.read_text(encoding='utf-8'))['libros']
        for b in libros:
            corto = display_title(b['titulo'])
            self.assertTrue(corto, b['id'])
            self.assertTrue(b['titulo'].strip().startswith(corto), b['id'])


if __name__ == '__main__':
    unittest.main()
