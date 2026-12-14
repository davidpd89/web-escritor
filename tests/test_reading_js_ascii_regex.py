"""14/12: la ficha de prueba de QA sirve reading-catalogue.js dentro de una página sin charset (el navegador lo lee
como Latin-1). Un literal de regex con caracteres no ASCII ([̀-ͯ] en la búsqueda de géneros) se rompía
(«Range out of order in character class»), el script entero no arrancaba y «Humo del catálogo» fallaba. En el JS,
las clases de regex llevan escapes unicode (barra invertida + u + 4 cifras), nunca el carácter."""
import re
import unittest
from pathlib import Path

JS = Path(__file__).resolve().parents[1] / 'assets/reading-catalogue.js'
REGEX_CLASS = re.compile(r'/\[[^\]\n]*\]')


class JsRegexAsciiTest(unittest.TestCase):
    def test_no_regex_character_class_holds_a_non_ascii_character(self):
        bad = [f'{n}: {m.group(0)!r}' for n, line in enumerate(JS.read_text(encoding='utf-8').splitlines(), 1)
               for m in REGEX_CLASS.finditer(line) if not m.group(0).isascii()]
        self.assertEqual(bad, [])


if __name__ == '__main__':
    unittest.main()
