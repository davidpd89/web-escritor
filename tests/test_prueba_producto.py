"""La mitad de las fichas con precio vigente se declaran `Product` además de `Book`; el resto, igual que siempre."""
import importlib.util
import sys
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import medir_prueba_producto as medidor  # noqa: E402

spec = importlib.util.spec_from_file_location('jsonld_formatos_base', ROOT / 'tests/test_book_jsonld_formatos_saga.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

PRUEBA = next(f'sint-{n}' for n in range(50) if medidor.en_prueba(f'sint-{n}'))
CONTROL = next(f'sint-{n}' for n in range(50) if not medidor.en_prueba(f'sint-{n}'))


def nodo(slug, precio=1890):
    html = base.render(base.ficha(slug, [base.formato('tapa-blanda', 1, precio)]))
    return base.book_node(html), html


class TipoDeLaFichaTest(unittest.TestCase):
    def setUp(self):
        base.builder.WORK_EDITIONS.clear()
        base.builder.WORK_OF.clear()
        base.builder.AUTHOR_TEXTS.clear()

    def test_con_precio_y_en_la_prueba_es_libro_y_producto_con_nombre_y_oferta(self):
        n, html = nodo(PRUEBA)
        self.assertEqual(n['@type'], ['Book', 'Product'])
        self.assertTrue(n['name'])
        self.assertEqual(n['offers']['priceCurrency'], 'EUR')
        self.assertIn('property="og:type" content="book"', html)  # la cabecera sigue reconociendo el libro

    def test_sin_precio_vigente_nunca_es_producto(self):
        n, _ = nodo(PRUEBA, None)
        self.assertEqual(n['@type'], 'Book')
        self.assertNotIn('offers', n)

    def test_el_control_no_cambia(self):
        self.assertEqual(nodo(CONTROL)[0]['@type'], 'Book')

    def test_constructor_y_medidor_reparten_igual(self):
        for n in range(200):
            self.assertEqual(base.builder.en_prueba_producto({'slug': f'libro-{n}'}), medidor.en_prueba(f'libro-{n}'))


class MedidorTest(unittest.TestCase):
    @staticmethod
    def informe(*filas):
        return {'todas_las_paginas': [{'keys': [f'https://x.es/recomendaciones/{r}'], 'clicks': c, 'impressions': i,
                                       'position': 8} for r, c, i in filas]}

    def test_resta_el_cambio_del_control_y_solo_mira_paginas_comunes(self):
        antes = self.informe((f'libros/{PRUEBA}/', 10, 1000), (f'libros/{CONTROL}/', 10, 1000), ('autores/x/', 9, 9))
        despues = self.informe((f'libros/{PRUEBA}/', 20, 1000), (f'libros/{PRUEBA}/#resenas', 10, 1000),
                               (f'libros/{CONTROL}/', 12, 1000), ('libros/solo-despues/', 500, 1000))
        res = medidor.comparar(antes, despues)
        self.assertEqual(res['producto']['despues']['impresiones'], 2000)
        self.assertAlmostEqual(res['efecto_ctr'], 0.005 - 0.002)
        self.assertGreater(res['ruido'], res['efecto_ctr'])

    def test_sin_paginas_no_falla(self):
        self.assertEqual(medidor.comparar({}, {})['efecto_ctr'], 0)


class PruebaRespuesta(unittest.TestCase):
    """Título y descripción con sinopsis y edad, en la mitad de las fichas (02/01/2027)."""

    def libro(self, prueba, **extra):
        slug = next(s for s in (f'libro-{n}' for n in range(50)) if base.builder.en_prueba_respuesta({'slug': s}) is prueba)
        return {'id': 'x1', 'slug': slug, 'titulo': 'El faro', 'autores': ['Ana Autora'], 'sinopsis_breve': 'Una isla.', **extra}

    def test_el_medidor_reparte_como_el_constructor_y_cruza_las_dos_pruebas(self):
        cruce = {}
        for n in range(4000):
            slug = f'libro-{n}'
            self.assertEqual(base.builder.en_prueba_respuesta({'slug': slug}), medidor.en_prueba(slug, 'respuesta'))
            par = (medidor.en_prueba(slug), medidor.en_prueba(slug, 'respuesta'))
            cruce[par] = cruce.get(par, 0) + 1
        self.assertEqual(len(cruce), 4)
        self.assertGreater(min(cruce.values()), 850)

    def test_el_titulo_solo_promete_lo_que_la_ficha_tiene(self):
        casos = [(True, {'edad_recomendada': 'A partir de 16 años'}, 'Sinopsis y edad'), (True, {}, 'Sinopsis y ficha'),
                 (True, {'sinopsis_breve': ''}, 'Libros recomendados'), (False, {'edad_recomendada': 'Adultos'}, 'Libros recomendados')]
        for prueba, extra, cola in casos:
            self.assertEqual(base.builder.book_title(self.libro(prueba, **extra)), f'El faro · Ana Autora | {cola}')

    def test_la_descripcion_dice_la_edad_si_cabe_y_no_la_repite(self):
        def meta(prueba, frase, edad='A partir de 16 años'):
            b = self.libro(prueba, edad_recomendada=edad)
            texto = {'encargo': 2, 'bloques': [{'modulo': 'para_quien', 'texto': frase}]}
            with mock.patch.dict(base.builder.OWN_TEXTS, {'x1': texto}):
                return base.builder.meta_para_quien(b)
        corta = 'Para quien busque una novela de islas, tormentas y secretos.'
        self.assertEqual(meta(True, corta), f'El faro, de Ana Autora. {corta} Edad: a partir de 16 años.')
        self.assertEqual(meta(False, corta), f'El faro, de Ana Autora. {corta}')
        con_edad = 'Desde los 16 años, para quien busque una novela de islas y tormentas.'
        self.assertEqual(meta(True, con_edad), f'El faro, de Ana Autora. {con_edad}')
        larga = 'Para quien busque ' + 'islas y ' * 12 + 'tormentas.'
        self.assertEqual(meta(True, larga), f'El faro, de Ana Autora. {larga}')

    def test_un_proximo_libro_dice_cuando_sale_sin_pasarse_de_160(self):
        def meta(fecha, frase, modulo='para_quien', **extra):
            b = self.libro(True, fecha_publicacion=fecha, **extra)
            texto = {'encargo': 2, 'bloques': [{'modulo': modulo, 'texto': frase}]}
            with mock.patch.dict(base.builder.OWN_TEXTS, {'x1': texto}), mock.patch.object(base.builder, 'HOY', '2027-01-02'):
                return base.builder._own_meta(b)
        corta = 'Para quien busque una novela de islas, tormentas y secretos.'
        edad = {'edad_recomendada': 'A partir de 16 años'}
        self.assertEqual(meta('2027-04-29', corta), f'El faro, de Ana Autora. {corta} Sale el 29 de abril de 2027.')
        self.assertEqual(meta('2027-04-29', corta, **edad),
                         f'El faro, de Ana Autora. {corta} Sale el 29 de abril de 2027. Edad: a partir de 16 años.')
        # Ya a la venta (hoy incluido) o sin fecha: igual que siempre.
        for fecha in ('2027-01-02', '2026-04-29', ''):
            self.assertEqual(meta(fecha, corta), f'El faro, de Ana Autora. {corta}')
        # Si no caben las dos, cae la edad; si no cabe la fecha con letra, va en cifras; si tampoco, cae y queda el título.
        media = 'Para quien busque ' + 'islas y ' * 8 + 'tormentas.'
        self.assertEqual(meta('2027-04-29', media, **edad), f'El faro, de Ana Autora. {media} Sale el 29 de abril de 2027.')
        larga = 'Para quien busque ' + 'islas y ' * 11 + 'tormentas.'
        self.assertEqual(meta('2027-04-29', larga), f'El faro, de Ana Autora. {larga} Sale el 29/4/2027.')
        larga = 'Para quien busque ' + 'islas y ' * 13 + 'tormentas.'
        self.assertEqual(meta('2027-04-29', larga), f'El faro, de Ana Autora. {larga}')
        self.assertNotIn('Sale el', meta('2027-04-29', 'Llega el 29 de abril, para quien busque novelas de islas y tormentas.'))
        # Sin «Para quién es», la descripción de respaldo también la dice.
        self.assertIn('. Sale el 29 de abril de 2027. Antes de elegirlo: ', meta('2027-04-29', corta, 'edad_y_sensibilidad'))


class PruebaEnlace(unittest.TestCase):
    """El enlace de la ficha de libro a su autor lo nombra y dice lo que se busca, en la mitad de los autores (02/01/2027)."""

    def enlace(self, prueba, obras):
        slug = next(s for s in (f'autor-{n}' for n in range(50)) if base.builder.en_prueba_enlace({'slug': s}) is prueba)
        with mock.patch.dict(base.builder.AUTHOR_TEXTS, {slug: {'obras': [{}] * obras}}, clear=True):
            return base.builder.author_link_text({'slug': slug, 'nombre': 'Ana & Autora'})

    def test_nombra_al_autor_solo_si_su_pagina_lleva_el_orden(self):
        igual = 'Todos sus libros y por dónde empezar'
        self.assertEqual(self.enlace(True, 2), 'Todos los libros de Ana &amp; Autora en orden y por dónde empezar')
        for prueba, obras in ((True, 1), (True, 0), (False, 2)):
            self.assertEqual(self.enlace(prueba, obras), igual)

    def test_el_medidor_reparte_como_el_constructor(self):
        for n in range(200):
            self.assertEqual(base.builder.en_prueba_enlace({'slug': f'autor-{n}'}), medidor.en_prueba(f'autor-{n}', 'enlace'))

    def test_mira_las_paginas_de_autor_y_el_puesto(self):
        si, no = (next(s for s in (f'autor-{n}' for n in range(50)) if medidor.en_prueba(s, 'enlace') is x) for x in (True, False))

        def informe(puesto_si, puesto_no):
            filas = ((f'autores/{si}', puesto_si), (f'autores/{no}', puesto_no), (f'libros/{si}', 50))
            return {'todas_las_paginas': [{'keys': [f'https://x.es/recomendaciones/{r}/'], 'clicks': 1, 'impressions': 100,
                                           'position': p} for r, p in filas]}
        res = medidor.comparar(informe(10, 10), informe(7, 9), 'enlace')
        self.assertEqual((res['enlace']['despues']['fichas'], res['control']['despues']['fichas']), (1, 1))
        self.assertAlmostEqual(res['efecto_puesto'], -2)


if __name__ == '__main__':
    unittest.main()
