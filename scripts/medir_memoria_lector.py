"""Memoria del lector de Amazon (reading-amazon-audit.py run), antes y después de aligerarlo (26/12/2026).

    python scripts/medir_memoria_lector.py catalogo antes|despues SALIDA.json [--lector RUTA]
    python scripts/medir_memoria_lector.py guardar antes|despues [--lector RUTA]

`catalogo`: lo que el bucle retiene (catálogo, registro publicado, registros locales) y las salidas que salen de ello
(colas de fichas, ISBN sueltos y lotes, autores, audit_book con las fichas ya guardadas), en SALIDA.json para
compararlas entre las dos formas. `guardar`: pico y tiempo de escribir el registro sin navegador. Una forma por
proceso: el pico (peak_pagefile) no se puede poner a cero. Solo lee: copia nada al lector ni toca su estado.
Un proceso a la vez: carga el catálogo.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
LECTOR = Path('C:/GIT/wt-amazon-edge-lector/.local/reading-amazon-audit')


def mb(x):
    return round(x / 2 ** 20)


def memoria():
    m = psutil.Process().memory_info()
    return {'privado_mb': mb(getattr(m, 'private', m.rss)), 'pico_mb': mb(getattr(m, 'peak_pagefile', 0))}


def lector():
    spec = importlib.util.spec_from_file_location('reading_amazon_audit', ROOT / 'scripts/reading-amazon-audit.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_json_antes(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def huella(valor):
    return hashlib.sha256(json.dumps(valor, ensure_ascii=False, sort_keys=True, default=sorted).encode()).hexdigest()


def catalogo(forma, salida, carpeta):
    import amazon_autores
    import amazon_fichas_completas
    import amazon_fichas_planas
    import amazon_isbn_sueltos
    import reading_catalogue_store as store
    audit = lector()
    inicio, t0 = memoria(), time.time()
    if forma == 'antes':
        data = store.from_git(ROOT, 'origin/main')
        vistos = audit.publicados_en_main()
    else:
        data = store.from_git(ROOT, 'origin/main', campos=audit.CAMPOS_BUCLE)
        vistos = audit.resumen_publicado(audit.publicados_en_main())
    carga_s = round(time.time() - t0, 1)
    records = json.loads((carpeta / 'audit.json').read_text(encoding='utf-8'))
    plano = json.loads((carpeta / 'audit-plano.json').read_text(encoding='utf-8'))
    retenido = memoria()
    now = datetime(2026, 12, 26, 12, 0, tzinfo=audit.MADRID)
    hoy = now.date().isoformat()
    regs = amazon_fichas_planas.mas_reciente(vistos, plano, records)
    t0 = time.time()
    cola = audit.due(data, regs, now)
    due_s = round(time.time() - t0, 2)
    libros = data['libros']
    almacen = amazon_fichas_completas.Almacen(LECTOR / 'completas')

    def fetch(url):
        ficha = almacen.leer(url.rstrip('/').rsplit('/', 1)[-1])
        if not ficha:
            raise HTTPError(url, 404, 'sin ficha guardada', {}, None)
        b = ficha['bloque']
        return (f'<html><head><title>{b.get("titulo", "")}</title></head></html>\n'
                f'<script type="application/json" id="edge-extract">{json.dumps(b, ensure_ascii=False)}</script>')
    fichas = [audit.audit_book(b, fetch, hoy) for b in cola[:400]]
    por_firma = amazon_autores.libros_por_firma(libros)
    publicados = {b['isbn13']: b for b in libros if b.get('estado') == 'publicado' and b.get('isbn13')}
    out = {
        'forma': forma, 'carga_s': carga_s, 'due_s': due_s, 'inicio': inicio, 'retenido': retenido, 'final': memoria(),
        'salidas': {
            'due': huella([b['id'] for b in cola]), 'due_n': len(cola),
            'due_planas': huella([b['id'] for b in audit.due(data, amazon_fichas_planas.mas_reciente(vistos, records), now)]),
            'audit_book': huella(fichas),
            'audit_book_ok': sum(1 for f in fichas if f and f.get('estado') == 'ok'),
            'audit_book_por_libro': {b['id']: huella(f) for b, f in zip(cola, fichas)},
            'sueltos': huella(amazon_isbn_sueltos.cola(libros, {}, {}, {}, hoy, amazon_fichas_planas.mas_reciente(vistos, plano, records))),
            'lotes': huella(sorted((i, b.get('fecha_publicacion')) for i, b in publicados.items())),
            'autores': huella({k: {**v, 'isbns': sorted(v['isbns']), 'titulos': sorted(v['titulos'])} for k, v in por_firma.items()}),
            'isbn': huella(sorted({b.get('isbn13') or '' for b in libros})),
            'mostrados': huella([(f or {}).get('mostrados') for f in fichas]),
        },
    }
    Path(salida).write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in out.items() if k != 'salidas'}))


def guardar(forma, carpeta):
    audit = lector()
    plano = json.loads((carpeta / 'audit-plano.json').read_text(encoding='utf-8'))
    antes = memoria()
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / 'audit-plano.json'
        t0 = time.time()
        (write_json_antes if forma == 'antes' else audit.write_json)(ruta, plano)
        segundos = round(time.time() - t0, 2)
        digest = hashlib.sha256(ruta.read_bytes()).hexdigest()
        despues = memoria()
        # El registro real cambia cada 90 s: los mismos bytes se comparan aquí, con la otra forma después del pico.
        otra = Path(tmp) / 'otra.json'
        (audit.write_json if forma == 'antes' else write_json_antes)(otra, plano)
        iguales = otra.read_bytes() == ruta.read_bytes()
    print(json.dumps({'forma': forma, 'segundos': segundos, 'retenido': antes, 'tras_guardar': despues,
                      'pico_extra_mb': despues['pico_mb'] - antes['pico_mb'], 'sha256': digest,
                      'mismos_bytes_que_la_otra_forma': iguales}))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('que', choices=('catalogo', 'guardar'))
    p.add_argument('forma', choices=('antes', 'despues'))
    p.add_argument('salida', nargs='?')
    p.add_argument('--lector', type=Path, default=LECTOR,
                   help='carpeta con audit.json y audit-plano.json (una foto fija para comparar las dos formas)')
    a = p.parse_args(argv)
    falta = 700 if a.que == 'catalogo' else 450  # MB que puede llegar a usar cada medida
    if psutil.virtual_memory().available < falta * 2 ** 20:
        sys.exit(f'Menos de {falta} MB libres: no se mide ahora')
    if a.que == 'catalogo':
        catalogo(a.forma, a.salida or os.devnull, a.lector)
    else:
        guardar(a.forma, a.lector)


if __name__ == '__main__':
    main()
