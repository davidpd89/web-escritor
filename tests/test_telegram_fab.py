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


if __name__ == "__main__":
    unittest.main()
