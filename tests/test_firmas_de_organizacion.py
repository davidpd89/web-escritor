"""Un sello, una marca o una institución que firma un libro no se declara a Google como persona."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('constructor_firmas', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.mark.parametrize('nombre', ['Susaeta Ediciones', 'Disney', 'DK', 'Departamento de Documentación Iberley', 'Editorial Colex S.L.', 'Equipo Todolibro',
                                    'Fromsoftware Inc', 'Fundación Gustavo Bueno', 'Real Academia Española', 'Playformación SL', 'Varios autores'])
def test_organizaciones(nombre):
    assert m.es_organizacion({'nombre': nombre})


@pytest.mark.parametrize('nombre', ['Flavia Company', 'Julio Company', 'Séneca', 'Apuleyo', 'Quino', 'CLAMP', 'Hyuganatsu', 'Andrea L. Press', 'Homero',
                                    'Editorial', 'Marisa Museo', 'J. S. Sala'])
def test_personas(nombre):
    assert not m.es_organizacion({'nombre': nombre})
