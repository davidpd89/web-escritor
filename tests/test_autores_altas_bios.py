"""05/12: autores y biografías al día con el catálogo.

Desde el 06/11 las altas llegan por catalogo_amazon, que no crea autores, y la ingesta editorial que los creaba ya no
corre: 15.288 de 17.288 libros publicados no tenían ningún autor con ficha (García Lorca, Dickens, Quino…) y nadie
miraba biografías. Además el filtro por título y ocupación descartaba a mangakas y homónimos bien casados.
"""
import datetime as dt
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_author_wikipedia as wiki  # noqa: E402
from author_names import author_key  # noqa: E402
from reading_intake_pipeline import alta_autores, update_authors  # noqa: E402

spec = importlib.util.spec_from_file_location('enrich_autores_altas', ROOT / 'scripts/enrich-reading-authors.py')
enrich = importlib.util.module_from_spec(spec)
spec.loader.exec_module(enrich)
spec = importlib.util.spec_from_file_location('builder_autores_altas', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

HOY = '2026-12-05'


def setUpModule():
    # Sin red: el lote SPARQL no decide nada aquí; la pasada va por la búsqueda de uno en uno simulada.
    global _sin_lote
    _sin_lote = patch.object(enrich, 'candidatos_lote', return_value={})
    _sin_lote.start()


def tearDownModule():
    _sin_lote.stop()


def libro(n, autores, estado='publicado'):
    return {'id': f'b{n}', 'titulo': f'Libro {n}', 'autores': autores, 'estado': estado,
            'fuente_bibliografica_url': f'https://www.amazon.es/dp/84{n:08d}'}


def resumen(qid, extracto='Federico García Lorca fue un poeta, dramaturgo y prosista español, adscrito a la generación del 27.'):
    return {'type': 'standard', 'title': 'Federico García Lorca', 'wikibase_item': qid, 'description': 'poeta español',
            'extract': extracto, 'content_urls': {'desktop': {'page': 'https://es.wikipedia.org/wiki/Federico_Garc%C3%ADa_Lorca'}}}


class AltaAutores(unittest.TestCase):
    def catalogo(self):
        return {'libros': [libro(1, ['Federico García Lorca']), libro(2, ['Federico García Lorca', 'Quino']),
                           libro(3, ['Quino']), libro(4, ['Autor de un libro']),
                           libro(5, ['Departamento de Documentación Iberley']), libro(6, ['Departamento de Documentación Iberley']),
                           libro(7, ['Varios autores']), libro(8, ['Varios autores']),
                           libro(9, ['Federico Garcia Lorca']), libro(10, ['Federico Garcia Lorca']),
                           libro(11, ['Fantasma']), libro(12, ['Fantasma'], estado='retirado')]}

    def test_alta_de_todo_autor_publicado_y_sin_firmas_que_no_son_personas(self):
        """David, 25/12: 21.700 autores de libros publicados no tenían página; antes hacían falta dos libros."""
        autores = {'autores': []}
        catalogo = self.catalogo()
        catalogo['libros'] += [libro(20, ['Josep Panes (Compilador)']), libro(21, ['Lourdes Muñoz (@Lusatnam)']), libro(22, ['Autor 3000'])]
        stats = alta_autores(autores, catalogo, HOY)
        self.assertEqual([a['nombre'] for a in autores['autores']], ['Federico García Lorca', 'Quino', 'Autor de un libro', 'Fantasma'])
        self.assertEqual(stats, {'altas': 4, 'actualizados': 0})
        lorca = autores['autores'][0]
        self.assertEqual(lorca['slug'], 'federico-garcia-lorca')
        # 14/12: «Federico Garcia Lorca» (sin tilde) es la misma persona: sus libros suman en la única ficha.
        self.assertEqual([f['url'] for f in lorca['fuentes']], [f'https://www.amazon.es/dp/84{n:08d}' for n in (1, 2, 9, 10)])

    def test_una_firma_con_seudonimo_o_numero_tiene_ficha_con_dos_titulos(self):
        """27/12: el contrato pide ficha a todo autor con dos libros; la espera a que se limpie la firma lo incumplía."""
        autores = {'autores': []}
        dos = [libro(30, ['72 Kilos']), libro(31, ['72 Kilos']), libro(32, ['Paola Calasanz (Dulcinea)']), libro(33, ['Paola Calasanz (Dulcinea)']),
               libro(34, ['Josep Panes (Compilador)']), libro(35, ['Varios autores']), libro(36, ['Varios autores'])]
        for n, b in enumerate(dos):
            b['titulo'] = f'Título {n}'
        alta_autores(autores, {'libros': dos}, HOY)
        self.assertEqual([(a['nombre'], a['slug']) for a in autores['autores']],
                         [('72 Kilos', '72-kilos'), ('Paola Calasanz (Dulcinea)', 'paola-calasanz-dulcinea')])

    def test_nace_con_su_identificador_de_amazon(self):
        autores = {'schema_version': 1, 'autores': []}
        con_amazon = {author_key('Autor de un libro'): 'B000000009', author_key('Varios autores'): 'B000000008',
                      author_key('Quino'): 'B000000007', author_key('Fantasma'): 'B000000006'}
        catalogo = {'libros': [b for b in self.catalogo()['libros'] if b['id'] != 'b11']}  # Fantasma solo en uno retirado
        self.assertEqual(alta_autores(autores, catalogo, HOY, con_amazon=con_amazon)['altas'], 3)
        por_nombre = {a['nombre']: a for a in autores['autores']}
        self.assertEqual(sorted(por_nombre), ['Autor de un libro', 'Federico García Lorca', 'Quino'])
        self.assertEqual(por_nombre['Autor de un libro']['amazon_autor_id'], 'B000000009')
        self.assertNotIn('amazon_autor_id', por_nombre['Federico García Lorca'])
        self.assertEqual(alta_autores(autores, catalogo, '2026-12-26'), {'altas': 0, 'actualizados': 0})  # la carga no las quita
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp, 'a.json')
            ruta.write_text(json.dumps(autores, ensure_ascii=False), encoding='utf-8')
            self.assertEqual(len(builder.load_author_records(ruta)), 3)

    def test_ficha_fina_fuera_del_indice_hasta_que_haya_algo_que_contar(self):
        fina = {'slug': 'zz-un-libro', 'nombre': 'Zz Un Libro', 'tipo': 'bibliografico'}
        self.assertTrue(builder.author_is_thin(fina, 1))
        self.assertFalse(builder.author_is_thin(fina, 2))
        self.assertFalse(builder.author_is_thin({**fina, 'biografia_breve': 'Vida.'}, 1))
        with patch.dict(builder.AUTHOR_TEXTS, {'zz-un-libro': {'intro': 'x'}}):
            self.assertFalse(builder.author_is_thin(fina, 1))

    def test_las_altas_pasan_el_contrato_del_builder(self):
        autores = {'schema_version': 1, 'autores': []}
        alta_autores(autores, self.catalogo(), HOY)
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp, 'a.json')
            ruta.write_text(json.dumps(autores, ensure_ascii=False), encoding='utf-8')
            self.assertEqual(len(builder.load_author_records(ruta)), 4)

    def test_iniciales_no_son_sufijo_de_sociedad(self):
        """Codex #1853: «James S.A. Corey» casaba con S.A. y se quedaba sin ficha."""
        autores = {'autores': []}
        catalogo = {'libros': [libro(1, ['James S.A. Corey']), libro(2, ['James S.A. Corey']),
                               libro(3, ['Grupo X, S.L.']), libro(4, ['Grupo X, S.L.']),
                               libro(5, ['Planeta S. A.']), libro(6, ['Planeta S. A.'])]}
        alta_autores(autores, catalogo, HOY)
        self.assertEqual([a['nombre'] for a in autores['autores']], ['James S.A. Corey'])

    def test_es_idempotente_y_solo_actualiza_cuando_cambian_los_libros(self):
        autores = {'autores': []}
        alta_autores(autores, self.catalogo(), HOY)
        self.assertEqual(alta_autores(autores, self.catalogo(), '2026-12-06'), {'altas': 0, 'actualizados': 0})
        self.assertEqual(autores['autores'][0]['fecha_verificacion'], HOY)
        catalogo = self.catalogo()
        catalogo['libros'].append(libro(13, ['Quino']))
        self.assertEqual(alta_autores(autores, catalogo, '2026-12-06'), {'altas': 0, 'actualizados': 1})
        self.assertEqual(autores['autores'][1]['fecha_verificacion'], '2026-12-06')

    def test_fichas_manuales_y_variantes_de_tildes_no_se_tocan(self):
        manual = {'slug': 'quino', 'nombre': 'Quino', 'descripcion': 'x' * 80, 'fuentes': [], 'nacimiento': '1932',
                  'fecha_verificacion': '2026-01-01'}
        autores = {'autores': [dict(manual)]}
        alta_autores(autores, self.catalogo(), HOY)
        self.assertEqual(autores['autores'][0], manual)
        nombres = [a['nombre'] for a in autores['autores']]
        self.assertIn('Federico García Lorca', nombres)
        self.assertNotIn('Federico Garcia Lorca', nombres)

    def test_slug_ocupado_o_reservado_lleva_sufijo(self):
        autores = {'autores': [{'slug': 'quino', 'nombre': 'Joaquín Lavado', 'tipo': 'bibliografico', 'descripcion': 'x' * 80,
                                'fuentes': [], 'fecha_verificacion': HOY}]}
        catalogo = {'libros': [libro(1, ['Quino']), libro(2, ['Quino']), libro(3, ['Página']), libro(4, ['Página'])]}
        alta_autores(autores, catalogo, HOY)
        slugs = [a['slug'] for a in autores['autores']]
        self.assertTrue(slugs[1].startswith('quino-') and slugs[2].startswith('pagina-'), slugs)

    def test_update_authors_sigue_igual_con_el_indice(self):
        autores = {'autores': []}
        catalogo = self.catalogo()
        update_authors(autores, catalogo, [catalogo['libros'][3]], HOY)
        self.assertEqual([a['nombre'] for a in autores['autores']], ['Autor de un libro'])
        self.assertEqual(len(autores['autores'][0]['fuentes']), 1)

    def test_un_libro_en_borrador_no_crea_ficha_de_autor(self):
        borrador = {**libro(9, ['Solo Borrador']), 'estado': 'borrador'}
        autores = {'autores': []}
        update_authors(autores, {'libros': [borrador]}, [borrador], HOY)
        self.assertEqual(autores['autores'], [])


