"""Daily release channel with verified covers and persistent delivery state."""

from __future__ import annotations

import argparse
from contextlib import closing
from datetime import date, datetime, time as dtime, timedelta
from html import escape, unescape
import math
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo

import requests
from reading_amazon_market import asin_from_url, generated_cover

import reading_cover_store as cover_store
from reading_taxonomy import REVIEWED_CATEGORY_EXCLUSIONS, load_verdicts
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_catalogue_store as catalogue_store  # noqa: E402
import reading_autopublicado  # noqa: E402
from portada_provisional import en_la_web  # noqa: E402
import canales_comunidad  # noqa: E402
from mercado_edicion import en_espana  # noqa: E402


def cover_url(book: dict, cover_root: Path | None = None) -> str | None:
    """Portada publicada en la web. La tipográfica propia vale siempre (la hacemos nosotros con el título
    y el autor de esa edición); una cubierta de fuera solo si se verificó que es de esa edición.

    `cover_root` es la carpeta que contiene `data/reading-covers-store.json`. Sin ese manifiesto el almacén
    parece vacío y la URL sale como ruta del sitio, que da 404 para las portadas del almacén (27/11: Telegram
    y Discord salieron sin portada porque el publicador corre con un checkout que solo tiene scripts/)."""
    path = book.get("portada_local", "")
    if (
        (book.get("portada_edicion_verificada") is True or generated_cover(book))
        and isinstance(path, str)
        and re.fullmatch(
            r"/assets/reading-covers/[a-zA-Z0-9_-]+\.(?:webp|jpg|jpeg|png)", path
        )
    ):
        return cover_store.public_url(
            path, cover_root or cover_store.ROOT, site="https://davidportodiaz.com"
        )
    return None


def price_cents(book: dict) -> int:
    """Precio en céntimos: el de Amazon del formato impreso si está verificado; si no, el PVP."""
    for fmt in book.get("formatos_compra") or []:
        if fmt.get("formato") in ("tapa-blanda", "tapa-dura", "bolsillo") and isinstance(
            fmt.get("precio_centimos"), int
        ):
            return fmt["precio_centimos"]
    pvp = str(book.get("pvp_centimos") or "")
    return int(pvp) if pvp.isdigit() else 0


def euros(cents: int) -> str:
    return f"{cents // 100},{cents % 100:02d} €"


def amazon_url(asin: str, tag: str = "") -> str:
    if not re.fullmatch(r"[A-Z0-9]{10}", asin):
        raise ValueError("ASIN must contain exactly 10 uppercase letters/digits")
    # Sin etiqueta no se cobra: si no llega ninguna, la general.
    return f"https://www.amazon.es/dp/{asin}?" + urlencode({"tag": tag or "davidporto-21"})


CHANNEL_MODES = {"books", "digest"}
CHANNEL_PERIODS = {"daily", "weekly"}


def edition_note(book: dict) -> str:
    """Descripción de respaldo cuando aún no hay sinopsis: la ficha de la edición de la web (formato,
    páginas, cómo la clasifica la editorial) sin repetir título, autor ni fecha, que ya van en el mensaje."""
    text = str(book.get("descripcion_breve") or "").strip()
    lead = f"{book.get('titulo', '')}, de {', '.join(book.get('autores') or [])}. "
    if text.startswith(lead):
        text = text[len(lead):]
    text = re.sub(r"\s*Publicación editorial: (?:[\d-]+|\d{1,2} de [a-z]+ de \d{4})\.?$", "", text)
    return text[:1].upper() + text[1:]


def resolve_groups(channels: list[dict], groups: dict | None) -> list[dict]:
    """Un canal privado puede nombrar un grupo público de data/communities.json («group»): de ahí salen
    sus categorías y su nombre, así el reparto por género se revisa en el repositorio y el JSON privado
    solo guarda destinos."""
    resolved = []
    for channel in channels:
        channel = dict(channel)
        destination = channel.get("chat_id")
        if type(destination) not in (str, int) or not str(destination).strip():
            raise ValueError("Missing channel configuration")
        channel["chat_id"] = str(destination).strip()
        if channel.get("group"):
            group = (groups or {}).get(channel["group"])
            if group is None:
                raise ValueError("Channel names an unknown community group")
            if group.get("platform") == "discord":
                resolved.append(channel)
                continue  # Discord entries on the web describe several destinations.
            channel["categories"] = list(group.get("categories", []))
            channel["rutas"] = list(group.get("rutas", []))
            if group.get("formato"):
                if group["formato"] not in canales_comunidad.FORMATOS:
                    raise ValueError("Unknown channel format")
                channel["formato"] = group["formato"]
                channel["mode"] = "books"
            elif channel["categories"]:
                channel.setdefault("label", group.get("name", ""))
            elif channel["group"] in {"todos", "novedades", "proximos"}:
                channel["mode"] = "books" if channel["group"] == "novedades" else "digest"
                channel["period"] = "weekly" if channel["group"] == "proximos" else "daily"
                if channel["period"] == "weekly":
                    channel["weekday"] = 0
        resolved.append(channel)
    return resolved


