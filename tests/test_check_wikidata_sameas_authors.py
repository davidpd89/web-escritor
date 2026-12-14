import importlib.util
import json
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "check_wikidata_sameas", Path(__file__).resolve().parents[1] / "scripts" / "check-wikidata-sameas.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def test_author_qid_accepted_only_on_its_own_verified_page(tmp_path):
    report = tmp_path / "r.json"
    report.write_text(json.dumps({
        "agatha-christie": {"qid": "Q35064", "motivo": "escritor"},
        "homonimo": {"qid": "Q1", "motivo": "ambiguo (2)"},
    }), encoding="utf-8")
    authors = module.verified_authors(report)
    assert authors == {"agatha-christie": "Q35064"}
    own = [(Path("recomendaciones/autores/agatha-christie/index.html"), 38)]
    assert module.author_verified("Q35064", own, authors)
    # Wrong QID for the page, another author's page, a non-author page, or no reference: rejected.
    assert not module.author_verified("Q1212", own, authors)
    assert not module.author_verified("Q35064", [(Path("recomendaciones/autores/otra/index.html"), 1)], authors)
    assert not module.author_verified("Q35064", own + [(Path("recomendaciones/index.html"), 5)], authors)
    assert not module.author_verified("Q35064", [], authors)


def test_missing_report_accepts_nothing(tmp_path):
    assert module.verified_authors(tmp_path / "missing.json") == {}


def test_publisher_qid_accepted_only_on_its_own_confirmed_page(tmp_path):
    report = tmp_path / "p.json"
    report.write_text(json.dumps({"editoriales": {
        "lumen": {"qid": "Q88979926", "confirmado_por": "isbn"},
        "dudosa": {"qid": "Q2", "confirmado_por": "nombre"},
    }}), encoding="utf-8")
    publishers = module.verified_publishers(report)
    assert publishers == {"lumen": "Q88979926"}
    own = [(Path("recomendaciones/editoriales/lumen/index.html"), 39), (Path("editoriales/lumen/index.html"), 55),
           (Path("recomendaciones/editoriales/lumen/pagina/2/index.html"), 39)]
    assert module.publisher_verified("Q88979926", own, publishers)
    assert not module.publisher_verified("Q1212", own, publishers)
    assert not module.publisher_verified("Q88979926", [(Path("recomendaciones/editoriales/otra/index.html"), 1)], publishers)
    assert not module.publisher_verified("Q88979926", own + [(Path("recomendaciones/index.html"), 5)], publishers)
    assert not module.publisher_verified("Q2", [(Path("recomendaciones/editoriales/dudosa/index.html"), 1)], publishers)
    assert not module.publisher_verified("Q88979926", [], publishers)


def test_missing_publisher_report_accepts_nothing(tmp_path):
    assert module.verified_publishers(tmp_path / "missing.json") == {}
