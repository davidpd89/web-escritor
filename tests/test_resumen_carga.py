import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import resumen_carga as rc  # noqa: E402

CUERPO = ('- En cuarentena (3): contrato de datos título único: título repetido: Cuerpo de Profesores… — `isbn-1`\n'
          '- En cuarentena (1): contrato de datos test_price_dates (price=\'isbn-<isbn>/ebook\'): x — `isbn-2`\n'
          '- Liberados de la cuarentena: `isbn-3`\n')


class ResumenCarga(unittest.TestCase):
    def test_agrupa_la_cuarentena_por_motivo_sin_titulos_ni_isbn(self):
        cuenta = rc.cuarentena_del_cuerpo(CUERPO)
        self.assertEqual(cuenta['título único: título repetido'.split(':')[0] + ': título repetido'], 3)
        self.assertEqual(sum(cuenta.values()), 4)

    def test_diez_lineas_como_mucho_con_pr_y_clase_del_fallo(self):
        run = {'id': 7, 'status': 'completed', 'conclusion': 'failure', 'createdAt': '2026-12-14T01:50:20Z'}
        pr = {'number': 2253, 'state': 'OPEN', 'mergeStateStatus': 'DIRTY', 'headRefName': 'automation/reading-catalogue-x'}
        lineas = rc.resumir(run, CUERPO, {'stats': {'accepted': 994}}, pr, Counter({'a': 2}),
                            'RuntimeError: recommendations-browser-qa.yml failed (1); PR left open')
        self.assertLessEqual(len(lineas), 10)
        texto = '\n'.join(lineas)
        self.assertIn('Libros nuevos: 994', texto)
        self.assertIn('#2253: OPEN, DIRTY', texto)
        self.assertIn('Fallo de código', texto)

    def test_fallo_de_datos_si_el_log_no_trae_traza_y_ninguno_si_hubo_exito(self):
        self.assertTrue(rc.clase_del_fallo('contrato de datos: título repetido', 'failure').startswith('datos'))
        self.assertEqual(rc.clase_del_fallo('', 'success'), 'ninguno')
        self.assertTrue(rc.clase_del_fallo('', 'failure').startswith('desconocido'))

    def test_sin_pr_ni_informe_no_rompe(self):
        lineas = rc.resumir({'id': 1, 'status': 'queued'}, '', {}, None, Counter())
        self.assertIn('PR de datos: ninguna', '\n'.join(lineas))


class CifrasDeAutores(unittest.TestCase):
    def test_cuenta_fichas_fotos_descripciones_y_textos(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / 'data/reading-author-texts').mkdir(parents=True)
            (raiz / 'data/reading-author-texts/a.json').write_text('{}', encoding='utf8')
            autores = [{'descripcion': 'x', 'foto': {'url': '/f.webp'}}, {'descripcion': ' '}, {'descripcion': 'y'}]
            (raiz / 'data/reading-authors.json').write_text(json.dumps({'autores': autores}), encoding='utf8')
            self.assertEqual(rc.cifras_autores(raiz), {'fichas': 3, 'con_foto': 1, 'con_descripcion': 2, 'con_texto_propio': 1})


class FuentesDeAutoresDeLaCarga(unittest.TestCase):
    """Orden de carga (13/12): novedades → su autor → autores con ficha → autores nuevos de libros ya traídos por
    Amazon (Creators API). Ninguna fuente externa de libros por autor: Open Library no entra en la carga."""

    def test_la_carga_de_amazon_no_consulta_open_library(self):
        for nombre in ('catalogo_amazon.py', 'reading_intake_pipeline.py', 'reading_intake_core.py'):
            texto = (ROOT / 'scripts' / nombre).read_text(encoding='utf8').lower()
            self.assertNotIn('openlibrary.org', texto, nombre)
            self.assertNotIn('open library', texto, nombre)


if __name__ == '__main__':
    unittest.main()
