"""Ficha completa de Amazon (docs/amazon-campos.md §8): todo lo que lee el Edge tiene destino y llega a la web.

Contrato: cada clave que devuelve page_ficha está en CAMPOS_FICHA (con el sitio donde se usa); una clave nueva sin
destino rompe este test en vez de quedarse meses sin aprovechar."""
import ast
import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_autores  # noqa: E402
import reading_amazon_market as market  # noqa: E402
from campos_ficha_amazon import CAMPOS_LIBRO_FICHA, campos_invalidos, personas_jsonld  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit_ficha', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
bspec = importlib.util.spec_from_file_location('build_catalogue_ficha', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(bspec)
bspec.loader.exec_module(builder)


def page(data):
    block = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    return f'<script type="application/json" id="edge-extract">{block}</script>'


EXTRACTO = {
    'detalles': {'Editorial': 'Penguin Bolsillo; N.º 1 edición (7 enero 2027)', 'Idioma': 'Español',
                 'ISBN-13': '978-8466390729', 'Dimensiones': '12.6 x 2 x 18.9 cm', 'Peso del producto': '242 g',
                 'Parte de la serie': 'La asistenta', 'Longitud de impresión': '344 páginas',
                 'Detalle desconocido': 'algo'},
    'firma': [{'nombre': 'Freida McFadden', 'rol': '(Autor)', 'id': 'B00ELQLN2I'},
              {'nombre': 'Carlos Abreu Fetter', 'rol': '(Traductor)'},
              {'nombre': 'Ana Ilustra', 'rol': '(Ilustrador)'}],
    'autores_tarjeta': [{'nombre': 'Freida McFadden', 'id': 'B00ELQLN2I', 'bio': 'Freida McFadden es médica y autora superventas de thrillers psicológicos traducidos a muchas lenguas.'},
                        {'nombre': 'Descubre más libros del autor', 'id': 'B0PLACEHOL'}],
    'bio_editorial': 'Freida McFadden ejerce como médica especialista en lesiones cerebrales y escribe thrillers de éxito.',
    'disponibilidad': 'Este producto saldrá a la venta el 7 enero 2027.',
    'carruseles': [
        {'titulo': 'Los clientes que compraron este producto también compraron', 'asins': ['8466379541', '846637955X']},
        {'titulo': 'Los clientes que vieron este producto también vieron', 'asins': ['8419835730']},
        {'titulo': 'Libros relacionados', 'nombre': 'mbv-carousel', 'asins': ['B0FNSSSTH4']},  # anuncio (Sponsored Brands)
        {'titulo': 'Más vendidos en esta categoría', 'asins': ['B0FGDJCKXS']},
        {'titulo': 'Productos patrocinados relacionados con este artículo', 'asins': ['B0SPONSOR1']},
        {'titulo': 'Un carrusel que Amazon estrena mañana', 'asins': ['B0NUEVO001']},
    ],
    'migas': ['Libros', 'Literatura y ficción', 'Contemporánea'],
    'mas_vendidos': [{'puesto': 30151, 'categoria': 'Libros'}, {'puesto': 2, 'categoria': 'Thrillers domésticos'}],
}


class PageFichaCompleta(unittest.TestCase):
    def setUp(self):
        self.ficha = market.page_ficha(page(EXTRACTO))

    def test_toda_clave_de_la_ficha_tiene_destino(self):
        self.assertFalse(set(self.ficha) - set(market.CAMPOS_FICHA))
        # Y estáticamente: toda clave literal que page_ficha o sus ayudantes escriben en la salida.
        tree = ast.parse((ROOT / 'scripts/reading_amazon_market.py').read_text(encoding='utf-8'))
        funcs = {'page_ficha', 'ficha_edicion', 'ficha_personas', 'ficha_carruseles'}
        claves = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in funcs:
                for sub in ast.walk(node):
                    if (isinstance(sub, ast.Subscript) and isinstance(sub.ctx, ast.Store) and isinstance(sub.value, ast.Name)
                            and sub.value.id in ('ficha', 'out') and isinstance(sub.slice, ast.Constant)):
                        claves.add(sub.slice.value)
        self.assertTrue(claves)
        self.assertFalse(claves - set(market.CAMPOS_FICHA), 'clave de la ficha sin destino en CAMPOS_FICHA')

    def test_edicion(self):
        f = self.ficha
        self.assertEqual((f['idioma'], f['isbn13'], f['dimensiones_cm'], f['peso_g'], f['serie']),
                         ('Español', '9788466390729', [12.6, 2.0, 18.9], 242, 'La asistenta'))
        self.assertTrue(f['preventa'])

    def test_personas(self):
        f = self.ficha
        self.assertEqual(f['traductores'], ['Carlos Abreu Fetter'])
        self.assertEqual(f['otros_papeles'], [{'nombre': 'Ana Ilustra', 'papel': 'Ilustrador'}])
        [autor] = f['autores_amazon']
        self.assertEqual(autor['id'], 'B00ELQLN2I')
        self.assertIn('bio_tarjeta', autor)
        self.assertIn('bio_editorial', autor)

    def test_las_siglas_de_la_orden_no_son_parte_del_nombre(self):
        f = market.ficha_personas({'firma': [{'nombre': 'Ana Autora', 'rol': '(Autor)'}, {'nombre': 'Luis de Granada ((O P ))', 'rol': '(Colaborador)'}]})
        self.assertEqual(f['otros_papeles'], [{'nombre': 'Luis de Granada', 'papel': 'Colaborador'}])

    def test_bio_editorial_no_se_reparte_entre_dos_autores(self):
        datos = dict(EXTRACTO, firma=[{'nombre': 'Uno Autor', 'rol': '(Autor)', 'id': 'B000000001'},
                                      {'nombre': 'Dos Autora', 'rol': '(Autor)', 'id': 'B000000002'}], autores_tarjeta=[])
        autores = market.page_ficha(page(datos))['autores_amazon']
        self.assertFalse(any('bio_editorial' in a for a in autores))

    def test_carruseles_y_campos_nuevos(self):
        f = self.ficha
        self.assertEqual(f['tambien_compraron'], ['8466379541', '846637955X'])
        self.assertEqual(f['tambien_vieron'], ['8419835730'])
        self.assertNotIn('B0FNSSSTH4', str(f), 'la publicidad no dice nada del libro')
        self.assertEqual(f['mas_vendidos_en'], [{'categoria': 'Contemporánea', 'asins': ['B0FGDJCKXS']}])
        nuevos = f['campos_nuevos']
        self.assertTrue(any('Amazon estrena' in n for n in nuevos))
        self.assertIn('detalle:Detalle desconocido', nuevos)
        self.assertFalse(any('patrocinad' in n for n in nuevos))


def registro(ficha, asin='8466390723'):
    return {'estado': 'ok', 'asin': asin, 'fecha': '2026-12-22', 'ficha': ficha}


class ApplyFichaCompleta(unittest.TestCase):
    def libro(self, **extra):
        return {'id': 'la-asistenta', 'titulo': 'La asistenta', 'isbn13': '9788466390729', 'estado': 'publicado', **extra}

    def test_vuelca_cada_campo(self):
        ficha = market.page_ficha(page(EXTRACTO))
        asins = {'8466379541': 'otro-1', '846637955X': 'otro-2', '8419835730': 'otro-3', 'B0FNSSSTH4': 'otro-4', '8466390723': 'la-asistenta'}
        b = self.libro()
        puestos = audit.apply_ficha(b, registro(ficha), asins)
        self.assertEqual(b['mas_vendidos_amazon']['puestos'][1], {'puesto': 2, 'categoria': 'Thrillers domésticos'})
        self.assertEqual(b['traductores'], ['Carlos Abreu Fetter'])
        self.assertEqual(b['dimensiones_cm'], [12.6, 2.0, 18.9])
        self.assertEqual(b['peso_g'], 242)
        self.assertEqual(b['tambien_compraron'], ['otro-1', 'otro-2'])
        self.assertEqual(b['tambien_vieron'], ['otro-3'])
        self.assertEqual(b['saga_amazon'], {'nombre': 'La asistenta'})
        self.assertEqual(b['fecha_publicacion'], '2027-01-07')
        self.assertIn('tambien_compraron', puestos)
        self.assertEqual(campos_invalidos(b), [])

    def test_medidas_solo_del_mismo_isbn(self):
        ficha = market.page_ficha(page(EXTRACTO))
        b = self.libro(isbn13='9788498382372')
        audit.apply_ficha(b, registro(ficha), {})
        self.assertNotIn('dimensiones_cm', b)
        self.assertNotIn('peso_g', b)

    def test_sin_carrusel_no_borra_y_vacio_si(self):
        b = self.libro(tambien_compraron=['viejo'])
        audit.apply_ficha_completa(b, registro({}), {}, {})
        self.assertEqual(b['tambien_compraron'], ['viejo'])
        audit.apply_ficha_completa(b, registro({}), {'tambien_compraron': ['B0NOESTA01']}, {})
        self.assertNotIn('tambien_compraron', b)

    def test_no_pisa_traductor_ni_fecha(self):
        b = self.libro(traductores=['Otra'], fecha_publicacion='2026-01-01')
        audit.apply_ficha_completa(b, registro({}), {'traductores': ['Nuevo'], 'fecha_publicacion': '2027-01-07'}, {})
        self.assertEqual((b['traductores'], b['fecha_publicacion']), (['Otra'], '2026-01-01'))

    def test_traductor_e_ilustrador_con_fuente(self):
        ficha = market.page_ficha(page(EXTRACTO))
        self.assertEqual(ficha['ilustradores'], ['Ana Ilustra'])
        b = self.libro(autores=['Freida McFadden'])
        puestos = audit.apply_ficha(b, registro(ficha), {})
        fuente = {'origen': 'amazon_ficha_firma', 'url': 'https://www.amazon.es/dp/8466390723', 'fecha': '2026-12-22'}
        self.assertEqual((b['traductores_fuente'], b['ilustradores'], b['ilustradores_fuente']), (fuente, ['Ana Ilustra'], fuente))
        self.assertEqual(b['otros_papeles'], [{'nombre': 'Ana Ilustra', 'papel': 'Ilustrador'}])  # la ficha visible no cambia
        self.assertTrue({'traductores', 'ilustradores'} <= set(puestos))
        self.assertEqual(campos_invalidos(b), [])
        self.assertEqual(personas_jsonld(b), {'translator': [{'@type': 'Person', 'name': 'Carlos Abreu Fetter'}],
                                              'illustrator': [{'@type': 'Person', 'name': 'Ana Ilustra'}]})

    def test_el_sello_firmado_como_traductor_no_entra(self):
        # 30/12: «Trama Literaria (Traductor)» en la firma de sus clásicos daba una ficha de traductor a la editorial.
        b = self.libro(editorial='Trama Literaria')
        audit.apply_ficha_completa(b, registro({}), {'traductores': ['Trama Literaria']}, {})
        self.assertNotIn('traductores', b)
        self.assertNotIn('traductores_fuente', b)
        c = self.libro(editorial='DK')
        audit.apply_ficha_completa(c, registro({}), {'traductores': ['DK', 'Ana Pérez']}, {})
        self.assertEqual(c['traductores'], ['Ana Pérez'])

    def test_sin_papel_no_se_deduce(self):
        datos = dict(EXTRACTO, firma=[{'nombre': 'Uno Autor', 'rol': '(Autor)'}, {'nombre': 'Dos Sin Papel'},
                                      {'nombre': 'Tres Prologo', 'rol': '(Prólogo)'}])
        b = self.libro()
        audit.apply_ficha(b, registro(market.page_ficha(page(datos))), {})
        for campo in ('traductores', 'traductores_fuente', 'ilustradores', 'ilustradores_fuente'):
            self.assertNotIn(campo, b)
        self.assertEqual(personas_jsonld(b), {})

    def test_mismo_traductor_sin_fuente_la_recibe_y_otro_no_pisa(self):
        b = self.libro(traductores=['Nuevo'])
        audit.apply_ficha_completa(b, registro({}), {'traductores': ['Nuevo']}, {})
        self.assertEqual(b['traductores_fuente']['url'], 'https://www.amazon.es/dp/8466390723')
        c = self.libro(traductores=['Otra'])
        audit.apply_ficha_completa(c, registro({}), {'traductores': ['Nuevo']}, {})
        self.assertEqual((c['traductores'], 'traductores_fuente' in c), (['Otra'], False))

    def test_jsonld_solo_con_fuente_y_sin_el_autor(self):
        fuente = {'origen': 'amazon_ficha_firma', 'url': 'https://www.amazon.es/dp/B000000000', 'fecha': '2026-12-23'}
        self.assertEqual(personas_jsonld({'autores': ['A'], 'traductores': ['T']}), {})
        self.assertEqual(personas_jsonld({'autores': ['A'], 'traductores': ['T'], 'traductores_fuente': dict(fuente, url='http://x')}), {})
        self.assertEqual(personas_jsonld({'autores': ['Ana  Uno'], 'ilustradores': ['ana uno', ' ', 'Ilu', 'Ilu'], 'ilustradores_fuente': fuente}),
                         {'illustrator': [{'@type': 'Person', 'name': 'Ilu'}]})
        # La firma lleva tildes que el autor guardado no (01/01/2027, «Exploraciones gráficas»): es el autor.
        self.assertEqual(personas_jsonld({'autores': ['Antonio Juarez Chicote'], 'ilustradores': ['Antonio Juárez Chicote'], 'ilustradores_fuente': fuente}), {})
        self.assertEqual(campos_invalidos({'id': 'a', 'traductores_fuente': fuente}), ['traductores_fuente inválido'])
        self.assertEqual(campos_invalidos({'id': 'a', 'ilustradores': ['I'], 'ilustradores_fuente': {'origen': 'inventado'}}), ['ilustradores_fuente inválido'])

    def test_indice_asin(self):
        libros = [{'id': 'a', 'estado': 'publicado', 'isbn13': '9788466390729',
                   'formatos_compra': [{'url': 'https://www.amazon.es/dp/B0KINDLE01?tag=x'}]},
                  {'id': 'b', 'estado': 'borrador', 'isbn13': '9788498382372'}]
        idx = audit.indice_asin(libros, {'a': {'asin': 'B0AUDIT001'}})
        self.assertEqual(idx.get('8466390723'), 'a')
        self.assertEqual(idx.get('B0KINDLE01'), 'a')
        self.assertEqual(idx.get('B0AUDIT001'), 'a')
        self.assertNotIn('8498382378', idx)

    def test_amazon_autor_ids_solo_nombre_exacto_del_libro(self):
        autores = [{'nombre': 'Freida McFadden'}, {'nombre': 'Otro Autor'}]
        libro = self.libro(autores=['Freida McFadden'])
        ficha = {'autores_amazon': [{'nombre': 'Freida McFadden', 'id': 'B00ELQLN2I'}, {'nombre': 'Otro Autor', 'id': 'B000000009'}]}
        self.assertEqual(audit.amazon_autor_ids(autores, [(libro, {'ficha': ficha})]), 1)
        self.assertEqual(autores[0]['amazon_autor_id'], 'B00ELQLN2I')
        self.assertNotIn('amazon_autor_id', autores[1])

    def test_public_record_no_publica_carruseles_ni_bios(self):
        ficha = market.page_ficha(page(EXTRACTO))
        b = self.libro(formatos_compra=[])
        rec = audit.public_record(b, {**registro(ficha), 'amazon': []})
        self.assertFalse(set(audit.FICHA_NO_PUBLICADA) & set(rec['ficha']))
        self.assertEqual(rec['ficha']['autores_amazon'], [{'nombre': 'Freida McFadden', 'id': 'B00ELQLN2I'}])


class AlmacenAutores(unittest.TestCase):
    def test_de_ficha_apunta_y_no_borra_bio(self):
        almacen = {}
        nuevos = amazon_autores.de_ficha(almacen, [{'nombre': 'F', 'id': 'B00ELQLN2I', 'bio_editorial': 'Bio larga'}], 'u1', '2026-12-22')
        self.assertEqual(nuevos, ['B00ELQLN2I'])
        self.assertEqual(almacen['B00ELQLN2I']['ficha']['origen'], 'editorial')
        self.assertEqual(amazon_autores.de_ficha(almacen, [{'nombre': 'F', 'id': 'B00ELQLN2I'}], 'u2', '2026-12-23'), [])
        self.assertEqual(almacen['B00ELQLN2I']['ficha']['biografia'], 'Bio larga')

    def test_visto_en_ficha_sigue_pendiente_de_leer(self):
        almacen = {'B00ELQLN2I': {'ficha': {'nombre': 'F'}}}
        self.assertEqual(amazon_autores.pendientes(['B00ELQLN2I'], almacen, '2026-12-22'), ['B00ELQLN2I'])

    def test_fusionar_conserva_la_ficha_mas_reciente(self):
        viejo = {'X000000001': {'ficha': {'fecha': '2026-12-20', 'biografia': 'vieja'}}}
        nuevo = {'X000000001': {'ficha': {'fecha': '2026-12-22', 'biografia': 'nueva'}}}
        self.assertEqual(amazon_autores.fusionar(viejo, nuevo)['X000000001']['ficha']['biografia'], 'nueva')
        self.assertEqual(amazon_autores.fusionar(nuevo, viejo)['X000000001']['ficha']['biografia'], 'nueva')

    def test_la_cola_suma_los_descubiertos_en_fichas(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(amazon_autores, 'SALIDA', Path(tmp) / 'a.json'):
            lector = amazon_autores.Lector(None)
            lector.ids = ['A000000001']
            lector.de_ficha(registro({'autores_amazon': [{'nombre': 'F', 'id': 'B00ELQLN2I'}]}), '2026-12-22')
            self.assertEqual(lector.cola(), ['A000000001', 'B00ELQLN2I'])


class BuilderFicha(unittest.TestCase):
    def test_campos_admitidos_y_validados(self):
        self.assertTrue(set(CAMPOS_LIBRO_FICHA) <= builder.BOOK_FIELDS)
        self.assertEqual(campos_invalidos({'id': 'a', 'peso_g': 5, 'dimensiones_cm': [1, 2], 'tambien_vieron': ['a']}),
                         ['dimensiones_cm inválido', 'peso_g inválido', 'tambien_vieron inválido'])

    def test_book_jsonld_lleva_las_personas_con_fuente(self):
        src = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn("else 'Person','name':name", src)  # un sello que firma va como Organization (es_organizacion)
        self.assertIn("for name in b['autores']],**personas_jsonld(b),", src)

    def test_filas_de_la_edicion(self):
        rows = dict(builder.amazon_edition_rows({
            'traductores': ['Carlos Abreu Fetter'], 'otros_papeles': [{'nombre': 'Ana', 'papel': 'ilustrador'}],
            'dimensiones_cm': [12.6, 2.0, 18.9], 'peso_g': 242,
            'mas_vendidos_amazon': {'fecha': '2026-12-22', 'puestos': [{'puesto': 30151, 'categoria': 'Libros'}, {'puesto': 4, 'categoria': 'B'}, {'puesto': 2, 'categoria': 'A'}]}}))
        # La traducción va en «Ficha técnica» (D4 tarea 8, tests/test_ficha_datos_edicion.py), no aquí.
        self.assertNotIn('Traducción', rows)
        self.assertEqual(rows['Ilustrador'], 'Ana')
        self.assertEqual(rows['Medidas'], '12,6 × 2 × 18,9 cm')
        self.assertEqual(rows['Peso'], '242 g')
        self.assertEqual(rows['Más vendidos en Amazon'], 'nº 2 en A; nº 4 en B (22 de diciembre de 2026)')

    def test_fechas_de_relleno_y_lengua_equivocada_de_amazon_no_entran(self):
        """26/12/2026 (#3186): 14 libros con 1900, 2028, 2105… y 4 ediciones castellanas dadas por extranjeras."""
        cerca = (date.today() + timedelta(days=200)).isoformat()
        for fecha, entra in (('1900-01-01', False), ('2105-07-17', False), ((date.today() + timedelta(days=400)).isoformat(), False),
                             (cerca, True), ('1987-03-02', True)):
            b = {'id': 'x', 'isbn13': '9788400000004', 'titulo': 'Uno', 'idioma': 'es'}
            audit.apply_ficha_completa(b, registro({}), {'fecha_publicacion': fecha}, {})
            self.assertEqual(b.get('fecha_publicacion'), fecha if entra else None)
        for titulo, lengua, queda in (('Microcosmos del movimiento. Una mirada funcional al desarrollo', 'Inglés', 'es'),
                                      ('Madre de lunas y cunas: Latidos compartidos', 'Catalán', 'es'),
                                      ('Russian painting (PINTURA)', 'Alemán', 'de'), ('Brunilda i Bru. On és el Bru?', 'Catalán', 'ca')):
            b = {'id': 'x', 'isbn13': '9788400000004', 'titulo': titulo, 'idioma': 'es'}
            audit.apply_ficha_completa(b, registro({}), {'isbn13': '9788400000004', 'idioma': lengua}, {})
            self.assertEqual(b['idioma'], queda, titulo)

    def test_narracion_y_duracion_del_audiolibro(self):
        """26/12/2026: David aprueba enseñarlos; sin el dato no hay fila."""
        rows = dict(builder.amazon_edition_rows({'narradores': ['Ana Ruiz', 'Luis Gil'], 'duracion_audiolibro_min': 750}))
        self.assertEqual(rows, {'Narración del audiolibro': 'Ana Ruiz, Luis Gil', 'Duración del audiolibro': '12 h 30 min'})
        self.assertEqual([builder.duracion_texto(m) for m in (45, 120)], ['45 min', '2 h'])
        self.assertEqual(builder.amazon_edition_rows({}), [])

    def test_relacionados_de_amazon_delante_sin_la_misma_obra(self):
        libros = [{'id': 'yo', 'titulo': 'Uno', 'autores': ['X'], 'estado': 'publicado', 'tambien_compraron': ['otra-ed', 'ajeno', 'borr'], 'tambien_vieron': ['ajeno', 'visto']},
                  {'id': 'otra-ed', 'titulo': 'Uno', 'autores': ['X'], 'estado': 'publicado'},
                  {'id': 'ajeno', 'titulo': 'Dos', 'autores': ['Y'], 'estado': 'publicado'},
                  {'id': 'borr', 'titulo': 'Tres', 'autores': ['Z'], 'estado': 'borrador'},
                  {'id': 'visto', 'titulo': 'Cuatro', 'autores': ['W'], 'estado': 'publicado'}]
        data = {'libros': libros, 'categorias': []}
        out = builder.amazon_related(data, libros[0])
        self.assertEqual([(m, x['id']) for _, m, x in out], [('También lo compraron en Amazon', 'ajeno'), ('También lo vieron en Amazon', 'visto')])

    def test_relacionados_de_amazon_del_mismo_publico_y_edad_cercana(self):
        def libro(i, **k):
            return {'id': i, 'titulo': i, 'autores': [i], 'estado': 'publicado', **k}
        libros = [libro('yo', edad_recomendada='A partir de 6 años', tambien_compraron=['mayor', 'juvenil', 'cerca']),
                  libro('mayor', edad_recomendada='A partir de 14 años'), libro('juvenil'), libro('cerca', edad_recomendada='A partir de 8 años')]
        data = {'libros': libros, 'categorias': [{'id': c, 'nombre': c, 'tipo': 'publico', 'activa': True, 'orden': 1} for c in ('infantil', 'juvenil')],
                'libro_categorias': [{'libro_id': 'yo', 'categoria_id': 'infantil'}, {'libro_id': 'juvenil', 'categoria_id': 'juvenil'},
                                     {'libro_id': 'cerca', 'categoria_id': 'infantil'}]}
        self.assertEqual([x['id'] for _, _, x in builder.amazon_related(data, libros[0])], ['cerca'])


class ParteDe(unittest.TestCase):
    def test_serie_de_comic_sin_la_palabra_serie(self):
        def serie(detalles, texto):
            bloque = {'titulo': 'Gato gafe, 2', 'detalles': detalles, 'serie_texto': texto}
            return market.page_ficha('<script type="application/json" id="edge-extract">' + json.dumps(bloque) + '</script>')
        ficha = serie({'Parte de': 'Gato gafe : Gato gafe', 'Parte de: Gato gafe': 'Gato gafe'}, 'Parte de: Gato gafe (2 libros)')
        self.assertEqual(ficha.get('serie'), 'Gato gafe')
        self.assertNotIn('campos_nuevos', ficha)
        self.assertNotIn('serie', serie({}, 'Libro 3 de 5: Stella Diaz'))


if __name__ == '__main__':
    unittest.main()
