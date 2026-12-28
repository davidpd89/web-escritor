#!/usr/bin/env python3
"""Atlas por ciudades: autores, libros y lugares de cada ciudad (encargo de David, 26/12/2026).

Fases (cada una deja su resultado en data/atlas/ y la siguiente parte de él; nada se publica sin fuente):

  wikidata   Lugar de nacimiento (P19), muerte (P20) y residencia (P551) con coordenadas (P625) de los
             autores del catálogo que ya tienen su identificador de Wikidata. Por lotes, con pausas y
             respetando 429/Retry-After. -> data/atlas/ciudades-wikidata.json
  lugares    Lugares de cada ciudad con relación documentada en Wikidata con un autor del catálogo
             (casa o museo que lleva su nombre, lugar donde se ambienta una obra suya, rodaje de una
             adaptación). -> data/atlas/ciudades-lugares.json
  libros     Busca en las sinopsis editoriales nombres de ciudad con contexto de ambientación. Con
             --muestra N imprime N casos al azar por regla para medir la precisión a mano.
  clases     Marca cada lugar como asentamiento, municipio o región (por clase de Wikidata) y trae la entidad
             superior de cada población, para subir los barrios a su ciudad.
  construir  Junta todo y escribe data/atlas/ciudades.json con las ciudades que llegan al mínimo.

Uso:
  python scripts/atlas_ciudades.py wikidata
  python scripts/atlas_ciudades.py lugares
  python scripts/atlas_ciudades.py libros --muestra 50 --semilla 7
  python scripts/atlas_ciudades.py construir
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import random
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT_WD = DATA / "atlas" / "ciudades-wikidata.json"
OUT_PLACES = DATA / "atlas" / "ciudades-lugares.json"
OUT_BOOKS = DATA / "atlas" / "ciudades-libros.json"
IN_DOCUMENTED = DATA / "atlas" / "libros-lugares.json"
OUT = DATA / "atlas" / "ciudades.json"
ENDPOINT = "https://query.wikidata.org/sparql"
# Cliente genérico (norma): sin correo ni nombre de persona.
USER_AGENT = "atlas-ciudades/1.0 (consulta por lotes de datos CC0 de Wikidata)"
# «mul» (igual en todos los idiomas): Wikidata borra el español cuando coincide; sin él salía «Q8337» por «Harry Potter».
LANGS = "es,mul,en,ca,gl,eu,pt,fr,it,de"
PAUSE = 2.0
BATCH = 150

# Tipos que no son ciudad sino una parte de ella: se suben a la entidad que los contiene (P131).
SUBCITY = {
    "Q123705", "Q2983893", "Q4286337", "Q211690", "Q1394476", "Q17343829", "Q15715406", "Q1907114",
    "Q16739079", "Q20202352", "Q1640628", "Q16110", "Q7930989", "Q1763214", "Q3191695", "Q2198484", "Q5154047",
    "Q16858213", "Q1500350", "Q36784", "Q1054813", "Q18325436", "Q3685463", "Q408804",
}
# Misma ciudad con dos entidades (región metropolitana o distritos especiales): se cuentan en una.
ALIAS = {"Q23306": "Q84", "Q7473516": "Q1490", "Q11299": "Q60", "Q18419": "Q60", "Q18424": "Q60", "Q18426": "Q60", "Q18432": "Q60"}
# Por clase, no por lista (n22, 27/12/2026): en Wikidata el municipio de España (Q2074737), el de Galicia o el concejo
# de Asturias no cuelgan de «asentamiento humano» (Q486972), pero sí de «municipio» (Q15284). Cuenta como población
# la entidad que es asentamiento, o municipio que no sea a la vez país ni división de primer o segundo nivel.
SETTLEMENT_CLASS = "Q486972"
MUNICIPALITY_CLASS = "Q15284"
REGION_CLASSES = ("Q6256", "Q10864048", "Q13220204")


def settlement(p: dict | None) -> bool:
    if not p:
        return False
    return bool(p.get("asentamiento")) or (bool(p.get("municipio")) and not p.get("region"))


# Lugares que no son ciudades (hospitales, países, regiones): se descartan si no se pueden subir.
NOT_CITY = {"Q6256", "Q3624078", "Q35657", "Q107390", "Q16917", "Q1802963", "Q10742"}


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower()


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", norm(text)).strip("-")


def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def save_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def sparql(query: str, tries: int = 6) -> list[dict]:
    body = urllib.parse.urlencode({"query": query, "format": "json"}).encode()
    for attempt in range(tries):
        request = urllib.request.Request(ENDPOINT, data=body, headers={
            "User-Agent": USER_AGENT, "Accept": "application/sparql-results+json",
            "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return json.load(response)["results"]["bindings"]
        except urllib.error.HTTPError as error:
            if error.code in (429, 503, 502, 504):
                wait = int(error.headers.get("Retry-After") or 0) or 10 * (attempt + 1)
                print(f"  {error.code}: espero {wait} s", file=sys.stderr)
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError) as error:
            print(f"  red: {error}; reintento", file=sys.stderr)
            time.sleep(10 * (attempt + 1))
    raise RuntimeError("Wikidata no responde")


def qid(binding: dict, key: str) -> str | None:
    value = binding.get(key, {}).get("value")
    return value.rsplit("/", 1)[-1] if value and "/entity/" in value else None


def val(binding: dict, key: str) -> str | None:
    return binding.get(key, {}).get("value")


def coord(text: str | None):
    m = re.match(r"Point\(([-0-9.eE]+) ([-0-9.eE]+)\)", text or "")
    return [round(float(m.group(2)), 5), round(float(m.group(1)), 5)] if m else None


def batches(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i:i + size]


# ---------------------------------------------------------------- autores

def catalogue_authors() -> list[dict]:
    data = json.loads((DATA / "reading-authors.json").read_text(encoding="utf-8"))
    return data["autores"]


API = "https://www.wikidata.org/w/api.php"


def api_entities(ids: list[str], props: str = "labels|claims|sitelinks") -> dict:
    query = urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(ids), "props": props,
                                    "languages": "es|mul|en|ca|pt|fr", "sitefilter": "eswiki", "format": "json"})
    for attempt in range(6):
        request = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return json.load(response).get("entities", {})
        except urllib.error.HTTPError as error:
            if error.code in (429, 502, 503, 504):
                wait = int(error.headers.get("Retry-After") or 0) or 10 * (attempt + 1)
                print(f"  {error.code}: espero {wait} s", file=sys.stderr)
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError) as error:
            print(f"  red: {error}; reintento", file=sys.stderr)
            time.sleep(10 * (attempt + 1))
    raise RuntimeError("Wikidata no responde")


def _claim_ids(entity: dict, prop: str) -> list[str]:
    out = []
    for claim in entity.get("claims", {}).get(prop, []):
        value = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(value, dict) and value.get("id") and claim.get("rank") != "deprecated":
            out.append(value["id"])
    return out


def _label(entity: dict) -> str | None:
    labels = entity.get("labels", {})
    for lang in ("es", "mul", "en", "ca", "pt", "fr"):
        if lang in labels:
            return labels[lang]["value"]
    return None


def place_details(qids: list[str], places: dict, save: dict | None = None) -> None:
    """Etiqueta, coordenadas, país, tipos, entidad superior (P131) y población de cada lugar (API de Wikidata)."""
    todo = [q for q in qids if q not in places]
    for n, chunk in enumerate(batches(todo, 50), 1):
        entities = api_entities(chunk)
        for q in chunk:
            e = entities.get(q, {})
            c = None
            for claim in e.get("claims", {}).get("P625", [])[:1]:
                v = claim.get("mainsnak", {}).get("datavalue", {}).get("value") or {}
                if "latitude" in v:
                    c = [round(v["latitude"], 5), round(v["longitude"], 5)]
            pops = []
            for claim in e.get("claims", {}).get("P1082", []):
                try:
                    pops.append(int(float(claim["mainsnak"]["datavalue"]["value"]["amount"])))
                except (KeyError, ValueError, TypeError):
                    pass
            country = (_claim_ids(e, "P17") or [None])[0]
            eswiki = e.get("sitelinks", {}).get("eswiki", {}).get("title")
            places[q] = {"label": _label(e), "coord": c, "country": country, "country_label": None,
                         "inst": _claim_ids(e, "P31"), "parent": _claim_ids(e, "P131")[:3], "pop": max(pops or [0]),
                         "eswiki": "https://es.wikipedia.org/wiki/" + urllib.parse.quote(eswiki.replace(" ", "_")) if eswiki else None}
        if n % 10 == 0:
            print(f"  lugares: lote {n} de {len(todo) // 50 + 1}", file=sys.stderr)
            if save is not None:
                save_json(OUT_WD, save)
        time.sleep(0.5)
    # Nombre del país en castellano.
    countries = sorted({p["country"] for p in places.values() if p.get("country") and not p.get("country_label")})
    names = load_json(OUT_WD, {}).get("paises", {}) if save is None else save.setdefault("paises", {})
    missing = [c for c in countries if c not in names]
    for chunk in batches(missing, 50):
        for q, e in api_entities(chunk, "labels").items():
            names[q] = _label(e)
        time.sleep(0.5)
    for p in places.values():
        if p.get("country") and not p.get("country_label"):
            p["country_label"] = names.get(p["country"])
    if save is not None:
        save_json(OUT_WD, save)


def city_of(q: str, places: dict, depth: int = 0) -> str | None:
    """Sube barrios y distritos a su ciudad. Devuelve None si no es una población."""
    q = ALIAS.get(q, q)
    p = places.get(q)
    if not p or depth > 3:
        return None
    inst = set(p["inst"])
    if inst & SUBCITY:
        return city_of(p["parent"][0], places, depth + 1) if p["parent"] else None
    if inst & NOT_CITY or not p.get("label") or re.fullmatch(r"Q\d+", p["label"]):
        return None
    up = ALIAS.get((p.get("parent") or [None])[0], (p.get("parent") or [None])[0])
    parent = places.get(up) if up and up != q else None
    if parent and settlement(p):
        # Población que cuelga de un distrito o municipio de una ciudad (Hampstead > Camden > Londres): es un barrio.
        if set(parent.get("inst") or []) & SUBCITY:
            return city_of(p["parent"][0], places, depth + 1)
        # Misma ciudad con dos entidades y el mismo nombre (Tokio ciudad y Tokio metrópoli): se cuenta en la superior.
        if parent.get("label") == p.get("label") and settlement(parent):
            return city_of(p["parent"][0], places, depth + 1) or q
    return q


def _class_members(chunk: list[str], classes: tuple[str, ...]) -> set[str]:
    values = " ".join("wd:" + c for c in classes)
    try:
        rows = sparql("SELECT DISTINCT ?c WHERE { VALUES ?c { " + " ".join("wd:" + q for q in chunk)
                      + " } VALUES ?t { " + values + " } ?c wdt:P31/wdt:P279* ?t . }", tries=3)
    except urllib.error.HTTPError as error:
        # 500 = la consulta se pasa de tiempo en el servidor: se parte el lote; un lugar suelto que falla no es miembro.
        if error.code != 500 or len(chunk) == 1:
            if len(chunk) == 1:
                return set()
            raise
        half = len(chunk) // 2
        return _class_members(chunk[:half], classes) | _class_members(chunk[half:], classes)
    return {qid(r, "c") for r in rows}


def mark_settlements(places: dict, save: dict | None = None) -> None:
    """asentamiento: subclase de asentamiento humano (Q486972); municipio: subclase de municipio (Q15284);
    region: país o división de primer o segundo nivel. settlement() decide con las tres marcas."""
    todo = [q for q, p in places.items() if not {"asentamiento", "municipio", "region"} <= set(p)]
    for n, chunk in enumerate(batches(todo, 100), 1):
        marks = {"asentamiento": _class_members(chunk, (SETTLEMENT_CLASS,)),
                 "municipio": _class_members(chunk, (MUNICIPALITY_CLASS,)),
                 "region": _class_members(chunk, REGION_CLASSES)}
        for q in chunk:
            for key, yes in marks.items():
                places[q][key] = q in yes
        if save is not None:
            save_json(OUT_WD, save)
        if n % 10 == 0:
            print(f"  clases: lote {n} de {len(todo) // 100 + 1}", file=sys.stderr)
        time.sleep(PAUSE)


def refresh_classes(cache: dict) -> None:
    """Marca las clases que falten y trae la entidad superior de cada población y de cada distrito (dos niveles),
    para que city_of() suba los barrios a su ciudad. Solo consulta lo que no esté ya en la caché."""
    places = cache["lugares"]
    mark_settlements(places, cache)
    for _ in range(2):
        ups = sorted({p["parent"][0] for p in places.values() if p.get("parent")
                      and (settlement(p) or set(p.get("inst") or []) & SUBCITY)} - set(places))
        if not ups:
            break
        place_details(ups, places, cache)
        mark_settlements(places, cache)
    save_json(OUT_WD, cache)


def cmd_wikidata(args) -> int:
    authors = catalogue_authors()
    with_qid = [a for a in authors if re.fullmatch(r"Q\d+", str(a.get("wikidata") or ""))]
    print(f"autores: {len(authors)}; con Wikidata: {len(with_qid)}; con lugar de nacimiento en texto: "
          f"{sum(1 for a in authors if a.get('lugar_nacimiento'))}; con fecha de muerte: "
          f"{sum(1 for a in authors if a.get('fallecimiento'))}", file=sys.stderr)
    cache = load_json(OUT_WD, {"autores": {}, "lugares": {}})
    todo = [a["wikidata"] for a in with_qid if a["wikidata"] not in cache["autores"]]
    for n, chunk in enumerate(batches(todo, BATCH), 1):
        values = " ".join("wd:" + q for q in chunk)
        rows = sparql(f"""
