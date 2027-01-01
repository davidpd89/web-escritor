"""Servicios de Amazon por libro (película, banda sonora, estudiantes, listas): solo donde los hay de verdad."""
import importlib
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import extras_amazon as extras  # noqa: E402
import libros_en_pantalla as pantalla  # noqa: E402

HOY, TAG = '2026-12-27', 'davidporto-21'
CINE = {'id': 'F1', 'titulo': 'Mujercitas', 'anio': 2019, 'tipo': 'Película', 'direccion': ['Greta Gerwig'], 'reparto': ['Saoirse Ronan', 'Emma Watson'],
        'minutos': 135, 'original': 'Little Women', 'asin': 'B0CBLFGBBW', 'prime': True, 'visto': HOY}
IMAGEN = 'https://m.media-amazon.com/images/I/81abc._UL480_.jpg'
VIEJA = {'id': 'F2', 'titulo': 'Las cuatro hermanitas', 'anio': 1933, 'tipo': 'Película'}
SERIE = {'id': 'F3', 'titulo': 'Juego de tronos', 'anio': 2011, 'tipo': 'Serie'}
DATOS = {'obras': {'Q1': {'nombre': 'Mujercitas', 'piezas': [VIEJA, CINE], 'musica': [{'asin': 'B0092LKAYO', 'titulo': 'Little Women (Soundtrack)', 'visto': HOY}]},
                   'Q2': {'nombre': 'Canción de hielo y fuego', 'piezas': [SERIE]}},
         'libros': {'isbn-1': {'libro': ['Q1']}, 'isbn-3': {'saga': ['Q2']}}}
FAMILIA = ['Salud, familia y desarrollo personal > Familia y relaciones']


def libro(titulo='Mujercitas', rutas=(), clave='isbn-1', **mas):
    return {'id': clave, 'titulo': titulo, 'categorias_amazon': list(rutas), **mas}


def pieza(titulos, anios, tipo='Película', fama=5):
    return {'titulos': dict(zip(('es', 'en'), titulos)), 'anios': set(anios), 'tipo': tipo, 'fama': fama}


