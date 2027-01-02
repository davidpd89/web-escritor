"""Normalización común de títulos para todas las fuentes del catálogo (Amazon, todostuslibros, editoriales)."""
from __future__ import annotations

import functools
import re
import unicodedata


# Vive aquí y no en reading_ratings_refresh: el builder del catálogo importa este módulo (display_title) y con aquel
# arrastraba la API de valoraciones y su reloj (datetime.now) a la cadena de páginas (04/12, #1793).
def key(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value.casefold())
    no_marks = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return " ".join(re.sub("[^a-z0-9]+", " ", no_marks).split())


ARTICLE_AT_END = re.compile(r'^(.+?),\s*(el|la|los|las|lo|un|una|unos|unas)$', re.I)
# El mismo artículo pospuesto cuando detrás sigue algo: «Hobbit, el. Edición especial», «Monje, el (Nueva biblioteca…)»,
# «Catilinarias, Las (Narrativa)». Con ARTICLE_AT_END solo se veía al final del título (24/12/2026, 50 fichas).
# Pegado a la coma («Capote,El», «Arte de la guerra,El -Sun Tzu»; 14 fichas el 02/01/2027) solo en mayúscula.
ARTICULO_POSPUESTO = re.compile(r'^([^:(.,]+),(?: |(?=(?-i:[ELU])))(el|la|los|las|lo|un|una|unos|unas)(?=$|[:(.]| \(| -)', re.I)
ROMAN = re.compile(r'^(?=[ivxlc]+$)c{0,3}(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})$', re.I)
SHORT_WORDS = set('fe de la el en un mi tu su se no lo le al es me te si ya yo ni os ha he oh ay ti da ve va'.split())
# Al bajar un título gritado, estas palabras de dos letras se tomaban por sigla y quedaban a voces en mitad de un título
# sano: «Un año de TÉ y magia», «La FE armada», «The prince OF tennis» (02/01/2027). Fuera las que también son sigla o marca
# (IT, AI, US, LA, YA, NO), «ÉL» (Dios) y el juego «Finales IN esperados».
CORTAS = frozenset('fe tú té sé dí di mí sí un el de en of in to up on am my be by at'.split())
SHORT_WORDS |= CORTAS
CORTA_GRITADA = re.compile(r'(?<![\w&+/.·-])(?:' + '|'.join(sorted(w.upper() for w in CORTAS)) + r')(?![\w&+/.·-]| esperad)')
VECINA_GRITADA = re.compile(r'[A-ZÁÉÍÓÚÑ]{2,}|^[YEOU]$')
# «!» y «?» cierran frase solo con espacio detrás: pegados a letras son una «ñ» o una tilde perdida («Espa?a» no
# es «Espa?A»; 15 fichas publicadas el 23/12/2026). reading_normalizar.reparar_sustitucion rehace la letra.
SENTENCE_START = re.compile(r'(^|[.:¡¿«"(]\s*|[!?]\s+)(\w)')


SHOUT_SHARE = 0.7
# Regla única de «arranca gritando»: tres palabras seguidas con racha de 2+ mayúsculas. La usan el contrato del
# catálogo publicado (tests/test_reading_editorial_shouting.py) y el normalizador de entrada (tidy_title): una
# sola definición, para que lo que el contrato rechaza sea exactamente lo que se repara al entrar (14/12/2026,
# isbn-9791387639624 «FEMINISMOS ENEMIGOS: TERFs, policías…»: gritaba al inicio, pero is_shouting no llegaba al 70 %).
SHOUT_INICIO = re.compile(r"^(?:\S*[A-ZÁÉÍÓÚÑ]{2,}\S*\s+){3}")


def grita_al_inicio(text):
    return bool(SHOUT_INICIO.match(text))


def cabecera_gritada(titulo):
    """Letras que ocupa el arranque gritado que cierra en «:» («FE Y TRABAJO: Cómo movilizar…»), o 0. `SHOUT_INICIO`
    pide tres palabras seguidas con dos mayúsculas, y una «Y», una «A» o un número por medio la cortaban: 67 títulos
    publicados el 02/01/2027. Dos palabras solas («PINK FLOYD: …») pueden ser una marca y no cuentan."""
    fin = titulo.find(':') if isinstance(titulo, str) else -1
    cabeza = titulo[:fin] if fin > 0 else ''
    palabras = [w for w in cabeza.split() if any(c.isalpha() for c in w)]
    largas = sum(is_shouted(w) for w in palabras)
    return fin if len(palabras) >= 3 and largas >= 2 and sum(map(str.isalpha, cabeza)) >= 5 and cabeza == cabeza.upper() else 0


def cortas_sin_grito(titulo):
    """«La FE armada» → «La fe armada», solo si sus vecinas no gritan también («TÚ Y YO», «LOS DE ABAJO» son una racha) y
    fuera de los paréntesis, donde va la colección («(EN FORMA)»)."""
    if not isinstance(titulo, str) or not CORTA_GRITADA.search(titulo):
        return titulo

    def baja(m):
        antes, despues = titulo[:m.start()], titulo[m.end():]
        if antes.count('(') > antes.count(')'):
            return m.group(0)
        previa, siguiente = (antes.split() or [''])[-1], (despues.split() or [''])[0]
        if any(VECINA_GRITADA.search(v) and not CORTA_GRITADA.fullmatch(v) for v in (previa, siguiente)):
            return m.group(0)
        palabra = m.group(0).lower()
        return palabra.capitalize() if not antes.strip(' ¿¡«"') or previa[-1:] in {':', '.', '?', '!'} else palabra
    return CORTA_GRITADA.sub(baja, titulo)


def titulo_legible(title):
    """Un título tiene al menos dos letras o cifras («A», «.» o vacío no identifican un libro; «76» o «6:01» sí). Misma prueba en el contrato
    (test_amazon_published_copy_smoke) y en la entrada (catalogo_amazon): lo ilegible no se publica."""
    return isinstance(title, str) and sum(c.isalnum() for c in title) >= 2


def is_shouted(word):
    """Palabra «a voces»: dos o más letras en mayúsculas y como mucho una en minúscula. Cubre las escritas
    enteras en mayúsculas («MICROBIOS», «II», «IA») y las que traen la inicial caída de la fuente
    («dERMATOLOGÍA»: un bloqueo de mayúsculas sin el shift inicial). La comprobación del catálogo publicado
    (test_reading_editorial_shouting) las rechaza igual por su racha de 2+ mayúsculas seguidas, así que el
    normalizador tiene que verlas igual o el título gritado llega a la ficha y tumba la carga (16/11,
    isbn-9788478857500 «dERMATOLOGÍA GENERAL BÁSICA»)."""
    letters = [c for c in word if c.isalpha() and c not in 'ªº']
    uppers = sum(c.isupper() for c in letters)
    return uppers >= 2 and len(letters) - uppers <= 1


