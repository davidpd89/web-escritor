import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

import editoriales_desde_libros as mod  # noqa: E402


def ttl_page(isbn, sello, empresa):
    return (f'<link rel="canonical" href="https://www.todostuslibros.com/libros/titulo_{isbn}">'
            f'<dt>Editorial</dt><dd>{sello}</dd>'
            f'<div class="block-dato security"><strong>{empresa}<br>Calle Falsa 1, Madrid</strong></div>')


def book(isbn, editorial, **extra):
    return {'isbn13': isbn, 'editorial': editorial, **extra}


DIRECTORY = [{'nombre': 'Capitán Swing', 'slug': 'capitan-swing', 'alias': ['Capitán Swing']}]


class AsignarTest(unittest.TestCase):
    def run_asignar(self, books, pages, minimo=2, store=None):
        store = store or {'schema_version': 1, 'editoriales': []}
        calls = []

        def consulta(isbn):
            calls.append(isbn)
            value = pages.get(isbn, '')
            if isinstance(value, Exception):
                raise value
            return value
        stats = mod.asignar(books, store, DIRECTORY, {'capitan swing'}, {'capitan-swing'}, consulta, minimo,
                            '2026-12-15')
        return stats, store, calls

    def test_enlaza_ficha_existente_con_otra_escritura_sin_red(self):
        books = [book('9788412345678', 'Capitan Swing S.l')]
        stats = mod.asignar(books, {'schema_version': 1, 'editoriales': []}, DIRECTORY, set(), set(), None, 3,
                            '2026-12-15')
        self.assertEqual(books[0]['editorial_slug'], 'capitan-swing')
        self.assertEqual(books[0]['editorial'], 'Capitán Swing')
        self.assertEqual(stats['enlazados_ficha_existente'], 1)

    def test_sello_del_catalogo_duplicado_del_directorio_pasa_al_directorio(self):
        """«Maeva Ediciones» (catálogo) y «Ediciones Maeva» (directorio): un solo sello, el del directorio."""
        store = {'schema_version': 1, 'editoriales': [
            {'slug': 'capitan-swing-libros', 'nombre': 'Capitán Swing Libros'},
            {'slug': 'hoja-de-lata', 'nombre': 'Hoja de Lata'}]}
        books = [book('9788412345678', 'Capitán Swing Libros', editorial_catalogo_slug='capitan-swing-libros'),
                 book('9788411111111', 'Hoja de Lata', editorial_catalogo_slug='hoja-de-lata')]
        stats = mod.asignar(books, store, DIRECTORY, set(), set(), None, 3, '2026-12-18')
        self.assertEqual(books[0].get('editorial_slug'), 'capitan-swing')
        self.assertNotIn('editorial_catalogo_slug', books[0])
        self.assertEqual(books[0]['editorial'], 'Capitán Swing')
        self.assertEqual(books[1]['editorial_catalogo_slug'], 'hoja-de-lata')
        self.assertEqual(stats['reenlazados_al_directorio'], 1)

    def test_crea_sello_confirmado_por_ttl_y_enlaza_todos(self):
        books = [book('9788411111111', 'Hoja de Lata S.L.'), book('9788411111112', 'Hoja de Lata')]
        pages = {'9788411111111': ttl_page('9788411111111', 'Hoja de Lata', 'Hoja de Lata Editorial SL')}
        stats, store, _ = self.run_asignar(books, pages)
        self.assertEqual(stats['sellos_creados'], 1)
        record = store['editoriales'][0]
        self.assertEqual(record['nombre'], 'Hoja de Lata')
        self.assertTrue(record['fuentes'][0]['url'].startswith('https://www.todostuslibros.com/libros/'))
        self.assertEqual({b['editorial_catalogo_slug'] for b in books}, {record['slug']})

    def test_grupo_es_el_sello_con_otra_escritura_o_el_grupo_limpio(self):
        self.assertEqual(mod.group_for('Uned', 'Editorial UNED'), 'Uned')
        self.assertEqual(mod.group_for('El Séptimo Cielo', 'ElSeptimoCielo'), 'El Séptimo Cielo')
        self.assertEqual(mod.group_for('Capitán Swing', 'CAPITÁN SWING LIBROS'), 'Capitán Swing')
        self.assertEqual(mod.group_for('Alianza Editorial', 'Nombre de la empresa: GRUPO ANAYA.'), 'Grupo Anaya')
        self.assertEqual(mod.group_for('Planeta', 'Grupo Planeta'), 'Grupo Planeta')
        self.assertEqual(mod.group_for('Taurus', 'Penguin Random House Grupo Editorial'),
                         'Penguin Random House Grupo Editorial')
        self.assertEqual(mod.group_for('Sello', 'if {'), 'Sello')

    def test_repara_grupos_de_fichas_antiguas(self):
        store = {'editoriales': [{'nombre': 'Capitán Swing Libros', 'grupo': 'CAPITÁN SWING LIBROS'},
                                 {'nombre': 'Fandom Books', 'grupo': 'GRUPO ANAYA'},
                                 {'nombre': 'Lumen', 'grupo': 'Penguin Random House Grupo Editorial'}]}
        self.assertEqual(mod.reparar_grupos(store), 2)
        self.assertEqual([p['grupo'] for p in store['editoriales']],
                         ['Capitán Swing Libros', 'Grupo Anaya', 'Penguin Random House Grupo Editorial'])
        self.assertEqual(mod.reparar_grupos(store), 0)

    def test_nombre_de_grupo_cada_libro_va_a_su_sello(self):
        books = [book('9788411111111', 'Penguin Random House Grupo Editorial'),
                 book('9788411111112', 'Penguin Random House Grupo Editorial')]
        pages = {i: ttl_page(i, 'Lumen', 'Penguin Random House Grupo Editorial') for i in ('9788411111111', '9788411111112')}
        stats, store, _ = self.run_asignar(books, pages)
        self.assertEqual([(p['nombre'], p['grupo']) for p in store['editoriales']],
                         [('Lumen', 'Penguin Random House Grupo Editorial')])
        self.assertEqual(stats['enlazados_por_isbn'], 2)
        self.assertEqual({b['editorial'] for b in books}, {'Lumen'})

    def test_nombre_solo_de_oficio_cada_libro_va_a_su_sello_por_el_isbn(self):
        """27/12: 69 libros de Lefebvre-El Derecho con editorial «Editorial» no entraban en la cola (clave vacía). El
        registro trae «Lefebvre-El Derecho, S.A.0»: sello limpio, la razón social del propio sello no es grupo."""
        books = [book('9791388366000', 'Editorial'), book('9791387925000', 'Editorial'),
                 book('9780000000002', 'Editorial')]
        pages = {i: ttl_page(i, 'Lefebvre-El Derecho, S.A.0', 'Lefebvre-El Derecho, S.A.')
                 for i in ('9791388366000', '9791387925000')}
        stats, store, calls = self.run_asignar(books, pages, minimo=1)
        self.assertEqual([(p['slug'], p['nombre'], p['grupo']) for p in store['editoriales']],
                         [('lefebvre-el-derecho', 'Lefebvre-El Derecho', 'Lefebvre-El Derecho')])
        self.assertEqual([b.get('editorial_catalogo_slug') for b in books], ['lefebvre-el-derecho'] * 2 + [None])
        self.assertEqual(books[2]['editorial'], 'Editorial')  # sin ISBN español no hay registro: se queda en texto
        self.assertEqual((stats['enlazados_por_isbn'], sorted(calls)), (2, ['9791387925000', '9791388366000']))

    def test_repara_nombres_de_fichas_y_junta_las_duplicadas_de_la_misma_empresa(self):
        def ficha(slug, nombre, grupo):
            return {'slug': slug, 'nombre': nombre, 'grupo': grupo, 'fuentes': [{'titulo': 't', 'url': f'https://x/{slug}'}]}
        store = {'editoriales': [
            ficha('fandogamia-editorial-c-b', 'Fandogamia Editorial, C.b.', 'Fandogamia Editorial, C.b.'),
            ficha('doce-calles', 'Doce Calles', 'Doce Calles'),
            ficha('docecalles-com', 'Docecalles.com', 'Doce Calles'),
            ficha('editorial-edita', 'Editorial Edita', 'Editorial Edita'),
            ficha('edita-es', 'Edita.es', 'Grupo Editorial - CEP i Nansa'),
            ficha('harpercollins', 'HarperCollins', 'HarperCollins'),
            ficha('alfaguara-com', 'Alfaguara.com', 'Alfaguara')]}
        books = [book('1', 'Fandogamia Editorial, C.b.', editorial_catalogo_slug='fandogamia-editorial-c-b'),
                 book('2', 'Docecalles.com', editorial_catalogo_slug='docecalles-com'),
                 book('3', 'Edita.es', editorial_catalogo_slug='edita-es')]
        self.assertEqual(mod.reparar_nombres(store, books, {'alfaguara'}), 2)
        self.assertEqual([(p['slug'], p['nombre']) for p in store['editoriales']],
                         [('fandogamia-editorial-c-b', 'Fandogamia Editorial'), ('doce-calles', 'Doce Calles'),
                          ('editorial-edita', 'Editorial Edita'), ('edita-es', 'Edita.es'),
                          ('harpercollins', 'HarperCollins'), ('alfaguara-com', 'Alfaguara.com')])
        self.assertEqual(len(store['editoriales'][1]['fuentes']), 2)
        self.assertEqual([(b['editorial'], b['editorial_catalogo_slug']) for b in books],
                         [('Fandogamia Editorial', 'fandogamia-editorial-c-b'), ('Doce Calles', 'doce-calles'),
                          ('Edita.es', 'edita-es')])
        retirada = {'url': '/recomendaciones/editoriales/docecalles-com/',
                    'sustituidaPor': ['/recomendaciones/editoriales/doce-calles/']}
        self.assertEqual(store['retiradas'], [retirada])  # sin apuntarla, su dirección publicada daría 404
        self.assertEqual(mod.reparar_nombres(store, books, {'alfaguara'}), 0)
        self.assertEqual(store['retiradas'], [retirada])
        self.assertEqual(mod.reparar_grupos(store), 1)  # «Fandogamia Editorial, C.b.» como grupo: el propio sello
        self.assertEqual(store['editoriales'][0]['grupo'], 'Fandogamia Editorial')

    def test_retirada_sigue_a_su_heredera(self):
        store = {'editoriales': []}
        mod.apuntar_retiradas(store, {'a-com': {'slug': 'a'}})
        mod.apuntar_retiradas(store, {'a': {'slug': 'b'}})
        self.assertEqual({r['url']: r['sustituidaPor'] for r in store['retiradas']}, {
            '/recomendaciones/editoriales/a-com/': ['/recomendaciones/editoriales/b/'],
            '/recomendaciones/editoriales/a/': ['/recomendaciones/editoriales/b/']})

    def test_grupo_sin_razon_social_ni_direccion_web(self):
        sellos = {'olelibros': 'Olelibros', 'libroslibres': 'Libros Libres'}
        self.assertEqual(mod.group_for('Foca Ediciones', 'Ediciones Akal S.A.'), 'Ediciones Akal')
        self.assertEqual(mod.group_for('Ediciones Universidad San Dámaso', 'www.sandamaso.es', sellos),
                         'Ediciones Universidad San Dámaso')
        self.assertEqual(mod.group_for('Cuac', 'Olelibros.com', sellos), 'Olelibros')
        self.assertEqual(mod.group_for('Voz de Papel', 'www.libroslibres.com', sellos), 'Libros Libres')
        self.assertEqual(mod.group_for('Libros Libres', 'www.libroslibres.com', sellos), 'Libros Libres')
        self.assertEqual(mod.group_for('Sello', 'www.otraempresa.com'), 'Otraempresa')

    def test_el_autor_como_editorial_que_el_registro_da_por_autoedicion(self):
        books = [book('9788411111111', 'Enrique Ruiz', autores=['Enrique Ruiz Pérez'])]
        stats, store, _ = self.run_asignar(books, {'9788411111111': ttl_page('9788411111111', 'Autoedición', '')}, minimo=1)
        self.assertEqual((books[0]['editorial'], store['editoriales'], stats['autoedicion']), ('Autoedición', [], 1))
        self.assertTrue(mod.autopublicado(books[0]))

    def test_marca_de_otra_empresa_conserva_su_nombre(self):
        """«Icaria» de «Ediciones de Intervención Cultural»: el sello es Icaria y la empresa, su grupo."""
        books = [book(f'978841111111{i}', 'Icaria Editorial', autores=[f'Autora {i}']) for i in range(3)]
        pages = {b['isbn13']: ttl_page(b['isbn13'], 'Ediciones de Intervención Cultural', '') for b in books}
        _, store, _ = self.run_asignar(books, pages, minimo=1)
        self.assertEqual([(p['nombre'], p['grupo']) for p in store['editoriales']],
                         [('Icaria Editorial', 'Ediciones de Intervención Cultural')])

    def test_razon_social_en_el_registro_es_el_mismo_sello(self):
        self.assertTrue(mod.mismo_sello(mod.publisher_key('Edebé'), 'Grupo EDEBÉ'))
        self.assertTrue(mod.mismo_sello(mod.publisher_key('LID Editorial'), 'LID Editorial Empresarial'))
        self.assertTrue(mod.mismo_sello(mod.publisher_key('Geoforenseek Editorial Científica y Académica'),
                                        'Geoforenseek Editorial Cientifica y Acad'))
        self.assertFalse(mod.mismo_sello(mod.publisher_key('Narrativa'), 'Sexto Piso'))
        self.assertFalse(mod.mismo_sello('', 'Sexto Piso'))

    def test_sello_extranjero_con_la_ficha_de_amazon_como_fuente(self):
        def ext(n, editorial, autor):
            return book(f'97815000000{n:02d}', editorial, autores=[autor], fuente_publicacion_url=f'https://www.amazon.es/dp/X{n}')
        books = [ext(1, 'Ediciones Olejnik', 'Ana Gil'), ext(2, 'Ediciones Olejnik', 'Luis Paz'),
                 ext(3, 'Rubin Editorial', 'Rubén Centurión'), ext(4, 'Legare Street Press', 'Ana Gil'),
                 ext(5, 'Legare Street Press', 'Luis Paz'), ext(6, 'Lulu.com', 'Ana Gil'), ext(7, 'Lulu.com', 'Luis Paz'),
                 ext(8, 'Sánchez Molina, Yesmin', 'Ana Gil'), ext(9, 'Sánchez Molina, Yesmin', 'Luis Paz')]
        stats, store, calls = self.run_asignar(books, {}, minimo=1)
        self.assertEqual([p['nombre'] for p in store['editoriales']], ['Ediciones Olejnik'])
        self.assertEqual((calls, stats['enlazados_extranjeros']), ([], 2))
        self.assertEqual(store['editoriales'][0]['fuentes'][0]['url'], 'https://www.amazon.es/dp/X1')

    def test_no_consulta_isbn_extranjero_ni_bajo_minimo(self):
        books = [book('9781234567890', 'Lulu.com'), book('9781234567891', 'Lulu.com'), book('9788499999999', 'Solo Uno')]
        stats, store, calls = self.run_asignar(books, {})
        self.assertEqual(calls, [])
        self.assertEqual(store['editoriales'], [])

    def test_corte_de_la_fuente_guarda_lo_hecho(self):
        books = [book('9788411111111', 'Alfa'), book('9788411111112', 'Alfa'),
                 book('9788422222221', 'Beta'), book('9788422222222', 'Beta')]
        pages = {'9788411111111': ttl_page('9788411111111', 'Alfa', 'Alfa Ediciones SL'),
                 '9788422222221': HTTPError('u', 429, 'too many', {}, None)}
        stats, store, _ = self.run_asignar(books, pages)
        self.assertEqual(stats['sellos_creados'], 1)
        self.assertEqual(stats['fuente_cortada_429'], 1)


