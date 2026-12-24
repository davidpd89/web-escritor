"""Panel «Filtrar» en el móvil con alto fijo (24/12/2026, aprobado por David).

Clase: «hoja modal pegada abajo con alto según su contenido». Con max-height y sin height, al cambiar desde/hasta o
páginas cambiaba el número de filtros, el panel cambiaba de alto y su borde de arriba saltaba (CLS 0,46-0,65 en
Pixel 7 e iPhone 13). El comportamiento real lo mide qa/panel-filtrar-cls.mjs; aquí el contrato sobre el CSS para la CI
sin navegador.
"""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CSS = (RAIZ / 'assets' / 'reading-catalogue.css').read_text(encoding='utf-8')


def regla_movil_del_panel(css: str) -> str:
    """Cuerpo de la regla del panel dentro de @media(max-width:900px) (la que lo fija abajo)."""
    i = css.index('@media(max-width:900px)')
    m = re.search(r'html\.v1 \.reading-catalogue \.catalogue-refine\{(position:fixed;[^}]*)\}', css[i:])
    assert m, 'no se encuentra la regla móvil de .catalogue-refine con position:fixed'
    return m.group(1)


def test_el_panel_movil_tiene_alto_fijo_con_dvh_y_reserva_vh():
    cuerpo = regla_movil_del_panel(CSS)
    altos = re.findall(r'(?<![-\w])height:([^;]+)', cuerpo)
    assert '86vh' in altos and '86dvh' in altos, altos
    assert altos.index('86vh') < altos.index('86dvh'), 'el vh va antes, como reserva para navegadores sin dvh'


def test_el_panel_movil_va_pegado_abajo_con_scroll_interno_y_zona_segura():
    cuerpo = regla_movil_del_panel(CSS)
    assert 'inset:auto 0 0' in cuerpo
    assert 'overflow:auto' in cuerpo
    assert 'env(safe-area-inset-bottom)' in cuerpo
