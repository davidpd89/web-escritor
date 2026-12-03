#!/usr/bin/env python3
"""Verifica scripts/build-pagefind-index.py contra un repositorio git de
fixture minimo y aislado (nunca el repo real, porque el propio builder
depende de `git ls-files`).

Cubre la regla de elegibilidad de AF.1 (docs/PENDIENTE-AF-ASSISTANT-PAGEFIND-
LOCAL-SEARCH.md): una pagina publica normal se indexa; una entrada con
searchIndex:false no; una ruta gated (status != public) no; una pagina sin
entrada en el registry pero con su propio <meta robots noindex> tampoco; un
fragmento bajo data/ nunca. Y el ciclo build() -> --check detecta cuando el
indice comprometido queda desactualizado respecto al corpus elegible actual.

Uso:
  python tests/test-build-pagefind-index.py
"""
from __future__ import annotations

import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("bpi", ROOT / "scripts" / "build-pagefind-index.py")
bpi = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = bpi
_spec.loader.exec_module(bpi)

failures: list[str] = []


def check(condition: bool, label: str, detail: str = "") -> None:
    if condition:
        print(f"  ok   {label}")
    else:
        print(f"  FAIL {label}{': ' + detail if detail else ''}")
        failures.append(label)


PAGE = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="robots" content="{robots}">
<title>{title}</title></head>
<body><main><h1>{title}</h1><p>Contenido de sobra para superar cualquier minimo de longitud del indexador.</p></main></body></html>
"""


def make_fixture_repo(tmp: Path) -> Path:
    (tmp / "data").mkdir()

    # 1. Pagina publica normal, sin entrada en el registry -> default-include.
    (tmp / "public.html").write_text(PAGE.format(robots="index,follow", title="Publica"), encoding="utf-8")

    # 2. Pagina con entrada status=public en el registry -> incluida.
    (tmp / "registered.html").write_text(PAGE.format(robots="index,follow", title="Registrada"), encoding="utf-8")

    # 3. searchIndex:false en el registry -> excluida aunque no tenga noindex.
    (tmp / "privada-busqueda.html").write_text(PAGE.format(robots="index,follow", title="Privada busqueda"), encoding="utf-8")

    # 4. status distinto de public (gated/staging) -> excluida.
    (tmp / "gated").mkdir()
    (tmp / "gated" / "index.html").write_text(PAGE.format(robots="index,follow", title="Gated"), encoding="utf-8")

    # 5. Sin entrada en el registry, pero con su propio <meta robots noindex>.
    (tmp / "404.html").write_text(PAGE.format(robots="noindex,follow", title="No encontrada"), encoding="utf-8")

    # 5b. Real HTML may reorder attributes; Pagefind must still obey noindex
    # even when this unregistered page lacks an explicit registry exclusion.
    (tmp / "reordered-noindex.html").write_text(
        '<html><head><meta content="noindex,follow" name="robots"></head>'
        '<body><main>Solo QA: no indexar.</main></body></html>', encoding="utf-8"
    )

    # 6. Fragmento bajo data/ -> siempre excluido, tenga o no <html>.
    (tmp / "data" / "fragment.html").write_text("<p>Solo un fragmento inyectado en otra pagina.</p>", encoding="utf-8")

    registry = {
        "schema_version": 1,
        "defaults": {"status": "public", "searchIndex": True},
        "entries": [
            {"id": "registered", "sourceFile": "registered.html", "url": "/registered.html", "label": "Registro canónico"},
            {"id": "privada", "sourceFile": "privada-busqueda.html", "url": "/privada-busqueda.html", "searchIndex": False},
            {"id": "gated", "sourceFile": "gated/index.html", "url": "/gated/", "status": "noindex"},
        ],
    }
    (tmp / "data" / "content-registry.json").write_text(json.dumps(registry), encoding="utf-8")

    subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t.com", "-c", "user.name=t", "commit", "-q", "-m", "fixture"],
        cwd=tmp, check=True,
    )
    return tmp


def run() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = make_fixture_repo(Path(tmp_str))

        pages = bpi.eligible_pages(tmp)

        check("public.html" in pages, "1. pagina publica sin entrada en el registry -> incluida (default-include)")
        check("registered.html" in pages, "2. entrada status=public en el registry -> incluida")
        check("privada-busqueda.html" not in pages, "3. searchIndex:false -> excluida")
        check("gated/index.html" not in pages, "4. status != public (gated/staging) -> excluida")
        check("404.html" not in pages, "5. sin entrada en el registry pero con <meta robots noindex> propio -> excluida")
        check("reordered-noindex.html" not in pages, "5b. noindex con content antes de name -> excluida")
        for markup in (
            '<meta content="noindex,follow" name="robots">',
            "<META CONTENT='INDEX, NOINDEX' NAME='ROBOTS'>",
            '<meta name=robots content=noindex>',
            '<meta name="robots" content="follow">\n<meta content="NOINDEX" name="robots">',
        ):
            check(bpi.is_noindex(markup), "5c. robots meta noindex detectado sin depender del orden o comillas")
        for markup in (
            '<meta content="noindex" name="description">',
            '<meta name="robots" content="index,follow">',
            '<script>const fragment = \'<meta name="robots" content="noindex">\';</script>',
        ):
            check(not bpi.is_noindex(markup), "5d. no confundir una descripción, index o texto de script con robots noindex")
        check("data/fragment.html" not in pages, "6. fragmento bajo data/ -> siempre excluida")
        check(pages == sorted(pages), "7. eligible_pages() devuelve orden determinista (sorted)")

        registered_html = (tmp / "registered.html").read_text(encoding="utf-8")
        injected = bpi.inject_registry_search_title(
            registered_html,
            {"label": "Registro canónico"},
        )
        check(
            'data-pagefind-meta="title[content]" content="Registro canónico"' in injected,
            "8. el label canónico del registry se inyecta como título de búsqueda Pagefind",
        )

    # Pagefind fuera de git: sin índice en disco y sin versionar, --check no tiene nada obsoleto que vigilar (SKIP, 0);
    # si sigue versionado pero falta en disco, falla como antes.
    with tempfile.TemporaryDirectory() as tmp_skip:
        repo = Path(tmp_skip)
        git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)
        git("init", "-q")
        check(bpi.check(repo, repo / "pagefind") == 0, "8b. --check sin pagefind/ ni versionado -> SKIP (0)")
        (repo / "pagefind").mkdir()
        (repo / "pagefind" / "pagefind.js").write_text("x", encoding="utf-8")
        git("add", "pagefind/pagefind.js")
        shutil.rmtree(repo / "pagefind")
        check(bpi.check(repo, repo / "pagefind") == 1, "8c. --check con pagefind/ versionado y ausente -> FAIL (1)")

    # --- ciclo build() / --check sobre un pagefind real, sin red externa ---
    # La puerta (run-python-contracts.sh) ejecuta tests/test-*.py sin npm ci (a
    # diferencia de assistant-hardening-qa.yml, que si lo tiene). Sin `npx`
    # en el PATH esta parte no es comprobable aqui -- se omite explicitamente
    # en vez de contarla como fallo, para que este mismo fichero sirva en
    # ambos workflows sin duplicar el test de elegibilidad.
    pagefind_installed = (ROOT / "node_modules" / "pagefind").exists()
    if shutil.which("npx") is None or not pagefind_installed:
        print("  skip 9-16. pagefind no instalado en node_modules en este entorno (ver assistant-hardening-qa.yml, que corre `npm ci` antes, para el ciclo build/--check completo)")
        if failures:
            print(f"\nFAIL: {len(failures)} check(s) de test-build-pagefind-index")
            raise SystemExit(1)
        print("\ntest-build-pagefind-index: OK (elegibilidad; ciclo build/--check omitido sin npx)")
        return

    with tempfile.TemporaryDirectory() as tmp_str2:
        tmp2 = make_fixture_repo(Path(tmp_str2))
        out_dir = tmp2 / "pagefind"
        src_dir = tmp2 / ".pagefind-src"

        try:
            rc_build = bpi.build(tmp2, out_dir, src_dir)
            check(rc_build == 0, "9. build() termina en 0 sobre el fixture")
            check((out_dir / "pagefind.js").exists(), "10. build() produce pagefind.js")
            check(not src_dir.exists(), "11. build() limpia el arbol temporal .pagefind-src tras indexar")

            rc_check_clean = bpi.check(tmp2, out_dir)
            check(rc_check_clean == 0, "12. --check pasa justo despues de construir")

            registry_path = tmp2 / "data" / "content-registry.json"
            registry_payload = json.loads(registry_path.read_text(encoding="utf-8"))
            registered = next(x for x in registry_payload["entries"] if x["id"] == "registered")
            registered["label"] = "Registro renombrado"
            registry_path.write_text(json.dumps(registry_payload), encoding="utf-8")
            rc_check_registry_stale = bpi.check(tmp2, out_dir)
            check(
                rc_check_registry_stale == 1,
                "13. --check falla si cambia el label de búsqueda del registry sin regenerar",
            )
            registered["label"] = "Registro canónico"
            registry_path.write_text(json.dumps(registry_payload), encoding="utf-8")
            check(
                bpi.check(tmp2, out_dir) == 0,
                "13b. --check vuelve a pasar al restaurar el label indexado",
            )

            # Cambiar el contenido de una pagina YA elegible sin tocar el corpus:
            # --check debe detectar que el indice comprometido ya no representa
            # los bytes HTML actuales.
            (tmp2 / "public.html").write_text(
                PAGE.format(robots="index,follow", title="Publica modificada"),
                encoding="utf-8",
            )
            rc_check_content_stale = bpi.check(tmp2, out_dir)
            check(
                rc_check_content_stale == 1,
                "14. --check falla si cambia el contenido de una pagina elegible sin regenerar",
            )
            # Restaurar el contenido indexado para aislar la siguiente regresion.
            (tmp2 / "public.html").write_text(
                PAGE.format(robots="index,follow", title="Publica"),
                encoding="utf-8",
            )
            check(bpi.check(tmp2, out_dir) == 0, "15. --check vuelve a pasar al restaurar el contenido indexado")

            # Anadir una pagina publica nueva sin regenerar el indice: --check
            # debe detectar la desincronizacion (no solo asumir que sigue OK).
            (tmp2 / "nueva.html").write_text(PAGE.format(robots="index,follow", title="Nueva"), encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=tmp2, check=True)
            subprocess.run(
                ["git", "-c", "user.email=t@t.com", "-c", "user.name=t", "commit", "-q", "-m", "nueva pagina"],
                cwd=tmp2, check=True,
            )
            rc_check_stale = bpi.check(tmp2, out_dir)
            check(rc_check_stale == 1, "16. --check falla tras anadir una pagina elegible sin regenerar el indice")
        except FileNotFoundError as exc:
            check(False, "9-16. pagefind CLI no disponible en este entorno", str(exc))
        except Exception as exc:  # pragma: no cover - visibilidad de fallo real
            check(False, "9-16. build()/check() del fixture no lanzaron una excepcion inesperada", str(exc))

    if failures:
        print(f"\nFAIL: {len(failures)} check(s) de test-build-pagefind-index")
        raise SystemExit(1)
    print("\ntest-build-pagefind-index: OK")


if __name__ == "__main__":
    run()
