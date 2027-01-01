"""«Escenarios y lugares» de la ficha de libro: los sitios reales que buscan y comprueban las IA de los textos.

01/01/2027: data/atlas/libros-lugares.json tenía 17.953 lugares de 9.578 libros, cada uno con su frase propia y su fuente, y
solo los leía el Atlas (65 ciudades con página): en la ficha del libro no salía ninguno.
"""
import html
import json

DATOS = 'data/atlas/libros-lugares.json'
CIUDADES = 'data/atlas/ciudades.json'


def _leer(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def cargar(root, limpia=lambda texto: texto):
    """id → [{nombre, pais, que, url}]. `limpia` (publishable_prose) devuelve None si la frase no se puede publicar; `url`
    solo si la ciudad tiene página en el Atlas."""
    paginas = {(c['nombre'], c['pais']): '/atlas-literario/' + c['slug'] + '/'
               for c in _leer(root / CIUDADES).get('ciudades', []) if c.get('publicada')}
    libros = {}
    for ident, libro in _leer(root / DATOS).get('libros', {}).items():
        filas, vistas = [], set()
        for x in libro.get('lugares', []):
            que = limpia(x.get('que') or '')
            ciudad, pais = x.get('ciudad') or '', x.get('pais') or ''
            if not que or not ciudad or que in vistas:
                continue
            vistas.add(que)
            que = que if que[-1] in '.!?…»)' else que + '.'
            sitio = x.get('sitio') or ''
            nombre = f'{sitio}, {ciudad}' if sitio and ciudad.casefold() not in sitio.casefold() else sitio or ciudad
            filas.append({'nombre': nombre, 'pais': '' if pais == nombre else pais, 'que': que, 'url': paginas.get((ciudad, pais), '')})
        if filas:
            libros[ident] = filas
    return libros


def lista(filas):
    """Los lugares con su frase; el nombre enlaza a la página de la ciudad en el Atlas si la tiene."""
    def rotulo(x):
        nombre = html.escape(x['nombre'])
        nombre = f'<a href="{x["url"]}">{nombre}</a>' if x['url'] else f'<strong>{nombre}</strong>'
        return nombre + (f' ({html.escape(x["pais"])})' if x['pais'] else '')
    return '<ul class="bk-lugares">' + ''.join(f'<li>{rotulo(x)}<p>{html.escape(x["que"])}</p></li>' for x in filas) + '</ul>'


def esquema(filas):
    """contentLocation de schema.org: los lugares que describe la obra, sin repetir."""
    nombres = dict.fromkeys(x['nombre'] + (', ' + x['pais'] if x['pais'] else '') for x in filas)
    return [{'@type': 'Place', 'name': n} for n in nombres]
