"""Contrato de navegación en catálogo: fichas en nueva pestaña y Amazon afiliado.

Usa datos/plantillas reales. No hace peticiones HTTP y no modifica `main`.
"""
import importlib.util
import unittest
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "reading_catalogue_affiliate_test", ROOT / "scripts/build-reading-catalogue.py"
)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class LinkCollector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self._active = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._active = {"attrs": dict(attrs), "text": ""}
            self.links.append(self._active)

    def handle_data(self, text):
        if self._active is not None:
            self._active["text"] += text

    def handle_endtag(self, tag):
        if tag == "a":
            self._active = None


class AffiliateNavigationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / "data/reading-catalogue.json")
        cls.template = (ROOT / "scripts/templates/reading-catalogue.html.tmpl").read_text(encoding="utf-8")
        cls.books = builder.validate(cls.data, ROOT)
        builder.index_categories(cls.data, reparto=False)  # pinta unas pocas fichas: índice sin reparto (minutos)
        cls.imported = next(b for b in cls.books if b["id"].startswith("isbn-"))
        # Segundo libro de la carga, con fecha de publicación (no hay libros hechos a mano).
        cls.dated = next(b for b in cls.books if b["id"] != cls.imported["id"] and b.get("fecha_publicacion"))

    @staticmethod
    def links(html):
        p = LinkCollector()
        p.feed(html)
        return p.links

    def test_imported_cover_opens_the_amazon_product_or_tagged_isbn_search(self):
        b = self.imported
        html = builder.render_book(self.data, b, self.template)
        candidate = [x for x in self.links(html)
                     if x["attrs"].get("aria-label", "").startswith("Comprar en Amazon:")]
        self.assertEqual(len(candidate), 1)
        # With a verified ASIN the cover goes straight to the product; otherwise to the ISBN search.
        self.assertEqual(candidate[0]["attrs"]["href"], builder.amazon_destination(b))
        self.assertTrue(candidate[0]["attrs"]["href"] == b["amazon_busqueda_isbn"]
                        or "/dp/" in candidate[0]["attrs"]["href"])
        self.assertEqual(candidate[0]["attrs"]["target"], "_blank")
        self.assertIn("sponsored", candidate[0]["attrs"]["rel"])
        self.assertIn("tag=davidporto-21", candidate[0]["attrs"]["href"])

    def test_cards_offer_ficha_and_amazon_separately(self):
        books = [self.dated, self.imported]
        html = builder.render_hub(self.data, books, self.template)
        links = self.links(html)
        for b in books:
            page = builder.url(b)
            ficha = [x for x in links if x["attrs"].get("href") == page]
            # «Ver ficha» lleva a la ficha; portada y título van a Amazon (contrato del punto 15).
            self.assertGreaterEqual(len(ficha), 1, b["titulo"])
            self.assertTrue(all(x["attrs"].get("target") == "_blank" for x in ficha))
            self.assertTrue(all("noopener" in x["attrs"].get("rel", "") for x in ficha))
            buying = [x for x in links if x["attrs"].get("href") == builder.amazon_destination(b)]
            # El botón de compra y la casilla de su formato en la caja de precios llevan al mismo destino.
            self.assertGreaterEqual(len(buying), 3 if b.get("url_amazon_afiliada") else 1, b["titulo"])
            self.assertTrue(all("sponsored" in x["attrs"].get("rel", "") for x in buying))
            self.assertTrue(all(x["attrs"].get("target") == "_blank" for x in buying))

    def test_age_phrase_reads_naturally_for_every_age_band(self):
        self.assertEqual(builder.age_phrase('De 9 a 12 años'), 'de 9 a 12 años')
        self.assertEqual(builder.age_phrase('A partir de 7 años'), 'a partir de 7 años')
        self.assertEqual(builder.age_phrase('Adultos'), 'para adultos')
        self.assertEqual(builder.age_phrase(''), '')

    def test_cards_keep_categories_and_human_readable_edition_metadata(self):
        books = [self.dated, self.imported]
        html = builder.render_hub(self.data, books, self.template)
        self.assertGreaterEqual(html.count('class="catalogue-tags'), 2)
        self.assertRegex(builder.publication_date_label(self.dated), r"^\d{1,2} de [a-záéíóú]+ de \d{4}$")
        self.assertIn('<p class="catalogue-byline" title="', html)  # 14/12: texto completo en title (una línea con puntos suspensivos)
        self.assertNotIn('catalogue-facts', html)
        self.assertIn(self.imported["editorial"], html)
        if self.imported.get("numero_paginas"):
            self.assertIn('<span class="catalogue-pages">' + str(self.imported["numero_paginas"]) + " páginas</span>", html)
        self.assertNotIn("Edad:", html)
        if self.imported.get("fecha_publicacion"):
            self.assertIn(" de ", builder.publication_date_label(self.imported))
        self.assertNotIn("Los filtros de precio y oferta estarán disponibles", html)
        self.assertNotIn("Precios, ofertas y valoraciones: se mostrarán", html)

    def test_all_26_published_books_have_tagged_destination(self):
        for b in self.books:
            with self.subTest(book=b["id"]):
                url = builder.amazon_destination(b)
                self.assertIsNotNone(url)
                self.assertIn("amazon.es/", url)
                self.assertIn("tag=davidporto-21", url)
                self.assertNotIn("amazon.com/", url)




class CardBylineOneLineTest(unittest.TestCase):
    """David, 21/12: «Molino · 496 págs.» en una sola línea; la editorial larga se recorta con puntos suspensivos."""

    def test_byline_is_one_row_and_the_publisher_takes_the_ellipsis(self):
        css = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')
        sel = 'html.v1 .catalogue-card[data-card="libro"] .catalogue-byline'
        rule = ''.join(r.split('}', 1)[0] for r in css.split(sel + '{')[1:])
        self.assertIn('flex-wrap:nowrap', rule)
        self.assertNotIn('flex-direction:column', rule)
        self.assertNotIn(sel + '>[aria-hidden]{display:none', css)
        publisher = css.split(sel + '>.catalogue-publisher{', 1)[1].split('}', 1)[0]
        self.assertIn('text-overflow:ellipsis', publisher)


if __name__ == "__main__":
    unittest.main()
