#!/usr/bin/env python3
'''Atlas literario: catálogo filtrable de destinos, lugares y rutas.

Un solo grafo (destinos, lugares, obras, autores, relaciones, rutas y fuentes) en
`data/atlas/catalogue.json`, validado con `scripts/atlas_contract_check.py`, más una
capa editorial en `data/atlas/editorial.json` con el texto propio de las fichas.
Genera `/atlas-literario/` (catálogo con filtros, como Libros recomendados) y una
página por destino, lugar o ruta con contenido editorial. Los lugares sin ficha
propia aparecen en el catálogo y en la página de su destino o ruta.

Uso:
  python scripts/build-atlas-pages.py --data data/atlas/catalogue.json --root .
  python scripts/build-atlas-pages.py --data data/atlas/catalogue.json --root . --check
'''
from __future__ import annotations

import argparse
import functools
import importlib.util
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from panel_catalogo import ID_CASILLA  # noqa: E402
from registro_contenido import serializar as serializar_registro  # noqa: E402
from site_shell import inject_shell_auto  # noqa: E402


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_topics = _load("build_topic_collections", "build-topic-collections.py")
_contract = _load("atlas_contract_check", "atlas_contract_check.py")
esc = _topics.esc
SITE = _topics.SITE

ATLAS_URL = f"{SITE}/atlas-literario/"
CSS_OLD = '<link rel="stylesheet" href="/assets/v1-cuaderno-topics.css?v=1"><link rel="stylesheet" href="/assets/cuaderno-index.css?v=1">'
CSS_PAGE = '<link rel="stylesheet" href="/assets/v1-atlas.css?v=9">'
# 25/12/2026 (David): el Atlas no depende del catálogo. Cargaba reading-catalogue.css y cada cambio de versión de esa hoja
# obligaba a regenerar esta página; ahora tiene su propia copia de las reglas que usa.
CSS_HUB = '<link rel="stylesheet" href="/assets/atlas-base.css?v=4"><link rel="stylesheet" href="/assets/v1-atlas.css?v=9">'
# Página de ciudad (27/12): misma base que el índice (atlas-base.css) y las reglas de ficha copiadas en v1-atlas.css.
CSS_CITY = CSS_HUB
HUB_SCRIPT = '<script defer src="/assets/atlas-catalogue.js?v=4"></script>'
LABELS = ("hecho", "tradicion", "atribucion", "ficcion")

COUNTRIES = {
    "AR": "Argentina", "CZ": "República Checa", "EG": "Egipto", "ES": "España", "FR": "Francia",
    "GB": "Reino Unido", "IE": "Irlanda", "PT": "Portugal", "IT": "Italia", "DE": "Alemania",
    "US": "Estados Unidos", "MX": "México", "CO": "Colombia", "CL": "Chile", "PE": "Perú",
    "AT": "Austria", "NL": "Países Bajos", "BE": "Bélgica", "CH": "Suiza", "SE": "Suecia",
    "NO": "Noruega", "DK": "Dinamarca", "PL": "Polonia", "RU": "Rusia", "JP": "Japón",
}
PLACE_TYPES = {
    "bookshop": "Librería", "library": "Biblioteca", "museum": "Museo",
    "writer_house_museum": "Casa de escritor", "booktown": "Pueblo del libro",
    "monument": "Monumento", "literary_plaque": "Placa literaria", "street": "Calle",
    "square": "Plaza", "cafe": "Café o bar", "film_location": "Rodaje",
    "landscape": "Paisaje", "festival": "Fiesta del libro", "other": "Otro lugar",
    "historic_site": "Lugar histórico",
}
RELATION_LABELS = {
    "narrative_explicit": "Aparece en la obra",
    "author_public_history": "Vida del autor",
    "inspiration_documented": "Inspiró la obra",
    "filming_location": "Rodaje de una adaptación",
    "literary_homage": "Homenaje literario",
}
VISIT = {"visit_inside": "Se puede entrar", "reservation": "Con reserva", "outside": "Solo exterior"}
KIND_LABEL = {"destination": "Destino", "place": "Lugar", "route": "Ruta"}


class ValidationError(Exception):
    pass




def norm(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn")


def slug_id(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", norm(text)).strip("-")


def merge_directory(catalogue: dict, directory: dict, config: dict) -> dict:
    """Añade al catálogo las entradas automáticas de Wikidata como lugares aprobados sin ficha propia."""
    places = directory.get("places") or []
    if not places:
        return catalogue
    cap = int(config.get("max_directory_cards", 400))
    merged = json.loads(json.dumps(catalogue))
    updated = directory["updated"]
    dests = {(norm(d["name"]), d["country_iso2"]): d for d in merged["destinations"]}
    taken_ids = {d["id"] for d in merged["destinations"]} | {p["id"] for p in merged["places"]}
    have_names = {(norm(p["name"]), p["destination_id"]) for p in merged["places"]}
    have_urls = {p.get("official_url") for p in merged["places"] if p.get("official_url")}
    for entry in places[:cap]:
        # Sin web (el feed la quita si ya no responde) la tarjeta no llevaría a ninguna parte: espera a que reviva.
        if not entry.get("official_url") or entry["official_url"] in have_urls:
            continue
        key = (norm(entry["city"]), entry["country_iso2"])
        dest = dests.get(key)
        if dest is None:
            dest_id = slug_id(entry["city"])
            if dest_id in taken_ids or len(dest_id) < 3 or not dest_id[0].isalpha():
                dest_id = (slug_id(entry["city"]) or "destino") + "-" + entry["country_iso2"].lower()
            if len(dest_id) < 3 or not dest_id[0].isalpha():
                continue
            taken_ids.add(dest_id)
            dest = {"id": dest_id, "status": "approved", "verified_at": updated, "slug": dest_id, "name": entry["city"],
                    "country_iso2": entry["country_iso2"],
                    "summary_original": f"Lugares literarios en {entry['city']}."}
            merged["destinations"].append(dest)
            dests[key] = dest
        if (norm(entry["name"]), dest["id"]) in have_names:
            continue
        pid = "wd-" + entry["qid"].lower()
        sid = "wikidata-" + entry["qid"].lower()
        merged["sources"].append({
            "id": sid, "url": f"https://www.wikidata.org/wiki/{entry['qid']}", "title": f"Wikidata: {entry['name']}",
            "publisher": "Wikidata", "retrieved_at": updated, "source_kind": "wikidata_statement",
            "evidence_summary": "Declaraciones de Wikidata sobre tipo de lugar, web oficial y ubicación.",
            "license_review": "not_required_for_link", "dataset_license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "license_name": "CC0 1.0", "attribution_text": "Datos de Wikidata (CC0 1.0)", "provider_record_id": entry["qid"],
        })
        summary = entry.get("description") or f"{PLACE_TYPES[entry['place_type']]} en {entry['city']}."
        merged["places"].append({
            "id": pid, "status": "approved", "verified_at": updated, "slug": pid, "name": entry["name"],
            "destination_id": dest["id"], "place_type": entry["place_type"], "geo_precision": "building",
            "latitude": entry["latitude"], "longitude": entry["longitude"], "wikidata_qid": entry["qid"],
            "official_url": entry["official_url"], "summary_original": summary[:200], "source_ids": [sid],
        })
        have_names.add((norm(entry["name"]), dest["id"]))
    return merged


class Atlas:
    """Vista de lectura del catálogo y de la capa editorial."""

    def __init__(self, catalogue: dict, editorial: dict) -> None:
        self.cat = catalogue
        self.ed = editorial
        self.dest = {d["id"]: d for d in catalogue["destinations"] if d["status"] == "approved"}
        self.places = {p["id"]: p for p in catalogue["places"] if p["status"] == "approved"}
        self.works = {w["id"]: w for w in catalogue["works"] if w["status"] == "approved"}
        self.authors = {a["id"]: a for a in catalogue["authors"] if a["status"] == "approved"}
        self.routes = {r["id"]: r for r in catalogue["routes"] if r["status"] == "approved"}
        self.sources = {s["id"]: s for s in catalogue["sources"]}
        self.pages = editorial["pages"]
        self.cities: list[dict] = []
        self.city_by_slug: dict[str, dict] = {}
        self.visits: dict = {}  # data/atlas/visitas.json
        self.published: dict[str, dict] = {}  # libros en la web, para «books» de las fichas
        # Solo las relaciones aprobadas se muestran; las demás son mesa editorial.
        self.rels = [r for r in catalogue["relationships"] if r["status"] == "approved"]
        self.rels_by_place: dict[str, list[dict]] = {}
        for r in self.rels:
            self.rels_by_place.setdefault(r["place_id"], []).append(r)

    def kind(self, slug: str) -> str | None:
        if slug in self.routes:
            return "route"
        if slug in self.places:
            return "place"
        if slug in self.dest:
            return "destination"
        return None

    def country_name(self, iso: str) -> str:
        return COUNTRIES.get(iso, iso)

    def subject_name(self, rel: dict) -> str:
        table = self.works if rel["subject_type"] == "work" else self.authors
        entry = table[rel["subject_id"]]
        return entry.get("title") or entry["name"]

    def place_page_url(self, place: dict) -> str | None:
        return f"/atlas-literario/{place['slug']}/" if place["slug"] in self.pages else None

    def parent_page(self, place: dict) -> str | None:
        """Página interna donde se explica un lugar sin ficha propia."""
        for route in self.routes.values():
            if place["id"] in route["place_ids"] and route["slug"] in self.pages:
                return f"/atlas-literario/{route['slug']}/"
        if place["destination_id"] in self.pages:
            return f"/atlas-literario/{place['destination_id']}/"
        return None


def validate(catalogue: dict, editorial: dict) -> None:
    problems = _contract.problems(catalogue)
    if problems:
        raise ValidationError("contrato del Atlas: " + "; ".join(problems[:5]))
    atlas = Atlas(catalogue, editorial)
    if not set(editorial.get("labels", {})) == set(LABELS):
        raise ValidationError("labels debe definir " + ", ".join(LABELS))
    for slug, page in atlas.pages.items():
        if atlas.kind(slug) is None:
            raise ValidationError(f"{slug}: la ficha editorial no corresponde a ninguna entidad del catálogo")
        for key in ("title", "description", "lead", "sections", "facts", "sources"):
            if not page.get(key):
                raise ValidationError(f"{slug}: falta {key}")
        if len(page["description"]) < 60:
            raise ValidationError(f"{slug}: description demasiado corta")
        for fact in page["facts"]:
            if fact.get("label") not in LABELS or not str(fact.get("text", "")).strip():
                raise ValidationError(f"{slug}: hecho sin etiqueta válida")
        for sid in page["sources"]:
            if sid not in atlas.sources:
                raise ValidationError(f"{slug}: fuente desconocida {sid!r}")
        for rel in page.get("related", []):
            if rel not in atlas.pages or rel == slug:
                raise ValidationError(f"{slug}: related desconocido {rel!r}")
    for place in atlas.places.values():
        if not (place.get("official_url") or atlas.place_page_url(place) or atlas.parent_page(place)):
            raise ValidationError(f"{place['id']}: sin ficha, web oficial ni página de destino o ruta")


# ---------------------------------------------------------------- piezas HTML


def breadcrumb_html(items: list[tuple[str, str | None]]) -> str:
    return _topics.render_breadcrumb(items).replace("cuaderno-topics-breadcrumb", "atlas-breadcrumb")


def hero(eyebrow: str, title: str, lead: str) -> str:
    """Mismo encabezado que el resto de catálogos (libros, autores, editoriales): .catalogue-hero."""
    return (
        '<header class="catalogue-hero">'
        f'<p class="eyebrow">{esc(eyebrow)}</p><h1>{esc(title)}</h1><p>{esc(lead)}</p></header>'
    )


def jsonld(canonical: str, name: str, description: str, modified: str, crumbs: list, extra: list) -> dict:
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebPage", "@id": canonical + "#page", "url": canonical, "name": name,
                "description": description, "dateModified": modified, "inLanguage": "es",
                "isPartOf": {"@id": f"{SITE}/#website"}, "author": {"@id": f"{SITE}/#author"},
                "breadcrumb": {"@id": canonical + "#breadcrumb"},
            },
            *extra,
            {**_topics.breadcrumb_jsonld(crumbs), "@id": canonical + "#breadcrumb"},
        ],
    }


