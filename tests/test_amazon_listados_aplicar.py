import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_listados_aplicar as aplicar  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
from amazon_listados import isbn_de_asin  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit_listados', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def isbn10(cuerpo):
    resto = sum((10 - i) * int(d) for i, d in enumerate(cuerpo)) % 11
    control = (11 - resto) % 11
    return cuerpo + ('X' if control == 10 else str(control))


# Libro sintético: ningún título real (los de la carga cambian; la prueba no depende de ellos).
ASIN = isbn10('841234567')
ISBN = isbn_de_asin(ASIN)
LIBRO = {'id': 'lib-x', 'titulo': 'Título de prueba', 'autores': ['Autora Prueba'], 'isbn13': ISBN,
         'estado': 'publicado', 'formato_edicion': 'tapa-blanda'}
FILA = {'asin': ASIN, 'titulo': 'Título de prueba', 'fecha': '2026-12-20', 'visto': '2026-12-21', 'nodos': ['902486031'],
        'formato': 'Tapa blanda', 'precio_centimos': 1757, 'pvp_centimos': 1850, 'valoracion': '4,6', 'opiniones': 497,
        'imagen': '81abcDEF12L',
        'formatos': [{'asin': ASIN, 'nombre': 'Tapa blanda', 'precio_centimos': 1757, 'pvp_centimos': 1850},
                     {'asin': 'B0TESTKND1', 'nombre': 'Versión Kindle', 'precio_centimos': 999},
                     {'asin': 'B0TESTAUD1', 'nombre': 'Audiolibro', 'precio_centimos': 0},
                     {'asin': 'B0TESTCD01', 'nombre': 'CD de audio', 'precio_centimos': 2500}]}


class RegistroTest(unittest.TestCase):
    def test_la_fila_tiene_la_forma_del_registro_de_la_ficha(self):
        r = aplicar.registro(FILA)
        self.assertEqual(r['estado'], 'ok')
        self.assertEqual(r['amazon'], {'tapa-blanda': ASIN, 'ebook': 'B0TESTKND1', 'audiolibro': 'B0TESTAUD1'})
        self.assertEqual(r['ficha'], {'precios': {'tapa-blanda': 1757, 'ebook': 999, 'audiolibro': 0}, 'pvp_centimos': 1850})
        self.assertEqual(r['valoracion'], {'puntuacion': 4.6, 'numero_valoraciones': 497})
        self.assertEqual(r['portada_amazon'], 'https://m.media-amazon.com/images/I/81abcDEF12L.jpg')

    def test_el_bolsillo_nunca_ocupa_la_tapa_blanda(self):
        fila = {**FILA, 'formatos': [{'asin': ASIN, 'nombre': 'Libro de bolsillo', 'precio_centimos': 1135}]}
        r = aplicar.registro(fila)
        if 'bolsillo' in aplicar.FORMAT_ORDER:
            self.assertEqual(r['amazon'], {'bolsillo': ASIN})
        else:
            self.assertIsNone(r)

    def test_fila_rota_no_da_registro(self):
        self.assertIsNone(aplicar.registro({'asin': ASIN}))
        self.assertIsNone(aplicar.registro({**FILA, 'visto': 'ayer'}))
        self.assertNotIn('valoracion', aplicar.registro({**FILA, 'valoracion': 'sin nota'}))

    def test_la_ficha_manda_y_el_listado_rellena(self):
        ficha = {'estado': 'ok', 'asin': ASIN, 'fecha': '2026-12-01T10:00:00', 'amazon': {'tapa-blanda': ASIN},
                 'ficha': {'precios': {'tapa-blanda': 1800}}, 'valoracion': {'puntuacion': 4.4, 'numero_valoraciones': 300}}
        junto = aplicar.unir(ficha, aplicar.registro(FILA))
        self.assertEqual(junto['ficha']['precios'], {'tapa-blanda': 1800, 'ebook': 999, 'audiolibro': 0})
        self.assertEqual(junto['ficha']['pvp_centimos'], 1850)
        self.assertEqual(set(junto['amazon']), {'tapa-blanda', 'ebook', 'audiolibro'})
        self.assertEqual(junto['valoracion']['numero_valoraciones'], 497)  # el listado la vio después
        self.assertEqual(junto['valoracion_fecha'], '2026-12-21T00:00:00')
        self.assertEqual(junto['fecha'], ficha['fecha'])
        vieja = aplicar.unir({**ficha, 'fecha': '2026-12-22T10:00:00'}, aplicar.registro(FILA))
        self.assertEqual(vieja['valoracion']['numero_valoraciones'], 300)

    def test_solo_libros_del_catalogo(self):
        otro = isbn_de_asin(isbn10('841234568'))
        junto = aplicar.combinar({}, {ISBN: FILA, otro: {**FILA, 'asin': isbn10('841234568')}}, [LIBRO])
        self.assertEqual(list(junto), ['lib-x'])


class PublicacionTest(unittest.TestCase):
    def test_el_listado_llega_al_catalogo_y_al_mercado_sin_registro_de_ficha(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            (tree / 'assets/reading-covers').mkdir(parents=True)
            (tree / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [dict(LIBRO)]}), encoding='utf-8')
            stats = audit.apply_records(tree, {}, 'davidporto-21', covers=0, filas={ISBN: FILA})
            libro = catalogue_store.load(tree / 'data/reading-catalogue.json')['libros'][0]
            formatos = {o['formato']: o for o in libro['formatos_compra']}
            self.assertEqual(set(formatos), {'tapa-blanda', 'ebook', 'audiolibro'})  # el CD de audio no es el audiolibro
            self.assertEqual(formatos['tapa-blanda']['precio_centimos'], 1757)
            self.assertEqual(formatos['ebook']['precio_centimos'], 999)
            self.assertEqual(libro['pvp_centimos'], 1850)
            self.assertEqual(stats['ratings'], 1)
            nota = json.loads((tree / 'assets/reading-market.json').read_text(encoding='utf-8'))['ratings'][0]
            self.assertEqual((nota['puntuacion'], nota['numero_valoraciones'], nota['actualizado_en']),
                             (4.6, 497, '2026-12-21T00:00:00Z'))
            publicado = json.loads((tree / audit.PUBLISHED).read_text(encoding='utf-8'))
            self.assertEqual(publicado['libros'], {})  # el registro público es el de las fichas abiertas


if __name__ == '__main__':
    unittest.main()
