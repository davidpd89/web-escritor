"""Texto propio de las películas y series de los libros: qué obras entran, qué se acepta y cómo se reparte entre las IA."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def carga(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


st = carga('reading_screen_texts_test', 'scripts/reading-screen-texts.py')
LIBROS = [{'id': 'a', 'estado': 'publicado', 'titulo': 'Reina Roja', 'autores': ['Juan Gómez-Jurado']},
          {'id': 'b', 'estado': 'publicado', 'titulo': 'Loba Negra', 'autores': ['Juan Gómez-Jurado']},
          {'id': 'c', 'estado': 'borrador', 'titulo': 'Rey Blanco', 'autores': ['Juan Gómez-Jurado']}]
DATOS = {'libros': {'a': {'libro': ['Q1']}, 'b': {'saga': ['Q1']}, 'c': {'libro': ['Q2']}},
         'obras': {'Q1': {'nombre': 'Reina Roja', 'piezas': [{'id': 'Q9', 'tipo': 'Serie', 'titulo': 'Reina Roja', 'anio': 2024, 'asin': 'B0'}],
                          'musica': [{'asin': 'B1', 'titulo': 'Reina Roja (BSO)'}]},
                   'Q2': {'nombre': 'Rey Blanco', 'piezas': [{'id': 'Q8', 'tipo': 'Serie', 'titulo': 'Rey Blanco', 'anio': 2026}]}}}
FRASE = 'La serie sitúa la investigación de Antonia Scott en Madrid y reúne en siete episodios la trama del primer libro. '


def respuesta(**cambios):
    return {'slug': 'q1', 'identificado': True, 'intro': 'Reina Roja es la novela de Juan Gómez-Jurado en la que se basa la serie de 2024. ' + FRASE,
            'diferencias': FRASE * 5, 'leer_o_ver': FRASE * 2, 'piezas': [{'id': 'Q9', 'texto': FRASE * 2}, {'id': 'Q7', 'texto': FRASE * 2}],
            'musica': FRASE, 'faq': [{'pregunta': '¿Cuántos episodios tiene la serie?', 'respuesta': 'La primera temporada tiene siete episodios.'},
                                     {'pregunta': '¿Qué libro adapta?', 'respuesta': 'La primera temporada adapta la novela Reina Roja.'}],
            'fuentes': [{'titulo': 'Wikipedia', 'url': 'https://es.wikipedia.org/wiki/Reina_Roja_(serie)'},
                        {'titulo': 'FilmAffinity', 'url': 'https://www.filmaffinity.com/es/film123.html'}], **cambios}


class TextosDePantalla(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / 'data').mkdir()
        (self.dir / st.DATOS).write_text(json.dumps(DATOS), encoding='utf-8')
        self.obra, = st.obras_adaptadas(LIBROS, self.dir)

    def test_solo_obras_con_libros_en_la_web_y_sin_datos_de_tienda(self):
        self.assertEqual((self.obra['slug'], [b['titulo'] for b in self.obra['libros_en_la_web']]), ('q1', ['Reina Roja', 'Loba Negra']))
        self.assertNotIn('asin', self.obra['adaptaciones'][0])
        self.assertEqual(self.obra['bandas_sonoras'], ['Reina Roja (BSO)'])

    def test_ni_nombra_peliculas_para_adultos(self):
        self.assertEqual(st.validate(self.obra, respuesta())[1], [])
        for frase in ('También existe una producción pornográfica de 1978.', 'Batgirl XXX es una parodia de 2012.'):
            self.assertTrue(st.validate(self.obra, respuesta(leer_o_ver=FRASE * 2 + frase))[1], frase)

    def test_la_misma_obra_repartida_en_wikidata_es_una_sola_ficha(self):
        libros = [{'id': 'a', 'estado': 'publicado', 'titulo': 'El Principito', 'autores': ['Antoine de Saint-Exupéry']},
                  {'id': 'b', 'estado': 'publicado', 'titulo': 'El principito: Incluye las acuarelas del autor', 'autores': ['Antoine De Saint-Exupéry']},
                  {'id': 'c', 'estado': 'publicado', 'titulo': 'El principito', 'autores': ['Otra Persona']}]
        def obra(n):
            return {'piezas': [{'id': n, 'tipo': 'Película', 'titulo': 'El principito', 'anio': 2015}]}
        (self.dir / st.DATOS).write_text(json.dumps({'libros': {'a': {'libro': ['Q1']}, 'b': {'libro': ['de-Q2']}, 'c': {'libro': ['Q3']}},
                                                     'obras': {'Q1': obra('P1'), 'de-Q2': obra('P2'), 'Q3': obra('P3')}}), encoding='utf-8')
        fichas = {p['slug']: p for p in st.obras_adaptadas(libros, self.dir)}
        self.assertEqual(sorted(fichas), ['q1', 'q3'])
        self.assertEqual((fichas['q1']['obras'], [x['id'] for x in fichas['q1']['adaptaciones']]), (['Q1', 'de-Q2'], ['P1', 'P2']))
        self.assertNotIn('de-Q2', st.build_prompt(fichas['q1']))

    def test_acepta_la_ficha_y_quita_lo_que_no_esta_en_la_lista(self):
        texto, errores = st.validate(self.obra, respuesta())
        self.assertEqual(errores, [])
        self.assertEqual([p['id'] for p in texto['piezas']], ['Q9'])

    def test_rechaza_sin_fuentes_sin_nombrar_la_obra_o_sin_piezas(self):
        for cambio, aviso in (({'fuentes': []}, 'fuentes'), ({'intro': FRASE * 2}, 'intro'), ({'piezas': []}, 'piezas')):
            self.assertTrue(any(e.startswith(aviso) for e in st.validate(self.obra, respuesta(**cambio))[1]), aviso)

    def test_guarda_no_repite_y_vuelve_con_una_adaptacion_nueva(self):
        def chat(prompt, port, wait, follow_up):
            self.assertIn('Loba Negra', prompt)
            follow_up('```json\n' + json.dumps(respuesta(), ensure_ascii=False) + '\n```', 1)
        out, estado = self.dir / 'out', self.dir / 'state.json'
        with mock.patch.object(st, '_obras', return_value=[self.obra]):
            self.assertTrue(st.una_ficha(chat, 1, 1, out, estado))
            self.assertIsNone(st.una_ficha(chat, 1, 1, out, estado))
            otra = {**self.obra, 'adaptaciones': [*self.obra['adaptaciones'], {'id': 'Q5', 'titulo': 'Loba Negra'}]}
            self.assertEqual(st.pendientes([otra], {}, out), [otra])

    def test_la_frase_que_habla_del_encargo_se_quita_antes_de_guardar(self):
        ficha, errores = st.validate(self.obra, respuesta(diferencias=FRASE * 6 + 'El JSON de referencia recoge por error el año 2002.'))
        self.assertEqual(errores, [])
        self.assertNotIn('JSON', ficha['diferencias'])

    def test_una_guardada_que_ya_no_pasa_el_control_se_vuelve_a_pedir(self):
        """29/12: «El acontecimiento» se publicó sin una tilde en la presentación; con la regla nueva la cola la recupera sola."""
        with tempfile.TemporaryDirectory() as tmp:
            out, ficha = Path(tmp), Path(tmp) / 'q1.json'
            comun = {'fuente_hash': st.source_hash(self.obra), 'fecha_revision': st.datetime.now(st.ZoneInfo('Europe/Madrid')).isoformat()}
            ficha.write_text(json.dumps(respuesta(**comun)), encoding='utf-8')
            self.assertEqual(st.pendientes([self.obra], {}, out), [])
            mala = respuesta(**{**comun, 'fecha_revision': st.datetime.now(st.ZoneInfo('Europe/Madrid')).isoformat()})
            mala['intro'] = ('Reina Roja es la novela de Juan Gomez-Jurado en la que se basa la serie, y tambien la pelicula posterior. La '
                             'adaptacion situa en Madrid la investigacion de Antonia Scott y reune en siete episodios la trama del libro. '
                             'Se estreno en 2024 con Vicky Luengo y Hovik Keuchkerian.')
            ficha.write_text(json.dumps(mala), encoding='utf-8')
            self.assertEqual(st.pendientes([self.obra], {}, out), [self.obra])
            self.assertEqual(st.pendientes([self.obra], {'q1': {'hash': comun['fuente_hash'], 'intentos': st.MAX_ATTEMPTS}}, out), [])
            # Reescrita el mismo día con la misma fecha: el suspenso guardado no puede tapar la corrección.
            ficha.write_text(json.dumps({**mala, 'intro': respuesta()['intro']}), encoding='utf-8')
            self.assertEqual(st.pendientes([self.obra], {}, out), [])

    def test_el_ciclo_da_la_mitad_de_los_turnos_a_las_sagas(self):
        rt = st.rt
        self.assertEqual([rt.tipo_de_turno(n) for n in range(1, 10)],
                         ['saga', 'autor', 'saga', 'editorial', 'saga', 'pantalla', 'saga', 'lugares', 'saga'])

    def test_una_lista_corta_gastada_no_pide_otro_relevo(self):
        """27/12: con 260 sellos por escribir, la lista sale corta siempre; pedir otro relevo al gastarla sería no parar de prepararlos."""
        rt = st.rt
        ahora = rt.datetime.now(rt.ZoneInfo('Europe/Madrid'))
        def pide(gastadas, sellos):
            relevo = SimpleNamespace(actual={'fichas': {'autor': ['a'] * 5, 'editorial': ['e'] * sellos}}, cola=[], total=0, creado=rt.time.time(),
                                     dia=str(ahora.date()), prestado=lambda: False, sin_fichas=lambda t: t in gastadas)
            carril = SimpleNamespace(relevo=relevo, args=SimpleNamespace(intercalar=1))
            return next(c for c in vars(rt).values() if hasattr(c, 'necesita_relevo')).necesita_relevo(carril, 10 ** 6)
        self.assertFalse(pide({'editorial'}, 3))
        self.assertTrue(pide({'editorial'}, rt.RELEVO_FICHAS))
        self.assertTrue(pide({'editorial', 'autor'}, 3))


if __name__ == '__main__':
    unittest.main()
