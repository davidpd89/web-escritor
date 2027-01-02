"""Comillas de Windows, frases pegadas y espacios convertidos en «á»: se deshacen al entrar y en cada carga (28/12/2026)."""
import importlib.util
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_normalizar  # noqa: E402
from reading_signos import reparar_signos  # noqa: E402

ROTOS = {
    'curso sobre la \x93muerte de la fotografía\x94, 1943 \x96 2024': 'curso sobre la “muerte de la fotografía”, 1943 – 2024',
    'Tyler O\x92Neil': 'Tyler O’Neil',
    'oscuras cavernas\x8a un mundo': 'oscuras cavernas… un mundo',
    'los minerales.Los metales': 'los minerales. Los metales',
    'éxito de Madrid.De noche, lo que otros no ven.A lo largo': 'éxito de Madrid. De noche, lo que otros no ven. A lo largo',
    'su vida?¿Quieres descubrirlo': 'su vida? ¿Quieres descubrirlo',
    'vuelva a empezar».Todo sigue': 'vuelva a empezar». Todo sigue',
    'enáTambién esto pasaráádesatará': 'en También esto pasará desatará',
    'de Latinoamérica.áá«Cees': 'de Latinoamérica. «Cees',
    'Alejandro O´Keeffe y Ana`D': "Alejandro O'Keeffe y Ana'D",
    'legislació d´urgència, l´obispu Vela´l Santu': "legislació d'urgència, l'obispu Vela'l Santu",
    'la evolucio´n de textos ine´ditos, un di´a ma`s': 'la evolución de textos inéditos, un día más',
    'O´KEEFFE, D´ARTAGNAN': "O'KEEFFE, D'ARTAGNAN",
    'You´re, We´ve, He´ll': "You're, We've, He'll",
    'Can\u0303o´n': 'Cañón',
    'pasara´ádesatará': 'pasará desatará',
    # La letra con tilde perdida, con textos reales del catálogo.
    'Un cat logo con la recopilaci n de sus obras': 'Un catálogo con la recopilación de sus obras',
    'compa ero po tico durante a os, con autonom a, protecci n y a n m s': 'compañero poético durante años, con autonomía, protección y aún más',
    'La Poes a (Colecci N La Cr Tica Literaria por el C Lebre Cr Tico)': 'La Poesía (Colección La Crítica Literaria por el Célebre Crítico)',
    'una campa a contra el estr s y la depresi n': 'una campaña contra el estrés y la depresión',
    'El cat  logo ilustrado': 'El catálogo ilustrado',
    'CAT LOGO DEL C LEBRE': 'CATÁLOGO DEL CÉLEBRE',
    # La letra con tilde convertida en otro signo (02/01/2027), con textos reales del catálogo.
    'las monarqu¡as de los pa¡ses, la Misi¢n': 'las monarquías de los países, la Misión',
    'su hechicer¡a y el cap¡tulo': 'su hechicería y el capítulo',  # la segunda, demostrada, asegura la primera
    'la cafeter¡a': 'la cafetería',
    'Muñecos animatr¾nicos': 'Muñecos animatrónicos',
    'peque?os espa?oles, a?o a a?o': 'pequeños españoles, año a año',
    'el me?dico ra?pido y la cro?nica': 'el médico rápido y la crónica',
    'sin vergu?enza': 'sin vergüenza',
    'V?ctor Garc?a': 'Víctor García',
    'MONTA?A DEL DISE?O': 'MONTAÑA DEL DISEÑO',
    'una re?exión de las super?cies': 'una reflexión de las superficies',
    'des\xacgranan identi\xacficar': 'desgranan identificar',
    'los cientí\xaccos': 'los científicos',
    'Spiderman n? 06': 'Spiderman nº 06',
    # Letras leídas como japonés, marcas de maquetación y signos invisibles (02/01/2027), con textos reales.
    'Ediciones la UﾑA Rota': 'Ediciones la Uña Rota',
    'S.coop. Pequeﾑa': 'S.coop. Pequeña',
    'LA MONTAﾑA': 'LA MONTAÑA',
    'Maria y Yo 5ｦed': 'Maria y Yo 5ªed',
    'un libro-objeto [CA30.1]en formato acordeón': 'un libro-objeto en formato acordeón',
    'los altares: [CA10.1]joven': 'los altares: joven',
    'a veces[NS1.1], cuando': 'a veces, cuando',
    'Antoni\u200f Pinent': 'Antoni Pinent',
}
SANOS = ('¡Mamááá! ¿Dónde está?', '¡TA-RÁÁÁ! La niña', '¡Oééé, oé!', 'J.R.R. Tolkien y S.A.', 'reserva en Booking.Com o www.Planeta.es',
         'la Entidad.Exe', 'Wolf.E (Los Soldados)', 'D.Juan/El Rey', 'Dirá Él que sí', 'está Ana',
         'Ihya `ulum ad-din', '`El discurso´ de', 'al-Ghabra`a', 'Kobayashi´s', 'Expo´29',
         'EVOLUCIO´N', 'UN DI´A',
         'volver a casa, dar a luz y tiran a matar', 'L O A O', 'Pe a pa', 'Marca m s en la talla', 'Plan a o plan b',
         'el miedo campa a sus anchas', 'animar a tu peque a comer de todo',
         # Aquí el «?» es un guion, una raya, un apóstrofo o el final de una frase: no se adivina.
         'la obra?siendo la primera', 'D?Artagnan', 'Nobody?s', 'AMERICANO¡Un libro', 'del atlante¿y tú', 'Tic?s', 'Konichi¡guau',
         'O¿neil', 'Autíc?ko', '¿Qué? ¡Nada!', 'D. Miguel (¿1547?)', '10 £ y 5 ¢',
         'ﾑｼの本', 'Inglés [B2] para [PS5]', 'una familia \U0001f468\u200d\U0001f469 feliz')


