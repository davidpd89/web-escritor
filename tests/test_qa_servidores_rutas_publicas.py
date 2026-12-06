"""Todo servidor local de QA resuelve las URL como Workers, con qa/lib/public-path.mjs (06/12/2026).

Con las canónicas sin `.html` (`/autor`), cada servidor que mapeaba la ruta a fichero por su cuenta devolvía 404
donde producción sirve `autor.html`: seis QA rojas en la #1859 por la misma causa. Un servidor nuevo que no use el
resolutor común repetiría el fallo, así que se exige aquí.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_servidores_qa_usan_resolutor_comun():
    sin_resolutor = []
    for fichero in sorted((ROOT / 'qa').rglob('*.mjs')):
        texto = fichero.read_text(encoding='utf-8')
        if re.search(r'\bcreateServer\s*\(', texto) and 'public-path.mjs' not in texto:
            sin_resolutor.append(fichero.relative_to(ROOT).as_posix())
    assert not sin_resolutor, f'servidores de QA sin qa/lib/public-path.mjs: {sin_resolutor}'


def test_resolutor_python_y_js_misma_semantica():
    js = (ROOT / 'qa' / 'lib' / 'public-path.mjs').read_text(encoding='utf-8')
    assert "'.html'" in js and 'index.html' in js
    import sys
    sys.path.insert(0, str(ROOT / 'scripts'))
    import rutas_publicas
    assert rutas_publicas.fichero_de_ruta(ROOT, '/') == ROOT / 'index.html'
    assert rutas_publicas.fichero_de_ruta(ROOT, '/autor') == ROOT / 'autor.html'
    assert rutas_publicas.fichero_de_ruta(ROOT, '/libros/') == ROOT / 'libros' / 'index.html'
