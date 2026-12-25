"""Normalización determinista de lo que la fuente trae «sucio»: se reescribe bien en el momento, no se bloquea.

23/11/2026: la carga se paraba (o el libro se apartaba un día entero) por cosas que se arreglan solas: un autor en
mayúsculas, un título en mojibake, un ISBN con guiones, una sinopsis con HTML o gritando, una URL http. Las reglas
estrictas se quedan como red de seguridad; esto corre ANTES de la cuarentena (REPAIRS) y solo apartará lo que de
verdad no tiene arreglo (sin título, sin autor, ISBN inválido, sin portada).

Cada función recibe el libro y devuelve cuántos campos cambió; todas son idempotentes. `normalizar(libros)` las pasa
todas. Se prueba con scripts/ensayo_carga.py (mutaciones por campo sobre libros reales).
"""
import html
import re
import unicodedata
from datetime import date

from reading_intake_core import clean_author, clean_title, strip_shouting
from reading_titles import enlaces_en_minuscula, fix_mojibake
from vocabulario_titulos import titulo_con_vocabulario  # noqa: E402

LIGADURAS = {0xFB00: 'ff', 0xFB01: 'fi', 0xFB02: 'fl', 0xFB03: 'ffi', 0xFB04: 'ffl', 0xFB05: 'st', 0xFB06: 'st'}
SCRIPT = re.compile(r'<(script|style)\b.*?</\1>', re.I | re.S)
DMY = re.compile(r'^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$')
TITULO_MAX = 190  # se acorta a esto cuando pasa de 200
DESCRIPCION_MAX = 1200
URL_CAMPOS = ('portada_fuente_url', 'fuente_bibliografica_url', 'sinopsis_fuente_url')


def _set(book, key, value):
    if book.get(key) != value:
        book[key] = value
        return 1
    return 0


INVISIBLES = dict.fromkeys([0x200B, 0x2060, 0xFEFF, 0x00AD, *range(0x202A, 0x202F), *range(0x2066, 0x206A)])
ENTIDAD = re.compile(r'&(?:#\d+|#x[0-9a-f]+|[a-z]+);', re.I)
# Lo que queda de un HTML mal limpiado («<>», «<» suelto) y los sustitutos sueltos de un UTF-8 roto (U+DC81):
# el 05/12 «. <>. Con el poder del �\udc81rbol» llegó a llms.txt y tumbó la carga entera.
ETIQUETA = re.compile(r'</?[A-Za-z!][^<>]*>|<\s*>')  # solo lo que parece etiqueta: «5 < 7 y 8 > 2» se queda
ANGULOS = str.maketrans({'<': '‹', '>': '›'})
SUSTITUTO = re.compile('[\ud800-\udfff]')


def texto_plano(value, parrafos=False):
    """Sin HTML, entidades ni espacios raros; NFC y ligaduras tipográficas a letras. Solo toca lo que lo necesita:
    un texto limpio sale idéntico (`parrafos` conserva los saltos de línea de las sinopsis)."""
    if '<' in value:
        value = html.unescape(ETIQUETA.sub(' ', SCRIPT.sub(' ', value)))
    elif ENTIDAD.search(value):
        value = html.unescape(value)
    if '<' in value or '>' in value:  # también lo que el unescape acaba de destapar («&lt;b&gt;»)
        value = ETIQUETA.sub(' ', value).translate(ANGULOS)
    value = SUSTITUTO.sub('', value)
    value = fix_mojibake(unicodedata.normalize('NFC', value.translate(LIGADURAS).translate(INVISIBLES)))
    if parrafos:
        return '\n'.join(clean_title(linea) for linea in value.split('\n')).strip('\n ')
    return clean_title(value)


def recortar(value, limite):
    """Corta en límite de frase o de palabra sin pasarse de `limite`."""
    if len(value) <= limite:
        return value
    cut = value[:limite - 1]
    frase = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
    if frase >= limite * 0.5:
        return cut[:frase + 1]
    return cut.rsplit(' ', 1)[0].rstrip(' ,;:-–—') + '…'


