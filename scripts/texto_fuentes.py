"""Qué fuentes cita la ficha de un autor o de un sello y qué frases sobran porque hablan de lo que no se encontró.

27/12/2026, en 4.785 fichas escritas por las cuatro IA: la de Giles Andreae citaba la portada de la Biblioteca Nacional y las
páginas de Nick Ackland y Adrien Parlange; otras citaban esta misma web. Y 147 decían «No constan premios verificados en
los registros públicos»: habla de la búsqueda, no de la persona. Lo usan los validadores (scripts/reading-author-texts.py y
reading-publisher-texts.py) y la construcción, que así corrige también lo ya publicado."""
import re
import unicodedata
from urllib.parse import unquote, urlsplit

# Portadas que no dicen nada de nadie. La de una editorial o la de la propia persona sí pueden ser fuente.
GENERICAS = re.compile(r'(?:^|\.)(?:goodreads\.com|bne\.es|viaf\.org|todostuslibros\.com|wikipedia\.org|wikidata\.org|casadellibro\.com|'
                       r'google\.[a-z.]+|worldcat\.org|openlibrary\.org|librarything\.com|lecturalia\.com|cultura\.gob\.es|fnac\.es|'
                       r'isni\.org|dialnet\.unirioja\.es|thriftbooks\.com|linkedin\.com|instagram\.com|facebook\.com|'
                       # Tiendas y revistas citadas por su portada en fichas de tres o más autores distintos (medido el 27/12).
                       r'alibri\.es|abebooks\.(?:com|es)|imosver\.com|bookscouter\.com|fishpond\.[a-z.]+|todocoleccion\.net|overdrive\.com|'
                       r'barnesandnoble\.com|marcialpons\.es|storytel\.com|publishersweekly\.com|newspanishbooks\.com|'
                       r'americareadsspanish\.org|cervantesvirtual\.com|publishersglobal\.com|philpapers\.org|dateas\.com)$')
PROPIA = re.compile(r'(?:^|\.)davidportodiaz\.com$')
# Páginas de una persona con su nombre en la dirección.
DE_PERSONA = re.compile(r'todostuslibros\.com/creador/([^/_?#]+)|goodreads\.com/author/(?:show|list)/\d+\.([^/?#]+)|'
                        r'escolio\.app/autor/([^/?#]+)|planetadelibros\.com/autor/([^/?#]+)|lecturalia\.com/autor/\d+/([^/?#]+)')

AUSENCIA = re.compile(r'(?:Hasta la fecha,? |Por ahora,? |En la actualidad,? )?No (?:constan?|figuran?|hay constancia|'
                      r'se (?:han?|ha podido|han podido) (?:encontrar|encontrado|localizar|localizado|hallado|identificado|documentado|verificar|verificado))\b', re.I)
COLETILLA = re.compile(r'(?:,| y)? (?:sin que (?:consten?|se hayan? (?:encontrado|localizado|verificado))|sin constancia)\b[^.;]*(?=[.;])|'
                       r', aunque no (?:constan?|se han? (?:encontrado|localizado|verificado))\b[^.;]*(?=[.;])')
# «No consta que recibiera premios en vida; en 2004 el gobernador…»: la frase trae además un dato y se queda como está.
CON_DATO = re.compile(r';|\d|, (?:pero|aunque|si bien)\b')


def _palabras(texto):
    plano = unicodedata.normalize('NFKD', unquote(str(texto or ''))).encode('ascii', 'ignore').decode().casefold()
    return {w for w in re.findall(r'[a-z0-9]+', plano) if len(w) > 2}


def fuente_util(url, nombre):
    """False si la página no puede ser fuente de `nombre`: esta web, una portada genérica o la ficha de otra persona."""
    u = urlsplit(str(url or ''))
    host = (u.hostname or '').lower()
    if PROPIA.search(host):
        return False
    if not u.path.strip('/') and not u.query:
        return not GENERICAS.search(host)
    if persona := DE_PERSONA.search(url):
        suyo, de_la_pagina = _palabras(nombre), _palabras(next(g for g in persona.groups() if g))
        return not suyo or not de_la_pagina or bool(suyo & de_la_pagina)
    return True


def fuentes_utiles(fuentes, nombre):
    return [f for f in fuentes if fuente_util(f.get('url'), nombre)]


def frases(parrafo):
    return re.split(r'(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«"])', parrafo)


def sin_ausencias(texto):
    """El texto sin las frases que cuentan lo que no se encontró. Si no quedara nada, el de antes."""
    parrafos = []
    for parrafo in str(texto or '').split('\n\n'):
        quedan = [f for f in frases(parrafo) if not AUSENCIA.match(f) or CON_DATO.search(f)]
        parrafos.append(COLETILLA.sub(lambda m: m[0] if CON_DATO.search(m[0][3:]) else '', ' '.join(quedan)))
    return '\n\n'.join(p for p in parrafos if p.strip()) or texto
