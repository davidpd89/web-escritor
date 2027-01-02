"""El grupo editorial de un sello, leído de su propio texto.

El catálogo guarda «grupo = nombre del sello» cuando no conoce el grupo, y la ficha lo presentaba como «Sello
independiente» justo encima de un texto que decía «forma parte de HarperCollins Ibérica» (Harlequin, Salvat, Plick Books,
Vintage Español… 28/12). Solo se lee la presentación (`intro`), que dice qué es hoy el sello: la historia cuenta compras y
ventas pasadas. Solo valen los grupos de la lista y solo tras una expresión de pertenencia en la misma frase.

`grupo_para_mostrar` es la única puerta de la ficha y del listado (01/01): limpia el dato del catálogo, descarta lo que no
es una editorial, une las formas de un mismo grupo y, si no queda dato, lee la presentación.
"""
import re

from reading_catalogue_publishers import KEY_TRADE_WORDS, clean_group
from reading_intake_core import normalize_text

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
    # 01/01: los nombra la presentación de sellos que salían como independientes.
    ('Grupo Editorial Sargantana', 'Grupo Editorial Sargantana'),
    ('Aranzadi LA LEY', 'Aranzadi LA LEY'),
    ('Simon & Schuster', 'Simon & Schuster'),
    ('Grupo Editorial Traveler', 'Grupo Editorial Traveler'),
    ('The Creative Company', 'The Creative Company'),
    ('Lee & Low Books', 'Lee & Low Books'),
    ('Springer Nature', 'Springer Nature'),
    ('Pearson', 'Pearson'),
    ('B&H Publishing Group', 'B&H Publishing Group'),
    ('Grupo Ígneo', 'Grupo Ígneo'),
    ('Grupo LibroAutor', 'Grupo LibroAutor'),
    ('Walker Books', 'Walker Books'),
    ('Grupo Iberley', 'Grupo Iberley'),
    ('Grupo Editorial Pérez-Ayala', 'Grupo Editorial Pérez-Ayala'),
    ('Grupo Paraninfo', 'Grupo Paraninfo'),
    ('Grupo Libromares', 'Grupo Libromares'),
    ('Grupo Editorial Renacimiento', 'Grupo Editorial Renacimiento'),
    ('OmniScriptum', 'OmniScriptum'),
    ('Grupo Editorial Caudal', 'Grupo Editorial Caudal'),
    ('Grupo Editorial Olé Libros', 'Grupo Editorial Olé Libros'),
    ('Forum Media Group', 'Forum Media Group'),
    ('Grupo Vergara', 'Grupo Vergara'),
    ('Grupo Editorial Dharana Press', 'Grupo Editorial Dharana Press'),
    ('RELX', 'RELX'),
    ('Holtzbrinck', 'Holtzbrinck'),
    ('Grupo Helicón', 'Grupo Helicón'),
    ('Editorial Guadal', 'Editorial Guadal'),
    ('Feltrinelli', 'Feltrinelli'),
    ('MennoMedia', 'MennoMedia'),
    ('Trustbridge Global Media', 'Trustbridge Global Media'),
    ('RCS MediaGroup', 'RCS MediaGroup'),
    ('Abacus Futur', 'Abacus Futur'),
    ('Marcial Pons', 'Marcial Pons'),
    ('Pagès Editors', 'Pagès Editors'),
    ('Wolters Kluwer', 'Wolters Kluwer'),
    ('Bertelsmann', 'Bertelsmann'),
    ('Sanoma', 'Sanoma'),
    ('Nori Media Group', 'Nori Media Group'),
    ('Grupo Editorial Claridad', 'Grupo Editorial Claridad'),
    ('Whitaker Corporation', 'Whitaker Corporation'),
    ('Grupo Educaria', 'Grupo Educaria'),
    ('Editorial Anagrama', 'Editorial Anagrama'),
    ('Lefebvre', 'Lefebvre'),
    ('Círculo Rojo', 'Círculo Rojo'),
    ('Paidotribo', 'Paidotribo'),
    ('Elkar', 'Elkar'),
    ('News Corp', 'News Corp'),
    ('Urano World', 'Urano World'),
    ('Lantia Publishing', 'Lantia Publishing'),
    ('Grupo Lantia', 'Lantia Publishing'),
    ('AlmuzaraLibros', 'Editorial Almuzara'),
    ('Entrecacias', 'Grupo Editorial Entreacacias'),
    ('Entreacacias', 'Grupo Editorial Entreacacias'),
    ('grupo PRISA', 'PRISA'),
    ('Ediciones Urano', 'Urano World'),
)
CANONICO = {texto.casefold(): nombre for texto, nombre in GRUPOS}
PERTENECE = (r'(?:forma parte del?|pertenecientes? al?|pertenece al?|integrad[oa]s? en|dentro del?|propiedad del?'
             r'|(?:es|como) (?:el|la|un|una) (?:sello|línea|división|filial)\b[^.]{0,70}? del?)')
# Entre la pertenencia y el grupo cabe la filial intermedia («Zondervan, dentro de HarperCollins»), no otra frase.
GRUPO = re.compile(PERTENECE + r'\s(?P<medio>[^.;]{0,60}?)\b(?P<grupo>' + '|'.join(re.escape(t) for t, _ in GRUPOS) + r')\b', re.I)
NIEGA = re.compile(r'\b(?:no|ni|sin|tras|antes|hasta|entonces|competidor[a]?|distribu\w+)\b', re.I)


