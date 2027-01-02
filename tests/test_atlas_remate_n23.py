"""Atlas por ciudades, remate n23 (27/12/2026), sin red ni catálogo entero.

- Autor sin foto: sus iniciales, como la ficha de autor de la web (antes, un círculo gris vacío).
- La portada de cada libro sale del catálogo de ahora: la carga versiona la imagen (isbn-…-v87d14a95.webp) y la ruta
  guardada en ciudades.json dejaba un hueco blanco (Camp Nou, Park Güell).
- Reglas nuevas de ambientación: título con la ciudad (solo si la sinopsis la nombra la primera) y nombres ambiguos
  (Valencia, Granada…) solo con contexto y sin el otro país."""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import atlas_ciudades as A  # noqa: E402

_spec = importlib.util.spec_from_file_location("build_atlas_pages_n23", ROOT / "scripts" / "build-atlas-pages.py")
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)


class InicialesTest(unittest.TestCase):
    def test_iniciales_como_la_ficha_de_autor(self) -> None:
        self.assertEqual(B.initials("Gustavo Adolfo Bécquer"), "GA")
        self.assertEqual(B.initials("Blue Jeans"), "BJ")

    def test_autor_sin_foto_no_deja_circulo_vacio(self) -> None:
        city = {"nombre": "Sevilla", "slug": "sevilla", "autores": [
            {"nombre": "Luis Cernuda", "slug": "luis-cernuda", "relaciones": ["nació allí"], "libros": 3}]}
        html = B.authors_block(city)
        self.assertIn('atlas-face--iniciales" aria-hidden="true">LC</span>', html)
        self.assertNotIn("atlas-face--empty", html)


