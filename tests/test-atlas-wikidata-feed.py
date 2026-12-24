#!/usr/bin/env python3
"""Alimentador de Wikidata del Atlas: filtros de calidad, límites y fusión con el catálogo; sin red."""
from __future__ import annotations

import importlib.util
import json
import sys
import unittest
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


feed = load("atlas_wikidata_feed", "scripts/atlas_wikidata_feed.py")
builder = load("build_atlas_pages", "scripts/build-atlas-pages.py")


def row(qid="Q100", label="Librería Prueba", city="Madrid", website="https://libreria.example/", coord="Point(-3.7 40.4)", links="9", desc=""):
    return {
        "item": {"value": f"http://www.wikidata.org/entity/{qid}"}, "itemLabel": {"value": label},
        "cityLabel": {"value": city}, "website": {"value": website}, "coord": {"value": coord},
        "sitelinks": {"value": links}, "itemDescription": {"value": desc},
    }


class FeedTest(unittest.TestCase):
    def test_row_filters(self) -> None:
        good = feed.parse_row(row(), "bookshop", "ES", 3)
        self.assertEqual((good["qid"], good["latitude"], good["longitude"]), ("Q100", 40.4, -3.7))
        for bad in (
            row(website="http://insegura.example/"), row(website="https://bit.ly/x"), row(website="https://127.0.0.1/"),
            row(website="https://u:p@libreria.example/"), row(coord="nonsense"), row(coord="Point(500 40)"),
            row(label="Q12345"), row(city="Q42"), row(links="1"), row(label="x" * 200), row(city=""),
        ):
            self.assertIsNone(feed.parse_row(bad, "bookshop", "ES", 3), bad)

    def test_description_only_in_spanish(self) -> None:
        spanish = row(desc="librería de Madrid")
        spanish["itemDescription"]["xml:lang"] = "es"
        english = row(desc="museum in Liestal, Switzerland")
        english["itemDescription"]["xml:lang"] = "en"
        self.assertEqual(feed.parse_row(spanish, "bookshop", "ES", 3)["description"], "librería de Madrid")
        self.assertEqual(feed.parse_row(english, "museum", "CH", 3)["description"], "")

    def test_label_falls_back_to_local_language_before_english(self) -> None:
        self.assertEqual(feed.label_languages(["CH"]), "es,mul,de,en")
        self.assertEqual(feed.label_languages(["JP"]), "es,mul,en")
        self.assertEqual(feed.label_languages(["GB"]), "es,mul,en")
        self.assertIn('wikibase:language "es,mul,de,en"', feed.sparql("Q33506", ["DE"], 3, 10))

    def test_collect_survives_failed_queries_and_dedupes(self) -> None:
        calls = []

        def query(text):
            calls.append(text)
            if "Q7075" in text:
                raise urllib.error.URLError("caída simulada")
            return {"results": {"bindings": [row(links="5"), row(links="12"), row(qid="Q101", label="Otra")]}}

        config = {"min_sitelinks": 3, "limit_per_query": 5, "delay_seconds": 0, "countries": ["ES"],
                  "kinds": [{"place_type": "bookshop", "qid": "Q200764"}, {"place_type": "library", "qid": "Q7075"}]}
        found, errors = feed.collect(config, query_fn=query, sleep=lambda _: None)
        self.assertEqual(len(calls), 2)
        self.assertEqual(errors, ["library/ES: URLError"])
        self.assertEqual([e["qid"] for e in found], ["Q100", "Q101"])
        self.assertEqual(found[0]["sitelinks"], 12)

    def test_collect_batches_countries_and_stops_at_deadline(self) -> None:
        texts = []

        def query(text):
            texts.append(text)
            return {"results": {"bindings": [{**row(qid="Q1", links="9"), "iso": {"value": "FR"}},
                                              {**row(qid="Q2", links="8"), "iso": {"value": "ES"}},
                                              {**row(qid="Q3", links="7"), "iso": {"value": "XX"}}]}}

        config = {"min_sitelinks": 3, "limit_per_query": 5, "delay_seconds": 0, "countries": ["ES", "FR", "GB"],
                  "countries_per_query": 2, "kinds": [{"place_type": "bookshop", "qid": "Q200764"}]}
        found, errors = feed.collect(config, query_fn=query, sleep=lambda _: None)
        self.assertEqual(len(texts), 2)
        self.assertIn('VALUES ?iso { "ES" "FR" }', texts[0])
        self.assertEqual(sorted((e["country_iso2"], e["qid"]) for e in found), [("ES", "Q2"), ("FR", "Q1")])
        ticks = iter([0, 0, 10_000, 10_000, 10_000])
        found, errors = feed.collect({**config, "max_runtime_seconds": 60}, query_fn=query, sleep=lambda _: None, clock=lambda: next(ticks))
        self.assertEqual(errors, ["bookshop/GB: tiempo agotado"])

    def test_lotes_por_idioma_y_consulta_con_orden_fijado(self) -> None:
        """t16 (24/12): cada consulta agotaba los 60 s de WDQS (500) y las 125 del lunes se comían el job (run
        50724385549). Lotes por idioma de etiqueta (el nombre sale en el mismo idioma que con un país por consulta) y
        uniones en orden fijado."""
        config = json.loads((ROOT / "data/atlas/feed-config.json").read_text(encoding="utf-8"))
        lotes = feed.lotes(config)
        self.assertEqual(sorted(i for lote in lotes for i in lote), sorted(config["countries"]))
        for lote in lotes:
            self.assertEqual({feed.label_languages([i]) for i in lote}, {feed.label_languages(lote)})
        self.assertLessEqual(len(lotes) * len(config["kinds"]), 60)
        self.assertLessEqual(config["max_runtime_seconds"], 2400)  # deja al publicador tiempo para la CI de la PR
        texto = feed.sparql("Q200764", ["DE", "AT"], 3, 24)
        self.assertIn('hint:Query hint:optimizer "None"', texto)
        self.assertLess(texto.index("wdt:P31 wd:Q200764"), texto.index("wdt:P17 ?country"))
        self.assertLess(texto.index("LIMIT 24"), texto.index("SERVICE wikibase:label"))
        self.assertEqual(feed.lotes({"countries": ["ES", "FR", "GB"], "countries_per_query": 2}), [["ES", "FR"], ["GB"]])

    def test_merge_caps_new_entries_and_expires_old_ones(self) -> None:
        old = {"places": [
            {"qid": "Q1", "name": "Vista", "city": "A", "country_iso2": "ES", "place_type": "library", "sitelinks": 9, "last_seen": "2026-10-20", "first_seen": "2026-10-01"},
            {"qid": "Q2", "name": "Caducada", "city": "A", "country_iso2": "ES", "place_type": "library", "sitelinks": 9, "last_seen": "2026-08-01", "first_seen": "2026-08-01"},
        ]}
        fresh = [{"qid": f"Q{n}", "name": f"N{n}", "city": "B", "country_iso2": "ES", "place_type": "bookshop", "sitelinks": 5} for n in range(10, 15)]
        merged = feed.merge(old, fresh, "2026-10-28", {"keep_days": 30, "max_new_per_run": 3}, url_ok=lambda _: True)
        qids = {p["qid"] for p in merged["places"]}
        self.assertIn("Q1", qids)
        self.assertNotIn("Q2", qids)
        self.assertEqual(len([q for q in qids if q.startswith("Q1") and len(q) == 3]), 3)

    def test_merge_only_adds_websites_that_respond(self) -> None:
        old = {"places": [{"qid": "Q1", "name": "Vista", "city": "A", "country_iso2": "ES", "place_type": "library",
                           "sitelinks": 9, "official_url": "https://vieja.example/", "last_seen": "2026-10-20", "first_seen": "2026-10-01"}]}
        fresh = [
            {"qid": "Q1", "name": "Vista", "city": "A", "country_iso2": "ES", "place_type": "library", "sitelinks": 9, "official_url": "https://muerta.example/"},
            {"qid": "Q10", "name": "Rota", "city": "B", "country_iso2": "ES", "place_type": "museum", "sitelinks": 5, "official_url": "https://404.example/"},
            {"qid": "Q11", "name": "Viva", "city": "B", "country_iso2": "ES", "place_type": "museum", "sitelinks": 5, "official_url": "https://viva.example/"},
        ]
        merged = feed.merge(old, fresh, "2026-10-28", {"keep_days": 30, "max_new_per_run": 1},
                            url_ok=lambda url: url in {"https://viva.example/", "https://vieja.example/"})
        places = {p["qid"]: p for p in merged["places"]}
        self.assertNotIn("Q10", places)                                     # no entra, y no gasta el cupo de altas
        self.assertEqual(places["Q11"]["first_seen"], "2026-10-28")
        self.assertEqual(places["Q1"]["official_url"], "https://vieja.example/")   # la web nueva no responde: se queda la vieja
        self.assertEqual(places["Q1"]["last_seen"], "2026-10-28")

    def test_merge_stops_linking_a_published_website_that_died(self) -> None:
        # 2026-11-23: una web ya publicada entró en bucle de 302 y tumbó broken-links al cambiar la página.
        base = {"name": "Vista", "city": "A", "country_iso2": "GB", "place_type": "bookshop", "sitelinks": 9}
        old = {"places": [{**base, "qid": "Q1", "official_url": "https://cayo.example/", "last_seen": "2026-11-22", "first_seen": "2026-11-01"},
                          {**base, "qid": "Q2", "official_url": "https://vieja.example/", "last_seen": "2026-11-22", "first_seen": "2026-11-01"}]}
        fresh = [{**base, "qid": "Q1", "official_url": "https://cayo.example/"},
                 {**base, "qid": "Q2", "official_url": "https://muerta.example/"}]
        dead = {"https://cayo.example/", "https://muerta.example/", "https://vieja.example/"}
        places = {p["qid"]: p for p in feed.merge(old, fresh, "2026-11-23", {}, url_ok=lambda url: url not in dead)["places"]}
        self.assertNotIn("official_url", places["Q1"])
        self.assertNotIn("official_url", places["Q2"])          # ni la nueva ni la que se conservaba
        self.assertEqual(places["Q1"]["first_seen"], "2026-11-01")
        revived = feed.merge({"places": list(places.values())}, fresh, "2026-11-24", {}, url_ok=lambda _: True)
        self.assertEqual({p["qid"]: p.get("official_url") for p in revived["places"]}["Q1"], "https://cayo.example/")

    def test_url_responds_follows_the_link_checker_rules(self) -> None:
        from unittest import mock
        import urllib.error

        def opener(code):
            def urlopen(request, timeout, context=None):
                self.assertEqual(request.get_header("User-agent"), feed.LINK_CHECK_UA)
                if code >= 400:
                    raise urllib.error.HTTPError(request.full_url, code, "x", {}, None)
                class R:
                    status = code
                    def __enter__(s): return s
                    def __exit__(s, *a): return False
                return R()
            return urlopen
        for code, ok in ((200, True), (429, True), (403, False), (404, False), (500, False)):
            with mock.patch.object(feed.urllib.request, "urlopen", opener(code)):
                self.assertEqual(feed.url_responds("https://x.example/"), ok, code)
        with mock.patch.object(feed.urllib.request, "urlopen", side_effect=TimeoutError):
            self.assertFalse(feed.url_responds("https://x.example/"))
        import ssl
        # Un certificado que lychee rechaza (caducado, autofirmado, nombre equivocado o cadena incompleta) no
        # se da por vivo: no se reintenta sin verificar aunque el servidor conteste 200 sin validar el TLS.
        # 2026-11-09: una web así pasaba el filtro y tumbaba broken-links y la PR entera del Atlas.
        def tls_roto(mensaje):
            def urlopen(request, timeout, context=None):
                if context is None:   # verificado: como lychee, el certificado no vale
                    raise urllib.error.URLError(ssl.SSLCertVerificationError(mensaje))
                return opener(200)(request, timeout)   # sin verificar sí respondería: no debe consultarse así
            return urlopen
        for mensaje in ("certificate has expired", "self-signed certificate",
                        "Hostname mismatch, certificate is not valid for 'x.example'",
                        "unable to get local issuer certificate", "unable to get issuer certificate"):
            with mock.patch.object(feed.urllib.request, "urlopen", tls_roto(mensaje)):
                self.assertFalse(feed.url_responds("https://x.example/"), mensaje)
        # Los hosts con TLS problemático pero verificados a mano van en .lycheeignore: ni se consultan ni caen.
        with mock.patch.object(feed, "lychee_ignore", lambda: [r"https?://(www\.)?bne\.es/.*"]), \
                mock.patch.object(feed.urllib.request, "urlopen", side_effect=AssertionError("no debe consultar")):
            self.assertTrue(feed.url_responds("https://www.bne.es/"))   # lychee la ignora: no puede tumbar el control

    def test_retry_honours_retry_after(self) -> None:
        waits = []
        attempts = {"n": 0}

        class Response:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b'{"results": {"bindings": []}}'

        original = feed.urllib.request.urlopen

        def fake(request, timeout=0):
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", {"Retry-After": "7"}, None)
            return Response()

        feed.urllib.request.urlopen = fake
        try:
            self.assertEqual(feed.run_query("SELECT 1", sleep=waits.append), {"results": {"bindings": []}})
        finally:
            feed.urllib.request.urlopen = original
        self.assertEqual(attempts["n"], 3)
        self.assertTrue(all(w >= 7 for w in waits) and len(waits) == 2)


