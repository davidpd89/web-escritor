"""Fallos que un lector ve en las fichas (ronda exploratoria samuel71, 15/12/2026).

1. «Título: null»: la fuente trae un subtítulo literal «null» y acababa en el título y en la descripción.
   Clase: cualquier valor nulo de la fuente escrito como texto (null, none, undefined, nan) pegado al título.
2. «1 páginas»: el recuento se escribía siempre en plural. Clase: cualquier recuento con nombre en plural fijo.
3. Autores de la ficha con enlace en línea que no parten una coma sola al principio de línea (CSS).
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reading_titles import etiqueta_paginas, tidy_title  # noqa: E402

spec = importlib.util.spec_from_file_location('build_catalogo_ficha_lector', ROOT / 'scripts/build-reading-catalogue.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class TituloConSubtituloNuloTest(unittest.TestCase):
    def test_subtitulo_null_se_quita(self):  # isbn-9789564144450, 9781387426133, 9781944508517
        for sucio, limpio in (('Sin Prestar Atención: null', 'Sin Prestar Atención'),
                              ("Falling for my mother's boss: null", "Falling for my mother's boss"),
                              ('Diásporas y éxodos: NULL', 'Diásporas y éxodos'),
                              ('Un libro: None', 'Un libro'),
                              ('Otro libro : undefined', 'Otro libro'),
                              ('Otro más: NaN', 'Otro más')):
            self.assertEqual(tidy_title(sucio), limpio)

    def test_un_titulo_que_dice_null_de_verdad_se_respeta(self):
        self.assertEqual(tidy_title('El nulo y el vacío'), 'El nulo y el vacío')
        self.assertEqual(tidy_title('None'), 'None')  # el título entero no se vacía


class EtiquetaPaginasTest(unittest.TestCase):
    def test_singular_y_plural(self):
        self.assertEqual(etiqueta_paginas(1), '1 página')
        self.assertEqual(etiqueta_paginas(2), '2 páginas')
        self.assertEqual(etiqueta_paginas(480), '480 páginas')

    def test_el_constructor_no_escribe_1_paginas(self):
        fuente = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        fuente += (ROOT / 'scripts/reading_intake_pipeline.py').read_text(encoding='utf-8')
        sueltas = re.findall(r"""\{[^{}]*numero_paginas[^{}]*\}\s*páginas|numero_paginas'\]\)\s*\+\s*'?\s*páginas|numero_paginas\"\]\}\s*páginas""", fuente)
        self.assertEqual(sueltas, [], 'usar etiqueta_paginas(): «1 páginas» sale mal')


class CatalogoRealTest(unittest.TestCase):
    def test_ningun_libro_con_null_en_el_titulo_ni_1_paginas(self):
        import reading_catalogue_store as store
        from reading_normalizar import normalizar_sinopsis
        libros = store.load(ROOT / 'data/reading-catalogue.json')['libros']
        sucios = [b['isbn13'] for b in libros if re.search(r':\s*(?:null|none|undefined|nan)\s*$', b['titulo'], re.I)]
        self.assertEqual(sucios, [])
        plural = [b['isbn13'] for b in libros if re.search(r'(?<![\d.,])1 páginas', b.get('descripcion_breve') or '')]
        self.assertEqual(plural, [])
        libro = {'descripcion_breve': 'Tarot, de Varios autores. Consta de 1 páginas. La editorial la incluye en ocio.'}
        normalizar_sinopsis(libro)
        self.assertIn('Consta de 1 página.', libro['descripcion_breve'])


class AutoresEnLineaTest(unittest.TestCase):
    def test_enlace_de_autor_no_es_inline_block(self):
        """Con inline-block un nombre largo que se parte en dos líneas deja la coma sola al inicio de la tercera. En la
        tarjeta no puede pasar (una sola línea con puntos suspensivos) y necesita inline-block para medir 24 px."""
        css = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')
        reglas = re.findall(r'[^{}]*\.catalogue-author a\{[^}]*\}', css)
        self.assertGreaterEqual(len(reglas), 2)  # la de la ficha y la de la tarjeta
        for regla in reglas:
            if 'data-card="libro"' in regla:
                self.assertRegex(css, r'\[data-card="libro"\] \.catalogue-author\{[^}]*white-space:nowrap')
                continue
            self.assertNotIn('inline-block', regla)


if __name__ == '__main__':
    unittest.main()
