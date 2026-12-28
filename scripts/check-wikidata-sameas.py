#!/usr/bin/env python3
"""Validate every Wikidata sameAs used in tracked HTML against a known-good
table, and optionally cross-check that table against the live Wikidata API.

Why this exists: a real incident (2026-08-20) had wikidata.org/wiki/Q1212
("Montana", the US state) used as if it meant "Literatura juvenil"/
"Fantasia juvenil espanola", Q18219 ("A. J. Buckley", an actor) used as
"Worldbuilding", and Q474504 ("Jan Herzog", a rower) used as "Ficcion
especulativa"/"Narrativa especulativa" — all silently wrong because no
existing checker validated semantic truth against Wikidata, only JSON-LD
syntax. This checker is the corrective control.

Two modes:
  python scripts/check-wikidata-sameas.py         # offline: checks every
      QID found in tracked HTML against KNOWN_GOOD below. Fails if a QID
      appears that isn't in the table (forces a human to verify and add
      it deliberately, rather than silently trusting new QIDs).
  python scripts/check-wikidata-sameas.py --live   # also re-fetches each
      QID's current label/description from the real Wikidata API and
      confirms it still matches KNOWN_GOOD (catches drift, not just typos).
"""
from __future__ import annotations

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)
import argparse
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Each entry: QID -> (expected English label substring, one-line note).
# Verified directly against https://www.wikidata.org/wiki/Special:EntityData
# on 2026-08-20. Add a new QID here ONLY after verifying it yourself against
# the live entity — never by intuition/guessing from the QID number.
KNOWN_GOOD = {
    "Q139678851": ("David Porto Díaz", "the author's own Wikidata item"),
    "Q139927664": ("Noveris", "fictional city in Samuel entre mundos (ES label only)"),
    "Q139915381": ("Samuel entre mundos", "the novel's work item; verified and corrected 2026-09-07 (publication year, stray genre and misattached award fixed)"),
    "Q119429258": ("portal fantasy", "fantasy fiction involving travel between universes"),
    "Q9326077": ("speculative fiction", "umbrella genre"),
    "Q1822655": ("worldbuilding", "practice of constructing an imaginary world"),
}

# QIDs confirmed WRONG for concepts they were previously attached to in this
# repo. Kept here so a future accidental re-introduction is caught loudly
# instead of silently passing as "unknown, needs review".
KNOWN_BAD = {
    "Q1212": "Montana (US state) — was wrongly used for young-adult/Spanish YA fantasy",
    "Q18219": "A. J. Buckley (actor) — was wrongly used for Worldbuilding",
    "Q474504": "Jan Herzog (rower) — was wrongly used for speculative fiction",
    "Q132311": "fantasy (too generic) — was wrongly used as 'epic fantasy'/'portal fantasy' specifically",
}

QID_RE = re.compile(r"wikidata\.org/wiki/(Q\d+)")

# Author pages (recomendaciones/autores/<slug>/) get their QID from
# scripts/enrich-reading-authors.py, which only records one after checking the
# entity is a human (P31=Q5), carries the author's exact name as a label/alias
# and has a writing occupation (P106), refusing ambiguous homonyms. That is the
# same verification this table asks a human to do, so an author QID is accepted
# when it appears only on that author's own page and matches the report.
AUTHOR_REPORT = ROOT / "data" / "reading-authors-wikidata.json"
AUTHOR_VERIFIED = {"escritor", "escritor más conocido"}
# Con sus continuaciones (.../pagina/N/): la ficha de un autor con muchos libros se pagina como la de un sello.
AUTHOR_PAGE_RE = re.compile(r"^recomendaciones/autores/([^/]+)/(?:pagina/\d+/)?index\.html$")


def verified_authors(path=AUTHOR_REPORT):
    """slug -> QID that the enrichment verified (empty if there is no report)."""
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    return {slug: row["qid"] for slug, row in report.items()
            if isinstance(row, dict) and row.get("qid") and row.get("motivo") in AUTHOR_VERIFIED}


def author_verified(qid, locations, authors):
    """True if every reference is on the own page of an author verified with this QID."""
    for path, _line in locations:
        match = AUTHOR_PAGE_RE.match(Path(path).as_posix())
        if not match or authors.get(match.group(1)) != qid:
            return False
    return bool(locations)


# Las fichas de editorial reciben su QID de scripts/editoriales_wikidata.py, que solo lo guarda con nombre exacto Y una
# segunda señal independiente (un ISBN del catálogo con el prefijo de editor de esa entidad, o la misma web oficial).
# Es la verificación que esta tabla pide a una persona, así que un QID de editorial se acepta si solo aparece en la
# página de esa editorial (o sus páginas de continuación) y coincide con data/editoriales-wikidata.json.
PUBLISHER_REPORT = ROOT / "data" / "editoriales-wikidata.json"
# «pais» (editoriales_wikidata.py): candidata única, con el mismo nombre y el país de sus ISBN.
PUBLISHER_VERIFIED = {"isbn", "web", "pais"}
PUBLISHER_PAGE_RE = re.compile(r"^(?:recomendaciones/)?editoriales/([^/]+)/(?:pagina/\d+/)?index\.html$")


def verified_publishers(path=PUBLISHER_REPORT):
    """slug -> QID confirmado por dos señales (vacío si no hay informe)."""
    try:
        report = json.loads(path.read_text(encoding="utf-8"))["editoriales"]
    except (FileNotFoundError, KeyError):
        return {}
    return {slug: row["qid"] for slug, row in report.items()
            if isinstance(row, dict) and row.get("qid") and row.get("confirmado_por") in PUBLISHER_VERIFIED}


