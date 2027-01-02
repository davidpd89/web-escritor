"""Titulares en mayúsculas, citas de prensa y autores en mayúsculas de las fuentes editoriales."""
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
from contrato_libros import incumplen  # noqa: E402
from reading_intake_core import clean_author, strip_shouting  # noqa: E402
from reading_titles import SHOUT_INICIO, cabecera_gritada, cortas_sin_grito, proper_words, tidy_title  # noqa: E402

PLOT = "Tiene siete años y ya conoce el hambre. En la noche polar, su madre ablanda la cuerda."


class StripShoutingTests(unittest.TestCase):
    def test_leading_taglines_and_press_quotes_go_away(self):
        self.assertEqual(strip_shouting("UNA PRECIOSA NOVELA QUE NOS LLEVA A GROENLANDIA " + PLOT), PLOT)
        self.assertEqual(strip_shouting("TODA LEYENDA TIENE UN ORIGEN. «El maestro de la novela histórica.» "
                                        "The Washington Post UN MATRIMONIO BENDECIDO CON LA SANGRE " + PLOT), PLOT)
        self.assertEqual(strip_shouting("LA NOVELA DEBUT MÁS VENDIDA DEL AÑO «¡Doce estrellas!» LISA JEWEL "
                                        "UN PUEBLO PEQUEÑO. UN CRIMEN ATROZ. " + PLOT), PLOT)

    def test_inner_shouting_is_lowercased_not_lost(self):
        self.assertEqual(strip_shouting("Un libro de crianza para quienes quieren criar en EQUIPO DE VERDAD. Criar a un hijo no viene con instrucciones."),
                         "Un libro de crianza para quienes quieren criar en equipo de verdad. Criar a un hijo no viene con instrucciones.")
        self.assertEqual(strip_shouting("Una novela que transforma lo íntimo en universal. SIEMPRE ES POSIBLE RECUPERAR LA FELICIDAD Luca, de catorce años, vive junto al mar."),
                         "Una novela que transforma lo íntimo en universal. Siempre es posible recuperar la felicidad. Luca, de catorce años, vive junto al mar.")
        self.assertIn("sencilla: si la receta no se prepara en 20 minutos, no entra",
                      strip_shouting("La promesa es sencilla: SI LA RECETA NO SE PREPARA EN 20 MINUTOS, NO ENTRA EN ESTE LIBRO. Con diez ingredientes."))

    def test_acronyms_normal_text_and_short_leftovers_are_untouched(self):
        for text in ("La ONU y la OTAN firmaron en EEUU un acuerdo que cambió la política de toda Europa.", PLOT):
            self.assertEqual(strip_shouting(text), text)

    def test_short_text_is_kept_whole_but_never_shouting(self):
        # Quitar el titular lo dejaría en nada: se conserva, pero en minúscula (antes se devolvía tal cual
        # y la comprobación del catálogo publicado tumbaba la carga, 10/11).
        self.assertEqual(strip_shouting("EL GRAN LIBRO DEL AÑO Corto."), "El gran libro del año. Corto.")
        self.assertEqual(strip_shouting("FILOSOFÍA&CO ESPECIAL FOUCAULT: Pensamiento, vida y obra del filósofo más citado"),
                         "Filosofía&co especial foucault: Pensamiento, vida y obra del filósofo más citado")
        self.assertEqual(strip_shouting("PON A PRUEBA TU INGENIO. SIGUE LAS PISTAS. ¿PODRÁS? Un reto."),
                         "Pon a prueba tu ingenio. Sigue las pistas. ¿Podrás? Un reto.")

    def test_no_output_opens_shouting_whatever_the_input(self):
        """La invariante que comprueba el catálogo publicado se cumple por construcción, no libro a libro."""
        import itertools
        shout = re.compile(PublishedCatalogueTests.SHOUT)
        tokens = ("FILOSOFÍA&CO", "L'ESPRIT", "AC/DC", "ESPECIAL", "FOUCAULT:", "2024", "Y", "«GRAN»", "NOVELA.", "ÉXITO!")
        tails = ("", "Corto.", "Pensamiento, vida y obra.", PLOT)
        for n in (3, 4):
            for combo in itertools.permutations(tokens, n):
                for tail in tails:
                    text = (" ".join(combo) + " " + tail).strip()
                    self.assertIsNone(shout.match(strip_shouting(text)), text)


