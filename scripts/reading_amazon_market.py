"""Bounded Creators API prices; no browser session or invented ASINs."""
import copy
import gzip
import html
import http.client
import json
import os
import re
import time
import zlib
from datetime import date,datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

from campos_ficha_amazon import codigo_idioma  # noqa: E402
from reading_sinopsis_idioma import codigo_lengua  # noqa: E402
from reading_ratings_refresh import isbn13, title_matches, author_matches, key
import reading_cover_store as cover_store

RESOURCES=['itemInfo.title','itemInfo.byLineInfo','itemInfo.externalIds',
           'itemInfo.classifications','offersV2.listings.price',
           'offersV2.listings.condition','offersV2.listings.availability',
           'offersV2.listings.dealDetails','offersV2.listings.type','browseNodeInfo.websiteSalesRank',
           # Los nodos delatan lo que no se lee aunque el título no lo diga (item_non_reading).
           'browseNodeInfo.browseNodes','browseNodeInfo.browseNodes.ancestor',
           # La cubierta viene en la misma respuesta: sin ella, 1398 libros seguían con la tipográfica (08/11).
           'images.primary.large']
PRINT_FORMATS={'tapa-blanda','tapa-dura','bolsillo'}
SALES_RANK_SOURCE='amazon_es_books'
# Contrato con assets/reading-catalogue.js (validRank, 216 h): un puesto nunca vive más de 8 días.
SALES_RANK_MAX_DAYS=8
# Amazon's own cap for a new Creators API account (api-rates): 1 request per
# second and 8640 per day. Not a choice of ours, just the ceiling.
AMAZON_DAILY_LIMIT=8640
# Same bounds build-reading-catalogue.py enforces on formatos_compra: an offer outside
# them is dropped here, so one odd Amazon price cannot fail the whole publication.
PRICE_MIN_CENTS,PRICE_MAX_CENTS=100,100000
# Un Kindle a 0,99 € es un precio de promoción real y se descartaba por «raro»: «El tao para ti» (11/12). Solo el ebook:
# un audiolibro a 0,99 € es la oferta de alta en Audible, no el precio del libro.
EBOOK_PRICE_MIN_CENTS=50


def precio_minimo(formato):
    """Mínimo creíble de un formato. Único sitio: lo usan la entrada, el reparador y, por él, el contrato de datos. Con
    dos mínimos distintos (02/01/2027) Amazon traía el Kindle a 0,99 € y el reparador lo borraba en cada carga."""
    return EBOOK_PRICE_MIN_CENTS if formato=='ebook' else PRICE_MIN_CENTS


BINDINGS={'paperback':'tapa-blanda','tapa blanda':'tapa-blanda','mass market paperback':'tapa-blanda',
          'libro de bolsillo':'bolsillo','hardcover':'tapa-dura','tapa dura':'tapa-dura',
          'kindle':'ebook','formato kindle':'ebook','kindle edition':'ebook','version kindle':'ebook',
          'edicion kindle':'ebook','ebook kindle':'ebook','audio cd':'audiolibro','cd de audio':'audiolibro',
          'audible audiobook':'audiolibro','audiolibro de audible':'audiolibro','audiolibro':'audiolibro',
          # Así llama Creators.es a los de Audible: sin esta entrada ningún audiolibro encontrado por búsqueda entraba (11/12).
          'audible audiolibro':'audiolibro','audiolibro audible':'audiolibro'}
DIGITAL_FORMATS={'ebook','audiolibro'}


def asin_from_url(url):
    if not isinstance(url,str):
        return None
    try:
        parsed=urlsplit(url)
        if (parsed.scheme!='https'
                or parsed.netloc not in {'amazon.es','www.amazon.es'}
                or parsed.username is not None
                or parsed.password is not None):
            return None
    except ValueError:
        return None
    match=re.search(r'/(?:dp|gp/product)/([A-Z0-9]{10})(?:/|$)',parsed.path)
    return match.group(1) if match else None


def offer_url(item,asin,tag):
    # Amazon's own detailPageURL keeps our tag plus its linkCode, so the sale
    # also counts towards the Creators API quota; anything else falls back.
    url=item.get('detailPageURL')
    if asin_from_url(url)==asin and parse_qs(urlsplit(url).query).get('tag')==[tag]:
        return url
    return f'https://www.amazon.es/dp/{asin}?tag={tag}'


def money_cents(money):
    if not isinstance(money,dict) or money.get('currency')!='EUR' or isinstance(money.get('amount'),bool):
        return None
    try:
        cents=Decimal(str(money['amount']))*100
        return int(cents) if cents.is_finite() and cents==cents.to_integral_value() and 0<cents<100000000 else None
    except (InvalidOperation,ValueError,KeyError,TypeError):
        return None


# Audible vende a sus socios con un 30 % menos y Creators lo devuelve como precio de la oferta, con el público en savingBasis
# («Días en blanco», 16/12/2026: 10,84 € en la web y 15,48 € en Amazon «-30 % para suscriptores»). Medido en los 857 audiolibros
# publicados: 437 tenían precio = 70 % de la referencia (razones 0,688-0,701 por el redondeo al céntimo), ninguno entre 0,70 y
# 0,95. La web publica el precio sin suscripción; el descuento de socio no es una oferta (price_discount ya lo ocultaba).
SOCIO_RAZON_MIN, SOCIO_RAZON_MAX = 0.685, 0.705


def precio_de_socio_audible(formato, precio, referencia):
    """True si el precio de un audiolibro es el de socio de Audible (≈70 % de su precio público). La MISMA función la usa
    la entrada (select_offers), el reparador (reparar_en_origen.precio_incumple) y, por él, el contrato de datos."""
    if formato != 'audiolibro':
        return False
    enteros = all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in (precio, referencia))
    return enteros and precio < referencia and SOCIO_RAZON_MIN * referencia <= precio <= SOCIO_RAZON_MAX * referencia


class DailyLimitReached(Exception):
    """Amazon's 8640 requests a day are spent. Not a LookupError: a KeyError in the
    data must not pass for the end of the night."""


def foreign_edition(book,fmt,asin):
    """A paper ASIN in the book's own binding that is another ISBN-10 is another edition
    (bolsillo vs. rústica, otra editorial): its price is not this edition's price."""
    own=isbn10(isbn13(book.get('isbn13')) or '')
    return (fmt in ('tapa-blanda','tapa-dura') and fmt==book.get('formato_edicion') and bool(own)
            and isinstance(asin,str) and bool(re.fullmatch(r'\d{9}[\dX]',asin)) and asin!=own)


BINDING_LABELS={'tapa-dura':'Tapa dura','tapa-blanda':'Tapa blanda'}


def reconcile_edition_binding(book):
    """Amazon's binding for the edition's own ISBN-10 overrides the publisher's when they differ.

    Some publisher pages declare one bookFormat for every title (Anagrama's JSON-LD says
    Paperback even for hardcovers, «Tres cuentos» 2026-11), so the card offered «tapa blanda»
    beside Amazon's «tapa dura» for the very same EAN. Returns True when it corrected the book."""
    own=isbn10(isbn13(book.get('isbn13')) or '')
    found={o.get('formato') for o in book.get('formatos_compra') or []
           if own and asin_from_url(o.get('url'))==own and o.get('formato') in BINDING_LABELS}
    current=book.get('formato_edicion')
    if len(found)!=1 or current not in BINDING_LABELS or current in found:
        return False
    return apply_edition_binding(book,found.pop())


def apply_edition_binding(book,fmt):
    label,_,publisher=(book.get('edicion') or '').partition(' · ')
    book['formato_edicion']=fmt
    if publisher:
        book['edicion']=BINDING_LABELS[fmt]+' · '+publisher
    if label and isinstance(book.get('descripcion_breve'),str):
        book['descripcion_breve']=book['descripcion_breve'].replace(f'en {label.lower()}.',f'en {BINDING_LABELS[fmt].lower()}.')
    if book.get('encuadernacion'):
        book['encuadernacion']=BINDING_LABELS[fmt]
    return True


def adopt_ean_binding(book,offers):
    """Los ISBN 979 no tienen ISBN-10, así que reconcile_edition_binding no los corrige nunca. Si Amazon da precio con el
    EAN exacto del libro en una encuadernación impresa distinta a la que dice el editor y la nuestra no tiene precio, es la
    misma edición con otro nombre: «Atlas de islas remotas» (979) enseñaba «Tapa blanda: Ver precio» y su precio estaba en
    la tapa dura (22/11)."""
    current=book.get('formato_edicion')
    if current not in BINDING_LABELS or any(o.get('formato')==current and o.get('precio_centimos') for o in book.get('formatos_compra') or []):
        return False
    found={o['formato'] for o in offers if o.get('ean_exacto') and o.get('formato') in BINDING_LABELS and o['formato']!=current}
    return apply_edition_binding(book,found.pop()) if len(found)==1 else False


def prune_foreign_editions(book):
    """Drops stored offers of another edition in the book's own binding; returns how many."""
    options=book.get('formatos_compra') or []
    kept=[o for o in options if not foreign_edition(book,o.get('formato'),asin_from_url(o.get('url')))]
    if len(kept)!=len(options):
        book['formatos_compra']=kept
    return len(options)-len(kept)


def completar_familia(books):
    """Dos ediciones publicadas que Amazon reúne en la misma ficha enseñan los mismos formatos. «El palacio del agua» de
    bolsillo tenía la tapa dura, el Kindle y el audiolibro; la de tapa dura, solo el suyo (27/12). La prueba es de Amazon:
    una edición trae entre sus formatos el ASIN de la otra. Solo se añaden formatos que faltan y con precio, nunca los
    apuntados como ajenos o de terceros. Devuelve cuántos formatos se han añadido."""
    propio={}
    for b in books:
        if b.get('estado')=='publicado' and (asin:=isbn10(isbn13(b.get('isbn13')) or '') or asin_from_url(b.get('fuente_bibliografica_url'))):
            propio.setdefault(asin,b)
    vecinos={}
    for b in books:
        if b.get('estado')!='publicado':
            continue
        for o in b.get('formatos_compra') or []:
            otra=propio.get(asin_from_url(o.get('url')))
            if otra is not None and otra is not b and otra.get('idioma')==b.get('idioma'):
                vecinos.setdefault(b['id'],{})[otra['id']]=otra
                vecinos.setdefault(otra['id'],{})[b['id']]=b
    por_id={b['id']:b for b in books if b.get('id') in vecinos and b.get('estado')=='publicado'}
    antes={i:[dict(o) for o in b.get('formatos_compra') or []] for i,b in por_id.items()}
    total=0
    for i,b in por_id.items():
        tiene={o['formato'] for o in antes[i]}
        terceros=set((b.get('formatos_solo_terceros') or {}).get('formatos') or ())
        fuera=set(b.get('asin_ajenos') or ())|{asin_from_url(o.get('url')) for o in antes[i]}  # ni la misma edición con otro nombre
        nuevos={}
        for v in sorted(vecinos[i]):
            for o in antes[v]:
                if (o.get('precio_centimos') and o['formato'] not in tiene|terceros and asin_from_url(o.get('url')) not in fuera
                        and o.get('fecha_verificacion','')>nuevos.get(o['formato'],{}).get('fecha_verificacion','')):
                    nuevos[o['formato']]=dict(o)
        unidos=[*antes[i],*nuevos.values()]
        for raro in price_outliers({**b,'formatos_compra':unidos}):  # «Bodas de sangre», 318 € de un vendedor externo
            nuevos.pop(raro['formato'],None)
        if nuevos:
            b['formatos_compra']=sorted([*(b.get('formatos_compra') or []),*nuevos.values()],key=lambda o:FORMAT_ORDER.index(o['formato']))
            total+=len(nuevos)
    revision_al_dia(books)
    return total


def revision_al_dia(books):
    """La revisión de un libro nunca es anterior al precio más nuevo que tiene, venga de donde venga (28/12: 26 libros
    recibieron el de su edición hermana y el contrato de fechas dejó main en rojo). Repasa todos: cura también lo guardado."""
    return sum(subir_revision(b) for b in books)


def _dia(valor):
    try:
        return date.fromisoformat(valor)
    except (TypeError,ValueError):  # una fecha nula o rota no para el lote: la validación aparta ese libro
        return None


def subir_revision(b):
    revision=_dia(b.get('precios_amazon_revision'))
    dias=[d for o in b.get('formatos_compra') or [] if isinstance(o,dict) and o.get('precio_centimos') and (d:=_dia(o.get('fecha_verificacion')))]
    if not revision or not dias or max(dias)<=revision:
        return 0
    b['precios_amazon_revision']=max(dias).isoformat()
    return 1


def verified_formats(book):
    known={asin:fmt for o in book.get('formatos_compra',[])
           if not foreign_edition(book,(fmt:=o['formato']),(asin:=asin_from_url(o.get('url'))))}
    direct=asin_from_url(book.get('url_amazon_afiliada'))
    if direct and book.get('formato_edicion'):
        known.setdefault(direct,book['formato_edicion'])
    return {asin:fmt for asin,fmt in known.items() if asin}


def same_title(title,canonical):
    # Without an ISBN a prefix match is not enough ("Dune" vs "Dune Mesías"):
    # only subtitles in brackets or after a colon may differ.
    bare=lambda t: key(re.sub(r'\s*[\(\[].*?[\)\]]','',t).split(':')[0])
    return bool(bare(canonical)) and bare(title)==bare(canonical)


# Con el EAN exacto la edición ya está identificada; título y autor solo descartan un EAN mal
# asignado. Por eso se toleran el orden de serie («El despertar de la magia (Indomables 1)»),
# el sufijo de idioma y un nombre más largo («Diego Arboleda Rodríguez»), pero no otro libro
# ni otra persona.
_TITLE_NOISE={'spanish','edition','edicion','espanol','espanola','castellano','version'}


def _title_words(value):
    return {w for w in key(value).split() if w not in _TITLE_NOISE}


def isbn_title_matches(title,canonical):
    a,b=_title_words(title),_title_words(canonical)
    short,long_=sorted((a,b),key=len)
    return len(short)>=2 and short<=long_


# Palabras que distinguen una edición de otra del mismo libro: la ficha de una edición especial agrupa en sus
# formatos los de la normal («Neuromante (Edición especial)» frente a «Neuromante (NE)»), y su precio no es este.
EDITION_MARKS={'especial','limitada','ilustrada','coleccionista','aniversario','lujo','bolsillo','conmemorativa',
               # Otra obra con el mismo título: «El infinito en un junco (adaptación gráfica)» no es el ensayo (11/12).
               'adaptacion','grafica','grafico','comic','manga','resumen','abreviada','facil','bilingue','infantil','juvenil'}


def same_work(title,canonical):
    """Título de un ASIN ya verificado para el libro escrito de otra manera: mismas palabras en otro orden o con la
    serie entre paréntesis («Montando un pollo: Diario de Greg 21» = «Diario de Greg 21 - Montando un pollo»). No vale
    otra edición (marcas de edición distintas) ni otro tomo (números distintos)."""
    if _title_words(title)&EDITION_MARKS!=_title_words(canonical)&EDITION_MARKS:
        return False
    numbers=lambda t:set(re.findall(r'\d+',t))
    if numbers(title) and numbers(canonical) and not numbers(title)&numbers(canonical):
        return False
    bare=lambda t:_title_words(re.sub(r'[\(\[][^\)\]]*[\)\]]',' ',t))-EDITION_MARKS
    short,long_=sorted((bare(title),bare(canonical)),key=len)
    return len(short)>=2 and short<=long_


def other_title(title,canonical):
    """Otro libro, no el mismo escrito de otra manera: las palabras del título (sin subtítulo, serie entre paréntesis ni
    marcas de edición) no caben en las del libro ni al revés. La ficha de Amazon de «La madre» (Zavala) enlazaba como su
    Kindle «MANO A MANO. MADRE ESPERANZA», del mismo autor; la web lo enseñaba con el precio leído en la página (21/12)."""
    bare=lambda t:_title_words(re.sub(r'[\(\[][^\)\]]*[\)\]]',' ',t).split(':')[0])-EDITION_MARKS
    short,long_=sorted((bare(title),bare(canonical)),key=len)
    return bool(short) and not short<=long_


def drop_foreign_asins(book,strays):
    """Quita de formatos_compra los ASIN que la API dice que son otro libro y los apunta en asin_ajenos para que la
    lectura de la ficha (apply_audit) no los vuelva a poner. Devuelve los formatos quitados."""
    asins={s['asin'] for s in strays if s.get('libro_id')==book['id']}
    if not asins:
        return []
    options=book.get('formatos_compra') or []
    dropped=[o['formato'] for o in options if asin_from_url(o.get('url')) in asins]
    book['formatos_compra']=[o for o in options if asin_from_url(o.get('url')) not in asins]
    book['asin_ajenos']=sorted(set(book.get('asin_ajenos') or [])|asins)
    if 'audiolibro' in dropped and not any(o['formato']=='audiolibro' for o in book['formatos_compra']):
        for campo in ('narradores','duracion_audiolibro_min'):  # eran de la grabación que se va
            book.pop(campo,None)
    return dropped


def digital_title_matches(title,canonical):
    """Título de un Kindle o audiolibro (sin ISBN) frente al del libro: el mismo título con otra serie entre paréntesis,
    otro subtítulo o la puntuación cambiada («Mientras tanto... aquí estoy contigo.: Poemas…», «Generación inquilina: …
    (Ensayo)»). title_matches exige el texto entero y descartaba 9 de cada 60 Kindle que Amazon sí vende (11/12). No vale
    otra edición (marcas distintas) ni otro tomo (números sin nada en común)."""
    if _title_words(title)&EDITION_MARKS!=_title_words(canonical)&EDITION_MARKS:
        return False
    numbers=lambda t:set(re.findall(r'\d+',t))
    if numbers(title) and numbers(canonical) and not numbers(title)&numbers(canonical):
        return False
    if not subtitles_overlap(title,canonical):
        return False
    return same_title(title,canonical) or same_work(title,canonical)


def subtitle_words(title):
    parts=re.sub(r'\s*[\(\[].*?[\)\]]','',title).split(':',1)
    return _title_words(parts[1]) if len(parts)>1 else set()


def subtitles_overlap(title,canonical):
    """Dos títulos con subtítulo propio solo son el mismo libro si los subtítulos se parecen: «Dune: Mesías» y «Dune: Los
    hijos de Dune» tienen el mismo título antes de los dos puntos y son tomos distintos. Si uno no tiene subtítulo (Amazon
    lo omite a menudo) no hay nada que comparar."""
    a,b=subtitle_words(title),subtitle_words(canonical)
    if not a or not b:
        return True
    return len(a&b)*2>=min(len(a),len(b))


