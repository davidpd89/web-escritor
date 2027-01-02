"""El artículo pospuesto de catálogo («Hobbit, el. Edición especial») vuelve delante del título (24/12/2026).

Causa (50 fichas publicadas): tidy_title solo lo veía al final del título; con subtítulo, serie o colección detrás se
publicaba «Monje, el (Nueva biblioteca…)». Una función (reading_titles.articulo_delante) para la entrada, el reparador
de cada carga y este control.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
from reading_titles import articulo_delante, tidy_title  # noqa: E402

CASOS = (  # títulos reales del catálogo publicado el 24/12/2026
    ('Hobbit, el. Edición especial con cantos decorados', 'El hobbit. Edición especial con cantos decorados'),
    ('Monje, el (Nueva biblioteca THICH NHAT HANH)', 'El monje (Nueva biblioteca THICH NHAT HANH)'),
    ('Trama humana, la: Una introducción a la sociología', 'La trama humana: Una introducción a la sociología'),
    ('Comeback inesperado, un (Kpop Girls 2)', 'Un comeback inesperado (Kpop Girls 2)'),
    ('Sonido De La Tierra, El (Novela)', 'El Sonido De La Tierra (Novela)'),
    ('Arte de la guerra,El -Sun Tzu', 'El arte de la guerra -Sun Tzu'),
    ('Ciencia del Surf,La: olas', 'La Ciencia del Surf: olas'),
    ('FE armada, la: Católicos y violencia política', 'La FE armada: Católicos y violencia política'),
)
INTACTOS = (
    'Ranuja, la NO bruja', 'Madrid, la ciudad (Guía)', 'Sol, playa, el (Novela)', 'El hobbit', 'Alicia, un cuento: 3',
    'Historia de Roma. Augusto, el (Ensayo)', 'Rojo,la: notas', 'Dolor, duele,El: 89', 'Lima,Laura',
)


class ArticuloPospuesto(unittest.TestCase):
    def test_vuelve_delante(self):
        for titulo, limpio in CASOS:
            self.assertEqual(articulo_delante(titulo), limpio)
            self.assertEqual(articulo_delante(limpio), limpio, 'idempotente')

    def test_una_aposicion_no_es_articulo_pospuesto(self):
        for titulo in INTACTOS:
            self.assertEqual(articulo_delante(titulo), titulo)

    def test_la_entrada_ya_lo_corrige(self):
        self.assertEqual(tidy_title(CASOS[0][0]), CASOS[0][1])

    def test_el_reparador_lo_corrige_con_su_descripcion_y_sin_tocar_la_direccion(self):
        libro = {'id': 'x', 'slug': 'monje-el', 'titulo': CASOS[1][0], 'descripcion_breve': CASOS[1][0] + ', de Alguien.'}
        origen.reparar([libro])
        self.assertTrue(libro['titulo'].startswith('El monje'))
        self.assertTrue(libro['descripcion_breve'].startswith('El monje'))
        self.assertEqual(libro['slug'], 'monje-el')

    def test_tras_reparar_ningun_titulo_publicado_lo_lleva_detras(self):
        """Control de la clase sobre el catálogo real tras el repaso de entrada de cada carga."""
        libros = [dict(b) for b in store.load(ROOT / 'data/reading-catalogue.json')['libros'] if b.get('estado') == 'publicado']
        for libro in libros:
            origen.cambiar_titulo(libro, articulo_delante(libro['titulo']))
        self.assertEqual([b['titulo'] for b in libros if articulo_delante(b['titulo']) != b['titulo']][:5], [])


if __name__ == '__main__':
    unittest.main()
