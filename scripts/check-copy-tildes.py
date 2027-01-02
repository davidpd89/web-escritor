#!/usr/bin/env python3
"""Busca texto publicado en espanol al que le faltan las tildes.

Por que existe: ha pasado dos veces en este repositorio, y ninguna la detecto
ningun checker. La pagina /metodologia-editorial/ se genero entera sin acentos
("Metodologia", "Como", "informacion", "recepcion", incluso "David Porto Diaz"),
y el generador de kit de prensa mostraba al usuario "el maximo es 10". Las dos
salieron a revision manual. Es exactamente el tipo de defecto que un ordenador
detecta mejor que una lectura: no rompe nada, no falla ningun test, y solo se ve
si alguien se fija.

Que mira: el texto visible del HTML y los literales de cadena del JavaScript que
puedan acabar en pantalla.

Que NO mira: identificadores, claves de datos, nombres de fichero, slugs,
atributos tecnicos y URLs. Ahi la forma sin acentos es la correcta.

La lista de palabras es deliberadamente corta: solo formas que en espanol llevan
tilde SIEMPRE, sin homografo valido. "publico" (yo publico), "genero" (yo
genero), "titulo" (yo titulo), "mas" (conjuncion) o "como" (verbo/conjuncion)
son palabras correctas sin tilde segun el contexto, asi que quedan fuera: un
checker que grita cuando el texto esta bien acaba ignorandose.

Uso:
  python scripts/check-copy-tildes.py
"""
from __future__ import annotations

import functools
import html
import io
import json
import re
import sys
from pathlib import Path

if sys.platform == "win32":
    # reconfigure, no TextIOWrapper: al importarse desde los tests, sustituir el flujo cerraba el stderr del runner.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {
    ".git", ".github", "node_modules", "tests", "archive",
    "WEB DAVID PORTO nuevas ideas", ".codex_work", ".preview-dist", "dist",
    "pagefind",  # vendored JS from the `pagefind` npm package, not our copy
    "vendor",  # copias literales de terceros (research/**/vendor): no son texto nuestro
    ".claude",
}

# Solo formas que siempre llevan tilde. Ver el docstring: nada con homografo.
#
# Ojo con los plurales: en espanol las palabras terminadas en -ion PIERDEN la
# tilde al pluralizar ("opción" -> "opciones", "versión" -> "versiones"). En una
# primera version estaban en la lista y el checker senalaba texto perfectamente
# correcto en seis paginas, que es la forma mas rapida de que un checker deje de
# leerse. Solo van los singulares.
ACCENTED_FORM = {
    "maximo": "máximo", "maxima": "máxima", "maximos": "máximos", "maximas": "máximas",
    "minimo": "mínimo", "minima": "mínima", "tamano": "tamaño", "tamanos": "tamaños",
    "anadir": "añadir", "tambien": "también", "aqui": "aquí", "asi": "así",
    "segun": "según", "informacion": "información", "seleccion": "selección",
    "descripcion": "descripción", "generacion": "generación", "opcion": "opción",
    "version": "versión", "edicion": "edición", "pagina": "página",
    "paginas": "páginas", "linea": "línea", "lineas": "líneas",
    "parrafo": "párrafo", "parrafos": "párrafos", "capitulo": "capítulo",
    "capitulos": "capítulos", "analisis": "análisis", "estadistica": "estadística",
    "metrica": "métrica", "metricas": "métricas", "rapido": "rápido", "rapida": "rápida",
    "unico": "único", "unica": "única", "ultimo": "último", "ultima": "última",
    "proximo": "próximo", "proxima": "próxima", "despues": "después",
    "ademas": "además", "todavia": "todavía", "ingles": "inglés", "frances": "francés",
    "aleman": "alemán", "ortografia": "ortografía", "silaba": "sílaba",
    "silabas": "sílabas", "puntuacion": "puntuación", "acentuacion": "acentuación",
    "deberia": "debería", "podria": "podría", "estara": "estará", "habra": "habrá",
    "deteccion": "detección", "conexion": "conexión", "revision": "revisión",
    "actualizacion": "actualización", "comprobacion": "comprobación",
    "representacion": "representación", "garantia": "garantía", "traves": "través",
    "historico": "histórico", "historica": "histórica", "articulo": "artículo",
    "articulos": "artículos", "categoria": "categoría", "corazon": "corazón",
    "metodologia": "metodología", "recepcion": "recepción", "clasico": "clásico",
    "clasica": "clásica", "practico": "práctico",  # «practica» también es el verbo practicar.
    "tecnico": "técnico", "tecnica": "técnica", "publicacion": "publicación",
    "traduccion": "traducción", "narracion": "narración", "ficcion": "ficción",
    "cronologia": "cronología", "biografia": "biografía", "quiza": "quizá",
}
WORD_RE = re.compile(
    r"\b(" + "|".join(sorted(ACCENTED_FORM, key=len, reverse=True)) + r")\b", re.IGNORECASE
)