CSP_COLECCIONES = re.compile(r'<meta http-equiv="Content-Security-Policy" content="[^"]*">')
MEDICION = '<script defer src="/script.js?v=202610-launch-38"></script>'


# La letra es `font-display: optional`: si no llega con la página, la primera visita se queda en Arial (28/12). El catálogo
# ya la precarga; el atlas usa las mismas dos, títulos del menú y texto.
FONT_CSS = '<link rel="stylesheet" href="/assets/v1-fonts.css'
FONT_PRELOAD = "".join(f'<link rel="preload" href="/assets/fonts/{f}.woff2" as="font" type="font/woff2" crossorigin>'
                       for f in ("is-normal-400-latin", "mr-normal-400-700-latin"))


def wrap(title: str, description: str, canonical: str, schema: dict, main: str, hub: bool = False, css: str | None = None) -> str:
    page = _topics.head(title, description, canonical, schema)
    if CSS_OLD not in page:
        raise ValidationError("head de las colecciones cambió: revisa CSS_OLD")
    page = page.replace(CSS_OLD, css or (CSS_HUB if hub else CSS_PAGE))
    # La política de las colecciones (connect-src 'none') no dejaba leer los desplegables del menú ni contar los clics en
    # Viator y Amazon (28/12). Sin ella, la carcasa pone la pública, la misma del catálogo.
    page = CSP_COLECCIONES.sub("", page, count=1)
    page = page.replace(FONT_CSS, FONT_PRELOAD + FONT_CSS, 1)
    footer = _topics.SHELL_FOOTER.replace("</body>", MEDICION + "</body>", 1)
    if hub:
        footer = footer.replace("</body>", HUB_SCRIPT + "</body>", 1)
    return page + main + footer


def relation_chips(atlas: Atlas, place_id: str) -> list[tuple[str, str]]:
    return [(RELATION_LABELS[r["relationship_type"]], atlas.subject_name(r)) for r in atlas.rels_by_place.get(place_id, [])
            if r["relationship_type"] in RELATION_LABELS]


CATALOGUE_AUTHORS = "/recomendaciones/autores/"


def authors_at(atlas: Atlas, place_ids: list[str]) -> list[dict]:
    """Autores con relación aprobada con alguno de estos lugares: directa (vida, homenaje) o por una obra suya.
    Enlaza a su ficha del catálogo solo si el Atlas declara catalogue_slug: las páginas del Atlas van en git con
    --check y no pueden depender de datos que cambia la carga nocturna. Cada autor una vez, por nombre."""
    found: dict[str, dict] = {}
    for pid in place_ids:
        for rel in atlas.rels_by_place.get(pid, []):
            if rel["relationship_type"] not in RELATION_LABELS:
                continue
            if rel["subject_type"] == "author":
                ids = [rel["subject_id"]]
            else:
                work = atlas.works.get(rel["subject_id"]) if rel["subject_type"] == "work" else None
                ids = list(work.get("author_ids", [])) if work else []
            for aid in ids:
                author = atlas.authors.get(aid)
                if not author or aid in found:
                    continue
                slug = author.get("catalogue_slug")
                found[aid] = {"name": author["name"], "href": f"{CATALOGUE_AUTHORS}{slug}/" if slug else None}
    return sorted(found.values(), key=lambda a: norm(a["name"]))


def authors_section(authors: list[dict]) -> str:
    if not authors:
        return ""
    rows = "".join(
        f'<li><a href="{esc(a["href"])}">{esc(a["name"])}</a><small>Sus libros en el catálogo</small></li>' if a["href"]
        else f'<li><strong>{esc(a["name"])}</strong></li>'
        for a in authors
    )
    return f'<section aria-labelledby="atlas-autores"><h2 id="atlas-autores">Autores</h2><ul class="atlas-stops atlas-stops--plain">{rows}</ul></section>'


def card_attrs(**values: str) -> str:
    return " ".join(f'data-{k}="{esc(v)}"' for k, v in values.items())


def summary_of(entity: dict, page: dict | None) -> str:
    text = (page or {}).get("description") or entity.get("summary_original") or ""
    return text if len(text) <= 200 else text[:197].rsplit(" ", 1)[0] + "…"


def build_cards(atlas: Atlas) -> list[dict]:
    """Una tarjeta por destino con ficha, lugar y ruta, con todos sus valores de filtro."""
    cards: list[dict] = []
    for dest in atlas.dest.values():
        if dest["slug"] not in atlas.pages:
            continue
        page = atlas.pages[dest["slug"]]
        cards.append({
            "kind": "destination", "title": dest["name"], "href": f"/atlas-literario/{dest['slug']}/", "external": False,
            "where": atlas.country_name(dest["country_iso2"]), "summary": summary_of(dest, page),
            "pais": dest["country_iso2"], "destino": dest["id"], "tipo": "destination",
            "vinculo": [], "obra": [], "autor": [], "visita": "", "type_label": "Destino", "chips": [],
        })
    for place in atlas.places.values():
        dest = atlas.dest[place["destination_id"]]
        rels = atlas.rels_by_place.get(place["id"], [])
        href = atlas.place_page_url(place)
        external = False
        cta = "Ver ficha"
        if not href:
            href = atlas.parent_page(place)
            cta = "Ver en " + ("la ruta" if href and "ruta-" in href else dest["name"])
        if not href:
            href, external, cta = place["official_url"], True, "Web oficial"
        cards.append({
            "kind": "place", "title": place["name"], "href": href, "external": external, "cta": cta,
            "official": place.get("official_url", ""),
            "where": f"{dest['name']} · {atlas.country_name(dest['country_iso2'])}",
            "summary": summary_of(place, atlas.pages.get(place["slug"])),
            "pais": dest["country_iso2"], "destino": dest["id"], "tipo": place["place_type"],
            "vinculo": sorted({r["relationship_type"] for r in rels if r["relationship_type"] in RELATION_LABELS}),
            "obra": sorted({r["subject_id"] for r in rels if r["subject_type"] == "work"}),
            "autor": sorted({r["subject_id"] for r in rels if r["subject_type"] == "author"}),
            "visita": place.get("visit_status", ""), "type_label": PLACE_TYPES[place["place_type"]],
            "chips": relation_chips(atlas, place["id"]),
        })
    for route in atlas.routes.values():
        if route["slug"] not in atlas.pages:
            continue
        dest = atlas.dest[route["destination_id"]]
        stops = [atlas.places[p] for p in route["place_ids"]]
        rels = [r for p in stops for r in atlas.rels_by_place.get(p["id"], [])]
        cards.append({
            "kind": "route", "title": route["title"], "href": f"/atlas-literario/{route['slug']}/", "external": False,
            "where": f"{dest['name']} · {atlas.country_name(dest['country_iso2'])}",
            "summary": summary_of(route, atlas.pages.get(route["slug"])),
            "pais": dest["country_iso2"], "destino": dest["id"], "tipo": "route",
            "vinculo": sorted({r["relationship_type"] for r in rels if r["relationship_type"] in RELATION_LABELS}),
            "obra": sorted({r["subject_id"] for r in rels if r["subject_type"] == "work"}),
            "autor": sorted({r["subject_id"] for r in rels if r["subject_type"] == "author"}),
            "visita": "", "type_label": f"Ruta · {len(stops)} paradas", "chips": [],
        })
    order = {"destination": 0, "route": 1, "place": 2}
    cards.sort(key=lambda c: (order[c["kind"]], norm(c["title"])))
    return cards


def facet_group(key: str, title: str, options: list[tuple[str, str]], opened: bool = False) -> str:
    if not options:
        return ""
    # Una casilla por valor: un valor repetido repite el id del input (mismo arreglo que el catálogo, #2042).
    seen: set[str] = set()
    options = [(v, label) for v, label in options if not (v in seen or seen.add(v))]
    boxes = "".join(
        f'<label class="catalogue-check"><input type="checkbox" id="{ID_CASILLA}{key}={esc(v)}" name="{key}" value="{esc(v)}" data-facet="{key}">'
        f'<span>{esc(label)}</span><small data-facet-count></small></label>'
        for v, label in options
    )
    return (
        f'<details class="catalogue-facet" data-facet-group="{key}"{" open" if opened else ""}>'
        f'<summary>{esc(title)} <small data-facet-selected></small></summary>'
        f'<div class="catalogue-facet__options">{boxes}</div></details>'
    )


def render_card(card: dict, index: int) -> str:
    attrs = card_attrs(
        kind=card["kind"], pais=card["pais"], destino=card["destino"], tipo=card["tipo"],
        vinculo=" ".join(card["vinculo"]), obra=" ".join(card["obra"]), autor=" ".join(card["autor"]),
        visita=card["visita"], title=card["title"],
        search=" ".join([card["title"], card["where"], card["summary"], card["type_label"]]
                        + [c[1] for c in card["chips"]]),
    )
    chips = "".join(f'<li><span class="atlas-chip__k">{esc(k)}</span> {esc(v)}</li>' for k, v in card["chips"])
    chips_html = f'<ul class="atlas-chips">{chips}</ul>' if chips else ""
    official = ""
    external = bool(card.get("external"))
    if card.get("official") and card["kind"] == "place" and not external and not card["href"].endswith("/" + slug_id(card["title"]) + "/"):
        official = (f'<a class="atlas-card__official" href="{esc(card["official"])}" target="_blank" '
                    f'rel="noopener noreferrer">Web oficial<span class="sr-only"> de {esc(card["title"])} (otra pestaña)</span></a>')
    cta = card.get("cta") or ("Explorar" if card["kind"] != "place" else "Ver ficha")
    tgt = ' target="_blank" rel="noopener noreferrer"' if external else ""
    hidden_ext = f'<span class="sr-only"> (otra pestaña)</span>' if external else ""
    return (
        f'<li class="catalogue-card atlas-card" data-atlas-card {attrs}>'
        f'<p class="atlas-card__meta"><span>{esc(card["type_label"])}</span><span>{esc(card["where"])}</span></p>'
        f'<h3><a href="{esc(card["href"])}"{tgt}>{esc(card["title"])}{hidden_ext}</a></h3>'
        f'<p class="atlas-card__summary">{esc(card["summary"])}</p>{chips_html}'
        f'<p class="atlas-card__actions"><a class="text-action" href="{esc(card["href"])}"{tgt}>{esc(cta)}'
        f'<span class="sr-only">: {esc(card["title"])}{" (otra pestaña)" if external else ""}</span></a>{official}</p></li>'
    )


