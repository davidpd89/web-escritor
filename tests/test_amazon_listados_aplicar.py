import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_listados_aplicar as aplicar  # noqa: E402
import reading_amazon_market  # noqa: E402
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


# Árbol de departamentos sintético, con la forma del que apunta el barredor (nodo -> nombre y padre).
ARBOL = {'599364031': {'nombre': 'Libros', 'padre': None},
         '902486031': {'nombre': 'Infantil', 'padre': '599364031'},
         '902500031': {'nombre': 'Fantasía', 'padre': '902486031'},
         '902600031': {'nombre': 'Literatura y ficción', 'padre': '599364031'},
         '902700031': {'nombre': 'Misterio', 'padre': '902600031'}}
FILA = {**FILA, 'nodos': ['902486031', '902500031']}


class CategoriasTest(unittest.TestCase):
    def test_rutas_desde_el_primer_nivel_y_solo_las_mas_finas(self):
        self.assertEqual(aplicar.rutas(['902486031', '902500031', '902700031'], ARBOL),
                         ['Infantil > Fantasía', 'Literatura y ficción > Misterio'])
        self.assertEqual(aplicar.rutas(['desconocido'], ARBOL), [])
        self.assertEqual(aplicar.rutas(['599364031'], ARBOL), [])  # «Libros» a secas no es una categoría

    def test_publico_infantil_por_mayoria_de_ramas(self):
        self.assertTrue(aplicar.infantil(['Infantil > Fantasía']))
        self.assertTrue(aplicar.infantil(['Infantil > Fantasía', 'Infantil > Animales', 'Literatura y ficción > Misterio']))
        self.assertFalse(aplicar.infantil(['Infantil > Fantasía', 'Literatura y ficción > Misterio']))
        self.assertFalse(aplicar.infantil([]))

    def test_el_libro_recibe_las_rutas_y_el_publico(self):
        libro = {'id': 'x'}
        self.assertEqual(aplicar.aplicar_categorias(libro, {'categorias_amazon': ['Infantil > Fantasía']}), {'categorias', 'publico'})
        self.assertEqual(libro, {'id': 'x', 'categorias_amazon': ['Infantil > Fantasía'], 'publico_amazon': 'infantil'})
        self.assertEqual(aplicar.aplicar_categorias(libro, {'categorias_amazon': ['Infantil > Fantasía']}), set())
        self.assertEqual(aplicar.aplicar_categorias(libro, {}), set())

    def test_el_registro_del_listado_lleva_las_categorias(self):
        self.assertEqual(aplicar.registro(FILA, ARBOL)['categorias_amazon'], ['Infantil > Fantasía'])
        self.assertNotIn('categorias_amazon', aplicar.registro(FILA))

    def test_las_categorias_no_invalidan_el_texto_ya_escrito(self):
        spec_t = importlib.util.spec_from_file_location('reading_texts_listados', ROOT / 'scripts/reading-texts.py')
        textos = importlib.util.module_from_spec(spec_t)
        spec_t.loader.exec_module(textos)
        p = {'id': 'x', 'evidencias': {'titulo': 'T'}, 'modulos_permitidos': [], 'afines_ids': {}, 'clasificacion_actual': {}}
        con = {**p, 'evidencias': {'titulo': 'T', 'categorias_amazon': ['Infantil > Fantasía']}}
        self.assertEqual(textos.source_hash(p), textos.source_hash(con))


