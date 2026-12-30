"""check-editorial-facts recorre los ficheros seguidos por git, no el disco entero (05/12)."""
import contextlib
import importlib.util
import io
import sys
import unittest
import weakref
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ef", ROOT / "scripts/check-editorial-facts.py")
ef = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ef)


class Recorrido(unittest.TestCase):
    def test_con_git_no_baja_por_el_disco(self):
        with mock.patch.object(ef, "git_tracked_files", return_value={"editorial-facts.json", "no-existe.html"}), \
             mock.patch.object(Path, "rglob", side_effect=AssertionError("rglob con git")):
            rels = [rel for rel, _text in ef.public_text_files()]
        self.assertEqual(rels, ["editorial-facts.json"])

    def test_sin_git_recorre_el_disco(self):
        with mock.patch.object(ef, "git_tracked_files", return_value=set()), \
             mock.patch.object(Path, "rglob", return_value=iter([ef.ROOT / "editorial-facts.json"])) as rg:
            rels = [rel for rel, _text in ef.public_text_files()]
        rg.assert_called_once_with("*")
        self.assertEqual(rels, ["editorial-facts.json"])

    def test_no_guarda_las_paginas_en_memoria(self):
        """30/12: retener el texto de 65.000 páginas eran 8 GB y apagaba la máquina de la puerta."""
        class Pagina(str):
            """Una subclase de str admite weakref; str no."""

        vivas: list = []
        maximo = 0

        def paginas():
            nonlocal maximo
            for n in range(20):
                texto = Pagina(f"<p>página {n}</p>")
                vivas.append(weakref.ref(texto))
                yield f"p{n}.html", texto
                del texto
                maximo = max(maximo, sum(1 for r in vivas if r() is not None))

        with mock.patch.object(ef, "public_text_files", paginas), mock.patch.object(sys, "argv", ["x"]), \
             contextlib.redirect_stdout(io.StringIO()):
            ef.main()
        self.assertEqual(len(vivas), 20)
        self.assertLessEqual(maximo, 2)

    def test_los_atajos_no_dejan_pasar_nada(self):
        """30/12: cada expresión se prueba solo si está su palabra, o cerca del título. Una de cada, en una página larga."""
        relleno = "<p>texto de relleno sin nada que ver</p>" * 200
        for frase, modo in (
            ("SAMUEL ENTRE MUNDOS tiene 412 páginas", "launch"),
            ("a partir de 12 años, Samuel entre mundos", "launch"),
            ("Samuel entre mundos (Libros Indie, 2026)", "launch"),
            ("Las manecillas del recuerdo, PRÓXIMAMENTE", "launch"),
            ("Avísame cuando salga Las manecillas del recuerdo", "launch"),
            ('"status": "Announced"', "launch"),
            ("[[TITULO]]", "prelaunch"),
            ("CHANGEME", "prelaunch"),
            ("YOUR_KEY", "launch"),
            ("https://EXAMPLE.com/x", "launch"),
        ):
            with self.subTest(frase=frase):
                marco = "<footer>Samuel entre mundos</footer>"
                self.assertEqual(len(ef.errores_de_superficie("x.html", relleno + frase + relleno + marco, modo)), 1)
        self.assertEqual(ef.errores_de_superficie("x.html", relleno + "<footer>Samuel entre mundos</footer>", "launch"), [])


if __name__ == "__main__":
    unittest.main()
