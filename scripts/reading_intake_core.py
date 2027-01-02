#!/usr/bin/env python3
"""Funciones puras para la futura ingesta de libros (sin red, LLM ni efectos).

NO lee Amazon, NO descarga portadas, NO publica HTML.
Contrato de referencia: .github/plans/ingesta-automatica-libros-editoriales-2026-10-20.md.
"""
from __future__ import annotations

import json
import re
import html
import unicodedata
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))  # cargado por ruta (tests): el hermano no está en sys.path
from author_names import author_index as _author_index, collective_fold, may_have_card as _may_have_card, resolve_author

_ISBN13 = re.compile(r"97[89]\d{10}\Z")
_ISBN10 = re.compile(r"\d{9}[\dX]\Z")
_ASIN = re.compile(r"[A-Z0-9]{10}\Z")
_TAG = re.compile(r"[a-zA-Z0-9-]+\Z")
_PARTIAL_DATE = re.compile(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?\Z")
_UNKNOWN_PUBLISHERS = {
    "independently published", "kdp", "createspace independent publishing platform",
    "self-published", "autopublicado", "autoeditado",
}


def normalize_text(value: str) -> str:
    """Normalización para alias; NO usar como texto público ni ID canónico."""
    folded = unicodedata.normalize("NFKD", str(value).casefold())
    ascii_text = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", ascii_text).split())


_SPACE_RUN = re.compile(r"\s{2,}")
# «A bordo de sí misma :los relatos…», «The Hidden Society : Sueños»: el espacio va después de los dos puntos, no antes.
# Solo entre letras: «1 : 2», «Re:Zero» y las horas no se tocan.
_LETTER = re.compile(r"[^\W\d_]")


_SPACE_COLON = re.compile(r"\s:")


def _glue_colons(text: str) -> str:
    """«letra  :: sub» → «letra: sub» en una pasada lineal (sin regex con retroceso, Sonar S8786).

    Exige letra antes del hueco y, tras los dos puntos y sus espacios, un carácter que no sea espacio ni «)».
    """
    if not _SPACE_COLON.search(text):  # casi todos: 160.000 llamadas por construcción recorrían la sinopsis letra a letra
        return text
    out, i, n = [], 0, len(text)
    while i < n:
        if text[i].isspace() and i and _LETTER.match(text[i - 1]):
            j = i
            while j < n and text[j].isspace():
                j += 1
            k = j
            while k < n and text[k] == ":":
                k += 1
            m = k
            while m < n and text[m].isspace():
                m += 1
            if k > j and m < n and text[m] != ")":
                out.append(": ")
                i = m
            else:
                out.append(text[i:j])
                i = j
            continue
        out.append(text[i])
        i += 1
    return "".join(out)
_SPACE_BEFORE_PUNCT = re.compile(r"(?<=\w)[ \t\u00a0]+(?=[,.;:)!?])")  # mismo criterio que test_reading_full_synopsis_taxonomy


def tidy_prose(value: str) -> str:
    """Quita el espacio tipográfico ante signos de puntuación («palabra ,» → «palabra,»).

    2026-11-04: una sinopsis de Penguin con «… vida .» tumbó en la puerta de tests una ronda de
    ingesta entera (22 libros aceptados). Se corrige al escribir, no ficha a ficha.
    """
    return _SPACE_BEFORE_PUNCT.sub("", value) if isinstance(value, str) else value


def decode_text_entities(value: str) -> str:
    """Decode bounded layers of complete entities, leaving bare ampersands alone.

    Some publishers nest &amp;nbsp; in their prose. The result is still plain
    text: callers must escape it when writing HTML, as for any imported text.
    """
    text = str(value)
    entity = r'&(?:#[xX][0-9a-fA-F]+|#[0-9]+|[a-zA-Z][a-zA-Z0-9]+);'
    for _ in range(3):
        decoded = re.sub(entity, lambda m: html.unescape(m[0])
                         if m[0].startswith('&#') or m[0][1:] in html.entities.html5 else m[0], text)
        if decoded == text:
            break
        text = decoded
    return text


def clean_title(value: str) -> str:
    """Texto público de título: colapsa secuencias de 2+ espacios (incluidos los
    Unicode) en un único espacio, recorta los bordes y pega los dos puntos a la palabra anterior («tema :sub» → «tema: sub»). Idempotente; un espacio
    suelto (p. ej. NBSP legítimo), la puntuación, tildes y demás Unicode no se tocan."""
    return _glue_colons(_SPACE_RUN.sub(" ", str(value))).strip()


_NAME_PARTICLES = {"de", "del", "la", "las", "los", "y", "van", "von", "der", "da", "di", "du", "le"}


def clean_author(value: str) -> str:
    """Nombre de autor público: los que llegan enteros en mayúsculas («JØRN LIER HORST») pasan a
    «Jørn Lier Horst»; las partículas van en minúscula salvo al inicio. Los demás no se tocan."""
    name = clean_title(value)
    letters = [ch for ch in name if ch.isalpha() and ch not in 'ªº']  # «Mª» no es minúscula
    # Un seudónimo de una palabra en mayúsculas («KKAM») es estilo del autor, no un fallo de la fuente.
    if " " not in name or not all(ch.isupper() for ch in letters):
        return name
    words = []
    for i, word in enumerate(name.lower().split(" ")):
        if i and word in _NAME_PARTICLES:
            words.append(word)
        else:
            words.append("-".join(re.sub(r"^(\W*)(\w)", lambda m: m.group(1) + m.group(2).upper(), part)
                                  for part in word.split("-")))
    return " ".join(words)


# Barra con o sin espacios: «A / B» y también «Cyril Lieron/Benoît Dahan», «Delitte/ Baiguera» (15/12/2026: 7 libros con dos
# personas en una firma). Con espacios solo en un lado la fuente sigue separando a dos autores.
_AUTHOR_SEPARATOR = re.compile(r"\s*/\s*|\s*;\s*")
# Años de vida pegados al nombre por la fuente («José María 1860-1933 Vargas Vila»): no son parte de la firma.
_LIFE_YEARS = re.compile(r"\s*\(?\b\d{3,4}\s*-\s*\d{3,4}\b\)?\s*")
_HANDLE = re.compile(r"\s*\(?@[\w.]+\)?")
# Rol editorial pegado al nombre: «(Ed.) José Rico Pavés», «Ana Gil (coord.)», «trad. Luis Paz». No es parte del nombre.
_ROLE = re.compile(r"\s*[\(\[]\s*(?:eds?|ed\.?\s*lit|coords?|dirs?|comps?|trads?|ilustr?|il|pr[oó]l|sel|ed\.\s*a\s*cargo\s*de)\.?\s*[\)\]]\s*"
                   r"|^\s*(?:eds?|coords?|dirs?|comps?|trads?|ilustr?|adapt)\.\s+"
                   r"|,?\s+\(?(?:editor|editora|coordinador|coordinadora|traductor|traductora|ilustrador|ilustradora)\)?\s*$"
                   # 22/12: «Adaptación de Sara Torrico», «Ilustraciones de…», «Prólogo de…»: el crédito escrito con palabras
                   # creaba una ficha de autor «adaptacion-de-sara-torrico» (QA Copilot H-2, 3 fichas).
                   r"|^\s*(?:adaptaci[oó]n|adaptad[oa]|versi[oó]n|traducci[oó]n|traducid[oa]|ilustraci[oó]n(?:es)?|ilustrad[oa]"
                   r"|pr[oó]logo|ep[ií]logo|selecci[oó]n|edici[oó]n|introducci[oó]n|notas|coordinaci[oó]n|direcci[oó]n"
                   r"|compilaci[oó]n|textos?|gui[oó]n|dibujos?)\s+(?:de|por|a\s+cargo\s+de)\s+", re.I)
_PAREN = re.compile(r"^(?P<name>[^()]+?)\s*\((?P<alias>[^()]+)\)$")
# Lo que la fuente mete entre paréntesis y no es un seudónimo, esté al final o en medio del nombre (30/12, 40 firmas
# publicadas): quien adapta («Oscar (adapt. María Forero) Wilde»), el papel, la nacionalidad, el grado, la colección o la
# orden religiosa («Andrés Serrano (S.I.)», «Cornelius À Lapide ((S I ))»). Un seudónimo («Héctor García (Kirai)») se queda.
_PAREN_AJENO = re.compile(
    r"\s*\(\(?\s*(?:adap(?:t|taci[oó]n)?\b[^()]*|compiladora?|red\.|ed\.\s*asoc\.|p?seud[oó]nimo|y\s+otros|and\s+others"
    r"|atribuid[oa]\s+a|argentin[oa]|italian[oa]|espa[nñ]ol[a]?|mexican[oa]|infantil|juvenil|rtl|abad|ph\.?\s?d\.?|m\.\s?d\."
    r"|s\.?\s*[ij]\.?|o\.?\s*s\.?\s*b\.?|o\.?\s*f\.?\s*m\.?|o\.?\s*p\.?|o\.?\s*c\.?\s*d\.?|cc\s+rr\s+mm)\s*\)\)?\s*", re.I)
_Y_OTROS = re.compile(r"\s+(?:&|and|y)\s+(?:others|otros\w?)\s*$", re.I)


def _sin_parentesis_roto(name: str) -> str:
    """El campo de la fuente se corta a media firma: «Juan Donoso Cortés (Marqués de Valdega» → «Juan Donoso Cortés»; el
    trozo que solo cierra («Abbé)») no es nadie."""
    while name.count(")") > name.count("("):
        name = name.split(")", 1)[1].strip()
    if name.count("(") > name.count(")"):
        name = name[:name.rindex("(")].strip()
    return name


def _drop_role(name: str) -> str:
    """Quita el rol y el paréntesis que repite el nombre («Patri Psicóloga (Patri Psicóloga)»). Un seudónimo
    distinto entre paréntesis («Laura Álvarez (La pediatra Laura)») se conserva."""
    name = _Y_OTROS.sub("", _PAREN_AJENO.sub(" ", _ROLE.sub(" ", name))).strip()
    match = _PAREN.match(name)
    if match and _fold(match["name"]) == _fold(match["alias"]):
        return match["name"].strip()
    return name



def _fold(word: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", word.lower()) if ch.isalnum() and not unicodedata.combining(ch))


_COLLECTIVE = {"aavv": "Varios autores", "vvaa": "Varios autores", "varios": "Varios autores",
               "variosautores": "Varios autores", "vautores": "Varios autores", "vvautores": "Varios autores",
               "autoresvarios": "Varios autores", "anonimo": "Anónimo", "anonima": "Anónimo", "anonymous": "Anónimo"}


def _collective(name: str) -> str:
    """«AA. VV.», «V. Autores», «VV.AA.» → «Varios autores»; «ANÓNIMO» → «Anónimo». Una sola ficha por forma."""
    return _COLLECTIVE.get(collective_fold(name), name)


# La misma persona con nombres que ninguna regla de grafía puede unir (transliteración, inicial, idioma, tratamiento).
# Medido el 24/12 sobre el catálogo publicado: Dostoievski tenía tres fichas y Tolstói, Conan Doyle, Homero o Verne,
# dos; quien entraba en una no veía los libros de la otra. Lista cerrada y comprobada libro a libro: quitar iniciales
# por regla juntaría a James Robinson (cómic) con James A. Robinson (economía). Grafía que se muestra: variantes.
AUTORES_UNIFICADOS = {
    # 30/12: mismo identificador de Amazon o de Wikidata, comprobado libro a libro.
    'Sun Tzu': ('Sunzi',),
    'Constantinos Cavafis': ('Konstantínos P. Kaváfis',),
    'Aristóteles': ('Aristotle',),
    'Yevgueni Zamiatin': ('Evgueni Zamiatin',),
    'Disney': ('Disney Disney',),
    'Neal Shusterman': ('Shusterman',),
    'Baltasar Gracián': ('Baltasar Gracian y. Morales',),
    'Javier Bizarro': ('Francisco Javier Bizarro Benítez',),
    'Carlo Collodi': ('Collodi', 'Collodi, Carlo (Seud. de Lorenzini'),
    'Lena Valenti': ('Valenti',),
    'Raquel Rossis Alfonso': ('Rossis Alfo',),
    'Ibn Hazm de Córdoba': ('Abu Muhammad Alí Ibn Hazm',),
    'Antón Gómez-Escolar': ('Gómez Escolar',),
    'Ernesto Ariganello': ('Ariganello',),
    'Mary Shelley': ('Mary Wollstonecraft Shelley', 'Mary W. Shelley'),
    'L. Frank Baum': ('Lyman Frank Baum',),
    'Jiddu Krishnamurti': ('Krishnamurti',),
    'Francisco Delicado': ('F. Delicado',),
    'Diego de Landa': ('Diego Landa',),
    'Pedro Calderón de la Barca': ('Calderón de la Barca', 'Pedro CalderÛn de la Barca'),
    'Juan E. Piccoli': ('Juan E: Piccoli',),
    'Bonalletra Alcompàs': ('Bonalletra',),
    # 30/12: firmas rotas que ninguna regla puede recomponer, comprobadas con el libro.
    'Ixusko Ordeñana Gezuraga': ('Ixusko Ordeñana Gez', 'Ixusco Ordeñana Gezuraga'),
    'Alexandre Dumas': ('Alexander Dumas',),
    'Alexandre Dumas (hijo)': ('Alexandre (figlio) Dumas',),
    'Leopoldo Alas «Clarín»': ('Leopoldo (Clarin) Alas',),
    'Eric Cuaresma (Kalathras)': ('Eric (Kalathras) Cuaresma',),
    'José Milla': ('Salomé (José Milla) Jil',),
    'Fray Luis de Granada': ('Luis (De Granada)',),
    'San Juan de Ávila': ('Saint John (of Avila)',),
    'Sor María de Jesús de Ágreda': ('Sor) María de Jesús (de Agreda', 'Maria de Jesús Agreda'),
    'Madame de Staël': ('Madame De) Staël (Anne-Louise-Germaine',),
    'Guillaume-Thomas Raynal': ('Raynal (guillaume-Thomas-François, Abbé)', 'Raynal (Guillaume-Thomas-Franço Abbé)',
                                'Raynal (guillaume-Thomas-François'),
    'Louis-Antoine de Caraccioli': ('Louis Antoine De Caraccioli 1719',),
    'Antoine-Henri Jomini': ('Antoine Henri Jomini (Barón de)',),
    'Manuel A. Alonso': ('Manuel a (Manuel Antonio) 1 Alonso',),
    'Alonso Vázquez': ('Alonso Vazquez (Capitan)',),
    'Andrés Serrano': ('Andres Serrano (S.I.)',),
    'José Blanch': ('Jose&#769. Blanch',),
    'David Miguel Herrera': ('1 David Miguel Herrera',),
    'Iryna Zubkova': ('Iryna Zubkova. ir_zu',),
    'Michael T. Flynn': ('LTG. (Ret) Michael T. Flynn',),
    'George Pérez': ('George Perez',),
    'Boone Cutler': ('SGT (Ret) Boone Cutler',),
    'Papa León XIV': ('Robert F. Prevost (Papa León XIV)',),
    'Papa Francisco': ('Santo Padre Francisco',),
    'Papa Clemente XIV': ('Clemente XIV (Papa)',),
    'Bernardo de Claraval': ('Bernardo (Santo)',),
    'San Buenaventura': ('Buenaventura (Santo)',),
    'San Francisco Javier': ('Francisco Javier (Santo)',),
    'San Ignacio de Loyola': ('Santo Ignacio de Loyola', 'Ignacio de Loyola'),
    'Santo Tomás de Aquino': ('Tomás de Aquino (Santo)', 'Tomás de Aquino'),
    'Erasmo de Róterdam': ('Desiderius Erasmus (Erasmo de Róterdam)', 'Erasmo de Rotterdam', 'Desiderius Erasmus'),
    'Reina-Valera 1960': ('RVR 1960- Reina Valera 1960', 'Reina Valera Revisada 1960'),
    'Santillana': ('Santillana 2023',),
    'Don Juan Manuel': ('Don Juan Manuel Edebé (obra colectiva)',),
    'Varios autores': ('Autores 15 miradas a la migración',),
    'Instituto Nacional de Bellas Artes y Literatura (INBAL)': ('(INBAL), Instituto Nacional de Bellas Artes y Literatura',),
    # 30/12: nombre y apellido cambiados de sitio, sin tilde o con tratamiento en la fuente.
    'William James': ('James William',),
    'Kintto Lucas': ('Lucas Kintto',),
    'Mónica Ojeda': ('Mónica Ojeda Franco',),
    'Álvar Núñez Cabeza de Vaca': ('A. Núñez Cabeza de Vaca',),
    'George S. Clason': ('George Clason',),
    'Manel Esteller': ('Dr. Manel Esteller Badosa', 'Manel Esteller Badosa'),
    # 27/12: dos fichas con el mismo identificador de Amazon, o la firma partida por la fuente.
    'Cyndarion': ('. Cyndarion',),
    'ThreeFeelings': ('Threefeelings Threefeelings',),
    'Ramón Somoza': ('Mr. Ramon Somoza', 'Ramón Somoza García'),
    'Itarte': ('Las Itarte',),
    # «Hoy no juegas» es de Pilar Serrano con dibujos de Canizales: la fuente juntó las dos firmas.
    'Pilar Serrano': ('Pilar Serrano Canizales',),
    'Dante Alighieri': ('Dante',),
    'Diego de Hojeda': ('Hojeda',),
    'Elena Crespi i Asensio': ('Elena Crespi',),
    'Charlotte Brontë': ('Charlotte Brontó',),
    'Anne Brontë': ('Anne Brontó',),
    'Emily Brontë': ('Emily Bront',),
    'Iñigo Saldise Alda': ('I-igo Saldise Alda',),
    'Liudmyla Pytel': ('Pytel',),
    'Marco Aurelio': ('Marcus Aurelius',),
    'Marc S. Sabatine': ('Marc S. Sabatine MD MPH',),
    'Alana S. Portero': ('Alana Portero',),
    'Alba Quintas Garciandia': ('Alba Quintas',),
    'Alejandro Páez Varela': ('Alejandro Pez Varela',),
    'Alexandre Dumas': ('Alejandro Dumas',),
    'Allan R Brewer-Carías': ('Allan Brewer-Carías',),
    'Ana Oncina': ('Ana Oncina Tortosa',),
    'Angel O. Navarro Zayas': ('Angel Navarro Zayas',),
    'Anne Aband': ('Anne R. Aband',),
    'Arsenio Dacosta Martínez': ('Arsenio Dacosta',),
    'Arthur Conan Doyle': ('Sir Arthur Conan Doyle', 'Arthur Conan Sir Doyle'),
    'Baltasar de Vitoria': ('Baltasar de Vitoria ((O F M ))', 'Baltasar de (O F M ) Vitoria'),
    'Bàbá Osvaldo Omotobàtálá': ('Bàbá Osvaldo Osvaldo Omotobàtálá', 'Bàbá Osvaldo Osvaldo Omobàtálá'),
    'Bibiana Collado Cabrera': ('Bibana Collado Cabrera',),
    'Bill Gates': ('Bil Gates',),
    'Bram Stoker': ('Bram Stocker',),
    'Brian McClellan': ('Brain McClellan',),
    'Departamento de Documentación Iberley': ('Departamento de Documentación de Iberley', 'Iberley Departamento de documentación'),
    'E. T. A. Hoffmann': ('E.t.a. Hoffmann', 'E.T.A. Hoffman'),
    'Eduardo Vaquerizo Rodríguez': ('Eduardo Vaquerizo',),
    'Enrique V. Vegas': ('Enrique Vegas',),
    'Ernesto Valdés Jane': ('Ernesto Vald»S Jane',),
    'F. Scott Fitzgerald': ('Francis Scott Fitzgerald',),
    'Federico García Lorca': ('Federico Garca Lorca',),
    'Felipe Scio de San Miguel': ('Phelipe Scio De San Miguel', 'Felipe Scio de San Miguel (Bishop)'),
    'Fernando Castro Flórez': ('Fernanco Castro Flórez',),
    'Fernando de Alva Ixtlilxóchitl': ('Fernando Alva de Ixtlilxóchitl',),
    'Fiódor Dostoievski': ('Fiódor M. Dostoievski', 'Fiódor Dostoyevski', 'Fiódor M. Dostoyevski', 'Fiodor Dostoyevsky', 'Fiodor Mijaïlovich Dostoevskiï', 'Dostoyevski F. M.'),
    'Stanisław Lem': ('Stanislaw Lem',),
    'Flavia Company': ('Flavia Company i Navau',),
    'Francisco de Quevedo': ('Francisco Quevedo Villegas',),
    'Francisco Mellado Benavente': ('Francisco M. Mellado Benavente',),
    'Friedrich Nietzsche': ('Friederich Nietzche',),
    'Georgina Lázaro': ('Georgina Lázaro León',),
    'Gustavo Geirola': ('Gustavo O Geirola',),
    'H. G. Wells': ('H.G. Wells', 'Herbert George Wells', 'Herbert G. Wells'),
    'H. P. Lovecraft': ('Howard Phillips Lovecraft', 'Howard Philips Lovecraft'),
    'Harold Foster': ('Harold R. Foster',),
    'Héctor García (Kirai)': ('Héctor García',),
    'Helena Petrovna Blavatsky': ('Helena Petovna Blavatsky',),
    'Henry David Thoreau': ('Henry D. Thoreau',),
    'Homero': ('Homer',),
    'Humberto Sprovieri Humby': ('Humberto i Sprovieri Humby',),
    'Humberto Villafuerte': ('Humberto Vilafuerte',),
    'Izaskun Sagastume': ('Izaskum Sagastume',),
    'J. M. Barrie': ('James Matthew Barrie', 'James Matthew Barry', 'J.M. Barrie Barrie'),
    'J. Nicolás Ferrando': ('Nicolás Ferrando',),
    'James Tynion IV': ('James Tynion',),
    'JC Deveney': ('Jc Deveney 84372',),
    'Jessica Felleman': ('Jessica M Felleman',),
    'Jody Revenson': ('Jody Ravenson',),
    'Johann Wolfgang von Goethe': ('Johann Wolfgang Goethe',),
    'John H. Elliott': ('John H. Elliot',),
    'John M. Cobin': ('John Cobin',),
    'Jorge Luis Borges': ('J.L. Borges',),
    'José Ramón Díaz de Durana': ('José Ramón Díaz de Durana Ortiz de Urbina',),
    'Juan Miguel Hernández León': ('Juna Miguel Hernández León',),
    'Juan Miguel Zunzunegui': ('Juan Miguell Zunzunegui',),
    'Juan Ruiz de Alarcón': ('Juan Ruiz de Alarcón y Mendoza',),
    'Julio Verne': ('Jules Verne',),
    'Karl Marx': ('Carlos Marx',),
    'Khalil Gibran': ('Kahlil Gibran', 'Gibran Kahlil Gibran'),
    'Lao-Tse': ('Laozi', 'Lao Tzu'),
    'Ledicia Costas': ('Ledidia Costas',),
    'León Tolstói': ('Lev Tolstói', 'Lev N. Tolstói', 'Liev N Tolstoi'),
    'Liudmila Ulítskaya': ('Ludmila Ulitskaya',),
    'Lope de Vega': ('Félix Lope de Vega y Carpio', 'Lope de Vega y Carpio', 'Félix Lope de Vega'),
    'Lucy Maud Montgomery': ('Lucy M Montgomery', 'L.M Montgomery'),
    'Luis de la Puente': ('Luis de la Puente ((S I ))',),
    'Mamen Bustamante': ('Mamen Bustamente',),
    'Manu Larcenet': ('Larcenet',),
    'Maria Grau i Saló': ('Maria Grau Saló',),
    'Marian Plata': ('Mari Plata', 'Plata'),
    'Mark Twain': ('Marc Twain',),
    'Masami Yuuki': ('Masami Yuki',),
    # Sin tilde la firma rompía «Check content indexes» (check-copy-tildes en editorial-iberia, 25/12, run 51857707086).
    'Mateo Alemán': ('Mateo Aleman',),
    'Matt Kindt': ('Matt Kind',),
    'Michel Fiffe': ('Michael Fiffe',),
    'Miguel de Cervantes': ('Miguel de Cervantes Saavedra', 'Cervantes Saavedra Miguel de'),
    'Myriam M. Lejardi': ('Myriam L. Lejardi',),
    'Nicolás Maquiavelo': ('Nicolau Maquiavel', 'Niccolò Machiavelli'),
    # 28/12: el mismo Wikidata y el nombre en otra lengua; ninguna regla de grafía los casa.
    'Plutarco': ('Plutarch',),
    'Marco Tulio Cicerón': ('Cicerón', 'Marcus Tullius Cicero'),
    'Ana Catalina Emmerick': ('Anna Katharina Emmerich',),
    'Vasili Kandinsky': ('Wassily Kandinsky',),
    'Sófocles': ('Sophocles',),
    'San Agustín': ('San Agustin', 'Agustín de Hipona'),
    'John Grisham': ('Grisham',),
    'Nikolái Gógol': ('Nicolái Gógol', 'Nikolái V. Gógol', 'Nikolaj Vasilevic Gogol'),
    'Osvaldo Torres Santiago': ('Osvalldo Torres Santiago',),
    'Pablo Nassarre': ('Pablo Nasarre',),
    'Paramahansa Yogananda': ('Paramhansa Yogananda',),
    'Rafael Salin-Pascual': ('Dr. Rafael Salin-Pascual',),
    'Rainer Maria Rilke': ('R.M. Rilke', 'Rainer Mª Rilke'),
    'Ramiro Calle': ('Ramiro Calle Capilla',),
    'Ramón María del Valle-Inclán': ('Ramón del Valle-Inclán', 'Ramón M.ª del Valle-Inclán', 'Ramón María del Valle-Inclán Peña'),
    'Raquel Touriñán Lemus': ('Raquel Touri??n Lemus',),
    'Real Academia Española': ('Real Academia Española (Madrid)',),
    'Robert E. Howard': ('Robert Ervin Howard',),
    'Robert Louis Stevenson': ('RI Stevenson', 'Robert L. Stevenson', 'Robert Stevenson'),
    'Ryan Parrott': ('Ryan Parrot',),
    'Scott Snyder': ('Scott Snyde',),
    'Séneca': ('Lucio Anneo Séneca', 'Lúcio Aneu Séneca'),
    'Stephen Hawking': ('Stephen W. Hawking',),
    'Taiyo Matsumoto': ('Taiyou Matsumoto',),
    'Tatiana Țîbuleac': ('Tatiana Ibuleac', 'Tatiana Ţîbuleac'),
    'Tirso de Molina': ('Gabriel Téllez', 'Fray Gabriel Téllez'),
    'Tomás de Kempis': ('Thomas (a Kempis)', 'Thomas a Kempis'),
    'Vicenç Fisas Armengol': ('Vicenç Fisas i Armengol',),
    'Vicente J. Valera Gómez de la Peña': ('Vicente Valera',),
    'Viktor Frankl': ('Viktor E. Frankl',),
    'Virgilio': ('Publio Virgilio Marón',),
    'Wilkie Collins': ('W. Wilkie Collins',),
    # 26/12: misma obra firmada de las dos formas o el mismo autor de Amazon.
    'Carlos Romá Mateo': ('Carlos Romá',),
    'Darío Vilas': ('Darío Vilas Couselo',),
    'Deepak Chopra': ('Deepak Chopra MD M.D.',),
    'Diana Carolina Quintero Gil': ('Diana Quintero',),
    'Gareth Moore': ('Dr. Gareth Moore',),
    'Dra. Nora Hilda González Durán': ('Dr. Nora Hilda González Durán',),
    'Emiliana Ramos Remedios': ('Emiliana Ramos',),
    'Gertrudis Gómez de Avellaneda': ('Gertrudis Gómez Avellaneda de Arteaga', 'Gertrudis Gómez de Avellaneda y Arteaga'),
    'Jean Dufaux': ('Dufaux',),
    'Joe Dispenza': ('Dispenza',),
    'Josep Lluís Berdonces': ('Dr Josep Lluis Berdonces',),
    'José Zorrilla': ('José - Adaptación de Olga M. Yuste Zorrilla',),
    'Juana Salabert': ('Juana Salabert Gonzalez',),
    'Laura Gallego': ('Laura Laura Gallego',),
    'Liudmyla Pytel': ('Pytel',),
    'Lluís Montoliu': ('Lluís Montoliu José',),
    'Lucía Galán Bertrand': ('Dra Lucía Galán',),
    'Luciano Méndez': ('Luciano Méndez Sánchez',),
    'Marta del Riego Anta': ('Marta del Riego',),
    'René Goscinny': ('GOSCINNY',),
    'Sebastián Celestino': ('Sebastián Celestino Pérez',),
    'Susaeta Ediciones': ('Ediciones Susaeta',),
    'Susana Ubierna': ('Dra. Susana Ubierna',),
    'Tania Safura Adam': ('Tania Safura Adam Mogne',),
    'Vicente Medina': ('Vicente Medina y Tómas',),
    'Vonda Wright': ('Dr. Vonda Wright', 'Dra. Vonda Wright'),
    'Ángel del Riego Anta': ('Ángel del Riego',),
    'Santa Teresa de Lisieux': ('Santa Teresa De Lisieux',),
    'Soledad Acosta de Samper': ('Soledad Acosta De Samper',),
    'Clorinda Matto de Turner': ('Clorinda Matto De Turner',),
    'Joan Ramis i Ramis': ('Joan Ramis I Ramis',),
    # 01/01/2027: misma obra, saga o editorial firmada con y sin inicial, o nombre mal escrito por la fuente. No se unen
    # los que solo se parecen: Raúl Allén (Ninjak) y Raúl R. Allen, Amador y Ángel de los Ríos.
    'Patricia Cornwell': ('Patricia D. Cornwell',),
    'Jennifer L. Armentrout': ('Jennifer Armentrout',),
    'Philip Kerr': ('Philip B. Kerr', 'Phillip Kerr'),
    'Flor M. Salvador': ('Flor Salvador',),
    'Inocencio F. Arias': ('Inocencio Arias',),
    'Gary L. Friedman': ('Gary Friedman',),
    'Donald J. Robertson': ('Donald Robertson',),
    'David Bueno Torrens': ('David Bueno i Torrens',),
    "Michael D. O'Brien": ("Michael O'brien",),
    'Carmen V. Valiña': ('Carmen Valiña',),
    'Alejandro J. Rodríguez Carrión': ('Alejandro Rodriguez Carrión',),
    'David A. Carter': ('David Carter',),
    'Giovanna G. Castrillo': ('Giovanna G. G. Castrillo',),
    'Francisca Ferrando García': ('Francisca M.ª Ferrando García',),
    'Emilia Pardo Bazán': ('Emilia Pardon Bazan', 'Condesa de Pardo Bazán Emilia'),
    'Albert Uderzo': ('A. Uderzo',),
    'Florence Nightingale': ('F. Nightingale',),
    'Friedrich Wilhelm Joseph Schelling': ('F.W.J. Schelling',),
    'Georg Wilhelm Friedrich Hegel': ('G.w.f. Hegel',),
    'Héctor Germán Oesterheld': ('H.G. Oesterheld',),
    'Jean-David Morvan': ('J.D. Morvan',),
    'Luis E. Íñigo Fernández': ('Luis Enrique Íñigo Fernández',),
    'Juan José Gómez Cadenas': ('J. J. Gómez Cadenas',),
    'Silvia Adela Kohan': ('Silvia A. Kohan',),
    'Alejandro Guillermo Roemmers': ('Alejandro G. Roemmers',),
    'Natalia Hatt': ('Natalia Hatt Hatt',),
    'Susana Martín Gijón': ('Susana Gijón',),
    'Jorge Manrique': ('J. Manrique',),
    'Liset Menéndez de la Prida': ('Liset Ménendez de la Prida', 'Liset Menédez de la Prida'),
    'Maria de los Angeles De Leon Mesa': ('Maria de los Angelres De Leon Mesa',),
    'Miguel Ángel Mirás Calvo': ('Miguel A. Mirás Calvo',),
    'José Nicanor Alonso Álvarez': ('José N. Alonso Álvarez',),
    'Ignacio Nicolás Ayago Trigo': ('Ignacio N. Ayago Trigo',),
    'Ángel Ramón Maldonado Núñez': ('Ángel R. Maldonado Núñez',),
    'William A. Douglass': ('William Anthony Douglass',),
    'Agustín-Jesús Pérez-Cruz Martín': ('Agustín J. Pérez-Cruz Martín',),
    'Jules Augustin Fleury': ('J.a. Fleury',),
    'José Benito Fernández': ('J. Benito Fernández',),
    'Laura S. Maquilón': ('Laura Soriano Maquilón',),
    'Isabel María Sánchez Ramos': ('Isabel M. Sánchez Ramos',),
    'Concepción Arenal': ('Concepción Arenal Arenal ponte',),
}
_AUTOR_UNIFICADO = {_fold(v): nombre for nombre, variantes in AUTORES_UNIFICADOS.items() for v in variantes}


def persona_unica(name: str) -> str:
    """La grafía de `AUTORES_UNIFICADOS` si la firma es una de sus variantes; si no, la firma tal cual."""
    return _AUTOR_UNIFICADO.get(_fold(name), name)


# Varias personas que la fuente vuelca en una sola firma sin nada que las separe. Los créditos son los de cada cómic.
FIRMAS_PEGADAS = {_fold(firma): personas for firma, personas in {
    'Al Feldstein Johnny Craig Jack Kamen Jack Davis Graham Ingels':
        ('Al Feldstein', 'Johnny Craig', 'Jack Kamen', 'Jack Davis', 'Graham Ingels'),
    'Chris Claremont Chaykin Bill Kunkel Dave Wenzel Jeff Aclin Ally Ralph Macchio':
        ('Chris Claremont', 'Howard Chaykin', 'Bill Kunkel', 'Dave Wenzel', 'Jeff Aclin', 'Ralph Macchio'),
    'Rod Reis Vita Ayala Tini Howard Jan Duursema Francesco Mobili':
        ('Rod Reis', 'Vita Ayala', 'Tini Howard', 'Jan Duursema', 'Francesco Mobili'),
    'Roger Stern Keith Giffen George Perez Kerry Gammill Jerry Ordway Curt Swan Dan Jurgens':
        ('Roger Stern', 'Keith Giffen', 'George Pérez', 'Kerry Gammill', 'Jerry Ordway', 'Curt Swan', 'Dan Jurgens'),
    'Cedenilla Carrasco, Miguel ÁngelYCedenilla Carrasco, Fernando':
        ('Miguel Ángel Cedenilla Carrasco', 'Fernando Cedenilla Carrasco'),
    'N.J. Cullbard H.P. Lovecraft': ('I. N. J. Culbard', 'H. P. Lovecraft'),
    'The witcher 2: Hijas del zorro': ('Paul Tobin', 'Joe Querio'),
}.items()}


def _drop_concatenated(name: str) -> str:
    """«Hyūga Natsu Hyuganatsu» → «Hyūga Natsu»: la fuente repite el nombre pegado al final."""
    words = name.split(" ")
    if len(words) >= 3:
        last, a, b = _fold(words[-1]), _fold(words[-3]), _fold(words[-2])
        if last and last in (a + b, b + a):
            return " ".join(words[:-1])
    return name


_SURNAME_FIRST = re.compile(r"^(?P<last>[^\W\d_][^,()\d]*?)\s*,\s+(?P<first>[^\W\d_][^,()\d]*)$")
_NOT_A_GIVEN_NAME = {"jr", "sr", "ii", "iii", "sl", "sa", "slu", "inc", "ltd", "dr", "dra", "y", "e", "varios", "autores", "antiguos"}


def _surname_first(name: str) -> str:
    """«Adlard, Charlie» → «Charlie Adlard»: la fuente escribe «Apellido, Nombre» y la persona acaba con dos
    firmas (y dos fichas o ninguna). Solo con una coma, apellido de 1-3 palabras y nombre de 1-3; los sufijos
    («Jacob, Jr»), las razones sociales («Diseño, S.L.») y las firmas colectivas se quedan como vienen."""
    match = _SURNAME_FIRST.match(name)
    if not match:
        return name
    last, first = match["last"].split(), match["first"].split()
    if not (1 <= len(last) <= 3 and 1 <= len(first) <= 3):
        return name
    if any(_fold(w) in _NOT_A_GIVEN_NAME for w in last + first) or _collective(" ".join(last)) != " ".join(last):
        return name
    if not all(w[0].isupper() for w in last + first if w.lower() not in _NAME_PARTICLES):
        return name
    return " ".join(first + last)


# Firmas de una sola palabra que Amazon escribe como nombre y apellido a la vez («Stendhal Stendhal»). Van en lista porque
# «Asato Asato» o «Yi Yi» son seudónimos reales que se escriben así.
_UNA_PALABRA = frozenset((
    "atolonia", "babycatface", "buho", "charlyokei", "clodett", "collins", "cristinini", "daruma", "edumaterial", "flavio",
    "hubert", "jota", "manucraft", "raf", "rulo", "samantha", "stendhal", "troll", "zarola"))
# Nombre de pila y primer apellido iguales de verdad: Hossein Hossein-Mohand firma así.
_PILA_COMO_APELLIDO = frozenset(("hossein",))


def _drop_repeated(name: str) -> str:
    """La fuente escribe dos veces seguidas la firma («Vvaa Vvaa», «Lady Pecas Lady Pecas») o el nombre de pila («Gemma
    Gemma Lienas»). Se queda una. No se tocan los apellidos iguales («Luis Pérez Pérez», «Pérez Pérez Luis»), las
    iniciales («J. J. Benítez») ni los seudónimos reales («Asato Asato»). 01/01/2027: 50 firmas del catálogo."""
    words = name.split(" ")
    half = len(words) // 2
    if len(words) % 2 == 0 and half and _fold(" ".join(words[:half])) == _fold(" ".join(words[half:])):
        once = " ".join(words[:half])
        if _collective(once) != once or _fold(once) in _UNA_PALABRA or (half >= 2 and len(_fold(once)) > 3):
            return once
        return name
    # Un tramo de dos o más palabras repetido dentro de la firma: «Miguel de Miguel de Cervantes», «Ananda K. Coomaraswamy
    # K. Coomaraswamy». Una sola palabra repetida sí puede ser un apellido («Marta García García»).
    for size in range((len(words) - 1) // 2, 1, -1):
        for i in range(len(words) - 2 * size + 1):
            if _fold(" ".join(words[i:i + size])) == _fold(" ".join(words[i + size:i + 2 * size])) != "":
                return " ".join(words[:i + size] + words[i + 2 * size:])
    first = _fold(words[0])
    if (len(words) >= 3 and words[1][0].isalpha() and first == _fold(words[1]) and len(first) >= 4
            and not first.endswith("ez") and first not in _PILA_COMO_APELLIDO | {"garcia"}):
        return " ".join(words[1:])
    return name


# Autor corporativo con enumeración propia: «Área de Gobierno de Urbanismo, Medio Ambiente y Movilidad» es una
# entidad, no «Área de Gobierno de Urbanismo» + «Medio Ambiente y Movilidad». Entidad + «de» + lista que acaba en «y X».
_ENTITY_HEAD = (r"(?:área|area|ministerio|consejería|consejeria|departamento|secretaría|secretaria|dirección general|"
                r"concejalía|concejalia|delegación|delegacion|vicerrectorado|facultad)")
_ENTITY_ENUMERATION = re.compile(
    rf"^{_ENTITY_HEAD}\s+de\s+[^,]+(?:,\s+[^,]+)*\s+y\s+[^,]+$", re.IGNORECASE)
# Enumeración cerrada por la institución matriz: sus comas son internas; las personas que siguen no.
_ENTITY_WITH_PEOPLE = re.compile(
    rf"^(?P<entity>{_ENTITY_HEAD}\s+de\s+[^,]+(?:,\s+[^,]+)*?\.\s+"
    r"(?:ayuntamiento|gobierno|diputación|diputacion|universidad|cabildo|consejo|consell)\s+(?:de|del)\s+[^,]+)"
    r"(?:,\s+(?P<people>.+))?$", re.IGNORECASE)


def _split_pair(name: str, pattern: str) -> list[str]:
    institution = _ENTITY_WITH_PEOPLE.fullmatch(name)
    if institution:
        # La conjunción se procesa antes que las comas: proteger aquí la entidad y dejar la cola para después.
        if not pattern.startswith(r"\s*,"):
            return [name]
        people = institution['people']
        return [institution['entity']] + (split_authors([people]) if people else [])
    # «Itziar Miranda y Jorge Miranda» son dos personas; «Santiago Ramón y Cajal» u
    # «Ortega y Gasset» (un apellido tras la conjunción) son un solo nombre.
    parts = re.split(pattern, name)
    if pattern.startswith(r"\s*,") and _ENTITY_ENUMERATION.match(name):
        return [name]
    # Lo que empieza en minúscula tras la «y» es el segundo apellido, no otra persona: «Antonio León y de Gama», «Rafael
    # Tovar y de Teresa» (26/12: al escribir bien la partícula salían los autores «de Gama» y «de Teresa»).
    if len(parts) > 1 and not pattern.startswith(r"\s*,") and any(part[:1].islower() for part in parts[1:]):
        return [name]
    if len(parts) > 1 and all(len(part.split()) >= 2 for part in parts):
        return parts
    # «Lucía Ruiz Lafita, Delirium»: nombre completo y seudónimo de coautor. «García Márquez,
    # Gabriel» (apellidos, nombre) tiene menos de tres palabras antes de la coma y no se parte.
    if pattern.startswith(r"\s*,") and len(parts) == 2 and len(parts[0].split()) >= 3 and len(parts[1].split()) == 1:
        return parts
    return [name]


# Dos personas con la misma firma: su ficha juntaba los libros de las dos. Aquí se dice, libro a libro, de quién es cada
# uno: el nombre completo de la persona, o None si la firma sobra. Se comprueba en la editorial antes de añadirlo.
HOMONIMOS = {
    # 30/12: el de los Inklings; «Calma total» es del novelista estadounidense.
    'isbn-9791387521486': {'Charles Williams': 'Charles Walter Stansby Williams'},
    # 30/12: el físico de la Complutense; «Ruta del alba» y «Pais del noroeste» son del poeta.
    'isbn-9791387941017': {'Antonio Moreno': 'Antonio Moreno González'},
    # 30/12: el jurista de Almodóvar del Río. En el de la toxina la firma sobra: es solo de Manuel Antonio Rubio Sánchez.
    'isbn-9788411315661': {'Antonio Manuel': 'Antonio Manuel Rodríguez Ramos'},
    'isbn-9788491494171': {'Antonio Manuel': None},
    # 30/12: la fuente partió a una persona por la «y» de su apellido, Plácido Jove y Hevia, vizconde de Campo Grande.
    'isbn-9781021274403': {'Plácido de Jove': 'Plácido Jove y Hevia', 'Hevia': None},
    'isbn-9789464992793': {'VA': 'Varios autores'},
    # 01/01/2027: el historiador de la Antigüedad tardía; «Robot salvaje» y «¡El hilo lo es todo!» son del ilustrador.
    'isbn-9788430623402': {'Peter Brown': 'Peter Robert Lamont Brown'},
    # 02/01/2027: la tienda firma un tomo con el autor de otra serie; la portada impresa dice el bueno. No se deduce solo
    # de los demás tomos: una serie puede cambiar de autor de verdad (Astérix, Millennium).
    'isbn-9791388103711': {'Rumiko Takahashi': 'Naoki Urasawa'},
    'isbn-9788426445032': {'Davis': 'Quino'},
    # Txano y Óscar 7, 8 y 9: la ilustradora no es la presentadora de «Yo sí que como», y el escritor es el de los demás tomos.
    'isbn-9788412109382': {'Xarpa Books': 'Julio Santos', 'Patricia Pérez': 'Patricia Pérez Redondo'},
    'isbn-9788412382907': {'Xarpa Books': 'Julio Santos', 'Patricia Pérez': 'Patricia Pérez Redondo'},
    'isbn-9788412382921': {'Xarpa Books': 'Julio Santos', 'Patricia Pérez': 'Patricia Pérez Redondo'},
}


def separar_homonimos(ident, names) -> list[str]:
    """Las firmas de un libro con cada homónimo por su nombre completo (`HOMONIMOS`). Idempotente."""
    tabla = HOMONIMOS.get(ident, {})
    return list(dict.fromkeys(n for n in (tabla.get(name, name) for name in names or []) if n))


NOMBRE_DE_SELLO = re.compile(r'\b(?:editorial|ediciones|edicions|editores|publishing|books|press)\b', re.I)


def sin_editorial_firmante(names, editorial) -> list[str]:
    """Las firmas sin la propia editorial del libro cuando firma junto a una persona («Mark Twain» y «Susaeta Ediciones»).

    Solo si el nombre es a la vez el de la editorial del libro y el de un sello: «Canal de Isabel II» o «DK» pueden ser
    autores de lo que editan. Si no queda nadie con nombre propio, se deja. Idempotente."""
    names = list(names or [])
    sello = _fold(str(editorial or ''))
    if not sello or not NOMBRE_DE_SELLO.search(str(editorial)):
        return names
    quedan = [n for n in names if _fold(str(n)) != sello]
    return quedan if any(_fold(str(n)) not in _COLLECTIVE for n in quedan) else names


def split_authors(names) -> list[str]:
    """Lista pública de autores: una persona por elemento. Las fuentes editoriales mezclan
    varios autores en una cadena («A / B», «A y B», «A, B»), añaden usuarios de redes
    («Úrsula Perona @ursulaperonapsicologa») o repiten el nombre pegado. Idempotente."""
    out: list[str] = []
    enteras = []
    for raw in names or []:
        enteras += FIRMAS_PEGADAS.get(_fold(str(raw)), (persona_unica(str(raw)),))
    for raw in enteras:
        if raw in AUTORES_UNIFICADOS:  # Ya es el nombre definitivo: «Bellas Artes y Literatura» no son dos autores.
            if _fold(raw) not in {_fold(n) for n in out}:
                out.append(raw)
            continue
        for piece in _AUTHOR_SEPARATOR.split(_drop_role(_LIFE_YEARS.sub(" ", _HANDLE.sub("", raw)))):
            for pair in _split_pair(clean_title(_sin_parentesis_roto(_drop_role(piece))), r"\s+(?:y|&|and|[eE](?=\s+[HhIiÍí]))\s+"):
                for part in _split_pair(pair, r"\s*,\s+"):
                    name = persona_unica(_collective(
                        _drop_repeated(_surname_first(_drop_concatenated(clean_author(part.strip(" ,;/")))))))
                    # Una firma de solo cifras («68») es un resto del número de páginas o de tomo, no una persona.
                    if name and not name.isdecimal() and _fold(name) not in {_fold(n) for n in out}:
                        out.append(name)
    return out


def _spelling_rank(name: str, books: int, has_record: bool, pinned: bool = False) -> tuple:
    """Orden de preferencia entre grafías de una misma persona (menor es mejor): la de más libros, la que ya tiene
    ficha, la más acentuada, sin partículas con mayúscula («De» tras el primer nombre) ni palabras GRITADAS o con mayúsculas dentro («AtOLOnia»), con más signos («E. Frankl»), y por
    último el orden alfabético para que el resultado no dependa del orden de lectura."""
    words = name.split(" ")
    accents = sum(1 for ch in unicodedata.normalize("NFD", name) if unicodedata.combining(ch))
    capital_particles = sum(1 for w in words[1:] if w.lower() in _NAME_PARTICLES and w != w.lower())
    shouted = sum(1 for w in words if len(w) >= 4 and w.isupper())
    camel = sum(1 for w in words if re.search(r"[a-zà-ÿ][A-ZÀ-Þ]", w))
    marks = sum(1 for ch in name if not ch.isalnum() and ch != " ")  # «E. Frankl» antes que «E Frankl»
    initials = len(re.findall(r"\.[a-zà-ÿ]", name))  # «E.t.a.» antes que «E.T.A.» no
    return (not pinned, -books, not has_record, shouted, -accents, capital_particles, camel, initials, -marks, name)


def unify_spellings(signatures, records=(), pinned=(), known=()) -> dict:
    """Firma → grafía única para las firmas que solo difieren en tildes, mayúsculas, guiones, puntos o espacios
    («Andres Guinaldo»/«Andrés Guinaldo», «Santa Teresa De Jesus»/«Santa Teresa de Jesús»). La clave es la de
    `split_authors` (`_fold`). `signatures` es una lista de listas de autores (una por libro) y `records` los nombres
    de ficha (`pinned`: las de fichas escritas a mano, que mandan; `known`: las identificadas en Wikidata, que deciden
    qué va delante, nombre o apellido). Gana la grafía con más libros, luego la que ya tiene ficha, la más acentuada y la mejor escrita; así
    las variantes de 1 libro dejan de quedar sin ficha (la ficha pide 2) y no hay dos fichas de la misma persona.
    Devuelve solo las firmas que cambian. Idempotente."""
    counts: dict[str, int] = {}
    for names in signatures:
        for name in dict.fromkeys(names):
            counts[name] = counts.get(name, 0) + 1
    recorded = set(records)
    groups: dict[str, set] = {}
    for name in counts.keys() | recorded:
        if _fold(name):
            groups.setdefault(_fold(name), set()).add(name)
    mapping = {}
    for names in groups.values():
        if len(names) > 1:
            best = min(names, key=lambda n: _spelling_rank(n, counts.get(n, 0), n in recorded, n in pinned))
            mapping.update({n: best for n in names if n != best and n in counts})
    _unify_rotations(mapping, counts, recorded, set(pinned), set(known))
    _unify_entities(mapping, counts, recorded, set(pinned))
    return mapping


# Palabras de razón social que rodean el nombre de un sello firmado como autor: «Susaeta Ediciones», «Ediciones
# Susaeta», «Equipo Susaeta», «Susaeta Editorial» son la misma entidad (22/12: tres fichas de autor de Susaeta).
_ENTITY_WORDS = {"ediciones", "edicions", "edicion", "edizioni", "editions", "edition", "editorial", "editora",
                 "editores", "ed", "equipo", "equip", "grupo", "sl", "sa", "slu", "de", "del"}


def entity_key(name) -> str:
    """Clave del sello sin su razón social, si la firma lleva alguna en un extremo («Equipo Susaeta» → «susaeta»).
    Vacía si no lleva ninguna o lo que queda es demasiado corto para identificar («Ediciones B»)."""
    words = _name_words(name)
    marked = False
    while words and words[0] in _ENTITY_WORDS:
        words, marked = words[1:], True
    while words and words[-1] in _ENTITY_WORDS:
        words, marked = words[:-1], True
    core = " ".join(words)
    return core if marked and len(core.replace(" ", "")) >= 4 else ""


def _unify_entities(mapping: dict, counts: dict, recorded: set, pinned: set) -> None:
    """Completa `mapping` con las firmas de un mismo sello escrito con distinta razón social (`entity_key`). Se unen
    las marcadas entre sí y con el nombre pelado del sello («Todolibro» con «Equipo Todolibro»); gana `_spelling_rank`
    (la de más libros). Un autor autoeditado («Ana Pérez», sello «Ediciones Ana Pérez») queda con su nombre."""
    books: dict[str, int] = {}
    for name, count in counts.items():
        target = mapping.get(name, name)
        books[target] = books.get(target, 0) + count
    chosen = {mapping.get(n, n) for n in counts}
    folds = {_fold(n) for n in chosen}
    chosen |= {n for n in recorded if _fold(n) not in folds}
    marked: dict[str, set] = {}
    for name in chosen:
        if entity_key(name):
            marked.setdefault(entity_key(name), set()).add(name)
    plain = {" ".join(_name_words(n)): n for n in chosen if not entity_key(n)}
    for key, group in marked.items():
        if key in plain:
            group = group | {plain[key]}
        if len({_fold(n) for n in group}) < 2:
            continue
        # «S.L. Editorial Colex» (la sigla delante) pierde frente a «Editorial Colex S.L.» aunque tenga más libros.
        best = min(group, key=lambda n: (n not in pinned, _name_words(n)[0] in {"sl", "sa", "slu"},
                                         *_spelling_rank(n, books.get(n, 0), n in recorded, n in pinned)))
        losers = {n for n in group if _fold(n) != _fold(best)}
        mapping.update({n: best for n in counts if n != best and (n in losers or mapping.get(n) in losers)})


def _name_words(name: str) -> list[str]:
    return [w for w in (_fold(w) for w in str(name).split()) if w]


def rotation_key(name) -> str:
    """Clave de la misma persona con el apellido delante: «Doyle Arthur Conan» / «Arthur Conan Doyle», «Banfi Cristina»
    / «Cristina Banfi» (la fuente vuelca «Apellido, Nombre» sin la coma). Es la menor rotación de sus palabras plegadas.
    Solo personas de 2 o 3 palabras distintas: un cambio de orden que no es rotación («García Martín» / «Martín García»)
    puede ser otra persona y no se toca, ni «Asato Asato», ni entidades («Susaeta Ediciones»). Vacía si no aplica."""
    words = _name_words(name)
    if (not 2 <= len(words) <= 3 or len(set(words)) < len(words) or not _may_have_card(name)
            or any(w in _COLLECTIVE for w in words)):  # «VVAA Varios Autores»: colectiva, no persona
        return ""
    return min(" ".join(words[i:] + words[:i]) for i in range(len(words)))


def _unify_rotations(mapping: dict, counts: dict, recorded: set, pinned: set, known: set = frozenset()) -> None:
    """Completa `mapping` con las grafías que son rotación de otra (`rotation_key`). Decide el orden: manda la ficha
    escrita a mano; después la identificada en Wikidata («William James», el filósofo, no pasa a «James William» porque
    «James» abra más firmas); si no, la que empieza por un nombre de pila según el propio catálogo (cuántas firmas empiezan y
    cuántas acaban por esa palabra: «Cristina» abre 120 firmas, «Banfi» una); en empate, `_spelling_rank`."""
    names = counts.keys() | recorded
    first: dict[str, int] = {}
    last: dict[str, int] = {}
    for name in names:
        words = _name_words(name)
        if len(words) >= 2:
            first[words[0]] = first.get(words[0], 0) + 1
            last[words[-1]] = last.get(words[-1], 0) + 1

    def given_first(name: str) -> int:
        words = _name_words(name)
        lean = lambda w: first.get(w, 0) - last.get(w, 0)  # noqa: E731 - cuánto parece nombre de pila
        return lean(words[0]) - lean(words[-1])

    books: dict[str, int] = {}
    for name, count in counts.items():
        target = mapping.get(name, name)
        books[target] = books.get(target, 0) + count
    # Una grafía por pliegue: la ya elegida para las firmas y, sin firmas con ese pliegue, el nombre de la ficha.
    chosen = {mapping.get(n, n) for n in counts}
    folds = {_fold(n) for n in chosen}
    chosen |= {n for n in recorded if _fold(n) not in folds}
    groups: dict[str, set] = {}
    for name in chosen:
        if rotation_key(name):
            groups.setdefault(rotation_key(name), set()).add(name)
    for group in groups.values():
        if len({_fold(n) for n in group}) < 2:
            continue
        # Lo decidido en AUTORES_UNIFICADOS manda: «Kintto Lucas» volvía a «Lucas Kintto» en la misma pasada (30/12).
        best = min(group, key=lambda n: (persona_unica(n) != n, n not in pinned, n not in known, -given_first(n),
                                         *_spelling_rank(n, books.get(n, 0), n in recorded, n in pinned)))
        losers = {n for n in group if _fold(n) != _fold(best)}
        mapping.update({n: best for n in counts if n != best and (n in losers or mapping.get(n) in losers)})


# Partículas españolas escritas en mayúscula en medio del nombre («Manuel Fernández Y González», «Ángel Del Río»). «De»
# suelto no entra: en «Daniel De Leo» o «Carl Van Vechten» la mayúscula es del apellido.
_PARTICULA = re.compile(r"(?<= )(?:Y|Del|[Dd]e (?:La|Las|Los)|De (?:la|las|los))(?= )")
# La mayúscula es suya (nombre artístico, apellido extranjero o topónimo).
_PARTICULA_PROPIA = {"Walter De la Mare", "Lana Del Rey", "Daniel Del Vecchio", "Laila Del monte",
                     "Étienne de La Boétie", "NBLA-Nueva Biblia de Las Américas"}


def grafia_de_ficha(name: str) -> str:
    """El nombre con que debe quedar una ficha de autor cuando solo cambian mayúsculas o tildes: el de la tabla
    AUTORES_UNIFICADOS («Lope De Vega» → «Lope de Vega», 26/12) o, si no está, con las partículas en minúscula."""
    for bueno in AUTORES_UNIFICADOS:
        if bueno != name and _fold(bueno) == _fold(name):
            return bueno
    if name in _PARTICULA_PROPIA or name in AUTORES_UNIFICADOS:
        return name
    return _PARTICULA.sub(lambda m: m.group().lower(), name)


_AUTHOR_INDEX: dict = {}


def canonical_authors(names, index=None) -> list[str]:
    """Cada firma con la grafía de su ficha de autor cuando solo una ficha tiene su misma clave plegada.

    Las fuentes escriben a la misma persona de varias formas («H.P. Lovecraft», «Wayne W Dyer», «Clamp»,
    «Miguel De Cervantes»); con la grafía distinta el libro no enlazaba la ficha ni salía en ella (08/12/2026:
    106 firmas, 164 libros publicados). La clave es la de `split_authors` (`_fold`: sin tildes, mayúsculas,
    espacios ni signos). Con dos fichas de la misma clave no se elige: la firma se queda como viene.
    Sin `index` usa data/reading-authors.json (se relee si cambia). Idempotente."""
    if index is None:
        index = author_index()
    out: list[str] = []
    for name in names or []:
        name = resolve_author(name, index)
        if name not in out:
            out.append(name)
    return out


def author_index(names=None) -> dict:
    """Clave plegada -> nombres de ficha. Sin `names`, los del registro de autores del repositorio, con el nombre que
    se muestra (`display_author`: «Adams.» → «Adams»), igual que el constructor y que el catálogo publicado; si no,
    `canonical_authors` devolvería la grafía de origen de la ficha y el libro dejaría de coincidir con ella."""
    if names is not None:
        return _author_index(names)
    path = Path(__file__).resolve().parents[1] / "data/reading-authors.json"
    if not path.exists():
        return {}
    stat = path.stat()
    key = (stat.st_mtime_ns, stat.st_size)
    if _AUTHOR_INDEX.get("key") != key:
        records = json.loads(path.read_text(encoding="utf-8"))
        records = records.get("autores", []) if isinstance(records, dict) else records
        _AUTHOR_INDEX.update(key=key, index=author_index(display_author(a["nombre"]) for a in records))
    return _AUTHOR_INDEX["index"]


_SHOUT_WORD = re.compile(r"^[^\w]*(?:\d+|[^\W\d_]*[^\W\d_a-zà-ÿ]+)[^\w]*$")
_QUOTE = re.compile(r"^\s*[«“\"][^»”\"]{1,240}[»”\"]\s*")


def _is_shout(word: str) -> bool:
    """Palabra en mayúsculas: todas sus letras lo son, aunque lleve signos dentro (FILOSOFÍA&CO, L'ESPRIT, AC/DC).
    Es la misma idea que la comprobación del catálogo publicado (test_reading_editorial_shouting); antes `_SHOUT_WORD`
    no admitía signos internos y una sinopsis así llegaba a la comprobación y tumbaba la carga (10/11)."""
    letters = [ch for ch in word if ch.isalpha()]
    if not letters:
        return bool(_SHOUT_WORD.match(word))   # números sueltos («2024») siguen contando
    return all(ch.isupper() for ch in letters)


# Titular pegado a la frase siguiente sin espacio («¡DOSTOYEVSKI MUEVE FICHA!ras la batalla», 22/12: la «T» se perdió en
# origen). El contrato del catálogo (SHOUT_INICIO) ve «FICHA!ras» como grito por su racha de mayúsculas, pero palabra a
# palabra no lo es (tiene minúsculas): se separa la racha de mayúsculas cerrada por un signo de lo que sigue.
_PEGADO = re.compile(r"([A-ZÁÉÍÓÚÑÜ]{2,}[!?.:;,»”\"')]+)(?=[a-záéíóúñü])")


# Rótulo sin signo que se comió el principio de la frase («MANGA PARA ADULTOSro de 3.000 años, el Señor…», por «Dentro»;
# 26/12, dos fichas de Amazon): lo perdido no se puede rehacer, así que se empieza en la frase siguiente.
_ROTULO_PEGADO = re.compile(r"^(?:[A-ZÁÉÍÓÚÑÜ]{2,} ){2,}[A-ZÁÉÍÓÚÑÜ]{2,}[a-záéíóúñü][^.!?…]*[.!?…]+\s+(?=[A-ZÁÉÍÓÚÑÜ¿¡«])")


# Rótulo pegado a la cita que abre el texto («FLORES DEL SILENCIO"Las palabras del sabio…», 26/12) y frase pegada al
# cierre de esa cita («…su belleza".En nuestra persecución»). La comilla recta solo abre si las anteriores están cerradas.
_CITA_PEGADA = re.compile(r'(?<=[A-ZÁÉÍÓÚÑÜ]{2})(["«“])(?=[A-ZÁÉÍÓÚÑÜ¿¡][a-záéíóúñü])')
_TRAS_CITA = re.compile(r'(?<=["»”]\.)(?=[A-ZÁÉÍÓÚÑÜ¿¡])')


def _abre_cita(m: re.Match) -> str:
    cierra = m.group(1) == '"' and m.string.count('"', 0, m.start()) % 2
    return m.group(1) + ' ' if cierra else ' ' + m.group(1)


def _despegar(text: str) -> str:
    m = _ROTULO_PEGADO.match(text.replace(".000", "_000"))  # el punto de «3.000» no acaba la frase
    if m and len(text[m.end():].split()) >= 10:
        text = text[m.end():]
    if (cita := _CITA_PEGADA.sub(_abre_cita, text)) != text:
        text = _TRAS_CITA.sub(" ", cita)
    return _PEGADO.sub(r"\1 ", text)


def _sin_gritos(text: str) -> bool:
    """Atajo: sin cita inicial y con menos de 3 palabras en mayúsculas no hay nada que quitar ni bajar (la mayoría
    de sinopsis). `isupper` es condición necesaria de `_is_shout` con letras, así que la salida es la misma; el
    recorrido palabra a palabra costaba ~12 s por render del catálogo."""
    return not _QUOTE.match(text) and sum(w.isupper() for w in text.split(" ")) < 3


def strip_shouting(text: str) -> str:
    """Quita el marketing editorial pegado al inicio de un párrafo —titulares en mayúsculas
    de 3+ palabras y citas de prensa con su atribución— y pasa a minúscula los titulares que
    quedan dentro del texto («criar en EQUIPO DE VERDAD» → «criar en equipo de verdad»).
    Si quitar el titular dejara menos de 10 palabras, conserva el texto entero pero con esos tramos
    en minúscula: ninguna salida empieza gritando, sea cual sea la entrada."""
    cleaned = _despegar(clean_title(text))
    if _sin_gritos(cleaned):
        return cleaned
    words = cleaned.split(" ")

    def run_end(i):
        j = i
        while j < len(words) and _is_shout(words[j]) and any(ch.isalpha() or ch.isdigit() for ch in words[j]):
            j += 1
        letters = sum(any(ch.isalpha() for ch in w) for w in words[i:j])
        return j if letters >= 3 else i

    i = 0
    while i < len(words):
        end = run_end(i)
        if end > i:
            i = end
            continue
        quote = _QUOTE.match(" ".join(words[i:]))
        if not quote:
            break
        i += len(quote.group(0).split())
        # Atribución de la cita: palabras capitalizadas hasta el siguiente titular en mayúsculas.
        j = i
        while j < len(words) and words[j][:1].isupper() and not _is_shout(words[j]):
            j += 1
        if j > i and (j == len(words) or run_end(j) > j):
            i = j
    out = _lower_shouted_runs(words[i:])
    if len(out) >= 10:
        return " ".join(out)
    # Quitar el titular dejaría el texto en nada: se conserva entero, pero nunca en mayúsculas.
    return " ".join(_lower_shouted_runs(words))


def _lower_shouted_runs(rest: list[str]) -> list[str]:
    """Pasa a minúscula (con mayúscula inicial de frase) cada tramo de 3+ palabras en mayúsculas."""
    out: list[str] = []
    k = 0
    while k < len(rest):
        end = k
        while end < len(rest) and _is_shout(rest[end]):
            end += 1
        if sum(any(ch.isalpha() for ch in w) for w in rest[k:end]) >= 3:
            chunk = [w.lower() for w in rest[k:end]]
            for at, word in enumerate(chunk):   # mayúscula de frase al empezar y tras cada punto del tramo
                before = chunk[at - 1] if at else (out[-1] if out else "")
                if not before or before[-1:] in ".!?»":
                    chunk[at] = re.sub(r"^(\W*)(\w)", lambda m: m.group(1) + m.group(2).upper(), word)
            if end < len(rest) and rest[end][:1].isupper() and chunk[-1][-1:].isalnum():
                chunk[-1] += "."
            out.extend(chunk)
            k = end
        else:
            out.append(rest[k])
            k += 1
    return out


def isbn13(value: str) -> str | None:
    """Validar ISBN-13 o convertir ISBN-10 completo con X final si procede."""
    raw = re.sub(r"[\s-]", "", str(value).upper())
    if _ISBN10.fullmatch(raw):
        check10 = sum((10 - i) * (10 if ch == "X" else int(ch))
                      for i, ch in enumerate(raw))
        if check10 % 11:
            return None
        stem = "978" + raw[:9]
        checksum = (-sum(int(ch) * (1 if i % 2 == 0 else 3)
                         for i, ch in enumerate(stem))) % 10
        raw = stem + str(checksum)
    if not _ISBN13.fullmatch(raw):
        return None
    checksum = sum(int(ch) * (1 if i % 2 == 0 else 3)
                   for i, ch in enumerate(raw))
    return raw if checksum % 10 == 0 else None


def edition_date(value: str) -> tuple[str | None, str]:
    """(fecha, precisión); nunca inventar un día a partir de año/mes."""
    match = _PARTIAL_DATE.fullmatch(str(value).strip())
    if match is None:
        return None, "desconocida"
    year, month, day = match.groups()
    try:
        if day is not None:
            iso = date(int(year), int(month), int(day)).isoformat()
            return iso, "dia"
        if month is not None:
            if not 1 <= int(month) <= 12:
                return None, "desconocida"
            return f"{year}-{month}", "mes"
        if int(year) < 1000:
            return None, "desconocida"
        return year, "anio"
    except ValueError:
        return None, "desconocida"


def novelty_labels(published: str, today: date) -> tuple[str, ...]:
    """Solo fechas civiles completas; 30/90 recientes y próximos 30 días."""
    normalized, precision = edition_date(published)
    if precision != "dia" or normalized is None:
        return ()
    delta = (today - date.fromisoformat(normalized)).days
    if 0 <= delta < 30:
        return ("ultimos-30", "ultimos-90")
    if 30 <= delta < 90:
        return ("ultimos-90",)
    if -30 <= delta < 0:
        return ("proximos-30",)
    return ()


def publisher_slug(publisher: str, allowed: list[dict]) -> str | None:
    """Coincidencia EXACTA con sello o alias; desconocidos se quedan pendientes."""
    name = normalize_text(publisher)
    if not name or name in _UNKNOWN_PUBLISHERS:
        return None
    for record in allowed:
        if record.get("enabled") is False:
            continue
        options = [record.get("name", ""), *record.get("aliases", [])]
        if name in {normalize_text(item) for item in options if item}:
            return record["slug"]
    return None


def affiliate_destination(isbn: str, tag: str, asin: str | None = None) -> dict:
    """Dos destinos distintos: ASIN comprobado o búsqueda ISBN; no valida stock.

    Solo llamar con asin que se haya verificado por una fuente/producto real.
    """
    valid = isbn13(isbn)
    if valid is None:
        raise ValueError("ISBN no válido; no se puede generar enlace")
    if not _TAG.fullmatch(tag):
        raise ValueError("Identificador de afiliado no válido")
    if asin is not None:
        if not _ASIN.fullmatch(asin):
            raise ValueError("ASIN no válido")
        return {
            "tipo": "producto_verificado",
            "url": f"https://www.amazon.es/dp/{asin}?" + urlencode({"tag": tag}),
            "texto": "Ver en Amazon",
        }
    return {
        "tipo": "busqueda_isbn",
        "url": "https://www.amazon.es/s?" + urlencode({"k": valid, "tag": tag}),
        "texto": "Buscar este ISBN en Amazon",
    }


def google_books_query(publisher: str, api_key: str, *, page: int = 0,
                       max_results: int = 40) -> dict[str, str | int]:
    """Parámetros compatibles con volumes.list; el adaptador controla cuotas."""
    if not publisher.strip() or not api_key.strip():
        raise ValueError("Editorial y clave API son necesarias")
    if not 0 <= page <= 100 or not 1 <= max_results <= 40:
        raise ValueError("Fuera de paginación de búsqueda configurada")
    return {
        "q": f"inpublisher:{publisher}",
        "orderBy": "newest",
        "langRestrict": "es",
        "printType": "books",
        "showPreorders": "true",
        "maxResults": max_results,
        "startIndex": page * max_results,
        "key": api_key,
    }


def google_books_candidate(volume: dict, allowed: list[dict]) -> dict | None:
    """Recorta un resultado de Google Books a un candidato con ISBN verificable.

    NO transforma el candidato en ficha publicada. NO reutiliza la descripción
    de la fuente como una reseña propia.
    """
    info = volume.get("volumeInfo") or {}
    if info.get("language") not in ("es", None):
        return None
    slug = publisher_slug(info.get("publisher", ""), allowed)
    if slug is None:
        return None
    # Prefer an explicitly tagged ISBN-13 for the selected edition.
    # Never silently treat a valid-looking "OTHER" identifier as a book ISBN.
    identifiers = info.get("industryIdentifiers") or []
    primary = [isbn13(i.get("identifier", "")) for i in identifiers
               if i.get("type") == "ISBN_13"]
    fallback = [isbn13(i.get("identifier", "")) for i in identifiers
                if i.get("type") == "ISBN_10"]
    valid = next((x for x in primary + fallback if x is not None), None)
    if valid is None or not info.get("title") or not info.get("authors"):
        return None
    published, precision = edition_date(info.get("publishedDate") or "")
    return {
        "candidate_key": "isbn13:" + valid,
        "isbn13": valid,
        "titulo": clean_title(info["title"]),
        "autores": list(info["authors"]),
        "editorial_sello_slug": slug,
        "fecha_publicacion_edicion": published,
        "precision_fecha": precision,
        "google_volume_id": volume.get("id"),
        "google_categories": info.get("categories", []),
        "estado_ingesta": "descubierto",
    }


# --- Nombre tal como se muestra en las páginas de autor y de sello ----------------------------------------------------------
# Las fuentes traen firmas todo en minúsculas («osvaldo cibils»), con un punto de cierre de frase («DOBBS.», «Adams.») o con
# una tilde mayúscula dentro de la palabra («SÁnchez»). `clean_author` no las toca (el contrato de datos las compara con él y
# no se quiere reescribir el catálogo desde la presentación); el constructor aplica estas funciones al leer los datos, y
# libros y fichas pasan por la misma, así que el nombre sigue siendo la clave para unir un libro con su autor.
NOMBRES_EN_MINUSCULAS = frozenset({'bell hooks', 'rupi kaur', 'danah boyd'})  # estilo propio de la persona, no un fallo
_ABREVIATURAS_FINALES = frozenset({'inc', 'ltd', 'corp', 'coop', 'cía', 'sra', 'dra'})
_TILDE_MAYUSCULA_DENTRO = re.compile(r"(?<=[A-Za-zñ])[ÁÉÍÓÚ](?=[a-zñáéíóú])")

# «José García de León Y Pizarro» → «y». Va aquí, y no solo en el normalizador de libros, porque la ficha de autor tiene que
# leerse igual: con el libro en «y» y la ficha en «Y» el contrato «una persona por autor» tumbó la carga (25/12, 51759032633).
Y_EN_NOMBRE = re.compile(r'(?<=[^\W\d_]) Y (?=[A-ZÁÉÍÓÚÑ])')


def _sin_punto_final(name: str) -> str:
    """Quita el punto que cierra la firma tras una palabra entera («Adams.»), no el de una inicial ni una abreviatura."""
    last = name.rsplit(" ", 1)[-1]
    if last.endswith(".") and len(last) >= 5 and last[:-1].isalpha() and last[:-1].lower() not in _ABREVIATURAS_FINALES:
        return name[:-1]
    return name


def _con_mayusculas(name: str) -> str:
    words = []
    for i, word in enumerate(name.split(" ")):
        if i and word in _NAME_PARTICLES:
            words.append(word)
        else:
            words.append("-".join(re.sub(r"^(\W*)(\w)", lambda m: m.group(1) + m.group(2).upper(), part)
                                  for part in word.split("-")))
    return " ".join(words)


def _en_minusculas(name: str) -> bool:
    letters = [ch for ch in name if ch.isalpha() and ch not in "ªº"]
    return bool(letters) and " " in name and not any(ch.isupper() or ch.isdigit() for ch in name) and name.casefold() not in NOMBRES_EN_MINUSCULAS


# Siglas que pueden ir dentro de una firma («Lee A. Grant MB ChB FRCR», «Comisión Permanente HOAC»): no son apellidos.
_SIGLAS_EN_FIRMA = frozenset({'PHD', 'MBBS', 'FRCR', 'MRCS', 'FACS', 'FAAAS', 'FAAA', 'ACVM', 'DSC', 'FRCP', 'FRCS',
                              'MBCHB', 'MSC', 'HOAC', 'CEOE', 'AECA', 'SAGO', 'CERMI', 'AAVV', 'VVAA', 'UNED', 'CSIC',
                              'UNESCO', 'ONCE', 'OTAN', 'UNICEF', 'AEPD', 'IESE', 'ESADE', 'CAAM'})
_VOCALES = frozenset('AEIOUÁÉÍÓÚÜÀÈÌÒÙÏ')
_ROMANO = re.compile(r'[IVXLCDM]+')
# Entidades que `may_have_card` deja pasar y que llevan siglas («SEPG - Sociedad Española de Psicogeriatría»).
_ENTIDAD_EN_FIRMA = re.compile(r'\b(sociedad|comisi[oó]n|federaci[oó]n|colegio|centro|servicio|academia|confederaci[oó]n)\b', re.I)


def _palabra_gritada(word: str) -> bool:
    """«MARTÍN», «SÁNCHEZ-CRUZAT», «GONZáLEZ» (tilde en minúscula de la fuente): palabra en mayúsculas con vocal.
    Las siglas («JM.», «MB», «FRCR») y los números romanos («XIII») no cuentan."""
    letters = word.replace('-', '').replace('’', '').replace("'", '')
    upper = letters.translate(str.maketrans('áéíóú', 'ÁÉÍÓÚ'))
    return (letters.isalpha() and upper.isupper() and upper == letters.upper() and sum(c.isupper() for c in letters) >= 2
            and bool(_VOCALES & set(upper)) and upper not in _SIGLAS_EN_FIRMA and not _ROMANO.fullmatch(upper))


def _apellidos_gritados(name: str) -> str:
    """«Bonifacio MARTÍN ESCURÍN» → «Bonifacio Martín Escurín», «Javier DE LA FUENTE» → «Javier de la Fuente»: la
    costumbre de escribir los apellidos (o el nombre) en mayúsculas junto a palabras ya bien escritas. Solo en
    personas (no «Comisión Permanente HOAC») y solo si hay una palabra gritada de 4+ letras. Las firmas enteras en
    mayúsculas ya llegan arregladas de `clean_author`, salvo con una tilde en minúscula («ANA GONZáLEZ»); los
    seudónimos de una palabra («DOBBS», «SANTIPEREZ») se respetan."""
    words = name.split(' ')
    if len(words) < 2 or not _may_have_card(name) or _ENTIDAD_EN_FIRMA.search(name) or not any(len(w) >= 4 and _palabra_gritada(w) for w in words):
        return name
    out = []
    for i, word in enumerate(words):
        if i and word.isupper() and word.lower() in _NAME_PARTICLES:
            out.append(word.lower())
        elif not _palabra_gritada(word):
            out.append(word)
        else:
            out.append('-'.join(p[:1] + p[1:].lower() for p in word.split('-')))
    return ' '.join(out)


def display_author(value: str) -> str:
    """Firma de autor como se muestra: `clean_author` más las tres formas rotas de arriba. Idempotente."""
    name = _sin_punto_final(clean_author(value))
    if _en_minusculas(name):
        name = _con_mayusculas(name)
    return Y_EN_NOMBRE.sub(' y ', _TILDE_MAYUSCULA_DENTRO.sub(lambda m: m.group(0).lower(), name))


def _orden_religiosa(name: str) -> str:
    """Siglas de la orden como llegan de la biblioteca: «Baltasar de Vitoria ((O F M ))» → «Baltasar de Vitoria (O.F.M.)»."""
    cabeza, _, cola = name.partition('((')
    siglas = [s.rstrip('.') for s in cola.removesuffix('))').split()] if cola.endswith('))') else []
    if not siglas or not all(len(s) == 1 and s.isupper() for s in siglas):
        return name
    return f"{cabeza.rstrip()} ({'.'.join(siglas)}.)"


def display_author_page(value: str) -> str:
    """Firma tal como se pinta en fichas y tarjetas: `display_author` y, además, los apellidos gritados en nombre
    propio. Va aparte porque `display_author` es también la grafía canónica con la que los datos se unen a su ficha
    de autor (`author_index`, contrato «una persona por autor»): meter ahí esta regla obligaba a reescribir libros y
    retirar fichas. El constructor pasa libros y fichas por esta misma función, así siguen unidos por el nombre."""
    return _orden_religiosa(_apellidos_gritados(display_author(value)))


def credit_key(name: str) -> str:
    """Nombre sin tildes, mayúsculas ni signos, para reconocer a la misma persona."""
    plain = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.findall(r'[a-z0-9]+', plain))


def _del_reves(name: str) -> str:
    """«Pessarrodona Artigas, Marta» → «Marta Pessarrodona Artigas»."""
    return ' '.join(x.strip() for x in reversed(name.split(',')))


def _partir_firma(name: str) -> list[str]:
    """Una firma de oficio con punto y coma, persona a persona. La ficha de Amazon la trae de tres maneras (01/01/2027,
    48 firmas): «YOLANDA; FONTAL RUEDA» es una sola persona; «Ana Ruiz;Luis Gil» son dos; y en «HORACIO; PESSARRODONA
    ARTIGAS, MARTA;VAZQUEZ RIAL» el primer nombre y el último apellido son de la misma, con «Apellido, Nombre» en medio."""
    partes = [x.strip(' ,') for x in name.split(';') if x.strip(' ,.')]
    if any(x.count(',') > 1 for x in partes):
        return [name]
    sueltas = [i for i, x in enumerate(partes) if ',' not in x]
    if len(sueltas) == len(partes):
        una = len(partes) == 2 and (name.isupper() or ' ' not in partes[0])
        return [' '.join(partes)] if una else partes
    vueltas = [_del_reves(x) for x in partes if ',' in x]
    if sueltas == [0, len(partes) - 1]:
        return [*vueltas, f'{partes[0]} {partes[-1]}']
    # El último apellido sin nombre es un recorte de la fuente («…;Orensztajn,»): no se sabe de quién es.
    if sueltas == [len(partes) - 1] and len(vueltas) > 1:
        return vueltas
    return [name] if sueltas else vueltas


def display_credits(names, conocidas=None) -> list[str]:
    """Quien traduce, ilustra o narra, tal como se pinta: «SARAH JENNINGS» → «Sarah Jennings», «YOLANDA; FONTAL RUEDA» →
    «Yolanda Fontal Rueda», «Ulla Ulla Ljungström» → «Ulla Ljungström». `conocidas` ({credit_key: grafía bien escrita})
    devuelve las tildes que las mayúsculas pierden. Sin repetidos e idempotente."""
    conocidas, salida = conocidas or {}, []
    for original in names:
        raw = ' '.join(original.split())
        cortada = raw.startswith(',')  # «, MERLO, AURORA», «, S»: resto de una lista cortada
        raw = raw.strip(' ,')
        if cortada and raw.count(',') == 1:
            raw = _del_reves(raw)
        if not raw or (cortada and len(raw) <= 3):
            continue
        for name in _partir_firma(raw) if ';' in raw else [raw]:
            words = name.split()
            sin_repetir = ' '.join(words[1:])
            # Solo el nombre de pila («López López» es un apellido) y solo si esa persona ya consta sin repetir.
            if len(words) >= 3 and len(words[0]) > 2 and credit_key(words[0]) == credit_key(words[1]) and credit_key(sin_repetir) in conocidas:
                name = sin_repetir
            shown = display_author_page(name)
            if shown != original:
                shown = conocidas.get(credit_key(shown), shown)
            if shown not in salida:
                salida.append(shown)
    return salida


# Un mismo sello escrito de varias formas (medido el 24/12 sobre el catálogo publicado): cada grafía, normalizada con
# normalize_text, apunta a la forma que se muestra. Solo sellos que son seguro el mismo; NO unir «Libros Cúpula» con
# «Ediciones la Cúpula» (dos sellos), ni «Arco Libros» con «Editorial Arco», ni «Lumen» con «Lumen Press».
SELLOS_UNIFICADOS = {
    'Trotalibros': ('Trotalibros Editorial',),
    'Ediciones Olejnik': ('Olejnik',),
    'Ediciones Metales Pesados': ('Metales Pesados',),
    'Jonglez': ('Jonglez Publishing', 'Editions Jonglez'),
    'Miño y Dávila Editores': ('Miño y Dávila',),
    'Losada': ('Editorial Losada',),
    'Plaza y Valdés Editores': ('Plaza y Valdes',),
    'HarperCollins': ('Harpercollins', 'Harper Collins'),
    'Penguin Random House Grupo Editorial': ('Penguin Random House',),
    'Panamericana': ('Editorial Panamericana',),
    'Cazam Ah': ('Editorial Cazam Ah',),
    'Hormesis': ('Editorial Hormesis',),
    'Gades Books': ('Gades',),
    'Cósmica Editorial': ('Cósmica',),
    'Palabra Pura': ('Editorial Palabra Pura',),
    'Tercios Viejos Editorial': ('Tercios Viejos',),
    'Rudolf Steiner': ('Editorial Rudolf Steiner',),
    'Instituto Lingüístico de Verano': ('Instituto de Lingüístico de Verano',),
    'Editorial Baker Street': ('Baker Street',),
}
_SELLO_UNIFICADO = {normalize_text(v): canon for canon, variantes in SELLOS_UNIFICADOS.items() for v in variantes}


def display_publisher(value: str) -> str:
    """Nombre de sello como se muestra: sin el punto de cierre, con mayúsculas si viene todo en minúsculas
    («editorial minúscula») y con una sola grafía por sello (SELLOS_UNIFICADOS). Idempotente."""
    name = _sin_punto_final(clean_title(value))
    name = _con_mayusculas(name) if _en_minusculas(name) else name
    return _SELLO_UNIFICADO.get(normalize_text(name), name)


def clave_obra(book):
    """Clave de obra del contrato (build.validate, «obra duplicada»): título y autores sin mayúsculas.

    Con la grafía de AUTORES_UNIFICADOS: «Drácula» de «Bram Stocker» no podía pasar a «Bram Stoker» porque esa obra ya
    existía, y seguía publicada aparte con la firma mala (29/12, 7 parejas)."""
    autores = [persona_unica(a) if isinstance(a, str) else a for a in book.get('autores') or []] if isinstance(book.get('autores'), list) else []
    return ((book.get('titulo') or '').strip().casefold(),
            tuple(sorted(a.strip().casefold() for a in autores if isinstance(a, str))))
