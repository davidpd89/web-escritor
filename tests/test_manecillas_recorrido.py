"""apply-manecillas-launch-state recorre la lista de git, no el disco, y su descarte previo no pierde marcadores (29/12)."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("manecillas", ROOT / "scripts/apply-manecillas-launch-state.py")
man = importlib.util.module_from_spec(spec)
spec.loader.exec_module(man)

# Un ejemplo por marcador, en el mismo orden que MARKERS.
EJEMPLOS = [
    "Las manecillas del recuerdo, prevista para septiembre",
    "prevista para septiembre: Las manecillas del recuerdo",
    "Las manecillas del recuerdo, mi próxima novela",
    "mi próxima novela, Las manecillas del recuerdo",
    "Sale el 3 de septiembre de 2026",
    "Recuérdamelo el día del lanzamiento",
    "Recibir aviso de lanzamiento",
    "Te avisaré cuando Las manecillas del recuerdo esté disponible",
    '"statusBeforePublication": "scheduled"',
]


class Recorrido(unittest.TestCase):
    def buscar(self, seguidos, rglob):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "a.html").write_text("<p>\n" + EJEMPLOS[4] + "</p>", encoding="utf-8")
            (raiz / "b.html").write_text("<p>otra cosa</p>", encoding="utf-8")
            (raiz / "c.md").write_text(EJEMPLOS[4], encoding="utf-8")
            with mock.patch.object(man, "ROOT", raiz), \
                 mock.patch.object(man, "git_tracked_files", return_value=seguidos), \
                 mock.patch.object(Path, "rglob", **rglob(raiz)):
                return [(rel, linea) for rel, linea, _ in man.find_markers()]

    def test_con_git_no_baja_por_el_disco(self):
        hits = self.buscar({"a.html", "b.html", "c.md", "no-existe.html"},
                           lambda _r: {"side_effect": AssertionError("rglob con git")})
        self.assertEqual(hits, [("a.html", 2)])

    def test_sin_git_recorre_el_disco(self):
        hits = self.buscar(set(), lambda r: {"return_value": iter([r / "a.html", r / "b.html", r / "c.md"])})
        self.assertEqual(hits, [("a.html", 2)])

    def test_el_descarte_previo_deja_pasar_todo_marcador(self):
        self.assertEqual(len(EJEMPLOS), len(man.MARKERS), "marcador nuevo: añade su ejemplo y revisa POSIBLE")
        for (patron, etiqueta), texto in zip(man.MARKERS, EJEMPLOS):
            for variante in (texto, texto.upper()):
                with self.subTest(marcador=etiqueta, texto=variante):
                    if patron.search(variante):
                        self.assertRegex(variante, man.POSIBLE)
            self.assertRegex(texto, patron)


if __name__ == "__main__":
    unittest.main()
