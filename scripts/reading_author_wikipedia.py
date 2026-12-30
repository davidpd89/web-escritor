"""Nota biográfica breve desde Wikipedia (es) para autores sin ficha biográfica editorial.

API REST pública de resumen de página; sin claves ni modelos. Se acepta un resultado solo si:
  - es un artículo normal (no desambiguación) cuyo título coincide con el nombre del autor;
  - su descripción corta nombra una ocupación literaria o afín (evita homónimos);
  - el extracto es lo bastante largo y se recorta por frases a un máximo de 600 caracteres.
El texto se atribuye a Wikipedia con enlace al artículo (licencia CC BY-SA 4.0).
"""
from __future__ import annotations

import json
import re
import time
from datetime import date
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from reading_intake_core import normalize_text

AGENT = 'DavidPortoReadingCatalogue/1.0 (+https://davidportodiaz.com)'
API = 'https://es.wikipedia.org/api/rest_v1/page/summary/'
OCCUPATION = re.compile(
    r'\b(escritor|escritora|novelista|autor|autora|poeta|poetisa|periodista|dramaturgo|dramaturga|guionista|'
    r'historiador|historiadora|ensayista|ilustrador|ilustradora|cocinero|cocinera|chef|nutricionista|'
    r'psiquiatra|psic[oó]log[oa]|neurocirujano|neurocirujana|divulgador|divulgadora|m[eé]dico|m[eé]dica|'
    r'traductor|traductora|cr[ií]tico|cr[ií]tica|presentador|presentadora|investigador|investigadora|'
    r'mangaka|historietista|dibujante|creador|creadora|fil[oó]sof[oa]|economista|'
    r'profesor|profesora|cient[ií]fic[oa]|bi[oó]log[oa]|f[ií]sic[oa]|qu[ií]mic[oa]|abogad[oa])\b', re.I)
MAX_CHARS = 600
MIN_CHARS = 60
# El resumen llega a veces con las frases pegadas al quitar las notas («boliviano.Su obra», Alcides Arguedas, 29/12).
PEGADAS = re.compile(r'(?<=[a-záéíóúüñ]{2}|\d{2}|.[)»”])\.(?=[¿¡«“]?[A-ZÁÉÍÓÚÑ][a-záéíóúüñ ])')


def clean_extract(text: str) -> str:
    text = re.sub(r'\s*\[[0-9a-z ]{1,4}\]', '', ' '.join(str(text).split()))
    text = PEGADAS.sub('. ', text)
    if len(text) <= MAX_CHARS:
        return text
    cut = text[:MAX_CHARS]
    sentence = max(cut.rfind('. '), cut.rfind('.” '), cut.rfind('.» '))
    return (cut[:sentence + 1] if sentence >= MIN_CHARS else cut.rsplit(' ', 1)[0] + '…').strip()


def _bio(response: dict) -> dict | None:
    page = ((response.get('content_urls') or {}).get('desktop') or {}).get('page', '')
    if not re.fullmatch(r'https://es\.wikipedia\.org/wiki/[^\s?#]+', page):
        return None
    extract = clean_extract(response.get('extract', ''))
    if len(extract) < MIN_CHARS:
        return None
    return {'biografia_breve': extract, 'biografia_fuente_url': page, 'biografia_fuente_nombre': 'Wikipedia'}


def select_bio_by_qid(qid: str, response: dict) -> dict | None:
    """Biografía del artículo enlazado desde el elemento de Wikidata del autor: la identidad la da el Q-id (el
    resumen trae `wikibase_item`), no el título ni la ocupación. 05/12: el filtro por título y ocupación dejaba
    fuera a mangakas, filósofos o autores con el artículo titulado con su nombre completo."""
    if not qid or not isinstance(response, dict) or response.get('type') != 'standard':
        return None
    if response.get('wikibase_item') != qid:
        return None
    return _bio(response)


