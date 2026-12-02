"""Libros y sellos vetados (data/reading-vetados.json, 02/12/2026).

David pidió quitar «El camino correcto de la vida» y todo Ediciones Gerbe sin que una carga futura lo vuelva a
publicar ni se pare por ello. La reparación corre en cada carga y los deja en borrador sin precio.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_quarantine as q  # noqa: E402


def libro(**k):
    base = {'id': 'isbn-1', 'titulo': 'Otro libro', 'editorial': 'Anagrama', 'isbn13': '9780000000001',
            'estado': 'publicado', 'formatos_compra': [{'precio_centimos': 1990, 'precio_referencia_centimos': 2190}]}
    base.update(k)
    return base


class Vetados(unittest.TestCase):
    def setUp(self):
        self.vetos = q.cargar_vetos(ROOT)

    def test_fichero_real_carga_los_vetos_pedidos(self):
        self.assertIn('9788409931279', self.vetos['isbn13'])
        self.assertIn(q._clave('El camino correcto de la vida'), self.vetos['titulos'])
        self.assertIn(q._clave('Ediciones Gerbe'), self.vetos['editoriales'])

    def test_coincidencias(self):
        self.assertEqual(q.vetado(libro(isbn13='9788409931279'), self.vetos), 'isbn')
        self.assertEqual(q.vetado(libro(titulo='EL CAMINO CORRECTO DE LA VIDA'), self.vetos), 'titulo')
        self.assertEqual(q.vetado(libro(editorial='Ediciones  GERBE'), self.vetos), 'editorial')

    def test_sin_falsos_positivos(self):
        self.assertIsNone(q.vetado(libro(), self.vetos))
        # Autor «Yoan Molinero Gerbeau» y títulos que solo contienen la frase: no se vetan.
        self.assertIsNone(q.vetado(libro(editorial='Tirant Humanidades', autores=['Yoan Molinero Gerbeau']), self.vetos))
        self.assertIsNone(q.vetado(libro(editorial='Gerbeau Ediciones'), self.vetos))
        self.assertIsNone(q.vetado(libro(titulo='El camino correcto de la vida y otros ensayos'), self.vetos))

    def test_reparacion_retira_y_quita_precios(self):
        libros = [libro(), libro(id='isbn-2', editorial='Ediciones Gerbe')]
        self.assertEqual(q.repair_retire_vetados(libros, ROOT, '2026-12-02'), 1)
        self.assertEqual(libros[0]['estado'], 'publicado')
        self.assertEqual(libros[1]['estado'], 'borrador')
        self.assertEqual(libros[1]['fecha_actualizacion'], '2026-12-02')
        self.assertNotIn('precio_centimos', libros[1]['formatos_compra'][0])
        # Idempotente: la carga siguiente no vuelve a tocarlo.
        self.assertEqual(q.repair_retire_vetados(libros, ROOT, '2026-12-03'), 0)

    def test_sin_fichero_no_veta_nada(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(q.repair_retire_vetados([libro(isbn13='9788409931279')], tmp, 'x'), 0)

    def test_esta_en_las_reparaciones_de_cada_carga(self):
        self.assertIn(q.repair_retire_vetados, q.REPAIRS)

    def test_fichero_bien_formado(self):
        datos = json.loads((ROOT / q.VETADOS).read_text(encoding='utf-8'))
        for isbn in datos['isbn13']:
            self.assertRegex(isbn, r'^97[89]\d{10}$')


if __name__ == '__main__':
    unittest.main()
