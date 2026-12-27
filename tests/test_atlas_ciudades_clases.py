"""Atlas por ciudades (correcciones de David, 27/12/2026), sin red: Wikidata se simula con una tabla de subclases.

- Población por clase, no por lista: Sevilla (municipio de España, Q2074737) no cuelga de «asentamiento humano» pero sí
  de «municipio» (Q15284); Barcelona (Q515) es asentamiento; un país no es población.
- Barrios a su ciudad (Hampstead > Camden > Londres) y una sola Tokio.
- Un lugar con su nombre de uso común, títulos limpios y mínimo útil para tener página."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import atlas_ciudades as A  # noqa: E402
from reading_titles import display_title  # noqa: E402

# Instancia directa (P31) de cada entidad y cadena de subclases (P279*) de cada tipo, como en Wikidata.
P31 = {"Q8717": ["Q2074737"], "Q1492": ["Q515"], "Q29": ["Q6256"], "Q5705": ["Q10864048"]}
SUPER = {"Q2074737": {"Q2074737", "Q15284", "Q56061"}, "Q515": {"Q515", "Q486972"}, "Q6256": {"Q6256", "Q56061"},
         "Q10864048": {"Q10864048", "Q56061"}}


def fake_sparql(query: str, tries: int = 6) -> list[dict]:
    entities = re.search(r"VALUES \?c \{ ([^}]*) \}", query).group(1).replace("wd:", "").split()
    targets = re.search(r"VALUES \?t \{ ([^}]*) \}", query).group(1).replace("wd:", "").split()
    rows = []
    for q in entities:
        classes = set().union(*(SUPER.get(t, {t}) for t in P31.get(q, [])))
        if classes & set(targets):
            rows.append({"c": {"value": f"http://www.wikidata.org/entity/{q}"}})
    return rows


class PoblacionPorClaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.places = {q: {"label": q, "inst": P31[q], "parent": []} for q in ("Q8717", "Q1492", "Q29", "Q5705")}
        with mock.patch.object(A, "sparql", fake_sparql), mock.patch.object(A.time, "sleep"):
            A.mark_settlements(self.places)

    def test_sevilla_municipio_de_espana_es_poblacion(self) -> None:
        self.assertFalse(self.places["Q8717"]["asentamiento"])
        self.assertTrue(self.places["Q8717"]["municipio"])
        self.assertTrue(A.settlement(self.places["Q8717"]))

    def test_barcelona_ciudad_es_poblacion(self) -> None:
        self.assertTrue(A.settlement(self.places["Q1492"]))

    def test_un_pais_y_una_region_no_son_poblacion(self) -> None:
        self.assertFalse(A.settlement(self.places["Q29"]))
        self.assertFalse(A.settlement(self.places["Q5705"]))

    def test_municipio_que_ademas_es_region_no_cuenta(self) -> None:
        self.assertFalse(A.settlement({"asentamiento": False, "municipio": True, "region": True}))


class BarriosTest(unittest.TestCase):
    PLACES = {
        "Q84": {"label": "Londres", "inst": ["Q515"], "parent": ["Q23306"], "asentamiento": True},
        "Q202088": {"label": "Camden", "inst": ["Q211690"], "parent": ["Q23306"], "asentamiento": False},
        "Q25610": {"label": "Hampstead", "inst": ["Q2755753"], "parent": ["Q202088"], "asentamiento": True},
        "Q1490": {"label": "Tokio", "inst": ["Q1200957"], "parent": ["Q17"], "asentamiento": True},
        "Q99": {"label": "Tokio", "inst": ["Q515"], "parent": ["Q1490"], "asentamiento": True},
    }

    def test_hampstead_sube_a_londres(self) -> None:
        self.assertEqual(A.city_of("Q25610", self.PLACES), "Q84")

    def test_misma_ciudad_con_dos_entidades_y_el_mismo_nombre_es_una(self) -> None:
        self.assertEqual(A.city_of("Q99", self.PLACES), "Q1490")

    def test_una_ciudad_sigue_siendo_ella_misma(self) -> None:
        self.assertEqual(A.city_of("Q84", self.PLACES), "Q84")


class NombresYTitulosTest(unittest.TestCase):
    def test_nombre_de_uso_comun(self) -> None:
        aliases = ["Templo de la Sagrada Familia", "Basílica de la Sagrada Familia", "Sagrada Familia de Barcelona"]
        self.assertEqual(A.common_name("Templo Expiatorio de la Sagrada Familia", aliases), "Sagrada Familia")
        # Solo se quitan tipo de edificio y artículos: «Museo Nacional de Arte…» no se queda en «Arte de Cataluña».
        self.assertEqual(A.common_name("Museo Nacional de Arte de Cataluña",
                                       ["Museo de Arte de Cataluña", "MNAC Museo Nacional de Arte de Cataluña"]),
                         "Museo Nacional de Arte de Cataluña")

    def test_titulo_sin_edicion_ni_tomo(self) -> None:
        self.assertEqual(A.clean_title("La Sombra del Viento (edición con cantos tintados): 1 (Autores Españoles e Iberoamericanos)",
                                       display_title), "La Sombra del Viento")
        self.assertEqual(A.clean_title("Nada: Prólogo de Elvira Lindo", display_title), "Nada")
        self.assertEqual(A.clean_title("Sapiens: De animales a dioses", display_title), "Sapiens: De animales a dioses")

    def test_una_edicion_por_obra_con_la_grafia_conocida(self) -> None:
        books = [{"id": "a", "titulo": "La Sombra del Viento: 1 (Carlos Ruiz Zafón)", "autores": ["C"], "portada_local": "/x.webp"},
                 {"id": "b", "titulo": "La Sombra del Viento (edición interactiva): 1", "autores": ["C"]}]
        with mock.patch.object(A, "load_json", return_value={}):
            ed = A.Editions(books, ["La sombra del viento"])
        self.assertEqual(ed.rep("b"), "a")
        self.assertEqual(ed.title("b"), "La sombra del viento")


class MinimoUtilTest(unittest.TestCase):
    def test_cinco_autores_y_cinco_libros_o_cuatro_lugares(self) -> None:
        self.assertTrue(A.useful([1] * 5, [1] * 5, []))
        self.assertTrue(A.useful([1] * 5, [], [1] * 4))
        self.assertFalse(A.useful([1] * 3, [1] * 9, [1] * 9))
        self.assertFalse(A.useful([1] * 9, [1] * 4, [1] * 3))


if __name__ == "__main__":
    unittest.main()
