"""El mapa del sitio no lista una a una las fichas que crecen con el catálogo (libros, autores, parecidos)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('discoverability', ROOT / 'scripts' / 'check-global-discoverability.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
OFICIOS = [*mod.oficios_libro.OFICIOS.values(), *mod.oficios_libro.PANTALLA.values()]


def test_fichas_por_libro_fuera_del_mapa():
    for ruta in ('/recomendaciones/libros/x-9788412987034/', '/recomendaciones/autores/ana-perez/',
                 '/recomendaciones/parecidos/bloom-no-01-comic-infantil-juvenil-9788413426129/',
                 '/recomendaciones/en-pantalla/dune/', '/recomendaciones/premios/planeta/',
                 *(o['base'] + 'ana-perez/' for o in OFICIOS)):
        assert mod.CATALOGUE_ITEM.fullmatch(ruta), ruta


def test_listados_siguen_en_el_mapa():
    for ruta in ('/recomendaciones/', '/recomendaciones/autores/pagina/2/', '/recomendaciones/parecidos/',
                 '/recomendaciones/libros/', '/recomendaciones/en-pantalla/', '/recomendaciones/premios/',
                 *(o['base'] for o in OFICIOS)):
        assert not mod.CATALOGUE_ITEM.fullmatch(ruta), ruta


def test_el_mapa_enlaza_los_listados_de_personas_y_de_pantalla():
    """El control exige los listados; el generador tiene que ponerlos (30/12: faltaban siete)."""
    catalogo = importlib.util.spec_from_file_location('catalogo', ROOT / 'scripts' / 'build-reading-catalogue.py')
    builder = importlib.util.module_from_spec(catalogo)
    catalogo.loader.exec_module(builder)
    gente = {k: ['alguien'] for k in (*mod.oficios_libro.OFICIOS, *mod.oficios_libro.PANTALLA)}
    builder.oficios = builder.gente_pantalla = lambda data: gente
    con_lista = builder.oficios_con_lista({})
    assert [base for _, _, base in con_lista] == [o['base'] for o in OFICIOS]
    libro = [{'id': 'isbn-1', 'titulo': 'Uno', 'autores': ['Ana'], 'editorial': 'Sello', 'formatos': [], 'tags': []}]
    mapa = builder.render_map('<main></main>', libro, listas=[(rotulo, base) for _, rotulo, base in con_lista])
    for o in OFICIOS:
        assert f'<a href="{o["base"]}">{o["muchos"]}</a>' in mapa
