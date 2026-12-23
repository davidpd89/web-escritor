#!/usr/bin/env python3
"""Recorrido de feeds RSS, sitemap y JSON-LD como lector/rastreador (ronda samuel97).

Comprueba sobre la web publicada o la local:
- feeds RSS/Atom enlazados con rel="alternate": XML bien formado, fechas RFC 2822, enlaces absolutos que dan 200,
  sin entradas duplicadas;
- sitemap: cada URL de una muestra da 200 sin redirección, su canónica es la propia URL, sin noindex;
  lastmod con formato W3C;
- JSON-LD de una muestra de fichas, autores y listas: JSON válido, tipo esperado, sin campos vacíos,
  ISBN válido en las fichas, url coherente con la página.

Uso: python qa/feeds-sitemap-jsonld.py publicada|local [informe.json]
La base solo puede ser una de las dos de BASES; el informe va siempre a qa-artifacts/<nombre>.
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import urllib.error
import urllib.request

BASES = {"publicada": "https://davidportodiaz.com", "local": "http://127.0.0.1:4173"}
SM_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
W3C_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:\d{2}))?$")
MUESTRA_POR_HIJO = 12
FICHAS_JSONLD = 60
MAX_COMPLETO = 400  # los hijos pequeños (páginas, editoriales, herramientas) se recorren enteros


def nombre_informe(arg: str) -> str:
    nombre = Path(arg).name
    if nombre in ("", ".", ".."):
        raise SystemExit("nombre de informe no válido")
    carpeta = Path(os.environ.get("QA_ARTIFACTS", "qa-artifacts")).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = (carpeta / nombre).resolve()
    if not destino.is_relative_to(carpeta):   # Sonar S8707: la ruta de argv se acota a la carpeta de informes
        raise SystemExit("nombre de informe fuera de la carpeta de artefactos")
    return str(destino)


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # noqa: D401
        return None


_OPENER = urllib.request.build_opener(_SinRedireccion)


def pedir(url: str) -> tuple[int, str, str]:
    """(estado, cabecera Location, cuerpo) sin seguir redirecciones."""
    req = urllib.request.Request(url, headers={"User-Agent": "qa-feeds-sitemap/1"})
    try:
        with _OPENER.open(req, timeout=40) as r:
            return r.status, r.headers.get("Location", ""), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location", "") if e.headers else "", ""
    except Exception as e:  # red caída: se informa como estado 0
        return 0, str(e), ""


class Cabeza(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.canonical = ""
        self.robots = ""
        self.feeds: list[str] = []
        self.jsonld: list[str] = []
        self._ld = False
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link":
            rel = (a.get("rel") or "").lower().split()
            if "canonical" in rel:
                self.canonical = a.get("href") or ""
            if "alternate" in rel and (a.get("type") or "") in ("application/rss+xml", "application/atom+xml"):
                self.feeds.append(a.get("href") or "")
        elif tag == "meta" and (a.get("name") or "").lower() == "robots":
            self.robots = (a.get("content") or "").lower()
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._ld = True
            self._buf = []

    def handle_data(self, data):
        if self._ld:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._ld:
            self._ld = False
            self.jsonld.append("".join(self._buf))


def isbn_valido(valor: str) -> bool:
    d = re.sub(r"[\s-]", "", valor or "")
    if len(d) == 13 and d.isdigit():
        return sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(d)) % 10 == 0
    if len(d) == 10 and d[:9].isdigit() and (d[9].isdigit() or d[9] in "xX"):
        total = sum((10 - i) * int(c) for i, c in enumerate(d[:9])) + (10 if d[9] in "xX" else int(d[9]))
        return total % 11 == 0
    return False


def vacios(nodo, ruta="$") -> list[str]:
    """Rutas con cadena vacía, lista vacía u objeto vacío (campos sin contenido)."""
    out: list[str] = []
    if isinstance(nodo, dict):
        if not nodo:
            out.append(ruta)
        for k, v in nodo.items():
            out += vacios(v, f"{ruta}.{k}")
    elif isinstance(nodo, list):
        if not nodo:
            out.append(ruta)
        for i, v in enumerate(nodo):
            out += vacios(v, f"{ruta}[{i}]")
    elif nodo is None or (isinstance(nodo, str) and not nodo.strip()):
        out.append(ruta)
    return out


def nodos(bloques: list) -> list[dict]:
    res: list[dict] = []
    for b in bloques:
        if isinstance(b, dict) and isinstance(b.get("@graph"), list):
            res += [x for x in b["@graph"] if isinstance(x, dict)]
        elif isinstance(b, dict):
            res.append(b)
        elif isinstance(b, list):
            res += [x for x in b if isinstance(x, dict)]
    return res


def tipos(n: dict) -> set[str]:
    t = n.get("@type")
    return set(t) if isinstance(t, list) else {t} if isinstance(t, str) else set()


def revisar_feed(base: str, url: str, fallos: list[dict]) -> int:
    estado, _, cuerpo = pedir(url)
    if estado != 200:
        fallos.append({"zona": "feed", "url": url, "fallo": f"estado {estado}"})
        return 0
    try:
        raiz = ET.fromstring(cuerpo.encode("utf-8"))
    except ET.ParseError as e:
        fallos.append({"zona": "feed", "url": url, "fallo": f"XML mal formado: {e}"})
        return 0
    items = raiz.findall(".//item") + raiz.findall(".//{http://www.w3.org/2005/Atom}entry")
    vistos: dict[str, int] = {}
    enlaces: list[str] = []
    for it in items:
        titulo = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        guid = (it.findtext("guid") or link).strip()
        pub = (it.findtext("pubDate") or "").strip()
        if not titulo:
            fallos.append({"zona": "feed", "url": url, "fallo": f"entrada sin título: {link}"})
        if not link.startswith(("http://", "https://")):
            fallos.append({"zona": "feed", "url": url, "fallo": f"enlace no absoluto: {link!r}"})
        if pub:
            try:
                parsedate_to_datetime(pub)
            except (TypeError, ValueError):
                fallos.append({"zona": "feed", "url": url, "fallo": f"pubDate no RFC 2822: {pub!r}"})
        else:
            fallos.append({"zona": "feed", "url": url, "fallo": f"entrada sin pubDate: {link}"})
        vistos[guid] = vistos.get(guid, 0) + 1
        enlaces.append(link)
    for g, n in vistos.items():
        if n > 1:
            fallos.append({"zona": "feed", "url": url, "fallo": f"entrada duplicada x{n}: {g}"})

    def comprobar(link: str):
        dest = link if link.startswith("http") else urljoin(base + "/", link)
        if urlsplit(dest).netloc != urlsplit(base).netloc:
            dest = base + urlsplit(dest).path
        est, loc, html = pedir(dest)
        extra = []
        if est == 200:
            cab = Cabeza()
            cab.feed(html)
            if "noindex" in cab.robots:
                extra.append("entrada con noindex")
        return link, est, loc, extra

    with ThreadPoolExecutor(8) as ex:
        for link, est, loc, extra in ex.map(comprobar, [l for l in enlaces if l]):
            if est != 200:
                fallos.append({"zona": "feed", "url": url, "fallo": f"enlace {link} da {est} {loc}"})
            for e in extra:
                fallos.append({"zona": "feed", "url": url, "fallo": f"{e}: {link}"})
    return len(items)


def urls_de(base: str, fallos: list[dict]) -> dict[str, list[tuple[str, str]]]:
    estado, _, cuerpo = pedir(base + "/sitemap.xml")
    if estado != 200:
        fallos.append({"zona": "sitemap", "url": base + "/sitemap.xml", "fallo": f"estado {estado}"})
        return {}
    try:
        indice = ET.fromstring(cuerpo.encode("utf-8"))
    except ET.ParseError as e:
        fallos.append({"zona": "sitemap", "url": base + "/sitemap.xml", "fallo": f"XML mal formado: {e}"})
        return {}
    hijos = [e.findtext(SM_NS + "loc") or "" for e in indice.iter(SM_NS + "sitemap")]
    hijos = hijos or [base + "/sitemap.xml"]
    res: dict[str, list[tuple[str, str]]] = {}
    for h in hijos:
        ruta = urlsplit(h).path
        est, _, xml = pedir(base + ruta)
        if est != 200:
            fallos.append({"zona": "sitemap", "url": h, "fallo": f"hijo da {est}"})
            continue
        try:
            raiz = ET.fromstring(xml.encode("utf-8"))
        except ET.ParseError as e:
            fallos.append({"zona": "sitemap", "url": h, "fallo": f"XML mal formado: {e}"})
            continue
        lista = []
        for u in raiz.iter(SM_NS + "url"):
            lista.append(((u.findtext(SM_NS + "loc") or "").strip(), (u.findtext(SM_NS + "lastmod") or "").strip()))
        res[ruta] = lista
        locs = [l for l, _ in lista]
        if len(set(locs)) != len(locs):
            fallos.append({"zona": "sitemap", "url": h, "fallo": "URLs repetidas dentro del hijo"})
    todas = [l for lista in res.values() for l, _ in lista]
    if len(set(todas)) != len(todas):
        fallos.append({"zona": "sitemap", "url": base + "/sitemap.xml", "fallo": "URL repetida entre hijos"})
    return res


def revisar_url(base: str, loc: str, lastmod: str) -> list[str]:
    problemas = []
    if lastmod:
        if not W3C_DATE.match(lastmod):
            problemas.append(f"lastmod no W3C: {lastmod}")
        elif lastmod[:10] > date.today().isoformat():
            problemas.append(f"lastmod en el futuro: {lastmod}")
    dest = base + urlsplit(loc).path + (("?" + urlsplit(loc).query) if urlsplit(loc).query else "")
    est, loc_h, html = pedir(dest)
    if est != 200:
        return problemas + [f"estado {est} {loc_h}"]
    if urlsplit(loc).scheme != "https":
        problemas.append("loc sin https")
    if loc.endswith(".html") or "/index.html" in loc:
        problemas.append("loc con .html")
    cab = Cabeza()
    cab.feed(html)
    if "noindex" in cab.robots:
        problemas.append("noindex en el sitemap")
    if not cab.canonical:
        problemas.append("sin canónica")
    elif cab.canonical.rstrip("/") != loc.rstrip("/") or cab.canonical.endswith("/") != loc.endswith("/"):
        problemas.append(f"canónica distinta: {cab.canonical}")
    return problemas


def revisar_jsonld(base: str, loc: str) -> list[str]:
    dest = base + urlsplit(loc).path
    est, _, html = pedir(dest)
    if est != 200:
        return [f"estado {est}"]
    cab = Cabeza()
    cab.feed(html)
    problemas = []
    bloques = []
    for crudo in cab.jsonld:
        try:
            bloques.append(json.loads(crudo))
        except json.JSONDecodeError as e:
            problemas.append(f"JSON-LD no válido: {e}")
    if not bloques:
        problemas.append("sin JSON-LD")
        return problemas
    ns = nodos(bloques)
    for ruta in vacios(bloques):
        problemas.append(f"campo vacío {ruta}")
    ruta_url = urlsplit(loc).path
    es_ficha = ruta_url.startswith("/recomendaciones/libros/") and ruta_url.count("/") == 4
    for n in ns:
        # La portada del sitio y las antologías colectivas listan libros ajenos o sin autor: solo se exige en fichas.
        if es_ficha and "Book" in tipos(n):
            if n.get("url") and urlsplit(str(n["url"])).path.rstrip("/") != ruta_url.rstrip("/"):
                problemas.append(f"Book.url no coincide con la página: {n['url']}")
            aut = n.get("author")
            if aut in (None, "", [], {}):
                problemas.append("Book sin author")
            for clave in ("isbn", "workExample"):
                v = n.get(clave)
                for item in v if isinstance(v, list) else [v] if v else []:
                    isbn = item.get("isbn") if isinstance(item, dict) else item
                    if isbn and not isbn_valido(str(isbn)):
                        problemas.append(f"ISBN no válido: {isbn}")
    if es_ficha and not any(tipos(n) & {"Book", "Product", "WebPage", "ItemPage"} for n in ns):
        problemas.append(f"ficha sin tipo Book/WebPage: {[sorted(tipos(n)) for n in ns]}")
    return problemas


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] not in BASES:
        raise SystemExit("uso: feeds-sitemap-jsonld.py publicada|local [informe.json]")
    base = BASES[argv[1]]
    salida = nombre_informe(argv[2]) if len(argv) > 2 else nombre_informe("feeds-sitemap-jsonld.json")
    fallos: list[dict] = []
    azar = random.Random(97)

    estado, _, home = pedir(base + "/")
    cab = Cabeza()
    cab.feed(home)
    feeds = {urljoin(base + "/", f) for f in cab.feeds}
    feeds.add(base + "/cuaderno/feed.xml")
    for f in sorted(feeds):
        revisar_feed(base, base + urlsplit(f).path, fallos)

    hijos = urls_de(base, fallos)
    muestra: list[tuple[str, str]] = []
    for lista in hijos.values():
        muestra += lista if len(lista) <= MAX_COMPLETO else azar.sample(lista, MUESTRA_POR_HIJO)
    with ThreadPoolExecutor(8) as ex:
        for (loc, lm), probs in zip(muestra, ex.map(lambda p: revisar_url(base, *p), muestra)):
            for p in probs:
                fallos.append({"zona": "sitemap", "url": loc, "fallo": p})

    todas = [l for lista in hijos.values() for l, _ in lista]
    fichas = [u for u in todas if re.match(r"^https://[^/]+/recomendaciones/libros/[^/]+/$", u)]
    # Con sus continuaciones .../pagina/N/ (23/12, fichas de autor paginadas): si no, no caían en ninguna muestra.
    autores = [u for u in todas if re.match(r"^https://[^/]+/recomendaciones/autores/[^/]+/(?:pagina/\d+/)?$", u)]
    listas = [u for u in todas if re.match(r"^https://[^/]+/(recomendaciones/(?!libros/|autores/)[^/]+/[^/]+|editoriales/[^/]+)/$", u)]
    otras = [u for u in todas if "/recomendaciones/libros/" not in u and "/recomendaciones/autores/" not in u]
    jl = otras + azar.sample(fichas, min(FICHAS_JSONLD, len(fichas))) + azar.sample(autores, min(20, len(autores))) \
        
    with ThreadPoolExecutor(8) as ex:
        for loc, probs in zip(jl, ex.map(lambda u: revisar_jsonld(base, u), jl)):
            for p in probs:
                fallos.append({"zona": "jsonld", "url": loc, "fallo": p})

    resumen = {"base": base, "feeds": sorted(feeds), "hijos": len(hijos), "urls": len(todas),
               "muestra_sitemap": len(muestra), "jsonld": len(jl), "fallos": fallos}
    Path(salida).write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"urls={len(todas)} muestra={len(muestra)} jsonld={len(jl)} fallos={len(fallos)} -> {salida}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
