"""Categorías adicionales a partir de las palabras clave que la propia editorial publica.

Sin modelos ni costes: cada regla es un patrón sobre las palabras clave y la colección de la
ficha oficial. Solo se añaden categorías; nunca se retira una asignada a mano.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from reading_intake_core import normalize_text
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_catalogue_store as catalogue_store  # noqa: E402
import edicion_especial  # noqa: E402

# (patrón sobre texto normalizado, id, nombre, tipo). El orden fija la prioridad si hay tope.
RULES = (
    (r'\b(thriller|novela negra|suspense|intriga|misterio)\b', 'misterio-y-thriller', 'Misterio y thriller', 'genero'),
    (r'\bfantasia\b|\bromantasy\b|\bnovela fantastica\b|\bliteratura fantastica\b', 'fantasia', 'Fantasía', 'genero'),
    (r'\bromance\b|novela romantica|\bromantasy\b', 'romance', 'Romance', 'genero'),
    (r'ciencia ficcion|distopi', 'ciencia-ficcion', 'Ciencia ficción', 'genero'),
    (r'\bterror\b', 'terror', 'Terror', 'genero'),
    (r'novela historica', 'novela-historica', 'Novela histórica', 'genero'),
    (r'\baventura', 'aventuras', 'Aventuras', 'genero'),
    (r'\bpoesia\b|\bpoemas?\b', 'poesia', 'Poesía', 'genero'),
    (r'\bhumor\b|comedia', 'humor', 'Humor', 'genero'),
    (r'\bensayo\b', 'ensayo', 'Ensayo', 'genero'),
    (r'novela grafica|\bcomic\b', 'comic-y-novela-grafica', 'Cómic y novela gráfica', 'genero'),
    (r'biografia|memorias|autobiograf', 'biografias-y-memorias', 'Biografías y memorias', 'genero'),
    (r'\brecetas?\b|\bcocina\b|reposteria|\bbarbacoa\b', 'cocina', 'Cocina', 'genero'),
    (r'autoayuda|desarrollo personal|crecimiento personal|mindfulness|\bhabitos\b|autoestima|psicologia|motivacion|bienestar emocional', 'desarrollo-personal', 'Desarrollo personal', 'genero'),
    (r'novela contemporanea|literatura contemporanea|narrativa contemporanea', 'narrativa', 'Narrativa contemporánea', 'genero'),
    (r'\bfamilia\b|\bfamiliar', 'tema-familia', 'Familia', 'tematica'),
    (r'\bamistad\b', 'tema-amistad', 'Amistad', 'tematica'),
    (r'\bamor\b|relaciones de pareja|\bpareja\b', 'tema-amor-y-pareja', 'Amor y pareja', 'tematica'),
    (r'\bsecretos?\b|\bmisterios? familiar', 'tema-secretos', 'Secretos', 'tematica'),
    (r'\bvenganza\b', 'tema-venganza', 'Venganza', 'tematica'),
    (r'corrupcion|politic|geopolitica|conspiracion|\belites?\b', 'tema-poder-y-politica', 'Poder y política', 'tematica'),
    (r'\bduelo\b|\bperdida\b|superacion', 'tema-superacion-y-duelo', 'Superación y duelo', 'tematica'),
    (r'\bviajes?\b|\bviajar\b', 'tema-viajes', 'Viajes', 'tematica'),
    (r'supervivencia', 'tema-supervivencia', 'Supervivencia', 'tematica'),
    (r'feminis|\bmujeres\b', 'tema-mujeres', 'Mujeres', 'tematica'),
    (r'\bmemoria\b|\brecuerdos?\b', 'tema-memoria', 'Memoria', 'tematica'),
    (r'\bmigracion\b|exilio', 'tema-migracion-y-exilio', 'Migración y exilio', 'tematica'),
    (r'\bdeporte\b|\bfutbol\b', 'tema-deporte', 'Deporte', 'tematica'),
    (r'salud\b|alimentacion saludable|nutricion|\bdieta\b|\bfibra\b|\bintestin', 'nutricion-y-bienestar', 'Nutrición y bienestar', 'tematica'),
    (r'\bvegetal|\bvegetarian|\bvegano', 'tema-cocina-vegetal', 'Cocina vegetal', 'tematica'),
    (r'\bnaturaleza\b|\banimales\b', 'tema-naturaleza', 'Naturaleza', 'tematica'),
    (r'\binfancia\b|\bninos?\b', 'tema-infancia', 'Infancia', 'tematica'),
    (r'edad media|medieval', 'epoca-edad-media', 'Edad Media', 'epoca'),
    (r'siglo xix|decimononic', 'epoca-siglo-xix', 'Siglo XIX', 'epoca'),
    (r'siglo xx\b|guerra civil|posguerra|franquis', 'epoca-siglo-xx', 'Siglo XX', 'epoca'),
)

# Reviewed against the editions' descriptions. Existing catalogue imports can still
# carry the old automatic match until their classifications are regenerated.
REVIEWED_CATEGORY_EXCLUSIONS = {
    "9789403247854": {"fantasia"},  # La magia de las luces: el baile de las princesas
    "9789403247878": {"fantasia"},  # La magia de las luces: un día con los bomberos
    "9788411214315": {"fantasia"},  # Astrología, filosofía y magia (ensayo de práctica espiritual)
}


MAX_EXTRA = 6


def keyword_list(raw: str) -> list[str]:
    seen, out = set(), []
    for part in re.split(r'\s*[,;]\s*', str(raw or '')):
        clean = ' '.join(part.split())
        key = normalize_text(clean)
        if clean and key not in seen and len(key) <= 60:
            seen.add(key)
            out.append(clean)
    return out[:40]


def own_keywords(record: dict) -> list[str]:
    """Palabras clave que hablan de este libro y no de otras obras que la editorial promociona.

    Las editoriales rellenan sus palabras clave con títulos vecinos: «virginia woolf una biografia»
    en La señora Dalloway o «hachis...salud» (otro tebeo) en Ibáñez Mítico 2. Una palabra clave con
    el nombre del autor pero sin el título, o con puntos suspensivos de título, no clasifica el libro.
    """
    title = normalize_text(record.get('titulo', ''))
    names = [n for a in record.get('autores', []) for n in [normalize_text(a)] if n]
    names += [w for n in names for w in n.split() if len(w) >= 5]
    kept = []
    for raw in record.get('palabras_clave', []):
        key = normalize_text(raw)
        if '...' in str(raw) or '…' in str(raw):
            continue
        if any(re.search(r'\b' + re.escape(n) + r'\b', key) for n in names) and not (title and title in key):
            continue
        kept.append(raw)
    return kept


# Palabras que valen como materia pero no solas en el título: «Los extraños hábitos de Tsumiki Ogami 05» (manga de
# Ivrea, 24/12) salía como desarrollo personal. Los libros de hábitos de verdad traen «autoayuda» en su materia.
TITLE_WEAK_WORDS = re.compile(r'\bhabitos\b')


def title_backs(pattern: str, own_text: str) -> bool:
    """El título o la colección respaldan la regla sin contar las palabras débiles."""
    return bool(re.search(pattern, TITLE_WEAK_WORDS.sub(' ', own_text)))


def rule_allowed(kind: str, pattern: str, subject_text: str, own_text: str) -> bool:
    """Una regla vale si la respalda la materia/palabra clave o, salvo los temas, el título o la colección.

    Un tema por el título solo es una palabra suelta («Una conspiración de monstruos encantadores» no es un libro de
    política). Las temporadas no pasan por aquí: solo el título o la colección (ver SEASONS)."""
    return bool(re.search(pattern, subject_text) or (kind != 'tematica' and title_backs(pattern, own_text)))


def extra_categories(record: dict) -> list[tuple[str, str, str]]:
    """(id, nombre, tipo) para cada regla que respaldan las palabras clave, la colección o el título."""
    subject_text = normalize_text(' , '.join(own_keywords(record)))
    own = normalize_text(' , '.join([record.get('coleccion', ''), record.get('titulo', '')]))
    found: list[tuple[str, str, str]] = []
    for pattern, ident, name, kind in RULES:
        if ident in {f[0] for f in found} or not rule_allowed(kind, pattern, subject_text, own):
            continue
        found.append((ident, name, kind))
    if 'tema-cocina-vegetal' in {f[0] for f in found} and 'cocina' not in {f[0] for f in found}:
        found = [f for f in found if f[0] != 'tema-cocina-vegetal']
    return found[:MAX_EXTRA]


# Clasificación propia: categorías que se deducen de las ya asignadas y del título, sin fuentes externas.
# (id, nombre, tipo, descripción, categorías que la activan, patrón sobre el título normalizado).
# Romantasy es la excepción: exige romance y algún género de fantasía a la vez.
DERIVED: tuple[tuple[str, str, str, str, set[str], str | None], ...] = (
    ('romantasy', 'Romantasy', 'genero', 'Fantasía con la historia de amor en el centro.',
     set(), None),
    ('edicion-especial', 'Ediciones especiales', 'contenido',
     'Ediciones especiales, limitadas, de coleccionista, ilustradas o conmemorativas.',
     # Sin patrón propio: la decide el detector único edicion_especial.marca_titulo (banda y filtro, David 23/12).
     set(), None),
)
FANTASY = {'fantasia', 'fantasia-juvenil', 'fantasia-oscura'}


def derived_categories(assigned: set[str], title: str) -> list[str]:
    """Ids de la clasificación propia que corresponden a un libro con esas categorías y ese título."""
    raw_title, title = title or '', normalize_text(title)
    out = []
    current = set(assigned)
    for ident, _name, _kind, _desc, triggers, pattern in DERIVED:
        if ident == 'romantasy':
            hit = 'romance' in current and bool(current & FANTASY)
        elif ident == 'edicion-especial':
            hit = bool(edicion_especial.marca_titulo(raw_title))
        else:
            hit = bool(pattern and re.search(pattern, title)) or bool(current & triggers)
        if hit and ident not in current:
            out.append(ident)
            current.add(ident)
    return out


ALL = None  # quitar todas las filas del libro


class RelEdits:
    """Cambios de `libro_categorias` acumulados en un repaso y aplicados de una vez al final.

    Reconstruir la lista entera por cada libro reparado era cuadrático (reparados × relaciones): con 17.000 libros
    `repair_classification` tardaba 65 s en cada carga, cuarentena y alta (02/12). El resultado es idéntico,
    también en el orden: las filas que se quedan conservan su posición y las nuevas van al final en el orden en que
    se añadieron (la idempotencia compara listas, no conjuntos)."""

    def __init__(self):
        self.drop: dict = {}
        self.add: list = []

    def remove(self, book_id: str, cats=ALL) -> None:
        if cats is not ALL:
            cats = set(cats)
        if cats is ALL or self.drop.get(book_id, ()) is ALL:
            self.drop[book_id] = ALL
        else:
            self.drop.setdefault(book_id, set()).update(cats)
        if self.add:  # lo añadido antes en este repaso también se quita, como hacía el filtro inmediato
            self.add = [r for r in self.add if r['libro_id'] != book_id or (cats is not ALL and r['categoria_id'] not in cats)]

    def append(self, book_id: str, cat: str) -> None:
        self.add.append({'libro_id': book_id, 'categoria_id': cat})

    def apply(self, catalogue: dict) -> None:
        if self.drop:
            drop = self.drop
            catalogue['libro_categorias'] = [
                r for r in catalogue['libro_categorias']
                if r['libro_id'] not in drop or (drop[r['libro_id']] is not ALL and r['categoria_id'] not in drop[r['libro_id']])]
        catalogue['libro_categorias'] += self.add
        self.drop, self.add = {}, []


def apply_derived(catalogue: dict) -> dict[str, list[str]]:
    """Añade en el catálogo la clasificación propia que falte (idempotente; respeta categorias_excluidas)."""
    repair_classification(catalogue)
    known = {c['id']: c for c in catalogue['categorias']}
    for order, (ident, name, kind, desc, *_rest) in enumerate(DERIVED):
        if ident not in known:
            known[ident] = {'id': ident, 'slug': ident, 'nombre': name, 'tipo': kind, 'descripcion': desc,
                            'orden': 140 + order, 'activa': True}
            catalogue['categorias'].append(known[ident])
    by_book: dict[str, set[str]] = {}
    for rel in catalogue['libro_categorias']:
        by_book.setdefault(rel['libro_id'], set()).add(rel['categoria_id'])
    added: dict[str, list[str]] = {}
    for book in catalogue['libros']:
        blocked = set(book.get('categorias_excluidas', []))
        new = [c for c in derived_categories(by_book.get(book['id'], set()), book.get('titulo', ''))
               if c not in blocked]
        if new:
            catalogue['libro_categorias'] += [{'libro_id': book['id'], 'categoria_id': c} for c in new]
            added[book['id']] = new
    return added


REFERENCE_ID = 'guias-y-referencia'
FICTION_GENRES = {'narrativa','narrativa-juvenil','novela-historica','romance','romantasy','fantasia','fantasia-juvenil','fantasia-oscura','ciencia-ficcion','misterio-y-thriller','terror','aventuras','relatos'}
NON_FICTION_GENRES = {'arte-y-diseno', 'biografias-y-memorias', 'cocina', 'derecho', 'desarrollo-personal',
                      'divulgacion-cientifica', 'economia-y-empresa', 'ensayo', 'familia-y-crianza', 'filosofia',
                      'guias-y-referencia', 'historia', 'nutricion-y-bienestar', 'ocio-y-aficiones',
                      'politica-y-actualidad', 'psicologia', 'religion-y-espiritualidad', 'viajes'}
JUVENILE_NOVEL, JUVENILE_AUDIENCE = 'narrativa-juvenil', 'juvenil'


def reference_work(title, assigned):
    """Forma de consulta explícita; un título de novela que diga diccionario no basta."""
    text = normalize_text(title)
    return not (set(assigned) & FICTION_GENRES) and bool(re.search(
        r'\bguia visual\b|^(?:(?:el|la|un|una) )?(?:enciclopedia|diccionario|atlas)\b', text))


def category_priority(category):
    """El tipo de obra no desaparece detrás de sus temas al resumir dos etiquetas."""
    kind = {'genero':0,'temporada':1,'tematica':2,'epoca':3,'contenido':4,'edad':5}
    return (-1 if category['id'] == CHILD_ID else 0 if category['id'] in {'comic-y-novela-grafica', REFERENCE_ID} else 1,
            kind[category['tipo']], category['orden'], category['id'])


# Lo que no se lee: cuadernos para rellenar, agendas, pegatinas, libros para colorear y métodos de idiomas. Amazon
# los vende como libros y la carga los publicaba con etiquetas inventadas por sus nodos. Patrones sobre el título
# normalizado; una novela que solo nombra un calendario o un cuaderno («Hasta que el calendario nos separe»,
# «Cuaderno blanco: Poemas») no coincide.
NON_READING_TITLE = (
    (r'\bpara colorear\b|\blibro de colorear\b|^colorea\b|\bpinta y pega\b', 'para colorear'),
    (r'\bpegatinas\b|\bstickers?\b', 'pegatinas'),
    (r'\bcalendario de adviento\b', 'calendario de Adviento'),
    (r'\b\w*kalender\b', 'calendario'),  # 26/12: 352 en los listados («Terra Kalender 2028»), ninguno en español
    (r'\bagenda (?:anual|semanal|escolar|perpetua|\d{4})\b', 'agenda'),
    (r'(?:^|: )libretas?\b|\blibretas artisticas\b', 'libreta'),
    (r'\bcuadernos? (?:creativos?|de actividades|de pasatiempos|de invierno|de verano|de vacaciones|del detective'
     r'|de ejercicios|de caligrafia)\b|\bpasatiempos\b', 'cuaderno de actividades'),
    (r'\bdiario de \d+ anos\b', 'diario para rellenar'),
    (r'\bpack (?:de )?actividades\b|\blibro de actividades\b', 'actividades'),
    (r'\baprende (?:ingles|japones|chino|coreano|frances|aleman|italiano|portugues|idiomas)\b|\bnoken\b|\bjlpt\b'
     r'|\bnivel (?:a1|a2|b1|b2|c1|c2|n[1-5])\b|\(idiomas\)', 'método de idiomas'),
)
# Nodos de Amazon que marcan material de estudio o para rellenar aunque el título no lo diga («Sorry! But I Am
# With Hurry» está en «Aprendizaje y enseñanza de idiomas»).
NON_READING_NODES = {
    'aprendizaje y ensenanza de idiomas': 'método de idiomas', 'estudio de idiomas extranjeros': 'método de idiomas',
    'guias de estudio y repaso': 'material de estudio', 'libros para colorear': 'para colorear',
    'libros para colorear para adultos': 'para colorear', 'agendas': 'agenda', 'calendarios': 'calendario',
    'calendarios y agendas': 'agenda',
}


def non_reading_reason(title: str, nodes=()) -> str | None:
    """Motivo por el que un producto no es un libro de lectura para el catálogo, o None si lo es."""
    text = normalize_text(title)
    # «Agenda 2027 Mr. Wonderful» es un producto; «Agenda España: políticas y reformas…» (ensayo, 25.198 títulos del
    # catálogo revisados el 13/12) lleva subtítulo tras dos puntos: la agenda desnuda solo cuenta sin él.
    if re.match(r'\s*agenda\b[^:]*$', title or '', re.I):
        return 'agenda'
    for pattern, why in NON_READING_TITLE:
        if re.search(pattern, text):
            return why
    for node in nodes:
        node_why = NON_READING_NODES.get(normalize_text(node))
        if node_why:
            return node_why
    return None


AMAZON_SOURCE = 'amazon.es/dp/'
RULE_OF = {ident: (pattern, kind) for pattern, ident, _name, kind in RULES}
DERIVED_IDS = {d[0] for d in DERIVED}


def subject_text(book: dict) -> str:
    """Materias de origen tal como las guarda la descripción («La editorial la incluye en fantasía, infantil.»)."""
    found = re.search(r'La editorial la incluye en ([^.]*)\.', book.get('descripcion_breve') or '')
    return normalize_text(found[1]) if found else ''


def rule_supported(book: dict, ident: str) -> bool:
    """Una etiqueta de regla en un alta de Amazon vale si la respaldan su materia guardada o su título."""
    if ident not in RULE_OF or AMAZON_SOURCE not in (book.get('fuente_bibliografica_url') or ''):
        return True
    subjects = subject_text(book)
    own = normalize_text(' , '.join([book.get('coleccion') or '', book.get('titulo') or '']))
    if not subjects and RULE_OF[ident][1] == 'genero':
        # Altas antiguas sin materia: el género del nodo es la única pista que hay, salvo si la etiqueta solo la
        # puso una palabra débil del título (TITLE_WEAK_WORDS).
        pattern = RULE_OF[ident][0]
        return not re.search(pattern, own) or title_backs(pattern, own)
    return rule_allowed(RULE_OF[ident][1], RULE_OF[ident][0], subjects, own)


# Todo libro visible necesita un género: la tarjeta y los filtros públicos solo muestran género y edad, y 402 libros
# (2026-11-13) solo tenían temas internos («Madrid siglo 21»: arte y diseño). El género sale, por orden, del tema que
# ya tiene, de su edad o del género dominante de su sello; nunca se inventa.
FALLBACK_GENRES = {
    'arte-y-diseno': ('Arte y diseño', 'Arte, arquitectura, fotografía, cine y música.',
                      ('tema-arte-y-diseno', 'tema-arte', 'tema-arte-cine-y-musica', 'tema-peliculas-y-series')),
    'religion-y-espiritualidad': ('Religión y espiritualidad', 'Religión, espiritualidad y esoterismo.',
                                  ('tema-religion-y-espiritualidad', 'tema-religion', 'tema-esoterismo')),
    'economia-y-empresa': ('Economía y empresa', 'Economía, empresa y finanzas.',
                           ('tema-economia-y-empresa', 'tema-economia-politica-sociedad-y-actualidad')),
    'derecho': ('Derecho', 'Derecho y práctica legal.', ('tema-derecho',)),
    'politica-y-actualidad': ('Política y actualidad', 'Política, sociedad y actualidad.',
                              ('tema-poder-y-politica', 'tema-actualidad')),
    'viajes': ('Viajes', 'Guías y literatura de viajes.', ('tema-viajes',)),
    'ocio-y-aficiones': ('Ocio y aficiones', 'Deporte, manualidades, juegos y aficiones.',
                         ('tema-ocio-y-tiempo-libre', 'tema-deporte')),
    'ensayo': (None, None, ('tema-ciencias-humanas-y-sociales', 'tema-cronica')),
    'divulgacion-cientifica': (None, None, ('tema-ciencia-y-tecnologia',)),
    'narrativa-juvenil': (None, None, ('tema-novelas-juveniles', 'juvenil')),
    'narrativa': (None, None, ('clasicos',)),
}
# Colección de la edición: Amazon la pone entre paréntesis en el título («(Alfaguara Negra)», «(Otros Infantil)»,
# «(Best Seller | Ficción)»). Orden: lo infantil y lo juvenil antes que «ficción», que es la palabra más genérica.
COLLECTION_GENRES = (
    (r'infantil|álbum(es)? ilustrado|primeros lectores|\bkids\b', 'infantil'),
    (r'juvenil|young adult', 'narrativa-juvenil'),
    (r'\bnegra\b|polic[ií]aca|thriller|\bcr[ií]menes\b|\basesinatos?\b', 'misterio-y-thriller'),
    (r'\bfantasy\b|\bfantas[ií]a\b', 'fantasia'),
    (r'poes[ií]a', 'poesia'),
    (r'c[oó]mic|novela gr[aá]fica|\bmanga\b', 'comic-y-novela-grafica'),
    (r'\bficci[oó]n\b|\bnovela\b|\bnarrativa\b', 'narrativa'),
)
# Frases del título que dicen el público sin ambigüedad («Salamanca contada a los niños», «Aprende a leer con…»).
TITLE_GENRES = ((r'contad[ao]s? a (los )?niñ[oa]s|\baprender? a leer\b|\bjunior\b', 'infantil'),)


def collection_genre(title: str) -> str | None:
    lowered = title.casefold()
    parts = ' | '.join(re.findall(r'\(([^()]*)\)', lowered))
    for pattern, genre in COLLECTION_GENRES:
        if parts and re.search(pattern, parts):
            return genre
    return next((g for pattern, g in TITLE_GENRES if re.search(pattern, lowered)), None)


# Departamentos de Libros de amazon.es (nombre normalizado) -> género propio, para lo que las reglas no cogen por
# palabras («Romántica», «Cómics, manga y novelas gráficas»). Los paraguas que mezclan géneros (Fantasía y ciencia
# ficción, Libros universitarios, LGBTQ+) no dan género ni por tabla ni por reglas: decide la rama más fina o el
# resto del respaldo.
DEPARTMENT_GENRES = {normalize_text(name): genre for name, genre in {
    'Arte y fotografía': 'arte-y-diseno', 'Biografías, diarios y hechos reales': 'biografias-y-memorias',
    'Calendarios y agendas': 'ocio-y-aficiones', 'Ciencias, tecnología y medicina': 'divulgacion-cientifica',
    'Cómics, manga y novelas gráficas': 'comic-y-novela-grafica', 'Consulta': 'guias-y-referencia',
    'Deportes y aire libre': 'ocio-y-aficiones', 'Derecho': 'derecho', 'Economía y empresa': 'economia-y-empresa',
    'Guías de estudio y repaso': 'guias-y-referencia', 'Historia': 'historia',
    'Hogar, manualidades y estilos de vida': 'ocio-y-aficiones', 'Cocina, bebida y hospitalidad': 'cocina',
    'Humor': 'humor', 'Informática, internet y medios digitales': 'guias-y-referencia',
    'Lengua, lingüística y redacción': 'guias-y-referencia', 'Libros de texto': 'guias-y-referencia',
    'Literatura y ficción': 'narrativa', 'Erótica': 'romance', 'Policíaca, negra y suspense': 'misterio-y-thriller',
    'Romántica': 'romance', 'Política': 'politica-y-actualidad', 'Religión': 'religion-y-espiritualidad',
    'Salud, familia y desarrollo personal': 'desarrollo-personal', 'Sociedad y ciencias sociales': 'ensayo',
    'Libros y guías de viaje': 'viajes',
}.items()}
DEPARTMENT_UMBRELLAS = {normalize_text(name) for name in (
    'Fantasía y ciencia ficción', 'Libros universitarios y de estudios superiores', 'Libros LGBTQ+')}
GENRE_RULES = tuple((pattern, ident) for pattern, ident, _name, kind in RULES if kind == 'genero')


def department_genre(paths, genres=None) -> str | None:
    """Género según las rutas de departamentos de Amazon del libro (`categorias_amazon`, «Infantil > Fantasía»).
    Bajo Infantil o Juvenil cuenta la edad; si no, la rama más fina que diga un género, por tabla o por las reglas.
    Con varias rutas gana el género más repetido, y a igualdad el de la ruta más fina (vienen ordenadas así).
    `genres` limita a los géneros activos del catálogo."""
    votes: dict[str, int] = {}
    for path in paths or ():
        parts = [normalize_text(p) for p in str(path).split(' > ') if p.strip()]
        if not parts:
            continue
        found = ('infantil' if parts[0] in CHILD_ROOTS else 'narrativa-juvenil' if parts[0] in YOUTH_ROOTS else None)
        for part in reversed(parts):
            if found:
                break
            if part in DEPARTMENT_UMBRELLAS:
                continue
            found = DEPARTMENT_GENRES.get(part) or next((g for p, g in GENRE_RULES if re.search(p, part)), None)
        if found and (genres is None or found in genres):
            votes[found] = votes.get(found, 0) + 1
    return max(votes, key=votes.get) if votes else None  # max se queda con el primero entre iguales


READER_TYPES = ('genero', 'tematica', 'epoca', 'edad')
AUTHOR_MIN = 2  # género del autor: al menos dos títulos suyos con género propio
PUBLISHER_SHARE, PUBLISHER_MIN = 0.6, 3  # género del sello: mayoría clara y no un solo título

# Último recurso: un libro publicado nunca se queda sin género (23 sin él el 23/11). Solo cuando ninguna evidencia fuerte
# lo dio: el tema aunque solo lo pusiera un nodo, un cuaderno de actividades/colorear/pegatinas, o la rama del tema.
ACTIVITY_TITLE = re.compile(r'\bcolorea\w*|\bpint[ao]\w*|\bpegatinas?\b|\bstickers?\b|\bagendas?\b|\bcalendarios?\b|'
                            r'\bcuadernos?\b|\bl[aá]minas\b|\bescape room\b|\bcaligraf[ií]a\b')
CHILD_TITLE = re.compile(r'\bcuentos?\b|\bpintacuentos\b|\bpeppa\b|\bbluey\b|\bpaw patrol\b|\bsuperthings\b|\bmonstruos?\b|'
                         r'\bclub cookies\b|\bperro apestoso\b')
FICTION_TOPICS = {'tema-amistad', 'tema-familia', 'tema-secretos', 'tema-amor-y-pareja', 'tema-viajes', 'tema-memoria',
                  'tema-infancia', 'tema-mujeres'}


def last_resort_genre(book: dict, assigned: set) -> str | None:
    title = normalize_text(book.get('titulo') or '')
    if CHILD_TITLE.search(title):
        return 'infantil'
    if ACTIVITY_TITLE.search(title):
        return 'ocio-y-aficiones'
    topic = next((g for g, (_n, _d, topics) in FALLBACK_GENRES.items() if assigned & set(topics)), None)
    if topic and topic != 'narrativa':
        return topic
    if assigned & FICTION_TOPICS:
        return 'narrativa'
    return 'ensayo' if assigned else None


class GenreFallback:
    """Género de respaldo de un libro, igual en cada pasada para que la reparación sea idempotente."""

    def __init__(self, catalogue: dict, by_book: dict):
        self.genres = {c['id'] for c in catalogue['categorias'] if c['tipo'] == 'genero' and c.get('activa', True)}
        self.genres |= set(FALLBACK_GENRES)
        self.ages = {c['id'] for c in catalogue['categorias'] if c['tipo'] == 'edad'}
        self.active = {c['id'] for c in catalogue['categorias'] if c.get('activa', True)} | set(FALLBACK_GENRES)
        # Lo que dice al lector qué libro es (y pide el módulo «para quién»): sin una de estas la ficha queda muda.
        self.reader = {c['id'] for c in catalogue['categorias']
                       if c.get('activa', True) and c['tipo'] in READER_TYPES} | set(FALLBACK_GENRES)
        self.by_publisher: dict = {}
        self.by_author: dict = {}
        for book in catalogue['libros']:  # solo géneros con respaldo propio: no cambian entre pasadas
            if book.get('estado') != 'publicado':
                continue
            assigned = by_book.get(book['id'], set())
            gone = title_only_fiction(book, assigned)  # lo que la reparación quitará no vota: igual en cada pasada
            for g in assigned & self.genres - gone:
                if rule_supported(book, g) and g not in FALLBACK_GENRES:
                    counts = self.by_publisher.setdefault(book.get('editorial') or '', {})
                    counts[g] = counts.get(g, 0) + 1
                    for author in book.get('autores') or []:
                        mine = self.by_author.setdefault(author, {})
                        mine[g] = mine.get(g, 0) + 1

    def pick(self, book: dict, assigned: set) -> str | None:
        excluded = set(book.get('categorias_excluidas') or [])
        own = {t for t in assigned if rule_supported(book, t)}  # un tema que solo puso un nodo no da género
        topic = next((g for g, (_n, _d, topics) in FALLBACK_GENRES.items() if own & set(topics)), None)
        if topic:
            return None if topic in excluded else topic
        if (series := collection_genre(book.get('titulo') or '')) and series in self.genres:
            return None if series in excluded else series
        # El departamento de Amazon donde los listados vieron el libro: lo dice la tienda, antes que el sello.
        if (shop := department_genre(book.get('categorias_amazon'), self.genres)) and shop not in excluded:
            return shop
        if own & self.ages and 'infantil' not in excluded:
            return 'infantil'
        # Lo que el mismo autor publica con género propio, y si no, lo que publica su sello.
        sources = [(self.by_author.get(a, {}), AUTHOR_MIN) for a in book.get('autores') or []]
        sources.append((self.by_publisher.get(book.get('editorial') or '', {}), PUBLISHER_MIN))
        for counts, least in sources:
            best = max(counts, key=counts.get, default=None)
            if best and counts[best] >= least and counts[best] >= PUBLISHER_SHARE * sum(counts.values()):
                return None if best in excluded else best
        return None if (last := last_resort_genre(book, assigned)) in excluded else last


def repair_amazon_rules(catalogue: dict, by_book: dict, fallback: GenreFallback) -> list:
    """Quita de las altas de Amazon las etiquetas que solo salían de sus nodos.

    Origen (carga del 2026-11-13): los nombres de nodo de Amazon, ancestros incluidos, entraban como palabras clave
    y las reglas leían «Ficción infantil sobre salud» como nutrición o «Libros de fantasía y ciencia ficción para
    niños» como ciencia ficción («El caballero Nacho y el príncipe feliz»). Ahora la materia de Amazon sale del mapa
    cerrado AMAZON_SUBJECTS; aquí una etiqueta de regla sigue si la respaldan la materia guardada o el título, o si
    es el género de respaldo del libro."""
    repaired = []
    edits = RelEdits()
    for book in catalogue['libros']:
        if AMAZON_SOURCE not in (book.get('fuente_bibliografica_url') or ''):
            continue
        assigned = by_book.get(book['id'], set())
        drop = {c for c in assigned if not rule_supported(book, c)}
        if drop:
            kept = assigned - drop
            still = set(derived_categories(kept - DERIVED_IDS, book.get('titulo') or ''))
            # La derivación manda sobre la regla: «halloween» por «terror» vuelve con apply_derived (idempotencia).
            drop = (drop - still) | {c for c in kept & DERIVED_IDS if c not in still}
            if not (assigned - drop) & fallback.genres:
                drop.discard(fallback.pick(book, assigned - drop))
            # Sin categoría de lector ni género de respaldo la ficha quedaría muda: mejor sus etiquetas de antes.
            if not (assigned - drop) & fallback.reader and not fallback.pick(book, assigned - drop):
                drop = set()
        if not drop:
            continue
        edits.remove(book['id'], drop)
        by_book[book['id']] = assigned - drop
        repaired.append(book['id'])
    edits.apply(catalogue)
    return repaired


# Un libro para niños es, ante todo, infantil: el público manda sobre el género. Los nodos de Amazon y las palabras
# sueltas («monstruos», «cuento de hadas») le ponían terror, romance o poesía como si fuera su género principal, y
# el canal de Telegram lo anunciaba como libro de terror (23/11, «El lago de los monstruos (INFANTIL)»).
CHILD_ID = 'infantil'
OLDER_AUDIENCE = {'juvenil', 'narrativa-juvenil', 'fantasia-juvenil', 'tema-novelas-juveniles'}
# «Familia y crianza» y «Desarrollo personal» son guías para adultos: un cuento sobre un hermanito o sobre la
# tristeza va dirigido al niño, no a sus padres (25/11, «¡La Srta. Lulú no sabe ni la U!», «Rosa, la nube Lupe»).
ADULT_FOR_CHILDREN = {'terror', 'romance', 'romantasy', 'tema-amor-y-pareja', 'tema-thriller-juvenil',
                      'familia-y-crianza', 'desarrollo-personal'}
VERSE_TITLE = re.compile(r'\bpoesia\b|\bpoemas?\b|\bversos?\b|\brimas?\b|\bcoplas?\b|\bcanciones\b|\bnanas?\b')


def children_drop(book: dict, assigned: set) -> set:
    """Géneros de adultos que sobran en un libro infantil (no juvenil): terror, romance y poesía sin versos en el título."""
    if reviewed(book) or CHILD_ID not in assigned or assigned & OLDER_AUDIENCE:
        return set()
    drop = assigned & ADULT_FOR_CHILDREN
    if 'poesia' in assigned and not VERSE_TITLE.search(normalize_text(book.get('titulo') or '')):
        drop.add('poesia')
    return drop


def repair_children_genres(catalogue: dict, by_book: dict) -> list:
    """Quita de los libros infantiles los géneros de adultos; el género principal queda «Infantil y juvenil»."""
    repaired = []
    edits = RelEdits()
    for book in catalogue['libros']:
        assigned = by_book.get(book['id'], set())
        drop = children_drop(book, assigned)
        if not drop:
            continue
        edits.remove(book['id'], drop)
        by_book[book['id']] = assigned - drop
        repaired.append(book['id'])
    edits.apply(catalogue)
    return repaired


# Series y sellos que solo publican para niños: el público se deduce de la marca aunque el nodo de Amazon no lo diga.
CHILD_BRAND = re.compile(r'\bprimeras lecturas|\bprimeros lectores|^aprender a leer con\b|\bmi libro para llevar|\bpequeflores|\bgeronimo stilton|\bbluey\b|\bpeppa\b|\bpaw patrol\b|\bpatrulla canina\b|\bbarbie\b|\bpocoyo\b|\bsuperthings\b|\blibro de carton|\blibro juguete|\bbusca y encuentra')
# «Harperkids», «Kómikids», «Kilikids», «Bibliokids»: el sufijo pegado también es un sello infantil.
CHILD_IMPRINT = re.compile(r'kids\b|\blibros disney\b|\bplaneta junior\b|(?<!juvenil )\binfantil\b(?!( &| y)? juvenil)')
ADULT_EDITION = re.compile(r'\bcreacion de una obra|\berase una vez disney|\bhistoria del cine|\bestudio\b|\bensayo\b|\bbiografia\b')

# Público según las ramas de Amazon. Cada nodo cuelga de una raíz bajo «Categorías»: «Infantil» («Libros para
# niños»), «Juvenil» («Libros juveniles») o una de adultos. Las materias se recortan a tres, de lo concreto a lo
# general, y la raíz infantil, la más general, se perdía: «Narnia: El sobrino del mago» (Harperkids, 25/11) salió
# como terror por «Libros infantiles de fantasmas». Cuenta la mayoría de ramas, no un nodo suelto: un libro de
# adultos también puede tener alguna rama infantil. Las ramas de tienda (sin «Categorías») no cuentan.
CHILD_ROOTS = {'infantil', 'libros para ninos'}
YOUTH_ROOTS = {'juvenil', 'libros juveniles'}
# Amazon repite la rama con su nombre largo colgada de la raíz («Libros de humor para niños» junto a «Infantil > Humor»).
# Contaba como rama de adultos y ganaba a «Infantil»: 139 de las 3.000 fichas de la carga del 26/12 (Geronimo Stilton…) se
# quedaban sin materia y fuera. Es la misma rama dicha dos veces, así que no vota: tampoco como infantil, porque el
# shōnen (Naruto, Dragon Ball) lleva siempre «Manga para niños».
ROOT_REPEATED = re.compile(r'\b(?:ninos|infantil(?:es)?|juvenil(?:es)?|para jovenes)\b')


def _as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def node_root(node: dict) -> str | None:
    """Raíz de la rama: «infantil», «juvenil» o «adultos» según el nodo que cuelga de «Categorías»; None si no la hay."""
    current = _as_dict(node)
    for _ in range(64):
        parent = _as_dict(current.get('ancestor'))
        if not parent:
            return None
        if normalize_text(parent.get('displayName') or '') == 'categorias':
            names = {normalize_text(current.get(k) or '') for k in ('displayName', 'contextFreeName')}
            if names & CHILD_ROOTS or names & YOUTH_ROOTS:
                return 'infantil' if names & CHILD_ROOTS else 'juvenil'
            return None if any(map(ROOT_REPEATED.search, names)) else 'adultos'
        current = parent
    return None


# Demografías del manga que no son para niños aunque Amazon las cuelgue también de «Infantil > Cómics» (One Piece,
# Naruto: 212 de las 3.000 fichas del 26/12). El manga infantil lleva «Kodomo» y sigue la regla general.
OLDER_MANGA = re.compile(r'\b(?:shonen|shojo|seinen|josei)\b')


def _node_names(node: dict):
    current = _as_dict(node)
    for _ in range(64):
        if not current:
            return
        yield from (normalize_text(current.get(k) or '') for k in ('displayName', 'contextFreeName'))
        current = _as_dict(current.get('ancestor'))


def node_audience(item: dict) -> str | None:
    """Público del artículo por mayoría de sus ramas de Amazon: «infantil» si dominan las infantiles (dos o más, o
    todas), «otro» si dominan las demás y None si empatan o no hay ramas con raíz."""
    nodes = _as_dict(_as_dict(item).get('browseNodeInfo')).get('browseNodes')
    nodes = nodes if isinstance(nodes, list) else []
    title = _as_dict(_as_dict(_as_dict(item).get('itemInfo')).get('title')).get('displayValue')
    if OLDER_MANGA.search(normalize_text(str(title or ''))) or any(
            OLDER_MANGA.search(name) for node in nodes for name in _node_names(node)):
        return 'otro'
    roots = [r for r in map(node_root, nodes) if r]
    kids = roots.count('infantil')
    others = len(roots) - kids
    if kids > others and (kids >= 2 or not others):
        return CHILD_ID
    return 'otro' if others > kids else None


def repair_children_brands(catalogue: dict, by_book: dict) -> list:
    """Marca como infantil el libro de una serie o sello infantil que no tiene público mayor ni es un ensayo sobre la
    marca, y el que Amazon tiene sobre todo en ramas infantiles (`publico_amazon`, del barrido diario de precios)."""
    repaired = []
    for book in catalogue['libros']:
        assigned = by_book.get(book['id'], set())
        if reviewed(book) or CHILD_ID in assigned or assigned & OLDER_AUDIENCE or 'ensayo' in assigned:
            continue
        title = normalize_text(book.get('titulo') or '')
        imprint = normalize_text(book.get('editorial') or '')
        branded = CHILD_BRAND.search(title) or CHILD_IMPRINT.search(imprint)
        listed = book.get('publico_amazon') == CHILD_ID and 'adultos' not in assigned
        if ADULT_EDITION.search(title) or not (branded or listed):
            continue
        catalogue['libro_categorias'].append({'libro_id': book['id'], 'categoria_id': CHILD_ID})
        by_book[book['id']] = assigned | {CHILD_ID}
        repaired.append(book['id'])
    return repaired


# Géneros de temporada (David 17/12, P10-11; ampliadas 21/12 con criterios de GPT). En noviembre se quitaron porque
# salían por palabras clave de Amazon: «Día de la Madre» en cualquier libro de crianza y San Valentín en cualquier
# romance (08/11 y 23/11). Ahora hay dos fuentes y ninguna son palabras clave de Amazon:
# - el título y la colección, que nombran la fiesta a propósito («Cuento de Navidad», «Especial Halloween»);
# - la ficha: los portales que escriben los textos (GPT, Meta, Copilot, Gemini) dicen en «clasificacion.temporadas»
#   si el libro TRATA de la fiesta o está hecho para regalar en ella, con los criterios de SEASON_CRITERIA.
# Verano o Día de la Madre/Padre no tienen patrón: «El último verano de Pompeya» o un pack de Bluey no son de
# temporada, así que solo los marca la ficha. Nunca son filtro ni etiqueta (PUBLIC_TYPES): solo página propia.
# (id, nombre, descripción, patrón sobre título + colección normalizados o None si solo la ficha la marca).
SEASONS: tuple[tuple[str, str, str, str | None], ...] = (
    ('navidad', 'Navidad', 'Libros de Navidad: cuentos, novelas y clásicos navideños para regalar y leer en diciembre.',
     r'\bnavidad(?:es)?\b|\bnavidenos?\b|\bnavidenas?\b|\bpapa noel\b|\bsanta claus\b|\breyes magos\b|\bnochebuena\b'),  # Reyes también es campaña de Navidad
    ('reyes', 'Reyes Magos', 'Libros de Reyes Magos: cuentos y actividades de la noche del 5 de enero.',
     r'\breyes magos\b|\bcarta a los reyes\b'),
    ('halloween', 'Halloween', 'Libros de Halloween y de la noche de difuntos: miedo, brujas y fantasmas para octubre.',
     r'\bhalloween\b|\bnoche de difuntos\b|\bdia de (?:los )?muertos\b'),
    ('san-valentin', 'San Valentín', 'Libros de San Valentín: historias de amor y libros para regalar en pareja.',
     r'\bsan valentin\b'),
    ('dia-padre', 'Día del Padre', 'Libros para el Día del Padre: homenajes, recuerdos y cuentos para papá.',
     r'\bdia del padre\b'),
    ('dia-madre', 'Día de la Madre', 'Libros para el Día de la Madre: homenajes, recuerdos y cuentos para mamá.',
     r'\bdia de la madre\b'),
    ('dia-libro', 'Día del Libro y Sant Jordi', 'Libros sobre Sant Jordi, el Día del Libro y el amor por la lectura.',
     r'\bsant jordi\b|\bdia del libro\b'),
    ('comuniones', 'Primera Comunión', 'Libros para la Primera Comunión: recuerdos, firmas y cuentos para el día.',
     r'\bprimera comunion\b'),
    ('verano', 'Verano y vacaciones', 'Libros de verano: historias de vacaciones y cuadernos para el verano.', None),
    ('vuelta-cole', 'Vuelta al cole', 'Libros para la vuelta al cole: el primer día y el comienzo del curso.',
     r'\bvuelta al cole(?:gio)?\b'),
    ('semana-santa', 'Semana Santa', 'Libros de Semana Santa y Cuaresma: historia, arte, devoción y relatos.',
     r'\bsemana santa\b|\bcuaresma\b'),
)
SEASON_IDS = {s[0] for s in SEASONS}
# Lo que la ficha puede marcar y con qué criterio (GPT 21/12): sobre la fiesta o hecho para regalar en ella; nunca
# «buen regalo», género (romance ≠ San Valentín, fantasía con brujas ≠ Halloween) ni ambientación de paso.
SEASON_CRITERIA = {
    'navidad': 'la trama o la finalidad gira en torno a la Navidad (Nochebuena, Papá Noel, Adviento, belenes, recetas o '
               'actividades navideñas); no un libro de invierno ni un regalo sin nada navideño',
    'reyes': 'trata de los Reyes Magos, la cabalgata, la carta o la noche del 5 de enero; no basta un cuento navideño',
    'san-valentin': 'trata de San Valentín o está hecho para regalar o completar en pareja (cartas, poemas o retos de '
                    'amor); una novela romántica cualquiera, romantasy o erótica no',
    'dia-padre': 'homenaje o regalo explícito para papá (diario o álbum para completar, cuento del vínculo); no un '
                 'manual de crianza ni una novela con un padre',
    'dia-madre': 'homenaje o regalo explícito para mamá (diario o álbum para completar, cuento del vínculo); no un '
                 'manual de embarazo o crianza ni una novela con una madre',
    'dia-libro': 'trata de Sant Jordi, del Día del Libro o de la lectura, los libros, librerías o bibliotecas como tema '
                 'principal; no un clásico o un superventas por serlo',
    'comuniones': 'hecho para preparar, celebrar o recordar la Primera Comunión; no una Biblia ni catequesis general',
    'verano': 'el verano o las vacaciones de verano son decisivos en la historia, o es un cuaderno de vacaciones; no una '
              'lectura ligera «de playa» por su género',
    'vuelta-cole': 'trata del primer día de colegio, la vuelta a clase o el cambio de colegio; no cualquier historia de '
                   'colegio ni material escolar general',
    'halloween': 'trata de Halloween o es terror (sobrenatural, gótico, de monstruos) cuyo fin principal es dar miedo; '
                 'no novela negra, thriller, fantasía ni romantasy con vampiros o brujas',
}
SEASON_MAX = 2  # más es una ficha que no ha aplicado el criterio: no se toma ninguna


def season_prompt() -> str:
    """Lista para el prompt de las fichas: «id: criterio», una por línea."""
    return '\n'.join(f'  - "{ident}": {SEASON_CRITERIA[ident]}' for ident, *_ in SEASONS if ident in SEASON_CRITERIA)


def opinion_seasons(value) -> list[str] | None:
    """Temporadas válidas de una ficha, en el orden de SEASONS; [] si marca más de SEASON_MAX; None si no las trae."""
    if not isinstance(value, list):
        return None
    # La ficha puede devolver el id («dia-madre») o el nombre («Día de la Madre»): valen los dos.
    asked = {normalize_text(str(v)).strip() for v in value if isinstance(v, str)}
    asked |= {a.replace(' ', '-') for a in asked}
    valid = [ident for ident, name, *_ in SEASONS
             if ident in SEASON_CRITERIA and (ident in asked or normalize_text(name) in asked)]
    return valid if len(valid) <= SEASON_MAX else []


def season_ids(book: dict, opinions: dict | None = None) -> set[str]:
    """Temporadas del libro: las que nombra su título o colección y las que marcó su ficha."""
    own = normalize_text(' , '.join([book.get('coleccion') or '', book.get('titulo') or '']))
    hits = {ident for ident, _name, _desc, pattern in SEASONS if pattern and re.search(pattern, own)}
    opinions = cached_opinions() if opinions is None else opinions
    marked = opinion_seasons((opinions.get(book.get('id')) or {}).get('temporadas_gpt')) or []
    return hits | set(marked)


def sync_seasons(catalogue: dict, by_book: dict, opinions: dict | None = None) -> list:
    """Temporadas por título, colección o ficha: añade las que falten, quita las demás (también las de reglas viejas).

    Idempotente; respeta categorias_excluidas. Las categorías de temporada que ya no están en SEASONS desaparecen."""
    want = {}
    for book in catalogue['libros']:
        hit = season_ids(book, opinions) - set(book.get('categorias_excluidas', []))
        if hit:
            want[book['id']] = hit
    used = set().union(*want.values()) if want else set()
    stale = {c['id'] for c in catalogue['categorias'] if c.get('tipo') == 'temporada' and c['id'] not in used}
    catalogue['categorias'] = [c for c in catalogue['categorias'] if c['id'] not in stale]
    known = {c['id'] for c in catalogue['categorias']}
    # La definición de SEASONS manda también sobre las filas viejas (la hoja trae «halloween» con otro texto y
    # orden 1): si no, la importación de la hoja no reproduce el catálogo (#2528, smoke de la hoja).
    canon = {ident: (name, desc, 160 + order) for order, (ident, name, desc, _p) in enumerate(SEASONS)}
    for c in catalogue['categorias']:
        if c['id'] in canon and c['id'] in used:
            name, desc, order = canon[c['id']]
            c.update({'slug': c['id'], 'nombre': name, 'tipo': 'temporada', 'descripcion': desc, 'orden': order})
    for order, (ident, name, desc, _pattern) in enumerate(SEASONS):
        if ident in used and ident not in known:
            catalogue['categorias'].append({'id': ident, 'slug': ident, 'nombre': name, 'tipo': 'temporada',
                                            'descripcion': desc, 'orden': 160 + order, 'activa': True})
    seasons = SEASON_IDS | stale
    touched = set()
    kept = []
    for rel in catalogue['libro_categorias']:
        if rel['categoria_id'] in seasons and rel['categoria_id'] not in want.get(rel['libro_id'], ()):
            touched.add(rel['libro_id'])
            continue
        kept.append(rel)
    have = {(r['libro_id'], r['categoria_id']) for r in kept}
    for book_id, hit in want.items():
        for ident in sorted(hit):
            if (book_id, ident) not in have:
                kept.append({'libro_id': book_id, 'categoria_id': ident})
                touched.add(book_id)
    catalogue['libro_categorias'] = kept
    for assigned in by_book.values():
        assigned -= seasons
    for book_id, hit in want.items():
        by_book.setdefault(book_id, set()).update(hit)
    return sorted(touched)


# Segunda opinión de ChatGPT (reading-texts.py la guarda al escribir cada ficha). Género de la lista cerrada de GPT → id.
# Nombres de la lista fija anterior: las opiniones ya guardadas los usan.
GPT_GENRE_IDS = {'misterio y thriller': 'misterio-y-thriller', 'fantasia': 'fantasia', 'romance': 'romance',
                 'ciencia ficcion': 'ciencia-ficcion', 'terror': 'terror', 'novela historica': 'novela-historica',
                 'aventuras': 'aventuras', 'poesia': 'poesia', 'humor': 'humor', 'ensayo': 'ensayo',
                 'comic y novela grafica': 'comic-y-novela-grafica', 'biografias y memorias': 'biografias-y-memorias',
                 'cocina': 'cocina', 'desarrollo personal': 'desarrollo-personal',
                 'narrativa contemporanea': 'narrativa', 'infantil': CHILD_ID}
LEGACY_GPT_NAMES = {'Misterio y thriller': 'misterio-y-thriller', 'Fantasía': 'fantasia', 'Romance': 'romance',
                    'Ciencia ficción': 'ciencia-ficcion', 'Terror': 'terror', 'Novela histórica': 'novela-historica',
                    'Aventuras': 'aventuras', 'Poesía': 'poesia', 'Humor': 'humor', 'Ensayo': 'ensayo',
                    'Cómic y novela gráfica': 'comic-y-novela-grafica', 'Biografías y memorias': 'biografias-y-memorias',
                    'Cocina': 'cocina', 'Desarrollo personal': 'desarrollo-personal', 'Narrativa contemporánea': 'narrativa',
                    'Infantil': CHILD_ID}
OPINIONS_FILE = Path(__file__).resolve().parents[1] / 'data' / 'reading-classification-gpt.json'
CATALOGUE_FILE = Path(__file__).resolve().parents[1] / 'data' / 'reading-catalogue.json'
# La segunda opinión de las altas elige entre los géneros activos del catálogo, no entre una lista fija: un
# género nuevo (teatro, manuales…) llega solo a las altas. Los subgéneros derivados no se preguntan.
ASKED_LABEL = {CHILD_ID: 'Infantil'}  # «Infantil y juvenil» confundiría a GPT con la novela juvenil
NOT_ASKED = {'romantasy', 'fantasia-juvenil', 'fantasia-oscura'}


@lru_cache(maxsize=None)
def asked_genres(path: Path = CATALOGUE_FILE) -> tuple[tuple[str, str], ...]:
    """(id, nombre) de los géneros que la segunda opinión puede elegir, en el orden del catálogo."""
    try:
        # Las categorías están en meta.json: sin cargar los libros ni hacer cola en el candado de la carga.
        cats = (json.loads((catalogue_store.shard_dir(path) / catalogue_store.META).read_text(encoding='utf-8'))
                if catalogue_store.is_sharded(path) and not Path(path).is_file() else catalogue_store.load(path))['categorias']
    except (OSError, ValueError, KeyError, TypeError):
        cats = []
    found = [(c['id'], ASKED_LABEL.get(c['id'], c['nombre'])) for c in sorted(cats, key=lambda c: (c.get('orden', 0), c['id']))
             if c.get('tipo') == 'genero' and c.get('activa') and c['id'] not in NOT_ASKED]
    return tuple(found) or tuple((i, n) for n, i in LEGACY_GPT_NAMES.items())


@lru_cache(maxsize=None)
def gpt_genre_id(name: str) -> str | None:
    """Id del género que GPT nombró (lista actual o nombres de opiniones antiguas); None si es «Otro»."""
    key = normalize_text(name or '')
    current = {normalize_text(n): i for i, n in asked_genres()}
    slug = key.replace(' ', '-')  # sin catálogo al lado (publicador de Telegram), el nombre normalizado es el id
    return current.get(key) or GPT_GENRE_IDS.get(key) or (slug if slug in FICTION_GENRES | NON_FICTION_GENRES | {'teatro', 'manuales-y-formacion'} else None)


@lru_cache(maxsize=1)
def cached_opinions() -> dict:
    return load_opinions()


def load_opinions(path: Path = OPINIONS_FILE) -> dict:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    # Una opinión mal formada se ignora: un solo libro no para la construcción ni la cola.
    return {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def apply_second_opinion(catalogue: dict, by_book: dict, opinions: dict | None = None) -> list:
    """Corrige con la segunda opinión de GPT lo que discrepa con motivo: el público infantil que no teníamos y el
    género que falta. Un género nuestro que solo respaldaba el título se retira si GPT dice otro. Un género con
    materia propia se queda aunque discrepen, salvo la fantasía o la ciencia ficción de Amazon en una novela que la
    opinión sitúa en otro género (coherencia_clasificacion.desmentido). El público infantil manda en el orden."""
    from coherencia_clasificacion import desmentido
    opinions = load_opinions() if opinions is None else opinions
    known = {c['id'] for c in catalogue['categorias']}
    repaired = []
    edits = RelEdits()
    for book in catalogue['libros']:
        op = opinions.get(book['id'])
        if not op or op.get('coincide') or not str(op.get('motivo') or '').strip():
            continue
        assigned = by_book.setdefault(book['id'], set())
        gpt_genre = gpt_genre_id(op.get('genero_gpt'))
        add = set()
        if normalize_text(op.get('publico_gpt') or '') == 'infantil' and CHILD_ID not in assigned and not assigned & OLDER_AUDIENCE:
            add.add(CHILD_ID)
        if gpt_genre and gpt_genre not in assigned:
            add.add(gpt_genre)
        add &= known
        drop = {i for i in assigned & FICTION_GENRES if gpt_genre and i != gpt_genre and (
            title_only(i, subject_text(book)) or gpt_genre in FICTION_GENRES and desmentido(i, (gpt_genre,), 'gpt'))}
        if not add and not drop:
            continue
        edits.remove(book['id'], drop)
        for c in sorted(add):
            edits.append(book['id'], c)
        by_book[book['id']] = (assigned - drop) | add
        repaired.append(book['id'])
    edits.apply(catalogue)
    return repaired


def juvenile_audience_only(assigned: set) -> bool:
    """No ficción sin otro género de ficción: «novela juvenil» venía del nodo raíz del público, no del libro."""
    return (JUVENILE_NOVEL in assigned and bool(assigned & NON_FICTION_GENRES)
            and not assigned & (FICTION_GENRES - {JUVENILE_NOVEL}))


def repair_juvenile_audience(catalogue: dict, by_book: dict) -> list:
    """Altas de Amazon: el nodo «Libros juveniles» (público) se leía como la materia «Novela juvenil» y el
    «Manifiesto comunista» salía como narrativa juvenil (2026-11-16). Se quita el género y queda el público."""
    repaired = []
    edits = RelEdits()
    for book in catalogue['libros']:
        assigned = by_book.get(book['id'], set())
        if AMAZON_SOURCE not in (book.get('fuente_bibliografica_url') or '') or not juvenile_audience_only(assigned):
            continue
        edits.remove(book['id'], {JUVENILE_NOVEL})
        if JUVENILE_AUDIENCE not in assigned:
            edits.append(book['id'], JUVENILE_AUDIENCE)
        by_book[book['id']] = (assigned - {JUVENILE_NOVEL}) | {JUVENILE_AUDIENCE}
        repaired.append(book['id'])
    edits.apply(catalogue)
    return repaired


# Un libro es ficción o no ficción, nunca las dos (253 publicados lo eran el 2026-11-16: «Los hermanos Karamázov»
# en historia, «Vida de Tolstói» en narrativa). Las dos caras llegan de nodos de Amazon que nombran el tema de una
# novela («Familia y relaciones», «Histórico») o la raíz de una estantería, y de reglas que leen una palabra del
# título («La aventura de educar»). El eje se decide por peso: un género concreto pesa más que una raíz o un tema, y
# el título y el sello («(Novela)», «Biblioteca de Ensayo», «Una biografía») cuentan cuando lo dicen.
AXIS_FICTION = {'narrativa': 2, 'relatos': 2, JUVENILE_NOVEL: 1}  # el resto de géneros de ficción pesa 3
AXIS_NON_FICTION = {'historia': 1, 'familia-y-crianza': 1, 'psicologia': 1, 'nutricion-y-bienestar': 1,
                    'desarrollo-personal': 1, 'cocina': 1, 'religion-y-espiritualidad': 1, 'ocio-y-aficiones': 1,
                    'viajes': 1, 'ensayo': 1.5, 'filosofia': 2}  # el resto de géneros de no ficción pesa 3
TITLE_RULE_GENRES = {'aventuras': r'aventura', 'misterio-y-thriller': r'misterio|thriller|suspense|novela negra',
                     'terror': r'terror', 'ciencia-ficcion': r'ciencia ficcion', 'romance': r'roman',
                     'fantasia': r'fantasia', 'biografias-y-memorias': r'biografia'}
COMIC_ID = 'comic-y-novela-grafica'  # formato, no cara del eje; en la duda, un cómic o un manga es ficción
FICTION_HINT = re.compile(r'\bnovelas?\b|\bnarrativas?\b|\bficcion\b|\bcuentos?\b|\brelatos\b|\bcrimen y misterio\b'
                          r'|\bsalamandra black\b|\bandanzas\b|\bserie negra\b|\bbest seller\b|\bsaga\b|\btrilogia\b')
NON_FICTION_HINT = re.compile(
    r'\bvida de\b|\b(?:una|la|su) biografia\b|\bbiografia (?:de|ilustrada)\b|\bensayos?\b|\buna memoria\b|\bdiarios\b'
    r'|\bcartas?\b|\bcorrespondencia\b|\bfacsimil|\bmanifiesto\b|: memorias\b|\barticulos\b|\bobra periodistica\b|\btextos recobrados\b|\bestudios?\b'
    r'|\bguiaburros\b|\b(?:una|la|breve) historia (?:ilustrada\b|del? (?!amor\b))|(?:^|: )como \b|\batlas\b|\brecetas\b'
    r'|\bespanoles eminentes\b|\bguia\b|\bmanual\b|\bdivulgacion\b|\bno ficcion\b|\bconversaciones\b|\bentrevistas\b')
NON_FICTION_PUBLISHERS = {'visor libros', 'taurus', 'debate', 'ariel', 'trotta', 'siglo xxi', 'guillermo escolar editor',
                          'taugenit', 'dk', 'obelisco', 'reverte', 'critica', 'paidos', 'catedra', 'akal', 'gredos',
                          'herder', 'kairos', 'peninsula', 'pasado y presente', 'marcial pons'}
NON_FICTION_PUBLISHER = re.compile(r'\b(?:%s)\b' % '|'.join(sorted(NON_FICTION_PUBLISHERS)))


def title_only(ident: str, subjects: str) -> bool:
    """Género que solo sale de una palabra del título: hay materia guardada y no lo nombra («La aventura de
    educar» en aventuras, «memorias» en el título de una novela)."""
    named = TITLE_RULE_GENRES.get(ident)
    return bool(named and subjects and not re.search(named, subjects))


def axis_scores(book: dict, assigned: set) -> tuple:
    """Peso de cada cara (ficción, no ficción) con lo que el libro dice de sí mismo."""
    subjects = subject_text(book)
    own = normalize_text(book.get('titulo') or '')
    fiction = sum(1 if title_only(i, subjects) else AXIS_FICTION.get(i, 3) for i in assigned & FICTION_GENRES)
    non_fiction = sum(1 if title_only(i, subjects) else AXIS_NON_FICTION.get(i, 3)
                      for i in assigned & NON_FICTION_GENRES)
    if COMIC_ID in assigned:
        fiction += 2
    if re.search(r'\bclasicos\b', subjects):
        fiction += 3
    if FICTION_HINT.search(own):
        fiction += 4
    if NON_FICTION_HINT.search(own):
        non_fiction += 4
    if NON_FICTION_PUBLISHER.search(normalize_text(book.get('editorial') or '')):
        non_fiction += 2
    return fiction, non_fiction


def axis_side(book: dict, assigned: set):
    """'ficcion', 'no-ficcion' o None si el libro no está en las dos caras. El empate cae del lado del género
    de la ficción: una novela con temas «historia» y «familia» es novela; no bastan la raíz juvenil ni un género
    que solo sale de una palabra del título."""
    if not (assigned & FICTION_GENRES and assigned & NON_FICTION_GENRES):
        return None
    fiction, non_fiction = axis_scores(book, assigned)
    if fiction != non_fiction:
        return 'ficcion' if fiction > non_fiction else 'no-ficcion'
    subjects = subject_text(book)
    solid = {i for i in assigned & (FICTION_GENRES - {JUVENILE_NOVEL}) if not title_only(i, subjects)}
    return 'ficcion' if solid or COMIC_ID in assigned else 'no-ficcion'


def repair_axis(catalogue: dict, by_book: dict) -> list:
    """Deja cada libro en una sola cara del eje ficción/no ficción quitando los géneros de la otra."""
    repaired = []
    edits = RelEdits()
    for book in catalogue['libros']:
        assigned = by_book.get(book['id'], set())
        side = axis_side(book, assigned)
        if not side:
            continue
        drop = assigned & (NON_FICTION_GENRES if side == 'ficcion' else FICTION_GENRES)
        # Lo derivado de un género que se va se va con él («halloween» por «terror»): si no, la pasada siguiente
        # lo quitaría y la reparación no sería idempotente.
        title = book.get('titulo') or ''
        was = set(derived_categories(assigned - DERIVED_IDS, title))
        drop |= (assigned & was) - set(derived_categories(assigned - drop - DERIVED_IDS, title))
        edits.remove(book['id'], drop)
        by_book[book['id']] = assigned - drop
        if JUVENILE_NOVEL in drop and JUVENILE_AUDIENCE not in assigned:
            edits.append(book['id'], JUVENILE_AUDIENCE)
            by_book[book['id']].add(JUVENILE_AUDIENCE)
        repaired.append(book['id'])
    edits.apply(catalogue)
    return repaired


# Pasatiempo o guía de adultos con un género de ficción que solo sale de una palabra del título: «Turismo de
# terror», «Crimoku», «El crimen de la Navidad» (pasatiempos) salían en terror o misterio (25/11, revisión con GPT).
# Sin género de no ficción, el eje no los ve; el tema de no ficción del nodo decide y el respaldo da el género.
NON_FICTION_THEMES = {'tema-viajes', 'tema-economia-politica-sociedad-y-actualidad', 'tema-actualidad',
                      'tema-ocio-y-tiempo-libre', 'tema-religion-y-espiritualidad'}


def title_only_fiction(book: dict, assigned: set) -> set:
    """Géneros de ficción que sobran: todos salen del título, el libro es de adultos y tiene tema de no ficción."""
    fiction = assigned & FICTION_GENRES
    if (reviewed(book) or not fiction or not assigned & NON_FICTION_THEMES or assigned & (NON_FICTION_GENRES | OLDER_AUDIENCE)
            or assigned & {'infantil', COMIC_ID} or book.get('publico_amazon')):
        return set()
    subjects = subject_text(book)
    if FICTION_HINT.search(normalize_text(book.get('titulo') or '')):
        return set()
    return fiction if all(title_only(i, subjects) for i in fiction) else set()


def repair_title_only_fiction(catalogue: dict, by_book: dict) -> list:
    repaired = []
    edits = RelEdits()
    for book in catalogue['libros']:
        assigned = by_book.get(book['id'], set())
        drop = title_only_fiction(book, assigned)
        if not drop:
            continue
        title = book.get('titulo') or ''
        was = set(derived_categories(assigned - DERIVED_IDS, title))
        drop |= (assigned & was) - set(derived_categories(assigned - drop - DERIVED_IDS, title))
        edits.remove(book['id'], drop)
        by_book[book['id']] = assigned - drop
        repaired.append(book['id'])
    edits.apply(catalogue)
    return repaired


# «Salud» heredada: el nodo raíz «Salud, familia y desarrollo personal» de Amazon daba la materia «salud» a toda su
# estantería y un oráculo de tarot o una guía de herencias salían en nutrición y bienestar (147 de 298, 2026-11-16).
# En las altas guardadas solo queda el texto de la materia: «salud» junto a otra materia vale si el título habla de
# salud.
HEALTH_ID = 'nutricion-y-bienestar'
HEALTH_EVIDENCE = re.compile(
    r'salud|nutrici|\bdietas?\b|aliment|\bfibra\b|intestin|microbiota|hormon|\bsibo\b|longev|\bdormir\b|insomnio'
    r'|diabet|cancer|inflam|\bgrasa\b|muscul|ejercicio|fitness|medicin|farmac|enfermedad|\bdolor\b|\bayuno\b|metabol'
    r'|celulas|menopausia|embaraz|bienestar|\byoga\b|digest|colesterol|obesidad|adelgaz|\bpeso\b|cerebro|terapia'
    r'|\bcuerpo\b|\bsano\b|\bsana\b|fertilidad|envejec|\bedad biologica\b|inmun|ansiedad|estres|dislexia|trauma')
HEALTH_NEUTRAL_SUBJECTS = re.compile(r'\b(?:salud|tiempo libre|cocina|ciencia)\b')
# La misma raíz guarda el esoterismo («Horóscopo chino 2027», «Tarot»): cuando el título lo dice, su género es otro.
ESOTERIC = re.compile(r'horoscopo|\btarot\b|astrolog|\boraculo\b|\brunas\b|\bovnis?\b|espirit|\baura\b|esoter'
                      r'|ocultismo|\bbaraja\b|grafologia')
ESOTERIC_ID = 'religion-y-espiritualidad'


def inherited_health(book: dict, assigned: set) -> bool:
    """«Nutrición y bienestar» que solo viene de la raíz de la estantería de Amazon."""
    if HEALTH_ID not in assigned or AMAZON_SOURCE not in (book.get('fuente_bibliografica_url') or ''):
        return False
    subjects, own = subject_text(book), normalize_text(book.get('titulo') or '')
    if not re.search(r'\bsalud\b', subjects) or HEALTH_EVIDENCE.search(own):
        return False
    return bool(HEALTH_NEUTRAL_SUBJECTS.sub('', subjects).strip() or ESOTERIC.search(own))


def repair_inherited_health(catalogue: dict, by_book: dict) -> list:
    """Quita «nutrición y bienestar» heredada y la retira de la materia guardada (si no, la regla de «salud» la
    daría por respaldada en la siguiente pasada)."""
    repaired = []
    edits = RelEdits()
    for book in catalogue['libros']:
        assigned = by_book.get(book['id'], set())
        if not inherited_health(book, assigned):
            continue
        edits.remove(book['id'], {HEALTH_ID})
        by_book[book['id']] = assigned - {HEALTH_ID}
        if ESOTERIC.search(normalize_text(book.get('titulo') or '')) and ESOTERIC_ID not in assigned:
            if all(c['id'] != ESOTERIC_ID for c in catalogue['categorias']):
                name, desc, _topics = FALLBACK_GENRES[ESOTERIC_ID]
                catalogue['categorias'].append({'id': ESOTERIC_ID, 'slug': ESOTERIC_ID, 'nombre': name,
                                                'tipo': 'genero', 'descripcion': desc,
                                                'orden': 230 + len(catalogue['categorias']), 'activa': True})
            edits.append(book['id'], ESOTERIC_ID)
            by_book[book['id']].add(ESOTERIC_ID)
        book['descripcion_breve'] = re.sub(
            r'La editorial la incluye en ([^.]*)\.( ?)',
            lambda m: ('La editorial la incluye en ' + ', '.join(rest) + '.' + m[2]) if (rest := [
                x for x in m[1].split(', ') if normalize_text(x) != 'salud']) else '',  # sin materia, sin frase
            book.get('descripcion_breve') or '')
        repaired.append(book['id'])
    edits.apply(catalogue)
    return repaired


def ensure_genre(catalogue: dict, by_book: dict, fallback: GenreFallback) -> dict:
    """Da un género a cada libro no borrador que no lo tenga. Devuelve {libro: género}."""
    cats = {c['id']: c for c in catalogue['categorias']}
    added = {}
    for book in catalogue['libros']:
        assigned = by_book.get(book['id'], set())
        if book.get('estado') == 'borrador' or assigned & fallback.genres:
            continue
        pick = fallback.pick(book, assigned)
        if not pick:
            continue
        # La reparación del público quitó esa novela juvenil (no ficción temática + «juvenil»): el respaldo no la repone.
        if AMAZON_SOURCE in (book.get('fuente_bibliografica_url') or '') and juvenile_audience_only(assigned | {pick}):
            continue
        if pick not in cats:
            name, desc, _topics = FALLBACK_GENRES[pick]
            cats[pick] = {'id': pick, 'slug': pick, 'nombre': name, 'tipo': 'genero', 'descripcion': desc,
                          'orden': 230 + len(cats), 'activa': True}
            catalogue['categorias'].append(cats[pick])
        catalogue['libro_categorias'].append({'libro_id': book['id'], 'categoria_id': pick})
        by_book[book['id']] = assigned | {pick}
        added[book['id']] = pick
    return added


# Capa final de veredictos (2026-11-26). Las reglas de arriba clasifican libros nuevos; un libro revisado
# (GPT con fuentes + comprobación, rondas R2/R3) queda fijado en data/reading-classification-verdicts.json:
# {id: {"gen": [...], "pub": "i|j|a"}}. Se aplica el último y es idempotente: ninguna reparación posterior
# lo deshace, y las reglas no vuelven a inventar «aventuras» o «relatos» en un libro ya adjudicado.
VERDICTS_FILE = Path(__file__).resolve().parents[1] / 'data' / 'reading-classification-verdicts.json'
NEW_GENRES = {'teatro': ('Teatro', 'Textos dramáticos y obras de teatro.', 221),
              'manuales-y-formacion': ('Manuales y formación', 'Manuales técnicos, profesionales y universitarios.', 222)}


@lru_cache(maxsize=None)
def _published_verdicts() -> dict:
    return load_verdicts()


def reviewed(book: dict) -> bool:
    """Un libro revisado uno a uno: su veredicto manda sobre las heurísticas («Coraline» sí es terror infantil)."""
    return book.get('id') in _published_verdicts()


def load_verdicts(path: Path = VERDICTS_FILE) -> dict:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def verdict_genres(gen: list, genre_ids: set) -> set:
    """Géneros del veredicto en un solo lado del eje ficción/no ficción: manda el principal (el primero).
    GPT a veces suma «filosofía» a una novela; el catálogo no admite libros en las dos caras."""
    gen = [g for g in gen if g in genre_ids]
    side = next((FICTION_GENRES if g in FICTION_GENRES else NON_FICTION_GENRES for g in gen
                 if g in FICTION_GENRES or g in NON_FICTION_GENRES), None)
    other = (NON_FICTION_GENRES if side is FICTION_GENRES else FICTION_GENRES) if side else set()
    return {g for g in gen if g not in other}


# Temas que Amazon pone por el estante de venta: un manga en «Diseño y moda» no trata de diseño. En una novela o un
# cómic con veredicto se van con el género que los trajo; los que sí dicen de qué va (religión, política) se quedan.
SHELF_THEMES = {'tema-arte-y-diseno', 'tema-ocio-y-tiempo-libre', 'tema-economia-y-empresa', 'tema-derecho', 'tema-viajes'}


def shelf_themes(genres: set) -> set:
    """Temas de estante que sobran con esos géneros: todos en la ficción y el cómic; ninguno en la no ficción."""
    return SHELF_THEMES if genres & (FICTION_GENRES | {COMIC_ID}) and not genres & NON_FICTION_GENRES else set()


def apply_verdicts(catalogue: dict, by_book: dict, verdicts: dict | None = None) -> list:
    """Fija géneros y público de los libros con veredicto. Solo toca géneros y las etiquetas de público
    (infantil, juvenil); los temas y las edades siguen siendo de los nodos, salvo los de estante (shelf_themes)."""
    verdicts = load_verdicts() if verdicts is None else verdicts
    cat_ids = {c['id'] for c in catalogue['categorias']}
    genre_ids = {c['id'] for c in catalogue['categorias'] if c['tipo'] == 'genero'}
    present = [verdicts[b['id']] for b in catalogue['libros'] if b['id'] in verdicts]
    for gid, (name, desc, order) in NEW_GENRES.items():
        if gid not in cat_ids and any(gid in (v.get('gen') or []) for v in present):
            catalogue['categorias'].append({'id': gid, 'slug': gid, 'nombre': name, 'tipo': 'genero',
                                            'descripcion': desc, 'orden': order, 'activa': True})
            genre_ids.add(gid)
    repaired = []
    edits = RelEdits()
    for book in catalogue['libros']:
        v = verdicts.get(book['id'])
        if not v:
            continue
        want = verdict_genres(v.get('gen') or [], genre_ids)
        pub = v.get('pub')
        if pub == 'i':
            want.add(CHILD_ID)
        if not want:
            continue
        if 'romance' in want and 'fantasia' in want and 'romantasy' in genre_ids:
            want.add('romantasy')  # misma derivación que apply_derived
        assigned = by_book.setdefault(book['id'], set())
        if 'fantasia' in want:  # subgéneros propios que la revisión no pregunta
            want |= assigned & {'fantasia-oscura'} & genre_ids
            if pub == 'j':
                want |= assigned & {'fantasia-juvenil'} & genre_ids
        keep = {a for a in assigned if a not in genre_ids and a != JUVENILE_AUDIENCE} - shelf_themes(want)
        final = keep | want
        if pub == 'j':
            final.add(JUVENILE_AUDIENCE)
        if final == assigned:
            continue
        edits.remove(book['id'])
        for c in sorted(final):
            edits.append(book['id'], c)
        by_book[book['id']] = final
        repaired.append(book['id'])
    edits.apply(catalogue)
    return repaired


# Obras de teatro de una colección «(Teatro)» (revisión lectora de 300 libros, 25/12): Linkgua publica el teatro del
# Siglo de Oro con la materia de Amazon «Universitarios > Humanidades > Historia», así que «El sitio de Breda: 42
# (Teatro)» o «El truhán del cielo y loco santo: 400 (Teatro)» salían como Historia. La colección dice qué es la
# obra: gana Teatro, y la historia o el ensayo que solo venían de esa materia sobran. Un título que habla de
# historia («Historia del teatro (Teatro)») los conserva; un libro con veredicto no se toca.
THEATRE_COLLECTION = re.compile(r'\(([^()]*\|)?\s*teatro\s*(\|[^()]*)?\)')
THEATRE_DROPS = {'historia', 'ensayo'}


def theatre_collection(book: dict) -> bool:
    return bool(THEATRE_COLLECTION.search((book.get('titulo') or '').casefold()))


def repair_theatre_collection(catalogue: dict, by_book: dict) -> list:
    """Libros de una colección «(Teatro)»: género Teatro; sin la historia ni el ensayo de la materia."""
    books = [b for b in catalogue['libros'] if theatre_collection(b) and not reviewed(b)]
    if books and not any(c['id'] == 'teatro' for c in catalogue['categorias']):
        name, desc, order = NEW_GENRES['teatro']
        catalogue['categorias'].append({'id': 'teatro', 'slug': 'teatro', 'nombre': name, 'tipo': 'genero',
                                        'descripcion': desc, 'orden': order, 'activa': True})
    repaired = []
    edits = RelEdits()
    for book in books:
        assigned = by_book.get(book['id'], set())
        drop = set() if re.search(r'\bhistori', normalize_text(book.get('titulo') or '')) else assigned & THEATRE_DROPS
        if 'teatro' in assigned and not drop:
            continue
        if drop:
            edits.remove(book['id'], drop)
        if 'teatro' not in assigned:
            edits.append(book['id'], 'teatro')
        by_book[book['id']] = (assigned - drop) | {'teatro'}
        repaired.append(book['id'])
    edits.apply(catalogue)
    return repaired


def repair_classification(catalogue, today=None):
    """Repara la clasificación automática: consulta→ensayo, etiquetas de nodos de Amazon y libros sin género.
    Idempotente; corre en cada carga (cuarentena) y en cada alta (apply_derived)."""
    by_book = {}
    for rel in catalogue['libro_categorias']:
        by_book.setdefault(rel['libro_id'], set()).add(rel['categoria_id'])
    before = {ident: set(cats) for ident, cats in by_book.items()}
    dates = {book['id']: book.get('fecha_actualizacion') for book in catalogue['libros']}
    position = {(r['libro_id'], r['categoria_id']): i for i, r in enumerate(catalogue['libro_categorias'])}
    repaired = []
    edits = RelEdits()
    for book in catalogue['libros']:
        assigned = by_book.get(book['id'], set())
        legacy = 'tema-diccionarios-y-referencia' in assigned and not (assigned & FICTION_GENRES)
        inferred = 'ensayo' in assigned and reference_work(book.get('titulo',''), assigned)
        if not book['id'].startswith('isbn-') or not (legacy or inferred):
            continue
        edits.remove(book['id'], {'ensayo', 'tema-diccionarios-y-referencia'})
        if REFERENCE_ID not in assigned:
            edits.append(book['id'], REFERENCE_ID)
        if not any(c['id']==REFERENCE_ID for c in catalogue['categorias']):
            catalogue['categorias'].append({'id':REFERENCE_ID,'slug':REFERENCE_ID,'nombre':'Guías y referencia',
                'tipo':'genero','descripcion':'Guías, diccionarios y obras de consulta.','orden':217,'activa':True})
        if book.get('descripcion_breve'):
            book['descripcion_breve'] = re.sub(r'La editorial la incluye en [^.]+\.',
                'Clasificación: guías y referencia.',book['descripcion_breve'])
        if today:
            book['fecha_actualizacion'] = today
        repaired.append(book['id'])
    edits.apply(catalogue)
    by_book = {}
    for rel in catalogue['libro_categorias']:
        by_book.setdefault(rel['libro_id'], set()).add(rel['categoria_id'])
    fallback = GenreFallback(catalogue, by_book)
    # Género antes y después de quitar etiquetas: el tema de un nodo («tema-viajes») deja su género de respaldo
    # antes de irse, y un libro que pierde su género por nodo recibe otro. Una sola pasada basta (idempotente).
    touched = set(sync_seasons(catalogue, by_book)) | set(apply_second_opinion(catalogue, by_book))
    touched |= set(repair_children_brands(catalogue, by_book)) | set(repair_children_genres(catalogue, by_book))
    touched |= set(repair_juvenile_audience(catalogue, by_book)) | set(ensure_genre(catalogue, by_book, fallback))
    touched |= set(repair_amazon_rules(catalogue, by_book, fallback))
    touched |= set(repair_inherited_health(catalogue, by_book)) | set(repair_axis(catalogue, by_book))
    touched |= set(repair_title_only_fiction(catalogue, by_book))
    touched |= set(repair_children_genres(catalogue, by_book))  # los repasos anteriores no devuelven lo de adultos
    # Quitar etiquetas de nodo puede dejar «narrativa-juvenil» sola con la no ficción: el público se repara otra vez.
    touched |= set(repair_juvenile_audience(catalogue, by_book)) | set(ensure_genre(catalogue, by_book, fallback))
    touched |= set(repair_theatre_collection(catalogue, by_book))
    touched |= set(apply_verdicts(catalogue, by_book))
    # Un repaso que quita algo y el veredicto que lo devuelve mueven filas: el orden de entrada se conserva
    # (las nuevas, al final) para que una segunda pasada no cambie nada.
    catalogue['libro_categorias'].sort(key=lambda r: position.get((r['libro_id'], r['categoria_id']), len(position)))
    # Los repasos pueden quitar algo que el veredicto devuelve: solo cuenta como cambio lo que queda distinto.
    after = {}
    for rel in catalogue['libro_categorias']:
        after.setdefault(rel['libro_id'], set()).add(rel['categoria_id'])
    changed = {ident for ident in touched | set(repaired) if before.get(ident, set()) != after.get(ident, set())}
    for book in catalogue['libros']:
        if book['id'] in changed:
            if today:
                book['fecha_actualizacion'] = today
        elif book['id'] in touched and dates.get(book['id']) is not None:
            book['fecha_actualizacion'] = dates[book['id']]
    return [ident for ident in repaired if ident in changed] + sorted(changed - set(repaired))
