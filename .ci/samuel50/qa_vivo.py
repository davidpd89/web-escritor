"""QA en vivo de /recomendaciones/ (Playwright headless propio). Uso: python qa_vivo.py salida.json"""
import json, re, sys, urllib.request, concurrent.futures as cf
from playwright.sync_api import sync_playwright

B = "https://davidportodiaz.com"
UA = {"User-Agent": "qa-vivo"}


def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read()


def head(u):
    try:
        r = urllib.request.Request(u, method="HEAD", headers=UA)
        return urllib.request.urlopen(r, timeout=20).status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return str(e)[:40]


def pick_pages():
    idx = json.loads(get(B + "/recomendaciones/indice-catalogo.json?v=" + re.search(r'indice-catalogo.json\?v=(\w+)', get(B + "/recomendaciones/").decode()).group(1)))
    rows = idx["rows"]
    want = {
        "multi": next(x for x in rows if " " in x[6] and not x[8]),
        "proxima": next(x for x in rows if "2026-12-20" < x[7] < "2027-12-31"),
        "sincover": next(x for x in rows if x[8] and x[7] <= "2026-12-15"),
    }
    sm = get(B + "/sitemap.xml").decode()
    maps = re.findall(r"<loc>([^<]*sitemap-libros[^<]*)</loc>", sm)
    slugs = {}
    for m in maps:
        for u in re.findall(r"<loc>([^<]*/recomendaciones/libros/[^<]*)</loc>", get(m).decode()):
            mm = re.search(r"-(\d{10,13})/?$", u)
            if mm:
                slugs[mm.group(1)] = u
    libros = {k: slugs.get(v[5]) for k, v in want.items()}
    eds = re.findall(r"/recomendaciones/editoriales/([^/\"]+)/", get(B + "/recomendaciones/editoriales/").decode())
    return libros, sorted(set(eds)), want


AUDIT = """() => {
 const imgs=[...document.images].filter(i=>i.complete&&i.naturalWidth===0&&i.currentSrc).map(i=>i.currentSrc);
 const links=[...new Set([...document.querySelectorAll('a[href]')].map(a=>a.getAttribute('href')).filter(h=>h&&h.startsWith('/')&&!h.startsWith('//')))];
 return {sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,imgs,links,title:document.title,h1:(document.querySelector('h1')||{}).innerText}
}"""


def audit(ctx, url, label, res, links_seen):
    for vp, size in (("desk", {"width": 1366, "height": 900}), ("mov", {"width": 390, "height": 844})):
        pg = ctx.new_page()
        pg.set_viewport_size(size)
        cons, bad = [], []
        pg.on("console", lambda m: cons.append(m.text[:160]) if m.type == "error" else None)
        pg.on("pageerror", lambda e: cons.append("pageerror " + str(e)[:160]))
        pg.on("response", lambda r: bad.append((r.status, r.url)) if r.status >= 400 and "davidportodiaz.com" in r.url else None)
        try:
            pg.goto(url if url.startswith("http") else B + url, wait_until="networkidle", timeout=60000)
            pg.evaluate("window.scrollTo(0,document.body.scrollHeight)")
            pg.wait_for_timeout(800)
            a = pg.evaluate(AUDIT)
        except Exception as e:
            res.append({"label": label, "vp": vp, "url": url, "error": str(e)[:200]})
            pg.close()
            continue
        r = {"label": label, "vp": vp, "url": url, "h1": a["h1"], "consola": cons[:5], "http_malos": bad[:8],
             "overflow": a["sw"] - a["cw"] if a["sw"] > a["cw"] else 0, "imgs_rotas": a["imgs"][:5]}
        if vp == "desk":
            todo = [l for l in a["links"] if l not in links_seen][:40]
            links_seen.update(todo)
            with cf.ThreadPoolExecutor(8) as ex:
                st = list(ex.map(lambda l: head(B + l.split("#")[0]), todo))
            r["enlaces_rotos"] = [(l, s) for l, s in zip(todo, st) if s != 200]
            r["enlaces_comprobados"] = len(todo)
        res.append(r)
        pg.close()