# Un mismo grupo escrito de varias formas en los datos → la que se enseña.
ALIAS = {normalize_text(de): a for de, a in (
    ('Urano World Spain', 'Urano World'), ('Puck', 'Urano World'), ('RBA Libros', 'Grupo RBA'), ('Grup62', 'Grup 62'),
    ('Almuzara', 'Editorial Almuzara'), ('AlmuzaraLibros', 'Editorial Almuzara'), ('Harlequin Ibérica', 'HarperCollins'),
    ('Grupo Editorial - CEP i Nansa', 'Grupo Editorial CEP y Nansa'), ('Espasa', 'Grupo Planeta'),
    ('Grupo Editorial Luis Vives', 'Edelvives'), ('Editorial Luis Vives (Edelvives)', 'Edelvives'),
    ('GRUPO CANO PINA formado por los sellos editoriales CANO PINA e INDE', 'Grupo Cano Pina'),
    ('Mestas Ediciones - Trama Literaria', 'Mestas Ediciones'), ('Distribuciones Alfaomega', 'Alfaomega'),
    ('Editora y Distribuidora Hispano Americana', 'Edhasa'),
    ('Ediciones Ibéricas (Ana Isabel Bergua)', 'Ediciones Ibéricas'))}
# Empresas de «Datos del fabricante» que llevan la web o la venta, y particulares: no son un grupo editorial.
NO_ES_CASA = {normalize_text(n) for n in (
    'Independiente', 'Joan Adell Lave', 'Iman Comunicacion Ag.hiperactiva', 'Epalsa', 'Julio Santos García',
    'Julio Fernández Peláez', 'Asociacion HAY Soluciones para Todo', 'BibliotecaOnline', 'Box')}
# Casas matrices que los datos ponen también al revés («Bambú», de «Editorial Casals», y «Editorial Casals», de «Bambú»).
MATRICES = {normalize_text(n) for n in (
    'Editorial Casals', 'Redbook Ediciones', 'Distribuciones Alfaomega', 'Editora y Distribuidora Hispano Americana')}
# Grupos que se llaman como uno de sus sellos: «Anaya» sí es de «Grupo Anaya».
CON_SELLO_HOMONIMO = {normalize_text(n) for n in (
    'Grupo Anaya', 'Grupo Planeta', 'Grupo RBA', 'Grupo Océano', 'Grupo Editorial SM', 'Penguin Random House',
    'Penguin Random House Grupo Editorial', 'Urano World', 'Grupo Edebé')}
OFICIO = KEY_TRADE_WORDS | {'i', 'e', 'd', 'ed', 'libreria', 'libros', 'publicacions', 'servicio', 'servei', 'grupo', 'sl',
                            'sa', 'sll', 'sccl'}


def _junto(nombre):
    return re.sub(r'^grupo (?:editorial )?', '', normalize_text(nombre)).replace(' ', '')


def misma_casa(nombre, grupo):
    """El grupo solo repite el sello, entero o alargado: «Ed. Jera» de «Ediciones Jera», «Museo Nacional del Prado» de
    «Museo del Prado»."""
    if normalize_text(grupo) in CON_SELLO_HOMONIMO:
        return normalize_text(nombre) == normalize_text(grupo)
    if _junto(nombre) == _junto(grupo):  # «Olelibros» de «Grupo Editorial Olé Libros»
        return True
    propias, suyas = (set(re.sub(r'[^\w ]', ' ', normalize_text(x)).split()) - OFICIO for x in (nombre, grupo))
    return not suyas or bool(propias) and propias <= suyas


def grupo_para_mostrar(nombre, dato, intro):
    """Grupo que enseñan la ficha y el listado, o '' si el sello es independiente o no se sabe."""
    if normalize_text(nombre) in MATRICES:
        return ''
    dato = clean_group(dato or '')
    for grupo in (dato, grupo_en_texto(nombre, intro)):
        grupo = ALIAS.get(normalize_text(grupo), grupo)
        if grupo and normalize_text(grupo) not in NO_ES_CASA and not misma_casa(nombre, grupo):
            return grupo
    return ''


def grupo_en_texto(nombre, intro):
    """Grupo que la presentación atribuye al sello, o '' si no lo dice, lo niega o el grupo es el propio sello."""
    for frase in re.split(r'(?<=[.;])\s+', intro or ''):
        m = GRUPO.search(frase)
        if not m or NIEGA.search(frase[:m.end()]):
            continue
        grupo = CANONICO[m['grupo'].casefold()]
        propio = re.sub(r'^(?:grupo|grup) (?:editorial )?', '', grupo.casefold())
        # «HarperCollins es el sello generalista de HarperCollins Publishers»: es la casa, no un sello de ella. En cambio
        # «Edebé» sí es un sello de «Grupo Edebé».
        homonimo = normalize_text(grupo) in CON_SELLO_HOMONIMO
        if nombre.strip().casefold() in ({grupo.casefold()} if homonimo else {grupo.casefold(), propio}):
            return ''
        return grupo
    return ''
