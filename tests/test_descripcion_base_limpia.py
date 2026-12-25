"""Descripción base de la ficha («X, de Y. Edición de Z en castellano…») como la ve el lector (repaso 25/12/2026):
el título sin la etiqueta de Amazon que el h1 ya quita, el sello como en la ficha y la materia sin «en para padres»."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('build_reading_catalogue_base', ROOT / 'scripts/build-reading-catalogue.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def libro(titulo, editorial, descripcion, **extra):
    return {'titulo': titulo, 'editorial': editorial, 'descripcion_breve': descripcion, **extra}


class DescripcionBaseLimpia(unittest.TestCase):
    def test_titulo_y_sello_como_en_la_ficha(self):
        b = libro('Nacemos para florecer: Neurociencia y sabiduría contemplativa: 1 (En órbita)', 'Editorial Kairós',
                  'Nacemos para florecer: Neurociencia y sabiduría contemplativa: 1 (En órbita), de Richard J. Davidson, '
                  'Cortland Dahl. Edición de Editorial Kairós SA en castellano, en tapa blanda. Consta de 344 páginas. '
                  'La editorial la incluye en psicología. Publicación editorial: 2026-10-21.')
        self.assertEqual(build.synopsis(b),
                         'Nacemos para florecer: Neurociencia y sabiduría contemplativa, de Richard J. Davidson, Cortland '
                         'Dahl. Edición de Editorial Kairós en castellano, en tapa blanda. Consta de 344 páginas. La '
                         'editorial la incluye en psicología. Publicación editorial: 21 de octubre de 2026.')

    def test_razon_social_con_coma(self):
        b = libro('Ola', 'Palmito Books', 'Ola, de Ana. Edición de Palmito Books, S.l. en castellano, en tapa blanda.')
        self.assertIn('Edición de Palmito Books en castellano', build.synopsis(b))

    def test_edicion_de_dentro_del_titulo_no_se_toca(self):
        b = libro('Harry Potter. Edición de lujo totalmente ilustrada a color', 'Salamandra',
                  'Harry Potter. Edición de lujo totalmente ilustrada a color, de J.K. Rowling. Edición de Salamandra '
                  'en castellano, en tapa dura.')
        self.assertEqual(build.synopsis(b), b['descripcion_breve'])

    def test_otro_sello_no_se_cambia(self):
        b = libro('Ola', 'Booket', 'Ola, de Ana. Edición de Planeta en castellano, en tapa blanda.')
        self.assertIn('Edición de Planeta en castellano', build.synopsis(b))

    def test_materia_con_preposicion(self):
        b = libro('Niños', 'Alienta Editorial', 'Niños, de Rubén. Edición de Alienta Editorial en castellano, en rústica. '
                  'La editorial la incluye en para padres. Publicación editorial: 2026-10-07.')
        self.assertIn('La editorial la incluye en su sección «para padres».', build.synopsis(b))

    def test_la_sinopsis_de_la_editorial_no_se_toca(self):
        b = libro('Ola (Novela)', 'Booket', 'Ola (Novela), de Ana. Edición de Booket SA en castellano, en tapa blanda.',
                  sinopsis_breve='Ola (Novela) cuenta una historia.')
        self.assertEqual(build.synopsis(b), 'Ola (Novela) cuenta una historia.')


if __name__ == '__main__':
    unittest.main()
