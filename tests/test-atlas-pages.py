#!/usr/bin/env python3
"""El Atlas publicado se genera desde el dataset y respeta el contrato de publicación."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import sitemap_urls  # noqa: E402  (lector único: sigue el índice sitemap.xml -> hijos)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "atlas" / "editorial.json"
PERMITTED_LABELS = {"hecho", "tradicion", "atribucion", "ficcion"}


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)


class AtlasPagesTest(unittest.TestCase):
    def test_generated_output_is_current(self) -> None:
        result = run("scripts/build-atlas-pages.py", "--data", "data/atlas/catalogue.json", "--root", ".", "--check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_release_contract_passes(self) -> None:
        result = run("scripts/check_atlas_release_contract.py", "--root", ".", "--manifest", "data/atlas-routes-manifest.json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_every_fact_is_labelled_and_sourced(self) -> None:
        data = json.loads(DATA.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["pages"]), 6)
        for slug, entry in data["pages"].items():
            self.assertTrue(entry["sources"], slug)
            for fact in entry["facts"]:
                self.assertIn(fact["label"], PERMITTED_LABELS, slug)
            self.assertTrue(any(f["label"] == "hecho" for f in entry["facts"]), slug)

    def test_atlas_is_in_registry_navigation_and_public_namespace(self) -> None:
        registry = json.loads((ROOT / "data" / "content-registry.json").read_text(encoding="utf-8"))
        urls = {e["url"] for e in registry["entries"]}
        data = json.loads(DATA.read_text(encoding="utf-8"))
        self.assertIn("/atlas-literario/", urls)
        for slug in data["pages"]:
            self.assertIn(f"/atlas-literario/{slug}/", urls)
        nav = json.loads((ROOT / "data" / "navigation.json").read_text(encoding="utf-8"))
        self.assertIn("atlas-hub", nav["footer"]["Leer y recursos"])
        self.assertIn("atlas-hub", [i["targetId"] for i in nav["menu"]["recommendations-hub"]])
        self.assertIn("https://davidportodiaz.com/atlas-literario/", sitemap_urls.locs(ROOT))
        self.assertIn('"atlas-literario/"', (ROOT / "scripts" / "build-public-dist.py").read_text(encoding="utf-8"))

    def test_hub_lists_every_approved_place_and_hides_unverified_claims(self) -> None:
        # 26/12/2026 (David): el índice va por ciudades. Cada lugar aprobado sigue publicado: en el índice o en la
        # página de su destino o de su ruta.
        catalogue = json.loads((ROOT / "data" / "atlas" / "catalogue.json").read_text(encoding="utf-8"))
        hub = (ROOT / "atlas-literario" / "index.html").read_text(encoding="utf-8")
        pages = {p.parent.name: p.read_text(encoding="utf-8") for p in (ROOT / "atlas-literario").glob("*/index.html")}
        routes = {pid: r["slug"] for r in catalogue["routes"] for pid in r["place_ids"]}
        for place in catalogue["places"]:
            if place["status"] != "approved":
                continue
            name = place["name"].replace("'", "&#x27;")
            where = [hub, pages.get(place["slug"], ""), pages.get(place["destination_id"], ""), pages.get(routes.get(place["id"], ""), "")]
            # Con ficha propia (enlazada desde el índice) o nombrado en el índice, su destino o su ruta.
            own = place["slug"] in pages and f'href="/atlas-literario/{place["slug"]}/"' in hub
            self.assertTrue(own or any(name in html for html in where), place["id"])
        # Una asociación popular sin verificar nunca llega a una página pública.
        self.assertFalse(any("popular_claim" in html for html in [hub, *pages.values()]))
        for facet in ("pais", "tiene"):
            self.assertIn(f'data-facet-group="{facet}"', hub)

    def test_city_pages_carry_sources_and_tagged_amazon_links(self) -> None:
        cities = json.loads((ROOT / "data" / "atlas" / "ciudades.json").read_text(encoding="utf-8"))["ciudades"]
        self.assertTrue(cities)
        for city in cities:
            self.assertTrue(len(city["autores"]) >= 3 or len(city["libros"]) >= 5, city["slug"])
            for item in city["autores"] + city["libros"] + city["lugares"]:
                self.assertTrue(str(item.get("fuente") or "").startswith("https://"), (city["slug"], item))
        html = (ROOT / "atlas-literario" / "barcelona" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Sant Jordi", html)  # el texto de la ficha que ya existía se conserva
        self.assertIn("Libros ambientados en Barcelona", html)
        self.assertIn("tag=davidporto-21", html)
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', html)

    def test_every_page_in_manifest_is_in_the_catalogue_data(self) -> None:
        editorial = json.loads(DATA.read_text(encoding="utf-8"))
        cities = json.loads((ROOT / "data" / "atlas" / "ciudades.json").read_text(encoding="utf-8"))["ciudades"]
        manifest = json.loads((ROOT / "data" / "atlas-routes-manifest.json").read_text(encoding="utf-8"))
        urls = {r["url"] for r in manifest["routes"]}
        expected = {"/atlas-literario/"} | {f"/atlas-literario/{s}/" for s in editorial["pages"]}
        self.assertEqual(urls, expected | {f"/atlas-literario/{c['slug']}/" for c in cities})


if __name__ == "__main__":
    unittest.main()
