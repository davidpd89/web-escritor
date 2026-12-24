"""El mapa del sitio no lista una a una las fichas que crecen con el catálogo (libros, autores, parecidos)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('discoverability', ROOT / 'scripts' / 'check-global-discoverability.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_fichas_por_libro_fuera_del_mapa():
    for ruta in ('/recomendaciones/libros/x-9788412987034/', '/recomendaciones/autores/ana-perez/',
                 '/recomendaciones/parecidos/bloom-no-01-comic-infantil-juvenil-9788413426129/'):
        assert mod.CATALOGUE_ITEM.fullmatch(ruta), ruta


def test_listados_siguen_en_el_mapa():
    for ruta in ('/recomendaciones/', '/recomendaciones/autores/pagina/2/', '/recomendaciones/parecidos/',
                 '/recomendaciones/libros/'):
        assert not mod.CATALOGUE_ITEM.fullmatch(ruta), ruta
