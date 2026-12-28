"""Las sinopsis corren en la carga real (ruta Amazon). Entre el 17/11 y el 29/11 solo las pedía `ingest()`, que esa
ruta no llama: 12.569 libros publicados sin sinopsis."""
import importlib.util
import json
import sys
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_intake_pipeline as pipeline  # noqa: E402
import contrato_libros  # noqa: E402
from contrato_libros import Incumplen, incumplen  # noqa: E402

spec = importlib.util.spec_from_file_location('refresh_sinopsis', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)
HOY = date(2026, 11, 29)
ISBNS = ('9788400000001', '9788400000002')


def libro(isbn, **extra):
    return {'id': f'isbn-{isbn}', 'isbn13': isbn, 'titulo': f'Libro {isbn}', 'estado': 'publicado',
            'fecha_publicacion': '2026-11-20', **extra}


def sin_fuente(libros):
    return {b['id']: f"fuente {b.get('sinopsis_fuente_url')!r}" for b in libros
            if b.get('sinopsis_tipo') == 'extracto_editorial'
            and not str(b.get('sinopsis_fuente_url') or '').startswith('https://')}


def catalogo():
    return {'libros': [libro(i) for i in ISBNS]}


class Regla(unittest.TestCase):
    """`sinopsis_de_respaldo` sin red: `rellenar` simulado."""

    def correr(self, state, parar=lambda: False, pone=ISBNS[:1]):
        cat = catalogo()
        vistos = []

        def rellenar(c, consulta, *_a, **_k):
            for b in c['libros']:
                if parar() or consulta(b['isbn13']) is None:
                    break
                vistos.append(b['isbn13'])
                if b['isbn13'] in pone:
                    b['sinopsis_breve'] = 'x' * 40
            return len(pone)
        with patch.dict(pipeline.os.environ, {'READING_SYNOPSIS_NETWORK': '1'}), \
             patch.object(pipeline, 'consulta_ttl', return_value=lambda isbn: 'html'), \
             patch.object(pipeline.sinopsis_google_books, 'rellenar', rellenar):
            for variable in ('PYTEST_CURRENT_TEST', 'GOOGLE_BOOKS_API_KEY'):
                pipeline.os.environ.pop(variable, None)
            pipeline.sinopsis_de_respaldo(cat, state, {}, HOY, {}, parar=parar)
        return vistos

    def test_el_acierto_tambien_se_anota(self):
        state = {}
        self.correr(state)
        self.assertEqual(state['sinopsis_ttl'], {ISBNS[0]: '2026-12-06'}, f'isbn-{ISBNS[0]}')
        self.assertEqual(state['sinopsis_google'], {ISBNS[0]: '2026-12-06'}, f'isbn-{ISBNS[0]}')

    def test_sin_tiempo_no_se_consulta_ni_se_marca(self):
        state = {}
        self.assertEqual(self.correr(state, parar=lambda: True, pone=()), [])
        self.assertEqual(state['sinopsis_ttl'], {})

    def test_plazo_se_transmite_a_ambas_fuentes_sin_hacer_red(self):
        state, stats, ttl, google = {}, {}, [], []
        with patch.dict(pipeline.os.environ, {'READING_SYNOPSIS_NETWORK': '1', 'GOOGLE_BOOKS_API_KEY': 'fixture'}), \
             patch.object(pipeline, 'consulta_ttl', return_value=lambda isbn: ttl.append(isbn)), \
             patch.object(pipeline.sinopsis_google_books, 'consulta_google', return_value=lambda isbn: google.append(isbn)):
            pipeline.os.environ.pop('PYTEST_CURRENT_TEST', None)
            pipeline.sinopsis_de_respaldo(catalogo(), state, {}, HOY, stats, parar=lambda: True)
        self.assertEqual((ttl, google), ([], []))
        self.assertEqual(state['sinopsis_ttl'], {})
        self.assertEqual(state['sinopsis_google'], {})

    def test_google_sin_tope_de_libros_pero_con_plazo(self):
        """24/12: 120 por carga con ~99 % de acierto dejaba 22.000 fichas sin sinopsis meses; el freno es el plazo."""
        reloj, google, llamada = [0.0], [], {}

        def consulta(isbn):
            google.append(isbn)
            reloj[0] += 400  # 400 s por libro: el tercero ya no cabe en 900 s
            return None

        def rellenar(c, consulta_fn, intentos, hoy, max_libros=120, **k):
            if consulta_fn is consulta:
                llamada['max'] = max_libros
                for b in [libro(f'97884000001{n:02d}') for n in range(5)]:
                    if k['parar']():
                        break
                    consulta_fn(b['isbn13'])
            return 0
        with patch.dict(pipeline.os.environ, {'READING_SYNOPSIS_NETWORK': '1', 'GOOGLE_BOOKS_API_KEY': 'fixture'}), \
             patch.object(pipeline, 'consulta_ttl', return_value=lambda isbn: None), \
             patch.object(pipeline.sinopsis_google_books, 'consulta_google', return_value=consulta), \
             patch.object(pipeline.sinopsis_google_books, 'rellenar', rellenar), \
             patch.object(pipeline.time, 'monotonic', side_effect=lambda: reloj[0]):
            pipeline.os.environ.pop('PYTEST_CURRENT_TEST', None)
            pipeline.sinopsis_de_respaldo(catalogo(), {}, {}, HOY, {})
        self.assertGreaterEqual(llamada['max'], 1000)
        self.assertEqual(len(google), 3)


