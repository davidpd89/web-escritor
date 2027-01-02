"""Textos propios de autor (scripts/reading-author-texts.py): validador, carga en el constructor y secciones de la ficha."""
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
spec = importlib.util.spec_from_file_location("reading_author_texts_test", ROOT / "scripts/reading-author-texts.py")
rat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rat)
builder = rat.catalogue

PAYLOAD = {'slug': 'ana-perez', 'nombre': 'Ana Pérez', 'candidatos_parecidos': ['Luis Gómez', 'Marta Ruiz']}
INTRO = ('Ana Pérez es una novelista española nacida en Valladolid que escribe novela negra ambientada en Castilla. '
         'Se dio a conocer con la serie de la inspectora Lara Sanz, que ha tenido varias reediciones y una adaptación '
         'televisiva, y desde entonces publica una novela cada dos años con la editorial Destino y otros sellos.')
BIO = ' '.join(['Ana Pérez estudió Periodismo en Madrid y trabajó en la sección de sucesos de un diario regional.'] * 9)


def answer(**over):
    t = {'slug': 'ana-perez', 'identificado': True, 'intro': INTRO, 'biografia': BIO,
         'por_donde_empezar': [{'titulo': 'La niebla', 'motivo': 'Es la primera novela de la serie de la inspectora Sanz.'}],
         'obras': [{'titulo': 'El río', 'anio': 2015, 'saga': 'Inspectora Sanz'}, {'titulo': 'La niebla', 'titulo_original': 'La niebla', 'anio': 2012, 'saga': 'Inspectora Sanz'},
                   {'titulo': 'Mal año', 'anio': 3020}],
         'sagas': [{'nombre': 'Inspectora Sanz', 'libros': ['La niebla', 'El río']}, {'nombre': 'Suelta', 'libros': ['Una']}],
         'parecidos': [{'nombre': 'Luis Gómez', 'motivo': 'También escribe novela negra en ciudades de provincia.'},
                       {'nombre': 'Inventado Total', 'motivo': 'No está entre los candidatos dados.'}],
         'faq': [{'pregunta': '¿En qué orden se lee la serie de Lara Sanz?', 'respuesta': 'Empieza con La niebla, de 2012, y sigue con El río.'},
                 {'pregunta': '¿Tiene adaptaciones?', 'respuesta': 'La serie se adaptó a televisión en 2020.'},
                 {'pregunta': '¿Dónde comprar sus libros?', 'respuesta': 'En cualquier librería del país.'}],
         'fuentes': [{'titulo': 'Wikipedia', 'url': 'https://es.wikipedia.org/wiki/Ana_P%C3%A9rez'}, {'titulo': 'Editorial', 'url': 'https://www.destino.es/ana'},
                     {'titulo': 'Insegura', 'url': 'http://ejemplo.es'}, {'titulo': 'Chat', 'url': 'https://chatgpt.com/c/1'}]}
    t.update(over)
    return t


class AmazonBiosTest(unittest.TestCase):
    """La bio del lector de autores de Amazon (catalogo-estado) llega al autor por su amazon_autor_id."""

    def setUp(self):
        rat._amazon_bios.update(leido=None, bios={})

    def test_pone_la_bio_por_id(self):
        texto = json.dumps({'B000AQ01G2': {'biografia': 'Neil Gaiman escribe.'}, 'B0X': {'biografia': ' '}})
        bios = rat.amazon_bios(now=0, leer=lambda _nombre: texto)
        autores = rat.with_amazon_bios([{'amazon_autor_id': 'B000AQ01G2'}, {'amazon_autor_id': 'B0X'}, {}], bios)
        self.assertEqual(autores[0]['biografia_amazon'], 'Neil Gaiman escribe.')
        self.assertNotIn('biografia_amazon', autores[1])
        self.assertIn('biografia_amazon', rat.known_facts(autores[0]))

    def test_relee_una_vez_por_hora_y_conserva_lo_leido_si_falla(self):
        llamadas = []

        def leer(_nombre):
            llamadas.append(1)
            if len(llamadas) > 1:
                raise OSError('sin red')
            return json.dumps({'A': {'biografia': 'Bio.'}})
        self.assertEqual(rat.amazon_bios(now=0, leer=leer), {'A': 'Bio.'})
        self.assertEqual(rat.amazon_bios(now=10, leer=leer), {'A': 'Bio.'})
        self.assertEqual(len(llamadas), 1)
        self.assertEqual(rat.amazon_bios(now=rat.AMAZON_BIOS_TTL, leer=leer), {'A': 'Bio.'})
        self.assertEqual(len(llamadas), 2)


