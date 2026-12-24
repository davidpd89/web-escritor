#!/usr/bin/env python3
"""Genera `assets/page-order.generated.js`: el orden de las fichas hermanas de cada familia.

`assets/v1-editorial-interior-v4.js` lo lee para pintar al final de cada ficha un
pie «Anterior · Índice · Siguiente» (editoriales, libros y autores recomendados,
herramientas, Cuaderno, Atlas literario). Es un script estático y no un JSON porque la CSP de las fichas es
`connect-src 'none'` (no permite fetch) pero sí scripts propios. Las páginas no cambian cuando se añade una ficha, solo este índice, y una ficha que
todavía no figura en él simplemente no muestra el pie.

Orden: alfabético por título donde no hay un orden editorial (editoriales,
libros, autores) y el orden del propio índice de la familia donde sí lo hay
(herramientas, Cuaderno, Atlas). Los libros de una saga van seguidos y en su
orden de lectura (scripts/orden_sagas.py), en el sitio de su primera entrega.

Uso:
  python scripts/build-page-order.py           # escribe assets/page-order.generated.js
  python scripts/build-page-order.py --check   # falla si el fichero no está al día
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import orden_sagas  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("PAGE_ORDER_ROOT") or REPO)
OUTPUT = ROOT / "assets" / "page-order.generated.js"
PREFIX = "/* Generado por scripts/build-page-order.py: no editar a mano. */\nwindow.DP_PAGE_ORDER="
SUFFIX = ";\n"
PART_PREFIX = "/* Generado por scripts/build-page-order.py: no editar a mano. */\nwindow.DP_PAGE_ORDER_PART="
# Cada ficha descarga solo su trozo: 512 ficheros con los vecinos de las rutas cuyo hash cae en él.
PARTS_DIR = ROOT / "recomendaciones" / "page-order"
PARTS_URL = "/recomendaciones/page-order/"
BUCKETS = 512
MAX_PART_BYTES = 64 * 1024

# prefix, hub label, order ("alpha" | "hub"), pages that are sub-hubs and not siblings
FAMILIES = (
    ("/editoriales/", "Editoriales", "alpha", ()),
    ("/recomendaciones/libros/", "Libros recomendados", "alpha", ()),
    ("/recomendaciones/autores/", "Autores recomendados", "alpha", ()),
    ("/recomendaciones/editoriales/", "Editoriales de los libros", "alpha", ()),
    ("/herramientas/", "Herramientas", "hub", ()),
    ("/cuaderno/", "Cuaderno", "hub", ("temas",)),
    ("/atlas-literario/", "Atlas literario", "hub", ()),
)
H1 = re.compile(r"<h1\b[^>]*>([\s\S]*?)</h1>", re.I)
TAG = re.compile(r"<[^>]+>")
NOINDEX = re.compile(r'<meta[^>]+name="robots"[^>]+content="[^"]*noindex', re.I)


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", text))).strip()


MAX_TITLE = 160


def shorten(title: str) -> str:
    """Rótulo del pie: un título académico de 200+ caracteres se corta en palabra y lleva elipsis."""
    if len(title) <= MAX_TITLE:
        return title
    return title[:MAX_TITLE].rsplit(" ", 1)[0].rstrip(" ,;:.-") + "…"


def sort_key(title: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFD", title.casefold()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", "", plain).strip()


def family_pages(prefix: str, skip: tuple[str, ...]) -> dict[str, str]:
    base = ROOT / prefix.strip("/")
    pages: dict[str, str] = {}
    for folder in sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []:
        index = folder / "index.html"
        if folder.name in skip or not index.is_file():
            continue
        text = index.read_text(encoding="utf-8")
        match = H1.search(text)
        if NOINDEX.search(text) or not match or not clean(match.group(1)):
            continue
        pages[f"{prefix}{folder.name}/"] = shorten(clean(match.group(1)))
    return pages


def hub_order(prefix: str) -> list[str]:
    hub = ROOT / prefix.strip("/") / "index.html"
    if not hub.is_file():
        return []
    seen: list[str] = []
    for href in re.findall(r'href="([^"#?]+)', hub.read_text(encoding="utf-8")):
        if href.startswith(prefix) and href != prefix and href not in seen:
            seen.append(href if href.endswith("/") else href + "/")
    return seen


def con_sagas(ranked: list[str], sagas: list) -> tuple[list[str], dict[str, str]]:
    """(orden con cada saga seguida, {edición repetida: la que la representa}).

    La saga ocupa el sitio de su primera entrega con página. De cada entrega representa una edición; las demás van
    detrás de ella y comparten sus vecinos: «Siguiente» lleva a la entrega siguiente, no a otra edición de la misma."""
    paginas, bloque, repetidas = set(ranked), {}, {}
    for entregas in sagas:
        vivas = [e for e in ([h for h in ediciones if h in paginas] for ediciones in entregas) if e]
        if len(vivas) < 2:
            continue
        bloque[vivas[0][0]] = [h for e in vivas for h in e]
        repetidas.update({h: e[0] for e in vivas for h in e[1:]})
    movidas = {h for hrefs in bloque.values() for h in hrefs}
    orden: list[str] = []
    for h in ranked:
        orden += bloque.get(h, [] if h in movidas else [h])
    return orden, repetidas


def build() -> dict:
    families = []
    for prefix, label, order, skip in FAMILIES:
        pages = family_pages(prefix, skip)
        if len(pages) < 2:
            continue
        if order == "hub":
            ranked = [h for h in hub_order(prefix) if h in pages]
            ranked += sorted((h for h in pages if h not in ranked), key=lambda h: sort_key(pages[h]))
        else:
            ranked = sorted(pages, key=lambda h: (sort_key(pages[h]), h))
        repetidas: dict[str, str] = {}
        if prefix == "/recomendaciones/libros/":
            ranked, repetidas = con_sagas(ranked, orden_sagas.del_repositorio(REPO))
        families.append({"prefix": prefix, "repetidas": repetidas, "hub": {"href": prefix if prefix != "/recomendaciones/libros/" else "/recomendaciones/", "label": label},
                         "items": [[href, pages[href]] for href in ranked]})
    return {"schema_version": 1, "families": families}


def bucket_of(href: str, buckets: int = BUCKETS) -> int:
    """FNV-1a de 32 bits sobre las unidades UTF-16 de la ruta; assets/v1-editorial-interior-v4.js calcula lo mismo."""
    h = 2166136261
    data = href.encode("utf-16-le")
    for i in range(0, len(data), 2):
        h = ((h ^ (data[i] | data[i + 1] << 8)) * 16777619) & 0xFFFFFFFF
    return h % buckets


def render(data: dict) -> str:
    """Manifiesto pequeño: familias, totales y nº de trozos. Los vecinos van en render_parts()."""
    manifest = {"schema_version": 2, "buckets": BUCKETS, "parts": PARTS_URL, "families": [
        {"prefix": f["prefix"], "hub": f["hub"], "total": len(f["items"])} for f in data["families"]]}
    return PREFIX + json.dumps(manifest, ensure_ascii=False, separators=(",", ":")) + SUFFIX


def render_parts(data: dict) -> dict[str, str]:
    """{nombre de fichero: texto}. Entrada por ruta: [familia, posición, ant. href, ant. título, sig. href, sig. título]."""
    fams = [[f["prefix"], f["hub"]["href"], f["hub"]["label"], len(f["items"])] for f in data["families"]]
    parts: list[dict] = [{} for _ in range(BUCKETS)]
    for fi, family in enumerate(data["families"]):
        items, repetidas = family["items"], family.get("repetidas") or {}
        cadena = [x for x in items if x[0] not in repetidas]
        sitio = {href: i for i, (href, _title) in enumerate(cadena)}
        for pos, (href, _title) in enumerate(items):
            i = sitio[repetidas.get(href, href)]
            prev = cadena[i - 1] if i > 0 else ["", ""]
            nxt = cadena[i + 1] if i + 1 < len(cadena) else ["", ""]
            parts[bucket_of(href)][href] = [fi, pos, prev[0], prev[1], nxt[0], nxt[1]]
    return {f"{n:03d}.js": PART_PREFIX + json.dumps({"f": fams, "e": e}, ensure_ascii=False, separators=(",", ":")) + SUFFIX
            for n, e in enumerate(parts)}


def parts_up_to_date(parts: dict[str, str]) -> bool:
    on_disk = sorted(p.name for p in PARTS_DIR.glob("*.js")) if PARTS_DIR.is_dir() else []
    return on_disk == sorted(parts) and all((PARTS_DIR / n).read_text(encoding="utf-8") == t for n, t in parts.items())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="No escribe: falla si el fichero no está al día")
    args = parser.parse_args()
    data = build()
    text = render(data)
    parts = render_parts(data)
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != text or not parts_up_to_date(parts):
            print("FAIL: assets/page-order.generated.js no está al día; ejecuta python scripts/build-page-order.py", file=sys.stderr)
            return 1
        print("CHECK: assets/page-order.generated.js al día")
        return 0
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    PARTS_DIR.mkdir(parents=True, exist_ok=True)
    for stale in PARTS_DIR.glob("*.js"):
        if stale.name not in parts:
            stale.unlink()
    for name, body in parts.items():
        (PARTS_DIR / name).write_text(body, encoding="utf-8", newline="\n")
    biggest = max(len(t.encode("utf-8")) for t in parts.values())
    print(f"GENERATED: {OUTPUT.relative_to(ROOT)} ({len(text)} B) + {len(parts)} trozos en {PARTS_DIR.relative_to(ROOT)} (máx. {biggest // 1024} KiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
