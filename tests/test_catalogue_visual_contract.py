"""Contrato visual del catálogo (D5/D9, 10/12/2026): cabecera compacta, marco de portada común,
botón de Amazon plano y una paleta neutra.

Lee el CSS y la plantilla; no genera páginas, así corre también en un worktree ligero.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "assets/reading-catalogue.css").read_text(encoding="utf-8")
TMPL = (ROOT / "scripts/templates/reading-catalogue.html.tmpl").read_text(encoding="utf-8")
BUILD = (ROOT / "scripts/build-reading-catalogue.py").read_text(encoding="utf-8")


def reglas(selector):
    """Cuerpos de las reglas cuyo selector contiene `selector`; con «{» al final, solo las que acaban en él."""
    exacto = selector.endswith("{")
    clave = selector.rstrip("{ ")
    cuerpos = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", CSS):
        sel = m.group(1).strip()
        if (exacto and sel.endswith(clave)) or (not exacto and clave in sel):
            cuerpos.append(m.group(2))
    return cuerpos


class CatalogueVisualContract(unittest.TestCase):
    def test_cabecera_sin_antetitulo_ni_segundo_encabezado_visible(self):
        self.assertNotIn('class="eyebrow"', TMPL)
        self.assertNotIn("<h2>El catálogo</h2>", BUILD)
        self.assertIn('<h2 class="sr-only">El catálogo</h2>', BUILD)

    def test_portada_en_marco_comun_3_4(self):
        cuerpos = " ".join(reglas("html.v1 .catalogue-card__cover{"))
        self.assertIn("aspect-ratio:3/4", cuerpos.replace(" ", ""))
        self.assertIn("object-fit:scale-down", CSS.replace(" ", ""))

    def test_boton_amazon_plano(self):
        for cuerpo in reglas("a.catalogue-buy-link"):
            self.assertNotIn("gradient", cuerpo)
        self.assertTrue(any("#ffd814" in c.lower() for c in reglas("a.catalogue-buy-link")))

    def test_sin_paleta_por_genero(self):
        self.assertIsNone(re.search(r'\[data-genero="[a-z-]+"\]', CSS))

    def test_sin_franjas_azul_y_dorado(self):
        for selector in (".catalogue-card{", ".catalogue-filters{", ".catalogue-quiz{"):
            for cuerpo in reglas(selector):
                self.assertNotIn("--catalogue-gold", cuerpo, selector)
                self.assertNotIn("border-top:3px", cuerpo.replace(" ", ""), selector)


if __name__ == "__main__":
    unittest.main()
