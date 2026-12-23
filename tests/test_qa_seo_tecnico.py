"""El recorrido SEO tecnico (qa/seo_tecnico_recorrido.py) detecta las clases que dice detectar."""
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("requests")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qa"))
import seo_tecnico_recorrido as m  # noqa: E402


CTX = "https://schema.org"
FICHA = "https://davidportodiaz.com/recomendaciones/libros/neuromante-edicion-especial-9788445023914/"
HERMANA = "https://davidportodiaz.com/recomendaciones/libros/neuromante-ciencia-ficcion-9788445021279/"
MIGAS = {"@type": "BreadcrumbList", "itemListElement": [
    {"@type": "ListItem", "position": 1, "name": "Inicio", "item": "https://davidportodiaz.com/"},
    {"@type": "ListItem", "position": 2, "name": "Libros"}]}


def _bloque(d):
    return json.dumps({"@context": CTX, **d})


def _ficha(**book):
    """Ficha con su obra y una edición hermana en workExample, con la forma publicada en producción (#2766)."""
    libro = {"@type": "Book", "@id": FICHA + "#book", "url": FICHA, "name": "Neuromante", "isbn": "9788445023914",
             "author": [{"@type": "Person", "name": "William Gibson"}],
             "exampleOfWork": {"@type": "Book", "@id": "urn:davidportodiaz:obra:w_000021", "name": "Neuromante",
                               "author": [{"@type": "Person", "name": "William Gibson"}],
                               "workExample": [{"@type": "Book", "@id": HERMANA + "#book", "url": HERMANA,
                                                "isbn": "9788445021279", "inLanguage": "es",
                                                "bookFormat": "https://schema.org/Paperback"}]}}
    libro.update(book)
    return _bloque({"@graph": [libro, MIGAS]})


def test_jsonld_valido_no_da_errores():
    ok = _bloque({"@graph": [
        {"@type": "Book", "name": "L", "author": {"@type": "Person", "name": "A"}},
        {"@type": "Person", "name": "A"}, MIGAS]})
    assert m.validar_jsonld([ok]) == []


def test_edicion_en_workexample_sin_name_es_valida():
    """#2766: la edición hermana hereda título y autor de la obra (schema.org y Google); no es jsonld_tipo."""
    assert m.validar_jsonld([_ficha()]) == []


@pytest.mark.parametrize("bloque,clase", [
    ("{no es json", "jsonld_invalido"),
    (_ficha(name=""), "jsonld_tipo"),
    (_ficha(author=[]), "jsonld_tipo"),
    (_bloque({"@type": "Person", "name": "", "url": "https://x/"}), "jsonld_tipo"),
    (_bloque({"@type": "BreadcrumbList", "itemListElement": []}), "jsonld_tipo"),
    (_bloque({"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 2, "name": "x"}]}), "jsonld_tipo"),
])
def test_jsonld_roto_se_detecta(bloque, clase):
    clases = [c for c, _ in m.validar_jsonld([bloque])]
    assert clases and set(clases) == {clase}


@pytest.mark.parametrize("bloque", [_ficha(), _ficha(name=""), _ficha(author=[]), "{roto"])
def test_mismas_reglas_que_la_auditoria(bloque):
    """El recorrido no tiene reglas propias: da exactamente los fallos de scripts/jsonld_reglas.py."""
    assert [d for _, d in m.validar_jsonld([bloque])] == [f"{c}: {d}" for c, d in m.jsonld_reglas.errores_pagina([bloque])]


def test_parser_extrae_cabecera():
    p = m.Pagina()
    p.feed('<title>T</title><meta name="description" content="D"><meta name="robots" content="noindex">'
           '<link rel="canonical" href="/x/"><meta property="og:image" content="/i.jpg">'
           '<script type="application/ld+json">{"@type":"Book","name":"L"}</script><a href="/a/">a</a>')
    assert (p.title, p.meta["description"], p.canonical, p.og["og:image"]) == ("T", "D", "/x/", "/i.jpg")
    assert "noindex" in p.meta["robots"] and len(p.jsonld) == 1 and p.links == ["/a/"]
