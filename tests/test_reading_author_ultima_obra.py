"""«Última publicación» de la ficha de autor es la última obra, no la última reedición; y las obras de un mismo año van
en el orden de su saga. Origen (26/12/2026): Dani Francis salía con el bolsillo de «Élite plateada» teniendo «Paloma caída»,
y Mercedes Ron con «Ébano» (Enfrentados 2) antes que «Marfil» (Enfrentados 1)."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_catalogue_ultima_obra', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def libro(titulo, fecha, editorial='Sello'):
    return {'id': titulo, 'slug': 's-' + fecha, 'titulo': titulo, 'fecha_publicacion': fecha, 'editorial': editorial, 'isbn13': '9788412345674'}


OWN = {'obras': [{'titulo': 'Dos', 'anio': 2025, 'saga': 'S'}, {'titulo': 'Uno', 'anio': 2025, 'saga': 'S'},
                 {'titulo': 'Suelta', 'anio': 2026}, {'titulo': 'Vieja', 'anio': 2001}],
       'sagas': [{'nombre': 'S', 'libros': ['Uno', 'Dos']}]}


class UltimaObra(unittest.TestCase):
    def ver(self, *libros, own=OWN):
        return m.release_milestones(list(libros), '2026-12-26', own)

    def test_el_bolsillo_no_tapa_la_novela_nueva(self):
        html = self.ver(libro('Uno', '2026-09-03', 'Tubolsillo'), libro('Suelta', '2026-06-11'))
        self.assertIn('Última publicación:</span> <a href="/recomendaciones/libros/s-2026-06-11/">Suelta', html)

    def test_la_pregunta_frecuente_dice_lo_mismo_que_la_cabecera(self):
        libros = [libro('Uno', '2026-09-03', 'Tubolsillo'), libro('Suelta', '2026-06-11')]
        faq = dict(m.author_faq({'nombre': 'Ana'}, libros, [], '2026-12-26', OWN))
        respuesta = faq['¿Cuál es el último libro de Ana publicado en España?']
        self.assertTrue(respuesta.startswith('Su obra más reciente en este catálogo es «Suelta», publicada el 11 de junio de 2026. '), respuesta)

    def test_un_tomo_anterior_de_la_saga_es_reedicion(self):
        self.assertIn('>Dos</a>', self.ver(libro('Uno', '2026-09-03'), libro('Dos', '2026-06-11')))

    def test_si_no_hay_obra_mas_nueva_se_dice_que_es_una_edicion(self):
        self.assertIn('Última edición:</span>', self.ver(libro('Vieja', '2026-09-03')))
        # La otra también es una reedición: no se cambia una por otra.
        html = self.ver(libro('Vieja', '2026-09-03'), libro('Uno', '2026-06-11', 'Booket'))
        self.assertIn('Última edición:</span>', html)
        self.assertIn('>Vieja</a>', html)

    def test_casa_el_titulo_de_amazon_con_la_saga_alrededor(self):
        own = {'obras': [{'titulo': 'Rey de la ira', 'anio': 2022, 'saga': 'Pecados'}, {'titulo': 'Rey de la gula', 'anio': 2026, 'saga': 'Pecados'}],
               'sagas': [{'nombre': 'Pecados', 'libros': ['Rey de la ira', 'Rey de la gula']}]}
        html = self.ver(libro('Rey de la IRA: 1 (Pecados)', '2026-12-03'), libro('Pecados 6. Rey de la gula. Edición Especial', '2026-10-07'), own=own)
        self.assertIn('Última publicación:</span> <a href="/recomendaciones/libros/s-2026-10-07/">', html)
        # Un tomo nuevo de una serie es una publicación nueva, no otra edición (manga, 26/12).
        for saga in ({}, {'saga': 'Honey Lemon Soda'}):
            serie = {'obras': [{'titulo': 'Honey Lemon Soda', 'anio': 2016, **saga}]}
            self.assertIn('Última publicación:</span>', self.ver(libro('Honey lemon soda 4 (Shôjo)', '2026-11-19'), own=serie))
        # Una obra de una sola palabra no se busca dentro de otro título.
        self.assertNotEqual(m.obra_del_libro('La sombra de Eva', {'eva': 'eva'}), 'eva')

    def test_sin_bibliografia_o_con_obra_nueva_queda_como_estaba(self):
        for own in (None, {}, OWN):
            self.assertIn('Última publicación:</span>', self.ver(libro('Suelta', '2026-09-03'), own=own))
        self.assertIn('Última publicación:</span>', self.ver(libro('Desconocida', '2026-09-03')))

    def test_la_ultima_se_dice_en_su_edicion_de_espana(self):
        """02/01: Isabel Allende salía con la edición de México teniendo la española, tres semanas anterior."""
        mexicana = {**libro('Suelta', '2026-11-30', 'Planeta México'), 'isbn13': '9786073912345'}
        self.assertTrue(m.extranjera(mexicana))
        for own in (None, OWN):
            self.assertIn('/libros/s-2026-11-04/', self.ver(mexicana, libro('Suelta', '2026-11-04'), own=own))
        # Si no hay edición de aquí, se enseña la de fuera y se dice de dónde es.
        self.assertIn('edición de México', self.ver(mexicana, libro('Vieja', '2026-11-04')))

    def test_obras_del_mismo_anio_en_el_orden_de_su_saga(self):
        self.assertEqual([w['titulo'] for w in m.obras_en_orden(OWN)], ['Vieja', 'Uno', 'Dos', 'Suelta'])


class LoQueViene(unittest.TestCase):
    """28/12: Stephen King anunciaba «Próximo: Misery», una reedición de 1987, como si fuera libro nuevo."""
    def ver(self, *libros):
        return m.release_milestones(list(libros), '2026-12-26')

    def test_una_reedicion_se_dice(self):
        html = self.ver(libro('Misery', '2010-01-01'), libro('Misery', '2027-04-08'))
        self.assertIn('Próxima reedición:</span> <a href="/recomendaciones/libros/s-2027-04-08/">Misery', html)

    def test_el_libro_nuevo_va_antes_que_la_reedicion(self):
        html = self.ver(libro('Misery', '2010-01-01'), libro('Misery', '2027-02-08'), libro('Inédita', '2027-05-01'))
        self.assertIn('Próximo libro:</span> <a href="/recomendaciones/libros/s-2027-05-01/">Inédita', html)
        self.assertNotIn('s-2027-02-08', html)

    def test_las_preguntas_dicen_lo_mismo(self):
        faq = dict(m.author_faq({'nombre': 'Ana'}, [libro('Misery', '2010-01-01'), libro('Misery', '2027-04-08')], [], '2026-12-26'))
        self.assertTrue(faq['¿Hay nuevas ediciones de Ana?'].startswith('La próxima reedición en España es «Misery»'))


if __name__ == '__main__':
    unittest.main()
