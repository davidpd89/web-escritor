"""Tras el corte del HTML (ADR 0002) lo generado no viene en el checkout.

Un job que materializa no puede abrir el navegador ni servir el sitio antes de
materializar: /recomendaciones/ daría 404 (rojo «smoke» de #1934, 07/12).
"""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
NAVEGADOR = re.compile(r'qa/[\w-]*(?:browser|smoke|cross-engine)[\w-]*\.mjs|qa_static_server|http\.server|playwright test')


def test_navegador_despues_de_materializar():
    fallos = []
    for f in sorted((ROOT / '.github/workflows').glob('*.yml')):
        wf = yaml.safe_load(f.read_text(encoding='utf-8')) or {}
        for nombre, job in (wf.get('jobs') or {}).items():
            pasos = job.get('steps') or []
            mat = next((i for i, p in enumerate(pasos) if 'actions/materializar' in str(p.get('uses', ''))), None)
            if mat is None:
                continue
            for p in pasos[:mat]:
                m = NAVEGADOR.search(str(p.get('run', '')))
                if m:
                    fallos.append(f'{f.name}:{nombre}: «{p.get("name", "")}» usa {m.group(0)} antes de materializar')
    assert not fallos, '\n'.join(fallos)


QA_LOCAL = re.compile(r'node\s+(qa/(?![\w-]*production)[\w./-]+\.mjs)')
RUTA_GENERADA = re.compile(r'/(?:recomendaciones|editoriales)/')


def test_qa_local_de_paginas_generadas_materializa_antes():
    """navigation-menus servía /recomendaciones/ sin materializar ningún paso: 63 × 404 (#1936, 08/12).

    La clase entera: cualquier qa/*.mjs local (no production-*) que abre páginas generadas necesita
    un paso actions/materializar antes en su job, aunque el job no materialice nada más.
    """
    fallos = []
    for f in sorted((ROOT / '.github/workflows').glob('*.yml')):
        wf = yaml.safe_load(f.read_text(encoding='utf-8')) or {}
        for nombre, job in (wf.get('jobs') or {}).items():
            pasos = job.get('steps') or []
            mat = next((i for i, p in enumerate(pasos) if 'actions/materializar' in str(p.get('uses', ''))), len(pasos))
            for i, p in enumerate(pasos[:mat]):
                for m in QA_LOCAL.finditer(str(p.get('run', ''))):
                    script = ROOT / m.group(1)
                    if script.exists() and RUTA_GENERADA.search(script.read_text(encoding='utf-8')):
                        fallos.append(f'{f.name}:{nombre}: {m.group(1)} abre páginas generadas sin materializar antes')
    assert not fallos, '\n'.join(fallos)


GENERADAS = re.compile(r'localhost[^"]*/(?:recomendaciones|editoriales)/')
LHCI = re.compile(r'lhci collect[^\n]*?--config=\./(lighthouserc[\w-]*\.json)')


def test_lighthouse_de_paginas_generadas_materializa_antes():
    """lighthouse-pro-resources midió /editoriales/ sin materializar: 404 (07/12)."""
    fallos = []
    for f in sorted((ROOT / '.github/workflows').glob('*.yml')):
        wf = yaml.safe_load(f.read_text(encoding='utf-8')) or {}
        for nombre, job in (wf.get('jobs') or {}).items():
            pasos = job.get('steps') or []
            mat = next((i for i, p in enumerate(pasos) if 'actions/materializar' in str(p.get('uses', ''))), len(pasos))
            for i, p in enumerate(pasos):
                m = LHCI.search(str(p.get('run', '')))
                if m and GENERADAS.search((ROOT / m.group(1)).read_text(encoding='utf-8')) and i < mat:
                    fallos.append(f'{f.name}:{nombre}: «{p.get("name", "")}» mide páginas generadas sin materializar antes')
    assert not fallos, '\n'.join(fallos)


PY_SCRIPT = re.compile(r'python3?\s+(?:-\S+\s+)*(scripts/[\w-]+\.py)')
IMPORTA = re.compile(r'^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))', re.M)


def _usa_arbol_publicado(script: Path, vistos=None) -> bool:
    """¿El script (o un módulo de scripts/ que importa, en cadena) usa arbol_publicado?"""
    vistos = vistos if vistos is not None else set()
    if script in vistos or not script.exists():
        return False
    vistos.add(script)
    texto = script.read_text(encoding='utf-8')
    if re.search(r'^\s*(?:import|from)\s+arbol_publicado\b', texto, re.M):
        return True
    for m in IMPORTA.finditer(texto):
        modulo = ROOT / 'scripts' / ((m.group(1) or m.group(2)).split('.')[0] + '.py')
        if _usa_arbol_publicado(modulo, vistos):
            return True
    return False


def test_arbol_publicado_no_materializa_antes_que_la_accion():
    """arbol_publicado.listar materializa entero si falta lo generado (~8 min, sin caché).

    En «Comprobaciones del artefacto» check-asset-versions corría antes de actions/materializar: construía todo
    sin caché y, como el shell reescribe páginas versionadas, la huella cambiaba y la acción volvía a construir
    (otros ~8 min): 16 de los 26 min del job más lento de una PR normal (#1958, 08/12). Cualquier script que liste
    el árbol publicado va después de la acción en su job.
    """
    fallos = []
    for f in sorted((ROOT / '.github/workflows').glob('*.yml')):
        wf = yaml.safe_load(f.read_text(encoding='utf-8')) or {}
        for nombre, job in (wf.get('jobs') or {}).items():
            pasos = job.get('steps') or []
            mat = next((i for i, p in enumerate(pasos) if 'actions/materializar' in str(p.get('uses', ''))), None)
            if mat is None:
                continue
            for p in pasos[:mat]:
                for m in PY_SCRIPT.finditer(str(p.get('run', ''))):
                    if _usa_arbol_publicado(ROOT / m.group(1)):
                        fallos.append(f'{f.name}:{nombre}: «{p.get("name", "")}» ({m.group(1)}) lista el árbol '
                                      'publicado antes de actions/materializar')
    assert not fallos, '\n'.join(fallos)
