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

    def test_titulo_sin_coletillas_de_amazon(self):
        largo = 'EL ORÁCULO DE YUGGOTH: Una novela corta (Colección Stellarum) (Spanish edition)'
        self.assertEqual(entrevista_libro.titulo_limpio(largo), 'El oráculo de Yuggoth: Una novela corta')

    def test_avatar_redondo_se_recorta_por_dentro(self):
        import entrevista_alta
        from PIL import ImageDraw
        avatar = Image.new('RGB', (400, 400), 'white')
        ImageDraw.Draw(avatar).ellipse((0, 0, 399, 399), fill=(40, 40, 40))
        recorte = entrevista_alta.sin_circulo(avatar)
        self.assertEqual(recorte.getpixel((0, 0)), (40, 40, 40))
        liso = Image.new('RGB', (400, 400), 'white')
        self.assertEqual(entrevista_alta.sin_circulo(liso).size, (400, 400))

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


class RespuestaConNumerosYSinEllos(unittest.TestCase):
    def test_deja_de_numerar_en_los_datos(self):
        import entrevista_cuestionario as c
        dato = {'oficio': 'Escritura'}
        numeros = {clave: n for _, grupo in c.correo(dato) for n, clave, _, _ in grupo}
        texto = (f"{numeros['presentacion']}, Bien.\n\n{numeros['pregunta']}. De la mesa.\n\n{numeros['heredada']}. Una pregunta.\n\n"
                 "Firmo como Ana.\n\nTe adjunto la portada.\n\nSe podría añadir este: https://www.threads.com/@ana\n\nSí puedes publicarlo.\n")
        dichas, _, _ = c.leer(texto, dato)
        self.assertEqual(dichas['presentacion'], 'Bien.')
        self.assertEqual(dichas['heredada'], 'Una pregunta.')
        self.assertEqual(dichas['firma'], 'Firmo como Ana.')
        self.assertIn('threads.com/@ana', dichas['redes'])
        self.assertTrue(dichas['permiso'].startswith('Sí puedes'))

    def test_recomendaria_no_es_titulo(self):
        import entrevista_cuestionario as c
        self.assertEqual(c._recomendado('Recomendaría Lancolía, de Santiago Eximeno.')['titulo'], 'Lancolía')


if __name__ == '__main__':
    unittest.main()