def normalizar_autores(book):
    autores = book.get('autores')
    if isinstance(autores, str):
        autores = [autores]
    if not isinstance(autores, list):
        return 0
    limpios = []
    for autor in autores:
        if not isinstance(autor, str):
            continue
        nombre = clean_author(texto_plano(autor))
        if nombre and nombre not in limpios:
            limpios.append(nombre)
    return _set(book, 'autores', limpios) if limpios else 0


# Amazon deja el subtítulo vacío como «Vol. 4: .», «tomo I:» o «Título: . (Colección)», y a veces un espacio antes de la
# coma o del punto final («La gotita , la esencia», «Las alas invisibles .»). Visto en 25 fichas el 16/12/2026.
# Sin regex de espacios opcionales alrededor de «:» (SonarCloud: backtracking): se recorre el texto una vez.
ESPACIO_ANTES_COMA = re.compile(r'(?<=\S)\s+(?=[,;](?:\s|$))')
COMA_DE = re.compile(r',\s+de\s')


def _sin_subtitulo_vacio(texto):
    """Quita «: .» delante de «(», «, de » o del final, y los «:» finales, con los espacios que los rodean."""
    trozos, i = [], 0
    while (j := texto.find(':', i)) >= 0:
        k = j + 1
        while k < len(texto) and texto[k].isspace():
            k += 1
        hasta = None
        if k == len(texto):
            hasta = k
        elif texto[k] == '.':
            tras = texto[k + 1:]
            if tras.lstrip()[:1] in ('', '(') or COMA_DE.match(tras):
                hasta = k + 1
        if hasta is None:
            trozos.append(texto[i:j + 1])
        else:
            trozos.append(texto[i:j].rstrip())
        i = j + 1 if hasta is None else hasta
    trozos.append(texto[i:])
    return ''.join(trozos)


def _sin_cola_suelta(texto):
    """«…de Argenton,» → «…de Argenton»; «Libro II -» → «Libro II». Un guion pegado cierra un inciso: «-Poemas-» queda."""
    fin = texto.rstrip()
    while fin and (fin[-1] in ',;' or (fin[-1] in '-–—' and fin[:-1] != fin[:-1].rstrip())):
        fin = fin[:-1].rstrip()
    return fin if sum(c.isalnum() for c in fin) >= 2 else texto


def sin_su_isbn(titulo, isbn):
    """El título sin el ISBN del propio libro, que la fuente pega al final («… (Divulgación) - 9788490660690») o en medio
    («Peregrinos de9788491657651 la esperanza», 25/12/2026). Otro número de 13 cifras no se toca."""
    if not isinstance(isbn, str) or len(isbn) != 13 or isbn not in titulo:
        return titulo
    antes, _, despues = titulo.partition(isbn)
    sin = f'{antes.rstrip()} {despues.lstrip()}'.strip().rstrip(' -–—:')
    return sin if sum(c.isalpha() for c in sin) >= 2 else titulo


def _sin_punto_suelto_final(texto):
    """«Las alas invisibles .» -> «Las alas invisibles»."""
    recortado = texto.rstrip()
    if not recortado.endswith('.'):
        return texto
    cuerpo = recortado[:-1]
    sin = cuerpo.rstrip()
    return sin if sin and sin != cuerpo else texto


NUMERO_PERDIDO = re.compile(r'\bn\? ?(?=\d)')  # «Hajime no Ippo n? 17»: la fuente perdió la «º» (24 fichas)
DOS_PUNTOS_REPETIDOS = re.compile(r':{2,}')  # «Errancias:: Prácticas artístico-pedagógicas» (25/12/2026, 14 fichas)


