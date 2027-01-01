"""Remate 2 de las fichas de autor y sello (#3268, 27/12/2026).

- «Por dónde empezar» no repite la frase que ya enseña «Empieza aquí» en la cabecera.
- El sello sin logo lleva sus tres libros más vendidos (una edición por obra, portada de verdad antes que la nuestra).
- Las filas deslizantes llevan las flechas del carrusel de la ficha de libro (mismo marcado, mismo JS).

Contratos sintéticos: no leen la carga ni hacen peticiones.
"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('build_catalogue_remate2', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class PorDondeEmpezar(unittest.TestCase):
    def test_primera_frase_y_resto(self):
        motivo = 'Es la puerta de entrada. Luego viene todo lo demás.'
        self.assertEqual(m.start_reason(motivo), 'Es la puerta de entrada.')
        self.assertEqual(m.start_reason(motivo, rest=True), 'Luego viene todo lo demás.')
        self.assertEqual(m.start_reason('Una sola frase.', rest=True), '')

    def test_sin_mas_motivo_dice_anio_y_saga(self):
        t = {'obras': [{'titulo': 'Uno', 'anio': 1999, 'saga': 'Mi saga'}, {'titulo': 'Dos', 'anio': -350, 'saga': None}]}
        self.assertEqual(m.first_work_note('Uno', t), 'Publicado originalmente en 1999, forma parte de «Mi saga».')
        self.assertEqual(m.first_work_note('Dos', t), 'Publicado originalmente en 350 a. C.')
        self.assertEqual(m.first_work_note('Tres', t), 'Nuestra primera recomendación.')

    def test_la_seccion_no_repite_la_cabecera(self):
        texto = {'por_donde_empezar': [{'titulo': 'Uno', 'motivo': 'Frase de la cabecera. Lo que añade.'},
                                       {'titulo': 'Dos', 'motivo': 'Segundo motivo. Con dos frases.'}],
                 'obras': [], 'biografia': 'Bio.', 'fuentes': []}
        autor = {'nombre': 'Ana Pérez', 'slug': 'ana-perez'}
        con = m.author_text_parts(autor, texto, [], {}, start_shown=True)['empezar'][2]
        sin = m.author_text_parts(autor, texto, [], {})['empezar'][2]
        self.assertNotIn('Frase de la cabecera', con)
        self.assertIn('Lo que añade.', con)
        self.assertIn('Segundo motivo. Con dos frases.', con)
        self.assertIn('Frase de la cabecera. Lo que añade.', sin)


class AbanicoDelSello(unittest.TestCase):
    def test_tres_obras_distintas_y_portada_real_primero(self):
        libros = [{'id': f'b{i}', 'titulo': t, 'portada': 'x'} for i, t in enumerate(['Uno', 'Uno', 'Dos', 'Tres', 'Cuatro'])]
        orig = (m.best_selling, m.portada_provisional.es_provisional)
        try:
            m.best_selling = lambda bs: bs[0] if bs else None
            m.portada_provisional.es_provisional = lambda b: b['id'] == 'b2'
            elegidos = m.best_selling_works(libros, 3)
        finally:
            m.best_selling, m.portada_provisional.es_provisional = orig
        self.assertEqual([b['id'] for b in elegidos], ['b0', 'b3', 'b4'])


class FilaConFlechas(unittest.TestCase):
    def test_marcado_del_carrusel(self):
        html = m.ficha_fila('publisher-recent', 'Novedades', '<ul class="catalogue-grid" data-pagefind-ignore><li></li></ul>', 'nuevos', 'Novedades de X')
        self.assertIn('data-related-carousel', html)
        self.assertIn('class="bk-bloque bk-fila"', html)
        self.assertIn('<ul id="publisher-recent-list" tabindex="0" aria-label="Novedades de X" class="catalogue-grid"', html)
        self.assertIn('aria-controls="publisher-recent-list"', html)
        self.assertIn('data-related-next', html)
        self.assertIn('data-related-controls hidden', html)


if __name__ == '__main__':
    unittest.main()