class Extras(unittest.TestCase):
    def setUp(self):
        parche = mock.patch.object(extras, '_datos', lambda raiz: DATOS)
        parche.start()
        self.addCleanup(parche.stop)

    def test_pelicula_con_su_enlace_y_la_prueba_de_prime(self):
        html = extras.bloque(libro(), TAG, HOY)
        self.assertIn('https://www.amazon.es/dp/B0CBLFGBBW?tag=davidporto-21', html)
        self.assertIn('Película incluida con Prime', html)
        self.assertIn('/pruebaprime?tag=davidporto-21', html)
        # Primero el alta y debajo la película (David, 01/01/2027).
        self.assertLess(html.index('/pruebaprime?'), html.index('/dp/B0CBLFGBBW'))

    def test_todo_enlace_lleva_la_etiqueta_y_va_marcado_como_publicidad(self):
        rutas = [extras.UNIVERSIDAD + ' > Derecho']
        html = (extras.bloque(libro(rutas=rutas), TAG, HOY) + extras.seccion(libro(), 'Mujercitas', TAG, HOY) + extras.avisos_filtro(TAG)
                + extras.bloque(libro('Mi agenda de embarazo', FAMILIA, 'x'), TAG, HOY))
        enlaces = re.findall(r'<a [^>]*>', html)
        self.assertGreater(len(enlaces), 8)
        for a in enlaces:
            self.assertRegex(a, r'href="https://www\.amazon\.es/[^"?]+\?tag=davidporto-21"')
            self.assertIn('rel="sponsored nofollow noopener noreferrer"', a)

    def test_incluida_con_prime_caduca(self):
        html = extras.bloque(libro(), TAG, '2027-04-01') + extras.seccion(libro(), 'Mujercitas', TAG, '2027-04-01')
        self.assertIn('Película en Prime Video', html)
        self.assertNotIn('ncluida', html)
        self.assertNotIn('pruebaprime', html)

    def test_sin_etiqueta_o_sin_nada_propio_no_hay_bloque(self):
        self.assertEqual(extras.bloque(libro(), '', HOY), '')
        self.assertEqual(extras.bloque(libro(clave='isbn-2'), TAG, HOY), '')
        self.assertEqual(extras.seccion(libro(clave='isbn-2'), 'Otro', TAG, HOY), '')
        self.assertEqual(extras.titulo_seccion(libro(clave='isbn-2')), '')

    def test_seccion_con_todas_las_adaptaciones(self):
        html = extras.seccion(libro(), 'Mujercitas', TAG, HOY)
        self.assertIn('Mujercitas en la pantalla', html)
        self.assertLess(html.index('Mujercitas (2019)'), html.index('Las cuatro hermanitas (1933)'))  # la que se puede ver, delante
        for dato in ('Greta Gerwig', 'Saoirse Ronan y Emma Watson', '2 h 15 min', 'Título original: Little Women'):
            self.assertIn(dato, html)
        self.assertEqual(html.count('bk-pantalla__ver'), 1)
        self.assertEqual(extras.titulo_seccion(libro()), 'Películas')

    def test_caratula_solo_si_la_hay_y_sin_repetir_enlace_para_lectores(self):
        cartel = {**CINE, 'imagen': IMAGEN}
        html = extras.lista_piezas([cartel, VIEJA], TAG, HOY)
        self.assertEqual(html.count(f'src="{IMAGEN}"'), 1)
        self.assertEqual(html.count('is-sin-cartel'), 1)
        self.assertRegex(html, r'<a class="bk-pantalla__cartel"[^>]*tabindex="-1" aria-hidden="true"')
        self.assertNotIn('<a class="bk-pantalla__cartel"', extras.lista_piezas([cartel], '', HOY))
        self.assertIn('is-sin-cartel', extras.lista_piezas([cartel, VIEJA], TAG, HOY))
        self.assertNotIn('is-sin-cartel', extras.lista_piezas([VIEJA], TAG, HOY))  # ninguna con carátula: sin huecos

    def test_el_alta_de_prime_va_aparte_y_solo_si_hay_algo_incluido(self):
        self.assertEqual(extras.lista_piezas([CINE, CINE], TAG, HOY).count('bk-pantalla__alta'), 1)
        self.assertNotIn('bk-pantalla__alta', extras.lista_piezas([VIEJA], TAG, HOY))
        self.assertNotIn('bk-pantalla__alta', extras.lista_piezas([CINE], TAG, '2027-04-01'))

    def test_la_politica_de_imagenes_se_abre_solo_donde_hay_caratulas(self):
        shell = importlib.import_module('build-site-shell')
        pagina = '<html><head><meta charset="utf-8"></head><body>%s</body></html>'
        self.assertIn('img-src \'self\' https://m.media-amazon.com', shell.apply_public_csp(pagina % f'<img src="{IMAGEN}">', 'x/index.html'))
        self.assertNotIn('m.media-amazon.com', shell.apply_public_csp(pagina % '', 'x/index.html'))

    def test_muchas_adaptaciones_en_desplegable(self):
        for cuantas, plegadas in ((4, 0), (6, 3)):
            with mock.patch.object(extras, 'en_pantalla', lambda b, n=cuantas: {'piezas': [VIEJA] * n, 'musica': [], 'saga': ''}):
                html = extras.seccion(libro(), 'Mujercitas', TAG, HOY)
            self.assertEqual(html.count('<li>'), cuantas)
            self.assertEqual(html.partition('<details>')[2].count('<li>'), plegadas)

    def test_la_serie_de_la_saga_no_se_atribuye_al_tomo(self):
        tomo = libro('Festín de cuervos', clave='isbn-3', autores=['George R. R. Martin'], saga_amazon={'nombre': 'Canción de hielo y fuego', 'numero': 4})
        self.assertIn('Canción de hielo y fuego en la pantalla', extras.seccion(tomo, 'Festín de cuervos', TAG, HOY))
        self.assertEqual(extras.pregunta(tomo, 'Festín de cuervos', HOY)[0], '¿Hay serie de la saga «Canción de hielo y fuego»?')
        self.assertEqual(extras.titulo_seccion(tomo), 'Serie')
        self.assertEqual(extras.bloque(tomo, TAG, HOY), '')  # sin enlace en Prime Video no hay botón

    def test_pregunta_solo_si_hay_pelicula(self):
        pregunta, respuesta = extras.pregunta(libro(), 'Mujercitas', HOY)
        self.assertEqual(pregunta, '¿Hay película de Mujercitas?')
        self.assertIn('En Prime Video está «Mujercitas» (2019)', respuesta)
        self.assertIsNone(extras.pregunta(libro(clave='isbn-2'), 'Otro', HOY))

    def test_filtros_y_avisos_van_a_la_par(self):
        self.assertEqual(extras.tokens(libro()), [('pantalla', v) for v in (extras.EN_PANTALLA, extras.CON_MUSICA)])
        casillas = {f'{grupo}={v}' for grupo, _t, valores in extras.GRUPOS for v, _n in valores}
        self.assertEqual(casillas, {a[0] for a in extras.AVISOS} - {'tipo=universitarios'})

    def test_pelicula_fuera_de_prime_solo_en_su_vista_y_sin_vender(self):
        fila = extras.fila_tarjeta(libro(clave='isbn-3', saga='Canción'), TAG, HOY, '/recomendaciones/juego/')
        self.assertIn('<li hidden data-cell-format="pantalla" data-cell-view="pantalla:con-adaptacion">', fila)
        self.assertIn('href="/recomendaciones/juego/#en-la-pantalla"', fila)
        self.assertNotIn('amazon.es', fila)
        self.assertNotIn('data-ver-href', fila)
        con_prime = extras.fila_tarjeta(libro(), TAG, HOY, '/x/')
        self.assertIn('data-ver-href', con_prime)
        self.assertNotIn('/x/#en-la-pantalla', con_prime)

    def test_nacimiento_en_guias_y_primeros_libros(self):
        for uno in (libro('Mi agenda de embarazo', FAMILIA), libro('MI MANZANITA. Libro de tela. (LIBROS PARA BEBÉS)', ['Infantil']),
                    libro('Toca, toca', ['Infantil > Animales'], edad_recomendada='de 0 a 3 años'),
                    libro('Somos la leche', FAMILIA, sinopsis_completa='lactancia ' * 6)):
            self.assertTrue(extras.lista_nacimiento(uno), uno['titulo'])

    def test_nacimiento_nunca_en_duelo_ni_en_cuentos_con_bebes(self):
        for titulo in ('Maternidad, Duelo Perinatal y Protección Laboral', 'Bebés que no llegan: la pérdida gestacional',
                       'Cómo quedarse embarazada de forma natural', 'El negocio de los bebés: La gestación subrogada', 'El pájaro que bebe lágrimas'):
            self.assertFalse(extras.lista_nacimiento(libro(titulo, FAMILIA)), titulo)
        self.assertFalse(extras.lista_nacimiento(libro('Brazos vacíos', FAMILIA, sinopsis_completa='bebé ' * 8 + 'un duelo')))
        self.assertFalse(extras.lista_nacimiento(libro('Erizos Bebés (El Principio de los)', ['Infantil > Animales y mascotas > Mamíferos'])))

    def test_boda_no_sale_en_novelas(self):
        self.assertTrue(extras.lista_boda(libro('Guía de supervivencia nupcial: Organiza tu boda paso a paso')))
        for titulo in ('La novia gitana', 'Bodas de sangre: Edición para ESO', 'Tu boda, mi secreto: 3260 (Bianca)'):
            self.assertFalse(extras.lista_boda(libro(titulo)), titulo)


