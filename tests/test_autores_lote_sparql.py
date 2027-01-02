"""Autores pendientes por lotes (26/12): una consulta SPARQL con VALUES decide la identidad de LOTE autores.

Run 51832251393: «Autores pendientes» miró 104 de 24.586 autores en 34 min. Medido en local con el método de uno en
uno: 2,6 peticiones por autor y un 429 (Retry-After ~56 s) cada ~11 peticiones, 12,8 s por autor. Con el lote, choose()
sigue eligiendo con las mismas reglas; la búsqueda de uno en uno queda para lo que el lote no decide. Sin red.
"""
import datetime as dt
import email.message
import importlib.util
import io
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('enrich_lote_sparql', ROOT / 'scripts/enrich-reading-authors.py')
enrich = importlib.util.module_from_spec(spec)
spec.loader.exec_module(enrich)

HOY = dt.date(2026, 12, 26)


def human(qid, name, writer=True, sitelinks=None):
    claims = {'P31': [{'mainsnak': {'snaktype': 'value', 'datavalue': {'value': {'id': 'Q5'}}}}]}
    if writer:
        claims['P106'] = [{'mainsnak': {'snaktype': 'value', 'datavalue': {'value': {'id': 'Q36180'}}}}]
    return {'id': qid, 'labels': {'es': {'value': name}}, 'aliases': {}, 'claims': claims, 'sitelinks': sitelinks or {}}


def filas(*pares):
    return {'results': {'bindings': [{'n': {'type': 'literal', 'value': n}, 'item': {'value': f'http://www.wikidata.org/entity/{q}'}}
                                     for n, q in pares]}}


class Variantes(unittest.TestCase):
    def test_formas_que_la_etiqueta_exacta_lleva_distintas(self):
        self.assertEqual(enrich.variantes('Fernando Trías de Bes'), ['Fernando Trías de Bes', 'Fernando Trias de Bes'])
        self.assertIn('J. R. R. Tolkien', enrich.variantes('J.R.R. Tolkien'))
        self.assertIn('J.R.R. Tolkien', enrich.variantes('J. R. R. Tolkien'))
        self.assertIn('Daphne du Maurier', enrich.variantes('Daphne Du Maurier'))
        self.assertIn('Peyo', enrich.variantes('PEYO'))
        self.assertEqual(enrich.variantes('  Eva   Nueva '), ['Eva Nueva'])
        self.assertEqual(enrich.variantes(''), [])


class Consulta(unittest.TestCase):
    def test_una_consulta_post_con_values_en_cuatro_idiomas_y_humanos(self):
        pedidas = []

        def fetch(url, timeout, read, *, data=None, headers=None):
            pedidas.append((url, urllib.parse.parse_qs(data.decode())['query'][0], headers))
            return filas(('Fernando Trias de Bes', 'Q8961397'), ('Eva Nueva', 'Q7'), ('Eva Nueva', 'P31'))

        with patch.object(enrich, 'fetch', side_effect=fetch):
            out = enrich.candidatos_lote(['Fernando Trías de Bes', 'Eva Nueva', 'Nadie "Raro"'])
        self.assertEqual(out, {'Fernando Trías de Bes': ['Q8961397'], 'Eva Nueva': ['Q7'], 'Nadie "Raro"': []})
        self.assertEqual(len(pedidas), 1)
        url, query, headers = pedidas[0]
        self.assertEqual(url, enrich.SPARQL)
        for lang in ('es', 'en', 'ca', 'mul'):
            self.assertIn(f'"Eva Nueva"@{lang}', query)
        self.assertIn('"Nadie \\"Raro\\""@es', query)  # comillas escapadas: un nombre no rompe la consulta
        self.assertIn('rdfs:label|skos:altLabel', query)
        self.assertIn('wdt:P31 wd:Q5', query)
        self.assertEqual(headers['Accept'], 'application/sparql-results+json')

    def test_respuesta_sin_resultados_es_error_y_no_un_no(self):
        with patch.object(enrich, 'fetch', return_value={'error': 'x'}), self.assertRaises(ValueError):
            enrich.candidatos_lote(['Eva Nueva'])


