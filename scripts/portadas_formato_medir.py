"""Cuántos libros tienen portada propia de Kindle o de audiolibro (David, 21/12: la tarjeta la enseña al filtrar).

Solo lee, sin red: el catálogo (`libro.portadas_formato`, lo que ya enseña la web), el registro publicado del lector
(`data/reading-amazon-audit.json`: `portadas_formato` leídas y fichas abiertas que ya eran las de ese formato) y, como
techo, los libros publicados con ASIN de ese formato.

    python scripts/portadas_formato_medir.py [--json]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_amazon_market import FORMAT_COVER_FORMATS, cover_image_id  # noqa: E402


def medir(libros, registro):
    out = {}
    publicados = {b['id']: b for b in libros if b.get('estado') == 'publicado'}
    for fmt in FORMAT_COVER_FORMATS:
        en_web = sum(1 for b in publicados.values() if ((b.get('portadas_formato') or {}).get(fmt) or {}).get('portada_local'))
        con_asin = leidas = propias_registro = 0
        for book_id, rec in registro.items():
            book = publicados.get(book_id)
            asin = (rec.get('amazon') or {}).get(fmt) if book else None
            if not asin:
                continue
            con_asin += 1
            leida = (rec.get('portadas_formato') or {}).get(fmt) or {}
            url = leida.get('url') or (rec.get('portada_amazon') if rec.get('asin') == asin else None)
            if leida or rec.get('asin') == asin:
                leidas += 1
            if url and cover_image_id(url) != cover_image_id(book.get('portada_fuente_url')):
                propias_registro += 1
        out[fmt] = {'en_la_web': en_web, 'leidas_en_registro': leidas, 'distintas_de_la_general': propias_registro,
                    'con_asin_del_formato': con_asin}
    out['publicados'] = len(publicados)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args()
    libros = catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']
    path = ROOT / 'data/reading-amazon-audit.json'
    registro = (json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}).get('libros', {})
    datos = medir(libros, registro)
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
        return
    print(f"Publicados: {datos['publicados']}")
    for fmt in FORMAT_COVER_FORMATS:
        d = datos[fmt]
        print(f"{fmt}: en la web {d['en_la_web']} · leídas {d['leidas_en_registro']} · distintas de la general "
              f"{d['distintas_de_la_general']} · con ASIN del formato {d['con_asin_del_formato']}")


if __name__ == '__main__':
    main()