def loose_author_match(info,book):
    """Algún apellido o nombre (4 letras o más) en común con un autor de Amazon, que escribe «Apellido, Nombre», «Dra. Nombre»
    o un solo nombre de pila. Solo para un ASIN ya verificado: con el título coincidente basta."""
    theirs={w for c in amazon_list(amazon_dict(info.get('byLineInfo')).get('contributors'))
            if isinstance(c,dict) and isinstance(c.get('name'),str) and isinstance(c.get('role'),str) and key(c['role']) in {'author','autor'}
            for w in key(c['name']).split() if len(w)>=4}
    ours={w for n in book['autores'] if isinstance(n,str) for w in key(n).split() if len(w)>=4}
    return bool(theirs&ours)


def search_title(book):
    """Título para buscar en Amazon: sin subtítulo ni serie entre paréntesis. La búsqueda con el título entero («… 3
    (28 días)», «… : Libro 2 (Romantasy)») no devolvía nada en 5 de 9 Kindle que existen (11/12)."""
    title=re.sub(r'\s*[\(\[].*?[\)\]]','',book.get('titulo') or '').split(':')[0]
    return re.sub(r'\s+',' ',title).strip(' .') or (book.get('titulo') or '')


def isbn_author_matches(source,catalogued):
    a,b=key(source).split(),key(catalogued).split()
    if len(a)<2 or len(b)<2:
        return False
    short,long_=sorted((a,b),key=len)
    return set(short)<=set(long_)


def edition_matches(info,book,isbn_match):
    """Título y autor de un resultado de Amazon frente al libro: estricto sin ISBN,
    tolerante con el EAN exacto. Lo comparten select_offers y miss_reason."""
    title=amazon_dict(info.get('title')).get('displayValue','')
    if not isinstance(title,str):
        return False,False
    title_ok=title_matches(title,book['titulo']) or (isbn_match and isbn_title_matches(title,book['titulo']))
    contributors=[c for c in amazon_list(amazon_dict(info.get('byLineInfo')).get('contributors'))
                  if isinstance(c,dict) and isinstance(c.get('name'),str)]
    # Sin ISBN solo cuentan los autores; con el EAN exacto vale cualquier rol (ilustrador,
    # editor) para no perder ediciones en las que Amazon reparte los créditos de otro modo.
    authors=[c['name'] for c in contributors if isinstance(c.get('role'),str) and key(c['role']) in {'author','autor'}]
    author_ok=any(author_matches(a,n) for a in authors for n in book['autores'])
    if isbn_match and not author_ok:
        author_ok=any(author_matches(c['name'],n) or isbn_author_matches(c['name'],n)
                      for c in contributors for n in book['autores'])
    if isbn_match and not author_ok:
        # «Varios autores» frente a «AA. VV.»: la misma obra colectiva, no otra persona (08/11: 6 novedades sin precio).
        # Si nosotros solo tenemos un autor colectivo no hay persona que comprobar: basta el EAN con el título (Amazon
        # acredita a veces a la editorial, «¡Ya es Navidad!»). Un «AA. VV.» de Amazon no vale por una persona nuestra.
        ours=[n for n in book['autores'] if n]
        author_ok=bool(ours) and all(collective(n) for n in ours) and title_ok
    return title_ok,author_ok


def collective(name):
    return re.sub(r'[^a-z]','',key(name)) in {'variosautores','autoresvarios','aavv','vvaa','varios'}


def item_isbn_match(info,wanted):
    eans=amazon_list(amazon_dict(amazon_dict(info.get('externalIds')).get('eans')).get('displayValues'))
    return bool(wanted) and wanted in {isbn13(v) for v in eans if isinstance(v,str)}


def item_languages(info):
    return amazon_list(amazon_dict(amazon_dict(info.get('contentInfo')).get('languages')).get('displayValues'))


def in_spanish(info):
    return any(isinstance(l,dict) and isinstance(l.get('displayValue'),str)
               and key(l['displayValue']) in {'espanol','spanish','castellano'} for l in item_languages(info))


def amazon_dict(value):
    return value if isinstance(value,dict) else {}


def amazon_list(value):
    return value if isinstance(value,list) else []


def relabel_pocket(book,asin):
    """La tapa blanda guardada con el ASIN que Amazon vende como «Libro de bolsillo» pasa a bolsillo, salvo que el libro
    ya tenga otro bolsillo: entonces se queda como estaba y el barrido la marca como formato discrepante."""
    options=book.get('formatos_compra') or []
    if any(o.get('formato')=='bolsillo' and asin_from_url(o.get('url'))!=asin for o in options):
        return 'tapa-blanda'
    for o in options:
        if o.get('formato')=='tapa-blanda' and asin_from_url(o.get('url'))==asin:
            o['formato']='bolsillo'
    if book.get('formato_edicion')=='tapa-blanda' and asin_from_url(book.get('url_amazon_afiliada'))==asin:
        book['formato_edicion']='bolsillo'
    return 'bolsillo'


def select_offers(book,payload,tag,now,mismatches=None,family=None,strays=None):
    """Ofertas de la respuesta que son de este libro. `strays` recibe los ASIN guardados como formato del libro cuyo
    título en la API es otro libro (other_title): el barrido los quita de la ficha y los deja para revisar."""
    if not re.fullmatch(r'[A-Za-z0-9-]+',tag):
        raise ValueError('Invalid partner tag')
    now=now.astimezone(timezone.utc)
    payload=amazon_dict(payload)
    container=next((value for field in ('searchResult','itemsResult','itemResults')
                    if isinstance((value:=payload.get(field)),dict)),{})
    offers={}
    relaxed_fmt={}
    wanted=isbn13(book.get('isbn13'))
    if not wanted:
        return []
    known=verified_formats(book)
    # Los hermanos que Amazon agrupa con la edición del libro (getVariations) son sus formatos: no se vuelve a juzgar su título.
    known={**(family or {}),**known}
    # La edición propia (su ISBN-10 y el ASIN del enlace del libro) nunca es «otro libro».
    own={isbn10(wanted),asin_from_url(book.get('url_amazon_afiliada'))}-{None,''}
    for item in amazon_list(container.get('items')):
        if not isinstance(item,dict):
            continue
        asin=item.get('asin','')
        if not isinstance(asin,str) or not re.fullmatch(r'[A-Z0-9]{10}',asin):
            continue
        info=amazon_dict(item.get('itemInfo'))
        title=amazon_dict(info.get('title')).get('displayValue','')
        isbn_match=item_isbn_match(info,wanted)
        title_ok,author_ok=edition_matches(info,book,isbn_match)
        if asin in known and not (title_ok and author_ok) and isinstance(title,str):
            # ASIN ya guardado para este libro: basta el mismo título en otro orden (sin cambiar edición ni tomo), y
            # con su EAN exacto y el título bien no hace falta que Amazon escriba el autor igual. Sin esto, 31 de 39
            # formatos quedaban en «Ver precio» con precio en la API (08/11).
            title_ok=title_ok or same_work(title,book['titulo'])
            author_ok=author_ok or (isbn_match and title_ok)
        binding_value=amazon_dict(amazon_dict(info.get('classifications')).get('binding')).get('displayValue','')
        binding=key(binding_value) if isinstance(binding_value,str) else ''
        relaxed=False
        if asin in known and known[asin] in DIGITAL_FORMATS and not (title_ok and author_ok) and isinstance(title,str):
            # El Kindle o el audio que la propia ficha del libro enlaza como su formato hermano ya lo dio por bueno Amazon:
            # solo se descarta otro título o a otra persona. 293 de 309 de estos ASIN seguían sin precio, y la web no los
            # enseña sin precio, sobre todo por «González, Dra.Olga» frente a «Olga González Domínguez» (11/12). La edición
            # especial sigue sin tomar el precio del Kindle de la normal.
            title_ok=title_ok or digital_title_matches(title,book['titulo'])
            author_ok=author_ok or loose_author_match(info,book)
        if not title_ok and author_ok and BINDINGS.get(binding) in DIGITAL_FORMATS and isinstance(title,str):
            # Kindle y audiolibro no tienen ISBN: el mismo título con otra serie o subtítulo es el mismo libro si el autor
            # coincide (11/12: 9 de 60 fichas sin el Kindle que Amazon vende).
            title_ok=relaxed=digital_title_matches(title,book['titulo'])
        if family and asin in family:
            title_ok=author_ok=True
        if (strays is not None and not title_ok and asin in known and not isbn_match and asin not in own
                and isinstance(title,str) and other_title(title,book['titulo'])):
            strays.append({'libro_id':book['id'],'asin':asin,'formato':known[asin],'titulo_amazon':title[:120]})
        if not (title_ok and author_ok):
            continue
        # Con el EAN exacto el ASIN es esta edición: si Amazon la encuaderna con un nombre que no traducimos («Libro
        # de cartón», «Libro de tela», «Estuche»), su formato es el de la edición (08/11: 9 novedades sin precio).
        fmt=known.get(asin) or BINDINGS.get(binding) or (isbn_match and book.get('formato_edicion')) or None
        if fmt and foreign_edition(book,fmt,asin) and not isbn_match:
            continue  # Otra edición en la misma encuadernación: su precio no es el de esta.
        if asin in known and fmt=='tapa-blanda' and BINDINGS.get(binding)=='bolsillo':
            # El bolsillo no es tapa blanda (David, 21/12): la edición guardada como tapa blanda que Amazon encuaderna
            # como bolsillo pasa a bolsillo en la ficha, y su precio entra como bolsillo.
            fmt=known[asin]=relabel_pocket(book,asin)
        if asin in known and BINDINGS.get(binding,fmt)!=fmt and not (fmt=='bolsillo' and BINDINGS.get(binding)=='tapa-blanda'):
            # Amazon manda sobre el formato de su ASIN: un precio de tapa dura no se publica como tapa blanda.
            if mismatches is not None:
                mismatches.append({'libro_id':book['id'],'asin':asin,'guardado':fmt,'amazon':BINDINGS[binding]})
            continue
        # Audible no declara idioma (la lista llega vacía): vale el título y el autor; una edición en otro idioma lo
        # traduce en el título. El Kindle sí lo declara y debe ser español.
        # Un audiolibro sin idioma declarado solo vale con un título distintivo (3 palabras o más): «Coraline» sin idioma
        # puede ser el audio en inglés; «El infinito en un junco» no existe con ese título en otro idioma.
        unlabelled=fmt=='audiolibro' and not item_languages(info) and len(_title_words(re.sub(r'\s*[\(\[].*?[\)\]]','',title).split(':')[0]))>=3
        digital=fmt in DIGITAL_FORMATS and (same_title(title,book['titulo']) or relaxed) and (in_spanish(info) or unlabelled)
        if not fmt or (asin not in known and not isbn_match and not digital):
            continue
        for listing in amazon_list(amazon_dict(item.get('offersV2')).get('listings')):
            if not isinstance(listing,dict):
                continue
            if amazon_dict(listing.get('condition')).get('value')!='New' or listing.get('type'):
                continue  # Exclude subscriptions, lightning/limited and conditional deals.
            if listing.get('dealDetails') is not None and not isinstance(listing['dealDetails'],dict):
                continue
            deal=amazon_dict(listing.get('dealDetails'))
            access=deal.get('accessType')
            if access and access!='ALL':
                continue
            expires=now+timedelta(hours=24)
            try:
                if deal.get('startTime') and datetime.fromisoformat(deal['startTime'].replace('Z','+00:00'))>now:
                    continue
                if deal.get('endTime'):
                    expires=min(expires,datetime.fromisoformat(deal['endTime'].replace('Z','+00:00')))
                if expires<=now:
                    continue
            except (ValueError,TypeError):
                continue
            availability=amazon_dict(listing.get('availability')).get('type')
            # Creators devuelve IN_STOCK_SCARCE («solo quedan 2»); PA-API lo escribía sin guiones bajos. AVAILABLE_DATE
            # es la preventa con fecha de llegada: la mitad de las novedades sin precio del 08/11.
            if not isinstance(availability,str) or availability.replace('_','') not in {'INSTOCK','INSTOCKSCARCE','LEADTIME','PREORDER','AVAILABLEDATE'}:
                continue
            price=amazon_dict(listing.get('price'))
            cents=money_cents(price.get('money'))
            if cents is None or not precio_minimo(fmt)<=cents<=PRICE_MAX_CENTS:
                continue
            offer={'libro_id':book['id'],'formato':fmt,'tipo':'compra','moneda':'EUR',
                   'precio_centimos':cents,'url':offer_url(item,asin,tag),'ean_exacto':bool(isbn_match),
                   'actualizado_en':now.isoformat(timespec='seconds').replace('+00:00','Z'),
                   'caduca_en':expires.isoformat(timespec='seconds').replace('+00:00','Z')}
            reference=money_cents(amazon_dict(price.get('savingBasis')).get('money'))
            if precio_de_socio_audible(fmt,cents,reference):
                offer['precio_centimos']=cents=reference  # el precio sin suscripción; el de socio no es el del libro
            elif reference and reference>cents:
                offer['precio_referencia_centimos']=reference
            if (estado:=disponibilidad_schema(availability,book,now.date().isoformat())):
                offer['disponibilidad']=estado
            # Con el título idéntico no se cambia por uno parecido más barato: el parecido es el último recurso.
            if fmt not in offers or (relaxed,cents)<(relaxed_fmt[fmt],offers[fmt]['precio_centimos']):
                offers[fmt]=offer
                relaxed_fmt[fmt]=relaxed
    return list(offers.values())


# Lo que Amazon dice de una oferta -> ItemAvailability de schema.org. «Quedan 2» es en venta (distinguirlo reescribiría
# fichas cada noche). LEADTIME («se envía en N semanas») no tiene equivalente exacto: no se declara.
DISPONIBILIDAD_AMAZON={'INSTOCK':'InStock','INSTOCKSCARCE':'InStock','PREORDER':'PreOrder'}


def disponibilidad_schema(tipo,book,today):
    """InStock, PreOrder o BackOrder según el `availability.type` de Amazon; None si no dice ninguna de las tres."""
    tipo=tipo.replace('_','')
    if tipo=='AVAILABLEDATE':  # con fecha de llegada: preventa si el libro no ha salido; si ya salió, reposición
        return 'PreOrder' if (book.get('fecha_publicacion') or '')>today else 'BackOrder'
    return DISPONIBILIDAD_AMAZON.get(tipo)


class NotFound(RuntimeError):
    """404 de Creators: la búsqueda no tiene resultados (no es una caída)."""


class AccessDenied(RuntimeError):
    """Sin acceso a Creators (cuenta no elegible o 401 tras renovar el token): la noche se para, no se reintenta.
    Conserva el texto de RuntimeError para quien lo registra; las decisiones se toman por el tipo."""


class Unavailable(RuntimeError):
    """Creators no responde (429/5xx o red) ni tras los reintentos. No dice nada del libro pedido."""


# Cortacircuitos (caso 10 de la revisión GPT, 25/11): con Creators caído cada petición agotaba sus reintentos
# (~20-100 s) y un presupuesto de 1500 peticiones pasaba de los 240 min del job: la carga moría por timeout y el
# reintento repetía lo mismo. Tras CORTE caídas seguidas se deja de llamar; cada SONDEO llamadas se prueba una.
CORTE, SONDEO = 5, 25


# Reintentos tomados de sergioteula/python-amazon-paapi (MIT, amazon_creatorsapi/core/retry.py):
# 429 y 5xx con espera exponencial o la que pida Retry-After; un 401 renueva el token una vez.
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
TOKEN_URL = 'https://api.amazon.co.uk/auth/o2/token'