class DirectoryMergeTest(unittest.TestCase):
    def test_directory_entries_become_valid_contract_places(self) -> None:
        catalogue = json.loads((ROOT / "data/atlas/catalogue.json").read_text(encoding="utf-8"))
        directory = {"updated": "2026-10-28", "places": [
            {"qid": "Q1001", "name": "Biblioteca Prueba", "city": "Dublín", "country_iso2": "IE", "place_type": "library",
             "official_url": "https://biblioteca.example/", "latitude": 53.3, "longitude": -6.2, "sitelinks": 20, "description": ""},
            {"qid": "Q1002", "name": "Librería Nueva", "city": "Valparaíso", "country_iso2": "CL", "place_type": "bookshop",
             "official_url": "https://nueva.example/", "latitude": -33.0, "longitude": -71.6, "sitelinks": 7, "description": "librería en Chile"},
        ]}
        merged = builder.merge_directory(catalogue, directory, {})
        self.assertEqual(builder._contract.problems(merged), [])
        ids = {d["id"]: d for d in merged["destinations"]}
        self.assertIn("dublin", ids)  # reutiliza el destino editorial
        self.assertIn("valparaiso", ids)
        new = next(p for p in merged["places"] if p["id"] == "wd-q1001")
        self.assertEqual(new["destination_id"], "dublin")
        self.assertEqual(len(catalogue["places"]) + 2, len(merged["places"]))
        # El feed deja sin web al lugar cuya página cae (25/12: KeyError y Atlas sin publicar): no se lista, y el resto sí.
        del directory["places"][0]["official_url"]
        ids = {p["id"] for p in builder.merge_directory(catalogue, directory, {})["places"]}
        self.assertNotIn("wd-q1001", ids)
        self.assertIn("wd-q1002", ids)
        directory["places"][0]["official_url"] = "https://biblioteca.example/"
        # Una segunda fusión con la misma web oficial no duplica
        again = builder.merge_directory(merged, directory, {})
        self.assertEqual(len(again["places"]), len(merged["places"]))


if __name__ == "__main__":
    unittest.main()