TRAILING_GROUP = re.compile(r'\s*\([^()]*\)\s*$')


def is_shouting(title):
    """Título entero en mayúsculas, o casi: Amazon añade la colección o «Vol.» en minúscula a uno gritado.
    La colección entre paréntesis del final no cuenta: «NI ORIENTE NI OCCIDENTE (Andalucía)»."""
    core = title
    while TRAILING_GROUP.search(core) and TRAILING_GROUP.sub('', core).strip():
        core = TRAILING_GROUP.sub('', core)
    if sum(c.isalpha() for c in core) >= 4:
        title = core
    letters = sum(c.isalpha() for c in title)
    shouted = sum(c.isalpha() for w in title.split(' ') if is_shouted(w) for c in w)
    return letters >= 4 and shouted >= SHOUT_SHARE * letters



SERIES_NUMBER = re.compile(r'\d')
TITLE_PART = re.compile(r'^(?:(?:y|o|e|u|ni)\s|(?:contiene|incluye)\b)', re.I)
# Grupo final con un nivel de anidamiento: «(NARRATIVA (NOVELA))», «(Castellano - A PARTIR DE 3 AÑOS - MANIPULATIVOS
# (LIBROS PARA TOCAR...) - Otros libros)». Solo para display_title; is_shouting sigue con TRAILING_GROUP.
DISPLAY_GROUP = re.compile(r'\s*\((?:[^()]|\([^()]*\))*\)\s*$')
# Edad lectora: su cifra no es un número de serie («a partir de 3 años», «de 6 a 8 años», «0 meses»).
READER_AGE = re.compile(r'\b(?:a partir de|desde|de)?\s*\d+\s*(?:[-–a]\s*\d+\s*)?(?:años|meses)\b', re.I)
# ISBN que la fuente pegó al final del título (22/12, 12 fichas): «Gödel, Escher, Bach (Divulgación) - 9788490660690».
ISBN_FINAL = re.compile(r'\s*[-–:]?\s*97[89]\d{10}\s*$')
# Número dentro de la colección que Amazon pone delante de ella (22/12, ~4 000 títulos mostrados acababan en «: N»):
# «La luz que se escapa: 77 (Cadí)», «Rase otra vez: 346 (Las Tres Edades)». Al quitar la colección el número quedaba
# suelto. Si la colección se nombra en el título es la saga y el número se queda: «Trono de cristal (…): 2 (Trono de
# cristal)», «Tallaferro: 1 (Tallaferro (Blasco))».
NUMERO_FINAL = re.compile(r'\s*:\s*\d{1,4}$')
# Número de tomo repetido por la fuente: «Forgotten temple 05: 5», «Alfa nº 01: 1».
NUMERO_REPETIDO = re.compile(r'(\d{1,4})\s*:\s*(\d{1,4})$')
# Número de colección que queda suelto cuando la fuente ya quitó la colección (25/12/2026, revisión lectora: 268
# títulos, H1 «En alas de la canción: 136», «Cimbra: 1318», «Los espacios perdidos: 538»). De 3-4 cifras tras una
# palabra («Madrid, línea 6: 549»): un tomo de saga no llega a 100 y un año (1900-2099) se queda: «Berlín. La caída:
# 1945». «ISO 9001:2015» tampoco, porque tras «:» no hay espacio.
# 01/01/2027: también de 20 a 99 («Carta al padre: 34», «Romancero gitano: 53»). De los 299 libros con página que se
# mostraban así, ninguno era un tomo. Por debajo de 20 sí lo suelen ser («El Capitán Calzoncillos…: 8») y se quedan.
# 02/01/2027: el cero es «sin número» («Rosa Parks: 0»); en los 31 que se veían así ninguno era un tomo cero.
NUMERO_DE_COLECCION_SUELTO = re.compile(r'(?<=[\w)\].?!»"”])\s*:\s+(?!(?:19|20)\d\d$)(?:0|[2-9]\d|\d{3,4})$')
# Etiqueta de idioma que Amazon pega al final y que a menudo ni acierta: «Armada (Nova) [Idioma Inglés]».
IDIOMA_FINAL = re.compile(r'\s*\[\s*(?:idioma\s+\w+|(?:versión en\s+)?(?:español|castellano))\s*\]$', re.I)


# Amazon corta los títulos de unos 200 caracteres por el medio, con « ... » entre espacios: «Claves sobre este régimen
# para ... y profesionales puedan aplicarlo con éxito» (26/12/2026: 175 publicados se veían así). Se muestra hasta el
# último tramo entero. «Mientras tanto... aquí» lo escribe el autor: sin espacio delante.
CORTE_DE_AMAZON = re.compile(r'\s\.\.\.\s')
CORTE_DESDE = 90  # letras: por debajo Amazon no corta
FIN_DE_TRAMO = (re.compile(r'\s*(?::\s|\s[|¦/]\s|\s[-–—]\s|(?<=[^\W\d_]{4})\.\s|(?<=[?!»])\s|\s\()'), re.compile(r',\s'))

FINAL_SUELTO = re.compile(r'(?:\s+(?:por|de|del|para|con|y|en|a|que|el|la|los|las|contiene))+$', re.I)


def sin_corte_de_amazon(titulo):
    """El título hasta el último tramo entero antes del corte de Amazon; igual si no está cortado."""
    corte = CORTE_DE_AMAZON.search(titulo) if len(titulo) >= CORTE_DESDE else None
    if not corte:
        return titulo
    cabeza = titulo[:corte.start()].rstrip()

    def limpio(tramo):
        return FINAL_SUELTO.sub('', tramo.rstrip(' -–—:.,;|¦/')).rstrip(' -–—:.,;|¦/')
    for fin in FIN_DE_TRAMO:
        for m in reversed(list(fin.finditer(cabeza))):
            tramo = limpio(cabeza[:m.start()])
            if sum(c.isalpha() for c in tramo) >= 8 and tramo.count('(') == tramo.count(')'):
                return tramo
    return limpio(cabeza) or titulo


def _nombra(grupo, titulo):
    propias = {w for w in key(grupo).split() if len(w) >= 4 and not w.isdigit()}
    return bool(propias & set(key(titulo).split()))