# Literales de cadena de JS. El backtick se construye por codigo para que no
# haya dudas sobre el escapado dentro del propio patron.
_BS = chr(92)
_QUOTES = "['" + '"' + chr(96) + "]"
JS_STRING_RE = re.compile(
    "(" + _QUOTES + ")((?:" + _BS + _BS + ".|(?!" + _BS + "1)[^" + _BS + _BS + _BS + "n])*)" + _BS + "1"
)

SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b.*?</\1>", re.S | re.I)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
TAG_RE = re.compile(r"<[^>]+>")


def html_visible_chunks(src: str) -> tuple[str, list[tuple[int, int, str]]]:
    """(fuente limpia, [(posición, línea aproximada, texto que ve el lector)]).

    La fuente limpia conserva las posiciones del HTML salvo comentarios, scripts y estilos, que se vacían: así el
    contrato previo a la PR de la carga puede ver qué ficha (`data-book-id`, enlace a /libros/) rodea cada trozo."""
    out: list[tuple[int, int, str]] = []
    blank = lambda m: re.sub(r"[^\n]", " ", m.group(0))  # mismo largo: las posiciones siguen valiendo
    cleaned = SCRIPT_STYLE_RE.sub(blank, COMMENT_RE.sub(blank, src))
    pos, line = 0, 1
    for m in list(TAG_RE.finditer(cleaned)) + [None]:
        end = m.start() if m else len(cleaned)
        chunk = cleaned[pos:end]
        if chunk.strip():
            # «Juliette&#x27;s» es «Juliette's», no «Juliette s»
            out.append((pos, line, html.unescape(chunk)))
        if m:
            line += cleaned.count("\n", pos, m.end())
            pos = m.end()
    return cleaned, out


def html_visible_text(src: str) -> list[tuple[int, str, str]]:
    """Texto que ve el lector, con el numero de linea aproximado."""
    return [(line, text, text) for _, line, text in html_visible_chunks(src)[1]]


def js_strings(src: str) -> list[tuple[int, str, str]]:
    """Literales de JS con frase. Lineal en el tamaño del fichero: `assets/page-order.generated.js` crece con cada
    libro, y recontar las líneas desde el principio en cada literal colgó la CI a los 50 min (#1510, 21/11)."""
    out: list[tuple[int, str, str]] = []
    lines = src.splitlines()
    line_no, counted = 1, 0
    for m in JS_STRING_RE.finditer(src):
        text = m.group(2)
        # Una frase para el usuario tiene espacios; sin ellos es un identificador,
        # una clase CSS, una clave o una ruta.
        if len(text) < 8 or " " not in text:
            continue
        if text.startswith(("http", "/", "./", "../")) or "://" in text:
            continue
        line_no += src.count("\n", counted, m.start())
        counted = m.start()
        context = lines[line_no - 1] if line_no <= len(lines) else text
        out.append((line_no, text, context))
    return out


def is_technical_use(text: str, word: str, context: str = "") -> bool:
    """Descarta los usos donde la forma sin tilde es la correcta.

    Tres casos reales de este repositorio:

    - Nombre de fichero o ruta: el README del kit de prensa lista
      `textos/biografia-corta.txt`, y ese fichero se llama asi de verdad.
    - Termino de busqueda: book-page-audit-rules.js rastrea el texto de una
      pagina ajena y necesita las dos grafias, por lo que escribe
      'primer capitulo','primer capítulo' una al lado de la otra. Por eso se
      mira la LINEA entera y no solo el literal: las dos variantes son cadenas
      distintas, y comparando solo dentro de una nunca se veria la pareja.
    - Slug o identificador pegado a guiones bajos o barras.
    """
    accented = ACCENTED_FORM.get(word)
    haystack = (context or text).lower()
    if accented and accented.lower() in haystack:
        return True
    for m in re.finditer(r"\b" + re.escape(word) + r"\b", text, re.IGNORECASE):
        if not technical_occurrence(text, m) and not surname_occurrence(text, m):
            return False  # al menos un uso es texto normal
    return True


