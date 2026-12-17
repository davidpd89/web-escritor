"""El builder del índice de los bots no enlaza a /lecturas/ (fixture noindex sin publicar, 404).

El índice ya no se versiona (se genera); que cubra exactamente los publicados lo prueba tests/test_bot_index.py.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_el_builder_no_enlaza_a_lecturas():
    fuente = (ROOT / "scripts" / "build-bot-index.py").read_text(encoding="utf-8")
    assert "/lecturas/" not in fuente
