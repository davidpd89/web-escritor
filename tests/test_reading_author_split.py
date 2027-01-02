import json
import subprocess
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

sys.path.insert(0, str(ROOT / "tests"))
from contrato_libros import incumplen  # noqa: E402
from reading_intake_core import AUTORES_UNIFICADOS, HOMONIMOS, author_index, canonical_authors, display_author_page, separar_homonimos, split_authors, unify_spellings  # noqa: E402


class AuthorVariantsTest(unittest.TestCase):
    """Una persona, una firma: la clase de fallo es «la misma persona con dos grafías», no un nombre concreto."""

    def test_firmas_rotas_de_la_fuente(self) -> None:
        casos = {
            'Oscar (adapt. María Forero) Wilde': ['Oscar Wilde'],
            'Jane Austen (Adaptación de Ariadna Hernández)': ['Jane Austen'],
            'Andres Serrano (S.I.)': ['Andrés Serrano'],
            'Charles-Louis Richard ((O P ))': ['Charles-Louis Richard'],
            'Juan Donoso Cortés (Marqués de Valdega': ['Juan Donoso Cortés'],
            'Abbé)': [],
            '68': [],
            'Epicuro y otros': ['Epicuro'],
            'Karina & Marina Karina & Marina': ['Karina & Marina'],
            'Collodi, Carlo (Seud. de Lorenzini': ['Carlo Collodi'],
            '(INBAL), Instituto Nacional de Bellas Artes y Literatura':
                ['Instituto Nacional de Bellas Artes y Literatura (INBAL)'],
            'Rod Reis Vita Ayala Tini Howard Jan Duursema Francesco Mobili':
                ['Rod Reis', 'Vita Ayala', 'Tini Howard', 'Jan Duursema', 'Francesco Mobili'],
        }
        for firma, esperado in casos.items():
            with self.subTest(firma=firma):
                self.assertEqual(split_authors([firma]), esperado)
                self.assertEqual(split_authors(esperado), esperado)

    def test_los_seudonimos_y_las_cifras_con_nombre_se_quedan(self) -> None:
        for firma in ('Héctor García (Kirai)', '72 Kilos', 'Taizan 5', 'Yi Yi', 'Imprenta Real (Madrid)'):
            with self.subTest(firma=firma):
                self.assertEqual(split_authors([firma]), [firma])

    def test_surname_first_becomes_given_name_first(self):
        for raw, expected in (("Adlard, Charlie", "Charlie Adlard"), ("Byers, Richard Lee", "Richard Lee Byers"),
                              ("Salvatore, R. A.", "R. A. Salvatore"), ("García-García , David", "David García-García"),
                              ("García Márquez, Gabriel", "Gabriel García Márquez")):
            self.assertEqual(split_authors([raw]), [expected])
            self.assertEqual(split_authors(split_authors([raw])), [expected])  # idempotente

    def test_surname_first_leaves_suffixes_companies_and_collectives(self):
        for raw in ("Jacob, Jr", "Diseño, S.L.", "Varios Autores, AA.VV", "autores antiguos, Varios", "Fresno, Carlos y Luis"):
            self.assertEqual(split_authors([raw]), [raw])
        self.assertEqual(split_authors(["Lucía Ruiz Lafita, Delirium"]), ["Lucía Ruiz Lafita", "Delirium"])

    def test_collective_signature_written_twice_is_one_collective(self):
        self.assertEqual(split_authors(["Vv.aa. Vv.aa."]), ["Varios autores"])
        self.assertEqual(split_authors(["Anonimo Anonimo"]), ["Anónimo"])
        # Seudónimos reales escritos repetidos no son colectivos ni se tocan.
        self.assertEqual(split_authors(["Asato Asato"]), ["Asato Asato"])
        self.assertEqual(split_authors(["Yi Yi"]), ["Yi Yi"])

    def test_spellings_unify_by_accents_case_and_punctuation(self):
        sigs = [["Andres Guinaldo"], ["Andrés Guinaldo"], ["Papa Leon XIV"], ["Papa León XIV"], ["papa León XIV"],
                ["Santa Teresa De Jesus"], ["Santa Teresa de Jesús"], ["Viktor E Frankl"], ["Viktor E. Frankl"],
                ["Arthur POWELL"], ["Arthur Powell"], ["Rafael Gomez Perez"], ["Rafael GÓMEZ PÉREZ"]]
        mapping = unify_spellings(sigs)
        self.assertEqual(mapping["Andres Guinaldo"], "Andrés Guinaldo")
        self.assertEqual(mapping["Papa Leon XIV"], "Papa León XIV")
        self.assertEqual(mapping["papa León XIV"], "Papa León XIV")
        self.assertEqual(mapping["Santa Teresa De Jesus"], "Santa Teresa de Jesús")
        self.assertEqual(mapping["Viktor E Frankl"], "Viktor E. Frankl")
        self.assertEqual(mapping["Arthur POWELL"], "Arthur Powell")
        self.assertEqual(mapping["Rafael GÓMEZ PÉREZ"], "Rafael Gomez Perez")
        # Idempotente: con las firmas ya unificadas no queda nada que cambiar.
        again = [[mapping.get(n, n) for n in s] for s in sigs]
        self.assertEqual(unify_spellings(again), {})

    def test_most_books_then_existing_record_decide(self):
        sigs = [["Equipo San Pablo"]] * 4 + [["Equipo SAN PABLO"]]
        self.assertEqual(unify_spellings(sigs), {"Equipo SAN PABLO": "Equipo San Pablo"})
        self.assertEqual(unify_spellings([["Ana Perez"], ["Ana Pérez"]], pinned=["Ana Perez"]), {"Ana Pérez": "Ana Perez"})

    def test_surname_first_rotation_unifies_towards_given_name_first(self):
        """Pendiente samuel74 (15/12): «Doyle Arthur Conan», «Banfi Cristina», «Darío Rubén» eran otra persona."""
        others = [["Cristina Peri Rossi"], ["Cristina Morales"], ["Rubén Blades"], ["Rubén Pérez"], ["Arthur Miller"],
                  ["Mario Castro"], ["Ana Castro"]]
        sigs = others + [["Arthur Conan Doyle"]] * 3 + [["Doyle Arthur Conan"], ["Banfi Cristina"], ["Cristina Banfi"],
                                                        ["Darío Rubén"], ["Rubén Darío"], ["Castro Juana"]]
        mapping = unify_spellings(sigs, records=["Banfi Cristina", "Darío Rubén"])
        self.assertEqual(mapping, {"Doyle Arthur Conan": "Arthur Conan Doyle", "Banfi Cristina": "Cristina Banfi",
                                   "Darío Rubén": "Rubén Darío"})
        again = [[mapping.get(n, n) for n in s] for s in sigs]
        self.assertEqual(unify_spellings(again, records=["Banfi Cristina", "Darío Rubén"]), {})

    def test_la_ficha_con_wikidata_decide_el_orden(self):
        """Carga 52389319657 (29/12): «William James» pasaba a «James William» porque «James» abre más firmas."""
        others = [[f"James Apellido{chr(65 + i)}"] for i in range(9)]
        sigs = others + [["Walter James"], ["James Walter"]]
        fichas = ["Walter James", "James Walter"]
        self.assertEqual(unify_spellings(sigs, records=fichas), {"Walter James": "James Walter"})
        self.assertEqual(unify_spellings(sigs, records=fichas, known=["Walter James"]),
                         {"James Walter": "Walter James"})
        # Lo decidido en AUTORES_UNIFICADOS manda sobre la frecuencia (30/12: «Kintto Lucas» volvía a «Lucas Kintto»).
        self.assertEqual(unify_spellings(others + [["William James"], ["James William"]], known=["James William"]),
                         {"James William": "William James"})
        # Una ficha escrita a mano manda; un cambio de orden que no es rotación, nombres repetidos y entidades no se tocan.
        self.assertEqual(unify_spellings(others + [["Banfi Cristina"], ["Cristina Banfi"]], pinned=["Banfi Cristina"]),
                         {"Cristina Banfi": "Banfi Cristina"})
        self.assertEqual(unify_spellings([["Juan García Martín"], ["Juan Martín García"], ["Asato Asato"]] * 2), {})

    def test_one_publisher_signed_with_several_company_names_is_one_author(self):
        """22/12: «Susaeta Ediciones», «Ediciones Susaeta», «Equipo Susaeta» y «Susaeta Editorial» eran tres fichas."""
        sigs = ([["Susaeta Ediciones"]] * 5 + [["Ediciones Susaeta"]] * 2 + [["Equipo Susaeta"], ["Susaeta Editorial"],
                ["Equipo Todolibro"]] + [["Todolibro"]] * 2 + [["S.L. Editorial Colex"]] * 3 + [["Editorial Colex S.L."]] + [["Ediciones B"], ["B"], ["Ana Pérez"], ["Lucía Gil"]])
        mapping = unify_spellings(sigs, records=["Equipo Susaeta"])
        self.assertEqual(mapping, {"Ediciones Susaeta": "Susaeta Ediciones", "Equipo Susaeta": "Susaeta Ediciones",
                                   "Susaeta Editorial": "Susaeta Ediciones", "Equipo Todolibro": "Todolibro",
                                   "S.L. Editorial Colex": "Editorial Colex S.L."})
        again = [[mapping.get(n, n) for n in s] for s in sigs]
        self.assertEqual(unify_spellings(again, records=["Equipo Susaeta"]), {})
        # Con ficha escrita a mano manda esa grafía.
        self.assertEqual(unify_spellings([["Susaeta Ediciones"]] * 3 + [["Equipo Susaeta"]], pinned=["Equipo Susaeta"]),
                         {"Susaeta Ediciones": "Equipo Susaeta"})

    def test_conjuncion_e_ante_i(self):
        """26/12: cuatro libros firmados «Sonia Calaza Lopez E Ixusko Ordeñana Gez» tenían una sola autora inventada."""
        self.assertEqual(split_authors(["Sonia Calaza López e Ixusko Ordeñana Gez"]),
                         ["Sonia Calaza López", "Ixusko Ordeñana Gezuraga"])
        self.assertEqual(len(split_authors(["Sonia Calaza Lopez E Ixusko Ordeñana Gez"])), 2)
        for uno in ("Anne E Hill", "Elizabeth E James", "Débora Bós e Silva", "Catarina Sarmento e Castro",
                    "Guillermo E Cervantes Delgado"):
            self.assertEqual(split_authors([uno]), [uno])

    def test_misma_persona_con_otro_nombre(self):
        self.assertEqual(split_authors(["Fiódor M. Dostoievski"]), ["Fiódor Dostoievski"])
        self.assertEqual(split_authors(["Fiodor Dostoyevski", "Lev Tolstoi"]), ["Fiódor Dostoievski", "León Tolstói"])
        self.assertEqual(split_authors(["Sir Arthur Conan Doyle / Homer"]), ["Arthur Conan Doyle", "Homero"])
        # La fuente trae la firma sin tilde; publicada así, check-copy-tildes paraba el índice (25/12).
        self.assertEqual(split_authors(["MATEO ALEMAN"]), ["Mateo Alemán"])
        # Homónimos: la inicial es lo único que los distingue y no se toca.
        for names in (["James Robinson"], ["James A. Robinson"], ["Ana Sánchez"], ["Ana C. Sánchez"], ["Kishimoto"]):
            self.assertEqual(split_authors(names), names)
        for name, variants in AUTORES_UNIFICADOS.items():
            self.assertEqual(split_authors([name]), [name], "la grafía elegida no puede cambiar ni ser variante de otra")
            for variant in variants:
                self.assertEqual(split_authors([variant]), [name])

    def test_homonimos_se_separan_libro_a_libro(self):
        # 30/12: la ficha de Charles Williams juntaba al novelista de «Calma total» con el de los Inklings.
        self.assertEqual(separar_homonimos("isbn-9791387521486", ["Charles Williams"]), ["Charles Walter Stansby Williams"])
        self.assertEqual(separar_homonimos("isbn-9791399109115", ["Charles Williams"]), ["Charles Williams"])
        self.assertEqual(separar_homonimos("isbn-9788491494171", ["Antonio Manuel", "Manuel Antonio Rubio Sánchez"]),
                         ["Manuel Antonio Rubio Sánchez"])
        for ident, tabla in HOMONIMOS.items():
            for completa in filter(None, tabla.values()):
                self.assertEqual(separar_homonimos(ident, split_authors([completa])), [completa], "idempotente")

    def test_mismo_identificador(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("normalize_authors_id", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        ficha = lambda n, q, tipo="bibliografico": {"nombre": n, "wikidata": q, "tipo": tipo}  # noqa: E731
        authors = {"autores": [ficha("Ana María Gil", "Q1"), ficha("Ana Gil", "Q1"), ficha("Masashi Kishimoto", "Q2"),
                               ficha("Kishimoto", "Q2"), ficha("Sola Pérez", "Q3"), ficha("Luis Sanz", "Q4"),
                               ficha("L. Sanz", "Q4", "manual"), ficha("Sin Libros Gil", "Q1")]}
        mapping, avisos = module.mismo_identificador(
            authors, {"Ana María Gil": 1, "Ana Gil": 3, "Masashi Kishimoto": 7, "Kishimoto": 1, "Sola Pérez": 2,
                      "Luis Sanz": 9, "L. Sanz": 1})
        self.assertEqual(mapping, {"Ana María Gil": "Ana Gil", "Luis Sanz": "L. Sanz"})
        self.assertEqual(avisos, ["wikidata Q2: Kishimoto / Masashi Kishimoto"])
        # 26/12: «Haizea López» y «Haizea López Martínez» son la misma; una firma conjunta no es su primera persona.
        fold = lambda *n: [module._name_words(x) for x in n]  # noqa: E731
        self.assertTrue(module.misma_persona(fold("Haizea López", "Haizea López Martínez")))
        self.assertFalse(module.misma_persona(fold("Sonia Calaza López", "Sonia Calaza Lopez E Ixusko Ordeñana Gez")))
        self.assertFalse(module.misma_persona(fold("F. Gómez", "F. Simón")))
        # 26/12: la unión perdió a dos coautores, Martina Thörn Durefelt y Jean-Pierre Enard.
        self.assertFalse(module.misma_persona(fold("Hans Thörn Durefelt", "Martina Thörn Durefelt")))
        self.assertFalse(module.misma_persona(fold("Milo Manara", "Milo Manara Jean-Pierre Enard")))
        for uno, otro in (("J. H. Elliott", "John H. Elliott"), ("Sheridan Le Fanu", "Joseph Sheridan Le Fanu"),
                          ("Electra Díaz Ortiz", "Electra D. Ortiz"), ("Lucía Etxebarria", "Lucía Etxebarria de Asteinza"),
                          ("Luis Tomas Melgar", "Luis Melgar"), ("Fidel Castro", "Fidel Castro Ruz")):
            self.assertTrue(module.misma_persona(fold(uno, otro)), uno)
        # 27/12: «Eva Muoz» (6 libros) y «Eva Muñoz» (1): gana la entera aunque tenga menos.
        rota = {"autores": [ficha("Eva Muoz", "Q7"), ficha("Eva Muñoz", "Q7"),
                            ficha("Mara Torres", "Q5"), ficha("María Torres", "Q6")]}
        self.assertEqual(module.mismo_identificador(rota, {"Eva Muoz": 6, "Eva Muñoz": 1, "Mara Torres": 1, "María Torres": 1}),
                         ({"Eva Muoz": "Eva Muñoz"}, []))
        self.assertTrue(module.letra_perdida("Ana Prez", "Ana Pérez (nacídramática)"))
        self.assertFalse(module.letra_perdida("Andres Gil", "Andrés Gil"), "eso es una tilde, no una letra perdida")
        pareja = {"autores": [ficha("Ana Gil", "Q9"), ficha("Ana Gil Sanz", "Q9")]}
        dos = {"Ana Gil": 1, "Ana Gil Sanz": 1}
        self.assertEqual(module.mismo_identificador(pareja, dos, [["Ana Gil", "Ana Gil Sanz"]])[0], {}, "firman juntas un libro")
        self.assertEqual(len(module.mismo_identificador(pareja, dos)[0]), 1)
        # 28/12: la grafía de AUTORES_UNIFICADOS gana aunque la otra tenga más libros.
        riego = {"autores": [ficha("Marta del Riego", "Q8"), ficha("Marta del Riego Anta", "Q8")]}
        self.assertEqual(module.mismo_identificador(riego, {"Marta del Riego": 5, "Marta del Riego Anta": 1})[0],
                         {"Marta del Riego": "Marta del Riego Anta"})

        # 28/12: 37 parejas avisaban en cada carga y había que decidirlas a mano.
        for uno, otro in (("Lewis Caroll", "Lewis Carroll"), ("Fiódor Dostoyevski", "Fiódor Dostoievski"),
                          ("Marc S. Sabatine, MD, MPH", "Marc S. Sabatine"), ("Fernando Luis Cabal Riera", "Fernando Cabal")):
            self.assertTrue(module.misma_firma(uno, otro), uno)
        self.assertTrue(module.misma_firma("José Zorrilla y Moral", "José Zorrilla", wikidata=True))
        self.assertFalse(module.misma_firma("José Zorrilla y Moral", "José Zorrilla"), "un perfil de Amazon puede ser de dos")
        for uno, otro in (("Hans Thörn Durefelt", "Martina Thörn Durefelt"), ("Milo Manara", "Milo Manara Jean-Pierre Enard"),
                          ("Kishimoto", "Masashi Kishimoto"), ("Janet Hall", "Janet Ahlberg"),
                          ("Sonia Calaza López", "Sonia Calaza Lopez E Ixusko Ordeñana Gez")):
            self.assertFalse(module.misma_firma(uno, otro, wikidata=True), uno)
        # De un grupo de tres se unen las dos que casan y se avisa de la otra.
        tres = {"autores": [ficha("Lewis Carroll", "Q3"), ficha("Lewis Caroll", "Q3"), ficha("Otra Persona", "Q3")]}
        self.assertEqual(module.mismo_identificador(tres, {"Lewis Carroll": 5, "Lewis Caroll": 1, "Otra Persona": 1}),
                         ({"Lewis Caroll": "Lewis Carroll"}, ["wikidata Q3: Lewis Carroll / Otra Persona"]))
        firmas = {"autores": [ficha("J.K. Rowling", "Q4"), ficha("Robert Galbraith", "Q4")]}
        self.assertEqual(module.mismo_identificador(firmas, {"J.K. Rowling": 5, "Robert Galbraith": 1}), ({}, []))

    def test_direccion_de_una_ficha_nueva_con_letras_especiales(self):
        from reading_intake_pipeline import _new_author_slug
        for nombre, direccion in (("Stanisław Lem", "stanislaw-lem"), ("Søren Kierkegaard", "soren-kierkegaard"),
                                  ("Ana Peña", "ana-pena")):
            self.assertEqual(_new_author_slug(nombre, set()), direccion)

    def test_la_ficha_que_se_queda_hereda_lo_de_la_retirada(self):
        """26/12: unir «Flavia Company i Navau» con «Flavia Company» tiraba su foto y su biografía."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("normalize_authors_hereda", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        vieja = {"nombre": "Flavia Company i Navau", "slug": "flavia-company-i-navau", "tipo": "bibliografico", "wikidata": "Q1",
                 "foto": {"url": "f"}, "biografia_breve": "b", "amazon_autor_id": "A1", "amazon_biografia": "x",
                 "identificadores": {"viaf": "1", "bne": "2"}}
        cambio = [("isbn-1", ["Flavia Company i Navau"], ["Flavia Company"])]

        def hereda(cambios=cambio, **nueva):
            ficha = {"nombre": "Flavia Company", "slug": "flavia-company", "tipo": "bibliografico", **nueva}
            module.heredar_datos([vieja], cambios, {"autores": [ficha]})
            return ficha
        self.assertEqual(hereda(wikidata="Q1", biografia_breve="propia", identificadores={"viaf": "9"}),
                         {**vieja, "nombre": "Flavia Company", "slug": "flavia-company", "biografia_breve": "propia",
                          "identificadores": {"viaf": "9", "bne": "2"}})
        self.assertNotIn("foto", hereda(wikidata="Q2"), "dos Wikidata distintos son dos personas")
        otra = hereda(amazon_autor_id="A2")
        self.assertIn("foto", otra)
        self.assertNotIn("amazon_biografia", otra, "la biografía de Amazon va con su identificador")
        self.assertNotIn("foto", hereda([("isbn-1", ["Flavia Company i Navau"], ["Flavia Company", "Otra"])]),
                         "una firma conjunta no reparte sus datos")

    def test_la_ficha_mal_escrita_se_corrige_con_sus_libros(self):
        """26/12: la ficha «Lope De Vega» ganaba a la grafía de la tabla en los 24 libros suyos."""
        import importlib.util
        from reading_intake_core import grafia_de_ficha
        spec = importlib.util.spec_from_file_location("normalize_authors_grafia", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        casos = {"Lope De Vega": "Lope de Vega", "Manuel Fernández Y González": "Manuel Fernández y González",
                 "Ángel Del Río López": "Ángel del Río López", "Julia De la Fuente": "Julia de la Fuente",
                 "Daniel De Leo": "Daniel De Leo", "Walter De la Mare": "Walter De la Mare", "Dick Van Dyke": "Dick Van Dyke",
                 "Lana Del Rey": "Lana Del Rey"}
        for mala, buena in casos.items():
            self.assertEqual(grafia_de_ficha(mala), buena)
            self.assertEqual(grafia_de_ficha(buena), buena)
        authors = {"autores": [{"nombre": "Lope De Vega", "slug": "lope-de-vega", "descripcion": "Libros de Lope De Vega."}]}
        catalogue = {"libros": [{"id": "x", "autores": ["Lope De Vega"]}]}
        changed, fichas = module.corregir_grafia_de_fichas(catalogue, authors)
        self.assertEqual(changed, [("x", ["Lope De Vega"], ["Lope de Vega"])])
        self.assertEqual(authors["autores"][0], {"nombre": "Lope de Vega", "slug": "lope-de-vega", "descripcion": "Libros de Lope de Vega."})
        self.assertEqual(module.corregir_grafia_de_fichas(catalogue, authors), ([], {}))
        # Lo que la limpieza quita de la firma del libro no puede volver desde la ficha; si ya hay una ficha con el
        # nombre bueno, la mala se queda como está.
        authors = {"autores": [{"nombre": n, "slug": str(i)} for i, n in enumerate(
            ("Anna MILBOURNE", "Auto Laura Cosci", "Whymper Edward *", "Suzu Yuki", "Guión: Suzu Yuki", "RBA Coleccionables"))]}
        module.corregir_grafia_de_fichas({"libros": []}, authors)
        self.assertEqual([a["nombre"] for a in authors["autores"]],
                         ["Anna Milbourne", "Laura Cosci", "Whymper Edward", "Suzu Yuki", "Guión: Suzu Yuki", "RBA Coleccionables"])

    def test_published_catalogue_has_one_spelling_per_person(self):
        """Contrato de datos: salvo dos ediciones que quedarían con título y autores idénticos (las reúne la carga)."""
        catalogue = catalogue_store.load(ROOT / "data/reading-catalogue.json")
        authors = json.loads((ROOT / "data/reading-authors.json").read_text(encoding="utf-8"))["autores"]
        published = [b for b in catalogue["libros"] if b["estado"] == "publicado"]
        # Las mismas fichas fijas que pasa el normalizador: con otras, el orden de una rotación podría salir distinto.
        mapping = unify_spellings([b["autores"] for b in published], [a["nombre"] for a in authors],
                                  [a["nombre"] for a in authors if a.get("tipo") != "bibliografico"])
        pending = []
        for b in published:
            fixed = [mapping.get(n, n) for n in b["autores"]]
            if fixed != b["autores"] and not any(o is not b and o["titulo"].strip().casefold() == b["titulo"].strip().casefold()
                                                 and o["autores"] == fixed for o in published):
                pending.append((b["id"], b["autores"], fixed))
        self.assertEqual(pending, [], "grafías sin unificar; ejecutar scripts/normalize-reading-authors.py")


class AuthorSplitTest(unittest.TestCase):
    def test_institution_with_commas_and_people(self):
        entity = "Área de Gobierno de Urbanismo, Medio Ambiente, Movilidad. Ayuntamiento de Madrid."
        people = ["Francisco Muñoz García", "Nuria Bautista Carrascosa", "Raquel Bravo Rubio", "Julián Briz Escribano"]
        for institution in (entity, entity.replace(", Movilidad", " y Movilidad"),
                            "Departamento de Cultura, Educación, Deportes. Gobierno de Navarra."):
            for tail in ([], people, ["Ana Gil y Luis Paz"], ["García Márquez, Gabriel"]):
                raw = ", ".join([institution] + tail)
                expected = [institution] + (["Ana Gil", "Luis Paz"] if tail == ["Ana Gil y Luis Paz"] else
                                            ["Gabriel García Márquez"] if tail == ["García Márquez, Gabriel"] else tail)
                self.assertEqual(split_authors([raw]), expected)
                self.assertEqual(split_authors(expected), expected)

    def test_several_people_in_one_string(self):
        self.assertEqual(split_authors(["Cristian Morales / Javier González Alcázar"]), ["Cristian Morales", "Javier González Alcázar"])
        self.assertEqual(split_authors(["Itziar Miranda y Jorge Miranda"]), ["Itziar Miranda", "Jorge Miranda"])
        self.assertEqual(split_authors(["Lucía Ruiz Lafita, Delirium"]), ["Lucía Ruiz Lafita", "Delirium"])
        self.assertEqual(split_authors(["Ana López; Luis Gil"]), ["Ana López", "Luis Gil"])

    def test_corporate_author_with_enumeration_is_one_author(self):
        entidad = "Área de Gobierno de Urbanismo, Medio Ambiente y Movilidad"
        self.assertEqual(split_authors([entidad]), [entidad])
        self.assertEqual(split_authors([entidad, "Ayuntamiento de Madrid"]), [entidad, "Ayuntamiento de Madrid"])
        self.assertEqual(split_authors(["Ministerio de Educación, Cultura y Deporte"]), ["Ministerio de Educación, Cultura y Deporte"])
        self.assertEqual(split_authors(split_authors([entidad])), [entidad])
        self.assertEqual(split_authors(["Lucía Ruiz Lafita, Delirium"]), ["Lucía Ruiz Lafita", "Delirium"])

    def test_firma_o_nombre_de_pila_escritos_dos_veces(self):
        for raw, limpio in (('Lady Pecas Lady Pecas', 'Lady Pecas'), ('Ram V Ram V', 'Ram V'), ('Yi Yi Yi Yi', 'Yi Yi'),
                            ('Stendhal Stendhal', 'Stendhal'), ('Gemma Gemma Lienas', 'Gemma Lienas'),
                            ('Emilia Emilia Pardo Bazán', 'Emilia Pardo Bazán'),
                            # 01/01/2027: el trozo repetido está dentro de la firma y tenía ficha de autor propia.
                            ('Miguel de Miguel de Cervantes', 'Miguel de Cervantes'),
                            ('Ananda K. Coomaraswamy K. Coomaraswamy', 'Ananda K. Coomaraswamy'),
                            ('Ignacio Aguilar Jara Aguilar Jara', 'Ignacio Aguilar Jara')):
            with self.subTest(raw=raw):
                self.assertEqual(split_authors([raw]), [limpio])
                self.assertEqual(split_authors([limpio]), [limpio])
        for real in ('Asato Asato', 'Yi Yi', 'Luis David Pérez Pérez', 'Pérez Pérez Luis', 'J. J. Benítez', 'C. C. Hunter',
                     'Hossein Hossein Mohand', 'Marina Tena Tena', 'Marta García García', 'Raúl R. Allen', 'Raúl Allén', 'Mexico (Mexico State)'):
            with self.subTest(real=real):
                self.assertEqual(split_authors([real]), [real])

    def test_handles_and_repeated_names(self):
        self.assertEqual(split_authors(["Úrsula Perona @ursulaperonapsicologa"]), ["Úrsula Perona"])
        self.assertEqual(split_authors(["Pablo R. Coca (@occimorons)"]), ["Pablo R. Coca"])
        self.assertEqual(split_authors(["Hyūga Natsu Hyuganatsu / Touko Shino"]), ["Hyūga Natsu", "Touko Shino"])
        self.assertEqual(split_authors(["Ana López", "ANA LÓPEZ"]), ["Ana López"])

    def test_barra_sin_espacios_separa_personas_y_los_anios_de_vida_no_son_del_nombre(self):
        # 15/12/2026, lector real: «Cyril Lieron/Benoît Dahan» era una sola autora en la ficha y «José María 1860-1933
        # Vargas Vila» no coincidía con la ficha «José María Vargas Vila».
        for raw, esperado in (("Cyril Lieron/Benoît Dahan", ["Cyril Lieron", "Benoît Dahan"]),
                              ("Delitte/ Baiguera", ["Delitte", "Baiguera"]),
                              ("Juan Díaz Canales/ Rubén Pellejero", ["Juan Díaz Canales", "Rubén Pellejero"]),
                              ("José María 1860-1933 Vargas Vila", ["José María Vargas Vila"]),
                              ("Ramón de 1817-1901 Campoamor", ["Ramón de Campoamor"]),
                              ("Ana López (1950-2001)", ["Ana López"])):
            self.assertEqual(split_authors([raw]), esperado, raw)
            self.assertEqual(split_authors(esperado), esperado)  # idempotente
        # Un solo año o un número que es del nombre no se toca.
        for raw in ("72 Kilos", "Animalize21", "Hà Nội 1988"):
            self.assertEqual(split_authors([raw]), [raw])

    def test_roles_are_not_part_of_the_name(self):
        self.assertEqual(split_authors(["(Ed.) Jose Rico Paves"]), ["Jose Rico Paves"])
        self.assertEqual(split_authors(["Ana Gil (coord.)"]), ["Ana Gil"])
        self.assertEqual(split_authors(["Luis Paz (trad.) / Eva Mar"]), ["Luis Paz", "Eva Mar"])
        self.assertEqual(split_authors(["Marta Ruiz, editora"]), ["Marta Ruiz"])
        self.assertEqual(split_authors(["Patri Psicóloga (Patri Psicóloga)"]), ["Patri Psicóloga"])
        # Un seudónimo distinto entre paréntesis es información del autor y se conserva.
        self.assertEqual(split_authors(["Laura Álvarez (La pediatra Laura)"]), ["Laura Álvarez (La pediatra Laura)"])
        self.assertEqual(split_authors(["Eduardo Mendoza"]), ["Eduardo Mendoza"])  # «Ed» al inicio de un nombre
        # 22/12: el crédito escrito con palabras («Adaptación de…») creaba fichas «adaptacion-de-sara-torrico».
        for raw, esperado in (("Adaptación de Sara Torrico", ["Sara Torrico"]),
                              ("Miguel de Cervantes / Adaptación de Olga M Yuste", ["Miguel de Cervantes", "Olga M Yuste"]),
                              ("Ilustraciones de Ana Gil", ["Ana Gil"]),
                              ("Prólogo de Luis Paz", ["Luis Paz"]),
                              ("Traducción a cargo de Eva Mar", ["Eva Mar"])):
            self.assertEqual(split_authors([raw]), esperado, raw)
        # Nombres que empiezan como un rol pero no lo son.
        for raw in ("Edith Wharton", "Notario Pérez", "Dibujante Anónimo", "Versión Original"):
            self.assertEqual(split_authors([raw]), [raw], raw)

    def test_collective_names_have_one_form(self):
        for raw in ("V. Autores", "AA. VV.", "VV.AA.", "Varios", "varios autores"):
            self.assertEqual(split_authors([raw]), ["Varios autores"], raw)
        self.assertEqual(split_authors(["ANÓNIMO"]), ["Anónimo"])
        self.assertEqual(split_authors(["Ana Varios"]), ["Ana Varios"])

    def test_single_names_stay_whole(self):
        for name in ("Santiago Ramón y Cajal", "José Ortega y Gasset",
                     "Moderna de Pueblo", "Enrique López López", "Alaa al Aswani", "KKAM"):
            self.assertEqual(split_authors([name]), [name])
        self.assertEqual(split_authors(["JØRN LIER HORST"]), ["Jørn Lier Horst"])

    def test_idempotent(self):
        names = ["Soumaya Keynes y Chad P. Bown", "Marcos Serén @chefmspin.recetas"]
        self.assertEqual(split_authors(split_authors(names)), split_authors(names))

    def test_published_catalogue_has_one_person_per_author(self):
        # Mismo criterio que `scripts/normalize-reading-authors.py --check`, pero nombrando los libros.
        libros = catalogue_store.load(ROOT / "data/reading-catalogue.json")["libros"]
        # Y con la grafía de su ficha de autor (canonical_authors): si no, el libro no la enlaza.
        fijo = {b["id"]: canonical_authors(split_authors(b["autores"])) for b in libros}
        # Salvo la edición que quedaría con el título y los autores de otra (el normalizador la deja como estaba; dos
        # sellos publican «El doble» de Dostoievski, 24/12): reunirlas en una ficha lo decide la carga.
        clave = lambda b, autores: (b["titulo"].strip().casefold(), tuple(sorted(n.strip().casefold() for n in autores)))  # noqa: E731
        ocupadas = {clave(b, b["autores"]) for b in libros}
        fijo.update({b["id"]: b["autores"] for b in libros
                     if fijo[b["id"]] != b["autores"] and clave(b, fijo[b["id"]]) in ocupadas - {clave(b, b["autores"])}})
        # «Anna MILBOURNE» y «Anna Milbourne» se pintan igual y enlazan la misma ficha: no son dos personas (25/12).
        vista = lambda autores: [display_author_page(n) for n in autores]  # noqa: E731
        incumplen("una persona por autor", {b["id"]: f'{b["autores"]} -> {fijo[b["id"]]}'
                                            for b in libros if vista(fijo[b["id"]]) != vista(b["autores"])})

    def test_canonical_authors(self):
        index = author_index(["H. P. Lovecraft", "CLAMP", "Ana Pérez", "Ana Perez"])
        self.assertEqual(canonical_authors(["H.P. Lovecraft", "Clamp", "Otra Firma"], index),
                         ["H. P. Lovecraft", "CLAMP", "Otra Firma"])
        # Dos fichas con la misma clave: no se elige.
        self.assertEqual(canonical_authors(["ANA PEREZ"], index), ["ANA PEREZ"])
        # Dos grafías de la misma ficha en un libro: una sola firma.
        self.assertEqual(canonical_authors(["Clamp", "CLAMP"], index), ["CLAMP"])

    def test_un_segundo_apellido_con_particula_no_es_otra_persona(self):
        for nombre in ("Antonio León y de Gama", "Rafael Tovar y de Teresa", "Miguel Lasso de la Vega y l'Opez de Tej"):
            self.assertEqual(split_authors([nombre]), [nombre])
        self.assertEqual(split_authors(["Itziar Miranda y Jorge Miranda"]), ["Itziar Miranda", "Jorge Miranda"])

    def test_retired_profiles_point_to_existing_heirs(self):
        # El control de enlaces acepta la baja de una ficha solo si sus herederas existen.
        retired = json.loads((ROOT / "data/reading-author-retirements.json").read_text(encoding="utf-8"))
        registro = json.loads((ROOT / "data/reading-authors.json").read_text(encoding="utf-8"))["autores"]
        slugs = {a["slug"] for a in registro}
        heir_name = {a["slug"]: a["nombre"] for a in registro}
        libros = catalogue_store.load(ROOT / "data/reading-catalogue.json")["libros"]
        from portada_provisional import en_la_web  # un autopublicado o sin portada real tampoco tiene página
        autores_publicados = {n for b in libros if en_la_web(b) for n in b.get("autores", [])}
        for record in retired["retiradas"]:
            old = record["url"].strip("/").split("/")[-1]
            self.assertNotIn(old, slugs, record["url"])
            self.assertFalse((ROOT / record["url"].strip("/") / "index.html").exists(), record["url"])
            for heir in record["sustituidaPor"]:
                self.assertIn(heir.strip("/").split("/")[-1], slugs, heir)
                # La ficha de un autor solo se genera mientras algún libro publicado lo cita: si la cuarentena aparta
                # a su único libro la ficha desaparece y no hay nada que enlazar (no es un fallo de la carga).
                if heir_name[heir.strip("/").split("/")[-1]] in autores_publicados:
                    self.assertTrue((ROOT / heir.strip("/") / "index.html").exists(), heir)

    def test_una_baja_no_apunta_a_una_heredera_que_ya_no_existe(self):
        import importlib.util
        import tempfile
        spec = importlib.util.spec_from_file_location("normalize_authors_herederas", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        url = module.AUTHOR_URL.format
        with tempfile.TemporaryDirectory() as tmp:
            module.RETIREMENTS = Path(tmp) / "bajas.json"
            bajas = [{"url": url("a"), "nombre": "A", "retirada": "2026-12-20", "sustituidaPor": [url("b")]},
                     {"url": url("b"), "nombre": "B", "retirada": "2026-12-21", "sustituidaPor": [url("viva")]},
                     {"url": url("c"), "nombre": "C", "retirada": "2026-12-21", "sustituidaPor": [url("borrada"), url("viva")]},
                     {"url": url("d"), "nombre": "D", "retirada": "2026-12-21", "sustituidaPor": [url("borrada")]},
                     {"url": url("viva"), "nombre": "V", "retirada": "2026-12-19", "sustituidaPor": [url("a")]}]
            module.write(module.RETIREMENTS, {"retiradas": bajas})
            autores = {"autores": [{"nombre": "V", "slug": "viva"}]}
            self.assertEqual(module.sanear_bajas(autores, check=True), [url(x) for x in ("a", "c", "d", "viva")])
            self.assertEqual(module.read(module.RETIREMENTS)["retiradas"], bajas, "con --check no se escribe")
            module.sanear_bajas(autores)
            self.assertEqual({r["url"]: r["sustituidaPor"] for r in module.read(module.RETIREMENTS)["retiradas"]},
                             {url("a"): [url("viva")], url("b"): [url("viva")], url("c"): [url("viva")], url("d"): []})
            self.assertEqual(module.sanear_bajas(autores), [], "la segunda vez no hay nada que cambiar")

    def test_el_texto_de_una_ficha_retirada_pasa_a_su_heredera(self):
        import importlib.util
        import tempfile
        spec = importlib.util.spec_from_file_location("normalize_authors_textos", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        url = module.AUTHOR_URL.format
        with tempfile.TemporaryDirectory() as tmp:
            textos = Path(tmp) / "data/reading-author-texts"
            textos.mkdir(parents=True)
            for slug in ("sola", "con-texto", "nueva-2", "pareja", "sello-books"):
                module.write(textos / f"{slug}.json", {"slug": slug, "intro": slug})
            bajas = {"sello-books": ["nueva"], "sola": ["nueva"], "con-texto": ["nueva-2"], "pareja": ["nueva", "nueva-2"]}
            module.write(Path(tmp) / "data/reading-author-retirements.json",
                         {"retiradas": [{"url": url(v), "nombre": v.replace("-", " "), "sustituidaPor": [url(h) for h in hs]}
                                        for v, hs in bajas.items()]})
            autores = {"autores": [{"nombre": s, "slug": s} for s in ("nueva", "nueva-2")]}
            self.assertEqual(module.trasladar_textos(autores, Path(tmp)), {"sola": "nueva"})
            self.assertEqual(module.read(textos / "nueva.json"), {"slug": "nueva", "intro": "sola"})
            self.assertEqual(module.read(textos / "nueva-2.json")["intro"], "nueva-2")
            self.assertFalse((textos / "sola.json").exists())
            self.assertEqual(module.trasladar_textos(autores, Path(tmp)), {})

    def test_la_comprobacion_de_wikidata_pasa_a_quien_hereda_el_identificador(self):
        """30/12: 9 fichas enlazaban un Wikidata comprobado solo en la ficha retirada (sameAs en rojo)."""
        import importlib.util
        import tempfile
        spec = importlib.util.spec_from_file_location("normalize_authors_respaldo", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        url = module.AUTHOR_URL.format
        with tempfile.TemporaryDirectory() as tmp:
            informe = Path(tmp) / "data/reading-authors-wikidata.json"
            informe.parent.mkdir(parents=True)
            module.write(Path(tmp) / "data/reading-author-retirements.json", {"retiradas": [
                {"url": url(v), "sustituidaPor": [url(h)]} for v, h in (("vieja", "nueva"), ("ajena", "soltada"))]})
            fila = {"motivo": "escritor", "fecha": "2026-12-01", "ids": ["viaf"]}
            module.write(informe, {"vieja": {"qid": "Q1", **fila, "fotos": 3}, "h-g-wells": {"qid": "Q2", **fila},
                                   "ajena": {"qid": "Q3", **fila}, "soltada": {"qid": None, "descartados": ["Q3"]},
                                   "masashi-kishimoto": {"qid": "Q4", **fila}})
            autores = {"autores": [{"nombre": n, "slug": s, "wikidata": q} for n, s, q in (
                ("Nueva", "nueva", "Q1"), ("H. G. Wells", "h-g-wells", "Q2"),
                ("Herbert George Wells", "herbert-george-wells", "Q2"), ("Soltada", "soltada", "Q3"),
                ("Masashi Kishimoto", "masashi-kishimoto", "Q4"), ("Kishimoto", "kishimoto", "Q4"))]}
            self.assertEqual(module.trasladar_respaldo(autores, Path(tmp)),
                             {"nueva": "vieja", "herbert-george-wells": "h-g-wells"})
            final = module.read(informe)
            self.assertEqual(final["nueva"], {"qid": "Q1", **fila}, "las marcas de búsqueda no se copian")
            self.assertEqual(final["soltada"]["qid"], None)
            self.assertNotIn("kishimoto", final, "el mismo identificador en otro nombre no se da por bueno")
            self.assertEqual(module.trasladar_respaldo(autores, Path(tmp)), {}, "la segunda vez no hay nada que pasar")

    def test_una_ficha_que_vuelve_deja_de_ser_baja(self):
        import importlib.util
        import tempfile
        spec = importlib.util.spec_from_file_location("normalize_authors_vuelta", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            module.RETIREMENTS = Path(tmp) / "bajas.json"
            module.write(module.RETIREMENTS, {"retiradas": [{"url": module.AUTHOR_URL.format("rafael"), "nombre": "Rafael",
                         "retirada": "2026-12-25", "sustituidaPor": [module.AUTHOR_URL.format("dr-rafael")]}]})
            module.record_retirements([{"nombre": "Dr. Rafael", "slug": "dr-rafael"}], [("x", ["Dr. Rafael"], ["Rafael"])],
                                      {"autores": [{"nombre": "Rafael", "slug": "rafael"}]}, "2026-12-26")
            self.assertEqual([(r["url"], r["sustituidaPor"]) for r in module.read(module.RETIREMENTS)["retiradas"]],
                             [(module.AUTHOR_URL.format("dr-rafael"), [module.AUTHOR_URL.format("rafael")])])
            # La ficha corregida conserva la dirección: no es una baja.
            module.write(module.RETIREMENTS, {"retiradas": []})
            module.record_retirements([{"nombre": "Stanislaw Lem", "slug": "stanislaw-lem"}], [("x", ["Stanislaw Lem"], ["Stanisław Lem"])],
                                      {"autores": [{"nombre": "Stanisław Lem", "slug": "stanislaw-lem"}]}, "2026-12-26")
            self.assertEqual(module.read(module.RETIREMENTS)["retiradas"], [])

    def test_el_coautor_no_hereda_la_ficha_retirada(self):
        import importlib.util
        import tempfile
        spec = importlib.util.spec_from_file_location("normalize_authors_coautor", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fichas = {"autores": [{"nombre": "Ana Ruiz Gil", "slug": "ana-ruiz-gil"}, {"nombre": "Luis Paz", "slug": "luis-paz"}]}
        for cambios, heredera in (
                ([("x", ["Luis Paz", "Ruiz Gi"], ["Luis Paz", "Ana Ruiz Gil"])], "ana-ruiz-gil"),
                # La firma sobraba en un libro y se sustituye en otro: hereda la que la sustituye.
                ([("x", ["Ruiz Gi", "Luis Paz"], ["Luis Paz"]), ("y", ["Ruiz Gi"], ["Ana Ruiz Gil"])], "ana-ruiz-gil"),
                # Solo sobraba: queda quien firma el libro.
                ([("x", ["Ruiz Gi", "Luis Paz"], ["Luis Paz"])], "luis-paz")):
            with tempfile.TemporaryDirectory() as tmp:
                module.RETIREMENTS = Path(tmp) / "bajas.json"
                module.record_retirements([{"nombre": "Ruiz Gi", "slug": "ruiz-gi"}], cambios, fichas, "2026-12-30")
                self.assertEqual([r["sustituidaPor"] for r in module.read(module.RETIREMENTS)["retiradas"]],
                                 [[module.AUTHOR_URL.format(heredera)]])

    def test_heir_chains_resolve_to_live_profiles(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("normalize_authors", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        payload = {"retiradas": [{"url": "/a/", "sustituidaPor": ["/b/", "/x/"]}, {"url": "/b/", "sustituidaPor": ["/c/"]},
                                 {"url": "/c/", "sustituidaPor": ["/d/", "/y/"]}]}
        module.resolve_heir_chains(payload)
        self.assertEqual([r["sustituidaPor"] for r in payload["retiradas"]], [["/d/", "/x/", "/y/"], ["/d/", "/y/"], ["/d/", "/y/"]])

    def test_description_follows_the_unified_spelling(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("normalize_authors", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        catalogue = {"libros": [{"id": "a", "autores": ["Lina Lim"], "descripcion_breve": "Unholy Blood 01, de Lim Lina."},
                                {"id": "b", "autores": ["A", "B"], "descripcion_breve": "X, de A/B."}]}
        module.rename_in_descriptions(catalogue, [("a", ["Lim Lina"], ["Lina Lim"]), ("b", ["A/B"], ["A", "B"])])
        self.assertEqual([b["descripcion_breve"] for b in catalogue["libros"]], ["Unholy Blood 01, de Lina Lim.", "X, de A/B."])

    def test_quien_adapta_y_el_seudonimo_declarado_no_forman_parte_del_nombre(self):
        self.assertEqual(split_authors(['J. F. Cooper', 'adapt. María Forero']), ['J. F. Cooper', 'María Forero'])
        self.assertEqual(split_authors(['Leonie (Pseudónimo) Swann']), ['Leonie Swann'])
        self.assertEqual(split_authors(['Oscar (adapt. María Forero) Wilde']), ['Oscar Wilde'])

    def test_la_descripcion_cita_a_los_autores_del_libro(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("normalize_authors_firma", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        fin = ". Edición de Uno en castellano, en tapa blanda. Consta de 9 páginas."
        libros = [{"id": "a", "titulo": "Mr. Hyde", "autores": ["Varios autores"], "descripcion_breve": "Mr. Hyde, de Vvaa Vvaa" + fin},
                  {"id": "b", "titulo": "B", "autores": ["H. P. Lovecraft"], "descripcion_breve": "B, de H. P. Lovecraft" + fin},
                  {"id": "c", "titulo": "C", "autores": [], "descripcion_breve": "C, de Nadie" + fin}]
        self.assertEqual(module.firma_de_la_descripcion({"libros": libros}), ["a"])
        self.assertEqual([b["descripcion_breve"][:-len(fin)] for b in libros], ["Mr. Hyde, de Varios autores", "B, de H. P. Lovecraft", "C, de Nadie"])

    def test_la_descripcion_pierde_la_firma_que_sobraba(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("normalize_authors_sobra", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cat = {"libros": [{"id": "x", "descripcion_breve": "Protocolo, de Ana Gil, Luis Sanz. Edición de Sur."}]}
        module.rename_in_descriptions(cat, [("x", ["Ana Gil", "Luis Sanz"], ["Luis Sanz"])])
        self.assertEqual(cat["libros"][0]["descripcion_breve"], "Protocolo, de Luis Sanz. Edición de Sur.")

    def test_retired_page_is_removed_only_when_the_retirement_is_recorded(self):
        import importlib.util
        import tempfile

        spec = importlib.util.spec_from_file_location("normalize_authors", ROOT / "scripts/normalize-reading-authors.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for slug in ("con-sustituta", "sin-sustituta"):
                page = root / "recomendaciones/autores" / slug / "index.html"
                page.parent.mkdir(parents=True)
                page.write_text("<html></html>", encoding="utf-8")
            retired = [{"slug": "con-sustituta"}, {"slug": "sin-sustituta"}]
            removed = module.remove_retired_pages(retired, {"/recomendaciones/autores/con-sustituta/"}, root)
            self.assertEqual(removed, ["/recomendaciones/autores/con-sustituta/"])
            self.assertFalse((root / "recomendaciones/autores/con-sustituta").exists())
            self.assertTrue((root / "recomendaciones/autores/sin-sustituta/index.html").exists())


if __name__ == "__main__":
    unittest.main()