class SignosDeFuenteTest(unittest.TestCase):
    def test_cada_clase_se_deshace_y_no_vuelve_a_cambiar(self):
        for roto, bien in ROTOS.items():
            with self.subTest(roto=ascii(roto)):
                self.assertEqual(reparar_signos(roto), bien)
                self.assertEqual(reparar_signos(bien), bien)

    def test_lo_que_ya_esta_bien_no_se_toca(self):
        for texto in SANOS:
            with self.subTest(texto=texto):
                self.assertEqual(reparar_signos(texto), texto)

    def test_una_palabra_llena_de_signos_no_agota_la_memoria(self):
        for rota in ('a?' * 200 + 'a', 'o?' * 7 + 'n', 'b?' * 30 + 'c'):
            self.assertEqual(reparar_signos(rota), rota)

    def test_la_entrada_lo_aplica_a_quien_ilustra_y_a_los_demas_papeles(self):
        libro = {'ilustradores': ['Alejandro O´Keeffe'], 'traductores': ['Josefina D´Alessio'],
                 'otros_papeles': [{'papel': 'Ilustrador', 'nombre': 'Alejandro O´Keeffe'}]}
        self.assertGreater(reading_normalizar.normalizar([libro]), 0)
        self.assertEqual(libro['ilustradores'], ["Alejandro O'Keeffe"])
        self.assertEqual(libro['traductores'], ["Josefina D'Alessio"])
        self.assertEqual(libro['otros_papeles'], [{'papel': 'Ilustrador', 'nombre': "Alejandro O'Keeffe"}])
        self.assertEqual(reading_normalizar.normalizar([libro]), 0)

    def test_la_firma_escrita_dos_veces_se_queda_en_una(self):
        libro = {'ilustradores': ['Ana Ana Ruiz'], 'traductores': ['Daruma Daruma', 'Celestial Connection Celestial Connection']}
        self.assertGreater(reading_normalizar.normalizar([libro]), 0)
        self.assertEqual(libro['traductores'], ['Daruma', 'Celestial Connection'])
        self.assertEqual(reading_normalizar.normalizar([libro]), 0)

    def test_la_ficha_de_amazon_se_compara_con_los_nombres_ya_arreglados(self):
        """Si no, el mismo narrador parecería otro y el audiolibro perdería su duración."""
        spec = importlib.util.spec_from_file_location('auditoria', Path(reading_normalizar.__file__).with_name('reading-amazon-audit.py'))
        auditoria = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(auditoria)
        ficha = {'narradores': ['Mari´a Garci´a'], 'otros_papeles': [{'papel': 'Prólogo', 'nombre': 'Ana D´Alessio'}]}
        limpia = auditoria.con_personas_normalizadas(ficha)
        self.assertEqual(limpia, {'narradores': ['María García'], 'otros_papeles': [{'papel': 'Prólogo', 'nombre': "Ana D'Alessio"}]})
        self.assertEqual(ficha['narradores'], ['Mari´a Garci´a'], 'el registro leído no se cambia')

    def test_la_entrada_lo_aplica_a_titulo_y_sinopsis(self):
        libro = {'titulo': 'Feria de monstruos.Cuando el circo', 'sinopsis_completa': 'Uno de tantos.Dos \x93casi\x94 iguales.\nTercera línea.'}
        reading_normalizar.normalizar([libro])
        self.assertEqual(libro['titulo'], 'Feria de monstruos. Cuando el circo')
        self.assertEqual(libro['sinopsis_completa'], 'Uno de tantos. Dos “casi” iguales.\nTercera línea.')
        self.assertEqual(reading_normalizar.normalizar([libro]), 0)


    def test_letra_de_mac_en_un_nombre(self):
        """28/12, isbn-9788493669577: el autor salía como «Nikoli Ggol»."""
        from reading_normalizar import firma_limpia
        self.assertEqual(firma_limpia('Nikol' + chr(0x87) + 'i G' + chr(0x97) + 'gol'), 'Nikolái Gógol')
        self.assertEqual(firma_limpia('Ana Mu' + chr(0x96) + 'oz'), 'Ana Muñoz')
        self.assertEqual(firma_limpia('Kevin O' + chr(0x92) + 'Neil'), firma_limpia('Kevin O’Neil'))


if __name__ == '__main__':
    unittest.main()
