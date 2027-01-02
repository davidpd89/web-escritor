"""Presupuesto de :has() con sujeto <html>/<body> en el CSS publicado.

Un selector como ``html:has(main [data-x]) .card`` obliga al navegador a
revisar el documento entero cada vez que cambia cualquier nodo: en
/convocatorias-escritores/ (6.000 nodos) cada escritura del DOM costaba 128 ms
en un móvil medio y la carga sumaba 505 ms de bloqueo (medido el 25/12/2026 con
scripts/medir-movil.mjs). Se cambió por el atributo fijo <html data-radar-page>.

- radar-convocatorias.css, v1-identity.css y las hojas de MARCAS no pueden
  volver a usarlos.
- El resto del CSS no puede tener más de los que había (trinquete: bájalo al
  quitar alguno, no lo subas).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
# Cuántos quedaban tras quitar los del radar (25/12/2026). Solo puede bajar.
TOPE_HAS_RAIZ = 1  # 31/12: -5 del botón de Telegram, 26-41 % del tiempo de estilo en móvil. 25/12: -105 de v1-identity.css (/autor); -428 de editoriales, noveris, v1-shell, herramientas-index y clubes-samuel

COMENTARIO = re.compile(r"/\*.*?\*/", re.S)
SUJETO_RAIZ = re.compile(r"^\s*(?:html[^\s>+~]*\s+)?(?:html|body)[^\s>+~,]*:has\(")


def selectores(css: str) -> list[str]:
    css = COMENTARIO.sub("", css)
    out: list[str] = []
    for bloque in re.findall(r"([^{}]+)\{", css):
        if bloque.strip().startswith("@"):
            continue
        out.extend(s.strip() for s in bloque.split(","))
    return out


def has_raiz(css: str) -> list[str]:
    return [s for s in selectores(css) if SUJETO_RAIZ.search(s)]


def test_detector_distingue_sujeto():
    assert has_raiz("html.v1:has(dialog:modal){overflow:hidden}")
    assert has_raiz("html.v1 body:has(.x) .y{color:red}")
    assert has_raiz('html.v1[data-a="b"]:has(main#c [data-g]) .card{margin:0}')
    assert not has_raiz(".card:has(img){gap:0}")
    assert not has_raiz("html.v1 .radar-card>p:has([data-radar-source]){display:none}")


def test_radar_sin_has_raiz():
    css = (ASSETS / "radar-convocatorias.css").read_text(encoding="utf-8")
    assert has_raiz(css) == []
    assert "[data-radar-page]" in css


def test_radar_marca_html_estatica():
    builder = (ROOT / "scripts" / "build-radar-opportunities.py").read_text(encoding="utf-8")
    assert '<html lang="es" class="v1" data-radar-page>' in builder
    pagina = ROOT / "convocatorias-escritores" / "index.html"
    if pagina.exists():
        etiqueta = re.search(r"<html\b[^>]*>", pagina.read_text(encoding="utf-8")).group(0)
        assert "data-radar-page" in etiqueta


def test_autor_sin_has_raiz():
    """/autor: html:has(link[rel=canonical]) costaba 18-27 ms por escritura del DOM."""
    css = (ASSETS / "v1-identity.css").read_text(encoding="utf-8")
    assert has_raiz(css) == []
    assert "[data-autor-page]:is(html[data-autor-page])" in css
    etiqueta = re.search(r"<html\b[^>]*>", (ROOT / "autor.html").read_text(encoding="utf-8")).group(0)
    assert "data-autor-page" in etiqueta


# Hoja -> (marca de <html>, páginas con la marca, generador que la escribe o None si la página es estática).
MARCAS = {
    "editoriales.css": [("data-editoriales-page", None, ("scripts/build-editoriales.py", 'html_attrs=" data-editoriales-page"')),
                        ("data-metodologia-page", "metodologia-editorial/index.html", ("scripts/build-editoriales.py", 'html_attrs=" data-metodologia-page"'))],
    "noveris.css": [("data-noveris-page", "universo/noveris/index.html", None)],
    "v1-shell.css": [("data-noveris-page", "universo/noveris/index.html", None)],
    "herramientas-index.css": [("data-herramientas-page", "herramientas/index.html", ("scripts/build-tools-hub.py", '<html lang="es" class="v1" data-herramientas-page>'))],
    "clubes-samuel.css": [("data-clubes-samuel-page", "clubes-de-lectura/samuel-entre-mundos/index.html", None)],
}


def test_familias_sin_has_raiz():
    """editoriales 175+48 ms, Noveris 34+6, herramientas 21, clubes 20 por escritura del DOM (25/12)."""
    for hoja, marcas in MARCAS.items():
        css = (ASSETS / hoja).read_text(encoding="utf-8")
        assert has_raiz(css) == [], hoja
        for marca, pagina, generador in marcas:
            assert re.search(rf"html[^\s{{,]*\[{marca}\]|\[{marca}\]:is\(html", css), (hoja, marca)
            if pagina:
                etiqueta = re.search(r"<html\b[^>]*>", (ROOT / pagina).read_text(encoding="utf-8")).group(0)
                assert marca in etiqueta, (pagina, marca)
            if generador:
                assert generador[1] in (ROOT / generador[0]).read_text(encoding="utf-8"), generador


def test_trinquete_has_raiz():
    total = {
        p.name: len(has_raiz(p.read_text(encoding="utf-8")))
        for p in sorted(ASSETS.glob("*.css"))
        # atlas-base.css es una copia (25/12) de v1-tools, v1-recommendations y reading-catalogue: el Atlas la carga en vez de ellas.
        if not p.name.endswith(".min.css") and p.name != "atlas-base.css"
    }
    suma = sum(total.values())
    peores = sorted(total.items(), key=lambda kv: -kv[1])[:5]
    assert suma <= TOPE_HAS_RAIZ, f"{suma} selectores :has() con sujeto html/body (tope {TOPE_HAS_RAIZ}): {peores}"
