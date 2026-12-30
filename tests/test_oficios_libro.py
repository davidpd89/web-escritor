"""Traductores, ilustradores y voces: quién es una persona, qué formas son el mismo nombre y cuántas obras cuentan."""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import oficios_libro as of  # noqa: E402


def libro(n, autor='Neal Asher', **k):
    return {'id': f'l{n}', 'titulo': f'Obra {n}', 'autores': [autor], **k}


def personas(libros, oficio='traductores'):
    return of.personas(libros, oficio, lambda b: b['titulo'])


class OficiosLibro(unittest.TestCase):
    def test_empresas_formulas_y_voces_de_maquina_no_tienen_pagina(self):
        for n in ('Daruma Serveis Lingüistics S.L.', 'DK', 'Varios narradores', 'AI Voice Mario', 'Simón (Voz de IA)', 'Equipo Editorial', 'Lyona', 'Bruño'):
            self.assertFalse(of.es_persona(n), n)
        for n in ('Gemma Rovira Ortega', 'Leire García-Pascual Cuartango', 'Tōru Naomura', 'Laia Flórez', 'Isabel-Clara Lorda Vidal'):
            self.assertTrue(of.es_persona(n), n)

    def test_diez_ediciones_de_una_obra_son_una_traduccion(self):
        misma = [{**libro(1), 'id': f'e{i}', 'traductores': ['Ana Ruiz']} for i in range(10)]
        self.assertEqual(personas(misma), [])
        self.assertEqual(personas(misma + [libro(2, traductores=['Ana Ruiz']), libro(3, traductores=['Ana Ruiz'])])[0]['obras'], 3)

    def test_el_nombre_corto_se_une_al_largo_solo_si_no_hay_duda(self):
        base = [libro(i, traductores=['Cristina Macía Orio']) for i in range(3)]
        unida = personas(base + [libro(9, traductores=['CRISTINA MACIA'])])
        self.assertEqual([(p['nombre'], p['obras']) for p in unida], [('Cristina Macía Orio', 4)])
        self.assertEqual(of.enlaces(unida)['traductores', 'CRISTINA MACIA'], '/recomendaciones/traductores/cristina-macia-orio/')
        otra = personas(base + [libro(9, autor='Otra Persona', traductores=['Cristina Macía'])])
        self.assertEqual(otra[0]['obras'], 3)

    def test_un_nombre_poco_corriente_es_la_misma_persona_y_uno_corriente_no(self):
        """«Kirsti Baggethun» y «Kirsti Baggethun Kristensen» tenían dos páginas; «Ana Sánchez» pueden ser varias personas (30/12)."""
        nombres, apellidos = ('Ana', 'Luis', 'Eva', 'Juan', 'Rosa'), ('Sánchez', 'Gil', 'Ruiz', 'Mora', 'Sanz', 'Vega')
        relleno = [libro(f'r{n}{a}{b}', autor=f'{n} {a} {b}') for n in nombres for a in apellidos for b in apellidos if a != b]
        for corto, largo, paginas in (('Kirsti Baggethun', 'Kirsti Baggethun Kristensen', 1), ('Ana Sánchez', 'Ana Sánchez Ibarra', 2)):
            libros = [libro(i, autor=f'Autora{i} Una', traductores=[corto]) for i in 'abc'] + [libro(i, autor=f'Autora{i} Otra', traductores=[largo]) for i in 'def']
            self.assertEqual(len(personas(relleno + libros)), paginas, corto)

    def test_dos_personas_en_un_mismo_nombre_se_separan(self):
        self.assertEqual(of.nombres_de({'traductores': ['Bente Teigen y Mónica Sainz', 'José Ortega y Gasset', 'Fabio Ferreras;María Pagés;']}, 'traductores'),
                         ['Bente Teigen', 'Mónica Sainz', 'José Ortega y Gasset', 'Fabio Ferreras', 'María Pagés'])

    def test_quien_firma_el_libro_no_cuenta_como_su_ilustrador(self):
        self.assertEqual(personas([libro(i, autor='Albert Uderzo', ilustradores=['Albert Uderzo']) for i in range(4)], 'ilustradores'), [])

    def test_la_i_catalana_entre_apellidos_no_hace_otra_persona(self):
        libros = [libro(i, traductores=['Albert Vitó Godina' if i % 2 else 'Albert Vitó i Godina']) for i in range(4)]
        self.assertEqual([(p['slug'], p['obras']) for p in personas(libros)], [('albert-vito-godina', 4)])

    def test_el_actor_sale_con_su_personaje(self):
        import extras_amazon
        pieza = {'id': 'F1', 'titulo': 'Reina Roja', 'anio': 2024, 'tipo': 'Serie', 'reparto': ['Vicky Luengo', 'Hovik Keuchkerian'],
                 'papeles': {'Vicky Luengo': 'Antonia Scott'}}
        self.assertIn('Vicky Luengo (Antonia Scott) y Hovik Keuchkerian', extras_amazon.lista_piezas([pieza], 'x-21', '2026-12-27'))


