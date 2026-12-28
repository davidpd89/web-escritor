"""Contrato de datos: ningún texto de un libro publicado trae mojibake o caracteres de sustitución.

Origen (19/11): la carga publicó «El origen de los Âsanas» (la fuente trajo la Á rota) y la puerta de la PR
(scripts/check-public-text-encoding.py, que mira el HTML) la dejó en rojo; la carga entera quedó sin fusionar.
La puerta de datos no miraba el texto de los libros, así que no podía apartar solo ese libro. Usa la misma lista
de señales que la puerta pública: lo que aquella rechazaría aquí aparta el libro, no el lote."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from contrato_libros import incumplen  # noqa: E402
import mojibake  # noqa: E402


def puerta_publica():
    """Se carga en la prueba que la usa: al importarse lee el registro de páginas, que antes de construir no vale."""
    spec = importlib.util.spec_from_file_location('check_public_text_encoding', ROOT / 'scripts/check-public-text-encoding.py')
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def suspicious(book):
    return {token for _clave, text in mojibake.textos(book) for token, _at in mojibake.mojibake_hits(text)}


class ReadingTextEncodingTest(unittest.TestCase):
    def test_published_books_have_no_mojibake(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        bad = {b['id']: 'texto con señales de codificación rota: ' + ' '.join(sorted(map(ascii, found)))
               for b in data['libros'] if b.get('estado') == 'publicado' and (found := suspicious(b))}
        incumplen('texto sin mojibake', bad)

    def test_detector_sees_the_known_cases(self):
        self.assertTrue(suspicious({'titulo': 'Cuentos Â· de otoño'}))
        self.assertTrue(suspicious({'titulo': 'MarÃ­a y la sombra'}))
        self.assertTrue(suspicious({'titulo': 'Niâ€™s'}))
        self.assertTrue(suspicious({'autores': ['Ana �']}))
        self.assertFalse(suspicious({'titulo': 'El origen de los Ásanas', 'autores': ['Isabel Hernández']}))

    def test_a_broken_piece_inside_a_healthy_text_is_repaired(self):
        """26/12: con tildes buenas alrededor, el texto entero no se podía releer y se dejaba roto."""
        from reading_titles import fix_mojibake
        control = chr(0xC2) + chr(0x8F)
        self.assertEqual(fix_mojibake('descubrirás: —' + control + ' La noche'), 'descubrirás: — La noche')
        self.assertEqual(fix_mojibake('todos sus sueñosâ€¦ y más'), 'todos sus sueños… y más')
        self.assertEqual(fix_mojibake('El origen de los Âsanas, según él'), 'El origen de los Âsanas, según él')

    def test_un_traductor_roto_se_repara_en_origen(self):
        """28/12, isbn-9788411322966: el contrato apartaba el libro y el reparador no miraba a los traductores."""
        import reparar_en_origen
        libro = {'titulo': 'Un libro', 'autores': ['Ana Gil'], 'traductores': ['David Le' + chr(0xC3) + chr(0xB3) + 'n']}
        self.assertTrue(suspicious(libro))
        self.assertEqual(reparar_en_origen.detecta_mojibake(libro), 'mojibake en traductores')
        reparar_en_origen.repara_mojibake(libro, None)
        self.assertEqual(libro['traductores'], ['David León'])
        self.assertIsNone(reparar_en_origen.detecta_mojibake(libro))

    def test_se_repara_todo_lo_que_el_contrato_mira(self):
        """28/12: el reparador miraba unos campos y el contrato todos; un campo nuevo roto apartaba su libro."""
        import reparar_en_origen
        roto = 'Edici' + chr(0xC3) + chr(0xB3) + 'n'
        libro = {'titulo': 'Un libro', 'autores': ['Ana Gil'], 'edicion': roto, 'saga': {'nombre': roto},
                 'premios': [{'nombre': roto}], 'narradores': ['Eva', 'Le' + chr(0xFFFD) + 'n']}
        self.assertTrue(suspicious(libro))
        self.assertTrue(reparar_en_origen.detecta_mojibake(libro))
        reparar_en_origen.repara_mojibake(libro, None)
        self.assertEqual((libro['edicion'], libro['saga'], libro['premios']), ('Edición', {'nombre': 'Edición'}, [{'nombre': 'Edición'}]))
        self.assertEqual(libro['narradores'], ['Eva'], 'una letra perdida no se inventa: esa persona no se muestra')
        self.assertFalse(suspicious(libro))
        self.assertIsNone(reparar_en_origen.detecta_mojibake(libro))

    def test_sanskrit_and_uppercase_letters_are_not_mojibake(self):
        # Transliteración del sánscrito y mayúsculas portuguesas: letras reales, no codificación rota.
        for texto in ('El origen de los Âsanas', 'Mândûkyakârikâ', 'SÃO PAULO', 'Âtman'):
            self.assertFalse(suspicious({'titulo': texto}), texto)

    def test_public_gate_uses_the_shared_detector(self):
        """Codex P2 (#2575): «MarÃ­a» o «niÃ±o» en una página pública tumban la puerta, no solo «â€»."""
        import tempfile
        from unittest import mock
        encoding = puerta_publica()
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'index.html'
            page.write_text('<!doctype html><meta charset="utf-8"><p>MarÃ­a y el niÃ±o</p>', encoding='utf-8')
            with mock.patch.object(encoding, 'ROOT', Path(tmp)), \
                    mock.patch.object(encoding, 'public_files', return_value=[page]), \
                    mock.patch('builtins.print'):
                self.assertEqual(encoding.main(), 1)
            page.write_text('<!doctype html><meta charset="utf-8"><p>María y el niño</p>', encoding='utf-8')
            with mock.patch.object(encoding, 'ROOT', Path(tmp)), \
                    mock.patch.object(encoding, 'public_files', return_value=[page]), \
                    mock.patch('builtins.print'):
                self.assertEqual(encoding.main(), 0)


if __name__ == '__main__':
    unittest.main()
