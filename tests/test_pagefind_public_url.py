"""La búsqueda enlaza la URL pública del registro, no la ruta del fichero (10/12).

Pagefind saca la URL del fichero: premios.html salía como /premios.html (redirección) y la auditoría de cobertura
de producción no encontraba /premios. build-pagefind-index.py inyecta `public_url` desde el registro.
"""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("bpi_public_url", ROOT / "scripts" / "build-pagefind-index.py")
bpi = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bpi)

PAGE = "<html><head><title>x</title></head><body>y</body></html>"


def test_pagina_plana_lleva_su_url_publica():
    out = bpi.inject_registry_public_url(PAGE, {"url": "/premios", "sourceFile": "premios.html"})
    assert '<meta data-pagefind-meta="public_url[content]" content="/premios">' in out
    assert out.count("public_url") == 1


def test_sin_entrada_o_con_ancla_no_cambia():
    assert bpi.inject_registry_public_url(PAGE, None) == PAGE
    assert bpi.inject_registry_public_url(PAGE, {"url": "/libros/#saga"}) == PAGE
    assert bpi.inject_registry_public_url(PAGE, {"url": "https://otro.example/x"}) == PAGE


def test_se_escapa_y_no_interpreta_barras():
    out = bpi.inject_registry_public_url(PAGE, {"url": '/a"b/\\1'})
    assert 'content="/a&quot;b/\\1"' in out


def test_lectores_usan_public_url():
    js = (ROOT / "assets" / "assistant.js").read_text(encoding="utf-8")
    assert re.search(r"url:\s*item\.meta\?\.public_url\s*\|\|\s*item\.url", js)
    qa = (ROOT / "qa" / "production-pagefind-coverage.mjs").read_text(encoding="utf-8")
    assert "public_url" in qa
