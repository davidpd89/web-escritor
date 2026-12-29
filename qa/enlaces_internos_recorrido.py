#!/usr/bin/env python3
"""Recorrido BFS de enlaces internos (coherencia de navegación).

Uso: python qa/enlaces_internos_recorrido.py [--base publicada|local] [--max 3000] [--out enlaces.json]
(informe siempre en qa-artifacts/; --base elige entre orígenes conocidos, nunca una URL libre).

Clases: enlace_roto (4xx/5xx), cadena_redirecciones (>1 salto), redireccion_a_si_misma,
ancla_inexistente, miga_rota, miga_incoherente, texto_vs_destino (autor/editorial/género cuyo texto
no coincide con el h1 de la ficha destino), paginacion_sin_fin, huerfana_sitemap.
Respeta robots.txt y 429/Retry-After. Solo lectura (GET).
"""
import argparse, json, re, sys, time, threading, unicodedata
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag, unquote
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

import requests

BASES = {"publicada": "https://davidportodiaz.com", "local": "http://127.0.0.1:4173"}
QA_ARTIFACTS = Path(__file__).resolve().parents[1] / "qa-artifacts"
UA = {"User-Agent": "Mozilla/5.0 (compatible; qa-enlaces-internos/1.0)"}
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
_lock = threading.Lock()
_pausa_hasta = 0.0
GENERICO = re.compile(r"\b(?:ver|todos|todas|volver|catalogo|novedades|mas|sello|ficha|libros|obras|credito|creditos|foto|fotos|guia|guias|pagina|siguiente|anterior)\b|^\d+$")
EXT_NO_PAGINA = re.compile(r"\.(?:jpe?g|png|webp|avif|gif|svg|ico|css|js|mjs|json|xml|txt|pdf|ics|zip|woff2?|mp4|webm|mp3|csv|map)$", re.I)


def pedir(sesion, url):
    """GET sin seguir redirecciones; respeta 429/Retry-After."""
    global _pausa_hasta
    for intento in range(6):
        espera = _pausa_hasta - time.time()
        if espera > 0:
            time.sleep(espera)
        try:
            r = sesion.get(url, timeout=30, headers=UA, allow_redirects=False)
        except requests.RequestException:
            if intento == 5:
                return None
            time.sleep(1 + intento)
            continue
        if r.status_code in (429, 503):
            try:
                seg = float(r.headers.get("Retry-After", 5 * (intento + 1)))
            except ValueError:
                seg = 5
            with _lock:
                _pausa_hasta = max(_pausa_hasta, time.time() + min(seg, 120))
            continue
        return r
    return None


