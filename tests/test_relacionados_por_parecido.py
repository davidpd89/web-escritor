"""Entre libros que empatan a categorías se recomienda el que se parece por su sinopsis, no el primero del abecedario."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('builder_parecidos', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def libro(n, titulo, sinopsis=''):
    return {'id': f'b{n}', 'titulo': titulo, 'autores': [f'Autor {n}'], 'estado': 'publicado', 'sinopsis_completa': sinopsis,
            'sinopsis_breve': sinopsis, 'descripcion_breve': '', 'portada_url': 'https://m.media-amazon.com/images/I/x.jpg'}


class RelacionadosPorParecido(unittest.TestCase):
    def test_los_empates_se_deciden_por_la_sinopsis(self):
        propio = libro(0, 'Tu admirador', 'Un acosador enmascarado vigila a la florista en la pista de hockey.')
        afin = libro(1, 'Zona de castigo', 'La florista y el portero de hockey se vigilan.')
        libros = [propio, afin] + [libro(n, f'{n} citas', f'Relato sobre cocina número {n}.') for n in range(2, 40)]
        pool = {'books': libros, 'palabras': builder.related_words(libros)}
        filas = [(0, -1.0, (0, n, b['id']), n) for n, b in enumerate(libros) if n]
        orden = builder.related_by_words(pool, propio, filas)
        self.assertEqual(libros[orden[0][3]]['id'], 'b1')
        # Lo que manda sigue siendo compartir autor y categorías: el parecido solo decide los empates.
        filas[-1] = (0, -2.0, *filas[-1][2:])
        self.assertEqual(builder.related_by_words(pool, propio, filas)[0][3], len(libros) - 1)

    def test_una_palabra_de_todo_el_catalogo_no_cuenta(self):
        libros = [libro(n, f'Obra {n}', 'Historia de familia.') for n in range(60)]
        self.assertTrue(all('historia' not in p for p in builder.related_words(libros)))


if __name__ == '__main__':
    unittest.main()
