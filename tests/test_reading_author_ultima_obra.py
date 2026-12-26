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
    return {'id': titulo, 'slug': 's-' + fecha, 'titulo': titulo, 'fecha_publicacion': fecha, 'editorial': editorial}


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

    def test_sin_bibliografia_o_con_obra_nueva_queda_como_estaba(self):
        for own in (None, {}, OWN):
            self.assertIn('Última publicación:</span>', self.ver(libro('Suelta', '2026-09-03'), own=own))
        self.assertIn('Última publicación:</span>', self.ver(libro('Desconocida', '2026-09-03')))

    def test_obras_del_mismo_anio_en_el_orden_de_su_saga(self):
        self.assertEqual([w['titulo'] for w in m.obras_en_orden(OWN)], ['Vieja', 'Uno', 'Dos', 'Suelta'])


if __name__ == '__main__':
    unittest.main()
