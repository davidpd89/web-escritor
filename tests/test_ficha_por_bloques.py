"""La ficha de libro por bloques (diseño aprobado por David el 26/12): orden, lo que ya no sale y los carruseles.
Libros sintéticos: nada de la carga real."""
import ast
import re
import unittest
from pathlib import Path
from unittest import mock

from test_ficha_por_donde_empezar import HOY, TEMPLATE, builder, ficha

ROOT = Path(__file__).resolve().parents[1]
LARGA = '\n\n'.join(['Una sinopsis inventada que cuenta bastante para que haya que recortarla. ' * 6] * 4)
VACIO = {'libro_categorias': [], 'categorias': []}


def amazon(n):
    return f'https://www.amazon.es/dp/84000000{n:02d}?tag=prueba-21'


def libro(n, titulo, **extra):
    return ficha(n, titulo, **{'autores': (f'Firma {n}',), 'sinopsis_completa': LARGA, 'sinopsis_breve': LARGA[:200], 'descripcion_breve': LARGA[:200],
                               'formato_edicion': 'tapa-blanda', 'numero_paginas': 320,
                               'formatos_compra': [{'formato': 'tapa-blanda', 'url': amazon(n), 'precio_centimos': 1990, 'fecha_verificacion': HOY}], **extra})


