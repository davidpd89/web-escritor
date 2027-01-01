"""Limpia restos de ChatGPT (marcas entity, citas, campos internos) de los textos generados de un árbol.

Lo usa la publicación de textos (reading-texts.py, _publish_once) sobre el árbol de main antes de abrir la PR, para
que las marcas no vuelvan en cada tanda; .ci/limpiar-textos-marcado.py es su envoltorio de línea de órdenes.
Sin tocar evidencias, ids ni huellas. Un texto que no se puede limpiar sin riesgo se retira (bloque) o se aparta
(fichero entero de autor o sello).
"""
import importlib.util
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARPETAS = ('reading-texts', 'reading-author-texts', 'reading-publisher-texts', 'reading-screen-texts', 'reading-saga-texts')
_tildes = None


def tildes():
    global _tildes
    if _tildes is None:
        spec = importlib.util.spec_from_file_location('marcado_tildes', Path(__file__).with_name('check-copy-tildes.py'))
        _tildes = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_tildes)
    return _tildes


def reparar(nodo, ruta, cambios):
    """El nodo sin marcas; None si algún texto no tiene arreglo."""
    if isinstance(nodo, str):
        limpio = tildes().clean_generated(nodo)
        if limpio != nodo:
            cambios.append({'campo': ruta, 'antes': nodo, 'despues': limpio})
        return limpio
    if isinstance(nodo, list):
        salida = [reparar(v, f'{ruta}[{i}]', cambios) for i, v in enumerate(nodo)]
        return None if any(v is None and old is not None for v, old in zip(salida, nodo)) else salida
    if isinstance(nodo, dict):
        salida = {k: reparar(v, f'{ruta}.{k}', cambios) for k, v in nodo.items()}
        return None if any(salida[k] is None and nodo[k] is not None for k in salida) else salida
    return nodo


def reparar_texto_libro(registro, cambios):
    bloques = []
    for bloque in registro.get('bloques', []):
        limpio = tildes().clean_generated(bloque['texto'])
        if limpio != bloque['texto']:
            cambios.append({'campo': bloque['modulo'], 'antes': bloque['texto'], 'despues': limpio})
        if limpio is not None:
            bloques.append({**bloque, 'texto': limpio})
    nuevo = {**registro, 'bloques': bloques}
    # La segunda opinión es texto generado, pero no se tocan las etiquetas ni las evidencias.
    if isinstance(registro.get('clasificacion'), dict) and 'motivo' in registro['clasificacion']:
        motivo = reparar(registro['clasificacion']['motivo'], 'clasificacion.motivo', cambios)
        nuevo['clasificacion'] = {**registro['clasificacion'], 'motivo': motivo or ''}
    return nuevo


def limpiar_arbol(raiz=ROOT, aplicar=False, rutas=None):
    """(resumen, hallazgos) de los textos de `raiz`; con aplicar guarda los cambios y borra lo irrecuperable.
    `rutas` (relativas a `raiz`) limita la limpieza a esos ficheros: al publicar, los que cambian."""
    raiz = Path(raiz)
    cuenta, hallazgos = Counter(), []
    for carpeta in CARPETAS:
        ficheros = (raiz / 'data' / carpeta).glob('*.json') if rutas is None else [
            raiz / r for r in rutas if r.startswith(f'data/{carpeta}/') and r.endswith('.json') and (raiz / r).is_file()]
        for ruta in sorted(ficheros):
            registro = json.loads(ruta.read_text(encoding='utf-8'))
            cambios = []
            nuevo = reparar_texto_libro(registro, cambios) if carpeta == 'reading-texts' else reparar(registro, '', cambios)
            if not cambios:
                continue
            cuenta[carpeta + ':ficheros'] += 1
            for cambio in cambios:
                cuenta[carpeta + (':apartados' if cambio['despues'] is None else ':limpiados')] += 1
            hallazgos.append({'fichero': ruta.relative_to(raiz).as_posix(), 'cambios': cambios})
            if aplicar:
                if nuevo is None:
                    hallazgos[-1]['registro_apartado'] = registro
                    ruta.unlink()
                else:
                    ruta.write_bytes((json.dumps(nuevo, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    return dict(cuenta), hallazgos
