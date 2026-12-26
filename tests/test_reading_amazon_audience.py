"""El público infantil sale de la mayoría de ramas de Amazon y no se pierde en el corte a tres materias.

Origen (25/11): «Narnia: El sobrino del mago» (Harperkids) salió como terror. Amazon lo tiene en siete ramas
infantiles y tres de adultos; «Infantil», el nodo más general, quedaba fuera del corte a tres materias y, sin
público infantil, nadie retiraba el terror de «Libros infantiles de fantasmas».
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_listados_aplicar as aplicar  # noqa: E402
import campos_ficha_amazon  # noqa: E402
import catalogo_amazon as ca  # noqa: E402
import reading_amazon_market as market  # noqa: E402
import reading_taxonomy as tax  # noqa: E402

TOP = {'displayName': 'Categorías', 'contextFreeName': 'Libros', 'ancestor': {'displayName': 'Libros', 'contextFreeName': 'Libros'}}
KIDS = {'displayName': 'Infantil', 'contextFreeName': 'Libros para niños', 'ancestor': TOP}
YOUTH = {'displayName': 'Juvenil', 'contextFreeName': 'Libros juveniles', 'ancestor': TOP}
ADULT = {'displayName': 'Literatura y ficción', 'contextFreeName': 'Literatura y ficción', 'ancestor': TOP}
STORE = {'displayName': 'Special Features Stores', 'contextFreeName': 'Special Features Stores',
         'ancestor': {'displayName': 'Self Service', 'contextFreeName': 'Self Service'}}


def branch(name, root):
    return {'displayName': name, 'contextFreeName': name, 'ancestor': root}


def item(*nodes, asin='B000000001'):
    return {'asin': asin, 'browseNodeInfo': {'browseNodes': list(nodes)}}


NARNIA = item(*[branch('Libros infantiles de fantasmas', KIDS)] + [branch(f'Fantasía infantil {i}', KIDS) for i in range(6)]
              + [branch('Fantasía', ADULT), branch('Clásicos', ADULT), branch('Aventuras', ADULT)])


class NodeAudienceTests(unittest.TestCase):
    def test_majority_of_branches_decides(self):
        self.assertEqual(tax.node_audience(NARNIA), 'infantil')
        self.assertEqual(tax.node_audience(item(branch('Cuentos', KIDS))), 'infantil')
        # Un nodo infantil suelto frente a uno de adultos no basta; dos de adultos frente a uno mandan.
        self.assertIsNone(tax.node_audience(item(branch('Cuentos', KIDS), branch('Novela', ADULT))))
        self.assertEqual(tax.node_audience(item(branch('Cuentos', KIDS), branch('Novela', ADULT), branch('Terror', ADULT))), 'otro')
        # «Juvenil» no es infantil: «Historias de miedo» de raíz juvenil se queda con su terror.
        self.assertEqual(tax.node_audience(item(branch('Terror juvenil', YOUTH), branch('Miedo', YOUTH))), 'otro')

    def test_la_rama_repetida_en_la_raiz_no_vota(self):
        # 26/12: Geronimo Stilton («Infantil > Humor» + dos nombres largos en la raíz) salía como «otro» y sin materia.
        largas = [branch('x', TOP) | {'displayName': n, 'contextFreeName': n} for n in
                  ('Libros de humor para niños', 'Literatura y ficción para niños')]
        stilton = item(branch('Humor', KIDS), *largas)
        self.assertEqual(tax.node_audience(stilton), 'infantil')
        self.assertEqual(ca.record_subjects(stilton, ['Infantil']), ['Infantil'])
        # El shōnen está también en «Infantil > Cómics» y lleva «Manga para niños», y no por eso es infantil.
        naruto = item(branch('Manga', KIDS), branch('Ficción', KIDS), branch('Shōnen', ADULT),
                      TOP | {'displayName': 'Manga para niños', 'contextFreeName': 'Manga para niños', 'ancestor': TOP})
        self.assertEqual(tax.node_audience(naruto), 'otro')
        # A veces solo lo dice el título («One Piece nº 06 (3 en 1) (Manga Shonen)»); el Kodomo sí es infantil.
        solo = item(branch('Manga', KIDS))
        for sello, publico in (('Shonen', 'otro'), ('Kodomo', 'infantil')):
            titulo = {'itemInfo': {'title': {'displayValue': f'One Piece nº 06 (Manga {sello})'}}}
            self.assertEqual(tax.node_audience(solo | titulo), publico)

    def test_la_rama_universitaria_y_el_sello_infantil_dan_materia(self):
        uni = 'Libros universitarios y de estudios superiores > Negocios y finanzas > Emprendimiento'
        self.assertEqual(ca.materia_de_estudio([uni], 'AGUILAR'), ['Economía'])
        self.assertEqual(ca.materia_de_estudio(['Libros de texto'], 'BEASCOA'), ['Infantil'])
        self.assertEqual(ca.materia_de_estudio(['Libros de texto'], 'PLAZA & JANES'), [])
        self.assertEqual(ca.materia_de_estudio([], 'BEASCOA'), [])

    def test_store_branches_and_bad_shapes_do_not_count(self):
        self.assertEqual(tax.node_audience(item(branch('Cuentos', KIDS), branch('Ofertas', STORE), branch('Uuid', STORE))), 'infantil')
        for bad in (None, {}, {'browseNodeInfo': None}, {'browseNodeInfo': {'browseNodes': 'x'}}, item('x', None)):
            self.assertIsNone(tax.node_audience(bad))


class RecordSubjectsTests(unittest.TestCase):
    def test_infantil_survives_the_cut(self):
        out = ca.record_subjects(NARNIA, ['Terror', 'Fantasía', 'Clásicos', 'Aventuras'])
        self.assertEqual(out, ['Infantil', 'Terror', 'Fantasía', 'Clásicos'])
        out = ca.record_subjects(NARNIA, ['Terror', 'Fantasía', 'Clásicos', 'Aventuras', 'Infantil'])
        self.assertEqual(out, ['Terror', 'Fantasía', 'Clásicos', 'Infantil'])

    def test_adult_majority_drops_stray_infantil(self):
        adult = item(branch('Cuentos', KIDS), branch('Novela', ADULT), branch('Terror', ADULT))
        self.assertEqual(ca.record_subjects(adult, ['Terror', 'Infantil', 'Novela juvenil']), ['Terror', 'Novela juvenil'])

    def test_adult_topics_inside_kids_branches_are_ignored(self):
        kids = item(branch('Vida familiar', KIDS), branch('Emociones y sentimientos', KIDS))
        subjects = ca.node_subjects(kids)
        self.assertNotIn('Familia y crianza', subjects)
        self.assertNotIn('Autoayuda', subjects)
        self.assertIn('Infantil', subjects)
        self.assertIn('Familia y crianza', ca.node_subjects(item(branch('Vida familiar', ADULT))))


class RutasDeLaApiTests(unittest.TestCase):
    """25/12/2026: el barrido de precios ya recibía los nodos de cada libro y no guardaba sus categorías."""

    def test_mismas_rutas_que_las_migas_y_sin_tiendas(self):
        # Respuesta real de «El Dordo-Dordo»: departamentos bajo «Categorías» y tiendas bajo «Self Service».
        desarrollo = branch('Desarrollo y cuestiones personales y sociales', KIDS)
        real = item(branch('Amistad', branch('Amistad, situaciones sociales y vida escolar', desarrollo)), desarrollo,
                    branch('Animales y mascotas', KIDS), branch('Libros físicos', STORE))
        self.assertEqual(aplicar.rutas_de_nodos(real), [
            'Infantil > Desarrollo y cuestiones personales y sociales > Amistad, situaciones sociales y vida escolar > Amistad',
            'Infantil > Animales y mascotas'])
        for malo in (None, {}, {'browseNodeInfo': None}, {'browseNodeInfo': {'browseNodes': 'x'}}, item('x', None), item(TOP)):
            self.assertEqual(aplicar.rutas_de_nodos(malo), [])

    def test_solo_la_edicion_impresa_del_libro(self):
        book = {'id': 'x', 'formatos_compra': [{'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/B000000001'}]}
        payload = {'itemsResult': {'items': [item(branch('Poesía', ADULT)), item(branch('Terror', ADULT), asin='B000000009')]}}
        self.assertEqual(market.item_routes(book, payload), ['Literatura y ficción > Poesía'])

    def test_las_fuentes_suman_y_no_se_pisan(self):
        api, listado = ['A > B > C', 'D'], ['A > B', 'E > F']
        book = {'id': 'x', 'categorias_amazon': aplicar.unir_rutas(api)}
        self.assertEqual(aplicar.aplicar_categorias(book, {'categorias_amazon': listado}), {'categorias'})
        self.assertEqual(book['categorias_amazon'], ['A > B > C', 'E > F', 'D'])
        self.assertEqual(aplicar.aplicar_categorias(book, {'categorias_amazon': listado}), set(), 'la segunda noche no cambia nada')
        self.assertEqual(aplicar.unir_rutas(book['categorias_amazon'], api), book['categorias_amazon'])


class PersonasDeLaApiTests(unittest.TestCase):
    def test_traductor_e_ilustrador_con_forma_de_persona(self):
        """Respuesta real (25/12/2026): ilustrador, autor repetido y la editorial puesta de traductora."""
        book = {'id': 'x', 'autores': ['Rhiannon Fielding'],
                'formatos_compra': [{'formato': 'tapa-dura', 'url': 'https://www.amazon.es/dp/B000000001'}]}
        gente = [('Fielding, Rhiannon', 'author'), ('Chatterton, Chris', 'illustrator'), ('Fielding, Rhiannon', 'illustrator'),
                 ('Penguin Random House Grupo Editorial, S.A.U.', 'translator'), ('Traducciones Imposibles, S.L.', 'translator'),
                 ('Equipo', 'translator'), ('Sáenz de Heredia, Ana', 'translator'), ('Sáenz de Heredia, Ana', 'translator')]
        uno = {'asin': 'B000000001', 'itemInfo': {'byLineInfo': {'contributors': [{'name': n, 'roleType': r} for n, r in gente]}}}
        kindle = {'asin': 'B0KINDLE01', 'itemInfo': {'byLineInfo': {'contributors': [{'name': 'Otra, Persona', 'roleType': 'translator'}]}}}
        salida = market.item_people(book, {'itemsResult': {'items': [uno, kindle]}}, '2026-12-25')
        self.assertEqual({k: v[0] for k, v in salida.items()}, {'ilustradores': ['Chris Chatterton'], 'traductores': ['Ana Sáenz de Heredia']})
        libro = {'autores': book['autores'], 'traductores': salida['traductores'][0], 'traductores_fuente': salida['traductores'][1]}
        self.assertEqual(campos_ficha_amazon.campos_invalidos(libro), [])
        self.assertEqual(campos_ficha_amazon.personas_con_fuente(libro, 'traductores'), ['Ana Sáenz de Heredia'])
        for malo in (None, {}, {'itemsResult': {'items': [{'asin': 'B000000001', 'itemInfo': None}]}}):
            self.assertEqual(market.item_people(book, malo, '2026-12-25'), {})


class PublishedBooksTests(unittest.TestCase):
    def test_price_sweep_marks_children_audience(self):
        book = {'id': 'narnia', 'formatos_compra': [{'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/B000000001'}]}
        payload = {'itemsResult': {'items': [NARNIA]}}
        self.assertIn('B000000001', market.price_asins(book))
        self.assertEqual(market.item_audience(book, payload), 'infantil')
        adult = {'itemsResult': {'items': [item(branch('Novela', ADULT))]}}
        self.assertEqual(market.item_audience(book, adult), 'otro')  # prueba en contra: borra la marca
        self.assertIsNone(market.item_audience(book, {'itemsResult': {'items': [item(branch('Ofertas', STORE))]}}))
        self.assertIsNone(market.item_audience(book, {'itemsResult': {'items': []}}))

    def test_listed_children_book_loses_terror(self):
        data = {'categorias': [{'id': c, 'slug': c, 'nombre': c, 'tipo': 'genero', 'orden': 1, 'activa': True}
                               for c in ('infantil', 'terror', 'fantasia', 'adultos')],
                'libros': [{'id': 'narnia', 'titulo': 'Narnia: El sobrino del mago', 'editorial': 'Harper', 'estado': 'publicado',
                            'publico_amazon': 'infantil'},
                           {'id': 'adulto', 'titulo': 'Cementerio', 'editorial': 'Harper', 'estado': 'publicado',
                            'publico_amazon': 'infantil'},
                           {'id': 'pegado', 'titulo': 'Monstruos', 'editorial': 'Kilikids', 'estado': 'publicado'}],
                'libro_categorias': [{'libro_id': 'narnia', 'categoria_id': 'terror'}, {'libro_id': 'narnia', 'categoria_id': 'fantasia'},
                                     {'libro_id': 'adulto', 'categoria_id': 'terror'}, {'libro_id': 'adulto', 'categoria_id': 'adultos'},
                                     {'libro_id': 'pegado', 'categoria_id': 'terror'}]}
        tax.repair_classification(data)
        cats = lambda b: {r['categoria_id'] for r in data['libro_categorias'] if r['libro_id'] == b}  # noqa: E731
        self.assertEqual(cats('narnia'), {'infantil', 'fantasia'})
        self.assertEqual(cats('adulto'), {'terror', 'adultos'})
        self.assertEqual(cats('pegado'), {'infantil'})


if __name__ == '__main__':
    unittest.main()
