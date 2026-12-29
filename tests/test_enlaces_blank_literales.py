"""Enlaces a otra pestaña escritos literalmente en los generadores.

tests/test-public-link-contracts.py exige rel=noopener (siempre) y rel=noreferrer (hacia
fuera) en todo target=_blank, pero mira el HTML publicado: solo corre en main después de
construir el catálogo. El 29/12 (#3402) entró PREMIOS_FUENTE con rel="noopener" a Wikidata
y main quedó rojo varias pasadas. Este test mira el código fuente: cualquier <a> literal con
href http(s) externo y target="_blank" tiene que cumplir el mismo contrato antes de fusionar.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
PROPIOS = {"davidportodiaz.com", "www.davidportodiaz.com"}
ANCLA = re.compile(r'<a\s[^<>]*?target="_blank"[^<>]*>', re.I)
ATRIB = re.compile(r'\b(href|rel)="([^"{}]*)"', re.I)


def incumplimientos(texto: str) -> list[str]:
    malos = []
    for m in ANCLA.finditer(texto):
        etiqueta = m.group(0)
        attrs = {k.lower(): v for k, v in ATRIB.findall(etiqueta)}
        href = attrs.get("href", "")
        if "rel" not in attrs or not href.startswith(("http://", "https://")):
            continue  # rel o href calculados: los ve el contrato del HTML publicado
        rel = set(attrs["rel"].lower().split())
        fuera = (urlparse(href).hostname or "").lower() not in PROPIOS
        if "noopener" not in rel or (fuera and "noreferrer" not in rel):
            malos.append(etiqueta)
    return malos


def test_detecta_el_caso_de_premios():
    assert incumplimientos('<a href="https://www.wikidata.org/" rel="noopener" target="_blank">W</a>')
    assert not incumplimientos('<a href="https://www.wikidata.org/" rel="noopener noreferrer" target="_blank">W</a>')
    assert not incumplimientos('<a href="https://davidportodiaz.com/x/" rel="noopener" target="_blank">x</a>')


def test_generadores_sin_blank_externo_sin_noreferrer():
    fallos = []
    for ruta in sorted((ROOT / "scripts").rglob("*.py")):
        for etiqueta in incumplimientos(ruta.read_text(encoding="utf-8", errors="replace")):
            fallos.append(f"{ruta.relative_to(ROOT)}: {etiqueta}")
    assert not fallos, "target=_blank sin rel=noopener noreferrer:\n" + "\n".join(fallos)