def render_hub(atlas: Atlas, cards: list[dict]) -> str:
    title = "Atlas literario | David Porto Díaz"
    description = (
        "Bibliotecas, librerías, casas de escritores y rutas para viajar con los libros: filtra por país, "
        "ciudad, tipo de lugar, obra o autor, con fuentes y certeza de cada dato."
    )
    country_opts = sorted({(c["pais"], atlas.country_name(c["pais"])) for c in cards}, key=lambda x: norm(x[1]))
    dest_opts = sorted({(c["destino"], atlas.dest[c["destino"]]["name"]) for c in cards}, key=lambda x: norm(x[1]))
    tipo_used = {c["tipo"] for c in cards}
    tipo_opts = [("destination", "Destino (ciudad)"), ("route", "Ruta")] + sorted(
        [(k, v) for k, v in PLACE_TYPES.items() if k in tipo_used], key=lambda x: norm(x[1]))
    tipo_opts = [o for o in tipo_opts if o[0] in tipo_used]
    vinc_used = {v for c in cards for v in c["vinculo"]}
    vinc_opts = [(k, v) for k, v in RELATION_LABELS.items() if k in vinc_used]
    work_used = {w for c in cards for w in c["obra"]}
    work_opts = sorted([(w, atlas.works[w]["title"]) for w in work_used], key=lambda x: norm(x[1]))
    author_used = {a for c in cards for a in c["autor"]}
    author_opts = sorted([(a, atlas.authors[a]["name"]) for a in author_used], key=lambda x: norm(x[1]))
    visit_used = {c["visita"] for c in cards if c["visita"]}
    visit_opts = [(k, v) for k, v in VISIT.items() if k in visit_used]
    facets = (
        facet_group("pais", "País", country_opts, True) + facet_group("destino", "Ciudad o destino", dest_opts)
        + facet_group("tipo", "Tipo de lugar", tipo_opts, True) + facet_group("vinculo", "Vínculo con los libros", vinc_opts)
        + facet_group("obra", "Obra", work_opts) + facet_group("autor", "Autor", author_opts)
        + facet_group("visita", "Cómo se visita", visit_opts)
    )
    grid = "".join(render_card(c, i) for i, c in enumerate(cards))
    n = len(cards)
    section = (
        '<section class="catalogue-section" id="catalogo" aria-label="Buscar en el Atlas literario">'
        '<div class="catalogue-layout"><aside class="catalogue-sidebar">'
        '<form id="atlas-search-form" class="catalogue-filters" data-atlas-filters><fieldset disabled>'
        '<legend>Explora el Atlas</legend>'
        '<label class="catalogue-search">Buscar por lugar, ciudad, obra o autor'
        '<input type="search" name="q" data-filter="q" maxlength="200" autocomplete="off" placeholder="¿Adónde te lleva un libro?"></label>'
        f'<div class="catalogue-facets">{facets}</div>'
        '<div class="catalogue-filter-actions"><button type="submit">Buscar lugares</button><button type="reset" disabled>Restablecer</button></div>'
        '</fieldset></form></aside>'
        '<div class="catalogue-main"><div class="catalogue-results-head"><h2>El atlas</h2>'
        f'<p role="status" aria-live="polite" data-atlas-count>{n} resultados</p></div>'
        f'<ul class="catalogue-grid atlas-grid">{grid}</ul>'
        '<p class="atlas-empty" data-atlas-empty hidden>No hay lugares con esa combinación. Quita algún filtro.</p>'
        '<p class="atlas-more" data-atlas-more-wrap hidden><button type="button" data-atlas-more>Mostrar más</button></p>'
        '</div></div></section>'
    )
    schema = jsonld(
        ATLAS_URL, title, description, atlas.ed["verified"], [("Inicio", SITE + "/"), ("Atlas literario", None)],
        [{
            "@type": "ItemList", "@id": ATLAS_URL + "#list",
            "itemListElement": [
                {"@type": "ListItem", "position": i, "url": urljoin(SITE + "/", c["href"]), "name": c["title"]}
                for i, c in enumerate(cards, 1) if c["href"]
            ],
        }],
    )
    main = (
        '<main id="contenido" tabindex="-1" class="v1-main reading-catalogue atlas-catalogue" data-family="atlas">'
        + breadcrumb_html([("Inicio", "/"), ("Atlas literario", None)])
        + hero("Lugares reales", "Atlas literario",
               "Bibliotecas, librerías, casas de escritores y rutas que se pueden visitar, con fuentes y la certeza de cada dato.")
        + section
        + f'<section class="atlas-tail"><p>Revisión del Atlas: <time datetime="{esc(atlas.ed["verified"])}">{esc(atlas.ed["verified"])}</time></p>'
        + '<p><a href="/recomendaciones/">Libros recomendados</a></p></section></main>'
    )
    return wrap(title, description, ATLAS_URL, schema, main, hub=True)


def facts_html(atlas: Atlas, page: dict) -> str:
    return "".join(
        f'<li><span class="atlas-tag" data-certainty="{f["label"]}">{esc(atlas.ed["labels"][f["label"]])}</span>{esc(f["text"])}</li>'
        for f in page["facts"]
    )


def place_row(atlas: Atlas, place: dict) -> str:
    href = atlas.place_page_url(place)
    name = f'<a href="{href}">{esc(place["name"])}</a>' if href else f'<strong>{esc(place["name"])}</strong>'
    kind = PLACE_TYPES[place["place_type"]]
    chips = "; ".join(f"{k}: {v}" for k, v in relation_chips(atlas, place["id"]))
    official = (f' <a href="{esc(place["official_url"])}" target="_blank" rel="noopener noreferrer">Web oficial'
                f'<span class="sr-only"> de {esc(place["name"])} (otra pestaña)</span></a>') if place.get("official_url") and not href else ""
    return (f'<li>{name}<small>{esc(kind)}{" · " + esc(chips) if chips else ""}</small>'
            f'{esc(place["summary_original"]) if not href else ""}{official}</li>')


def section_html(s: dict) -> str:
    """Apartado de una ficha: párrafos, lista (precios, etapas) y, si hace falta, lo que sigue a la lista o preguntas."""
    return (f'<h2>{esc(s["h"])}</h2>' + "".join(f"<p>{esc(p)}</p>" for p in s.get("p", []))
            + ('<ul class="atlas-plain">' + "".join(f"<li>{esc(i)}</li>" for i in s["li"]) + "</ul>" if s.get("li") else "")
            + "".join(f"<p>{esc(p)}</p>" for p in s.get("after", []))
            + "".join(f"<p><strong>{esc(q)}</strong> {esc(a)}</p>" for q, a in s.get("qa", [])))


def chosen_rows(atlas: Atlas, page: dict) -> list[dict]:
    """Libros elegidos para la ficha (editorial.json guarda la dirección y el título corto; portada y enlace salen del
    catálogo de ahora). Un libro que deja de estar en la web desaparece solo."""
    rows = [{**atlas.published[b["slug"]], "titulo": b["title"]} for b in page.get("books", []) if b["slug"] in atlas.published]
    return [{**b, "portada": b.get("portada_local"), "amazon": b.get("amazon_busqueda_isbn")} for b in rows]


def chosen_books(atlas: Atlas, page: dict) -> str:
    return "".join(book_item(b) for b in chosen_rows(atlas, page))


def entry_books(atlas: Atlas, page: dict) -> str:
    items = chosen_books(atlas, page)
    if not items:
        return ""
    heading = esc(page["books_title"])
    return (f'<h2 id="atlas-lecturas">{heading}</h2>'
            f'<div class="atlas-carousel" tabindex="0" role="region" aria-labelledby="atlas-lecturas"><ul class="atlas-books">{items}</ul></div>')


def visits_list(atlas: Atlas, slug: str) -> str:
    """Visitas guiadas de Viator que tratan del libro o el autor de la página (data/atlas/visitas.json); vacío si no hay.
    Sin precio, que cambia: se ve en Viator. campaign dice en el panel de Viator qué página trajo la reserva."""
    keys = atlas.visits.get("paginas", {}).get(slug, [])
    if not keys:
        return ""
    rows = []
    for key in keys:
        v = atlas.visits["visitas"][key]
        href = f'{v["url"]}?pid={atlas.visits["pid"]}&mcid={atlas.visits["mcid"]}&medium=link&campaign=atlas-{slug}'
        rows.append(f'<li class="atlas-visita"><h3>{esc(v["titulo"])}</h3><p>{esc(v["texto"])} Dura {esc(v["duracion"])}.</p>'
                    f'<p><a class="atlas-visita__ver" href="{esc(href)}" {AMAZON_REL} data-gc="viator-{slug}">Ver fechas y precio'
                    f'<span class="sr-only">: {esc(v["titulo"])} (otra pestaña, enlace de afiliado)</span></a></p></li>')
    return (f'<ul class="atlas-visitas">{"".join(rows)}</ul><p class="atlas-note">Mira el idioma del guía antes de reservar.</p>')


VISITS_TITLE = "Visitas guiadas para lectores"


