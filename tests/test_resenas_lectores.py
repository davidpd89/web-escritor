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

    def test_formula_comun_no_es_copia_y_frase_con_contenido_si(self):
        """31/12: 40 reseñas volvieron a GPT por tramos que cualquiera escribiría al hablar del mismo libro."""
        def literal(tramo):
            return rl.solapamiento(f'Todo arranca {tramo} mientras nieva', [f'Empieza {tramo} cuando amanece'], LIBRO, CFG)[0]
        for tramo in ('tras la muerte de su padre', 'de un niño de once años', 'la lealtad, el honor y la',
                      'un reportaje sobre la recuperación de'):
            self.assertEqual(literal(tramo), [], tramo)
        for tramo in ('un hombre veinte años mayor que ella', 'cartas viejas guardadas dentro del armario azul',
                      'lo que no se dice en la casa y lo que se calla'):
            self.assertTrue(literal(tramo), tramo)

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

    def test_conversacion_colgada_se_abandona(self):
        """25/12: tres tandas seguidas murieron repreguntando en la misma conversación de un solo libro."""
        urls = []

        def enviar(_texto, _cfg, url=None):
            urls.append(url)
            if len(urls) == 2:
                raise rl.SinChatGPT('colgado')
            return json.dumps({'parrafos': parrafos(extra=' ' + OPINION if len(urls) == 1 else '')}), 'https://chatgpt.com/c/a'

        item = {'id': LIBRO['id'], 'libro': LIBRO}
        with self.assertRaises(rl.SinChatGPT):
            rl.transformar_uno(item, self.base, CFG, enviar=enviar)
        self.assertTrue(rl.transformar_uno(item, self.base, CFG, enviar=enviar)['contrato']['ok'])
        self.assertEqual(urls, [None, 'https://chatgpt.com/c/a', None])

    def test_tanda_cortada_no_repite_el_mismo_libro_primero(self):
        class Corte(BaseException):
            """El carril mata el proceso: nada de lo que venga después se ejecuta."""

        cola = [{'id': f'isbn-{i}', 'libro': {'titulo': f'Libro {i}'}} for i in range(3)]
        estado = {c['id']: {'escaneo': {'estado': 'ok'}} for c in cola}
        rl.escribir(self.base / 'estado.json', estado)
        vistos = []

        def uno(item, *_a, **_k):
            vistos.append(item['id'])
            raise Corte

        for _ in range(3):
            with mock.patch.object(rl, 'transformar_uno', uno), self.assertRaises(Corte):
                rl.transformar(CFG, cola, 3, self.base, rl.leer(self.base / 'estado.json'),
                               abrir=lambda _cfg: contextlib.nullcontext(0))
        self.assertEqual(vistos, ['isbn-0', 'isbn-1', 'isbn-2'])

    def test_consulta_cabe_en_la_tanda(self):
        import textos_carril_unico as carril
        self.assertLess((rl.PLAZO_CONSULTA_MIN + 1) * 60 * 2, carril.RESENAS_PLAZO_S / 2)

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


class Config(unittest.TestCase):
    def test_puertos_y_prompt(self):
        self.assertNotIn('puerto', CFG['escaneo'])  # el escaneo no abre navegador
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


LARGA = 'Una lectura que se hace corta por su ritmo y por la voz de la protagonista. ' * 8