class Cruce(unittest.TestCase):
    def obras(self, **tablas):
        base = {'relacion': [{'f': 'F1', 'tipo': 'Q11424', 'w': 'Q1'}], 'titulos': [{'f': 'F1', 'i': 'es', 'l': 'Blade Runner (película)'}],
                'estrenos': [{'f': 'F1', 'l': '1982-06-25'}], 'fama': [{'f': 'F1', 'l': '90'}], 'autores': [{'w': 'Q1', 'l': 'Philip K. Dick'}],
                'nombres': [{'w': 'Q1', 'i': 'es', 'l': '¿Sueñan los androides con ovejas eléctricas?'}]}
        return pantalla.adaptaciones({k: {'filas': v} for k, v in {**base, **tablas}.items()})

    def casar(self, obras, *libros):
        with mock.patch('portada_provisional.en_la_web', lambda b: True):
            return pantalla.cruce(obras, [{'estado': 'publicado', **b} for b in libros])

    def test_encuentra_la_que_se_llama_de_otra_forma(self):
        hallado = self.casar(self.obras(), {'id': 'a', 'titulo': '¿Sueñan los androides con ovejas eléctricas?', 'autores': ['Philip K. Dick']},
                             {'id': 'b', 'titulo': 'Blade Runner: edición ilustrada', 'autores': ['Philip K. Dick']},
                             {'id': 'c', 'titulo': 'Blade Runner', 'autores': ['Otra Persona']})
        self.assertEqual(hallado, {'a': {'libro': ['Q1']}, 'b': {'libro': ['Q1']}})

    def test_ni_parodias_porno(self):
        """28/12: Wikidata da por adaptaciones de Batman dos películas porno."""
        for tabla in ({'titulos': [{'f': 'F1', 'i': 'en', 'l': 'Blade Runner XXX: A Porn Parody'}]}, {'adultos': [{'f': 'F1', 'l': 'sí'}]}):
            self.assertEqual(self.obras(**tabla)['Q1']['piezas'], {}, tabla)
        self.assertTrue(self.obras(titulos=[{'f': 'F1', 'i': 'es', 'l': 'Sexo, mentiras y cintas de vídeo'}])['Q1']['piezas'])

    def test_el_genero_de_wikidata_aparta_las_porno(self):
        """28/12: Alicia, Harry Potter y Cincuenta sombras llevaban una; «La novia ensangrentada» es cine de terror."""
        def con(genero):
            return {'claims': {'P136': [{'mainsnak': {'datavalue': {'value': {'id': genero}}}}]}}
        obras = {'F1': con('Q185529'), 'F2': con('Q16254232'), 'F3': con('Q128145358'), 'F4': con('Q599558'), 'Q3210561': con('Q185529')}
        with mock.patch.object(pantalla, 'entidades', lambda ids, props: obras if 'claims' in props else {}):
            self.assertEqual({f['f'] for f in pantalla.detalles_api(obras)['adultos']}, {'F1', 'F2', 'F3'})

    def test_titulo_original_el_del_pais_no_el_ingles(self):
        """29/12: 359 películas de fuera enseñaban su nombre en inglés: «La chica de nieve», «The Snow Girl»."""
        def con(pais, *titulos):
            return {'claims': {'P495': [{'mainsnak': {'datavalue': {'value': {'id': pais}}}}],
                               'P1476': [{'mainsnak': {'datavalue': {'value': {'text': t, 'language': i}}}} for t, i in titulos]}}
        obras = {'F1': con('Q142', ('Au revoir là-haut', 'fr')), 'F2': con('Q29', ('Alhambrako giltza', 'eu'), ('El embrujo del sur', 'es')),
                 'F3': con('Q183', ('El diario de Ana Frank', 'es'), ('Das Tagebuch der Anne Frank', 'de')), 'F4': con('Q142')}
        with mock.patch.object(pantalla, 'entidades', lambda ids, props: obras if 'claims' in props else {}):
            leidos = pantalla.leer_detalles({k: {'filas': v} for k, v in pantalla.detalles_api(obras).items()})
        self.assertEqual({k: v['original'] for k, v in leidos.items()},
                         {'F1': 'Au revoir là-haut', 'F2': 'El embrujo del sur', 'F3': 'Das Tagebuch der Anne Frank'})

    def test_titulo_original_solo_si_se_sabe(self):
        def original(titulo, ingles, **detalles):
            obra = {'nombre': 'X', 'propios': set(), 'titulos': set(), 'piezas': {'A': pieza((titulo, ingles), [2000])}}
            return pantalla.ficha_obra(obra, {'A': detalles}, {})['piezas'][0].get('original')
        self.assertEqual(original('Nos vemos allá arriba', 'See You Up There', pais=['Francia'], original='Au revoir là-haut'), 'Au revoir là-haut')
        self.assertEqual(original('Mujercitas', 'Little Women', pais=['Estados Unidos']), 'Little Women')
        self.assertEqual(original('Lo bello y lo triste', '', pais=['Japón'], original='美しさと哀しみと'), '美しさと哀しみと')
        self.assertIsNone(original('La chica de nieve', 'The Snow Girl', pais=['España'], original='La chica de nieve'))
        self.assertIsNone(original('La ascensión', 'The Ascent', pais=['Unión Soviética']))
        self.assertIsNone(original('La ascensión', 'The Ascent'))

    def test_ni_sin_estrenar_ni_sin_articulo(self):
        for tabla in ({'estrenos': [{'f': 'F1', 'l': '2999-01-01'}]}, {'fama': []}):
            self.assertEqual(self.obras(**tabla)['Q1']['piezas'], {}, tabla)

    def test_los_tomos_llevan_la_serie_de_su_saga(self):
        obras = self.obras(tomos=[{'w': 'Q1', 'l': 'Ubik'}])
        self.assertEqual(self.casar(obras, {'id': 'a', 'titulo': 'Ubik', 'autores': ['Philip K. Dick']}), {'a': {'saga': ['Q1']}})

    def test_la_saga_delante_del_titulo(self):
        self.assertLessEqual({'en llamas', 'juegos del hambre'}, pantalla.claves('Los Juegos del Hambre 2 - En llamas'))

    def test_mismo_autor(self):
        self.assertTrue(pantalla.mismo_autor('Louisa May Alcott', 'Louisa Alcott'))
        self.assertFalse(pantalla.mismo_autor('Alcott', 'Louisa May Alcott'))
        self.assertFalse(pantalla.mismo_autor('Charlotte Brontë', 'Emily Brontë'))


