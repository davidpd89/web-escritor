"""Atlas: libros para leer antes de ir (catalogue_books) y «Web oficial» solo cuando la URL es del lugar."""
import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_atlas_pages", ROOT / "scripts" / "build-atlas-pages.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)
sys.path.insert(0, str(ROOT / "scripts"))
import reading_catalogue_store as catalogue_store  # noqa: E402

DATA = ROOT / "data" / "atlas" / "catalogue.json"
ATLAS = json.loads(DATA.read_text(encoding="utf-8"))
LOADED = MOD.load_atlas(DATA)


def dest_places(dest_id):
    return [p["id"] for p in ATLAS["places"] if p.get("destination_id") == dest_id]


class CatalogueBookSlugsTest(unittest.TestCase):
    def test_declared_slugs_are_published_books(self):
        real = catalogue_store.load(ROOT / "data" / "reading-catalogue.json")
        published = {b.get("slug") for b in real["libros"] if b.get("estado") == "publicado"}
        declared = [(w["id"], b["slug"]) for w in ATLAS["works"] for b in w.get("catalogue_books", [])]
        self.assertTrue(declared)
        for work_id, slug in declared:
            self.assertIn(slug, published, f"{work_id}: {slug} no está publicado en el catálogo")

    def test_release_contract_accepts_published_books_without_materialized_html(self):
        spec = importlib.util.spec_from_file_location("atlas_release", ROOT / "scripts" / "check_atlas_release_contract.py")
        contract = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(contract)
        slugs = contract.published_book_slugs(ROOT)
        for w in ATLAS["works"]:
            for book in w.get("catalogue_books", []):
                self.assertIn(book["slug"], slugs)
        self.assertEqual(contract.published_book_slugs(ROOT / "no-existe"), set())

    def test_dublin_lists_ulises_with_its_edition(self):
        works = MOD.works_at(LOADED, dest_places("dublin"))
        ulises = [w for w in works if w["title"] == "Ulises"]
        self.assertEqual(len(ulises), 1)
        self.assertEqual(ulises[0]["authors"], ["James Joyce"])
        self.assertEqual([h for h, _ in ulises[0]["editions"]],
                         ["/recomendaciones/libros/ulises-rustica-narrativa-9791388236754/"])

    def test_section_variants(self):
        self.assertEqual(MOD.works_section([]), "")
        one = MOD.works_section([{"title": "A & B", "authors": ["X"], "editions": [("/recomendaciones/libros/a/", "x")]}])
        self.assertIn('<a href="/recomendaciones/libros/a/">A &amp; B</a>', one)
        many = MOD.works_section([{"title": "Q", "authors": [], "editions": [("/l/1/", "Íntegra"), ("/l/2/", "R & D")]}])
        self.assertIn("<strong>Q</strong>", many)
        self.assertIn(">R &amp; D<", many)
        none = MOD.works_section([{"title": "Z", "authors": [], "editions": []}])
        self.assertNotIn("<a ", none)

    def test_work_without_slugs_still_listed_unlinked(self):
        data = copy.deepcopy(ATLAS)
        for w in data["works"]:
            w.pop("catalogue_books", None)
        atlas = MOD.Atlas(data, LOADED.ed)
        works = MOD.works_at(atlas, dest_places("dublin"))
        self.assertTrue(works)
        self.assertTrue(all(w["editions"] == [] for w in works))


class SharedOfficialUrlTest(unittest.TestCase):
    def test_shared_url_is_not_called_official(self):
        shared = [p for p in LOADED.places.values() if p.get("official_url") in LOADED.shared_urls]
        self.assertTrue(shared)
        for place in shared:
            self.assertEqual(LOADED.official_label(place), "Más información")
            self.assertIn("Más información", MOD.official_link(LOADED, place))

    def test_unique_url_keeps_official_label(self):
        counts = {}
        for p in LOADED.places.values():
            if p.get("official_url"):
                counts[p["official_url"]] = counts.get(p["official_url"], 0) + 1
        unique = [p for p in LOADED.places.values() if p.get("official_url") and counts[p["official_url"]] == 1]
        self.assertTrue(unique)
        self.assertEqual(LOADED.official_label(unique[0]), "Web oficial")

    def test_no_place_link_without_url(self):
        self.assertEqual(MOD.official_link(LOADED, {"name": "X"}), "")

    def test_generated_dublin_route_has_no_generic_official(self):
        html = (ROOT / "atlas-literario" / "ruta-bloomsday-dublin" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("Web oficial<span class=\"sr-only\"> de Davy Byrne", html)
        self.assertIn("Libros para leer antes de ir", html)


if __name__ == "__main__":
    unittest.main()
