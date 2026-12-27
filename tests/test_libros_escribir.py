"""Bloque «Libros para escribir mejor» en las herramientas de escritura (encargo de monetización, 27/12/2026).

Comprueba el tag de afiliado, el rel, el nombre de clic de GoatCounter y que cada herramienta de escritura lleva su
bloque debajo de la herramienta (nunca delante), y que las de web y las de lectores no lo llevan.
"""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data" / "libros-para-escribir.json").read_text(encoding="utf-8"))
TAG = "davidporto-21"
REL = "sponsored nofollow noopener noreferrer"
ESCRITURA = {
    "dialogo", "dialogo-convenciones", "personajes", "nombres-personajes", "repeticiones", "legibilidad",
    "manuscrito", "limpiador-manuscritos", "variedad-lexica", "distribucion-pov", "contador-palabras",
    "tiempo-lectura-voz-alta", "metadatos-libro", "kit-prensa-escritores",
}
SIN_BLOQUE = {
    "auditor-web", "auditor-pagina-libro", "json-ld-escritores", "eventos-ics", "que-tipo-de-lector-eres",
    "tarjeta-estoy-leyendo", "entrevista-familiar",
}
BLOQUE_RE = re.compile(r'<section class="tool-next libros-escribir" [^>]*data-libros-escribir="([^"]+)"[\s\S]*?</section>')


def _pagina(slug: str) -> str:
    return (ROOT / "herramientas" / slug / "index.html").read_text(encoding="utf-8")


def test_lista_de_herramientas_del_json():
    assert set(DATA["herramientas"]) == ESCRITURA
    assert DATA["tag"] == TAG
    ids = {libro["id"] for libro in DATA["libros"]}
    for slug, libros in DATA["herramientas"].items():
        assert 5 <= len(libros) <= 6 and len(set(libros)) == len(libros), slug
        assert set(libros) <= ids, slug


def test_libros_completos_y_sin_repetir():
    libros = DATA["libros"]
    assert 6 <= len(libros) <= 25
    asins = [libro["asin"] for libro in libros]
    assert len(asins) == len(set(asins))
    for libro in libros:
        assert re.fullmatch(r"[0-9A-Z]{10}", libro["asin"]), libro
        assert libro["titulo"].strip() and libro["autor"].strip() and 20 < len(libro["frase"]) <= 75, libro


def test_solo_libros_bien_valorados():
    """Remate 2 (27/12): nada con menos de 20 opiniones ni nota por debajo de 4 en Amazon.es; precio siempre a la vista."""
    for libro in DATA["libros"]:
        amazon = libro["amazon"]
        assert amazon["valoraciones"] >= 20 and amazon["nota"] >= 4, libro["id"]
        assert amazon["precio_centimos"] > 0 and amazon["fecha"], libro["id"]


def test_portadas_propias_del_almacen():
    """Remate 27/12: cada libro con la portada del catálogo (almacén), nunca enlazada desde Amazon."""
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    import reading_cover_store as store

    for libro in DATA["libros"]:
        src = libro["portada"]["src"]
        assert src.startswith("/assets/reading-covers/isbn-"), libro["id"]
        assert store.is_stored(src) or (ROOT / src.lstrip("/")).is_file(), libro["id"]
        assert store.is_stored(src.replace(".webp", "-320.webp")) or (ROOT / src.lstrip("/").replace(".webp", "-320.webp")).is_file()


@pytest.mark.parametrize("slug", sorted(ESCRITURA))
def test_cada_herramienta_lleva_su_bloque(slug):
    texto = _pagina(slug)
    bloques = BLOQUE_RE.findall(texto)
    assert bloques == [slug], f"{slug}: {bloques}"
    bloque = BLOQUE_RE.search(texto).group(0)
    enlaces = re.findall(r"<a [^>]*href=\"https://www\.amazon\.es[^>]*>", bloque)
    assert 5 <= len({re.search(r'href="([^"]+)"', e).group(1) for e in enlaces}) <= 6
    assert len(re.findall(r'<li>', bloque)) == len(DATA["herramientas"][slug])
    assert len(re.findall(r'<img class="libros-escribir__img" src="/assets/reading-covers/isbn-', bloque)) == len(DATA["herramientas"][slug])
    assert "amazon" not in " ".join(re.findall(r'<img [^>]*>', bloque)).lower()
    assert bloque.count(">Comprar en Amazon <") == len(DATA["herramientas"][slug])
    # Solo la hoja del bloque, no el CSS del catálogo; y img-src para que el almacén de portadas pueda servirlas.
    assert '<link rel="stylesheet" href="/assets/libros-escribir.css' in texto
    assert "reading-catalogue.css" not in texto and "ficha-libro.css" not in texto
    csp = re.search(r'http-equiv="Content-Security-Policy" content="([^"]*)"', texto).group(1)
    assert re.search(r"(^|;)\s*img-src 'self'", csp), csp
    por_id = {libro["id"]: libro for libro in DATA["libros"]}
    asins = {por_id[i]["asin"] for i in DATA["herramientas"][slug]}
    for enlace in enlaces:
        href = re.search(r'href="([^"]+)"', enlace).group(1)
        assert re.fullmatch(r"https://www\.amazon\.es/dp/([0-9A-Z]{10})\?tag=" + TAG, href), href
        assert href.split("/dp/")[1].split("?")[0] in asins
        assert f'rel="{REL}"' in enlace
        assert f'data-gc="escribir-{slug}"' in enlace
        assert 'target="_blank"' in enlace
    assert 'class="affiliate-disclosure"' in bloque and TAG in bloque
    # Debajo de la herramienta: después del primer formulario o panel y dentro de <main>, antes de la nota de apoyo.
    pos = texto.index(bloque)
    herramienta = min(i for i in (texto.find("<form"), texto.find('class="tool-panel'), texto.find("<textarea")) if i != -1)
    assert herramienta < pos < texto.rindex("</main>")
    if 'class="support-note"' in texto:
        assert pos < texto.index('class="support-note"')


@pytest.mark.parametrize("slug", sorted(SIN_BLOQUE))
def test_herramientas_de_web_y_lectores_sin_bloque(slug):
    texto = _pagina(slug)
    assert "data-libros-escribir" not in texto
    assert "data-gc=\"escribir-" not in texto


def test_generador_al_dia():
    spec = importlib.util.spec_from_file_location("build_libros_escribir", ROOT / "scripts" / "build-libros-escribir.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--check"]) == 0