class CreatorsPrices:
    def __init__(self,client_id,secret,tag):
        self.client_id,self.secret,self.tag=client_id,secret,tag
        self.token=None
        self.expires=0.0
        self.last=0
        self.caidas=0  # Unavailable seguidos; un éxito o un error del propio pedido lo pone a 0
        self.saltadas=0
        self.auth_malas=0  # 200 de autenticación sin token seguidos: cuentan como caídas aunque el POST «salga bien»

    @property
    def caido(self):
        return self.caidas>=CORTE

    def post(self,url,payload,headers=None,retries=3):
        if self.caido:
            self.saltadas+=1
            if self.saltadas%SONDEO:
                raise Unavailable(f'Amazon Creators unavailable (cortado tras {self.caidas} caídas seguidas)')
        try:
            result=self._post(url,payload,headers,retries)
        except Unavailable:
            self.caidas+=1
            raise
        except RuntimeError:
            self.caidas=0
            raise
        self.caidas=0
        return result

    def _post(self,url,payload,headers=None,retries=3):
        attempt,refreshed=0,False
        while True:
            time.sleep(max(0,SECONDS_PER_REQUEST-(time.monotonic()-self.last)))
            self.last=time.monotonic()
            request=Request(url,data=json.dumps(payload).encode(),method='POST',
                            headers={'Content-Type':'application/json',**(headers or {})})
            try:
                with urlopen(request,timeout=20) as response:
                    raw=response.read()
                result=json.loads(raw)
            except HTTPError as exc:
                try:
                    error=json.loads(exc.read(20000))
                except (ValueError,AttributeError,TypeError):
                    error={}
                if not isinstance(error,dict):
                    error={}
                if exc.code==401 and headers and 'Authorization' in headers and not refreshed:
                    # Token caducado a mitad de un recorrido largo: uno nuevo y se repite la petición.
                    refreshed=True
                    self.token=None
                    headers={**headers,**self.headers()}
                    continue
                if exc.code in RETRY_STATUS and attempt<retries:
                    wait=error.get('retryAfterSeconds') or (exc.headers or {}).get('Retry-After')
                    try:
                        wait=min(60.0,max(1.0,float(wait)))
                    except (TypeError,ValueError):
                        wait=min(30.0,2.0*2**attempt)
                    attempt+=1
                    time.sleep(wait)
                    continue
                if exc.code==403 and ('eligib' in str(error.get('message','')).lower() or any(e.get('code')=='AssociateNotEligible' for e in amazon_list(error.get('errors')) if isinstance(e,dict))):
                    raise AccessDenied('pending_amazon_eligibility') from exc
                if exc.code==404:
                    raise NotFound('Amazon Creators HTTP 404') from exc
                kind=AccessDenied if exc.code==401 else Unavailable if exc.code in RETRY_STATUS else RuntimeError
                raise kind(f'Amazon Creators HTTP {exc.code}') from exc
            # Un 200 con HTML de un intermediario, cuerpo vacío o cortado (JSON roto, IncompleteRead) es tan pasajero
            # como un corte de red: se reintenta y cuenta para el cortacircuitos (R3-03 de GPT, 25/11). Antes salía
            # como ValueError, que los llamantes (except RuntimeError) no esperan, y tumbaba la fase entera.
            except (URLError,TimeoutError,ConnectionError,http.client.HTTPException,ValueError) as exc:
                if attempt<retries:
                    attempt+=1
                    time.sleep(min(30.0,2.0*2**attempt))
                    continue
                raise Unavailable('Amazon Creators unavailable') from exc
            if not isinstance(result,dict):
                raise RuntimeError('Invalid Amazon Creators response')
            return result

    def headers(self):
        # El token dura ~1 h: se renueva 30 s antes de caducar, como hace python-amazon-paapi.
        if not self.token or time.time()>=self.expires:
            data=self.post(TOKEN_URL,{
                'grant_type':'client_credentials','client_id':self.client_id,
                'client_secret':self.secret,'scope':'creatorsapi::default'})
            token=data.get('access_token')
            if not isinstance(token,str) or not token.strip():
                # 200 sin token usable (R3-04): un fallo del proveedor con tipo, no un KeyError/TypeError suelto.
                self.auth_malas+=1
                self.caidas=self.auth_malas
                raise Unavailable('Amazon Creators: respuesta de autenticación sin token válido')
            self.auth_malas=0
            self.token=token
            try:
                life=float(data.get('expires_in') or 3600)
            except (TypeError,ValueError):
                life=3600.0
            self.expires=time.time()+max(60.0,life-30)
        return {'Authorization':'Bearer '+self.token,'x-marketplace':'www.amazon.es'}

    def __call__(self,book):
        headers=self.headers()
        common={'marketplace':'www.amazon.es','partnerTag':self.tag,'condition':'New',
                'currencyOfPreference':'EUR','resources':RESOURCES}
        known=verified_formats(book)
        if known:
            operation='getItems'
            common.update(itemIds=list(known)[:10],itemIdType='ASIN')
        else:
            operation='searchItems'
            common.update(keywords=book['isbn13'],searchIndex='Books',itemCount=10)
        return self.post('https://creatorsapi.amazon/catalog/v1/'+operation,common,headers)

    def items(self,asins):
        # One request prices up to ten ASINs, whichever books they belong to.
        return self.post('https://creatorsapi.amazon/catalog/v1/getItems',{
            'marketplace':'www.amazon.es','partnerTag':self.tag,'condition':'New',
            'currencyOfPreference':'EUR','resources':RESOURCES,
            'itemIds':list(asins)[:10],'itemIdType':'ASIN'},self.headers())

    def variations(self,asin):
        # Todos los formatos de un libro con su ASIN en UNA petición (getVariations): Kindle, Audible, tapa dura y blanda
        # que Amazon agrupa en su ficha. No depende del título ni del autor, que es lo que perdía los Kindle de
        # «Sangre roja y poder azul» (título con editorial y colección; 14/12). Se devuelve con la forma de getItems.
        payload=self.post('https://creatorsapi.amazon/catalog/v1/getVariations',{
            'marketplace':'www.amazon.es','partnerTag':self.tag,'condition':'New','currencyOfPreference':'EUR',
            'resources':RESOURCES+['itemInfo.contentInfo'],'asin':asin,'variationCount':10},self.headers())
        result=amazon_dict(payload.get('variationsResult'))
        out={'itemsResult':{'items':amazon_list(result.get('items'))}} if result.get('items') else {}
        if payload.get('errors'):
            out['errors']=payload['errors']
        return out

    def discover(self,book):
        # Kindle editions have their own ASIN and no ISBN: they are searched in the Kindle store itself (ten results
        # across all departments miss the Kindle of a saga's later volumes). The query is the short title plus the
        # author: with the whole title and its series in brackets Amazon answered nothing for 5 of 9 Kindle that exist.
        return self.post('https://creatorsapi.amazon/catalog/v1/searchItems',{
            'marketplace':'www.amazon.es','partnerTag':self.tag,'condition':'New',
            'currencyOfPreference':'EUR','resources':RESOURCES+['itemInfo.contentInfo'],
            'keywords':search_title(book)+' '+book['autores'][0],'searchIndex':'KindleStore','itemCount':10},
            self.headers())

    def discover_audio(self,book):
        # Audible audiobooks are not in the Kindle store, and without the word «audible» the Books index buries them
        # under the paper editions: with it they come first (11/12, «El infinito en un junco»).
        return self.post('https://creatorsapi.amazon/catalog/v1/searchItems',{
            'marketplace':'www.amazon.es','partnerTag':self.tag,'condition':'New',
            'currencyOfPreference':'EUR','resources':RESOURCES+['itemInfo.contentInfo'],
            'keywords':search_title(book)+' '+book['autores'][0]+' audible','searchIndex':'Books','itemCount':10},
            self.headers())


def family_of(book,payload,anchor):
    """{asin: formato} de los hermanos de una respuesta de getVariations, o {} si no se puede dar por buena: el ASIN
    preguntado debe estar en la respuesta y ser esta edición (su EAN exacto) o uno ya verificado del libro. Amazon
    agrupa en la ficha todos los formatos de la obra: no hace falta que el título del Kindle se parezca al nuestro."""
    container=amazon_dict(amazon_dict(payload).get('itemsResult'))
    items={i['asin']:i for i in amazon_list(container.get('items'))
           if isinstance(i,dict) and isinstance(i.get('asin'),str) and re.fullmatch(r'[A-Z0-9]{10}',i['asin'])}
    head=items.get(anchor)
    if not head:
        return {}
    if anchor not in verified_formats(book) and not item_isbn_match(amazon_dict(head.get('itemInfo')),isbn13(book.get('isbn13'))):
        return {}
    family={}
    for asin,item in items.items():
        binding=amazon_dict(amazon_dict(amazon_dict(item.get('itemInfo')).get('classifications')).get('binding')).get('displayValue')
        if isinstance(binding,str) and (fmt:=BINDINGS.get(key(binding))):
            family[asin]=fmt
    return family


def add_unpriced_digital(book,family,tag,day):
    """Kindle y audiolibro que Amazon agrupa con la edición (getVariations) pero sin oferta con precio (Audible casi nunca
    la da; un Kindle sin stock): el enlace es igual de válido que el de la lectura de la ficha y el precio llega cuando
    Amazon lo dé. Sin esto, un libro con Kindle y sin precio quedaba sin él (control 14/12)."""
    options=book.setdefault('formatos_compra',[])
    have={o['formato'] for o in options}
    added=0
    for asin,fmt in (family or {}).items():
        if fmt in ('ebook','audiolibro') and fmt not in have and re.fullmatch(r'B[A-Z0-9]{9}',asin):
            options.append({'formato':fmt,'url':f'https://www.amazon.es/dp/{asin}?tag={tag}',
                            'fuente_url':f'https://www.amazon.es/dp/{asin}','fecha_verificacion':day})
            have.add(fmt)
            added+=1
    options.sort(key=lambda o:FORMAT_ORDER.index(o['formato']))
    return added


def store_prices(book,offers,day):
    """Prices live in formatos_compra and stay on the page until a newer one arrives."""
    offers=list(offers)
    reconcile_edition_binding(book)
    adopt_ean_binding(book,offers)
    prune_foreign_editions(book)
    options=[dict(o) for o in book.get('formatos_compra',[])]
    by_format={o['formato']:o for o in options}
    added=0
    for offer in offers:
        asin=asin_from_url(offer['url'])
        current=by_format.get(offer['formato'])
        if current is None:
            current={'formato':offer['formato'],'url':offer['url'],
                     'fuente_url':f'https://www.amazon.es/dp/{asin}','fecha_verificacion':day}
            options.append(current); by_format[offer['formato']]=current
            added+=1
        elif asin_from_url(current.get('url')) not in (None,asin):
            continue  # An already verified edition is never replaced by another ASIN.
        if offer['formato'] in ('ebook','audiolibro') and offer.get('precio_referencia_centimos') in print_prices(book):
            offer={k:v for k,v in offer.items() if k!='precio_referencia_centimos'}  # Kindle «versión impresa», no descuento
        price_drop(current,offer,day)
        current.update(url=offer['url'],precio_centimos=offer['precio_centimos'],fecha_verificacion=day)
        anotar_disponibilidad(current,offer.get('disponibilidad'))
    order=list(FORMAT_ORDER)
    book['formatos_compra']=sorted(options,key=lambda o:order.index(o['formato']))
    reconcile_edition_binding(book)  # The own ASIN may have just been priced for the first time.
    return added


# Un precio en papel más de cuatro veces el PVP o el de otra edición en papel del mismo libro es de un vendedor externo
# o de otra cosa: «Veinticuatro horas en la vida de una mujer», tapa dura a 312 € (21/12). No se publica y va a revisión.
# No es raro un papel por debajo de 40 € ni uno en torno a su propio PVP: «Niebla» en tapa dura a 18,45 € junto a un
# bolsillo de 3,57 €, o «El conde Lucanor» a 25,55 € con PVP de 26,90 €, son precios buenos (medido el 26/12).
PRICE_OUTLIER_FACTOR=4
PRICE_OUTLIER_MIN=4000
PAPER_FORMATS=('tapa-blanda','tapa-dura','bolsillo')


def price_outliers(book):
    """Precios en papel desorbitados frente al PVP o al formato en papel más barato del libro, sin tocar nada:
    [{libro_id, formato, asin, precio_centimos, referencia_centimos}]. Lo usan el barrido, la ficha y el reparador."""
    paper=[o for o in book.get('formatos_compra') or [] if isinstance(o,dict) and o.get('formato') in PAPER_FORMATS and isinstance(o.get('precio_centimos'),int)]
    out=[]
    for option in paper:
        pvp=book.get('pvp_centimos') if isinstance(book.get('pvp_centimos'),int) else None
        if option['precio_centimos']<PRICE_OUTLIER_MIN or (pvp and option['precio_centimos']<=1.25*pvp):
            continue
        others=[o['precio_centimos'] for o in paper if o is not option]+([pvp] if pvp else [])
        reference=min((c for c in others if c>0),default=None)
        if reference and option['precio_centimos']>PRICE_OUTLIER_FACTOR*reference:
            out.append({'libro_id':book.get('id'),'formato':option['formato'],'asin':asin_from_url(option.get('url')),
                        'precio_centimos':option['precio_centimos'],'referencia_centimos':reference})
    return out


def drop_price_outliers(book):
    """Quita esos precios (la oferta sigue, sin precio) y devuelve la lista para el informe de revisión."""
    out=price_outliers(book)
    for row in out:
        option=next(o for o in book['formatos_compra'] if o.get('formato')==row['formato'])
        option.pop('precio_centimos',None); option.pop('precio_referencia_centimos',None)
    return out


def print_prices(book):
    """PVP y precios en papel: Amazon da el de la versión impresa como savingBasis de los ebooks."""
    out={book.get('pvp_centimos')}
    for o in book.get('formatos_compra',[]):
        if o.get('formato') not in ('ebook','audiolibro'):
            out|={o.get('precio_centimos'),o.get('precio_referencia_centimos')}
    return out-{None}


def anotar_disponibilidad(option,estado):
    """La disponibilidad es la de la misma lectura que el precio: si esta no la dice, la anterior se borra."""
    if estado:
        option['disponibilidad']=estado
    else:
        option.pop('disponibilidad',None)


def price_drop(current,offer,day):
    """Keep only Amazon's list price (savingBasis): a drop against our own earlier price is not shown as an offer."""
    price=offer['precio_centimos']
    reference=offer.get('precio_referencia_centimos')
    if reference and reference>price:
        current['precio_referencia_centimos']=reference
    else:
        current.pop('precio_referencia_centimos',None)
    current.pop('precio_anterior_centimos',None); current.pop('bajada_fecha',None)  # legacy fields


# «Bolsillo» es otra edición en tapa blanda que Amazon ofrece en el selector de la ficha: se enseña como un formato más
# con su precio (David, 21/12). No cuenta para dar por buscados los formatos (DISCOVERY_FORMATS): muchos libros no lo tienen.
FORMAT_ORDER=('tapa-blanda','tapa-dura','bolsillo','ebook','audiolibro')
DISCOVERY_FORMATS=('tapa-blanda','tapa-dura','ebook','audiolibro')
# Kindle/audiobook editions often appear months after the print one: look again
# after this long, so books without a digital edition do not spend quota nightly.
REDISCOVER_AFTER=timedelta(days=90)
# A book with nothing to buy yet is looked for by title weekly; its printed edition
# is still asked for every night by ISBN-10 in the shared getItems batches.
UNLISTED_REDISCOVER_AFTER=timedelta(days=7)
# Audible suele llegar días después del papel: segunda búsqueda a las dos semanas de la salida.
RELEASE_RECHECK=timedelta(days=14)
# Books priced together: their ASINs fill getItems batches of ten across books.
PRICE_GROUP=50


def release_checkpoints(book):
    """Fechas tras las que se vuelve a buscar el Kindle y el audiolibro: el día de salida y dos semanas después.
    Amazon los da de alta al publicarse, no cuando se anuncia la edición impresa: «Los fuegos de Diciembre» se buscó
    el 03/11 para salir el 10/12 y su audiolibro no entraba hasta 90 días después (10/12)."""
    try:
        published=date.fromisoformat(str(book.get('fecha_publicacion') or ''))
    except ValueError:
        return ()
    return (published,published+RELEASE_RECHECK)


# Día en que la búsqueda de formatos pasó a la consulta corta y a la búsqueda de audiolibros (11/12). Un libro buscado antes
# de ese día sin Kindle o sin audiolibro se vuelve a buscar una vez con el método nuevo, sin esperar los 90 días.
DISCOVERY_METHOD_DAY=date(2026,12,15)
# Tiempo de cada carga que se dedica al relleno de los libros buscados con un método anterior. No es un tope de peticiones (el
# único es el de Amazon: 1 por segundo y 8640 al día, más el 429): es lo que cabe en la ventana del job (240 min con el barrido de
# precios, portadas y publicación). Cada libro cuesta una petición (getVariations) y, si tiene Kindle y no audio, otra del
# audio: ~1,4 peticiones a 1,1 s. Los más recientes primero; lo que no cabe vuelve la noche siguiente.
BACKFILL_MINUTES=90
SECONDS_PER_REQUEST=1.1
BACKFILL_BOOKS_PER_DAY=int(BACKFILL_MINUTES*60/(1.4*SECONDS_PER_REQUEST))  # estimación para el informe de pendientes


def discovery_reason(book,now):
    """Por qué toca buscar Kindle y audiolibro: 'nuevo' (nunca buscado), 'hito' (día de salida o dos semanas después),
    'espera' (pasó la espera de 90 o 7 días) o 'metodo' (buscado antes de DISCOVERY_METHOD_DAY). None si no toca."""
    formats={o['formato'] for o in book.get('formatos_compra',[])}
    # Los cuatro formatos, no solo los digitales: con Kindle y audiolibro, la otra edición en papel (tapa dura o blanda,
    # otro ASIN) no se buscaba nunca; 681 libros publicados estaban así (16/12). getVariations la trae con la misma petición.
    if set(DISCOVERY_FORMATS)<=formats:
        return None
    searched=book.get('formatos_amazon_buscados')
    if not searched:
        return 'nuevo'
    searched=date.fromisoformat(searched)
    if any(searched<check<=now.date() for check in release_checkpoints(book)):
        return 'hito'
    wait=REDISCOVER_AFTER if formats else UNLISTED_REDISCOVER_AFTER
    if now.date()-searched>=wait:
        return 'espera'
    if searched<DISCOVERY_METHOD_DAY<=now.date():
        return 'metodo'
    return None


def needs_discovery(book,now):
    return discovery_reason(book,now) is not None


def wants_audio_search(book,found):
    """El audiolibro solo se busca si el libro tiene (o acaba de encontrar) Kindle: Audible edita lo que ya sale en digital,
    y así la búsqueda extra cae a la mitad de los libros."""
    have={o['formato'] for o in book.get('formatos_compra',[])}|set(found)
    return 'audiolibro' not in have and 'ebook' in have


def discovery_queue(books,now,day):
    """Libros a los que hoy se les busca Kindle y audiolibro, por orden: primero los nuevos, hitos y esperas cumplidas
    (todos), luego todos los de cambio de método, los más recientes primero; refresh_offers corta el relleno por tiempo
    (BACKFILL_MINUTES), no por número de libros. Los ya buscados hoy no vuelven a salir (varias cargas el mismo día no repiten)."""
    reasons={b['id']:discovery_reason(b,now) for b in books}
    natural=[b for b in books if reasons[b['id']] in ('nuevo','hito','espera')]
    backfill=sorted((b for b in books if reasons[b['id']]=='metodo'),
                    key=lambda b:str(b.get('fecha_publicacion') or ''),reverse=True)
    return natural+backfill


RELEASE_WATCH_DAYS=3


def releases_soon(book,now):
    """Out today (the run starts before midnight UTC) or in the next few days."""
    try:
        published=date.fromisoformat(str(book.get('fecha_publicacion') or ''))
    except ValueError:
        return False
    return now.date()<=published<=now.date()+timedelta(days=RELEASE_WATCH_DAYS)


RECENT_RELEASE_DAYS=7


def recently_released(book,now):
    """Salió hace menos de RECENT_RELEASE_DAYS (sin contar hoy, que ya cubre releases_soon)."""
    try:
        published=date.fromisoformat(str(book.get('fecha_publicacion') or ''))
    except ValueError:
        return False
    return now.date()-timedelta(days=RECENT_RELEASE_DAYS)<=published<now.date()


def price_asins(book,batched=True):
    """ASINs that price this book: the verified ones or, for a 978 book still without
    one, its ISBN-10 (the ASIN of the printed edition; the ISBN check in select_offers
    rejects anything else). {asin: formato or None}."""
    known=verified_formats(book)
    if known or not batched:
        return known
    alt=isbn10(isbn13(book.get('isbn13')) or '')
    return {alt:None} if alt else {}


