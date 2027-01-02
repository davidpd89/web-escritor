"""Los enlaces a las guías desde el catálogo salen donde toca y en ningún otro sitio."""
import importlib.util
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
_spec = importlib.util.spec_from_file_location('catalogo_guias', RAIZ / 'scripts' / 'build-reading-catalogue.py')
catalogo = importlib.util.module_from_spec(_spec)
sys.modules['catalogo_guias'] = catalogo
_spec.loader.exec_module(catalogo)


def test_idiomas_solo_por_la_ruta_principal(monkeypatch):
    idiomas = {'gen': ['aprendizaje-y-ensenanza-de-idiomas']}
    novela = {'gen': ['clasicos']}
    for rutas, sale in (([idiomas, novela], True), ([novela, idiomas], False), ([], False)):
        monkeypatch.setattr(catalogo, 'ordered_routes', lambda _b, r=rutas: r)
        assert ('/recursos/aprender-idiomas-leyendo/' in catalogo.guia_de_idiomas({})) is sale


def test_regalos_de_autor_solo_rowling_y_tolkien():
    assert '#harry-potter' in catalogo.regalos_de_mundo(['J. K. Rowling'])
    assert '#tierra-media' in catalogo.regalos_de_mundo(['J. R. R. Tolkien'])
    assert catalogo.regalos_de_mundo(['Brandon Sanderson']) == ''
