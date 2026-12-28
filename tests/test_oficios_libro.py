"""Traductores, ilustradores y voces: quién es una persona, qué formas son el mismo nombre y cuántas obras cuentan."""
import sys
import unittest
from pathlib import Path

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


if __name__ == '__main__':
    unittest.main()
