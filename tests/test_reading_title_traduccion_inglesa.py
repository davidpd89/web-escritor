"""La traducción inglesa del título tras una barra se repara al entrar, no se publica (24/12/2026).

Causa (~460 fichas publicadas, sobre todo sellos de Penguin Random House en América): la tienda trae «El Erotismo /
Erotism» o «El hijo de Neptuno / The Son of Neptune: 2 (Los héroes del Olimpo / The Heroes of Olympus)». El inglés no
es del título: sale en el h1, en el <title>, en el slug de los libros nuevos y en la búsqueda del Kindle y del audiolibro.
La clase es «título traducido pegado al original». Se prefiere precisión a cobertura: packs y estuches («No-cosas /
Infocracia»), colecciones («Vhl / Santillana Usa») y lo que no suena claramente inglés («Basura / Garbage») se respetan.
El detector es uno (reading_titles.traduccion_inglesa) y lo comparten tidy_title, la regla traduccion_inglesa de
reparar_en_origen y este control.
"""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
from reading_titles import sin_traduccion_inglesa, tidy_title, traduccion_inglesa  # noqa: E402

CASOS = (  # títulos reales del catálogo publicado el 24/12/2026
    ('El Erotismo / Erotism', 'El Erotismo'),
    ('El hijo de Neptuno / The Son of Neptune: 2 (Los héroes del Olimpo / The Heroes of Olympus)',
     'El hijo de Neptuno: 2 (Los héroes del Olimpo)'),
    ('Salvavidas para madres autónomas / Lifeline for Independent Mothers: Un manual con respuestas para maternar en solitario',
     'Salvavidas para madres autónomas: Un manual con respuestas para maternar en solitario'),
    ('Tierra de todos: Nuestro momento para crear una nación de iguales / A Country for All: An Immigrant Manifesto '
     '(Vintage Espanol)', 'Tierra de todos: Nuestro momento para crear una nación de iguales (Vintage Espanol)'),
    ('Mi Vida En La Escuela / The New School (El Diario de Wiska)', 'Mi Vida En La Escuela (El Diario de Wiska)'),
    ('Un martes más tranquilo: 9 maneras de aplacar el caos y darse tiempo para lo que sí importa / Tranquility by Tuesday: '
     '9 Ways to Calm the Chaos and ... / 9 Ways to Calm the Chaos and Make Time',
     'Un martes más tranquilo: 9 maneras de aplacar el caos y darse tiempo para lo que sí importa'),
    ('La tumba (Edición conmemorativa) / The Tomb (Commemorative Edition)', 'La tumba (Edición conmemorativa)'),
    ('Crónicas marianas: Relatos de una soltera (casi) siempre en crisis / The Mariana Chronicles: Tales of a Single Woman '
     'in (Nearly) Perpetual Crisis: ... of a Single Woman in Nearly Perpetual Crisis',
     'Crónicas marianas: Relatos de una soltera (casi) siempre en crisis'),
    ('¿Qué es el budismo? / What is Buddhism?', '¿Qué es el budismo?'),
    ('Madame Borges (Novela Autobiográfica / An Autobiographical Novel)', 'Madame Borges (Novela Autobiográfica)'),
)

INTACTOS = (
    'Estuche Byung Chul Han: No-cosas / Infocracia / Vida Contemplativa',
    'Pack Vive sin miedo: Sin miedo / El método',
    'Inclusión y motivación / pertenencia y compromiso',
    'Mi caballo (Serie Verde (Vhl / Santillana Usa))',
    'Mitos de rechupete: Del chocolate a la pizza: 79 (Las Tres Edades / Nos Gusta Saber)',
    'Caza mayor / el homenaje / apagón: XIX Certámen animat.Sur: 177 (Teatro Contemporáneo)',
    'Basura / Garbage',
    'The Lord of the Rings / The Return of the King',
    'El código bushido: La filosofía de los samuráis / Edición comentada por Marcos Cartagena',
)


class TraduccionInglesa(unittest.TestCase):
    def test_se_quita_la_traduccion_y_solo_la_traduccion(self):
        for titulo, limpio in CASOS:
            self.assertEqual(sin_traduccion_inglesa(titulo), limpio)
            self.assertIsNone(traduccion_inglesa(limpio), limpio)

    def test_lo_que_no_es_traduccion_no_se_toca(self):
        for titulo in INTACTOS:
            self.assertIsNone(traduccion_inglesa(titulo), titulo)
            self.assertEqual(sin_traduccion_inglesa(titulo), titulo)

    def test_la_entrada_ya_la_quita(self):
        self.assertEqual(tidy_title('Cerebro sin edad / The Ageless Brain'), 'Cerebro sin edad')

    def test_el_reparador_la_quita_con_su_descripcion(self):
        titulo, limpio = CASOS[0]
        libro = {'id': 'isbn-9786073800000', 'titulo': titulo, 'autores': ['Georges Bataille'],
                 'descripcion_breve': f'{titulo}, de Georges Bataille. Edición de Debolsillo en castellano.'}
        self.assertIn('traducción inglesa', origen.REGLAS['traduccion_inglesa'].detecta(libro))
        origen.reparar([libro])
        self.assertEqual(libro['titulo'], limpio)
        self.assertTrue(libro['descripcion_breve'].startswith(limpio + ', de Georges'))
        self.assertEqual([r for r, _ in origen.sin_reparar(libro)], [])
        antes = copy.deepcopy(libro)
        origen.reparar([libro])
        self.assertEqual(libro, antes, 'idempotente')

    def test_tras_reparar_ningun_titulo_publicado_lleva_su_traduccion_inglesa(self):
        """Control de la CLASE sobre el catálogo real tras el repaso de entrada de cada carga."""
        publicados = [dict(b) for b in store.load(ROOT / 'data/reading-catalogue.json')['libros'] if b.get('estado') == 'publicado']
        origen.reparar(publicados)
        malos = [f'{b["id"]}: {b["titulo"]}' for b in publicados if traduccion_inglesa(b['titulo'])]
        self.assertEqual(malos[:5], [], f'{len(malos)} títulos siguen con su traducción inglesa tras el reparador')
        self.assertTrue(all(b['titulo'].strip() for b in publicados))


if __name__ == '__main__':
    unittest.main()
