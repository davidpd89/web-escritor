"""ISBN del propio libro dentro del título, «::» y signos colgando al final (25/12/2026, ~35 fichas publicadas)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_normalizar as n  # noqa: E402
from reading_titles import tidy_title  # noqa: E402


class TituloLimpio(unittest.TestCase):
    def test_quita_el_isbn_propio_y_solo_ese(self):
        libro = {'titulo': 'Peregrinos de9788491657651 la esperanza: 291 (Cuadernos Phase)', 'isbn13': '9788491657651',
                 'descripcion_breve': 'Peregrinos de9788491657651 la esperanza: 291 (Cuadernos Phase), de Manuel.'}
        n.normalizar_titulo(libro)
        self.assertEqual(libro['titulo'], 'Peregrinos de la esperanza: 291 (Cuadernos Phase)')
        self.assertEqual(libro['descripcion_breve'], 'Peregrinos de la esperanza: 291 (Cuadernos Phase), de Manuel.')
        self.assertEqual(n.sin_su_isbn('Gödel, Escher, Bach (Divulgación) - 9788490660690', '9788490660690'),
                         'Gödel, Escher, Bach (Divulgación)')
        for titulo in ('9788490660690', 'Guía 9780000000000 de códigos'):
            self.assertEqual(n.sin_su_isbn(titulo, '9788490660690'), titulo)

    def test_los_enlaces_ingleses_no_son_siglas(self):
        for sucio, limpio in (('The legend OF zelda: Twilight princess 11', 'The legend of zelda: Twilight princess 11'),
                              ('Make 07 the exorcist Fall IN love', 'Make 07 the exorcist Fall in love'),
                              ('THE GOD OF TIME', 'The god of time'),
                              ("The player who can't level UP 01: 1", "The player who can't level up 01: 1")):
            self.assertEqual(tidy_title(sucio), limpio)
            self.assertEqual(tidy_title(limpio), limpio)
        for igual in ('Manual de la IA en la UE', 'Todo sobre IN SITU ediciones', 'Guía del TO'):
            self.assertEqual(tidy_title(igual), igual)

    def test_signos(self):
        for sucio, limpio in (('Errancias:: Prácticas artísticas', 'Errancias: Prácticas artísticas'),
                              ('20 poemas para ser leídos en el tranvía;', '20 poemas para ser leídos en el tranvía'),
                              ('Tratado de Electrónica Libro II -', 'Tratado de Electrónica Libro II'),
                              ('86 -eighty six- Vol. 2: -', '86 -eighty six- Vol. 2'),
                              ('Hajime no Ippo n? 17 (Manga Shonen)', 'Hajime no Ippo nº 17 (Manga Shonen)'),
                              ('Con la mirada: -Poemas-', 'Con la mirada: -Poemas-'),
                              ('Unos poemas después…', 'Unos poemas después…')):
            self.assertEqual(n.signos_sueltos(sucio), limpio)
            self.assertEqual(n.signos_sueltos(limpio), limpio, 'idempotente')


if __name__ == '__main__':
    unittest.main()