# Formas sin tilde que también son apellido o nombre («Mateo Aleman», «Frances»).
SURNAMES = {"aleman", "frances", "ingles", "corazon"}
NAME_BEFORE = re.compile(r"(?:^|[—·,;&]|\sy\s|\sde\s)\s*(?:por\s+)?(?:[^\W\d_a-zß-öø-ÿ][\w.'’-]*\s+){1,4}$")


def surname_occurrence(text: str, m: re.Match) -> bool:
    """Un apellido al final de un nombre: «Título — Canónigo Aleman», «Canónigo Aleman».

    Los nombres de autor se publican como vienen: señalarlos no los corrige. Origen (29 y 30/11): isbn-9781021184856
    costó a dos cargas una vuelta de montaje de ~80 min y ambas se cancelaron por tiempo. Va aquí y no en
    `technical_occurrence` a propósito: la reparación de títulos («Diccionario Español Aleman») sigue actuando.

    También un nombre de pila en mayúscula a mitad de frase, tras una palabra en minúscula: «su esposa Frances en
    Richmond» (biografía de Poe, #1980, 08/12). En español el gentilicio nunca va en mayúscula a mitad de frase."""
    if not (m.group().lower() in SURNAMES and m.group()[0].isupper() and not m.group().isupper()):
        return False
    if AUTHORS_LIST_BEFORE.search(text[:m.start()]):
        return True  # «Autores: Mateo Aleman.» en la descripción de una editorial; «Libros de Mateo Aleman…» en su ficha (25/12)
    before = MID_SENTENCE_BEFORE.search(text[:m.start()])
    if before and before.group(1).lower() not in FUNCTION_WORDS:
        return True  # «esposa Frances»; «Curso de Aleman» o «Aprende en Frances» siguen siendo idiomas
    return (re.match(r"\s*(?:$|[,;·&—]|y\s)", text[m.end():]) is not None
            and NAME_BEFORE.search(text[:m.start()]) is not None)


AUTHORS_LIST_BEFORE = re.compile(r"(?:\bAutor(?:es|a)?:\s(?:[^:]*[\s,])?|^\s*Libros de\s(?:\S+\s){0,4})[^\W\d_a-zß-öø-ÿ][\w.'’-]*\s+$")
MID_SENTENCE_BEFORE = re.compile(r"\b([a-zß-öø-ÿ][\w'’-]*)\s+$")
FUNCTION_WORDS = {"a", "al", "de", "del", "en", "para", "por", "sobre", "con", "sin", "desde", "hacia", "y", "e", "o",
                  "u", "el", "la", "los", "las", "un", "una", "lo", "su", "sus", "que", "es", "como", "entre"}
NAME_PAIR_AFTER = re.compile(r"\s+y\s+([^\W\d_a-zß-öø-ÿ][\w'’-]*)")


def names_in(texts) -> set[str]:
    """Palabras de SURNAMES que un mismo documento usa sin duda como nombre: «la estudiante Frances», «Frances y Bobbi».

    28/12 (run 52343182256): la página de «Conversaciones entre amigos» habla de su protagonista, Frances, también tras una
    palabra de enlace («la voz interior de Frances»), donde sola no se distingue de «traducida del Ingles». Si el mismo
    documento la nombra así en otro sitio, en mayúscula es ella."""
    languages = set(ACCENTED_FORM) | {v.lower() for v in ACCENTED_FORM.values()}
    out: set[str] = set()
    for text in texts:
        for m in WORD_RE.finditer(text):
            word = m.group()
            if word.lower() not in SURNAMES or not word[0].isupper() or word.isupper():
                continue
            pair = NAME_PAIR_AFTER.match(text, m.end())
            before = MID_SENTENCE_BEFORE.search(text[:m.start()])
            if (before and before.group(1).lower() not in FUNCTION_WORDS) or (pair and pair.group(1).lower() not in languages):
                out.add(word.lower())
    return out


def named(text: str, word: str, names: set[str]) -> bool:
    """`word` es en todo `text` el nombre que el documento ya ha reconocido (ver names_in): siempre en mayúscula."""
    return word in names and all(w[0].isupper() for w in re.findall(r"\b" + re.escape(word) + r"\b", text, re.IGNORECASE))


