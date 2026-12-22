#!/usr/bin/env python3
"""Índice del catálogo para los bots de comunidad: recomendaciones/bot-books.json (+ trozos en recomendaciones/bot-books/).

Solo lleva lo que consume el buscador (bots/book-finder.mjs): texto para buscar, categorías, edad mínima, fecha, precios
por formato y enlaces. Lo que se deriva (enlace a la web, tag de afiliado, portada del libro, buscador de Amazon por ISBN)
no se guarda: lo reconstruye bots/book-index.mjs. El catálogo entero (26.125 libros) ocupaba 25 MB en un solo fichero y
data/ no se publica; ahora son trozos por hash del id (~0,7 MB cada uno) bajo un prefijo público.

Lo materializa la misma cadena que las fichas (scripts/materializar_generados.py), así que nunca se desincroniza del
catálogo. `--check` falla si lo que hay en disco no es lo que saldría del catálogo y si el índice no cubre cada libro
publicado (ni más ni menos).

    python scripts/build-bot-index.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_catalogue_store as catalogue_store  # noqa: E402
from portada_provisional import en_la_web  # noqa: E402
import reading_cover_store as cover_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WEB = "https://davidportodiaz.com"
MANIFEST = "recomendaciones/bot-books.json"
TROZOS = "recomendaciones/bot-books"
SCHEMA = 2
LIBROS_POR_TROZO = 2000
AFILIADO = "davidporto-21"
# Enlace estándar de compra: solo se guarda el código; el resto de variantes (linkCode=osi…) se guarda entero.
URL_DP = re.compile(r"^https://www\.amazon\.es/dp/([A-Z0-9]{10})\?tag=" + AFILIADO + r"&linkCode=ogi&th=1&psc=1$")


def edad_minima(texto):
    m = re.search(r"(\d+)", texto or "")
    return int(m.group(1)) if m else None


def numero_de_trozos(total: int) -> int:
    """Potencia de dos con holgura: el reparto solo cambia cuando el catálogo duplica su tamaño."""
    n = 1
    while n * LIBROS_POR_TROZO < total:
        n *= 2
    return n


def trozo_de(libro_id: str, n: int) -> int:
    return zlib.crc32(libro_id.encode("utf-8")) % n


def _portada(b, bases, site):
    if not b.get("portada_local"):
        return None
    url = cover_store.public_url(b["portada_local"], site=site)
    base, _, nombre = url.rpartition("/")
    if base not in bases:
        bases.append(base)
    i = bases.index(base)
    return i if nombre == f"{b['id']}.webp" else f"{i}:{nombre}"


def _amazon(b):
    url = b.get("url_amazon_afiliada") or b.get("amazon_busqueda_isbn")
    if url and b["id"].startswith("isbn-") and url == f"https://www.amazon.es/s?k={b['id'][5:]}&tag={AFILIADO}":
        return None  # el lector lo reconstruye desde el id
    return url


def construir(cat: dict, site: str = WEB) -> dict[str, str]:
    """Ruta relativa → contenido de cada fichero del índice, a partir del catálogo."""
    nombres = {c["id"]: c["nombre"] for c in cat["categorias"] if c.get("activa", True)}
    ids_cat = sorted(nombres)
    pos = {c: i for i, c in enumerate(ids_cat)}
    por_libro: dict[str, list[int]] = {}
    for rel in cat["libro_categorias"]:
        if rel["categoria_id"] in pos:
            por_libro.setdefault(rel["libro_id"], []).append(pos[rel["categoria_id"]])
    bases: list[str] = []
    filas = []
    for b in cat["libros"]:
        if not en_la_web(b):  # solo libros con ficha en la web
            continue
        fila = {"i": b["id"], "t": b["titulo"], "a": b.get("autores") or [],
                "s": b.get("sinopsis_breve") or b.get("descripcion_breve") or "",
                "c": sorted(por_libro.get(b["id"], []))}
        if b.get("slug"):
            fila["u"] = b["slug"]   # ficha /recomendaciones/libros/<slug>/ (la antigua ruta de lectura no se publica: 404, #2352)
        edad = edad_minima(b.get("edad_recomendada"))
        if edad is not None:
            fila["e"] = edad
        if b.get("fecha_publicacion"):
            fila["f"] = b["fecha_publicacion"]
        formatos = {}
        for f in b.get("formatos_compra") or []:
            if f.get("url") and f.get("precio_centimos"):
                m = URL_DP.match(f["url"])
                formatos[f["formato"]] = [f["precio_centimos"], m.group(1) if m else f["url"]]
        if formatos:
            fila["p"] = formatos
        if (amazon := _amazon(b)):
            fila["x"] = amazon
        if (portada := _portada(b, bases, site)) is not None:
            fila["o"] = portada
        filas.append(fila)
    n = numero_de_trozos(len(filas))
    reparto: list[list[dict]] = [[] for _ in range(n)]
    for fila in sorted(filas, key=lambda r: r["i"]):
        reparto[trozo_de(fila["i"], n)].append(fila)
    def dump(x):
        return json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n"
    salida = {}
    trozos = []
    for k, libros in enumerate(reparto):
        ruta = f"{TROZOS}/{k:02d}.json"
        texto = dump({"schema_version": SCHEMA, "trozo": k, "libros": libros})
        salida[ruta] = texto
        trozos.append({"ruta": "/" + ruta, "libros": len(libros), "sha": hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12]})
    version = hashlib.sha256("".join(t["sha"] for t in trozos).encode()).hexdigest()[:12]
    salida[MANIFEST] = dump({"schema_version": SCHEMA, "version": version, "total": len(filas), "web": site,
                             "categorias": {c: nombres[c] for c in ids_cat}, "portada_bases": bases, "trozos": trozos})
    return salida


def cobertura(cat: dict, salida: dict[str, str]) -> list[str]:
    """Problemas de cobertura: libros publicados que el índice no trae, o que trae sin estar publicados."""
    publicados = {b["id"] for b in cat["libros"] if en_la_web(b)}
    manifiesto = json.loads(salida[MANIFEST])
    en_indice: list[str] = []
    for t in manifiesto["trozos"]:
        en_indice += [r["i"] for r in json.loads(salida[t["ruta"].lstrip("/")])["libros"]]
    problemas = []
    if len(en_indice) != len(set(en_indice)):
        problemas.append("ids repetidos en el índice")
    if falta := sorted(publicados - set(en_indice)):
        problemas.append(f"{len(falta)} libros publicados sin entrada en el índice: {', '.join(falta[:10])}")
    if sobra := sorted(set(en_indice) - publicados):
        problemas.append(f"{len(sobra)} entradas que no son libros publicados: {', '.join(sobra[:10])}")
    if manifiesto["total"] != len(publicados):
        problemas.append(f"total del manifiesto {manifiesto['total']} ≠ {len(publicados)} publicados")
    return problemas


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    cat = catalogue_store.load(root / "data" / "reading-catalogue.json")
    salida = construir(cat)
    errores = cobertura(cat, salida)
    previstos = set(salida)
    existentes = {p.relative_to(root).as_posix() for p in (root / TROZOS).glob("*.json")} if (root / TROZOS).is_dir() else set()
    desfasados = [r for r in sorted(previstos) if not (root / r).is_file() or (root / r).read_text(encoding="utf-8") != salida[r]]
    sobrantes = sorted(existentes - previstos)
    if args.check:
        if desfasados:
            errores.append(f"índice de bots desactualizado ({len(desfasados)} ficheros): {', '.join(desfasados[:5])}")
        if sobrantes:
            errores.append(f"trozos que ya no existen: {', '.join(sobrantes)}")
    else:
        for r in desfasados:
            (root / r).parent.mkdir(parents=True, exist_ok=True)
            (root / r).write_text(salida[r], encoding="utf-8", newline="\n")
        for r in sobrantes:
            (root / r).unlink()
    if errores:
        print("ERROR: " + "; ".join(errores), file=sys.stderr)
        return 1
    total = json.loads(salida[MANIFEST])["total"]
    peso = sum(len(t.encode("utf-8")) for t in salida.values())
    print(f"Índice de bots OK: {total} libros, {len(previstos) - 1} trozos, {peso // 1024} KB; "
          f"{len(desfasados)} ficheros {'pendientes' if args.check else 'actualizados'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
