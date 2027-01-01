"""Lo que se escapó en la primera entrevista publicada (01/01): precio partido, transparencia en negro, botones."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import entrevista_imagen
import entrevista_libro
import entrevistas
from PIL import Image


class Repaso(unittest.TestCase):
    def test_precio_partido_en_lineas(self):
        self.assertEqual(entrevista_libro.centimos('29\n,\n95€'), 2995)
        self.assertEqual(entrevista_libro.centimos('Versión Kindle 5,99\xa0€ con un ahorro'), 599)
        self.assertIsNone(entrevista_libro.centimos(''))
        self.assertEqual(entrevista_libro.centimos('Versión Kindle 0,00€ 0,00€ o 0,89 € para comprar'), 89)

    def test_fondo_transparente_va_en_azul(self):
        with tempfile.TemporaryDirectory() as carpeta:
            origen = Path(carpeta) / 'mockup.png'
            imagen = Image.new('RGBA', (400, 600), (0, 0, 0, 0))
            imagen.paste((200, 0, 0, 255), (50, 50, 350, 550))
            imagen.save(origen)
            self.assertEqual(entrevista_imagen.prepara(origen).getpixel((0, 0)), (29, 79, 150))

    def test_todas_las_redes_y_copiar_de_verdad(self):
        html = entrevistas.compartir('https://davidportodiaz.com/x/', 'Nombre', 'https://davidportodiaz.com/x.jpg')
        for red in ('WhatsApp', 'Telegram', 'X', 'Facebook', 'LinkedIn', 'Threads', 'Bluesky', 'Pinterest', 'Correo'):
            self.assertIn(f'title="{red}"', html)
        self.assertIn('data-copiar', html)
        self.assertIn('Más opciones para compartir', html)

    def test_la_lista_sale_en_la_ficha_del_libro(self):
        item = {'redes': [{'nombre': 'Lista', 'url': 'https://open.spotify.com/p', 'en_libro': True}, {'nombre': 'Web', 'url': 'https://x.es'}]}
        html = entrevistas.en_la_ficha_del_libro(item)
        self.assertIn('open.spotify.com', html)
        self.assertNotIn('x.es', html)


if __name__ == '__main__':
    unittest.main()
