"""Nombre de autor: una sola normalización para la carga, el builder y las páginas de autor.

Hasta el 14/12/2026 cada sitio tenía la suya: `reading_intake_core._fold` (carga), la comparación exacta de
`nombre` en `build-reading-catalogue.py` (páginas de autor) y la de `reading_telegram_worker.author_key`. Una firma
«García Márquez, Gabriel» o «J. R. R. Tolkien» creaba una ficha nueva o dejaba el libro sin enlace a la ficha
existente de «Gabriel García Márquez» / «J.R.R. Tolkien».

- `author_key(nombre)`: clave de identidad. Sin tildes, mayúsculas, espacios ni signos; «Apellidos, Nombre» →
  «Nombre Apellidos» («H. P. Lovecraft» = «HP Lovecraft»). No ordena palabras ni quita apellidos.
- `is_collective(nombre)`: «Varios autores», «Anónimo», vacío.
- `work_key(titulo)`: clave de obra para agrupar ediciones (título sin tildes, sin marcas de edición ni paréntesis
  de edición ni subtítulo tras «:» o « - »).
- `resolve_author(nombre, index)`: nombre de la ficha cuando solo una tiene esa clave; si no, el nombre tal cual.
"""
from __future__ import annotations

import re
import unicodedata

COLLECTIVE_FOLDS = frozenset({
    'aavv', 'vvaa', 'varios', 'variosautores', 'vautores', 'vvautores', 'autoresvarios', 'anonimo', 'anonima',
    'anonymous', 'variosautoresas', 'variosautoras', 'autoresvariosas',
})

def _plain(text: str) -> str:
    folded = unicodedata.normalize('NFKD', str(text).casefold())
    return ''.join(ch for ch in folded if not unicodedata.combining(ch))


def fold(text: str) -> str:
    """Solo letras y cifras, sin tildes: la clave plegada de siempre (`reading_intake_core._fold`)."""
    return ''.join(ch for ch in _plain(text) if ch.isalnum())


def collective_fold(name) -> str:
    """Clave plegada de una firma colectiva, también con el nombre repetido («Vv.aa. Vv.aa.», «Vvaa Vvaa»); '' si no lo es."""
    key = fold(name or '')
    half = len(key) // 2
    if half and key[:half] == key[half:] and key[:half] in COLLECTIVE_FOLDS:
        key = key[:half]
    return key if key in COLLECTIVE_FOLDS else ''


def is_collective(name) -> bool:
    return not fold(name or '') or bool(collective_fold(name))


# Firmas que no son personas: sin ficha de autor aunque firmen muchos libros (departamentos, sellos, colecciones).
NOT_A_PERSON = re.compile(
    r'\b(departamento|editorial|ediciones|coleccionables|equipo|grupo|instituto|asociaci[oó]n|fundaci[oó]n|universidad|'
    r'ministerio|consejo|comit[eé]|redacci[oó]n|colectivo|lefebvre|wolters|kluwer|aranzadi|iberley|studios?|'
    r'entertainment|publishing|press|comics|magazine|s\.\s?[al](?=\.?\s*$)|sl(?=\.?\s*$)|[eé]ditions|edizioni|ltd|inc|gmbh)\b', re.I)


def may_have_card(name) -> bool:
    """Una persona con nombre: ni colectivo («Varios autores») ni entidad («Departamento…», «… Editorial S.L.»)."""
    return bool(name) and not is_collective(name) and not NOT_A_PERSON.search(name)


_PARTICLES_UPPER = frozenset({'De', 'Del', 'La', 'Las', 'Los', 'Y', 'Van', 'Von', 'Da', 'Di'})


def preferred_name(signatures) -> str:
    """Grafía de una persona que escriben de varias formas: sin gritar en mayúsculas, sin coma («Nombre Apellidos»),
    con más tildes, sin partículas en mayúscula («De Quevedo») y la más usada; después, orden alfabético (determinista). `signatures`: {grafía: libros}."""
    def rank(item):
        name, count = item
        words = name.split()
        shout = any(len(w) > 3 and w.isupper() for w in words)       # «THUILLIER»; las siglas cortas («NCT») no
        particles = sum(w in _PARTICLES_UPPER for w in words[1:])     # «De Quevedo», «Del Río»: mal escrito
        accents = sum(ord(c) > 127 for c in name)
        return (shout, ',' in name, -accents, particles, -count, name)
    return min(signatures.items(), key=rank)[0]


