"""Pipeline local del catálogo desde Amazon: transformación y recorrido de nodos con datos de prueba, sin red."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import catalogo_amazon as ca  # noqa: E402


def isbn(prefix):
    """Completa un ISBN-13 de 12 dígitos con su dígito de control."""
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(prefix))
    return prefix + str((10 - total % 10) % 10)


def item(asin='B000000001', ean=None, title='La casa del faro', lang='Español', binding='Tapa blanda',
         authors=(('Pérez Galdós, Benito', 'Autor'),), publisher='Ediciones del Faro', date='2026-11-06',
         nodes=None):
    info = {'title': {'displayValue': title},
            'externalIds': {'eans': {'displayValues': [ean or isbn('978841234567')]}},
            'byLineInfo': {'contributors': [{'name': n, 'role': r} for n, r in authors],
                           'manufacturer': {'displayValue': publisher}},
            'classifications': {'binding': {'displayValue': binding}},
            'contentInfo': {'publicationDate': {'displayValue': date}, 'pagesCount': {'displayValue': 320}}}
    if lang:
        info['contentInfo']['languages'] = {'displayValues': [{'displayValue': lang, 'type': 'Publicado'}]}
    return {'asin': asin, 'itemInfo': info,
            'browseNodeInfo': {'browseNodes': nodes if nodes is not None else [{'displayName': 'Novela negra',
                                                         'ancestor': {'displayName': 'Literatura y ficción',
                                                                      'ancestor': {'displayName': 'Libros'}}}]}}


class EditionPreference(unittest.TestCase):
    def test_todo_formato_de_encuadernacion_tiene_sitio_en_la_preferencia(self):
        # Carga 51287535531 (23/12): «bolsillo» salía de BINDINGS pero no estaba en EDITION_PREFERENCE y
        # el .index() del agrupado por obra tumbó todas las altas del lote.
        formatos = set(ca.BINDINGS.values()) | set(ca.PRINT_BINDINGS.values())
        self.assertFalse(formatos - set(ca.EDITION_PREFERENCE))
        self.assertLess(ca.EDITION_PREFERENCE.index('tapa-dura'), ca.EDITION_PREFERENCE.index('ebook'))
        self.assertLess(ca.EDITION_PREFERENCE.index('bolsillo'), ca.EDITION_PREFERENCE.index('ebook'))


class ToRecord(unittest.TestCase):
    def test_latin_spanish_and_bunko_paperback_are_accepted(self):
        rec = ca.to_record({'item': item(lang='Español latino', binding='Tapa blanda (Bunko)')}, '2026-11-06')
        self.assertEqual(rec['formato_edicion'], 'tapa-blanda')
        with self.assertRaises(ca.Rejected):
            ca.to_record({'item': item(lang='Catalán')}, '2026-11-06')

    def test_valid_books_with_risky_words_are_not_rejected_as_non_reading(self):
        # Títulos reales del catálogo (13/12): el ensayo «Agenda España» no es una agenda.
        for title in ('Agenda España: Políticas y reformas económicas en el nuevo ciclo', 'Cuaderno de Tormentas',
                      'Hasta que el calendario nos separe', 'La agenda oculta del rey'):
            with self.subTest(title):
                self.assertEqual(ca.to_record({'item': item(title=title)}, '2026-11-06')['titulo'][:6], title[:6])
        with self.assertRaises(ca.Rejected):
            ca.to_record({'item': item(title='Agenda anual semanal 2027 Isa Muguruza')}, '2026-11-06')

    def test_original_language_does_not_make_a_translation_spanish(self):
        def langs(*pairs):
            entry = item(ean=isbn('978024183670'), lang='Inglés')
            entry['itemInfo']['contentInfo']['languages'] = {
                'displayValues': [{'displayValue': v, 'type': t} for t, v in pairs]}
            return {'item': entry}
        for edition in ('Inglés', 'Catalán', 'Gallego'):
            with self.subTest(edition=edition), self.assertRaises(ca.Rejected):
                ca.to_record(langs(('Publicado', edition), ('Idioma original', 'Español')), '2026-11-06')
        with self.assertRaises(ca.Rejected):  # sin «Publicado», el original tampoco cuenta
            ca.to_record(langs(('Idioma original', 'Español'), ('Desconocido', 'Inglés')), '2026-11-06')
        ok = ca.to_record(langs(('Publicado', 'Castellano'), ('Idioma original', 'Inglés')), '2026-11-06')
        self.assertTrue(ok['isbn13'])
        ok = ca.to_record(langs(('Desconocido', 'Español'),), '2026-11-06')
        self.assertTrue(ok['isbn13'])

    def test_maps_amazon_item_to_book_record(self):
        r = ca.to_record({'nodo': '1', 'ruta': ['Libros', 'Thriller'], 'item': item()}, '2026-11-06')
        self.assertEqual(r['autores'], ['Benito Pérez Galdós'])
        self.assertEqual(r['formato_edicion'], 'tapa-blanda')
        self.assertEqual(r['editorial'], 'Ediciones del Faro')
        self.assertEqual(r['fecha_publicacion_edicion'], '2026-11-06')
        self.assertEqual(r['numero_paginas'], 320)
        # Los nodos ya no son palabras clave: las reglas los leían como si describieran el libro (carga 2026-11-13).
        self.assertEqual((r['materias'], r['palabras_clave'], r['nodos']), (['Misterio'], [], ['Novela negra', 'Thriller']))
        self.assertTrue(r['fuente_bibliografica_url'].endswith('/dp/B000000001'))

    def test_each_rejection_names_its_reason(self):
        cases = {
            'idioma: catalan': item(lang='Catalán'),
            'sin idioma y con ISBN extranjero': item(lang=None, ean=isbn('978012345678')),
            'sin autoría': item(authors=()),
            'sin editorial': item(publisher=''),
            'encuadernación: Calendario': item(binding='Calendario'),
            'sin fecha de publicación': item(date=''),
            'sin ISBN-13': item(ean='123'),
        }
        for reason, it in cases.items():
            with self.subTest(reason), self.assertRaises(ca.Rejected) as ctx:
                ca.to_record({'item': it}, '2026-11-06')
            self.assertEqual(str(ctx.exception), reason)

    def test_isbn_as_manufacturer_is_not_a_publisher(self):
        with self.assertRaises(ca.Rejected) as ctx:
            ca.to_record({'item': item(publisher='978-628-01-9180-5')}, '2026-11-06')
        self.assertEqual(str(ctx.exception), 'sin editorial')
        self.assertEqual(ca.publisher_name({'displayValue': 'Ediciones 2001'}), 'Ediciones 2001')

    def test_spanish_isbn_without_language_is_accepted(self):
        self.assertEqual(ca.to_record({'item': item(lang=None)}, '2026-11-06')['isbn13'][:5], '97884')

    def test_store_nodes_are_not_subjects(self):
        nodes = [{'displayName': 'Libros en castellano'}, {'displayName': 'Tienda PRH'},
                 {'displayName': 'Literaria', 'ancestor': {'displayName': 'Ficción por género'}},
                 {'displayName': 'Libros físicos'}, {'displayName': 'Promoción Día del Libro'},
                 {'displayName': 'Botiga de Llibres en català'}, {'displayName': 'Español'},
                 {'displayName': 'Regular Stores', 'ancestor': {'displayName': '119a1e62-9e25-4871-8781-461cca5d6bb4_9601'}},
                 {'displayName': 'Novela negra'}]
        record = ca.to_record({'item': item(nodes=nodes)}, '2026-11-06')
        self.assertEqual(record['materias'], ['Misterio', 'Narrativa contemporánea'])  # mismo nivel: orden fijo
        self.assertEqual(record['nodos'], ['Ficción literaria', 'Novela negra'])

    def test_ambiguous_node_is_resolved_by_its_branch_and_release_date_fills_the_gap(self):
        nodes = [{'displayName': 'Paranormal', 'contextFreeName': 'Novelas románticas y paranormales para jóvenes',
                  'ancestor': {'displayName': 'Novelas románticas',
                               'ancestor': {'displayName': 'Juvenil', 'contextFreeName': 'Libros juveniles',
                                            'ancestor': {'displayName': 'Categorías'}}}}]
        entry = {'item': item(nodes=nodes)}
        info = entry['item']['itemInfo']
        del info['contentInfo']['publicationDate']
        info['productInfo'] = {'releaseDate': {'displayValue': '2027-03-31T00:00:01Z'}}
        record = ca.to_record(entry, '2026-11-06')
        self.assertEqual(record['materias'], ['Romance', 'Novela juvenil'])
        self.assertEqual(record['fecha_publicacion_edicion'], '2027-03-31')

    def test_all_caps_title_and_author_get_spanish_casing(self):
        proper = ca.proper_words({'libros': [{'titulo': 'Poemas del amor oscuro', 'autores': ['Federico García Lorca']},
                                             {'titulo': 'Cien años de soledad', 'autores': ['Ana Ruta']},
                                             {'titulo': 'Los genios creen en Dios', 'autores': []},
                                             {'titulo': 'Diccionario Conciso de Teología', 'autores': []},
                                             {'titulo': 'Al alba / The Walking Dead', 'autores': ['San Agustin']}]})
        cases = {
            # casi en mayúsculas: Amazon añade la colección o «Vol.» en minúscula
            'LOS MICROBIOS DE LEONARDO (Divulgación Científica)': 'Los microbios de leonardo (Divulgación Científica)',
            'NI ORIENTE NI OCCIDENTE (Andalucía)': 'Ni oriente ni occidente (Andalucía)',
            'EL GUERRERO DEL ANTIFAZ Vol. 11': 'El guerrero del antifaz Vol. 11',
            'SIN CITY 07. IDA Y VUELTA': 'Sin city 07. Ida y vuelta',  # una letra sigue la norma
            # Mayúscula rota de la fuente (bloqueo de mayúsculas sin el shift inicial): el título sigue gritando
            # salvo la inicial y antes se colaba a la ficha; la comprobación del catálogo publicado lo tumbaba.
            'dERMATOLOGÍA GENERAL BÁSICA': 'Dermatología general básica',
            'EL hÉROE DISCRETO': 'El héroe discreto',
            # apellido suelto = palabra común; título en estilo inglés o traducción no dan nombres propios
            'LA SENCILLA RUTA A LA SANTIDAD': 'La sencilla ruta a la santidad',
            'IA Y TEOLOGÍA': 'IA y teología',
            'THE WALKING DEAD': 'The walking dead',
            'HIJOS DE UN DIOS MEZQUINO': 'Hijos de un Dios mezquino',
            'SOBRE AGUSTÍN': 'Sobre agustín',  # tilde de la fuente, no la del nombre conocido
            'EL AMOR SEGÚN SAN AGUSTÍN': 'El amor según San Agustín',
        }
        for shouted, tidy in cases.items():
            self.assertEqual(ca.tidy_title(shouted, proper), tidy)
        self.assertEqual(ca.tidy_title('AGUSTÍN PENÓN Y FEDERICO GARCÍA LORCA', proper),
                         'Agustín penón y Federico García Lorca')
        self.assertEqual(ca.tidy_title('MUNDO EN MI MALETA, EL'), 'El mundo en mi maleta')
        self.assertEqual(ca.tidy_title('IA Y TEOLOGÍA: UNA RELACIÓN. TOMO II'), 'IA y teología: Una relación. Tomo II')
        self.assertEqual(ca.tidy_title('Cien años de soledad'), 'Cien años de soledad')
        record = ca.to_record({'item': item(title='LA CASA, EL FARO', authors=(('CYMET, ELI', 'Autor'),))}, '2026-11-06')
        self.assertEqual((record['titulo'], record['autores']), ('La casa, el faro', ['Eli Cymet']))

    def test_person_flips_surname_first_but_not_pairs(self):
        self.assertEqual(ca.person('García Márquez, Gabriel'), 'Gabriel García Márquez')
        self.assertEqual(ca.person('Ana y Luis, varios'), 'Ana y Luis, varios')
        self.assertEqual(ca.person('Juan Pérez, Jr.'), 'Juan Pérez, Jr.')
        self.assertEqual([ca.person(n) for n in ('AA.VV.', 'VVAA', 'ANONIMO')], ['Varios autores'] * 2 + ['Anónimo'])
        self.assertEqual(ca.person('ROSA Mª MUÑOZ GÓMEZ'), 'Rosa Mª Muñoz Gómez')

    def test_published_books_are_registered_for_the_sheet_import(self):
        # import-reading-sheet.py solo conserva un libro isbn- con registro «publicado» que apunte a su id.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / 'data').mkdir()
            (root / 'data/reading-intake-state.json').write_text(json.dumps({'schema_version': 1, 'items': {
                'isbn13:9788400000001': {'isbn13': '9788400000001', 'estado_ingesta': 'pendiente_datos',
                                         'primera_deteccion': '2026-10-01'}}}), encoding='utf-8')
            books = [{'id': 'isbn-9788400000001', 'isbn13': '9788400000001'},
                     {'id': 'isbn-9788400000002', 'isbn13': '9788400000002'}]
            ca.registrar_ingesta(root, '2026-11-07', books)
            ca.registrar_ingesta(root, '2026-11-08', books)  # idempotente: no cambia las fechas
            items = json.loads((root / 'data/reading-intake-state.json').read_text(encoding='utf-8'))['items']
            self.assertEqual(items['isbn13:9788400000001']['estado_ingesta'], 'publicado')
            self.assertEqual(items['isbn13:9788400000001']['primera_deteccion'], '2026-10-01')
            self.assertEqual(items['isbn13:9788400000002']['libro_id'], 'isbn-9788400000002')
            self.assertEqual(items['isbn13:9788400000002']['publicado_en'], '2026-11-07')

    def test_authors_follow_the_published_one_person_contract(self):
        # Lo que exige normalize-reading-authors.py --check en CI: sin usuarios de redes y una persona por elemento.
        from reading_intake_core import split_authors
        cases = {'Cadoche y Anne de Montarlot, Elisabeth': ['Elisabeth Cadoche', 'Anne de Montarlot'],
                 'Lorena Gascón @lapsicologajaputa': ['Lorena Gascón'],
                 'David Super papá (@superpapasoy)': ['David Super papá'],
                 'Ortega y Gasset, José': ['José Ortega y Gasset'],
                 'V. Autores': ['Varios autores'],
                 '(Ed.) Jose Rico Paves': ['Jose Rico Paves']}
        for raw_name, expected in cases.items():
            authors = split_authors([ca.person(raw_name)])
            self.assertEqual(authors, expected, raw_name)
            self.assertEqual(split_authors(authors), authors)  # idempotente: el control no vuelve a tocarlo

    def test_review_fixes_subjects_acronyms_variants_audiobooks(self):
        nodes = [{'displayName': 'Novela histórica'}, {'displayName': 'Novela Historica'},
                 {'displayName': 'Libros en la escuela'}, {'displayName': 'Libros en inglés'}]
        record = ca.to_record({'item': item(nodes=nodes)}, '2026-11-06')
        self.assertEqual(record['materias'], ['Novela histórica'])  # taxonomía cerrada
        self.assertEqual(record['nodos'], ['Novela histórica', 'Libros en la escuela'])
        proper = ca.proper_words({'libros': [{'titulo': 'Informe de la ONU sobre el clima', 'autores': []}]})
        self.assertEqual(ca.tidy_title('LA ONU Y EL MUNDO', proper), 'La ONU y el mundo')
        self.assertEqual(ca.spelling_variants('Editorial Planeta'), ['Planeta'])
        self.assertEqual(ca.spelling_variants('Plaza & Janés'), ['Plaza & Janes', 'Editorial Plaza & Janés'])
        with self.assertRaises(ca.Rejected):
            ca.to_record({'item': item(binding='Audiolibro')}, '2026-11-06')
        self.assertEqual(ca.to_record({'item': item(binding='Libro de cartón')}, '2026-11-06')['formato_edicion'],
                         'tapa-dura')


class Transformar(unittest.TestCase):
    def test_one_card_per_work_prefers_spanish_paperback_and_logs_known(self):
        known = isbn('978849999999')
        rows = [item('A1', isbn('978841111111'), binding='Versión Kindle'),
                item('A2', isbn('978841111112'), binding='Tapa blanda'),
                item('A2', isbn('978841111112')),  # repetido en otro nodo
                item('A3', known, title='Otra obra'),
                item('A4', isbn('978841111113'), lang='Inglés', title='English')]
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            (Path(tmp) / 'raw').mkdir()
            (Path(tmp) / 'raw' / '2026-11-06.jsonl').write_text(
                ''.join(json.dumps({'nodo': '1', 'ruta': [], 'item': r}) + '\n' for r in rows), encoding='utf-8')
            out = ca.transformar('2026-11-06', {'libros': [{'isbn13': known, 'titulo': 'Nada', 'autores': ['X']}]})
        self.assertEqual(out['leidos'], 4)
        self.assertEqual(out['candidatos'], 1)
        motives = sorted(f['motivo'] for f in out['fallos'])
        self.assertEqual(motives, ['idioma: ingles', 'ya en el catálogo'])

    def test_un_rechazo_definitivo_deja_motivo_sale_de_la_cola_y_caduca(self):
        # 02/01/2027: salían de la cola sin rastro y el mismo listado los volvía a pedir cada noche.
        publicado, otra, ingles, vacia = (isbn(f'9788411111{n}') for n in (21, 22, 23, 24))
        hoy = ca.date.today().isoformat()
        rows = [item('A1', otra), item('A2', ingles, lang='Inglés', title='English'),
                item('A3', vacia, binding='', title='Sin encuadernar')]
        with tempfile.TemporaryDirectory() as tmp, patch.object(ca, 'WORK', Path(tmp)):
            (Path(tmp) / 'raw').mkdir()
            (Path(tmp) / 'raw' / f'{hoy}.jsonl').write_text(
                ''.join(json.dumps({'nodo': '1', 'ruta': [], 'item': r}) + chr(10) for r in rows), encoding='utf-8')
            ca.write_json(ca.pending_path(), {'A2': {'motivo': 'sin materia', 'intentos': 1, 'siguiente': hoy}})
            ca.write_json(ca.rejected_path(), {publicado: {'motivo': 'x', 'dia': '2026-01-01', 'hasta': '2026-01-31'}})
            base = ca.to_record({'item': item('A9', publicado)}, hoy)
            out = ca.transformar(hoy, {'libros': [
                {'isbn13': publicado, 'titulo': base['titulo'], 'autores': base['autores']}]})
            rechazados = ca.read_json(ca.rejected_path(), {})
            self.assertEqual(set(rechazados), {otra, ingles})  # lo caducado se borra; lo reintentable no es rechazo
            self.assertEqual(rechazados[otra]['obra'], publicado)
            self.assertEqual(rechazados[ingles]['motivo'], 'idioma: ingles')
            self.assertGreater(rechazados[ingles]['hasta'], hoy)
            self.assertNotIn('A2', out['cola'])
            self.assertLessEqual({otra, ingles}, ca.discarded_isbns())
            self.assertNotIn(vacia, ca.discarded_isbns())
            # Si más tarde sí vale, el motivo antiguo desaparece.
            self.assertEqual(ca.record_rejections(hoy, [], {otra}), 1)

    def test_internal_amazon_roots_and_regional_literatures_are_not_subjects(self):
        internal = {'displayName': 'Self Service', 'ancestor': {'displayName': 'Special Features Stores',
                                                                'ancestor': {'displayName': 'Arborist Merchandising Root'}}}
        # Mitología e informática siguen sin materia propia (revisión p12): las decide un nodo hermano.
        cases = {'Lingüística': ['Ensayo'], 'Literatura europea': [],
                 'Mitos, leyendas y sagas': [], 'Programación y desarrollo de software': []}
        for node, subjects in cases.items():
            with self.subTest(node):
                record = ca.to_record({'item': item(nodes=[internal, {'displayName': node}])}, '2026-11-06')
                self.assertEqual(record['materias'], subjects)

    def test_a_department_is_the_last_resort_and_never_for_textbooks(self):
        # 25/12: «Humor» o «Salud, familia y desarrollo personal» a secas dejaban el libro fuera de la web.
        cases = ((['Humor'], ['Humor']), (['Salud, familia y desarrollo personal'], ['Autoayuda']),
                 (['Mente, cuerpo y espiritualidad'], ['Religión y espiritualidad']),
                 (['Economía y empresa', 'Derecho'], ['Derecho']),  # lo concreto manda
                 (['Libros de texto sobre nutrición', 'Salud, familia y desarrollo personal'], []))
        for nodes, subjects in cases:
            with self.subTest(nodes):
                record = ca.to_record({'item': item(nodes=[{'displayName': n} for n in nodes])}, '2026-12-25')
                self.assertEqual(record['materias'], subjects)
                if subjects:
                    from reading_intake_pipeline import classify
                    found = classify(dict(record), {'categorias': [], 'libros': [], 'libro_categorias': []})
                    self.assertTrue(found, nodes)

    def test_stapled_and_cloth_books_are_print_editions(self):
        for binding, fmt in (('Grapado', 'tapa-blanda'), ('Libro de tela', 'tapa-dura')):
            with self.subTest(binding):
                self.assertEqual(ca.to_record({'item': item(binding=binding)}, '2026-11-06')['formato_edicion'], fmt)

    def test_unmapped_node_goes_to_review_and_missing_node_is_retried(self):
        rows = [item('B1', isbn('978841111121'), title='Uno', nodes=[{'displayName': 'Nodo raro'}]),
                item('B2', isbn('978841111122'), title='Dos', nodes=[])]
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            (Path(tmp) / 'raw').mkdir()
            (Path(tmp) / 'raw' / '2026-11-06.jsonl').write_text(
                ''.join(json.dumps({'nodo': '1', 'ruta': [], 'item': r}) + '\n' for r in rows), encoding='utf-8')
            out = ca.transformar('2026-11-06', {'libros': []})
        motives = sorted(f['motivo'] for f in out['fallos'])
        self.assertEqual(motives, ['materia sin mapear', 'sin materia'])
        self.assertEqual(ca.summarize(out['fallos'])['nodos_sin_mapear'], {'Nodo raro': 1})
        self.assertTrue('sin materia'.startswith(ca.RETRYABLE))
        self.assertFalse(motives[0].startswith(ca.RETRYABLE))

    def test_same_asin_keeps_the_appearance_with_subjects(self):
        bare = item('B1', isbn('978841111121'), title='Uno', nodes=[])
        full = item('B1', isbn('978841111121'), title='Uno')
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            (Path(tmp) / 'raw').mkdir()
            (Path(tmp) / 'raw' / '2026-11-06.jsonl').write_text(
                ''.join(json.dumps({'nodo': '1', 'ruta': [], 'item': r}) + '\n' for r in (bare, full)), encoding='utf-8')
            out = ca.transformar('2026-11-06', {'libros': []})
        self.assertEqual([f['motivo'] for f in out['fallos']], [])
        self.assertEqual(out['leidos'], 1)

    def test_a_cut_line_or_an_item_without_asin_does_not_stop_the_phase(self):
        """Casos 17 y 18 de la ronda 2: un corte a mitad de escritura y un item sin ASIN."""
        good = [item('C1', isbn('978841111131'), title='Uno'), item('C2', isbn('978841111132'), title='Dos')]
        lines = [json.dumps({'nodo': '1', 'ruta': [], 'item': r}) for r in good]
        nameless = dict(good[0])
        nameless.pop('asin')
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            (Path(tmp) / 'raw').mkdir()
            (Path(tmp) / 'raw' / '2026-11-06.jsonl').write_text(
                lines[0] + '\n' + json.dumps({'item': nameless}) + '\n' + lines[1] + '\n' + lines[1][:40],
                encoding='utf-8')
            out = ca.transformar('2026-11-06', {'libros': []})
        self.assertEqual(out['leidos'], 2)
        self.assertEqual(sorted(f['motivo'] for f in out['fallos']),
                         ['línea 2 del raw sin ASIN', 'línea 4 del raw ilegible'])

    def test_an_item_with_an_unexpected_shape_is_set_aside_and_retried(self):
        """R2-01/R2-11 GPT (26/11): un tipo raro en un resultado (idioma como entero, ASIN como lista) aparta ese ASIN."""
        good = [item('D1', isbn('978841111141'), title='Uno'), item('D2', isbn('978841111142'), title='Dos'),
                item('D3', isbn('978841111143'), title='Tres')]
        odd = item('D4', isbn('978841111144'), title='Cuatro')
        listed = dict(good[0], asin=['D9'])
        rows = good[:1] + [odd, listed] + good[1:]
        real = ca.to_record

        def to_record(entry, *args):
            if entry['item']['asin'] == 'D4':
                raise TypeError('idioma 7')
            return real(entry, *args)
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            (Path(tmp) / 'raw').mkdir()
            (Path(tmp) / 'raw' / '2026-11-06.jsonl').write_text(
                ''.join(json.dumps({'nodo': '1', 'ruta': [], 'item': r}) + '\n' for r in rows), encoding='utf-8')
            with patch.object(ca, 'to_record', to_record):
                out = ca.transformar('2026-11-06', {'libros': []})
        self.assertEqual(out['leidos'], 4)  # D1-D4; el de ASIN en lista no cuenta
        motives = sorted(f['motivo'] for f in out['fallos'])
        self.assertEqual(motives, ['error inesperado: TypeError: idioma 7', 'línea 3 del raw sin ASIN'])
        self.assertTrue(motives[0].startswith(ca.RETRYABLE))


class FakeProvider:
    """Nodo raíz lleno (10 páginas de 10) que se parte en dos hijos con pocos resultados."""

    def __init__(self):
        self.calls = []

    def headers(self):
        return {}

    def post(self, url, body, headers):
        self.calls.append(url)
        if url == ca.NODES:
            return {'browseNodesResult': {'browseNodes': [{'children': [
                {'id': '11', 'displayName': 'Thriller'}, {'id': '12', 'displayName': 'Romántica'}]}]}}
        node, page = body['browseNodeId'], body['itemPage']
        n = 10 if node == ca.BOOKS_NODE else 3
        return {'searchResult': {'items': [{'asin': f'{node}-{page}-{i}'} for i in range(n)]}}


class Sellos(unittest.TestCase):
    def test_walks_publishers_until_old_books_and_learns_new_imprints(self):
        class Brands:
            def __init__(self):
                self.calls = []

            def headers(self):
                return {}

            def post(self, url, body, headers):
                self.calls.append((body['brand'], body['itemPage']))
                if body['brand'] == 'Faro':  # página 1 nueva, página 2 ya vieja: no hay página 3
                    day = '2026-11-01' if body['itemPage'] == 1 else '2025-01-01'
                    rows = [item(f'F{body["itemPage"]}{i}', isbn(f'97884{body["itemPage"]}{i:06d}'), date=day,
                                 publisher='Faro Infantil' if i else 'Sello Nuevo') for i in range(10)]
                else:
                    rows = [item('E1', isbn('978014000001'), lang='Inglés', publisher='Penguin UK')]
                return {'searchResult': {'items': rows}}

        prov = Brands()
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            out = ca.por_sellos(prov, 'tag-21', '2026-11-06', names=['Editorial Faro', 'Otra'])
            learned = json.loads((Path(tmp) / 'sellos.json').read_text(encoding='utf-8'))
        # Los estériles prueban una vez la escritura con «Editorial» antes de reposar.
        self.assertEqual(prov.calls, [('Faro', 1), ('Faro', 2), ('Otra', 1), ('Sello Nuevo', 1), ('Editorial Otra', 1),
                                      ('Editorial Sello Nuevo', 1)])
        self.assertEqual(learned, {'sello nuevo': 'Sello Nuevo'})  # «Faro Infantil» ya lo cubre «Faro»
        self.assertEqual((out['sellos_leidos'], out['sellos_nuevos'], out['sellos_pendientes']), (5, 1, 0))

    def test_page_without_spanish_books_stops_the_publisher_and_errors_requeue_once(self):
        class Mixed:
            def __init__(self):
                self.calls = []

            def headers(self):
                return {}

            def post(self, url, body, headers):
                self.calls.append((body['brand'], body['itemPage']))
                if body['brand'] == 'Roto':
                    raise RuntimeError('Amazon Creators HTTP 500')
                return {'searchResult': {'items': [item(f'E{i}', isbn(f'97802{i:07d}'), lang='Inglés', date='2027-08-01')
                                                   for i in range(10)]}}

        prov = Mixed()
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            out = ca.por_sellos(prov, 'tag-21', '2026-11-06', names=['Minotauro', 'Roto'])
        self.assertEqual(prov.calls, [('Minotauro', 1), ('Roto', 1), ('Editorial Minotauro', 1), ('Roto', 1)])
        self.assertEqual((out['sellos_leidos'], out['errores']), (4, 2))

    def test_sterile_publisher_rests_and_is_asked_again_after_the_rest(self):
        class English(FakeProvider):
            def __init__(self):
                self.calls = []

            def post(self, url, body, headers):
                self.calls.append(body['brand'])
                return {'searchResult': {'items': [item('E1', isbn('9780200000001'), lang='Inglés', date='2026-11-01')]}}

        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            prov = English()
            ca.por_sellos(prov, 'tag-21', '2026-11-06', names=['Minotauro'])
            out = ca.por_sellos(prov, 'tag-21', '2026-11-07', names=['Minotauro'])
            self.assertEqual((prov.calls, out['sellos_saltados']), (['Minotauro', 'Editorial Minotauro'], 1))
            ca.por_sellos(prov, 'tag-21', '2026-11-28', names=['Minotauro'])
            self.assertEqual(prov.calls[2:], ['Minotauro', 'Editorial Minotauro'])

    def test_sterile_spelling_tries_the_unaccented_one_and_remembers_it(self):
        class Accent(FakeProvider):
            def __init__(self):
                self.calls = []

            def post(self, url, body, headers):
                self.calls.append(body['brand'])
                if body['brand'] == 'Plaza & Janes':
                    return {'searchResult': {'items': [item('P1', isbn('978840100000'), date='2026-11-01', publisher='PLAZA & JANES')]}}
                return {'searchResult': {'items': [item('K1', '0000000000000', date='2026-11-01', publisher='Plaza & Janés')]}}  # solo Kindle

        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            prov = Accent()
            out = ca.por_sellos(prov, 'tag-21', '2026-11-06', names=['Plaza & Janés'])
            self.assertEqual(prov.calls, ['Plaza & Janés', 'Plaza & Janes'])
            self.assertEqual(out['libros_es'], 2)
            memory = json.loads((Path(tmp) / 'rendimiento-sellos.json').read_text(encoding='utf-8'))
            self.assertEqual(memory['plaza janes']['consulta'], 'Plaza & Janes')
            ca.por_sellos(prov, 'tag-21', '2026-11-07', names=['Plaza & Janés'])
            self.assertEqual(prov.calls[2:], ['Plaza & Janes'])  # al día siguiente, directo a la buena


    def test_full_publisher_is_split_by_category_and_the_category_classifies(self):
        # Planeta el 07/11: 100 plazas de preventas de 2027 y ni un libro de esta semana.
        class Big(FakeProvider):
            def __init__(self):
                self.calls = []

            def post(self, url, body, headers):
                if url == ca.NODES:
                    self.calls.append(('NODES', body['browseNodeIds'][0]))
                    return {'browseNodesResult': {'browseNodes': [{'children': [
                        {'id': '21', 'displayName': 'Thriller'}, {'id': '22', 'displayName': 'Romántica'},
                        {'id': '23', 'displayName': 'Calendarios y agendas'}]}]}}
                node, page = body.get('browseNodeId'), body['itemPage']
                self.calls.append((body['brand'], node, page))
                if node is None:
                    return {'searchResult': {'items': [item(f'P{page}{i}', isbn(f'97884{page:02d}{i:05d}'),
                                                            date='2027-05-01', publisher='Grande') for i in range(10)]}}
                return {'searchResult': {'items': [item(f'N{node}{i}', isbn(f'978849{node}{i:04d}'), date='2026-11-06',
                                                        publisher='Grande') for i in range(3)]}}

        prov = Big()
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            out = ca.por_sellos(prov, 'tag-21', '2026-11-06', names=['Grande'], retry_budget=0)
            raw = [json.loads(line) for line in
                   (Path(tmp) / 'raw' / '2026-11-06.jsonl').read_text(encoding='utf-8').splitlines()]
            memory = json.loads((Path(tmp) / 'rendimiento-sellos.json').read_text(encoding='utf-8'))
        self.assertEqual(prov.calls, [('Grande', None, p) for p in range(1, 11)] + [
            ('NODES', ca.CATEGORIES_NODE), ('Grande', '21', 1), ('Grande', '22', 1)])  # sin calendarios
        self.assertEqual({r['nodo']: r['ruta'] for r in raw if r['ruta']},
                         {'sello:Grande>21': ['Thriller'], 'sello:Grande>22': ['Romántica']})
        self.assertEqual((out['sellos_llenos'], out['particiones'], out['peticiones'], out['particiones_pendientes']),
                         (1, 2, 13, 0))
        self.assertEqual(memory['grande']['particion'], {'libros_es': 106, 'ultima': '2026-11-06'})
        self.assertNotIn('saltar_hasta', memory['grande'])

    def test_the_walk_resumes_in_the_next_batch_and_restarts_only_when_finished(self):
        # Cada lote de la noche es un runner nuevo: el recorrido vive en recorrido-sellos.json (catalogo-estado).
        class Small(FakeProvider):
            def __init__(self):
                self.calls = []

            def post(self, url, body, headers):
                brand = body['brand']
                self.calls.append(brand)
                return {'searchResult': {'items': [item(brand + str(i), isbn(f'97884{ord(brand[0]):03d}{i:04d}'),
                                                        publisher=brand) for i in range(3)]}}

        prov = Small()
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)

            def walk(day, budget):
                return ca.por_sellos(prov, 'tag-21', day, max_requests=budget, names=['Alba', 'Bruma', 'Cierzo'],
                                     retry_budget=0)
            first = walk('2026-11-06', 1)
            self.assertEqual((prov.calls, first['sellos_pendientes']), (['Alba'], 2))
            second = walk('2026-11-06', 10)
            self.assertEqual((prov.calls[1:], second['sellos_leidos'], second['peticiones']), (['Bruma', 'Cierzo'], 2, 2))
            self.assertEqual(walk('2026-11-06', 10)['peticiones'], 0)  # terminado hoy: no se repite
            prov.calls.clear()
            walk('2026-11-07', 1)
            third = walk('2026-11-07', 10)
            self.assertEqual((prov.calls, third['recorrido_desde']), (['Alba', 'Bruma', 'Cierzo'], '2026-11-07'))


class Priorizar(unittest.TestCase):
    def test_lo_que_sale_a_mas_de_seis_meses_no_se_publica(self):
        for relleno in ('2079-01-02', '2027-05-09'):
            with self.assertRaisesRegex(ca.Rejected, 'más de seis meses'):
                ca.to_record({'item': item(date=relleno)}, '2026-11-06')
        self.assertEqual(ca.to_record({'item': item(date='2027-05-08')}, '2026-11-06')['fecha_publicacion_edicion'], '2027-05-08')

    def test_una_fecha_imposible_no_tumba_el_lote(self):
        """R4-02 GPT: 2026-11-31 tiene la forma AAAA-MM-DD y no existe; ordenar por cercanía lanzaba ValueError."""
        for malo in ('2026-11-31', '2027-02-29', '2026-13-01'):
            with self.subTest(fecha=malo):
                buena = ca.to_record({'item': item(asin='B000000002', ean=isbn('978841234568'))}, '2026-11-06')
                rota = dict(buena, asin='B000000003', isbn13='9788412345999', fecha_publicacion_edicion=malo)
                chosen, deferred = ca.priorizar([rota, buena], '2026-11-06', 1)
                self.assertEqual([r['asin'] for r in chosen], ['B000000002'])
                with self.assertRaises(ca.Rejected):
                    ca.to_record({'item': item(date=malo)}, '2026-11-06')
                self.assertIsNone(ca.dia_valido(malo))
        self.assertEqual(ca.dia_valido('2028-02-29T00:00:00Z'), '2028-02-29')
        from reading_ttl_source import ttl_publication_date
        self.assertIsNone(ttl_publication_date('<dt>Fecha publicación</dt><dd>31-11-2026</dd>'))

    def test_publisher_legal_form_and_prefix_are_stripped_before_matching(self):
        clean = lambda n: ca.PREFIX.sub('', ca.LEGAL_FORM.sub('', n).strip(' ,'))
        self.assertEqual(clean('Norma Editorial, S.a.'), 'Norma Editorial')
        self.assertEqual(clean('Tusquets Editores S.a.'), 'Tusquets Editores')
        self.assertEqual(clean('Editorial Minuscula, S.l.u.'), 'Minuscula')
        self.assertEqual(clean('Ediciones B, SA'), 'Ediciones B')
        self.assertEqual(clean('La Galera, SAU'), 'La Galera')
        self.assertEqual(clean('Penguin Random House Grupo Editorial S.a.s'), 'Penguin Random House Grupo Editorial')
        self.assertEqual(clean('Salamandra'), 'Salamandra')
        self.assertEqual(clean('Ediciones SM'), 'Ediciones SM')

    def test_composite_directory_names_are_asked_one_imprint_at_a_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK, root = Path(tmp), ca.ROOT
            ca.ROOT = Path(tmp)
            (Path(tmp) / 'data').mkdir()
            (Path(tmp) / 'data' / 'editoriales.json').write_text(json.dumps({'publishers': [
                {'name': 'Grupo Almuzara — Almuzara/Berenice'}, {'name': 'Pie de Mosca / MilMadres'},
                {'name': 'Sexto Piso'}, {'name': 'almuzara'}, {'name': 'Sexto Piso / Berenice'}]}), encoding='utf-8')
            try:
                names = ca.seller_names()
            finally:
                ca.ROOT = root
        self.assertEqual(names, ['Grupo Almuzara', 'Almuzara', 'Berenice', 'Pie de Mosca', 'MilMadres', 'Sexto Piso'])

    def test_sales_rank_ignores_booleans_and_reads_digit_strings(self):
        rank = lambda r: ca.sales_rank({'item': {'browseNodeInfo': {'websiteSalesRank': {'salesRank': r}}}})
        self.assertEqual([rank(True), rank('12'), rank(0), rank(-3), rank(None), rank(7)],
                         [float('inf'), 12, float('inf'), float('inf'), float('inf'), 7])

    def test_juvenile_audience_is_not_a_juvenile_novel_for_non_fiction(self):
        """El nodo raíz «Libros juveniles» es público: con no ficción y sin ficción queda «Juvenil» (sección),
        no «Novela juvenil» (B0HPDWJ7SJ, «Manifiesto comunista», 2026-11-16)."""
        self.assertEqual(ca.public_subjects(['Cómic y novela gráfica', 'Filosofía', 'Novela juvenil', 'Ensayo']),
                         ['Cómic y novela gráfica', 'Filosofía', 'Juvenil', 'Ensayo'])
        self.assertEqual(ca.public_subjects(['Novela juvenil', 'Historia', 'Aventuras']),
                         ['Novela juvenil', 'Historia', 'Aventuras'])
        self.assertEqual(ca.public_subjects(['Novela juvenil']), ['Novela juvenil'])

    def test_branch_order_does_not_change_subjects(self):
        juvenil = {'displayName': 'Juvenil', 'contextFreeName': 'Libros juveniles'}
        branches = [{'displayName': 'Thriller', 'ancestor': {'displayName': 'Novela negra'}},
                    {'displayName': 'Paranormal', 'contextFreeName': 'Novelas románticas y paranormales para jóvenes',
                     'ancestor': juvenil}, {'displayName': 'Sin ancestro'}]
        first = ca.node_subjects({'browseNodeInfo': {'browseNodes': branches}})
        self.assertEqual(first, ca.node_subjects({'browseNodeInfo': {'browseNodes': branches[::-1]}}))
        self.assertEqual(len(first), len(set(first)))

    def test_new_and_upcoming_first_then_backlist(self):
        rows = [{'isbn13': d, 'fecha_publicacion_edicion': d} for d in
                ('2019-05-01', '2026-10-01', '2027-02-01', '2028-06-01', '2026-11-20')]
        chosen, deferred = ca.priorizar(rows, '2026-11-06', 4)
        # Todo lo que está por salir, de lo más cercano a lo más lejano; después, lo ya salido.
        self.assertEqual([r['isbn13'] for r in chosen], ['2026-11-20', '2027-02-01', '2028-06-01', '2026-10-01'])
        self.assertEqual([r['isbn13'] for r in deferred], ['2019-05-01'])

    def test_backlist_goes_by_author_completing_each_one(self):
        def row(name, author, rank):
            return {'isbn13': name, 'autores': [author], 'fecha_publicacion_edicion': '2001-01-01',
                    'item': {'browseNodeInfo': {'websiteSalesRank': {'salesRank': rank}}}}
        rows = [row('a1', 'A', 10), row('b1', 'B', 20), row('a2', 'A', 900), row('b2', 'B', 30), row('c1', 'C', 5)]
        chosen, _ = ca.priorizar(rows, '2026-11-06', 5)
        self.assertEqual([r['isbn13'] for r in chosen], ['c1', 'a1', 'a2', 'b1', 'b2'])

    def test_backlist_tiers_fresh_authors_then_authors_with_page_then_new(self):
        def row(name, author, day, rank):
            return {'isbn13': name, 'autores': [author], 'fecha_publicacion_edicion': day,
                    'item': {'browseNodeInfo': {'websiteSalesRank': {'salesRank': rank}}}}
        rows = [row('nuevo', 'Nueva', '2001-01-01', 1), row('ficha', 'Fichada', '2001-01-01', 50),
                row('obra', 'Novel', '2001-01-01', 9000), row('hoy', 'Novel', '2026-11-10', 5)]
        chosen, _ = ca.priorizar(rows, '2026-11-06', 4, ['Fichada'])
        self.assertEqual([r['isbn13'] for r in chosen], ['hoy', 'obra', 'ficha', 'nuevo'])

    def test_negative_quota_takes_nothing_and_defers_everything(self):
        rows = [{'isbn13': 'x1', 'fecha_publicacion_edicion': '2001-01-01'}, {'isbn13': 'x2', 'fecha_publicacion_edicion': '2001-01-01'}]
        chosen, deferred = ca.priorizar(rows, '2026-11-06', -1)
        self.assertEqual((chosen, len(deferred)), ([], 2))

    def test_a_repeated_isbn_takes_one_slot_and_an_impossible_date_is_not_fresh(self):
        rows = [{'isbn13': 'r1', 'fecha_publicacion_edicion': '2026-11-10'}, {'isbn13': 'r1', 'fecha_publicacion_edicion': '2026-11-10'},
                {'isbn13': 'bad', 'fecha_publicacion_edicion': '2026-11-31'}, {'isbn13': 'r2', 'fecha_publicacion_edicion': '2026-11-12'}]
        chosen, deferred = ca.priorizar(rows, '2026-11-06', 3)
        self.assertEqual([r['isbn13'] for r in chosen], ['r1', 'r2', 'bad'])
        self.assertEqual(deferred, [])

    def test_each_day_gets_one_book_per_genre_before_a_second_of_any(self):
        def row(name, day, genre, rank):
            return {'isbn13': name, 'fecha_publicacion_edicion': day, 'materias': [genre],
                    'item': {'browseNodeInfo': {'websiteSalesRank': {'salesRank': rank}}}}
        rows = [row('T1', '2026-11-07', 'Thriller', 10), row('T2', '2026-11-07', 'Thriller', 20),
                row('T3', '2026-11-07', 'Thriller', 30), row('R1', '2026-11-07', 'Romántica', 500),
                row('T8', '2026-11-08', 'Thriller', 5), row('A5', '2026-11-05', 'Autoayuda', 900)]
        chosen, deferred = ca.priorizar(rows, '2026-11-06', 4)
        # Esta semana: el thriller más vendido de mañana y la romántica, el del día siguiente y los otros dos thrillers
        # de mañana; lo que salió ayer, detrás.
        self.assertEqual([r['isbn13'] for r in chosen], ['T1', 'R1', 'T8', 'T2'])
        self.assertEqual([r['isbn13'] for r in deferred], ['T3', 'A5'])

    def test_a_week_is_finished_before_the_next_one_starts(self):
        rows = [{'isbn13': n, 'fecha_publicacion_edicion': d, 'materias': [g]} for n, d, g in (
            ('otra semana', '2026-11-13', 'Romántica'), ('misma 1', '2026-11-12', 'Thriller'), ('misma 2', '2026-11-12', 'Thriller'))]
        chosen, _ = ca.priorizar(rows, '2026-11-06', 3)
        self.assertEqual([r['isbn13'] for r in chosen], ['misma 1', 'misma 2', 'otra semana'])

    def test_backlist_goes_by_amazon_sales_rank_after_new_releases(self):
        ranked = lambda d, r: {'isbn13': d, 'fecha_publicacion_edicion': d,
                               'item': {'browseNodeInfo': {'websiteSalesRank': {'salesRank': r}}} if r else {}}
        rows = [ranked('2019-05-01', 900), ranked('2015-01-01', 12), ranked('2020-01-01', None), ranked('2026-11-01', 50000)]
        chosen, _ = ca.priorizar(rows, '2026-11-06', 4)
        self.assertEqual([r['isbn13'] for r in chosen], ['2026-11-01', '2015-01-01', '2019-05-01', '2020-01-01'])


class FakeAmazon(FakeProvider):
    """getItems por ASIN (= ISBN-10 del papel) y búsqueda «a|b|…» con el tope real de 10 resultados; `noise`
    resultados ajenos delante, como cuando un ISBN trae otras ediciones."""

    def __init__(self, have=(), noise=0):
        super().__init__()
        self.have, self.noise = set(have), noise

    def post(self, url, body, headers):
        if url == ca.ITEMS:
            self.calls.append(('getitems', list(body['itemIds'])))
            assert body['itemIdType'] == 'ASIN'
            own = {ca.isbn10(b): b for b in self.have}
            return {'itemsResult': {'items': [item(a, own[a]) for a in body['itemIds'] if a in own]}}
        asked = body['keywords'].split('|')
        self.calls.append(('busqueda', asked))
        noise = [item('B9%08d' % n, isbn('979000000%03d' % n)) for n in range(self.noise)]
        return {'searchResult': {'items': (noise + [item('A' + b[-9:], b) for b in asked if b in self.have])[:10]}}


class Semillas(unittest.TestCase):
    def test_sitemap_seeds_only_new_entries_and_go_ten_per_request_by_their_route(self):
        from reading_ttl_source import SITEMAP_INDEX
        books = [isbn('978841111%03d' % n) for n in range(12)]
        b979 = [isbn('979131111%03d' % n) for n in range(3)]
        pages = {SITEMAP_INDEX: '<sitemapindex><loc>https://www.todostuslibros.com/sitemap/1.xml</loc></sitemapindex>',
                 'https://www.todostuslibros.com/sitemap/1.xml': ''.join(
                     f'<loc>https://www.todostuslibros.com/libros/x_{b}</loc>' for b in books[:11] + b979)}

        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            self.assertEqual(ca.semillas_ttl(pages.get, '2026-11-06', {books[0]}), 13)  # el del catálogo no
            prov = FakeAmazon(have=books[1:4] + b979[:1])
            with (Path(tmp) / 'raw.jsonl').open('w', encoding='utf-8') as out:
                res = ca.por_isbn(prov, 'tag', '2026-11-06', out, 5)
            self.assertEqual({k: res[k] for k in ('peticiones', 'debidas', 'encontradas', 'ajenos', 'lotes_fallidos', 'en_cola')},
                             {'peticiones': 2, 'debidas': 13, 'encontradas': 4, 'ajenos': 0, 'lotes_fallidos': 0, 'en_cola': 9})
            self.assertEqual(res['por_via'], {'getitems': {'peticiones': 1, 'encontradas': 3},
                                              'busqueda': {'peticiones': 1, 'encontradas': 1}})
            self.assertEqual(res['rendimiento'], 2.0)
            # 978 → sus ISBN-10 en getItems; 979 (sin ISBN-10) → una búsqueda «|».
            self.assertEqual(sorted(prov.calls[0][1]) if prov.calls[0][0] == 'getitems' else None,
                             sorted(ca.isbn10(b) for b in books[1:11]))
            self.assertEqual(sorted(prov.calls[1][1]), sorted(b979))
            state = json.loads(ca.seeds_path().read_text(encoding='utf-8'))
            self.assertTrue(all(r['siguiente'] == '2026-11-07' for r in state['cola'].values()))
            # Al día siguiente el sitemap trae una ficha más: solo entra esa.
            pages['https://www.todostuslibros.com/sitemap/1.xml'] += f'<loc>https://www.todostuslibros.com/libros/x_{books[11]}</loc>'
            self.assertEqual(ca.semillas_ttl(pages.get, '2026-11-07', set()), 1)


    SITEMAP = 'https://www.todostuslibros.com/sitemap/1.xml'

    def pages(self, books):
        from reading_ttl_source import SITEMAP_INDEX
        return {SITEMAP_INDEX: f'<sitemapindex><loc>{self.SITEMAP}</loc></sitemapindex>',
                self.SITEMAP: ''.join(f'<loc>https://www.todostuslibros.com/libros/x_{b}</loc>' for b in books)}

    def test_reordered_or_rewritten_sitemap_only_adds_unseen_and_never_discarded(self):
        books = [isbn('978841111%03d' % n) for n in range(6)]
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            self.assertEqual(ca.semillas_ttl(self.pages(books[:3]).get, '2026-11-06', set()), 3)
            state = json.loads(ca.seeds_path().read_text(encoding='utf-8'))
            state['cola'].pop(books[0])  # encontrado: ya no está en la cola
            ca.write_json(ca.seeds_path(), state)
            ca.discarded_path().write_text(json.dumps({'isbn13': books[4], 'motivo': 'x'}) + '\n', encoding='utf-8')
            # Misma longitud, otro orden y una ficha sustituida: entra solo la nueva.
            rewritten = [books[3], books[2], books[1], books[0], books[4]]
            self.assertEqual(ca.semillas_ttl(self.pages(rewritten).get, '2026-11-07', set()), 1)
            self.assertIn(books[3], json.loads(ca.seeds_path().read_text(encoding='utf-8'))['cola'])

    def test_other_editions_do_not_count_as_found(self):
        for wanted in (isbn('978841111200'), isbn('979131111200')):  # getItems y búsqueda
            other = isbn('978841111201')

            class Prov(FakeProvider):
                def post(self, url, body, headers):
                    items = [item('B9', other)]
                    return {'itemsResult': {'items': items}} if url == ca.ITEMS else {'searchResult': {'items': items}}

            with self.subTest(wanted=wanted), tempfile.TemporaryDirectory() as tmp:
                ca.WORK = Path(tmp)
                ca.semillas_ttl(self.pages([wanted]).get, '2026-11-06', set())
                raw = Path(tmp) / 'raw.jsonl'
                with raw.open('w', encoding='utf-8') as out:
                    res = ca.por_isbn(Prov(), 'tag', '2026-11-06', out, 5)
                self.assertEqual((res['encontradas'], res['ajenos'], res['en_cola']), (0, 1, 1))
                self.assertEqual(raw.read_text(encoding='utf-8'), '')

    def test_seed_left_out_by_a_full_search_is_asked_again_today_without_spending_a_retry(self):
        # Medido el 2026-11-07 con la API real: 8 de 10 búsquedas de 979 volvían llenas y 5 de 100 pedidos
        # quedaban fuera por el tope; preguntados de nuevo, aparecían.
        seeds = [isbn('979131111%03d' % n) for n in range(10)]
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_ttl(self.pages(seeds).get, '2026-11-06', set())
            prov = FakeAmazon(have=seeds[:9], noise=1)  # 1 ajeno + 9 propios = 10: el último pedido no cabe
            with (Path(tmp) / 'raw.jsonl').open('w', encoding='utf-8') as out:
                res = ca.por_isbn(prov, 'tag', '2026-11-06', out, 5)
            # Ese hueco no prueba que Amazon no tenga el ISBN: se repite hoy, sin gastar reintento, y no aparece.
            self.assertEqual([c[0] for c in prov.calls], ['busqueda', 'busqueda'])
            self.assertEqual(len(prov.calls[1][1]), 1)
            self.assertEqual(res['por_via']['busqueda']['desplazadas'], 1)
            row = json.loads(ca.seeds_path().read_text(encoding='utf-8'))['cola']
            self.assertEqual({k: row[k]['intentos'] for k in row}, {prov.calls[1][1][0]: 1})
            # Si Amazon sí lo tiene, la repetición lo encuentra el mismo día.
            prov = FakeAmazon(have=seeds, noise=1)
            ca.semillas_ttl(self.pages(seeds).get, '2026-11-06', set())
            ca.write_json(ca.seeds_path(), {'cola': {b: {'primera': '2026-11-06', 'intentos': 0, 'siguiente': '2026-11-06'}
                                                     for b in seeds}})
            with (Path(tmp) / 'raw.jsonl').open('w', encoding='utf-8') as out:
                res = ca.por_isbn(prov, 'tag', '2026-11-06', out, 5)
            self.assertEqual((res['encontradas'], res['en_cola'], res['peticiones']), (10, 0, 2))

    def test_budget_ending_before_the_crowded_retry_leaves_the_seed_untouched_for_tomorrow(self):
        seeds = [isbn('979131111%03d' % n) for n in range(10)]
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_ttl(self.pages(seeds).get, '2026-11-06', set())
            with (Path(tmp) / 'raw.jsonl').open('w', encoding='utf-8') as out:
                res = ca.por_isbn(FakeAmazon(have=seeds, noise=1), 'tag', '2026-11-06', out, 1)
            self.assertEqual((res['peticiones'], res['encontradas'], res['en_cola']), (1, 9, 1))
            row = next(iter(json.loads(ca.seeds_path().read_text(encoding='utf-8'))['cola'].values()))
            self.assertEqual((row['intentos'], row['siguiente']), (0, '2026-11-06'))

    def test_failing_batch_is_split_and_the_bad_isbn_finally_discarded(self):
        good, bad = [isbn('979131111300'), isbn('979131111301')], isbn('979131111302')

        class Prov(FakeProvider):
            def post(self, url, body, headers):
                self.calls.append(body['keywords'])
                if bad in body['keywords']:
                    raise RuntimeError('HTTP 500')
                return {'searchResult': {'items': [item('A' + b[-9:], b) for b in body['keywords'].split('|')]}}

        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_ttl(self.pages(good + [bad]).get, '2026-11-01', set())
            prov = Prov()
            with (Path(tmp) / 'raw.jsonl').open('w', encoding='utf-8') as out:
                for day in ('2026-11-01', '2026-11-02', '2026-11-03', '2026-11-04'):
                    res = ca.por_isbn(prov, 'tag', day, out, 10)
            self.assertEqual(len(prov.calls[0].split('|')), 3)  # dos fallos juntos, después sueltos
            self.assertEqual(len(prov.calls), 6)
            self.assertTrue(all('|' not in call for call in prov.calls[2:]))
            self.assertEqual(res['en_cola'], 0)
            log = [json.loads(line) for line in ca.discarded_path().read_text(encoding='utf-8').splitlines()]
            self.assertEqual([(r['isbn13'], r['motivo'][:15]) for r in log], [(bad, 'error de Amazon')])


class SemillasAutores(unittest.TestCase):
    AUTHORS = [{'slug': 'benito-perez-galdos', 'nombre': 'Benito Pérez Galdós'}, {'slug': 'ana-ruiz', 'nombre': 'Ana Ruiz'}]

    class Prov(FakeProvider):
        def __init__(self, pages):
            super().__init__()
            self.pages = pages

        def post(self, url, body, headers):
            self.calls.append((body['author'], body['itemPage']))
            return {'searchResult': {'items': self.pages.get((body['author'], body['itemPage']), [])}}

    def test_only_paper_spanish_editions_by_that_author_and_not_known(self):
        good, known, foreign_isbn = isbn('978841000001'), isbn('978841000002'), isbn('978030000003')
        results = [item(ean=good), item(ean=known),
                   item(ean=isbn('978841000004'), authors=(('Pérez Galdós, Benito', 'Traductor'),)),
                   item(ean=isbn('978841000005'), authors=(('Galdós, Pedro', 'Autor'),)),
                   item(ean=isbn('978841000006'), binding='Versión Kindle'),
                   item(ean=isbn('978841000007'), lang='Inglés'),
                   item(ean=foreign_isbn, lang=None), item(ean=isbn('978841000008'), lang=None)]
        prov = self.Prov({('Benito Pérez Galdós', 1): results})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            report = ca.semillas_autores(prov, 'tag-21', '2026-11-23', {known}, self.AUTHORS, max_requests=10)
            state = json.loads((Path(tmp) / 'semillas.json').read_text(encoding='utf-8'))
        self.assertEqual(sorted(state['cola']), sorted([good, isbn('978841000008')]))
        self.assertEqual(state['cola'][good]['fuente'], 'autor')
        self.assertEqual(state['cola'][good]['autor'], 'benito-perez-galdos')
        self.assertEqual(report['nuevas'], 2)
        self.assertEqual(state['autores'], {'benito-perez-galdos': '2026-11-23', 'ana-ruiz': '2026-11-23'})
        self.assertEqual(prov.calls, [('Ana Ruiz', 1), ('Benito Pérez Galdós', 1)])  # página corta: no pide la 2

    def test_least_covered_authors_go_first_among_those_due(self):
        prov = self.Prov({})
        cobertura = {ca.key('Benito Pérez Galdós'): 20, ca.key('Ana Ruiz'): 1}
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_autores(prov, 'tag-21', '2026-12-15', set(), self.AUTHORS, max_requests=10, cobertura=cobertura)
        self.assertEqual([c[0] for c in prov.calls], ['Ana Ruiz', 'Benito Pérez Galdós'])

    def test_authors_of_new_releases_go_first_even_without_a_page(self):
        books = [{'fecha_publicacion': '2026-12-20', 'autores': ['Ana Ruiz', 'Nuevo Autor']},
                 {'fecha_publicacion': '2001-01-01', 'autores': ['Benito Pérez Galdós']}]
        first = ca.autores_de_novedades(books, self.AUTHORS, '2026-12-13')
        self.assertEqual([a['slug'] for a in first], ['ana-ruiz', 'n-' + ca.key('Nuevo Autor')])
        prov = self.Prov({})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_autores(prov, 'tag-21', '2026-12-13', set(), self.AUTHORS, max_requests=10, first=first)
            state = json.loads((Path(tmp) / 'semillas.json').read_text(encoding='utf-8'))
        self.assertEqual([c[0] for c in prov.calls], ['Ana Ruiz', 'Nuevo Autor', 'Benito Pérez Galdós'])
        self.assertIn('n-' + ca.key('Nuevo Autor'), state['autores'])

    def test_best_selling_authors_without_books_are_searched_after_new_releases(self):
        # 25/12: Jojo Moyes, Donna Leon… sin ningún libro no tenían ficha, novedad ni alta y nadie los pedía por autor.
        with tempfile.TemporaryDirectory() as tmp:
            lista = Path(tmp) / 'vendidos.json'
            lista.write_text(json.dumps({'autores': ['Jojo Moyes', 'Ana Ruiz', 'Jojo  Moyes', 'Varios autores']}),
                             encoding='utf-8')
            vendidos = ca.autores_vendidos(self.AUTHORS, lista)
        self.assertEqual(vendidos, [{'slug': 'n-' + ca.key('Jojo Moyes'), 'nombre': 'Jojo Moyes'},
                                    {'slug': 'ana-ruiz', 'nombre': 'Ana Ruiz'}])   # con ficha, su slug
        first = ca.autores_de_novedades([{'fecha_publicacion': '2026-12-20', 'autores': ['Nuevo Autor']}], self.AUTHORS,
                                        '2026-12-13')
        good = isbn('978841000011')
        prov = self.Prov({('Jojo Moyes', 1): [item(ean=good, authors=(('Moyes, Jojo', 'Autor'),)),
                                              item(ean=isbn('978841000012'), authors=(('Moyes, Jojo', 'Autor'),),
                                                   lang='Inglés')]})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_autores(prov, 'tag-21', '2026-12-13', set(), self.AUTHORS, max_requests=10, first=first,
                                vendidos=vendidos, cobertura={ca.key('Benito Pérez Galdós'): 0, ca.key('Ana Ruiz'): 5})
            state = json.loads((Path(tmp) / 'semillas.json').read_text(encoding='utf-8'))
        # Novedades primero; luego los muy vendidos (aunque tengan más libros que otro autor con ficha); luego el resto.
        self.assertEqual([c[0] for c in prov.calls], ['Nuevo Autor', 'Jojo Moyes', 'Ana Ruiz', 'Benito Pérez Galdós'])
        self.assertEqual(sorted(state['cola']), [good])   # solo castellano
        self.assertEqual(state['cola'][good]['escalon'], 1)   # detrás de las semillas con fecha y de autores de novedades
        self.assertIn('n-' + ca.key('Jojo Moyes'), state['autores'])   # turno guardado: vuelve a los 60 días

    def test_best_selling_list_is_valid(self):
        data = json.loads((ca.ROOT / 'data/reading-autores-vendidos.json').read_text(encoding='utf-8'))
        names = data['autores']
        self.assertGreaterEqual(len(names), 200)
        self.assertEqual(len({ca.key(ca.person(n)) for n in names}), len(names))
        self.assertTrue(all(isinstance(n, str) and n.strip() == n and n for n in names))

    def test_a_prolific_author_continues_where_it_stopped_until_exhausted(self):
        def page(n):
            return [item(ean=isbn('9788%04d%04d' % (n, i)), asin='%d-%d' % (n, i), authors=(('Ruiz, Ana', 'Autor'),))
                    for i in range(10)]
        prov = self.Prov({('Ana Ruiz', 1): page(1), ('Ana Ruiz', 2): page(2), ('Ana Ruiz', 3): page(3),
                          ('Ana Ruiz', 4): page(4)[:4]})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            one = ca.semillas_autores(prov, 'tag-21', '2026-12-13', set(), self.AUTHORS[1:], pages=2)
            self.assertEqual((one['autores'], one['nuevas']), (0, 20))   # 2 páginas llenas: sigue mañana
            two = ca.semillas_autores(prov, 'tag-21', '2026-12-14', set(), self.AUTHORS[1:], pages=2)
            state = json.loads((Path(tmp) / 'semillas.json').read_text(encoding='utf-8'))
        self.assertEqual((two['autores'], two['nuevas']), (1, 14))       # páginas 3 y 4, la 4 corta: completo
        self.assertEqual(prov.calls, [('Ana Ruiz', 1), ('Ana Ruiz', 2), ('Ana Ruiz', 3), ('Ana Ruiz', 4)])
        self.assertEqual(state['paginas'], {})
        self.assertEqual(state['autores'], {'ana-ruiz': '2026-12-14'})

    def test_the_active_author_resumes_before_authors_never_searched(self):
        prov = self.Prov({})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            (Path(tmp) / 'semillas.json').write_text(json.dumps(
                {'cola': {}, 'autores': {'benito-perez-galdos': '2026-12-12'}, 'paginas': {'benito-perez-galdos': 3}}),
                encoding='utf-8')
            ca.semillas_autores(prov, 'tag-21', '2026-12-13', set(), self.AUTHORS, max_requests=10)
        self.assertEqual(prov.calls, [('Benito Pérez Galdós', 3), ('Ana Ruiz', 1)])

    def test_undated_seeds_go_by_stored_tier_not_by_entry_night(self):
        queue = {'a': {'primera': '2026-12-13', 'escalon': 1}, 'b': {'primera': '2026-12-01', 'escalon': 0},
                 'c': {'primera': '2026-12-13'}, 'd': {'primera': '2026-12-12', 'escalon': 1}}
        self.assertEqual(ca.seed_order(queue, list(queue), '2026-12-13'), ['b', 'a', 'd', 'c'])

    def test_author_seeds_store_their_tier(self):
        books = [{'fecha_publicacion': '2026-12-20', 'autores': ['Ana Ruiz']}]
        first = ca.autores_de_novedades(books, self.AUTHORS, '2026-12-13')
        prov = self.Prov({('Ana Ruiz', 1): [item(ean=isbn('978841000011'), authors=(('Ruiz, Ana', 'Autor'),))],
                          ('Benito Pérez Galdós', 1): [item(ean=isbn('978841000012'), authors=(('Pérez Galdós, Benito', 'Autor'),))]})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_autores(prov, 'tag-21', '2026-12-13', set(), self.AUTHORS, max_requests=10, first=first)
            state = json.loads((Path(tmp) / 'semillas.json').read_text(encoding='utf-8'))
        self.assertEqual({r['autor']: r['escalon'] for r in state['cola'].values()}, {'ana-ruiz': 0, 'benito-perez-galdos': 1})

    def test_authors_of_recent_loads_are_searched_after_authors_with_a_page(self):
        books = [{'id': 'isbn-1', 'autores': ['Nuria Costa Vidal']}, {'id': 'isbn-2', 'autores': ['Ana Ruiz']},
                 {'id': 'isbn-3', 'autores': ['Viejo Autor']}]
        intake = {'items': {'a': {'libro_id': 'isbn-1', 'fuente': 'amazon_catalogo', 'publicado_en': '2026-12-10'},
                            'b': {'libro_id': 'isbn-2', 'fuente': 'amazon_catalogo', 'publicado_en': '2026-12-12'},
                            'c': {'libro_id': 'isbn-3', 'fuente': 'amazon_catalogo', 'publicado_en': '2026-10-01'}}}
        altas = ca.autores_de_altas(books, intake, '2026-12-13')
        self.assertEqual([a['nombre'] for a in altas], ['Ana Ruiz', 'Nuria Costa Vidal'])   # el de octubre no
        prov = self.Prov({})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_autores(prov, 'tag-21', '2026-12-13', set(), self.AUTHORS, max_requests=10, altas=altas)
        self.assertEqual([c[0] for c in prov.calls], ['Ana Ruiz', 'Benito Pérez Galdós', 'Nuria Costa Vidal'])

    def test_an_author_with_a_new_release_is_searched_again_after_a_week_not_two_months(self):
        prov = self.Prov({})
        first = [{'slug': 'ana-ruiz', 'nombre': 'Ana Ruiz'}]
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_autores(prov, 'tag-21', '2026-12-01', set(), self.AUTHORS, first=first)
            ca.semillas_autores(prov, 'tag-21', '2026-12-05', set(), self.AUTHORS, first=first)   # 4 días: no
            ca.semillas_autores(prov, 'tag-21', '2026-12-10', set(), self.AUTHORS, first=first)   # 9 días: sí
        self.assertEqual(len([c for c in prov.calls if c[0] == 'Ana Ruiz']), 2)

    def test_takes_turns_and_an_author_cut_by_the_budget_repeats(self):
        full = [item(ean=isbn('97884100%04d' % n), asin=str(n), authors=(('Ruiz, Ana', 'Autor'),)) for n in range(10)]
        prov = self.Prov({('Ana Ruiz', 1): full})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            first = ca.semillas_autores(prov, 'tag-21', '2026-11-23', set(), self.AUTHORS, max_requests=1, pages=2)
            self.assertEqual((first['autores'], first['pendientes'], first['nuevas']), (0, 2, 10))  # sin cupo para la 2
            second = ca.semillas_autores(prov, 'tag-21', '2026-11-24', set(), self.AUTHORS, max_requests=3, pages=2)
            self.assertEqual((second['autores'], second['nuevas']), (2, 0))  # ya estaban en la cola
            third = ca.semillas_autores(prov, 'tag-21', '2026-12-01', set(), self.AUTHORS, max_requests=3, days=60)
        self.assertEqual(third['peticiones'], 0)  # nadie vence hasta pasados 60 días

    def test_a_failing_request_leaves_the_author_for_tomorrow_and_lack_of_access_stops(self):
        class Flaky(self.Prov):
            def post(self, url, body, headers):
                self.calls.append(body['author'])
                raise (ca.AccessDenied if '401' in self.message else RuntimeError)(self.message)
        prov = Flaky({})
        prov.message = 'HTTP 500'
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            report = ca.semillas_autores(prov, 'tag-21', '2026-11-23', set(), self.AUTHORS)
            self.assertEqual((report['errores'], report['autores'], report['pendientes']), (2, 0, 2))
            prov.message = 'HTTP 401 eligibility'
            with self.assertRaises(RuntimeError):
                ca.semillas_autores(prov, 'tag-21', '2026-11-23', set(), self.AUTHORS)


class OrdenDeCarga(unittest.TestCase):
    """De extremo a extremo con proveedor falso: 1) novedades y futuros por fecha cercana, 2) toda la obra de sus
    autores, 3) autores con ficha, 4) autores nuevos. Ningún libro de las novedades queda detrás del pasado."""
    DAY = '2026-12-13'
    AUTHORS = [{'slug': 'ana-ruiz', 'nombre': 'Ana Ruiz'}, {'slug': 'benito-perez-galdos', 'nombre': 'Benito Pérez Galdós'}]
    CATALOGUE = [  # novedades ya publicadas: Nuevo Autor (sin ficha) está a 2 días; Ana Ruiz a 7
        {'fecha_publicacion': '2026-12-20', 'autores': ['Ana Ruiz']},
        {'fecha_publicacion': '2026-12-15', 'autores': ['Nuevo Autor']},
        {'fecha_publicacion': '2027-01-10', 'autores': ['Coautor Uno', 'Coautor Dos']},
        {'fecha_publicacion': '2026-12-18', 'autores': ['Varios autores']},
        {'fecha_publicacion': '2026-12-19', 'autores': ['Anónimo']},
        {'fecha_publicacion': '2001-01-01', 'autores': ['Benito Pérez Galdós']}]

    class Prov(FakeProvider):
        def __init__(self, pages):
            super().__init__()
            self.pages = pages

        def post(self, url, body, headers):
            self.calls.append(body['author'])
            return {'searchResult': {'items': self.pages.get(body['author'], [])}}

    @staticmethod
    def record(asin, number, title, author, day, rank):
        built = item(asin=asin, ean=isbn(f'97884200{number:04d}'), title=title, authors=((author, 'Autor'),), date=day)
        built['browseNodeInfo']['websiteSalesRank'] = {'salesRank': rank}
        return ca.to_record({'item': built}, OrdenDeCarga.DAY)

    def test_novelty_authors_are_ordered_by_closest_date_and_skip_unusable_names(self):
        first = ca.autores_de_novedades(self.CATALOGUE, self.AUTHORS, self.DAY)
        self.assertEqual([a['slug'] for a in first], ['n-' + ca.key('Nuevo Autor'), 'ana-ruiz',
                                                      'n-' + ca.key('Coautor Uno'), 'n-' + ca.key('Coautor Dos')])
        # el autor con ficha se reconoce aunque el catálogo lo escriba con otra capitalización
        again = ca.autores_de_novedades([{'fecha_publicacion': '2026-12-14', 'autores': ['ANA RUIZ']}], self.AUTHORS, self.DAY)
        self.assertEqual([a['slug'] for a in again], ['ana-ruiz'])

    def test_end_to_end_four_tiers(self):
        first = ca.autores_de_novedades(self.CATALOGUE, self.AUTHORS, self.DAY)
        prov = self.Prov({})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_autores(prov, 'tag-21', self.DAY, set(), self.AUTHORS, max_requests=20, first=first)
        self.assertEqual(prov.calls, ['Nuevo Autor', 'Ana Ruiz', 'Coautor Uno', 'Coautor Dos', 'Benito Pérez Galdós'])
        rec = self.record
        pool = [rec('B000000010', 1, 'Descubierto uno', 'Autor Ajeno', '2000-05-05', 10),         # 4: autor nuevo, mejor ranking
                rec('B000000011', 2, 'Fondo de Benito', 'Benito Pérez Galdós', '1999-01-01', 20),   # 3: autor con ficha
                rec('B000000012', 3, 'Fondo de Nuevo', 'Nuevo Autor', '2010-02-02', 9000),           # 2: autor de novedades
                rec('B000000013', 4, 'Fondo de Ana', 'Ana Ruiz', '2005-03-03', 8000),                # 2: autor de novedades
                rec('B000000014', 5, 'Novedad lejana', 'Futuro Autor', '2027-04-01', 5),              # 1: futuro lejano (su autor, sin más obra)
                rec('B000000015', 6, 'Novedad de hoy', 'Otra Persona', '2026-12-14', 7000)]          # 1: la más cercana
        known = [a['nombre'] for a in self.AUTHORS]
        published = {a['nombre']: a['distancia'] for a in first}  # sus novedades ya están en el catálogo: no hay candidato fresco suyo
        chosen, deferred = ca.priorizar(pool, self.DAY, 6, known, published)
        self.assertEqual([r['titulo'] for r in chosen],
                         ['Novedad de hoy', 'Novedad lejana', 'Fondo de Nuevo', 'Fondo de Ana', 'Fondo de Benito', 'Descubierto uno'])
        titles = [r['titulo'] for r in chosen]
        fresh = {'Novedad de hoy', 'Novedad lejana'}
        self.assertTrue(all(titles.index(t) < min(titles.index(o) for o in titles if o not in fresh) for t in fresh))
        # con cupo para 3: el pasado de menos prioridad es lo que se aplaza, nunca una novedad
        chosen, deferred = ca.priorizar(pool, self.DAY, 3, known, published)
        self.assertEqual({r['titulo'] for r in deferred}, {'Fondo de Benito', 'Descubierto uno', 'Fondo de Ana'})

    def test_authors_with_several_names_count_for_every_name(self):
        rec = self.record
        multi = rec('B000000020', 7, 'A cuatro manos', 'Coautor Dos', '2003-03-03', 9000)
        multi['autores'] = ['Primero Cualquiera', 'Coautor Dos']
        other = rec('B000000021', 8, 'De otro', 'Autor Ajeno', '2003-03-03', 10)
        chosen, _ = ca.priorizar([other, multi], self.DAY, 2, [], {'Coautor Dos': 30})
        self.assertEqual([r['titulo'] for r in chosen], ['A cuatro manos', 'De otro'])


class SemillasFechas(unittest.TestCase):
    CAT = 'ficcion_3'

    @staticmethod
    def card(isbn13_):
        dashed = f'{isbn13_[:3]}-{isbn13_[3:5]}-{isbn13_[5:12]}-{isbn13_[12]}'
        return (f'<li><a href="https://www.todostuslibros.com/libros/x_{isbn13_}">x</a>'
                f'<button data-gtm-isbn="{dashed}"></button></li>')

    @staticmethod
    def ficha(day):
        return f'<dl><dt>Fecha publicación :</dt><dd>{day[8:]}-{day[5:7]}-{day[:4]}</dd></dl>'

    def site(self, listings):
        """listings: {(modo, página): [(isbn, fecha), …]} solo para ficción; el resto de categorías, vacías."""
        pages, asked = {}, []
        for (mode, page), books in listings.items():
            order = 'asc' if mode == 'proximas_apariciones' else 'desc'
            pages[ca.ttl_listing_url(self.CAT, mode, order, page)] = ''.join(self.card(b) for b, _ in books)
            for b, d in books:
                pages[f'https://www.todostuslibros.com/libros/x_{b}'] = self.ficha(d)

        def get(url):
            asked.append(url)
            return pages.get(url, '<ul class="books"></ul>')
        return get, asked

    def test_reads_by_date_in_rounds_and_stops_outside_the_window(self):
        b = [isbn('978841112%03d' % n) for n in range(8)]
        get, asked = self.site({
            ('proximas_apariciones', 1): [(b[0], '2026-11-08'), (b[1], '2026-11-09')],
            ('proximas_apariciones', 2): [(b[2], '2026-11-30'), (b[3], '2026-12-20')],  # 20/12 > hoy+30: para
            ('novedades', 1): [(b[4], '2026-11-07'), (b[5], '2026-11-05')],
            ('novedades', 2): [(b[6], '2026-11-01'), (b[7], '2026-10-20')]})  # 20/10 < hoy−7: para
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            out = ca.semillas_fechas(get, '2026-11-07', {b[1]}, pause=0)
            queue = json.loads(ca.seeds_path().read_text(encoding='utf-8'))['cola']
            self.assertEqual((out['nuevas'], out['listados_sin_terminar'], out['paginas']), (7, 0, 4))
            self.assertNotIn(b[1], queue)  # ya en el catálogo
            # Fecha de orden = donde empieza su página: hoy en la primera, la última de la anterior después.
            self.assertEqual({i: queue[i]['fecha'] for i in (b[0], b[3], b[4], b[6])},
                             {b[0]: '2026-11-07', b[3]: '2026-11-09', b[4]: '2026-11-07', b[6]: '2026-11-05'})
            # Ninguna página 3 de ficción; las 21 categorías vacías, una petición por listado.
            self.assertFalse([u for u in asked if 'page=3' in u])
            self.assertEqual(len([u for u in asked if '/categoria/' in u]), 4 + 2 * (len(ca.TTL_CATEGORIES) - 1))
            # Ronda 1: la página 1 de cada listado antes que cualquier página 2.
            listings = [u for u in asked if '/categoria/' in u]
            self.assertTrue(all('page=1' in u for u in listings[:2 * len(ca.TTL_CATEGORIES)]))
            # Una vez al día: el lote siguiente de la noche no vuelve a leer.
            asked.clear()
            self.assertTrue(ca.semillas_fechas(get, '2026-11-07', set(), pause=0)['ya_leidas_hoy'])
            self.assertEqual(asked, [])

    def test_budget_cuts_the_farthest_pages_and_errors_stop_the_crawl(self):
        b = [isbn('978841113%03d' % n) for n in range(4)]
        get, asked = self.site({('proximas_apariciones', 1): [(b[0], '2026-11-08')],
                                ('proximas_apariciones', 2): [(b[1], '2026-11-10')]})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            out = ca.semillas_fechas(get, '2026-11-07', set(), max_requests=3, pause=0)
            self.assertEqual((out['peticiones'], out['nuevas']), (3, 1))  # listado + ficha + novedades vacías

        def down(url):
            raise OSError('HTTP 503')
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            out = ca.semillas_fechas(down, '2026-11-07', set(), pause=0)
            self.assertEqual((out['peticiones'], len(out['errores'])), (ca.TTL_STOP_AFTER_ERRORS, 5))

    def listings_of(self, asked):
        return [u for u in asked if '/categoria/' in u]

    def test_a_listing_that_fails_stays_pending_and_resumes_the_same_day(self):
        b = [isbn('978841114%03d' % n) for n in range(3)]
        get, asked = self.site({('proximas_apariciones', 1): [(b[0], '2026-11-08')],
                                ('proximas_apariciones', 2): [(b[1], '2026-12-20')],
                                ('novedades', 1): [(b[2], '2026-10-20')]})
        broken = ca.ttl_listing_url(self.CAT, 'proximas_apariciones', 'asc', 2)
        down = [True]

        def flaky(url):
            if down[0] and url == broken:
                asked.append(url)
                raise OSError('HTTP 503')
            return get(url)
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            first = ca.semillas_fechas(flaky, '2026-11-07', set(), pause=0)
            self.assertEqual((first['listados_sin_terminar'], first['nuevas']), (1, 2))
            self.assertEqual(asked.count(broken), ca.TTL_LISTING_TRIES)  # reintenta, pero no gira en bucle
            self.assertNotIn('pendientes', first)  # el informe de la noche no crece
            asked.clear()
            down[0] = False
            second = ca.semillas_fechas(flaky, '2026-11-07', {b[0], b[2]}, pause=0)
            self.assertEqual(self.listings_of(asked), [broken])  # solo lo que faltaba, por su página
            self.assertEqual((second['listados_sin_terminar'], second['nuevas']), (0, 3))
            self.assertGreater(second['peticiones'], first['peticiones'])  # el cupo es del día, no de la llamada
            queue = json.loads(ca.seeds_path().read_text(encoding='utf-8'))['cola']
            self.assertEqual(queue[b[1]]['fecha'], '2026-11-08')  # conserva la cota de la página anterior
            asked.clear()
            self.assertTrue(ca.semillas_fechas(flaky, '2026-11-07', set(), pause=0)['ya_leidas_hoy'])
            self.assertEqual(asked, [])
            ca.semillas_fechas(flaky, '2026-11-08', set(), pause=0)  # otro día: todo desde la página 1
            self.assertEqual(len([u for u in self.listings_of(asked) if 'page=1' in u]), 2 * len(ca.TTL_CATEGORIES))

    def test_a_site_outage_or_a_page_without_cards_does_not_count_as_read(self):
        b = isbn('978841115000')
        get, asked = self.site({('proximas_apariciones', 1): [(b, '2026-12-20')]})

        def down(url):
            raise OSError('HTTP 503')
        total = 2 * len(ca.TTL_CATEGORIES)
        for broken in (down, lambda url: '<html>comprobando el navegador</html>'):
            asked.clear()
            with tempfile.TemporaryDirectory() as tmp:
                ca.WORK = Path(tmp)
                self.assertEqual(ca.semillas_fechas(broken, '2026-11-07', set(), pause=0)['listados_sin_terminar'], total)
                out = ca.semillas_fechas(get, '2026-11-07', set(), pause=0)
                self.assertEqual((out['listados_sin_terminar'], out['nuevas']), (0, 1))
                self.assertEqual(len(self.listings_of(asked)), total)

    def test_the_daily_budget_is_shared_by_every_call(self):
        b = isbn('978841116000')
        get, asked = self.site({('proximas_apariciones', 1): [(b, '2026-11-08')]})
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.semillas_fechas(get, '2026-11-07', set(), max_requests=3, pause=0)
            asked.clear()
            out = ca.semillas_fechas(get, '2026-11-07', set(), max_requests=3, pause=0)
            self.assertTrue(out['ya_leidas_hoy'])
            self.assertGreater(out['listados_sin_terminar'], 0)  # cortado por cupo: se dice, no se esconde
            self.assertEqual(asked, [])

    def test_dated_seeds_are_resolved_closest_first_before_sitemap_ones(self):
        queue = {'old': {'primera': '2026-11-01'}, 'new': {'primera': '2026-11-06'},
                 'far': {'primera': '2026-11-07', 'fecha': '2026-12-01'},
                 'tomorrow': {'primera': '2026-11-07', 'fecha': '2026-11-08'},
                 'yesterday': {'primera': '2026-11-07', 'fecha': '2026-11-06'},
                 'today': {'primera': '2026-11-07', 'fecha': '2026-11-07'}}
        self.assertEqual(ca.seed_order(queue, list(queue), '2026-11-07'),
                         ['today', 'tomorrow', 'yesterday', 'far', 'new', 'old'])

    def test_an_old_dated_book_is_backlog_and_waits_for_best_sellers_and_authors(self):
        day = '2026-12-29'
        limit = (ca.date.fromisoformat(day) - ca.timedelta(days=ca.FRESH_BACK)).isoformat()
        queue = {'de-1990': {'primera': day, 'fecha': '1990-05-01'}, 'de-2024': {'primera': day, 'fecha': '2024-05-01'},
                 'sin-fecha': {'primera': day},
                 'autor': {'primera': day, 'escalon': ca.ESCALON_AUTOR_CON_FICHA},
                 'vendido': {'primera': '2026-12-01', 'escalon': ca.ESCALON_MAS_VENDIDOS},
                 'vendido-viejo': {'primera': '2026-12-01', 'fecha': '2001-01-01', 'escalon': ca.ESCALON_MAS_VENDIDOS},
                 'en-seis-meses': {'primera': day, 'fecha': '2027-06-01'}, 'ventana': {'primera': day, 'fecha': limit}}
        self.assertEqual(ca.seed_order(queue, list(queue), day),
                         ['ventana', 'en-seis-meses', 'vendido-viejo', 'vendido', 'autor', 'de-2024', 'de-1990', 'sin-fecha'])

    def test_with_a_full_backlog_only_dated_seeds_are_asked(self):
        dated, undated = isbn('978841114001'), isbn('978841114002')
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.write_json(ca.seeds_path(), {'cola': {
                dated: {'primera': '2026-11-07', 'intentos': 0, 'siguiente': '2026-11-07', 'fecha': '2026-11-08'},
                undated: {'primera': '2026-11-07', 'intentos': 0, 'siguiente': '2026-11-07'}}})
            prov = FakeAmazon(have=[dated, undated])
            with (Path(tmp) / 'raw.jsonl').open('w', encoding='utf-8') as out:
                res = ca.por_isbn(prov, 'tag', '2026-11-07', out, 5, only_dated=True)
            self.assertEqual((res['encontradas'], res['en_cola']), (1, 1))
            self.assertEqual(prov.calls, [('getitems', [ca.isbn10(dated)])])


    def test_seed_retries_follow_its_release_date(self):
        # 21/12: una semilla del 21/12 con 5 intentos esperaba al 05/01; junto a su salida se pide a diario.
        def row(fecha, intentos):
            return {'fecha': fecha, 'intentos': intentos}
        self.assertEqual(ca.seed_next(row('2026-12-21', 5), '2026-12-20'), '2026-12-21')
        self.assertEqual(ca.seed_next(row('2026-12-21', 6), '2026-12-28'), '2026-12-29')  # no se descarta aún
        # Lejos de la salida: el escalón normal, sin pasar del comienzo de la ventana.
        self.assertEqual(ca.seed_next(row('2027-01-20', 7), '2026-12-21'), '2026-12-29')
        self.assertEqual(ca.seed_next(row('2027-01-20', 6), '2027-01-10'), '2027-01-13')
        self.assertEqual(ca.seed_next(row('2027-01-20', 1), '2026-12-21'), '2026-12-22')
        # Pasada la ventana quedan las dos últimas esperas y después se descarta.
        self.assertEqual(ca.seed_next(row('2026-12-01', 5), '2026-12-09'), '2026-12-25')
        self.assertEqual(ca.seed_next(row('2026-12-01', 6), '2026-12-25'), '2027-01-24')
        self.assertIsNone(ca.seed_next(row('2026-12-01', 7), '2027-01-08'))
        # Sin fecha, como siempre.
        self.assertEqual(ca.seed_next({'intentos': 2}, '2026-12-21'), '2026-12-23')
        self.assertIsNone(ca.seed_next({'intentos': 7}, '2026-12-21'))

    def test_getitems_miss_near_release_is_searched_again_today(self):
        near, far = isbn('978840990212'), isbn('978841114003')
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.write_json(ca.seeds_path(), {'cola': {
                near: {'primera': '2026-12-19', 'intentos': 0, 'siguiente': '2026-12-21', 'fecha': '2026-12-23'},
                far: {'primera': '2026-12-19', 'intentos': 0, 'siguiente': '2026-12-21', 'fecha': '2027-03-01'}}})

            class Prov(FakeProvider):
                def post(self, url, body, headers):  # getItems no la da; la búsqueda por ISBN-13 sí
                    if url == ca.ITEMS:
                        self.calls.append(('getitems', body['itemIds']))
                        return {'itemsResult': {'items': []}}
                    self.calls.append(('busqueda', body['keywords']))
                    return {'searchResult': {'items': [item('B0HTJSFYK4', near)]}}

            prov = Prov()
            with (Path(tmp) / 'raw.jsonl').open('w', encoding='utf-8') as out:
                res = ca.por_isbn(prov, 'tag', '2026-12-21', out, 5)
            self.assertEqual(prov.calls[-1], ('busqueda', near))
            self.assertEqual((res['encontradas'], res['por_via']['getitems']['repescadas']), (1, 1))
            queue = json.loads(ca.seeds_path().read_text(encoding='utf-8'))['cola']
            self.assertEqual(list(queue), [far])  # la lejana no se repesca: sigue su calendario
            self.assertEqual(queue[far]['intentos'], 1)
            # Una semilla cercana dejada para enero por el calendario viejo vuelve a pedirse hoy.
            queue[far] |= {'fecha': '2026-12-22', 'siguiente': '2027-01-05', 'intentos': 5}
            ca.write_json(ca.seeds_path(), {'cola': queue})
            with (Path(tmp) / 'raw.jsonl').open('w', encoding='utf-8') as out:
                res = ca.por_isbn(Prov(), 'tag', '2026-12-21', out, 5)
            self.assertEqual(res['debidas'], 1)
            row = json.loads(ca.seeds_path().read_text(encoding='utf-8'))['cola'][far]
            self.assertEqual((row['siguiente'], row['intentos']), ('2026-12-22', 4))


class MasVendidos(unittest.TestCase):
    """P10-5 (19/12): Top semanal de todostuslibros → foto en el estado y ausentes del catálogo a la cola."""

    @staticmethod
    def page(rows, week='Del 07/12/2026 al 14/12/2026'):
        cards = ''.join(f'<li class="book-col" id="book_{i}"\n data-gtm-titulo="{t}"\n data-gtm-isbn="{i[:3]}-{i[3:5]}-{i[5:12]}-{i[12]}"'
                        f'\n data-gtm-precio="23.90"\n data-gtm-editorial="X"\n data-gtm-index="{n}"\n></li>' for n, (i, t) in enumerate(rows, 1))
        return f'<p>Los libros más vendidos de la semana. ({week}) </p><ul class="books">{cards}</ul>'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old = ca.WORK
        self.addCleanup(setattr, ca, 'WORK', old)
        ca.WORK = Path(tmp.name)

    def test_foto_de_la_semana_y_ausentes_con_el_escalon_mas_alto(self):
        b = [isbn('978840832%03d' % n) for n in range(3)]
        asked = []

        def get(url):
            asked.append(url)
            return self.page([(b[0], 'La hora antes del alba'), (b[1], 'Ya publicado &amp; leído'), (b[2], 'Otro')])
        ca.write_json(ca.seeds_path(), {'cola': {b[2]: {'primera': '2026-12-01', 'intentos': 1, 'siguiente': '2026-12-20'}}})
        out = ca.semillas_mas_vendidos(get, '2026-12-19', {b[1]})
        self.assertEqual(asked, [ca.TTL_BEST_URL])
        self.assertEqual((out['semana'], out['puestos'], out['en_catalogo'], out['nuevas'], out['subidas']), ('2026-12-07', 3, 1, 1, 1))
        fotos = ca.read_json(ca.best_sellers_path())
        puestos = fotos['semanas']['2026-12-07']['puestos']
        self.assertEqual([(p['posicion'], p['isbn13']) for p in puestos], [(1, b[0]), (2, b[1]), (3, b[2])])
        self.assertEqual(puestos[1]['titulo'], 'Ya publicado & leído')
        queue = ca.read_json(ca.seeds_path())['cola']
        self.assertNotIn(b[1], queue)
        self.assertEqual(queue[b[0]]['fuente'], 'todostuslibros-mas-vendidos')
        self.assertEqual(queue[b[2]]['intentos'], 1)  # la fila que ya esperaba conserva sus reintentos
        # Sin fecha, los más vendidos van delante de las semillas de autores de novedades (escalón 0).
        queue['autor'] = {'primera': '2026-12-19', 'escalon': 0}
        self.assertEqual(ca.seed_order(queue, ['autor', b[0]], '2026-12-19'), [b[0], 'autor'])
        # Una petición al día como mucho.
        asked.clear()
        self.assertTrue(ca.semillas_mas_vendidos(get, '2026-12-19', set())['ya_leida_hoy'])
        self.assertEqual(asked, [])

    def test_pagina_sin_tarjetas_no_inventa_ni_borra_fotos(self):
        b = isbn('978840832100')
        ca.semillas_mas_vendidos(lambda url: self.page([(b, 'A')]), '2026-12-18', set())
        out = ca.semillas_mas_vendidos(lambda url: '<html>mantenimiento</html>', '2026-12-19', set())
        self.assertIn('error', out)
        self.assertEqual(list(ca.read_json(ca.best_sellers_path())['semanas']), ['2026-12-07'])


class Enlaces(unittest.TestCase):
    def test_linkless_catalogue_book_is_queued_by_isbn10_and_its_item_kept_for_aplicar(self):
        linkless, linked = '9788408326861', isbn('978849999999')
        catalogue = {'libros': [
            {'id': 'a', 'estado': 'publicado', 'isbn13': linkless, 'titulo': 'Sin enlace', 'autores': ['X']},
            {'id': 'b', 'estado': 'publicado', 'isbn13': linked, 'titulo': 'Con enlace', 'autores': ['Y'],
             'formatos_compra': [{'formato': 'tapa-blanda'}]},
            {'id': 'c', 'estado': 'publicado', 'isbn13': '9791388042324', 'titulo': 'Sin ISBN-10', 'autores': ['Z']}]}
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            report = ca.revisar('d', catalogue)
            self.assertEqual(report['enlaces_pedidos'], 1)
            self.assertEqual(list(json.loads((Path(tmp) / 'pendientes.json').read_text(encoding='utf-8'))), ['8408326864'])
            (Path(tmp) / 'raw').mkdir()
            (Path(tmp) / 'raw' / 'd.jsonl').write_text(json.dumps(
                {'nodo': 'pendiente', 'ruta': [], 'item': item('8408326864', linkless)}) + chr(10), encoding='utf-8')
            out = ca.transformar('d', catalogue)
            kept = json.loads(ca.enlaces_path('d').read_text(encoding='utf-8'))
            pending = json.loads((Path(tmp) / 'pendientes.json').read_text(encoding='utf-8'))
        self.assertEqual(out['enlaces'], 1)
        self.assertEqual(list(kept), [linkless])
        self.assertEqual(pending, {})  # llegó: sale de la cola

    def test_priced_or_not_the_book_is_marked_as_reviewed_today(self):
        # La CI exige revisión a todo libro con precio y el barrido diario la usa para saber a quién le toca.
        offer = {'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8408326864?tag=t-21', 'precio_centimos': 1990}
        priced = {'id': 'a', 'titulo': 'T', 'autores': ['X'], 'isbn13': '9788408326861'}
        ca.price_book(priced, [offer], '2026-11-07')
        self.assertEqual(priced['formatos_compra'][0]['precio_centimos'], 1990)
        self.assertEqual(priced['precios_amazon_revision'], '2026-11-07')
        unpriced = {'id': 'b', 'titulo': 'T', 'autores': ['X'], 'isbn13': '9788408326861'}
        ca.price_book(unpriced, [], '2026-11-07')
        self.assertNotIn('formatos_compra', unpriced)
        self.assertEqual(unpriced['precios_amazon_revision'], '2026-11-07')
        self.assertEqual(Path(ca.__file__).read_text(encoding='utf-8').count('store_prices('), 1)  # solo vía price_book


class Descargar(unittest.TestCase):
    def test_full_node_is_split_into_children_and_checkpointed(self):
        prov = FakeProvider()
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            out = ca.descargar(prov, 'tag-21', 'd', max_requests=100, max_depth=1)
            lines = (Path(tmp) / 'raw' / 'd.jsonl').read_text(encoding='utf-8').splitlines()
            state = json.loads((Path(tmp) / 'raw' / 'd.estado.json').read_text(encoding='utf-8'))
        self.assertEqual(out['peticiones'], 10 + 1 + 1 + 1)  # raíz, hijos, un pase por hijo
        self.assertEqual(len(lines), 100 + 3 + 3)
        self.assertEqual(json.loads(lines[-1])['ruta'], ['Libros', 'Romántica'])
        self.assertEqual(state['pendientes'], [])

    def test_budget_cut_resumes_without_losing_the_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            first = ca.descargar(FakeProvider(), 'tag-21', 'd', max_requests=5, max_depth=1)
            self.assertEqual(first['nodos_pendientes'], 1)
            second = ca.descargar(FakeProvider(), 'tag-21', 'd', max_requests=100, max_depth=1)
            self.assertEqual(second['nodos_pendientes'], 0)


class Pendientes(unittest.TestCase):
    def test_retryable_gap_is_rescheduled_with_backoff_and_cleared_when_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            gap = [{'asin': 'A1', 'motivo': 'sin editorial'}, {'asin': 'A2', 'motivo': 'idioma: ingles'}]
            first, _ = ca.update_pending('2026-11-06', gap, set())
            self.assertEqual(list(first), ['A1'])  # el idioma no se arregla esperando
            self.assertEqual(first['A1']['siguiente'], '2026-11-07')
            again, _ = ca.update_pending('2026-11-07', gap[:1], set())
            self.assertEqual(again['A1']['intentos'], 2)
            self.assertEqual(again['A1']['siguiente'], '2026-11-09')
            left, resolved = ca.update_pending('2026-11-09', [], {'A1'})
            self.assertEqual(left, {})
            self.assertEqual(resolved['A1']['primera'], '2026-11-06')  # reencolar conserva desde cuándo espera

    def test_pending_and_discarded_rows_keep_the_isbn13(self):
        # Un 979 no tiene ISBN-10 y su ASIN (B0…) no dice qué libro es: la fila lleva el ISBN para seguirlo.
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            gap = [{'asin': 'B0X', 'isbn13': '9791399282313', 'motivo': 'sin editorial'}]
            pending, _ = ca.update_pending('2026-11-06', gap, set())
            self.assertEqual(pending['B0X']['isbn13'], '9791399282313')
            for _ in range(len(ca.RETRY_DAYS)):
                pending['B0X'].pop('ultima')
                ca.schedule(pending, 'B0X', '2026-12-31', 'sin editorial')
            self.assertNotIn('B0X', pending)
            row = json.loads(ca.discarded_path().read_text(encoding='utf-8').splitlines()[-1])
            self.assertEqual(row['isbn13'], '9791399282313')

    def test_secondary_edition_keeps_its_own_isbn13(self):
        def item(asin, ean):
            return {'asin': asin, 'itemInfo': {'externalIds': {'eans': {'displayValues': [ean]}}}}
        record = {'asin': 'B0P', 'isbn13': '9791399282313', 'item': item('B0P', '9791399282313'),
                  'otras_ediciones': [item('B0S', '9791399090208')]}
        self.assertEqual(ca.edition_isbn(record, 'B0P'), '9791399282313')
        self.assertEqual(ca.edition_isbn(record, 'B0S'), '9791399090208')
        self.assertIsNone(ca.edition_isbn(record, 'B0Z'))

    def test_download_asks_due_pending_items_first_in_batches_of_ten(self):
        class Items(FakeProvider):
            def post(self, url, body, headers):
                if url == ca.ITEMS:
                    self.calls.append(url)
                    return {'itemsResult': {'items': [{'asin': a} for a in body['itemIds']]}}
                return super().post(url, body, headers)

        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            due = {f'P{i:02}': {'siguiente': '2026-11-06'} for i in range(12)} | {'LATER': {'siguiente': '2026-12-01'}}
            ca.write_json(ca.pending_path(), due)
            prov = Items()
            out = ca.descargar(prov, 'tag-21', '2026-11-06', max_requests=100, max_depth=0)
            lines = [json.loads(x) for x in (Path(tmp) / 'raw' / '2026-11-06.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual(prov.calls[:2], [ca.ITEMS, ca.ITEMS])
        self.assertEqual(out['reintentos'], 12)
        self.assertEqual(sum(1 for x in lines if x['nodo'] == 'pendiente'), 12)


    def test_missing_items_advance_their_schedule_and_are_discarded_after_the_last_try(self):
        class Gone(FakeProvider):
            def post(self, url, body, headers):
                self.calls.append(url)
                return {'itemsResult': {'items': []}}

        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.write_json(ca.pending_path(), {'X1': {'primera': '2026-10-01', 'intentos': 6, 'siguiente': '2026-11-06'},
                                              'X2': {'primera': '2026-11-05', 'intentos': 1, 'siguiente': '2026-11-06'}})
            ca.descargar(Gone(), 'tag-21', '2026-11-06', max_requests=100, max_depth=0, root_node='R')
            pending = ca.read_json(ca.pending_path())
            gone = [json.loads(x) for x in ca.discarded_path().read_text(encoding='utf-8').splitlines()]
        self.assertEqual(pending['X2']['siguiente'], '2026-11-08')
        self.assertNotIn('X1', pending)
        self.assertEqual([g['asin'] for g in gone], ['X1'])

    def test_deferred_and_rejected_candidates_go_back_to_the_queue_with_their_editions(self):
        # Los raw y candidatos del día no viajan entre runners: lo que no entra no puede quedarse solo ahí.
        deferred = {'asin': 'D1', 'isbn13': '1', 'item': {'asin': 'D1'}, 'otras_ediciones': [{'asin': 'D1K'}]}
        rejected = {'asin': 'R1', 'isbn13': '2', 'item': {'asin': 'R1'}, 'otras_ediciones': [], 'rechazo': 'sin portada'}
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            self.assertEqual(ca.reencolar('2026-11-06', [deferred], [rejected]), (1, 1))
            pending = ca.read_json(ca.pending_path())
        self.assertEqual(sorted(pending), ['D1', 'D1K', 'R1'])
        self.assertEqual((pending['D1']['siguiente'], pending['D1']['intentos']), ('2026-11-06', 0))
        self.assertEqual((pending['R1']['siguiente'], pending['R1']['intentos']), ('2026-11-07', 1))
        self.assertEqual(pending['R1']['motivo'], 'rechazado al aplicar: sin portada')

    def test_deferred_rows_keep_their_publication_date(self):
        record = {'asin': 'D1', 'isbn13': '1', 'fecha_publicacion_edicion': '2026-11-15T00:00:01Z',
                  'item': {'asin': 'D1'}, 'otras_ediciones': [{'asin': 'D1K'}]}
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.reencolar('2026-11-14', [record], [])
            pending = ca.read_json(ca.pending_path())
        self.assertEqual((pending['D1']['fecha'], pending['D1K']['fecha']), ('2026-11-15', '2026-11-15'))

    def test_retry_order_puts_near_release_dates_first_and_still_moves_the_oldest(self):
        # 14/11: 9000 pendientes por espera y 120 peticiones; un libro de mañana no volvía a pedirse a tiempo.
        day = '2026-11-14'
        rows = {f'OLD{i}': {'siguiente': day, 'primera': f'2026-10-{i + 10:02}'} for i in range(5)}
        rows |= {'TOMORROW': {'siguiente': day, 'primera': '2026-11-13', 'fecha': '2026-11-15', 'grupo': 'TOMORROW'},
                 'TOMORROW-K': {'siguiente': day, 'primera': '2026-11-13', 'grupo': 'TOMORROW'},
                 'TODAY': {'siguiente': day, 'primera': '2026-11-14', 'fecha': '2026-11-14'},
                 'YESTERDAY': {'siguiente': day, 'primera': '2026-11-14', 'fecha': '2026-11-13'},
                 'MAY': {'siguiente': day, 'primera': '2026-11-14', 'fecha': '2027-05-01'},
                 'FAR': {'siguiente': day, 'primera': '2026-11-14', 'fecha': '2031-01-01'},
                 'LATER': {'siguiente': '2026-11-20', 'fecha': '2026-11-14'}}
        order = ca.retry_order(rows, day)
        self.assertEqual(order[:4], ['TODAY', 'TOMORROW', 'TOMORROW-K', 'YESTERDAY'])  # ediciones juntas
        self.assertEqual(order[4], 'OLD0')  # cada 3 obras cercanas, la que más espera
        self.assertNotIn('LATER', order)
        self.assertLess(order.index('MAY'), order.index('OLD1'))
        self.assertEqual(sorted(order), sorted(set(rows) - {'LATER'}))

    def test_queue_is_written_once_after_requeueing(self):
        # Un corte entre transformar y reencolar no puede dejar la cola sin los que transformar quitó.
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.write_json(ca.pending_path(), {'A1': {'primera': '2026-11-01', 'intentos': 1, 'siguiente': '2026-11-06'}})
            left, popped = ca.update_pending('2026-11-06', [], {'A1'}, write=False)
            self.assertIn('A1', ca.read_json(ca.pending_path()))  # el fichero sigue intacto
            record = {'asin': 'A1', 'isbn13': '1', 'item': {'asin': 'A1'}, 'otras_ediciones': []}
            ca.reencolar('2026-11-06', [record], [], popped, left)
            pending = ca.read_json(ca.pending_path())
        self.assertEqual(pending['A1']['primera'], '2026-11-01')
        self.assertEqual(pending['A1']['motivo'], 'aplazado por cupo de altas')

    def test_retries_run_once_per_day_and_stall_counts_works(self):
        calls = []
        saved = (ca.config, ca.provider, ca.reintentar, ca.por_sellos, ca.WORK)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                ca.WORK = Path(tmp)
                ca.config = lambda: ('tag-21', {'semillas_sitemaps': 0, 'semillas_fechas': {'peticiones': 0}, 'semillas_mas_vendidos': False, 'max_altas': 2})
                ca.provider = lambda tag: None

                def fake_retry(prov, tag, day, out, budget):
                    calls.append(budget)
                    return 3, 25
                ca.reintentar = fake_retry
                ca.por_sellos = lambda *a, **k: {'peticiones': 0}
                # 6 ASIN aplazados pero solo 2 obras: no llega a 3 × altas, así que las semillas siguen.
                ca.write_json(ca.pending_path(), {f'A{i}': {'motivo': 'aplazado por cupo de altas', 'grupo': f'G{i % 2}'}
                                                  for i in range(6)})
                ca.main(['descargar', '--dia', '2026-11-06', '--peticiones', '100'])
                ca.main(['descargar', '--dia', '2026-11-06', '--peticiones', '100'])
                report = ca.read_json(ca.WORK / 'informe-2026-11-06.json')
        finally:
            ca.config, ca.provider, ca.reintentar, ca.por_sellos, ca.WORK = saved
        self.assertEqual(len(calls), 1)
        self.assertTrue(report['reintentos']['ya_hechos_hoy'])
        self.assertNotIn('en_espera_por_aplazados', report.get('semillas', {}))

    def test_near_seeds_go_before_author_backlog(self):
        # D7 (23/12/2026): el fondo de autores gastaba antes que las semillas que salen estos días; con poco
        # presupuesto, las cercanas se quedaban sin pedir. Ahora van primero y el resto no las repite.
        calls = []
        saved = (ca.config, ca.provider, ca.reintentar, ca.por_sellos, ca.WORK, ca.por_isbn, ca.semillas_autores,
                 ca.autores_de_novedades, ca.autores_de_altas)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                ca.WORK = Path(tmp)
                ca.config = lambda: ('tag-21', {'semillas_sitemaps': 0, 'semillas_fechas': {'peticiones': 0},
                                                'semillas_mas_vendidos': False, 'semillas_amazon_listados': False,
                                                'semillas_amazon_autores': False, 'semillas_autores': {}, 'max_altas': 2})
                ca.provider = lambda tag: None
                ca.reintentar = lambda *a, **k: (0, 0)
                ca.por_sellos = lambda *a, **k: {'peticiones': 0}
                ca.autores_de_novedades = ca.autores_de_altas = lambda *a, **k: []
                ca.write_json(ca.seeds_path(), {'cola': {
                    'CERCA': {'fecha': '2026-12-24', 'siguiente': '2026-12-30', 'intentos': 1},
                    'LEJOS': {'fecha': '2027-03-01', 'siguiente': '2026-12-23', 'intentos': 1}}})

                def fake_isbn(prov, tag, day, out, budget, only_dated=False, cerca=None, excluir=()):
                    queue = ca.read_json(ca.seeds_path())['cola']
                    due = [i for i in ca.seeds_due(queue, day, only_dated, cerca) if i not in excluir]
                    calls.append(('isbn', due, budget))
                    return {'peticiones': len(due), 'debidas': len(due), 'encontradas': len(due), 'ajenos': 0,
                            'lotes_fallidos': 0, 'en_cola': 2, 'por_via': {'getitems': {'peticiones': len(due)}}}

                def fake_authors(prov, tag, day, known, authors, share, *a, **k):
                    calls.append(('autores', share))
                    return {'peticiones': share}
                ca.por_isbn, ca.semillas_autores = fake_isbn, fake_authors
                ca.main(['descargar', '--dia', '2026-12-23', '--peticiones', '100'])
                report = ca.read_json(ca.WORK / 'informe-2026-12-23.json')
        finally:
            (ca.config, ca.provider, ca.reintentar, ca.por_sellos, ca.WORK, ca.por_isbn, ca.semillas_autores,
             ca.autores_de_novedades, ca.autores_de_altas) = saved
        self.assertEqual([c[0] for c in calls], ['isbn', 'autores', 'isbn'])
        self.assertEqual(calls[0][1], ['CERCA'])
        self.assertEqual(calls[2][1], ['LEJOS'])  # la cercana ya se pidió en la primera pasada
        self.assertEqual(report['semillas']['peticiones'], 2)
        self.assertEqual(report['semillas']['por_via'], {'getitems': {'peticiones': 2}})
        self.assertEqual(report['semillas']['cercanas']['debidas'], 1)

    def test_requeued_editions_keep_their_group_route_and_first_day(self):
        record = {'asin': 'D1', 'isbn13': '1', 'item': {'asin': 'D1'}, 'otras_ediciones': [{'asin': 'D1K'}],
                  'palabras_clave': ['Novela negra', 'Thriller']}
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            ca.reencolar('2026-11-08', [record], [], {'D1': {'primera': '2026-11-01', 'intentos': 2}})
            pending = ca.read_json(ca.pending_path())
        self.assertEqual(pending['D1']['primera'], '2026-11-01')
        self.assertEqual(pending['D1K']['primera'], '2026-11-08')
        self.assertEqual({pending[a]['grupo'] for a in ('D1', 'D1K')}, {'D1'})
        # Al volver a pedirlos, la ruta reproduce los nodos que los clasificaron.
        self.assertEqual(ca.subjects({}, pending['D1']['ruta']), ['Novela negra', 'Thriller'])

    def test_retried_items_carry_their_route_and_editions_are_asked_together(self):
        class Items(FakeProvider):
            def post(self, url, body, headers):
                self.calls.append(body.get('itemIds'))
                return {'itemsResult': {'items': [{'asin': a} for a in body['itemIds']]}}

        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            rows = {f'A{i:02}': {'siguiente': '2026-11-06', 'primera': '2026-11-06'} for i in range(9)}
            rows['ZK'] = {'siguiente': '2026-11-06', 'primera': '2026-11-02', 'grupo': 'Z1', 'ruta': ['Policiaca']}
            rows['Z1'] = {'siguiente': '2026-11-06', 'primera': '2026-11-02', 'grupo': 'Z1', 'ruta': ['Policiaca']}
            ca.write_json(ca.pending_path(), rows)
            prov = Items()
            raw = Path(tmp) / 'raw.jsonl'
            with raw.open('w', encoding='utf-8') as out:
                ca.reintentar(prov, 'tag-21', '2026-11-06', out, 1)
            lines = [json.loads(x) for x in raw.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(prov.calls[0][:2], ['Z1', 'ZK'])
        self.assertEqual(lines[0]['ruta'], ['Policiaca'])

    def test_oldest_due_pending_items_are_asked_first(self):
        class Items(FakeProvider):
            def post(self, url, body, headers):
                self.calls.append(body.get('itemIds'))
                return {'itemsResult': {'items': [{'asin': a} for a in body['itemIds']]}}

        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            due = {f'A{i:02}': {'siguiente': '2026-11-06'} for i in range(10)} | {'Z9': {'siguiente': '2026-10-01'}}
            ca.write_json(ca.pending_path(), due)
            prov = Items()
            with (Path(tmp) / 'raw.jsonl').open('w', encoding='utf-8') as out:
                ca.reintentar(prov, 'tag-21', '2026-11-06', out, 1)
        self.assertEqual(prov.calls[0][0], 'Z9')


class Revisar(unittest.TestCase):
    def test_emptied_or_missing_books_are_a_regression_and_gaps_are_listed(self):
        def book(i, **extra):
            return {'id': i, 'estado': 'publicado', 'titulo': 'T' + i, 'autores': ['A'], 'editorial': 'E',
                    'isbn13': i, 'formatos_compra': [{'formato': 'tapa-blanda'}]} | extra
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            first = ca.revisar('2026-11-05', {'libros': [book('1'), book('2'), book('3')]})
            self.assertFalse(first['regresion'])
            self.assertIsNone(first['comparado_con'])
            again = ca.revisar('2026-11-06', {'libros': [book('1', formatos_compra=[]), book('2', titulo='Otro')]})
        self.assertEqual(again['comparado_con'], '2026-11-05')
        self.assertEqual(again['vaciados'], [{'id': '1', 'campo': 'formatos_compra'}])
        self.assertEqual(again['cambiados'], [{'id': '2', 'campo': 'titulo'}])
        self.assertEqual(again['desaparecidos'], ['3'])
        self.assertEqual(again['sin_enlace'], ['1'])
        self.assertTrue(again['regresion'])


class Client(unittest.TestCase):
    """Reintentos y token como en python-amazon-paapi, sin red."""

    def setUp(self):
        from unittest.mock import patch
        import reading_amazon_market as market
        self.market = market
        self.sleep = patch.object(market.time, 'sleep').start()
        self.addCleanup(patch.stopall)
        self.patch = patch

    def error(self, code, body=b'{}'):
        import io
        from urllib.error import HTTPError
        return HTTPError('https://creatorsapi.amazon/x', code, 'x', {}, io.BytesIO(body))

    def ok(self, data):
        import io
        return io.BytesIO(json.dumps(data).encode())

    def test_expired_token_is_renewed_once_and_the_request_repeated(self):
        client = self.market.CreatorsPrices('id', 'secret', 'tag-21')
        answers = [self.ok({'access_token': 'T1', 'expires_in': 3600}), self.error(401),
                   self.ok({'access_token': 'T2', 'expires_in': 3600}), self.ok({'searchResult': {}})]
        seen = []

        def fake(request, timeout):
            seen.append(request.get_header('Authorization'))
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        with self.patch.object(self.market, 'urlopen', side_effect=fake):
            self.assertEqual(client.post(ca.SEARCH, {}, client.headers()), {'searchResult': {}})
        self.assertEqual(seen, [None, 'Bearer T1', None, 'Bearer T2'])

    def test_token_is_renewed_before_it_expires(self):
        client = self.market.CreatorsPrices('id', 'secret', 'tag-21')
        tokens = [self.ok({'access_token': 'T1', 'expires_in': 3600}), self.ok({'access_token': 'T2', 'expires_in': 3600})]
        with self.patch.object(self.market, 'urlopen', side_effect=tokens):
            self.assertEqual(client.headers()['Authorization'], 'Bearer T1')
            self.assertEqual(client.headers()['Authorization'], 'Bearer T1')
            client.expires = 0
            self.assertEqual(client.headers()['Authorization'], 'Bearer T2')

    def test_server_errors_and_dropped_connections_are_retried(self):
        from urllib.error import URLError
        client = self.market.CreatorsPrices('id', 'secret', 'tag-21')
        with self.patch.object(self.market, 'urlopen',
                               side_effect=[self.error(503), URLError('reset'), self.ok({'searchResult': {}})]):
            self.assertEqual(client.post(ca.SEARCH, {}), {'searchResult': {}})
        with self.patch.object(self.market, 'urlopen', side_effect=[self.error(500)] * 4):
            with self.assertRaisesRegex(RuntimeError, '^Amazon Creators HTTP 500$'):
                client.post(ca.SEARCH, {})

    def test_creators_down_stops_calling_after_a_few_and_probes_now_and_then(self):
        """Caso 10 (25/11): con Creators caído cada petición agotaba sus reintentos y el presupuesto de la noche
        pasaba de los 240 min del job. Tras CORTE caídas seguidas no se llama; cada SONDEO se prueba una."""
        market = self.market
        client = market.CreatorsPrices('id', 'secret', 'tag-21')
        calls = []

        def down(request, timeout):
            calls.append(1)
            raise self.error(503)

        with self.patch.object(market, 'urlopen', side_effect=down):
            for _ in range(market.CORTE + 3 * market.SONDEO):
                with self.assertRaises(market.Unavailable):
                    client.post(ca.SEARCH, {})
        # 4 llamadas (1 + 3 reintentos) por cada una antes del corte y por cada sondeo
        self.assertEqual(len(calls), 4 * (market.CORTE + 3))
        with self.patch.object(market, 'urlopen', side_effect=[self.ok({'searchResult': {}})]):
            for _ in range(market.SONDEO - 1):
                with self.assertRaises(market.Unavailable):
                    client.post(ca.SEARCH, {})
            self.assertEqual(client.post(ca.SEARCH, {}), {'searchResult': {}})  # el sondeo vuelve: se reabre
        self.assertFalse(client.caido)

    def test_every_phase_shares_one_client_so_the_breaker_survives(self):
        """Caso 5 de la ronda 2: cada fase pedía un cliente nuevo y el corte volvía a cero en cada una."""
        env = {'AMAZON_CREATORS_CLIENT_ID': 'id', 'AMAZON_CREATORS_CLIENT_SECRET': 'secret'}
        with self.patch.dict(ca.os.environ, env), self.patch.object(ca, '_CLIENTES', {}):
            first = ca.provider('tag-21')
            first.caidas = self.market.CORTE
            self.assertIs(ca.provider('tag-21'), first)
            self.assertTrue(ca.provider('tag-21').caido, 'la fase siguiente sabe que Creators está caído')
            self.assertIsNot(ca.provider('otro-21'), first)

    def test_main_only_builds_clients_through_provider(self):
        import inspect
        fuente = inspect.getsource(ca)
        self.assertEqual(fuente.count('CreatorsPrices('), 1, 'un cliente nuevo fuera de provider() pierde el corte')

    def test_a_bad_request_is_not_an_outage(self):
        client = self.market.CreatorsPrices('id', 'secret', 'tag-21')
        with self.patch.object(self.market, 'urlopen', side_effect=lambda *a, **k: (_ for _ in ()).throw(self.error(400))):
            for _ in range(self.market.CORTE + 1):
                with self.assertRaises(RuntimeError) as caught:
                    client.post(ca.SEARCH, {})
                self.assertNotIsInstance(caught.exception, self.market.Unavailable)
        self.assertFalse(client.caido)

    def test_seeds_do_not_spend_errors_while_creators_is_down(self):
        """Una caída de toda la noche no puede descartar semillas ni comerse el tiempo del job."""
        market = self.market
        seeds = [isbn('978841111%03d' % n) for n in range(60)]
        calls = []

        def down(request, timeout):
            calls.append(1)
            if b'client_credentials' in request.data:
                return self.ok({'access_token': 'T', 'expires_in': 3600})
            raise self.error(503)

        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            queue = {b: {'primera': '2026-11-01', 'intentos': 0, 'siguiente': '2026-11-06',
                         'errores': ca.DROP_AFTER - 1} for b in seeds}
            ca.write_json(ca.seeds_path(), {'cola': queue})
            with self.patch.object(market, 'urlopen', side_effect=down), \
                    (Path(tmp) / 'raw.jsonl').open('w', encoding='utf-8') as out:
                res = ca.por_isbn(market.CreatorsPrices('id', 'secret', 'tag-21'), 'tag', '2026-11-06', out, 50)
            state = json.loads(ca.seeds_path().read_text(encoding='utf-8'))
        # con errores previos van sueltas (SPLIT_AFTER): 50 peticiones, solo las de antes del corte y los sondeos llaman
        self.assertEqual(res['lotes_fallidos'], 50)
        self.assertLessEqual(len(calls), 1 + 4 * (market.CORTE + 50 // market.SONDEO))
        self.assertEqual(len(state['cola']), len(seeds), 'una caída no descarta ninguna semilla, tampoco antes del corte')
        self.assertGreaterEqual(len(state['cola']), 10)

    def test_not_found_is_an_empty_page_for_the_walk(self):
        client = self.market.CreatorsPrices('id', 'secret', 'tag-21')
        with self.patch.object(self.market, 'urlopen', side_effect=self.error(404)):
            with self.assertRaises(self.market.NotFound):
                client.post(ca.SEARCH, {})

        class Empty(FakeProvider):
            def post(self, url, body, headers):
                self.calls.append(url)
                raise self_market.NotFound('Amazon Creators HTTP 404')

        self_market = self.market
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            out = ca.descargar(Empty(), 'tag-21', 'd', max_requests=100, max_depth=1)
        self.assertEqual((out['peticiones'], out['nodos_leidos'], out['errores']), (1, 1, 0))




class PublisherKey(unittest.TestCase):
    def test_legal_form_trade_words_and_inversions_share_a_key(self):
        for raw, known in [('Grijalbo Comercial, S.a.', 'Grijalbo'), ('Molino,editorial', 'Molino'),
                           ('Errata Naturae Editores S.l', 'Errata naturae'), ('Hoaki Books', 'Hoaki'),
                           ('Altamarea Edición de Libros SL', 'Altamarea Ediciones'),
                           ('GTM Ediciones C.b.', 'GTM Ediciones'), ('Candlewick Press (ma)', 'Candlewick Press'),
                           ('Comanegra', 'Editorial Comanegra'), ('Satori Ediciones C.b.', 'Satori')]:
            with self.subTest(raw=raw):
                self.assertEqual(ca.publisher_key(raw), ca.publisher_key(known))
        # «Libros» y «Press» son parte del nombre, no oficio
        self.assertNotEqual(ca.publisher_key('Ediciones la Cúpula, S.l.'), ca.publisher_key('Libros Cúpula'))
        self.assertNotEqual(ca.publisher_key('Peninsula Press Ltd'), ca.publisher_key('Ediciones Península'))
        self.assertEqual(ca.publisher_key('Editorial'), '')
        # sin puntos, la forma jurídica solo cuenta en mayúsculas: «As», «Sa» o «Cb» pueden ser el nombre
        for real in ('Ediciones As', 'Editorial Sa', 'Cb'):
            with self.subTest(real=real):
                self.assertTrue(ca.publisher_key(real))
        self.assertEqual(ca.publisher_key('Plan B Publicaciones, S.l.'), ca.publisher_key('Plan B SL'))
        # 18/12: variantes reales que dejaban libros sin su página de sello
        for raw, known in [('Harper Collins', 'Harpercollins'), ('Salterrae', 'Editorial SAL Terrae'),
                           ('Aranzadi,s.a.,editorial', 'Aranzadi'), ('Atelier', 'Atelier Libros'),
                           ('Babidi-bu Libros', 'Babidí-bú'), ('Capitan Swing S.l', 'Capitán Swing Libros'),
                           ('Punto Rojo Editorial', 'Punto Rojo Libros'), ('Alba Libros S.l.', 'Alba Editorial')]:
            with self.subTest(raw=raw):
                self.assertEqual(ca.publisher_key(raw), ca.publisher_key(known))
        self.assertEqual(ca.publisher_key('Libros'), 'libros')
        # P13 18/12: «Grupo Editorial» es oficio y el artículo no es nombre; «Grupo» suelto sí lo es
        for raw, known in [('Letrame Grupo Editorial', 'Letrame'), ('Libros del Lince', 'Los Libros del Lince'),
                           ('Azur Editorial', 'Azur Grupo Editorial'), ('Circulo Rojo Editorial', 'Grupo Editorial Círculo Rojo')]:
            with self.subTest(raw=raw):
                self.assertEqual(ca.publisher_key(raw), ca.publisher_key(known))
        self.assertNotEqual(ca.publisher_key('Grupo Anaya'), ca.publisher_key('Anaya'))
        self.assertNotEqual(ca.publisher_key('Norma S a Editorial'), ca.publisher_key('Norma Editorial'))

    def test_index_links_only_unambiguous_keys_and_prefers_the_directory(self):
        directory = [{'nombre': 'Maeva', 'slug': 'maeva'}, {'nombre': 'Grijalbo', 'slug': 'grijalbo'},
                     {'nombre': 'Ediciones Sur', 'slug': 'sur-a'}, {'nombre': 'Sur Editores', 'slug': 'sur-b'}]
        catalogue = [{'nombre': 'Maeva Ediciones', 'slug': 'maeva-ediciones'}, {'nombre': 'Molino', 'slug': 'molino'}]
        index = ca.publisher_key_index(directory, catalogue)
        self.assertEqual(index[ca.publisher_key('Maeva, S.a.')], ('maeva', 'directorio'))
        self.assertEqual(index[ca.publisher_key('Grijalbo Comercial, S.a.')], ('grijalbo', 'directorio'))
        self.assertEqual(index[ca.publisher_key('Molino,editorial')], ('molino', 'catalogo'))
        self.assertNotIn(ca.publisher_key('Sur'), index)


    def test_two_asins_with_one_isbn_and_different_titles_give_one_candidate(self):
        """09/11: dos ASIN con el mismo ISBN y títulos distintos llegaron a aplicar con la misma id y tumbaron la carga."""
        same = isbn('979138835111')
        rows = [item('C1', same, title='Quién mató a Max'), item('C2', same, title='Quién mató a Max: calendario')]
        with tempfile.TemporaryDirectory() as tmp:
            ca.WORK = Path(tmp)
            (Path(tmp) / 'raw').mkdir()
            (Path(tmp) / 'raw' / '2026-11-09.jsonl').write_text(
                ''.join(json.dumps({'nodo': '1', 'ruta': [], 'item': r}) + chr(10) for r in rows), encoding='utf-8')
            out = ca.transformar('2026-11-09', {'libros': []})
        self.assertEqual(out['candidatos'], 1)
        self.assertEqual([f['motivo'] for f in out['fallos']], ['mismo ISBN que otro candidato de la tanda'])

class PortadaDeLaApi(unittest.TestCase):
    """La carga pide images.primary.large y usa la cubierta de la edición; la tipográfica es solo el respaldo."""
    def record(self, url='https://m.media-amazon.com/images/I/71abc+Xy-Z._SL500_.jpg'):
        found = item()
        if url:
            found['images'] = {'primary': {'large': {'url': url}}}
        return {'isbn13': isbn('978841234567'), 'portada_fuente_url': 'https://www.amazon.es/dp/B000000001',
                'cover_use_basis': ca.COVER_BASIS, 'item': found}

    def test_intake_asks_amazon_for_the_cover(self):
        self.assertIn('images.primary.large', ca.RESOURCES)

    def test_las_portadas_se_preparan_a_la_vez_y_cada_fallo_es_de_su_libro(self):
        """27/12: una detrás de otra eran 30 min de cada carga."""
        import threading
        juntas = threading.Barrier(2, timeout=10)  # si fueran en serie, la primera esperaría hasta caducar
        def bajar(url):
            juntas.wait()
            if 'mala' in url:
                raise OSError('caída')
            return url.encode()
        def ficha(nombre):
            return {'item': {'images': {'primary': {'large': {'url': f'https://m.media-amazon.com/images/I/{nombre}.jpg'}}}}}
        buena, mala, rota = ficha('buena'), ficha('mala'), {'item': {}}
        def tipografica(record):
            if record is rota:
                raise ValueError('sin datos')
            return b'T', b't', (1, 1)
        out = ca.portadas([buena, mala, rota], bajar, lambda raw: (raw, b's', (650, 988)), tipografica)
        self.assertEqual(out[id(buena)].result()[0], b'https://m.media-amazon.com/images/I/buena.jpg')
        self.assertEqual(out[id(mala)].result(), (b'T', b't', (1, 1), False))
        with self.assertRaises(ValueError):
            out[id(rota)].result()

    def test_real_cover_wins_and_typographic_is_the_fallback(self):
        fetched = []
        typographic = lambda record: (b't', b'ts', (600, 900))  # noqa: E731
        record = self.record()
        out = ca.cover_for(record, lambda url: fetched.append(url) or b'raw', lambda raw: (b'big', b'small', (650, 988)), typographic)
        self.assertEqual(out, (b'big', b'small', (650, 988), True))
        self.assertEqual(fetched, ['https://m.media-amazon.com/images/I/71abc+Xy-Z.jpg'], 'a tamaño completo, sin ._SL500_')
        self.assertEqual(record['portada_fuente_url'], fetched[0])
        self.assertEqual(record['cover_use_basis'], ca.AMAZON_COVER_BASIS)

        def placeholder(raw):
            raise ValueError('cuadrada o pequeña')
        for record, convert in [(self.record(), placeholder), (self.record(url=None), None)]:
            self.assertEqual(ca.cover_for(record, lambda url: b'raw', convert, typographic), (b't', b'ts', (600, 900), False))
            self.assertEqual(record['cover_use_basis'], ca.COVER_BASIS)
            self.assertEqual(record['portada_fuente_url'], 'https://www.amazon.es/dp/B000000001')


class Clash(ValueError):
    """Como build-reading-catalogue.ValidationError: el dueño va en atributos, no en el texto."""

    def __init__(self, message, libro=None, otro=None):
        super().__init__(message)
        self.libro, self.otro = libro, otro


class GlobalValidationIsolation(unittest.TestCase):
    """R2-06 (GPT, 26/11): un fallo global sin isbn en el texto tumbaba el lote entero con SystemExit."""

    def catalogue(self, *ids):
        return {'categorias': [{'id': 'c'}], 'libros': [{'id': i} for i in ids],
                'libro_categorias': [{'libro_id': i, 'categoria_id': 'c'} for i in ids]}

    def run_isolation(self, catalogue, added, bad):
        dropped = []

        def validate(data):
            present = {b['id'] for b in data['libros']}
            for rule in bad:
                if rule <= present:
                    raise Clash('dos fichas chocan')  # sin ids ni isbn en el texto

        def drop(book_id, reason):
            dropped.append(book_id)
            catalogue['libros'] = [b for b in catalogue['libros'] if b['id'] != book_id]
            added.discard(book_id)
        ca.isolate_global(catalogue, added, validate, drop, {'c'})
        return dropped

    def test_unattributed_clash_drops_only_the_new_book_that_causes_it(self):
        catalogue = self.catalogue('p1', 'p2', 'n1', 'n2', 'n3', 'n4', 'n5')
        dropped = self.run_isolation(catalogue, {'n1', 'n2', 'n3', 'n4', 'n5'}, [{'p1', 'n4'}])
        self.assertEqual(dropped, ['n4'])
        self.assertEqual([b['id'] for b in catalogue['libros']], ['p1', 'p2', 'n1', 'n2', 'n3', 'n5'])

    def test_clash_between_two_new_books_keeps_the_first(self):
        dropped = self.run_isolation(self.catalogue('p1', 'n1', 'n2', 'n3'), {'n1', 'n2', 'n3'}, [{'n1', 'n3'}])
        self.assertEqual(dropped, ['n3'])

    def test_named_owner_is_dropped_without_searching(self):
        catalogue, calls = self.catalogue('p1', 'n1', 'n2'), []

        def validate(data):
            calls.append(len(data['libros']))
            if any(b['id'] == 'n2' for b in data['libros']):
                raise Clash('portada repetida', libro='p1', otro='n2')
        ca.isolate_global(catalogue, {'n1', 'n2'}, validate,
                          lambda i, r: catalogue.update(libros=[b for b in catalogue['libros'] if b['id'] != i]))
        self.assertEqual([b['id'] for b in catalogue['libros']], ['p1', 'n1'])
        self.assertEqual(calls, [3, 1, 2])  # entero, base sin altas (R3-04), sin el culpable

    def test_failure_already_in_the_published_catalogue_is_raised_not_blamed_on_new_books(self):
        with self.assertRaises(Clash):
            self.run_isolation(self.catalogue('p1', 'p2', 'n1'), {'n1'}, [{'p1', 'p2'}])

    def test_new_book_named_in_a_failure_already_in_the_base_is_not_dropped(self):
        """R3-04 GPT (26/11): el error citaba al alta como gemelo de un defecto previo y se apartaba a un inocente."""
        catalogue, dropped = self.catalogue('p1', 'n1'), []

        def validate(data):
            if any(b['id'] == 'p1' for b in data['libros']):
                raise Clash('ficha rota', libro='p1', otro='n1')
        with self.assertRaises(Clash):
            ca.isolate_global(catalogue, {'n1'}, validate, lambda i, r: dropped.append(i))
        self.assertEqual(dropped, [])


class PortadasRepetidas(unittest.TestCase):
    def test_todas_de_una_vez_y_nunca_un_publicado(self):
        """28/12: 56 portadas repetidas costaron 56 validaciones del catálogo entero y la carga no llegó a publicar."""
        libros = [{'id': i, 'portada_local': p} for i, p in
                  (('n1', 'a'), ('p1', 'a'), ('p2', 'a'), ('n2', 'b'), ('n3', 'b'), ('n4', 'c'), ('n5', 'ilegible'), ('n6', 'ilegible'))]
        huella = {'a': 'A', 'b': 'B', 'c': 'C'}.get
        self.assertEqual(ca.portadas_repetidas(libros, {'n1', 'n2', 'n3', 'n4', 'n5', 'n6'}, huella), [('n1', 'p1'), ('n3', 'n2')])


class InformeArtefactoTest(unittest.TestCase):
    def test_el_informe_con_nodos_sin_mapear_y_ejemplos_va_a_la_carpeta_del_artefacto(self):
        informe = {'aplicar': {'publicados': 3, 'nodos_sin_mapear': {'123': 4}, 'ejemplos': {'motivo #': [{'isbn13': 'x'}]}}}
        with tempfile.TemporaryDirectory() as tmp:
            ca.guardar_informe_artefacto(informe, '2026-12-13', 'todo', root=Path(tmp))
            salida = Path(tmp) / '.ci/reading-intake/carga-2026-12-13-todo.json'
            guardado = json.loads(salida.read_text(encoding='utf-8'))
        self.assertEqual(guardado['aplicar']['nodos_sin_mapear'], {'123': 4})
        self.assertEqual(guardado['aplicar']['ejemplos'], {'motivo #': [{'isbn13': 'x'}]})

    def test_main_lo_llama_y_el_workflow_sube_esa_carpeta(self):
        raiz = Path(__file__).resolve().parents[1]
        self.assertIn('guardar_informe_artefacto(report, args.dia, args.fase)', (raiz / 'scripts/catalogo_amazon.py').read_text(encoding='utf-8'))
        flujo = (raiz / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8')
        self.assertIn('path: .ci/reading-intake/', flujo)


class ReenlazarPublicados(unittest.TestCase):
    """b6 (16/12): la carga repara los libros ya publicados cuyo sello tiene ficha y les falta el enlace."""

    def resolver(self, name):
        fichas = {
            'Amarante': {'name': 'Amarante', 'slug': 'amarante'},
            'Épeiron': {'name': 'Épeiron', 'slug': 'epeiron', 'catalogo': True},
        }
        return fichas.get(name, {'name': name, 'slug': None})

    def libros(self):
        return [
            {'id': 'a', 'estado': 'publicado', 'editorial': 'Amarante'},
            {'id': 'b', 'estado': 'publicado', 'editorial': 'Épeiron'},
            {'id': 'c', 'estado': 'publicado', 'editorial': 'Sin ficha'},
            {'id': 'd', 'estado': 'publicado', 'editorial': 'Amarante', 'editorial_slug': 'otro'},
            {'id': 'e', 'estado': 'borrador', 'editorial': 'Amarante'},
            {'id': 'f', 'estado': 'publicado', 'editorial': 'Amarante'},
        ]

    def test_enlaza_toda_la_clase_y_deja_lo_demas(self):
        libros = self.libros()
        self.assertEqual(ca.relink_published(libros, self.resolver, skip={'f'}), 2)
        por_id = {b['id']: b for b in libros}
        self.assertEqual(por_id['a']['editorial_slug'], 'amarante')
        self.assertEqual(por_id['b']['editorial_catalogo_slug'], 'epeiron')
        self.assertNotIn('editorial_slug', por_id['b'])
        for sin_cambio in 'cdef':
            self.assertEqual(por_id[sin_cambio].get('editorial_slug'), {'d': 'otro'}.get(sin_cambio))
            self.assertNotIn('editorial_catalogo_slug', por_id[sin_cambio])

    def test_es_idempotente(self):
        libros = self.libros()
        ca.relink_published(libros, self.resolver)
        self.assertEqual(ca.relink_published(libros, self.resolver), 0)

    def test_aplicar_no_publica_sin_portada_real(self):
        # Solo entran libros con cubierta (20/12): sin la de Amazon el alta se rechaza antes de crear el libro y
        # `reencolar` la vuelve a pedir con el calendario de reintentos.
        fuente = (Path(__file__).resolve().parents[1] / 'scripts/catalogo_amazon.py').read_text(encoding='utf-8')
        cuerpo = fuente[fuente.index('def aplicar('):fuente.index('def owners(')]
        rechazo = cuerpo.index("if not real:\n                # Solo entran libros con cubierta")
        self.assertLess(cuerpo.index('covers[id(record)].result()'), rechazo)
        self.assertLess(rechazo, cuerpo.index("raise Rejected('sin portada')"))
        self.assertLess(cuerpo.index("raise Rejected('sin portada')"), cuerpo.index('book = make_book('))

    def test_aplicar_lo_ejecuta_en_la_carga(self):
        fuente = (Path(__file__).resolve().parents[1] / 'scripts/catalogo_amazon.py').read_text(encoding='utf-8')
        self.assertIn("repairs = reparar_local(catalogue, root, resolve=publisher_for, skip=set(added))", fuente)


if __name__ == '__main__':
    unittest.main()