def award_titles() -> set[str]:
    """Títulos de obra del palmarés de los premios. Solo los de varias palabras: uno de una («Ultima») eximiría esa palabra en toda la web."""
    path = ROOT / "data/reading-premios-palmares.json"
    found: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("obra"), str) and len(node["obra"].split()) > 1:
                found.add(node["obra"])
            node = list(node.values())
        if isinstance(node, list):
            for child in node:
                walk(child)

    if path.is_file():
        walk(json.loads(path.read_text(encoding="utf-8")))
    return found


@functools.lru_cache(maxsize=1)
def screen_names() -> dict[str, tuple[str, ...]]:
    """{«frances»: («Frances de la Tour»,)}: quienes salen en data/reading-pantalla.json con una palabra de la lista en el nombre.

    28/12: «Frances de la Tour» (Harry Potter, Outlander) dejó en rojo «Check content indexes» en unas 15 páginas. La frase que
    la rodea no basta para reconocerla («de» también sigue a un idioma); el dato dice que es una persona.

    28/12: y el título de cada banda sonora (`obras.*.musica[].titulo`), que es el nombre del producto en Amazon Music y se
    publica tal cual (obras_pantalla.leer no le pone tildes): «Alice In Wonderland Original Soundtrack (English Version)»
    dejó «Check content indexes» en rojo con 199 «version» (run 52343182256).

    02/01: y el título de cada obra premiada (data/reading-premios-palmares.json), en su idioma: «L'ultimo arrivato» (Campiello
    2012) lo dejó en rojo por «ultimo» (run 53241609620)."""
    path = ROOT / "data/reading-pantalla.json"
    found: dict[str, set[str]] = {}
    if path.is_file():
        for work in (json.loads(path.read_text(encoding="utf-8")).get("obras") or {}).values():
            discs = [disc["titulo"] for disc in work.get("musica") or () if disc.get("titulo")]
            # Y sus paréntesis sueltos: el texto de la obra cita «Barou Theme (Epic Version)» sin «BLUE LOCK Soundtrack:».
            names = discs + [part for title in discs for part in re.findall(r"[(\[][^()\[\]]+[)\]]", title)]
            for piece in work.get("piezas") or ():
                names += (*piece.get("reparto", ()), *piece.get("direccion", ()), *piece.get("creacion", ()), *piece.get("musica", ()))
            for name in names:
                for word in WORD_RE.findall(name):
                    found.setdefault(word.lower(), set()).add(name)
    for title in award_titles():
        for word in WORD_RE.findall(title):
            found.setdefault(word.lower(), set()).add(title)
    return {word: tuple(sorted(names)) for word, names in found.items()}


def technical_occurrence(text: str, m: re.Match) -> bool:
    """Una aparición concreta donde la forma sin tilde es la correcta (ver is_technical_use)."""
    for name in screen_names().get(m.group().lower(), ()):
        # Sin \b en los bordes: un título puede acabar en «)» o «]» («(English Version)»), y ahí \b no casa.
        if any(n.start() <= m.start() and m.end() <= n.end() for n in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text)):
            return True
    before = text[max(0, m.start() - 1):m.start()]
    after = text[m.end():m.end() + 5]
    if before in ("/", "-", "_", "."):
        return True
    if re.match(r"[-_/.][a-z0-9]", after, re.I):
        return True
    if m.group()[0].isupper() and re.match(r"\s+[A-ZÁÉÍÓÚÑ]", text[m.end():m.end() + 3]):
        return True  # nombre propio: «Frances Burney»
    # Una tarjeta puede cortar el apellido: «…, de Frances…» sigue siendo un nombre.
    if (m.group()[0].isupper() and re.fullmatch(r'…\s*', text[m.end():])
            and re.search(r'\b(?:de|por)\s+$', text[:m.start()], re.I)):
        return True
    # Y un rótulo cortado puede llevarse la palabra en mayúscula que lo marcaba como Título En Mayúsculas: si la
    # siguiente se cortó, decide la anterior. Origen (15/12, #2314): el pie Anterior/Siguiente corta a 160 caracteres
    # «…La Unica Linea De Varones…» en «…La Unica Linea…», y la ficha pasaba mientras su rótulo fallaba.
    if (m.group()[0].isupper() and re.fullmatch(r'…\s*', text[m.end():])
            and re.search(r"\b[A-ZÁÉÍÓÚÑ][\w'’]*\s+$", text[:m.start()])):
        return True
    if re.search(r"\w['’]s\s+$", text[:m.start()]):
        return True  # inglés tras un posesivo: «Juliette's version» (lote 42444782344, título de HarperCollins)
    if re.search(r"\bThe\s+(?:[A-Z][\w'’]*\s+)*$", text[:m.start()]):
        return True  # inglés tras «The»: la saga «The Taylors Version» (30/12, run 52796291660)
    return False


