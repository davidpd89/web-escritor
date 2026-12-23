"""Contrato de los textos de ficha con el árbol de Amazon (23/12, .ci/textos-fichas-rehacer-2026-12-23.md).

- La entrada del modelo lleva «Tipo > Género > Subgénero» de Amazon (genero_amazon) y no las categorías de IA.
- «que_formato_elegir» ya no se pide (rellenaba con obviedades); lo publicado no se retira (grupo de control D4).
- Calidad: un bloque nuevo que solo cite datos de ficha o la clasificación de Amazon se rechaza.

No carga el catálogo real ni consulta ninguna IA: payloads hechos a mano y rutas simuladas.
"""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


texts = load('reading_texts_genero_amazon', 'scripts/reading-texts.py')
SINOPSIS = ('Mara, aprendiz de cartógrafa en el puerto de Valdeluz, recibe un mapa que no coincide con ningún reino conocido. '
            'Con su hermano Teo cruza las montañas del norte mientras dos casas nobles se disputan la costa.')


def payload(**cambios):
    p = {'id': 'isbn-1', 'familia': 'narrativa',
         'modulos_permitidos': [{'modulo': 'para_quien', 'titulo': 'Para quién es', 'necesidad': 'x'},
                                {'modulo': 'encaje_documentado', 'titulo': 'Qué lectura propone', 'necesidad': 'x'}],
         'evidencias': {'titulo': 'El mapa de Valdeluz', 'autores': ['Ana Ruiz'], 'genero_amazon': ['Novela > Fantasía > Épica'],
                        'numero_paginas': 352, 'formatos_disponibles': ['Tapa blanda', 'Kindle'], 'sinopsis_editorial': SINOPSIS},
         'clasificacion_actual': {'generos': ['Fantasía'], 'publico': 'adultos'}, 'afines_ids': {},
         'legado': {'modulos': ['que_formato_elegir'], 'evidencias': {'categorias': ['Fantasía', 'Etiqueta IA de prueba']}}}
    p.update(cambios)
    return p


BUENO = {'modulo': 'para_quien', 'evidencias': ['genero_amazon', 'sinopsis_editorial'],
         'texto': 'Dentro de la fantasía épica, sigue a una aprendiz de cartógrafa y a su hermano a través de un reino en '
                  'disputa; encaja con quien busca viajes de exploración más que batallas.'}
SEGUNDO = {'modulo': 'encaje_documentado', 'evidencias': ['sinopsis_editorial'],
           'texto': 'Mara y Teo recorren las montañas del norte con un mapa imposible, y la intriga política de dos casas '
                    'nobles queda al fondo de la travesía.'}
SOLO_ETIQUETAS = {'modulo': 'encaje_documentado', 'evidencias': ['genero_amazon', 'numero_paginas'],
                  'texto': 'Es una novela de fantasía épica de 352 páginas, pensada para quienes disfrutan con historias '
                           'de reinos y aventuras largas.'}
LEGADO_FORMATO = {'modulo': 'que_formato_elegir', 'evidencias': ['formatos_disponibles', 'numero_paginas'],
                  'texto': 'Hay tapa blanda de 352 páginas y versión Kindle; las dos recogen la misma obra completa de Ana Ruiz.'}
LEGADO_CATEGORIAS = {'modulo': 'para_quien', 'evidencias': ['categorias', 'sinopsis_editorial'],
                     'texto': 'Para quien sigue la fantasía de aventuras con mapas y viajes largos; Mara y Teo cruzan las '
                              'montañas del norte en busca de un reino desconocido.'}