# Format selector (twister) of an Amazon product page. Creators search hardly ever
# returns Audible audiobooks and misses many Kindle/hardcover siblings; the page of
# an ASIN already verified for the book lists them all with their own ASIN.
SWATCHES={'KINDLE':'ebook','AUDIO_DOWNLOAD':'audiolibro','AUDIOBOOK':'audiolibro',
          'HARDCOVER':'tapa-dura','PAPERBACK':'tapa-blanda','MASS_MARKET_PAPERBACK':'tapa-blanda'}
PAGE_REDISCOVER_AFTER=timedelta(days=30)


# Bloque que deja scripts/amazon_edge.py al final del HTML: lo que el navegador pintó (selector de formatos con ASIN y
# precio, detalles, más vendidos, migas, precios de Audible). Sin él (HTML de urllib) los lectores siguen como antes.
EDGE_EXTRACT=re.compile(r'<script type="application/json" id="edge-extract">(.*?)</script>',re.S)


def edge_extract(document):
    m=EDGE_EXTRACT.search(document or '')
    if not m:
        return {}
    try:
        data=json.loads(m.group(1))
    except ValueError:
        return {}
    return data if isinstance(data,dict) else {}


def euros_cents(text):
    """'19,90€', '1.234,56 €' -> céntimos; None si no es un precio."""
    m=re.search(r'(\d{1,3}(?:\.\d{3})+|\d+),(\d{2})',text or '')
    return int(m.group(1).replace('.',''))*100+int(m.group(2)) if m else None


def edge_format(nombre):
    return BINDINGS.get(key(nombre or ''))


# El CD de audio no es el audiolibro que enlazamos (Audible); «Libro de bolsillo» es su propio formato (bolsillo), nunca
# la tapa blanda.
EDGE_SKIP={'cd de audio','audio cd'}
POCKET='libro de bolsillo'


def edge_formats(document):
    """Opciones del selector pintado, la seleccionada primero y el bolsillo al final: [(formato, item)]."""
    items=[i for i in edge_extract(document).get('formatos') or [] if isinstance(i,dict) and isinstance(i.get('asin'),str)]
    items.sort(key=lambda i:(not i.get('seleccionado'),key(i.get('nombre') or '')==POCKET))
    return [(fmt,i) for i in items if key(i.get('nombre') or '') not in EDGE_SKIP and (fmt:=edge_format(i.get('nombre')))]


def swatch_formats(document,asin):
    """{formato: ASIN} from a product page; the selected swatch is the page's own ASIN."""
    found={}
    for fmt,item in edge_formats(document):
        if fmt not in found:
            found[fmt]=asin if item.get('seleccionado') else item['asin']
    if found:
        return found
    for m in re.finditer(r'id="tmm-grid-swatch-([A-Z_]+)"(.*?)(?=id="tmm-grid-swatch-|</ul>)',document,re.S):
        fmt=SWATCHES.get(m.group(1))
        if not fmt or fmt in found:
            continue
        block=m.group(2)[:4000]
        if re.match(r'[^>]*\bselected\b',block):
            found[fmt]=asin
        elif (link:=re.search(r'/dp/([A-Z0-9]{10})',block)):
            found[fmt]=link.group(1)
    return found


def page_asin(book):
    """ASIN de la ficha donde leer los formatos: uno ya verificado o, sin ninguno (la edición propia no tiene precio en
    la API: agotada, importación...), el ISBN-10 de su ISBN. Exigir uno verificado dejaba sin hermanos a los libros sin
    precio: «Enviado Especial» (978-607, agotado) tenía tapa dura, Kindle y audio en su ficha y nunca se leyó (22/11)."""
    return next(iter(verified_formats(book)),None) or isbn10(isbn13(book.get('isbn13')) or '')


def needs_page_formats(book,now):
    formats={o['formato'] for o in book.get('formatos_compra',[])}
    if not page_asin(book) or {'ebook','audiolibro'}<=formats:
        return False
    searched=book.get('formatos_pagina_buscados')
    return not searched or now.date()-date.fromisoformat(searched)>=PAGE_REDISCOVER_AFTER


def discover_page_formats(catalogue,fetch,tag,now,limit=60):
    """Adds the missing formats a product page offers. Prices come later from the API sweep,
    which prices every verified ASIN; the page itself is only read for the ASINs."""
    day=now.astimezone(timezone.utc).date().isoformat()
    books=[b for b in catalogue['libros'] if b.get('estado')=='publicado' and needs_page_formats(b,now)]
    books.sort(key=lambda b:b.get('formatos_pagina_buscados',''))
    stats={'checked':0,'formats_added':0,'blocked':0,'errors':0}
    for book in books[:limit]:
        asin=page_asin(book)
        verified=bool(verified_formats(book))
        try:
            document=fetch(f'https://www.amazon.es/dp/{asin}')
        except (OSError,ValueError):
            stats['errors']+=1
            continue
        if not verified and 'tmm-grid-swatch' in document and not title_matches(re.sub(r'\s*[\(\[].*?[\)\]]','',page_title(document)),book.get('titulo','')):
            book['formatos_pagina_buscados']=day  # El ISBN-10 llevó a otra obra: nada que añadir hasta la próxima ronda.
            stats['other_work']=stats.get('other_work',0)+1
            continue
        if 'tmm-grid-swatch' not in document:
            stats['blocked']+=1
            if 'captcha' in document.lower():
                break  # Amazon is asking for a captcha: try again on the next run.
            continue
        stats['checked']+=1
        book['formatos_pagina_buscados']=day
        options=book.setdefault('formatos_compra',[])
        have={o['formato'] for o in options}
        known=set(verified_formats(book))
        for fmt,found in swatch_formats(document,asin).items():
            if fmt in have or found in known or foreign_edition(book,fmt,found):
                continue
            options.append({'formato':fmt,'url':f'https://www.amazon.es/dp/{found}?tag={tag}',
                            'fuente_url':f'https://www.amazon.es/dp/{found}','fecha_verificacion':day})
            stats['formats_added']+=1
        options.sort(key=lambda o:FORMAT_ORDER.index(o['formato']))
    return stats


from portada_provisional import COVER_HOSTS, GENERATED_BASIS  # noqa: E402 - la regla de la portada propia vive con su componente
AMAZON_COVER_BASIS='Cubierta de la edición tomada de su ficha de Amazon.es para su identificación bibliográfica'


from portada_provisional import es_provisional as generated_cover  # noqa: E402,F401
from portada_provisional import con_titulo_provisional  # noqa: E402



def cover_image_id(url):
    found=re.search(r'/images/I/([A-Za-z0-9+%-]+)',url) if isinstance(url,str) else None
    return found.group(1) if found else None


def cover_stale(book,url):
    """Portada que tomamos de Amazon (o de otra fuente cuando Amazon no tenía) y que Amazon ya ha cambiado: la imagen que
    da hoy su API para la edición no es la que guardamos. «El árbol de la buena muerte» (22/11) enseñaba la vieja tras
    revisarse el 09/11; sin mirar de nuevo la sustituida, ninguna se actualizaba. Sin petición extra: la respuesta del
    barrido de precios ya trae la imagen."""
    mine=cover_image_id(book.get('portada_fuente_url'))
    return bool(book.get('portada_sustituida') and url and mine and mine!=cover_image_id(url))


def cover_taken(root,path,image):
    """¿Otra portada del catálogo ya tiene exactamente estos bytes? Amazon da a veces la misma imagen de serie a
    varios tomos (ingesta 42588397174: «La luna en una noche de lluvia» 1 y 9); publicarla dos veces rompe la
    validación «portada duplicada». Solo se comparan los ficheros del mismo tamaño."""
    folder=path.parent
    if cover_store.owner_of_bytes(image,root,exclude='/'+path.relative_to(root).as_posix()):
        return True
    if not folder.is_dir():
        return False
    with os.scandir(folder) as entries:  # el tamaño viene en el listado: sin un stat por portada de la carpeta
        for other in entries:
            if other.name!=path.name and not other.name.endswith('-320.webp') and other.is_file() \
                    and other.stat().st_size==len(image) and (folder/other.name).read_bytes()==image:
                return True
    return False


def replace_cover(book,root,image,small,dimensions,source,day,basis=AMAZON_COVER_BASIS):
    """Pone la cubierta real en lugar de la tipográfica: ficheros, medidas, fuente y base de uso.
    Devuelve False sin tocar nada si esa imagen ya es la portada de otro libro."""
    path=root/book['portada_local'].lstrip('/')
    if cover_taken(root,path,image):
        book['portadas_amazon_buscadas']=day
        return False
    # La sustituta va siempre con nombre nuevo (huella de sus bytes) y la vieja sigue intacta, en el almacén y en local:
    # revertir el JSON (mercado fallido, cuarentena) basta para volver a la imagen anterior (Codex #1495), y dos
    # versiones del catálogo nunca apuntan a la misma ruta con bytes distintos. Sobrescribir la local en su sitio
    # rompía la regeneración de una PR al tomar el fragmento de main: medidas viejas, imagen nueva (#2669, 22/12).
    logical=cover_store.fresh_name(book['portada_local'],image)
    targets=[(logical,image),(logical.replace('.webp','-320.webp'),small)]
    local=[rel for rel,_ in targets if not cover_store.goes_to_store(root,rel)]
    # Si la huella coincide con el nombre actual, se reescribe en su sitio: si la miniatura falla a medias, se devuelven
    # los bytes viejos (Codex #1595); lo recién creado en local se borra para no dejar ficheros sin ficha.
    before={rel:(root/rel.lstrip('/')).read_bytes() for rel in local if (root/rel.lstrip('/')).is_file()}
    try:
        for rel,content in targets:
            cover_store.put(root,rel,content)
    except BaseException:
        for rel in local:
            target=root/rel.lstrip('/')
            if rel in before:
                target.write_bytes(before[rel])
            else:
                target.unlink(missing_ok=True)
        raise
    book['portada_local']=logical
    book.update(portada_fuente_url=source,portada_ancho=dimensions[0],portada_alto=dimensions[1],portada_fecha_revision=day,
                portada_sustituida=True,autorizacion_o_base_uso=basis,portadas_amazon_buscadas=day)
    return True


API_COVER=re.compile(r'https://m\.media-amazon\.com/images/I/([A-Za-z0-9+%-]+)(?:\.[^/?#]*?)?\.(jpg|png)')


def api_cover_url(item):
    """Cubierta a tamaño completo de un resultado de la Creators API (images.primary.large), sin el sufijo
    de tamaño (._SL500_): la misma imagen que page_cover_url saca de la ficha, sin pasar por la página."""
    large=amazon_dict(amazon_dict(amazon_dict(amazon_dict(item).get('images')).get('primary')).get('large'))
    found=API_COVER.fullmatch(large.get('url')) if isinstance(large.get('url'),str) else None
    return f'https://m.media-amazon.com/images/I/{found.group(1)}.{found.group(2)}' if found else None


def item_cover_url(book,payload):
    """Cubierta de la API para este libro: la de su edición impresa; la Kindle solo si no hay impresa."""
    payload=amazon_dict(payload)
    container=next((value for field in ('searchResult','itemsResult','itemResults')
                    if isinstance((value:=payload.get(field)),dict)),{})
    wanted=isbn13(book.get('isbn13'))
    known=verified_formats(book)
    best=None
    for item in amazon_list(container.get('items')):
        item=amazon_dict(item)
        info=amazon_dict(item.get('itemInfo'))
        if not (item.get('asin','') in known or (wanted and item_isbn_match(info,wanted))):
            continue
        url=api_cover_url(item)
        if not url:
            continue
        binding=amazon_dict(amazon_dict(info.get('classifications')).get('binding')).get('displayValue','')
        fmt=known.get(item.get('asin','')) or BINDINGS.get(key(binding) if isinstance(binding,str) else '')
        if fmt in PRINT_FORMATS:
            return url
        best=best or url
    return best


def swap_cover(book,root,url,fetch_bytes,convert,day):
    """Cambia la tipográfica por la cubierta descargada; si la imagen no vale (marcador, pequeña, rara), no toca nada."""
    try:
        image,small,dimensions=convert(fetch_bytes(url))
    except Exception:  # noqa: BLE001 - la tipográfica se queda; el monitor la sigue contando
        return False
    return replace_cover(book,root,image,small,dimensions,url,day)


COVER_FALLBACK_BASIS='Cubierta de la edición localizada por su ISBN en {fuente} para su identificación bibliográfica'
COVER_IMAGE_HOSTS={'m.media-amazon.com','covers.openlibrary.org','books.google.com','books.googleusercontent.com'}


def fallback_cover_urls(book,fetch_json):
    """Otras fuentes por ISBN cuando Amazon no tiene imagen (su marcador es un GIF de 60x49):
    Open Library (devuelve 404 si no la tiene) y Google Books (solo el volumen con ese mismo ISBN)."""
    isbn=isbn13(book.get('isbn13'))
    if not isbn:
        return []
    found=[('Open Library',f'https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false')]
    try:
        data=fetch_json(f'https://www.googleapis.com/books/v1/volumes?q=isbn:{isbn}')
    except Exception:  # noqa: BLE001 - cuota o red: esa fuente se salta hoy y se repite mañana
        data={}
    for item in amazon_list(amazon_dict(data).get('items')):
        info=amazon_dict(amazon_dict(item).get('volumeInfo'))
        ids={amazon_dict(x).get('identifier') for x in amazon_list(info.get('industryIdentifiers'))}
        thumb=amazon_dict(info.get('imageLinks')).get('thumbnail')
        if isbn in ids and isinstance(thumb,str) and urlsplit(thumb).hostname in COVER_IMAGE_HOSTS:
            thumb=thumb.replace('http://','https://').replace('&edge=curl','')
            found.append(('Google Books',thumb+'&fife=w800'))
            break
    return found


def recheck_generated_covers(catalogue,root,provider,fetch_bytes,convert,now,fetch_json=None,limit=3000,max_requests=600,
                             deadline=None,clock=None,stop=None):
    """Pasada propia de portadas, cada noche y aparte del barrido de precios (que solo veía los libros a los que
    tocaba precio ese día): todo libro con portada tipográfica se pregunta a la Creators API (diez ASIN por
    petición; por ISBN si no tiene ASIN) y, si Amazon no tiene imagen o no vale, a otras fuentes por ISBN.
    Los que siguen sin portada se vuelven a mirar la noche siguiente: una preventa recibe su cubierta días después.

    `deadline` (instante de `clock`): pasado, no se pide nada más ni se mira otro libro; stats['cortado_por_tiempo']
    queda a True y los libros sin mirar (sin portadas_amazon_buscadas de hoy) vuelven mañana. `stop()` corta igual."""
    day=now.astimezone(timezone.utc).date().isoformat()
    books=[b for b in catalogue['libros'] if generated_cover(b) and b.get('portada_local') and b.get('portadas_amazon_buscadas','')<day]
    books.sort(key=lambda b:b.get('portadas_amazon_buscadas',''))
    books=books[:limit]
    stats={'revisadas':0,'amazon':0,'otras_fuentes':0,'sin_imagen':0,'imagen_no_valida':0,'peticiones':0,'error':''}
    urls={}

    clock=clock or time.monotonic

    def late():
        if (deadline is not None and clock()>=deadline) or (stop and stop()):
            stats['cortado_por_tiempo']=True
        return stats.get('cortado_por_tiempo',False)

    def ask(call,arg):
        if stats['peticiones']>=max_requests:
            raise DailyLimitReached
        if late():
            raise DailyLimitReached
        stats['peticiones']+=1
        return amazon_dict(call(arg))

    try:
        with_asin=[b for b in books if verified_formats(b)]
        if hasattr(provider,'items'):
            pairs=[(b,a) for b in with_asin for a in verified_formats(b)]
            for i in range(0,len(pairs),10):
                chunk=pairs[i:i+10]
                payload=ask(provider.items,[a for _,a in chunk])
                for book in {b['id']:b for b,_ in chunk}.values():
                    if book['id'] not in urls and (url:=item_cover_url(book,payload)):
                        urls[book['id']]=url
        for book in books:
            if book['id'] not in urls and (not verified_formats(book) or not hasattr(provider,'items')) and isbn13(book.get('isbn13')):
                if url:=item_cover_url(book,ask(provider,book)):
                    urls[book['id']]=url
    except DailyLimitReached:
        stats['error']='plazo del job agotado' if stats.get('cortado_por_tiempo') else 'cupo de la pasada agotado'
    except Exception as exc:  # noqa: BLE001 - Amazon caído: se usa lo ya leído y las otras fuentes
        stats['error']=f'{type(exc).__name__}: {str(exc)[:120]}'
    for book in books:
        if late():
            break
        stats['revisadas']+=1
        url=urls.get(book['id'])
        if url and swap_cover(book,root,url,fetch_bytes,convert,day):
            stats['amazon']+=1
            continue
        replaced=False
        for source,candidate in (fallback_cover_urls(book,fetch_json) if fetch_json else []):
            try:
                image,small,dimensions=convert(fetch_bytes(candidate))
            except Exception:  # noqa: BLE001 - 404, marcador o tamaño raro: siguiente fuente
                continue
            if replace_cover(book,root,image,small,dimensions,candidate,day,COVER_FALLBACK_BASIS.format(fuente=source)):
                stats['otras_fuentes']+=1
                replaced=True
                break
        if not replaced:
            stats['imagen_no_valida' if url else 'sin_imagen']+=1
            book['portadas_amazon_buscadas']=day
    return stats


def page_cover_url(document):
    """Full-size cover of a product page: the largest image of `landingImage`, without size suffix."""
    tag=re.search(r'<img[^>]*id="landingImage"[^>]*>',document) or re.search(r'<img[^>]*id="(?:ebooksImgBlkFront|imgBlkFront)"[^>]*>',document)
    found=re.findall(r'https://m\.media-amazon\.com/images/I/([A-Za-z0-9+%-]+)\.[^&"]*?(jpg|png)',tag.group(0).replace('&quot;','"')) if tag else []
    return f'https://m.media-amazon.com/images/I/{found[0][0]}.{found[0][1]}' if found else None


# Portada propia de cada formato (David, 21/12): al filtrar por Kindle o por audiolibro, la tarjeta enseña la de ese
# formato y, sin ella, la general. Cada formato tiene su ASIN y su ficha; se lee una vez por ASIN.
FORMAT_COVER_FORMATS=('ebook','audiolibro')
IMAGE_ID=re.compile(r'[A-Za-z0-9+%-]+')