def publisher_verified(qid, locations, publishers):
    """True si cada referencia está en la página propia de una editorial confirmada con este QID."""
    for path, _line in locations:
        match = PUBLISHER_PAGE_RE.match(Path(path).as_posix())
        if not match or publishers.get(match.group(1)) != qid:
            return False
    return bool(locations)


# Atlas, películas y reparto (28/12): sus QID salen de los datos que la página usa, y cada página solo puede citar los
# de su propia entrada. Con una regla por familia, una ciudad o una película nueva no obliga a tocar esta tabla.
CITIES = ROOT / "data" / "atlas" / "ciudades.json"
SCREEN = ROOT / "data" / "reading-pantalla.json"
CITY_PAGE_RE = re.compile(r"^atlas-literario/([^/]+)/index\.html$")
SCREEN_PAGE_RE = re.compile(r"^recomendaciones/(?:en-pantalla|actores|directores|musicos)/[^/]+/index\.html$")
ANY_QID_RE = re.compile(r"\bQ\d+\b")


def city_qids(path=CITIES):
    """slug de ciudad -> QID de su propia entrada (ella, sus autores, libros y lugares)."""
    try:
        cities = json.loads(path.read_text(encoding="utf-8"))["ciudades"]
    except (FileNotFoundError, KeyError):
        return {}
    return {c["slug"]: set(ANY_QID_RE.findall(json.dumps(c))) for c in cities}


def screen_qids(path=SCREEN):
    """QID de las obras y adaptaciones traídas de Wikidata."""
    try:
        return set(ANY_QID_RE.findall(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return set()


def unverified_locations(qid, locations, authors, publishers, cities, screen):
    """Referencias que ninguna regla de familia respalda: cada una se juzga por la página en la que está."""
    def ok(location):
        path = Path(location[0]).as_posix()
        city = CITY_PAGE_RE.match(path)
        return (author_verified(qid, [location], authors) or publisher_verified(qid, [location], publishers)
                or bool(city and qid in cities.get(city.group(1), ()))
                or bool(SCREEN_PAGE_RE.match(path) and qid in screen))
    return [x for x in locations if not ok(x)]


def git_tracked_html():
    for rel in arbol_publicado.listar(ROOT, "*.html"):
        yield ROOT / rel


def find_references():
    refs = {}  # qid -> list of (file, line_no)
    for path in git_tracked_html():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        for i, line in enumerate(text.splitlines(), 1):
            for m in QID_RE.finditer(line):
                refs.setdefault(m.group(1), []).append((path.relative_to(ROOT), i))
    return refs


def fetch_live(qids):
    if not qids:
        return {}
    ids = "|".join(sorted(qids))
    url = f"https://www.wikidata.org/w/api.php?action=wbgetentities&ids={ids}&props=labels|descriptions&languages=en&format=json"
    # Wikimedia's API policy rejects requests without a descriptive
    # User-Agent (returns 403 for the urllib default).
    req = urllib.request.Request(
        url, headers={"User-Agent": "davidportodiaz.com-wikidata-checker/1.0 (https://davidportodiaz.com/; contact: davidpd89@gmail.com)"}
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    out = {}
    for qid, ent in data.get("entities", {}).items():
        label = ent.get("labels", {}).get("en", {}).get("value", "")
        desc = ent.get("descriptions", {}).get("en", {}).get("value", "")
        out[qid] = (label, desc)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="Re-fetch each QID from the live Wikidata API")
    args = ap.parse_args()

    refs = find_references()
    authors = verified_authors()
    publishers = verified_publishers()
    cities, screen = city_qids(), screen_qids()
    errors = []

    print(f"Found {len(refs)} distinct Wikidata QID(s) referenced in tracked HTML.\n")
    for qid, locations in sorted(refs.items()):
        where = ", ".join(f"{f}:{n}" for f, n in locations)
        if qid in KNOWN_BAD:
            errors.append(f"{qid} is KNOWN BAD ({KNOWN_BAD[qid]}) — still referenced at {where}")
            continue
        if qid not in KNOWN_GOOD:
            loose = unverified_locations(qid, locations, authors, publishers, cities, screen)
            if not loose:
                print(f"  {qid}: OK (verified by the data of each page) — {where}")
                continue
            where = ", ".join(f"{f}:{n}" for f, n in loose)
            errors.append(f"{qid} is not in KNOWN_GOOD — verify it manually against Wikidata and add it to scripts/check-wikidata-sameas.py, referenced at {where}")
            continue
        label, note = KNOWN_GOOD[qid]
        print(f"  {qid}: OK ({label} — {note}) — {where}")

    if args.live and refs:
        print("\nRe-checking KNOWN_GOOD against the live API...")
        live = fetch_live(set(KNOWN_GOOD) & set(refs))
        for qid, (expected_label, _note) in KNOWN_GOOD.items():
            if qid not in live:
                continue
            live_label, live_desc = live[qid]
            if expected_label.split()[0].lower() not in (live_label or "").lower() and qid != "Q139927664":
                errors.append(f"{qid} label drift: table says {expected_label!r}, live API says {live_label!r} ({live_desc!r})")

    if errors:
        print(f"\nFAILED — {len(errors)} issue(s):")
        for e in errors:
            print(f"- {e}")
        return 1

    print("\nOK — every referenced QID is in the verified table, none are known-bad.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
