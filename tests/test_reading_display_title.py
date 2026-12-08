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

    def test_quita_grupos_anidados_y_edad_lectora(self):
        # 08/12: el paréntesis anidado y la cifra de la edad dejaban la coletilla de categoría en el H1.
        casos = {
            'Enciende las luces de Navidad (Castellano - A PARTIR DE 3 AÑOS - MANIPULATIVOS (LIBROS PARA TOCAR, JUGAR Y PINTAR), POP-UPS - Otros libros)':
                'Enciende las luces de Navidad',
            'El corazón habitante (NARRATIVA (NOVELA))': 'El corazón habitante',
            'Conquistarás la lluvia (Conrad (Novela))': 'Conquistarás la lluvia',
            'Amigos nuevos: En letra MAYÚSCULA (libros para niños a partir de 5 años)': 'Amigos nuevos: En letra MAYÚSCULA',
            'Tallaferro: 1 (Tallaferro (Blasco))': 'Tallaferro: 1',
        }
        for original, esperado in casos.items():
            with self.subTest(original=original):
                self.assertEqual(display_title(original), esperado)
        # Contenido y series siguen intactos aunque haya anidamiento.
        for titulo in ('Estuche HelloFun (contiene: La última (página) y nos vamos | ¿Quién robó el fuet?)',
                       'Saga (Libro 2 (Edición especial))'):
            with self.subTest(titulo=titulo):
                self.assertEqual(display_title(titulo), titulo)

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
        # Contrato por libro (está en DATA_CONTRACTS): nombra los libros para que la carga los aparte.
        import json
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from contrato_libros import incumplen
        ruta = Path(__file__).resolve().parents[1] / 'data/reading-catalogue.json'
        try:
            from reading_catalogue_store import load  # catálogo troceado
        except ImportError:
            def load(p):
                return json.loads(Path(p).read_text(encoding='utf-8'))
        malos = {}
        for b in load(ruta)['libros']:
            corto = display_title(b['titulo'])
            if not corto or not b['titulo'].strip().startswith(corto):
                malos[b['id']] = f'título mostrado «{corto}» no es prefijo de «{b["titulo"]}»'
        incumplen('display_title vacío o no prefijo del título', malos)

if __name__ == '__main__':
    unittest.main()
