"""Sinopsis que es el anuncio de un librero de segunda mano (26/12/2026, .ci/porto-datos-web-2026-12-26.md).

Casos reales de data/reading-catalogue/libros: la web pintaba como «Sinopsis de la editorial» la ficha del vendedor
de usados que Amazon sirve como descripción. Las novelas que hablan de «segunda mano» en su argumento se quedan.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import reading_sinopsis_librero as librero  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
import sinopsis_google_books as gb  # noqa: E402

ANUNCIOS = {
    'isbn-9788478883370': 'Barcelona. 24 cm. 462 p. Encuadernación en tapa dura de editorial con sobrecubierta ilustrada. '
                          'Borges, Jorge Luis 1899-1986. Textos recobrados, 1919-1929. Edición al cuidado de Sara Luisa del '
                          'Carril.. Este libro es de segunda mano y tiene o puede tener marcas y señales de su anterior '
                          'propietario. ISBN: 8478883371',
    'isbn-9789871129652': 'Buenos Aires. 25 cm. 126 páginas: ilustraciones color. Encuadernación en tapa dura de editorial.. '
                          'Este libro es de segunda mano y tiene o puede tener marcas y señales de su anterior propietario.',
    'isbn-9788426438171': 'Mexico. 23 cm. 1004 p. Encuadernación en tapa blanda de editorial ilustrada. Colección '
                          "'Narrativa'. Traducción de Aurora Echevarría. Título original: A little life.",
    'isbn-9788420623023': 'Madrid 1979. Revista de Occidente. Biblioteca de la Revista de Occidente nº24. Sección de '
                          'Ciencias Históricas. 292 pp. 21x16. Rústica con solapas. Firma anterior propietario. Algún '
                          'subrayado a lápiz.',
    'isbn-9788467212648': 'Col. Austral, 353. Todos nuestros libros son de segunda mano. El servicio contrareembolso '
                          'tiene un coste adicional de 3 euros.',
}
ARGUMENTOS = {  # «segunda mano» o «ex libris» dentro de la sinopsis de verdad
    'isbn-9788467985597': 'Iris es una cinéfila apasionada y dueña de una pequeña tienda llena de películas de serie B, '
                          'de género y de segunda mano que todavía se resiste a la llegada de las plataformas de streaming.',
    'isbn-9788466377249': 'Un matrimonio sin amor y la máquina de coser Singer de segunda mano que recibe como regalo de '
                          'bodas le proporcionarán una nueva forma de salir adelante.',
    'isbn-9788467081428': 'Una escultura de arena oculta el cadáver de una joven estudiante. En la frente, una palabra '
                          'grabada a fuego: EXLIBRIS. Desde entonces, cada cuatro años, el asesino repite su ritual.',
    'isbn-9791387785352': 'Amparada por el comité científico de la colección Ex Libris. Literaturas de la Memoria, esta '
                          'obra explora el instante en que la vida y la muerte se entrelazan.',
    'isbn-9788419680822': 'Corre el año 1949 en Londres. Dennis Knuckleyard, un joven librero especializado en el negocio '
                          'de segunda mano, descubre un libro que no existe.',
    'isbn-9791387799984': 'Orwell rememora su experiencia trabajando como librero en la tienda de segunda mano '
                          'Booklovers’ Corner, en Hamstead (Londres).',
}


def libro(texto, tipo='extracto_editorial'):
    return {'id': 'isbn-x', 'estado': 'publicado', 'sinopsis_completa': texto, 'sinopsis_breve': texto[:130],
            'sinopsis_fuente_url': 'https://www.amazon.es/dp/8478883371', 'sinopsis_tipo': tipo}


class AnuncioDeLibrero(unittest.TestCase):
    def test_los_anuncios_reales_se_detectan(self):
        for ident, texto in ANUNCIOS.items():
            self.assertTrue(librero.anuncio_de_librero(texto), ident)

    def test_las_sinopsis_que_hablan_de_segunda_mano_se_quedan(self):
        for ident, texto in ARGUMENTOS.items():
            self.assertIsNone(librero.anuncio_de_librero(texto), ident)
            self.assertIsNone(librero.detecta_sinopsis_de_librero(libro(texto)), ident)

    def test_la_puerta_comun_no_acepta_el_anuncio(self):
        for ident, texto in ANUNCIOS.items():
            self.assertIsNone(gb.sinopsis_de(texto), ident)
        self.assertIsNotNone(gb.sinopsis_de(ARGUMENTOS['isbn-9788467985597'] + ' Los pocos clientes fieles que conserva '
                                            'la consideran una enciclopedia viviente.'))


class ReglaDeOrigen(unittest.TestCase):
    def test_la_regla_quita_la_sinopsis_y_su_procedencia(self):
        b = libro(ANUNCIOS['isbn-9788478883370'])
        self.assertIn('anuncio de un librero', origen.REGLAS['sinopsis_de_librero'].detecta(b))
        self.assertEqual(origen.reparar([b]).get('sinopsis_de_librero'), 1)
        for campo in librero.CAMPOS_SINOPSIS:
            self.assertNotIn(campo, b)
        self.assertEqual(b['estado'], 'publicado')  # el libro sigue en la web, sin sinopsis
        self.assertIsNone(origen.reparar([b]).get('sinopsis_de_librero'))  # idempotente

    def test_el_resumen_propio_no_se_toca(self):
        b = libro(ANUNCIOS['isbn-9788478883370'], tipo='resumen_propio')
        self.assertIsNone(origen.REGLAS['sinopsis_de_librero'].detecta(b))
        self.assertEqual(librero.repara_sinopsis_de_librero(b), 0)


class CondicionesDeVenta(unittest.TestCase):
    """28/12, «Cazadores de microbios» (isbn-9788434583740)."""

    def test_las_condiciones_de_venta_son_anuncio(self):
        for texto in ('Col. Biblioteca científica Salvat, 35. Disponemos de toda la colección. Con fotos.',
                      'El servicio contra reembolso tiene un coste adicional de 3 euros.', 'Envío contra reembolso.'):
            self.assertIsNotNone(origen.REGLAS['sinopsis_de_librero'].detecta(libro(texto)), texto)

    def test_la_novela_que_habla_de_dinero_no(self):
        for texto in ('Exigió el reembolso de la deuda, que tenía un coste adicional: su vida.',
                      'Disponemos de toda la noche, dijo el coleccionista.'):
            self.assertIsNone(origen.REGLAS['sinopsis_de_librero'].detecta(libro(texto)), texto)


if __name__ == '__main__':
    unittest.main()
