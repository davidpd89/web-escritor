"""Prueba del enrutador de proveedores con fichas reales del bucle de textos.

Genera bloques con los proveedores gratuitos, los pasa por el MISMO validador que el bucle (reading-texts.py:
cifras y nombres con respaldo, sin copiar 8 palabras, sin valoraciones...) y mide similitud con la sinopsis
editorial y entre fichas con el detector de textos_casi_duplicados. Escribe solo en un directorio temporal.

Uso: python scripts/texto_proveedores_prueba.py --libros 12 --lote 2 [--salida DIR]
     TEXTO_PROVEEDORES=groq python scripts/texto_proveedores_prueba.py ...   (un solo proveedor)
"""
import argparse
import importlib.util
import json
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import texto_proveedores as tp  # noqa: E402
import textos_casi_duplicados as dup  # noqa: E402


def cargar_bucle():
    spec = importlib.util.spec_from_file_location('reading_texts', HERE / 'reading-texts.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--libros', type=int, default=12)
    ap.add_argument('--lote', type=int, default=2)
    ap.add_argument('--salida')
    ap.add_argument('--maximo', type=int, default=3500, help='tokens de salida por peticion')
    a = ap.parse_args(argv)
    rt = cargar_bucle()
    out = Path(a.salida or tempfile.mkdtemp(prefix='texto-prueba-'))
    out.mkdir(parents=True, exist_ok=True)
    data = rt.catalogue_store.load(rt.ROOT / 'data/reading-catalogue.json')
    rt.catalogue.index_categories(data)
    libros = rt.pending(data, out=out / 'textos', state={})
    paso = max(1, len(libros) // a.libros)
    muestra = libros[::paso][:a.libros]  # muestra repartida, no solo los primeros
    payloads = [rt.payload(data, b) for b in muestra]
    lotes = [payloads[i:i + a.lote] for i in range(0, len(payloads), a.lote)]
    con = tp.abrir(out / 'cola.sqlite3')
    for i, lote in enumerate(lotes):
        tp.encolar(con, f'lote{i:03d}', rt.build_prompt(lote))
    t0 = time.time()
    tp.procesar(con, tp.cargar_env(), maximo=a.maximo, espera_max=300)
    total_s = time.time() - t0
    state, por = {}, defaultdict(Counter)
    errores = Counter()
    textos, parejas_sinopsis = [], []
    for i, lote in enumerate(lotes):
        fila = con.execute('SELECT proveedor, respuesta, tokens_salida, segundos, estado FROM trabajos WHERE id=?', (f'lote{i:03d}',)).fetchone()
        prov, resp, toks, seg, estado = fila
        c = por[prov or estado]
        c['lotes'] += 1
        if estado != 'hecho':
            continue
        c['tokens_salida'] += toks or 0
        c['segundos'] += seg or 0
        filas = rt.extract_json(resp)
        if filas is None:
            c['json_invalido'] += 1
            continue
        for p in lote:
            t = next((r for r in filas if isinstance(r, dict) and r.get('id') == p['id']), None)
            blocks, errs = ([], ['sin respuesta']) if t is None else rt.validate_text(p, t)
            c['fichas'] += 1
            c['fichas_validas'] += bool(blocks)
            c['bloques_validos'] += len(blocks)
            for e in errs:
                errores[e.split(':')[-1].strip()[:60] if 'faltan' not in e else 'faltan modulos'] += 1
            for b in blocks:
                textos.append((f"{p['id']}#{b['modulo']}", b['texto']))
                fuente = p['evidencias']['sinopsis_editorial']
                par, _ = dup.parejas_parecidas([('f', fuente), ('b', b['texto'])], umbral=0.0, k=3)
                parejas_sinopsis.append(par[0][2] if par else 0.0)
    entre, comparados = dup.parejas_parecidas(textos, umbral=0.3, k=4)
    res = {
        'libros': len(payloads), 'lotes': len(lotes), 'segundos_totales': round(total_s),
        'proveedores': {k: dict(v) for k, v in por.items()},
        'estado_proveedores': [dict(zip(('nombre', 'limites', 'ok', 'fallos', 'ultimo_error'), r)) for r in
                               con.execute('SELECT nombre, limites, ok, fallos, ultimo_error FROM proveedores')],
        'errores_validador': errores.most_common(8),
        'bloques_validos': len(textos),
        'similitud_con_sinopsis_k3': {'max': max(parejas_sinopsis or [0]), 'media': round(sum(parejas_sinopsis) / max(1, len(parejas_sinopsis)), 3)},
        'parejas_entre_bloques_jaccard>=0.3': len(entre), 'ejemplo': entre[:3],
        'directorio': str(out),
    }
    (out / 'resultado.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'muestras.json').write_text(json.dumps(textos[:12], ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
