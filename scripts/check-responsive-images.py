#!/usr/bin/env python3
"""Gate de imagenes responsive para HTML publico (H.3, 2026-08-23).

Clasifica, sin aplicar arreglos mecanicos, incumplimientos objetivos de la
politica de imagenes editoriales:

  - MISSING_DIMENSIONS: <img> de contenido sin width/height (provoca CLS:
    el navegador no puede reservar el espacio antes de que la imagen
    cargue). Se excluyen iconos/SVG/decorativos/muy pequenos a proposito
    -- ver EXCLUDE_* mas abajo -- para no generar falsos positivos.
  - SRCSET_WITHOUT_SIZES: <img>/<source> con srcset de varios anchos (con
    descriptor `w`) pero sin atributo sizes -- sin sizes, el navegador no
    puede elegir bien el candidato antes de conocer el layout final.
  - BROKEN_SRCSET_CANDIDATE: un candidato de srcset apunta a un fichero
    que no existe en disco.
  - INCOHERENT_LOADING: fetchpriority="high" combinado con loading="lazy"
    en la misma imagen (contradiccion directa: pedir prioridad alta y
    diferir la carga a la vez no tiene sentido).

No se marcan output de FALSOS POSITIVOS conocidos:
  - <img> dentro de <svg>, con role="presentation"/aria-hidden="true".
  - Extensión .svg (vectorial, no necesita width/height para CLS igual
    que un raster, y muchos se dimensionan por CSS a proposito).
  - Imagenes con ambas dimensiones ya pequenas en el propio markup segun
    otros indicios (data-icon, class que contenga "icon"/"avatar"/"logo").

Python standard library only.

Usage:
    python scripts/check-responsive-images.py              # inventario completo
    python scripts/check-responsive-images.py --check       # exit 1 si hay incumplimientos
"""
from __future__ import annotations

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)
import reading_cover_store as cover_store  # noqa: E402  (portadas servidas desde el almacén externo)
import argparse
import subprocess
from concurrent.futures import ProcessPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse, unquote

ROOT = Path(__file__).resolve().parent.parent

SKIP_PARTS = {
    ".git", "node_modules", "WEB DAVID PORTO nuevas ideas", "archive",
    ".codex_work", ".preview-dist", "dist", "lab", "tests", "scripts",
    ".claude",
}