class KnownFactsTest(unittest.TestCase):
    """La bio ya verificada viaja al prompt para que GPT reescriba en vez de investigar, sin invalidar fichas vigentes."""

    def test_bio_verificada_y_descripcion_van_en_datos_conocidos(self):
        a = {'biografia_breve': 'Ana Pérez es novelista.', 'biografia_fuente_url': 'https://editorial.es/ana',
             'wikidata_descripcion': 'escritora española', 'biografia_amazon': 'Ana Pérez nació en Valladolid.'}
        self.assertEqual(rat.known_facts(a), {'biografia': 'Ana Pérez es novelista.', 'biografia_fuente': 'https://editorial.es/ana',
                                              'biografia_amazon': 'Ana Pérez nació en Valladolid.', 'descripcion_wikidata': 'escritora española'})

    def test_biografia_que_da_la_editorial_en_la_ficha_del_libro(self):
        """27/12: el autor sin página en Amazon llegaba al modelo sin nada, con su biografía ya guardada en el PC."""
        def libro(asin, *autores):
            return {'autores': list(autores), 'formatos_compra': [{'fuente_url': f'https://www.amazon.es/dp/{asin}'}, {}]}
        relleno = ' ha publicado varios libros de cuentos y trabaja como profesora de instituto en Cádiz desde 2004.'
        bios = {'8400000001': 'Marcos Villar (Baiona, 1972).' + relleno, '8400000002': 'Ana Gil Ros es escritora,' + relleno,
                '8400000003': 'Estudió ilustración en la escuela Llotja y' + relleno, '8400000004': '-'}
        leer = lambda asin: {'bloque': {'bio_editorial': bios.get(asin)}}  # noqa: E731
        ana = {'nombre': 'Ana Gil'}
        self.assertEqual(rat.biografia_editorial(ana, [libro('8400000001', 'Ana Gil')], leer), '', 'habla de otra persona')
        self.assertTrue(rat.biografia_editorial(ana, [libro('8400000004', 'Ana Gil'), libro('8400000002', 'Ana Gil')], leer).startswith('Ana Gil Ros'))
        self.assertTrue(rat.biografia_editorial(ana, [libro('8400000003', 'Ana Gil')], leer).startswith('Estudió'))
        self.assertEqual(rat.biografia_editorial(ana, [libro('8400000002', 'Ana Gil', 'Luis Sol')], leer), '', 'dos autores')
        self.assertEqual(rat.biografia_editorial(ana, [libro('8499999999', 'Ana Gil')], lambda asin: None), '')

    def test_bio_descartada_no_se_pasa(self):
        self.assertEqual(rat.known_facts({'biografia_breve': 'Otra persona.', 'biografia_descartada': True}), {})

    def test_datos_conocidos_no_cambian_el_hash(self):
        p = dict(PAYLOAD)
        self.assertEqual(rat.source_hash(p), rat.source_hash({**p, 'datos_conocidos': {'biografia': 'x'}}))

    def test_el_prompt_pide_reescribir_y_buscar_solo_lo_que_falta(self):
        text = rat.build_prompt({**PAYLOAD, 'datos_conocidos': {'biografia': 'Ana Pérez es novelista.'}})
        self.assertIn('datos_conocidos', text)
        self.assertIn('Busca en internet solo lo que no traen', text)


