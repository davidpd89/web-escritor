"""Editorial product resolution and same-day delivery preparation; no network."""

from datetime import date
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reading_telegram_worker
from reading_telegram_worker import (
    MAX_MAIN_JSON_BYTES,
    SourceError,
    editorial_product,
    is_transient,
    main_json,
    verified_snapshot,
)

DATA = Path(__file__).resolve().parents[1] / "data"


class EditorialTelegramTests(unittest.TestCase):
    def setUp(self):
        self.book = {
            "id": "one",
            "estado": "publicado",
            "isbn13": "9788401042751",
            "titulo": "Libro",
            "autores": ["Autora"],
            "fecha_publicacion": "2026-11-01",
            "fuente_publicacion_url": "https://www.penguinlibros.com/es/novela/1-libro-9788401042751",
        }
        self.source = {
            "id": "penguin-es",
            "provider": "penguin",
            "enabled": True,
            "hosts": ["www.penguinlibros.com"],
        }
        self.intake = {"sources": [self.source], "amazon_partner_tag": "davidporto-21"}
        self.edition = {
            "isbn13": self.book["isbn13"],
            "titulo": "Libro",
            "autores": ["Autora"],
            "fecha_publicacion_edicion": "2026-11-01",
        }
        self.html = (
            '<a href="https://www.amazon.es/dp/B0HC7BJS7K?tag=editorial-21">Amazon</a>'
        )

    def test_editorial_edition_resolves_without_following_amazon(self):
        with patch(
            "reading_telegram_worker.penguin_edition", return_value=self.edition
        ):
            result, report = verified_snapshot(
                {"libros": [self.book]},
                self.intake,
                date(2026, 11, 1),
                lambda u, s: self.html,
            )
        self.assertEqual(report["resolved"], 1)
        self.assertEqual(
            result["libros"][0]["url_amazon_afiliada"],
            "https://www.amazon.es/dp/B0HC7BJS7K?tag=davidporto-21",
        )
        self.assertNotIn("url_amazon_afiliada", self.book)

    def test_search_ambiguity_and_hostile_product_are_not_accepted(self):
        for document in [
            '<a href="https://www.amazon.es/s?k=9788401042751">Amazon</a>',
            '<a href="https://www.amazon.es.evil/dp/B0HC7BJS7K">Amazon</a>',
            self.html + '<a href="https://www.amazon.es/dp/B0HC3Y2XLT">Amazon</a>',
        ]:
            with (
                self.subTest(document=document),
                patch(
                    "reading_telegram_worker.penguin_edition", return_value=self.edition
                ),
            ):
                with self.assertRaises(ValueError):
                    editorial_product(
                        document,
                        self.book["fuente_publicacion_url"],
                        self.book,
                        self.source,
                    )

    def test_isbn_and_author_mismatch_fail_closed(self):
        for field, value in [("isbn13", "9788498382372"), ("autores", ["Otra autora"])]:
            edition = {**self.edition, field: value}
            with patch("reading_telegram_worker.penguin_edition", return_value=edition):
                with self.assertRaises(ValueError):
                    editorial_product(
                        self.html,
                        self.book["fuente_publicacion_url"],
                        self.book,
                        self.source,
                    )

    def test_postponed_book_keeps_actual_date(self):
        edition = {**self.edition, "fecha_publicacion_edicion": "2026-11-05"}
        with patch("reading_telegram_worker.penguin_edition", return_value=edition):
            result, _ = verified_snapshot(
                {"libros": [self.book]},
                self.intake,
                date(2026, 11, 1),
                lambda u, s: self.html,
            )
        self.assertEqual(result["libros"][0]["fecha_publicacion"], "2026-11-05")

    def test_source_failure_blocks_stale_due_book(self):
        book = {
            **self.book,
            "url_amazon_afiliada": "https://www.amazon.es/dp/B0HC7BJS7K?tag=davidporto-21",
        }

        def fail(*args):
            raise OSError("offline")

        result, report = verified_snapshot(
            {"libros": [book]}, self.intake, date(2026, 11, 1), fail
        )
        self.assertEqual(
            result["libros"][0]["estado"], "pendiente_verificacion_telegram"
        )
        self.assertEqual(len(report["pending"]), 1)
        self.assertTrue(report["pending"][0]["transient"])

    def test_only_retryable_failures_are_transient(self):
        # Retryable failures keep the cycle red until a later cycle verifies the book; a verdict on
        # the edition just excludes it from today's posts.
        self.assertTrue(is_transient(OSError("offline")))
        self.assertTrue(is_transient(SourceError("Presupuesto diario de solicitudes agotado")))
        self.assertFalse(is_transient(SourceError("Editorial edition identity changed")))
        self.assertFalse(is_transient(SourceError("Portada editorial ausente")))

    def test_amazon_intake_book_uses_its_product_page_without_requests(self):
        book = {
            **self.book,
            "fuente_publicacion_url": "https://www.amazon.es/dp/8415955626",
            "precios_amazon_revision": "2026-11-01",
        }

        def no_fetch(*args):
            raise AssertionError("no request expected")

        result, report = verified_snapshot(
            {"libros": [book]}, self.intake, date(2026, 11, 1), no_fetch
        )
        self.assertEqual(report["resolved"], 1)
        self.assertEqual(
            result["libros"][0]["url_amazon_afiliada"],
            "https://www.amazon.es/dp/8415955626?tag=davidporto-21",
        )

    def test_amazon_source_checked_days_ago_still_counts_after_failed_nightly_intake(self):
        # 19/11/2026: tres cargas nocturnas fallidas dejaron la revisión en 16/11 y se descartaron 105 libros.
        book = {
            **self.book,
            "fuente_publicacion_url": "https://www.amazon.es/dp/8415955626",
            "precios_amazon_revision": "2026-10-27",
        }
        # 25/12/2026: cuatro días sin barrido dejaron 13 libros sin anunciar. Con la revisión vieja sale sin precio.
        for today, expected, sin_precio in [
            (date(2026, 11, 1), 1, None), (date(2026, 11, 3), 1, True), (date(2026, 11, 18), 0, None),
        ]:
            with self.subTest(today=today):
                fecha = {**book, "fecha_publicacion": today.isoformat()}
                result, report = verified_snapshot({"libros": [fecha]}, self.intake, today, lambda *_: self.html)
                self.assertEqual(report["resolved"], expected)
                self.assertEqual(result["libros"][0].get("precio_caducado"), sin_precio)

    def test_stale_or_search_amazon_source_stays_pending(self):
        for extra in [
            {"fuente_publicacion_url": "https://www.amazon.es/dp/8415955626",
             "precios_amazon_revision": "2026-10-05"},
            {"fuente_publicacion_url": "https://www.amazon.es/s?k=9788415955627",
             "precios_amazon_revision": "2026-11-01"},
        ]:
            with self.subTest(extra=extra):
                result, report = verified_snapshot(
                    {"libros": [{**self.book, **extra}]},
                    self.intake,
                    date(2026, 11, 1),
                    lambda *_: self.html,
                )
                self.assertEqual(report["resolved"], 0)
                self.assertEqual(
                    result["libros"][0]["estado"], "pendiente_verificacion_telegram"
                )

    def test_editorial_without_amazon_link_uses_fresh_print_offer(self):
        def offer(fmt, asin, checked):
            return {
                "formato": fmt,
                "fuente_url": f"https://www.amazon.es/dp/{asin}",
                "fecha_verificacion": checked,
            }

        cases = [
            ([offer("tapa-blanda", "8401042751", "2026-10-31")], "8401042751"),
            ([offer("tapa-blanda", "8401042751", "2026-10-25")], None),
            ([offer("ebook", "B0HC7BJS7K", "2026-11-01")], None),
            (
                [
                    offer("tapa-blanda", "8401042751", "2026-11-01"),
                    offer("tapa-dura", "8401042760", "2026-11-01"),
                ],
                None,
            ),
        ]
        for offers, expected in cases:
            with self.subTest(offers=offers), patch(
                "reading_telegram_worker.penguin_edition", return_value=self.edition
            ):
                result, report = verified_snapshot(
                    {"libros": [{**self.book, "formatos_compra": offers}]},
                    self.intake,
                    date(2026, 11, 1),
                    lambda u, s: "<p>Sin enlaces</p>",
                )
                if expected:
                    self.assertEqual(report["verified"][0]["asin"], expected)
                else:
                    self.assertEqual(report["resolved"], 0)

    def test_editorial_with_several_amazon_links_picks_the_verified_print_one(self):
        # 11/11: Planeta linked print + ebook (or an older edition) and the day stayed unverified.
        print_offer = {
            "formato": "tapa-blanda",
            "fuente_url": "https://www.amazon.es/dp/8401042751",
            "fecha_verificacion": "2026-11-01",
        }
        two = (
            '<a href="https://www.amazon.es/dp/8401042751">Papel</a>'
            '<a href="https://www.amazon.es/dp/B0G2TKY2WG">Ebook</a>'
        )
        cases = [
            ([print_offer], two, "8401042751"),
            ([], two, None),  # no Amazon check of its own: still ambiguous
            ([print_offer], self.html + '<a href="https://www.amazon.es/dp/B0HC3Y2XLT">x</a>', None),
        ]
        for offers, document, expected in cases:
            with self.subTest(offers=offers, document=document), patch(
                "reading_telegram_worker.penguin_edition", return_value=self.edition
            ):
                _, report = verified_snapshot(
                    {"libros": [{**self.book, "formatos_compra": offers}]},
                    self.intake,
                    date(2026, 11, 1),
                    lambda u, s: document,
                )
                if expected:
                    self.assertEqual(report["verified"][0]["asin"], expected)
                else:
                    self.assertEqual(report["resolved"], 0)

    def test_author_social_handle_on_editorial_page_is_same_identity(self):
        # 11/11: Planeta showed 'Marcos Serén @chefmspin.recetas' for 'Marcos Serén'.
        book = {**self.book, "autores": ["Marcos Serén"]}
        edition = {**self.edition, "autores": ["Marcos Serén @chefmspin.recetas"]}
        with patch("reading_telegram_worker.penguin_edition", return_value=edition):
            _, report = verified_snapshot(
                {"libros": [book]}, self.intake, date(2026, 11, 1), lambda u, s: self.html
            )
        self.assertEqual(report["resolved"], 1)
        other = {**self.edition, "autores": ["Otra Persona @chefmspin.recetas"]}
        with patch("reading_telegram_worker.penguin_edition", return_value=other):
            _, report = verified_snapshot(
                {"libros": [book]}, self.intake, date(2026, 11, 1), lambda u, s: self.html
            )
        self.assertEqual(report["resolved"], 0)

    def test_books_seeded_from_todostuslibros_are_verified_on_its_record(self):
        url = "https://www.todostuslibros.com/libros/libro_9788401042751"
        book = {
            **self.book,
            "fuente_publicacion_url": url,
            "formatos_compra": [
                {
                    "formato": "tapa-blanda",
                    "fuente_url": "https://www.amazon.es/dp/8401042751",
                    "fecha_verificacion": "2026-10-31",
                }
            ],
        }
        source = {
            "id": "todostuslibros-altas",
            "provider": "todostuslibros",
            "enabled": True,
            "hosts": ["www.todostuslibros.com"],
        }
        with patch("reading_telegram_worker.ttl_edition", return_value=self.edition):
            _, report = verified_snapshot(
                {"libros": [book]},
                {**self.intake, "sources": [source]},
                date(2026, 11, 1),
                lambda u, s: "<p>Ficha CEGAL</p>",
            )
        self.assertEqual(report["verified"][0]["asin"], "8401042751")

    def test_budget_goes_to_todays_books_first(self):
        books = [
            {**self.book, "id": d, "fecha_publicacion": d}
            for d in ("2026-11-30", "2026-10-30", "2026-11-02", "2026-11-01", "2026-10-31")
        ]

        def fetch(url, source):
            raise OSError("offline")

        with patch("reading_telegram_worker.editorial_product"):
            _, report = verified_snapshot(
                {"libros": books}, self.intake, date(2026, 11, 1), fetch
            )
        order = [p["id"] for p in report["pending"]]
        self.assertEqual(
            order, ["2026-11-01", "2026-11-02", "2026-11-30", "2026-10-31", "2026-10-30"]
        )

    def test_old_books_do_not_generate_editorial_requests(self):
        book = {**self.book, "fecha_publicacion": "2009-06-01"}
        with patch("reading_telegram_worker.editorial_product") as parser:
            result, report = verified_snapshot(
                {"libros": [book]}, self.intake, date(2026, 11, 1), lambda *_: self.html
            )
        parser.assert_not_called()
        self.assertEqual(report["checked"], 0)


