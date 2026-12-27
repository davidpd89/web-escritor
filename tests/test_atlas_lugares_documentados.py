"""Los lugares comprobados libro a libro llegan a la ciudad del atlas que es, por nombre y país."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import atlas_ciudades as A  # noqa: E402


def ciudad(label, pais, pop):
    return {"label": label, "country_label": pais, "pop": pop, "asentamiento": True, "parent": [], "inst": []}


class DocumentadasTest(unittest.TestCase):
    CACHE = {"grandes": {"Q1": {"label": "Córdoba", "country_label": "Argentina", "pop": 1500000}},
             "lugares": {"Q2": ciudad("Córdoba", "España", 320000), "Q3": ciudad("Lima", "Perú", 9000000)}}

    def lugar(self, nombre, pais):
        return {"ciudad": nombre, "pais": pais, "que": "Allí empieza la investigación.", "fuente": "https://es.wikipedia.org/wiki/X"}

    def test_el_pais_distingue_las_homonimas_y_lo_desconocido_se_cuenta(self):
        lugares = {"a": {"lugares": [self.lugar("Córdoba", "España"), self.lugar("Córdoba", "España"), self.lugar("Macondo", "Colombia")]},
                   "b": {"lugares": [self.lugar("Córdoba", "Argentina"), self.lugar("Lima", "Perú")]}, "retirado": {"lugares": [self.lugar("Lima", "Perú")]}}
        hits, unknown = A.documented([{"id": "a"}, {"id": "b"}, {"id": "c"}], self.CACHE, lugares)
        self.assertEqual([(h["libro"], h["ciudad"]) for h in hits], [("a", "Q2"), ("b", "Q1"), ("b", "Q3")])
        self.assertEqual(dict(unknown), {"Macondo (Colombia)": 1})
        self.assertTrue(all(h["fuente"] and h["regla"] == "documentada" for h in hits))


if __name__ == "__main__":
    unittest.main()
