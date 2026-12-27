"""La fecha de referencia del catálogo se calcula una vez por construcción, no en cada página (27/12/2026).

Sin `CATALOGO_HOY` (la carga no lo fija) sale de leer todos los libros: con 31.000 libros y 30.000 páginas de autor y
sello eran unos 9 minutos por construcción, y la carga construye dos o tres veces."""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('build_ancla', ROOT / 'scripts/build-reading-catalogue.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class Contada(list):
    vueltas = 0

    def __iter__(self):
        self.vueltas += 1
        return super().__iter__()


class FechaDeReferencia(unittest.TestCase):
    def setUp(self):
        self.libros = Contada({'id': f'b{n}', 'fecha_actualizacion': f'2026-12-{n:02d}'} for n in range(1, 28))
        self.data = {'libros': self.libros, 'libro_categorias': []}
        for objeto, nombre, valor in ((build, 'HOY', None), (build, 'CATEGORY_INDEX', None), (build, '_POR_LISTA', {}), (build, '_CATALOGUE_CACHE', {})):
            sustituto = patch.object(objeto, nombre, valor)
            sustituto.start()
            self.addCleanup(sustituto.stop)

    def test_en_la_construccion_se_lee_el_catalogo_una_vez(self):
        build.index_categories(self.data)
        self.assertEqual({build.data_anchor(self.libros) for _ in range(50)}, {'2026-12-27'})
        self.assertEqual(self.libros.vueltas, 1)

    def test_los_publicados_no_echan_a_la_lista_entera(self):
        """Autores y sagas la piden de los publicados y las fichas de todos: alternarlas la recalculaba siempre."""
        build.index_categories(self.data)
        with patch.object(build, 'published_books', return_value=Contada(self.libros[:5])) as publicados:
            for _ in range(20):
                self.assertEqual((build.data_anchor(self.libros), build.ancla_publicados(self.data)), ('2026-12-27', '2026-12-05'))
            self.assertLessEqual(self.libros.vueltas, 2)
            self.assertEqual(publicados.call_count, 1)

    def test_fuera_de_la_construccion_sigue_a_los_datos(self):
        self.assertEqual(build.data_anchor(self.libros), '2026-12-27')
        self.libros.append({'id': 'nuevo', 'fecha_actualizacion': '2026-12-31'})
        self.assertEqual(build.data_anchor(self.libros), '2026-12-31')

    def test_el_dia_del_despliegue_manda(self):
        with patch.object(build, 'HOY', '2027-01-02'):
            self.assertEqual(build.data_anchor(self.libros), '2027-01-02')
        self.assertEqual(self.libros.vueltas, 0)


if __name__ == '__main__':
    unittest.main()