class Demanda(unittest.TestCase):
    """25/12: ninguna de las 100 fichas más buscadas con «opiniones» tenía reseña; 416 de 526 no podían ni entrar."""
    BASE = 'https://davidportodiaz.com/recomendaciones/'

    def test_solo_cuentan_las_busquedas_de_opiniones_sobre_fichas(self):
        ficha = self.BASE + 'libros/el-faro-9780000000001/'
        filas = [{'keys': ['el faro opiniones', ficha], 'impressions': 30}, {'keys': ['de que trata el faro', ficha], 'impressions': 5},
                 {'keys': ['el faro', ficha], 'impressions': 900}, {'keys': ['ana opiniones', self.BASE + 'autores/ana/'], 'impressions': 70}]
        self.assertEqual(rl.demanda_de({'consultas_paginas': filas}), {'isbn-9780000000001': 35})

    def test_detras_van_las_fichas_que_casi_salen_arriba(self):
        def fila(n, puesto, veces):
            return {'keys': [f'{self.BASE}libros/uno-978000000000{n}/'], 'position': puesto, 'impressions': veces}
        opina = {'keys': ['uno opiniones', f'{self.BASE}libros/uno-9780000000001/'], 'impressions': 1}
        pesos = rl.demanda_de({'consultas_paginas': [opina], 'todas_las_paginas': [
            fila(1, 8, 9000), fila(2, 8, 300), fila(3, 5, 5000), fila(4, 2, 5000), fila(5, 30, 5000), fila(6, 8, 99)]})
        self.assertEqual(sorted(pesos, key=pesos.get, reverse=True), [f'isbn-978000000000{n}' for n in (1, 3, 2)])

    def test_lo_buscado_va_primero_aunque_no_conste_su_numero_de_valoraciones(self):
        def libro(i, fecha='2026-11-01', **extra):
            return {'id': i, 'titulo': f'Libro {i}', 'autores': [f'Autora {i}'], 'estado': 'publicado', 'fecha_publicacion': fecha,
                    'sinopsis_completa': 'Una historia.', **extra}
        catalogo = {i: libro(i) for i in ('famoso', 'buscado')}
        catalogo['futuro'] = libro('futuro', '2999-01-01')
        catalogo['mudo'] = libro('mudo', sinopsis_completa='')
        catalogo['oculto'] = libro('oculto', titulo='Untitled4687')  # sin página en la web
        auditoria = {'famoso': {'asin': 'A', 'valoracion': {'numero_valoraciones': 5000}}, 'buscado': {'asin': 'B'},
                     'oculto': {'asin': 'C', 'valoracion': {'numero_valoraciones': 9000}}}
        cola = rl.prioridad(catalogo, auditoria, {'oculto': 120, 'futuro': 99, 'mudo': 80, 'buscado': 7})
        self.assertEqual([(c['id'], c['asin'], c['valoraciones']) for c in cola], [('buscado', 'B', 0), ('famoso', 'A', 5000)])

    def test_sin_red_se_sigue_con_lo_guardado(self):
        def caida():
            raise OSError('sin red')
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(rl.demanda(tmp, caida), {})
            rl.escribir(Path(tmp) / 'demanda.json', {'fecha': '2000-01-01', 'libros': {'a': 1}})
            self.assertEqual(rl.demanda(tmp, caida), {'a': 1})