def signos_sueltos(texto):
    """Quita el subtítulo vacío, los «::», el espacio antes de «,» «;» o del punto final y la coma o el guion que quedan
    colgando al final. Idempotente."""
    texto = DOS_PUNTOS_REPETIDOS.sub(':', NUMERO_PERDIDO.sub('nº ', texto))
    texto = _sin_subtitulo_vacio(_sin_cola_suelta(texto))
    texto = ESPACIO_ANTES_COMA.sub('', texto)
    texto = _sin_cola_suelta(texto)
    return _sin_punto_suelto_final(texto).strip() or texto


# «Los reyes de españa», «Una promesa a okinawa» (25/12/2026, unas 45 fichas). Solo nombres sin otro sentido en minúscula:
# «china» (tinta china), «argentina», «cristo», «granada», «valencia» o «cuba» también son palabras corrientes.
NOMBRES_PROPIOS = re.compile(r'\b(?:españa|europa|américa|áfrica|egipto|rusia|francia|alemania|inglaterra|italia|japón|'
                             r'portugal|méxico|colombia|venezuela|madrid|barcelona|sevilla|londres|parís|okinawa|'
                             r'gijón|jesús|hitler|[Ff]lash gordon)\b')


def nombres_propios(texto):
    return NOMBRES_PROPIOS.sub(lambda m: m[0].title(), texto)


def normalizar_titulo(book):
    titulo = book.get('titulo')
    if not isinstance(titulo, str) or not titulo.strip():
        return 0
    limpio = sin_su_isbn(texto_plano(titulo), book.get('isbn13'))
    for _ in range(4):  # una regla puede habilitar otra (el nombre propio cambia el reparto de mayúsculas): hasta que no cambie
        previo = limpio
        limpio = enlaces_en_minuscula(nombres_propios(signos_sueltos(limpio)))
        if book.get('idioma') == 'es':
            limpio = titulo_con_vocabulario(limpio)  # tildes y nombres propios que la fuente pierde
        if limpio == previo:
            break
    if len(limpio) > 200:  # el contrato admite hasta 200
        # Primero se quita el subtítulo; si aun así no cabe, corte por palabra.
        principal = re.split(r'\s[:\-–—]\s|:\s', limpio, maxsplit=1)[0].strip()
        limpio = principal if 12 <= len(principal) <= TITULO_MAX else recortar(limpio, TITULO_MAX)
    breve = book.get('descripcion_breve')
    if limpio != titulo and isinstance(breve, str) and breve.startswith(titulo):  # la descripción abre con el título
        book['descripcion_breve'] = limpio + breve[len(titulo):]
    return _set(book, 'titulo', limpio)


def normalizar_isbn(book):
    isbn = book.get('isbn13')
    if isinstance(isbn, int):
        isbn = str(isbn)
    if not isinstance(isbn, str):
        return 0
    limpio = re.sub(r'[\s\-–]', '', isbn).upper()
    if re.fullmatch(r'\d{9}[\dX]', limpio) and isbn10_valido(limpio):  # ISBN-10 → ISBN-13 (prefijo 978)
        base = '978' + limpio[:9]
        limpio = base + str((10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(base)) % 10) % 10)
    return _set(book, 'isbn13', limpio) if re.fullmatch(r'\d{13}', limpio) else 0


def isbn10_valido(isbn):
    total = sum((10 - i) * (10 if c == 'X' else int(c)) for i, c in enumerate(isbn))
    return total % 11 == 0


def normalizar_fechas(book):
    cambios = 0
    for key in ('fecha_publicacion', 'fecha_verificacion', 'fecha_actualizacion', 'portada_fecha_revision'):
        valor = book.get(key)
        if isinstance(valor, int) and 19000101 <= valor <= 21001231:  # 20261123
            valor = f'{valor // 10000}-{valor // 100 % 100:02d}-{valor % 100:02d}'
            cambios += _set(book, key, valor)
        if isinstance(valor, str) and (m := DMY.match(valor.strip())):
            try:
                cambios += _set(book, key, date(int(m[3]), int(m[2]), int(m[1])).isoformat())
            except ValueError:
                pass  # fecha imposible (31/02): no se inventa, la cuarentena la aparta
    return cambios