class BiografiaPorQid(unittest.TestCase):
    def test_identidad_por_qid_sin_filtro_de_titulo_ni_ocupacion(self):
        mangaka = resumen('Q7') | {'title': 'Rumiko Takahashi (mangaka)', 'description': 'mangaka japonesa'}
        self.assertIsNotNone(wiki.select_bio_by_qid('Q7', mangaka))
        self.assertIsNone(wiki.select_bio_by_qid('Q8', mangaka))  # otro elemento: homónimo, fuera
        self.assertIsNone(wiki.select_bio_by_qid('Q7', mangaka | {'type': 'disambiguation'}))
        self.assertIsNone(wiki.select_bio_by_qid('', mangaka))

    def test_ocupaciones_ampliadas_por_nombre(self):
        self.assertTrue(wiki.OCCUPATION.search('mangaka japonesa'))
        self.assertTrue(wiki.OCCUPATION.search('historietista argentino'))
        self.assertTrue(wiki.OCCUPATION.search('filósofo alemán'))

    def test_rellena_reintenta_al_mes_y_para_ante_un_fallo(self):
        autores = {'autores': [
            {'slug': 'lorca', 'nombre': 'Federico García Lorca', 'tipo': 'bibliografico', 'wikidata': 'Q1'},
            {'slug': 'sin-articulo', 'nombre': 'Sin Artículo', 'tipo': 'bibliografico', 'wikidata': 'Q2'},
            {'slug': 'sin-qid', 'nombre': 'Sin Qid', 'tipo': 'bibliografico'},
            {'slug': 'manual', 'nombre': 'Manual', 'wikidata': 'Q3'}]}
        informe = {}
        pedidos = []
        titulos = lambda qids: pedidos.append(list(qids)) or {'Q1': 'Federico García Lorca'}  # noqa: E731
        self.assertEqual(wiki.fill_bios_by_qid(autores, titulos, lambda t: resumen('Q1'), informe, HOY), 1)
        self.assertEqual(pedidos, [['Q1', 'Q2']])
        self.assertTrue(autores['autores'][0]['biografia_breve'].startswith('Federico'))
        self.assertEqual(informe, {'lorca': {'biografia': HOY}, 'sin-articulo': {'biografia': HOY}})
        self.assertEqual(wiki.fill_bios_by_qid(autores, titulos, lambda t: None, informe, '2026-12-20'), 0)
        self.assertEqual(len(pedidos), 1)  # sin-articulo no se vuelve a mirar antes de un mes

        class Caida:
            unavailable = False

            def __call__(self, titulo):
                self.unavailable = True

        con_q2 = lambda qids: {'Q2': 'Sin Artículo'}  # noqa: E731
        self.assertEqual(wiki.fill_bios_by_qid(autores, con_q2, Caida(), informe, '2027-01-10'), 0)
        self.assertEqual(informe['sin-articulo'], {'biografia': HOY})  # un 429 no cuenta como intento


