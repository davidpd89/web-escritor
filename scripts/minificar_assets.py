"""Minifica los .js/.css/.mjs del dist publicado con esbuild (t24, 24/12/2026).

Solo actúa sobre la copia del dist que monta `build-public-dist.py`, y ANTES de la huella (ADR 0006): la huella se
calcula sobre los bytes minificados que recibe el visitante, así que el service worker y su lista de recursos
siguen coherentes. El repositorio no cambia: el código versionado sigue legible.

Modo (`MINIFICAR_ASSETS`):
- `1`: obligatorio. Sin Node o sin esbuild (`npm ci`), o con cualquier error de esbuild, es un error que para el
  build. Lo fija el despliegue (`deploy-pages.yml`).
- `auto` (por defecto): minifica si hay Node y esbuild instalados; si faltan, avisa y deja el dist sin minificar
  (pruebas locales y jobs de CI que construyen el dist sin `npm ci`). Un error de esbuild es error igualmente.
- `0`: apagado (diagnóstico).

Las opciones de esbuild y sus condiciones (sin bundle, sin renombrar globales ni propiedades, licencias, objetivo
de navegadores fijo, determinismo) están en `minificar_assets.mjs`.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

SCRIPT_JS = Path(__file__).resolve().with_name("minificar_assets.mjs")
EXTENSIONES = (".js", ".mjs", ".css")
# Carpetas de primer nivel que ya vienen minificadas por su herramienta (el índice de búsqueda) o no son nuestras.
EXCLUIR_CARPETAS = {"pagefind", "node_modules"}


class MinificarError(RuntimeError):
    pass


def candidatos(dist: Path) -> list[str]:
    out = []
    for p in dist.rglob("*"):
        if not p.is_file() or not p.name.endswith(EXTENSIONES):
            continue
        rel = p.relative_to(dist).as_posix()
        if rel.split("/", 1)[0] in EXCLUIR_CARPETAS or ".min." in p.name:
            continue
        out.append(rel)
    return sorted(out)


def esbuild_disponible(script_js: Path = SCRIPT_JS) -> str | None:
    """Devuelve None si se puede minificar, o el motivo por el que no."""
    if shutil.which("node") is None:
        return "no hay Node en el PATH"
    if not (script_js.parent.parent / "node_modules" / "esbuild" / "package.json").is_file():
        return "esbuild no está instalado (falta `npm ci`)"
    return None


def aplicar(dist: Path, modo: str | None = None, script_js: Path = SCRIPT_JS) -> dict | None:
    modo = (modo if modo is not None else os.environ.get("MINIFICAR_ASSETS", "auto")).strip().lower()
    if modo == "0":
        return None
    motivo = esbuild_disponible(script_js)
    if motivo:
        if modo == "1":
            raise MinificarError(f"MINIFICAR_ASSETS=1 y {motivo}")
        print(f"Minificar assets: omitido ({motivo}); el dist queda sin minificar.")
        return None
    rels = candidatos(dist)
    proc = subprocess.run(
        ["node", str(script_js), str(dist)],
        input="\n".join(rels), capture_output=True, text=True, encoding="utf-8",
    )
    if proc.returncode != 0:
        raise MinificarError((proc.stderr or proc.stdout).strip() or f"node salió con {proc.returncode}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


# Para la QA de navegador sobre el árbol del repo (entrada `minificar` de recommendations-browser-qa.yml y
# cross-engine-smoke.yml): deja en otra carpeta la copia minificada de lo que se publicaría y qa_static_server.py la
# sirve por encima (QA_ENCIMA). El árbol no se toca: varias pruebas leen las reglas del código fuente, y minificado en
# su sitio fallaban ocho que nada decían de la web (25/12).
NO_PUBLICADO = ("tests/", "qa/", "scripts/", ".github/", "tools/", "research/", "lab/", "bots/", "workers/",
                ".worktrees/", ".local/")


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--arbol", default=".", type=Path, help="árbol (checkout de CI) con los JS/CSS publicables")
    ap.add_argument("--copia", required=True, type=Path, help="carpeta donde dejar la copia minificada")
    args = ap.parse_args(argv)
    raiz, copia = args.arbol.resolve(), args.copia.resolve()
    rels = [r for r in candidatos(raiz) if not r.startswith(NO_PUBLICADO)]
    motivo = esbuild_disponible()
    if motivo:
        print(f"::error title=Minificar assets::{motivo}")
        return 1
    for rel in rels:
        destino = copia / rel
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(raiz / rel, destino)
    proc = subprocess.run(["node", str(SCRIPT_JS), str(copia)], input="\n".join(rels),
                          capture_output=True, text=True, encoding="utf-8")
    print((proc.stdout + proc.stderr).strip())
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
