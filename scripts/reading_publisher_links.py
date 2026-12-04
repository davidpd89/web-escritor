"""Publisher back-links derived exclusively from the public reading catalogue."""
import html
import json
from pathlib import Path

# build-editoriales.py pide los libros de 150 sellos: releer y parsear el catálogo entero en cada uno costaba
# ~0,8 s por ficha (2 min por build; 7 min de la CI de content-indexes, que construye cuatro veces). El índice por
# sello se calcula una vez por catálogo y se invalida si el fichero cambia (ruta, mtime y tamaño).
_INDICE = {}


def _por_sello(path):
    st = path.stat()
    clave = (str(path.resolve()), st.st_mtime_ns, st.st_size)
    if clave not in _INDICE:
        indice = {}
        for b in json.loads(path.read_text(encoding='utf-8'))['libros']:
            if b['estado'] == 'publicado' and b.get('editorial_slug'):
                indice.setdefault(b['editorial_slug'], []).append(b)
        _INDICE.clear()
        _INDICE[clave] = indice
    return _INDICE[clave]


def render_books(publisher_slug, root=None):
    root = Path(root) if root else Path(__file__).resolve().parents[1]
    path = root / 'data/reading-catalogue.json'
    if not path.exists():
        return ''
    books = _por_sello(path).get(publisher_slug, [])
    if not books:
        return ''
    esc = html.escape
    links = ''.join('<li><a href="/recomendaciones/libros/' + esc(b['slug'], quote=True) + '/">' + esc(b['titulo']) + '</a> — ' + esc(', '.join(b['autores'])) + '</li>' for b in books)
    return '<div class="tool-findings-block"><h2>Libros de este sello en el catálogo de lectura</h2><ul class="tool-findings">' + links + '</ul><p><a class="text-action" href="/recomendaciones/">Explorar todos los libros</a></p></div>'
