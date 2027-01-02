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

from reading_intake_core import Y_EN_NOMBRE, _drop_repeated, clean_author, clean_title, sin_editorial_firmante, split_authors, strip_shouting
from reading_signos import reparar_signos, tildes_sueltas
from reading_titles import fix_mojibake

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
    value = reparar_signos(value)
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


# Trozos que Amazon sirve como si fueran otra firma («Mª» de un nombre partido, «Etc», «AI» de una traducción
# automática). Solo se quitan si queda otro autor; DK, ONE o MAX son firmas de verdad y no están en la lista.
RESTOS_DE_AUTOR = frozenset(('mª', 'm.ª', 'etc', 'etc.', 'ai', 'ia', 'et al', 'et al.'))


# Lo que Amazon pega a la firma (27/12, 50 fichas visibles): «Auto Laura Cosci», «Guión: Suzu Yuki», «Ingenieros José *»,
# «Mar Benegas (1975-)», «Adrian (Coordinador) Villalba», «VVAA Varios Autores», «Anna MILBOURNE».
FIRMA_AUTO = re.compile(r'^autor?a?\.?\s+(?=\S+\s+\S)', re.I)
FIRMA_CREDITO = re.compile(r'^(?:gui[oó]n|historia original|texto|ilustraciones|dibujo|autora?)\s?:\s?(?=\S)', re.I)
FIRMA_FUNCION = re.compile(r'\s?\((?:coordinador|coordinadora|editor|editora|director|directora|traductor|traductora|ilustrador|ilustradora)\)', re.I)
FIRMA_NACIMIENTO = re.compile(r'\s\(?1\d{3}-\)?$')
FIRMA_VARIOS = re.compile(r'^\W*(?:(?:vv\.?\s?aa\.?|aa\.?\s?vv\.?)\W+varios autores|varios autores\W+(?:vv\.?\s?aa|aa\.?\s?vv)\.?)\W*$', re.I)
ROMANO = re.compile(r'^[IVXLCDM]+$')
SIGLA = re.compile(r'^[^AEIOUÁÉÍÓÚÜY]+$|AAA')  # «Trisha Greenhalgh OBE FRCP», «Duane E. Haines PhD FAAAS»


def _apellido_gritado(nombre):
    """«Anna MILBOURNE» -> «Anna Milbourne»: nombre bien escrito y apellidos finales en mayúsculas. Una sigla (menos de
    cinco letras), un número romano o un nombre que empieza en mayúsculas («RBA Coleccionables») se quedan como están."""
    palabras = nombre.split(' ')
    if len(palabras) < 2 or not palabras[0][:1].isupper() or palabras[0].isupper():
        return nombre
    i = len(palabras)
    while i > 1 and re.fullmatch(r'[^\W\d_]{3,}(?:-[^\W\d_]{3,})?', palabras[i - 1]) and palabras[i - 1].isupper():
        i -= 1
    cola = palabras[i:]
    if (not cola or not any(len(w) >= 5 for w in cola) or any(ROMANO.match(w) or SIGLA.search(w) for w in cola)
            or palabras[i - 1].endswith(')')):
        return nombre
    return ' '.join(palabras[:i] + ['-'.join(t.capitalize() for t in w.split('-')) for w in cola])


# Mac OS Roman leído como Latin-1. Solo en nombres y entre letras: «Nikol<87>i G<97>gol». En una frase, los mismos signos
# son rayas y comillas de Windows, y de eso se ocupa `reading_signos`.
LETRA_DE_MAC = re.compile('(?<=[^\\W\\d_])[\x87\x96\x97](?=[a-zà-ÿ])')
LETRAS_DE_MAC = {'\x87': 'á', '\x96': 'ñ', '\x97': 'ó'}


def firma_limpia(nombre):
    """Una firma sin lo que la fuente le pega y que no es parte del nombre. La usan el libro y su ficha de autor."""
    nombre = clean_author(texto_plano(LETRA_DE_MAC.sub(lambda m: LETRAS_DE_MAC[m[0]], nombre)))
    if FIRMA_VARIOS.match(nombre):
        return 'Varios autores'
    for patron in (FIRMA_AUTO, FIRMA_CREDITO, FIRMA_FUNCION, FIRMA_NACIMIENTO):
        nombre = patron.sub('', nombre)
    return clean_author(_apellido_gritado(nombre.rstrip(' *')) or nombre)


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
        nombre = firma_limpia(autor)
        if nombre and nombre not in limpios:
            limpios.append(nombre)
    limpios = [nombre for nombre in limpios if nombre.casefold() not in RESTOS_DE_AUTOR] or limpios
    limpios = sin_editorial_firmante(limpios, book.get('editorial'))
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


def _sin_punto_suelto_final(texto):
    """«Las alas invisibles .» -> «Las alas invisibles»."""
    recortado = texto.rstrip()
    if not recortado.endswith('.'):
        return texto
    cuerpo = recortado[:-1]
    sin = cuerpo.rstrip()
    return sin if sin and sin != cuerpo else texto


