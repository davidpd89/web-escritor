"""Fichas de autor completadas cada noche (03/12): qué autores se miran, el plazo y la foto de respaldo.

Antes el enriquecimiento era un script a mano: 166 autores nunca se miraron y 129 casados con Wikidata seguían sin
foto porque su ítem no tiene P18, aunque su artículo de Wikipedia sí tenga una imagen libre.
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
spec = importlib.util.spec_from_file_location('enrich_authors_carga', ROOT / 'scripts/enrich-reading-authors.py')
enrich = importlib.util.module_from_spec(spec)
spec.loader.exec_module(enrich)

HOY = dt.date(2026, 12, 3)


def setUpModule():
    # Sin red: el lote SPARQL no decide nada en estas pruebas (nombre ausente = «el lote no lo decide») y la pasada
    # sigue por la búsqueda de uno en uno que cada prueba simula. El lote tiene las suyas en test_autores_lote_sparql.py.
    global _sin_lote
    _sin_lote = patch.object(enrich, 'candidatos_lote', return_value={})
    _sin_lote.start()


def tearDownModule():
    _sin_lote.stop()


def human(qid, name, p18=None, sitelinks=None):
    claims = {'P31': [{'mainsnak': {'snaktype': 'value', 'datavalue': {'value': {'id': 'Q5'}}}}],
              'P106': [{'mainsnak': {'snaktype': 'value', 'datavalue': {'value': {'id': 'Q36180'}}}}]}
    if p18:
        claims['P18'] = [{'mainsnak': {'snaktype': 'value', 'datavalue': {'value': p18}}}]
    return {'id': qid, 'labels': {'es': {'value': name}}, 'aliases': {}, 'claims': claims, 'sitelinks': sitelinks or {}}


class Pendientes(unittest.TestCase):
    def test_new_authors_photo_retries_and_old_misses_are_looked_at(self):
        viejo = (HOY - dt.timedelta(days=enrich.RECHECK_DAYS + 1)).isoformat()
        D = enrich.DESCRIPCION
        casos = {
            'nuevo': ({}, None, True),
            'casado-sin-ids': ({}, {'qid': 'Q1'}, True),
            'casado-sin-foto-busqueda-vieja': ({}, {'qid': 'Q1', 'ids': [], 'fotos': True}, True),
            'casado-sin-foto-busqueda-actual': ({}, {'qid': 'Q1', 'ids': [], 'fotos': enrich.PHOTO_SEARCH, 'descripcion': D}, False),
            'casado-con-foto': ({'foto': {'url': 'x'}}, {'qid': 'Q1', 'ids': [], 'descripcion': D}, False),
            'casado-sin-buscar-descripcion': ({'foto': {'url': 'x'}}, {'qid': 'Q1', 'ids': []}, True),
            'sin-casar-sin-fecha': ({}, {'qid': None, 'motivo': 'sin candidato'}, True),
            'sin-casar-viejo': ({}, {'qid': None, 'fecha': viejo}, True),
            'sin-casar-reciente': ({}, {'qid': None, 'fecha': HOY.isoformat()}, False),
        }
        for nombre, (autor, entrada, esperado) in casos.items():
            with self.subTest(nombre):
                self.assertEqual(enrich.unfinished(autor, entrada, True, HOY), esperado)
        # Sin almacén de fotos no se reintenta la foto.
        self.assertFalse(enrich.unfinished({}, {'qid': 'Q1', 'ids': [], 'descripcion': D}, False, HOY))


class EtiquetaMul(unittest.TestCase):
    def test_autor_con_solo_etiqueta_mul_casa(self):
        """06/12: Q44272 (Michel Foucault) solo tenía la etiqueta «mul» y salía «sin candidato»."""
        self.assertIn('mul', enrich.LANGUAGES.split('|'))
        ent = human('Q44272', 'x')
        ent['labels'] = {'mul': {'value': 'Michel Foucault'}}
        self.assertEqual(enrich.choose('Michel Foucault', {'Q44272': ent}), ('Q44272', 'escritor'))


class Homonimos(unittest.TestCase):
    """24/12: 40 fichas de autor contaban la vida (y enseñaban la foto) de otra persona con el mismo nombre."""

    def test_senales(self):
        def ficha(nombre='Eva Nueva', **extra):
            return {'nombre': nombre, 'wikidata': 'Q7', **extra}
        casos = [
            (True, ficha(nacimiento='1936-03-07'), 'Eva Nueva es una escritora nacida en Madrid en 1969.'),
            (True, ficha(nacimiento='1729'), 'Eva Nueva (Málaga, 1956) es una escritora.'),
            (True, ficha(nacimiento='1852'), 'Eva Nueva (1928-2011) fue una novelista.'),
            (True, ficha(wikidata_descripcion='actriz chilena'), 'Escribe. No debe confundirse con Eva Nueva Hernández, la actriz chilena.'),
            (True, ficha('Kishimoto', nacimiento='1974'), 'No debe confundirse con Masashi Kishimoto, creador de Naruto, de 1974.'),
            # La misma persona: fecha un poco distinta, año de un libro, o el aviso habla de otro que no es el enlazado.
            (False, ficha(nacimiento='1968'), 'Lucía Eva Nueva (1965-2021) fue escritora.'),
            (False, ficha(nacimiento='1982'), 'Eva Nueva publicó La volátil (2003). Nacida en Chacabuco, vive en Barcelona desde 2003.'),
            (False, ficha('Ryū Murakami', biografia_breve='Escritor japonés'), 'No debe confundirse con Haruki Murakami, otro novelista japonés.'),
            (False, ficha(), 'No debe confundirse con la cantante homónima.'),
            (False, {'nombre': 'Eva Nueva', 'nacimiento': '1900'}, 'Nacida en Lugo en 1980.'),
            # 26/12 (Ana María Romero Yebra): la primera «nacida…» lleva otro año; la biografía da el bueno después.
            (False, ficha(nacimiento='1945'), 'Eva Nueva es una poeta nacida en Madrid y vinculada a Almería desde 1981. '
                                              'Eva Nueva nació en Madrid el 23 de octubre de 1945.'),
            # 28/12 (Albert Einstein): el año es el de la nacionalidad.
            (False, ficha(nacimiento='1879-03-14'),
             'Eva Nueva fue una física nacida en Alemania y nacionalizada estadounidense en 1940.'),
            # 02/01 (Mikel Alonso): pocos años de diferencia, pero tampoco es el mismo lugar.
            (True, ficha(nacimiento='1980', lugar_nacimiento='Tolosa'), 'Eva Nueva (Bilbao, 1973) es investigadora.'),
            (False, ficha(nacimiento='1980', lugar_nacimiento='Bilbao'), 'Eva Nueva (Bilbao, 1973) es investigadora.'),
            (False, ficha(nacimiento='1980'), 'Eva Nueva (Bilbao, 1973) es investigadora.'),
            # Francesco Patrizi: un año y el nombre antiguo del pueblo. Ximena Santaolalla: «década de», no un año.
            (False, ficha(nacimiento='1528', lugar_nacimiento='Cres'), 'Eva Nueva, nacida en Cherso en 1529, fue filósofa.'),
            (False, ficha(nacimiento='1984', lugar_nacimiento='Pachuca'), 'Eva Nueva, nacida en Hidalgo en la década de 1980.'),
        ]
        for esperado, autor, texto in casos:
            with self.subTest(texto):
                self.assertEqual(enrich.es_homonimo(autor, texto), esperado)

    def test_la_biografia_de_amazon_presenta_a_otra_persona(self):
        """28/12: el nutricionista Carlos Ríos contaba la vida de un novelista argentino; 19 fichas así, sin texto propio."""
        casos = [
            (True, 'Carlos González', '1985', 'Carlos González (Zaragoza, 1960) es licenciado en Medicina.'),
            (True, 'María Jiménez', '1980', 'María Jiménez (1950-2023) fue una cantante.'),
            (True, 'Eva Nueva', '1936', 'Eva Nueva was born in Madrid, 1986.'),
            (True, 'Arancha Rodríguez Fernández', '1950', 'Arancha Rodríguez nació en Popayán en 1978.'),
            (True, 'Diana García', '1950', 'Diana García Palacios (Madrid, 1981) es psicóloga.'),
            (True, 'Origen', '0185', 'Origen es el sello de divulgación de la casa.'),
            # La misma persona, o un texto que no habla de ella.
            (False, 'Carlos González', '1960', 'Carlos González (Zaragoza, 1960) es licenciado en Medicina.'),
            (False, 'Eva Nueva', '1936', 'Pedro Ruiz (Madrid, 1981) ha traducido a Eva Nueva.'),
            (False, 'Eva Nueva', '1936', 'Eva Nueva ganó en 1981 el premio Nadal.'),
            (False, 'Eva Nueva', '1936', 'Eva Nueva (Madrid, 1981), así consta por error: nació en 1936.'),
            (False, 'Eva Nueva', '', 'Eva Nueva (Madrid, 1981) es escritora.'),
        ]
        for esperado, nombre, enlazado, texto in casos:
            with self.subTest(texto):
                autor = {'nombre': nombre, 'wikidata': 'Q7', 'nacimiento': enlazado, 'amazon_biografia': texto}
                self.assertEqual(enrich.contradice_amazon(autor), esperado)
        with tempfile.TemporaryDirectory() as tmp:  # sin fichero de texto propio también se suelta
            autor = {'slug': 'eva', 'nombre': 'Eva Nueva', 'tipo': 'bibliografico', 'wikidata': 'Q7', 'nacimiento': '1936',
                     'amazon_biografia': 'Eva Nueva (Madrid, 1981) es escritora.'}
            report = {}
            self.assertEqual(enrich.soltar_homonimos({'autores': [autor]}, report, Path(tmp), HOY), 1)
        self.assertNotIn('wikidata', autor)
        self.assertEqual(report['eva']['descartados'], ['Q7'])

    def test_el_texto_propio_decide_cual_es_el_homonimo(self):
        """28/12: Juan Arnau (filósofo, 1968) perdía su Q-id porque Amazon presenta al de los clubes, de 1956."""
        amazon = 'Eva Nueva (Fraga, 1956) dirige una sala.'
        base = {'slug': 'eva', 'nombre': 'Eva Nueva', 'tipo': 'bibliografico', 'wikidata': 'Q7', 'amazon_biografia': amazon}
        casos = [('1968', None, 'Eva Nueva (Valencia, 1968) es filósofa.', 0),
                 ('1968', None, 'Eva Nueva es una autora de ensayo.', 1),
                 ('1617', '1682', 'Eva Nueva (1617-1682) fue una religiosa.', 1)]
        for nace, muere, intro, sueltos in casos:
            with self.subTest(intro), tempfile.TemporaryDirectory() as tmp:
                carpeta = Path(tmp) / 'data/reading-author-texts'
                carpeta.mkdir(parents=True)
                (carpeta / 'eva.json').write_text(json.dumps({'intro': intro}), encoding='utf-8')
                autor = {**base, 'nacimiento': nace, 'fallecimiento': muere}
                self.assertEqual(enrich.soltar_homonimos({'autores': [autor]}, {}, Path(tmp), HOY), sueltos)

    def test_un_qid_descartado_que_vuelve_se_suelta(self):
        """26/12: la carga #3054 (rama anterior a #2983) devolvió Q583076 a juan-martinez, ya descartado como homónimo."""
        with tempfile.TemporaryDirectory() as tmp:
            autores = [{'slug': 'juan', 'nombre': 'Juan', 'tipo': 'bibliografico', 'wikidata': 'Q583076',
                        'wikidata_descripcion': 'autor español', 'nacimiento': '1862-03-07'},
                       {'slug': 'otro', 'nombre': 'Otro', 'wikidata': 'Q9', 'wikidata_descripcion': 'x'},
                       {'slug': 'sano', 'nombre': 'Sano', 'wikidata': 'Q5'}]
            report = {'juan': {'qid': None, 'motivo': 'homónimo', 'descartados': ['Q583076']},
                      'otro': {'qid': 'Q10', 'motivo': 'escritor', 'descartados': ['Q9']},
                      'sano': {'qid': 'Q5', 'motivo': 'escritor', 'descartados': ['Q4']}}
            payload = {'autores': autores}
            self.assertEqual(enrich.soltar_homonimos(payload, report, Path(tmp), HOY), 2)
        juan, otro, sano = autores
        self.assertNotIn('wikidata', juan)
        self.assertNotIn('wikidata_descripcion', juan)
        self.assertNotIn('nacimiento', juan)
        self.assertEqual(report['juan']['descartados'], ['Q583076'])
        self.assertIsNone(report['juan']['qid'])
        self.assertNotIn('wikidata', otro)
        self.assertEqual(report['otro']['qid'], 'Q10')  # el verificado no se pierde
        self.assertEqual(sano['wikidata'], 'Q5')

    def test_los_restos_de_un_qid_soltado_se_van(self):
        """02/01: Antonio Soler, Paul Harding y 36 más conservaban país y lugar del homónimo ya descartado."""
        with tempfile.TemporaryDirectory() as tmp:
            resto = {'slug': 'paul', 'nombre': 'Paul', 'pais': 'Canadá', 'pais_wikidata': 'Q16', 'lugar_nacimiento': 'Toronto'}
            sano = {'slug': 'eva', 'nombre': 'Eva', 'wikidata': 'Q5', 'pais': 'España', 'pais_wikidata': 'Q29'}
            report = {'paul': {'qid': None, 'motivo': 'homónimo', 'descartados': ['Q7']},
                      'eva': {'qid': 'Q5', 'motivo': 'escritor', 'descartados': ['Q4']}}
            self.assertEqual(enrich.soltar_homonimos({'autores': [resto, sano]}, report, Path(tmp), HOY), 1)
        self.assertEqual(resto, {'slug': 'paul', 'nombre': 'Paul'})
        self.assertEqual(report['paul']['descartados'], ['Q7'])
        self.assertEqual(sano['pais'], 'España')

    def test_ninguna_ficha_publicada_lleva_datos_de_un_homonimo_descartado(self):
        raiz = Path(__file__).resolve().parents[1]
        report = json.loads((raiz / 'data/reading-authors-wikidata.json').read_text(encoding='utf-8'))
        autores = json.loads((raiz / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']
        mal = {a['slug']: r for a in autores if (r := enrich.restos_de_identidad(a, report.get(a['slug']) or {}))}
        self.assertEqual(mal, {}, 'python scripts/enrich-reading-authors.py los quita (soltar_homonimos)')

    def test_el_nombre_principal_gana_al_alias_entre_escritores(self):
        """25/12: Emily Brontë (14 libros) salía «ambiguo (2)» porque Charlotte la llevaba de alias."""
        emily, charlotte = human('Q80137', 'Emily Brontë'), human('Q127332', 'Charlotte Brontë')
        charlotte['aliases'] = {'es': [{'value': 'Emily Brontë'}]}
        self.assertEqual(enrich.choose('Emily Brontë', {'Q127332': charlotte, 'Q80137': emily}), ('Q80137', 'escritor'))
        # Si los dos se llaman igual en su etiqueta, sigue siendo ambiguo.
        otro = human('Q2', 'Emily Brontë')
        self.assertEqual(enrich.choose('Emily Brontë', {'Q80137': emily, 'Q2': otro})[0], None)

    def test_una_palabra_no_casa_por_alias(self):
        ent = human('Q1993', 'Masashi Kishimoto')
        ent['aliases'] = {'es': [{'value': 'Kishimoto'}, {'value': 'Masashi K'}]}
        self.assertEqual(enrich.choose('Kishimoto', {'Q1993': ent}), (None, 'sin candidato'))
        self.assertEqual(enrich.choose('Masashi K', {'Q1993': ent}), ('Q1993', 'escritor'))
        self.assertEqual(enrich.choose('Quino', {'Q1': human('Q1', 'Quino')}), ('Q1', 'escritor'))

    def test_un_cumpleanos_sin_anio_no_es_una_fecha_de_nacimiento(self):
        """02/01: Miman, Jyanome, Yuki Shiwasu y Ranmaru Kotone «nacieron» en los años 7, 12, 7 y 17."""
        def fecha(valor):
            return [{'mainsnak': {'snaktype': 'value', 'datavalue': {'value': {'time': valor, 'precision': 11}}}}]
        ent = human('Q1', 'Miman')
        ent['claims']['P569'] = fecha('+0007-04-09T00:00:00Z')
        self.assertIsNone(enrich.life(ent, 'P569'))
        ent['claims']['P570'] = fecha('+0065-04-12T00:00:00Z')  # un autor antiguo de verdad lleva su muerte
        self.assertEqual(enrich.life(ent, 'P569'), '0007-04-09')
        raiz = Path(__file__).resolve().parents[1]
        autores = json.loads((raiz / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']
        self.assertEqual([a['slug'] for a in autores
                          if (a.get('nacimiento') or '9') < '1000' and not a.get('fallecimiento')], [])


class Descripcion(unittest.TestCase):
    def test_spanish_short_description_only(self):
        casos = {'economista indio': 'economista indio', 'Escritora española': 'escritora española',
                 'página de desambiguación de Wikimedia': None, '': None, '1961': None,
                 'ONU funcionario': 'ONU funcionario', 'x' * 121: None}
        for texto, esperado in casos.items():
            with self.subTest(texto[:30]):
                self.assertEqual(enrich.description({'descriptions': {'es': {'value': texto}}}), esperado)
        self.assertIsNone(enrich.description({'descriptions': {'en': {'value': 'Indian economist'}}}))


class Pasada(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'data').mkdir()
        autores = [{'slug': 'conocida', 'nombre': 'Ana Conocida'}, {'slug': 'nueva', 'nombre': 'Eva Nueva'},
                   {'slug': 'varios', 'nombre': 'Varios autores'}]
        (self.root / 'data/reading-authors.json').write_text(json.dumps({'autores': autores}), encoding='utf-8')
        informe = {'conocida': {'qid': None, 'motivo': 'sin candidato', 'fecha': '2026-01-01'}}
        (self.root / 'data/reading-authors-wikidata.json').write_text(json.dumps(informe), encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def leer(self, nombre):
        return json.loads((self.root / f'data/{nombre}').read_text(encoding='utf-8'))

    def test_deadline_saves_what_was_done_and_new_authors_go_first(self):
        mirados = []

        def search(name):
            mirados.append(name)
            return []

        with patch.object(enrich, 'search', side_effect=search), patch.object(enrich, 'entities', return_value={}):
            stats = enrich.run(self.root, photos=False, today=HOY, stop=lambda: len(mirados) >= 1, log=lambda m: None)
        self.assertEqual(mirados, ['Eva Nueva'])  # la nueva antes que la rebúsqueda; los colectivos nunca
        self.assertEqual((stats['pendientes'], stats['mirados']), (2, 1))
        informe = self.leer('reading-authors-wikidata.json')
        self.assertEqual(informe['nueva'], {'qid': None, 'motivo': 'sin candidato', 'fecha': HOY.isoformat()})
        self.assertEqual(informe['conocida']['fecha'], '2026-01-01')  # la que no cupo queda para otra noche

    def test_matched_author_gets_wikidata_description_once(self):
        ent = human('Q7', 'Eva Nueva')
        ent['descriptions'] = {'es': {'value': 'novelista chilena'}}
        with patch.object(enrich, 'search', return_value=['Q7']), patch.object(enrich, 'entities', return_value={'Q7': ent}):
            stats = enrich.run(self.root, only={'nueva'}, photos=False, today=HOY, log=lambda m: None)
        nueva = next(a for a in self.leer('reading-authors.json')['autores'] if a['slug'] == 'nueva')
        self.assertEqual(nueva['wikidata_descripcion'], 'novelista chilena')
        self.assertEqual(stats['descripciones'], 1)
        self.assertEqual(self.leer('reading-authors-wikidata.json')['nueva']['descripcion'], enrich.DESCRIPCION)

    def test_homonimo_se_suelta_y_no_vuelve(self):
        autores = self.leer('reading-authors.json')
        autores['autores'][1].update(
            tipo='bibliografico', wikidata='Q7', nacimiento='1902', identificadores={'viaf': 'x'}, amazon_autor_id='B000000000',
            foto={'fuente_url': 'https://commons.wikimedia.org/wiki/File:Otra.jpg'},
            biografia_breve='Otra persona', biografia_fuente_url='https://es.wikipedia.org/wiki/Otra')
        (self.root / 'data/reading-authors.json').write_text(json.dumps(autores), encoding='utf-8')
        informe = self.leer('reading-authors-wikidata.json')
        informe['nueva'] = {'qid': 'Q7', 'motivo': 'escritor'}
        (self.root / 'data/reading-authors-wikidata.json').write_text(json.dumps(informe), encoding='utf-8')
        textos = self.root / 'data/reading-author-texts'
        textos.mkdir()
        (textos / 'nueva.json').write_text(json.dumps({'intro': 'Eva Nueva, nacida en Lugo en 1980.', 'biografia': ''}), encoding='utf-8')
        pedidos = []

        def entities(ids):
            pedidos.append(list(ids))
            return {}

        for _ in range(2):  # la segunda pasada tampoco lo recupera
            with patch.object(enrich, 'search', return_value=['Q7', 'Q8']), patch.object(enrich, 'entities', side_effect=entities):
                enrich.run(self.root, only={'nueva'}, photos=False, today=HOY, log=lambda m: None)
        nueva = next(a for a in self.leer('reading-authors.json')['autores'] if a['slug'] == 'nueva')
        self.assertEqual(nueva, {'slug': 'nueva', 'nombre': 'Eva Nueva', 'tipo': 'bibliografico', 'amazon_autor_id': 'B000000000'})
        self.assertEqual(pedidos, [['Q8'], ['Q8']])
        self.assertEqual(self.leer('reading-authors-wikidata.json')['nueva']['descartados'], ['Q7'])

    def test_busqueda_vacia_no_deshace_un_qid_verificado(self):
        """06/12: Michel Foucault (Q44272) pasó a «sin candidato» y su ficha seguía enlazando el QID: sameAs rojo."""
        informe = self.leer('reading-authors-wikidata.json')
        informe['nueva'] = {'qid': 'Q7', 'motivo': 'escritor', 'ids': []}
        (self.root / 'data/reading-authors-wikidata.json').write_text(json.dumps(informe), encoding='utf-8')
        pedidos = []

        def entities(ids):
            pedidos.append(list(ids))
            return {}  # Wikidata no responde

        with patch.object(enrich, 'search', return_value=[]), patch.object(enrich, 'entities', side_effect=entities):
            enrich.run(self.root, only={'nueva'}, photos=False, today=HOY, log=lambda m: None)
        self.assertEqual(pedidos, [['Q7']])  # el QID conocido se pide aunque la búsqueda no lo traiga
        self.assertEqual(self.leer('reading-authors-wikidata.json')['nueva']['qid'], 'Q7')

        # Con respuesta, se revalida: sigue casado aunque la búsqueda no lo encuentre.
        with patch.object(enrich, 'search', return_value=[]), \
                patch.object(enrich, 'entities', return_value={'Q7': human('Q7', 'Eva Nueva')}):
            enrich.run(self.root, only={'nueva'}, photos=False, today=HOY, log=lambda m: None)
        self.assertEqual(self.leer('reading-authors-wikidata.json')['nueva']['motivo'], 'escritor')

    def test_error_de_red_conserva_lo_verificado_y_quita_lo_nuevo(self):
        """CodeRabbit (#1863): si `entities` agota los reintentos, el autor verificado no pierde su QID."""
        informe = self.leer('reading-authors-wikidata.json')
        informe['nueva'] = {'qid': 'Q7', 'motivo': 'escritor', 'ids': []}
        (self.root / 'data/reading-authors-wikidata.json').write_text(json.dumps(informe), encoding='utf-8')
        with patch.object(enrich, 'search', return_value=[]),                 patch.object(enrich, 'entities', side_effect=OSError('caída')):
            enrich.run(self.root, only={'nueva'}, photos=False, today=HOY, log=lambda m: None)
        self.assertEqual(self.leer('reading-authors-wikidata.json')['nueva']['qid'], 'Q7')

    def revalidar(self, found):
        """Vuelve a mirar a «nueva», casada con Q7 en la ficha y en el informe; devuelve (ficha, fila del informe)."""
        autores, informe = self.leer('reading-authors.json'), self.leer('reading-authors-wikidata.json')
        next(a for a in autores['autores'] if a['slug'] == 'nueva')['wikidata'] = 'Q7'
        informe['nueva'] = {'qid': 'Q7', 'motivo': 'escritor', 'ids': []}
        (self.root / 'data/reading-authors.json').write_text(json.dumps(autores), encoding='utf-8')
        (self.root / 'data/reading-authors-wikidata.json').write_text(json.dumps(informe), encoding='utf-8')
        with patch.object(enrich, 'search', return_value=[]), patch.object(enrich, 'entities', return_value=found):
            enrich.run(self.root, only={'nueva'}, photos=False, today=HOY, log=lambda m: None)
        ficha = next(a for a in self.leer('reading-authors.json')['autores'] if a['slug'] == 'nueva')
        return ficha, self.leer('reading-authors-wikidata.json')['nueva']

    def test_lo_verificado_no_se_pierde_porque_la_eleccion_dude(self):
        """30/12: Andreas Fels, Marco Itri y SAGAR perdieron el respaldo del informe con el QID aún en la ficha."""
        sin_oficio = human('Q7', 'Eva Nueva')
        del sin_oficio['claims']['P106']
        for caso, found in {'ambiguo': {'Q7': human('Q7', 'Eva Nueva'), 'Q8': human('Q8', 'Eva Nueva')},
                            'sin oficio': {'Q7': sin_oficio}}.items():
            with self.subTest(caso):
                ficha, fila = self.revalidar(found)
                self.assertEqual((ficha['wikidata'], fila['qid'], fila['motivo']), ('Q7', 'Q7', 'escritor'))

    def test_un_qid_borrado_en_wikidata_se_suelta_de_la_ficha_y_del_informe(self):
        """30/12: Q116917169 (Gianni Palitta) ya no existe y la ficha seguía enlazándolo."""
        ficha, fila = self.revalidar({'Q7': {'id': 'Q7', 'missing': ''}})
        self.assertNotIn('wikidata', ficha)
        self.assertEqual((fila['qid'], fila['descartados']), (None, ['Q7']))

    def test_nothing_pending_writes_nothing(self):
        antes = (self.root / 'data/reading-authors.json').read_bytes()
        with patch.object(enrich, 'search') as search:
            stats = enrich.run(self.root, photos=False, today=HOY, stop=lambda: True, log=lambda m: None)
        search.assert_not_called()
        self.assertEqual(stats['mirados'], 0)
        self.assertEqual((self.root / 'data/reading-authors.json').read_bytes(), antes)


class MismaPersona(unittest.TestCase):
    """El nombre no basta: un libro del catálogo tiene que salir en su Wikipedia o entre sus obras."""

    def check(self, extract, obras=(), titles=('La casa de los nombres: novela',)):
        ent = dict(human('Q7', 'Eva Nueva'), sitelinks={'eswiki': {'title': 'Eva Nueva'}})
        with patch.object(enrich, 'get_json', return_value={'query': {'pages': [{'extract': extract}]}}), \
             patch.object(enrich, 'works', return_value=set(obras)), patch.object(enrich.time, 'sleep'):
            return enrich.same_person(ent, titles)

    def test_libro_en_su_wikipedia_o_entre_sus_obras(self):
        self.assertTrue(self.check('Publicó «La casa de los nombres» en 2017.'))
        self.assertTrue(self.check('Biografía sin obra.', obras={'la casa de los nombres'}))

    def test_homonimo_o_titulo_demasiado_corto_sin_foto(self):
        self.assertFalse(self.check('Futbolista de La casa.'))
        self.assertFalse(self.check('Momo', titles=('Momo',)))

    def test_la_pasada_no_pone_foto_a_un_homonimo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            autor = {'slug': 'eva', 'nombre': 'Eva Nueva', 'descripcion': 'x', 'fuentes': []}
            (root / 'data/reading-authors.json').write_text(json.dumps({'autores': [autor]}), encoding='utf-8')
            ent = human('Q7', 'Eva Nueva', p18='Eva.jpg')
            with patch.object(enrich, 'search', return_value=['Q7']), patch.object(enrich, 'entities', return_value={'Q7': ent}), \
                 patch.object(enrich, 'same_person', return_value=False), patch.object(enrich, 'photo') as photo:
                stats = enrich.run(root, only={'eva'}, photos=True, today=HOY, log=lambda m: None)
            photo.assert_not_called()
            self.assertEqual((stats['casados'], stats['fotos']), (1, 0))


class FotoDeRespaldo(unittest.TestCase):
    def test_wikipedia_lead_image_when_wikidata_has_no_p18(self):
        entidad = human('Q9', 'Eva Nueva', sitelinks={'eswiki': {'title': 'Eva Nueva'}})
        pedidas = []

        def get_json(url, params):
            return {'query': {'pages': [{'pageimage': 'Eva_Nueva_2019.jpg'}]}}

        with patch.object(enrich, 'get_json', side_effect=get_json), patch.object(enrich.time, 'sleep'), \
             patch.object(enrich, 'photo_file', side_effect=lambda t, s, r: pedidas.append(t) or {'url': 'u'}):
            self.assertEqual(enrich.photo(entidad, 'nueva', ROOT), {'url': 'u'})
        self.assertEqual(pedidas, ['File:Eva_Nueva_2019.jpg'])

    def test_an_unusable_lead_image_tries_the_next_language_and_stops_at_the_first_good_one(self):
        # Codex #1753: el primer idioma traía un escudo y se paraba ahí aunque otro idioma tuviera retrato.
        entidad = human('Q9', 'Eva Nueva', sitelinks={'eswiki': {'title': 'Eva'}, 'enwiki': {'title': 'Eva'},
                                                      'frwiki': {'title': 'Eva'}})
        imagenes = iter(['Escudo_de_Gijón.svg', 'Eva_Nueva_2019.jpg', 'Eva_Nueva_otra.jpg'])
        pedidas = []
        with patch.object(enrich, 'WIKIS', ('es', 'en', 'fr')), \
             patch.object(enrich, 'get_json', side_effect=lambda u, p: {'query': {'pages': [{'pageimage': next(imagenes)}]}}) as get_json, \
             patch.object(enrich.time, 'sleep'), \
             patch.object(enrich, 'photo_file', side_effect=lambda t, s, r: pedidas.append(t) or {'url': 'u'}):
            self.assertEqual(enrich.photo(entidad, 'nueva', ROOT), {'url': 'u'})
        self.assertEqual(pedidas, ['File:Eva_Nueva_2019.jpg'])
        self.assertEqual(get_json.call_count, 2)  # perezoso: el francés no se consulta

    def test_unusable_p18_falls_back_and_signatures_are_never_used(self):
        entidad = human('Q9', 'Eva Nueva', p18='Firma de Eva Nueva.svg', sitelinks={'enwiki': {'title': 'Eva Nueva'}})
        pedidas = []
        with patch.object(enrich, 'get_json', return_value={'query': {'pages': [{'pageimage': 'Eva_signature.png'}]}}), \
             patch.object(enrich.time, 'sleep'), \
             patch.object(enrich, 'photo_file', side_effect=lambda t, s, r: pedidas.append(t) or {'url': 'u'}):
            self.assertIsNone(enrich.photo(entidad, 'nueva', ROOT))
        self.assertEqual(pedidas, [])

    def test_p18_still_wins(self):
        entidad = human('Q9', 'Eva Nueva', p18='Eva.jpg', sitelinks={'eswiki': {'title': 'Eva Nueva'}})
        with patch.object(enrich, 'get_json') as get_json, \
             patch.object(enrich, 'photo_file', return_value={'url': 'p18'}) as photo_file:
            self.assertEqual(enrich.photo(entidad, 'nueva', ROOT), {'url': 'p18'})
        get_json.assert_not_called()
        photo_file.assert_called_once_with('File:Eva.jpg', 'nueva', ROOT)

    def test_lead_image_must_name_the_author_and_not_be_a_grave(self):
        # Casos reales de la sonda del 03/12 (imagen principal de Wikipedia de autores sin P18).
        casos = {('Kishimoto', 'Manga_bookshop_in_Hanoi,_Vietnam.jpg'): False,
                 ('Juan Muñoz', 'Cruz_y_Raya.jpg'): False,
                 ('J. G. Ballard', 'Grave_of_J._G._Ballard_in_Kensal_Green_Cemetery.jpg'): False,
                 ('Ben Lerner', 'Ben-lerner1_(cropped).JPG'): True,
                 ('Patricia García-Rojo', 'Patricia_García-Rojo.jpg'): True,
                 ('Eric Hobsbawm', 'Eminent_Historian_Professor_Eric_Hobsbawm_at_the_interactive_session.jpg'): True}
        for (nombre, fichero), esperado in casos.items():
            with self.subTest(nombre):
                entidad = human('Q9', nombre, sitelinks={'eswiki': {'title': nombre}})
                with patch.object(enrich, 'get_json', return_value={'query': {'pages': [{'pageimage': fichero}]}}),                      patch.object(enrich.time, 'sleep'),                      patch.object(enrich, 'photo_file', return_value={'url': 'u'}):
                    self.assertEqual(enrich.photo(entidad, 'x', ROOT) is not None, esperado)



class ContratoDeSalida(unittest.TestCase):
    """05/12: la pasada escribió `wikidata_descripcion` en 64 autores, el contrato del builder no lo admitía y la carga
    entera cayó sin publicar los precios. Lo que escribe el enriquecedor tiene que pasar el contrato de autores."""

    def test_autor_enriquecido_pasa_el_contrato_del_builder(self):
        bspec = importlib.util.spec_from_file_location('reading_builder_enrich', ROOT / 'scripts/build-reading-catalogue.py')
        build = importlib.util.module_from_spec(bspec)
        bspec.loader.exec_module(build)
        real = json.loads((ROOT / 'data/reading-authors.json').read_text(encoding='utf-8'))
        base = next(a for a in real['autores'] if a.get('tipo') != 'bibliografico')
        autor = {k: base[k] for k in ('slug', 'nombre', 'descripcion', 'fuentes', 'fecha_verificacion', 'nacimiento')}
        ent = human('Q7', autor['nombre'], sitelinks={'eswiki': {'title': autor['nombre']}})
        ent['descriptions'] = {'es': {'value': 'novelista chilena'}}
        ent['claims']['P569'] = [{'mainsnak': {'snaktype': 'value', 'datavalue': {'value': {'time': '+1950-01-02T00:00:00Z', 'precision': 11}}}}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            ruta = root / 'data/reading-authors.json'
            ruta.write_text(json.dumps({'schema_version': 1, 'autores': [autor]}), encoding='utf-8')
            with patch.object(enrich, 'search', return_value=['Q7']), patch.object(enrich, 'entities', return_value={'Q7': ent}):
                enrich.run(root, photos=False, today=HOY, log=lambda m: None)
            escrito = json.loads(ruta.read_text(encoding='utf-8'))['autores'][0]
            self.assertGreater(set(escrito), set(autor), 'la pasada debería haber añadido campos')
            build.load_author_records(ruta)  # ValidationError si escribe un campo que el contrato no admite


class Ritmo(unittest.TestCase):
    """06/12: con 1 s fijo tras cada petición la carga miraba 182 de 801 autores por noche. El único freno es el
    servicio (429 + Retry-After), también al bajar la foto."""

    def test_sin_pausa_fija_por_defecto(self):
        with patch.dict('os.environ', {}, clear=False):
            import os
            os.environ.pop('WIKIMEDIA_PAUSA', None)
            spec2 = importlib.util.spec_from_file_location('enrich_ritmo', ROOT / 'scripts/enrich-reading-authors.py')
            mod = importlib.util.module_from_spec(spec2)
            spec2.loader.exec_module(mod)
        self.assertEqual(mod.PAUSE, 0)

    def test_429_con_retry_after_se_reintenta_al_bajar_la_foto(self):
        import email.message
        import io
        import urllib.error
        cabeceras = email.message.Message()
        cabeceras['Retry-After'] = '7'
        respuestas = [urllib.error.HTTPError('u', 429, 'Too Many Requests', cabeceras, io.BytesIO()),
                      io.BytesIO(b'webp')]

        def abrir(req, timeout):
            r = respuestas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

        with patch.object(enrich.urllib.request, 'urlopen', side_effect=abrir),                 patch.object(enrich.time, 'sleep') as dormir:
            self.assertEqual(enrich.get_bytes('https://upload.wikimedia.org/x.jpg'), b'webp')
        dormir.assert_called_once_with(7)


    def _http(self, code, retry_after=None):
        import email.message
        import io
        import urllib.error
        cabeceras = email.message.Message()
        if retry_after:
            cabeceras['Retry-After'] = retry_after
        return urllib.error.HTTPError('u', code, 'x', cabeceras, io.BytesIO())

    def test_404_no_se_reintenta(self):
        with patch.object(enrich.urllib.request, 'urlopen', side_effect=[self._http(404)]) as abrir,                 patch.object(enrich.time, 'sleep') as dormir:
            with self.assertRaises(Exception):
                enrich.get_bytes('https://upload.wikimedia.org/x.jpg')
        self.assertEqual(abrir.call_count, 1)
        dormir.assert_not_called()

    def test_retry_after_largo_aplaza_sin_adelantarse(self):
        """Con Retry-After mayor que el tope no se vuelve a pedir antes de tiempo: el autor queda para otra pasada."""
        with patch.object(enrich.urllib.request, 'urlopen', side_effect=[self._http(429, '180')]) as abrir,                 patch.object(enrich.time, 'sleep') as dormir:
            with self.assertRaises(Exception):
                enrich.get_bytes('https://upload.wikimedia.org/x.jpg')
        self.assertEqual(abrir.call_count, 1)
        dormir.assert_not_called()


def item(qid, rank='normal', fin=False):
    claim = {'rank': rank, 'mainsnak': {'snaktype': 'value', 'datavalue': {'value': {'id': qid}}}}
    if fin:
        claim['qualifiers'] = {'P582': [{}]}
    return claim


class Lugares(unittest.TestCase):
    """P10-16 (18/12): el Atlas necesita país y zona por autor; ninguno de los 4.008 autores los tenía. Se toman de
    Wikidata (P27 ciudadanía, P19 lugar de nacimiento) por lotes de QID ya casados, con nombre en español."""

    def test_ciudadania_vigente_preferente_o_sin_fin(self):
        self.assertEqual(enrich.item_claim({'claims': {'P27': [item('Q15180', fin=True), item('Q159')]}}, 'P27'), 'Q159')
        self.assertEqual(enrich.item_claim({'claims': {'P27': [item('Q29'), item('Q414', 'preferred')]}}, 'P27'), 'Q414')
        self.assertEqual(enrich.item_claim({'claims': {'P27': [item('Q29', 'deprecated')]}}, 'P27'), None)
        self.assertEqual(enrich.item_claim({'claims': {}}, 'P27'), None)

    def labels(self, mapa):
        def get_json(url, params):
            self.assertEqual(params['languages'], 'es|mul')
            return {'entities': {q: {'labels': mapa[q]} for q in params['ids'].split('|') if q in mapa}}
        return get_json

    def test_rellena_solo_lo_que_falta_y_marca_la_version(self):
        payload = {'autores': [{'slug': 'a', 'nombre': 'A', 'wikidata': 'Q1'},
                               {'slug': 'b', 'nombre': 'B', 'wikidata': 'Q2', 'pais': 'Chile', 'pais_wikidata': 'Q298'},
                               {'slug': 'c', 'nombre': 'C', 'wikidata': 'Q3'},
                               {'slug': 'd', 'nombre': 'D'}]}
        report = {'a': {'qid': 'Q1'}, 'b': {'qid': 'Q2'}, 'c': {'qid': 'Q3', 'lugar': enrich.LUGAR}}
        ents = {'Q1': {'claims': {'P27': [item('Q29')], 'P19': [item('Q2807')]}},
                'Q2': {'claims': {'P27': [item('Q29')], 'P19': [item('Q90')]}}}
        mapa = {'Q29': {'es': {'value': 'España'}}, 'Q2807': {'es': {'value': 'Madrid'}}, 'Q90': {'mul': {'value': 'Paris'}}}
        with patch.object(enrich, 'entities', return_value=ents) as pedidos, patch.object(enrich, 'get_json', side_effect=self.labels(mapa)):
            self.assertEqual(enrich.fill_places_by_qid(payload, report), 2)
        self.assertEqual(pedidos.call_args[0][0], ['Q1', 'Q2'])  # ni el ya mirado (c) ni el sin QID (d)
        a, b = payload['autores'][:2]
        self.assertEqual((a['pais'], a['pais_wikidata'], a['lugar_nacimiento']), ('España', 'Q29', 'Madrid'))
        self.assertEqual((b['pais'], b['lugar_nacimiento']), ('Chile', 'Paris'))  # lo que ya tenía no se pisa
        self.assertEqual((report['a']['lugar'], report['b']['lugar']), (enrich.LUGAR, enrich.LUGAR))

    def test_sin_nombre_en_espanol_no_se_escribe_y_sin_respuesta_se_reintenta(self):
        payload = {'autores': [{'slug': 'a', 'nombre': 'A', 'wikidata': 'Q1'}, {'slug': 'b', 'nombre': 'B', 'wikidata': 'Q2'}]}
        report = {'a': {'qid': 'Q1'}, 'b': {'qid': 'Q2'}}
        ents = {'Q1': {'claims': {'P27': [item('Q183')]}}}
        with patch.object(enrich, 'entities', return_value=ents), patch.object(enrich, 'get_json', side_effect=self.labels({})):
            self.assertEqual(enrich.fill_places_by_qid(payload, report), 0)
        self.assertNotIn('pais', payload['autores'][0])
        self.assertEqual(report['a']['lugar'], enrich.LUGAR)  # mirado: no se vuelve a pedir cada noche
        self.assertNotIn('lugar', report['b'])  # Wikidata no respondió por Q2: otra noche

    def test_plazo_agotado_no_deja_sin_pais_a_los_ya_casados(self):
        # 23/12: el relleno iba solo tras el bucle; con el plazo de la carga agotado allí, 1387 casados y 0 con país.
        autor = {'slug': 'a', 'nombre': 'A', 'wikidata': 'Q1', 'descripcion': 'x', 'fuentes': [], 'fecha_verificacion': '2026-12-01'}
        ents = {'Q1': {'claims': {'P27': [item('Q29')]}}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            ruta = root / 'data/reading-authors.json'
            ruta.write_text(json.dumps({'schema_version': 1, 'autores': [autor]}), encoding='utf-8')
            (root / 'data/reading-authors-wikidata.json').write_text(json.dumps({'a': {'qid': 'Q1'}}), encoding='utf-8')
            with patch.object(enrich, 'entities', return_value=ents), \
                    patch.object(enrich, 'get_json', side_effect=self.labels({'Q29': {'es': {'value': 'España'}}})):
                stats = enrich.run(root, photos=False, today=HOY, log=lambda m: None, stop=lambda: True, new_authors=False)
            self.assertEqual(json.loads(ruta.read_text(encoding='utf-8'))['autores'][0]['pais'], 'España')
            self.assertEqual(stats['lugares'], 1)

    def test_la_pasada_escribe_el_pais_y_pasa_el_contrato(self):
        bspec = importlib.util.spec_from_file_location('reading_builder_lugar', ROOT / 'scripts/build-reading-catalogue.py')
        build = importlib.util.module_from_spec(bspec)
        bspec.loader.exec_module(build)
        real = json.loads((ROOT / 'data/reading-authors.json').read_text(encoding='utf-8'))
        base = next(a for a in real['autores'] if a.get('tipo') != 'bibliografico')
        autor = {k: base[k] for k in ('slug', 'nombre', 'descripcion', 'fuentes', 'fecha_verificacion', 'nacimiento')}
        ent = human('Q7', autor['nombre'])
        ent['claims']['P27'] = [item('Q29')]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            ruta = root / 'data/reading-authors.json'
            ruta.write_text(json.dumps({'schema_version': 1, 'autores': [autor]}), encoding='utf-8')
            with patch.object(enrich, 'search', return_value=['Q7']), patch.object(enrich, 'entities', return_value={'Q7': ent}), \
                    patch.object(enrich, 'get_json', side_effect=self.labels({'Q29': {'es': {'value': 'España'}}})):
                stats = enrich.run(root, photos=False, today=HOY, log=lambda m: None)
            escrito = json.loads(ruta.read_text(encoding='utf-8'))['autores'][0]
            self.assertEqual((escrito['pais'], escrito['pais_wikidata'], stats['lugares']), ('España', 'Q29', 1))
            build.load_author_records(ruta)
            escrito['pais_wikidata'] = 'España'
            ruta.write_text(json.dumps({'schema_version': 1, 'autores': [escrito]}), encoding='utf-8')
            with self.assertRaises(Exception):
                build.load_author_records(ruta)


if __name__ == '__main__':
    unittest.main()
