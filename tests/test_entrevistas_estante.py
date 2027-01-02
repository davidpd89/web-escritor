"""Estanterías de las entrevistas: todos los libros con su portada, y las dos herramientas que lo hacen solo."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import entrevista_estante as estante  # noqa: E402
import entrevista_gmail as gmail  # noqa: E402


class Estanterias(unittest.TestCase):
    def test_ningun_libro_publicado_va_solo_con_el_nombre(self):
        """Marisol y Salvatore salieron el 02/01 con la estantería sin portadas."""
        for ruta in sorted((ROOT / 'data/entrevistas').glob('*.json')):
            item = json.loads(ruta.read_text(encoding='utf-8'))
            if item.get('aprobada') is not True:
                continue
            for libro in item.get('estanteria', []):
                with self.subTest(entrevista=ruta.stem, libro=libro['titulo']):
                    self.assertTrue(estante.tiene_portada(libro),
                                    f'sin portada: python scripts/entrevista_estante.py {ruta.stem}')

    def test_apple_no_da_un_fasciculo_ni_otro_autor(self):
        libro = lambda nombre, autor, n: {'trackName': nombre, 'artistName': autor, 'artworkUrl100': f'{n}/100x100bb.jpg'}
        hallados = [libro('Juego de tronos nº 03/04', 'George R.R. Martin', 'fasciculo'),
                    libro('Juego de tronos', 'Otra Persona', 'ajeno'),
                    libro('Juego de tronos (Canción de Hielo y Fuego 1)', 'George R.R. Martin', 'bueno')]
        self.assertEqual(estante.elegir_apple(hallados, 'Juego de tronos', 'George R. R. Martin'), 'bueno/900x900bb.jpg')

    def test_la_imagen_general_de_la_web_no_es_una_portada(self):
        meta = '<meta property="og:image" content="{}">'
        self.assertEqual(estante.portada_de_ficha(meta.format('https://x.test/assets/og.jpg')), '')
        self.assertTrue(estante.portada_de_ficha(meta.format('https://x.test/isbn-9798337526829.webp')))


class Envios(unittest.TestCase):
    def test_solo_sale_lo_que_va_a_quien_toca(self):
        bien = (['a@x.test'], 'a@x.test', 'Hola, Ana:\nTu entrevista', 'Ana', False, [])
        self.assertEqual(gmail.problemas(*bien), [])
        self.assertTrue(gmail.problemas(['otro@x.test'], *bien[1:]))
        self.assertTrue(gmail.problemas(*bien[:2], 'Hola, Marta:', *bien[3:]))
        self.assertTrue(gmail.problemas(*bien[:4], True, []))
        self.assertTrue(gmail.problemas(*bien[:2], 'Hola, Ana:\nMadrid · +34 600 000 000', *bien[3:]))
        self.assertTrue(gmail.problemas(*bien[:5], ['foto.jpg']))

    def test_la_invitacion_saluda_y_enlaza(self):
        texto = gmail.invitacion('Ana', 'en noviembre')
        self.assertIn('Hola, Ana:', texto)
        self.assertIn('/recomendaciones/entrevistas/', texto)
        self.assertIn(gmail.YA_ENVIADO['invitar'], texto)


if __name__ == '__main__':
    unittest.main()
