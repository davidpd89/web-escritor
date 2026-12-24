"""Reseñas de lectores (scripts/resenas_lectores.py, decisión de David del 23/12/2026).

Contrato de la transformación: la reseña no copia frases de las opiniones ni de la sinopsis (tramos literales y
solapamiento de shingles medidos), es positiva, sin firma ni atribución a personas ni plataformas; si falla se
repregunta en el MISMO chat. Build: la ficha pinta «Qué destacan los lectores» con data/reading-resenas, sin
Review ni AggregateRating, y un fichero roto no tumba el build."""
import contextlib
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import resenas_lectores as rl  # noqa: E402

spec = importlib.util.spec_from_file_location('build_catalogue_resenas', ROOT / 'scripts/build-reading-catalogue.py')
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)

CFG = rl.cargar_config()
LIBRO = {'id': 'isbn-9780000000001', 'titulo': 'El faro del norte', 'autores': ['Ana Autora'], 'editorial': 'Sello',
         'numero_paginas': 320, 'estado': 'publicado',
         'sinopsis_completa': 'Una farera solitaria descubre un diario escondido en la torre durante una tormenta de invierno.'}
OPINION = 'Me encantó cómo la autora describe el mar embravecido y la soledad de la protagonista frente al temporal.'
FRASES = [
    'La novela sigue a una mujer que cuida una luz junto a los acantilados y encuentra unas páginas antiguas.',
    'El paisaje costero tiene un peso enorme y acompaña cada decisión de la protagonista con viento y salitre.',
    'Los lectores valoran la calma con la que avanza la intriga y la delicadeza con que se cuenta el duelo.',
    'Funciona muy bien para quien disfruta de historias íntimas con un secreto familiar por resolver despacio.',
    'La prosa es sencilla y luminosa, con escenas breves que invitan a seguir leyendo una tarde tras otra.',
]


def parrafos(n_palabras=480, extra=''):
    """Cinco párrafos propios que suman unas `n_palabras` palabras (variando las frases para no repetir shingles)."""
    out, total, i = [[] for _ in range(5)], 0, 0
    while total < n_palabras:
        frase = FRASES[i % len(FRASES)].replace('.', f' en la jornada {i}.')
        out[i % 5].append(frase)
        total += len(frase.split())
        i += 1
    texto = [' '.join(p) for p in out]
    texto[0] += extra
    return texto


