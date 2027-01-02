"""24/12: el cálculo de pendientes de los textos no guardaba nada hasta acabar. Con el equipo lento pasaba de 30 min, el
bucle lo mataba por no escribir y la tanda siguiente empezaba de cero: ninguna IA guardó una ficha en cuatro horas.
Libros inventados: nada del catálogo real.
"""
import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_texts_tramos', ROOT / 'scripts/reading-texts.py')
texts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(texts)

BOOKS = [{'id': f'sint-{i}', 'estado': 'publicado', 'titulo': f'Libro {i}', 'fecha_publicacion': f'2026-01-{i + 1:02d}', 'sinopsis_breve': 'Una historia.'} for i in range(6)]


class PendientesPorTramos(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.out = Path(d.name)
        self.pedidos = []
        self.muere_en = None

        def payload(_data, b, **_):
            if b['id'] == self.muere_en:
                raise KeyboardInterrupt  # el bucle mata al hijo
            self.pedidos.append(b['id'])
            return {'modulos_permitidos': [{'modulo': 'para_quien'}], 'id': b['id']}
        for p in (mock.patch.object(texts, 'payload', payload), mock.patch.object(texts, 'source_hash', lambda p: p['id']),
                  mock.patch.object(texts, 'published', lambda data: BOOKS), mock.patch.object(texts, 'pending_key', lambda data: 'clave'),
                  mock.patch.object(texts.catalogue, 'index_categories', lambda data: None),
                  mock.patch.object(texts.catalogue, 'amazon_destination', lambda b: ''),
                  mock.patch.object(texts, 'PENDING_SAVE_S', 0)):
            p.start()
            self.addCleanup(p.stop)

    def pending(self):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            rows = texts.pending({}, out=self.out)
        return [b['id'] for b in rows], salida.getvalue()

    def test_books_without_a_page_do_not_take_turns(self):
        """26/12: una de cada cuatro fichas escritas era de un libro sin página. Los autopublicados sí la tienen (02/01)."""
        libros = [dict(b) for b in BOOKS]
        libros[1]['autopublicado'] = True
        libros[2]['autorizacion_o_base_uso'] = 'Portada tipográfica propia'
        libros[3].update(autorizacion_o_base_uso='Portada tipográfica propia', portada_sustituida='2026-12-26')
        with mock.patch.object(texts, 'published', lambda data: libros):
            rows, _ = self.pending()
        self.assertEqual(sorted(rows), ['sint-0', 'sint-1', 'sint-3', 'sint-4', 'sint-5'])

    def test_a_killed_run_leaves_its_work_for_the_next_one(self):
        self.muere_en = 'sint-4'
        with self.assertRaises(KeyboardInterrupt), contextlib.redirect_stdout(io.StringIO()):
            texts.pending({}, out=self.out)
        self.assertFalse(texts.load_pending_cache(self.out, 'clave')[2])  # a medias: no exime de terminarla
        self.muere_en, self.pedidos = None, []
        rows, _ = self.pending()
        self.assertEqual(self.pedidos, ['sint-4', 'sint-5'])
        self.assertEqual(len(rows), 6)
        self.assertTrue(texts.load_pending_cache(self.out, 'clave')[2])

    def test_it_says_it_is_alive_while_it_computes(self):
        self.assertIn('calculando pendientes: 3 de 6 libros', self.pending()[1])

    def test_a_finished_cache_is_read_without_computing_or_saying_anything(self):
        self.pending()
        self.pedidos = []
        self.assertEqual(self.pending()[1], '')
        self.assertEqual(self.pedidos, [])


if __name__ == '__main__':
    unittest.main()
