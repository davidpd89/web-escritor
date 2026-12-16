#!/usr/bin/env python3
"""Decide si una PR necesita la auditoria Sitewide Reflow (~60 min).

Regla (conservadora, determinista): la auditoria solo se omite si TODOS los
archivos cambiados pertenecen a un conjunto que no puede alterar los bytes que
sirve el sitio ni el propio QA. Cualquier archivo desconocido => se ejecuta.
Los eventos que no son pull_request (push a main, schedule, dispatch) siempre
ejecutan la auditoria completa.

Salida: `run=true|false` y `reason=...` en $GITHUB_OUTPUT, y un resumen
legible en $GITHUB_STEP_SUMMARY. El job requerido sigue existiendo y termina
en verde con la razon visible; no queda ningun check pendiente.
"""
from __future__ import annotations

import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import git_estado  # noqa: E402  (CI-027: rutas de git leídas con -z)

# Generadores y shell compartido: se mantienen como relevantes (igual que el
# filtro paths historico de push) aunque su salida ya viaje en el diff.
ALWAYS_RELEVANT = (
    "scripts/build-*.py",
    "scripts/site_shell.py",
    ".github/workflows/sitewide-reflow-qa.yml",
    "scripts/ci-select-reflow.py",
    "tests/test-ci-select-reflow.py",
)

# Rutas que no alteran lo que sirve el sitio ni la auditoria de reflow.
SAFE_IGNORE = (
    "*.md",
    ".ci/*",
    "docs/*",
    "tests/*",
    "scripts/*",
    ".github/workflows/*",
    ".github/*.md",
    ".gitignore",
    ".gitattributes",
    # Herramientas de los agentes y QA en Python: ni se sirven ni los ejecuta el reflow (que corre qa/*.mjs, ver el
    # cierre de más abajo). Medido el 16/12: 4 de las últimas 30 PR de trabajadores solo tocaban esto (más
    # config/lecciones.json, que exige la skill causa-raiz en cada fallo) y arrancaban 3 shards de ~13 min.
    "qa/*.py",
    ".claude/*",
    ".agents/*",
    "config/lecciones.json",
    "config/agente.json",
    "config/gpt-modos.json",
    "config/pulso.json",
    "config/ruleset-esperado.json",
    "config/workers-reparto.json",
)


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ".github/workflows/sitewide-reflow-qa.yml"
_QA_REF = re.compile(r"qa/[A-Za-z0-9_./-]+\.mjs")
_IMPORT = re.compile(r"""(?:from|import)\s*\(?\s*['"](\.{1,2}/[^'"]+)['"]""")


def reflow_qa_closure(root: Path = ROOT) -> set[str] | None:
    """Scripts qa/*.mjs que el workflow de reflow ejecuta y todo lo que importan (relativo, transitivo).
    None si no se puede leer el workflow o un import: entonces todo qa/ cuenta como relevante (fail-closed)."""
    try:
        pending = set(_QA_REF.findall((root / WORKFLOW).read_text(encoding="utf-8")))
    except OSError:
        return None
    if not pending:
        return None
    seen: set[str] = set()
    while pending:
        rel = pending.pop()
        if rel in seen:
            continue
        seen.add(rel)
        try:
            text = (root / rel).read_text(encoding="utf-8")
        except OSError:
            return None
        for spec in _IMPORT.findall(text):
            target = os.path.normpath(os.path.join(os.path.dirname(rel), spec)).replace("\\", "/")
            if target.startswith("qa/") and target not in seen:
                pending.add(target)
    return seen


