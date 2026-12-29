"""Dos ediciones de la misma obra: queda una ficha y la otra pasa a borrador (20/12/2026).

Al limpiar títulos, dos ediciones publicadas acababan con el mismo título y autores; el contrato («obra duplicada»)
apartaba la versión nueva de ambas cada noche (17 libros en la cuarentena) y la web seguía con el título sucio.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_quarantine as q  # noqa: E402


def libro(id_, isbn, titulo='Cumbres borrascosas', autores=('Emily Brontë',), precios=1, **k):
    base = {'id': id_, 'titulo': titulo, 'autores': list(autores), 'isbn13': isbn, 'estado': 'publicado',
            'formatos_compra': [{'precio_centimos': 990, 'precio_referencia_centimos': 1090} for _ in range(precios)]}
    base.update(k)
    return base


class ReunirEdiciones(unittest.TestCase):
    def test_caso_real_queda_la_edicion_espanola(self):
        # Cuarentena del 20/12: isbn-9791399060812 «igual que» isbn-9788491055280.
        libros = [libro('isbn-9791399060812', '9791399060812', precios=3),
                  libro('isbn-9788491055280', '9788491055280', titulo='CUMBRES BORRASCOSAS ')]
        self.assertEqual(q.repair_reunir_ediciones(libros, ROOT, '2026-12-20'), 1)
        self.assertEqual(libros[1]['estado'], 'publicado')
        self.assertEqual(libros[0]['estado'], 'borrador')
        self.assertEqual(libros[0]['fecha_actualizacion'], '2026-12-20')
        self.assertNotIn('precio_centimos', libros[0]['formatos_compra'][0])
        # Idempotente: la carga siguiente no toca nada.
        self.assertEqual(q.repair_reunir_ediciones(libros, ROOT, '2026-12-21'), 0)

    def test_sin_edicion_espanola_queda_la_de_mas_precios(self):
        libros = [libro('isbn-a', '9781111111111', precios=1), libro('isbn-b', '9782222222222', precios=2)]
        q.repair_reunir_ediciones(libros, ROOT, 'x')
        self.assertEqual([b['estado'] for b in libros], ['borrador', 'publicado'])

    def test_obras_distintas_no_se_tocan(self):
        libros = [libro('isbn-a', '9788400000001'), libro('isbn-b', '9788400000002', autores=('Otra autora',)),
                  libro('isbn-c', '9788400000003', titulo='Cumbres borrascosas 2'),
                  libro('isbn-d', '9788400000004', estado='borrador')]
        self.assertEqual(q.repair_reunir_ediciones(libros, ROOT, 'x'), 0)

    def test_la_misma_persona_con_otra_grafia_es_la_misma_obra(self):
        # 29/12: con «Drácula» de «Bram Stoker» publicado, el de «Bram Stocker» no se podía corregir y seguía aparte.
        libros = [libro('isbn-a', '9791399090185', titulo='Drácula', autores=('Bram Stocker',), precios=3),
                  libro('isbn-b', '9788408326816', titulo='Drácula', autores=('Bram Stoker',))]
        self.assertEqual(q.repair_reunir_ediciones(libros, ROOT, 'x'), 1)
        self.assertEqual([b['estado'] for b in libros], ['borrador', 'publicado'])

    def test_la_copia_apartada_del_mismo_libro_no_cuenta_como_otra_edicion(self):
        # apply() pasa catálogo + apartados: el mismo id dos veces es un libro, no dos ediciones.
        libros = [libro('isbn-a', '9788400000001'), libro('isbn-a', '9788400000001')]
        self.assertEqual(q.repair_reunir_ediciones(libros, ROOT, 'x'), 0)

    def test_va_la_ultima_de_las_reparaciones(self):
        self.assertIs(q.REPAIRS[-1], q.repair_reunir_ediciones)

    def test_el_contrato_admite_la_edicion_en_borrador(self):
        datos = {'libros': [libro('isbn-a', '9788400000001'), libro('isbn-b', '9788400000002', estado='borrador')]}
        claves = [q.obra(b) for b in datos['libros'] if b['estado'] != 'borrador']
        self.assertEqual(len(claves), len(set(claves)))
        fuente = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn("if b['estado'] != 'borrador':\n            work = ", fuente)


if __name__ == '__main__':
    unittest.main()
