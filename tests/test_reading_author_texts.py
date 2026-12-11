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

    def test_promotion_links_and_short_bio_are_errors(self):
        _, errors = rat.validate(PAYLOAD, answer(intro=INTRO + ' Una autora imprescindible.', biografia='Corta en https://x.es'), year=2026)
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


class ReviewTurnTest(unittest.TestCase):
    def run_turns(self, replies, mode='instant'):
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
                text, errors = rat.converse(PAYLOAD, 9261, 1, send=send)
        finally:
            rat.rt.instant_power = original
        return text, errors, sent

    def test_instant_pide_una_revision_y_la_usa_si_sigue_limpia(self):
        mejor = answer(intro=INTRO.replace('cada dos años', 'cada tres años'))
        text, errors, sent = self.run_turns([json.dumps(answer()), json.dumps(mejor)])
        self.assertEqual((errors, sent), ([], [rat.REVIEW_PROMPT]))
        self.assertIn('cada tres años', text['intro'])

    def test_una_revision_rota_no_pisa_la_ficha_valida(self):
        for mala in ('no he podido', json.dumps(answer(biografia='Corta')), json.dumps({'slug': 'ana-perez', 'identificado': False})):
            text, errors, sent = self.run_turns([json.dumps(answer()), mala])
            self.assertEqual((errors, len(sent), text['intro']), ([], 1, INTRO))

    def test_high_no_gasta_un_turno_en_revisar(self):
        self.assertEqual(self.run_turns([json.dumps(answer())], mode='high')[2], [])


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

    def test_sections_link_catalogue_books_and_amazon_with_tag(self):
        text, _ = rat.validate(PAYLOAD, answer(), year=2026)
        text['fecha_revision'] = '2026-11-23'
        a = {'nombre': 'Ana Pérez', 'slug': 'ana-perez'}
        book = {'id': 'isbn-9788400000001', 'titulo': 'La niebla (Edición especial)', 'slug': 'la-niebla'}
        nav, before, after = builder.author_text_sections(a, text, [book], {'Luis Gómez': {'nombre': 'Luis Gómez', 'slug': 'luis-gomez'}})
        self.assertIn('href="#sagas"', nav)
        self.assertIn('href="' + builder.url(book) + '"', before)  # obra del catálogo: a su ficha
        self.assertIn('tag=davidporto-21', before)  # «El río» no está: búsqueda de Amazon con el tag
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', before)
        self.assertIn('/autores/luis-gomez/', after)
        self.assertIn('Revisado el 23 de noviembre de 2026', after)

    def test_ancient_work_shows_bc_label(self):
        text, _ = rat.validate(PAYLOAD, answer(obras=[{'titulo': 'Tao Te King', 'anio': -400}], sagas=[]), year=2026)
        _, before, _ = builder.author_text_sections({'nombre': 'Ana Pérez', 'slug': 'ana-perez'}, text, [], {})
        self.assertIn('400 a. C.', before)
        self.assertNotIn('-400', before)

    def test_index_links_only_the_editions_section_that_exists(self):
        """Autor con solo próximas ediciones: el índice no enlaza #author-books (pa11y 10/12, Javier González Alcázar)."""
        text, _ = rat.validate(PAYLOAD, answer(), year=2026)
        a = {'nombre': 'Ana Pérez', 'slug': 'ana-perez'}
        book = {'id': 'isbn-9788400000001', 'titulo': 'La niebla', 'slug': 'la-niebla'}
        nav, _, _ = builder.author_text_sections(a, text, [book], {}, ('author-upcoming', 'Próximas ediciones'))
        self.assertIn('href="#author-upcoming"', nav)
        self.assertNotIn('#author-books', nav)
        nav, _, _ = builder.author_text_sections(a, text, [book], {}, None)
        self.assertNotIn('#author-books', nav)
        self.assertNotIn('#author-upcoming', nav)
        source = (Path(__file__).resolve().parents[1] / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn("('author-books','Ediciones en España') if items else", source)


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
        with mock.patch.multiple(rat, context=lambda: (None, None, None), pending=pending,
                                 payload=lambda a, *_x: {'slug': a['slug'], 'libros_en_la_web': []}, converse=converse,
                                 save=lambda p, _t, _e, state: state.setdefault(p['slug'], 1) or True,
                                 write_json=lambda *_a: None, read_json=lambda *_a: {}),                 mock.patch.object(rat.rt, 'start_publish', lambda: proc), mock.patch.object(rat.rt, 'idle_seconds', lambda _e: 0):
            code = rat.loop(args)
        return code, published

    def test_results_after_the_last_publication_are_published_on_exit(self):
        # Codex, PR #1546: 3 autores con --publish-every 25 no se publicaban nunca.
        self.assertEqual(self.run_loop(3, 25), (0, ['final']))
        self.assertEqual(self.run_loop(3, 0), (0, []))                 # el bucle sin publicación sigue sin publicar
        self.assertEqual(self.run_loop(3, 25, fail_after=2), (2, ['final']))   # sesión caída: lo guardado sale igual


if __name__ == '__main__':
    unittest.main()