class ColaAutomaticaTest(unittest.TestCase):
    """La cola de sellos sin ficha la consume la carga nocturna: avanza por nº de libros y no repite lo no confirmado."""

    def libros(self):
        # «Lulu» (3 libros) no se confirma nunca; «Alfa» (2) sí; la clase: lo no confirmado no bloquea el cupo
        return [book(f'978840000000{i}', 'Lulu') for i in range(3)] + [
            book('9788411111111', 'Alfa'), book('9788411111112', 'Alfa')]

    def pasada(self, books, attempts, today, max_sellos=1, store=None, stop=None):
        store = store if store is not None else {'schema_version': 1, 'editoriales': []}
        pages = {'9788411111111': ttl_page('9788411111111', 'Alfa', 'Alfa Ediciones SL')}
        calls = []

        def consulta(isbn):
            calls.append(isbn)
            return pages.get(isbn, '')
        stats = mod.asignar(books, store, DIRECTORY, set(), set(), consulta, 2, today, max_sellos,
                            intentos=attempts, stop=stop)
        return stats, store, calls

    def test_cada_noche_avanza_por_la_cola_sin_repetir_lo_no_confirmado(self):
        books, attempts = self.libros(), {}
        stats, store, _ = self.pasada(books, attempts, '2026-12-16')   # cupo 1: solo prueba «lulu» (la de más libros)
        self.assertEqual((stats['sin_confirmar'], stats['sellos_creados']), (1, 0))
        self.assertEqual(attempts['lulu']['resultado'], 'sin_confirmar')
        stats, store, _ = self.pasada(books, attempts, '2026-12-17', store=store)   # «lulu» ya probada: toca «alfa»
        self.assertEqual(stats['sellos_creados'], 1)
        self.assertEqual(stats['claves_ya_probadas'], 1)
        self.assertTrue(mod.linked(books[3]))

    def test_lo_no_confirmado_se_reintenta_pasados_los_dias(self):
        books, attempts = self.libros(), {'lulu': {'fecha': '2026-12-16', 'resultado': 'sin_confirmar'}}
        self.assertFalse(mod.pendiente_de_probar(attempts, 'lulu', '2027-01-14'))
        self.assertTrue(mod.pendiente_de_probar(attempts, 'lulu', '2027-01-15'))
        stats, _, calls = self.pasada(books, attempts, '2027-01-15')
        self.assertEqual(stats['claves_ya_probadas'], 0)
        self.assertTrue(calls)

    def test_el_plazo_corta_sin_anotar_intentos(self):
        attempts = {}
        stats, _, calls = self.pasada(self.libros(), attempts, '2026-12-16', max_sellos=5, stop=lambda: True)
        self.assertEqual((calls, attempts, stats['cortado_por_plazo']), ([], {}, 1))

    def test_procesar_escribe_intentos_y_la_segunda_pasada_no_pide_lo_mismo(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            (root / 'data/reading-publishers.json').write_text('{"schema_version": 1, "editoriales": []}', encoding='utf-8')
            (root / 'data/editoriales.json').write_text('{"publishers": []}', encoding='utf-8')
            calls = []
            original = mod.directory_entries
            mod.directory_entries = lambda r: ([], set(), set())
            import reading_catalogue_store as store_mod
            original_load = store_mod.load
            store_mod.load = lambda path: {'libros': self.libros()}
            try:
                def consulta(isbn):
                    calls.append(isbn)
                    return ''
                stats, changed = mod.procesar(root, minimo=2, max_sellos=5, consulta=consulta, today='2026-12-16',
                                              escribir=True)
                first = len(calls)
                saved = json.loads((root / mod.INTENTOS).read_text(encoding='utf-8'))
                stats2, _ = mod.procesar(root, minimo=2, max_sellos=5, consulta=consulta, today='2026-12-17',
                                         escribir=True)
            finally:
                mod.directory_entries = original
                store_mod.load = original_load
            self.assertFalse(changed)
            self.assertEqual({k for k in saved if not k.startswith('isbn:')}, {'lulu', 'alfa'})
            self.assertGreater(first, 0)
            self.assertEqual(len(calls), first)   # la segunda noche no repite ninguna petición
            self.assertEqual(stats2['claves_ya_probadas'], 2)

    def test_la_carga_nocturna_llama_a_la_fase_y_el_estado_guarda_los_intentos(self):
        root = Path(__file__).resolve().parents[1]
        refresh = (root / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8')
        # Lo que cambian los sellos cuenta para publicar, se escriba como se escriba la condición (24/12: la carga urgente
        # los deja para la nocturna y el texto exacto dejó main en rojo).
        self.assertRegex(refresh, r'changed = .*\bsellos_refresh\(\).* or changed')
        self.assertIn("degrade('fichas de sello'", refresh)
        estado = (root / 'scripts/catalogo_estado.py').read_text(encoding='utf-8')
        self.assertIn("'intentos-sellos.json'", estado)


if __name__ == '__main__':
    unittest.main()
