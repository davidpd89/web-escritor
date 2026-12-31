"""El botón de Telegram de v1-shell.js enlaza al canal diario de data/communities.json."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TelegramFabTest(unittest.TestCase):
    def test_fab_url_matches_daily_channel(self):
        shell = (ROOT / "assets" / "v1-shell.js").read_text(encoding="utf-8")
        url = re.search(r"TELEGRAM_FAB_URL = '([^']+)'", shell)
        self.assertIsNotNone(url, "falta TELEGRAM_FAB_URL en v1-shell.js")
        config = json.loads((ROOT / "data" / "communities.json").read_text(encoding="utf-8"))
        todos = next(g for g in config["groups"] if g["id"] == "todos")
        self.assertEqual(url.group(1), todos.get("invite") or config["platforms"]["telegram"]["invite"])

    def test_fab_has_styles(self):
        css = (ROOT / "assets" / "v1-recommendations.css").read_text(encoding="utf-8")
        self.assertIn(".dp-telegram-fab{", css)

    def test_circulo_sin_pastilla(self):
        """Opción B de la maqueta (23/12): círculo con el icono; la etiqueta nunca se despliega (tapaba la ficha)."""
        css = (ROOT / "assets" / "v1-recommendations.css").read_text(encoding="utf-8")
        base = re.search(r"html\.v1 \.dp-telegram-fab\{([^}]*)\}", css)
        self.assertIsNotNone(base)
        decl = base.group(1)
        ancho = re.search(r"(?<![-\w])width:([^;]+);", decl)
        alto = re.search(r"(?<![-\w])height:([^;]+);", decl)
        self.assertTrue(ancho and alto and ancho.group(1) == alto.group(1), "el botón debe ser tan ancho como alto")
        self.assertIn("border-radius:50%", decl)
        self.assertIn("background:var(--color-accent)", decl, "el azul único de la web, sin azules sueltos")
        self.assertNotRegex(css, r"\.dp-telegram-fab__label\{display:(inline|block|flex)", "la etiqueta no se muestra")

    def test_no_tapa_los_filtros_en_movil(self):
        css = (ROOT / "assets" / "v1-recommendations.css").read_text(encoding="utf-8")
        self.assertIn("html.v1[data-filtros-abiertos] .dp-telegram-fab{display:none}", css)
        self.assertIn("html.v1 .dp-telegram-fab[data-con-barra]{bottom:", css)
        self.assertIn("html.v1[data-volver-arriba] .dp-telegram-fab[data-con-barra]{visibility:hidden}", css)
        # Cada marca del CSS la pone un guion: sin él, el botón taparía los filtros.
        for guion, marca in (("v1-shell.js", "data-con-barra"), ("v1-shell.js", "data-con-comunidad"),
                             ("../script.js", "data-volver-arriba"), ("assistant-widget.js", "data-asistente")):
            self.assertIn(marca, css)
            self.assertIn(marca, (ROOT / "assets" / guion).read_text(encoding="utf-8"), guion)

    def test_sin_estilo_no_hay_boton(self):
        """En el 404 bajo /recomendaciones/ faltaba la hoja y los iconos ocupaban todo el ancho."""
        shell = (ROOT / "assets" / "v1-shell.js").read_text(encoding="utf-8")
        self.assertEqual(shell.count("if (!conEstiloFab() ||"), 2)


if __name__ == "__main__":
    unittest.main()