def normalizar_urls(book):
    cambios = 0
    for key in URL_CAMPOS:
        valor = book.get(key)
        if isinstance(valor, str) and valor.startswith('http://'):
            cambios += _set(book, key, 'https://' + valor[len('http://'):])
    return cambios


# «La editorial la incluye en . Publicación…»: la frase de plantilla sin su dato (materia retirada o vacía).
FRASE_VACIA = re.compile(r' ?La editorial la incluye en\s*[.,;]+(?= |$)')
# La materia tal como la escribe la tienda no siempre cabe en la frase: «la incluye en para padres», «en a partir de 7
# años», «en filosofia» (25/12/2026, unos 130 libros). La clasificación lee las materias sin tildes: no cambia.
MATERIAS_FRASE = re.compile(r'(La editorial la incluye en )([^.]*)(\.)')
MATERIA_LEGIBLE = {
    'filosofia': 'filosofía', 'poesia': 'poesía', 'psicologia': 'psicología', 'fantasia': 'fantasía', 'economia': 'economía',
    'novela romantica': 'novela romántica', 'biografias y memorias': 'biografías y memorias', 'comic': 'cómic',
    'para padres': 'familia y crianza', 'business': 'economía y empresa', 'tiempo libre (juvenil)': 'tiempo libre, juvenil',
    'temáticas': '', 'romántica': 'novela romántica',
}
MATERIA_EDAD = re.compile(r'(?:a partir de|de \d+ a) \d+ años')


def materias_legibles(texto):
    def frase(m):
        partes = []
        for materia in m[2].split(', '):
            nueva = 'infantil' if MATERIA_EDAD.fullmatch(materia.strip()) else MATERIA_LEGIBLE.get(materia.strip(), materia)
            partes += [x for x in nueva.split(', ') if x and x not in partes]
        return m[1] + ', '.join(partes) + m[3]
    return MATERIAS_FRASE.sub(frase, texto)


UNA_PAGINAS = re.compile(r'(?<![\d.,])1 páginas')  # «Consta de 1 páginas»: el singular concuerda


# Restos de la fuente dentro de la sinopsis (25/12/2026): frases pegadas al perder el salto («la cooperación.Por
# suerte», ~200), negritas en asteriscos («***Primera edición…***», 19) y el «&» roto («rock‹(›&‹)›roll»).
# Tras el punto se exige palabra de tres letras a cada lado; «OrcinyPress.com», «S.A.» y las direcciones no casan.
FRASE_PEGADA = re.compile(r'(?<=[a-záéíóúüñ]{3})([.!?])(?=[¿¡]?[A-ZÁÉÍÓÚÑ][a-záéíóúüñ]{2})')
ASTERISCOS = re.compile(r'\*{2,}')
ET_ROTO = re.compile(r'‹\(›&‹\)›')


def restos_de_la_fuente(texto):
    texto = ASTERISCOS.sub('', ET_ROTO.sub('&', texto))
    trozos = re.split(r'(\s+)', texto)
    return ''.join(x if '@' in x or '/' in x or x.startswith('www.') else FRASE_PEGADA.sub(r'\1 ', x)
                   for x in trozos).strip()


def normalizar_sinopsis(book):
    cambios = 0
    for key, limite in (('descripcion_breve', DESCRIPCION_MAX), ('sinopsis_breve', 700), ('sinopsis_completa', 4500)):
        valor = book.get(key)
        if isinstance(valor, str):
            limpio = texto_plano(valor, parrafos=True)
            letras = [c for c in limpio if c.isalpha()]
            if letras and sum(c.isupper() for c in letras) / len(letras) > 0.6:  # gritada entera: solo entonces
                limpio = strip_shouting(limpio)
            if key != 'descripcion_breve':  # la descripción repite el título tal cual
                limpio = texto_plano(restos_de_la_fuente(limpio), parrafos=True)
            limpio = FRASE_VACIA.sub('', materias_legibles(limpio) if key == 'descripcion_breve' else limpio)
            if key == 'descripcion_breve':  # empieza por el título, con sus mismos signos sueltos
                limpio = signos_sueltos(limpio)
            limpio = UNA_PAGINAS.sub('1 página', recortar(limpio, limite))
            cambios += _set(book, key, limpio)
    return cambios


