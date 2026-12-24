"""El orden de fichas hermanas (pie Anterior/Siguiente): contenido coherente y al día."""
import importlib.util
import json
import re
from pathlib import Path

from contrato_libros import incumplen
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("page_order", ROOT / "scripts/build-page-order.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
PAGES = m.ROOT   # = ROOT salvo que PAGE_ORDER_ROOT apunte a otro árbol de páginas

full = m.build()
text = m.OUTPUT.read_text(encoding="utf-8")
assert text == m.render(full), "assets/page-order.generated.js no está al día"
assert m.parts_up_to_date(m.render_parts(full)), "recomendaciones/page-order/*.js no está al día"
manifest = json.loads(text[len(m.PREFIX):-len(m.SUFFIX)])
assert len(text) < 4096, "el manifiesto debe ser pequeño: los vecinos van en trozos"
assert [(f["prefix"], f["total"]) for f in manifest["families"]] == [(f["prefix"], len(f["items"])) for f in full["families"]]
data = full
prefixes = [f["prefix"] for f in data["families"]]
assert len(prefixes) == len(set(prefixes)) and "/editoriales/" in prefixes and "/atlas-literario/" in prefixes
malos = {}
for family in data["families"]:
    hrefs = [href for href, _ in family["items"]]
    assert len(hrefs) == len(set(hrefs)) >= 2, family["prefix"]
    for href, title in family["items"]:
        assert href.startswith(family["prefix"]) and href.endswith("/"), href
        if not (title and len(title) < 200 and (PAGES / href.strip("/") / "index.html").is_file()):
            malos[href] = f"título de {len(title or '')} caracteres o ficha inexistente"
    assert family["hub"]["href"].startswith("/") and family["hub"]["label"]
libros = {f"/recomendaciones/libros/{b['slug']}/": b["id"]
          for b in catalogue_store.load(ROOT / "data/reading-catalogue.json")["libros"]}
incumplen("ficha hermana con título y página", {libros[h]: m_ for h, m_ in malos.items() if h in libros})
assert not malos, malos
# Orden alfabético estable y sin acentos en editoriales
titles = [t for _, t in next(f for f in data["families"] if f["prefix"] == "/editoriales/")["items"]]
assert [m.sort_key(t) for t in titles] == sorted(m.sort_key(t) for t in titles)
# El script de la página debe permitir el CSP de las fichas: scripts propios, sin fetch
assert not re.search(r"fetch\(['\"]/assets/page-order", (ROOT / "assets/v1-editorial-interior-v4.js").read_text(encoding="utf-8"))
# Clase de fallo: un título largo (ficha académica de 200+ caracteres) se acota en el rótulo, nunca tumba el gate
largo = "Análisis de la percepción del profesorado sobre el uso de recursos digitales para la prevención de conductas disruptivas en un centro de educación especial en la etapa de educación básica obligatoria. " * 2
corto = m.shorten(largo)
assert len(corto) <= m.MAX_TITLE + 1 and corto.endswith("…") and " " + corto[-2] != "  ", corto
assert m.shorten("Título corto") == "Título corto"

# --- Trozos: mismos vecinos que el índice completo (lo que pintaba el pie antes de trocear) y tamaño acotado.
def vecinos_antiguos(family, href):
    repetidas = family.get("repetidas") or {}   # otra edición de una entrega de saga: los vecinos de la que la representa
    items = [x for x in family["items"] if x[0] not in repetidas]
    i = [h for h, _ in items].index(repetidas.get(href, href))
    pos = [h for h, _ in family["items"]].index(href)
    return [pos, *(items[i - 1] if i else ["", ""]), *(items[i + 1] if i + 1 < len(items) else ["", ""])]


def comprobar_trozos(data, parts):
    leidos = {}
    for name, body in parts.items():
        assert len(body.encode("utf-8")) <= m.MAX_PART_BYTES, (name, len(body))
        assert body.startswith(m.PART_PREFIX) and body.endswith(m.SUFFIX)
        leidos[name] = json.loads(body[len(m.PART_PREFIX):-len(m.SUFFIX)])
    visto = 0
    for fi, family in enumerate(data["families"]):
        for href, _ in family["items"]:
            part = leidos[f"{m.bucket_of(href):03d}.js"]
            entry = part["e"][href]
            assert entry[0] == fi and part["f"][fi] == [family["prefix"], family["hub"]["href"], family["hub"]["label"], len(family["items"])]
            assert entry[1:] == vecinos_antiguos(family, href), href
            visto += 1
    assert visto == sum(len(f["items"]) for f in data["families"]) == sum(len(p["e"]) for p in leidos.values())


comprobar_trozos(data, m.render_parts(data))
# Muestra sintética con acentos, extremos de familia y un trozo lleno: el reparto no pierde ni cruza vecinos.
sint = {"families": [{"prefix": "/x/", "hub": {"href": "/x/", "label": "X"},
                      "items": [[f"/x/ñandú-{i}/", f"Título {i}"] for i in range(3000)]},
                     {"prefix": "/y/", "hub": {"href": "/y/", "label": "Y"}, "items": [["/y/a/", "A"], ["/y/b/", "B"]]}]}
comprobar_trozos(sint, m.render_parts(sint))
# Tamaño máximo por trozo con el catálogo real y con 30 000 fichas de títulos largos (peor caso razonable)
peor = {"families": [{"prefix": "/z/", "hub": {"href": "/z/", "label": "Z"},
                      "items": [[f"/z/{'a' * 60}-{i}/", "T" * m.MAX_TITLE] for i in range(30000)]}]}
assert max(len(t.encode("utf-8")) for t in m.render_parts(peor).values()) <= m.MAX_PART_BYTES
# El hash de la página (JS) y el del generador (Python) deben coincidir: se ejecuta el mismo bucle en node
js_src = (ROOT / "assets/v1-editorial-interior-v4.js").read_text(encoding="utf-8")
assert "2166136261" in js_src and "16777619" in js_src and "% 512" in js_src and m.BUCKETS == 512
assert "/recomendaciones/page-order/" in js_src and m.PARTS_URL == "/recomendaciones/page-order/"
import shutil, subprocess
if shutil.which("node"):
    muestra = [h for f in data["families"] for h, _ in f["items"][:40]] + [f"/x/ñandú-{i}/" for i in range(50)] + ["/x/日本語/"]
    code = ("const l=JSON.parse(process.argv[1]);console.log(JSON.stringify(l.map(here=>{let h=2166136261;"
            "for(let i=0;i<here.length;i+=1)h=Math.imul(h^here.charCodeAt(i),16777619)>>>0;return h%512;})))")
    salida = json.loads(subprocess.run(["node", "-e", code, json.dumps(muestra)], capture_output=True, text=True, check=True).stdout)
    assert salida == [m.bucket_of(h) for h in muestra], "hash JS y Python distintos"
print("PASS: page order")
