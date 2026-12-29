"""Las páginas de editoriales dejan leer los desplegables del menú (recomendaciones/menu.json).

28/12 (avisos lote 2349): desde #3337 el JS común pide /recomendaciones/menu.json, pero build-editoriales.py seguía con
`connect-src 'none'` y «Convocatorias browser QA» y «Professional resources QA» caían por «Browser errors» en
/editoriales/. El atlas ya se había arreglado igual (build-atlas-pages.py, CSP_COLECCIONES)."""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('build_editoriales_csp', ROOT / 'scripts/build-editoriales.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_la_politica_deja_pedir_el_menu_al_propio_sitio():
    assert "fetch('/recomendaciones/menu.json')" in (ROOT / 'assets/v1-editorial-interior-v4.js').read_text(encoding='utf-8')
    html = m.page_shell(title='t', description='d', canonical='https://example.org/editoriales/', main_html='<p>x</p>', jsonld={})
    politica = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html).group(1)
    assert "connect-src 'self'" in politica and "connect-src 'none'" not in politica
