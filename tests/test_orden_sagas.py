"""«Anterior / Siguiente» de la ficha sigue el orden de la saga (David, 24/12/2026)."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import orden_sagas  # noqa: E402

spec = importlib.util.spec_from_file_location('page_order_sagas', ROOT / 'scripts/build-page-order.py')
orden = importlib.util.module_from_spec(spec)
spec.loader.exec_module(orden)


def libro(titulo, autor='Autora Uno', fecha='2024-01-01', slug=None, **extra):
    return {'titulo': titulo, 'autores': [autor], 'estado': 'publicado', 'fecha_publicacion': fecha,
            'slug': slug or titulo.lower().replace(' ', '-'), **extra}


def titulos(sagas):
    return [[[x['titulo'] for x in e] for e in s] for s in sagas]


class NombreYNumero(unittest.TestCase):
    def saga(self, *libros, **textos):
        salida = orden_sagas.con_nombre(list(libros), [{'nombre': 'Autora Uno', 'slug': 'autora-uno'}], textos)
        return [(nombre, [(n, e[0]['titulo']) for n, e in entregas]) for nombre, entregas in salida]

    def test_el_nombre_se_lee_como_esta_escrito_y_cada_entrega_lleva_su_numero(self):
        self.assertEqual(self.saga(libro('La asistenta'), libro('El secreto (La asistenta 2)'), libro('La jefa (La asistenta 3)')),
                         [('La asistenta', [(1, 'La asistenta'), (2, 'El secreto (La asistenta 2)'), (3, 'La jefa (La asistenta 3)')])])

    def test_la_serie_de_dos_autores_sale_entera_la_firme_quien_la_firme_primero(self):
        """01/01/2027: «Blue Lock» salía dos veces en la ficha de Muneyuki Kaneshiro, con 14 y 13 tomos."""
        def tomo(n, *autores, serie='Blue Lock'):
            return libro(f'{serie} nº {n:02d}', saga_amazon={'nombre': serie, 'numero': n}) | {'autores': list(autores)}
        juntos = self.saga(tomo(1, 'Nomura', 'Kaneshiro'), tomo(2, 'Kaneshiro', 'Nomura'), tomo(3, 'Nomura', 'Kaneshiro'), tomo(4, 'Kaneshiro', 'Nomura'))
        self.assertEqual([[n for n, _ in entregas] for _, entregas in juntos], [[1, 2, 3, 4]])
        # Un tomo suelto de cada firma también forma serie.
        self.assertEqual(len(self.saga(tomo(1, 'Nomura', 'Kaneshiro'), tomo(2, 'Kaneshiro', 'Nomura'))), 1)
        # Dos series que solo comparten el nombre siguen siendo dos.
        self.assertEqual(len(self.saga(tomo(1, 'Nomura'), tomo(2, 'Nomura'), tomo(3, 'Otra'), tomo(4, 'Otra'))), 2)

    def test_dos_numeraciones_de_la_misma_serie_no_se_mezclan(self):
        def tomo(n, titulo, *autores):
            return libro(titulo, saga_amazon={'nombre': 'Murena', 'numero': n}) | {'autores': list(autores)}
        self.assertEqual(len(self.saga(tomo(1, 'El púrpura', 'Dufaux', 'Delaby'), tomo(4, 'Las espinas', 'Dufaux', 'Delaby'),
                                       tomo(2, 'Arena', 'Delaby', 'Dufaux'), tomo(4, 'Los que van a morir', 'Delaby', 'Dufaux'))), 2)

    def test_serie_de_del_texto_del_autor_conserva_las_tildes(self):
        """30/12 (run 52796291660): «Serie de divulgación histórica» (Jesús Barranco Reyes) salía «Divulgacion historica»:
        la clave quita «Serie de» y ningún nombre escrito casaba, así que se enseñaba la clave sin tildes."""
        texto = {'sagas': [{'nombre': 'Serie de divulgación histórica', 'libros': ['Grandes liadas', 'Gestas y singularidades']}]}
        [(nombre, _)] = self.saga(libro('Grandes liadas'), libro('Gestas y singularidades', fecha='2025-01-01'), **{'autora-uno': texto})
        self.assertEqual(nombre, 'Divulgación histórica')
        self.assertEqual(orden_sagas.nombres_del_texto('Saga Harry Potter'), ['Harry Potter', 'Harry Potter'])
        self.assertEqual(orden_sagas.nombres_del_texto('La asistenta'), ['La asistenta'])

    def test_el_primero_de_la_lista_del_autor_es_el_1_y_la_novela_corta_no_lleva_numero(self):
        texto = {'sagas': [{'nombre': 'La asistenta', 'libros': ['La asistenta', 'El secreto', 'La boda', 'La jefa']}]}
        [(nombre, entregas)] = self.saga(libro('La asistenta'), libro('El secreto (La asistenta 2)'), libro('La boda'),
                                         libro('La jefa (La asistenta 3)'), **{'autora-uno': texto})
        self.assertEqual((nombre, [n for n, _ in entregas]), ('La asistenta', [1, 2, None, 3]))

    def test_tras_el_ultimo_declarado_no_se_sigue_contando(self):
        """Las listas acaban en derivados y novelas cortas: «Holly», spin-off, salía como el 4 de «Belladonna»."""
        def numeros(nombre, dados, libros):
            clave = orden_sagas.nombre_serie(nombre)
            return orden_sagas.numeros_de_lista({'nombre': nombre, 'libros': libros}, str.casefold,
                                                {(t.casefold(), clave): n for t, n in dados.items()})
        self.assertEqual(numeros('Belladonna', {'Belladonna': 1, 'Foxglove': 2, 'Wisteria': 3}, ['Belladonna', 'Foxglove', 'Wisteria', 'Holly']), [1, 2, 3, None])
        self.assertEqual(numeros('Belladonna', {'Belladonna': 1, 'Wisteria': 3}, ['Belladonna', 'Foxglove', 'Wisteria']), [1, 2, 3])
        # El propio título lo confirma, en cifras o en romanos.
        self.assertEqual(numeros('Yona', {'Alba': 1}, ['Alba', 'Yona 02, princesa del amanecer', 'Los reinos: parte III', 'Un epílogo']), [1, 2, 3, None])
        # Una trilogía con sus tres libros no tiene derivados; con cuatro, alguno sobra.
        self.assertEqual(numeros('Trilogía irlandesa', {'Uno': 1, 'Dos': 2}, ['Uno', 'Dos', 'Tres']), [1, 2, 3])
        self.assertEqual(numeros('Trilogía irlandesa', {'Uno': 1, 'Dos': 2}, ['Uno', 'Dos', 'Tres', 'Cuatro']), [1, 2, None, None])

    def test_el_subtitulo_no_pierde_el_numero_declarado(self):
        dichos = [('El umbral: Los huesos nunca mienten', ('ruth', 2)), ('Una tumba: Algunos secretos', ('ruth', 3)),
                  ('Ruth: La primera', ('ruth', 7)), ('Mapa: del norte', ('ruth', 8)), ('Mapa: del sur', ('ruth', 9)), ('El rey: Otro caso', None)]
        explicitos, obras = {}, set()
        orden_sagas.suma_sin_subtitulo(dichos, explicitos, obras, str.casefold)
        self.assertEqual(explicitos, {('el umbral', 'ruth'): 2, ('una tumba', 'ruth'): 3})
        self.assertIn('el rey', obras)
        lista = {'nombre': 'Ruth', 'libros': ['The Marsh', 'The Stone', 'El umbral', 'Una tumba', 'El rey']}
        self.assertEqual(orden_sagas.numeros_de_lista(lista, str.casefold, explicitos, obras), [None, None, 2, 3, None])

    def test_el_titulo_cuenta_aunque_amazon_nombre_otra_serie(self):
        texto = {'autora-uno': {'sagas': [{'nombre': 'Dioses', 'libros': ['The Striker', 'The Defender', 'The Keeper']}]}}
        ajena = {'saga_amazon': {'nombre': 'Romance deportivo', 'numero': 7}}
        salida = self.saga(libro('The Striker (Dioses, 1)', **ajena), libro('The Defender (Dioses, 2)', **ajena), libro('The Keeper'), **texto)
        self.assertEqual([[n for n, _ in entregas] for nombre, entregas in salida if nombre == 'Dioses'], [[1, 2, None]])

    def test_sin_libros_del_principio_no_se_renumera(self):
        texto = {'autora-uno': {'sagas': [{'nombre': 'La casa', 'libros': ['La casa', 'El secreto', 'Vigila']}]}}

        def numeros(*titulos):
            return [n for _, entregas in self.saga(*map(libro, titulos), **texto) for n, _ in entregas]
        self.assertEqual(numeros('El secreto', 'Vigila'), [2, 3])
        self.assertEqual(numeros('La casa', 'El secreto', 'Vigila (La casa 3)'), [1, 2, 3])
        self.assertEqual(numeros('La casa', 'El secreto', 'Vigila (La casa 2)'), [None, None, 2], 'hay una precuela: no se sabe cuál es el 1')

    def test_nombre_sin_rotulos_ni_mayusculas(self):
        for escrito, visible in {'Crimson Moth. Libro': 'Crimson Moth', 'Serie Pecados,': 'Pecados', 'Blue period, vol.': 'Blue period',
                                 'HERO ORGANIZATION': 'Hero organization', 'MAD': 'MAD', 'manara': 'Manara', '¡Atrapa a ese!': '¡Atrapa a ese!',
                                 'Detective conan n?': 'Detective conan'}.items():
            with self.subTest(escrito):
                self.assertEqual(orden_sagas.nombre_visible(escrito), visible)

    def test_el_numero_de_una_coleccion_no_hace_saga(self):
        self.assertEqual(self.saga(libro('Meditaciones'), libro('Meditaciones: 103 (Los pequeños libros de la sabiduría)')), [])


class EntregaDelTitulo(unittest.TestCase):
    def test_lee_la_serie_y_el_numero(self):
        for titulo, esperado in {
                'El secreto (La casa 2) (Best Seller | Ficción)': ('casa', 2),
                'Rey de la codicia (Serie Pecados, 3): Edición limitada': ('pecados', 3),
                'Rebel Witch (Crimson Moth. Libro 2)': ('crimson moth', 2),
                'La jugada de Bea (Juego de canastas #1)': ('juego de canastas', 1),
                'Fire Force 22': ('fire force', 22), 'Blue period, vol. 19': ('blue period', 19),
                'Campamento 1 - La zona rebelde': ('campamento', 1)}.items():
            with self.subTest(titulo):
                self.assertEqual(orden_sagas.del_titulo(titulo), esperado)

    def test_un_numero_que_no_es_de_entrega_no_cuenta(self):
        for titulo in ('Los 7 hábitos de la gente eficaz', '1984', 'El 16 de marzo y el 2 de mayo', 'Estío (13/20)',
                       'Historia de 2024', 'Novela (3)',
                       # Revisión de sagas (25/12/2026): edad o fecha de una colección editorial, decimales, intervalos.
                       'La lectora de mentes (TUCÁN +10)', 'Mio Cid y otras leyendas (Cuatrovientos +12)',
                       'La desaparición de Paco (Español Somos8)', 'Poeta en Nueva York (Centenario Generación del 27)',
                       'ELECTROMEDICINA 5.0: Del mantenimiento al conocimiento',
                       'IV Congreso Internacional (Santa Cruz de La Palma, 5-7 de noviembre)',
                       'Libro De Lectura No. 1-[3], Volume 2', 'Eureka Math Grade 1 Learn Workbook #4 (Module 6)'):
            with self.subTest(titulo):
                self.assertIsNone(orden_sagas.del_titulo(titulo))

    def test_tomo_de_un_total(self):
        """Planeta titula «nº 10/40»: no se leía en ninguna de sus 945 fichas."""
        for titulo, esperado in {'Rin-ne nº 10/40 (Manga Shonen)': ('rin ne', 10), 'Eyeshield 21 nº 04/15': ('eyeshield 21', 4)}.items():
            with self.subTest(titulo):
                self.assertEqual(orden_sagas.del_titulo(titulo), esperado)
        for titulo in ('22/11/63', 'Ley 1/2025', 'Ley nº 1/2025', 'Ranma 1/2', 'Serie nº 9/3', 'Agenda nº 1/2/27'):
            with self.subTest(titulo):
                self.assertIsNone(orden_sagas.del_titulo(titulo))


class NumeroImpreso(unittest.TestCase):
    def test_el_titulo_da_el_numero_que_amazon_no_da(self):
        """«Naruto» y «Diario de Nikki» no tenían página de saga: Amazon las nombra sin número (02/01/2027)."""
        for titulo, nombre, numero in (('Los problemas de Emma (Emma 2)', 'Emma', 2), ('Naruto nº 03/72', 'Naruto', 3),
                                       ('The Defender (Dioses del juego, 2) (Novela)', 'Dioses del juego', 2)):
            self.assertEqual(orden_sagas.saga_corregida(titulo, {'nombre': nombre}), {'nombre': nombre, 'numero': numero})
        for titulo, nombre in (('My Hero Academia nº 01 (novela): 1 (Manga Shonen)', 'My Hero Academia'),
                               ('One Piece nº 02 (3 en 1)', 'One Piece'), ('La era de Drácula: 127', 'La era de Drácula'),
                               ('Casa de cielo (Ciudad Medialuna 2)', 'Otra serie'), ('Sin número', 'Sin número')):
            self.assertEqual(orden_sagas.saga_corregida(titulo, {'nombre': nombre}), {'nombre': nombre}, titulo)

    def test_el_numero_del_titulo_corrige_el_de_amazon_en_la_misma_serie(self):
        corrige = orden_sagas.saga_corregida
        self.assertEqual(corrige('Vinland Saga nº 29 (Manga Seinen)', {'nombre': 'Vinland Saga', 'numero': 28, 'total': 28}),
                         {'nombre': 'Vinland Saga', 'numero': 29})
        self.assertEqual(corrige('Autopsia (Doctora Kay Scarpetta 25) (Best Seller)', {'nombre': 'Doctora Kay Scarpetta', 'numero': 20, 'total': 29}),
                         {'nombre': 'Doctora Kay Scarpetta', 'numero': 25, 'total': 29})

    def test_otra_cuenta_u_otra_serie_deja_el_de_amazon(self):
        for titulo, nombre in (('La era de Drácula: 127', 'La era de Drácula'), ('Sudokus Nikoli Nivel 4', 'Sudokus Nikoli Nivel'),
                               ('No abras este libro hasta que cumplas 8 (Varios)', 'No abras este libro hasta que cumplas'),
                               ('Casa de cielo (Ciudad Medialuna 2)', 'Otra serie'), ('Sin número', 'Sin número')):
            saga = {'nombre': nombre, 'numero': 1, 'total': 3}
            self.assertEqual(orden_sagas.saga_corregida(titulo, saga), saga, titulo)

    def test_una_edicion_especial_no_es_otra_saga(self):
        """«Especial The Striker Dioses juego» eran tomos de «Dioses del juego» (Ana Huang, 02/01/2027)."""
        amazon = {'nombre': 'Especial The Striker Dioses juego', 'total': 2}
        libros = [{'titulo': 'Especial The Striker Dioses juego 1: Edición especial', 'autores': ['Ana Huang'], 'saga_amazon': {**amazon, 'numero': 1}},
                  {'titulo': 'The Defender (Dioses del juego, 2) (Novela)', 'autores': ['Ana Huang'], 'saga_amazon': {**amazon, 'numero': 2}},
                  {'titulo': 'Otra (Dioses del juego, 2)', 'autores': ['Otra'], 'saga_amazon': {**amazon, 'numero': 2}},
                  {'titulo': 'Special Ops 1', 'autores': ['Ana Huang'], 'saga_amazon': {'nombre': 'Dragon Ball Color', 'numero': 1}}]
        self.assertEqual(orden_sagas.corrige_numeros(libros), 3)
        self.assertEqual([x['saga_amazon'] for x in libros],
                         [{'nombre': 'Dioses del juego', 'numero': 1}, {'nombre': 'Dioses del juego', 'numero': 2},
                          {'nombre': 'Dioses del juego', 'numero': 2}, {'nombre': 'Dragon Ball Color', 'numero': 1}])
        self.assertEqual(orden_sagas.corrige_numeros(libros), 0)

    def test_un_genero_no_es_el_nombre_de_una_saga(self):
        """«Juvenil» y «Novela infantil…» salían como sagas (02/01/2027)."""
        for nombre in ('Juvenil', 'Novela infantil y juvenil'):
            self.assertTrue(orden_sagas.es_genero(orden_sagas.nombre_serie(nombre)), nombre)
        for nombre in ('La biblioteca de los muertos', 'Dioses del juego', 'Bernie Gunther'):
            self.assertFalse(orden_sagas.es_genero(orden_sagas.nombre_serie(nombre)), nombre)

    def test_la_coleccion_cozy_mystery_deja_paso_a_la_serie_del_autor(self):
        """Alma firma «Cozy Mystery» con autores distintos: el número es del tomo, la serie la dice otro título (02/01/2027)."""
        def libro(titulo, autor, **saga):
            return {'titulo': titulo, 'autores': [autor], 'saga_amazon': {'nombre': 'Cozy Mystery Juvenil', **saga}}
        libros = [libro('Asesinato en el huerto de pepinos (Misterios de Flavia de Luce 1)', 'Alan Bradley', numero=1, total=6),
                  libro('Secretos entre huesos', 'Alan Bradley', numero=5, total=6), libro('Suelto', 'Alan Bradley'),
                  libro('Cold Clay', 'Juneau Black', numero=2)]
        orden_sagas.corrige_numeros(libros)
        self.assertEqual([x['saga_amazon'] for x in libros],
                         [{'nombre': 'Misterios de Flavia de Luce', 'numero': 1}, {'nombre': 'Misterios de Flavia de Luce', 'numero': 5},
                          {'nombre': 'Cozy Mystery Juvenil'}, {'nombre': 'Cozy Mystery Juvenil', 'numero': 2}])
        self.assertIn(orden_sagas.nombre_serie('Cozy Mystery Juvenil'), orden_sagas.colecciones([{**libros[3], 'estado': 'publicado'}]))

    def test_una_coleccion_de_editorial_no_es_una_saga(self):
        def de(nombre):
            return orden_sagas.colecciones([{'titulo': 'T', 'autores': ['A'], 'estado': 'publicado', 'saga_amazon': {'nombre': nombre, 'numero': 1}}])
        for nombre in ('La Biblioteca Rosa', 'Para descubrir a los clásicos', 'Juvenil'):
            self.assertTrue(de(nombre), nombre)
        self.assertFalse(de('La biblioteca de los muertos'))

    def test_el_nombre_visible_pierde_la_coletilla_de_tienda_y_conserva_lo_demas(self):
        for nombre, visto in (('Re:Zero', 'Re:Zero'), ('La batalla del grial (II)', 'La batalla del grial'), ('Bernie Gunther', 'Bernie Gunther')):
            self.assertEqual(orden_sagas.nombre_visible(nombre), visto)

    def test_un_genero_solo_deja_paso_a_una_serie_probada(self):
        def tras(*titulos):
            libros = [{'titulo': t, 'autores': ['A'], 'saga_amazon': {'nombre': 'Juvenil', 'numero': i}} for i, t in enumerate(titulos, 1)]
            orden_sagas.corrige_numeros(libros)
            return [x['saga_amazon']['nombre'] for x in libros]
        # El título de la entrega no es la serie, ni repetido en dos ediciones.
        self.assertEqual(tras('La batalla del grial (II): 2 (Juvenil)', 'La batalla del grial (II) (Juvenil)'), ['Juvenil'] * 2)
        self.assertEqual(tras('Girls Channel. Amigas al rescate: Libro 4 (Juvenil)'), ['Juvenil'])
        # Lo es si la llevan dos números o si el título dice algo más.
        self.assertEqual(tras('Costa 1', 'Costa 2'), ['Costa'] * 2)
        # Y el libro suelto del mismo autor no la hereda.
        self.assertEqual(tras('El faro (Costa 1)', 'Un verano distinto'), ['Costa', 'Juvenil'])

    def test_la_coletilla_no_separa_el_nombre_de_su_clave(self):
        for nombre in ('EL REY DE INTERNET (3 VOLÚMENES)', 'AKIRA COLOR (NUEVO PVP)', 'En órbitas extrañas - Volúmenes'):
            self.assertEqual(orden_sagas.nombre_serie(nombre), orden_sagas.nombre_serie(orden_sagas.nombre_visible(nombre)), nombre)

    def test_sin_titulo_que_nombre_la_serie_se_queda_el_de_amazon(self):
        saga = {'nombre': 'Especial Navidad Bruma', 'numero': 1}
        libros = [{'titulo': 'Nieve', 'autores': ['A'], 'saga_amazon': dict(saga)}, {'titulo': 'Lluvia (Costa 2)', 'autores': ['A']}]
        self.assertEqual(orden_sagas.corrige_numeros(libros), 0)
        self.assertEqual(libros[0]['saga_amazon'], saga)


class Sagas(unittest.TestCase):
    def test_el_primero_sin_numero_entra_delante_y_el_orden_es_numerico(self):
        libros = [libro('Vigila (La casa 3)'), libro('La casa'), libro('El secreto (La casa 2)'), libro('Otra cosa'),
                  libro('Fuego 10'), libro('Fuego 2')]
        self.assertEqual(titulos(orden_sagas.sagas(libros, [], {})),
                         [[['La casa'], ['El secreto (La casa 2)'], ['Vigila (La casa 3)']], [['Fuego 2'], ['Fuego 10']]])

    def test_dos_ediciones_de_una_entrega_van_juntas_y_representa_la_primera_publicada(self):
        libros = [libro('La casa 1'), libro('El secreto (La casa 2)', fecha='2025-05-01', slug='bolsillo'),
                  libro('El secreto (La casa 2) (Best Seller)', fecha='2023-05-01', slug='tapa')]
        self.assertEqual([[x['slug'] for x in e] for e in orden_sagas.sagas(libros, [], {})[0]],
                         [['la-casa-1'], ['tapa', 'bolsillo']])

    def test_autores_distintos_una_sola_entrega_y_colectivos_no_son_saga(self):
        colectivo = sorted(orden_sagas.catalogo().COLLECTIVE_AUTHORS)[0]
        self.assertEqual(orden_sagas.sagas([libro('Fuego 1'), libro('Fuego 2', autor='Otra'), libro('Agua 4'),
                                            libro('Guía 1', autor=colectivo), libro('Guía 2', autor=colectivo)], [], {}), [])

    def test_manda_la_saga_del_texto_del_autor_y_luego_la_de_amazon(self):
        textos = {'autora': {'sagas': [{'nombre': 'Trilogía Norte', 'libros': ['Zarza', 'Abeto']}]}}
        libros = [libro('Abeto'), libro('Zarza'), libro('Cala', autor='B', saga_amazon={'nombre': 'Sur', 'numero': 2}),
                  libro('Duna', autor='B', saga_amazon={'nombre': 'Sur', 'numero': 1})]
        self.assertEqual(titulos(orden_sagas.sagas(libros, [{'nombre': 'Autora Uno', 'slug': 'autora'}], textos)),
                         [[['Zarza'], ['Abeto']], [['Duna'], ['Cala']]])


class RevisionDeSagas(unittest.TestCase):
    """Clases de fallo de la revisión de sagas del 25/12/2026 (.ci/sagas-revision-2026-12-25.md)."""

    def test_dos_ediciones_con_el_mismo_numero_son_una_entrega_aunque_el_titulo_cambie(self):
        libros = [libro('Rey de la ira (Pecados 1)'), libro('Rey de la gula (Pecados 6)', slug='gula'),
                  libro('Pecados 6. Rey de la gula. Edición especial', slug='gula-especial', fecha='2025-01-01')]
        self.assertEqual([[x['slug'] for x in e] for e in orden_sagas.sagas(libros, [], {})[0]],
                         [['rey-de-la-ira-(pecados-1)'], ['gula', 'gula-especial']])

    def test_el_numero_declarado_manda_sobre_la_posicion_en_la_lista_del_texto(self):
        # La lista del texto mete la novela corta entre el 2 y el 3: contar posiciones daba el 3 como 4.º.
        textos = {'autora': {'sagas': [{'nombre': 'La asistenta', 'libros': [
            'La asistenta', 'El secreto de la asistenta', 'La boda de la asistenta', 'La asistenta te vigila']}]}}
        libros = [libro('La asistenta te vigila (La asistenta 3)'), libro('La asistenta 4', slug='cuarto'),
                  libro('La boda de la asistenta'), libro('El secreto de la asistenta (La asistenta 2)'), libro('La asistenta')]
        self.assertEqual(titulos(orden_sagas.sagas(libros, [{'nombre': 'Autora Uno', 'slug': 'autora'}], textos)),
                         [[['La asistenta'], ['El secreto de la asistenta (La asistenta 2)'], ['La boda de la asistenta'],
                           ['La asistenta te vigila (La asistenta 3)'], ['La asistenta 4']]])

    def test_estuches_y_packs_no_son_entregas(self):
        libros = [libro('Divergente 1 - Divergente'), libro('Divergente 2 - Insurgente'),
                  libro('Divergente (estuche con: Divergente | Insurgente | Leal)', saga_amazon={'nombre': 'Divergente', 'numero': 1}),
                  libro('Pack Wistoria: volumen 1 y 2', autor='B'), libro('Wistoria 3', autor='B')]
        self.assertEqual(titulos(orden_sagas.sagas(libros, [], {})),
                         [[['Divergente 1 - Divergente'], ['Divergente 2 - Insurgente']]])

    def test_la_subserie_que_amazon_numera_como_la_serie_va_aparte(self):
        amazon = {'nombre': 'Magic Animals'}
        libros = [libro('Magic Animals 1. El amuleto', saga_amazon={**amazon, 'numero': 1}),
                  libro('Magic Animals 2. Las ranas', saga_amazon={**amazon, 'numero': 2}),
                  libro('Magic Animals. Misiones especiales 1. Volcanes', saga_amazon={**amazon, 'numero': 1}),
                  libro('Magic Animals. Misiones especiales 2. El templo', saga_amazon={**amazon, 'numero': 2}),
                  libro('Criaturas imposibles: Gran fenómeno: 1', autor='B', saga_amazon={'nombre': 'Criaturas imposibles', 'numero': 1}),
                  libro('Criaturas imposibles 2', autor='B', saga_amazon={'nombre': 'Criaturas imposibles', 'numero': 2})]
        self.assertEqual(titulos(orden_sagas.sagas(libros, [], {})), [
            [['Magic Animals 1. El amuleto'], ['Magic Animals 2. Las ranas']],
            [['Magic Animals. Misiones especiales 1. Volcanes'], ['Magic Animals. Misiones especiales 2. El templo']],
            [['Criaturas imposibles: Gran fenómeno: 1'], ['Criaturas imposibles 2']]])


class NombreDeAmazon(unittest.TestCase):
    def test_no_grita_y_lleva_el_articulo_delante(self):
        for amazon, textos, visto in (
                ('HARRY POTTER', ['Harry Potter y el cáliz de fuego'], 'Harry Potter'),
                ('LA BENDICION DEL OFICIAL', ['Vuelve La bendición del oficial, la serie.'], 'La bendición del oficial'),
                ('CHICOS DE TOMMEN, LOS', [], 'Los chicos de tommen'),
                ('CHICOS DE TOMMEN, LOS', ['Llega al colegio Tommen en enero.'], 'Los chicos de Tommen'),
                ('TRILOGÍA DE LA FAMILIA COLE', ['Conoce a la familia de Ethan Cole.'], 'Trilogía de la familia Cole'),
                ('SERIE OUTLANDER', [], 'Outlander'), ('OBRA PERIODÍSTICA', [], 'Obra periodística'),
                ('DUNAS', ['Dunas 2'], 'Dunas'), ('GOAT', [], 'GOAT'),
                ('Chica Lobo, La/Wolf Girl', [], 'La Chica Lobo/Wolf Girl'),
                ('Perla, la súper perrita', [], 'Perla, la súper perrita'),
                ('Vuelo Y Gloria', [], 'Vuelo y Gloria'),
                ('Los Diarios de la Boticaria', [], 'Los Diarios de la Boticaria')):
            self.assertEqual(orden_sagas.nombre_saga(amazon, textos), visto)

    def test_lee_la_sinopsis_del_libro_y_su_firma(self):
        libro = {'titulo': 'Uno', 'autores': ['Romano Guardini'], 'sinopsis_completa': 'Vuelve la familia de Ethan Cole.'}
        self.assertEqual(orden_sagas.nombre_saga('LA FAMILIA COLE', orden_sagas.textos_de(libro)), 'La familia Cole')
        self.assertEqual(orden_sagas.nombre_saga('ROMANO GUARDINI', orden_sagas.textos_de(libro)), 'Romano Guardini')

    def test_toma_las_tildes_del_titulo_aunque_lo_grite(self):
        """28/12: pedagogia-del-oprimido-1-biblioteca-clasica-siglo-xxi-9788432320781 salió con «Biblioteca clasica de
        siglo veintiuno» y check-copy-tildes.py tumbó content-index-check en main."""
        libro = {'titulo': 'Pedagogía del oprimido: 1 (BIBLIOTECA CLÁSICA SIGLO XXI)', 'autores': ['Paulo Freire'],
                 'sinopsis_completa': 'Es «la pedagogía del oprimido».'}
        self.assertEqual(orden_sagas.nombre_saga('BIBLIOTECA CLASICA DE SIGLO VEINTIUNO', orden_sagas.textos_de(libro)),
                         'Biblioteca clásica de siglo veintiuno')
        self.assertEqual(orden_sagas.nombre_saga('LA BENDICION DEL OFICIAL', ['LA BENDICIÓN DEL OFICIAL']),
                         'La bendición del oficial')


class Colecciones(unittest.TestCase):
    """«Te receto un gato» no es el libro 1 de la saga «Planeta Internacional»: es la colección de su editorial."""

    @staticmethod
    def libro(i, serie, numero, autor, editorial='Sello Uno', titulo=''):
        return {'id': i, 'slug': i, 'titulo': titulo or 'Título ' + i, 'autores': [autor], 'estado': 'publicado', 'editorial': editorial,
                'fecha_publicacion': '2025-01-01', 'saga_amazon': {'nombre': serie, 'numero': numero}}

    def test_se_reconocen_por_el_sello_o_por_firmas_sin_relacion(self):
        libros = [self.libro('a', 'Planeta Internacional', 1, 'Ana', 'Editorial Planeta'), self.libro('u', 'Trilogía del Umbral', 1, 'Ana', 'Umbral'),
                  *(self.libro('b' + x, 'Andanzas', n, x) for n, x in enumerate('CDEF', 1)),
                  *(self.libro('m' + x, 'Millennium', n, x) for n, x in enumerate('GHI', 1))]
        self.assertEqual(orden_sagas.colecciones(libros), {'planeta internacional', 'andanzas'})

    def test_una_coleccion_no_hace_saga_pero_el_titulo_si(self):
        gatos = [self.libro('g1', 'Planeta Internacional', 1, 'Syou', 'Editorial Planeta'), self.libro('g2', 'Planeta Internacional', 2, 'Syou', 'Editorial Planeta')]
        dichos = [self.libro('d1', 'Planeta Internacional', 7, 'Leo', 'Editorial Planeta', 'Uno (Dunas 1)'),
                  self.libro('d2', 'Planeta Internacional', 9, 'Leo', 'Editorial Planeta', 'Dos (Dunas 2)')]
        listas = orden_sagas.sagas(gatos + dichos, [{'nombre': 'Syou', 'slug': 'syou'}, {'nombre': 'Leo', 'slug': 'leo'}], {})
        self.assertEqual([[[x['id'] for x in e] for e in lista] for lista in listas], [[['d1'], ['d2']]])

    def test_saga_a_secas_es_un_pack_y_el_comic_saga_no(self):
        self.assertTrue(orden_sagas.es_pack('Saga La Catedral del Mar (Best Seller | Ficción)'))
        for titulo in ('Saga nº 01: 1 (Ciencia ficción)', 'Saga Integral nº 04', 'Saga', 'La saga de los Cano'):
            self.assertFalse(orden_sagas.es_pack(titulo), titulo)


def de(titulo, nombre, numero, **extra):
    return libro(titulo, saga_amazon={'nombre': nombre, 'numero': numero}, **extra)


class UnaSagaConVariosNombres(unittest.TestCase):
    """01/01/2027: la misma saga salía partida en dos porque Amazon escribe su nombre de varias formas."""
    def sagas(self, libros, textos=None):
        return {nombre: [(n, e[0]['titulo']) for n, e in lista] for nombre, lista in
                orden_sagas.con_nombre(libros, [{'nombre': 'Autora Uno', 'slug': 'autora-uno'}],
                                       {'autora-uno': {'sagas': textos}} if textos else {})}

    def test_el_tratamiento_no_hace_otra_saga(self):
        sagas = self.sagas([de('Post mortem', 'Kay Scarpetta', 1), de('El cuerpo del delito', 'Doctora Kay Scarpetta', 2),
                            de('La jota de corazones', 'Kay Scarpetta', 3), de('Cruel y extraño', 'Doctora Kay Scarpetta', 4)])
        self.assertEqual([[n for n, _ in x] for x in sagas.values()], [[1, 2, 3, 4]])

    def test_dos_ediciones_del_mismo_libro_no_cuentan_dos_veces(self):
        sagas = self.sagas([de('La mujer que arañaba las paredes', 'Departamento Q', 1), de('Los chicos que cayeron en la trampa', 'Departamento Q', 2),
                            de('La víctima 2117', 'Departamento Q', 8),
                            de('La víctima 2117. Un caso que sigue abierto', 'Los casos del Departamento Q', 8),
                            de('Los chicos que cayeron en la trampa', 'Los casos del Departamento Q', 2, slug='otra'),
                            de('Sal', 'Los casos del Departamento Q', 9)])
        self.assertEqual([[n for n, _ in x] for x in sagas.values()], [[1, 2, 8, 9]])

    def test_la_serie_de_otro_autor_no_se_cree(self):
        sagas = self.sagas([de(f'{t} (Los héroes del Olimpo {n})', 'Mile High', n) for n, t in
                            enumerate(('El héroe perdido', 'El hijo de Neptuno', 'La marca de Atenea'), 1)])
        self.assertEqual(list(sagas), ['Los héroes del Olimpo'])

    def test_otra_serie_con_los_mismos_numeros_sigue_aparte(self):
        sagas = self.sagas([de(f'Kakegurui {n}', 'Kakegurui', n) for n in (1, 2, 3)]
                           + [de(f'Kakegurui Twin {n}', 'Kakegurui Twin', n) for n in (1, 2, 3)])
        self.assertEqual(len(sagas), 2)

    def test_el_numero_de_una_coleccion_no_entra(self):
        sagas = self.sagas([de('Ojos de agua', 'Leo Caldas', 1), de('La playa de los ahogados', 'Leo Caldas', 2),
                            de('El último barco', 'Inspector Leo Caldas', 547)])
        self.assertNotIn(547, [n for x in sagas.values() for n, _ in x])


class SagasDeLaFichaDeAutor(unittest.TestCase):
    def test_la_misma_saga_con_otro_nombre_sale_una_vez(self):
        b = orden_sagas.catalogo()
        libros = [{'id': str(i), 'titulo': t} for i, t in enumerate(('La casa de los espíritus', 'Hija de la fortuna', 'Retrato en sepia'))]
        filas = [('Familia del Valle', [(x, f'Libro {n}') for n, x in enumerate(libros, 1)])]
        texto = {'sagas': [{'nombre': 'De la familia del Valle', 'libros': [x['titulo'] for x in libros] + ['Violeta']}]}
        salen = b.author_saga_rows({'nombre': 'Isabel Allende'}, texto, {b.edition_key(x['titulo']): x for x in libros}, filas)
        self.assertEqual([(nombre, len(fila)) for nombre, fila, _ in salen], [('Familia del Valle', 4)])


class PieDeLaFicha(unittest.TestCase):
    def test_siguiente_sigue_la_saga_y_la_otra_edicion_comparte_vecinos(self):
        ranked = ['/l/a/', '/l/casa/', '/l/m/', '/l/secreto/', '/l/secreto-bolsillo/', '/l/vigila/', '/l/z/']
        sagas = [[['/l/casa/'], ['/l/secreto/', '/l/secreto-bolsillo/'], ['/l/sin-pagina/'], ['/l/vigila/']]]
        salida, repetidas = orden.con_sagas(ranked, sagas)
        self.assertEqual(salida, ['/l/a/', '/l/casa/', '/l/secreto/', '/l/secreto-bolsillo/', '/l/vigila/', '/l/m/', '/l/z/'])
        datos = {'families': [{'prefix': '/l/', 'hub': {'href': '/l/', 'label': 'L'}, 'repetidas': repetidas,
                               'items': [[h, h] for h in salida]}]}
        vecinos = {}
        for texto in orden.render_parts(datos).values():
            vecinos.update(json.loads(texto[len(orden.PART_PREFIX):-len(orden.SUFFIX)])['e'])
        pares = {h: (v[2], v[4]) for h, v in vecinos.items()}
        self.assertEqual(pares['/l/casa/'], ('/l/a/', '/l/secreto/'))
        self.assertEqual(pares['/l/secreto/'], ('/l/casa/', '/l/vigila/'))
        self.assertEqual(pares['/l/secreto-bolsillo/'], pares['/l/secreto/'])
        self.assertEqual(pares['/l/vigila/'], ('/l/secreto/', '/l/m/'))
        self.assertEqual(pares['/l/m/'], ('/l/vigila/', '/l/z/'))
        self.assertEqual(set(pares), set(ranked))


if __name__ == '__main__':
    unittest.main()
