"""El recorrido SEO tecnico (qa/seo_tecnico_recorrido.py) detecta las clases que dice detectar."""
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("requests")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qa"))
import seo_tecnico_recorrido as m  # noqa: E402


def _bloque(d):
    return json.dumps(d)


def test_jsonld_valido_no_da_errores():
    ok = _bloque({"@graph": [
        {"@type": "Book", "name": "L"}, {"@type": "Person", "name": "A"},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Inicio"},
            {"@type": "ListItem", "position": 2, "name": "Libros"}]}]})
    assert m.validar_jsonld([ok]) == []


@pytest.mark.parametrize("bloque,clase", [
    ("{no es json", "jsonld_invalido"),
    (_bloque({"@type": "Book"}), "jsonld_tipo"),
    (_bloque({"@type": "Person", "name": ""}), "jsonld_tipo"),
    (_bloque({"@type": "BreadcrumbList", "itemListElement": []}), "jsonld_tipo"),
    (_bloque({"@type": "BreadcrumbList", "itemListElement": [
        {"position": 2, "name": "x"}]}), "jsonld_tipo"),
])
def test_jsonld_roto_se_detecta(bloque, clase):
    assert [c for c, _ in m.validar_jsonld([bloque])] == [clase]


def test_parser_extrae_cabecera():
    p = m.Pagina()
    p.feed('<title>T</title><meta name="description" content="D"><meta name="robots" content="noindex">'
           '<link rel="canonical" href="/x/"><meta property="og:image" content="/i.jpg">'
           '<script type="application/ld+json">{"@type":"Book","name":"L"}</script><a href="/a/">a</a>')
    assert (p.title, p.meta["description"], p.canonical, p.og["og:image"]) == ("T", "D", "/x/", "/i.jpg")
    assert "noindex" in p.meta["robots"] and len(p.jsonld) == 1 and p.links == ["/a/"]