class Pagina(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []          # (href, texto, contexto)
        self.ids = set()
        self.h1 = ""
        self._h1 = False
        self._a = None
        self.migas = []          # (href, texto)
        self._nav_miga = 0
        self.rel_next = None
        self.canonical = None
        self.jsonld_migas = []
        self._j = False
        self._jbuf = []
        self.noindex = False

    def handle_starttag(self, tag, a):
        a = dict(a)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("name"):
            self.ids.add(a["name"])
        if tag == "h1":
            self._h1 = True
        if tag == "meta" and (a.get("name") or "").lower() == "robots" and "noindex" in (a.get("content") or "").lower():
            self.noindex = True
        if tag == "link":
            rel = (a.get("rel") or "").lower().split()
            if "canonical" in rel:
                self.canonical = a.get("href")
            if "next" in rel:
                self.rel_next = a.get("href")
        if tag == "nav" and re.search(r"miga|breadcrumb", (a.get("aria-label") or "") + " " + (a.get("class") or ""), re.I):
            self._nav_miga = 1
        elif self._nav_miga and tag == "nav":
            self._nav_miga += 1
        if tag == "a" and a.get("href"):
            self._a = {"href": a["href"], "texto": "", "rel": a.get("rel") or "", "miga": bool(self._nav_miga)}
        if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._j = True
            self._jbuf = []

    def handle_endtag(self, tag):
        if tag == "h1":
            self._h1 = False
        if tag == "nav" and self._nav_miga:
            self._nav_miga -= 1
        if tag == "a" and self._a:
            t = re.sub(r"\s+", " ", self._a["texto"]).strip()
            self.links.append((self._a["href"], t, self._a["miga"]))
            if self._a["miga"]:
                self.migas.append((self._a["href"], t))
            self._a = None
        if tag == "script" and self._j:
            self._j = False
            try:
                d = json.loads("".join(self._jbuf))
                for n in (d if isinstance(d, list) else d.get("@graph", [d]) if isinstance(d, dict) else []):
                    if isinstance(n, dict) and n.get("@type") == "BreadcrumbList":
                        self.jsonld_migas.append([
                            ((e.get("item") or {}).get("@id") if isinstance(e.get("item"), dict) else e.get("item"),
                             e.get("name"))
                            for e in n.get("itemListElement", [])])
            except (ValueError, AttributeError):
                pass

    def handle_data(self, d):
        if self._h1:
            self.h1 += d
        if self._a is not None:
            self._a["texto"] += d
        if self._j:
            self._jbuf.append(d)


def norm(t):
    t = unicodedata.normalize("NFKD", t or "").lower()
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def clave(url):
    u = urldefrag(url)[0]
    return u


def cargar_sitemap(s, base):
    r = pedir(s, base + "/sitemap.xml")
    urls = set()
    for sm in ET.fromstring(r.content).iter(NS + "loc"):
        rr = pedir(s, sm.text.strip().replace("https://davidportodiaz.com", base))
        if rr is not None and rr.status_code == 200:
            for u in ET.fromstring(rr.content).iter(NS + "loc"):
                urls.add(u.text.strip().replace("https://davidportodiaz.com", base))
    return urls


def clase_destino(path):
    """Tipo de ficha por ruta, para comparar texto del enlace con h1 destino."""
    m = re.match(r"^/recomendaciones/(autores|editoriales)/[^/]+/?$", path)
    return m.group(1) if m else None


def seguir(s, url, base, maxsaltos=6):
    """Devuelve (cadena de urls, respuesta final)."""
    cadena = [url]
    vistos = {url}
    r = pedir(s, url)
    while r is not None and r.status_code in (301, 302, 303, 307, 308) and len(cadena) <= maxsaltos:
        nxt = urljoin(cadena[-1], r.headers.get("Location", ""))
        cadena.append(nxt)
        if nxt in vistos:
            return cadena, r
        vistos.add(nxt)
        if urlsplit(nxt).netloc != urlsplit(base).netloc:
            return cadena, r
        r = pedir(s, nxt)
    return cadena, r


# Huérfana = ninguna página la enlaza. Con el recorrido cortado (cola pendiente) eso solo se puede afirmar de una URL
# cuyo árbol (primer tramo de la ruta) no tiene páginas pendientes: cualquiera de ellas podría enlazarla, y los
# enlaces de plantilla (menú, pie) ya se vieron en las visitadas. Antes era una lista fija de secciones profundas
# (libros|autores|parecidos|editoriales, 24/12): cada sección nueva del catálogo salía entera como huérfana
# (29/12, #3429: 563 /en-pantalla/ y 33 /premios/ que enlazan las fichas de libro, con 34.593 en cola).
def arbol(u):
    tramos = [t for t in urlsplit(u).path.split("/") if t]
    return tramos[0] if tramos else ""


def huerfanas_sitemap(sitemap, alcanzadas, enlazadas, pendientes):
    """(huérfanas, {árbol: n sin evaluar}). Una URL del sitemap no alcanzada ni enlazada es huérfana solo si su árbol
    no tiene páginas pendientes en la cola; si las tiene, no se puede saber y se cuenta como sin evaluar."""
    arboles_pendientes = {arbol(u) for u in pendientes}
    huerfanas, sin_evaluar = [], {}
    for u in sorted(sitemap):
        if u in alcanzadas or u in enlazadas:
            continue
        a = arbol(u)
        if a in arboles_pendientes:
            sin_evaluar[a] = sin_evaluar.get(a, 0) + 1
        else:
            huerfanas.append(u)
    return huerfanas, sin_evaluar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", choices=BASES, default="publicada")
    ap.add_argument("--max", type=int, default=3000)
    ap.add_argument("--out", default="enlaces-internos.json")
    ap.add_argument("--hilos", type=int, default=6)
    a = ap.parse_args()
    base = BASES[a.base]
    host = urlsplit(base).netloc
    s = requests.Session()
    rp = RobotFileParser()
    rp.parse(pedir(s, base + "/robots.txt").text.splitlines())
    permitido = lambda u: rp.can_fetch("*", u)
    hallazgos = []
    paginas = {}            # url final -> Pagina
    estado = {}             # url pedida -> (cadena, status)
    cola = deque([base + "/"])
    vistos = {base + "/"}
    enlaces_a = {}          # destino -> [origenes]
    lock = threading.Lock()

    def visitar(url):
        cadena, r = seguir(s, url, base)
        with lock:
            estado[url] = (cadena, r.status_code if r is not None else None)
        if r is None:
            return url, None, []
        if len(cadena) > 2:
            hallazgos.append({"clase": "cadena_redirecciones", "url": url, "cadena": cadena})
        if len(cadena) > 1 and len(set(cadena)) < len(cadena):
            hallazgos.append({"clase": "redireccion_a_si_misma", "url": url, "cadena": cadena})
        if r.status_code >= 400 or r.status_code in (301, 302, 303, 307, 308):
            return url, r, []
        if "html" not in r.headers.get("content-type", ""):
            return url, r, []
        p = Pagina()
        p.feed(r.content.decode('utf-8', 'replace'))
        with lock:
            paginas[cadena[-1]] = p
        return url, r, p.links

    while cola and len(estado) < a.max:
        lote = []
        while cola and len(lote) < a.hilos * 4 and len(estado) + len(lote) < a.max:
            lote.append(cola.popleft())
        with ThreadPoolExecutor(a.hilos) as ex:
            res = list(ex.map(visitar, lote))
        for origen, r, links in res:
            for href, texto, miga in links:
                if href.startswith(("mailto:", "tel:", "javascript:", "#", "data:")):
                    continue
                dest = urljoin(origen, href)
                sp = urlsplit(dest)
                if sp.netloc != host or EXT_NO_PAGINA.search(sp.path):
                    continue
                d = clave(dest)
                enlaces_a.setdefault(d, []).append(origen)
                if d not in vistos and permitido(d):
                    vistos.add(d)
                    cola.append(d)

    # 1) rotos
    for url, (cadena, st) in estado.items():
        if st is None or st >= 400:
            hallazgos.append({"clase": "enlace_roto", "url": url, "status": st,
                              "desde": sorted(set(enlaces_a.get(url, [])))[:3]})
    # 2) anclas, migas, texto vs destino
    for origen, p in paginas.items():
        for href, texto, miga in p.links:
            if href.startswith(("mailto:", "tel:", "javascript:")):
                continue
            dest = urljoin(origen, href)
            sp = urlsplit(dest)
            if sp.netloc != host:
                continue
            if sp.fragment and "=" not in sp.fragment:
                tgt = origen if not href.split("#")[0] else None
                tgt_url = clave(dest) if tgt is None else origen
                q = paginas.get(tgt_url) or paginas.get(estado.get(tgt_url, ([tgt_url],))[0][-1])
                if q is not None and unquote(sp.fragment) not in q.ids and sp.fragment not in q.ids and sp.fragment not in ("top",):
                    hallazgos.append({"clase": "ancla_inexistente", "origen": origen, "href": href})
            cls = clase_destino(sp.path) if clave(dest) != origen else None  # saltos a un ancla de la misma página no cuentan
            q = paginas.get(clave(dest)) or paginas.get(estado.get(clave(dest), ([clave(dest)],))[0][-1])
            if cls and q is not None and texto and q.h1.strip():
                a_, b_ = norm(texto), norm(q.h1)
                if a_ and b_ and not GENERICO.search(a_) and a_ not in b_ and b_ not in a_:
                    hallazgos.append({"clase": "texto_vs_destino", "origen": origen, "href": href,
                                      "texto": texto, "h1_destino": q.h1.strip()})
        # migas
        if p.migas:
            for href, texto in p.migas:
                d = clave(urljoin(origen, href))
                st = estado.get(d, (None, None))[1]
                if st is not None and st >= 400:
                    hallazgos.append({"clase": "miga_rota", "origen": origen, "href": href, "status": st})
        for lista in p.jsonld_migas:
            for item, nombre in lista:
                if item:
                    d = clave(item.replace("https://davidportodiaz.com", base))
                    st = estado.get(d, (None, None))[1]
                    if st is not None and st >= 400:
                        hallazgos.append({"clase": "miga_rota", "origen": origen, "href": item, "status": st, "fuente": "jsonld"})
    # 3) paginación: cadena rel=next / enlaces «siguiente» sin fin o con ciclo
    for origen, p in paginas.items():
        if p.rel_next:
            seen, cur, n = {origen}, urljoin(origen, p.rel_next), 0
            while cur and n < 200:
                if cur in seen:
                    hallazgos.append({"clase": "paginacion_sin_fin", "origen": origen, "ciclo_en": cur})
                    break
                seen.add(cur)
                q = paginas.get(cur)
                cur = urljoin(cur, q.rel_next) if q is not None and q.rel_next else None
                n += 1
    # 4) huérfanas del sitemap
    huerfanas_sin_evaluar = {}
    try:
        sm = cargar_sitemap(s, base)
        alcanzadas = set(estado) | {c[-1] for c, _ in estado.values()}
        huerfanas, huerfanas_sin_evaluar = huerfanas_sitemap(sm, alcanzadas, enlaces_a, set(vistos) - set(estado))
        hallazgos.extend({"clase": "huerfana_sitemap", "url": u} for u in huerfanas)
    except Exception as e:  # noqa
        hallazgos.append({"clase": "error_sitemap", "detalle": str(e)})

    resumen = {}
    for h in hallazgos:
        resumen[h["clase"]] = resumen.get(h["clase"], 0) + 1
    QA_ARTIFACTS.mkdir(exist_ok=True)
    (QA_ARTIFACTS / Path(a.out).name).write_text(json.dumps(
        {"base": base, "visitadas": len(estado), "pendientes_cola": len(cola), "resumen": resumen,
         "huerfanas_sin_evaluar": huerfanas_sin_evaluar, "hallazgos": hallazgos},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"visitadas": len(estado), "cola": len(cola), "resumen": resumen,
                      "huerfanas_sin_evaluar": huerfanas_sin_evaluar}, ensure_ascii=False))
    return 1 if hallazgos else 0


if __name__ == "__main__":
    sys.exit(main())
