"""Las herramientas de publicar una entrevista: imagen de compartir, alta del autopublicado, duplicados y lista de pasos."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import entrevista_duplicados as duplicados  # noqa: E402
import entrevista_estado as estado  # noqa: E402
import entrevista_libro as libro  # noqa: E402
import tarjeta_entrevista as tarjeta  # noqa: E402

ITEM = {'nombre': 'Ana Prueba', 'frase': 'La luz no se apaga: se guarda.', 'libro': 'El faro de los mapas'}
LEIDO = {'titulo': 'El faro', 'formato': 'Formato: Tapa blanda', 'portada': 'https://m.media-amazon.com/images/I/x.jpg', 'precio': '17,90 €',
         'sinopsis': 'Un faro apagado. Un mapa sin un pueblo.',
         'detalles': {'ISBN-13': '979-8000000002', 'Fecha de publicación': '29 septiembre 2026', 'Idioma': 'Español',
                      'Longitud de impresión': '120 páginas', 'Editorial': 'Independently published'}}


class Herramientas(unittest.TestCase):
    def test_adjunto_con_nombre_interminable_cabe_en_windows(self):
        import entrevista_bajar
        largo = entrevista_bajar.nombre_seguro('61bw' * 80 + '.jpg', set())
        self.assertTrue(largo.endswith('.jpg') and len(largo) <= 80)

    def test_las_tres_imagenes_salen_a_su_medida(self):
        foto, portada = Image.new('RGB', (800, 1000), 'gray'), Image.new('RGB', (500, 800), 'red')
        for forma, medida in (('enlace', (1200, 630)), ('publicacion', (1080, 1350)), ('historia', (1080, 1920))):
            self.assertEqual(tarjeta.tarjeta(ITEM, foto, portada, forma).size, medida)
            self.assertEqual(tarjeta.tarjeta(ITEM, foto, None, forma).size, medida)

    def test_libro_autopublicado_desde_su_ficha(self):
        b = libro.libro_de('B000000000', 'Ana Prueba', LEIDO, '2027-01-01')
        self.assertEqual((b['id'], b['autopublicado'], b['fecha_publicacion'], b['idioma']), ('isbn-9798000000002', True, '2026-09-29', 'es'))
        self.assertEqual(b['formatos_compra'][0]['precio_centimos'], 1790)
        self.assertEqual(b['sinopsis_tipo'], 'extracto_editorial')
        self.assertEqual(b['precios_amazon_revision'], '2027-01-01')

    def test_los_precios_del_alta_cumplen_el_contrato_del_catalogo(self):
        leido = {**LEIDO, 'kindle': 'Versión Kindle 0,00€ o 0,89 € para comprar', 'dura': 'Tapa dura 24,90 €'}
        b = libro.libro_de('B000000000', 'Ana Prueba', leido, '2027-01-01', kindle='B000000001', tapa_dura='B000000002')
        self.assertIsNone(libro.reparar_en_origen.detecta_precios(b, date(2027, 1, 1)))
        self.assertEqual([(o['formato'], o.get('precio_centimos')) for o in b['formatos_compra']],
                         [('tapa-blanda', 1790), ('tapa-dura', 2490), ('ebook', None)])
        self.assertIn('tag=davidporto-21', b['url_amazon_afiliada'])

    def test_busca_una_frase_larga_y_compara_tramos(self):
        texto = 'Sí. Los ordené cronológicamente como quien ordena fotografías antiguas dentro de una caja.'
        self.assertTrue(duplicados.frase(texto).startswith('Los ordené'))
        self.assertEqual(duplicados.frase('Corta.'), '')
        self.assertTrue(duplicados.tramos(texto) & duplicados.tramos('Antes: ' + texto.upper()))

    def test_sin_ficha_dice_lo_que_falta(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data/entrevistas').mkdir(parents=True)
            pasos, _ = estado.revisa('ana-prueba', root, root / 'casa')
            self.assertFalse(any(hecho for hecho, _ in pasos))
            ficha = root / 'data/entrevistas/ana-prueba.json'
            ficha.write_text(json.dumps({'slug': 'ana-prueba', 'oficio': 'Ilustración', 'entradilla': 'Dibuja.'}), encoding='utf-8')
            (root / 'data/reading-authors.json').write_text('{"autores": []}', encoding='utf-8')
            pasos, avisos = estado.revisa('ana-prueba', root, root / 'casa')
            hechos = {que for hecho, que in pasos if hecho}
            self.assertEqual(hechos, {'ficha de la entrevista (entrevista_alta.py)', 'entradilla'})
            self.assertIn('Apartados sin contenido', avisos[0])


if __name__ == '__main__':
    unittest.main()
