"""El build no puede volver a juntar todas las páginas como texto en memoria (29/12: 12,8 GiB de 16)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('build_reading_catalogue_salidas', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def test_salidas_devuelve_lo_guardado_y_ocupa_poco():
    pagina = '<li class="ficha">El niño — «edición»</li>\n' * 2000
    salidas = builder.Salidas({'a/index.html': pagina})
    salidas['b/index.html'] = 'corta'
    salidas.update({'c/index.html': pagina})
    assert dict(salidas.items()) == {'a/index.html': pagina, 'b/index.html': 'corta', 'c/index.html': pagina}
    assert 'a/index.html' in salidas and 'z' not in salidas and len(salidas) == 3
    # Las páginas están en disco (comprimidas), no en memoria.
    assert 0 < salidas._fin < len(pagina) / 5
    assert all(isinstance(donde, tuple) for donde in salidas._donde.values())


def test_salidas_sobrescribe_borra_e_intercala():
    salidas = builder.Salidas()
    salidas['a'] = 'primera'
    salidas['b'] = 'segunda'
    assert salidas['a'] == 'primera'
    salidas['c'] = 'tercera'  # escribir después de leer no pisa lo anterior
    salidas['a'] = 'primera, cambiada y más larga'
    del salidas['b']
    assert dict(salidas.items()) == {'a': 'primera, cambiada y más larga', 'c': 'tercera'}


def test_render_outputs_acumula_en_salidas():
    fuente = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
    cuerpo = fuente.split('def render_outputs(root, data):', 1)[1].split('\ndef main():', 1)[0]
    assert cuerpo.count('outputs = ') == 1
    assert 'outputs = Salidas(' in cuerpo