class EnriquecimientoNocturno(unittest.TestCase):
    def test_la_pasada_da_altas_y_biografias_antes_del_bucle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            (root / 'data/reading-authors.json').write_text(json.dumps({'schema_version': 1, 'autores': [
                {'slug': 'lorca', 'nombre': 'Federico García Lorca', 'tipo': 'bibliografico', 'wikidata': 'Q1',
                 'descripcion': 'x' * 80, 'fuentes': [], 'fecha_verificacion': HOY}]}), encoding='utf-8')
            (root / 'data/reading-authors-wikidata.json').write_text(json.dumps({'lorca': {'qid': 'Q1', 'ids': [], 'descripcion': enrich.DESCRIPCION}}), encoding='utf-8')
            catalogo = {'libros': [libro(1, ['Quino']), libro(2, ['Quino'])]}
            with patch.object(enrich, 'altas', side_effect=lambda p, r, t: alta_autores(p, catalogo, t.isoformat())), \
                    patch.object(enrich, 'eswiki_titles', return_value={'Q1': 'Federico García Lorca'}), \
                    patch.object(enrich.WikipediaSummaries, '__call__', return_value=resumen('Q1')), \
                    patch.object(enrich, 'search', return_value=[]) as search:
                stats = enrich.run(root, photos=False, today=dt.date(2026, 12, 5), stop=lambda: search.called,
                                   log=lambda m: None)
            datos = json.loads((root / 'data/reading-authors.json').read_text(encoding='utf-8'))
        self.assertEqual((stats['altas'], stats['biografias']), (1, 1))
        self.assertEqual([a['nombre'] for a in datos['autores']], ['Federico García Lorca', 'Quino'])
        self.assertTrue(datos['autores'][0]['biografia_breve'])

    def test_intento_sin_articulo_se_guarda_aunque_no_haya_peticiones(self):
        """Codex #1853: sin sitelink no se pide nada a Wikipedia, pero la fecha del intento debe persistir."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            (root / 'data/reading-authors.json').write_text(json.dumps({'schema_version': 1, 'autores': [
                {'slug': 'lorca', 'nombre': 'Federico García Lorca', 'tipo': 'bibliografico', 'wikidata': 'Q1',
                 'descripcion': 'x' * 80, 'fuentes': [], 'fecha_verificacion': HOY}]}), encoding='utf-8')
            (root / 'data/reading-authors-wikidata.json').write_text(json.dumps({'lorca': {'qid': 'Q1', 'ids': [], 'descripcion': enrich.DESCRIPCION}}), encoding='utf-8')
            with patch.object(enrich, 'altas', return_value={'altas': 0, 'actualizados': 0}), \
                    patch.object(enrich, 'eswiki_titles', return_value={}), \
                    patch.object(enrich, 'search', return_value=[]) as search:
                enrich.run(root, photos=False, today=dt.date(2026, 12, 5), stop=lambda: search.called, log=lambda m: None)
            informe = json.loads((root / 'data/reading-authors-wikidata.json').read_text(encoding='utf-8'))
        self.assertEqual(informe['lorca'].get('biografia'), HOY)


if __name__ == '__main__':
    unittest.main()
