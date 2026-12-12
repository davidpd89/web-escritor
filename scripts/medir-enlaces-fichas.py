#!/usr/bin/env python3
"""Mide el enlazado interno de las fichas generadas (libros y autores).

python scripts/medir-enlaces-fichas.py [--root .] [--json salida.json]

Carga todo el HTML de --root, construye el grafo de enlaces internos y calcula, por ficha de libro y de autor:
entrantes, salientes, huerfanas (0 entrantes desde otras paginas), profundidad minima desde la portada (BFS) y
numero de relacionados. Solo lectura; usa la biblioteca estandar.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import deque
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit

DOMAIN = "davidportodiaz.com"
SKIP_DIRS = {"node_modules", ".git", "assets", "tests", "scripts", "data", ".worktrees", "qa", "docs", "lab"}


class Enlaces(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hrefs: list[tuple[str, str]] = []  # (href, contexto)
        self.noindex = False
        self.canonical = None
        self._pila: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and (a.get("name") or "").lower() == "robots" and "noindex" in (a.get("content") or "").lower():
            self.noindex = True
        if tag == "link" and (a.get("rel") or "") == "canonical":
            self.canonical = a.get("href")
        if tag in ("nav", "footer", "header", "section", "aside", "main"):
            self._pila.append((a.get("class") or "") + " " + (a.get("id") or "") + " " + (a.get("aria-label") or ""))
        if tag == "a" and a.get("href"):
            self.hrefs.append((a["href"], " ".join(self._pila[-2:]).lower()))

    def handle_endtag(self, tag):
        if tag in ("nav", "footer", "header", "section", "aside", "main") and self._pila:
            self._pila.pop()


def url_de(root: Path, f: Path) -> str:
    rel = f.relative_to(root).as_posix()
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[: -len("index.html")]
    return "/" + rel


def normalizar(href: str, base: str) -> str | None:
    href, _ = urldefrag(href.strip())
    if not href or href.startswith(("mailto:", "tel:", "javascript:", "data:")):
        return None
    u = urlsplit(urljoin("https://" + DOMAIN + base, href))
    if u.netloc and u.netloc.replace("www.", "") != DOMAIN:
        return None
    p = u.path or "/"
    if p.endswith("/index.html"):
        p = p[: -len("index.html")]
    elif not p.endswith("/") and "." not in p.rsplit("/", 1)[-1]:
        p += "/"
    return p


def tipo(url: str) -> str | None:
    if re.match(r"^/recomendaciones/libros/[^/]+/$", url):
        return "libro"
    if re.match(r"^/recomendaciones/autores/[^/]+/$", url):
        return "autor"
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    root = args.root.resolve()
    paginas: dict[str, Enlaces] = {}
    for f in root.rglob("*.html"):
        rel = f.relative_to(root).parts
        if rel[0] in SKIP_DIRS:
            continue
        try:
            p = Enlaces()
            p.feed(f.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        paginas[url_de(root, f)] = p
    grafo: dict[str, set[str]] = {u: set() for u in paginas}
    entrantes: dict[str, set[str]] = {u: set() for u in paginas}
    relacionados: dict[str, int] = {}
    for u, p in paginas.items():
        n_rel = 0
        for href, ctx in p.hrefs:
            d = normalizar(href, u)
            if not d or d == u or d not in paginas:
                continue
            grafo[u].add(d)
            entrantes[d].add(u)
            if tipo(u) == "libro" and tipo(d) == "libro" and any(k in ctx for k in ("relacion", "related", "similar", "tambien")):
                n_rel += 1
        relacionados[u] = n_rel
    dist = {"/": 0}
    cola = deque(["/"])
    while cola:
        u = cola.popleft()
        for v in grafo.get(u, ()):
            if v not in dist:
                dist[v] = dist[u] + 1
                cola.append(v)
    informe: dict = {"paginas_html": len(paginas)}
    for t in ("libro", "autor"):
        urls = sorted(u for u in paginas if tipo(u) == t)
        if not urls:
            informe[t] = {"total": 0}
            continue
        ent = [len(entrantes[u]) for u in urls]
        sal = [len(grafo[u]) for u in urls]
        prof = [dist[u] for u in urls if u in dist]
        informe[t] = {
            "total": len(urls),
            "entrantes_min_mediana_max": [min(ent), statistics.median(ent), max(ent)],
            "salientes_min_mediana_max": [min(sal), statistics.median(sal), max(sal)],
            "huerfanas_0_entrantes": sum(1 for e in ent if e == 0),
            "con_1_entrante": sum(1 for e in ent if e == 1),
            "inalcanzables_desde_portada": len(urls) - len(prof),
            "profundidad_max": max(prof) if prof else None,
            "profundidad_distribucion": {str(k): prof.count(k) for k in sorted(set(prof))},
            "relacionados_min_mediana_max": [min(relacionados[u] for u in urls), statistics.median(relacionados[u] for u in urls), max(relacionados[u] for u in urls)],
            "sin_relacionados": sum(1 for u in urls if relacionados[u] == 0),
            "noindex": sum(1 for u in urls if paginas[u].noindex),
            "ejemplos_huerfanas": [u for u in urls if not entrantes[u]][:5],
        }
    print(json.dumps(informe, indent=2, ensure_ascii=False))
    if args.json:
        args.json.write_text(json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
