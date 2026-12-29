"""El índice del buscador no vuelve a tragarse las tarjetas de otros libros ni publica su manifiesto interno."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def cargar(nombre):
    spec = importlib.util.spec_from_file_location(nombre.replace('-', '_') + '_solo_propio', ROOT / f'scripts/{nombre}.py')
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_los_relacionados_no_se_indexan():
    selectores = cargar('build-pagefind-index').EXCLUDE_SELECTORS.split(', ')
    assert {'.catalogue-related', '.catalogue-community__panel', '.catalogue-formats'} <= set(selectores)


def test_el_manifiesto_del_buscador_no_se_publica():
    dist = cargar('build-public-dist')
    assert dist.forbidden_reason('pagefind/eligible-manifest.json')
    assert dist.forbidden_reason('pagefind/pagefind.js') is None