# Coletilla de escaparate tras una barra: «Jane Eyre | Charlotte Brontë | Colección Grandes Autores…», «Op pop – Libro
# pop-up… | A partir de 3 años», «Creado para soñar | Softcover | …». Basta un tramo así para que todo lo que sigue a la
# primera barra sea anuncio. No se toca la barra que separa obras («contiene: Odisea | Iliada»), la de una saga («Los
# Gatos Guerreros | El augurio… 6») ni la colección que lleva el número del tomo («Colección Mundo Manganime: XXX»), que
# dejaría varios tomos con el mismo título (28/12/2026, 256 títulos a la vista con barra).
ESCAPARATE = re.compile(
    r'(?:colecci[oó]n\b(?!.*(?:\d|:\s*[ivxlc]+)\s*(?:\([^)]*\)\s*)*$)|softcover\b|hardcover\b|a partir de \d|\+\s*\d+ a[nñ]os|spin-off\b|ideal para\b'
    r'|(?:una? )?(?:libro|cuentos?|novela|gu[ií]a)\s+(?:\w+\s+)?(?:infantil|interactivo|did[aá]ctico|gr[aá]fica|ilustrad[oa]|ideal|feroz|para|sobre|de expansi[oó]n)\b)', re.I)
VARIAS_OBRAS = re.compile(r'\b(?:contiene|pack|estuche|lata|s[uú]per humor)\b', re.I)
ENTREGA = re.compile(r'(?<!\d)\d{1,3}(?!\d)')  # número de tomo; un año (cuatro cifras) no lo es
COLECCION_FINAL = re.compile(r'\s*[:.]\s*colecci[oó]n$', re.I)


def sin_escaparate(titulo):
    """El título sin la coletilla comercial que sigue a la primera barra; igual si la barra separa obras o sagas."""
    cabeza, barra, resto = titulo.partition(' | ')
    if not barra or VARIAS_OBRAS.search(titulo) or cabeza.count('(') != cabeza.count(')'):
        return titulo
    corta = COLECCION_FINAL.sub('', cabeza).rstrip(' -–—:.,;')
    tramos = resto.split('|')
    anuncio = next((i for i, t in enumerate(tramos) if ESCAPARATE.match(t.strip())), None)
    if corta == cabeza.rstrip(' -–—:.,;') and anuncio is None:
        return titulo
    # «Los Gatos Guerreros | El augurio de las estrellas 6 - … | A partir de 9 años»: el tramo con el número de la entrega es título.
    if entregas := [i for i, t in enumerate(tramos[:anuncio]) if ENTREGA.search(t)]:
        return (cabeza + barra + '|'.join(tramos[:entregas[-1] + 1])).rstrip()
    return corta if sum(c.isalpha() for c in corta) >= 2 else titulo


# Un cierre de grupo sin apertura al final («Castellano - B.3604)»); el de una carita («acompañada: :)») es texto.
CIERRE_FINAL = re.compile(r'(?<![:;])[)\]]$')


def sin_grupo_suelto(titulo):
    """El título sin el paréntesis o corchete que la fuente dejó a medias: «Hijo (Amor de familia» → «Hijo». Solo corta
    donde empieza un grupo (tras un espacio): en «Albizu Cam[pos» el corchete parte una palabra y se deja."""
    abiertos = []
    for i, c in enumerate(titulo):
        if c in '([':
            abiertos.append(i)
        elif c in ')]':
            if abiertos:
                abiertos.pop()
            elif i == len(titulo) - 1 and CIERRE_FINAL.search(titulo):
                return titulo[:-1].rstrip()
    for i in abiertos:
        resto = titulo[:i].rstrip(' -–—:.,;')
        if titulo[i - 1:i].isspace() and sum(c.isalpha() for c in resto) >= 2:
            return resto
    return titulo


@functools.lru_cache(maxsize=1 << 17)  # el generador lo pide 1,5 millones de veces para 28.000 títulos
def display_title(title):
    """Título para mostrar sin las etiquetas que Amazon añade al final entre paréntesis: colección, sello o campaña
    («(Best Seller | Ficción)», «(Shônen)», «(Campaña | Ahora por menos)»). 03/12: David no quiere ese ruido en
    tarjetas ni relacionados. Solo al mostrar: el dato conserva el paréntesis, que la taxonomía y los textos usan
    como señal. Se conserva el grupo con número de serie («(Pecados placenteros 2)»), salvo que lleve « | » (campaña),
    y el que continúa el título («(y otros relatos)»). Nunca deja el título vacío y siempre es un prefijo del original."""
    out = sin_escaparate(sin_corte_de_amazon(title.strip()))
    sin_isbn = ISBN_FINAL.sub('', out)
    if sum(c.isalpha() for c in sin_isbn) >= 2:
        out = sin_isbn
    sin_idioma = IDIOMA_FINAL.sub('', out)
    if sum(c.isalpha() for c in sin_idioma) >= 2:
        out = sin_idioma
    while (m := DISPLAY_GROUP.search(out)):
        inner = out[m.start():].strip()[1:-1].strip()
        rest = out[:m.start()].rstrip(' -–—:.,;')
        if sum(c.isalpha() for c in rest) < 2 or TITLE_PART.match(inner):
            break
        if SERIES_NUMBER.search(READER_AGE.sub('', inner)) and '|' not in inner:
            break
        numero = NUMERO_FINAL.search(out[:m.start()].rstrip())
        if numero and not _nombra(inner, out[:numero.start()]):
            sin_numero = out[:numero.start()].rstrip(' -–—:.,;')
            if sum(c.isalpha() for c in sin_numero) >= 2:
                rest = sin_numero
        out = rest
    if (rep := NUMERO_REPETIDO.search(out)) and int(rep.group(1)) == int(rep.group(2)):
        out = out[:rep.end(1)]
    if (suelto := NUMERO_DE_COLECCION_SUELTO.search(out)) and sum(c.isalpha() for c in out[:suelto.start()]) >= 2:
        out = out[:suelto.start()]
    return sin_grupo_suelto(out)

