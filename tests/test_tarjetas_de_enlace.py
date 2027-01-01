"""Los listados de géneros, semanas y categorías son tarjetas con portadas, no enlaces sueltos (David, 01/01)."""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_builder_tarjetas', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def libro(n, provisional=False):
    b = {'id': f'libro-{n}', 'titulo': f'Libro {n}', 'provisional': provisional}
    return b


class TarjetasDeEnlace(unittest.TestCase):
    def setUp(self):
        self.imagen, self.es_provisional = builder.image, builder.portada_provisional.es_provisional
        builder.image = lambda b, lazy, sizes, clase, alt: f'<img class="{clase}" data-id="{b["id"]}" alt="{alt}">'
        builder.portada_provisional.es_provisional = lambda b: b['provisional']

    def tearDown(self):
        builder.image, builder.portada_provisional.es_provisional = self.imagen, self.es_provisional

    def test_no_repite_portada_entre_tarjetas(self):
        libros = [libro(n) for n in range(5)]
        html = builder.tarjetas_enlace([('/a/', 'A', '5 libros', libros), ('/b/', 'B', '5 libros', libros)])
        ids = re.findall(r'data-id="([^"]+)"', html)
        self.assertEqual(ids, ['libro-0', 'libro-1', 'libro-2', 'libro-3', 'libro-4'])

    def test_no_saca_portadas_provisionales(self):
        html = builder.tarjetas_enlace([('/a/', 'A', '2 libros', [libro(1, True), libro(2)])])
        self.assertEqual(re.findall(r'data-id="([^"]+)"', html), ['libro-2'])

    def test_el_enlace_es_solo_el_nombre(self):
        html = builder.tarjetas_enlace([('/a/?x=1&y=2', 'Terror & humor', '1 libro', [libro(1)])])
        self.assertIn('<a href="/a/?x=1&amp;y=2">Terror &amp; humor</a> <small>1 libro</small>', html)
        self.assertEqual(html.count('<a '), 1)
        self.assertIn('aria-hidden="true"><img', html)

    def test_el_buscador_de_los_indices_las_filtra(self):
        self.assertIn('.bk-fichas > li', (ROOT / 'assets/lista-busca.js').read_text(encoding='utf-8'))
        self.assertIn('.bk-fichas>li[hidden]{display:none;}', (ROOT / 'assets/ficha-perfil.css').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