def render_entry(atlas: Atlas, slug: str) -> str:
    # Las fichas que son una ciudad del Atlas (Barcelona, Dublín…) se pintan como ciudad; su texto va en «La ciudad».
    if slug in atlas.city_by_slug:
        return render_city(atlas, atlas.city_by_slug[slug], atlas.cities)
    page = atlas.pages[slug]
    kind = atlas.kind(slug)
    canonical = f"{ATLAS_URL}{slug}/"
    title = f"{page['title']} | Atlas literario | David Porto Díaz"
    if len(title) > 75:  # límite de scripts/check-seo-meta-quality.py
        title = f"{page['title']} | Atlas literario"
    title = page.get("seo_title") or title
    verified = page.get("verified") or atlas.ed["verified"]  # la ficha revisada después lleva su propia fecha
    crumbs = [("Inicio", SITE + "/"), ("Atlas literario", ATLAS_URL), (page["title"], None)]
    extra: list[dict] = []
    aside: list[str] = []
    if kind == "route":
        route = atlas.routes[slug]
        stops_places = [atlas.places[p] for p in route["place_ids"]]
        extra.append({
            "@type": "ItemList", "@id": canonical + "#stops", "itemListOrder": "https://schema.org/ItemListOrderAscending",
            # Cada parada como Place (con su ficha si la tiene): un ListItem sin item ni url no dice qué enumera.
            "itemListElement": [{"@type": "ListItem", "position": i, "name": p["name"],
                                 "item": {"@type": "Place", "name": p["name"],
                                          **({"url": SITE + atlas.place_page_url(p)} if atlas.place_page_url(p) else {})}}
                                for i, p in enumerate(stops_places, 1)],
        })
        stops = "".join(
            f'<li>{"<a href=" + chr(34) + (atlas.place_page_url(p) or "") + chr(34) + ">" + esc(p["name"]) + "</a>" if atlas.place_page_url(p) else "<strong>" + esc(p["name"]) + "</strong>"}'
            f'<small>{esc(PLACE_TYPES[p["place_type"]])}</small>{esc(p["summary_original"])}'
            + (f' <a href="{esc(p["official_url"])}" target="_blank" rel="noopener noreferrer">Web oficial<span class="sr-only"> de {esc(p["name"])} (otra pestaña)</span></a>' if p.get("official_url") else "")
            + "</li>"
            for p in stops_places
        )
        aside.append(f'<section aria-labelledby="atlas-paradas"><h2 id="atlas-paradas">Paradas</h2><ol class="atlas-stops">{stops}</ol></section>')
        aside.append(authors_section(authors_at(atlas, route["place_ids"])))
    elif kind == "destination":
        dest = atlas.dest[slug]
        here = [p for p in atlas.places.values() if p["destination_id"] == slug]
        routes_here = [r for r in atlas.routes.values() if r["destination_id"] == slug and r["slug"] in atlas.pages]
        if here:
            rows = "".join(place_row(atlas, p) for p in sorted(here, key=lambda p: norm(p["name"])))
            aside.append(f'<section aria-labelledby="atlas-lugares"><h2 id="atlas-lugares">Lugares</h2><ul class="atlas-stops atlas-stops--plain">{rows}</ul></section>')
        if routes_here:
            rows = "".join(f'<li><a href="/atlas-literario/{r["slug"]}/">{esc(r["title"])}</a></li>' for r in routes_here)
            aside.append(f'<section aria-labelledby="atlas-rutas"><h2 id="atlas-rutas">Rutas</h2><ul class="atlas-plain">{rows}</ul></section>')
        aside.append(authors_section(authors_at(atlas, [p["id"] for p in here])))
    elif kind == "place":
        place = atlas.places[slug]
        chips = relation_chips(atlas, slug)
        if chips:
            rows = "".join(f"<li><strong>{esc(k)}</strong> {esc(v)}</li>" for k, v in chips)
            aside.append(f'<section aria-labelledby="atlas-vinculos"><h2 id="atlas-vinculos">Vínculo con los libros</h2><ul class="atlas-plain">{rows}</ul></section>')
        aside.append(authors_section(authors_at(atlas, [slug])))
        dest = atlas.dest[place["destination_id"]]
        crumbs = [("Inicio", SITE + "/"), ("Atlas literario", ATLAS_URL), (page["title"], None)]
    aside.append(f'<section aria-labelledby="atlas-datos"><h2 id="atlas-datos">Qué sabemos</h2><ul class="atlas-facts">{facts_html(atlas, page)}</ul></section>')
    if page.get("practical"):
        practical = "".join(f"<li>{esc(p)}</li>" for p in page["practical"])
        aside.append(f'<section aria-labelledby="atlas-practico"><h2 id="atlas-practico">Antes de ir</h2><ul class="atlas-plain">{practical}</ul></section>')
    sources = "".join(
        f'<li><a href="{esc(atlas.sources[s]["url"])}" rel="noopener noreferrer">{esc(atlas.sources[s]["title"])}</a></li>'
        for s in page["sources"]
    )
    aside.append(f'<section aria-labelledby="atlas-fuentes"><h2 id="atlas-fuentes">Fuentes</h2><ul class="atlas-plain">{sources}</ul></section>')
    # El lugar enlaza con la página de su ciudad (libros y autores de allí): antes solo iba al índice.
    home = atlas.city_by_slug.get(atlas.places[slug]["destination_id"]) if kind == "place" else None
    if page.get("related") or home:
        related = (f'<li><a href="{city_url(home)}">{esc(city_name(home))}: libros, autores y lugares</a></li>' if home else "") + "".join(
            f'<li><a href="/atlas-literario/{r}/">{esc(atlas.pages[r]["title"])}</a></li>' for r in page.get("related", []))
        aside.append(f'<section aria-labelledby="atlas-relacionado"><h2 id="atlas-relacionado">Sigue por aquí</h2><ul class="atlas-plain">{related}</ul></section>')
    # Sin FAQPage: retirado en todo el sitio (A.7, tests/test-faq-schema-retirement.py); las preguntas quedan visibles.
    schema = jsonld(canonical, page["title"], page["description"], verified, crumbs, extra)
    sections = "".join(section_html(s) for s in page["sections"])
    visits = visits_list(atlas, slug)
    sections += (f'<h2 id="atlas-visitas">{VISITS_TITLE}</h2>{visits}' if visits else "") + entry_books(atlas, page)
    main = (
        '<main id="contenido" tabindex="-1" class="v1-main" data-family="atlas">'
        + breadcrumb_html([("Inicio", "/"), ("Atlas literario", "/atlas-literario/"), (page["title"], None)])
        + hero(f"{KIND_LABEL[kind]} · {page['country_label']}", page["title"], page["lead"])
        + f'<div class="atlas-article"><div class="atlas-article__main" data-pagefind-filter="atlas_entity:{kind}">{sections}</div>'
        + f'<aside class="atlas-aside" aria-label="Datos de la ficha">{"".join(aside)}</aside></div>'
        + f'<section class="atlas-tail"><p>Datos revisados el <time datetime="{esc(verified)}">{esc(fecha_es(verified))}</time>. '
        + 'Si ves un error, escríbenos desde la <a href="/metodologia-editorial/">metodología editorial</a>.</p>'
        + '<p><a href="/atlas-literario/">← Todo el Atlas</a></p></section></main>'
    )
    return wrap(title, page["description"], canonical, schema, main)


# ------------------------------------------------------- ciudades (David, 26/12/2026)
# El Atlas se recorre por ciudades, como el catálogo de libros: índice con el panel común de listados (filtros, buscador,
# orden, tarjetas) y una página por ciudad con libros ambientados allí, autores que nacieron, vivieron o murieron allí,
# lugares que salen en los libros y preguntas. Datos: data/atlas/ciudades.json (scripts/atlas_ciudades.py), cada
# relación con su fuente. Las ciudades que ya tenían ficha conservan su dirección y su texto, y suman los bloques.

AMAZON_REL = 'rel="sponsored nofollow noopener noreferrer" target="_blank"'
AUTHORS_SHOWN = 24  # el resto, en un desplegable: Madrid tiene 177 y la página no se acababa en el móvil
CITY_ORDER = (("relevancia", "Más contenido"), ("autores", "Más autores"), ("libros", "Más libros"),
              ("lugares", "Más lugares"), ("az", "Nombre · A-Z"))


def _brc():
    """Piezas comunes de los listados del catálogo (panel de filtros, grupos de casillas): el mismo HTML que libros,
    autores y editoriales. Solo el marcado: el Atlas no carga la hoja ni el código del catálogo (David, 25/12)."""
    if "build_reading_catalogue" not in sys.modules:
        _load("build_reading_catalogue", "build-reading-catalogue.py")
    return sys.modules["build_reading_catalogue"]


def load_cities(data_path: Path) -> list[dict]:
    path = data_path.parent / "ciudades.json"
    if not path.is_file():
        return []
    cities = json.loads(path.read_text(encoding="utf-8"))["ciudades"]
    # ciudades.json se genera con el catálogo de ese momento; si después un libro deja de estar en la web, la página no
    # lo enlaza (27/12: Madrid enlazaba un sudoku retirado y el contrato de publicación daba «libro sin HTML»).
    # La portada también se toma del catálogo de ahora (n23): la carga versiona la imagen al cambiarla
    # (isbn-…-v87d14a95.webp) y la ruta guardada en ciudades.json dejaba un hueco blanco (Camp Nou, Park Güell).
    published = published_books(data_path.parent.parent / "reading-catalogue" / "libros")
    if published:
        def fresh(books: list[dict]) -> list[dict]:
            out = []
            for b in books:
                now = published.get(b.get("slug"))
                if now:
                    out.append({**b, "portada": now.get("portada_local"), "portada_ancho": now.get("portada_ancho"),
                                "portada_alto": now.get("portada_alto"),
                                # La firma también es la de ahora: una unificada después seguía mal en el Atlas (01/01).
                                "autores": now.get("autores") or b.get("autores") or []})
            return out
        # Lo mismo con los autores: su ficha solo existe si le queda algún libro en la web (27/12, #3331: Londres enlazaba a
        # Chesterton sin ficha). El recuento sigue siendo el de ciudades.json.
        firmas = {n for b in published.values() for n in b.get("autores") or []}
        fichas = author_pages(data_path.parent.parent, firmas)
        for city in cities:
            city["libros"] = fresh(city["libros"])
            city["autores"] = fresh_authors(city.get("autores", []), fichas, firmas)
            for place in city.get("lugares", []):
                place["libros"] = fresh(place.get("libros", []))
                place["autores"] = fresh_authors(place.get("autores", []), fichas, firmas)
    return cities


def author_pages(data_dir: Path, firmas: set) -> dict:
    """{slug: ficha} de los autores con algún libro en la web; la dirección vieja de una ficha unificada lleva a la que la sustituye."""
    path = data_dir / "reading-authors.json"
    if not path.is_file():
        return {}
    fichas = {a["slug"]: a for a in json.loads(path.read_text(encoding="utf-8"))["autores"] if a["nombre"] in firmas}
    bajas = data_dir / "reading-author-retirements.json"
    for baja in json.loads(bajas.read_text(encoding="utf-8"))["retiradas"] if bajas.is_file() else []:
        vieja, nuevas = baja["url"].strip("/").split("/")[-1], [u.strip("/").split("/")[-1] for u in baja["sustituidaPor"]]
        if vieja not in fichas and len(nuevas) == 1 and nuevas[0] in fichas:
            fichas[vieja] = fichas[nuevas[0]]
    return fichas


def fresh_authors(authors: list[dict], fichas: dict, firmas: set) -> list[dict]:
    """Los autores que siguen teniendo página, cada uno con la dirección y el nombre de su ficha de hoy."""
    out = {}
    for a in authors:
        ficha = fichas.get(a.get("slug")) or (a if a.get("nombre") in firmas else None)
        if ficha:
            out.setdefault(ficha["slug"], {**a, "slug": ficha["slug"], "nombre": ficha["nombre"]})
    return list(out.values())


@functools.lru_cache(maxsize=2)  # lo piden las ciudades y las fichas: son 30.000 ficheros
def published_books(books_dir: Path) -> dict:
    """{slug: libro} de los libros en la web (misma regla que la ficha: portada_provisional.en_la_web). Vacío sin catálogo."""
    files = sorted(books_dir.glob("*.json")) if books_dir.is_dir() else []
    if not files:
        return {}
    import portada_provisional
    return {b["slug"]: b for path in files for b in json.loads(path.read_text(encoding="utf-8"))
            if b.get("slug") and portada_provisional.en_la_web(b)}


def city_url(city: dict) -> str:
    return f"/atlas-literario/{city['slug']}/"


def plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


# Banderas del nombre de cada ciudad (David, 27/12): sprite assets/banderas-paises.webp, dibujos de flag-icons (MIT), una por fila
# en este orden; la fila la fija la clase `pais-flag--<iso>` de assets/v1-atlas.css (tests/test_atlas_banderas.py).
BANDERAS = {
    "España": "es", "Estados Unidos": "us", "Reino Unido": "gb", "Italia": "it", "Alemania": "de", "Francia": "fr",
    "Japón": "jp", "Colombia": "co", "Canadá": "ca", "México": "mx", "Argentina": "ar", "Suiza": "ch",
    "Austria": "at", "Suecia": "se", "Irlanda": "ie", "Bélgica": "be", "República Checa": "cz", "Portugal": "pt",
    "Cuba": "cu", "Perú": "pe", "Brasil": "br", "Chile": "cl", "Rusia": "ru", "Egipto": "eg", "Uruguay": "uy",
    "Corea del Sur": "kr", "Países Bajos": "nl", "Palestina": "ps", "Noruega": "no", "Grecia": "gr",
    "Venezuela": "ve", "Hungría": "hu", "Letonia": "lv", "Polonia": "pl", "Turquía": "tr", "Dinamarca": "dk",
    "Finlandia": "fi", "Marruecos": "ma", "India": "in", "China": "cn", "Ucrania": "ua", "Rumanía": "ro",
    "Croacia": "hr", "Serbia": "rs", "Israel": "il", "Australia": "au", "Nueva Zelanda": "nz", "Sudáfrica": "za",
    "Ecuador": "ec", "Bolivia": "bo", "Guatemala": "gt", "Nicaragua": "ni", "República Dominicana": "do",
    "Puerto Rico": "pr", "Argelia": "dz", "Líbano": "lb", "Islandia": "is", "Escocia": "gb-sct", "Nigeria": "ng",
    "Kenia": "ke", "Vietnam": "vn",
}