# «Consta de 1 página»: Amazon da 1 o 2 «páginas» a estuches, tarots, bolsas, juegos y packs (25/12/2026, 28 fichas
# publicadas con 1-2). Un libro no tiene 1 página: el dato no es de la edición y se retira (con la frase que lo repite).
PAGINAS_MINIMAS = 3
CONSTA_DE_PAGINAS = re.compile(r' ?Consta de \d+ páginas?\.?')


def normalizar_paginas(book):
    paginas = book.get('numero_paginas')
    if not isinstance(paginas, int) or isinstance(paginas, bool) or paginas >= PAGINAS_MINIMAS:
        return 0
    del book['numero_paginas']
    for key in ('descripcion_breve', 'sinopsis_breve'):
        if isinstance(book.get(key), str):
            book[key] = CONSTA_DE_PAGINAS.sub('', book[key])
    return 1


# Revisión lectora 15/01-28/02/2027 (25/12/2026): clases vistas en la ficha pública, contadas en el catálogo entero.
# Razón social al final del sello: «Editorial Planeta Mexicana S.a. de C.v.» (57), «Ediciones Universidad de Navarra,
# S.a.» (56), «Mirach, S.l.», «Rapitbook SL» (~128 fichas). El lector ve el sello, no la sociedad. Solo al final:
# «Ra-ma S.a. Editorial…» o «…, S.a. Sello: Iki» no se tocan.
RAZON_SOCIAL = re.compile(r'(?:,\s*|\s+)(?:(?i:S\.\s?[AL]\.(?:\s?[ULC]\.|L\.)?(?:\s*de\s+C\.\s?V\.)?)|SLU?|SAU?)\s*,?$')
# «Vintage Espanol», «Harpercollins Espanol» (45): la eñe perdida en el sello.
ESPANOL_SIN_ENYE = re.compile(r'\bEspanol\b')
# Jerga de distribuidor en la edición: «Tapa dura sin s/cub. (cartoné)» (98), y en la ficha «con s/cub.. Consta».
SOBRECUBIERTA = re.compile(r'\bs/cub\.', re.I)
# Plantilla «…, de Ana María Hoyos V.. Edición de…»: el punto del nombre más el de la frase (~150 fichas).
PUNTO_DOBLE_PLANTILLA = re.compile(r'(?<!\.)\.\.(?= (?:Edición|Consta|La editorial|Publicación) )')
# Sinopsis breve que acaba la frase y luego añade «…»: «Cinco facciones. Cinco futuros.…» (~280 fichas).
ELIPSIS_TRAS_FRASE = re.compile(r'(?<=[.!?])…$')
# Conjunción en mayúscula dentro de un nombre: «Cayetano Vidal Y Valenciano», «Mikecrack El Trollino Y Timba Vk» (56).
Y_EN_NOMBRE = re.compile(r'(?<=[^\W\d_]) Y (?=[A-ZÁÉÍÓÚÑ])')


def sello_limpio(editorial):
    """Sello sin razón social final ni «Espanol». Idempotente."""
    limpio = ESPANOL_SIN_ENYE.sub('Español', editorial.strip())
    sin_razon = RAZON_SOCIAL.sub('', limpio).rstrip(' ,')
    return sin_razon if sum(c.isalpha() for c in sin_razon) >= 2 else limpio


