"""Contrato de scripts/minificar_assets.py (t24): qué se minifica, modos y que un fallo para el build."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import minificar_assets as ma  # noqa: E402

HAY_ESBUILD = ma.esbuild_disponible() is None


def _dist(tmp_path: Path) -> Path:
    d = tmp_path / "dist"
    for rel, txt in {
        "script.js": "/*! licencia X */\nvar global1 = 1;\nfunction hola(nombreLargo) { return nombreLargo + global1; }\n",
        "assets/mod.mjs": "import { a } from './b.js?v=3';\nexport const salida = a + 1;\n",
        "assets/b.js": "export const a = 41;\n",
        "assets/x.css": "/* comentario */\n.a {\n  color: red;\n}\n@import url('y.css?v=2');\n",
        "assets/ya.min.js": "var a=1",
        "pagefind/pagefind.js": "var  b = 2;",
        "index.html": "<script src=/script.js?v=1></script>",
    }.items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt, encoding="utf-8")
    return d


def test_candidatos_excluye_pagefind_y_min(tmp_path):
    assert ma.candidatos(_dist(tmp_path)) == ["assets/b.js", "assets/mod.mjs", "assets/x.css", "script.js"]


def test_modo_0_no_toca_nada(tmp_path):
    d = _dist(tmp_path)
    antes = (d / "script.js").read_bytes()
    assert ma.aplicar(d, "0") is None
    assert (d / "script.js").read_bytes() == antes


def test_sin_esbuild_obligatorio_es_error_y_auto_avisa(tmp_path, capsys):
    d = _dist(tmp_path)
    falso = tmp_path / "otro" / "scripts" / "minificar_assets.mjs"  # sin node_modules al lado
    with pytest.raises(ma.MinificarError, match="esbuild"):
        ma.aplicar(d, "1", falso)
    assert ma.aplicar(d, "auto", falso) is None
    assert "omitido" in capsys.readouterr().out


def test_build_llama_a_minificar_antes_de_la_huella():
    src = (ROOT / "scripts" / "build-public-dist.py").read_text(encoding="utf-8")
    assert src.index("minificar_assets.aplicar(out_dir)") < src.index("huella_assets.aplicar(out_dir)")
    assert "MinificarError" in src and "SystemExit" in src


def test_despliegue_exige_minificar():
    wf = (ROOT / ".github" / "workflows" / "deploy-pages.yml").read_text(encoding="utf-8")
    bloque = wf[wf.index("- name: Build public artifact (allowlist-first)"):]
    bloque = bloque[: bloque.index("- name:", 10)]
    assert "MINIFICAR_ASSETS: '1'" in bloque


def test_esbuild_con_version_exacta():
    import json

    pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    ver = pkg["devDependencies"]["esbuild"]
    assert ver[0].isdigit(), ver
    lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
    assert lock["packages"]["node_modules/esbuild"]["version"] == ver


@pytest.mark.skipif(not HAY_ESBUILD, reason="esbuild no instalado (npm ci)")
def test_minifica_conservando_licencia_globales_e_imports(tmp_path):
    d = _dist(tmp_path)
    r = ma.aplicar(d, "1")
    assert r["ficheros"] == 4 and r["despues"] < r["antes"]
    js = (d / "script.js").read_text(encoding="utf-8")
    assert "/*! licencia X */" in js and "global1" in js and "function hola(" in js and "nombreLargo" not in js
    mod = (d / "assets" / "mod.mjs").read_text(encoding="utf-8")
    assert "./b.js?v=3" in mod and "export" in mod and "salida" in mod
    css = (d / "assets" / "x.css").read_text(encoding="utf-8")
    assert "comentario" not in css and "y.css?v=2" in css
    assert (d / "pagefind" / "pagefind.js").read_text(encoding="utf-8") == "var  b = 2;"
    # Determinista: otra pasada sobre una copia nueva da los mismos bytes.
    d2 = _dist(tmp_path / "2")
    ma.aplicar(d2, "1")
    for rel in ma.candidatos(d):
        assert (d / rel).read_bytes() == (d2 / rel).read_bytes(), rel


@pytest.mark.skipif(not HAY_ESBUILD, reason="esbuild no instalado (npm ci)")
def test_error_de_sintaxis_para_con_el_nombre_del_fichero(tmp_path):
    d = _dist(tmp_path)
    (d / "assets" / "roto.js").write_text("function (", encoding="utf-8")
    with pytest.raises(ma.MinificarError, match="roto.js"):
        ma.aplicar(d, "1")
