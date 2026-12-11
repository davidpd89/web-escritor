"""Ningún texto generado se publica con marcado del chat ni nombres internos; se limpia o se aparta solo ese texto.

11/12 (#2087): «según formatos_disponibles» y «【entity-Kindle¦canonical_name=Kindle】» (p. ej. isbn-9788467940923,
isbn-9780307743442) estaban en main y en el lote pendiente. El builder corre con el código de main, así que vale
también para los textos que guarde un bucle atrasado.
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = load('builder_textos_marcado', 'scripts/build-reading-catalogue.py')
clean = builder.copy_tildes.clean_generated


def write(root, folder, name, value):
    (root / folder).mkdir(parents=True, exist_ok=True)
    (root / folder / f'{name}.json').write_text(json.dumps(value), encoding='utf-8')


class Limpieza(unittest.TestCase):
    def test_limpia_lo_seguro(self):
        for dirty, expected in (
            ('En 【entity-Kindle¦canonical_name=Kindle】 se lee.', 'En Kindle se lee.'),
            ('De entity["person","Ana Ruiz","autora"].', 'De Ana Ruiz.'),
            ('Nació en 1970.citeturn0search1', 'Nació en 1970.'),
            ('Nació en 1970. :contentReference[oaicite:0]{index=0}', 'Nació en 1970.'),
            ('Nació en 1970 ([Wikipedia](https://es.wikipedia.org/x)).', 'Nació en 1970.'),
            ('https://example.com/a?utm_source=chatgpt.com', 'https://example.com/a'),
            ('Está en Tapa blanda según formatos_disponibles, con 320 páginas.', 'Está en Tapa blanda, con 320 páginas.'),
            ('En formatos_disponibles solo hay tapa-blanda.', 'Solo hay tapa blanda.'),
            ('Solo está en formatos_disponibles.', 'Solo está en los formatos disponibles.'),
            ('Entre los formatos_disponibles figura Kindle.', 'Entre los formatos disponibles figura Kindle.'),
            ('No hay versión Kindle registrada en este registro.', 'No hay versión Kindle.'),
            ('No hay en los datos otros formatos.', 'No hay otros formatos.'),
        ):
            self.assertEqual(clean(dirty), expected, dirty)
            self.assertEqual(clean(expected), expected)

    def test_no_toca_prosa_ni_titulos_legitimos(self):
        for text in ('Mantiene el registro poético y revisa errores en los datos.',
                     'Amor en tiempos de guerra: [nueva edición] y *** the legend OF zelda.',
                     'El título la identifica como el libro 35 del Ihya `ulum ad-din.',
                     'SSC_B_1658: inscripción en el registro civil.', 'https://example.com/tapa-dura/null_x'):
            self.assertEqual(clean(text), text)

    def test_sin_arreglo_seguro(self):
        for text in ('Ambos figuran en afines_catalogo.', 'Un libro: null, de Ana.', 'Marca 【sin cerrar',
                     'Poemario, porque este registro lo presenta en tapa blanda.', 'Ver el bloque para_quien.'):
            self.assertIsNone(clean(text), text)

    def test_la_ficha_de_libro_aparta_solo_ese_bloque(self):
        uno, dos = list(builder.MODULE_TITLES)[:2]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root, builder.TEXTS_DIR, 'a', {'id': 'a', 'bloques': [
                {'modulo': uno, 'texto': 'Recogidos en afines_catalogo.'},
                {'modulo': dos, 'texto': 'De 【entity-Norma¦canonical_name=Norma】, desde el 2012-09-19.'}]})
            texts = builder.load_own_texts(root)
        self.assertEqual(texts['a']['bloques'], [{'modulo': dos, 'texto': 'De Norma, desde el 19 de septiembre de 2012.'}])

    def test_fichas_de_autor_y_sello(self):
        autor = {'slug': 'x', 'identificado': True, 'intro': 'De 【entity-Ana¦canonical_name=Ana】.', 'biografia': 'Uno.',
                 'por_donde_empezar': [{'titulo': 'Obra', 'motivo': 'Breve.'}], 'obras': [{'titulo': 'Obra', 'anio': 2020}],
                 'faq': [{'pregunta': 'p', 'respuesta': 'r'}],
                 'fuentes': [{'titulo': 'Web', 'url': 'https://example.com/?utm_source=chatgpt.com'}]}
        sello = {'slug': 'y', 'identificado': True, 'intro': 'Sello.', 'historia': 'Según libros_en_la_web publica.',
                 'faq': [{'pregunta': 'p', 'respuesta': 'r'}], 'fuentes': [{'titulo': 't', 'url': 'https://example.com'}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root, builder.AUTHOR_TEXTS_DIR, 'x', autor)
            write(root, builder.PUBLISHER_TEXTS_DIR, 'y', sello)
            texts = builder.load_author_texts(root)['x']
            self.assertEqual(builder.load_publisher_texts(root), {})
        self.assertEqual((texts['intro'], texts['fuentes'][0]['url']), ('De Ana.', 'https://example.com/'))


class Validadores(unittest.TestCase):
    def test_el_generador_limpia_al_guardar_y_pide_rehacer_lo_irreparable(self):
        rt = load('reading_texts_marcado', 'scripts/reading-texts.py')
        block = {'modulo': 'para_quien', 'texto': 'En 【entity-Kindle¦canonical_name=Kindle】.', 'evidencias': ['titulo']}
        self.assertEqual(rt.cleaned(block)['texto'], 'En Kindle.')
        bad = {**block, 'texto': 'Los dos títulos recogidos en la lista afines_catalogo comparten el tema, el tono y el público lector.'}
        p = {'modulos_permitidos': [{'modulo': 'para_quien'}], 'evidencias': {'titulo': 'T'}}
        self.assertIn('nombres internos', rt.validate_block(p, rt.cleaned(bad))[0])

    def test_segunda_opinion_limpia_o_aparta_solo_el_veredicto(self):
        rt = load('reading_veredicto_marcado', 'scripts/reading-texts.py')
        p = {'clasificacion_actual': {'generos': ['Otro'], 'publico': 'adultos'}}
        base = {'genero': 'Otro', 'publico': 'adultos', 'motivo': 'De 【entity-Ana¦canonical_name=Ana】.'}
        opinion, error = rt.compare_classification(p, base)
        self.assertIsNone(error)
        self.assertEqual(opinion['motivo'], 'De Ana.')
        opinion, error = rt.compare_classification(p, {**base, 'motivo': 'Ver clasificacion_actual.'})
        self.assertIsNone(opinion)
        self.assertIn('sin arreglo seguro', error)


class DatosPublicados(unittest.TestCase):
    def test_bloques_publicados_siempre_limpios(self):
        for book_id, record in builder.load_own_texts(ROOT).items():
            for block in record['bloques']:
                self.assertEqual(clean(block['texto']), block['texto'], f"{book_id}: {block['modulo']}")

    def test_autores_y_sellos_de_main_pasan_por_el_builder(self):
        self.assertTrue(builder.load_author_texts(ROOT))


if __name__ == '__main__':
    unittest.main()