def from_reading_catalogue(
    path: Path, channels_path: Path, groups: dict | None = None, cover_root: Path | None = None, links: dict | None = None,
    rutas: dict | None = None, today: date | None = None, comunidades: dict | None = None,
    veredictos: dict | None = None, opiniones: dict | None = None,
) -> dict:
    """Adapt the existing catalogue, preserving reviewed Amazon destinations. `links`: {book id: Amazon URL} for
    editions without one (only the labelled preview uses it). `rutas`: data/reading-amazon-rutas.json; con él, cada
    libro lleva las categorías que enseña la web y su canal sale de ellas. `today` activa los avisos.
    `veredictos`: data/reading-classification-verdicts.json (por defecto, el del propio árbol si está).
    `opiniones`: data/reading-classification-gpt.json, igual."""
    veredictos = load_verdicts() if veredictos is None else veredictos
    source = catalogue_store.load(path)
    config = json.loads(channels_path.read_text(encoding="utf-8"))
    if config.get("enabled") is not True:
        raise ValueError("Telegram configuration is disabled")
    channels = resolve_groups(config["channels"], groups)
    if not channels or len({c["chat_id"] for c in channels}) != len(channels):
        raise ValueError("Unique channel destinations required")
    for channel in channels:
        if channel.get("platform") == "discord":
            # The webhook URL is the credential: it lives only inside the private channels JSON.
            if not channel["chat_id"] or not DISCORD_WEBHOOK.fullmatch(
                channel.get("webhook", "")
            ):
                raise ValueError("Missing channel configuration")
        elif not channel["chat_id"] or not channel["token_env"]:
            raise ValueError("Missing channel configuration")
        if channel.get("mode", "books") not in CHANNEL_MODES or channel.get(
            "period", "daily"
        ) not in CHANNEL_PERIODS:
            raise ValueError("Unknown channel mode or period")
        if channel.get("period") == "weekly" and channel.get("mode") != "digest":
            raise ValueError("Weekly channels send one digest")
    categories = {}
    genre_names = {
        c["id"]: c["nombre"]
        for c in source.get("categorias", [])
        if c.get("tipo") == "genero" and c.get("activa", True)
    }
    for relation in source["libro_categorias"]:
        categories.setdefault(relation["libro_id"], []).append(relation["categoria_id"])
    # El género escrito en cada mensaje es el de su canal: se decide con los grupos de la web, no con los destinos.
    tematicos = [g for g in (groups or {}).values() if g.get("rutas") and g.get("platform", "telegram") == "telegram"]
    web = canales_comunidad.rutas_por_libro(rutas, source["libros"], source["libro_categorias"], veredictos, opiniones) if rutas else {}
    books, pending, seen = [], [], set()
    for book in source["libros"]:
        published = book.get("fecha_publicacion", "")
        url = book.get("url_amazon_afiliada") or (links or {}).get(book.get("id"), "")
        asin = asin_from_url(url)
        try:
            exact = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", published))
            if exact:
                date.fromisoformat(published)
        except (ValueError, TypeError):
            exact = False
        if (
            not en_la_web(book)  # sin portada real no hay ficha en la web
            or (book.get("isbn13") and not en_espana(book))  # el aviso dice «en España»
            or not exact
            or not asin
            or not book.get("fuente_publicacion_url")
            or not book.get("titulo")
            or canales_comunidad.TITULO_PROVISIONAL.fullmatch(book["titulo"].strip())
            or not book.get("autores")
        ):
            pending.append(book.get("id"))
            continue
        if asin in seen:
            raise ValueError("Duplicate product edition in source catalogue")
        seen.add(asin)
        excluded = set(book.get("categorias_excluidas") or [])
        excluded.update(REVIEWED_CATEGORY_EXCLUSIONS.get(str(book.get("isbn13") or ""), ()))
        assigned = [category for category in categories.get(book["id"], []) if category not in excluded]
        # El público manda sobre el género: un libro infantil se anuncia como infantil aunque lleve otro género.
        assigned.sort(key=lambda category: category != "infantil")
        books.append(
            {
                "asin": asin,
                "title": book["titulo"],
                "author": ", ".join(book["autores"]),
                "release_date": published,
                "isbn13": str(book.get("isbn13") or ""),
                "categories": assigned,
                "rutas": web.get(book["id"], []),
                "veredicto": veredictos.get(book["id"]),
                "genre_id": next((c for c in assigned if c in genre_names), ""),
                "genres": list(
                    dict.fromkeys(
                        genre_names[c]
                        for c in assigned
                        if c in genre_names
                    )
                ),
                "source_url": book["fuente_publicacion_url"],
                "amazon_url": url,
                "cover_url": cover_url(book, cover_root),
                "generated_cover": bool(generated_cover(book)),
                "publisher": reading_autopublicado.editorial_visible(book),
                "price_cents": 0 if book.get("precio_caducado") else price_cents(book),
                "pages": int(book["numero_paginas"]) if str(book.get("numero_paginas") or "").isdigit() else 0,
                "synopsis": str(book.get("sinopsis_breve") or "")
                or edition_note(book),
                "web_url": f"https://davidportodiaz.com/recomendaciones/libros/{book['slug']}/"
                if re.fullmatch(r"[a-z0-9-]+", str(book.get("slug") or ""))
                else "",
            }
        )
    return {
        "demo": config.get("demo", False),
        "channels": channels,
        "books": [canales_comunidad.con_genero_web(b, rutas, tematicos, genre_names) for b in books] if rutas else books,
        "pending": pending,
        "anuncios": canales_comunidad.anuncios(comunidades or {}, today) if today else [],
        # Lo que hoy sale en un canal distinto del que le toca por Amazon: se anota en el resumen del envío.
        "notas_canal": [n for b in books if today and rutas and b["release_date"] == today.isoformat()
                        and (n := canales_comunidad.nota_de(b, tematicos))],
    }


# Amazon.es acepta varios ISBN en el filtro p_66 separados por «|» (probado con 60: devuelve sus ediciones).
# Con más libros el resumen lleva varios enlaces, uno por cada bloque de 60.
DIGEST_MAX_ISBNS = 60
DIGEST_MAX_TITLES = 40
DIGEST_MAX_CHARS = 3400  # por mensaje: Telegram admite 4096 y el HTML de los enlaces no cuenta como texto visible
SEND_AT = dtime(11, 30)  # Hora de Madrid a la que salen todos los envíos del día.
# Fin de la ventana para los arranques programados: GitHub retrasa los crons de rescate horas (20/11: salieron
# a las 22:05 y publicaron 16 mensajes). Pasada esta hora solo envía un lanzamiento manual.
SEND_UNTIL = dtime(15, 0)
WEEK_DAYS = 7
WEEKDAYS = "lunes martes miércoles jueves viernes sábado domingo".split()
MONTHS = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()


def human_date(day: str, year: bool = False) -> str:
    d = date.fromisoformat(day)
    return f"{d.day} de {MONTHS[d.month - 1]}" + (f" de {d.year}" if year else "")


def isbn_search_url(isbns: list[str], tag: str = "") -> str:
    query = {"i": "stripbooks", "rh": "p_66:" + "|".join(isbns[:DIGEST_MAX_ISBNS])}
    if tag:
        query["tag"] = tag
    return "https://www.amazon.es/s?" + urlencode(query, safe="|:")


# Etiquetas de cada mensaje, arriba y fuera de la línea del enlace de Amazon. Telegram vuelve
# clicable (y buscable) cualquier #palabra sin espacios; #publicidad deja claro que hay enlace de afiliado.
HASHTAGS_NOVEDAD = "#Novedades #publicidad"
# Las etiquetas de la semana van solo en el mensaje de cabecera (las de búsqueda) y no se repiten en cada día.
HASHTAGS_PROXIMOS = "#ProximosLanzamientos #NovedadesLibros #LibrosNuevos #Libros #Lectura #publicidad"
WEEK_RULE = "━━━━━━━━━━━━━━━━━━"
DIGEST_HEADS = (
    "📚 <b>Aquí tienes las publicaciones del día",
    "🗓️ <b>Próximos lanzamientos del",
    "🗓️ <b>PRÓXIMOS LANZAMIENTOS",
    "📅 <b>",
)


def is_digest_text(text: str) -> bool:
    """El resumen empieza por su línea de etiquetas y después por su titular."""
    return any(line.startswith(DIGEST_HEADS) for line in text.split("\n", 3)[:3])


def digest_key(day: str, seed: str = "") -> str:
    """Sin `seed`, la clave histórica del resumen del día; con ella, la de una tanda (digest2)."""
    return f"digest2-{day}-{seed}" if seed else f"digest-{day}"


def member_key(day: str, asin: str) -> str:
    """Fila de entrega que recuerda que el libro ya salió en un resumen del día en ese canal."""
    return f"in-{day}-{asin}"


def weekly_key(monday: str, day: str = "") -> str:
    """Sin `day`, la cabecera de la semana; con él, el mensaje de ese día."""
    return f"weekly-{monday}-{day}" if day else f"weekly-{monday}"


def tag_from_books(books: list[dict]) -> str:
    return next(
        (
            found[0]
            for b in books
            if (found := parse_qs(urlsplit(b.get("amazon_url", "")).query).get("tag"))
        ),
        "",
    )