class ObrasDeOficio(unittest.TestCase):
    """La página de quien traduce, ilustra o narra cuenta obras, no ediciones: Gemma Rovira salía con 51 y citaba dos veces
    «Harry Potter y el misterio del príncipe» (29/12)."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('builder_oficios', Path(__file__).resolve().parents[1] / 'scripts/build-reading-catalogue.py')
        cls.b = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.b)

    def claves(self, *titulos):
        return len({self.b.clave_de_oficio(libro(1, titulo=t)) for t in titulos})

    def test_las_ediciones_de_una_obra_cuentan_una_vez(self):
        orden = 'Harry Potter y la Orden del Fénix'
        self.assertEqual(self.claves(
            orden, orden + ' – Gryffindor (Harry Potter [edición del 20º aniversario] 5)',
            orden + ' – Ravenclaw (Harry Potter (edición del 20º aniversario) 5)',
            orden + ' (Harry Potter [edición con la portada ilustrada por Jonny Duddle] 5) (edición con marcapáginas de regalo)'), 1)
        self.assertEqual(self.claves('Reckless (Saga Powerless 2): Secretos. Traición', 'Reckless (edición especial Pae & Kai) (Saga Powerless 2)'), 1)

    def test_tomos_estuches_y_adaptaciones_son_otra_obra(self):
        for a, b in (('Derecho Constitucional Español (II): Participación', 'Derecho Constitucional Español (III). Los derechos'),
                     ('El puño del cielo azul (Souten no Ken) nº 05/14: 5', 'El puño del cielo azul (Souten no Ken) nº 04/14: 4'),
                     ('Historia Monetaria (La Moneda Macuquina) Tomo III', 'Historia Monetaria (La Moneda Macuquina) Tomo IV'),
                     ('Dune (Las crónicas de Dune 1)', 'Dune (estuche con: Dune | El mesías de Dune)'),
                     ('La Pirámide Roja (Los Kane 1)', 'La Pirámide Roja (Los Kane [cómic] 1): Novela gráfica'),
                     ('Gruñón - Gruñón', 'Gruñón - Gruñón recién exprimido')):
            self.assertEqual(self.claves(a, b), 2, a)

    def test_dos_autores_con_el_mismo_titulo_son_dos_obras(self):
        libros = [libro(1, titulo='Poesía completa', autores=['Ana Ruiz']), libro(2, titulo='Poesía completa', autores=['Luis Gil'])]
        self.assertEqual(len(self.b.obras_de_oficio(libros)), 2)

    def test_la_obra_va_en_el_puesto_de_su_edicion_mas_vendida(self):
        orden = 'Harry Potter y la Orden del Fénix'
        libros = [libro(1, titulo=orden + ' – Gryffindor (HP 5)'), libro(2, titulo='Dos'), libro(3, titulo=orden + ' – Ravenclaw (HP 5)')]
        with patch.object(self.b, 'best_selling', side_effect=lambda bs: bs[0]):
            self.assertEqual([b['id'] for b in self.b.obras_de_oficio(libros)], [libros[0]['id'], libros[1]['id']])

    def test_quien_tiene_pagina_la_conserva_aunque_cuente_menos(self):
        libros = [libro(i, titulo=t, traductores=['Ana Ruiz']) for i, t in enumerate(('Uno (A): x', 'Uno (A): y', 'Dos'))]
        salida = of.personas(libros, 'traductores', lambda b: b['titulo'], lambda ls: len(self.b.obras_de_oficio(ls)))
        self.assertEqual([p['obras'] for p in salida], [2])


if __name__ == '__main__':
    unittest.main()
