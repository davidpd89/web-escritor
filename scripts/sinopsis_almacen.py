"""Sinopsis de los libros publicados que no la tienen, recogidas aparte de la carga (.github/workflows/reading-sinopsis.yml).

25/12/2026: faltaban 22.356 sinopsis y solo se habían pedido 404. La búsqueda iba la última en «Autores pendientes», que
comparte turno con la carga: sin tiempo o cedía. Aquí `recoger` pide la ficha de todostuslibros por ISBN, una por
segundo y las fechas más cercanas primero, y guarda lo que encuentra en `sinopsis.json` de la rama catalogo-estado: no
toca el catálogo ni ocupa el turno. Quien publica (sinopsis_refresh) las coloca de golpe con `aplicar`, sin red.

sinopsis.json: {ISBN: {url, breve, completa}} o, si la fuente no la tiene, {ISBN: 'AAAA-MM-DD'} (no se repite hasta ese día).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogo_estado  # noqa: E402
import sinopsis_google_books as respaldo  # noqa: E402
from reading_sinopsis_corte import detecta_sinopsis_cortada  # noqa: E402
from reading_sinopsis_idioma import detecta_sinopsis_idioma  # noqa: E402
from reading_ttl_source import consulta_ttl, ttl_sinopsis  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NOMBRE = 'sinopsis.json'
REINTENTO_DIAS = 30
GUARDAR_CADA = 40 * 60


def abrir(leer=catalogo_estado.leer):
    crudo = leer(NOMBRE)
    return json.loads(crudo) if crudo else {}


def _campos(texto):
    return {'sinopsis_fuente_url': texto['url'], 'sinopsis_breve': texto['breve'],
            'sinopsis_completa': texto['completa'], 'sinopsis_tipo': 'extracto_editorial'}


def valida(libro, texto):
    """La misma vara que el contrato del catálogo: ni cortada ni en otro idioma."""
    puesto = {**libro, **_campos(texto)}
    return not detecta_sinopsis_cortada(puesto) and not detecta_sinopsis_idioma(puesto)


def aplicar(catalogo, almacen):
    """Coloca en los libros sin sinopsis la que ya está recogida; devuelve cuántas. Sin red."""
    puestas = 0
    for libro in catalogo['libros']:
        texto = almacen.get(libro.get('isbn13'))
        if isinstance(texto, dict) and respaldo.sin_sinopsis(libro) and valida(libro, texto):
            libro.update(_campos(texto))
            puestas += 1
    return puestas


def podar(catalogo, almacen):
    """Fuera del almacén lo que ya está en el catálogo: solo queda lo pendiente de publicar y los intentos fallidos."""
    faltan = {b['isbn13'] for b in catalogo['libros'] if respaldo.sin_sinopsis(b)}
    for isbn in [i for i in almacen if i not in faltan]:
        del almacen[isbn]


def recoger(catalogo, almacen, hoy, *, consulta, guardar, segundos, reloj=time.monotonic):
    """Pide las que faltan hasta agotar `segundos` o hasta que la fuente frene (403/429). Devuelve el recuento."""
    podar(catalogo, almacen)
    esperan = {i: v if isinstance(v, str) else '9999-12-31' for i, v in almacen.items()}
    cola = respaldo.candidatos(catalogo, esperan, hoy)
    cuenta = {'cola': len(cola), 'encontradas': 0, 'sin_sinopsis': 0, 'errores': 0, 'freno': 0}
    inicio = guardado = reloj()
    for libro in cola:
        ahora = reloj()
        if ahora - inicio >= segundos:
            break
        if ahora - guardado >= GUARDAR_CADA:
            guardar(almacen, cuenta)
            guardado = reloj()
        isbn = libro['isbn13']
        try:
            respuesta = consulta(isbn)
        except HTTPError:
            cuenta['freno'] = 1
            break
        if respuesta is None:  # fallo pasajero: vuelve en la próxima pasada
            cuenta['errores'] += 1
            continue
        hallado = respaldo._textos(ttl_sinopsis, respuesta, isbn)
        texto = {'url': hallado[0], 'breve': hallado[1][0], 'completa': hallado[1][1]} if hallado else None
        if texto and valida(libro, texto):
            almacen[isbn] = texto
            cuenta['encontradas'] += 1
        else:
            almacen[isbn] = (hoy + timedelta(days=REINTENTO_DIAS)).isoformat()
            cuenta['sin_sinopsis'] += 1
    guardar(almacen, cuenta)
    return cuenta


def _guardar(almacen, cuenta):
    datos = json.dumps(almacen, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode('utf-8')
    catalogo_estado.escribir(NOMBRE, datos, f'Sinopsis recogidas: {sum(isinstance(v, dict) for v in almacen.values())} por publicar')
    print(f'Sinopsis guardadas: {json.dumps(cuenta)}, {len(datos) // 1024} KB', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--minutos', type=float, default=330)
    args = parser.parse_args()
    import reading_catalogue_store as catalogue_store
    cuenta = recoger(catalogue_store.load(ROOT / 'data/reading-catalogue.json'), abrir(),
                     datetime.now(ZoneInfo('Europe/Madrid')).date(), consulta=consulta_ttl(), guardar=_guardar,
                     segundos=args.minutos * 60)
    if cuenta['cola'] and not cuenta['encontradas'] and not cuenta['sin_sinopsis']:
        sys.exit(f'::error::Ninguna sinopsis pedida de {cuenta["cola"]} que faltan: {json.dumps(cuenta)}')


if __name__ == '__main__':
    main()