def bandera(pais: str | None) -> str:
    """La bandera del país, de adorno (el nombre va escrito al lado); '' si no tenemos su dibujo."""
    return f'<span class="pais-flag pais-flag--{BANDERAS[pais]}" aria-hidden="true"></span>' if pais in BANDERAS else ""


def render_city_card(atlas: Atlas, city: dict) -> str:
    """Tarjeta con el estilo del catálogo. Tres portadas distintas (una por obra y por imagen: Nueva York enseñaba dos veces
    «Un hombre de honor»); los autores que se nombran son los más buscados (ciudades.json ya los trae en ese orden)."""
    seen, picks = set(), []
    for b in city["libros"]:
        if b.get("portada") and b["portada"] not in seen and norm(b["titulo"]) not in seen:
            seen |= {b["portada"], norm(b["titulo"])}
            picks.append(b)
        if len(picks) == 3:
            break
    covers = "".join(cover_img(b["portada"], b.get("portada_ancho"), b.get("portada_alto")) for b in picks)
    if not covers:
        faces = [a["foto"] for a in city["autores"] if a.get("foto")][:3]
        covers = "".join(f'<img class="atlas-face" src="{esc(f)}" alt="" width="64" height="64" loading="lazy" decoding="async">' for f in faces)
    has = [k for k in ("autores", "libros", "lugares") if city[k]]
    name = city_name(city)
    names = ", ".join(a["nombre"] for a in city["autores"][:3])
    # Los lugares y rutas de las fichas propias también se buscan: «pessoa» no encontraba Lisboa (27/12).
    propios = [p["name"] for p in atlas.places.values() if p["destination_id"] == city["slug"]]
    propios += [r["title"] for r in atlas.routes.values() if r["destination_id"] == city["slug"] and r["slug"] in atlas.pages]
    attrs = card_attrs(
        pais=slug_id(city.get("pais") or "otros"), tiene=" ".join(has), title=name,
        autores=str(len(city["autores"])), libros=str(len(city["libros"])), lugares=str(len(city["lugares"])),
        search=" ".join([name, city.get("pais") or ""] + [a["nombre"] for a in city["autores"]]
                        + [b["titulo"] for b in city["libros"]] + [p["nombre"] for p in city["lugares"]] + propios),
    )
    return (
        f'<li class="atlas-card atlas-city-card" data-atlas-card {attrs}>'
        # Primero la ciudad y luego las portadas: con ellas arriba no se veía de qué ciudad era cada tarjeta (David, 27/12).
        f'<div class="atlas-city-card__head">{bandera(city.get("pais"))}<h3><a href="{city_url(city)}">{esc(name)}</a></h3>'
        f'<p class="atlas-card__meta"><span>{esc(city.get("pais") or "")}</span></p></div>'
        f'<a class="atlas-city-card__media" href="{city_url(city)}" tabindex="-1" aria-hidden="true">{covers}</a>'
        f'<p class="atlas-card__summary">{esc(city_counts(city))}</p>'
        + (f'<p class="atlas-city-card__names">{esc(names)}</p>' if names else "")
        + f'<p class="atlas-card__actions"><a class="text-action" href="{city_url(city)}">Ver ciudad'
        f'<span class="sr-only">: {esc(name)}</span></a></p></li>'
    )


def other_pages(atlas: Atlas, cities: list[dict]) -> list[tuple[str, dict]]:
    """Fichas del Atlas que no son una ciudad del índice (bibliotecas, librerías, rutas, barrios): siguen enlazadas."""
    city_slugs = {c["slug"] for c in cities}
    return [(slug, page) for slug, page in atlas.pages.items() if slug not in city_slugs]


def render_city_hub(atlas: Atlas, cities: list[dict]) -> str:
    brc = _brc()
    title = "Atlas literario: ciudades, autores y libros | David Porto Díaz"
    description = (f"{len(cities)} ciudades con sus autores, los libros que se ambientan allí y los lugares que salen "
                   "en sus páginas. Filtra por país y busca por autor o libro.")
    countries: dict[str, str] = {}
    counts: dict[tuple, int] = {}
    for c in cities:
        key = slug_id(c.get("pais") or "otros")
        countries[key] = c.get("pais") or "Otros"
        counts[("pais", key)] = counts.get(("pais", key), 0) + 1
        for k in ("autores", "libros", "lugares"):
            if c[k]:
                counts[("tiene", k)] = counts.get(("tiene", k), 0) + 1
    country_opts = sorted(countries.items(), key=lambda kv: -counts[("pais", kv[0])])
    facets = (brc.facet_group("pais", "País", country_opts, True, counts)
              + brc.facet_group("tiene", "Qué encontrarás", [("autores", "Autores de la ciudad"),
                                                              ("libros", "Libros ambientados allí"),
                                                              ("lugares", "Lugares en los libros")], True, counts))
    search = ('<label class="catalogue-search"><span class="sr-only">Buscar por ciudad, autor o libro</span>'
              '<input type="search" name="q" data-filter="q" maxlength="200" autocomplete="off" '
              'placeholder="Buscar por ciudad, autor o libro"></label>')
    order = ('<label><span class="sr-only">Ordenar</span><select name="orden" data-filter="orden" data-atlas-sort>'
             + "".join(f'<option value="{v}">{esc(t)}</option>' for v, t in CITY_ORDER) + "</select></label>")
    panel = brc.filter_panel(search, facets, "")
    grid = "".join(render_city_card(atlas, c) for c in cities)
    others = other_pages(atlas, cities)
    other_html = ""
    if others:
        rows = "".join(
            f'<li><a href="/atlas-literario/{slug}/">{esc(page["title"])}</a><small>{esc(KIND_LABEL[atlas.kind(slug)])} · '
            f'{esc(page["country_label"])}</small></li>' for slug, page in others)
        other_html = (f'<section class="atlas-others" aria-labelledby="atlas-otras"><h2 id="atlas-otras">Bibliotecas, librerías y rutas</h2>'
                      f'<ul class="atlas-stops atlas-stops--plain">{rows}</ul></section>')
    section = (
        '<section class="catalogue-section" id="catalogo" aria-label="Buscar en el Atlas literario">'
        f'<div class="catalogue-layout">{panel}'
        '<div class="catalogue-main"><div class="catalogue-results-head"><h2>Ciudades</h2>'
        f'<p role="status" aria-live="polite" data-atlas-count>{len(cities)} resultados</p>{order}</div>'
        f'<ul class="catalogue-grid atlas-grid atlas-city-grid">{grid}</ul>'
        '<p class="atlas-empty" data-atlas-empty hidden>No hay ciudades con esa combinación. Quita algún filtro.</p>'
        '<p class="atlas-more" data-atlas-more-wrap hidden><button type="button" data-atlas-more>Mostrar más</button></p>'
        '</div></div></section>'
    )
    schema = jsonld(
        ATLAS_URL, title, description, atlas.ed["verified"], [("Inicio", SITE + "/"), ("Atlas literario", None)],
        [{"@type": "ItemList", "@id": ATLAS_URL + "#list", "itemListElement": [
            {"@type": "ListItem", "position": i, "url": SITE + city_url(c), "name": city_name(c)} for i, c in enumerate(cities, 1)]}],
    )
    main = (
        '<main id="contenido" tabindex="-1" class="v1-main reading-catalogue atlas-catalogue" data-family="atlas">'
        + breadcrumb_html([("Inicio", "/"), ("Atlas literario", None)])
        + hero("Ciudades literarias", "Atlas literario",
               "Cada ciudad con sus autores, los libros que pasan en ella y los lugares que salen en sus páginas. "
               "Todo con su fuente.")
        + section + other_html
        + f'<section class="atlas-tail"><p>Revisión del Atlas: <time datetime="{esc(atlas.ed["verified"])}">{esc(atlas.ed["verified"])}</time></p>'
        + '<p><a href="/recomendaciones/">Libros recomendados</a></p></section></main>'
    )
    return wrap(title, description, ATLAS_URL, schema, main, hub=True)


def ficha_preguntas(ident: str, heading: str, items: str) -> str:
    """Piezas de las fichas de autor y sello (PR #3268, build-reading-catalogue.py): mismo HTML y mismas clases, para que
    la página de ciudad se vea como ellas con ficha-libro.css. Copia literal hasta que #3268 esté en main."""
    return ('<section aria-labelledby="' + ident + '" class="bk-caja catalogue-faq"><h2 id="' + ident + '">' + heading
            + '</h2><div class="bk-preguntas">' + items + '</div></section>') if items else ""


def ficha_cabecera(cover: str, heading: str, buy: str, text: str) -> str:
    return ('<article class="catalogue-book-layout"><div class="catalogue-cover-panel">' + cover + '</div>'
            '<header class="catalogue-book-heading">' + heading + '</header>' + buy + '<div class="bk-texto">' + text + '</div></article>')


def ficha_pestanas(tabs: list[tuple[str, str]]) -> str:
    return '<nav class="bk-pestanas" aria-label="Secciones de la ficha">' + "".join(f'<a href="#{i}">{t}</a>' for i, t in tabs) + '</nav>'


def boton_amazon(href: str, text: str, label: str) -> str:
    return ('<a class="catalogue-buy-link" href="' + esc(href) + '" target="_blank" aria-label="' + esc(label)
            + ' (otra pestaña)" rel="sponsored nofollow noopener noreferrer">' + esc(text) + ' <span aria-hidden="true">↗</span></a>')


def ficha_seccion(ident: str, heading: str, body: str, cls: str = "") -> str:
    return ('<section class="bk-bloque' + (" " + cls if cls else "") + '" aria-labelledby="' + ident + '"><h2 id="' + ident
            + '">' + heading + '</h2>' + body + '</section>')


def ficha_plegada(ident: str, heading: str, body: str, cls: str = "") -> str:
    return ('<details class="bk-caja bk-plegada' + (" " + cls if cls else "") + '"><summary><h2 id="' + ident + '">' + heading
            + '</h2></summary><div class="bk-plegada__cuerpo">' + body + '</div></details>')


def detail_question(question: str, body: str) -> str:
    return '<details class="catalogue-details"><summary>' + esc(question) + '</summary>' + body + '</details>'


def city_name(city: dict) -> str:
    """Nombre con el país o el estado si hay dos ciudades que se llaman igual: «Portland (Oregón)»."""
    return city.get("nombre_completo") or city["nombre"]


def book_url(book: dict) -> str:
    return f'/recomendaciones/libros/{esc(book["slug"])}/'


def author_url(slug: str) -> str:
    return f"/recomendaciones/autores/{esc(slug)}/"


def and_list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " y " + items[-1] if items else ""


MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")


def fecha_es(iso: str) -> str:
    """«2026-10-28» → «28 de octubre de 2026»."""
    anio, mes, dia = iso.split("-")
    return f"{int(dia)} de {MESES[int(mes) - 1]} de {anio}"