def edge_cover_url(document):
    """Portada de la ficha abierta: el id de la imagen principal que da el extractor del navegador (también en las de
    Audible) o, sin él, la del HTML (page_cover_url)."""
    image=edge_extract(document).get('portada')
    if isinstance(image,str) and IMAGE_ID.fullmatch(image):
        return f'https://m.media-amazon.com/images/I/{image}.jpg'
    return page_cover_url(document)


def format_covers(book,amazon,asin,document,fetch):
    """{formato: {'asin', 'url'}} de Kindle y audiolibro: la portada que enseña la ficha de su propio ASIN. La ficha ya
    abierta no se vuelve a pedir; las demás, solo si el libro aún no tiene leída la de ese ASIN. `url` None: la ficha
    se leyó y no trae portada (no se vuelve a pedir). Un captcha corta aquí sin perder lo leído."""
    read=book.get('portadas_formato') if isinstance(book.get('portadas_formato'),dict) else {}
    out={}
    for fmt in FORMAT_COVER_FORMATS:
        own=amazon.get(fmt)
        if not own:
            continue
        if own==asin:
            page=document
        elif isinstance(read.get(fmt),dict) and read[fmt].get('asin')==own:
            continue
        else:
            try:
                page=fetch(f'https://www.amazon.es/dp/{own}')
            except (OSError,ValueError):
                continue
            if page_is_captcha(page):
                break
        out[fmt]={'asin':own,'url':edge_cover_url(page)}
    return out


def format_cover_path(book,fmt):
    """Ruta de la portada de un formato: la de la general con el formato detrás (la huella la pone fresh_name)."""
    return VERSION_SUFFIX.sub('',book['portada_local'].rpartition('.')[0])+f'-{fmt}.webp'


VERSION_SUFFIX=re.compile(r'-v[0-9a-f]{8}$')


def format_covers_due(book,record):
    """[(formato, lectura, url por bajar)] de las portadas de Kindle y audiolibro que el libro no tiene aún; url None si
    la ficha no trae imagen o es la general."""
    seen=record.get('portadas_formato')
    if not isinstance(seen,dict) or not book.get('portada_local') or generated_cover(book):
        return []
    out=[]
    for fmt in FORMAT_COVER_FORMATS:
        read=seen.get(fmt)
        if not isinstance(read,dict) or not isinstance(read.get('asin'),str):
            continue
        url=read.get('url') if isinstance(read.get('url'),str) else None
        mine=(book.get('portadas_formato') or {}).get(fmt)
        mine=mine if isinstance(mine,dict) else {}
        if mine.get('asin')==read['asin'] and (not url or cover_image_id(mine.get('fuente_url'))==cover_image_id(url)):
            continue  # ya leída; una lectura sin imagen no borra la que ya tiene
        out.append((fmt,read,url if url and cover_image_id(url)!=cover_image_id(book.get('portada_fuente_url')) else None))
    return out


def apply_format_covers(book,record,root,fetch_bytes,convert,day):
    """Lleva al libro la portada propia de Kindle y de audiolibro que leyó el lector (registro `portadas_formato`):
    `libro.portadas_formato[formato]` = {asin, portada_local, ancho, alto, fuente_url}; solo {asin} si la ficha de
    ese ASIN no trae portada o es la misma imagen que la general (la web usa entonces la general). Se descarga por el
    mismo camino que la general (fetch_bytes/convert de la carga) y se guarda en el almacén de portadas con nombre
    nuevo. Una descarga fallida no apunta nada: se reintenta en la siguiente carga. Devuelve cuántas portadas puso."""
    due=format_covers_due(book,record)
    if not due:
        return 0
    current={k:v for k,v in (book.get('portadas_formato') or {}).items() if k in FORMAT_COVER_FORMATS and isinstance(v,dict)}
    added=0
    for fmt,read,url in due:
        entry={'asin':read['asin']}
        if url:
            try:
                image,small,dimensions=convert(fetch_bytes(url))
            except Exception:  # noqa: BLE001 - marcador, pequeña o caída: se reintenta en la siguiente carga
                continue
            logical=cover_store.fresh_name(format_cover_path(book,fmt),image)
            if not cover_taken(root,root/logical.lstrip('/'),image):
                for rel,content in ((logical,image),(logical.replace('.webp','-320.webp'),small)):
                    cover_store.put(root,rel,content)
                entry.update(portada_local=logical,ancho=dimensions[0],alto=dimensions[1],fuente_url=url,fecha=day)
                added+=1
        current[fmt]=entry
    if current:
        book['portadas_formato']=current
    return added


def isbn10(value):
    # Un ISBN defectuoso («97884123456X0») no tiene ISBN-10: lanzar aquí tumbaría el lote antes de la cuarentena.
    if not re.fullmatch(r'978[0-9]{10}',str(value)):
        return None
    body=str(value)[3:12]
    check=(11-sum((10-i)*int(d) for i,d in enumerate(body))%11)%11
    return body+('X' if check==10 else str(check))


def discover_real_covers(catalogue,root,fetch,fetch_bytes,convert,now,limit=20):
    """Swaps generated typographic covers for the edition's real cover from its Amazon page.
    `convert` validates and resizes the image (same rules as editorial covers)."""
    day=now.astimezone(timezone.utc).date().isoformat()
    books=[b for b in catalogue['libros'] if generated_cover(b)
           and b.get('portadas_amazon_buscadas','')<(now-PAGE_REDISCOVER_AFTER).date().isoformat()]
    books.sort(key=lambda b:b.get('portadas_amazon_buscadas',''))
    stats={'checked':0,'covers_replaced':0,'blocked':0,'errors':0}
    for book in books[:limit]:
        formats=verified_formats(book)
        asin=next((a for a,f in formats.items() if f!='ebook'),None) or isbn10(book.get('isbn13')) or next(iter(formats),None)
        if not asin:
            continue
        try:
            document=fetch(f'https://www.amazon.es/dp/{asin}')
        except (OSError,ValueError):
            stats['errors']+=1
            continue
        if 'captcha' in document.lower() and 'landingImage' not in document:
            stats['blocked']+=1
            break
        stats['checked']+=1
        book['portadas_amazon_buscadas']=day
        image_url=page_cover_url(document)
        if not image_url:
            continue
        try:
            image,small,dimensions=convert(fetch_bytes(image_url))
        except Exception:  # Placeholder, tiny or odd-shaped image: keep the typographic cover.
            stats['errors']+=1
            continue
        if replace_cover(book,root,image,small,dimensions,image_url,day):
            stats['covers_replaced']+=1
    return stats


def page_title(document):
    m=re.search(r'id="productTitle"[^>]*>(.*?)<',document,re.S)
    return html.unescape(' '.join(m.group(1).split())) if m else ''


STAR_TEXT=re.compile(r'([1-5](?:[.,]\d)?)\s+de\s+5\s+estrellas',re.I)
REVIEW_COUNT=re.compile(r'\d{1,3}(?:[.\s\u00a0]\d{3})+|\d+')


def page_rating(document):
    """Nota media y número de valoraciones que muestra la ficha (`acrPopover` y `acrCustomerReviewText`).
    None si la ficha no las muestra: una novedad sin valoraciones no tiene nota, ni 0 ni vacía."""
    popover=re.search(r'<span[^>]*id="acrPopover"[^>]*>',document)
    stars=STAR_TEXT.search(html.unescape(popover.group(0))) if popover else None
    if not stars:
        block=re.search(r'id="averageCustomerReviews"(.{0,4000})',document,re.S)
        stars=STAR_TEXT.search(html.unescape(block.group(1))) if block else None
    count=re.search(r'<span[^>]*id="acrCustomerReviewText"([^>]*)>([^<]*)<',document)
    if not stars or not count:
        return None
    label=re.search(r'aria-label="([^"]*)"',count.group(1))
    number=REVIEW_COUNT.search(html.unescape(label.group(1) if label else count.group(2)))
    if not number:
        return None
    value,total=float(stars.group(1).replace(',','.')),int(re.sub(r'\D','',number.group(0)))
    return {'puntuacion':value,'numero_valoraciones':total} if 1<=value<=5 and total>0 else None


# Versión del extractor de sinopsis: lo leído con otra versión se vuelve a leer y nunca se aplica (la v1 guardaba el
# carrusel de detalles cuando la ficha no tenía descripción).
SINOPSIS_V=2
# Versión de la lectura de precios: la v2 (#2653) toma la caja de compra cuando la opción del selector no trae precio.
# Un libro publicado sin precio cuya ficha se leyó con otra versión vuelve el primero a la cola del lector.
PRECIOS_V=2
# Versión de la ficha entera (page_ficha). Al subirla, cada libro publicado se lee una vez más, tenga lo que tenga: es la
# forma de llevar un dato nuevo de la ficha a todos los libros. v1 (25/12): idiomas, papeles, medidas y carruseles.
FICHA_V=1
DIV_TAG=re.compile(r'<(/?)div\b[^>]*?(/?)>',re.I)


def element_inner(document,element_id):
    """HTML de dentro del <div id=element_id>, cortado en SU cierre (cuenta el anidamiento); '' si no está.
    Cortar en «el siguiente cierre que aparezca» se tragaba lo que venía después cuando el bloque estaba vacío: con
    una ficha sin descripción, la sinopsis guardada era el carrusel de detalles («Informar de un problema…», 15 de
    28 registros del 21/12)."""
    start=re.search(r'<div\b[^>]*\bid="'+re.escape(element_id)+r'"[^>]*>',document)
    if not start:
        return ''
    depth=1
    for tag in DIV_TAG.finditer(document,start.end()):
        if tag.group(2):
            continue
        depth+=-1 if tag.group(1) else 1
        if not depth:
            return document[start.end():tag.start()]
    return ''  # sin cierre: página cortada, mejor nada que lo que siga


def page_synopsis(document):
    """Descripción del libro en la ficha (`bookDescription_feature_div`), en párrafos de texto plano; '' si no hay.
    Las altas que llegan por la API de Amazon no traen sinopsis (Creators no la devuelve) y la ficha sí."""
    block=element_inner(document,'bookDescription_feature_div')
    if not block:
        return ''
    block=block.split('<div class="a-expander-header',1)[0]
    body=re.sub(r'(?is)<(script|style|noscript)\b.*?</\1>','',block)
    body=re.sub(r'(?i)<br\s*/?>|</p>|</div>','\n\n',body)
    paragraphs=[' '.join(html.unescape(re.sub(r'<[^>]+>',' ',part)).split()) for part in body.split('\n\n')]
    return '\n\n'.join(p for p in paragraphs if p)


def cover_kind(book):
    if book.get('portada_sustituida'):
        return 'amazon'
    return 'generada' if generated_cover(book) else 'editorial'


def audit_asin(book):
    """Ficha que se audita: un ASIN ya verificado del libro (mejor el impreso); sin ninguno, el ISBN-10 de su ISBN y,
    si tampoco (los 979-… no tienen ISBN-10), la ficha de Amazon de la que salió el libro (`fuente_publicacion_url`).
    25/12: 193 libros con portada provisional, 979 y sin formatos, quedaban «sin_asin» y nadie miraba si Amazon ya
    tenía su cubierta. La ficha de origen pasa igual el control de título de audit_book («otra_obra»)."""
    formats=verified_formats(book)
    return (next((a for a,f in formats.items() if f!='ebook'),None) or next(iter(formats),None)
            or isbn10(book.get('isbn13')) or asin_from_url(book.get('fuente_publicacion_url')))


def audit_book(book,fetch,day):
    """Registro de un libro: formatos que vende Amazon (con su ASIN) frente a los que mostramos, y su portada.
    None si Amazon pide captcha: eso no dice nada del libro y se reintenta después."""
    asin=audit_asin(book)
    # Cada ficha se pide una vez por lectura: la del audiolibro sirve para su precio y para su portada.
    pages={}
    plain=fetch
    def fetch(url):
        if url not in pages:
            pages[url]=plain(url)
        return pages[url]
    shown=[f for f in FORMAT_ORDER if f in {o['formato'] for o in book.get('formatos_compra',[])}]
    record={'fecha':day,'asin':asin,'amazon':{},'mostrados':shown,'faltan':[],'sin_confirmar':[],'portada':cover_kind(book)}
    if not asin:
        return {**record,'estado':'sin_asin'}
    try:
        document=fetch(f'https://www.amazon.es/dp/{asin}')
    except HTTPError as exc:
        return {**record,'estado':'sin_ficha' if exc.code==404 else f'http_{exc.code}'}
    except (OSError,ValueError):
        return {**record,'estado':'error'}
    if page_is_captcha(document):
        return None
    if not verified_formats(book) and not title_matches(re.sub(r'\s*[\(\[].*?[\)\]]','',page_title(document)),book.get('titulo','')):
        # El ISBN-10 no siempre lleva a la misma obra: sin título coincidente no se añade nada.
        return {**record,'estado':'otra_obra','titulo_amazon':page_title(document)}
    amazon=swatch_formats(document,asin)
    if not amazon and book.get('formato_edicion') in FORMAT_ORDER:
        amazon={book['formato_edicion']:asin}  # ficha de un solo formato, sin selector
    record['amazon']={f:amazon[f] for f in DISCOVERY_FORMATS if f in amazon}
    record['faltan']=[f for f in record['amazon'] if f not in shown]
    record['sin_confirmar']=[f for f in shown if f not in record['amazon']]
    rating=page_rating(document)
    synopsis=page_synopsis(document)  # '' también se guarda: la ficha ya se miró y no tiene descripción
    ficha=page_ficha(document)
    if con_titulo_provisional(book) and (titulo:=page_title(document)) and not con_titulo_provisional({'titulo':titulo}):
        record['titulo_amazon']=titulo  # la editorial ya puso el título bueno: lo toma apply_ficha
    # 22/12: las fichas de un solo formato no pintan selector y su precio solo está en la caja de compra; 61 de 70
    # fichas leídas ese día quedaban sin ningún precio. La caja es el precio de la propia ficha (la del ASIN abierto).
    own=next((f for f,a in record['amazon'].items() if a==asin and f!='audiolibro'),None)
    caja=edge_extract(document).get('precio')
    buybox=euros_cents(caja) if isinstance(caja,str) else None
    if own and buybox and 50<=buybox<=50000 and own not in ficha.get('precios',{}):
        ficha.setdefault('precios',{})[own]=buybox
    audio=audible_datos(fetch,record['amazon']['audiolibro']) if ficha and record['amazon'].get('audiolibro') else {}
    lengua=codigo_lengua(audio.pop('idioma_audiolibro',None))
    if lengua and lengua!='es' and book.get('idioma')=='es':
        # 27/12: el selector de «Los perversos narcisistas» lleva a la grabación francesa. No es el audiolibro de este libro.
        record['audiolibro_ajeno']=record['amazon'].pop('audiolibro')
        for f in ('audiolibro','audiolibro_socio'):
            ficha.get('precios',{}).pop(f,None)
    if ficha and record['amazon'].get('audiolibro'):
        audible=audible_public_price(fetch,record['amazon']['audiolibro'],ficha.get('precios',{}).get('audiolibro_socio'))
        if audible:
            ficha.setdefault('precios',{})['audiolibro']=audible
        ficha.update(audio)  # narrador y duración: la misma ficha, ya en caché
    covers=format_covers(book,record['amazon'],asin,document,fetch)
    return {**record,'estado':'ok','portada_amazon':page_cover_url(document),**({'valoracion':rating} if rating else {}),
            **({'portadas_formato':covers} if covers else {}),
            'sinopsis_amazon':synopsis,'sinopsis_v':SINOPSIS_V,'precios_v':PRECIOS_V,'ficha_v':FICHA_V,**({'ficha':ficha} if ficha else {})}


def page_is_captcha(document):
    edge=edge_extract(document)
    if edge:
        return bool(edge.get('captcha'))
    return ('captcha' in document.lower() or 'bm-verify' in document) and 'tmm-grid-swatch' not in document and 'landingImage' not in document


def audible_public_price(fetch,asin,member=None):
    """Precio de compra sin suscripción de un audiolibro de Audible, de su propia ficha (pinta socio y compra; el de
    compra es el mayor). None si la ficha no se lee o solo muestra el de socio: nunca se publica el de socio."""
    try:
        document=fetch(f'https://www.amazon.es/dp/{asin}')
    except (OSError,ValueError):
        return None
    prices=[c for c in (euros_cents(p) for p in edge_extract(document).get('precios_audible') or []) if c]
    if not prices or (len(prices)==1 and prices[0]==member):
        return None
    return max(prices)


ETIQUETA_NARRADOR=re.compile(r'^(?:narrad[oa]s?\s+por|narrad(?:or|ora|ores|oras))$',re.I)
# «Duración del título»: etiqueta real de la ficha de Audible (B0F2QYMFN3, vista el 25/12).
ETIQUETA_DURACION=re.compile(r'^duraci[oó]n(?:\s+(?:del?\s+(?:la\s+)?)?(?:escucha|audio|audiolibro|t[ií]tulo))?$',re.I)
DURACION_UNIDADES=re.compile(r'(\d+(?:[.,]\d+)?)\s*(horas?|hrs?|h|minutos?|mins?|min|m)(?![a-záéíóú])',re.I)
DURACION_MAX_MIN=6000  # 100 h: más es un dato mal leído


def duracion_minutos(texto):
    '''«8 horas y 15 minutos» / «8 h y 15 min» / «55 minutos» / «1 hora» -> minutos (int). None si no es una duración creíble.'''
    total,visto=0,False
    for numero,unidad in DURACION_UNIDADES.findall(texto if isinstance(texto,str) else ''):
        valor=float(numero.replace(',','.'))
        total+=valor*60 if unidad.lower().startswith('h') else valor
        visto=True
    total=round(total)
    return total if visto and 1<=total<=DURACION_MAX_MIN else None


def nombres_narradores(texto):
    '''«Narrado por: Ana Gómez, Luis Pérez y Eva Ruiz» -> nombres sin repetir.'''
    out=[]
    for n in re.split(r'\s*[;,]\s*|\s+y\s+',re.sub(r'^\s*narrad[oa]s?\s+por\s*:?\s*','',texto if isinstance(texto,str) else '',flags=re.I)):
        n=' '.join(n.split())
        # «Esther Cordero, ver todo» (B0FPT6MW4G, 25/12): el enlace a la lista completa no es una persona.
        if n and n not in out and len(n)<=80 and not re.fullmatch(r'ver (?:todos?|más)',n,re.I):
            out.append(n)
    return out


