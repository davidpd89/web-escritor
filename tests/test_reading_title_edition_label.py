"""La etiqueta de idioma o formato pegada al título se repara al entrar, no se publica (19/12/2026).

Causa (84 fichas publicadas): la tienda trae «Supernova (Spanish Edition)», «Games (edición en español): Tu próxima
adicción», «Ocio con dignidad (Bolsillo)» o «El inversor inteligente (Edición tapa dura)». En medio del título la ficha
no la recortaba (display_title solo quita grupos finales) y la búsqueda del Kindle y del audiolibro no casaba. La clase es
«dato del vendedor pegado al título»; las variantes que distinguen una edición («edición limitada», «ilustrada»,
«cantos tintados») son del libro y se respetan. El detector es uno (reading_titles.etiqueta_de_edicion) y lo comparten
tidy_title, la regla etiqueta_edicion de reparar_en_origen y este control.
"""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
from reading_titles import etiqueta_de_edicion, sin_etiqueta_de_edicion, tidy_title  # noqa: E402

CASOS = (  # títulos reales del catálogo publicado el 19/12/2026
    ('Supernova (Spanish Edition)', 'Supernova'),
    ('Games (edición en español): Tu próxima adicción (Sin límites)', 'Games: Tu próxima adicción (Sin límites)'),
    ('Reap & Sow (edición en español) (Reap & Sow 1)', 'Reap & Sow (Reap & Sow 1)'),
    ('Ocio con dignidad (Bolsillo)', 'Ocio con dignidad'),
    ('El principito (edición tapa dura) (Literatura ilustrada)', 'El principito (Literatura ilustrada)'),
    ('La teoría sintérgica (Edición Tapa Dura ) / The Synergistic Theory', 'La teoría sintérgica / The Synergistic Theory'),
    ('Notos (Edición en español): 7 (Rosa de los Vientos (Edición en Español))', 'Notos: 7 (Rosa de los Vientos)'),
    ('Dungeons & Dragons Ravenloft: The Horrors Within | Libro de expansión de juego de D&D (Versión en Español)',
     'Dungeons & Dragons Ravenloft: The Horrors Within | Libro de expansión de juego de D&D'),
    ('Tratado de osteopatía Tomo 3 (rústica): Las líneas de gravedad', 'Tratado de osteopatía Tomo 3: Las líneas de gravedad'),
    # «Spanish Edition» suelta, fuera de su paréntesis propio
    ('Labyrinths Borne: Spanish Edition', 'Labyrinths Borne'),
    ('Atlas de mitos (Myth Atlas - Spanish Edition)', 'Atlas de mitos (Myth Atlas)'),
    ('The Pairing (Menú para dos) Spanish Edition: Algunas cosas saben mejor juntas',
     'The Pairing (Menú para dos): Algunas cosas saben mejor juntas'),
    ('Empresas y tribulaciones de Maqroll el Gaviero: Enterprises and Tribulations of Maqroll El Gaviero, Spanish Edition (FONDO)',
     'Empresas y tribulaciones de Maqroll el Gaviero: Enterprises and Tribulations of Maqroll El Gaviero (FONDO)'),
    ('Y todo porque un insecto hizo ¡achís! (Because a Little Bug Went Ka-Choo! Spanish Edition) (Beginner Books(R))',
     'Y todo porque un insecto hizo ¡achís! (Because a Little Bug Went Ka-Choo!) (Beginner Books(R))'),
    # «Edición/versión en español» suelta tras un separador (isbn-9788411404235, 9788408222422, 9788419441683)
    ('Red Room (Novela gráfica) - Edición en Español', 'Red Room (Novela gráfica)'),
    ('La buena suerte: Claves de la prosperidad (Autoayuda y superación), versión en español',
     'La buena suerte: Claves de la prosperidad (Autoayuda y superación)'),
    ('School Bus Graveyard 1: Edición en español (Random Cómics)', 'School Bus Graveyard 1 (Random Cómics)'),
    # tras « | » y en adjetivo; traducción a la lengua española (catálogo publicado el 23/12/2026)
    ('Los diarios de la boticaria 13 | Edición española', 'Los diarios de la boticaria 13'),
    ('Permafrost (traducción en lengua española) (Best Seller | Ficción)', 'Permafrost (Best Seller | Ficción)'),
    # entre corchetes (catálogo publicado el 02/01/2027)
    ('Armada (Nova) [Idioma Inglés]', 'Armada (Nova)'),
    ('Endymion (Los cantos de Hyperion 3) [Idioma español]', 'Endymion (Los cantos de Hyperion 3)'),
    ('Mareas de Medianoche (Malaz: El Libro de los Caídos 5) [Idioma Castellano]',
     'Mareas de Medianoche (Malaz: El Libro de los Caídos 5)'),
    ('Arrugas [Español]', 'Arrugas'),
    ('Pack Harry Potter - La serie completa: Harry Potter [ versión en español]',
     'Pack Harry Potter - La serie completa: Harry Potter'),
    ('El aguijon del escorpion (Nora Kelly) [Spanish]', 'El aguijon del escorpion (Nora Kelly)'),
    # formato suelto sin paréntesis (catálogo publicado el 22/12/2026)
    ('Gilead- rústica (Narrativa)', 'Gilead (Narrativa)'),
    ('El nacimiento de un mundo nuevo- rústica: Historia de la Revolución francesa',
     'El nacimiento de un mundo nuevo: Historia de la Revolución francesa'),
    ('Manifestar - Tapa Blanda: 7 pasos para vivir tu mejor vida', 'Manifestar: 7 pasos para vivir tu mejor vida'),
    ('Bikinis creativos. Edición tapa blanda: Los mejores sándwiches del mundo (Cocina)',
     'Bikinis creativos: Los mejores sándwiches del mundo (Cocina)'),
    ('Gabinete maravilloso de curiosidades y fenómenos del Dr. Carabba: Edición en tapa blanda',
     'Gabinete maravilloso de curiosidades y fenómenos del Dr. Carabba'),
    ('El Diario de Ana Frank. Edición Tapa Dura (Memorias) / The Diary of Anne Frank (a Memoir)',
     'El Diario de Ana Frank (Memorias) / The Diary of Anne Frank (a Memoir)'),
    ('La Ciudad Y Sus Muros Inciertos (Novela). Edición Tapa Dura / The City and Its Uncertain Walls (a Novel)',
     'La Ciudad Y Sus Muros Inciertos (Novela) / The City and Its Uncertain Walls (a Novel)'),
    ('Rose in chains. Edición rústica: Trilogía Evermore 1 (Ficción)', 'Rose in chains: Trilogía Evermore 1 (Ficción)'),
    ('Historia del Jazz - 30 Aniversario Edición Rústica (Música)', 'Historia del Jazz - 30 Aniversario (Música)'),
    ('La bomba ED. Rustica: 1', 'La bomba: 1'),
    ('El nuevo viaje de El Principito (ed. tapa blanda) (Biblioteca Saint-Exupéry)',
     'El nuevo viaje de El Principito (Biblioteca Saint-Exupéry)'),
    ('Un Geek en Japón (Edición De bolsillo) (LIBROS TECNICOS)', 'Un Geek en Japón (LIBROS TECNICOS)'),
    ('El traidor y La justicia de los hombres de bien: libro de bolsillo', 'El traidor y La justicia de los hombres de bien'),
    ('Pequeños Monólogos para Mujeres: edición de bolsillo', 'Pequeños Monólogos para Mujeres'),
    ('Biblia de estudio Matthew Henry Legado cristiano, Tapa dura, Interior a dos colores, Comfort Print',
     'Biblia de estudio Matthew Henry Legado cristiano, Interior a dos colores, Comfort Print'),
)
INTACTOS = (  # variantes de edición que son del libro, y etiquetas que no van entre paréntesis
    'Drácula (edición coleccionista)', '5 semanas para desinflamarte (edición limitada)',
    'Las puertas de Anubis (edición ilustrada)', 'La Sombra del Viento (edición con cantos tintados)',
    'Gramática: edición en español revisada', 'Edición en español de los clásicos', 'El libro de bolsillo', 'Muerte en Cornualles (HARPERBOLSILLO)',
    'Mi libro de tapa blanda', 'Cuentos completos (edición especial en tapa dura)',
    'El arte de ser nosotros. Edición de bolsillo con cantos decorados (Colección Especial)',
    'Inmune a ti (Kiss Me 3) - Edición especial en tapa dura con cantos pintados: El libro (Wonderlove)',
    'Las Crónicas de Narnia, Edición de lujo, tapa dura con estuche: 7 libros en 1',
    'Breve historia de Japón (El libro de bolsillo - Historia)', 'La edad de oro de los videojuegos (Look -Rústica)',
    'Biblia Letra Gigante Ntv Con Filament, León (Tapa Dura, Letra Roja)',
    'El Quijote | Edición española de lujo', 'La hija de la española (Best Seller | Ficción)',
)