class MainJsonSizeGuardTests(unittest.TestCase):
    """The nightly publisher fetches main's data files; its sanity cap must stay above
    the real, growing catalogue. On 2026-11-10 the catalogue crossed 8 MB and the fixed
    cap rejected it, turning every scheduled cycle red. This gate goes red first, in the
    local gate, while there is still runway to react."""

    class _Resp:
        def __init__(self, content, status=200):
            self.content = content
            self.status_code = status

        def json(self):
            return {"libros": []}

    def test_real_data_files_fit_under_cap_with_margin(self):
        # 75 % of the cap leaves weeks of ingesta runway before the publisher would break. The catalogue is
        # fetched shard by shard (data/reading-catalogue/), so the cap applies to its largest file.
        import reading_catalogue_store as catalogue_store
        headroom = int(MAX_MAIN_JSON_BYTES * 0.75)
        sizes = {
            "reading-catalogue": catalogue_store.largest_file_bytes(DATA / "reading-catalogue.json"),
            "reading-intake-config.json": (DATA / "reading-intake-config.json").stat().st_size,
        }
        for name, size in sizes.items():
            self.assertGreater(size, 0, name)
            self.assertLessEqual(
                size,
                headroom,
                f"{name} ({size} B) nears the main_json cap ({MAX_MAIN_JSON_BYTES} B): "
                "raise MAX_MAIN_JSON_BYTES before the scheduled publisher rejects it.",
            )

    def test_main_catalogue_rebuilds_the_sharded_catalogue_from_main(self):
        import reading_catalogue_store as catalogue_store
        catalogue = {"categorias": [{"slug": "x"}], "libros": [{"id": f"lib-{i}"} for i in range(40)],
                     "libro_categorias": [], "schema_version": 1}
        files = catalogue_store.split(catalogue)
        seen = []

        def get(url, **kwargs):
            rel = url.split("/data/reading-catalogue/", 1)[1]
            seen.append(rel)
            body = files[rel].encode("utf-8")
            return type("R", (), {"status_code": 200, "content": body})()

        with patch.object(reading_telegram_worker.requests, "get", side_effect=get):
            self.assertEqual(reading_telegram_worker.main_catalogue(), catalogue)
        self.assertEqual(sorted(seen), sorted(files))

    def test_oversized_or_error_response_is_rejected(self):
        oversized = self._Resp(b"x" * (MAX_MAIN_JSON_BYTES + 1))
        not_found = self._Resp(b"{}", status=404)
        for resp in (oversized, not_found):
            with patch.object(
                reading_telegram_worker.requests, "get", return_value=resp
            ):
                with self.assertRaises(ValueError):
                    main_json("reading-catalogue.json")


