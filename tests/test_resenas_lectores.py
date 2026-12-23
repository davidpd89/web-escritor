"""Reseñas de lectores (scripts/resenas_lectores.py, decisión de David del 23/12/2026).

Contrato de la transformación: la reseña no copia frases de las opiniones ni de la sinopsis (tramos literales y
solapamiento de shingles medidos), es positiva, sin firma ni atribución a personas ni plataformas; si falla se
repregunta en el MISMO chat. Build: la ficha pinta «Qué destacan los lectores» con data/reading-resenas, sin
Review ni AggregateRating, y un fichero roto no tumba el build."""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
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


class Config(unittest.TestCase):
    def test_puertos_y_prompt(self):
        self.assertEqual(CFG['escaneo']['puerto'], 9295)
        self.assertIn('.edge-resenas-9295', CFG['escaneo']['perfil'])
        self.assertNotIn(CFG['gpt']['puerto'], rl.PUERTOS_PROHIBIDOS)
        texto = '\n'.join(CFG['prompt'])
        for clave in ('extensas', 'positivas', 'sin polémica', 'tono humano', 'detalles del libro'):
            self.assertIn(clave, texto)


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
