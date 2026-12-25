"""Traducciones de un libro (`otros_idiomas`, campos_ficha_amazon): banderas de la portada, filtro «Traducido a» y ediciones
en la ficha (David, 25/12). Nunca son fichas aparte del catálogo.

Orden de más a menos útil para quien lee aquí: lenguas cooficiales de España, inglés, y después las demás.
Las banderas son el sprite assets/banderas-idiomas.png (dibujos de flag-icons, MIT), una por fila en el orden de BANDERAS;
la fila de cada código la fija su clase `lang-flag--<código>` en assets/reading-catalogue.css.
"""
from __future__ import annotations

from html import escape

# código -> (nombre, dibujo de flag-icons o None si la lengua no tiene una bandera clara)
IDIOMAS = {
    'ca': ('catalán', 'es-ct'), 'gl': ('gallego', 'es-ga'), 'eu': ('euskera', 'es-pv'),
    'en': ('inglés', 'gb'), 'fr': ('francés', 'fr'), 'it': ('italiano', 'it'), 'de': ('alemán', 'de'), 'pt': ('portugués', 'pt'),
    'nl': ('neerlandés', 'nl'), 'pl': ('polaco', 'pl'), 'ro': ('rumano', 'ro'), 'ru': ('ruso', 'ru'), 'uk': ('ucraniano', 'ua'),
    'zh': ('chino', 'cn'), 'ja': ('japonés', 'jp'), 'ko': ('coreano', 'kr'), 'tr': ('turco', 'tr'), 'el': ('griego', 'gr'),
    'sv': ('sueco', 'se'), 'da': ('danés', 'dk'), 'no': ('noruego', 'no'), 'fi': ('finlandés', 'fi'), 'cs': ('checo', 'cz'),
    'sk': ('eslovaco', 'sk'), 'hu': ('húngaro', 'hu'), 'bg': ('búlgaro', 'bg'), 'hr': ('croata', 'hr'), 'sr': ('serbio', 'rs'),
    'sl': ('esloveno', 'si'), 'bs': ('bosnio', 'ba'), 'he': ('hebreo', 'il'), 'hi': ('hindi', 'in'), 'vi': ('vietnamita', 'vn'),
    'th': ('tailandés', 'th'), 'id': ('indonesio', 'id'), 'et': ('estonio', 'ee'), 'lv': ('letón', 'lv'), 'lt': ('lituano', 'lt'),
    'is': ('islandés', 'is'), 'cy': ('galés', 'gb-wls'), 'sco': ('escocés', 'gb-sct'), 'af': ('afrikáans', 'za'),
    'ar': ('árabe', None), 'fa': ('persa', None), 'ta': ('tamil', None), 'ml': ('malayalam', None), 'mr': ('maratí', None),
    'la': ('latín', None), 'grc': ('griego antiguo', None), 'fy': ('frisio', None), 'br': ('bretón', None),
}
BANDERAS = [c for c, (_n, dibujo) in IDIOMAS.items() if dibujo]
EN_PORTADA = 3
_ORDEN = {c: i for i, c in enumerate(IDIOMAS)}


def traducciones(libro):
    """[{idioma, asin}] de más a menos útil; sin las que están en la misma lengua que esta edición."""
    propia = libro.get('idioma')
    return sorted((x for x in libro.get('otros_idiomas') or [] if x['idioma'] in IDIOMAS and x['idioma'] != propia),
                  key=lambda x: _ORDEN[x['idioma']])


def nombre(codigo):
    return IDIOMAS[codigo][0]


def _lista(nombres):
    return nombres[0] if len(nombres) == 1 else ', '.join(nombres[:-1]) + (' e ' if nombres[-1].startswith('i') else ' y ') + nombres[-1]


def bandera(codigo):
    return f'<span class="lang-flag lang-flag--{codigo}"></span>' if IDIOMAS[codigo][1] else ''


def en_portada(libro):
    """Hasta EN_PORTADA banderas en el canto derecho de la portada y «+N» con las que no caben. El «+N» lo pinta el CSS: va
    dentro del enlace de la portada y como texto cambiaría su nombre accesible (WCAG 2.5.3)."""
    codigos = [x['idioma'] for x in traducciones(libro)]
    visibles = [c for c in codigos if IDIOMAS[c][1]][:EN_PORTADA]
    if not visibles:
        return ''
    mas = len(codigos) - len(visibles)
    return (f'<span class="catalogue-langs" title="También en {escape(_lista([nombre(c) for c in codigos]))}"'
            + (f' data-more="+{mas}"' if mas else '') + ' aria-hidden="true">' + ''.join(map(bandera, visibles)) + '</span>')


def en_ficha(libro, etiqueta):
    """Ediciones traducidas, cada una a su página de Amazon con la etiqueta de afiliado del libro; '' sin ellas."""
    filas = traducciones(libro)
    if not filas or not etiqueta:
        return ''
    enlaces = ''.join(f'<li><a href="https://www.amazon.es/dp/{x["asin"]}?tag={escape(etiqueta, quote=True)}" target="_blank" '
                      f'rel="sponsored nofollow noopener noreferrer" data-gc="traduccion-ficha">{bandera(x["idioma"])}'
                      f'{escape(nombre(x["idioma"]).capitalize())}<span class="sr-only"> (en Amazon, otra pestaña)</span></a></li>'
                      for x in filas)
    return f'<div class="catalogue-translations"><h3>También en otros idiomas</h3><ul>{enlaces}</ul></div>'


def fichas_filtro(libro):
    """Valores del filtro «Traducido a» que lleva el libro (data-categories y recuentos)."""
    return ['idioma-' + x['idioma'] for x in traducciones(libro)]


def opciones_filtro(recuentos):
    """[(valor, nombre)] de las lenguas con algún libro, en el orden útil. `recuentos`: {('idioma', valor): n} o None."""
    return [('idioma-' + c, n.capitalize()) for c, (n, _d) in IDIOMAS.items() if recuentos is None or recuentos.get(('idioma', 'idioma-' + c), 0)]
