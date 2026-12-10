#!/usr/bin/env python3
"""Contrato de la portada de tres caminos (D4, 12/2026).

index.html reparte la web en tres tarjetas (autor, escritores, lectores) y una fila de enlaces secundarios. El
contrato fija la estructura que la QA de navegador (qa/home-map-interaction.mjs) mide en pantalla: un solo h1,
tres enlaces-tarjeta con su destino y su texto accesible, imágenes con dimensiones (sin saltos de maquetación),
destinos que existen en el repositorio y que no vuelven los bloques retirados (masthead-nav, home-paths,
river-grid, promo-band, boletín y FAQ), ni el ocultado previo al JS que dependía de ellos.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from html_eventos import HTMLParser  # noqa: E402
INDEX = ROOT / "index.html"
CSS = ROOT / "assets" / "home-portal.css"

CARDS = [
    ("autor", "/libros/", "Mis novelas", "assets/images/home/portal-author.webp"),
    ("escritores", "/herramientas/", "Para escritores", "assets/images/home/portal-writers.webp"),
    ("lectores", "/recomendaciones/", "Tu próxima lectura", "assets/images/home/portal-readers.webp"),
]
SECONDARY = ["/autor", "/recomendaciones/test-de-lectura/", "/recomendaciones/emociones/", "/comunidad/"]
RETIRADOS = ['class="masthead-nav', "data-home-paths", 'class="river-grid', 'class="promo-band', 'id="faq"',
             'id="newsletter"', "newsletter-form-home"]


class Portal(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.h1 = 0
        self.ids: set[str] = set()
        self.cards: list[dict] = []
        self.secondary: list[str] = []
        self._in_secondary = False
        self._card: dict | None = None
        self._depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "h1":
            self.h1 += 1
        cls = a.get("class") or ""
        if tag == "a" and "dp-portal-card" in cls.split():
            self._card = {"attrs": a, "imgs": [], "h2": ""}
            self.cards.append(self._card)
        elif self._card is not None and tag == "img":
            self._card["imgs"].append(a)
        elif self._card is not None and tag == "h2":
            self._card["_h2"] = True
        if tag == "nav" and "dp-portal-secondary" in cls.split():
            self._in_secondary = True
        elif self._in_secondary and tag == "a":
            self.secondary.append(a.get("href", ""))

    def handle_endtag(self, tag):
        if tag == "a" and self._card is not None and not self._in_secondary:
            self._card = None
        if tag == "h2" and self._card is not None:
            self._card["_h2"] = False
        if tag == "nav" and self._in_secondary:
            self._in_secondary = False

    def handle_data(self, data):
        if self._card is not None and self._card.get("_h2"):
            self._card["h2"] += data


def destino_existe(href: str) -> bool:
    rel = href.strip("/")
    return any((ROOT / c).exists() for c in (f"{rel}/index.html", f"{rel}.html", rel))


def main() -> None:
    html = INDEX.read_text(encoding="utf-8")
    p = Portal()
    p.feed(html)

    assert p.h1 == 1, f"la portada debe tener un solo h1 (tiene {p.h1})"
    assert 'aria-labelledby="dp-portal-title"' in html and "dp-portal-title" in p.ids, "la sección del portal se titula con su h1"
    assert '/assets/home-portal.css?v=' in html, "index.html no carga assets/home-portal.css"
    assert CSS.exists(), "falta assets/home-portal.css"

    assert len(p.cards) == len(CARDS), f"se esperaban {len(CARDS)} tarjetas, hay {len(p.cards)}"
    for card, (area, href, title, img) in zip(p.cards, CARDS):
        a = card["attrs"]
        assert a.get("data-portal-area") == area, f"orden de tarjetas: {a.get('data-portal-area')} en lugar de {area}"
        assert a.get("href") == href, f"{area}: destino {a.get('href')} (esperado {href})"
        assert card["h2"].strip() == title, f"{area}: título «{card['h2'].strip()}» (esperado «{title}»)"
        for attr in ("aria-labelledby", "aria-describedby"):
            for ref in (a.get(attr) or "").split():
                assert ref in p.ids, f"{area}: {attr} apunta a #{ref}, que no existe"
            assert a.get(attr), f"{area}: falta {attr}"
        assert len(card["imgs"]) == 1, f"{area}: una imagen por tarjeta"
        im = card["imgs"][0]
        assert im.get("src", "").lstrip("/").split("?")[0] == img, f"{area}: imagen {im.get('src')}"
        assert (ROOT / img).exists(), f"{area}: falta {img}"
        assert im.get("width") and im.get("height"), f"{area}: la imagen necesita width/height (CLS)"
        assert "alt" in im, f"{area}: la imagen necesita alt (vacío si es decorativa)"
        assert destino_existe(href) or href == "/recomendaciones/", f"{area}: el destino {href} no existe en el repositorio"

    assert p.secondary == SECONDARY, f"enlaces secundarios: {p.secondary}"
    for href in SECONDARY:
        if not href.startswith("/recomendaciones/"):  # generados: en worktree ligero no están
            assert destino_existe(href), f"el enlace secundario {href} no existe en el repositorio"

    for marca in RETIRADOS:
        assert marca not in html, f"bloque retirado de la portada vuelve a aparecer: {marca}"
    assert 'data-lrb-home="true"' not in html, "con data-lrb-home=true v1-shell montaría el flujo editorial viejo"
    assert not re.search(r"\.river-grid[^{]*\{[^}]*(visibility:\s*hidden|display:\s*none)", html), \
        "queda el ocultado previo al JS de la portada vieja"

    css = CSS.read_text(encoding="utf-8")
    assert ":root.v1:has(.dp-portal)" in css, "sin la regla de fondo, el pie deja una franja blanca bajo el portal"
    print(f"test-home-portal-contract: OK ({len(p.cards)} tarjetas, {len(p.secondary)} enlaces secundarios)")


if __name__ == "__main__":
    main()