# «(Colección de Normas de Seguridad del OIEA No.)»: el número de la colección, sin su número (31/12/2026). Detrás de una
# letra: «(3 vol.)» dice cuántos volúmenes son y se queda.
NUMERO_COLGADO = re.compile(r'(?<=[^\W\d_]) (?:No\.|N\.?º|Núm\.|Vol\.)(?=\)(?:$|, de ))')


def signos_sueltos(texto):
    """Quita el subtítulo vacío, el «No.» sin número y el espacio antes de «,» «;» o del punto final. Idempotente."""
    texto = NUMERO_COLGADO.sub('', _sin_subtitulo_vacio(texto).rstrip())
    texto = ESPACIO_ANTES_COMA.sub('', texto)
    return _sin_punto_suelto_final(texto).strip() or texto


def normalizar_titulo(book):
    titulo = book.get('titulo')
    if not isinstance(titulo, str) or not titulo.strip():
        return 0
    limpio = signos_sueltos(texto_plano(titulo))
    if len(limpio) > 200:  # el contrato admite hasta 200
        # Primero se quita el subtítulo; si aun así no cabe, corte por palabra.
        principal = re.split(r'\s[:\-–—]\s|:\s', limpio, maxsplit=1)[0].strip()
        limpio = principal if 12 <= len(principal) <= TITULO_MAX else recortar(limpio, TITULO_MAX)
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
UNA_PAGINAS = re.compile(r'(?<![\d.,])1 páginas')  # «Consta de 1 páginas»: el singular concuerda


def normalizar_sinopsis(book):
    cambios = 0
    for key, limite in (('descripcion_breve', DESCRIPCION_MAX), ('sinopsis_breve', 700), ('sinopsis_completa', 4500)):
        valor = book.get(key)
        if isinstance(valor, str):
            limpio = texto_plano(valor, parrafos=True)
            letras = [c for c in limpio if c.isalpha()]
            if letras and sum(c.isupper() for c in letras) / len(letras) > 0.6:  # gritada entera: solo entonces
                limpio = strip_shouting(limpio)
            limpio = FRASE_VACIA.sub('', limpio)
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
        # Con «y» la separación de autores puede partir un nombre («Víctor López Seoane y Pardo Montenegro»): ese se queda.
        nuevos = [n if len(split_authors([n := Y_EN_NOMBRE.sub(' y ', a)])) == len(split_authors([a])) else a for a in autores]
        if nuevos != autores:
            if isinstance(book.get('descripcion_breve'), str):
                texto = book['descripcion_breve']
                for viejo, nuevo in zip(autores, nuevos):
                    texto = texto.replace(viejo, nuevo)
                book['descripcion_breve'] = texto
            cambios += _set(book, 'autores', nuevos)
    return cambios


def _persona(nombre):
    return _drop_repeated(tildes_sueltas(nombre))


def normalizar_personas(book):
    """«Alejandro O´Keeffe» -> «Alejandro O'Keeffe» en quien traduce, ilustra o narra, y en los demás papeles.
    También la firma escrita dos veces: «Daruma Daruma» -> «Daruma»."""
    cambios = 0
    for key in ('traductores', 'ilustradores', 'narradores'):
        nombres = book.get(key)
        if isinstance(nombres, list):
            cambios += _set(book, key, [_persona(n) if isinstance(n, str) else n for n in nombres])
    papeles = book.get('otros_papeles')
    if isinstance(papeles, list):
        cambios += _set(book, 'otros_papeles', [
            {**p, 'nombre': _persona(p['nombre'])} if isinstance(p, dict) and isinstance(p.get('nombre'), str) else p
            for p in papeles])
    return cambios


PERSONAS_CON_SU_FUENTE = ('traductores', 'ilustradores', 'narradores')


def _clave_nombre(texto):
    sin_tildes = ''.join(c for c in unicodedata.normalize('NFKD', texto) if not unicodedata.combining(c))
    return ' '.join(sin_tildes.casefold().split())


def es_el_sello(nombre, book):
    """¿Este «nombre» es la editorial del libro? Amazon firma a veces la edición con el sello como traductor: «Trama
    Literaria (Traductor)» en tres clásicos de Trama Literaria (30/12/2026). Salía una ficha de traductor con el @id de
    la editorial duplicado y «Check content indexes» quedó en rojo en main. Quien se publica a sí mismo («Kevin Manly»,
    sello y autor) sí es una persona: si el nombre es de un autor del libro, no es el sello."""
    editorial = book.get('editorial')
    if not (isinstance(nombre, str) and isinstance(editorial, str) and nombre.strip()):
        return False
    clave = _clave_nombre(nombre)
    autores = {_clave_nombre(a) for a in book.get('autores') or () if isinstance(a, str)}
    return clave not in autores and clave in {_clave_nombre(editorial), _clave_nombre(sello_limpio(editorial))}


