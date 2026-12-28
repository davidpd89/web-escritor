"""Qué contratos paran un libro y cuáles solo lo dejan marcado (David, 28/12).

En 30 cargas, 8 cayeron y 4 se cancelaron por una tilde, un eslogan en mayúsculas o una ficha de autor de menos: ~39 h
perdidas por fallos que ningún lector habría notado. Desde aquí solo cuenta lo que deja la web inservible: un libro sin
página, el buscador descolocado, una ficha que no valida o contenido para adultos en infantil. Lo demás es leve: el libro
sale igual, queda marcado en data/reading-pendientes.json (con su regla y desde cuándo) y se corrige en las cargas
siguientes, que pasan los reparadores a todo el catálogo; la regla que no tiene reparador abre una issue.

Un contrato nuevo es leve mientras no se apunte aquí: añadir una comprobación no puede tumbar una carga.
"""
from __future__ import annotations

import json
from pathlib import Path

PENDIENTES = 'data/reading-pendientes.json'
SIN_TOLERAR = 'CONTRATOS_SIN_PENDIENTES'  # la carga cuenta también los ya marcados: así sabe cuáles se han corregido

GRAVES = (
    'test_catalogue_index',  # filas del índice descolocadas: los filtros enseñan un libro por otro
    'test_atlas_integration_real_catalogue',  # un libro publicado sin página
    'test_reading_catalogue_schema_smoke',  # datos que el generador y la web no saben leer
    'test_reading_display_title',  # un libro sin título
    'test_reading_taxonomy_children',  # género para adultos en un libro infantil
    'tests/test-reading-generated-book-route-parity.py',  # enlaces a páginas que no existen
    'tests/test-reading-tags-html-escaping.py',  # texto de un libro que se ejecuta como código
    'tests/test-security-published-csp.py',  # la política de seguridad bloquea los scripts de la página
)
REGLAS_GRAVES = ('titulo_vacio',)  # de reparar_en_origen.REGLAS, con el mismo criterio


def es_grave(failure):
    test = failure['test']
    # unittest nombra así un setUpClass que falla: «setUpClass (modulo.Clase)»
    if '(test' in test:
        test = test[test.index('(') + 1:].rstrip(')')
    return any(test == g or test.startswith((g + '.', g + ' ')) for g in GRAVES)


def separar(failures):
    """(los que paran, los que solo se marcan)."""
    return [f for f in failures if es_grave(f)], [f for f in failures if not es_grave(f)]


def pendientes(root):
    """[{libro, regla, motivo, desde}] vigentes; [] si no hay fichero legible."""
    try:
        return json.loads((Path(root) / PENDIENTES).read_text(encoding='utf-8'))['pendientes']
    except (OSError, ValueError, KeyError):
        return []


def marcar(root, leves, data, hoy):
    """Deja en PENDIENTES cada par (libro, regla) de `leves`: lo vigente, no un histórico. Lo ya corregido desaparece y lo
    que sigue conserva su fecha. Devuelve (pendientes, fallos que no nombran ningún libro)."""
    import reading_quarantine
    desde = {(p['libro'], p['regla']): p['desde'] for p in pendientes(root)}
    vistos, sin_libro = {}, []
    for failure in leves:
        nombrados, sueltos = reading_quarantine.split_flagged([failure], data)
        sin_libro += sueltos
        regla = failure.get('regla') or failure['test']
        for libro, motivo in nombrados.items():
            vistos.setdefault((libro, regla), motivo)
    salida = [{'libro': libro, 'regla': regla, 'motivo': motivo, 'desde': desde.get((libro, regla), hoy)}
              for (libro, regla), motivo in sorted(vistos.items())]
    ruta = Path(root) / PENDIENTES
    if salida or ruta.exists():
        texto = json.dumps({'schema_version': 1, 'pendientes': salida}, ensure_ascii=False, indent=1) + '\n'
        if not ruta.exists() or ruta.read_text(encoding='utf-8') != texto:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(texto, encoding='utf-8', newline='\n')
    return salida, sin_libro
