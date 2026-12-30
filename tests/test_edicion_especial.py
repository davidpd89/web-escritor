"""Detector único de ediciones especiales (David, 23/12): banda de la portada, filtro y categoría derivada.

Casos sacados de títulos y sinopsis reales del catálogo del 23/12; sin red ni datos de la carga.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import edicion_especial as e  # noqa: E402
from reading_taxonomy import derived_categories  # noqa: E402


class Titulo(unittest.TestCase):
    def test_marcas_del_titulo(self):
        casos = {
            'Orgullo y prejuicio. Edición ilustrada': 'Edición ilustrada',
            'Dune (Edición coleccionista)': 'Edición coleccionista',
            'El Hobbit: edición limitada': 'Edición limitada',
            'Cien años de soledad. Edición conmemorativa de la RAE': 'Edición especial',
            'Harry Potter. Edición especial 25 aniversario': 'Edición especial',
            'Sight Unseen. Bajo el mismo hechizo: Edición con cantos tintados': 'Edición especial',
            'Love Song (edición en tapa dura con cantos pintados): La siguiente generación': 'Edición especial',
            'Hds 3 la furia de los dioses cantos tintados': 'Edición especial',
            'Las 48 leyes del poder. Edición con cantos dorados': 'Edición especial',
            'Cartas de Ciudad Reloj - Edición Numerada Carnaval del Tiempo': 'Edición limitada',
            'Carl el Mazmorrero (Character Limited Edition)': 'Edición limitada',
            'Amanecer Rojo I Deluxe Edition': 'Edición especial',
            'Rosa candida (60.º aniversario de Alfaguara) (Literaturas)': 'Edición especial',
            'El Club de la Buena Estrella (Edición 30.º aniversario)': 'Edición especial',
            'El desbarrancadero (Ed. 25 Aniversario) / The Abyss (25th Anniversary Edition)': 'Edición especial',
        }
        for titulo, banda in casos.items():
            self.assertEqual(e.marca_titulo(titulo), banda, titulo)
            self.assertEqual(e.etiqueta({'titulo': titulo}), banda, titulo)

    def test_titulos_descriptivos_no_son_edicion_especial(self):
        for titulo in ('Atlas de la mitología ilustrado', 'La edición de textos', 'Ilustrada', '', 'El coleccionista: 11 (SeisDoble)',
                       'El abecedario del coleccionista', 'Prince & Purple Rain. 40 Aniversario (Música)',
                       'Escribà 120 Aniversario (Pastelería y postres)', 'Elba y el secreto de Thot (ANTOLOGIAS DELUXE)',
                       'Un acompañante de lujo', 'Los cantos de Maldoror', 'La edición del siglo'):
            self.assertEqual(e.marca_titulo(titulo), '', titulo)
            self.assertFalse(e.es_especial({'titulo': titulo}), titulo)


class Sinopsis(unittest.TestCase):
    def test_la_sinopsis_que_habla_de_esta_edicion(self):
        casos = {
            'Ahora en una edición de lujo con detalles dorados y cantos tintados.': 'Edición especial',
            'Encuadernación tapa dura, marca páginas de hilo y cantos tintados.': 'Edición especial',
            'Primera edición limitada, dedicada y firmada por la autora.': 'Edición limitada',
            'Una historia cautivadora en una edición ilustrada de lujo.': 'Edición ilustrada',
            'Este libro de coleccionista incluye un prólogo y un epílogo.': 'Edición coleccionista',
            'En esta edición del 25.º aniversario, el autor ofrece nuevas claves.': 'Edición especial',
            'Esta edición del XXV aniversario amplía ese mosaico.': 'Edición especial',
            'Con esta magnífica edición de lujo.': 'Edición especial',
        }
        for texto, banda in casos.items():
            self.assertEqual(e.etiqueta({'titulo': 'Libro', 'sinopsis_completa': texto}), banda, texto)
            self.assertEqual(e.etiqueta({'titulo': 'Libro', 'sinopsis_breve': texto}), banda, texto)

    def test_la_sinopsis_que_no_habla_de_esta_edicion(self):
        for texto in ('El gran vestidor, el coche de lujo, el esposo perfecto.',
                      '¡Llega la edición especial para conmemorar el anime del primer tomo!',
                      'Celebra el 40 aniversario de su nacimiento.',
                      'Esta pacto sustentará la sed coleccionista del historiador.',
                      'Una novela sobre la edición de libros en los años ochenta.'):
            self.assertEqual(e.etiqueta({'titulo': 'Libro', 'sinopsis_completa': texto}), '', texto)

    def test_el_titulo_manda_sobre_la_sinopsis(self):
        libro = {'titulo': 'Dune (Edición coleccionista)', 'sinopsis_breve': 'Primera edición limitada.'}
        self.assertEqual(e.etiqueta(libro), 'Edición coleccionista')

    def test_el_resumen_propio_no_prueba_nada(self):
        libro = {'titulo': 'Libro', 'sinopsis_tipo': 'resumen_propio', 'sinopsis_completa': 'En una edición de lujo.'}
        self.assertEqual(e.etiqueta(libro), '')


class Taxonomia(unittest.TestCase):
    def test_la_categoria_derivada_usa_el_mismo_detector(self):
        for titulo in ('Dune (edición limitada)', 'Alas de hierro: cantos tintados', 'Amanecer Rojo I Deluxe Edition',
                       'Rosa candida (60.º aniversario de Alfaguara)', 'La edición del siglo',
                       'Prince & Purple Rain. 40 Aniversario', 'Historia de una reedición'):
            self.assertEqual('edicion-especial' in derived_categories(set(), titulo), bool(e.marca_titulo(titulo)), titulo)


class SinNota(unittest.TestCase):
    def test_sin_nota_edicion_deja_la_obra(self):
        """Rebecca Yarros anunciaba «El día de la Trilla (Empíreo) Edición limitada con cantos tintados» (30/12)."""
        casos = {
            'El día de la Trilla (Empíreo) Edición limitada con cantos tintados': 'El día de la Trilla (Empíreo)',
            'Phantasma (EDICIÓN ESPECIAL LIMITADA): Juegos crueles, 1': 'Phantasma: Juegos crueles, 1',
            'Orgullo y prejuicio (Novela gráfica) Edición especial': 'Orgullo y prejuicio (Novela gráfica)',
            'Meditaciones - Edición ilustrada: El libro del estoicismo': 'Meditaciones: El libro del estoicismo',
            # Se quedan como están: número de tomo, nota al principio y títulos sin nota.
            'El guerrero del antifaz: Edición 80º aniversario vol. 03': 'El guerrero del antifaz: Edición 80º aniversario vol. 03',
            'Bakuman. Edición coleccionista 01': 'Bakuman. Edición coleccionista 01',
            'Edición especial. Dioses del juego 3. The Keeper': 'Edición especial. Dioses del juego 3. The Keeper',
            'En El Chozo...': 'En El Chozo...',
        }
        for titulo, obra in casos.items():
            self.assertEqual(e.sin_nota_edicion(titulo), obra)


if __name__ == '__main__':
    unittest.main()
