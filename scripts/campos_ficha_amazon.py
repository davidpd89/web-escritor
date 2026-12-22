"""Campos del libro que solo pone la ficha de Amazon (reading-amazon-audit.apply_ficha).

La ingesta (reading_intake_pipeline) y la importación de la hoja (import-reading-sheet) los conservan al rehacer el
libro y el builder los admite y valida: una sola lista para los tres sitios, sin dependencias, para que la importen
todos sin arrastrar el lector de Amazon.
"""

CAMPOS_LIBRO_FICHA = (
    'mas_vendidos_amazon',  # {fecha, puestos: [{puesto, categoria}]}: «nº 2 en Novela negra» en «Más datos de la edición»
    'traductores',          # [nombre]: firma «(Traductor)»
    'otros_papeles',        # [{nombre, papel}]: ilustración, prólogo, edición…
    'dimensiones_cm',       # [ancho, grosor, alto] de esta edición (solo si la ficha es la del mismo ISBN)
    'peso_g',               # gramos de esta edición (idem)
    'tambien_compraron',    # [id de libro del catálogo]: carrusel «Los clientes que compraron este producto también»
    'tambien_vieron',       # [id de libro del catálogo]: «… vieron este producto también» y «Libros relacionados»
)


def _texto(v):
    return isinstance(v, str) and bool(v.strip())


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
    op = libro.get('otros_papeles')
    if op is not None and not (isinstance(op, list) and op and all(isinstance(x, dict) and _texto(x.get('nombre')) and _texto(x.get('papel')) for x in op)):
        out.append('otros_papeles inválido')
    dim = libro.get('dimensiones_cm')
    if dim is not None and not (isinstance(dim, list) and len(dim) == 3 and all(type(x) in (int, float) and 0 < x < 200 for x in dim)):
        out.append('dimensiones_cm inválido')
    peso = libro.get('peso_g')
    if peso is not None and not (type(peso) is int and 10 <= peso <= 10000):
        out.append('peso_g inválido')
    for campo in ('tambien_compraron', 'tambien_vieron'):
        ids = libro.get(campo)
        if ids is not None and not (isinstance(ids, list) and ids and all(_texto(x) for x in ids) and libro.get('id') not in ids and len(set(ids)) == len(ids)):
            out.append(f'{campo} inválido')
    return out