class ProperWords(dict):
    """Forma escrita de cada nombre propio conocido; `names` son los que solo salen en nombres de autor."""

    def __init__(self, *args, names=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.names = set(names)


def title_case(words):
    """Título en estilo inglés (Mayúscula En Cada Palabra): sus mayúsculas no distinguen nombres propios."""
    return len(words) >= 3 and sum(w[:1].isupper() for w in words) * 2 > len(words)


def proper_words(catalogue):
    """Palabras que el catálogo escribe con mayúscula en mitad de un título o en un nombre: «Lorca», «Dios»."""
    # Solo cuenta una palabra que el catálogo nunca escribe en minúscula: así «Al», «De» o «The» no se cuelan.
    # Los títulos gritados, los de estilo inglés y la traducción tras « / » no dicen nada de mayúsculas.
    upper, lower = {}, set()
    for book in catalogue['libros']:
        title = book.get('titulo', '').split(' / ')[0]
        if title.upper() == title or is_shouting(title):
            continue
        title = title[cabecera_gritada(title):]  # «LUA Y KAEL: …» hacía de «KAEL» una sigla
        words = re.findall(r'(?<=[\w,;] )\w+', title)
        if title_case(words):
            continue
        for word in words:
            if word[:1].isupper() and (not word.isupper() or 3 <= len(word) <= 6):
                upper.setdefault(key(word), word)  # nombre propio, o sigla escrita así fuera de mayúsculas: ONU
            elif word.islower():
                lower.add(key(word))
    names = {}
    for book in catalogue['libros']:
        for name in book.get('autores', []):
            if name.upper() != name:
                for word in name.split():
                    if word[:1].isupper() and word.isalpha() and len(word) > 2:
                        names.setdefault(key(word), word)
    found = {k: v for k, v in {**names, **upper}.items() if k not in lower and len(k) > 2}
    # Un apellido suelto («Ruta», «Guerrero», «Ángeles») también es una palabra común: solo vale en un nombre.
    return ProperWords(found, names=set(found) - set(upper))


MOJIBAKE = re.compile('[ÃÂ]|â€')


def _a_bytes(text):
    """cp1252 y, donde esta no define el byte (0x81, 0x8D, 0x8F, 0x90, 0x9D: «Á» = Ã + U+0081), latin-1: así se
    leyó casi todo el mojibake real, y `encode('cp1252')` solo fallaba justo con las vocales mayúsculas acentuadas."""
    out = bytearray()
    for ch in text:
        try:
            out += ch.encode('cp1252')
        except UnicodeEncodeError:
            out += ch.encode('latin-1')
    return bytes(out)


# Un texto bien leído con algún trozo roto («desagertu egin daâ€¦», «—Â» y un control invisible: 5 fichas de Amazon, 26/12):
# entero no se puede volver a leer, porque sus tildes buenas no son bytes UTF-8. Se rehace solo cada trozo.
_SIGUE = '[' + ''.join(re.escape(bytes([n]).decode('cp1252', 'replace').replace('\ufffd', chr(n))) for n in range(0x80, 0xC0)) + ']'
MOJIBAKE_TROZO = re.compile(f'[ÃÂ]{_SIGUE}|â€{_SIGUE}')


def _trozo_legible(m):
    try:
        letra = _a_bytes(m.group()).decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return m.group()
    return '' if '\x80' <= letra <= '\x9f' else letra  # un control C1 no se ve ni significa nada


def fix_mojibake(text):
    """UTF-8 leído como Windows-1252 («quÃ­mica», «â€•»): vuelve al texto original. Si no es
    reversible, se deja igual. Origen (19/11, isbn-9791399079395): la fuente lo trajo así y la tarjeta ya no
    empezaba por el título, con lo que la carga entera quedaba con la puerta en rojo."""
    if isinstance(text, str) and MOJIBAKE.search(text):
        try:
            return _a_bytes(text).decode('utf-8')
        except (UnicodeEncodeError, UnicodeDecodeError):
            return MOJIBAKE_TROZO.sub(_trozo_legible, text)
    return text


# Lo que el vendedor añade al título y no es del libro (Amazon, 08/12): asteriscos de destacado delante, la nota
# «(Sin derecho a devolución)» —a menudo cortada— y un paréntesis que la fuente dejó sin cerrar. Salió en la
# página de fantasía, en su introducción y en sus preguntas frecuentes: «*** the legend OF zelda perfect edition
# Box (Sin derecho a devolu».
SELLER_MARKS = re.compile(r'^[*•·~=_]+\s*')
# Sin \s* suelto delante ni dos \s* seguidos: desde cada espacio recorrían el tramo entero, cuadrático (Sonar
# S8786). Los espacios que quedan los recorta rstrip.
SELLER_NOTE = re.compile(r'(?:[(\[]\s*)?\bsin derecho a devol\w*[\s)\]]*$', re.I)
OPEN_TAIL = re.compile(r'\([^()]*$')
# Inicial en minúscula seguida de minúscula: la norma pide mayúscula. «iPhone», «eBook» (segunda en mayúscula) se
# respetan, y la inicial caída de un título gritado («hISTORIA») la resuelve antes is_shouting.
LOWER_START = re.compile(r'^([a-záéíóúñü])(?![A-ZÁÉÍÓÚÑÜ])')


# Título al estilo inglés («Harry Potter Y La Piedra Filosofal», «La Tragedia Del Cristo»): 1.079 publicados el
# 25/12/2026. Solo se bajan las palabras de enlace, que nunca son nombre propio; las demás mayúsculas no se tocan, porque
# desde el título no se distingue «Cristo» de «Tragedia».
ENLACES = frozenset('de del y en con por para al que sin sobre desde entre hasta según'.split())
ARTICULOS = frozenset('el la los las un una unos unas su sus'.split())
# Lugares y nombres con artículo propio, y apellidos con «De»: tras estos pares la mayúscula es suya.
CON_ARTICULO = frozenset('habana haya rioja mancha coruña paz plata palma palmas gomera meca pampa vegas ángeles angeles '
                         'cairo salvador escorial cid greco bierzo bosco hierro ejido niño corán'.split())
CON_DE = frozenset('niro gaulle vito sica quincey palma rey toro vinci beers bono'.split())
TRAMO_DE_TITULO = re.compile(r'([:.(\[/|¡!¿?«»"“”]| [-–—] )')
SIGNOS_DE_PALABRA = ',;)]…\'’*-–—'


def _tramo_con_enlaces_en_minuscula(tramo):
    palabras = tramo.strip().split(' ')
    nucleo = [p.strip(SIGNOS_DE_PALABRA) for p in palabras]
    dentro = range(1, len(palabras) - 1)  # ni la primera ni la última: «Generación Y», «Plan B»
    plenas = [n for n in nucleo if n[:1].isalpha() and n.lower() not in ENLACES | ARTICULOS]
    if not plenas or not all(n[:1].isupper() for n in plenas if len(n) > 3):
        return tramo  # no es de estilo inglés: «El joven que soñaba con ser El Cid Campeador»
    if sum(len(n) > 1 and n.isupper() for n in plenas) * 2 >= len(plenas):
        return tramo  # gritado: lo resuelve is_shouting, y «LUA Y KAEL» se queda como está
    if not any(nucleo[i].istitle() and nucleo[i].lower() in ENLACES for i in dentro):
        return tramo
    for i in dentro:
        n, sigue = nucleo[i], nucleo[i + 1].lower()
        if n != palabras[i] or not n.istitle():
            continue
        baja = n.lower()
        if (baja in ENLACES and not (baja in {'de', 'del'} and sigue in CON_DE)) or (
                baja in ARTICULOS and sigue not in CON_ARTICULO):
            palabras[i] = baja
    return tramo.replace(tramo.strip(), ' '.join(palabras))


def enlaces_en_minuscula(titulo):
    """El título con «de», «y», «la»… en minúscula dentro de cada tramo escrito Con Cada Palabra En Mayúscula. Idempotente."""
    if not isinstance(titulo, str):
        return titulo
    trozos = TRAMO_DE_TITULO.split(titulo)
    return ''.join(t if i % 2 else _tramo_con_enlaces_en_minuscula(t) for i, t in enumerate(trozos))


def tidy_title(title, proper=None):
    """Título entero (o casi) en mayúsculas → mayúscula inicial (norma del español), con los nombres propios
    que el catálogo ya conoce y los numerales romanos; el artículo pospuesto de catálogo («MUNDO, EL») vuelve
    delante."""
    proper = proper or {}
    names = getattr(proper, 'names', set())
    title = fix_mojibake(title).lstrip(' .,;:')  # un punto delante no es parte del título: la tarjeta lo recorta
    title = OPEN_TAIL.sub('', SELLER_NOTE.sub('', SELLER_MARKS.sub('', title)).rstrip()).rstrip() or title
    title = sin_campana_en_titulo(sin_traduccion_inglesa(sin_etiqueta_de_edicion(title)))
    entero = is_shouting(title)
    cabecera = 0 if entero else cabecera_gritada(title)
    if cabecera:
        title, entero, cola = title[:cabecera], True, title[cabecera:]
    else:
        cola = ''
    if entero or grita_al_inicio(title):
        words = []
        parts = title.split(' ')
        cores = [re.sub(r'^\W+|\W+$', '', w) for w in parts]
        en_racha = True  # solo si no grita entero: se baja la racha inicial y el resto se respeta («TERFs»)

        def known(i):
            return 0 <= i < len(cores) and cores[i] and key(cores[i]) in proper

        def vecino(i, paso):  # «MARÍA Y ELENA»: la conjunción no separa dos nombres
            return known(i + paso * (2 if 0 <= i + paso < len(cores) and cores[i + paso] in {'Y', 'E'} else 1))

        for i, (word, core) in enumerate(zip(parts, cores)):
            if not entero and core and not (core.isupper() or is_shouted(core)):
                en_racha = False
            if not entero and (not en_racha or (i and core and not core.isupper())):
                words.append(word)
            elif not (core.isupper() or is_shouted(core)):
                words.append(word)  # lo que ya viene en minúscula o mixto se respeta: «Vol.», «Nº», «(Andalucía)»
            elif core and ROMAN.match(core) and len(core) <= 4 and core.lower() not in {'mi', 'di', 'li', 'ci'}:
                words.append(word)
            elif len(core) == 2 and core.isalpha() and core.lower() not in SHORT_WORDS:
                words.append(word)  # sigla: IA, UE, TV
            elif known(i) and (key(core) not in names or vecino(i, -1) or vecino(i, 1)):
                form = proper[key(core)]
                if form.lower() != core.lower():
                    form = core[:1] + core[1:].lower()  # las tildes de la fuente: «AGUSTÍN», no «Agustin»
                words.append(word.replace(core, form))
            else:
                words.append(word.lower())
        title = SENTENCE_START.sub(lambda m: m.group(1) + m.group(2).upper(), ' '.join(words)) + cola
    moved = ARTICLE_AT_END.match(title)
    if moved:
        rest = moved.group(1)
        if key(rest.split(' ')[0]) not in proper:
            rest = rest[:1].lower() + rest[1:]
        title = moved.group(2).capitalize() + ' ' + rest
    title = articulo_delante(cortas_sin_grito(title), proper)
    title = PUNTO_PEGADO.sub('. ', SIGLA_DC.sub('DC', title))
    title = enlaces_en_minuscula(mayuscula_tras_punto(SUBTITULO_NULO.sub('', title).rstrip() or title))
    return LOWER_START.sub(lambda m: m.group(1).upper(), title)


def articulo_delante(titulo, proper=()):
    """«Hobbit, el. Edición…» → «El hobbit. Edición…»; igual si el artículo no va pospuesto. La inicial baja salvo que
    el título lleve Cada Palabra En Mayúscula, abra con sigla («FE») o con un nombre propio conocido."""
    m = ARTICULO_POSPUESTO.match(titulo) if isinstance(titulo, str) else None
    if not m:
        return titulo
    cabeza = m.group(1)
    primera, *otras = cabeza.split(' ')
    largas = [p for p in otras if len(p) > 3]
    de_titulo = largas and sum(p[:1].isupper() for p in largas) * 2 > len(largas)
    if not (de_titulo or (len(primera) > 1 and primera.isupper()) or key(primera) in proper):
        cabeza = cabeza[:1].lower() + cabeza[1:]
    return f'{m.group(2).capitalize()} {cabeza}{titulo[m.end():]}'


# Minúscula tras el punto que cierra una frase del título (19/12/2026, ~30 fichas publicadas): «Dc premiere. amanecer
# de dc. titanes 04», «Solo. pisar sin levantar polvo». La fuente las trae ya en minúscula, así que la mayúscula tras
# punto de los títulos gritados (SENTENCE_START) no las veía. Solo tras una palabra de 3+ letras que no sea abreviatura
# («vol.», «ediz.», «núm.»; «ed.» y «vs.» ya quedan fuera por cortas) o de 2+ cifras («titanes 04. resentimientos»),
# y ante otra de 2+ letras en minúscula.
ABREVIATURAS = frozenset('vol vols ediz núm num cap caps pág pag págs pags trad ilus ilustr coord coords aprox etc dir '
                         'col ref sra srta ver vid fig figs art arts ant lib tom tomo cía cia'.split())
TRAS_PUNTO = re.compile(r'(?<!\w)(\d{2,}|[^\W\d_]{3,}|DC)\. ([a-záéíóúñü])(?=[a-záéíóúñü])')


# «Dc premiere. Amanecer de dc. titanes»: la editorial es DC (26/12/2026, 23 publicados; ningún «dc» era otra cosa). Tras un
# número o un siglo puede ser «después de Cristo» y se deja.
SIGLA_DC = re.compile(r'(?<![\w.])(?<!\d )(?<![IVXLC] )[Dd]c(?![\w])')
# «Marvel premiere.el asombroso spiderman 06.lengua muerta»: falta el espacio tras el punto.
PUNTO_PEGADO = re.compile(r'(?:(?<=[^\W\d_]{4})\.(?=(?:el|la|los|las|un|una)\s)|(?<=\s\d\d)\.(?=[^\W\d_]{4}))')


def mayuscula_tras_punto(titulo):
    """El título con mayúscula tras cada punto que cierra frase; igual si no hay ninguno que corregir."""
    if not isinstance(titulo, str):
        return titulo
    previo = None
    while previo != titulo:  # «elseworlds. jsa. la»: la primera coincidencia se come la palabra de la segunda
        previo, titulo = titulo, TRAS_PUNTO.sub(lambda m: m.group(0) if m.group(1).casefold() in ABREVIATURAS
                                                else f'{m.group(1)}. {m.group(2).upper()}', titulo)
    return titulo


# La fuente a veces trae el subtítulo vacío como el texto «null»: «Sin Prestar Atención: null» (15/12/2026).
SUBTITULO_NULO = re.compile(r'\s*:\s*(?:null|none|undefined|nan)\s*$', re.I)


def etiqueta_paginas(n):
    """«1 página», «480 páginas»: el recuento de la ficha concuerda en número."""
    return f'{n} página' if str(n) == '1' else f'{n} páginas'


# Detector del contrato test_titulo_dos_puntos y de la regla `dos_puntos` de reparar_en_origen (misma expresión).
ANTES_DE_DOS_PUNTOS = re.compile(r"(?<=[^\W\d_])\s+:(?=[^\s):])")


# Editorial o colección que la fuente pegó al final del título entre paréntesis: «Sangre roja y poder azul: (El reinado de
# Alfonso XIII, 1902-1931) (INCIPIT EDITORES)». No es del título: la ficha ya dice la editorial, y buscar el Kindle o el
# audiolibro en Amazon con ella no casa (14/12). 1631 libros publicados lo traían.
GRUPO_FINAL = re.compile(r'\s*\(([^()]{2,60})\)\s*$')
PALABRAS_DE_SELLO = frozenset({'editorial', 'editores', 'editor', 'ediciones', 'edicion', 'libros', 'grupo', 'serie', 'coleccion',
                               'de', 'del', 'la', 'el', 'los', 'las', 'y', 'e', 'publishing', 'books', 'press'})


def _nucleo_de_sello(texto):
    return {w for w in key(texto).split() if w not in PALABRAS_DE_SELLO and len(w) >= 3}


def editorial_al_final(titulo, editorial):
    """El paréntesis final del título si nombra la editorial del libro (o su colección: «Salamandra Miradas»); None si no.
    Cuenta cuando las palabras propias de uno están dentro de las del otro («SUMA» / «Suma de Letras»)."""
    if not isinstance(titulo, str) or not isinstance(editorial, str):
        return None
    hallado = GRUPO_FINAL.search(titulo)
    if not hallado or not titulo[:hallado.start()].strip(' :.'):
        return None
    grupo, sello = _nucleo_de_sello(hallado.group(1)), _nucleo_de_sello(editorial)
    if grupo and sello and (grupo <= sello or sello <= grupo):
        return hallado.group(1)
    return None


def sin_editorial_en_titulo(titulo, editorial):
    """El título sin los paréntesis finales que son la editorial; sin los dos puntos que quedan delante de otro paréntesis."""
    while editorial_al_final(titulo, editorial):
        titulo = GRUPO_FINAL.sub('', titulo)
    return re.sub(r'\s*:\s*(?=\()', ' ', titulo).strip()


# Etiqueta de idioma o de formato que la tienda pega al título (19/12/2026, 84 fichas publicadas): «Supernova (Spanish
# Edition)», «Games (edición en español): Tu próxima adicción», «Ocio con dignidad (Bolsillo)», «El inversor inteligente
# (Edición tapa dura)». No es del título: el catálogo entero está en español y el formato va en los botones de compra;
# en medio del título además la ficha no la recorta (display_title solo quita grupos finales) y la búsqueda del Kindle
# o del audiolibro no casa. Las variantes de edición que sí distinguen un libro («edición limitada», «edición
# ilustrada», «cantos tintados») se respetan. Un detector, dos usos: tidy_title al entrar y el reparador de entrada.
ETIQUETA_EDICION = re.compile(
    r'\s*\((?:edici[oó]n en (?:español|castellano)|(?:spanish|español) edition|versi[oó]n (?:en )?(?:español|castellano)'
    r'|(?:ed(?:ici[oó]n|\.)\s*)?(?:en )?tapa (?:blanda|dura)|(?:edici[oó]n )?(?:de )?bolsillo|r[uú]stica'
    # «Permafrost (traducción en lengua española)» (23/12, 3 fichas): en un catálogo en español no distingue obra.
    r'|traducci[oó]n (?:en|a la) lengua (?:española|castellana))\s?\)'
    # Entre corchetes (02/01/2027, 44 fichas): «Armada (Nova) [Idioma Inglés]», «Arrugas [Español]», «[ versión en
    # español]», «[Spanish]». El idioma que dice ni siquiera es el del libro. El h1 ya lo quitaba al mostrarse, pero el
    # <title> volvía al original cuando otra edición se llamaba igual.
    r'|\s*\[\s*(?:idioma\s+\w+|(?:(?:versi[oó]n|edici[oó]n) en\s+)?(?:español|castellano)|spanish(?: edition)?'
    r'|(?:edici[oó]n )?(?:en )?(?:tapa (?:blanda|dura)(?: con solapas?)?|cartoné|r[uú]stica|bolsillo))\s*\]'
    # Formato suelto, sin paréntesis, como segmento propio que cierra el título o va antes de «(», «:» o «/» (22/12,
    # 30 fichas): «Gilead- rústica (Narrativa)», «Manifestar - Tapa Blanda: 7 pasos…», «Bikinis creativos. Edición tapa
    # blanda: …», «…del Dr. Carabba: Edición en tapa blanda», «La bomba ED. Rustica: 1». Solo el formato pelado: «edición
    # especial en tapa dura», «edición de bolsillo con cantos decorados» o «Mi libro de tapa blanda» siguen.
    r'|\s*[-–]\s*(?:r[uú]stica|tapa (?:blanda|dura))(?=\s*(?:$|[(:/]))'
    r'|\s*[-–.,:]?\s*\bed(?:ici[oó]n\b|\.)\s*(?:en\s+)?(?:tapa (?:blanda|dura)|r[uú]stica)(?=\s*(?:$|[(:/]))'
    r'|\s*:\s*(?:libro|edici[oó]n) de bolsillo\s*$'
    # «, Tapa dura,» como un dato más de una lista de características (Biblias de estudio).
    r'|,\s*tapa (?:blanda|dura)(?=\s*,)'
    # «Spanish Edition» suelta, fuera de su paréntesis propio (19/12, 7 fichas): «Labyrinths Borne: Spanish Edition»,
    # «Atlas de mitos (Myth Atlas - Spanish Edition)», «The Pairing (Menú para dos) Spanish Edition: Algunas cosas…».
    # En inglés nunca es parte de un título en español.
    r'|\s*[-–,:]?\s*\bspanish edition\b'
    # «Edición/versión en español» sin paréntesis, tras un separador y cerrando el título o antes de «(»/«:» (19/12,
    # 3 fichas): «Red Room (Novela gráfica) - Edición en Español», «…(Autoayuda y superación), versión en español»,
    # «School Bus Graveyard 1: Edición en español (Random Cómics)». Sin separador o seguida de texto se respeta.
    # 23/12: también tras « | » y en adjetivo, «Los diarios de la boticaria 13 | Edición española». Solo cerrando el
    # título o antes de «(»/«:»: «Sapiens - Edición estuche…» o «edición española de lujo» siguen.
    r'|\s*[-–,:|]\s*(?:edici[oó]n|versi[oó]n) (?:en (?:español|castellano)|española|castellana)(?=\s*(?:$|\(|:))', re.I)


def etiqueta_de_edicion(titulo):
    """La etiqueta de idioma o formato («(Spanish Edition)», «(Tapa dura)») que lleva el título, o None."""
    hallado = ETIQUETA_EDICION.search(titulo) if isinstance(titulo, str) else None
    return hallado.group(0).strip() if hallado else None


def sin_etiqueta_de_edicion(titulo):
    """El título sin las etiquetas de idioma o formato; si quedara vacío, el original."""
    if not isinstance(titulo, str):
        return titulo
    limpio = re.sub(r' {2,}', ' ', ETIQUETA_EDICION.sub('', titulo)).strip()
    if limpio != titulo:
        limpio = limpio.rstrip(' :')  # «…Letra grande: [edición cartoné]»
    return limpio if limpio.strip(' :.') else titulo


# Traducción inglesa del título tras una barra (24/12/2026, ~800 fichas publicadas, sobre todo sellos de Penguin Random
# House en América): «El Erotismo / Erotism», «El hijo de Neptuno / The Son of Neptune: 2 (Los héroes del Olimpo / The
# Heroes of Olympus)», «El Lightstick Mágico / The Magic Lightstick: ¡Una aventura…». No es del título: el h1, el <title>,
# el slug y la búsqueda del Kindle o del audiolibro arrastran el inglés. Se prefiere precisión a cobertura: el segmento
# tras « / » (hasta «/», «(», «)», «:» o el final) se quita solo si es ASCII, no lleva ninguna palabra vacía española y sí
# una inglesa o un sufijo inglés, y lo de delante suena a español. Packs y estuches («No-cosas / Infocracia») siguen.
# Un detector, dos usos: tidy_title al entrar y el reparador de entrada (reparar_en_origen.traduccion_inglesa).
VACIAS_ES = frozenset('de la el los las y en del un una para con por que sin su sus al lo o e mi tu como es se'.split())
VACIAS_EN = frozenset('the of and to for with how we is are my your our from on that what why who when it you be this all '
                      'can does an at by about into get going make will was were has have its his her their they she us '
                      'i do not edition novel memoir book books stories story'.split())
SUFIJO_EN = re.compile(r'[a-z]{3,}(?:ing|tions?|ness|ship|ful|less|ism)$')
TRADUCCION = re.compile(r' / ([^/():]+?)(?=\s*(?:$|[/():]))')
EMPIEZA_LOTE = re.compile(r'^\s*(?:pack|estuche|lote|caja|colecci[oó]n|set|serie)\b', re.I)


def _palabras(texto):
    return re.findall(r"[^\W\d_]+(?:'[a-z]+)?", texto.lower())


def _suena_ingles(texto):
    if not texto.isascii():
        return False
    palabras = _palabras(texto)
    if not palabras or any(p in VACIAS_ES for p in palabras):
        return False
    return any(p in VACIAS_EN for p in palabras) or any(SUFIJO_EN.match(p) for p in palabras)


def _suena_espanol(texto):
    palabras = _palabras(texto)
    return bool(palabras) and (not texto.isascii() or any(p in VACIAS_ES for p in palabras))


# Lo que sigue a la traducción: un subtítulo tras «:» (con sus paréntesis: «Tales of a Woman in (Nearly) Perpetual
# Crisis», pero no si acaba en un paréntesis, que se mira aparte: «(Vintage Espanol)» es la colección; o hasta el primer
# «(» si así no suena inglés) o un paréntesis.
SUBTITULOS_PEGADOS = (re.compile(r'\s*:\s*([^/:]*?[^/:)\s])(?=\s*(?:$|[/:]))'), re.compile(r'\s*:\s*([^/():]+?)(?=\s*(?:$|[/(:]))'),
                      re.compile(r'\s*\(([^()]+)\)'))


def _traducciones(titulo):
    """Tramos (inicio, fin) de cada traducción inglesa tras barra, con su subtítulo o paréntesis inglés pegados."""
    if not isinstance(titulo, str) or EMPIEZA_LOTE.match(titulo):
        return []
    tramos = []
    for m in TRADUCCION.finditer(titulo):
        delante = re.sub(r'\s*\([^()]*\)\s*$', '', titulo[:m.start()])  # «Los Huérfanos (Novela Negra) / The…»
        delante = re.split(r'[/():]', delante)[-1]
        if not (_suena_ingles(m.group(1)) and _suena_espanol(delante)):
            continue
        fin = m.end()
        while True:  # «/ A Country for All: An Immigrant Manifesto», «/ The Orphans (Noir)»: el inglés que sigue va con él
            pegados = (p.match(titulo, fin) for p in SUBTITULOS_PEGADOS)
            pegado = next((p for p in pegados if p and _suena_ingles(p.group(1))), None)
            if not pegado:
                break
            fin = pegado.end()
        tramos.append((m.start(), fin))
    return tramos


def traduccion_inglesa(titulo):
    """El primer segmento « / …» que es la traducción inglesa del título, o None."""
    tramos = _traducciones(titulo)
    return titulo[tramos[0][0]:tramos[0][1]].strip() if tramos else None


def sin_traduccion_inglesa(titulo):
    """El título sin las traducciones inglesas tras barra; si quedara vacío, el original."""
    limpio = titulo
    while tramos := _traducciones(limpio):  # «… / Tranquility by Tuesday: … / 9 Ways to…»: la segunda se ve tras quitar la primera
        for inicio, fin in reversed(tramos):
            limpio = limpio[:inicio] + limpio[fin:]
        limpio = re.sub(r' {2,}', ' ', limpio).strip()
    return limpio if isinstance(limpio, str) and limpio.strip(' :.') else titulo


# Campaña de tienda y palabra repetida en el título (24/12/2026, 72 fichas de Planeta y sus sellos): «Cómo ser un
# estoico: Edición limitada a precio especial (Colección Especial)». «a precio especial» es la campaña, no la edición:
# queda «: Edición limitada», que sigue distinguiendo la ficha de la edición normal de la misma obra. «Contiene:
# contiene: …» (la fuente repite la etiqueta del pack) queda en un solo «Contiene:». Un detector, dos usos: tidy_title
# al entrar y el reparador de entrada (reparar_en_origen.campana_en_titulo). La dirección (slug) no cambia.
# 02/01/2027: lo mismo con «Black Friday» (21 fichas): «La Ciudad de las Bestias (Black Friday) (Memorias… 1)» pierde el
# paréntesis y «Gomorra (edición limitada · Black Friday): …» queda en «(edición limitada)». «(Campaña | Black Friday)»
# al final no se toca: ya no se enseña (display_title) y el dato lo conserva como señal.
CAMPANA_PRECIO = re.compile(r'(?<=edici[oó]n limitada) a precio especial\b|(?<=limitada)\s*[·|–-]?\s*black\s?friday\b'
                            r'|\s*\(\s*(?:(?:campaña|edici[oó]n)\s+)?black\s?friday\s*\)', re.I)
CONTIENE_REPETIDO = re.compile(r'\b(contiene)(\s*:\s*contiene\b)+', re.I)


def campana_en_titulo(titulo):
    """El fragmento de campaña o la palabra repetida que lleva el título, o None."""
    if not isinstance(titulo, str):
        return None
    hallado = CAMPANA_PRECIO.search(titulo) or CONTIENE_REPETIDO.search(titulo)
    return hallado.group(0).strip() if hallado else None


def sin_campana_en_titulo(titulo):
    """El título sin «a precio especial» tras «Edición limitada» y con un solo «contiene»."""
    if not isinstance(titulo, str):
        return titulo
    return CONTIENE_REPETIDO.sub(r'\1', CAMPANA_PRECIO.sub('', titulo))


# Valores vacíos o errores de hoja de cálculo que la fuente vuelca como texto (15/12/2026, 5 fichas publicadas):
# «Sin Prestar Atención: null», «Seguros de responsabilidad Civil: #¡REF! (Estudios…)», autora «Bach NULL». No son del
# título ni del autor: un lector ve «null» en el h1, en el <title> y en el nombre del autor. Un detector, dos usos: el
# contrato (tests/test_basura_fuente_smoke.py) y el reparador de entrada (reparar_en_origen.basura_fuente).
ERROR_DE_HOJA = re.compile(r'\s*:?\s*#\s*[¡?�]?\s*(?:REF|N/A|VALUE|NAME|DIV/0|NUM|NULL)\s*[!?]?')
VALOR_NULO_FINAL = re.compile(r'\s*:\s*(?:null|NULL|undefined|NaN)\s*$')
AUTOR_NULO_FINAL = re.compile(r'(?<=\S)\s+(?:null|NULL|undefined|NaN)\s*$')
# Etiquetas internas de la editorial o de la tienda que un lector ve en el h1 (25/12/2026, auditoría de datos: 59
# «(Nuevo pvp)», 2 «(Nuevo isbn)» y 11 títulos acabados en « - 9788490660690»). «(Nueva edición)» sí es de la obra.
# Solo la usa el reparador de entrada, NO el contrato de datos: con 72 fichas ya publicadas, un contrato nuevo pondría
# main en rojo y pararía la carga, que es quien las repara.
ETIQUETA_DE_TIENDA = re.compile(r'\s*\(\s*nuevo\s+(?:pvp|isbn)\s*\)|\s+[-–]\s*97[89]\d{10}\s*$', re.I)


def basura_de_fuente(texto, autor=False):
    """El fragmento basura de la fuente («: null», «#¡REF!», « NULL» tras un autor) o None. Solo el valor nulo FINAL
    cuenta: «Todo o nada» o un título que contiene «null» en medio no se tocan."""
    if not isinstance(texto, str):
        return None
    hallado = (AUTOR_NULO_FINAL if autor else VALOR_NULO_FINAL).search(texto) or (None if autor else ERROR_DE_HOJA.search(texto))
    return hallado.group(0).strip() if hallado else None


def sin_basura_de_fuente(texto, autor=False):
    """El texto sin el fragmento basura; si quedara vacío, el original (nunca se deja un título o autor en blanco)."""
    if not basura_de_fuente(texto, autor):
        return texto
    limpio = (AUTOR_NULO_FINAL if autor else VALOR_NULO_FINAL).sub('', texto)
    if not autor:
        limpio = ERROR_DE_HOJA.sub('', limpio)
    limpio = re.sub(r'\s{2,}', ' ', limpio).strip(' :')
    return limpio or texto


def etiqueta_de_tienda(titulo):
    """La etiqueta de editorial/tienda («(Nuevo pvp)», « - 978…») que lleva el título, o None."""
    hallado = ETIQUETA_DE_TIENDA.search(titulo) if isinstance(titulo, str) else None
    return hallado.group(0).strip() if hallado else None


def sin_etiqueta_de_tienda(titulo):
    """El título sin la etiqueta; si quedara vacío, el original."""
    if not etiqueta_de_tienda(titulo):
        return titulo
    return re.sub(r'\s{2,}', ' ', ETIQUETA_DE_TIENDA.sub('', titulo)).strip() or titulo
