#!/usr/bin/env python3
"""Generate a release-readiness evidence report for pre-main human review.

This script does not deploy and does not merge. It runs the required checks,
captures PASS/FAIL results, records repository HEAD metadata, verifies key
routes from sitemap.xml, and writes a Markdown evidence report.
"""
from __future__ import annotations

import argparse
import datetime as dt
import shlex
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sitemap_urls  # noqa: E402  (lector único: sigue el índice de sitemaps)
import rutas_publicas  # noqa: E402  (fichero <-> URL pública, única)

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://davidportodiaz.com"

CHECKS = [
    ("CI parity: content indexes", "python scripts/check-local-assets.py"),
    ("CI parity: hrefs", "python scripts/check-hrefs.py"),
    ("CI parity: internal graph", "python scripts/check-internal-graph.py"),
    ("CI parity: navigation coverage", "python scripts/check-navigation-coverage.py"),
    ("CI parity: Atlas pages", "python scripts/build-atlas-pages.py --data data/atlas/catalogue.json --root . --check"),
    ("CI parity: Atlas release contract", "python scripts/check_atlas_release_contract.py --root . --manifest data/atlas-routes-manifest.json"),
    ("CI parity: heading structure", "python scripts/check-heading-structure.py"),
    ("CI parity: public document/form contract", "python scripts/check-public-document-form-contract.py"),
    ("CI parity: jsonld absolute URLs", "python scripts/check-jsonld-absolute-urls.py"),
    ("CI parity: canonical entity IDs", "python scripts/check-canonical-entity-ids.py"),
    ("CI parity: Wikidata sameAs known-good", "python scripts/check-wikidata-sameas.py"),
    ("CI parity: editorial facts", "python scripts/check-editorial-facts.py"),
    ("CI parity: recommendations evidence", "python scripts/check-recommendations-evidence.py --check"),
    ("CI parity: Noveris editorial quarantine", "python scripts/check-noveris-magic-quarantine.py --check"),
    ("CI parity: public time semantics", "python scripts/check-public-time-semantics.py"),
    ("CI parity: article date and review lifecycle", "python scripts/check-article-dates.py --check"),
    ("CI parity: global discoverability", "python scripts/check-global-discoverability.py"),
    ("CI parity: AVIF/WebP format ladder", "python scripts/check-image-format-ladder.py --check"),
    ("CI parity: professional writer resources", "python scripts/check-professional-resources.py"),
    ("CI parity: AI discoverability", "python scripts/check-ai-discoverability.py"),
    ("CI parity: social cards strict", "python scripts/check-social-cards.py --strict"),
    ("CI parity: copy tildes", "python scripts/check-copy-tildes.py"),
    ("CI parity: head icon normalization", "python scripts/check-head-icons.py --check"),
    ("CI parity: head icon normalizer regression", "python tests/test-head-icon-normalizer.py"),
    ("CI parity: interaction a11y anti-patterns", "python scripts/check-interaction-a11y-contracts.py"),
    ("CI parity: radar clock projection", "python scripts/check-radar-clock-current.py"),
    ("Authority: machine-readable contract", "python tests/test-machine-authority.py"),
    ("Builder parity: editoriales", "python tests/test-editoriales-builder-parity-v1.py"),
    ("Builder parity: convocatorias", "python tests/test-radar-builder-parity-v1.py"),
    ("Newsletter: client contract", "node tests/test-newsletter-client-contract.mjs"),
    ("Newsletter: worker contract", "node qa/newsletter-worker-contract.mjs"),
    ("Newsletter: staging gate", "node tests/test-staging-newsletter-disable.mjs"),
    ("Social card regression guard", "python tests/test-social-card-article-specific.py"),
    ("Smoke: sample build parity", "python tests/test-manecillas-sample-build.py"),
    ("Smoke: radar freshness real clock", "python tests/test-radar-freshness-real-clock.py"),
    ("Smoke: ICS RFC5545 roundtrip", "python tests/test-ics-roundtrip-independent-parser.py"),
    ("Smoke: SEO & discoverability sitewide", "node tests/test-seo-discoverability-smoke.mjs"),
    ("SEO: meta quality & collision prevention", "python scripts/check-seo-meta-quality.py"),
    ("SEO: meta quality mutation tests", "python tests/test-seo-meta-quality.py"),
    ("DOM: integrity & ARIA resolution", "python scripts/check-dom-integrity.py"),
    ("DOM: integrity mutation tests", "python tests/test-dom-integrity.py"),
    ("Supply chain: baseline & zero prod vulns", "python tests/test-npm-supply-chain-baseline.py"),
]

