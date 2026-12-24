"""t19 (24/12/2026): en movil y tableta la etiqueta compacta de la tarjeta
(«Desarrollo personal y autoayuda», 194 px en una caja de 159-170 px) se
cortaba en seco («…y autoayu»). La regla debe recortar con puntos
suspensivos, lo que exige caja de bloque (text-overflow no actua en flex)."""
import re
import unittest
from pathlib import Path

CSS = Path(__file__).resolve().parents[1] / "assets" / "reading-catalogue.css"
SELECTOR = 'html.v1 .catalogue-card[data-card="libro"] .catalogue-tags--compact :is(a,span){'


class EtiquetaCompactaConElipsis(unittest.TestCase):
    def setUp(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertEqual(css.count(SELECTOR), 1, "falta la regla de etiquetas compactas de la tarjeta de libro")
        inicio = css.index(SELECTOR) + len(SELECTOR)
        self.regla = css[inicio:css.index("}", inicio)]

    def decl(self, prop):
        m = re.search(r"(?:^|;)\s*" + re.escape(prop) + r"\s*:\s*([^;]+)", self.regla)
        return m.group(1).strip() if m else None

    def test_recorta_con_puntos_suspensivos(self):
        self.assertEqual(self.decl("white-space"), "nowrap")
        self.assertEqual(self.decl("overflow"), "hidden")
        self.assertEqual(self.decl("text-overflow"), "ellipsis")

    def test_caja_de_bloque_para_que_actue_la_elipsis(self):
        self.assertEqual(self.decl("display"), "block")

    def test_cabe_en_la_fila_de_24px(self):
        # borde 1px arriba y abajo + 22px de linea = 24px, la altura de la fila
        self.assertEqual(self.decl("line-height"), "22px")
        self.assertEqual(self.decl("padding-block"), "0")


if __name__ == "__main__":
    unittest.main()
