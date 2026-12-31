"""Textos que el lector ve mal pintados (ronda exploratoria samuel81, 16/12/2026).

1. «Pensad en Flebas (OZ EDITORIAL)»: las listas de autor, sello, género y semana, el alt de la portada y las
   etiquetas accesibles escribían el título CRUDO con la colección de Amazon entre paréntesis, que display_title
   quita en todo lo demás (03/12). Clase: cualquier sitio que pinte b['titulo'] sin pasar por display_title.
2. «La editorial la incluye en .»: la materia «salud» se retiraba de la frase y, si era la única, quedaba vacía.
   Clase: una frase de plantilla sin su dato.
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'qa'))
import reading_normalizar  # noqa: E402
import textos_renderizados_lector as qa  # noqa: E402

spec = importlib.util.spec_from_file_location('build_textos_renderizados', ROOT / 'scripts/build-reading-catalogue.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def libro(**extra):
    base = {'id': 'isbn-9780000000002', 'slug': 'flebas-9780000000002', 'titulo': 'Pensad en Flebas (OZ EDITORIAL)',
            'autores': ['Iain M. Banks'], 'editorial': 'Oz Editorial', 'isbn13': '9780000000002',
            'portada_local': '/assets/reading-covers/x.webp', 'portada_ancho': 800, 'portada_alto': 1200,
            'edicion': 'Tapa blanda', 'formato_edicion': 'tapa-blanda',
            'portada_fuente_url': 'https://images-na.ssl-images-amazon.com/images/I/x.jpg',
            'autorizacion_o_base_uso': 'Cubierta de la edición tomada de su ficha de Amazon.es'}
    return {**base, **extra}


class TituloSinColeccionEnListasTest(unittest.TestCase):
    def pintado(self, html):
        return re.sub(r'\s+', ' ', build.html.unescape(html))

    def test_lista_con_enlace_de_compra(self):
        original = build.amazon_destination
        build.amazon_destination = lambda _b: 'https://www.amazon.es/dp/B0TEST12345?tag=davidporto-21'
        try:
            html = build.list_book(libro(), '2026-12-11', 'x')
        finally:
            build.amazon_destination = original
        self.assertNotIn('OZ EDITORIAL', html)
        self.assertIn('Pensad en Flebas', html)

    def test_lista_sin_enlace_de_compra_y_proximos(self):
        original = build.amazon_destination
        build.amazon_destination = lambda _b: ''
        try:
            self.assertNotIn('OZ EDITORIAL', build.list_book(libro(), '2026-12-11', 'x'))
        finally:
            build.amazon_destination = original
        build.amazon_destination = lambda _b: 'https://www.amazon.es/dp/B0TEST12345?tag=davidporto-21'
        try:
            self.assertNotIn('OZ EDITORIAL', build.list_book(libro(), '2026-12-11', 'x', upcoming=True))
        finally:
            build.amazon_destination = original

    def test_alt_de_la_portada(self):
        self.assertNotIn('OZ EDITORIAL', build.image(libro()))
        self.assertIn('alt="Portada de Pensad en Flebas — Tapa blanda"', build.image(libro()))

    def test_un_numero_de_serie_se_conserva(self):
        # display_title respeta «(Pecados placenteros 2)»: no es ruido de colección
        self.assertIn('(Pecados placenteros 2)', build.image(libro(titulo='Un libro (Pecados placenteros 2)')))


class FraseVaciaDeMateriaTest(unittest.TestCase):
    def test_se_quita_la_frase_sin_materia(self):
        b = {'descripcion_breve': 'Ago, de Alan. Consta de 272 páginas. La editorial la incluye en . Publicación editorial: 23 de octubre de 2026.'}
        reading_normalizar.normalizar_sinopsis(b)
        self.assertNotIn('incluye en', b['descripcion_breve'])
        self.assertIn('Consta de 272 páginas. Publicación editorial', b['descripcion_breve'])

    def test_la_frase_con_materia_se_respeta(self):
        texto = 'Ago. La editorial la incluye en fantasía, infantil. Publicación editorial: 1 de enero de 2026.'
        b = {'descripcion_breve': texto}
        reading_normalizar.normalizar_sinopsis(b)
        self.assertEqual(b['descripcion_breve'], texto)

    def test_el_catalogo_publicado_no_trae_frases_vacias(self):
        import glob
        import json
        malas = []
        for f in glob.glob(str(ROOT / 'data/reading-catalogue/libros/*.json')):
            d = json.load(open(f, encoding='utf-8'))
            for b in d if isinstance(d, list) else d.get('libros', []):
                if re.search(r'incluye en\s*[.,;]', b.get('descripcion_breve') or ''):
                    malas.append(b['id'])
        self.assertEqual(malas, [])


class TituloConSignosSueltosTest(unittest.TestCase):
    """4. «Vol. 4: .», «tomo I:», «La gotita , la esencia»: subtítulo vacío o espacio antes del signo (25 fichas).
    Clase: puntuación de plantilla sin dato. Se arregla al entrar (normalizar) y en el catálogo ya publicado."""

    CASOS = {
        'Me quiero mucho (libro de cartón): . (Pequeñas manitas)': 'Me quiero mucho (libro de cartón) (Pequeñas manitas)',
        'El dilema de un archidemonio Vol. 4: .': 'El dilema de un archidemonio Vol. 4',
        'Compendio de enfermeria nefrologica tomo I:': 'Compendio de enfermeria nefrologica tomo I',
        'La gotita , la esencia: Los cambios': 'La gotita, la esencia: Los cambios',
        'Las alas invisibles .': 'Las alas invisibles',
        'Un título normal: con subtítulo.': 'Un título normal: con subtítulo.',
        'Instalaciones Geológicas (Colección de Normas del OIEA No.)': 'Instalaciones Geológicas (Colección de Normas del OIEA)',
        'La vuelta al mundo de un novelista (3 vol.)': 'La vuelta al mundo de un novelista (3 vol.)',
        'Historia del NO': 'Historia del NO',
        'Normas (Serie OIEA No. 12)': 'Normas (Serie OIEA No. 12)',
        'Una historia sin fin ......': 'Una historia sin fin ......',   # los puntos suspensivos de la fuente no se tocan
    }

    def test_normalizar_titulo(self):
        for sucio, limpio in self.CASOS.items():
            b = {'titulo': sucio}
            reading_normalizar.normalizar_titulo(b)
            self.assertEqual(b['titulo'], limpio)
            reading_normalizar.normalizar_titulo(b)  # idempotente
            self.assertEqual(b['titulo'], limpio)

    def test_la_descripcion_que_empieza_por_el_titulo_sale_igual(self):
        b = {'descripcion_breve': 'Me quiero mucho (libro de cartón): . (Pequeñas manitas), de Lucía. Edición de X en castellano.'}
        reading_normalizar.normalizar_sinopsis(b)
        self.assertEqual(b['descripcion_breve'], 'Me quiero mucho (libro de cartón) (Pequeñas manitas), de Lucía. Edición de X en castellano.')

    def test_el_catalogo_publicado_no_trae_signos_sueltos(self):
        import glob
        import json
        malos = []
        for f in glob.glob(str(ROOT / 'data/reading-catalogue/libros/*.json')):
            d = json.load(open(f, encoding='utf-8'))
            for b in d if isinstance(d, list) else d.get('libros', []):
                for campo in ('titulo', 'descripcion_breve'):
                    if reading_normalizar.signos_sueltos(b.get(campo) or '') != (b.get(campo) or ''):
                        malos.append((b['id'], campo))
        self.assertEqual(malos, [])


class FechasEnEspanolTest(unittest.TestCase):
    """3. «Última comprobación 2026-10-03»: la fecha ISO salía tal cual en sellos y colecciones del Cuaderno."""

    def test_fecha_larga(self):
        from fecha_es import fecha_larga
        self.assertEqual(fecha_larga('2026-10-03'), '3 de octubre de 2026')
        self.assertEqual(fecha_larga('2026-12-16'), '16 de diciembre de 2026')
        self.assertEqual(fecha_larga('octubre'), 'octubre')   # lo que no es ISO no se toca
        self.assertEqual(fecha_larga(''), '')
        self.assertEqual(fecha_larga('2026-13-01'), '2026-13-01')

    def test_los_constructores_pintan_la_fecha_larga_y_conservan_el_datetime(self):
        for nombre, campo in (('build-editoriales.py', 'verified_at'), ('build-topic-collections.py', 'updated')):
            fuente = (ROOT / 'scripts' / nombre).read_text(encoding='utf-8')
            self.assertIn('fecha_larga(', fuente, nombre)
            for m in re.finditer(r'<time datetime="[^"]*">\{esc\(([^}]*)\)\}</time>', fuente):
                if campo in m.group(0):
                    self.assertTrue(m.group(1).startswith('fecha_larga('), f'{nombre}: {m.group(0)}')


class DetectorDelRecorridoTest(unittest.TestCase):
    """qa/textos_renderizados_lector.py: el detector puro encuentra cada clase de fallo y no se queja de lo correcto."""

    def reglas(self, texto, alts=None, sinopsis=None):
        return {h['regla'] for h in qa.detectar(texto, alts, sinopsis)}

    def test_encuentra(self):
        casos = {
            'entidad-html': 'Fuego &amp; hielo',
            'plural-1': 'Hay 1 libros en la lista',
            'cifra-sin-miles': 'Libro 19768 de 26125',
            'fecha-iso-visible': 'Comprobado: 2026-10-03',
            'etiqueta-huerfana': 'Datos\nPáginas:\n',
            'espacio-antes-signo': 'La editorial la incluye en . Publicación',
            'puntos-dobles': 'Un texto cortado.... y ya',
            'fecha-ingles': 'Published December 5, 2026',
            'comillas-angulares': 'dice «hola y sigue',
        }
        for regla, texto in casos.items():
            self.assertIn(regla, self.reglas(texto), regla)

    def test_alt_y_sinopsis(self):
        self.assertIn('alt-repetido', self.reglas('x', ['Portada de A', 'Portada de A']))
        self.assertIn('sinopsis-cortada', self.reglas('x', None, ['palabra ' * 30 + 'cortada a media pal']))

    def test_no_se_queja_de_lo_correcto(self):
        self.assertEqual(self.reglas('Fuego & hielo\n1 libro\n19.768 de 26.125\nComprobado: 3 de octubre de 2026\n'
                                     'ISBN 9788418431432\nAño 2026\nDice «hola».'), set())


if __name__ == '__main__':
    unittest.main()
