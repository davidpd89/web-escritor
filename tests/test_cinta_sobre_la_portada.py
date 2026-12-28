"""28/12/2026: en los audiolibros (portada cuadrada) la cinta «Novedad» y «Más vendido» quedaban flotando 40 px fuera de la imagen,
porque se pegaban a la caja 2:3 y no a la portada pintada. Con cualquier proporción, cinta e insignias van sobre la imagen.

Pinta una tarjeta con las hojas de estilo reales en Chromium; si Playwright o su navegador no están, se salta."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOJAS = ("v1-tokens.css", "v1-base.css", "v1-recommendations.css", "reading-catalogue.css")

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - depende del entorno
    sync_playwright = None

TARJETA = """<!doctype html><html class="v1"><style>%s</style><body><main class="reading-catalogue"><div class="catalogue-grid" style="width:%dpx">
<article class="catalogue-card" data-card="libro"><a class="catalogue-card__cover" href="#"><span class="catalogue-cover-box">
<img alt="" %s src="data:image/svg+xml,%%3Csvg xmlns='http://www.w3.org/2000/svg' width='%d' height='%d'/%%3E">
<span class="catalogue-badge catalogue-badge--bestseller">Más vendido</span><span class="catalogue-novelty" data-estado="novedad">Novedad</span>
</span></a></article></div></main></body></html>"""

# Bordes de la imagen pintada (object-fit: contain, centrada) frente a los de la cinta y la insignia.
FUERA = """() => { const im = document.querySelector('img'), r = im.getBoundingClientRect();
  const k = Math.min(r.width / im.naturalWidth, r.height / im.naturalHeight), h = im.naturalHeight * k, top = r.top + (r.height - h) / 2;
  const c = document.querySelector('.catalogue-novelty').getBoundingClientRect(), b = document.querySelector('.catalogue-badge').getBoundingClientRect();
  return [h, c.bottom - (top + h), top - b.top]; }"""


@unittest.skipIf(sync_playwright is None, "Playwright no está instalado")
class CintaSobreLaPortadaTest(unittest.TestCase):
    def test_cinta_e_insignia_dentro_de_la_imagen(self) -> None:
        css = "".join((ROOT / "assets" / hoja).read_text(encoding="utf-8") for hoja in HOJAS)
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception as error:  # pragma: no cover - sin navegador descargado
                self.skipTest(f"Chromium de Playwright no disponible: {error}")
            try:
                for ventana, ancho in ((390, 161), (1280, 267)):
                    page = browser.new_page(viewport={"width": ventana, "height": 900})
                    for w, h, marca in ((500, 500, "data-cover-wide"), (333, 500, "")):
                        with self.subTest(ventana=ventana, imagen=f"{w}x{h}"):
                            page.set_content(TARJETA % (css, ancho, marca, w, h))
                            alto, cinta, insignia = page.evaluate(FUERA)
                            self.assertGreater(alto, 50, "la portada no se ha pintado")
                            self.assertLessEqual(cinta, 3, "la cinta cae por debajo de la portada")
                            self.assertLessEqual(insignia, 1, "la insignia queda por encima de la portada")
                    page.close()
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
