"""Signos que la fuente rompe al copiar un texto: comillas de Windows, frases pegadas, espacios convertidos en «á» y tildes sueltas.

Medido el 28/12/2026 sobre 41.292 fichas: 105 textos con caracteres invisibles donde iban comillas o rayas, unos 1.250
con dos frases pegadas («los minerales.Los metales») y un puñado como «enáTambién esto pasaráádesatará». Las tres
clases (y la tilde suelta, medida aparte) se deshacen sin adivinar nada; un texto sano sale idéntico y una segunda pasada no cambia nada.

La cuarta, vista recorriendo la web ese mismo día: la letra con tilde se perdió y dejó un hueco («cat logo», «Colecci N»).
Solo se une cuando las dos mitades no son palabras y con una única letra dan una del vocabulario de las sinopsis.

La quinta, del 02/01/2027: la letra llegó convertida en otro signo («pa¡ses», «espa?ol»). Medido: 165 fichas, 34 en el título.

La sexta, del mismo día: letras leídas como japonés, marcas de maquetación y signos invisibles (19 fichas).
"""
import functools
import re
import unicodedata
from pathlib import Path

# Windows-1252 leído como Latin-1: «“» llega como U+0093, que no se ve. Los cinco bytes sin letra asignada se quitan.
CONTROLES = {n: bytes([n]).decode('cp1252', 'ignore') for n in range(0x80, 0xA0)}
# U+008A es «Š» solo dentro de una palabra; tras una letra y ante un espacio es la elipsis de otra tabla.
ELIPSIS = re.compile('(?<=[^\\W\\d_])\x8a(?=\\s|$)')

# Latin-1 leído como CP850: el espacio duro (0xA0) sale «á».
_MAYUSCULA = 'A-ZÁÉÍÓÚÑÜ'
_MINUSCULA = 'a-záéíóúñü'
ESPACIO_COMO_A = (
    (re.compile(f'(?<=[.!?»”])á+(?=[«“¡¿{_MAYUSCULA}])'), ' '),        # «Latinoamérica.áá«Cees»
    (re.compile(f'(?<=[{_MINUSCULA}])á(?=[{_MAYUSCULA}][{_MINUSCULA}]{{2}})'), ' '),  # «enáTambién»
    (re.compile(f'(?<=[{_MINUSCULA}]{{2}})áá(?=[{_MINUSCULA}]{{3}})(?!á)'), 'á '),   # «pasaráádesatará»
    (re.compile('(?<![^\\W\\d_])á{4,}(?![^\\W\\d_])'), ' '),            # una línea entera de relleno
)

# Dos frases pegadas. Con tres minúsculas delante y dos detrás quedan fuera siglas, iniciales y versiones («S.A.»,
# «J.R.R.», «v2.Beta»); direcciones web y nombres de dominio («Booking.Com») se saltan enteros. Tras el fin de frase basta
# una palabra corta entera («Madrid.De noche», «los otros.A lo largo»): 1.202 en el catálogo el 30/12. De una letra, solo
# las que son palabra: «Wolf.E» es un nombre.
PALABRA = re.compile(r'\S+')
PEGADAS = re.compile(f'(?:(?<=[{_MINUSCULA}]{{3}})|(?<=[{_MINUSCULA}][»”]))([.!?…:;,])(?=[¡¿«“]?[{_MAYUSCULA}][{_MINUSCULA}]{{2}})'
                     f'|(?<=[{_MINUSCULA}]{{3}})([.!?…])(?=[¡¿«“]?(?:[{_MAYUSCULA}][{_MINUSCULA}]|[AYO])(?!\\S))')
DIRECCION = re.compile(r'https?:|www\.|[@/#_]|\.(?:com|org|net|es|cat|info|exe)\b', re.I)