class Contador(unittest.TestCase):
    def test_cuenta_peticiones_y_espera_por_429(self):
        cabeceras = email.message.Message()
        cabeceras['Retry-After'] = '7'
        respuestas = [urllib.error.HTTPError('u', 429, 'Too Many Requests', cabeceras, io.BytesIO()), io.BytesIO(b'{}')]

        def abrir(req, timeout):
            r = respuestas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        antes = dict(enrich.CONTADOR)
        with patch.object(enrich.urllib.request, 'urlopen', side_effect=abrir), patch.object(enrich.time, 'sleep') as dormir:
            enrich.get_json('https://www.wikidata.org/w/api.php', {})
        dormir.assert_called_once_with(7)
        self.assertEqual({k: enrich.CONTADOR[k] - antes[k] for k in antes}, {'peticiones': 2, 'esperas_429': 1, 'espera_429_s': 7})


class Pasada(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'data').mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def preparar(self, autores, informe=None, libros=None):
        (self.root / 'data/reading-authors.json').write_text(json.dumps({'autores': autores}), encoding='utf-8')
        (self.root / 'data/reading-authors-wikidata.json').write_text(json.dumps(informe or {}), encoding='utf-8')
        if libros is not None:
            (self.root / 'data/reading-catalogue.json').write_text(json.dumps({'libros': libros}), encoding='utf-8')

    def leer(self, nombre):
        return json.loads((self.root / f'data/{nombre}').read_text(encoding='utf-8'))

    def test_el_lote_decide_y_solo_lo_no_encontrado_va_de_uno_en_uno(self):
        self.preparar([{'slug': 'eva', 'nombre': 'Eva Nueva'}, {'slug': 'ana', 'nombre': 'Ana Doble'},
                       {'slug': 'sin', 'nombre': 'Nadie Conocido'}, {'slug': 'pep', 'nombre': 'Pep Actor'}])
        lote = {'Eva Nueva': ['Q7'], 'Ana Doble': ['Q1', 'Q2'], 'Nadie Conocido': [], 'Pep Actor': ['Q9']}
        ents = {'Q7': human('Q7', 'Eva Nueva'), 'Q1': human('Q1', 'Ana Doble'), 'Q2': human('Q2', 'Ana Doble'),
                'Q9': human('Q9', 'Pep Actor', writer=False)}
        pedidos, buscados = [], []

        def entities(ids):
            pedidos.append(list(ids))
            return {q: ents[q] for q in ids if q in ents}

        with patch.object(enrich, 'candidatos_lote', return_value=lote) as consulta, \
                patch.object(enrich, 'entities', side_effect=entities), \
                patch.object(enrich, 'search', side_effect=lambda n: buscados.append(n) or []):
            stats = enrich.run(self.root, photos=False, today=HOY, log=lambda m: None)
        consulta.assert_called_once()
        self.assertEqual(pedidos[0], ['Q1', 'Q2', 'Q7', 'Q9'])  # una sola petición de entidades para todo el lote
        informe = self.leer('reading-authors-wikidata.json')
        self.assertEqual((informe['eva']['qid'], informe['eva']['motivo']), ('Q7', 'escritor'))
        self.assertEqual((informe['ana']['qid'], informe['ana']['motivo']), (None, 'ambiguo (2)'))  # homónimos: sin casar
        self.assertNotIn('busqueda', informe['ana'])
        # Sin ningún humano con ese nombre exacto, el lote no decide y se busca de uno en uno, una vez. Un homónimo sin
        # oficio de escritura a la vista sí es una decisión del lote.
        self.assertEqual(buscados, ['Nadie Conocido'])
        self.assertNotIn('busqueda', informe['sin'])
        self.assertEqual(informe['pep']['motivo'], 'sin oficio de escritura (1)')
        self.assertNotIn('busqueda', informe['pep'])
        self.assertEqual((stats['lotes'], stats['por_lote'], stats['uno_a_uno'], stats['mirados'], stats['casados']), (1, 4, 1, 4, 1))
        self.assertEqual(stats['sin casar'], 3)
        eva = next(a for a in self.leer('reading-authors.json')['autores'] if a['slug'] == 'eva')
        self.assertEqual(eva['wikidata'], 'Q7')

    def test_sin_plazo_para_el_uno_a_uno_queda_apuntado_y_no_vuelve_al_lote(self):
        self.preparar([{'slug': 'sin', 'nombre': 'Nadie Conocido'}])
        llamadas = []
        with patch.object(enrich, 'candidatos_lote', side_effect=lambda n: llamadas.append(n) or {'Nadie Conocido': []}), \
                patch.object(enrich, 'entities', return_value={}), patch.object(enrich, 'search') as search:
            enrich.run(self.root, photos=False, today=HOY, log=lambda m: None, stop=lambda: bool(llamadas))
        search.assert_not_called()
        entrada = self.leer('reading-authors-wikidata.json')['sin']
        self.assertEqual(entrada, {'qid': None, 'motivo': 'sin candidato', 'fecha': HOY.isoformat(), 'busqueda': 'lote'})
        self.assertTrue(enrich.unfinished({}, entrada, False, HOY))
        # La pasada siguiente no repite el lote: hace la búsqueda de uno en uno y el «no» queda guardado 60 días.
        with patch.object(enrich, 'candidatos_lote') as consulta, patch.object(enrich, 'entities', return_value={}), \
                patch.object(enrich, 'search', return_value=[]) as search:
            enrich.run(self.root, photos=False, today=HOY, log=lambda m: None)
        consulta.assert_not_called()
        search.assert_called_once_with('Nadie Conocido')
        entrada = self.leer('reading-authors-wikidata.json')['sin']
        self.assertNotIn('busqueda', entrada)
        self.assertFalse(enrich.unfinished({}, entrada, False, HOY))

    def test_rebusqueda_ya_buscada_de_uno_en_uno_no_se_repite(self):
        viejo = (HOY - dt.timedelta(days=enrich.RECHECK_DAYS + 1)).isoformat()
        self.preparar([{'slug': 'sin', 'nombre': 'Nadie Conocido'}], {'sin': {'qid': None, 'motivo': 'sin candidato', 'fecha': viejo}})
        with patch.object(enrich, 'candidatos_lote', return_value={'Nadie Conocido': []}), \
                patch.object(enrich, 'entities', return_value={}), patch.object(enrich, 'search') as search:
            enrich.run(self.root, photos=False, today=HOY, log=lambda m: None)
        search.assert_not_called()
        self.assertEqual(self.leer('reading-authors-wikidata.json')['sin'],
                         {'qid': None, 'motivo': 'sin candidato', 'fecha': HOY.isoformat()})

    def test_lote_caido_va_de_uno_en_uno(self):
        self.preparar([{'slug': 'eva', 'nombre': 'Eva Nueva'}])
        with patch.object(enrich, 'candidatos_lote', side_effect=OSError('503')), \
                patch.object(enrich, 'entities', return_value={'Q7': human('Q7', 'Eva Nueva')}), \
                patch.object(enrich, 'search', return_value=['Q7']) as search:
            stats = enrich.run(self.root, photos=False, today=HOY, log=lambda m: None)
        search.assert_called_once_with('Eva Nueva')
        self.assertEqual((stats['lotes'], stats['uno_a_uno'], stats['casados']), (0, 1, 1))

    def test_qid_verificado_se_revalida_en_el_lote_aunque_no_salga_y_descartado_no_vuelve(self):
        informe = {'eva': {'qid': 'Q7', 'motivo': 'escritor', 'ids': []},
                   'ana': {'qid': None, 'motivo': 'homónimo', 'fecha': '2026-01-01', 'descartados': ['Q1']}}
        self.preparar([{'slug': 'eva', 'nombre': 'Eva Nueva'}, {'slug': 'ana', 'nombre': 'Ana Otra'}], informe)
        pedidos = []

        def entities(ids):
            pedidos.append(list(ids))
            return {'Q7': human('Q7', 'Eva Nueva'), 'Q1': human('Q1', 'Ana Otra')}

        with patch.object(enrich, 'candidatos_lote', return_value={'Eva Nueva': [], 'Ana Otra': ['Q1']}), \
                patch.object(enrich, 'entities', side_effect=entities), patch.object(enrich, 'search', return_value=[]):
            enrich.run(self.root, photos=False, today=HOY, log=lambda m: None)
        self.assertEqual(pedidos[0], ['Q7'])  # el conocido se pide; el descartado, no
        informe = self.leer('reading-authors-wikidata.json')
        self.assertEqual(informe['eva']['qid'], 'Q7')
        self.assertIsNone(informe['ana']['qid'])
        self.assertEqual(informe['ana']['descartados'], ['Q1'])

    def test_casado_por_el_lote_pide_su_foto_en_la_fase_dos(self):
        self.preparar([{'slug': 'eva', 'nombre': 'Eva Nueva'}])
        with patch.object(enrich, 'candidatos_lote', return_value={'Eva Nueva': ['Q7']}), \
                patch.object(enrich, 'entities', return_value={'Q7': human('Q7', 'Eva Nueva', sitelinks={'eswiki': {'title': 'Eva'}})}), \
                patch.object(enrich, 'same_person', return_value=True) as misma, \
                patch.object(enrich, 'photo', return_value={'url': 'u'}), patch.object(enrich, 'search') as search:
            stats = enrich.run(self.root, photos=True, today=HOY, log=lambda m: None)
        search.assert_not_called()
        entidad = misma.call_args[0][0]
        self.assertEqual(set(entidad), {'id', 'labels', 'sitelinks', 'claims'})  # la fase de fotos no guarda entidades enteras
        self.assertEqual(stats['fotos'], 1)
        self.assertEqual(self.leer('reading-authors-wikidata.json')['eva']['fotos'], enrich.PHOTO_SEARCH)

    def test_fase_dos_fotos_antes_que_el_uno_a_uno(self):
        self.preparar([{'slug': 'sin', 'nombre': 'Nadie Conocido'}, {'slug': 'eva', 'nombre': 'Eva Nueva'}])
        orden = []
        with patch.object(enrich, 'candidatos_lote', return_value={'Nadie Conocido': [], 'Eva Nueva': ['Q7']}),                 patch.object(enrich, 'entities', return_value={'Q7': human('Q7', 'Eva Nueva')}),                 patch.object(enrich, 'same_person', side_effect=lambda e, t: orden.append('foto') or False),                 patch.object(enrich, 'search', side_effect=lambda n: orden.append('busqueda') or []):
            enrich.run(self.root, photos=True, today=HOY, log=lambda m: None)
        self.assertEqual(orden, ['foto', 'busqueda'])  # aunque «Nadie Conocido» vaya antes en la lista

    def test_primero_novedades_proximas_y_autores_con_mas_libros(self):
        autores = [{'slug': s, 'nombre': n} for s, n in (('uno', 'Uno Libro'), ('tres', 'Tres Libros'), ('prox', 'Pronto Sale'),
                                                         ('nada', 'Sin Libros'))]
        libros = ([{'autores': ['Uno Libro'], 'titulo': 'a', 'estado': 'publicado', 'fecha_publicacion': '2020-01-01'}]
                  + [{'autores': ['Tres Libros'], 'titulo': f't{i}', 'estado': 'publicado', 'fecha_publicacion': '2021-01-01'} for i in range(3)]
                  + [{'autores': ['Pronto Sale'], 'titulo': 'p', 'estado': 'publicado', 'fecha_publicacion': '2027-02-01'}])
        self.preparar(autores, libros=libros)
        orden = []
        with patch.object(enrich, 'candidatos_lote', side_effect=lambda n: orden.extend(n) or {x: [] for x in n}), \
                patch.object(enrich, 'entities', return_value={}), patch.object(enrich, 'search', return_value=[]):
            enrich.run(self.root, photos=False, today=HOY, log=lambda m: None, new_authors=False)
        self.assertEqual(orden, ['Pronto Sale', 'Tres Libros', 'Uno Libro', 'Sin Libros'])

    def test_lotes_de_lote_nombres(self):
        self.preparar([{'slug': f'a{i}', 'nombre': f'Autor {i}'} for i in range(5)])
        tamanos = []
        with patch.object(enrich, 'LOTE', 2), \
                patch.object(enrich, 'candidatos_lote', side_effect=lambda n: tamanos.append(len(n)) or {x: [] for x in n}), \
                patch.object(enrich, 'entities', return_value={}), patch.object(enrich, 'search', return_value=[]):
            stats = enrich.run(self.root, photos=False, today=HOY, log=lambda m: None)
        self.assertEqual(tamanos, [2, 2, 1])
        self.assertEqual(stats['lotes'], 3)

    def test_una_sola_palabra_necesita_una_obra_que_la_confirme(self):
        """02/01: «Disney» casaba con un director indio, «Perilla» con una poeta romana y «Turner» con Tina Turner."""
        conocida = {f'w{i}wiki': {'title': 'Quino'} for i in range(10)}
        found = {'Q1': human('Q1', 'Disney'), 'Q2': human('Q2', 'Uketsu'), 'Q3': human('Q3', 'Quino', sitelinks=conocida)}
        self.preparar([{'slug': s, 'nombre': s.title()} for s in ('disney', 'uketsu', 'quino')])
        with patch.object(enrich, 'candidatos_lote', return_value={'Disney': ['Q1'], 'Uketsu': ['Q2'], 'Quino': ['Q3']}), \
                patch.object(enrich, 'entities', side_effect=lambda ids: {q: found[q] for q in ids}), \
                patch.object(enrich, 'search', side_effect=lambda n: {'Disney': ['Q1'], 'Uketsu': ['Q2']}[n]), \
                patch.object(enrich, 'same_person', side_effect=lambda e, t: e['id'] == 'Q2'):
            enrich.run(self.root, photos=False, today=HOY, log=lambda m: None)
        informe = self.leer('reading-authors-wikidata.json')
        self.assertEqual({s: informe[s]['qid'] for s in informe}, {'disney': None, 'uketsu': 'Q2', 'quino': 'Q3'})
        self.assertNotIn('busqueda', informe['disney'])  # ya se buscó: no se repite cada noche

    def test_una_sola_palabra_ya_verificada_se_conserva(self):
        self.preparar([{'slug': 'liniers', 'nombre': 'Liniers', 'wikidata': 'Q5'}],
                      {'liniers': {'qid': 'Q5', 'motivo': 'escritor', 'fecha': '2026-11-01'}})
        with patch.object(enrich, 'candidatos_lote', return_value={'Liniers': ['Q5']}), \
                patch.object(enrich, 'entities', return_value={'Q5': human('Q5', 'Liniers')}), \
                patch.object(enrich, 'same_person', return_value=False):
            enrich.run(self.root, photos=False, today=HOY, log=lambda m: None)
        self.assertEqual(self.leer('reading-authors-wikidata.json')['liniers']['qid'], 'Q5')