def classify(files: list[str], closure: set[str] | None = ...) -> tuple[bool, str]:
    if not files:
        return True, "sin lista de archivos: se ejecuta por seguridad"
    if closure is ...:
        closure = reflow_qa_closure()
    relevant = []
    for f in files:
        f = f.replace("\\", "/")
        if any(fnmatch.fnmatchcase(f, p) for p in ALWAYS_RELEVANT):
            relevant.append(f)
        elif closure is not None and f.startswith("qa/") and f.endswith(".mjs") and f not in closure:
            continue  # QA de otra suite: ni lo ejecuta ni lo importa el reflow
        elif not any(fnmatch.fnmatchcase(f, p) for p in SAFE_IGNORE):
            relevant.append(f)
    if relevant:
        return True, "afectan al sitio o al QA: " + ", ".join(relevant[:8]) + (" ..." if len(relevant) > 8 else "")
    return False, f"{len(files)} archivo(s) fuera del sitio servido y del QA de reflow (scripts, tests, docs, workflows ajenos)"


# Carpetas que el recorrido de reflow nunca visita (espejo de IGNORE_DIRS en qa/sitewide-reflow-browser.mjs).
NON_PAGE_DIRS = {".git", ".github", "node_modules", "qa-artifacts", "docs", "lab", "_tools", "_reddit", "scripts", "tests"}
MAX_SCOPED_PAGES = 40


def page_route(f: str) -> str | None:
    """Ruta servida de un .html publicado (misma regla que routeFromHtmlPath/normalizeRoute del recorrido), o None."""
    f = f.replace("\\", "/")
    if not f.endswith(".html") or any(s in NON_PAGE_DIRS or s.startswith(".") for s in f.split("/")):
        return None
    if f == "index.html":
        return "/"
    return "/" + (f[: -len("index.html")] if f.endswith("/index.html") else f)


def scope_routes(files: list[str], exists=os.path.exists) -> list[str]:
    """Rutas a recorrer si el PR SOLO toca paginas HTML publicadas; [] = recorrer todo (fail-closed).
    Cualquier otro archivo relevante (CSS, JS, datos, generadores, workflows), un borrado, un renombrado o
    demasiadas paginas => [] porque pueden alterar paginas que no estan en el diff. Se anade la portada como centinela."""
    if not files:
        return []
    routes = []
    for f in files:
        f = f.replace("\\", "/")
        route = page_route(f)
        if any(c.isspace() or c == "," for c in f):
            return []   # QA_ONLY_ROUTES se parte por espacios y comas: esa página no se podría auditar sola
        if route is None:
            if any(fnmatch.fnmatchcase(f, p) for p in ALWAYS_RELEVANT) or not any(fnmatch.fnmatchcase(f, p) for p in SAFE_IGNORE):
                return []
            continue
        if not exists(f):
            return []
        routes.append(route)
    if not routes or len(routes) > MAX_SCOPED_PAGES:
        return []
    return sorted(set(routes) | {"/"})


def changed_files(base: str, head: str) -> list[str]:
    # Tres puntos: lo que aporta la PR, no lo que avanzó main desde que se abrió (mismo criterio que ci_plan).
    return git_estado.nombres(None, "diff", "--name-only", f"{base}...{head}")


def main() -> int:
    event = os.environ.get("EVENT_NAME", "")
    base = os.environ.get("BASE_SHA", "")
    head = os.environ.get("HEAD_SHA", "HEAD")
    if event != "pull_request":
        run, reason = True, f"evento {event or 'desconocido'}: auditoria completa"
    elif not base:
        run, reason = True, "sin SHA base: se ejecuta por seguridad"
    else:
        try:
            run, reason = classify(changed_files(base, head))
        except subprocess.CalledProcessError as exc:
            run, reason = True, f"no se pudo calcular el diff ({exc.returncode}): se ejecuta por seguridad"
    routes = []
    if run and event == "pull_request" and base:
        try:
            routes = scope_routes(changed_files(base, head))
        except subprocess.CalledProcessError:
            routes = []
    if routes:
        reason += f" | alcance acotado a {len(routes)} ruta(s)"
    line = f"run={'true' if run else 'false'}"
    print(line, "|", reason)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            # routes= es lo que el workflow pasa como QA_ONLY_ROUTES; vacío = todas las rutas.
            fh.write(f"{line}\nroutes={','.join(routes)}\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(f"### Sitewide Reflow: {'EJECUTADO' if run else 'OMITIDO (no aplicable)'}\n{reason}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