class Contrato(unittest.TestCase):
    def test_texto_propio_cumple(self):
        fallos, _ = rl.contrato(parrafos(), LIBRO, [OPINION], CFG)
        self.assertEqual(fallos, [])

    def test_frase_copiada_de_una_opinion_falla(self):
        fallos, _ = rl.contrato(parrafos(extra=' ' + OPINION), LIBRO, [OPINION], CFG)
        self.assertTrue(any('copiados' in f for f in fallos), fallos)

    def test_frase_copiada_de_la_sinopsis_falla(self):
        fallos, _ = rl.contrato(parrafos(extra=' ' + LIBRO['sinopsis_completa']), LIBRO, [OPINION], CFG)
        self.assertTrue(any('copiados' in f for f in fallos), fallos)

    def test_solapamiento_se_mide(self):
        literal, solape = rl.solapamiento(OPINION, [OPINION], LIBRO, CFG)
        self.assertTrue(literal)
        self.assertEqual(solape, 1.0)
        literal, solape = rl.solapamiento(' '.join(parrafos()), [OPINION], LIBRO, CFG)
        self.assertEqual(literal, [])
        self.assertLessEqual(solape, CFG['contrato']['solape_max'])

    def test_titulo_y_autor_no_cuentan_como_copia(self):
        libro = {**LIBRO, 'titulo': 'Las hijas de la criada. Premio Planeta 2023'}
        literal, _ = rl.solapamiento('Las hijas de la criada es una saga', ['Las hijas de la criada es una novela'],
                                     libro, CFG)
        self.assertEqual(literal, [])

    def test_negativo_atribucion_plataforma_y_polemica_fallan(self):
        for frase, clave in ((' Es algo lento en su arranque.', 'juicio negativo'),
                             (' Un lector comenta que le gustó.', 'firma'),
                             (' En Amazon tiene muchas opiniones.', 'plataforma'),
                             (' Ha generado polémica.', 'polémica')):
            fallos, _ = rl.contrato(parrafos(extra=frase), LIBRO, [OPINION], CFG)
            self.assertTrue(any(clave in f for f in fallos), (frase, fallos))

    def test_apertura_de_plantilla_falla(self):
        for inicio in ('La ambientación es uno de los grandes atractivos de esta novela. ',
                       'Los personajes aportan calidez. ', 'La escritura de Ana Autora destaca por su calma. '):
            texto = parrafos()
            texto[1] = inicio + texto[1]
            fallos, _ = rl.contrato(texto, LIBRO, [OPINION], CFG)
            self.assertTrue(any('plantilla' in f for f in fallos), (inicio, fallos))
        texto = parrafos()
        texto[2] = 'En el puerto, los personajes aportan calidez. ' + texto[2]  # en mitad del párrafo no es molde
        self.assertFalse(any('plantilla' in f for f in rl.contrato(texto, LIBRO, [OPINION], CFG)[0]))

    def test_t23_especialmente_repetido_y_atractivos_de_molde_fallan(self):
        """t23 (25/12): «especialmente» sale 32 veces en los 80 párrafos de 15 de las 16 reseñas guardadas."""
        fallos, _ = rl.contrato(parrafos(extra=' Es especialmente cálida. Resulta especialmente fresca. Y especialmente breve.'), LIBRO, [OPINION], CFG)
        self.assertTrue(any('especialmente' in f for f in fallos), fallos)
        fallos, _ = rl.contrato(parrafos(extra=' Es especialmente cálida. Y especialmente breve.'), LIBRO, [OPINION], CFG)
        self.assertFalse(any('especialmente' in f for f in fallos), fallos)
        texto = parrafos()
        texto[1] = 'Uno de los grandes atractivos de la novela es el viento. ' + texto[1]
        fallos, _ = rl.contrato(texto, LIBRO, [OPINION], CFG)
        self.assertTrue(any('plantilla' in f for f in fallos), fallos)

    def test_longitud_y_formato(self):
        self.assertTrue(any('palabras' in f for f in rl.contrato(['Breve.'] * 4, LIBRO, [], CFG)[0]))
        self.assertTrue(rl.contrato('no es una lista', LIBRO, [], CFG)[0])


class Transformacion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        for sub in ('opiniones', 'textos'):
            (self.base / sub).mkdir()
        rl.escribir(self.base / 'opiniones' / f"{LIBRO['id']}.json",
                    {'id': LIBRO['id'], 'fuente': 'amazon.es',
                     'opiniones': [{'texto': OPINION, 'estrellas': 5}, {'texto': 'Opinión crítica larga ' * 5, 'estrellas': 2}]})

    def tearDown(self):
        self.tmp.cleanup()

    def test_prompt_versionado_con_opiniones_positivas(self):
        prompt = rl.prompt_de(LIBRO, rl.opiniones_para_prompt(
            rl.leer(self.base / 'opiniones' / f"{LIBRO['id']}.json")['opiniones'], CFG), CFG)
        self.assertIn(OPINION, prompt)
        self.assertNotIn('Opinión crítica', prompt)    # las de 1-3 estrellas no enseñan el tono
        self.assertIn('El faro del norte', prompt)
        self.assertIn('"parrafos"', prompt)

    def test_repregunta_en_el_mismo_chat(self):
        llamadas = []
        respuestas = [json.dumps({'parrafos': parrafos(extra=' ' + OPINION)}), json.dumps({'parrafos': parrafos()})]

        def enviar(texto, _cfg, url=None):
            llamadas.append((texto, url))
            return respuestas[len(llamadas) - 1], 'https://chatgpt.com/c/prueba'

        g = rl.transformar_uno({'id': LIBRO['id'], 'libro': LIBRO}, self.base, CFG, enviar=enviar)
        self.assertTrue(g['contrato']['ok'], g['contrato'])
        self.assertEqual(g['rondas'], 2)
        self.assertEqual(llamadas[1][1], 'https://chatgpt.com/c/prueba')
        self.assertIn('copiados', llamadas[1][0])
        # Ya cumple y es de esta versión: no se vuelve a preguntar.
        rl.transformar_uno({'id': LIBRO['id'], 'libro': LIBRO}, self.base, CFG, enviar=enviar)
        self.assertEqual(len(llamadas), 2)

    def test_puerta_y_registro_publicable(self):
        rl.escribir(self.base / 'textos' / f"{LIBRO['id']}.json",
                    {'id': LIBRO['id'], 'version': CFG['version'], 'fecha': '2026-12-23', 'parrafos': parrafos(),
                     'fuente': 'amazon.es', 'chat': 'https://chatgpt.com/c/x'})
        salida = rl.puerta(self.base, {LIBRO['id']: LIBRO}, CFG)
        self.assertEqual(list(salida), [LIBRO['id']])
        self.assertNotIn('chat', salida[LIBRO['id']])   # lo publicado no lleva el chat ni las opiniones