class ValidateTest(unittest.TestCase):
    def test_valid_answer_is_cleaned(self):
        text, errors = rat.validate(PAYLOAD, answer(), year=2026)
        self.assertEqual(errors, [])
        self.assertEqual([w['titulo'] for w in text['obras']], ['La niebla', 'El río'])  # orden por año, sin el año imposible
        self.assertNotIn('titulo_original', text['obras'][0])  # igual al título: sobra
        self.assertEqual([s['nombre'] for s in text['sagas']], ['Inspectora Sanz'])
        self.assertEqual([x['nombre'] for x in text['parecidos']], ['Luis Gómez'])
        self.assertEqual(len(text['faq']), 2)  # fuera la de comprar
        self.assertEqual([f['url'] for f in text['fuentes']], ['https://es.wikipedia.org/wiki/Ana_P%C3%A9rez', 'https://www.destino.es/ana'])

    def test_t23_texto_que_habla_de_la_web_o_de_sus_fichas_es_error(self):
        """t23 (25/12): unos 160 textos de autor describen el proceso («en el catálogo español», «según las fichas»)."""
        for frase in ('La saga disponible en el catálogo español forma parte de su obra.', 'Nació en Uruguay, según las fichas de autor de sus libros.',
                      'Las obras recogidas en esta web son pocas.', 'Consta en las fichas consultadas.'):
            self.assertTrue(rat.SOBRE_LA_WEB.search(frase), frase)
            text, errors = rat.validate(PAYLOAD, answer(intro=INTRO + ' ' + frase), year=2026)
            self.assertNotIn(frase, text['intro'] if not errors else '', errors)  # se quita o se pide corregir, nunca se publica
            text, errors = rat.validate(PAYLOAD, answer(intro=frase + ' ' + INTRO), year=2026)
            self.assertTrue(any(e.startswith('intro: habla de la web') for e in errors) or not rat.SOBRE_LA_WEB.search(text['intro']), (frase, errors))
        for frase in ('Es la obra vinculada al catálogo de la web y reúne sus cuentos.', 'Es su título presente en la web, de 2026.',
                      '¿Qué libro suyo figura en la web?', 'Es el volumen de la serie disponible en esta web.',
                      'El catálogo agrupa bajo el mismo nombre a dos escritores.', 'Forma parte del catálogo previsto en la web.'):
            self.assertTrue(rat.SOBRE_LA_WEB.search(frase), frase)
        for frase in ('Está disponible en la web de la editorial.', 'Publicó sus historietas en la web antes de pasar al papel.',
                      'Figura en la web oficial del premio.', 'Su cómic nació en la web.'):
            self.assertFalse(rat.SOBRE_LA_WEB.search(frase), frase)
        for frase in ('Su catálogo incluye cuentos ilustrados.', 'Amplió su catálogo con una colección infantil.', 'Publica en el catálogo de Grijalbo.'):
            self.assertFalse(rat.SOBRE_LA_WEB.search(frase), frase)

    def test_no_se_publican_identificadores_internos(self):
        """02/01: «figura vinculado al identificador de Wikidata Q19628629», leído en la ficha de un periodista."""
        for frase in ('En el registro de partida aparece como guionista francés.', 'Está registrado en Wikidata.', 'Corresponde a Q580367.',
                      'Figura en los catálogos BNE XX1655989 y VIAF 19929877.'):
            text, errors = rat.validate(PAYLOAD, answer(intro=INTRO + ' ' + frase), year=2026)
            self.assertTrue(errors or frase not in text['intro'], frase)
            self.assertTrue(rat.habla_de_la_web({'faq': [{'pregunta': '¿Quién es?', 'respuesta': frase}]}), frase)
        self.assertFalse(rat.habla_de_la_web({'intro': 'Su obra está en la Biblioteca Nacional. Es un punto de partida.'}))

    def test_un_texto_escrito_con_otra_identidad_no_se_copia(self):
        """02/01: al soltar un homónimo se borró su biografía ajena; la copia guardada por el trabajador la habría devuelto."""
        autor = {'slug': 'david-fernandez', 'nombre': 'David Fernández', 'nacimiento': '1967', 'wikidata': 'Q580367', 'pais': ''}
        guardado = {'fuente_hash': rat.source_hash(autor)}
        self.assertTrue(rat.misma_identidad(autor, guardado))
        self.assertTrue(rat.misma_identidad(autor, {}))
        self.assertFalse(rat.misma_identidad({'slug': 'david-fernandez', 'nombre': 'David Fernández'}, guardado))

    def test_ningun_texto_publicado_cita_identificadores_internos(self):
        carpeta = rat.ROOT / rat.PUBLISHED
        malos = [f.stem for f in carpeta.glob('*.json') if (crudo := f.read_text(encoding='utf-8')) and rat.DATOS_INTERNOS.search(crudo)
                 and any(rat.DATOS_INTERNOS.search(x) for x in rat.textos_visibles(rat.json.loads(crudo)))]
        self.assertEqual(malos, [], 'textos de autor que citan datos internos del encargo')

    def test_ninguna_parte_visible_habla_de_la_web(self):
        malo = {'pregunta': '¿Qué libro suyo figura en la web?', 'respuesta': 'La niebla, publicada en 2019 por la editorial Destino en Barcelona.'}
        text, _ = rat.validate(PAYLOAD, answer(faq=[malo, *answer()['faq']]), year=2026)
        self.assertNotIn(malo['pregunta'], [x['pregunta'] for x in text['faq']])
        self.assertFalse(rat.habla_de_la_web(text))
        for guardado in ({'faq': [malo]}, {'por_donde_empezar': [{'titulo': 'La niebla', 'motivo': 'Es la obra disponible en la web.'}]}):
            self.assertTrue(rat.habla_de_la_web(guardado), guardado)

    def test_promotion_links_and_short_bio_are_errors(self):
        _, errors = rat.validate(PAYLOAD, answer(intro='Ana Pérez es una autora imprescindible. ' + INTRO, biografia='Corta en https://x.es'), year=2026)
        self.assertTrue(any(e.startswith('intro: valoración') for e in errors))
        self.assertTrue(any(e.startswith('biografia:') and 'palabras' in e for e in errors))
        self.assertTrue(any('sin enlaces' in e for e in errors))

    def test_unidentified_author_is_kept_without_content(self):
        text, errors = rat.validate(PAYLOAD, {'slug': 'ana-perez', 'identificado': False})
        self.assertEqual((text, errors), ({'slug': 'ana-perez', 'identificado': False}, []))
        self.assertIsNone(rat.publishable(PAYLOAD, text))

    def test_ancient_works_keep_negative_years(self):
        # Lao-Tse y San Agustín se rechazaban enteros: sus obras son anteriores al año 1000 (10/12).
        obras = [{'titulo': 'Tao Te King', 'anio': -400}, {'titulo': 'Confesiones', 'anio': 398}, {'titulo': 'Sin año', 'anio': 0}]
        text, errors = rat.validate(PAYLOAD, answer(obras=obras, sagas=[]), year=2026)
        self.assertEqual(errors, [])
        self.assertEqual([(w['titulo'], w['anio']) for w in text['obras']], [('Tao Te King', -400), ('Confesiones', 398)])
        self.assertEqual(builder.work_year_label(-400), '400 a. C.')
        self.assertEqual(builder.work_year_label(398), '398')

    def test_wrong_slug_is_rejected(self):
        self.assertEqual(rat.validate(PAYLOAD, answer(slug='otra'))[0], None)

    def test_extract_takes_the_fenced_json(self):
        self.assertEqual(rat.extract('Aquí va:\n```json\n{"slug": "ana-perez", "x": 1}\n```')['x'], 1)


FUERTE = {
    'por_donde_empezar': [{'titulo': 'La niebla', 'motivo': 'Es la primera novela de la serie de la inspectora Sanz y presenta a todos los personajes principales.'},
                          {'titulo': 'El río', 'motivo': 'Es la segunda y la más breve, se lee sola y enseña bien el tono de la autora.'}],
    'parecidos': [{'nombre': 'Luis Gómez', 'motivo': 'También escribe novela negra en ciudades de provincia, con inspectores veteranos y tramas lentas.'},
                  {'nombre': 'Marta Ruiz', 'motivo': 'Comparte el escenario rural y el tono sobrio de sus investigaciones policiales.'}],
    'faq': [{'pregunta': '¿En qué orden se lee la serie de Lara Sanz?', 'respuesta': 'Empieza con La niebla, de 2012, y sigue con El río, de 2015, que cierra el primer caso.'},
            {'pregunta': '¿Tiene adaptaciones?', 'respuesta': 'La serie se adaptó a televisión en 2020 con la cadena pública y tuvo dos temporadas.'},
            {'pregunta': '¿Con qué editorial publica?', 'respuesta': 'Publica con Destino desde su primera novela y con otros sellos en obras sueltas.'}],
}


