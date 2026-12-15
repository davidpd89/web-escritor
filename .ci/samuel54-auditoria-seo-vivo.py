#!/usr/bin/env python3
"""Auditoria SEO en vivo (muestra estratificada). Uso: python -I auditoria-seo-vivo.py [N=400] [salida.json]
Fases: sitemaps -> muestra -> comprobaciones -> huerfanas (generos -> fichas fuera del sitemap)."""
import sys, re, json, time, random, collections, urllib.parse as up
import requests
from lxml import html, etree

BASE = "https://davidportodiaz.com"
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (auditoria-seo-propia)"
def get(url, **kw):
    for _ in range(5):
        r = S.get(url, timeout=30, **kw)
        if r.status_code == 429:
            time.sleep(min(int(r.headers.get("Retry-After", "10") or 10), 120)); continue
        return r
    return r
def locs(url):
    r = get(url); root = etree.fromstring(r.content)
    return [e.text.strip() for e in root.iter("{*}loc")]
def clase(u):
    p = up.urlparse(u).path
    if p.startswith("/recomendaciones/libros/") and p.count("/") >= 4: return "libro"
    if p.startswith("/recomendaciones/autores/") and p.count("/") >= 4: return "autor"
    if p.startswith("/editoriales/") and p.count("/") >= 3: return "sello"
    if p.startswith("/recomendaciones/generos/") and p.count("/") >= 4: return "genero"
    return "otras"
def audit(u):
    o = {"url": u, "clase": clase(u), "problemas": []}
    P = o["problemas"]
    try:
        r = get(u, allow_redirects=True)
    except Exception as e:
        P.append("error:" + type(e).__name__); return o
    o["cadena"] = [h.status_code for h in r.history]; o["status"] = r.status_code
    if r.history: P.append("redirige")
    if r.status_code != 200: P.append(f"http{r.status_code}"); return o
    d = html.fromstring(r.text)
    rob = " ".join(d.xpath("//meta[@name='robots']/@content")).lower()
    hdr = r.headers.get("x-robots-tag", "").lower()
    if "noindex" in rob or "noindex" in hdr: P.append("noindex_en_sitemap")
    can = d.xpath("//link[@rel='canonical']/@href")
    if not can: P.append("sin_canonical")
    else:
        c = can[0].strip(); o["canonical"] = c
        if c != u:
            P.append("canonical_barra" if c.rstrip("/") == u.rstrip("/") else "canonical_otra")
    t = (d.findtext(".//title") or "").strip(); o["title"] = t
    if not t: P.append("title_vacio")
    elif len(t) > 60: P.append("title_largo")
    m = " ".join(d.xpath("//meta[@name='description']/@content")).strip(); o["desc"] = m
    if not m: P.append("desc_vacia")
    elif len(m) > 160: P.append("desc_larga")
    h1 = d.xpath("//h1")
    if len(h1) != 1: P.append(f"h1_{len(h1)}")
    types = []
    for s in d.xpath("//script[@type='application/ld+json']/text()"):
        try: j = json.loads(s)
        except Exception: P.append("jsonld_roto"); continue
        for n in (j.get("@graph", [j]) if isinstance(j, dict) else j):
            if not isinstance(n, dict): continue
            ty = n.get("@type"); ty = ty if isinstance(ty, list) else [ty]; types += ty
            for k in ("about", "mainEntity"):
                sub = n.get(k)
                if isinstance(sub, dict) and sub.get("@type"): types.append("~" + str(sub["@type"]))
            if "Book" in ty:
                for k in ("isbn", "author", "offers"):
                    if not n.get(k): P.append(f"book_sin_{k}")
            for sa in (n.get("sameAs") or []) if isinstance(n.get("sameAs"), list) else [n.get("sameAs")] if n.get("sameAs") else []:
                if not re.match(r"^https?://[^ ]+\.[^ ]+", str(sa)): P.append("sameAs_invalido")
    o["tipos"] = types
    if not types: P.append("sin_jsonld")
    c = o["clase"]
    if c == "libro" and "Book" not in types: P.append("libro_sin_Book")
    if c in ("autor",) and not {"Person", "ProfilePage"} & set(types): P.append("autor_sin_Person")
    if c == "sello" and not {"Organization", "Publisher", "CollectionPage", "~Organization", "~Publisher"} & set(types): P.append("sello_sin_Organization")
    hl = d.xpath("//link[@rel='alternate'][@hreflang]/@href")
    o["hreflang"] = len(hl)
    return o
def main():
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    out = sys.argv[2] if len(sys.argv) > 2 else "auditoria-seo-vivo.json"
    random.seed(54)
    urls = []; 
    for sm in locs(BASE + "/sitemap.xml"):
        urls += locs(sm); time.sleep(0.3)
    urls = sorted(set(urls)); inmap = set(urls)
    por = collections.defaultdict(list)
    for u in urls: por[clase(u)].append(u)
    print({k: len(v) for k, v in por.items()})
    # reparto: minimo 40 por clase pequena, resto proporcional
    muestra = []; cl = list(por)
    cuota = {k: min(len(por[k]), max(40, round(N * len(por[k]) / len(urls)))) for k in cl}
    for k in cl: muestra += random.sample(por[k], cuota[k])
    muestra = muestra[:max(N, len(muestra))]
    res = []
    for i, u in enumerate(muestra):
        res.append(audit(u)); time.sleep(0.25)
    tit = collections.Counter(r.get("title") for r in res if r.get("title"))
    des = collections.Counter(r.get("desc") for r in res if r.get("desc"))
    for r in res:
        if tit.get(r.get("title"), 0) > 1: r["problemas"].append("title_duplicado")
        if des.get(r.get("desc"), 0) > 1: r["problemas"].append("desc_duplicada")
    # huerfanas
    gen = [u for u in por["genero"]][:60]; enl = set()
    for g in gen:
        r = get(g)
        if r.status_code != 200: continue
        for a in html.fromstring(r.text).xpath("//a/@href"):
            a = up.urljoin(g, a).split("#")[0].split("?")[0]
            if clase(a) == "libro" and a.startswith(BASE): enl.add(a)
        time.sleep(0.25)
    cand = sorted(enl); random.shuffle(cand)
    huer = []
    for a in cand:
        if a not in inmap and a.rstrip("/") not in {x.rstrip("/") for x in inmap}: huer.append(a)
        if len(huer) >= 50: break
    huer_res = [audit(a) for a in huer]
    resumen = collections.Counter()
    for r in res:
        for p in set(r["problemas"]): resumen[(r["clase"], p)] += 1
    json.dump({"sitemap_total": len(urls), "por_clase": {k: len(v) for k, v in por.items()}, "muestra": len(res),
               "resumen": {f"{a}|{b}": n for (a, b), n in sorted(resumen.items())},
               "enlazadas_en_generos": len(enl), "huerfanas": huer_res, "detalle": res}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({f"{a}|{b}": n for (a, b), n in sorted(resumen.items())}, ensure_ascii=False, indent=1))
    print("huerfanas:", len(huer), "de", len(enl), "enlazadas")
main()
