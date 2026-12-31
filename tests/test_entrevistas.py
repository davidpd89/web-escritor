"""/recomendaciones/entrevistas/: mismo marco que autores y catálogo, y solo sale lo aprobado y bien formado."""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import entrevistas  # noqa: E402

spec = importlib.util.spec_from_file_location('builder', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

FICHA = {'slug': 'ana-prueba', 'nombre': 'Ana <Prueba>', 'oficio': 'Escritura', 'profesion': 'Escritora', 'libro': 'Un libro',
         'frase': 'Escribo para entender.', 'foto': '/assets/entrevistas/ana.webp', 'fecha': '2027-01-15', 'aprobada': True}


class Entrevistas(unittest.TestCase):
    def raiz(self, tmp, **cambios):
        root = Path(tmp)
        (root / 'data/entrevistas').mkdir(parents=True)
        (root / 'assets/entrevistas').mkdir(parents=True)
        (root / 'assets/entrevistas/ana.webp').write_bytes(b'x')
        (root / 'data/entrevistas/ana-prueba.json').write_text(json.dumps({**FICHA, **cambios}), encoding='utf-8')
        return root

    def test_sin_aprobar_no_sale(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(entrevistas.load(self.raiz(tmp, aprobada=False)), [])

    def test_recien_dada_de_alta_no_rompe_la_web(self):
        tarjeta = '/assets/entrevistas/ana-prueba-compartir.jpg'        # aún sin crear
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(entrevistas.load(self.raiz(tmp, aprobada=False, compartir=tarjeta)), [])
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(entrevistas.InterviewError):
                entrevistas.load(self.raiz(tmp, compartir=tarjeta))

    def test_frase_larga_se_rechaza(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(entrevistas.InterviewError):
                entrevistas.load(self.raiz(tmp, frase='palabra ' * 16))

    def pagina(self, items):
        template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        with mock.patch.object(builder, 'oficios_con_lista', return_value=[]):
            return builder.render_interviews_page({}, template, items)

    def test_pagina_vacia_invita_y_lleva_la_pestana(self):
        html = self.pagina([])
        self.assertIn('https://davidportodiaz.com/recomendaciones/entrevistas/', html)
        self.assertIn('data-email-reveal data-email-subject="Entrevista"', html)
        self.assertNotIn('davidportodiaz@gmail.com', html.split('<main')[1].split('</main>')[0])
        self.assertIn('aria-current="page">Entrevistas</a>', html)
        self.assertEqual(html.count('<h1'), 1)
        self.assertIn(entrevistas.SECCION, html)
        self.assertNotIn('{{', html.split('<main')[1].split('</main>')[0])

    def test_tarjeta_escapada(self):
        html = self.pagina([FICHA])
        self.assertIn('Ana &lt;Prueba&gt;', html)
        self.assertIn('/recomendaciones/entrevistas/ana-prueba/', html)

    def test_imagenes_del_listado_existen(self):
        html = self.pagina([])
        rutas = set(re.findall(r'/assets/entrevistas/listado-[a-z0-9-]+[.](?:webp|jpg)', html))
        self.assertIn('/assets/entrevistas/listado-compartir.jpg', rutas)
        self.assertGreaterEqual(len(rutas), 7)
        for ruta in rutas:
            self.assertTrue((ROOT / ruta.lstrip('/')).is_file(), ruta)

    def test_buscadores_descripcion_corta_y_lista_solo_con_entrevistas(self):
        vacia, con_una = self.pagina([]), self.pagina([FICHA])
        self.assertLessEqual(len(re.search(r'<meta name="description" content="([^"]+)"', vacia)[1]), 160)
        self.assertNotRegex(vacia, r'"ItemList"')
        self.assertRegex(con_una, r'"ItemList"')
        self.assertRegex(vacia, r'"BreadcrumbList"')

    def test_el_ejemplo_no_se_indexa_ni_se_lista(self):
        item = next(e for e in entrevistas.load(ROOT) if e['slug'] == 'ejemplo')
        self.assertTrue(item['ejemplo'])
        template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        html = builder.render_interview_page(template, item)
        self.assertIn('noindex', html)
        self.assertIn('/assets/entrevista.css', html)
        self.assertIn('ejemplo-compartir.jpg', html)
        for bloque in ('La chispa', 'Mi trozo favorito', 'La conversación', 'En una línea', 'Para quién es', 'De cosecha propia', 'Su estantería'):
            self.assertIn(bloque, html)

    def test_cita_sin_explicacion_no_se_pierde(self):
        html = entrevistas.cuerpo({**FICHA, 'trozo': {'cita': 'Solo la cita'}}, 'https://x/', {'whatsapp': 'a', 'telegram': 'b', 'discord': 'c'})
        self.assertIn('Solo la cita', html)

    def test_amazon_sin_etiqueta_se_rechaza(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(entrevistas.InterviewError):
                entrevistas.load(self.raiz(tmp, libro_enlace='https://www.amazon.es/dp/8408163356'))

    def test_entrevistas_en_el_desplegable_de_autores(self):
        with mock.patch.object(builder, 'oficios', return_value={}), mock.patch.object(builder, 'gente_pantalla', return_value={}), \
                mock.patch.object(builder, 'premios', return_value={'paginas': []}), mock.patch.object(builder, 'amazon_categories', return_value=[]), \
                mock.patch.object(builder, 'amazon_sagas', return_value=[]), mock.patch.object(builder, 'format_page_books', return_value=[]), \
                mock.patch.object(builder, 'accent_slugs', return_value=[]), \
                mock.patch.object(builder.oficios_libro, 'OFICIOS', {}), mock.patch.object(builder.oficios_libro, 'PANTALLA', {}):
            menu = json.loads(builder.menu_libros({}, [], [], False))
        self.assertIn(['Entrevistas', entrevistas.BASE], menu[builder.AUTHORS_BASE][0]['enlaces'])


if __name__ == '__main__':
    unittest.main()