class GeneroAmazonTest(unittest.TestCase):
    def test_el_formato_ya_no_se_pide(self):
        self.assertIn('que_formato_elegir', texts.RETIRED_MODULES)
        prompt = texts.build_prompt([payload()])
        self.assertNotIn('que_formato_elegir', prompt)
        self.assertNotIn('"legado"', prompt)

    def test_el_prompt_usa_el_arbol_de_amazon_y_no_las_categorias_de_ia(self):
        prompt = texts.build_prompt([payload()])
        self.assertIn('genero_amazon', prompt)
        self.assertIn('Novela > Fantasía > Épica', prompt)
        self.assertNotIn('"categorias":', prompt)
        self.assertFalse('Etiqueta IA de prueba' in prompt)  # la categoría de IA del legado no llega al modelo

    def test_genero_amazon_lee_tipo_genero_y_subgenero_de_las_rutas(self):
        rutas = {'names': {'grande': [('novela', 'Novela'), ('infantil-y-juvenil', 'Infantil y juvenil')],
                           'tipo': [('fantasia', 'Fantasía'), ('de-6-a-8-anos', 'De 6 a 8 años')],
                           'gen': [('epica', 'Épica'), ('aventuras', 'Aventuras')], 'sub': []},
                 'values': [{'tipo': ['fantasia'], 'gen': ['epica'], 'sub': [], 'grande': ['novela']},
                            {'tipo': ['fantasia'], 'gen': [], 'sub': [], 'grande': ['novela']},
                            {'tipo': ['de-6-a-8-anos'], 'gen': ['aventuras'], 'sub': [], 'grande': ['infantil-y-juvenil']}],
                 'books': {'isbn-1': [1, 0, 2], 'isbn-2': []}}
        data = {'libros': [{'id': 'isbn-1'}, {'id': 'isbn-2'}]}
        with mock.patch.object(texts.catalogue, 'amazon_routes', return_value=rutas), \
                mock.patch.object(texts.catalogue, 'set_route_ages') as edades:
            # La ruta corta («Novela > Fantasía») cede ante la larga que la contiene.
            self.assertEqual(texts.genero_amazon(data, {'id': 'isbn-1'}),
                             ['Novela > Fantasía > Épica', 'Infantil y juvenil > De 6 a 8 años > Aventuras'])
            self.assertEqual(texts.genero_amazon(data, {'id': 'isbn-2'}), [])
            self.assertEqual(edades.call_count, 1)  # el tramo de edad se fija una vez por catálogo
        with mock.patch.object(texts.catalogue, 'amazon_routes', return_value=None):
            self.assertEqual(texts.genero_amazon({'libros': []}, {'id': 'isbn-1'}), [])

    def test_lo_nuevo_bueno_pasa(self):
        blocks, errors = texts.validate_text(payload(), {'id': 'isbn-1', 'bloques': [BUENO, SEGUNDO]})
        self.assertEqual(errors, [])
        self.assertEqual([x['modulo'] for x in blocks], ['para_quien', 'encaje_documentado'])

    def test_contrato_de_calidad_rechaza_lo_que_solo_cita_la_clasificacion(self):
        blocks, errors = texts.validate_text(payload(), {'id': 'isbn-1', 'bloques': [BUENO, SOLO_ETIQUETAS]})
        self.assertNotIn('encaje_documentado', [x['modulo'] for x in blocks])
        self.assertTrue(any('solo cita datos de ficha o la clasificación de Amazon' in e for e in errors), errors)

    def test_lo_nuevo_no_admite_formato_ni_categorias_de_ia(self):
        _blocks, errors = texts.validate_text(payload(), {'id': 'isbn-1', 'bloques': [BUENO, SEGUNDO, LEGADO_FORMATO]})
        self.assertTrue(any(e.startswith('que_formato_elegir: módulo no permitido') for e in errors), errors)
        self.assertEqual(texts.validate_block(payload(), LEGADO_CATEGORIAS), ['evidencias inexistentes'])

    def test_lo_publicado_con_formato_o_categorias_de_ia_no_se_retira(self):
        guardado = [LEGADO_CATEGORIAS, SEGUNDO, LEGADO_FORMATO]
        self.assertEqual([x['modulo'] for x in texts.valid_blocks(payload(), guardado)],
                         ['para_quien', 'encaje_documentado', 'que_formato_elegir'])
        self.assertEqual(len(texts.publishable_blocks(payload(), {'bloques': guardado})), 3)

    def test_el_arbol_de_amazon_y_el_legado_no_cambian_el_hash(self):
        base = texts.source_hash(payload())
        otro = payload()
        otro['evidencias'] = {**otro['evidencias'], 'genero_amazon': ['Novela > Fantasía > Heroica']}
        otro['legado'] = {'modulos': [], 'evidencias': {}}
        self.assertEqual(texts.source_hash(otro), base)
        # Las categorías de IA ya no están en la entrada: un payload de antes (con «categorias») no tiene el mismo hash.
        antes = payload()
        antes['evidencias'] = {**antes['evidencias'], 'categorias': ['Fantasía']}
        self.assertNotEqual(texts.source_hash(antes), base)

    def test_modulos_sin_categorias_de_ia(self):
        e = {'sinopsis_editorial': 'x' * 400}
        self.assertTrue(texts.MODULES['para_quien'][2](e))
        self.assertFalse(texts.MODULES['encaje_documentado'][2](e))
        self.assertTrue(texts.MODULES['encaje_documentado'][2]({**e, 'genero_amazon': ['Novela > Fantasía']}))


if __name__ == '__main__':
    unittest.main()
