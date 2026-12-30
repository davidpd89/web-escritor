"""Autonomous cycle: current main catalogue -> editorial verification -> Telegram.

Run locally with SQLite, or on GitHub Actions with durable remote checkpoints.
No browser or paid provider API. Private runtime files never become public assets.
"""

from __future__ import annotations

import argparse
import copy
from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import re
import sys
import time
import traceback
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import requests

from reading_amazon_market import asin_from_url
from reading_editorial_sources import (
    CachedHTTP,
    ProductHTML,
    SourceError,
    penguin_edition,
)
from reading_generic_source import generic_edition, reviewed_hosts
from reading_intake_core import isbn13, normalize_text
from reading_planeta_source import planeta_edition
from reading_ttl_source import HOST as TTL_HOST, ttl_edition
sys.path.insert(0, str(Path(__file__).resolve().parent))
import canales_comunidad  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_telegram import (
    SEND_AT,
    SEND_UNTIL,
    amazon_url,
    digest_candidate_keys,
    from_reading_catalogue,
    resolve_groups,
    run,
    smoke,
    weekly_key,
)

MAIN = "https://raw.githubusercontent.com/davidpd89/web-escritor/main/data/"

# Sanity ceiling for the project's own data files, not a catalogue-size limit: it guards
# against a corrupt or runaway response, never against the catalogue growing. The catalogue
# grows every night with the ingesta, so a cap near its real size is a time bomb (it broke
# the scheduled publisher the day it crossed 8 MB). Keep it well above the real file; the
# regression test in tests/ fails first in the local gate when the catalogue nears it.
# 1/12/2026: a 900-book batch took the catalogue from 45.5 to 48.6 MB, over 75 % of the old 64 MB
# cap, and the data PR's CI went red on the headroom test (a batch grows it ~3 MB). The ceiling is
# now GitHub's hard limit per file (100 MB): a bigger file cannot be pushed at all, so this cap can
# never be what stops a night. The 75 % headroom test (75 MB, ~9 batches away) is the early warning
# that the catalogue must be split into shards before git itself refuses it.
MAX_MAIN_JSON_BYTES = 100_000_000


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def main_text(name):
    response = requests.get(MAIN + name, timeout=30, allow_redirects=False)
    if response.status_code != 200 or len(response.content) > MAX_MAIN_JSON_BYTES:
        raise ValueError("Main catalogue/configuration unavailable")
    return response.content.decode("utf-8")


def main_catalogue():
    """El catálogo de main troceado (`data/reading-catalogue/`): meta.json dice qué libros hay y en qué trozo."""
    folder = catalogue_store.SHARDS.removeprefix("data/") + "/"
    fetched = {catalogue_store.META: main_text(folder + catalogue_store.META)}
    order = (json.loads(fetched[catalogue_store.META]).get("troceado") or {}).get("orden") or []
    names = sorted({catalogue_store.shard_name(i) for i in order})

    def read(rel):
        if rel not in fetched:
            fetched[rel] = main_text(folder + rel)
        return fetched[rel]

    data = catalogue_store.join(read, names)
    if not isinstance(data, dict):
        raise ValueError("Main JSON is not an object")
    return data


def main_json(name):
    response = requests.get(MAIN + name, timeout=30, allow_redirects=False)
    if response.status_code != 200 or len(response.content) > MAX_MAIN_JSON_BYTES:
        raise ValueError("Main catalogue/configuration unavailable")
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Main JSON is not an object")
    return data


def author_key(name):
    """Author identity without the social handles some publishers append ('Name @user')."""
    return normalize_text(re.sub(r"@[\w.]+", " ", str(name)))


