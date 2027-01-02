"""La colección «Cozy Mystery» de Alma no va entre el título y la serie (02/01/2027, 20 fichas)."""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
from reading_titles import display_title, sin_coleccion_cozy  # noqa: E402

CASOS = (  # (título real, número de Amazon, título limpio)
    ('Asesinato en el huerto de pepinos (Cozy Mystery Juvenil): Misterios de Flavia de Luce / Mysteries of Flavia de Luce Volume 1', 1,
     'Asesinato en el huerto de pepinos (Misterios de Flavia de Luce 1)'),
    ('La muerte cuelga de un hilo (Cozy Mystery Juvenil): Los Misterios de Flavia de Luce / Mysteries of Flavia de Luce: 2', None,
     'La muerte cuelga de un hilo (Misterios de Flavia de Luce 2)'),
    ('Elemental, querida lectora (Cozy Mystery): Misterios en la Librería Sherlock Holmes', 1,
     'Elemental, querida lectora (Misterios en la Librería Sherlock Holmes 1)'),
    ('Blanca Navidad y café negro (Cozy Mystery): Volume 3', 3, 'Blanca Navidad y café negro'),
    ('La chica del autobús 88 (Cozy Mystery): 1', None, 'La chica del autobús 88'),
    ('Mirror Lake (Cozy Mystery)', None, 'Mirror Lake'),
    ('Último baile en Salzburgo: una novela de cozy mystery', 4, 'Último baile en Salzburgo: una novela de cozy mystery'),
)


class ColeccionCozy(unittest.TestCase):
    def test_queda_la_serie_y_se_va_la_coleccion(self):
        for titulo, numero, limpio in CASOS:
            self.assertEqual(sin_coleccion_cozy(titulo, numero), limpio)
            self.assertEqual(sin_coleccion_cozy(limpio, numero), limpio, 'idempotente')

    def test_el_reparador_conserva_la_direccion(self):
        titulo, numero, limpio = CASOS[0]
        libro = {'id': 'isbn-9788419599537', 'slug': 'asesinato-cozy', 'titulo': titulo, 'autores': ['Alan Bradley'],
                 'saga_amazon': {'nombre': 'Cozy Mystery Juvenil', 'numero': numero}}
        origen.reparar([libro])
        self.assertEqual((libro['titulo'], libro['slug']), (limpio, 'asesinato-cozy'))
        antes = copy.deepcopy(libro)
        origen.reparar([libro])
        self.assertEqual(libro, antes)

    def test_la_edad_con_barra_es_coletilla(self):
        self.assertEqual(display_title('Los Superpreguntones (Castellano - A PARTIR DE 5/6 AÑOS - Otros libros)'), 'Los Superpreguntones')

    def test_ningun_titulo_publicado_lleva_la_coleccion(self):
        malos = [f'{b["id"]}: {b["titulo"]}' for b in store.load(ROOT / 'data/reading-catalogue.json')['libros']
                 if b.get('estado') == 'publicado' and origen.REGLAS['coleccion_cozy'].detecta(b)]
        self.assertEqual(malos, [])


if __name__ == '__main__':
    unittest.main()