class EtiquetaDeEdicion(unittest.TestCase):
    def test_se_quita_la_etiqueta_y_solo_la_etiqueta(self):
        for titulo, limpio in CASOS:
            self.assertEqual(sin_etiqueta_de_edicion(titulo), limpio)
            self.assertIsNone(etiqueta_de_edicion(limpio), limpio)

    def test_lo_que_no_es_etiqueta_no_se_toca(self):
        for titulo in INTACTOS:
            self.assertIsNone(etiqueta_de_edicion(titulo), titulo)
            self.assertEqual(sin_etiqueta_de_edicion(titulo), titulo)
        self.assertEqual(sin_etiqueta_de_edicion('(Spanish Edition)'), '(Spanish Edition)', 'nunca deja el título vacío')

    def test_la_entrada_ya_la_quita(self):
        self.assertEqual(tidy_title('Wishbone (Spanish Edition)'), 'Wishbone')

    def test_el_reparador_la_quita_con_su_descripcion(self):
        titulo = CASOS[1][0]
        libro = {'id': 'isbn-9788410489486', 'titulo': titulo, 'autores': ['Ivy Fairbanks'],
                 'descripcion_breve': f'{titulo}, de Ivy Fairbanks. Edición de Montena en castellano.'}
        self.assertIn('etiqueta', origen.REGLAS['etiqueta_edicion'].detecta(libro))
        origen.reparar([libro])
        self.assertEqual(libro['titulo'], CASOS[1][1])
        self.assertTrue(libro['descripcion_breve'].startswith(CASOS[1][1] + ', de Ivy'))
        self.assertEqual([r for r, _ in origen.sin_reparar(libro)], [])
        antes = copy.deepcopy(libro)
        origen.reparar([libro])
        self.assertEqual(libro, antes, 'idempotente')

    def test_tras_reparar_ningun_titulo_publicado_lleva_etiqueta_de_idioma_o_formato(self):
        """Control de la CLASE sobre el catálogo real tras el repaso de entrada de cada carga."""
        publicados = [dict(b) for b in store.load(ROOT / 'data/reading-catalogue.json')['libros'] if b.get('estado') == 'publicado']
        origen.reparar(publicados)
        malos = [f'{b["id"]}: {b["titulo"]}' for b in publicados if etiqueta_de_edicion(b['titulo'])]
        self.assertEqual(malos[:5], [], f'{len(malos)} títulos siguen con etiqueta de idioma o formato tras el reparador')
        self.assertTrue(all(b['titulo'].strip() for b in publicados))


if __name__ == '__main__':
    unittest.main()