def normalizar_editorial(book):
    """El sello limpio también donde la ficha lo repite («Tapa blanda · Sello», «Edición de Sello en…»)."""
    editorial = book.get('editorial')
    if not isinstance(editorial, str) or not editorial.strip():
        return 0
    if editorial == 'Editorial' and str((book.get('autores') or [''])[0]).startswith('Lefebvre'):
        # Amazon da «Editorial» como sello de los Memento (68 fichas, 25/12/2026); la casa solo sale como autora.
        for key, viejo, nuevo in (('edicion', '· Editorial', '· Lefebvre'),
                                  ('descripcion_breve', 'Edición de Editorial ', 'Edición de Lefebvre ')):
            if isinstance(book.get(key), str):
                book[key] = book[key].replace(viejo, nuevo)
        return _set(book, 'editorial', 'Lefebvre')
    limpio = sello_limpio(editorial)
    if limpio == editorial:
        return 0
    for key in ('edicion', 'descripcion_breve'):
        if isinstance(book.get(key), str):
            book[key] = book[key].replace(editorial, limpio)
    return _set(book, 'editorial', limpio)


def normalizar_textos_de_ficha(book):
    """«s/cub.» → «sobrecubierta», «V.. Edición» → «V. Edición», «futuros.…» → «futuros.», «Vidal Y Valenciano» →
    «Vidal y Valenciano» (también en la ficha, que repite el nombre). Idempotente."""
    cambios = 0
    for key in ('edicion', 'descripcion_breve'):
        valor = book.get(key)
        if isinstance(valor, str):
            limpio = SOBRECUBIERTA.sub('sobrecubierta', valor)
            if key == 'descripcion_breve':
                limpio = PUNTO_DOBLE_PLANTILLA.sub('.', limpio)
            cambios += _set(book, key, limpio)
    if isinstance(book.get('sinopsis_breve'), str):
        cambios += _set(book, 'sinopsis_breve', ELIPSIS_TRAS_FRASE.sub('', book['sinopsis_breve']))
    autores = book.get('autores')
    if isinstance(autores, list) and all(isinstance(a, str) for a in autores):
        nuevos = [Y_EN_NOMBRE.sub(' y ', a) for a in autores]
        if nuevos != autores:
            if isinstance(book.get('descripcion_breve'), str):
                texto = book['descripcion_breve']
                for viejo, nuevo in zip(autores, nuevos):
                    texto = texto.replace(viejo, nuevo)
                book['descripcion_breve'] = texto
            cambios += _set(book, 'autores', nuevos)
    return cambios


FUNCIONES = (normalizar_autores, normalizar_titulo, normalizar_isbn, normalizar_fechas, normalizar_urls,
             normalizar_sinopsis, normalizar_paginas, normalizar_editorial, normalizar_textos_de_ficha)


SUSTITUCION = '�'
PALABRA = re.compile(r'[^\W\d_]+')
TIRADA = re.compile(rf'(?:[^\W\d_]|{SUSTITUCION})+')  # una pasada lineal; solo se toca la que lleva «�»
NO_ASCII = '[^\\W\\d_a-zA-Z]'  # la «�» de una decodificación fallida solo sustituye letras no ASCII
# La otra forma de la letra perdida: la fuente que guarda en una codificación sin «ñ» ni tildes deja «?» en su sitio
# («Espa?A interminable», «DISE?O GRAFICO», «Ni?A de la luna», «did?Ctica»; 15 fichas publicadas, QA del 23/12/2026).
# Solo en los campos cortos: en una sinopsis un «?» entre letras puede ser legítimo (una URL «php?id»). La mayúscula
# de detrás («?A») la puso tidy_title al tomar el «?» por fin de frase; la palabra rehecha sigue el patrón de la rota.
INTERROGACION_CAMPOS = ('titulo', 'autores', 'editorial')
INTERROGADA = re.compile(r'[^\W\d_]+(?:\?[^\W\d_]+)+')


def _textos(valor):
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for item in valor.values():
            yield from _textos(item)
    elif isinstance(valor, list):
        for item in valor:
            yield from _textos(item)


def _reescribir(valor, cambiar):
    if isinstance(valor, str):
        return cambiar(valor)
    if isinstance(valor, dict):
        return {k: _reescribir(v, cambiar) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_reescribir(v, cambiar) for v in valor]
    return valor