def _cased(word: str, accented: str) -> str:
    if word.isupper() and len(word) > 1:
        return accented.upper()
    return accented[0].upper() + accented[1:] if word[0].isupper() else accented


def restore_accents(text: str) -> str:
    """El mismo texto con las tildes que este comprobador exige; idempotente.

    Para datos que llegan de fuentes externas sin tildes («Nueva edicion integral», sync 42444782344): la
    ingesta los repara con esta función en vez de fallar en la CI de la PR. Solo toca las apariciones que
    main() señalaría, con la misma lista y las mismas excepciones."""
    def fix(m: re.Match) -> str:
        if technical_occurrence(text, m):
            return m.group()
        return _cased(m.group(), ACCENTED_FORM[m.group().lower()])

    return WORD_RE.sub(fix, text)


QUOTED_RE = re.compile(r'«[^»]*»|"[^"]*"|“[^”]*”')


def repair_prose(text: str, titles: tuple[str, ...] = ()) -> str | None:
    """Prosa propia lista para una página: recupera las tildes que main() señalaría, o None si aun así la señalaría.

    10/12 (#2087, run 48649594496): dos textos con «edicion» dejaron sin publicar 2598 fichas. El builder repara lo
    reparable y retira solo el texto que no lo es. No toca lo citado ni los títulos de `titles` (obras en otro idioma,
    que además el comprobador exime en las fichas de autor); lo que el comprobador no señala queda igual."""
    exempt = {w.lower() for title in titles for w in re.findall(r"\w+", title)}
    out = []
    for line in text.split("\n"):
        flagged = set(flagged_words(line)) - exempt
        if flagged:
            spans = [m.span() for m in QUOTED_RE.finditer(line)]
            spans += [m.span() for title in titles if title for m in re.finditer(re.escape(title), line)]

            def fix(m: re.Match) -> str:
                if (m.group().lower() not in flagged or any(a <= m.start() and m.end() <= b for a, b in spans)
                        or technical_occurrence(line, m) or surname_occurrence(line, m)):
                    return m.group()
                return _cased(m.group(), ACCENTED_FORM[m.group().lower()])

            line = WORD_RE.sub(fix, line)
            if set(flagged_words(line)) - exempt:
                return None
        out.append(line)
    return "\n".join(out)


