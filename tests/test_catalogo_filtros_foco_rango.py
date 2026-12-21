"""Filtros del catálogo (samuel95, ronda 95): foco del teclado y números fuera de rango.

Clase 1: «un re-render que mueve el nodo enfocado deja el foco en <body>». Marcar una casilla de faceta con Espacio la sube
al grupo de «elegidas» (list.prepend) y el navegador quita el foco al nodo movido: el lector de teclado vuelve a empezar la
página. El motor debe devolver el foco al mismo nodo tras reordenar.

Clase 2: «un campo numérico con min/max se lee sin respetarlos». `#precio_min=-5` (enlace compartido o escrito a mano) filtraba
por «Desde -5 €» y dejaba fuera los libros sin precio; un número fuera de rango no es un filtro.

El comportamiento real (foco tras Espacio, URL con precio negativo) lo cubre qa/catalogo-filtros-orden-recorrido.mjs; aquí el
contrato sobre el código fuente para que la CI sin navegador lo vigile.
"""
import re
from pathlib import Path

JS = Path(__file__).resolve().parents[1] / 'assets' / 'reading-catalogue.js'


def problemas(js: str) -> list[str]:
    out = []
    # El reordenado puede llevar las cabeceras de sección intercaladas (#2607: list.prepend(...sequence)).
    m = re.search(r'list\.prepend\(\.\.\.\w+\)', js)
    if not m:
        return ['renderFacets ya no reordena con list.prepend(...lista): revisar este contrato']
    i, marca = m.start(), m.group(0)
    antes, despues = js[max(0, i - 400):i], js[i + len(marca):i + len(marca) + 300]
    if 'document.activeElement' not in antes:
        out.append('renderFacets reordena las casillas sin recordar el elemento con foco')
    if '.focus(' not in despues:
        out.append('renderFacets reordena las casillas sin devolver el foco al elemento que lo tenía')
    fuera = js.find('const outOfRange')
    if fuera < 0 or 'NUMBER_LIMITS' not in js[fuera:fuera + 300]:
        out.append('los campos numéricos no descartan valores fuera de sus límites absolutos')
    if fuera >= 0 and ('rangeUnderflow' in js[fuera:fuera + 300] or 'rangeOverflow' in js[fuera:fuera + 300]):
        # 18/12: el min/max del campo de precio es el rango de los resultados; con él «Hasta 0,01 €» se ignoraba y se veían todos los libros.
        out.append('outOfRange usa el min/max dinámico del campo: un tope bajo el precio mínimo de los resultados no filtraría nada')
    campo = js.find('const fieldValue')
    if campo < 0 or 'outOfRange' not in js[campo:campo + 200]:
        out.append('fieldValue no ignora los números fuera de rango (precio negativo en la URL)')
    ajuste = js.find('const setField')
    if ajuste < 0 or 'outOfRange' not in js[ajuste:ajuste + 300]:
        out.append('setField (restaurar desde la URL) no limpia los números fuera de rango')
    return out


def test_el_catalogo_conserva_el_foco_y_descarta_numeros_fuera_de_rango():
    assert problemas(JS.read_text(encoding='utf-8')) == []


def test_el_contrato_detecta_el_codigo_anterior():
    """El código de antes del arreglo debe incumplirlo (el contrato falla en lo que arregla)."""
    anterior = (
        "const fieldValue = f => f.type === 'checkbox' ? (f.checked ? f.value : '') : f.value.trim();\n"
        "const setField = (f, value) => { if (f.type === 'checkbox') { f.checked = !!value; } else f.value = value; };\n"
        "if (ordered.some((label, i) => list.children[i] !== label)) list.prepend(...ordered);\n"
        "const shown = ordered.filter(label => !label.hidden);\n"
    )
    assert len(problemas(anterior)) == 5


def test_el_contrato_detecta_el_min_max_dinamico():
    codigo = (
        "const outOfRange = f => f.type === 'number' && (f.validity.rangeUnderflow || f.validity.rangeOverflow);\n"
    )
    codigo += 'document.activeElement; list.prepend(...ordered); .focus(\n'
    assert any('dinámico' in p for p in problemas(codigo))