def editorial_product(document, url, book, source, today=None):
    """Accept a unique direct Amazon link on the verified selected edition page."""
    provider = source.get("provider")
    if provider == "penguin" and urlsplit(url).hostname == "www.penguinlibros.com":
        edition = penguin_edition(document, url)
    elif provider == "planeta" and urlsplit(url).hostname == "www.planetadelibros.com":
        edition = planeta_edition(document, url)
    elif provider == "todostuslibros" and urlsplit(url).hostname == TTL_HOST:
        # Books seeded by release date: CEGAL record, no Amazon link on the page.
        edition = ttl_edition(document, url)
    elif provider == "generic":
        edition = generic_edition(source, document, url)
    else:
        raise SourceError("Unsupported editorial provider")
    if (
        isbn13(book.get("isbn13")) != edition["isbn13"]
        or normalize_text(book["titulo"]) != normalize_text(edition["titulo"])
        or {author_key(a) for a in book["autores"]}
        != {author_key(a) for a in edition["autores"]}
    ):
        raise SourceError("Editorial edition identity changed")
    # Never derive an ASIN from ISBN and never follow an Amazon search link.
    parser = ProductHTML()
    parser.feed(document)
    products = {
        asin for a in parser.links if (asin := asin_from_url(urljoin(url, a["url"])))
    }
    published = edition["fecha_publicacion_edicion"]
    date.fromisoformat(published)  # Partial dates fail closed.
    if len(products) == 1:
        return next(iter(products)), published
    if today is not None:
        # Many publishers never link Amazon, and others link several products (print and ebook,
        # or a previous edition): the edition and date are verified here, the product comes from
        # the nightly Amazon check of this same book, and if the page links products it must be
        # one of them.
        asin = catalogue_print_asin(book, today)
        if asin and (not products or asin in products):
            return asin, published
    raise SourceError("No unique direct Amazon product on editorial edition page")


AMAZON_FRESH_DAYS = 2
# Un libro cuya fuente ES su ficha de Amazon ya trae de ella el ASIN y la fecha. Si la carga nocturna falla
# varias noches seguidas (19/11/2026: tres fallos y 105 libros del día descartados, el bot publicó 2), la
# comprobación sigue valiendo unos días: cada noche se relee y una fecha movida se corrige en cuanto vuelve.
AMAZON_SOURCE_FRESH_DAYS = 6
# Con el barrido de precios parado más tiempo (19/11 y 21-25/12/2026: 13 libros sin anunciar y 35 del lunes en camino),
# el libro sale igual, como en la web, pero sin precio: es lo que caduca. Pasado este plazo ya no se anuncia.
AMAZON_SOURCE_MAX_DAYS = 21


def catalogue_print_asin(book, today):
    """The single print product the catalogue re-read on Amazon recently, if any."""
    since = (today - timedelta(days=AMAZON_FRESH_DAYS)).isoformat()
    found = {
        asin
        for offer in book.get("formatos_compra") or []
        if offer.get("formato") in {"tapa-blanda", "tapa-dura"}
        and str(offer.get("fecha_verificacion") or "") >= since
        and (asin := asin_from_url(offer.get("fuente_url") or offer.get("url") or ""))
    }
    return next(iter(found)) if len(found) == 1 else None


def amazon_product(book, url, today):
    """Books found by the Amazon intake: their source IS the product page, re-read every night."""
    asin = asin_from_url(url)
    if not asin:
        raise SourceError("No direct Amazon product in source")
    checked = max(
        str(book.get("precios_amazon_revision") or ""),
        str(book.get("fecha_verificacion") or ""),
    )
    if checked < (today - timedelta(days=AMAZON_SOURCE_MAX_DAYS)).isoformat():
        raise SourceError("Amazon product data not refreshed recently")
    if checked < (today - timedelta(days=AMAZON_SOURCE_FRESH_DAYS)).isoformat():
        book["precio_caducado"] = True
    published = book["fecha_publicacion"]
    date.fromisoformat(published)
    return asin, published


# Failures that a later cycle can fix (network, request budget, robots.txt unreachable, cut response).
# Everything else is a verdict on the edition itself (no single Amazon product, changed identity,
# missing cover...): the book is excluded from today's posts on purpose, which is not an incident.
TRANSIENT_SOURCE_ERRORS = (
    "Presupuesto diario de solicitudes agotado",
    "No se ha podido verificar robots.txt",
    "Respuesta editorial incompleta",
)


def is_transient(exc) -> bool:
    if isinstance(exc, SourceError):
        return str(exc) in TRANSIENT_SOURCE_ERRORS
    return isinstance(exc, OSError)