def _interrogado(libro):
    return any(INTERROGADA.search(t) for campo in INTERROGACION_CAMPOS for t in _textos(libro.get(campo)))


def reparar_sustitucion(libros):
    """Rehace las palabras con «�» (U+FFFD) a partir del propio catálogo: «Fi�dor» → «Fiódor», «Bront�» → «Brontë».

    28/11/2026: Amazon trajo tres autores con la letra acentuada ya perdida («Fi�dor M. Dostoievski», «Plat�n») y
    la cuarentena los apartaba en cada carga, sin fin: la fuente no se corrige sola. La letra no se puede leer, pero
    el catálogo tiene la palabra bien escrita en otros libros. Cada «�» se prueba como una letra no ASCII y se
    acepta la palabra del vocabulario solo si es la única que encaja o dobla en apariciones a la siguiente; si no,
    se deja como está y el contrato «texto sin mojibake» sigue apartando el libro (red de seguridad).
    Devuelve el número de campos reescritos."""
    libros = [b for b in libros if isinstance(b, dict)]
    rotos = [b for b in libros if any(SUSTITUCION in t for t in _textos(b)) or _interrogado(b)]
    if not rotos:
        return 0
    vocabulario = {}
    for libro in libros:
        for texto in _textos(libro):
            for palabra in PALABRA.findall(texto):
                vocabulario[palabra] = vocabulario.get(palabra, 0) + 1
    elegidas = {}
    plegado = {}

    def unica(candidatas):
        candidatas = sorted(candidatas, reverse=True)
        if candidatas and (len(candidatas) == 1 or candidatas[0][0] >= 2 * candidatas[1][0]):
            return candidatas[0][1]
        return None

    def elegir(rota):
        if rota not in elegidas:
            patron = re.compile(re.escape(rota).replace(re.escape(SUSTITUCION), NO_ASCII) + r'\Z')
            buena = rota.strip(SUSTITUCION) and unica((n, p) for p, n in vocabulario.items() if patron.match(p))
            elegidas[rota] = buena or rota
        return elegidas[rota]

    def elegir_interrogada(rota):
        """«Espa?A» → «España»: el vocabulario sin mayúsculas decide la letra, la palabra rota decide la caja."""
        if rota not in elegidas:
            if not plegado:
                for p, n in vocabulario.items():
                    plegado[p.casefold()] = plegado.get(p.casefold(), 0) + n
            patron = re.compile(re.escape(rota.casefold()).replace(re.escape('?'), NO_ASCII) + r'\Z')
            buena = unica((n, p) for p, n in plegado.items() if patron.match(p))
            if buena:
                letras = rota.replace('?', '')
                if len(letras) > 1 and letras.isupper():
                    buena = buena.upper()
                elif rota[:1].isupper():
                    buena = buena[:1].upper() + buena[1:]
            elegidas[rota] = buena or rota
        return elegidas[rota]

    def cambiar_interrogada(texto):
        return INTERROGADA.sub(lambda m: elegir_interrogada(m.group()), texto) if '?' in texto else texto

    def cambiar(texto):
        if SUSTITUCION not in texto:
            return texto
        return TIRADA.sub(lambda m: elegir(m.group()) if SUSTITUCION in m.group() else m.group(), texto)

    cambios = 0
    for libro in rotos:
        for clave, valor in list(libro.items()):
            nuevo = _reescribir(valor, cambiar)
            if clave in INTERROGACION_CAMPOS:
                nuevo = _reescribir(nuevo, cambiar_interrogada)
            if clave == 'autores' and isinstance(nuevo, list):  # «José» y «Jos�» eran la misma persona
                nuevo = [a for i, a in enumerate(nuevo) if a not in nuevo[:i]]
            cambios += _set(libro, clave, nuevo)
    return cambios


def normalizar(libros):
    """Normaliza cada libro; devuelve el número de campos reescritos."""
    return sum(f(b) for b in libros if isinstance(b, dict) for f in FUNCIONES) + reparar_sustitucion(libros)
