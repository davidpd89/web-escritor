"""La carga coloca las sinopsis ya recogidas en el mismo viaje que los libros (25/12/2026: 5.058 esperando)."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reading_reanudar_barrido import HOY, PUNTO, RefreshConBarridoVencido, refresh  # noqa: E402
from test_sinopsis_ttl import libro  # noqa: E402

TEXTO = ('Una mujer vuelve al pueblo de su infancia para vender la casa familiar y encuentra las cartas que su madre '
         'nunca envió. Lo que empieza como un trámite se convierte en la reconstrucción de tres vidas.')


class SinopsisGuardadas(unittest.TestCase):
    def colocar(self, almacen, recursos=None):
        """(devuelto, catálogo guardado o None, restauraciones) con el almacén de sinopsis y el catálogo simulados."""
        guardado, restaurado = [], []
        libros = [{**libro('9788400000001', '2026-12-26'), 'id': 'nuevo'},
                  {'id': 'puesta', 'isbn13': '9788400000002', 'sinopsis_breve': 'Ya  puesta', 'sinopsis_completa': 'Ya  puesta'}]
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(refresh, 'ROOT', Path(tmp)), \
             patch.multiple(refresh.catalogue_store, largest_file_bytes=lambda p: 0, load=lambda p: {'libros': libros},
                            save=lambda p, d: guardado.append(d) or True), \
             patch.object(refresh.sinopsis_almacen, 'abrir', **({'return_value': almacen} if isinstance(almacen, dict)
                                                                else {'side_effect': almacen})), \
             patch.object(refresh.recursos_almacen, 'abrir', **({'side_effect': recursos} if isinstance(recursos, Exception)
                                                                else {'return_value': recursos or {}})), \
             patch.object(refresh.git_estado, 'foto', return_value={}), \
             patch.object(refresh.git_estado, 'restaurar', side_effect=lambda *a: restaurado.append(1)):
            n = refresh.sinopsis_guardadas()
        return n, guardado[0]['libros'] if guardado else None, restaurado

    def test_pone_la_que_falta_y_no_toca_la_publicada(self):
        ficha = {'url': 'https://www.todostuslibros.com/x', 'breve': TEXTO, 'completa': TEXTO}
        n, libros, _ = self.colocar({'9788400000001': ficha, '9788400000002': ficha})
        self.assertEqual(n, 1)
        self.assertEqual(libros[0]['sinopsis_completa'], TEXTO)
        self.assertEqual(libros[1]['sinopsis_breve'], 'Ya  puesta')

    def test_sin_ninguna_no_escribe(self):
        self.assertEqual(self.colocar({'9788400000001': '2027-01-24'}), (0, None, []))

    def test_los_recursos_oficiales_van_en_el_mismo_viaje(self):
        ficha = 'https://www.penguinlibros.com/es/x/1-libro-t-9788400000002'
        n, libros, _ = self.colocar({}, {'9788400000002': {'ficha_editorial': ficha, 'mirado': '2026-12-29', 'hasta': '2027-04-01'}})
        self.assertEqual((n, libros[1]['recursos_oficiales'][0]['url']), (1, ficha))
        self.assertNotIn('recursos_oficiales', libros[0])

    def test_unos_recursos_ilegibles_no_estorban_a_las_sinopsis(self):
        ficha = {'url': 'https://www.todostuslibros.com/x', 'breve': TEXTO, 'completa': TEXTO}
        n, _, restaurado = self.colocar({'9788400000001': ficha}, ValueError('JSON roto'))
        self.assertEqual((n, restaurado), (1, []))

    def test_un_almacen_ilegible_no_para_la_carga(self):
        n, libros, restaurado = self.colocar(ValueError('JSON roto'))
        self.assertEqual((n, libros, restaurado), (0, None, [1]))


class OrdenEnLaCarga(RefreshConBarridoVencido):
    """Usa `correr` de la clase madre; sus pruebas no se repiten aquí."""

    def pasos(self, **kw):
        return [c if isinstance(c, str) else c[0] for c in self.correr(**kw)]

    def test_con_libros_nuevos_van_despues_de_las_altas_y_antes_de_montar(self):
        pasos = self.pasos(barrido=HOY)
        self.assertLess(pasos.index('amazon_intake'), pasos.index('sinopsis_guardadas'))
        self.assertLess(pasos.index('sinopsis_guardadas'), pasos.index('assemble'))

    def test_sin_libros_nuevos_las_pone_la_fase_de_siempre(self):
        pasos = self.pasos(barrido=HOY, altas=())
        self.assertNotIn('sinopsis_guardadas', pasos)
        self.assertIn('sinopsis', pasos)

    def test_un_lote_recuperado_tambien_las_lleva(self):
        pasos = self.pasos(barrido=HOY, puntos=[PUNTO])
        self.assertNotIn('amazon_intake', pasos)
        self.assertLess(pasos.index('sinopsis_guardadas'), pasos.index('assemble'))


for _nombre in [n for n in dir(RefreshConBarridoVencido) if n.startswith('test_')]:
    setattr(OrdenEnLaCarga, _nombre, None)
del RefreshConBarridoVencido  # que el cargador no la recoja también en este módulo


if __name__ == '__main__':
    unittest.main()
