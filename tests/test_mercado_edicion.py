"""Que Amazon.es venda una edición no quiere decir que se publique en España (Murakami anunciaba la de Planeta Mexicana como
su «próximo libro en España», 01/01/2027)."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import mercado_edicion as me  # noqa: E402

spec = importlib.util.spec_from_file_location('catalogo_mercado', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

ES, MX, EEUU = '9788411234567', '9786073912345', '9781234567897'


def libro(titulo, fecha, isbn=ES, editorial='Sello'):
    return {'id': isbn + titulo, 'slug': 's-' + fecha, 'titulo': titulo, 'fecha_publicacion': fecha, 'editorial': editorial, 'isbn13': isbn, 'autores': ['Ana']}


class Pais(unittest.TestCase):
    def test_por_el_prefijo_del_isbn(self):
        for isbn, pais in ((ES, 'España'), ('9791387654321', 'España'), (MX, 'México'), ('9789501234567', 'Argentina'), ('978-84-1123-456-7', 'España')):
            self.assertEqual(me.pais({'isbn13': isbn}), pais, isbn)

    def test_sin_dato_no_se_afirma_nada(self):
        for libro_ in ({}, {'isbn13': None}, {'isbn13': EEUU, 'editorial': 'Lulu.com'}):
            self.assertEqual((me.pais(libro_), me.en_espana(libro_), me.extranjera(libro_)), ('', False, ''))

    def test_lo_que_se_distribuye_aqui_con_isbn_de_fuera(self):
        self.assertTrue(me.en_espana({'isbn13': '9789992012345', 'editorial': 'Trotalibros'}))
        self.assertTrue(me.en_espana({'isbn13': '9781805312345', 'editorial': 'Ediciones Usborne'}))

    def test_la_razon_social_mexicana_manda_sobre_un_isbn_que_no_decide(self):
        self.assertEqual(me.extranjera({'isbn13': ES, 'editorial': 'Editorial Planeta Mexicana, S.A. de C.V.'}), 'México')


class FichaDeAutor(unittest.TestCase):
    def faq(self, *libros):
        return dict(m.author_faq({'nombre': 'Ana'}, sorted(libros, key=lambda b: b['fecha_publicacion'], reverse=True), [], '2027-01-01'))

    def test_el_proximo_de_mexico_no_sale_en_espana(self):
        r = self.faq(libro('Nuevo', '2027-02-01', MX))['¿Qué libros de Ana se publican próximamente?']
        self.assertTrue(r.startswith('Su próximo libro (edición de México) es «Nuevo»'), r)
        self.assertNotIn('España', r)

    def test_antes_la_edicion_de_espana_aunque_salga_despues(self):
        libros = libro('Fuera', '2027-02-01', MX), libro('Aqui', '2027-03-01')
        self.assertIn('en España es «Aqui»', self.faq(*libros)['¿Qué libros de Ana se publican próximamente?'])
        self.assertIn('>Aqui</a>', m.release_milestones(list(libros), '2027-01-01'))

    def test_con_la_duda_no_se_nombra_el_pais(self):
        r = self.faq(libro('Nuevo', '2027-02-01', EEUU))['¿Qué libros de Ana se publican próximamente?']
        self.assertTrue(r.startswith('Su próximo libro es «Nuevo»'), r)

    def test_el_ultimo_en_espana_es_el_de_espana(self):
        r = self.faq(libro('Viejo', '2020-01-01'), libro('Fuera', '2026-01-01', MX))['¿Cuál es el último libro de Ana publicado en España?']
        self.assertIn('la edición española más reciente es «Viejo»', r)
        self.assertIn('Después ha salido «Fuera», en edición de México.', r)

    def test_sin_edicion_espanola_la_pregunta_no_dice_espana(self):
        r = self.faq(libro('Fuera', '2026-01-01', MX))
        self.assertNotIn('¿Cuál es el último libro de Ana publicado en España?', r)
        self.assertIn('(edición de México)', r['¿Cuál es el último libro de Ana?'])

    def test_la_cabecera_dice_el_pais(self):
        self.assertIn('edición de México</span>', m.release_milestones([libro('Fuera', '2026-01-01', MX)], '2027-01-01'))
        self.assertNotIn('edición de', m.release_milestones([libro('Aqui', '2026-01-01')], '2027-01-01'))


if __name__ == '__main__':
    unittest.main()