def ficha_audiolibro(data):
    '''Narradores y duración (minutos) de la ficha de un audiolibro: filas «Narrado por» / «Duración» de los detalles
    y los nombres de la firma con papel «Narrador». {} si la página no los trae.'''
    detalles=data.get('detalles') if isinstance(data.get('detalles'),dict) else {}
    narradores=[]
    for etiqueta,valor in detalles.items():
        if isinstance(etiqueta,str) and ETIQUETA_NARRADOR.match(etiqueta.strip().rstrip(':')) and isinstance(valor,str):
            narradores+=[n for n in nombres_narradores(valor) if n not in narradores]
    for c in data.get('firma') or []:
        if isinstance(c,dict) and isinstance(c.get('nombre'),str) and re.match(r'narrad',re.sub(r'[(),]','',c.get('rol') or '').strip(),re.I):
            nombre=' '.join(c['nombre'].split())
            if nombre and nombre not in narradores:
                narradores.append(nombre)
    out={}
    if narradores:
        out['narradores']=narradores
    duracion=next((d for e,v in detalles.items() if isinstance(e,str) and ETIQUETA_DURACION.match(e.strip().rstrip(':'))
                   and (d:=duracion_minutos(v))),None)
    if duracion:
        out['duracion_min']=duracion
    if isinstance(detalles.get('Idioma'),str):
        out['idioma_audiolibro']=detalles['Idioma']
    return out


def audible_datos(fetch,asin):
    '''Narradores y duración de la ficha del audiolibro (la misma que lee audible_public_price). {} si no se lee.'''
    try:
        return ficha_audiolibro(edge_extract(fetch(f'https://www.amazon.es/dp/{asin}')))
    except (OSError,ValueError):
        return {}


SPANISH_MONTHS=('enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre')
AGE_RANGE=re.compile(r'(\d{1,2})\s*(años|meses)?\s*(?:-|–|a)\s*(\d{1,2})\s*(años|meses)',re.I)
AGE_FROM=re.compile(r'(?:a partir de|desde(?: los)?|m[aá]s de)\s*(\d{1,2})\s*(años|meses)|(\d{1,2})\s*(años|meses)\s*(?:y m[aá]s|o m[aá]s|\+)',re.I)


def spanish_date(text):
    m=re.search(r'(\d{1,2})\s+(?:de\s+)?([a-záéíóú]+)\s+(?:de\s+)?(\d{4})',(text or '').lower())
    if not m or m.group(2) not in SPANISH_MONTHS:
        return None
    try:
        return date(int(m.group(3)),SPANISH_MONTHS.index(m.group(2))+1,int(m.group(1))).isoformat()
    except ValueError:
        return None


def reading_age(text):
    """'Edad sugerida por los clientes: A partir de 16 años' -> {'texto','min','max','fuente'} en años (meses / 12)."""
    raw=' '.join((text or '').split())
    if not raw:
        return None
    age={'texto':raw,'min':None,'max':None,'fuente':'clientes' if 'clientes' in raw.lower() else 'editorial'}
    years=lambda n,unit:int(n)//12 if unit.lower()=='meses' else int(n)
    if (m:=AGE_RANGE.search(raw)):
        age['min'],age['max']=years(m.group(1),m.group(2) or m.group(4)),years(m.group(3),m.group(4))  # «18 meses a 3 años»
    elif (m:=AGE_FROM.search(raw)):
        n,unit=(m.group(1),m.group(2)) if m.group(1) else (m.group(3),m.group(4))
        age['min']=years(n,unit)
    return age


def page_ficha(document):
    """Lo que la ficha pintada dice del libro y la API no da: edad, páginas, fecha, editorial, saga, puestos en los más
    vendidos por categoría, migas y precio de cada formato (el de socio de Audible aparte). {} sin bloque del Edge."""
    data=edge_extract(document)
    if not data:
        return {}
    details={k:v for k,v in (data.get('detalles') or {}).items() if isinstance(k,str) and isinstance(v,str)}
    ficha={}
    if (age:=next((v for k,v in details.items() if 'edad' in k.lower()),None)) and (parsed:=reading_age(age)):
        ficha['edad']=parsed
    pages=details.get('Longitud de impresión') or details.get('Número de páginas') or ''
    if (m:=re.search(r'(\d[\d.]*)\s*p[aá]ginas',pages)):
        ficha['paginas']=int(m.group(1).replace('.',''))
    editorial_fecha=re.search(r'[(]([^()]*\d{4})[)]\s*$',details.get('Editorial') or '')
    if (published:=spanish_date(details.get('Fecha de publicación')) or (editorial_fecha and spanish_date(editorial_fecha.group(1)))):
        ficha['fecha_publicacion']=published  # sin fila propia, Amazon la pone entre paréntesis tras la editorial
    if details.get('Editorial'):
        ficha['editorial']=re.sub(r'\s*[;(].*$','',details['Editorial']).strip()
    for label,value in details.items():
        if (m:=re.fullmatch(r'Libro (\d+) de (\d+)',label.strip())):
            ficha['saga']={'nombre':value,'numero':int(m.group(1)),'total':int(m.group(2))}
            break
    ranks=[{'puesto':r['puesto'],'categoria':r['categoria']} for r in data.get('mas_vendidos') or []
           if isinstance(r,dict) and isinstance(r.get('puesto'),int) and isinstance(r.get('categoria'),str)]
    if ranks:
        ficha['mas_vendidos']=ranks
    if (crumbs:=[c for c in data.get('migas') or [] if isinstance(c,str)]):
        ficha['migas']=crumbs
    if (pvp:=euros_cents(data.get('pvp') if isinstance(data.get('pvp'),str) else None)) and 100<=pvp<=20000:
        ficha['pvp_centimos']=pvp
    # Kindle Unlimited y Audible: «0,00 € o 4,99 € para comprar», «0,00 € con la suscripción».
    incluidos={}
    for fmt,item in edge_formats(document):
        if fmt in ('ebook','audiolibro') and '€' in (texto:=str(item.get('texto') or '')):
            incluidos.setdefault(fmt,bool(re.search(r'\b0,00\s*€.*(?:para comprar|suscripci)',texto)))
    if incluidos:
        ficha['en_suscripcion']=incluidos
    prices={}
    estados=ficha_disponibilidad(edge_formats(document),data.get('disponibilidad'))
    terceros={e['asin'] for e in estados if e['estado']=='terceros'}
    for fmt,item in edge_formats(document):
        cents=euros_cents(item.get('precio')) or euros_cents((re.search(r'o\s+([\d.]+,\d{2}\s*€)\s+para comprar',str(item.get('texto') or '')) or [None,None])[1])
        if not cents or item['asin'] in terceros:
            continue  # el precio de un formato que Amazon no vende es el de otro vendedor (o no hay): no se usa
        if fmt=='audiolibro' and item.get('socio'):
            prices.setdefault('audiolibro_socio',cents)
        elif key(item.get('nombre') or '')==POCKET and not item.get('seleccionado'):
            ficha.setdefault('bolsillo',{'asin':item['asin'],'precio_centimos':cents})
        else:
            prices.setdefault(fmt,cents)
    if prices:
        ficha['precios']=prices
    if estados:
        ficha['disponibilidad_formatos']=estados
    if (histograma:=ficha_histograma(data.get('histograma'))):
        ficha['histograma']=histograma
    if (usado:=ficha_segunda_mano(data.get('segunda_mano'))):
        ficha['segunda_mano_centimos']=usado
    ficha.update(ficha_edicion(details))
    ficha.update(ficha_personas(data))
    if (texto:=data.get('disponibilidad')) and isinstance(texto,str) and PREVENTA.search(texto):
        ficha['preventa']=True
    carruseles,nuevos=ficha_carruseles(data.get('carruseles'),crumbs)
    ficha.update(carruseles)
    if (juntos:=[a for a in data.get('comprados_juntos') or [] if isinstance(a,str) and re.fullmatch(r'[A-Z0-9]{10}',a)]):
        ficha['comprados_juntos']=juntos
    idiomas={}
    for i in data.get('idiomas_obra') or []:
        if not isinstance(i,dict) or not re.fullmatch(r'[A-Z0-9]{10}',str(i.get('asin') or '')):
            continue
        if (codigo:=codigo_idioma(i.get('idioma'))):
            idiomas.setdefault(codigo,i['asin'])
        else:
            nuevos.append(f"idioma:{i.get('idioma')}")
    idiomas.pop('es',None)
    if idiomas:
        ficha['otros_idiomas']=[{'idioma':c,'asin':a} for c,a in idiomas.items()]
    nuevos+=[f'detalle:{k}' for k in details if not any(re.fullmatch(p,k.strip()) for p in DETALLES_CONOCIDOS)]
    if nuevos:
        ficha['campos_nuevos']=nuevos
    return ficha


# Destino de cada campo que page_ficha puede devolver (David, 22/12: «no quiero dentro de un mes enterarme de que no
# estamos utilizando el campo no sé qué»). tests/test_amazon_edge_ficha.py exige que toda clave tenga aquí su destino:
# quien añada un campo al extractor tiene que decir dónde va, qué fase lo usará o por qué se descarta.
CAMPOS_FICHA={
    'edad':'libro.edad_recomendada (apply_ficha) si la editorial no la da',
    'paginas':'libro.numero_paginas (apply_ficha) si falta',
    'fecha_publicacion':'libro.fecha_publicacion (apply_ficha) si falta',
    'editorial':'descartado: el sello lo fija la ingesta con su ficha editorial y su slug',
    'saga':'libro.saga_amazon (apply_ficha): orden de lectura «Libro N de M»',
    'serie':'libro.saga_amazon sin número (apply_ficha) cuando la ficha solo dice «Parte de la serie»',
    'mas_vendidos':'libro.mas_vendidos_amazon (apply_ficha): puestos por categoría en «Ficha técnica»',
    'migas':'libro.categorias_amazon (apply_ficha → aplicar_categorias): clasificación y público',
    'pvp_centimos':'libro.pvp_centimos (apply_ficha) si el barrido no lo trae',
    'precios':'registro: el barrido de la API manda; la ficha cubre los formatos sin precio (apply_audit)',
    'bolsillo':'registro: formato «Bolsillo» con su ASIN (apply_audit)',
    'idioma':'libro.idioma (apply_ficha_completa) si la ficha es de esta edición y no está en castellano: la carga la retira a borrador',
    'isbn13':'apply_ficha: guarda; si no es el del libro, la ficha es de otra edición y no se aplican peso ni medidas',
    'dimensiones_cm':'libro.dimensiones_cm (apply_ficha) → «Ficha técnica»',
    'peso_g':'libro.peso_g (apply_ficha) → «Ficha técnica»',
    'traductores':'libro.traductores + traductores_fuente (apply_ficha) → «Ficha técnica» y translator del JSON-LD',
    'otros_papeles':'libro.otros_papeles (apply_ficha): ilustración, prólogo, edición… → «Ficha técnica»',
    'ilustradores':'libro.ilustradores + ilustradores_fuente (apply_ficha) → illustrator del JSON-LD',
    'autores_amazon':'autor.amazon_autor_id (apply_records) y almacén de autores (biografía de la editorial para la '
                     'cola de textos, ADR 0011: nunca se copia tal cual); el ID entra en la cola de páginas de autor',
    'preventa':'registro: la fecha de salida ya la trae fecha_publicacion; marca la ficha para volver a leerla al salir',
    'comprados_juntos':'libro.tambien_compraron, los primeros («Comprados juntos habitualmente»)',
    'otros_idiomas':'libro.otros_idiomas (apply_ficha_completa): la obra traducida → filtro y ficha',
    'en_suscripcion':'libro.formatos_en_suscripcion (marcar_suscripcion): Kindle Unlimited y Audible → tarjeta, ficha y filtro',
    'del_autor':'registro: «Títulos populares de este autor»; los que no están en el catálogo son candidatos a alta',
    'tambien_compraron':'libro.tambien_compraron (ids del catálogo) → primeros de «También te puede interesar»',
    'tambien_vieron':'libro.tambien_vieron (ids del catálogo) → relleno de «También te puede interesar»',
    'mas_vendidos_en':'registro: ASIN de la lista de más vendidos de la categoría; los que no están en el catálogo '
                      'son candidatos a alta (pendiente: semillas de la carga)',
    'disponibilidad_formatos':'libro.formatos_solo_terceros (apply_ficha): los formatos que solo venden otros vendedores no '
                              'se enlazan (build purchase_formats); agotado y preventa, registro; el aviso visible, diseño con David',
    'histograma':'registro: reparto 5★…1★ en %; no se pinta (David, 25/12)',
    'segunda_mano_centimos':'registro: «segunda mano desde»; no se pinta',
    'narradores':'libro.narradores (apply_ficha_completa) si falta o si es la grabación enlazada; solo de la ficha del audiolibro (audible_datos)',
    'duracion_min':'libro.duracion_audiolibro_min (apply_ficha_completa), igual que la voz; minutos',
    'campos_nuevos':'aviso de la auditoría: detalle o carrusel que la ficha trae y aún no tiene destino aquí',
}
# Etiquetas de «Detalles del producto» con destino (o descarte) conocido; cualquier otra sale en campos_nuevos.
DETALLES_CONOCIDOS=(r'Editorial',r'Fecha de publicación',r'Edición',r'Idioma',r'Longitud de impresión',
                    r'Número de páginas',r'ISBN-10',r'ISBN-13',r'ASIN',r'Peso del producto',r'Dimensiones',
                    r'Libro \d+ de \d+',r'Parte de(?: la serie|:.*)?',r'nº[\d.]+ en .*',r'Clasificación en los más vendidos de Amazon',
                    r'Opiniones de los clientes',r'(?i).*edad.*',r'(?i)Nivel de lectura',r'(?i)Tapa (blanda|dura)',
                    r'(?i)Libro de bolsillo',r'(?i)Encuadernación.*',
                    # Curso escolar (la edad ya dice lo mismo) y prestaciones del archivo Kindle: sin uso en la web.
                    r'Curso',r'Accesibilidad',r'Tamaño del archivo',r'Lector de pantalla',r'Tipografía mejorada',r'Word Wise',r'Volteo de página')
PREVENTA=re.compile(r'saldrá a la venta|preventa|reserva',re.I)
# Carruseles de la ficha: título → clave. Los personales (historial del navegador) y los patrocinados no dicen nada
# del libro y se descartan; un título que no casa con ninguno sale en campos_nuevos.
CARRUSELES=((re.compile(r'compraron (este producto|este artículo|esto) también|compran los clientes tras ver|han leído este libro también',re.I),'tambien_compraron'),
            (re.compile(r'^Títulos populares de este autor',re.I),'del_autor'),
            (re.compile(r'vieron (?:este producto|esto) también',re.I),'tambien_vieron'),
            (re.compile(r'^Más vendidos en (.+)$',re.I),'mas_vendidos_en'))
CARRUSELES_DESCARTADOS=re.compile(r'historial|inspirad|patrocinad|relacionados con este|han visto productos que aparecen'
                                  r'|recomendados para ti|tu navegaci|más artículos|marcas similares|^solo en audible',re.I)
# «Libros relacionados» y «Marcas similares» son el mismo anuncio (Sponsored Brands): 154 cubiertas en 2.212 fichas, y un
# autopublicado salía como «También lo vieron» en ~400 libros nuestros (26/12/2026). Se reconoce por el widget, no por el título.
CARRUSEL_ANUNCIO=re.compile(r'^mbv-|sponsored|sp_detail',re.I)
# Amazon junta los papeles de una persona: «Autor Ilustrador», «Autor Narrador», «Autor Dibujos Escritor».
PAPEL_AUTOR=re.compile(r'^(autora?|autores|escritora?|creadora?)\b',re.I)
# Sin ningún autor, el libro lo firma quien lo coordina («Redactor» es su traducción de «editor») o lo dibuja. 26/12/2026:
# 56 de 58 libros nuevos en espera tenían firma y constaban como «sin autor».
PAPEL_SI_NO_HAY_AUTOR=re.compile(r'^(redactora?|coredactora?|compiladora?|coordinadora?|directora?|adaptadora?|ilustradora?|dibujos|fot[oó]graf[oa])\b',re.I)


# Quién vende cada formato del selector (docs/amazon-campos.md §3). «1 opción a partir de…» o «Disponible a través de
# otros vendedores» es que Amazon no lo vende: el precio es de un tercero y la web no debe mandar ahí (21/12, David).
TERCEROS=re.compile(r'\b\d+\s+opci[oó]n(?:es)?\s+(?:a partir de|desde)|disponible\s+(?:a través de|en|de)\s+(?:otros|estos)\s+vendedores',re.I)
AGOTADO=re.compile(r'(?:actualmente|temporalmente)?\s*no disponible|agotado',re.I)


def ficha_disponibilidad(formatos,buybox):
    """[{formato, asin, estado}] de cada opción del selector: 'terceros' (solo otros vendedores), 'agotado', 'preventa'
    o 'amazon' (con precio y sin aviso). La seleccionada suma el texto de la caja de compra («En stock», «Disponible a
    través de otros vendedores»…). Una opción sin precio ni aviso no se clasifica: no se sabe."""
    out,vistos=[],set()
    for fmt,item in formatos:
        if item['asin'] in vistos:
            continue
        texto=(item.get('texto') or '') if isinstance(item.get('texto'),str) else ''
        if item.get('seleccionado') and isinstance(buybox,str):
            texto+=' '+buybox
        if TERCEROS.search(texto):
            estado='terceros'
        elif AGOTADO.search(texto):
            estado='agotado'
        elif PREVENTA.search(texto):
            estado='preventa'
        elif euros_cents(item.get('precio')) and not item.get('socio'):
            estado='amazon'
        else:
            continue
        vistos.add(item['asin'])
        out.append({'formato':'bolsillo' if key(item.get('nombre') or '')==POCKET else fmt,'asin':item['asin'],'estado':estado})
    return out


def ficha_histograma(filas):
    """{'5': %, …, '1': %} de las filas del histograma («5 estrellas 72%», «El 72 por ciento de las reseñas tienen 5
    estrellas»). Amazon no pinta las filas al 0 % (25/12: 13 de 20 fichas con histograma traían 4 filas o menos que
    suman 100): la que falta es 0. Solo si lo leído suma ~100; si no, el histograma está a medias y no dice nada."""
    out={}
    for fila in filas or []:
        if not isinstance(fila,str):
            continue
        estrella=re.search(r'(?<!\d)([1-5])\s*estrellas?',fila,re.I)  # innerText puede pegar «estrellas72 %»
        pct=re.search(r'(?<!\d)(\d{1,3})\s*(?:%|por\s*ciento)',fila,re.I)
        if estrella and pct and int(pct.group(1))<=100:
            out.setdefault(estrella.group(1),int(pct.group(1)))
    return {k:out.get(k,0) for k in '54321'} if out and 95<=sum(out.values())<=105 else {}


