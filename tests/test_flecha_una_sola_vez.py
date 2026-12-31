"""assets/v1-base.css ya pone la flecha tras a.text-action: escribirla también en el texto la duplica (31/12/2026)."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ENLACE = re.compile(r'<a class="[^"]*\btext-action\b[^"]*"[^>]*>[^<]*(?:→|&rarr;)\s*</a>')


def test_ningun_generador_repite_la_flecha():
    malos = [f"{ruta.name}: {m.group(0)[-70:]}"
             for ruta in sorted((RAIZ / "scripts").glob("*.py"))
             for m in ENLACE.finditer(ruta.read_text(encoding="utf-8"))]
    assert not malos, malos


def test_el_estilo_sigue_poniendo_la_flecha():
    css = (RAIZ / "assets/v1-base.css").read_text(encoding="utf-8")
    assert re.search(r'a\.text-action::after[^{]*\{content:"\\2192"', css)
