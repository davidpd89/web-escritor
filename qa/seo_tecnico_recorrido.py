#!/usr/bin/env python3
"""Recorrido SEO tecnico de la web publicada (muestra del sitemap).

Uso: python qa/seo_tecnico_recorrido.py [--base publicada|local] [--n 1500] [--seed 7] [--out seo.json]
(el informe va siempre a qa-artifacts/; --base elige entre orígenes conocidos, nunca una URL libre:
SonarCloud marca SSRF y path traversal si la URL o la ruta salen de la línea de órdenes)

Clases: canonical_otra_url, canonical_roto, titulo_vacio, titulo_duplicado,
desc_vacia, desc_duplicada, jsonld_invalido, jsonld_tipo, og_image_rota,
noindex_en_sitemap, indexable_fuera_sitemap, cadena_redirecciones,
soft_404, barra_final_incoherente, status_no_200.
Respeta 429/Retry-After. Solo lectura (GET/HEAD).
"""
import argparse, json, random, re, sys, time, threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag
import xml.etree.ElementTree as ET

import requests

BASES = {"publicada": "https://davidportodiaz.com", "local": "http://127.0.0.1:4173"}
QA_ARTIFACTS = Path(__file__).resolve().parents[1] / "qa-artifacts"
UA = {"User-Agent": "Mozilla/5.0 (compatible; qa-seo-tecnico/1.0)"}
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
_lock = threading.Lock()
_pausa_hasta = 0.0


def get(sesion, url, method="GET", **kw):
    """Peticion que respeta 429/Retry-After."""
    global _pausa_hasta
    for intento in range(6):
        espera = _pausa_hasta - time.time()
        if espera > 0:
            time.sleep(espera)
        try:
            r = sesion.request(method, url, timeout=30, headers=UA, **kw)
        except requests.RequestException as e:
            if intento == 5:
                return None
            time.sleep(1 + intento)
            continue
        if r.status_code in (429, 503) and "Retry-After" in r.headers:
            try:
                seg = float(r.headers["Retry-After"])
            except ValueError:
                seg = 5
            with _lock:
                _pausa_hasta = max(_pausa_hasta, time.time() + min(seg, 120))
            continue
        if r.status_code == 429:
            with _lock:
                _pausa_hasta = max(_pausa_hasta, time.time() + 5 * (intento + 1))
            continue
        return r
    return None


