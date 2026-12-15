#!/usr/bin/env python3
"""Check that every page references the site's runtime assets
with the SAME cache-busting version string per asset, and that no page
loads a tracked asset completely unversioned.

Why this exists: a real incident (2026-08-20, corrective audit point 6)
had 28 pages still on script.js?v=20260615-stable-1 / styles.css?v=...
(a June version) while script.js/styles.css had changed substantially in
August, including the newsletter contract rewrite — meaning most of the
site was silently serving stale cached JS/CSS to returning visitors via
the service worker. Separately, another ~25 pages loaded
/styles.css with no version query string at all. Neither class of bug
was caught by any existing checker.

A second incident (2026-09-02) hit the exact same class of bug on two
different assets this checker didn't cover yet: v1-fonts.css was loaded
completely unversioned on 71 pages, and v1-home.css?v=9 on index.html
was never bumped across two rounds of real fixes to that file (a font-
display change, then a corner-bracket/divider fix) -- so the author kept
seeing the pre-fix behavior on every reload. Added both to TRACKED_ASSETS
below rather than creating a second, separate checker for them.

A third, distinct failure mode this checker did NOT cover until now
(2026-09-02, GPT audit item 24): the version check above only confirms
every page cites the SAME ?v= for a given asset -- it says nothing about
whether that ?v= still matches the file's actual current bytes. Editing a
tracked asset's content and forgetting to bump TRACKED_ASSETS below is
exactly the same silent-stale-cache bug, just introduced from the other
direction: every page would agree on ?v=1, correctly per this checker,
while every returning visitor's cached ?v=1 response is now wrong. A
content-hash guardrail closes that gap: see HASH_LOCK_PATH below.

This checker has three things it can be pointed at:
  1. The current canonical version per asset, read from TRACKED_ASSETS
     below (kept here instead of a separate config file so there is
     exactly one place to bump each — update the relevant entry AND run
     this checker as part of any release that changes that asset).
  2. Every git-tracked HTML file's actual references to each asset.
  3. A committed hash lockfile (scripts/asset-version-hashes.json) binding
     each asset's *current* version number to a SHA-256 of its bytes at
     the time that version was recorded, so a content edit under an
     unchanged version number fails loudly instead of silently.

Usage:
  python scripts/check-asset-versions.py
    Validates (1)+(2)+(3). Fails if any HTML reference is missing/stale,
    or if a tracked asset's bytes no longer match the hash recorded for
    its current declared version.

  python scripts/check-asset-versions.py --update-hashes
    Recomputes the lockfile entry for every asset whose TRACKED_ASSETS
    version has no matching recorded hash yet (i.e. you just bumped it).
    Run this locally right after bumping a version and commit the
    resulting scripts/asset-version-hashes.json alongside your change --
    this mode never runs unattended in CI, it only ever records a hash
    for a version transition a human just made on purpose.
"""
from __future__ import annotations

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HASH_LOCK_PATH = ROOT / "scripts" / "asset-version-hashes.json"