class CoverResolverTests(unittest.TestCase):
    @staticmethod
    def response(kind, size, code=200, image=True):
        """Respuesta con `size` bytes: una imagen PNG real (rellena hasta el tamaño) o basura si image=False."""
        from io import BytesIO
        from unittest.mock import Mock

        from PIL import Image

        body = b""
        if image and size:
            out = BytesIO()
            Image.new("RGB", (4, 6), "white").save(out, "PNG")
            body = out.getvalue()
        body += bytes(1) * max(0, size - len(body))
        return Mock(status_code=code, headers={"Content-Type": kind}, content=body)

    def test_image_content_type_with_non_image_bytes_is_a_broken_cover(self):
        """CodeRabbit #1617: un 200 image/jpeg con 20 KB que no son imagen no puede pasar por portada buena."""
        from reading_telegram_worker import cover_resolver
        fixes = []
        own = "https://davidpd89.github.io/web-escritor-portadas/isbn-9788401042751.webp"
        get = lambda url, **kw: (self.response("image/jpeg", 20000, image=False) if url == own
                                 else self.response("image/jpeg", 40000))
        book = {"id": "x", "title": "Libro", "asin": "8401042755", "isbn13": "9788401042751", "cover_url": own}
        url = cover_resolver(fixes, get=get, fetch_json=lambda url: {})(book)
        self.assertNotEqual(url, own)
        self.assertTrue(fixes[0]["caida"])
        self.assertEqual(fixes[0]["verdict"], "portada caída: sustituida")

    def test_real_amazon_cover_replaces_typographic_and_is_reported_once(self):
        from reading_telegram_worker import cover_resolver
        fixes = []
        get = lambda url, **kw: self.response("image/jpeg", 40000)
        resolve = cover_resolver(fixes, get=get, fetch_json=lambda url: {})
        book = {"id": "b", "title": "Libro", "asin": "8401042755", "isbn13": "9788401042751",
                "generated_cover": True}
        url = resolve(book)
        self.assertIn("/images/P/8401042755.01.", url)
        self.assertEqual(resolve(book), url)
        self.assertEqual(fixes, [{"id": "b", "title": "Libro", "source": "Amazon",
                                  "verdict": "fallo nuestro: había portada real"}])
        self.assertIsNone(resolve({**book, "id": "c", "generated_cover": False}))

    def test_placeholder_everywhere_keeps_our_cover(self):
        from reading_telegram_worker import cover_resolver
        fixes = []
        get = lambda url, **kw: (self.response("image/gif", 800) if "amazon" in url
                                 else self.response("text/html", 0, 404))
        resolve = cover_resolver(fixes, get=get, fetch_json=lambda url: {})
        book = {"id": "p", "title": "Peces voladores", "asin": "B0ABCDEFGH",
                "isbn13": "9788401042751", "generated_cover": True}
        self.assertIsNone(resolve(book))
        self.assertEqual(fixes[0]["verdict"], "sin portada real: tipográfica")

    def test_working_own_cover_is_used_without_report(self):
        from reading_telegram_worker import cover_resolver
        fixes = []
        get = lambda url, **kw: self.response("image/webp", 20000)
        book = {"id": "ok", "title": "Libro", "asin": "B0ABCDEFGH",
                "cover_url": "https://davidpd89.github.io/web-escritor-portadas/isbn-9788401042751.webp"}
        self.assertEqual(cover_resolver(fixes, get=get, fetch_json=lambda url: {})(book), book["cover_url"])
        self.assertEqual(fixes, [])

    def test_broken_own_cover_is_replaced_and_flagged(self):
        """27/11: la portada del almacén salía como ruta del sitio (404) y el mensaje iba sin imagen."""
        from reading_telegram_worker import cover_resolver
        fixes = []
        broken = "https://davidportodiaz.com/assets/reading-covers/isbn-9788401042751.webp"
        get = lambda url, **kw: (self.response("text/html", 21000, 404) if url == broken
                                 else self.response("image/jpeg", 40000))
        book = {"id": "x", "title": "Libro", "asin": "8401042755", "isbn13": "9788401042751",
                "cover_url": broken}
        url = cover_resolver(fixes, get=get, fetch_json=lambda url: {})(book)
        self.assertIn("/images/P/8401042755.01.", url)
        self.assertTrue(fixes[0]["caida"])
        self.assertEqual(fixes[0]["verdict"], "portada caída: sustituida")

    def test_broken_cover_without_alternative_is_flagged_not_sent_broken(self):
        from reading_telegram_worker import cover_resolver
        fixes = []
        get = lambda url, **kw: self.response("text/html", 21000, 404)
        book = {"id": "y", "title": "Libro", "asin": "B0ABCDEFGH", "isbn13": "9788401042751",
                "cover_url": "https://davidportodiaz.com/assets/reading-covers/isbn-9788401042751.webp"}
        self.assertIsNone(cover_resolver(fixes, get=get, fetch_json=lambda url: {})(book))
        self.assertEqual(fixes[0]["verdict"], "portada caída: sale sin portada")
        self.assertTrue(fixes[0]["caida"])

    def test_cover_url_uses_store_manifest_from_given_root(self):
        """El publicador corre con checkout de solo scripts/: el manifiesto llega por cover_root."""
        import json
        import tempfile
        from reading_telegram import cover_url
        name = "isbn-9788401042751.webp"
        book = {"portada_local": "/assets/reading-covers/" + name, "portada_edicion_verificada": True}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "data").mkdir()
            (Path(tmp) / "data" / "reading-covers-store.json").write_text(json.dumps({
                "base_url": "https://almacen.example/portadas", "archivos": [name],
                "sha256": {name: "0" * 64}}), encoding="utf-8")
            self.assertEqual(cover_url(book, Path(tmp)), "https://almacen.example/portadas/" + name)

    def test_cycle_feeds_store_manifest_from_main(self):
        """Guardia: el ciclo baja el manifiesto del almacén de main y se lo pasa al catálogo."""
        import ast
        source = Path(reading_telegram_worker.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        cycle = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "cycle")
        calls = [n for n in ast.walk(cycle) if isinstance(n, ast.Call)]
        self.assertTrue(any(getattr(c.func, "id", "") == "main_json" and c.args
                            and getattr(c.args[0], "value", "") == "reading-covers-store.json" for c in calls))
        build = next(c for c in calls if getattr(c.func, "id", "") == "from_reading_catalogue")
        self.assertIn("cover_root", [k.arg for k in build.keywords])

    def test_cycle_waits_until_1130_without_any_request(self):
        import tempfile
        from datetime import datetime
        from zoneinfo import ZoneInfo
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(reading_telegram_worker, "main_json", side_effect=AssertionError), \
                patch.object(reading_telegram_worker, "main_text", side_effect=AssertionError), \
                patch.object(reading_telegram_worker, "datetime") as clock:
            clock.now.return_value = datetime(2026, 11, 10, 9, 0, tzinfo=ZoneInfo("Europe/Madrid"))
            report = reading_telegram_worker.cycle(Path(tmp), live=True)
        self.assertEqual(report["status"], "waiting")

    def test_scheduled_cycle_is_closed_after_window_but_manual_is_not(self):
        import tempfile
        from datetime import datetime
        from zoneinfo import ZoneInfo
        late = datetime(2026, 11, 20, 22, 5, tzinfo=ZoneInfo("Europe/Madrid"))
        with tempfile.TemporaryDirectory() as tmp,                 patch.object(reading_telegram_worker, "main_json", side_effect=AssertionError), \
                patch.object(reading_telegram_worker, "main_text", side_effect=AssertionError),                 patch.object(reading_telegram_worker, "datetime") as clock:
            clock.now.return_value = late
            report = reading_telegram_worker.cycle(Path(tmp), live=True, scheduled=True)
            self.assertEqual(report["status"], "closed")
            with self.assertRaises(AssertionError):  # manual: llega a leer el catalogo (no se cierra)
                reading_telegram_worker.cycle(Path(tmp), live=True, scheduled=False)