def _reorder(name: str) -> str:
    """«García Márquez, Gabriel» → «Gabriel García Márquez». Solo con una coma y dos tramos no vacíos: «Lucía Ruiz
    Lafita, Delirium» (tres palabras + seudónimo) son dos firmas, las separa `split_authors`, no esta función."""
    parts = [p.strip() for p in str(name).split(',')]
    if len(parts) == 2 and all(parts) and len(parts[0].split()) <= 2 and len(parts[1].split()) <= 3:
        return parts[1] + ' ' + parts[0]
    return str(name)


def author_key(name) -> str:
    """Clave de identidad de una persona: sin tildes, mayúsculas, espacios ni signos, y con «Apellidos, Nombre» puesto
    en orden. Es la `_fold` de siempre más el orden; idempotente sobre su propia entrada. «H. P. Lovecraft», «H.P.
    Lovecraft» y «HP Lovecraft» coinciden. No ordena palabras ni quita apellidos: dos personas no coinciden por azar."""
    return fold(_reorder(name or ''))


# Marcas de edición y paréntesis: mismo criterio que `build-reading-catalogue.edition_key`, que delega aquí.
EDITION_NOISE = re.compile(
    r'\([^)]*\)|\[[^\]]*\]|edicion (?:especial|limitada|de bolsillo|ilustrada|de coleccionista|exclusiva)[^.:]*'
    r'|coleccion especial|ediciones? iconicas?|con prologo de .*|incluye prologo.*|basado en la obra de .*')
# El premio como coletilla tampoco distingue la obra: «La Bestia: Premio Planeta 2021» y «La Bestia: Edición limitada»
# salían en dos tarjetas de Carmen Mola (02/01, 17 obras). Solo si el tramo EMPIEZA por el premio («Marie Curie. La
# científica que ganó dos Premios Nobel» se queda) y hasta el siguiente corte, para no perder el número de colección.
AWARD_TAIL = re.compile(
    r'(?:\s*[.:;]\s*|\s[-–—]\s)(?:finalista (?:del )?|ganadora? del )?(?:(?:[ivxl]+|\d+) )?(?:premio|(?<=finalista )herralde)\b[^.:;]*'
    r'|(?<!estuche) premio planeta \d{4}\s*$')
_SUBTITLE = re.compile(r'\s*(?::|\s[-–—]\s)\s*.*$')
# Título bilingüe «Las pruebas del Tarot / The Tarot Trials»: el tramo final tras « / » (con espacios a los dos lados)
# es el título original en inglés y no distingue la obra. Solo si ese tramo lleva palabras vacías del inglés y
# ninguna del español: «… / Primera serie», «Ivan Ilich /Historia de un caballo» (dos obras) o «… / 11 Antigua
# Alianza» se quedan. Las barras de colección («(Nuevos Tiempos / Policiaca)») ya caen con los paréntesis.
# Lo que sigue a «:» se conserva («… / Becoming Brianna: 4» → «…: 4»): el número de tomo sigue separando obras.
_BILINGUAL_TAIL = re.compile(r'\s/\s(?P<tail>[^/:]+)(?P<rest>:[^/]*)?$')
_EN_WORDS = frozenset('the of and with from my your our his her their to an in on is are for at by how what who '
                      'why when this that it its into not you we be me s girl boy woman life love becoming'.split())
_ES_WORDS = frozenset('el la los las de del y en un una unos unas por para con sin su sus mi tu que al lo es serie'.split())


def _strip_bilingual(t: str) -> str:
    m = _BILINGUAL_TAIL.search(t)
    if not m or not m.start():
        return t
    words = set(re.findall(r'[a-z]+', m.group('tail')))
    return t[:m.start()] + (m.group('rest') or '') if words & _EN_WORDS and not words & _ES_WORDS else t


