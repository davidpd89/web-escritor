"""El índice de los bots (data/bot-books.json) solo enlaza a fichas que existen (ronda 89, samuel89).

Antes enlazaba a /lecturas/#q=..., una fixture noindex que no se publica (404), y conservaba libros ya retirados.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reading_catalogue_store as catalogue_store  # noqa: E402


def test_enlaces_del_bot_apuntan_a_fichas_publicadas():
    cat = catalogue_store.load(ROOT / "data" / "reading-catalogue.json")
    publicados = {b["id"]: b["slug"] for b in cat["libros"] if b.get("estado") == "publicado"}
    indice = json.loads((ROOT / "data" / "bot-books.json").read_text(encoding="utf-8"))
    for libro in indice["libros"]:
        assert libro["id"] in publicados, f"{libro['id']}: ya no está publicado"
        esperado = f"https://davidportodiaz.com/recomendaciones/libros/{publicados[libro['id']]}/"
        assert libro["web"] == esperado


def test_el_builder_no_enlaza_a_lecturas():
    fuente = (ROOT / "scripts" / "build-bot-index.py").read_text(encoding="utf-8")
    assert "/lecturas/" not in fuente
