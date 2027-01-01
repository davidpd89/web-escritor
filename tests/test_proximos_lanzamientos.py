"""Próximos lanzamientos de un género: qué es nuevo, qué saga sigue y qué es solo una edición más."""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('catalogo_lanzamientos', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
GENERO = {'ruta': ('novela', 'misterio-y-thriller')}


def libro(i, titulo, fecha, autor='Ana Mar', **extra):
    return {'id': i, 'titulo': titulo, 'autores': [autor], 'estado': 'publicado', 'fecha_publicacion': fecha, 'idioma': 'es', 'isbn13': '9788412345674', **extra}


class LanzamientosTest(unittest.TestCase):
    def reparte(self, libros, votos=None, saga=None):
        with mock.patch.object(m, 'amazon_genres', return_value=[{'ruta': GENERO['ruta']}]), mock.patch.object(m, 'audit_ratings', return_value=votos or {}), \
                mock.patch.object(m, 'saga_of', side_effect=lambda _d, b: (saga or {}).get(b['id'])), \
                mock.patch.object(m, 'author_records', return_value=[{'nombre': 'Agatha Christie', 'fallecimiento': '1976-01-12'}]):
            nuevos, sagas, otra = m.launch_books({}, libros, GENERO, '2026-12-27')
        return [b['id'] for b in nuevos], sagas, [b['id'] for b in otra]

    def test_nuevo_reedicion_y_fuera_de_plazo(self):
        libros = [libro('viejo', 'La niebla', '2020-01-01'), libro('bolsillo', 'La niebla', '2027-01-10'), libro('nuevo', 'El faro', '2027-01-08'),
                  libro('repetido', 'El faro', '2027-01-20'), libro('clasico', 'Muerte en el Nilo', '2027-01-09', 'Agatha Christie'), libro('conocido', 'La asistenta', '2027-01-09'),
                  libro('limitada', 'Otro (edición limitada)', '2027-01-09'), libro('lejos', 'Verano', '2027-08-01'), libro('sin-dia', 'Mes', '2027-01'), libro('hoy', 'Hoy', '2026-12-27')]
        nuevos, _, otra = self.reparte(libros, votos={'conocido': (4.5, 9000), 'nuevo': (5.0, 1)})
        self.assertEqual((nuevos, sorted(otra)), (['nuevo'], ['bolsillo', 'clasico', 'conocido', 'limitada']))

    def test_solo_ediciones_de_espana(self):
        libros = [libro('aqui', 'El faro', '2027-01-20'), libro('mexico', 'El faro', '2027-01-08', isbn13='9786073912345'), libro('ingles', 'Otro', '2027-01-08', isbn13='9781234567897')]
        self.assertEqual(self.reparte(libros)[0], ['aqui'])

    def test_la_saga_sigue_solo_si_la_entrega_es_nueva(self):
        uno, tres, dos = libro('uno', 'Uno', '2024-01-01'), libro('tres', 'Tres', '2027-01-08'), libro('dos', 'Dos, tapa dura', '2027-01-08')
        entregas = [(1, [uno]), (2, [libro('dos-kindle', 'Dos', '2025-01-01'), dos]), (3, [tres])]
        _, sagas, otra = self.reparte([uno, tres, dos], saga={'uno': ('Mar', entregas, 0), 'dos': ('Mar', entregas, 1), 'tres': ('Mar', entregas, 2)})
        self.assertEqual(([(b['id'], why) for b, why in sagas], otra), ([('tres', 'Libro 3 de «Mar»')], ['dos']))


if __name__ == '__main__':
    unittest.main()
