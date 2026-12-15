#!/usr/bin/env python3
"""Genera una muestra diversa de páginas del catálogo (las que usan reading-catalogue.css) en un directorio.

uso: python qa/css-muestra-catalogo.py <repo> <salida> [--desde-pickle outs.pkl] [--guardar-pickle outs.pkl]
Reconstruye el catálogo entero (render_outputs, ~10 min con 25.000 libros) y elige, de forma voluntariosa, las páginas que
cubren más combinaciones de clases/atributos: hub, páginas 2.., géneros, autores, editoriales, novedades y fichas de libro.
Copia además los JSON de recomendaciones/ que hidratan el hub (índice del catálogo)."""
import argparse, importlib.util, pickle, re, sys, time
from pathlib import Path

TOKEN = re.compile(r'class="([^"]*)"|\b(data-[a-z-]+)(?:="([^"]*)")?')


def firma(html):
    f = set()
    for m in TOKEN.finditer(html):
        if m.group(1) is not None:
            f.update('c:' + c for c in m.group(1).split())
        else:
            f.add('d:' + m.group(2) + '=' + (m.group(3) or '')[:24])
    return f


def elegir(outs, cupo=None):
    cupo = cupo or {'libros': 8, 'autores': 6, 'editoriales': 3, 'generos': 3, 'pagina': 3}
    paginas = {k: v for k, v in outs.items() if k.endswith('.html') and 'reading-catalogue.css' in v}
    elegidas = [k for k in ('recomendaciones/index.html', 'recomendaciones/pagina/2/index.html', 'recomendaciones/autores/index.html',
                            'recomendaciones/editoriales/index.html', 'recomendaciones/generos/index.html',
                            'recomendaciones/novedades-de-la-semana/index.html') if k in paginas]
    cubierto = set()
    for k in elegidas:
        cubierto |= firma(paginas[k])
    for tipo, n in cupo.items():
        firmas = {k: firma(v) for k, v in paginas.items() if k.startswith(f'recomendaciones/{tipo}/') and k.count('/') > 2 and k not in elegidas}
        for _ in range(n):
            if not firmas:
                break
            k, ganancia = max(((k, len(f - cubierto)) for k, f in firmas.items()), key=lambda x: (x[1], x[0]))
            if ganancia == 0:
                break
            elegidas.append(k); cubierto |= firmas.pop(k)
    return elegidas, paginas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('repo'); ap.add_argument('salida')
    ap.add_argument('--desde-pickle'); ap.add_argument('--guardar-pickle')
    a = ap.parse_args()
    repo, out = Path(a.repo).resolve(), Path(a.salida).resolve()
    if a.desde_pickle:
        outs = pickle.load(open(a.desde_pickle, 'rb'))
    else:
        sys.path.insert(0, str(repo / 'scripts'))
        spec = importlib.util.spec_from_file_location('b', repo / 'scripts/build-reading-catalogue.py')
        b = importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
        t = time.time()
        b.HOY = b.dia_del_despliegue(None, {})
        data = b.catalogue_store.load(repo / 'data/reading-catalogue.json')
        _, outs = b.render_outputs(repo, data)
        print(f'render_outputs: {len(outs)} ficheros en {time.time() - t:.0f} s')
        for k, v in outs.items():
            if not k.endswith('.html') and isinstance(v, str) and k.startswith('recomendaciones/') and k.count('/') == 1:
                p = out / k; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(v, encoding='utf-8', newline='\n')
        if a.guardar_pickle:
            pickle.dump({k: v for k, v in outs.items() if k.endswith('.html')}, open(a.guardar_pickle, 'wb'))
    elegidas, paginas = elegir(outs)
    for k in elegidas:
        p = out / k; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(paginas[k], encoding='utf-8', newline='\n')
    print(f'{len(elegidas)} páginas en {out}')
    for k in elegidas: print(' ', k)


if __name__ == '__main__':
    main()