# Bump the relevant entry — and only that entry — when cutting a release
# that changes the given asset. Then run this checker; it will list every
# page still on the old version, or still completely unversioned.
TRACKED_ASSETS = {
    "script.js": "202610-launch-36",
    "email-reveal.js": "5",
    "styles.css": "202609-launch-1",
    "v1-fonts.css": "3",
    "v1-home.css": "18",
    "v1-tokens.css": "3",
    "v1-base.css": "2",
    "v1-shell-base.css": "14",
    "v1-shell-lrb-v2.css": "6",
    "v1-lrb-material-v2.css": "1",
    "v1-home-editorial-v3.css": "1",
    "v1-home-editorial-v3.js": "14",
    "v1-editorial-interior-v4.css": "4",
    "v1-editorial-interactions-v4.css": "1",
    "v1-site-cohesion-v6.css": "2",
    "v1-reflow-hardening-v7.css": "1",
    "v1-text-resilience-v8.css": "1",
    "v1-shell.css": "21",
    "v1-shell.js": "47",
    "v1-components.css": "3",
    "v1-families.css": "2",
    "newsletter-general.js": "6",
    "v1-tools.css": "7",
    "v1-tools-identity.css": "4",
    "v1-editorial.css": "4",
    "v1-editorial.js": "4",
    "newsletter-popup.css": "4",
    "newsletter-popup.js": "10",
    "v1-no-js-pending.css": "1",
    "cuaderno-index.css": "1",
    "editoriales.css": "4",
    "v1-identity.css": "4",
    "v1-tools-publishing.css": "1",
    "v1-recommendations.css": "6",
    "v1-findability.css": "4",
    "v1-book.css": "4",
    "v1-editoriales-detail.css": "1",
    "assistant.css": "1",
    "assistant.js": "4",
    "v1-legal.css": "2",
    "noveris.css": "1",
    "v1-cuaderno-topics.css": "1",
    "v1-atlas.css": "4",
    "atlas-catalogue.js": "3",
    "v1-community.css": "4",
    "v1-catalogue-community.css": "3",
    "v1-support.css": "6",
    "dialogo-espanol.js": "3",
    "v1-beta-readers.css": "2",
    "v1-accessibility-statement.css": "2",
    "v1-ai-authority.css": "1",
    "assistant-embed.css": "2",
    "assistant-embed.js": "2",
    "club-session-builder.css": "2",
    "club-session-builder.js": "1",
    "clubes-samuel.css": "1",
    "radar-convocatorias.css": "7",
    "radar-convocatorias.js": "10",
    "surprise-content.generated.js": "1",
    "surprise-me.js": "1",
    "editoriales.js": "5",
    "v1-events.css": "1",
    "v1-ferias.css": "1",
    "fragmento.css": "1",
    "auditor-pagina-libro.css": "1",
    "auditor-pagina-libro.js": "1",
    "contador-palabras-engine.js": "3",
    "contador-palabras.js": "1",
    "dialogo-convenciones.js": "1",
    "dialogo-espanol.css": "1",
    "pov-distribucion.css": "1",
    "pov-distribucion-engine.js": "2",
    "pov-distribucion.js": "3",
    "entrevista-familiar.css": "1",
    "entrevista-familiar.js": "1",
    "generador-evento-escritor.css": "1",
    "generador-evento-escritor.js": "1",
    "herramientas-index.css": "1",
    "jsonld-escritores.css": "2",
    "jsonld-escritores.js": "2",
    "kit-prensa-escritor.css": "1",
    "kit-prensa-escritor.js": "3",
    "legibilidad-espanol.css": "1",
    "legibilidad-espanol.js": "1",
    "limpiador-manuscritos-engine.js": "3",
    "limpiador-manuscritos.js": "1",
    "analizador-capitulos.css": "1",
    "analizador-capitulos.js": "2",
    "metadatos-libro.css": "1",
    "metadatos-libro.js": "3",
    "nombres-personajes.css": "1",
    "nombres-personajes-engine-compat.js": "1",
    "nombres-personajes.js": "1",
    "mapa-personajes.css": "3",
    "mapa-personajes.js": "4",
    "tipo-lector.css": "2",
    "tipo-lector-engine.js": "1",
    "tipo-lector.js": "1",
    "repeticiones-espanol.css": "1",
    "repeticiones-espanol.js": "2",
    "tarjeta-estoy-leyendo.js": "1",
    "tiempo-lectura-voz-alta.css": "1",
    "tiempo-lectura-voz-alta.js": "2",
    "variedad-lexica.css": "1",
    "variedad-lexica.js": "1",
    "v1-fragments.css": "1",
    "v1-fragments.js": "2",
    "manecillas-funnel.js": "2",
    "manecillas-book.js": "1",
    "v1-editorial-interior-v4.js": "16",
    # Guía por zonas: la carga v1-shell.js (GUIA_WEB_SRC) y ella carga Driver.js (DRIVER_JS/DRIVER_CSS).
    "guia-web.js": "8",
    "guia-web.css": "2",
    "vendor/driver/driver.js.iife.js": "1",
    "vendor/driver/driver.css": "1",
    "reading-list.css": "2",
    "reading-catalogue.css": "101",
    "reading-catalogue.js": "91",
    "catalogue-authors.css": "2",
    "catalogue-authors.js": "4",
    "v1-samuel.css": "2",
    "samuel-quiz.js": "2",
    "samuel-buy-modal.js": "2",
    "al-otro-lado.css": "2",
    "v1-awards.css": "1",
    "v1-press.css": "1",
    "objeto-heredado.css": "2",
    "objeto-heredado.js": "1",
    "writer-tools.js": "2",
    "assistant-widget.js": "2",
    "assistant-widget.css": "1",
    "assistant-widget-core.mjs": "1",
}

# Anchored to an actual href="..."/src="..." attribute value, not a bare
# filename match: several pages mention asset filenames in prose/comments
# (e.g. "Pre-rendered to match assets/v1-editorial-interior-v4.js's
# buildContextNav()") that are not a real <script>/<link> load and must not
# be flagged as unversioned. Anchoring on href=/src= (rather than requiring
# a leading "/" before "assets/", as this used to) also catches root-relative
# refs missing the leading slash -- confirmed live: index.html links
# "assets/v1-shell.css" etc. with no leading "/", which the old /assets/-only
# pattern silently never matched at all, so this script reported "OK" while
# never actually checking a single asset reference on the homepage.
#
# script.js y styles.css se sirven desde la raíz (/script.js?v=...), no desde assets/. El patrón solo aceptaba
# assets/ y ni el check ni --sync-refs veían esas referencias: el 08/12 había páginas en launch-24 y launch-33 con
# launch-34 declarado. _PREFIJO acepta assets/ para cualquiera y la raíz solo para ROOT_ASSETS.
ROOT_ASSETS = ("script.js", "styles.css")
_NOMBRES = '|'.join(re.escape(a) for a in TRACKED_ASSETS)
_PREFIJO = r'\.?/?(?:assets/|(?=(?:' + '|'.join(re.escape(a) for a in ROOT_ASSETS) + r')[?"\']))'
REF_RE = re.compile(r'(?:href|src)=["\']' + _PREFIJO + '(' + _NOMBRES + r')(\?v=([a-zA-Z0-9_.-]+))?(["\'])')