def test_publisher_crons_are_utc_and_cover_both_dst_offsets():
    """13 y 14/11: los crons con `timezone:` no dispararon nunca. Solo UTC, sin `timezone`; algun arranque
    antes de las 11:30 Madrid en invierno (10:30Z) Y en verano (09:30Z), y rescates posteriores.
    Nunca relanzamientos cada 30 min."""
    text = (Path(__file__).resolve().parents[1] / ".github/workflows/reading-telegram-publish.yml").read_text(encoding="utf-8")
    assert "timezone:" not in text
    crons = [int(h) * 60 + int(m) for m, h in re.findall(r"cron:\s*'(\d+) (\d+) \* \* \*'", text)]
    assert crons and len(crons) <= 12
    # el ciclo espera como mucho 3 h (max_wait): el primer arranque ha de caer dentro de esa ventana en verano
    assert min(crons) >= (9 * 60 + 30) - 180
    assert any(c < 9 * 60 + 30 for c in crons)           # antes de las 11:30 de verano
    assert any(c > 10 * 60 + 30 for c in crons)          # rescate tras las 11:30 de invierno
    assert any(c > 12 * 60 for c in crons)               # rescate tardio
    assert max(crons) < 14 * 60                          # nominal dentro de SEND_UNTIL (15:00 Madrid = 14:00Z en invierno)
    assert "--scheduled" in text and "EVENT_NAME" in text
    assert "--wait-until-send" in text