class SinNavegador(unittest.TestCase):
    """25/12 (David): las opiniones de Amazon ya están guardadas; una segunda fuente solo si traen poco texto."""
    ITEM = {'id': LIBRO['id'], 'libro': LIBRO, 'asin': 'B000000000'}

    def ops(self, n, texto, fuente='amazon.es'):
        return [{'texto': f'{i} {texto}', 'estrellas': 5, 'pais': '', 'fuente': fuente, 'url': 'https://x'} for i in range(n)]

    def test_con_amazon_basta_no_se_pide_goodreads(self):
        with mock.patch.object(rl, 'opiniones_amazon', return_value=(self.ops(4, LARGA), ['Los lectores dicen…'])), \
                mock.patch.object(rl, 'opiniones_goodreads') as gr:
            opiniones, material = rl.escanear_libro(self.ITEM, CFG)
        gr.assert_not_called()
        self.assertEqual((len(opiniones), material), (4, ['Los lectores dicen…']))

    def test_goodreads_completa_y_si_falla_se_sigue(self):
        for gr, total in ((mock.Mock(return_value=self.ops(3, LARGA, 'goodreads')), 5), (mock.Mock(side_effect=rl.Bloqueado('403')), 2)):
            with mock.patch.object(rl, 'opiniones_amazon', return_value=(self.ops(2, 'corta'), [])), mock.patch.object(rl, 'opiniones_goodreads', gr):
                self.assertEqual(len(rl.escanear_libro(self.ITEM, CFG)[0]), total)

    def test_usa_la_ficha_guardada_sin_pedir_nada(self):
        import amazon_plano
        bloque = {'titulo': LIBRO['titulo'], 'firma': [{'nombre': LIBRO['autores'][0]}], 'detalles': {}, 'resumen_opiniones': 'Gusta el ritmo',
                  'opiniones': [{'texto': LARGA, 'estrellas': 5, 'pais': 'España'}, {'texto': 'Bien', 'estrellas': 5}]}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(rl, 'FICHAS', Path(tmp)), \
                mock.patch.object(amazon_plano, 'fetch', side_effect=AssertionError('no se pide')):
            rl.fichas.Almacen(tmp).guardar('B000000000', bloque, '2026-12-25')
            opiniones, material = rl.opiniones_amazon(LIBRO, 'B000000000')
            self.assertEqual(([o['texto'] for o in opiniones], material), ([LARGA], ['Gusta el ritmo']))
            rl.fichas.Almacen(tmp).guardar('B000000000', dict(bloque, titulo='Otro libro', firma=[]), '2026-12-25')
            self.assertEqual(rl.opiniones_amazon(LIBRO, 'B000000000'), ([], []))

    def test_goodreads_lee_el_json_de_la_pagina(self):
        datos = {'props': {'pageProps': {'apolloState': {'Review:1': {'text': '<b>Me gustó</b> ' + LARGA, 'rating': 4}, 'Review:2': {'text': 'Bien'}, 'Book:1': {}}}}}
        pagina = (f"<title>{LIBRO['titulo']} by {LIBRO['autores'][0]}</title><script id=\"__NEXT_DATA__\" type=\"application/json\">"
                  + json.dumps(datos) + '</script>')
        with mock.patch.object(rl, 'pedir', return_value=('https://www.goodreads.com/book/show/1-x?q=1', pagina)):
            r = rl.opiniones_goodreads(LIBRO, CFG)
        self.assertEqual([(o['estrellas'], o['url'], '<' in o['texto']) for o in r], [(4, 'https://www.goodreads.com/book/show/1-x', False)])
        with mock.patch.object(rl, 'pedir', return_value=('https://www.goodreads.com/search?q=1', pagina)):
            self.assertEqual(rl.opiniones_goodreads(LIBRO, CFG), [])

    def test_captcha_para_la_pasada_sin_gastar_intentos_y_un_fallo_no(self):
        cola = [{'id': i, 'libro': LIBRO} for i in 'abc']
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(rl, 'pausa', lambda _r: None), mock.patch.object(
                rl, 'escanear_libro', side_effect=[ValueError('rara'), (self.ops(4, LARGA), []), rl.Bloqueado('captcha de Amazon')]):
            estado = {}
            (Path(tmp) / 'opiniones').mkdir()
            self.assertEqual(rl.escanear(CFG, cola, 5, Path(tmp), estado), ['b'])
        self.assertEqual([estado[i]['escaneo']['intentos'] for i in 'abc'], [1, 0, 0])

    def test_el_material_ayuda_y_tampoco_se_copia(self):
        self.assertIn('Gusta el ritmo', rl.prompt_de(LIBRO, [OPINION], CFG, ['Gusta el ritmo']))
        self.assertNotIn('MATERIAL DE APOYO', rl.prompt_de(LIBRO, [OPINION], CFG))


class Titulo(unittest.TestCase):
    def test_la_ficha_con_resena_lo_dice_en_el_titulo_de_google(self):
        libro = {**LIBRO, 'slug': 'el-faro-del-norte'}  # del grupo de control de en_prueba_respuesta
        self.assertEqual(bc.book_title(libro), 'El faro del norte · Ana Autora | Libros recomendados')
        with mock.patch.dict(bc.READER_REVIEWS, {LIBRO['id']: parrafos()}):
            self.assertEqual(bc.book_title(libro), 'El faro del norte · Ana Autora | Opiniones y reseña')


class Ficha(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.libro = next(b for b in cls.data['libros'] if b['estado'] == 'publicado' and b.get('isbn13'))
        bc.index_categories(cls.data, reparto=False)  # pinta unas pocas fichas: índice sin reparto (minutos)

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