ROUTE_CHECKS = [
    ("/", "sitemap"),
    ("/las-manecillas-del-recuerdo/", "sitemap"),
    ("/libros/samuel-entre-mundos/", "sitemap"),
    ("/autor.html", "sitemap"),
    ("/cuaderno/", "sitemap"),
    ("/herramientas/", "sitemap"),
    ("/recomendaciones/", "sitemap"),
    ("/editoriales/", "sitemap"),
    ("/prensa.html", "sitemap"),
    ("/eventos.html", "sitemap"),
    ("/asistente/", "file"),
    ("/privacidad.html", "file"),
    ("/aviso-legal.html", "file"),
    ("/sitemap.xml", "file"),
    ("/llms.txt", "file"),
    ("/robots.txt", "file"),
]


def run(cmd: str) -> tuple[int, str]:
    # PATH may still point at another workspace's venv in a multi-root editor.
    # These are fixed repository commands, not shell expressions.
    args = shlex.split(cmd)
    if args and args[0] == "python":
        args[0] = sys.executable
    proc = subprocess.run(
        args,
        cwd=ROOT,
        shell=False,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, out.strip()


def memoria_libre() -> str:
    """Memoria disponible de la máquina («9.3 GB»); vacío fuera de Linux."""
    try:
        for linea in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if linea.startswith("MemAvailable:"):
                return f"{int(linea.split()[1]) / 2 ** 20:.1f} GB"
    except OSError:
        pass
    return ""


def timed_run(cmd: str) -> tuple[int, str, float]:
    # Se anuncia al empezar y al acabar: del 28 al 30/12 la máquina se apagó a mitad de este paso una y otra vez y el
    # registro no decía qué comprobación estaba corriendo ni cuánta memoria quedaba.
    start = time.monotonic()
    print(f"release-readiness: empieza `{cmd}` (libre {memoria_libre() or '?'})", flush=True)
    code, out = run(cmd)
    secs = time.monotonic() - start
    print(f"release-readiness: acaba `{cmd}` en {secs:.0f} s, salida {code} (libre {memoria_libre() or '?'})", flush=True)
    return code, out, secs


def git_output(args: list[str]) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        return "UNKNOWN"
    return proc.stdout.strip()


def load_sitemap_urls() -> set[str]:
    sitemap = ROOT / "sitemap.xml"
    if not sitemap.exists():
        return set()
    return set(sitemap_urls.locs(ROOT))


def route_to_repo_path(route: str) -> Path:
    return rutas_publicas.fichero_de_ruta(ROOT, route)


def route_in_sitemap(route: str, sitemap_urls: set[str]) -> bool:
    if route == "/":
        return f"{SITE}/" in sitemap_urls or SITE in sitemap_urls
    # La lista nombra ficheros (`/eventos.html`) y el sitemap publica la URL canónica (`/eventos`):
    # se compara la forma pública que da el resolutor único, sin aceptar a mano cada variante.
    publica = rutas_publicas.ruta_de_fichero(route) if route.endswith(".html") else route
    return f"{SITE}{publica}" in sitemap_urls or f"{SITE}{route}" in sitemap_urls


# Workflow que repite estos recorridos tras fusionar (push a main y de noche, ADR 0009 desde el 23/12).
CONTENT_INDEX_WORKFLOW = ROOT / ".github/workflows/content-index-check.yml"


# La puerta materializa los generados antes de release-readiness: solo cuenta como cubierto lo que
# content-index-check ejecuta después de su propio paso de materializar (mismo árbol cuando salgan de git).
MATERIALIZE_STEP = "Materializar generados"


def workflow_commands(path: Path, after_step: str | None = None) -> set[str]:
    """Comandos `run:` del workflow, uno por línea (`|`) o plegados (`>`), con los espacios normalizados.

    Con `after_step`, solo los de los pasos posteriores al paso con ese nombre."""
    commands: set[str] = set()
    lines = path.read_text(encoding="utf-8").splitlines()
    collecting = after_step is None
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.lstrip()
        i += 1
        if stripped.startswith("- "):
            stripped = stripped[2:].lstrip()
        if not collecting:
            collecting = stripped == f"name: {after_step}"
            continue
        if not stripped.startswith("run:"):
            continue
        value = stripped[4:].strip()
        if value not in ("|", ">"):
            commands.add(" ".join(value.split()))
            continue
        indent = len(line) - len(stripped)
        block = []
        while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent):
            block.append(lines[i].strip())
            i += 1
        if value == ">":
            commands.add(" ".join(" ".join(block).split()))
        else:
            commands.update(" ".join(b.split()) for b in block if b)
    return commands