# La tecla de la tilde suelta («´», «`»), en vez de un apóstrofo («O´Keeffe», «d´urgència») o de la tilde de la vocal
# («evolucio´n», «ma`s»). Lo que no es claramente una de las dos («Ihya `ulum», «`discurso´», «p´racticas», y todo en
# mayúsculas tras más de una letra: «EVOLUCIO´N») se queda.
APOSTROFOS = (
    re.compile(rf'(\b[^\W\d_]|[{_MINUSCULA}])[´`](?=[{_MAYUSCULA}])'),  # O´Keeffe, O´KEEFFE, Ana´D
    re.compile(r'([^\W\d_])[´`](?=(?:re|ve|ll)\b)'),          # You´re, We´ve, He´ll
    re.compile(r'\b([DdLl])[´`](?=[^\W\d_])'),                # d´urgència, l´obispu
    re.compile(r'([^\W\d_])[´`](?=[ltd]\b)'),                 # Li´l, Vela´l
    re.compile(r'([b-df-hj-np-tv-z])[´`](?=s\b)'),            # audry´s, Benjamin´s
)
TILDES_EN_VOCAL = (
    re.compile(rf'(?<=[^\W\d_])([aeiou])´(?=[{_MINUSCULA}]{{2}}|[an]\b)'),       # ine´ditos, di´a, evolucio´n
    re.compile(r'\b((?:[Mm]|[Jj]am|[Aa]dem|[Dd]etr|[Aa]tr|[Qq]uiz)a)[´`](?=s\b)'),  # ma`s
)


def controles_de_windows(texto):
    if not any('\x80' <= c <= '\x9f' for c in texto):
        return texto
    return ELIPSIS.sub('…', texto).translate(CONTROLES)


def tildes_sueltas(texto):
    if '´' not in texto and '`' not in texto:
        return texto
    texto = unicodedata.normalize('NFC', texto)  # «Can\u0303o´n»: con la ñ en dos signos la vocal no se reconoce
    for patron in APOSTROFOS:
        texto = patron.sub(r"\1'", texto)
    for patron in TILDES_EN_VOCAL:
        texto = patron.sub('\\1\u0301', texto)
    return unicodedata.normalize('NFC', texto)


def _separar(m):
    palabra = m.group()
    return palabra if DIRECCION.search(palabra) else PEGADAS.sub(r'\g<0> ', palabra)


def frases_pegadas(texto):
    return PALABRA.sub(_separar, texto) if PEGADAS.search(texto) else texto


VOCABULARIO = Path(__file__).resolve().parents[1] / 'config' / 'vocabulario-sinopsis.txt'
MITADES = re.compile(r'(?<!\w)([^\W\d_]+) {1,3}([^\W\d_]+)(?!\w)')
LETRAS = re.compile(r'[^\W\d_]+')
# En un texto que ya ha demostrado estar roto, una consonante suelta también es una mitad: «m todos», «a n».
CONSONANTE = frozenset('bcdfghjklmnpqrstvwxz')


@functools.lru_cache(maxsize=1)
def _mitades():
    """(palabras, {(antes, después): palabra}) de cada palabra con tilde o eñe; las ambiguas («est n») no entran."""
    try:
        palabras = frozenset(VOCABULARIO.read_text(encoding='utf-8').split())
    except OSError:
        return frozenset(), {}
    uniones = {}
    for palabra in palabras:
        for i, letra in enumerate(palabra):
            if letra in 'áéíóúñü' and 0 < i < len(palabra) - 1:
                uniones.setdefault((palabra[:i], palabra[i + 1:]), set()).add(palabra)
    return palabras, {**{k: min(v) for k, v in uniones.items() if len(v) == 1}, ('m', 's'): 'más'}


def _hueco(antes, despues):
    """(palabra, segura) que forman las dos mitades, o None. La «a» suelta casi siempre es de verdad («gustar a», «campa a
    sus anchas»): nunca es segura."""
    palabras, uniones = _mitades()
    antes, despues = antes.lower(), despues.lower()
    palabra = uniones.get((antes, despues))
    if not palabra:
        return None
    if despues == 'a':
        return (palabra, False) if antes not in palabras else None
    if len(antes) + len(despues) >= 4 and (antes not in palabras or despues not in palabras):
        return palabra, True
    return (palabra, False) if {antes, despues} & CONSONANTE or (antes, despues) == ('a', 'os') else None