def city_paragraph(city: dict) -> str:
    """Un párrafo que dice algo concreto: quién nació o vivió allí, qué libros pasan allí y qué sitios salen."""
    name = city_name(city)
    born = [a for a in city["autores"] if "nació allí" in a["relaciones"]][:3]
    lived = [a for a in city["autores"] if "vivió allí" in a["relaciones"] and a not in born][:2]
    link = lambda a: f'<a href="{author_url(a["slug"])}">{esc(a["nombre"])}</a>'
    out = []
    if born:
        out.append(f"En {esc(name)} nacieron {and_list([link(a) for a in born])}." if len(born) > 1
                   else f"En {esc(name)} nació {link(born[0])}.")
    if lived:
        out.append(f"Vivi{'eron' if len(lived) > 1 else 'ó'} aquí {and_list([link(a) for a in lived])}.")
    if city["libros"]:
        titles = [f'<a href="{book_url(b)}">«{esc(b["titulo"])}»</a>' for b in city["libros"][:3]]
        out.append(f"La ciudad aparece en las páginas de {and_list(titles)}.")
    if city["lugares"]:
        out.append(f"En los libros sale{'n' if len(city['lugares'][:3]) > 1 else ''} {esc(and_list([p['nombre'] for p in city['lugares'][:3]]))}.")
    return " ".join(out)


def city_counts(city: dict) -> str:
    """Lo que hay, sin ceros: «0 autores» no dice nada, y «0 libros» contradecía a las lecturas elegidas de Oxford."""
    return ", ".join(plural(len(city[k]), one, k) for k, one in (("autores", "autor"), ("libros", "libro"), ("lugares", "lugar")) if city[k])


def city_lead(city: dict) -> str:
    bits = []
    if city["autores"]:
        bits.append(f"{plural(len(city['autores']), 'autor del catálogo nació, vivió o murió', 'autores del catálogo nacieron, vivieron o murieron')} en {city_name(city)}")
    if city["libros"]:
        bits.append(f"{plural(len(city['libros']), 'libro se ambienta', 'libros se ambientan')} en sus calles")
    if city["lugares"]:
        bits.append(f"{plural(len(city['lugares']), 'lugar de la ciudad sale', 'lugares de la ciudad salen')} en libros o en la vida de sus autores")
    text = "; ".join(bits)
    return text[0].upper() + text[1:] + "." if text else ""


def cover_img(src: str | None, w, h, alt: str = "", cls: str = "atlas-cover") -> str:
    if not src:
        return f'<span class="{cls} atlas-cover--empty" aria-hidden="true"></span>'
    size = f' width="{int(w)}" height="{int(h)}"' if w and h else ""
    return f'<img class="{cls}" src="{esc(src)}" alt="{esc(alt)}"{size} loading="lazy" decoding="async">'


def fan(books: list[dict]) -> str:
    """Abanico de tres portadas de libros de la ciudad (la imagen de la cabecera); distintas, sin repetir obra."""
    seen, covers = set(), []
    for b in books:
        if b.get("portada") and b["portada"] not in seen:
            seen.add(b["portada"])
            covers.append(b)
        if len(covers) == 3:
            break
    if not covers:
        return '<div class="atlas-abanico atlas-abanico--vacio" aria-hidden="true"></div>'
    return ('<div class="atlas-abanico" aria-hidden="true">'
            + "".join(cover_img(b["portada"], b.get("portada_ancho"), b.get("portada_alto"), "", "atlas-abanico__img") for b in covers)
            + "</div>")


# No se empieza por un tomo suelto de una serie, una novela gráfica o un lote de varios libros.
NOT_A_START = re.compile(r"novela gr[aá]fica|c[oó]mic|estuche|\bbox\b|\bpack\b|\btomo\b|\bvol\b|volumen|\bparte\b|\||\bn[ºo°]\s*\d"
                         r"|[ .:]\d{1,2}\s*\)|\b[IVX]{2,4}\b", re.I)


def amazon_rank(book: dict) -> int | None:
    """Puesto en los más vendidos de «Libros» de Amazon."""
    ranks = (book.get("mas_vendidos_amazon") or {}).get("puestos") or []
    return next((r["puesto"] for r in ranks if r.get("categoria") == "Libros"), None)


def start_book(atlas: Atlas, city: dict) -> dict | None:
    """«Empieza por este libro»: el más vendido de los que pasan sobre todo en esta ciudad. Antes salía el primero de la
    lista: en Barcelona, una novela gráfica en vez de «La sombra del viento»."""
    ready = [b for b in city["libros"] if b.get("amazon")]
    here = [b for b in ready if b.get("portada") and not NOT_A_START.search(b["titulo"])]
    # Un libro que recorre media Europa («Dime quién soy») saldría en cinco ciudades: solo si no hay otro.
    own = [b for b in here if sum(b["slug"] == x["slug"] for c in atlas.cities for x in c["libros"]) < 3]
    ranked = [(amazon_rank(atlas.published.get(b["slug"], {})), i, b) for i, b in enumerate(own or here)]
    ranked = sorted((r for r in ranked if r[0]), key=lambda r: r[:2])
    return ranked[0][2] if ranked else next(iter(own or here or ready), None)


def start_box(atlas: Atlas, city: dict) -> str:
    b = start_book(atlas, city)
    if not b:
        return ""
    return ('<aside class="bk-compra atlas-empieza atlas-start-card" aria-labelledby="atlas-empieza"><h2 id="atlas-empieza">Empieza por este libro</h2>'
            f'<div class="atlas-empieza__libro"><a href="{book_url(b)}">{cover_img(b.get("portada"), b.get("portada_ancho"), b.get("portada_alto"), "Portada de " + b["titulo"])}</a>'
            f'<p><a class="atlas-empieza__titulo" href="{book_url(b)}">{esc(b["titulo"])}</a>'
            f'<span>{esc(and_list(b["autores"][:2]))}</span></p></div>'
            + boton_amazon(b["amazon"], "Ver en Amazon", f"Ver en Amazon: {b['titulo']}, enlace de afiliado")
            + '</aside>')


def data_origin(intro: str, rows: list[str]) -> str:
    """Un solo desplegable por sección con el origen de cada dato (antes: «Fuente» y «Wikidata» en cada fila)."""
    items = "".join(f"<li>{r}</li>" for r in rows if r)
    return ('<details class="atlas-origen"><summary>De dónde salen estos datos</summary>'
            f'<p>{intro}</p>' + (f'<ul>{items}</ul>' if items else "") + '</details>')


def src(url: str | None, text: str) -> str:
    if not url:
        return esc(text)
    if re.match(r"https://www\.amazon\.es/", url):  # también en las fuentes: sin identificador, el clic no da comisión
        return f'<a href="{esc(url + ("&" if "?" in url else "?") + "tag=davidporto-21")}" {AMAZON_REL}>{esc(text)}</a>'
    return f'<a href="{esc(url)}" rel="noopener noreferrer">{esc(text)}</a>'


def book_item(b: dict) -> str:
    """Un libro del carrusel: portada, título, autores y compra."""
    return (
        f'<li class="atlas-book">'
        f'<a class="atlas-book__cover" href="{book_url(b)}">{cover_img(b.get("portada"), b.get("portada_ancho"), b.get("portada_alto"), "Portada de " + b["titulo"])}</a>'
        f'<a class="atlas-book__title" href="{book_url(b)}">{esc(b["titulo"])}</a>'
        f'<span class="atlas-book__author">{esc(", ".join(b["autores"][:2]))}</span>'
        + (f'<a class="atlas-book__buy" href="{esc(b["amazon"])}" {AMAZON_REL}>Amazon'
           f'<span class="sr-only">: {esc(b["titulo"])} (otra pestaña, enlace de afiliado)</span></a>' if b.get("amazon") else "")
        + "</li>")


def books_block(atlas: Atlas, city: dict) -> str:
    if not city["libros"]:
        # Oxford: ninguna novela con la ciudad como escenario demostrado, pero sí libros elegidos en su ficha.
        page = atlas.pages.get(city["slug"], {})
        items = chosen_books(atlas, page)
        if not items:
            return ""
        heading = esc(page["books_title"])
        return ficha_seccion("atlas-libros", heading, f'<div class="atlas-carousel" tabindex="0" role="region" aria-label="{heading}">'
                             f'<ul class="atlas-books">{items}</ul></div>')
    items = "".join(book_item(b) for b in city["libros"])
    origin = data_origin(
        "Un libro entra si la sinopsis de su editorial dice que la historia pasa en la ciudad (frases como «en las calles de» "
        "o «ambientada en»), o si Wikidata recoge la ciudad como lugar de la narración de esa obra.",
        [f'{esc(b["titulo"])}: {src(b.get("fuente"), "sinopsis de la editorial" if "sinopsis" in b["relacion"] else "Wikidata")}'
         for b in city["libros"]])
    return ficha_seccion(
        "atlas-libros", f"Libros ambientados en {esc(city_name(city))}",
        f'<div class="atlas-carousel" tabindex="0" role="region" aria-label="Libros ambientados en {esc(city_name(city))}">'
        f'<ul class="atlas-books">{items}</ul></div>'
        + origin)


REL_TEXT = {"nació allí": "Nació aquí", "vivió allí": "Vivió aquí", "murió allí": "Murió aquí"}


def initials(name: str) -> str:
    """Autor sin foto: sus iniciales, como la ficha de autor de la web (author_photo en build-reading-catalogue.py y
    #3268); antes, un círculo gris vacío (la mitad de los autores de Sevilla)."""
    return "".join(w[0] for w in re.findall(r"[^\W\d_][\w'’-]*", name)[:2]).upper() or "·"


def authors_block(city: dict) -> str:
    if not city["autores"]:
        return ""

    def person(a: dict) -> str:
        rel = " · ".join(REL_TEXT.get(r, r) for r in a["relaciones"])
        return ('<li class="atlas-person">'
                + (f'<img class="atlas-face" src="{esc(a["foto"])}" alt="" width="64" height="64" loading="lazy" decoding="async">' if a.get("foto")
                   else f'<span class="atlas-face atlas-face--iniciales" aria-hidden="true">{esc(initials(a["nombre"]))}</span>')
                + f'<span><a href="{author_url(a["slug"])}">{esc(a["nombre"])}</a>'
                f'<small>{esc(rel)}{" · " + plural(a["libros"], "libro", "libros") + " en el catálogo" if a.get("libros") else ""}</small></span></li>')
    shown, rest = city["autores"][:AUTHORS_SHOWN], city["autores"][AUTHORS_SHOWN:]
    more = (f'<details class="atlas-more-people"><summary>Ver {plural(len(rest), "autor más", "autores más")}</summary>'
            f'<ul class="atlas-people">{"".join(person(a) for a in rest)}</ul></details>') if rest else ""
    origin = data_origin(
        "Lugar de nacimiento (P19), de residencia (P551) y de muerte (P20) de cada autor en Wikidata (datos abiertos CC0). "
        "Primero, los autores que más se buscan: los más vendidos en España y los que tienen más títulos en Amazon.",
        [f'{esc(a["nombre"])}: {src(a.get("fuente"), "Wikidata")}' for a in city["autores"]])
    return ficha_seccion("atlas-autores", f"Autores de {esc(city_name(city))}",
                         f'<ul class="atlas-people">{"".join(person(a) for a in shown)}</ul>{more}{origin}')


PLACE_KIND = {"se nombra en el libro": "Sale en los libros", "vivió allí": "Vivió aquí un autor", "museo o casa": "Museo o casa",
              "rodaje": "Rodaje de una adaptación"}


