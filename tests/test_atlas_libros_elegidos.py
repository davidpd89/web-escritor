"""Libros elegidos a mano en las fichas del Atlas: todos en la web y todas las fichas con enlace de compra."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = json.loads((ROOT / "data/atlas/editorial.json").read_text(encoding="utf-8"))["pages"]


class LibrosElegidos(unittest.TestCase):
    def test_cada_ficha_del_atlas_lleva_algun_libro_con_enlace(self):
        for slug, page in PAGES.items():
            with self.subTest(slug=slug):
                html = (ROOT / "atlas-literario" / slug / "index.html").read_text(encoding="utf-8")
                self.assertRegex(html, r'class="atlas-book"')
                self.assertIn(page.get("books_title", ""), html)
                self.assertRegex(html, r"amazon\.es/[^\"]*tag=davidporto-21")

    def test_una_ciudad_sin_novelas_ensena_los_elegidos_con_su_pestana(self):
        html = (ROOT / "atlas-literario/oxford/index.html").read_text(encoding="utf-8")
        self.assertIn(PAGES["oxford"]["books_title"], html)
        self.assertIsNotNone(re.search(r'href="#atlas-libros"', html))

    def test_la_cabecera_no_cuenta_ceros_ni_deja_el_hueco_sin_portadas(self):
        """Oxford decía «0 libros» junto a un recuadro gris sin una sola portada."""
        for path in sorted((ROOT / "atlas-literario").glob("*/index.html")):
            with self.subTest(slug=path.parent.name):
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"\b0 (?:libros|autores|lugares)\b")
        self.assertIn("atlas-abanico__img", (ROOT / "atlas-literario/oxford/index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