class TagParser(HTMLParser):
    """Etiquetas <img>/<source> completas con su línea. Codex P2 (#2685): una regex `<img[^>]*>` cortaba la etiqueta
    en el primer `>` aunque estuviera dentro de un atributo entrecomillado (`alt="A > B"`)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str], int]] = []
        self.noindex = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ('img', 'source'):
            self.tags.append((tag, {key.lower(): value or '' for key, value in attrs}, self.getpos()[0]))
        if tag != 'meta':
            return
        values = {key.lower(): (value or '').strip().lower() for key, value in attrs}
        if values.get('name') == 'robots':
            directives = [part.strip().split()[0] for part in values.get('content', '').split(',') if part.strip()]
            if 'noindex' in directives:
                self.noindex = True

ICON_CLASS_HINTS = ("icon", "avatar", "logo", "badge", "emoji")


def parse(html: str) -> TagParser:
    parser = TagParser()
    parser.feed(html)
    parser.close()
    return parser


def parse_tags(html: str) -> list[tuple[str, dict[str, str], int]]:
    return parse(html).tags


def is_noindex(html: str) -> bool:
    return parse(html).noindex


def is_decorative_or_icon(attrs: dict[str, str], src: str) -> bool:
    if attrs.get("role") == "presentation":
        return True
    if attrs.get("aria-hidden", "").lower() == "true":
        return True
    if src.lower().endswith(".svg"):
        return True
    cls = attrs.get("class", "").lower()
    if any(hint in cls for hint in ICON_CLASS_HINTS):
        return True
    # Iconos/favicons/emblemas tipicos: ambas dimensiones declaradas y
    # pequenas ya es una senal fuerte de que no es contenido editorial.
    try:
        w = int(attrs.get("width", "0") or 0)
        h = int(attrs.get("height", "0") or 0)
        if 0 < w <= 32 and 0 < h <= 32:
            return True
    except ValueError:
        pass
    return False


def resolve_local(url: str, html_path: Path, root: Path) -> Path | None:
    url = url.strip()
    if not url or url.startswith(("http://", "https://", "data:", "//")):
        return None
    clean = unquote(urlparse(url).path)
    if clean.startswith("/"):
        return root / clean.lstrip("/")
    return (html_path.parent / clean).resolve()


def parse_srcset(value: str) -> list[tuple[str, str]]:
    """Devuelve [(url, descriptor)] -- descriptor puede ser '' si no lo lleva."""
    out = []
    for candidate in value.split(","):
        candidate = candidate.strip()
        if not candidate:
            continue
        parts = candidate.split()
        url = parts[0]
        descriptor = parts[1] if len(parts) > 1 else ""
        out.append((url, descriptor))
    return out


def audit_file(path: Path, root: Path) -> list[str]:
    html = path.read_text(encoding="utf-8", errors="replace")
    parsed = parse(html)  # una sola pasada: robots y etiquetas (dos eran 5-10 min con 32.000 paginas, 24/12)
    if parsed.noindex:
        return []  # el gate cubre superficie publica indexable
    rel = path.relative_to(root).as_posix()
    errors: list[str] = []

    tags = parsed.tags
    for _tag, attrs, line in (t for t in tags if t[0] == 'img'):
        src = attrs.get("src", "")

        if not is_decorative_or_icon(attrs, src):
            if not attrs.get("width") or not attrs.get("height"):
                errors.append(f"{rel}:{line}: MISSING_DIMENSIONS img sin width/height: {src or '(sin src)'}")

        loading = attrs.get("loading", "").lower()
        fetchpriority = attrs.get("fetchpriority", "").lower()
        if loading == "lazy" and fetchpriority == "high":
            errors.append(f"{rel}:{line}: INCOHERENT_LOADING loading=lazy junto a fetchpriority=high: {src}")

        srcset = attrs.get("srcset", "")
        if srcset:
            candidates = parse_srcset(srcset)
            has_width_descriptor = any(d.endswith("w") for _, d in candidates)
            if has_width_descriptor and not attrs.get("sizes"):
                errors.append(f"{rel}:{line}: SRCSET_WITHOUT_SIZES srcset con descriptor 'w' sin sizes: {src or candidates[0][0]}")
            for cand_url, _ in candidates:
                target = resolve_local(cand_url, path, root)
                if target is not None and not target.exists() and not cover_store.stored_file(target, root):
                    errors.append(f"{rel}:{line}: BROKEN_SRCSET_CANDIDATE {cand_url} -> no existe")

    for _tag, attrs, line in (t for t in tags if t[0] == 'source'):
        srcset = attrs.get("srcset", "")
        if not srcset:
            continue
        candidates = parse_srcset(srcset)
        has_width_descriptor = any(d.endswith("w") for _, d in candidates)
        if has_width_descriptor and not attrs.get("sizes"):
            errors.append(f"{rel}:{line}: SRCSET_WITHOUT_SIZES source srcset con descriptor 'w' sin sizes: {candidates[0][0]}")
        for cand_url, _ in candidates:
            target = resolve_local(cand_url, path, root)
            if target is not None and not target.exists() and not cover_store.stored_file(target, root):
                errors.append(f"{rel}:{line}: BROKEN_SRCSET_CANDIDATE (source) {cand_url} -> no existe")

    return errors


def tracked_html(root: Path) -> list[Path]:
    out = arbol_publicado.run(
        ["git", "ls-files", "-z", "*.html"], cwd=root, capture_output=True, text=True, check=True,
    ).stdout
    paths = []
    for rel in out.split("\0"):
        if not rel:
            continue
        p = root / rel
        if any(part in SKIP_PARTS or part.startswith(".preview-dist-") for part in Path(rel).parts):
            continue
        paths.append(p)
    return paths


def _audit(args: tuple[Path, Path]) -> list[str]:
    return audit_file(*args)


def audit_pages(pages: list[Path], root: Path) -> list[str]:
    """Cada pagina es independiente: se reparten entre los nucleos y el informe sale en el mismo orden."""
    trabajo = [(page, root) for page in pages]
    if len(trabajo) < 500:
        return [e for t in trabajo for e in _audit(t)]
    with ProcessPoolExecutor(max_workers=min(4, _os.cpu_count() or 1)) as pool:
        return [e for errores in pool.map(_audit, trabajo, chunksize=100) for e in errores]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--check", action="store_true", help="exit 1 si hay incumplimientos")
    args = ap.parse_args()
    root = Path(args.root).resolve()

    pages = tracked_html(root)
    all_errors = audit_pages(pages, root)

    by_kind: dict[str, int] = {}
    for e in all_errors:
        kind = e.split(": ", 2)[1].split(" ", 1)[0]
        by_kind[kind] = by_kind.get(kind, 0) + 1

    for e in all_errors:
        print(f"ERROR {e}")

    print(f"\nResponsive images check: {len(pages)} paginas publicas revisadas, {len(all_errors)} incumplimiento(s).")
    for kind, count in sorted(by_kind.items()):
        print(f"  {kind}: {count}")

    if args.check and all_errors:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