def test_un_corte_de_red_se_reintenta_en_el_mismo_ciclo():
    """30/12: el canal que falla recupera su mensaje y los que había detrás; lo enviado no se repite ni se pierde."""
    from tempfile import TemporaryDirectory
    from reading_telegram import run
    libros = [{"asin": f"B00000000{n}", "title": f"Libro {n}", "authors": ["Autora"], "synopsis": "Texto.",
               "categories": ["novela"], "release_date": "2026-12-30"} for n in range(3)]
    canales = [{"chat_id": "@a", "token_env": "T"}, {"chat_id": "@b", "token_env": "T"}]
    trabajos = [(c, b) for b in libros for c in canales]
    enviados, fallos, reloj, siestas = [], [1], [1000.0], []

    def sender(token, chat, texto, foto=None, **extra):
        if chat == "@b" and fallos:
            fallos.pop()
            return f"retry:{int(reloj[0]) + 300}", None
        enviados.append((chat, texto))
        return "sent", len(enviados)

    def dormir(segundos):
        siestas.append(segundos)
        reloj[0] += segundos

    with TemporaryDirectory() as tmp, patch.dict("os.environ", {"T": "x"}), \
            patch("reading_telegram.interleave", return_value=trabajos), \
            patch("reading_telegram.channel_jobs", return_value=[]), \
            patch("reading_telegram.message", side_effect=lambda b, tag: b["asin"]), \
            patch("reading_telegram.time.sleep"), patch("reading_telegram.time.time", side_effect=lambda: reloj[0]):
        res = reading_telegram_worker.con_reintentos(
            lambda: run({"channels": canales, "books": libros}, date(2026, 12, 30), Path(tmp) / "d.db", True,
                        sender=sender),
            dormir=dormir, reloj=lambda: reloj[0])
    assert sorted(enviados) == sorted((c["chat_id"], b["asin"]) for c, b in trabajos)
    assert len(res) == 6 and {r["status"] for r in res} == {"sent"}
    assert siestas == [301]


def test_un_limite_largo_no_ocupa_el_ciclo_y_sigue_avisando():
    res = reading_telegram_worker.con_reintentos(
        lambda: [{"chat_id": "@a", "asin": "x", "status": "retry:5000"}],
        dormir=lambda s: (_ for _ in ()).throw(AssertionError("no debe esperar")), reloj=lambda: 1000)
    assert res[0]["status"] == "retry:5000"


def test_seconds_until_send():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Europe/Madrid")
    assert reading_telegram_worker.seconds_until_send(datetime(2026, 11, 14, 11, 0, tzinfo=tz)) == 1800
    assert reading_telegram_worker.seconds_until_send(datetime(2026, 11, 14, 12, 0, tzinfo=tz)) == 0
    assert reading_telegram_worker.seconds_until_send(datetime(2026, 11, 14, 5, 0, tzinfo=tz)) == 0


if __name__ == "__main__":
    unittest.main()