class Fase(unittest.TestCase):
    def test_publicacion_previa_no_deja_la_fase_sin_consultas(self):
        reloj, vistos = [1000.0], []

        def respaldo(books, state, config, day, stats, parar):
            vistos.append(parar())
            reloj[0] += 10 * 60
            vistos.append(parar())

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            (root / 'data/reading-catalogue.json').write_text(json.dumps(catalogo()), encoding='utf-8')
            with patch.object(refresh, 'ROOT', root), patch.object(refresh, 'sinopsis_de_respaldo', respaldo), \
                 patch.object(refresh.time, 'monotonic', side_effect=lambda: reloj[0]), \
                 patch.object(refresh.publisher.publication, 'limite_del_job', return_value=1000 + 60 * 60):
                refresh.sinopsis_refresh({}, publish=True)
        self.assertEqual(vistos, [False, True])

    def correr(self, publish, completar=True, limite=None, maximo=None):
        llamada = {}

        def respaldo(books, state, config, day, stats, parar):
            llamada.update(config=config, parar=parar())
            state['sinopsis_ttl'] = {ISBNS[1]: '2026-12-06'}
            if completar:
                books['libros'][0].update(sinopsis_breve='Una frase  con espacios.',
                                          sinopsis_fuente_url='https://www.todostuslibros.com/libros/x')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            ruta, estado = root / 'data/reading-catalogue.json', root / 'data/reading-intake-state.json'
            ruta.write_text(json.dumps(catalogo()), encoding='utf-8')
            with patch.object(refresh, 'ROOT', root), patch.object(refresh, 'sinopsis_de_respaldo', respaldo), \
                 patch.object(refresh.publisher.publication, 'limite_del_job', return_value=limite), \
                 patch.object(refresh, 'CATALOGO_MAXIMO', maximo or refresh.CATALOGO_MAXIMO):
                cambio = refresh.sinopsis_refresh({}, publish=publish)
            return cambio, json.loads(ruta.read_text(encoding='utf-8')), estado.exists(), llamada

    def test_escribe_con_solo_sinopsis_nuevas(self):
        cambio, datos, estado, _ = self.correr(True)
        self.assertTrue(cambio and estado)
        self.assertEqual(datos['libros'][0]['sinopsis_breve'], pipeline.tidy_prose('Una frase  con espacios.'))

    def test_escribe_aunque_solo_cambien_los_intentos(self):
        """Sin guardarlos, cada noche repetiría los mismos 1000 libros sin ficha."""
        self.assertTrue(self.correr(True, completar=False)[0])

    def test_ensayo_sondea_pocas_y_no_escribe(self):
        cambio, datos, estado, llamada = self.correr(False)
        self.assertFalse(cambio or estado)
        self.assertEqual(datos, catalogo())
        self.assertEqual(llamada['config']['max_ttl_synopsis'], refresh.SINOPSIS_ENSAYO)

    def test_para_con_tiempo_para_publicar(self):
        self.assertTrue(self.correr(True, limite=time.monotonic() + 60)[3]['parar'])
        self.assertFalse(self.correr(True, limite=time.monotonic() + refresh.RESERVA_PUBLICAR + 60)[3]['parar'])
        self.assertFalse(self.correr(True, limite=None)[3]['parar'])

    def test_no_pasa_del_limite_de_fichero(self):
        cambio, _, estado, llamada = self.correr(True, maximo=1)
        self.assertFalse(cambio or estado or llamada)


class Canal(unittest.TestCase):
    def test_el_contrato_declara_el_libro_que_incumple(self):
        malo = libro(ISBNS[0], sinopsis_tipo='extracto_editorial', sinopsis_fuente_url='http://x')
        with patch.object(contrato_libros, 'RECOGIDOS', None), self.assertRaises(Incumplen) as fallo:
            incumplen('r', sin_fuente([malo, libro(ISBNS[1])]))
        self.assertEqual(list(fallo.exception.libros), [malo['id']])


@unittest.skipUnless(catalogue_store.exists(ROOT / 'data/reading-catalogue.json'), 'sin data/ (checkout parcial)')
class Datos(unittest.TestCase):
    def test_toda_sinopsis_de_respaldo_lleva_fuente_https(self):
        libros = catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']
        incumplen('sinopsis de respaldo con fuente https', sin_fuente(libros))


if __name__ == '__main__':
    unittest.main()
