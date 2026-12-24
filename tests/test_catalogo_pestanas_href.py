"""Las pestañas de vista del catálogo no apuntan a un ancla inexistente.

Revisión de producción del 24/12: con búsqueda (/recomendaciones/?q=novela) el JS ponía en la pestaña
href="#q=novela&estado=publicados" y Pa11y lo daba como error WCAG 2.4.1 (G1 NoSuchID: enlace a un ancla
que no existe). El estado va en el hash igual, pero con la ruta delante, como ya hace la paginación.
"""
import re
from pathlib import Path

JS = (Path(__file__).resolve().parents[1] / 'assets/reading-catalogue.js').read_text(encoding='utf-8')


def bucle_pestanas():
    m = re.search(r"for \(const a of root\.querySelectorAll\('\[data-catalogue-view\]'\)\) \{(.*?)\n      \}", JS, re.S)
    assert m, 'no se encuentra el bucle que pone el href de las pestañas'
    return m.group(1)


def test_href_de_pestana_lleva_ruta():
    cuerpo = bucle_pestanas()
    assert "routeOf(target)" in cuerpo and "BASE" in cuerpo, cuerpo
    # Prohibido el patrón viejo: href = '#' + hash (solo fragmento).
    assert not re.search(r"href = hash\.size \? '#' \+ hash", cuerpo), cuerpo


def test_paginacion_sigue_con_ruta():
    assert re.search(r"button\.href = \(formatRoutes\[''\] \? routeOf\(v\) : BASE\) \+ \(hash\.size \? '#' \+ hash : ''\)", JS)