class ImprovePassTest(unittest.TestCase):
    """11/12: Instant sigue siendo el modo; la pasada extra solo se pide si una comprobación automática detecta la parte floja."""

    def run_turns(self, replies, mode='instant', payload=PAYLOAD):
        sent = []

        def send(question, port, wait_min, follow_up):
            for n, reply in enumerate(replies, 1):
                message = follow_up(reply, n)
                if not message:
                    break
                sent.append(message)

        original = rat.rt.instant_power
        try:
            with mock.patch.dict(os.environ, {'GPT_MODO': mode}):
                text, errors = rat.converse(payload, 9261, 1, send=send)
        finally:
            rat.rt.instant_power = original
        return text, errors, sent

    def test_ficha_completa_no_gasta_ninguna_pasada_extra(self):
        text, errors, sent = self.run_turns([json.dumps(answer(**FUERTE))])
        self.assertEqual((errors, sent, rat.weak_parts(PAYLOAD, text)), ([], [], []))

    def test_autores_parecidos_cortos_o_ausentes_se_detectan(self):
        text, _ = rat.validate(PAYLOAD, answer(), year=2026)  # un solo parecido válido de dos candidatos
        self.assertTrue(any(w.startswith('parecidos: solo 1') and 'Marta Ruiz' in w for w in rat.weak_parts(PAYLOAD, text)))
        corto = answer(**{**FUERTE, 'parecidos': [{'nombre': 'Luis Gómez', 'motivo': 'Novela negra de provincia.'},
                                                  {'nombre': 'Marta Ruiz', 'motivo': 'Escenario rural muy parecido.'}]})
        text, _ = rat.validate(PAYLOAD, corto, year=2026)
        self.assertTrue(any(w.startswith('parecidos: hay motivos de menos') for w in rat.weak_parts(PAYLOAD, text)))

    def test_pide_la_mejora_con_la_parte_floja_y_la_usa_si_mejora(self):
        text, errors, sent = self.run_turns([json.dumps(answer()), json.dumps(answer(**FUERTE))])
        self.assertEqual(errors, [])
        self.assertEqual(len(sent), 1)
        self.assertIn('parecidos: solo 1', sent[0])
        self.assertNotIn('faq: ', sent[0].split('parecidos')[0])
        self.assertEqual(len(text['parecidos']), 2)

    def test_sin_mejorar_nada_no_se_pide_otra(self):
        text, errors, sent = self.run_turns([json.dumps(answer())] * 6)
        self.assertEqual((errors, len(sent)), ([], 1), 'si la primera no quita ninguna parte floja no se pide otra')

    def test_una_mejora_rota_o_peor_no_pisa_la_ficha_valida(self):
        peor = answer(parecidos=[])  # mismas partes flojas y menos completa
        for mala in ('no he podido', json.dumps(answer(biografia='Corta')), json.dumps({'slug': 'ana-perez', 'identificado': False}),
                     json.dumps(peor)):
            text, errors, sent = self.run_turns([json.dumps(answer()), mala])
            self.assertEqual((errors, text['intro'], len(text['parecidos'])), ([], INTRO, 1), mala[:30])

    def test_no_identificado_se_reintenta_con_wikipedia_y_gana_la_ficha_identificada(self):
        p = {**PAYLOAD, 'wikipedia': 'https://es.wikipedia.org/wiki/Ana_Perez', 'libros_en_la_web': [{'titulo': 'La niebla'}]}
        sin = {'slug': 'ana-perez', 'identificado': False}
        text, errors, sent = self.run_turns([json.dumps(sin), json.dumps(answer(**FUERTE))], payload=p)
        self.assertTrue(text['identificado'])
        self.assertIn('https://es.wikipedia.org/wiki/Ana_Perez', sent[0])
        self.assertIn('«La niebla»', sent[0])
        # Si sigue sin aparecer, se queda como no identificada.
        text, _, sent = self.run_turns([json.dumps(sin)] * 4, payload=p)
        self.assertEqual((text, len(sent)), ({'slug': 'ana-perez', 'identificado': False}, rat.IMPROVE_PASSES))

    def test_high_no_gasta_pasadas_extra(self):
        self.assertEqual(self.run_turns([json.dumps(answer())], mode='high')[2], [])

    def test_un_error_de_validacion_sigue_usando_la_correccion_y_despues_la_mejora(self):
        text, errors, sent = self.run_turns([json.dumps(answer(biografia='Corta')), json.dumps(answer()), json.dumps(answer(**FUERTE))])
        self.assertEqual(errors, [])
        self.assertTrue(sent[0].startswith('Algunos campos no pasan el control'))
        self.assertTrue(sent[1].startswith('La ficha pasa el control'))
        self.assertEqual(len(text['parecidos']), 2)

    def test_la_ficha_de_sello_usa_las_mismas_pasadas(self):
        pub = importlib.util.spec_from_file_location('rpt', ROOT / 'scripts/reading-publisher-texts.py')
        mod = importlib.util.module_from_spec(pub)
        pub.loader.exec_module(mod)
        self.assertEqual(mod.weak_parts({'nombre': 'Sello Norte'}, {'identificado': False})[0][:11], 'identificad')
        flojo = {'identificado': True, 'intro': 'x ' * 60, 'historia': 'x ' * 200, 'colecciones': [], 'faq': []}
        self.assertEqual([w.split(':')[0] for w in mod.weak_parts({'nombre': 'S'}, flojo)], ['faq', 'colecciones'])


