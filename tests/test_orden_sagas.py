"""«Anterior / Siguiente» de la ficha sigue el orden de la saga (David, 24/12/2026)."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import orden_sagas  # noqa: E402

spec = importlib.util.spec_from_file_location('page_order_sagas', ROOT / 'scripts/build-page-order.py')
orden = importlib.util.module_from_spec(spec)
spec.loader.exec_module(orden)


def libro(titulo, autor='Autora Uno', fecha='2024-01-01', slug=None, **extra):
    return {'titulo': titulo, 'autores': [autor], 'estado': 'publicado', 'fecha_publicacion': fecha,
            'slug': slug or titulo.lower().replace(' ', '-'), **extra}


def titulos(sagas):
    return [[[x['titulo'] for x in e] for e in s] for s in sagas]


class EntregaDelTitulo(unittest.TestCase):
    def test_lee_la_serie_y_el_numero(self):
        for titulo, esperado in {
                'El secreto (La casa 2) (Best Seller | Ficción)': ('casa', 2),
                'Rey de la codicia (Serie Pecados, 3): Edición limitada': ('pecados', 3),
                'Rebel Witch (Crimson Moth. Libro 2)': ('crimson moth', 2),
                'La jugada de Bea (Juego de canastas #1)': ('juego de canastas', 1),
                'Fire Force 22': ('fire force', 22), 'Blue period, vol. 19': ('blue period', 19),
                'Campamento 1 - La zona rebelde': ('campamento', 1)}.items():
            with self.subTest(titulo):
                self.assertEqual(orden_sagas.del_titulo(titulo), esperado)

    def test_un_numero_que_no_es_de_entrega_no_cuenta(self):
        for titulo in ('Los 7 hábitos de la gente eficaz', '1984', 'El 16 de marzo y el 2 de mayo', 'Estío (13/20)',
                       'Historia de 2024', 'Novela (3)'):
            with self.subTest(titulo):
                self.assertIsNone(orden_sagas.del_titulo(titulo))


class Sagas(unittest.TestCase):
    def test_el_primero_sin_numero_entra_delante_y_el_orden_es_numerico(self):
        libros = [libro('Vigila (La casa 3)'), libro('La casa'), libro('El secreto (La casa 2)'), libro('Otra cosa'),
                  libro('Fuego 10'), libro('Fuego 2')]
        self.assertEqual(titulos(orden_sagas.sagas(libros, [], {})),
                         [[['La casa'], ['El secreto (La casa 2)'], ['Vigila (La casa 3)']], [['Fuego 2'], ['Fuego 10']]])

    def test_dos_ediciones_de_una_entrega_van_juntas_y_representa_la_primera_publicada(self):
        libros = [libro('La casa 1'), libro('El secreto (La casa 2)', fecha='2025-05-01', slug='bolsillo'),
                  libro('El secreto (La casa 2) (Best Seller)', fecha='2023-05-01', slug='tapa')]
        self.assertEqual([[x['slug'] for x in e] for e in orden_sagas.sagas(libros, [], {})[0]],
                         [['la-casa-1'], ['tapa', 'bolsillo']])

    def test_autores_distintos_una_sola_entrega_y_colectivos_no_son_saga(self):
        colectivo = sorted(orden_sagas.catalogo().COLLECTIVE_AUTHORS)[0]
        self.assertEqual(orden_sagas.sagas([libro('Fuego 1'), libro('Fuego 2', autor='Otra'), libro('Agua 4'),
                                            libro('Guía 1', autor=colectivo), libro('Guía 2', autor=colectivo)], [], {}), [])

    def test_manda_la_saga_del_texto_del_autor_y_luego_la_de_amazon(self):
        textos = {'autora': {'sagas': [{'nombre': 'Trilogía Norte', 'libros': ['Zarza', 'Abeto']}]}}
        libros = [libro('Abeto'), libro('Zarza'), libro('Cala', autor='B', saga_amazon={'nombre': 'Sur', 'numero': 2}),
                  libro('Duna', autor='B', saga_amazon={'nombre': 'Sur', 'numero': 1})]
        self.assertEqual(titulos(orden_sagas.sagas(libros, [{'nombre': 'Autora Uno', 'slug': 'autora'}], textos)),
                         [[['Zarza'], ['Abeto']], [['Duna'], ['Cala']]])


class PieDeLaFicha(unittest.TestCase):
    def test_siguiente_sigue_la_saga_y_la_otra_edicion_comparte_vecinos(self):
        ranked = ['/l/a/', '/l/casa/', '/l/m/', '/l/secreto/', '/l/secreto-bolsillo/', '/l/vigila/', '/l/z/']
        sagas = [[['/l/casa/'], ['/l/secreto/', '/l/secreto-bolsillo/'], ['/l/sin-pagina/'], ['/l/vigila/']]]
        salida, repetidas = orden.con_sagas(ranked, sagas)
        self.assertEqual(salida, ['/l/a/', '/l/casa/', '/l/secreto/', '/l/secreto-bolsillo/', '/l/vigila/', '/l/m/', '/l/z/'])
        datos = {'families': [{'prefix': '/l/', 'hub': {'href': '/l/', 'label': 'L'}, 'repetidas': repetidas,
                               'items': [[h, h] for h in salida]}]}
        vecinos = {}
        for texto in orden.render_parts(datos).values():
            vecinos.update(json.loads(texto[len(orden.PART_PREFIX):-len(orden.SUFFIX)])['e'])
        pares = {h: (v[2], v[4]) for h, v in vecinos.items()}
        self.assertEqual(pares['/l/casa/'], ('/l/a/', '/l/secreto/'))
        self.assertEqual(pares['/l/secreto/'], ('/l/casa/', '/l/vigila/'))
        self.assertEqual(pares['/l/secreto-bolsillo/'], pares['/l/secreto/'])
        self.assertEqual(pares['/l/vigila/'], ('/l/secreto/', '/l/m/'))
        self.assertEqual(pares['/l/m/'], ('/l/vigila/', '/l/z/'))
        self.assertEqual(set(pares), set(ranked))


if __name__ == '__main__':
    unittest.main()
