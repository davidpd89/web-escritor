"""Reglas de la revisión lectora de 300 libros (25/12/2026): bienestar que no es cocina y teatro de colección.

Sin red y sin construir el catálogo: datos sintéticos."""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_taxonomy as t  # noqa: E402

_spec = importlib.util.spec_from_file_location('build_reading_catalogue_rev300', ROOT / 'scripts' / 'build-reading-catalogue.py')
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)
WEAK = {'id': 'nutricion-y-bienestar'}


def grupo(ids, titulo):
    return m.book_group([{'id': i} for i in ids] + [WEAK], {'titulo': titulo})


class BienestarNoEsCocina(unittest.TestCase):
    def test_autoayuda_religion_psicologia_y_deporte_sin_comida_salen_de_cocina(self):
        self.assertEqual(grupo(['desarrollo-personal'], 'Pausa diaria con yin yoga para principiantes'), 'crecimiento')
        self.assertEqual(grupo(['religion-y-espiritualidad'], 'La Inteligencia Invisible de los Aromas'), 'religion')
        self.assertEqual(grupo(['psicologia'], 'Cáncer con brújula'), 'psicologia')
        self.assertEqual(grupo(['ocio-y-aficiones'], 'Yoga. Ejercicios cuerpo-mente'), 'ocio')

    def test_con_comida_en_el_titulo_sigue_en_cocina(self):
        self.assertEqual(grupo(['familia-y-crianza'], 'Alimentación vegetariana en la infancia'), 'cocina')
        self.assertEqual(grupo(['desarrollo-personal', 'psicologia'], 'Comer puede ser maravilloso'), 'cocina')
        self.assertEqual(grupo(['desarrollo-personal'], 'Estuche La revolución de la glucosa'), 'cocina')

    def test_lo_ambiguo_no_cambia(self):
        # Solo bienestar, divulgación o un tema de ocio suelto: no se adivina.
        self.assertEqual(grupo([], 'Tu piel no está rota'), 'cocina')
        self.assertEqual(grupo(['divulgacion-cientifica'], 'Inmunidad en forma'), 'cocina')
        self.assertEqual(grupo(['tema-ocio-y-tiempo-libre'], '¡Más allá de la menopausia!'), 'cocina')
        self.assertEqual(m.book_group([WEAK, {'id': 'desarrollo-personal'}]), 'cocina')  # sin libro, como antes


def catalogo(*libros):
    cats = [{'id': i, 'slug': i, 'nombre': i, 'tipo': 'genero', 'descripcion': '', 'orden': 1, 'activa': True}
            for i in ('historia', 'ensayo', 'teatro', 'narrativa')]
    rels = [{'libro_id': b['id'], 'categoria_id': c} for b, cs in libros for c in cs]
    return {'categorias': cats, 'libros': [b for b, _ in libros], 'libro_categorias': rels}


def generos(data, ident):
    return {r['categoria_id'] for r in data['libro_categorias'] if r['libro_id'] == ident}


class TeatroDeColeccion(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(t, '_published_verdicts', return_value={'isbn-rev': {'gen': ['historia']}})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_la_coleccion_teatro_gana_a_la_historia_de_la_materia(self):
        data = catalogo(({'id': 'isbn-1', 'titulo': 'El sitio de Breda: 42 (Teatro)'}, ['historia', 'ensayo']),
                        ({'id': 'isbn-2', 'titulo': 'La moza del cántaro (Clásicos | Teatro)'}, ['narrativa']),
                        ({'id': 'isbn-3', 'titulo': 'Historia del teatro español (Teatro)'}, ['historia']),
                        ({'id': 'isbn-4', 'titulo': 'Teatro y sociedad (Historia)'}, ['historia']),
                        ({'id': 'isbn-rev', 'titulo': 'Revisado (Teatro)'}, ['historia']))
        by_book = {b['id']: generos(data, b['id']) for b in data['libros']}
        cambiados = t.repair_theatre_collection(data, by_book)
        self.assertEqual(generos(data, 'isbn-1'), {'teatro'})
        self.assertEqual(generos(data, 'isbn-2'), {'narrativa', 'teatro'})
        self.assertEqual(generos(data, 'isbn-3'), {'historia', 'teatro'})  # el título habla de historia
        self.assertEqual(generos(data, 'isbn-4'), {'historia'})  # «Teatro» no es la colección
        self.assertEqual(generos(data, 'isbn-rev'), {'historia'})  # el veredicto manda
        self.assertEqual(sorted(cambiados), ['isbn-1', 'isbn-2', 'isbn-3'])
        by_book = {b['id']: generos(data, b['id']) for b in data['libros']}
        self.assertEqual(t.repair_theatre_collection(data, by_book), [])  # idempotente

    def test_crea_la_categoria_teatro_si_falta(self):
        data = catalogo(({'id': 'isbn-1', 'titulo': 'La dama boba (Teatro)'}, ['historia']))
        data['categorias'] = [c for c in data['categorias'] if c['id'] != 'teatro']
        t.repair_theatre_collection(data, {'isbn-1': {'historia'}})
        self.assertIn('teatro', {c['id'] for c in data['categorias']})
        self.assertEqual(generos(data, 'isbn-1'), {'teatro'})


if __name__ == '__main__':
    unittest.main()
