"""Nombres que ve el lector en las páginas de autor y de sello (ronda samuel96).

Clase de fallo: una firma o un sello que la fuente trae mal escrito llega tal cual al h1, a las migas y a la frase de
presentación («osvaldo cibils escribe sobre…», «DOBBS.», «editorial minúscula (sello independiente)…»). Se arregla al leer
los datos, y libro y ficha pasan por la misma función, así que el nombre sigue uniendo un libro con su autor.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from reading_intake_core import credit_key, display_author, display_author_page, display_credits, display_publisher  # noqa: E402

spec = importlib.util.spec_from_file_location("builder_nombres", ROOT / "scripts/build-reading-catalogue.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class NombreDeOficioTests(unittest.TestCase):
    """01/01/2027: 453 firmas de quien traduce, ilustra o narra salían a gritos o partidas en la ficha y en su página."""

    def test_una_persona_partida_por_punto_y_coma(self):
        self.assertEqual(display_credits(["YOLANDA; FONTAL RUEDA"]), ["Yolanda Fontal Rueda"])
        self.assertEqual(display_credits(["JOSE LUIS; LOPEZ MUÑOZ"], {credit_key("José Luis López Muñoz"): "José Luis López Muñoz"}),
                         ["José Luis López Muñoz"])

    def test_varias_personas_en_la_misma_firma(self):
        self.assertEqual(display_credits(["Mauricio Espinoza; Victor Vimos"]), ["Mauricio Espinoza", "Victor Vimos"])
        self.assertEqual(display_credits(["HORACIO; PESSARRODONA ARTIGAS, MARTA;VAZQUEZ RIAL"]),
                         ["Marta Pessarrodona Artigas", "Horacio Vazquez Rial"])
        self.assertEqual(display_credits(["Karageorgiou, Alejandra;Keselman, Adriana;Orensztajn,"]),
                         ["Alejandra Karageorgiou", "Adriana Keselman"])

    def test_restos_de_una_lista_cortada(self):
        self.assertEqual(display_credits([", MERLO, AURORA", ", S", "Magoz,"]), ["Aurora Merlo", "Magoz"])

    def test_nombre_de_pila_repetido_solo_si_la_persona_ya_consta(self):
        conocidas = {credit_key("Ulla Ljungström"): "Ulla Ljungström"}
        self.assertEqual(display_credits(["Ulla Ulla Ljungström", "Ulla Ljungström"], conocidas), ["Ulla Ljungström"])
        self.assertEqual(display_credits(["García García Ana", "Ana López López"]), ["García García Ana", "Ana López López"])

    def test_el_libro_entero(self):
        libro = {"autores": ["Ana Ruiz"], "traductores": [", S"], "traductores_fuente": "amazon", "ilustradores": ["SARAH JENNINGS", "Sarah Jennings"],
                 "otros_papeles": [{"nombre": "ELIA BARCELÓ", "papel": "Redactor"}]}
        for _ in range(2):  # la cuarentena vuelve a validar el mismo lote
            builder.presentar_nombres([libro])
            self.assertEqual(libro, {"autores": ["Ana Ruiz"], "ilustradores": ["Sarah Jennings"],
                                     "otros_papeles": [{"nombre": "Elia Barceló", "papel": "Redactor"}]})


class NombreDeAutorTests(unittest.TestCase):
    def test_minusculas_enteras_pasan_a_nombre_propio(self):
        self.assertEqual(display_author("osvaldo cibils"), "Osvaldo Cibils")
        self.assertEqual(display_author("national geographic"), "National Geographic")
        self.assertEqual(display_author("maría del carmen ramírez torres"), "María del Carmen Ramírez Torres")
        self.assertEqual(display_author("josep-joan badia ardanuy"), "Josep-Joan Badia Ardanuy")

    def test_estilo_propio_de_la_persona_se_respeta(self):
        for nombre in ("bell hooks", "rupi kaur", "khara", "KKAM", "J. R. R. Tolkien", "Ursula K. Le Guin"):
            self.assertEqual(display_author(nombre), nombre)

    def test_punto_de_cierre_de_la_firma_se_quita_pero_no_el_de_una_abreviatura(self):
        self.assertEqual(display_author("Adams."), "Adams")
        self.assertEqual(display_author("DOBBS."), "DOBBS")
        self.assertEqual(display_author("De Lorenzo Román."), "De Lorenzo Román")
        for nombre in ("Gomdori Co.", "Lulu Press, Inc.", "Pablo C. Reyna", "A. Sr."):
            self.assertEqual(display_author(nombre), nombre)

    def test_tilde_mayuscula_dentro_de_la_palabra(self):
        self.assertEqual(display_author("Gema SÁnchez JimÉnez"), "Gema Sánchez Jiménez")
        self.assertEqual(display_author("BOLLÉE"), "BOLLÉE")  # seudónimo en mayúsculas: no es un fallo
        self.assertEqual(display_author("MARÍA DE LA O"), "María de la O")

    def test_apellidos_en_mayusculas_junto_al_nombre(self):
        # QA de 60 fichas (24/12): 79 firmas del catálogo salían «Bonifacio MARTÍN ESCURÍN» en ficha y tarjetas.
        casos = {
            "Bonifacio MARTÍN ESCURÍN": "Bonifacio Martín Escurín",
            "ZELTIA Asorey IGLESIAS SILVESTRE": "Zeltia Asorey Iglesias Silvestre",
            "José Manuel BANDRÉZ SÁNCHEZ-CRUZAT": "José Manuel Bandréz Sánchez-Cruzat",
            "Javier DE LA FUENTE": "Javier de la Fuente",
            "Lucas MALLAD Y PUEYO": "Lucas Mallad y Pueyo",
            "ANA GONZáLEZ IZQUIERDO": "Ana González Izquierdo",
            "Dr. ALEJANDRO JUNGER": "Dr. Alejandro Junger",
        }
        for crudo, visto in casos.items():
            self.assertEqual(display_author_page(crudo), visto)

    def test_siglas_romanos_entidades_y_seudonimos_no_se_tocan(self):
        for nombre in ("SANTIPEREZ", "DOBBS", "Lee A. Grant MB ChB BA(Oxon) MRCS FRCR", "Comisión Permanente HOAC",
                       "SEPG - Sociedad Española de Psicogeriatría", "Anónimo del siglo XIII", "Juan Carlos I",
                       "Editorial SALVAT Ediciones", "Neil Gaiman", "J.R.R. Tolkien"):
            self.assertEqual(display_author_page(nombre), nombre)

    def test_la_grafia_canonica_de_los_datos_no_cambia(self):
        # display_author une los datos con su ficha (author_index): reescribirla obligaba a retirar fichas.
        self.assertEqual(display_author("Bonifacio MARTÍN ESCURÍN"), "Bonifacio MARTÍN ESCURÍN")

    def test_es_idempotente(self):
        for nombre in ("osvaldo cibils", "DOBBS.", "Gema SÁnchez JimÉnez", "Neil Gaiman", "Saku.",
                       "Bonifacio MARTÍN ESCURÍN", "ANA GONZáLEZ IZQUIERDO"):
            self.assertEqual(display_author(display_author(nombre)), display_author(nombre))
            self.assertEqual(display_author_page(display_author_page(nombre)), display_author_page(nombre))


class NombreDeSelloTests(unittest.TestCase):
    def test_sello_en_minusculas_y_punto_final(self):
        self.assertEqual(display_publisher("editorial minúscula"), "Editorial Minúscula")
        self.assertEqual(display_publisher("Saku."), "Saku")
        self.assertEqual(display_publisher("Oficina Española de Patentes y Marcas."), "Oficina Española de Patentes y Marcas")

    def test_un_sello_con_varias_grafias_se_muestra_con_una_sola(self):
        for crudo, visto in (("Trotalibros Editorial", "Trotalibros"), ("Olejnik", "Ediciones Olejnik"),
                             ("Metales Pesados", "Ediciones Metales Pesados"), ("Editions Jonglez", "Jonglez"),
                             ("Miño y Dávila", "Miño y Dávila Editores"), ("Editorial Losada", "Losada"),
                             ("Plaza y Valdes", "Plaza y Valdés Editores"), ("Harpercollins", "HarperCollins"),
                             ("Harper Collins", "HarperCollins")):
            self.assertEqual(display_publisher(crudo), visto)
            self.assertEqual(display_publisher(visto), visto)

    def test_sellos_distintos_no_se_unen(self):
        for nombre in ("Libros Cúpula", "Ediciones la Cúpula", "Arco Libros", "Editorial Arco", "Lumen", "Lumen Press"):
            self.assertEqual(display_publisher(nombre), nombre)

    def test_sellos_correctos_no_cambian(self):
        for nombre in ("DK", "Lulu Press, Inc.", "Gato Sueco Editorial S. Coop. Mad.", "Penguin Bolsillo", "1st-ed 1st-im"):
            self.assertEqual(display_publisher(nombre), nombre)


class ConstructorTests(unittest.TestCase):
    def test_validate_devuelve_los_libros_con_el_nombre_que_se_muestra(self):
        libro = {"autores": ["osvaldo cibils", "DOBBS."], "editorial": "editorial minúscula"}
        devuelto = builder.con_libro(lambda data, root, actual: [libro])({}, ROOT)
        self.assertEqual(devuelto[0]["autores"], ["Osvaldo Cibils", "DOBBS"])
        self.assertEqual(devuelto[0]["editorial"], "Editorial Minúscula")

    def test_dos_fichas_que_acabarian_con_el_mismo_nombre_conservan_su_grafia(self):
        fichas = [{"nombre": "ana ruiz"}, {"nombre": "Ana Ruiz"}, {"nombre": "luis gil"}]
        builder.presentar_registros(fichas, display_author)
        self.assertEqual([f["nombre"] for f in fichas], ["ana ruiz", "Ana Ruiz", "Luis Gil"])

    def test_fichas_reales_ningun_nombre_de_autor_ni_de_sello_se_muestra_roto(self):
        fichas = builder.author_records(ROOT)
        sellos = builder.all_publisher_records(ROOT)
        self.assertEqual(sorted(f["nombre"] for f in fichas if display_author(f["nombre"]) != f["nombre"]), [])
        self.assertEqual(sorted(s["nombre"] for s in sellos if display_publisher(s["nombre"]) != s["nombre"]), [])

    def test_las_siglas_de_una_orden_religiosa_se_escriben_como_siglas(self):
        for crudo, visto in (("Baltasar de Vitoria ((O F M ))", "Baltasar de Vitoria (O.F.M.)"),
                             ("Luis de la Puente ((S I ))", "Luis de la Puente (S.I.)"),
                             ("Héctor García (Kirai)", "Héctor García (Kirai)")):
            self.assertEqual(display_author_page(crudo), visto)
            self.assertEqual(display_author_page(visto), visto)

    def test_libro_y_ficha_siguen_unidos_por_el_nombre_tras_el_cambio(self):
        crudas = [{"nombre": "osvaldo cibils"}, {"nombre": "Gema SÁnchez JimÉnez"}, {"nombre": "Neil Gaiman"},
                  {"nombre": "Anna MILBOURNE"}]
        libros = [{"autores": ["osvaldo cibils"]}, {"autores": ["Gema SÁnchez JimÉnez", "Neil Gaiman"]},
                  {"autores": ["Anna MILBOURNE"]}]
        antes = sum(any(f["nombre"] in b["autores"] for b in libros) for f in crudas)
        builder.presentar_nombres(libros)
        builder.presentar_registros(crudas, display_author_page)
        despues = sum(any(f["nombre"] in b["autores"] for b in libros) for f in crudas)
        self.assertEqual((antes, despues), (4, 4))
        self.assertEqual(libros[2]["autores"], ["Anna Milbourne"])


if __name__ == "__main__":
    unittest.main()
