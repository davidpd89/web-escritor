"""Sinopsis de Amazon sin navegador (scripts/amazon_sinopsis_plana.py): qué lee, cuándo para y cómo llega al catálogo."""
import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import amazon_sinopsis_plana as plana  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_amazon_market import SINOPSIS_V  # noqa: E402
from test_reading_amazon_audit import DESCRIPTION  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def libro(n=0, **extra):
    isbn = ['9788498382372', '9788408331148', '9788466388528'][n]
    return {'id': f'isbn-{isbn}', 'isbn13': isbn, 'titulo': 'Coraline', 'estado': 'publicado',
            'fecha_publicacion': f'2026-12-{20 + n}', **extra}


def pagina(titulo='Coraline', cuerpo=DESCRIPTION):
    return f'<span id="productTitle"> {titulo} </span><img id="landingImage">' + cuerpo


class LecturaTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ruta = Path(tmp.name) / 'sinopsis.json'

    def test_lee_y_guarda_la_sinopsis(self):
        cuenta = plana.leer([libro()], fetch=lambda url: pagina(), ruta=self.ruta)
        self.assertEqual(cuenta['con sinopsis'], 1)
        ficha = plana.cargar(self.ruta)[libro()['id']]
        self.assertEqual((ficha['estado'], ficha['sinopsis_v']), ('ok', SINOPSIS_V))
        self.assertTrue(ficha['sinopsis_amazon'].startswith('Dicen que las princesas'))
        self.assertFalse(plana.ocupado(self.ruta))

    def test_otra_obra_y_ficha_inexistente_no_dan_sinopsis(self):
        self.assertEqual(plana.leer_ficha(libro(), lambda u: pagina('Otro libro distinto'), '2026-12-25')['estado'], 'otra_obra')

        def no_existe(url):
            raise HTTPError(url, 404, 'no', None, None)
        self.assertEqual(plana.leer_ficha(libro(), no_existe, '2026-12-25')['estado'], 'sin_ficha')

    def test_un_captcha_no_se_apunta_al_libro_y_al_tercero_para(self):
        pedidas = []

        def captcha(url):
            pedidas.append(url)
            return '<form action="/errors/validateCaptcha">captcha</form>'
        cuenta = plana.leer([libro(0), libro(1)], fetch=captcha, ruta=self.ruta, espera=0)
        self.assertEqual((cuenta['bloqueo'], len(pedidas), plana.cargar(self.ruta)), (plana.BLOQUEOS_MAX, plana.BLOQUEOS_MAX, {}))

    def test_un_fallo_de_red_no_para_la_lectura(self):
        respuestas = iter([OSError('cortada'), pagina()])

        def fetch(_url):
            r = next(respuestas)
            if isinstance(r, Exception):
                raise r
            return r
        cuenta = plana.leer([libro(0), libro(1)], fetch=fetch, ruta=self.ruta)
        self.assertEqual((cuenta['error'], cuenta['con sinopsis']), (1, 1))

    def test_pendientes_solo_sin_sinopsis_y_no_leidos_hace_poco(self):
        hoy = date(2026, 12, 25)
        libros = [libro(0), libro(1, sinopsis_breve='Ya tiene'), libro(2)]
        registro = {libro(2)['id']: {'fecha': '2026-12-20', 'estado': 'ok'}}
        self.assertEqual([b['id'] for b in plana.pendientes(libros, registro, hoy)], [libro(0)['id']])
        registro[libro(2)['id']]['fecha'] = '2026-12-10'  # novedad: se repasa a la semana
        self.assertEqual(len(plana.pendientes(libros, registro, hoy)), 2)
        libros[2]['fecha_publicacion'] = '2024-05-01'     # fondo: al mes
        self.assertEqual(len(plana.pendientes(libros, registro, hoy)), 1)

    def test_no_hay_dos_lecturas_a_la_vez(self):
        plana.latir(self.ruta)
        self.assertEqual(sum(plana.leer([libro()], fetch=lambda url: self.fail('no debía pedir'), ruta=self.ruta).values()), 0)


class PublicacionTest(unittest.TestCase):
    def test_llega_al_libro_que_no_tiene_y_no_cuenta_como_ficha_auditada(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            propia = 'La que ya tenía este libro.'
            libros = [libro(0), libro(1, titulo='Otro', sinopsis_breve=propia), libro(2, titulo='Tercero')]
            catalogue_store.save(tree / 'data/reading-catalogue.json', {'schema_version': 1, 'libros': libros, 'libro_categorias': []})
            texto = ('Dicen que las princesas son elegantes y encantadoras.\n\nEs hija del hada más poderosa del reino, '
                     'pero no tiene ni un solo poder y decide marcharse de casa.')
            fichas = {b['id']: {'fecha': '2026-12-25', 'asin': 'X', 'estado': 'ok', 'sinopsis_amazon': texto,
                                'sinopsis_v': SINOPSIS_V} for b in libros[:2]}
            with mock.patch('reparar_en_origen.reparar_de_lote', return_value={}):
                stats = audit.apply_records(tree, {}, 'tag-21', today=date(2026, 12, 25), sinopsis=fichas)
            por_id = {b['id']: b for b in catalogue_store.load(tree / 'data/reading-catalogue.json')['libros']}
            self.assertEqual((stats['synopses_plain'], stats['synopses_added']), (1, 1))
            self.assertIn('hada más poderosa', por_id[libros[0]['id']]['sinopsis_completa'])
            self.assertEqual(por_id[libros[1]['id']]['sinopsis_breve'], propia)
            self.assertNotIn('sinopsis_breve', por_id[libros[2]['id']])
            self.assertEqual(json.loads((tree / audit.PUBLISHED).read_text(encoding='utf-8'))['libros'], {})

    def test_cada_publicacion_tiene_tope_y_van_primero_las_fechas_cercanas(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            libros = [libro(0), libro(2, titulo='Tercero')]
            catalogue_store.save(tree / 'data/reading-catalogue.json', {'schema_version': 1, 'libros': libros, 'libro_categorias': []})
            fichas = {b['id']: {'fecha': '2026-12-25', 'asin': 'X', 'estado': 'ok', 'sinopsis_v': SINOPSIS_V,
                                'sinopsis_amazon': f'La historia de {b["titulo"]} empieza una noche de invierno en la casa '
                                                   'familiar, donde nadie quiere hablar del pasado.'} for b in libros}
            with mock.patch.object(audit, 'SINOPSIS_POR_PUBLICACION', 1), mock.patch('reparar_en_origen.reparar_de_lote', return_value={}):
                audit.apply_records(tree, {}, 'tag-21', today=date(2026, 12, 25), sinopsis=fichas)
            con = [b['id'] for b in catalogue_store.load(tree / 'data/reading-catalogue.json')['libros'] if b.get('sinopsis_breve')]
            self.assertEqual(con, [libro(2)['id']])


if __name__ == '__main__':
    unittest.main()
