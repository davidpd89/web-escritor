"""Autores de un lugar o destino del Atlas, con enlace solo por catalogue_slug."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_atlas_pages", ROOT / "scripts" / "build-atlas-pages.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)
DATA = ROOT / "data" / "atlas" / "catalogue.json"
ATLAS = json.loads(DATA.read_text(encoding="utf-8"))
LOADED = MOD.load_atlas(DATA)


class PlaceAuthorsTest(unittest.TestCase):
    def test_links_only_with_explicit_slug(self):
        for author in ATLAS["authors"]:
            slug = author.get("catalogue_slug")
            if slug:
                self.assertRegex(slug, r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

    def test_dublin_lists_joyce_once_with_link(self):
        places = [p["id"] for p in ATLAS["places"] if p.get("destination_id") == "dublin"]
        authors = MOD.authors_at(LOADED, places)
        names = [a["name"] for a in authors]
        self.assertEqual(len(names), len(set(names)))
        joyce = [a for a in authors if a["name"] == "James Joyce"]
        self.assertEqual(joyce[0]["href"], "/recomendaciones/autores/james-joyce/")

    def test_section_empty_and_unlinked(self):
        self.assertEqual(MOD.authors_section([]), "")
        html = MOD.authors_section([{"name": "A & B", "href": None}])
        self.assertIn("<strong>A &amp; B</strong>", html)
        self.assertNotIn("<a ", html)


if __name__ == "__main__":
    unittest.main()
