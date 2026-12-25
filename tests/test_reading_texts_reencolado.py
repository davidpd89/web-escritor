"""El marcado limpiable y los descartes ya reparados no consumen lotes indefinidamente."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('rt_reencolado', ROOT / 'scripts/reading-texts.py')
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


class ReencoladoTest(unittest.TestCase):
    def setUp(self):
        self.payload = {'id': 'libro', 'familia': 'residual', 'afines_ids': {},
                        'modulos_permitidos': [{'modulo': 'para_quien'}],
                        'evidencias': {'titulo': 'Libro', 'autores': [], 'categorias': ['adultos'],
                                       'sinopsis_editorial': 'Un relato sobre un viaje y sus consecuencias.'}}
        self.block = {'modulo': 'para_quien', 'evidencias': ['categorias', 'sinopsis_editorial'],
                      'texto': 'Para lectores adultos que buscan una historia sobre decisiones personales. El viaje avanza hacia sus consecuencias, así que encaja con quien prefiere tramas de causa y efecto (no solo en Kindle).'}

    def record(self, block, errors):
        return {'id': 'libro', 'bloques': [block], 'version': rt.VERSION,
                'fuente_hash': rt.source_hash(self.payload), 'descartados': errors}

    def pending(self, out):
        book = {'id': 'libro', 'fecha_publicacion': '', 'sinopsis_breve': 'Una historia.'}
        with mock.patch.object(rt, 'published', return_value=[book]), \
             mock.patch.object(rt, 'payload', return_value=self.payload), \
             mock.patch.object(rt.catalogue, 'index_categories'), \
             mock.patch.object(rt.catalogue, 'amazon_destination', return_value=None):
            return rt.pending({}, out=out)

    def test_marcado_seguro_no_reencola_pero_irreparable_si(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            dirty = {**self.block, 'texto': self.block['texto'].replace('Kindle', '【entity-Kindle¦canonical_name=Kindle】')}
            rt.write_json(out / 'libro.json', self.record(dirty, []))
            self.assertEqual(self.pending(out), [])
            dirty['texto'] += ' Ver afines_catalogo.'
            rt.write_json(out / 'libro.json', self.record(dirty, []))
            self.assertEqual(len(self.pending(out)), 1)

    def test_reparacion_sin_mas_bloques_borra_descartes_y_sale_de_cola(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rt.write_json(out / 'libro.json', self.record(self.block, ['para_quien: repite otro bloque']))
            self.assertEqual(len(self.pending(out)), 1)
            rows = [{'id': 'libro', 'bloques': [self.block]}]
            self.assertEqual(rt.save_results([self.payload], rows, {}, out=out), (1, 0))
            self.assertEqual(rt.read_json(out / 'libro.json')['descartados'], [])
            self.assertEqual(self.pending(out), [])
            self.assertEqual(rt.save_results([self.payload], rows, {}, out=out), (0, 1))


if __name__ == '__main__':
    unittest.main()
