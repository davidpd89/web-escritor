#!/usr/bin/env python3
"""Internal link graph checker for the static site.

Reports broken internal page links, links whose only text is generic («Ver ficha»),
orphan indexable pages, missing canonicals and canonical collisions. Uses ERROR / WARNING / INFO severities.

Does not treat assets, feeds, legal/utility pages or noindex routes as graph errors.
See 27_REPOSITORIOS_Y_MEJORAS_IMPLEMENTABLES_2026-08-16.md §14.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

DOMAIN = "https://davidportodiaz.com"

EXCLUDE_DIRS = {
    "node_modules",
    ".git",
    "assets",
    "images",
    "videos",
    "android",
    "tests",
    "_tools",
    "_reddit",
    "_david",
    "WEB DAVID PORTO nuevas ideas",
    "press-kit",
    "data",
    ".preview-dist",
    "dist",
    ".claude",
    # Copias locales ignoradas por git (árbol base de local-ci, worktrees): no son la web.
    ".local",
    ".worktrees",
}

ASSET_EXTENSIONS = {
    ".css",
    ".js",
    ".mjs",
    ".json",
    ".xml",
    ".txt",
    ".webp",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".woff",
    ".woff2",
    ".ico",
    ".zip",
    ".ics",
    ".pdf",
}

ORPHAN_OK_PATHS = {
    "/",
    "/privacidad",
    "/aviso-legal",
    "/offline.html",
    "/samuel-entre-mundos.html",
    "/sitemap.xml",
    "/robots.txt",
    "/llms.txt",
    "/llms-full.txt",
    "/humans.txt",
    "/manifest.json",
    "/cuaderno/feed.xml",
}

ORPHAN_OK_PREFIXES = (
    "/ai/",
    "/assets/",
)


class Finding:
    __slots__ = ("level", "category", "message")

    def __init__(self, level: str, category: str, message: str):
        self.level = level
        self.category = category
        self.message = message


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def should_skip_file(path: Path, root: Path) -> bool:
    rel = path.relative_to(root)
    if any(part in EXCLUDE_DIRS or part.startswith(".preview-dist-") for part in rel.parts):
        return True
    if path.name.lower() in {"offline.html", "404.html"}:
        return True
    lower = path.name.lower()
    if lower.endswith((".example.html", ".template.html", ".component.html")):
        return True
    return False


def extract_canonical(text: str) -> str | None:
    m = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*>', text, flags=re.I)
    if not m:
        return None
    h = re.search(r'href=["\']([^"\']+)["\']', m.group(0), flags=re.I)
    return h.group(1).strip() if h else None


def extract_og_url(text: str) -> str | None:
    m = re.search(r'<meta[^>]+property=["\']og:url["\'][^>]*>', text, flags=re.I)
    if not m:
        return None
    c = re.search(r'content=["\']([^"\']+)["\']', m.group(0), flags=re.I)
    return html.unescape(c.group(1)).strip() if c else None


def uppercase_path(url: str | None) -> bool:
    """Ruta interna con mayúsculas. Todas las URL del sitio son minúsculas y el alojamiento distingue mayúsculas:
    «/Recomendaciones/» es un 404 (assets/404-redirect.js solo rescata al lector, no a buscadores ni a quien comparte).
    Solo mira la ruta: query y fragmento pueden llevar mayúsculas. Los externos no cuentan."""
    if not url or url.startswith(("mailto:", "tel:", "javascript:", "//")):
        return False
    if url.startswith(("http://", "https://")):
        if not url.startswith(DOMAIN):
            return False
    elif not url.startswith("/"):
        return False
    return any(ch.isupper() for ch in urlparse(url).path)


def sitemap_locs(root: Path) -> list[tuple[str, str]]:
    """(fichero, <loc>) de los sitemaps de la raíz: sitemap*.xml y editoriales-sitemap.xml (generados, pueden no estar)."""
    out = []
    for f in sorted(set(root.glob("sitemap*.xml")) | set(root.glob("*-sitemap.xml"))):
        out += [(f.name, html.unescape(loc).strip()) for loc in re.findall(r"<loc>([^<]+)</loc>", read_text(f))]
    return out


def has_noindex(text: str) -> bool:
    m = re.search(r'<meta[^>]+name=["\']robots["\'][^>]*>', text, flags=re.I)
    if not m:
        return False
    c = re.search(r'content=["\']([^"\']+)["\']', m.group(0), flags=re.I)
    return bool(c and "noindex" in c.group(1).lower())


def extract_anchor_links(text: str) -> list[str]:
    links = []
    for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\']', text, flags=re.I):
        # The footer email link is numeric-character-reference obfuscated
        # (&#109;&#97;...) so bots scraping raw HTML can't lift a plain
        # mailto: address; decode before classifying so it still resolves
        # as the mailto: link it renders as, not a bogus relative path.
        href = html.unescape(m.group(1).strip())
        if not href or href.startswith("#"):
            continue
        links.append(href.split("#", 1)[0])
    return links


# Textos que no dicen adónde lleva el enlace. Sin aria-label a propósito: Google toma el texto del enlace.
GENERIC_ANCHOR = re.compile(
    r"(?:ver(?: (?:la )?ficha| más| todos?| todas?| libro| detalles?)?|ficha|más(?: información| detalles)?|leer(?: más)?"
    r"|saber más|abrir|entrar|ir|aquí|haz clic(?: aquí)?|enlace|click here|read more|more)", re.I)
# Si el enlace no contiene ninguna de estas palabras no puede ser genérico: evita limpiar los cientos de cada página.
GENERIC_HINT = re.compile(r"\b(?:ver|ficha|más|leer|abrir|entrar|ir|aquí|enlace|here|more)\b", re.I)
ANCHOR = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.I | re.S)
ANCHOR_HREF = re.compile(r"""\bhref=["']([^"']+)["']""", re.I)
IMG_ALT = re.compile(r'<img\b[^>]*\balt="([^"]*)"', re.I)
TAG = re.compile(r"<[^>]+>")
NOT_CONTENT = re.compile(r"<(script|template|style)\b.*?</\1>", re.S)


H1 = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.I | re.S)


def plain_text(inner: str) -> str:
    text = html.unescape(TAG.sub(" ", inner) + " " + " ".join(IMG_ALT.findall(inner)))
    return re.sub(r"[\W_]+", " ", text.replace("(otra pestaña)", " ")).strip()


@lru_cache(maxsize=65536)
def generic_anchor(inner: str) -> str:
    """El texto del enlace si es genérico; si no, «». Cuentan el texto oculto a la vista y el alt de las imágenes."""
    if not GENERIC_HINT.search(inner):
        return ""
    text = plain_text(inner)
    return text if GENERIC_ANCHOR.fullmatch(text) else ""


def names_target(name: str, target: Path | None) -> bool:
    """True si ese texto es el nombre real del destino (su h1): el libro «Aquí» de Coetzee se enlaza como «Aquí»."""
    h1 = H1.search(read_text(target)) if target else None
    if h1 is None:
        return False
    return plain_text(h1.group(1)).casefold() == name.casefold()


def generic_only_links(text: str) -> list[tuple[str, str]]:
    """(href, texto) de los destinos internos que esta página solo enlaza con textos genéricos.

    Basta un enlace descriptivo al mismo destino en la página: «Ver ficha» al pie de una tarjeta cuyo título ya
    enlaza la ficha no pierde nada. En el catálogo el título abre Amazon y «Ver ficha» era el único enlace interno
    (29/12/2026), por eso lleva el nombre del libro dentro (ficha_link en build-reading-catalogue.py)."""
    anchors = [(attrs, generic_anchor(inner)) for attrs, inner in ANCHOR.findall(NOT_CONTENT.sub("", text))]
    if not any(name for _, name in anchors):
        return []
    names: dict[str, list[str]] = defaultdict(list)
    for attrs, name in anchors:
        h = ANCHOR_HREF.search(attrs)
        link = html.unescape(h.group(1).strip()).split("#", 1)[0].removeprefix(DOMAIN) if h else ""
        if link.startswith("/") and not link.startswith("//"):
            names[link].append(name)
    return [(link, found[0]) for link, found in names.items() if all(found) and not is_asset_link(link)]


def is_asset_link(link: str) -> bool:
    if link.startswith(("mailto:", "tel:", "javascript:")):
        return True
    path = link
    if link.startswith(DOMAIN):
        path = urlparse(link).path
    elif link.startswith("/"):
        path = link
    else:
        return False
    if path.startswith("/assets/"):
        return True
    if "?" in path:
        path = path.split("?", 1)[0]
    return Path(path).suffix.lower() in ASSET_EXTENSIONS


def resolve_link(src_path: Path, link: str, root: Path) -> str | None:
    if is_asset_link(link):
        return None
    if link.startswith("http://") or link.startswith("https://"):
        if not link.startswith(DOMAIN):
            return None
        return link
    if link.startswith("//"):
        link = "https:" + link
        if not link.startswith(DOMAIN):
            return None
        return link
    if link.startswith("/"):
        return DOMAIN.rstrip("/") + link
    # relative path: resolve against the source file, then express as a
    # domain-relative URL so url_to_file() can handle it uniformly.
    try:
        target_path = (src_path.parent / link).resolve()
    except (OSError, ValueError):
        return None
    try:
        rel = target_path.relative_to(root)
    except ValueError:
        return None
    return DOMAIN.rstrip("/") + "/" + str(rel).replace("\\", "/")


def url_to_file(root: Path, url: str) -> Path | None:
    if not url.startswith(DOMAIN):
        return None
    suffix = url[len(DOMAIN) :]
    if not suffix or suffix == "/":
        candidate = root / "index.html"
        return candidate if candidate.exists() else None
    if suffix.endswith("/"):
        candidate = root / suffix.lstrip("/") / "index.html"
    elif suffix.endswith(".html"):
        candidate = root / suffix.lstrip("/")
    else:
        candidate = root / (suffix.lstrip("/") + "/index.html")
        if candidate.exists():
            return candidate
        candidate = root / (suffix.lstrip("/") + ".html")
    return candidate if candidate.exists() else None


def link_target(src: Path, link: str, root: Path) -> tuple[str | None, bool, str | None]:
    """(URL resuelta o None si no se comprueba, ¿ruta con mayúsculas?, fichero de destino o None si está roto)."""
    resolved = resolve_link(src, link, root)
    if not resolved:
        return None, False, None
    target = url_to_file(root, resolved)
    if target is None and resolved.endswith("/"):
        target = url_to_file(root, resolved + "index.html")
    if target is None and not resolved.endswith(".html"):
        target = url_to_file(root, resolved.rstrip("/") + "/")
    return resolved, uppercase_path(resolved), str(target.resolve()) if target else None


def canonical_to_path(canonical: str | None, fallback: Path, root: Path) -> str:
    if canonical:
        if canonical.startswith(DOMAIN):
            f = url_to_file(root, canonical.rstrip("/") + ("" if canonical.endswith(".html") else ""))
            if canonical.endswith("/"):
                f = url_to_file(root, canonical)
            if f:
                return str(f.resolve())
        if canonical.startswith("/"):
            f = url_to_file(root, DOMAIN + canonical)
            if f:
                return str(f.resolve())
    return str(fallback.resolve())


def orphan_allowed(canonical: str | None, path: Path, root: Path) -> bool:
    if canonical:
        if canonical in ORPHAN_OK_PATHS or canonical.rstrip("/") + "/" in ORPHAN_OK_PATHS:
            return True
        for prefix in ORPHAN_OK_PREFIXES:
            if canonical.startswith(DOMAIN + prefix) or canonical.startswith(prefix):
                return True
    rel = "/" + str(path.relative_to(root)).replace("\\", "/")
    if rel.endswith("/index.html"):
        rel = rel[: -len("index.html")] or "/"
    elif rel.endswith(".html"):
        rel = "/" + path.name if path.parent == root else rel
    return rel in ORPHAN_OK_PATHS


def short(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except Exception:
        return str(path)


def main() -> int:
    ap = argparse.ArgumentParser(description="Check internal HTML link graph")
    ap.add_argument("--root", default=".", help="site root")
    ap.add_argument("--report", action="store_true", help="show inbound/outbound counts")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    files = [p for p in root.rglob("*.html") if not should_skip_file(p, root)]

    pages: dict[str, dict] = {}
    noindex_pages: list[str] = []

    for f in files:
        txt = read_text(f)
        if has_noindex(txt):
            noindex_pages.append(short(f, root))
            continue
        canonical = extract_canonical(txt)
        key = canonical_to_path(canonical, f, root)
        pages[key] = {
            "path": f,
            "canonical": canonical,
            "og_url": extract_og_url(txt),
            "links": extract_anchor_links(txt),
            "generic": generic_only_links(txt),
        }

    incoming: dict[str, list[str]] = defaultdict(list)
    findings: list[Finding] = []
    # Millones de enlaces a unos miles de destinos: el disco se mira una vez por destino (30/12/2026: con 81.000
    # páginas y una consulta por enlace, el control no acababa en 1.200 s).
    targets: dict[str | tuple[Path, str], tuple[str | None, bool, str | None]] = {}

    for key, meta in pages.items():
        src = meta["path"]
        for link, name in meta["generic"]:
            if names_target(name, url_to_file(root, DOMAIN + link.split("?", 1)[0])):
                continue
            findings.append(Finding("ERROR", "generic-anchor", f"{short(src, root)} -> {link} solo como «{name}»"))
        for link in meta["links"]:
            # Solo un enlace relativo depende de la página que lo lleva.
            where = link if link.startswith(("/", "http://", "https://")) else (src.parent, link)
            if where not in targets:
                targets[where] = link_target(src, link, root)
            resolved, uppercase, tkey = targets[where]
            if not resolved:
                continue
            if uppercase:
                findings.append(Finding("ERROR", "uppercase-path", f"{short(src, root)} -> {link}"))
            if tkey:
                incoming[tkey].append(key)
            else:
                if not is_asset_link(link):
                    findings.append(
                        Finding(
                            "ERROR",
                            "broken",
                            f"{short(src, root)} -> {link} (resolved: {resolved})",
                        )
                    )

    for key, meta in pages.items():
        canon = meta["canonical"]
        path = meta["path"]
        for kind, url in (("canonical", canon), ("og:url", meta["og_url"])):
            if uppercase_path(url):
                findings.append(Finding("ERROR", "uppercase-path", f"{short(path, root)} {kind}: {url}"))
        if not canon:
            findings.append(
                Finding("WARNING", "missing-canonical", short(path, root))
            )
        if key not in incoming and not orphan_allowed(canon, path, root):
            label = canon or short(path, root)
            findings.append(
                Finding("WARNING", "orphan", f"{short(path, root)} ({label})")
            )

    for name, loc in sitemap_locs(root):
        if uppercase_path(loc):
            findings.append(Finding("ERROR", "uppercase-path", f"{name} <loc>: {loc}"))

    canon_map: dict[str, list[str]] = defaultdict(list)
    for key, meta in pages.items():
        if meta["canonical"]:
            canon_map[meta["canonical"]].append(short(meta["path"], root))
    for canon, paths in canon_map.items():
        if len(paths) > 1:
            findings.append(
                Finding(
                    "ERROR",
                    "canonical-collision",
                    f"{canon} claimed by: {', '.join(paths)}",
                )
            )

    if noindex_pages:
        findings.append(
            Finding(
                "INFO",
                "noindex-skipped",
                f"{len(noindex_pages)} pages excluded (noindex): {', '.join(noindex_pages[:8])}"
                + (" …" if len(noindex_pages) > 8 else ""),
            )
        )

    print("INTERNAL GRAPH REPORT")
    print(f"Files scanned: {len(files)}")
    print(f"Indexable pages: {len(pages)}")

    for level in ("ERROR", "WARNING", "INFO"):
        items = [f for f in findings if f.level == level]
        if not items:
            continue
        print(f"\n{level} ({len(items)}):")
        for item in items[:200]:
            print(f"  [{item.category}] {item.message}")
        if len(items) > 200:
            print(f"  … and {len(items) - 200} more")

    if args.report:
        print("\nINBOUND COUNTS (indexable):")
        for key in sorted(pages, key=lambda k: short(Path(k), root)):
            count = len(incoming.get(key, []))
            print(f"  {count:3d}  {short(Path(key), root)}")

    errors = sum(1 for f in findings if f.level == "ERROR")
    warnings = sum(1 for f in findings if f.level == "WARNING")
    print(f"\nSummary: {errors} error(s), {warnings} warning(s)")
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