def select_wikipedia_bio(name: str, response: dict) -> dict | None:
    """Valida un resumen de Wikipedia para `name`; devuelve datos de biografía o None."""
    if not isinstance(response, dict) or response.get('type') != 'standard':
        return None
    title = str(response.get('title', ''))
    if normalize_text(title) != normalize_text(name):
        return None
    if not OCCUPATION.search(str(response.get('description', ''))):
        return None
    return _bio(response)


class WikipediaSummaries:
    """Cliente mínimo: una petición por nombre, pausa entre peticiones y parada ante errores."""

    def __init__(self, delay=1.0, budget=10, opener=urlopen):
        self.delay, self.budget, self.opener = delay, budget, opener
        self.requests, self.last, self.unavailable = 0, 0.0, False

    def __call__(self, name: str) -> dict | None:
        if self.unavailable or self.requests >= self.budget:
            return None
        pause = self.delay - (time.monotonic() - self.last)
        if pause > 0:
            time.sleep(pause)
        self.last = time.monotonic()
        self.requests += 1
        request = Request(API + quote(name.replace(' ', '_'), safe=''), headers={'User-Agent': AGENT, 'Accept': 'application/json'})
        try:
            with self.opener(request, timeout=15) as response:
                return json.loads(response.read(400_000).decode('utf-8'))
        except HTTPError as exc:
            if exc.code == 404:
                return None  # Sin artículo: caso normal, no detiene al resto.
            self.unavailable = True
            return None
        except (OSError, ValueError):
            self.unavailable = True
            return None


def fill_missing_bios(authors: dict, lookup, today: str, *, max_authors=7) -> int:
    """Rellena autores bibliográficos sin biografía; las biografías manuales no se tocan."""
    changed = 0
    for author in authors['autores']:
        if changed >= max_authors or getattr(lookup, 'unavailable', False):
            break
        if author.get('tipo') != 'bibliografico' or author.get('biografia_breve'):
            continue
        last = author.get('biografia_ultimo_intento', '')
        if last and (date.fromisoformat(today) - date.fromisoformat(last)).days < 30:
            continue  # Un autor sin artículo se vuelve a probar como mucho una vez al mes.
        found = select_wikipedia_bio(author['nombre'], lookup(author['nombre']) or {})
        author['biografia_ultimo_intento'] = today
        if found:
            author.update(found, biografia_fecha_revision=today)
            changed += 1
    return changed


def fill_bios_by_qid(authors: dict, eswiki_titles, lookup, report: dict, today: str, *, stop=lambda: False,
                     recheck_days=30) -> int:
    """Biografías de los autores bibliográficos ya casados con Wikidata y sin biografía: título del artículo de
    es.wikipedia por el enlace del elemento (`eswiki_titles(qids) -> {qid: título}`) y resumen validado por Q-id.
    El último intento se anota en el informe de Wikidata (`report[slug]['biografia']`), no en la ficha: un autor
    sin artículo se vuelve a mirar como mucho una vez cada `recheck_days`. Sin tope propio: lo para `stop()`."""
    limit = date.fromisoformat(today).toordinal() - recheck_days
    pending = [a for a in authors['autores'] if a.get('tipo') == 'bibliografico' and not a.get('biografia_breve')
               and a.get('wikidata')
               and date.fromisoformat((report.get(a['slug']) or {}).get('biografia') or '0001-01-01').toordinal() <= limit]
    changed = 0
    for start in range(0, len(pending), 50):
        if stop() or getattr(lookup, 'unavailable', False):
            break
        batch = pending[start:start + 50]
        titles = eswiki_titles([a['wikidata'] for a in batch])
        for author in batch:
            if stop() or getattr(lookup, 'unavailable', False):
                return changed
            title = titles.get(author['wikidata'])
            found = select_bio_by_qid(author['wikidata'], lookup(title) or {}) if title else None
            if getattr(lookup, 'unavailable', False):
                return changed  # un 429 o una caída no cuenta como «sin artículo»: se reintenta la próxima pasada
            report.setdefault(author['slug'], {})['biografia'] = today
            if found:
                author.update(found, biografia_fecha_revision=today)
                changed += 1
    return changed
