#!/usr/bin/env python3
"""Deterministic sitemap generator for web-escritor.

Writes sitemap.xml using HTTPS canonical domain https://davidportodiaz.com.

sitemap.xml is a <sitemapindex> of children sitemap-<group>.xml (02/12/2026): the protocol caps each file at
50,000 URLs and 50 MB and the catalogue grows every night. Books are grouped by the first character of their slug,
so a new book only touches its own child; any child that would pass MAX_URLS or MAX_BYTES is split into numbered
parts automatically, so the limit can never block a build. Read it with scripts/sitemap_urls.py or
qa/sitemap-urls.mjs, never by searching <url> in sitemap.xml.
Rules (see 27_REPOSITORIOS_Y_MEJORAS_IMPLEMENTABLES_2026-08-16.md §13):
- noindex pages are excluded;
- drafts, examples and local-only folders are excluded;
- canonical URL wins; deduplicate by loc;
- lastmod comes from JSON-LD dateModified when present and parseable;
- omit lastmod when no reliable editorial date exists (never use file mtime);
- output is deterministic; --check compares without writing.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reparto import repartir  # noqa: E402  (las páginas, entre los núcleos de la máquina)

_PUBLISHER = None


def _publisher():
    global _PUBLISHER
    if _PUBLISHER is None:
        spec = importlib.util.spec_from_file_location(
            "sitemap_publisher_allowlist", Path(__file__).resolve().with_name("build-public-dist.py")
        )
        _PUBLISHER = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_PUBLISHER)
    return _PUBLISHER


DOMAIN = "https://davidportodiaz.com"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
# Well under the protocol limits (50,000 URLs, 50 MB per file): splitting is automatic, never an error.
# Lotes de 2.000 URLs (decisión 12/12/2026: 1.000-2.000 por hijo); el índice lleva el lastmod más reciente de cada hijo.
MAX_URLS = 2_000
MAX_BYTES = 40 * 1024 * 1024
CHILD_GLOB = "sitemap-*.xml"

EXCLUDE_DIRS = {
    "node_modules",
    ".git",
    "assets",
    "images",
    "videos",
    "android",
    "tests",
    "lab",  # Preview/prototipos: excluir siempre, aunque falte meta noindex
    "_tools",
    "_reddit",
    "_david",
    "WEB DAVID PORTO nuevas ideas",
    "press-kit",
    "data",
    ".preview-dist",
    "dist",
}

SKIP_BASENAMES = {
    "offline.html",
    "404.html",
}

SKIP_SUFFIXES = (
    ".example.html",
    ".template.html",
    ".component.html",
    ".generated.example.html",
    ".integration.example.html",
)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def extract_meta(text: str):
    canonical = None
    m = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*>', text, flags=re.I)
    if m:
        h = re.search(r'href=["\']([^"\']+)["\']', m.group(0), flags=re.I)
        if h:
            canonical = h.group(1).strip()

    noindex = False
    for r in re.finditer(r'<meta\b[^>]*>', text, flags=re.I):
        if not re.search(r'\bname\s*=\s*(?:["\']\s*robots\s*["\']|robots(?=[\s/>]))', r.group(0), flags=re.I):
            continue
        c = re.search(r'\bcontent\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'>]+))', r.group(0), flags=re.I)
        val = (c.group(1) or c.group(2) or c.group(3) or "") if c else ""
        if "noindex" in {directive.strip().lower() for directive in val.split(",")}:
            noindex = True
            break

    date_modified = extract_date_modified(text)
    return canonical, noindex, date_modified


def extract_date_modified(text: str):
    best = None
    for js in re.finditer(
        r'<script[^>]+type\s*=\s*["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        text,
        flags=re.I | re.S,
    ):
        try:
            data = json.loads(js.group(1).strip())
        except Exception:
            continue
        pending = [data]
        while pending:
            node = pending.pop()
            if isinstance(node, list):
                pending.extend(reversed(node))
                continue
            if not isinstance(node, dict):
                continue
            dm = node.get("dateModified")
            if isinstance(dm, str) and dm.strip():
                best = dm.strip()
                node_type = node.get("@type")
                if isinstance(node_type, str):
                    node_type = [node_type]
                if isinstance(node_type, list) and any(
                    kind in ("WebPage", "Article", "BlogPosting")
                    for kind in node_type
                ):
                    return best
            graph = node.get("@graph")
            if isinstance(graph, (list, dict)):
                pending.append(graph)
    return best


def normalize_lastmod(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            return None
        return value
    try:
        if value.endswith("Z"):
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        return None


def normalize_canonical(canonical: str | None, root: Path, path: Path) -> str | None:
    if canonical:
        if canonical.startswith("//"):
            canonical = "https:" + canonical
        if canonical.startswith("http://"):
            canonical = "https://" + canonical[len("http://") :]
        if canonical.startswith("https://"):
            try:
                parsed = urlsplit(canonical)
                if (
                    parsed.scheme != "https"
                    or parsed.hostname != "davidportodiaz.com"
                    or parsed.username is not None
                    or parsed.password is not None
                    or parsed.port is not None
                ):
                    return None
            except ValueError:
                return None
            cpath = parsed.path
            return (DOMAIN + cpath).rstrip("/") + ("/" if cpath.endswith("/") else "")
        if canonical.startswith("/"):
            cpath = urlsplit(canonical).path
            return (DOMAIN + cpath).rstrip("/") + ("/" if cpath.endswith("/") else "")
        if "://" in canonical or canonical.startswith(("javascript:", "data:", "mailto:")):
            return None

    rel = "/" + str(path.relative_to(root)).replace("\\", "/")
    if rel.endswith("/index.html"):
        rel = rel[: -len("index.html")] or "/"
    elif rel.endswith(".html"):
        rel = rel[:-5]
    if not rel.endswith("/") and rel != "/":
        pass
    return DOMAIN + rel if rel != "/" else DOMAIN + "/"


def should_skip_file(path: Path, root: Path) -> bool:
    rel = path.relative_to(root)
    if any(part in EXCLUDE_DIRS or part.startswith('.') for part in rel.parts[:-1]):
        return True
    name = path.name.lower()
    if name in SKIP_BASENAMES:
        return True
    if name == "feed.xml":
        return True
    lower = path.name.lower()
    if any(lower.endswith(sfx) for sfx in SKIP_SUFFIXES):
        return True
    if path.suffix.lower() != ".html":
        return True
    # Reuse the publisher allowlist for nested documents: never announce
    # HTML that the public artifact would not contain. Only applies to a real
    # site root (has index.html); bare fixtures are filtered by noindex only.
    if (root / "index.html").is_file() and not _publisher().is_publishable(rel.as_posix(), root):
        return True
    return False


def collect_urls(root: Path) -> dict[str, str | None]:
    urls: dict[str, str | None] = {}
    # Prune local browser profiles, worktrees and build output before walking.
    # Filtering only after rglob traversed those trees and leaked debug pages.
    candidates = []
    for directory, folders, files in os.walk(root):
        folders[:] = sorted(f for f in folders if f not in EXCLUDE_DIRS and not f.startswith('.'))
        candidates.extend(Path(directory) / f for f in files if f.endswith('.html'))

    def entrada(path: Path) -> tuple[str, str | None] | None:
        if should_skip_file(path, root):
            return None
        canonical, noindex, date_modified = extract_meta(read_text(path))
        if noindex:
            return None
        loc = normalize_canonical(canonical, root, path)
        if not loc or loc.startswith(DOMAIN + "/WEB DAVID PORTO"):
            return None
        return loc, normalize_lastmod(date_modified)

    for hallada in repartir(sorted(candidates), entrada):
        if hallada is None:
            continue
        loc, lastmod = hallada
        if loc in urls:
            prev = urls[loc]
            if lastmod and prev:
                urls[loc] = max(lastmod, prev)
            elif lastmod and not prev:
                urls[loc] = lastmod
        else:
            urls[loc] = lastmod
    return dict(sorted(urls.items()))


def render_xml(urls: dict[str, str | None]) -> str:
    urlset = ET.Element("urlset", xmlns=NS)
    for loc, lastmod in urls.items():
        url = ET.SubElement(urlset, "url")
        ET.SubElement(url, "loc").text = loc
        if lastmod:
            ET.SubElement(url, "lastmod").text = lastmod
    xml_bytes = ET.tostring(urlset, encoding="utf-8", xml_declaration=True)
    return xml_bytes.decode("utf-8")


def normalize_xml(text: str) -> str:
    return re.sub(r">\s+<", "><", text.strip())


def parse_existing(path: Path) -> dict[str, str | None]:
    """URLs y lastmod publicados en `path` (índice o urlset), vía el lector único."""
    if not path.exists():
        return {}
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import sitemap_urls
    try:
        return sitemap_urls.read(path.parent, path.name)
    except (ET.ParseError, OSError, ValueError):
        return {}


def group_of(loc: str) -> str:
    """Child sitemap of a URL. Stable: a URL never changes group while its path stays the same."""
    path = urlsplit(loc).path
    m = re.match(r"^/recomendaciones/libros/([^/])", path)
    if m:
        c = m.group(1).lower()
        if "a" <= c <= "z":
            return f"libros-{c}"
        return "libros-num" if c.isdigit() else "libros-otros"
    if path.startswith("/recomendaciones/autores/"):
        return "autores"
    if path.startswith(("/recomendaciones/editoriales/", "/editoriales/")):
        return "editoriales"
    return "paginas"


def split_groups(urls: dict[str, str | None], max_urls: int = MAX_URLS, max_bytes: int = MAX_BYTES) -> dict[str, dict[str, str | None]]:
    """{nombre de hijo: urls}. A group over the limits becomes <group>, <group>-2, <group>-3..."""
    groups: dict[str, dict[str, str | None]] = {}
    for loc, lastmod in urls.items():
        groups.setdefault(group_of(loc), {})[loc] = lastmod
    out: dict[str, dict[str, str | None]] = {}
    for name in sorted(groups):
        items = list(groups[name].items())
        parts: list[list[tuple[str, str | None]]] = [[]]
        size = 0
        for loc, lastmod in items:
            entry = len(loc) + (len(lastmod) if lastmod else 0) + 64
            if parts[-1] and (len(parts[-1]) >= max_urls or size + entry > max_bytes):
                parts.append([])
                size = 0
            parts[-1].append((loc, lastmod))
            size += entry
        for i, part in enumerate(parts, 1):
            out[f"sitemap-{name}.xml" if i == 1 else f"sitemap-{name}-{i}.xml"] = dict(part)
    return out


def render_index(children: dict[str, dict[str, str | None]]) -> str:
    index = ET.Element("sitemapindex", xmlns=NS)
    for name, urls in children.items():
        node = ET.SubElement(index, "sitemap")
        ET.SubElement(node, "loc").text = f"{DOMAIN}/{name}"
        dates = [d for d in urls.values() if d]
        if dates:
            ET.SubElement(node, "lastmod").text = max(dates)
    return ET.tostring(index, encoding="utf-8", xml_declaration=True).decode("utf-8")


def render_files(urls: dict[str, str | None], index_name: str = "sitemap.xml") -> dict[str, str]:
    """{fichero: contenido}: el índice y sus hijos, en la misma carpeta."""
    children = split_groups(urls)
    files = {index_name: render_index(children)}
    files.update({name: render_xml(child) for name, child in children.items()})
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate deterministic sitemap.xml (index) and its sitemap-*.xml children")
    ap.add_argument("--root", default=".", help="site root to scan")
    ap.add_argument("--output", default="sitemap.xml", help="index file; children go next to it")
    ap.add_argument("--check", action="store_true", help="compare with existing output; exit 2 if different")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    output = Path(args.output).resolve()
    folder = output.parent
    urls = collect_urls(root)
    files = render_files(urls, output.name)
    stale = sorted(p for p in folder.glob(CHILD_GLOB) if p.name not in files)

    if args.check:
        differ = [name for name, text in files.items()
                  if not (folder / name).is_file()
                  or normalize_xml((folder / name).read_text(encoding="utf-8")) != normalize_xml(text)]
        if differ or stale:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import sitemap_urls
            try:
                old = sitemap_urls.read(folder, output.name)
            except (OSError, ValueError, ET.ParseError):
                old = {}
            added = sorted(set(urls) - set(old))
            removed = sorted(set(old) - set(urls))
            changed = sorted(loc for loc in set(urls) & set(old) if urls[loc] != old[loc])
            print("SITEMAP OUTDATED", file=sys.stderr)
            print(f"  files ({len(differ)}): {', '.join(differ[:10])}", file=sys.stderr)
            if stale:
                print(f"  stale children: {', '.join(p.name for p in stale)}", file=sys.stderr)
            if added:
                print(f"  added ({len(added)}):", ", ".join(added[:10]), file=sys.stderr)
            if removed:
                print(f"  removed ({len(removed)}):", ", ".join(removed[:10]), file=sys.stderr)
            if changed:
                print(f"  lastmod changed ({len(changed)}):", ", ".join(changed[:10]), file=sys.stderr)
            return 2
        print(f"SITEMAP OK: {len(urls)} URLs in {len(files) - 1} children")
        return 0

    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    for path in stale:
        path.unlink()
    print(f"GENERATED: {len(urls)} URLs in {len(files) - 1} children -> {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
