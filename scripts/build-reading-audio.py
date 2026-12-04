#!/usr/bin/env python3
"""Genera una narración de la descripción original; nunca descarga capítulos ajenos.

Herramienta editorial opcional: requiere edge-tts en el entorno de generación.
El MP3 versionado se sirve estáticamente; los visitantes no llaman al proveedor.
"""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--book', required=True)
    parser.add_argument('--voice', default='es-ES-ElviraNeural')
    parser.add_argument('--content', choices=['descripcion', 'fragmento'], default='descripcion')
    args=parser.parse_args()
    data=catalogue_store.load(ROOT/'data/reading-catalogue.json')
    book=next(b for b in data['libros'] if b['slug']==args.book)
    if args.content == 'fragmento':
        if book.get('fragmento_uso_autorizado') is not True or not book.get('fragmento_base_uso') or not book.get('fragmento_texto'):
            parser.error('El fragmento requiere texto y autorización explícita para publicarlo y narrarlo')
        text = book['fragmento_texto']
    else:
        if book.get('descripcion_original_confirmada') is not True:
            parser.error('Solo se narra una descripción original confirmada')
        text = book['descripcion_breve']
    digest=hashlib.sha256((args.voice+'|-4%|'+text).encode()).hexdigest()[:12]
    suffix = '-fragmento' if args.content == 'fragmento' else ''
    rel=f'/assets/reading-audio/{book["slug"]}{suffix}-{digest}.mp3'
    target=ROOT/rel.lstrip('/')
    if not target.exists():
        import edge_tts
        target.parent.mkdir(parents=True,exist_ok=True)
        temporary=target.with_suffix('.tmp.mp3')
        try:
            asyncio.run(edge_tts.Communicate(text,args.voice,rate='-4%').save(str(temporary)))
            if temporary.stat().st_size < 1000:
                raise ValueError('Audio vacío')
            temporary.replace(target)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise SystemExit('No se pudo generar el audio con el proveedor. Se mantiene la lectura del navegador y no se publica un MP3 incompleto.')
    reviewpath=ROOT/'data/reading-import-review.json'
    review=json.loads(reviewpath.read_text(encoding='utf-8'))
    item=next(r for r in review['reviews'].values() if r.get('portada_local')==book['portada_local'])
    item['audio_fragmento' if args.content == 'fragmento' else 'audio_descripcion']=rel
    item['audio_voz']='Voz sintética · '+('Elvira (español de España)' if args.voice=='es-ES-ElviraNeural' else args.voice)
    reviewpath.write_text(json.dumps(review,ensure_ascii=False,indent=2)+'\n',encoding='utf-8', newline="\n")
    print(f'Audio generado: {rel} ({target.stat().st_size} bytes)')


if __name__=='__main__':
    main()