def place_card(p: dict) -> str:
    covers = "".join(f'<a href="{book_url(b)}">{cover_img(b.get("portada"), b.get("portada_ancho"), b.get("portada_alto"), "Portada de " + b["titulo"], "atlas-lugar__portada")}</a>'
                     for b in p["libros"][:4] if b.get("portada"))
    head = (plural(len(p["libros"]), "libro", "libros") if p["libros"]
            else " · ".join(PLACE_KIND.get(t, t) for t in p["tipos"]))
    bits = []
    if p["libros"]:
        bits.append("Aparece en " + and_list([f'<a href="{book_url(b)}">«{esc(b["titulo"])}»</a>' for b in p["libros"]]) + ".")
    for r in p["relaciones"]:
        a = next((x for x in p["autores"] if x["slug"] == r.get("autor")), None)
        who = f'<a href="{author_url(a["slug"])}">{esc(a["nombre"])}</a>' if a else ""
        if r["tipo"] == "vivió allí" and who:
            bits.append(f"{who} vivió aquí.")
        elif r["tipo"] == "museo o casa" and who:
            bits.append(f"Casa o museo dedicado a {who}.")
        elif r["tipo"] == "rodaje" and r.get("obra"):
            bits.append(f"Rodaje de {esc(r['obra'])}" + (f", de {who}." if who else "."))
        elif r["tipo"] == "se nombra en el libro" and r.get("obra") and not r.get("libro"):
            bits.append(f"Sale en {esc(r['obra'])}" + (f", de {who}." if who else "."))
    bits = list(dict.fromkeys(bits))
    authors = [a for a in p["autores"] if f'{author_url(a["slug"])}"' not in " ".join(bits)]
    if authors and p["libros"]:
        bits.append("De " + and_list([f'<a href="{author_url(a["slug"])}">{esc(a["nombre"])}</a>' for a in authors[:4]]) + ".")
    return (f'<li class="atlas-lugar">' + (f'<div class="atlas-lugar__portadas">{covers}</div>' if covers else "")
            + f'<div><h3>{esc(p["nombre"])}</h3><p class="atlas-lugar__cuenta">{esc(head)}</p>'
            f'<p>{" ".join(bits)}</p></div></li>')


def places_block(city: dict) -> str:
    if not city["lugares"]:
        return ""
    rows = []
    for p in city["lugares"]:
        links = ", ".join(src(u, f"fuente {i}") for i, u in enumerate(p["fuentes"], 1))
        rows.append(f'{esc(p["nombre"])}' + (f' ({esc(p["nombre_wikidata"])} en Wikidata)' if p["nombre_wikidata"] != p["nombre"] else "")
                    + f": {links}")
    origin = data_origin(
        "Sitios de la ciudad que nombran las sinopsis de las editoriales, o que Wikidata relaciona con un autor del catálogo: "
        "lugar de la narración de una obra suya, casa o museo con su nombre, residencia o rodaje de una adaptación.", rows)
    return ficha_seccion("atlas-sitios", f"Lugares de {esc(city_name(city))} en los libros",
                         f'<ul class="atlas-lugares">{"".join(place_card(p) for p in city["lugares"])}</ul>{origin}')


def city_faq(city: dict) -> list[tuple[str, str]]:
    name = city_name(city)
    out = []
    if city["autores"]:
        born = [a["nombre"] for a in city["autores"] if "nació allí" in a["relaciones"]][:6]
        lived = [a["nombre"] for a in city["autores"] if "vivió allí" in a["relaciones"] and a["nombre"] not in born][:4]
        text = f"En el catálogo hay {plural(len(city['autores']), 'autor', 'autores')} con {name} como lugar de nacimiento, residencia o muerte según Wikidata."
        if born:
            text += f" Nacieron allí {and_list(born)}."
        if lived:
            text += f" Vivieron allí {and_list(lived)}."
        out.append((f"¿Qué escritores nacieron o vivieron en {name}?", text))
    if city["libros"]:
        titles = and_list([f"«{b['titulo']}»" for b in city["libros"][:5]])
        out.append((f"¿Qué libros están ambientados en {name}?",
                    f"{plural(len(city['libros']), 'libro del catálogo se ambienta', 'libros del catálogo se ambientan')} en {name} "
                    f"según su sinopsis editorial o Wikidata. Por ejemplo: {titles}."))
    if city["lugares"]:
        sites = and_list([f"{p['nombre']} ({plural(len(p['libros']), 'libro', 'libros')})" if p["libros"] else p["nombre"]
                          for p in city["lugares"][:8]])
        out.append((f"¿Qué lugares de {name} salen en libros?",
                    f"Con fuente documentada: {sites}. Cada uno indica si sale en un libro, si un autor vivió allí, si es una casa "
                    "o museo o si fue escenario de un rodaje."))
    out.append(("¿De dónde salen estos datos?",
                "Los autores y los lugares, de Wikidata (datos abiertos CC0); los libros, de las sinopsis de las editoriales del "
                "catálogo, buscando frases que digan dónde pasa la historia. Cada sección tiene su desplegable con la fuente de cada dato."))
    return out


def faq_block(faq: list[tuple[str, str]]) -> str:
    return ficha_preguntas("atlas-preguntas", "Preguntas", "".join(detail_question(q, f"<p>{esc(a)}</p>") for q, a in faq))


def legacy_city_body(atlas: Atlas, slug: str) -> str:
    """El texto de las fichas que ya existían (Barcelona: Sant Jordi, Qué sabemos, Antes de ir, Fuentes), entero y plegado."""
    page = atlas.pages[slug]
    out = []
    for i, s in enumerate(page["sections"], 1):
        out.append(ficha_plegada(f"atlas-texto-{i}", esc(s["h"]), "".join(f"<p>{esc(p)}</p>" for p in s["p"])))
    here = [p for p in atlas.places.values() if p["destination_id"] == slug]
    if here:
        rows = "".join(place_row(atlas, p) for p in sorted(here, key=lambda p: norm(p["name"])))
        out.append(ficha_plegada("atlas-lugares-ficha", "Lugares del Atlas", f'<ul class="atlas-stops atlas-stops--plain">{rows}</ul>'))
    routes_here = [r for r in atlas.routes.values() if r["destination_id"] == slug and r["slug"] in atlas.pages]
    if routes_here:
        rows = "".join(f'<li><a href="/atlas-literario/{r["slug"]}/">{esc(r["title"])}</a></li>' for r in routes_here)
        out.append(ficha_plegada("atlas-rutas", "Rutas", f'<ul class="atlas-plain">{rows}</ul>'))
    out.append(ficha_plegada("atlas-datos", "Qué sabemos: lo documentado y la tradición",
                             f'<ul class="atlas-facts">{facts_html(atlas, page)}</ul>'))
    if page.get("practical"):
        out.append(ficha_plegada("atlas-practico", "Antes de ir", '<ul class="atlas-plain">' + "".join(f"<li>{esc(p)}</li>" for p in page["practical"]) + "</ul>"))
    sources = "".join(f'<li><a href="{esc(atlas.sources[s]["url"])}" rel="noopener noreferrer">{esc(atlas.sources[s]["title"])}</a></li>'
                      for s in page["sources"])
    out.append(ficha_plegada("atlas-fuentes", "Fuentes", f'<ul class="atlas-plain">{sources}</ul>'))
    if page.get("related"):
        rows = "".join(f'<li><a href="/atlas-literario/{r}/">{esc(atlas.pages[r]["title"])}</a></li>' for r in page["related"])
        out.append(ficha_plegada("atlas-relacionado-ficha", "Más en el Atlas", f'<ul class="atlas-plain">{rows}</ul>'))
    return "".join(out)


def city_section(atlas: Atlas, city: dict, cities: list[dict]) -> str:
    name = city_name(city)
    body = ""
    if city["slug"] in atlas.pages:
        body += f'<p class="atlas-ciudad__lead">{esc(atlas.pages[city["slug"]]["lead"])}</p>' + legacy_city_body(atlas, city["slug"])
    facts = [f"{esc(name)} está en {esc(city.get('pais') or '')}." if city.get("pais") else ""]
    links = [src(city.get("wikipedia"), "Wikipedia") if city.get("wikipedia") else "",
             src(f"https://www.wikidata.org/wiki/{city['qid']}", "Wikidata")]
    body += f'<p>{" ".join(f for f in facts if f)} Más sobre la ciudad en {" y ".join(l for l in links if l)}.</p>'
    near = [c for c in cities if c.get("pais") == city.get("pais") and c["slug"] != city["slug"]][:6]
    extra = [(s, p) for s, p in atlas.pages.items() if s.startswith(city["slug"] + "-")]
    if near or extra:
        rows = "".join(f'<li><a href="/atlas-literario/{s}/">{esc(p["title"])}</a></li>' for s, p in extra)
        rows += "".join(f'<li><a href="{city_url(c)}">{esc(city_name(c))}</a></li>' for c in near)
        body += f'<h3>Sigue por aquí</h3><ul class="atlas-plain atlas-cerca">{rows}</ul>'
    return ficha_seccion("atlas-ciudad", "La ciudad", body)


# Marca de una página de ciudad generada (la de antes y la de ahora): solo esas se borran solas si sobran.
CITY_PAGE_MARK = '<div class="atlas-city" data-pagefind-filter="atlas_entity:destination">'


def city_title(city: dict) -> str:
    """H1 y título que se buscan (David, 27/12): «Barcelona en los libros: novelas, autores y lugares»."""
    return f"{city_name(city)} en los libros: novelas, autores y lugares"


# Unión Europea: dentro, la tarifa de casa vale; fuera, la ciudad enlaza la guía de eSIM (afiliados, 02/01/2027).
PAISES_UE = frozenset(("Alemania", "Austria", "Bélgica", "Bulgaria", "Chipre", "Croacia", "Dinamarca", "Eslovaquia",
                       "Eslovenia", "España", "Estonia", "Finlandia", "Francia", "Grecia", "Hungría", "Irlanda", "Italia",
                       "Letonia", "Lituania", "Luxemburgo", "Malta", "Países Bajos", "Polonia", "Portugal",
                       "República Checa", "Rumanía", "Suecia"))


def internet_fuera(city: dict) -> str:
    if city.get("slug") == "madrid":
        return ('<p>¿Te gusta la música de las historias? <a href="/recursos/conciertos-musica-de-cine-madrid/">'
                'Conciertos de cine y clásica en Madrid</a>.</p>')
    if not city.get("pais") or city["pais"] in PAISES_UE:
        return ""
    return (f'<p>¿Viajas a {esc(city_name(city))}? '
            '<a href="/recursos/internet-movil-en-el-extranjero-esim/">Cómo tener internet en el móvil fuera de la UE</a>.</p>')