class FichaPorBloques(unittest.TestCase):
    def pagina(self, b, libros=None):
        data = {'libros': libros or [b], **VACIO}
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'author_records', lambda: []), \
                mock.patch.object(builder, 'audit_ratings', lambda root=None: {}):
            return builder.render_book(data, b, TEMPLATE)

    def principal(self, *a):
        page = self.pagina(*a)
        return page[page.index('<main'):page.index('</main>')]

    def test_orden_de_los_bloques(self):
        audio = {'formato': 'audiolibro', 'url': amazon(9), 'precio_centimos': 1799, 'fecha_verificacion': HOY}
        b = libro(1, 'Una novela')
        main = self.principal({**b, 'formatos_compra': [*b['formatos_compra'], audio]})  # las pruebas solo salen si tiene el formato
        marcas = ['class="book-breadcrumb"', 'class="catalogue-cover-panel"', '<h1>', 'id="formatos"', 'class="catalogue-buy-link"', 'class="bk-pruebas"',
                  'class="catalogue-synopsis"', 'class="bk-datos"', 'class="bk-pestanas"', 'id="ficha-tecnica"', 'id="book-faq"']
        pos = [main.index(m) for m in marcas]
        self.assertEqual(pos, sorted(pos), list(zip(marcas, pos)))

    def test_lo_que_david_quito(self):
        main = self.principal(libro(1, 'Una novela'))
        antes_de_las_preguntas = main[:main.index('id="book-faq"')]
        for texto in ('Volver al catálogo', 'Enlaces de afiliado', 'enlaces de afiliado', 'Precio de Amazon del', 'Antes de elegir este libro', '<hr'):
            self.assertNotIn(texto, antes_de_las_preguntas)
        self.assertNotIn('Volver al catálogo', main)
        self.assertNotIn('style=', main)  # la CSP no admite estilos en línea
        # «Anterior/Siguiente» lo añadía el navegador en todas las páginas interiores.
        js = (ROOT / 'assets/v1-editorial-interior-v4.js').read_text(encoding='utf-8')
        self.assertIn('/recomendaciones/libros/', js[js.index('buildSiblingPager'):])

    def test_la_afiliacion_va_en_el_aviso_legal(self):
        """David, 27/12: ni una frase de afiliados en las páginas; el aviso legal, enlazado en el pie, las cubre todas."""
        page = self.pagina(libro(1, 'Una novela'))
        self.assertNotRegex(self.principal(libro(1, 'Una novela')), r'(?i)afiliad')
        self.assertIn('aviso-legal', page)
        aviso = (ROOT / 'aviso-legal.html').read_text(encoding='utf-8')
        for programa in ('Amazon', 'Viator', 'afiliad'):
            self.assertIn(programa, aviso)

    def test_sinopsis_recortada_entera_en_el_html(self):
        main = self.principal(libro(1, 'Una novela'))
        self.assertEqual(main.count('Una sinopsis inventada que cuenta'), 24)
        self.assertIn('for="sinopsis-entera"', main)
        corta = self.principal(libro(1, 'Una novela', sinopsis_completa='Corta y ya.', sinopsis_breve='Corta y ya.', descripcion_breve='Corta y ya.'))
        self.assertNotIn('Leer más', corta)

    def test_cada_pestana_lleva_a_un_bloque_que_existe(self):
        saga = [libro(n, f'El faro {n}', saga=('El faro', n), autores=('Autora Sintética',)) for n in (1, 2, 3)]
        for main in (self.principal(libro(1, 'Una novela')), self.principal(saga[1], saga)):
            tabs = re.findall(r'href="#([^"]+)"', main[main.index('class="bk-pestanas"'):].split('</nav>')[0])
            self.assertIn('ficha-tecnica', tabs)
            for ident in tabs:
                self.assertEqual(main.count(f'id="{ident}"'), 1, ident)
            ids = re.findall(r' id="([^"]+)"', main)
            self.assertEqual(len(ids), len(set(ids)))

    def test_la_saga_en_orden_y_con_el_libro_abierto_marcado(self):
        saga = [libro(n, f'El faro {n}', saga=('El faro', n), autores=('Autora Sintética',)) for n in (3, 1, 2)]
        main = self.principal(saga[2], saga)
        fila = main[main.index('id="saga-libros-list"'):].split('</ul>')[0]
        self.assertEqual(re.findall(r'El faro \d(?=</)', fila), ['El faro 1', 'El faro 2', 'El faro 3'])
        self.assertEqual(fila.count('aria-current="page"'), 1)
        self.assertNotIn(f'href="{builder.url(saga[2])}"', fila)

    def test_ningun_nombre_del_generador_se_define_dos_veces(self):
        """El 26/12 un segundo BESTSELLER_TOP bajó de 100 a 50 la insignia «Más vendido» y un segundo SPECIAL_EDITION rompió el panel."""
        vistos = {}
        for n in ast.parse((ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')).body:
            names = [n.name] if isinstance(n, (ast.FunctionDef, ast.ClassDef)) else [t.id for t in getattr(n, 'targets', []) if isinstance(t, ast.Name)]
            for name in names:
                vistos.setdefault(name, []).append(n.lineno)
        self.assertEqual({k: v for k, v in vistos.items() if len(v) > 1 and k != 'HOY'}, {})  # HOY se fija al arrancar

    def test_carruseles_sin_repetir_y_con_cinco_o_mas(self):
        def puestos(*xs):
            return {'mas_vendidos_amazon': {'fecha': HOY, 'puestos': [{'categoria': c, 'puesto': p} for c, p in xs]}}
        este = libro(1, 'Este', **puestos(('Terror', 9)))
        libros = [este] + [libro(n, f'Terror {n}', **puestos(('Terror', n))) for n in range(2, 9)]
        data = {'libros': libros, **VACIO}
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'audit_ratings', lambda root=None: {}):
            vistos = [(0, None, x) for x in libros[1:6]]
            with mock.patch.object(builder, 'amazon_related', lambda d, b, tope=6: vistos), mock.patch.object(builder, 'related_ranked', lambda d, b, a: []):
                uno, _, vendidos = builder.book_carousels(data, este)
            self.assertIn('Quien miró este libro también vio', uno)
            self.assertEqual(vendidos, '')  # quedan dos sin repetir: no llega a cinco
            with mock.patch.object(builder, 'amazon_related', lambda d, b, tope=6: []), mock.patch.object(builder, 'related_ranked', lambda d, b, a: []):
                uno, _, vendidos = builder.book_carousels(data, este)
        self.assertEqual(uno, '')
        self.assertIn('Los más vendidos en Terror', vendidos)
        self.assertNotIn(f'href="{builder.url(este)}"', vendidos)
        self.assertEqual(vendidos.count('<li'), 7)


if __name__ == '__main__':
    unittest.main()
