"""Convocatorias de la BDNS (infosubvenciones.es, datos públicos) leídas por su API: la página pública se pinta con
JavaScript y el radar la veía vacía, así que ningún premio municipal o provincial llegaba a la web (27/12/2026).
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date

PUBLICA = re.compile(r'^https://www\.infosubvenciones\.es/bdnstrans/GE/es/convocatorias?/(\d{3,9})/?$')
DETALLE = 'https://www.infosubvenciones.es/bdnstrans/api/convocatorias?vpd=GE&numConv='
DOCUMENTO = 'https://www.infosubvenciones.es/bdnstrans/api/convocatorias/documentos?idDocumento='
MAX_DOCUMENTOS = 2
MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre',
         'diciembre')
_DIA_LARGO = re.compile(r'(?<!\d)(\d{1,2})\s+de\s+(' + '|'.join(MESES) + r')\s+(?:de\s+|del\s+)?(20\d\d)\b', re.I)
_DIA_CORTO = re.compile(r'(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](20\d\d)(?!\d)')
_ANEXO = re.compile(r'declaraci|autorizaci|anexo|solicitud|euskera|otra lengua|extracto', re.I)
_BASES = re.compile(r'bases|convocatoria|castellano|texto completo', re.I)
# «ANUNCIO BASES…», «ACUERDO DE JUNTA…» o «EXP. 9689/2026» no son el nombre del premio: empieza en él.
_NOMBRE = re.compile(r'(?:\b(?:[IVXLC]+|\d{1,3}\s?[.ªº]{0,2}[aªº]?)\s+(?:edici[oó]n\s+(?:del?|de\s+la)\s+)?)?'
                     r'\b(?:premios?|certamen|concurso)\b.*', re.I | re.S)
_TILDES = {'poesia': 'poesía', 'edicion': 'edición', 'creacion': 'creación', 'narracion': 'narración', 'jovenes': 'jóvenes',
           'historica': 'histórica', 'satira': 'sátira', 'comic': 'cómic', 'fantastica': 'fantástica', 'angela': 'Ángela',
           'jose': 'José', 'maria': 'María', 'garcia': 'García', 'martin': 'Martín', 'participacion': 'participación'}
_MENORES = {'de', 'del', 'la', 'el', 'los', 'las', 'y', 'e', 'en', 'a', 'al', 'para', 'por', 'con', 'contra', 'sobre', 'd', 'i', 'o'}


def numero(url: str) -> str:
    m = PUBLICA.match(url or '')
    return m.group(1) if m else ''


def fecha_fin(detalle: dict) -> str:
    """Cierre del plazo: la fecha de la ficha o la escrita en su texto («EL 8 DE ENERO DE 2027»). '' si el plazo se cuenta en
    días desde el boletín: no se calcula."""
    fin = str(detalle.get('fechaFinSolicitud') or '')[:10]
    if fin:
        return fin
    texto = str(detalle.get('textFin') or '')
    largos = [(int(a), MESES.index(m.lower()) + 1, int(d)) for d, m, a in _DIA_LARGO.findall(texto)]
    cortos = [(int(a), int(m), int(d)) for d, m, a in _DIA_CORTO.findall(texto)]
    fechas = set(largos + cortos)
    if len(fechas) != 1:
        return ''  # ninguna, o varias: no se elige
    try:
        return date(*fechas.pop()).isoformat()
    except ValueError:
        return ''


def bases(detalle: dict) -> list[int]:
    """Documentos por orden de interés: primero las bases en castellano; los anexos y declaraciones, fuera."""
    docs = [d for d in detalle.get('documentos') or [] if isinstance(d, dict) and d.get('id')]
    etiqueta = {d['id']: f"{d.get('descripcion') or ''} {d.get('nombreFic') or ''}" for d in docs}
    utiles = [d for d in docs if not _ANEXO.search(etiqueta[d['id']])] or docs
    return [d['id'] for d in sorted(utiles, key=lambda d: not _BASES.search(etiqueta[d['id']]))][:MAX_DOCUMENTOS]


def titulo(texto: str) -> str:
    """El nombre del premio sin el encabezado del expediente y sin gritos: «PREMIO DE POESIA BLAS DE OTERO» →
    «Premio de Poesía Blas de Otero». '' si el texto no nombra ningún premio."""
    m = _NOMBRE.search(' '.join((texto or '').split()))
    if not m:
        return ''
    limpio = sin_gritos(m.group(0).strip(' .,;:'))
    return limpio[:1].upper() + limpio[1:]


def sin_gritos(texto: str) -> str:
    """«AYUNTAMIENTO DE BILBAO» → «Ayuntamiento de Bilbao»; lo que ya está bien escrito no se toca."""
    letras = [c for c in texto if c.isalpha()]
    if not letras or sum(c.isupper() for c in letras) <= 0.6 * len(letras):
        return texto
    texto = re.sub(r'\w+', _palabra, texto)
    return texto[:1].upper() + texto[1:]


def _palabra(m: re.Match) -> str:
    w = m.group(0).lower()
    if re.fullmatch(r'[ivxlc]+', w) and w not in _MENORES:
        return w.upper()
    if w in _MENORES:
        return w
    w = _TILDES.get(w, w)
    return w[:1].upper() + w[1:]


def en_texto(num: str, abrir, texto_pdf) -> str:
    """Lo que dice la ficha oficial y sus bases, en texto plano. `abrir(url)` devuelve bytes."""
    detalle = json.loads(abrir(DETALLE + num).decode('utf-8'))
    organo = detalle.get('organo') or {}
    fin = fecha_fin(detalle)
    partes = [detalle.get('descripcion'), organo.get('nivel3'), organo.get('nivel2'), detalle.get('textInicio'),
              f'Plazo de presentación hasta: {fin}.' if fin else detalle.get('textFin')]
    partes += [a.get('texto') for a in detalle.get('anuncios') or [] if isinstance(a, dict)]
    for doc in bases(detalle):
        try:
            crudo = abrir(DOCUMENTO + str(doc))
        except Exception:  # noqa: BLE001 - unas bases caídas no anulan lo que dice la ficha oficial
            continue
        partes.append(texto_pdf(crudo) if crudo[:5] == b'%PDF-' else '')
    texto = re.sub(r'<[^>]+>', ' ', ' . '.join(str(p) for p in partes if p))
    return unicodedata.normalize('NFC', re.sub(r'\s+', ' ', texto))
