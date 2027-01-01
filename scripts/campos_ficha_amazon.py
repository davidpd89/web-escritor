"""Campos del libro que solo pone la ficha de Amazon (reading-amazon-audit.apply_ficha).

La ingesta (reading_intake_pipeline) y la importación de la hoja (import-reading-sheet) los conservan al rehacer el
libro y el builder los admite y valida: una sola lista para los tres sitios, sin dependencias, para que la importen
todos sin arrastrar el lector de Amazon.
"""
import re
import unicodedata

CAMPOS_LIBRO_FICHA = (
    'mas_vendidos_amazon',  # {fecha, puestos: [{puesto, categoria}]}: «nº 2 en Novela negra» en «Ficha técnica»
    'traductores',          # [nombre]: firma «(Traductor)»
    'traductores_fuente',   # {origen, url, fecha}: de dónde sale `traductores` (sin ella no va al JSON-LD)
    'ilustradores',         # [nombre]: firma «(Ilustrador)» (también siguen en otros_papeles para la ficha visible)
    'ilustradores_fuente',  # {origen, url, fecha}: de dónde sale `ilustradores`
    'otros_papeles',        # [{nombre, papel}]: ilustración, prólogo, edición…
    'dimensiones_cm',       # [ancho, grosor, alto] de esta edición (solo si la ficha es la del mismo ISBN)
    'peso_g',               # gramos de esta edición (idem)
    'tambien_compraron',    # [id de libro del catálogo]: carrusel «Los clientes que compraron este producto también»
    'tambien_vieron',       # [id de libro del catálogo]: «… vieron este producto también»
    'narradores',           # [nombre]: «Narrado por» de la ficha del audiolibro («Ficha técnica»)
    'duracion_audiolibro_min',  # minutos de la ficha del audiolibro (idem)
    'otros_idiomas',        # [{idioma, asin}]: la misma obra traducida (selector «Idioma» de la ficha), sin el castellano
    'formatos_en_suscripcion',  # {formato: día visto}: a 0 € con Kindle Unlimited (ebook) o Audible (audiolibro)
    'formatos_solo_terceros',  # {fecha, formatos: [formato]}: Amazon no los vende (solo otros vendedores): no se enlazan
)


# Nombre de cada lengua en el selector «Idioma» de amazon.es -> código BCP 47. Una que no esté sale en `campos_nuevos`.
LENGUAS = {
    'espanol': 'es', 'castellano': 'es', 'ingles': 'en', 'frances': 'fr', 'aleman': 'de', 'italiano': 'it', 'portugues': 'pt',
    'catalan': 'ca', 'valenciano': 'ca', 'gallego': 'gl', 'euskera': 'eu', 'vasco': 'eu', 'holandes': 'nl', 'neerlandes': 'nl',
    'polaco': 'pl', 'ruso': 'ru', 'checo': 'cs', 'eslovaco': 'sk', 'chino': 'zh', 'chino mandarin': 'zh', 'chino simplificado': 'zh',
    'chino tradicional': 'zh', 'japones': 'ja', 'coreano': 'ko', 'turco': 'tr', 'danes': 'da', 'sueco': 'sv', 'noruego': 'no',
    'finlandes': 'fi', 'fines': 'fi', 'griego': 'el', 'griego antiguo': 'grc', 'hungaro': 'hu', 'rumano': 'ro', 'bulgaro': 'bg', 'croata': 'hr', 'serbio': 'sr',
    'esloveno': 'sl', 'ucraniano': 'uk', 'arabe': 'ar', 'hebreo': 'he', 'hindi': 'hi', 'persa': 'fa', 'vietnamita': 'vi',
    'tailandes': 'th', 'indonesio': 'id', 'estonio': 'et', 'leton': 'lv', 'lituano': 'lt', 'islandes': 'is', 'latin': 'la',
    'ucraniana': 'uk', 'tamil': 'ta', 'escoces': 'sco', 'frisio': 'fy', 'afrikaans': 'af', 'bosnio': 'bs', 'breton': 'br',
    'gales': 'cy', 'malayalam': 'ml', 'marati': 'mr'}
_ASIN = re.compile(r'[A-Z0-9]{10}')


def codigo_idioma(nombre):
    """'Inglés' -> 'en'; None si el nombre no está en LENGUAS."""
    plano = ''.join(c for c in unicodedata.normalize('NFKD', str(nombre or '').casefold()) if not unicodedata.combining(c))
    plano = ' '.join(plano.split())
    return LENGUAS.get(plano) or LENGUAS.get(plano.split(' ')[0])  # «Portugués brasileño»


# Personas de la edición que pueden ir al JSON-LD (`translator`, `illustrator`) y el campo de su fuente.
PERSONAS_CON_FUENTE = {'traductores': 'translator', 'ilustradores': 'illustrator'}
# Firma de la ficha de Amazon (#bylineInfo) con su papel entre paréntesis, o los colaboradores que da su API (roleType).
ORIGENES_PERSONAS = ('amazon_ficha_firma', 'amazon_api')


def _texto(v):
    return isinstance(v, str) and bool(v.strip())


def _clave(nombre):
    """Sin mayúsculas ni tildes: la firma dice «Antonio Juárez Chicote» y el autor guardado «Antonio Juarez Chicote»
    (01/01/2027: salía de ilustrador de su propio libro en el JSON-LD)."""
    letras = unicodedata.normalize('NFKD', str(nombre or '').casefold())
    return ' '.join(''.join(c for c in letras if not unicodedata.combining(c)).split())


