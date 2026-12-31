#!/usr/bin/env python3
"""El Atlas publicado se genera desde el dataset y respeta el contrato de publicación."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import sitemap_urls  # noqa: E402  (lector único: sigue el índice sitemap.xml -> hijos)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "atlas" / "editorial.json"
_spec = importlib.util.spec_from_file_location("build_atlas_pages", ROOT / "scripts" / "build-atlas-pages.py")
MODULE = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(MODULE)
PERMITTED_LABELS = {"hecho", "tradicion", "atribucion", "ficcion"}


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)


class AtlasPagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # El despliegue lo reconstruye con el catálogo del día (materializar_generados.CREAN_RUTAS): se prueba lo que se
        # publica. Comparar con lo guardado en git dejaba main en rojo tras cada carga que retiraba un libro (27/12).
        result = run("scripts/build-atlas-pages.py", "--data", "data/atlas/catalogue.json", "--root", ".")
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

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
            for item in city["autores"] + city["libros"]:
                self.assertTrue(str(item.get("fuente") or "").startswith("https://"), (city["slug"], item))
            # 27/12 (David): un lugar es una entrada con sus libros dentro; cada relación conserva su fuente.
            names = [p["nombre"] for p in city["lugares"]]
            self.assertEqual(len(names), len(set(names)), city["slug"])
            for place in city["lugares"]:
                self.assertTrue(place["fuentes"] and all(u.startswith("https://") for u in place["fuentes"]), (city["slug"], place["nombre"]))
            # Mínimo útil para tener página: 5 autores y 5 libros, o 5 autores y 4 lugares (salvo las fichas de antes).
            if city["publicada"] and not city["pagina_existente"]:
                self.assertTrue(len(city["autores"]) >= 5 and (len(city["libros"]) >= 5 or len(city["lugares"]) >= 4), city["slug"])
            if not city["publicada"]:
                self.assertFalse((ROOT / "atlas-literario" / city["slug"] / "index.html").exists(), city["slug"])
        html = (ROOT / "atlas-literario" / "barcelona" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Sant Jordi", html)  # el texto de la ficha que ya existía se conserva
        self.assertIn("Libros ambientados en Barcelona", html)
        self.assertIn("<h1>Barcelona en los libros: novelas, autores y lugares</h1>", html)
        self.assertIn("Sagrada Familia", html)
        self.assertNotIn(">Fuente</a>", html)  # un solo «De dónde salen estos datos» por sección
        self.assertIn("tag=davidporto-21", html)
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', html)

    def test_entries_show_prices_questions_city_link_and_tagged_books(self) -> None:
        # 27/12/2026: las fichas ampliadas enseñan listas y preguntas, su propia fecha, su ciudad y sus libros.
        pages = json.loads(DATA.read_text(encoding="utf-8"))["pages"]
        amplias = {slug: page for slug, page in pages.items() if page.get("verified")}
        self.assertTrue(amplias)
        for slug, page in amplias.items():
            html = (ROOT / "atlas-literario" / slug / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'datetime="{page["verified"]}"', html, slug)
            self.assertLessEqual(len(page["seo_title"]), 75, slug)
            self.assertIn(page["books_title"], html, slug)
            self.assertIn("tag=davidporto-21", html, slug)
            for section in page["sections"]:
                self.assertTrue(section.get("p") or section.get("li") or section.get("qa"), (slug, section["h"]))
                self.assertEqual({"h", "p", "li", "after", "qa"} | set(section), {"h", "p", "li", "after", "qa"}, slug)
        self.assertIn('href="/atlas-literario/praga/"',
                      (ROOT / "atlas-literario" / "biblioteca-strahov-praga" / "index.html").read_text(encoding="utf-8"))

    def test_guided_visits_are_tagged_declared_and_without_price(self) -> None:
        data = json.loads((ROOT / "data" / "atlas" / "visitas.json").read_text(encoding="utf-8"))
        self.assertEqual({k for keys in data["paginas"].values() for k in keys}, set(data["visitas"]))
        for slug, keys in data["paginas"].items():
            html = (ROOT / "atlas-literario" / slug / "index.html").read_text(encoding="utf-8")
            links = re.findall(r'<a class="atlas-visita__ver" href="([^"]+)" ([^>]+)>', html)
            self.assertEqual(len(links), len(keys), slug)
            for href, attrs in links:
                self.assertIn(f"?pid=P00340840&amp;mcid=42383&amp;medium=link&amp;campaign=atlas-{slug}", href)
                self.assertIn('rel="sponsored nofollow noopener noreferrer"', attrs)
            self.assertNotIn("comisión", html, slug)  # va en el aviso legal (David, 27/12)
        for visit in data["visitas"].values():
            self.assertNotRegex(visit["titulo"] + visit["texto"], "€|EUR|precio")
        self.assertNotIn("viator.com", (ROOT / "atlas-literario" / "sevilla" / "index.html").read_text(encoding="utf-8"))

    def test_start_book_is_the_best_seller_of_the_city_and_not_a_loose_volume(self) -> None:
        def book(slug, title):
            return {"slug": slug, "titulo": title, "autores": ["A"], "portada": "/p.webp", "amazon": "https://a"}

        def rank(n):
            return {"mas_vendidos_amazon": {"puestos": [{"categoria": "Libros", "puesto": n}]}}
        viaje = book("viaje", "Un viaje por Europa")
        city = {"libros": [book("grafica", "Max (novela gráfica)"), viaje, book("sexto", "La torre (Saga 6)"),
                           book("poco", "Poco vendido"), book("mucho", "Muy vendido")]}
        atlas = type("A", (), {"cities": [city, {"libros": [viaje]}, {"libros": [viaje]}],
                               "published": {"grafica": rank(1), "viaje": rank(2), "sexto": rank(3), "poco": rank(900), "mucho": rank(50)}})
        self.assertEqual(MODULE.start_book(atlas, city)["slug"], "mucho")
        self.assertEqual(MODULE.start_book(atlas, {"libros": [viaje]})["slug"], "viaje")
        self.assertIsNone(MODULE.start_book(atlas, {"libros": []}))

    def test_no_wikidata_codes_are_shown_as_names(self) -> None:
        # 27/12/2026: Londres enseñaba «Rodaje de Q122741016»; Wikidata guarda «Hamnet» solo como nombre común («mul»).
        for page in sorted((ROOT / "atlas-literario").glob("*/index.html")):
            text = re.sub(r"<script.*?</script>", "", page.read_text(encoding="utf-8"), flags=re.S)
            self.assertEqual(re.findall(r">[^<]*\bQ\d{3,}\b[^<]*<", text), [], page.parent.name)

    def test_every_page_in_manifest_is_in_the_catalogue_data(self) -> None:
        editorial = json.loads(DATA.read_text(encoding="utf-8"))
        cities = json.loads((ROOT / "data" / "atlas" / "ciudades.json").read_text(encoding="utf-8"))["ciudades"]
        manifest = json.loads((ROOT / "data" / "atlas-routes-manifest.json").read_text(encoding="utf-8"))
        urls = {r["url"] for r in manifest["routes"]}
        expected = {"/atlas-literario/"} | {f"/atlas-literario/{s}/" for s in editorial["pages"]}
        self.assertEqual(urls, expected | {f"/atlas-literario/{c['slug']}/" for c in cities if c["publicada"]})


if __name__ == "__main__":
    unittest.main()
