#!/usr/bin/env python3
"""Contrato de la vía rápida de contenido: misma política que el publicador, fail-closed y red semanal."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)
import importlib.util
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("lane", ROOT / "scripts" / "ci_content_lane.py")
lane = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lane)

EXCLUDED = (
    "carcasa-publica-qa", "cross-engine-smoke", "navigation-roundtrip-audit",
    "public-time-semantics-qa", "sitewide-console-errors-qa", "small-ui-audit",
)
fallos = 0


def falla(msg):
    global fallos
    fallos += 1
    print("FALLA", msg)


def glob_regex(pattern):
    """Glob de GitHub Actions: ** cruza carpetas, * y ? no (igual que scripts/local-ci.py)."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


GLOBS = [glob_regex(g) for g in lane.CONTENT_GLOBS]

# 1. Clasificación.
CASOS = [
    (["recomendaciones/libros/x/index.html", "data/reading-catalogue.json", "pagefind/pagefind-entry.json"], True),
    (["assets/reading-covers/isbn-9788498382372.webp"], True),
    (["assets/reading-covers/coraline.webp"], False),
    ([], False),
    (["assets/reading-catalogue.css"], False),
    (["recomendaciones/libros/x/index.html", "scripts/build-reading-pages.py"], False),
    ([".github/workflows/pa11y-baseline.yml"], False),
    (["index.html"], False),
    (["assets/page-order.generated.js", "recomendaciones/libros/x/index.html"], True),  # derivado de los datos
    (["assets/reading-catalogue.js"], False),
    (["pagefind/pagefind-ui.js", "recomendaciones/libros/x/index.html"], True),
]
for files, esperado in CASOS:
    if lane.is_content(files) != esperado:
        falla(f"is_content({files}) != {esperado}")

# 2. Rutas: índices primero, luego todas las cambiadas de más a menos pesada, sin borradas; demasiadas => full.
sizes = {"recomendaciones/libros/a/index.html": 10, "recomendaciones/libros/b/index.html": 30,
         "recomendaciones/autores/c/index.html": 20}


def size(f):
    if f not in sizes:
        raise FileNotFoundError(f)
    return sizes[f]


got = lane.sample_routes([*sizes, "recomendaciones/libros/borrada/index.html", "recomendaciones/index.html",
                          "data/reading-catalogue.json"], size=size)
esperado = [*lane.HUBS, "/recomendaciones/libros/b/", "/recomendaciones/autores/c/", "/recomendaciones/libros/a/"]
if got != esperado:
    falla(f"sample_routes {got} != {esperado}")
muchas = [f"recomendaciones/libros/l{i}/index.html" for i in range(40)]
if len(lane.sample_routes(muchas, size=lambda f: 1)) != 40 + len(lane.HUBS):
    falla("se auditan todas las páginas cambiadas, sin muestreo")
real_changed, real_routes = lane.cambiados, lane.sample_routes
lane.cambiados = lambda *span: [f"recomendaciones/libros/l{i}/index.html" for i in range(lane.MAX_PAGES + 1)]
lane.sample_routes = lambda files: [*lane.HUBS, *files[:lane.MAX_PAGES]]
try:
    if lane.decide("pull_request", "a", "b", "x")[0] != "content":
        falla("más de MAX_PAGES páginas de contenido van por la vía de contenido, con muestra")
finally:
    lane.cambiados, lane.sample_routes = real_changed, real_routes
# Muestra: tope MAX_PAGES, todos los tipos presentes y la más pesada de cada tipo dentro.
mezcla = {f"recomendaciones/libros/l{i}/index.html": 100 + i for i in range(150)}
mezcla.update({f"recomendaciones/autores/a{i}/index.html": i for i in range(80)})
mezcla["recomendaciones/editoriales/e/index.html"] = 1
mezcla["recomendaciones/pagina/2/index.html"] = 1
muestra = lane.sample_routes(list(mezcla), size=mezcla.__getitem__)[len(lane.HUBS):]
if len(muestra) != lane.MAX_PAGES:
    falla(f"la muestra debe tener MAX_PAGES rutas, tiene {len(muestra)}")
for ruta in ("/recomendaciones/libros/l149/", "/recomendaciones/autores/a79/", "/recomendaciones/editoriales/e/",
             "/recomendaciones/pagina/2/"):
    if ruta not in muestra:
        falla(f"la muestra debe incluir {ruta}")

# 3. Fail-closed.
if lane.decide("push", "", "", "main")[0] != "full":
    falla("push debe ser full")
if lane.decide("workflow_dispatch", "", "", "main")[0] != "full":
    falla("dispatch en main debe ser full")
