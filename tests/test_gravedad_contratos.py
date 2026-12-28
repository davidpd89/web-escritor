"""Un fallo leve de datos no para la carga: el libro sale marcado y se corrige después (David, 28/12)."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tests')]
import contrato_libros  # noqa: E402
import gravedad_contratos as gravedad  # noqa: E402
import reading_quarantine  # noqa: E402

spec = importlib.util.spec_from_file_location('refresh_gravedad', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)

BOOKS = [{'id': f'isbn-978000000000{n}', 'estado': 'publicado', 'titulo': t, 'autores': ['Ana Pérez'], 'autor_ids': ['ana-perez']}
         for n, t in enumerate(('Historia Ficcion', 'EL GRITO DE LA CASA', 'A', 'Un título normal'), 1)]
DATA = {'libros': BOOKS, 'autores': [], 'categorias': [], 'libro_categorias': [], 'colecciones': []}


def fallo(test, regla=None, **libros):
    f = {'test': test, 'tipo': 'fallo', 'texto': 'x ' + ' '.join(libros.values())}
    return {**f, 'regla': regla, 'libros': libros} if regla else f


class Gravedad(unittest.TestCase):
    def test_cada_contrato_grave_existe(self):
        for nombre in gravedad.GRAVES:
            ruta = ROOT / (nombre if nombre.endswith('.py') else f'tests/{nombre}.py')
            self.assertTrue(ruta.is_file(), f'{nombre}: apuntado como grave y no existe; un fallo suyo pasaría por leve')

    def test_solo_paran_los_apuntados_en_cualquiera_de_sus_formas(self):
        for test in ('test_catalogue_index', 'test_catalogue_index.Clase.test_filas', 'setUpClass (test_catalogue_index.Clase)',
                     'tests/test-security-published-csp.py'):
            self.assertTrue(gravedad.es_grave({'test': test}), test)
        for test in ('test_catalogue_index_otro.C.t', 'test_reading_editorial_shouting.C.t', 'scripts/check-copy-tildes.py data',
                     'tests/test-contrato-que-aun-no-existe.py', 'setUpClass (test_reading_author_split.C)'):
            self.assertFalse(gravedad.es_grave({'test': test}), test)


class Marcar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'data').mkdir()

    def marcar(self, *fallos, hoy='2026-12-28'):
        return gravedad.marcar(self.root, fallos, DATA, hoy)

    def test_el_libro_queda_marcado_con_su_regla_y_desaparece_al_corregirse(self):
        tilde = fallo('test_x.C.t', 'tilde', **{BOOKS[0]['id']: 'Ficcion sin tilde'})
        grito = fallo('test_y.C.t', 'mayusculas', **{BOOKS[1]['id']: 'título a gritos'})
        marcados, sin_libro = self.marcar(tilde, grito)
        self.assertEqual({(p['libro'], p['regla']) for p in marcados}, {(BOOKS[0]['id'], 'tilde'), (BOOKS[1]['id'], 'mayusculas')})
        self.assertEqual(sin_libro, [])
        self.assertEqual([p['desde'] for p in self.marcar(tilde, hoy='2026-12-30')[0]], ['2026-12-28'], 'conserva desde cuándo')
        self.assertEqual(self.marcar()[0], [])
        self.assertEqual(gravedad.pendientes(self.root), [])

    def test_sin_nada_que_marcar_no_crea_el_fichero(self):
        self.marcar()
        self.assertFalse((self.root / gravedad.PENDIENTES).exists())

    def test_un_fallo_sin_libro_se_devuelve_aparte(self):
        self.assertEqual([f['test'] for f in self.marcar(fallo('scripts/algo.py'))[1]], ['scripts/algo.py'])


class Apartar(unittest.TestCase):
    def test_solo_se_aparta_lo_que_deja_la_ficha_inservible(self):
        self.assertEqual(list(reading_quarantine.preflagged(BOOKS, {'libros': []})), [BOOKS[2]['id']])

    def test_las_reglas_graves_son_reglas_de_verdad(self):
        import reparar_en_origen
        self.assertLessEqual(set(gravedad.REGLAS_GRAVES), set(reparar_en_origen.REGLAS))


class Carga(unittest.TestCase):
    """La puerta de la carga con un check-reading-data de mentira."""

    def puerta(self, fallos, *extra):
        def correr(orden, cwd=None, env=None, **_):
            self.assertEqual(env.get(gravedad.SIN_TOLERAR), '1', 'la carga ha de volver a contar lo ya marcado')
            Path(orden[orden.index('--fallos') + 1]).write_text(json.dumps(fallos), encoding='utf-8')
            return type('R', (), {'returncode': 1 if fallos else 0})()
        with patch.object(refresh.subprocess, 'run', correr), patch.object(refresh, 'sin_ajenos', lambda f: f):
            return refresh.data_contract_failures(*extra)

    def setUp(self):
        refresh.LEVES.clear()
        self.addCleanup(refresh.LEVES.clear)

    def test_lo_leve_no_para_y_se_guarda_y_lo_grave_para(self):
        leve, grave = fallo('test_x.C.t'), fallo('test_catalogue_index.C.t')
        self.assertEqual(self.puerta([leve]), [])
        self.assertEqual(refresh.LEVES, {'todo': [leve]})
        self.assertEqual(self.puerta([leve, grave]), [grave])

    def test_una_pasada_parcial_no_borra_lo_que_vio_la_entera(self):
        leve = fallo('test_x.C.t')
        self.puerta([leve])
        self.puerta([], '--solo', 'test_catalogue_index.C.t')
        self.assertEqual(refresh.LEVES, {'todo': [leve]})
        self.puerta([])
        self.assertEqual(refresh.LEVES, {'todo': []})


class PuertaDePR(unittest.TestCase):
    """Lo ya publicado y marcado no pone en rojo cada PR; un libro nuevo con el mismo fallo, sí."""

    def test_incumplen_perdona_solo_lo_marcado(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / 'p.json'
            ruta.write_text(json.dumps({'pendientes': [{'libro': 'a', 'regla': 'tilde'}]}), encoding='utf-8')
            entorno = {k: v for k, v in os.environ.items() if k not in (gravedad.SIN_TOLERAR, 'CONTRATO_LIBROS')}
            with patch.object(contrato_libros, 'PENDIENTES', ruta), patch.object(contrato_libros, 'RECOGIDOS', None), \
                    patch.dict(os.environ, entorno, clear=True):
                contrato_libros.incumplen('tilde', {'a': 'mal'})
                for libros, regla in (({'a': 'mal', 'b': 'mal'}, 'tilde'), ({'a': 'mal'}, 'otra')):
                    with self.assertRaises(AssertionError):
                        contrato_libros.incumplen(regla, libros)
                with patch.dict(os.environ, {gravedad.SIN_TOLERAR: '1'}), self.assertRaises(AssertionError):
                    contrato_libros.incumplen('tilde', {'a': 'mal'})


if __name__ == '__main__':
    unittest.main()