def normalizar_persona_que_es_el_sello(book):
    """Quita la editorial de quien traduce, ilustra o narra: esos nombres son personas (ficha propia y Person en el
    JSON-LD). Sin nadie más, el campo y su fuente se van: mejor no nombrar a nadie que dar el sello por persona.
    `otros_papeles` («Redactor: …») solo se lee en la ficha y ahí hay editores reales que se publican: no se toca.
    Idempotente."""
    cambios = 0
    for key in PERSONAS_CON_SU_FUENTE:
        nombres = book.get(key)
        if not isinstance(nombres, list) or not any(es_el_sello(n, book) for n in nombres):
            continue
        quedan = [n for n in nombres if not es_el_sello(n, book)]
        if quedan:
            book[key] = quedan
        else:
            book.pop(key)
            book.pop(key + '_fuente', None)
        cambios += 1
    return cambios


def normalizar_voz(book):
    """Sin audiolibro enlazado, la ficha no dice quién lo narra ni cuánto dura. 29/12/2026: «La compañera», en español,
    ya no ofrecía la grabación inglesa y seguía diciendo «Lo narra Alyson Krawchuk y dura 8 h 12 min» (19 fichas)."""
    if any(isinstance(o, dict) and o.get('formato') == 'audiolibro' for o in book.get('formatos_compra') or []):
        return 0
    return sum(book.pop(campo, None) is not None for campo in ('narradores', 'duracion_audiolibro_min'))


ASIN_EN_URL = re.compile(r'/dp/([A-Z0-9]{10})')


def compartir_voz(libros):
    """La grabación es la misma en todas las ediciones que la enlazan: su voz y su duración valen para todas. 30/12/2026:
    520 audiolibros enlazados desde varias ediciones solo decían quién los narra en alguna. Se rellena lo que falta si
    las demás están de acuerdo; con dos versiones distintas no se elige ninguna. Idempotente."""
    grabaciones = {}
    for b in libros:
        codigos = {c for o in b.get('formatos_compra') or [] if isinstance(o, dict) and o.get('formato') == 'audiolibro'
                   for c in ASIN_EN_URL.findall(str(o.get('url') or ''))}
        if len(codigos) == 1:
            grabaciones.setdefault(codigos.pop(), []).append(b)
    cambios = 0
    for ediciones in grabaciones.values():
        for campo in ('narradores', 'duracion_audiolibro_min'):
            dichos = [b[campo] for b in ediciones if b.get(campo)]
            if not dichos or any(d != dichos[0] for d in dichos):
                continue
            for b in ediciones:
                if not b.get(campo):
                    b[campo] = list(dichos[0]) if isinstance(dichos[0], list) else dichos[0]
                    cambios += 1
    return cambios


FUNCIONES = (normalizar_autores, normalizar_personas, normalizar_titulo, normalizar_isbn, normalizar_fechas, normalizar_urls,
             normalizar_sinopsis, normalizar_paginas, normalizar_editorial, normalizar_textos_de_ficha, normalizar_voz,
             normalizar_persona_que_es_el_sello)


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


# «una selección de su his- toria»: el guion con que la imprenta corta la palabra a final de línea, pegado tal cual por la
# editorial (31/12/2026: 139 palabras publicadas). «el mundo- convertida en…» es una raya de inciso mal puesta: no se toca.
PARTIDA = re.compile(r'\b([^\W\d_]{2,})[-\u00ad] +([^\W\d_]{2,})\b')
INCISO_ABIERTO = re.compile(r'(?:^|\s)[-–—][^\W_][^.]*\Z')  # «-el agente infiltrado en la propia red- es…»
PARTIDA_CAMPOS = ('sinopsis_completa', 'sinopsis_breve', 'descripcion_breve')
PARTIDA_MIN = 5


def unir_palabras_partidas(libros):
    """«his- toria» → «historia». Manda el catálogo: se unen solo si la palabra entera sale PARTIDA_MIN veces o más y
    también más que alguno de los dos trozos sueltos («toria» no existe; «vivir- se» y «sexual- es» son dos palabras)."""
    def cortes(libro):
        return [m for campo in PARTIDA_CAMPOS for m in PARTIDA.finditer(libro.get(campo) or '')]

    rotos = [(b, hallados) for b in libros if (hallados := cortes(b))]
    if not rotos:
        return 0
    buscadas = {p.casefold() for _, hallados in rotos for m in hallados for p in (m[1], m[2], m[1] + m[2])}
    veces = dict.fromkeys(buscadas, 0)
    for libro in libros:
        for palabra in PALABRA.findall((libro.get('sinopsis_completa') or '').casefold()):
            if palabra in veces:
                veces[palabra] += 1

    def unir(m):
        if INCISO_ABIERTO.search(m.string, 0, m.start()):
            return m[0]
        entera = veces[(m[1] + m[2]).casefold()]
        suelta = min(veces[m[1].casefold()], veces[m[2].casefold()])
        return m[1] + m[2] if entera >= PARTIDA_MIN and entera > suelta else m[0]

    return sum(_set(b, campo, PARTIDA.sub(unir, b[campo])) for b, _ in rotos for campo in PARTIDA_CAMPOS if b.get(campo))


def normalizar(libros):
    """Normaliza cada libro; devuelve el número de campos reescritos."""
    libros = [b for b in libros if isinstance(b, dict)]
    return (sum(f(b) for b in libros for f in FUNCIONES) + reparar_sustitucion(libros)
            + unir_palabras_partidas(libros) + compartir_voz(libros))