def letras_perdidas(texto):
    """Une «cat logo» → «catálogo». Lo dudoso («m s», «Poes a») solo se une si el texto tiene dos huecos seguros."""
    sueltas = LETRAS.findall(texto.lower())
    if _mitades()[1].keys().isdisjoint(zip(sueltas, sueltas[1:])):
        return texto  # casi todos: sin mirar par a par, que el catálogo entero son 180.000 textos
    seguros, desde = set(), 0
    while m := MITADES.search(texto, desde):
        hueco = _hueco(*m.groups())
        if hueco and hueco[1]:
            seguros.add(hueco[0])
        desde = m.start(2)
    if not seguros:
        return texto
    salida, desde = [], 0
    while m := MITADES.search(texto, desde):
        hueco = _hueco(*m.groups())
        if hueco and (hueco[1] or len(seguros) > 1):
            antes, letra = m[1], hueco[0][len(m[1])]
            gritan = antes.isupper() and m[2].isupper()
            letra = letra.upper() if gritan or antes.isupper() and len(antes) > 1 else letra
            salida += [texto[desde:m.start()], antes, letra, m[2] if gritan else m[2].lower()]
            desde = m.end()
        else:
            salida.append(texto[desde:m.start(2)])
            desde = m.start(2)
    return ''.join(salida) + texto[desde:]


# La quinta (02/01/2027): la letra con tilde llega convertida en otro signo. CP850 leído como Latin-1 («pa¡ses», «Misi¢n»),
# Mac («Nikol‡i») o, si la fuente no supo escribirla, un «?» («espa?ol», «ra?pido»). Cada signo tiene sus letras posibles y
# solo se cambia cuando una única de ellas da una palabra del vocabulario: «obra?siendo» o «D?Artagnan» se quedan.
LETRAS_DE_SIGNO = {'¡': 'í', '¢': 'ó', '£': 'ú', '¤': 'ñ', '¥': 'ñ', '¾': 'ó', '¸': 'í', '±': 'ñ', '¿': 'ñ', '‡': 'á',
                   '?': (*'áéíóúüñ', 'fi', 'fl'),  # también la ligadura: «cali?cativo», «re?exión»
                   '\xac': ('', 'fi', 'fl')}  # guion de final de renglón («des¬granan») o ligadura («cientí¬cos»)
CON_SIGNO = re.compile(r'[^\W\d_]+(?:[¡¢£¤¥¾¸±¿‡?\xac][^\W\d_]+)+')
MAX_SIGNOS = 3  # cada «?» multiplica por diez las formas: con más, la palabra se deja como está y no agota la memoria
SIGNO = re.compile('[¡¢£¤¥¾¸±¿‡?\xac]')
FINAL_EN_IA = re.compile(f'(?<=[{_MINUSCULA}]{{2}}[b-df-hj-np-tv-zñ])¡(?=(?:as?|an|amos|os?)\\b)')  # «cafeter¡a», «supon¡an»
GUION_BLANDO = re.compile(r'(?<=[^\W\d_])\xac(?=[^\W\d_])')
NUMERO = re.compile(r'\b([nN])\? ?(?=\d)')                     # «Spiderman n? 06»
# La tilde, la diéresis o la virgulilla que quedó detrás de su letra.
SUELTAS = {'a': 'á', 'e': 'é', 'i': 'í', 'o': 'ó', 'u': 'úü', 'n': 'ñ'}
ENTRE_MINUSCULAS = re.compile(f'(?<=[{_MINUSCULA}])[¡¢£¤¥¾¸±‡](?=[{_MINUSCULA}])')
# Lo que se ha visto roto y el vocabulario, hecho con sinopsis, no trae: nombres de las firmas y palabras poco frecuentes.
RARAS = frozenset('argüelles barragán garcía ibáñez maría nikolái olañeta ramírez rodríguez salmerón víctor afinidades anales animatrónicos '
                  'autoafirmación calificativo clasificarlas coscorrón definiciones desengaño emprenderán eólica epiléptica '
                  'escaparán especificidad férrea fósil huérfanos puertorriqueña sinvergüenza vergüenzas'.split())


