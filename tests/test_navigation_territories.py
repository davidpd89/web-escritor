"""Contrato de `territories` en data/navigation.json (scripts/navigation_model.py).

Cubre la clase de fallo, no un caso: menú que enlaza una página que no existe, item
planificado que se cuela como enlace, estado inventado, id repetido, territorio que
crece sin diseño. Los datos reales se validan con el registro real; las mutaciones,
con copias en memoria.
"""
from __future__ import annotations

import copy
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("navigation_model", ROOT / "scripts" / "navigation_model.py")
nm = importlib.util.module_from_spec(spec)
assert spec.loader
sys.modules["navigation_model"] = nm
spec.loader.exec_module(nm)

NAV = nm.load_navigation()
IDS = nm.registry_ids()


def first_item(nav: dict) -> dict:
    return nav["territories"][0]["groups"][0]["items"][0]


class RealDataTest(unittest.TestCase):
    def test_territorios_reales_validos(self):
        self.assertEqual(nm.validate(NAV, IDS), [])

    def test_orden_de_territorios(self):
        self.assertEqual([t["id"] for t in NAV["territories"]], ["libros", "escritores", "autor", "comunidad"])

    def test_claves_antiguas_siguen_ahi_durante_la_transicion(self):
        for key in ("header", "menu", "exploreTerritories", "footer", "localNavSets"):
            self.assertIn(key, NAV)

    def test_todo_destino_del_menu_antiguo_sigue_en_territorios(self):
        # Migrar no puede perder destinos: lo que hoy enlaza `menu` de Libros y
        # Herramientas tiene que estar en el territorio correspondiente.
        projected = nm.project_menu(NAV)
        for old_key in ("recommendations-hub", "tools-hub"):
            old = {i["targetId"] for i in NAV["menu"][old_key]}
            new = {i["targetId"] for t in projected.values() for i in t}
            self.assertLessEqual(old, new, f"{old_key}: {sorted(old - new)}")

    def test_proyeccion_de_cabecera(self):
        self.assertEqual(nm.project_header(NAV), ["recommendations-hub", "tools-hub", "author", "community"])


class MutationTest(unittest.TestCase):
    def mutated(self, fn):
        nav = copy.deepcopy(NAV)
        fn(nav)
        return nm.validate(nav, IDS)

    def test_destino_inexistente_falla(self):
        errors = self.mutated(lambda n: first_item(n).update(targetId="no-existe"))
        self.assertTrue(any("no-existe" in e for e in errors), errors)

    def test_planificado_no_exige_registro_ni_genera_enlace(self):
        def plan(n):
            n["territories"][0]["groups"][0]["items"].append(
                {"label": "¿Qué leo?", "targetId": "reading-quiz", "status": "planned"})
        nav = copy.deepcopy(NAV)
        plan(nav)
        self.assertEqual(nm.validate(nav, IDS), [])
        targets = {i["targetId"] for items in nm.project_menu(nav).values() for i in items}
        self.assertNotIn("reading-quiz", targets)

    def test_estado_inventado_falla(self):
        errors = self.mutated(lambda n: first_item(n).update(status="draft"))
        self.assertTrue(any("draft" in e for e in errors), errors)

    def test_id_estructural_repetido_falla(self):
        errors = self.mutated(lambda n: n["territories"][1].update(id=n["territories"][0]["id"]))
        self.assertTrue(any("repetidos" in e for e in errors), errors)

    def test_destino_repetido_en_un_territorio_falla(self):
        def dup(n):
            items = n["territories"][0]["groups"][0]["items"]
            items.append(dict(items[0]))
        self.assertTrue(any("repetido" in e for e in self.mutated(dup)))

    def test_quinto_territorio_falla(self):
        errors = self.mutated(lambda n: n["territories"].append(copy.deepcopy(n["territories"][0]) | {"id": "x"}))
        self.assertTrue(any("territories:" in e for e in errors), errors)

    def test_etiqueta_larga_o_con_espacios_falla(self):
        self.assertTrue(self.mutated(lambda n: first_item(n).update(label=" Catálogo")))
        self.assertTrue(self.mutated(lambda n: first_item(n).update(label="x" * 60)))

    def test_sin_territorios_falla(self):
        self.assertEqual(self.mutated(lambda n: n.pop("territories")), ["territories: falta o está vacío"])

    def test_utilidad_global_inexistente_falla(self):
        errors = self.mutated(lambda n: n["globalUtilities"].append({"label": "X", "targetId": "nada"}))
        self.assertTrue(any("globalUtilities" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
