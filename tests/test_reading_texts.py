"""Orientación propia por ficha: el validador bloquea copia, valoraciones e invenciones y la ficha la pinta.

Usa datos y plantillas reales. No abre el navegador ni consulta ChatGPT.
"""
import collections
import copy
import os
import importlib.util
import itertools
import json
import shutil
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


texts = load('reading_texts_test', 'scripts/reading-texts.py')
# Sinopsis sin palabras de CLAIMS: los tests de afirmaciones no dependen de qué libro salga primero del catálogo vivo.
CLAIM_FREE_SYNOPSIS = 'Una historia contada desde dentro que sigue a sus personajes durante un verano decisivo en la costa.'
builder = texts.catalogue


class ReadingTextsTest(unittest.TestCase):
    _sweep = None

    def setUp(self):
        # Los tests con datos falsos dejan activo su índice: sin este, los siguientes recorrían 50.000 libros por libro.
        builder.con_indice(self.data)

    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        texts.catalogue.index_categories(cls.data, reparto=True)  # recorren todo el catálogo real: sin índice, el coste es cúbico
        # payload() de cada libro publicado (~18 ms con 17.000 libros) se pedía en ocho recorridos del catálogo entero
        # (pending() y tres tests): 32 min de puerta. Es determinista para los mismos datos: se calcula una vez por
        # libro y se entrega una copia, para que ningún test cambie lo que ve el siguiente.
        real, memo = texts.payload, {}
        cls.real_payload = real

        def payload(data, b, con_afines=True):  # con o sin afines, la huella es la misma: vale el completo
            if data is not cls.data:
                return real(data, b, con_afines)
            key = (id(b), texts.MIN_AFFINITY)  # el mismo objeto libro: una copia retocada se calcula aparte
            if key not in memo or memo[key][0] is not b:
                memo[key] = (b, real(data, b))
            return copy.deepcopy(memo[key][1])
        patcher = mock.patch.object(texts, 'payload', payload)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        # Muestra fija y repartida (~400 libros, por id): donde la regla es por libro y no del catálogo entero, basta
        # esta muestra con los afines reales (lección qa-no-escala: recorrer los ~26.000 costaba minutos y crecía con cada carga).
        by_id = sorted(texts.published(cls.data), key=lambda b: b['id'])
        cls.sample = by_id[::max(1, len(by_id) // 400)]
        # 23/12: «que_formato_elegir» ya no se pide; el tercer módulo propio del libro de prueba es otro de los suyos
        # (cuatro en total, para que no falte ninguno) y la clasificación que cita es la de Amazon, no las categorías de IA.
        base = {'para_quien', 'encaje_documentado', 'lecturas_afines'}
        mods = lambda b: {m['modulo'] for m in texts.payload(cls.data, b)['modulos_permitidos']}
        cls.book = next(b for b in texts.published(cls.data) if base < mods(b) and len(mods(b)) == 4)
        cls.payload = texts.payload(cls.data, cls.book)
        cls.third = next(iter(mods(cls.book) - base))
        cls.genre = 'genero_amazon' if 'genero_amazon' in cls.payload['evidencias'] else 'categorias_amazon'
        ids = cls.payload['afines_ids']  # un afín cuyo título no cubre también a otro (formas cortas iguales)
        cls.affine = next((t for t in ids if texts.linked(cls.payload, t) == [ids[t]]), next(iter(ids)))
        cls.block = {'modulo': 'encaje_documentado', 'evidencias': [cls.genre, 'sinopsis_editorial'],
                     'texto': 'Propone una historia con un conflicto central claro y personajes obligados a elegir qué están dispuestos a arriesgar.'}
        cls.others = [
            {'modulo': 'para_quien', 'evidencias': [cls.genre, 'sinopsis_editorial'],
             'texto': 'Pensado para lectores adultos que buscan un relato de género con conflicto claro; el conflicto arranca en el primer capítulo y no se resuelve hasta el final.'},
            {'modulo': cls.third, 'evidencias': ['formatos_disponibles', 'sinopsis_editorial'],
             'texto': 'La edición impresa sirve para regalar y releer con calma, mientras que la versión digital cabe en el móvil y pesa menos en un viaje largo.'},
            {'modulo': 'lecturas_afines', 'evidencias': ['afines_catalogo'],
             'texto': f'Comparte terreno con {cls.affine}, aunque cada uno plantea su conflicto central desde un punto de partida distinto y con otra atmósfera.'},
        ]
        cls.good = {'id': cls.book['id'], 'bloques': [cls.block, *cls.others]}

    @classmethod
    def sweep(cls):
        """(libro, payload) de TODO el catálogo publicado, sin afines, calculado una vez para los tests que lo recorren.

        Los afines son lo caro del payload (~14 ms por libro, ~6 min con 26.000 libros) y salen del resto del catálogo, no
        del libro: lo que se comprueba aquí (familia, módulos que dependen del propio libro) no los usa. Con afines se
        comprueba la muestra fija (cls.sample) y su contrato lo cubre el test de afines. Se llama a la función real, no a
        la memoizada: así este payload sin afines no se cuela en los tests que sí los necesitan."""
        if cls._sweep is None:
            with mock.patch.object(texts, 'affine_books', return_value=[]):
                cls._sweep = [(b, cls.real_payload(cls.data, b)) for b in texts.published(cls.data)]
        return cls._sweep

    def check(self, **changes):
        block = copy.deepcopy(self.block)
        block.update(changes)
        return texts.validate_text(self.payload, {**self.good, 'bloques': [block, *self.others]})

    def test_formula_gastada_se_rechaza_al_escribir_y_lo_guardado_se_conserva(self):
        gastado = {**self.others[0], 'texto': 'Encaja con quien' + self.others[0]['texto'][len('Pensado para'):]}
        blocks, errors = texts.validate_text(self.payload, {**self.good, 'bloques': [self.block, gastado, *self.others[1:]]})
        self.assertNotIn('para_quien', [x['modulo'] for x in blocks])
        self.assertTrue(any('fórmula gastada («Encaja con quien»)' in e for e in errors), errors)
        # En mitad del texto no es apertura; y lo ya guardado no se retira (valid_blocks no la aplica).
        self.assertFalse(texts.APERTURA_GASTADA.match(self.others[0]['texto']))
        self.assertEqual(texts.validate_block(self.payload, gastado), [])
        self.assertEqual(len(texts.valid_blocks(self.payload, [gastado])), 1)
        # El prompt lista exactamente las mismas fórmulas que el validador rechaza.
        prompt = texts.build_prompt([self.payload])
        self.assertNotIn('{{APERTURAS_GASTADAS}}', prompt)
        for apertura in texts.APERTURAS_GASTADAS:
            self.assertIn(f'«{apertura}»', prompt)

    def test_families_and_modules_follow_the_evidence(self):
        self.assertEqual(texts.family({'cocina', 'narrativa'}, 'x' * 300), 'practico')
        self.assertEqual(texts.family({'infantil', 'cocina'}, 'x' * 300), 'infantil')
        self.assertEqual(texts.family({'fantasia'}, 'x' * 300), 'narrativa')
        self.assertEqual(texts.family({'fantasia'}, 'breve'), 'residual')
        # Materias sin género de ficción: un manual o un código no es narrativa; una novela con tema político sí.
        self.assertEqual(texts.family({'manuales-y-formacion', 'psicologia'}, 'x' * 300), 'practico')
        self.assertEqual(texts.family({'economia-y-empresa'}, 'x' * 300), 'no_ficcion')
        self.assertEqual(texts.family({'fantasia', 'politica-y-actualidad'}, 'x' * 300), 'narrativa')
        for b, p in self.sweep():
            for m in p['modulos_permitidos']:
                self.assertIn(p['familia'], texts.MODULES[m['modulo']][0], b['id'])
        for b in self.sample:  # con afines reales (incluye «lecturas_afines»)
            p = texts.payload(self.data, b)
            for m in p['modulos_permitidos']:
                self.assertIn(p['familia'], texts.MODULES[m['modulo']][0], b['id'])

    def test_every_published_book_gets_its_own_reader_module(self):
        # Solo lo que depende del libro: «lecturas_afines» sale del resto del catálogo y aparece o desaparece cuando
        # crece (una etiqueta deja de ser rara). Exigir 2 módulos contándolo paraba cargas enteras por un libro que no
        # había cambiado; el generador ya escribe min(MIN_BLOCKS, módulos) bloques.
        for b, p in self.sweep():
            mods = {m['modulo'] for m in p['modulos_permitidos']}
            self.assertIn('para_quien', mods, b['id'])

    def test_a_book_left_with_only_its_own_module_keeps_its_published_text(self):
        # Al crecer el catálogo un libro puede perder «lecturas_afines»: su texto de «para_quien» se sigue publicando.
        p = {**self.payload, 'modulos_permitidos': [m for m in self.payload['modulos_permitidos'] if m['modulo'] == 'para_quien']}
        block = {**self.others[0], 'evidencias': ['categorias', 'sinopsis_editorial']}
        record = {'id': self.book['id'], 'bloques': [block]}
        self.assertEqual([x['modulo'] for x in texts.publishable_blocks(p, record)], ['para_quien'])

    def test_publishing_keeps_a_single_own_module_and_drops_a_text_under_the_threshold(self):
        # La decisión real de _publish_once: se sustituyen solo GitHub, el árbol limpio y los builds.
        only_own = {**self.payload, 'modulos_permitidos': [m for m in self.payload['modulos_permitidos'] if m['modulo'] == 'para_quien']}
        block = {**self.others[0], 'evidencias': ['categorias', 'sinopsis_editorial']}
        record = {'id': self.book['id'], 'bloques': [block]}

        class Stop(Exception):
            pass

        # El catálogo (~70 MB) se serializa una vez y cada llamada a publish() lo copia: serializarlo dos veces era la mitad del test.
        shared = tempfile.TemporaryDirectory()
        self.addCleanup(shared.cleanup)
        texts.write_json(Path(shared.name, 'reading-catalogue.json'), self.data)

        def publish(p):
            with tempfile.TemporaryDirectory() as tmp:
                out, tree = Path(tmp, 'out'), Path(tmp, 'tree')
                (tree / 'data').mkdir(parents=True)
                out.mkdir()
                shutil.copyfile(Path(shared.name, 'reading-catalogue.json'), tree / 'data/reading-catalogue.json')
                texts.write_json(out / (self.book['id'] + '.json'), record)
                publisher = mock.Mock()
                publisher.publication.gh.return_value = '[]'
                publisher.clean_main_tree.return_value = tree
                with mock.patch.object(texts, 'payload', return_value=p),                         mock.patch.object(texts.subprocess, 'run', side_effect=Stop):
                    with self.assertRaises(Stop):
                        texts._publish_once(out, publisher)
                written = tree / 'data/reading-texts' / (self.book['id'] + '.json')
                return texts.read_json(written)['bloques'] if written.exists() else None

        self.assertEqual([x['modulo'] for x in publish(only_own)], ['para_quien'])
        two = {**self.payload, 'modulos_permitidos': [m for m in self.payload['modulos_permitidos'] if m['modulo'] == 'para_quien'] + [{'modulo': 'encaje_documentado'}]}
        self.assertIsNone(publish(two))

    def test_claim_words_inside_a_named_title_are_the_title_not_a_claim(self):
        # 28/11: el primer afín del catálogo real pasó a ser «… (Best Seller | Ficción)» y todo bloque que lo nombraba
        # caía por «afirmaciones sin respaldo: best seller». Es el nombre de la colección de Debolsillo.
        title = 'Corsarios de Levante (Pirates of the Levant 6) (Best Seller | Ficción)'
        p = {**self.payload, 'afines_ids': {title: 'corsarios'},
             'evidencias': {**self.payload['evidencias'], 'sinopsis_editorial': CLAIM_FREE_SYNOPSIS,
                           'afines_catalogo': [f'«{title}», de Arturo Pérez-Reverte.']}}
        block = {'modulo': 'lecturas_afines', 'evidencias': ['afines_catalogo'],
                 'texto': f'Comparte terreno con {title}, aunque cada uno plantea su conflicto central desde un punto de partida distinto.'}
        self.assertNotIn('afirmaciones sin respaldo: best seller', texts.validate_block(p, block))
        boast = {**block, 'texto': block['texto'] + ' Es un best seller que ya ha conquistado a medio país.'}
        self.assertIn('afirmaciones sin respaldo: best seller', texts.validate_block(p, boast))

    def test_a_short_title_form_does_not_hide_a_claim_around_it(self):
        # Revisión de #1628 (Codex/CodeRabbit): la forma corta «Televisión» no puede tapar «serie de televisión».
        title = 'Televisión: Tecnología y forma cultural'
        p = {**self.payload, 'afines_ids': {title: 'tv'},
             'evidencias': {**self.payload['evidencias'], 'sinopsis_editorial': CLAIM_FREE_SYNOPSIS,
                           'afines_catalogo': [f'«{title}», de Raymond Williams.']}}
        block = {'modulo': 'lecturas_afines', 'evidencias': ['afines_catalogo'],
                 'texto': 'Cuenta con una serie de televisión y se lee junto a Televisión, que mira el mismo medio desde otro punto de partida.'}
        self.assertIn('afirmaciones sin respaldo: serie de televisi', texts.validate_block(p, block))

    def test_router_converse_validates_and_saves_with_real_payload(self):
        import texto_proveedores as tp

        def proveedor(_env, _prompt, _maximo):
            return json.dumps({'fichas': [self.good]}), {'completion_tokens': 100}, {}

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            with mock.patch.object(tp, 'PROVEEDORES', {'prueba': (proveedor, ('K',))}):
                send = tp.make_send(out / 'cola.db', {'K': 'prueba'})
                state = {}
                rows = texts.converse([self.payload], state, 0, 1, send=send)
                self.assertEqual(texts.save_results([self.payload], rows, state, out=out, origen=send.origen), (1, 0))
            record = json.loads((out / (self.book['id'] + '.json')).read_text(encoding='utf-8'))
            self.assertEqual(texts.validate_text(self.payload, record)[1], [])
            self.assertEqual(record['origen'], 'enrutador-api')

    def test_valid_blocks_pass_and_affines_are_linked(self):
        blocks, errors = self.check()
        self.assertEqual(errors, [])
        self.assertEqual([x['modulo'] for x in blocks], ['encaje_documentado', 'para_quien', self.third, 'lecturas_afines'])
        self.assertEqual(blocks[-1]['enlaces'], [self.payload['afines_ids'][self.affine]])

    def test_formulas_intercambiables_se_rechazan_en_lo_nuevo_pero_no_retiran_lo_publicado(self):
        """P10-13 (19/12): «transportar», «mochila», «encaja menos con»… valen para cualquier libro. El texto nuevo que las
        usa se rechaza con su motivo; lo ya guardado sigue pasando valid_blocks (retirarlo dejaba 807 libros sin texto)."""
        for frase in ('En Kindle se lee sin transportar el volumen de 600 páginas.', 'Cabe en una mochila y se regala bien.',
                      'Encaja menos con quien busca una historia realista.', 'No responde a quien busque un manual técnico.',
                      'La cubierta rígida protege el volumen.', 'Sin añadir peso a la mochila.',
                      'Responde a intereses distintos de los de quien busca ficción.', 'Una lectura alejada de las preferencias de quienes buscan relatos breves.',
                      'Un ejemplar para la biblioteca personal.'):
            self.assertTrue(texts.INTERCAMBIABLE.search(frase), frase)
        for frase in ('La edición de Suma de Letras tiene 352 páginas.', 'El transportista protagoniza el primer capítulo.',
                      'Narra los desplazamientos forzados de 1939.', 'Para quienes buscan entender la Transición.'):
            self.assertFalse(texts.INTERCAMBIABLE.search(frase), frase)
        src = (ROOT / 'scripts/reading-texts.py').read_text(encoding='utf-8')
        valid = src[src.index('def valid_blocks'):src.index('def title_forms')]
        self.assertNotIn('INTERCAMBIABLE', valid)
        self.assertIn('INTERCAMBIABLE.search', src[src.index('def errores_del_bloque'):src.index('def extract_json')])

    def test_t23_ficha_fecha_iso_y_movil_se_rechazan_en_lo_nuevo_y_la_concordancia_tambien_en_lo_guardado(self):
        """t23 (25/12): medido en los 28.256 libros, 4.927 hablan de la ficha o del catálogo, 7.184 vuelcan la fecha ISO y
        542 repiten «se lleva entero en el móvil». Se rechazan solo en validate_text (no retiran lo publicado). «los 422
        páginas» (45 libros) es un error inequívoco y entra también en validate_block."""
        for frase in ('Harpercollins recoge también Kindle entre los formatos disponibles.', 'Es la única edición registrada para este título.',
                      'No figuran variantes digitales en el catálogo.', 'Es el formato que recoge la ficha de esta edición.',
                      'No consta Kindle ni audiolibro.', 'No figuran Kindle ni audiolibro.',
                      'La diferencia documentada es la serie.', 'La información editorial confirma material adicional.'):
            self.assertTrue(texts.FICHA_FUENTE.search(frase), frase)
        for frase in ('Se publicó el 17 de septiembre de 2026 en tapa blanda.', 'Kindle figura entre los formatos de Penguin.',
                      'El catálogo de Penguin incluye otras novelas.', 'Tiene 320 páginas en tapa dura.'):
            self.assertFalse(texts.FICHA_FUENTE.search(frase), frase)
        self.assertTrue(texts.FECHA_ISO.search('Su fecha editorial es 2026-09-17.'))
        self.assertFalse(texts.FECHA_ISO.search('ISBN 9788466381147, 592 páginas.'))
        self.assertTrue(texts.MOVIL_PLANTILLA.search('En Kindle se lleva entero en el móvil.'))
        self.assertTrue(texts.MOVIL_PLANTILLA.search('Se lleva en el móvil.'))
        for frase in ('Plaza & Janés distribuye estos 272 páginas.', 'Es la opción para los 422 páginas de esta obra.'):
            self.assertTrue(texts.PAGINAS_CONCORDANCIA.search(frase), frase)
        for frase in ('Sus 296 páginas se leen de una sentada.', 'Las 272 páginas en tapa blanda.', 'Los 3 tomos suman 900 páginas.'):
            self.assertFalse(texts.PAGINAS_CONCORDANCIA.search(frase), frase)
        src = (ROOT / 'scripts/reading-texts.py').read_text(encoding='utf-8')
        valid = src[src.index('def valid_blocks'):src.index('def title_forms')]
        for nombre in ('FICHA_FUENTE', 'FECHA_ISO', 'MOVIL_PLANTILLA'):
            self.assertNotIn(nombre, valid)
            self.assertIn(nombre + '.search', src[src.index('def errores_del_bloque'):src.index('def extract_json')])
        self.assertIn('PAGINAS_CONCORDANCIA.search', src[src.index('def validate_block'):src.index('def cleaned')])

    def test_frases_inferidas_del_informe_d4_se_rechazan_en_lo_nuevo(self):
        """Plan D4 (PR #2727, tarea 3): las frases reales del informe y sus normas 2-4 (inferencias desde el título o el
        formato, consensos sin fuente, primera persona de experiencia) se rechazan con su tipo. Lo ya guardado no se
        retira aquí: valid_blocks no las aplica, porque la retirada de lo publicado va por fases y con control (tarea 2)."""
        casos = {
            'El título identifica Harry Potter y el cáliz de fuego como el n.º 4 de Harry Potter.': 'título',
            'La tapa dura protege el lomo para subrayado y consulta repetida como volumen de referencia.': 'formato',
            'Óscar López Aguilera presenta en el subtítulo una guía sin filtros.': 'subtítulo',
            'El título sugiere una historia de pérdida.': 'título',
            'Encaja con quien busca un texto breve, como anuncia el título.': 'título',
            'Comparte el tono reflexivo que anuncia su título.': 'título',
            'El formato Kindle permite ajustar la letra.': 'formato',
            'Kindle permite llevar el contenido en el móvil.': 'formato',
            'Los lectores destacan su final.': 'consenso',
            'Muchos opinan que es su mejor novela.': 'consenso',
            'La crítica coincide en su fuerza.': 'consenso',
            'Tras leerlo, queda la sensación de un cierre abierto.': 'experiencia',
            'Nos ha parecido una lectura ágil.': 'experiencia',
        }
        for frase, tipo in casos.items():
            self.assertEqual((texts.inferencia(frase) or ('ninguna',))[0], tipo, frase)
        for frase in ('Ganó el título de liga en 1998 y lo cuenta en primera persona.', 'Está en tapa dura y en Kindle, con 400 páginas.',
                      'Narra la vida de un crítico de cine en el Madrid de 1950.', 'Los lectores jóvenes del instituto protagonizan la historia.',
                      'Quien lo prefiera en papel puede guardarlo tras terminarlo.', 'La crítica literaria del siglo XIX es su objeto de estudio.'):
            self.assertIsNone(texts.inferencia(frase), frase)
        inferido = {**self.block, 'texto': self.block['texto'] + ' El título sugiere ese dilema desde la primera línea.'}
        blocks, errors = texts.validate_text(self.payload, {**self.good, 'bloques': [inferido, *self.others]})
        self.assertNotIn('encaje_documentado', [x['modulo'] for x in blocks])
        self.assertTrue(any(e.startswith('encaje_documentado: título: «El título sugiere»') for e in errors), errors)
        self.assertEqual(texts.validate_block(self.payload, inferido), [])
        src = (ROOT / 'scripts/reading-texts.py').read_text(encoding='utf-8')
        self.assertNotIn('inferencia(', src[src.index('def validate_block'):src.index('def title_forms')])
        self.assertIn('inferencia(', src[src.index('def errores_del_bloque'):src.index('def extract_json')])

    def test_auditoria_de_inferencias_cuenta_por_modulo_sin_tocar_textos(self):
        limpio = 'Sigue a una familia durante tres generaciones en un pueblo de la costa.'
        registros = [
            ('a', [{'modulo': 'para_quien', 'texto': 'El título identifica la obra como un manual.'},
                   {'modulo': 'lecturas_afines', 'texto': limpio}]),
            ('b', [{'modulo': 'que_formato_elegir', 'texto': 'La tapa dura protege el volumen.'}]),
            ('c', [{'modulo': 'para_quien', 'texto': limpio}]),
            ('d', []),
        ]
        antes = copy.deepcopy(registros)
        r = texts.auditar_inferencias(registros)
        self.assertEqual(registros, antes)
        self.assertEqual((r['fichas'], r['fichas_afectadas'], r['fichas_sin_bloques']), (3, 2, 1))
        self.assertEqual(r['modulos'], {'para_quien': [2, 1], 'lecturas_afines': [1, 0], 'que_formato_elegir': [1, 1]})
        self.assertEqual(r['tipos'], {'título': 1, 'formato': 1})
        self.assertEqual(r['ejemplos']['formato'][:2], ('b', 'que_formato_elegir'))

    def test_accepted_prose_gets_accents_but_titles_stay(self):
        others = copy.deepcopy(self.others)
        others[1]['texto'] = others[1]['texto'].replace('versión digital', 'version digital')
        blocks, errors = texts.validate_text(self.payload, {**self.good, 'bloques': [self.block, *others]})
        self.assertEqual(errors, [])
        self.assertIn('versión digital', blocks[2]['texto'])
        self.assertEqual(texts.restore_accents_outside('Como «Biografia del foc», la version breve.', []),
                         'Como «Biografia del foc», la versión breve.')
        self.assertEqual(texts.restore_accents_outside('Recuerda a Biografia del foc.', [(11, 28)]),
                         'Recuerda a Biografia del foc.')

    def test_absorb_keeps_the_second_opinion_across_repair_turns(self):
        opinion = {'genero': 'Fantasía', 'publico': 'juvenil', 'motivo': ''}
        by_id, fichas = {self.book['id']: self.payload}, {}
        texts.absorb(by_id, fichas, [{'id': self.book['id'], 'clasificacion': opinion, 'bloques': [self.block]}])
        texts.absorb(by_id, fichas, [{'id': self.book['id'], 'bloques': [self.block]}])
        self.assertEqual(fichas[self.book['id']]['clasificacion'], opinion)

    def test_the_block_cap_follows_the_modules_not_a_fixed_number(self):
        """Una novela con todos sus módulos permitidos llegó a rechazarse entera por un tope fijo de 5 bloques."""
        fake = [{'modulo': name, 'texto': 'x', 'evidencias': []} for name in texts.MODULES]
        _, errors = texts.validate_text(self.payload, {'id': self.book['id'], 'bloques': fake})
        self.assertNotIn('bloques: lista inválida', errors)
        _, errors = texts.validate_text(self.payload, {'id': self.book['id'], 'bloques': fake + fake[:1]})
        self.assertEqual(errors, ['bloques: lista inválida'])

    def test_affines_are_recognised_by_short_title_and_bring_their_names_and_numbers(self):
        p = {**self.payload, 'afines_ids': {'Diario de Greg 21 - Montando un pollo': 'greg', 'Alchemised (edición coleccionista limitada)': 'alc', 'Amor': 'amor'},
             'evidencias': {**self.payload['evidencias'], 'afines_catalogo': ['«Diario de Greg 21 - Montando un pollo», de Jeff Kinney: Greg vuelve al instituto.']}}
        self.assertEqual(texts.linked(p, 'Quien disfrutó de Diario de Greg 21 o de Alchemised encontrará aquí otro diario.'), ['greg', 'alc'])
        self.assertEqual(texts.linked(p, 'Un libro de humor.'), [])
        # 25/12: formas naturales, con mayúscula y palabra entera; nunca la que comparte con el propio título.
        corto = {'evidencias': {'titulo': 'Pokemon 20. Escarlata 03'}, 'afines_ids': {
            'Redes (Invisible 2)': 'redes', 'Pokemon 17. Diamante y perla 01': 'perla', 'Técnicas de conducción. SSC_B_1653. (Certificado)': 'tec'}}
        self.assertEqual(texts.linked(corto, 'Redes sigue a la misma pandilla.'), ['redes'])
        self.assertEqual(texts.linked(corto, 'Con Pokemon 17. Diamante y perla comparte dibujante.'), ['perla'])
        self.assertEqual(texts.linked(corto, 'Técnicas de conducción trata el manejo de turismos.'), ['tec'])
        self.assertEqual(texts.linked(corto, 'Habla de las redes sociales.'), [])
        self.assertEqual(texts.linked(corto, 'Pokemon vuelve con otra región.'), [])
        # 26/12: el nombre propio puede ir detrás del de la serie, o el número antes de los dos puntos.
        serie = {'evidencias': {'titulo': 'K-pop Academy, 6. La canción del mañana'}, 'afines_ids': {
            'K-pop Academy, 5. El espíritu del tigre: Libro 5 (LITERATURA INFANTIL)': 'tigre', 'Boruto: Two Blue Vortex nº 07: 7': 'boruto',
            'Los dragones de Caos: Edición especial limitada': 'caos', 'Lamu nº 08/17': 'lamu', 'Maison Ikkoku n? 06/10 (Seinen)': 'maison',
            'Lazos de fuego (Academia 2) Edición especial con cantos': 'lazos', 'Los caminantes nº 02/06 Necrópolis: 2': 'necro',
            'El "procedimiento" de verificación tributaria': 'proc', '¿Cómo abrazar un cactus? Parentalidad reflexiva': 'cactus'}}
        for cita, ids in (('Lamu se apoya en el caos.', ['lamu']), ('Maison Ikkoku ocurre en una pensión.', ['maison']),
                          ('Lazos de fuego sigue la saga.', ['lazos']), ('Necrópolis expandía la saga.', ['necro']),
                          ('El procedimiento de verificación tributaria mira a Venezuela.', ['proc']),
                          ('¿Cómo abrazar un cactus? trata de adolescentes.', ['cactus'])):
            self.assertEqual(texts.linked(serie, cita), ids, cita)
        manga = {'evidencias': {'titulo': 'Wandance nº 06: 6 (Manga Shonen)'}, 'afines_ids': {'Wandance nº 08': 'w8'}}
        self.assertTrue(texts.compara_tomos(manga, 'Wandance llega en su octava entrega a otra batalla.'))
        self.assertFalse(texts.compara_tomos(manga, 'Wandance trata de baile y tartamudez.'))
        self.assertEqual(texts.linked(serie, 'El espíritu del tigre es la entrega anterior.'), ['tigre'])
        self.assertEqual(texts.linked(serie, 'Boruto: Two Blue Vortex nº 07 continúa la trama.'), ['boruto'])
        self.assertEqual(texts.linked(serie, 'K-pop Academy sigue con otra canción.'), [])
        self.assertEqual(texts.linked(serie, 'Edición especial limitada con cantos tintados.'), [])
        block = {'modulo': 'lecturas_afines', 'evidencias': [self.genre],
                 'texto': 'Quien haya seguido Diario de Greg 21, de Jeff Kinney, encontrará aquí otro diario escolar con humor y torpezas cotidianas.'}
        self.assertEqual(texts.validate_block(p, block), [])

    def test_los_nombres_del_afin_nombrado_tienen_respaldo_en_su_sinopsis(self):
        """26/12: 279 de 420 devoluciones por «nombres sin respaldo» eran nombres de la sinopsis del afín nombrado."""
        base = {**self.payload, 'afines_ids': {'Noches Blancas (Clásicos)': 'noches', 'Gyo (Novela gráfica)': 'gyo'},
                'evidencias': {**self.payload['evidencias'], 'afines_catalogo': ['«Noches Blancas», de Dostoievski: Dos jóvenes se encuentran.']}}
        p = {**base, 'legado': {**self.payload['legado'], 'textos_afines': {
            'noches': 'Noches Blancas Fiódor Dostoievski Nástenka pasea cada noche por San Petersburgo.', 'gyo': 'Gyo Tadashi huye de Okinawa.'}}}
        bloque = {'modulo': 'lecturas_afines', 'evidencias': ['afines_catalogo'],
                  'texto': 'Quien haya leído Noches Blancas recordará los paseos de Nástenka por San Petersburgo; aquí el encuentro ocurre de día.'}
        self.assertEqual(texts.validate_block(p, bloque), [])
        self.assertTrue(any('nombres sin respaldo' in e for e in texts.validate_block(base, bloque)))
        ajeno = {**bloque, 'texto': bloque['texto'].replace('Nástenka', 'Tadashi')}  # de otro afín, que el texto no nombra
        self.assertEqual(texts.validate_block(p, ajeno), ['nombres sin respaldo: Tadashi'])
        self.assertEqual(texts.source_hash(p), texts.source_hash(base), 'la huella no cambia: nadie reescribe por esto')

    def test_cited_titles_neither_count_as_sentences_nor_as_copied_words(self):
        # 18/12: Copilot quedaba atrapado en correcciones por títulos de afines con puntos internos
        # o que aparecen en la sinopsis (otro volumen de la misma obra).
        afin = 'Traducción alemán-español. Aprendizaje activo de la traducción (4ª ed.). Guía didáctica: 2'
        ev = {**self.payload['evidencias'],
              'sinopsis_editorial': f'Segundo volumen de la serie; continúa {afin} con ejercicios nuevos.',
              'afines_catalogo': [f'«{afin}», de Varios: manual práctico.']}
        p = {**self.payload, 'afines_ids': {afin: 'trad2'}, 'evidencias': ev}
        block = {'modulo': 'lecturas_afines', 'evidencias': [self.genre],
                 'texto': f'Quien trabajó con {afin} encontrará aquí la misma práctica guiada. Sirve para el aula. Y para estudiar solo.'}
        self.assertEqual(texts.validate_block(p, block), [])
        largo = {**block, 'texto': block['texto'] + ' Una. Dos. Tres.'}
        self.assertIn('más de cuatro frases', texts.validate_block(p, largo))

    def test_words_inside_a_cited_title_are_not_opinions_or_tells(self):
        # 18/12: «ritmo» dentro del título de un afín contaba como valoración; ninguna corrección podía quitarlo
        # sin cambiar el título y la ficha se perdía tras tres turnos (Copilot, isbn-9791388381508).
        afin = '"Palabra silente": música, retórica y ritmo en la poesía de Luis Alberto de Cuenca: 185 (Iluminaciones)'
        ev = {**self.payload['evidencias'], 'afines_catalogo': [f'«{afin}», de Pablo Núñez Díaz: estudio.']}
        p = {**self.payload, 'afines_ids': {afin: 'palabra'}, 'evidencias': ev}
        block = {'modulo': 'lecturas_afines', 'evidencias': ['afines_catalogo'],
                 'texto': f'Comparte el interés por la creación literaria con {afin}, que estudia los recursos de la poesía.'}
        self.assertEqual(texts.validate_block(p, block), [])
        fuera = {**block, 'texto': block['texto'] + ' Tiene un ritmo ágil.'}
        self.assertIn('valoración: ritmo ágil', texts.validate_block(p, fuera))
        # 26/12: calificado o elogiado opina; como hecho del libro o de la lectura, no.
        for frase in ('Un caso sostiene el ritmo', 'con buen ritmo', 'a un ritmo muy rápido', 'ritmo de acción'):
            self.assertTrue(texts.OPINION.search(frase), frase)
        for frase in ('Conviene avanzar al ritmo del niño', 'reconocer el ritmo de los versos', 'La naturaleza marca el ritmo',
                      'con otro ritmo de lectura', 'los distintos ritmos de maduración'):
            self.assertFalse(texts.OPINION.search(frase), frase)

    def test_git_output_is_read_as_utf8_whatever_the_console_codepage(self):
        # Un trozo del catálogo troceado: lo que se prueba es la decodificación de la salida de git, no la forma.
        shard = texts.git('show', 'HEAD:data/reading-catalogue/libros/00.json', capture=True)
        self.assertTrue('ñ' in shard or 'á' in shard)

    def test_publish_stages_thousands_of_long_paths_without_hitting_the_command_line_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            texts.git('init', '-q', cwd=repo)
            paths = [f'recomendaciones/libros/{"una-ficha-con-un-titulo-muy-largo-" * 2}{i:04d}/index.html' for i in range(500)]
            for rel in paths:
                (repo / rel).parent.mkdir(parents=True)
                (repo / rel).write_text('x', encoding='utf-8')
            self.assertGreater(sum(len(p) + 1 for p in paths), 32767)
            texts.git_add(paths, cwd=repo)
            self.assertEqual(len(texts.git('diff', '--cached', '--name-only', cwd=repo, capture=True).splitlines()), len(paths))

    def test_generic_format_names_are_not_unbacked_entities(self):
        errors = self.check(texto='Propone una historia con un conflicto central claro; el ISBN identifica esta edición y existe versión Kindle aparte.')[1]
        self.assertFalse(any('nombres sin respaldo' in e for e in errors), errors)
        errors = self.check(texto='Propone una historia con un conflicto central claro que recuerda a Tolkien en su forma de construir el mundo.')[1]
        self.assertIn('encaje_documentado: nombres sin respaldo: Tolkien', errors)

    def test_rejects_meta_doubts_template_phrases_and_unlinked_comparisons(self):
        self.assertTrue(any('fuentes' in e for e in self.check(texto='Propone una historia de conflicto central, aunque la sinopsis no aclara del todo cómo termina el planteamiento.')[1]))
        self.assertTrue(any('fuentes' in e for e in self.check(texto='Propone una historia de conflicto central claro; la información disponible no detalla la edad exacta del protagonista.')[1]))
        self.assertTrue(any('muletilla' in e for e in self.check(texto='Propone, sin duda, una historia con un conflicto central claro y personajes obligados a arriesgar mucho.')[1]))
        unlinked = {**self.others[2], 'texto': 'Comparte terreno con otras historias del catálogo, aunque cada una plantea su conflicto desde un punto de partida distinto.'}
        blocks, errors = texts.validate_text(self.payload, {**self.good, 'bloques': [self.block, *self.others[:2], unlinked]})
        self.assertIn('lecturas_afines: no nombra ningún título de afines_catalogo', errors)
        self.assertIn('faltan módulos: lecturas_afines', errors)
        self.assertEqual(len(blocks), 3)

    def test_rejects_copy_opinion_and_unsupported_facts(self):
        copied = ' '.join(texts.words(self.payload['evidencias']['sinopsis_editorial'])[:texts.COPIA_SEGUIDA])
        self.assertTrue(any('copia' in e for e in self.check(texto='En resumen, la sinopsis dice esto: ' + copied + ', y nada más.')[1]))
        self.assertTrue(any('valoración' in e for e in self.check(texto='Una novela apasionante con un conflicto central claro y personajes que arriesgan.')[1]))
        self.assertTrue(any('cifras' in e for e in self.check(texto='Propone una historia ambientada en 1987 con un conflicto central claro y secretos.')[1]))
        self.assertTrue(any('nombres' in e for e in self.check(texto='Propone una historia como las de Zarathustrovski, con un conflicto central claro.')[1]))
        self.assertTrue(any('afirmaciones' in e for e in self.check(texto='Propone la historia ganadora del premio más reciente, con un conflicto central claro.')[1]))
        self.assertEqual(self.check(modulo='como_se_utiliza')[1], ['como_se_utiliza: módulo no permitido', 'faltan módulos: encaje_documentado'])
        self.assertEqual(self.check(evidencias=['traductor'])[1], ['encaje_documentado: evidencias inexistentes', 'faltan módulos: encaje_documentado'])

    def test_citing_a_long_title_or_author_is_not_copying(self):
        title = 'La ciencia del horneado (La ciencia de la cocina)'
        source = f'En {title}, Matt Adlard explica la química del horno paso a paso para cocineros caseros.'
        names = [title, 'Matt Adlard']
        cited = f'{title}, de Matt Adlard, interesa a quien quiere entender por qué falla un bizcocho.'
        self.assertFalse(texts.ngrams(cited, names=names) & texts.ngrams(source, names=names))
        self.assertTrue(texts.ngrams(cited) & texts.ngrams(source))
        copied = 'Aquí Matt Adlard explica la química del horno paso a paso para todos.'
        self.assertTrue(texts.ngrams(copied, names=names) & texts.ngrams(source, names=names))

    def test_threshold_and_no_abstention(self):
        only = {**self.block, 'evidencias': ['titulo']}
        blocks, errors = texts.validate_text(self.payload, {'id': self.book['id'], 'bloques': [only]})
        self.assertEqual(blocks, [])
        # 23/12: el contrato de calidad lo rechaza ya bloque a bloque (solo cita la ficha).
        self.assertTrue(errors[0].startswith('encaje_documentado: solo cita datos de ficha'), errors)
        # El umbral del lote sigue: dos bloques propios que solo citan la sinopsis son una sola evidencia.
        solo_sinopsis = [{**x, 'evidencias': ['sinopsis_editorial']} for x in (self.block, self.others[0])]
        blocks, errors = texts.validate_text(self.payload, {'id': self.book['id'], 'bloques': solo_sinopsis})
        self.assertEqual(blocks, [])
        self.assertIn('por debajo del umbral: solo datos básicos', errors)
        blocks, errors = texts.validate_text(self.payload, {'id': self.book['id'], 'bloques': [self.block]})
        self.assertEqual((blocks, errors[-1]), ([], 'menos de 2 bloques válidos'))
        blocks, errors = texts.validate_text(self.payload, {'id': self.book['id'], 'bloques': [], 'abstencion': 'SIN_APORTE_INCREMENTAL'})
        self.assertEqual(blocks, [])
        self.assertIn('no se admite abstenerse', errors[0])

    def test_consult_failures_wait_and_never_spend_attempts(self):
        from types import SimpleNamespace
        from unittest import mock
        QuietHoursError = type('QuietHoursError', (RuntimeError,), {})
        state, waits = {}, []
        args = SimpleNamespace(port=0, wait_min=1)
        for exc, expected in ((QuietHoursError('descanso'), 3600), (OSError('cdp'), 60)):
            with mock.patch.object(texts, 'converse', side_effect=exc), mock.patch.object(texts.time, 'sleep', waits.append),                     mock.patch.dict('sys.modules', {'quiet_hours': SimpleNamespace(seconds_until_active=lambda: 3600)}):
                self.assertIsNone(texts.consult_batch([self.payload], state, args))
            self.assertEqual(waits[-1], expected)
        self.assertEqual(state, {})

    def test_failed_batch_logs_the_error_message_not_only_its_type(self):
        """08/12: Groq devolvía 413 (lote demasiado grande) y el log solo decía «RuntimeError»."""
        import io
        from contextlib import redirect_stdout
        from types import SimpleNamespace
        from unittest import mock
        out = io.StringIO()
        with mock.patch.object(texts, 'converse', side_effect=RuntimeError('groq HTTP 413: Request too large')), \
                mock.patch.object(texts.time, 'sleep', lambda _s: None), redirect_stdout(out):
            self.assertIsNone(texts.consult_batch([self.payload], {}, SimpleNamespace(port=0, wait_min=1)))
        self.assertIn('HTTP 413: Request too large', out.getvalue())

    def test_bad_key_or_model_stops_the_loop_instead_of_parking_batches(self):
        """08/12: un modelo retirado de Groq daba 404 y el bucle apartaba un lote por minuto toda la noche."""
        from types import SimpleNamespace
        from unittest import mock
        ErrorConfiguracion = type('ErrorConfiguracion', (RuntimeError,), {})
        with mock.patch.object(texts, 'converse', side_effect=ErrorConfiguracion('groq HTTP 404: model_not_found')), \
                mock.patch.object(texts.time, 'sleep', lambda _s: None), self.assertRaises(ErrorConfiguracion):
            texts.consult_batch([self.payload], {}, SimpleNamespace(port=0, wait_min=1))

    def test_login_required_waits_without_parking_the_batch(self):
        """03/12: sin sesión de ChatGPT se apartaron todos los lotes de la noche; ahora se espera y no se aparta."""
        from types import SimpleNamespace
        from unittest import mock
        ChatGPTLoginRequired = type('ChatGPTLoginRequired', (RuntimeError,), {})
        state, waits = {}, []
        args = SimpleNamespace(port=0, wait_min=1)
        with mock.patch.object(texts, 'converse', side_effect=ChatGPTLoginRequired('sesión')),                 mock.patch.object(texts.time, 'sleep', waits.append):
            self.assertIs(texts.consult_batch([self.payload], state, args), texts.SIN_SESION)
        self.assertEqual((waits, state), ([texts.LOGIN_WAIT], {}))

    def test_chat_without_session_alerts_by_ntfy_with_its_port(self):
        """19/12: Copilot 9264/9266 en PingID 4 h sin aviso; cualquier chat sin sesión avisa (con puerto)."""
        from types import SimpleNamespace
        from unittest import mock
        import meta_web
        SinSesion = type('SinSesion', (RuntimeError,), {'segundos': 300})
        args = SimpleNamespace(port=9264, wait_min=1)

        def converse(*_a, **_k):
            args.origen_lote = 'copilot-web'
            raise SinSesion('Copilot no volvió a entrar')
        with mock.patch.object(texts, 'converse', side_effect=converse), \
                mock.patch.object(texts.time, 'sleep', lambda s: None), \
                mock.patch.object(meta_web, 'avisar_login', return_value=True) as avisar:
            self.assertIs(texts.consult_batch([self.payload], {}, args), texts.SIN_SESION)
            avisar.assert_called_once_with(9264, nombre='Copilot')
            avisar.reset_mock()
            args.port = 0  # sin Edge (pruebas, API): no hay a dónde entrar
            texts.consult_batch([self.payload], {}, args)
            avisar.assert_not_called()
            boom = mock.patch.object(meta_web, 'avisar_login', side_effect=OSError('sin red'))
        with mock.patch.object(texts, 'converse', side_effect=converse), boom, \
                mock.patch.object(texts.time, 'sleep', lambda s: None):
            args.port = 9266
            self.assertIs(texts.consult_batch([self.payload], {}, args), texts.SIN_SESION)

    def test_meta_without_session_retries_in_minutes_not_half_an_hour(self):
        """11/12: sin sesión de Meta AI, David entra en la pestaña que queda abierta; el bucle debe notarlo pronto."""
        from types import SimpleNamespace
        from unittest import mock
        SinSesion = type('SinSesion', (RuntimeError,), {'segundos': 300})
        state, waits = {}, []
        with mock.patch.object(texts, 'converse', side_effect=SinSesion('Meta AI sin sesión')),                 mock.patch.object(texts.time, 'sleep', waits.append):
            self.assertIs(texts.consult_batch([self.payload], state, SimpleNamespace(port=0, wait_min=1)), texts.SIN_SESION)
        self.assertEqual((waits, state), ([300], {}))

    def test_quota_exhausted_sleeps_what_the_service_says_without_parking_the_batch(self):
        """09/12: Perplexity sin cupo gratuito apartó lote tras lote; el cupo no es culpa de los libros."""
        from types import SimpleNamespace
        from unittest import mock
        SinCupo = type('SinCupo', (RuntimeError,), {'__init__': lambda self, s, m: (RuntimeError.__init__(self, m),
                                                                                    setattr(self, 'segundos', s))[0]})
        state, waits = {}, []
        with mock.patch.object(texts, 'converse', side_effect=SinCupo(10800, 'límite')), \
                mock.patch.object(texts.time, 'sleep', waits.append):
            self.assertIs(texts.consult_batch([self.payload], state, SimpleNamespace(port=0, wait_min=1)),
                          texts.SIN_SESION)
        self.assertEqual((waits, state), ([10800], {}))

    def test_web_texts_run_through_the_night_unlike_social_networks(self):
        from types import SimpleNamespace
        from unittest import mock
        seen = {}
        with mock.patch.dict('sys.modules', {'chatgpt_consult': SimpleNamespace()}), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('RRSS_NIGHT_OK', None)
            texts.rrss()
            seen['night'] = os.environ.get('RRSS_NIGHT_OK')
        self.assertEqual(seen['night'], '1')

    def test_publication_runs_once_at_its_hour_without_stopping_the_loop(self):
        from datetime import datetime
        from types import SimpleNamespace
        args = SimpleNamespace(publish_at=[21], publish_every=25)
        at = datetime(2026, 11, 3, 21, 5)
        self.assertTrue(texts.publish_due(args, at, ''))
        self.assertFalse(texts.publish_due(args, at, '2026-11-03 21'))
        self.assertFalse(texts.publish_due(args, datetime(2026, 11, 3, 10), '2026-11-02 21'))

    def test_a_missed_fixed_hour_is_published_when_the_loop_comes_back(self):
        """24/12: colgado antes de las 21 h (22/12) o arrancado a las 22:35 (23/12): dos noches sin publicar textos."""
        from datetime import datetime
        from types import SimpleNamespace
        args = SimpleNamespace(publish_at=[21], publish_every=25)
        self.assertTrue(texts.publish_due(args, datetime(2026, 12, 23, 22, 35), '2026-12-21 21'))
        self.assertTrue(texts.publish_due(args, datetime(2026, 12, 24, 0, 35), '2026-12-22 21'))  # la de ayer
        self.assertFalse(texts.publish_due(args, datetime(2026, 12, 24, 0, 35), '2026-12-23 22'))  # ya recuperada
        self.assertFalse(texts.publish_due(args, datetime(2026, 12, 24, 20, 59), '2026-12-23 22'))
        self.assertTrue(texts.publish_due(args, datetime(2026, 12, 24, 21, 0), '2026-12-23 22'))
        self.assertEqual(texts.hora_fija_vigente([9, 21], datetime(2026, 12, 24, 10, 0)), '2026-12-24 09')
        self.assertEqual(texts.hora_fija_vigente([9, 21], datetime(2026, 12, 24, 8, 0)), '2026-12-23 21')

    def test_publication_state_survives_the_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = texts.publicacion_path(Path(tmp) / 'state.json')
            self.assertEqual(path.name, 'state.publicacion.json')
            self.assertEqual(texts.leer_publicacion(path), ('', 0))
            texts.guardar_publicacion(path, '2026-12-21 21', 37)
            self.assertEqual(texts.leer_publicacion(path), ('2026-12-21 21', 37))
            path.write_text('[roto', encoding='utf-8')
            self.assertEqual(texts.leer_publicacion(path), ('', 0))

    def test_publication_deferred_by_a_catalogue_load_retries_within_the_hour_and_keeps_its_texts(self):
        """27/11: aplazada a las 21 h por una carga en CI esperaba al día siguiente (#1562 roja desde el 24/11)."""
        from datetime import datetime
        from types import SimpleNamespace
        args = SimpleNamespace(publish_at=[21], publish_every=25)
        back, retry_at = texts.after_publish(texts.PUBLISH_DEFERRED, 7, 1000)
        self.assertEqual((back, retry_at), (7, 1000 + texts.PUBLISH_RETRY))
        at = datetime(2026, 11, 26, 21, 40)
        self.assertFalse(texts.publish_now(args, at, '2026-11-26 21', back, retry_at, 1000 + 60))
        self.assertTrue(texts.publish_now(args, datetime(2026, 11, 26, 23, 0), '2026-11-26 21', back, retry_at, retry_at))
        self.assertEqual(texts.after_publish(1, 7, 1000), (7, 0))  # fallida: los textos siguen pendientes
        self.assertEqual(texts.after_publish(0, 7, 1000), (0, 0))
        self.assertFalse(texts.publish_now(args, at, '', 0, 0, 0))
        self.assertTrue(texts.publish_now(args, datetime(2026, 11, 27, 21, 1), '2026-11-26 21', 7, 0, 0))

    def test_publish_command_exits_75_when_a_catalogue_load_is_in_ci(self):
        from types import SimpleNamespace
        publisher = SimpleNamespace(publication=SimpleNamespace(gh=lambda *a: '[]'))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            out.mkdir()
            (out / 'x.json').write_text('{}', encoding='utf-8')
            with mock.patch.object(texts.gh_listas, 'lista', return_value=[{'headRefName': 'automation/reading-catalogue-2026-11-26-1',
                                                                          'createdAt': '2099-01-01T00:00:00Z'}]), \
                    mock.patch.object(texts, 'catalogue_in_ci', return_value='automation/reading-catalogue-2026-11-26-1'):
                self.assertEqual(texts._publish_once(out, publisher), texts.DEFERRED)

    def test_same_chat_repairs_failing_blocks_then_improves_short_ones(self):
        wrong = {**self.others[2], 'texto': self.others[2]['texto'] + ' Se publicó en 1987.'}
        first = {'id': self.book['id'], 'bloques': [self.block, self.others[0], self.others[1], wrong]}
        fixed = {'id': self.book['id'], 'bloques': [self.others[2]]}
        longer = {**self.others[1], 'texto': self.others[1]['texto'] + ' En tapa blanda pesa menos y se lleva mejor de viaje; en Kindle se ajusta la letra.'}
        longer0 = {**self.others[0], 'texto': self.others[0]['texto'] + ' Añade el dato que falta para decidir entre formatos.'}
        answers = iter([first, fixed, {'id': self.book['id'], 'bloques': [longer]}, {'id': self.book['id'], 'bloques': [longer0]}])
        sent = []

        def send(question, port, wait_min, follow_up):
            n, message = 0, question
            while message:
                sent.append(message)
                n += 1
                message = follow_up('```json\n' + json.dumps({'fichas': [next(answers)]}, ensure_ascii=False) + '\n```', n)

        with mock.patch.object(texts, 'SHORT_BLOCK', len(self.others[1]['texto']) + 1):
            fichas = texts.converse([self.payload], {}, 0, 1, send=send)
        self.assertIn('cifras sin respaldo: 1987', sent[1])
        self.assertIn('cada cifra', sent[1])
        self.assertIn('escuetos', sent[2])
        self.assertEqual(len(sent), 3)  # 25/12: una sola pasada de mejora (IMPROVE_PASSES)
        blocks, errors = texts.validate_text(self.payload, fichas[0])
        self.assertEqual(errors, [])
        self.assertEqual(next(x for x in blocks if x['modulo'] == self.third)['texto'], longer['texto'])
        self.assertNotIn('1987', ' '.join(x['texto'] for x in blocks))

    def test_para_quien_nombra_al_lector_y_nada_abre_con_las_paginas(self):
        mal = ('De 9 a 12 años, Laura Moreno pasa de fan número uno a encargada de salvar el reino.',
               'Olga, Belén y Ana cruzan sus vidas buscando amor y estabilidad.')
        bien = ('A partir de 9 años, los lectores que sueñan con el escenario acompañan a Laura.',
                'Interesa a estudiosos del último Lorca.', 'Con 9 años ya la disfruta quien sigue a Crowlyn.')
        self.assertFalse([t for t in mal if texts.NOMBRA_LECTOR.search(t)])
        self.assertEqual([t for t in bien if texts.NOMBRA_LECTOR.search(t)], list(bien))
        for t in ('Trescientas ochenta y cuatro páginas articulan un policíaco.', '140 páginas abren la serie.', 'Ciento veintiocho páginas de Mafalda.',
                  'Las 1.200 páginas recorren un siglo.', 'Setenta páginas de recetas.'):
            self.assertTrue(texts.abre_con_paginas(t), t)
        for t in ('En 24 páginas, un oso aprende a dormir.', 'Dos hermanas llenan páginas de un diario.', 'La guerra ocupa sus páginas.'):
            self.assertFalse(texts.abre_con_paginas(t), t)

    def test_varios_lotes_en_la_misma_conversacion(self):
        ficha = {'id': self.book['id'], 'bloques': [self.block, *self.others]}
        sent, guardadas, chats = [], [], []

        def send(question, port, wait_min, follow_up):
            chats.append(1)
            n, message = 0, question
            while message:
                sent.append(message)
                n += 1
                message = follow_up('```json\n' + json.dumps({'fichas': [ficha]}, ensure_ascii=False) + '\n```', n)

        def siguiente(fichas):
            guardadas.append([f['id'] for f in fichas])
            return [self.payload] if len(guardadas) < 3 else None

        with mock.patch.object(texts, 'SHORT_BLOCK', 0):
            self.assertEqual(texts.converse([self.payload], {}, 0, 1, send=send, siguiente=siguiente), [])
        self.assertEqual((len(chats), guardadas), (1, [[self.book['id']]] * 3))
        self.assertIn('Cómo se escribe:', sent[0])
        for otro in sent[1:]:  # las reglas van una vez
            self.assertTrue(otro.startswith('Siguiente lote'))
            self.assertNotIn('Cómo se escribe:', otro)
            self.assertIn('- para_quien: ', otro)  # qué responde cada bloque sí se recuerda
            self.assertIn(self.book['id'], otro)

    def test_el_encargo_no_repite_ni_manda_lo_que_no_se_usa(self):
        completa = 'La capitana Inés cruza el estrecho para buscar a su hermano perdido en la guerra del norte y encuentra otra cosa.'
        p = {**self.payload, 'evidencias': {**self.payload['evidencias'], 'isbn13': '9780000000002', 'sinopsis_editorial':
             completa + '\n\nLa capitana Inés cruza el estrecho para buscar a su hermano perdido en la guerra…\n\n'
             'X, de Y. Edición de Z en castellano, en tapa blanda. Consta de 112 páginas. Publicación editorial: 2 de enero de 2026.'}}
        fila = texts.fila_para_ia(p)
        self.assertEqual(fila['evidencias']['sinopsis_editorial'], completa)
        self.assertNotIn('isbn13', fila['evidencias'])
        self.assertTrue(all(isinstance(m, str) for m in fila['modulos_permitidos']))
        self.assertLessEqual(len(fila['evidencias'].get('afines_catalogo', [])), texts.AFINES_PARA_IA)
        self.assertEqual(texts.source_hash(p), texts.source_hash({**p}))

    def test_la_plantilla_explica_cada_modulo_y_no_pide_lo_que_el_control_rechaza(self):
        plantilla = texts.PROMPT.read_text(encoding='utf-8')
        for modulo in set(texts.MODULES) - texts.RETIRED_MODULES:
            self.assertIn(f'- {modulo}: ', plantilla)
        # 25/12: pedía «el título lo identifica como el n.º X» y el control lo devolvía (140 veces en 150 correcciones).
        for linea in plantilla.splitlines():
            if linea.startswith('Frase permitida'):
                self.assertIsNone(texts.inferencia(linea))
        self.assertNotIn('escribe «el título', plantilla)
        self.assertNotIn('con quién no encaja', ' '.join(n for _f, n, _c in texts.MODULES.values()))

    def test_la_copia_dice_que_frase_y_las_consecuencias_no_hacen_ruido(self):
        origen = 'uno dos tres cuatro cinco seis siete ocho nueve diez once doce'
        p = {**self.payload, 'evidencias': {**self.payload['evidencias'], 'sinopsis_editorial': origen + ' ' + CLAIM_FREE_SYNOPSIS}}
        x = {'modulo': 'para_quien', 'evidencias': ['sinopsis_editorial'], 'texto': 'Aquí va ' + origen + ' y después otra cosa para que tenga la longitud que hace falta.'}
        self.assertTrue(any('«uno dos tres' in e for e in texts.validate_block(p, x)), texts.validate_block(p, x))
        self.assertEqual(texts.motivos_utiles(['para_quien: copia', 'faltan módulos: lecturas_afines, para_quien', 'menos de 2 bloques válidos']),
                         ['para_quien: copia', 'faltan módulos: lecturas_afines'])
        self.assertEqual(texts.motivos_utiles(['menos de 2 bloques válidos']), ['menos de 2 bloques válidos'])

    def test_se_cita_solo_lo_que_se_uso_y_nada_inventado(self):
        p = {'evidencias': {'titulo': 'T', 'sinopsis_editorial': 'Trata de barcos.', 'traduccion': 'Traducción de Marta Rebón', 'numero_paginas': 320}}
        x = {'texto': 'La traducción es de Marta Rebón y son 320 páginas de Conrad.', 'evidencias': ['sinopsis_editorial']}
        texts.citar_lo_usado(p, x)
        self.assertEqual(x['evidencias'], ['sinopsis_editorial', 'traduccion', 'numero_paginas'])  # «Conrad» sigue sin respaldo

    def test_un_lote_grande_acaba_con_el_repaso_de_lo_que_mas_se_devuelve(self):
        lote = texts.build_prompt([self.payload] * 6)
        final = lote[lote.rindex('Antes de responder'):]
        self.assertGreater(lote.rindex('Antes de responder'), lote.rindex(self.book['id']))
        for clave in ('sinopsis_editorial', 'afines_catalogo', str(texts.COPY_WORDS)):
            self.assertIn(clave, final)
        self.assertNotIn('Antes de responder, repasa', texts.build_prompt([self.payload]))

    def test_una_correccion_que_no_cambia_nada_no_se_repite(self):
        wrong = {**self.others[2], 'texto': self.others[2]['texto'] + ' Se publicó en 1987.'}
        first = {'id': self.book['id'], 'bloques': [self.block, self.others[0], self.others[1], wrong]}
        sent = []

        def send(question, port, wait_min, follow_up):
            n, message = 0, question
            while message:
                sent.append(message)
                n += 1
                message = follow_up('```json\n' + json.dumps({'fichas': [first]}, ensure_ascii=False) + '\n```', n)

        with mock.patch.object(texts, 'SHORT_BLOCK', 0):
            fichas = texts.converse([self.payload], {}, 0, 1, send=send)
        self.assertEqual(len(sent), 2)  # la consulta y una sola corrección
        self.assertEqual([f['id'] for f in fichas], [self.book['id']])

    def test_a_failed_repair_turn_keeps_the_fichas_already_received(self):
        wrong = {**self.others[2], 'texto': self.others[2]['texto'] + ' Se publicó en 1987.'}
        first = {'id': self.book['id'], 'bloques': [self.block, self.others[0], self.others[1], wrong]}

        def send(question, port, wait_min, follow_up):
            self.assertTrue(follow_up('```json\n' + json.dumps({'fichas': [first]}, ensure_ascii=False) + '\n```', 1))
            raise TimeoutError('el chat no terminó la respuesta en el plazo del turno')

        fichas = texts.converse([self.payload], {}, 0, 1, send=send)
        self.assertEqual([f['id'] for f in fichas], [self.book['id']])

        def nada(question, port, wait_min, follow_up):
            raise TimeoutError('sin respuesta')

        with self.assertRaises(TimeoutError):
            texts.converse([self.payload], {}, 0, 1, send=nada)

    def test_second_opinion_is_recorded_and_never_changes_the_text_or_its_hash(self):
        import tempfile
        mine = self.payload['clasificacion_actual']
        before = texts.source_hash(self.payload)
        self.assertEqual(before, texts.source_hash({**self.payload, 'clasificacion_actual': {'generos': ['Otro'], 'publico': 'infantil'}}))
        prompt = texts.build_prompt([self.payload])
        self.assertIn('clasificacion_actual', prompt)
        self.assertNotIn('{{GENEROS}}', prompt)
        agree = {'genero': mine['generos'][0] if mine['generos'] else 'Otro', 'publico': mine['publico'], 'motivo': ''}
        record, why = texts.compare_classification(self.payload, agree)
        self.assertIsNone(why)
        self.assertEqual(record['coincide'], bool(mine['generos']) and mine['publico'] in texts.PUBLICOS)
        other_public = next(x for x in texts.PUBLICOS if x != mine['publico'])
        record, why = texts.compare_classification(self.payload, {**agree, 'publico': other_public})
        self.assertEqual(why, 'no coincide y falta el motivo')
        record, why = texts.compare_classification(
            self.payload, {**agree, 'publico': other_public, 'motivo': 'La sinopsis habla de escenas explícitas y de adultos.'})
        self.assertFalse(record['coincide'])
        self.assertEqual(texts.compare_classification(self.payload, {'genero': 'Inventado', 'publico': 'adultos'})[1], 'género fuera de la lista')
        self.assertEqual(texts.compare_classification(self.payload, {'genero': 'Fantasía', 'publico': 'veteranos'})[1], 'público fuera de la lista')
        # Temporadas (21/12): opcionales; las de fuera de lista se ignoran sin tumbar la opinión; sin campo, sin clave.
        self.assertIn('"halloween":', prompt)
        self.assertNotIn('{{TEMPORADAS}}', prompt)
        self.assertNotIn('{{TONOS}}', prompt)
        self.assertNotIn('temporadas_gpt', texts.compare_classification(self.payload, agree)[0])
        record, why = texts.compare_classification(self.payload, {**agree, 'temporadas': ['Navidad', 'Carnaval']})
        self.assertIsNone(why)
        self.assertEqual(record['temporadas_gpt'], ['navidad'])
        with tempfile.TemporaryDirectory() as tmp:
            out, state = Path(tmp), {}
            row = {**self.good, 'clasificacion': {**agree, 'publico': other_public, 'motivo': 'La sinopsis habla de escenas explícitas y de adultos.'}}
            self.assertEqual(texts.save_results([self.payload], [row], state, out), (1, 0))
            opinions = texts.read_json(out / 'clasificacion.opiniones')
            self.assertFalse(opinions[self.book['id']]['coincide'])
            self.assertEqual([f.name for f in out.glob('*.json')], [self.book['id'] + '.json'])
            # Sin el campo, el texto se guarda igual y no se inventa una opinión.
            self.assertEqual(texts.save_results([self.payload], [self.good], {}, Path(tmp) / 'otro') if (Path(tmp) / 'otro').mkdir() is None else None, (1, 0))
            self.assertFalse((Path(tmp) / 'otro' / 'clasificacion.opiniones').exists())

    def test_rejection_reasons_go_back_into_the_next_prompt_and_worse_repairs_never_replace(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            out, state = Path(tmp), {}
            weak = {**self.good, 'bloques': [self.block, *self.others[:2]]}
            self.assertEqual(texts.save_results([self.payload], [weak], state, out), (1, 0))
            self.assertIn(self.book['id'], [b['id'] for b in texts.pending(self.data, out, state, only={self.book['id']})])
            prompt = texts.build_prompt([self.payload], state)
            self.assertIn('faltan módulos: lecturas_afines', prompt)
            self.assertNotIn('afines_ids', prompt)
            self.assertEqual(texts.save_results([self.payload], [{**self.good, 'bloques': [self.block, self.others[0]]}], state, out), (0, 1))
            self.assertEqual(len(texts.read_json(out / (self.book['id'] + '.json'))['bloques']), 3)
            self.assertEqual(texts.save_results([self.payload], [self.good], state, out), (1, 0))
            self.assertNotIn(self.book['id'], [b['id'] for b in texts.pending(self.data, out, state, only={self.book['id']})])
            state[self.book['id']]['intentos'] = texts.MAX_ATTEMPTS
            (out / (self.book['id'] + '.json')).unlink()
            self.assertNotIn(self.book['id'], [b['id'] for b in texts.pending(self.data, out, state, only={self.book['id']})])

    def test_the_hash_is_the_same_without_looking_for_affines(self):
        """24/12: buscar los afines de 28.000 libros era el 97 % del cálculo de pendientes y la huella no los mira."""
        with mock.patch.object(texts, 'affine_books', side_effect=AssertionError('no se buscan')):
            light = {b['id']: texts.source_hash(type(self).real_payload(self.data, b, False)) for b in self.sample[:60]}
        self.assertEqual(light, {b['id']: texts.source_hash(texts.payload(self.data, b)) for b in self.sample[:60]})

    def test_pending_does_not_validate_a_text_that_will_be_rewritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'x.json'
            texts.write_json(path, {'version': texts.VERSION, 'fuente_hash': 'otra', 'bloques': [self.block]})
            summary = texts.saved_summary(path, lambda: self.fail('pidió los afines'), 'nueva')
            self.assertEqual((summary['fuente_hash'], summary['stale']), ('otra', []))

    def test_pending_reuses_the_disk_cache_and_only_recomputes_what_changed(self):
        """18/12: cada carril pagaba ~13 min de payloads al arrancar cada hora; con la caché en out solo cuenta lo nuevo."""
        import tempfile
        ids = {self.book['id']}
        with tempfile.TemporaryDirectory() as tmp:
            out, calls = Path(tmp), []
            real = texts.payload

            def counted(data, b, **kw):
                calls.append(b['id'])
                return real(data, b, **kw)
            with mock.patch.object(texts, 'payload', counted):
                first = [b['id'] for b in texts.pending(self.data, out, {}, only=ids)]
                self.assertTrue(calls)
                self.assertTrue(texts.pending_path(out, texts.PENDING_CACHE, texts.pending_key(self.data)).is_file())
                calls.clear()
                self.assertEqual([b['id'] for b in texts.pending(self.data, out, {}, only=ids)], first)
                self.assertEqual(calls, [])  # misma caché: ni afines ni validador
                # Un texto guardado nuevo sí se vuelve a mirar, y solo ese libro.
                self.assertEqual(texts.save_results([self.payload], [self.good], {}, out), (1, 0))
                calls.clear()
                self.assertNotIn(self.book['id'], [b['id'] for b in texts.pending(self.data, out, {}, only=ids)])
                self.assertEqual(calls, [self.book['id']])
                # Otro catálogo (la carga de la noche) invalida la caché entera.
                other = copy.deepcopy(self.data)
                other['schema_version'] = str(other.get('schema_version')) + '-otra'
                calls.clear()
                texts.pending(other, out, {}, only=ids)
                self.assertTrue(calls)

    def test_a_new_catalogue_inherits_the_texts_already_validated(self):
        """30/12: cambiar un libro obligaba a validar otra vez los 48.000 textos vigentes (90 min de CPU por pasada)."""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(texts, 'published', lambda data: [self.book]):
            out, completos = Path(tmp), []
            self.assertEqual(texts.save_results([self.payload], [self.good], {}, out), (1, 0))
            real = texts.saved_summary

            def contado(path, p, h):
                return real(path, lambda: completos.append(h) or p(), h)

            def otro(n):
                data = copy.copy(self.data)
                data['schema_version'] = f'otra-{n}'
                return data
            with mock.patch.object(texts, 'saved_summary', contado):
                self.assertEqual(texts.pending(self.data, out, {}), [])
                self.assertEqual(len(completos), 1)
                self.assertEqual(texts.pending(otro(1), out, {}), [])
                self.assertEqual(len(completos), 1)          # otro catálogo: ni afines ni validador
                os.utime(out / (self.book['id'] + '.json'), ns=(10**18, 10**18))
                texts.pending(otro(2), out, {})
                self.assertEqual(len(completos), 2)          # el fichero cambió: se mira
                with mock.patch.object(texts, 'CODIGO_AL_ARRANCAR', [b'otro']):
                    texts.pending(otro(3), out, {})
                self.assertEqual(len(completos), 3)          # el validador cambió: se mira
                with mock.patch.object(texts, 'caduca_heredado', lambda *_: True):
                    texts.pending(otro(4), out, {})
                self.assertEqual(len(completos), 4)          # caducó: los afines pueden ser otros

    def test_inherited_texts_expire_in_turns_and_never_the_ones_to_fix(self):
        hoy = date(2026, 12, 30)
        dias = {next(d for d in range(20) if texts.caduca_heredado(f'l{i}', (hoy - timedelta(days=d)).isoformat(), hoy))
                for i in range(200)}
        self.assertEqual(dias, set(range(7, 14)))
        self.assertTrue(texts.caduca_heredado('l1', None, hoy))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(texts, 'caduca_heredado', lambda *_: False):
            x = {'stale': [], 'stamp': [1, 1], 'visto': hoy.isoformat()}
            texts.write_pending_cache(Path(tmp), 'a', {}, {'bien': x, 'mal': {**x, 'stale': ['error']}}, False)
            self.assertEqual(set(texts.guardados_heredados(Path(tmp), 'b')), {'bien'})

    def test_pending_waits_for_the_lane_that_is_computing_instead_of_repeating_it(self):
        """18/12: tres carriles recalculaban a la vez los mismos payloads tras cada despliegue (~11 min de CPU cada uno)."""
        import threading
        import time
        with tempfile.TemporaryDirectory() as tmp:
            out, calls = Path(tmp), []
            real = texts.payload

            def counted(data, b, **kw):
                calls.append(b['id'])
                return real(data, b, **kw)
            one = mock.patch.object(texts, 'published', lambda data: [self.book])  # un libro basta; el catálogo, minutos
            one.start()
            self.addCleanup(one.stop)
            expected = [b['id'] for b in texts.pending(self.data, out, {})]
            cache = texts.pending_path(out, texts.PENDING_CACHE, texts.pending_key(self.data)).read_bytes()
            texts.pending_path(out, texts.PENDING_CACHE, texts.pending_key(self.data)).unlink()
            lock = texts.pending_path(out, texts.PENDING_LOCK, texts.pending_key(self.data))
            lock.write_text('otro carril', encoding='utf-8')

            def other_lane_finishes():
                time.sleep(0.3)
                texts.pending_path(out, texts.PENDING_CACHE, texts.pending_key(self.data)).write_bytes(cache)
                lock.unlink()
            worker = threading.Thread(target=other_lane_finishes)
            with mock.patch.object(texts, 'payload', counted), mock.patch.object(texts, 'PENDING_LOCK_POLL_S', 0.05):
                worker.start()
                self.assertEqual([b['id'] for b in texts.pending(self.data, out, {})], expected)
            worker.join()
            self.assertEqual(calls, [])       # ni un payload: usó lo que calculó el otro
            self.assertFalse(lock.exists())

    def test_pending_cache_is_per_key_and_a_partial_one_does_not_count_as_complete(self):
        """18/12: bucles con código distinto se pisaban un único fichero y recalculaban todo en cada arranque."""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            other = copy.deepcopy(self.data)
            other['schema_version'] = str(other.get('schema_version')) + '-otra'
            ka, kb = texts.pending_key(self.data), texts.pending_key(other)
            with mock.patch.object(texts, 'published', lambda data: [self.book]):
                texts.pending(self.data, out, {}, only={self.book['id']})
                self.assertFalse(texts.load_pending_cache(out, ka)[2])   # parcial: la pasada completa tomará el cerrojo
                texts.pending(self.data, out, {})
                texts.pending(other, out, {})
            self.assertTrue(texts.load_pending_cache(out, ka)[2])        # la otra clave no la borró
            self.assertTrue(texts.load_pending_cache(out, kb)[2])
            for n in range(texts.PENDING_KEEP + 2):
                texts.write_pending_cache(out, f'k{n}', {}, {}, True)
            self.assertEqual(len(list((out / '.cache').glob('pendientes-*.json'))), texts.PENDING_KEEP)

    def test_pending_takes_over_a_lock_left_by_a_dead_lane(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            lock = texts.pending_path(out, texts.PENDING_LOCK, texts.pending_key(self.data))
            lock.parent.mkdir(parents=True)
            lock.write_text('carril muerto', encoding='utf-8')
            old = lock.stat().st_mtime - texts.PENDING_LOCK_STALE_S - 5
            os.utime(lock, (old, old))
            with mock.patch.object(texts, 'published', lambda data: [self.book]):
                self.assertIsNotNone(texts.pending(self.data, out, {}))
            self.assertTrue(texts.pending_path(out, texts.PENDING_CACHE, texts.pending_key(self.data)).is_file())
            self.assertFalse(lock.exists())   # lo soltó al terminar

    def test_catalogue_taxonomy_is_rejected_and_stale_saved_blocks_are_repaired(self):
        """«Comparte las categorías X» describe el menú de la web: el validador lo rechaza, también en lo ya guardado."""
        import tempfile
        taxonomy = {**self.others[2], 'texto': f'{self.affine} comparte las categorías Aventuras e Infancia con este volumen, aunque cambia de tono.'}
        errors = texts.validate_block(self.payload, taxonomy)
        self.assertTrue(any('categorías del catálogo' in e for e in errors), errors)
        with tempfile.TemporaryDirectory() as tmp:
            out, state = Path(tmp), {}
            old = {'id': self.book['id'], 'familia': self.payload['familia'], 'bloques': [self.block, *self.others[:2], taxonomy],
                   'descartados': [], 'version': texts.VERSION, 'fuente_hash': texts.source_hash(self.payload)}
            texts.write_json(out / (self.book['id'] + '.json'), old)
            self.assertIn(self.book['id'], [b['id'] for b in texts.pending(self.data, out, state, only={self.book['id']})])
            self.assertIn('lecturas_afines: nombra las categorías', texts.build_prompt([self.payload], state))
            # La reparación trae solo el módulo afectado y se combina con los bloques válidos ya guardados.
            repair = {'id': self.book['id'], 'bloques': [self.block, self.others[2]]}
            self.assertEqual(texts.save_results([self.payload], [repair], state, out), (1, 0))
            saved = texts.read_json(out / (self.book['id'] + '.json'))
            self.assertEqual(sorted(x['modulo'] for x in saved['bloques']),
                             sorted(['encaje_documentado', 'lecturas_afines', 'para_quien', self.third]))
            self.assertNotIn('categorías', json.dumps(saved, ensure_ascii=False))

    def test_affines_keep_one_edition_per_work_and_skip_the_book_itself(self):
        """Cinco ediciones de «1984» ocupaban los cinco afines: el modelo no tenía con qué comparar y el lote se
        rechazaba por no nombrar ningún afín (18/12). Otra edición del propio libro tampoco es un afín."""
        ediciones = [{'titulo': t, 'autores': a} for t, a in [
            ('1984 (Vintage)', ['George Orwell']), ('1984 (novela gráfica)', ['George Orwell', 'Fido Nesti']),
            ('Rebelión en la granja (Clásicos)', ['George Orwell']), ('Rebelión en la granja', ['George Orwell']),
            ('Fahrenheit 451', ['Ray Bradbury']), ('1984', ['Otro Autor']), ('Un mundo feliz', ['Aldous Huxley']),
            ('Dune: Mesías', ['Frank Herbert']), ('Dune', ['Frank Herbert'])]]
        index = [(x,) for x in ediciones]
        rows = [(False, -10.0 + i, x['titulo'].casefold(), i, 1) for i, x in enumerate(ediciones)]
        own = {'titulo': '1984 (Platino Clásicos)', 'autores': ['George Orwell']}
        picked = [ediciones[r[3]]['titulo'] for r in texts._one_per_work(index, rows, own)]
        self.assertEqual(picked, ['Rebelión en la granja (Clásicos)', 'Fahrenheit 451', '1984', 'Un mundo feliz', 'Dune: Mesías'])
        with mock.patch.object(texts, 'AFFINES', 50):
            self.assertEqual(len(texts._one_per_work(index, rows, own)), 6)

    def test_affines_merge_special_editions_that_work_key_keeps(self):
        """«Alas de sangre. Edición coleccionista» y «Alas de sangre» ocupaban dos afines (muestra del 18/12)."""
        ediciones = [{'titulo': t, 'autores': ['Rebecca Yarros']} for t in [
            'Alas de sangre. Edición coleccionista', 'Alas de sangre', 'Alas de hierro. Edición limitada a 500 ejemplares',
            'Alas de hierro (Empíreo 2)', 'Alas de ónix']]
        index = [(x,) for x in ediciones]
        rows = [(False, -10.0 + i, x['titulo'].casefold(), i, 1) for i, x in enumerate(ediciones)]
        own = {'titulo': 'Cuarta ala. Edición 2026', 'autores': ['Rebecca Yarros']}
        picked = [ediciones[r[3]]['titulo'] for r in texts._one_per_work(index, rows, own)]
        self.assertEqual(picked, ['Alas de sangre. Edición coleccionista', 'Alas de hierro. Edición limitada a 500 ejemplares',
                                  'Alas de ónix'])
        self.assertEqual(texts._affine_work('Manual de edición'), 'manual de')

    def test_affines_tie_on_categories_is_broken_by_content_not_alphabet(self):
        """Con la misma puntuación de categorías ganaba el título en orden alfabético: «100 Mitos de México» era afín
        de un libro sobre el hielo (51 % de los afines empezaban por dígito o «A», 18/12)."""
        def libro(i, titulo, sinopsis):
            return {'id': f'b{i}', 'titulo': titulo, 'autores': [f'Autor {i}'], 'sinopsis_completa': sinopsis}
        candidatos = [libro(0, '100 mitos de la historia de México', 'Episodios nacionales mexicanos desmontados.'),
                      libro(1, 'Abril y los relojes', 'Una relojera descubre engranajes antiguos.'),
                      libro(2, 'Zona helada', 'Glaciares, expediciones polares y témpanos a lo largo de los siglos.')]
        index = [(x, {'hist'}, None, None, frozenset(x['autores']), x['titulo'].casefold()) for x in candidatos]
        words = [texts.content_words(x) for x in candidatos]
        own = libro(9, 'El hechizo del frío', 'Una historia de la humanidad y el hielo: glaciares y expediciones polares.')
        with mock.patch.object(texts, 'MIN_AFFINITY', 0.0), mock.patch.object(texts, 'AFFINES', 1):
            best = texts._affine_positions(index, {'hist': 3}, {'hist': [0, 1, 2]}, {}, {}, {'hist': 'Historia'},
                                           {'hist'}, own, {'hist'}, words)
        self.assertEqual([candidatos[i]['titulo'] for i, _ in best], ['Zona helada'])

    def test_affines_survive_catalogue_growth(self):
        """Un libro con afines no los pierde porque su tema se vuelva común: llevado al límite (ningún afín pasa el
        umbral de rareza), sigue teniendo afines y su segundo módulo. Así una carga no tumba a un libro ya publicado."""
        # Generador: los 40 primeros, sin calcular los afines de todo el catálogo (140 s con 17.290 libros).
        con_afines = list(itertools.islice((b for b in texts.published(self.data)
                                            if texts.affine_books(self.data, b, {c['id'] for c in builder.categories(self.data, b)})), 40))
        self.assertTrue(con_afines)
        with mock.patch.object(texts, 'MIN_AFFINITY', float('inf')):
            for b in con_afines:
                self.assertTrue(texts.affine_books(self.data, b, {c['id'] for c in builder.categories(self.data, b)}), b['id'])

    def test_affines_are_reused_between_batches_only_while_the_catalogue_is_the_same(self):
        """El bucle llama a pending() en cada lote y este renueva el índice: los afines de los 17.290 libros se
        recalculaban cada vez (~4 min por lote). Con el mismo catálogo se reutilizan; si cambia, se recalculan."""
        cats = {c['id'] for c in builder.categories(self.data, self.book)}
        try:
            first = texts.affine_books(self.data, self.book, cats)
            texts.catalogue.index_categories(self.data, reparto=True)  # lo que hace pending() en el lote siguiente
            with mock.patch.object(texts, '_affine_positions', wraps=texts._affine_positions) as computed:
                self.assertEqual(texts.affine_books(self.data, self.book, cats), first)
            computed.assert_not_called()
            gone = first[0][0]['id']
            changed = {**self.data, 'libros': [{**b, 'estado': 'retirado'} if b['id'] == gone else b for b in self.data['libros']]}
            texts.catalogue.index_categories(changed, reparto=True)
            again = texts.affine_books(changed, self.book, cats)
            self.assertNotIn(gone, [x['id'] for x, _ in again])
            texts.AFFINE_INDEX = None
            self.assertEqual(again, texts.affine_books(changed, self.book, cats))
        finally:
            texts.catalogue.index_categories(self.data, reparto=True)

    def test_affines_share_audience_and_are_described_by_content_not_labels(self):
        """Afines del mismo público y descritos por su sinopsis: así el texto compara libros, no etiquetas del menú."""
        compared = 0
        # Muestra fija y repartida (~400 libros, cls.sample): recorrer el catálogo entero tardaba 65 s y crecía con cada
        # carga (lección qa-no-escala); la regla es por libro, así que la muestra la cubre igual.
        for b in self.sample:
            cats = {c['id'] for c in builder.categories(self.data, b)}
            for x, _ in texts.affine_books(self.data, b, cats):
                if set(x['autores']) & set(b['autores']):
                    continue
                compared += 1
                other = {c['id'] for c in builder.categories(self.data, x)}
                self.assertFalse(texts.audience(cats) and texts.audience(other) and texts.audience(cats) != texts.audience(other), (b['id'], x['id']))
                ages = texts.min_age(b), texts.min_age(x)
                self.assertFalse(None not in ages and abs(ages[0] - ages[1]) > 4, (b['id'], x['id']))
            for line in texts.payload(self.data, b)['evidencias'].get('afines_catalogo', []):
                self.assertNotIn('comparte:', line, b['id'])
                self.assertRegex(line, r'^«.+», de .+: \S', b['id'])
        self.assertGreater(compared, 100)
        self.assertEqual(texts.min_age({'edad_recomendada': 'Adultos'}), 18)
        self.assertEqual(texts.min_age({'edad_recomendada': 'De 9 a 12 años'}), 9)
        self.assertEqual(texts.gist({'sinopsis_breve': 'Una frase. Otra frase.'}), 'Una frase.')

    def test_answer_parsing_requires_every_id(self):
        answer = 'Aquí está:\n```json\n' + json.dumps({'fichas': [self.good]}, ensure_ascii=False) + '\n```'
        self.assertEqual(texts.answer_label([self.book['id']])(answer), 'JSON_VALIDO')
        self.assertEqual(texts.answer_label([self.book['id'], 'otro'])(answer), 'IDS_INCORRECTOS')
        self.assertEqual(texts.answer_label([self.book['id']])('```json\n{"fichas": ['), 'JSON_TRUNCADO')

    def test_book_page_renders_modules_before_editorial_synopsis(self):
        builder.OWN_TEXTS.clear()
        builder.OWN_TEXTS[self.book['id']] = {'id': self.book['id'], 'bloques': self.check()[0]}
        template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        affine = next(b for b in self.data['libros'] if b['id'] == self.payload['afines_ids'][self.affine])
        # El carrusel «También te puede interesar» y el «Si te gusta…» salen de related_reciprocal, que recalcula los
        # relacionados de los ~26.000 libros (700 s la primera vez, solo para una ficha). Esta prueba es del orden de los
        # módulos propios y de los enlaces a afines, no de los relacionados: su contrato está en test_reading_related_books.py.
        sin_relacionados = collections.defaultdict(lambda: ([], (frozenset(), {}, set())))
        # Con el índice activo, como en la construcción: sin él cada dato derivado (sagas, autores…) recorre el catálogo
        # entero una vez por uso, y la prueba pasaba de 6 minutos y 900 MB en local.
        antes = builder.CATEGORY_INDEX
        try:
            builder.index_categories(self.data, reparto=True)
            with mock.patch.object(builder, 'related_reciprocal', return_value=sin_relacionados):
                page = builder.render_book(self.data, self.book, template)
                gone = copy.deepcopy(self.data)
                next(b for b in gone['libros'] if b['id'] == affine['id'])['estado'] = 'retirado'
                builder.index_categories(gone, reparto=True)
                without = builder.render_book(gone, self.book, template)
        finally:
            builder.CATEGORY_INDEX = antes
            builder.OWN_TEXTS.clear()
        self.assertLess(page.index('Sinopsis de la editorial'), page.index('id="book-faq"'))  # David, 26/12
        self.assertIn('<summary>¿Qué tipo de lectura propone?</summary>', page)
        self.assertIn('Antes de elegirlo: qué tipo de lectura propone y para quién es.', page)
        self.assertIn('href="' + builder.url(affine) + '"', page.split('<div class="catalogue-own-text">')[1].split('</div>')[0])
        self.assertNotIn('¿Con qué otros libros compararlo?', without)
        self.assertIn('<summary>¿Para quién es ', without)
        self.assertEqual(page.count('>Preguntas frecuentes</h2>'), 1)

    def test_send_click_does_not_wait_for_project_navigation(self):
        # 22/12: enviar navega de /project a /c/<id>; esperar esa navegación agotaba el clic y repetía el turno.
        source = (ROOT / 'scripts' / 'reading-texts.py').read_text(encoding='utf-8')
        self.assertIn('SEND_BUTTON).first.click(no_wait_after=True', source)
        self.assertNotIn('SEND_BUTTON).first.click()', source)

    def test_instant_power_moves_selector_to_minimum_and_closes_menu(self):
        class Locator:
            def __init__(self, page, found=True):
                self.page, self.found = page, found
            first = property(lambda self: self)
            def count(self): return int(self.found)
            def wait_for(self, **_):
                if not self.found:
                    raise TimeoutError
            def click(self): self.page.keys.append('click')
            def focus(self): self.page.keys.append('focus')

        class Page:
            def __init__(self, found=True):
                self.keys, self.found = [], found
                self.keyboard = self
            def locator(self, _selector): return Locator(self, self.found)
            def press(self, key): self.keys.append(key)
            def wait_for_timeout(self, _ms): pass

        page = Page()
        self.assertTrue(texts.instant_power(page, 'Alta'))
        self.assertEqual(page.keys, ['click', 'focus'] + ['ArrowLeft'] * 4 + ['Escape'])
        self.assertFalse(texts.instant_power(Page(found=False)))


class RegenerarEnActionsTest(unittest.TestCase):
    """05/12: la publicación de textos ya no construye el catálogo en el PC; despacha regenerar-pr.yml y espera."""

    def gh_falso(self, estados):
        """Devuelve, en cada consulta tras el despacho, el siguiente estado de la ejecución nueva."""
        llamadas, vistas = [], iter(estados)
        vieja = {'databaseId': 1, 'displayTitle': 'Regenerar PR #7', 'status': 'completed', 'conclusion': 'failure'}
        otra = {'databaseId': 3, 'displayTitle': 'Regenerar PR #8', 'status': 'completed', 'conclusion': 'success'}

        def gh(*args):
            llamadas.append(args)
            if args[:2] == ('workflow', 'run'):
                return ''
            despachos = sum(a[:2] == ('workflow', 'run') for a in llamadas)
            nueva = next(vistas, None) if despachos else None
            # La del primer despacho es la 2; la del reintento, la 20 (encima de la fallida, más reciente primero).
            ids = [2, 20][:despachos]
            hechas = [{'databaseId': i, 'displayTitle': 'Regenerar PR #7', 'status': 'completed',
                       'conclusion': 'failure'} for i in ids[:-1]]
            ultima = [{'databaseId': ids[-1], 'displayTitle': 'Regenerar PR #7', **nueva}] if nueva else []
            return json.dumps(ultima + hechas[::-1] + [otra, vieja])
        return gh, llamadas

    def esperar(self, gh, **kw):
        reloj = itertools.count(0, 30)
        return texts.regenerar_en_actions(gh, 7, reloj=lambda: next(reloj), dormir=lambda s: None, **kw)

    def test_espera_a_su_ejecucion_y_no_a_otra_ni_a_una_vieja(self):
        gh, llamadas = self.gh_falso([None, {'status': 'in_progress'}, {'status': 'completed', 'conclusion': 'success'}])
        self.assertEqual(self.esperar(gh, rederivar=True), 2)
        self.assertIn(('workflow', 'run', 'regenerar-pr.yml', '-f', 'pr=7', '-f', 'rederivar_catalogo=true'), llamadas)

    def test_dos_regeneraciones_fallidas_no_publican(self):
        fallo = {'status': 'completed', 'conclusion': 'failure'}
        gh, llamadas = self.gh_falso([fallo, fallo])
        with self.assertRaisesRegex(RuntimeError, 'regeneración 20 .*failure'):
            self.esperar(gh)
        self.assertEqual(sum(a[:2] == ('workflow', 'run') for a in llamadas), 2)

    def test_un_fallo_transitorio_se_reintenta_una_vez(self):
        """19/12: un checkout caído por red (run 50385599644) dejó la publicación #2516 sin auto-merge 24 h."""
        gh, llamadas = self.gh_falso([{'status': 'completed', 'conclusion': 'failure'}, {'status': 'in_progress'},
                                      {'status': 'completed', 'conclusion': 'success'}])
        self.assertEqual(self.esperar(gh), 20)
        self.assertEqual(sum(a[:2] == ('workflow', 'run') for a in llamadas), 2)

    def test_plazo_vencido_no_publica(self):
        gh, _ = self.gh_falso([{'status': 'queued'}] * 10)
        with self.assertRaisesRegex(RuntimeError, 'no terminó'):
            self.esperar(gh, espera=120)

    def test_numero_de_pr_desde_la_url(self):
        self.assertEqual(texts.numero_pr('https://github.com/davidpd89/web-escritor/pull/1850' + chr(10)), 1850)
        with self.assertRaises(RuntimeError):
            texts.numero_pr('')

    def test_el_workflow_se_llama_por_su_pr(self):
        # Parseado, no texto: sin comillas, « #» abre un comentario YAML y el nombre se queda sin número (#1848).
        import yaml
        flujo = yaml.safe_load((ROOT / '.github/workflows/regenerar-pr.yml').read_text(encoding='utf-8'))
        self.assertEqual(flujo['run-name'], 'Regenerar PR #${{ inputs.pr }}')

    def test_no_se_comprueban_paginas_antes_de_regenerarlas(self):
        """check-reading-data compara datos y páginas: antes de regenerar en Actions tumbaba los veredictos (#1848)."""
        fuente = (ROOT / 'scripts/reading-texts.py').read_text(encoding='utf-8')
        cuerpo = fuente[fuente.index('def _publish_once'):fuente.index('def regenerar_en_actions')]
        self.assertNotIn("run('scripts/check-reading-data.py'", cuerpo)


class WornOpeningsTest(unittest.TestCase):
    """18/12: «la edición en» abría el 47 % de los bloques de formato de GPT pese a la regla genérica de variar."""

    def setUp(self):
        self.saved = dict(texts.WORN)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(texts.WORN.update, self.saved)

    def write(self, n, texto, modulo='que_formato_elegir', start=0):
        for i in range(start, start + n):
            (self.tmp / f'isbn-{i:013d}.json').write_text(json.dumps(
                {'id': f'isbn-{i:013d}', 'bloques': [{'modulo': modulo, 'texto': texto.format(i=i)}]}), encoding='utf-8')

    def test_openings_over_the_share_are_banned_per_module_and_rare_ones_are_not(self):
        self.write(30, 'La edición en tapa blanda {i} trae mapa.')
        self.write(40, 'Libro {i} con dato propio sobre el formato.', start=30)
        self.write(10, 'Encaja con lectores de {i}.', modulo='para_quien', start=100)  # menos de WORN_MIN_BLOCKS
        worn = texts.worn_openings(self.tmp)
        self.assertEqual(worn, {'que_formato_elegir': ['la edición en']})

    def test_the_prompt_carries_the_list_only_when_the_loop_turns_it_on(self):
        self.write(60, 'La edición en tapa blanda {i}.')
        texts.WORN.update({'dir': None, 'at': 0.0, 'openings': {}})
        self.assertEqual(texts.worn_section(), '')
        texts.WORN.update({'dir': self.tmp, 'at': 0.0})
        section = texts.worn_section(now=10**9)
        self.assertIn('- que_formato_elegir: «la edición en»', section)
        self.write(600, 'Otro comienzo distinto {i}.', start=100)  # 60 de 660 < WORN_SHARE
        self.assertEqual(texts.worn_section(now=10**9 + 60), section)  # caché: no relee en cada lote
        self.assertNotIn('la edición en', texts.worn_section(now=10**9 + texts.WORN_TTL))

    def test_each_ai_gets_its_own_worn_openings(self):
        for i in range(100):
            origen, texto = ('meta-web', 'Encaja con lectores {i}.') if i < 60 else ('gemini-web', 'Dato propio {i} del libro.')
            (self.tmp / f'isbn-{i:013d}.json').write_text(json.dumps({'id': str(i), 'origen': origen, 'bloques': [
                {'modulo': 'para_quien', 'texto': texto.format(i=i)}]}), encoding='utf-8')
        self.assertEqual(texts.worn_openings(self.tmp, 'meta-web'), {'para_quien': ['encaja con lectores']})
        self.assertEqual(texts.worn_openings(self.tmp, 'gemini-web'), {})

    def test_unreadable_files_and_missing_output_do_not_break_the_prompt(self):
        (self.tmp / 'isbn-roto.json').write_text('{no es json', encoding='utf-8')
        self.assertEqual(texts.worn_openings(self.tmp), {})
        self.assertEqual(texts.worn_openings(self.tmp / 'no-existe'), {})


class AvisoIntercambiablesTest(unittest.TestCase):
    """Plan D4, tarea 4: la puerta de textos intercambiables solo avisa; un fallo suyo no frena la publicación."""

    def test_un_fallo_del_detector_no_frena(self):
        with mock.patch.object(texts, 'load_module', side_effect=RuntimeError('roto')), \
                mock.patch('builtins.print') as impreso:
            self.assertEqual(texts.aviso_intercambiables(Path('.'), ['isbn-x']), [])
        self.assertIn('sin medir textos intercambiables', impreso.call_args[0][0])

    def test_sin_fichas_copiadas_no_carga_el_detector(self):
        with mock.patch.object(texts, 'load_module', side_effect=AssertionError('no debía cargarse')):
            self.assertEqual(texts.aviso_intercambiables(Path('.'), []), [])


if __name__ == '__main__':
    unittest.main()