class PortadaDelCatalogoTest(unittest.TestCase):
    def test_portada_versionada_y_libro_retirado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            (root / "atlas").mkdir(parents=True)
            (root / "reading-catalogue" / "libros").mkdir(parents=True)
            book = {"slug": "camp-nou", "titulo": "Camp Nou", "estado": "publicado", "portada_sustituida": True,
                    "portada_local": "/assets/reading-covers/isbn-1-v87d14a95.webp", "portada_ancho": 318, "portada_alto": 500,
                    "autores": ["Miguel de Cervantes"]}
            gone = {"slug": "retirado", "titulo": "Retirado", "estado": "retirado"}
            (root / "reading-catalogue" / "libros" / "00.json").write_text(json.dumps([book, gone]), encoding="utf-8")
            stale = {"slug": "camp-nou", "titulo": "Camp Nou", "portada": "/assets/reading-covers/isbn-1.webp",
                     "autores": ["Miguel de Miguel de Cervantes"]}
            city = {"slug": "barcelona", "libros": [stale, {"slug": "retirado"}],
                    "lugares": [{"nombre": "Camp Nou", "libros": [stale]}]}
            (root / "atlas" / "ciudades.json").write_text(json.dumps({"ciudades": [city]}), encoding="utf-8")
            [loaded] = B.load_cities(root / "atlas" / "catalogue.json")
        self.assertEqual([b["slug"] for b in loaded["libros"]], ["camp-nou"])
        self.assertEqual(loaded["libros"][0]["portada"], book["portada_local"])
        self.assertEqual(loaded["lugares"][0]["libros"][0]["portada"], book["portada_local"])
        self.assertEqual(loaded["libros"][0]["autores"], ["Miguel de Cervantes"], "la firma también es la de ahora")

    def test_autor_sin_libros_en_la_web_no_se_enlaza(self) -> None:
        """27/12 (#3331): un libro dejó de tener página y Londres seguía enlazando a Chesterton sin ficha."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            (root / "atlas").mkdir(parents=True)
            (root / "reading-catalogue" / "libros").mkdir(parents=True)
            vivo = {"slug": "orlando", "titulo": "Orlando", "estado": "publicado", "autores": ["Virginia Woolf"]}
            sin_pagina = {"slug": "ortodoxia", "titulo": "Ortodoxia", "estado": "publicado",
                          "autorizacion_o_base_uso": "Portada tipográfica propia", "autores": ["Gilbert Keith Chesterton"]}
            (root / "reading-catalogue" / "libros" / "00.json").write_text(json.dumps([vivo, sin_pagina]), encoding="utf-8")
            woolf = {"nombre": "Virginia Woolf", "slug": "virginia-woolf", "relaciones": ["nació allí"], "libros": 28}
            gkc = {"nombre": "Gilbert Keith Chesterton", "slug": "gilbert-keith-chesterton", "relaciones": ["nació allí"], "libros": 2}
            city = {"slug": "londres", "libros": [], "autores": [woolf, gkc],
                    "lugares": [{"nombre": "Fleet Street", "libros": [], "autores": [gkc]}]}
            (root / "atlas" / "ciudades.json").write_text(json.dumps({"ciudades": [city]}), encoding="utf-8")
            B.published_books.cache_clear()
            [loaded] = B.load_cities(root / "atlas" / "catalogue.json")
        self.assertEqual([(a["slug"], a["libros"]) for a in loaded["autores"]], [("virginia-woolf", 28)])
        self.assertEqual(loaded["lugares"][0]["autores"], [])
        self.assertNotIn("gilbert-keith-chesterton", B.authors_block({**loaded, "nombre": "Londres"}))


def libro(ident: str, titulo: str, sinopsis: str, cats=("Literatura y ficción > Ficción contemporánea",)) -> dict:
    return {"id": ident, "titulo": titulo, "sinopsis_tipo": "extracto_editorial", "sinopsis_completa": sinopsis,
            "categorias_amazon": list(cats), "autores": ["Autora Inventada"]}


class ReglasNuevasTest(unittest.TestCase):
    NAMES = {"Tokio": "Q1490", "San Francisco": "Q62", "Sevilla": "Q8717"}
    ALLOWED = {"Q1490", "Q62", "Q8717", "Q8818"}

    def titulos(self, *books):
        return {(h["libro"], h["regla"]) for h in A.scan_titles(list(books), self.NAMES, self.ALLOWED)}

    def test_titulo_en_con_la_ciudad_en_la_sinopsis(self) -> None:
        ok = libro("a", "Una joven en Tokio", "Tokio, 1990. Una joven llega a la ciudad.")
        self.assertEqual(self.titulos(ok), {("a", "titulo_en")})

    def test_titulo_que_pasa_en_otra_ciudad(self) -> None:
        # «Valencia», de Michelle Tea: la historia pasa en San Francisco.
        otra = libro("b", "Valencia", "San Francisco, años noventa. Michelle llega a Valencia Street.")
        self.assertEqual(self.titulos(otra), set())

    def test_titulo_sin_ficcion_ni_sinopsis_que_la_nombre(self) -> None:
        ensayo = libro("c", "Una cena en Tokio", "Tokio en un menú.", cats=("Literatura y ficción > Ensayos y correspondencia",))
        muda = libro("d", "Vacaciones en Tokio", "Un sorteo de un viaje.")
        self.assertEqual(self.titulos(ensayo, muda), set())

    def test_ambigua_con_contexto_y_sin_el_otro_pais(self) -> None:
        es = libro("e", "X", "Una historia en la Valencia de 1920, entre naranjos.")
        ve = libro("f", "Y", "Una historia en la Valencia de 1920, capital de Carabobo, en Venezuela.")
        hits = A.scan([es, ve], {})
        self.assertEqual([(h["libro"], h["ciudad"], h.get("ambigua")) for h in hits], [("e", "Q8818", True)])

    def test_reglas_aprobadas_solo_con_95_por_ciento(self) -> None:
        for rule, p in A.PRECISION.items():
            self.assertEqual(rule in A.APPROVED, p["aciertos"] * 100 >= 95 * p["leidos"], rule)
        self.assertNotIn("titulo_de", A.APPROVED)
        self.assertIn("titulo_en", A.APPROVED)


if __name__ == "__main__":
    unittest.main()