def _palabra_con_signo(m, seguro=False):
    """La palabra con su letra, o la misma si no es seguro cuál es. `seguro`: el texto ya tiene otra rota y demostrada;
    entonces basta con que el signo esté entre minúsculas («hechicer¡a»), salvo «?» y «¿», que también separan frases."""
    rota = m.group()
    formas = {''} if len(SIGNO.findall(rota)) <= MAX_SIGNOS else set()
    i = 0
    while i < len(rota):
        c = rota[i]
        if c in LETRAS_DE_SIGNO:
            formas = {f + letra for f in formas for letra in LETRAS_DE_SIGNO[c]}
        elif c.lower() in SUELTAS and rota[i + 1:i + 2] == '?':
            # «ra?pido»: la tilde quedó detrás de su vocal; «Mu?oz»: la letra perdida es la siguiente.
            formas = {f + x for f in formas for x in (*SUELTAS[c.lower()], *(c.lower() + n for n in LETRAS_DE_SIGNO['?']))}
            i += 1
        else:
            formas = {f + c.lower() for f in formas}
        i += 1
    buenas = formas & (_mitades()[0] | RARAS)
    if len(buenas) != 1:
        return ENTRE_MINUSCULAS.sub(lambda s: LETRAS_DE_SIGNO[s[0]], rota) if seguro else rota
    buena = buenas.pop()
    if SIGNO.sub('', rota).isupper():
        return buena.upper()
    return buena.capitalize() if rota[0].isupper() else buena


# La sexta, del mismo día: la «Ñ» y la «ª» leídas como japonés de ancho medio («la UﾑA Rota», «5ｦed»), las marcas de
# maquetación de la editorial («libro-objeto [CA30.1]en») y los signos que no se ven. El que une dos emojis se queda.
ENE_JAPONESA = re.compile('[A-Za-zÀ-ÿ]+ﾑ[A-Za-zÀ-ÿ]*')
ORDINAL_JAPONES = re.compile(r'(?<=\d)ｦ')
MARCA = re.compile(r'(?: ?\[[A-Z]{1,3}\d+\.\d+\])+(?=([^\s.,;:!?)»”])?)')  # con decimal: «[B2]» y «[PS5]» son texto
INVISIBLE = re.compile('[\u200b\u200e\u200f\u202a-\u202e\u2060\ufeff]|\u200d(?![\u2600-\u27bf\U0001f000-\U0001faff])')


def _con_ene(m):
    palabra = m[0].replace('ﾑ', 'ñ')
    if m.string.replace('ﾑ', '').isupper():
        return palabra.upper()
    return palabra.capitalize() if palabra[0].isupper() else palabra.lower()


def restos_de_maquetacion(texto):
    texto = ORDINAL_JAPONES.sub('ª', ENE_JAPONESA.sub(_con_ene, INVISIBLE.sub('', texto)))
    return MARCA.sub(lambda m: ' ' if m[1] else '', texto)


def signos_por_letra(texto):
    texto = restos_de_maquetacion(texto)
    if not SIGNO.search(texto):
        return texto
    seguro = bool(ENTRE_MINUSCULAS.search(texto)) and any(_palabra_con_signo(m) != m[0] for m in CON_SIGNO.finditer(texto))
    texto = CON_SIGNO.sub(lambda m: _palabra_con_signo(m, seguro), texto)
    return NUMERO.sub(r'\1º ', GUION_BLANDO.sub('', FINAL_EN_IA.sub('í', texto)))


def reparar_signos(texto):
    """El texto con las seis clases deshechas."""
    texto = tildes_sueltas(controles_de_windows(texto))  # antes que la «á» de relleno: «pasara´ádesatará»
    if 'á' in texto:
        for patron, bien in ESPACIO_COMO_A:
            texto = patron.sub(bien, texto)
    return letras_perdidas(frases_pegadas(signos_por_letra(texto)))
