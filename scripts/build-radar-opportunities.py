#!/usr/bin/env python3
"""Valida oportunidades verificadas y genera página estática, JSON público y calendario ICS."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import tempfile
from decimal import Decimal
from datetime import date, timedelta
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_clock import site_today  # noqa: E402
from site_shell import inject_shell_auto  # noqa: E402
from genre_families import families_for, load_families, normalize  # noqa: E402
from miles_es import miles  # noqa: E402
from panel_catalogo import date_fields, esc, facet_group, filter_panel, search_box, sort_select, view_switch  # noqa: E402

FAMILIES = load_families()

STALE_DAYS = 30
# Cuanto tiempo sigue publicada una convocatoria despues de cerrar. No se
# borra: el trabajo de documentarla (bases, cuantia, quien puede participar,
# fuente oficial) sigue siendo util para quien busca ese premio, y cuando se
# abre la edicion siguiente solo hay que actualizar fecha y verificacion en
# vez de rehacer la ficha. Pasado el ano se cae de la pagina, pero el dato se
# queda en data/radar-opportunities.json.
EXPIRED_WINDOW_DAYS = 365
PAGE_SIZE = 48  # tarjetas por página, como el catálogo
TITLE = "Concursos literarios abiertos: plazos, premios y bases | David Porto Díaz"
DESCRIPTION = "Concursos literarios, premios, becas y convocatorias para escritores con el plazo abierto: filtra por género, premio y forma de envío, y consulta las bases oficiales."
CANONICAL = "https://davidportodiaz.com/convocatorias-escritores/"
RUTA = "/convocatorias-escritores/"
SHARE_IMAGE = "https://davidportodiaz.com/assets/david-porto-imagen-compartir.jpg"
SHARE_IMAGE_WIDTH = 1731
SHARE_IMAGE_HEIGHT = 909
ALLOWED_TYPES = {"concurso", "premio", "ayuda", "beca", "residencia", "manuscritos"}
REQ = {"id", "title", "type", "organizer", "deadline", "genres", "source_url", "verified_at", "published", "fee_eur"}
WATCH_REQ = {"id", "title", "type", "organizer", "genres", "source_url", "verified_at", "published", "status_note", "reference_note"}
WATCH_KINDS = {"announced", "recurring", "verification"}
# Public-schema allowlists. Unknown keys are rejected rather than silently
# copied to opportunities.json: this prevents internal research/tracking fields
# from becoming public if they are ever added to the source dataset.
ITEM_ALLOWED = REQ | {"eligibility", "prize", "submission_mode", "editorial_note"}
WATCH_ALLOWED = WATCH_REQ | {"expected_window", "editorial_note", "watch_kind"}
FORBIDDEN_URL = re.compile(r"[\s\\\x00-\x1f\x7f<>\"{}|^`]")

def iso_date(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field}: debe ser string ISO")
    try:
        return date.fromisoformat(value)
    except Exception as exc:
        raise ValueError(f"{field}: fecha ISO inválida: {value!r}") from exc

def slug_ok(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[a-z0-9][a-z0-9-]{2,79}", value))

def https_url(value):
    if not isinstance(value, str) or not value or FORBIDDEN_URL.search(value):
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    try:
        port = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None
        and port in (None, 443)
    )

def validate(item):
    if not isinstance(item, dict):
        raise ValueError("cada oportunidad debe ser un objeto")
    extra = set(item) - ITEM_ALLOWED
    if extra:
        raise ValueError(f"{item.get('id', '?')}: campos no públicos/no permitidos: {sorted(extra)}")
    missing = REQ - set(item)
    if missing:
        raise ValueError(f"{item.get('id', '?')}: faltan {sorted(missing)}")
    if not slug_ok(item["id"]):
        raise ValueError(f"id inválido: {item['id']!r}")
    for field in ("title", "organizer"):
        if not isinstance(item[field], str) or not item[field].strip():
            raise ValueError(f"{item['id']}: {field} vacío")
    if item["type"] not in ALLOWED_TYPES:
        raise ValueError(f"{item['id']}: type no permitido")
    if not https_url(item["source_url"]):
        raise ValueError(f"{item['id']}: source_url HTTPS inválida")
    if not isinstance(item["genres"], list) or not item["genres"] or not all(isinstance(g, str) and g.strip() for g in item["genres"]):
        raise ValueError(f"{item['id']}: genres inválido")
    if not isinstance(item["published"], bool):
        raise ValueError(f"{item['id']}: published debe ser boolean")
    fee = item["fee_eur"]
    if fee is not None and (
        isinstance(fee, bool)
        or not isinstance(fee, (int, float))
        or (isinstance(fee, float) and not math.isfinite(fee))
        or fee < 0
        or (Decimal(str(fee)) * 100) % 1 != 0
    ):
        raise ValueError(f"{item['id']}: fee_eur debe ser número finito >= 0, con precisión de céntimos, o null")
    iso_date(item["deadline"], "deadline")
    iso_date(item["verified_at"], "verified_at")

def validate_watch(item):
    if not isinstance(item, dict):
        raise ValueError("cada próxima convocatoria debe ser un objeto")
    extra = set(item) - WATCH_ALLOWED
    if extra:
        raise ValueError(f"{item.get('id', '?')}: campos no públicos/no permitidos: {sorted(extra)}")
    missing = WATCH_REQ - set(item)
    if missing:
        raise ValueError(f"{item.get('id', '?')}: faltan campos watchlist {sorted(missing)}")
    if not slug_ok(item["id"]):
        raise ValueError(f"id watchlist inválido: {item['id']!r}")
    for field in ("title", "organizer", "status_note", "reference_note"):
        if not isinstance(item[field], str) or not item[field].strip():
            raise ValueError(f"{item['id']}: {field} vacío")
    if item["type"] not in ALLOWED_TYPES:
        raise ValueError(f"{item['id']}: type no permitido")
    if not https_url(item["source_url"]):
        raise ValueError(f"{item['id']}: source_url HTTPS inválida")
    if not isinstance(item["genres"], list) or not item["genres"] or not all(isinstance(g, str) and g.strip() for g in item["genres"]):
        raise ValueError(f"{item['id']}: genres inválido")
    if not isinstance(item["published"], bool):
        raise ValueError(f"{item['id']}: published debe ser boolean")
    iso_date(item["verified_at"], "verified_at")
    watch_kind = item.get("watch_kind", "announced")
    if watch_kind not in WATCH_KINDS:
        raise ValueError(f"{item['id']}: watch_kind no permitido: {watch_kind!r}")


def state(item, today):
    deadline = iso_date(item["deadline"], "deadline")
    verified = iso_date(item["verified_at"], "verified_at")
    if verified > today:
        return "stale"
    if deadline < today:
        return "expired"
    if today - verified > timedelta(days=STALE_DAYS):
        return "stale"
    if (deadline - today).days <= 7:
        return "closing_soon"
    return "open"

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
WATCH_LABEL = {"announced": "Próxima apertura", "recurring": "Próxima edición", "verification": "Pendiente de verificar"}
SIN_FAMILIA = ("otros", "Otros géneros")
# Facetas del panel. Las opciones «sin-…» solo se ven si tienen fichas (reading-catalogue.js), como en el catálogo.
PREMIOS = (("premio-10000", "10.000 € o más", 10000), ("premio-3000", "De 3.000 a 9.999 €", 3000), ("premio-1000", "De 1.000 a 2.999 €", 1000), ("premio-menos-1000", "Menos de 1.000 €", 1))
PARTICIPA = (("cualquier-pais", "De cualquier país"), ("residentes", "Solo residentes de un lugar"), ("menores", "Admite menores de 18"), ("sin-requisitos", "Requisitos en las bases"))
ENVIO = (("email", "Por correo electrónico"), ("web", "Formulario o sede electrónica"), ("papel", "En papel"), ("sin-envio", "Según las bases"))
_CIFRA = r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?"
IMPORTE = re.compile(rf"(?<![\d.,]){_CIFRA}\s*(?:€|euros?\b|USD\b|dólares)|(?:€|\bUSD|\bUS\$)\s*{_CIFRA}", re.I)
RESIDENTES = re.compile(r"\bresident\w* en|\bresidencia en (?!cualquier)|\boriund|\bempadronad|nacionalidad española|\bcarné de", re.I)
CUALQUIER_PAIS = re.compile(r"cualquier (?:edad,? (?:y |o )?|persona, sin l[ií]mite de edad, )?(?:nacionalidad|pa[ií]s|residencia)|\binternacional|sin (?:l[ií]mite|restricci[oó]n|limitaci[oó]n) de [^.;]*(?:nacionalidad|residencia|procedencia)|nacionales y extranjeros", re.I)
MENORES = re.compile(r"cualquier edad|sin l[ií]mite de edad|(?:mayores de|desde|a partir de|de) (?:\d|1[0-7]) (?:años|a \d+ años)|categor[ií]as? infantil|\binfantil, juvenil|menores con autorizaci", re.I)
# Lo que las bases descartan («No se envía por correo electrónico») no cuenta como vía de envío.
NO_ENVIO = re.compile(r"no se env[ií]a por correo electr[oó]nico|no es una convocatoria por email|sin adjuntos", re.I)
VIAS = (("email", re.compile(r"correos? electr[oó]nicos?|correos? oficial(?:es)?|cuerpo del correo|correo indicado|env[ií]o (?:digital|electr[oó]nico)|\be-?mail\b|\w@\w", re.I)),
        ("web", re.compile(r"formulario|\bonline\b|en l[ií]nea|sede electr|electr[oó]nica|telem[aá]tic|portal|plataforma|p[aá]gina web", re.I)),
        ("papel", re.compile(r"\bpapel\b|postal|impres|triplicado|cuadruplicado|\bcopias\b|\bejemplares\b|registro general|certificado|presencial|en mano|encuadernad", re.I)))


def fecha_larga(value):
    day = iso_date(value, "deadline")
    return f"{day.day} de {MESES[day.month - 1]} de {day.year}"


def importe(item):
    """El mayor importe que dicen las bases, en euros (o dólares): «2.000 € y 500 €» son 2.000."""
    return max((int((a or b).replace(".", "")) for a, b in IMPORTE.findall(item.get("prize") or "")), default=0)


def premio_facetas(item):
    texto, mayor = item.get("prize") or "", importe(item)
    out = [next(v for v, _t, desde in PREMIOS if mayor >= desde)] if mayor else ["sin-importe"]
    return out + (["publicacion"] if re.search(r"publicaci|edici[oó]n de la obra|editorial", texto, re.I) else [])


def participa_facetas(item):
    texto = item.get("eligibility") or ""
    residentes = bool(RESIDENTES.search(texto))
    out = (["residentes"] if residentes else ["cualquier-pais"] if CUALQUIER_PAIS.search(texto) else []) + (["menores"] if MENORES.search(texto) else [])
    return out or ["sin-requisitos"]


def envio_facetas(item):
    texto = NO_ENVIO.sub("", item.get("submission_mode") or "")
    return [via for via, patron in VIAS if patron.search(texto)] or ["sin-envio"]


def genero_facetas(item):
    return families_for(item["genres"], FAMILIES) or [SIN_FAMILIA[0]]


def facetas(item):
    """{faceta: [valores]} de una convocatoria: lo que filtra el panel."""
    return {"genero": genero_facetas(item), "premio": premio_facetas(item), "participa": participa_facetas(item), "envio": envio_facetas(item), "modalidad": ["tipo-" + item["type"]]}


NOTA_AUTOMATICA = re.compile(r"Alta automática: .*?\) el (?P<dia>[^.]+)\. Descubierta en (?P<fuente>.+?)\. Lee las bases completas[^.]*\.\s*")


def notas(item):
    """La nota para quien lee. La del alta automática se queda en la fecha de comprobación y en la fuente; Convoca (CC BY 4.0) obliga a citarla."""
    nota = item.get("editorial_note") or ""
    m = NOTA_AUTOMATICA.search(nota)
    if not m:
        return [("Nota", nota)]
    fuente = m["fuente"].replace("convocaliteraria.com, ", "")
    return [("Nota", NOTA_AUTOMATICA.sub("", nota).strip()), ("Comprobado", f"el {m['dia']}. Fuente: {fuente}")]


def frase(texto):
    texto = str(texto or "").strip()
    return texto if not texto or texto[-1] in ".!?…»" else texto + "."


def etiquetas(item):
    """Hasta dos géneros tal como los declaran las bases; cada uno filtra por su familia. Con la ruta delante: `#genero=…` a solas es para Pa11y un ancla sin destino."""
    chips = []
    for tag in item["genres"][:2]:
        familia = (families_for([tag], FAMILIES) or [SIN_FAMILIA[0]])[0]
        chips.append(f'<li><a href="{RUTA}#genero={esc(familia)}">{esc(tag[:1].upper() + tag[1:])}</a></li>')
    return "".join(chips)


SIN_CONFIRMAR = ("Sin confirmar", "datos de Convoca (CC BY 4.0), que no enlaza las bases oficiales. Confírmalos con quien convoca antes de enviar nada.")


def card(item, expired=False, watch=False, unconfirmed=False):
    """Tarjeta del catálogo con la fecha de cierre en el lugar de la portada."""
    deadline = "" if watch else item["deadline"]
    clase = "watch" if watch else "expired" if expired else "unconfirmed" if unconfirmed else ""
    que, boton = ("Ficha", "Ver en Convoca") if unconfirmed else ("Bases", "Ver bases")
    name = esc(item["title"])
    bases = f'href="{esc(item["source_url"])}" target="_blank" rel="noopener noreferrer"'
    if watch:
        estado, cuando = WATCH_LABEL[item.get("watch_kind", "announced")], esc(item.get("expected_window") or "Fecha aún no publicada")
        corta = "Por anunciar"
        hoja = '<span class="concurso-hoja concurso-hoja--sin-fecha" aria-hidden="true"><small>Plazo</small><b>?</b><small>por anunciar</small></span>'
    else:
        day = iso_date(deadline, "deadline")
        estado = "Cerrado" if expired else SIN_CONFIRMAR[0] if unconfirmed else "Abierto"
        cuando = f'{"Cerró" if expired else "Cierra"} el <time datetime="{esc(deadline)}">{fecha_larga(deadline)}</time>'
        corta = f'{"Cerró" if expired else "Cierra"} {day.day} {MESES[day.month - 1][:3]}'
        hoja = f'<span class="concurso-hoja" aria-hidden="true"><small>{MESES[day.month - 1]}</small><b>{day.day}</b><small>{day.year}</small></span>'
    attrs = {"book-id": item["id"], "title": item["title"], "publisher": item["organizer"], "sort-name": item["title"].casefold(),
             "search": " ".join(filter(None, (item["title"], item["organizer"], item["type"], *item["genres"], item.get("prize"), item.get("eligibility"), item.get("submission_mode")))),
             "categories": " ".join(v for valores in facetas(item).values() for v in valores), "cierre": deadline, "published": deadline,
             "premio": importe(item) or "", "type": item["type"], "genres": "|".join(item["genres"]).lower(), "verified-at": item["verified_at"]}
    data = "".join(f' data-{k}="{esc(v)}"' for k, v in attrs.items() if v != "" or k == "cierre")
    lineas = [("Premio", item.get("prize"))] if item.get("prize") else []
    detalle = [SIN_CONFIRMAR if unconfirmed else ("", ""), ("Situación", item.get("status_note")), ("Quién puede participar", item.get("eligibility")), ("Cómo presentarse", item.get("submission_mode")),
               *notas(item), ("Referencia", item.get("reference_note"))]
    premio = "".join(f'<p class="concurso-premio">{"" if v.lower().startswith("premio") else f"<span>{t}:</span> "}{esc(v)}</p>' for t, v in lineas)
    texto = " ".join(f"<strong>{t}:</strong> {esc(frase(v))}" for t, v in detalle if v)
    return (f'<li class="catalogue-card radar-card{" radar-card--" + clase if clase else ""}" data-catalogue-book data-radar-item{f""" data-radar-kind="{clase}" """.rstrip() if clase else ""}{data} data-card="libro">'
            f'<a class="catalogue-card__cover" {bases} aria-label="{que} de {name} (otra pestaña)">{hoja}</a><div>'
            f'<p class="eyebrow catalogue-when"><span class="catalogue-date" data-radar-fecha data-corta="{corta}">{cuando}</span><span class="concurso-estado" data-radar-status{f""" data-abierto="{SIN_CONFIRMAR[0]}" """.rstrip() if unconfirmed else ""}>{esc(estado)}</span></p>'
            f'<h3><a {bases}>{name}</a></h3><p class="catalogue-author">{esc(item["organizer"])}</p>{premio}'
            f'<ul class="catalogue-tags catalogue-tags--compact">{etiquetas(item)}</ul>'
            + (f'<details class="concurso-detalle"><summary aria-label="Requisitos y envío de {name}"><span class="catalogue-card__description">{texto}</span></summary></details>' if texto
               else '<p class="catalogue-card__description">Requisitos y forma de envío, en las bases oficiales.</p>')
            + f'<div class="catalogue-card__actions"><a class="catalogue-buy-link catalogue-card__buy" data-radar-source data-radar-source-type="{esc(item["type"])}" {bases}'
            f' aria-label="{f"Ver {name} en Convoca" if unconfirmed else f"Ver las bases de {name}"} (otra pestaña)">{boton} <span aria-hidden="true">↗</span></a></div></div></li>')


def watch_card(item):
    return card(item, watch=True)


def watch_items(items, today):
    visible = []
    for item in items:
        if not item.get("published"):
            continue
        verified = iso_date(item["verified_at"], "verified_at")
        if verified <= today and today - verified <= timedelta(days=STALE_DAYS):
            visible.append(item)
    return sorted(visible, key=lambda item: item["title"].casefold())


def active_items(items, today):
    active = [item for item in items if item.get("published") and state(item, today) in {"open", "closing_soon"}]
    return sorted(active, key=lambda item: item["deadline"])


def expired_items(items, today):
    """Convocatorias cerradas que la pagina sigue mostrando, bajo peticion.

    El estado se deriva de la fecha, no de un campo: el dia que el plazo pasa,
    la siguiente regeneracion mueve la ficha de «En plazo» a «Vencidas» sin
    que nadie edite nada. La verificacion caducada no las saca de aqui -- en
    una convocatoria cerrada no hay nada que volver a verificar -- pero sigue
    sacando de la lista activa a las que estan en plazo.
    """
    expired = [
        item for item in items
        if item.get("published")
        and state(item, today) == "expired"
        and (today - iso_date(item["deadline"], "deadline")).days <= EXPIRED_WINDOW_DAYS
    ]
    return sorted(expired, key=lambda item: item["deadline"], reverse=True)

SORTS = (("editorial", "Cierran antes"), ("premio_desc", "Premio · de mayor a menor"), ("nombre", "Nombre · A–Z"))
PREGUNTAS = (
    ("¿Cómo se elige lo que aparece aquí?", "Salvo las marcadas «Sin confirmar», cada convocatoria se comprueba con sus bases o con la web de quien la organiza: fecha límite, premio, requisitos y forma de envío. La que lleva más de 30 días sin volver a comprobarse se retira hasta que se revisa."),
    ("¿Qué significa «Sin confirmar»?", "Que solo conocemos el concurso por Convoca, un recopilador, y su ficha no enlaza las bases oficiales. Puede tener algún dato cambiado: escribe a quien lo convoca antes de enviar tu obra."),
    ("¿Qué pasa cuando se cierra el plazo?", "Sale de la lista el mismo día. Las que cerraron en el último año se pueden ver con «Incluir cerrados»: casi todas vuelven a convocarse y sus bases sirven para prepararse."),
    ("¿Hay que pagar por participar?", "La mayoría de los concursos literarios son gratuitos. Si las bases piden una cuota de inscripción, léelas con calma antes de enviar nada."),
    ("¿Quién organiza estos concursos?", "Ayuntamientos, diputaciones, editoriales, fundaciones y asociaciones. Esta web no organiza ninguno ni recibe obras: el envío se hace siempre como digan las bases oficiales."),
)


def filtros(items):
    """Panel del catálogo con las facetas de los concursos; los recuentos son los de la vista por defecto."""
    counts, usados = {}, set()
    for item, abierto in items:
        for faceta, valores in facetas(item).items():
            for v in valores:
                usados.add((faceta, v))
                if abierto:
                    counts[faceta, v] = counts.get((faceta, v), 0) + 1
    grupo = lambda key, label, options, opened=False: facet_group(key, label, [(v, t) for v, t in options if (key, v) in usados], opened, counts) if any((key, v) in usados for v, _t in options) else ""
    familias = [(f["id"], f["label"]) for f in FAMILIES] + [SIN_FAMILIA]
    panel = (grupo("genero", "Género", familias) + grupo("premio", "Premio", [(v, t) for v, t, _n in PREMIOS] + [("publicacion", "Incluye publicación"), ("sin-importe", "Sin importe en las bases")])
             + grupo("participa", "Quién puede participar", PARTICIPA) + grupo("envio", "Cómo se envía", ENVIO)
             + grupo("modalidad", "Tipo de convocatoria", [("tipo-" + t, t.capitalize()) for t in sorted(ALLOWED_TYPES)]))
    vivos = sorted(((v, t) for v, t in familias if counts.get(("genero", v), 0)), key=lambda x: (-counts["genero", x[0]], normalize(x[1])))
    chips = "".join(f'<label class="catalogue-show-only__item"><input type="checkbox" value="{esc(v)}" data-show-only data-facet-for="genero" disabled><span>{esc(t)}</span></label>' for v, t in vivos)
    fila = f'<fieldset class="catalogue-show-only catalogue-show-only--grandes" data-catalogue-show-only><legend class="sr-only">Género</legend>{chips}</fieldset>' if len(vivos) > 1 else ""
    buscador = search_box("Buscar por concurso, convocante o género", "Concurso, convocante o género").replace('data-filter="q"', 'data-filter="q" data-radar-search')
    return filter_panel(buscador, panel, date_fields(("Cierra desde", "Cierra hasta"), "Fecha de cierre"), fila)


def render_page_body(items, today, watchlist=None, unconfirmed=None):
    active, watch, expired = active_items(items, today), watch_items(watchlist or [], today), expired_items(items, today)
    dudosas = active_items(unconfirmed or [], today)
    abiertas = active + watch + dudosas
    en_plazo = sorted([(i, False) for i in active] + [(i, True) for i in dudosas], key=lambda x: x[0]["deadline"])  # todas por fecha de cierre
    total = len(abiertas) + len(expired)
    cards = "\n".join([*(card(item, unconfirmed=duda) for item, duda in en_plazo), *(watch_card(item) for item in watch), *(card(item, expired=True) for item in expired)])
    cuenta = f'{miles(len(abiertas))} {"concurso" if len(abiertas) == 1 else "concursos"}'
    schema = json.dumps({
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "Concursos literarios para escritores",
        "description": DESCRIPTION,
        "url": CANONICAL,
        "inLanguage": "es",
        "dateModified": today.isoformat(),
        "isPartOf": {"@id": "https://davidportodiaz.com/#website"},
        "breadcrumb": {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Inicio", "item": "https://davidportodiaz.com/"},
                {"@type": "ListItem", "position": 2, "name": "Escritores", "item": "https://davidportodiaz.com/herramientas/"},
                {"@type": "ListItem", "position": 3, "name": "Concursos", "item": CANONICAL},
            ],
        },
        "mainEntity": {
            "@type": "ItemList",
            "name": "Concursos literarios con el plazo abierto",
            "numberOfItems": len(active),
            "itemListElement": [{"@type": "ListItem", "position": i, "name": f'{item["title"]} (cierra el {fecha_larga(item["deadline"])})', "url": item["source_url"]} for i, item in enumerate(active, 1)],
        },
    }, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    vistas = ('<nav class="catalogue-views" aria-label="Vistas de concursos" data-catalogue-views>'
              + view_switch("Incluir cerrados", "Añade los concursos que cerraron en el último año") + "</nav>") if expired else ""
    estado = ('<select hidden aria-label="Vista de concursos" name="estado" data-filter="estado" form="catalogue-search-form" disabled><option value="">Abiertos</option>'
              '<option value="publicados">Solo abiertos</option><option value="proximos">Cerrados</option><option value="todos" data-chip="Abiertos y cerrados">Todos</option></select>')
    vacio = '<p data-radar-empty>No hay oportunidades verificadas activas ahora mismo.</p>' if not active else ""
    preguntas = "".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in PREGUNTAS)
    # El header/dialog de abajo son placeholders minimos: apply_shell() en
    # build-site-shell.py los sustituye por completo (via HEADER_RE/DIALOG_RE)
    # antes de que inject_shell_auto() devuelva el HTML, asi que cualquier
    # contenido real de aqui se descarta sin llegar nunca a escribirse a
    # disco. Mantenerlos vacios evita otra copia a mano de cabecera/Explorar
    # -- ver scripts/site_shell.py.
    return f'''<!DOCTYPE html>
<html lang="es" class="v1" data-radar-page>
<head>
  <meta charset="UTF-8" />
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; connect-src 'self'; img-src 'self' data:; style-src 'self'; font-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'; frame-src 'none'">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="robots" content="index,follow,max-image-preview:large">
  <title>{TITLE}</title>
  <meta name="description" content="{DESCRIPTION}">
  <meta property="og:title" content="{TITLE}">
  <meta property="og:description" content="{DESCRIPTION}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="{CANONICAL}">
  <meta property="og:image" content="{SHARE_IMAGE}">
  <meta property="og:image:width" content="{SHARE_IMAGE_WIDTH}">
  <meta property="og:image:height" content="{SHARE_IMAGE_HEIGHT}">
  <meta property="og:image:alt" content="{TITLE}">
  <meta property="og:locale" content="es_ES">
  <meta property="og:site_name" content="David Porto Díaz">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{TITLE}">
  <meta name="twitter:description" content="{DESCRIPTION}">
  <meta name="twitter:image" content="{SHARE_IMAGE}">
  <meta name="twitter:image:alt" content="{TITLE}">
  <meta name="theme-color" content="#ffffff" />
  <link rel="canonical" href="{CANONICAL}">
  <link rel="icon" href="/favicon.ico" sizes="any" />
  <link rel="apple-touch-icon" href="/assets/david-porto-favicon.png" />
  <link rel="manifest" href="/manifest.json" />

  <link rel="stylesheet" href="/assets/v1-fonts.css?v=3" />
  <link rel="stylesheet" href="/assets/v1-tokens.css?v=4" />
  <link rel="stylesheet" href="/assets/v1-base.css?v=3" />
  <!-- v1-shell-preload:start (generated by scripts/add_v1_shell_preloads.py -- do not edit by hand) -->
  <link rel="preload" as="style" href="/assets/v1-shell-base.css?v=16" />
  <link rel="preload" as="style" href="/assets/v1-shell-lrb-v2.css?v=6" />
  <link rel="preload" as="style" href="/assets/v1-lrb-material-v2.css?v=1" />
  <link rel="preload" as="style" href="/assets/v1-home-editorial-v3.css?v=1" />
  <link rel="preload" as="style" href="/assets/v1-editorial-interior-v4.css?v=4" />
  <link rel="preload" as="style" href="/assets/v1-editorial-interactions-v4.css?v=1" />
  <link rel="preload" as="style" href="/assets/v1-site-cohesion-v6.css?v=2" />
  <link rel="preload" as="style" href="/assets/v1-reflow-hardening-v7.css?v=1" />
  <link rel="preload" as="style" href="/assets/v1-text-resilience-v8.css?v=1" />
  <!-- v1-shell-preload:end -->
  <link rel="stylesheet" href="/assets/v1-shell.css?v=23" />
  <link rel="stylesheet" href="/assets/v1-components.css?v=3" />
  <link rel="stylesheet" href="/assets/v1-families.css?v=2" />
  <link rel="stylesheet" href="/assets/v1-tools.css?v=7" />
  <link rel="stylesheet" href="/assets/reading-catalogue.css?v=120">
  <link rel="stylesheet" href="/assets/radar-convocatorias.css?v=8">
  <script defer src="/assets/reading-catalogue.js?v=117"></script>
  <script type="application/ld+json">{schema}</script>
</head>
<body data-back-to-top>
  <a href="#contenido" class="skip-link">Saltar al contenido</a>

  <header class="site-header" data-header></header>

  <dialog class="explore-dialog" id="explore-dialog" aria-labelledby="explore-title" data-explore-dialog></dialog>

  <main id="contenido" tabindex="-1" class="v1-main recommendations-hub reading-catalogue concursos-hub" data-reading-catalogue data-catalogue-total="{total}" data-catalogue-page-size="{PAGE_SIZE}" data-catalogue-base="/convocatorias-escritores/" data-noun-one="concurso" data-noun-many="concursos" data-catalogue-market="off" data-family="recomendaciones">
    <header class="catalogue-heading"><h1>Concursos literarios</h1></header>
    <section class="catalogue-section" id="catalogo" aria-label="Buscar concursos"><div class="catalogue-layout">{filtros([(i, True) for i in abiertas] + [(i, False) for i in expired])}
      <div class="catalogue-main"><div class="catalogue-results-head">{vistas}<div class="catalogue-results-controls">{estado}{sort_select(SORTS)}</div>
        <div class="catalogue-count-line"><p role="status" aria-live="polite" data-catalogue-count data-radar-count>{cuenta}</p><button type="button" class="catalogue-clear-link" data-catalogue-clear data-radar-clear hidden>Eliminar filtros</button></div>
        <div class="catalogue-active" data-catalogue-active hidden></div></div>
        <h2 class="sr-only">Los concursos</h2>{vacio}
        <ul class="catalogue-grid" data-radar-grid>
{cards}
        </ul>
        <div class="catalogue-empty" data-catalogue-empty data-radar-filter-empty{'' if not total else ' hidden'}><h2>No hay concursos con estos filtros</h2><p>Prueba con otros filtros o elimina los que tienes puestos.</p></div>
        <noscript><p>La lista completa y sus bases siguen visibles. Los filtros y la búsqueda necesitan JavaScript.</p></noscript>
      </div></div></section>
    <p class="catalogue-intro">Concursos literarios, premios, becas y envíos de manuscritos con el plazo abierto, comprobados con sus bases oficiales. Confirma siempre las condiciones en la fuente antes de enviar tu obra. Parte de los datos viene de <a href="https://convocaliteraria.com/" target="_blank" rel="noopener noreferrer">Convoca Literaria</a>, con licencia <a href="https://creativecommons.org/licenses/by/4.0/deed.es" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>, y de la Base de Datos Nacional de Subvenciones; aquí se resumen y se ordenan.</p>
    <p><a class="text-action" data-radar-calendar href="/convocatorias-escritores/deadlines.ics" download="convocatorias-escritores.ics">Añadir las fechas a mi calendario</a> · <a class="text-action" href="/herramientas/">Herramientas para escritores</a></p>
    <section class="catalogue-faq" aria-label="Preguntas frecuentes"><h2>Preguntas frecuentes</h2>{preguntas}</section>
    <nav class="book-breadcrumb" aria-label="Ruta de navegación"><ol><li><a href="/">Inicio</a></li><li><a href="/herramientas/">Escritores</a></li><li aria-current="page">Concursos</li></ol></nav>
  </main>

  <footer class="site-footer"></footer>

  <script defer src="/assets/v1-shell.js?v=58"></script>
  <script src="/assets/radar-convocatorias.js?v=11" defer></script>
</body>
</html>'''


def ics_escape(value):
    # RFC 5545 TEXT must escape logical newlines, not leak bare CR bytes.
    normalized = str(value).replace("\r\n", "\n").replace("\r", "\n")
    return normalized.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")

def fold_ics_line(line):
    chunks = []
    current = ""
    for char in line:
        candidate = current + char
        if len(candidate.encode("utf-8")) > 75:
            chunks.append(current)
            current = " " + char
        else:
            current = candidate
    chunks.append(current)
    return "\r\n".join(chunks)

def build_ics(items, today):
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//David Porto Diaz//Radar escritores//ES",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Convocatorias para escritores",
    ]
    for item in active_items(items, today):
        deadline = iso_date(item["deadline"], "deadline")
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{item['id']}@davidportodiaz.com",
            # RFC 5545 requires DTSTAMP on each VEVENT. Pin it to the last
            # verified civil date (UTC midnight) rather than the runner clock:
            # unchanged source evidence must regenerate identical bytes.
            f"DTSTAMP:{iso_date(item['verified_at'], 'verified_at'):%Y%m%d}T000000Z",
            f"DTSTART;VALUE=DATE:{deadline:%Y%m%d}",
            f"DTEND;VALUE=DATE:{deadline + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{ics_escape(item['title'])}",
            f"DESCRIPTION:{ics_escape(item['organizer'])}",
            f"URL:{item['source_url']}",
            "END:VEVENT",
        ])
    lines.extend(["END:VCALENDAR", ""])
    return "\r\n".join(fold_ics_line(line) for line in lines)

def public_json(items, today, watchlist=None, unconfirmed=None):
    # "items" sigue significando lo mismo que el primer dia -- lo que esta en
    # plazo -- para no romper a nadie que ya lo consuma. Las cerradas van en su
    # propia clave, con su fecha, para que se puedan distinguir sin adivinar.
    payload = {
        "generated_for": today.isoformat(),
        "items": active_items(items, today),
        "watchlist": watch_items(watchlist or [], today),
        "unconfirmed": active_items(unconfirmed or [], today),
        "expired": expired_items(items, today),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"

def load_items(path, key="items"):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise ValueError("dataset: se esperaba objeto con items[]")
    items = payload.get(key, [])
    if not isinstance(items, list):
        raise ValueError(f"dataset: {key} debe ser una lista")
    ids = set()
    for item in items:
        validate(item)
        if item["id"] in ids:
            raise ValueError(f"id duplicado: {item['id']}")
        ids.add(item["id"])
    return items

def load_watchlist(path):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    watch = payload.get("watchlist", [])
    if not isinstance(watch, list):
        raise ValueError("dataset: watchlist debe ser una lista")
    ids = set()
    for item in watch:
        validate_watch(item)
        if item["id"] in ids:
            raise ValueError(f"id watchlist duplicado: {item['id']}")
        ids.add(item["id"])
    return watch


def ensure_disjoint_ids(items, watchlist):
    item_ids = {item["id"] for item in items}
    watch_ids = {item["id"] for item in watchlist}
    overlapping_ids = sorted(item_ids & watch_ids)
    if overlapping_ids:
        raise ValueError(f"dataset: ids repetidos entre items y watchlist: {overlapping_ids}")


def acotar(ruta):
    """--data y --out, solo dentro del repo o del temporal (Sonar S8707: ruta de argv sin acotar)."""
    real = Path(ruta).resolve()
    for base in (Path(__file__).resolve().parents[1], os.environ.get("RUNNER_TEMP"), tempfile.gettempdir()):
        if base and real.is_relative_to(Path(base).resolve()):
            return real
    raise SystemExit(f"build-radar-opportunities: {ruta} fuera del repo y del temporal")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--today", default=site_today().isoformat())
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = acotar(args.data)
    items = load_items(data)
    watchlist = load_watchlist(data)
    unconfirmed = load_items(data, "unconfirmed")
    ensure_disjoint_ids(items, watchlist)
    ensure_disjoint_ids(items + watchlist, unconfirmed)
    today = iso_date(args.today, "today")
    if args.check:
        states = {name: sum(state(item, today) == name and item.get("published") for item in items) for name in ("open", "closing_soon", "stale", "expired")}
        print(f"OK items={len(items)} active={states['open'] + states['closing_soon']} watch={len(watch_items(watchlist, today))} stale={states['stale']} expired={states['expired']}")
        return
    out = acotar(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(build_html(items, today, watchlist, unconfirmed), encoding="utf-8", newline="\n")
    (out / "opportunities.json").write_text(public_json(items, today, watchlist, unconfirmed), encoding="utf-8", newline="\n")
    (out / "deadlines.ics").write_text(build_ics(items, today), encoding="utf-8", newline="")
    active = len(active_items(items, today))
    watch = len(watch_items(watchlist, today))
    expired = len(expired_items(items, today))
    print(f"built active={active} watch={watch} expired={expired} hidden={len(items) - active - expired}")

def build_html(items, today, watchlist=None, unconfirmed=None):
    """Pagina completa del radar, con el shell generado desde el contrato.

    El shell ya no vive en la plantilla de este fichero: lo pone
    scripts/build-site-shell.py desde data/navigation.json, igual que en el
    resto del sitio. Ver scripts/site_shell.py.
    """
    html = inject_shell_auto(render_page_body(items, today, watchlist, unconfirmed))
    # Una seccion vacia (sin vigilancia, sin activas) deja la linea de su
    # sangria sola; `git diff --check` la rechaza y el refresco nocturno
    # no publicaba (19/11). Se limpia toda linea, no el caso concreto.
    return "\n".join(line.rstrip() for line in html.split("\n"))


if __name__ == "__main__":
    main()
