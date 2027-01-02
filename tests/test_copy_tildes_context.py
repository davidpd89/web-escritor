import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('copy_tildes', ROOT / 'scripts/check-copy-tildes.py')
tildes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tildes)

class TitulosPremiadosTests(unittest.TestCase):
    """02/01, run 53241609620: el palmarés de un premio cita las obras en su idioma."""

    def test_el_titulo_premiado_no_es_falta_y_la_palabra_suelta_si(self):
        self.assertIn("L'ultimo arrivato", tildes.award_titles())
        self.assertEqual(tildes.flagged_words("«L'ultimo arrivato»"), [])
        self.assertEqual(tildes.flagged_words('El ultimo premiado'), ['ultimo'])


class SobreElAutorTests(unittest.TestCase):
    """26/12, run 51997642027: la ficha de libro repite la presentación del autor."""

    LIBRO = ('<p>{fuera}</p><section class="bk-caja bk-autor" aria-labelledby="sobre-autor"><p>Conocida por Linea nigra y otros '
             'libros.</p><p><a href="{ruta}">Todos sus libros</a></p></section>')

    def escanea(self, ruta, fuera='Un ensayo.'):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'index.html'
            page.write_text(self.LIBRO.format(ruta=ruta, fuera=fuera), encoding='utf-8')
            return [x[2] for x in tildes.scan('recomendaciones/libros/atlas/index.html', page)]

    def test_titulo_original_del_autor_no_es_falta_en_la_ficha_del_libro(self):
        self.assertEqual(self.escanea('/recomendaciones/autores/jazmina-barrera/'), [])

    def test_sin_ese_autor_y_en_otras_palabras_sigue_siendo_falta(self):
        self.assertEqual(self.escanea('/recomendaciones/autores/no-existe/'), ['linea'])
        self.assertEqual(self.escanea('/recomendaciones/autores/jazmina-barrera/', 'La ultima pagina.'), ['pagina', 'ultima'])

    def test_texto_entero_sin_tildes(self):
        malo = ('fue un teologo catolico frances. Escribio tratados de legislacion y, segun su orden, tambien una '
                'compilacion para la formacion del clero.')
        self.assertTrue(tildes.unaccented_prose(malo))
        self.assertFalse(tildes.unaccented_prose('Escribió tratados de legislación y, según su orden, también una compilación.'))
        self.assertFalse(tildes.unaccented_prose('Reeditó «Introduccion a la navegacion» en Sevilla.'))

    def test_ingles_tras_the_no_es_falta(self):
        """30/12, run 52796291660: la saga «The Taylors Version»."""
        self.assertEqual(tildes.flagged_words('La saga The Taylors Version sigue.'), [])
        self.assertEqual(tildes.restore_accents('The Taylors Version'), 'The Taylors Version')
        self.assertEqual(tildes.flagged_words('Es una version nueva.'), ['version'])

    def test_texto_largo_sin_una_sola_tilde(self):
        frase = 'Alex Segura es un escritor de comics nacido en Miami que publica novela negra. '
        self.assertTrue(tildes.unaccented_prose(frase * 9))
        self.assertFalse(tildes.unaccented_prose(frase))

    def test_campo_corto_de_pelicula_sin_tildes(self):
        """29/12: la presentación de «El acontecimiento» se publicó así: 340 caracteres, por debajo del límite de 600."""
        malo = ("El acontecimiento se basa en el relato autobiografico de Annie Ernaux publicado en el ano 2000, titulado en frances "
                "L'evenement. Su adaptacion cinematografica principal es la pelicula francesa El acontecimiento, dirigida por Audrey "
                'Diwan y estrenada en 2021.')
        bueno = 'La película se estrenó en Venecia. ' * 3
        self.assertTrue(tildes.unaccented_prose(malo))
        self.assertTrue(tildes.algun_campo_sin_tildes(bueno * 9, malo))
        self.assertFalse(tildes.algun_campo_sin_tildes(bueno, None, ''))
        # Sin tildes porque no le tocan: no hay ninguna palabra de la lista.
        self.assertFalse(tildes.unaccented_prose('Una mujer llega a la casa de su madre y encuentra las cartas de su hermana. ' * 5))
        self.assertFalse(tildes.unaccented_prose('Frances Hodgson Burnett escribe para lectores de todas las edades y vive en Nueva York. ' * 4))


