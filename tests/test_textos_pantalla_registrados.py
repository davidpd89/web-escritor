"""Una página «del libro a la pantalla» ya publicada no desaparece porque su texto se descarte al construir.

29/12/2026: #3377 empezó a descartar los textos de pantalla escritos enteros sin tildes y dos páginas registradas
(la-fiesta-del-chivo, los-ultimos-dias-de-pompeya) faltaban en el dist: «public-artifact-contract» la bloqueó 4 h.
Un texto nuevo sin tildes puede descartarse (no tiene página); uno con página en el registro tiene que ser publicable."""
import importlib.util
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
import obras_pantalla  # noqa: E402

spec = importlib.util.spec_from_file_location('constructor_pantalla_registro', RAIZ / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

PREFIJO = 'reading-pantalla-'


def registrados():
    registro = json.loads((RAIZ / 'data/content-registry.json').read_text(encoding='utf-8'))
    entradas = registro.get('entries', registro) if isinstance(registro, dict) else registro
    return {e['id'][len(PREFIJO):] for e in entradas if isinstance(e, dict) and str(e.get('id', '')).startswith(PREFIJO)}


def test_textos_con_pagina_registrada_son_publicables():
    textos = obras_pantalla.leer_textos(RAIZ)
    con_pagina = registrados() & set(textos)
    assert con_pagina, 'el registro no tiene páginas de pantalla: ha cambiado su forma'
    descartados = sorted(k for k in con_pagina if m.publishable_screen_text(textos[k], k) is None)
    assert not descartados, f'textos con página publicada que la construcción descarta (ponles las tildes): {descartados}'