class RegistroTest(unittest.TestCase):
    def test_la_fila_tiene_la_forma_del_registro_de_la_ficha(self):
        r = aplicar.registro(FILA)
        self.assertEqual(r['estado'], 'ok')
        self.assertEqual(r['amazon'], {'tapa-blanda': ASIN, 'ebook': 'B0TESTKND1', 'audiolibro': 'B0TESTAUD1'})
        precios = {'tapa-blanda': 1757, 'ebook': 999}  # el de Audible en la tarjeta es el de socio: no entra
        self.assertEqual(r['ficha'], {'precios': precios, 'precios_fecha': dict.fromkeys(precios, FILA['visto']), 'pvp_centimos': 1850})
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
        # El precio del listado es posterior al de la ficha: gana (25/12); con la ficha más reciente, el suyo.
        self.assertEqual(junto['ficha']['precios'], {'tapa-blanda': 1757, 'ebook': 999})
        self.assertEqual(junto['ficha']['pvp_centimos'], 1850)
        self.assertEqual(set(junto['amazon']), {'tapa-blanda', 'ebook', 'audiolibro'})
        self.assertEqual(junto['valoracion']['numero_valoraciones'], 497)  # el listado la vio después
        self.assertEqual(junto['valoracion_fecha'], '2026-12-21T00:00:00')
        self.assertEqual(junto['fecha'], ficha['fecha'])
        vieja = aplicar.unir({**ficha, 'fecha': '2026-12-22T10:00:00'}, aplicar.registro(FILA))
        self.assertEqual(vieja['valoracion']['numero_valoraciones'], 300)
        self.assertEqual(vieja['ficha']['precios']['tapa-blanda'], 1800)

    def test_el_audiolibro_solo_toma_el_precio_de_su_ficha(self):
        fila = {**FILA, 'formatos': [{**f, 'precio_centimos': 1379} for f in FILA['formatos']]}
        self.assertNotIn('audiolibro', aplicar.registro(fila)['ficha']['precios'])
        opcion = {'formato': 'audiolibro', 'url': 'https://www.amazon.es/dp/B0TESTAUD1?tag=x', 'precio_centimos': 1379,
                  'fuente_url': 'https://www.amazon.es/dp/B0TESTAUD1', 'fecha_verificacion': '2026-12-25'}
        ficha = {'estado': 'ok', 'asin': ASIN, 'fecha': '2026-12-24', 'amazon': {'audiolibro': 'B0TESTAUD1'}}
        for precios, esperado in (({}, 1379), ({'audiolibro': 1970}, 1970), ({'audiolibro': 1500}, 1379)):
            libro = {'titulo': 'Prueba', 'formatos_compra': [dict(opcion)]}
            reading_amazon_market.apply_audit(libro, {**ficha, 'ficha': {'precios': precios}}, 'x')
            self.assertEqual(libro['formatos_compra'][0]['precio_centimos'], esperado)

    def test_la_insignia_mas_vendido_es_el_numero_uno_de_su_departamento(self):
        fila = {**FILA, 'insignia': 'Más vendido', 'insignia_tipo': 'BEST_SELLER', 'insignia_en': 'Novela negra'}
        self.assertEqual(aplicar.registro(fila)['ficha']['mas_vendidos'], [{'puesto': 1, 'categoria': 'Novela negra'}])
        for otra in ({**FILA, 'insignia': 'Oferta flash'}, {**FILA, 'insignia_tipo': 'BEST_SELLER'}):
            self.assertNotIn('mas_vendidos', aplicar.registro(otra)['ficha'])
        ficha = {'estado': 'ok', 'asin': ASIN, 'fecha': '2026-12-01T10:00:00', 'amazon': {'tapa-blanda': ASIN},
                 'ficha': {'precios': {}, 'mas_vendidos': [{'puesto': 3, 'categoria': 'Thriller'}]}}
        junto = aplicar.unir(ficha, aplicar.registro(fila))  # el listado la vio después: manda, con su fecha
        self.assertEqual(junto['ficha']['mas_vendidos'], [{'puesto': 1, 'categoria': 'Novela negra'}])
        self.assertEqual(junto['ficha']['mas_vendidos_fecha'], FILA['visto'])
        vieja = aplicar.unir({**ficha, 'fecha': '2026-12-30T10:00:00'}, aplicar.registro(fila))
        self.assertEqual(vieja['ficha']['mas_vendidos'], [{'puesto': 3, 'categoria': 'Thriller'}])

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
            stats = audit.apply_records(tree, {}, 'davidporto-21', covers=0, filas={ISBN: FILA}, arbol=ARBOL)
            libro = catalogue_store.load(tree / 'data/reading-catalogue.json')['libros'][0]
            self.assertEqual(libro['categorias_amazon'], ['Infantil > Fantasía'])
            self.assertEqual(stats['categories_added'], 1)
            self.assertEqual(libro['publico_amazon'], 'infantil')  # todas sus ramas son infantiles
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