# ---- Texto generado (ChatGPT, Meta): marcado del chat y nombres internos ------------------------------------------
# 11/12 (#2087): «según formatos_disponibles» y «【entity-Kindle¦canonical_name=Kindle】» estaban publicados en cientos
# de fichas. Lo usan el builder (al publicar, con el código de main) y los validadores de textos (al guardar). Vive
# aquí y no en un módulo propio porque este fichero ya es entrada de los builders (materializar_generados.FUENTES).
CHAT_MARKUP = tuple((re.compile(p), r) for p, r in (
    (r'【entity-([^¦】]*)(?:¦[^】]*)?】', r'\1'),
    (r'entity\[\s*"[^"]*"\s*,\s*"([^"]*)"[^\]]*\]', r'\1'),
    (r'\bentity\[\s*"[^"]*"\s*,\s*"([^"]*)"[^\]]*\]', r'\1'),
    (r'[ \t]*(?:file)?cite[^]*', ''),
    (r'[ \t]*【\d+†[^】]*】', ''),
    (r'[ \t]*:?contentReference\[oaicite:\d+\](?:\{index=\d+\})?', ''),
    (r'[?&]utm_source=chatgpt\.com(?=$|[\s)\]#])', ''),
    (r'[ \t]*\(\[[^\]]*\]\(https?://[^)\s]*\)\)', ''),
    (r'\[([^\]]*)\]\(https?://[^)\s]*\)', r'\1'),
    (r'\*\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*\*', r'\1'),
))
# Claves y valores de las evidencias que el modelo copia en la frase: casi siempre son un inciso que sobra
# («circula en tapa blanda según formatos_disponibles»); si la frase quedara coja, se dicen en español.
FIELD_REWRITES = tuple((re.compile(p, re.IGNORECASE), r) for p, r in (
    (r'((?:^|[.!?] ))En formatos_disponibles,? (\w)', lambda m: m.group(1) + m.group(2).upper()),
    (r'\b(está|están|consta|figura|aparece)( (?:según|en|dentro de) )formatos_disponibles(?=\s*(?:[.;:]|$))',
     r'\1\2los formatos disponibles'),
    (r',? (?:según|en|dentro de) formatos_disponibles\b', ''),
    (r'\b(los|estos|esos|sus|otros) formatos_disponibles\b', r'\1 formatos disponibles'),
    (r'^formatos_disponibles\b', 'Los formatos disponibles'),
    (r'\bformatos_disponibles\b', 'los formatos disponibles'),
    (r',? según numero_paginas\b', ''),
    (r' (?:y|con) formato_edicion [a-z-]+', ''),
    (r' recogid[oa]s en afines_catalogo\b', ''),
    (r'(?<![/\w-])tapa-(blanda|dura)(?![/\w-])', r'tapa \1'),
))
# Frases que hablan de la base de datos y no del libro. Solo en frases sobre formatos o edición: «el registro
# poético» o «errores en los datos» son prosa legítima.
FORMAT_TALK = re.compile(r'kindle|audio|tapa|formato|versi[oó]n|edici[oó]n|p[aá]ginas|digital|ISBN|opci[oó]n', re.IGNORECASE)
_RECORD = r'(?:este registro|el registro|los datos(?: disponibles| actuales| facilitados| proporcionados)?)'
RECORD_REWRITES = tuple((re.compile(p), r) for p, r in (
    (rf'^En {_RECORD},? (\w)', lambda m: m.group(1).upper()),
    (rf'(?:,? (?:registrad|recogid|listad)[oa]s?)? (?:en|para|seg[uú]n) {_RECORD}'
     r'(?=\s*(?:[.,;:)]|$)| (?:versi[oó]n|edici[oó]n|opci[oó]n|otr[oa]s?)\b)', ''),
    (r' del registro(?=\s*(?:[.,;:)]|$))', ''),
    (r',? seg[uú]n (?:la )?sinopsis(?=\s*(?:[.,;:)]|$))', ''),
))
RECORD_LEFT = re.compile(r'\beste registro\b(?! de)|\b(?:en|para) el registro\b(?=\s*(?:[.,;:)]|$))|'
                         r'\blos datos (?:disponibles|actuales|facilitados|proporcionados|suministrados|aportados)\b|'
                         r'\b(?:en|seg[uú]n) los datos\b(?=\s*(?:[.,;:)]|$))', re.IGNORECASE)
# Lo que no puede quedar: restos de marcado o claves internas que no se saben reescribir.
INTERNAL_LEFT = re.compile(
    r'[-【】〖〗¦]|oaicite|contentReference|canonical_name|utm_source=chatgpt|```|\*\*(?=[^\s*])[^*\n]+\*\*|'
    r'\bturn\d+(?:search|view|news|fetch|file)\d+|\b(?:formatos_disponibles|sinopsis_editorial|afines_catalogo|textos_afines|'
    r'numero_paginas|edad_recomendada|formato_edicion|fecha_publicacion|avisos_contenido|clasificacion_actual|'
    r'modulos_permitidos|para_quien|edad_y_sensibilidad|encaje_documentado|esta_edicion|temas_y_enfoque|'
    r'contenido_y_uso|como_se_utiliza|edad_y_formato|que_formato_elegir|lecturas_afines|genero_gpt|publico_gpt|'
    r'libros_en_la_web|candidatos_parecidos|autores_frecuentes|generos_frecuentes|por_donde_empezar|'
    # 25/12: «…en la ruta de genero_amazon. Ophelia llega…» se publicó porque las claves nuevas no estaban en la lista;
    # tests/test_claves_internas.py comprueba que están todas las que reciben las IA.
    r'\w+_amazon|otros_papeles|medidas_y_peso|afines_ids|fecha_revision|fuente_hash)\b|(?<![:\w])null\b')


# Palabras que en español llevan tilde siempre y que no existen en otra lengua que se cite aquí.
# «frances» e «ingles», solo en minúscula: Frances e Ingles son nombres de persona.
ALWAYS_ACCENTED = re.compile(r"\b(?:\w{3,}cion|tambien|segun|despues|ademas|nacio|espanol\w*|espana|peliculas?|"
                             r"\w{4,}grafic[oa]s?|unicamente|busqueda|(?-i:frances|ingles))\b", re.IGNORECASE)
ACCENTED_CHAR = re.compile(r"[áéíóúñ]", re.IGNORECASE)


