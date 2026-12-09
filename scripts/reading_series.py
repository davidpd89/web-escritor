"""Sagas en orden a partir del título (D3, piloto).

Amazon y las editoriales escriben la serie y la entrega entre paréntesis: «Casa de cielo y aliento (Ciudad Medialuna 2)»,
«Twisted Love (Serie Twisted, 1)». Un paréntesis con número no basta (años, «Grade 5», «+14», colecciones numeradas
sueltas): solo hay serie si al menos dos libros del mismo autor comparten el nombre con números distintos. Con esa
regla las 93 series del catálogo del 09/12/2026 (262 libros) eran todas correctas a mano.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

_NUM = r'(?:n\.?º\s*|núm\.?\s*|vol\.?\s*|libro\s+|tomo\s+|#)?0?(\d{1,2})(?:/\d{1,2})?'
_RX = re.compile(r'\(\s*([^()\d]*?[^\W\d][^()\d]*?)\s*[,.:\-]?\s*' + _NUM + r'\s*\)', re.I)
_BAD = re.compile(r'^(?:edici[oó]n|modules?|grade|nivel|volumen|tomo|libro|vol|parte)$|\+$', re.I)
_COLLECTION = re.compile(r'\b(?:biblioteca|colecci[oó]n|obras completas|pack|estuche)\b', re.I)
_PAREN = re.compile(r'\([^()]*\)')
_PREFIX = re.compile(r'^(?:(?:la|el|los|las)\s+)?(?:saga|serie|series|trilogia|bilogia|tetralogia|ciclo)\s+'
                     r'(?:de\s+(?:(?:la|los|las|el)\s+)?)?')


def _clean(name):
    return re.sub(r'\s+', ' ', re.sub(r'\[[^\]]*\]', '', name)).strip(' ,.:-')


def _norm(name):
    s = unicodedata.normalize('NFKD', _clean(name).lower())
    s = _PREFIX.sub('', ''.join(c for c in s if not unicodedata.combining(c)))
    s = re.sub(r'\s+(?:series|saga|serie)$', '', s)
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def _match(title):
    for m in _RX.finditer(title or ''):
        name, n = _clean(m.group(1)), int(m.group(2))
        if name and n and not _BAD.search(name) and _norm(name):
            return m, name, n
    return None


def entry(title):
    """(nombre de la serie tal como viene, número de entrega) o None."""
    found = _match(title)
    return found and found[1:]


def work(title):
    """El título de la obra: lo anterior al paréntesis de la serie, sin los paréntesis de edición que Amazon mete antes
    («Marfil (edición limitada · Black Friday) (Edición película) (Enfrentados 1)» → «Marfil»)."""
    found = _match(title)
    if not found:
        return title
    out = re.sub(r'\s+', ' ', _PAREN.sub(' ', title[:found[0].start()])).strip(' -–—:.,;')
    return out or title


def _doubtful(rows):
    """Grupo que no se publica (se aparta, no se corrige): la serie es una colección o pack editorial numerado del mismo
    autor («Obras completas Valle-Inclán 2»; «(Biblioteca Alice Kellen)» detrás es el sello y no cuenta), o dos
    obras distintas con el mismo número (revisión GPT 09/12/2026)."""
    if any(_COLLECTION.search(name) for (name, _), _ in rows):
        return True
    works = {}
    for (_, n), b in rows:
        works.setdefault(n, set()).add(_norm(work(b.get('titulo') or '')))
    return any(len(w) > 1 for w in works.values())


def build_index(books):
    """id del libro → {'nombre', 'libros': [(n, libro), ...]} para las series con al menos dos entregas distintas."""
    groups = {}
    for b in books:
        e = entry(b.get('titulo'))
        if e:
            groups.setdefault((_norm(e[0]), frozenset(b.get('autores') or ())), []).append((e, b))
    index = {}
    for rows in groups.values():
        if len({n for (_, n), _ in rows}) < 2 or _doubtful(rows):
            continue
        names = Counter(name for (name, _), _ in rows)
        nombre = min(names, key=lambda x: (-names[x], len(x), x))
        serie = {'nombre': nombre, 'libros': sorted(((n, b) for (_, n), b in rows), key=lambda r: (r[0], r[1]['id']))}
        for _, b in rows:
            index[b['id']] = serie
    return index


def ordered(serie, book):
    """Una edición por entrega, en orden; en la entrega del libro, el propio libro.

    Entre varias ediciones de otra entrega se prefiere el mismo formato que el libro mirado y, después, el título más
    corto (la edición corriente frente a la «edición limitada · Black Friday»)."""
    own = next((n for n, b in serie['libros'] if b['id'] == book['id']), None)
    best = {}
    for n, b in serie['libros']:
        if n == own:
            best[n] = book
            continue
        rank = (b.get('formato_edicion') != book.get('formato_edicion'), len(b.get('titulo') or ''), b['id'])
        if n not in best or rank < best[n][0]:
            best[n] = (rank, b)
    return [(n, v if n == own else v[1]) for n, v in sorted(best.items())]
