"""El reparto recíproco de afines solo se paga cuando hace falta (28/12/2026).

Calcula los afines de TODO el catálogo antes de pintar la primera ficha. Siete contratos que pintan unas pocas lo
pagaban entero, algunos dos veces por carga (de 4 a 9 min cada uno). Aquí: una prueba que carga el catálogo real dice
si lo necesita, y el modo ligero no lo calcula. Solo código: no recorre libros.
"""
import ast
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CATALOGO_REAL = 'data/reading-catalogue.json'

spec = importlib.util.spec_from_file_location('build_reading_catalogue_reparto', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def sin_decidir(texto):
    """Líneas que llaman a index_categories sin `reparto=`."""
    return [n.lineno for n in ast.walk(ast.parse(texto)) if isinstance(n, ast.Call)
            and getattr(n.func, 'attr', getattr(n.func, 'id', '')) == 'index_categories'
            and not any(k.arg == 'reparto' for k in n.keywords)]


class RepartoExplicito(unittest.TestCase):
    def test_quien_carga_el_catalogo_real_dice_si_necesita_el_reparto(self):
        malos = {}
        for f in sorted((ROOT / 'tests').glob('test*.py')):
            texto = f.read_text(encoding='utf-8')
            if CATALOGO_REAL in texto and 'index_categories(' in texto and f.name != Path(__file__).name:
                lineas = sin_decidir(texto)
                if lineas:
                    malos[f.name] = lineas
        self.assertEqual(malos, {}, 'index_categories sin `reparto=`: False si pinta unas pocas fichas (minutos), '
                                    'True solo si comprueba el reparto de afines')

    def test_el_detector_ve_la_llamada_sin_decidir(self):
        self.assertEqual(sin_decidir('b.index_categories(d)\nb.index_categories(d, reparto=False)\n'), [1])

    def test_la_web_se_pinta_con_el_reparto(self):
        texto = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        prepara = next(n for n in ast.parse(texto).body if isinstance(n, ast.FunctionDef) and n.name == 'preparar_estado')
        llamadas = [n for n in ast.walk(prepara) if isinstance(n, ast.Call) and getattr(n.func, 'id', '') == 'index_categories']
        self.assertEqual(len(llamadas), 1)
        self.assertFalse([k for k in llamadas[0].keywords if k.arg == 'reparto'])


class ModoLigero(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, builder, 'CATEGORY_INDEX', builder.CATEGORY_INDEX)
        self.addCleanup(setattr, builder, 'REPARTO', builder.REPARTO)
        self.data = {'categorias': [], 'libros': [], 'libro_categorias': []}
        self.libro = {'id': 'a'}

    def afines(self, reparto):
        builder.index_categories(self.data, reparto=reparto)
        with mock.patch.object(builder, 'related_reciprocal', return_value={'a': 'repartidos'}) as todos, \
                mock.patch.object(builder, '_related_base', return_value='propios'):
            return builder.related_final(self.data, self.libro, {}), todos.called

    def test_sin_reparto_no_se_calcula_el_catalogo_entero(self):
        self.assertEqual(self.afines(False), ('propios', False))
        with mock.patch.object(builder, 'pilot_blocks', side_effect=AssertionError('eligió el piloto')):
            self.assertEqual(builder.isbn_facts_block(self.data, self.libro), '')

    def test_con_reparto_sale_el_reciproco(self):
        self.assertEqual(self.afines(True), ('repartidos', True))
        builder.index_categories(self.data)
        self.assertTrue(builder.REPARTO)


if __name__ == '__main__':
    unittest.main()