class IndiceDeAutoresTests(unittest.TestCase):
    """01/01, run 53154768521 (#3639): la tarjeta del índice de autores repite la presentación de su ficha."""

    TARJETA = ('<ul><li><p class="catalogue-card__description"><span>{texto}</span></p><div class="catalogue-card__actions">'
               '<a class="catalogue-card__ficha" href="/recomendaciones/autores/{slug}/" target="_blank">Ver ficha</a></div></li></ul>')

    def escanea(self, slug, texto='Conocida por Linea nigra y Punto de cruz.', ruta='recomendaciones/autores/pagina/232/index.html'):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'index.html'
            page.write_text(self.TARJETA.format(slug=slug, texto=texto), encoding='utf-8')
            return [x[2] for x in tildes.scan(ruta, page)]

    def test_titulo_original_del_autor_no_es_falta_en_su_tarjeta(self):
        self.assertEqual(self.escanea('jazmina-barrera'), [])
        self.assertEqual(self.escanea('jazmina-barrera', ruta='recomendaciones/autores/index.html'), [])

    def test_otro_autor_la_prosa_y_otras_paginas_siguen_señalándose(self):
        self.assertEqual(self.escanea('no-existe'), ['linea'])
        self.assertEqual(self.escanea('jazmina-barrera', 'Su ultima novela.'), ['ultima'])
        self.assertEqual(self.escanea('jazmina-barrera', ruta='recomendaciones/otra/index.html'), ['linea'])


class FuentesDeEditorialTests(unittest.TestCase):
    """27/12, run 52126683796: la ficha del sello cita sus fuentes con el título de la página externa tal como viene."""

    FUENTE = '<ul><li><a href="https://example.org/">Telenovela: historias para el corazon - Librería Papelería Santander</a></li></ul>'

    def escanea(self, slug, extra=''):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'index.html'
            page.write_text(self.FUENTE + extra, encoding='utf-8')
            return [x[2] for x in tildes.scan(f'recomendaciones/editoriales/{slug}/index.html', page)]

    def test_titulo_de_fuente_del_sello_no_es_falta(self):
        self.assertIn('corazon', tildes.own_title_words('recomendaciones/editoriales/100-acres/index.html'))
        self.assertEqual(self.escanea('100-acres'), [])

    def test_nombre_de_saga_del_autor_es_titulo_de_obra(self):
        """30/12, run 52796291660: «The Taylors Version» (Elizabeth Eulberg) es el nombre en inglés de su serie."""
        palabras = tildes.own_title_words('recomendaciones/autores/elizabeth-eulberg/index.html')
        self.assertIn('version', palabras)
        self.assertNotIn('version', tildes.own_title_words('recomendaciones/autores/no-existe/index.html'))

    def test_otro_sello_y_la_prosa_propia_siguen_señalándose(self):
        self.assertEqual(self.escanea('no-existe'), ['corazon'])
        self.assertEqual(self.escanea('100-acres', '<p>Tambien publica novela.</p>'), ['tambien'])