SELECT ?a ?prop ?place WHERE {{
  VALUES ?a {{ {values} }}
  VALUES (?prop ?pp) {{ ("P19" wdt:P19) ("P20" wdt:P20) ("P551" wdt:P551) }}
  ?a ?pp ?place .
}}""")
        for q in chunk:
            cache["autores"].setdefault(q, {"P19": [], "P20": [], "P551": []})
        for r in rows:
            place = qid(r, "place")
            if place and place not in cache["autores"][qid(r, "a")][val(r, "prop")]:
                cache["autores"][qid(r, "a")][val(r, "prop")].append(place)
        print(f"  autores: lote {n} de {len(todo) // BATCH + 1}", file=sys.stderr)
        save_json(OUT_WD, cache)
        time.sleep(PAUSE)
    place_ids = sorted({p for v in cache["autores"].values() for ps in v.values() for p in ps})
    place_details(place_ids, cache["lugares"])
    parents = sorted({par for q in place_ids for par in cache["lugares"].get(q, {}).get("parent", [])[:1]
                      if set(cache["lugares"][q]["inst"]) & SUBCITY})
    place_details(parents, cache["lugares"])
    mark_settlements(cache["lugares"])
    cache["fecha"] = date.today().isoformat()
    save_json(OUT_WD, cache)
    stats = Counter(k for v in cache["autores"].values() for k, ps in v.items() if ps)
    print(f"con P19: {stats['P19']}, con P20: {stats['P20']}, con P551: {stats['P551']}; lugares: {len(cache['lugares'])}")
    return 0


# ---------------------------------------------------------------- libros

# Nombres que también son palabra común, nombre de pila o club: no se buscan en las sinopsis.
AMBIGUOUS = {
    "León", "Victoria", "Paz", "La Paz", "Mérida", "Santiago", "Concepción", "Florencia", "Mercedes", "Rosario",
    "Trinidad", "Lorena", "Santa Fe", "San José", "Reading", "Bath", "Nice", "Mobile", "Split", "Sydney", "Hamilton",
    "Lincoln", "Wellington", "Jackson", "Columbus", "Austin", "Charlotte", "Phoenix", "Orlando", "Aurora", "Regina",
    "Eugene", "Salvador", "Natal", "Belén", "Medina", "Soria", "Bari", "Toledo", "Cartagena", "Córdoba", "Cambridge",
    "Valencia", "Granada", "San Luis", "Santa Cruz", "Guadalupe", "Esperanza", "Dolores", "Asunción", "Lugo", "Jaén",
    "Ávila", "Cuenca", "Teruel", "Segovia", "Palencia", "Zamora", "Huelva", "Almería", "Murcia", "Castellón", "Gerona",
    "Leeds", "Derby", "Durham", "Kent", "Essex", "Hollywood", "Venus", "Marte", "Troya", "Babilonia", "Atlántida",
    "Edén", "Montería", "Coro", "Ensanche", "Guadalajara", "San Fernando", "Trujillo", "Sodoma", "Jericó", "Tebas", "Esparta", "Atenas", "Cartago", "Pompeya", "Alba", "Elche", "Getafe",
    "Marbella", "Mónaco", "Andorra", "Singapur", "Kuwait", "Luxemburgo", "Yibuti", "Panamá", "México", "Guatemala",
    "Brasilia", "Delhi", "Washington", "Georgia", "Florida", "Virginia", "Carolina", "Nevada", "Jordan", "Paris",
}
# Contexto de ambientación. {C} es el nombre de la ciudad. Cada regla se mide por separado (cmd_libros --muestra).
RULES = {
    "ambientada": r"(?:\b[Aa]mbientad[ao]s?|\b[Tt]ranscurren?|(?:acción|historia|novela|trama|obra|relato|thriller|libro|saga)"
                  r"(?:\s+[\wáéíóúñü]+){0,3}?\s+(?:se desarrollan?|tienen? lugar|se sitúan?|situad[ao]s?|se ambienta))"
                  r"(?:\s+[\wáéíóúñü,]+){0,4}?\s+(?:en|entre)\s+(?:la\s+|el\s+|un\s+|una\s+)?{C}\b",
    "en_la_de": r"\ben\s+(?:la|el|aquella|aquel|una|un)\s+{C}\s+(?:de|del)\s+(?:los|las|la|el|finales|principios|mediados|posguerra|entreguerras|la\s+posguerra|\d{4}|siglo|[A-ZÁÉÍÓÚ])",
    "ciudad_fecha": r"(?:^|[.!?»]\s+|\n){C},\s+(?:\d{4}|años|verano|invierno|otoño|primavera|siglo|finales|principios|mediados)\b",
    "calles_de": r"\b(?:calles|barrios|callejones|bajos fondos|suburbios|arrabales|tabernas|cafés|palacios|azoteas|tejados"
                 r"|alta sociedad|aristocracia|burguesía|élites|periferia|afueras|hampa|noches)\s+(?:de|del)\s+(?:la\s+)?{C}\b",
    "viaje": r"\b(?:llega|llegan|regresa|regresan|vuelve|vuelven|se muda|se mudan|se traslada|se trasladan|huye|huyen"
             r"|se instala|se instalan|aterriza|desembarca|emigra|emigran)\s+a\s+(?:la\s+)?{C}\b",
    # n23 (27/12): más formas de contexto. Se miden igual (40 al azar; se quedan solo con 38 aciertos o más).
    "recorre": r"\b(?:recorre|recorren|recorrido por|deambula por|deambulan por|pasea por|pasean por|vaga por|vagan por"
               r"|callejea por)\s+(?:las\s+calles\s+de\s+|los\s+barrios\s+de\s+)?(?:la\s+)?{C}\b",
    "corazon_de": r"\b(?:en|desde)\s+(?:el\s+corazón|pleno\s+centro|el\s+centro\s+histórico|el\s+casco\s+antiguo|las\s+afueras"
                  r"|los\s+alrededores|un\s+barrio|un\s+suburbio|un\s+piso|un\s+ático|una\s+pensión|un\s+café|una\s+librería"
                  r"|un\s+hotel|una\s+comisaría|un\s+colegio|el\s+puerto)\s+(?:de|del)\s+(?:la\s+)?{C}\b",
    "en_la_adj": r"\ben\s+(?:la|el|aquella|aquel)\s+{C}\s+(?:nazarí|musulmana|árabe|andalusí|romana|medieval|barroca|renacentista"
                 r"|imperial|colonial|virreinal|franquista|republicana|ocupada|sitiada|bombardeada|modernista|bohemia|contemporánea"
                 r"|actual|de\s+hoy|moderna|decimonónica|victoriana|isabelina|ilustrada|de\s+posguerra|de\s+entreguerras)\b",
    "escenario": r"\b(?:con|teniendo)\s+(?:la\s+|el\s+)?{C}\s+(?:[\wáéíóúñü]+\s+){0,3}?(?:como|de)\s+(?:escenario|telón de fondo)\b",
}
# n23: nombres que también son de otra ciudad (por eso siguen en AMBIGUOUS) y que en este catálogo, de editoriales
# españolas, casi siempre son la española. Solo entran con una regla de contexto (nunca sueltos) y si la sinopsis no
# nombra el otro país. Se miden juntos como la regla «ambiguas».
AMBIGUOUS_ES = {
    "Valencia": ("Q8818", r"Venezuela|venezolan|Carabobo|Valencia\s+(?:C\.?\s?F|Basket)"),
    "Granada": ("Q8810", r"Nicaragua|nicaragüense"),
    "Córdoba": ("Q5818", r"Argentina|argentin"),
    "Toledo": ("Q5836", r"Ohio|Estados Unidos|EE\.?\s?UU"),
}
# Otras formas de nombrar Ciudad de México en las sinopsis.
EXTRA_NAMES = {"México D. F.": "Q1489", "México D.F.": "Q1489", "México DF": "Q1489", "CDMX": "Q1489",
               "Ciudad de Méjico": "Q1489", "A Coruña": "Q8757"}
# Regla «titulo» (n23): la ciudad en el título («Granada, 1492», «La Valencia de…»). Fuera guías, planos y mapas.
GUIDE = re.compile(r"\b(?:Gu[ií]a|Guide|Plano|Mapa|Callejero|Lonely Planet|Top 10|Trotamundos|Michelin|Marco Polo)\b", re.I)
GUIDE_CATEGORY = re.compile(r"Viajes|Mapas|Guías")
FICTION = re.compile(r"Ficción por género|Ficción contemporánea|Ficción histórica|Ficción clásica|> Literaria|Acción y aventura"
                     r"|Literatura mundial|Policíaca|Fantasía|Novelas|Cómics|Manga|Historias cortas|Romántica|Teatro")
NOT_FICTION = re.compile(r"Ensayos|teoría literaria|universitarios|Poesía|Biografías|Viajes|^Historia >|Arqueología")
# Precisión medida a mano leyendo casos al azar (26/12/2026, .ci/samuel-atlas-2026-12-26.md): solo se publican
# las reglas con 95 aciertos de cada 100 o más. Semilla 11, 50 por regla (o todas si hay menos).
PRECISION = {
    "ambientada": {"aciertos": 26, "leidos": 26},
    "ciudad_fecha": {"aciertos": 50, "leidos": 50},
    "calles_de": {"aciertos": 48, "leidos": 50},
    "viaje": {"aciertos": 44, "leidos": 46},
    "en_la_de": {"aciertos": 44, "leidos": 46},
    # n23 (27/12/2026): 40 al azar por regla (semilla 77) o todas si hay menos; se aprueba con 38 de 40 (95 %) o más.
    "titulo_en": {"aciertos": 26, "leidos": 27},
    "ambiguas": {"aciertos": 36, "leidos": 36},
    "corazon_de": {"aciertos": 19, "leidos": 20},
    "titulo_de": {"aciertos": 26, "leidos": 31},
    "en_la_adj": {"aciertos": 18, "leidos": 20},
    "recorre": {"aciertos": 8, "leidos": 9},
}
APPROVED = sorted(r for r, p in PRECISION.items() if p["aciertos"] * 100 >= 95 * p["leidos"])
# Ruido antes del nombre: editoriales, universidades, clubes, premios, biografía del autor.
NOISE_BEFORE = re.compile(
    r"(?:Penguin|Random House|Editorial|Ediciones|Universidad|Universitat|University|Premio|F\.?\s?C\.?|Club|Real|Atlético"
    r"|nacid[oa]|naci[óo]|vive|reside|residente|afincad[oa]|trabaja|estudi[óo]|licenciad[oa]|doctor[a]?|catedrátic[oa]"
    r"|profesor[a]?|periodista|autor[a]?)\b[^.]{0,40}$", re.I)
NOISE_AFTER = re.compile(r"^(?:['’]s\b|\s*(?:F\.?\s?C\b|Fútbol|C\.F\.|SA\b|S\.A\.))")
# Párrafo de biografía del autor pegado a la sinopsis: no dice dónde pasa el libro.
BIO = re.compile(r"\b(?:nació|nacid[oa]|es autora?|ha publicado|tiene (?:editados|publicados)|licenciad[oa]|se licenció|doctora? en"
                 r"|estudió|ha sido traducid|galardonad[oa]|colabora en|ha trabajado|es profesora?|es periodista|su primera novela"
                 r"|sus libros|su obra ha)\b", re.I)


def published_books() -> list[dict]:
    sys.path.insert(0, str(ROOT / "scripts"))
    import portada_provisional  # noqa: E402
    books = []
    for path in sorted(glob.glob(str(DATA / "reading-catalogue" / "libros" / "*.json"))):
        books += [b for b in json.loads(Path(path).read_text(encoding="utf-8")) if portada_provisional.en_la_web(b)]
    return books


def synopsis_text(book: dict) -> str:
    if book.get("sinopsis_tipo") not in ("extracto_editorial", "resumen_documentado"):
        return ""
    return book.get("sinopsis_completa") or book.get("sinopsis_breve") or ""


def gazetteer(cache: dict, common_words: set | None = None) -> dict:
    """Nombre en castellano -> ciudad. Grandes ciudades de Wikidata y ciudades de los autores; sin homónimos."""
    big = cache.get("grandes")
    if big is None:
        rows = sparql("""