def filtros(ctx, res):
    """Catalogo: contador, genero, precio, fecha, orden, busqueda."""
    out = []
    for vp, size in (("desk", {"width": 1366, "height": 900}), ("mov", {"width": 390, "height": 844})):
        pg = ctx.new_page()
        pg.set_viewport_size(size)
        cons = []
        pg.on("console", lambda m: cons.append(m.text[:160]) if m.type == "error" else None)
        def estado(nombre):
            pg.wait_for_timeout(1500)
            return {"paso": nombre, "vp": vp, "url": pg.url.replace(B, ""),
                    "contador": pg.inner_text("[data-catalogue-count]")[:80],
                    "tarjetas": pg.locator("[data-catalogue-book]:visible").count(),
                    "vacio_visible": pg.locator("[data-catalogue-empty]").is_visible(),
                    "vacio_txt": pg.inner_text("[data-catalogue-empty]")[:100] if pg.locator("[data-catalogue-empty]").is_visible() else "",
                    "overflow": pg.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth")}
        for q in ("quijote", "9788419188946", "zzzxqwv"):
            pg.goto(B + "/recomendaciones/", wait_until="networkidle")
            try:
                pg.fill("input[name=q]", q)
                pg.keyboard.press("Enter")
                out.append(estado("busqueda:" + q))
            except Exception as e:
                out.append({"paso": "busqueda:" + q, "vp": vp, "error": str(e)[:150]})
        # filtros por URL/controles
        for nombre, fn in (
            ("genero=terror", lambda: pg.check("input[data-facet=genero][value=terror]", force=True)),
            ("precio 5-10", lambda: (pg.fill("input[name=precio_min]", "5", force=True), pg.fill("input[name=precio_max]", "10", force=True))),
            ("precio 99999-100000", lambda: (pg.fill("input[name=precio_min]", "99999", force=True), pg.fill("input[name=precio_max]", "100000", force=True))),
            ("fecha 2026-12-01..2026-12-10", lambda: (pg.fill("input[name=desde]", "2026-12-01", force=True), pg.fill("input[name=hasta]", "2026-12-10", force=True))),
            ("fecha futura 2050", lambda: (pg.fill("input[name=desde]", "2050-01-01", force=True), pg.fill("input[name=hasta]", "2050-12-31", force=True))),
            ("orden", lambda: pg.select_option("select[name=orden]", index=1, force=True)),
            ("terror+precio imposible", lambda: (pg.check("input[data-facet=genero][value=terror]", force=True), pg.fill("input[name=precio_min]", "5000", force=True))),
        ):
            pg.goto(B + "/recomendaciones/", wait_until="networkidle")
            try:
                if vp == "mov":
                    t = pg.locator("[data-catalogue-refine-toggle]")
                    if t.is_visible():
                        t.click()
                fn()
                ap = pg.locator("[data-catalogue-apply]")
                if ap.count() and ap.first.is_visible():
                    ap.first.click()
                out.append(estado(nombre))
            except Exception as e:
                out.append({"paso": nombre, "vp": vp, "error": str(e)[:150]})
        out.append({"paso": "consola", "vp": vp, "consola": cons[:5]})
        pg.close()
    res.extend(out)


def main(salida):
    libros, eds, want = pick_pages()
    res, seen = [], set()
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, args=["--disable-extensions"])
        ctx = br.new_context()
        try:
            audit(ctx, "/recomendaciones/", "catalogo", res, seen)
            for g in ("ficcion", "terror", "historia"):
                audit(ctx, f"/recomendaciones/generos/{g}/", "genero-" + g, res, seen)
            for k, u in libros.items():
                audit(ctx, u or "/recomendaciones/libros/NOEXISTE/", "libro-" + k, res, seen)
            for e in ("debate", "editorial-trotta"):
                audit(ctx, f"/recomendaciones/editoriales/{e}/", "sello-" + e, res, seen)
            # sello pequeno: el ultimo del indice alfabetico
            audit(ctx, f"/recomendaciones/editoriales/{eds[-3]}/", "sello-" + eds[-3], res, seen)
            audit(ctx, "/recomendaciones/editoriales/", "editoriales-indice", res, seen)
            filtros(ctx, res)
        finally:
            ctx.close()
            br.close()
    json.dump({"elegidos": {k: [v, want[k][3:8]] for k, v in libros.items()}, "res": res}, open(salida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("ok", len(res))


main(sys.argv[1])
