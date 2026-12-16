#!/usr/bin/env python3
"""Hook SessionStart de Claude Code: lo que el agente debe saber antes de tocar nada, sin tener que acordarse.

Imprime (Claude Code lo añade al contexto): decisiones vigentes (ADR), lecciones que aún no
tienen control automático, los primeros pendientes y las skills del repo. Corto a propósito: es un índice,
no una memoria. ADR: docs/decisiones/0001-metodo-de-trabajo.md.

    python scripts/agente/inicio.py            # lo mismo que ve el agente al empezar
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MAX_PENDIENTES = 12


def titulo(md):
    for linea in md.read_text(encoding='utf-8').splitlines():
        if linea.startswith('# '):
            return linea[2:].strip()
    return md.stem


def estado_adr(md):
    for linea in md.read_text(encoding='utf-8').splitlines():
        if linea.startswith('Estado:'):
            return linea[len('Estado:'):].strip() or '?'
    return '?'


def decisiones():
    carpeta = RAIZ / 'docs' / 'decisiones'
    return [f'- {md.name}: {titulo(md)} [{estado_adr(md)}]'
            for md in sorted(carpeta.glob('[0-9][0-9][0-9][0-9]-*.md'))] if carpeta.is_dir() else []


def lecciones_manuales():
    try:
        sys.path.insert(0, str(RAIZ / 'scripts' / 'agente'))
        from lecciones import cargar
        datos = cargar()
    except (OSError, ValueError, KeyError, ImportError):
        return ['- (config/lecciones/ no se pudo leer)']
    return [f"- {l['id']}: {l['invariante']}" for l in datos['lecciones'] if l['estado'] == 'revision-manual']


def pendientes():
    """Primeras tareas abiertas de .ci/PENDIENTES.md (fichero local, ignorado por git)."""
    p = RAIZ / '.ci' / 'PENDIENTES.md'
    if not p.exists():
        return []
    abiertas = [l.strip() for l in p.read_text(encoding='utf-8').splitlines() if l.lstrip().startswith('- [ ]')]
    extra = [f'- … y {len(abiertas) - MAX_PENDIENTES} más en .ci/PENDIENTES.md'] if len(abiertas) > MAX_PENDIENTES else []
    return abiertas[:MAX_PENDIENTES] + extra


def skills():
    carpeta = RAIZ / '.claude' / 'skills'
    return sorted(f'/{d.name}' for d in carpeta.iterdir() if (d / 'SKILL.md').exists()) if carpeta.is_dir() else []


def informe():
    partes = ['## Método (docs/decisiones/0001-metodo-de-trabajo.md)',
              'Antes de arreglar: skill /causa-raiz. Antes de cambiar arquitectura: /cambio-arquitectura (rondas GPT + ADR).',
              'Para juntar PR: /integrar-lote. Una lección solo está cerrada si un control automático la detecta '
              '(config/lecciones/<id>.json); guarda.py bloquea las órdenes ya registradas.']
    for cabecera, filas in (('Decisiones (ADR)', decisiones()), ('Lecciones sin control automático', lecciones_manuales()),
                            ('Pendientes abiertos', pendientes()), ('Skills del repo', [', '.join(skills())])):
        if filas and any(filas):
            partes += ['', f'## {cabecera}', *filas]
    return '\n'.join(partes)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    print(informe())
