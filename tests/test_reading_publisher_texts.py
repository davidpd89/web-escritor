"""Textos propios de editorial (scripts/reading-publisher-texts.py): validador, carga en el constructor y ficha del sello."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("reading_publisher_texts_test", ROOT / "scripts/reading-publisher-texts.py")
rpt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rpt)
builder = rpt.catalogue

PUB = {'slug': 'sello-norte', 'nombre': 'Sello Norte', 'grupo': 'Grupo Faro',
       'fuentes': [{'titulo': 'Web del sello', 'url': 'https://www.sellonorte.es/'}]}
INTRO = ('Sello Norte es un sello editorial español del Grupo Faro fundado en Bilbao en 1978. Publica narrativa '
         'contemporánea en castellano, novela negra y ensayo divulgativo, y desde 2005 mantiene una colección de '
         'bolsillo con reediciones de su fondo y de autores vascos traducidos.')
HISTORY = ('Sello Norte nació en Bilbao en 1978 como una pequeña editorial independiente dedicada a la poesía y al ensayo local. ' * 4
           + '\n\n' + 'En 1999 pasó a formar parte del Grupo Faro, que amplió su catálogo a la novela negra y a la narrativa traducida. ' * 4)


def answer(**over):
    t = {'slug': 'sello-norte', 'identificado': True, 'intro': INTRO, 'fundacion': 1978, 'historia': HISTORY,
         'colecciones': [{'nombre': 'Norte Negro', 'descripcion': 'Novela negra española y traducida.'}, {'nombre': 'Vacía'}],
         'faq': [{'pregunta': '¿A qué grupo pertenece Sello Norte?', 'respuesta': 'Pertenece al Grupo Faro desde 1999.'},
                 {'pregunta': '¿Quién fundó Sello Norte?', 'respuesta': 'Lo fundaron en Bilbao dos libreros en 1978.'},
                 {'pregunta': '¿Dónde comprar sus libros?', 'respuesta': 'En cualquier librería del país.'}],
         'fuentes': [{'titulo': 'Web del sello', 'url': 'https://www.sellonorte.es/'}, {'titulo': 'Wikipedia', 'url': 'https://es.wikipedia.org/wiki/Sello_Norte'},
                     {'titulo': 'Insegura', 'url': 'http://ejemplo.es'}]}
    t.update(over)
    return t


class SellosDelDirectorioTest(unittest.TestCase):
    """27/12: Alfaguara, Planeta o Grijalbo no tenían historia: el carril no veía sus libros."""

    def test_los_sellos_del_directorio_tambien_esperan_texto(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'data').mkdir()
            (root / 'data/reading-publishers.json').write_text(json.dumps({'schema_version': 1, 'editoriales': [PUB]}), encoding='utf-8')
            (root / 'data/editoriales.json').write_text(json.dumps({'publishers': [
                {'slug': 'casa-sur', 'name': 'Casa Sur', 'group': 'Casa Sur · Grupo Faro', 'publish': True},
                {'slug': 'sello-norte', 'name': 'Repetido', 'publish': True}]}), encoding='utf-8')
            comun = {'estado': 'publicado', 'autores': ['Ana Prueba'], 'fecha_publicacion': '2026-01-01'}
            data = {'libros': [{**comun, 'id': 'a', 'titulo': 'Uno', 'editorial_slug': 'casa-sur'},
                               {**comun, 'id': 'b', 'titulo': 'Dos', 'editorial_slug': 'casa-sur'},
                               {**comun, 'id': 'c', 'titulo': 'Tres', 'editorial_catalogo_slug': 'sello-norte'}]}
            _, books, publishers = rpt.context(root, data)
            self.assertEqual([(p['slug'], p['grupo'], len(rpt.publisher_books(p, books))) for p in publishers],
                             [('sello-norte', 'Grupo Faro', 1), ('casa-sur', 'Grupo Faro', 2)])
            books[-1].update(autopublicado=True, isbn13='9788409000005')  # 31/12: sin libros que enlacen al sello no se pide
            self.assertEqual([p['slug'] for p in rpt.pending(data, books, publishers, {}, root / 'out')], ['casa-sur'])


class ValidateTest(unittest.TestCase):
    def test_valid_answer_is_cleaned(self):
        text, errors = rpt.validate(PUB, answer(), year=2026)
        self.assertEqual(errors, [])
        self.assertEqual(text['fundacion'], 1978)
        self.assertEqual([c['nombre'] for c in text['colecciones']], ['Norte Negro'])
        self.assertEqual(len(text['faq']), 2)  # fuera la de comprar
        self.assertEqual([f['url'] for f in text['fuentes']], ['https://www.sellonorte.es/', 'https://es.wikipedia.org/wiki/Sello_Norte'])
        self.assertIn('\n\n', text['historia'])  # los párrafos se conservan

    def test_impossible_year_is_dropped_and_intro_must_name_the_publisher(self):
        text, errors = rpt.validate(PUB, answer(fundacion=3020, intro=INTRO.replace('Sello Norte es un sello', 'Es una casa')), year=2026)
        self.assertNotIn('fundacion', text)
        self.assertIn('intro: debe nombrar el sello', errors)

    def test_unidentified_publisher_is_kept_without_content(self):
        text, errors = rpt.validate(PUB, {'slug': 'sello-norte', 'identificado': False})
        self.assertEqual((text, errors), ({'slug': 'sello-norte', 'identificado': False}, []))
        self.assertIsNone(rpt.publishable(PUB, text))

    def test_wrong_slug_is_rejected(self):
        self.assertIsNone(rpt.validate(PUB, answer(slug='otro'))[0])


WEB = {'url': 'https://www.sellonorte.es/', 'fecha': '2027-01-01', 'paginas': [
    {'url': 'https://www.sellonorte.es/manuscritos', 'titulo': 'Manuscritos', 'texto': 'Recibimos novelas inéditas en castellano por correo electrónico '
     'durante todo el año y respondemos siempre antes de seis meses a cada autor'}]}
ENVIO = {'texto': 'Acepta novelas inéditas en castellano durante todo el año y contesta en un máximo de seis meses.',
         'url': 'https://www.sellonorte.es/manuscritos'}


class WebDeLaEditorialTest(unittest.TestCase):
    """01/01, David: la ficha se escribe con lo que la editorial cuenta en su web."""
    con = {**PUB, 'web_oficial': WEB}

    def test_manuscritos_y_sede_salen_de_su_web_y_sobreviven_a_la_copia(self):
        text, errors = rpt.validate(self.con, answer(manuscritos=ENVIO, sede='Oviedo'), year=2027)
        self.assertEqual((errors, text['manuscritos'], text['sede'], text['web_leida']),
                         ([], ENVIO, 'Oviedo', {'url': WEB['url'], 'fecha': WEB['fecha']}))
        self.assertEqual(rpt.validate(PUB, text, year=2027)[0]['manuscritos'], ENVIO)  # al publicar ya no está lo leído

    def test_el_enlace_de_manuscritos_sale_siempre_cifrado(self):
        # 02/01: el «http://» del contacto de Rayo Verde puso en rojo «Check content indexes» de main.
        suelto = {**ENVIO, 'url': ENVIO['url'].replace('https:', 'http:')}
        self.assertEqual(rpt.validate(self.con, answer(manuscritos=suelto), year=2027)[0]['manuscritos'], ENVIO)
        malos = [f.name for f in sorted((ROOT / builder.PUBLISHER_TEXTS_DIR).glob('*.json'))
                 if (json.loads(f.read_text(encoding='utf-8')).get('manuscritos') or {}).get('url', 'https://').startswith('http://')]
        self.assertEqual(malos, [])

    def test_sin_web_leida_o_con_enlace_ajeno_no_hay_manuscritos(self):
        self.assertNotIn('manuscritos', rpt.validate(PUB, answer(manuscritos=ENVIO, sede='Oviedo'), year=2027)[0])
        self.assertNotIn('manuscritos', rpt.validate(self.con, answer(manuscritos={**ENVIO, 'url': 'https://otra.es/x'}), year=2027)[0])

    def test_lo_copiado_de_su_web_se_devuelve(self):
        _, errors = rpt.validate(self.con, answer(manuscritos={**ENVIO, 'texto': WEB['paginas'][0]['texto'] + '.'}), year=2027)
        self.assertTrue(any('copiado' in e for e in errors), errors)

    def test_una_revision_no_borra_la_ficha_ni_vuelve_sin_fin(self):
        text, errors = rpt.validate(self.con, {'slug': 'sello-norte', 'identificado': False}, year=2027)
        self.assertEqual((errors, text['web_leida']['url']), ([], WEB['url']))  # queda anotado que ya se leyó
        self.assertTrue(rpt.validate({**self.con, 'ficha_actual': {'intro': INTRO}}, {'slug': 'sello-norte', 'identificado': False}, year=2027)[1])

    def test_solo_toca_repasar_si_la_web_cuenta_algo(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            self.assertTrue(rpt.toca(PUB, out))
            self.assertTrue(rpt.save(PUB, rpt.validate(PUB, answer(), year=2027)[0], [], {}, out))
            self.assertFalse(rpt.toca(PUB, out))
            self.assertTrue(rpt.toca(self.con, out))


class BuilderTest(unittest.TestCase):
    def text(self):
        text, _ = rpt.validate(PUB, answer(), year=2026)
        return {**text, 'fecha_revision': '2026-12-02'}

    def test_broken_or_incomplete_files_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / builder.PUBLISHER_TEXTS_DIR
            folder.mkdir(parents=True)
            (folder / 'sello-norte.json').write_text(json.dumps(self.text(), ensure_ascii=False), encoding='utf-8')
            (folder / 'otro.json').write_text(json.dumps({**self.text(), 'slug': 'otro', 'fuentes': [{'url': 'http://x.es'}]}), encoding='utf-8')
            (folder / 'mal-nombre.json').write_text(json.dumps(self.text()), encoding='utf-8')
            (folder / 'roto.json').write_text('{', encoding='utf-8')
            self.assertEqual(list(builder.load_publisher_texts(Path(tmp))), ['sello-norte'])

    def test_source_titles_recover_their_accents(self):
        # 27/12: «Telenovela: historias para el corazon», título de una página citada, dejó main en rojo.
        text = self.text()
        text['fuentes'][0]['titulo'] = 'Sello Norte: historias para el corazon'
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / builder.PUBLISHER_TEXTS_DIR
            folder.mkdir(parents=True)
            (folder / 'sello-norte.json').write_text(json.dumps(text, ensure_ascii=False), encoding='utf-8')
            titles = [f['titulo'] for f in builder.load_publisher_texts(Path(tmp))['sello-norte']['fuentes']]
        self.assertIn('Sello Norte: historias para el corazón', titles)

    def test_el_wikidata_de_otra_entidad_no_es_fuente(self):
        # 30/12: Trabe, Atlasley y otras tres citaban el Wikidata de otra entidad como fuente e identidad.
        text = self.text()
        wikidata = [{'titulo': 'Wikidata', 'url': f'https://www.wikidata.org/wiki/{q}'} for q in ('Q12', 'Q123')]
        fuentes = text['fuentes'][:1]
        for propia, esperadas in (('', fuentes), ('Q12', fuentes + wikidata[:1])):
            with self.subTest(propia), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / builder.PUBLISHER_TEXTS_DIR
                folder.mkdir(parents=True)
                (Path(tmp) / 'data/editoriales-wikidata.json').write_text(json.dumps({'editoriales': {
                    'sello-norte': {'url': f'https://www.wikidata.org/wiki/{propia}'}} if propia else {}}), encoding='utf-8')
                (folder / 'sello-norte.json').write_text(json.dumps({**text, 'fuentes': fuentes + wikidata}), encoding='utf-8')
                self.assertEqual(builder.load_publisher_texts(Path(tmp))['sello-norte']['fuentes'], esperadas)

    def test_incomplete_nested_entries_are_ignored_not_a_crash(self):
        # «faq»: [{}] pasaba la validación y la construcción caía con KeyError al pintar la ficha (Codex, #1721).
        rotos = {'faq-vacia': {'faq': [{}]}, 'coleccion-sin-texto': {'colecciones': [{'nombre': 'X'}]},
                 'fuente-sin-titulo': {'fuentes': [{'url': 'https://x.es/'}]}, 'faq-no-lista': {'faq': 'texto'}}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / builder.PUBLISHER_TEXTS_DIR
            folder.mkdir(parents=True)
            for slug, over in rotos.items():
                (folder / f'{slug}.json').write_text(json.dumps({**self.text(), 'slug': slug, **over}), encoding='utf-8')
            self.assertEqual(builder.load_publisher_texts(Path(tmp)), {})

    def test_publisher_page_shows_history_collections_faq_and_schema(self):
        template = (ROOT / 'recomendaciones/index.html').read_text(encoding='utf-8')
        data = {'categorias': [], 'libros': [], 'libro_categorias': []}
        builder.index_categories(data)
        with mock.patch.dict(builder.PUBLISHER_TEXTS, {'sello-norte': self.text()}, clear=True), \
                mock.patch.object(builder.third_party_links, 'alive', return_value=True):
            page = builder.render_publisher(PUB, data, [], template)
        for piece in ('Historia de Sello Norte', 'Colecciones de Sello Norte', 'Norte Negro', 'Preguntas frecuentes sobre Sello Norte',
                      '¿A qué grupo pertenece Sello Norte?', 'https://es.wikipedia.org/wiki/Sello_Norte', 'revisadas el 2 de diciembre de 2026'):
            self.assertIn(piece, page)
        self.assertEqual(page.count('https://www.sellonorte.es/"'), 1)  # la fuente repetida no se duplica
        self.assertEqual(page.count('<p>Sello Norte nació'), 1)
        self.assertIn('"foundingDate": "1978"', page)
        self.assertIn('"dateModified": "2026-12-02"', page)

    def test_manuscritos_con_su_enlace_y_la_sede_de_su_web(self):
        own = {**self.text(), 'sede': 'Oviedo', 'manuscritos': ENVIO, 'web_leida': {'url': WEB['url'], 'fecha': '2027-01-01'}}
        key, titulo, cuerpo = builder.publisher_text_parts(PUB, own)['manuscritos']
        self.assertEqual((key, titulo), ('publisher-manuscripts', 'Enviar un manuscrito a Sello Norte'))
        self.assertIn(ENVIO['url'], cuerpo)
        self.assertIn('Comprobado el 1 de enero de 2027', cuerpo)
        self.assertIn('Oviedo', builder.publisher_origin({}, own))

    def test_enlace_de_manuscritos_en_http_se_publica_en_https(self):
        # 02/01 (run 53290187877): rayo-verde-editorial traía «manuscritos.url» en http:// y la página de la editorial
        # quedó con contenido mixto. Lo ya guardado se sube a https al cargar; nunca sale un http:// en el enlace.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / builder.PUBLISHER_TEXTS_DIR
            folder.mkdir(parents=True)
            http = {**ENVIO, 'url': 'http://www.sellonorte.es/manuscritos'}
            (folder / 'sello-norte.json').write_text(json.dumps({**self.text(), 'manuscritos': http}, ensure_ascii=False), encoding='utf-8')
            envio = builder.load_publisher_texts(Path(tmp))['sello-norte']['manuscritos']
        self.assertEqual(envio, ENVIO)
        cuerpo = builder.publisher_text_parts(PUB, {**self.text(), 'manuscritos': envio})['manuscritos'][2]
        self.assertNotIn('http://', cuerpo)

    def test_publisher_without_text_is_unchanged(self):
        template = (ROOT / 'recomendaciones/index.html').read_text(encoding='utf-8')
        data = {'categorias': [], 'libros': [], 'libro_categorias': []}
        builder.index_categories(data)
        with mock.patch.dict(builder.PUBLISHER_TEXTS, {}, clear=True):
            page = builder.render_publisher(PUB, data, [], template)
        self.assertNotIn('Historia de Sello Norte', page)
        self.assertNotIn('foundingDate', page)


class AmazonEvidenceTest(unittest.TestCase):
    def test_best_sellers_best_rated_and_shelves_come_from_amazon(self):
        mine = [{'id': 'a', 'titulo': 'La niebla (tapa blanda)', 'categorias_amazon': ['Novela negra']},
                {'id': 'b', 'titulo': 'El faro', 'categorias_amazon': ['Novela negra', 'Thriller']},
                {'id': 'c', 'titulo': 'La niebla'},
                {'id': 'd', 'titulo': 'Poco leído'}]
        market = {'ranks': {'a': 900, 'b': 40, 'c': 10}, 'ratings': {'a': (4.2, 300), 'b': (4.7, 80), 'd': (5.0, 3)}}
        ev = rpt.amazon_evidence(mine, market)
        self.assertEqual(ev['mas_vendidos_amazon'], ['La niebla', 'El faro'])
        self.assertEqual(ev['mejor_valorados_amazon'], ['El faro', 'La niebla'])
        self.assertEqual(ev['categorias_amazon_frecuentes'], ['Novela negra', 'Thriller'])

    def test_without_amazon_data_the_payload_keeps_its_old_shape(self):
        self.assertEqual(rpt.amazon_evidence([{'id': 'a', 'titulo': 'X'}], None), {})

    def test_market_file_is_read_by_book_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'assets').mkdir()
            (Path(tmp) / 'assets/reading-market.json').write_text(json.dumps({
                'sales_ranks': [{'libro_id': 'a', 'posicion': 7}, {'libro_id': 'b', 'posicion': None}],
                'ratings': [{'libro_id': 'a', 'puntuacion': 4.5, 'numero_valoraciones': 99}]}), encoding='utf-8')
            m = rpt.amazon_market(Path(tmp))
            self.assertEqual(m, {'ranks': {'a': 7}, 'ratings': {'a': (4.5, 99)}})
            self.assertEqual(rpt.amazon_market(Path(tmp) / 'no'), {'ranks': {}, 'ratings': {}})


class RepartoEntreIA(unittest.TestCase):
    def test_no_repite_la_ficha_que_otra_ia_entrego_despues_de_leer_los_pendientes(self):
        sellos = [{'slug': s, 'nombre': s} for s in ('entregada', 'vieja', 'libre')]
        pedidas = []

        def converse(p, *_a):
            pedidas.append(p['slug'])
            return {'slug': p['slug']}, []
        with tempfile.TemporaryDirectory() as tmp:
            out, state = Path(tmp) / 'out', Path(tmp) / 'state.json'
            out.mkdir()
            for slug, momento in (('entregada', 1100), ('vieja', 900)):  # la lista se lee en el segundo 1000
                (out / (slug + '.json')).write_text('{}', encoding='utf-8')
                os.utime(out / (slug + '.json'), (momento, momento))
            rpt._PENDING.update(at=0.0, rows=[])
            self.addCleanup(rpt._PENDING.update, at=0.0, rows=[])
            with mock.patch.object(rpt, 'context', return_value=({}, [], sellos)), \
                    mock.patch.object(rpt, 'pending', return_value=sellos), \
                    mock.patch.object(rpt, 'payload', side_effect=lambda p, *_: {**p, 'libros_en_la_web': []}), \
                    mock.patch.object(rpt, 'converse', side_effect=converse):
                pedir = lambda: rpt.una_ficha(None, 1, 1, out, state, now=lambda: 1000)  # noqa: E731
                self.assertTrue(pedir())
                self.assertTrue(pedir())
            self.assertEqual(pedidas, ['vieja', 'libre'])  # la caducada se renueva; la recién entregada no se repite
            self.assertEqual(list((out / '.reservas').iterdir()), [])


if __name__ == '__main__':
    unittest.main()
