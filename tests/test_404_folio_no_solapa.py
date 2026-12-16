"""El «404» gigante de la página de error no pisa la etiqueta de debajo (ronda 89, samuel89).

Con line-height .72 y la tipografía de respaldo (font-display: optional en la primera visita) la base del numeral
caía sobre «DIRECCIÓN NO ENCONTRADA». El hueco inferior va en la propia regla del folio.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_folio_404_reserva_hueco_inferior():
    css = (ROOT / "assets" / "v1-findability.css").read_text(encoding="utf-8")
    regla = re.search(r'\.findability-folio\{margin:0;([^}]*)\}', css)
    assert regla, "regla base del folio no encontrada"
    hueco = re.search(r'padding-bottom:\.(\d+)em', regla.group(1))
    assert hueco and int(hueco.group(1)) >= 10, "el numeral 404 necesita padding-bottom >= .1em"