def verified_snapshot(catalogue, intake, today, fetch):
    result = copy.deepcopy(catalogue)
    report = {"checked": 0, "resolved": 0, "pending": [], "verified": []}
    sources = [s for s in intake["sources"] if s.get("enabled")]
    tag = intake["amazon_partner_tag"]
    window = []
    for book in result["libros"]:
        try:
            published = date.fromisoformat(book.get("fecha_publicacion", ""))
        except (TypeError, ValueError):
            continue
        if book.get("estado") == "publicado" and today - timedelta(
            days=3
        ) <= published <= today + timedelta(days=30):
            window.append((book, published))
    # The per-source request budget is finite: spend it on today's books first,
    # then upcoming dates in order, and only then the recent past (already announced).
    window.sort(key=lambda item: (item[1] < today, abs((item[1] - today).days)))
    for book, published in window:
        # Until checked today, a due book cannot fall back to stale product/date data.
        url = book.get("fuente_publicacion_url", "")
        source = next(
            (s for s in sources if urlsplit(url).hostname in s.get("hosts", [])), None
        )
        try:
            if urlsplit(url).hostname in {"amazon.es", "www.amazon.es"}:
                report["checked"] += 1
                asin, actual_date = amazon_product(book, url, today)
            else:
                if not source:
                    raise SourceError("Edition source not configured")
                report["checked"] += 1
                document = fetch(url, source)
                asin, actual_date = editorial_product(
                    document, url, book, source, today
                )
            book["fecha_publicacion"] = actual_date
            book["url_amazon_afiliada"] = amazon_url(asin, tag)
            report["resolved"] += 1
            report["verified"].append(
                {
                    "id": book["id"],
                    "isbn13": book["isbn13"],
                    "asin": asin,
                    "release_date": actual_date,
                    "source_url": url,
                }
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            book["estado"] = "pendiente_verificacion_telegram"
            report["pending"].append(
                {
                    "id": book["id"],
                    "release_date": published.isoformat(),
                    "reason": str(exc)
                    if isinstance(exc, SourceError)
                    else type(exc).__name__,
                    "transient": is_transient(exc),
                }
            )
    return result, report


MIN_COVER_BYTES = 5000  # Amazon answers a missing cover with a ~1 KB placeholder GIF


def real_cover_url(url, get=requests.get, min_bytes=MIN_COVER_BYTES):
    """True when the URL serves a real image (not a placeholder, not an error page)."""
    try:
        response = get(url, timeout=10, allow_redirects=True)
    except requests.RequestException:
        return False
    kind = response.headers.get("Content-Type", "")
    return (
        response.status_code == 200
        and kind.startswith("image/")
        and "gif" not in kind
        and len(response.content) >= min_bytes
        and decodes_as_image(response.content)
    )


def decodes_as_image(content: bytes) -> bool:
    """Un 200 con Content-Type de imagen puede traer una página de error: solo vale si Pillow la abre."""
    from io import BytesIO

    from PIL import Image

    try:
        with Image.open(BytesIO(content)) as image:
            image.verify()
    except Exception:  # cualquier fallo de decodificación = portada no válida
        return False
    return True


OWN_COVER_MIN_BYTES = 1000  # nuestras portadas (almacén o web) son webp pequeños pero nunca un marcador


def cover_resolver(fixes, get=requests.get, fetch_json=None):
    """Portada con la que sale cada mensaje, comprobada antes de enviarlo.

    1. Si el libro lleva nuestra tipográfica, busca la real (imagen de Amazon de ese ASIN, Open Library y
       Google Books por ISBN). Si existe, sale esa y se informa como «fallo nuestro».
    2. La URL de la portada del catálogo tiene que servir una imagen de verdad. Si da 404 o una página
       (27/11: almacén externo sin manifiesto → ruta del sitio inexistente), se busca otra y se marca
       `caida`, lo que deja el ciclo en needs_attention: nunca más se publica sin portada sin que se vea.
    Devuelve la URL que funciona o None si no hay ninguna (el mensaje sale en texto y queda avisado)."""
    from reading_amazon_market import fallback_cover_urls

    if fetch_json is None:
        def fetch_json(url):
            return get(url, timeout=10).json()

    memo = {}

    def search(book):
        candidates = []
        if re.fullmatch(r"[0-9]{9}[0-9X]", book.get("asin", "")):
            candidates.append(
                ("Amazon", f"https://images-na.ssl-images-amazon.com/images/P/{book['asin']}.01.LZZZZZZZ.jpg")
            )
        try:
            candidates += fallback_cover_urls({"isbn13": book.get("isbn13")}, fetch_json)
        except Exception:  # noqa: BLE001 - buscar alternativa nunca debe impedir el envío
            pass
        return next(((name, url) for name, url in candidates if real_cover_url(url, get)), None)

    def resolve(book):
        key = book.get("id") or book["asin"]
        if key in memo:
            return memo[key]
        own = book.get("cover_url")
        if book.get("generated_cover"):
            found = search(book)
            fixes.append(
                {
                    "id": book.get("id"),
                    "title": book.get("title"),
                    "source": found[0] if found else None,
                    "verdict": "fallo nuestro: había portada real" if found else "sin portada real: tipográfica",
                }
            )
            if found:
                memo[key] = found[1]
                return memo[key]
        if not own or real_cover_url(own, get, OWN_COVER_MIN_BYTES):
            memo[key] = own
            return own
        found = None if book.get("generated_cover") else search(book)
        fixes.append(
            {
                "id": book.get("id"),
                "title": book.get("title"),
                "source": found[0] if found else None,
                "verdict": "portada caída: sustituida" if found else "portada caída: sale sin portada",
                "caida": True,
                "url": own,
            }
        )
        memo[key] = found[1] if found else None
        return memo[key]

    return resolve


def seconds_until_send(now: datetime, max_wait: int = 3 * 3600) -> float:
    """Segundos hasta SEND_AT (hoy, hora de Madrid); 0 si ya pasó o si falta más de max_wait."""
    target = now.replace(hour=SEND_AT.hour, minute=SEND_AT.minute, second=0, microsecond=0)
    delta = (target - now).total_seconds()
    return delta if 0 < delta <= max_wait else 0


def kindle_cycle(root: Path, seleccion: str, live=False, github_state=False):
    """Publica la selección de hoy (telegram_kindle.py) en los canales de Kindle y audiolibros. Va aparte del ciclo de
    las 11:30: ni lo espera ni puede estropearlo, y comparte su historial para no repetir un libro."""
    root = root.resolve()
    today = datetime.now(ZoneInfo("Europe/Madrid")).date()
    comunidades = main_json("communities.json")
    groups = {g["id"]: g for g in comunidades.get("groups", []) if isinstance(g, dict) and g.get("id")}
    config = json.loads((root / "channels.json").read_text(encoding="utf-8"))
    channels = [c for c in resolve_groups(config["channels"], groups) if c.get("formato") in canales_comunidad.FORMATOS]
    if not channels:
        raise ValueError("No Kindle or audiobook channel configured")
    tag = main_json("reading-intake-config.json")["amazon_partner_tag"]
    catalog = {"demo": config.get("demo", False), "channels": channels, "books": [],
               "kindle": canales_comunidad.leer_kindle(seleccion, today, tag),
               "audiolibros": canales_comunidad.leer_audiolibros(seleccion, today, tag)}
    catalog["digests"] = digest_candidate_keys(catalog, today)
    store = None
    if live:
        os.environ["READING_TELEGRAM_BOT_TOKEN"] = (root / "bot-token.txt").read_text(encoding="utf-8").strip()
        if github_state:
            from reading_telegram_state import remote_state

            store = remote_state("daily")
    db_path = root / "deliveries.db"
    if store:
        store.restore(db_path, catalog)
    deliveries = run(catalog, today, db_path, live, tag, checkpoint=store.checkpoint if store else None)
    attention = any(r["status"].split(":")[0] in {"uncertain", "rejected", "retry"} for r in deliveries)
    report = {"at": datetime.now(ZoneInfo("Europe/Madrid")).isoformat(), "live": live, "kind": "kindle",
              "status": "needs_attention" if attention else "ok", "deliveries": deliveries}
    atomic_json(root / "last-run.json", report)
    return report


REINTENTOS = 2
ESPERA_REINTENTO_MAX = 900


def con_reintentos(enviar, dormir=time.sleep, reloj=time.time):
    """Repite el envío cuando algún destino quedó en `retry:` (corte de red o límite de ritmo), sin salir del ciclo.

    30/12 (run 52730477282): un corte de red paró un canal a mitad y su resto del día quedaba para los arranques de
    rescate, que GitHub puede retrasar hasta después de las 15:00 (cerrados). `run` no repite lo ya enviado."""
    finales = {(r.get("chat_id"), r.get("asin")): r for r in enviar()}
    for _ in range(REINTENTOS):
        plazos = [int(r["status"].rsplit(":", 1)[1]) for r in finales.values()
                  if r["status"].startswith(("retry:", "skipped:retry:"))]
        if not plazos:
            break
        espera = max(plazos) - reloj()
        if espera > ESPERA_REINTENTO_MAX:
            break  # límite largo: lo recoge un arranque de rescate, no se ocupa el runner
        dormir(max(0, espera) + 1)
        for r in enviar():
            clave = (r.get("chat_id"), r.get("asin"))
            # Lo que ya acabó en esta ejecución vuelve como `skipped:…`: vale el resultado original.
            if clave in finales and r["status"].startswith("skipped:") and "retry:" not in finales[clave]["status"]:
                continue
            finales[clave] = r
    return list(finales.values())


def cycle(root: Path, live=False, github_state=False, test_asin=None, wait=False, scheduled=False):
    root = root.resolve()
    now = datetime.now(ZoneInfo("Europe/Madrid"))
    if wait and not test_asin:
        # GitHub retrasa los crons de forma impredecible: se lanza antes y el ciclo espera a las 11:30 exactas.
        pause = seconds_until_send(now)
        if pause:
            time.sleep(pause)
            now = datetime.now(ZoneInfo("Europe/Madrid"))
    closed = scheduled and not test_asin and now.time() >= SEND_UNTIL
    if closed or (not test_asin and now.time() < SEND_AT):
        # Fuera de la ventana 11:30-15:00 los arranques programados no hacen nada: antes de las 11:30 esperan;
        # despues de las 15:00 (cron retrasado por GitHub) se cierran. Un dispatch manual si puede recuperar el dia.
        report = {"at": now.isoformat(), "live": live, "status": "closed" if closed else "waiting", "deliveries": []}
        atomic_json(root / "last-run.json", report)
        return report
    # The scheduler serializes cycles, in addition to SQLite delivery claims.
    catalogue = main_catalogue()
    intake = main_json("reading-intake-config.json")
    today = datetime.now(ZoneInfo("Europe/Madrid")).date()
    clients = {}

    def fetch(url, source):
        sid = source["id"]
        if sid not in clients:
            provider = source.get("provider")
            if provider == "penguin":
                hosts = ("www.penguinlibros.com",)
            elif provider == "planeta":
                hosts = ("www.planetadelibros.com",)
            elif provider == "todostuslibros":
                hosts = (TTL_HOST,)
            else:
                hosts, _ = reviewed_hosts(source)
            clients[sid] = CachedHTTP(
                root / "editorial-cache" / sid, hosts, budget=50, delay=1.5
            )
        return clients[sid].get(url, ttl=3600).decode("utf-8")

    snapshot, verification = verified_snapshot(catalogue, intake, today, fetch)
    atomic_json(root / "catalogue.json", snapshot)
    atomic_json(
        root / "editorial-verification.json",
        {"date": today.isoformat(), **verification},
    )
    comunidades = main_json("communities.json")
    groups = {
        g["id"]: g
        for g in comunidades.get("groups", [])
        if isinstance(g, dict) and g.get("id")
    }
    # El manifiesto del almacén de portadas viaja con el catálogo de la misma versión de main: el publicador
    # corre con un checkout que solo trae scripts/, y sin él las portadas del almacén salían como rutas del
    # sitio que dan 404 (Telegram y Discord sin portada, 27/11).
    atomic_json(root / "covers" / "data" / "reading-covers-store.json", main_json("reading-covers-store.json"))
    catalog = from_reading_catalogue(
        root / "catalogue.json", root / "channels.json", groups, cover_root=root / "covers",
        rutas=main_json("reading-amazon-rutas.json"), today=today,
        comunidades=comunidades, veredictos=main_json("reading-classification-verdicts.json"),
        opiniones=main_json("reading-classification-gpt.json"),
    )
    catalog["digests"] = digest_candidate_keys(catalog, today)
    cover_fixes = []
    store = None
    if live:
        # This private token file never enters command arguments, reports or Git.
        os.environ["READING_TELEGRAM_BOT_TOKEN"] = (
            (root / "bot-token.txt").read_text(encoding="utf-8").strip()
        )
        if github_state:
            from reading_telegram_state import remote_state

            store = remote_state("smoke" if test_asin else "daily")
    db_path = root / ("smoke.db" if test_asin else "deliveries.db")
    if store:
        store.restore(db_path, catalog)
    checkpoint = store.checkpoint if store else None
    if test_asin:
        deliveries = smoke(catalog, test_asin, db_path, live, checkpoint=checkpoint)
    else:
        resolver = cover_resolver(cover_fixes) if live else None
        enviar = lambda: run(  # noqa: E731
            catalog,
            today,
            db_path,
            live,
            checkpoint=checkpoint,
            now=now,
            cover_resolver=resolver,
        )
        deliveries = con_reintentos(enviar) if live else enviar()
    # Ambiguous or rejected deliveries alert in the cycle where they happen; afterwards they are
    # 'skipped:*' (already reported, never resent) and must not keep every cycle of the day red.
    attention = any(
        r["status"] in {"uncertain", "rejected", "skipped:sending"}
        or r["status"].startswith(("uncertain:", "retry:", "skipped:retry:"))
        for r in deliveries
    ) or any(f.get("caida") for f in cover_fixes)
    report = {
        "at": datetime.now(ZoneInfo("Europe/Madrid")).isoformat(),
        "live": live,
        "status": "needs_attention"
        if attention
        or any(
            p["release_date"] == today.isoformat() and p.get("transient", True)
            for p in verification["pending"]
        )
        else "ok",
        "eligible": len(catalog["books"]),
        "verification": verification,
        "deliveries": deliveries,
        "cover_fixes": cover_fixes,
        "notas_canal": catalog.get("notas_canal") or [],
    }
    atomic_json(root / "last-run.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--send", action="store_true")
    parser.add_argument("--github-state", action="store_true")
    parser.add_argument("--test-asin")
    parser.add_argument("--wait-until-send", action="store_true")
    parser.add_argument("--scheduled", action="store_true", help="Arranque de cron: no envía pasada SEND_UNTIL")
    parser.add_argument("--kindle", help="Selección de Kindle de hoy (JSON de telegram_kindle.py): solo publica eso")
    args = parser.parse_args()
    try:
        report = kindle_cycle(args.root, args.kindle, args.send, args.github_state) if args.kindle else cycle(args.root, args.send, args.github_state, args.test_asin, args.wait_until_send, args.scheduled)
        if report["status"] == "needs_attention":
            return 2
        return 0
    except Exception as exc:
        # Do not serialize requests exceptions or secrets, including in failure paths: only the type and
        # where it happened (file:line function), never the message. 09/11 the run died after 6 min with
        # no trace at all.
        where = [
            f"{Path(f.filename).name}:{f.lineno} {f.name}"
            for f in traceback.extract_tb(exc.__traceback__)
        ][-6:]
        print(f"Telegram cycle failed: {type(exc).__name__} at " + " <- ".join(reversed(where)), file=sys.stderr)
        atomic_json(
            args.root / "last-run.json",
            {
                "status": "failed",
                "error_type": type(exc).__name__,
                "where": where,
                "at": datetime.now(ZoneInfo("Europe/Madrid")).isoformat(),
            },
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