BLOG = ('En esta entrada cuento que la farera guarda el diario bajo una baldosa suelta y lo relee cada noche de '
        'temporal mientras escucha cómo las olas golpean la escollera del puerto viejo.')


class VariasFuentes(unittest.TestCase):
    """24/12: las opiniones salen de Amazon /dp/, Goodreads, Lecturalia y blogs, y el texto ajeno de TODAS (blogs
    incluidos) cuenta en el contrato de solapamiento; el prompt y la reseña no citan portales ni blogs."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        for sub in ('opiniones', 'textos'):
            (self.base / sub).mkdir()
        opiniones = [{'texto': OPINION, 'estrellas': 5, 'pais': 'España', 'fuente': 'amazon.es',
                      'url': 'https://www.amazon.es/dp/X'},
                     {'texto': 'Una lectura serena sobre la soledad y el mar, con un final muy emotivo y redondo.',
                      'estrellas': 4, 'pais': '', 'fuente': 'goodreads', 'url': 'https://www.goodreads.com/book/show/1'},
                     {'texto': BLOG, 'estrellas': None, 'pais': '', 'fuente': 'blog', 'url': 'https://blog.example/faro'}]
        rl.escribir(self.base / 'opiniones' / f"{LIBRO['id']}.json",
                    {'id': LIBRO['id'], 'fuente': 'amazon.es+goodreads+blog', 'opiniones': opiniones})

    def tearDown(self):
        self.tmp.cleanup()

    def test_frase_copiada_de_un_blog_falla_en_transformacion_y_en_puerta(self):
        def enviar(texto, _cfg, url=None):
            return json.dumps({'parrafos': parrafos(extra=' ' + BLOG)}), 'https://chatgpt.com/c/blog'

        g = rl.transformar_uno({'id': LIBRO['id'], 'libro': LIBRO}, self.base, CFG, enviar=enviar)
        self.assertFalse(g['contrato']['ok'])
        self.assertTrue(any('copiados' in f for f in g['contrato']['fallos']), g['contrato'])
        rl.escribir(self.base / 'textos' / f"{LIBRO['id']}.json",
                    {'id': LIBRO['id'], 'version': CFG['version'], 'fecha': '2026-12-24',
                     'parrafos': parrafos(extra=' ' + BLOG), 'fuente': 'blog', 'chat': 'https://chatgpt.com/c/x'})
        self.assertEqual(rl.puerta(self.base, {LIBRO['id']: LIBRO}, CFG), {})

    def test_el_blog_entra_en_el_prompt_sin_su_url(self):
        guardadas = rl.leer(self.base / 'opiniones' / f"{LIBRO['id']}.json")['opiniones']
        prompt = rl.prompt_de(LIBRO, rl.opiniones_para_prompt(guardadas, CFG), CFG)
        self.assertIn(BLOG, prompt)
        self.assertNotIn('blog.example', prompt)
        self.assertNotIn('goodreads.com', prompt)

    def test_portales_y_blogs_son_plataformas(self):
        for frase in (' En Lecturalia la comentan mucho.', ' Los blogs literarios la recomiendan.',
                      ' Muchos booktubers la citan.', ' En las webs de reseñas gusta.', ' En Babelio gusta.'):
            fallos, _ = rl.contrato(parrafos(extra=frase), LIBRO, [OPINION], CFG)
            self.assertTrue(any('plataforma' in f for f in fallos), (frase, fallos))
        regla = next(l for l in CFG['prompt'] if l.startswith('5.'))
        for clave in ('Lecturalia', 'blogs', 'portales de reseñas'):
            self.assertIn(clave, regla)

    def test_es_del_libro(self):
        libro = {**LIBRO, 'titulo': 'Todo vuelve (Todo arde 2) (Best Seller | Ficción)', 'autores': ['Juan Gómez-Jurado'],
                 'isbn13': '9788413149745'}
        self.assertTrue(rl.es_del_libro({'cabecera': 'Reseña: «Todo vuelve», de Juan Gómez-Jurado', 'texto': '...'}, libro))
        self.assertTrue(rl.es_del_libro({'cabecera': 'Otra cosa', 'texto': 'ISBN: 978-84-1314-974-5'}, libro))
        # La ficha de otro libro de la saga cita «Todo vuelve» en el texto, no en la cabecera.
        self.assertFalse(rl.es_del_libro({'cabecera': 'Todo muere - Juan Gómez-Jurado',
                                          'texto': 'Antes leí Todo vuelve, de Gómez-Jurado'}, libro))
        self.assertFalse(rl.es_del_libro({'cabecera': 'Todo vuelve', 'texto': 'de otra autora'}, libro))
        planeta = {**LIBRO, 'titulo': 'Las Hijas de la Criada. Premio Planeta 2023 / The Maid', 'autores': ['Sonsoles Ónega']}
        self.assertTrue(rl.es_del_libro({'cabecera': 'Las hijas de la criada by Sonsoles Ónega | Goodreads', 'texto': ''}, planeta))
        self.assertEqual(rl.consulta_de(planeta, 'reseña'), '"Las Hijas de la Criada" Sonsoles Ónega reseña')

    def test_resultados_del_buscador_y_blogs(self):
        href = 'https://duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.criticaspolares.com%2Fresena%2F&rut=x'
        self.assertEqual(rl.url_real(href), 'https://www.criticaspolares.com/resena/')
        self.assertEqual(rl.url_real('https://duckduckgo.com/l/?uddg=https%3A%2F%2Fduckduckgo.com%2Fy.js%3Fad%3D1'), '')
        self.assertTrue(rl.es_blog('https://lahabitaciondelibros.blogspot.com/2023/todo-vuelve.html'))
        for tienda in ('https://www.amazon.es/dp/1', 'https://www.lecturalia.com/libro/1/x', 'https://es.babelio.com/x'):
            self.assertFalse(rl.es_blog(tienda))

    def test_robots_y_retry_after(self):
        rp = rl.urllib.robotparser.RobotFileParser()
        rp.parse(['User-agent: *', 'Disallow: /privado/'])
        rl._ROBOTS['https://ejemplo.test'] = rp
        self.assertTrue(rl.permitido('https://ejemplo.test/libro/1'))
        self.assertFalse(rl.permitido('https://ejemplo.test/privado/1'))
        self.assertEqual(rl.segundos_retry_after('120'), 120)
        self.assertEqual(rl.segundos_retry_after(None, 30), 30)

    def test_sumar_no_repite_y_respeta_el_tope(self):
        ops = [{'texto': 'a' * 50, 'fuente': 'amazon.es'}]
        self.assertEqual(rl.sumar(ops, [{'texto': 'a' * 50, 'fuente': 'goodreads'},
                                        {'texto': 'b' * 50, 'fuente': 'goodreads'},
                                        {'texto': 'c' * 50, 'fuente': 'blog'}], tope=2), 1)
        self.assertEqual(rl.cuenta_fuentes(ops), {'amazon.es': 1, 'goodreads': 1})

    def test_sin_inicio_de_sesion(self):
        """Decisión de David (24/12): ni /product-reviews/ (pide sesión) ni peticiones de iniciar sesión."""
        codigo = (ROOT / 'scripts' / 'resenas_lectores.py').read_text(encoding='utf-8')
        self.assertNotIn('/product-reviews/{asin}', codigo)
        self.assertNotIn('David inicia', codigo)
        self.assertNotIn('David iniciando', codigo)
        doc = (ROOT / 'docs' / 'resenas-seo-metodo.md').read_text(encoding='utf-8')
        self.assertNotIn('inicia sesión en Amazon en el Edge', doc)
        self.assertIn('babelio', rl.PORTALES_DESCARTADOS)


class Config(unittest.TestCase):
    def test_el_escaneo_no_descarga_imagenes_ni_anuncios(self):
        enviado = {}

        class Contexto:
            def new_cdp_session(self, pagina):
                return self

            def send(self, orden, datos=None):
                enviado[orden] = datos
        rl.aligerar(Contexto(), object())
        self.assertIn('*amazon-adsystem.com*', enviado['Network.setBlockedURLs']['urls'])
        self.assertIn('Network.enable', enviado)

    def test_puertos_y_prompt(self):
        self.assertEqual(CFG['escaneo']['puerto'], 9295)
        self.assertIn('.edge-resenas-9295', CFG['escaneo']['perfil'])
        self.assertNotIn(CFG['gpt']['puerto'], rl.PUERTOS_PROHIBIDOS)
        texto = '\n'.join(CFG['prompt'])
        for clave in ('extensas', 'positivas', 'sin polémica', 'tono humano', 'detalles del libro'):
            self.assertIn(clave, texto)


class ChatGPTCaido(unittest.TestCase):
    """24/12: el Edge de ChatGPT estaba cerrado, cada pasada gastaba un intento y los libros quedaban aparcados."""

    def pasada(self, estado, respuestas, n=5):
        sesiones, abiertos = [], []

        @contextlib.contextmanager
        def abrir(_cfg):
            abiertos.append(1)
            yield 9263

        def uno(item, _base, _cfg):
            r = respuestas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        cola = [{'id': i, 'libro': LIBRO} for i in estado]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(rl, 'transformar_uno', uno), \
                mock.patch.object(rl, 'copiar_sesion', lambda p, forzar=False: sesiones.append(forzar)):
            try:
                hechos = rl.transformar(CFG, cola, n, Path(tmp), estado, abrir=abrir)
            except rl.SinChatGPT:
                hechos = 'parada'
        return hechos, sesiones, abiertos

    BIEN = {'contrato': {'ok': True, 'fallos': []}, 'chat': 'u', 'parrafos': ['uno dos'], 'solape': 0}

    @staticmethod
    def libros(*ids):
        return {i: {'escaneo': {'estado': 'ok'}} for i in ids}

    def test_un_tropiezo_renueva_la_sesion_y_sigue(self):
        estado = self.libros('a', 'b')
        hechos, sesiones, _ = self.pasada(estado, [rl.SinChatGPT('gpt-consulta salió con 1'), self.BIEN])
        self.assertEqual((hechos, sesiones), (['b'], [True]))
        self.assertEqual(estado['a']['transformacion']['intentos'], 0)

    def test_dos_seguidos_paran_sin_gastar_intentos(self):
        estado = self.libros('a', 'b', 'c')
        caida = rl.SinChatGPT('gpt-consulta salió con 1')
        self.assertEqual(self.pasada(estado, [caida, caida, self.BIEN])[0], 'parada')
        self.assertTrue(all(rl.pendiente(estado, i, 'transformacion') for i in 'abc'))

    def test_vuelven_los_aparcados_por_el_navegador_y_no_los_del_contrato(self):
        estado = self.libros('a', 'b')
        estado['a']['transformacion'] = {'estado': 'error', 'intentos': 3, 'motivo': 'gpt-consulta salió con 1: x'}
        estado['b']['transformacion'] = {'estado': 'error', 'intentos': 3, 'motivo': 'solape 0.4'}
        self.assertEqual(self.pasada(estado, [self.BIEN])[0], ['a'])

    def test_sin_libros_no_abre_el_navegador(self):
        self.assertEqual(self.pasada({}, [])[2], [])


class PestanaCaida(unittest.TestCase):
    """24/12: la pestaña murió por memoria y los libros siguientes quedaron «sin opiniones» sin haberlos leído."""

    def pasada(self, resultados):
        abiertos, estado = [], {}

        @contextlib.contextmanager
        def edge(_cfg):
            abiertos.append(1)
            yield object()

        def libro(_pagina, item, _cfg, _estado):
            r = resultados.pop(0)
            if isinstance(r, Exception):
                raise r
            return r, False
        cola = [{'id': i, 'libro': LIBRO} for i in 'ab']
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(rl, 'edge_propio', edge), \
                mock.patch.object(rl, 'escanear_libro', libro), mock.patch.object(rl, 'pausa', lambda _r: None):
            (Path(tmp) / 'opiniones').mkdir()
            try:
                hechos = rl.escanear(CFG, cola, 5, Path(tmp), estado)
            except rl.PaginaCaida:
                hechos = 'parada'
        return hechos, len(abiertos), estado

    def test_reabre_y_repite_el_libro_a_medias(self):
        bien = [{'texto': 'x', 'fuente': 'goodreads'}] * 5
        hechos, abiertos, estado = self.pasada([rl.PaginaCaida('Page crashed'), bien, bien])
        self.assertEqual((hechos, abiertos), (['a', 'b'], 2))
        self.assertEqual(estado['a']['escaneo']['estado'], 'ok')

    def test_si_sigue_cayendo_para_sin_marcar_libros(self):
        hechos, abiertos, estado = self.pasada([rl.PaginaCaida('Page crashed')] * 5)
        self.assertEqual((hechos, abiertos), ('parada', 3))
        self.assertNotIn('a', estado)

    def test_una_fuente_caida_no_es_un_libro_sin_opiniones(self):
        with mock.patch.object(rl, 'escanear_goodreads', side_effect=RuntimeError('Page.goto: Page crashed')), \
                mock.patch.object(rl, 'escanear_amazon', side_effect=RuntimeError('Page.goto: Page crashed')):
            with self.assertRaises(rl.PaginaCaida):
                rl.escanear_libro(object(), {'id': LIBRO['id'], 'libro': LIBRO, 'asin': 'B000000000'}, CFG, {})


class Ficha(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.libro = next(b for b in cls.data['libros'] if b['estado'] == 'publicado' and b.get('isbn13'))

    def tearDown(self):
        bc.READER_REVIEWS.clear()

    def test_bloque_en_la_ficha_sin_marcado_review(self):
        bc.READER_REVIEWS[self.libro['id']] = ['Primer párrafo propio & cuidado.', 'Segundo párrafo propio.']
        page = bc.render_book(self.data, self.libro, self.template)
        self.assertIn('<h2>Qué destacan los lectores</h2>', page)
        self.assertIn('<p>Primer párrafo propio &amp; cuidado.</p>', page)
        self.assertIn('redactada con ayuda de IA', page)
        self.assertLess(page.index('Qué destacan los lectores'), page.index('</main>'))
        ld = json.loads(re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>', page)[1])
        self.assertNotIn('Review', json.dumps(ld))
        self.assertNotIn('AggregateRating', json.dumps(ld))

    def test_sin_resena_no_hay_bloque(self):
        self.assertNotIn('Qué destacan los lectores', bc.render_book(self.data, self.libro, self.template))

    def test_carga_salta_ficheros_rotos(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / bc.READER_REVIEWS_DIR
            destino.mkdir(parents=True)
            (destino / 'isbn-1.json').write_text(json.dumps({'id': 'isbn-1', 'parrafos': ['Texto válido.']}), encoding='utf-8')
            (destino / 'isbn-2.json').write_text(json.dumps({'id': 'otro', 'parrafos': ['x']}), encoding='utf-8')
            (destino / 'isbn-3.json').write_text('{roto', encoding='utf-8')
            (destino / 'isbn-4.json').write_text('[]', encoding='utf-8')
            self.assertEqual(bc.load_reader_reviews(Path(tmp)), {'isbn-1': ['Texto válido.']})

    def test_resenas_publicadas_cargan(self):
        """Las de data/reading-resenas cargan todas (un libro despublicado no las pinta: no hace falta mirarlo)."""
        ficheros = sorted((ROOT / bc.READER_REVIEWS_DIR).glob('*.json'))
        self.assertEqual(set(bc.load_reader_reviews(ROOT)), {f.stem for f in ficheros})


if __name__ == '__main__':
    unittest.main()
