"""Lugares de cada libro para el atlas: qué se pregunta, qué se da por comprobado y cómo se junta."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_places_test', ROOT / 'scripts/reading-places.py')
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)
QUE = 'El protagonista encuentra allí el libro que cambia su vida y empieza a buscar a su autor.'


def libro(i, titulo, categoria='Literatura y ficción > Ficción por género', **extra):
    return {'id': i, 'titulo': titulo, 'autores': ['Carlos Ruiz Zafón'], 'estado': 'publicado', 'categorias_amazon': [categoria], **extra}


def lugar(**cambios):
    return {'ciudad': 'Barcelona', 'pais': 'España', 'sitio': 'Els Quatre Gats', 'que': QUE, 'certeza': 'alta', 'fuente': 'https://es.wikipedia.org/wiki/La_sombra_del_viento', **cambios}


class LugaresTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.p = {'slug': 'l1', 'libros': [{'id': 'a', 'titulo': 'La sombra del viento'}, {'id': 'b', 'titulo': 'Otro'}]}

    def test_una_edicion_por_obra_solo_con_lugar_y_sin_repetir(self):
        libros = [libro('a', 'La sombra del viento'), libro('a2', 'La sombra del viento'), libro('b', 'El prisionero del cielo'), libro('c', 'Álgebra lineal', 'Ciencias > Matemáticas')]
        with mock.patch.object(rp, 'rt_ranks', return_value={'b': 3}), mock.patch.object(rp, 'valoraciones', return_value={'d': 900}):
            self.assertEqual([b['id'] for b in rp.libros_pendientes([*libros, libro('d', 'Marina')], set())], ['b', 'd', 'a'])
            self.assertEqual([b['id'] for b in rp.libros_pendientes([{**x, 'slug': x['id']} for x in libros], set(), {'a': 40})], ['a', 'b'])
            self.assertEqual([b['id'] for b in rp.libros_pendientes(libros, set())], ['b', 'a'])
            self.assertEqual([b['id'] for b in rp.libros_pendientes(libros, {'a2'})], ['b'])
            self.assertEqual(rp.libros_pendientes([libro('z', 'Sin página', autorizacion_o_base_uso='Portada tipográfica propia')], set()), [])

    def test_solo_vale_lo_comprobado_con_su_fuente(self):
        malos = [lugar(certeza='media'), lugar(fuente='https://www.amazon.es/dp/1'), lugar(fuente='https://davidportodiaz.com/x'), lugar(fuente='https://es.wikipedia.org'),
                 lugar(pais=''), lugar(que='Sale.')]
        self.assertEqual([x for x in map(rp._lugar, malos) if x], [])
        self.assertEqual(rp._lugar(lugar())['sitio'], 'Els Quatre Gats')
        self.assertNotIn('sitio', rp._lugar(lugar(sitio=None)))

    def test_pide_los_libros_que_falten_y_guarda_los_que_no_tienen_lugar(self):
        self.assertIn('b', rp.validate(self.p, {'libros': [{'id': 'a', 'lugares': []}]})[1][0])
        respuesta = {'slug': 'l1', 'libros': [{'id': 'a', 'lugares': [lugar()]}, {'id': 'b', 'lugares': []}]}

        def chat(prompt, port, wait, follow_up):
            self.assertIn('La sombra del viento', prompt)
            follow_up('```json\n' + json.dumps(respuesta, ensure_ascii=False) + '\n```', 1)
        out = self.dir / 'out'
        self.assertTrue(rp.una_ficha(chat, 1, 1, out, self.dir / 's.json', preparada=self.p))
        self.assertEqual(rp.hechos(out), {'a', 'b'})
        self.assertFalse(rp.tomar_candidata({'slug': 'l2', 'libros': [{'id': 'a'}, {'id': 'c'}]}, out))
        self.assertEqual(rp.copy_valid(self.dir, out), 1)
        self.assertEqual(list(json.loads((self.dir / rp.PUBLISHED).read_text(encoding='utf-8'))['libros']), ['a'])


if __name__ == '__main__':
    unittest.main()