def render_city(atlas: Atlas, city: dict, cities: list[dict]) -> str:
    canonical = f"{SITE}{city_url(city)}"
    name = city_name(city)
    h1 = city_title(city)
    title = f"{h1} | Atlas literario"
    if len(title) > 75:  # límite de scripts/check-seo-meta-quality.py
        title = h1 if len(h1) <= 75 else f"{name} en los libros | Atlas literario"
    description = f"{city_lead(city)} Con la fuente de cada dato."
    if len(description) > 160:
        description = f"{name} en los libros: {city_counts(city)}, con la fuente de cada dato."
    crumbs = [("Inicio", SITE + "/"), ("Atlas literario", ATLAS_URL), (name, None)]
    faq = city_faq(city)
    place = {"@type": "City", "@id": canonical + "#city", "name": name}
    if city.get("coord"):
        place["geo"] = {"@type": "GeoCoordinates", "latitude": city["coord"][0], "longitude": city["coord"][1]}
    if city.get("wikipedia"):
        place["sameAs"] = [city["wikipedia"], f"https://www.wikidata.org/wiki/{city['qid']}"]
    schema = jsonld(canonical, h1, description, atlas.ed["verified"], crumbs, [place])
    heading = (f'<h1>{esc(h1)}</h1><div class="bk-firma"><p>{esc(city_counts(city))}</p>'
               + (f'<p class="atlas-pais">{bandera(city["pais"])}{esc(city["pais"])}</p>' if city.get("pais") else "") + "</div>")
    # Sin libros ambientados allí: las lecturas elegidas de su ficha o, si tampoco, las fotos de sus autores.
    covers = (city["libros"] or chosen_rows(atlas, atlas.pages.get(city["slug"], {}))
              or [{"portada": a["foto"]} for a in city["autores"] if a.get("foto")])
    header = ficha_cabecera(fan(covers), heading, start_box(atlas, city), f"<p>{city_paragraph(city)}</p>")
    visits = visits_list(atlas, city["slug"])
    books = books_block(atlas, city)
    tabs = [(i, t) for i, t, ok in (("atlas-libros", "Libros", books), ("atlas-autores", "Autores", city["autores"]),
                                    ("atlas-sitios", "Lugares", city["lugares"]), ("atlas-visitas", "Visitas", visits), ("atlas-ciudad", "La ciudad", True),
                                    ("atlas-preguntas", "Preguntas", True)) if ok]
    main = (
        '<main id="contenido" tabindex="-1" class="v1-main reading-catalogue bk bk-perfil atlas-ficha" data-family="atlas">'
        + breadcrumb_html([("Inicio", "/"), ("Atlas literario", "/atlas-literario/"), (name, None)])
        + header + ficha_pestanas(tabs)
        + f'<div class="atlas-city" data-pagefind-filter="atlas_entity:destination">'
        + books + authors_block(city) + places_block(city)
        + (ficha_seccion("atlas-visitas", VISITS_TITLE, visits) if visits else "") + city_section(atlas, city, cities) + faq_block(faq) + "</div>"
        + f'<section class="atlas-tail"><p>Datos revisados el <time datetime="{esc(atlas.ed["verified"])}">{esc(fecha_es(atlas.ed["verified"]))}</time>. '
        + 'Si ves un error, escríbenos desde la <a href="/metodologia-editorial/">metodología editorial</a>.</p>'
        + internet_fuera(city) + '<p><a href="/atlas-literario/">← Todas las ciudades</a></p></section></main>'
    )
    return wrap(title, description, canonical, schema, main, css=CSS_CITY)


# ------------------------------------------------------- registro y mapa del sitio


def registry_entries(atlas: Atlas) -> list[dict]:
    out = [{
        "id": "atlas-hub", "url": "/atlas-literario/", "label": "Atlas literario", "shortLabel": "Atlas literario",
        "type": "article", "territory": "recomendaciones", "parentId": "recommendations-hub",
        "hubId": "recommendations-hub", "discoverability": "secondary", "footerEligible": True,
        "audience": ["reader"], "jobs": ["explorar-atlas"], "sourceFile": "atlas-literario/index.html",
    }]
    for slug, page in atlas.pages.items():
        out.append({
            "id": "atlas-" + slug, "url": f"/atlas-literario/{slug}/", "label": page["title"],
            "shortLabel": page["title"].split(":")[0][:40], "type": "article", "territory": "recomendaciones",
            "parentId": "atlas-hub", "hubId": "recommendations-hub", "discoverability": "contextual",
            "audience": ["reader"], "jobs": ["explorar-atlas"], "sourceFile": f"atlas-literario/{slug}/index.html",
        })
    for city in atlas.cities:
        if city["slug"] in atlas.pages:
            continue
        out.append({
            "id": "atlas-" + city["slug"], "url": city_url(city), "label": city_title(city),
            "shortLabel": city_name(city)[:40], "type": "article", "territory": "recomendaciones",
            "parentId": "atlas-hub", "hubId": "recommendations-hub", "discoverability": "contextual",
            "audience": ["reader"], "jobs": ["explorar-atlas"], "sourceFile": f"atlas-literario/{city['slug']}/index.html",
        })
    return out


def sync_registry(root: Path, atlas: Atlas, write: bool) -> bool:
    path = root / "data" / "content-registry.json"
    if not path.is_file():
        return True
    registry = json.loads(path.read_text(encoding="utf-8"))
    have = {e.get("id") for e in registry["entries"]}
    wanted = registry_entries(atlas)
    missing = [e for e in wanted if e["id"] not in have]
    # Ciudades que ya no tienen página (no llegan al mínimo o cambiaron de dirección): fuera del registro.
    wanted_ids = {e["id"] for e in wanted}
    stale = [e for e in registry["entries"] if e.get("parentId") == "atlas-hub" and e.get("id") not in wanted_ids]
    if (missing or stale) and write:
        registry["entries"] = [e for e in registry["entries"] if e not in stale] + missing
        path.write_text(serializar_registro(registry), encoding="utf-8", newline="\n")
    return not (missing or stale)


MAP_START = "<!-- atlas-map:start -->"
MAP_END = "<!-- atlas-map:end -->"


def render_site_map(document: str, atlas: Atlas) -> str:
    start, end = document.find(MAP_START), document.find(MAP_END)
    if start < 0 or end < start:
        raise ValidationError("mapa-del-sitio/index.html sin marcadores atlas-map")
    items = '<li><a href="/atlas-literario/">Atlas literario</a></li>' + "".join(
        f'<li><a href="/atlas-literario/{slug}/">{esc(page["title"])}</a></li>' for slug, page in atlas.pages.items()
    ) + "".join(f'<li><a href="{city_url(c)}">{esc(city_name(c))}</a></li>' for c in atlas.cities if c["slug"] not in atlas.pages)
    return document[: start + len(MAP_START)] + items + document[end:]


# --------------------------------------------------------------------- construcción


def load_atlas(data_path: Path) -> Atlas:
    """El Atlas tal como se publica (catálogo + directorio + capa editorial), validado. Lo usan este
    generador y el del catálogo de libros (enlaces inversos en las fichas de autor)."""
    catalogue = json.loads(data_path.read_text(encoding="utf-8"))
    editorial = json.loads((data_path.parent / "editorial.json").read_text(encoding="utf-8"))
    directory_path = data_path.parent / "directory.json"
    config_path = data_path.parent / "feed-config.json"
    if directory_path.is_file():
        config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
        catalogue = merge_directory(catalogue, json.loads(directory_path.read_text(encoding="utf-8")), config)
    validate(catalogue, editorial)
    atlas = Atlas(catalogue, editorial)
    # Solo las que llegan al mínimo útil tienen página e índice; las demás guardan sus datos en ciudades.json.
    atlas.all_cities = load_cities(data_path)
    atlas.cities = [c for c in atlas.all_cities if c.get("publicada", True)]
    atlas.city_by_slug = {c["slug"]: c for c in atlas.cities}
    visits = data_path.parent / "visitas.json"
    atlas.visits = json.loads(visits.read_text(encoding="utf-8")) if visits.is_file() else {}
    atlas.published = published_books(data_path.parent.parent / "reading-catalogue" / "libros")
    return atlas


def places_for_author(atlas: Atlas, author_name: str) -> list[dict]:
    """Lugares del Atlas vinculados a un autor por una relación aprobada: con él (vida, homenaje) o con
    una obra suya (escenario, inspiración). Solo relaciones verificadas: la navegación es de ida y vuelta,
    pero el significado no se extiende (un lugar de Joyce no lo es de todos sus libros). Cada lugar una vez,
    con el primer motivo en orden de relaciones; sin página propia ni página madre no se enlaza."""
    target = norm(author_name)
    ids = {aid for aid, a in atlas.authors.items() if norm(a["name"]) == target}
    if not ids:
        return []
    out: dict[str, dict] = {}
    for rel in atlas.rels:
        if rel["subject_type"] == "author":
            hit = rel["subject_id"] in ids
        else:
            work = atlas.works.get(rel["subject_id"])
            hit = bool(work) and bool(ids & set(work.get("author_ids", [])))
        place = atlas.places.get(rel["place_id"])
        if not hit or not place or place["id"] in out or rel["relationship_type"] not in RELATION_LABELS:
            continue
        href = atlas.place_page_url(place) or atlas.parent_page(place)
        if not href:
            continue
        dest = atlas.dest.get(place["destination_id"])
        reason = RELATION_LABELS[rel["relationship_type"]]
        if rel["subject_type"] == "work":
            reason += " · " + atlas.subject_name(rel)
        out[place["id"]] = {"name": place["name"], "href": href, "reason": reason,
                            "where": dest["name"] if dest else "", "note": rel.get("evidence_note", "")}
    return sorted(out.values(), key=lambda x: (norm(x["where"]), norm(x["name"])))


def build(data_path: Path, root: Path, check_only: bool) -> tuple[int, bool]:
    atlas = load_atlas(data_path)
    cards = build_cards(atlas)

    hub = render_city_hub(atlas, atlas.cities) if atlas.cities else render_hub(atlas, cards)
    outputs = {"atlas-literario/index.html": inject_shell_auto(hub)}
    for slug in atlas.pages:
        outputs[f"atlas-literario/{slug}/index.html"] = inject_shell_auto(render_entry(atlas, slug))
    new_cities = [c for c in atlas.cities if c["slug"] not in atlas.pages]
    for city in new_cities:
        outputs[f"atlas-literario/{city['slug']}/index.html"] = inject_shell_auto(render_city(atlas, city, atlas.cities))
    map_path = root / "mapa-del-sitio" / "index.html"
    if map_path.is_file():
        outputs["mapa-del-sitio/index.html"] = render_site_map(map_path.read_text(encoding="utf-8"), atlas)
    routes = [{"url": "/atlas-literario/", "kind": "hub"}] + [
        {"url": f"/atlas-literario/{slug}/", "kind": atlas.kind(slug)} for slug in atlas.pages
    ] + [{"url": city_url(c), "kind": "destination"} for c in new_cities]
    outputs["data/atlas-routes-manifest.json"] = json.dumps(
        {"schema_version": 1, "routes": routes}, ensure_ascii=False, indent=2) + "\n"

    drift: list[str] = []
    for rel, content in outputs.items():
        path = root / rel
        if check_only:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                drift.append(rel)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
    if not sync_registry(root, atlas, write=not check_only) and check_only:
        drift.append("data/content-registry.json (faltan entradas del Atlas)")
    atlas_dir = root / "atlas-literario"
    if atlas_dir.is_dir():
        for path in sorted(atlas_dir.rglob("index.html")):
            rel = path.relative_to(root).as_posix()
            if rel not in outputs:
                # Página de ciudad generada que ya no toca (no llega al mínimo útil o cambió de dirección): se borra.
                if not check_only and CITY_PAGE_MARK in path.read_text(encoding="utf-8"):
                    path.unlink()
                    if not any(path.parent.iterdir()):
                        path.parent.rmdir()
                    continue
                drift.append(f"{rel} (sin entrada en el catálogo)")
    if check_only:
        if drift:
            print("FAIL: salida desactualizada: " + ", ".join(drift))
            return len(outputs), False
        print(f"PASS: {len(atlas.cities)} ciudades, {len(atlas.pages)} fichas y hub, salida al día")
        return len(outputs), True
    print(f"GENERATED: índice con {len(atlas.cities)} ciudades + {len(atlas.pages)} ficha(s) + {len(new_cities)} ciudad(es) nuevas")
    return len(outputs), True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        _, ok = build(args.data, args.root, args.check)
    except (OSError, json.JSONDecodeError, ValidationError, KeyError) as exc:
        print(f"FAIL: {exc!r}", file=sys.stderr)
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
