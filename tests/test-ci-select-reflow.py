#!/usr/bin/env python3
"""Contrato del selector de Sitewide Reflow: omitir solo si es seguro."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("sel", Path(__file__).resolve().parents[1] / "scripts" / "ci-select-reflow.py")
sel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sel)

CASOS = [
    (["scripts/reading_planeta_source.py", "tests/test-reading-planeta-source.py"], False),  # PR #815
    (["README.md", "docs/x.md", ".ci/informe.md"], False),
    (["assets/styles.css"], True),
    (["assets/script.js"], True),
    (["libros/index.html"], True),
    (["data/navigation.json"], True),
    (["sitemap.xml"], True),
    (["scripts/build-sitemap.py"], True),
    (["scripts/site_shell.py"], True),
    (["qa/sitewide-reflow-browser.mjs"], True),
    (["qa/target-size-audit.mjs"], True),  # importado por el recorrido
    (["qa/reading-catalogue-v2-browser.mjs", "scripts/gpt-consulta.mjs"], False),  # PR #2025: QA de otra suite
    (["qa/cspell.json"], True),  # no .mjs: sigue contando
    (["package-lock.json"], True),
    (["scripts/reading_planeta_source.py", "assets/styles.css"], True),  # mixto
    (["archivo-desconocido.bin"], True),
    ([".github/workflows/sitewide-reflow-qa.yml"], True),
    ([".github/workflows/otro.yml"], False),
    (["qa/seo_tecnico_recorrido.py", "qa/feeds-sitemap-jsonld.py"], False),  # QA en Python: el reflow corre qa/*.mjs
    (["config/lecciones/x.json", ".claude/skills/causa-raiz/SKILL.md"], False),  # herramientas de los agentes
    (["config/reading-moods.json"], True),  # config que sí puede alimentar al sitio: sigue contando
    (["config/lecciones/x.json", "assets/styles.css"], True),  # mixto
    ([], True),
]
fallos = 0
for files, esperado in CASOS:
    run, why = sel.classify(files)
    if run != esperado:
        fallos += 1
        print(f"FALLA {files}: run={run} esperado={esperado} ({why})")

# Fail-closed: sin cierre (workflow ilegible) un qa/*.mjs cualquiera vuelve a lanzar el reflow.
if not sel.classify(["qa/reading-catalogue-v2-browser.mjs"], closure=None)[0]:
    fallos += 1
    print("FALLA: sin cierre un qa/*.mjs debe ejecutar el reflow")
cierre = sel.reflow_qa_closure()
for imprescindible in ("qa/sitewide-reflow-browser.mjs", "qa/arbol-publicado.mjs", "qa/target-size-audit.mjs"):
    if not cierre or imprescindible not in cierre:
        fallos += 1
        print(f"FALLA: {imprescindible} fuera del cierre del reflow")
ALCANCE = [
    (["libros/x/index.html"], ["/", "/libros/x/"]),
    (["privacidad.html", "libros/x/index.html"], ["/", "/libros/x/", "/privacidad.html"]),
    (["libros/x/index.html", "assets/styles.css"], []),   # css compartido => todo
    (["libros/x/index.html", "data/navigation.json"], []),  # datos => todo
    (["libros/x/index.html", "scripts/build-sitemap.py"], []),  # generador => todo
    (["libros/x/index.html", "README.md", "tests/a.py"], ["/", "/libros/x/"]),  # ignorables no amplian ni reducen
    (["README.md"], []),
    (["scripts/templates/a.html"], []),
    ([], []),
    (["archivo-desconocido.bin", "libros/x/index.html"], []),
    (["libros/borrada/index.html"], None),  # no existe => todo
    (["españa.html"], ["/", "/españa.html"]),  # tilde sin espacios: alcance concreto
    (["españa con espacio.html"], []),  # QA_ONLY_ROUTES se parte por espacios => todo
    (["a,b.html"], []),  # ... y por comas
]
for files, esperado in ALCANCE:
    got = sel.scope_routes(files, exists=lambda f: "borrada" not in f)
    if esperado is None: esperado = []
    if got != esperado:
        fallos += 1
        print(f"FALLA alcance {files}: {got} esperado={esperado}")
if len(sel.scope_routes([f"a{i}/index.html" for i in range(41)], exists=lambda f: True)) != 0:
    fallos += 1; print("FALLA: >40 paginas debe recorrer todo")
if fallos:
    raise SystemExit(1)
print(f"ok: {len(CASOS)} casos + {len(ALCANCE)} de alcance")