def unaccented_prose(text: str) -> bool:
    """El texto entero se escribió sin tildes («un teologo, historiador y publicista catolico frances»).

    26/12: Gemini devolvió así 15 biografías de autor y una de sello. `repair_prose` solo recupera las palabras de su
    lista, así que quedaban a medias y publicadas: un texto así se vuelve a pedir, no se repara."""
    accents = len(ACCENTED_CHAR.findall(text))
    # En español hay unas 20 letras con tilde o eñe por cada 1.000: ninguna en 600 no es casualidad.
    # 29/12: los campos de una película son más cortos (300-400) y uno así se publicó; ahí hace falta además una de la lista.
    faltas = len(ALWAYS_ACCENTED.findall(text))
    return max(2, accents) < faltas or (not accents and (len(text) > 600 or (faltas > 0 and len(text) > 250)))


def algun_campo_sin_tildes(*textos: str | None) -> bool:
    """Un campo sin tildes junto a otro bien escrito: el conjunto parece correcto y la ficha no se volvía a pedir (29/12)."""
    return any(unaccented_prose(t) for t in textos if t)


def clean_generated(text: str) -> str | None:
    """El texto generado sin marcado del chat ni nombres internos, o None si no se puede limpiar sin riesgo."""
    for pattern, new in CHAT_MARKUP + FIELD_REWRITES:
        text = pattern.sub(new, text)
    parts = re.split(r'((?<=[.!?])\s+)', text)
    for i in range(0, len(parts), 2):
        if FORMAT_TALK.search(parts[i]):
            for pattern, new in RECORD_REWRITES:
                parts[i] = pattern.sub(new, parts[i])
            if RECORD_LEFT.search(parts[i]):
                return None
    text = "".join(parts)
    return None if INTERNAL_LEFT.search(text) else text


def files():
    for pattern in ("*.html", "*.js"):
        for path in sorted(ROOT.rglob(pattern)):
            rel = path.relative_to(ROOT)
            if any(part in SKIP_PARTS or part.startswith(".preview-dist-") for part in rel.parts):
                continue
            yield rel.as_posix(), path


AUTHOR_PAGE = re.compile(r"(?:^|/)recomendaciones/autores/([^/]+)/index\.html$")
PERSON_PAGE = re.compile(r"(?:^|/)recomendaciones/(?:autores|traductores|ilustradores|narradores|actores|directores|musicos)/[^/]+/index\.html$")
PUBLISHER_PAGE = re.compile(r"(?:^|/)recomendaciones/editoriales/([^/]+)/index\.html$")
SAGA_PAGE = re.compile(r"(?:^|/)recomendaciones/sagas/([^/]+)/index\.html$")


BOOK_PAGE = re.compile(r"(?:^|/)recomendaciones/libros/[^/]+/index\.html$")
ABOUT_AUTHOR = re.compile(r'<section class="bk-caja bk-autor".*?</section>', re.DOTALL)


def about_author_page(rel: str, src: str) -> str:
    """Ruta de la ficha del autor que presenta una ficha de libro, o ''.

    26/12: el bloque «Sobre el autor» repite la presentación de esa ficha, con los mismos títulos originales («Linea
    nigra»); lo que allí no es una falta tampoco lo es aquí (run 51997642027)."""
    section = ABOUT_AUTHOR.search(src) if BOOK_PAGE.search(rel.replace("\\", "/")) else None
    link = re.search(r'href="[^"]*?(recomendaciones/autores/[^/"]+/)"', section.group()) if section else None
    return link.group(1) + "index.html" if link else ""


HUB_PAGE = re.compile(r"(?:^|/)recomendaciones/(?:autores|editoriales)/(?:pagina/\d+/)?index\.html$")
CARD_FICHA = re.compile(r'class="catalogue-card__ficha" href="[^"]*?(recomendaciones/(?:autores|editoriales)/[^/"]+/)"')


def card_fichas(rel: str, src: str) -> set[str]:
    """Fichas de autor o sello que presentan las tarjetas de un índice (autores/, editoriales/ y sus páginas).

    01/01 (#3639, run 53154768521): la tarjeta de autor del índice repite la presentación de su ficha, con los mismos
    títulos originales («Minima moralia», «Linea nigra», «Cloaca maxima»); lo que allí no es falta tampoco lo es aquí."""
    if not HUB_PAGE.search(rel.replace("\\", "/")):
        return set()
    return {path + "index.html" for path in CARD_FICHA.findall(src)}