OTHER_GENRE = "Otros libros"
# Un emoji distinto por género para reconocerlo de un vistazo al desplazarse por el canal.
GENRE_EMOJI = {
    "fantasia": "🐉", "fantasia-juvenil": "🧙", "fantasia-oscura": "🌑", "romantasy": "💞", "romance": "💘",
    "terror": "👻", "novela-historica": "🏰", "misterio-y-thriller": "🕵️", "narrativa": "📖",
    "aventuras": "🧭", "biografias-y-memorias": "🪪", "desarrollo-personal": "🌱", "familia-y-crianza": "👨‍👩‍👧",
    "cocina": "🍳", "nutricion-y-bienestar": "🥗", "ciencia-ficcion": "🚀", "poesia": "🪶", "humor": "😂",
    "historia": "🏛️", "ensayo": "🧠", "comic-y-novela-grafica": "🦸", "infantil": "🧸",
    "divulgacion-cientifica": "🔬", "filosofia": "🤔", "narrativa-juvenil": "🎒", "relatos": "✒️",
    "psicologia": "🧩", "guias-y-referencia": "📘", "ocio-y-aficiones": "🎲", "economia-y-empresa": "💼",
    "politica-y-actualidad": "🗳️", "religion-y-espiritualidad": "🕊️", "viajes": "✈️", "arte-y-diseno": "🎨",
    "derecho": "⚖️", "teatro": "🎭", "manuales-y-formacion": "📘", "clasicos": "📜",
}


def genre_name(book: dict) -> str:
    genres = book.get("genres") or []
    return genres[0] if genres else OTHER_GENRE


def genre_emoji(book: dict) -> str:
    genre = book.get("genre_id", "")
    return GENRE_EMOJI.get(genre) or canales_comunidad.emoji(genre) or "📖"


