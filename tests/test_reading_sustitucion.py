"""Las palabras con «�» se rehacen con el vocabulario del catálogo; si la letra es dudosa, no se adivina.

Origen (28/11/2026): Amazon trajo «Fi�dor M. Dostoievski», «Emily Bront�» y «Plat�n» y la cuarentena los
apartaba en cada carga, sin fin."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_normalizar as n  # noqa: E402

R = '�'


def libro(i, autor, descripcion=''):
    return {'id': f'isbn-{i}', 'titulo': f'Libro {i}', 'autores': [autor], 'descripcion_breve': descripcion}


class SustitucionTest(unittest.TestCase):
    def catalogo(self):
        return [libro(1, 'Fiódor M. Dostoievski'), libro(2, 'Fiódor Dostoievski'), libro(3, 'Fiodor Sologub'),
                libro(4, 'Emily Brontë'), libro(5, 'Platón')]

    def test_casos_reales_de_amazon(self):
        for roto, bueno in ((f'Fi{R}dor M. Dostoievski', 'Fiódor M. Dostoievski'), (f'Emily Bront{R}', 'Emily Brontë'),
                            (f'Plat{R}n', 'Platón')):
            nuevo = libro(9, roto, f'La república, de {roto}. Edición de Penguin Clásicos.')
            libros = self.catalogo() + [nuevo]
            self.assertGreater(n.normalizar(libros), 0)
            self.assertEqual(nuevo['autores'], [bueno])
            self.assertEqual(nuevo['descripcion_breve'], f'La república, de {bueno}. Edición de Penguin Clásicos.')
            self.assertEqual(n.normalizar(libros), 0, 'idempotente')

    def test_la_letra_ascii_no_cuenta(self):
        # «Fiodor» encaja letra a letra, pero la «�» nunca sustituye una letra ASCII: queda «Fiódor».
        nuevo = libro(9, f'Fi{R}dor Sologub')
        n.reparar_sustitucion(self.catalogo() + [nuevo])
        self.assertEqual(nuevo['autores'], ['Fiódor Sologub'])

    def test_sin_candidata_o_empate_no_se_adivina(self):
        for catalogo in ([], [libro(1, 'Ramón'), libro(2, 'Ramòn')]):
            nuevo = libro(9, f'Ram{R}n')
            self.assertEqual(n.reparar_sustitucion(catalogo + [nuevo]), 0)
            self.assertEqual(nuevo['autores'], [f'Ram{R}n'])

    def test_sustitucion_suelta_no_se_toca(self):
        nuevo = libro(9, 'Ana Gil', f'Precio {R} 20')
        self.assertEqual(n.reparar_sustitucion(self.catalogo() + [nuevo]), 0)

    def test_autor_repetido_tras_reparar(self):
        nuevo = {'id': 'isbn-9', 'titulo': 'Libro', 'autores': ['José Gil', f'Jos{R} Gil']}
        n.normalizar(self.catalogo() + [libro(8, 'José Gil'), nuevo])
        self.assertEqual(nuevo['autores'], ['José Gil'])
        self.assertEqual(n.normalizar([nuevo]), 0, 'idempotente')

    def test_tirada_larga_es_lineal(self):
        import time
        nuevo = libro(9, 'Platón', 'a' * 200000 + f' Plat{R}n')
        inicio = time.perf_counter()
        n.reparar_sustitucion(self.catalogo() + [nuevo])
        self.assertLess(time.perf_counter() - inicio, 2)
        self.assertTrue(nuevo['descripcion_breve'].endswith(' Platón'))

    def test_sin_roturas_no_cambia_nada(self):
        libros = self.catalogo()
        self.assertEqual(n.reparar_sustitucion(libros), 0)
        self.assertEqual(libros, self.catalogo())



class InterrogacionTest(unittest.TestCase):
    """«?» entre letras = «ñ» o tilde perdida en una fuente sin UTF-8 (QA del 23/12/2026: «Espa?A interminable»)."""

    def catalogo(self):
        return [libro(1, 'Ana Ruiz', 'Historia de España y de los niños de la montaña.'),
                libro(2, 'Luis Gil', 'España, diseño y didáctica para niños.'),
                libro(3, 'Eva Sanz', 'Una montaña de diseño.')]

    def reparar(self, campo, valor):
        nuevo = libro(9, 'Mar Díaz')
        nuevo[campo] = valor
        n.reparar_sustitucion(self.catalogo() + [nuevo])
        return nuevo[campo]

    def test_la_caja_sigue_a_la_palabra_rota(self):
        self.assertEqual(self.reparar('titulo', 'Espa?A interminable'), 'España interminable')
        self.assertEqual(self.reparar('titulo', 'DISE?O GRAFICO'), 'DISEÑO GRAFICO')
        self.assertEqual(self.reparar('titulo', 'ni?Os'), 'niños')
        self.assertEqual(self.reparar('titulo', 'Siglo XXI de espa?A'), 'Siglo XXI de españa')
        self.assertEqual(self.reparar('editorial', 'Ediciones Monta?a'), 'Ediciones Montaña')
        self.assertEqual(self.reparar('autores', ['Jose Monta?a']), ['Jose Montaña'])

    def test_sin_candidata_no_se_adivina(self):
        self.assertEqual(self.reparar('titulo', 'Coscorro?n'), 'Coscorro?n')

    def test_solo_campos_cortos(self):
        self.assertEqual(self.reparar('descripcion_breve', 'Ver index.php?id y Espa?a'), 'Ver index.php?id y Espa?a')
        self.assertEqual(self.reparar('titulo', '¿Quién? Nadie'), '¿Quién? Nadie')

    def test_tidy_title_no_pone_mayuscula_tras_interrogacion_pegada(self):
        import reading_titles
        self.assertNotIn('?A', reading_titles.tidy_title('ESPA?A INTERMINABLE'))
        self.assertIn('? Nadie', reading_titles.tidy_title('¿QUIÉN? NADIE SABE'))


if __name__ == '__main__':
    unittest.main()
