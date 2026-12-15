"""La editorial o colección pegada al título entre paréntesis se repara al entrar, no se publica (14/12/2026).

Causa (caso de control isbn-9788417528973): la fuente trajo «Sangre roja y poder azul: (El reinado de Alfonso XIII,
1902-1931) (INCIPIT EDITORES)». Con la editorial en el título la búsqueda del Kindle y del audiolibro en Amazon no casaba
y la ficha enseñaba solo la tapa blanda. La clase es «dato del vendedor pegado al título»: 1631 libros publicados lo
traían. El detector es uno (reading_titles.editorial_al_final) y lo comparten la regla de reparar_en_origen y este control.
"""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
from reading_titles import editorial_al_final, sin_editorial_en_titulo  # noqa: E402

CASOS = (
    ('Sangre roja y poder azul: (El reinado de Alfonso XIII, 1902-1931) (INCIPIT EDITORES)', 'Incipit Editores',
     'Sangre roja y poder azul (El reinado de Alfonso XIII, 1902-1931)'),
    ('Carl el Mazmorrero (Character Limited Edition) (Nova)', 'Nova', 'Carl el Mazmorrero (Character Limited Edition)'),
    ('Los diarios de Emma M. Lion 6 (SUMA)', 'Suma de Letras', 'Los diarios de Emma M. Lion 6'),
    ('El mejor hotel de Kabul: Una historia (Salamandra Miradas)', 'Salamandra', 'El mejor hotel de Kabul: Una historia'),
    ('La corona de Jasad: El trono calcinado libro 2 (Faeris Editorial)', 'Faeris', 'La corona de Jasad: El trono calcinado libro 2'),
)
# Lo que NO es editorial se respeta: otra colección, el año, el título entero entre paréntesis, otra editorial.
INTACTOS = (
    ('Solo un juego más (CAR HOCKEY 1)', 'Planeta'),
    ('Cosas (Planeta)', 'Ediciones B'),
    ('La Norteamérica española (1493-1898)', 'Marcial Pons'),
    ('(Nova)', 'Nova'),
    ('Planeta (Nova)', 'Nova'),
)


class EditorialEnElTitulo(unittest.TestCase):
    def test_se_quita_la_editorial_y_solo_la_editorial(self):
        for titulo, editorial, limpio in CASOS:
            self.assertEqual(sin_editorial_en_titulo(titulo, editorial), limpio)
            self.assertIsNone(editorial_al_final(limpio, editorial), limpio)

    def test_lo_que_no_es_editorial_no_se_toca(self):
        for titulo, editorial in INTACTOS[:-1]:
            self.assertEqual(sin_editorial_en_titulo(titulo, editorial), titulo)
        self.assertEqual(sin_editorial_en_titulo(*INTACTOS[3]), '(Nova)', 'un título que es solo la editorial no se vacía')

    def test_el_caso_de_control_se_repara_con_su_descripcion(self):
        titulo = CASOS[0][0]
        libro = {'id': 'isbn-9788417528973', 'titulo': titulo, 'editorial': 'Incipit Editores',
                 'descripcion_breve': f'{titulo}, de Antonio Liz Vázquez. Edición de Incipit Editores en castellano.'}
        self.assertIn('editorial', origen.REGLAS['editorial_en_titulo'].detecta(libro))
        origen.reparar([libro])
        self.assertEqual(libro['titulo'], CASOS[0][2])
        self.assertTrue(libro['descripcion_breve'].startswith(CASOS[0][2] + ', de Antonio'))
        self.assertEqual([r for r, _ in origen.sin_reparar(libro)], [])
        antes = copy.deepcopy(libro)
        origen.reparar([libro])
        self.assertEqual(libro, antes, 'idempotente')

    def test_tras_reparar_ningun_libro_del_catalogo_conserva_su_editorial_en_el_titulo(self):
        """Control de la CLASE sobre el catálogo real: lo que el repaso de cada carga deja, sin editorial en el título.
        (La carga reescribe los datos y las páginas a la vez; este control no exige que los datos de hoy ya lo estén.)"""
        publicados = [dict(b) for b in store.load(ROOT / 'data/reading-catalogue.json')['libros'] if b.get('estado') == 'publicado']
        origen.reparar(publicados)
        malos = [f'{b["id"]}: {b["titulo"]}' for b in publicados if editorial_al_final(b['titulo'], b.get('editorial'))]
        self.assertEqual(malos[:5], [], f'{len(malos)} títulos siguen con la editorial dentro tras el reparador')
        self.assertTrue(all(b['titulo'].strip() for b in publicados))


if __name__ == '__main__':
    unittest.main()