class CleanAuthorTests(unittest.TestCase):
    def test_all_caps_names_become_proper_names(self):
        self.assertEqual(clean_author("JØRN LIER HORST"), "Jørn Lier Horst")
        self.assertEqual(clean_author("MARÍA DE LA O"), "María de la O")
        self.assertEqual(clean_author("JEAN-PAUL SARTRE"), "Jean-Paul Sartre")

    def test_styled_pseudonyms_and_normal_names_stay(self):
        for name in ("KKAM", "Ali Smith", "J. R. R. Tolkien", "Alana S. Portero"):
            self.assertEqual(clean_author(name), name)


class CabeceraGritadaTests(unittest.TestCase):
    def test_baja_la_cabecera_y_respeta_el_resto(self):
        proper = proper_words({"libros": [{"titulo": "Cartas a Elena y a María", "autores": ["Federico García Lorca"]},
                                          {"titulo": "LUA Y KAEL: Aprender a decidir", "autores": []}]})
        for antes, despues in (
                ("FE Y TRABAJO: Cómo movilizar a la ONU", "Fe y trabajo: Cómo movilizar a la ONU"),
                ("LAS 10 HERIDAS DEL ALMA: Cómo sanar", "Las 10 heridas del alma: Cómo sanar"),
                ("¿Y SI ESTA VEZ NOS ELEGIMOS?: segunda parte", "¿Y si esta vez nos elegimos?: segunda parte"),
                ("MARÍA Y ELENA: Un cuento", "María y Elena: Un cuento"),
                ("GARCÍA LORCA Y LAS ACTRICES: Teatro", "García Lorca y las actrices: Teatro")):
            self.assertEqual(tidy_title(antes, proper), despues)
        self.assertNotIn("kael", proper)

    def test_la_palabra_corta_suelta_no_es_una_sigla(self):
        for antes, despues in (("Un año de TÉ y magia", "Un año de té y magia"), ("FE para ateos", "Fe para ateos"),
                               ("The prince OF tennis 5", "The prince of tennis 5")):
            self.assertEqual(tidy_title(antes), despues)
        for sano in ("TÚ Y YO: Cómo gestionar", "Dharma: How AI Can Elevate", "Cuentos (EN FORMA)", "Historia de la SS"):
            self.assertEqual(cortas_sin_grito(sano), sano)

    def test_marcas_siglas_y_titulos_sanos_no_cambian(self):
        for sano in ("PINK FLOYD: Un caleidoscopio", "IA y UE: Una guía", "ONU: Historia", "Fe y trabajo: Cómo movilizar"):
            self.assertEqual(cabecera_gritada(sano), 0, sano)
            self.assertEqual(tidy_title(sano), sano)


