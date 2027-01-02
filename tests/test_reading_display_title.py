"""display_title: quita al mostrar las etiquetas de colección/campaña de Amazon y conserva series numeradas (03/12)."""
import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from reading_titles import display_title  # noqa: E402

_spec = importlib.util.spec_from_file_location('builder_cita', Path(__file__).resolve().parents[1] / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(builder)


class DisplayTitleTest(unittest.TestCase):
    def test_quita_coleccion_sello_y_campana(self):
        casos = {
            'La paciente silenciosa (Best Seller | Ficción)': 'La paciente silenciosa',
            'One Piece 1 (Shônen)': 'One Piece 1',
            'Hábitos atómicos (Campaña | Ahora por menos)': 'Hábitos atómicos',
            'El nombre del viento (Crónica del asesino de reyes 1) (Best Seller | Ficción)':
                'El nombre del viento (Crónica del asesino de reyes 1)',
            'Sapiens: De animales a dioses (Divulgación)': 'Sapiens: De animales a dioses',
            'Edición 2025 (Campaña | 2x1)': 'Edición 2025',
        }
        for original, esperado in casos.items():
            with self.subTest(original=original):
                self.assertEqual(display_title(original), esperado)

    def test_no_deja_un_parentesis_a_medias(self):
        # 30/12: fichas publicadas con el grupo sin cerrar, o con un cierre suelto, en el <h1>.
        casos = {
            'Hijo (Amor de familia (SIN COLECCION)': 'Hijo',
            'Pack El gato que amaba los libros (contiene: El gato que amaba los libros | El gato que cuidaba las bibliotecas '
            '(Best Seller | Ficción)': 'Pack El gato que amaba los libros',
            'El capitán Alatriste: (edición pack con: El capitán Alatriste | El sol de Breda |: 26200 (Best Seller | Ficción)':
                'El capitán Alatriste',
            'Stradivari Violín vol. 3 Castellano - B.3604)': 'Stradivari Violín vol. 3 Castellano - B.3604',
            'Dominga habla sola - Mejor hablar sola que callar acompañada: :) (Divulgación)':
                'Dominga habla sola - Mejor hablar sola que callar acompañada: :)',
            'El Evangelio de Don Pedro Albizu Cam[pos': 'El Evangelio de Don Pedro Albizu Cam[pos',
            'El nombre del viento (Crónica del asesino de reyes 1)': 'El nombre del viento (Crónica del asesino de reyes 1)',
        }
        for original, esperado in casos.items():
            with self.subTest(original=original):
                self.assertEqual(display_title(original), esperado)

    def test_el_numero_de_la_entrega_se_conserva_aunque_detras_venga_el_anuncio(self):
        casos = {
            'Los Gatos Guerreros | El augurio de las estrellas 6 - La última esperanza | A partir de 9 años':
                'Los Gatos Guerreros | El augurio de las estrellas 6 - La última esperanza',
            'JoJo’s Bizarre Adventure | Colección Mundo Manganime: XXX (Manga)': 'JoJo’s Bizarre Adventure | Colección Mundo Manganime: XXX',
            'Jane Eyre | Charlotte Brontë | Colección Grandes Autores': 'Jane Eyre',
        }
        for original, esperado in casos.items():
            with self.subTest(original=original):
                self.assertEqual(display_title(original), esperado)

    def test_titulo_que_amazon_corta_por_el_medio_se_queda_en_el_ultimo_tramo_entero(self):
        # 26/12: 175 publicados enseñaban el corte de Amazon en la tarjeta y en el <h1>.
        casos = {
            'La «Ley Beckham»: el régimen fiscal de impatriados en el IRPF. Paso a paso: Claves sobre el funcionamiento de este '
            'régimen y sus particularidades para ... y profesionales puedan aplicarlo con éxito':
                'La «Ley Beckham»: el régimen fiscal de impatriados en el IRPF. Paso a paso',
            'Valentina. El unicornio mágico: Divertidos cuentos ilustrados para niños y niñas de 4 a 7 años | Libros que '
            'fomentan los valores de la igualdad y el ... diversidad (Valentina. La princesa caballera)':
                'Valentina. El unicornio mágico: Divertidos cuentos ilustrados para niños y niñas de 4 a 7 años',
            'Cartas de S. Francisco Xavier, Apostol de las Indias: En que Se Dexa Ver un Vivo Retrato de su Espiritu ... La Virtud':
                'Cartas de S. Francisco Xavier, Apostol de las Indias',
            'Diccionario Curioso y Divertido, Revista de Chistes, Cuentos, Anécdotas, Sucesos Raros y Poco Conocidos de La ... Y '
            'Virtudes': 'Diccionario Curioso y Divertido, Revista de Chistes, Cuentos, Anécdotas',
            'Errores Médico-legales Cometidos Por: Los Médicos Forenses de la Ciudad y sus Alrededores en el Año de ... Primera':
                'Errores Médico-legales Cometidos',
        }
        for original, esperado in casos.items():
            with self.subTest(original=original):
                self.assertEqual(display_title(original), esperado)
                self.assertTrue(original.startswith(display_title(original)))
        for intacto in ('Mientras tanto... aquí estoy contigo: Poemas para recordar quién eres y descubrir todo lo que puedes llegar a ser',
                        '¡Entendámonos! ... ¡Divagando!'):
            self.assertEqual(display_title(intacto), intacto)

    def test_quita_la_coletilla_comercial_tras_la_barra(self):
        # 28/12/2026: 256 títulos se veían con barra; 67 eran anuncio de la editorial.
        casos = {
            'Jane Eyre | Charlotte Brontë | Colección Grandes Autores de la Literatura Gredos': 'Jane Eyre',
            'Donna Karan | Colección Leyendas de la Moda | Libro LX': 'Donna Karan',
            'Rob&Ot 8. De excursión | Novela gráfica en letra mayúscula | A partir de 5 años': 'Rob&Ot 8. De excursión',
            'Creado para soñar | Softcover | Created to Dream: Las 6 fases': 'Creado para soñar',
            'Pactos familiares: COLECCIÓN | DERECHO. DEONTOLOGÍA. TECNOLOGÍA (monografico)': 'Pactos familiares',
        }
        for original, esperado in casos.items():
            with self.subTest(original=original):
                self.assertEqual(display_title(original), esperado)
        # La barra que separa obras, sagas o tomos es parte del título.
        for intacto in ('Pack Homero (contiene: La odisea | La Ilíada)',
                        'Los Gatos Guerreros | El augurio de las estrellas 6 - La última esperanza',
                        'JoJo’s Bizarre Adventure | Colección Mundo Manganime: XXX',
                        'Henry Ford | Mi vida y mi obra: Autobiografía',
                        'Grabada sobre metal | Incizione su metallo'):
            with self.subTest(intacto=intacto):
                self.assertEqual(display_title(intacto), intacto)

    def test_quita_grupos_anidados_y_edad_lectora(self):
        # 08/12: el paréntesis anidado y la cifra de la edad dejaban la coletilla de categoría en el H1.
        casos = {
            'Enciende las luces de Navidad (Castellano - A PARTIR DE 3 AÑOS - MANIPULATIVOS (LIBROS PARA TOCAR, JUGAR Y PINTAR), POP-UPS - Otros libros)':
                'Enciende las luces de Navidad',
            'El corazón habitante (NARRATIVA (NOVELA))': 'El corazón habitante',
            'Conquistarás la lluvia (Conrad (Novela))': 'Conquistarás la lluvia',
            'Amigos nuevos: En letra MAYÚSCULA (libros para niños a partir de 5 años)': 'Amigos nuevos: En letra MAYÚSCULA',
            'Tallaferro: 1 (Tallaferro (Blasco))': 'Tallaferro: 1',
        }
        for original, esperado in casos.items():
            with self.subTest(original=original):
                self.assertEqual(display_title(original), esperado)
        # Contenido y series siguen intactos aunque haya anidamiento.
        for titulo in ('Estuche HelloFun (contiene: La última (página) y nos vamos | ¿Quién robó el fuet?)',
                       'Saga (Libro 2 (Edición especial))'):
            with self.subTest(titulo=titulo):
                self.assertEqual(display_title(titulo), titulo)

    def test_quita_numero_de_coleccion_suelto(self):
        # 25/12/2026, revisión lectora: la fuente ya quitó la colección y el número quedó en el H1 (268 títulos).
        casos = {'En alas de la canción: 136': 'En alas de la canción', 'Cimbra: 1318': 'Cimbra',
                 'La última vanguardia rusa: Antología: 1326': 'La última vanguardia rusa: Antología'}
        for original, esperado in casos.items():
            with self.subTest(original=original):
                self.assertEqual(display_title(original), esperado)
        for titulo in ('Berlín. La caída: 1945', 'Black Bird Academy: 1', 'ISO 9001:2015', 'Mi vida en 2024: 2025'):
            with self.subTest(titulo=titulo):
                self.assertEqual(display_title(titulo), titulo)

    def test_quita_numero_de_coleccion_de_dos_cifras_y_la_etiqueta_de_idioma(self):
        # 01/01/2027: 299 títulos con página acababan así, todos número de colección; por debajo de 20 es un tomo.
        casos = {'Carta al padre: 34': 'Carta al padre', 'Romancero gitano: 53': 'Romancero gitano',
                 # 02/01/2027: el cero es «sin número».
                 'Rosa parks: 0': 'Rosa parks', 'Los Futbolísimos 18: El misterio: 0': 'Los Futbolísimos 18: El misterio',
                 'Frankenstein (kalafate): 26': 'Frankenstein (kalafate)',
                 'Armada (Nova) [Idioma Inglés]': 'Armada',
                 'Como dos extraños (Los Ravenel 4) [Idioma Inglés]': 'Como dos extraños (Los Ravenel 4)',
                 'Cuentos de la selva [Español]': 'Cuentos de la selva'}
        for original, esperado in casos.items():
            with self.subTest(original=original):
                self.assertEqual(display_title(original), esperado)
        for titulo in ('El Capitán Calzoncillos y el ataque de los retretes parlantes: 2', 'La tumba del tirano: 19',
                       'Escalofríos de Fazbear 3 - 1:35', 'El idioma de los gatos', 'Sermones [BPa. 139]'):
            with self.subTest(titulo=titulo):
                self.assertEqual(display_title(titulo), titulo)

    def test_quita_numero_de_coleccion_e_isbn_final(self):
        # 22/12: ~4 000 títulos mostrados acababan en «: N» (número dentro de la colección recortada) y 12 en el ISBN.
        casos = {
            'La luz que se escapa: 77 (Cadí)': 'La luz que se escapa',
            'Cartas de desamor: 18 (Tascabili)': 'Cartas de desamor',
            'Rase otra vez: 346 (Las Tres Edades)': 'Rase otra vez',
            'Gödel, Escher, Bach: Un eterno y grácil bucle (Divulgación) - 9788490660690':
                'Gödel, Escher, Bach: Un eterno y grácil bucle',
            'La Casa De Bernarda Alba (Clásicos Hispánicos) - 9788431685034': 'La Casa De Bernarda Alba',
            # La colección que se nombra en el título es la saga: el número se queda.
            'Rosa y el gato Rosalino: 12 (Rosa y el gato Rosalino)': 'Rosa y el gato Rosalino: 12',
            'Trono de cristal: 1 (Trono de cristal)': 'Trono de cristal: 1',
            # Sin grupo detrás, el número de colección suelto también se quita (25/12/2026, revisión lectora).
            'Cimbra: 1318': 'Cimbra',
            'Madrid, línea 6: 549': 'Madrid, línea 6',
            # Tomo repetido por la fuente.
            "Assassin's creed. Forgotten temple 05: 5": "Assassin's creed. Forgotten temple 05",
            'Planeta Manga: Alfa nº 01: 1 (Universo Planeta Manga)': 'Planeta Manga: Alfa nº 01',
            # Solo el ISBN: no se deja el título vacío.
            '9788490660690': '9788490660690',
        }
        for original, esperado in casos.items():
            with self.subTest(original=original):
                resultado = display_title(original)
                self.assertEqual(resultado, esperado)
                self.assertTrue(original.startswith(resultado))

    def test_conserva_lo_que_es_titulo(self):
        for titulo in ('Pecados placenteros (Pecados placenteros 2)', 'El Aleph (y otros relatos)',
                       '(Mis) cuentos', 'IT (Eso)'[:0] + 'Ella (B)', 'Coraline', '1984'):
            with self.subTest(titulo=titulo):
                resultado = display_title(titulo)
                self.assertTrue(resultado)
                self.assertTrue(titulo.startswith(resultado))
        self.assertEqual(display_title('Pecados placenteros (Pecados placenteros 2)'), 'Pecados placenteros (Pecados placenteros 2)')
        self.assertEqual(display_title('El Aleph (y otros relatos)'), 'El Aleph (y otros relatos)')
        self.assertEqual(display_title('(Novela)'), '(Novela)')

    def test_siempre_prefijo_y_nunca_vacio_en_el_catalogo(self):
        # Contrato por libro (está en DATA_CONTRACTS): nombra los libros para que la carga los aparte.
        import json
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from contrato_libros import incumplen
        ruta = Path(__file__).resolve().parents[1] / 'data/reading-catalogue.json'
        try:
            from reading_catalogue_store import load  # catálogo troceado
        except ImportError:
            def load(p):
                return json.loads(Path(p).read_text(encoding='utf-8'))
        malos = {}
        for b in load(ruta)['libros']:
            corto = display_title(b['titulo'])
            if not corto or not b['titulo'].strip().startswith(corto):
                malos[b['id']] = f'título mostrado «{corto}» no es prefijo de «{b["titulo"]}»'
        incumplen('display_title vacío o no prefijo del título', malos)


class CitaEnLosTextosPropios(unittest.TestCase):
    def test_la_tarjeta_y_el_indice_citan_el_titulo_limpio(self):
        """25/12: la ficha ya lo limpiaba, pero la tarjeta sin sinopsis enseñaba «Sendero de estrellas (Novela histórica) pertenece…»."""
        libro = {'id': 'isbn-1', 'titulo': 'Sendero de estrellas (Novela histórica)', 'descripcion_breve': 'x'}
        builder.OWN_TEXTS['isbn-1'] = {'bloques': [{'modulo': 'para_quien', 'texto': libro['titulo'] + ' pertenece a la ficción.'}]}
        try:
            self.assertEqual(builder.card_text(libro), 'Sendero de estrellas pertenece a la ficción.')
            self.assertEqual(builder.own_summary(libro), 'Sendero de estrellas pertenece a la ficción.')
        finally:
            del builder.OWN_TEXTS['isbn-1']


if __name__ == '__main__':
    unittest.main()