class TiempoGarantizado(unittest.TestCase):
    """27/12: con una carga esperando, el job cedía antes del primer lote y miró 0 de 23.136 autores."""

    def pasada(self, autores, cands, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            fichas = [{'slug': f'a{i}', 'nombre': f'Autor {i}', 'descripcion': 'x', 'fuentes': []} for i in range(autores)]
            (root / 'data/reading-authors.json').write_text(json.dumps({'autores': fichas}), encoding='utf-8')
            with patch.object(enrich, 'LOTE', 2), patch.object(enrich, 'candidatos_lote', side_effect=cands) as lote, \
                    patch.object(enrich, 'search', side_effect=AssertionError('no toca de uno en uno')), \
                    patch.object(enrich, 'catalogo_por_autor', return_value={}), \
                    patch.object(enrich, 'fill_bios_by_qid', return_value=0), patch.object(enrich, 'fill_places_by_qid', return_value=0):
                stats = enrich.run(root, photos=False, today=HOY, log=lambda m: None, new_authors=False, stop=lambda: True, **kw)
            return stats, lote.call_count

    def test_los_lotes_siguen_aunque_el_resto_ceda_el_turno(self):
        vacio = lambda nombres: {n: [] for n in nombres}  # noqa: E731
        self.assertEqual(self.pasada(6, vacio)[1], 0)
        stats, lotes = self.pasada(6, vacio, stop_lotes=lambda: False)
        self.assertEqual((lotes, stats['mirados']), (3, 6))

    def test_tres_lotes_seguidos_sin_respuesta_paran_la_fase(self):
        stats, lotes = self.pasada(20, OSError('caída'), stop_lotes=lambda: False)
        self.assertEqual((lotes, stats['mirados']), (enrich.LOTES_FALLIDOS, 0))


if __name__ == '__main__':
    unittest.main()