class PublishedCatalogueTests(unittest.TestCase):
    SHOUT = SHOUT_INICIO.pattern  # la misma regla que repara tidy_title al entrar (reading_titles)

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("builder", ROOT / "scripts/build-reading-catalogue.py")
        cls.builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.builder)
        cls.data = catalogue_store.load(ROOT / "data/reading-catalogue.json")

    def test_no_meta_description_or_card_opens_with_a_shouted_tagline(self):
        # Nombra los libros (contrato_libros): la cuarentena aparta solo esos, no la carga entera (22/12: un titular
        # pegado, «¡DOSTOYEVSKI MUEVE FICHA!ras», tumbó la carga de la tarde con un assert).
        shout = re.compile(self.SHOUT)
        malos = {}
        for b in self.data["libros"]:
            if b["estado"] != "publicado":
                continue
            for text in (self.builder.meta_synopsis(b), self.builder.card_synopsis(b)):
                if shout.match(text):
                    malos[b["id"]] = text[:80]
        incumplen("sinopsis que empieza gritando", malos)

    def test_ningun_titulo_abre_con_la_cabecera_gritada(self):
        """02/01/2027: 59 publicados como «FE Y TRABAJO: Cómo movilizar…»; la «Y» cortaba la racha de mayúsculas."""
        incumplen("título con la cabecera gritada", {b["id"]: b["titulo"][:80] for b in self.data["libros"]
                                                    if b["estado"] == "publicado" and cabecera_gritada(b["titulo"])})
        incumplen("palabra corta gritada en un título sano", {b["id"]: b["titulo"][:80] for b in self.data["libros"]
                  if b["estado"] == "publicado" and cortas_sin_grito(b["titulo"]) != b["titulo"]})

    def test_glued_shouted_tagline_is_stripped(self):
        """El reparador ve el titular aunque vaya pegado a la frase siguiente sin espacio."""
        out = strip_shouting("¡DOSTOYEVSKI MUEVE FICHA!ras la batalla contra Guild parece que la paz ha retornado a la ciudad y todos celebran.")
        self.assertIsNone(re.match(self.SHOUT, out), out)
        self.assertIn("la batalla contra Guild", out)

    def test_glued_label_that_ate_the_first_words_drops_the_broken_sentence(self):
        """26/12: «MANGA PARA ADULTOSro de 3.000 años…» (por «Dentro de») en dos fichas de Amazon."""
        out = strip_shouting("MANGA PARA ADULTOSro de 3.000 años, el Señor del Mal volverá en el cuerpo de un joven. "
                             "Amano, un chico medio demonio, viaja al mundo humano en busca de quien pueda evitarlo.")
        self.assertTrue(out.startswith("Amano, un chico medio demonio"), out)
        sano = "La NASA y la ESA buscan vida. Una historia que recorre medio siglo de exploración del espacio y sus gentes."
        self.assertEqual(strip_shouting(sano), sano)

    def test_label_glued_to_a_quote_is_stripped_with_it(self):
        """26/12: «FLORES DEL SILENCIO"Las palabras del sabio…» tumbó los contratos del catálogo."""
        out = strip_shouting('FLORES DEL SILENCIO"Las palabras del sabio son flores del silencio".En nuestra persecución '
                             'de la felicidad los seres humanos nos embarcamos en las más extravagantes aventuras.')
        self.assertTrue(out.startswith("En nuestra persecución"), out)
        cierre = strip_shouting('"FLORES DEL SILENCIO"Las palabras del sabio son flores que ofrecen su perfume a quien '
                                'pasa a su lado y se toma el tiempo de mirarlas.')
        self.assertTrue(cierre.startswith("Las palabras del sabio"), cierre)

    def test_broken_caps_title_is_normalised_before_it_reaches_the_card(self):
        """Un título gritado salvo la inicial («dERMATOLOGÍA GENERAL BÁSICA») lo rechaza este contrato por su racha
        de 2+ mayúsculas; el normalizador de altas (tidy_title) debe verlo igual y arreglarlo, no solo los enteros
        en mayúsculas. Si no, el título llega a la sinopsis de la ficha y tumba la carga (16/11)."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("reading_titles", ROOT / "scripts/reading_titles.py")
        titles = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(titles)
        shout = re.compile(self.SHOUT)
        for raw in ("dERMATOLOGÍA GENERAL BÁSICA", "DERMATOLOGÍA GENERAL BÁSICA", "hISTORIA DE LA FILOSOFÍA"):
            tidy = titles.tidy_title(raw)
            card = f"{tidy}, de Juan Ferrando Barberá. Edición de Grupo Aula Médica en castellano."
            self.assertIsNone(shout.match(card), (raw, tidy))

    def test_no_published_author_is_written_in_capitals(self):
        # Nombra los libros (contrato_libros): la cuarentena aparta solo esos, no la carga entera.
        incumplen('autor en mayúsculas', {b['id']: ', '.join(a for a in b['autores'] if clean_author(a) != a)
                                          for b in self.data['libros'] if any(clean_author(a) != a for a in b['autores'])})


if __name__ == "__main__":
    unittest.main()