def work_key(title, *, subtitle=True) -> str:
    """Misma obra en otra edición: «Coraline (Bolsillo)», «Coraline: edición ilustrada» → «coraline».

    Con `subtitle=False` conserva lo que sigue a «:» (así lo usa la agrupación pública, que no debe fundir
    «Dune: Mesías» con «Dune»); con `subtitle=True` es la clave de MEDICIÓN de duplicados probables."""
    t = _strip_bilingual(re.sub(r'\s+', ' ', EDITION_NOISE.sub(' ', _plain(title or ''))).strip())
    t = AWARD_TAIL.sub('', t).strip()
    if subtitle:
        t = _SUBTITLE.sub('', t)
    return re.sub(r'[^a-z0-9]+', ' ', t).strip() or str(title)


def author_index(names) -> dict:
    """Clave de identidad -> nombres de ficha con esa clave."""
    index: dict = {}
    for n in names:
        index.setdefault(author_key(n), set()).add(n)
    return index


def resolve_author(name, index) -> str:
    hits = index.get(author_key(name), ())
    return next(iter(hits)) if len(hits) == 1 else name


def canonical_map(card_names, signature_counts) -> dict:
    """{firma: grafía canónica} para las firmas de libros que difieren de la de su persona.

    Con ficha, manda el nombre de la ficha. Sin ficha, la grafía preferida entre las firmas de esa clave. Las
    colectivas no se tocan. Con dos fichas de la misma clave se queda la mejor escrita (`preferred_name`) y la otra queda huérfana: el normalizador la retira."""
    cards = author_index(card_names)
    groups: dict = {}
    for sig, count in signature_counts.items():
        if not is_collective(sig):
            groups.setdefault(author_key(sig), {})[sig] = count
    out = {}
    for key, sigs in groups.items():
        hits = cards.get(key, ())
        if len(hits) == 1:
            target = next(iter(hits))
        elif hits:   # dos fichas de la misma persona («Hyūga Natsu» / «Hyuganatsu»): una sola, la mejor escrita
            target = preferred_name({h: sigs.get(h, 0) for h in hits})
        else:
            target = preferred_name(sigs)
        out.update({s: target for s in sigs if s != target})
    return out


def photo_credit_name(raw: str) -> str:
    """Autoría de una foto de Commons lista para mostrar. El campo `Artist` de Commons trae a veces dos nodos con el mismo
    texto («Unknown author» dentro de un <bdi> y otra vez dentro de un <span>) y quitar las etiquetas sin separar los
    pegaba: «Unknown authorUnknown author», «AnonymousUnknown author» (40 fichas de autor, 25/12). Se colapsa lo repetido
    y se traduce lo desconocido; el resto del texto («Restored by …») se conserva."""
    text = ' '.join(str(raw).split())
    text = re.sub(r'(?:Unknown author ?)+', 'Autor desconocido ', text, flags=re.I)
    text = re.sub(r'\s+([;,)])', r'\1', re.sub(r'\s+', ' ', text)).strip()
    text = re.sub(r'^(?:Anonymous|An[oó]nimo)\s*(?:Autor desconocido)?(?=$|[\s;(])', 'Anónimo', text, flags=re.I)
    repeated = re.fullmatch(r'(.{3,}?)\s?\1', text)
    return (repeated.group(1) if repeated else text).strip()


_ANIOS_DE_LUGAR = re.compile(r'\s*\(\d{3,4}\s*[-–]\s*\d{3,4}\)$')
_ALEMAN = re.compile(r'\b([Aa])leman\b')


def nombre_de_lugar(etiqueta):
    """Etiqueta de Wikidata como se lee en la ficha: «Imperio aleman (1871-1949)» → «Imperio alemán». Sin esto la revisión de
    tildes apartaba los libros de Lou Andreas-Salomé (25/12). Idempotente."""
    return _ALEMAN.sub(r'\1lemán', _ANIOS_DE_LUGAR.sub('', etiqueta))