class AutoresTest(unittest.TestCase):
    """El /e/ID de cada autor en la tarjeta del listado da `amazon_autor_id` a la ficha del autor."""

    def fila(self, *autores):
        return {**FILA, 'autores': [dict(a) for a in autores]}

    def test_el_enlace_del_autor_da_su_id(self):
        autores = [{'nombre': 'Autora Prueba', 'slug': 'autora-prueba'}]
        n = aplicar.autores_amazon({ISBN: self.fila({'nombre': 'AUTORA prueba', 'id': 'B0AUTORA01'},
                                                    {'nombre': 'Ilustrador Ajeno', 'id': 'B0AJENO001'})},
                                   [LIBRO], autores)
        self.assertEqual((n, autores[0].get('amazon_autor_id')), (1, 'B0AUTORA01'))

    def test_no_pisa_ni_adivina(self):
        con_id = [{'nombre': 'Autora Prueba', 'amazon_autor_id': 'B0PREVIO01'}]
        aplicar.autores_amazon({ISBN: self.fila({'nombre': 'Autora Prueba', 'id': 'B0AUTORA01'})}, [LIBRO], con_id)
        self.assertEqual(con_id[0]['amazon_autor_id'], 'B0PREVIO01')
        # Sin /e/ID (enlace de búsqueda field-author), o autor que no es del libro: nada.
        otro = [{'nombre': 'Autora Prueba'}, {'nombre': 'Ilustrador Ajeno'}]
        n = aplicar.autores_amazon({ISBN: self.fila({'nombre': 'Autora Prueba', 'id': None},
                                                    {'nombre': 'Ilustrador Ajeno', 'id': 'B0AJENO001'})},
                                   [LIBRO], otro)
        self.assertEqual(n, 0)
        self.assertFalse(any(a.get('amazon_autor_id') for a in otro))

    def test_homonimos_se_quedan_sin_id(self):
        otro_isbn = isbn_de_asin(isbn10('841234568'))
        libros = [LIBRO, {**LIBRO, 'id': 'lib-y', 'isbn13': otro_isbn}]
        autores = [{'nombre': 'Autora Prueba'}]
        n = aplicar.autores_amazon({ISBN: self.fila({'nombre': 'Autora Prueba', 'id': 'B0AUTORA01'}),
                                    otro_isbn: self.fila({'nombre': 'Autora Prueba', 'id': 'B0AUTORA02'})},
                                   libros, autores)
        self.assertEqual(n, 0)
        self.assertNotIn('amazon_autor_id', autores[0])

    def test_la_publicacion_escribe_el_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / 'data').mkdir()
            (tree / 'assets/reading-covers').mkdir(parents=True)
            (tree / 'data/reading-catalogue.json').write_text(json.dumps({'libros': [dict(LIBRO)]}), encoding='utf-8')
            (tree / 'data/reading-authors.json').write_text(
                json.dumps({'autores': [{'nombre': 'Autora Prueba', 'slug': 'autora-prueba'}], 'schema_version': 1}),
                encoding='utf-8')
            stats = audit.apply_records(tree, {}, 'davidporto-21', covers=0,
                                        filas={ISBN: self.fila({'nombre': 'Autora Prueba', 'id': 'B0AUTORA01'})})
            self.assertEqual(stats['author_ids_added'], 1)
            autores = json.loads((tree / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']
            self.assertEqual(autores[0]['amazon_autor_id'], 'B0AUTORA01')


if __name__ == '__main__':
    unittest.main()