def checks_to_run(skip_covered: bool) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(a ejecutar, omitidos). Con skip_covered se omiten los que content-index-check ejecuta igual tras fusionar:
    la puerta los repetía (~13 min de «release evidence» en la run 47430813429)."""
    if not skip_covered:
        return list(CHECKS), []
    covered = workflow_commands(CONTENT_INDEX_WORKFLOW, after_step=MATERIALIZE_STEP)
    run_list = [c for c in CHECKS if " ".join(c[1].split()) not in covered]
    skipped = [c for c in CHECKS if " ".join(c[1].split()) in covered]
    return run_list, skipped


# Segundos medidos en la puerta (run 52765730525, 30/12, 4 a la vez en 4 CPU). Solo sirven para repartir en partes
# equilibradas; una comprobación sin peso cuenta PESO_DEFECTO. Las de DOM e interacción usan todos los núcleos; las de
# hechos editoriales y tarjetas sociales están estimadas con la mejora de ese día (antes, 1.983 y 1.313 s).
PESOS = {
    "CI parity: interaction a11y anti-patterns": 1454,
    "DOM: integrity & ARIA resolution": 1134,
    "Smoke: SEO & discoverability sitewide": 656,
    "CI parity: heading structure": 587,
    "CI parity: public document/form contract": 580,
    "CI parity: public time semantics": 530,
    "CI parity: copy tildes": 457,
    "CI parity: jsonld absolute URLs": 444,
    "CI parity: editorial facts": 400,
    "CI parity: global discoverability": 267,
    "CI parity: social cards strict": 200,
    "CI parity: content indexes": 175,
    "CI parity: internal graph": 125,
    "SEO: meta quality & collision prevention": 87,
    "CI parity: AVIF/WebP format ladder": 75,
}
PESO_DEFECTO = 10
# La parte 1 corre en «Comprobaciones del artefacto», que ya tiene ~5 min de otros pasos (contratos Node, versiones).
CARGA_PARTE_1 = 300


def repartir(checks: list[tuple[str, str]], parte: int, partes: int) -> list[tuple[str, str]]:
    """Las comprobaciones de la parte `parte` (1..partes): mayor peso primero a la parte menos cargada (LPT).

    Determinista y en el orden declarado en CHECKS: cada check cae en una sola parte y la unión es la lista entera."""
    if partes <= 1:
        return list(checks)
    carga = [CARGA_PARTE_1] + [0] * (partes - 1)
    destino: dict[str, int] = {}
    for label, _ in sorted(checks, key=lambda c: (-PESOS.get(c[0], PESO_DEFECTO), CHECKS.index(c) if c in CHECKS else 0)):
        i = min(range(partes), key=lambda k: (carga[k], k))
        destino[label] = i + 1
        carga[i] += PESOS.get(label, PESO_DEFECTO)
    return [c for c in checks if destino[c[0]] == parte]


def status_label(code: int) -> str:
    return "PASS" if code == 0 else "FAIL"


def clip(text: str, limit: int = 900) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n... [truncated]"


def build_report(output: Path, skip_covered: bool = False, parte: int = 1, partes: int = 1) -> int:  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    head = git_output(["rev-parse", "HEAD"])
    branch = git_output(["branch", "--show-current"])
    prev = git_output(["rev-parse", "HEAD~1"])
    commits = git_output(["log", "--oneline", "-20"])

    checks_data: list[dict[str, str | int]] = []
    failures = 0
    # Las comprobaciones son independientes y de solo lectura: en serie tardaban ~18 min. Se ejecutan a la vez y el
    # informe conserva el orden declarado en CHECKS.
    checks, skipped = checks_to_run(skip_covered)
    # 10/12: con 40 comprobaciones en 4 CPU el paso tardaba 11 min; la puerta lo reparte en jobs paralelos.
    checks = repartir(checks, parte, partes)
    print(f"release-readiness: parte {parte}/{partes}: {len(checks)} comprobaciones")
    workers = min(len(checks), max(2, os.cpu_count() or 2))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        outcomes = list(pool.map(lambda check: timed_run(check[1]), checks))
    # El paso tarda lo que su comprobación más lenta: se imprime para saber dónde recortar (05/12).
    slowest = sorted(zip(checks, outcomes), key=lambda pair: -pair[1][2])[:5]
    print("release-readiness: más lentas: " + "; ".join(f"{secs:.0f} s {label}" for (label, _), (_, _, secs) in slowest))
    resultados = [(code, out) for code, out, _ in outcomes]
    for label, command in skipped:
        print(f"release-readiness: omitido (lo ejecuta content-index-check en la PR): {label}")
    for (label, command), (code, out) in zip(checks, resultados):
        checks_data.append(
            {
                "label": label,
                "command": command,
                "status": status_label(code),
                "exit_code": code,
                "output": clip(out),
                # El final, no el principio: el error está en la última línea y clip() lo cortaba.
                "tail": "\n".join(out.splitlines()[-12:]),
            }
        )
        if code != 0:
            failures += 1

    sitemap_urls = load_sitemap_urls()
    route_results = []
    for route, mode in (ROUTE_CHECKS if parte == 1 else []):  # el inventario de rutas, una sola vez
        if mode == "sitemap":
            ok = route_in_sitemap(route, sitemap_urls)
        else:
            ok = route_to_repo_path(route).exists()
        route_results.append((route, mode, "PASS" if ok else "FAIL"))
        if not ok:
            failures += 1

    # No decir "READY_FOR_HUMAN_MAIN_REVIEW". Este script ejecuta las comprobaciones
    # estáticas/unitarias declaradas en CHECKS y un inventario de rutas. Un informe que se titula
    # "listo para main" sin la suite de navegador y CI completa invita a leerlo
    # como una autorizacion final que no es. El paquete final lo certifica
    # CI_REQUIRED_GATES_PASSED en GitHub Actions y PRODUCTION_VERIFIED en deploy.
    summary = "STATIC_CHECKS_PASSED" if failures == 0 else "BLOCKED"

    lines: list[str] = []
    lines.append("# Release Readiness Evidence (Static Preflight Gate)")
    lines.append("")
    lines.append(f"- Generated: `{now}`")
    lines.append(f"- Branch: `{branch}`")
    lines.append(f"- HEAD: `{head}`")
    lines.append(f"- Previous SHA (rollback candidate): `{prev}`")
    lines.append("")
    lines.append(f"## Status: `{summary}`")
    lines.append("")
    if failures == 0:
        lines.append("> **Este informe certifica el estado STATIC_CHECKS_PASSED.**")
    else:
        # Un informe BLOCKED no certifica nada: enumera lo que bloquea.
        lines.append(f"> **Este informe NO certifica el preflight: {failures} comprobación(es) fallida(s).**")
        lines.append(">")
        for item in checks_data:
            if item["status"] != "PASS":
                lines.append(f"> - Check `{item['label']}`: exit `{item['exit_code']}`")
        for route, mode, status in route_results:
            if status != "PASS":
                lines.append(f"> - Ruta `{route}` (`{mode}`): no encontrada")
    lines.append(">")
    lines.append("> Cubre las comprobaciones estáticas, de paridad, unitarias y contratos locales")
    lines.append("> headless. No sustituye la ejecución completa de los gates requeridos de CI")
    lines.append("> (Lighthouse, Pa11y, sitewide browser suites) ni el smoke post-despliegue en producción.")
    lines.append("> El ciclo completo de release exige: `STATIC_CHECKS_PASSED` -> `CI_REQUIRED_GATES_PASSED` -> `PRODUCTION_VERIFIED`.")
    lines.append("")
    lines.append("## Commit Window (latest 20)")
    lines.append("")
    lines.append("```text")
    lines.append(commits or "UNKNOWN")
    lines.append("```")
    lines.append("")
    lines.append("## Required Route Inventory")
    lines.append("")
    lines.append("| Route | Validation | Status |")
    lines.append("|---|---|---|")
    for route, mode, status in route_results:
        lines.append(f"| `{route}` | `{mode}` | `{status}` |")
    lines.append("")
    lines.append("## Automated Evidence Checks")
    lines.append("")
    lines.append("| Check | Command | Status |")
    lines.append("|---|---|---|")
    for item in checks_data:
        lines.append(f"| {item['label']} | `{item['command']}` | `{item['status']}` |")

    lines.append("")
    lines.append("## Output Excerpts")
    lines.append("")
    for item in checks_data:
        lines.append(f"### {item['label']} — {item['status']}")
        lines.append("")
        lines.append("```text")
        lines.append((item["output"] or "(no output)").strip())
        lines.append("```")
        lines.append("")

    lines.append("## Rollback Procedure (Documented, not executed)")
    lines.append("")
    lines.append("1. Identify incident and freeze merges.")
    lines.append(f"2. Checkout rollback target SHA: `{prev}`.")
    lines.append("3. Re-run core checks:")
    lines.append("```bash")
    lines.append("python scripts/check-local-assets.py")
    lines.append("python scripts/check-social-cards.py --strict")
    lines.append("python scripts/check-ai-discoverability.py")
    lines.append("python tests/test-machine-authority.py")
    lines.append("```")
    lines.append("4. Confirm route inventory and CI green before any promotion decision.")
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- This report does not merge to main.")
    lines.append("- This report does not deploy.")

    output.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    # El informe se queda en el runner: sin esto, el log del CI solo decía «BLOCKED» y averiguar qué comprobación
    # fallaba exigía repetirla en local (10/11, check-professional-resources).
    for item in checks_data:
        if item["status"] != "PASS":
            print(f"BLOQUEA: {item['label']} (`{item['command']}`, exit {item['exit_code']})\n{item['tail']}", flush=True)
    for route, mode, status in route_results:
        if status != "PASS":
            print(f"BLOQUEA: ruta {route} ({mode}) no encontrada", flush=True)
    return 0 if failures == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate pre-main release readiness evidence report")
    parser.add_argument(
        "--output",
        default="docs/RELEASE-READINESS-V1.md",
        help="Output markdown file path (relative to repo root)",
    )
    parser.add_argument(
        "--omitir-cubiertos",
        action="store_true",
        help="Omitir los checks que content-index-check.yml ya ejecuta con el mismo comando (solo en la puerta de PR)",
    )
    parser.add_argument(
        "--parte",
        default="1/1",
        help="K/N: ejecutar solo la parte K de N (la puerta reparte las comprobaciones en jobs paralelos)",
    )
    args = parser.parse_args()
    parte, partes = (int(x) for x in args.parte.split("/"))
    if not 1 <= parte <= partes:
        parser.error(f"--parte fuera de rango: {args.parte}")
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    code = build_report(output, skip_covered=args.omitir_cubiertos, parte=parte, partes=partes)
    print(f"release-readiness: wrote {output.relative_to(ROOT)}")
    if code != 0:
        print("release-readiness: BLOCKED (one or more checks failed)")
    else:
        print("release-readiness: STATIC_CHECKS_PASSED (no cubre navegador/Lighthouse/pa11y)")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