# Nacionalidad que la descripción de Wikidata da con todas las letras («escritora chilena») → país que se enseña.
_GENTILICIOS = {
    'Alemania': 'alem[aá]n|alemana', 'Argentina': 'argentin[oa]', 'Australia': 'australian[oa]', 'Austria': 'austr[ií]ac[oa]',
    'Bélgica': 'belga', 'Bolivia': 'bolivian[oa]', 'Brasil': 'brasileñ[oa]', 'Canadá': 'canadiense', 'Chile': 'chilen[oa]',
    'Colombia': 'colombian[oa]', 'Corea del Sur': 'surcorean[oa]', 'Costa Rica': 'costarricense', 'Cuba': 'cuban[oa]',
    'Dinamarca': 'danés|danesa', 'Ecuador': 'ecuatorian[oa]', 'El Salvador': 'salvadoreñ[oa]', 'España': 'español|española',
    'Estados Unidos': 'estadounidense|norteamerican[oa]', 'Finlandia': 'finlandés|finlandesa', 'Francia': 'francés|francesa',
    'Grecia': 'grieg[oa]', 'Guatemala': 'guatemaltec[oa]', 'Honduras': 'hondureñ[oa]', 'Hungría': 'húngar[oa]',
    'Irlanda': 'irlandés|irlandesa', 'Israel': 'israelí', 'Italia': 'italian[oa]', 'Japón': 'japonés|japonesa',
    'México': 'mexican[oa]', 'Nicaragua': 'nicaragüense', 'Noruega': 'norueg[oa]', 'Panamá': 'panameñ[oa]',
    'Paraguay': 'paraguay[oa]', 'Países Bajos': 'neerlandés|neerlandesa|holandés|holandesa', 'Perú': 'peruan[oa]',
    'Polonia': 'polac[oa]', 'Portugal': 'portugués|portuguesa', 'Puerto Rico': 'puertorriqueñ[oa]',
    'Reino Unido': 'británic[oa]|inglés|inglesa|escocés|escocesa|galés|galesa', 'República Checa': 'chec[oa]',
    'República Dominicana': 'dominican[oa]', 'Rumania': 'ruman[oa]', 'Rusia': 'rus[oa]', 'Sudáfrica': 'sudafrican[oa]',
    'Suecia': 'suec[oa]', 'Suiza': 'suiz[oa]', 'Turquía': 'turc[oa]', 'Ucrania': 'ucranian[oa]', 'Uruguay': 'uruguay[oa]',
    'Venezuela': 'venezolan[oa]',
}
_GENTILICIO = {pais: re.compile(rf'\b(?:{formas})\b', re.I) for pais, formas in _GENTILICIOS.items()}
# Cuando el gentilicio no es (solo) la nacionalidad de la persona: lengua, origen, doble nacionalidad o materia que estudia.
_GENTILICIO_DUDOSO = re.compile(r'lengua|idioma|origen|nacid|nacional|ascendencia|\w-\w|hispan|naturaliz|residente|afincad| al '
                                r'| en (?:español|inglés|alemán|francés|italiano)'
                                r'|\b(?:de|del|sobre)\b.*(?:literatura|historia|arte|cine|cultura)', re.I)


def pais_de_autor(author):
    """País que se enseña del autor. Manda la nacionalidad de su descripción de Wikidata si nombra una sola; si no, la
    ciudadanía guardada (P27). Wikidata lista TODAS las ciudadanías, sin orden de importancia, y tomar la primera ponía a
    Isabel Allende en Estados Unidos, a Leonardo Padura en España, a Cortázar en México y a Dante en la República de
    Florencia (391 autores, 02/01/2027)."""
    descripcion = author.get('wikidata_descripcion') or ''
    if not _GENTILICIO_DUDOSO.search(descripcion):
        paises = [pais for pais, patron in _GENTILICIO.items() if patron.search(descripcion)]
        if len(paises) == 1:
            return paises[0]
    return nombre_de_lugar(author.get('pais') or '')
