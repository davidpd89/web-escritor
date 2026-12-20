#!/usr/bin/env python3
"""Casos offline para scripts/audit-amazon-links.py. Sin peticiones a Amazon.

No ejecutado al abrir la PR. Para QA posterior:
    python -m unittest discover -s tests -p 'test_audit_amazon_links.py'
"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("audit_amazon_links", ROOT / "scripts/audit-amazon-links.py")
assert SPEC is not None and SPEC.loader is not None
audit_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit_module)


class AuditAmazonLinksTest(unittest.TestCase):
    def test_asin_con_y_sin_slug_titulo(self):
        for url in [
            "https://www.amazon.es/dp/B0GB6LGQFH?tag=davidporto-21",
            "https://www.amazon.es/Nombre-del-libro/dp/B0GB6LGQFH?tag=davidporto-21",
            "https://www.amazon.es/gp/product/B0GB6LGQFH?tag=davidporto-21",
            "https://www.amazon.es/Nombre-del-libro/gp/product/B0GB6LGQFH?tag=davidporto-21",
        ]:
            with self.subTest(url=url):
                self.assertEqual(audit_module.asin_of(url), "B0GB6LGQFH")
        self.assertIsNone(audit_module.asin_of("https://www.amazon.es/s?k=9791387659776"))

    def test_cola_libros_y_diferencia_fuente_formato(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data").mkdir()
            (root / "index.html").write_text(
                '<a href="https://www.amazon.es/Libro/dp/B0GB6LGQFH?tag=davidporto-21">Comprar</a>'
                '<a href="https://www.amazon.es/stores/author/B0GZFP1JV3">Seguir</a>',
                encoding="utf-8",
            )
            catalogue = {
                "libros": [
                    {
                        "slug": "uno",
                        "titulo": "Libro verificado",
                        "estado": "publicado",
                        "isbn13": "9791387659776",
                        "url_amazon_afiliada": "https://www.amazon.es/Libro/dp/B0GB6LGQFH?tag=davidporto-21",
                        "formatos_compra": [{
                            "formato": "ebook",
                            "url": "https://www.amazon.es/dp/B08CYCPBZN?tag=davidporto-21",
                            "fuente_url": "https://www.amazon.es/dp/B0GB6LGQFH",
                        }],
                    },
                    {
                        "slug": "dos",
                        "titulo": "Pendiente",
                        "estado": "publicado",
                        "isbn13": "9788498382372",
                        "amazon_busqueda_isbn": "https://www.amazon.es/s?k=9788498382372&tag=davidporto-21",
                    },
                    {
                        "slug": "tres",
                        "titulo": "Formatos desde la ficha propia",
                        "estado": "publicado",
                        "isbn13": "9788498382372",
                        # Read from the edition's own page selector (ISBN-10 8498382378): not a mismatch.
                        "formatos_compra": [{
                            "formato": "tapa-dura",
                            "url": "https://www.amazon.es/dp/847888579X?tag=davidporto-21",
                            "fuente_url": "https://www.amazon.es/dp/8498382378",
                        }],
                    },
                ]
            }
            (root / "data/reading-catalogue.json").write_text(
                json.dumps(catalogue), encoding="utf-8"
            )
            result = audit_module.audit(root, "davidporto-21")
            self.assertEqual(result["counts"]["published_books"], 3)
            self.assertEqual(result["counts"]["book_only_search"], 1, "formatos_compra with a /dp/ link is a direct product")
            self.assertEqual(result["product_verification_queue"][0]["slug"], "dos")
            self.assertEqual(len(result["errors"]), 0)
            self.assertEqual(len([
                entry for entry in result["manual_review"]
                if entry["type"] == "fuente_ASIN_diferente"
            ]), 1)

    def test_tag_distinto_se_detecta(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data").mkdir()
            (root / "index.html").write_text(
                '<a href="https://www.amazon.es/dp/B0GB6LGQFH?tag=otro-21">Comprar</a>',
                encoding="utf-8",
            )
            (root / "data/reading-catalogue.json").write_text(
                '{"libros":[]}', encoding="utf-8"
            )
            result = audit_module.audit(root, "davidporto-21")
            self.assertEqual(len(result["errors"]), 1)
            self.assertEqual(result["errors"][0]["type"], "missing_or_wrong_tag")

    def test_pruebas_audible_y_kindle_unlimited_exigen_tag_y_codigo(self):
        # 20/12: antes, una prueba de Audible o KU sin tag caía en «informativo» y nadie avisaba.
        bueno = ("https://www.amazon.es/hz/audible/mlp/mfpdp/B0DMPTBTCD?actionCode=AMSTM1450129210001&tag=davidporto-21",
                 "https://www.amazon.es/hz/audible/mlp/mdp/discovery?actionCode=AMSTM1450129210001&tag=davidporto-21",
                 "https://www.amazon.es/kindle-dbs/hz/signup?tag=davidporto-21")
        malos = {"https://www.amazon.es/hz/audible/mlp/mdp/discovery?actionCode=AMSTM1450129210001": "missing_or_wrong_tag",
                 "https://www.amazon.es/hz/audible/mlp/mdp/discovery?tag=davidporto-21": "audible_without_action_code",
                 "https://www.amazon.es/kindle-dbs/hz/subscribe/ku?tag=davidporto-21": "kindle_unlimited_not_signup",
                 "https://www.amazon.es/kindle-dbs/hz/signup": "missing_or_wrong_tag",
                 "https://www.amazon.es/dp/B0GB6LGQFH?actionCode=AMSTM1450129210001&tag=davidporto-21": "action_code_outside_audible"}
        for url, esperado in [(u, None) for u in bueno] + list(malos.items()):
            with self.subTest(url=url), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / "data").mkdir()
                (root / "index.html").write_text(f'<a href="{url}">Prueba</a>', encoding="utf-8")
                (root / "data/reading-catalogue.json").write_text('{"libros":[]}', encoding="utf-8")
                result = audit_module.audit(root, "davidporto-21")
                self.assertEqual([e["type"] for e in result["errors"]], [esperado] if esperado else [])
                self.assertEqual(result["counts"].get("subscription_trial", 0), 0 if "/dp/" in url else 1)

    def test_un_fallo_al_materializar_no_da_un_inventario_parcial_limpio(self):
        """Codex #1969: dentro de un repo, si materializar falla, el auditor no cae al disco en silencio."""
        import subprocess
        from unittest import mock
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "index.html").write_text("<a href='/'>x</a>", encoding="utf-8")
            boom = subprocess.CalledProcessError(1, ["materializar_generados.py"])
            with mock.patch.object(audit_module.arbol_publicado, "listar", side_effect=boom):
                with self.assertRaises(subprocess.CalledProcessError):
                    audit_module.html_paths(root)
            # Fuera de un repositorio sigue leyendo el disco.
            with tempfile.TemporaryDirectory() as plain:
                (Path(plain) / "a.html").write_text("x", encoding="utf-8")
                self.assertEqual([p.name for p in audit_module.html_paths(Path(plain))], ["a.html"])


if __name__ == "__main__":
    unittest.main()
