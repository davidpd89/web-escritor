"""Quita de un texto propio el puesto de ventas en Amazon y la frase que solo da el peso o las medidas.

El puesto cambia cada día («nº 149 en Metafísica el 26 de diciembre de 2026» ya es falso al día siguiente) y el peso es
dato de la ficha técnica, no un motivo para elegir un libro. Medido el 27/12/2026: 1.263 de 94.487 bloques llevaban un
puesto. Las IA ya no reciben esos datos (`fila_para_ia` en reading-texts.py); esto limpia lo escrito antes.
"""
import re

FRASE = re.compile(r'(?<=[.!?…])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«"])')
_NUMERO = r'(?:n\.?\s?[º°o]\.?\s?|número\s|puesto\s(?:n\.?\s?[º°o]\.?\s?|número\s)?)\d[\d.]*'
_DIA = r'\d{1,2} de [a-z]+ de 20\d\d'
# Solo cuenta como puesto de ventas si lleva la fecha de la lectura o nombra Amazon: «nº 2 en la serie» no lo es.
PUESTO = re.compile(rf'\b{_NUMERO} (?:en|de)\b[^.!?;]*?(?:\b{_DIA}|\bAmazon\b)|(?:\b{_DIA}|\bAmazon\b)[^.!?;]*?\b{_NUMERO} (?:en|de)\b', re.I)
# La coletilla de una frase que dice algo más: «…, con el puesto 564 en Hechos reales el 26 de diciembre de 2026.»
COLETILLA = re.compile(rf',? (?:y )?(?:con|en|alcanzando|ocupando|marcando|registrando) el {_NUMERO} en [^.!?;]*?{_DIA}(?=[.!?]?$)', re.I)
SOLO_FISICO = re.compile(r'(?:Pesa|Mide) \d[\d.,]*(?: ×| x| g\b| gramos| kg| cm| por)(?:[\d.,×x ]|\b(?:g|gramos|kg|cm|y|mide|pesa|con|medidas|de|por)\b)*[.!]?', re.I)
MIN_PALABRAS = 8
# 27/12: 1.583 bloques de los primeros encargos llevaban la fecha como la guarda el catálogo («con fecha 2026-10-15»).
MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre')
FECHA_CRUDA = re.compile(r'(\bde |\ben |\bes |\bfecha (?:editorial |de publicación )?|\bfechad[oa] )?(?<![\w/-])((?:19|20)\d\d)-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])(?![\w/-])')
IDIOMA_CRUDO = re.compile(r'\b(?:en|con|e|y) idioma es\b(?=[.,;)]|$)')


def fechas_legibles(texto):
    """«2026-10-15» → «15 de octubre de 2026», con el artículo que pide lo de delante."""
    def legible(m):
        antes, (anio, mes, dia) = m[1] or '', m.groups()[1:]
        antes = {'de ': 'del ', 'en ': 'el ', 'es ': 'es el '}.get(antes, antes + ('el ' if antes.startswith('fechad') else 'del ' if antes else ''))
        return f'{antes}{int(dia)} de {MESES[int(mes) - 1]} de {anio}'
    return IDIOMA_CRUDO.sub('en español', FECHA_CRUDA.sub(legible, texto))


def sin_puestos(texto):
    """El mismo texto sin esas frases y con las fechas legibles; vacío si no decía nada más."""
    if not re.search(r'\d', texto):
        return texto
    texto = fechas_legibles(texto)
    fuera, frases = False, []
    for frase in FRASE.split(texto):
        if SOLO_FISICO.fullmatch(frase):
            fuera = True
            continue
        if PUESTO.search(frase):
            fuera = True
            frase = COLETILLA.sub('', frase)
            if PUESTO.search(frase) or len(frase.split()) < MIN_PALABRAS:
                continue
        frases.append(frase)
    return ' '.join(frases) if fuera else texto