if lane.diff_range("pull_request", "a", "b", "x") != ("a...b",):
    falla("pull_request debe comparar con tres puntos (lo que aporta el PR)")
if lane.decide("pull_request", "0" * 40, "HEAD", "x")[0] != "full":
    falla("diff imposible debe ser full")
# Sin git real: el runner de python-tests no tiene origin/main (los workflows de la vía sí, por «Historial de commits»).
real_git, lane.git = lane.git, lambda *args: "base\n"
try:
    if lane.diff_range("workflow_dispatch", "", "", "automation/reading-catalogue-textos-2026-11-03-1") != ("base", "HEAD"):
        falla("dispatch en rama del bot debe calcular diff")
finally:
    lane.git = real_git

# 4. Los globs equivalen a la política, sobre todos los ficheros del repo.
tracked = arbol_publicado.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
for f in tracked:
    permitido, cubierto = lane.allowed_path(f), any(rx.match(f) for rx in GLOBS)
    if permitido and not cubierto:
        falla(f"{f} es contenido para el publicador pero ningún glob lo excluye")
    if cubierto and not permitido:
        falla(f"{f} lo excluye un glob pero el publicador no lo admite")
# Las rutas exactas de la política, existan o no: un fichero que el publicador crea por primera vez
# (data/reading-amazon-audit.json, PR #1268) no está en git ls-files hasta que su PR ya ha caído en rojo.
for f in sorted(lane._policy.EXACT):
    if not any(rx.match(f) for rx in GLOBS):
        falla(f"{f} es ruta exacta del publicador pero ningún glob la excluye")

# 5. Cada workflow excluido usa exactamente CONTENT_GLOBS y la auditoría nocturna lo relanza.
weekly = (ROOT / ".github/workflows/weekly-full-audit.yml").read_text(encoding="utf-8")
for name in EXCLUDED:
    text = (ROOT / f".github/workflows/{name}.yml").read_text(encoding="utf-8")
    m = re.search(r"^  pull_request:[ \t]*\n((?:    .*\n|\s*\n)*)", text, re.M)
    if not m:
        # Sin pull_request (ADR 0005): un PR de contenido no puede dispararlo; basta con que lo relance la auditoría.
        if f"{name}.yml" not in weekly:
            falla(f"{name}: no está en weekly-full-audit.yml")
        continue
    block = m.group(1)
    propias = re.findall(r"^      - '([^'!][^']*)'", block, re.M)
    if "paths:" in block and not re.search(r"^      - '!", block, re.M) and "*" not in "".join(propias):
        # Solo sus propios ficheros (ADR 0003): un PR de contenido no puede dispararlo.
        if any(g.match(p) for p in propias for g in GLOBS):
            falla(f"{name}: dispara con contenido generado")
        continue
    if "paths-ignore:" in block:
        lista = re.findall(r"^      - '([^'!][^']*)'", block, re.M)
    else:
        # Forma `paths:` con negaciones: las primeras son CONTENT_GLOBS; después pueden venir exclusiones
        # propias del workflow (p. ej. .github/**, docs/**), que no forman parte del contrato.
        lista = re.findall(r"^      - '!([^']*)'", block, re.M)[: len(lane.CONTENT_GLOBS)]
    if lista != list(lane.CONTENT_GLOBS):
        falla(f"{name}: la exclusión no coincide con CONTENT_GLOBS")
    if f"{name}.yml" not in weekly:
        falla(f"{name}: no está en weekly-full-audit.yml")
if not re.search(r"cron: '\d+ \d+ \* \* \*'", weekly):
    falla("weekly-full-audit.yml: la auditoría completa debe ser diaria (de madrugada)")
for name in ("lighthouse-ci", "pa11y-baseline", "sitewide-reflow-qa", "recommendations-browser-qa"):
    text = (ROOT / f".github/workflows/{name}.yml").read_text(encoding="utf-8")
    # Sin cron diario propio, lo relanza completo la auditoría nocturna.
    if f"{name}.yml" not in weekly and not re.search(r"cron: '\d+ \d+ \* \* \*'", text):
        falla(f"{name}: ni la auditoría nocturna ni un cron propio lo lanzan completo cada día")
    if 'git archive "${BASE_SHA:-origin/main}" scripts' not in text:
        falla(f"{name}: debe decidir la vía con la copia de la rama base")
    if "scripts/ci_content_lane.py" not in text:
        falla(f"{name}: no consulta la vía rápida")

if fallos:
    raise SystemExit(1)
print(f"ok: {len(CASOS)} casos, {len(tracked)} ficheros contra la política, {len(EXCLUDED)} workflows")