class ContextTests(unittest.TestCase):
    def flagged(self, text):
        return [w for w in tildes.WORD_RE.findall(text)
                if not tildes.is_technical_use(text, w.lower())]

    def test_truncated_author_keeps_its_name(self):
        text = 'Grandes historias de la mitología griega, de Frances…'
        self.assertEqual(self.flagged(text), [])
        self.assertEqual(tildes.restore_accents(text), text)
        self.assertEqual(self.flagged('Una obra de Frances Bianchi'), [])

    def test_title_case_cut_by_the_label_keeps_its_verdict(self):
        # #2314 (15/12): build-page-order.shorten() corta el título y la palabra de detrás desaparece.
        spec_po = importlib.util.spec_from_file_location('page_order', ROOT / 'scripts/build-page-order.py')
        po = importlib.util.module_from_spec(spec_po)
        spec_po.loader.exec_module(po)
        full = ('Casa De Cabrera En Cordoba: Obra Genealogica Histórica, Dedicada A El Señor D. Fernando De Cabrera, '
                'Mendez De Sotomayor ... Que Lleva En Cordoba La Unica Linea De Varones Agnados De Esta Casa')
        cut = po.shorten(full)
        self.assertTrue(cut.endswith('Linea…'))
        self.assertEqual(self.flagged(cut), self.flagged(full))
        # Cualquier corte en palabra de un título en mayúsculas da el mismo veredicto que el título entero.
        words = full.split(' ')
        for n in range(2, len(words)):
            self.assertEqual(self.flagged(' '.join(words[:n]) + '…'), [], ' '.join(words[:n]))
        # En minúscula sigue siendo falta aunque esté cortada.
        self.assertEqual(self.flagged('Una sola linea…'), ['linea'])

    def test_author_page_keeps_the_name_of_its_heading(self):
        # 26/12 (run 51869989828): «Canónigo Aleman escribe…» en su ficha dejó «Check content indexes» en rojo.
        html = ('<html><body><h1>Canónigo Aleman</h1><p>Canónigo Aleman escribe sobre todo religión.</p>'
                '<h2>Preguntas frecuentes sobre Canónigo Aleman</h2><p>Una edicion nueva.</p></body></html>')
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'index.html'
            page.write_text(html, encoding='utf-8')
            words = lambda rel: [w for _, _, w, _ in tildes.scan(rel, page)]  # noqa: E731
            self.assertEqual(words('recomendaciones/autores/canonigo-aleman/index.html'), ['edicion'])
            self.assertIn('aleman', words('recomendaciones/otra/index.html'))

    def test_first_name_mid_sentence_is_a_name(self):
        # #1980 (08/12): la biografía de Poe tumbó la publicación de textos de las 21 h.
        text = 'fue acogido por el comerciante John Allan y su esposa Frances en Richmond, Virginia.'
        self.assertEqual(self.flagged(text), [])
        self.assertEqual(self.flagged('Un poeta frances del siglo XIX.'), ['frances'])
        self.assertEqual(self.flagged('Frances es la lengua que estudia.'), ['Frances'])
        # La reparación de títulos de la carga no cambia: solo afecta a lo que se señala.
        self.assertEqual(tildes.restore_accents('Diccionario Español Aleman'), 'Diccionario Español Alemán')
        for nombre in ('Autores: Mateo Aleman.', 'Autores: Ana Ruiz, Mateo Aleman.', 'Libros de Mateo Aleman incluidos en este catálogo'):
            self.assertTrue(tildes.is_technical_use(nombre, 'aleman'), nombre)
        for idioma in ('Curso de Aleman.', 'Aprende Aleman.', 'Libros de Aleman para empezar', 'Autores: Ana. Tema: Aleman.'):
            self.assertFalse(tildes.is_technical_use(idioma, 'aleman'), idioma)

    def test_practica_as_a_verb_is_valid_spanish(self):
        text = 'El soporte permite consultar los pasos mientras se practica con los materiales de pintura.'
        self.assertEqual(self.flagged(text), [])
        self.assertEqual(tildes.restore_accents(text), text)

    def test_real_missing_accents_still_fail(self):
        self.assertEqual(self.flagged('Un autor frances…'), ['frances'])
        self.assertEqual(self.flagged('Nueva edicion con informacion tecnica'), ['edicion', 'informacion', 'tecnica'])
        self.assertEqual(tildes.restore_accents('Un autor frances…'), 'Un autor francés…')


class JsStringsScaleTests(unittest.TestCase):
    """21/11 (#1510): `assets/page-order.generated.js` crece con cada libro y recontar las líneas desde el principio
    en cada literal colgó la CI a los 50 min. Las líneas se cuentan una vez y la salida no cambia."""

    def old(self, src):  # la versión cuadrática, como referencia de la salida
        out = []
        for m in tildes.JS_STRING_RE.finditer(src):
            text = m.group(2)
            if len(text) < 8 or ' ' not in text or text.startswith(('http', '/', './', '../')) or '://' in text:
                continue
            line_no = src[:m.start()].count('\n') + 1
            lines = src.splitlines()
            out.append((line_no, text, lines[line_no - 1] if line_no <= len(lines) else text))
        return out

    def test_same_lines_and_context_as_before(self):
        src = ('const a = "una frase con informacion";\nconst b = "x";\n\n'
               "const c = ['otra frase larga', 'ruta/sin-espacios'];\n`plantilla con texto\nde dos lineas`;\n"
               'const d = "http://no se mira";\nconst e = "ultimo trozo de texto"')
        self.assertEqual(tildes.js_strings(src), self.old(src))
        self.assertEqual([n for n, *_ in tildes.js_strings(src)], [1, 4, 8])  # un literal partido en dos líneas no es una frase de JS

    def test_linear_in_the_size_of_the_file(self):
        import time
        src = '\n'.join(f'{{"t": "titulo del libro numero {i}", "u": "/libros/{i}/"}},' for i in range(60000))
        start = time.perf_counter()
        self.assertEqual(len(tildes.js_strings(src)), 60000)
        self.assertLess(time.perf_counter() - start, 10, 'js_strings no puede recontar el fichero en cada literal')


if __name__ == '__main__':
    unittest.main()