SELECT ?c ?es ?pop ?country ?countryLabel ?co WHERE {
 ?c wdt:P1082 ?pop . FILTER(?pop > 200000)
 ?c wdt:P31/wdt:P279? wd:Q515 .
 ?c wdt:P17 ?country . OPTIONAL { ?c wdt:P625 ?co }
 ?c rdfs:label ?es FILTER(lang(?es)="es")
 SERVICE wikibase:label { bd:serviceParam wikibase:language "es,mul,en". }
}""")
        big = {}
        for r in rows:
            q = qid(r, "c")
            entry = big.setdefault(q, {"label": val(r, "es"), "pop": 0, "country": qid(r, "country"),
                                       "country_label": val(r, "countryLabel"), "coord": coord(val(r, "co"))})
            entry["pop"] = max(entry["pop"], int(float(val(r, "pop") or 0)))
        cache["grandes"] = big
        save_json(OUT_WD, cache)
    by_name: dict[str, set] = defaultdict(set)
    pops: dict[str, int] = {}
    for q, entry in big.items():
        # n23 (27/12): Zaragoza tiene dos entidades (Q10305 y el municipio Q31926034, con otro país en la caché): se
        # resuelve a la ciudad que contiene la entidad antes de buscar homónimos; si no, Zaragoza salía «homónima» de sí misma.
        q = ALIAS.get(q, q)
        if q in cache["lugares"]:
            q = city_of(q, cache["lugares"]) or q
        by_name[entry["label"]].add(q)
        pops[q] = max(pops.get(q, 0), entry["pop"])
    common_words = common_words or set()
    for q, entry in cache["lugares"].items():
        c = city_of(q, cache["lugares"])
        if c == q and entry.get("label") and entry.get("pop", 0) >= 20000 and settlement(entry):
            by_name[entry["label"]].add(q)
            pops[q] = max(pops.get(q, 0), entry["pop"])
    out = {}
    for name, qs in by_name.items():
        name = re.sub(r"^Municipio de ", "", name)
        if len(name) < 4 or name in AMBIGUOUS or not name[0].isupper() or norm(name) in common_words:
            continue
        ranked = sorted(qs, key=lambda q: -pops.get(q, 0))
        # Homónimos: solo si la primera es diez veces más poblada que la segunda.
        # (Dos entidades del mismo país con el mismo nombre, municipio y ciudad, son la misma ciudad.)
        def country(q):
            return (cache["lugares"].get(q) or big.get(q) or {}).get("country")
        if (len(ranked) > 1 and pops.get(ranked[0], 0) < 10 * pops.get(ranked[1], 1)
                and len({country(q) for q in ranked}) > 1):
            continue
        out[name] = ranked[0]
    return out


def lowercase_words(books: list[dict]) -> set:
    """Palabras que salen en minúscula 3 o más veces en las sinopsis (coro, montería, lima…): nombre ambiguo."""
    counts = Counter(w for b in books for w in re.findall(r"(?<![\w])[a-záéíóúñü]{4,}(?:\s[a-záéíóúñü]{2,})?", synopsis_text(b)))
    single = Counter()
    for phrase, n in counts.items():
        for w in {phrase, phrase.split()[0]}:
            single[norm(w)] += n
    return {w for w, n in single.items() if n >= 3}


TITLE_MIN_AUTHORS = 5


def cities_with_authors(cache: dict, books: list[dict], minimum: int = TITLE_MIN_AUTHORS) -> set:
    """Ciudades con al menos `minimum` autores del catálogo (nacidos, residentes o muertos allí): las que pueden tener
    página. La regla «titulo» solo mira estas: fuera, el nombre suele ser una persona (Batman, Sofía, Lorca, Nara)."""
    names = {n for b in books for n in b.get("autores") or []}
    qids = {a["wikidata"] for a in catalogue_authors() if a["nombre"] in names and a.get("wikidata")}
    count: Counter = Counter()
    for q, rels in cache.get("autores", {}).items():
        if q in qids:
            count.update({city_of(p, cache["lugares"]) for ps in rels.values() for p in ps} - {None})
    return {c for c, n in count.items() if n >= minimum}


def is_fiction(book: dict) -> bool:
    cats = book.get("categorias_amazon") or []
    return any(FICTION.search(c) for c in cats) and not any(NOT_FICTION.search(c) for c in cats)


def scan_titles(books: list[dict], names: dict, allowed: set) -> list[dict]:
    """Regla «titulo»: la ciudad en el título de una obra de ficción, en una de estas formas: tras preposición
    («Aristócratas de Londres»), con año («Granada, 1492»), «La Valencia de…» o el título es la ciudad («Londres»).
    El nombre suelto en cualquier título acertaba 22 de 40 (Lorca, Darwin, Batman, ensayos sobre Roma)."""
    every = re.compile("(?<![\\wáéíóúñü])(?:" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
                       + ")(?![\\wáéíóúñü])")
    names = {n: q for n, q in {**names, **{n: q for n, (q, _) in AMBIGUOUS_ES.items()}}.items() if q in allowed}
    alternation = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    city = rf"(?P<city>{alternation})(?![\wáéíóúñü])"
    # «de {C}» va aparte (titulo_de): tras un personaje es su origen, no el escenario («doña Catalina de Oviedo»).
    forms = [("titulo_en", re.compile(rf"(?<![\wáéíóúñü])(?:en|desde|hacia|sobre|a)\s+(?:la\s+|el\s+)?{city}")),
             ("titulo_en", re.compile(rf"^(?:La|El)\s+{city}\s+(?:de|del)\b")),
             ("titulo_en", re.compile(rf"(?<![\wáéíóúñü]){city},?\s+(?:1\d{{3}}|20\d\d)\b")),
             ("titulo_en", re.compile(rf"^{city}\s*(?:$|[:.(,])")),
             ("titulo_de", re.compile(rf"(?<![\wáéíóúñü])(?:de|del)\s+(?:la\s+|el\s+)?{city}"))]
    cues = {n: re.compile(c) for n, (_, c) in AMBIGUOUS_ES.items()}
    hits = []
    for book in books:
        title = book.get("titulo") or ""
        if GUIDE.search(title) or any(GUIDE_CATEGORY.search(c) for c in book.get("categorias_amazon") or []):
            continue
        if not is_fiction(book):
            continue
        seen = set()
        for rule, m in ((rule, m) for rule, rx in forms for m in rx.finditer(title)):
            city = m.group("city")
            before, after = title[max(0, m.start() - 60):m.start()], title[m.end():m.end() + 12]
            if NOISE_BEFORE.search(before) or NOISE_AFTER.search(after):
                continue
            text = synopsis_text(book)
            if city in cues and cues[city].search(title + " " + text):
                continue
            # La sinopsis sitúa la historia en otra ciudad y nunca nombra esta: «Valencia» (Michelle Tea) pasa en San
            # Francisco; «Granada» (novela), en París y Los Ángeles.
            if text and city not in text and every.search(text):
                continue
            # Y la sinopsis tiene que nombrarla: solo con el título acertaba 36 de 40 («Sopicidios: … sorteo de un viaje
            # a Roma», «Eva, no vayas a Berlín en limousine»).
            if city not in re.sub(r"\s+", " ", text):
                continue
            # Y es la primera ciudad que nombra: la sinopsis presenta antes el escenario («Valencia», de Michelle Tea,
            # empieza «San Francisco, años noventa»).
            first = every.search(text)
            if first and first.group(0) != city:
                continue
            if names[city] in seen:
                continue
            seen.add(names[city])
            hits.append({"libro": book["id"], "ciudad": names[city], "nombre": city, "regla": rule, "frase": title})
    return hits


def scan(books: list[dict], names: dict) -> list[dict]:
    names = {**names, **EXTRA_NAMES, **{n: q for n, (q, _) in AMBIGUOUS_ES.items()}}
    cues = {n: re.compile(c) for n, (_, c) in AMBIGUOUS_ES.items()}
    alternation = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    compiled = {rule: re.compile(rx.replace("{C}", f"(?P<city>{alternation})")) for rule, rx in RULES.items()}
    hits = []
    for book in books:
        text = synopsis_text(book)
        if not text:
            continue
        seen = set()
        surnames = {a.split()[-1] for a in book.get("autores") or [] if a.split()}
        for rule, rx in compiled.items():
            for m in rx.finditer(text):
                city = m.group("city")
                if city in cues and cues[city].search(text):
                    continue
                start = text.rfind("\n", 0, m.start()) + 1
                end = text.find("\n", m.end())
                paragraph = text[start:end if end != -1 else len(text)]
                window = text[max(0, m.start() - 150):m.end() + 150]
                if BIO.search(window) or (BIO.search(paragraph) and any(sn in paragraph for sn in surnames)):
                    continue
                before, after = text[max(0, m.start("city") - 60):m.start("city")], text[m.end("city"):m.end("city") + 12]
                if NOISE_BEFORE.search(before) or NOISE_AFTER.search(after):
                    continue
                key = (names[city], rule)
                if key in seen:
                    continue
                seen.add(key)
                hit = {"libro": book["id"], "ciudad": names[city], "nombre": city, "regla": rule,
                       "frase": text[max(0, m.start() - 80):m.end() + 80].replace("\n", " ")}
                if city in cues:
                    hit["ambigua"] = True
                hits.append(hit)
    return hits


def _same_place(name: str, country: str) -> tuple[str, str]:
    return norm(re.sub(r"^Municipio de ", "", name or "")), norm(country or "")


def city_index(cache: dict) -> dict:
    """(nombre, país) -> ciudad más poblada. Con el país dicho no hace falta descartar homónimos ni palabras corrientes."""
    index: dict[tuple, tuple] = {}
    places = cache["lugares"]
    for source in (cache.get("grandes") or {}, places):
        for q, entry in source.items():
            q = ALIAS.get(q, q)
            if q in places:
                q = city_of(q, places) or q
            elif source is places:
                continue
            key, pop = _same_place(entry.get("label"), entry.get("country_label")), entry.get("pop") or 0
            if all(key) and pop >= index.get(key, (None, -1))[1]:
                index[key] = (q, pop)
    return {key: q for key, (q, _) in index.items()}


def documented(books: list[dict], cache: dict, places: dict) -> tuple[list[dict], Counter]:
    """Lugares comprobados libro a libro, con su fuente (reading-places.py): (coincidencias, ciudades sin identificar)."""
    index, hits, unknown = city_index(cache), [], Counter()
    for book in books:
        seen = set()
        for place in (places.get(book["id"]) or {}).get("lugares") or []:
            name = place["ciudad"]
            q = EXTRA_NAMES.get(name) or index.get(_same_place(name, place["pais"]))
            if not q:
                unknown[f"{name} ({place['pais']})"] += 1
            elif q not in seen:
                seen.add(q)
                hits.append({"libro": book["id"], "ciudad": q, "nombre": name, "regla": "documentada",
                             "que": place["que"], "fuente": place["fuente"]})
    return hits, unknown


def approved_hit(hit: dict, approved: set) -> bool:
    """Un nombre ambiguo necesita además que la regla «ambiguas» esté aprobada."""
    return hit["regla"] in approved and (not hit.get("ambigua") or "ambiguas" in approved)


def cmd_libros(args) -> int:
    cache = load_json(OUT_WD, None)
    if not cache:
        print("Falta data/atlas/ciudades-wikidata.json: ejecuta antes la fase wikidata", file=sys.stderr)
        return 1
    books = published_books()
    names = gazetteer(cache, lowercase_words(books))
    hits = scan(books, names) + scan_titles(books, names, cities_with_authors(cache, books))
    by_rule = Counter("ambiguas" if h.get("ambigua") else h["regla"] for h in hits)
    print(f"libros publicados: {len(books)}; con sinopsis editorial: {sum(1 for b in books if synopsis_text(b))}; "
          f"nombres de ciudad: {len(names)}; coincidencias: {len(hits)} {dict(by_rule)}")
    if args.muestra:
        rng = random.Random(args.semilla)
        wanted = args.reglas.split(",") if args.reglas else list(RULES) + ["titulo_en", "titulo_de", "ambiguas"]
        for rule in wanted:
            pool = [h for h in hits if ("ambiguas" if h.get("ambigua") else h["regla"]) == rule]
            # Los libros ya encontrados por otra regla no cuentan: se mide lo que la regla añade.
            sample = rng.sample(pool, min(args.muestra, len(pool)))
            print(f"\n=== {rule} ({len(pool)}) ===")
            for i, h in enumerate(sample, 1):
                book = next(b for b in books if b["id"] == h["libro"])
                print(f"{i:02d} [{h['nombre']}] «{book.get('titulo', '')[:70]}» …{h['frase']}…")
        return 0
    approved = set(APPROVED)
    kept = [h for h in hits if approved_hit(h, approved)]
    proven, unknown = documented(books, cache, (load_json(IN_DOCUMENTED, {}) or {}).get("libros", {}))
    known = {(h["libro"], h["ciudad"]) for h in kept}
    kept += [h for h in proven if (h["libro"], h["ciudad"]) not in known]
    print(f"documentadas libro a libro: {len(proven)}; ciudades sin identificar: {sum(unknown.values())} {unknown.most_common(8)}")
    save_json(OUT_BOOKS, {"fecha": date.today().isoformat(), "reglas_aprobadas": sorted(approved),
                          "precision": PRECISION,
                          "coincidencias": [{k: v for k, v in h.items() if k != "frase"} for h in kept]})
    print(f"guardadas {len(kept)} coincidencias de reglas aprobadas: {sorted(approved)}")
    return 0


# ---------------------------------------------------------------- lugares

TYPE_NAMED = "se nombra en el libro"
TYPE_LIVED = "vivió allí"
TYPE_MUSEUM = "museo o casa"
TYPE_FILM = "rodaje"


def wd_url(q: str) -> str:
    return f"https://www.wikidata.org/wiki/{q}"


def author_index() -> dict:
    return {a["wikidata"]: a for a in catalogue_authors() if re.fullmatch(r"Q\d+", str(a.get("wikidata") or ""))}


RAW_PATH = Path(tempfile.gettempdir()) / "atlas-ciudades-lugares-crudo.json"


def site_rows(query_body: str, author_qids: list[str]) -> list[dict]:
    """Filas de una consulta por lotes de autores; se guardan en un temporal para reanudar si se corta."""
    raw = load_json(RAW_PATH, {})
    key = hashlib.sha1(re.sub(r"\s+", " ", query_body).encode()).hexdigest()[:12]
    done = raw.setdefault(key, {})
    rows = []
    for i, chunk in enumerate(batches(author_qids, 100)):
        if str(i) not in done:
            values = " ".join("wd:" + q for q in chunk)
            done[str(i)] = sparql(query_body.replace("{AUTHORS}", values))
            save_json(RAW_PATH, raw)
            time.sleep(PAUSE)
        rows += done[str(i)]
    return rows


def film_name(film: str | None, work: str | None) -> str | None:
    """«Hamnet» o «Blow-Up (adaptación de Las babas del diablo)». Un código sin nombre (Q123) no se enseña."""
    named = [None if not x or re.fullmatch(r"Q\d+", x) else x for x in (film, work)]
    if not named[0]:
        return None
    return named[0] if not named[1] or named[0] == named[1] else f"{named[0]} (adaptación de {named[1]})"


PLACE_TAIL = """
  ?place wdt:P625 ?c .
  OPTIONAL { ?place wdt:P131 ?in1 . OPTIONAL { ?in1 wdt:P131 ?in2 . } }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%s". }