class OrigenTest(unittest.TestCase):
    def test_origen_records_the_mode_that_ran(self):
        # El origen guardado dice el modo real (GPT_MODO o config/gpt-modos.json), no «high» fijo.
        import os
        from unittest import mock
        text, _ = rat.validate(PAYLOAD, answer(), year=2026)
        for modo in ('instant', 'high'):
            with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'GPT_MODO': modo}):
                self.assertTrue(rat.save(PAYLOAD, text, [], {}, out=Path(tmp)))
                saved = json.loads((Path(tmp) / 'ana-perez.json').read_text(encoding='utf-8'))
                self.assertEqual(saved['origen'], 'chatgpt-web-' + modo)


class BuilderTest(unittest.TestCase):
    def test_broken_or_incomplete_files_are_ignored(self):
        text, _ = rat.validate(PAYLOAD, answer(), year=2026)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / builder.AUTHOR_TEXTS_DIR
            folder.mkdir(parents=True)
            (folder / 'ana-perez.json').write_text(json.dumps(text, ensure_ascii=False), encoding='utf-8')
            (folder / 'otro.json').write_text(json.dumps({**text, 'slug': 'otro', 'fuentes': [{'url': 'http://x.es'}]}), encoding='utf-8')
            (folder / 'roto.json').write_text('{', encoding='utf-8')
            self.assertEqual(list(builder.load_author_texts(Path(tmp))), ['ana-perez'])

    def test_una_frase_prohibida_se_quita_sin_gastar_otro_turno(self):
        dato = 'Publicó en 2001 una novela sobre los pueblos de la sierra que se tradujo después al francés y al italiano.'
        mala = 'Su prosa brillante es inolvidable.'
        largo = ' '.join([dato] * 9)
        self.assertEqual(rat.sin_frases_prohibidas(largo + ' ' + mala + '\n\n' + dato, 100), largo + '\n\n' + dato)
        corto = dato + ' ' + mala
        self.assertEqual(rat.sin_frases_prohibidas(corto, 40), corto)  # sin texto de sobra se pide corregir
        self.assertEqual(rat.sin_frases_prohibidas(mala + ' ' + largo, 100), mala + ' ' + largo)  # la primera presenta al autor

    def test_correcciones_que_se_evitan(self):
        """Los motivos de las doce primeras correcciones que dejó el registro el 27/12."""
        for antes, limpio in (('En el catálogo español figura su novela.', 'Figura su novela.'),
                              ('Escribe cuentos. En el catálogo español, destaca uno.', 'Escribe cuentos. Destaca uno.'),
                              ('Su obra, en el catálogo español, es breve.', 'Su obra es breve.'),
                              ('La saga disponible en el catálogo español, de 2020, sigue.', 'La saga disponible, de 2020, sigue.')):
            self.assertEqual(rat.sin_en_el_catalogo(antes), limpio)
        self.assertIsNone(rat.habla_de_fuentes('Dirige la editorial Pilar de la Fuente.'))
        self.assertEqual(rat.habla_de_fuentes('Nació en 1950 según las fuentes.'), 'las fuentes')
        bueno = {'titulo': 'La niebla', 'motivo': 'Es la primera novela de la serie de la inspectora Sanz.'}
        malo = {'titulo': 'El río', 'motivo': 'Es una novela brillante sobre la vida junto al río.'}
        una = [{'titulo': 'Wikipedia', 'url': 'https://es.wikipedia.org/wiki/Ana'}]
        text, errors = rat.validate({**PAYLOAD, 'datos_conocidos': {'biografia': 'Ana…'}}, answer(por_donde_empezar=[malo, bueno], fuentes=una), year=2026)
        self.assertEqual((errors, text['por_donde_empezar']), ([], [bueno]))
        _, errors = rat.validate({k: v for k, v in PAYLOAD.items() if k != 'datos_conocidos'}, answer(por_donde_empezar=[malo], fuentes=una), year=2026)
        self.assertEqual([e.split(':')[0].split(' ')[0] for e in errors], ['por_donde_empezar', 'fuentes'])

    def test_wikidata_de_un_homonimo_no_es_fuente_ni_identidad(self):
        text, _ = rat.validate(PAYLOAD, answer(), year=2026)
        buena, ajena = ({'titulo': 'Wikidata', 'url': f'https://{h}.wikidata.org/wiki/{q}'} for h, q in (('www', 'Q12'), ('m', 'Q123')))  # la ajena, en móvil
        otra = {'titulo': 'Editorial', 'url': 'https://www.example.com/ana'}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / builder.AUTHOR_TEXTS_DIR
            folder.mkdir(parents=True)
            (folder / 'ana-perez.json').write_text(json.dumps({**text, 'fuentes': [otra, buena, ajena]}), encoding='utf-8')
            self.assertEqual(builder.load_author_texts(Path(tmp))['ana-perez']['fuentes'], [otra])  # sin comprobar: ninguna
            (Path(tmp) / 'data/reading-authors.json').write_text(
                json.dumps({'autores': [{'slug': 'ana-perez', 'wikidata': 'Q12'}]}), encoding='utf-8')
            self.assertEqual(builder.load_author_texts(Path(tmp))['ana-perez']['fuentes'], [otra, buena])

    def test_los_titulos_citados_pierden_la_etiqueta_de_edicion_y_las_fuentes_no(self):
        text, _ = rat.validate(PAYLOAD, answer(), year=2026)
        fuente = {'titulo': 'La niebla [Idioma Inglés]', 'url': 'https://www.example.com/niebla'}
        text = {**text, 'fuentes': [fuente], 'obras': [{'titulo': 'La niebla [Idioma Inglés]', 'anio': 2001}],
                'sagas': [{'nombre': 'Sierra', 'libros': ['La niebla [Idioma Inglés]', 'El valle']}]}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / builder.AUTHOR_TEXTS_DIR
            folder.mkdir(parents=True)
            (folder / 'ana-perez.json').write_text(json.dumps(text, ensure_ascii=False), encoding='utf-8')
            leido = builder.load_author_texts(Path(tmp))['ana-perez']
        self.assertEqual(leido['obras'][0]['titulo'], 'La niebla')
        self.assertEqual(leido['sagas'][0]['libros'], ['La niebla', 'El valle'])
        self.assertEqual(leido['fuentes'], [fuente])

    def test_sections_link_catalogue_books_and_amazon_with_tag(self):
        text, _ = rat.validate(PAYLOAD, answer(), year=2026)
        text['fecha_revision'] = '2026-11-23'
        a = {'nombre': 'Ana Pérez', 'slug': 'ana-perez'}
        book = {'id': 'isbn-9788400000001', 'titulo': 'La niebla (Edición especial)', 'slug': 'la-niebla',
                'edicion': 'Tapa blanda', 'autores': ['Ana Pérez'], 'portada_ancho': 400, 'portada_alto': 600,
                'portada_local': '/assets/reading-covers/isbn-9788400000001.webp'}
        parts = builder.author_text_parts(a, text, [book], {'Luis Gómez': {'nombre': 'Luis Gómez', 'slug': 'luis-gomez'}})
        before = ''.join(parts[k][2] for k in ('empezar', 'obras', 'sagas'))
        after = parts['biografia'][2] + parts['parecidos'][2]
        self.assertEqual(parts['sagas'][0], 'sagas')
        self.assertIn('href="' + builder.url(book) + '"', before)  # obra del catálogo: a su ficha
        self.assertIn('tag=davidporto-21', before)  # «El río» no está: búsqueda de Amazon con el tag
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', before)
        self.assertIn('/autores/luis-gomez/', after)
        self.assertNotIn('Revisado', after)  # 01/01: ni fuentes ni fecha de revisión a la vista

    def test_catalogue_work_drops_amazon_collection_number(self):
        """t22 (24/12): «Una historia romántica: 694» en «Por dónde empezar» de Scurati; la tarjeta no lleva el 694."""
        link = builder.author_title_link
        a = {'nombre': 'Antonio Scurati', 'slug': 'antonio-scurati'}
        book = {'id': 'isbn-9788483831557', 'titulo': 'Una historia romántica: 694 (Andanzas)', 'slug': 'una-historia'}
        by_key = {builder.edition_key(book['titulo']): book}
        self.assertIn('>Una historia romántica</a>', link('Una historia romántica: 694', a, by_key))
        kept = {'id': 'isbn-9788400000002', 'titulo': 'La libertad cristiana: De Pablo a Filemón: 94 (100XUNO)', 'slug': 'x'}
        by_key = {builder.edition_key(kept['titulo']): kept}
        self.assertIn('Filemón: 94</a>', link('La libertad cristiana: De Pablo a Filemón: 94', a, by_key))
        self.assertIn('Amazon 2: 3', link('Amazon 2: 3', a, {}))  # fuera del catálogo no se sabe: se deja

    def test_la_obra_no_lleva_la_campana_ni_la_edicion_limitada(self):
        """02/01: «Por dónde empezar» de Eva García Sáenz decía «Aquitania: Edición limitada a precio especial»."""
        for titulo, obra in {
                'Aquitania: Edición limitada a precio especial': 'Aquitania',
                'Los Once 1. El delantero que volaba al atardecer. Edición limitada a precio espe':
                    'Los Once 1. El delantero que volaba al atardecer',
                'Romper el hielo · edición limitada': 'Romper el hielo',
                'Viajes a Kerguelen Edición Limitada': 'Viajes a Kerguelen',
                '¿Envejeces o rejuveneces?: Edición limitada': '¿Envejeces o rejuveneces?',
                'Marfil (edición limitada · Black Friday)': 'Marfil',
                'SHI 5. Black Friday': 'SHI 5. Black Friday',
                'Vida limitada': 'Vida limitada',
                'Odisea. Edición limitada con cantos decorados': 'Odisea. Edición limitada con cantos decorados'}.items():
            with self.subTest(titulo):
                texto = builder.obras_sin_etiqueta({'obras': [{'titulo': titulo}], 'fuentes': [{'titulo': titulo}]})
                self.assertEqual(texto, {'obras': [{'titulo': obra}], 'fuentes': [{'titulo': titulo}]})

    def test_ancient_work_shows_bc_label(self):
        text, _ = rat.validate(PAYLOAD, answer(obras=[{'titulo': 'Tao Te King', 'anio': -400}], sagas=[]), year=2026)
        before = builder.author_text_parts({'nombre': 'Ana Pérez', 'slug': 'ana-perez'}, text, [], {})['obras'][2]
        self.assertIn('400 a. C.', before)
        self.assertNotIn('-400', before)

    def test_obras_en_tabla_con_original_y_saga_debajo_del_titulo(self):
        obras = [{'titulo': 'Lo santo', 'anio': 1917, 'titulo_original': 'Das <Heilige>', 'saga': 'Ensayos'}, {'titulo': 'Suelta', 'anio': 1920}]
        tabla = builder.tabla_obras(obras, str.upper)
        self.assertIn('<caption id="orden">', tabla)
        self.assertIn('<tr><th scope="row">1917</th><td>LO SANTO<small><i>Das &lt;Heilige&gt;</i> · Ensayos</small></td></tr>', tabla)
        self.assertIn('<td>SUELTA</td>', tabla)

    def test_tabs_link_only_the_sections_that_exist(self):
        """Autor con solo próximas ediciones: las pestañas no enlazan #author-books (pa11y 10/12, Javier González Alcázar).
        Desde el 27/12 las pestañas (ficha_pestanas, como en la ficha de libro) salen de los bloques que se pintan."""
        source = (Path(__file__).resolve().parents[1] / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn("('author-upcoming','Próximas',upcoming_html),('author-books','Libros',items)", source)
        self.assertIn(") if on]", source)


class SoloConPaginaTest(unittest.TestCase):
    """31/12: 2.234 textos de autores sin ningún libro con página, hechos y sin nadie que pudiera leerlos."""

    def test_sin_ningun_libro_con_pagina_no_se_pide_el_texto(self):
        def libro(i, autor, **extra):
            return {'id': i, 'titulo': i, 'estado': 'publicado', 'autores': [autor], 'fecha_publicacion': '2026-01-01', **extra}
        books = [libro('a', 'Visible'), libro('b', 'Visible', titulo='Untitled4687'), libro('c', 'Oculto', titulo='Untitled4687'), libro('d', 'Borrador', estado='borrador')]
        authors = [{'nombre': n, 'slug': n.lower()} for n in ('Visible', 'Oculto', 'Borrador')]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(builder, 'audit_ratings', return_value={}):
            self.assertEqual([a['slug'] for a in rat.pending({'libros': books}, books, authors, {}, Path(d))], ['visible'])


class IndicePrestadoTest(unittest.TestCase):
    """31/12: con el catálogo del carril de libros nadie activaba el índice y cada autor recorría los 50.000 libros."""

    def test_con_catalogo_prestado_queda_activo_el_indice_y_no_se_repite(self):
        data = {'libros': [{'id': 'a', 'estado': 'publicado'}], 'libro_categorias': [{'libro_id': 'a', 'categoria_id': 'c'}]}
        antes = builder.CATEGORY_INDEX
        try:
            with mock.patch.object(rat, 'read_json', return_value={'autores': []}):
                rat.context(ROOT, data)
                activo = builder.CATEGORY_INDEX
                self.assertIs(activo[0], data)
                rat.context(ROOT, data)
                self.assertIs(builder.CATEGORY_INDEX, activo, 'volver a indexar tiraría lo ya calculado')
        finally:
            builder.CATEGORY_INDEX = antes


class LoopTest(unittest.TestCase):
    def run_loop(self, saved, publish_every, fail_after=None):
        from types import SimpleNamespace
        from unittest import mock
        authors = [{'slug': f'a{n}'} for n in range(saved)]
        published = []
        calls = {'n': 0}

        def converse(*_a):
            calls['n'] += 1
            if fail_after is not None and calls['n'] > fail_after:
                raise type('ChatGPTLoginRequired', (Exception,), {})('sesión caída')
            return {}, []

        def pending(_d, _b, _a, state):
            return [a for a in authors if a['slug'] not in state]
        proc = SimpleNamespace(wait=lambda: published.append('final') or 0, poll=lambda: 0)
        args = SimpleNamespace(hours=1, max=99, slug=None, port=0, wait_min=0, publish_every=publish_every)
        with mock.patch.multiple(rat, context=lambda: (None, None, None), pending=pending, amazon_bios=lambda: {},
                                 payload=lambda a, *_x: {'slug': a['slug'], 'libros_en_la_web': []}, converse=converse,
                                 save=lambda p, _t, _e, state, *_x: state.setdefault(p['slug'], 1) or True,
                                 reservar=lambda *_a: True, liberar=lambda *_a: None,
                                 write_json=lambda *_a: None, read_json=lambda *_a: {}),                 mock.patch.object(rat.rt, 'start_publish', lambda: proc), mock.patch.object(rat.rt, 'idle_seconds', lambda _e: 0):
            code = rat.loop(args)
        return code, published

    def test_results_after_the_last_publication_are_published_on_exit(self):
        # Codex, PR #1546: 3 autores con --publish-every 25 no se publicaban nunca.
        self.assertEqual(self.run_loop(3, 25), (0, ['final']))
        self.assertEqual(self.run_loop(3, 0), (0, []))                 # el bucle sin publicación sigue sin publicar
        self.assertEqual(self.run_loop(3, 25, fail_after=2), (2, ['final']))   # sesión caída: lo guardado sale igual



class AutoresDesdeCarriles(unittest.TestCase):
    """Los carriles de libros ociosos escriben fichas de autor: índice de libros, reservas y estado compartido."""

    def test_author_books_index_matches_linear_scan(self):
        books = [{'id': '1', 'titulo': 'A', 'autores': ['Ana', 'Luis']}, {'id': '2', 'titulo': 'B', 'autores': ['Ana']},
                 {'id': '3', 'titulo': 'C', 'autores': ['Ana', 'Ana']}]
        self.assertEqual([b['id'] for b in rat.author_books({'nombre': 'Ana'}, books)],
                         [b['id'] for b in builder._newest_first([b for b in books if 'Ana' in b['autores']])])
        self.assertEqual(rat.author_books({'nombre': 'Nadie'}, books), [])

    def test_reservation_is_exclusive_until_released_or_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertTrue(rat.reservar('ana', out))
            self.assertFalse(rat.reservar('ana', out))
            self.assertTrue(rat.reservar('ana', out, now=os.path.getmtime(out / '.reservas/ana') + rat.RESERVA_S + 1))
            rat.liberar('ana', out)
            self.assertTrue(rat.reservar('ana', out))

    def test_una_ficha_skips_reserved_and_written_authors_and_tags_origin(self):
        authors = [{'slug': s, 'nombre': s} for s in ('hecho', 'ocupado', 'libre')]
        sent = []

        def send(*_a):
            return None
        send.origen = 'copilot-web'

        def fake_converse(p, *_a):
            sent.append(p['slug'])
            return answer(slug=p['slug']), []

        with tempfile.TemporaryDirectory() as tmp:
            out, state = Path(tmp) / 'out', Path(tmp) / 'state.json'
            out.mkdir()
            (out / 'hecho.json').write_text('{}', encoding='utf-8')
            rat.reservar('ocupado', out)
            rat._PENDING.update(at=0.0, rows=[])
            with mock.patch.object(rat, 'context', return_value=({}, [], authors)), \
                    mock.patch.object(rat, 'amazon_bios', return_value={}), \
                    mock.patch.object(rat, 'pending', return_value=authors), \
                    mock.patch.object(rat, 'payload', side_effect=lambda a, *_: {'slug': a['slug'], 'nombre': a['nombre'], 'libros_en_la_web': []}), \
                    mock.patch.object(rat, 'converse', side_effect=fake_converse), \
                    mock.patch.object(rat, 'validate', side_effect=lambda p, t: (t, [])):
                self.assertTrue(rat.una_ficha(send, 9264, 5, out, state))
                self.assertIsNone(rat.una_ficha(send, 9264, 5, out, state))
            self.assertEqual(sent, ['libre'])
            self.assertEqual(json.loads((out / 'libre.json').read_text(encoding='utf-8'))['origen'], 'copilot-web')
            self.assertIn('libre', json.loads(state.read_text(encoding='utf-8')))
            self.assertFalse((out / '.reservas/libre').exists())



class NumeroDeColeccionTest(unittest.TestCase):
    """26/12 (.ci/repaso-final-web-2026-12-25.md, clase 8): biografías con el título crudo de Amazon, «Nueva York: 6
    (La Línea del Horizonte Ediciones, 2026)». El payload quitaba el paréntesis y dejaba suelto el número."""

    def test_el_payload_da_el_titulo_como_se_muestra(self):
        books = [{'titulo': 'Nueva York: 6 (La Línea del Horizonte Ediciones)', 'editorial': 'La Línea del Horizonte'},
                 {'titulo': 'El libro moebius (edición cantos tintados)', 'editorial': 'Alfaguara'}]
        with mock.patch.object(rat, 'author_books', return_value=books),                 mock.patch.object(builder, 'similar_authors', return_value=[]):
            p = rat.payload({'slug': 'catherine-lacey', 'nombre': 'Catherine Lacey'}, {'libros': []}, books, [])
        self.assertEqual([x['titulo'] for x in p['libros_en_la_web']], ['Nueva York', 'El libro moebius'])

    def test_validate_quita_el_numero_suelto(self):
        bio = BIO + ' Publicó Nueva York: 6 (La Línea del Horizonte Ediciones, 2026) y La campaña escarlata: 2 (2014).'
        faq = [{'pregunta': '¿Por dónde empiezo?', 'respuesta': 'Por La campaña escarlata: 2 (2014), la segunda de la trilogía.'}]
        text, _ = rat.validate(PAYLOAD, answer(biografia=bio, faq=faq))
        self.assertIn('Nueva York (La Línea del Horizonte Ediciones, 2026)', text['biografia'])
        self.assertIn('La campaña escarlata (2014).', text['biografia'])
        self.assertNotRegex(json.dumps(text, ensure_ascii=False), r'[^\W\d_]: \d+ \(')

    def test_no_toca_horas_versiculos_ni_titulos_con_numero(self):
        for texto in ('A las 10: 30 (hora de Madrid).', 'Juan 3: 16 (versículo).', 'Publicó 1984 (1949) y Tomo 2 (2001).'):
            self.assertEqual(rat.sin_numero_de_coleccion(texto), texto)

    def test_el_titulo_de_una_fuente_tampoco_lleva_el_numero_de_coleccion(self):
        fuentes = [{'titulo': 'Ana Pérez: El río: 1 (Inspectora Sanz) - Iberlibro', 'url': 'https://www.iberlibro.com/ana-perez-rio'}, *answer()['fuentes']]
        limpio, _ = rat.validate(PAYLOAD, answer(fuentes=fuentes))
        self.assertIn('Ana Pérez: El río (Inspectora Sanz) - Iberlibro', [f['titulo'] for f in limpio['fuentes']])

    def test_ningun_texto_publicado_lleva_el_numero_de_coleccion(self):
        malos = {}
        for f in sorted((ROOT / 'data/reading-author-texts').glob('*.json')):
            # El título de una página citada como fuente es de esa web, no nuestro.
            crudo = json.dumps({k: v for k, v in json.loads(f.read_text(encoding='utf-8')).items() if k != 'fuentes'}, ensure_ascii=False)
            if rat.NUMERO_DE_COLECCION.search(crudo):
                malos[f.name] = rat.NUMERO_DE_COLECCION.search(crudo).group(0)
        self.assertEqual(malos, {})


if __name__ == '__main__':
    unittest.main()