def ficha_segunda_mano(texto):
    """Céntimos del «segunda mano desde…» (None si el bloque no habla de usados o no trae precio)."""
    if not isinstance(texto,str) or not re.search(r'segunda mano|usado',texto,re.I):
        return None
    m=re.search(r'desde\s*:?\s*([\d.]+,\d{2})\s*€',texto,re.I)
    cents=euros_cents(m.group(1)) if m else None
    return cents if cents and 50<=cents<=100000 else None


def ficha_edicion(details):
    '''Idioma, ISBN-13, medidas, peso y serie de «Detalles del producto».'''
    out={}
    if (idioma:=(details.get('Idioma') or '').strip()):
        out['idioma']=idioma
    if (isbn:=re.sub(r'\D','',details.get('ISBN-13') or '')) and len(isbn)==13:
        out['isbn13']=isbn
    medidas=[float(n.replace(',','.')) for n in re.findall(r'\d+(?:[.,]\d+)?',(details.get('Dimensiones') or '').split(';')[0])]
    if len(medidas)==3 and all(0<n<100 for n in medidas) and re.search(r'\bcm\b',details.get('Dimensiones') or ''):
        out['dimensiones_cm']=medidas
    if (m:=re.search(r'(\d+(?:[.,]\d+)?)\s*(kg|g)\b',details.get('Peso del producto') or '',re.I)):
        gramos=round(float(m.group(1).replace(',','.'))*(1000 if m.group(2).lower()=='kg' else 1))
        if 10<=gramos<=10000:
            out['peso_g']=gramos
    # Cómics e infantil: «Parte de: Gato gafe» en vez de «Parte de la serie» (8 de 3.551 fichas, 25/12).
    parte=(details.get('Parte de') or '').split(' : ')[0]  # llega repetido: «Gato gafe : Gato gafe»
    if (serie:=(details.get('Parte de la serie') or parte).strip()):
        out['serie']=serie
    return out


def ficha_personas(data):
    '''Firma con papeles («(Autor)», «(Traductor)», «(Ilustrador)»…) e ID /e/ de cada autor; la tarjeta «Sobre el autor»
    añade los ID de otros perfiles y su biografía. La biografía de la editorial (#editorialReviews) va con el primer
    autor solo si la firma tiene un único autor: con dos no se sabe de quién es.'''
    firma=[c for c in data.get('firma') or [] if isinstance(c,dict) and isinstance(c.get('nombre'),str) and c['nombre'].strip()]
    autores,traductores,otros,ilustradores=[],[],[],[]
    papeles=[re.sub(r'[(),]','',c['rol']).strip() if isinstance(c.get('rol'),str) else '' for c in firma]
    patron=PAPEL_AUTOR if any(not p or PAPEL_AUTOR.match(p) for p in papeles) else PAPEL_SI_NO_HAY_AUTOR
    for c,papel in zip(firma,papeles):
        # Las siglas de la orden entre dobles paréntesis («Luis de Granada ((O P ))») no son parte del nombre.
        nombre=c['nombre'].split('((')[0].strip() or c['nombre'].strip()
        if not papel or patron.match(papel):
            autores.append({'nombre':nombre,**({'id':c['id']} if isinstance(c.get('id'),str) and re.fullmatch(r'[A-Z0-9]{10}',c['id']) else {})})
            if re.search(r'\bilustra',papel,re.I) and nombre not in ilustradores:
                ilustradores.append(nombre)
        elif re.match(r'tradu',papel,re.I):
            if not re.search(r'editorial',nombre,re.I):  # «Editorial Planeta S. A.» firma a veces como traductor
                traductores.append(nombre)
        else:
            otros.append({'nombre':nombre,'papel':papel})
            if re.match(r'ilustra',papel,re.I) and nombre not in ilustradores:
                ilustradores.append(nombre)  # papel dicho en la firma, nunca deducido; sigue también en otros_papeles
    for t in data.get('autores_tarjeta') or []:
        if not isinstance(t,dict) or not isinstance(t.get('id'),str) or not re.fullmatch(r'[A-Z0-9]{10}',t['id']):
            continue
        bio=t.get('bio') if isinstance(t.get('bio'),str) and not re.match(r'Descubre más libros del autor',t['bio']) else None
        same=next((a for a in autores if a.get('id')==t['id'] or (not a.get('id') and key(a['nombre'])==key(t.get('nombre') or ''))),None)
        if same is None and any(key(a['nombre'])==key(t.get('nombre') or '') for a in autores):
            same={'nombre':t.get('nombre') or '','id':t['id']}  # segundo perfil del mismo autor
            autores.append(same)
        if same is None:
            continue
        same.setdefault('id',t['id'])
        if bio and len(bio)>=60:
            same.setdefault('bio_tarjeta',bio)
    bio=data.get('bio_editorial')
    if isinstance(bio,str) and len(bio.strip())>=60 and len({key(a['nombre']) for a in autores})==1:
        autores[0]['bio_editorial']=bio.strip()
    out={}
    if autores:
        out['autores_amazon']=autores
    if traductores:
        out['traductores']=traductores
    if otros:
        out['otros_papeles']=otros
    if ilustradores:
        out['ilustradores']=ilustradores
    return out


def ficha_carruseles(raw,crumbs):
    '''ASIN de los carruseles que hablan del libro (también compraron, también vieron, relacionados, más vendidos de su
    categoría) y los títulos que aún no tienen destino.'''
    out,nuevos={},[]
    for c in raw or []:
        if not isinstance(c,dict) or not isinstance(c.get('titulo'),str) or CARRUSEL_ANUNCIO.search(str(c.get('nombre') or '')):
            continue
        titulo=c['titulo'].strip()
        asins=[a for a in c.get('asins') or [] if isinstance(a,str) and re.fullmatch(r'[A-Z0-9]{10}',a)]
        hit=next(((k,m) for rx,k in CARRUSELES if (m:=rx.search(titulo))),None)
        if hit is None:
            if not CARRUSELES_DESCARTADOS.search(titulo):
                nuevos.append(f'carrusel:{titulo}')
            continue
        clave,m=hit
        if not asins:
            continue
        if clave=='mas_vendidos_en':
            categoria=m.group(1).strip()
            if re.fullmatch(r'esta categoría',categoria,re.I):
                categoria=crumbs[-1] if crumbs else None
            out.setdefault('mas_vendidos_en',[]).append({'categoria':categoria,'asins':asins})
        else:
            out.setdefault(clave,[])
            out[clave]+=[a for a in asins if a not in out[clave]]
    return out,nuevos


def precio_mas_reciente(option,asin,cents,visto):
    """¿El precio que Amazon enseñó el día `visto` sustituye al de la web? 25/12/2026: solo se rellenaban huecos, el barrido
    de la API no llegaba a todos y 21.613 formatos llevaban 12 días sin comprobar; pasados OFFER_MAX_DAYS la web los calla.
    Mismo ASIN y fecha posterior. En papel, más del doble es de otro vendedor. El de audiolibro solo llega de su propia
    ficha, que da el público: además corrige, sin mirar la fecha, el de socio que dejó el listado hasta el 26/12."""
    if not asin or asin!=asin_from_url(option.get('fuente_url') or option.get('url')):
        return False
    if precio_de_socio_audible(option['formato'],option['precio_centimos'],cents):
        return True
    if visto<=str(option.get('fecha_verificacion') or '') or precio_de_socio_audible(option['formato'],cents,option['precio_centimos']):
        return False  # más viejo, o el de socio de Audible frente al público que ya teníamos
    return option['formato'] in DIGITAL_FORMATS or cents<=2*option['precio_centimos']


def apply_audit(book,record,tag):
    """Añade al libro los formatos que Amazon vende y no mostramos; el barrido de la API les pone precio."""
    if record.get('estado')!='ok':
        return 0
    options=book.setdefault('formatos_compra',[])
    have={o['formato'] for o in options}
    known=set(verified_formats(book))
    # ASIN que el barrido de la API vio como otro libro (drop_foreign_asins): la ficha no vuelve a meterlos.
    foreign=set(book.get('asin_ajenos') or ())
    pocket=(record.get('ficha') or {}).get('bolsillo') or {}
    found_formats=dict(record['amazon'])
    if isinstance(pocket.get('asin'),str) and re.fullmatch(r'[A-Z0-9]{10}',pocket['asin']):
        found_formats.setdefault('bolsillo',pocket['asin'])
    added=0
    for fmt,found in found_formats.items():
        if fmt in have or found in known or found in foreign or foreign_edition(book,fmt,found):
            continue
        options.append({'formato':fmt,'url':f'https://www.amazon.es/dp/{found}?tag={tag}',
                        'fuente_url':f'https://www.amazon.es/dp/{found}','fecha_verificacion':record['fecha']})
        added+=1
    # Precio leído en la ficha (el público de Audible, no el de socio) solo donde la web no tiene ninguno: el barrido
    # de la API sigue mandando, pero a Audible la API casi nunca le da precio público.
    prices=dict((record.get('ficha') or {}).get('precios') or {})
    if isinstance(pocket.get('precio_centimos'),int):
        prices.setdefault('bolsillo',pocket['precio_centimos'])
    # Mismo contrato que el barrido (reparar_en_origen.precio_incumple): un precio fuera de rango no entra, y la
    # revisión de precios del libro avanza hasta la fecha del precio puesto. Sin eso, la PR de la auditoría del 22/12
    # (#2689) dejó 54 libros con «precio posterior a la última revisión» y uno «sospechoso», y el contrato la tumbó.
    from reparar_en_origen import precio_fuera_de_rango  # noqa: PLC0415 - reparar_en_origen importa este módulo
    fechas=(record.get('ficha') or {}).get('precios_fecha') or {}
    # La ficha solo afirma la preventa; un precio sin más texto no demuestra que haya ejemplares.
    preventa={e.get('asin') for e in (record.get('ficha') or {}).get('disponibilidad_formatos') or ()
              if isinstance(e,dict) and e.get('estado')=='preventa'}
    for option in options:
        cents=prices.get(option['formato'])
        if not isinstance(cents,int) or cents<=0 or precio_fuera_de_rango(cents,option['formato']):
            continue
        visto=str(fechas.get(option['formato']) or record['fecha'])[:10]
        if option.get('precio_centimos') and not precio_mas_reciente(option,found_formats.get(option['formato']),cents,visto):
            continue
        option.update(precio_centimos=cents,fecha_verificacion=visto)
        anotar_disponibilidad(option,'PreOrder' if asin_from_url(option['url']) in preventa else None)
        if (option.get('precio_referencia_centimos') or cents+1)<=cents:
            option.pop('precio_referencia_centimos')  # ya no hay rebaja que enseñar
        if book.get('precios_amazon_revision') and book['precios_amazon_revision']<visto:
            book['precios_amazon_revision']=visto
    # El precio de revendedor que el barrido quita no vuelve a entrar por la ficha: hasta el 26/12 la regla solo corría en
    # el barrido y 63 publicados enseñaban tapas a 195-685 € (312 € en «Veinticuatro horas en la vida de una mujer»).
    drop_price_outliers(book)
    options.sort(key=lambda o:FORMAT_ORDER.index(o['formato']))
    book['formatos_pagina_buscados']=record['fecha']
    return added


def fetch_amazon_image(url):
    request=Request(url,headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'})
    if urlsplit(url).hostname not in COVER_IMAGE_HOSTS:
        raise ValueError('Imagen fuera de las fuentes de cubiertas')
    try:
        with urlopen(request,timeout=30) as response:
            return response.read(10_000_000)
    except http.client.HTTPException as exc:
        raise OSError(f'Imagen de Amazon incompleta: {exc!r}') from exc


def fetch_amazon_page(url):
    # Without gzip, or with an Accept-Language header, Amazon answers a short bot-check page.
    request=Request(url,headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36',
                                 'Accept-Encoding':'gzip','Accept':'*/*'})
    time.sleep(2)
    # Una respuesta cortada (IncompleteRead, gzip truncado o mayor que el tope) es un fallo de red de ESE libro:
    # sale como OSError, que los barridos ya tratan libro a libro, y no como EOFError que tumbaba la noche (#1312).
    try:
        with urlopen(request,timeout=30) as response:
            body=response.read(8_000_000)
            if response.headers.get('Content-Encoding')=='gzip':
                body=gzip.decompress(body)
    except (EOFError,http.client.HTTPException,zlib.error) as exc:
        raise OSError(f'Página de Amazon incompleta: {exc!r}') from exc
    return body.decode('utf-8','replace')


def only_items(payload,asins):
    """The share of a batched getItems answer that belongs to one book."""
    container=next((v for f in ('itemsResult','itemResults','searchResult')
                    if isinstance((v:=amazon_dict(payload).get(f)),dict)),{})
    return {'itemsResult':{'items':[i for i in amazon_list(container.get('items'))
                                    if isinstance(i,dict) and i.get('asin') in asins]}}


def item_non_reading(book,payload):
    """Motivo por el que la edición impresa de este libro no es un libro de lectura según sus nodos, o None.

    Origen (2026-11-13): «Sorry! But I Am With Hurry» se publicó como ensayo y Amazon lo tiene en «Aprendizaje y
    enseñanza de idiomas». La alta ya lo rechaza; el barrido de precios lo detecta en lo ya publicado y la
    cuarentena lo retira (reading_quarantine.repair_retire_non_reading)."""
    from reading_taxonomy import non_reading_reason
    printed={a for a,f in price_asins(book).items() if not f or f in PRINT_FORMATS}
    payload=amazon_dict(payload)
    container=next((value for field in ('searchResult','itemsResult','itemResults')
                    if isinstance((value:=payload.get(field)),dict)),{})
    for item in amazon_list(container.get('items')):
        item=amazon_dict(item)
        if item.get('asin') not in printed:
            continue
        names=[]
        for node in amazon_list(amazon_dict(item.get('browseNodeInfo')).get('browseNodes')):
            current=amazon_dict(node)
            while current:
                names+=[current.get('contextFreeName') or '',current.get('displayName') or '']
                current=amazon_dict(current.get('ancestor'))
        if why:=non_reading_reason('',[n for n in names if n]):
            return why
    return None


def item_audience(book,payload):
    """«infantil» si alguna edición impresa del libro está sobre todo en ramas infantiles de Amazon, «otro» si las
    impresas que trae la respuesta están en ramas de adultos (prueba en contra) y None si no hay prueba.

    Origen (2026-11-25): «Narnia: El sobrino del mago» salió como terror; Amazon lo tiene en siete ramas infantiles y
    tres de adultos. El barrido diario ya trae los nodos: la señal llega a lo publicado sin gastar cuota y
    reading_taxonomy.repair_children_brands le pone el público infantil."""
    from reading_taxonomy import node_audience
    printed={a for a,f in price_asins(book).items() if not f or f in PRINT_FORMATS}
    payload=amazon_dict(payload)
    container=next((value for field in ('searchResult','itemsResult','itemResults')
                    if isinstance((value:=payload.get(field)),dict)),{})
    seen=set()
    for item in amazon_list(container.get('items')):
        item=amazon_dict(item)
        if item.get('asin') in printed:
            seen.add(node_audience(item))
    return 'infantil' if 'infantil' in seen else 'otro' if 'otro' in seen else None


def item_routes(book,payload):
    """Rutas de categorías de Amazon de la edición impresa de este libro (amazon_listados_aplicar.rutas_de_nodos)."""
    from amazon_listados_aplicar import rutas_de_nodos, unir_rutas
    printed={a for a,f in price_asins(book).items() if not f or f in PRINT_FORMATS}
    payload=amazon_dict(payload)
    container=next((value for field in ('searchResult','itemsResult','itemResults')
                    if isinstance((value:=payload.get(field)),dict)),{})
    return unir_rutas(*(rutas_de_nodos(item) for item in amazon_list(container.get('items'))
                        if isinstance(item,dict) and item.get('asin') in printed))


PERSON_ROLES={'translator':'traductores','illustrator':'ilustradores'}
COMPANY=re.compile(r"\b(?:s\.? ?[al]\.?(?: ?u\.?)?|grupo|editorial|ediciones|estudios?|studio|agencia|traducciones|servicios|equipo|varios|inc|ltd|gmbh)(?=$|[\s,.])",re.I)


def item_people(book,payload,day):
    """Traductores e ilustradores de la edición impresa que da la API ({campo: (nombres, fuente)}). Solo nombres con forma
    de persona («Chatterton, Chris»): Amazon pone a veces a la editorial de traductora (25/12/2026). La cuenta de
    libros con traductor era de 45 porque solo salían de la ficha leída con navegador."""
    printed={a for a,f in price_asins(book).items() if not f or f in PRINT_FORMATS}
    payload=amazon_dict(payload)
    container=next((value for field in ('searchResult','itemsResult','itemResults')
                    if isinstance((value:=payload.get(field)),dict)),{})
    authors={key(a) for a in book.get('autores') or []}
    found={}
    for item in amazon_list(container.get('items')):
        item=amazon_dict(item)
        if item.get('asin') not in printed:
            continue
        for person in amazon_list(amazon_dict(amazon_dict(item.get('itemInfo')).get('byLineInfo')).get('contributors')):
            person=amazon_dict(person)
            field,name=PERSON_ROLES.get(person.get('roleType')),' '.join(str(person.get('name') or '').split())
            if not field or not re.fullmatch(r"[^\W\d_][^,\d]+, [^\W\d_][^,\d]*",name) or COMPANY.search(name) or name.isupper():
                continue
            clean=' '.join(reversed(name.split(', ')))  # split_authors parte los apellidos compuestos
            if key(clean) in authors:
                continue
            names,_=found.setdefault(field,([],{'origen':'amazon_api','url':f"https://www.amazon.es/dp/{item['asin']}",'fecha':day}))
            if clean not in names:
                names.append(clean)
    return found


