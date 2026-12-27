"""27/12/2026 (David): la captura completa de Madrid medía 13.088 px de ancho y la de Barcelona 6.368: el carrusel de libros
empujaba la página. Ninguna página del Atlas puede ser más ancha que la ventana, a 390 px (móvil) ni a 1366 px (escritorio).

Abre las páginas reales del repositorio con un servidor local y Chromium (Playwright). Si Playwright o su navegador no
están instalados, la prueba se salta: en local se ejecuta con `python -m pytest tests/test_atlas_desborde.py`."""
from __future__ import annotations

import functools
import http.server
import socketserver
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# El índice, la ciudad con más libros (el carrusel más largo) y una ficha que ya existía antes de las ciudades.
PAGES = ("/atlas-literario/", "/atlas-literario/madrid/", "/atlas-literario/barcelona/", "/atlas-literario/sevilla/")
WIDTHS = (390, 1366)

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - depende del entorno
    sync_playwright = None


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:  # noqa: D401 - sin ruido en la salida de pytest
        pass


@unittest.skipIf(sync_playwright is None, "Playwright no está instalado")
class AtlasSinDesbordeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        handler = functools.partial(_Quiet, directory=str(ROOT))
        cls.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_ninguna_pagina_es_mas_ancha_que_la_ventana(self) -> None:
        pages = [p for p in PAGES if (ROOT / p.strip("/") / "index.html").is_file()]
        self.assertTrue(pages)
        wide = []
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception as error:  # pragma: no cover - sin navegador descargado
                self.skipTest(f"Chromium de Playwright no disponible: {error}")
            try:
                for width in WIDTHS:
                    page = browser.new_page(viewport={"width": width, "height": 900})
                    # Sin red de fuera: las portadas y fuentes de otros dominios no cambian el ancho y harían lenta la prueba.
                    page.route("**/*", lambda route: route.abort() if not route.request.url.startswith(self.base) else route.continue_())
                    for path in pages:
                        page.goto(self.base + path, wait_until="load")
                        sizes = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
                        if sizes[0] > sizes[1] + 1:
                            wide.append(f"{path} a {width}px: scrollWidth {sizes[0]} > {sizes[1]}")
                    page.close()
            finally:
                browser.close()
        self.assertEqual(wide, [])


if __name__ == "__main__":
    unittest.main()