# JS-side counterpart: v1-shell.js loads assets/assistant-widget.{js,css} via
# a runtime `import(...)`/`style.href = ...`, and assistant-widget.js/
# assistant-embed.js each statically `import ... from "/assets/assistant-
# widget-core.mjs"` -- none of that is a static HTML href=/src= attribute,
# so REF_RE above never saw any of it. Confirmed live: all three were
# shipped completely unversioned (2026-09-16) until this fix, the exact
# same silent-stale-cache class already hit twice before on HTML-loaded
# assets (see module docstring). Matches `href = "..."` (JS assignment,
# spaced), `import("...")` (dynamic import) and `from "..."` (static
# ESM import specifier).
JS_REF_RE = re.compile(r'(?:href\s*=\s*|import\(|from\s+)["\']' + _PREFIJO + '(' + _NOMBRES + r')(\?v=([a-zA-Z0-9_.-]+))?(["\'])')


# --solo-versionado: puerta previa local. En un worktree nuevo `arbol_publicado.listar` materializa unas 6800
# páginas generadas (minutos) solo para listarlas; aquí se comprueba el código fuente versionado y el candado de
# hashes. La CI sigue comprobando el árbol publicado completo (sin esta opción).
SOLO_VERSIONADO = "--solo-versionado" in sys.argv


def _listar(*patrones):
    if SOLO_VERSIONADO:
        return arbol_publicado.versionados(ROOT, *patrones)
    return arbol_publicado.listar(ROOT, *patrones)


def git_tracked_html():
    for rel in _listar("*.html"):
        yield ROOT / rel


def git_tracked_js():
    for rel in _listar("*.js"):
        yield ROOT / rel


# Documentan incidentes con versiones viejas a propósito; sync_refs no los reescribe.
BUILDERS_EXENTOS = {"scripts/check-asset-versions.py", "scripts/bump-asset-version.py"}


def builder_sources():
    """Builders y plantillas: una subida a mano en assets/ los dejaba atrás (08/12, #1987: siete builders en
    v1-shell.js?v=42 con 43 declarado) y cada regeneración reescribía las páginas con la versión vieja."""
    for patron in ("scripts/*.py", "scripts/templates/*.tmpl"):
        for rel in _listar(patron):
            if rel and rel not in BUILDERS_EXENTOS:
                yield ROOT / rel


def sha256_of(path: Path) -> str:
    # Normalize line endings before hashing: this repo's local checkouts use
    # core.autocrlf=true (CRLF on disk on Windows), while GitHub Actions
    # checks out the same git-stored LF blob as-is on Linux. Hashing raw
    # bytes made every single text asset "fail" in CI on the very first run
    # of this guardrail (same content, different line-ending bytes) --
    # caught by actually running this PR's own CI, not just locally.
    raw = path.read_bytes()
    normalized = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(normalized).hexdigest()


def resolve_asset_path(asset: str) -> Path | None:
    """Most tracked assets live under assets/, but script.js and styles.css
    are served from the repo root -- REF_RE only ever matches /assets/...
    references so it never touched these two, but the hash guardrail needs
    the real file regardless of where each one lives."""
    under_assets = ROOT / "assets" / asset
    if under_assets.exists():
        return under_assets
    at_root = ROOT / asset
    if at_root.exists():
        return at_root
    return None


def load_hash_lock() -> dict[str, dict[str, str]]:
    if not HASH_LOCK_PATH.exists():
        return {}
    return json.loads(HASH_LOCK_PATH.read_text(encoding="utf-8"))


