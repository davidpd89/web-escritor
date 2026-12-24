"""Sin JavaScript el catálogo ofrece salidas rastreables (categoría, autor, editorial, novedades) y todas existen."""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("reading_catalogue_builder", ROOT / "scripts/build-reading-catalogue.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

html = builder.NOSCRIPT_CATALOGO
hrefs = re.findall(r'href="([^"]+)"', html)
assert hrefs == [builder.CATEGORIES_BASE, builder.AUTHORS_BASE, '/recomendaciones/editoriales/', builder.WEEK_URL], hrefs
assert html.startswith('<noscript>') and html.endswith('</noscript>')
assert 'target="_self"' in html  # enlace interno: sin pestaña nueva
# La plantilla de la página de catálogo usa la constante (no una copia que pueda divergir).
source = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
assert source.count('NOSCRIPT_CATALOGO') >= 2
assert 'Los filtros requieren JavaScript.</p></noscript></div></div></section>\'' not in source.split('def catalogue_pager')[0]
print('ok')
