"""Las letras de la web llegan con la página en todas las que enlazan v1-fonts.css (scripts/precarga_letras.py)."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import precarga_letras as pl  # noqa: E402

HOJA = '<link rel="stylesheet" href="/assets/v1-fonts.css?v=3" />'


def pagina(cabecera: str) -> str:
    return f"<!DOCTYPE html><html><head>{cabecera}</head><body>v1</body></html>"


def test_pone_las_dos_antes_de_la_hoja_y_no_las_repite():
    una = pl.con_precarga(pagina(HOJA))
    for letra in pl.LETRAS:
        assert una.count(f"/{letra}.woff2") == 1
        assert una.index(f"/{letra}.woff2") < una.index("v1-fonts.css")
    assert pl.con_precarga(una) == una


def test_respeta_la_que_ya_esta_y_completa_la_que_falta():
    puesta = '<link rel="preload" as="font" type="font/woff2" href="/assets/fonts/is-normal-400-latin.woff2" crossorigin />'
    assert pl.con_precarga(pagina(puesta + HOJA)).count("is-normal-400-latin") == 1
    assert "mr-normal-400-700-latin" in pl.con_precarga(pagina(puesta + HOJA))


def test_lo_comentado_no_cuenta_y_sin_hoja_no_toca_nada():
    assert pl.con_precarga(pagina(f"<!-- {HOJA} -->")) == pagina(f"<!-- {HOJA} -->")
    falsa = '<!-- <link rel="preload" as="font" href="/assets/fonts/is-normal-400-latin.woff2"> -->'
    nueva = pl.con_precarga(pagina(falsa + HOJA))
    assert nueva.count("is-normal-400-latin") == 2 and nueva.startswith("<!DOCTYPE html><html><head><!--")


def test_aplicar_escribe_el_dist_y_conserva_bytes(tmp_path):
    raro = tmp_path / "a" / "index.html"
    raro.parent.mkdir()
    raro.write_bytes(pagina(HOJA).encode() + b"\r\n\xff")
    (tmp_path / "b.html").write_text(pagina(""), encoding="utf-8")
    assert pl.aplicar(tmp_path) == 1
    assert raro.read_bytes().endswith(b"\r\n\xff")
    assert pl.aplicar(tmp_path) == 0


def test_todas_las_paginas_versionadas_con_la_hoja_la_reciben():
    rutas = subprocess.run(["git", "grep", "-lz", "v1-fonts.css", "--", "*.html"], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", check=True).stdout.split("\0")
    paginas = [r for r in rutas if r and not r.startswith(("tests/", "docs/", "lab/"))]
    assert paginas
    for ruta in paginas:
        html = (ROOT / ruta).read_text(encoding="utf-8")
        if pl.HOJA.search(html):
            nuevo = pl.con_precarga(html)
            assert all(re.search(rf'<link[^>]*/{letra}\.woff2', nuevo) for letra in pl.LETRAS), ruta


def test_el_montaje_la_aplica_antes_de_la_huella():
    montaje = (ROOT / "scripts" / "build-public-dist.py").read_text(encoding="utf-8")
    assert 0 < montaje.index("precarga_letras.aplicar(out_dir)") < montaje.index("huella_assets.aplicar(out_dir)")