def own_title_words(rel: str) -> set[str]:
    """Palabras de los títulos de obra del texto propio de una ficha de autor.

    24/11: la ficha cita obras con su título original («L'ultimo giorno di Roma», «Linea nigra», «Biografia del
    foc»); en italiano o catalán no llevan tilde y no son faltas. Vale para cualquier campo `titulo*` del JSON
    publicado en data/reading-author-texts/, no para una lista de palabras.

    27/12: lo mismo en la ficha de un sello con su JSON de data/reading-publisher-texts/: sus fuentes se citan con el
    título de la página externa tal como viene («Telenovela: historias para el corazon - Librería Papelería
    Santander», 100-acres), y la construcción publica títulos y URL sin tocarlos (run 52126683796).
    """
    rel = rel.replace("\\", "/")
    match = AUTHOR_PAGE.search(rel)
    folder = "data/reading-author-texts"
    if not match:
        match, folder = PUBLISHER_PAGE.search(rel), "data/reading-publisher-texts"
    if not match:
        match, folder = SAGA_PAGE.search(rel), "data/reading-saga-texts"
    if not match:
        return set()
    path = ROOT / folder / f"{match.group(1)}.json"
    if not path.is_file():
        return set()
    import json

    words: set[str] = set()

    # 30/12: el nombre de una saga también es un título de obra en su idioma: «The Taylors Version» (Elizabeth Eulberg)
    # dejó «Check content indexes» en rojo por «version» (run 52796291660). Va en `obras[].saga` y en `sagas[].nombre`.
    def walk(node, key="", parent=""):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, k, key)
        elif isinstance(node, list):
            for v in node:
                walk(v, key, parent)
        elif isinstance(node, str) and (key.startswith("titulo") or key == "saga" or (parent == "sagas" and key == "nombre")):
            words.update(w.lower() for w in re.findall(r"\w+", node))

    walk(json.loads(path.read_text(encoding="utf-8")))
    return words


H1_RE = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.IGNORECASE | re.DOTALL)


def author_name_words(rel: str, src: str) -> set[str]:
    """Palabras del nombre que titula una ficha de persona (de cualquier oficio): es una firma, se publica como viene.

    Reconocerlo por la frase que lo rodea se quedó corto tres veces («Canónigo Aleman escribe sobre todo…»,
    «Preguntas frecuentes sobre Canónigo Aleman», 26/12, run 51869989828): el <h1> de su ficha lo dice sin adivinar."""
    if not PERSON_PAGE.search(rel.replace("\\", "/")):
        return set()
    match = H1_RE.search(src)
    return {w.lower() for w in re.findall(r"\w+", re.sub(r"<[^>]+>", " ", match.group(1)))} if match else set()


def scan(rel: str, path: Path) -> list[tuple[str, int, str, str]]:
    """(ruta, línea, palabra sin tilde, texto) de un fichero; lo usa también el contrato previo a la PR de la carga."""
    src = path.read_text(encoding="utf-8", errors="replace")
    pieces = html_visible_text(src) if path.suffix == ".html" else js_strings(src)
    titles = names = None
    out = []
    for line, text, context in pieces:
        for word in flagged_words(text, context):
            if titles is None:
                titles = own_title_words(rel) | own_title_words(about_author_page(rel, src)) | author_name_words(rel, src)
                for ficha in card_fichas(rel, src):
                    titles |= own_title_words(ficha)
                names = names_in(t for _, t, _ in pieces)
            if word in titles or named(text, word, names):
                continue
            out.append((rel, line, word, re.sub(r"\s+", " ", text).strip()))
    return out


def flagged_words(text: str, context: str = "") -> list[str]:
    """Palabras sin tilde de un trozo de texto que este comprobador señala."""
    return [w for w in sorted(set(w.lower() for w in WORD_RE.findall(text))) if not is_technical_use(text, w, context)]


def main() -> int:
    findings: list[str] = []
    scanned = 0
    for rel, path in files():
        scanned += 1
        for rel, line, word, text in scan(rel, path):
            findings.append(f'{rel}:{line}: "{word}" deberia ser "{ACCENTED_FORM[word]}" — {text[:110]}')

    if findings:
        print(f"COPY TILDES: FAILED ({len(findings)})")
        for f in findings:
            print(f"- {f}")
        return 1
    print(f"COPY TILDES: OK ({scanned} ficheros HTML/JS revisados)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