def item_sales_rank(book,payload):
    """Mejor puesto en Libros de Amazon.es de la edición impresa de este libro, o None. Kindle y Audible
    tienen su propia lista y su número no se compara con el de papel."""
    payload=amazon_dict(payload)
    container=next((value for field in ('searchResult','itemsResult','itemResults')
                    if isinstance((value:=payload.get(field)),dict)),{})
    wanted=isbn13(book.get('isbn13'))
    known=verified_formats(book)
    best=None
    for item in amazon_list(container.get('items')):
        item=amazon_dict(item)
        info=amazon_dict(item.get('itemInfo'))
        binding=amazon_dict(amazon_dict(info.get('classifications')).get('binding')).get('displayValue','')
        fmt=known.get(item.get('asin','')) or BINDINGS.get(key(binding) if isinstance(binding,str) else '')
        if fmt not in PRINT_FORMATS or not (item.get('asin','') in known or (wanted and item_isbn_match(info,wanted))):
            continue
        rank=amazon_dict(amazon_dict(item.get('browseNodeInfo')).get('websiteSalesRank')).get('salesRank')
        if isinstance(rank,str) and rank.strip().isdigit():
            rank=int(rank)
        if isinstance(rank,int) and not isinstance(rank,bool) and 0<rank<10**8:
            best=rank if best is None else min(best,rank)
    return best


def valid_sales_rank(entry,now):
    """Puesto publicable: fuente conocida, entero positivo y vigente ahora."""
    if not isinstance(entry,dict) or entry.get('fuente')!=SALES_RANK_SOURCE or not isinstance(entry.get('libro_id'),str):
        return False
    rank=entry.get('posicion')
    if not isinstance(rank,int) or isinstance(rank,bool) or not 0<rank<10**8:
        return False
    try:
        start=datetime.fromisoformat(str(entry['actualizado_en']).replace('Z','+00:00'))
        end=datetime.fromisoformat(str(entry['caduca_en']).replace('Z','+00:00'))
    except (KeyError,ValueError):
        return False
    return start.tzinfo is not None and end.tzinfo is not None and start<=now<end


def merge_sales_ranks(market,ranks,catalogue_ids,now,ttl_days):
    """Puestos nuevos sobre los vigentes; los caducados o de libros fuera del catálogo desaparecen."""
    stamp=lambda d:d.isoformat(timespec='seconds').replace('+00:00','Z')
    kept={e['libro_id']:e for e in market.get('sales_ranks',[]) if valid_sales_rank(e,now) and e['libro_id'] in catalogue_ids}
    for book_id,rank in ranks.items():
        kept[book_id]={'libro_id':book_id,'posicion':rank,'fuente':SALES_RANK_SOURCE,
                       'actualizado_en':stamp(now),'caduca_en':stamp(now+timedelta(days=ttl_days))}
    entries=sorted(kept.values(),key=lambda e:(e['posicion'],e['libro_id']))
    if entries or 'sales_ranks' in market:
        market['sales_ranks']=entries
    return market


PROGRESS_SECONDS=10*60  # línea de avance del barrido: el vigilante «RUN SIN AVANCE» no ve silencio (carga 50182197198)


def time_left(deadline,clock):
    """Segundos hasta `deadline` (en el reloj `clock`) o None sin plazo."""
    return None if deadline is None else deadline-clock()


def refresh_offers(catalogue,market,provider,tag,now,budget=AMAZON_DAILY_LIMIT,sweep_days=7,cover=None,
                   deadline=None,clock=None,log=None,stop=None):
    """Nightly sweep: books never priced plus the ones checked longest ago, so the
    whole catalogue comes round every sweep_days. ASINs are priced ten per request
    across PRICE_GROUP books (a 978 book without ASIN goes by its ISBN-10); books
    without ASIN are searched by ISBN on 979 or on their format-search nights. Prices go into the books;
    market only keeps the Amazon.es sales rank of the printed editions seen, for sweep_days+1 days.
    `cover(book,url)` swaps a still typographic cover for the one the same answer brings (images.primary.large).

    `deadline` (instante de `clock`, por defecto time.monotonic): al empezar cada grupo, si ya pasó, el barrido para,
    marca stats['cortado_por_tiempo'] y devuelve lo hecho. Los grupos guardados conservan su precio; los demás vuelven
    mañana por orden de precios_amazon_revision. Medido (carga 50182197198, 18/12): sin plazo, 8640 peticiones a 1,1 s
    (~2 h 38 min) no cabían tras 85 min de carga y GitHub canceló el job con todo el barrido sin guardar.
    `log` recibe una línea de avance cada PROGRESS_SECONDS (por defecto, print con flush)."""
    if not 0<=budget<=AMAZON_DAILY_LIMIT:
        raise ValueError('Price refresh budget outside the Amazon daily limit')
    now=now.astimezone(timezone.utc)
    day=now.date().isoformat()
    books=[b for b in catalogue['libros'] if b.get('estado')=='publicado' and isbn13(b.get('isbn13'))]
    books.sort(key=lambda b:b.get('precios_amazon_revision',''))
    unpriced=sum(not b.get('precios_amazon_revision') for b in books)
    share=max(unpriced,-(-len(books)//max(1,sweep_days)))
    # Un lote encadenado la misma noche no repite lo que otro ya revisó hoy.
    # Las novedades (salen en RELEASE_WATCH_DAYS o salieron hace menos de RECENT_RELEASE_DAYS) se releen cada noche y
    # VAN PRIMERO: el anuncio del día de salida solo enlaza un producto revisado hace dos días, y la preventa cambia de
    # precio y gana Kindle al salir. Al final de la cola, el corte por tiempo las dejaba fuera: el 24/12 una novedad del
    # 23/12 seguía con el precio y los formatos del 13/12 (y la ficha decía que no había Kindle).
    fresh=[b for b in books if b.get('precios_amazon_revision')!=day and (releases_soon(b,now) or recently_released(b,now))]
    fresh_ids={b['id'] for b in fresh}
    due=fresh+[b for b in books[:share] if b.get('precios_amazon_revision')!=day and b['id'] not in fresh_ids]
    searching=set()
    backfill=set()
    unpriced={}
    clock=clock or time.monotonic
    started=clock()
    say=log or (lambda line:print(line,flush=True))
    reported=started
    if hasattr(provider,'discover'):
        # A missing Kindle or audiobook is looked for the first night, not when the price turn comes: a book that came in
        # today (priced by its intake, so not due) is searched tonight too, not tomorrow (11/12, «Sigue adelante»).
        queue=discovery_queue(books,now,day)
        searching={b['id'] for b in queue}
        taken={b['id'] for b in due}
        # Relleno por cambio de método: solo mientras quede tiempo de la ventana (BACKFILL_MINUTES); lo demás vuelve mañana.
        backfill={b['id'] for b in queue if discovery_reason(b,now)=='metodo' and b['id'] not in taken}
        due+=[b for b in queue if b['id'] not in taken]
    stats={'attempted':0,'updated':0,'prices':0,'requests':0,'formats_added':0,'failures':[],'sin_oferta':[],'errores_amazon':{},'formato_discrepante':[],'formato_ajeno':[],'precio_raro':[],'portadas_api':0}
    # La regla del precio desorbitado vale para lo ya guardado, no solo para el libro que toca revisar esta noche: el
    # 22/12 quedaban 10 publicados de antes de la regla (tapa dura a 750 € frente a 9,45 €) esperando su turno semanal.
    for book in books:
        stats['precio_raro']+=drop_price_outliers(book)
    answers={}
    covers={}
    ranks={}

    def ask(call,*args):
        if stats['requests']>=budget:
            raise DailyLimitReached
        stats['requests']+=1
        try:
            payload=call(*args)
        except NotFound:
            # Un 404 de Creators es «sin resultados» para ESTA búsqueda (un libro sin audiolibro), no una caída: el barrido sigue.
            stats['errores_amazon']['NotFound']=stats['errores_amazon'].get('NotFound',0)+1
            return {}
        if payload.get('errors') and not any(payload.get(key) for key in ['searchResult','itemsResult','itemResults']):
            # HTTP 200 with only errors (NoResults, an ISBN Amazon does not list) is
            # this book's miss, not an outage: count the code and keep sweeping.
            for error in amazon_list(payload.get('errors')):
                code=str(amazon_dict(error).get('code') or 'desconocido')[:60]
                stats['errores_amazon'][code]=stats['errores_amazon'].get(code,0)+1
            return {}
        return payload

    kids=set()
    broken=set()
    # ASIN guardados que la API da como otro libro: se quitan al guardar el libro y quedan en el informe para revisar.
    strays=[]
    # Un dato raro en la respuesta de un libro (tipo cambiado, campo que falta) aparta ese libro, no el barrido: solo
    # una llamada que falla (ask) es el proveedor caído. Sin fecha de revisión, el libro vuelve mañana (R2-02 GPT, 26/11).
    DATA_ERRORS=(AttributeError,IndexError,KeyError,TypeError,ValueError,InvalidOperation)
    def keep(found,book,payload,family=None):
        if book['id'] in broken:
            return
        try:
            read_answer(found,book,payload,family)
        except DATA_ERRORS as exc:
            broken.add(book['id'])
            stats['failures'].append({'book_id':book['id'],'error':f'datos: {type(exc).__name__}: {exc}'[:140]})

    def read_answer(found,book,payload,family=None):
        answers.setdefault(book['id'],[]).append(payload)
        if family:
            # Los formatos hermanos solo aportan sus ofertas: su cubierta, público y puesto no son los de la edición.
            for offer in select_offers(book,payload,tag,now,stats['formato_discrepante'],family,strays):
                best=found.get(offer['formato'])
                if not best or best['precio_centimos']>offer['precio_centimos']:
                    found[offer['formato']]=offer
            return
        if book['id'] not in covers and (url:=item_cover_url(book,payload)):
            covers[book['id']]=url
        if why:=item_non_reading(book,payload):
            book['no_lectura']=why
        # Una respuesta de adultos borra la marca de barridos anteriores, pero no la que otra respuesta de este puso.
        audience=item_audience(book,payload)
        if audience=='infantil':
            book['publico_amazon']='infantil'
            kids.add(book['id'])
        elif audience=='otro' and book['id'] not in kids:
            book.pop('publico_amazon',None)
        if rutas:=item_routes(book,payload):
            from amazon_listados_aplicar import unir_rutas
            if (juntas:=unir_rutas(book.get('categorias_amazon'),rutas))!=book.get('categorias_amazon'):
                book['categorias_amazon']=juntas
                stats['con_categorias_nuevas']=stats.get('con_categorias_nuevas',0)+1
        for field,(names,source) in item_people(book,payload,day).items():
            if not book.get(field):  # lo que ya dijo la ficha no se pisa
                book[field],book[field+'_fuente']=names,source
                if field=='ilustradores' and not book.get('otros_papeles'):  # la ficha visible los pinta de aquí
                    book['otros_papeles']=[{'nombre':n,'papel':'Ilustrador'} for n in names]
                stats['con_'+field+'_nuevos']=stats.get('con_'+field+'_nuevos',0)+1
        rank=item_sales_rank(book,payload)
        if rank and (book['id'] not in ranks or rank<ranks[book['id']]):
            ranks[book['id']]=rank
        for offer in select_offers(book,payload,tag,now,stats['formato_discrepante'],strays=strays):
            best=found.get(offer['formato'])
            if not best or best['precio_centimos']>offer['precio_centimos']:
                found[offer['formato']]=offer

    # A group fills its getItems batches of ten across books and is saved as soon
    # as it is complete, so a cut-off night still moves the sweep forward.
    batched=hasattr(provider,'items')
    for start in range(0,len(due),PRICE_GROUP):
        if clock()-reported>=PROGRESS_SECONDS:
            reported=clock()
            left=time_left(deadline,clock)
            say(f"Precios Amazon (avance): peticiones={stats['requests']} libros={stats['updated']}/{len(due)} "
                f"restante={'sin plazo' if left is None else f'{int(left)}s'}")
        if (deadline is not None and clock()>=deadline) or (stop and stop()):
            # Sin tiempo para otro grupo (o la carga espera el turno: `stop`): lo guardado se queda y el resto vuelve mañana (no se lanza nada).
            stats['cortado_por_tiempo']=True
            break
        group=due[start:start+PRICE_GROUP]
        if backfill and clock()-started>BACKFILL_MINUTES*60:
            stats['relleno_cortado_por_tiempo']=True
            group=[b for b in group if b['id'] not in backfill]
            if not group:
                continue
        found={b['id']:{} for b in group}
        current,priced=group[0],False
        try:
            for current in group:
                if not verified_formats(current) and (not price_asins(current,batched) or (current['id'] in searching if hasattr(provider,'discover') else needs_discovery(current,now))):
                    # No ASIN yet: the ISBN search finds the printed edition. A 978 book is also
                    # asked by its ISBN-10 every night; the search, on its format-search nights,
                    # finds the listing Amazon sells it under when that ASIN has no offer
                    # (9788491459866 sells as 8497174585). The ASIN found is kept for getItems.
                    keep(found[current['id']],current,ask(provider,current))
                if hasattr(provider,'discover') and current['id'] in searching:
                    # Kindle and audiobook editions have their own ASIN and no ISBN. Amazon agrupa los formatos de un libro
                    # en su ficha: con el ASIN de la edición (o su ISBN-10) getVariations los da todos sin buscar por título.
                    family={}
                    anchor=page_asin(current) or next((a for o in found[current['id']].values() if (a:=asin_from_url(o.get('url')))),None)
                    if anchor and hasattr(provider,'variations'):
                        payload=ask(provider.variations,anchor)
                        family=family_of(current,payload,anchor)
                        if family:
                            keep(found[current['id']],current,payload,family)
                            unpriced[current['id']]=family
                    if not family:
                        keep(found[current['id']],current,ask(provider.discover,current))
                    if hasattr(provider,'discover_audio') and current['id'] not in broken and wants_audio_search(current,found[current['id']]):
                        keep(found[current['id']],current,ask(provider.discover_audio,current))
                    if current['id'] not in broken:  # una respuesta rara no cuenta como búsqueda hecha (CodeRabbit #1595)
                        current['formatos_amazon_buscados']=day
            priced=True
            pending=[(b,asin) for b in group for asin,fmt in price_asins(b,batched).items()
                     if fmt not in found[b['id']] and (fmt or not found[b['id']])]
            if batched:
                asins=list(dict.fromkeys(asin for _,asin in pending))
                for i in range(0,len(asins),10):
                    batch=set(asins[i:i+10])
                    owners={b['id']:b for b,asin in pending if asin in batch}
                    current=next(iter(owners.values()))
                    payload=ask(provider.items,asins[i:i+10])
                    for book in owners.values():
                        keep(found[book['id']],book,only_items(payload,set(price_asins(book))))
            else:
                for current in {b['id']:b for b,_ in pending}.values():
                    keep(found[current['id']],current,ask(provider,current))
        except DailyLimitReached:
            # Only the books that reached Amazon count; the one cut off did not.
            stats['attempted']+=len(group) if priced else group.index(current)
            break  # Daily limit reached: the rest stays due for tomorrow.
        except (RuntimeError,OSError,ValueError,KeyError,TypeError) as exc:
            stats['attempted']+=len(group)
            stats['failures'].append({'book_id':current['id'],'error':str(exc)[:140]})
            stats['status']='pending_amazon_eligibility' if str(exc)=='pending_amazon_eligibility' else 'provider_unavailable'
            break
        stats['attempted']+=len(group)
        for book in group:
            if book['id'] in broken:
                continue
            # Cada libro se guarda entero o no se guarda: un fallo a medias no deja precios sin fecha ni tumba el grupo.
            candidate=copy.deepcopy(book)
            try:
                dropped=drop_foreign_asins(candidate,strays)
                added=store_prices(candidate,found[book['id']].values(),day)
                added+=add_unpriced_digital(candidate,unpriced.get(book['id']),tag,day)
                outliers=drop_price_outliers(candidate)
                candidate['precios_amazon_revision']=day
            except DATA_ERRORS as exc:
                stats['failures'].append({'book_id':book['id'],'error':f'guardar: {type(exc).__name__}: {exc}'[:140]})
                continue
            book.clear()
            book.update(candidate)
            stats['formato_ajeno']+=[s for s in strays if s['libro_id']==book['id'] and s['formato'] in dropped]
            stats['precio_raro']+=outliers
            stats['formats_added']+=added
            stats['updated']+=1
            stats['prices']+=len(found[book['id']])
            # La portada va aparte (R3-05 GPT, 26/11): si falla, los precios ya guardados se quedan. Se cambia sobre
            # una copia para que un fallo a medias no deje la ficha con la portada a medio cambiar.
            if cover and covers.get(book['id']):
                staged=copy.deepcopy(book)
                try:
                    if generated_cover(staged) or cover_stale(staged,covers[book['id']]):
                        if cover(staged,covers[book['id']]):
                            book.clear()
                            book.update(staged)
                            stats['portadas_api']+=1
                except (*DATA_ERRORS,OSError) as exc:
                    stats['failures'].append({'book_id':book['id'],'error':f'portada: {type(exc).__name__}: {exc}'[:140]})
            if not book.get('formatos_compra'):
                # Diagnóstico tras guardar (R3-11 GPT, 26/11): si falla, se anota sin deshacer nada.
                try:
                    why=miss_reason(book,answers.get(book['id'],[]))
                except DATA_ERRORS as exc:
                    why=f'sin diagnóstico: {type(exc).__name__}'
                stats['sin_oferta'].append({'book_id':book['id'],'motivo':why})
    # Solo cuentan los grupos guardados: el cortado a medias vuelve mañana entero.
    saved={b['id'] for b in books if b.get('precios_amazon_revision')==day}
    ranks={i:r for i,r in ranks.items() if i in saved}
    stats['puestos_ventas']=len(ranks)
    market=merge_sales_ranks(market,ranks,{b['id'] for b in books},now,min(sweep_days+1,SALES_RANK_MAX_DAYS))
    return market,stats


MISS_STAGES=('sin_resultados','titulo_distinto','autor_distinto','sin_isbn_ni_edicion_digital','sin_oferta_nueva')


def miss_reason(book,payloads):
    """How far the closest Amazon result got before select_offers dropped it, so the
    nightly report says why a book still has no offer instead of a bare count."""
    wanted,best=isbn13(book.get('isbn13')),0
    for payload in payloads:
        container=next((v for f in ('searchResult','itemsResult','itemResults')
                        if isinstance((v:=amazon_dict(payload).get(f)),dict)),{})
        for item in amazon_list(container.get('items')):
            info=amazon_dict(amazon_dict(item).get('itemInfo'))
            isbn_match=item_isbn_match(info,wanted)
            title_ok,author_ok=edition_matches(info,book,isbn_match)
            stage=1
            if title_ok:
                stage=2
                if author_ok:
                    stage=3
                    if isbn_match or in_spanish(info):
                        stage=4
            best=max(best,stage)
    return MISS_STAGES[best]
