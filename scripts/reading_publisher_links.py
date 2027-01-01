"""Publisher back-links derived exclusively from the public reading catalogue."""
import html
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_catalogue_store as catalogue_store  # noqa: E402
import portada_provisional  # noqa: E402
import reading_autopublicado  # noqa: E402
from reading_titles import display_title  # noqa: E402

# build-editoriales.py pide los libros de 150 sellos: releer y parsear el catálogo entero en cada uno costaba
# ~0,8 s por ficha (2 min por build; 7 min de la CI de content-indexes, que construye cuatro veces). El índice por
# sello se calcula una vez por catálogo y se invalida si el fichero cambia (ruta, mtime y tamaño).
_INDICE = {}


def _huella(path):
    """Ruta, mtime y tamaño de lo que se lee: el fichero único o todos los trozos de la carpeta."""
    if catalogue_store.is_sharded(path):
        ficheros = sorted(p for p in catalogue_store.shard_dir(path).rglob('*.json') if p.is_file())
    else:
        ficheros = [path]
    return tuple((str(p.resolve()), p.stat().st_mtime_ns, p.stat().st_size) for p in ficheros)


def _por_sello(path):
    clave = _huella(path)
    if clave not in _INDICE:
        indice = {}
        for b in catalogue_store.load(path)['libros']:
            if portada_provisional.en_la_web(b) and b.get('editorial_slug') and not reading_autopublicado.sin_sello(b):  # solo libros con ficha generada
                indice.setdefault(b['editorial_slug'], []).append(b)
        _INDICE.clear()
        _INDICE[clave] = indice
    return _INDICE[clave]


def render_books(publisher_slug, root=None):
    root = Path(root) if root else Path(__file__).resolve().parents[1]
    path = root / 'data/reading-catalogue.json'
    if not catalogue_store.exists(path):
        return ''
    books = _por_sello(path).get(publisher_slug, [])
    if not books:
        return ''
    esc = html.escape
    # El título como en la ficha y la tarjeta, sin la etiqueta de Amazon («Cartas de Sylvia Plath, Vol IV (1956-1959): 8
    # (Otros mares)»). Repaso de lector 25/12/2026.
    links = ''.join('<li><a href="/recomendaciones/libros/' + esc(b['slug'], quote=True) + '/">' + esc(display_title(b['titulo'])) + '</a> — ' + esc(', '.join(b['autores'])) + '</li>' for b in books)
    return '<div class="tool-findings-block"><h2>Libros de este sello en el catálogo de lectura</h2><ul class="tool-findings">' + links + '</ul><p><a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></p></div>'
