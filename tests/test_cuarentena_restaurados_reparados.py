"""Lo que la cuarentena devuelve a su versión publicada también pasa por las reparaciones (19/12/2026).

Origen: «Cherry Baby (Spanish Edition)» (isbn-9786073872300) y «Losing Hope (Spanish edition): Buscando la redención»
(isbn-9781668270493) seguían publicados con la etiqueta: la versión nueva (ya reparada) se apartaba por otro motivo e
isolate() restauraba la publicada, que no había pasado por REPAIRS. Si el restaurado reparado no valida, se queda como
estaba: nunca tumba el lote.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_quarantine as q  # noqa: E402


def libro(i, titulo, **k):
    return {'id': i, 'titulo': titulo, 'estado': 'publicado', 'isbn13': i.removeprefix('isbn-'), **k}


CHERRY = libro('isbn-9786073872300', 'Cherry Baby (Spanish Edition)')
LOSING = libro('isbn-9781668270493', 'Losing Hope (Spanish edition): Buscando la redención')
OTRO = libro('isbn-9788400000000', 'Otro (Spanish Edition)')


def apartado(b):
    return {'libro': dict(b, titulo=b['titulo'] + ' nuevo'), 'categorias': [], 'motivo': 'x', 'causa': 'x'}


class RestauradosReparados(unittest.TestCase):
    def setUp(self):
        self.validate = mock.patch.object(q.build, 'validate', lambda data, root: None)
        self.validate.start()
        self.addCleanup(self.validate.stop)

    def test_el_restaurado_sale_reparado(self):
        clean = {'libros': [dict(CHERRY), dict(LOSING), dict(OTRO)], 'libro_categorias': []}
        published = {'libros': [CHERRY, LOSING, OTRO]}
        with mock.patch.object(q, 'REPAIRS', (q.repair_normalizar,)):
            cambiados = q.repair_restored(clean, [apartado(CHERRY), apartado(LOSING)], published, ROOT, '2026-12-19')
        self.assertEqual(sorted(cambiados), sorted([CHERRY['id'], LOSING['id']]))
        titulos = [b['titulo'] for b in clean['libros']]
        self.assertEqual(titulos[:2], ['Cherry Baby', 'Losing Hope: Buscando la redención'])
        self.assertEqual(titulos[2], OTRO['titulo'], 'lo no restaurado no se toca aquí (ya pasó por REPAIRS)')

    def test_el_restaurado_limpio_que_repite_otra_edicion_se_reune(self):
        # 20/12, carga 50558766153: «Cherry Baby» sin la etiqueta es la misma obra que la edición española publicada
        # (no restaurada); sin mirar todo el catálogo, validate daba «obra duplicada» y el restaurado seguía sucio.
        espanola = libro('isbn-9788491299837', 'Cherry Baby', autores=['Anna Todd'])
        cherry = dict(CHERRY, autores=['Anna Todd'])
        clean = {'libros': [dict(cherry), dict(espanola)], 'libro_categorias': []}
        with mock.patch.object(q, 'REPAIRS', (q.repair_normalizar, q.repair_reunir_ediciones)):
            cambiados = q.repair_restored(clean, [apartado(cherry)], {'libros': [cherry, espanola]}, ROOT, '2026-12-20')
        self.assertEqual(cambiados, [CHERRY['id']])
        self.assertEqual([(b['titulo'], b['estado']) for b in clean['libros']],
                         [('Cherry Baby', 'borrador'), ('Cherry Baby', 'publicado')], 'queda la edición española')

    def test_si_no_valida_se_queda_como_estaba(self):
        clean = {'libros': [dict(CHERRY)], 'libro_categorias': []}

        def falla(data, root):
            raise q.build.ValidationError('choca')
        with (mock.patch.object(q, 'REPAIRS', (q.repair_normalizar,)), mock.patch.object(q.build, 'validate', falla)):
            self.assertEqual(q.repair_restored(clean, [apartado(CHERRY)], {'libros': [CHERRY]}, ROOT, 'x'), [])
        self.assertEqual(clean['libros'][0]['titulo'], CHERRY['titulo'])

    def test_retirado_o_distinto_de_lo_publicado_no_cuenta(self):
        retirado = dict(CHERRY, estado='borrador')
        clean = {'libros': [retirado], 'libro_categorias': []}
        llamadas = []
        with mock.patch.object(q, 'REPAIRS', (lambda books, root, today: llamadas.append(books),)):
            self.assertEqual(q.repair_restored(clean, [apartado(CHERRY)], {'libros': [CHERRY]}, ROOT, 'x'), [])
        self.assertEqual(llamadas, [])

    def test_apply_lo_llama_tras_isolate(self):
        import inspect
        fuente = inspect.getsource(q.apply)
        self.assertLess(fuente.index('isolate('), fuente.index('repair_restored('))

    def test_el_senalado_por_un_contrato_vuelve_tal_cual_se_publico(self):
        # 25/12, run 51759032633: restaurar y volver a reparar repetía el fallo en cada vuelta y tumbaba la carga.
        clean = {'libros': [dict(CHERRY)]}
        with mock.patch.object(q, 'validar_sin_presentar'):
            self.assertEqual(q.repair_restored(clean, [apartado(CHERRY)], {'libros': [CHERRY]}, ROOT, 'x', {CHERRY['id']: 'contrato'}), [])
        self.assertEqual(clean['libros'], [CHERRY])


if __name__ == '__main__':
    unittest.main()