class Pagina(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = None; self._t = False
        self.meta = {}; self.canonical = None; self.links = []
        self.jsonld = []; self._j = False; self._jbuf = []
        self.og = {}

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "title" and self.title is None:
            self._t = True; self.title = ""
        elif tag == "meta":
            n = (a.get("name") or "").lower(); p = (a.get("property") or "").lower()
            if n: self.meta.setdefault(n, a.get("content") or "")
            if p.startswith("og:"): self.og.setdefault(p, a.get("content") or "")
        elif tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            if self.canonical is None: self.canonical = a.get("href") or ""
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._j = True; self._jbuf = []

    def handle_endtag(self, tag):
        if tag == "title": self._t = False
        if tag == "script" and self._j:
            self._j = False; self.jsonld.append("".join(self._jbuf))

    def handle_data(self, d):
        if self._t and self.title is not None: self.title += d
        if self._j: self._jbuf.append(d)


def cargar_sitemap(s, base):
    idx = get(s, base + "/sitemap.xml")
    urls = {}
    for sm in ET.fromstring(idx.content).iter(NS + "loc"):
        r = get(s, sm.text.strip())
        for u in ET.fromstring(r.content).iter(NS + "loc"):
            urls[u.text.strip()] = sm.text.strip().rsplit("/", 1)[-1]
    return urls


def tipos(nodo):
    if isinstance(nodo, dict):
        t = nodo.get("@type")
        for x in (t if isinstance(t, list) else [t]):
            if x: yield x, nodo
        for v in nodo.values():
            yield from tipos(v)
    elif isinstance(nodo, list):
        for v in nodo:
            yield from tipos(v)


def validar_jsonld(bloques):
    errores = []
    for i, txt in enumerate(bloques):
        try:
            d = json.loads(txt)
        except Exception as e:
            errores.append(("jsonld_invalido", f"bloque {i}: {e}")); continue
        for t, n in tipos(d):
            if t == "Book" and not n.get("name"):
                errores.append(("jsonld_tipo", "Book sin name"))
            if t == "Person" and not n.get("name"):
                errores.append(("jsonld_tipo", "Person sin name"))
            if t == "BreadcrumbList":
                items = n.get("itemListElement")
                if not isinstance(items, list) or not items:
                    errores.append(("jsonld_tipo", "BreadcrumbList vacio")); continue
                pos = [it.get("position") for it in items if isinstance(it, dict)]
                if pos != list(range(1, len(items) + 1)):
                    errores.append(("jsonld_tipo", f"BreadcrumbList posiciones {pos}"))
                for it in items:
                    if not (isinstance(it, dict) and it.get("name")):
                        errores.append(("jsonld_tipo", "ListItem sin name")); break
    return errores


def analizar(s, base, url, sitemap, caches):
    out = defaultdict(list)
    # cadena de redirecciones manual
    cadena = []; actual = url; r = None
    for _ in range(10):
        r = get(s, actual, allow_redirects=False)
        if r is None:
            out["status_no_200"].append("sin respuesta"); return out, None
        if r.status_code in (301, 302, 307, 308):
            cadena.append((r.status_code, actual)); actual = urljoin(actual, r.headers.get("Location", ""))
        else:
            break
    if cadena:
        out["cadena_redirecciones" if len(cadena) > 1 else "redireccion_en_sitemap"].append(
            " -> ".join(str(c[0]) for c in cadena) + f" -> {actual}")
    if r.status_code != 200:
        out["status_no_200"].append(str(r.status_code)); return out, None
    ctype = r.headers.get("content-type", "")
    if "html" not in ctype:
        return out, None
    p = Pagina(); p.feed(r.content.decode('utf-8', 'replace'))
    titulo = " ".join((p.title or "").split())
    desc = " ".join((p.meta.get("description") or "").split())
    robots = (p.meta.get("robots") or "").lower() + " " + r.headers.get("x-robots-tag", "").lower()
    noindex = "noindex" in robots
    if not titulo: out["titulo_vacio"].append("")
    if not desc: out["desc_vacia"].append("")
    if noindex: out["noindex_en_sitemap"].append(robots.strip())
    # canonical
    if not p.canonical:
        out["canonical_ausente"].append("")
    else:
        c = urldefrag(urljoin(actual, p.canonical))[0]
        if c != actual:
            out["canonical_otra_url"].append(c)
            rc = caches["status"](s, c)
            if rc != 200: out["canonical_roto"].append(f"{c} -> {rc}")
    # og:image
    img = p.og.get("og:image")
    if img:
        iu = urljoin(actual, img); st = caches["head"](s, iu)
        if st != 200: out["og_image_rota"].append(f"{iu} -> {st}")
    else:
        out["og_image_ausente"].append("")
    # JSON-LD
    for cls, msg in validar_jsonld(p.jsonld): out[cls].append(msg)
    # enlaces internos
    host = urlsplit(base).netloc
    for h in p.links:
        h2 = urldefrag(urljoin(actual, h))[0]
        sp = urlsplit(h2)
        if sp.netloc != host or sp.scheme not in ("http", "https"): continue
        path = sp.path
        if path != "/" and not re.search(r"\.[a-z0-9]{2,5}$", path, re.I):
            tiene = path.endswith("/")
            caches["barra"].add((tiene, h2.split("?")[0], actual))
        if not noindex:
            caches["enlazadas"].setdefault(h2.split("?")[0], actual)
    return out, (titulo, desc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", choices=sorted(BASES), default="publicada")
    ap.add_argument("--n", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default="seo_resultado.json")
    a = ap.parse_args()
    a.base = BASES[a.base]
    nombre = Path(a.out).name
    if nombre in ("", ".", ".."):
        ap.error(f"--out no válido: {a.out}")
    QA_ARTIFACTS.mkdir(exist_ok=True)
    salida = QA_ARTIFACTS / nombre
    s = requests.Session()
    sitemap = cargar_sitemap(s, a.base)
    print(f"sitemap: {len(sitemap)} URLs", flush=True)
    rnd = random.Random(a.seed)
    por = defaultdict(list)
    for u, f in sitemap.items(): por[f].append(u)
    muestra = []
    total = len(sitemap)
    for f, us in sorted(por.items()):
        k = max(5, round(a.n * len(us) / total))
        muestra += rnd.sample(us, min(k, len(us)))
    muestra = muestra[: a.n] if len(muestra) > a.n else muestra
    print(f"muestra: {len(muestra)}", flush=True)

    st_cache, hd_cache = {}, {}
    def status(sess, u):
        if u not in st_cache:
            r = get(sess, u, allow_redirects=True); st_cache[u] = r.status_code if r is not None else 0
        return st_cache[u]
    def head(sess, u):
        if u not in hd_cache:
            r = get(sess, u, method="HEAD", allow_redirects=True)
            if r is not None and r.status_code in (403, 405): r = get(sess, u, stream=True)
            hd_cache[u] = r.status_code if r is not None else 0
        return hd_cache[u]
    caches = {"status": status, "head": head, "barra": set(), "enlazadas": {}}

    clases = defaultdict(list); titulos = defaultdict(list); descs = defaultdict(list)
    def tarea(u):
        sess = requests.Session()
        try:
            res, td = analizar(sess, a.base, u, sitemap, caches)
        except Exception as e:  # no tumbar el recorrido
            return u, {"error_analisis": [repr(e)]}, None
        return u, res, td
    with ThreadPoolExecutor(a.workers) as ex:
        for i, (u, res, td) in enumerate(ex.map(tarea, muestra), 1):
            for c, lst in res.items():
                for m in lst: clases[c].append((u, m))
            if td:
                titulos[td[0]].append(u)
                if td[1]: descs[td[1]].append(u)
            if i % 200 == 0: print(f"  {i}/{len(muestra)}", flush=True)
    for t, us in titulos.items():
        if t and len(us) > 1:
            for u in us: clases["titulo_duplicado"].append((u, t))
    for t, us in descs.items():
        if len(us) > 1:
            for u in us: clases["desc_duplicada"].append((u, t[:80]))
    # barra final incoherente: mismo path enlazado con y sin barra, o enlace sin barra que redirige
    por_path = defaultdict(set)
    for tiene, h, desde in caches["barra"]:
        por_path[h.rstrip("/")].add(tiene)
    for h, v in por_path.items():
        if len(v) > 1: clases["barra_final_incoherente"].append((h, "enlazada con y sin barra"))
    # indexables fuera del sitemap
    sm_norm = set(sitemap)
    fuera = [(u, d) for u, d in caches["enlazadas"].items()
             if u not in sm_norm and not re.search(r"\.(?:png|jpe?g|webp|avif|svg|css|js|json|xml|txt|pdf|ico|woff2?|mp3|mp4)$", u, re.I)]
    # verifica estado y noindex de una muestra de las fuera
    rnd.shuffle(fuera)
    for u, d in fuera[:150]:
        r = get(requests.Session(), u, allow_redirects=False)
        if r is None or r.status_code != 200 or "html" not in r.headers.get("content-type", ""): continue
        p = Pagina(); p.feed(r.content.decode('utf-8', 'replace'))
        rob = (p.meta.get("robots") or "").lower() + r.headers.get("x-robots-tag", "").lower()
        if "noindex" not in rob:
            clases["indexable_fuera_sitemap"].append((u, f"enlazada desde {d}"))
    # soft 404
    for sonda in ("/no-existe-qa-seo-7731", "/libros/no-existe-qa-seo-7731/", "/autores/no-existe-qa-seo-7731/"):
        r = get(requests.Session(), a.base + sonda, allow_redirects=False)
        if r is not None and r.status_code == 200:
            clases["soft_404"].append((a.base + sonda, "200"))
    print(f"enlaces internos distintos: {len(caches['enlazadas'])}, fuera de sitemap: {len(fuera)}, rutas barra: {len(por_path)}")
    print("\n== RESUMEN ==")
    res = {}
    for c in sorted(clases):
        print(f"{c}: {len(clases[c])}")
        for u, m in clases[c][:5]: print(f"    {u}  [{m}]")
        res[c] = clases[c][:200]
    json.dump({"muestra": len(muestra), "total_sitemap": total, "clases": {c: len(v) for c, v in clases.items()}, "ejemplos": res},
              open(salida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.exit(main())
