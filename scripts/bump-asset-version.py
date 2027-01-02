#!/usr/bin/env python3
"""Bump one tracked asset's cache-busting version everywhere at once.

Changing a file under assets/ (or script.js / styles.css) in this repo means
three edits that have to stay in sync, or returning visitors keep being served
the old bytes from the service worker: the ?v= in every page that references
it, the canonical entry in scripts/check-asset-versions.py, and the content
hash in scripts/asset-version-hashes.json. Doing it by hand is how
v1-home.css?v=9 survived two rounds of real fixes in 2026-09 while the author
kept seeing the pre-fix behaviour on every reload.

References live in authored HTML *and* in builder/test sources that emit the
same markup (scripts/build-*.py, qa/*.mjs), so a plain find-and-replace over
*.html is not enough either -- that is what this script walks.

Usage:
    python scripts/bump-asset-version.py v1-shell.js 16
    python scripts/bump-asset-version.py script.js 202610-launch-27

It refuses to run if the asset is not in TRACKED_ASSETS, if the declared
version is already the requested one, or if no reference was found (which
would mean the name is wrong). Afterwards it records the new hash and runs the
checker, so a green run means all three places agree.
"""
from __future__ import annotations

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)
import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "scripts" / "check-asset-versions.py"
TEXT_EXTS = {".html", ".tmpl", ".py", ".js", ".mjs", ".json", ".yml", ".yaml", ".md", ".xml", ".txt", ".css"}
VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def generados_presentes(root: Path | None = None) -> bool:
    """False en un worktree ligero: sin el testigo de lo generado, ni en disco ni versionado."""
    from materializar_generados import TESTIGO
    root = root or ROOT
    return (root / TESTIGO).exists() or bool(arbol_publicado.versionados(root, TESTIGO))


def tracked_files(ligero: bool = False) -> list[Path]:
    # En un worktree ligero `listar` materializaría el sitio entero (minutos): basta lo versionado, porque lo
    # generado se reconstruye desde los builders, que llevan el mismo ?v=.
    rels = arbol_publicado.versionados(ROOT) if ligero else arbol_publicado.listar(ROOT)
    return [ROOT / rel for rel in rels]


def _git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, input=data, capture_output=True, check=True).stdout


def citan_en_indice(texto: bytes) -> set[str]:
    """Ficheros versionados que contienen `texto`, en una sola llamada. Abrir con git cada fichero ausente del disco
    (1.480 el 01/01/2027, varios procesos por fichero) llevaba más de 20 minutos para cambiar un centenar."""
    hecho = subprocess.run(["git", "grep", "--cached", "-z", "-l", "-F", "-e", texto.decode()], cwd=ROOT,
                           capture_output=True)
    if hecho.returncode > 1:  # 1 = ninguna coincidencia
        raise subprocess.CalledProcessError(hecho.returncode, hecho.args, hecho.stdout, hecho.stderr)
    return {rel for rel in hecho.stdout.decode("utf-8", "surrogateescape").split("\0") if rel}


def patch_index_only(rel: str, pattern: re.Pattern, new_ref: bytes) -> int:
    """Versionado pero fuera del sparse checkout (p. ej. las páginas A_MANO de recomendaciones/ en un worktree
    ligero): no está en disco, así que se reescribe su blob en el índice. Saltárselas tumbó «Comprobaciones del
    artefacto» en #2071 y #2079 (10/12/2026)."""
    raw = _git("show", f":{rel}")
    patched, hits = pattern.subn(new_ref, raw)
    if hits:
        blob = _git("hash-object", "-w", "--stdin", data=patched).decode().strip()
        mode = (_git("ls-tree", "HEAD", "--", rel).decode().split() or ["100644"])[0]
        _git("update-index", "--cacheinfo", f"{mode},{blob},{rel}")
        # --cacheinfo quita el bit skip-worktree: sin él el fichero ausente se ve borrado y un `git add -A`
        # posterior commitea el borrado (#2314, 15/12/2026). Se vuelve a marcar.
        _git("update-index", "--skip-worktree", "--", rel)
    return hits


def declared_version(asset: str) -> str | None:
    source = CHECKER.read_text(encoding="utf-8")
    match = re.search(rf'^\s*"{re.escape(asset)}":\s*"([^"]+)",', source, re.MULTILINE)
    return match.group(1) if match else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("asset", help="file name as it appears in TRACKED_ASSETS, e.g. v1-shell.js")
    parser.add_argument("version", help="new version string, e.g. 16")
    args = parser.parse_args()

    if not VERSION_RE.match(args.version):
        print(f"ERROR: version {args.version!r} is not a plain cache-busting token", file=sys.stderr)
        return 2

    old = declared_version(args.asset)
    if old is None:
        print(f"ERROR: {args.asset} is not in TRACKED_ASSETS (scripts/check-asset-versions.py)", file=sys.stderr)
        return 2
    if old == args.version:
        print(f"ERROR: {args.asset} is already declared at ?v={old}", file=sys.stderr)
        return 2

    old_ref = f"{args.asset}?v={old}".encode()
    new_ref = f"{args.asset}?v={args.version}".encode()
    # A trailing digit boundary so bumping ?v=1 never rewrites ?v=12.
    pattern = re.compile(re.escape(old_ref) + rb"(?![0-9A-Za-z._-])")

    ligero = not generados_presentes()
    citan = citan_en_indice(old_ref)
    changed: list[str] = []
    total = 0
    for path in tracked_files(ligero):
        rel = path.relative_to(ROOT).as_posix()
        # The hash lockfile is owned by the checker, never rewritten textually.
        if path.suffix.lower() not in TEXT_EXTS or rel == "scripts/asset-version-hashes.json":
            continue
        if path.is_file():
            patched, hits = pattern.subn(new_ref, path.read_bytes())
            if hits:
                path.write_bytes(patched)
        elif rel in citan:
            hits = patch_index_only(rel, pattern, new_ref)
        else:
            continue
        if hits:
            changed.append(rel)
            total += hits

    if not changed:
        print(f"ERROR: no reference to {args.asset}?v={old} found; nothing was written", file=sys.stderr)
        return 1

    source = CHECKER.read_text(encoding="utf-8")
    source, count = re.subn(
        rf'(^\s*"{re.escape(args.asset)}":\s*)"{re.escape(old)}",',
        lambda m: f'{m.group(1)}"{args.version}",',
        source,
        count=1,
        flags=re.MULTILINE,
    )
    assert count == 1, "TRACKED_ASSETS entry vanished between read and write"
    CHECKER.write_text(source, encoding="utf-8", newline="")
    CHECKER.write_bytes(CHECKER.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))

    print(f"{args.asset}: ?v={old} -> ?v={args.version} ({total} reference(s) in {len(changed)} file(s))")
    fuera = [rel for rel in changed if not (ROOT / rel).is_file()]
    if fuera:
        print(f"  {len(fuera)} fuera del sparse checkout, reescritas en el índice: {', '.join(fuera)}")
    # Sin lo generado en disco, la comprobación completa daría falsos rojos: en local solo se registra el hash y
    # la comprobación entera la hace Actions («Comprobaciones del artefacto»).
    for step in (["--update-hashes"],) if ligero else (["--update-hashes"], []):
        result = subprocess.run([sys.executable, str(CHECKER), *step], cwd=ROOT)
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