def update_hashes() -> int:
    """Records a hash for every TRACKED_ASSETS entry whose current version
    has no matching lockfile entry yet -- i.e. a version a human just
    bumped. Never touches an already-recorded (asset, version) pair, so
    running this can't paper over an actual content/version mismatch;
    that always needs a real version bump first."""
    lock = load_hash_lock()
    updated = []
    for asset, version in TRACKED_ASSETS.items():
        asset_path = resolve_asset_path(asset)
        if asset_path is None:
            print(f"SKIP {asset}: file not found under assets/ or repo root", file=sys.stderr)
            continue
        entry = lock.get(asset)
        if entry is not None and entry.get("version") == version:
            continue  # already recorded for this exact version
        lock[asset] = {"version": version, "sha256": sha256_of(asset_path)}
        updated.append(f"{asset}?v={version}")

    HASH_LOCK_PATH.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if updated:
        print(f"Recorded {len(updated)} new hash(es): {', '.join(updated)}")
        print(f"Commit {HASH_LOCK_PATH.relative_to(ROOT)} alongside your change.")
    else:
        print("No new versions to record; lockfile already up to date.")
    return 0


def check_hashes() -> list[str]:
    lock = load_hash_lock()
    errors = []
    for asset, version in TRACKED_ASSETS.items():
        asset_path = resolve_asset_path(asset)
        if asset_path is None:
            errors.append(f"{asset}: file referenced in TRACKED_ASSETS but does not exist under assets/ or repo root")
            continue
        entry = lock.get(asset)
        if entry is None or entry.get("version") != version:
            errors.append(
                f"assets/{asset}: no recorded hash for ?v={version} in {HASH_LOCK_PATH.name} "
                f"-- run `python {Path(__file__).name} --update-hashes` after bumping this version and commit the result"
            )
            continue
        current_hash = sha256_of(asset_path)
        if current_hash != entry.get("sha256"):
            errors.append(
                f"assets/{asset}: file content changed but ?v={version} was not bumped "
                f"(hash {current_hash[:12]}... != recorded {entry.get('sha256', '?')[:12]}...)"
            )
    return errors


def sync_refs() -> int:
    """Lleva a la versión declarada en TRACKED_ASSETS toda referencia que ya lleva un ?v= distinto.

    La subida de versión hecha desde un worktree ligero (sin recomendaciones/) deja atrás las páginas escritas a
    mano de esa carpeta (06/12, PR #1859: tres páginas en v1-shell.js?v=37 con 38 declarado) y ningún builder las
    reescribe; rebase-regenerando.py lo llama antes de comprobar. No toca referencias sin ?v= (eso pide una
    persona) ni el lockfile de hashes: si el contenido cambió sin subir la versión, el check sigue fallando.
    """
    cambiadas = []

    def nueva(m):
        asset, _qs, version, quote = m.groups()
        canonical = TRACKED_ASSETS[asset]
        if not version or version == canonical:
            return m.group(0)
        inicio = m.group(0)[: m.start(2) - m.start(0)]
        return f"{inicio}?v={canonical}{quote}"

    for path in [*git_tracked_html(), *git_tracked_js(), *builder_sources()]:
        try:
            with path.open(encoding="utf-8", newline="") as fh:  # conserva los finales de línea
                text = fh.read()
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        regex = JS_REF_RE if path.suffix == ".js" else REF_RE
        nuevo = regex.sub(nueva, text)
        if nuevo != text:
            with path.open("w", encoding="utf-8", newline="") as fh:
                fh.write(nuevo)
            cambiadas.append(str(path.relative_to(ROOT)))
    print(f"Versiones sincronizadas en {len(cambiadas)} fichero(s)" + (": " + ", ".join(cambiadas[:8]) if cambiadas else ""))
    return 0


def main() -> int:
    if "--update-hashes" in sys.argv:
        return update_hashes()
    if "--sync-refs" in sys.argv:
        return sync_refs()

    errors = []
    scanned = 0
    for path in git_tracked_html():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        rel = path.relative_to(ROOT)
        matches = REF_RE.findall(text)
        if not matches:
            continue
        scanned += 1
        for asset, _qs, version, _quote in matches:
            canonical = TRACKED_ASSETS[asset]
            if not version:
                errors.append(f"{rel}: {asset} loaded with no ?v= at all")
            elif version != canonical:
                errors.append(f"{rel}: {asset}?v={version} (expected ?v={canonical})")

    for path in git_tracked_js():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        rel = path.relative_to(ROOT)
        matches = JS_REF_RE.findall(text)
        if not matches:
            continue
        scanned += 1
        for asset, _qs, version, _quote in matches:
            canonical = TRACKED_ASSETS[asset]
            if not version:
                errors.append(f"{rel}: {asset} loaded (via import()/href=) with no ?v= at all")
            elif version != canonical:
                errors.append(f"{rel}: {asset}?v={version} (expected ?v={canonical}) [via import()/href=]")

    errors.extend(check_hashes())

    if errors:
        print(f"FAIL — {len(errors)} issue(s) across {scanned} page(s) checked:")
        for e in errors:
            print(f"- {e}")
        return 1

    versions = ", ".join(f"{a}?v={v}" for a, v in TRACKED_ASSETS.items())
    print(f"OK — {scanned} page(s) checked, all tracked asset references and content hashes match ({versions}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
