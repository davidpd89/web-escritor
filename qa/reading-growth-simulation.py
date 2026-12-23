"""Simula el catálogo de lectura con más libros y mide lo que crece con él (tiempo de build, páginas, bytes).

Cada carga nocturna añade hasta 1000 libros; antes de llegar a esos tamaños hay que saber qué se rompe: tiempos
cuadráticos en el build, páginas sin paginar que pesan cada vez más o un índice de filtros que ya no cabe en el móvil.

Clona los libros publicados con ids, slugs e ISBN nuevos (válidos y únicos), reutilizando portadas y categorías, y
renderiza todo en memoria con scripts/build-reading-catalogue.py (no escribe nada en el repo). Uso:

    python qa/reading-growth-simulation.py [--extra 1000 2000 ...] [--json salida.json]
    python qa/reading-growth-simulation.py --extra 5000 --materializar   # escribe el catálogo crecido en el árbol

Con --materializar escribe en disco las páginas del último tamaño (solo en un checkout desechable, como el runner):
así la QA de navegador (paginación, filtros, búsqueda) se prueba contra el catálogo del futuro.

Falla si se supera algún presupuesto de PRESUPUESTOS para el tamaño simulado.
"""
import argparse
import copy
import gzip
import importlib.util
import json
import re
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('growth_builder', ROOT / 'scripts/build-reading-catalogue.py')
if spec is None or spec.loader is None:
    raise ImportError('no se puede cargar scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
# Los clones reutilizan la portada de su original (no se generan miles de imágenes); el resto de reglas sigue igual.
_require = builder.require


def _require_sin_portada_duplicada(ok, message, *args, **kwargs):
    """Reenvía todo lo que acepte el require real (libro, regla, otro...): con una firma fija, cada argumento nuevo
    del builder tumbaba la simulación (TypeError por `regla`, 9 noches en rojo hasta el 05/12)."""
    return _require(ok or 'portada duplicada' in message, message, *args, **kwargs)


builder.require = _require_sin_portada_duplicada

# Presupuestos por tamaño (por libro o absolutos). Si un tamaño los rompe, hay que paginar o partir antes de llegar.
PRESUPUESTOS = {
    # Segundos de render por cada 1000 libros. Lineal desde el 15/11: 18,8 / 20,4 / 24,6 s por mil con 4.946 / 5.946 /
    # 9.946 libros en local (antes 40 / 45 / 85, cuadrático). Margen para runners más lentos que el portátil.
    'build_s_por_mil': 40.0,
    # /recomendaciones/ sin hidratar: 96 tarjetas de ~4,8 KB (545 KB el 15/11); no crece con el catálogo, vigila
    # que no se cuele contenido por libro en la primera página.
    'primera_pagina_kb': 600,
    # La mayor página de autor o sello, contando sus continuaciones /pagina/N/ (desde el 23/12 las dos se paginan de
    # CATALOGUE_PAGE_SIZE en CATALOGUE_PAGE_SIZE): debe quedar estable al crecer. Antes medía fichas sin paginar y
    # «Varios autores» (~1100 libros, 1994 KB) la tumbaba con +0.
    'pagina_editorial_kb': 600,
    # recomendaciones/indice-catalogo.json comprimido: lo único que el móvil descarga entero al filtrar
    # (assets/reading-catalogue.js, hydrate); cada /recomendaciones/pagina/N/ se pide solo al pintarla. Sustituye a
    # hidratacion_gzip_mb (la suma de todas las páginas del catálogo), que ya no medía nada que descargue el cliente.
    # Presupuesto: 3,0 MB = algo más del doble de lo medido a +5000 (INDICE_MEDIDO_23_12) y 1,6 veces lo que servía
    # producción el 21/12 (1,9 MB gzip): crece ~0,03 MB por cada mil libros, así que avisa mucho antes de que el filtro
    # deje de caber en un móvil con 3G.
    'indice_gzip_mb': 3.0,
}
# Medido en local el 23/12 con los datos de main: (extra, libros, MB del índice, MB gzip). Con +0 cuadra con la vuelta
# completa del simulador (pagina_editorial_kb = 380, la mayor ya es un sello: recomendaciones/editoriales/colex/).
INDICE_MEDIDO_23_12 = ((0, 26039, 3.83, 1.29), (5000, 30689, 4.51, 1.42))


def isbn13(n):
    stem = '979' + str(n).zfill(9)
    return stem + str(-sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(stem)) % 10)