def _sort_text(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def sort_by_genre(books: list[dict]) -> list[dict]:
    """Por género (orden alfabético estable, «Otros libros» al final) y título dentro de cada uno."""
    return sorted(
        books,
        key=lambda b: (genre_name(b) == OTHER_GENRE, _sort_text(genre_name(b)), _sort_text(b["title"])),
    )


def genre_runs(books: list[dict]) -> list[list[dict]]:
    runs, current = [], None
    for book in sort_by_genre(books):
        if genre_name(book) != current:
            current = genre_name(book)
            runs.append([])
        runs[-1].append(book)
    return runs


def genre_banner(book: dict, count: int) -> str:
    """Cartel que abre la tanda de un género en el canal de novedades: flechas y rayas arriba y abajo y el
    nombre en mayúsculas, para que al desplazarse no pase por otra ficha más (sin hashtags: nadie los busca)."""
    plural = "novedad" if count == 1 else "novedades"
    emoji = genre_emoji(book)
    rule = "⬇️ ━━━━━━━━━━━━ ⬇️"
    return (
        f"{rule}\n{emoji} <b>{escape(genre_name(book).upper())}</b> {emoji}\n"
        f"{count} {plural}\n{rule}"
    )


def genre_banners(books: list[dict], day: str) -> list[dict]:
    """Los libros de un canal ordenados por género con un mensaje separador delante de cada género.

    La clave del separador es solo día + género: si el ciclo se reanuda a mitad de una tanda (un libro en
    reintento, uno que entra tarde) no se repite el separador, y la ficha lleva igualmente su emoji y género."""
    if not any(b.get("genres") for b in books):
        return list(books)  # sin ningún género conocido no hay nada que separar
    jobs = []
    for run_books in genre_runs(books):
        first = run_books[0]
        jobs.append(
            {
                "asin": f"sep-{day}-{first.get('genre_id') or 'otros'}",
                "separator": True,
                "text": genre_banner(first, len(run_books)),
                "release_date": day,
            }
        )
        jobs += run_books
    return jobs


def genre_header(book: dict, count: int) -> str:
    return f"\n{genre_emoji(book)} <b>{escape(genre_name(book))}</b> · {count}"


def genre_hashtag(name: str) -> str:
    """#Fantasia, #CienciaFiccion…: sin tildes ni espacios, que es como se buscan en Telegram."""
    words = re.sub(r"[^a-z0-9 ]", " ", _sort_text(name)).split()
    return "#" + "".join(w.capitalize() for w in words) if words else ""


def week_header(books: list[dict], days: list[str], monday: str, start: str, until: str) -> dict:
    """Primer mensaje de la semana: un corte visible respecto a lo anterior, el rango de fechas, cuántos libros
    hay y las etiquetas de búsqueda. Sin títulos: cada día llega en su propio mensaje."""
    genres = []
    for b in sort_by_genre(books):
        tag = genre_hashtag(genre_name(b)) if b.get("genres") else ""
        if tag and tag not in genres:
            genres.append(tag)
    count = f"{len(books)} libro" + ("s" if len(books) != 1 else "")
    span = f"{human_date(start)} → {human_date(until)}"
    lines = [
        WEEK_RULE,
        "🗓️✨🗓️✨🗓️",
        "🗓️ <b>PRÓXIMOS LANZAMIENTOS</b>",
        f"📆 <b>{span}</b>",
        WEEK_RULE,
        f"📚 {count} en {len(days)} {'día' if len(days) == 1 else 'días'}",
        "👇 Un mensaje por día, ordenado por género",
        "",
        " ".join([HASHTAGS_PROXIMOS] + genres[:8]),
    ]
    text = chr(10).join(lines)
    return {"asin": weekly_key(monday), "digest": True, "text": text, "release_date": monday, "members": []}


def week_day_message(books: list[dict], day: str, monday: str, tag: str) -> dict:
    """Un mensaje por fecha: el día arriba una sola vez y los libros agrupados por género, con el título en
    mayúsculas. Si no caben todos, entra primero un libro de cada género (de uno en uno, por rondas) para que
    ningún género se quede a cero mientras otro ocupa diez huecos; lo que sobra se omite sin avisar."""
    d = date.fromisoformat(day)
    count = f"{len(books)} libro" + ("s" if len(books) != 1 else "")
    lines = [WEEK_RULE, f"📅 <b>{WEEKDAYS[d.weekday()].upper()} {human_date(day).upper()}</b> · {count}", WEEK_RULE]
    rows = {}
    for b in books:
        url = b.get("amazon_url") or (amazon_url(b["asin"], tag) if b.get("asin") else "")
        title = f"<b>{escape(shorten(b['title'], 140).upper())}</b>"
        if url:
            title = f'<a href="{escape(url, quote=True)}">{title}</a>'
        rows.setdefault(genre_name(b), []).append((b, f"📖 {title} — {escape(shorten(b['author'], 100))}"))
    order = list(rows)  # `books` llega ya ordenado por género
    size, titles, taken = sum(len(x) + 1 for x in lines), 0, {g: 0 for g in order}
    full = False
    for rnd in range(max(len(v) for v in rows.values())):
        for g in order:
            if full or rnd >= len(rows[g]):
                continue
            line = rows[g][rnd][1]
            need = len(line) + 1 + (len(genre_header(rows[g][0][0], 0)) + 1 if taken[g] == 0 else 0)
            if titles >= DIGEST_MAX_TITLES or size + need > DIGEST_MAX_CHARS:
                full = True  # el mensaje se acaba aquí: no se sigue rellenando con libros más cortos
                continue
            taken[g] += 1
            titles += 1
            size += need
    for g in order:
        if taken[g]:
            lines.append(genre_header(rows[g][0][0], taken[g]))
            lines += [line for _, line in rows[g][: taken[g]]]
    return {
        "asin": weekly_key(monday, day), "digest": True, "text": chr(10).join(lines),
        "release_date": monday, "members": [],
    }


def weekly_messages(books: list[dict], day: str, tag: str, start: str, until: str) -> list[dict]:
    """Próximos lanzamientos: un mensaje de cabecera y después uno por fecha (de la más cercana a la más lejana)."""
    by_day = {}
    for b in sort_by_genre(books):
        by_day.setdefault(b["release_date"], []).append(b)
    days = sorted(by_day)
    return [week_header(books, days, day, start, until)] + [
        week_day_message(by_day[d], d, day, tag) for d in days
    ]


def digest(
    books: list[dict],
    day: str,
    tag: str = "",
    label: str = "",
    until: str = "",
    start: str = "",
) -> list[dict]:
    """Los títulos del día como uno o varios mensajes. Cada título enlaza a su ficha de Amazon (los enlaces
    de búsqueda por muchos ISBN no abren en la app de Amazon), así que si no caben en un mensaje de
    Telegram se reparten en varios consecutivos («1/3», «2/3»…) en vez de dejar un «…y N más».

    Diario («Aquí tienes las publicaciones del día…», agrupado por género con un encabezado y una etiqueta
    por género) o semanal si se da `until` (cabecera + un mensaje por fecha, ver `weekly_messages`;
    `start` es el primer día)."""
    books = [b for b in books if b.get("isbn13") or b.get("amazon_url") or b.get("asin")]
    if not books:
        return []
    tag = tag or tag_from_books(books)
    if until:
        return weekly_messages(books, day, tag, start or day, until)
    books = sort_by_genre(books)
    group_count = {}
    for b in books:
        group_count[genre_name(b)] = group_count.get(genre_name(b), 0) + 1
    chunks, current, size, shown, members, titles = [], [], 0, None, [], 0
    for b in books:
        url = b.get("amazon_url") or (amazon_url(b["asin"], tag) if b.get("asin") else "")
        title = f"<b>{escape(shorten(b['title'], 140))}</b>"
        if url:
            title = f'<a href="{escape(url, quote=True)}">{title}</a>'
        line = f"• {title} — {escape(shorten(b['author'], 100))}"
        header = genre_header(b, group_count[genre_name(b)]) if genre_name(b) != shown else ""
        if current and (titles >= DIGEST_MAX_TITLES or size + len(line) + len(header) > DIGEST_MAX_CHARS):
            chunks.append((current, members))
            current, size, shown, members, titles = [], 0, None, [], 0
            header = genre_header(b, group_count[genre_name(b)])
        if header:
            current.append(header)
            size += len(header) + 1
            shown = genre_name(b)
        current.append(line)
        members.append(b["asin"])
        titles += 1
        size += len(line) + 1
    chunks.append((current, members))
    count = f"{len(books)} libro" + ("s" if len(books) != 1 else "")
    sub = f"{escape(label)} · {count}" if label else count
    seed = books[0]["asin"]
    parts = []
    for n, (chunk, chunk_members) in enumerate(chunks, 1):
        page = f" ({n}/{len(chunks)})" if len(chunks) > 1 else ""
        if until:
            head = f"{HASHTAGS_PROXIMOS}\n\n🗓️ <b>Próximos lanzamientos del {human_date(start or day)} al {human_date(until)}{page}</b>"
            key = weekly_key(day)
        else:
            head = f"{HASHTAGS_NOVEDAD}\n\n📚 <b>Aquí tienes las publicaciones del día {human_date(day)}{page}</b>"
            # Clave por tanda: los libros que entran más tarde salen en su propio resumen sin repetir los ya
            # publicados (cada libro enviado se anota como miembro, ver `member_key` y `known_in_digest`).
            key = digest_key(day, seed)
        if n > 1:
            key += f"-{n}"
        text = f"{head}\n{sub}\n" + ("\n" if until else "") + "\n".join(chunk)
        parts.append(
            {
                "asin": key,
                "digest": True,
                "text": text,
                "release_date": day,
                "members": chunk_members,
            }
        )
    return parts


CAPTION_LIMIT = 1024


def visible_length(html_text: str) -> int:
    return len(unescape(re.sub(r"<[^>]+>", "", html_text)))


def shorten(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[: max(0, limit - 1)].rsplit(" ", 1)[0].rstrip(",;:.")
    return cut + "…" if cut else ""


def message(book: dict, tag: str) -> str:
    """Ficha de un libro. Cabe en el pie de una foto de Telegram (1024 caracteres visibles):
    si no, la sinopsis se acorta."""
    if book.get("text"):
        return book["text"]  # resúmenes, separadores, avisos, Kindle y audiolibros llegan escritos
    url = book.get("amazon_url") or amazon_url(book["asin"], tag)
    genres = genre_name(book) if book.get("genres") else ""
    title = shorten(book["title"], 360)
    author = shorten(book["author"], 280)
    # Sin emoji de calendario (su dibujo muestra un «17» que confunde) y sin enlace a la ficha de la web:
    # el único enlace es el de Amazon. Sin sinopsis: repetía lo anterior.
    byline = escape(author) + (
        f" · {escape(shorten(book['publisher'], 100))}" if book.get("publisher") else ""
    )
    facts = [
        part
        for part in (
            f"{genre_emoji(book)} {escape(genres)}" if genres else "",
            f"💶 {euros(book['price_cents'])}" if book.get("price_cents") else "",
            f"📄 {book['pages']} págs." if book.get("pages") else "",
        )
        if part
    ]
    return (
        f"📚 {HASHTAGS_NOVEDAD}\n\n<b>{escape(title)}</b>\n✍️ {byline}\n"
        + (" · ".join(facts) + "\n" if facts else "")
        + f'\n👉 <a href="{escape(url, quote=True)}">Ver en Amazon</a>'
    )


DISCORD_WEBHOOK = re.compile(
    r"https://(?:discord|discordapp)\.com/api/webhooks/\d+/[A-Za-z0-9_-]+"
)
DISCORD_MAX_CHARS = 2000


def to_discord(text: str) -> str:
    """Telegram HTML to Discord markdown (may exceed 2000 chars: see discord_parts)."""
    text = re.sub(
        r'<a href="([^"]+)">(.*?)</a>',
        lambda m: f"[{m.group(2)}](<{unescape(m.group(1))}>)",
        text,
    )
    text = re.sub(r"</?i>", "*", re.sub(r"</?b>", "**", text))
    return unescape(text)


def discord_parts(text: str) -> list[str]:
    """Discord admits 2000 characters per message. A long digest (several Amazon links of 60 ISBN)
    goes out as consecutive messages cut at line boundaries; a single overlong line is cut hard."""
    parts, current = [], ""
    for line in to_discord(text).split("\n"):
        while len(line) > DISCORD_MAX_CHARS:
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:DISCORD_MAX_CHARS])
            line = line[DISCORD_MAX_CHARS:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > DISCORD_MAX_CHARS:
            parts.append(current)
            current = line
        else:
            current = candidate
    if current.strip():
        parts.append(current)
    return [p for p in parts if p.strip()] or [""]


def failure_reason(platform: str, method: str, code, description) -> None:
    """Print why a delivery was not confirmed, so a red run says what happened.

    Only the HTTP code and the API description ("Forbidden: bot is not a member of the channel chat"),
    never the request URL (it carries the bot token), the webhook or the chat.
    """
    text = re.sub(r"\s+", " ", str(description or ""))[:160]
    print(f"{platform} {method}: HTTP {code} {text}".rstrip(), file=sys.stderr)


# A ConnectionError (DNS, TCP refused, connect timeout) happens before any byte reaches the
# server: unlike a read timeout or a mid-response drop, it is never ambiguous, so it is safe
# to retry automatically instead of abandoning the message as 'uncertain' forever.
CONNECTION_RETRY_DELAY = 300


def send_discord(
    webhook: str, chat_id: str, text: str, photo_url: str | None = None
) -> tuple[str, int | None]:
    """Never expose requests exceptions: the webhook URL is the credential."""
    first_id, delivered = None, 0
    parts = discord_parts(text)
    digest_embeds = []
    if is_digest_text(text) and len(parts) > 1:
        markdown = to_discord(text)
        if len(markdown) > 6000:
            # Preserve the count and show the catalogue when even embeds cannot fit every link.
            summary = "\n".join(markdown.splitlines()[:2])
            summary += "\n\n[Ver el catálogo](https://davidportodiaz.com/recomendaciones/)"
            parts = [summary]
        digest_embeds = [{"description": part} for part in parts]
        parts = [""]
    try:
        for n, content in enumerate(parts):
            payload = {"content": content, "allowed_mentions": {"parse": []}}
            if digest_embeds:
                payload["embeds"] = digest_embeds
            if photo_url and n == len(parts) - 1:
                payload["embeds"] = [{"image": {"url": photo_url}}]
            response = requests.post(
                webhook, params={"wait": "true"}, json=payload, timeout=15
            )
            if response.status_code == 200:
                mid = response.json().get("id")
                if isinstance(mid, str) and mid.isdigit():
                    first_id = first_id or int(mid)
                    delivered += 1
                    if n < len(parts) - 1:
                        time.sleep(DISCORD_GAP)
                    continue
            if delivered:
                # Part of the message is already public: never resend the whole digest.
                failure_reason("Discord", "webhook", response.status_code, "partial digest")
                return "uncertain", first_id
            if response.status_code == 429:
                try:
                    delay = max(1, math.ceil(float(response.json().get("retry_after", 900))))
                except (ValueError, TypeError, AttributeError):
                    delay = 900
                failure_reason("Discord", "webhook", 429, f"retry_after {delay}s")
                return f"retry:{int(time.time()) + delay}", None
            failure_reason("Discord", "webhook", response.status_code, None)
            if 400 <= response.status_code < 500:
                return "rejected", None
            return "uncertain", None
        return "sent", first_id
    except requests.ConnectionError as exc:
        if delivered:
            # Part of the message is already public: never resend the whole digest.
            failure_reason("Discord", "webhook", None, "partial digest before connection error")
            return "uncertain", first_id
        failure_reason("Discord", "request", None, f"retry: {type(exc).__name__}")
        return f"retry:{int(time.time()) + CONNECTION_RETRY_DELAY}", None
    except (requests.RequestException, ValueError, AttributeError, TypeError) as exc:
        failure_reason("Discord", "request", None, type(exc).__name__)
    return "uncertain", first_id


# Telegram recorta en el chat las fotos altas (también las 4:5: se perdía el título arriba y el pie abajo).
# Se centra la portada entera sobre un fondo suave de la misma imagen y se sube ya con esa proporción.
COVER_MAX_RATIO = 1.0  # alto / ancho: cuadrada, la única proporción que Telegram no recorta en el móvil


def padded_cover(photo_url: str, get=requests.get) -> bytes | None:
    """JPEG con la portada completa en proporción 1:1, o None si no se puede (se envía la URL tal cual)."""
    try:
        from io import BytesIO

        from PIL import Image, ImageFilter

        response = get(photo_url, timeout=15)
        if response.status_code != 200:
            return None
        cover = Image.open(BytesIO(response.content)).convert("RGB")
        width, height = cover.size
        if width < 50 or height <= width * COVER_MAX_RATIO:
            return None
        canvas_w = math.ceil(height / COVER_MAX_RATIO)
        back = cover.resize((canvas_w, height)).filter(ImageFilter.GaussianBlur(40))
        back = Image.blend(back, Image.new("RGB", back.size, (255, 255, 255)), 0.35)
        back.paste(cover, ((canvas_w - width) // 2, 0))
        out = BytesIO()
        back.save(out, "JPEG", quality=90)
        return out.getvalue()
    except Exception:  # noqa: BLE001 - la portada es un extra: nunca debe impedir el envío
        return None


# ID de seguimiento propio de Telegram: separa en los informes de Amazon lo que traen los canales.
TAG_TELEGRAM = "davidportotg-21"
_TAG_EN_ENLACE_AMAZON = re.compile(
    r"""(https://(?:www\.)?amazon\.es/[^\s"'<>]*?[?&](?:amp;)?tag=)davidporto-21(?![\w-])"""
)


def con_tag_telegram(texto: str) -> str:
    return _TAG_EN_ENLACE_AMAZON.sub(lambda m: m.group(1) + TAG_TELEGRAM, texto)


def send(
    token: str, chat_id: str, text: str, photo_url: str | None = None, silent: bool = False
) -> tuple[str, int | None]:
    """Never expose requests exceptions: they can contain the bot token in the URL.

    `silent`: llega al canal sin sonido ni vibración."""
    text = con_tag_telegram(text)
    try:
        method = "sendPhoto" if photo_url else "sendMessage"
        payload = {"chat_id": chat_id, "parse_mode": "HTML"}
        if silent:
            payload["disable_notification"] = "true"
        files = None
        if photo_url:
            payload.update(caption=text)
            image = padded_cover(photo_url)
            if image:
                files = {"photo": ("portada.jpg", image, "image/jpeg")}
            else:
                payload.update(photo=photo_url)
        else:
            payload.update(text=text, link_preview_options={"is_disabled": True})
        if files:
            response = requests.post(
                f"https://api.telegram.org/bot{token}/{method}",
                data=payload,
                files=files,
                timeout=30,
            )
        else:
            response = requests.post(
                f"https://api.telegram.org/bot{token}/{method}",
                json=payload,
                timeout=15,
            )
        data = response.json()
        if response.status_code == 200 and data.get("ok") is True:
            mid = data.get("result", {}).get("message_id")
            if type(mid) is int:
                return "sent", mid
        # A rejected photo has not been delivered; text fallback is safe.
        if photo_url and response.status_code == 400 and data.get("ok") is False:
            return send(token, chat_id, text, silent=silent)
        if response.status_code == 429 and data.get("ok") is False:
            try:
                delay = max(1, int(data.get("parameters", {}).get("retry_after", 900)))
            except (ValueError, TypeError, AttributeError):
                delay = 900
            failure_reason("Telegram", method, 429, f"retry_after {delay}s")
            return f"retry:{int(time.time()) + delay}", None
        failure_reason("Telegram", method, response.status_code, data.get("description"))
        if 400 <= response.status_code < 500 and data.get("ok") is False:
            return "rejected", None
    except requests.ConnectionError as exc:
        failure_reason("Telegram", "request", None, f"retry: {type(exc).__name__}")
        return f"retry:{int(time.time()) + CONNECTION_RETRY_DELAY}", None
    except (requests.RequestException, ValueError, AttributeError, TypeError) as exc:
        failure_reason("Telegram", "request", None, type(exc).__name__)
    return "uncertain", None


# Ritmo: Telegram admite ~20 mensajes por minuto en un mismo canal y Discord ~30 por webhook.
# Los trabajos se intercalan entre canales, así el envío total dura lo que el canal más largo.
TELEGRAM_GAP = 3.1
DISCORD_GAP = 2.1
GLOBAL_GAP = 0.2
# Reclamaciones por lote: una escritura remota antes del lote y otra después, en vez de dos por
# mensaje (GitHub limita las escrituras de contenido a ~80/min y 500/h). Si el proceso muere a mitad
# de lote, sus mensajes quedan 'sending' y nunca se reenvían (se informan como dudosos).
BATCH = 25


LATE_DAYS = 3  # un libro verificado con retraso se anuncia hasta 3 días después de su fecha (libro a libro)


# «Juvenil» llega de la clasificación de la editorial y a veces cubre novela adulta (romance, terror…):
# el canal infantil-juvenil solo recibe un libro así si además es claramente infantil.
GROUP_EXCLUDES = {"infantil-juvenil": {"romance", "romantasy", "terror", "tema-amor-y-pareja"}}


def excluded_here(channel: dict, book: dict) -> bool:
    banned = GROUP_EXCLUDES.get(channel.get("group", ""), set())
    cats = set(book.get("categories", []))
    return bool(banned & cats) and "infantil" not in cats


def home_chat(book: dict, channels: list[dict], platform: str) -> str:
    """El único canal temático de una plataforma donde sale el libro: el de su primera etiqueta.

    Manda la categoría principal de la web (`canales_comunidad.canal_de`); un libro infantil sale solo en
    infantil y, sin categoría de la web, decide su primera etiqueta antigua que tenga canal.
    """
    topical = [
        c for c in channels
        if c.get("categories") and c.get("platform", "telegram") == platform
    ]
    # Un canal de libros y otro de resumen del mismo grupo comparten destino en Discord: decide el grupo.
    home = canales_comunidad.canal_de(book, [c for c in topical if not excluded_here(c, book)])
    return home["chat_id"] if home else ""


def same_home(book: dict, channel: dict, channels: list[dict], platform: str) -> bool:
    """¿Es este el canal del libro? En Discord cada grupo tiene dos canales (libro a libro y resumen)."""
    home = home_chat(book, channels, platform)
    if home == channel["chat_id"]:
        return True
    owner = next((c for c in channels if c["chat_id"] == home), None)
    return bool(owner and channel.get("group") and owner.get("group") == channel["group"])


def format_jobs(channel: dict, extras: dict, known: frozenset | set, done: frozenset | set) -> list[dict]:
    """Canales de Kindle y audiolibros. `known`: lo ya enviado hoy (para no pasar del número de hoy si el ciclo se
    repite); `done`: lo enviado cualquier día."""
    if channel["formato"] == "kindle":
        items, room = extras.get("kindle") or [], canales_comunidad.KINDLE_MAXIMO
        text = canales_comunidad.texto_kindle
    else:
        items, room = extras.get("audiolibros") or [], canales_comunidad.AUDIO_AL_DIA
        text = canales_comunidad.texto_audiolibro
    fresh = [b for b in items if b["asin"] not in done][: max(0, room - len(known))]
    return [{**b, "text": text(b, euros, shorten), "members": [b["asin"]]} for b in fresh]


def notice_jobs(channel: dict, extras: dict) -> list[dict]:
    """Avisos de una vez: en cada canal de Telegram que no sea uno de los anunciados y, en Discord, solo en el
    resumen del día (allí todos los canales son del mismo servidor)."""
    if channel.get("platform") == "discord" and (channel.get("group") != "todos" or channel.get("categories")):
        return []
    return [{k: v for k, v in a.items() if k != "ids"} for a in extras.get("anuncios") or []
            if channel.get("group") and channel["group"] not in a["ids"]]


def channel_jobs(
    channel: dict,
    books: list[dict],
    today: date,
    tag: str,
    known: frozenset | set = frozenset(),
    done: frozenset | set = frozenset(),
    channels: list[dict] | None = None,
    extras: dict | None = None,
    elsewhere: frozenset | set = frozenset(),
) -> list[dict]:
    """What a channel publishes today, with the one-off notices (`extras["anuncios"]`) first."""
    extras = extras or {}
    if channel.get("formato"):
        jobs = format_jobs(channel, extras, known, done)
    else:
        jobs = book_jobs(channel, books, today, tag, known, done, channels, elsewhere)
    return notice_jobs(channel, extras) + jobs


def book_jobs(
    channel: dict,
    books: list[dict],
    today: date,
    tag: str,
    known: frozenset | set = frozenset(),
    done: frozenset | set = frozenset(),
    channels: list[dict] | None = None,
    elsewhere: frozenset | set = frozenset(),
) -> list[dict]:
    """One digest, or one message per book; weekly only on its day.

    With ``channels`` (the whole configuration) a themed channel only takes the books whose first
    label is its own (``home_chat``): no book is repeated across two themed groups. ``elsewhere``: lo que ya salió en
    otro canal temático; si una mejora del reparto cambia un libro de canal, no se publica otra vez (David, 27/12/2026).
    """
    day = today.isoformat()
    platform = channel.get("platform", "telegram")
    # Solo las fechas que hoy pueden salir: el reparto por canal de los 30.000 libros del catálogo tardaba minutos.
    first_day = (today - timedelta(days=LATE_DAYS)).isoformat()
    last_day = (today + timedelta(days=WEEK_DAYS)).isoformat()
    mine = [
        b
        for b in books
        if first_day <= b["release_date"] <= last_day and b["asin"] not in elsewhere
    ]
    mine = [
        b
        for b in mine
        if not channel.get("categories")
        or (
            set(b.get("categories", [])) & set(channel["categories"]) and not excluded_here(channel, b)
            if channels is None
            else same_home(b, channel, channels, platform)
        )
    ]
    label = channel.get("label", "")
    if channel.get("period") == "weekly":
        if today.weekday() != int(channel.get("weekday", 0)):
            return []
        # Hoy ya es novedad: los próximos lanzamientos empiezan mañana.
        first = today + timedelta(days=1)
        until = first + timedelta(days=WEEK_DAYS - 1)
        week = [b for b in mine if first.isoformat() <= b["release_date"] <= until.isoformat()]
        return digest(week, day, tag, label, until=until.isoformat(), start=first.isoformat())
    due = [b for b in mine if b["release_date"] == day]
    if channel.get("mode") != "digest":
        # Libros de días anteriores que entraron al catálogo tarde (carga nocturna caída) y no se anunciaron.
        oldest = (today - timedelta(days=LATE_DAYS)).isoformat()
        due += [b for b in mine if oldest <= b["release_date"] < day and b["asin"] not in done]
    if channel.get("mode") == "digest":
        # Solo lo que aún no salió en un resumen de este canal: así los libros tardíos van en otro, sin repetir.
        return digest([b for b in due if b["asin"] not in known], day, tag, label)
    if channel.get("categories"):
        return sort_by_genre(due)  # canal ya segmentado por tema: sin carteles de género
    return genre_banners(due, day)  # solo el canal general («novedades» y Discord) lleva variedad


def digest_candidate_keys(catalog: dict, today: date) -> list[str]:
    """Todas las claves de entrega que pueden existir hoy además de los libros: resúmenes, separadores y
    la anotación de miembros. El estado remoto guarda solo hashes, así que se restauran por candidatas."""
    day = today.isoformat()
    keys = [digest_key(day), weekly_key(day)]
    for book in catalog["books"]:
        if book["release_date"] == day:
            keys.append(member_key(day, book["asin"]))
            keys += [digest_key(day, book["asin"])] + [
                f"{digest_key(day, book['asin'])}-{n}" for n in range(2, 16)
            ]
    for extra in (catalog.get("audiolibros") or []) + (catalog.get("kindle") or []):
        keys += [extra["asin"], member_key(day, extra["asin"])]
    keys += [notice["asin"] for notice in catalog.get("anuncios") or []]
    for channel in catalog["channels"]:
        keys += [
            job["asin"]
            for job in channel_jobs(channel, catalog["books"], today, "", channels=catalog["channels"])
            if job.get("separator") or job.get("digest")
        ]
    return list(dict.fromkeys(keys))


def interleave(per_channel: list[tuple[dict, list[dict]]]) -> list[tuple[dict, dict]]:
    """Digests first, then book by book, alternating channels (round robin)."""
    digests = [(c, b) for c, items in per_channel for b in items if b.get("digest")]
    queues = [[(c, b) for b in items if not b.get("digest")] for c, items in per_channel]
    books = []
    while any(queues):
        for q in queues:
            if q:
                books.append(q.pop(0))
    return digests + books


def run(
    catalog: dict,
    today: date,
    db_path: Path,
    live: bool = False,
    tag: str = "",
    sender=send,
    checkpoint=None,
    discord_sender=send_discord,
    now: datetime | None = None,
    cover_resolver=None,
) -> list[dict]:
    if now is not None and now.time() < SEND_AT:
        return []  # Nothing goes out before 11:30 (Madrid); the 11:30 run sends the day.
    def elsewhere(channel, known_by_chat, done_by_chat):
        if not channel.get("categories"):
            return set()
        return {
            asin
            for c in catalog["channels"]
            if c.get("categories")
            and c["chat_id"] != channel["chat_id"]
            and c.get("platform", "telegram") == channel.get("platform", "telegram")
            and not (c.get("group") and c.get("group") == channel.get("group"))
            for sent in (known_by_chat, done_by_chat)
            for asin in sent.get(c["chat_id"], ())
        }

    def build(known_by_chat, done_by_chat=None):
        done_by_chat = done_by_chat or {}
        return interleave(
            [
                (c, channel_jobs(
                        c, catalog["books"], today, tag,
                        known_by_chat.get(c["chat_id"], set()), done_by_chat.get(c["chat_id"], set()),
                        catalog["channels"], catalog, elsewhere(c, known_by_chat, done_by_chat),
                    ))
                for c in catalog["channels"]
            ]
        )

    jobs = build({})
    if not live:
        return [
            {"chat_id": c["chat_id"], "status": "preview", "text": message(b, tag)}
            for c, b in jobs
        ]
    if catalog.get("demo", False):
        raise ValueError("Demo catalogs cannot send real messages")
    tokens = {
        c["token_env"]: os.environ.get(c["token_env"], "")
        for c in catalog["channels"]
        if c.get("platform") != "discord"
    }
    if not all(tokens.values()):
        raise ValueError("Configure all bot token environment variables before sending")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    results, sendable = [], []
    with closing(sqlite3.connect(db_path, timeout=30)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS deliveries (chat TEXT, asin TEXT, status TEXT, message_id INTEGER, PRIMARY KEY(chat, asin))"
        )
        # Claims soltados sin enviar: el checkpoint los retira también del historial remoto (sin esto quedaban en
        # 'sending' y el ciclo siguiente los marcaba 'uncertain': un mensaje que nunca salió y nunca saldría).
        db.execute("CREATE TABLE IF NOT EXISTS released (chat TEXT, asin TEXT, PRIMARY KEY(chat, asin))")
        stale = False
        day = today.isoformat()
        prefix = member_key(day, "")
        known_by_chat = {
            c["chat_id"]: {
                row[0][len(prefix):]
                for row in db.execute(
                    "SELECT asin FROM deliveries WHERE chat=? AND status='sent' AND substr(asin, 1, ?)=?",
                    (c["chat_id"], len(prefix), prefix),
                )
            }
            for c in catalog["channels"]
        }
        done_by_chat = {
            c["chat_id"]: {
                row[0]
                for row in db.execute(
                    "SELECT asin FROM deliveries WHERE chat=? AND status IN ('sent','uncertain','rejected')",
                    (c["chat_id"],),
                )
            }
            for c in catalog["channels"]
        }
        jobs = build(known_by_chat, done_by_chat)
        waiting = set()  # canales con un separador aplazado por límite: sus libros esperan para no salir antes que él
        for channel, book in jobs:
            key = (channel["chat_id"], book["asin"])
            if key[0] in waiting:
                continue
            row = db.execute(
                "SELECT status FROM deliveries WHERE chat=? AND asin=?", key
            ).fetchone()
            if row and row[0].startswith("retry:") and time.time() >= int(
                row[0].split(":", 1)[1]
            ):
                db.execute("DELETE FROM deliveries WHERE chat=? AND asin=?", key)
                row = None
            if row and row[0] == "sending":
                # A claim left by an earlier cycle that died mid-send: the message may or may not have
                # gone out. Never resend; record it once as 'uncertain' (reported in this cycle) so later
                # cycles skip it quietly instead of staying red for the whole day.
                db.execute(
                    "UPDATE deliveries SET status='uncertain' WHERE chat=? AND asin=?", key
                )
                stale = True
                results.append(
                    {"chat_id": key[0], "asin": key[1], "status": "uncertain:stale-claim"}
                )
            elif row:
                if row[0].startswith("retry:") and book.get("separator"):
                    waiting.add(key[0])
                results.append(
                    {"chat_id": key[0], "asin": key[1], "status": "skipped:" + row[0]}
                )
            else:
                sendable.append((channel, book))
        db.commit()
        if stale and checkpoint:
            checkpoint(db_path)
        last_chat, last_any = {}, 0.0
        blocked = set()
        for start in range(0, len(sendable), BATCH):
            batch = [
                (c, b) for c, b in sendable[start : start + BATCH] if c["chat_id"] not in blocked
            ]
            if not batch:
                continue
            # Commit the claims before HTTP. A crash leaves visible 'sending' rows,
            # which deliberately block automatic resends after an ambiguous delivery.
            db.execute("BEGIN IMMEDIATE")
            db.executemany(
                "INSERT INTO deliveries VALUES (?, ?, 'sending', NULL)",
                [(c["chat_id"], b["asin"]) for c, b in batch],
            )
            db.commit()
            if checkpoint:
                checkpoint(db_path)  # Must be durable remotely BEFORE the HTTP side effect.
            for channel, book in batch:
                key = (channel["chat_id"], book["asin"])
                if key[0] in blocked:
                    # The channel hit a rate limit earlier in this batch: release the claim
                    # (nothing was sent) so a later cycle sends it.
                    db.execute("DELETE FROM deliveries WHERE chat=? AND asin=?", key)
                    db.execute("INSERT OR REPLACE INTO released VALUES (?, ?)", key)
                    db.commit()
                    continue
                discord = channel.get("platform") == "discord"
                gap = DISCORD_GAP if discord else TELEGRAM_GAP
                wait = max(
                    last_chat.get(key[0], -1e9) + gap - time.monotonic(),
                    last_any + GLOBAL_GAP - time.monotonic(),
                )
                if wait > 0:
                    time.sleep(wait)
                photo = None if book.get("digest") else book.get("cover_url")
                if cover_resolver and not book.get("digest"):
                    # El resolvedor ya comprobó que la URL sirve una imagen: su None significa «sin portada que
                    # funcione», no «usa la del catálogo» (una URL caída hace que Telegram mande solo texto).
                    photo = cover_resolver(book)
                if discord:
                    status, mid = discord_sender(
                        channel["webhook"], key[0], message(book, tag), photo
                    )
                else:
                    # Suena solo el primer mensaje del ciclo en cada canal: el 25/12/2026 «Novedades» sonó 99 veces.
                    extra = {"silent": True} if key[0] in last_chat else {}
                    status, mid = sender(
                        tokens[channel["token_env"]], key[0], message(book, tag), photo, **extra
                    )
                last_chat[key[0]] = last_any = time.monotonic()
                if status.startswith("retry:"):
                    blocked.add(key[0])
                db.execute(
                    "UPDATE deliveries SET status=?, message_id=? WHERE chat=? AND asin=?",
                    (status, mid, *key),
                )
                if status == "sent" and book.get("members"):
                    db.executemany(
                        "INSERT OR REPLACE INTO deliveries VALUES (?, ?, 'sent', NULL)",
                        [(key[0], member_key(day, asin)) for asin in book.get("members", [])],
                    )
                db.commit()
                results.append({"chat_id": key[0], "asin": key[1], "status": status})
            if checkpoint:
                checkpoint(db_path)
    return results


def pick_test_edition(books: list, today: str) -> tuple[str, str]:
    """(id, enlace de Amazon) del último libro ya publicado con sinopsis y edición en Amazon.

    24/12/2026: la prueba usaba el ASIN de Coraline, el único libro con enlace propio, y se puso en rojo al borrarla
    del catálogo. En el envío real el enlace lo pone reading_telegram_worker al verificar cada libro del día."""
    ready = []
    for book in books:
        url = next((o["url"] for o in book.get("formatos_compra") or [] if asin_from_url(o.get("url", ""))), "")
        published = str(book.get("fecha_publicacion") or "")
        if url and re.fullmatch(r"\d{4}-\d{2}-\d{2}", published) and published <= today \
                and book.get("sinopsis_breve") and book.get("fuente_publicacion_url") and en_la_web(book):
            ready.append((published, book["id"], url))
    if not ready:
        raise ValueError("No eligible edition in the existing catalogue")
    return max(ready)[1:]


def smoke(
    catalog: dict,
    asin: str,
    db_path: Path,
    live: bool = False,
    sender=send,
    checkpoint=None,
) -> list[dict]:
    """Exercise one reviewed edition without claiming it was released today.

    Use a separate delivery database so the test cannot suppress a daily job.
    """
    selected = [book for book in catalog["books"] if book["asin"] == asin]
    if len(selected) != 1:
        raise ValueError("Choose one eligible ASIN from the existing catalogue")
    test_catalog = {**catalog, "books": selected}

    def test_text(text):
        return text.replace(
            f"📚 {HASHTAGS_NOVEDAD}",
            "🧪 <b>PRUEBA · ficha de libro</b>\nNo es una novedad de hoy.\n\n📚 "+HASHTAGS_NOVEDAD,
            1,
        )

    def test_sender(token, chat_id, text, photo_url=None, **extra):
        return sender(token, chat_id, test_text(text), photo_url, **extra)

    def test_discord(webhook, chat_id, text, photo_url=None):
        return send_discord(webhook, chat_id, test_text(text), photo_url)

    results = run(
        test_catalog,
        date.fromisoformat(selected[0]["release_date"]),
        db_path,
        live,
        sender=test_sender,
        checkpoint=checkpoint,
        discord_sender=test_discord,
    )
    for result in results:
        if "text" in result:
            result["text"] = test_text(result["text"])
    return results


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--catalog", type=Path, default=Path("data/reading-catalogue.json")
    )
    parser.add_argument("--channels", type=Path, required=True)
    parser.add_argument("--db", type=Path)
    parser.add_argument("--date", type=date.fromisoformat, help="Preview date only")
    parser.add_argument(
        "--test-asin",
        help="One labelled test edition, or 'auto' for the latest one; uses a separate smoke database",
    )
    parser.add_argument(
        "--send", action="store_true", help="Enable real Telegram delivery"
    )
    parser.add_argument(
        "--watch", action="store_true", help="Recheck catalog every five minutes"
    )
    args = parser.parse_args()
    if args.send and args.date:
        parser.error("--date is only allowed for preview")
    if args.test_asin and (args.watch or args.date):
        parser.error("--test-asin cannot be combined with --watch or --date")
    db_path = args.db or Path(
        ".local/telegram/smoke.db"
        if args.test_asin
        else ".local/telegram/deliveries.db"
    )
    try:
        while True:
            today = args.date or datetime.now(ZoneInfo("Europe/Madrid")).date()
            links = None
            if args.test_asin == "auto":
                links = dict([pick_test_edition(catalogue_store.load(args.catalog)["libros"], today.isoformat())])
                args.test_asin = asin_from_url(next(iter(links.values())))
            catalog = from_reading_catalogue(args.catalog, args.channels, links=links)
            print(
                json.dumps(
                    {
                        "eligible": len(catalog["books"]),
                        "pending": len(catalog["pending"]),
                    }
                ),
                flush=True,
            )
            if args.test_asin:
                if db_path.resolve() == Path(".local/telegram/deliveries.db").resolve():
                    raise ValueError("Smoke test requires its own database")
                results = smoke(catalog, args.test_asin, db_path, args.send)
            else:
                now = None if args.date else datetime.now(ZoneInfo("Europe/Madrid"))
                results = run(catalog, today, db_path, args.send, now=now)
            print(json.dumps(results, ensure_ascii=False), flush=True)
            if not args.watch:
                if any(
                    r["status"].startswith(
                        (
                            "uncertain",
                            "rejected",
                            "retry",
                            "skipped:sending",
                            "skipped:retry",
                        )
                    )
                    for r in results
                ):
                    raise SystemExit(1)
                break
            time.sleep(300)
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        parser.exit(
            1,
            f"Pilot stopped ({type(exc).__name__}); check catalog, configuration and database.\n",
        )


if __name__ == "__main__":
    main()
