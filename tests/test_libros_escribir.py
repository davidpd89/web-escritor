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
BLOQUE_RE = re.compile(r'<section class="tool-next" [^>]*data-libros-escribir="([^"]+)"[\s\S]*?</section>')


def _pagina(slug: str) -> str:
    return (ROOT / "herramientas" / slug / "index.html").read_text(encoding="utf-8")


def test_lista_de_herramientas_del_json():
    assert set(DATA["herramientas"]) == ESCRITURA
    assert DATA["tag"] == TAG


def test_libros_completos_y_sin_repetir():
    libros = DATA["libros"]
    assert 15 <= len(libros) <= 25
    asins = [libro["asin"] for libro in libros]
    assert len(asins) == len(set(asins))
    for libro in libros:
        assert re.fullmatch(r"[0-9A-Z]{10}", libro["asin"]), libro
        assert libro["titulo"].strip() and libro["autor"].strip() and len(libro["frase"]) > 20, libro
        assert libro["herramientas"] and set(libro["herramientas"]) <= ESCRITURA, libro


@pytest.mark.parametrize("slug", sorted(ESCRITURA))
def test_cada_herramienta_lleva_su_bloque(slug):
    texto = _pagina(slug)
    bloques = BLOQUE_RE.findall(texto)
    assert bloques == [slug], f"{slug}: {bloques}"
    bloque = BLOQUE_RE.search(texto).group(0)
    enlaces = re.findall(r"<a [^>]*href=\"https://www\.amazon\.es[^>]*>", bloque)
    assert 3 <= len(enlaces) <= 4
    asins = {libro["asin"] for libro in DATA["libros"] if slug in libro["herramientas"]}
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
