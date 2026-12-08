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