def crecer(data, extra):
    """Añade `extra` libros clonados de los publicados, con identidad nueva y las mismas categorías."""
    data = copy.deepcopy(data)
    publicados = [b for b in data['libros'] if b.get('estado') == 'publicado']
    cats = {}
    for r in data.get('libro_categorias', []):
        cats.setdefault(r['libro_id'], []).append(r)
    usados = {b.get('isbn13') for b in data['libros']}
    n = 0
    for i in range(extra):
        base = publicados[i % len(publicados)]
        while isbn13(n) in usados:
            n += 1
        nuevo = copy.deepcopy(base)
        isbn = isbn13(n)
        usados.add(isbn)
        n += 1
        sufijo = f'sim-{i}'
        nuevo.update(id=f'{base["id"]}-{sufijo}', slug=f'{base["slug"]}-{sufijo}', isbn13=isbn,
                     titulo=f'{base["titulo"]} ({sufijo})',
                     descripcion_breve=f'{base.get("descripcion_breve", "")} ({sufijo})')
        for campo in ('url_amazon_afiliada', 'amazon_busqueda_isbn', 'asin'):
            nuevo.pop(campo, None)
        data['libros'].append(nuevo)
        data.setdefault('libro_categorias', []).extend({**r, 'libro_id': nuevo['id']} for r in cats.get(base['id'], []))
    return data


def medir(data, materializar=False):
    t = time.perf_counter()
    books, outputs = builder.render_outputs(ROOT, data)
    if materializar:
        for ruta, texto in outputs.items():
            destino = ROOT / ruta
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(texto.encode('utf-8'))
    segundos = time.perf_counter() - t
    hub = {k: v for k, v in outputs.items() if re.fullmatch(r'recomendaciones/(pagina/\d+/)?index\.html', k)}
    sellos = paginas_de_autor_y_sello(outputs)
    peso = lambda s: len(s.encode('utf-8'))  # noqa: E731
    mayor = max(sellos.items(), key=lambda kv: peso(kv[1]), default=('', ''))
    indice = outputs.get(builder.CATALOGUE_INDEX_PATH, '')
    return {
        'libros': len(books),
        'build_s': round(segundos, 1),
        'ficheros': len(outputs),
        'paginas_hub': len(hub),
        'primera_pagina_kb': round(peso(outputs.get('recomendaciones/index.html', '')) / 1024),
        'indice_mb': round(peso(indice) / 2**20, 2),
        'indice_gzip_mb': round(len(gzip.compress(indice.encode('utf-8'), 6)) / 2**20, 2),
        'paginas_editoriales': len(sellos),
        'pagina_editorial_kb': round(peso(mayor[1]) / 1024),
        'pagina_editorial_mayor': mayor[0],
    }


# Fichas de autor y de sello con sus continuaciones; no los índices /autores/pagina/N/ ni /editoriales/pagina/N/.
PAGINA_EDITORIAL = re.compile(r'(?:recomendaciones/)?(?:editoriales|autores)/(?!pagina/)[^/]+/(?:pagina/\d+/)?index\.html')


def paginas_de_autor_y_sello(outputs):
    return {k: v for k, v in outputs.items() if PAGINA_EDITORIAL.fullmatch(k)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extra', type=int, nargs='*', default=[0, 1000])
    parser.add_argument('--json', type=Path)
    parser.add_argument('--materializar', action='store_true', help='escribe en el árbol las páginas del último tamaño')
    args = parser.parse_args()
    data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    filas, fallos = [], []
    for extra in args.extra:
        ultimo = args.materializar and extra == args.extra[-1]
        fila = {'extra': extra, **medir(crecer(data, extra), materializar=ultimo)}
        filas.append(fila)
        print(json.dumps(fila, ensure_ascii=False), flush=True)
        mil = max(fila['libros'], 1) / 1000
        if fila['build_s'] / mil > PRESUPUESTOS['build_s_por_mil']:
            fallos.append(f"+{extra}: build {fila['build_s']} s ({fila['build_s'] / mil:.1f} s por mil libros)")
        for clave in ('primera_pagina_kb', 'pagina_editorial_kb', 'indice_gzip_mb'):
            if fila[clave] > PRESUPUESTOS[clave]:
                fallos.append(f'+{extra}: {clave} = {fila[clave]} > {PRESUPUESTOS[clave]}')
    if args.json:
        args.json.write_text(json.dumps(filas, ensure_ascii=False, indent=1), encoding='utf-8')
    if fallos:
        print('FAIL crecimiento:\n' + '\n'.join(fallos))
        return 1
    print(f'PASS crecimiento hasta +{max(args.extra)} libros dentro de presupuesto')
    return 0


if __name__ == '__main__':
    sys.exit(main())
