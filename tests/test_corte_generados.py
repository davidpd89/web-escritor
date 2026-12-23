#!/usr/bin/env python3
"""Preparación del corte «HTML generado fuera de git» (docs/decisiones/0002-html-generado-fuera-de-git.md).

Tras el corte, el checkout ya no trae fichas, editoriales, sitemap ni orden de páginas: un job que sirve el árbol
para QA sin materializarlo pasaría en vacío (sitio sin fichas) o fallaría por 404. Este test exige que todo workflow
que arranca el servidor de QA (scripts/qa_static_server.py) o empaqueta el sitio materialice antes lo generado con
la acción `materializar`, `construir-como-despliegue` o `arbol_publicado`. Las menciones en comentarios no cuentan.
"""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
# Codex P2 (#2547): también los auditores que recorren todas las páginas públicas del registro.
SIRVE = re.compile(r'qa_static_server\.py|build-public-dist\.py|check-public-time-semantics\.py')
MATERIALIZA = re.compile(r'actions/materializar|actions/construir-como-despliegue|arbol_publicado')


def lineas_utiles(texto: str):
    for linea in texto.splitlines():
        sin_comentario = linea.split('#', 1)[0] if linea.lstrip().startswith('#') else linea
        if sin_comentario.strip():
            yield sin_comentario


def sin_materializar(raiz: Path = RAIZ) -> list[str]:
    malos = []
    for wf in sorted((raiz / '.github' / 'workflows').glob('*.yml')):
        util = '\n'.join(lineas_utiles(wf.read_text(encoding='utf-8')))
        if SIRVE.search(util) and not MATERIALIZA.search(util):
            malos.append(wf.name)
    return malos


def test_detector(tmp_path: Path) -> None:
    tmp = tmp_path
    wfs = tmp / '.github' / 'workflows'
    wfs.mkdir(parents=True)
    (wfs / 'malo.yml').write_text('steps:\n  - run: python scripts/qa_static_server.py --port 4173\n', encoding='utf-8')
    (wfs / 'bueno.yml').write_text('steps:\n  - uses: ./.github/actions/materializar\n'
                                   '  - run: python scripts/qa_static_server.py\n', encoding='utf-8')
    (wfs / 'comentario.yml').write_text('# servible con python scripts/qa_static_server.py\nsteps: []\n',
                                        encoding='utf-8')
    assert sin_materializar(tmp) == ['malo.yml'], sin_materializar(tmp)


def test_workflows_materializan() -> None:
    malos = sin_materializar()
    assert not malos, ('Estos workflows sirven o empaquetan el sitio sin materializar lo generado; tras el corte '
                       f'quedarían sin fichas (ADR 0002): {malos}')


if __name__ == '__main__':
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        test_detector(Path(d))
    test_workflows_materializan()
    print('ok test_corte_generados')