""" % LANGS


def cmd_lugares(args) -> int:
    cache = load_json(OUT_WD, None)
    authors = author_index()
    qids = sorted(authors)
    found: list[dict] = []
    raw = None

    def add(r, tipo, source, author=None, obra=None):
        found.append({"lugar": qid(r, "place"), "nombre": val(r, "placeLabel"), "coord": coord(val(r, "c")),
                      "en": [x for x in (qid(r, "in1"), qid(r, "in2")) if x], "tipo": tipo, "fuente": source,
                      "autor": author, "obra": obra})

    # Casa o museo que lleva el nombre del autor (P138) y es museo o casa.
    for r in [] if raw else site_rows("""SELECT DISTINCT ?place ?placeLabel ?c ?in1 ?in2 ?a ?kindLabel WHERE {
  VALUES ?a { {AUTHORS} }
  ?place wdt:P138 ?a ; wdt:P31 ?kind .
""" + PLACE_TAIL + "}", qids):
        if re.search(r"museo|casa|house|museum", val(r, "kindLabel") or "", re.I):
            add(r, TYPE_MUSEUM, wd_url(qid(r, "place")), qid(r, "a"))
    print(f"  museos y casas: {len(found)}", file=sys.stderr)
    # Lugar (no ciudad) donde se ambienta una obra del autor (P840 en la obra, P50 = autor).
    n = len(found)
    for r in [] if raw else site_rows("""SELECT DISTINCT ?place ?placeLabel ?c ?in1 ?in2 ?a ?w ?wLabel WHERE {
  VALUES ?a { {AUTHORS} }
  ?w wdt:P50 ?a ; wdt:P840 ?place .
""" + PLACE_TAIL + "}", qids):
        add(r, TYPE_NAMED, wd_url(qid(r, "w")), qid(r, "a"), val(r, "wLabel"))
    print(f"  lugares de la narración: {len(found) - n}", file=sys.stderr)
    # Rodaje de una adaptación (película basada en, P144, una obra del autor; P915 lugar de rodaje).
    n = len(found)
    for r in [] if raw else site_rows("""SELECT DISTINCT ?place ?placeLabel ?c ?in1 ?in2 ?a ?w ?wLabel ?f ?fLabel WHERE {
  VALUES ?a { {AUTHORS} }
  ?w wdt:P50 ?a . ?f wdt:P144 ?w ; wdt:P915 ?place .
""" + PLACE_TAIL + "}", qids):
        add(r, TYPE_FILM, wd_url(qid(r, "f")), qid(r, "a"), film_name(val(r, 'fLabel'), val(r, 'wLabel')))
    print(f"  rodajes: {len(found) - n}", file=sys.stderr)
    # Residencia del autor (P551) que es un edificio o calle, no una ciudad.
    n = len(found)
    for r in [] if raw else site_rows("""SELECT DISTINCT ?place ?placeLabel ?c ?in1 ?in2 ?a WHERE {
  VALUES ?a { {AUTHORS} }
  ?a wdt:P551 ?place .
""" + PLACE_TAIL + "}", qids):
        add(r, TYPE_LIVED, wd_url(qid(r, "a")), qid(r, "a"))
    print(f"  residencias: {len(found) - n}", file=sys.stderr)
    # Obras del autor con lugar de la narración = una ciudad: libro relacionado con la ciudad (fuente: la obra).
    works = works if raw else []
    for r in [] if raw else site_rows("""SELECT DISTINCT ?a ?w ?wLabel ?city WHERE {
  VALUES ?a { {AUTHORS} }
  ?w wdt:P50 ?a ; wdt:P840 ?city .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,mul". }
}""", qids):
        works.append({"autor": qid(r, "a"), "obra": qid(r, "w"), "titulo": val(r, "wLabel"), "ciudad": qid(r, "city")})
    print(f"  obras ambientadas en una ciudad: {len(works)}", file=sys.stderr)
    # Ciudad de cada lugar: subir por P131 hasta una población conocida.
    extra = sorted(({x for f in found for x in f["en"]} | {w["ciudad"] for w in works} | {f["lugar"] for f in found}) - {None})
    place_details(extra, cache["lugares"], cache)
    refresh_classes(cache)
    for f in found:
        f["ciudad"] = next((city_of(x, cache["lugares"]) for x in f["en"]
                            if city_of(x, cache["lugares"]) and settlement(cache["lugares"][city_of(x, cache["lugares"])])), None)
    # Un «lugar» que es en sí una población no es un sitio de la ciudad: fuera.
    found = [f for f in found if not settlement(cache["lugares"].get(f["lugar"]))]
    for w in works:
        w["ciudad"] = city_of(w["ciudad"], cache["lugares"]) if settlement(cache["lugares"].get(w["ciudad"])) else None
    found = [f for f in found if f["ciudad"] and f["nombre"] and not re.fullmatch(r"Q\d+", f["nombre"])]
    save_json(OUT_PLACES, {"fecha": date.today().isoformat(), "lugares": found, "obras": [w for w in works if w["ciudad"]]})
    print(f"lugares con ciudad: {len(found)} {dict(Counter(f['tipo'] for f in found))}; obras: {len(works)}")
    return 0


# ---------------------------------------------------------------- construir

MIN_AUTHORS = 3
MIN_BOOKS = 5
# Ciudades que ya tienen ficha en el Atlas: se conserva su dirección y su texto.
EXISTING_PAGES = {"Q1492": "barcelona", "Q1761": "dublin", "Q23436": "edimburgo", "Q597": "lisboa", "Q34217": "oxford",
                  "Q1085": "praga"}
AUTHOR_REL = {"P19": "nació allí", "P20": "murió allí", "P551": "vivió allí"}


def title_key(text: str) -> str:
    text = re.split(r"[.:(]", text or "", maxsplit=1)[0]
    return re.sub(r"[^a-z0-9]+", " ", norm(text)).strip()


DISTRICT_QUERY = """SELECT ?city ?l ?lLabel ?alias ?c WHERE {
  BIND(wd:%s AS ?city)
  ?d wdt:P131 ?city . ?l wdt:P131 ?d ; wikibase:sitelinks ?n . FILTER(?n >= 25)
  FILTER NOT EXISTS { ?l wdt:P31 wd:Q5 }
  OPTIONAL { ?l wdt:P625 ?c }
  OPTIONAL { ?l skos:altLabel ?alias FILTER(lang(?alias) = "es") }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,mul". }
}"""


NEIGHBOURHOOD_QUERY = """SELECT ?city ?l ?lLabel ?alias ?c WHERE {
  BIND(wd:%s AS ?city)
  ?d wdt:P131 ?city . ?b wdt:P131 ?d . ?l wdt:P131 ?b ; wikibase:sitelinks ?n . FILTER(?n >= 25)
  FILTER NOT EXISTS { ?l wdt:P31 wd:Q5 }
  OPTIONAL { ?l wdt:P625 ?c }
  OPTIONAL { ?l skos:altLabel ?alias FILTER(lang(?alias) = "es") }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,mul". }
}"""


def neighbourhood_landmarks(cities: list[str], cache: dict) -> dict:
    """Tercera pasada: monumentos de los barrios de cada distrito (la Sagrada Familia: barrio > Ensanche > Barcelona)."""
    store = cache.setdefault("hitos_barrios", {})
    for n, c in enumerate([c for c in cities if c not in store], 1):
        store[c] = {}
        try:
            rows = sparql(NEIGHBOURHOOD_QUERY % c, tries=2)
        except urllib.error.HTTPError as error:
            print(f"  monumentos de barrios: {error.code} en {c}", file=sys.stderr)
            rows = []
        for r in rows:
            entry = store[c].setdefault(qid(r, "l"), {"label": val(r, "lLabel"), "alias": [], "coord": coord(val(r, "c"))})
            if val(r, "alias") and val(r, "alias") not in entry["alias"]:
                entry["alias"].append(val(r, "alias"))
        if n % 10 == 0:
            print(f"  monumentos de barrios: {n}", file=sys.stderr)
            save_json(OUT_WD, cache)
        time.sleep(PAUSE)
    save_json(OUT_WD, cache)
    return store


def landmarks(cities: list[str], cache: dict) -> dict:
    """Monumentos y sitios conocidos de cada ciudad (Wikidata, 25 o más artículos en Wikipedia), con alias en castellano."""
    store = cache.setdefault("hitos2", {})
    todo = [c for c in cities if c not in store]
    for n, chunk in enumerate(batches(todo, 3), 1):
        if n % 10 == 0:
            print(f"  monumentos: lote {n} de {len(todo) // 3 + 1}", file=sys.stderr)
        query = """SELECT ?city ?l ?lLabel ?alias ?c WHERE {
  VALUES ?city { %s }
  ?l wdt:P131 ?city ; wikibase:sitelinks ?n . FILTER(?n >= 25)
  FILTER NOT EXISTS { ?l wdt:P31 wd:Q5 }
  OPTIONAL { ?l wdt:P625 ?c }
  OPTIONAL { ?l skos:altLabel ?alias FILTER(lang(?alias) = "es") }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es,mul". }
}""" % " ".join("wd:" + c for c in chunk)
        try:
            rows = sparql(query, tries=2)
        except urllib.error.HTTPError as error:
            print(f"  monumentos: {error.code} en {chunk}; sin monumentos de esas ciudades", file=sys.stderr)
            rows = []
        for c in chunk:
            store.setdefault(c, {})
            # Monumentos que cuelgan de un distrito de la ciudad (la Sagrada Familia cuelga del Ensanche).
            try:
                rows += sparql(DISTRICT_QUERY % c, tries=2)
            except urllib.error.HTTPError as error:
                print(f"  monumentos de distritos: {error.code} en {c}", file=sys.stderr)
            time.sleep(PAUSE)
        for r in rows:
            entry = store[qid(r, "city")].setdefault(qid(r, "l"), {"label": val(r, "lLabel"), "alias": [], "coord": coord(val(r, "c"))})
            if val(r, "alias") and val(r, "alias") not in entry["alias"]:
                entry["alias"].append(val(r, "alias"))
        save_json(OUT_WD, cache)
        time.sleep(PAUSE)
    return store


PHYSICAL = re.compile(
    r"museo|palacio|iglesia|catedral|basílica|templo|puerta|plaza|parque|jard[ií]n|puente|torre|castillo|biblioteca"
    r"|estadio|teatro|monumento|edificio|calle|avenida|mercado|estación|cementerio|monasterio|convento|rascacielos"
    r"|mezquita|sinagoga|fuente|obelisco|faro|ciudad vieja|centro histórico|casco antiguo|yacimiento|santuario|capilla"
    r"|plaza de toros|abadía|fortaleza|muralla|ruinas|cárcel|prisión|hotel|café|librería|ópera|auditorio|galería de arte", re.I)
LANDMARK_NOISE = re.compile(r"\b(?:profesor[a]?|catedrátic[oa]|doctor[a]?|licenciad[oa]|investigador[a]?|exposición|congreso"
                            r"|ponencias|celebrad[oa] en|facultad)\b", re.I)


def human_names(names: list[str], cache: dict) -> set:
    """Nombres que en Wikidata son la etiqueta en castellano de una persona («Santiago Bernabéu», «San Agustín»)."""
    store = cache.setdefault("nombres_persona", {})
    todo = [n for n in names if n not in store]
    if todo:
        values = " ".join(json.dumps(n, ensure_ascii=False) + "@es" for n in todo)
        rows = sparql("SELECT DISTINCT ?name WHERE { VALUES ?name { %s } ?h rdfs:label ?name ; wdt:P31 wd:Q5 . }" % values)
        found = {val(r, "name") for r in rows}
        for n in todo:
            store[n] = n in found
        time.sleep(0.5)
    return {n for n in names if store.get(n)}


def landmark_kinds(qids: list[str], cache: dict) -> dict:
    """qid -> True si alguno de sus tipos (P31) es un sitio físico visitable (por la etiqueta del tipo en castellano)."""
    store = cache.setdefault("tipos_hitos", {})
    todo = [q for q in qids if q not in store]
    types: dict[str, list[str]] = {}
    for chunk in batches(todo, 50):
        for q, e in api_entities(chunk, "claims").items():
            types[q] = _claim_ids(e, "P31")
        time.sleep(0.5)
    names = cache.setdefault("etiquetas_tipos", {})
    missing = sorted({t for ts in types.values() for t in ts if t not in names})
    for chunk in batches(missing, 50):
        for q, e in api_entities(chunk, "labels").items():
            names[q] = _label(e) or ""
        time.sleep(0.5)
    for q, ts in types.items():
        store[q] = any(PHYSICAL.search(names.get(t, "")) for t in ts) and not any(
            re.search(r"universidad|periódico|organización|distrito|barrio|tratado|banco|empresa", names.get(t, ""), re.I) for t in ts)
    save_json(OUT_WD, cache)
    return store


def landmark_names(entry: dict) -> list[str]:
    names = [entry["label"]] + entry["alias"]
    # Solo nombres propios de dos palabras o más y 8 letras o más: «Sagrada Familia», no «Prado» ni «Retiro».
    return [n for n in names if n and not re.fullmatch(r"Q\d+", n) and len(n) >= 8 and " " in n and n[0].isupper()]


# Mínimo para tener página (David, 27/12): 5 autores y 5 libros, o 5 autores y 4 lugares. Las que no llegan guardan sus
# datos en ciudades.json («publicada»: false) y no tienen página ni salen en el índice hasta que lleguen.
PAGE_AUTHORS, PAGE_BOOKS, PAGE_PLACES = 5, 5, 4
SOLD = DATA / "reading-autores-vendidos.json"
WORKS = DATA / "reading-works.json"
US_STATE = "Q35657"


def useful(city_authors: list, city_books: list, city_places: list) -> bool:
    return len(city_authors) >= PAGE_AUTHORS and (len(city_books) >= PAGE_BOOKS or len(city_places) >= PAGE_PLACES)


def author_popularity(authors: list[dict], author_books: dict):
    """Clave de orden: primero los que más busca la gente. Señales que hay en el repositorio: la lista de autores muy
    vendidos en España (data/reading-autores-vendidos.json), cuántos títulos le cuenta Amazon (amazon_total_libros) y
    cuántos libros suyos están a la venta en el catálogo. (Search Console no se guarda en el repositorio.)"""
    sold = set(load_json(SOLD, {}).get("autores", []))
    by_name = {a["nombre"]: a for a in authors}

    def key(name: str):
        a = by_name.get(name, {})
        return (name not in sold, -(a.get("amazon_total_libros") or 0), -len(author_books.get(name, [])), norm(name))
    return key


def _sentence_case_score(title: str) -> int:
    """Palabras en mayúscula después de la primera: «La Sombra del Viento» (2) pierde ante «La sombra del viento» (0)."""
    return sum(1 for w in title.split()[1:] if w[:1].isupper() and len(w) > 3)


EDITION_GROUP = re.compile(r"\s*\((?:edici[oó]n|ed\.)[^)]*\)", re.I)
EDITION_SUBTITLE = re.compile(r"\s*:\s*(?:\d+|(?:Pr[oó]logo|Edici[oó]n|Introducci[oó]n|Incluye|Ilustrad[oa]|Un libro especial|Premio)\b.*)$", re.I)


EDITION_PACK = re.compile(r"^(?:Estuche|Pack|Caja)\s+(?=[A-ZÁÉÍÓÚ¡¿«])")


def clean_title(title: str, display_title) -> str:
    """display_title y, además, fuera la edición y el número de tomo: «La Sombra del Viento (edición con cantos
    tintados): 1 (Autores Españoles…)» -> «La Sombra del Viento»; «Nada: Prólogo de Elvira Lindo» -> «Nada»."""
    out = display_title(EDITION_PACK.sub("", EDITION_GROUP.sub("", title)))
    for _ in range(3):
        cut = display_title(EDITION_SUBTITLE.sub("", out)).strip(" :.-")
        if cut == out or sum(ch.isalpha() for ch in cut) < 2:
            break
        out = cut
    return out


def _title_norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", norm(text)).strip()


class Editions:
    """Una sola edición de cada obra (data/reading-works.json o, si no está, mismo título y mismo primer autor) y su
    título limpio (display_title de scripts/reading_titles.py, en minúsculas de frase si alguna edición lo trae así)."""

    def __init__(self, books: list[dict], known_titles: list[str] = ()):
        sys.path.insert(0, str(ROOT / "scripts"))
        from reading_titles import display_title
        works = load_json(WORKS, {})
        self.by_id = {b["id"]: b for b in books}
        self._display = {b["id"]: clean_title(b["titulo"], display_title) for b in books}
        # Títulos con la grafía de Wikidata o de la obra («La sombra del viento»): mandan si solo cambia la mayúscula.
        self._known = {}
        for t in known_titles:
            if t and not re.fullmatch(r"Q\d+", t):
                self._known.setdefault(_title_norm(t), t)
        self.work = {}
        for b in books:
            first = norm((b.get("autores") or [""])[0])
            self.work[b["id"]] = works.get("ediciones", {}).get(b["id"]) or f"t:{title_key(self._display[b['id']])}|{first}"
        groups: dict[str, list[str]] = defaultdict(list)
        for bid, w in self.work.items():
            groups[w].append(bid)
        self._rep, self._title = {}, {}
        for w, ids in groups.items():
            best = min(ids, key=lambda i: (not self.by_id[i].get("portada_local"), not self.by_id[i].get("amazon_busqueda_isbn"),
                                           _sentence_case_score(self._display[i]), len(self._display[i]), i))
            names = [self._display[i] for i in ids if norm(self._display[i]) == norm(self._display[best])]
            title = min(names, key=lambda t: (_sentence_case_score(t), t))
            known = self._known.get(_title_norm(title))
            self._title[w] = known if known and _sentence_case_score(known) < _sentence_case_score(title) else title
            for i in ids:
                self._rep[i] = best

    def rep(self, book_id: str) -> str:
        return self._rep.get(book_id, book_id)

    def title(self, book_id: str) -> str:
        return self._title.get(self.work.get(book_id), self._display.get(book_id, ""))


def qualifier(c: str, candidates: list[str], cache: dict, info) -> str:
    """Lo que distingue dos ciudades con el mismo nombre: el país si son de países distintos; si no, el estado o la región."""
    p = info(c)
    twins = [x for x in candidates if info(x).get("label") == p.get("label")]
    if len({info(x).get("country") for x in twins}) == len(twins):
        return p.get("country_label") or c
    places, q = cache["lugares"], c
    for _ in range(5):
        up = ((places.get(q) or {}).get("parent") or [None])[0]
        if not up:
            break
        if up not in places:
            place_details([up], places, cache)
            mark_settlements(places, cache)
        e = places.get(up) or {}
        if US_STATE in (e.get("inst") or []) or (e.get("region") and up != e.get("country")):
            return e.get("label") or p.get("country_label") or c
        q = up
    return p.get("country_label") or c


# Palabras que se pueden quitar delante del nombre propio de un sitio (tipo de edificio y artículos), y nada más:
# «Museo Nacional de Arte de Cataluña» no se queda en «Arte de Cataluña».
BUILDING_WORDS = {"templo", "expiatorio", "basilica", "iglesia", "parroquia", "catedral", "santuario", "real", "y",
                  "de", "del", "la", "el", "los", "las"}


def common_name(label: str, aliases: list[str], seen: Counter | None = None) -> str:
    """Nombre de uso común de un sitio. El final de nombre propio (dos palabras o más, empieza en mayúscula) que comparten
    el nombre de Wikidata y al menos dos de sus alias: «Templo Expiatorio de la Sagrada Familia», «Templo de la Sagrada
    Familia», «Basílica de la Sagrada Familia» -> «Sagrada Familia». Si no lo hay, el que más usan las sinopsis."""
    words = label.split()
    for i in range(1, len(words) - 1):
        tail = " ".join(words[i:])
        prefix_is_generic = all(norm(w) in BUILDING_WORDS for w in words[:i])
        if words[i][:1].isupper() and prefix_is_generic and sum(1 for a in aliases if norm(a).endswith(norm(tail))) >= 2:
            return tail
    if seen:
        return min(seen, key=lambda n: (-seen[n], len(n)))
    return label


def group_places(raw: list[dict], edition: "Editions", by_id: dict, author_by_slug: dict, city_hitos: dict, pop_key) -> list[dict]:
    """Un lugar es UNA entrada con sus libros y autores dentro (antes: una línea por libro, «La Rambla» cuatro veces).
    Nombre de uso común: el que usan las sinopsis o el alias más corto contenido en el de Wikidata («Sagrada Familia»)."""
    groups: dict[str, dict] = {}
    for x in raw:
        g = groups.setdefault(x["qid"], {"qid": x["qid"], "label": x["nombre"], "coord": x.get("coord"), "vistos": Counter(),
                                         "tipos": [], "libros": [], "autores": [], "obras": [], "relaciones": []})
        if x.get("visto"):
            g["vistos"][x["visto"]] += 1
        if x["tipo"] not in g["tipos"]:
            g["tipos"].append(x["tipo"])
        book = edition.rep(x["libro"]) if x.get("libro") and x["libro"] in by_id else None
        if book and book not in g["libros"]:
            g["libros"].append(book)
        if x.get("autor") and x["autor"] in author_by_slug and x["autor"] not in g["autores"]:
            g["autores"].append(x["autor"])
        if book:
            for name in by_id[book].get("autores") or []:
                slug = next((s for s, a in author_by_slug.items() if a["nombre"] == name), None)
                if slug and slug not in g["autores"]:
                    g["autores"].append(slug)
        if x.get("obra") and not book and x["obra"] not in g["obras"]:
            g["obras"].append(x["obra"])
        rel = {"tipo": x["tipo"], "autor": x.get("autor"), "libro": book, "obra": x.get("obra"), "fuente": x["fuente"]}
        if rel not in g["relaciones"]:
            g["relaciones"].append(rel)
    out = []
    for g in groups.values():
        label = g["label"]
        name = common_name(label, city_hitos.get(g["qid"], {}).get("alias") or [], g["vistos"])
        books = [{"id": b, "titulo": edition.title(b), "slug": by_id[b]["slug"], "portada": by_id[b].get("portada_local"),
                  "portada_ancho": by_id[b].get("portada_ancho"), "portada_alto": by_id[b].get("portada_alto")} for b in g["libros"]]
        authors = [{"slug": s, "nombre": author_by_slug[s]["nombre"]} for s in g["autores"]]
        authors.sort(key=lambda a: pop_key(a["nombre"]))
        out.append({"qid": g["qid"], "nombre": name, "nombre_wikidata": label, "coord": g["coord"], "tipos": sorted(g["tipos"]),
                    "libros": books, "autores": authors, "obras": g["obras"], "relaciones": g["relaciones"],
                    "fuentes": list(dict.fromkeys(r["fuente"] for r in g["relaciones"] if r["fuente"]))})
    out.sort(key=lambda p: (-len(p["libros"]), -len(p["autores"]), norm(p["nombre"])))
    return out


def cmd_construir(args) -> int:
    cache = load_json(OUT_WD, None)
    places_data = load_json(OUT_PLACES, None)
    books_data = load_json(OUT_BOOKS, None)
    if not (cache and places_data and books_data):
        print("Faltan fases: wikidata, lugares y libros", file=sys.stderr)
        return 1
    P = cache["lugares"]
    books = published_books()
    by_id = {b["id"]: b for b in books}
    author_books: dict[str, list[dict]] = defaultdict(list)
    for b in books:
        for name in b.get("autores") or []:
            author_books[name].append(b)
    authors = [a for a in catalogue_authors() if a["nombre"] in author_books]
    by_qid = {a["wikidata"]: a for a in authors if re.fullmatch(r"Q\d+", str(a.get("wikidata") or ""))}
    author_by_slug = {a["slug"]: a for a in authors}

    def info(q):
        return P.get(q) or cache.get("grandes", {}).get(q) or {}

    def is_city(q):
        p = P.get(q)
        return bool(q) and (settlement(p) or q in cache.get("grandes", {}))

    city_authors: dict[str, dict] = defaultdict(dict)
    for q, rels in cache["autores"].items():
        a = by_qid.get(q)
        if not a:
            continue
        for prop, ps in rels.items():
            for p in ps:
                c = city_of(p, P)
                if not is_city(c):
                    continue
                entry = city_authors[c].setdefault(a["slug"], {"slug": a["slug"], "nombre": a["nombre"], "relaciones": [],
                                                               "fuente": wd_url(q)})
                if AUTHOR_REL[prop] not in entry["relaciones"]:
                    entry["relaciones"].append(AUTHOR_REL[prop])

    city_books: dict[str, dict] = defaultdict(dict)
    def up(q):
        """Ciudad de un lugar ya resuelto en otra fase, con las reglas de hoy (barrios a su ciudad, misma ciudad dos veces)."""
        return city_of(q, P) or q

    for h in books_data["coincidencias"]:
        b = by_id.get(h["libro"])
        h["ciudad"] = up(h["ciudad"])
        if b and is_city(h["ciudad"]):
            city_books[h["ciudad"]].setdefault(b["id"], {"id": b["id"], "relacion": "ambientado (sinopsis editorial)",
                                                          "fuente": b.get("sinopsis_fuente_url") or b.get("fuente_bibliografica_url")})
    # Obras de Wikidata con ciudad de la narración: solo si el catálogo tiene ese título del mismo autor.
    titles = {(title_key(b["titulo"]), name): b for b in books for name in b.get("autores") or []}
    for w in places_data["obras"]:
        w["ciudad"] = up(w["ciudad"])
        a = by_qid.get(w["autor"])
        b = a and titles.get((title_key(w["titulo"]), a["nombre"]))
        if b and is_city(w["ciudad"]) and len(title_key(w["titulo"])) >= 4:
            city_books[w["ciudad"]].setdefault(b["id"], {"id": b["id"], "relacion": "ambientado (Wikidata)", "fuente": wd_url(w["obra"])})

    city_places: dict[str, dict] = defaultdict(dict)
    for f in places_data["lugares"]:
        f["ciudad"] = up(f["ciudad"])
        a = by_qid.get(f["autor"])
        if not a or not is_city(f["ciudad"]):
            continue
        key = (f["lugar"], f["tipo"], a["slug"], f.get("obra") or "")
        if key in city_places[f["ciudad"]]:
            continue
        b = None
        if f["tipo"] == TYPE_NAMED and f.get("obra"):
            b = titles.get((title_key(f["obra"]), a["nombre"]))
        city_places[f["ciudad"]][key] = {"qid": f["lugar"], "nombre": f["nombre"], "coord": f["coord"], "tipo": f["tipo"],
                                         "autor": a["slug"], "obra": f.get("obra"), "libro": b["id"] if b else None,
                                         "fuente": f["fuente"]}

    def counts(c):
        return len(city_authors.get(c, {})), len(city_books.get(c, {}))

    candidates = sorted({c for c in set(city_authors) | set(city_books)
                         if counts(c)[0] >= MIN_AUTHORS or counts(c)[1] >= MIN_BOOKS})
    # Monumentos citados en las sinopsis de los libros (se busca el nombre en sinopsis que nombran la ciudad).
    hitos = {c: dict(v) for c, v in landmarks(candidates, cache).items()}
    for c, extra in neighbourhood_landmarks(candidates, cache).items():
        hitos.setdefault(c, {}).update(extra)
    for c in candidates:
        city_name = info(c).get("label") or ""
        names = {n: (lq, e) for lq, e in hitos.get(c, {}).items() for n in landmark_names(e)}
        if not names or not city_name:
            continue
        rx = re.compile(r"\b(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")\b")
        for b in books:
            text = synopsis_text(b)
            if city_name not in text and b["id"] not in city_books.get(c, {}):
                continue
            for m in rx.finditer(text):
                lq, e = names[m.group(1)]
                key = (lq, TYPE_NAMED, "", b["id"])
                # Dentro de otro nombre propio («Coliseo del Buen Retiro»): no es ese monumento.
                if re.search(r"[A-ZÁÉÍÓÚ][\wáéíóúñ]+ (?:del|de la|de los|de las|de)\s$", text[max(0, m.start() - 30):m.start()]):
                    continue
                if m.group(1) != e["label"] and (re.match(r"(?:San|Santa|Santo|Saint|St\.?) \S+$", m.group(1))
                                                or m.group(1) in human_names(sorted({m.group(1)}), cache)):
                    continue
                # Parte de un nombre más largo («The Wall Street Journal»).
                if re.match(r"\s[A-ZÁÉÍÓÚ]", text[m.end():m.end() + 2]):
                    continue
                if key not in city_places[c]:
                    city_places[c][key] = {"qid": lq, "nombre": e["label"], "coord": e["coord"], "tipo": TYPE_NAMED,
                                           "autor": None, "obra": None, "libro": b["id"], "fuente": b.get("sinopsis_fuente_url"),
                                           "visto": m.group(1), "alias": e.get("alias") or [],
                                           "frase": text[max(0, m.start() - 70):m.end() + 70].replace("\n", " ")}

    # Solo sitios físicos (por el tipo en Wikidata) y fuera las frases de biografía del autor.
    hit_qids = sorted({x["qid"] for c in candidates for x in city_places[c].values() if x.get("frase")})
    kinds = landmark_kinds(hit_qids, cache)
    for c in candidates:
        for key in [k for k, x in city_places[c].items() if x.get("frase")]:
            x = city_places[c][key]
            if not kinds.get(x["qid"]) or BIO.search(x["frase"]) or LANDMARK_NOISE.search(x["frase"]):
                del city_places[c][key]

    if args.muestra_hitos:
        for c in candidates:
            for x in city_places[c].values():
                if x.get("frase"):
                    print(f"[{info(c).get('label')}] {x['nombre']}: …{x['frase']}…")
    slugs_used: dict[str, str] = {}
    cities = []
    pop_key = author_popularity(authors, author_books)
    edition = Editions(books, [w.get("titulo") for w in places_data["obras"]]
                       + [o.get("titulo") for o in load_json(WORKS, {}).get("obras", {}).values()])
    homonyms = Counter(info(c).get("label") for c in candidates)
    for c in sorted(candidates, key=lambda c: (-sum(counts(c)), norm(info(c).get("label") or ""))):
        p = info(c)
        full = p["label"]
        if homonyms[p["label"]] > 1:
            full = f"{p['label']} ({qualifier(c, candidates, cache, info)})"
        slug = EXISTING_PAGES.get(c) or slugify(full)
        if slug in slugs_used.values() or slug in ("madrid-barrio-de-las-letras",):
            slug = slugify(f"{full} {p.get('country_label') or c}")
        slugs_used[c] = slug
        city_auth = sorted(city_authors.get(c, {}).values(), key=lambda a: pop_key(a["nombre"]))
        # Una sola edición de cada obra (la que mejor se ve: portada, Amazon, título limpio).
        city_bk = {}
        for x in city_books.get(c, {}).values():
            rep = edition.rep(x["id"])
            city_bk.setdefault(rep, dict(x, id=rep))
        city_bk = sorted(city_bk.values(), key=lambda x: (min(pop_key(n) for n in by_id[x["id"]].get("autores") or [""]),
                                                         not by_id[x["id"]].get("portada_local"), edition.title(x["id"])))
        for x in city_bk:
            b = by_id[x["id"]]
            x.update({"titulo": edition.title(b["id"]), "slug": b["slug"], "autores": b.get("autores") or [], "portada": b.get("portada_local"),
                      "portada_ancho": b.get("portada_ancho"), "portada_alto": b.get("portada_alto"),
                      "amazon": b.get("amazon_busqueda_isbn"), "anio": b.get("anio_publicacion")})
        city_pl = group_places([x for x in city_places.get(c, {}).values() if x["fuente"]], edition, by_id, author_by_slug,
                               hitos.get(c, {}), pop_key)
        for x in city_auth:
            a = author_by_slug[x["slug"]]
            x.update({"foto": (a.get("foto") or {}).get("url"), "libros": len(author_books[a["nombre"]]),
                      "nacimiento": (a.get("nacimiento") or "")[:4] or None, "descripcion": a.get("wikidata_descripcion")})
        existing = c in EXISTING_PAGES
        cities.append({"qid": c, "slug": slug, "nombre": p["label"], "nombre_completo": full, "pais": p.get("country_label"),
                       "pais_qid": p.get("country"), "coord": p.get("coord"), "wikipedia": p.get("eswiki"),
                       "pagina_existente": existing, "publicada": existing or useful(city_auth, city_bk, city_pl),
                       "autores": city_auth, "libros": city_bk, "lugares": city_pl})
    cities.sort(key=lambda x: not x["publicada"])
    out = {"schema_version": 2, "fecha": date.today().isoformat(),
           "criterio": (f"datos: {MIN_AUTHORS} autores o {MIN_BOOKS} libros; página: {PAGE_AUTHORS} autores y "
                        f"{PAGE_BOOKS} libros, o {PAGE_AUTHORS} autores y {PAGE_PLACES} lugares"),
           "fuentes": {"wikidata": "https://www.wikidata.org/ (CC0)", "sinopsis": "sinopsis editoriales del catálogo"},
           "precision_reglas_libros": PRECISION, "ciudades": cities}
    save_json(OUT, out)
    pub = [c for c in cities if c["publicada"]]
    n_auth = len({a["slug"] for c in pub for a in c["autores"]})
    n_books = len({b["id"] for c in pub for b in c["libros"]})
    print(f"ciudades con datos: {len(cities)}; con página: {len(pub)}; sin página (no llegan al mínimo): {len(cities) - len(pub)}; "
          f"autores distintos: {n_auth}; libros distintos: {n_books}; lugares: {sum(len(c['lugares']) for c in pub)}")

    return 0


# ---------------------------------------------------------------- main

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("wikidata")
    sub.add_parser("lugares")
    sub.add_parser("clases", help="marca municipio/asentamiento/región y trae las entidades superiores (barrios)")
    build = sub.add_parser("construir")
    build.add_argument("--muestra-hitos", action="store_true", help="imprime los monumentos hallados en sinopsis")
    books = sub.add_parser("libros")
    books.add_argument("--muestra", type=int, default=0, help="casos al azar por regla para medir la precisión")
    books.add_argument("--semilla", type=int, default=7)
    books.add_argument("--reglas", default="", help="reglas que muestrear, separadas por comas (por defecto, todas)")
    args = parser.parse_args()
    return {"wikidata": cmd_wikidata, "libros": cmd_libros, "lugares": cmd_lugares, "construir": cmd_construir,
            "clases": lambda a: refresh_classes(load_json(OUT_WD, None)) or 0}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