def fuente_valida(f):
    """Fuente de un dato de personas: origen conocido, URL https y fecha ISO."""
    return (isinstance(f, dict) and f.get('origen') in ORIGENES_PERSONAS and isinstance(f.get('url'), str)
            and f['url'].startswith('https://') and isinstance(f.get('fecha'), str) and len(f['fecha']) >= 10)


def personas_con_fuente(libro, campo):
    """Nombres de `campo` (traductores, ilustradores) que pueden publicarse: solo si el libro guarda su fuente;
    sin vacíos, sin repetidos y sin el nombre de un autor del libro (la firma a veces repite al autor con otro papel)."""
    nombres = libro.get(campo)
    if not isinstance(nombres, list) or not fuente_valida(libro.get(campo + '_fuente')):
        return []
    autores = {_clave(a) for a in libro.get('autores') or []}
    out, vistos = [], set()
    for n in nombres:
        if _texto(n) and (k := _clave(n)) not in autores and k not in vistos:
            vistos.add(k)
            out.append(' '.join(n.split()))
    return out


def personas_jsonld(libro):
    """`translator` e `illustrator` del Book (Person), solo con fuente guardada; {} si no hay ninguno."""
    out = {}
    for campo, prop in PERSONAS_CON_FUENTE.items():
        if nombres := personas_con_fuente(libro, campo):
            out[prop] = [{'@type': 'Person', 'name': n} for n in nombres]
    return out


def campos_invalidos(libro):
    """Problemas de forma de los campos de la ficha en un libro ([] si están bien o no están): el builder los
    exige con la cuarentena de siempre, así un campo mal escrito aparta ese libro y no el lote."""
    out = []
    mv = libro.get('mas_vendidos_amazon')
    if mv is not None and not (isinstance(mv, dict) and _texto(mv.get('fecha')) and isinstance(mv.get('puestos'), list) and mv['puestos']
                               and all(isinstance(p, dict) and type(p.get('puesto')) is int and p['puesto'] > 0 and _texto(p.get('categoria'))
                                       for p in mv['puestos'])):
        out.append('mas_vendidos_amazon inválido')
    tr = libro.get('traductores')
    if tr is not None and not (isinstance(tr, list) and tr and all(_texto(x) for x in tr)):
        out.append('traductores inválido')
    il = libro.get('ilustradores')
    if il is not None and not (isinstance(il, list) and il and all(_texto(x) for x in il)):
        out.append('ilustradores inválido')
    for campo in PERSONAS_CON_FUENTE:
        f = libro.get(campo + '_fuente')
        if f is not None and not (fuente_valida(f) and libro.get(campo)):
            out.append(f'{campo}_fuente inválido')
    op = libro.get('otros_papeles')
    if op is not None and not (isinstance(op, list) and op and all(isinstance(x, dict) and _texto(x.get('nombre')) and _texto(x.get('papel')) for x in op)):
        out.append('otros_papeles inválido')
    dim = libro.get('dimensiones_cm')
    if dim is not None and not (isinstance(dim, list) and len(dim) == 3 and all(type(x) in (int, float) and 0 < x < 200 for x in dim)):
        out.append('dimensiones_cm inválido')
    peso = libro.get('peso_g')
    if peso is not None and not (type(peso) is int and 10 <= peso <= 10000):
        out.append('peso_g inválido')
    na = libro.get('narradores')
    if na is not None and not (isinstance(na, list) and na and all(_texto(x) for x in na)):
        out.append('narradores inválido')
    du = libro.get('duracion_audiolibro_min')
    if du is not None and not (type(du) is int and 1 <= du <= 6000):
        out.append('duracion_audiolibro_min inválido')
    oi = libro.get('otros_idiomas')
    if oi is not None and not (isinstance(oi, list) and oi and all(isinstance(x, dict) and set(x) == {'idioma', 'asin'} and x['idioma'] != 'es'
                               and x['idioma'] in LENGUAS.values() and isinstance(x['asin'], str) and _ASIN.fullmatch(x['asin']) for x in oi)
                               and len({x['idioma'] for x in oi}) == len(oi)):
        out.append('otros_idiomas inválido')
    su = libro.get('formatos_en_suscripcion')
    if su is not None and not (isinstance(su, dict) and su and set(su) <= {'ebook', 'audiolibro'}
                               and all(isinstance(d, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', d) for d in su.values())):
        out.append('formatos_en_suscripcion inválido')
    st = libro.get('formatos_solo_terceros')
    if st is not None and not (isinstance(st, dict) and set(st) == {'fecha', 'formatos'} and _texto(st['fecha'])
                               and isinstance(st['formatos'], list) and st['formatos'] and all(_texto(x) for x in st['formatos'])
                               and len(set(st['formatos'])) == len(st['formatos'])):
        out.append('formatos_solo_terceros inválido')
    for campo in ('tambien_compraron', 'tambien_vieron'):
        ids = libro.get(campo)
        if ids is not None and not (isinstance(ids, list) and ids and all(_texto(x) for x in ids) and libro.get('id') not in ids and len(set(ids)) == len(ids)):
            out.append(f'{campo} inválido')
    return out
