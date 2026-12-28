"""El grupo editorial de un sello, leído de su propio texto.

El catálogo guarda «grupo = nombre del sello» cuando no conoce el grupo, y la ficha lo presentaba como «Sello
independiente» justo encima de un texto que decía «forma parte de HarperCollins Ibérica» (Harlequin, Salvat, Plick Books,
Vintage Español… 28/12). Solo se lee la presentación (`intro`), que dice qué es hoy el sello: la historia cuenta compras y
ventas pasadas. Solo valen los grupos de la lista y solo tras una expresión de pertenencia en la misma frase.
"""
import re

# Lo que dice el texto → cómo se llama el grupo en el resto del catálogo. El orden importa: lo largo antes que lo corto.
GRUPOS = (
    ('Penguin Random House Grupo Editorial', 'Penguin Random House Grupo Editorial'),
    ('Penguin Random House', 'Penguin Random House'),
    ('HarperCollins', 'HarperCollins'),
    ('Hachette', 'Hachette Livre'),
    ('Grupo Planeta', 'Grupo Planeta'),
    ('Grupo Anaya', 'Grupo Anaya'),
    ('Grupo Océano', 'Grupo Océano'),
    ('Grupo RBA', 'Grupo RBA'),
    ('RBA Libros', 'Grupo RBA'),
    ('Grup Bromera', 'Grup Bromera'),
    ('Grup Enciclopèdia', 'Grup Enciclopèdia'),
    ('grupo Malpaso', 'Grupo Malpaso'),
    ('Panini España', 'Panini España'),
    ('Grupo Edebé', 'Grupo Edebé'),
    ('Grupo SM', 'Grupo Editorial SM'),
)
CANONICO = {texto.casefold(): nombre for texto, nombre in GRUPOS}
PERTENECE = (r'(?:forma parte del?|pertenecientes? al?|pertenece al?|integrad[oa]s? en|dentro del?|propiedad del?'
             r'|(?:es|como) (?:el|la|un|una) (?:sello|línea|división|filial)\b[^.]{0,70}? del?)')
# Entre la pertenencia y el grupo cabe la filial intermedia («Zondervan, dentro de HarperCollins»), no otra frase.
GRUPO = re.compile(PERTENECE + r'\s(?P<medio>[^.;]{0,60}?)\b(?P<grupo>' + '|'.join(re.escape(t) for t, _ in GRUPOS) + r')\b', re.I)
NIEGA = re.compile(r'\b(?:no|ni|sin|tras|antes|hasta|entonces|competidor[a]?|distribu\w+)\b', re.I)


def grupo_en_texto(nombre, intro):
    """Grupo que la presentación atribuye al sello, o '' si no lo dice, lo niega o el grupo es el propio sello."""
    for frase in re.split(r'(?<=[.;])\s+', intro or ''):
        m = GRUPO.search(frase)
        if not m or NIEGA.search(frase[:m.end()]):
            continue
        grupo = CANONICO[m['grupo'].casefold()]
        propio = re.sub(r'^(?:grupo|grup) (?:editorial )?', '', grupo.casefold())
        # «HarperCollins es el sello generalista de HarperCollins Publishers»: es la casa, no un sello de ella.
        if nombre.strip().casefold() in {grupo.casefold(), propio}:
            return ''
        return grupo
    return ''