class EnAmazon(unittest.TestCase):
    def test_solo_vale_el_mismo_titulo_y_anio(self):
        p = pieza(('Mujercitas', 'Little Women'), [2019])
        self.assertTrue(pantalla.casa_video({'titulo': 'Mujercitas', 'anio': 2019}, p))
        for titulo, anio in (('Mujercitas', 1994), ('La Navidad de una mujercita', 2019), ('Mujercitas', None)):
            self.assertFalse(pantalla.casa_video({'titulo': titulo, 'anio': anio}, p), titulo)

    def test_la_pelicula_que_se_llama_como_el_libro(self):
        p, hallado = pieza(('Canción de Navidad', 'A Christmas Carol'), [1984]), {'titulo': 'Un cuento de Navidad', 'anio': 1984}
        self.assertTrue(pantalla.casa_video(hallado, p, {'cuento de navidad'}))
        self.assertFalse(pantalla.casa_video({**hallado, 'anio': 2009}, p, {'cuento de navidad'}))

    def test_temporada_de_una_serie(self):
        p = pieza(('Los Buddenbrook', 'Buddenbrooks'), [2008], 'Miniserie')
        self.assertTrue(pantalla.casa_video({'titulo': 'Los Buddenbrook - Temporada 1', 'anio': 2008}, p))
        self.assertFalse(pantalla.casa_video({'titulo': 'Los Buddenbrook', 'anio': 1979}, p))

    def test_banda_sonora(self):
        p = pieza(('Drácula, de Bram Stoker', "Bram Stoker's Dracula"), [1992])
        self.assertTrue(pantalla.casa_musica({'titulo': "Bram Stoker's Dracula: Original Motion Picture Soundtrack"}, p))
        self.assertFalse(pantalla.casa_musica({'titulo': 'Dracula Untold (Original Motion Picture Soundtrack)'}, p))
        for otra in ('Dracula (From "Flashdance" Soundtrack)', "Dracula (From '100 Dinge' Soundtrack)", 'Dracula (Original Theater Soundtrack)'):
            self.assertFalse(pantalla.casa_musica({'titulo': otra}, p), otra)

    def test_el_disco_de_una_serie_no_es_de_la_pelicula(self):
        nombres = ('El proceso', 'The Trial')
        for titulo in ('The Trial (Original Television Soundtrack)', 'The Trial: Music From The HBO Original Series', 'The Trial (Season 2)'):
            self.assertFalse(pantalla.casa_musica({'titulo': titulo}, pieza(nombres, [1962], 'Película')), titulo)
            self.assertTrue(pantalla.casa_musica({'titulo': titulo}, pieza(nombres, [2023], 'Serie')), titulo)
        # Amazon rotula así muchas series: no se descarta.
        self.assertTrue(pantalla.casa_musica({'titulo': 'The Trial (Motion Picture Soundtrack)'}, pieza(nombres, [2019], 'Serie')))
        self.assertTrue(pantalla.casa_musica({'titulo': 'The Trial (Soundtrack from the Netflix Film)'}, pieza(nombres, [1962], 'Película')))

    def test_primero_la_que_se_llama_como_el_libro(self):
        obra = {'nombre': 'Don Quijote', 'propios': {'don quijote de la mancha'}, 'titulos': {'don quijote de la mancha'},
                'piezas': {'A': pieza(('Donkey Xote', 'Donkey Xote'), [2007]), 'B': pieza(('El caballero Don Quijote', ''), [2002])}}
        cache = {'v:donkey xote': {'fecha': HOY, 'r': [{'asin': 'B1', 'titulo': 'Donkey Xote', 'anio': 2007, 'prime': True},
                                                      {'asin': 'B2', 'titulo': 'El caballero Don Quijote', 'anio': 2002, 'prime': True}]}}
        self.assertEqual([p['asin'] for p in pantalla.ficha_obra(obra, {}, cache)['piezas']], ['B2', 'B1'])

    def test_titulo_en_espanol_y_sin_gritos(self):
        obra = {'nombre': 'X', 'propios': {'asistenta'}, 'titulos': {'asistenta', 'casa de los espiritus'},
                'piezas': {'A': pieza(('La asistenta', 'The Housemaid'), [2025]), 'B': pieza(('La casa de los espíritus', 'The House of the Spirits'), [1993])}}
        cache = {'v:asistenta': {'fecha': HOY, 'r': [{'asin': 'B1', 'titulo': 'LA ASISTENTA', 'anio': 2025, 'prime': True},
                                                    {'asin': 'B2', 'titulo': 'The House of the Spirits', 'anio': 1993, 'prime': False}]}}
        self.assertEqual([p['titulo'] for p in pantalla.ficha_obra(obra, {}, cache)['piezas']], ['La asistenta', 'La casa de los espíritus'])


