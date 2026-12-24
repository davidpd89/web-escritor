#!/usr/bin/env python3
"""Fichas de libro como lector real (Playwright) cruzadas con data/reading-catalogue.

Uso: python qa/enlaces_internos_fichas.py [--base publicada|local] [--n 60] [--seed 83]
Elige fichas variadas (novedad, clásico, saga, sin portada, sin precio), y comprueba: errores de consola,
4xx/5xx, que los enlaces a autor/editorial lleven a una ficha cuyo h1 coincide con el nombre mostrado y con el
catálogo, y que las migas apunten a páginas 200. Capturas (scale 1) de lo raro en qa-artifacts/enlaces-fichas/.
"""
import argparse, glob, json, random, re, sys, unicodedata
from pathlib import Path
from urllib.parse import urljoin, urlsplit

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import portada_provisional  # noqa: E402  (regla única de qué libro tiene ficha en la web)
BASES = {"publicada": "https://davidportodiaz.com", "local": "http://127.0.0.1:4173"}
SALIDA = RAIZ / "qa-artifacts" / "enlaces-fichas"


def norm(t):
    t = unicodedata.normalize("NFKD", t or "").lower()
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()


CONTADOR_CON_RESULTADOS = """() => /^\\s*[1-9][\\d.]*\\s+autor/.test(
  (document.querySelector('[data-catalogue-count]') || {}).textContent || '')"""


def autores_encontrados(pagina, espera_ms=8000):
    """¿El índice de Autores filtrado por #q= muestra al menos un autor? Espera al contador en vez de un tiempo fijo."""
    try:
        pagina.wait_for_function(CONTADOR_CON_RESULTADOS, timeout=espera_ms)
        return True
    except Exception:  # noqa: BLE001 - TimeoutError de Playwright: el contador no llegó a ≥ 1
        return False


def muestra(n, seed):
    libros = []
    for f in sorted(glob.glob(str(RAIZ / "data/reading-catalogue/libros/*.json"))):
        libros += [b for b in json.load(open(f, encoding="utf-8")) if portada_provisional.en_la_web(b) and b.get("slug")]
    r = random.Random(seed)
    grupos = {
        "novedad": [b for b in libros if (b.get("fecha_publicacion") or "") >= "2026-09"],
        "clasico": [b for b in libros if 0 < (b.get("anio_publicacion") or 0) < 1990],
        "saga": [b for b in libros if re.search(r"\b(?:\d+|i{1,3}|iv|v)\b\W*$|libro \d|saga|vol", b["titulo"], re.I)],
        "sin_portada": [b for b in libros if not b.get("portada_local")],
        "sin_precio": [b for b in libros if not b.get("pvp_centimos") and not b.get("formatos_compra")],
        "otros": libros,
    }
    elegidos, vistos = [], set()
    for g, lst in grupos.items():
        cupo = n // 6 if g != "otros" else n
        r.shuffle(lst)
        for b in lst:
            if len([e for e in elegidos if e[0] == g]) >= cupo or len(elegidos) >= n:
                break
            if b["slug"] not in vistos:
                vistos.add(b["slug"])
                elegidos.append((g, b))
    return elegidos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", choices=BASES, default="publicada")
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=83)
    a = ap.parse_args()
    base = BASES[a.base]
    SALIDA.mkdir(parents=True, exist_ok=True)
    hallazgos = []
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        nav = p.chromium.launch()
        try:
            ctx = nav.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            for g, b in muestra(a.n, a.seed):
                url = f"{base}/recomendaciones/libros/{b['slug']}/"
                pg = ctx.new_page()
                cons, malas = [], []
                pg.on("console", lambda m, c=cons: c.append(m.text) if m.type == "error" else None)
                pg.on("response", lambda r, m=malas: m.append((r.status, r.url)) if r.status >= 400 and urlsplit(r.url).netloc == urlsplit(base).netloc else None)
                resp = pg.goto(url, wait_until="networkidle")
                def anota(clase, **kw):
                    hallazgos.append({"clase": clase, "grupo": g, "slug": b["slug"], **kw})
                if resp.status != 200:
                    anota("status", status=resp.status)
                for c in cons:
                    anota("consola", detalle=c[:200])
                for st, u in malas:
                    anota("respuesta_4xx", status=st, url=u)
                h1 = pg.locator("h1").first.inner_text()
                if norm(re.split(r"[:(.]", b["titulo"])[0]) not in norm(h1):
                    anota("h1_vs_catalogo", h1=h1, titulo=b["titulo"])
                enlaces = pg.eval_on_selector_all(
                    "main a[href]", "els => els.map(e => [e.href, e.innerText.trim()])")
                fichas = {(h, t) for h, t in enlaces
                          if re.search(r"/recomendaciones/(?:autores|editoriales|generos)/[^/#?]+/$", urlsplit(h).path + "")
                          and not urlsplit(h).fragment}
                for href, texto in fichas:
                    r2 = ctx.request.get(href)
                    if r2.status != 200:
                        anota("enlace_ficha_roto", href=href, status=r2.status)
                        continue
                    if "/autores/" in href or "/editoriales/" in href:
                        dpg = ctx.new_page()
                        dpg.goto(href, wait_until="domcontentloaded")
                        dh1 = dpg.locator("h1").first.inner_text()
                        dpg.close()
                        if texto and norm(texto) not in norm(dh1) and norm(dh1) not in norm(texto):
                            anota("texto_vs_destino", href=href, texto=texto, h1_destino=dh1)
                # «Más del autor» (#q=nombre) debe devolver al menos un autor en el índice
                for href, texto in enlaces:
                    if "/recomendaciones/autores/#q=" in href:
                        dpg = ctx.new_page()
                        dpg.goto(href, wait_until="networkidle")
                        # El contador lo reescribe el filtro en JS: con una espera fija de 400 ms se leía antes de
                        # tiempo y salían «0 autores» que no lo eran (24/12). Se espera a que diga ≥ 1 (hasta 8 s).
                        if not autores_encontrados(dpg):
                            anota("mas_del_autor_vacio", href=href)
                        dpg.close()
                ed = b.get("editorial_catalogo_slug")
                if ed and any("/recomendaciones/editoriales/" in h for h, _ in enlaces) and not any(f"/editoriales/{ed}/" in h for h, _ in enlaces):
                    anota("editorial_distinta_del_catalogo", editorial_slug=ed)
                if any(h["slug"] == b["slug"] for h in hallazgos):
                    pg.screenshot(path=str(SALIDA / f"{b['slug'][:80]}.png"))
                pg.close()
        finally:
            nav.close()
    resumen = {}
    for h in hallazgos:
        resumen[h["clase"]] = resumen.get(h["clase"], 0) + 1
    (RAIZ / "qa-artifacts" / "enlaces-fichas.json").write_text(json.dumps({"resumen": resumen, "hallazgos": hallazgos}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"resumen": resumen}, ensure_ascii=False))
    return 1 if hallazgos else 0


if __name__ == "__main__":
    sys.exit(main())