class Turnos(unittest.TestCase):
    """La búsqueda va dentro del lector diario: un freno de Amazon o un corte no pierden lo buscado ni lo pendiente."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.local = Path(d.name)
        for parche in (mock.patch.object(pantalla, 'LOCAL', self.local), mock.patch('amazon_barrido.cargar_rapido', lambda *a: None)):
            parche.start()
            self.addCleanup(parche.stop)
        self.lector = mock.Mock(ws=object())
        self.p = pantalla.Pantalla(self.lector, pausa=(0, 0))
        self.p.cola = [('v:mujercitas', 'Mujercitas')]

    def test_un_captcha_lo_deja_en_cola(self):
        self.lector.evaluar.return_value = '<form action="/errors/validateCaptcha">'
        self.assertEqual(self.p.turno(HOY), 'captcha')
        self.assertEqual(len(self.p.cola), 1)

    def test_una_pagina_a_medias_vuelve_al_final(self):
        self.lector.evaluar.return_value = '<html></html>'
        self.assertRaises(OSError, self.p.turno, HOY)
        self.assertEqual(len(self.p.cola), 1)

    def test_guarda_lo_leido_y_lo_quita_de_la_cola(self):
        self.lector.evaluar.return_value = ('<div data-asin="B0CBLFGBBW" data-component-type="s-search-result"><h2>Mujercitas</h2> 2019 '
                                            'Prime Video 0,00 € con una suscripción a Prime</div>')
        self.assertEqual(self.p.turno(HOY), 'pantalla')
        self.assertIsNone(self.p.turno(HOY))
        guardado = json.loads((self.local / 'pantalla-busquedas.json').read_text(encoding='utf-8'))
        self.assertEqual(guardado['v:mujercitas']['r'], [{'asin': 'B0CBLFGBBW', 'titulo': 'Mujercitas', 'anio': 2019, 'prime': True}])

    def test_uno_de_cada_seis_turnos(self):
        self.assertEqual(sum(self.p.toca() for _ in range(12)), 2)
        self.p.cola = []
        self.assertFalse(any(self.p.toca() for _ in range(12)))

    def test_sin_datos_o_con_la_mitad_no_toca_lo_publicado(self):
        ruta = self.local / pantalla.DATOS
        ruta.parent.mkdir()
        ruta.write_text(json.dumps(DATOS), encoding='utf-8')
        for nuevo in (None, {'obras': {}, 'libros': {}}):
            with mock.patch.object(pantalla, 'reunir', lambda libros, n=nuevo: n):
                self.assertEqual(pantalla.escribir(self.local, []), 0)
        self.assertEqual(json.loads(ruta.read_text(encoding='utf-8')), DATOS)

    def test_caratula_a_un_tamano_y_solo_de_amazon(self):
        self.assertEqual(pantalla.caratula('https://m.media-amazon.com/images/I/81abc._AC_UY218_.jpg'), IMAGEN)
        self.assertEqual(pantalla.caratula('https://m.media-amazon.com/images/I/81abc.jpg'), IMAGEN)
        for ajena in (None, '', 'https://ejemplo.com/images/I/81abc.jpg'):
            self.assertEqual(pantalla.caratula(ajena), '')

    def test_una_busqueda_sin_caratula_no_borra_la_que_habia(self):
        ruta = self.local / pantalla.DATOS
        ruta.parent.mkdir()
        antes, nuevo = json.loads(json.dumps(DATOS)), json.loads(json.dumps(DATOS))
        pantalla.con_video(antes)[0]['imagen'] = IMAGEN
        ruta.write_text(json.dumps(antes), encoding='utf-8')
        with mock.patch.object(pantalla, 'reunir', lambda libros: nuevo):
            pantalla.escribir(self.local, [])
        self.assertEqual([p['imagen'] for p in pantalla.con_video(json.loads(ruta.read_text(encoding='utf-8')))], [IMAGEN])

    def test_las_que_faltan_se_piden_una_vez(self):
        ruta = self.local / pantalla.DATOS
        ruta.parent.mkdir()
        ruta.write_text(json.dumps(DATOS), encoding='utf-8')
        pedir = mock.Mock(return_value={'itemsResult': {'items': [{'asin': CINE['asin'], 'images': {'primary': {'large': {'url': IMAGEN}}}}]}})
        self.assertEqual(pantalla.poner_caratulas(self.local, pedir), 1)
        self.assertEqual(pantalla.poner_caratulas(self.local, pedir), 0)
        pedir.assert_called_once_with([CINE['asin']])


if __name__ == '__main__':
    unittest.main()
